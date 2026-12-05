from pathlib import Path
import os
import json
import sys
import unittest
from unittest.mock import patch

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.catalog import OutputCatalog
from engine.dashboard import DashboardData
from engine.registry import InMemoryRunRegistry
from engine.scenarios import PROFILE_CATALOG, preview_edge_cost, validate_scenario
from engine.spatial import SpatialData, SpatialDataUnavailable


class ScenarioTests(unittest.TestCase):
    def test_profile_catalog_is_derived_from_mobility_profiles(self):
        from engine.mobility import PROFILES
        self.assertEqual([profile["id"] for profile in PROFILE_CATALOG], list(PROFILES))
        self.assertEqual([profile["label"] for profile in PROFILE_CATALOG], [profile.label for profile in PROFILES.values()])

    def test_mobility_preview_fails_closed_for_wheelchair(self):
        result = preview_edge_cost({"profile_id": "wheelchair", "length_m": 10, "slope_pct": 2, "steps": 0})
        self.assertFalse(result["traversable"])
        self.assertIn("missing_required_accessibility_data", result["blocked_reason"])

    def test_mobility_preview_fails_closed_for_thermal_profile(self):
        result = preview_edge_cost({"profile_id": "thermal_sensitive", "length_m": 10, "slope_pct": 2, "steps": 0, "surface_quality": "good", "thermal_index": .2})
        self.assertFalse(result["traversable"])
        self.assertIn("missing_required_thermal_data", result["blocked_reason"])

    def test_valid_v1_scenario_is_accepted(self):
        result = validate_scenario({"name": "Low budget", "profile_id": "adult", "budget_proxy": 10, "intervention_types": ["create"]})
        self.assertTrue(result["valid"])

    def test_connect_is_rejected(self):
        result = validate_scenario({"name": "Bad", "profile_id": "adult", "budget_proxy": 10, "include_connect": True})
        self.assertFalse(result["valid"])


class RegistryTests(unittest.TestCase):
    def test_register_never_claims_execution(self):
        record = InMemoryRunRegistry().register({"name": "x"})
        self.assertEqual(record.status, "registered_not_executed")
        self.assertIn("not an optimisation result", record.execution_note)


class CatalogTests(unittest.TestCase):
    def test_catalog_marks_a12_as_prototype(self):
        root = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or Path(__file__).resolve().parents[2])
        catalog = OutputCatalog(root)
        self.assertTrue(catalog.outputs_root.is_relative_to(root.resolve()))
        self.assertEqual(catalog._status_for("a12_pareto_solutions.csv")[0], "prototype_not_final")


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.dashboard = DashboardData(Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or Path(__file__).resolve().parents[2]))

    def test_limit_is_bounded(self):
        self.assertEqual(self.dashboard.validate_limit(1), 1)
        with self.assertRaises(ValueError):
            self.dashboard.validate_limit(251)

    def test_pareto_rows_have_honest_note_and_bound(self):
        response = self.dashboard.pareto_rows(2)
        self.assertEqual(response["returned"], 2)
        self.assertIn("not final", response["note"])

    def test_dashboard_file_guard_rejects_traversal(self):
        with self.assertRaises(ValueError):
            self.dashboard._safe_child(self.dashboard.tables, "../secret.csv", ".csv")

    def test_reproducibility_projection_excludes_raw_sources(self):
        response = self.dashboard.reproducibility(1)
        self.assertEqual(response["returned"], 1)
        self.assertNotIn("sources", response["logs"][0])


class SpatialTests(unittest.TestCase):
    def setUp(self):
        self.spatial = SpatialData(Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or Path(__file__).resolve().parents[2]))

    def test_candidate_request_is_bounded(self):
        self.assertEqual(self.spatial.validate_candidate_request("create", 2000), 2000)
        with self.assertRaises(ValueError):
            self.spatial.validate_candidate_request("create", 2001)
        with self.assertRaises(ValueError):
            self.spatial.validate_candidate_request("connect", 1)

    def test_source_guard_rejects_traversal(self):
        with self.assertRaises(SpatialDataUnavailable):
            self.spatial._source("../a01_fur_boundary.parquet")

    def test_study_area_is_4326_and_has_all_mahalle(self):
        response = self.spatial.study_area()
        self.assertEqual(response["crs"], "EPSG:4326")
        self.assertEqual(response["mahalle_count"], 391)

    def test_candidate_response_respects_limit(self):
        response = self.spatial.candidates("upgrade", 2)
        self.assertEqual(response["returned"], 2)
        self.assertEqual(response["candidates"]["type"], "FeatureCollection")

    def test_layer_catalog_exposes_local_vectors_without_live_osm_dependencies(self):
        layers = {item["id"]: item for item in self.spatial.layer_catalog()["layers"]}
        self.assertTrue(layers["binalar_ibb"]["available"])
        self.assertGreater(layers["binalar_ibb"]["feature_count"], 300000)
        self.assertNotIn("osm_binalar", layers)
        self.assertNotIn("osm_yollar", layers)

    def test_layer_pagination_and_schema_are_bounded(self):
        page = self.spatial.layer("ilce", 2, offset=2)
        self.assertEqual(page["offset"], 2)
        self.assertEqual(page["returned"], 2)
        schema = self.spatial.layer_schema("ilce")
        self.assertEqual(schema["feature_count"], 11)
        self.assertTrue(any(field["name"] == "ADINUMARASI" for field in schema["fields"]))

    def test_real_mahalle_profile_and_ranking(self):
        profile = self.spatial.mahalle_profile("KARABAGLAR|ESENYALI")
        self.assertEqual(profile["properties"]["pop_total"], 7096)
        ranking = self.spatial.mahalle_rankings("pop_total", 3)
        values = [row["value"] for row in ranking["rows"]]
        self.assertEqual(values, sorted(values, reverse=True))

    def test_mahalle_context_uses_real_intersections(self):
        context = self.spatial.mahalle_context("KARABAGLAR|ESENYALI")
        self.assertEqual(context["data_status"], "available")
        self.assertGreater(context["counts"]["binalar_ibb"], 0)
        self.assertGreater(context["counts"]["yollar_ibb"], 0)
        self.assertGreater(context["measurements"]["road_length_km"], 0)

    def test_layer_bbox_and_data_health_are_explicit(self):
        with self.assertRaises(ValueError):
            self.spatial.layer("ilce", 2, bbox="27,38")
        health = self.spatial.data_health()
        self.assertGreaterEqual(health["available"], 80)
        self.assertEqual(health["analytical_crs"], "EPSG:5253")

    def test_osm_live_query_is_kind_and_extent_bounded(self):
        kind, bbox, limit = self.spatial.validate_osm_request("buildings", "27.10,38.40,27.14,38.44", 100)
        self.assertEqual(kind, "buildings")
        self.assertEqual(limit, 100)
        self.assertEqual(len(bbox), 4)
        with self.assertRaises(ValueError):
            self.spatial.validate_osm_request("buildings", "26,38,28,40", 100)
        with self.assertRaises(ValueError):
            self.spatial.validate_osm_request("water", "27.1,38.4,27.11,38.41", 100)

    def test_osm_response_is_converted_to_selectable_geojson(self):
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def read(self):
                return json.dumps({"elements": [{"type": "way", "id": 42, "tags": {"building": "yes", "name": "Test yapı"}, "geometry": [{"lon": 27.14, "lat": 38.42}, {"lon": 27.141, "lat": 38.42}, {"lon": 27.141, "lat": 38.421}]}]}).encode()
        with patch("engine.spatial.urlopen", return_value=FakeResponse()):
            response = self.spatial.osm_layer("buildings", "27.14,38.42,27.15,38.43", 10)
        self.assertEqual(response["returned"], 1)
        feature = response["features"]["features"][0]
        self.assertEqual(feature["properties"]["osm_id"], 42)
        self.assertEqual(feature["geometry"]["type"], "Polygon")
        self.assertIsNotNone(response.get("analytical_bbox_5253"))
        self.assertEqual(len(response["analytical_bbox_5253"]), 4)

    def test_osm_relation_multipolygon_conversion(self):
        relation_payload = {
            "elements": [
                {
                    "type": "relation",
                    "id": 9999,
                    "tags": {"building": "yes", "type": "multipolygon", "name": "Büyük Avlulu Yapı"},
                    "members": [
                        {
                            "type": "way",
                            "ref": 101,
                            "role": "outer",
                            "geometry": [{"lon": 27.140, "lat": 38.420}, {"lon": 27.145, "lat": 38.420}, {"lon": 27.145, "lat": 38.425}, {"lon": 27.140, "lat": 38.425}, {"lon": 27.140, "lat": 38.420}]
                        },
                        {
                            "type": "way",
                            "ref": 102,
                            "role": "inner",
                            "geometry": [{"lon": 27.141, "lat": 38.421}, {"lon": 27.142, "lat": 38.421}, {"lon": 27.142, "lat": 38.422}, {"lon": 27.141, "lat": 38.422}, {"lon": 27.141, "lat": 38.421}]
                        }
                    ]
                }
            ]
        }
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *_): return False
            def read(self):
                return json.dumps(relation_payload).encode()
        with patch("engine.spatial.urlopen", return_value=FakeResponse()):
            response = self.spatial.osm_layer("buildings", "27.14001,38.42001,27.14501,38.42501", 10)
        self.assertEqual(response["returned"], 1)
        feature = response["features"]["features"][0]
        self.assertEqual(feature["id"], "relation/9999")
        self.assertEqual(feature["geometry"]["type"], "Polygon")
        self.assertEqual(len(feature["geometry"]["coordinates"]), 2)  # outer and inner hole

    def test_osm_cache_metadata_and_disk_cache(self):
        metadata = self.spatial.osm_cache_metadata()
        self.assertIn("memory_entries", metadata)
        self.assertIn("disk_entries_count", metadata)
        self.assertIn("total_disk_bytes", metadata)
        self.assertIsInstance(metadata["entries"], list)

    def test_mahalle_context_cache_hit(self):
        first = self.spatial.mahalle_context("KARABAGLAR|ESENYALI")
        self.assertEqual(first["data_status"], "available")
        second = self.spatial.mahalle_context("KARABAGLAR|ESENYALI")
        self.assertEqual(second["cache"], "hit")
        self.assertEqual(first["counts"], second["counts"])

    def test_layer_with_bbox_includes_epsg5253_analytical_bbox(self):
        page = self.spatial.layer("ilce", 5, bbox="27.0,38.3,27.3,38.5")
        self.assertIn("analytical_bbox_5253", page)
        self.assertEqual(len(page["analytical_bbox_5253"]), 4)

    def test_truncated_building_bbox_prioritizes_viewport_center(self):
        page = self.spatial.layer(
            "binalar_ibb", 25, bbox="27.125,38.415,27.145,38.435"
        )
        self.assertTrue(page["truncated"])
        self.assertEqual(page["selection_strategy"], "bbox_center_priority")
        self.assertEqual(page["returned"], 25)


if __name__ == "__main__":
    unittest.main()
