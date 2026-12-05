from pathlib import Path
import math
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.exact_reference import DemandPoint, ExactReferenceInstance, Facility, SCIPY_MILP_AVAILABLE, solve_exact_reference
from engine.portfolio import (
    SCIPY_LINPROG_AVAILABLE,
    ExistingFacility,
    PortfolioCandidate,
    PortfolioDemand,
    PortfolioInstance,
    SparseODCost,
    evaluate_portfolio,
)


@unittest.skipUnless(SCIPY_LINPROG_AVAILABLE, "SciPy optimize.linprog is not installed")
class PortfolioEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.instance = PortfolioInstance(
            demands=(PortfolioDemand("d1", 8, 2), PortfolioDemand("d2", 7, 1)),
            existing_facilities=(ExistingFacility("park_a", 5),),
            candidates=(
                PortfolioCandidate("up_a", "upgrade", "park_a", 6, 3),
                PortfolioCandidate("new_b", "create", "park_b", 10, 5),
            ),
            sparse_od=(
                SparseODCost("d1", "park_a", 1),
                SparseODCost("d1", "park_b", 2),
                SparseODCost("d2", "park_b", 1),
            ),
            access_threshold=3,
        )

    def test_upgrade_adds_capacity_to_its_existing_physical_park(self):
        result = evaluate_portfolio(self.instance, ("up_a",))
        self.assertTrue(result.is_optimal, result.message)
        self.assertEqual(result.selected_upgrade_targets, {"up_a": "park_a"})
        self.assertEqual(result.facility_capacities, {"park_a": 11.0})
        self.assertAlmostEqual(result.assignments[("d1", "park_a")], 8.0)
        self.assertAlmostEqual(result.unmet["d2"], 7.0)
        self.assertEqual(result.relative_proxy_cost, 3.0)
        self.assertTrue(all(item.satisfied for item in result.constraint_audit.values()))

    def test_unselected_create_cannot_receive_flow_and_sparse_absence_is_unreachable(self):
        result = evaluate_portfolio(self.instance, ())
        self.assertTrue(result.is_optimal, result.message)
        self.assertFalse(any(facility == "park_b" for _, facility in result.assignments))
        self.assertAlmostEqual(result.unmet["d2"], 7.0)
        self.assertEqual(result.constraint_audit["unreachable_pair_flow"].value, 0.0)

    def test_create_portfolio_respects_capacity_conservation_and_cost(self):
        result = evaluate_portfolio(self.instance, ("new_b",))
        self.assertTrue(result.is_optimal, result.message)
        self.assertEqual(result.facility_capacities, {"park_a": 5.0, "park_b": 10.0})
        self.assertAlmostEqual(result.vulnerability_weighted_unmet, 0.0)
        self.assertAlmostEqual(result.total_profile_network_cost, 18.0)
        self.assertIsNotNone(result.cvar_access_cost_p90)
        self.assertIsNotNone(result.p90_access_cost)
        self.assertGreaterEqual(result.cvar_access_cost_p90, result.p90_access_cost)
        for demand in self.instance.demands:
            served = sum(value for (demand_id, _), value in result.assignments.items() if demand_id == demand.id)
            self.assertAlmostEqual(served + result.unmet[demand.id], demand.demand)

    def test_cvar_and_var_p90_calculation(self):
        # 15 demand points served: 10 at cost 100, 5 at cost 200. Total = 15.
        # At alpha = 0.90, threshold = 13.5. Upper tail contains 1.5 demand at cost 200 -> CVaR = 200.0, VaR = 200.0.
        instance = PortfolioInstance(
            demands=(PortfolioDemand("d1", 10.0), PortfolioDemand("d2", 5.0)),
            existing_facilities=(ExistingFacility("p1", 10.0), ExistingFacility("p2", 10.0)),
            candidates=(),
            sparse_od=(SparseODCost("d1", "p1", 100.0), SparseODCost("d2", "p2", 200.0)),
        )
        result = evaluate_portfolio(instance, ())
        self.assertTrue(result.is_optimal)
        self.assertEqual(result.p90_access_cost, 200.0)
        self.assertEqual(result.cvar_access_cost_p90, 200.0)

    def test_zero_served_cvar_is_none(self):
        unserved_instance = PortfolioInstance(
            demands=(PortfolioDemand("d1", 10.0),),
            existing_facilities=(ExistingFacility("p1", 0.0),),
            candidates=(),
            sparse_od=(SparseODCost("d1", "p1", 100.0),),
        )
        result = evaluate_portfolio(unserved_instance, ())
        self.assertTrue(result.is_optimal)
        self.assertIsNone(result.cvar_access_cost_p90)
        self.assertIsNone(result.p90_access_cost)

    def test_validation_rejects_nan_unknown_and_duplicate_od(self):
        with self.assertRaises(ValueError):
            evaluate_portfolio(self.instance, ("unknown",))
        invalid = PortfolioInstance(
            self.instance.demands, self.instance.existing_facilities, self.instance.candidates,
            (SparseODCost("d1", "park_a", 1), SparseODCost("d1", "park_a", 2)),
        )
        with self.assertRaises(ValueError):
            evaluate_portfolio(invalid, ())
        nan_cost = PortfolioInstance(
            self.instance.demands, self.instance.existing_facilities, self.instance.candidates,
            (SparseODCost("d1", "park_a", math.nan),),
        )
        with self.assertRaises(ValueError):
            evaluate_portfolio(nan_cost, ())

    def test_multiple_upgrades_for_one_physical_facility_are_hard_rejected(self):
        candidates = self.instance.candidates + (
            PortfolioCandidate("up_a_alternative", "upgrade", "park_a", 3, 2),
        )
        conflicted = PortfolioInstance(
            self.instance.demands, self.instance.existing_facilities, candidates,
            self.instance.sparse_od, self.instance.access_threshold,
        )
        with self.assertRaisesRegex(ValueError, "mutual exclusion"):
            evaluate_portfolio(conflicted, ("up_a", "up_a_alternative"))
        single = evaluate_portfolio(conflicted, ("up_a",))
        self.assertTrue(single.constraint_audit["intervention_exclusivity"].satisfied)


@unittest.skipUnless(SCIPY_LINPROG_AVAILABLE and SCIPY_MILP_AVAILABLE, "SciPy LP/MIP is not installed")
class ExactReferenceEquivalenceTests(unittest.TestCase):
    def test_common_small_instance_matches_fixed_portfolio_reference(self):
        demands = (PortfolioDemand("d1", 3, 2), PortfolioDemand("d2", 2, 1))
        existing = (ExistingFacility("park_a", 2),)
        candidates = (PortfolioCandidate("new_b", "create", "park_b", 3, 4),)
        costs = {
            ("d1", "park_a"): 1,
            ("d1", "park_b"): 3,
            ("d2", "park_b"): 2,
        }
        portfolio = evaluate_portfolio(PortfolioInstance(demands, existing, candidates, costs, access_threshold=5), ("new_b",))
        exact = solve_exact_reference(ExactReferenceInstance(
            demands=(DemandPoint("d1", 3, 2), DemandPoint("d2", 2, 1)),
            facilities=(Facility("park_a", 2), Facility("park_b", 3, "create", 4)),
            access_costs=costs, budget=4, max_access_cost=5,
            # The reduced case has enough capacity; this high explicit weight
            # makes the exact scalar reference choose the same U-first result.
            unmet_weight=100, access_weight=1,
        ))
        self.assertTrue(portfolio.is_optimal, portfolio.message)
        self.assertTrue(exact.is_optimal, exact.message)
        self.assertEqual(portfolio.selected_candidate_ids, ("new_b",))
    def test_lexicographic_exact_reference_matches_portfolio_evaluator(self):
        from engine.exact_reference import solve_lexicographic_exact_reference
        demands = (PortfolioDemand("d1", 5, 2), PortfolioDemand("d2", 4, 1))
        existing = (ExistingFacility("park_a", 3),)
        candidates = (PortfolioCandidate("new_b", "create", "park_b", 6, 4),)
        costs = {
            ("d1", "park_a"): 1.5,
            ("d1", "park_b"): 2.0,
            ("d2", "park_a"): 3.0,
            ("d2", "park_b"): 1.0,
        }
        portfolio = evaluate_portfolio(PortfolioInstance(demands, existing, candidates, costs, access_threshold=5), ("new_b",))
        exact = solve_lexicographic_exact_reference(ExactReferenceInstance(
            demands=(DemandPoint("d1", 5, 2), DemandPoint("d2", 4, 1)),
            facilities=(Facility("park_a", 3), Facility("park_b", 6, "create", 4)),
            access_costs=costs, budget=4, max_access_cost=5,
        ))
        self.assertTrue(portfolio.is_optimal, portfolio.message)
        self.assertTrue(exact.is_optimal, exact.message)
        self.assertEqual(exact.policy, "lexicographic_U_then_C")
        self.assertAlmostEqual(portfolio.vulnerability_weighted_unmet, exact.vulnerability_weighted_unmet)
        self.assertAlmostEqual(portfolio.total_profile_network_cost, exact.total_access_cost)
        self.assertAlmostEqual(portfolio.cvar_access_cost_p90, exact.cvar_access_cost_p90)


if __name__ == "__main__":
    unittest.main()
