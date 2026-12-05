from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.scenario_delta import ScenarioDeltaReport, compare_portfolio_scenarios
from engine.portfolio import (
    SCIPY_LINPROG_AVAILABLE,
    ExistingFacility,
    PortfolioCandidate,
    PortfolioDemand,
    PortfolioInstance,
)


@unittest.skipUnless(SCIPY_LINPROG_AVAILABLE, "SciPy optimize.linprog is required")
class ScenarioDeltaTests(unittest.TestCase):
    def setUp(self):
        self.instance = PortfolioInstance(
            demands=(PortfolioDemand("d1", 10, 1.0), PortfolioDemand("d2", 10, 2.0)),
            existing_facilities=(ExistingFacility("park_a", 5),),
            candidates=(
                PortfolioCandidate("c_create", "create", "new_park", 10, 4.0),
                PortfolioCandidate("c_upgrade", "upgrade", "park_a", 5, 2.0),
            ),
            sparse_od={
                ("d1", "park_a"): 100,
                ("d2", "park_a"): 200,
                ("d1", "new_park"): 50,
                ("d2", "new_park"): 80,
            },
            access_threshold=300,
        )

    def test_compare_portfolio_scenarios_reduction_in_unmet(self):
        report = compare_portfolio_scenarios(self.instance, ["c_create"])
        self.assertIsInstance(report, ScenarioDeltaReport)
        self.assertEqual(report.selected_candidate_ids, ("c_create",))
        self.assertEqual(report.investment_cost_q, 4.0)
        self.assertGreaterEqual(report.baseline_unmet_u, report.intervention_unmet_u)
        self.assertGreater(report.delta_unmet_u, 0.0)
        self.assertGreater(report.pct_reduction_unmet_u, 0.0)
        self.assertGreater(report.investment_efficiency_ratio, 0.0)
        self.assertGreater(report.newly_served_demand_pop, 0.0)
        self.assertEqual(len(report.facilities), 2)  # park_a and c_create

        data = report.to_dict()
        self.assertIn("objectives_delta", data)
        self.assertIn("equity_delta", data)
        self.assertIn("policy_impact", data)


if __name__ == "__main__":
    unittest.main()
