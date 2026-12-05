"""Paper-01 adapter: current interim inputs -> :class:`ProblemInstance`.

Inputs (read-only, ``03_data_repository/02_interim/paper01``):
a03 building geometry, a09 building demand ``pop_est`` + ``vulnerability_index``,
a05 emergency capacity (existing eligible sites, upgrade usable area), a06
pedestrian cost network, a10 create/upgrade candidates, a06b screening class.

Why the adapter routes
----------------------
``a07_od_matrix.parquet`` holds only the top-5 *existing* sites per building
within 3,600 s; Paper-01 has no network OD to create/upgrade candidates (A11
used Euclidean distance, which the final runner must never use).  The adapter
therefore re-runs the A07 routing method -- boundary entry points every 50 m,
virtual multi-source with connector cost, undirected graph with the cheapest
parallel edge, building connector at base walking speed -- for *all*
destinations within the pre-declared access threshold, using scipy's compiled
Dijkstra.  ``tests/paretiz_core`` and the validation run check that the
recomputed existing-site costs reproduce A07 for the shared pairs.

Parameter choices (recorded in ``meta`` and the run manifest; all provisional
until data contract v2 replaces them):
* capacity scenario S2 (3.5 m2/person); existing K_j = A05 ``capacity_S2``;
* upgrade dK = A05 usable S2 area of that near-miss site / 3.5;
* create dK = area x median(usable_S2 / net_area over eligible sites) / 3.5
  (a data-derived usable share; A05's setback/debris/slope rule cannot be
  re-run for planned parcels without building-height and DEM inputs);
* relative proxy cost q: create 1.0 / m2, upgrade 0.4 / m2 (A12 constants),
  ``relative_proxy_only``;
* audit class from A06b ``screen_class``: context_only_requires_parcel_review ->
  conditional_review; hard_constraint_review / protection_review ->
  hard_exclusion.  No Paper-01 candidate is ``model_eligible``; runs on this
  adapter must enable ``conditional_review`` and are labelled conditional.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import pandas as pd

from ..contract import ProblemInstance, build_instance

BASE_SPEED_MPS = 4.5 * 1000.0 / 3600.0
BOUNDARY_SAMPLE_M = 50.0
PROFILE_COST_COLUMN = {
    "N0_undisrupted": ("length_m", None, 1.0 / BASE_SPEED_MPS),
    "N1_degraded": ("cost_s_N1_degraded", None, 1.0),
    "N2_closure": ("cost_s_N2_closure", "passable_N2_closure", 1.0),
}
S2_M2_PER_PERSON = 3.5
SCREEN_TO_AUDIT = {
    "context_only_requires_parcel_review": "conditional_review",
    "hard_constraint_review": "hard_exclusion",
    "protection_review": "hard_exclusion",
}


@dataclass(frozen=True)
class Paper01Config:
    profile: str = "N1_degraded"
    capacity_scenario: str = "S2_short_term_shelter"
    access_threshold_s: float = 900.0
    budget_share: float = 0.10            # of the total eligible candidate cost
    include_conditional_review: bool = True
    create_cost_per_m2: float = 1.0
    upgrade_cost_per_m2: float = 0.4

    def to_dict(self) -> dict:
        return asdict(self)


DATA_ROOT_ENV = "PARETIZ_DATA_ROOT"


def default_root() -> Path:
    """The repository checkout this package lives in (the pre-R1 behaviour)."""
    return Path(__file__).resolve().parents[3]


def data_root(root: Path | str | None = None) -> Path:
    """Root under which ``03_data_repository/`` (and the adapter cache) is found.

    Resolution order (request R1): the ``PARETIZ_DATA_ROOT`` environment variable,
    then the explicit ``root`` argument, then :func:`default_root`.  With the
    variable unset and no argument the result is identical to the old layout.
    """
    import os

    env = os.environ.get(DATA_ROOT_ENV, "").strip()
    if env:
        return Path(env).expanduser()
    if root is not None:
        return Path(root)
    return default_root()


def repo_root() -> Path:
    return data_root()


def data_dir(root: Path | None = None) -> Path:
    return data_root(root) / "03_data_repository" / "02_interim" / "paper01"


def cache_dir(root: Path | None = None) -> Path:
    d = data_root(root) / "06_analysis_outputs" / "final_runs" / "cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


INPUT_FILES = ("a03_building_demand.parquet", "a05_emergency_capacity.parquet", "a06_pedestrian_cost_network.parquet",
               "a06b_candidate_feasibility.parquet", "a09_vulnerability_weighted_demand.parquet",
               "a10_candidates_create.parquet", "a10_candidates_upgrade.parquet", "a02_open_space_inventory.parquet")


def input_hashes(root: Path | None = None) -> dict:
    cache = cache_dir(root) / "paper01_input_hashes.json"
    dd = data_dir(root)
    stamp = {f: (dd / f).stat().st_mtime_ns for f in INPUT_FILES}
    if cache.exists():
        old = json.loads(cache.read_text())
        if old.get("mtime_ns") == stamp:
            return old["sha256"]
    hashes = {f: file_sha256(dd / f) for f in INPUT_FILES}
    cache.write_text(json.dumps({"mtime_ns": stamp, "sha256": hashes}, indent=1))
    return hashes


# ------------------------------------------------------------------ routing
def _graph(edges: pd.DataFrame, profile: str):
    col, passable, factor = PROFILE_COST_COLUMN[profile]
    e = edges if passable is None else edges[edges[passable].astype(bool)]
    e = e[e["u"] != e["v"]]
    lo = np.minimum(e["u"].to_numpy(), e["v"].to_numpy())
    hi = np.maximum(e["u"].to_numpy(), e["v"].to_numpy())
    wt = e[col].to_numpy(dtype=float) * factor
    if not np.all(np.isfinite(wt)) or np.any(wt < 0):
        raise ValueError(f"network cost column {col} has NaN/inf/negative values for passable edges")
    ded = pd.DataFrame({"lo": lo, "hi": hi, "w": wt}).groupby(["lo", "hi"], as_index=False)["w"].min()
    return ded


def _node_table(edges_geo) -> pd.DataFrame:
    import shapely

    g = edges_geo.geometry.to_numpy()
    s, t = shapely.get_point(g, 0), shapely.get_point(g, -1)
    nodes = pd.concat([
        pd.DataFrame({"node_id": edges_geo["u"].to_numpy(), "x": shapely.get_x(s), "y": shapely.get_y(s)}),
        pd.DataFrame({"node_id": edges_geo["v"].to_numpy(), "x": shapely.get_x(t), "y": shapely.get_y(t)}),
    ], ignore_index=True).drop_duplicates("node_id").reset_index(drop=True)
    return nodes


def _entry_points(ids, geoms) -> pd.DataFrame:
    rows_id, xs, ys = [], [], []
    for fid, geom in zip(ids, geoms):
        polys = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom]
        pts = []
        for poly in polys:
            ring = poly.exterior
            length = ring.length
            if length < 1e-6:
                continue
            n = max(1, round(length / BOUNDARY_SAMPLE_M))
            for dd in np.linspace(0.0, length, n, endpoint=False):
                pts.append(ring.interpolate(dd))
        if not pts:
            pts = [geom.representative_point()]
        for p in pts:
            rows_id.append(fid)
            xs.append(p.x)
            ys.append(p.y)
    return pd.DataFrame({"dest_id": rows_id, "x": xs, "y": ys})


def route_od(root: Path | None, profile: str, threshold_s: float, dest_ids, dest_geoms,
             building_ids, building_pts, *, batch: int = 48, log=print) -> pd.DataFrame:
    """Network OD (seconds) from every destination to every building within threshold."""
    import geopandas as gpd
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra
    from scipy.spatial import cKDTree

    dd = data_dir(root)
    edges = gpd.read_parquet(dd / "a06_pedestrian_cost_network.parquet",
                             columns=["u", "v", "length_m", "cost_s_N1_degraded", "cost_s_N2_closure",
                                      "passable_N2_closure", "geometry"])
    if edges.crs is None or edges.crs.to_epsg() != 5253:
        raise ValueError(f"network CRS must be EPSG:5253 (got {edges.crs})")
    nodes = _node_table(edges)
    ded = _graph(pd.DataFrame(edges.drop(columns="geometry")), profile)
    nid = {n: k for k, n in enumerate(nodes["node_id"].to_numpy().tolist())}
    nn = len(nodes)
    tree = cKDTree(nodes[["x", "y"]].to_numpy())
    # buildings snap (nearest node, Euclidean connector walked at base speed -- as A07)
    bxy = np.column_stack([building_pts.x, building_pts.y])
    bdist, bnode = tree.query(bxy)
    bconn_s = bdist / BASE_SPEED_MPS
    # destination entries
    ent = _entry_points(dest_ids, dest_geoms)
    edist, enode = tree.query(ent[["x", "y"]].to_numpy())
    ent["node"] = enode
    ent["w"] = edist / BASE_SPEED_MPS
    ent = ent.groupby(["dest_id", "node"], as_index=False)["w"].min()
    dest_list = list(dict.fromkeys(dest_ids))
    dpos = {d: k for k, d in enumerate(dest_list)}
    nv = len(dest_list)
    u = np.fromiter((nid[x] for x in ded["lo"]), dtype=np.int64, count=len(ded))
    v = np.fromiter((nid[x] for x in ded["hi"]), dtype=np.int64, count=len(ded))
    w = ded["w"].to_numpy()
    vs = nn + ent["dest_id"].map(dpos).to_numpy()
    # strictly positive weights: csgraph treats explicit zeros as missing edges
    w = np.maximum(w, 1e-9)
    ew = np.maximum(ent["w"].to_numpy(), 1e-9)
    rows = np.concatenate([u, v, vs])
    cols = np.concatenate([v, u, ent["node"].to_numpy()])
    vals = np.concatenate([w, w, ew])
    G = csr_matrix((vals, (rows, cols)), shape=(nn + nv, nn + nv))
    G.sum_duplicates()  # duplicates cannot arise (dedup above), kept as guard
    parts = []
    t0 = time.perf_counter()
    bnode_arr = bnode.astype(np.int64)
    for s in range(0, nv, batch):
        idx = np.arange(s, min(s + batch, nv)) + nn
        D = dijkstra(G, directed=True, indices=idx, limit=threshold_s)
        for r, vi in enumerate(idx):
            cost = D[r, bnode_arr] + bconn_s
            ok = np.flatnonzero(cost <= threshold_s)
            if len(ok):
                parts.append(pd.DataFrame({"building_id": building_ids[ok], "dest_id": dest_list[vi - nn],
                                           "cost_s": cost[ok]}))
        if log and (s // batch) % 20 == 0:
            log(f"  routed {min(s + batch, nv)}/{nv} destinations in {time.perf_counter() - t0:.0f}s")
    od = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["building_id", "dest_id", "cost_s"])
    od.attrs["building_connector_p95_m"] = float(np.quantile(bdist, 0.95))
    return od


# ------------------------------------------------------------------ instance
def load_tables(root: Path | None = None) -> dict:
    import geopandas as gpd

    dd = data_dir(root)
    a09 = pd.read_parquet(dd / "a09_vulnerability_weighted_demand.parquet",
                          columns=["building_id", "unit_id", "ilce_key", "pop_est", "vulnerability_index"])
    a03 = gpd.read_parquet(dd / "a03_building_demand.parquet", columns=["building_id", "geometry"])
    for name, g in (("a03", a03),):
        if g.crs is None or g.crs.to_epsg() != 5253:
            raise ValueError(f"{name} CRS must be EPSG:5253 (got {g.crs})")
    dem = a09.merge(a03, on="building_id", how="left", validate="one_to_one")
    dem = gpd.GeoDataFrame(dem, geometry="geometry", crs=a03.crs)
    # "veri yok": no geometry / empty geometry -> cannot be routed for data reasons
    dem["data_ok"] = dem.geometry.notna() & ~dem.geometry.is_empty
    a05 = gpd.read_parquet(dd / "a05_emergency_capacity.parquet")
    cre = gpd.read_parquet(dd / "a10_candidates_create.parquet")
    upg = gpd.read_parquet(dd / "a10_candidates_upgrade.parquet")
    scr = pd.read_parquet(dd / "a06b_candidate_feasibility.parquet", columns=["candidate_id", "screen_class"])
    return {"demand": dem, "a05": a05, "create": cre, "upgrade": upg, "screen": scr}


def build_paper01_instance(cfg: Paper01Config = Paper01Config(), root: Path | None = None, log=print) -> ProblemInstance:
    import geopandas as gpd

    t = load_tables(root)
    dem, a05, cre, upg, scr = t["demand"], t["a05"], t["create"], t["upgrade"], t["screen"]
    if cfg.capacity_scenario != "S2_short_term_shelter":
        raise NotImplementedError("Paper-01 adapter implements the S2 base capacity scenario only")
    eligible = a05[a05["is_emergency_eligible"].astype(bool)].copy()
    share = (eligible["usable_m2_S2_short_term_shelter"] / eligible["net_area_m2"]).replace([np.inf, -np.inf], np.nan).dropna()
    usable_share = float(share.median())
    # upgrade -> physical near-miss site (A02/A05 os_id) via representative point
    up_pts = gpd.GeoDataFrame(upg[["candidate_id"]], geometry=upg.geometry.representative_point(), crs=upg.crs)
    sites = a05[a05["is_intervention_candidate"].astype(bool)][["os_id", "usable_m2_S2_short_term_shelter", "geometry"]]
    j = gpd.sjoin(up_pts, sites, how="left", predicate="within").drop_duplicates("candidate_id")
    upg = upg.merge(j[["candidate_id", "os_id", "usable_m2_S2_short_term_shelter"]], on="candidate_id", how="left")
    unmatched_upgrades = int(upg["os_id"].isna().sum())
    audit = dict(zip(scr["candidate_id"], scr["screen_class"].map(SCREEN_TO_AUDIT)))

    fac_ids = eligible["os_id"].tolist() + cre["candidate_id"].map(lambda s: f"site:{s}").tolist() + \
        upg["candidate_id"].map(lambda s: f"site:{s}").tolist()
    fac_kind = ["existing"] * len(eligible) + ["create_site"] * len(cre) + ["upgrade_site"] * len(upg)
    base_cap = eligible["capacity_S2_short_term_shelter"].fillna(0).tolist() + [0.0] * (len(cre) + len(upg))
    cand_ids = cre["candidate_id"].tolist() + upg["candidate_id"].tolist()
    cand_kind = ["create"] * len(cre) + ["upgrade"] * len(upg)
    cand_fac = [f"site:{s}" for s in cand_ids]
    dk = (cre["area_m2"] * usable_share / S2_M2_PER_PERSON).tolist() + \
        (upg["usable_m2_S2_short_term_shelter"].fillna(0) / S2_M2_PER_PERSON).tolist()
    q = (cre["area_m2"] * cfg.create_cost_per_m2).tolist() + (upg["area_m2"] * cfg.upgrade_cost_per_m2).tolist()
    cand_audit = [audit.get(c, "data_insufficient") for c in cand_ids]

    # OD (cached by profile/threshold/input hashes)
    hashes = input_hashes(root)
    key = hashlib.sha256(json.dumps([cfg.profile, cfg.access_threshold_s, hashes, BOUNDARY_SAMPLE_M, "v1"],
                                    sort_keys=True).encode()).hexdigest()[:16]
    od_path = cache_dir(root) / f"paper01_od_{cfg.profile}_{int(cfg.access_threshold_s)}s_{key}.parquet"
    if od_path.exists():
        od = pd.read_parquet(od_path)
        log(f"OD cache hit: {od_path.name} ({len(od):,} pairs)")
    else:
        log(f"routing OD ({cfg.profile}, <= {cfg.access_threshold_s:.0f}s) ...")
        dest_geoms = list(eligible.geometry) + list(cre.geometry) + list(upg.geometry)
        routable = dem[dem["data_ok"]]
        pts = routable.geometry.representative_point()
        od = route_od(root, cfg.profile, cfg.access_threshold_s, fac_ids, dest_geoms,
                      routable["building_id"].to_numpy(), pts, log=log)
        od.to_parquet(od_path, index=False)
    # total candidate cost of the admissible pool defines the budget share
    allowed = ["model_eligible"] + (["conditional_review"] if cfg.include_conditional_review else [])
    pool_cost = float(sum(qq for qq, a, d_ in zip(q, cand_audit, dk) if a in allowed and d_ > 0))
    budget = cfg.budget_share * pool_cost
    meta = {
        "adapter": "paper01", "adapter_config": cfg.to_dict(), "crs": "EPSG:5253",
        "input_sha256": hashes, "od_cache": od_path.name, "od_method": "A07 method re-run (scipy Dijkstra), all pairs <= threshold",
        "capacity_model": {"scenario": cfg.capacity_scenario, "m2_per_person": S2_M2_PER_PERSON,
                           "existing": "A05 capacity_S2", "upgrade": "A05 usable_m2_S2 / 3.5",
                           "create": "area_m2 * median eligible usable share / 3.5",
                           "create_usable_share": usable_share, "status": "provisional_until_data_contract_v2"},
        "cost_model": {"create_per_m2": cfg.create_cost_per_m2, "upgrade_per_m2": cfg.upgrade_cost_per_m2,
                       "unit": "relative_proxy_only", "budget_share_of_pool_cost": cfg.budget_share,
                       "pool_cost": pool_cost},
        "audit_mapping": SCREEN_TO_AUDIT, "upgrade_unmatched_to_site": unmatched_upgrades,
        "conditional_review_included": cfg.include_conditional_review,
        "demand_unit": "building (a09 pop_est > 0)", "vulnerability": "a09 vulnerability_index",
    }
    inst = build_instance(
        name=f"paper01_FUR_{cfg.profile}_S2_T{int(cfg.access_threshold_s)}",
        demand_ids=dem["building_id"].to_numpy(), d=dem["pop_est"].to_numpy(), w=dem["vulnerability_index"].to_numpy(),
        facility_ids=fac_ids, facility_kind=fac_kind, base_cap=base_cap,
        cand_ids=cand_ids, cand_kind=cand_kind, cand_facility_ids=cand_fac, cand_dk=dk, cand_q=q, cand_audit=cand_audit,
        od_demand_ids=od["building_id"].to_numpy(), od_facility_ids=od["dest_id"].to_numpy(), od_cost=od["cost_s"].to_numpy(),
        budget=budget, access_threshold=cfg.access_threshold_s, profile=cfg.profile, scenario=cfg.capacity_scenario,
        cost_source="network", allowed_audit=allowed, meta=meta, demand_data_ok=dem["data_ok"].to_numpy(),
    )
    return inst


def demand_attributes(root: Path | None = None) -> pd.DataFrame:
    """building_id -> unit_id / ilce_key (for geographically representative reductions)."""
    return pd.read_parquet(data_dir(root) / "a09_vulnerability_weighted_demand.parquet",
                           columns=["building_id", "unit_id", "ilce_key"])


def building_snap(root: Path | None = None) -> pd.DataFrame:
    """building_id -> snapped network node and connector cost (s), exactly as routed."""
    import geopandas as gpd
    from scipy.spatial import cKDTree

    dd = data_dir(root)
    edges = gpd.read_parquet(dd / "a06_pedestrian_cost_network.parquet", columns=["u", "v", "geometry"])
    nodes = _node_table(edges)
    a03 = gpd.read_parquet(dd / "a03_building_demand.parquet", columns=["building_id", "geometry"])
    pts = a03.geometry.representative_point()
    dist, idx = cKDTree(nodes[["x", "y"]].to_numpy()).query(np.column_stack([pts.x, pts.y]))
    return pd.DataFrame({"building_id": a03["building_id"].to_numpy(),
                         "node_id": nodes["node_id"].to_numpy()[idx], "connector_s": dist / BASE_SPEED_MPS})


def aggregate_by_snap_node(inst: ProblemInstance, root: Path | None = None):
    """(snap node x vulnerability) aggregation of a Paper-01 building instance."""
    from ..contract import aggregate_demand

    snap = building_snap(root).set_index("building_id").loc[inst.demand_ids.astype(str)]
    key = snap["node_id"].astype(str).to_numpy() + "|" + np.round(inst.w, 6).astype(str)
    return aggregate_demand(inst, key, snap["connector_s"].to_numpy(), label="snapnode_x_w")
