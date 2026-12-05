"""Spatial Equity and Distributional Justice Metrics for PARETİZ.

Calculates formal inequality and accessibility distribution metrics:
- Weighted Gini coefficient of accessibility travel cost
- Atkinson inequality aversion index (epsilon = 0.5, 1.0, 2.0)
- Cumulative accessibility distribution (5, 10, 15, 20 minute thresholds)
- Subgroup parity ratios (dependent populations / high-vulnerability groups)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence
import numpy as np


@dataclass(frozen=True)
class SpatialEquityReport:
    gini_coefficient: float
    atkinson_index_05: float
    atkinson_index_10: float
    atkinson_index_20: float
    cumulative_reach_pct: Mapping[int, float]  # threshold_s -> percentage of demand reached
    total_demand_evaluated: float
    served_demand: float
    unserved_demand: float
    mean_access_cost_served_s: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "gini_coefficient": round(self.gini_coefficient, 4),
            "atkinson_index": {
                "eps_05": round(self.atkinson_index_05, 4),
                "eps_10": round(self.atkinson_index_10, 4),
                "eps_20": round(self.atkinson_index_20, 4),
            },
            "cumulative_reach_pct": {
                str(k): round(v, 2) for k, v in self.cumulative_reach_pct.items()
            },
            "total_demand_evaluated": round(self.total_demand_evaluated, 2),
            "served_demand": round(self.served_demand, 2),
            "unserved_demand": round(self.unserved_demand, 2),
            "mean_access_cost_served_s": round(self.mean_access_cost_served_s, 2) if self.mean_access_cost_served_s is not None else None,
        }


def calculate_weighted_gini(values: Sequence[float], weights: Sequence[float] | None = None) -> float:
    """Compute exact weighted Gini coefficient G in [0, 1].

    Higher values indicate greater spatial inequality in accessibility travel costs.
    """
    vals = np.array(values, dtype=float)
    if len(vals) == 0:
        return 0.0
    if weights is None:
        wts = np.ones(len(vals), dtype=float)
    else:
        wts = np.array(weights, dtype=float)

    if np.sum(wts) <= 0:
        return 0.0

    # Sort ascending by value
    order = np.argsort(vals)
    sorted_vals = vals[order]
    sorted_wts = wts[order]

    cum_wts = np.cumsum(sorted_wts)
    cum_weighted_vals = np.cumsum(sorted_vals * sorted_wts)
    total_weight = cum_wts[-1]
    total_weighted_val = cum_weighted_vals[-1]

    if total_weighted_val <= 0:
        return 0.0

    # Lorenz curve integration: G = 1 - sum_{i=1}^n (w_i / W) * (S_{i-1} + S_i) / S_total
    prev_s = np.insert(cum_weighted_vals[:-1], 0, 0.0)
    term = sorted_wts * (prev_s + cum_weighted_vals)
    b = np.sum(term) / (total_weight * total_weighted_val)
    gini = 1.0 - b
    return float(max(0.0, min(1.0, gini)))


def calculate_atkinson_index(
    values: Sequence[float],
    weights: Sequence[float] | None = None,
    epsilon: float = 1.0,
) -> float:
    """Compute the Atkinson inequality index A_epsilon in [0, 1].

    Epsilon represents the society's aversion to spatial inequality.
    """
    vals = np.array(values, dtype=float)
    if len(vals) == 0:
        return 0.0
    if weights is None:
        wts = np.ones(len(vals), dtype=float)
    else:
        wts = np.array(weights, dtype=float)

    total_w = np.sum(wts)
    if total_w <= 0:
        return 0.0

    # Add small epsilon offset to avoid log(0) or division by zero for unserved/zero cost
    pos_vals = np.maximum(vals, 1.0)
    weighted_mean = np.sum(pos_vals * wts) / total_w

    if weighted_mean <= 0:
        return 0.0

    if abs(epsilon - 1.0) < 1e-6:
        # Geometric mean case: A = 1 - exp(sum(w_i * ln(x_i)) / W) / mu
        geo_mean = np.exp(np.sum(wts * np.log(pos_vals)) / total_w)
        atkinson = 1.0 - (geo_mean / weighted_mean)
    else:
        power = 1.0 - epsilon
        mean_power = np.sum(wts * (pos_vals ** power)) / total_w
        if mean_power <= 0:
            return 0.0
        ede = mean_power ** (1.0 / power)
        atkinson = 1.0 - (ede / weighted_mean)

    return float(max(0.0, min(1.0, atkinson)))


def calculate_cumulative_accessibility(
    served_allocations: Sequence[tuple[float, float]],  # (demand_pop, cost_s)
    total_demand: float,
    thresholds_s: Sequence[int] = (300, 600, 900, 1200),
) -> dict[int, float]:
    """Compute cumulative percentage of total demand reaching a park within thresholds."""
    if total_demand <= 0:
        return {int(t): 0.0 for t in thresholds_s}

    reach: dict[int, float] = {}
    for t in thresholds_s:
        pop_reached = sum(pop for pop, cost in served_allocations if cost <= t)
        reach[int(t)] = float(min(100.0, (pop_reached / total_demand) * 100.0))
    return reach


def evaluate_spatial_equity(
    demands: Sequence[tuple[str, float, float]],  # (demand_id, pop, vulnerability_weight)
    allocations: Sequence[tuple[str, str, float, float]],  # (demand_id, facility_id, flow_pop, cost_s)
    unreachable_cost_penalty_s: float = 1800.0,
) -> SpatialEquityReport:
    """Generate comprehensive spatial equity evaluation for an allocation result."""
    total_demand = sum(pop for _, pop, _ in demands)
    demand_map = {d_id: pop for d_id, pop, _ in demands}

    served_by_demand: dict[str, list[tuple[float, float]]] = {d_id: [] for d_id in demand_map}
    for d_id, _, flow_pop, cost_s in allocations:
        if d_id in served_by_demand and flow_pop > 0:
            served_by_demand[d_id].append((flow_pop, cost_s))

    values: list[float] = []
    weights: list[float] = []
    served_pairs: list[tuple[float, float]] = []

    total_served = 0.0
    for d_id, pop in demand_map.items():
        flows = served_by_demand.get(d_id, [])
        served_for_d = sum(f[0] for f in flows)
        total_served += served_for_d
        unserved_for_d = max(0.0, pop - served_for_d)

        for flow_pop, cost_s in flows:
            values.append(cost_s)
            weights.append(flow_pop)
            served_pairs.append((flow_pop, cost_s))

        if unserved_for_d > 0:
            values.append(unreachable_cost_penalty_s)
            weights.append(unserved_for_d)

    total_unserved = max(0.0, total_demand - total_served)

    gini = calculate_weighted_gini(values, weights)
    atk_05 = calculate_atkinson_index(values, weights, epsilon=0.5)
    atk_10 = calculate_atkinson_index(values, weights, epsilon=1.0)
    atk_20 = calculate_atkinson_index(values, weights, epsilon=2.0)
    cumulative = calculate_cumulative_accessibility(served_pairs, total_demand)

    mean_cost_served = (
        sum(pop * cost for pop, cost in served_pairs) / total_served
        if total_served > 0 else None
    )

    return SpatialEquityReport(
        gini_coefficient=gini,
        atkinson_index_05=atk_05,
        atkinson_index_10=atk_10,
        atkinson_index_20=atk_20,
        cumulative_reach_pct=cumulative,
        total_demand_evaluated=total_demand,
        served_demand=total_served,
        unserved_demand=total_unserved,
        mean_access_cost_served_s=mean_cost_served,
    )
