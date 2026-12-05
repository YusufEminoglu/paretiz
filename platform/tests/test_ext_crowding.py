"""Park capacity pressure (/api/v1/ext/crowding/*): synthetic load maths + HTTP contracts on real allocations."""

from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.ext_crowding import FULL_TOL, CrowdingData, facility_loads, histogram, load_class  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


class LoadMathTests(unittest.TestCase):
    def test_classes_and_missing_capacity(self):
        self.assertEqual(load_class(40, 100), (0.4, "lt50"))
        self.assertEqual(load_class(50, 100)[1], "50_90")
        self.assertEqual(load_class(95, 100)[1], "90_100")
        self.assertEqual(load_class(100, 100)[1], "full")
        self.assertEqual(load_class(100 - FULL_TOL + 0.01, 100)[1], "full")   # rounding of 0.01 flows
        self.assertEqual(load_class(10, None), (None, None))                   # Veri yok, never 0
        self.assertEqual(load_class(0, 0), (None, None))

    def test_facility_loads(self):
        import pandas as pd

        alloc = pd.DataFrame({"demand_id": ["a", "b", "b", "c"], "facility_id": ["F1", "F1", "F2", "F9"],
                              "flow": [60.0, 40.0, 30.0, 5.0], "cost": [100.0, 300.0, 50.0, 10.0]})
        out = facility_loads(alloc, {"F1": 100.0, "F2": 120.0, "F3": 50.0})
        f1, f2, f3, f9 = out["F1"], out["F2"], out["F3"], out["F9"]
        self.assertEqual((f1["assigned"], f1["nodes"], f1["class"], f1["slack"]), (100.0, 2, "full", 0.0))
        self.assertAlmostEqual(f1["mean_cost_s"], 180.0)
        self.assertAlmostEqual(f2["load"], 0.25)
        self.assertEqual((f3["assigned"], f3["load"], f3["nodes"], f3["mean_cost_s"]), (0.0, 0.0, 0, None))
        self.assertIsNone(f9["capacity"])            # in the allocation but no capacity row → Veri yok
        self.assertIsNone(f9["load"])
        self.assertIsNone(f9["slack"])

    def test_histogram(self):
        h = histogram([0.05, 0.55, 0.95, 1.0, None], [False, False, False, True, False])
        self.assertEqual(h["counts"][0], 1)
        self.assertEqual(h["counts"][5], 1)
        self.assertEqual(h["counts"][9], 1)
        self.assertEqual((h["full"], h["missing"]), (1, 1))

    def test_model_of(self):
        from types import SimpleNamespace

        daily = SimpleNamespace(run_id="x_gundelik", contract={"provenance": {"scenario": "DAILY"}})
        afet = SimpleNamespace(run_id="x_afet", contract={"provenance": {"scenario": "S2_short_term_shelter"}})
        self.assertEqual(CrowdingData.model_of(daily)["existing_col"], "K_DAILY")
        m = CrowdingData.model_of(afet)
        self.assertEqual((m["role"], m["existing_col"], m["candidate_col"]), ("afet", "K_S2", "dK_S2"))


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class CrowdingApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = client.get("/api/v1/ext/crowding/runs")
        if r.status_code != 200 or not r.json().get("runs"):
            raise unittest.SkipTest("tahsis dosyası yayımlanmış koşu yok")
        cls.runs = r.json()["runs"]

    def test_status_and_errors(self):
        st = client.get("/api/v1/ext/crowding/status").json()
        self.assertEqual(st["provenance"]["status"], "exploratory")
        self.assertEqual(client.get("/api/v1/ext/crowding/evaluate", params={"run_id": "nope"}).status_code, 404)
        rid = self.runs[0]["run_id"]
        self.assertEqual(client.get("/api/v1/ext/crowding/evaluate", params={"run_id": rid, "solution_id": "S9999"}).status_code, 404)

    def test_status_quo_totals_match_contract(self):
        for run in self.runs[:2]:
            body = client.get("/api/v1/ext/crowding/evaluate", params={"run_id": run["run_id"]}).json()
            t = body["totals_before"]
            self.assertTrue(body["is_status_quo"])
            self.assertIsNotNone(t["served_contract"])
            self.assertLess(abs(t["served_check_diff"]), 2.0)   # flows are rounded to 0.01 per row
            self.assertEqual(body["provenance"]["status"], "exploratory")
            self.assertEqual(t["unknown_facilities"], 0)
            # every full park is at its capacity within the tolerance; no park exceeds it beyond rounding
            for f in body["facilities"]:
                if f["capacity_before"] and f["assigned_before"] is not None:
                    self.assertLessEqual(f["assigned_before"], f["capacity_before"] + 1.0)

    def test_portfolio_adds_sites(self):
        rid = self.runs[0]["run_id"]
        sols = client.get("/api/v1/ext/crowding/solutions", params={"run_id": rid}).json()
        pick = next(s for s in sols["solutions"] if s["n_selected"] > 0)
        body = client.get("/api/v1/ext/crowding/evaluate", params={"run_id": rid, "solution_id": pick["solution_id"]}).json()
        new = [f for f in body["facilities"] if f["new_site"]]
        self.assertTrue(new)
        for f in new:
            self.assertTrue(f["in_portfolio"])
            self.assertIsNone(f["assigned_before"])
            self.assertIsNotNone(f["capacity_after"])
        self.assertLess(abs(body["totals_after"]["served_check_diff"]), 2.0)
        csv = client.get("/api/v1/ext/crowding/facilities.csv", params={"run_id": rid, "solution_id": pick["solution_id"]})
        self.assertEqual(csv.status_code, 200)
        self.assertIn("exploratory", csv.text.splitlines()[0])


if __name__ == "__main__":
    unittest.main()
