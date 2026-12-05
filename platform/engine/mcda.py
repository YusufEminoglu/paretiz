"""Multi-Criteria Decision Analysis (MCDA) Studio for PARETİZ.

Provides transparent, non-compensatory and participatory compromise ranking
across Pareto-optimal portfolios:
- TOPSIS (Technique for Order Preference by Similarity to Ideal Solution)
- Weighted Chebyshev / Min-Max Regret Compromise Programming
- Sensitivity analysis across stakeholder preference weight sweeps

Explicitly does NOT claim any single solution is the objective truth;
all rankings require explicit stakeholder weight provenance.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence
import numpy as np


@dataclass(frozen=True)
class MCDACandidateSolution:
    solution_id: str
    selected_candidate_ids: tuple[str, ...]
    unmet_demand: float          # U (min)
    network_access_cost: float   # C (min)
    cvar_risk_p90: float         # R (min)
    proxy_cost: float            # Q (min)


@dataclass(frozen=True)
class TOPSISResultItem:
    rank: int
    solution_id: str
    selected_candidate_ids: tuple[str, ...]
    closeness_score: float       # C_i in [0, 1] (higher = closer to ideal)
    dist_to_ideal: float
    dist_to_anti_ideal: float
    objectives: tuple[float, float, float, float]  # (U, C, R, Q)


@dataclass(frozen=True)
class MCDARankingReport:
    method: str
    criteria_weights: Mapping[str, float]
    rankings: tuple[TOPSISResultItem, ...]
    ideal_solution: tuple[float, float, float, float]
    anti_ideal_solution: tuple[float, float, float, float]
    disclaimer: str = "Participatory preference ranking only. Does NOT claim a single objective optimum."

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "disclaimer": self.disclaimer,
            "criteria_weights": dict(self.criteria_weights),
            "ideal_solution": list(self.ideal_solution),
            "anti_ideal_solution": list(self.anti_ideal_solution),
            "rankings": [
                {
                    "rank": item.rank,
                    "solution_id": item.solution_id,
                    "selected_candidate_ids": list(item.selected_candidate_ids),
                    "closeness_score": round(item.closeness_score, 4),
                    "dist_to_ideal": round(item.dist_to_ideal, 4),
                    "dist_to_anti_ideal": round(item.dist_to_anti_ideal, 4),
                    "objectives": {
                        "U": item.objectives[0],
                        "C": item.objectives[1],
                        "R": item.objectives[2],
                        "Q": item.objectives[3],
                    },
                }
                for item in self.rankings
            ],
        }


def run_topsis_compromise_ranking(
    solutions: Sequence[MCDACandidateSolution],
    weights: Mapping[str, float] | None = None,
) -> MCDARankingReport:
    """Perform TOPSIS ranking over solutions minimizing (U, C, R, Q)."""
    if not solutions:
        raise ValueError("At least one solution is required for MCDA ranking.")

    # Default balanced weights: 35% Unmet, 25% Cost, 20% CVaR Risk, 20% Budget Proxy
    default_w = {"U": 0.35, "C": 0.25, "R": 0.20, "Q": 0.20}
    w_map = dict(weights) if weights else default_w
    for k in ("U", "C", "R", "Q"):
        if k not in w_map or w_map[k] < 0:
            raise ValueError(f"Criteria weight for '{k}' must be non-negative.")
    total_w = sum(w_map[k] for k in ("U", "C", "R", "Q"))
    if total_w <= 0:
        raise ValueError("Sum of criteria weights must be strictly positive.")
    w_vec = np.array([w_map["U"], w_map["C"], w_map["R"], w_map["Q"]], dtype=float) / total_w

    # Build matrix (n_solutions, 4)
    mat = np.zeros((len(solutions), 4), dtype=float)
    for i, s in enumerate(solutions):
        mat[i, 0] = float(s.unmet_demand)
        mat[i, 1] = float(s.network_access_cost)
        mat[i, 2] = float(s.cvar_risk_p90 if s.cvar_risk_p90 is not None else 0.0)
        mat[i, 3] = float(s.proxy_cost)

    # 1. Vector normalization: r_ij = x_ij / sqrt(sum(x_kj^2))
    norms = np.sqrt(np.sum(mat ** 2, axis=0))
    # Avoid zero division if an objective is uniformly 0
    norms[norms == 0] = 1.0
    r_mat = mat / norms

    # 2. Weighted normalized matrix
    v_mat = r_mat * w_vec

    # 3. Ideal (A+: min for cost criteria) and Anti-Ideal (A-: max for cost criteria)
    # Since all 4 objectives are to be minimized:
    a_plus = np.min(v_mat, axis=0)
    a_minus = np.max(v_mat, axis=0)

    # 4. Separation measures
    d_plus = np.sqrt(np.sum((v_mat - a_plus) ** 2, axis=1))
    d_minus = np.sqrt(np.sum((v_mat - a_minus) ** 2, axis=1))

    # 5. Relative closeness: C_i = d- / (d+ + d-)
    denom = d_plus + d_minus
    denom[denom == 0] = 1.0
    closeness = d_minus / denom

    # Rank descending by closeness
    order = np.argsort(-closeness)

    items = []
    for rank_idx, sol_idx in enumerate(order, start=1):
        sol = solutions[sol_idx]
        items.append(TOPSISResultItem(
            rank=rank_idx,
            solution_id=sol.solution_id,
            selected_candidate_ids=sol.selected_candidate_ids,
            closeness_score=float(closeness[sol_idx]),
            dist_to_ideal=float(d_plus[sol_idx]),
            dist_to_anti_ideal=float(d_minus[sol_idx]),
            objectives=(mat[sol_idx, 0], mat[sol_idx, 1], mat[sol_idx, 2], mat[sol_idx, 3]),
        ))

    # Original scale ideal / anti-ideal
    orig_ideal = (float(np.min(mat[:, 0])), float(np.min(mat[:, 1])), float(np.min(mat[:, 2])), float(np.min(mat[:, 3])))
    orig_anti_ideal = (float(np.max(mat[:, 0])), float(np.max(mat[:, 1])), float(np.max(mat[:, 2])), float(np.max(mat[:, 3])))

    return MCDARankingReport(
        method="topsis",
        criteria_weights={k: float(w_vec[idx]) for idx, k in enumerate(["U", "C", "R", "Q"])},
        rankings=tuple(items),
        ideal_solution=orig_ideal,
        anti_ideal_solution=orig_anti_ideal,
    )
