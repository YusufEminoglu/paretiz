"""3B Alan Görünümü / 3D Site View (``engine.ext_site3d``).

Builds a compact scene around one model candidate or one existing park for a
three.js viewer: building footprints with heights (``b_height`` of the İBB
building layer), the target polygon, existing parks and road centrelines within
a radius, and the sun path of a date. Coordinates are local metres: EPSG:5253
minus the target centroid (x east, y north). Read-only and exploratory; nothing
is ranked. A missing building height stays missing (``null``) and is flagged;
the viewer draws such buildings at a labelled 3 m only when the user enables it.

Building geometry, the solar position (NOAA/Meeus) and the target lookup are
taken from :mod:`engine.ext_shade` (imported, not modified).
"""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict
from datetime import date
from typing import Any, Callable

import numpy as np

from engine import ext_shade as es

MIN_RADIUS_M = 100
MAX_RADIUS_M = 500
DEFAULT_RADIUS_M = 250
MAX_BUILDINGS = 6000
ASSUMED_HEIGHT_M = 3.0
CACHE_MAX = 8
SUN_STEP_MIN = 30
SUN_FROM_H, SUN_TO_H = 5.0, 21.0
FOOTPRINT_SIMPLIFY_M = 0.2
ROAD_SIMPLIFY_M = 1.0
DIGITS = 1


class SceneTooLarge(ValueError):
    """More buildings than the viewer limit (HTTP 413)."""


def parse_radius(value: Any) -> int:
    try:
        r = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"radius {MIN_RADIUS_M}–{MAX_RADIUS_M} m arasında bir sayı olmalıdır.") from exc
    if not math.isfinite(r) or not MIN_RADIUS_M <= r <= MAX_RADIUS_M:
        raise ValueError(f"radius {MIN_RADIUS_M}–{MAX_RADIUS_M} m arasında olmalıdır.")
    return int(round(r))


def parse_target(kind: Any, tid: Any) -> dict[str, str]:
    if kind not in ("candidate", "park"):
        raise ValueError("target candidate veya park olmalıdır.")
    tid = str(tid or "").strip().upper()
    if not tid or len(tid) > 40:
        raise ValueError("id gerekli.")
    return {"type": kind, "id": tid}


def _flat(coords: Any, cx: float, cy: float) -> list[float]:
    arr = np.asarray(coords, dtype=float)[:, :2]
    if len(arr) > 1 and np.allclose(arr[0], arr[-1]):
        arr = arr[:-1]  # rings are implicitly closed
    arr = np.round(arr - (cx, cy), DIGITS)
    return arr.ravel().tolist()


def polygon_rings(geom: Any, cx: float, cy: float) -> list[list[list[float]]]:
    """Polygon/MultiPolygon → [[outer, hole, ...], ...] with outer CCW and holes CW, as flat local [x0,y0,x1,y1,…]."""
    import shapely
    from shapely.geometry.polygon import orient

    out: list[list[list[float]]] = []
    if geom is None or geom.is_empty:
        return out
    for part in shapely.get_parts(geom):
        if part.geom_type != "Polygon" or part.is_empty:
            continue
        part = orient(part, sign=1.0)
        rings = [_flat(part.exterior.coords, cx, cy)] + [_flat(r.coords, cx, cy) for r in part.interiors]
        if len(rings[0]) >= 6:
            out.append([r for r in rings if len(r) >= 6])
    return out


def line_parts(geom: Any, cx: float, cy: float) -> list[list[float]]:
    import shapely

    out = []
    if geom is None or geom.is_empty:
        return out
    for part in shapely.get_parts(geom):
        if part.geom_type == "LineString" and len(part.coords) >= 2:
            out.append(np.round(np.asarray(part.coords, dtype=float)[:, :2] - (cx, cy), DIGITS).ravel().tolist())
        elif part.geom_type in ("MultiLineString", "GeometryCollection"):
            out.extend(line_parts(part, cx, cy))
    return out


def sun_path(day: date, lat: float, lon: float) -> dict[str, Any]:
    """Azimuth (° clockwise from north) / apparent elevation every 30 minutes, 05:00–21:00 local (UTC+3)."""
    rows = []
    h = SUN_FROM_H
    while h <= SUN_TO_H + 1e-9:
        p = es.solar_position(es.local_dt(day, h), lat, lon)
        rows.append({"time": es.hhmm(h), "azimuth": round(p["azimuth"], 2), "elevation": round(p["elevation"], 2),
                     "sun_low": p["elevation"] < es.MIN_ELEVATION_DEG})
        h += SUN_STEP_MIN / 60.0
    return {"date": day.isoformat(), "step_min": SUN_STEP_MIN, "lat": round(lat, 6), "lon": round(lon, 6),
            "min_elevation_deg": es.MIN_ELEVATION_DEG, "times": es.sun_times(day, lat, lon), "path": rows}


class Site3DData:
    """Scene builder with a small LRU cache per (target, radius, truncate)."""

    def __init__(self, shade: Callable[[], Any], roads: Callable[[], Any]):
        self.shade = shade
        self.roads = roads
        self._cache: "OrderedDict[tuple, dict[str, Any]]" = OrderedDict()
        self._lock = threading.RLock()

    def cached(self) -> int:
        return len(self._cache)

    def scene(self, target: dict[str, str], radius: int, truncate: bool = False) -> dict[str, Any]:
        key = (target["type"], target["id"], int(radius), bool(truncate))
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return {**self._cache[key], "cache": "hit"}
        out = self._build(target, radius, truncate)
        with self._lock:
            self._cache[key] = out
            while len(self._cache) > CACHE_MAX:
                self._cache.popitem(last=False)
        return {**out, "cache": "miss"}

    def _build(self, target: dict[str, str], radius: int, truncate: bool) -> dict[str, Any]:
        import shapely

        t0 = time.perf_counter()
        shade = self.shade()
        tg = shade.resolve_target(target)  # LookupError → 404, TargetTooLarge → 413
        geom = tg["geom"]
        c = geom.centroid
        cx, cy = float(c.x), float(c.y)
        region = geom.buffer(radius, quad_segs=8)
        kind = "park"
        if target["type"] == "candidate":
            try:
                kind = str(shade.candidates().loc[target["id"]].get("candidate_type") or "create")
            except Exception:  # noqa: BLE001
                kind = "create"

        # buildings (exploded parts), nearest first
        scene = shade.scene_for(region, pad=0.0)
        idx = scene.query(region)
        dist = shapely.distance(geom, scene.geoms[idx]) if len(idx) else np.array([])
        order = np.argsort(dist, kind="stable")
        idx = idx[order]
        n_total = int(len(idx))
        truncated = False
        if n_total > MAX_BUILDINGS:
            if not truncate:
                raise SceneTooLarge(f"Yarıçap içinde {n_total} bina parçası var; görünüm en çok {MAX_BUILDINGS} parça çizer. "
                                    "Yarıçapı küçültün ya da en yakın binalarla sınırlayın (truncate=true).")
            idx = idx[:MAX_BUILDINGS]
            truncated = True
        geoms = shapely.simplify(scene.geoms[idx], FOOTPRINT_SIMPLIFY_M, preserve_topology=True)
        heights = scene.heights[idx]
        b_rings, b_h, b_dist = [], [], []
        dist_sorted = dist[order][: len(idx)] if len(dist) else dist
        for g, h, d in zip(geoms, heights, dist_sorted):
            rings = polygon_rings(g, cx, cy)
            for r in rings:
                b_rings.append(r)
                b_h.append(round(float(h), 1) if np.isfinite(h) and h > 0 else None)
                b_dist.append(round(float(d), 1))
        missing = [i for i, h in enumerate(b_h) if h is None]
        hv = np.array([h for h in b_h if h is not None], dtype=float)
        bids = scene.building_ids[idx]
        t_build = time.perf_counter()

        # parks within radius (the target park itself is flagged, not repeated)
        parks_out = []
        try:
            parks = shade.parks()
            pidx = parks.sindex.query(region, predicate="intersects")
            for _, row in parks.iloc[pidx].iterrows():
                pid = str(row.get("os_id"))
                if target["type"] == "park" and pid == target["id"]:
                    continue
                clip = es.polygonal(shapely.intersection(row.geometry, region))
                rings = polygon_rings(shapely.simplify(clip, 0.5, preserve_topology=True), cx, cy)
                if rings:
                    name = row.get("name_src")
                    parks_out.append({"id": pid, "name": name if isinstance(name, str) else None, "rings": rings})
        except Exception:  # noqa: BLE001 - parks are context only; their absence is reported
            parks_out = None

        roads_out: list[dict[str, Any]] | None = []
        try:
            roads = self.roads()
            ridx = roads.sindex.query(region, predicate="intersects")
            sub = roads.iloc[ridx]
            clipped = shapely.intersection(sub.geometry.to_numpy(), region)
            clipped = shapely.simplify(clipped, ROAD_SIMPLIFY_M)
            ranks = sub["hierarchy_rank"].to_numpy() if "hierarchy_rank" in sub.columns else [None] * len(sub)
            for g, rk in zip(clipped, ranks):
                for line in line_parts(g, cx, cy):
                    roads_out.append({"rank": int(rk) if rk is not None and np.isfinite(rk) else None, "line": line})
        except Exception:  # noqa: BLE001
            roads_out = None

        bx0, by0, bx1, by1 = region.bounds
        return {
            "target": {"type": target["type"], "id": target["id"], "kind": kind, "label": tg.get("label"),
                       "area_m2": tg["area_m2"], "rings": polygon_rings(geom, cx, cy),
                       "lon": round(tg["lon"], 6), "lat": round(tg["lat"], 6)},
            "origin": {"crs": f"EPSG:{es.ANALYSIS_CRS}", "x": round(cx, 3), "y": round(cy, 3),
                       "note": "Yerel koordinat = EPSG:5253 − hedef ağırlık merkezi (x doğu, y kuzey, metre)."},
            "radius_m": int(radius),
            "extent": [round(bx0 - cx, 1), round(by0 - cy, 1), round(bx1 - cx, 1), round(by1 - cy, 1)],
            "buildings": {
                "rings": b_rings, "h": b_h, "dist": b_dist, "missing": missing,
                "n_parts": len(b_rings), "n_buildings": int(len(np.unique(bids))) if len(bids) else 0,
                "n_missing_height": len(missing), "n_in_radius": n_total, "truncated": truncated,
                "max_parts": MAX_BUILDINGS, "assumed_height_m": ASSUMED_HEIGHT_M,
                "height_stats": ({"min": round(float(hv.min()), 1), "median": round(float(np.median(hv)), 1),
                                  "max": round(float(hv.max()), 1)} if len(hv) else None),
            },
            "parks": parks_out,
            "roads": roads_out,
            "timing_ms": {"buildings": round((t_build - t0) * 1000.0, 1),
                          "total": round((time.perf_counter() - t0) * 1000.0, 1)},
        }
