"""Unit and HTTP contract tests for the decision cockpit (/api/v1/ext/cockpit/*).

Real-data tests read published runs and skip when they are absent. No network request leaves the process.
"""

from __future__ import annotations

import io
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.ext_cockpit import SHEETS, _xlsx_minimal, build_xlsx, workbook_sheets  # noqa: E402

try:
    from fastapi.testclient import TestClient

    from api.main import create_app

    APP = create_app()
    client = TestClient(APP)
except (ImportError, RuntimeError):  # pragma: no cover
    APP = None
    client = None

JS = PLATFORM / "static" / "ext" / "cockpit.js"


def _assembled() -> str | None:
    if client is None:
        return None
    try:
        return client.get("/api/v1/ext/cockpit/status").json()["assembled_runs"].get("gundelik")
    except Exception:  # noqa: BLE001
        return None


RUN = _assembled()


def _portfolio(run_id: str) -> str | None:
    """A non-empty solution with an allocation file (equity tile can be built)."""
    try:
        sols = APP.state.ext_equity.solutions(run_id)["solutions"]
    except Exception:  # noqa: BLE001
        return None
    return next((s["solution_id"] for s in sols if s["n_selected"] > 0), None)


def _synthetic_payload() -> dict:
    return {"run_id": "R1", "run_title": "t", "mode": "gundelik", "solution_id": None, "computed_at": "2026-12-05T00:00:00+00:00",
            "tiles": {"sq_standards": {"status": "no_data", "reason": "deneme", "tool": "standards", "data": None},
                      "front": {"status": "ok", "reason": None, "tool": "decide",
                                "data": {"n_solutions": 3, "n_feasible": 3, "objectives": [
                                    {"key": "U", "symbol": "U", "label": "U · ölçü", "unit": "kişi", "min": 1.0, "max": None}]}}}}


class PureTests(unittest.TestCase):
    def test_workbook_sheets_and_missing_values(self):
        sheets = workbook_sheets(_synthetic_payload(), "tr")
        self.assertEqual([s[0] for s in sheets], list(SHEETS))
        flat = [c for _, rows in sheets for r in rows for c in r]
        self.assertIn("Veri yok", flat)
        self.assertNotIn(0, [r[3] for r in dict(sheets)["Amaçlar"][1:]])  # missing max is Veri yok, not 0

    def test_minimal_writer_is_valid_package(self):
        body = _xlsx_minimal([("Özet", [["a", "b"], [1, "ç"], [None, True]]), ("İki", [["x"]])])
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            names = z.namelist()
            self.assertIn("xl/workbook.xml", names)
            self.assertIn("xl/worksheets/sheet2.xml", names)
            self.assertIn("Özet", z.read("xl/workbook.xml").decode("utf-8"))
        try:
            import openpyxl
        except ImportError:  # pragma: no cover
            return
        wb = openpyxl.load_workbook(io.BytesIO(body))
        self.assertEqual(wb.sheetnames, ["Özet", "İki"])
        self.assertEqual(wb["Özet"]["B2"].value, "ç")

    def test_openpyxl_fallback(self):
        with mock.patch("engine.ext_cockpit._xlsx_openpyxl", side_effect=ImportError):
            body = build_xlsx(workbook_sheets(_synthetic_payload(), "en"))
        self.assertTrue(body.startswith(b"PK"))

    def test_js_syntax(self):
        try:
            res = subprocess.run(["node", "--check", str(JS)], capture_output=True, text=True, timeout=60)
        except FileNotFoundError:  # pragma: no cover
            self.skipTest("node unavailable")
        self.assertEqual(res.returncode, 0, res.stderr)
        src = JS.read_text(encoding="utf-8")
        self.assertIn('ext.on("portfolio"', src)
        self.assertNotRegex(src, r"https?://")


@unittest.skipIf(client is None, "FastAPI TestClient unavailable")
class HttpErrorTests(unittest.TestCase):
    def test_bad_mode_and_unknown_run(self):
        self.assertEqual(client.get("/api/v1/ext/cockpit/summary", params={"mode": "gece"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/cockpit/summary", params={"run_id": "no_such_run_000"}).status_code, 404)

    def test_status(self):
        res = client.get("/api/v1/ext/cockpit/status")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["sheets"], list(SHEETS))
        self.assertEqual(res.json()["provenance"]["status"], "exploratory")


@unittest.skipIf(RUN is None, "no published assembled gündelik run")
class RealDataTests(unittest.TestCase):
    def test_status_quo_summary(self):
        res = client.get("/api/v1/ext/cockpit/summary", params={"mode": "gundelik"})
        self.assertEqual(res.status_code, 200, res.text[:300])
        body = res.json()
        self.assertEqual(body["run_id"], RUN)
        self.assertEqual(body["provenance"]["status"], "exploratory")
        tiles = body["tiles"]
        for name in ("sq_standards", "sq_service", "front", "robustness", "dual_role", "districts"):
            self.assertIn(name, tiles)
            self.assertIn(tiles[name]["status"], ("ok", "no_data"))
        self.assertNotIn("p_position", tiles)
        self.assertEqual(tiles["front"]["status"], "ok")
        self.assertGreater(tiles["front"]["data"]["n_solutions"], 0)
        if tiles["robustness"]["status"] == "ok":
            self.assertLessEqual(len(tiles["robustness"]["data"]["top"]), 10)
        self.assertNotIn('"best"', res.text.lower())

    def test_portfolio_summary_and_xlsx(self):
        sid = _portfolio(RUN)
        if sid is None:
            self.skipTest("no solution with allocation file")
        res = client.get("/api/v1/ext/cockpit/summary", params={"run_id": RUN, "solution_id": sid})
        self.assertEqual(res.status_code, 200, res.text[:300])
        tiles = res.json()["tiles"]
        for name in ("p_position", "p_equity", "p_standards", "p_phasing"):
            self.assertIn(name, tiles)
        self.assertEqual(tiles["p_position"]["status"], "ok")
        pcts = [o["share_at_or_below"] for o in tiles["p_position"]["data"]["objectives"]]
        self.assertTrue(all(p is None or 0 <= p <= 1 for p in pcts))
        x = client.get("/api/v1/ext/cockpit/summary.xlsx", params={"run_id": RUN, "solution_id": sid, "lang": "tr"})
        self.assertEqual(x.status_code, 200)
        self.assertIn("spreadsheetml", x.headers["content-type"])
        try:
            import openpyxl
        except ImportError:  # pragma: no cover
            return
        wb = openpyxl.load_workbook(io.BytesIO(x.content))
        self.assertEqual(wb.sheetnames, list(SHEETS))
        self.assertGreater(wb["Adaylar"].max_row, 1)

    def test_sensitivity_payload(self):
        for mode in ("gundelik", "afet"):
            res = client.get("/api/v1/ext/cockpit/sensitivity", params={"mode": mode})
            if res.status_code == 404:
                continue  # mode without an assembled run
            self.assertEqual(res.status_code, 200, res.text[:300])
            body = res.json()
            self.assertEqual(body["provenance"]["status"], "exploratory")
            scen = body["scenarios"]
            base = [x for x in scen if x["is_base"]]
            self.assertEqual(len(base), 1)
            self.assertEqual(base[0]["base_overlap_share"], 1.0)
            self.assertGreater(len(scen), 1)
            for x in scen:
                self.assertIn(x["status"], ("ok", "no_data"))
                self.assertTrue(x["label_tr"] and x["label_en"])
                if x["status"] != "ok":
                    continue
                for k, q in x["objectives"].items():
                    if q["min"] is not None:
                        self.assertLessEqual(q["min"], q["q1"])
                        self.assertLessEqual(q["q1"], q["median"])
                        self.assertLessEqual(q["median"], q["q3"])
                        self.assertLessEqual(q["q3"], q["max"])
                self.assertLessEqual(len(x["top_changes"]), 10)
                deltas = [abs(c["delta"]) for c in x["top_changes"]]
                self.assertEqual(deltas, sorted(deltas, reverse=True))
                for c in x["top_changes"]:
                    self.assertIsNotNone(c["base_share"])
                    self.assertIsNotNone(c["scenario_share"])
                if not x["is_base"]:
                    self.assertTrue(0.0 <= (x["base_overlap_share"] or 0.0) <= 1.0)

    def test_sensitivity_bad_mode(self):
        self.assertEqual(client.get("/api/v1/ext/cockpit/sensitivity", params={"mode": "gece"}).status_code, 422)

    def test_sensitivity_scenario_isolation(self):
        from engine import ext_cockpit

        real = ext_cockpit.front_digest
        calls = {"n": 0}

        def flaky(path):
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("deneme okuma hatası")
            return real(path)
        with mock.patch.object(ext_cockpit, "front_digest", side_effect=flaky):
            res = client.get("/api/v1/ext/cockpit/sensitivity", params={"mode": "gundelik"})
        self.assertEqual(res.status_code, 200)
        scen = res.json()["scenarios"]
        bad = [x for x in scen if x["status"] == "no_data"]
        self.assertEqual(len(bad), 1)
        self.assertIn("deneme okuma hatası", bad[0]["reason"])
        self.assertIsNone(bad[0]["base_overlap_share"])
        self.assertTrue(all(x["status"] == "ok" for x in scen if x is not bad[0]))

    def test_unknown_solution_404(self):
        self.assertEqual(client.get("/api/v1/ext/cockpit/summary", params={"run_id": RUN, "solution_id": "S9999999"}).status_code, 404)

    def test_tile_failure_is_isolated(self):
        engine = APP.state.ext_cockpit
        engine.clear_cache()
        try:
            with mock.patch.object(engine, "_dual_role", side_effect=RuntimeError("deneme arızası 7")):
                res = client.get("/api/v1/ext/cockpit/summary", params={"run_id": RUN})
            self.assertEqual(res.status_code, 200)
            tile = res.json()["tiles"]["dual_role"]
            self.assertEqual(tile["status"], "no_data")
            self.assertIn("deneme arızası 7", tile["reason"])
            self.assertIsNone(tile["data"])
            self.assertEqual(res.json()["tiles"]["front"]["status"], "ok")
        finally:
            engine.clear_cache()


if __name__ == "__main__":
    unittest.main()
