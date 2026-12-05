"""Domain services for the local PARETİZ backend."""

from .catalog import OutputCatalog
from .dashboard import DashboardData
from .registry import InMemoryRunRegistry
from .scenarios import PROFILE_CATALOG, validate_scenario
from .network_od import ODConfig, SparseODResult, prepare_sparse_candidate_od
from .pilot import PilotConfig, PilotResult, run_pilot
from .mobility import PROFILE_MODEL_VERSION, PROFILES, EdgeCost, MobilityProfile, edge_cost
from .exact_reference import (
    ExactReferenceInstance,
    ExactReferenceResult,
    DemandPoint,
    Facility,
    epsilon_reference_sweep,
    solve_exact_reference,
    solve_lexicographic_exact_reference,
)
from .portfolio import (
    ConstraintAudit,
    ExistingFacility,
    PortfolioCandidate,
    PortfolioDemand,
    PortfolioEvaluationResult,
    PortfolioInstance,
    SparseODCost,
    evaluate_portfolio,
)
from .nsga2_runner import (
    NSGA2Config,
    NSGA2PilotResult,
    NSGA2SeedDiagnostic,
    NSGA2Solution,
    run_nsga2_pilot,
    validate_final_experiment_seeds,
)
from .metrics import (
    MultiSeedQualityMetrics,
    calculate_generational_distance,
    calculate_hypervolume_2d,
    calculate_igd_plus,
    calculate_inverted_generational_distance,
    calculate_jaccard_similarity,
    calculate_spacing_metric,
    evaluate_multi_seed_quality,
)
from .research_gates import GateResult, ResearchAuditReport, evaluate_research_readiness
from .allocation_geo import build_allocation_flowlines_geojson, build_unmet_demand_geojson, transform_point_5253_to_4326
from .mcda import MCDACandidateSolution, MCDARankingReport, TOPSISResultItem, run_topsis_compromise_ranking
from .experiment import ExperimentRunResult, STANDARD_10_SEEDS, run_batch_experiment
from .equity import (
    SpatialEquityReport,
    calculate_atkinson_index,
    calculate_cumulative_accessibility,
    calculate_weighted_gini,
    evaluate_spatial_equity,
)
from .scenario_delta import (
    FacilityCatchmentSummary,
    ScenarioDeltaReport,
    compare_portfolio_scenarios,
)
from .run_manifest import EXECUTION_MANIFEST_SCHEMA_VERSION, verify_execution_manifest
from .artifact_store import ExperimentArtifact, JsonExperimentArtifactStore

__all__ = [
    "InMemoryRunRegistry",
    "DashboardData",
    "OutputCatalog",
    "ODConfig",
    "PilotConfig",
    "PilotResult",
    "PROFILE_CATALOG",
    "SparseODResult",
    "prepare_sparse_candidate_od",
    "run_pilot",
    "validate_scenario",
    "PROFILE_MODEL_VERSION",
    "PROFILES",
    "EdgeCost",
    "MobilityProfile",
    "edge_cost",
    "DemandPoint",
    "Facility",
    "ExactReferenceInstance",
    "ExactReferenceResult",
    "solve_exact_reference",
    "solve_lexicographic_exact_reference",
    "epsilon_reference_sweep",
    "PortfolioDemand",
    "ExistingFacility",
    "PortfolioCandidate",
    "SparseODCost",
    "PortfolioInstance",
    "PortfolioEvaluationResult",
    "ConstraintAudit",
    "evaluate_portfolio",
    "NSGA2Config",
    "NSGA2Solution",
    "NSGA2SeedDiagnostic",
    "NSGA2PilotResult",
    "run_nsga2_pilot",
    "validate_final_experiment_seeds",
    "MultiSeedQualityMetrics",
    "calculate_hypervolume_2d",
    "calculate_generational_distance",
    "calculate_inverted_generational_distance",
    "calculate_igd_plus",
    "calculate_spacing_metric",
    "calculate_jaccard_similarity",
    "evaluate_multi_seed_quality",
    "GateResult",
    "ResearchAuditReport",
    "evaluate_research_readiness",
    "build_allocation_flowlines_geojson",
    "build_unmet_demand_geojson",
    "transform_point_5253_to_4326",
    "MCDACandidateSolution",
    "MCDARankingReport",
    "TOPSISResultItem",
    "run_topsis_compromise_ranking",
    "ExperimentRunResult",
    "STANDARD_10_SEEDS",
    "run_batch_experiment",
    "SpatialEquityReport",
    "calculate_weighted_gini",
    "calculate_atkinson_index",
    "calculate_cumulative_accessibility",
    "evaluate_spatial_equity",
    "FacilityCatchmentSummary",
    "ScenarioDeltaReport",
    "compare_portfolio_scenarios",
    "EXECUTION_MANIFEST_SCHEMA_VERSION",
    "verify_execution_manifest",
    "ExperimentArtifact",
    "JsonExperimentArtifactStore",
]
