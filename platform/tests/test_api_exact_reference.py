"""Pure adapter tests for the intentionally reduced exact-reference endpoint."""

from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from api.main import solve_exact_reference_payload
from engine.exact_reference import SCIPY_MILP_AVAILABLE


def sample_payload():
    return {
        "demands": [{"id": "d1", "demand": 8, "vulnerability": 2}, {"id": "d2", "demand": 7}],
        "facilities": [
            {"id": "existing", "capacity": 5, "kind": "fixed"},
            {"id": "upgrade", "capacity": 6, "kind": "upgrade", "selection_cost": 3},
        ],
        "access_costs": [
            {"demand_id": "d1", "facility_id": "existing", "cost": 1},
            {"demand_id": "d1", "facility_id": "upgrade", "cost": .5},
        ],
        "budget": 3,
        "max_access_cost": 3,
        "equity_epsilon": 20,
    }


class ExactReferenceAdapterValidationTests(unittest.TestCase):
    def test_rejects_more_than_25_demands_before_solver(self):
        payload = sample_payload()
        payload["demands"] = [{"id": f"d{i}", "demand": 1} for i in range(26)]
        with self.assertRaises(ValueError):
            solve_exact_reference_payload(payload)

    def test_rejects_unsupported_facility_kind_before_solver(self):
        payload = sample_payload()
        payload["facilities"][0]["kind"] = "connect"
        with self.assertRaises(ValueError):
            solve_exact_reference_payload(payload)


@unittest.skipUnless(SCIPY_MILP_AVAILABLE, "SciPy optimize.milp is not installed")
class ExactReferenceAdapterSolveTests(unittest.TestCase):
    def test_result_is_json_safe_and_honestly_scoped(self):
        result = solve_exact_reference_payload(sample_payload())
        self.assertIsInstance(result["assignments"], list)
        self.assertIn("not a FUR result", result["note"])
        self.assertEqual(result["objective_weights"], {"unmet_weight": 1.0, "access_weight": 1.0})
        self.assertIn(result["status"], {"optimal", "infeasible", "limit_reached"})
        self.assertIn("cvar_access_cost_p90", result)
        self.assertIn("p90_access_cost", result)

    def test_lexicographic_policy_in_api_payload(self):
        payload = sample_payload()
        payload["policy"] = "lexicographic"
        result = solve_exact_reference_payload(payload)
        self.assertEqual(result["policy"], "lexicographic_U_then_C")
        self.assertTrue(result["success"])
        self.assertIn("cvar_access_cost_p90", result)


if __name__ == "__main__":
    unittest.main()
