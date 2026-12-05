"""Cool walk ("Serin Yürüyüş") — shortest vs. shade-seeking walking route to a park.

Read-only and exploratory; nothing is ranked or recommended, the user compares.

* Network: Paper 01 A06 pedestrian edges on the node index of
  :class:`engine.ext_whatif.WhatIfData` (undirected, parallel edges collapsed to
  the shortest), daily mode N0 = ``length_m`` / 4.5 km/h, as in ext_whatif/D04.
* Origin: the clicked point snapped to its nearest network node; the connector
  is charged at 4.5 km/h. Destination: a park (``os_id``) or a model candidate;
  its perimeter is sampled every 50 m and every sample is snapped to a node with
  its own connector (ext_whatif / D04 access rule). The default destination is
  the everyday-supply park with the lowest network time.
* Shade: the building-prism shadows of :mod:`engine.ext_shade` (same scene,
  same sun position). Every edge is sampled every ~10 m; a sample is shaded when
  the ray from it towards the sun, with the horizontal length h·cot(E) of a
  building, crosses that building's footprint — the point form of the same
  prism model, exact for ground-level points. Steps with the sun below 3° have
  no direct sun; routes are then not shade-weighted (flagged, never 0).
* Routes inside a corridor (buffer around the origin–destination segment):
  route 1 minimises time t; route 2 ("serin rota") minimises
  t·(1 + λ·sunlit_fraction). Connectors are not shade-weighted.

Trees, arcades and awnings are not modelled: the shade here is building shade only.
"""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict
from datetime import date
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from engine import ext_shade as es
from engine.ext_whatif import BASE_SPEED_MPS, BOUNDARY_SAMPLE_M, P01_DIR, TF_DIR, WhatIfData, sample_boundary

SAMPLE_M = 10.0
LAMBDAS = (0.0, 0.5, 1.0, 2.0)
DEFAULT_LAMBDA = 1.0
CORRIDOR_MIN_M = 300.0
CORRIDOR_MAX_M = 1500.0
MAX_OD_M = 4000.0
NEAREST_PARK_RADIUS_M = 1500.0
NEAREST_PARK_LIMIT_S = 1800.0
MAX_ORIGIN_SNAP_M = 300.0
ACCESS_LIMIT_S = 600.0
ACCESS_SAMPLE = 200
ACCESS_DATE = (7, 25)
ACCESS_HOUR = 15.0
LOW_SHADE = 0.2
CACHE_MAX = 24


class CoolWalkInvalid(ValueError):
    """Invalid user input (HTTP 422)."""


# --------------------------------------------------------------------------
# Pure helpers (tested on synthetic data)
# --------------------------------------------------------------------------

def shaded_points(scene: es.Scene, xs: np.ndarray, ys: np.ndarray, azimuth: float, elevation: float,
                  cap: float = es.MAX_SHADOW_M) -> np.ndarray | None:
    """Boolean shade of ground points under the prism model; ``None`` when the sun is below the threshold."""
    import shapely

    xs = np.asarray(xs, dtype=float)
    ys = np.asarray(ys, dtype=float)
    if elevation < es.MIN_ELEVATION_DEG:
        return None
    out = np.zeros(len(xs), dtype=bool)
    if not len(xs) or scene.hmax <= 0:
        return out
    tan_e = math.tan(math.radians(elevation))
    az = math.radians(azimuth)
    ux, uy = math.sin(az), math.cos(az)  # towards the sun
    reach = min(cap, scene.hmax / tan_e)
    rays = shapely.linestrings(np.stack([np.column_stack([xs, ys]), np.column_stack([xs + reach * ux, ys + reach * uy])], axis=1))
    pi, bi = scene.tree.query(rays, predicate="intersects")
    if not len(pi):
        return out
    ok = scene.valid[bi]
    pi, bi = pi[ok], bi[ok]
    length = np.minimum(cap, scene.heights[bi] / tan_e)
    seg = shapely.linestrings(np.stack([np.column_stack([xs[pi], ys[pi]]),
                                        np.column_stack([xs[pi] + length * ux, ys[pi] + length * uy])], axis=1))
    hit = shapely.intersects(seg, scene.geoms[bi])
    out[pi[hit]] = True
    return out


def edge_samples(geoms: np.ndarray, spacing: float = SAMPLE_M) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Midpoint samples every ~``spacing`` along each line: (x, y, edge index)."""
    import shapely

    geoms = np.asarray(geoms, dtype=object)
    if not len(geoms):
        return np.array([]), np.array([]), np.array([], dtype=np.int64)
    length = shapely.length(geoms)
    n = np.maximum(1, np.ceil(length / spacing).astype(np.int64))
    owner = np.repeat(np.arange(len(geoms)), n)
    start = np.concatenate([[0], np.cumsum(n)[:-1]])
    k = np.arange(n.sum()) - np.repeat(start, n)
    frac = (k + 0.5) / n[owner]
    pts = shapely.line_interpolate_point(geoms[owner], frac, normalized=True)
    xy = shapely.get_coordinates(pts)
    return xy[:, 0], xy[:, 1], owner


def edge_shade(scene: es.Scene, geoms: np.ndarray, azimuth: float, elevation: float,
               spacing: float = SAMPLE_M) -> np.ndarray | None:
    """Shaded fraction of each edge (share of its samples in shade); ``None`` when the sun is too low."""
    xs, ys, owner = edge_samples(geoms, spacing)
    flags = shaded_points(scene, xs, ys, azimuth, elevation)
    if flags is None:
        return None
    n = np.bincount(owner, minlength=len(geoms)).astype(float)
    s = np.bincount(owner, weights=flags.astype(float), minlength=len(geoms))
    return np.where(n > 0, s / np.maximum(n, 1), 0.0)


def _csr(n: int, lo: np.ndarray, hi: np.ndarray, w: np.ndarray, extra_src: int | None = None,
         extra_nodes: np.ndarray | None = None, extra_w: np.ndarray | None = None):
    import scipy.sparse as sp

    w = np.where(w <= 0, 1e-9, w).astype(float)
    src = np.concatenate([lo, hi])
    dst = np.concatenate([hi, lo])
    wt = np.concatenate([w, w])
    size = n
    if extra_src is not None:
        size = n + 1
        src = np.concatenate([src, np.full(len(extra_nodes), n)])
        dst = np.concatenate([dst, extra_nodes])
        wt = np.concatenate([wt, np.where(extra_w <= 0, 1e-9, extra_w)])
    m = sp.coo_matrix((wt, (src, dst)), shape=(size, size)).tocsr()
    # duplicates: keep the minimum (coo→csr sums them), so rebuild with min
    if m.nnz != len(wt):
        order = np.lexsort((wt, dst, src))
        s2, d2, w2 = src[order], dst[order], wt[order]
        first = np.ones(len(s2), dtype=bool)
        first[1:] = (s2[1:] != s2[:-1]) | (d2[1:] != d2[:-1])
        m = sp.csr_matrix((w2[first], (s2[first], d2[first])), shape=(size, size))
    return m


def best_route(n: int, lo: np.ndarray, hi: np.ndarray, w: np.ndarray, origin: int, dst_nodes: np.ndarray,
               dst_extra: np.ndarray) -> tuple[list[int], float, int, int] | None:
    """Least-cost path from ``origin`` to any of ``dst_nodes`` (+ its extra cost).

    Returns (edge ids, cost, end node, index of the chosen destination entry)."""
    from scipy.sparse.csgraph import dijkstra

    m = _csr(n, lo, hi, w)
    dist, pred = dijkstra(m, directed=False, indices=int(origin), return_predecessors=True)
    total = dist[dst_nodes] + dst_extra
    if not len(total) or not np.isfinite(total).any():
        return None
    k = int(np.argmin(total))
    end = int(dst_nodes[k])
    path_nodes = [end]
    while path_nodes[-1] != origin:
        p = int(pred[path_nodes[-1]])
        if p < 0:
            return None
        path_nodes.append(p)
    path_nodes.reverse()
    return _edges_of(path_nodes, lo, hi, w), float(total[k]), end, k


def _edges_of(path_nodes: Sequence[int], lo: np.ndarray, hi: np.ndarray, w: np.ndarray) -> list[int]:
    """Edge ids along a node path (cheapest edge per node pair)."""
    if len(path_nodes) < 2:
        return []
    a = np.minimum(lo, hi)
    b = np.maximum(lo, hi)
    key = a.astype(np.int64) * (int(max(a.max(), b.max())) + 1) + b
    order = np.lexsort((w, key))
    ks = key[order]
    out = []
    mx = int(max(a.max(), b.max())) + 1
    for u, v in zip(path_nodes[:-1], path_nodes[1:]):
        q = min(u, v) * mx + max(u, v)
        i = int(np.searchsorted(ks, q))
        out.append(int(order[i]))
    return out


def cool_weights(time_s: np.ndarray, shaded: np.ndarray | None, lam: float) -> np.ndarray:
    """t·(1 + λ·sunlit); without direct sun the weights stay the plain times."""
    if shaded is None or lam <= 0:
        return np.asarray(time_s, dtype=float)
    return np.asarray(time_s, dtype=float) * (1.0 + lam * (1.0 - np.asarray(shaded, dtype=float)))


def parse_lambda(value: Any) -> float:
    if value is None:
        return DEFAULT_LAMBDA
    try:
        lam = float(value)
    except (TypeError, ValueError) as exc:
        raise CoolWalkInvalid("lambda 0, 0.5, 1 veya 2 olmalıdır.") from exc
    if isinstance(value, bool) or lam not in LAMBDAS:
        raise CoolWalkInvalid("lambda 0, 0.5, 1 veya 2 olmalıdır.")
    return lam


def parse_point(value: Any, name: str = "origin") -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise CoolWalkInvalid(f"{name} [boylam, enlem] olmalıdır.")
    try:
        lon, lat = float(value[0]), float(value[1])
    except (TypeError, ValueError) as exc:
        raise CoolWalkInvalid(f"{name} [boylam, enlem] olmalıdır.") from exc
    if not (math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
        raise CoolWalkInvalid(f"{name} WGS84 aralığında olmalıdır.")
    return lon, lat


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------

class CoolWalkData:
    """Edge geometry on the ext_whatif node index, shade via ext_shade scenes, small result caches."""

    def __init__(self, thesis_root: Path, platform_root: Path, shade: Any = None, whatif: Any = None, spatial: Any = None):
        self.thesis_root = Path(thesis_root)
        self.platform_root = Path(platform_root)
        self._shade = shade
        self._whatif = whatif
        self._spatial = spatial
        self._lock = threading.RLock()
        self._edges: dict[str, Any] | None = None
        self._demand: dict[str, Any] | None = None
        self._shade_cache: "OrderedDict[tuple, np.ndarray | None]" = OrderedDict()
        self.timings: dict[str, float] = {}

    # ---- shared adapters (resolved lazily: other extensions may register later)
    def attach(self, shade: Any = None, whatif: Any = None) -> None:
        if shade is not None and self._shade is None:
            self._shade = shade
        if whatif is not None and self._whatif is None:
            self._whatif = whatif

    def shade(self) -> es.ShadeData:
        if self._shade is None:
            self._shade = es.ShadeData(self._spatial, self.thesis_root, self.platform_root)
        return self._shade

    def whatif(self) -> WhatIfData:
        if self._whatif is None:
            self._whatif = WhatIfData(self.thesis_root, self.platform_root)
        return self._whatif

    def inputs(self) -> list[str]:
        return [f"{P01_DIR.as_posix()}/a06_pedestrian_cost_network.parquet", f"{TF_DIR.as_posix()}/tf_demand_nodes.parquet",
                es.BUILDINGS_SOURCE, es.PARKS_SOURCE, es.CANDIDATES_SOURCE]

    def status(self) -> dict[str, Any]:
        net = self.thesis_root / P01_DIR / "a06_pedestrian_cost_network.parquet"
        dem = self.thesis_root / TF_DIR / "tf_demand_nodes.parquet"
        return {"sources": {"network": net.is_file(), "demand_nodes": dem.is_file(), **self.shade().status()["sources"]},
                "edges_ready": self._edges is not None, "timings_s": dict(self.timings)}

    # ---- network
    def edges(self) -> dict[str, Any]:
        if self._edges is not None:
            return self._edges
        with self._lock:
            if self._edges is not None:
                return self._edges
            t0 = time.perf_counter()
            import geopandas as gpd
            import shapely

            nodes = self.whatif().nodes()
            node_ids = nodes["node_ids"]
            e = gpd.read_parquet(self.thesis_root / P01_DIR / "a06_pedestrian_cost_network.parquet",
                                 columns=["u", "v", "length_m", "geometry"])
            if e.crs is None or e.crs.to_epsg() != es.ANALYSIS_CRS:
                e = e.to_crs(es.ANALYSIS_CRS)
            u = np.searchsorted(node_ids, e["u"].to_numpy(np.int64))
            v = np.searchsorted(node_ids, e["v"].to_numpy(np.int64))
            length = e["length_m"].to_numpy(float)
            keep = (u != v) & np.isfinite(length)
            idx = np.nonzero(keep)[0]
            lo, hi = np.minimum(u[idx], v[idx]), np.maximum(u[idx], v[idx])
            order = np.lexsort((length[idx], hi, lo))
            lo, hi, idx = lo[order], hi[order], idx[order]
            first = np.ones(len(lo), dtype=bool)
            first[1:] = (lo[1:] != lo[:-1]) | (hi[1:] != hi[:-1])
            lo, hi, idx = lo[first], hi[first], idx[first]
            geoms = e.geometry.to_numpy()[idx]
            self._edges = {"lo": lo, "hi": hi, "length": length[idx], "time": length[idx] / BASE_SPEED_MPS,
                           "geoms": geoms, "tree": shapely.STRtree(geoms), "n_nodes": len(node_ids)}
            self.timings["edges_load"] = round(time.perf_counter() - t0, 2)
            return self._edges

    def snap(self, x: float, y: float) -> tuple[int, float]:
        nodes = self.whatif().nodes()
        d, i = nodes["tree"].query([x, y], k=1)
        return int(i), float(d)

    def target_access(self, geom) -> dict[str, Any]:
        nodes = self.whatif().nodes()
        pts = np.asarray(sample_boundary(geom, BOUNDARY_SAMPLE_M))
        dist, idx = nodes["tree"].query(pts, k=1)
        return {"nodes": np.asarray(idx, dtype=np.int64), "connector_m": np.asarray(dist, dtype=float)}

    # ---- shade per edge set
    def edge_shade_cached(self, corridor_key: tuple, edge_ids: np.ndarray, region, day: date, minutes: int,
                          lat: float, lon: float) -> tuple[np.ndarray | None, dict[str, Any]]:
        pos = es.solar_position(es.local_dt(day, minutes / 60.0), lat, lon)
        key = (corridor_key, day.isoformat(), int(minutes))
        with self._lock:
            if key in self._shade_cache:
                self._shade_cache.move_to_end(key)
                return self._shade_cache[key], pos
        scene = self.shade().scene_for(region)
        frac = edge_shade(scene, self.edges()["geoms"][edge_ids], pos["azimuth"], pos["elevation"])
        with self._lock:
            self._shade_cache[key] = frac
            while len(self._shade_cache) > CACHE_MAX:
                self._shade_cache.popitem(last=False)
        return frac, pos

    def corridor(self, region) -> tuple[np.ndarray, tuple]:
        ed = self.edges()
        ids = np.sort(np.asarray(ed["tree"].query(region, predicate="intersects"), dtype=np.int64))
        b = region.bounds
        key = tuple(int(round(v / 10.0)) for v in b) + (len(ids),)
        return ids, key

    def subgraph(self, ids: np.ndarray) -> dict[str, Any]:
        ed = self.edges()
        lo, hi = ed["lo"][ids], ed["hi"][ids]
        local, inv = np.unique(np.concatenate([lo, hi]), return_inverse=True)
        return {"ids": ids, "global": local, "lo": inv[: len(ids)], "hi": inv[len(ids):], "n": len(local)}

    # ---- destinations
    def resolve_destination(self, dest: Any, origin_xy: tuple[float, float]) -> dict[str, Any]:
        if dest is None or (isinstance(dest, dict) and dest.get("type") in (None, "nearest")):
            return self.nearest_park(origin_xy)
        if not isinstance(dest, dict) or dest.get("type") not in ("park", "candidate"):
            raise CoolWalkInvalid("destination.type nearest, park veya candidate olmalıdır.")
        try:
            target = self.shade().resolve_target(dest)
        except es.TargetTooLarge as exc:
            raise CoolWalkInvalid(str(exc)) from exc
        return target

    def nearest_park(self, origin_xy: tuple[float, float]) -> dict[str, Any]:
        """Everyday-supply park of the lowest network time within 1.5 km (Euclidean pre-filter)."""
        import shapely

        parks = self.shade().parks()
        frame = self._everyday(parks)
        o = shapely.Point(origin_xy)
        near = frame[frame.geometry.distance(o) <= NEAREST_PARK_RADIUS_M]
        if not len(near):
            raise LookupError("1,5 km içinde gündelik kullanım parkı yok.")
        near = near.assign(_d=near.geometry.distance(o)).sort_values("_d").head(25)
        node, snap_m = self.snap(*origin_xy)
        g = self.whatif().graphs()["daily"]
        times = g.times_from(np.array([node]), np.array([snap_m / BASE_SPEED_MPS]), NEAREST_PARK_LIMIT_S)
        best, best_t = None, np.inf
        for pid, row in near.iterrows():
            acc = self.target_access(row.geometry)
            tt = times[acc["nodes"]] + acc["connector_m"] / BASE_SPEED_MPS
            if np.isfinite(tt).any() and float(np.nanmin(tt)) < best_t:
                best, best_t = pid, float(np.nanmin(tt))
        if best is None:
            raise LookupError("Yakın parklara 30 dk içinde ağ üzerinden ulaşılamıyor.")
        return self.shade().resolve_target({"type": "park", "id": str(best)})

    def _everyday(self, parks):
        """Parks flagged as everyday supply in the open-space inventory (``is_everyday_supply``)."""
        if not hasattr(self, "_everyday_ids"):
            try:
                src = self.shade().spatial._load_vector("park_envanteri")
                flag = src["is_everyday_supply"].fillna(False).astype(bool)
                self._everyday_ids = set(src.loc[flag, "os_id"].astype(str))
            except Exception:  # noqa: BLE001 - without the flag every inventory park is eligible
                self._everyday_ids = None
        if not self._everyday_ids:
            return parks
        return parks[parks.index.astype(str).isin(self._everyday_ids)]

    # ---- routes
    def route_pair(self, origin_lonlat: tuple[float, float], dest: Any, day: date, minutes: int, lam: float) -> dict[str, Any]:
        import shapely
        import shapely.ops

        t0 = time.perf_counter()
        ox, oy = es._tf(4326, es.ANALYSIS_CRS).transform(*origin_lonlat)
        onode, osnap = self.snap(ox, oy)
        if osnap > MAX_ORIGIN_SNAP_M:
            raise CoolWalkInvalid(f"Başlangıç noktası yaya ağına {osnap:.0f} m uzak (en çok {MAX_ORIGIN_SNAP_M:.0f} m).")
        target = self.resolve_destination(dest, (ox, oy))
        tgeom = target["geom"]
        od = float(shapely.distance(shapely.Point(ox, oy), tgeom))
        if od > MAX_OD_M:
            raise CoolWalkInvalid(f"Başlangıç ile hedef arası {od / 1000:.1f} km; en çok {MAX_OD_M / 1000:.0f} km.")
        seg = shapely.LineString([(ox, oy), shapely.ops.nearest_points(tgeom, shapely.Point(ox, oy))[0].coords[0]]) if od > 0 else shapely.Point(ox, oy)
        buf = min(CORRIDOR_MAX_M, max(CORRIDOR_MIN_M, 0.5 * od + 250.0))
        region = shapely.union_all([seg.buffer(buf), tgeom.buffer(CORRIDOR_MIN_M)])
        ids, key = self.corridor(region)
        sub = self.subgraph(ids)
        loc = {int(g): i for i, g in enumerate(sub["global"])}
        if onode not in loc:
            raise CoolWalkInvalid("Başlangıç düğümü koridorda değil.")
        acc = self.target_access(tgeom)
        dmask = np.array([int(n) in loc for n in acc["nodes"]])
        if not dmask.any():
            raise LookupError("Hedefin ağ giriş noktaları koridorda değil.")
        dnodes = np.array([loc[int(n)] for n in acc["nodes"][dmask]])
        dconn = acc["connector_m"][dmask] / BASE_SPEED_MPS
        lat, lon = target["lat"], target["lon"]
        frac, pos = self.edge_shade_cached(key, ids, region, day, minutes, lat, lon)
        ed = self.edges()
        t_edge = ed["time"][ids]
        sun_low = frac is None
        routes = []
        for name, w in (("shortest", t_edge), ("cool", cool_weights(t_edge, frac, lam))):
            res = best_route(sub["n"], sub["lo"], sub["hi"], w, loc[onode], dnodes, dconn)
            if res is None:
                raise LookupError("Koridor içinde başlangıçtan hedefe yol bulunamadı.")
            edges_local, _, end, k_end = res
            routes.append(self._describe(name, ids[np.asarray(edges_local, dtype=np.int64)] if edges_local else np.array([], dtype=np.int64),
                                         frac[np.asarray(edges_local, dtype=np.int64)] if (frac is not None and edges_local) else None,
                                         osnap, float(dconn[k_end] * BASE_SPEED_MPS),
                                         sub["global"][loc[onode]], sub["global"][end], day, minutes, lat, lon, key, region))
        short, cool = routes
        extra = None if short["time_min"] is None or cool["time_min"] is None else round(cool["time_min"] - short["time_min"], 2)
        return {
            "origin": {"lon": origin_lonlat[0], "lat": origin_lonlat[1], "snap_m": round(osnap, 1)},
            "target": {"type": target["type"], "id": target["id"], "label": target["label"], "area_m2": target["area_m2"],
                       "lon": round(lon, 6), "lat": round(lat, 6), "geometry": es.mapping_4326(tgeom, simplify_m=0.5)},
            "date": day.isoformat(), "time": es.hhmm(minutes / 60.0), "lambda": lam,
            "sun": {"azimuth": round(pos["azimuth"], 2), "elevation": round(pos["elevation"], 2), "sun_low": sun_low},
            "routes": {"shortest": short, "cool": cool}, "extra_min": extra,
            "same_route": short["edge_count"] == cool["edge_count"] and short["length_m"] == cool["length_m"],
            "corridor": {"buffer_m": round(buf, 0), "edges": int(len(ids))},
            "timing_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        }

    def _describe(self, name: str, edge_ids: np.ndarray, frac: np.ndarray | None, origin_conn_m: float,
                  dest_conn_m: float | None, onode: int, dnode: int, day: date, minutes: int, lat: float, lon: float,
                  key: tuple, region) -> dict[str, Any]:
        ed = self.edges()
        length = ed["length"][edge_ids]
        net_len = float(length.sum())
        conn = origin_conn_m + (dest_conn_m or 0.0)
        total = net_len + conn
        shaded = None if frac is None else (float((frac * length).sum() / net_len) if net_len > 0 else None)
        feats = self._segments(edge_ids, onode, day, minutes, lat, lon, region) if len(edge_ids) else []
        return {"name": name, "length_m": round(total, 1), "network_m": round(net_len, 1), "connector_m": round(conn, 1),
                "time_min": round(total / BASE_SPEED_MPS / 60.0, 2), "shaded_share": None if shaded is None else round(shaded, 4),
                "edge_count": int(len(edge_ids)), "features": feats}

    def _segments(self, edge_ids: np.ndarray, onode: int, day: date, minutes: int, lat: float, lon: float, region) -> list[dict]:
        """~10 m pieces of the route with their shade flag (EPSG:4326 for display)."""
        import shapely
        import shapely.ops
        from shapely.geometry import mapping

        ed = self.edges()
        geoms = ed["geoms"][edge_ids]
        pos = es.solar_position(es.local_dt(day, minutes / 60.0), lat, lon)
        pieces, flags = [], []
        for g in geoms:
            n = max(1, int(math.ceil(g.length / SAMPLE_M)))
            for k in range(n):
                pieces.append(shapely.ops.substring(g, k / n, (k + 1) / n, normalized=True))
        pieces = np.array(pieces, dtype=object)
        mids = shapely.line_interpolate_point(pieces, 0.5, normalized=True)
        xy = shapely.get_coordinates(mids)
        scene = self.shade().scene_for(region)
        sh = shaded_points(scene, xy[:, 0], xy[:, 1], pos["azimuth"], pos["elevation"])
        tf = es._tf(es.ANALYSIS_CRS, 4326)
        web = shapely.transform(pieces, lambda c: np.column_stack(tf.transform(c[:, 0], c[:, 1])))
        web = shapely.set_precision(web, 1e-6)
        feats = []
        for i, gw in enumerate(web):
            if gw.is_empty or gw.geom_type != "LineString":
                continue
            feats.append({"type": "Feature", "properties": {"shaded": None if sh is None else bool(sh[i])}, "geometry": mapping(gw)})
        return feats

    # ---- park access coolness
    def demand(self) -> dict[str, Any]:
        if self._demand is not None:
            return self._demand
        with self._lock:
            if self._demand is None:
                import pandas as pd

                d = pd.read_parquet(self.thesis_root / TF_DIR / "tf_demand_nodes.parquet", columns=["node_id", "d_n"])
                node_ids = self.whatif().nodes()["node_ids"]
                gix = np.searchsorted(node_ids, d["node_id"].to_numpy(np.int64))
                gix = np.clip(gix, 0, len(node_ids) - 1)
                ok = node_ids[gix] == d["node_id"].to_numpy(np.int64)
                self._demand = {"gix": gix[ok], "d_n": d["d_n"].to_numpy(float)[ok]}
            return self._demand

    def park_access(self, target: dict[str, Any], day: date, minutes: int, sample: int = ACCESS_SAMPLE,
                    limit_s: float = ACCESS_LIMIT_S, seed: int = 42) -> dict[str, Any]:
        """Shortest routes from up to ``sample`` demand nodes within ``limit_s`` to the park; their shaded shares."""
        import scipy.sparse.csgraph as csg

        t0 = time.perf_counter()
        tgeom = target["geom"]
        region = tgeom.buffer(limit_s * BASE_SPEED_MPS + 50.0)
        ids, key = self.corridor(region)
        sub = self.subgraph(ids)
        loc = {int(g): i for i, g in enumerate(sub["global"])}
        acc = self.target_access(tgeom)
        m = np.array([int(n) in loc for n in acc["nodes"]])
        if not m.any():
            raise LookupError("Parkın ağ giriş noktaları yok.")
        enodes = np.array([loc[int(n)] for n in acc["nodes"][m]])
        econn = acc["connector_m"][m] / BASE_SPEED_MPS
        ed = self.edges()
        w = ed["time"][ids]
        g = _csr(sub["n"], sub["lo"], sub["hi"], w, extra_src=sub["n"], extra_nodes=enodes, extra_w=econn)
        dist, pred = csg.dijkstra(g, directed=True, indices=sub["n"], return_predecessors=True, limit=limit_s)
        dem = self.demand()
        in_sub = np.array([int(x) in loc for x in dem["gix"]])
        cand_local = np.array([loc[int(x)] for x in dem["gix"][in_sub]], dtype=np.int64)
        cand_dn = dem["d_n"][in_sub]
        reach = np.isfinite(dist[cand_local]) if len(cand_local) else np.array([], dtype=bool)
        cand_local, cand_dn = cand_local[reach], cand_dn[reach]
        n_reach = int(len(cand_local))
        rng = np.random.default_rng(seed)
        pick = np.sort(rng.choice(n_reach, size=min(sample, n_reach), replace=False)) if n_reach else np.array([], dtype=np.int64)
        frac, pos = self.edge_shade_cached(key, ids, region, day, minutes, target["lat"], target["lon"])
        lengths = ed["length"][ids]
        # edge lookup for local node pairs
        mx = sub["n"] + 1
        k = np.minimum(sub["lo"], sub["hi"]).astype(np.int64) * mx + np.maximum(sub["lo"], sub["hi"])
        order = np.lexsort((w, k))
        ks = k[order]
        shares, times = [], []
        for j in pick:
            node = int(cand_local[j])
            tot_len, sh_len = 0.0, 0.0
            cur = node
            while True:
                p = int(pred[cur])
                if p < 0 or p == sub["n"]:
                    break
                q = min(cur, p) * mx + max(cur, p)
                e = int(order[int(np.searchsorted(ks, q))])
                tot_len += lengths[e]
                if frac is not None:
                    sh_len += frac[e] * lengths[e]
                cur = p
            times.append(float(dist[node]) / 60.0)
            shares.append(None if frac is None or tot_len <= 0 else sh_len / tot_len)
        valid = np.array([s for s in shares if s is not None], dtype=float)
        hist = None
        if len(valid):
            counts, edges_ = np.histogram(valid, bins=np.linspace(0, 1, 11))
            hist = [{"from": round(float(a), 2), "to": round(float(b), 2), "n": int(c)} for a, b, c in zip(edges_[:-1], edges_[1:], counts)]
        return {
            "date": day.isoformat(), "time": es.hhmm(minutes / 60.0), "limit_min": limit_s / 60.0,
            "sun": {"azimuth": round(pos["azimuth"], 2), "elevation": round(pos["elevation"], 2), "sun_low": frac is None},
            "reachable_nodes": n_reach, "sampled": int(len(pick)),
            "at_park_nodes": int(sum(1 for s_, t_ in zip(shares, times) if s_ is None and frac is not None)),
            "mean_shaded_share": round(float(valid.mean()), 4) if len(valid) else None,
            "median_shaded_share": round(float(np.median(valid)), 4) if len(valid) else None,
            "share_routes_lt_20pct": round(float((valid < LOW_SHADE).mean()), 4) if len(valid) else None,
            "mean_time_min": round(float(np.mean(times)), 2) if times else None,
            "histogram": hist,
            "timing_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        }
