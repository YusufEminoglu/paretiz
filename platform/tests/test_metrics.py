from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.metrics import (
    calculate_generational_distance,
    calculate_hypervolume_2d,
    calculate_igd_plus,
    calculate_inverted_generational_distance,
    calculate_jaccard_similarity,
    calculate_spacing_metric,
    evaluate_multi_seed_quality,
)
from engine.nsga2_runner import NSGA2SeedDiagnostic, NSGA2Solution


class MetricsUnitTests(unittest.TestCase):
    def test_hypervolume_2d_exact(self):
        # Reference point at (10, 10)
        # Point (2, 8): area = (10 - 2) * (10 - 8) = 8 * 2 = 16
        # Point (6, 4): area from y=8 to y=4 is (10 - 6) * (8 - 4) = 4 * 4 = 16
        # Point (8, 2): area from y=4 to y=2 is (10 - 8) * (4 - 2) = 2 * 2 = 4
        # Total HV = 16 + 16 + 4 = 36.0
        points = [(2.0, 8.0), (6.0, 4.0), (8.0, 2.0)]
        ref = (10.0, 10.0)
        hv = calculate_hypervolume_2d(points, ref)
        self.assertAlmostEqual(hv, 36.0)

    def test_hypervolume_empty_or_beyond_reference(self):
        self.assertEqual(calculate_hypervolume_2d([], (10.0, 10.0)), 0.0)
        self.assertEqual(calculate_hypervolume_2d([(12.0, 12.0)], (10.0, 10.0)), 0.0)

    def test_gd_and_igd_metrics(self):
        ref_front = [[1.0, 5.0], [3.0, 3.0], [5.0, 1.0]]
        obt_front = [[1.0, 5.0], [3.0, 3.0], [5.0, 1.0]]
        gd = calculate_generational_distance(obt_front, ref_front)
        igd = calculate_inverted_generational_distance(obt_front, ref_front)
        igd_plus = calculate_igd_plus(obt_front, ref_front)
        self.assertAlmostEqual(gd, 0.0)
        self.assertAlmostEqual(igd, 0.0)
        self.assertAlmostEqual(igd_plus, 0.0)

        # Shifted front: [2.0, 6.0] vs [1.0, 5.0] -> distance = sqrt(1+1) = sqrt(2)
        obt_shifted = [[2.0, 6.0], [4.0, 4.0], [6.0, 2.0]]
        igd_shifted = calculate_inverted_generational_distance(obt_shifted, ref_front)
        self.assertGreater(igd_shifted, 0.0)

    def test_spacing_metric(self):
        # Perfectly uniform spacing: distances between consecutive points are equal
        uniform_front = [[1.0, 9.0], [3.0, 7.0], [5.0, 5.0], [7.0, 3.0], [9.0, 1.0]]
        s_uniform = calculate_spacing_metric(uniform_front)
        self.assertAlmostEqual(s_uniform, 0.0)

        # Non-uniform front
        non_uniform = [[1.0, 10.0], [1.1, 9.9], [5.0, 5.0], [9.0, 1.0]]
        s_non_uniform = calculate_spacing_metric(non_uniform)
        self.assertGreater(s_non_uniform, 0.0)

    def test_jaccard_similarity(self):
        self.assertEqual(calculate_jaccard_similarity(["a", "b"], ["a", "b"]), 1.0)
        self.assertEqual(calculate_jaccard_similarity(["a", "b"], ["b", "c"]), 1.0 / 3.0)
        self.assertEqual(calculate_jaccard_similarity([], []), 1.0)
        self.assertEqual(calculate_jaccard_similarity(["a"], ["b"]), 0.0)

    def test_multi_seed_quality_summary(self):
        diagnostics = [
            NSGA2SeedDiagnostic(101, "completed", 0.5, 60, 0.9, 0, 12, 2),
            NSGA2SeedDiagnostic(202, "completed", 0.5, 60, 0.8, 0, 12, 2),
        ]
        s1 = NSGA2Solution(101, ("c1",), (10.0, 20.0, 30.0), True, 0.0, "solved")
        s2 = NSGA2Solution(101, ("c2",), (5.0, 25.0, 40.0), True, 0.0, "solved")
        s3 = NSGA2Solution(202, ("c1",), (10.0, 20.0, 30.0), True, 0.0, "solved")
        s4 = NSGA2Solution(202, ("c2", "c3"), (4.0, 30.0, 50.0), True, 0.0, "solved")

        quality = evaluate_multi_seed_quality(diagnostics, [s1, s2, s3, s4], [s1, s2, s4])
        self.assertEqual(quality.seed_count, 2)
        self.assertEqual(quality.total_evaluations, 120)
        self.assertAlmostEqual(quality.mean_feasible_ratio, 0.85)
        self.assertEqual(quality.combined_front_size, 3)
        self.assertIsNotNone(quality.hypervolume_2d_uc)
        self.assertIn("101-202", quality.jaccard_stability_matrix)


if __name__ == "__main__":
    unittest.main()
