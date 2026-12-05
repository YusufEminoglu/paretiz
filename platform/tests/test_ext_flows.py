"""Allocation flows (/api/v1/ext/flows/*): synthetic aggregation maths + HTTP contracts on real allocations."""

from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from engine import ext_flows as fl  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False

RUN_GUNDELIK = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"


class AggregationTests(unittest.TestCase):
    def test_sums_and_weighted_mean_cost(self):
        units = np.array([0, 0, 1, 0, 1])
        fac = np.array(["A", "A", "A", "B", "B"])
        flow = np.array([10.0, 30.0, 5.0, 2.0, np.nan])
        cost = np.array([100.0, 300.0, 60.0, 50.0, 10.0])
        g = fl.aggregate_pairs(units, fac, flow, cost).set_index(["unit", "facility_id"])
        self.assertAlmostEqual(g.loc[(0, "A"), "flow"], 40.0)
        self.assertAlmostEqual(g.loc[(0, "A"), "cost_s"], (10 * 100 + 30 * 300) / 40)
        self.assertAlmostEqual(g.loc[(1, "A"), "cost_s"], 60.0)
        self.assertNotIn((1, "B"), g.index)          # non-finite flow is skipped, never zero-filled
        self.assertEqual(len(g), 3)

    def test_change_classification(self):
        self.assertEqual(fl.classify_change(0, 5), "added")
        self.assertEqual(fl.classify_change(5, 0), "removed")
        self.assertEqual(fl.classify_change(10, 10.4), "unchanged")
        self.assertEqual(fl.classify_change(10, 11), "increased")
        self.assertEqual(fl.classify_change(10, 8), "decreased")
        b = pd.DataFrame({"unit": [0, 0, 1], "facility_id": ["A", "B", "A"], "flow": [10.0, 4.0, 3.0], "cost_s": [60.0, 60.0, 60.0]})
        a = pd.DataFrame({"unit": [0, 1, 2], "facility_id": ["A", "A", "N"], "flow": [12.0, 3.2, 7.0], "cost_s": [60.0, 60.0, 30.0]})
        m = fl.compare_pairs(b, a).set_index(["unit", "facility_id"])
        self.assertEqual(m.loc[(0, "A"), "change"], "increased")
        self.assertEqual(m.loc[(0, "B"), "change"], "removed")
        self.assertEqual(m.loc[(1, "A"), "change"], "unchanged")
        self.assertEqual(m.loc[(2, "N"), "change"], "added")
        self.assertAlmostEqual(m.loc[(0, "B"), "delta"], -4.0)
        self.assertTrue(np.isnan(m.loc[(2, "N"), "flow_before"]))   # absent before = missing, not 0

    def test_top_n_and_min_flow(self):
        f = pd.DataFrame({"unit": [0, 1, 2, 3], "facility_id": list("ABCD"), "flow": [5.0, 50.0, 1.0, 20.0]})
        shown, c = fl.select_lines(f, "flow", 2.0, 2)
        self.assertEqual(list(shown["facility_id"]), ["B", "D"])
        self.assertEqual((c["after_filter"], c["shown"], c["truncated"]), (3, 2, True))
        d = pd.DataFrame({"unit": [0, 1], "facility_id": ["A", "B"], "delta": [-30.0, 10.0]})
        shown, _ = fl.select_lines(d, "delta", 0.0, 1)
        self.assertEqual(shown.iloc[0]["facility_id"], "A")    # ranked by |Δ|

    def test_time_stats_and_unserved(self):
        ts = fl.time_stats(np.array([1.0, 1.0, 2.0]), np.array([300.0, 700.0, 1000.0]))
        self.assertAlmostEqual(ts["mean_s"], 750.0)
        self.assertAlmostEqual(ts["beyond"]["600"], 0.75)
        self.assertAlmostEqual(ts["beyond"]["900"], 0.5)
        self.assertEqual(ts["median_s"], 700.0)
        self.assertIsNone(fl.time_stats(np.array([]), np.array([]))["mean_s"])
        u = fl.unit_unserved(np.array([0, 0, 1]), 2, np.array([10.0, 10.0, 5.0]), np.array([10.2, 0.0, 2.0]),
                             np.array([True, False, True]))
        self.assertAlmostEqual(u["unserved"][0], 10.0)        # served clipped to d_n; node 2 fully unserved
        self.assertAlmostEqual(u["unserved"][0] / u["pop"][0], 0.5)
        self.assertAlmostEqual(u["unserved_threshold"][0], 10.0)
        self.assertAlmostEqual(u["unserved_capacity"][1], 3.0)
        self.assertIsNone(fl.unit_unserved(np.array([0]), 1, np.array([1.0]), np.array([0.0]), None)["unserved_capacity"])

    def test_bbox(self):
        self.assertIsNone(fl.parse_bbox(""))
        with self.assertRaises(ValueError):
            fl.parse_bbox("1,2,3")
        with self.assertRaises(ValueError):
            fl.parse_bbox("5,2,1,3")
        bb = fl.parse_bbox("0,0,1,1")
        keep = fl.in_bbox(np.array([-1.0, 2.0]), np.array([-1.0, 2.0]), np.array([0.5, 3.0]), np.array([0.5, 3.0]), bb)
        self.assertEqual(list(keep), [True, False])


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class FlowsApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = client.get("/api/v1/ext/flows/status")
        if r.status_code != 200 or not any(x["run_id"] == RUN_GUNDELIK for x in r.json().get("runs", [])):
            raise unittest.SkipTest("gündelik tahsis koşusu yok")
        sols = client.get("/api/v1/ext/flows/solutions", params={"run_id": RUN_GUNDELIK}).json()["solutions"]
        cls.sid = next(s["solution_id"] for s in sols if s["n_selected"] > 0)

    def test_status_quo_lines_sum_to_contract(self):
        r = client.get("/api/v1/ext/flows/lines", params={"run_id": RUN_GUNDELIK, "solution_id": "S0000", "top": fl.MAX_TOP})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["provenance"]["status"], "exploratory")
        self.assertFalse(body["counts"]["truncated"])
        self.assertEqual(body["counts"]["lines_without_location"], 0)
        total = sum(f["properties"]["flow"] for f in body["features"])
        s = client.get("/api/v1/ext/flows/summary", params={"run_id": RUN_GUNDELIK, "solution_id": "S0000"}).json()
        self.assertLess(abs(total - s["before"]["served_contract"]), 2.0)   # flows rounded to 0.01 per row
        self.assertEqual(r.headers.get("etag"), client.get("/api/v1/ext/flows/lines", params={
            "run_id": RUN_GUNDELIK, "solution_id": "S0000", "top": fl.MAX_TOP}).headers.get("etag"))

    def test_portfolio_summary_changes_and_details(self):
        p = {"run_id": RUN_GUNDELIK, "solution_id": self.sid}
        s = client.get("/api/v1/ext/flows/summary", params=p).json()
        self.assertLess(abs(s["after"]["check_diff"]), 2.0)
        self.assertTrue(s["after"]["reach"]["usable"])
        self.assertAlmostEqual(s["after"]["unserved_capacity"] + s["after"]["unserved_threshold"], s["after"]["unserved"], delta=1.0)
        ch = client.get("/api/v1/ext/flows/lines", params={**p, "mode": "changed", "top": fl.MAX_TOP}).json()
        self.assertEqual(len(ch["features"]), sum(v["lines"] for v in s["changes"].values()))
        new = client.get("/api/v1/ext/flows/lines", params={**p, "mode": "new", "top": 5}).json()
        self.assertTrue(new["features"])
        self.assertTrue(all(f["properties"]["new"] for f in new["features"]))
        f0 = new["features"][0]["properties"]
        fac = client.get(f"/api/v1/ext/flows/facility/{f0['facility_id']}", params=p).json()
        self.assertIsNone(fac["before"])                       # new site: Veri yok before, not 0
        self.assertAlmostEqual(sum(m["share_after"] for m in fac["mahalle"]), 1.0, places=3)
        mah = client.get(f"/api/v1/ext/flows/mahalle/{f0['unit_id']}", params=p).json()
        self.assertTrue(any(x["facility_id"] == f0["facility_id"] for x in mah["facilities"]))
        self.assertIsNotNone(mah["after"]["unserved_share"])
        csv = client.get("/api/v1/ext/flows/lines.csv", params={**p, "top": 10})
        self.assertEqual(csv.status_code, 200)
        self.assertIn("exploratory", csv.text.splitlines()[0])

    def test_errors(self):
        self.assertEqual(client.get("/api/v1/ext/flows/lines", params={"run_id": "nope", "solution_id": "S0000"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/flows/lines", params={"run_id": RUN_GUNDELIK, "solution_id": "S9999"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/flows/summary", params={"run_id": RUN_GUNDELIK, "solution_id": "S0001"}).status_code, 409)
        self.assertEqual(client.get("/api/v1/ext/flows/lines", params={"run_id": RUN_GUNDELIK}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/flows/lines", params={"run_id": RUN_GUNDELIK, "solution_id": "S0000", "mode": "x"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/flows/lines", params={"run_id": RUN_GUNDELIK, "solution_id": "S0000", "top": 0}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/flows/mahalle/YOK|YOK", params={"run_id": RUN_GUNDELIK, "solution_id": "S0000"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/flows/facility/NOPE", params={"run_id": RUN_GUNDELIK, "solution_id": "S0000"}).status_code, 404)

    def test_non_finite_min_flow_is_422(self):
        """Regression: min_flow=inf / 1e999 passed the ≥ 0 check and crashed JSON serialisation (500)."""
        for bad in ("inf", "1e999", "nan", "-1"):
            r = client.get("/api/v1/ext/flows/lines", params={"run_id": RUN_GUNDELIK, "solution_id": "S0000", "min_flow": bad})
            self.assertEqual(r.status_code, 422, bad)
            r = client.get("/api/v1/ext/flows/lines.csv", params={"run_id": RUN_GUNDELIK, "solution_id": "S0000", "min_flow": bad})
            self.assertEqual(r.status_code, 422, bad)

    def test_cached_lines_computed_at_is_response_time(self):
        """Regression: cached line payloads froze provenance.computed_at at first build."""
        import time

        params = {"run_id": RUN_GUNDELIK, "solution_id": "S0000", "top": 7}
        a = client.get("/api/v1/ext/flows/lines", params=params)
        time.sleep(1.1)
        b = client.get("/api/v1/ext/flows/lines", params=params)
        self.assertEqual(a.headers["etag"], b.headers["etag"])
        pa, pb = a.json()["provenance"], b.json()["provenance"]
        self.assertEqual(pa["cached_at"], pb["cached_at"])
        self.assertGreater(pb["computed_at"], pa["computed_at"])
        self.assertEqual(client.get("/api/v1/ext/flows/lines", params=params,
                                    headers={"If-None-Match": b.headers["etag"]}).status_code, 304)


if __name__ == "__main__":
    unittest.main()
