"""Equity impact of a published portfolio ("Hakkaniyet Etkisi").

Read-only and exploratory. For a published final-run solution that has an
allocation parquet (``demand_id, facility_id, flow, cost``, cost in seconds of
network walking time incl. the node connector) this module compares the
capacity-constrained allocation of the portfolio with the status quo of the
same run (solution ``S0000``, the empty portfolio):

* per demand node (``tf_demand_nodes``: ``d_n`` persons, ``w_n`` vulnerability
  weight, primary ``unit_id`` mahalle): served persons ``min(sum flow, d_n)``,
  served share, mean cost of the served flow, unserved persons, persons served
  within 300 s;
* aggregation to mahalle (391 units of ``a01_fur_mahalle``) and district;
* winners / losers per mahalle with an explicit tolerance;
* population-weighted distribution statistics (Gini, Theil T, Atkinson,
  Lorenz, 90/10) of the served share and of the access time among served;
* benefit incidence by population-weighted ``w_n`` quintile plus a
  concentration index of the change in served share ranked by ``w_n``.

Nothing is optimised, re-allocated or ranked: flows are those paretiz_core
wrote. Missing values stay ``None`` ("Veri yok"); nothing is zero-filled.
Allocation demand ids that do not match a demand node are counted and reported,
never silently dropped.
"""

from __future__ import annotations

from engine.placenames import district_name as _ilce_ad, mahalle_name as _mahalle_ad

import math
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Iterable

import numpy as np

STATUS_QUO_ID = "S0000"
RULE_S = 300.0            # 5-minute walking rule proxy (seconds of allocated network cost)
TOL_PP = 0.5              # served-share tolerance in percentage points for winners/losers
TOL_S = 5.0               # access-time tolerance in seconds when the share is unchanged
ATKINSON_EPS = (0.5, 1.0, 2.0)
LORENZ_POINTS = 101
ROUND_EXCESS = 0.05       # flow above d_n beyond this (persons) is reported as more than rounding
CACHE_SIZE = 24


class EquityNotFound(LookupError):
    """Unknown run or solution (HTTP 404)."""


class EquityConflict(RuntimeError):
    """Allocation missing, hash mismatch or demand ids not joinable (HTTP 409)."""


class EquityUnavailable(RuntimeError):
    """A required source table is missing (HTTP 503)."""


def _f(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


# --------------------------------------------------------------------------- statistics
def _clean(values: Iterable[float], weights: Iterable[float]) -> tuple[np.ndarray, np.ndarray]:
    x = np.asarray(values, dtype=np.float64)
    w = np.asarray(weights, dtype=np.float64)
    keep = np.isfinite(x) & np.isfinite(w) & (w > 0)
    return x[keep], w[keep]


def weighted_mean(values: Iterable[float], weights: Iterable[float]) -> float | None:
    x, w = _clean(values, weights)
    total = w.sum()
    return float((x * w).sum() / total) if total > 0 else None


def weighted_quantile(values: Iterable[float], weights: Iterable[float], q: float) -> float | None:
    """Inverted weighted CDF: the smallest value whose cumulative weight share reaches ``q``."""
    x, w = _clean(values, weights)
    if not len(x):
        return None
    order = np.argsort(x, kind="stable")
    x, w = x[order], w[order]
    cum = np.cumsum(w) / w.sum()
    idx = int(np.searchsorted(cum, min(max(q, 0.0), 1.0) - 1e-12, side="left"))
    return float(x[min(idx, len(x) - 1)])


def gini(values: Iterable[float], weights: Iterable[float]) -> float | None:
    """Population-weighted Gini (trapezoid Lorenz area); ``None`` if no weight or a zero mean."""
    x, w = _clean(values, weights)
    if not len(x) or (x < 0).any():
        return None
    total_w, total_x = w.sum(), (x * w).sum()
    if total_w <= 0 or total_x <= 0:
        return None
    order = np.argsort(x, kind="stable")
    x, w = x[order], w[order]
    cum_l = np.cumsum(x * w) / total_x
    prev = np.concatenate([[0.0], cum_l[:-1]])
    return float(max(0.0, 1.0 - ((w / total_w) * (cum_l + prev)).sum()))


def theil_t(values: Iterable[float], weights: Iterable[float]) -> float | None:
    x, w = _clean(values, weights)
    if not len(x) or (x < 0).any():
        return None
    mu = (x * w).sum() / w.sum()
    if mu <= 0:
        return None
    r = x / mu
    terms = np.where(r > 0, r * np.log(np.where(r > 0, r, 1.0)), 0.0)
    return float(max(0.0, (w * terms).sum() / w.sum()))


def atkinson(values: Iterable[float], weights: Iterable[float], eps: float) -> float | None:
    """Atkinson index; ``None`` when undefined (ε ≥ 1 with a zero value, or a zero mean)."""
    x, w = _clean(values, weights)
    if not len(x) or (x < 0).any():
        return None
    s = w / w.sum()
    mu = (s * x).sum()
    if mu <= 0:
        return None
    if eps >= 1.0 and (x <= 0).any():
        return None
    if abs(eps - 1.0) < 1e-12:
        ede = math.exp(float((s * np.log(x)).sum()))
    else:
        ede = float((s * np.power(x, 1.0 - eps)).sum()) ** (1.0 / (1.0 - eps))
    return float(min(1.0, max(0.0, 1.0 - ede / mu)))


def lorenz(values: Iterable[float], weights: Iterable[float], points: int = LORENZ_POINTS) -> list[list[float]] | None:
    """Lorenz curve sampled on an even population grid: ``[[p, L(p)], ...]`` from (0, 0) to (1, 1)."""
    x, w = _clean(values, weights)
    if not len(x) or (x < 0).any():
        return None
    total_x = (x * w).sum()
    if total_x <= 0:
        return None
    order = np.argsort(x, kind="stable")
    x, w = x[order], w[order]
    cum_p = np.concatenate([[0.0], np.cumsum(w) / w.sum()])
    cum_l = np.concatenate([[0.0], np.cumsum(x * w) / total_x])
    grid = np.linspace(0.0, 1.0, max(2, min(int(points), LORENZ_POINTS)))
    curve = np.interp(grid, cum_p, cum_l)
    curve[0], curve[-1] = 0.0, 1.0
    return [[round(float(p), 4), round(float(v), 5)] for p, v in zip(grid, curve)]


def ratio_90_10(values: Iterable[float], weights: Iterable[float]) -> float | None:
    p90, p10 = weighted_quantile(values, weights, 0.9), weighted_quantile(values, weights, 0.1)
    if p90 is None or p10 is None or p10 <= 0:
        return None
    return float(p90 / p10)


def distribution(values: Iterable[float], weights: Iterable[float]) -> dict[str, Any]:
    x, w = _clean(values, weights)
    has_zero = bool(len(x) and (x <= 0).any())
    return {
        "persons": float(w.sum()) if len(w) else None,
        "mean": weighted_mean(x, w),
        "p10": weighted_quantile(x, w, 0.1), "p50": weighted_quantile(x, w, 0.5), "p90": weighted_quantile(x, w, 0.9),
        "gini": gini(x, w), "theil_t": theil_t(x, w),
        "atkinson": {f"{e:g}": atkinson(x, w, e) for e in ATKINSON_EPS},
        "ratio_90_10": ratio_90_10(x, w),
        "has_zero_values": has_zero,
        "lorenz": lorenz(x, w),
    }


def concentration_index(benefit: Iterable[float], weights: Iterable[float], rank_by: Iterable[float]) -> float | None:
    """Weighted concentration index of ``benefit`` ranked by ``rank_by`` ascending.

    CI = (2 / μ) Σ s_i (h_i − μ)(R_i − ½) with fractional rank R_i. Positive values
    mean the benefit is concentrated where ``rank_by`` is high. ``None`` when the
    mean benefit is (numerically) zero, where the index is undefined.
    """
    h = np.asarray(benefit, dtype=np.float64)
    w = np.asarray(weights, dtype=np.float64)
    r = np.asarray(rank_by, dtype=np.float64)
    keep = np.isfinite(h) & np.isfinite(w) & np.isfinite(r) & (w > 0)
    h, w, r = h[keep], w[keep], r[keep]
    if not len(h):
        return None
    s = w / w.sum()
    mu = float((s * h).sum())
    if abs(mu) < 1e-12:
        return None
    order = np.argsort(r, kind="stable")
    h, s = h[order], s[order]
    rank = np.cumsum(s) - s / 2.0
    return float(2.0 / mu * (s * (h - mu) * (rank - 0.5)).sum())


def classify(d_share_pp: float | None, d_time_s: float | None, tol_pp: float = TOL_PP, tol_s: float = TOL_S) -> str | None:
    """``gain`` / ``none`` / ``loss`` from the served-share change, then the access-time change; ``None`` if no data."""
    if d_share_pp is None:
        return None
    if d_share_pp > tol_pp:
        return "gain"
    if d_share_pp < -tol_pp:
        return "loss"
    if d_time_s is not None:
        if d_time_s < -tol_s:
            return "gain"
        if d_time_s > tol_s:
            return "loss"
    return "none"


# --------------------------------------------------------------------------- per-node state
def node_state(alloc: Any, node_ids: np.ndarray, d: np.ndarray, rule_s: float = RULE_S) -> dict[str, Any]:
    """Per demand node quantities from an allocation frame; unmatched demand ids are counted.

    ``node_ids`` are strings aligned with ``d``. Served persons are ``min(sum flow, d_n)``
    (flows are rounded to 0.01 in the files); excess above rounding is reported.
    """
    import pandas as pd

    frame = pd.DataFrame({"demand_id": alloc["demand_id"].astype(str).to_numpy(),
                          "flow": pd.to_numeric(alloc["flow"], errors="coerce").to_numpy(dtype=np.float64),
                          "cost": pd.to_numeric(alloc["cost"], errors="coerce").to_numpy(dtype=np.float64)})
    bad_rows = int((~np.isfinite(frame["flow"]) | ~np.isfinite(frame["cost"])).sum())
    frame = frame[np.isfinite(frame["flow"]) & np.isfinite(frame["cost"])]
    index = pd.Index(np.asarray(node_ids, dtype=object).astype(str))
    pos = index.get_indexer(frame["demand_id"])
    matched = pos >= 0
    um = frame[~matched]
    frame = frame[matched]
    pos = pos[matched]
    n = len(index)
    flow = np.bincount(pos, weights=frame["flow"].to_numpy(), minlength=n)
    flow_cost = np.bincount(pos, weights=(frame["flow"] * frame["cost"]).to_numpy(), minlength=n)
    within = frame["cost"].to_numpy() <= rule_s
    flow_rule = np.bincount(pos[within], weights=frame["flow"].to_numpy()[within], minlength=n)
    d = np.asarray(d, dtype=np.float64)
    served = np.minimum(flow, d)
    scale = np.divide(served, flow, out=np.zeros(n), where=flow > 0)  # proportional clip of rounding excess
    rule = flow_rule * scale
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(d > 0, served / d, np.nan)
        mean_cost = np.where(flow > 0, flow_cost / np.where(flow > 0, flow, 1.0), np.nan)
    excess = flow - d
    total_rows = int(len(alloc))
    return {
        "served": served, "share": share, "mean_cost": mean_cost, "unserved": np.maximum(d - served, 0.0), "rule": rule,
        "join": {
            "rows": total_rows,
            "rows_matched": int(matched.sum()),
            "rows_unmatched": int(len(um)),
            "rows_invalid": bad_rows,
            "match_rate_rows": (float(matched.sum()) / (total_rows - bad_rows)) if total_rows - bad_rows > 0 else None,
            "unmatched_demand_ids": int(um["demand_id"].nunique()),
            "unmatched_flow": float(um["flow"].sum()),
            "unmatched_examples": [str(v) for v in um["demand_id"].drop_duplicates().head(5)],
            "flow_total": float(frame["flow"].sum() + um["flow"].sum()),
            "nodes_with_flow": int((flow > 0).sum()),
            "nodes_flow_above_demand": int((excess > ROUND_EXCESS).sum()),
            "flow_above_demand_rounding": float(np.clip(excess, 0.0, ROUND_EXCESS).sum()),
        },
    }


def served_delta(before: dict[str, Any], after: dict[str, Any], eps: float = 1e-6) -> np.ndarray:
    """Per-node change in served persons; float noise below ``eps`` persons is treated as no change."""
    delta = after["served"] - before["served"]
    return np.where(np.abs(delta) < eps, 0.0, delta)


def _ratio(num: float, den: float) -> float | None:
    return float(num / den) if den > 0 else None


def aggregate(codes: np.ndarray, n_groups: int, d: np.ndarray, w: np.ndarray, before: dict[str, Any],
              after: dict[str, Any], tol_pp: float = TOL_PP, tol_s: float = TOL_S) -> list[dict[str, Any]]:
    """Group-level before/after rows (mahalle, district or quintile) from per-node states."""
    def s(values: np.ndarray) -> np.ndarray:
        return np.bincount(codes, weights=np.nan_to_num(values, nan=0.0), minlength=n_groups)

    pop, wpop = s(d), s(d * w)
    sb, sa = s(before["served"]), s(after["served"])
    fcb = s(before["served"] * np.nan_to_num(before["mean_cost"], nan=0.0))
    fca = s(after["served"] * np.nan_to_num(after["mean_cost"], nan=0.0))
    rb, ra = s(before["rule"]), s(after["rule"])
    delta = served_delta(before, after)
    gain, loss = s(np.maximum(delta, 0.0)), s(np.maximum(-delta, 0.0))
    rows = []
    for i in range(n_groups):
        share_b, share_a = _ratio(sb[i], pop[i]), _ratio(sa[i], pop[i])
        time_b, time_a = _ratio(fcb[i], sb[i]), _ratio(fca[i], sa[i])
        d_pp = (share_a - share_b) * 100.0 if share_a is not None and share_b is not None else None
        d_t = time_a - time_b if time_a is not None and time_b is not None else None
        rows.append({
            "pop": float(pop[i]), "wpop": float(wpop[i]),
            "served_before": float(sb[i]), "served_after": float(sa[i]),
            "share_before": share_b, "share_after": share_a, "d_share_pp": d_pp,
            "time_before_s": time_b, "time_after_s": time_a, "d_time_s": d_t,
            "newly_served": float(gain[i]), "lost_served": float(loss[i]), "net_served": float(sa[i] - sb[i]),
            "rule_before": _ratio(rb[i], pop[i]), "rule_after": _ratio(ra[i], pop[i]),
            "class": classify(d_pp, d_t, tol_pp, tol_s),
        })
    return rows


def quintile_codes(w: np.ndarray, d: np.ndarray) -> tuple[np.ndarray, list[float | None]]:
    """Population-weighted quintiles of ``w`` (0 = least, 4 = most vulnerable) and the cut points."""
    cuts = [weighted_quantile(w, d, q) for q in (0.2, 0.4, 0.6, 0.8)]
    edges = np.asarray([c if c is not None else np.inf for c in cuts])
    return np.searchsorted(edges, w, side="right").clip(0, 4), cuts


def totals(d: np.ndarray, state: dict[str, Any]) -> dict[str, Any]:
    pop = float(d.sum())
    served = float(state["served"].sum())
    mc = state["mean_cost"]
    ok = np.isfinite(mc) & (state["served"] > 0)
    return {
        "persons": pop, "served": served, "unserved": float(state["unserved"].sum()),
        "served_share": _ratio(served, pop),
        "mean_time_s": weighted_mean(mc[ok], state["served"][ok]),
        "rule_share": _ratio(float(state["rule"].sum()), pop),
    }


# --------------------------------------------------------------------------- data access
class EquityData:
    """Lazily loaded demand nodes + cached per-(run, solution) node states."""

    def __init__(self, thesis_root: Path, sites: Any, store: Any, explorer: Any = None):
        self.root = Path(thesis_root).resolve()
        self.sites = sites            # engine.ext_sites.SitesData: shared _tf path guard + mahalle geometry
        self.store = store            # engine.final_runs.FinalRunStore
        self.explorer = explorer      # engine.run_explorer.RunExplorer: _allocation_path
        self._lock = threading.RLock()
        self._nodes: dict[str, Any] | None = None
        self._cache: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()
        self._hash_ok: dict[tuple[str, int, int, str], bool] = {}
        self._run_info: dict[tuple[str, str], dict[str, Any]] = {}

    # ---------------------------------------------------------------- nodes
    def nodes(self) -> dict[str, Any]:
        if self._nodes is not None:
            return self._nodes
        with self._lock:
            if self._nodes is not None:
                return self._nodes
            import pandas as pd

            from engine.ext_sites import SitesUnavailable

            try:
                path = self.sites._tf("tf_demand_nodes.parquet")
            except SitesUnavailable as exc:
                raise EquityUnavailable(str(exc)) from exc
            frame = pd.read_parquet(path, columns=["node_id", "d_n", "w_n", "unit_id", "ilce_key", "n_units"])
            frame = frame.sort_values("node_id").reset_index(drop=True)
            unit_codes, units = pd.factorize(frame["unit_id"].astype(str))
            ilce_codes, ilces = pd.factorize(frame["ilce_key"].astype(str))
            d = frame["d_n"].to_numpy(np.float64)
            w = frame["w_n"].to_numpy(np.float64)
            q_codes, q_cuts = quintile_codes(w, d)
            self._nodes = {
                "ids": frame["node_id"].astype(str).to_numpy(), "d": d, "w": w,
                "unit_codes": unit_codes, "units": [str(u) for u in units],
                "ilce_codes": ilce_codes, "ilces": [str(u) for u in ilces],
                "q_codes": q_codes, "q_cuts": q_cuts,
                "multi_unit_nodes": int((frame["n_units"] > 1).sum()),
                "multi_unit_persons": float(frame.loc[frame["n_units"] > 1, "d_n"].sum()),
            }
            return self._nodes

    def inputs(self) -> list[str]:
        return ["03_data_repository/02_interim/thesis_final/tf_demand_nodes.parquet",
                "data/paper01/a01_fur_mahalle.parquet",
                "<final_run>/allocations/<solution>.parquet (SHA-256 doğrulandı)"]

    # ---------------------------------------------------------------- runs
    def run(self, run_id: str) -> Any:
        from engine.final_runs import FinalRunNotFound

        try:
            return self.store.get(run_id)
        except FinalRunNotFound as exc:
            raise EquityNotFound(f"Yayımlanmış koşu yok: {run_id}") from exc

    @staticmethod
    def solution(run: Any, solution_id: str) -> dict[str, Any]:
        for sol in run.contract["pareto_front"]["solutions"]:
            if sol["solution_id"] == solution_id:
                return sol
        raise EquityNotFound(f"Koşuda böyle bir çözüm yok: {solution_id}")

    def allocation_path(self, run: Any, sol: dict[str, Any]) -> Path | None:
        rel = (sol.get("assignment_summary") or {}).get("assignment_file")
        if not rel:
            return None
        if self.explorer is not None:
            found = self.explorer._allocation_path(run, sol)
            if found is not None:
                return found
        path = Path(str(rel))
        if not path.is_absolute():
            direct = self.root / path
            return direct if direct.is_file() else None
        if path.is_file():
            return path
        # absolute path written on another host: re-root at 06_analysis_outputs
        parts = [p for p in path.parts]
        for i, part in enumerate(parts):
            if part == "06_analysis_outputs":
                local = self.root.joinpath(*parts[i:])
                if local.is_file():
                    return local
                moved = self.root / "06_analysis_outputs" / "final_runs" / "_superseded" / Path(*parts[i + 2:]) if len(parts) > i + 2 else None
                return moved if moved is not None and moved.is_file() else None
        return None

    def _verified(self, path: Path, expected: str | None) -> bool:
        from engine.final_runs import sha256_of

        if not expected:
            return True
        stat = path.stat()
        key = (str(path), int(stat.st_mtime_ns), int(stat.st_size), expected)
        ok = self._hash_ok.get(key)
        if ok is None:
            ok = sha256_of(path) == expected
            self._hash_ok[key] = ok
        return ok

    def load_allocation(self, run: Any, solution_id: str) -> tuple[Any, dict[str, Any]]:
        sol = self.solution(run, solution_id)
        info = sol.get("assignment_summary") or {}
        path = self.allocation_path(run, sol)
        if path is None:
            raise EquityConflict(f"{solution_id} için tahsis dosyası yok. Yalnız tahsis dosyası yayımlanmış çözümler incelenebilir.")
        if not self._verified(path, info.get("sha256")):
            raise EquityConflict(f"{solution_id} tahsis dosyasının SHA-256 özeti sözleşmedekiyle eşleşmiyor; dosya kullanılmadı.")
        import pandas as pd

        frame = pd.read_parquet(path, columns=["demand_id", "facility_id", "flow", "cost"])
        try:
            rel = path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            rel = path.name
        return frame, {"path": rel, "sha256": info.get("sha256"), "sha256_verified": bool(info.get("sha256")),
                       "unserved_in_contract": _f(info.get("unserved_demand"))}

    def digest(self, run_id: str) -> str:
        """Published contract SHA-256 of a run; part of every cache key so a republish is never served stale."""
        return str(self.run(run_id).entry.get("contract_sha256") or "")

    def state(self, run_id: str, solution_id: str) -> dict[str, Any]:
        run = self.run(run_id)
        key = (run_id, str(run.entry.get("contract_sha256") or ""), solution_id)
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return hit
        frame, meta = self.load_allocation(run, solution_id)
        nodes = self.nodes()
        st = node_state(frame, nodes["ids"], nodes["d"])
        if st["join"]["rows_matched"] == 0 and st["join"]["rows"] > 0:
            raise EquityConflict("Tahsis dosyasındaki talep kimlikleri tf_demand_nodes düğümleriyle eşleşmiyor "
                                 f"(ör. {', '.join(st['join']['unmatched_examples'][:2])}). Bu koşu bina düzeyinde ya da "
                                 "başka bir talep kümesiyle çözülmüş; mahalle hakkaniyet özeti yalnız düğüm düzeyi koşular için kurulur.")
        st["file"] = meta
        with self._lock:
            self._cache[key] = st
            while len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
        return st

    def run_info(self, run: Any) -> dict[str, Any]:
        key = (run.run_id, str(run.entry.get("contract_sha256")))
        if key in self._run_info:
            return self._run_info[key]
        sols = run.contract["pareto_front"]["solutions"]
        with_path = [s for s in sols if (s.get("assignment_summary") or {}).get("assignment_file")]
        sq = next((s for s in sols if s["solution_id"] == STATUS_QUO_ID), None)
        level, reason = None, None
        if sq is None:
            reason = "status_quo_missing"
        elif self.allocation_path(run, sq) is None:
            reason = "status_quo_allocation_missing"
        else:
            import pandas as pd

            ids = pd.read_parquet(self.allocation_path(run, sq), columns=["demand_id"])["demand_id"].astype(str)
            node_ids = pd.Index(self.nodes()["ids"])
            rate = float((node_ids.get_indexer(ids.head(2000)) >= 0).mean()) if len(ids) else None
            level = "node" if rate and rate > 0.5 else "other"
            if level != "node":
                reason = "demand_ids_not_nodes"
        info = {"run_id": run.run_id, "title": run.contract.get("title"), "solutions": len(sols),
                "with_allocation": len(with_path), "status_quo": STATUS_QUO_ID if sq is not None else None,
                "demand_level": level, "supported": level == "node", "reason": reason,
                "research_result_ready": bool(run.contract.get("research_result_ready"))}
        self._run_info[key] = info
        return info

    def runs(self) -> list[dict[str, Any]]:
        out = []
        for row in self.store.summaries():
            if row.get("load_error"):
                continue
            try:
                info = self.run_info(self.store.get(row["run_id"]))
            except Exception as exc:  # noqa: BLE001 - one unreadable run must not hide the others
                info = {"run_id": row["run_id"], "supported": False, "reason": f"unreadable: {exc}", "with_allocation": 0}
            info["published_at"] = row.get("published_at")
            info["superseded"] = bool(row.get("superseded"))
            if info.get("with_allocation"):
                out.append(info)
        # supported assembled runs first, newest first within each group
        out.sort(key=lambda r: r["run_id"], reverse=True)
        out.sort(key=lambda r: (not r.get("supported"), "assembled" not in r["run_id"]))
        return out

    def solutions(self, run_id: str) -> dict[str, Any]:
        run = self.run(run_id)
        info = self.run_info(run)
        meta = [{"key": o["key"], "unit": o.get("unit"), "direction": o.get("direction")} for o in run.contract["objectives"]]
        rows, missing = [], 0
        for sol in run.contract["pareto_front"]["solutions"]:
            path = self.allocation_path(run, sol)
            if path is None:
                missing += 1
                continue
            rows.append({"solution_id": sol["solution_id"], "objectives": sol.get("objective_values") or {},
                         "n_selected": len(sol.get("selected_interventions") or []),
                         "feasible": bool(sol.get("feasible")), "status_quo": sol["solution_id"] == STATUS_QUO_ID})
        return {"run": info, "objectives": meta, "solutions": rows, "without_allocation": missing,
                "status_quo_id": STATUS_QUO_ID}

    # ---------------------------------------------------------------- payloads
    def _pair(self, run_id: str, solution_id: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        run = self.run(run_id)
        self.solution(run, solution_id)  # 404 before 409
        info = self.run_info(run)
        if info["status_quo"] is None:
            raise EquityConflict("Bu koşuda mevcut durum çözümü (S0000) yok; önce/sonra karşılaştırması kurulamaz.")
        before = self.state(run_id, STATUS_QUO_ID)
        after = self.state(run_id, solution_id)
        return before, after, info

    def summary(self, run_id: str, solution_id: str) -> dict[str, Any]:
        before, after, info = self._pair(run_id, solution_id)
        nodes = self.nodes()
        d, w = nodes["d"], nodes["w"]
        dist = {}
        for label, st in (("before", before), ("after", after)):
            ok = np.isfinite(st["mean_cost"]) & (st["served"] > 0)
            dist[label] = {"served_share": distribution(st["share"], d),
                           "access_time": distribution(st["mean_cost"][ok], st["served"][ok])}
        quint = aggregate(nodes["q_codes"], 5, d, w, before, after)
        total_gain = sum(q["newly_served"] for q in quint)
        total_net = sum(q["net_served"] for q in quint)
        total_pop = float(d.sum())
        cuts = [None] + list(nodes["q_cuts"]) + [None]
        for i, q in enumerate(quint):
            q["quintile"] = i + 1
            q["w_min"], q["w_max"] = cuts[i], cuts[i + 1]
            q["pop_share"] = _ratio(q["pop"], total_pop)
            q["share_of_newly_served"] = _ratio(q["newly_served"], total_gain)
            q["share_of_net_served"] = _ratio(q["net_served"], total_net) if total_net > 0 else None
        with np.errstate(invalid="ignore", divide="ignore"):
            d_share = np.where(d > 0, served_delta(before, after) / d, np.nan)
        districts = aggregate(nodes["ilce_codes"], len(nodes["ilces"]), d, w, before, after)
        for name, row in zip(nodes["ilces"], districts):
            row["ilce_key"] = name
            row["ilce_ad"] = _ilce_ad(name)
        mah = self.mahalle_rows(run_id, solution_id, before=before, after=after)
        counts = {k: sum(1 for m in mah if m["class"] == k) for k in ("gain", "none", "loss")}
        counts["no_data"] = sum(1 for m in mah if m["class"] is None)
        delta = served_delta(before, after)
        return {
            "run": info, "solution_id": solution_id, "status_quo_id": STATUS_QUO_ID,
            "totals": {"before": totals(d, before), "after": totals(d, after),
                       "newly_served": float(np.maximum(delta, 0).sum()), "lost_served": float(np.maximum(-delta, 0).sum()),
                       "net_served": float(delta.sum())},
            "distribution": dist,
            "quintiles": quint,
            "concentration_index": concentration_index(d_share, d, w),
            "districts": districts,
            "mahalle_classes": counts,
            "join": {"before": before["join"], "after": after["join"], "demand_nodes": int(len(d)),
                     "mahalle_units_with_nodes": len(nodes["units"]), "multi_unit_nodes": nodes["multi_unit_nodes"],
                     "multi_unit_persons": nodes["multi_unit_persons"]},
            "files": {"before": before["file"], "after": after["file"]},
            "params": {"rule_s": RULE_S, "tol_pp": TOL_PP, "tol_s": TOL_S, "atkinson_eps": list(ATKINSON_EPS),
                       "vulnerability_field": "tf_demand_nodes.w_n", "lorenz_points": LORENZ_POINTS},
        }

    def mahalle_rows(self, run_id: str, solution_id: str, before: dict[str, Any] | None = None,
                     after: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        if before is None or after is None:
            before, after, _ = self._pair(run_id, solution_id)
        nodes = self.nodes()
        rows = aggregate(nodes["unit_codes"], len(nodes["units"]), nodes["d"], nodes["w"], before, after)
        by_unit = {u: r for u, r in zip(nodes["units"], rows)}
        out = []
        for feat in self.sites.mahalle_fc()["features"]:
            props = feat["properties"]
            row = by_unit.get(str(props.get("unit_id")))
            base = {"unit_id": props.get("unit_id"), "ilce_key": props.get("ilce_key"), "mahalle_key": props.get("mahalle_key"),
                    "ilce_ad": _ilce_ad(props.get("ilce_key")), "mahalle_ad": _mahalle_ad(props.get("unit_id")),
                    "pop_total_census": _f(props.get("pop_total"))}
            if row is None:  # no demand node in this mahalle: every value is "Veri yok"
                row = {k: None for k in ("pop", "wpop", "served_before", "served_after", "share_before", "share_after",
                                         "d_share_pp", "time_before_s", "time_after_s", "d_time_s", "newly_served",
                                         "lost_served", "net_served", "rule_before", "rule_after", "class")}
            out.append({**base, **row})
        return out

    def mahalle_geojson(self, run_id: str, solution_id: str) -> dict[str, Any]:
        rows = {r["unit_id"]: r for r in self.mahalle_rows(run_id, solution_id)}
        feats = []
        for feat in self.sites.mahalle_fc()["features"]:
            props = rows.get(feat["properties"].get("unit_id")) or dict(feat["properties"])
            feats.append({"type": "Feature", "geometry": feat["geometry"], "properties": props})
        return {"type": "FeatureCollection", "features": feats}

    def compare(self, run_id: str, a: str, b: str) -> dict[str, Any]:
        sa, sb = self.summary(run_id, a), self.summary(run_id, b)
        ra = {r["unit_id"]: r for r in self.mahalle_rows(run_id, a)}
        rb = {r["unit_id"]: r for r in self.mahalle_rows(run_id, b)}

        def diff(x: Any, y: Any) -> float | None:
            return y - x if x is not None and y is not None else None

        mahalle = []
        for unit, x in ra.items():
            y = rb.get(unit) or {}
            mahalle.append({"unit_id": unit, "d_share_pp_a": x.get("d_share_pp"), "d_share_pp_b": y.get("d_share_pp"),
                            "d_time_s_a": x.get("d_time_s"), "d_time_s_b": y.get("d_time_s"),
                            "newly_a": x.get("newly_served"), "newly_b": y.get("newly_served"),
                            "class_a": x.get("class"), "class_b": y.get("class"),
                            "share_after_b_minus_a_pp": (diff(x.get("share_after"), y.get("share_after")) * 100.0)
                            if diff(x.get("share_after"), y.get("share_after")) is not None else None})

        def kpis(s: dict[str, Any]) -> dict[str, Any]:
            dist = s["distribution"]["after"]
            return {"solution_id": s["solution_id"], "totals": s["totals"], "mahalle_classes": s["mahalle_classes"],
                    "gini_share": dist["served_share"]["gini"], "gini_time": dist["access_time"]["gini"],
                    "theil_share": dist["served_share"]["theil_t"], "atkinson_share_05": dist["served_share"]["atkinson"]["0.5"],
                    "ratio_90_10_time": dist["access_time"]["ratio_90_10"], "concentration_index": s["concentration_index"],
                    "quintiles": [{"quintile": q["quintile"], "pop_share": q["pop_share"],
                                   "share_of_newly_served": q["share_of_newly_served"]} for q in s["quintiles"]]}

        return {"run": sa["run"], "a": kpis(sa), "b": kpis(sb), "status_quo": {"totals": sa["totals"]["before"],
                "gini_share": sa["distribution"]["before"]["served_share"]["gini"],
                "gini_time": sa["distribution"]["before"]["access_time"]["gini"]},
                "mahalle": mahalle, "params": sa["params"]}
