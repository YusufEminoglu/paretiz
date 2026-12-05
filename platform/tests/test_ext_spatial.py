"""Tests for the 'spatial' extension (engine.ext_spatial_stats + /api/v1/ext/spatial/*)."""
from pathlib import Path
import math
import sys
import unittest

import numpy as np

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine import ext_spatial_stats as ess  # noqa: E402

CHAIN = [np.array([1]), np.array([0, 2]), np.array([1, 3]), np.array([2])]  # 0-1-2-3 rook chain
Y = np.array([1.0, 2.0, 3.0, 4.0])


class HandComputedStatisticsTests(unittest.TestCase):
    """x = [1,2,3,4] on a chain; values worked out by hand in the comments."""

    def test_global_moran_matches_hand_value(self):
        # z = [-1.5,-.5,.5,1.5], z'z = 5, row-standardised Wz = [-.5,-.5,.5,.5], z'Wz = 2, S0 = n → I = 2/5
        res = ess.global_moran(Y, CHAIN, permutations=0)
        self.assertAlmostEqual(res["I"], 0.4, places=12)
        self.assertAlmostEqual(res["expected_I"], -1 / 3, places=12)

    def test_local_moran_matches_hand_value(self):
        # I_i = (n-1) z_i lag_i / Σz²  → unit 0: 3·(-1.5)(-0.5)/5 = 0.45 ; unit 1: 3·(-0.5)(-0.5)/5 = 0.15
        st = ess.local_statistics(Y, CHAIN, permutations=0)
        np.testing.assert_allclose(st["lisa_I"], [0.45, 0.15, 0.15, 0.45], atol=1e-12)

    def test_gi_star_matches_hand_value(self):
        # unit 3: neighbours {2,3} incl. self → Σx = 7, W = 2, x̄ = 2.5, S = √(30/4 − 6.25) = √1.25
        # G* = (7 − 5) / (√1.25 · √((4·2 − 4)/3)) = 1.549193...
        st = ess.local_statistics(Y, CHAIN, permutations=0)
        expected3 = 2.0 / (math.sqrt(1.25) * math.sqrt(4.0 / 3.0))
        self.assertAlmostEqual(st["gi_z"][3], expected3, places=10)
        self.assertAlmostEqual(st["gi_z"][0], -expected3, places=10)  # symmetric end
        # unit 1: {0,1,2} → Σx = 6, W = 3: (6 − 7.5)/(√1.25·√((12 − 9)/3)) = −1.5/√1.25
        self.assertAlmostEqual(st["gi_z"][1], -1.5 / math.sqrt(1.25), places=10)

    def test_clustered_grid_is_significant_and_reproducible(self):
        side = 10
        xy = np.array([(i, j) for i in range(side) for j in range(side)], dtype=float)
        y = np.where(xy[:, 0] < 5, 10.0, 0.0) + np.random.default_rng(0).normal(0, 0.5, len(xy))
        nb = ess.knn_neighbors(xy, 4)
        g = ess.global_moran(y, nb, permutations=199, seed=7)
        self.assertGreater(g["I"], 0.7)
        self.assertLessEqual(g["p_sim"], 0.01)
        a = ess.local_statistics(y, nb, permutations=199, seed=7)
        b = ess.local_statistics(y, nb, permutations=199, seed=7)
        np.testing.assert_array_equal(a["lisa_p"], b["lisa_p"])  # fixed seed
        self.assertTrue(np.all(a["lisa_p"] >= 1 / 200) and np.all(a["lisa_p"] <= 0.5 + 1e-9))
        high = xy[:, 0] < 5
        self.assertTrue(set(np.unique(a["lisa_q"][high])) <= {0, 1, 4})  # HH (or HL/ns) on the high side
        self.assertGreater(int(np.sum(a["lisa_q"] == 1)), 20)
        self.assertGreater(int(np.sum(a["gi_class"][high] > 0)), 20)
        self.assertGreater(int(np.sum(a["gi_class"][~high] < 0)), 20)

    def test_random_pattern_global_moran_not_significant(self):
        rng = np.random.default_rng(3)
        xy = rng.uniform(0, 100, (200, 2))
        y = rng.normal(size=200)
        g = ess.global_moran(y, ess.knn_neighbors(xy, 6), permutations=199, seed=1)
        self.assertGreater(g["p_sim"], 0.05)

    def test_islands_are_null(self):
        nb = [np.array([1]), np.array([0, 2]), np.array([1]), np.array([], dtype=np.int64)]
        st = ess.local_statistics(np.array([1.0, 5.0, 2.0, 9.0]), nb, permutations=99)
        self.assertTrue(np.isnan(st["lisa_I"][3]) and np.isnan(st["gi_z"][3]))
        self.assertEqual(int(st["lisa_q"][3]), 0)


class GraphAndAlignmentTests(unittest.TestCase):
    def test_duplicate_edges_keep_minimum_not_sum(self):
        # (0,1) digitised twice + once reversed; csr conversion would otherwise sum them to 30
        a, b, length = ess._dedupe_edges(np.array([0, 1, 0, 2]), np.array([1, 0, 1, 3]), np.array([10.0, 8.0, 12.0, 5.0]))
        self.assertEqual(sorted(zip(a.tolist(), b.tolist(), length.tolist())), [(0, 1, 8.0), (2, 3, 5.0)])
        from scipy.sparse import coo_matrix
        m = coo_matrix((length, (a, b)), shape=(4, 4)).tocsr()
        self.assertEqual(m[0, 1], 8.0)

    def test_dedupe_edges_empty(self):
        a, b, length = ess._dedupe_edges(np.array([], dtype=int), np.array([], dtype=int), np.array([]))
        self.assertEqual((len(a), len(b), len(length)), (0, 0, 0))

    def test_nearest_distances_aligned_with_missing_geometries(self):
        import shapely

        parks = np.array([shapely.Point(0, 0), shapely.Point(100, 0)])
        tree = shapely.STRtree(parks)
        points = np.array([shapely.Point(3, 4), None, shapely.Point(), shapely.Point(100, 10)], dtype=object)
        d = ess.nearest_distances(tree, points)
        self.assertEqual(len(d), 4)
        self.assertAlmostEqual(d[0], 5.0)
        self.assertTrue(np.isnan(d[1]) and np.isnan(d[2]))  # Veri yok, not shifted
        self.assertAlmostEqual(d[3], 10.0)

    def test_parse_band_minutes(self):
        from api.extensions.spatial import parse_band_minutes

        self.assertEqual(parse_band_minutes({"interval_min": "5"}), 5.0)
        for bad in ("x", None, [], {"interval_min": None}, {"interval_min": "abc"}, {"interval_min": 0},
                    {"interval_min": 31}, {"interval_min": float("nan")}, {"interval_min": True}):
            with self.assertRaises(ValueError):
                parse_band_minutes(bad)


class WeightsTests(unittest.TestCase):
    def test_queen_contiguity_on_square_grid(self):
        from shapely.geometry import box

        cells = [box(i * 100, j * 100, (i + 1) * 100, (j + 1) * 100) for j in range(3) for i in range(3)]
        nb = ess.queen_neighbors_polygons(cells)
        self.assertEqual(len(nb[4]), 8)  # centre touches all
        self.assertEqual(len(nb[0]), 3)  # corner: edge, edge, vertex

    def test_h3_ring_neighbours(self):
        import h3

        centre = h3.latlng_to_cell(38.42, 27.14, 9)
        cells = [centre, *h3.grid_ring(centre, 1)]
        nb = ess.h3_queen_neighbors(cells)
        self.assertEqual(len(nb[0]), 6)
        self.assertEqual(len(nb[1]), 3)

    def test_subset_neighbors_reindexes(self):
        out = ess.subset_neighbors(CHAIN, np.array([True, False, True, True]))
        self.assertEqual([list(x) for x in out], [[], [2], [1]])


try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    from api.main import app as _app

    CLIENT = TestClient(_app if _app is not None else create_app())
except (ImportError, RuntimeError):
    CLIENT = None


@unittest.skipUnless(CLIENT is not None, "FastAPI TestClient unavailable")
class SpatialExtensionAPITests(unittest.TestCase):
    def assert_exploratory(self, payload):
        prov = payload["provenance"]
        self.assertEqual(prov["status"], "exploratory")
        self.assertFalse(prov["thesis_result"])
        self.assertTrue(prov["assumptions"])

    def test_catalog(self):
        res = CLIENT.get("/api/v1/ext/spatial/catalog")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("ag_2sfca", [m["key"] for m in data["metrics"]["mahalle"]])
        self.assertEqual(data["permutations"], [99, 199, 499])

    def test_hotspot_mahalle(self):
        res = CLIENT.get("/api/v1/ext/spatial/hotspot", params={"scale": "mahalle", "metric": "acil_yetersizlik", "permutations": 99})
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assert_exploratory(data)
        props = data["properties"]
        self.assertEqual(props["n_valid"] + props["n_null"], props["n_total"])
        # null-metric units stay on the map as "Veri yok" instead of being dropped
        self.assertEqual(len(data["features"]), props["n_total"])
        no_data = [f["properties"] for f in data["features"] if f["properties"]["lisa"] == "no_data"]
        self.assertEqual(len(no_data), props["n_null"])
        self.assertEqual(props["lisa_counts"]["no_data"], props["n_null"])
        self.assertTrue(all(p_["gi_class"] is None and p_["value"] is None for p_ in no_data))
        self.assertIsNotNone(props["global_moran"]["I"])
        first = data["features"][0]["properties"]
        self.assertIn(first["lisa"], {"HH", "LL", "HL", "LH", "ns", "island"})
        self.assertIn(first["gi_class"], range(-3, 4))
        again = CLIENT.get("/api/v1/ext/spatial/hotspot", params={"scale": "mahalle", "metric": "acil_yetersizlik", "permutations": 99}).json()
        self.assertTrue(again["cached"])

    def test_hotspot_validation(self):
        self.assertEqual(CLIENT.get("/api/v1/ext/spatial/hotspot", params={"permutations": 50}).status_code, 422)
        self.assertEqual(CLIENT.get("/api/v1/ext/spatial/hotspot", params={"metric": "nope"}).status_code, 422)

    def test_zonal_buffer_and_polygon(self):
        res = CLIENT.post("/api/v1/ext/spatial/zonal", json={"geometry": {"type": "Point", "coordinates": [27.14, 38.42]}, "radius_m": 600})
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assert_exploratory(data)
        s = data["summary"]
        self.assertAlmostEqual(s["area_m2"], math.pi * 600 ** 2, delta=0.01 * math.pi * 600 ** 2)  # metric buffer
        self.assertGreater(s["population_grid"], 0)
        self.assertGreaterEqual(s["park_area_m2"], 0)
        self.assertIn("insufficiency_rate", s["metrics"])
        ring = [[27.130, 38.415], [27.150, 38.415], [27.150, 38.428], [27.130, 38.428], [27.130, 38.415]]
        poly = CLIENT.post("/api/v1/ext/spatial/zonal", json={"geometry": {"type": "Polygon", "coordinates": [ring]}})
        self.assertEqual(poly.status_code, 200, poly.text)
        self.assertEqual(poly.json()["mode"], "polygon")

    def test_zonal_outside_study_area_keeps_nulls(self):
        res = CLIENT.post("/api/v1/ext/spatial/zonal", json={"geometry": {"type": "Point", "coordinates": [26.0, 39.5]}, "radius_m": 300})
        self.assertEqual(res.status_code, 200)
        s = res.json()["summary"]
        self.assertIsNone(s["population_grid"])
        self.assertIsNone(s["park_m2_per_person"])
        self.assertIsNone(s["metrics"]["green_2sfca_800m_access_m2_per_person"])

    def test_zonal_validation(self):
        bad = CLIENT.post("/api/v1/ext/spatial/zonal", json={"geometry": {"type": "Point", "coordinates": [27.14, 38.42]}, "radius_m": 9000})
        self.assertEqual(bad.status_code, 422)
        self.assertEqual(CLIENT.post("/api/v1/ext/spatial/zonal", json={"geometry": None}).status_code, 422)

    def test_band_coverage_nested(self):
        def square(d):
            return {"type": "Polygon", "coordinates": [[[27.14 - d, 38.42 - d], [27.14 + d, 38.42 - d], [27.14 + d, 38.42 + d], [27.14 - d, 38.42 + d], [27.14 - d, 38.42 - d]]]}
        res = CLIENT.post("/api/v1/ext/spatial/band-coverage", json={"bands": [{"interval_min": 10, "geometry": square(0.006)}, {"interval_min": 5, "geometry": square(0.003)}]})
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assert_exploratory(data)
        b5, b10 = data["bands"]
        self.assertEqual((b5["interval_min"], b10["interval_min"]), (5, 10))
        self.assertAlmostEqual(b5["cumulative"]["population_grid"] + b10["band"]["population_grid"], b10["cumulative"]["population_grid"], delta=1.0)

    def test_band_coverage_malformed_bands_are_422(self):
        url = "/api/v1/ext/spatial/band-coverage"
        self.assertEqual(CLIENT.post(url, json={"bands": ["not-a-dict"]}).status_code, 422)
        self.assertEqual(CLIENT.post(url, json={"bands": [{"interval_min": None, "geometry": None}]}).status_code, 422)

    def test_gaps_mahalle(self):
        res = CLIENT.get("/api/v1/ext/spatial/gaps", params={"scale": "mahalle"})
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assert_exploratory(data)
        self.assertEqual(len(data["features"]), 391)
        pairs = [(f["properties"]["d_network"], f["properties"]["d_euclid"]) for f in data["features"]]
        both = [(n, e) for n, e in pairs if n is not None and e is not None]
        self.assertGreater(len(both), 300)
        # network distance (snap + path to a node ≤50 m from a park) is not shorter than straight line minus the tolerance
        self.assertTrue(all(n >= e - ess.PARK_ACCESS_TOLERANCE_M - 1 for n, e in both))
        self.assertEqual([row["threshold_m"] for row in data["properties"]["curve"]], [300, 500, 800, 1000])


if __name__ == "__main__":
    unittest.main()
