from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.mobility import PROFILE_MODEL_VERSION, PROFILES, edge_cost


class MobilityProfileTests(unittest.TestCase):
    def test_six_versioned_profiles_are_available(self):
        self.assertEqual(PROFILE_MODEL_VERSION, "0.1.0")
        self.assertEqual(set(PROFILES), {"adult", "older_adult", "child", "stroller", "wheelchair", "thermal_sensitive"})

    def test_penalties_are_visible_and_deterministic(self):
        first = edge_cost("adult", length_m=100, slope_pct=4, steps=5, surface_quality="fair", thermal_index=.8, shade_index=.25)
        second = edge_cost("adult", length_m=100, slope_pct=4, steps=5, surface_quality="fair", thermal_index=.8, shade_index=.25)
        self.assertTrue(first.traversable)
        self.assertEqual(first, second)
        self.assertGreater(first.weighted_cost_s, first.travel_time_s)
        self.assertGreater(first.components_s["thermal_penalty"], 0)

    def test_wheelchair_fails_closed_when_required_attributes_missing(self):
        result = edge_cost("wheelchair", length_m=30, slope_pct=2, steps=0)
        self.assertFalse(result.traversable)
        self.assertEqual(result.blocked_reason, "missing_required_accessibility_data:surface_quality")

    def test_thermal_profile_fails_closed_when_thermal_data_missing(self):
        result = edge_cost("thermal_sensitive", length_m=30, slope_pct=2, steps=0, surface_quality="good", thermal_index=.4)
        self.assertFalse(result.traversable)
        self.assertEqual(result.blocked_reason, "missing_required_thermal_data:shade_index")

    def test_steps_and_steep_slope_block_restricted_profiles(self):
        self.assertEqual(edge_cost("stroller", length_m=30, slope_pct=2, steps=1, surface_quality="good").blocked_reason, "steps_not_allowed_for_profile")
        self.assertEqual(edge_cost("wheelchair", length_m=30, slope_pct=6, steps=0, surface_quality="good", thermal_index=.1, shade_index=.5).blocked_reason, "slope_exceeds_profile_limit")

    def test_noncritical_missing_data_is_explicit(self):
        result = edge_cost("adult", length_m=20)
        self.assertTrue(result.traversable)
        self.assertIn("missing_slope_assumed_flat", result.warnings)
        self.assertIn("missing_thermal_assumed_neutral", result.warnings)

    def test_invalid_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            edge_cost("adult", length_m=-1)
        with self.assertRaises(ValueError):
            edge_cost("adult", length_m=1, shade_index=1.1)


class ScenarioValidationTests(unittest.TestCase):
    def test_planning_mode_catalog_and_validation(self):
        from engine.scenarios import PLANNING_MODE_CATALOG, PLANNING_MODES, validate_scenario
        self.assertEqual(PLANNING_MODES, {"everyday_accessibility", "emergency_assembly"})
        self.assertEqual(len(PLANNING_MODE_CATALOG), 2)
        
        valid = validate_scenario({
            "name": "Test Senaryo",
            "profile_id": "adult",
            "budget_proxy": 100,
            "planning_mode": "everyday_accessibility",
            "intervention_types": ["create", "upgrade"],
            "seeds": [101] * 10,
        })
        self.assertTrue(valid["valid"])
        self.assertEqual(valid["errors"], [])

        invalid_mode = validate_scenario({
            "name": "Test Senaryo",
            "profile_id": "adult",
            "budget_proxy": 100,
            "planning_mode": "unsupported_mode",
            "intervention_types": ["create"],
            "seeds": [101] * 10,
        })
        self.assertFalse(invalid_mode["valid"])
        self.assertTrue(any(err["field"] == "planning_mode" for err in invalid_mode["errors"]))


if __name__ == "__main__":
    unittest.main()
