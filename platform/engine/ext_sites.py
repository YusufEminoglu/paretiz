"""Candidate-site explorer and manual scenario sketch ("Aday Alan Gezgini & Senaryo Eskizi").

Read-only and exploratory. Nothing here optimises or recommends: the user
hand-picks candidates and the module reports what the published thesis data
say about them.

* Candidate pool: data contract v2 ``tf_candidates`` (create + upgrade, with
  audit, ownership, instrument, q_j, ΔK) joined with the Paper 01 typology
  (``a10_candidates_*`` need metrics, ``a13`` roster). Protect and connect
  candidates come from Paper 01 only and cannot be sketched (outside the
  create+upgrade decision space).
* Context: demand-node population (building population snapped to network
  nodes, ``tf_demand_nodes.d_n``) within 400/800 m of the site edge, and the
  edge-to-edge distance to the nearest other existing park of the daily supply
  set, both Euclidean in EPSG:5253.
* Sketch evaluation: the published sparse node→facility OD
  (``tf_od_node_facility`` + daily extra, cut off at 1800 s). Baseline = the
  minimum walking cost of every demand node to the existing supply of the
  chosen mode; after = the same minimum with the picked candidates added. No
  capacity allocation, no objective (U/C/R/Q) is recomputed.

Missing values stay ``None`` ("Veri yok"); nothing is zero-filled.
"""

from __future__ import annotations

import csv
import math
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

TF_DIR = Path("03_data_repository") / "02_interim" / "thesis_final"
THRESHOLDS_S = (300, 600, 900)
MODES = {
    # mode: (network cost column, capacity column, description)
    "daily": ("cost_s_N0", "dK_DAILY"),
    "emergency": ("cost_s_N1", "dK_S2"),
}
KINDS = ("create", "upgrade", "protect", "connect")
SKETCH_KINDS = ("create", "upgrade")
MAX_PICKS = 12
MAX_PORTFOLIO = 400
SORT_KEYS = {"priority_rank", "area_m2", "insufficiency_rate", "vulnerability_index", "q_j", "pop_400", "pop_800",
             "nearest_park_m", "alone_new_600_daily", "alone_new_600_emergency", "candidate_id"}
RADAR_AXES = (
    ("area_m2", "sites.ax.area"),
    ("insufficiency_rate", "sites.ax.need"),
    ("vulnerability_index", "sites.ax.vuln"),
    ("pop_400", "sites.ax.pop400"),
    ("alone_new_600_{mode}", "sites.ax.new10"),
    ("nearest_park_m", "sites.ax.isolation"),
    ("q_j", "sites.ax.cost"),
)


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


class SitesUnavailable(RuntimeError):
    """A required source table is missing or unreadable."""


class SitesData:
    """Lazily loaded, process-wide read-only tables for the sites extension."""

    def __init__(self, thesis_root: Path, platform_root: Path):
        self.thesis_root = Path(thesis_root)
        self.paper01 = Path(platform_root) / "data" / "paper01"
        self._lock = threading.RLock()
        self._pool: Any = None
        self._net: dict[str, Any] | None = None
        self._mahalle_fc: dict[str, Any] | None = None
        self.timings: dict[str, float] = {}
        self._warm_thread: threading.Thread | None = None
        self._warm_error: str | None = None

    # ------------------------------------------------------------ paths
    def _tf(self, name: str) -> Path:
        path = self.thesis_root / TF_DIR / name
        if not path.is_file():
            raise SitesUnavailable(f"Kaynak tablo yok: {TF_DIR.as_posix()}/{name}")
        return path

    def _p01(self, name: str) -> Path:
        path = self.paper01 / name
        if not path.is_file():
            raise SitesUnavailable(f"Makale 01 kaynağı yok: data/paper01/{name}")
        return path

    def inputs(self) -> list[str]:
        return [
            f"{TF_DIR.as_posix()}/tf_candidates.parquet",
            f"{TF_DIR.as_posix()}/tf_demand_nodes.parquet",
            f"{TF_DIR.as_posix()}/tf_od_node_facility.parquet",
            f"{TF_DIR.as_posix()}/tf_od_node_facility_daily_extra.parquet",
            f"{TF_DIR.as_posix()}/tf_facilities_existing.parquet",
            f"{TF_DIR.as_posix()}/tf_facilities_existing_daily.parquet",
            "data/paper01/a10_candidates_{create,upgrade,protect,connect}.parquet",
            "data/paper01/a13_intervention_typology_full_roster.csv",
            "data/paper01/a01_fur_mahalle.parquet",
        ]

    # ------------------------------------------------------------ warm-up
    def status(self) -> dict[str, Any]:
        return {"pool_ready": self._pool is not None, "network_ready": self._net is not None,
                "warming": bool(self._warm_thread and self._warm_thread.is_alive()),
                "error": self._warm_error, "timings_s": dict(self.timings)}

    def warm(self) -> None:
        with self._lock:
            if self._pool is not None and self._net is not None:
                return
            if self._warm_thread and self._warm_thread.is_alive():
                return

            def run() -> None:
                try:
                    self.network()
                    self.pool()
                    self._warm_error = None
                except Exception as exc:  # pragma: no cover - surfaced through status()
                    self._warm_error = str(exc)

            self._warm_thread = threading.Thread(target=run, name="ext-sites-warm", daemon=True)
            self._warm_thread.start()

    # ------------------------------------------------------------ network
    def network(self) -> dict[str, Any]:
        if self._net is not None:
            return self._net
        with self._lock:
            if self._net is not None:
                return self._net
            t0 = time.perf_counter()
            import pandas as pd
            import pyarrow as pa
            import pyarrow.parquet as pq

            import geopandas as gpd

            nodes = gpd.read_parquet(self._tf("tf_demand_nodes.parquet"), columns=["node_id", "d_n", "w_n", "unit_id", "geometry"]).to_crs(epsg=5253)
            nodes = nodes.sort_values("node_id").reset_index(drop=True)
            node_ids = nodes["node_id"].to_numpy(np.int64)
            parts_fac, parts_node, parts_n0, parts_n1 = [], [], [], []
            uniques: list[str] = []
            lookup: dict[str, int] = {}
            for name in ("tf_od_node_facility.parquet", "tf_od_node_facility_daily_extra.parquet"):
                table = pq.read_table(self._tf(name), columns=["node_id", "facility_id", "cost_s_N0", "cost_s_N1"],
                                      read_dictionary=["facility_id"])
                fac = table.column("facility_id")
                if not pa.types.is_dictionary(fac.type):
                    fac = pa.chunked_array([pa.compute.dictionary_encode(c) for c in fac.chunks])
                fac = fac.unify_dictionaries()
                if fac.num_chunks:
                    local = [str(v) for v in fac.chunks[0].dictionary.to_pylist()]
                    remap = np.empty(len(local), dtype=np.int32)
                    for i, fid in enumerate(local):
                        if fid not in lookup:
                            lookup[fid] = len(uniques)
                            uniques.append(fid)
                        remap[i] = lookup[fid]
                    parts_fac.append(np.concatenate([remap[c.indices.to_numpy(zero_copy_only=False)] for c in fac.chunks]))
                parts_node.append(table.column("node_id").to_numpy())
                parts_n0.append(table.column("cost_s_N0").to_numpy().astype(np.float32, copy=False))
                parts_n1.append(table.column("cost_s_N1").to_numpy().astype(np.float32, copy=False))
                del table, fac
            fac_codes = np.concatenate(parts_fac)
            fac_uniques = uniques
            node_raw = np.concatenate(parts_node)
            node_ix = np.searchsorted(node_ids, node_raw)
            node_ix = np.clip(node_ix, 0, len(node_ids) - 1)
            valid = node_ids[node_ix] == node_raw
            cost = {"cost_s_N0": np.concatenate(parts_n0), "cost_s_N1": np.concatenate(parts_n1)}
            order = np.argsort(fac_codes[valid], kind="stable")
            codes_sorted = fac_codes[valid][order]
            nodes_sorted = node_ix[valid][order].astype(np.int32)
            costs_sorted = {}
            for key, arr in cost.items():
                c = arr[valid][order]
                c = np.where(np.isfinite(c), c, np.inf).astype(np.float32)
                costs_sorted[key] = c
            offsets = np.zeros(len(fac_uniques) + 1, dtype=np.int64)
            np.cumsum(np.bincount(codes_sorted, minlength=len(fac_uniques)), out=offsets[1:])
            fac_index = {str(fid): i for i, fid in enumerate(fac_uniques)}

            # Baseline supply sets
            emerg = pd.read_parquet(self._tf("tf_facilities_existing.parquet"), columns=["facility_id"])["facility_id"].astype(str)
            daily = pd.read_parquet(self._tf("tf_facilities_existing_daily.parquet"),
                                    columns=["facility_id", "in_daily_supply", "upgrade_candidate_id"])
            daily = daily[daily["in_daily_supply"].fillna(False).astype(bool)]
            daily_ids: set[str] = set()
            daily_upgrade_ids: set[str] = set()
            for fid, upg in zip(daily["facility_id"].astype(str), daily["upgrade_candidate_id"]):
                if fid in fac_index:
                    daily_ids.add(fid)
                elif _s(upg) and str(upg) in fac_index:
                    daily_ids.add(str(upg))  # existing small space routed under its upgrade-candidate id
                if _s(upg):
                    daily_upgrade_ids.add(str(upg))
            supply = {"emergency": sorted(f for f in emerg if f in fac_index), "daily": sorted(daily_ids)}
            n_nodes = len(node_ids)
            baseline = {}
            for mode, (col, _) in MODES.items():
                base = np.full(n_nodes, np.inf, dtype=np.float32)
                selected = np.zeros(len(fac_uniques), dtype=bool)
                selected[[fac_index[f] for f in supply[mode]]] = True
                mask = selected[codes_sorted]
                np.minimum.at(base, nodes_sorted[mask], costs_sorted[col][mask])
                baseline[mode] = base
            unit = nodes["unit_id"].astype(str).to_numpy()
            unit_codes, unit_uniques = pd.factorize(unit)
            self._net = {
                "node_ids": node_ids,
                "d": nodes["d_n"].to_numpy(np.float64),
                "w": nodes["w_n"].to_numpy(np.float64),
                "xy": np.column_stack([nodes.geometry.x.to_numpy(), nodes.geometry.y.to_numpy()]),
                "unit_codes": unit_codes,
                "units": [str(u) for u in unit_uniques],
                "fac_index": fac_index,
                "offsets": offsets,
                "nodes_sorted": nodes_sorted,
                "costs": costs_sorted,
                "baseline": baseline,
                "supply_counts": {m: len(v) for m, v in supply.items()},
                "daily_upgrade_ids": daily_upgrade_ids,
                "od_rows": int(len(nodes_sorted)),
            }
            self.timings["network_load"] = round(time.perf_counter() - t0, 2)
            return self._net

    def _rows_of(self, facility_id: str, col: str) -> tuple[np.ndarray, np.ndarray] | None:
        net = self.network()
        code = net["fac_index"].get(facility_id)
        if code is None:
            return None
        a, b = net["offsets"][code], net["offsets"][code + 1]
        return net["nodes_sorted"][a:b], net["costs"][col][a:b]

    # ------------------------------------------------------------ pool
    def pool(self) -> Any:
        if self._pool is not None:
            return self._pool
        with self._lock:
            if self._pool is not None:
                return self._pool
            t0 = time.perf_counter()
            import geopandas as gpd
            import pandas as pd

            tf = gpd.read_parquet(self._tf("tf_candidates.parquet"))
            keep = ["candidate_id", "candidate_type", "unit_id", "ilce_key", "area_m2", "audit_class", "audit_reasons",
                    "ownership_class", "implementation_instrument", "q_j", "dK_S0", "dK_S1", "dK_S2", "dK_S3", "dK_DAILY",
                    "existing_overlap_share", "access_points", "access_min_connector_m", "uip_dominant_class",
                    "nip_dominant_class", "own_ibb_property_share", "own_acquisition_likely_share", "hz_soil_ZE_share",
                    "hz_fault_dist_m", "hz_liq_prob_scenario", "hz_coastal_worst_band", "slope_dem_mean_pct", "in_paper01_pool",
                    "geometry"]
            tf = tf[[c for c in keep if c in tf.columns]].copy()
            tf["source"] = "thesis_final_v2"
            a10 = []
            for kind in KINDS:
                frame = gpd.read_parquet(self._p01(f"a10_candidates_{kind}.parquet"))
                a10.append(frame)
            a10 = pd.concat(a10, ignore_index=True)
            need_cols = ["candidate_id", "trigger", "priority_rank", "insufficiency_rate", "vulnerability_index",
                         "vulnerability_tier", "insufficiency_tier", "plan_verified", "served_pop", "vulnerable_served_pop", "length_m"]
            need = pd.DataFrame(a10[[c for c in need_cols if c in a10.columns]])
            # Paper 01 need metrics are mahalle-level; candidates added in data contract v2 take their mahalle's value.
            unit_need = a10.groupby("unit_id")[["insufficiency_rate", "vulnerability_index"]].first()
            tf = tf.merge(need, on="candidate_id", how="left")
            miss = tf["insufficiency_rate"].isna() & tf["unit_id"].isin(unit_need.index)
            tf["need_from_unit"] = miss
            tf.loc[miss, "insufficiency_rate"] = tf.loc[miss, "unit_id"].map(unit_need["insufficiency_rate"])
            tf.loc[miss, "vulnerability_index"] = tf.loc[miss, "unit_id"].map(unit_need["vulnerability_index"])
            other = a10[a10["candidate_type"].isin(["protect", "connect"])].copy()
            other["source"] = "paper01_a10"
            other["need_from_unit"] = False
            pool = pd.concat([tf, other.to_crs(tf.crs)], ignore_index=True)
            pool = gpd.GeoDataFrame(pool, geometry="geometry", crs=tf.crs).to_crs(epsg=5253)
            roster = pd.read_csv(self._p01("a13_intervention_typology_full_roster.csv"), low_memory=False,
                                 usecols=["candidate_id", "final_class", "evidence_tier", "hazard_soft_share"])
            pool = pool.merge(roster, on="candidate_id", how="left")
            pool = pool.drop_duplicates("candidate_id").reset_index(drop=True)
            mah = pd.read_parquet(self._p01("a01_fur_mahalle.parquet"), columns=["unit_id", "mahalle_key"])
            pool["mahalle"] = pool["unit_id"].map(dict(zip(mah["unit_id"], mah["mahalle_key"])))
            pts = pool.geometry.representative_point().to_crs(epsg=4326)
            pool["lon"] = pts.x.round(6)
            pool["lat"] = pts.y.round(6)
            self._context(pool)
            self._alone(pool)
            # percentile ranks within the same candidate type (radar)
            for template, _ in RADAR_AXES:
                for col in {template.format(mode=m) for m in MODES}:
                    if col in pool.columns:
                        pool[f"pct_{col}"] = pool.groupby("candidate_type")[col].rank(pct=True, na_option="keep")
            pool = pool.set_index("candidate_id", drop=False)
            self._pool = pool
            self.timings["pool_build"] = round(time.perf_counter() - t0, 2)
            return pool

    def _context(self, pool: Any) -> None:
        """Population within 400/800 m and nearest other existing park (Euclidean, EPSG:5253)."""
        import geopandas as gpd
        import shapely

        net = self.network()
        xy, d = net["xy"], net["d"]
        poly_mask = pool["candidate_type"].isin(["create", "upgrade", "protect"]).to_numpy()
        geoms = pool.geometry.to_numpy()
        tree = shapely.STRtree(shapely.points(xy))
        for radius in (400, 800):
            values = np.full(len(pool), np.nan)
            idx = np.nonzero(poly_mask)[0]
            # buffer + prepared "intersects" is much faster than polygon/point dwithin on large sites
            zones = shapely.buffer(geoms[idx], radius, quad_segs=6)
            pairs = tree.query(zones, predicate="intersects")
            sums = np.bincount(pairs[0], weights=d[pairs[1]], minlength=len(idx))
            values[idx] = sums
            pool[f"pop_{radius}"] = values
        parks = gpd.read_parquet(self._tf("tf_facilities_existing_daily.parquet"),
                                 columns=["facility_id", "in_daily_supply", "upgrade_candidate_id", "geometry"]).to_crs(epsg=5253)
        parks = parks[parks["in_daily_supply"].fillna(False).astype(bool)].reset_index(drop=True)
        pgeoms = parks.geometry.to_numpy()
        ptree = shapely.STRtree(pgeoms)
        upg = parks["upgrade_candidate_id"].astype(object).to_numpy()
        nearest = np.full(len(pool), np.nan)
        idx = np.nonzero(poly_mask)[0]
        cand_ids = pool["candidate_id"].to_numpy()
        for radius in (600.0, 2000.0, 6000.0):
            todo = idx[~np.isfinite(nearest[idx])]
            if not len(todo):
                break
            pairs = ptree.query(geoms[todo], predicate="dwithin", distance=radius)
            if not pairs.shape[1]:
                continue
            cg, pg = geoms[todo][pairs[0]], pgeoms[pairs[1]]
            dist = shapely.distance(cg, pg)
            # exclude the site itself: the same space (upgrade id) or a park overlapping it (protect / overlap)
            own = upg[pairs[1]] == cand_ids[todo][pairs[0]]
            overlap = shapely.intersects(cg, pg) & (shapely.area(shapely.intersection(cg, pg)) > 0.5 * np.minimum(shapely.area(cg), shapely.area(pg)))
            dist = np.where(own | overlap, np.inf, dist)
            best = np.full(len(todo), np.inf)
            np.minimum.at(best, pairs[0], dist)
            found = np.isfinite(best)
            nearest[todo[found]] = best[found]
        pool["nearest_park_m"] = nearest

    def _alone(self, pool: Any) -> None:
        """Persons newly within 10 min if a single candidate were added alone (per mode); ``None`` if not routed."""
        net = self.network()
        d = net["d"]
        for mode, (col, _) in MODES.items():
            base = net["baseline"][mode]
            new10 = np.full(len(pool), np.nan)
            reach10 = np.full(len(pool), np.nan)
            for i, (cid, kind) in enumerate(zip(pool["candidate_id"], pool["candidate_type"])):
                if kind not in SKETCH_KINDS:
                    continue
                rows = self._rows_of(str(cid), col)
                if rows is None:
                    continue
                nodes, cost = rows
                within = cost <= 600
                reach10[i] = float(d[nodes[within]].sum())
                new10[i] = float(d[nodes[within & (base[nodes] > 600)]].sum())
            pool[f"alone_new_600_{mode}"] = new10
            pool[f"reach_600_{mode}"] = reach10

    # ------------------------------------------------------------ queries
    @staticmethod
    def _row(r: Any) -> dict[str, Any]:
        return {
            "id": r["candidate_id"], "type": r["candidate_type"], "ilce": _s(r.get("ilce_key")), "unit_id": _s(r.get("unit_id")),
            "mahalle": _s(r.get("mahalle")), "area_m2": _f(r.get("area_m2")), "length_m": _f(r.get("length_m")),
            "audit": _s(r.get("audit_class")), "own": _s(r.get("ownership_class")), "instr": _s(r.get("implementation_instrument")),
            "q_j": _f(r.get("q_j")), "need": _f(r.get("insufficiency_rate")), "vuln": _f(r.get("vulnerability_index")),
            "rank": _f(r.get("priority_rank")), "pop_400": _f(r.get("pop_400")), "pop_800": _f(r.get("pop_800")),
            "nearest_park_m": _f(r.get("nearest_park_m")), "new10_daily": _f(r.get("alone_new_600_daily")),
            "new10_emergency": _f(r.get("alone_new_600_emergency")), "final_class": _s(r.get("final_class")),
            "lon": _f(r.get("lon")), "lat": _f(r.get("lat")),
            "sketchable": r["candidate_type"] in SKETCH_KINDS,
        }

    def facets(self) -> dict[str, Any]:
        pool = self.pool()
        return {
            "types": {k: int(v) for k, v in pool["candidate_type"].value_counts().items()},
            "ilce": sorted(str(x) for x in pool["ilce_key"].dropna().unique()),
            "audit": sorted(str(x) for x in pool["audit_class"].dropna().unique()),
            "own": sorted(str(x) for x in pool["ownership_class"].dropna().unique()),
            "area_range": [_f(pool["area_m2"].min()), _f(pool["area_m2"].max())],
            "total": int(len(pool)),
        }

    def query(self, *, types: list[str] | None = None, ilce: list[str] | None = None, audit: list[str] | None = None,
              own: list[str] | None = None, area_min: float | None = None, area_max: float | None = None,
              need_min: float | None = None, vuln_min: float | None = None, search: str | None = None,
              sort: str = "priority_rank", desc: bool = False, limit: int = 1500) -> dict[str, Any]:
        pool = self.pool()
        mask = np.ones(len(pool), dtype=bool)
        if types:
            mask &= pool["candidate_type"].isin(types).to_numpy()
        if ilce:
            mask &= pool["ilce_key"].isin(ilce).to_numpy()
        if audit:
            mask &= pool["audit_class"].isin(audit).to_numpy()
        if own:
            mask &= pool["ownership_class"].isin(own).to_numpy()
        if area_min is not None:
            mask &= (pool["area_m2"] >= area_min).to_numpy()
        if area_max is not None:
            mask &= (pool["area_m2"] <= area_max).to_numpy()
        if need_min is not None:
            mask &= (pool["insufficiency_rate"] >= need_min).to_numpy()
        if vuln_min is not None:
            mask &= (pool["vulnerability_index"] >= vuln_min).to_numpy()
        if search:
            s = search.strip().upper()
            hay = (pool["candidate_id"].astype(str) + " " + pool["mahalle"].fillna("").astype(str) + " " + pool["ilce_key"].fillna("").astype(str)).str.upper()
            mask &= hay.str.contains(s, regex=False).to_numpy()
        sub = pool[mask]
        if sort not in SORT_KEYS or sort not in sub.columns:
            sort = "priority_rank"
        sub = sub.sort_values(sort, ascending=not desc, na_position="last", kind="stable")
        limit = max(1, min(int(limit), 5000))
        rows = [self._row(r) for _, r in sub.head(limit).iterrows()]
        return {"total": int(mask.sum()), "returned": len(rows), "truncated": len(rows) < int(mask.sum()), "sort": sort,
                "desc": bool(desc), "rows": rows}

    def candidate(self, candidate_id: str, mode: str = "daily") -> dict[str, Any] | None:
        if mode not in MODES:
            raise ValueError("mode must be daily or emergency")
        pool = self.pool()
        if candidate_id not in pool.index:
            return None
        r = pool.loc[candidate_id]
        from shapely.geometry import mapping
        import geopandas as gpd

        geom = gpd.GeoSeries([r.geometry], crs=5253).to_crs(4326).simplify(0.000005, preserve_topology=True).iloc[0]
        row = self._row(r)
        row.update({
            "audit_reasons": _s(r.get("audit_reasons")), "plan_class": _s(r.get("uip_dominant_class")) or _s(r.get("nip_dominant_class")),
            "dK": {k: _f(r.get(k)) for k in ("dK_S0", "dK_S1", "dK_S2", "dK_S3", "dK_DAILY")},
            "trigger": _s(r.get("trigger")), "evidence_tier": _s(r.get("evidence_tier")),
            "vulnerability_tier": _s(r.get("vulnerability_tier")), "insufficiency_tier": _s(r.get("insufficiency_tier")),
            "existing_overlap_share": _f(r.get("existing_overlap_share")), "access_points": _f(r.get("access_points")),
            "access_min_connector_m": _f(r.get("access_min_connector_m")), "own_public_share": _f(r.get("own_ibb_property_share")),
            "own_acquisition_share": _f(r.get("own_acquisition_likely_share")), "hz_soil_ZE_share": _f(r.get("hz_soil_ZE_share")),
            "hz_fault_dist_m": _f(r.get("hz_fault_dist_m")), "slope_mean_pct": _f(r.get("slope_dem_mean_pct")),
            "served_pop": _f(r.get("served_pop")), "need_from_unit": bool(r.get("need_from_unit")) if r.get("need_from_unit") is not None else False,
            "source": _s(r.get("source")),
            "reach10_daily": _f(r.get("reach_600_daily")), "reach10_emergency": _f(r.get("reach_600_emergency")),
            "routed": self.network()["fac_index"].get(candidate_id) is not None,
            "in_daily_supply_already": candidate_id in self.network()["daily_upgrade_ids"],
        })
        radar = []
        for template, key in RADAR_AXES:
            col = template.format(mode=mode)
            radar.append({"key": key, "field": col, "value": _f(r.get(col)), "pct": _f(r.get(f"pct_{col}"))})
        row["radar"] = radar
        row["radar_mode"] = mode
        row["geometry"] = mapping(geom)
        return row

    # ------------------------------------------------------------ sketch
    def evaluate(self, candidate_ids: list[str], mode: str = "daily", map_threshold: int = 600,
                 max_picks: int = MAX_PICKS) -> dict[str, Any]:
        if mode not in MODES:
            raise ValueError("mode must be daily or emergency")
        if map_threshold not in THRESHOLDS_S:
            raise ValueError("map_threshold must be 300, 600 or 900")
        ids = list(dict.fromkeys(str(c) for c in candidate_ids))
        if not ids:
            raise ValueError("pick at least one candidate")
        if len(ids) > max_picks:
            raise ValueError(f"at most {max_picks} candidates")
        t0 = time.perf_counter()
        net = self.network()
        pool = self.pool()
        col, cap_col = MODES[mode]
        base = net["baseline"][mode]
        after = base.copy()
        d, w = net["d"], net["w"]
        unknown, not_sketchable, unrouted, used = [], [], [], []
        area_create = area_upgrade = 0.0
        q_sum, cap_sum, cap_missing, q_missing = 0.0, 0.0, 0, 0
        for cid in ids:
            if cid not in pool.index:
                unknown.append(cid)
                continue
            r = pool.loc[cid]
            if r["candidate_type"] not in SKETCH_KINDS:
                not_sketchable.append(cid)
                continue
            used.append(cid)
            area = _f(r.get("area_m2"))
            if area is not None:
                if r["candidate_type"] == "create":
                    area_create += area
                else:
                    area_upgrade += area
            q = _f(r.get("q_j"))
            if q is None:
                q_missing += 1  # Veri yok: never zero-fill q_j
            else:
                q_sum += q
            cap = _f(r.get(cap_col))
            if cap is None:
                cap_missing += 1
            else:
                cap_sum += cap
            rows = self._rows_of(cid, col)
            if rows is None:
                unrouted.append(cid)
                continue
            np.minimum.at(after, rows[0], rows[1])
        if not used:
            raise ValueError("none of the picked candidates is a create/upgrade candidate of the pool")
        totals = []
        for thr in THRESHOLDS_S:
            b, a = base <= thr, after <= thr
            new = a & ~b
            totals.append({
                "threshold_s": thr, "minutes": thr // 60,
                "pop_before": float(d[b].sum()), "pop_after": float(d[a].sum()), "pop_new": float(d[new].sum()),
                "wpop_new": float((d * w)[new].sum()),
            })
        improved = after < base
        finite_b = np.where(np.isfinite(base), base, 1800.0)
        finite_a = np.where(np.isfinite(after), after, 1800.0)
        gain = finite_b - finite_a
        imp_pop = float(d[improved].sum())
        mean_gain = float((gain[improved] * d[improved]).sum() / imp_pop) if imp_pop > 0 else None
        # mahalle change at the map threshold
        uc = net["unit_codes"]
        nunits = len(net["units"])
        pop_u = np.bincount(uc, weights=d, minlength=nunits)
        b_u = np.bincount(uc, weights=d * (base <= map_threshold), minlength=nunits)
        a_u = np.bincount(uc, weights=d * (after <= map_threshold), minlength=nunits)
        mahalle = []
        for i, unit in enumerate(net["units"]):
            if pop_u[i] <= 0:
                share_b = share_a = None
            else:
                share_b, share_a = b_u[i] / pop_u[i], a_u[i] / pop_u[i]
            mahalle.append({"unit_id": unit, "pop": float(pop_u[i]), "before": float(b_u[i]), "after": float(a_u[i]),
                            "delta": float(a_u[i] - b_u[i]), "share_before": share_b, "share_after": share_a,
                            "delta_pp": (share_a - share_b) * 100 if share_b is not None else None})
        changed = sorted((m for m in mahalle if m["delta"] > 0), key=lambda m: -m["delta"])
        elapsed = time.perf_counter() - t0
        return {
            "mode": mode, "network_cost": col, "capacity_field": cap_col, "map_threshold_s": map_threshold,
            "picked": ids, "used": used, "unknown": unknown, "not_sketchable": not_sketchable, "unrouted": unrouted,
            "n_create": int(sum(1 for c in used if pool.loc[c, "candidate_type"] == "create")),
            "n_upgrade": int(sum(1 for c in used if pool.loc[c, "candidate_type"] == "upgrade")),
            "area_create_m2": area_create, "area_upgrade_m2": area_upgrade,
            "q_sum": q_sum if q_missing < len(used) else None, "q_missing": q_missing,
            "capacity_sum": cap_sum if cap_missing < len(used) else None, "capacity_missing": cap_missing,
            "totals": totals, "pop_total": float(d.sum()),
            "improved_pop": imp_pop, "mean_gain_s": mean_gain,
            "sites": [{"id": c, "type": pool.loc[c, "candidate_type"], "lon": _f(pool.loc[c, "lon"]), "lat": _f(pool.loc[c, "lat"])} for c in used],
            "mahalle": mahalle, "mahalle_changed": len(changed), "top_mahalle": changed[:8],
            "baseline_supply_count": net["supply_counts"][mode],
            "elapsed_ms": round(elapsed * 1000, 1),
        }

    # ------------------------------------------------------------ final runs
    def run_frequency(self, store: Any, run_id: str, candidate_id: str) -> dict[str, Any]:
        run = store.get(run_id)
        contract = run.contract
        freq = {str(r.get("candidate_id")): _f(r.get("frequency")) for r in contract.get("selection_frequency") or []}
        solutions = contract["pareto_front"]["solutions"]
        n_in = sum(1 for s in solutions if any(i.get("candidate_id") == candidate_id for i in s.get("selected_interventions") or []))
        share = None
        path = (store.published_dir / run.entry["contract_path"]).parent / "candidate_stability.csv"
        if path.is_file():
            with path.open(encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle):
                    if row.get("candidate_id") == candidate_id:
                        share = _f(row.get("share_of_seeds_selecting"))
                        break
        return {"run_id": run_id, "title": contract.get("title"), "frequency": freq.get(candidate_id),
                "in_frequency_table": candidate_id in freq, "front_solutions": len(solutions),
                "front_solutions_with_candidate": n_in, "share_of_seeds": share,
                "research_result_ready": bool(contract.get("research_result_ready"))}

    # ------------------------------------------------------------ mahalle geometry
    def mahalle_fc(self) -> dict[str, Any]:
        if self._mahalle_fc is not None:
            return self._mahalle_fc
        import json

        import geopandas as gpd

        m = gpd.read_parquet(self._p01("a01_fur_mahalle.parquet"), columns=["unit_id", "ilce_key", "mahalle_key", "pop_total", "geometry"])
        m = m.to_crs(4326)
        m["geometry"] = m.geometry.simplify(0.00008, preserve_topology=True)
        self._mahalle_fc = json.loads(m.to_json(na="null", drop_id=True))
        return self._mahalle_fc
