from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.research_gates import evaluate_research_readiness
from engine.mcda import MCDACandidateSolution, run_topsis_compromise_ranking
from engine.allocation_geo import build_allocation_flowlines_geojson

try:
    from fastapi.testclient import TestClient
    from api.main import create_app
    app = create_app()
    client = TestClient(app)
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


class APIExtensionDirectTests(unittest.TestCase):
    def test_gates_audit_logic(self):
        payload = {
            "status": "completed_pilot",
            "method": "nsga_ii_pilot",
            "label": "pilot_not_final",
            "seeds": [101],
            "analysis_crs": "EPSG:5253",
            "profile_id": "adult",
            "input_manifest_hashes": {"a06": "dummy"},
            "solutions": [{"feasible": True, "is_optimal": False}],
            "diagnostics": [{"evaluator_error_count": 0}],
            "exact_reference_verified": False,
        }
        report = evaluate_research_readiness(payload)
        data = report.to_dict()
        self.assertIn("research_result_ready", data)
        self.assertIn("gates", data)
        self.assertEqual(data["total_count"], 10)

    def test_mcda_topsis_logic(self):
        raw_solutions = [
            {"solution_id": "s1", "selected_candidate_ids": ["c1"], "objectives": {"U": 10.0, "C": 50.0, "R": 100.0, "Q": 500.0}},
            {"solution_id": "s2", "selected_candidate_ids": ["c2"], "objectives": {"U": 5.0, "C": 70.0, "R": 120.0, "Q": 600.0}},
        ]
        weights = {"U": 0.4, "C": 0.3, "R": 0.2, "Q": 0.1}
        sol_objects = [
            MCDACandidateSolution(
                solution_id=s["solution_id"],
                selected_candidate_ids=tuple(s["selected_candidate_ids"]),
                unmet_demand=s["objectives"]["U"],
                network_access_cost=s["objectives"]["C"],
                cvar_risk_p90=s["objectives"]["R"],
                proxy_cost=s["objectives"]["Q"],
            )
            for s in raw_solutions
        ]
        report = run_topsis_compromise_ranking(sol_objects, weights)
        data = report.to_dict()
        self.assertEqual(data["method"], "topsis")
        self.assertEqual(len(data["rankings"]), 2)

    def test_allocation_flowlines_logic(self):
        demands = {"d1": (500000.0, 4250000.0)}
        facilities = {"f1": (500200.0, 4250200.0)}
        allocs = [("d1", "f1", 15.0, 200.0)]
        fc = build_allocation_flowlines_geojson(demands, facilities, allocs, profile_id="adult")
        self.assertEqual(fc["type"], "FeatureCollection")
        self.assertEqual(len(fc["features"]), 1)
        self.assertEqual(fc["features"][0]["geometry"]["type"], "LineString")


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient is not installed or httpx is missing")
class APIExtensionHTTPTests(unittest.TestCase):
    def setUp(self):
        self.client = client

    def test_gates_audit_http(self):
        payload = {
            "status": "completed_pilot",
            "method": "nsga_ii_pilot",
            "label": "pilot_not_final",
            "seeds": [101],
            "analysis_crs": "EPSG:5253",
            "profile_id": "adult",
            "input_manifest_hashes": {"a06": "dummy"},
            "solutions": [{"feasible": True, "is_optimal": False}],
            "diagnostics": [{"evaluator_error_count": 0}],
            "exact_reference_verified": False,
        }
        res = self.client.post("/api/v1/gates/audit", json=payload)
        self.assertEqual(res.status_code, 200)

    def test_mcda_topsis_http(self):
        payload = {
            "solutions": [
                {"solution_id": "s1", "selected_candidate_ids": ["c1"], "objectives": {"U": 10.0, "C": 50.0, "R": 100.0, "Q": 500.0}},
            ],
            "weights": {"U": 0.4, "C": 0.3, "R": 0.2, "Q": 0.1},
        }
        res = self.client.post("/api/v1/mcda/topsis", json=payload)
        self.assertEqual(res.status_code, 200)


if __name__ == "__main__":
    unittest.main()
