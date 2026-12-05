"""Pareto quality metrics kept in scope (moved out of the archived test_advanced_models.py)."""

from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.metrics import calculate_deb_spread, calculate_hypervolume_nd, calculate_set_coverage


class ExtendedParetoMetricTests(unittest.TestCase):
    def test_advanced_pareto_metrics(self):
        front_a = [[0.2, 0.8], [0.5, 0.5], [0.8, 0.2]]
        front_b = [[0.3, 0.9], [0.6, 0.6], [0.9, 0.3]]
        self.assertGreater(calculate_hypervolume_nd(front_a, [1.1, 1.1]), 0.0)
        self.assertGreaterEqual(calculate_set_coverage(front_a, front_b), 0.0)
        self.assertIsNotNone(calculate_deb_spread(front_a))


if __name__ == "__main__":
    unittest.main()
