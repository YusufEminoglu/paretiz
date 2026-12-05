"""Allocation flows ("Tahsis Akışları") from published capacity-constrained allocations.

Read-only and exploratory. For a published final-run solution with a SHA-256
verified allocation parquet (``demand_id, facility_id, flow, cost``; cost in
seconds of network walking time incl. the node connector) this module turns the
model's assignment into readable desire lines:

* aggregation demand node → mahalle (primary ``unit_id`` of ``tf_demand_nodes``)
  and then per (mahalle, facility): Σ flow and the flow-weighted mean cost;
* comparison with the status quo of the same run (``S0000``): added, removed,
  increased and decreased lines with an explicit tolerance in persons;
* per mahalle: where its residents are assigned and the share left unserved;
  per facility: which mahalle it serves (catchment = served mahalle shaded by share);
* summary of assigned walking time (flow-weighted mean, median, p90; share of the
  assigned flow beyond 10 and 15 minutes), before and after;
* unserved demand per mahalle, split into "an open park is within the run's
  access threshold but the model had no capacity left" and "no open park within
  the threshold". Reachability = published OD cost + the node connector
  (``connector_s_mean``) ≤ threshold, which reproduces the allocation cost.

Desire lines are straight segments from the population-weighted centre of the
mahalle's demand nodes (computed in EPSG:5253) to the facility's representative
point; network paths are not reconstructed. Nothing is optimised, re-allocated
or ranked. Missing values stay ``None`` ("Veri yok"); nothing is zero-filled.
"""

from __future__ import annotations

import math
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable

import numpy as np

STATUS_QUO_ID = "S0000"
CHANGE_TOL = 0.5            # persons: |Δflow| at or below this is "unchanged" (flows are rounded to 0.01)
TIME_EDGES_S = (600.0, 900.0)  # 10 and 15 minutes
DEFAULT_TOP = 2000
MAX_TOP = 20000
MODES = ("all", "new", "changed")
CHANGE_CLASSES = ("added", "increased", "decreased", "removed")
REACH_MIN_AGREEMENT = 0.99  # share of assigned nodes the reachability rule must reproduce, else the split is "Veri yok"
CACHE_SIZE = 16


class FlowsNotFound(LookupError):
    """Unknown run, solution, mahalle or facility (404)."""


class FlowsConflict(RuntimeError):
    """No verified allocation / unsupported run (409)."""


class FlowsUnavailable(RuntimeError):
    """Source table missing (503)."""


def _f(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _r(value: float | None, digits: int = 2) -> float | None:
    return None if value is None or not math.isfinite(value) else round(float(value), digits)


def _min(seconds: Any) -> float | None:
    """Seconds → minutes (2 decimals); ``None`` stays ``None``."""
    v = _f(seconds)
    return None if v is None else round(v / 60.0, 2)


# --------------------------------------------------------------------------- pure functions
def aggregate_pairs(units: np.ndarray, facilities: np.ndarray, flow: np.ndarray, cost: np.ndarray) -> Any:
    """Σ flow and flow-weighted mean cost per (unit, facility). Rows with a non-finite flow or cost are skipped."""
    import pandas as pd

    flow = np.asarray(flow, dtype=np.float64)
    cost = np.asarray(cost, dtype=np.float64)
    ok = np.isfinite(flow) & np.isfinite(cost) & (flow > 0)
    frame = pd.DataFrame({"unit": np.asarray(units)[ok], "facility_id": np.asarray(facilities).astype(str)[ok],
                          "flow": flow[ok], "fc": flow[ok] * cost[ok]})
    g = frame.groupby(["unit", "facility_id"], sort=False, as_index=False).agg(flow=("flow", "sum"), fc=("fc", "sum"))
    g["cost_s"] = g["fc"] / g["flow"]
    return g.drop(columns="fc")


def classify_change(before: float, after: float, tol: float = CHANGE_TOL) -> str:
    """``added`` / ``removed`` when a line appears or disappears, else ``increased`` / ``decreased`` / ``unchanged``."""
    if before <= 0 and after > 0:
        return "added"
    if after <= 0 and before > 0:
        return "removed"
    delta = after - before
    if delta > tol:
        return "increased"
    if delta < -tol:
        return "decreased"
    return "unchanged"


def compare_pairs(before: Any, after: Any, tol: float = CHANGE_TOL) -> Any:
    """Outer join of two pair tables with flow/cost before and after, Δflow and the change class."""
    b = before.rename(columns={"flow": "flow_before", "cost_s": "cost_before_s"})
    a = after.rename(columns={"flow": "flow_after", "cost_s": "cost_after_s"})
    m = b.merge(a, on=["unit", "facility_id"], how="outer")
    fb = m["flow_before"].fillna(0.0).to_numpy(np.float64)
    fa = m["flow_after"].fillna(0.0).to_numpy(np.float64)
    m["delta"] = fa - fb
    m["change"] = [classify_change(x, y, tol) for x, y in zip(fb, fa)]
    return m


def select_lines(frame: Any, key: str, min_value: float, top: int) -> tuple[Any, dict[str, Any]]:
    """Filter by ``key`` ≥ ``min_value`` (absolute value) and keep the ``top`` largest; returns counts too."""
    vals = frame[key].abs() if len(frame) else frame[key]
    kept = frame[vals >= min_value] if len(frame) else frame
    kept = kept.assign(_k=kept[key].abs()).sort_values(["_k", "unit", "facility_id"], ascending=[False, True, True])
    shown = kept.head(max(0, int(top))).drop(columns="_k")
    return shown, {"after_filter": int(len(kept)), "shown": int(len(shown)), "truncated": bool(len(kept) > len(shown))}


def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float | None:
    x = np.asarray(values, dtype=np.float64)
    w = np.asarray(weights, dtype=np.float64)
    ok = np.isfinite(x) & np.isfinite(w) & (w > 0)
    x, w = x[ok], w[ok]
    if not len(x):
        return None
    order = np.argsort(x, kind="stable")
    x, w = x[order], w[order]
    cum = np.cumsum(w) / w.sum()
    idx = int(np.searchsorted(cum, min(max(q, 0.0), 1.0) - 1e-12, side="left"))
    return float(x[min(idx, len(x) - 1)])


def time_stats(flow: np.ndarray, cost: np.ndarray, edges: tuple[float, ...] = TIME_EDGES_S) -> dict[str, Any]:
    """Flow-weighted walking-time statistics of assigned flow (seconds); ``None`` when nothing is assigned."""
    f = np.asarray(flow, dtype=np.float64)
    c = np.asarray(cost, dtype=np.float64)
    ok = np.isfinite(f) & np.isfinite(c) & (f > 0)
    f, c = f[ok], c[ok]
    total = float(f.sum())
    if total <= 0:
        return {"assigned": 0.0, "mean_s": None, "median_s": None, "p90_s": None,
                "beyond": {f"{int(e)}": None for e in edges}}
    return {"assigned": total, "mean_s": float((f * c).sum() / total),
            "median_s": weighted_quantile(c, f, 0.5), "p90_s": weighted_quantile(c, f, 0.9),
            "beyond": {f"{int(e)}": float(f[c > e].sum() / total) for e in edges}}


def unit_unserved(unit_codes: np.ndarray, n_units: int, d: np.ndarray, served: np.ndarray,
                  reach: np.ndarray | None) -> dict[str, np.ndarray | None]:
    """Per unit: persons, served, unserved (d − served) and, if reachability is known, its split."""
    def s(v: np.ndarray) -> np.ndarray:
        return np.bincount(unit_codes, weights=v, minlength=n_units)

    d = np.asarray(d, dtype=np.float64)
    served = np.minimum(np.asarray(served, dtype=np.float64), d)
    un = np.maximum(d - served, 0.0)
    none_assigned = np.where(served <= 0, d, 0.0)
    out: dict[str, np.ndarray | None] = {"pop": s(d), "served": s(served), "unserved": s(un), "unassigned_nodes_pop": s(none_assigned),
                                         "unserved_capacity": None, "unserved_threshold": None}
    if reach is not None:
        out["unserved_capacity"] = s(np.where(reach, un, 0.0))
        out["unserved_threshold"] = s(np.where(reach, 0.0, un))
    return out


def parse_bbox(text: str | None) -> tuple[float, float, float, float] | None:
    """``minLon,minLat,maxLon,maxLat`` → tuple; raises ``ValueError`` on malformed input."""
    if text is None or str(text).strip() == "":
        return None
    parts = [float(p) for p in str(text).split(",")]
    if len(parts) != 4 or not all(math.isfinite(p) for p in parts):
        raise ValueError("bbox = minLon,minLat,maxLon,maxLat")
    x0, y0, x1, y1 = parts
    if x0 > x1 or y0 > y1 or not (-180 <= x0 <= 180 and -180 <= x1 <= 180 and -90 <= y0 <= 90 and -90 <= y1 <= 90):
        raise ValueError("bbox sınırları geçersiz")
    return x0, y0, x1, y1


def in_bbox(x0: np.ndarray, y0: np.ndarray, x1: np.ndarray, y1: np.ndarray, bbox: tuple[float, float, float, float]) -> np.ndarray:
    """Segments whose envelope overlaps the bbox (conservative: a few lines just outside may stay)."""
    bx0, by0, bx1, by1 = bbox
    return (np.minimum(x0, x1) <= bx1) & (np.maximum(x0, x1) >= bx0) & (np.minimum(y0, y1) <= by1) & (np.maximum(y0, y1) >= by0)


# --------------------------------------------------------------------------- data access
class FlowsData:
    """Pair tables, reachability and anchors per (run digest, solution), cached."""

    def __init__(self, equity: Callable[[], Any], crowding: Callable[[], Any]):
        self._equity = equity
        self._crowding = crowding
        self._lock = threading.RLock()
        self._anchors: dict[str, Any] | None = None
        self._cache: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()

    def equity(self) -> Any:
        return self._equity()

    def crowding(self) -> Any:
        return self._crowding()

    def inputs(self) -> list[str]:
        return ["<final_run>/allocations/<solution>.parquet (SHA-256 doğrulandı)",
                "03_data_repository/02_interim/thesis_final/tf_demand_nodes.parquet (d_n, unit_id, connector_s_mean, geometry)",
                "03_data_repository/02_interim/thesis_final/tf_facilities_existing(_daily).parquet, tf_candidates.parquet (konum, kapasite)",
                "03_data_repository/02_interim/thesis_final/tf_od_node_facility(_daily_extra).parquet (erişim eşiği ayrımı)",
                "data/paper01/a01_fur_mahalle.parquet"]

    # ------------------------------------------------------------ anchors
    def anchors(self) -> dict[str, Any]:
        """Mahalle anchor = population-weighted centre of its demand nodes (EPSG:5253 → 4326); names from a01."""
        if self._anchors is not None:
            return self._anchors
        with self._lock:
            if self._anchors is not None:
                return self._anchors
            import geopandas as gpd
            import pandas as pd

            eq = self.equity()
            nodes = eq.nodes()
            try:
                path = eq.sites._tf("tf_demand_nodes.parquet")
            except Exception as exc:  # noqa: BLE001 - SitesUnavailable
                raise FlowsUnavailable(str(exc)) from exc
            g = gpd.read_parquet(path, columns=["node_id", "d_n", "connector_s_mean", "geometry"]).to_crs(epsg=5253)
            g = g.sort_values("node_id").reset_index(drop=True)
            if not np.array_equal(g["node_id"].astype(str).to_numpy(), nodes["ids"]):
                raise FlowsUnavailable("tf_demand_nodes düğüm sırası tahsis düğümleriyle eşleşmiyor.")
            x, y = g.geometry.x.to_numpy(), g.geometry.y.to_numpy()
            d = nodes["d"]
            uc, n = nodes["unit_codes"], len(nodes["units"])
            wsum = np.bincount(uc, weights=d, minlength=n)
            cnt = np.bincount(uc, minlength=n).astype(np.float64)
            wx = np.bincount(uc, weights=d * x, minlength=n)
            wy = np.bincount(uc, weights=d * y, minlength=n)
            mx = np.bincount(uc, weights=x, minlength=n)
            my = np.bincount(uc, weights=y, minlength=n)
            ax = np.where(wsum > 0, wx / np.where(wsum > 0, wsum, 1.0), mx / np.maximum(cnt, 1.0))
            ay = np.where(wsum > 0, wy / np.where(wsum > 0, wsum, 1.0), my / np.maximum(cnt, 1.0))
            pts = gpd.GeoSeries(gpd.points_from_xy(ax, ay), crs=5253).to_crs(4326)
            names: dict[str, tuple[Any, Any]] = {}
            for feat in eq.sites.mahalle_fc()["features"]:
                p = feat["properties"]
                names[str(p.get("unit_id"))] = (p.get("ilce_key"), p.get("mahalle_key"))
            units = nodes["units"]
            self._anchors = {
                "lon": np.round(pts.x.to_numpy(), 6), "lat": np.round(pts.y.to_numpy(), 6),
                "units": units, "index": {u: i for i, u in enumerate(units)},
                "ilce": [names.get(u, (None, None))[0] for u in units],
                "mahalle": [names.get(u, (None, None))[1] for u in units],
                "all_units": names,
                "connector_s": pd.to_numeric(g["connector_s_mean"], errors="coerce").to_numpy(np.float64),
            }
            return self._anchors

    # ------------------------------------------------------------ runs
    def run(self, run_id: str) -> Any:
        from engine.ext_equity import EquityNotFound

        try:
            return self.equity().run(run_id)
        except EquityNotFound as exc:
            raise FlowsNotFound(str(exc)) from exc

    def _check(self, run: Any, solution_id: str) -> dict[str, Any]:
        from engine.ext_equity import EquityNotFound

        eq = self.equity()
        try:
            sol = eq.solution(run, solution_id)
        except EquityNotFound as exc:
            raise FlowsNotFound(str(exc)) from exc
        info = eq.run_info(run)
        if not info.get("supported"):
            raise FlowsConflict("Bu koşunun tahsis dosyası talep düğümü düzeyinde değil ya da mevcut durum (S0000) tahsisi yok; "
                                "akışlar yalnız düğüm düzeyi tahsisi yayımlanmış koşularda kurulur.")
        return sol

    def model(self, run: Any) -> dict[str, Any]:
        from engine.ext_crowding import CrowdingConflict

        try:
            m = dict(self.crowding().model_of(run))
        except CrowdingConflict as exc:
            raise FlowsConflict(str(exc)) from exc
        profile = str(m.get("profile") or "")
        m["od_cost_col"] = "cost_s_N1" if "N1" in profile else "cost_s_N2" if "N2" in profile else "cost_s_N0"
        return m

    # ------------------------------------------------------------ per solution bundle
    def bundle(self, run_id: str, solution_id: str) -> dict[str, Any]:
        run = self.run(run_id)
        sol = self._check(run, solution_id)
        key = (run.run_id, str(run.entry.get("contract_sha256") or ""), solution_id)
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return hit
        from engine.ext_equity import EquityConflict, EquityNotFound

        eq = self.equity()
        try:
            frame, meta = eq.load_allocation(run, solution_id)
            state = eq.state(run.run_id, solution_id)
        except EquityNotFound as exc:
            raise FlowsNotFound(str(exc)) from exc
        except EquityConflict as exc:
            raise FlowsConflict(str(exc)) from exc
        import pandas as pd

        nodes = eq.nodes()
        anchors = self.anchors()
        pos = pd.Index(nodes["ids"]).get_indexer(frame["demand_id"].astype(str))
        ok = pos >= 0
        flow = pd.to_numeric(frame["flow"], errors="coerce").to_numpy(np.float64)
        cost = pd.to_numeric(frame["cost"], errors="coerce").to_numpy(np.float64)
        fids = frame["facility_id"].astype(str).to_numpy()
        units = nodes["unit_codes"][pos[ok]]
        pairs = aggregate_pairs(units, fids[ok], flow[ok], cost[ok])
        model = self.model(run)
        selected = [str(i.get("candidate_id")) for i in sol.get("selected_interventions") or []]
        reach, reach_info = self._reach(run, model, selected, fids, state)
        out = {
            "run_id": run.run_id, "solution_id": solution_id, "title": run.contract.get("title"),
            "contract_sha256": run.entry.get("contract_sha256"), "model": model, "file": meta,
            "pairs": pairs, "row_flow": flow[ok], "row_cost": cost[ok], "row_unit": units, "row_facility": fids[ok],
            "selected": selected, "state": state, "reach": reach, "reach_info": reach_info,
            "unmatched_rows": int((~ok).sum()), "unmatched_flow": float(np.nansum(flow[~ok])),
            "unserved_contract": _f((sol.get("assignment_summary") or {}).get("unserved_demand")),
            "flow_total": float(np.nansum(flow)),
        }
        with self._lock:
            self._cache[key] = out
            while len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
        return out

    def _reach(self, run: Any, model: dict[str, Any], selected: list[str], alloc_facilities: np.ndarray,
               state: dict[str, Any]) -> tuple[np.ndarray | None, dict[str, Any]]:
        """Nodes with an open facility within the run's access threshold (OD cost + node connector)."""
        thr = _f(model.get("access_threshold_s"))
        info: dict[str, Any] = {"threshold_s": thr, "od_cost_col": model["od_cost_col"], "rule": "OD + connector_s_mean ≤ eşik",
                                "agreement_assigned_nodes": None, "usable": False, "reason": None}
        if thr is None:
            info["reason"] = "threshold_missing"
            return None, info
        try:
            net = self.equity().sites.network()
            tab = self.crowding().tables(model["role"], model["S"])
        except Exception as exc:  # noqa: BLE001 - the split is optional; the rest of the payload stands
            info["reason"] = f"od_unavailable: {exc}"
            return None, info
        col = model["od_cost_col"]
        if col not in net["costs"]:
            info["reason"] = f"od_column_missing: {col}"
            return None, info
        if not np.array_equal(net["node_ids"].astype(str), self.equity().nodes()["ids"]):
            info["reason"] = "node_order_mismatch"
            return None, info
        open_ids = set(tab["existing_ids"]) | set(selected) | {str(f) for f in alloc_facilities}
        n_fac = len(net["offsets"]) - 1
        is_open = np.zeros(n_fac, dtype=bool)
        missing = 0
        for fid in open_ids:
            k = net["fac_index"].get(fid)
            if k is None:
                missing += 1
            else:
                is_open[k] = True
        codes = net.get("_flows_codes")
        if codes is None:  # facility code of every OD row (rows are sorted by facility)
            codes = np.repeat(np.arange(n_fac, dtype=np.int32), np.diff(net["offsets"]))
            net["_flows_codes"] = codes
        conn = self.anchors()["connector_s"]
        rows_nodes = net["nodes_sorted"]
        mask = is_open[codes]
        mask &= (net["costs"][col].astype(np.float64) + np.nan_to_num(conn, nan=np.inf)[rows_nodes]) <= thr + 0.05
        reach = np.bincount(rows_nodes[mask], minlength=len(net["node_ids"])) > 0
        assigned = state["served"] > 0
        agree = float(reach[assigned].mean()) if assigned.any() else None
        info.update({"agreement_assigned_nodes": agree, "open_facilities": len(open_ids), "open_without_od": missing})
        if agree is None or agree < REACH_MIN_AGREEMENT:
            info["reason"] = "rule_does_not_reproduce_allocation"
            return None, info
        info["usable"] = True
        return reach, info

    # ------------------------------------------------------------ helpers
    def _facility_meta(self, model: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return self.crowding().tables(model["role"], model["S"])["info"]

    def _pair_view(self, run_id: str, solution_id: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
        after = self.bundle(run_id, solution_id)
        before = after if solution_id == STATUS_QUO_ID else self.bundle(run_id, STATUS_QUO_ID)
        return after, before

    def _decorate(self, frame: Any, model: dict[str, Any]) -> list[dict[str, Any]]:
        """Pair rows → line features with coordinates; rows without a facility location are dropped (counted by caller)."""
        anchors = self.anchors()
        meta = self._facility_meta(model)
        feats = []
        for r in frame.to_dict("records"):
            u = int(r["unit"])
            m = meta.get(r["facility_id"])
            if m is None or m.get("lon") is None:
                continue
            props = {"unit_id": anchors["units"][u], "ilce": anchors["ilce"][u], "mahalle": anchors["mahalle"][u],
                     "facility_id": r["facility_id"], "fname": m.get("name"), "kind": m.get("kind")}
            for k in ("flow", "cost_s", "flow_before", "flow_after", "cost_before_s", "cost_after_s", "delta"):
                if k in r:
                    v = _f(r[k])
                    props[k] = _r(v, 1 if k.startswith("cost") else 2)
            for k in ("cost_s", "cost_before_s", "cost_after_s"):
                if k in props:
                    props[k[:-2] + "_min"] = _min(props[k])
            if "change" in r:
                props["change"] = r["change"]
            feats.append({"type": "Feature", "properties": props,
                          "geometry": {"type": "LineString", "coordinates": [[float(anchors["lon"][u]), float(anchors["lat"][u])],
                                                                             [m["lon"], m["lat"]]]}})
        return feats

    def _coords_ok(self, frame: Any, model: dict[str, Any]) -> np.ndarray:
        meta = self._facility_meta(model)
        return np.array([fid in meta and meta[fid].get("lon") is not None for fid in frame["facility_id"]], dtype=bool)

    # ------------------------------------------------------------ payloads
    def lines(self, run_id: str, solution_id: str, *, view: str = "after", mode: str = "all", min_flow: float = 0.0,
              top: int = DEFAULT_TOP, bbox: tuple[float, float, float, float] | None = None) -> dict[str, Any]:
        after, before = self._pair_view(run_id, solution_id)
        model = after["model"]
        selected = set(after["selected"])
        if mode == "changed":
            frame = compare_pairs(before["pairs"], after["pairs"])
            frame = frame[frame["change"] != "unchanged"]
            key = "delta"
        else:
            src = before if view == "before" else after
            frame = src["pairs"]
            if mode == "new":
                frame = frame[frame["facility_id"].isin(selected)] if solution_id != STATUS_QUO_ID and view != "before" else frame.iloc[0:0]
            key = "flow"
        total_lines = int(len(frame))
        total_flow = float(frame[key].abs().sum()) if len(frame) else 0.0
        coords = self._coords_ok(frame, model) if len(frame) else np.zeros(0, dtype=bool)
        no_coords = frame[~coords] if len(frame) else frame
        frame = frame[coords] if len(frame) else frame
        if bbox is not None and len(frame):
            anchors, meta = self.anchors(), self._facility_meta(model)
            u = frame["unit"].to_numpy(int)
            fx = np.array([meta[f]["lon"] for f in frame["facility_id"]], dtype=np.float64)
            fy = np.array([meta[f]["lat"] for f in frame["facility_id"]], dtype=np.float64)
            frame = frame[in_bbox(anchors["lon"][u], anchors["lat"][u], fx, fy, bbox)]
        in_view_lines, in_view_flow = int(len(frame)), float(frame[key].abs().sum()) if len(frame) else 0.0
        shown, counts = select_lines(frame, key, float(min_flow), int(top))
        feats = self._decorate(shown, model)
        for f in feats:
            f["properties"]["new"] = f["properties"]["facility_id"] in selected
        flows = [abs(f["properties"].get(key) or 0.0) for f in feats]
        by_change = None
        if mode == "changed":
            by_change = {c: {"lines": int((frame["change"] == c).sum()), "flow": float(frame.loc[frame["change"] == c, "delta"].abs().sum())}
                         for c in CHANGE_CLASSES}
        return {"type": "FeatureCollection", "features": feats, "run_id": after["run_id"], "solution_id": solution_id,
                "status_quo_id": STATUS_QUO_ID, "view": view if mode != "changed" else "change", "mode": mode, "value_key": key,
                "crs": "EPSG:4326", "geometry_kind": "desire_line",
                "counts": {"lines_total": total_lines, "flow_total": total_flow, "lines_in_view": in_view_lines, "flow_in_view": in_view_flow,
                           **counts, "flow_shown": float(sum(flows)), "lines_without_location": int(len(no_coords)),
                           "flow_without_location": float(no_coords[key].abs().sum()) if len(no_coords) else 0.0},
                "range": {"min": min(flows) if flows else None, "max": max(flows) if flows else None},
                "by_change": by_change, "params": {"min_flow": float(min_flow), "top": int(top), "bbox": list(bbox) if bbox else None,
                                                   "change_tol_persons": CHANGE_TOL},
                "contract_sha256": after["contract_sha256"]}

    def lines_rows(self, run_id: str, solution_id: str, **kw: Any) -> list[dict[str, Any]]:
        fc = self.lines(run_id, solution_id, **kw)
        rows = []
        for f in fc["features"]:
            p = dict(f["properties"])
            (x0, y0), (x1, y1) = f["geometry"]["coordinates"]
            p.update({"from_lon": x0, "from_lat": y0, "to_lon": x1, "to_lat": y1})
            rows.append(p)
        return rows

    def mahalle(self, run_id: str, solution_id: str, unit_id: str) -> dict[str, Any]:
        after, before = self._pair_view(run_id, solution_id)
        anchors = self.anchors()
        u = anchors["index"].get(str(unit_id))
        if u is None:
            if str(unit_id) in anchors["all_units"]:
                ilce, mk = anchors["all_units"][str(unit_id)]
                return {"run_id": after["run_id"], "solution_id": solution_id, "unit_id": str(unit_id), "ilce": ilce, "mahalle": mk,
                        "has_demand": False, "pop": None, "before": None, "after": None, "facilities": []}
            raise FlowsNotFound(f"Mahalle yok: {unit_id}")
        model = after["model"]
        meta = self._facility_meta(model)
        cmp = compare_pairs(before["pairs"][before["pairs"]["unit"] == u], after["pairs"][after["pairs"]["unit"] == u])
        nodes = self.equity().nodes()
        sel = nodes["unit_codes"] == u
        pop = float(nodes["d"][sel].sum())

        def side(b: dict[str, Any]) -> dict[str, Any]:
            st = b["state"]
            served = float(np.minimum(st["served"][sel], nodes["d"][sel]).sum())
            un = max(pop - served, 0.0)
            reach = b["reach"]
            rows = b["pairs"][b["pairs"]["unit"] == u]
            ts = time_stats(rows["flow"].to_numpy(), rows["cost_s"].to_numpy())
            unc = unt = None
            if reach is not None:
                unv = np.maximum(nodes["d"][sel] - np.minimum(st["served"][sel], nodes["d"][sel]), 0.0)
                unc, unt = float(unv[reach[sel]].sum()), float(unv[~reach[sel]].sum())
            return {"served": served, "unserved": un, "unserved_share": un / pop if pop > 0 else None,
                    "unserved_capacity": unc, "unserved_threshold": unt, "assigned": ts["assigned"], "mean_s": ts["mean_s"],
                    "facilities": int(len(rows))}

        fac = []
        for r in cmp.sort_values("flow_after", ascending=False, na_position="last").to_dict("records"):
            m = meta.get(r["facility_id"], {})
            fb, fa = _f(r.get("flow_before")), _f(r.get("flow_after"))
            fac.append({"facility_id": r["facility_id"], "name": m.get("name"), "kind": m.get("kind"), "lon": m.get("lon"), "lat": m.get("lat"),
                        "new": r["facility_id"] in set(after["selected"]),
                        "flow_before": _r(fb), "flow_after": _r(fa),
                        "cost_before_min": _min(r.get("cost_before_s")), "cost_after_min": _min(r.get("cost_after_s")),
                        "share_before": _r(fb / pop, 5) if fb is not None and pop > 0 else None,
                        "share_after": _r(fa / pop, 5) if fa is not None and pop > 0 else None, "change": r["change"]})
        return {"run_id": after["run_id"], "solution_id": solution_id, "unit_id": anchors["units"][u], "ilce": anchors["ilce"][u],
                "mahalle": anchors["mahalle"][u], "has_demand": True, "pop": pop,
                "anchor": [float(anchors["lon"][u]), float(anchors["lat"][u])],
                "before": side(before), "after": side(after), "facilities": fac,
                "reach_usable": after["reach"] is not None}

    def facility(self, run_id: str, solution_id: str, facility_id: str) -> dict[str, Any]:
        after, before = self._pair_view(run_id, solution_id)
        model = after["model"]
        meta = self._facility_meta(model)
        fid = str(facility_id)
        in_alloc = bool((after["pairs"]["facility_id"] == fid).any() or (before["pairs"]["facility_id"] == fid).any())
        if fid not in meta and not in_alloc:
            raise FlowsNotFound(f"Tesis yok: {facility_id}")
        m = meta.get(fid, {})
        anchors = self.anchors()
        cmp = compare_pairs(before["pairs"][before["pairs"]["facility_id"] == fid], after["pairs"][after["pairs"]["facility_id"] == fid])
        tb, ta = float(cmp["flow_before"].fillna(0).sum()), float(cmp["flow_after"].fillna(0).sum())
        rows = []
        for r in cmp.sort_values("flow_after", ascending=False, na_position="last").to_dict("records"):
            u = int(r["unit"])
            fb, fa = _f(r.get("flow_before")), _f(r.get("flow_after"))
            rows.append({"unit_id": anchors["units"][u], "ilce": anchors["ilce"][u], "mahalle": anchors["mahalle"][u],
                         "flow_before": _r(fb), "flow_after": _r(fa),
                         "share_before": _r(fb / tb, 5) if fb is not None and tb > 0 else None,
                         "share_after": _r(fa / ta, 5) if fa is not None and ta > 0 else None,
                         "cost_before_min": _min(r.get("cost_before_s")), "cost_after_min": _min(r.get("cost_after_s")),
                         "change": r["change"]})

        is_new = fid in set(after["selected"]) and solution_id != STATUS_QUO_ID

        def side(b: dict[str, Any], total: float) -> dict[str, Any] | None:
            if is_new and b is before:
                return None  # the site does not exist in the status quo: Veri yok, not 0
            rr = b["pairs"][b["pairs"]["facility_id"] == fid]
            ts = time_stats(rr["flow"].to_numpy(), rr["cost_s"].to_numpy())
            return {"assigned": total, "mahalle": int(len(rr)), "mean_s": ts["mean_s"]}

        return {"run_id": after["run_id"], "solution_id": solution_id, "facility_id": fid, "name": m.get("name"), "kind": m.get("kind"),
                "ilce": m.get("ilce"), "unit_id": m.get("unit_id"), "lon": m.get("lon"), "lat": m.get("lat"),
                "capacity": m.get("capacity"), "capacity_col": model["candidate_col"] if is_new or m.get("kind") in ("create", "upgrade") else model["existing_col"],
                "new": is_new, "before": side(before, tb),
                "after": side(after, ta), "mahalle": rows}

    def summary(self, run_id: str, solution_id: str) -> dict[str, Any]:
        after, before = self._pair_view(run_id, solution_id)
        nodes = self.equity().nodes()
        d = nodes["d"]
        pop = float(d.sum())

        def side(b: dict[str, Any]) -> dict[str, Any]:
            ts = time_stats(b["row_flow"], b["row_cost"])
            served = float(np.minimum(b["state"]["served"], d).sum())
            un = max(pop - served, 0.0)
            reach = b["reach"]
            unv = np.maximum(d - np.minimum(b["state"]["served"], d), 0.0)
            served_contract = pop - b["unserved_contract"] if b["unserved_contract"] is not None else None
            return {**{k: ts[k] for k in ("assigned", "mean_s", "median_s", "p90_s")},
                    "beyond_10min": ts["beyond"]["600"], "beyond_15min": ts["beyond"]["900"],
                    "lines": int(len(b["pairs"])), "facilities_with_flow": int(b["pairs"]["facility_id"].nunique()),
                    "mahalle_with_flow": int(b["pairs"]["unit"].nunique()),
                    "served": served, "unserved": un, "unserved_share": un / pop if pop > 0 else None,
                    "unassigned_nodes_pop": float(d[b["state"]["served"] <= 0].sum()),
                    "unserved_capacity": float(unv[reach].sum()) if reach is not None else None,
                    "unserved_threshold": float(unv[~reach].sum()) if reach is not None else None,
                    "served_contract": served_contract,
                    "check_diff": (ts["assigned"] - served_contract) if served_contract is not None else None,
                    "reach": b["reach_info"], "file": b["file"], "unmatched_rows": b["unmatched_rows"]}

        cmp = compare_pairs(before["pairs"], after["pairs"])
        changes = {c: {"lines": int((cmp["change"] == c).sum()), "flow": float(cmp.loc[cmp["change"] == c, "delta"].abs().sum())}
                   for c in CHANGE_CLASSES}
        sel = set(after["selected"])
        new_flow = float(after["pairs"].loc[after["pairs"]["facility_id"].isin(sel), "flow"].sum()) if solution_id != STATUS_QUO_ID else 0.0
        sa = side(after)
        return {"run_id": after["run_id"], "solution_id": solution_id, "status_quo_id": STATUS_QUO_ID, "title": after["title"],
                "is_status_quo": solution_id == STATUS_QUO_ID, "model": after["model"], "contract_sha256": after["contract_sha256"],
                "demand_total": pop, "before": side(before), "after": sa, "changes": changes,
                "portfolio_size": len(sel), "new_facility_flow": new_flow,
                "new_facility_share": new_flow / sa["assigned"] if sa["assigned"] > 0 else None,
                "params": {"change_tol_persons": CHANGE_TOL, "time_edges_s": list(TIME_EDGES_S),
                           "access_threshold_s": after["model"].get("access_threshold_s"), "default_top": DEFAULT_TOP,
                           "anchor": "nüfus ağırlıklı talep düğümü merkezi (EPSG:5253)", "geometry": "desire_line"}}

    def units_geojson(self, run_id: str, solution_id: str) -> dict[str, Any]:
        """Mahalle polygons with unserved demand before/after (choropleth); mahalle without demand nodes → None."""
        after, before = self._pair_view(run_id, solution_id)
        nodes = self.equity().nodes()
        uc, n = nodes["unit_codes"], len(nodes["units"])
        ub = unit_unserved(uc, n, nodes["d"], before["state"]["served"], before["reach"])
        ua = unit_unserved(uc, n, nodes["d"], after["state"]["served"], after["reach"])
        index = self.anchors()["index"]
        feats = []
        for feat in self.equity().sites.mahalle_fc()["features"]:
            p = feat["properties"]
            i = index.get(str(p.get("unit_id")))
            props: dict[str, Any] = {"unit_id": p.get("unit_id"), "ilce_key": p.get("ilce_key"), "mahalle_key": p.get("mahalle_key")}
            if i is None or ua["pop"][i] <= 0:
                props.update({"pop": None, "unserved_before": None, "unserved_after": None, "share_before": None, "share_after": None,
                              "cap_after": None, "thr_after": None, "cap_before": None, "thr_before": None})
            else:
                pop = float(ua["pop"][i])
                props.update({"pop": _r(pop, 1), "unserved_before": _r(float(ub["unserved"][i]), 1), "unserved_after": _r(float(ua["unserved"][i]), 1),
                              "share_before": _r(float(ub["unserved"][i]) / pop, 4), "share_after": _r(float(ua["unserved"][i]) / pop, 4),
                              "cap_before": _r(float(ub["unserved_capacity"][i]), 1) if ub["unserved_capacity"] is not None else None,
                              "thr_before": _r(float(ub["unserved_threshold"][i]), 1) if ub["unserved_threshold"] is not None else None,
                              "cap_after": _r(float(ua["unserved_capacity"][i]), 1) if ua["unserved_capacity"] is not None else None,
                              "thr_after": _r(float(ua["unserved_threshold"][i]), 1) if ua["unserved_threshold"] is not None else None})
            feats.append({"type": "Feature", "geometry": feat["geometry"], "properties": props})
        return {"type": "FeatureCollection", "features": feats}
