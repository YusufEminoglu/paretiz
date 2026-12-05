"""Standard Multi-Seed Experiment Orchestrator for PARETİZ.

Executes full-scale multi-seed runs (default: 10 independent seeds 101..1010)
and evaluates scientific readiness against the 10 acceptance gates in
docs/final_runner_spec.md.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from .metrics import MultiSeedQualityMetrics
from .nsga2_runner import (
    NSGA2Config,
    NSGA2PilotResult,
    NSGA2SeedDiagnostic,
    NSGA2Solution,
    run_nsga2_pilot,
    validate_final_experiment_seeds,
)
from .portfolio import PortfolioInstance
from .research_gates import ResearchAuditReport, evaluate_research_readiness
from .run_manifest import build_execution_manifest, seal_execution_manifest


STANDARD_10_SEEDS = (101, 202, 303, 404, 505, 606, 707, 808, 909, 1010)


@dataclass(frozen=True)
class ExperimentRunResult:
    experiment_id: str
    created_at: str
    status: str
    research_result_ready: bool
    planning_mode: str
    profile_id: str
    scenario: str
    budget_proxy: float
    seeds: tuple[int, ...]
    solutions: tuple[NSGA2Solution, ...]
    diagnostics: tuple[NSGA2SeedDiagnostic, ...]
    candidate_selection_frequency: Mapping[str, int]
    quality_metrics: MultiSeedQualityMetrics | None
    audit_report: ResearchAuditReport
    metadata: Mapping[str, Any]
    execution_manifest: Mapping[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "experiment_id": self.experiment_id,
            "created_at": self.created_at,
            "status": self.status,
            "research_result_ready": self.research_result_ready,
            "planning_mode": self.planning_mode,
            "profile_id": self.profile_id,
            "scenario": self.scenario,
            "budget_proxy": self.budget_proxy,
            "seeds": list(self.seeds),
            "pareto_front_size": len(self.solutions),
            "solutions": [
                {
                    "seed": s.seed,
                    "selected_candidate_ids": list(s.selected_candidate_ids),
                    "objectives": {
                        "U": s.objectives[0] if s.objectives else None,
                        "C": s.objectives[1] if s.objectives else None,
                        "R": s.cvar_access_cost_p90,
                        "Q": s.objectives[2] if s.objectives else None,
                    },
                    "feasible": s.feasible,
                    "is_optimal": s.is_optimal,
                    "label": s.label,
                }
                for s in self.solutions
            ],
            "candidate_selection_frequency": dict(self.candidate_selection_frequency),
            "diagnostics": [
                {
                    "seed": d.seed,
                    "status": d.status,
                    "runtime_seconds": round(d.runtime_seconds, 3),
                    "evaluations": d.evaluations,
                    "feasible_ratio": round(d.feasible_solution_ratio, 3),
                    "pareto_front_size": d.pareto_front_size,
                }
                for d in self.diagnostics
            ],
            "quality_metrics": {
                "seed_count": self.quality_metrics.seed_count,
                "total_evaluations": self.quality_metrics.total_evaluations,
                "mean_feasible_ratio": self.quality_metrics.mean_feasible_ratio,
                "combined_front_size": self.quality_metrics.combined_front_size,
                "hypervolume_2d_uc": self.quality_metrics.hypervolume_2d_uc,
                "spacing": self.quality_metrics.spacing,
                "mean_pairwise_jaccard": self.quality_metrics.mean_pairwise_jaccard,
                "jaccard_stability_matrix": dict(self.quality_metrics.jaccard_stability_matrix),
                "igd_plus_against_combined": {str(k): v for k, v in self.quality_metrics.igd_plus_against_combined.items()},
            } if self.quality_metrics else None,
            "audit_report": self.audit_report.to_dict(),
            "metadata": dict(self.metadata),
            "execution_manifest": dict(self.execution_manifest),
        }


def run_batch_experiment(
    instance: PortfolioInstance,
    *,
    budget_proxy: float,
    planning_mode: str = "everyday_accessibility",
    profile_id: str = "adult",
    scenario: str = "N0_undisrupted",
    candidate_ids: Sequence[str] | None = None,
    seeds: Sequence[int] = STANDARD_10_SEEDS,
    config: NSGA2Config = NSGA2Config(population_size=40, generations=40, max_evaluations=2000),
    input_manifest_hashes: Mapping[str, str] | None = None,
    exact_reference_verified: bool = False,
    metadata: Mapping[str, Any] | None = None,
) -> ExperimentRunResult:
    """Execute a multi-seed experiment and assess compliance against research gates."""
    validated_seeds = validate_final_experiment_seeds(seeds)
    combined_meta = dict(metadata or {})
    combined_meta.setdefault("analysis_crs", "EPSG:5253")
    combined_meta.setdefault("input_manifest_hashes", input_manifest_hashes or {})
    combined_meta.setdefault("planning_mode", planning_mode)
    combined_meta.setdefault("profile_id", profile_id)
    combined_meta.setdefault("scenario", scenario)
    execution_manifest = build_execution_manifest(
        instance,
        budget_proxy=budget_proxy,
        planning_mode=planning_mode,
        profile_id=profile_id,
        scenario=scenario,
        candidate_ids=candidate_ids,
        seeds=validated_seeds,
        nsga2_config=config,
        input_manifest_hashes=input_manifest_hashes,
        metadata=combined_meta,
    )
    pilot_result: NSGA2PilotResult = run_nsga2_pilot(
        instance,
        budget_proxy=budget_proxy,
        candidate_ids=candidate_ids,
        seeds=validated_seeds,
        config=config,
    )

    outcome = {
        "status": pilot_result.status,
        "candidate_selection_frequency": dict(pilot_result.candidate_selection_frequency),
        "solutions": [
            {
                "seed": item.seed,
                "selected_candidate_ids": list(item.selected_candidate_ids),
                "objectives": list(item.objectives) if item.objectives is not None else None,
                "feasible": item.feasible,
                "constraint_violation": item.constraint_violation,
                "evaluator_status": item.evaluator_status,
                "cvar_access_cost_p90": item.cvar_access_cost_p90,
            }
            for item in pilot_result.solutions
        ],
        "diagnostics": [asdict(item) for item in pilot_result.diagnostics],
    }
    sealed_manifest = seal_execution_manifest(execution_manifest, outcome)

    # Evaluate audit gates after the evidence contract has been sealed.
    gate_payload = {
        "status": pilot_result.status,
        "method": pilot_result.method,
        "label": pilot_result.label,
        "seeds": pilot_result.seeds,
        "solutions": pilot_result.solutions,
        "diagnostics": pilot_result.diagnostics,
        "quality_metrics": pilot_result.quality_metrics,
        "input_manifest_hashes": input_manifest_hashes or {},
        "analysis_crs": combined_meta.get("analysis_crs", "EPSG:5253"),
        "profile_id": profile_id,
        "exact_reference_verified": exact_reference_verified,
        "intervention_types": ["create", "upgrade"],
        "routing_metadata": combined_meta.get("routing_metadata", {}),
        "execution_manifest": sealed_manifest,
    }
    audit_report = evaluate_research_readiness(gate_payload)

    exp_id = f"exp_{planning_mode}_{profile_id}_{int(datetime.now(timezone.utc).timestamp())}"
    return ExperimentRunResult(
        experiment_id=exp_id,
        created_at=datetime.now(timezone.utc).isoformat(),
        status=pilot_result.status,
        research_result_ready=audit_report.research_result_ready,
        planning_mode=planning_mode,
        profile_id=profile_id,
        scenario=scenario,
        budget_proxy=budget_proxy,
        seeds=validated_seeds,
        solutions=pilot_result.solutions,
        diagnostics=pilot_result.diagnostics,
        candidate_selection_frequency=pilot_result.candidate_selection_frequency,
        quality_metrics=pilot_result.quality_metrics,
        audit_report=audit_report,
        metadata=combined_meta,
        execution_manifest=sealed_manifest,
    )
