from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.experiment import STANDARD_10_SEEDS, run_batch_experiment
from engine.nsga2_runner import NSGA2Config
from engine.run_manifest import verify_execution_manifest
from engine.portfolio import (
    SCIPY_LINPROG_AVAILABLE,
    ExistingFacility,
    PortfolioCandidate,
    PortfolioDemand,
    PortfolioInstance,
)


@unittest.skipUnless(SCIPY_LINPROG_AVAILABLE, "SciPy optimize.linprog is required")
class ExperimentBatchTests(unittest.TestCase):
    def setUp(self):
        self.instance = PortfolioInstance(
            demands=(PortfolioDemand("d1", 5, 2), PortfolioDemand("d2", 3, 1)),
            existing_facilities=(ExistingFacility("park_a", 2),),
            candidates=(
                PortfolioCandidate("up_a", "upgrade", "park_a", 3, 2),
                PortfolioCandidate("new_b", "create", "park_b", 5, 4),
            ),
            sparse_od={
                ("d1", "park_a"): 1,
                ("d1", "park_b"): 2,
                ("d2", "park_b"): 1,
            },
            access_threshold=3,
        )
        self.config = NSGA2Config(population_size=6, generations=2, max_evaluations=16)

    def test_run_batch_experiment_10_seeds(self):
        result = run_batch_experiment(
            self.instance,
            budget_proxy=4.0,
            seeds=STANDARD_10_SEEDS,
            config=self.config,
            input_manifest_hashes={"a06": "sha256_dummy"},
            exact_reference_verified=True,
        )
        self.assertEqual(len(result.seeds), 10)
        self.assertEqual(len(result.diagnostics), 10)
        self.assertEqual(result.status, "completed_pilot")
        self.assertIsNotNone(result.quality_metrics)
        self.assertEqual(result.quality_metrics.seed_count, 10)
        self.assertEqual(len(result.quality_metrics.jaccard_stability_matrix), 45)  # 10*9/2 pairs
        self.assertIn("101-202", result.quality_metrics.jaccard_stability_matrix)
        self.assertIsInstance(result.candidate_selection_frequency, dict)
        self.assertEqual(result.audit_report.passed_count, 10)
        self.assertTrue(result.research_result_ready)

        as_dict = result.to_dict()
        self.assertIn("experiment_id", as_dict)
        self.assertIn("quality_metrics", as_dict)
        self.assertIn("audit_report", as_dict)
        self.assertTrue(verify_execution_manifest(as_dict["execution_manifest"]))
        self.assertEqual(as_dict["execution_manifest"]["instance_counts"]["demands"], 2)


if __name__ == "__main__":
    unittest.main()
