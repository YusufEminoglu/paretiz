"""Deterministic capacity-constrained allocation for one PARETİZ portfolio.

This is the common evaluator intended for both exact-reference and future
NSGA-II runs.  It receives a *selected* set of create/upgrade interventions;
it does not choose a portfolio.  Sparse OD input is authoritative: absent
pairs are unreachable and never receive a flow variable.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Mapping, Sequence


try:  # The local dashboard remains importable before scientific dependencies are installed.
    import numpy as np
    from scipy.optimize import linprog
    from scipy.sparse import lil_matrix

    SCIPY_LINPROG_AVAILABLE = True
except ImportError:  # pragma: no cover - deployment configuration.
    SCIPY_LINPROG_AVAILABLE = False


@dataclass(frozen=True)
class PortfolioDemand:
    id: str
    demand: float
    vulnerability: float = 1.0


@dataclass(frozen=True)
class ExistingFacility:
    """A fixed, currently available physical park facility."""

    facility_id: str
    capacity: float


@dataclass(frozen=True)
class PortfolioCandidate:
    """A selectable intervention linked to its physical receiving facility.

    For ``create``, ``facility_id`` is the newly created park identifier.  For
    ``upgrade``, it must identify an :class:`ExistingFacility`; capacity gain
    is added to that exact physical facility rather than creating a duplicate.
    """

    candidate_id: str
    kind: str  # create or upgrade
    facility_id: str
    capacity_gain: float
    cost_proxy: float
    # Explicit alternative/overlap group.  When absent, upgrades targeting the
    # same physical facility are still mutually exclusive by default.
    exclusive_group_id: str | None = None


@dataclass(frozen=True)
class SparseODCost:
    demand_id: str
    facility_id: str
    cost: float


@dataclass(frozen=True)
class PortfolioInstance:
    demands: tuple[PortfolioDemand, ...]
    existing_facilities: tuple[ExistingFacility, ...]
    candidates: tuple[PortfolioCandidate, ...]
    sparse_od: Sequence[SparseODCost] | Mapping[tuple[str, str], float]
    access_threshold: float | None = None


@dataclass(frozen=True)
class ConstraintAudit:
    name: str
    satisfied: bool
    value: float
    limit: float


@dataclass(frozen=True)
class PortfolioEvaluationResult:
    success: bool
    is_optimal: bool
    status: str
    status_code: int | None
    message: str
    stage1_status: str
    stage2_status: str | None
    selected_candidate_ids: tuple[str, ...]
    selected_upgrade_targets: Mapping[str, str]
    assignments: Mapping[tuple[str, str], float]
    unmet: Mapping[str, float]
    facility_capacities: Mapping[str, float]
    vulnerability_weighted_unmet: float | None  # U
    total_profile_network_cost: float | None  # C
    cvar_access_cost_p90: float | None = None  # R: upper-tail risk (CVaR at alpha=0.90)
    p90_access_cost: float | None = None  # VaR at alpha=0.90
    relative_proxy_cost: float = 0.0  # Q
    constraint_audit: Mapping[str, ConstraintAudit] = ()


def evaluate_portfolio(
    instance: PortfolioInstance,
    selected_candidate_ids: Sequence[str],
    *,
    time_limit_seconds: float | None = None,
) -> PortfolioEvaluationResult:
    """Allocate divisible demand for one candidate portfolio with HiGHS LP.

    The allocation is lexicographic: first minimize vulnerability-weighted
    unmet demand (``U``), then minimize total profile-specific network cost
    (``C``) among allocations that attain that minimum.  This preserves the
    explicit equity objective while avoiding an undocumented big-M trade-off.
    """
    od = _validate_and_normalise(instance, selected_candidate_ids)
    if not SCIPY_LINPROG_AVAILABLE:
        raise RuntimeError("SciPy optimize.linprog is required for portfolio evaluation.")
    if time_limit_seconds is not None and time_limit_seconds <= 0:
        raise ValueError("time_limit_seconds must be positive when supplied")

    selected = tuple(selected_candidate_ids)
    candidates = {candidate.candidate_id: candidate for candidate in instance.candidates}
    demand_by_id = {demand.id: demand for demand in instance.demands}
    capacities = _active_capacities(instance, selected, candidates)
    active_facilities = frozenset(capacities)
    pairs = tuple(
        (item.demand_id, item.facility_id)
        for item in od
        if item.facility_id in active_facilities
        and (instance.access_threshold is None or item.cost <= instance.access_threshold)
    )
    cost_by_pair = {(item.demand_id, item.facility_id): item.cost for item in od}
    assignment_index = {pair: index for index, pair in enumerate(pairs)}
    unmet_index = {demand.id: len(pairs) + index for index, demand in enumerate(instance.demands)}
    variable_count = len(pairs) + len(instance.demands)
    constraints, lower, upper = _constraints(instance, pairs, assignment_index, unmet_index, capacities)
    bounds = [(0.0, None)] * variable_count
    for demand in instance.demands:
        bounds[unmet_index[demand.id]] = (0.0, demand.demand)

    stage1_objective = np.zeros(variable_count, dtype=float)
    for demand in instance.demands:
        stage1_objective[unmet_index[demand.id]] = demand.vulnerability
    options: dict[str, float] = {}
    if time_limit_seconds is not None:
        options["time_limit"] = float(time_limit_seconds)
    stage1 = linprog(
        stage1_objective, A_ub=constraints, b_ub=upper, A_eq=None, b_eq=None,
        bounds=bounds, method="highs", options=options,
    )
    stage1_code = int(stage1.status) if getattr(stage1, "status", None) is not None else None
    if not bool(stage1.success) or stage1.x is None:
        return _unsolved_result(instance, selected, candidates, capacities, stage1, None)

    # Hold the proven stage-1 equity value exactly while optimizing access
    # cost.  This is lexicographic optimization, not an undocumented big-M
    # approximation.
    equity_floor = float(stage1.fun)
    stage2_objective = np.zeros(variable_count, dtype=float)
    for pair, index in assignment_index.items():
        stage2_objective[index] = cost_by_pair[pair]
    stage2 = linprog(
        stage2_objective, A_ub=constraints, b_ub=upper,
        A_eq=stage1_objective.reshape(1, -1), b_eq=np.array([equity_floor]),
        bounds=bounds, method="highs", options=options,
    )
    if not bool(stage2.success) or stage2.x is None:
        return _unsolved_result(instance, selected, candidates, capacities, stage1, stage2)

    solution = stage2.x
    assignments = {
        pair: _clean(float(solution[index]))
        for pair, index in assignment_index.items()
        if float(solution[index]) > 1e-8
    }
    unmet = {demand.id: _clean(float(solution[unmet_index[demand.id]])) for demand in instance.demands}
    weighted_unmet = sum(demand_by_id[demand_id].vulnerability * quantity for demand_id, quantity in unmet.items())
    access_cost = sum(cost_by_pair[pair] * amount for pair, amount in assignments.items())
    p90_var, p90_cvar = _calculate_cvar_and_p90(assignments, cost_by_pair, alpha=0.90)
    audit = _audit(instance, selected, candidates, assignments, unmet, capacities, pairs, cost_by_pair)
    stage2_code = int(stage2.status) if getattr(stage2, "status", None) is not None else None
    optimal = bool(stage1.success) and stage1_code == 0 and bool(stage2.success) and stage2_code == 0
    return PortfolioEvaluationResult(
        success=bool(stage1.success and stage2.success), is_optimal=optimal,
        status="optimal" if optimal else "solver_nonoptimal",
        status_code=stage2_code,
        message=f"stage1: {stage1.message}; stage2: {stage2.message}",
        stage1_status=_status_name(stage1_code), stage2_status=_status_name(stage2_code),
        selected_candidate_ids=selected,
        selected_upgrade_targets={candidate_id: candidates[candidate_id].facility_id for candidate_id in selected if candidates[candidate_id].kind == "upgrade"},
        assignments=assignments, unmet=unmet, facility_capacities=capacities,
        vulnerability_weighted_unmet=_clean(weighted_unmet),
        total_profile_network_cost=_clean(access_cost),
        cvar_access_cost_p90=p90_cvar,
        p90_access_cost=p90_var,
        relative_proxy_cost=_clean(sum(candidates[candidate_id].cost_proxy for candidate_id in selected)),
        constraint_audit=audit,
    )


def _calculate_cvar_and_p90(
    assignments: Mapping[tuple[str, str], float],
    cost_by_pair: Mapping[tuple[str, str], float],
    alpha: float = 0.90,
) -> tuple[float | None, float | None]:
    """Calculate weighted p90 (VaR_alpha) and upper-tail CVaR_alpha over served demand."""
    slices = [
        (float(cost_by_pair[pair]), float(amount))
        for pair, amount in assignments.items()
        if float(amount) > 1e-8 and pair in cost_by_pair
    ]
    if not slices:
        return None, None
    slices.sort(key=lambda item: item[0])
    total_served = sum(amount for _, amount in slices)
    if total_served <= 1e-8:
        return None, None

    threshold_weight = alpha * total_served
    cumulative = 0.0
    var_cost = slices[-1][0]
    tail_demand = 0.0
    tail_cost_sum = 0.0

    for cost, amount in slices:
        prev = cumulative
        cumulative += amount
        if prev < threshold_weight and cumulative >= threshold_weight:
            var_cost = cost

        if cumulative > threshold_weight:
            portion = min(amount, cumulative - threshold_weight)
            tail_demand += portion
            tail_cost_sum += portion * cost

    cvar = tail_cost_sum / tail_demand if tail_demand > 1e-8 else var_cost
    return _clean(round(var_cost, 4)), _clean(round(cvar, 4))


def _constraints(instance, pairs, assignment_index, unmet_index, capacities):
    rows = len(instance.demands) + len(capacities)
    matrix = lil_matrix((rows, len(pairs) + len(instance.demands)), dtype=float)
    upper = np.empty(rows, dtype=float)
    # Conservation equality is represented by paired <= rows to avoid a
    # second sparse matrix and to make the audit independent of solver form.
    # Here: -sum(assignments)-unmet <= -demand, plus capacity rows. The bound
    # on unmet and nonnegative assignments makes equality exact at feasibility.
    # A matching positive conservation row is appended below.
    matrix = lil_matrix((2 * len(instance.demands) + len(capacities), len(pairs) + len(instance.demands)), dtype=float)
    upper = np.empty(matrix.shape[0], dtype=float)
    row = 0
    for demand in instance.demands:
        for facility_id in capacities:
            index = assignment_index.get((demand.id, facility_id))
            if index is not None:
                matrix[row, index] = 1.0
                matrix[row + 1, index] = -1.0
        matrix[row, unmet_index[demand.id]] = 1.0
        matrix[row + 1, unmet_index[demand.id]] = -1.0
        upper[row] = demand.demand
        upper[row + 1] = -demand.demand
        row += 2
    for facility_id, capacity in capacities.items():
        for demand in instance.demands:
            index = assignment_index.get((demand.id, facility_id))
            if index is not None:
                matrix[row, index] = 1.0
        upper[row] = capacity
        row += 1
    return matrix.tocsr(), np.full(matrix.shape[0], -np.inf), upper


def _active_capacities(instance, selected, candidates):
    capacities = {facility.facility_id: float(facility.capacity) for facility in instance.existing_facilities}
    for candidate_id in selected:
        candidate = candidates[candidate_id]
        if candidate.kind == "create":
            capacities[candidate.facility_id] = candidate.capacity_gain
        else:
            capacities[candidate.facility_id] += candidate.capacity_gain
    return capacities


def _audit(instance, selected, candidates, assignments, unmet, capacities, pairs, cost_by_pair):
    tolerance = 1e-6
    conservation = max(
        abs(sum(amount for (demand_id, _), amount in assignments.items() if demand_id == demand.id) + unmet[demand.id] - demand.demand)
        for demand in instance.demands
    )
    overload = max(
        (sum(amount for (_, facility_id), amount in assignments.items() if facility_id == facility) - capacity)
        for facility, capacity in capacities.items()
    )
    allowed_pairs = set(pairs)
    invalid_flow = sum(amount for pair, amount in assignments.items() if pair not in allowed_pairs)
    threshold_flow = sum(
        amount for pair, amount in assignments.items()
        if instance.access_threshold is not None and cost_by_pair[pair] > instance.access_threshold
    )
    conflict_count = len(_selection_conflicts(selected, candidates))
    return {
        "demand_conservation": ConstraintAudit("demand_conservation", conservation <= tolerance, conservation, tolerance),
        "facility_capacity": ConstraintAudit("facility_capacity", overload <= tolerance, max(0.0, overload), tolerance),
        "unreachable_pair_flow": ConstraintAudit("unreachable_pair_flow", invalid_flow <= tolerance, invalid_flow, tolerance),
        "access_threshold_flow": ConstraintAudit("access_threshold_flow", threshold_flow <= tolerance, threshold_flow, tolerance),
        "intervention_exclusivity": ConstraintAudit("intervention_exclusivity", conflict_count == 0, float(conflict_count), 0.0),
    }


def _unsolved_result(instance, selected, candidates, capacities, stage1, stage2):
    stage1_code = int(stage1.status) if getattr(stage1, "status", None) is not None else None
    stage2_code = int(stage2.status) if stage2 is not None and getattr(stage2, "status", None) is not None else None
    messages = [f"stage1: {getattr(stage1, 'message', 'no message')}" ]
    if stage2 is not None:
        messages.append(f"stage2: {getattr(stage2, 'message', 'no message')}")
    return PortfolioEvaluationResult(
        success=False, is_optimal=False,
        status="stage1_" + _status_name(stage1_code) if stage2 is None else "stage2_" + _status_name(stage2_code),
        status_code=stage2_code if stage2 is not None else stage1_code,
        message="; ".join(messages), stage1_status=_status_name(stage1_code),
        stage2_status=None if stage2 is None else _status_name(stage2_code),
        selected_candidate_ids=selected,
        selected_upgrade_targets={candidate_id: candidates[candidate_id].facility_id for candidate_id in selected if candidates[candidate_id].kind == "upgrade"},
        assignments={}, unmet={}, facility_capacities=capacities,
        vulnerability_weighted_unmet=None, total_profile_network_cost=None,
        relative_proxy_cost=_clean(sum(candidates[candidate_id].cost_proxy for candidate_id in selected)),
        constraint_audit={},
    )


def _validate_and_normalise(instance: PortfolioInstance, selected_candidate_ids: Sequence[str]) -> tuple[SparseODCost, ...]:
    if not instance.demands or (not instance.existing_facilities and not instance.candidates):
        raise ValueError("at least one demand and one potential facility are required")
    demand_ids = [demand.id for demand in instance.demands]
    facility_ids = [facility.facility_id for facility in instance.existing_facilities]
    candidate_ids = [candidate.candidate_id for candidate in instance.candidates]
    _validate_ids(demand_ids, "demand")
    _validate_ids(facility_ids, "existing facility")
    _validate_ids(candidate_ids, "candidate")
    if len(set(selected_candidate_ids)) != len(selected_candidate_ids):
        raise ValueError("selected_candidate_ids must not contain duplicates")
    candidate_by_id = {candidate.candidate_id: candidate for candidate in instance.candidates}
    unknown_selected = set(selected_candidate_ids) - set(candidate_by_id)
    if unknown_selected:
        raise ValueError(f"unknown selected candidate ids: {sorted(unknown_selected)}")
    if instance.access_threshold is not None and (not isfinite(instance.access_threshold) or instance.access_threshold < 0):
        raise ValueError("access_threshold must be finite and non-negative")
    for demand in instance.demands:
        _nonnegative_finite(demand.demand, "demand")
        _nonnegative_finite(demand.vulnerability, "vulnerability")
    for facility in instance.existing_facilities:
        _nonnegative_finite(facility.capacity, "facility capacity")
    existing = set(facility_ids)
    create_facilities: set[str] = set()
    for candidate in instance.candidates:
        if candidate.kind not in {"create", "upgrade"}:
            raise ValueError("candidate kind must be create or upgrade")
        _nonnegative_finite(candidate.capacity_gain, "candidate capacity_gain")
        _nonnegative_finite(candidate.cost_proxy, "candidate cost_proxy")
        if candidate.exclusive_group_id is not None and (not isinstance(candidate.exclusive_group_id, str) or not candidate.exclusive_group_id.strip()):
            raise ValueError("exclusive_group_id must be a non-empty string when supplied")
        if candidate.kind == "upgrade" and candidate.facility_id not in existing:
            raise ValueError("upgrade facility_id must reference an existing facility")
        if candidate.kind == "create":
            if candidate.facility_id in existing or candidate.facility_id in create_facilities:
                raise ValueError("create facility_id must be unique and not an existing facility")
            create_facilities.add(candidate.facility_id)
    known_od_facilities = existing | create_facilities
    if isinstance(instance.sparse_od, Mapping):
        records = tuple(SparseODCost(demand_id, facility_id, cost) for (demand_id, facility_id), cost in instance.sparse_od.items())
    else:
        records = tuple(instance.sparse_od)
    seen: set[tuple[str, str]] = set()
    for item in records:
        if not isinstance(item, SparseODCost):
            raise ValueError("sparse_od sequence entries must be SparseODCost")
        pair = (item.demand_id, item.facility_id)
        if pair in seen:
            raise ValueError(f"duplicate sparse OD pair: {pair}")
        seen.add(pair)
        if item.demand_id not in set(demand_ids) or item.facility_id not in known_od_facilities:
            raise ValueError("sparse OD contains an unknown demand or physical facility id")
        _nonnegative_finite(item.cost, "sparse OD cost")
    conflicts = _selection_conflicts(tuple(selected_candidate_ids), candidate_by_id)
    if conflicts:
        raise ValueError("selected interventions violate mutual exclusion: " + "; ".join(conflicts))
    return records


def _selection_conflicts(selected_candidate_ids, candidate_by_id):
    """Return stable conflict descriptions for explicit or upgrade-default groups."""
    groups: dict[str, list[str]] = {}
    for candidate_id in selected_candidate_ids:
        candidate = candidate_by_id[candidate_id]
        group = candidate.exclusive_group_id
        if group is None and candidate.kind == "upgrade":
            group = "upgrade_physical_facility:" + candidate.facility_id
        if group is not None:
            groups.setdefault(group, []).append(candidate_id)
    return tuple(
        f"{group}={','.join(sorted(ids))}"
        for group, ids in sorted(groups.items()) if len(ids) > 1
    )


def _validate_ids(ids, label):
    if any(not isinstance(identifier, str) or not identifier for identifier in ids) or len(set(ids)) != len(ids):
        raise ValueError(f"{label} ids must be non-empty and unique")


def _nonnegative_finite(value, label):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(value) or value < 0:
        raise ValueError(f"{label} must be a finite non-negative number")


def _status_name(code):
    return {0: "optimal", 1: "limit_reached", 2: "infeasible", 3: "unbounded", 4: "solver_error"}.get(code, "unknown")


def _clean(value):
    return 0.0 if abs(value) < 1e-8 else value
