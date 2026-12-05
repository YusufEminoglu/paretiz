"""Exploratory spatial-analysis toolbox for the PARETİZ ``spatial`` extension.

Four read-only tools over the real local layers:

* zonal summary of a drawn polygon or a point buffer,
* local hot-spot statistics (Getis-Ord Gi*, Local Moran's I / LISA) with
  conditional-permutation pseudo p-values,
* nearest-park gap finder (measured IBB road network or straight line),
* population / park coverage of nested walking service-area bands.

Every distance, area, buffer and overlay is computed in TUREF / TM27
(EPSG:5253); EPSG:4326 is produced only for the browser copy. Missing values
stay ``None`` — nothing is zero-filled. Results are exploratory diagnostics of
this platform and never thesis results.

The statistics are implemented with numpy/scipy/shapely only (no libpysal or
esda); the formulas follow Getis & Ord (1992), Ord & Getis (1995) and
Anselin (1995), and the conditional randomisation mirrors the esda approach of
one shared random draw per permutation, re-indexed to skip observation *i*.
"""

from __future__ import annotations

import math
import threading
from typing import Any, Sequence

import numpy as np

ANALYSIS_CRS = 5253
PARK_SOURCE = "03_data_repository/02_interim/paper01/a02_open_space_inventory.parquet"
GRID_SOURCE = "platform/data/paper01/grid_green_space_2sfca.gpkg (250 m dasimetrik nüfus)"
MAHALLE_SOURCE = "platform/data/paper01/a01_fur_mahalle.parquet + a09/a09c tabloları"
BUILDING_SOURCE = "03_data_repository/03_processed/diri/building_metrics/b1_building_metrics_final__buildings.parquet"
ROAD_SOURCE = "03_data_repository/03_processed/diri/roads_ibb_enriched.geojson.gz"
CANDIDATE_SOURCE = "platform/data/paper01/a10_candidates_{create,upgrade}.parquet"

PERMUTATION_CHOICES = (99, 199, 499)
GAP_THRESHOLDS_M = (300, 500, 800, 1000)
NETWORK_LIMIT_M = 6000.0
DEMAND_SNAP_LIMIT_M = 250.0
PARK_ACCESS_TOLERANCE_M = 50.0
MAX_ZONE_AREA_KM2 = 250.0


# --------------------------------------------------------------------------
# value helpers
# --------------------------------------------------------------------------

def clean(value: Any, digits: int | None = None) -> Any:
    """JSON-safe scalar; NaN/inf → None, numpy → python."""
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if not math.isfinite(number):
            return None
        return round(number, digits) if digits is not None else number
    return str(value)


# --------------------------------------------------------------------------
# spatial weights (lists of neighbour index arrays)
# --------------------------------------------------------------------------

def knn_neighbors(xy: np.ndarray, k: int) -> list[np.ndarray]:
    from scipy.spatial import cKDTree

    xy = np.asarray(xy, dtype=float)
    n = len(xy)
    k = max(1, min(int(k), n - 1))
    _, nearest = cKDTree(xy).query(xy, k=k + 1)
    out = []
    for i, row in enumerate(np.atleast_2d(nearest)):
        out.append(np.asarray([int(j) for j in row if int(j) != i][:k], dtype=np.int64))
    return out


def queen_neighbors_polygons(geometries: Sequence[Any], tolerance_m: float = 1.0) -> list[np.ndarray]:
    """Queen contiguity for EPSG:5253 polygons: shared edge or vertex (within ``tolerance_m``)."""
    import shapely

    geoms = np.asarray(list(geometries), dtype=object)
    tree = shapely.STRtree(geoms)
    left, right = tree.query(geoms, predicate="dwithin", distance=float(tolerance_m))
    neighbors: list[set[int]] = [set() for _ in range(len(geoms))]
    for a, b in zip(left.tolist(), right.tolist()):
        if a != b:
            neighbors[a].add(b)
            neighbors[b].add(a)
    return [np.asarray(sorted(item), dtype=np.int64) for item in neighbors]


def h3_queen_neighbors(cells: Sequence[str]) -> list[np.ndarray]:
    """Exact queen contiguity of H3 hexagons (first ring), restricted to the given cells."""
    import h3

    position = {cell: i for i, cell in enumerate(cells)}
    out = []
    for cell in cells:
        ring = [position[c] for c in h3.grid_ring(cell, 1) if c in position]
        out.append(np.asarray(sorted(ring), dtype=np.int64))
    return out


def subset_neighbors(neighbors: list[np.ndarray], keep: np.ndarray) -> list[np.ndarray]:
    """Restrict a neighbour list to the rows in boolean mask ``keep`` (re-indexed)."""
    new_index = -np.ones(len(neighbors), dtype=np.int64)
    new_index[np.flatnonzero(keep)] = np.arange(int(keep.sum()))
    out = []
    for i in np.flatnonzero(keep):
        mapped = new_index[neighbors[i]]
        out.append(mapped[mapped >= 0])
    return out


def _weights_matrix(neighbors: list[np.ndarray], n: int, row_standardise: bool):
    from scipy.sparse import csr_matrix

    rows, cols, vals = [], [], []
    for i, nb in enumerate(neighbors):
        if not len(nb):
            continue
        weight = 1.0 / len(nb) if row_standardise else 1.0
        rows.extend([i] * len(nb))
        cols.extend(nb.tolist())
        vals.extend([weight] * len(nb))
    return csr_matrix((vals, (rows, cols)), shape=(n, n))


# --------------------------------------------------------------------------
# statistics
# --------------------------------------------------------------------------

def global_moran(y: np.ndarray, neighbors: list[np.ndarray], *, permutations: int = 99, seed: int = 42) -> dict[str, Any]:
    """Global Moran's I with row-standardised weights and a full-permutation pseudo p."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    W = _weights_matrix(neighbors, n, True)
    s0 = float(W.sum())
    z = y - y.mean()
    zz = float(z @ z)
    if n < 3 or s0 <= 0 or zz <= 0:
        return {"I": None, "expected_I": None, "p_sim": None, "z_sim": None, "permutations": int(permutations), "n": n}
    I = (n / s0) * float(z @ (W @ z)) / zz
    sims = None
    if permutations:
        rng = np.random.default_rng(int(seed))
        sims = np.empty(int(permutations))
        for p in range(int(permutations)):
            zp = rng.permutation(z)
            sims[p] = (n / s0) * float(zp @ (W @ zp)) / zz
    expected = -1.0 / (n - 1)
    out = {"I": I, "expected_I": expected, "permutations": int(permutations), "n": n, "s0": s0}
    if sims is not None:
        larger = int(np.sum(sims >= I))
        if permutations - larger < larger:
            larger = permutations - larger
        out["p_sim"] = (larger + 1.0) / (permutations + 1.0)
        sd = float(sims.std())
        out["z_sim"] = (I - float(sims.mean())) / sd if sd > 0 else None
    else:
        out["p_sim"] = out["z_sim"] = None
    return out


def _folded_p(sim_ge: np.ndarray, permutations: int) -> np.ndarray:
    larger = sim_ge.astype(float)
    flip = (permutations - larger) < larger
    larger[flip] = permutations - larger[flip]
    return (larger + 1.0) / (permutations + 1.0)


def local_statistics(
    y: np.ndarray,
    neighbors: list[np.ndarray],
    *,
    permutations: int = 99,
    seed: int = 42,
    significance: float = 0.05,
    chunk: int = 800,
) -> dict[str, np.ndarray]:
    """Local Moran's I (row-standardised) and Getis-Ord Gi* (binary, self included).

    Returns arrays (NaN for islands): ``lisa_I``, ``lisa_p``, ``lisa_q`` (1 HH, 2 LH,
    3 LL, 4 HL, 0 not significant / island), ``lag_z``, ``z_std``, ``gi_z``,
    ``gi_p`` (permutation), ``gi_class`` (+3..-3 confidence bins, 0 ns).
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < 3:
        raise ValueError("Yerel istatistik için en az üç geçerli birim gerekir.")
    cards = np.asarray([len(nb) for nb in neighbors], dtype=np.int64)
    kmax = int(cards.max()) if len(cards) else 0
    if kmax == 0:
        raise ValueError("Komşuluk tanımı hiçbir komşu üretmedi.")
    if kmax > n - 1:
        raise ValueError("Komşu sayısı gözlem sayısını aşıyor.")
    permutations = int(permutations)

    z = y - y.mean()
    den = float(z @ z)
    std = float(y.std())
    W = _weights_matrix(neighbors, n, True)
    lag = np.asarray(W @ z).ravel()
    with np.errstate(invalid="ignore", divide="ignore"):
        lisa_I = (n - 1) * z * lag / den if den > 0 else np.full(n, np.nan)

    # Gi*: binary weights including self.
    xbar = float(y.mean())
    S = math.sqrt(max(0.0, float(np.mean(y * y)) - xbar * xbar))
    Wb = _weights_matrix(neighbors, n, False)
    local_sum = np.asarray(Wb @ y).ravel() + y
    Wi = cards + 1.0
    with np.errstate(invalid="ignore", divide="ignore"):
        gi_den = S * np.sqrt((n * Wi - Wi * Wi) / (n - 1))
        gi_z = (local_sum - xbar * Wi) / gi_den
    gi_z[~np.isfinite(gi_z)] = np.nan

    lisa_ge = np.zeros(n, dtype=np.int64)
    gi_ge = np.zeros(n, dtype=np.int64)
    if permutations > 0:
        rng = np.random.default_rng(int(seed))
        # One shared draw of kmax "other" positions per permutation (esda-style).
        rids = np.stack([rng.permutation(n - 1)[:kmax] for _ in range(permutations)])  # (P, kmax)
        col = np.arange(kmax)
        for start in range(0, n, chunk):
            idx = np.arange(start, min(n, start + chunk))
            J = rids[None, :, :] + (rids[None, :, :] >= idx[:, None, None])  # skip i
            mask = col[None, None, :] < cards[idx][:, None, None]
            zs = np.where(mask, z[J], 0.0).sum(axis=2)  # (m, P)
            ys = np.where(mask, y[J], 0.0).sum(axis=2)
            with np.errstate(invalid="ignore", divide="ignore"):
                lag_sim = zs / cards[idx][:, None]
                I_sim = (n - 1) * z[idx][:, None] * lag_sim / den
            gi_sim = ys + y[idx][:, None]
            lisa_ge[idx] = np.sum(I_sim >= lisa_I[idx][:, None], axis=1)
            gi_ge[idx] = np.sum(gi_sim >= local_sum[idx][:, None], axis=1)
        lisa_p = _folded_p(lisa_ge, permutations)
        gi_p = _folded_p(gi_ge, permutations)
    else:
        lisa_p = np.full(n, np.nan)
        gi_p = np.full(n, np.nan)

    island = cards == 0
    lisa_I[island] = np.nan
    lag[island] = np.nan
    lisa_p[island] = np.nan
    gi_z[island] = np.nan
    gi_p[island] = np.nan

    quad = np.zeros(n, dtype=np.int64)
    quad[(z > 0) & (lag > 0)] = 1  # HH
    quad[(z < 0) & (lag > 0)] = 2  # LH
    quad[(z < 0) & (lag < 0)] = 3  # LL
    quad[(z > 0) & (lag < 0)] = 4  # HL
    lisa_q = np.where((lisa_p <= significance) & ~island, quad, 0)

    gi_class = np.zeros(n, dtype=np.int64)
    sign = np.sign(np.nan_to_num(gi_z))
    for level, cut in ((3, 0.01), (2, 0.05), (1, 0.10)):
        hit = (gi_class == 0) & (gi_p <= cut) & (sign != 0)
        gi_class[hit] = (level * sign[hit]).astype(np.int64)

    with np.errstate(invalid="ignore", divide="ignore"):
        z_std = z / std if std > 0 else np.full(n, np.nan)
        lag_std = lag / std if std > 0 else np.full(n, np.nan)
    return {
        "lisa_I": lisa_I, "lisa_p": lisa_p, "lisa_q": lisa_q, "lag_z": lag_std, "z_std": z_std,
        "gi_z": gi_z, "gi_p": gi_p, "gi_class": gi_class, "cards": cards, "island": island,
    }


# --------------------------------------------------------------------------
# geometry helpers
# --------------------------------------------------------------------------

def geojson_to_5253(geometry: dict[str, Any]):
    """Shapely geometry in EPSG:5253 from a GeoJSON (EPSG:4326) geometry dict."""
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely.ops import transform

    if not isinstance(geometry, dict) or "type" not in geometry:
        raise ValueError("GeoJSON geometry gerekli.")
    try:
        geom = shape(geometry)
    except Exception as exc:  # noqa: BLE001 - malformed GeoJSON is a client error (422), not a 500
        raise ValueError("Geçersiz GeoJSON geometrisi.") from exc
    if geom.is_empty:
        raise ValueError("Geometri boş.")
    minx, miny, maxx, maxy = geom.bounds
    if not (-180 <= minx <= 180 and -90 <= miny <= 90 and -180 <= maxx <= 180 and -90 <= maxy <= 90):
        raise ValueError("Geometri WGS84 [lon, lat] koordinatlarında olmalıdır.")
    to_5253 = Transformer.from_crs(4326, ANALYSIS_CRS, always_xy=True)
    projected = transform(to_5253.transform, geom)
    if not projected.is_valid:
        projected = projected.buffer(0)
    return projected


def to_wgs84_mapping(geom, simplify_m: float = 0.0, digits: int = 6) -> dict[str, Any]:
    import shapely
    from pyproj import Transformer
    from shapely.geometry import mapping
    from shapely.ops import transform

    if simplify_m > 0:
        geom = geom.simplify(simplify_m, preserve_topology=True)
    to_4326 = Transformer.from_crs(ANALYSIS_CRS, 4326, always_xy=True)
    web = shapely.set_precision(transform(to_4326.transform, geom), 10 ** -digits)
    return mapping(web)


def _frame_to_wgs84_geoms(frame, simplify_m: float = 0.0, digits: int = 6) -> list[dict[str, Any]]:
    import shapely
    from shapely.geometry import mapping

    geoms = frame.geometry
    if simplify_m > 0:
        geoms = geoms.simplify(simplify_m, preserve_topology=True)
    web = geoms.to_crs(4326)
    return [mapping(shapely.set_precision(g, 10 ** -digits)) if g is not None else None for g in web]


# --------------------------------------------------------------------------
# data adapter
# --------------------------------------------------------------------------

def _dedupe_edges(a: np.ndarray, b: np.ndarray, length: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Normalise undirected edges to (min, max) and keep the shortest length per node pair.

    scipy's coo -> csr conversion sums duplicate entries, which would double the length of a
    segment digitised twice (or traversed in both directions).
    """
    a = np.asarray(a, dtype=np.int64)
    b = np.asarray(b, dtype=np.int64)
    length = np.asarray(length, dtype=float)
    if len(a) == 0:
        return a, b, length
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    order = np.lexsort((length, hi, lo))  # by pair, shortest first
    lo, hi, length = lo[order], hi[order], length[order]
    first = np.ones(len(lo), dtype=bool)
    first[1:] = (lo[1:] != lo[:-1]) | (hi[1:] != hi[:-1])
    return lo[first], hi[first], length[first]


def nearest_distances(tree: Any, points: np.ndarray) -> np.ndarray:
    """Distance from every input geometry to its nearest tree geometry, aligned to ``points``.

    ``STRtree.query_nearest`` silently skips None/empty inputs, so the raw distance array can be
    shorter than the input; results are scattered back by input index and gaps stay NaN.
    """
    out = np.full(len(points), np.nan)
    if len(points) == 0:
        return out
    idx, dist = tree.query_nearest(points, return_distance=True, all_matches=False)
    out[np.asarray(idx[0], dtype=np.int64)] = np.asarray(dist, dtype=float)
    return out


class SpatialStatsData:
    """Lazily cached EPSG:5253 analysis layers shared by the four tools."""

    def __init__(self, spatial: Any, paper_intelligence: Any):
        self.spatial = spatial
        self.pi = paper_intelligence
        self._cache: dict[str, Any] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()
        self.warm_state: dict[str, str] = {}
        self._warm_lock = threading.Lock()
        self._warm_started = False

    def _cached(self, key: str, builder):
        if key in self._cache:
            return self._cache[key]
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:
            if key not in self._cache:
                self.warm_state[key] = "building"
                try:
                    self._cache[key] = builder()
                    self.warm_state[key] = "ready"
                except Exception:
                    self.warm_state[key] = "failed"
                    raise
        return self._cache[key]

    def warm(self, keys: Sequence[str] = ("parks", "grid", "graph", "h3", "buildings")) -> None:
        with self._warm_lock:
            if self._warm_started:
                return
            self._warm_started = True

        def run() -> None:
            for key in keys:
                try:
                    getattr(self, key)()
                except Exception:  # noqa: BLE001 - warm-up must never crash the server
                    pass
        threading.Thread(target=run, name="ext-spatial-warm", daemon=True).start()

    # ---- layers -------------------------------------------------------
    def parks(self):
        def build():
            import shapely

            frame = self.spatial._load_vector("park_envanteri")
            frame = frame.to_crs(ANALYSIS_CRS) if frame.crs.to_epsg() != ANALYSIS_CRS else frame
            frame = frame.loc[frame["is_everyday_supply"].fillna(False).astype(bool)].copy()
            frame = frame.loc[~frame.geometry.isna() & ~frame.geometry.is_empty].reset_index(drop=True)
            frame["geometry"] = frame.geometry.make_valid()
            geoms = frame.geometry.to_numpy()
            return {"frame": frame, "geoms": geoms, "tree": shapely.STRtree(geoms)}
        return self._cached("parks", build)

    def grid(self):
        def build():
            import shapely

            frame = self.pi._grid()
            frame = frame[["unit_id", "population_2024_dasymetric", "green_2sfca_400m_access_m2_per_person",
                           "green_2sfca_800m_access_m2_per_person", "green_2sfca_1200m_access_m2_per_person",
                           "geometry"]].reset_index(drop=True)
            geoms = frame.geometry.to_numpy()
            return {"frame": frame, "geoms": geoms, "tree": shapely.STRtree(geoms), "cell_area": shapely.area(geoms)}
        return self._cached("grid", build)

    def mahalle(self):
        def build():
            import shapely

            frame = self.pi._mahalle().reset_index(drop=True)
            geoms = frame.geometry.to_numpy()
            return {"frame": frame, "geoms": geoms, "tree": shapely.STRtree(geoms), "area": shapely.area(geoms)}
        return self._cached("mahalle", build)

    def h3(self):
        return self._cached("h3", lambda: self.pi._h3().reset_index(drop=True))

    def buildings(self):
        def build():
            import shapely

            frame = self.spatial._load_vector("binalar_ibb")
            frame = frame[["b_area", "geometry"]]
            frame = frame.to_crs(ANALYSIS_CRS) if frame.crs.to_epsg() != ANALYSIS_CRS else frame
            points = shapely.centroid(frame.geometry.to_numpy())
            area = frame["b_area"].to_numpy(dtype=float)
            return {"points": points, "b_area": area, "tree": shapely.STRtree(points)}
        return self._cached("buildings", build)

    def candidates(self, kind: str):
        def build():
            import shapely

            frame = self.pi._intervention(kind).reset_index(drop=True)
            points = shapely.point_on_surface(frame.geometry.to_numpy())
            return {"frame": frame, "points": points, "tree": shapely.STRtree(points)}
        return self._cached(f"cand_{kind}", build)

    def graph(self):
        """Undirected metric walking graph of the IBB road segments (EPSG:5253 vertex chain)."""
        def build():
            import shapely
            from scipy.sparse import coo_matrix
            from scipy.sparse.csgraph import connected_components, dijkstra
            from scipy.spatial import cKDTree

            roads = self.spatial._load_vector("yollar_ibb")
            roads = roads.to_crs(ANALYSIS_CRS) if roads.crs.to_epsg() != ANALYSIS_CRS else roads
            parts = shapely.get_parts(roads.geometry.to_numpy())
            coords, part_index = shapely.get_coordinates(parts, return_index=True)
            keys = np.round(coords * 2.0).astype(np.int64)  # 0.5 m vertex merge tolerance
            uniq, inverse = np.unique(keys, axis=0, return_inverse=True)
            inverse = inverse.ravel()
            node_xy = uniq.astype(float) / 2.0
            same = part_index[:-1] == part_index[1:]
            a, b = inverse[:-1][same], inverse[1:][same]
            length = np.hypot(*(coords[1:][same] - coords[:-1][same]).T)
            keep = (a != b) & (length > 0)
            a, b, length = _dedupe_edges(a[keep], b[keep], length[keep])
            n_nodes = len(node_xy)

            parks = self.parks()
            node_points = shapely.points(node_xy)
            node_tree = shapely.STRtree(node_points)
            park_i, node_i = node_tree.query(parks["geoms"], predicate="dwithin", distance=PARK_ACCESS_TOLERANCE_M)
            access = shapely.distance(parks["geoms"][park_i], node_points[node_i])
            best = np.full(n_nodes, np.inf)
            np.minimum.at(best, node_i, access)
            source_nodes = np.flatnonzero(np.isfinite(best))
            parks_connected = len(np.unique(park_i))
            super_node = n_nodes
            rows = np.concatenate([a, np.full(len(source_nodes), super_node)])
            cols = np.concatenate([b, source_nodes])
            vals = np.concatenate([length, np.maximum(best[source_nodes], 0.01)])
            matrix = coo_matrix((vals, (rows, cols)), shape=(n_nodes + 1, n_nodes + 1)).tocsr()
            dist = dijkstra(matrix, directed=False, indices=super_node, limit=NETWORK_LIMIT_M)[:n_nodes]
            road_only = coo_matrix((length, (a, b)), shape=(n_nodes, n_nodes)).tocsr()
            n_comp, labels = connected_components(road_only, directed=False)
            sizes = np.bincount(labels)
            main = sizes[labels] >= 50
            snap_index = np.flatnonzero(main)
            return {
                "node_xy": node_xy, "dist_to_park": dist, "snap_index": snap_index,
                "snap_tree": cKDTree(node_xy[snap_index]), "n_nodes": n_nodes, "n_edges": int(len(a)),
                "components": int(n_comp), "largest_component_share": float(sizes.max() / n_nodes),
                "parks_connected": int(parks_connected), "parks_total": int(len(parks["geoms"])),
                "source_nodes": int(len(source_nodes)),
            }
        return self._cached("graph", build)

    # ---- zonal ---------------------------------------------------------
    def zone_metrics(self, zone) -> dict[str, Any]:
        """Area-weighted population, park, building, candidate and access metrics of an EPSG:5253 zone."""
        import shapely

        area_m2 = float(zone.area)
        out: dict[str, Any] = {"area_m2": area_m2, "area_km2": area_m2 / 1e6}

        # population: 250 m dasymetric grid, area-weighted apportioning
        grid = self.grid()
        gi = grid["tree"].query(zone, predicate="intersects")
        pop_grid = None
        metrics_grid: dict[str, Any] = {}
        if len(gi):
            inter = shapely.area(shapely.intersection(grid["geoms"][gi], zone))
            share = np.clip(inter / grid["cell_area"][gi], 0, 1)
            pop = grid["frame"]["population_2024_dasymetric"].to_numpy(dtype=float)[gi]
            valid = np.isfinite(pop)
            pop_grid = float(np.sum(pop[valid] * share[valid])) if valid.any() else None
            weights = np.where(valid, pop * share, 0.0)
            for field in ("green_2sfca_400m_access_m2_per_person", "green_2sfca_800m_access_m2_per_person",
                          "green_2sfca_1200m_access_m2_per_person"):
                values = grid["frame"][field].to_numpy(dtype=float)[gi]
                ok = np.isfinite(values) & (weights > 0)
                metrics_grid[field] = float(np.sum(values[ok] * weights[ok]) / np.sum(weights[ok])) if ok.any() else None
            out["grid_cells"] = int(len(gi))
        else:
            out["grid_cells"] = 0
            metrics_grid = {k: None for k in ("green_2sfca_400m_access_m2_per_person", "green_2sfca_800m_access_m2_per_person",
                                              "green_2sfca_1200m_access_m2_per_person")}
        out["population_grid"] = pop_grid

        # population cross-check + need metrics: mahalle, area-weighted
        mah = self.mahalle()
        mi = mah["tree"].query(zone, predicate="intersects")
        mahalle_rows = []
        pop_mah = None
        pop_mah_missing = 0
        metrics_mah: dict[str, Any] = {}
        mah_fields = ("gaussian_2sfca_m2_per_person", "insufficiency_rate", "vulnerability_index",
                      "capacity_pressure", "elderly_65_plus_share")
        if len(mi):
            inter = shapely.area(shapely.intersection(mah["geoms"][mi], zone))
            share = np.clip(inter / mah["area"][mi], 0, 1)
            frame = mah["frame"].iloc[mi]
            pop = frame["pop_total"].to_numpy(dtype=float)
            valid = np.isfinite(pop)
            pop_mah = float(np.sum(pop[valid] * share[valid])) if valid.any() else None
            pop_mah_missing = int(np.sum(~valid & (share > 0)))
            weights = np.where(valid, pop * share, 0.0)
            for field in mah_fields:
                values = frame[field].to_numpy(dtype=float)
                ok = np.isfinite(values) & (weights > 0)
                metrics_mah[field] = float(np.sum(values[ok] * weights[ok]) / np.sum(weights[ok])) if ok.any() else None
            for j, (_, row) in enumerate(frame.iterrows()):
                if share[j] <= 0.001:
                    continue
                mahalle_rows.append({
                    "unit_id": clean(row.get("unit_id")), "ilce": clean(row.get("ilce_src")), "mahalle": clean(row.get("mahalle_src")),
                    "area_share": clean(share[j], 4),
                    "population_apportioned": clean(pop[j] * share[j], 1) if np.isfinite(pop[j]) else None,
                })
            mahalle_rows.sort(key=lambda r: -(r["population_apportioned"] or 0))
        else:
            metrics_mah = {k: None for k in mah_fields}
        # Veri yok: mahalle without pop_total are not zero-filled; the value is partial when count > 0
        out["population_mahalle"] = pop_mah
        out["mahalle_pop_missing_count"] = pop_mah_missing
        out["population_mahalle_partial"] = bool(pop_mah is not None and pop_mah_missing > 0)
        out["mahalle"] = mahalle_rows[:25]
        out["mahalle_count"] = len(mahalle_rows)

        # parks (public everyday supply), clipped area
        parks = self.parks()
        pi_ = parks["tree"].query(zone, predicate="intersects")
        if len(pi_):
            clip_area = shapely.area(shapely.intersection(parks["geoms"][pi_], zone))
            park_area = float(np.sum(clip_area))
            out["park_count"] = int(np.sum(clip_area > 1.0))
        else:
            park_area = 0.0
            out["park_count"] = 0
        out["park_area_m2"] = park_area
        out["park_share"] = park_area / area_m2 if area_m2 > 0 else None
        out["park_m2_per_person"] = park_area / pop_grid if pop_grid and pop_grid > 0 else None

        # buildings: centroid-in-zone count and footprint
        try:
            b = self.buildings()
            bi = b["tree"].query(zone, predicate="contains")
            out["building_count"] = int(len(bi))
            fp = b["b_area"][bi]
            out["building_footprint_m2"] = float(np.nansum(fp)) if len(bi) else 0.0
            out["building_coverage"] = out["building_footprint_m2"] / area_m2 if area_m2 > 0 else None
        except Exception:  # noqa: BLE001 - optional layer: missing → null
            out["building_count"] = out["building_footprint_m2"] = out["building_coverage"] = None

        for kind in ("create", "upgrade"):
            try:
                c = self.candidates(kind)
                ci = c["tree"].query(zone, predicate="contains")
                out[f"candidates_{kind}"] = int(len(ci))
                area = c["frame"]["area_m2"].to_numpy(dtype=float)[ci] if "area_m2" in c["frame"] else np.array([])
                out[f"candidates_{kind}_area_m2"] = float(np.nansum(area)) if len(ci) else 0.0
            except Exception:  # noqa: BLE001
                out[f"candidates_{kind}"] = out[f"candidates_{kind}_area_m2"] = None

        out["metrics"] = {**metrics_grid, **metrics_mah}
        return out

    def reference_metrics(self) -> dict[str, Any]:
        """FUR-wide population-weighted reference values for the zonal index bars."""
        def build():
            ref: dict[str, Any] = {}
            g = self.grid()["frame"]
            pop = g["population_2024_dasymetric"].to_numpy(dtype=float)
            for field in ("green_2sfca_400m_access_m2_per_person", "green_2sfca_800m_access_m2_per_person",
                          "green_2sfca_1200m_access_m2_per_person"):
                v = g[field].to_numpy(dtype=float)
                ok = np.isfinite(v) & np.isfinite(pop) & (pop > 0)
                ref[field] = float(np.sum(v[ok] * pop[ok]) / np.sum(pop[ok])) if ok.any() else None
            m = self.mahalle()["frame"]
            mp = m["pop_total"].to_numpy(dtype=float)
            for field in ("gaussian_2sfca_m2_per_person", "insufficiency_rate", "vulnerability_index",
                          "capacity_pressure", "elderly_65_plus_share"):
                v = m[field].to_numpy(dtype=float)
                ok = np.isfinite(v) & np.isfinite(mp) & (mp > 0)
                ref[field] = float(np.sum(v[ok] * mp[ok]) / np.sum(mp[ok])) if ok.any() else None
            total_pop = float(np.nansum(pop))
            park_area = float(np.sum(self.parks()["frame"].geometry.area))
            ref["park_m2_per_person"] = park_area / total_pop if total_pop > 0 else None
            return ref
        return self._cached("reference", build)

    # ---- hot spots -----------------------------------------------------
    def hotspot(self, scale: str, metric: str, *, weights: str = "queen", k: int = 8,
                permutations: int = 99, seed: int = 42, metric_field: str) -> dict[str, Any]:
        if scale == "mahalle":
            frame = self.mahalle()["frame"]
        elif scale == "h3":
            frame = self.h3()
        else:
            raise ValueError("Ölçek 'mahalle' veya 'h3' olmalıdır.")
        if metric_field not in frame.columns:
            raise ValueError(f"'{metric}' alanı bu ölçekte yok.")
        values = frame[metric_field].to_numpy(dtype=float)
        valid = np.isfinite(values)
        if int(valid.sum()) < 10:
            raise ValueError("Geçerli değeri olan birim sayısı yetersiz (en az 10).")
        sub = frame.loc[valid].reset_index(drop=True)
        y = values[valid]
        if weights == "queen":
            if scale == "h3":
                nb = h3_queen_neighbors(sub["h3_index"].astype(str).tolist())
            else:
                nb = queen_neighbors_polygons(sub.geometry.to_numpy())
            weights_label = "queen"
        elif weights == "knn":
            cent = sub.geometry.centroid
            nb = knn_neighbors(np.column_stack([cent.x.to_numpy(), cent.y.to_numpy()]), k)
            weights_label = f"knn{min(int(k), len(y) - 1)}"
        else:
            raise ValueError("Ağırlık 'queen' veya 'knn' olmalıdır.")
        stats = local_statistics(y, nb, permutations=permutations, seed=seed)
        glob = global_moran(y, nb, permutations=permutations, seed=seed)
        return {"frame": sub, "positions": np.flatnonzero(valid), "y": y, "stats": stats, "global": glob, "weights": weights_label,
                "n_total": int(len(frame)), "n_null": int((~valid).sum()), "n_valid": int(valid.sum())}

    # ---- nearest park gaps --------------------------------------------
    def gap_distances(self, scale: str) -> dict[str, Any]:
        def build():
            import shapely

            if scale == "mahalle":
                frame = self.mahalle()["frame"]
                points = shapely.point_on_surface(frame.geometry.to_numpy())
                pop = frame["pop_total"].to_numpy(dtype=float)
                labels = (frame["ilce_src"].astype(str) + " · " + frame["mahalle_src"].astype(str)).tolist()
            elif scale == "h3":
                frame = self.h3()
                points = shapely.centroid(frame.geometry.to_numpy())
                pop = frame["population_2024_dasymetric"].to_numpy(dtype=float)
                labels = frame["h3_index"].astype(str).tolist()
            else:
                raise ValueError("Ölçek 'mahalle' veya 'h3' olmalıdır.")
            parks = self.parks()
            # n-aligned arrays: units with empty/None geometry stay NaN ("Veri yok")
            euclid = nearest_distances(parks["tree"], points)
            g = self.graph()
            n = len(points)
            has_geom = ~(shapely.is_missing(points) | shapely.is_empty(points))
            snap_d = np.full(n, np.nan)
            net = np.full(n, np.nan)
            reason = np.full(n, "geometry", dtype=object)
            if has_geom.any():
                xy = shapely.get_coordinates(points[has_geom])
                sd, sk = g["snap_tree"].query(xy)
                node = g["snap_index"][sk]
                nd = sd + g["dist_to_park"][node]
                nd[(sd > DEMAND_SNAP_LIMIT_M) | ~np.isfinite(nd)] = np.nan
                snap_d[has_geom] = sd
                net[has_geom] = nd
                reason[has_geom] = np.where(sd > DEMAND_SNAP_LIMIT_M, "snap",
                                            np.where(np.isfinite(g["dist_to_park"][node]), "", "limit"))
            reason = reason.astype(str)
            return {"frame": frame, "pop": pop, "labels": labels, "euclid": euclid, "network": net,
                    "snap_m": snap_d, "reason": reason}
        return self._cached(f"gaps_{scale}", build)

    def coverage_curve(self, scale: str) -> list[dict[str, Any]]:
        """Population beyond each threshold, on the common subset where both distances and population exist."""
        data = self.gap_distances(scale)
        pop = data["pop"]
        ok = np.isfinite(data["network"]) & np.isfinite(data["euclid"]) & np.isfinite(pop)
        total = float(np.sum(pop[ok]))
        rows = []
        for threshold in GAP_THRESHOLDS_M:
            row: dict[str, Any] = {"threshold_m": threshold, "population_compared": total, "units_compared": int(ok.sum())}
            for mode in ("network", "euclid"):
                d = data[mode]
                beyond = float(np.sum(pop[ok & (d > threshold)]))
                row[f"{mode}_pop_beyond"] = beyond if ok.any() else None
                row[f"{mode}_share_beyond"] = beyond / total if total > 0 else None
            rows.append(row)
        return rows
