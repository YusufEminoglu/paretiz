"""Canonical in-memory problem instance and its validation.

Every adapter (Paper-01 inputs now, data-contract-v2 inputs later) must end in
:func:`build_instance`.  The evaluator, the exact references, the baselines and
NSGA-II only ever see a :class:`ProblemInstance`, so all of them share one data
contract and one set of QA rules (final_runner_spec section 2 and 6):

* OD costs must declare ``cost_source == "network"``; anything else (notably a
  Euclidean fallback) raises :class:`ContractError`.
* NaN / +-inf costs are *unreachable records*: they are counted in the QA log
  and never enter the model.  Negative costs are a data-QA failure and raise.
* Pairs above the pre-declared access threshold are not in ``A^(p,s)``; they are
  counted and dropped, never charged a fake cost.
* Zero-capacity candidates cannot change any allocation and only add cost, so
  they are dropped from the decision space (recorded).
* ``connect`` interventions are outside the decision space (spec section 1).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from typing import Any, Mapping, Sequence

import numpy as np

CANDIDATE_KINDS = ("create", "upgrade")
FACILITY_KINDS = ("existing", "create_site", "upgrade_site")
AUDIT_CLASSES = ("model_eligible", "conditional_review", "data_insufficient", "hard_exclusion")


class ContractError(ValueError):
    """Raised when inputs violate the data contract; never silently repaired."""


@dataclass(frozen=True)
class ProblemInstance:
    """Arrays describing one profile x scenario x candidate-pool problem.

    Index conventions: demand ``i`` in ``range(n_demand)``, facility ``j`` in
    ``range(n_facility)``, candidate ``k`` in ``range(n_candidate)``.  Candidate
    ``k`` adds ``cand_dk[k]`` capacity to facility ``cand_fac[k]`` when selected.
    A create site has zero base capacity, so the spec linking constraint
    ``a_ij <= d_i y_j`` is implied by the capacity row (proof in evaluator).
    An upgrade adds to the *same* physical facility; it never creates a twin.
    """

    name: str
    demand_ids: np.ndarray
    d: np.ndarray
    w: np.ndarray
    facility_ids: np.ndarray
    facility_kind: np.ndarray
    base_cap: np.ndarray
    cand_ids: np.ndarray
    cand_kind: np.ndarray
    cand_fac: np.ndarray
    cand_dk: np.ndarray
    cand_q: np.ndarray
    cand_audit: np.ndarray
    arc_i: np.ndarray
    arc_j: np.ndarray
    arc_c: np.ndarray
    budget: float
    access_threshold: float
    profile: str
    scenario: str
    cost_source: str = "network"
    meta: Mapping[str, Any] = field(default_factory=dict)
    qa: Mapping[str, Any] = field(default_factory=dict)

    @property
    def n_demand(self) -> int:
        return int(self.d.shape[0])

    @property
    def n_facility(self) -> int:
        return int(self.base_cap.shape[0])

    @property
    def n_candidate(self) -> int:
        return int(self.cand_dk.shape[0])

    @property
    def n_arc(self) -> int:
        return int(self.arc_c.shape[0])

    def capacities(self, y: np.ndarray) -> np.ndarray:
        y = np.asarray(y, dtype=bool)
        cap = self.base_cap.astype(float).copy()
        if self.n_candidate:
            np.add.at(cap, self.cand_fac[y], self.cand_dk[y])
        return cap

    def portfolio_cost(self, y: np.ndarray) -> float:
        import math
        return math.fsum((self.cand_q * np.asarray(y, dtype=float)).tolist())   # order-independent (Ek F)

    def content_hash(self) -> str:
        h = hashlib.sha256()
        for name in ("demand_ids", "facility_ids", "cand_ids"):
            h.update("\x1f".join(map(str, getattr(self, name).tolist())).encode("utf-8"))
        for name in ("d", "w", "base_cap", "cand_fac", "cand_dk", "cand_q", "arc_i", "arc_j", "arc_c"):
            arr = np.ascontiguousarray(getattr(self, name))
            h.update(name.encode())
            h.update(arr.astype(np.float64 if arr.dtype.kind == "f" else np.int64).tobytes())
        h.update(f"{self.budget!r}|{self.access_threshold!r}|{self.profile}|{self.scenario}|{self.cost_source}".encode())
        return h.hexdigest()

    def summary(self) -> dict:
        return {
            "name": self.name,
            "n_demand": self.n_demand,
            "n_facility": self.n_facility,
            "n_existing": int((self.facility_kind == "existing").sum()),
            "n_candidate": self.n_candidate,
            "n_create": int((self.cand_kind == "create").sum()),
            "n_upgrade": int((self.cand_kind == "upgrade").sum()),
            "n_arc": self.n_arc,
            "total_demand": float(self.d.sum()),
            "total_base_capacity": float(self.base_cap.sum()),
            "total_candidate_capacity": float(self.cand_dk.sum()),
            "total_candidate_cost": float(self.cand_q.sum()),
            "budget": float(self.budget),
            "access_threshold": float(self.access_threshold),
            "profile": self.profile,
            "scenario": self.scenario,
            "cost_source": self.cost_source,
            "instance_hash": self.content_hash(),
        }


def build_instance(
    *,
    name: str,
    demand_ids: Sequence[str],
    d: Sequence[float],
    w: Sequence[float],
    facility_ids: Sequence[str],
    facility_kind: Sequence[str],
    base_cap: Sequence[float],
    cand_ids: Sequence[str],
    cand_kind: Sequence[str],
    cand_facility_ids: Sequence[str],
    cand_dk: Sequence[float],
    cand_q: Sequence[float],
    cand_audit: Sequence[str] | None,
    od_demand_ids: Sequence[str],
    od_facility_ids: Sequence[str],
    od_cost: Sequence[float],
    budget: float,
    access_threshold: float,
    profile: str,
    scenario: str,
    cost_source: str,
    allowed_audit: Sequence[str] = ("model_eligible",),
    meta: Mapping[str, Any] | None = None,
    demand_data_ok: Sequence[bool] | None = None,
) -> ProblemInstance:
    """Validate raw tables and return a :class:`ProblemInstance`.

    ``allowed_audit`` is the candidate filter: ``model_eligible`` by default;
    ``conditional_review`` only when a scenario flag explicitly adds it.
    ``data_insufficient`` and ``hard_exclusion`` can never enter.
    """
    qa: dict[str, Any] = {}
    if cost_source != "network":
        raise ContractError(f"cost_source must be 'network' (got {cost_source!r}); no Euclidean fallback")
    for bad in ("data_insufficient", "hard_exclusion"):
        if bad in allowed_audit:
            raise ContractError(f"audit class {bad!r} can never enter the main runner")
    if not np.isfinite(access_threshold) or access_threshold <= 0:
        raise ContractError("access_threshold must be a positive finite number")
    if not np.isfinite(budget) or budget < 0:
        raise ContractError("budget must be finite and non-negative")

    demand_ids = np.asarray(demand_ids, dtype=object)
    d = np.asarray(d, dtype=float)
    w = np.asarray(w, dtype=float)
    if not (len(demand_ids) == len(d) == len(w)):
        raise ContractError("demand arrays differ in length")
    if len(set(demand_ids.tolist())) != len(demand_ids):
        raise ContractError("demand ids are not unique")
    if not np.all(np.isfinite(d)) or not np.all(np.isfinite(w)):
        raise ContractError("demand or vulnerability contains NaN/inf")
    if np.any(d < 0) or np.any(w < 0):
        raise ContractError("negative demand or vulnerability")
    # Unmet-demand rule: a node whose routing failed for *data* reasons
    # (demand_data_ok == False: no geometry / snap / attribute) is "veri yok" and
    # excluded from every objective (recorded); a node that was routed but has
    # no pair within the threshold is genuinely unreachable and stays in the
    # model, where it counts fully in U.
    data_ok = np.ones(len(d), dtype=bool) if demand_data_ok is None else np.asarray(demand_data_ok, dtype=bool)
    if len(data_ok) != len(d):
        raise ContractError("demand_data_ok length differs from demand")
    qa["demand_no_data_excluded"] = int((~data_ok).sum())
    qa["demand_no_data_excluded_total"] = float(d[~data_ok].sum())
    keep_d = (d > 0) & data_ok
    qa["demand_zero_dropped"] = int(((d <= 0) & data_ok).sum())
    demand_ids, d, w = demand_ids[keep_d], d[keep_d], w[keep_d]

    facility_ids = np.asarray(facility_ids, dtype=object)
    facility_kind = np.asarray(facility_kind, dtype=object)
    base_cap = np.asarray(base_cap, dtype=float)
    if len(set(facility_ids.tolist())) != len(facility_ids):
        raise ContractError("facility ids are not unique")
    if not set(facility_kind.tolist()) <= set(FACILITY_KINDS):
        raise ContractError(f"facility kinds must be in {FACILITY_KINDS}")
    if not np.all(np.isfinite(base_cap)) or np.any(base_cap < 0):
        raise ContractError("facility capacity must be finite and non-negative")
    if np.any(base_cap[facility_kind == "create_site"] != 0):
        raise ContractError("create sites must have zero base capacity")
    fac_index = {fid: j for j, fid in enumerate(facility_ids.tolist())}

    cand_ids = np.asarray(cand_ids, dtype=object)
    cand_kind = np.asarray(cand_kind, dtype=object)
    cand_dk = np.asarray(cand_dk, dtype=float)
    cand_q = np.asarray(cand_q, dtype=float)
    cand_audit = np.asarray(cand_audit if cand_audit is not None else ["model_eligible"] * len(cand_ids), dtype=object)
    if "connect" in set(cand_kind.tolist()):
        raise ContractError("'connect' candidates are outside the decision space (spec section 1)")
    if not set(cand_kind.tolist()) <= set(CANDIDATE_KINDS):
        raise ContractError(f"candidate kinds must be in {CANDIDATE_KINDS}")
    if not set(cand_audit.tolist()) <= set(AUDIT_CLASSES):
        raise ContractError(f"candidate audit classes must be in {AUDIT_CLASSES}")
    if len(set(cand_ids.tolist())) != len(cand_ids):
        raise ContractError("candidate ids are not unique")
    if not np.all(np.isfinite(cand_dk)) or np.any(cand_dk < 0) or not np.all(np.isfinite(cand_q)) or np.any(cand_q < 0):
        raise ContractError("candidate capacity gain and cost must be finite and non-negative")
    try:
        cand_fac = np.asarray([fac_index[f] for f in cand_facility_ids], dtype=np.int64)
    except KeyError as exc:
        raise ContractError(f"candidate refers to unknown facility {exc}") from None
    for k, (kind, j) in enumerate(zip(cand_kind, cand_fac)):
        expect = "create_site" if kind == "create" else "upgrade_site"
        if facility_kind[j] not in (expect, "existing") or (kind == "create" and facility_kind[j] != "create_site"):
            raise ContractError(f"candidate {cand_ids[k]} ({kind}) targets facility of kind {facility_kind[j]}")
    create_targets = cand_fac[cand_kind == "create"]
    if len(np.unique(create_targets)) != len(create_targets):
        raise ContractError("a create site may be activated by exactly one create candidate")
    keep_c = np.isin(cand_audit, list(allowed_audit))
    qa["candidates_excluded_by_audit_filter"] = int((~keep_c).sum())
    zero = cand_dk <= 0
    qa["candidates_zero_capacity_gain_dropped"] = int((keep_c & zero).sum())
    keep_c &= ~zero
    cand_ids, cand_kind, cand_fac, cand_dk, cand_q, cand_audit = (
        cand_ids[keep_c], cand_kind[keep_c], cand_fac[keep_c], cand_dk[keep_c], cand_q[keep_c], cand_audit[keep_c]
    )

    # Facilities that can never hold capacity are removed (no arcs can carry flow).
    potential = base_cap.copy()
    np.add.at(potential, cand_fac, cand_dk)
    keep_f = potential > 0
    qa["facilities_never_capacitated_dropped"] = int((~keep_f).sum())
    new_index = -np.ones(len(facility_ids), dtype=np.int64)
    new_index[keep_f] = np.arange(int(keep_f.sum()))
    facility_ids, facility_kind, base_cap = facility_ids[keep_f], facility_kind[keep_f], base_cap[keep_f]
    cand_fac = new_index[cand_fac]
    fac_index = {fid: j for j, fid in enumerate(facility_ids.tolist())}

    # --- OD pairs ---------------------------------------------------------
    od_cost = np.asarray(od_cost, dtype=float)
    od_d = np.asarray(od_demand_ids, dtype=object)
    od_f = np.asarray(od_facility_ids, dtype=object)
    if not (len(od_cost) == len(od_d) == len(od_f)):
        raise ContractError("OD arrays differ in length")
    nonfinite = ~np.isfinite(od_cost)
    qa["od_nonfinite_recorded_unreachable"] = int(nonfinite.sum())
    if np.any(od_cost[~nonfinite] < 0):
        raise ContractError(f"{int((od_cost[~nonfinite] < 0).sum())} negative OD costs: data-QA failure")
    over = (~nonfinite) & (od_cost > access_threshold)
    qa["od_over_threshold_dropped"] = int(over.sum())
    dem_index = {did: i for i, did in enumerate(demand_ids.tolist())}
    ai = np.fromiter((dem_index.get(x, -1) for x in od_d), dtype=np.int64, count=len(od_d))
    aj = np.fromiter((fac_index.get(x, -1) for x in od_f), dtype=np.int64, count=len(od_f))
    usable = (~nonfinite) & (~over) & (ai >= 0) & (aj >= 0)
    qa["od_unknown_or_inactive_endpoint_dropped"] = int(((~nonfinite) & (~over) & ~((ai >= 0) & (aj >= 0))).sum())
    ai, aj, ac = ai[usable], aj[usable], od_cost[usable]
    # Duplicate (i, j): keep the cheapest (a shortest path is a minimum).
    order = np.lexsort((ac, aj, ai))
    ai, aj, ac = ai[order], aj[order], ac[order]
    first = np.ones(len(ai), dtype=bool)
    if len(ai) > 1:
        first[1:] = (ai[1:] != ai[:-1]) | (aj[1:] != aj[:-1])
    qa["od_duplicate_pairs_collapsed"] = int((~first).sum())
    ai, aj, ac = ai[first], aj[first], ac[first]
    qa["demand_without_any_accessible_pair"] = int(len(d) - len(np.unique(ai)))

    return ProblemInstance(
        name=name, demand_ids=demand_ids, d=d, w=w,
        facility_ids=facility_ids, facility_kind=facility_kind, base_cap=base_cap,
        cand_ids=cand_ids, cand_kind=cand_kind, cand_fac=cand_fac, cand_dk=cand_dk, cand_q=cand_q,
        cand_audit=cand_audit, arc_i=ai, arc_j=aj, arc_c=ac,
        budget=float(budget), access_threshold=float(access_threshold),
        profile=profile, scenario=scenario, cost_source=cost_source,
        meta=dict(meta or {}) | {"candidate_filter": list(allowed_audit)}, qa=qa,
    )


QUANT_DEFAULT = {"demand_res": 0.01, "weight_res": 0.001, "cost_res": 0.1}


def quantize_instance(inst: ProblemInstance, *, demand_res: float = 0.01, weight_res: float = 0.001,
                      cost_res: float = 0.1) -> ProblemInstance:
    """Put demand/capacity, vulnerability weights and costs on fixed grids.

    Integer network-flow solvers need integral data; to keep *one* policy, the
    grid is applied to the instance itself, so the LP engine, the network-flow
    engine and every MILP reference solve the identical problem.  Resolutions
    (0.01 person, 0.001 weight, 0.1 s) are far below the precision of the
    underlying estimates; the maximum changes are recorded in ``qa``.
    """
    def q(x, r):
        return np.round(np.asarray(x, float) / r) * r

    d, w, c = q(inst.d, demand_res), q(inst.w, weight_res), q(inst.arc_c, cost_res)
    w_floored = int(((w <= 0) & (inst.w > 0)).sum())
    w = np.where((w <= 0) & (inst.w > 0), weight_res, w)  # a positive weight never rounds to zero
    K, dk = q(inst.base_cap, demand_res), q(inst.cand_dk, demand_res)
    keep_d = d > 0
    dropped_total = float(inst.d[~keep_d].sum())
    if not np.all(keep_d):
        # nodes below half a grid unit are dropped (recorded), never inflated
        arc_keep = keep_d[inst.arc_i]
        new_i = -np.ones(inst.n_demand, dtype=np.int64)
        new_i[keep_d] = np.arange(int(keep_d.sum()))
        from dataclasses import replace as _r
        inst = _r(inst, demand_ids=inst.demand_ids[keep_d], d=inst.d[keep_d], w=inst.w[keep_d],
                  arc_i=new_i[inst.arc_i[arc_keep]], arc_j=inst.arc_j[arc_keep], arc_c=inst.arc_c[arc_keep])
        d, w, c = d[keep_d], w[keep_d], c[arc_keep]
    if np.any(c > inst.access_threshold + 1e-9):
        raise ContractError("access threshold must lie on the cost grid")
    qa = dict(inst.qa) | {
        "quantization_max_abs_change": {
            "d": float(np.abs(d - inst.d).max(initial=0)), "w": float(np.abs(w - inst.w).max(initial=0)),
            "c": float(np.abs(c - inst.arc_c).max(initial=0)), "base_cap": float(np.abs(K - inst.base_cap).max(initial=0)),
            "cand_dk": float(np.abs(dk - inst.cand_dk).max(initial=0))},
        "quantization_total_demand_change": float(d.sum() - inst.d.sum()),
        "quantization_demand_nodes_below_half_grid_dropped": int((~keep_d).sum()),
        "quantization_positive_weights_floored_to_resolution": w_floored,
        "quantization_demand_dropped_total": dropped_total,
    }
    from dataclasses import replace
    return replace(inst, d=d, w=w, arc_c=c, base_cap=K, cand_dk=dk, qa=qa,
                   meta=dict(inst.meta) | {"quantization": {"demand_res": demand_res, "weight_res": weight_res,
                                                            "cost_res": cost_res}})


def rounding_bound_U(raw: ProblemInstance, q: ProblemInstance) -> float:
    """Valid bound on |U*(y; rounded) - U*(y; raw)| for every portfolio y (decision A8).

    U* is the optimal value of the stage-1 LP; it is Lipschitz in its data:
    changing d_i moves it by at most w_i |dd_i|, changing a capacity by at most
    w_max |dK|, changing w_i by at most d_i |dw_i| (u_i <= d_i).  Requires the
    same demand/facility/candidate index sets (no dropped nodes).  There is no
    analogous bound for C-bar or R: rounding can switch the lexicographic face,
    so those are checked empirically."""
    if raw.n_demand != q.n_demand or raw.n_candidate != q.n_candidate:
        raise ValueError("instances must share index sets")
    wmax = float(max(raw.w.max(initial=0), q.w.max(initial=0)))
    return float(np.dot(np.maximum(raw.w, q.w), np.abs(q.d - raw.d)) + np.dot(np.maximum(raw.d, q.d), np.abs(q.w - raw.w))
                 + wmax * (np.abs(q.base_cap - raw.base_cap).sum() + np.abs(q.cand_dk - raw.cand_dk).sum()))


def aggregate_demand(inst: ProblemInstance, group_of_demand: np.ndarray, connector_cost: np.ndarray,
                     *, label: str) -> tuple[ProblemInstance, dict]:
    """Aggregated-demand instance (spec: 'explicitly recorded aggregated node level').

    ``group_of_demand[i]`` is the aggregation key (e.g. network snap node x
    vulnerability class) and ``connector_cost[i]`` the building-specific part
    of every OD cost (A07 decomposition c_ij = g_{n(i)j} + conn_i).  The group
    cost is g + demand-weighted mean connector; a group arc is kept when that
    cost <= threshold.  This is an *approximation* (connector heterogeneity and
    threshold edges inside a group); it is used for search only and every
    reported portfolio is re-evaluated on the building-level instance.
    """
    import pandas as pd

    g = np.asarray(group_of_demand)
    conn = np.asarray(connector_cost, float)
    keys, gid = np.unique(g, return_inverse=True)
    G = len(keys)
    dsum = np.bincount(gid, weights=inst.d, minlength=G)
    wmean = np.bincount(gid, weights=inst.d * inst.w, minlength=G) / dsum
    connm = np.bincount(gid, weights=inst.d * conn, minlength=G) / dsum
    gnode = inst.arc_c - conn[inst.arc_i]
    df = pd.DataFrame({"g": gid[inst.arc_i], "j": inst.arc_j, "gn": gnode})
    agg = df.groupby(["g", "j"])["gn"].agg(["min", "max"]).reset_index()
    spread = float((agg["max"] - agg["min"]).max()) if len(agg) else 0.0
    cost = agg["min"].to_numpy() + connm[agg["g"].to_numpy()]
    keep = cost <= inst.access_threshold
    from dataclasses import replace
    agg_inst = replace(
        inst, name=f"{inst.name}__agg_{label}", demand_ids=np.array([f"grp:{k}" for k in keys], dtype=object),
        d=dsum, w=wmean, arc_i=agg["g"].to_numpy()[keep].astype(np.int64),
        arc_j=agg["j"].to_numpy()[keep].astype(np.int64), arc_c=cost[keep],
        meta=dict(inst.meta) | {"aggregation": {"label": label, "groups": int(G),
                                                "source_instance_hash": inst.content_hash()}},
    )
    info = {"groups": int(G), "arcs": int(keep.sum()), "arcs_dropped_mean_connector_over_threshold": int((~keep).sum()),
            "max_network_part_spread_within_group": spread}
    return agg_inst, info


def subset_instance(inst: ProblemInstance, demand_mask: np.ndarray, cand_mask: np.ndarray,
                    *, name: str, budget: float | None = None, facility_mask: np.ndarray | None = None,
                    meta: Mapping[str, Any] | None = None) -> ProblemInstance:
    """Reduced instance on a subset of demand nodes and candidates (exact restriction).

    Existing facilities are kept when ``facility_mask`` is None and they have at
    least one arc to the kept demand; candidate sites are kept iff selected by
    ``cand_mask``.  Costs and capacities are copied unchanged -- nothing is
    re-estimated, so the reduced instance is a genuine sub-problem.
    """
    demand_mask = np.asarray(demand_mask, dtype=bool)
    cand_mask = np.asarray(cand_mask, dtype=bool)
    arc_keep = demand_mask[inst.arc_i]
    kept_cand_fac = set(inst.cand_fac[cand_mask].tolist())
    if facility_mask is None:
        touched = np.zeros(inst.n_facility, dtype=bool)
        touched[inst.arc_j[arc_keep]] = True
        facility_mask = touched & ((inst.facility_kind == "existing") | np.isin(np.arange(inst.n_facility), list(kept_cand_fac)))
        # upgrade sites are physical parks: keep their base capacity only when kept as candidate target
        facility_mask &= ~((inst.facility_kind != "existing") & ~np.isin(np.arange(inst.n_facility), list(kept_cand_fac)))
    facility_mask = np.asarray(facility_mask, dtype=bool)
    for j in kept_cand_fac:
        facility_mask[j] = True
    arc_keep &= facility_mask[inst.arc_j]
    new_d = -np.ones(inst.n_demand, dtype=np.int64)
    new_d[demand_mask] = np.arange(int(demand_mask.sum()))
    new_f = -np.ones(inst.n_facility, dtype=np.int64)
    new_f[facility_mask] = np.arange(int(facility_mask.sum()))
    return ProblemInstance(
        name=name,
        demand_ids=inst.demand_ids[demand_mask], d=inst.d[demand_mask], w=inst.w[demand_mask],
        facility_ids=inst.facility_ids[facility_mask], facility_kind=inst.facility_kind[facility_mask],
        base_cap=inst.base_cap[facility_mask],
        cand_ids=inst.cand_ids[cand_mask], cand_kind=inst.cand_kind[cand_mask],
        cand_fac=new_f[inst.cand_fac[cand_mask]], cand_dk=inst.cand_dk[cand_mask], cand_q=inst.cand_q[cand_mask],
        cand_audit=inst.cand_audit[cand_mask],
        arc_i=new_d[inst.arc_i[arc_keep]], arc_j=new_f[inst.arc_j[arc_keep]], arc_c=inst.arc_c[arc_keep],
        budget=float(inst.budget if budget is None else budget), access_threshold=inst.access_threshold,
        profile=inst.profile, scenario=inst.scenario, cost_source=inst.cost_source,
        meta=dict(inst.meta) | dict(meta or {}) | {"parent_instance_hash": inst.content_hash()},
        qa=dict(inst.qa),
    )
