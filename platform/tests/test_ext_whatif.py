"""Rapid impact of a new / closed park (/api/v1/ext/whatif/*): engine units on synthetic data + HTTP contracts on real data."""

from pathlib import Path
import math
import re
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

import numpy as np  # noqa: E402

from engine.ext_whatif import (  # noqa: E402
    Graph, WhatIfData, WhatIfInvalid, check_site, collapse_undirected, impact, parse_polygon, parse_thresholds, sample_boundary,
)

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


def _comb(lon=27.14, lat=38.42, teeth=498, width=0.004, height=0.03):
    """Valid comb polygon: ~2,000 vertices, ~0.3 km² but a perimeter of tens of km (thin teeth)."""
    dx = width / teeth
    ring = [[lon, lat]]
    for i in range(teeth):
        x = lon + i * dx
        ring += [[x + dx * 0.1, lat], [x + dx * 0.1, lat + height], [x + dx * 0.2, lat + height], [x + dx * 0.2, lat]]
    ring += [[lon + width, lat], [lon + width, lat - 0.0005], [lon, lat - 0.0005], [lon, lat]]
    return {"type": "Polygon", "coordinates": [ring]}


def _square(lon, lat, d):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


class SyntheticGraphTests(unittest.TestCase):
    """Path graph 0-1-2-3-4 (100 s per edge) with a parallel slower 1-2 edge and a self loop."""

    def graph(self):
        u = np.array([0, 1, 1, 2, 3, 2])
        v = np.array([1, 2, 2, 3, 4, 2])
        w = np.array([100.0, 100.0, 250.0, 100.0, 100.0, 5.0])
        lo, hi, ww = collapse_undirected(u, v, w)
        return Graph(5, lo, hi, ww), (lo, hi, ww)

    def test_collapse_keeps_cheapest_parallel_and_drops_loops(self):
        _, (lo, hi, w) = self.graph()
        self.assertEqual(len(lo), 4)
        pair = dict(zip(zip(lo.tolist(), hi.tolist()), w.tolist()))
        self.assertEqual(pair[(1, 2)], 100.0)
        self.assertNotIn((2, 2), pair)

    def test_single_source_includes_connector(self):
        g, _ = self.graph()
        t = g.times_from(np.array([0]), np.array([10.0]), 1000)
        np.testing.assert_allclose(t, [10, 110, 210, 310, 410])

    def test_multi_source_takes_minimum_and_cheapest_duplicate_connector(self):
        g, _ = self.graph()
        t = g.times_from(np.array([0, 4, 4]), np.array([0.0, 50.0, 20.0]), 1000)
        np.testing.assert_allclose(t, [1e-9, 100, 200, 120, 20], atol=1e-6)

    def test_limit_cuts_to_inf(self):
        g, _ = self.graph()
        t = g.times_from(np.array([0]), np.array([0.0]), 150)
        self.assertTrue(np.isfinite(t[:2]).all())
        self.assertTrue(np.isinf(t[2:]).all())

    def test_no_entry_is_all_inf(self):
        g, _ = self.graph()
        self.assertTrue(np.isinf(g.times_from(np.array([], dtype=int), np.array([]), 900)).all())

    def test_boundary_sampling_every_50m(self):
        from shapely.geometry import box

        pts = sample_boundary(box(0, 0, 100, 100))
        self.assertEqual(len(pts), 8)


class ImpactTests(unittest.TestCase):
    d = np.array([10.0, 20.0, 30.0, 40.0])
    w = np.array([1.0, 0.5, 1.0, 2.0])

    def test_min_baseline_new_and_threshold_counts(self):
        base = np.array([200.0, 700.0, np.inf, 1000.0])
        new = np.array([400.0, 250.0, 500.0, np.inf])
        after = np.minimum(base, new)
        res = impact(base, after, self.d, self.w, [300, 600], area_m2=5000.0)
        t300, t600 = res["totals"]
        self.assertEqual(t300["pop_new"], 20.0)                 # node 1: 700 -> 250
        self.assertEqual(t300["wpop_new"], 10.0)
        self.assertAlmostEqual(t300["mean_gain_new_s"], 450.0)
        self.assertEqual(t600["pop_new"], 50.0)                 # nodes 1 and 2
        self.assertEqual(t600["pop_new_before_unknown"], 30.0)  # node 2 had no baseline within the cutoff
        self.assertAlmostEqual(t600["mean_gain_new_s"], 450.0)  # unknown Δt is excluded, never zero-filled
        self.assertAlmostEqual(t600["m2_per_new_person"], 100.0)
        self.assertEqual(res["improved_pop"], 50.0)
        self.assertEqual(t300["pop_lost"], 0.0)

    def test_nothing_new_gives_null_not_zero(self):
        base = np.array([100.0, 100.0, 100.0, 100.0])
        res = impact(base, base.copy(), self.d, self.w, [300], area_m2=1000.0)
        self.assertEqual(res["totals"][0]["pop_new"], 0.0)
        self.assertIsNone(res["totals"][0]["mean_gain_new_s"])
        self.assertIsNone(res["totals"][0]["m2_per_new_person"])
        self.assertIsNone(res["mean_gain_s"])

    def test_closure_counts_losses(self):
        base = np.array([200.0, 500.0, 100.0, np.inf])
        after = np.array([400.0, 500.0, np.inf, np.inf])
        res = impact(base, after, self.d, self.w, [300])
        t = res["totals"][0]
        self.assertEqual(t["pop_lost"], 40.0)
        self.assertEqual(t["pop_lost_after_unknown"], 30.0)
        self.assertAlmostEqual(t["mean_loss_lost_s"], 200.0)
        self.assertEqual(res["worsened_pop"], 40.0)
        self.assertIsNone(t["m2_per_new_person"])


class ClosingTests(unittest.TestCase):
    """baseline_without on a fake OD: node 0 served by F0 (100 s) and F1 (300 s), node 1 only by F0."""

    def test_removing_a_facility_falls_back_to_the_rest(self):
        data = WhatIfData.__new__(WhatIfData)
        import threading

        data._lock = threading.RLock()
        data._supply = {}
        net = {"node_ids": np.array([1, 2]), "baseline": {"daily": np.array([100.0, 200.0], dtype=np.float32)},
               "fac_index": {"F0": 0, "F1": 1}, "offsets": np.array([0, 2, 3]),
               "nodes_sorted": np.array([0, 1, 0], dtype=np.int32),
               "costs": {"cost_s_N0": np.array([100.0, 200.0, 300.0], dtype=np.float32)}}
        data.base = lambda: net
        data.context = lambda: {"parks": {"daily": {"ids": {"F0", "F1"}}}}
        after, n = data.baseline_without("daily", "F0")
        self.assertEqual(n, 2)
        self.assertEqual(after[0], 300.0)
        self.assertTrue(math.isinf(after[1]))
        after1, _ = data.baseline_without("daily", "F1")
        np.testing.assert_allclose(after1, [100.0, 200.0])
        with self.assertRaises(WhatIfInvalid):
            data.baseline_without("daily", "F9")


class GeometryValidationTests(unittest.TestCase):
    def test_self_intersection_rejected(self):
        bowtie = {"type": "Polygon", "coordinates": [[[27.14, 38.42], [27.15, 38.43], [27.15, 38.42], [27.14, 38.43], [27.14, 38.42]]]}
        with self.assertRaises(WhatIfInvalid) as cm:
            parse_polygon(bowtie)
        self.assertIn("kendini kesiyor", str(cm.exception))

    def test_bad_inputs_rejected(self):
        for bad in ({"type": "Point", "coordinates": [27, 38]}, {"type": "Polygon", "coordinates": [[[27, 38], [27.1, 38]]]},
                    {"type": "Polygon", "coordinates": [[[27, 38], [270, 38], [27, 39], [27, 38]]]}, None):
            with self.assertRaises(WhatIfInvalid):
                parse_polygon(bad)

    def test_area_and_study_area(self):
        from shapely.geometry import box

        study = box(0, 0, 10000, 10000)
        with self.assertRaises(WhatIfInvalid):
            check_site(box(0, 0, 1500, 1500), study)          # 2.25 km² > 2 km²
        with self.assertRaises(WhatIfInvalid):
            check_site(box(20000, 0, 20100, 100), study)       # outside
        with self.assertRaises(WhatIfInvalid):
            check_site(box(0, 0, 5, 5), study)                 # too small
        self.assertAlmostEqual(check_site(box(100, 100, 200, 200), study)["inside_share"], 1.0)

    def test_long_perimeter_rejected_and_sampling_capped(self):
        import time

        from shapely.geometry import LineString, Polygon
        from engine.ext_whatif import MAX_BOUNDARY_SAMPLES, to_5253

        g = to_5253(parse_polygon(_comb()))
        self.assertTrue(g.is_valid)
        self.assertGreater(g.length, 50_000)
        t0 = time.perf_counter()
        with self.assertRaises(WhatIfInvalid) as cm:
            check_site(g, None)
        self.assertIn("çevresi", str(cm.exception))
        self.assertLess(time.perf_counter() - t0, 1.0)
        long_ring = Polygon(LineString([(0, 0), (1_000_000, 0), (1_000_000, 1), (0, 1)]).coords)
        self.assertLessEqual(len(sample_boundary(long_ring)), MAX_BOUNDARY_SAMPLES)

    def test_thresholds(self):
        self.assertEqual(parse_thresholds(None), [300, 600, 900])
        self.assertEqual(parse_thresholds([900, 300, 300]), [300, 900])
        for bad in ([10], [5000], ["a"], [], [60, 120, 180, 240, 300]):
            with self.assertRaises(WhatIfInvalid):
                parse_thresholds(bad)


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class WhatIfApiTests(unittest.TestCase):
    # ~100 m × 110 m site in Bornova (Kazımdirik) and a small site in Konak (Alsancak)
    BORNOVA = _square(27.2150, 38.4600, 0.0011)
    KONAK = _square(27.1420, 38.4330, 0.0008)

    @classmethod
    def setUpClass(cls):
        st = client.get("/api/v1/ext/whatif/status")
        if st.status_code != 200:
            raise unittest.SkipTest("whatif eklentisi yüklenemedi")
        cls.status = st.json()
        cls.full = all(cls.status["sources"].values())

    def test_status_has_provenance(self):
        self.assertEqual(self.status["provenance"]["status"], "exploratory")
        self.assertEqual(self.status["thresholds_default_s"], [300, 600, 900])

    def need_data(self):
        if not self.full:
            self.skipTest(f"tez verisi eksik: {self.status['sources']}")

    def test_self_intersecting_is_422(self):
        bowtie = {"type": "Polygon", "coordinates": [[[27.14, 38.42], [27.15, 38.43], [27.15, 38.42], [27.14, 38.43], [27.14, 38.42]]]}
        r = client.post("/api/v1/ext/whatif/evaluate", json={"geometry": bowtie})
        self.assertEqual(r.status_code, 422, r.text)
        self.assertIn("kendini kesiyor", r.json()["detail"])

    def test_too_large_is_422(self):
        r = client.post("/api/v1/ext/whatif/evaluate", json={"geometry": _square(27.13, 38.41, 0.02)})  # ~3.9 km²
        self.assertEqual(r.status_code, 422, r.text)
        self.assertIn("büyük", r.json()["detail"])

    def test_outside_study_area_is_422(self):
        r = client.post("/api/v1/ext/whatif/evaluate", json={"geometry": _square(32.85, 39.93, 0.002)})  # Ankara
        self.assertEqual(r.status_code, 422, r.text)
        self.assertIn("dışında", r.json()["detail"])

    def test_comb_polygon_is_fast_422(self):
        import time

        t0 = time.perf_counter()
        r = client.post("/api/v1/ext/whatif/evaluate", json={"geometry": _comb()})
        self.assertEqual(r.status_code, 422, r.text)
        self.assertIn("çevresi", r.json()["detail"])
        self.assertLess(time.perf_counter() - t0, 2.0)

    def test_bad_mode_is_422(self):
        r = client.post("/api/v1/ext/whatif/evaluate", json={"geometry": self.KONAK, "mode": "car"})
        self.assertEqual(r.status_code, 422)

    def check_result(self, body):
        self.assertEqual(body["provenance"]["status"], "exploratory")
        for t in body["totals"]:
            for key in ("pop_new", "wpop_new", "pop_lost", "pop_before", "pop_after"):
                self.assertGreaterEqual(t[key], 0.0)
            self.assertGreaterEqual(t["pop_after"], t["pop_before"])
        self.assertGreaterEqual(body["improved_pop"], 0.0)
        self.assertGreater(body["site"]["area_m2"], 0)
        self.assertLess(abs(body["site"]["area_m2"] - body["site"]["area_geodesic_m2"]) / body["site"]["area_m2"], 0.01)
        self.assertLessEqual(len(body["mahalle_top"]), 15)
        for f in body["nodes"]["features"]:
            p = f["properties"]
            if p["dt_s"] is not None:
                self.assertLess(p["dt_s"], 0)  # a new park can only shorten times

    def test_evaluate_bornova_daily_and_emergency(self):
        self.need_data()
        for mode in ("daily", "emergency"):
            r = client.post("/api/v1/ext/whatif/evaluate", json={"geometry": self.BORNOVA, "mode": mode})
            self.assertEqual(r.status_code, 200, r.text)
            body = r.json()
            self.assertEqual(body["kind"], "new")
            self.assertEqual(body["thresholds_s"], [300, 600, 900])
            self.check_result(body)

    def test_evaluate_konak_point_area(self):
        self.need_data()
        r = client.post("/api/v1/ext/whatif/evaluate", json={"point": [27.1424, 38.4334], "area_m2": 5000, "thresholds": [300, 600]})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["site"]["source"], "point_area")
        self.assertAlmostEqual(body["site"]["area_m2"], 5000, delta=50)
        self.check_result(body)

    def test_close_existing_park(self):
        self.need_data()
        data = client.app.state.ext_whatif
        frame = data.context()["parks"]["daily"]["frame"]
        pid = str(frame.loc[frame["routed_id"].notna(), "facility_id"].iloc[0])
        r = client.post("/api/v1/ext/whatif/evaluate", json={"close_park_id": pid})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["kind"], "close")
        self.assertEqual(body["improved_pop"], 0.0)
        for t in body["totals"]:
            self.assertEqual(t["pop_new"], 0.0)
            self.assertLessEqual(t["pop_after"], t["pop_before"])

    def test_routing_reproduces_published_od(self):
        """Same graph, costs and access rule: an existing park's routed times match the published OD."""
        self.need_data()
        import pandas as pd
        from engine.ext_whatif import BASE_SPEED_MPS, MODES

        data = client.app.state.ext_whatif
        ap_path = data.thesis_root / "03_data_repository/02_interim/thesis_final/tf_access_points_existing.parquet"
        if not ap_path.is_file():
            self.skipTest("erişim noktası tablosu yok")
        ap = pd.read_parquet(ap_path, columns=["facility_id", "node_id", "connector_m"])
        net = data.base()
        node_ids = data.nodes()["node_ids"]
        for fid in ap["facility_id"].drop_duplicates().iloc[:3]:
            a = ap[ap["facility_id"] == fid]
            gi = np.searchsorted(node_ids, a["node_id"].to_numpy())
            for mode, (col, _) in MODES.items():
                times = data.graphs()[mode].times_from(gi, a["connector_m"].to_numpy() / BASE_SPEED_MPS, 1800)
                nodes, cost = data.sites()._rows_of(fid, col)
                fin = np.isfinite(cost)
                diff = np.abs(times[net["_whatif_gix"][nodes[fin]]] - cost[fin])
                self.assertLess(float(diff.max()), 0.05, f"{fid} {mode}")

    def test_pdf_is_one_page(self):
        self.need_data()
        r = client.post("/api/v1/ext/whatif/report.pdf", json={"geometry": self.KONAK, "mode": "daily"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["content-type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        pages = len(re.findall(rb"/Type\s*/Page(?!s)", r.content))
        self.assertEqual(pages, 1)
        r_en = client.post("/api/v1/ext/whatif/report.pdf?lang=en", json={"geometry": self.KONAK, "mode": "emergency"})
        self.assertEqual(r_en.status_code, 200, r_en.text)
        self.assertEqual(len(re.findall(rb"/Type\s*/Page(?!s)", r_en.content)), 1)


if __name__ == "__main__":
    unittest.main()
