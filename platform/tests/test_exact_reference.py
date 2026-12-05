from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.exact_reference import (
    SCIPY_MILP_AVAILABLE,
    DemandPoint,
    ExactReferenceInstance,
    Facility,
    epsilon_reference_sweep,
    solve_exact_reference,
)


@unittest.skipUnless(SCIPY_MILP_AVAILABLE, "SciPy optimize.milp is not installed")
class ExactReferenceTests(unittest.TestCase):
    def setUp(self):
        # The low-budget solution should select the capacity upgrade; with five
        # budget units it can instead create the facility that serves all demand.
        self.demands = (DemandPoint("d1", 8, vulnerability=2), DemandPoint("d2", 7, vulnerability=1))
        self.facilities = (
            Facility("existing", 5),
            Facility("upgrade", 6, kind="upgrade", selection_cost=3),
            Facility("create", 10, kind="create", selection_cost=5),
        )
        self.costs = {
            ("d1", "existing"): 1,
            ("d1", "upgrade"): .5,
            ("d1", "create"): 2,
            ("d2", "create"): 1,
        }

    def instance(self, budget, equity_epsilon=None):
        return ExactReferenceInstance(self.demands, self.facilities, self.costs, budget=budget, max_access_cost=3, equity_epsilon=equity_epsilon)

    def test_capacity_budget_and_demand_conservation(self):
        result = solve_exact_reference(self.instance(3))
        self.assertTrue(result.is_optimal, result.message)
        self.assertEqual(result.selected_facilities, ("upgrade",))
        self.assertLessEqual(result.total_selection_cost, 3)
        self.assertLessEqual(sum(amount for (demand, facility), amount in result.assignments.items() if facility == "existing"), 5 + 1e-7)
        self.assertLessEqual(sum(amount for (demand, facility), amount in result.assignments.items() if facility == "upgrade"), 6 + 1e-7)
        for demand in self.demands:
            served = sum(amount for (demand_id, _), amount in result.assignments.items() if demand_id == demand.id)
            self.assertAlmostEqual(served + result.unmet[demand.id], demand.demand, places=7)
        self.assertAlmostEqual(result.vulnerability_weighted_unmet, 7.0, places=7)

    def test_unselected_candidates_cannot_receive_assignment_and_max_access_is_enforced(self):
        result = solve_exact_reference(self.instance(0))
        self.assertTrue(result.is_optimal, result.message)
        self.assertEqual(result.selected_facilities, ())
        self.assertFalse(any(facility != "existing" for _, facility in result.assignments))
        self.assertAlmostEqual(result.unmet["d2"], 7.0)

    def test_epsilon_sweep_is_deterministic_and_retains_infeasible_cases(self):
        first = epsilon_reference_sweep(self.instance(5), budgets=(3, 5), equity_epsilons=(None, 0, 7))
        second = epsilon_reference_sweep(self.instance(5), budgets=(3, 5), equity_epsilons=(None, 0, 7))
        self.assertEqual(first, second)
        self.assertEqual(len(first), 6)
        self.assertTrue(any(result.status == "infeasible" for result in first))
        feasible = [result for result in first if result.is_optimal and result.total_selection_cost == 5]
        self.assertTrue(feasible)
        self.assertAlmostEqual(feasible[0].vulnerability_weighted_unmet, 0.0)

    def test_non_optimal_status_is_not_called_optimal(self):
        result = solve_exact_reference(self.instance(3), time_limit_seconds=1e-9)
        self.assertFalse(result.is_optimal and result.status != "optimal")

    def test_exact_reference_computes_cvar_p90(self):
        result = solve_exact_reference(self.instance(5))
        self.assertTrue(result.is_optimal)
        self.assertIsNotNone(result.cvar_access_cost_p90)
        self.assertIsNotNone(result.p90_access_cost)
        self.assertEqual(result.policy, "weighted_scalar")

    def test_lexicographic_exact_reference_matches_two_stage_policy(self):
        from engine.exact_reference import solve_lexicographic_exact_reference
        lex_res = solve_lexicographic_exact_reference(self.instance(5))
        self.assertTrue(lex_res.is_optimal)
        self.assertEqual(lex_res.policy, "lexicographic_U_then_C")
        self.assertAlmostEqual(lex_res.vulnerability_weighted_unmet, 0.0)
        self.assertIsNotNone(lex_res.total_access_cost)
        self.assertIsNotNone(lex_res.cvar_access_cost_p90)


class ExactReferenceValidationTests(unittest.TestCase):
    def test_unknown_ids_are_rejected_before_solver(self):
        instance = ExactReferenceInstance((DemandPoint("d", 1),), (Facility("f", 1),), {("other", "f"): 1}, budget=0)
        with self.assertRaises(ValueError):
            solve_exact_reference(instance)


if __name__ == "__main__":
    unittest.main()
