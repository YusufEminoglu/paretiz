from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.exact_reference import DemandPoint, ExactReferenceInstance, Facility, SCIPY_MILP_AVAILABLE, epsilon_reference_sweep
from engine.nsga2_runner import NSGA2Config, run_nsga2_pilot, validate_final_experiment_seeds
from engine.portfolio import (
    SCIPY_LINPROG_AVAILABLE,
    ExistingFacility,
    PortfolioCandidate,
    PortfolioDemand,
    PortfolioInstance,
    SparseODCost,
)


@unittest.skipUnless(SCIPY_LINPROG_AVAILABLE, "SciPy optimize.linprog is not installed")
class NSGA2PilotTests(unittest.TestCase):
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
        self.config = NSGA2Config(population_size=8, generations=5, max_evaluations=48, mutation_probability=.1)

    def test_pilot_is_bounded_deterministic_and_never_claims_optimality(self):
        first = run_nsga2_pilot(self.instance, budget_proxy=4, seeds=(17,), config=self.config)
        second = run_nsga2_pilot(self.instance, budget_proxy=4, seeds=(17,), config=self.config)
        self.assertEqual(first.status, "completed_pilot")
        self.assertEqual(first.label, "pilot_not_final")
        self.assertFalse(first.research_result_ready)
        self.assertEqual(first.method, "nsga_ii_pilot")
        self.assertEqual(first.objective_set, "U,C,R,Q")
        self.assertIn("exact_reference_not_yet_verified_for_lexicographic_u_then_c_allocation_policy", first.final_eligibility_failures)
        self.assertEqual(first.candidate_ids, ("up_a", "new_b"))
        self.assertEqual(
            [(item.selected_candidate_ids, item.objectives, item.feasible) for item in first.solutions],
            [(item.selected_candidate_ids, item.objectives, item.feasible) for item in second.solutions],
        )
        self.assertTrue(first.solutions)
        self.assertTrue(all(not item.is_optimal for item in first.solutions))
        self.assertTrue(all(item.objectives[2] <= 4 for item in first.solutions if item.objectives))
        self.assertIsNotNone(first.quality_metrics)
        self.assertEqual(first.quality_metrics.seed_count, 1)
        self.assertLessEqual(first.diagnostics[0].evaluations, self.config.max_evaluations)
        self.assertIn("scipy", first.dependency_versions)
        self.assertEqual(first.diagnostics[0].status, "completed")
        self.assertEqual(first.diagnostics[0].evaluator_error_count, 0)

    def test_final_seed_requirement_is_not_imposed_on_smoke_pilot(self):
        self.assertEqual(validate_final_experiment_seeds(range(10)), tuple(range(10)))
        with self.assertRaises(ValueError):
            validate_final_experiment_seeds((1, 2, 3))
        smoke = run_nsga2_pilot(self.instance, budget_proxy=4, seeds=(1,), config=self.config)
        self.assertEqual(smoke.seeds, (1,))

    def test_bounds_and_unknown_candidates_are_rejected(self):
        with self.assertRaises(ValueError):
            run_nsga2_pilot(self.instance, budget_proxy=4, candidate_ids=("missing",), config=self.config)
        with self.assertRaises(ValueError):
            run_nsga2_pilot(self.instance, budget_proxy=4, config=NSGA2Config(population_size=101))
        with self.assertRaises(ValueError):
            run_nsga2_pilot(self.instance, budget_proxy=4, candidate_ids=tuple(f"x{i}" for i in range(61)), config=self.config)

    def test_all_evaluator_failures_are_visible_as_an_all_infeasible_seed(self):
        invalid_od = PortfolioInstance(
            self.instance.demands, self.instance.existing_facilities, self.instance.candidates,
            (SparseODCost("d1", "park_a", float("nan")),),
        )
        result = run_nsga2_pilot(invalid_od, budget_proxy=4, seeds=(3,), config=NSGA2Config(population_size=4, generations=1, max_evaluations=8))
        self.assertEqual(result.status, "completed_pilot_all_infeasible")
        self.assertEqual(result.diagnostics[0].status, "all_infeasible")
        self.assertEqual(result.diagnostics[0].evaluator_error_count, result.diagnostics[0].evaluations)


@unittest.skipUnless(SCIPY_LINPROG_AVAILABLE and SCIPY_MILP_AVAILABLE, "SciPy LP/MIP is not installed")
class ExactReferenceCoverageTests(unittest.TestCase):
    def test_pilot_front_covers_exact_small_reference_portfolios(self):
        # With one possible investment, no-investment and investment are a
        # U/C/Q trade-off.  The pilot's seeded initial population explicitly
        # includes both chromosomes, allowing direct reference-front coverage.
        instance = PortfolioInstance(
            demands=(PortfolioDemand("d", 5, 1),),
            existing_facilities=(ExistingFacility("old", 0),),
            candidates=(PortfolioCandidate("new_park", "create", "new_park", 5, 2),),
            sparse_od={("d", "new_park"): 1}, access_threshold=2,
        )
        pilot = run_nsga2_pilot(instance, budget_proxy=2, seeds=(9,), config=NSGA2Config(population_size=4, generations=1, max_evaluations=8))
        exact = epsilon_reference_sweep(ExactReferenceInstance(
            demands=(DemandPoint("d", 5, 1),),
            facilities=(Facility("old", 0), Facility("new_park", 5, "create", 2)),
            access_costs={("d", "new_park"): 1}, budget=2, max_access_cost=2,
            unmet_weight=100, access_weight=1,
        ), budgets=(0, 2))
        expected = {result.selected_facilities for result in exact if result.is_optimal}
        observed = {solution.selected_candidate_ids for solution in pilot.solutions}
        self.assertTrue(expected.issubset(observed))


if __name__ == "__main__":
    unittest.main()
