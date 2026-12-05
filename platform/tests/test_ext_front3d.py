"""3D Pareto Front extension (/api/v1/ext/front3d/*): compact front, membership, portfolio, cross overlay, static checks.

Real-data tests read the published final runs and skip when they are absent. No network request leaves the process.
"""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

try:
    from fastapi.testclient import TestClient

    from api.main import create_app

    APP = create_app()
    client = TestClient(APP)
except (ImportError, RuntimeError):  # pragma: no cover
    APP = None
    client = None

JS = PLATFORM / "static" / "ext" / "front3d.js"
CSS = PLATFORM / "static" / "ext" / "front3d.css"
INDEX = PLATFORM / "static" / "index.html"


def _runs() -> dict[str, str]:
    if client is None:
        return {}
    try:
        res = client.get("/api/v1/ext/decide/runs")
        rows = res.json().get("runs", []) if res.status_code == 200 else []
    except Exception:  # noqa: BLE001
        return {}
    return {r["mode"]: r["run_id"] for r in rows if r.get("preferred") and r.get("mode")}


RUNS = _runs()


class StaticTests(unittest.TestCase):
    def test_files_and_index_lines(self):
        self.assertTrue(JS.is_file() and CSS.is_file())
        html = INDEX.read_text(encoding="utf-8")
        self.assertEqual(html.count('href="ext/front3d.css?v=20261205c"'), 1)
        self.assertEqual(html.count('src="ext/front3d.js?v=20261205c"'), 1)
        self.assertGreater(html.index('src="ext/front3d.js'), html.index('src="ext/ext-core.js'))
        self.assertGreater(html.index('src="ext/front3d.js'), html.index('vendor/three-0.160.0/three.min.js'))

    def test_node_check(self):
        try:
            res = subprocess.run(["node", "--check", str(JS)], capture_output=True, text=True, timeout=60)
        except FileNotFoundError:  # pragma: no cover
            self.skipTest("node unavailable")
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_strings_parity_wording_and_urls(self):
        src = JS.read_text(encoding="utf-8")
        tr = src[src.index("tr: {"):src.index("en: {")]
        en = src[src.index("en: {"):src.index("const S = {")]
        keys = lambda block: set(re.findall(r'"(front3d\.[\w.]+)"\s*:', block))  # noqa: E731
        self.assertTrue(keys(tr))
        self.assertEqual(keys(tr), keys(en))
        for k in ("U", "C", "R", "Q"):
            self.assertIn(f"front3d.obj.{k}", keys(tr))
            self.assertIn(f"front3d.unit.{k}", keys(tr))
        # no solution is called best / optimal / recommended
        self.assertNotRegex(tr.lower(), r"en iyi|optimal|önerilen|tavsiye")
        self.assertNotRegex(en.lower(), r"\bbest\b|\boptimal\b|recommended")
        for path in (JS, CSS):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"https?://", path.name)

    def test_events_instancing_and_dispose(self):
        src = JS.read_text(encoding="utf-8")
        for needle in ('ext.emit("portfolio", { run_id: S.runId, solution_id: sid, candidate_ids: p.candidate_ids })', 'ext.on("portfolio"',
                       'ext.on("panel-close"', "InstancedMesh", "Raycaster", "renderer.dispose()", "forceContextLoss()",
                       "geometry.dispose()", "isTexture) val.dispose()", "renderLists.dispose()", "renderer.info.memory",
                       "/api/v1/ext/decide/baselines", "/api/v1/ext/front3d", "ro.disconnect()", "cancelAnimationFrame"):
            self.assertIn(needle, src)

    def test_panel_close_cancels_pending_load(self):
        """Regression: closing mid-load let loadFront's finally() create a WebGL renderer in the hidden panel."""
        src = JS.read_text(encoding="utf-8")
        close = src[src.index('ext.on("panel-close"'):src.index("async function open(")]
        self.assertIn("S.req++", close)
        load = src[src.index("async function loadFront()"):src.index("async function loadCross()")]
        fin = load[load.index("finally"):]
        self.assertIn("isOpen()", fin[:fin.index("ensureViewer()")])


@unittest.skipIf(client is None, "FastAPI TestClient unavailable")
class ValidationTests(unittest.TestCase):
    def test_422_and_404(self):
        self.assertEqual(client.get("/api/v1/ext/front3d/front").status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/front3d/front?run_id=no_such_run").status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/front3d/cross?run_id=no_such_run").status_code, 404)


@unittest.skipUnless(RUNS.get("gundelik") and RUNS.get("afet"), "published assembled runs unavailable")
class RealDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rid = RUNS["gundelik"]
        cls.published = APP.state.ext_front3d.final_runs.get(cls.rid)
        cls.sols = cls.published.contract["pareto_front"]["solutions"]

    def test_front_columns(self):
        res = client.get(f"/api/v1/ext/front3d/front?run_id={self.rid}")
        self.assertEqual(res.status_code, 200, res.text)
        f = res.json()
        n = len(self.sols)
        self.assertEqual(f["n"], n)
        self.assertEqual(len(f["ids"]), n)
        for k in ("U", "C", "R", "Q"):
            self.assertEqual(len(f["values"][k]), n)
        self.assertEqual([o["key"] for o in f["objectives"]], ["U", "C", "R", "Q"])
        self.assertTrue(all(o["sense"] == "min" for o in f["objectives"]))
        self.assertEqual(f["objectives"][0]["unit"], "weighted persons")
        i = f["ids"].index("S0007")
        s = self.sols[i]
        self.assertAlmostEqual(f["values"]["U"][i], s["objective_values"]["U"], places=0)
        self.assertEqual(f["n_create"][i], sum(1 for x in s["selected_interventions"] if x["kind"] == "create"))
        # served persons come from the native contract's ``served`` for every solution
        self.assertTrue(all(v is not None for v in f["served"]))
        self.assertEqual(f["served_source"], "native_contract")
        unserved = s["assignment_summary"]["unserved_demand"]
        self.assertAlmostEqual(f["served"][i] + unserved, f["total_demand"], delta=1.0)
        self.assertAlmostEqual(f["served"][i], 1213362.23, delta=1.0)  # explorer's served_demand for S0007
        self.assertEqual(f["provenance"]["status"], "exploratory")
        self.assertNotIn("_index", f)

    def test_served_from_native_contract_all_solutions(self):
        """Regression: served was None for ~93 % of solutions (total − unserved); now the native ``served`` field."""
        import json
        store = APP.state.ext_front3d.final_runs
        for mode in ("gundelik", "afet"):
            rid = RUNS[mode]
            run = store.get(rid)
            raw = json.loads((store.published_dir / run.entry["contract_path"]).read_text(encoding="utf-8"))
            native = {str(x["solution_id"]): x.get("served") for x in raw["pareto_solutions"]}
            f = client.get(f"/api/v1/ext/front3d/front?run_id={rid}").json()
            self.assertEqual(sum(v is None for v in f["served"]), 0, mode)
            if mode == "gundelik":
                for sid in ("S0351", "S0007"):
                    i = f["ids"].index(sid)
                    self.assertAlmostEqual(f["served"][i], native[sid], delta=0.06)
                    p = client.get(f"/api/v1/ext/front3d/portfolio?run_id={rid}&solution_id={sid}").json()
                    self.assertAlmostEqual(p["served"], native[sid], delta=0.06)

    def test_failed_total_demand_not_cached(self):
        """Regression: a failed fallback total-demand read must not be cached permanently."""
        from engine.ext_front3d import Front3DData

        live = APP.state.ext_front3d
        calls = {"n": 0}

        class BadExplorer:
            def portfolio(self, run, sid):
                calls["n"] += 1
                raise OSError("allocation unavailable")

        d = Front3DData(live.final_runs, lambda: BadExplorer(), live.robust)
        d._native_served = lambda run: {}  # force the fallback path
        first = d.front(self.rid)
        self.assertTrue(all(v is None for v in first["served"]))
        d.front(self.rid)
        self.assertEqual(calls["n"], 2)  # retried, not frozen

    def test_membership_and_portfolio_provenance(self):
        m = client.get(f"/api/v1/ext/front3d/membership?run_id={self.rid}&candidate_id=CRE00297").json()
        p = client.get(f"/api/v1/ext/front3d/portfolio?run_id={self.rid}&solution_id=S0007").json()
        for body in (m, p):
            self.assertIn("provenance", body)
            self.assertEqual(body["provenance"]["status"], "exploratory")
            self.assertEqual(body["provenance"].get("run_id"), self.rid)

    def test_membership_matches_contract(self):
        res = client.get(f"/api/v1/ext/front3d/membership?run_id={self.rid}&candidate_id=cre00297")
        self.assertEqual(res.status_code, 200)
        m = res.json()
        expected = [j for j, x in enumerate(self.sols) if any(c["candidate_id"] == "CRE00297" for c in x["selected_interventions"])]
        self.assertEqual(m["indices"], expected)
        self.assertEqual(m["n"], len(expected))
        self.assertEqual(client.get(f"/api/v1/ext/front3d/membership?run_id={self.rid}&candidate_id=").status_code, 422)
        self.assertEqual(client.get(f"/api/v1/ext/front3d/membership?run_id={self.rid}&candidate_id=XX1").json()["n"], 0)

    def test_portfolio(self):
        res = client.get(f"/api/v1/ext/front3d/portfolio?run_id={self.rid}&solution_id=S0007")
        self.assertEqual(res.status_code, 200)
        p = res.json()
        s = next(x for x in self.sols if x["solution_id"] == "S0007")
        self.assertEqual(p["candidate_ids"], [c["candidate_id"] for c in s["selected_interventions"]])
        self.assertEqual(client.get(f"/api/v1/ext/front3d/portfolio?run_id={self.rid}&solution_id=S99999").status_code, 404)

    def test_cross_overlay_both_modes(self):
        for mode, other in (("gundelik", "afet"), ("afet", "gundelik")):
            res = client.get(f"/api/v1/ext/front3d/cross?run_id={RUNS[mode]}")
            self.assertEqual(res.status_code, 200, res.text)
            c = res.json()
            self.assertTrue(c["available"])
            self.assertEqual(c["source_mode"], other)
            self.assertEqual(c["evaluated_in"], mode)
            self.assertEqual(len(c["values"]["U"]), c["n"])
            self.assertEqual(len(c["ids"]), c["n"])


if __name__ == "__main__":
    unittest.main()
