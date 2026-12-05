from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.equity import (
    SpatialEquityReport,
    calculate_atkinson_index,
    calculate_cumulative_accessibility,
    calculate_weighted_gini,
    evaluate_spatial_equity,
)


class SpatialEquityTests(unittest.TestCase):
    def test_weighted_gini_perfect_equality_and_inequality(self):
        # All individuals have identical travel time -> Gini = 0
        self.assertAlmostEqual(calculate_weighted_gini([300.0, 300.0, 300.0], [10, 10, 10]), 0.0)

        # Unequal distribution
        gini = calculate_weighted_gini([100.0, 200.0, 1000.0], [10, 10, 10])
        self.assertGreater(gini, 0.0)
        self.assertLessEqual(gini, 1.0)

    def test_atkinson_index_properties(self):
        values = [100.0, 200.0, 500.0, 1000.0]
        weights = [1.0, 1.0, 1.0, 1.0]
        a_05 = calculate_atkinson_index(values, weights, epsilon=0.5)
        a_10 = calculate_atkinson_index(values, weights, epsilon=1.0)
        a_20 = calculate_atkinson_index(values, weights, epsilon=2.0)
        self.assertGreaterEqual(a_05, 0.0)
        self.assertGreaterEqual(a_10, a_05)  # Higher inequality aversion -> higher Atkinson index
        self.assertGreaterEqual(a_20, a_10)

    def test_cumulative_accessibility(self):
        # 3 groups: 10 pop reached at 200s, 20 pop at 500s, 10 pop at 800s (total 50 pop)
        served = [(10.0, 200.0), (20.0, 500.0), (10.0, 800.0)]
        reach = calculate_cumulative_accessibility(served, total_demand=50.0)
        self.assertAlmostEqual(reach[300], 20.0)   # 10/50 = 20% within 5 min (300s)
        self.assertAlmostEqual(reach[600], 60.0)   # 30/50 = 60% within 10 min (600s)
        self.assertAlmostEqual(reach[900], 80.0)   # 40/50 = 80% within 15 min (900s)
        self.assertAlmostEqual(reach[1200], 80.0)

    def test_evaluate_spatial_equity_report(self):
        demands = [("d1", 10.0, 1.0), ("d2", 20.0, 1.5)]
        allocs = [("d1", "f1", 10.0, 300.0), ("d2", "f1", 10.0, 450.0)]
        report = evaluate_spatial_equity(demands, allocs)
        self.assertIsInstance(report, SpatialEquityReport)
        self.assertEqual(report.total_demand_evaluated, 30.0)
        self.assertEqual(report.served_demand, 20.0)
        self.assertEqual(report.unserved_demand, 10.0)
        self.assertIsNotNone(report.mean_access_cost_served_s)
        self.assertIn("300", report.to_dict()["cumulative_reach_pct"])


if __name__ == "__main__":
    unittest.main()
