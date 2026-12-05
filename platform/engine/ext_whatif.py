"""Rapid impact of a new (or closed) park on walking access ("Hızlı Etki: Yeni Park").

Read-only and exploratory. The user draws a park polygon (or a point with an
area, or picks an existing park to close); the module routes it on the same
pedestrian network and with the same costing rules that produced the published
node→facility OD (data contract v2, step D04), and compares the result with the
published baseline. Nothing is optimised, ranked or recommended.

* Graph: Paper 01 A06 pedestrian edges, undirected, parallel edges collapsed to
  the cheapest per weight (A07/D04 rule). Daily mode N0: ``length_m`` at the
  base walking speed (4.5 km/h). Emergency mode N1: ``cost_s_N1_degraded``
  (slope + debris slowdown), as in D04.
* Access: the published facility rule. The site perimeter is sampled every
  50 m, every sample is snapped to its nearest network node and charged its own
  connector at base speed through one virtual source (D02/D04 rule). No route can
  pass through the virtual source.
* Baseline: the per-demand-node minimum over the existing supply of the chosen
  mode, from ``tf_od_node_facility`` (shared with :mod:`engine.ext_sites`). New
  time = min(baseline, time to the new site). Closing a park recomputes the
  baseline of the affected nodes without that facility's OD rows.
* Times are demand-node network times; the building-side connector is not in the
  node cost (D04 rule). Baseline costs beyond the 1800 s OD cutoff are unknown
  (stored as +inf here, reported as "Veri yok"/null, never zero).

All distance and area computation is in EPSG:5253; EPSG:4326 is display only.
"""

from __future__ import annotations

import io
import math
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

P01_DIR = Path("03_data_repository") / "02_interim" / "paper01"
TF_DIR = Path("03_data_repository") / "02_interim" / "thesis_final"
BASE_SPEED_MPS = 4.5 * 1000.0 / 3600.0          # config.WALK_BASE_SPEED_KMH
BOUNDARY_SAMPLE_M = 50.0                         # config.OD_BOUNDARY_SAMPLE_M
OD_CUTOFF_S = 1800.0                             # D04 CUTOFF_S
THRESHOLDS_DEFAULT = (300, 600, 900)
MAX_THRESHOLDS = 4
MIN_THRESHOLD_S = 60
MAX_AREA_M2 = 2_000_000.0
MIN_AREA_M2 = 100.0
MAX_PERIMETER_M = 50_000.0                       # a comb-like polygon must not explode the boundary sampling
MAX_BOUNDARY_SAMPLES = 5000                      # hard cap on perimeter samples; spacing widens beyond it
MAX_VERTICES = 2000
STUDY_INSIDE_SHARE = 0.9
STUDY_TOLERANCE_M = 50.0
NEARBY_M = 400.0
CONNECTOR_REVIEW_M = 200.0                       # D03 conditional_connector_m
CONNECTOR_INSUFFICIENT_M = 500.0                 # D03 insufficient_connector_m
PARK_PICK_M = 30.0
TOP_MAHALLE = 15
MODES = {
    # mode: (OD cost column in tf_od_node_facility, network label)
    "daily": ("cost_s_N0", "N0"),
    "emergency": ("cost_s_N1", "N1"),
}


class WhatIfInvalid(ValueError):
    """Invalid user geometry or parameters (HTTP 422)."""


class WhatIfUnavailable(RuntimeError):
    """A required source table is missing or unreadable (HTTP 503)."""


def _f(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _s(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    text = str(value)
    return text if text and text.lower() not in {"nan", "none", "<na>"} else None


# ---------------------------------------------------------------- pure helpers

def sample_boundary(poly: Any, spacing_m: float = BOUNDARY_SAMPLE_M) -> list[tuple[float, float]]:
    """Points every ~``spacing_m`` along the exterior ring(s) (A07 ``_sample_boundary_points`` rule)."""
    polys = list(poly.geoms) if poly.geom_type == "MultiPolygon" else [poly]
    total = sum(p.exterior.length for p in polys)
    if total / spacing_m > MAX_BOUNDARY_SAMPLES:
        spacing_m = total / MAX_BOUNDARY_SAMPLES  # cap the sample count; spacing widens evenly
    out: list[tuple[float, float]] = []
    for part in polys:
        ring = part.exterior
        length = ring.length
        if length < 1e-6:
            continue
        n = max(1, round(length / spacing_m))
        for d in np.linspace(0.0, length, n, endpoint=False):
            p = ring.interpolate(d)
            out.append((float(p.x), float(p.y)))
    if not out:
        p = poly.representative_point()
        out.append((float(p.x), float(p.y)))
    return out


def collapse_undirected(u: np.ndarray, v: np.ndarray, w: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Drop self loops and keep the cheapest of parallel undirected edges (A07 ``_weighted_graph`` rule)."""
    keep = (u != v) & np.isfinite(w)
    u, v, w = u[keep], v[keep], w[keep]
    lo, hi = np.minimum(u, v), np.maximum(u, v)
    order = np.lexsort((w, hi, lo))
    lo, hi, w = lo[order], hi[order], w[order]
    first = np.ones(len(lo), dtype=bool)
    first[1:] = (lo[1:] != lo[:-1]) | (hi[1:] != hi[:-1])
    return lo[first], hi[first], w[first]


class Graph:
    """Undirected weighted graph as a CSR matrix with one spare row for a virtual source."""

    def __init__(self, n: int, lo: np.ndarray, hi: np.ndarray, w: np.ndarray):
        import scipy.sparse as sp

        self.n = int(n)
        w = np.where(w <= 0, 1e-9, w).astype(np.float64)  # explicit zeros would vanish (D04 rule)
        src = np.concatenate([lo, hi])
        dst = np.concatenate([hi, lo])
        wt = np.concatenate([w, w])
        m = sp.csr_matrix((wt, (src, dst)), shape=(self.n + 1, self.n + 1))
        m.sum_duplicates()
        self.indptr = m.indptr.astype(np.int64)
        self.indices = m.indices.astype(np.int32)
        self.data = m.data
        self.edges = int(len(lo))

    def times_from(self, nodes: np.ndarray, connector_s: np.ndarray, limit: float) -> np.ndarray:
        """Multi-source Dijkstra: cost from the virtual source (entry connectors) to every node, ``inf`` beyond ``limit``."""
        import scipy.sparse as sp
        from scipy.sparse.csgraph import dijkstra

        nodes = np.asarray(nodes, dtype=np.int64)
        conn = np.asarray(connector_s, dtype=np.float64)
        if not len(nodes):
            return np.full(self.n, np.inf)
        # one virtual edge per entry node, cheapest connector kept (D04 ``_min_dupes`` rule)
        order = np.lexsort((conn, nodes))
        nodes, conn = nodes[order], conn[order]
        first = np.ones(len(nodes), dtype=bool)
        first[1:] = nodes[1:] != nodes[:-1]
        nodes, conn = nodes[first], np.where(conn[first] <= 0, 1e-9, conn[first])
        indptr = self.indptr.copy()
        indptr[-1] = indptr[-2] + len(nodes)
        indices = np.concatenate([self.indices, nodes.astype(np.int32)])
        data = np.concatenate([self.data, conn])
        g = sp.csr_matrix((data, indices, indptr), shape=(self.n + 1, self.n + 1))
        dist = dijkstra(g, directed=True, indices=self.n, limit=float(limit))
        return np.asarray(dist[: self.n], dtype=np.float64)


def impact(base: np.ndarray, after: np.ndarray, d: np.ndarray, w: np.ndarray, thresholds: list[int] | tuple[int, ...],
           area_m2: float | None = None) -> dict[str, Any]:
    """Threshold counts for before/after node times (``inf`` = beyond cutoff / unknown).

    Persons gained = within the threshold after but not before; lost = the reverse.
    Mean Δt uses only nodes whose before and after times are both known; persons
    whose before time is beyond the OD cutoff are counted separately (their Δt is
    unknown, never filled).
    """
    base = np.asarray(base, dtype=np.float64)
    after = np.asarray(after, dtype=np.float64)
    d = np.asarray(d, dtype=np.float64)
    wd = d * np.asarray(w, dtype=np.float64)
    both = np.isfinite(base) & np.isfinite(after)
    with np.errstate(invalid="ignore"):
        gain = np.where(both, base - after, np.nan)
    totals = []
    for thr in thresholds:
        b, a = base <= thr, after <= thr
        new, lost = a & ~b, b & ~a
        pop_new = float(d[new].sum())
        known_new = new & both
        known_lost = lost & both
        pk = float(d[known_new].sum())
        pl = float(d[known_lost].sum())
        totals.append({
            "threshold_s": int(thr), "minutes": round(thr / 60, 2),
            "pop_before": float(d[b].sum()), "pop_after": float(d[a].sum()),
            "pop_new": pop_new, "wpop_new": float(wd[new].sum()),
            "pop_lost": float(d[lost].sum()), "wpop_lost": float(wd[lost].sum()),
            "mean_gain_new_s": float((gain[known_new] * d[known_new]).sum() / pk) if pk > 0 else None,
            "mean_loss_lost_s": float((-gain[known_lost] * d[known_lost]).sum() / pl) if pl > 0 else None,
            "pop_new_before_unknown": float(d[new & ~np.isfinite(base)].sum()),
            "pop_lost_after_unknown": float(d[lost & ~np.isfinite(after)].sum()),
            "m2_per_new_person": (float(area_m2) / pop_new) if (area_m2 is not None and pop_new > 0) else None,
        })
    improved = after < base
    worsened = after > base
    ip, wp = float(d[improved].sum()), float(d[worsened].sum())
    ik, wk = improved & both, worsened & both
    ikp, wkp = float(d[ik].sum()), float(d[wk].sum())
    return {
        "totals": totals,
        "improved_pop": ip, "improved_wpop": float(wd[improved].sum()), "improved_nodes": int(improved.sum()),
        "mean_gain_s": float((gain[ik] * d[ik]).sum() / ikp) if ikp > 0 else None,
        "improved_pop_before_unknown": float(d[improved & ~np.isfinite(base)].sum()),
        "worsened_pop": wp, "worsened_wpop": float(wd[worsened].sum()), "worsened_nodes": int(worsened.sum()),
        "mean_loss_s": float((-gain[wk] * d[wk]).sum() / wkp) if wkp > 0 else None,
        "worsened_pop_after_unknown": float(d[worsened & ~np.isfinite(after)].sum()),
    }


def _ring_ok(ring: Any) -> bool:
    return isinstance(ring, list) and len(ring) >= 4 and all(
        isinstance(c, (list, tuple)) and len(c) >= 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in c[:2])
        for c in ring)


def parse_polygon(obj: Any) -> Any:
    """GeoJSON Feature/Polygon/MultiPolygon in EPSG:4326 → valid shapely geometry, else :class:`WhatIfInvalid`."""
    import shapely
    from shapely.geometry import shape

    if isinstance(obj, dict) and obj.get("type") == "Feature":
        obj = obj.get("geometry")
    if not isinstance(obj, dict) or obj.get("type") not in ("Polygon", "MultiPolygon"):
        raise WhatIfInvalid("Geometri bir GeoJSON Polygon olmalı (EPSG:4326).")
    coords = obj.get("coordinates")
    polys = [coords] if obj["type"] == "Polygon" else (coords if isinstance(coords, list) else None)
    if not polys or not all(isinstance(p, list) and p and all(_ring_ok(r) for r in p) for p in polys):
        raise WhatIfInvalid("Çokgen koordinatları geçersiz: her halka en az 4 sonlu [boylam, enlem] çifti içermeli.")
    nverts = sum(len(r) for p in polys for r in p)
    if nverts > MAX_VERTICES:
        raise WhatIfInvalid(f"Çokgen en çok {MAX_VERTICES} köşe içerebilir ({nverts}).")
    for p in polys:
        for r in p:
            for c in r:
                if not (-180 <= c[0] <= 180 and -90 <= c[1] <= 90):
                    raise WhatIfInvalid("Koordinatlar EPSG:4326 boylam/enlem aralığında değil.")
    try:
        geom = shape(obj)
    except Exception as exc:  # noqa: BLE001
        raise WhatIfInvalid(f"Çokgen okunamadı: {exc}") from exc
    if geom.is_empty:
        raise WhatIfInvalid("Çokgen boş.")
    if not geom.is_valid:
        reason = shapely.is_valid_reason(geom)
        if "Self-intersection" in reason or "Ring Self-intersection" in reason:
            raise WhatIfInvalid(f"Çokgen kendini kesiyor; kenarları kesişmeyen bir çokgen çizin ({reason}).")
        raise WhatIfInvalid(f"Çokgen geçerli değil ({reason}).")
    return geom


def to_5253(geom: Any) -> Any:
    from pyproj import Transformer
    from shapely.ops import transform

    tr = _transformer(4326, 5253)
    return transform(tr.transform, geom)


def to_4326(geom: Any) -> Any:
    from shapely.ops import transform

    return transform(_transformer(5253, 4326).transform, geom)


_TRANSFORMERS: dict[tuple[int, int], Any] = {}


def _transformer(a: int, b: int) -> Any:
    from pyproj import Transformer

    key = (a, b)
    if key not in _TRANSFORMERS:
        _TRANSFORMERS[key] = Transformer.from_crs(a, b, always_xy=True)
    return _TRANSFORMERS[key]


def geodesic_area_m2(geom4326: Any) -> float | None:
    try:
        from pyproj import Geod

        area, _ = Geod(ellps="WGS84").geometry_area_perimeter(geom4326)
        return abs(float(area))
    except Exception:  # noqa: BLE001
        return None


def check_site(geom5253: Any, study: Any | None) -> dict[str, Any]:
    """Area and study-area checks in EPSG:5253; raises :class:`WhatIfInvalid`."""
    area = float(geom5253.area)
    perimeter = float(geom5253.length)
    if perimeter > MAX_PERIMETER_M:
        raise WhatIfInvalid(f"Çokgenin çevresi çok uzun: {perimeter / 1000:.1f} km (üst sınır {MAX_PERIMETER_M / 1000:.0f} km); daha yalın bir sınır çizin.")
    if area > MAX_AREA_M2:
        raise WhatIfInvalid(f"Alan çok büyük: {area / 1e6:.2f} km² (üst sınır {MAX_AREA_M2 / 1e6:.0f} km²).")
    if area < MIN_AREA_M2:
        raise WhatIfInvalid(f"Alan çok küçük: {area:.0f} m² (alt sınır {MIN_AREA_M2:.0f} m²).")
    inside = None
    if study is not None:
        inside = float(geom5253.intersection(study).area) / area if area > 0 else 0.0
        if inside < STUDY_INSIDE_SHARE:
            raise WhatIfInvalid(f"Alan çalışma alanının (FUR mahalleleri) dışında: yalnız %{100 * inside:.0f}'i içeride, en az %{100 * STUDY_INSIDE_SHARE:.0f} gerekir.")
    return {"area_m2": area, "inside_share": inside}


# ---------------------------------------------------------------- data adapter

class WhatIfData:
    """Process-wide lazily loaded graph, baseline and context tables."""

    def __init__(self, thesis_root: Path, platform_root: Path, sites: Any = None):
        self.thesis_root = Path(thesis_root)
        self.paper01 = Path(platform_root) / "data" / "paper01"
        self._sites = sites
        self._lock = threading.RLock()
        self._graphs: dict[str, Graph] | None = None
        self._nodes: dict[str, Any] | None = None
        self._ctx: dict[str, Any] | None = None
        self._study: dict[str, Any] | None = None
        self._supply: dict[str, Any] = {}
        self.timings: dict[str, float] = {}
        self._warm_thread: threading.Thread | None = None
        self._warm_error: str | None = None

    # ------------------------------------------------------------ paths
    def _path(self, rel: Path, name: str) -> Path:
        path = self.thesis_root / rel / name
        if not path.is_file():
            raise WhatIfUnavailable(f"Kaynak tablo yok: {rel.as_posix()}/{name}")
        return path

    def _p01(self, name: str) -> Path:
        path = self.paper01 / name
        if not path.is_file():
            raise WhatIfUnavailable(f"Makale 01 kaynağı yok: data/paper01/{name}")
        return path

    def inputs(self) -> list[str]:
        return [
            f"{P01_DIR.as_posix()}/a06_pedestrian_cost_network.parquet",
            f"{TF_DIR.as_posix()}/tf_demand_nodes.parquet",
            f"{TF_DIR.as_posix()}/tf_od_node_facility.parquet",
            f"{TF_DIR.as_posix()}/tf_od_node_facility_daily_extra.parquet",
            f"{TF_DIR.as_posix()}/tf_facilities_existing.parquet",
            f"{TF_DIR.as_posix()}/tf_facilities_existing_daily.parquet",
            f"{TF_DIR.as_posix()}/tf_candidates.parquet",
            "data/paper01/a01_fur_mahalle.parquet",
        ]

    def available(self) -> dict[str, bool]:
        checks = {
            "network": self.thesis_root / P01_DIR / "a06_pedestrian_cost_network.parquet",
            "demand_nodes": self.thesis_root / TF_DIR / "tf_demand_nodes.parquet",
            "od": self.thesis_root / TF_DIR / "tf_od_node_facility.parquet",
            "candidates": self.thesis_root / TF_DIR / "tf_candidates.parquet",
            "mahalle": self.paper01 / "a01_fur_mahalle.parquet",
        }
        return {k: p.is_file() for k, p in checks.items()}

    def sites(self) -> Any:
        if self._sites is None:
            from .ext_sites import SitesData

            self._sites = SitesData(self.thesis_root, self.paper01.parent.parent)
        return self._sites

    def status(self) -> dict[str, Any]:
        return {"graph_ready": self._graphs is not None, "context_ready": self._ctx is not None,
                "baseline_ready": bool(self._sites is not None and getattr(self._sites, "_net", None) is not None),
                "warming": bool(self._warm_thread and self._warm_thread.is_alive()), "error": self._warm_error,
                "timings_s": dict(self.timings), "sources": self.available()}

    def warm(self) -> None:
        with self._lock:
            if self._warm_thread and self._warm_thread.is_alive():
                return
            if self._graphs is not None and self._ctx is not None and getattr(self.sites(), "_net", None) is not None:
                return

            def run() -> None:
                try:
                    self.graphs()
                    self.base()
                    self.context()
                    self._warm_error = None
                except Exception as exc:  # pragma: no cover - surfaced through status()
                    self._warm_error = str(exc)

            self._warm_thread = threading.Thread(target=run, name="ext-whatif-warm", daemon=True)
            self._warm_thread.start()

    # ------------------------------------------------------------ graph
    def graphs(self) -> dict[str, Graph]:
        if self._graphs is not None:
            return self._graphs
        with self._lock:
            if self._graphs is not None:
                return self._graphs
            t0 = time.perf_counter()
            import geopandas as gpd
            import shapely
            from scipy.spatial import cKDTree

            edges = gpd.read_parquet(self._path(P01_DIR, "a06_pedestrian_cost_network.parquet"),
                                     columns=["u", "v", "length_m", "cost_s_N1_degraded", "geometry"])
            if edges.crs is None or edges.crs.to_epsg() != 5253:
                edges = edges.to_crs(epsg=5253)
            u = edges["u"].to_numpy(np.int64)
            v = edges["v"].to_numpy(np.int64)
            node_ids = np.unique(np.concatenate([u, v]))
            ui = np.searchsorted(node_ids, u)
            vi = np.searchsorted(node_ids, v)
            # node coordinates from edge endpoints (A07 ``_node_points``: first occurrence per id)
            geoms = edges.geometry.to_numpy()
            starts = shapely.get_coordinates(shapely.get_point(geoms, 0))
            ends = shapely.get_coordinates(shapely.get_point(geoms, -1))
            xy = np.full((len(node_ids), 2), np.nan)
            all_ix = np.concatenate([ui, vi])
            all_xy = np.vstack([starts, ends])
            _, first = np.unique(all_ix, return_index=True)
            xy[all_ix[first]] = all_xy[first]
            graphs = {}
            for mode, weight in (("daily", edges["length_m"].to_numpy(np.float64) / BASE_SPEED_MPS),
                                 ("emergency", edges["cost_s_N1_degraded"].to_numpy(np.float64))):
                lo, hi, w = collapse_undirected(ui, vi, weight)
                graphs[mode] = Graph(len(node_ids), lo, hi, w)
            self._nodes = {"node_ids": node_ids, "xy": xy, "tree": cKDTree(xy)}
            self._graphs = graphs
            self.timings["graph_load"] = round(time.perf_counter() - t0, 2)
            return graphs

    def nodes(self) -> dict[str, Any]:
        self.graphs()
        assert self._nodes is not None
        return self._nodes

    def base(self) -> dict[str, Any]:
        """Baseline demand-node tables shared with ext_sites, plus their position in the routing graph."""
        net = self.sites().network()
        if "_whatif_gix" not in net:
            node_ids = self.nodes()["node_ids"]
            gix = np.searchsorted(node_ids, net["node_ids"])
            gix = np.clip(gix, 0, len(node_ids) - 1)
            ok = node_ids[gix] == net["node_ids"]
            net["_whatif_gix"] = np.where(ok, gix, -1)
        return net

    # ------------------------------------------------------------ context
    def study(self) -> dict[str, Any]:
        """FUR study area (union of the 391 mahalle, EPSG:5253) and mahalle labels; light, no network needed."""
        if self._study is not None:
            return self._study
        with self._lock:
            if self._study is not None:
                return self._study
            import geopandas as gpd
            import shapely

            mah = gpd.read_parquet(self._p01("a01_fur_mahalle.parquet"), columns=["unit_id", "ilce_key", "mahalle_key", "pop_total", "geometry"])
            mah = mah.to_crs(epsg=5253)
            area = shapely.union_all(shapely.make_valid(mah.geometry.to_numpy())).buffer(STUDY_TOLERANCE_M)
            shapely.prepare(area)
            rp = mah.geometry.representative_point().to_crs(epsg=4326)
            units = {}
            for uid, ilce, mk, x, y in zip(mah["unit_id"], mah["ilce_key"], mah["mahalle_key"], rp.x, rp.y):
                units[str(uid)] = {"ilce": _s(ilce), "mahalle": _s(mk), "lon": round(float(x), 6), "lat": round(float(y), 6)}
            self._study = {"area": area, "units": units, "mahalle": mah[["unit_id", "geometry"]]}
            return self._study

    def context(self) -> dict[str, Any]:
        if self._ctx is not None:
            return self._ctx
        with self._lock:
            if self._ctx is not None:
                return self._ctx
            t0 = time.perf_counter()
            import geopandas as gpd
            import shapely

            st = self.study()
            study, units, mah = st["area"], st["units"], st["mahalle"]
            cand = gpd.read_parquet(self._path(TF_DIR, "tf_candidates.parquet"),
                                    columns=["candidate_id", "candidate_type", "audit_class", "area_m2", "geometry"]).to_crs(epsg=5253)
            cand = cand.reset_index(drop=True)
            cgeoms = cand.geometry.to_numpy()
            parks = self._parks_frames()
            self._ctx = {"study": study, "units": units, "mahalle": mah[["unit_id", "geometry"]],
                         "cand": cand, "cand_tree": shapely.STRtree(cgeoms), "parks": parks}
            self.timings["context_load"] = round(time.perf_counter() - t0, 2)
            return self._ctx

    def _parks_frames(self) -> dict[str, Any]:
        """Existing parks of each mode's supply, with the facility id they are routed under (closing)."""
        import geopandas as gpd
        import shapely

        fac_index = self.base()["fac_index"]
        emerg = gpd.read_parquet(self._path(TF_DIR, "tf_facilities_existing.parquet"),
                                 columns=["facility_id", "name_src", "type_key", "unit_id", "net_area_m2", "geometry"]).to_crs(epsg=5253)
        emerg["routed_id"] = emerg["facility_id"].astype(str).where(emerg["facility_id"].astype(str).isin(fac_index.keys()))
        daily = gpd.read_parquet(self._path(TF_DIR, "tf_facilities_existing_daily.parquet"),
                                 columns=["facility_id", "name_src", "type_key", "unit_id", "net_area_m2", "in_daily_supply",
                                          "upgrade_candidate_id", "geometry"]).to_crs(epsg=5253)
        daily = daily[daily["in_daily_supply"].fillna(False).astype(bool)].copy()
        routed = []
        for fid, upg in zip(daily["facility_id"].astype(str), daily["upgrade_candidate_id"]):
            if fid in fac_index:
                routed.append(fid)
            elif _s(upg) and str(upg) in fac_index:
                routed.append(str(upg))  # same rule as ext_sites: small space routed under its upgrade id
            else:
                routed.append(None)
        daily["routed_id"] = routed
        out = {}
        for mode, frame in (("daily", daily), ("emergency", emerg)):
            frame = frame.reset_index(drop=True)
            out[mode] = {"frame": frame, "tree": shapely.STRtree(frame.geometry.to_numpy()),
                         "ids": set(str(x) for x in frame["routed_id"].dropna())}
        return out

    # ------------------------------------------------------------ closing
    def _supply_rows(self, mode: str) -> dict[str, Any]:
        """Per-demand-node CSR of the baseline supply OD rows (finite cost) for ``mode``."""
        if mode in self._supply:
            return self._supply[mode]
        with self._lock:
            if mode in self._supply:
                return self._supply[mode]
            net = self.base()
            col = MODES[mode][0]
            offsets = net["offsets"]
            nf = len(offsets) - 1
            codes = np.repeat(np.arange(nf, dtype=np.int32), np.diff(offsets))
            ids = self.context()["parks"][mode]["ids"]
            selected = np.zeros(nf, dtype=bool)
            for fid in ids:
                code = net["fac_index"].get(fid)
                if code is not None:
                    selected[code] = True
            cost = net["costs"][col]
            rows = np.nonzero(selected[codes] & np.isfinite(cost))[0]
            node = net["nodes_sorted"][rows]
            order = np.argsort(node, kind="stable")
            rows = rows[order]
            n = len(net["node_ids"])
            node_off = np.zeros(n + 1, dtype=np.int64)
            np.cumsum(np.bincount(node[order], minlength=n), out=node_off[1:])
            self._supply[mode] = {"fac": codes[rows], "cost": cost[rows].astype(np.float64), "node_off": node_off, "selected": selected}
            return self._supply[mode]

    def baseline_without(self, mode: str, facility_id: str) -> tuple[np.ndarray, int]:
        """Baseline node times with one supply facility removed; returns (times, affected node count)."""
        net = self.base()
        base = net["baseline"][mode].astype(np.float64)
        code = net["fac_index"].get(facility_id)
        sup = self._supply_rows(mode)
        if code is None or not sup["selected"][code]:
            raise WhatIfInvalid(f"{facility_id} seçili kipin mevcut arzında değil; kapatma hesaplanamaz.")
        a, b = net["offsets"][code], net["offsets"][code + 1]
        fin = np.isfinite(net["costs"][MODES[mode][0]][a:b])
        aff = np.unique(net["nodes_sorted"][a:b][fin])
        after = base.copy()
        if not len(aff):
            return after, 0
        starts, ends = sup["node_off"][aff], sup["node_off"][aff + 1]
        lens = ends - starts
        idx = np.repeat(starts - np.concatenate([[0], np.cumsum(lens)[:-1]]), lens) + np.arange(lens.sum())
        vals = np.where(sup["fac"][idx] == code, np.inf, sup["cost"][idx])
        seg = np.concatenate([[0], np.cumsum(lens)[:-1]])
        mins = np.minimum.reduceat(vals, seg) if len(vals) else np.full(len(aff), np.inf)
        mins = np.where(lens > 0, mins, np.inf)
        after[aff] = np.maximum(mins, base[aff])  # float32 storage: never below the published baseline
        return after, int(len(aff))

    def park_at(self, lon: float, lat: float, mode: str) -> dict[str, Any] | None:
        import shapely
        from shapely.geometry import Point, mapping

        if mode not in MODES:
            raise WhatIfInvalid("mode daily ya da emergency olmalı.")
        pk = self.context()["parks"][mode]
        pt = to_5253(Point(float(lon), float(lat)))
        hits = pk["tree"].query(pt, predicate="dwithin", distance=PARK_PICK_M)
        if not len(hits):
            return None
        frame = pk["frame"]
        dists = shapely.distance(frame.geometry.to_numpy()[hits], pt)
        i = int(hits[int(np.argmin(dists))])
        r = frame.iloc[i]
        geom = to_4326(r.geometry.simplify(1.0))
        return {"facility_id": str(r["facility_id"]), "routed_id": _s(r["routed_id"]), "name": _s(r.get("name_src")),
                "type": _s(r.get("type_key")), "unit_id": _s(r.get("unit_id")), "area_m2": _f(r.geometry.area),
                "closable": _s(r["routed_id"]) is not None, "geometry": mapping(geom)}

    def _park_by_id(self, park_id: str, mode: str) -> Any:
        frame = self.context()["parks"][mode]["frame"]
        hit = frame[(frame["facility_id"].astype(str) == park_id) | (frame["routed_id"].astype(str) == park_id)]
        if not len(hit):
            raise WhatIfInvalid(f"{park_id} seçili kipin mevcut park arzında bulunamadı.")
        return hit.iloc[0]

    # ------------------------------------------------------------ site access
    def access(self, geom5253: Any, mode: str) -> dict[str, Any]:
        nodes = self.nodes()
        pts = np.asarray(sample_boundary(geom5253))
        dist, idx = nodes["tree"].query(pts, k=1)
        conn_m = np.asarray(dist, dtype=np.float64)
        flag = None
        if float(conn_m.min()) > CONNECTOR_INSUFFICIENT_M:
            flag = "no_network_within_500m"
        elif float(conn_m.min()) > CONNECTOR_REVIEW_M:
            flag = "far_connector"
        return {"nodes": np.asarray(idx, dtype=np.int64), "connector_m": conn_m, "points": int(len(pts)),
                "distinct_nodes": int(len(np.unique(idx))), "min_connector_m": float(conn_m.min()),
                "max_connector_m": float(conn_m.max()), "median_connector_m": float(np.median(conn_m)), "flag": flag}

    # ------------------------------------------------------------ evaluate
    def evaluate(self, *, mode: str = "daily", thresholds: list[int] | None = None, geometry: Any = None,
                 point: Any = None, area_m2: Any = None, close_park_id: str | None = None,
                 with_nodes: bool = True) -> dict[str, Any]:
        t0 = time.perf_counter()
        if mode not in MODES:
            raise WhatIfInvalid("mode daily ya da emergency olmalı.")
        thr = parse_thresholds(thresholds)
        timings: dict[str, float] = {}
        from shapely.geometry import Point, mapping

        # validate the user geometry before any heavy load (cheap 422s)
        check: dict[str, Any] = {}
        g5253 = None
        source = None
        if not close_park_id:
            if geometry is not None:
                g5253 = to_5253(parse_polygon(geometry))
                source = "drawn"
            elif point is not None:
                if not (isinstance(point, (list, tuple)) and len(point) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in point)):
                    raise WhatIfInvalid("point [boylam, enlem] olmalı.")
                a = _f(area_m2)
                if a is None or a <= 0:
                    raise WhatIfInvalid("Nokta ile birlikte pozitif bir alan (m²) girin.")
                if a > MAX_AREA_M2:
                    raise WhatIfInvalid(f"Alan çok büyük: {a / 1e6:.2f} km² (üst sınır {MAX_AREA_M2 / 1e6:.0f} km²).")
                if a < MIN_AREA_M2:
                    raise WhatIfInvalid(f"Alan çok küçük: {a:.0f} m² (alt sınır {MIN_AREA_M2:.0f} m²).")
                center = to_5253(Point(float(point[0]), float(point[1])))
                g5253 = center.buffer(math.sqrt(a / math.pi), quad_segs=16)
                source = "point_area"
            else:
                raise WhatIfInvalid("geometry, point+area_m2 ya da close_park_id gerekli.")
            check = check_site(g5253, self.study()["area"])
        net = self.base()
        graphs = self.graphs()
        self.context()
        timings["load_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        t1 = time.perf_counter()
        d, w = net["d"], net["w"]
        base = net["baseline"][mode].astype(np.float64)
        site: dict[str, Any]
        access_info: dict[str, Any] | None = None

        if close_park_id:
            kind = "close"
            row = self._park_by_id(str(close_park_id), mode)
            routed = _s(row["routed_id"])
            if routed is None:
                raise WhatIfInvalid(f"{close_park_id} için yayımlanmış OD yok; kapatma hesaplanamaz (Veri yok).")
            after, n_aff = self.baseline_without(mode, routed)
            g5253 = row.geometry
            site = {"source": "existing_park", "park_id": str(row["facility_id"]), "routed_id": routed, "name": _s(row.get("name_src")),
                    "type": _s(row.get("type_key")), "od_nodes": n_aff}
            timings["route_ms"] = round((time.perf_counter() - t1) * 1000, 1)
        else:
            kind = "new"
            acc = self.access(g5253, mode)
            access_info = {k: v for k, v in acc.items() if k not in ("nodes", "connector_m")}
            if acc["flag"] == "no_network_within_500m":
                raise WhatIfInvalid("Alanın 500 m yakınında yaya ağı düğümü yok; erişim hesaplanamaz.")
            t2 = time.perf_counter()
            times = graphs[mode].times_from(acc["nodes"], acc["connector_m"] / BASE_SPEED_MPS, float(max(thr)))
            timings["dijkstra_ms"] = round((time.perf_counter() - t2) * 1000, 1)
            gix = net["_whatif_gix"]
            t_new = np.where(gix >= 0, times[np.maximum(gix, 0)], np.inf)
            after = np.minimum(base, t_new)
            site = {"source": source, "inside_share": check["inside_share"]}
            timings["route_ms"] = round((time.perf_counter() - t1) * 1000, 1)
        area = float(g5253.area)
        g4326 = to_4326(g5253)
        c = to_4326(g5253.centroid)
        site.update({"area_m2": area, "area_geodesic_m2": geodesic_area_m2(g4326), "perimeter_m": float(g5253.length),
                     "centroid": [round(c.x, 6), round(c.y, 6)]})
        t3 = time.perf_counter()
        res = impact(base, after, d, w, thr, area if kind == "new" else None)
        changed = (after < base) if kind == "new" else (after > base)
        mahalle = self._mahalle(base, after, changed, net, thr, kind)
        nearby = self._nearby(g5253)
        hull, hull_km2 = self._hull(net["xy"][changed])
        out = {
            "kind": kind, "mode": mode, "network": MODES[mode][1], "od_cost": MODES[mode][0], "thresholds_s": thr,
            "site": site, "access": access_info, **res,
            "mahalle_affected": len(mahalle), "mahalle_top": mahalle[:TOP_MAHALLE],
            "nearby_candidates": nearby, "hull": hull, "hull_area_km2": hull_km2,
            "pop_total": float(d.sum()), "baseline_supply_count": int(net["supply_counts"][mode]),
            "geometry": mapping(g4326),
        }
        if with_nodes:
            out["nodes"] = self._nodes_fc(base, after, changed, net)
        timings["aggregate_ms"] = round((time.perf_counter() - t3) * 1000, 1)
        timings["total_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        out["timings"] = timings
        out["elapsed_ms"] = timings["total_ms"]
        return out

    def _mahalle(self, base: np.ndarray, after: np.ndarray, changed: np.ndarray, net: dict[str, Any], thr: list[int], kind: str) -> list[dict[str, Any]]:
        uc = net["unit_codes"]
        nunits = len(net["units"])
        d = net["d"]
        pop_u = np.bincount(uc, weights=d, minlength=nunits)
        ch_u = np.bincount(uc, weights=d * changed, minlength=nunits)
        both = changed & np.isfinite(base) & np.isfinite(after)
        with np.errstate(invalid="ignore"):
            dt = np.where(both, np.abs(after - base), 0.0)  # shortening (new) or lengthening (close), always >= 0
        dk_u = np.bincount(uc, weights=d * both, minlength=nunits)
        dt_u = np.bincount(uc, weights=d * dt, minlength=nunits)
        per_thr = []
        for t_ in thr:
            per_thr.append(np.bincount(uc, weights=d * (after <= t_), minlength=nunits) - np.bincount(uc, weights=d * (base <= t_), minlength=nunits))
        units = self.study()["units"]
        rows = []
        for i in np.nonzero(ch_u > 0)[0]:
            uid = net["units"][i]
            info = units.get(uid, {})
            rows.append({
                "unit_id": uid, "ilce": info.get("ilce"), "mahalle": info.get("mahalle"), "lon": info.get("lon"), "lat": info.get("lat"),
                "pop": float(pop_u[i]), "affected_pop": float(ch_u[i]),
                "mean_change_s": float(dt_u[i] / dk_u[i]) if dk_u[i] > 0 else None,
                "delta_within": {str(t_): float(per_thr[k][i]) for k, t_ in enumerate(thr)},
                "share_affected": float(ch_u[i] / pop_u[i]) if pop_u[i] > 0 else None,
            })
        rows.sort(key=lambda r: -r["affected_pop"])
        return rows

    def _nearby(self, g5253: Any) -> list[dict[str, Any]]:
        import shapely
        from shapely.geometry import mapping

        ctx = self.context()
        cand = ctx["cand"]
        hits = ctx["cand_tree"].query(g5253, predicate="dwithin", distance=NEARBY_M)
        out = []
        if not len(hits):
            return out
        geoms = cand.geometry.to_numpy()[hits]
        dist = shapely.distance(geoms, g5253)
        inter = shapely.area(shapely.intersection(geoms, g5253))
        site_area = float(g5253.area)
        order = np.argsort(dist, kind="stable")[:40]
        for k in order:
            r = cand.iloc[int(hits[k])]
            gi = to_4326(geoms[k].simplify(1.0))
            out.append({"id": str(r["candidate_id"]), "type": _s(r["candidate_type"]), "audit": _s(r["audit_class"]),
                        "area_m2": _f(r["area_m2"]), "dist_m": round(float(dist[k]), 1),
                        "overlap_share_of_site": round(float(inter[k]) / site_area, 4) if site_area > 0 else None,
                        "overlaps": bool(inter[k] > 0), "geometry": mapping(gi)})
        return out

    def _hull(self, xy: np.ndarray) -> tuple[dict[str, Any] | None, float | None]:
        import shapely
        from shapely.geometry import mapping

        if len(xy) < 3:
            return None, None
        h = shapely.convex_hull(shapely.multipoints(xy))
        if h.geom_type != "Polygon":
            return None, None
        return mapping(to_4326(h.simplify(5.0))), round(float(h.area) / 1e6, 4)

    def _nodes_fc(self, base: np.ndarray, after: np.ndarray, changed: np.ndarray, net: dict[str, Any]) -> dict[str, Any]:
        idx = np.nonzero(changed)[0]
        feats = []
        if len(idx):
            xs, ys = _transformer(5253, 4326).transform(net["xy"][idx, 0], net["xy"][idx, 1])
            for k, i in enumerate(idx):
                b, a = base[i], after[i]
                feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(float(xs[k]), 6), round(float(ys[k]), 6)]},
                              "properties": {"d": round(float(net["d"][i]), 2), "base_s": round(float(b), 1) if math.isfinite(b) else None,
                                             "after_s": round(float(a), 1) if math.isfinite(a) else None,
                                             "dt_s": round(float(a - b), 1) if (math.isfinite(a) and math.isfinite(b)) else None,
                                             "unit_id": net["units"][net["unit_codes"][i]]}})
        return {"type": "FeatureCollection", "features": feats}


def parse_thresholds(values: Any) -> list[int]:
    if values is None:
        return list(THRESHOLDS_DEFAULT)
    if not isinstance(values, (list, tuple)) or not values:
        raise WhatIfInvalid("thresholds bir sayı listesi olmalı.")
    out = []
    for v in values:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise WhatIfInvalid("thresholds yalnız sayı içermeli.")
        iv = int(round(v))
        if iv < MIN_THRESHOLD_S or iv > OD_CUTOFF_S:
            raise WhatIfInvalid(f"Eşikler {MIN_THRESHOLD_S}–{int(OD_CUTOFF_S)} s arasında olmalı (yayımlanmış OD kesimi).")
        out.append(iv)
    out = sorted(set(out))
    if len(out) > MAX_THRESHOLDS:
        raise WhatIfInvalid(f"En çok {MAX_THRESHOLDS} eşik.")
    return out


# ---------------------------------------------------------------- PDF

PDF_STRINGS = {
    "tr": {
        "title_new": "Hızlı Etki: Yeni Park", "title_close": "Hızlı Etki: Park Kapatma",
        "badge": "Keşifsel · tez sonucu değil",
        "mode.daily": "Gündelik park erişimi (N0, 4,5 km/sa)", "mode.emergency": "Afet toplanma (N1, eğim + enkaz yavaşlaması)",
        "site.drawn": "çizilen çokgen", "site.point_area": "nokta + alan (daire)", "site.existing_park": "mevcut park",
        "area": "Alan (EPSG:5253)", "area_geod": "Jeodezik alan (WGS84)", "access": "Erişim noktası / düğüm",
        "conn": "Bağlantı uzunluğu en az / orta", "date": "Tarih", "mode": "Kip",
        "h.kpi": "Eşik bazında etki", "h.mahalle": "En çok etkilenen mahalleler", "h.assume": "Varsayımlar ve köken",
        "col.thr": "Eşik", "col.new": "Yeni erişen kişi", "col.wnew": "Ağırlıklı (d·w)", "col.lost": "Erişimi kaybeden",
        "col.wlost": "Ağırlıklı kayıp", "col.dt": "Ort. kısalma (s)", "col.dtl": "Ort. uzama (s)", "col.m2": "m² / yeni kişi", "col.after": "Eşik içinde (sonra)",
        "col.mah": "İlçe · mahalle", "col.aff": "Etkilenen kişi", "col.share": "Mahalle payı",
        "col.mgain": "Ort. kısalma (s)", "col.mloss": "Ort. uzama (s)", "col.dw": "Eşik içi Δ ({m} dk)",
        "min": "{m} dk", "no_mahalle": "Etkilenen mahalle yok.", "map.title": "EPSG:5253 · TUREF/TM27",
        "map.north": "K", "map.site": "Alan", "map.nodes_new": "Süresi kısalan talep düğümü (Δt, s)",
        "map.nodes_close": "Süresi uzayan talep düğümü (Δt, s)", "map.cand": "Model adayı (400 m)",
        "improved": "Süresi kısalan nüfus {p} · ortalama kazanç {g} s", "worsened": "Süresi uzayan nüfus {p} · ortalama artış {g} s",
        "nearby": "400 m içinde model adayı: {n} (çakışan {o})",
        "flag.far_connector": "Uyarı: en yakın ağ düğümü 200 m'den uzak; erişim süresi temkinli okunmalı.",
        "a1": "Ağ: A06 yaya ağı, yönsüz, paralel kenarlarda en ucuz kenar (D04 kuralı); gündelik N0 = uzunluk / 4,5 km/sa, afet N1 = cost_s_N1_degraded.",
        "a2": "Erişim: çevre 50 m aralıkla örneklenir, her nokta en yakın ağ düğümüne bağlanır, bağlantı 4,5 km/sa ile ücretlendirilir (yayımlanmış tesis kuralı).",
        "a3": "Önce = yayımlanmış OD'den mevcut arza en kısa süre (1800 s kesim); sonra = min(önce, yeni alana süre). Kapasite, atama ve U/C/R/Q yeniden hesaplanmaz.",
        "a4": "Nüfus = ağ düğümüne aktarılmış bina nüfusu (d_n); ağırlıklı nüfus d_n × w_n. 1800 s ötesi süreler bilinmiyor (Veri yok), sıfırla doldurulmaz.",
        "a5": "Kapatmada yalnız o tesisin OD satırları çıkarılır; diğer tesisler yayımlanmış süreleriyle kalır.",
        "prov": "Kaynaklar: {inputs}", "gen": "Üretildi: {ts} · PARETİZ · salt okunur", "nd": "Veri yok",
    },
    "en": {
        "title_new": "Rapid Impact: New Park", "title_close": "Rapid Impact: Park Closure",
        "badge": "Exploratory · not a thesis result",
        "mode.daily": "Everyday park access (N0, 4.5 km/h)", "mode.emergency": "Emergency assembly (N1, slope + debris slowdown)",
        "site.drawn": "drawn polygon", "site.point_area": "point + area (circle)", "site.existing_park": "existing park",
        "area": "Area (EPSG:5253)", "area_geod": "Geodesic area (WGS84)", "access": "Access points / nodes",
        "conn": "Connector length min / median", "date": "Date", "mode": "Mode",
        "h.kpi": "Impact by threshold", "h.mahalle": "Most affected neighbourhoods", "h.assume": "Assumptions and provenance",
        "col.thr": "Threshold", "col.new": "Newly served persons", "col.wnew": "Weighted (d·w)", "col.lost": "Persons losing access",
        "col.wlost": "Weighted loss", "col.dt": "Mean shortening (s)", "col.dtl": "Mean lengthening (s)", "col.m2": "m² / new person", "col.after": "Within threshold (after)",
        "col.mah": "District · neighbourhood", "col.aff": "Affected persons", "col.share": "Share of mahalle",
        "col.mgain": "Mean shortening (s)", "col.mloss": "Mean lengthening (s)", "col.dw": "Δ within ({m} min)",
        "min": "{m} min", "no_mahalle": "No neighbourhood affected.", "map.title": "EPSG:5253 · TUREF/TM27",
        "map.north": "N", "map.site": "Site", "map.nodes_new": "Demand node with shorter time (Δt, s)",
        "map.nodes_close": "Demand node with longer time (Δt, s)", "map.cand": "Model candidate (400 m)",
        "improved": "Persons with a shorter time {p} · mean gain {g} s", "worsened": "Persons with a longer time {p} · mean increase {g} s",
        "nearby": "Model candidates within 400 m: {n} (overlapping {o})",
        "flag.far_connector": "Note: the nearest network node is over 200 m away; read access times with care.",
        "a1": "Network: A06 pedestrian network, undirected, cheapest of parallel edges (D04 rule); daily N0 = length / 4.5 km/h, emergency N1 = cost_s_N1_degraded.",
        "a2": "Access: perimeter sampled every 50 m, each point snapped to its nearest network node, connector charged at 4.5 km/h (published facility rule).",
        "a3": "Before = shortest time to the existing supply from the published OD (1800 s cutoff); after = min(before, time to the new site). Capacity, allocation and U/C/R/Q are not recomputed.",
        "a4": "Population = building population snapped to network nodes (d_n); weighted = d_n × w_n. Times beyond 1800 s are unknown (No data), never zero-filled.",
        "a5": "Closing removes only that facility's OD rows; every other facility keeps its published times.",
        "prov": "Sources: {inputs}", "gen": "Generated: {ts} · PARETİZ · read-only", "nd": "No data",
    },
}


def _num(value: Any, digits: int, lang: str) -> str:
    if value is None:
        return PDF_STRINGS[lang]["nd"]
    text = f"{value:,.{digits}f}"
    if lang == "tr":
        text = text.replace(",", "§").replace(".", ",").replace("§", ".")
    return text


def _title_tr(s: str | None) -> str:
    if not s:
        return ""
    low = s.replace("I", "ı").replace("İ", "i").lower()
    return " ".join(w[:1].replace("i", "İ").replace("ı", "I").upper() + w[1:] for w in low.split())


def _report_map(result: dict[str, Any], mahalle: Any, lang: str) -> io.BytesIO:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from shapely.geometry import shape

    L = PDF_STRINGS[lang]
    site = to_5253(shape(result["geometry"]))
    feats = (result.get("nodes") or {}).get("features") or []
    tr = _transformer(4326, 5253)
    fig, ax = plt.subplots(figsize=(7.2, 4.8), dpi=160)
    ax.set_facecolor("#f7f3ec")
    xs = ys = np.array([])
    if feats:
        lon = np.array([f["geometry"]["coordinates"][0] for f in feats])
        lat = np.array([f["geometry"]["coordinates"][1] for f in feats])
        xs, ys = tr.transform(lon, lat)
    sx0, sy0, sx1, sy1 = site.bounds
    xmin, ymin = min([sx0, *list(xs)]) if len(xs) else sx0, min([sy0, *list(ys)]) if len(ys) else sy0
    xmax, ymax = max([sx1, *list(xs)]) if len(xs) else sx1, max([sy1, *list(ys)]) if len(ys) else sy1
    pad = max(xmax - xmin, ymax - ymin) * 0.08 + 120
    xmin, xmax, ymin, ymax = xmin - pad, xmax + pad, ymin - pad, ymax + pad
    ratio = 1.5  # axes width / height after the colour bar; fill the frame instead of a narrow strip
    w_, h_ = xmax - xmin, ymax - ymin
    if w_ / h_ < ratio:
        extra = (h_ * ratio - w_) / 2
        xmin, xmax = xmin - extra, xmax + extra
    else:
        extra = (w_ / ratio - h_) / 2
        ymin, ymax = ymin - extra, ymax + extra
    if mahalle is not None:
        from shapely.geometry import box

        sub = mahalle[mahalle.intersects(box(xmin, ymin, xmax, ymax))]
        if len(sub):
            sub.plot(ax=ax, facecolor="none", edgecolor="#cbbfae", linewidth=0.4, zorder=1)
    for c in result.get("nearby_candidates") or []:
        g = to_5253(shape(c["geometry"]))
        for part in (g.geoms if hasattr(g, "geoms") else [g]):
            if part.geom_type == "Polygon":
                x, y = part.exterior.xy
                ax.plot(x, y, color="#9a6fb0", linewidth=0.7, linestyle="--", zorder=2)
    close = result["kind"] == "close"
    if len(xs):
        dt = np.array([(-(f["properties"]["dt_s"]) if not close else f["properties"]["dt_s"]) if f["properties"]["dt_s"] is not None else np.nan for f in feats], dtype=float)
        known = np.isfinite(dt)
        size = np.clip(np.array([f["properties"]["d"] for f in feats], dtype=float), 1, 400) ** 0.5 * 1.4 + 2
        if (~known).any():
            ax.scatter(xs[~known], ys[~known], s=size[~known], facecolor="none", edgecolor="#6f665c", linewidth=0.4, zorder=3)
        if known.any():
            from matplotlib.colors import LinearSegmentedColormap

            base_cmap = plt.get_cmap("Reds" if close else "YlGnBu")
            cmap = LinearSegmentedColormap.from_list("wi", base_cmap(np.linspace(0.3, 1.0, 64)))  # light end stays visible
            sc = ax.scatter(xs[known], ys[known], c=dt[known], s=size[known], cmap=cmap, vmin=0,
                            vmax=max(30.0, float(np.nanpercentile(dt[known], 95))), edgecolor="#2d2925", linewidth=0.2, zorder=4)
            cb = fig.colorbar(sc, ax=ax, fraction=0.03, pad=0.01)
            cb.ax.tick_params(labelsize=6)
            cb.set_label(L["map.nodes_close" if close else "map.nodes_new"], fontsize=6.5)
    for part in (site.geoms if hasattr(site, "geoms") else [site]):
        x, y = part.exterior.xy
        ax.fill(x, y, facecolor="#c96e52" if close else "#14756a", alpha=0.35, zorder=5)
        ax.plot(x, y, color="#2d2925", linewidth=1.1, zorder=6)
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_color("#e3d7c6")
    span = xmax - xmin
    nice = next((v for v in (50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000) if v >= span / 6), 10000)
    x0, y0 = xmin + span * 0.04, ymin + (ymax - ymin) * 0.05
    ax.plot([x0, x0 + nice], [y0, y0], color="#2d2925", linewidth=2.2, solid_capstyle="butt", zorder=7)
    ax.text(x0 + nice / 2, y0 + (ymax - ymin) * 0.015, _num(nice, 0, lang) + " m", ha="center", va="bottom", fontsize=7, color="#2d2925", zorder=7)
    ax.annotate(L["map.north"], xy=(0.96, 0.95), xytext=(0.96, 0.81), xycoords="axes fraction", ha="center", fontsize=8, fontweight="bold",
                arrowprops={"arrowstyle": "-|>", "color": "#2d2925", "lw": 1.2})
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    handles = [Patch(facecolor="#c96e52" if close else "#14756a", alpha=0.5, edgecolor="#2d2925", label=L["map.site"]),
               Line2D([], [], color="#9a6fb0", linestyle="--", label=L["map.cand"])]
    ax.legend(handles=handles, loc="lower right", fontsize=6.5, frameon=True, facecolor="white", edgecolor="#e3d7c6")
    ax.set_title(L["map.title"], fontsize=7, color="#6f665c", loc="left")
    buf = io.BytesIO()
    fig.tight_layout(pad=0.3)
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def build_report(result: dict[str, Any], inputs: list[str], lang: str = "tr", mahalle: Any = None) -> bytes:
    """One-page A4 PDF of an evaluation (ReportLab + DejaVu font as in :mod:`engine.scorecard`)."""
    from xml.sax.saxutils import escape as xe

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, KeepInFrame, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from .scorecard import INK, MUTED, TEAL, TERRA, _fonts, _table_style

    lang = "en" if str(lang).lower().startswith("en") else "tr"
    L = PDF_STRINGS[lang]
    body, bold = _fonts()
    st = {
        "title": ParagraphStyle("t", fontName=bold, fontSize=15, leading=18, textColor=INK),
        "sub": ParagraphStyle("s", fontName=body, fontSize=8, leading=10.5, textColor=MUTED),
        "h": ParagraphStyle("h", fontName=bold, fontSize=9.5, leading=12, textColor=TEAL, spaceBefore=4, spaceAfter=2),
        "p": ParagraphStyle("p", fontName=body, fontSize=7.6, leading=9.8, textColor=INK),
        "small": ParagraphStyle("sm", fontName=body, fontSize=6.4, leading=8.2, textColor=INK),
        "badge": ParagraphStyle("b", fontName=bold, fontSize=8.5, leading=11, textColor=colors.white),
        "head": ParagraphStyle("hc", fontName=bold, fontSize=6.8, leading=8, textColor=INK),
    }
    hd = lambda cells: [Paragraph(xe(c), st["head"]) for c in cells]  # noqa: E731 - wrapped header cells
    close = result["kind"] == "close"
    site = result["site"]
    story: list[Any] = []
    story.append(Paragraph(xe(L["title_close" if close else "title_new"]), st["title"]))
    now = datetime.now(timezone.utc).astimezone()
    name = (" · " + site["name"]) if site.get("name") else ""
    pid = (" · " + site["park_id"]) if site.get("park_id") else ""
    story.append(Paragraph(xe(f"{L['mode']}: {L['mode.' + result['mode']]} · {L['site.' + site['source']]}{pid}{name} · "
                              f"{L['date']}: {now.strftime('%d.%m.%Y %H:%M' if lang == 'tr' else '%Y-%m-%d %H:%M')}"), st["sub"]))
    badge = Table([[Paragraph(xe(L["badge"]), st["badge"])]], colWidths=[182 * mm])
    badge.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TERRA), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story += [Spacer(1, 3), badge, Spacer(1, 3)]
    story.append(Image(_report_map(result, mahalle, lang), width=182 * mm, height=121 * mm))
    acc = result.get("access") or {}
    facts = [f"{L['area']}: {_num(site.get('area_m2'), 0, lang)} m²", f"{L['area_geod']}: {_num(site.get('area_geodesic_m2'), 0, lang)} m²"]
    if acc:
        facts.append(f"{L['access']}: {acc.get('points')} / {acc.get('distinct_nodes')}")
        facts.append(f"{L['conn']}: {_num(acc.get('min_connector_m'), 0, lang)} / {_num(acc.get('median_connector_m'), 0, lang)} m")
    if close:
        facts.append(L["worsened"].format(p=_num(result.get("worsened_pop"), 0, lang), g=_num(result.get("mean_loss_s"), 0, lang)))
    else:
        facts.append(L["improved"].format(p=_num(result.get("improved_pop"), 0, lang), g=_num(result.get("mean_gain_s"), 0, lang)))
    nb = result.get("nearby_candidates") or []
    facts.append(L["nearby"].format(n=len(nb), o=sum(1 for c in nb if c.get("overlaps"))))
    story.append(Paragraph(xe(" · ".join(facts)), st["p"]))
    if acc.get("flag") == "far_connector":
        story.append(Paragraph(xe(L["flag.far_connector"]), st["p"]))
    story.append(Paragraph(xe(L["h.kpi"]), st["h"]))
    if close:
        head = [L["col.thr"], L["col.lost"], L["col.wlost"], L["col.dtl"], L["col.after"]]
        rows = [hd(head)] + [[L["min"].format(m=_num(t["minutes"], 0, lang)), _num(t["pop_lost"], 0, lang), _num(t["wpop_lost"], 1, lang),
                          _num(t["mean_loss_lost_s"], 0, lang), _num(t["pop_after"], 0, lang)] for t in result["totals"]]
        widths = [30 * mm, 38 * mm, 38 * mm, 34 * mm, 42 * mm]
    else:
        head = [L["col.thr"], L["col.new"], L["col.wnew"], L["col.dt"], L["col.m2"], L["col.after"]]
        rows = [hd(head)] + [[L["min"].format(m=_num(t["minutes"], 0, lang)), _num(t["pop_new"], 0, lang), _num(t["wpop_new"], 1, lang),
                          _num(t["mean_gain_new_s"], 0, lang), _num(t["m2_per_new_person"], 1, lang), _num(t["pop_after"], 0, lang)]
                         for t in result["totals"]]
        widths = [24 * mm, 32 * mm, 30 * mm, 28 * mm, 30 * mm, 38 * mm]
    kt = Table(rows, colWidths=widths)
    kt.setStyle(_table_style(body, bold, size=7.2, pad=1.6))
    story.append(kt)
    story.append(Paragraph(xe(L["h.mahalle"]), st["h"]))
    top = (result.get("mahalle_top") or [])[:10]
    if top:
        thr_mid = result["thresholds_s"][min(1, len(result["thresholds_s"]) - 1)]
        mrows = [hd([L["col.mah"], L["col.aff"], L["col.share"], L["col.mloss" if close else "col.mgain"], L["col.dw"].format(m=_num(thr_mid / 60, 0, lang))])]
        for m in top:
            place = " · ".join(x for x in (_title_tr(m.get("ilce")), _title_tr(m.get("mahalle"))) if x) or m["unit_id"]
            share = m.get("share_affected")
            mrows.append([Paragraph(xe(place), st["small"]), _num(m["affected_pop"], 0, lang),
                          (_num(100 * share, 1, lang) + " %") if share is not None else L["nd"],
                          _num(m.get("mean_change_s"), 0, lang), _num(m["delta_within"].get(str(thr_mid)), 0, lang)])
        mt = Table(mrows, colWidths=[70 * mm, 28 * mm, 24 * mm, 24 * mm, 36 * mm])
        mt.setStyle(_table_style(body, bold, size=6.8, pad=1.2))
        story.append(mt)
    else:
        story.append(Paragraph(xe(L["no_mahalle"]), st["p"]))
    story.append(Paragraph(xe(L["h.assume"]), st["h"]))
    for key in ("a1", "a2", "a3", "a4") + (("a5",) if close else ()):
        story.append(Paragraph("• " + xe(L[key]), st["small"]))
    story.append(Paragraph(xe(L["prov"].format(inputs=", ".join(Path(i).name for i in inputs))), st["small"]))
    story.append(Paragraph(xe(L["gen"].format(ts=datetime.now(timezone.utc).isoformat(timespec="seconds")) + " · " + L["badge"]), st["small"]))
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=L["title_close" if close else "title_new"], author="PARETİZ", lang="en-GB" if lang == "en" else "tr-TR")
    doc.build([KeepInFrame(doc.width - 6, doc.height - 6, story, mode="shrink")])
    return buffer.getvalue()
