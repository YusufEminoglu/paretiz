"""Shade and sun ("Gölge ve Güneş") — building shadows on parks, candidates and drawn areas.

Read-only and exploratory. Nothing here ranks or recommends a site.

Solar position
    NOAA Global Monitoring Laboratory solar calculator equations
    (https://gml.noaa.gov/grad/solcalc/calcdetails.html), which implement the
    low-accuracy solar coordinates of J. Meeus, *Astronomical Algorithms*
    (2nd ed., 1998), ch. 7 (Julian Day), 22 (obliquity), 25 (solar
    coordinates) and 28 (equation of time), plus NOAA's piecewise refraction
    model. Stated accuracy: well under 0.1° for 1800–2100. The formulas follow
    the MIT-licensed ``urbanshadow.solar`` module (© 2026 Yusuf Eminoğlu),
    rewritten here without its time-zone helpers. Local time is
    Europe/Istanbul, a fixed UTC+3 offset (no daylight saving since 2016).

Shadows
    Every building is a flat-roofed prism of height ``b_height`` standing on
    flat ground. With the sun at azimuth A (clockwise from north) and apparent
    elevation E, the ground shadow is the Minkowski sum of the footprint P with
    the segment [0, v], v = -h·cot(E)·(sin A, cos A): P ∪ (P + v) ∪ the
    parallelogram swept by every boundary edge. This is exact for any footprint
    shape (convex or not) under the prism / flat-ground model. Shadow length is
    capped at ``MAX_SHADOW_M``; sun elevations below ``MIN_ELEVATION_DEG`` give
    no shadow computation (the step is reported as "sun too low", never as 0).
    Analysis CRS EPSG:5253 (TM27); the grid convergence at İzmir (≈0.1°) is
    ignored. Terrain, trees and roof shapes are not modelled.

Missing building heights stay missing: such buildings are counted and left out
of the shadow model unless the caller enables the labelled storey-height
assumption (``n_kat`` × 3 m).
"""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np

ANALYSIS_CRS = 5253
TZ_OFFSET_H = 3.0
LOCAL_TZ = timezone(timedelta(hours=TZ_OFFSET_H), "Europe/Istanbul")
IZMIR_LAT, IZMIR_LON = 38.4192, 27.1287
MIN_ELEVATION_DEG = 3.0
MAX_SHADOW_M = 300.0
STOREY_M = 3.0
DEFAULT_HOURS = tuple(range(6, 21))
MAX_DRAWN_M2 = 1_000_000.0
MAX_TARGET_M2 = 2_000_000.0
MIN_TARGET_M2 = 25.0
MAX_SHADOW_BBOX_M2 = 2_500_000.0
CELL_M = 5.0
MAX_CELLS = 40_000
MAX_GEOJSON_CELLS = 20_000
COOL_WINDOW = (12.0, 16.0)
COOL_STEP_MIN = 20
SCENE_GRID_M = 250.0
SCENE_CACHE_MAX = 12
SCENE_CACHE_MAX_BUILDINGS = 150_000  # total building parts kept across cached scenes
MAX_VERTICES = 2000
MAX_DIAGONAL_M = 3000.0
TZ_FIXED_FROM = date(2016, 9, 8)  # Türkiye on permanent UTC+3 since 7 Sept 2016; earlier dates had DST
DISPLAY_SIMPLIFY_M = 0.3
DISPLAY_HULL_TOL = 1.02

PRESETS: dict[str, tuple[int, int]] = {
    "summer_solstice": (6, 21),
    "spring_equinox": (3, 21),
    "autumn_equinox": (9, 23),
    "winter_solstice": (12, 21),
    "hot_day": (7, 25),
}

BUILDINGS_SOURCE = "03_data_repository/03_processed/diri/building_metrics/b1_building_metrics_final__buildings.parquet"
PARKS_SOURCE = "03_data_repository/02_interim/paper01/a02_open_space_inventory.parquet"
CANDIDATES_SOURCE = "03_data_repository/02_interim/thesis_final/tf_candidates.parquet"
PROTECT_SOURCE = "platform/data/paper01/a10_candidates_protect.parquet"


class ShadeUnavailable(RuntimeError):
    """A required local layer is missing or unreadable (HTTP 503)."""


class TargetTooLarge(ValueError):
    """The requested area exceeds the computation limit (HTTP 413)."""


# --------------------------------------------------------------------------
# Solar position (NOAA / Meeus; see module docstring)
# --------------------------------------------------------------------------

def julian_day(utc: datetime) -> float:
    """Julian Day of an aware or naive-UTC datetime (Meeus 1998, eq. 7.1)."""
    if utc.tzinfo is not None:
        utc = utc.astimezone(timezone.utc)
    y, m = utc.year, utc.month
    d = utc.day + (utc.hour + (utc.minute + (utc.second + utc.microsecond / 1e6) / 60.0) / 60.0) / 24.0
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (m + 1)) + d + b - 1524.5


def _sun_terms(jd: float) -> tuple[float, float]:
    """(apparent declination °, equation of time min) for a Julian Day."""
    t = (jd - 2451545.0) / 36525.0
    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360.0
    m = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    mr = math.radians(m)
    c = (math.sin(mr) * (1.914602 - t * (0.004817 + 0.000014 * t)) + math.sin(2 * mr) * (0.019993 - 0.000101 * t)
         + math.sin(3 * mr) * 0.000289)
    omega = 125.04 - 1934.136 * t
    lam = l0 + c - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    seconds = 21.448 - t * (46.8150 + t * (0.00059 - t * 0.001813))
    eps = 23.0 + (26.0 + seconds / 60.0) / 60.0 + 0.00256 * math.cos(math.radians(omega))
    epsr = math.radians(eps)
    decl = math.degrees(math.asin(math.sin(epsr) * math.sin(math.radians(lam))))
    yv = math.tan(epsr / 2.0) ** 2
    l0r = math.radians(l0)
    eot = (yv * math.sin(2 * l0r) - 2 * e * math.sin(mr) + 4 * e * yv * math.sin(mr) * math.cos(2 * l0r)
           - 0.5 * yv * yv * math.sin(4 * l0r) - 1.25 * e * e * math.sin(2 * mr))
    return decl, 4.0 * math.degrees(eot)


def declination(jd: float) -> float:
    return _sun_terms(jd)[0]


def refraction_deg(elevation: float) -> float:
    """NOAA piecewise atmospheric refraction (degrees) for a geometric elevation."""
    if elevation > 85.0:
        return 0.0
    te = math.tan(math.radians(elevation))
    if elevation > 5.0:
        corr = 58.1 / te - 0.07 / te ** 3 + 0.000086 / te ** 5
    elif elevation > -0.575:
        corr = 1735.0 + elevation * (-518.2 + elevation * (103.4 + elevation * (-12.79 + elevation * 0.711)))
    else:
        corr = -20.774 / te
    return corr / 3600.0


def solar_position(when: datetime, lat: float = IZMIR_LAT, lon: float = IZMIR_LON,
                   refraction: bool = True) -> dict[str, float]:
    """Sun azimuth (° clockwise from north) and elevation (°) at an instant.

    Naive datetimes are local time (UTC+3)."""
    if when.tzinfo is None:
        when = when.replace(tzinfo=LOCAL_TZ)
    utc = when.astimezone(timezone.utc)
    decl, eot = _sun_terms(julian_day(utc))
    minutes = utc.hour * 60.0 + utc.minute + (utc.second + utc.microsecond / 1e6) / 60.0
    tst = (minutes + eot + 4.0 * lon) % 1440.0
    ha = tst / 4.0 - 180.0
    latr, decr = math.radians(lat), math.radians(decl)
    csz = math.sin(latr) * math.sin(decr) + math.cos(latr) * math.cos(decr) * math.cos(math.radians(ha))
    zenith = math.degrees(math.acos(max(-1.0, min(1.0, csz))))
    denom = math.cos(latr) * math.sin(math.radians(zenith))
    if abs(denom) > 0.001:
        az_cos = (math.sin(latr) * math.cos(math.radians(zenith)) - math.sin(decr)) / denom
        az = 180.0 - math.degrees(math.acos(max(-1.0, min(1.0, az_cos))))
        if ha > 0.0:
            az = -az
    else:
        az = 180.0 if lat > 0 else 0.0
    elev = 90.0 - zenith
    if refraction:
        elev += refraction_deg(elev)
    return {"azimuth": az % 360.0, "elevation": elev, "declination": decl, "equation_of_time_min": eot, "hour_angle": ha}


def sun_times(day: date, lat: float = IZMIR_LAT, lon: float = IZMIR_LON) -> dict[str, Any]:
    """Local sunrise, solar noon and sunset (geometric elevation -0.833°, bisection on the NOAA position)."""
    start = datetime(day.year, day.month, day.day, tzinfo=LOCAL_TZ)

    def geo(minutes: float) -> float:
        return solar_position(start + timedelta(minutes=minutes), lat, lon, refraction=False)["elevation"]

    # solar noon: hour angle zero
    decl, eot = _sun_terms(julian_day(start + timedelta(hours=12)))
    noon_min = 720.0 - 4.0 * lon - eot + TZ_OFFSET_H * 60.0
    peak = geo(noon_min)

    def cross(lo: float, hi: float) -> float | None:
        flo, fhi = geo(lo) + 0.833, geo(hi) + 0.833
        if flo * fhi > 0:
            return None
        for _ in range(40):
            mid = 0.5 * (lo + hi)
            fm = geo(mid) + 0.833
            if flo * fm <= 0:
                hi, fhi = mid, fm
            else:
                lo, flo = mid, fm
        return 0.5 * (lo + hi)

    rise = cross(0.0, noon_min)
    sset = cross(noon_min, 1439.99)

    def fmt(minutes: float | None) -> str | None:
        if minutes is None:
            return None
        return (start + timedelta(minutes=minutes)).strftime("%H:%M")

    return {"sunrise": fmt(rise), "solar_noon": fmt(noon_min), "sunset": fmt(sset),
            "day_length_h": None if rise is None or sset is None else round((sset - rise) / 60.0, 2),
            "noon_elevation": round(peak + refraction_deg(peak), 2)}


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------

def parse_date(value: Any, year: int | None = None) -> date:
    """ISO ``YYYY-MM-DD`` or a preset key → date."""
    if isinstance(value, str) and value in PRESETS:
        month, day = PRESETS[value]
        return date(year or date.today().year, month, day)
    if not isinstance(value, str):
        raise ValueError("date YYYY-MM-DD biçiminde olmalıdır.")
    try:
        parsed = date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError("date YYYY-MM-DD biçiminde olmalıdır.") from exc
    if parsed < TZ_FIXED_FROM or parsed.year > 2100:
        raise ValueError("date 2016-09-08 ile 2100-12-31 arasında olmalıdır (öncesinde Türkiye yaz saati uyguluyordu; "
                         "yerel saat sabit UTC+3 kabul edilemez).")
    return parsed


def parse_time(value: Any) -> float:
    """``HH:MM`` → decimal hour."""
    if not isinstance(value, str):
        raise ValueError("time HH:MM biçiminde olmalıdır.")
    parts = value.strip().split(":")
    try:
        if len(parts) != 2 or not all(p.isdigit() for p in parts):
            raise ValueError
        hh, mm = int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise ValueError("time HH:MM biçiminde olmalıdır.") from exc
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        raise ValueError("time 00:00–23:59 aralığında olmalıdır.")
    return hh + mm / 60.0


def parse_hours(value: Any) -> list[int]:
    if value is None:
        return list(DEFAULT_HOURS)
    if not isinstance(value, list) or not value or len(value) > 24:
        raise ValueError("hours 0–23 arası tam saatlerden oluşan bir liste olmalıdır.")
    out = []
    for h in value:
        if isinstance(h, bool) or not isinstance(h, int) or not 0 <= h <= 23:
            raise ValueError("hours 0–23 arası tam saatlerden oluşan bir liste olmalıdır.")
        out.append(h)
    return sorted(set(out))


def local_dt(day: date, hour: float) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=LOCAL_TZ) + timedelta(minutes=round(hour * 60.0))


def hhmm(hour: float) -> str:
    total = int(round(hour * 60.0))
    return f"{total // 60:02d}:{total % 60:02d}"


# --------------------------------------------------------------------------
# Geometry helpers
# --------------------------------------------------------------------------

def _transformer(src: int, dst: int):
    from pyproj import Transformer

    return Transformer.from_crs(src, dst, always_xy=True)


_TF_CACHE: dict[tuple[int, int], Any] = {}


def _tf(src: int, dst: int):
    key = (src, dst)
    if key not in _TF_CACHE:
        _TF_CACHE[key] = _transformer(src, dst)
    return _TF_CACHE[key]


def to_4326(geom, simplify_m: float = 0.0, digits: int = 6):
    import shapely
    from shapely.ops import transform

    if simplify_m > 0:
        geom = geom.simplify(simplify_m, preserve_topology=True)
    out = transform(_tf(ANALYSIS_CRS, 4326).transform, geom)
    return shapely.set_precision(out, 10 ** -digits)


def mapping_4326(geom, simplify_m: float = 0.0) -> dict[str, Any] | None:
    from shapely.geometry import mapping

    if geom is None or geom.is_empty:
        return None
    return mapping(to_4326(geom, simplify_m))


def geojson_to_5253(geometry: Any):
    """Polygon/MultiPolygon GeoJSON (EPSG:4326) → valid shapely geometry in EPSG:5253."""
    from shapely.geometry import shape
    from shapely.ops import transform

    if not isinstance(geometry, dict) or geometry.get("type") not in ("Polygon", "MultiPolygon"):
        raise ValueError("Hedef geometri GeoJSON Polygon veya MultiPolygon olmalıdır.")
    try:
        geom = shape(geometry)
    except Exception as exc:  # noqa: BLE001 - malformed GeoJSON is a client error
        raise ValueError("Geçersiz GeoJSON geometrisi.") from exc
    import shapely

    if int(shapely.get_num_coordinates(geom)) > MAX_VERTICES:
        raise ValueError(f"Geometri en çok {MAX_VERTICES} köşe içerebilir.")
    if geom.is_empty:
        raise ValueError("Geometri boş.")
    minx, miny, maxx, maxy = geom.bounds
    if not (-180 <= minx <= 180 and -90 <= miny <= 90 and -180 <= maxx <= 180 and -90 <= maxy <= 90):
        raise ValueError("Geometri WGS84 [boylam, enlem] koordinatlarında olmalıdır.")
    projected = transform(_tf(4326, ANALYSIS_CRS).transform, geom)
    if not projected.is_valid:
        projected = projected.buffer(0)
    if projected.is_empty or projected.area <= 0:
        raise ValueError("Geometri alanı sıfır.")
    return projected


def parse_bbox(value: Any) -> tuple[float, float, float, float]:
    try:
        vals = [float(v.strip()) for v in str(value).split(",")]
    except (TypeError, ValueError) as exc:
        raise ValueError("bbox min_lon,min_lat,max_lon,max_lat (EPSG:4326) olmalıdır.") from exc
    if len(vals) != 4 or not all(math.isfinite(v) for v in vals):
        raise ValueError("bbox min_lon,min_lat,max_lon,max_lat (EPSG:4326) olmalıdır.")
    a, b, c, d = vals
    if not (-180 <= a < c <= 180 and -90 <= b < d <= 90):
        raise ValueError("bbox min_lon,min_lat,max_lon,max_lat (EPSG:4326) olmalıdır.")
    return a, b, c, d


def bbox_to_5253(bbox: Sequence[float]):
    from shapely.geometry import box
    from shapely.ops import transform

    return transform(_tf(4326, ANALYSIS_CRS).transform, box(*bbox).segmentize(0.002))


# --------------------------------------------------------------------------
# Building scene and shadow geometry
# --------------------------------------------------------------------------

class Scene:
    """Buildings of one extent in EPSG:5253: exploded polygons, heights (NaN = missing) and an STRtree."""

    def __init__(self, geoms: np.ndarray, heights: np.ndarray, assumed: np.ndarray | None = None,
                 building_ids: np.ndarray | None = None):
        import shapely

        self.geoms = np.asarray(geoms, dtype=object)
        self.heights = np.asarray(heights, dtype=float)
        self.assumed = np.zeros(len(self.geoms), dtype=bool) if assumed is None else np.asarray(assumed, dtype=bool)
        self.building_ids = np.arange(len(self.geoms)) if building_ids is None else np.asarray(building_ids)
        self.tree = shapely.STRtree(self.geoms)
        self.valid = np.isfinite(self.heights) & (self.heights > 0)
        self.hmax = float(np.nanmax(self.heights[self.valid])) if self.valid.any() else 0.0

    def __len__(self) -> int:
        return len(self.geoms)

    def query(self, region) -> np.ndarray:
        return np.asarray(self.tree.query(region, predicate="intersects"), dtype=np.int64)

    def missing_in(self, region) -> dict[str, int]:
        idx = self.query(region)
        bids = self.building_ids[idx]
        miss = ~self.valid[idx]
        return {"n_buildings": int(len(np.unique(bids))), "n_missing_height": int(len(np.unique(bids[miss]))),
                "n_assumed_height": int(len(np.unique(bids[self.assumed[idx] & self.valid[idx]])))}


def shadow_vector(azimuth: float, elevation: float, height: float | np.ndarray, cap: float = MAX_SHADOW_M):
    """Ground offset (dx, dy) of a roof point of the given height; the shadow points away from the sun."""
    length = np.minimum(np.asarray(height, dtype=float) / math.tan(math.radians(elevation)), cap)
    az = math.radians(azimuth)
    return -length * math.sin(az), -length * math.cos(az)


def shadow_pieces(geoms: np.ndarray, heights: np.ndarray, azimuth: float, elevation: float,
                  cap: float = MAX_SHADOW_M) -> tuple[np.ndarray, np.ndarray]:
    """Polygons whose union is the exact prism shadow of each building (footprint, translated roof, edge sweeps).

    Returns (pieces, building index of each piece)."""
    import shapely

    geoms = np.asarray(geoms, dtype=object)
    n = len(geoms)
    if n == 0 or elevation < MIN_ELEVATION_DEG:
        return np.array([], dtype=object), np.array([], dtype=np.int64)
    dx, dy = shadow_vector(azimuth, elevation, heights, cap)
    dx = np.broadcast_to(dx, (n,)).astype(float)
    dy = np.broadcast_to(dy, (n,)).astype(float)
    # translated roofs
    _, cidx = shapely.get_coordinates(geoms, return_index=True)
    offset = np.column_stack([dx[cidx], dy[cidx]])
    roofs = shapely.transform(geoms, lambda c: c + offset)
    # edge sweeps (exterior and interior rings)
    rings, ridx = shapely.get_parts(shapely.boundary(geoms), return_index=True)
    coords, pidx = shapely.get_coordinates(rings, return_index=True)
    same = pidx[1:] == pidx[:-1]
    a = coords[:-1][same]
    b = coords[1:][same]
    bld = ridx[pidx[:-1][same]]
    d = np.column_stack([dx[bld], dy[bld]])
    quads = np.stack([a, b, b + d, a + d, a], axis=1)
    cross = np.abs((b[:, 0] - a[:, 0]) * d[:, 1] - (b[:, 1] - a[:, 1]) * d[:, 0])
    keep = cross > 1e-6
    quad_geoms = shapely.polygons(quads[keep])
    pieces = np.concatenate([geoms, roofs, quad_geoms])
    owner = np.concatenate([np.arange(n), np.arange(n), bld[keep]])
    return pieces, owner


def display_shadow_pieces(geoms: np.ndarray, heights: np.ndarray, azimuth: float, elevation: float,
                          cap: float = MAX_SHADOW_M, simplify_m: float = DISPLAY_SIMPLIFY_M,
                          hull_tol: float = DISPLAY_HULL_TOL) -> np.ndarray:
    """Faster pieces for the map only: footprints simplified by ``simplify_m``; a footprint whose convex hull is
    within ``hull_tol`` of its area uses the hull of footprint ∪ roof (exact for convex shapes). Shaded shares and
    sun hours never use this path."""
    import shapely

    geoms = np.asarray(geoms, dtype=object)
    if len(geoms) == 0 or elevation < MIN_ELEVATION_DEG:
        return np.array([], dtype=object)
    heights = np.asarray(heights, dtype=float)
    g2 = shapely.simplify(geoms, simplify_m)
    g2 = np.where(shapely.is_empty(g2) | ~shapely.is_valid(g2), geoms, g2)
    area = shapely.area(g2)
    convex = shapely.area(shapely.convex_hull(g2)) <= area * hull_tol
    dx, dy = shadow_vector(azimuth, elevation, heights, cap)
    sub = g2[convex]
    hulls = np.array([], dtype=object)
    if len(sub):
        _, ci = shapely.get_coordinates(sub, return_index=True)
        off = np.column_stack([dx[convex][ci], dy[convex][ci]])
        roofs = shapely.transform(sub, lambda c: c + off)
        hulls = shapely.convex_hull(shapely.union(sub, roofs))
    rest, _ = shadow_pieces(g2[~convex], heights[~convex], azimuth, elevation, cap)
    return np.concatenate([hulls, rest])


def polygonal(geom):
    """Only the polygonal parts of a geometry (overlay results may carry slivers as lines or points)."""
    import shapely

    if geom is None or geom.is_empty:
        return shapely.Polygon()
    if geom.geom_type in ("Polygon", "MultiPolygon"):
        return geom
    parts = [p for p in shapely.get_parts(geom) if p.geom_type in ("Polygon", "MultiPolygon") and not p.is_empty]
    if not parts:
        return shapely.Polygon()
    return shapely.union_all(parts) if len(parts) > 1 else parts[0]


def union_shadow(pieces: np.ndarray):
    import shapely

    if len(pieces) == 0:
        return shapely.Polygon()
    return polygonal(shapely.make_valid(shapely.union_all(pieces, grid_size=0.01)))


def reach_region(target, azimuth: float, length: float):
    """Area from which a building of shadow length ≤ ``length`` can shade ``target`` (towards the sun)."""
    import shapely
    import shapely.affinity

    az = math.radians(azimuth)
    moved = shapely.affinity.translate(target, xoff=length * math.sin(az), yoff=length * math.cos(az))
    return shapely.convex_hull(shapely.union_all([shapely.convex_hull(target), shapely.convex_hull(moved)]))


def shade_on(scene: Scene, target, azimuth: float, elevation: float, cap: float = MAX_SHADOW_M):
    """(shaded part of target, building indices that cast it). ``None`` when the sun is below the threshold."""
    import shapely

    if elevation < MIN_ELEVATION_DEG:
        return None, np.array([], dtype=np.int64)
    length = min(cap, scene.hmax / math.tan(math.radians(elevation))) if scene.hmax > 0 else 0.0
    region = reach_region(target, azimuth, length)
    idx = scene.query(region)
    idx = idx[scene.valid[idx]]
    if len(idx) == 0:
        return shapely.Polygon(), idx
    pieces, owner = shadow_pieces(scene.geoms[idx], scene.heights[idx], azimuth, elevation, cap)
    shapely.prepare(target)
    hit = shapely.intersects(target, pieces)
    if not hit.any():
        return shapely.Polygon(), np.array([], dtype=np.int64)
    shade = polygonal(shapely.intersection(union_shadow(pieces[hit]), target, grid_size=0.01))
    return shade, np.unique(idx[owner[hit]])


def open_ground(scene: Scene, target):
    """Target minus the footprints of buildings standing inside it (roofs are not ground)."""
    import shapely

    idx = scene.query(target)
    if len(idx) == 0:
        return target
    return polygonal(shapely.make_valid(shapely.difference(target, shapely.union_all(scene.geoms[idx]), grid_size=0.01)))


def _area(geom) -> float:
    return 0.0 if geom is None or geom.is_empty else float(geom.area)


def hourly_shade(scene: Scene, target, day: date, hours: Iterable[float], lat: float, lon: float) -> tuple[list[dict], set]:
    ground = open_ground(scene, target)
    total = _area(ground)
    rows, casters = [], set()
    for h in hours:
        pos = solar_position(local_dt(day, h), lat, lon)
        row = {"hour": h, "time": hhmm(h), "azimuth": round(pos["azimuth"], 2), "elevation": round(pos["elevation"], 2),
               "shaded_share": None, "shaded_m2": None, "sun_low": pos["elevation"] < MIN_ELEVATION_DEG}
        if not row["sun_low"] and total > 0:
            shade, idx = shade_on(scene, ground, pos["azimuth"], pos["elevation"])
            area = _area(shade)
            row["shaded_m2"] = round(area, 1)
            row["shaded_share"] = round(min(1.0, area / total), 4)
            casters.update(scene.building_ids[idx].tolist())
        rows.append(row)
    return rows, casters


def cool_hours(scene: Scene, target, day: date, lat: float, lon: float) -> dict[str, Any]:
    """"Serin saat": shade on the open ground between 12:00 and 16:00, sampled every 20 minutes."""
    import shapely

    ground = open_ground(scene, target)
    total = _area(ground)
    lo, hi = COOL_WINDOW
    steps = np.arange(lo, hi + 1e-9, COOL_STEP_MIN / 60.0)
    shares, always = [], None
    for h in steps:
        pos = solar_position(local_dt(day, float(h)), lat, lon)
        if pos["elevation"] < MIN_ELEVATION_DEG or total <= 0:
            continue
        shade, _ = shade_on(scene, ground, pos["azimuth"], pos["elevation"])
        shares.append(_area(shade) / total)
        always = shade if always is None else polygonal(shapely.intersection(always, shade, grid_size=0.01))
    return {
        "window": f"{hhmm(lo)}–{hhmm(hi)}", "step_min": COOL_STEP_MIN, "samples": len(shares),
        "mean_shaded_share": round(float(np.mean(shares)), 4) if shares else None,
        "always_shaded_share": round(_area(always) / total, 4) if shares and total > 0 else None,
        "summer": day.month in (6, 7, 8),
    }


def grid_points(target, cell: float = CELL_M, max_cells: int = MAX_CELLS) -> dict[str, Any]:
    """Cell centres of a north-up EPSG:5253 grid over the target bounds; ``inside`` marks centres in the target."""
    import shapely

    minx, miny, maxx, maxy = target.bounds
    span = max(maxx - minx, 1e-6) * max(maxy - miny, 1e-6)
    cell = max(cell, math.sqrt(span / max_cells))
    nx = max(1, int(math.ceil((maxx - minx) / cell)))
    ny = max(1, int(math.ceil((maxy - miny) / cell)))
    xs = minx + (np.arange(nx) + 0.5) * cell
    ys = maxy - (np.arange(ny) + 0.5) * cell  # row 0 = north
    gx, gy = np.meshgrid(xs, ys)
    shapely.prepare(target)
    inside = shapely.contains_xy(target, gx.ravel(), gy.ravel())
    return {"cell": cell, "nx": nx, "ny": ny, "x0": minx, "y0": maxy, "xs": gx.ravel(), "ys": gy.ravel(), "inside": inside}


def sun_hours_grid(scene: Scene, target, day: date, lat: float, lon: float, step_min: int = 20,
                   cell: float = CELL_M) -> dict[str, Any]:
    """Hours of direct sun (elevation ≥ threshold, not in a building shadow) per grid cell of the open ground."""
    import shapely

    ground = open_ground(scene, target)
    grid = grid_points(ground if not ground.is_empty else target, cell)
    inside = grid["inside"]
    xs, ys = grid["xs"][inside], grid["ys"][inside]
    sun = np.zeros(len(xs), dtype=float)
    step_h = step_min / 60.0
    possible = 0.0
    n_steps = 0
    for k in range(int(round(24 * 60 / step_min))):
        h = (k + 0.5) * step_h  # midpoint rule
        pos = solar_position(local_dt(day, h), lat, lon)
        if pos["elevation"] < MIN_ELEVATION_DEG:
            continue
        n_steps += 1
        possible += step_h
        shade, _ = shade_on(scene, ground, pos["azimuth"], pos["elevation"])
        if shade is None or shade.is_empty:
            sun += step_h
            continue
        shapely.prepare(shade)
        sun += step_h * ~shapely.contains_xy(shade, xs, ys)
    values = np.full(grid["nx"] * grid["ny"], np.nan)
    values[inside] = sun
    valid = sun if len(sun) else np.array([])
    return {
        "cell_m": round(grid["cell"], 3), "nx": grid["nx"], "ny": grid["ny"], "x0": grid["x0"], "y0": grid["y0"],
        "values": values, "n_cells": int(inside.sum()), "step_min": step_min, "steps": n_steps,
        "possible_hours": round(possible, 2),
        "mean": round(float(valid.mean()), 2) if len(valid) else None,
        "min": round(float(valid.min()), 2) if len(valid) else None,
        "max": round(float(valid.max()), 2) if len(valid) else None,
        "share_ge_2h": round(float((valid >= 2.0).mean()), 4) if len(valid) else None,
        "share_ge_4h": round(float((valid >= 4.0).mean()), 4) if len(valid) else None,
        "share_lt_1h": round(float((valid < 1.0).mean()), 4) if len(valid) else None,
    }


def grid_corners_4326(grid: dict[str, Any]) -> list[list[float]]:
    """MapLibre image-source corners (TL, TR, BR, BL) of the grid extent."""
    x0, y0, c = grid["x0"], grid["y0"], grid["cell_m"]
    x1, y1 = x0 + grid["nx"] * c, y0 - grid["ny"] * c
    tf = _tf(ANALYSIS_CRS, 4326)
    return [[round(v, 7) for v in tf.transform(x, y)] for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def grid_cells_geojson(grid: dict[str, Any]) -> dict[str, Any]:
    import shapely

    values = grid["values"]
    idx = np.flatnonzero(np.isfinite(values))
    c = grid["cell_m"]
    rows, cols = idx // grid["nx"], idx % grid["nx"]
    minx = grid["x0"] + cols * c
    maxy = grid["y0"] - rows * c
    boxes = shapely.box(minx, maxy - c, minx + c, maxy)
    tf = _tf(ANALYSIS_CRS, 4326)
    feats = []
    for i, geom in zip(idx, boxes):
        ring = [[round(v, 7) for v in tf.transform(x, y)] for x, y in geom.exterior.coords]
        feats.append({"type": "Feature", "properties": {"sun_h": round(float(values[i]), 2)},
                      "geometry": {"type": "Polygon", "coordinates": [ring]}})
    return {"type": "FeatureCollection", "features": feats}


# --------------------------------------------------------------------------
# Data access
# --------------------------------------------------------------------------

class ShadeData:
    """Reads buildings, parks and candidates read-only; caches building scenes per extent."""

    def __init__(self, spatial: Any, thesis_root: Path, platform_root: Path):
        self.spatial = spatial
        self.thesis_root = Path(thesis_root)
        self.platform_root = Path(platform_root)
        self._scenes: "OrderedDict[tuple, Scene]" = OrderedDict()
        self._lock = threading.RLock()
        self._parks = None
        self._cands = None
        self.timings: dict[str, float] = {}

    # ---- sources
    def inputs(self) -> list[str]:
        return [BUILDINGS_SOURCE, PARKS_SOURCE, CANDIDATES_SOURCE, PROTECT_SOURCE]

    def status(self) -> dict[str, Any]:
        items = {
            "buildings": (self.thesis_root / BUILDINGS_SOURCE).is_file(),
            "parks": (self.thesis_root / PARKS_SOURCE).is_file(),
            "candidates": (self.thesis_root / CANDIDATES_SOURCE).is_file(),
            "protect_candidates": (self.platform_root / "data" / "paper01" / "a10_candidates_protect.parquet").is_file(),
        }
        return {"sources": items, "ready": items["buildings"], "scenes_cached": len(self._scenes)}

    def _buildings(self):
        if self.spatial is None:
            raise ShadeUnavailable("Bina katmanı okunamadı.")
        try:
            return self.spatial._load_vector("binalar_ibb")
        except Exception as exc:  # noqa: BLE001 - SpatialDataUnavailable or IO errors
            raise ShadeUnavailable(f"Bina katmanı okunamadı: {exc}") from exc

    def parks(self):
        with self._lock:
            if self._parks is None:
                try:
                    frame = self.spatial._load_vector("park_envanteri")
                except Exception as exc:  # noqa: BLE001
                    raise ShadeUnavailable(f"Park envanteri okunamadı: {exc}") from exc
                frame = frame.to_crs(ANALYSIS_CRS) if frame.crs.to_epsg() != ANALYSIS_CRS else frame
                keep = [c for c in ("os_id", "name_src", "type_key", "ilce_key", "mahalle_key") if c in frame.columns]
                self._parks = frame[keep + [frame.geometry.name]].set_index("os_id", drop=False)
            return self._parks

    def candidates(self):
        with self._lock:
            if self._cands is None:
                import geopandas as gpd
                import pandas as pd

                path = self.thesis_root / CANDIDATES_SOURCE
                if not path.is_file():
                    raise ShadeUnavailable("Aday tablosu yok: tf_candidates.parquet")
                frames = [gpd.read_parquet(path, columns=["candidate_id", "candidate_type", "geometry"])]
                prot = self.platform_root / "data" / "paper01" / "a10_candidates_protect.parquet"
                if prot.is_file():
                    p = gpd.read_parquet(prot, columns=["candidate_id", "geometry"])
                    p["candidate_type"] = "protect"
                    frames.append(p.to_crs(frames[0].crs))
                frame = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), geometry="geometry", crs=frames[0].crs)
                frame = frame.to_crs(ANALYSIS_CRS).drop_duplicates("candidate_id")
                self._cands = frame.set_index("candidate_id", drop=False)
            return self._cands

    # ---- targets
    def resolve_target(self, target: Any) -> dict[str, Any]:
        import shapely

        if not isinstance(target, dict):
            raise ValueError("target bir JSON nesnesi olmalıdır: {type: park|candidate|polygon, ...}.")
        kind = target.get("type")
        label = None
        if kind == "park":
            tid = str(target.get("id") or "").strip()
            parks = self.parks()
            if not tid or tid not in parks.index:
                raise LookupError("Park envanterinde böyle bir kayıt yok.")
            row = parks.loc[tid]
            geom, label = row.geometry, (row.get("name_src") if isinstance(row.get("name_src"), str) else None)
            limit = MAX_TARGET_M2
        elif kind == "candidate":
            tid = str(target.get("id") or "").strip()
            cands = self.candidates()
            if not tid or tid not in cands.index:
                raise LookupError("Aday havuzunda böyle bir alan yok (bağlantı adayları çizgidir, kapsanmaz).")
            geom = cands.loc[tid].geometry
            limit = MAX_TARGET_M2
        elif kind == "polygon":
            tid = None
            geom = geojson_to_5253(target.get("geometry"))
            limit = MAX_DRAWN_M2
        else:
            raise ValueError("target.type park, candidate veya polygon olmalıdır.")
        if geom is None or geom.is_empty or geom.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError("Hedef alansal (çokgen) bir geometri olmalıdır.")
        geom = polygonal(shapely.make_valid(geom))
        area = float(geom.area)
        minx, miny, maxx, maxy = geom.bounds
        diagonal = math.hypot(maxx - minx, maxy - miny)
        if diagonal > MAX_DIAGONAL_M:
            msg = f"Hedefin kapsam köşegeni {diagonal / 1000:.1f} km; en çok {MAX_DIAGONAL_M / 1000:.0f} km olabilir."
            if kind == "polygon":
                raise ValueError(msg)
            raise TargetTooLarge(msg)
        if area < MIN_TARGET_M2:
            raise ValueError(f"Hedef alan {MIN_TARGET_M2:.0f} m² altında.")
        if area > limit:
            if kind == "polygon":
                raise ValueError(f"Çizilen alan en çok {limit / 1e6:.0f} km² olabilir.")
            raise TargetTooLarge(f"Hedef alan {area / 1e6:.2f} km²; hesap sınırı {limit / 1e6:.0f} km².")
        c = to_4326(geom.representative_point())
        return {"type": kind, "id": tid, "label": label, "geom": geom, "area_m2": round(area, 1),
                "lon": float(c.x), "lat": float(c.y)}

    # ---- scenes
    def scene_for(self, extent, assume_storey: bool = False, pad: float = MAX_SHADOW_M) -> Scene:
        """Buildings within the extent (EPSG:5253 geometry) + pad; subset in the source CRS, cached on a 250 m grid."""
        import geopandas as gpd
        from shapely.geometry import box

        minx, miny, maxx, maxy = extent.bounds
        g = SCENE_GRID_M
        key = (math.floor((minx - pad) / g), math.floor((miny - pad) / g), math.ceil((maxx + pad) / g),
               math.ceil((maxy + pad) / g), bool(assume_storey))
        with self._lock:
            if key in self._scenes:
                self._scenes.move_to_end(key)
                return self._scenes[key]
        t0 = time.perf_counter()
        frame = self._buildings()
        query = box(key[0] * g, key[1] * g, key[2] * g, key[3] * g)
        src_epsg = frame.crs.to_epsg() if frame.crs is not None else 4326
        q = gpd.GeoSeries([query], crs=ANALYSIS_CRS).to_crs(frame.crs).total_bounds
        sub = frame.cx[q[0]:q[2], q[1]:q[3]]
        cols = [c for c in ("b_height", "n_kat") if c in sub.columns]
        sub = sub[cols + [sub.geometry.name]]
        if src_epsg != ANALYSIS_CRS:
            sub = sub.to_crs(ANALYSIS_CRS)
        sub = sub.reset_index(drop=True)
        sub["_bid"] = np.arange(len(sub))
        sub = sub.explode(index_parts=False).reset_index(drop=True)
        sub = sub.loc[~sub.geometry.isna() & ~sub.geometry.is_empty]
        height = sub["b_height"].to_numpy(dtype=float) if "b_height" in sub.columns else np.full(len(sub), np.nan)
        height = np.where(np.isfinite(height) & (height > 0), height, np.nan)
        assumed = np.zeros(len(sub), dtype=bool)
        if assume_storey and "n_kat" in sub.columns:
            kat = sub["n_kat"].to_numpy(dtype=float)
            fill = ~np.isfinite(height) & np.isfinite(kat) & (kat > 0)
            height = np.where(fill, kat * STOREY_M, height)
            assumed = fill
        scene = Scene(sub.geometry.to_numpy(), height, assumed, sub["_bid"].to_numpy())
        self.timings["scene_s"] = round(time.perf_counter() - t0, 3)
        with self._lock:
            self._scenes[key] = scene
            while len(self._scenes) > 1 and (len(self._scenes) > SCENE_CACHE_MAX
                                             or sum(len(s) for s in self._scenes.values()) > SCENE_CACHE_MAX_BUILDINGS):
                self._scenes.popitem(last=False)
        return scene

    # ---- analyses
    def analyze(self, target: dict[str, Any], days: list[date], hours: list[int], assume_storey: bool = False) -> dict[str, Any]:
        t0 = time.perf_counter()
        scene = self.scene_for(target["geom"], assume_storey)
        lat, lon = target["lat"], target["lon"]
        results = []
        casters: set = set()
        for day in days:
            rows, cast = hourly_shade(scene, target["geom"], day, hours, lat, lon)
            casters |= cast
            valid = [r["shaded_share"] for r in rows if r["shaded_share"] is not None]
            results.append({
                "date": day.isoformat(), "sun": sun_times(day, lat, lon), "hourly": rows,
                "mean_shaded_share": round(float(np.mean(valid)), 4) if valid else None,
                "cool_hours": cool_hours(scene, target["geom"], day, lat, lon),
            })
        ground = open_ground(scene, target["geom"])
        heights = scene.missing_in(target["geom"].buffer(MAX_SHADOW_M))
        return {
            "results": results,
            "open_ground_m2": round(_area(ground), 1),
            "buildings": {**heights, "n_casting": len(casters), "assume_storey": bool(assume_storey),
                          "storey_m": STOREY_M if assume_storey else None, "search_radius_m": MAX_SHADOW_M},
            "timing_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        }

    def sunhours(self, target: dict[str, Any], day: date, step_min: int = 20, assume_storey: bool = False,
                 with_geojson: bool = False) -> dict[str, Any]:
        t0 = time.perf_counter()
        scene = self.scene_for(target["geom"], assume_storey)
        grid = sun_hours_grid(scene, target["geom"], day, target["lat"], target["lon"], step_min=step_min)
        out = {k: v for k, v in grid.items() if k not in ("values", "x0", "y0")}
        out["values"] = [None if not math.isfinite(v) else round(float(v), 2) for v in grid["values"]]
        out["corners"] = grid_corners_4326(grid)
        out["date"] = day.isoformat()
        out["sun"] = sun_times(day, target["lat"], target["lon"])
        out["buildings"] = scene.missing_in(target["geom"].buffer(MAX_SHADOW_M))
        if with_geojson:
            if grid["n_cells"] > MAX_GEOJSON_CELLS:
                raise TargetTooLarge(f"GeoJSON ızgara en çok {MAX_GEOJSON_CELLS} hücre olabilir.")
            out["cells"] = grid_cells_geojson(grid)
        out["timing_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
        return out

    def shadows(self, bbox: Sequence[float], day: date, hour: float, assume_storey: bool = False) -> dict[str, Any]:
        import shapely
        import shapely.geometry

        t0 = time.perf_counter()
        view = bbox_to_5253(bbox)
        vx0, vy0, vx1, vy1 = view.bounds
        if math.hypot(vx1 - vx0, vy1 - vy0) > MAX_DIAGONAL_M:
            raise TargetTooLarge(f"Görünümün köşegeni {MAX_DIAGONAL_M / 1000:.0f} km'yi aşıyor; gölge haritası için yakınlaşın.")
        if view.area > MAX_SHADOW_BBOX_M2:
            raise TargetTooLarge(f"Görünüm {view.area / 1e6:.2f} km²; gölge haritası en çok {MAX_SHADOW_BBOX_M2 / 1e6:.1f} km² için çizilir.")
        cx, cy = (bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0
        pos = solar_position(local_dt(day, hour), cy, cx)
        sun = {"azimuth": round(pos["azimuth"], 2), "elevation": round(pos["elevation"], 2),
               "sun_low": pos["elevation"] < MIN_ELEVATION_DEG}
        features: list[dict[str, Any]] = []
        scene = self.scene_for(view, assume_storey)
        heights = scene.missing_in(view)
        if not sun["sun_low"]:
            length = min(MAX_SHADOW_M, scene.hmax / math.tan(math.radians(pos["elevation"]))) if scene.hmax > 0 else 0.0
            idx = scene.query(reach_region(view, pos["azimuth"], length))
            idx = idx[scene.valid[idx]]
            pieces = display_shadow_pieces(scene.geoms[idx], scene.heights[idx], pos["azimuth"], pos["elevation"])
            if len(pieces):
                pieces = pieces[shapely.intersects(view, pieces)]
            if len(pieces):
                shade = polygonal(shapely.intersection(polygonal(shapely.union_all(pieces)), view))
                parts = shapely.get_parts(shade)
                parts = parts[(shapely.get_type_id(parts) == 3) & (shapely.area(parts) > 0.5)]
                if len(parts):
                    areas = shapely.area(parts)
                    tf = _tf(ANALYSIS_CRS, 4326)
                    web = shapely.transform(shapely.simplify(parts, 0.25), lambda c: np.column_stack(tf.transform(c[:, 0], c[:, 1])))
                    web = shapely.set_precision(web, 1e-6)
                    for geom, area in zip(web, areas):
                        if not geom.is_empty:
                            features.append({"type": "Feature", "properties": {"area_m2": round(float(area), 1)},
                                             "geometry": shapely.geometry.mapping(geom)})
        return {"type": "FeatureCollection", "features": features, "date": day.isoformat(), "time": hhmm(hour),
                "sun": sun, "buildings": heights, "bbox": list(bbox),
                "timing_ms": round((time.perf_counter() - t0) * 1000.0, 1)}
