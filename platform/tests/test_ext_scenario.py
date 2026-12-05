"""Composite scenario (/api/v1/ext/scenario/*): synthetic maths, 422 validation and real-network HTTP contracts."""

from __future__ import annotations

import math
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

import numpy as np  # noqa: E402

from engine.ext_whatif import WhatIfInvalid  # noqa: E402

from engine.ext_scenario import (  # noqa: E402
    BLOCK_ORDER, MAX_CLOSED_PARKS, MAX_NEW_PARKS, decompose, parse_network, parse_new_park, summarize,
)

try:
    from fastapi.testclient import TestClient

    from api.main import create_app

    APP = create_app()
    client = TestClient(APP)
except (ImportError, RuntimeError):  # pragma: no cover
    APP = client = None

JS = PLATFORM / "static" / "ext" / "scenario.js"
CSS = PLATFORM / "static" / "ext" / "scenario.css"
INDEX = PLATFORM / "static" / "index.html"
RUN_G = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"
RUN_A = "20261118T185400Z_full_fur_assembled_afet_4d6135eb"
INF = math.inf


def _square(lon, lat, d):
    return {"type": "Polygon", "coordinates": [[[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]]}


class SyntheticTests(unittest.TestCase):
    D = np.array([10.0, 20.0, 30.0, 40.0])
    W = np.array([1.0, 0.5, 1.0, 2.0])

    def test_summarize_counts_new_lost_unreachable_and_mean_dt(self):
        before = np.array([100.0, 400.0, INF, 200.0])
        after = np.array([100.0, 250.0, 500.0, INF])
        s = summarize(before, after, self.D, self.W, [300, 600])
        t300, t600 = s["totals"]
        self.assertEqual(t300["pop_before"], 50.0)        # nodes 0, 3
        self.assertEqual(t300["pop_after"], 30.0)         # nodes 0, 1
        self.assertEqual(t300["pop_new"], 20.0)
        self.assertEqual(t300["pop_lost"], 40.0)
        self.assertEqual(t600["pop_new"], 30.0)           # node 2 reached at 500 s
        self.assertEqual(s["unreachable_before"], 30.0)
        self.assertEqual(s["unreachable_after"], 40.0)
        self.assertEqual(s["newly_unreachable"], 40.0)
        self.assertEqual(s["newly_reachable"], 30.0)
        # mean Δt only over nodes with both times known (0 and 1): (0·10 − 150·20) / 30
        self.assertAlmostEqual(s["mean_dt_all_s"], -100.0)
        self.assertAlmostEqual(s["mean_dt_changed_s"], -150.0)

    def test_unknown_mean_is_null_not_zero(self):
        s = summarize(np.array([INF]), np.array([INF]), np.array([5.0]), np.array([1.0]), [300])
        self.assertIsNone(s["mean_dt_all_s"])
        self.assertIsNone(s["mean_dt_changed_s"])

    def test_decomposition_sums_to_total_and_is_order_dependent(self):
        before = np.array([400.0, 700.0, INF, 200.0])
        s1 = np.array([250.0, 700.0, INF, 200.0])
        s2 = np.array([250.0, 500.0, 800.0, 200.0])
        s3 = np.array([250.0, 500.0, 800.0, INF])
        dec = decompose(before, [("portfolio", s1), ("new_parks", s2), ("network", s3)], self.D, [300, 600, 900])
        self.assertEqual(dec["order"], ["portfolio", "new_parks", "network"])
        self.assertTrue(dec["order_dependent"])
        for t in ("300", "600", "900"):
            self.assertAlmostEqual(sum(r["within_delta"][t] for r in dec["steps"]), dec["total"]["within_delta"][t])
        self.assertAlmostEqual(sum(r["unreachable_delta"] for r in dec["steps"]), dec["total"]["unreachable_delta"])
        total = summarize(before, s3, self.D, self.W, [300, 600, 900])
        for row in total["totals"]:
            self.assertAlmostEqual(dec["total"]["within_delta"][str(row["threshold_s"])], row["pop_delta"])
        self.assertAlmostEqual(dec["total"]["unreachable_delta"], total["unreachable_delta"])

    def test_no_steps_total_zero(self):
        before = np.array([100.0, INF])
        dec = decompose(before, [], np.array([1.0, 2.0]), [300])
        self.assertEqual(dec["steps"], [])
        self.assertEqual(dec["total"]["within_delta"]["300"], 0.0)

    def test_block_order_fixed(self):
        self.assertEqual(BLOCK_ORDER, ("portfolio", "new_parks", "closed_parks", "network"))

    def test_parse_network_validation(self):
        self.assertIsNone(parse_network(None))
        self.assertIsNone(parse_network({"closures": [], "presets": []}))
        for bad in ({"effect": "explode"}, {"effect": "slow", "factor": 99}, {"buffer_m": 500}, {"presets": ["nope"]}, {"presets": "a06_n2"},
                    {"closures": [{"type": "Point", "coordinates": [27.1, 38.4]}]}, "x"):
            with self.assertRaises(WhatIfInvalid, msg=str(bad)):
                parse_network(bad)
        ok = parse_network({"presets": ["a06_n2"], "effect": "slow", "factor": 2})
        self.assertEqual(ok["factor"], 2.0)

    def test_parse_new_park_validation(self):
        for bad in (None, {}, {"point": [27.1]}, {"point": [27.1, 38.4]}, {"point": [27.1, 38.4], "area_m2": 5},
                    {"point": [27.1, 38.4], "area_m2": 1e9}, {"geometry": {"type": "Point", "coordinates": [27.1, 38.4]}},
                    {"point": [200, 38.4], "area_m2": 1000}):
            with self.assertRaises(WhatIfInvalid, msg=str(bad)):
                parse_new_park(bad, None)
        g, src, _ = parse_new_park({"point": [27.14, 38.42], "area_m2": 10000}, None)
        self.assertEqual(src, "point_area")
        self.assertAlmostEqual(g.area, 10000, delta=50)


class PortfolioModeTests(unittest.TestCase):
    def test_cross_mode_rejected_unless_allowed(self):
        from engine.ext_scenario import check_portfolio_mode

        port = {"run_id": RUN_A, "solution_id": "S0001", "candidate_ids": []}
        self.assertIsNone(check_portfolio_mode(port, "emergency", False))       # same mode
        self.assertIsNone(check_portfolio_mode(None, "daily", False))
        self.assertIsNone(check_portfolio_mode({"run_id": None, "candidate_ids": []}, "daily", False))  # user list: no run mode
        with self.assertRaises(WhatIfInvalid) as cm:
            check_portfolio_mode(port, "daily", False)
        msg = str(cm.exception)
        self.assertIn("allow_cross_mode", msg)
        self.assertIn("afet", msg)
        self.assertIn("emergency run", msg)
        w = check_portfolio_mode(port, "daily", True)
        self.assertEqual((w["code"], w["run_mode"], w["mode"]), ("cross_mode", "emergency", "daily"))
        self.assertTrue(w["tr"] and w["en"])

    def test_connector_rule_stated_in_assumptions(self):
        from engine.ext_scenario import CONNECTOR_RULE, PDF

        self.assertIn("4,5 km/sa", CONNECTOR_RULE["tr"])
        self.assertIn("N1", CONNECTOR_RULE["en"])
        self.assertEqual(PDF["tr"]["a6"], CONNECTOR_RULE["tr"])
        self.assertEqual(PDF["en"]["a6"], CONNECTOR_RULE["en"])
        from api.extensions.scenario import ASSUMPTIONS_TR

        self.assertIn(CONNECTOR_RULE["tr"], ASSUMPTIONS_TR)


class StaticTests(unittest.TestCase):
    def test_files_and_index_lines(self):
        self.assertTrue(JS.is_file() and CSS.is_file())
        html = INDEX.read_text(encoding="utf-8")
        self.assertEqual(html.count('href="ext/scenario.css?v=20261205c"'), 1)
        self.assertEqual(html.count('src="ext/scenario.js?v=20261205c"'), 1)
        self.assertGreater(html.index('src="ext/scenario.js'), html.index('src="ext/ext-core.js'))

    def test_node_check(self):
        try:
            res = subprocess.run(["node", "--check", str(JS)], capture_output=True, text=True, timeout=60)
        except FileNotFoundError:  # pragma: no cover
            self.skipTest("node unavailable")
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_strings_parity_and_wording(self):
        src = JS.read_text(encoding="utf-8")
        tr = src[src.index("tr: {"):src.index("en: {")]
        en = src[src.index("en: {"):src.index("const S = {")]
        keys = lambda block: set(re.findall(r'"(scenario\.[\w.]+)"\s*:', block))  # noqa: E731
        self.assertTrue(keys(tr))
        self.assertEqual(keys(tr), keys(en))
        self.assertIn("sıraya bağlıdır", tr)
        self.assertIn("Bileşik Senaryo", tr)
        self.assertIn("Composite Scenario", en)
        self.assertNotRegex(tr.lower(), r"en iyi|optimal|önerilen|tavsiye")
        self.assertNotRegex(en.lower(), r"\bbest\b|\boptimal\b|recommended")
        for path in (JS, CSS):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"https?://", path.name)
        for needle in ('ext.on("portfolio"', 'ext.on("panel-close"', "/api/v1/ext/scenario", "/api/v1/ext/whatif/park-at", "MAX_SCEN = 5"):
            self.assertIn(needle, src)


@unittest.skipIf(client is None, "FastAPI TestClient unavailable")
class ValidationTests(unittest.TestCase):
    def post(self, body):
        return client.post("/api/v1/ext/scenario/evaluate", json=body)

    def test_422(self):
        sq = _square(27.14, 38.42, 0.001)
        bad = [
            {"mode": "night"},
            {"thresholds": [5]},
            {"thresholds": "x"},
            {"new_parks": "x"},
            {"new_parks": [{"geometry": sq}] * (MAX_NEW_PARKS + 1)},
            {"closed_parks": ["A"] * 1 + [f"P{i}" for i in range(MAX_CLOSED_PARKS)]},
            {"closed_parks": [5]},
            {"portfolio": "x"},
            {"portfolio": {"run_id": RUN_G}},
            {"portfolio": {"candidate_ids": [1, 2]}},
            {"portfolio": {"run_id": RUN_G, "solution_id": "S0007", "candidate_ids": ["NOT_IN_THIS_SOLUTION"]}},
            {"portfolio": {"run_id": RUN_G, "candidate_ids": ["X"]}},
            {"portfolio": {"run_id": RUN_A, "solution_id": "S0001"}, "mode": "daily"},
            {"portfolio": {"run_id": RUN_A, "solution_id": "S0001"}, "mode": "daily", "allow_cross_mode": "yes"},
            {"network": {"effect": "x", "presets": ["a06_n2"]}},
            {"network": {"presets": ["nope"]}},
            {"new_parks": [{"point": [27.14, 38.42], "area_m2": 5}]},
        ]
        for body in bad:
            r = self.post(body)
            self.assertEqual(r.status_code, 422, f"{body}: {r.text[:200]}")
        self.assertEqual(client.post("/api/v1/ext/scenario/evaluate", json=[1]).status_code, 422)


@unittest.skipIf(client is None, "FastAPI TestClient unavailable")
class RealDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = client.post("/api/v1/ext/scenario/evaluate", json={"mode": "daily"})
        if r.status_code == 503:
            raise unittest.SkipTest(f"veri yok: {r.json().get('detail')}")
        cls.empty = r.json()

    def test_no_blocks_equals_published_baseline(self):
        e = self.empty
        self.assertEqual(e["blocks_active"], [])
        self.assertTrue(e["baseline_identical"])
        self.assertEqual(e["changed_nodes"], 0)
        self.assertEqual(e["decomposition"]["steps"], [])
        for t in e["totals"]:
            self.assertEqual(t["pop_before"], t["pop_after"])
            self.assertEqual(t["pop_new"], 0.0)
            self.assertEqual(t["pop_lost"], 0.0)
        chk = e["intact_check"]
        self.assertEqual(chk["reach_mismatch_nodes"], 0)
        self.assertLess(chk["max_abs_diff_s"], 0.01)
        # within-threshold counts equal those of the published baseline (tf_od_node_facility minimum)
        net = APP.state.ext_whatif.base()
        pub = net["baseline"]["daily"].astype(np.float64)
        for t in e["totals"]:
            self.assertAlmostEqual(t["pop_before"], float(net["d"][pub <= t["threshold_s"]].sum()), delta=1.0)
        self.assertEqual(e["provenance"]["status"], "exploratory")

    def _closable(self, mode="daily"):
        wi = APP.state.ext_whatif
        frame = wi.context()["parks"][mode]["frame"]
        ap = APP.state.ext_disrupt.access_points()["index"]
        hit = frame[frame["routed_id"].notna() & frame["routed_id"].astype(str).isin(ap.keys())]
        hit = hit.assign(a=hit.geometry.area).sort_values("a", ascending=False)
        return str(hit.iloc[0]["facility_id"])

    def test_all_blocks_decomposition_sums_and_speed(self):
        body = {"mode": "daily", "portfolio": {"run_id": RUN_G, "solution_id": "S0007"},
                "new_parks": [{"point": [27.215, 38.475], "area_m2": 20000}],
                "closed_parks": [self._closable()],
                "network": {"presets": ["debris_rockfall"],
                            "closures": [{"type": "LineString", "coordinates": [[27.135, 38.418], [27.145, 38.42]]}]}}
        r = client.post("/api/v1/ext/scenario/evaluate", json=body)
        self.assertEqual(r.status_code, 200, r.text[:300])
        t0 = time.perf_counter()
        r = client.post("/api/v1/ext/scenario/evaluate", json=body)
        self.assertLess(time.perf_counter() - t0, 3.0)          # warm
        res = r.json()
        self.assertEqual(res["blocks_active"], list(BLOCK_ORDER))
        dec = res["decomposition"]
        self.assertEqual(dec["order"], list(BLOCK_ORDER))
        for t in res["totals"]:
            k = str(t["threshold_s"])
            self.assertAlmostEqual(sum(s["within_delta"][k] for s in dec["steps"]), t["pop_delta"], delta=1e-3)
            self.assertAlmostEqual(dec["total"]["within_delta"][k], t["pop_delta"], delta=1e-3)
        self.assertAlmostEqual(sum(s["unreachable_delta"] for s in dec["steps"]), res["unreachable_delta"], delta=1e-3)
        steps = {s["block"]: s for s in dec["steps"]}
        self.assertGreaterEqual(steps["portfolio"]["within_delta"]["600"], 0)   # adding sources never loses reach
        self.assertLessEqual(steps["closed_parks"]["within_delta"]["600"], 0)  # removing sources never gains reach
        self.assertGreater(res["portfolio"]["create_routed"], 0)
        self.assertEqual(len(res["new_parks_fc"]["features"]), 1)
        self.assertEqual(len(res["closed_parks_fc"]["features"]), 1)
        self.assertTrue(res["portfolio_fc"]["features"])
        self.assertTrue(res["edges_fc"]["features"])
        self.assertTrue(res["nodes"]["features"])
        self.assertTrue(res["mahalle_top"])
        top = res["mahalle_top"][0]
        self.assertTrue(top["ilce"] and top["mahalle"])
        self.assertEqual(res["provenance"]["run_id"], RUN_G)
        for f in res["nodes"]["features"][:50]:
            p = f["properties"]
            if p["state"] != "changed":
                self.assertIsNone(p["dt_s"])                      # Veri yok, never 0

    def test_closed_park_alone_worsens_and_pdf(self):
        body = {"mode": "daily", "closed_parks": [self._closable()]}
        res = client.post("/api/v1/ext/scenario/evaluate", json=body).json()
        self.assertEqual(res["blocks_active"], ["closed_parks"])
        self.assertGreater(res["worsened_pop"], 0)
        self.assertEqual(res["improved_pop"], 0)
        pdf = client.post("/api/v1/ext/scenario/report.pdf?lang=en", json=body)
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(pdf.headers.get("x-paretiz-status"), "exploratory")
        self.assertEqual(client.post("/api/v1/ext/scenario/evaluate", json={"closed_parks": ["NO_SUCH_PARK"]}).status_code, 422)

    def test_runs_and_status(self):
        runs = client.get("/api/v1/ext/scenario/runs").json()
        self.assertIn(RUN_G, [r["run_id"] for r in runs["runs"]])
        r0 = next(r for r in runs["runs"] if r["run_id"] == RUN_G)
        self.assertTrue(r0["preferred"])
        self.assertIn("S0007", [s[0] for s in r0["solutions"]])
        st = client.get("/api/v1/ext/scenario/status").json()
        self.assertEqual(st["block_order"], list(BLOCK_ORDER))
        self.assertIn("provenance", st)

    def _ids(self, run_id, sol):
        contract = APP.state.ext_districts.final_runs.get(run_id).contract
        sol_ = next(s for s in contract["pareto_front"]["solutions"] if s["solution_id"] == sol)
        return [str(i["candidate_id"]) for i in sol_["selected_interventions"]]

    def test_cross_mode_422_and_allowed_warning(self):
        body = {"mode": "daily", "portfolio": {"run_id": RUN_A, "solution_id": "S0001"}}
        r = client.post("/api/v1/ext/scenario/evaluate", json=body)
        self.assertEqual(r.status_code, 422)
        self.assertIn("allow_cross_mode", r.json()["detail"])
        res = client.post("/api/v1/ext/scenario/evaluate", json={**body, "allow_cross_mode": True})
        self.assertEqual(res.status_code, 200, res.text[:300])
        res = res.json()
        self.assertEqual(res["portfolio"]["run_mode"], "emergency")
        self.assertTrue(res["portfolio"]["cross_mode"])
        self.assertEqual([w["code"] for w in res["warnings"]], ["cross_mode"])
        self.assertTrue(any("allow_cross_mode" in a for a in res["provenance"]["assumptions"]))
        self.assertTrue(res["provenance"].get("notes"))
        same = client.post("/api/v1/ext/scenario/evaluate", json={"mode": "emergency", "portfolio": {"run_id": RUN_A, "solution_id": "S0001"}}).json()
        self.assertEqual(same["warnings"], [])
        self.assertEqual(same["portfolio"]["run_mode"], "emergency")
        self.assertIn("N1", same["connector_rule"]["en"])

    def test_candidate_ids_must_belong_to_the_solution(self):
        ids = self._ids(RUN_G, "S0007")
        self.assertTrue(ids)
        ok = client.post("/api/v1/ext/scenario/evaluate", json={"mode": "daily", "portfolio": {"run_id": RUN_G, "solution_id": "S0007", "candidate_ids": ids[:3]}})
        self.assertEqual(ok.status_code, 200, ok.text[:300])
        self.assertEqual(ok.json()["portfolio"]["source"], "published")
        self.assertEqual(ok.json()["provenance"]["run_id"], RUN_G)
        bad = client.post("/api/v1/ext/scenario/evaluate", json={"mode": "daily", "portfolio": {"run_id": RUN_G, "solution_id": "S0007", "candidate_ids": ids[:3] + ["ZZ_FOREIGN"]}})
        self.assertEqual(bad.status_code, 422)

    def test_user_list_label_and_provenance(self):
        ids = self._ids(RUN_G, "S0007")[:3]
        body = {"mode": "daily", "portfolio": {"candidate_ids": ids}}
        res = client.post("/api/v1/ext/scenario/evaluate", json=body).json()
        p = res["portfolio"]
        self.assertEqual(p["source"], "user_list")
        self.assertEqual(p["label_tr"], "kullanıcı listesi")
        self.assertIsNone(p["run_id"])
        self.assertIsNone(p["run_mode"])
        self.assertIsNone(res["provenance"].get("run_id"))   # a user list carries no run_id in the provenance
        self.assertFalse(any(RUN_G in i for i in res["provenance"]["inputs"]))
        self.assertTrue(any("kullanıcı listesi" in i for i in res["provenance"]["inputs"]))
        pdf = client.post("/api/v1/ext/scenario/report.pdf?lang=tr", json=body)
        self.assertEqual(pdf.status_code, 200)
        try:
            from pypdf import PdfReader
        except ImportError:
            return
        import io as _io
        text = "".join(pg.extract_text() or "" for pg in PdfReader(_io.BytesIO(pdf.content)).pages)
        self.assertIn("kullanıcı listesi", text)
        self.assertNotIn(RUN_G[:16], text)

    def test_error_details_have_no_local_paths(self):
        r = client.post("/api/v1/ext/scenario/evaluate", json={"portfolio": {"run_id": "C:/Users/x/secret_run", "solution_id": "S1"}})
        self.assertEqual(r.status_code, 422)
        self.assertNotRegex(r.json()["detail"], r"[A-Za-z]:[\/]")

    def test_emergency_mode_runs(self):
        res = client.post("/api/v1/ext/scenario/evaluate", json={"mode": "emergency", "network": {"presets": ["a06_n2"]}}).json()
        self.assertEqual(res["network"], "N1")
        self.assertEqual(res["blocks_active"], ["network"])
        self.assertLess(res["intact_check"]["max_abs_diff_s"], 0.01)


if __name__ == "__main__":
    unittest.main()
