"""Cool walk extension (/api/v1/ext/coolwalk/*): shade sampling, cool-route weighting, HTTP contracts."""

from pathlib import Path
import os
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

import numpy as np  # noqa: E402

from engine import ext_coolwalk as cw  # noqa: E402
from engine import ext_shade as es  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False

ROOT = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or PLATFORM.parent)
REAL = all((ROOT / p).is_file() for p in (
    es.BUILDINGS_SOURCE, es.PARKS_SOURCE, "03_data_repository/02_interim/paper01/a06_pedestrian_cost_network.parquet",
    "03_data_repository/02_interim/thesis_final/tf_demand_nodes.parquet"))


class ShadeSamplingTests(unittest.TestCase):
    def scene(self):
        import shapely

        geoms = np.array([shapely.box(0, 0, 10, 10), shapely.box(30, 0, 40, 10), shapely.box(0, 40, 20, 45)])
        return es.Scene(geoms, np.array([10.0, 25.0, 6.0]))

    def test_points_match_shadow_polygons(self):
        import shapely

        scene = self.scene()
        rng = np.random.default_rng(1)
        xs, ys = rng.uniform(-20, 80, 3000), rng.uniform(-20, 80, 3000)
        for az, el in ((180.0, 45.0), (235.0, 30.0), (110.0, 15.0)):
            pieces, _ = es.shadow_pieces(scene.geoms, scene.heights, az, el)
            poly = es.union_shadow(pieces)
            expect = shapely.contains_xy(poly, xs, ys)
            got = cw.shaded_points(scene, xs, ys, az, el)
            # identical except points within a few cm of a shadow edge
            near_edge = shapely.distance(shapely.boundary(poly), shapely.points(xs, ys)) < 0.05
            self.assertTrue(np.all((got == expect) | near_edge), (az, el))
            self.assertGreater(expect.sum(), 50)

    def test_low_sun_gives_none(self):
        self.assertIsNone(cw.shaded_points(self.scene(), np.array([5.0]), np.array([20.0]), 180.0, 2.0))
        self.assertIsNone(cw.edge_shade(self.scene(), np.array([]), 180.0, 1.0))

    def test_edge_shade_fraction(self):
        import shapely

        scene = es.Scene(np.array([shapely.box(0, 0, 10, 10)]), np.array([10.0]))
        # east-west street 5 m north of the cube; sun due south at 45° → shadow reaches y = 20 over x 0..10
        street = shapely.LineString([(-30, 15), (40, 15)])
        frac = cw.edge_shade(scene, np.array([street]), 180.0, 45.0)
        self.assertAlmostEqual(float(frac[0]), 10.0 / 70.0, delta=0.02)
        xs, ys, owner = cw.edge_samples(np.array([street]))
        self.assertEqual(len(xs), 7)  # 70 m / 10 m
        self.assertEqual(set(owner.tolist()), {0})


class CoolRouteTests(unittest.TestCase):
    """0–1–3 is the short sunny path (2 × 100 s); 0–2–3 is the shaded detour (2 × 130 s)."""

    lo = np.array([0, 1, 0, 2])
    hi = np.array([1, 3, 2, 3])
    t = np.array([100.0, 100.0, 130.0, 130.0])
    shaded = np.array([0.0, 0.0, 1.0, 1.0])

    def route(self, lam):
        w = cw.cool_weights(self.t, self.shaded, lam)
        edges, cost, end, k = cw.best_route(4, self.lo, self.hi, w, 0, np.array([3]), np.array([0.0]))
        return sorted(edges), cost

    def test_shortest_without_shade_weight(self):
        edges, cost = self.route(0.0)
        self.assertEqual(edges, [0, 1])
        self.assertAlmostEqual(cost, 200.0)

    def test_shaded_detour_wins_at_lambda_2(self):
        edges, cost = self.route(2.0)
        self.assertEqual(edges, [2, 3])
        self.assertAlmostEqual(cost, 260.0)

    def test_low_sun_keeps_plain_times(self):
        np.testing.assert_allclose(cw.cool_weights(self.t, None, 2.0), self.t)

    def test_destination_connector_counts(self):
        # two entries: node 3 (connector 500 s) and node 2 (connector 0 s) → ends at node 2
        edges, cost, end, k = cw.best_route(4, self.lo, self.hi, self.t, 0, np.array([3, 2]), np.array([500.0, 0.0]))
        self.assertEqual(end, 2)
        self.assertEqual(k, 1)
        self.assertEqual(edges, [2])

    def test_parsing(self):
        self.assertEqual(cw.parse_lambda(None), cw.DEFAULT_LAMBDA)
        self.assertEqual(cw.parse_lambda(2), 2.0)
        for bad in (3, "x", True, -1):
            with self.assertRaises(ValueError):
                cw.parse_lambda(bad)
        self.assertEqual(cw.parse_point([27.1, 38.4]), (27.1, 38.4))
        for bad in (None, [27.1], ["a", "b"], [200, 38]):
            with self.assertRaises(ValueError):
                cw.parse_point(bad)


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI TestClient unavailable")
class CoolWalkValidationTests(unittest.TestCase):
    def test_422(self):
        url = "/api/v1/ext/coolwalk/route"
        self.assertEqual(client.post(url, json={}).status_code, 422)
        self.assertEqual(client.post(url, json={"origin": [27.16, 38.42], "lambda": 3}).status_code, 422)
        self.assertEqual(client.post(url, json={"origin": [27.16, 38.42], "date": "2015-07-25"}).status_code, 422)  # DST era
        self.assertEqual(client.post(url, json={"origin": [27.16, 38.42], "time": "25:00"}).status_code, 422)
        self.assertEqual(client.post(url, json={"origin": [27.16, 38.42], "date": "2026-02-30"}).status_code, 422)
        self.assertEqual(client.post(url, json={"origin": [27.16, 38.42], "destination": {"type": "school"}}).status_code, 422)
        self.assertEqual(client.post("/api/v1/ext/coolwalk/park_access", json={"target": {"type": "polygon"}}).status_code, 422)
        self.assertEqual(client.post("/api/v1/ext/coolwalk/park_access", json={"target": {"type": "park", "id": "OS02083"}, "sample": 5000}).status_code, 422)

    def test_status(self):
        r = client.get("/api/v1/ext/coolwalk/status")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["provenance"]["status"], "exploratory")
        self.assertEqual(r.json()["lambdas"], [0.0, 0.5, 1.0, 2.0])


@unittest.skipUnless(TEST_CLIENT_AVAILABLE and REAL, "real network/building/park layers absent")
class CoolWalkRealDataTests(unittest.TestCase):
    def test_route_pair_to_park(self):
        body = {"origin": [27.1620, 38.4250], "destination": {"type": "park", "id": "OS02083"},
                "date": "2026-07-25", "time": "17:30", "lambda": 2}
        r = client.post("/api/v1/ext/coolwalk/route", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        res = r.json()
        self.assertEqual(res["provenance"]["status"], "exploratory")
        short, cool = res["routes"]["shortest"], res["routes"]["cool"]
        self.assertGreater(short["length_m"], 500)
        self.assertLessEqual(short["time_min"], cool["time_min"] + 1e-6)
        self.assertGreaterEqual(res["extra_min"], 0)
        for route in (short, cool):
            self.assertTrue(0.0 <= route["shaded_share"] <= 1.0)
            self.assertTrue(route["features"])
        self.assertGreaterEqual(cool["shaded_share"], short["shaded_share"] - 1e-9)
        # warm repeat at another minute of the same corridor stays fast
        body["time"] = "17:45"
        r = client.post("/api/v1/ext/coolwalk/route", json=body)
        self.assertEqual(r.status_code, 200)
        self.assertLess(r.json()["timing_ms"], 2000)

    def test_nearest_park_default_and_night(self):
        r = client.post("/api/v1/ext/coolwalk/route", json={"origin": [27.1405, 38.4285], "time": "23:00"})
        self.assertEqual(r.status_code, 200, r.text)
        res = r.json()
        self.assertEqual(res["target"]["type"], "park")
        self.assertTrue(res["sun"]["sun_low"])
        self.assertIsNone(res["routes"]["shortest"]["shaded_share"])  # no direct sun: null, never 0

    def test_park_access_summary(self):
        r = client.post("/api/v1/ext/coolwalk/park_access", json={"target": {"type": "park", "id": "OS03406"}})
        self.assertEqual(r.status_code, 200, r.text)
        res = r.json()
        self.assertEqual(res["time"], "15:00")
        self.assertTrue(res["date"].endswith("-07-25"))
        self.assertLessEqual(res["sampled"], 200)
        self.assertGreater(res["sampled"], 0)
        self.assertTrue(0 <= res["mean_shaded_share"] <= 1)
        self.assertTrue(0 <= res["share_routes_lt_20pct"] <= 1)
        # nodes on the park edge have no network leg: counted apart, not as 0 % shade
        self.assertEqual(sum(b["n"] for b in res["histogram"]) + res["at_park_nodes"], res["sampled"])
        self.assertEqual(res["provenance"]["status"], "exploratory")

    def test_unknown_park_404(self):
        r = client.post("/api/v1/ext/coolwalk/route", json={"origin": [27.16, 38.42], "destination": {"type": "park", "id": "OS99999"}})
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
