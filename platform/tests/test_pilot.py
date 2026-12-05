from pathlib import Path
import os
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.pilot import PilotConfig, _bind_upgrades_to_physical_parks, run_pilot


class PilotSyntheticTests(unittest.TestCase):
    def test_upgrade_binding_fails_closed_for_ambiguous_geometry(self):
        import geopandas as gpd
        from shapely.geometry import Polygon
        upgrades = gpd.GeoDataFrame({"candidate_id": ["u1"], "geometry": [Polygon([(0, 0), (2, 0), (2, 2), (0, 2)])]}, crs="EPSG:5253")
        parks = gpd.GeoDataFrame({"os_id": ["p1", "p2"], "geometry": [Polygon([(0, 0), (2, 0), (2, 2), (0, 2)]), Polygon([(1, 0), (3, 0), (3, 2), (1, 2)])]}, crs="EPSG:5253")
        bound, rejected = _bind_upgrades_to_physical_parks(gpd, upgrades, parks)
        self.assertEqual(bound, {})
        self.assertIn("ambiguous", rejected["u1"])

    def test_safety_limits_reject_large_pilot(self):
        with self.assertRaises(ValueError):
            run_pilot(Path("."), PilotConfig("KONAK|KULTUR", max_demands=101))


class PilotRealSmokeTests(unittest.TestCase):
    def test_kultur_small_real_pilot_is_explicitly_not_thesis_result(self):
        root = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or Path(__file__).resolve().parents[2])
        result = run_pilot(root, PilotConfig("KONAK|KULTUR", selected_candidate_ids=("CRE03004",), max_demands=2, max_existing_parks=2, max_create_candidates=2, max_upgrade_candidates=1, max_access_cost_s=7200, snap_threshold_m=250))
        self.assertFalse(result.research_result_ready)
        self.assertTrue(result.metadata["pilot_not_thesis_result"])
        self.assertIn(result.status, {"pilot_evaluated", "pilot_evaluation_unsolved", "prepared_no_reachable_pairs"})

    def test_wheelchair_block_is_carried_without_fabricated_routing(self):
        root = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or Path(__file__).resolve().parents[2])
        result = run_pilot(root, PilotConfig("KONAK|KULTUR", profile_id="wheelchair", max_demands=1, max_existing_parks=1, max_create_candidates=1, max_upgrade_candidates=1))
        self.assertEqual(result.status, "blocked_missing_critical_edge_attributes")
        self.assertEqual(result.objectives, {"U": None, "C": None, "R": None, "Q": None})

    def test_planning_mode_and_manifest_hashes_in_pilot(self):
        root = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or Path(__file__).resolve().parents[2])
        result = run_pilot(root, PilotConfig(
            "KONAK|KULTUR",
            planning_mode="emergency_assembly",
            scenario="N1_degraded",
            max_demands=2, max_existing_parks=2, max_create_candidates=1, max_upgrade_candidates=1,
            max_access_cost_s=7200, snap_threshold_m=250,
        ))
        self.assertEqual(result.metadata["planning_mode"], "emergency_assembly")
        self.assertIn("input_manifest_hashes", result.metadata)
        hashes = result.metadata["input_manifest_hashes"]
        self.assertIn("a03_building_demand", hashes)
        self.assertIn("a06_pedestrian_cost_network", hashes)
        self.assertIn("a09_vulnerability_weighted_demand", hashes)
        self.assertEqual(len(hashes["a03_building_demand"]), 64)  # 64-char sha256 hex


if __name__ == "__main__":
    unittest.main()
