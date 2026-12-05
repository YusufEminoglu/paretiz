"""HTTP contract tests run when the optional FastAPI serving dependency exists."""

from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

try:
    from fastapi.testclient import TestClient
    from api.main import create_app
except (ImportError, RuntimeError):
    TestClient = None


@unittest.skipIf(TestClient is None, "Optional FastAPI TestClient dependency is unavailable")
class MobilityHttpTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app())

    def test_wheelchair_fails_closed_over_http(self):
        response = self.client.post("/api/v1/mobility/edge-cost", json={"profile_id": "wheelchair", "length_m": 10, "slope_pct": 2, "steps": 0})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["traversable"])

    def test_thermal_fails_closed_over_http(self):
        response = self.client.post("/api/v1/mobility/edge-cost", json={"profile_id": "thermal_sensitive", "length_m": 10, "slope_pct": 2, "steps": 0, "surface_quality": "good", "thermal_index": .2})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["traversable"])

    def test_invalid_edge_input_is_422(self):
        response = self.client.post("/api/v1/mobility/edge-cost", json={"profile_id": "adult", "length_m": -1})
        self.assertEqual(response.status_code, 422)

    def test_routing_contract_reports_actual_supplied_network(self):
        road = {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[27.135, 38.420], [27.140, 38.420], [27.145, 38.430]],
            },
            "properties": {
                "elevation_start_m": 8,
                "elevation_end_m": 14,
                "slope_pct_mean_abs": 1.0,
                "slope_source": "test_dem",
                "slope_status": "measured_dem",
            },
        }
        response = self.client.post(
            "/api/v1/routing/calculate",
            json={
                "origin": [27.135, 38.420],
                "destination": [27.145, 38.430],
                "profile_id": "adult",
                "features": [road],
            },
        )
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertTrue(result["properties"]["is_network_route"])
        self.assertEqual(result["properties"]["route_source"], "request_features")
        self.assertEqual(result["geometry"]["coordinates"][1][:2], [27.14, 38.42])

    def test_routing_contract_accepts_ordered_waypoints(self):
        road = {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[27.135, 38.420], [27.140, 38.420], [27.145, 38.430]],
            },
            "properties": {"slope_status": "unavailable"},
        }
        response = self.client.post(
            "/api/v1/routing/calculate",
            json={
                "waypoints": [[27.135, 38.420], [27.140, 38.420], [27.145, 38.430]],
                "profile_id": "adult",
                "features": [road],
            },
        )
        self.assertEqual(response.status_code, 200)
        properties = response.json()["properties"]
        self.assertTrue(properties["is_multi_stop_route"])
        self.assertEqual(properties["stop_count"], 3)
        self.assertEqual(len(properties["legs"]), 2)
