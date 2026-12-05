"""Network disruption ("Ağ Kesintisi"): access loss when streets or areas of the walking network close.

Read-only and exploratory. The user draws closure lines (buffered, default 10 m)
and/or closure polygons, or switches on a read-only hazard preset; every A06
pedestrian edge that intersects a closure is removed (or slowed by a factor for a
partial closure). Nearest-park time of every demand node is then computed with ONE
multi-source Dijkstra from all access points of the chosen mode's existing supply,
on the intact and on the disrupted graph, and the two are compared. Nothing is
optimised, ranked or recommended.

* Graph, costs and facility access are those of :mod:`engine.ext_whatif` (A06,
  D04 rules: undirected, cheapest parallel edge; N0 = length at 4.5 km/h, N1 =
  ``cost_s_N1_degraded``; published 50 m perimeter access points with their
  connectors at base speed). Each facility is one virtual source with outgoing
  edges only (D04 augmented graph), so ``min_only`` Dijkstra also returns the
  nearest facility of every node (park catchments).
* The intact run reproduces the published baseline (``tf_od_node_facility``
  minimum over the supply); the check is reported with every result.
* Cutoff 1800 s (the published OD cutoff); a node beyond it is "unreachable",
  its Δt is unknown (null / "Veri yok"), never zero.
* Portfolio: the create candidates of a published portfolio are added as extra
  sources on the same disrupted graph (time with vs. without the portfolio).

All distance, buffer and area computation is in EPSG:5253.
"""

from __future__ import annotations

import io
import math
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .ext_whatif import (
    BASE_SPEED_MPS, MODES, OD_CUTOFF_S, P01_DIR, TF_DIR, Graph, WhatIfInvalid, WhatIfUnavailable, _f, _num, _s, _title_tr,
    _transformer, collapse_undirected, impact, parse_thresholds, to_4326, to_5253,
)

MAX_CLOSURES = 30
MAX_CLOSURE_AREA_M2 = 10_000_000.0
MAX_CLOSURE_PERIMETER_M = 200_000.0  # comb-like closure polygons would make the edge intersection slow
BUFFER_DEFAULT_M = 10.0
BUFFER_RANGE_M = (1.0, 50.0)
FACTOR_DEFAULT = 3.0
FACTOR_RANGE = (1.5, 20.0)
MAX_EDGE_FEATURES = 4000
MAX_NODE_FEATURES = 6000
TOP_PARKS = 10
TOP_MAHALLE = 15
DEBRIS_REL = Path("03_data_repository") / "01_raw" / "diri" / "multi_hazard" / "debris_flow_rockfall_zones.geojson"
PRESETS = {
    "a06_n2": {
        "label_tr": "Makale 01 A06 N2 kapanma senaryosu (geçilemez kenarlar)",
        "label_en": "Paper 01 A06 N2 closure scenario (impassable edges)",
        "source": f"{P01_DIR.as_posix()}/a06_pedestrian_cost_network.parquet · passable_N2_closure = false",
    },
    "debris_rockfall": {
        "label_tr": "Moloz akması / kaya düşmesi tehlike bölgeleri (İBB, DİRİ çoklu tehlike katmanı)",
        "label_en": "Debris flow / rockfall hazard zones (İBB, DİRİ multi-hazard layer)",
        "source": f"{DEBRIS_REL.as_posix()} · İBB Afet İşleri ve Risk Yönetimi",
    },
}


class DisruptData:
    """Edge table, access-point sources and cached intact runs; the graph core is shared with ext_whatif."""

    def __init__(self, thesis_root: Path, whatif: Callable[[], Any]):
        self.thesis_root = Path(thesis_root)
        self._whatif = whatif
        self._lock = threading.RLock()
        self._edges: dict[str, Any] | None = None
        self._ap: dict[str, Any] | None = None
        self._intact: dict[str, Any] = {}
        self._preset_masks: dict[str, np.ndarray] = {}
        self.timings: dict[str, float] = {}

    def wi(self) -> Any:
        return self._whatif()

    def _path(self, rel: Path, name: str | None = None) -> Path:
        path = self.thesis_root / rel / name if name else self.thesis_root / rel
        if not path.is_file():
            raise WhatIfUnavailable(f"Kaynak tablo yok: {(rel / name).as_posix() if name else rel.as_posix()}")
        return path

    def inputs(self, presets: list[str] | None = None) -> list[str]:
        out = list(self.wi().inputs()) + [f"{TF_DIR.as_posix()}/tf_access_points_existing.parquet",
                                          f"{TF_DIR.as_posix()}/tf_access_points_daily_extra.parquet",
                                          f"{TF_DIR.as_posix()}/tf_access_points_candidates.parquet"]
        for p in presets or []:
            out.append(PRESETS[p]["source"])
        return out

    def presets(self) -> list[dict[str, Any]]:
        avail = {"a06_n2": (self.thesis_root / P01_DIR / "a06_pedestrian_cost_network.parquet").is_file(),
                 "debris_rockfall": (self.thesis_root / DEBRIS_REL).is_file()}
        return [{"id": k, "label_tr": v["label_tr"], "label_en": v["label_en"], "source": v["source"], "available": avail[k]}
                for k, v in PRESETS.items()]

    def status(self) -> dict[str, Any]:
        wi = self.wi()
        return {"edges_ready": self._edges is not None, "sources_ready": self._ap is not None,
                "intact_ready": sorted(self._intact), "whatif": wi.status(), "timings_s": dict(self.timings)}

    def warm(self) -> None:
        def run() -> None:
            try:
                for mode in MODES:
                    self.intact(mode)
            except Exception as exc:  # pragma: no cover - surfaced on the next request
                self.timings["warm_error"] = str(exc)  # type: ignore[assignment]

        threading.Thread(target=run, name="ext-disrupt-warm", daemon=True).start()

    # ------------------------------------------------------------ edges
    def edges(self) -> dict[str, Any]:
        if self._edges is not None:
            return self._edges
        with self._lock:
            if self._edges is not None:
                return self._edges
            t0 = time.perf_counter()
            import geopandas as gpd
            import shapely

            e = gpd.read_parquet(self._path(P01_DIR, "a06_pedestrian_cost_network.parquet"),
                                 columns=["u", "v", "length_m", "cost_s_N1_degraded", "passable_N2_closure", "geometry"])
            if e.crs is None or e.crs.to_epsg() != 5253:
                e = e.to_crs(epsg=5253)
            node_ids = self.wi().nodes()["node_ids"]
            ui = np.searchsorted(node_ids, e["u"].to_numpy(np.int64))
            vi = np.searchsorted(node_ids, e["v"].to_numpy(np.int64))
            geoms = e.geometry.to_numpy()
            self._edges = {
                "ui": ui, "vi": vi, "n": len(node_ids), "geoms": geoms, "tree": shapely.STRtree(geoms),
                "length": e["length_m"].to_numpy(np.float64),
                "w": {"daily": e["length_m"].to_numpy(np.float64) / BASE_SPEED_MPS,
                      "emergency": e["cost_s_N1_degraded"].to_numpy(np.float64)},
                "n2_closed": ~e["passable_N2_closure"].fillna(True).astype(bool).to_numpy(),
            }
            self.timings["edges_load"] = round(time.perf_counter() - t0, 2)
            return self._edges

    # ------------------------------------------------------------ sources
    def access_points(self) -> dict[str, Any]:
        if self._ap is not None:
            return self._ap
        with self._lock:
            if self._ap is not None:
                return self._ap
            import pandas as pd

            parts = [pd.read_parquet(self._path(TF_DIR, f"{name}.parquet"), columns=["facility_id", "node_id", "connector_m"])
                     for name in ("tf_access_points_existing", "tf_access_points_daily_extra", "tf_access_points_candidates")]
            ap = pd.concat(parts, ignore_index=True)
            ap["facility_id"] = ap["facility_id"].astype(str)
            ap = ap.groupby(["facility_id", "node_id"], as_index=False)["connector_m"].min()  # D04 ``_min_dupes``
            node_ids = self.wi().nodes()["node_ids"]
            gix = np.searchsorted(node_ids, ap["node_id"].to_numpy(np.int64))
            ok = (gix < len(node_ids)) & (node_ids[np.minimum(gix, len(node_ids) - 1)] == ap["node_id"].to_numpy(np.int64))
            ap = ap[ok].reset_index(drop=True)
            codes, uniques = pd.factorize(ap["facility_id"])
            self._ap = {"code": codes.astype(np.int64), "fac": [str(u) for u in uniques], "index": {str(u): i for i, u in enumerate(uniques)},
                        "node": gix[ok].astype(np.int64), "conn_s": ap["connector_m"].to_numpy(np.float64) / BASE_SPEED_MPS}
            return self._ap

    def supply_ids(self, mode: str) -> list[str]:
        return sorted(self.wi().context()["parks"][mode]["ids"])

    # ------------------------------------------------------------ routing
    def route(self, graph: Graph, facility_ids: list[str], limit: float = OD_CUTOFF_S) -> tuple[np.ndarray, np.ndarray, list[str]]:
        """ONE min-only multi-source Dijkstra; returns (time per graph node, nearest facility position or -1, facility ids)."""
        import scipy.sparse as sp
        from scipy.sparse.csgraph import dijkstra

        ap = self.access_points()
        codes = [ap["index"][f] for f in facility_ids if f in ap["index"]]
        used = [ap["fac"][c] for c in codes]
        if not codes:
            return np.full(graph.n, np.inf), np.full(graph.n, -1), []
        local = np.full(len(ap["fac"]), -1, dtype=np.int64)
        local[codes] = np.arange(len(codes))
        sel = local[ap["code"]] >= 0
        fac_local = local[ap["code"][sel]]
        order = np.argsort(fac_local, kind="stable")
        fac_local, node, conn = fac_local[order], ap["node"][sel][order], ap["conn_s"][sel][order]
        conn = np.where(conn <= 0, 1e-9, conn)
        n, f = graph.n, len(codes)
        counts = np.bincount(fac_local, minlength=f)
        base_ptr = graph.indptr[: n + 1]
        indptr = np.concatenate([base_ptr, base_ptr[-1] + np.cumsum(counts)])
        indices = np.concatenate([graph.indices[: base_ptr[-1]], node.astype(np.int32)])
        data = np.concatenate([graph.data[: base_ptr[-1]], conn])
        g = sp.csr_matrix((data, indices, indptr), shape=(n + f, n + f))
        dist, _pred, src = dijkstra(g, directed=True, indices=np.arange(n, n + f), limit=float(limit), min_only=True,
                                    return_predecessors=True)
        nearest = np.where(np.isfinite(dist[:n]), src[:n] - n, -1)
        return np.asarray(dist[:n], dtype=np.float64), nearest.astype(np.int64), used

    def disrupted_graph(self, mode: str, remove: np.ndarray, slow: np.ndarray, factor: float) -> Graph:
        e = self.edges()
        w = e["w"][mode].copy()
        if slow.any():
            w[slow] = w[slow] * factor
        w[remove] = np.inf  # collapse_undirected drops non-finite edges
        lo, hi, ww = collapse_undirected(e["ui"], e["vi"], w)
        return Graph(e["n"], lo, hi, ww)

    def intact(self, mode: str) -> dict[str, Any]:
        """Intact-graph run of the mode's supply (cached) and its check against the published baseline."""
        if mode in self._intact:
            return self._intact[mode]
        with self._lock:
            if mode in self._intact:
                return self._intact[mode]
            wi = self.wi()
            net = wi.base()
            graph = wi.graphs()[mode]
            t0 = time.perf_counter()
            dist, nearest, used = self.route(graph, self.supply_ids(mode))
            gix = net["_whatif_gix"]
            t = np.where(gix >= 0, dist[np.maximum(gix, 0)], np.inf)
            fac = np.where(gix >= 0, nearest[np.maximum(gix, 0)], -1)
            pub = net["baseline"][mode].astype(np.float64)
            both = np.isfinite(pub) & np.isfinite(t)
            check = {"nodes_compared": int(both.sum()),
                     "max_abs_diff_s": float(np.abs(pub[both] - t[both]).max()) if both.any() else None,
                     "reach_mismatch_nodes": int((np.isfinite(pub) != np.isfinite(t)).sum()),
                     "sources": len(used), "supply": len(self.supply_ids(mode))}
            self._intact[mode] = {"t": t, "fac": fac, "fac_ids": used, "check": check, "ms": round((time.perf_counter() - t0) * 1000, 1)}
            return self._intact[mode]

    # ------------------------------------------------------------ closures
    def closure_edges(self, geoms: list[Any], kinds: list[str], buffer_m: float) -> np.ndarray:
        """Edge indices closed by the drawn closures.

        Area closures (debris zone, closed area) take every edge that intersects them.
        A line closure (closed street, buffered) takes only edges that run along it:
        at least half of the edge, or more than 2 × buffer + 10 m of it, lies inside the
        buffer. Cross streets that merely touch the closed street at a junction stay open.
        """
        import shapely

        e = self.edges()
        out: list[np.ndarray] = []
        for g, kind in zip(geoms, kinds):
            hit = e["tree"].query(g, predicate="intersects")
            if not len(hit):
                continue
            if kind == "line":
                inside = shapely.length(shapely.intersection(e["geoms"][hit], g))
                geo_len = np.maximum(shapely.length(e["geoms"][hit]), 1e-6)
                share = inside / geo_len
                hit = hit[(share >= 0.5) | (inside >= 2 * buffer_m + 10.0)]
            out.append(hit)
        return np.unique(np.concatenate(out)) if out else np.array([], dtype=np.int64)

    def preset_mask(self, preset: str) -> np.ndarray:
        if preset in self._preset_masks:
            return self._preset_masks[preset]
        with self._lock:
            e = self.edges()
            if preset == "a06_n2":
                mask = e["n2_closed"].copy()
            elif preset == "debris_rockfall":
                import geopandas as gpd
                import shapely

                zones = gpd.read_file(self._path(DEBRIS_REL)).to_crs(epsg=5253)
                geoms = shapely.make_valid(zones.geometry.to_numpy())
                hit = e["tree"].query(geoms, predicate="intersects")
                mask = np.zeros(len(e["length"]), dtype=bool)
                mask[np.unique(hit[1])] = True
                self._preset_geom = shapely.union_all(geoms)
            else:
                raise WhatIfInvalid(f"Bilinmeyen hazır katman: {preset}")
            self._preset_masks[preset] = mask
            return mask

    def preset_fc(self, preset: str) -> dict[str, Any] | None:
        """Display geometry of a polygon preset (simplified, EPSG:4326)."""
        if preset != "debris_rockfall":
            return None
        from shapely.geometry import mapping

        self.preset_mask(preset)
        g = to_4326(self._preset_geom.simplify(10.0))
        return {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": mapping(g), "properties": {"preset": preset}}]}

    # ------------------------------------------------------------ evaluate
    def evaluate(self, *, closures: Any = None, mode: str = "daily", effect: str = "remove", factor: Any = None,
                 buffer_m: Any = None, presets: Any = None, thresholds: Any = None, candidate_ids: Any = None,
                 run_id: str | None = None, solution_id: str | None = None, with_features: bool = True) -> dict[str, Any]:
        t0 = time.perf_counter()
        if mode not in MODES:
            raise WhatIfInvalid("mode daily ya da emergency olmalı.")
        if effect not in ("remove", "slow"):
            raise WhatIfInvalid("effect remove ya da slow olmalı.")
        fac_v = FACTOR_DEFAULT if factor is None else _f(factor)
        if effect == "slow" and (fac_v is None or not FACTOR_RANGE[0] <= fac_v <= FACTOR_RANGE[1]):
            raise WhatIfInvalid(f"Yavaşlatma katsayısı {FACTOR_RANGE[0]}–{FACTOR_RANGE[1]} arasında olmalı.")
        buf = BUFFER_DEFAULT_M if buffer_m is None else _f(buffer_m)
        if buf is None or not BUFFER_RANGE_M[0] <= buf <= BUFFER_RANGE_M[1]:
            raise WhatIfInvalid(f"Çizgi tamponu {BUFFER_RANGE_M[0]:.0f}–{BUFFER_RANGE_M[1]:.0f} m arasında olmalı.")
        thr = parse_thresholds(thresholds)
        if presets is None:
            presets = []
        if not isinstance(presets, (list, tuple)) or not all(isinstance(p, str) for p in presets):
            raise WhatIfInvalid("presets bir metin listesi olmalı.")
        presets = list(dict.fromkeys(presets))
        for p in presets:
            if p not in PRESETS:
                raise WhatIfInvalid(f"Bilinmeyen hazır katman: {p}")
        geoms, kinds = parse_closures(closures, buf, return_kinds=True)
        if not geoms and not presets:
            raise WhatIfInvalid("En az bir kapatma çizgisi/çokgeni çizin ya da bir hazır afet katmanı seçin.")
        perim = float(sum(g.length for g in geoms))
        if perim > MAX_CLOSURE_PERIMETER_M:  # checked before any union/intersection work
            raise WhatIfInvalid(f"Kapatmaların toplam çevresi çok uzun: {perim / 1000:.1f} km (üst sınır {MAX_CLOSURE_PERIMETER_M / 1000:.0f} km).")
        wi = self.wi()
        if geoms:
            import shapely

            union = shapely.union_all(geoms)
            area = float(union.area)
            if area > MAX_CLOSURE_AREA_M2:
                raise WhatIfInvalid(f"Çizilen kapatmaların toplam alanı çok büyük: {area / 1e6:.2f} km² (üst sınır {MAX_CLOSURE_AREA_M2 / 1e6:.0f} km²).")
            if not union.intersects(wi.study()["area"]):
                raise WhatIfInvalid("Kapatmalar çalışma alanının (FUR mahalleleri) dışında.")
        cand_ids = [str(c) for c in candidate_ids] if isinstance(candidate_ids, list) else None
        if candidate_ids is not None and cand_ids is None:
            raise WhatIfInvalid("candidate_ids bir liste olmalı.")
        net = wi.base()
        e = self.edges()
        intact = self.intact(mode)
        timings = {"load_ms": round((time.perf_counter() - t0) * 1000, 1)}

        t1 = time.perf_counter()
        drawn = np.zeros(len(e["length"]), dtype=bool)
        if geoms:
            drawn[self.closure_edges(geoms, kinds, buf)] = True
        pmask = np.zeros(len(e["length"]), dtype=bool)
        preset_counts = {}
        for p in presets:
            m = self.preset_mask(p)
            preset_counts[p] = int(m.sum())
            pmask |= m
        affected = drawn | pmask
        if not affected.any():
            raise WhatIfInvalid("Kapatma hiçbir yaya ağı kenarına değmiyor; sokak üzerinde çizin.")
        remove = affected if effect == "remove" else np.zeros_like(affected)
        slow = affected if effect == "slow" else np.zeros_like(affected)
        graph = self.disrupted_graph(mode, remove, slow, float(fac_v or 1.0))
        timings["graph_ms"] = round((time.perf_counter() - t1) * 1000, 1)
        t2 = time.perf_counter()
        dist, nearest, _ = self.route(graph, intact["fac_ids"])
        timings["dijkstra_ms"] = round((time.perf_counter() - t2) * 1000, 1)
        gix = net["_whatif_gix"]
        after = np.where(gix >= 0, dist[np.maximum(gix, 0)], np.inf)
        fac_after = np.where(gix >= 0, nearest[np.maximum(gix, 0)], -1)
        base = intact["t"]
        d, w = net["d"], net["w"]

        t3 = time.perf_counter()
        res = impact(base, after, d, w, thr)
        unreach = np.isfinite(base) & ~np.isfinite(after)
        changed = after > base + 1e-6
        mahalle = wi._mahalle(base, after, changed, net, thr, "close")
        parks = self._parks(mode, base, after, intact["fac"], fac_after, intact["fac_ids"], d, max(thr))
        portfolio = None
        if cand_ids:
            t4 = time.perf_counter()
            portfolio = self._portfolio(mode, graph, intact, cand_ids, base, after, d, w, thr, gix, run_id, solution_id)
            timings["portfolio_ms"] = round((time.perf_counter() - t4) * 1000, 1)
        out = {
            "mode": mode, "network": MODES[mode][1], "effect": effect, "factor": fac_v if effect == "slow" else None,
            "buffer_m": buf, "thresholds_s": thr, "presets": presets, "preset_edges": preset_counts,
            "closures_drawn": len(geoms),
            "edges": {"affected": int(affected.sum()), "affected_km": round(float(e["length"][affected].sum()) / 1000, 3),
                      "drawn": int(drawn.sum()), "preset": int(pmask.sum())},
            **res,
            "unreachable_pop": float(d[unreach].sum()), "unreachable_wpop": float((d * w)[unreach].sum()),
            "unreachable_nodes": int(unreach.sum()),
            "baseline_unreachable_pop": float(d[~np.isfinite(base)].sum()),
            "mahalle_affected": len(mahalle), "mahalle_top": mahalle[:TOP_MAHALLE], "parks_top": parks,
            "portfolio": portfolio, "intact_check": intact["check"], "pop_total": float(d.sum()),
            "closures": closures_fc(geoms),
        }
        if with_features:
            out["edges_fc"], out["edges_truncated"] = self._edges_fc(affected)
            out["nodes"], out["nodes_truncated"] = self._nodes_fc(base, after, changed, net)
            out["preset_fc"] = [fc for fc in (self.preset_fc(p) for p in presets) if fc]
        timings["aggregate_ms"] = round((time.perf_counter() - t3) * 1000, 1)
        timings["total_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        out["timings"] = timings
        out["elapsed_ms"] = timings["total_ms"]
        out["bbox"] = self._bbox(geoms, affected, changed, net)
        return out

    def _parks(self, mode: str, base: np.ndarray, after: np.ndarray, fac_b: np.ndarray, fac_a: np.ndarray, fac_ids: list[str],
               d: np.ndarray, thr: int) -> list[dict[str, Any]]:
        nf = len(fac_ids)
        if not nf:
            return []
        inb = (base <= thr) & (fac_b >= 0)
        ina = (after <= thr) & (fac_a >= 0)
        pop_b = np.bincount(fac_b[inb], weights=d[inb], minlength=nf)
        pop_a = np.bincount(fac_a[ina], weights=d[ina], minlength=nf)
        drop = pop_b - pop_a
        order = [i for i in np.argsort(-drop, kind="stable") if drop[i] > 0.5][:TOP_PARKS]
        frame = self.wi().context()["parks"][mode]["frame"]
        rows = []
        for i in order:
            fid = fac_ids[i]
            hit = frame[frame["routed_id"].astype(str) == fid]
            name = lon = lat = None
            if len(hit):
                r = hit.iloc[0]
                name = _s(r.get("name_src"))
                c = to_4326(r.geometry.representative_point())
                lon, lat = round(c.x, 6), round(c.y, 6)
            rows.append({"facility_id": fid, "name": name, "lon": lon, "lat": lat, "threshold_s": int(thr),
                         "catchment_before": float(pop_b[i]), "catchment_after": float(pop_a[i]), "drop": float(drop[i]),
                         "drop_share": float(drop[i] / pop_b[i]) if pop_b[i] > 0 else None})
        return rows

    def _portfolio(self, mode: str, graph: Graph, intact: dict[str, Any], cand_ids: list[str], base: np.ndarray, after: np.ndarray,
                   d: np.ndarray, w: np.ndarray, thr: list[int], gix: np.ndarray, run_id: str | None, solution_id: str | None) -> dict[str, Any]:
        cand = self.wi().context()["cand"]
        types = dict(zip(cand["candidate_id"].astype(str), cand["candidate_type"].astype(str)))
        ap = self.access_points()
        create = [c for c in dict.fromkeys(cand_ids) if types.get(c) == "create"]
        routed = [c for c in create if c in ap["index"]]
        other = [c for c in dict.fromkeys(cand_ids) if types.get(c) != "create"]
        dist, _, _ = self.route(graph, intact["fac_ids"] + routed)
        with_p = np.where(gix >= 0, dist[np.maximum(gix, 0)], np.inf)
        rows = []
        for t in thr:
            rows.append({"threshold_s": int(t), "within_intact": float(d[base <= t].sum()), "within_disrupted": float(d[after <= t].sum()),
                         "within_disrupted_portfolio": float(d[with_p <= t].sum()),
                         "lost_without": float(d[(base <= t) & (after > t)].sum()),
                         "lost_with": float(d[(base <= t) & (with_p > t)].sum()),
                         "recovered": float(d[(after > t) & (with_p <= t)].sum()),
                         "wrecovered": float((d * w)[(after > t) & (with_p <= t)].sum())})
        hit = after > base + 1e-6
        both = hit & np.isfinite(after) & np.isfinite(with_p) & np.isfinite(base)
        pop = float(d[both].sum())
        with np.errstate(invalid="ignore"):
            dt_wo = np.where(both, np.nan_to_num(after - base, posinf=0.0, nan=0.0), 0.0)
            dt_w = np.where(both, np.nan_to_num(with_p - base, posinf=0.0, nan=0.0), 0.0)
        return {"run_id": run_id, "solution_id": solution_id, "candidates": len(cand_ids), "create_used": len(routed),
                "create_unrouted": len(create) - len(routed), "not_create": len(other), "totals": rows,
                "unreachable_with": float(d[np.isfinite(base) & ~np.isfinite(with_p)].sum()),
                "mean_dt_affected_without_s": float((dt_wo * d).sum() / pop) if pop > 0 else None,
                "mean_dt_affected_with_s": float((dt_w * d).sum() / pop) if pop > 0 else None}

    def _edges_fc(self, mask: np.ndarray) -> tuple[dict[str, Any], bool]:
        import shapely

        e = self.edges()
        idx = np.nonzero(mask)[0]
        trunc = len(idx) > MAX_EDGE_FEATURES
        if trunc:
            idx = idx[np.argsort(-e["length"][idx], kind="stable")[:MAX_EDGE_FEATURES]]
        tr = _transformer(5253, 4326)
        geoms = shapely.transform(e["geoms"][idx], lambda xy: np.column_stack(tr.transform(xy[:, 0], xy[:, 1])))
        feats = []
        for g, i in zip(geoms, idx):
            coords = [[round(x, 6), round(y, 6)] for x, y in shapely.get_coordinates(g)]
            feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords},
                          "properties": {"len_m": round(float(e["length"][i]), 1)}})
        return {"type": "FeatureCollection", "features": feats}, bool(trunc)

    def _nodes_fc(self, base: np.ndarray, after: np.ndarray, changed: np.ndarray, net: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        idx = np.nonzero(changed)[0]
        with np.errstate(invalid="ignore"):
            key = np.where(np.isfinite(after[idx]), after[idx] - base[idx], 1e9)
        trunc = len(idx) > MAX_NODE_FEATURES
        if trunc:
            idx = idx[np.argsort(-key, kind="stable")[:MAX_NODE_FEATURES]]
        feats = []
        if len(idx):
            xs, ys = _transformer(5253, 4326).transform(net["xy"][idx, 0], net["xy"][idx, 1])
            for k, i in enumerate(idx):
                b, a = base[i], after[i]
                feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(float(xs[k]), 6), round(float(ys[k]), 6)]},
                              "properties": {"d": round(float(net["d"][i]), 2), "base_s": round(float(b), 1) if math.isfinite(b) else None,
                                             "after_s": round(float(a), 1) if math.isfinite(a) else None,
                                             "dt_s": round(float(a - b), 1) if (math.isfinite(a) and math.isfinite(b)) else None,
                                             "unreach": bool(math.isfinite(b) and not math.isfinite(a))}})
        return {"type": "FeatureCollection", "features": feats}, bool(trunc)

    def _bbox(self, geoms: list[Any], affected: np.ndarray, changed: np.ndarray, net: dict[str, Any]) -> list[float] | None:
        e = self.edges()
        xs, ys = [], []
        if geoms:
            import shapely

            b = shapely.union_all(geoms).bounds
            xs += [b[0], b[2]]
            ys += [b[1], b[3]]
        nodes = self.wi().nodes()["xy"]
        if affected.any() and not geoms:
            ends = np.concatenate([e["ui"][affected], e["vi"][affected]])
            xs += [float(nodes[ends, 0].min()), float(nodes[ends, 0].max())]
            ys += [float(nodes[ends, 1].min()), float(nodes[ends, 1].max())]
        if changed.any():
            xy = net["xy"][changed]
            xs += [float(xy[:, 0].min()), float(xy[:, 0].max())]
            ys += [float(xy[:, 1].min()), float(xy[:, 1].max())]
        if not xs:
            return None
        lo = _transformer(5253, 4326).transform(min(xs), min(ys))
        hi = _transformer(5253, 4326).transform(max(xs), max(ys))
        return [round(lo[0], 6), round(lo[1], 6), round(hi[0], 6), round(hi[1], 6)]


# ---------------------------------------------------------------- closures

def parse_closures(closures: Any, buffer_m: float, return_kinds: bool = False) -> Any:
    """GeoJSON features/geometries (EPSG:4326) → closure polygons in EPSG:5253; lines are buffered by ``buffer_m``."""
    import shapely
    from shapely.geometry import shape

    kinds: list[str] = []
    if closures is None:
        return ([], []) if return_kinds else []
    if isinstance(closures, dict) and closures.get("type") == "FeatureCollection":
        closures = closures.get("features")
    if not isinstance(closures, list):
        raise WhatIfInvalid("closures bir GeoJSON listesi ya da FeatureCollection olmalı.")
    if len(closures) > MAX_CLOSURES:
        raise WhatIfInvalid(f"En çok {MAX_CLOSURES} kapatma çizilebilir.")
    out = []
    for item in closures:
        geom = item.get("geometry") if isinstance(item, dict) and item.get("type") == "Feature" else item
        if not isinstance(geom, dict) or geom.get("type") not in ("LineString", "MultiLineString", "Polygon", "MultiPolygon"):
            raise WhatIfInvalid("Kapatmalar LineString ya da Polygon olmalı (EPSG:4326).")
        coords = geom.get("coordinates")
        flat = np.asarray(_flatten(coords), dtype=float) if coords is not None else np.empty((0, 2))
        if flat.size == 0 or flat.ndim != 2 or flat.shape[1] < 2 or not np.isfinite(flat).all():
            raise WhatIfInvalid("Kapatma koordinatları geçersiz.")
        if (np.abs(flat[:, 0]) > 180).any() or (np.abs(flat[:, 1]) > 90).any():
            raise WhatIfInvalid("Koordinatlar EPSG:4326 boylam/enlem aralığında değil.")
        if len(flat) > 2000:
            raise WhatIfInvalid("Bir kapatma en çok 2000 köşe içerebilir.")
        try:
            g = shape(geom)
        except Exception as exc:  # noqa: BLE001
            raise WhatIfInvalid(f"Kapatma okunamadı: {exc}") from exc
        if g.is_empty:
            raise WhatIfInvalid("Kapatma boş.")
        if g.geom_type in ("Polygon", "MultiPolygon"):
            if not g.is_valid:
                raise WhatIfInvalid(f"Kapatma çokgeni kendini kesiyor ya da geçersiz ({shapely.is_valid_reason(g)}).")
            out.append(to_5253(g))
            kinds.append("area")
        else:
            line = to_5253(g)
            if line.length <= 0:
                raise WhatIfInvalid("Kapatma çizgisinin uzunluğu sıfır.")
            out.append(line.buffer(buffer_m))
            kinds.append("line")
    if return_kinds:
        return out, kinds  # type: ignore[return-value]
    return out


def _flatten(coords: Any) -> list[list[float]]:
    if isinstance(coords, (list, tuple)) and coords and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in coords[:2]):
        return [list(coords[:2])] if len(coords) >= 2 else [[float("nan"), float("nan")]]
    if isinstance(coords, (list, tuple)):
        out: list[list[float]] = []
        for c in coords:
            out += _flatten(c)
        return out
    return [[float("nan"), float("nan")]]


def closures_fc(geoms: list[Any]) -> dict[str, Any]:
    from shapely.geometry import mapping

    return {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": mapping(to_4326(g.simplify(0.5))), "properties": {"i": i}}
                                                      for i, g in enumerate(geoms)]}


# ---------------------------------------------------------------- PDF

PDF = {
    "tr": {
        "title": "Ağ Kesintisi: Erişim Etkisi", "badge": "Keşifsel · tez sonucu değil",
        "mode.daily": "Gündelik park erişimi (N0, 4,5 km/sa)", "mode.emergency": "Afet toplanma (N1, eğim + enkaz yavaşlaması)",
        "effect.remove": "kenarlar kaldırıldı", "effect.slow": "kenarlar ×{f} yavaşlatıldı", "mode": "Kip", "date": "Tarih",
        "edges": "Etkilenen kenar: {n} ({km} km)", "closures": "Çizilen kapatma: {n} (çizgi tamponu {b} m)", "presets": "Hazır katman: {p}",
        "unreach": "30 dk içinde hiçbir parka ulaşamaz hâle gelen: {p} kişi", "worse": "Süresi uzayan: {p} kişi · ortalama artış {g} sn",
        "check": "Bozulmamış ağ denetimi: yayımlanmış tabanla en büyük fark {v} sn ({n} düğüm)",
        "h.kpi": "Eşik bazında erişim kaybı", "h.mahalle": "En çok etkilenen mahalleler", "h.parks": "Etki alanı en çok daralan parklar",
        "h.port": "Portföyün yumuşatma etkisi", "h.assume": "Varsayımlar ve köken",
        "col.thr": "Eşik", "col.lost": "Erişimi kaybeden", "col.wlost": "Ağırlıklı (d·w)", "col.unk": "Erişilemez olan", "col.dt": "Ort. uzama (sn)",
        "col.before": "Eşik içinde (önce)", "col.after": "Eşik içinde (sonra)", "col.mah": "İlçe · mahalle", "col.aff": "Etkilenen kişi",
        "col.share": "Mahalle payı", "col.mdt": "Ort. uzama (sn)", "col.park": "Park", "col.cb": "Etki alanı önce", "col.ca": "Sonra", "col.drop": "Azalma",
        "col.lw": "Kayıp (portföysüz)", "col.lp": "Kayıp (portföylü)", "col.rec": "Geri kazanılan",
        "min": "{m} dk", "none": "Etkilenen yok.", "port": "Koşu {run} · çözüm {sol} · {n} oluştur adayı ağa eklendi",
        "map.title": "EPSG:5253 · TUREF/TM27", "map.north": "K", "map.edges": "Etkilenen kenar", "map.nodes": "Süresi uzayan talep düğümü (Δt, sn)",
        "map.unreach": "Erişilemez hâle gelen", "map.closure": "Çizilen kapatma",
        "a1": "Ağ: A06 yaya ağı, yönsüz, paralel kenarlarda en ucuz kenar (D04 kuralı); N0 = uzunluk / 4,5 km/sa, N1 = cost_s_N1_degraded.",
        "a2": "Alan kapatmasına değen her A06 kenarı, çizgi kapatmasında ise tamponun içinde boylu boyunca kalan kenarlar kaldırılır (ya da katsayıyla yavaşlatılır); kavşakta dokunan yan sokaklar ve paralel kenarlar açık kalır. Kapalı alanın içindeki düğümler dışarıdan kopabilir.",
        "a3": "Mevcut arzın tüm yayımlanmış erişim noktalarından tek çok kaynaklı Dijkstra (1800 s kesim), bozulmamış ve bozulmuş ağda; tesis başına bir sanal kaynak.",
        "a4": "Nüfus = ağ düğümüne aktarılmış bina nüfusu (d_n); ağırlıklı d_n × w_n. Kesim ötesi süreler bilinmez (Veri yok), sıfırla doldurulmaz. Kapasite ve atama yeniden hesaplanmaz.",
        "prov": "Kaynaklar: {inputs}", "gen": "Üretildi: {ts} · PARETİZ · salt okunur", "nd": "Veri yok",
    },
    "en": {
        "title": "Network Disruption: Access Impact", "badge": "Exploratory · not a thesis result",
        "mode.daily": "Everyday park access (N0, 4.5 km/h)", "mode.emergency": "Emergency assembly (N1, slope + debris slowdown)",
        "effect.remove": "edges removed", "effect.slow": "edges slowed ×{f}", "mode": "Mode", "date": "Date",
        "edges": "Affected edges: {n} ({km} km)", "closures": "Drawn closures: {n} (line buffer {b} m)", "presets": "Preset layer: {p}",
        "unreach": "Persons left with no park within 30 min: {p}", "worse": "Longer time: {p} persons · mean increase {g} s",
        "check": "Intact-network check: largest difference to the published baseline {v} s ({n} nodes)",
        "h.kpi": "Access loss by threshold", "h.mahalle": "Most affected neighbourhoods", "h.parks": "Parks whose catchment shrinks most",
        "h.port": "Softening by the portfolio", "h.assume": "Assumptions and provenance",
        "col.thr": "Threshold", "col.lost": "Persons losing access", "col.wlost": "Weighted (d·w)", "col.unk": "Now unreachable", "col.dt": "Mean lengthening (s)",
        "col.before": "Within (before)", "col.after": "Within (after)", "col.mah": "District · neighbourhood", "col.aff": "Affected persons",
        "col.share": "Share of mahalle", "col.mdt": "Mean lengthening (s)", "col.park": "Park", "col.cb": "Catchment before", "col.ca": "After", "col.drop": "Drop",
        "col.lw": "Lost (no portfolio)", "col.lp": "Lost (with portfolio)", "col.rec": "Recovered",
        "min": "{m} min", "none": "None affected.", "port": "Run {run} · solution {sol} · {n} create candidates added to the network",
        "map.title": "EPSG:5253 · TUREF/TM27", "map.north": "N", "map.edges": "Affected edge", "map.nodes": "Demand node with a longer time (Δt, s)",
        "map.unreach": "Now unreachable", "map.closure": "Drawn closure",
        "a1": "Network: A06 pedestrian network, undirected, cheapest of parallel edges (D04 rule); N0 = length / 4.5 km/h, N1 = cost_s_N1_degraded.",
        "a2": "Area closures take every A06 edge they touch; line closures take only edges running along the buffered street; both are removed or slowed by the factor. Cross streets touching at a junction and parallel edges stay open. Nodes inside a closed area can be cut off.",
        "a3": "One multi-source Dijkstra from all published access points of the existing supply (1800 s cutoff), on the intact and the disrupted network; one virtual source per facility.",
        "a4": "Population = building population snapped to network nodes (d_n); weighted d_n × w_n. Times beyond the cutoff are unknown (No data), never zero. Capacity and allocation are not recomputed.",
        "prov": "Sources: {inputs}", "gen": "Generated: {ts} · PARETİZ · read-only", "nd": "No data",
    },
}


def _map_png(result: dict[str, Any], mahalle: Any, lang: str) -> io.BytesIO:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.lines import Line2D
    from shapely.geometry import box, shape

    L = PDF[lang]
    tr = _transformer(4326, 5253)
    fig, ax = plt.subplots(figsize=(7.2, 4.8), dpi=160)
    ax.set_facecolor("#f7f3ec")
    bb = result.get("bbox")
    if bb:
        x0, y0 = tr.transform(bb[0], bb[1])
        x1, y1 = tr.transform(bb[2], bb[3])
    else:
        x0, y0, x1, y1 = 0, 0, 1000, 1000
    pad = max(x1 - x0, y1 - y0) * 0.06 + 150
    x0, x1, y0, y1 = x0 - pad, x1 + pad, y0 - pad, y1 + pad
    ratio = 1.5
    w_, h_ = x1 - x0, y1 - y0
    if w_ / h_ < ratio:
        ex = (h_ * ratio - w_) / 2
        x0, x1 = x0 - ex, x1 + ex
    else:
        ex = (w_ / ratio - h_) / 2
        y0, y1 = y0 - ex, y1 + ex
    if mahalle is not None:
        sub = mahalle[mahalle.intersects(box(x0, y0, x1, y1))]
        if len(sub):
            sub.plot(ax=ax, facecolor="none", edgecolor="#cbbfae", linewidth=0.35, zorder=1)
    for f in (result.get("closures") or {}).get("features") or []:
        g = to_5253(shape(f["geometry"]))
        for part in (g.geoms if hasattr(g, "geoms") else [g]):
            if part.geom_type == "Polygon":
                xx, yy = part.exterior.xy
                ax.fill(xx, yy, facecolor="#c96e52", alpha=0.25, edgecolor="#8c2d04", linewidth=0.6, zorder=2)
    for f in (result.get("edges_fc") or {}).get("features") or []:
        c = np.asarray(f["geometry"]["coordinates"])
        xx, yy = tr.transform(c[:, 0], c[:, 1])
        ax.plot(xx, yy, color="#b2182b", linewidth=1.0, zorder=3)
    feats = (result.get("nodes") or {}).get("features") or []
    if feats:
        lon = np.array([f["geometry"]["coordinates"][0] for f in feats])
        lat = np.array([f["geometry"]["coordinates"][1] for f in feats])
        xs, ys = tr.transform(lon, lat)
        dt = np.array([f["properties"]["dt_s"] if f["properties"]["dt_s"] is not None else np.nan for f in feats], dtype=float)
        size = np.clip(np.array([f["properties"]["d"] for f in feats], dtype=float), 1, 400) ** 0.5 * 1.2 + 2
        un = ~np.isfinite(dt)
        if un.any():
            ax.scatter(xs[un], ys[un], s=size[un], marker="x", color="#2d2925", linewidth=0.7, zorder=5)
        if (~un).any():
            cmap = LinearSegmentedColormap.from_list("dr", plt.get_cmap("OrRd")(np.linspace(0.3, 1.0, 64)))
            sc = ax.scatter(xs[~un], ys[~un], c=dt[~un], s=size[~un], cmap=cmap, vmin=0, vmax=max(30.0, float(np.nanpercentile(dt[~un], 95))),
                            edgecolor="#2d2925", linewidth=0.2, zorder=4)
            cb = fig.colorbar(sc, ax=ax, fraction=0.03, pad=0.01)
            cb.ax.tick_params(labelsize=6)
            cb.set_label(L["map.nodes"], fontsize=6.5)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_color("#e3d7c6")
    span = x1 - x0
    nice = next((v for v in (50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000) if v >= span / 6), 20000)
    sx, sy = x0 + span * 0.04, y0 + (y1 - y0) * 0.05
    ax.plot([sx, sx + nice], [sy, sy], color="#2d2925", linewidth=2.2, solid_capstyle="butt", zorder=7)
    ax.text(sx + nice / 2, sy + (y1 - y0) * 0.015, _num(nice, 0, lang) + " m", ha="center", va="bottom", fontsize=7, color="#2d2925", zorder=7)
    ax.annotate(L["map.north"], xy=(0.96, 0.95), xytext=(0.96, 0.81), xycoords="axes fraction", ha="center", fontsize=8, fontweight="bold",
                arrowprops={"arrowstyle": "-|>", "color": "#2d2925", "lw": 1.2})
    handles = [Line2D([], [], color="#b2182b", label=L["map.edges"]),
               Line2D([], [], marker="x", linestyle="", color="#2d2925", label=L["map.unreach"])]
    if (result.get("closures") or {}).get("features"):
        from matplotlib.patches import Patch

        handles.insert(0, Patch(facecolor="#c96e52", alpha=0.4, edgecolor="#8c2d04", label=L["map.closure"]))
    ax.legend(handles=handles, loc="lower right", fontsize=6.5, frameon=True, facecolor="white", edgecolor="#e3d7c6")
    ax.set_title(L["map.title"], fontsize=7, color="#6f665c", loc="left")
    buf = io.BytesIO()
    fig.tight_layout(pad=0.3)
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def build_report(result: dict[str, Any], inputs: list[str], lang: str = "tr", mahalle: Any = None) -> bytes:
    """One-page A4 PDF (ReportLab, DejaVu font as in :mod:`engine.scorecard`)."""
    from xml.sax.saxutils import escape as xe

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, KeepInFrame, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from .scorecard import INK, MUTED, TEAL, TERRA, _fonts, _table_style

    lang = "en" if str(lang).lower().startswith("en") else "tr"
    L = PDF[lang]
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
    hd = lambda cells: [Paragraph(xe(c), st["head"]) for c in cells]  # noqa: E731
    n = lambda v, dg=0: _num(v, dg, lang)  # noqa: E731
    now = datetime.now(timezone.utc).astimezone()
    effect = L["effect." + result["effect"]].format(f=n(result.get("factor"), 1))
    story: list[Any] = [Paragraph(xe(L["title"]), st["title"]),
                        Paragraph(xe(f"{L['mode']}: {L['mode.' + result['mode']]} · {effect} · {L['date']}: "
                                     f"{now.strftime('%d.%m.%Y %H:%M' if lang == 'tr' else '%Y-%m-%d %H:%M')}"), st["sub"])]
    badge = Table([[Paragraph(xe(L["badge"]), st["badge"])]], colWidths=[182 * mm])
    badge.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TERRA), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story += [Spacer(1, 3), badge, Spacer(1, 3), Image(_map_png(result, mahalle, lang), width=182 * mm, height=112 * mm)]
    facts = [L["edges"].format(n=n(result["edges"]["affected"]), km=n(result["edges"]["affected_km"], 2)),
             L["closures"].format(n=result["closures_drawn"], b=n(result["buffer_m"]))]
    if result.get("presets"):
        labels = [PRESETS[p]["label_tr" if lang == "tr" else "label_en"] for p in result["presets"]]
        facts.append(L["presets"].format(p="; ".join(labels)))
    facts.append(L["unreach"].format(p=n(result["unreachable_pop"])))
    facts.append(L["worse"].format(p=n(result["worsened_pop"]), g=n(result.get("mean_loss_s"))))
    chk = result.get("intact_check") or {}
    facts.append(L["check"].format(v=n(chk.get("max_abs_diff_s"), 4), n=n(chk.get("nodes_compared"))))
    story.append(Paragraph(xe(" · ".join(facts)), st["p"]))
    story.append(Paragraph(xe(L["h.kpi"]), st["h"]))
    rows = [hd([L["col.thr"], L["col.lost"], L["col.wlost"], L["col.unk"], L["col.dt"], L["col.before"], L["col.after"]])]
    for t in result["totals"]:
        rows.append([L["min"].format(m=n(t["minutes"])), n(t["pop_lost"]), n(t["wpop_lost"], 1), n(t["pop_lost_after_unknown"]),
                     n(t["mean_loss_lost_s"]), n(t["pop_before"]), n(t["pop_after"])])
    kt = Table(rows, colWidths=[20 * mm, 28 * mm, 24 * mm, 24 * mm, 26 * mm, 30 * mm, 30 * mm])
    kt.setStyle(_table_style(body, bold, size=7, pad=1.4))
    story.append(kt)
    top = (result.get("mahalle_top") or [])[:7]
    parks = (result.get("parks_top") or [])[:6]
    left: list[Any] = [Paragraph(xe(L["h.mahalle"]), st["h"])]
    if top:
        mrows = [hd([L["col.mah"], L["col.aff"], L["col.mdt"]])]
        for m in top:
            place = " · ".join(x for x in (_title_tr(m.get("ilce")), _title_tr(m.get("mahalle"))) if x) or m["unit_id"]
            mrows.append([Paragraph(xe(place), st["small"]), n(m["affected_pop"]), n(m.get("mean_change_s"))])
        mt = Table(mrows, colWidths=[46 * mm, 22 * mm, 22 * mm])
        mt.setStyle(_table_style(body, bold, size=6.6, pad=1.1))
        left.append(mt)
    else:
        left.append(Paragraph(xe(L["none"]), st["p"]))
    right: list[Any] = [Paragraph(xe(L["h.parks"]), st["h"])]
    if parks:
        prow = [hd([L["col.park"], L["col.cb"], L["col.ca"], L["col.drop"]])]
        for p in parks:
            label = p["facility_id"] + (" · " + _title_tr(p["name"]) if p.get("name") else "")
            prow.append([Paragraph(xe(label), st["small"]), n(p["catchment_before"]), n(p["catchment_after"]), n(p["drop"])])
        pt = Table(prow, colWidths=[40 * mm, 17 * mm, 17 * mm, 16 * mm])
        pt.setStyle(_table_style(body, bold, size=6.6, pad=1.1))
        right.append(pt)
    else:
        right.append(Paragraph(xe(L["none"]), st["p"]))
    two = Table([[left, right]], colWidths=[91 * mm, 91 * mm])
    two.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
    story.append(two)
    port = result.get("portfolio")
    if port:
        story.append(Paragraph(xe(L["h.port"]), st["h"]))
        story.append(Paragraph(xe(L["port"].format(run=port.get("run_id") or "—", sol=port.get("solution_id") or "—", n=port["create_used"])), st["p"]))
        prows = [hd([L["col.thr"], L["col.lw"], L["col.lp"], L["col.rec"]])]
        for t in port["totals"]:
            prows.append([L["min"].format(m=n(t["threshold_s"] / 60)), n(t["lost_without"]), n(t["lost_with"]), n(t["recovered"])])
        ptab = Table(prows, colWidths=[30 * mm, 40 * mm, 40 * mm, 40 * mm])
        ptab.setStyle(_table_style(body, bold, size=6.8, pad=1.2))
        story.append(ptab)
    story.append(Paragraph(xe(L["h.assume"]), st["h"]))
    for key in ("a1", "a2", "a3", "a4"):
        story.append(Paragraph("• " + xe(L[key]), st["small"]))
    story.append(Paragraph(xe(L["prov"].format(inputs=", ".join(Path(i.split(" · ")[0]).name for i in inputs))), st["small"]))
    story.append(Paragraph(xe(L["gen"].format(ts=datetime.now(timezone.utc).isoformat(timespec="seconds")) + " · " + L["badge"]), st["small"]))
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=L["title"], author="PARETİZ", lang="en-GB" if lang == "en" else "tr-TR")
    doc.build([KeepInFrame(doc.width - 6, doc.height - 6, story, mode="shrink")])
    return buffer.getvalue()
