"""Budget–Benefit Curve (Bütçe–Kazanç Eğrisi) — engine tests on a synthetic front + HTTP contracts (/api/v1/ext/budget/*).

Real-data HTTP tests are skipped when the published assembled runs are absent. No network requests.
"""

from pathlib import Path
import math
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine import ext_budget as B  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    _app = create_app()
    client = TestClient(_app)
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False

GUNDELIK = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"
AFET = "20261118T185400Z_full_fur_assembled_afet_4d6135eb"

# (U min, C min, R min, Q min, served) — nondominated in (U, C, Q); R is maximised here to test sense handling.
PTS = {
    "S0": (100.0, 50.0, 1.0, 0.0, 1000.0),
    "S1": (80.0, 52.0, 2.0, 10.0, 1100.0),
    "S2": (70.0, 48.0, 3.0, 20.0, None),
    "S3": (65.0, 60.0, 0.5, 30.0, 1300.0),
    "S4": (64.0, 47.0, 4.0, 40.0, 1250.0),
    "S5": (63.5, 55.0, 2.5, 50.0, 1320.0),
}


def contract(r_sense="max", q_sense="min", pts=PTS):
    objs = [{"key": "U", "direction": "minimize", "unit": "weighted persons"},
            {"key": "C", "direction": "minimize", "unit": "seconds"},
            {"key": "R", "direction": "maximize" if r_sense == "max" else "minimize", "unit": "seconds"},
            {"key": "Q", "direction": "minimize" if q_sense == "min" else "maximize", "unit": "relative_proxy_only"}]
    sols = []
    for sid, (u, c, r, q, _) in pts.items():
        sols.append({"solution_id": sid, "objective_values": {"U": u, "C": c, "R": r, "Q": q},
                     "selected_interventions": [{"candidate_id": f"CRE{sid}", "kind": "create"}, {"candidate_id": f"UPG{sid}", "kind": "upgrade"}]})
    raw = {"pareto_solutions": [{"solution_id": sid, "served": v[4]} for sid, v in pts.items()],
           "manifest": {"instance": {"budget": 50.0, "total_candidate_cost": 500.0}}}
    return {"objectives": objs, "pareto_front": {"solutions": sols}}, raw


def front(**kw):
    c, raw = contract(**kw)
    return B.budget_front(c, raw, "synthetic")


class EngineTests(unittest.TestCase):
    def test_meta_and_senses(self):
        f = front()
        self.assertEqual(f.series, ["U", "C", "R", "served"])
        self.assertEqual(f.series_sense["R"], -1.0)
        self.assertEqual(f.series_sense["served"], -1.0)
        m = f.meta()
        self.assertEqual(m["q_min"], 0.0)
        self.assertEqual(m["q_max"], 50.0)
        self.assertAlmostEqual(m["budget_cap_share_of_total"], 0.1)
        self.assertEqual(m["served"]["n_missing"], 1)

    def test_step_function_with_senses(self):
        f = front()
        # U (min): best within Q <= B
        self.assertEqual(f.attain("U", 0.0), (100.0, "S0"))
        self.assertEqual(f.attain("U", 9.99), (100.0, "S0"))
        self.assertEqual(f.attain("U", 10.0), (80.0, "S1"))
        self.assertEqual(f.attain("U", 35.0), (65.0, "S3"))
        self.assertEqual(f.attain("U", 1e9), (63.5, "S5"))
        # C (min) is not monotone in Q on the front: S3/S5 do not improve it
        self.assertEqual(f.attain("C", 35.0), (48.0, "S2"))
        self.assertEqual(f.attain("C", 50.0), (47.0, "S4"))
        # R maximised: highest value within budget
        self.assertEqual(f.attain("R", 25.0), (3.0, "S2"))
        self.assertEqual(f.attain("R", 35.0), (3.0, "S2"))
        self.assertEqual(f.attain("R", 40.0), (4.0, "S4"))
        # served maximised; S2 is Veri yok and is skipped, never zero-filled
        self.assertEqual(f.attain("served", 20.0), (1100.0, "S1"))
        self.assertEqual(f.attain("served", 50.0), (1320.0, "S5"))
        # below the cheapest solution: Veri yok
        self.assertEqual(f.attain("U", -1.0), (None, None))
        self.assertEqual(f.count_within(-1.0), 0)

    def test_curve_monotone_and_ids(self):
        f = front()
        c = B.curve(f, steps=6)
        self.assertEqual(c["levels"], [0.0, 10.0, 20.0, 30.0, 40.0, 50.0])
        self.assertEqual(c["series"]["U"]["values"], [100.0, 80.0, 70.0, 65.0, 64.0, 63.5])
        self.assertEqual(c["series"]["U"]["ids"], ["S0", "S1", "S2", "S3", "S4", "S5"])
        self.assertEqual(c["n_within"], [1, 2, 3, 4, 5, 6])
        r = c["series"]["R"]["values"]
        self.assertTrue(all(b >= a for a, b in zip(r, r[1:])))
        self.assertIn("S4", c["records"])
        self.assertEqual(c["records"]["S4"]["n_create"], 1)
        self.assertEqual(c["records"]["S4"]["n_upgrade"], 1)
        self.assertIsNone(c["records"]["S2"]["served"])

    def test_marginal_returns_and_flattening(self):
        f = front()
        c = B.curve(f, steps=6)
        m = c["marginal"]["U"]
        self.assertEqual(m["gains"], [20.0, 10.0, 5.0, 1.0, 0.5])
        self.assertEqual(m["rates"], [2.0, 1.0, 0.5, 0.1, 0.05])
        self.assertEqual(m["window_segments"], 1)
        self.assertEqual(m["initial_rate"], 2.0)
        self.assertAlmostEqual(m["threshold_rate"], 0.2)
        self.assertEqual(m["flat"], [False, False, False, True, True])
        self.assertEqual(m["onset_budget"], 30.0)
        self.assertEqual(len(m["zones"]), 1)
        self.assertAlmostEqual(m["share_of_gain_at_onset"], 35.0 / 36.5)
        # maximised series: gain positive when the value grows
        mr = c["marginal"]["R"]
        self.assertEqual(mr["gains"][0], 1.0)
        self.assertEqual(mr["gains"][2], 0.0)

    def test_marginal_window_and_no_flattening(self):
        levels = [float(i) for i in range(21)]
        values = [100.0 - 2.0 * i for i in range(21)]  # linear: never flat
        m = B.marginal(levels, values, 1.0)
        self.assertEqual(m["window_segments"], 2)
        self.assertEqual(m["zones"], [])
        self.assertIsNone(m["onset_budget"])
        flat_initial = B.marginal([0.0, 1.0, 2.0], [5.0, 5.0, 4.0], 1.0)
        self.assertEqual(flat_initial["initial_rate"], 0.0)
        self.assertIsNone(flat_initial["threshold_rate"])
        with_gap = B.marginal([0.0, 1.0, 2.0], [5.0, None, 4.0], 1.0)
        self.assertEqual(with_gap["rates"], [None, None])

    def test_query_budget_share_and_plus(self):
        f = front()
        q = B.query(f, share=0.5)
        self.assertEqual(q["budget"], 25.0)
        self.assertEqual(q["n_within"], 3)
        self.assertEqual(q["within_ids"], ["S0", "S1", "S2"])
        self.assertEqual(q["attainable"]["U"], {"value": 70.0, "solution_id": "S2"})
        self.assertEqual(q["attainable"]["C"]["solution_id"], "S2")
        self.assertAlmostEqual(q["plus"]["budget"], 27.5)
        self.assertEqual(q["plus"]["n_new"], 0)
        self.assertEqual(q["plus"]["attainable"]["U"]["improvement"], 0.0)
        q2 = B.query(f, budget=28.0)
        self.assertEqual(q2["plus"]["n_new"], 1)
        self.assertEqual(q2["plus"]["new_ids"], ["S3"])
        self.assertAlmostEqual(q2["plus"]["attainable"]["U"]["improvement"], 5.0)
        self.assertTrue(q2["plus"]["attainable"]["U"]["changed"])
        full = B.query(f, share=1.0)
        self.assertTrue(full["covers_front"])
        self.assertEqual(full["attainable"]["U"]["solution_id"], "S5")
        zero = B.query(f, budget=0.0)
        self.assertAlmostEqual(zero["plus"]["budget"], 5.0)  # +10 % of max Q when the budget is zero

    def test_query_validation(self):
        f = front()
        for kw in ({}, {"budget": 1.0, "share": 0.5}, {"budget": -1.0}, {"share": 1.5}, {"share": -0.1},
                   {"budget": float("nan")}, {"budget": float("inf")}, {"budget": "x"}):
            with self.assertRaises(B.BudgetError, msg=str(kw)):
                B.query(f, **kw)
        with self.assertRaises(B.BudgetError):
            B.curve(f, steps=1)
        with self.assertRaises(B.BudgetError):
            B.curve(f, steps=B.MAX_STEPS + 1)

    def test_cost_sense_from_contract(self):
        with self.assertRaises(B.BudgetError):
            front(q_sense="max")

    def test_missing_served_and_csv(self):
        c, _ = contract()
        f = B.budget_front(c, None, "noserved")
        self.assertNotIn("served", f.series)
        self.assertFalse(f.meta()["served"]["available"])
        text = B.curve_csv(B.curve(front(), steps=3))
        self.assertTrue(text.startswith("﻿budget_relative,share_of_max_q"))
        self.assertEqual(len(text.strip().splitlines()), 4)
        self.assertNotIn("nan", text.lower())

    def test_overlay_common_grid(self):
        small = {k: v for k, v in PTS.items() if v[3] <= 20.0}
        c1, r1 = contract(pts=small)
        f1 = B.budget_front(c1, r1, "small")
        res = B.overlay([{"key": "budget_05", "front": f1}, {"key": "base", "front": front()}, {"key": "x", "front": None}], steps=6)
        self.assertEqual(res["levels"], [0.0, 10.0, 20.0, 30.0, 40.0, 50.0])
        sc = {s["key"]: s for s in res["scenarios"]}
        self.assertEqual(sc["budget_05"]["series"]["U"][-1], 70.0)  # flat beyond its own max Q
        self.assertEqual(sc["base"]["series"]["U"][-1], 63.5)
        self.assertFalse(sc["x"]["available"])


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        status = client.get("/api/v1/ext/budget/status")
        cls.status = status.json() if status.status_code == 200 else {}
        cls.runs = {r["run_id"] for r in cls.status.get("runs", [])}

    def need(self, rid):
        if rid not in self.runs:
            self.skipTest(f"yayımlanmış koşu yok: {rid}")

    def test_status(self):
        self.assertEqual(self.status.get("tool"), "budget")
        self.assertIn("provenance", self.status)

    def test_curve_monotone_for_minimised_u(self):
        for rid in (GUNDELIK, AFET):
            with self.subTest(rid=rid):
                self.need(rid)
                r = client.get("/api/v1/ext/budget/curve", params={"run_id": rid, "steps": 40})
                self.assertEqual(r.status_code, 200, r.text[:300])
                d = r.json()
                u = d["series"]["U"]["values"]
                self.assertEqual(len(u), 40)
                self.assertTrue(all(v is not None for v in u))
                self.assertTrue(all(b <= a + 1e-9 for a, b in zip(u, u[1:])))
                self.assertEqual(d["front"]["series_sense"]["U"], "min")
                n = d["n_within"]
                self.assertTrue(all(b >= a for a, b in zip(n, n[1:])))
                self.assertEqual(n[-1], d["front"]["n_solutions"])
                self.assertEqual(d["provenance"]["status"], "final_run")
                self.assertTrue(d["provenance"]["selection_only"])

    def test_query_at_max_q_is_global_min_u(self):
        for rid in (GUNDELIK, AFET):
            with self.subTest(rid=rid):
                self.need(rid)
                d = client.get("/api/v1/ext/budget/curve", params={"run_id": rid, "steps": 10}).json()
                u_min = next(o["min"] for o in d["front"]["objectives"] if o["id"] == "U")
                q = client.get("/api/v1/ext/budget/query", params={"run_id": rid, "budget": d["front"]["q_max"]}).json()
                self.assertAlmostEqual(q["attainable"]["U"]["value"], u_min)
                self.assertTrue(q["covers_front"])
                qs = client.get("/api/v1/ext/budget/query", params={"run_id": rid, "share": 1.0}).json()
                self.assertEqual(qs["attainable"]["U"]["solution_id"], q["attainable"]["U"]["solution_id"])

    def test_overlay_and_csv(self):
        self.need(GUNDELIK)
        d = client.get("/api/v1/ext/budget/curve", params={"run_id": GUNDELIK, "steps": 20, "overlay_sensitivity": True}).json()
        keys = [s["key"] for s in d["overlay"]["scenarios"]]
        self.assertIn("base", keys)
        r = client.get("/api/v1/ext/budget/curve.csv", params={"run_id": GUNDELIK, "steps": 5})
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/csv", r.headers["content-type"])
        self.assertEqual(len(r.text.strip().splitlines()), 6)

    def test_overlay_cache_key_includes_sensitivity_digests(self):
        """Regression: the overlay cache key lacked the sensitivity runs' digests (stale overlay after republish)."""
        self.need(GUNDELIK)
        d = client.get("/api/v1/ext/budget/curve", params={"run_id": GUNDELIK, "steps": 21, "overlay_sensitivity": True}).json()
        app = client.app
        keys = [k for k in app.state.ext_budget_curves.keys() if k[0] == GUNDELIK and k[2] == "overlay" and k[3] == 21]
        self.assertEqual(len(keys), 1)
        sens = keys[0][4]
        self.assertEqual({s[0] for s in sens}, {s["key"] for s in d["sensitivity_available"]})
        store = app.state.ext_front3d.final_runs if hasattr(app.state, "ext_front3d") else None
        for scenario, rid, digest in sens:
            if rid and store is not None:
                self.assertEqual(digest, store.get(rid).entry.get("contract_sha256"))

    def test_errors(self):
        self.assertEqual(client.get("/api/v1/ext/budget/curve", params={"run_id": "yok_boyle_kosu"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/budget/query", params={"run_id": "yok_boyle_kosu", "share": 0.5}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/budget/curve").status_code, 422)
        if GUNDELIK in self.runs:
            for params in ({"steps": 1}, {"steps": 100000}):
                self.assertEqual(client.get("/api/v1/ext/budget/curve", params={"run_id": GUNDELIK, **params}).status_code, 422)
            for params in ({}, {"share": 1.5}, {"budget": -5}, {"budget": "nan"}, {"budget": 1, "share": 0.5}, {"budget": "abc"}):
                self.assertEqual(client.get("/api/v1/ext/budget/query", params={"run_id": GUNDELIK, **params}).status_code, 422, params)


if __name__ == "__main__":
    unittest.main()
