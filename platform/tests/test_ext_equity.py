"""Equity impact extension (/api/v1/ext/equity/*): statistics on synthetic data + HTTP contracts on real runs."""

from pathlib import Path
import math
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from engine import ext_equity as eq  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    app = create_app()
    client = TestClient(app)
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False

RUN_GUNDELIK = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"


class StatisticsTests(unittest.TestCase):
    def test_gini_equal_distribution_is_zero(self):
        self.assertAlmostEqual(eq.gini([3, 3, 3, 3], [1, 2, 3, 4]), 0.0, places=12)

    def test_gini_two_point_case(self):
        # one of two equal-sized groups holds everything: G = 0.5 (population form)
        self.assertAlmostEqual(eq.gini([0, 1], [1, 1]), 0.5, places=12)
        # weighted: 3 persons with 0, 1 person with 1 -> G = 0.75
        self.assertAlmostEqual(eq.gini([0, 1], [3, 1]), 0.75, places=12)

    def test_gini_weights_equal_replication(self):
        self.assertAlmostEqual(eq.gini([1, 2, 5], [2, 1, 1]), eq.gini([1, 1, 2, 5], [1, 1, 1, 1]), places=12)

    def test_atkinson_eps1_known_value(self):
        # geometric mean 2, arithmetic mean 2.5 -> A = 1 - 2/2.5 = 0.2
        self.assertAlmostEqual(eq.atkinson([1, 4], [1, 1], 1.0), 0.2, places=12)
        # eps = 2: harmonic mean 1.6 -> 1 - 1.6/2.5 = 0.36
        self.assertAlmostEqual(eq.atkinson([1, 4], [1, 1], 2.0), 0.36, places=12)

    def test_atkinson_undefined_with_zero_is_null(self):
        self.assertIsNone(eq.atkinson([0, 1], [1, 1], 1.0))
        self.assertIsNone(eq.atkinson([0, 1], [1, 1], 2.0))
        self.assertIsNotNone(eq.atkinson([0, 1], [1, 1], 0.5))

    def test_theil_equal_zero_and_known(self):
        self.assertAlmostEqual(eq.theil_t([2, 2], [1, 1]), 0.0, places=12)
        # x = [0, 1], equal weights: mu = .5, T = .5 * 2 ln 2 = ln 2
        self.assertAlmostEqual(eq.theil_t([0, 1], [1, 1]), math.log(2), places=12)

    def test_lorenz_endpoints_and_length(self):
        curve = eq.lorenz([1, 2, 3, 10], [1, 1, 1, 1])
        self.assertEqual(curve[0], [0.0, 0.0])
        self.assertEqual(curve[-1], [1.0, 1.0])
        self.assertLessEqual(len(curve), 101)
        ys = [p[1] for p in curve]
        self.assertTrue(all(b >= a - 1e-12 for a, b in zip(ys, ys[1:])))
        self.assertTrue(all(y <= p[0] + 1e-9 for p, y in zip(curve, ys)))

    def test_all_zero_is_null_not_zero(self):
        self.assertIsNone(eq.gini([0, 0], [1, 1]))
        self.assertIsNone(eq.lorenz([0, 0], [1, 1]))
        self.assertIsNone(eq.ratio_90_10([0, 0, 5], [1, 1, 1]))
        self.assertIsNone(eq.weighted_mean([], []))

    def test_ratio_90_10(self):
        values = list(range(1, 11))
        self.assertAlmostEqual(eq.ratio_90_10(values, [1] * 10), 9.0)

    def test_concentration_index_sign(self):
        w = np.array([0.1, 0.2, 0.8, 0.9])
        pro_vulnerable = eq.concentration_index([0, 0, 1, 1], [1, 1, 1, 1], w)
        pro_rich = eq.concentration_index([1, 1, 0, 0], [1, 1, 1, 1], w)
        self.assertGreater(pro_vulnerable, 0)
        self.assertLess(pro_rich, 0)
        self.assertIsNone(eq.concentration_index([0, 0], [1, 1], [0.1, 0.2]))

    def test_classify_tolerance(self):
        self.assertEqual(eq.classify(0.4, None), "none")
        self.assertEqual(eq.classify(0.6, None), "gain")
        self.assertEqual(eq.classify(-0.6, -100.0), "loss")
        self.assertEqual(eq.classify(0.0, -6.0), "gain")
        self.assertEqual(eq.classify(0.0, 4.0), "none")
        self.assertEqual(eq.classify(0.0, 6.0), "loss")
        self.assertIsNone(eq.classify(None, None))
        self.assertEqual(eq.classify(1.0, None, tol_pp=2.0), "none")


class NodeStateTests(unittest.TestCase):
    ids = np.array(["1", "2", "3"])
    d = np.array([10.0, 20.0, 5.0])

    def test_unmatched_counted_not_dropped(self):
        alloc = pd.DataFrame({"demand_id": ["1", "2", "X9", "X9"], "facility_id": ["F", "F", "F", "G"],
                              "flow": [10.0, 5.0, 3.0, 2.0], "cost": [100.0, 400.0, 50.0, 60.0]})
        st = eq.node_state(alloc, self.ids, self.d)
        j = st["join"]
        self.assertEqual(j["rows"], 4)
        self.assertEqual(j["rows_unmatched"], 2)
        self.assertEqual(j["unmatched_demand_ids"], 1)
        self.assertAlmostEqual(j["unmatched_flow"], 5.0)
        self.assertAlmostEqual(j["match_rate_rows"], 0.5)
        self.assertAlmostEqual(j["flow_total"], 20.0)

    def test_unserved_node_mean_cost_is_null(self):
        alloc = pd.DataFrame({"demand_id": ["1"], "facility_id": ["F"], "flow": [10.0], "cost": [100.0]})
        st = eq.node_state(alloc, self.ids, self.d)
        self.assertTrue(np.isnan(st["mean_cost"][1]))  # no served flow -> no access time (Veri yok), not 0
        self.assertEqual(st["share"][1], 0.0)            # served share genuinely zero
        self.assertAlmostEqual(st["unserved"][1], 20.0)

    def test_rounding_excess_clipped_and_rule(self):
        alloc = pd.DataFrame({"demand_id": ["1", "1"], "facility_id": ["F", "G"], "flow": [6.0, 4.004], "cost": [200.0, 400.0]})
        st = eq.node_state(alloc, self.ids, self.d)
        self.assertAlmostEqual(st["served"][0], 10.0)
        self.assertLessEqual(st["share"][0], 1.0)
        self.assertAlmostEqual(st["rule"][0], 6.0 * 10.0 / 10.004, places=6)
        self.assertEqual(st["join"]["nodes_flow_above_demand"], 0)

    def test_aggregate_group_without_population_is_null(self):
        before = eq.node_state(pd.DataFrame({"demand_id": ["1"], "facility_id": ["F"], "flow": [5.0], "cost": [100.0]}), self.ids, self.d)
        after = eq.node_state(pd.DataFrame({"demand_id": ["1", "2"], "facility_id": ["F", "F"], "flow": [10.0, 5.0], "cost": [100.0, 200.0]}), self.ids, self.d)
        rows = eq.aggregate(np.array([0, 0, 1]), 3, self.d, np.array([0.5, 0.5, 0.5]), before, after)
        self.assertAlmostEqual(rows[0]["share_before"], 5.0 / 30.0)
        self.assertAlmostEqual(rows[0]["share_after"], 15.0 / 30.0)
        self.assertEqual(rows[0]["class"], "gain")
        self.assertAlmostEqual(rows[0]["newly_served"], 10.0)
        self.assertAlmostEqual(rows[1]["share_before"], 0.0)
        self.assertIsNone(rows[1]["time_before_s"])
        self.assertIsNone(rows[2]["share_before"])  # group with no population: Veri yok
        self.assertIsNone(rows[2]["class"])


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class EquityApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        status = client.get("/api/v1/ext/equity/status")
        if status.status_code == 503:
            raise unittest.SkipTest(f"veri yok: {status.json().get('detail')}")
        cls.status = status.json()
        runs = {r["run_id"]: r for r in cls.status["runs"]}
        if RUN_GUNDELIK not in runs:
            raise unittest.SkipTest("birleştirilmiş gündelik koşu yayımlanmamış")
        sols = client.get("/api/v1/ext/equity/solutions", params={"run_id": RUN_GUNDELIK})
        if sols.status_code != 200:
            raise unittest.SkipTest(f"çözüm listesi okunamadı: {sols.text}")
        cls.sols = sols.json()

    def test_status_lists_runs_with_provenance(self):
        self.assertIn("provenance", self.status)
        self.assertEqual(self.status["provenance"]["status"], "exploratory")
        run = next(r for r in self.status["runs"] if r["run_id"] == RUN_GUNDELIK)
        self.assertTrue(run["supported"])
        self.assertEqual(run["demand_level"], "node")

    def test_solutions_only_with_allocation(self):
        ids = [s["solution_id"] for s in self.sols["solutions"]]
        self.assertTrue(ids)
        self.assertIn("S0000", ids)
        self.assertGreater(self.sols["without_allocation"], 0)
        self.assertIn("provenance", self.sols)

    def test_summary_for_allocated_solution(self):
        sid = next(s["solution_id"] for s in self.sols["solutions"] if not s["status_quo"])
        res = client.get("/api/v1/ext/equity/summary", params={"run_id": RUN_GUNDELIK, "solution_id": sid})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertIn("provenance", body)
        self.assertEqual(body["join"]["after"]["rows_unmatched"], 0)
        self.assertAlmostEqual(body["join"]["after"]["match_rate_rows"], 1.0)
        self.assertEqual(len(body["quintiles"]), 5)
        self.assertAlmostEqual(sum(q["pop_share"] for q in body["quintiles"]), 1.0, places=6)
        lz = body["distribution"]["after"]["served_share"]["lorenz"]
        self.assertEqual(lz[0], [0.0, 0.0])
        self.assertEqual(lz[-1], [1.0, 1.0])
        self.assertLessEqual(len(lz), 101)
        t = body["totals"]
        self.assertAlmostEqual(t["after"]["served"] - t["before"]["served"], t["net_served"], places=3)
        self.assertEqual(sum(body["mahalle_classes"].values()), 391)

    def test_mahalle_geojson_and_csv(self):
        sid = next(s["solution_id"] for s in self.sols["solutions"] if not s["status_quo"])
        res = client.get("/api/v1/ext/equity/mahalle", params={"run_id": RUN_GUNDELIK, "solution_id": sid})
        self.assertEqual(res.status_code, 200)
        fc = res.json()
        self.assertEqual(fc["type"], "FeatureCollection")
        self.assertEqual(len(fc["features"]), 391)
        self.assertIn("provenance", fc)
        no_pop = [f for f in fc["features"] if f["properties"]["pop"] is None]
        self.assertTrue(all(f["properties"]["d_share_pp"] is None for f in no_pop))
        csv = client.get("/api/v1/ext/equity/mahalle.csv", params={"run_id": RUN_GUNDELIK, "solution_id": sid})
        self.assertEqual(csv.status_code, 200)
        self.assertIn("X-Paretiz-Provenance", csv.headers)
        self.assertEqual(len(csv.text.strip().splitlines()), 392)

    def test_cache_keys_carry_contract_digest(self):
        data = app.state.ext_equity
        sid = next(s["solution_id"] for s in self.sols["solutions"] if not s["status_quo"])
        client.get("/api/v1/ext/equity/summary", params={"run_id": RUN_GUNDELIK, "solution_id": sid})
        digest = data.store.get(RUN_GUNDELIK).entry["contract_sha256"]
        self.assertTrue(digest)
        self.assertIn((RUN_GUNDELIK, digest, sid), data._cache)
        # a republished contract (new digest) must not hit the old entry
        from unittest import mock

        run = data.store.get(RUN_GUNDELIK)
        fake = type(run)(run.run_id, run.contract, {**run.entry, "contract_sha256": "0" * 64}, run.contract_verified)
        with mock.patch.object(data.store, "get", return_value=fake):
            st = data.state(RUN_GUNDELIK, sid)
            self.assertIn((RUN_GUNDELIK, "0" * 64, sid), data._cache)
            self.assertIsNot(st, data._cache[(RUN_GUNDELIK, digest, sid)])
        data._cache.pop((RUN_GUNDELIK, "0" * 64, sid), None)

    def test_mahalle_etag_revalidation(self):
        sid = next(s["solution_id"] for s in self.sols["solutions"] if not s["status_quo"])
        params = {"run_id": RUN_GUNDELIK, "solution_id": sid}
        first = client.get("/api/v1/ext/equity/mahalle", params=params)
        self.assertEqual(first.status_code, 200)
        etag = first.headers.get("etag")
        self.assertTrue(etag)
        self.assertEqual(first.json()["contract_sha256"], app.state.ext_equity.digest(RUN_GUNDELIK))
        again = client.get("/api/v1/ext/equity/mahalle", params=params, headers={"If-None-Match": etag})
        self.assertEqual(again.status_code, 304)

    def test_compare(self):
        ids = [s["solution_id"] for s in self.sols["solutions"] if not s["status_quo"]][:2]
        res = client.get("/api/v1/ext/equity/compare", params={"run_id": RUN_GUNDELIK, "a": ids[0], "b": ids[1]})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["a"]["solution_id"], ids[0])
        self.assertEqual(body["b"]["solution_id"], ids[1])
        self.assertEqual(len(body["mahalle"]), 391)
        self.assertIn("provenance", body)

    def test_409_without_allocation(self):
        store = app.state.ext_equity.store
        run = store.get(RUN_GUNDELIK)
        missing = next(s["solution_id"] for s in run.contract["pareto_front"]["solutions"]
                       if not (s.get("assignment_summary") or {}).get("assignment_file"))
        res = client.get("/api/v1/ext/equity/summary", params={"run_id": RUN_GUNDELIK, "solution_id": missing})
        self.assertEqual(res.status_code, 409)
        self.assertIn("tahsis", res.json()["detail"])

    def test_404_unknown(self):
        self.assertEqual(client.get("/api/v1/ext/equity/summary", params={"run_id": "nope", "solution_id": "S0000"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/equity/summary", params={"run_id": RUN_GUNDELIK, "solution_id": "S99999"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/equity/solutions", params={"run_id": "nope"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
