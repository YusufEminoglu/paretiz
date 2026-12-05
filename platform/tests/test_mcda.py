from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.mcda import MCDACandidateSolution, run_topsis_compromise_ranking


class MCDATests(unittest.TestCase):
    def test_topsis_ranking_structure_and_bounds(self):
        solutions = [
            MCDACandidateSolution("sol_1", ("c1",), 10.0, 50.0, 100.0, 500.0),
            MCDACandidateSolution("sol_2", ("c2",), 5.0, 70.0, 120.0, 600.0),
            MCDACandidateSolution("sol_3", ("c1", "c2"), 2.0, 30.0, 80.0, 1000.0),
        ]
        report = run_topsis_compromise_ranking(solutions)
        self.assertEqual(report.method, "topsis")
        self.assertEqual(len(report.rankings), 3)
        self.assertEqual(report.rankings[0].rank, 1)
        self.assertEqual(report.rankings[1].rank, 2)
        self.assertEqual(report.rankings[2].rank, 3)
        for item in report.rankings:
            self.assertGreaterEqual(item.closeness_score, 0.0)
            self.assertLessEqual(item.closeness_score, 1.0)
            self.assertGreaterEqual(item.dist_to_ideal, 0.0)
            self.assertGreaterEqual(item.dist_to_anti_ideal, 0.0)

    def test_topsis_weight_sensitivity(self):
        # Two solutions:
        # A: very low unmet demand U=1, high cost C=100
        # B: high unmet demand U=100, very low cost C=1
        solutions = [
            MCDACandidateSolution("sol_A", ("c1",), 1.0, 100.0, 50.0, 500.0),
            MCDACandidateSolution("sol_B", ("c2",), 100.0, 1.0, 50.0, 500.0),
        ]
        # When equity (U) is heavily prioritized (90%):
        report_equity = run_topsis_compromise_ranking(solutions, {"U": 0.9, "C": 0.05, "R": 0.025, "Q": 0.025})
        self.assertEqual(report_equity.rankings[0].solution_id, "sol_A")

        # When network cost (C) is heavily prioritized (90%):
        report_cost = run_topsis_compromise_ranking(solutions, {"U": 0.05, "C": 0.9, "R": 0.025, "Q": 0.025})
        self.assertEqual(report_cost.rankings[0].solution_id, "sol_B")

    def test_validation_rejects_empty_solutions(self):
        with self.assertRaises(ValueError):
            run_topsis_compromise_ranking([])


if __name__ == "__main__":
    unittest.main()
