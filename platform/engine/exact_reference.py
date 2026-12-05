"""Small, auditable exact reference models for PARETİZ.

This module deliberately targets reduced instances only.  It is the exact
benchmark for future heuristic runs, not a FUR-scale runner and not a source
of thesis findings by itself.  Assignments are continuous quantities of demand
(rather than indivisible people), while ``create`` and ``upgrade`` decisions
are binary.  ``upgrade`` capacity is incremental capacity made available when
the corresponding intervention is selected.

The formulation is:

* every demand is either assigned to an accessible facility or recorded unmet;
* each fixed facility has a fixed capacity, and each candidate has capacity
  only when its binary selection variable is one;
* candidate costs obey the scenario budget;
* an optional epsilon can cap vulnerability-weighted unmet demand.

Costs must be profile-specific network costs supplied by the caller.  Missing,
infinite, negative, and above-threshold OD costs are treated as inaccessible;
this module never substitutes Euclidean distance.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable, Mapping


try:  # Keep the platform importable when optional scientific dependencies are absent.
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import lil_matrix

    SCIPY_MILP_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised by deployments without SciPy.
    SCIPY_MILP_AVAILABLE = False


@dataclass(frozen=True)
class DemandPoint:
    """Demand amount and non-negative vulnerability weight for one origin."""

    id: str
    demand: float
    vulnerability: float = 1.0


@dataclass(frozen=True)
class Facility:
    """A fixed facility or a binary ``create``/``upgrade`` intervention."""

    id: str
    capacity: float
    kind: str = "fixed"  # fixed, create, or upgrade
    selection_cost: float = 0.0


@dataclass(frozen=True)
class ExactReferenceInstance:
    """All numerical inputs for one reduced, profile-specific MIP instance.

    ``access_costs`` is keyed by ``(demand_id, facility_id)``.  It may omit
    unreachable pairs.  ``max_access_cost`` is in the same units as those
    costs (normally profile-aware walking seconds).
    """

    demands: tuple[DemandPoint, ...]
    facilities: tuple[Facility, ...]
    access_costs: Mapping[tuple[str, str], float]
    budget: float
    max_access_cost: float | None = None
    unmet_weight: float = 1.0
    access_weight: float = 1.0
    equity_epsilon: float | None = None


@dataclass(frozen=True)
class ExactReferenceResult:
    """A solver result with evidence; ``is_optimal`` is never inferred."""

    success: bool
    is_optimal: bool
    status: str
    status_code: int | None
    message: str
    objective_value: float | None
    mip_gap: float | None
    mip_dual_bound: float | None
    mip_node_count: int | None
    selected_facilities: tuple[str, ...]
    assignments: Mapping[tuple[str, str], float]
    unmet: Mapping[str, float]
    total_access_cost: float | None
    vulnerability_weighted_unmet: float | None
    total_selection_cost: float | None
    cvar_access_cost_p90: float | None = None
    p90_access_cost: float | None = None
    policy: str = "weighted_scalar"


def solve_exact_reference(
    instance: ExactReferenceInstance,
    *,
    time_limit_seconds: float | None = None,
    relative_mip_gap: float | None = None,
) -> ExactReferenceResult:
    """Solve one reduced capacity-constrained location--allocation instance.

    A result can contain an incumbent after a time limit; it is marked optimal
    *only* when HiGHS reports the proven-optimal status code (0).  Validation
    failures raise :class:`ValueError`; a missing SciPy MILP backend raises
    :class:`RuntimeError` rather than silently returning a pseudo-solution.
    """
    _validate_instance(instance)
    if not SCIPY_MILP_AVAILABLE:
        raise RuntimeError("SciPy optimize.milp is required for exact reference solves.")
    if time_limit_seconds is not None and time_limit_seconds <= 0:
        raise ValueError("time_limit_seconds must be positive when supplied")
    if relative_mip_gap is not None and relative_mip_gap < 0:
        raise ValueError("relative_mip_gap must be non-negative when supplied")

    demand_by_id = {point.id: point for point in instance.demands}
    facility_by_id = {facility.id: facility for facility in instance.facilities}
    pairs = tuple(
        (demand.id, facility.id)
        for demand in instance.demands
        for facility in instance.facilities
        if _is_accessible(instance.access_costs.get((demand.id, facility.id)), instance.max_access_cost)
    )
    assignment_index = {pair: index for index, pair in enumerate(pairs)}
    unmet_index = {demand.id: len(pairs) + index for index, demand in enumerate(instance.demands)}
    candidate_facilities = tuple(f for f in instance.facilities if f.kind != "fixed")
    selection_index = {
        facility.id: len(pairs) + len(instance.demands) + index
        for index, facility in enumerate(candidate_facilities)
    }
    size = len(pairs) + len(instance.demands) + len(candidate_facilities)

    objective = np.zeros(size, dtype=float)
    for pair, index in assignment_index.items():
        objective[index] = instance.access_weight * float(instance.access_costs[pair])
    for demand in instance.demands:
        objective[unmet_index[demand.id]] = instance.unmet_weight * demand.vulnerability

    lower_bounds = np.zeros(size, dtype=float)
    upper_bounds = np.full(size, np.inf, dtype=float)
    integrality = np.zeros(size, dtype=int)
    for demand in instance.demands:
        upper_bounds[unmet_index[demand.id]] = demand.demand
    for facility in candidate_facilities:
        upper_bounds[selection_index[facility.id]] = 1.0
        integrality[selection_index[facility.id]] = 1

    rows: list[tuple[dict[int, float], float, float]] = []
    # Demand conservation: assigned demand plus unmet demand equals total demand.
    for demand in instance.demands:
        row = {unmet_index[demand.id]: 1.0}
        for facility in instance.facilities:
            index = assignment_index.get((demand.id, facility.id))
            if index is not None:
                row[index] = 1.0
        rows.append((row, demand.demand, demand.demand))
    # Facility capacities. Candidate capacity is activated by its binary choice.
    for facility in instance.facilities:
        row: dict[int, float] = {}
        for demand in instance.demands:
            index = assignment_index.get((demand.id, facility.id))
            if index is not None:
                row[index] = 1.0
        if facility.kind == "fixed":
            rows.append((row, -np.inf, facility.capacity))
        else:
            row[selection_index[facility.id]] = -facility.capacity
            rows.append((row, -np.inf, 0.0))
            # Explicit linking remains necessary when a candidate has zero capacity.
            for demand in instance.demands:
                index = assignment_index.get((demand.id, facility.id))
                if index is not None:
                    rows.append(({index: 1.0, selection_index[facility.id]: -demand.demand}, -np.inf, 0.0))
    # Budget is an epsilon constraint for a cost--service trade-off frontier.
    budget_row = {selection_index[f.id]: f.selection_cost for f in candidate_facilities}
    rows.append((budget_row, -np.inf, instance.budget))
    # Equity is an optional epsilon constraint, not a hidden objective weight.
    if instance.equity_epsilon is not None:
        equity_row = {unmet_index[d.id]: d.vulnerability for d in instance.demands}
        rows.append((equity_row, -np.inf, instance.equity_epsilon))

    matrix = lil_matrix((len(rows), size), dtype=float)
    lower = np.empty(len(rows), dtype=float)
    upper = np.empty(len(rows), dtype=float)
    for row_index, (coefficients, low, high) in enumerate(rows):
        for column, coefficient in coefficients.items():
            matrix[row_index, column] = coefficient
        lower[row_index] = low
        upper[row_index] = high

    options: dict[str, float] = {}
    if time_limit_seconds is not None:
        options["time_limit"] = float(time_limit_seconds)
    if relative_mip_gap is not None:
        options["mip_rel_gap"] = float(relative_mip_gap)
    raw = milp(
        c=objective,
        integrality=integrality,
        bounds=Bounds(lower_bounds, upper_bounds),
        constraints=LinearConstraint(matrix.tocsr(), lower, upper),
        options=options,
    )
    status_code = int(raw.status) if getattr(raw, "status", None) is not None else None
    success = bool(getattr(raw, "success", False))
    is_optimal = success and status_code == 0
    solution = getattr(raw, "x", None)
    if solution is None:
        return ExactReferenceResult(
            success=success,
            is_optimal=is_optimal,
            status=_status_name(status_code),
            status_code=status_code,
            message=str(getattr(raw, "message", "No solver message.")),
            objective_value=None,
            mip_gap=_finite_or_none(getattr(raw, "mip_gap", None)),
            mip_dual_bound=_finite_or_none(getattr(raw, "mip_dual_bound", None)),
            mip_node_count=_int_or_none(getattr(raw, "mip_node_count", None)),
            selected_facilities=(), assignments={}, unmet={}, total_access_cost=None,
            vulnerability_weighted_unmet=None, total_selection_cost=None,
        )

    assignments = {
        pair: _clean(float(solution[index]))
        for pair, index in assignment_index.items()
        if float(solution[index]) > 1e-8
    }
    unmet = {demand.id: _clean(float(solution[unmet_index[demand.id]])) for demand in instance.demands}
    selected = tuple(
        facility.id for facility in candidate_facilities
        if float(solution[selection_index[facility.id]]) >= 0.5
    )
    total_access_cost = sum(float(instance.access_costs[pair]) * quantity for pair, quantity in assignments.items())
    weighted_unmet = sum(demand_by_id[demand_id].vulnerability * quantity for demand_id, quantity in unmet.items())
    selected_cost = sum(facility_by_id[facility_id].selection_cost for facility_id in selected)
    cvar_p90, var_p90 = _calculate_cvar_and_p90(assignments, instance.access_costs)
    return ExactReferenceResult(
        success=success, is_optimal=is_optimal, status=_status_name(status_code), status_code=status_code,
        message=str(getattr(raw, "message", "No solver message.")),
        objective_value=_finite_or_none(getattr(raw, "fun", None)),
        mip_gap=_finite_or_none(getattr(raw, "mip_gap", None)),
        mip_dual_bound=_finite_or_none(getattr(raw, "mip_dual_bound", None)),
        mip_node_count=_int_or_none(getattr(raw, "mip_node_count", None)),
        selected_facilities=selected, assignments=assignments, unmet=unmet,
        total_access_cost=_clean(total_access_cost), vulnerability_weighted_unmet=_clean(weighted_unmet),
        total_selection_cost=_clean(selected_cost),
        cvar_access_cost_p90=cvar_p90,
        p90_access_cost=var_p90,
        policy="weighted_scalar",
    )


def solve_lexicographic_exact_reference(
    instance: ExactReferenceInstance,
    *,
    time_limit_seconds: float | None = None,
    relative_mip_gap: float | None = None,
) -> ExactReferenceResult:
    """Solve exact reference using two-stage lexicographic optimization: min U, then min C.

    Stage 1: Minimizes vulnerability-weighted unmet demand (U*) subject to capacity, binary selection,
    and budget constraints.
    Stage 2: Minimizes total network travel cost (C*) subject to U <= U* + numerical tolerance.
    """
    _validate_instance(instance)
    if not SCIPY_MILP_AVAILABLE:
        raise RuntimeError("SciPy optimize.milp is required for exact reference solves.")

    # Stage 1: pure unmet minimization
    stage1_instance = ExactReferenceInstance(
        demands=instance.demands,
        facilities=instance.facilities,
        access_costs=instance.access_costs,
        budget=instance.budget,
        max_access_cost=instance.max_access_cost,
        unmet_weight=1.0,
        access_weight=0.0,
        equity_epsilon=instance.equity_epsilon,
    )
    stage1_res = solve_exact_reference(
        stage1_instance,
        time_limit_seconds=time_limit_seconds,
        relative_mip_gap=relative_mip_gap,
    )
    if not stage1_res.success or stage1_res.vulnerability_weighted_unmet is None:
        return stage1_res

    u_star = stage1_res.vulnerability_weighted_unmet
    # Stage 2: minimize network cost C with equity_epsilon constrained to U*
    stage2_equity = u_star + max(1e-6, 1e-5 * abs(u_star))
    stage2_instance = ExactReferenceInstance(
        demands=instance.demands,
        facilities=instance.facilities,
        access_costs=instance.access_costs,
        budget=instance.budget,
        max_access_cost=instance.max_access_cost,
        unmet_weight=0.0,
        access_weight=1.0,
        equity_epsilon=stage2_equity,
    )
    stage2_res = solve_exact_reference(
        stage2_instance,
        time_limit_seconds=time_limit_seconds,
        relative_mip_gap=relative_mip_gap,
    )
    if not stage2_res.success:
        return stage1_res

    cvar_p90, var_p90 = _calculate_cvar_and_p90(stage2_res.assignments, instance.access_costs)
    return ExactReferenceResult(
        success=stage2_res.success,
        is_optimal=stage2_res.is_optimal,
        status=stage2_res.status,
        status_code=stage2_res.status_code,
        message=f"Lexicographic Stage 1 U*={u_star:.4f}; Stage 2: {stage2_res.message}",
        objective_value=stage2_res.objective_value,
        mip_gap=stage2_res.mip_gap,
        mip_dual_bound=stage2_res.mip_dual_bound,
        mip_node_count=stage2_res.mip_node_count,
        selected_facilities=stage2_res.selected_facilities,
        assignments=stage2_res.assignments,
        unmet=stage2_res.unmet,
        total_access_cost=stage2_res.total_access_cost,
        vulnerability_weighted_unmet=stage2_res.vulnerability_weighted_unmet,
        total_selection_cost=stage2_res.total_selection_cost,
        cvar_access_cost_p90=cvar_p90,
        p90_access_cost=var_p90,
        policy="lexicographic_U_then_C",
    )


def _calculate_cvar_and_p90(
    assignments: Mapping[tuple[str, str], float],
    access_costs: Mapping[tuple[str, str], float],
    alpha: float = 0.90,
) -> tuple[float | None, float | None]:
    active = [(float(access_costs[pair]), float(qty)) for pair, qty in assignments.items() if qty > 1e-9]
    if not active:
        return None, None
    active.sort(key=lambda item: item[0])
    total_flow = sum(qty for _, qty in active)
    if total_flow <= 1e-9:
        return None, None
    threshold = alpha * total_flow
    cum = 0.0
    var_cost = active[-1][0]
    for cost, qty in active:
        cum += qty
        if cum >= threshold - 1e-9:
            var_cost = cost
            break

    tail_demand = (1.0 - alpha) * total_flow
    if tail_demand <= 1e-9:
        return _clean(var_cost), _clean(var_cost)

    tail_cost_sum = 0.0
    tail_collected = 0.0
    for cost, qty in reversed(active):
        needed = tail_demand - tail_collected
        if needed <= 1e-9:
            break
        take = min(qty, needed)
        tail_cost_sum += take * cost
        tail_collected += take

    cvar_cost = tail_cost_sum / tail_demand if tail_demand > 0 else var_cost
    return _clean(cvar_cost), _clean(var_cost)


def epsilon_reference_sweep(
    instance: ExactReferenceInstance,
    *,
    budgets: Iterable[float] | None = None,
    equity_epsilons: Iterable[float | None] = (None,),
    time_limit_seconds: float | None = None,
    relative_mip_gap: float | None = None,
) -> tuple[ExactReferenceResult, ...]:
    """Solve a deterministic family of explicit budget/equity epsilon cases.

    Returned order is input-order after duplicate pairs are removed.  Infeasible
    epsilon combinations are retained as evidence rather than discarded.
    """
    budget_values = tuple(budgets) if budgets is not None else (instance.budget,)
    if not budget_values:
        raise ValueError("budgets must contain at least one value")
    epsilon_values = tuple(equity_epsilons)
    if not epsilon_values:
        raise ValueError("equity_epsilons must contain at least one value")
    seen: set[tuple[float, float | None]] = set()
    results: list[ExactReferenceResult] = []
    for budget in budget_values:
        for equity_epsilon in epsilon_values:
            key = (float(budget), None if equity_epsilon is None else float(equity_epsilon))
            if key in seen:
                continue
            seen.add(key)
            case = ExactReferenceInstance(
                demands=instance.demands, facilities=instance.facilities, access_costs=instance.access_costs,
                budget=key[0], max_access_cost=instance.max_access_cost, unmet_weight=instance.unmet_weight,
                access_weight=instance.access_weight, equity_epsilon=key[1],
            )
            results.append(solve_exact_reference(case, time_limit_seconds=time_limit_seconds, relative_mip_gap=relative_mip_gap))
    return tuple(results)


def _validate_instance(instance: ExactReferenceInstance) -> None:
    if not instance.demands or not instance.facilities:
        raise ValueError("at least one demand point and one facility are required")
    demand_ids = [point.id for point in instance.demands]
    facility_ids = [facility.id for facility in instance.facilities]
    if any(not identifier for identifier in demand_ids) or len(set(demand_ids)) != len(demand_ids):
        raise ValueError("demand ids must be non-empty and unique")
    if any(not identifier for identifier in facility_ids) or len(set(facility_ids)) != len(facility_ids):
        raise ValueError("facility ids must be non-empty and unique")
    if any(point.demand < 0 or point.vulnerability < 0 for point in instance.demands):
        raise ValueError("demand and vulnerability must be non-negative")
    if any(facility.capacity < 0 or facility.selection_cost < 0 for facility in instance.facilities):
        raise ValueError("capacity and selection_cost must be non-negative")
    if any(facility.kind not in {"fixed", "create", "upgrade"} for facility in instance.facilities):
        raise ValueError("facility kind must be fixed, create, or upgrade")
    if any(facility.kind == "fixed" and facility.selection_cost != 0 for facility in instance.facilities):
        raise ValueError("fixed facilities must have zero selection_cost")
    if instance.budget < 0 or instance.unmet_weight < 0 or instance.access_weight < 0:
        raise ValueError("budget and objective weights must be non-negative")
    if instance.max_access_cost is not None and instance.max_access_cost < 0:
        raise ValueError("max_access_cost must be non-negative")
    if instance.equity_epsilon is not None and instance.equity_epsilon < 0:
        raise ValueError("equity_epsilon must be non-negative")
    valid_demands, valid_facilities = set(demand_ids), set(facility_ids)
    for (demand_id, facility_id), cost in instance.access_costs.items():
        if demand_id not in valid_demands or facility_id not in valid_facilities:
            raise ValueError("access_costs contains an unknown demand or facility id")
        if not isinstance(cost, (int, float)) or isinstance(cost, bool):
            raise ValueError("access costs must be numeric")


def _is_accessible(cost: float | None, maximum: float | None) -> bool:
    return cost is not None and isfinite(cost) and cost >= 0 and (maximum is None or cost <= maximum)


def _status_name(code: int | None) -> str:
    return {0: "optimal", 1: "limit_reached", 2: "infeasible", 3: "unbounded", 4: "solver_error"}.get(code, "unknown")


def _finite_or_none(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and isfinite(value) else None


def _int_or_none(value: object) -> int | None:
    return int(value) if isinstance(value, (int, float)) and isfinite(value) else None


def _clean(value: float) -> float:
    return 0.0 if abs(value) < 1e-8 else value
