"""HTTP contracts for the candidate explorer / scenario sketch extension (/api/v1/ext/sites/*)."""

from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


class SketchMissingValueTests(unittest.TestCase):
    """evaluate() on a tiny fake network: missing q_j is counted, never zero-filled."""

    def make(self, q_values):
        import numpy as np
        import pandas as pd
        from engine.ext_sites import SitesData

        data = SitesData.__new__(SitesData)
        ids = [f"C{i}" for i in range(len(q_values))]
        pool = pd.DataFrame({"candidate_type": "create", "area_m2": 100.0, "q_j": q_values, "dK_DAILY": 1.0,
                             "lon": 27.1, "lat": 38.4}, index=ids)
        net = {"baseline": {"daily": np.array([200.0, 1000.0])}, "d": np.array([10.0, 20.0]), "w": np.array([1.0, 1.0]),
               "unit_codes": np.array([0, 0]), "units": ["U0"], "supply_counts": {"daily": 1}}
        data.network = lambda: net
        data.pool = lambda: pool
        data._rows_of = lambda cid, col: None
        return data, ids

    def test_partial_q_missing(self):
        data, ids = self.make([2.0, None, 3.0])
        res = data.evaluate(ids)
        self.assertEqual(res["q_missing"], 1)
        self.assertAlmostEqual(res["q_sum"], 5.0)

    def test_all_q_missing_is_null(self):
        data, ids = self.make([None, None])
        res = data.evaluate(ids)
        self.assertEqual(res["q_missing"], 2)
        self.assertIsNone(res["q_sum"])


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class SitesApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        facets = client.get("/api/v1/ext/sites/facets")
        if facets.status_code == 503:
            raise unittest.SkipTest(f"aday verisi yok: {facets.json().get('detail')}")
        cls.facets = facets.json()
        eligible = client.get("/api/v1/ext/sites/pool", params={"types": "create", "audit": "model_eligible", "limit": 4})
        cls.eligible = eligible.json()["rows"]

    def test_status_reports_caps(self):
        body = client.get("/api/v1/ext/sites/status").json()
        self.assertEqual(body["thresholds_s"], [300, 600, 900])
        self.assertGreater(body["max_picks"], 0)

    def test_facets_are_exploratory(self):
        self.assertEqual(set(self.facets["types"]), {"create", "upgrade", "protect", "connect"})
        self.assertEqual(len(self.facets["ilce"]), 11)
        self.assertEqual(self.facets["provenance"]["status"], "exploratory")

    def test_pool_filter_and_sort(self):
        body = client.get("/api/v1/ext/sites/pool", params={"types": "upgrade", "sort": "area_m2", "desc": "true", "limit": 20}).json()
        rows = body["rows"]
        self.assertTrue(rows)
        self.assertTrue(all(r["type"] == "upgrade" for r in rows))
        areas = [r["area_m2"] for r in rows if r["area_m2"] is not None]
        self.assertEqual(areas, sorted(areas, reverse=True))
        self.assertLessEqual(body["returned"], 20)

    def test_pool_rejects_bad_number(self):
        self.assertEqual(client.get("/api/v1/ext/sites/pool", params={"area_min": "abc"}).status_code, 422)

    def test_candidate_card_and_missing(self):
        cid = self.eligible[0]["id"]
        card = client.get(f"/api/v1/ext/sites/candidates/{cid}").json()
        self.assertEqual(card["id"], cid)
        self.assertEqual(card["provenance"]["status"], "exploratory")
        self.assertEqual(client.get("/api/v1/ext/sites/candidates/NO_SUCH_SITE").status_code, 404)

    def test_hard_exclusion_access_stays_null(self):
        rows = client.get("/api/v1/ext/sites/pool", params={"types": "create", "audit": "hard_exclusion", "limit": 3}).json()["rows"]
        for row in rows:
            self.assertIsNone(row["new10_daily"], "kesin dışlama adayı için erişim sıfırla doldurulmamalı")

    def test_sketch_evaluation_is_monotone(self):
        ids = [r["id"] for r in self.eligible]
        body = client.post("/api/v1/ext/sites/sketch/evaluate", json={"candidate_ids": ids}).json()
        self.assertEqual(body["source"], "sketch")
        self.assertEqual(body["provenance"]["status"], "exploratory")
        self.assertEqual([t["minutes"] for t in body["totals"]], [5, 10, 15])
        for band in body["totals"]:
            self.assertGreaterEqual(band["pop_after"], band["pop_before"])
            self.assertAlmostEqual(band["pop_new"], band["pop_after"] - band["pop_before"], places=3)
            self.assertLessEqual(band["pop_after"], body["pop_total"] + 1e-6)
        for row in body["mahalle"]:
            self.assertGreaterEqual(row["delta"], -1e-9)

    def test_sketch_validation(self):
        url = "/api/v1/ext/sites/sketch/evaluate"
        self.assertEqual(client.post(url, json={"candidate_ids": "CRE00001"}).status_code, 422)
        self.assertEqual(client.post(url, json={"candidate_ids": ["CRE00001"], "source": "nsga"}).status_code, 422)
        self.assertEqual(client.post(url, json={"candidate_ids": ["CRE00001"], "map_threshold": "600"}).status_code, 422)
        too_many = [f"CRE{i:05d}" for i in range(1, 40)]
        self.assertEqual(client.post(url, json={"candidate_ids": too_many}).status_code, 422)

    def test_mahalle_boundaries(self):
        body = client.get("/api/v1/ext/sites/mahalle").json()
        self.assertEqual(body["type"], "FeatureCollection")
        self.assertGreater(len(body["features"]), 300)


if __name__ == "__main__":
    unittest.main()
