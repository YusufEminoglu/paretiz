from pathlib import Path
import os
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

import geopandas as gpd
from shapely.geometry import LineString, Point

from engine.network_od import NetworkODValidationError, ODConfig, prepare_sparse_candidate_od


def synthetic_network(include_accessibility=False):
    rows = {
        "edge_id": ["e1", "e2"], "u": [1, 2], "v": [2, 3],
        "length_m": [10.0, 10.0], "slope_pct": [0.0, 0.0],
        "passable_N0_undisrupted": [True, True],
        "passable_N1_degraded": [True, True],
        "passable_N2_closure": [True, False],
        "cost_s_N0_undisrupted": [10.0, 10.0],
        "cost_s_N1_degraded": [20.0, 20.0],
        "cost_s_N2_closure": [30.0, 30.0],
        "geometry": [LineString([(0, 0), (10, 0)]), LineString([(10, 0), (20, 0)])],
    }
    if include_accessibility:
        rows["steps"] = [0, 0]
        rows["surface_quality"] = ["good", "good"]
    return gpd.GeoDataFrame(rows, crs="EPSG:5253")


def synthetic_demands(*points):
    return gpd.GeoDataFrame({"building_id": [f"d{i}" for i in range(len(points))], "geometry": list(points)}, crs="EPSG:5253")


def synthetic_candidates(*points):
    return gpd.GeoDataFrame({"candidate_id": [f"c{i}" for i in range(len(points))], "geometry": list(points)}, crs="EPSG:5253")


class NetworkODTests(unittest.TestCase):
    def test_adult_routes_only_sparse_threshold_pairs(self):
        result = prepare_sparse_candidate_od(synthetic_network(), synthetic_demands(Point(0, 0)), synthetic_candidates(Point(20, 0)), ODConfig("adult", max_access_cost_s=100, snap_threshold_m=1))
        self.assertEqual(result.status, "prepared")
        self.assertEqual(len(result.pairs), 1)
        self.assertEqual(result.pairs[0].building_id, "d0")
        self.assertEqual(result.pairs[0].candidate_id, "c0")
        self.assertTrue(result.metadata["not_a_full_fur_result"])

    def test_snap_threshold_returns_rejection_reason(self):
        result = prepare_sparse_candidate_od(synthetic_network(), synthetic_demands(Point(999, 0)), synthetic_candidates(Point(20, 0)), ODConfig("adult", snap_threshold_m=5))
        self.assertEqual(result.status, "prepared_no_reachable_pairs")
        self.assertEqual(result.demand_snaps[0].reason, "snap_distance_exceeds_threshold")

    def test_connector_cost_is_included_in_threshold(self):
        result = prepare_sparse_candidate_od(synthetic_network(), synthetic_demands(Point(1, 0)), synthetic_candidates(Point(20, 0)), ODConfig("adult", max_access_cost_s=16, snap_threshold_m=2))
        self.assertEqual(result.status, "prepared_no_reachable_pairs")

    def test_asymmetric_direction_has_no_reverse_origin_path(self):
        result = prepare_sparse_candidate_od(synthetic_network(), synthetic_demands(Point(20, 0)), synthetic_candidates(Point(0, 0)), ODConfig("adult", max_access_cost_s=100, snap_threshold_m=1))
        self.assertEqual(result.status, "prepared_no_reachable_pairs")

    def test_non_boolean_passability_is_excluded(self):
        network = synthetic_network()
        network["passable_N0_undisrupted"] = network["passable_N0_undisrupted"].astype(object)
        network.loc[0, "passable_N0_undisrupted"] = "yes"
        result = prepare_sparse_candidate_od(network, synthetic_demands(Point(0, 0)), synthetic_candidates(Point(20, 0)), ODConfig("adult", max_access_cost_s=100, snap_threshold_m=1))
        self.assertEqual(result.status, "prepared_no_reachable_pairs")
        self.assertEqual(result.metadata["edge_exclusion_audit"]["excluded_non_boolean_passability"], 1)

    def test_n2_passability_blocks_route(self):
        result = prepare_sparse_candidate_od(synthetic_network(), synthetic_demands(Point(0, 0)), synthetic_candidates(Point(20, 0)), ODConfig("adult", scenario="N2_closure", max_access_cost_s=100, snap_threshold_m=1))
        self.assertEqual(result.status, "prepared_no_reachable_pairs")

    def test_n1_generic_degradation_ratio_increases_profile_cost(self):
        network = synthetic_network()
        demands, candidates = synthetic_demands(Point(0, 0)), synthetic_candidates(Point(20, 0))
        n0 = prepare_sparse_candidate_od(network, demands, candidates, ODConfig("adult", scenario="N0_undisrupted", max_access_cost_s=100, snap_threshold_m=1))
        n1 = prepare_sparse_candidate_od(network, demands, candidates, ODConfig("adult", scenario="N1_degraded", max_access_cost_s=100, snap_threshold_m=100))
        self.assertGreater(n1.pairs[0].network_cost_s, n0.pairs[0].network_cost_s)
        self.assertAlmostEqual(n1.pairs[0].network_cost_s, n0.pairs[0].network_cost_s * 2)

    def test_wheelchair_fails_closed_when_a06_fields_absent(self):
        result = prepare_sparse_candidate_od(synthetic_network(), synthetic_demands(Point(0, 0)), synthetic_candidates(Point(20, 0)), ODConfig("wheelchair"))
        self.assertEqual(result.status, "blocked_missing_critical_edge_attributes")
        self.assertIn("surface_quality", result.metadata["blocked_reason"])

    def test_export_sparse_od_manifest_and_parquet(self):
        from engine.network_od import export_sparse_od_manifest, export_sparse_od_parquet
        import tempfile
        result = prepare_sparse_candidate_od(synthetic_network(), synthetic_demands(Point(0, 0)), synthetic_candidates(Point(20, 0)), ODConfig("adult", max_access_cost_s=100, snap_threshold_m=1))
        manifest = export_sparse_od_manifest(result, source_hashes={"a06": "dummy_sha256"})
        self.assertEqual(manifest["manifest_version"], "1.0.0")
        self.assertEqual(manifest["pair_count"], 1)
        self.assertEqual(manifest["demands_snapped"], 1)
        self.assertEqual(manifest["candidates_snapped"], 1)
        self.assertEqual(manifest["analysis_crs"], "EPSG:5253")
        self.assertIn("pairs_summary", manifest)
        self.assertEqual(manifest["source_hashes"]["a06"], "dummy_sha256")
        self.assertEqual(len(manifest["records"]), 1)
        self.assertEqual(result.demand_snaps[0].provenance, "representative_point_on_surface")
        self.assertIsNotNone(result.demand_snaps[0].access_point_x)

        test_artifact_root = Path(__file__).resolve().parents[1] / ".local"
        test_artifact_root.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(suffix=".parquet", dir=test_artifact_root, delete=False) as handle:
            out_path = Path(handle.name)
        try:
            saved = export_sparse_od_parquet(result, out_path)
            self.assertTrue(saved.exists())
            self.assertGreater(saved.stat().st_size, 0)
        finally:
            out_path.unlink(missing_ok=True)

    def test_input_bounds_require_explicit_screening(self):
        with self.assertRaises(NetworkODValidationError):
            prepare_sparse_candidate_od(synthetic_network(), synthetic_demands(Point(0, 0), Point(1, 0)), synthetic_candidates(Point(20, 0)), ODConfig("adult", max_demand_rows=1))


class RealDataSmokeTests(unittest.TestCase):
    def test_small_real_a06_a03_a10_smoke(self):
        root = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or Path(__file__).resolve().parents[2]) / "03_data_repository" / "02_interim" / "paper01"
        network = gpd.read_parquet(root / "a06_pedestrian_cost_network.parquet", columns=["edge_id", "u", "v", "length_m", "slope_pct", "passable_N0_undisrupted", "passable_N1_degraded", "passable_N2_closure", "cost_s_N0_undisrupted", "cost_s_N1_degraded", "cost_s_N2_closure", "geometry"])
        candidates = gpd.read_parquet(root / "a10_candidates_create.parquet", columns=["candidate_id", "unit_id", "geometry"]).sort_values("candidate_id").head(1)
        unit_id = candidates.iloc[0].unit_id
        demands = gpd.read_parquet(root / "a03_building_demand.parquet", columns=["building_id", "unit_id", "pop_est", "geometry"])
        demands = demands[(demands["unit_id"] == unit_id) & (demands["pop_est"] > 0)].sort_values("building_id").head(2)
        result = prepare_sparse_candidate_od(network, demands, candidates, ODConfig("adult", max_demand_rows=2, max_candidate_rows=1, max_pairs=2, max_access_cost_s=7200, snap_threshold_m=250))
        self.assertIn(result.status, {"prepared", "prepared_no_reachable_pairs"})
        self.assertEqual(result.metadata["analysis_crs"], "EPSG:5253")


if __name__ == "__main__":
    unittest.main()
