"""Before-After Scenario Comparison & Intervention Impact Delta Engine.

Provides quantitative spatial policy evaluation comparing status-quo baseline
against optimized park intervention portfolios:
- Net reduction in unmet vulnerability-weighted demand (Delta U)
- Reduction in upper-tail access risk (Delta R / CVaR90)
- Changes in spatial inequality (Delta Gini, Delta Atkinson)
- Investment efficiency ratio (Delta U / Q)
- Per-intervention facility utilization and service catchment
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .equity import evaluate_spatial_equity
from .portfolio import PortfolioInstance, evaluate_portfolio


@dataclass(frozen=True)
class FacilityCatchmentSummary:
    facility_id: str
    kind: str  # "existing", "create", "upgrade"
    capacity: float
    allocated_flow: float
    utilization_rate: float
    served_demands_count: int


@dataclass(frozen=True)
class ScenarioDeltaReport:
    selected_candidate_ids: tuple[str, ...]
    investment_cost_q: float
    # Baseline vs Intervention Objectives
    baseline_unmet_u: float
    intervention_unmet_u: float
    delta_unmet_u: float
    pct_reduction_unmet_u: float

    baseline_network_cost_c: float
    intervention_network_cost_c: float
    delta_network_cost_c: float

    baseline_cvar_risk_r: float | None
    intervention_cvar_risk_r: float | None
    delta_cvar_risk_r: float | None

    # Equity Deltas
    baseline_gini: float
    intervention_gini: float
    delta_gini: float  # Negative = improvement in equality

    # Policy Efficiency
    investment_efficiency_ratio: float  # Delta U / Q

    # Newly served population
    newly_served_demand_pop: float

    # Facilities
    facilities: tuple[FacilityCatchmentSummary, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_candidate_ids": list(self.selected_candidate_ids),
            "investment_cost_q": round(self.investment_cost_q, 2),
            "objectives_delta": {
                "baseline_unmet_u": round(self.baseline_unmet_u, 2),
                "intervention_unmet_u": round(self.intervention_unmet_u, 2),
                "delta_unmet_u": round(self.delta_unmet_u, 2),
                "pct_reduction_unmet_u": round(self.pct_reduction_unmet_u, 2),
                "baseline_network_cost_c": round(self.baseline_network_cost_c, 2),
                "intervention_network_cost_c": round(self.intervention_network_cost_c, 2),
                "delta_network_cost_c": round(self.delta_network_cost_c, 2),
                "baseline_cvar_risk_r": round(self.baseline_cvar_risk_r, 2) if self.baseline_cvar_risk_r is not None else None,
                "intervention_cvar_risk_r": round(self.intervention_cvar_risk_r, 2) if self.intervention_cvar_risk_r is not None else None,
                "delta_cvar_risk_r": round(self.delta_cvar_risk_r, 2) if self.delta_cvar_risk_r is not None else None,
            },
            "equity_delta": {
                "baseline_gini": round(self.baseline_gini, 4),
                "intervention_gini": round(self.intervention_gini, 4),
                "delta_gini": round(self.delta_gini, 4),
            },
            "policy_impact": {
                "investment_efficiency_ratio": round(self.investment_efficiency_ratio, 4),
                "newly_served_demand_pop": round(self.newly_served_demand_pop, 2),
            },
            "facilities": [
                {
                    "facility_id": f.facility_id,
                    "kind": f.kind,
                    "capacity": round(f.capacity, 2),
                    "allocated_flow": round(f.allocated_flow, 2),
                    "utilization_rate": round(f.utilization_rate, 4),
                    "served_demands_count": f.served_demands_count,
                }
                for f in self.facilities
            ],
        }


def compare_portfolio_scenarios(
    instance: PortfolioInstance,
    intervention_candidates: Sequence[str],
) -> ScenarioDeltaReport:
    """Compare baseline status-quo (no new investments) against an intervention portfolio."""
    # 1. Baseline Evaluation (y_j = 0 for all candidates)
    baseline_eval = evaluate_portfolio(instance, selected_candidate_ids=())

    # 2. Intervention Evaluation
    interv_eval = evaluate_portfolio(instance, selected_candidate_ids=intervention_candidates)

    od_map = (
        instance.sparse_od
        if isinstance(instance.sparse_od, Mapping)
        else {(item.demand_id, item.facility_id): item.cost for item in instance.sparse_od}
    )

    # 3. Demands tuple for equity calculation
    demands_list = [(d.id, d.demand, d.vulnerability) for d in instance.demands]

    # Baseline Allocations
    baseline_allocs = [
        (d_id, f_id, flow, od_map.get((d_id, f_id), 0.0))
        for (d_id, f_id), flow in baseline_eval.assignments.items()
        if flow > 0
    ]
    baseline_equity = evaluate_spatial_equity(demands_list, baseline_allocs)

    # Intervention Allocations
    interv_allocs = [
        (d_id, f_id, flow, od_map.get((d_id, f_id), 0.0))
        for (d_id, f_id), flow in interv_eval.assignments.items()
        if flow > 0
    ]
    interv_equity = evaluate_spatial_equity(demands_list, interv_allocs)

    # Deltas
    base_u = baseline_eval.vulnerability_weighted_unmet or 0.0
    int_u = interv_eval.vulnerability_weighted_unmet or 0.0
    delta_u = base_u - int_u
    pct_u = (delta_u / base_u * 100.0) if base_u > 0 else 0.0

    base_c = baseline_eval.total_profile_network_cost or 0.0
    int_c = interv_eval.total_profile_network_cost or 0.0
    delta_c = int_c - base_c

    base_r = baseline_eval.cvar_access_cost_p90
    int_r = interv_eval.cvar_access_cost_p90
    delta_r = (int_r - base_r) if (int_r is not None and base_r is not None) else None

    q = interv_eval.relative_proxy_cost
    efficiency = (delta_u / q) if q > 0 else 0.0

    newly_served = max(0.0, interv_equity.served_demand - baseline_equity.served_demand)

    # Facility catchment breakdown
    facility_summaries: list[FacilityCatchmentSummary] = []
    # Existing facilities
    for ef in instance.existing_facilities:
        allocated = sum(flow for (d_id, f_id), flow in interv_eval.assignments.items() if f_id == ef.facility_id)
        cap = ef.capacity
        count = sum(1 for (d_id, f_id), flow in interv_eval.assignments.items() if f_id == ef.facility_id and flow > 0)
        util = (allocated / cap) if cap > 0 else 0.0
        facility_summaries.append(FacilityCatchmentSummary(
            ef.facility_id, "existing", cap, allocated, util, count
        ))

    # Selected candidates
    candidate_map = {c.candidate_id: c for c in instance.candidates}
    for cid in intervention_candidates:
        c = candidate_map.get(cid)
        if not c:
            continue
        allocated = sum(flow for (d_id, f_id), flow in interv_eval.assignments.items() if (f_id == cid or f_id == c.facility_id))
        cap = c.capacity_gain
        count = sum(1 for (d_id, f_id), flow in interv_eval.assignments.items() if (f_id == cid or f_id == c.facility_id) and flow > 0)
        util = (allocated / cap) if cap > 0 else 0.0
        facility_summaries.append(FacilityCatchmentSummary(
            cid, c.kind, cap, allocated, util, count
        ))

    return ScenarioDeltaReport(
        selected_candidate_ids=tuple(intervention_candidates),
        investment_cost_q=q,
        baseline_unmet_u=base_u,
        intervention_unmet_u=int_u,
        delta_unmet_u=delta_u,
        pct_reduction_unmet_u=pct_u,
        baseline_network_cost_c=base_c,
        intervention_network_cost_c=int_c,
        delta_network_cost_c=delta_c,
        baseline_cvar_risk_r=base_r,
        intervention_cvar_risk_r=int_r,
        delta_cvar_risk_r=delta_r,
        baseline_gini=baseline_equity.gini_coefficient,
        intervention_gini=interv_equity.gini_coefficient,
        delta_gini=interv_equity.gini_coefficient - baseline_equity.gini_coefficient,
        investment_efficiency_ratio=efficiency,
        newly_served_demand_pop=newly_served,
        facilities=tuple(facility_summaries),
    )
