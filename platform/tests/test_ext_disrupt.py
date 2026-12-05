"""Network disruption (/api/v1/ext/disrupt/*): engine units on a synthetic graph + HTTP contracts on real data."""

from pathlib import Path
import math
import re
import sys
import threading
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

import numpy as np  # noqa: E402

from engine.ext_disrupt import DisruptData, parse_closures  # noqa: E402
from engine.ext_whatif import Graph, WhatIfInvalid, collapse_undirected  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


def _fake(ui, vi, w, geoms=None, ap=None):
    import shapely

    data = DisruptData.__new__(DisruptData)
    data._lock = threading.RLock()
    ui, vi, w = np.asarray(ui), np.asarray(vi), np.asarray(w, dtype=float)
    geoms = np.asarray(geoms if geoms is not None else [shapely.LineString([(0, 0), (1, 0)])] * len(ui), dtype=object)
    data._edges = {"ui": ui, "vi": vi, "n": int(max(ui.max(), vi.max()) + 1), "geoms": geoms, "tree": shapely.STRtree(geoms),
                   "length": w.copy(), "w": {"daily": w}, "n2_closed": np.zeros(len(ui), dtype=bool)}
    if ap:
        fac = sorted({f for f, _, _ in ap})
        index = {f: i for i, f in enumerate(fac)}
        data._ap = {"code": np.array([index[f] for f, _, _ in ap]), "fac": fac, "index": index,
                    "node": np.array([n for _, n, _ in ap]), "conn_s": np.array([c for _, _, c in ap], dtype=float)}
    return data


class SyntheticDisruptionTests(unittest.TestCase):
    """Path 0-1-2-3 (100 s each) plus a 500 s detour 0-3; park F0 at node 0, park F1 at node 3 (10 s connector)."""

    UI, VI, W = [0, 1, 2, 0], [1, 2, 3, 3], [100.0, 100.0, 100.0, 500.0]

    def intact(self, data):
        return Graph(4, *collapse_undirected(data._edges["ui"], data._edges["vi"], data._edges["w"]["daily"]))

    def test_closure_removes_paths_and_reroutes(self):
        data = _fake(self.UI, self.VI, self.W, ap=[("F0", 0, 0.0)])
        t0, _, _ = data.route(self.intact(data), ["F0"])
        np.testing.assert_allclose(t0, [1e-9, 100, 200, 300], atol=1e-6)
        remove = np.array([False, True, False, False])
        g = data.disrupted_graph("daily", remove, np.zeros(4, bool), 1.0)
        t1, _, _ = data.route(g, ["F0"])
        np.testing.assert_allclose(t1, [1e-9, 100, 600, 500], atol=1e-6)  # 2 is now reached over the detour

    def test_disconnection_gives_inf_not_zero(self):
        data = _fake(self.UI, self.VI, self.W, ap=[("F0", 0, 0.0)])
        g = data.disrupted_graph("daily", np.array([False, True, False, True]), np.zeros(4, bool), 1.0)
        t, near, _ = data.route(g, ["F0"])
        self.assertTrue(math.isinf(t[2]) and math.isinf(t[3]))
        self.assertEqual(list(near[2:]), [-1, -1])

    def test_partial_slowdown(self):
        data = _fake(self.UI, self.VI, self.W, ap=[("F0", 0, 0.0)])
        g = data.disrupted_graph("daily", np.zeros(4, bool), np.array([False, True, False, False]), 3.0)
        t, _, _ = data.route(g, ["F0"])
        np.testing.assert_allclose(t, [1e-9, 100, 400, 500], atol=1e-6)  # 1-2 costs 300 s; 3 ties at 500 s

    def test_nearest_facility_and_cutoff(self):
        data = _fake(self.UI, self.VI, self.W, ap=[("F0", 0, 0.0), ("F1", 3, 10.0), ("F1", 2, 50.0)])
        t, near, ids = data.route(self.intact(data), ["F0", "F1"], limit=150)
        np.testing.assert_allclose(t, [1e-9, 100, 50, 10], atol=1e-6)
        self.assertEqual([ids[i] for i in near], ["F0", "F0", "F1", "F1"])
        t2, _, _ = data.route(self.intact(data), ["F0"], limit=150)
        self.assertTrue(np.isinf(t2[2:]).all())

    def test_unknown_facility_has_no_source(self):
        data = _fake(self.UI, self.VI, self.W, ap=[("F0", 0, 0.0)])
        t, near, used = data.route(self.intact(data), ["NOPE"])
        self.assertEqual(used, [])
        self.assertTrue(np.isinf(t).all())

    def test_line_closure_keeps_cross_streets_area_takes_all(self):
        import shapely

        geoms = [shapely.LineString([(0, 0), (100, 0)]), shapely.LineString([(50, 0), (50, 100)]), shapely.LineString([(0, 200), (100, 200)])]
        data = _fake([0, 1, 3], [1, 2, 4], [100.0, 100.0, 100.0], geoms=geoms)
        line = shapely.LineString([(0, 0), (100, 0)]).buffer(10)
        self.assertEqual(data.closure_edges([line], ["line"], 10.0).tolist(), [0])
        area = shapely.box(40, 40, 60, 60)
        self.assertEqual(data.closure_edges([area], ["area"], 10.0).tolist(), [1])


class ClosureValidationTests(unittest.TestCase):
    def test_bad_preset_types_are_invalid_not_type_errors(self):
        data = _fake([0], [1], [1.0])
        for bad in (5, {"a06_n2": True}, [1], "a06_n2"):
            with self.assertRaises(WhatIfInvalid):
                data.evaluate(closures=None, presets=bad)

    def test_comb_closure_rejected(self):
        from tests.test_ext_whatif import _comb

        data = _fake([0], [1], [1.0])
        with self.assertRaises(WhatIfInvalid) as cm:
            data.evaluate(closures=[_comb(teeth=498, height=0.3)])
        self.assertIn("çevresi", str(cm.exception))

    def test_line_is_buffered_polygon(self):
        geoms, kinds = parse_closures([{"type": "LineString", "coordinates": [[27.14, 38.43], [27.145, 38.43]]}], 10.0, return_kinds=True)
        self.assertEqual(kinds, ["line"])
        self.assertEqual(geoms[0].geom_type, "Polygon")
        self.assertAlmostEqual(geoms[0].area, 435 * 20 + math.pi * 100, delta=400)

    def test_invalid_inputs(self):
        bowtie = {"type": "Polygon", "coordinates": [[[27.14, 38.42], [27.15, 38.43], [27.15, 38.42], [27.14, 38.43], [27.14, 38.42]]]}
        for bad in ([bowtie], [{"type": "Point", "coordinates": [27, 38]}], [{"type": "LineString", "coordinates": [[27, 38], [500, 38]]}],
                    "x", [{"type": "LineString", "coordinates": [[27.1, 38.4], [27.2, 38.4]]}] * 31):
            with self.assertRaises(WhatIfInvalid):
                parse_closures(bad, 10.0)


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class DisruptApiTests(unittest.TestCase):
    BUCA = {"type": "Polygon", "coordinates": [[[27.170, 38.388], [27.178, 38.388], [27.178, 38.394], [27.170, 38.394], [27.170, 38.388]]]}
    LINE = {"type": "LineString", "coordinates": [[27.1712, 38.3905], [27.1768, 38.3905]]}

    @classmethod
    def setUpClass(cls):
        st = client.get("/api/v1/ext/disrupt/status")
        if st.status_code != 200:
            raise unittest.SkipTest("disrupt eklentisi yüklenemedi")
        cls.status = st.json()
        cls.full = all(cls.status["whatif"]["sources"].values())

    def need_data(self):
        if not self.full:
            self.skipTest("tez verisi eksik")

    def post(self, body):
        return client.post("/api/v1/ext/disrupt/evaluate", json=body)

    def test_status(self):
        self.assertEqual(self.status["provenance"]["status"], "exploratory")
        self.assertEqual({p["id"] for p in self.status["presets"]}, {"a06_n2", "debris_rockfall"})

    def test_422_cases(self):
        bowtie = {"type": "Polygon", "coordinates": [[[27.14, 38.42], [27.15, 38.43], [27.15, 38.42], [27.14, 38.43], [27.14, 38.42]]]}
        ankara = {"type": "Polygon", "coordinates": [[[32.85, 39.93], [32.86, 39.93], [32.86, 39.94], [32.85, 39.94], [32.85, 39.93]]]}
        cases = [{}, {"closures": [bowtie]}, {"presets": 5}, {"presets": {"a06_n2": True}}, {"presets": [1]}, {"closures": [self.BUCA], "effect": "slow", "factor": 100},
                 {"closures": [self.BUCA], "mode": "car"}, {"presets": ["nope"]}, {"closures": [self.LINE], "buffer_m": 500}]
        if self.full:
            cases.append({"closures": [ankara]})
        for body in cases:
            r = self.post(body)
            self.assertEqual(r.status_code, 422, (body, r.text))

    def test_intact_reproduces_published_baseline(self):
        self.need_data()
        for mode in ("daily", "emergency"):
            body = self.post({"closures": [self.BUCA], "mode": mode}).json()
            chk = body["intact_check"]
            self.assertLess(chk["max_abs_diff_s"], 0.05)
            self.assertEqual(chk["reach_mismatch_nodes"], 0)
            self.assertGreater(chk["nodes_compared"], 40000)

    def test_area_closure_loses_access(self):
        self.need_data()
        r = self.post({"closures": [self.BUCA], "mode": "daily"})
        self.assertEqual(r.status_code, 200, r.text)
        b = r.json()
        self.assertEqual(b["provenance"]["status"], "exploratory")
        self.assertGreater(b["edges"]["affected"], 0)
        for t in b["totals"]:
            self.assertEqual(t["pop_new"], 0.0)                 # closing edges never shortens a time
            self.assertGreaterEqual(t["pop_lost"], 0.0)
            self.assertLessEqual(t["pop_after"], t["pop_before"])
        self.assertGreater(b["worsened_pop"], 0)
        self.assertGreater(len(b["parks_top"]), 0)
        for f in b["nodes"]["features"]:
            p = f["properties"]
            self.assertTrue(p["unreach"] or p["dt_s"] > 0)

    def test_slow_is_milder_than_remove_and_line_closure(self):
        self.need_data()
        rem = self.post({"closures": [self.BUCA]}).json()
        slow = self.post({"closures": [self.BUCA], "effect": "slow", "factor": 3}).json()
        self.assertEqual(slow["unreachable_pop"], 0.0)
        self.assertLessEqual(slow["totals"][-1]["pop_lost"], rem["totals"][-1]["pop_lost"])
        line = self.post({"closures": [self.LINE], "mode": "emergency"})
        self.assertIn(line.status_code, (200, 422), line.text)

    def test_portfolio_softening(self):
        self.need_data()
        data = client.app.state.ext_disrupt
        ap = data.access_points()
        creates = [c for c in ap["fac"] if c.startswith("CRE")][:30]
        b = self.post({"closures": [self.BUCA], "portfolio": {"run_id": "r", "solution_id": "s", "candidate_ids": creates}}).json()
        p = b["portfolio"]
        self.assertEqual(p["create_used"], len(creates))
        for row in p["totals"]:
            self.assertLessEqual(row["lost_with"], row["lost_without"] + 1e-6)
            self.assertGreaterEqual(row["within_disrupted_portfolio"], row["within_disrupted"] - 1e-6)

    def test_preset_and_pdf(self):
        self.need_data()
        r = self.post({"presets": ["a06_n2"], "mode": "emergency"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["edges"]["preset"], 15644)
        pdf = client.post("/api/v1/ext/disrupt/report.pdf", json={"closures": [self.BUCA], "mode": "daily"})
        self.assertEqual(pdf.status_code, 200, pdf.text)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page(?!s)", pdf.content)), 1)


if __name__ == "__main__":
    unittest.main()
