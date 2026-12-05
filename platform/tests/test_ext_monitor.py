"""Uygulama İzleme (monitor) — engine + HTTP contract tests.

Every store lives in a temporary directory (PARETIZ_MONITOR_PATH / app.state
override); the real platform/.local/monitor.json must never be created.
"""

from __future__ import annotations

import csv
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import date
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine import ext_monitor as M  # noqa: E402

REAL_STORE = PLATFORM / ".local" / "monitor.json"
_REAL_EXISTED_BEFORE = REAL_STORE.exists()
_TMP = tempfile.TemporaryDirectory(prefix="paretiz_monitor_test_")
_OLD_ENV = os.environ.get(M.MONITOR_ENV)
_HTTP_STORE = Path(_TMP.name) / "monitor_http.json"
os.environ[M.MONITOR_ENV] = str(_HTTP_STORE)

RUN_ID = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"
SOLUTION_ID = "S0007"

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    _app = create_app()
    client = TestClient(_app)
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    _app = client = None
    TEST_CLIENT_AVAILABLE = False


def tearDownModule() -> None:
    if _OLD_ENV is None:
        os.environ.pop(M.MONITOR_ENV, None)
    else:
        os.environ[M.MONITOR_ENV] = _OLD_ENV
    _TMP.cleanup()


def _records(n: int = 4, *, phases: bool = True) -> list[dict]:
    return [{"candidate_id": f"CRE{i:05d}", "kind": "create", "ilce": "BUCA", "mahalle": None, "area_m2": 1000.0 * i,
             "cost_proxy": 10.0 * i, "phase": (1 if i <= n // 2 else 2) if phases else None} for i in range(1, n + 1)]


def _meta(**kw) -> dict:
    base = {"name": "Deneme", "run_id": "RUN_X", "solution_id": "S0001", "mode": "daily", "access_threshold_s": 600,
            "phasing": None, "start_date": None, "phase_months": None}
    base.update(kw)
    return base


def _fresh_store() -> tuple[M.MonitorStore, tempfile.TemporaryDirectory]:
    td = tempfile.TemporaryDirectory(prefix="paretiz_monitor_unit_")
    return M.store_for(Path(td.name) / "sub" / "monitor.json"), td


class ValidationTests(unittest.TestCase):
    def test_safe_ids(self) -> None:
        self.assertEqual(M.safe_id("CRE00041", "cid"), "CRE00041")
        for bad in ("", "../x", "a/b", "a b", "x" * 65, None, 5, "-lead", "é"):
            with self.assertRaises(M.MonitorError, msg=repr(bad)):
                M.safe_id(bad, "cid")
        self.assertEqual(M.safe_id(RUN_ID, "run_id", run=True), RUN_ID)

    def test_status_aliases_and_dates(self) -> None:
        self.assertEqual(M.clean_status("Tamamlandı"), "tamamlandi")
        self.assertEqual(M.clean_status("askıya alındı"), "askida")
        self.assertEqual(M.clean_status("Under construction"), "yapimda")
        with self.assertRaises(M.MonitorError):
            M.clean_status("bitti")
        self.assertEqual(M.clean_date("2026-02-28", "d"), "2026-02-28")
        for bad in ("2026-02-30", "28.02.2026", "2026-2-1", 20260101, "1800-01-01"):
            with self.assertRaises(M.MonitorError):
                M.clean_date(bad, "d")
        self.assertIsNone(M.clean_date("", "d"))

    def test_cost_and_urls(self) -> None:
        self.assertEqual(M.clean_cost("1 250 000,50"), 1250000.5)
        self.assertIsNone(M.clean_cost(None))
        for bad in (-1, float("nan"), float("inf"), True, "abc", 1e14):
            with self.assertRaises(M.MonitorError):
                M.clean_cost(bad)
        ok = M.clean_attachments([{"url": "https://ibb.gov.tr/ihale/12", "label": "İhale"}, "http://x.org/a"])
        self.assertEqual([a["url"] for a in ok], ["https://ibb.gov.tr/ihale/12", "http://x.org/a"])
        for bad in ("javascript:alert(1)", "file:///etc/passwd", "https://u:p@x.org", "https://x.org/a b",
                    "ftp://x.org", "https://", 'https://x.org/"onmouseover=1', "https://x.org/" + "a" * 600):
            with self.assertRaises(M.MonitorError, msg=bad):
                M.clean_attachments([bad])
        with self.assertRaises(M.MonitorError):
            M.clean_attachments(["https://x.org/%d" % i for i in range(M.MAX_ATTACHMENTS + 1)])

    def test_phase_windows(self) -> None:
        self.assertEqual(M.phase_window(date(2026, 1, 31), 2, 1, 3), ("2026-02-28", "2026-03-30"))
        self.assertEqual(M.phase_window(date(2026, 1, 1), None, 12, 3), ("2026-01-01", "2028-12-31"))
        items = M.build_items(_records(4), start_date="2026-01-01", phase_months=6, n_phases=2)
        self.assertEqual([(i["planned_start"], i["planned_end"]) for i in items][1:3],
                         [("2026-01-01", "2026-06-30"), ("2026-07-01", "2026-12-31")])
        self.assertTrue(all(i["status"] == "planlandi" and i["realised_cost"] is None for i in items))


class StoreTests(unittest.TestCase):
    def test_chain_verify_and_tamper_detection(self) -> None:
        st, td = _fresh_store()
        with td:
            plan = st.create_plan(meta=_meta(), items=M.build_items(_records(), start_date=None, phase_months=None, n_phases=2), actor="test")
            pid = plan["plan_id"]
            st.patch_item(pid, "CRE00001", {"status": "proje", "responsible": "Park ve Bahçeler"}, actor="test")
            st.patch_item(pid, "CRE00002", {"notes": "Saha ziyareti yapıldı"}, actor="test")
            ver = st.verify()
            self.assertTrue(ver["verified"])
            self.assertEqual(ver["n_events"], 3)
            doc = json.loads(st.path.read_text(encoding="utf-8"))
            self.assertEqual(doc["schema"], M.MONITOR_SCHEMA)
            # tamper a payload value: payload hash breaks at event 2
            doc["events"][1]["payload"]["changes"]["status"] = "tamamlandi"
            st.path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            ver = st.verify()
            self.assertFalse(ver["verified"])
            self.assertEqual((ver["broken_at"], ver["reason"]), (2, "payload_hash"))
            with self.assertRaises(M.MonitorIntegrityError):
                st.patch_item(pid, "CRE00003", {"status": "ihale"}, actor="test")
            # dropping an event breaks the sequence / previous link
            doc = json.loads(st.path.read_text(encoding="utf-8"))
            doc["events"][1]["payload"]["changes"]["status"] = "proje"
            del doc["events"][1]
            st.path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(st.verify()["broken_at"], 2)

    def test_patch_semantics_history_and_conflict(self) -> None:
        st, td = _fresh_store()
        with td:
            plan = st.create_plan(meta=_meta(), items=M.build_items(_records(), start_date="2026-01-01", phase_months=6, n_phases=2), actor="a")
            pid = plan["plan_id"]
            item, changed = st.patch_item(pid, "CRE00001", {"status": "yapimda", "actual_start": "2026-02-01"}, actor="a")
            self.assertTrue(changed)
            item2, changed2 = st.patch_item(pid, "CRE00001", {"status": "yapimda"}, actor="a")
            self.assertFalse(changed2)
            self.assertEqual(st.verify()["n_events"], 2)
            with self.assertRaises(M.MonitorConflict):
                st.patch_item(pid, "CRE00001", {"status": "tamamlandi"}, actor="b", if_match="0" * 64)
            st.patch_item(pid, "CRE00001", {"status": "tamamlandi", "actual_end": "2026-05-01"}, actor="b",
                          if_match=item["last_event_sha256"])
            with self.assertRaises(M.MonitorError):
                st.patch_item(pid, "CRE00002", {"planned_start": "2026-09-01", "planned_end": "2026-08-01"}, actor="a")
            with self.assertRaises(M.MonitorError):
                st.patch_item(pid, "CRE00002", {"cost_proxy": 5}, actor="a")  # model field is read-only
            with self.assertRaises(M.PlanNotFound):
                st.patch_item(pid, "CRE09999", {"status": "proje"}, actor="a")
            hist = st.history(pid, "CRE00001")
            self.assertEqual([h["type"] for h in hist], ["plan_create", "item_update", "item_update"])
            self.assertEqual(hist[2]["changes"][0], {"field": "status", "from": "yapimda", "to": "tamamlandi"})
            self.assertEqual(hist[2]["actor"], "b")

    def test_tombstone_delete_keeps_chain(self) -> None:
        st, td = _fresh_store()
        with td:
            pid = st.create_plan(meta=_meta(), items=M.build_items(_records(), start_date=None, phase_months=None, n_phases=1), actor="a")["plan_id"]
            st.delete_plan(pid, actor="a")
            with self.assertRaises(M.PlanNotFound):
                st.plan(pid)
            with self.assertRaises(M.PlanNotFound):
                st.delete_plan(pid, actor="a")
            with self.assertRaises(M.PlanNotFound):
                st.patch_item(pid, "CRE00001", {"status": "proje"}, actor="a")
            events = st.events()
            self.assertEqual([e["type"] for e in events], ["plan_create", "plan_delete"])
            self.assertTrue(st.verify()["verified"])

    def test_caps(self) -> None:
        st, td = _fresh_store()
        with td:
            items = M.build_items(_records(2), start_date=None, phase_months=None, n_phases=1)
            ids = [st.create_plan(meta=_meta(), items=items, actor="a")["plan_id"] for _ in range(M.MAX_PLANS)]
            with self.assertRaises(M.MonitorConflict):
                st.create_plan(meta=_meta(), items=items, actor="a")
            st.delete_plan(ids[0], actor="a")  # a tombstone frees a slot
            st.create_plan(meta=_meta(), items=items, actor="a")
            big = [dict(items[0], candidate_id=f"CRE{i:05d}") for i in range(M.MAX_ITEMS + 1)]
            with self.assertRaises(M.MonitorTooLarge):
                st.create_plan(meta=_meta(), items=big, actor="a")
            with self.assertRaises(M.MonitorError):
                st.create_plan(meta=_meta(name="x" * (M.MAX_NAME + 1)), items=items, actor="a")
            with self.assertRaises(M.MonitorError):
                st.patch_item(ids[1], "CRE00001", {"notes": "x" * (M.MAX_NOTES + 1)}, actor="a")
            with self.assertRaises(M.MonitorError):
                st.patch_item(ids[1], "CRE00001", {"responsible": "y" * (M.MAX_RESPONSIBLE + 1)}, actor="a")

    def test_concurrent_patches_serialise(self) -> None:
        st, td = _fresh_store()
        with td:
            pid = st.create_plan(meta=_meta(), items=M.build_items(_records(20), start_date=None, phase_months=None, n_phases=2), actor="a")["plan_id"]
            errors: list[BaseException] = []

            def worker(i: int) -> None:
                try:
                    # a separate store_for() lookup per thread must still share one lock
                    M.store_for(st.path).patch_item(pid, f"CRE{i:05d}", {"status": "proje", "notes": f"not {i}"}, actor=f"u{i}")
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            threads = [threading.Thread(target=worker, args=(i,)) for i in range(1, 21)]
            for th in threads:
                th.start()
            for th in threads:
                th.join()
            self.assertEqual(errors, [])
            ver = st.verify()
            self.assertTrue(ver["verified"])
            self.assertEqual(ver["n_events"], 21)
            plan = st.plan(pid)
            self.assertTrue(all(it["status"] == "proje" for it in plan["items"].values()))

    def test_progress_numbers(self) -> None:
        st, td = _fresh_store()
        with td:
            pid = st.create_plan(meta=_meta(), items=M.build_items(_records(4), start_date="2026-01-01", phase_months=6, n_phases=2), actor="a")["plan_id"]
            st.patch_item(pid, "CRE00001", {"status": "tamamlandi", "actual_end": "2026-07-15", "realised_cost": 500}, actor="a")
            st.patch_item(pid, "CRE00003", {"status": "iptal"}, actor="a")
            st.patch_item(pid, "CRE00004", {"status": "yapimda"}, actor="a")
            pr = M.progress(st.plan(pid), date(2026, 8, 1))
            counts = {r["status"]: r["n"] for r in pr["by_status"]}
            self.assertEqual(counts, {"planlandi": 1, "proje": 0, "ihale": 0, "yapimda": 1, "tamamlandi": 1, "askida": 0, "iptal": 1})
            self.assertAlmostEqual(sum(r["share_n"] for r in pr["by_status"]), 1.0)
            # area shares share the count-share base: cancelled CRE3 (3000 m²) is out of the denominator
            self.assertAlmostEqual(sum(r["share_area"] for r in pr["by_status"] if r["share_area"] is not None), 1.0)
            self.assertIsNone(next(r for r in pr["by_status"] if r["status"] == "iptal")["share_area"])
            self.assertAlmostEqual(pr["area_total_m2"], 10000.0)
            self.assertAlmostEqual(pr["area_active_m2"], 7000.0)
            self.assertAlmostEqual(next(r for r in pr["by_status"] if r["status"] == "tamamlandi")["share_area"], 1000 / 7000)
            self.assertIn("iptal", pr["share_basis"]["area"])
            # phase 1 (CRE1, CRE2) ends 2026-06-30 → CRE2 overdue; phase 2 ends 2026-12-31 → none
            self.assertEqual(pr["overdue_count"], 1)
            self.assertEqual(pr["overdue"][0]["candidate_id"], "CRE00002")
            self.assertEqual(pr["overdue"][0]["days_late"], 32)
            ph1, ph2 = pr["phases"]
            self.assertEqual((ph1["n"], ph1["n_done"], ph1["share_done"]), (2, 1, 0.5))
            self.assertEqual((ph2["n_cancelled"], ph2["share_done"]), (1, 0.0))
            self.assertAlmostEqual(ph1["share_done_area"], 1000 / 3000)
            self.assertEqual(ph2["share_done_area"], 0.0)  # 0 done of CRE4 (4000 m²); cancelled CRE3 not in the base

            self.assertEqual(pr["done_finished_late"], 1)
            self.assertEqual(pr["share_done"], 1 / 3)
            # two separate cost ledgers, never mixed
            self.assertEqual(pr["realised_cost"]["sum"], 500.0)
            self.assertEqual(pr["realised_cost"]["n_missing"], 3)
            self.assertEqual(pr["model_cost_proxy"]["unit"], "relative_proxy_only")
            self.assertEqual(pr["model_cost_proxy"]["sum_plan"], 100.0)
            self.assertEqual(pr["model_cost_proxy"]["sum_completed"], 10.0)

    def test_phase_area_share_ignores_cancelled(self) -> None:
        st, td = _fresh_store()
        with td:
            pid = st.create_plan(meta=_meta(), items=M.build_items(_records(4), start_date=None, phase_months=None, n_phases=2), actor="a")["plan_id"]
            st.patch_item(pid, "CRE00001", {"status": "tamamlandi"}, actor="a")
            st.patch_item(pid, "CRE00002", {"status": "iptal"}, actor="a")
            ph1 = M.progress(st.plan(pid), date(2026, 1, 1))["phases"][0]
            # count share 1/1 done; the area share must agree (1000 / 1000), not 1000 / 3000
            self.assertEqual(ph1["share_done"], 1.0)
            self.assertEqual(ph1["share_done_area"], 1.0)

    def test_missing_values_stay_none(self) -> None:
        recs = _records(2)
        recs[1]["area_m2"] = None
        recs[1]["cost_proxy"] = None
        st, td = _fresh_store()
        with td:
            pid = st.create_plan(meta=_meta(), items=M.build_items(recs, start_date=None, phase_months=None, n_phases=1), actor="a")["plan_id"]
            pr = M.progress(st.plan(pid), date(2026, 1, 1))
            self.assertEqual(pr["area_missing"], 1)
            self.assertIsNone(pr["realised_cost"]["sum"])
            self.assertEqual(pr["model_cost_proxy"]["n_missing"], 1)
            self.assertEqual(pr["no_planned_dates"], 2)
            self.assertEqual(pr["overdue_count"], 0)
            row = next(r for r in M.export_rows(st.plan(pid)) if r["candidate_id"] == "CRE00002")
            self.assertIsNone(row["area_m2"])
            self.assertIsNone(row["model_cost_proxy_relative"])

    def test_log_byte_cap_413(self) -> None:
        st, td = _fresh_store()
        old = M.MAX_LOG_BYTES
        with td:
            try:
                pid = st.create_plan(meta=_meta(), items=M.build_items(_records(2), start_date=None, phase_months=None, n_phases=1), actor="a")["plan_id"]
                size = st.path.stat().st_size
                M.MAX_LOG_BYTES = size + 200
                with self.assertRaises(M.MonitorTooLarge):
                    st.patch_item(pid, "CRE00001", {"notes": "x" * 1500}, actor="a")
                self.assertEqual(st.path.stat().st_size, size)  # nothing was written
                self.assertEqual(st.verify()["n_events"], 1)
            finally:
                M.MAX_LOG_BYTES = old

    def test_total_plan_creations_cap_counts_deleted(self) -> None:
        st, td = _fresh_store()
        old = M.MAX_PLAN_CREATIONS
        with td:
            try:
                M.MAX_PLAN_CREATIONS = 3
                items = M.build_items(_records(2), start_date=None, phase_months=None, n_phases=1)
                for _ in range(3):
                    st.delete_plan(st.create_plan(meta=_meta(), items=items, actor="a")["plan_id"], actor="a")
                self.assertEqual(st.live_plans(), {})
                with self.assertRaises(M.MonitorConflict) as ctx:
                    st.create_plan(meta=_meta(), items=items, actor="a")
                self.assertIn("silinen planlar dahil", str(ctx.exception))
            finally:
                M.MAX_PLAN_CREATIONS = old

    def test_bidi_controls_rejected(self) -> None:
        for ch in ("\u202a", "\u202b", "\u202c", "\u202d", "\u202e", "\u2066", "\u2067", "\u2068", "\u2069"):
            with self.assertRaises(M.MonitorError, msg=repr(ch)):
                M.clean_text(f"abc{ch}def", "notes", 100)
            with self.assertRaises(M.MonitorError, msg=repr(ch)):
                M.clean_url(f"https://x.org/a{ch}b")
        self.assertEqual(M.clean_text("Park ve Bahçeler\nsatır 2", "notes", 100), "Park ve Bahçeler\nsatır 2")
        self.assertEqual(M.clean_text("א ב", "notes", 100), "א ב")  # RTL text itself is fine

    def test_csv_safe_unicode_whitespace(self) -> None:
        for lead in ("\u3000", "\u00a0", "\u2003", " \u3000 "):
            self.assertEqual(M.csv_safe(f"{lead}=1+1"), f"'{lead}=1+1")
            self.assertEqual(M.csv_safe(f"{lead}＠SUM(A1)"), f"'{lead}＠SUM(A1)")
        self.assertEqual(M.csv_safe("\u3000Park"), "\u3000Park")
        self.assertEqual(M.csv_safe(5.5), 5.5)

    def test_csv_and_xlsx_formula_guard(self) -> None:
        st, td = _fresh_store()
        with td:
            pid = st.create_plan(meta=_meta(), items=M.build_items(_records(4), start_date=None, phase_months=None, n_phases=1), actor="a")["plan_id"]
            st.patch_item(pid, "CRE00001", {"notes": "=HYPERLINK(\"http://evil\")", "responsible": "+1-2"}, actor="a")
            st.patch_item(pid, "CRE00002", {"notes": "  @SUM(A1)", "responsible": "＝cmd"}, actor="a")
            text = M.plan_csv(st.plan(pid))
            self.assertTrue(text.startswith("﻿"))
            rows = {r["candidate_id"]: r for r in csv.DictReader(io.StringIO(text.lstrip("﻿")))}
            self.assertEqual(rows["CRE00001"]["notes"], "'=HYPERLINK(\"http://evil\")")
            self.assertEqual(rows["CRE00001"]["responsible"], "'+1-2")
            self.assertEqual(rows["CRE00002"]["notes"], "'@SUM(A1)")
            self.assertEqual(rows["CRE00002"]["responsible"], "'＝cmd")
            self.assertEqual(rows["CRE00003"]["realised_cost_entered"], "")
            from openpyxl import load_workbook

            raw = M.plan_xlsx(st.plan(pid), [("=bad", "-x")])
            wb = load_workbook(io.BytesIO(raw))
            cells = [c for row in wb["izleme"].iter_rows(min_row=2) for c in row if isinstance(c.value, str)]
            # strings are typed string cells (never formulas), so their text is kept verbatim without a "'" prefix
            self.assertTrue(all(c.data_type == "s" for c in cells))
            values = {c.value for c in cells}
            self.assertIn('=HYPERLINK("http://evil")', values)
            self.assertIn("＝cmd", values)
            self.assertFalse(any(v.startswith("'") for v in values))
            self.assertEqual((wb["koken"]["A1"].value, wb["koken"]["A1"].data_type), ("=bad", "s"))
            import zipfile

            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                sheets = "".join(zf.read(n).decode("utf-8") for n in zf.namelist() if n.startswith("xl/worksheets/"))
            self.assertNotIn("<f>", sheets)  # no formula element anywhere


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI TestClient not available")
class HttpTests(unittest.TestCase):
    def setUp(self) -> None:
        if _HTTP_STORE.exists():
            _HTTP_STORE.unlink()
        _app.state.ext_monitor_path = _HTTP_STORE

    def _seed(self, n: int = 4) -> str:
        st = M.store_for(_HTTP_STORE)
        return st.create_plan(meta=_meta(), items=M.build_items(_records(n), start_date="2026-01-01", phase_months=6, n_phases=2), actor="t")["plan_id"]

    def test_status_and_validation_codes(self) -> None:
        r = client.get("/api/v1/ext/monitor/status")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual([s["key"] for s in body["statuses"]], list(M.STATUSES))
        self.assertEqual(body["provenance"]["status"], "exploratory")
        self.assertEqual(body["store"]["file"], _HTTP_STORE.name)
        self.assertEqual(client.get("/api/v1/ext/monitor/plans/mp_missing").status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/monitor/plans/..%2Fetc").status_code in (404, 422), True)
        self.assertEqual(client.get("/api/v1/ext/monitor/plans/a%20b").status_code, 422)
        self.assertEqual(client.post("/api/v1/ext/monitor/plans", json=[1]).status_code, 422)
        self.assertEqual(client.post("/api/v1/ext/monitor/plans", json={"run_id": "../x", "solution_id": "S1"}).status_code, 422)
        self.assertEqual(client.post("/api/v1/ext/monitor/plans", json={"run_id": "NO_SUCH_RUN", "solution_id": "S0001"}).status_code, 404)
        big = {"run_id": "x", "solution_id": "S1", "name": "x" * (70 * 1024)}
        self.assertEqual(client.post("/api/v1/ext/monitor/plans", json=big).status_code, 413)

    def test_patch_history_export_delete(self) -> None:
        pid = self._seed()
        base = f"/api/v1/ext/monitor/plans/{pid}"
        r = client.patch(f"{base}/items/CRE00001", json={"status": "Tamamlandı", "actual_end": "2026-05-01", "realised_cost": 1200.5,
                                                         "attachments": [{"url": "https://example.org/karar.pdf", "label": "<b>Karar</b>"}]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["item"]["status"], "tamamlandi")
        self.assertEqual(r.json()["item"]["attachments"][0]["label"], "<b>Karar</b>")  # stored raw, escaped on render
        self.assertEqual(client.patch(f"{base}/items/CRE00001", json={"status": "bitti"}).status_code, 422)
        self.assertEqual(client.patch(f"{base}/items/CRE00001", json={"attachments": ["javascript:alert(1)"]}).status_code, 422)
        self.assertEqual(client.patch(f"{base}/items/CRE99999", json={"status": "proje"}).status_code, 404)
        self.assertEqual(client.patch(f"{base}/items/CRE00002", json={"status": "proje", "if_match": "f" * 64}).status_code, 409)
        h = client.get(f"{base}/history", params={"candidate_id": "CRE00001"}).json()
        self.assertEqual(h["n"], 2)
        pr = client.get(f"{base}/progress", params={"today": "2026-08-01", "expected": "false"}).json()
        self.assertEqual(pr["n_done"], 1)
        self.assertEqual(pr["overdue_count"], 1)
        self.assertEqual(client.get(f"{base}/progress", params={"today": "01.08.2026"}).status_code, 422)
        csv_r = client.get(f"{base}/export.csv")
        self.assertEqual(csv_r.status_code, 200)
        self.assertIn("attachment", csv_r.headers["content-disposition"])
        self.assertEqual(client.get(f"{base}/export.xlsx").status_code, 200)
        v = client.get("/api/v1/ext/monitor/verify").json()
        self.assertTrue(v["verified"])
        self.assertEqual(client.delete(base).status_code, 200)
        self.assertEqual(client.get(base).status_code, 404)
        self.assertEqual(client.delete(base).status_code, 404)
        self.assertEqual(client.get(f"{base}/export.csv").status_code, 404)
        self.assertTrue(client.get("/api/v1/ext/monitor/verify").json()["verified"])
        self.assertEqual(client.get("/api/v1/ext/monitor/plans").json()["plans"], [])

    def test_http_concurrency_twenty_patches(self) -> None:
        pid = self._seed(20)
        results: list[int] = []
        lock = threading.Lock()

        def worker(i: int) -> None:
            r = client.patch(f"/api/v1/ext/monitor/plans/{pid}/items/CRE{i:05d}", json={"status": "ihale", "responsible": f"Birim {i}"})
            with lock:
                results.append(r.status_code)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(1, 21)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        self.assertEqual(results, [200] * 20)
        v = client.get("/api/v1/ext/monitor/verify").json()
        self.assertTrue(v["verified"])
        self.assertEqual(v["n_events"], 21)  # 1 create + 20 patches

    def test_http_byte_cap_413_and_creation_cap_409(self) -> None:
        pid = self._seed(2)
        old_b, old_c = M.MAX_LOG_BYTES, M.MAX_PLAN_CREATIONS
        try:
            M.MAX_LOG_BYTES = _HTTP_STORE.stat().st_size + 100
            r = client.patch(f"/api/v1/ext/monitor/plans/{pid}/items/CRE00001", json={"notes": "y" * 1500})
            self.assertEqual(r.status_code, 413, r.text)
            self.assertIn("MB", r.json()["detail"])
        finally:
            M.MAX_LOG_BYTES = old_b
        try:
            M.MAX_PLAN_CREATIONS = 1
            st = M.store_for(_HTTP_STORE)
            with self.assertRaises(M.MonitorConflict):
                st.create_plan(meta=_meta(), items=M.build_items(_records(2), start_date=None, phase_months=None, n_phases=1), actor="t")
        finally:
            M.MAX_PLAN_CREATIONS = old_c
        status = client.get("/api/v1/ext/monitor/status").json()
        self.assertEqual(status["limits"]["max_log_bytes"], M.MAX_LOG_BYTES)
        self.assertEqual(status["limits"]["max_plan_creations"], M.MAX_PLAN_CREATIONS)

    def test_http_bidi_rejected(self) -> None:
        pid = self._seed(2)
        r = client.patch(f"/api/v1/ext/monitor/plans/{pid}/items/CRE00001", json={"responsible": "Birim\u202eevil"})
        self.assertEqual(r.status_code, 422, r.text)

    def test_temp_store_isolation(self) -> None:
        self._seed()
        self.assertTrue(_HTTP_STORE.is_file())
        if not _REAL_EXISTED_BEFORE:
            self.assertFalse(REAL_STORE.exists(), "tests must never create the real .local/monitor.json")


def _real_run_available() -> bool:
    if not TEST_CLIENT_AVAILABLE:
        return False
    try:
        _app.state  # noqa: B018
        r = client.get("/api/v1/ext/monitor/status")
        return any(run["run_id"] == RUN_ID for run in r.json().get("runs", []))
    except Exception:  # noqa: BLE001
        return False


@unittest.skipUnless(_real_run_available(), "published gündelik assembled run not available")
class RealDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if _HTTP_STORE.exists():
            _HTTP_STORE.unlink()
        _app.state.ext_monitor_path = _HTTP_STORE
        r = client.post("/api/v1/ext/monitor/plans", json={
            "run_id": RUN_ID, "solution_id": SOLUTION_ID, "name": "S0007 izleme",
            "phasing": {"rule": "saglamlik", "n_phases": 3}, "start_date": "2026-01-01", "phase_months": 12,
        })
        assert r.status_code == 201, r.text
        cls.plan = r.json()["plan"]
        cls.pid = cls.plan["plan_id"]
        ph = client.post("/api/v1/ext/phasing/plan", json={"run_id": RUN_ID, "solution_id": SOLUTION_ID, "rule": "saglamlik", "n_phases": 3})
        cls.phasing = ph.json() if ph.status_code == 200 else None

    def test_plan_matches_portfolio_and_phasing(self) -> None:
        from engine.final_runs import FinalRunStore  # noqa: F401  (import check only)

        port = client.get(f"/api/v1/final-runs/{RUN_ID}/portfolios/{SOLUTION_ID}").json()
        portfolio_ids = {i["candidate_id"] for i in port["interventions"]}
        items = self.plan["items"]
        self.assertEqual({i["candidate_id"] for i in items}, portfolio_ids)
        self.assertEqual(len(items), len(portfolio_ids))
        self.assertEqual(self.plan["phasing"]["rule"], "saglamlik")
        self.assertTrue(all(isinstance(i["phase"], int) for i in items))
        self.assertIsNotNone(self.phasing)
        expect = {cid: ph["phase"] for ph in self.phasing["phases"] for cid in ph["candidate_ids"]}
        self.assertEqual({i["candidate_id"]: i["phase"] for i in items}, expect)
        first = min(items, key=lambda i: (i["phase"], i["order"]))
        self.assertEqual((first["planned_start"], first["planned_end"]), ("2026-01-01", "2026-12-31"))

    def test_progress_consistent_and_expected_access(self) -> None:
        base = f"/api/v1/ext/monitor/plans/{self.pid}"
        items = sorted(self.plan["items"], key=lambda i: (i["phase"], i["order"]))
        phase1 = [i for i in items if i["phase"] == 1]
        done = [i["candidate_id"] for i in phase1[:3]]
        for cid in done:
            self.assertEqual(client.patch(f"{base}/items/{cid}", json={"status": "tamamlandi", "actual_end": "2026-10-01"}).status_code, 200)
        client.patch(f"{base}/items/{phase1[3]['candidate_id']}", json={"status": "iptal"})
        pr = client.get(f"{base}/progress", params={"today": "2027-01-15"}).json()
        n = len(items)
        self.assertEqual(sum(r["n"] for r in pr["by_status"]), n)
        self.assertEqual(sum(p["n"] for p in pr["phases"]), n)
        self.assertEqual(pr["n_done"], 3)
        area_known = [i["area_m2"] for i in items if i["area_m2"] is not None]
        self.assertAlmostEqual(pr["area_total_m2"], sum(area_known), places=3)
        shares = [r["share_area"] for r in pr["by_status"] if r["share_area"] is not None]
        self.assertAlmostEqual(sum(shares), 1.0, places=9)
        # phase 1 ends 2026-12-31: every phase-1 item not completed / cancelled is overdue on 2027-01-15
        p1 = pr["phases"][0]
        self.assertEqual(p1["overdue"], len(phase1) - 4)
        self.assertEqual(pr["overdue_count"], len(phase1) - 4)
        self.assertAlmostEqual(p1["share_done"], 3 / (len(phase1) - 1))
        pva = pr["plan_vs_actual"]
        self.assertIn("ölçülmüş kullanım değildir", pva["label_tr"])
        self.assertEqual(pva["n_completed"], 3)
        sites = _app.state.ext_sites
        direct = sites.evaluate(done, mode=self.plan["mode"], map_threshold=self.plan["access_threshold_s"], max_picks=500)
        for row, tot in zip(pva["rows"], direct["totals"]):
            self.assertEqual(row["threshold_s"], tot["threshold_s"])
            self.assertAlmostEqual(row["completed_pop_new"], tot["pop_new"], places=6)
            self.assertLessEqual(row["completed_pop_new"], row["planned_pop_new"] + 1e-6)
        self.assertEqual(pr["model_cost_proxy"]["unit"], "relative_proxy_only")
        self.assertIsNone(pr["realised_cost"]["sum"])

    def test_geojson_export_has_candidate_geometry(self) -> None:
        r = client.get(f"/api/v1/ext/monitor/plans/{self.pid}/export.geojson")
        self.assertEqual(r.status_code, 200)
        fc = r.json()
        self.assertEqual(len(fc["features"]) + len(fc["missing_geometry"]), len(self.plan["items"]))
        self.assertGreater(len(fc["features"]), 0)
        coords = fc["features"][0]["geometry"]["coordinates"]
        while isinstance(coords[0], list):
            coords = coords[0]
        lon, lat = coords[:2]
        self.assertTrue(26.0 < lon < 28.5 and 37.5 < lat < 39.5)
        self.assertEqual(fc["provenance"]["status"], "exploratory")


class FrontEndTests(unittest.TestCase):
    JS = PLATFORM / "static" / "ext" / "monitor.js"

    def setUp(self) -> None:
        self.src = self.JS.read_text(encoding="utf-8")

    def test_node_check(self) -> None:
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("node yok")
        res = subprocess.run([node, "--check", str(self.JS)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_tooltip_dates_are_local_not_utc(self) -> None:
        # toISOString() is UTC: a local midnight in Europe/Istanbul (UTC+3) prints as the previous day
        self.assertNotIn("toISOString", self.src)
        self.assertIn("localIso(new Date(v[1]))", self.src)

    def test_conflict_detected_by_status_not_message(self) -> None:
        self.assertIn("e.status === 409", self.src)
        self.assertNotIn("güncellendi|changed in the meantime", self.src)

    def test_inline_status_keeps_open_draft(self) -> None:
        # the inline status select must not wipe the open edit card: only a card save clears the draft
        self.assertIn("if (fromCard) { S.draft = null;", self.src)
        self.assertIn("patch(S.sel, ch, { fromCard: true })", self.src)
        self.assertIn("form.dataset.cid !== S.sel", self.src)
        for lang_key in ('"mon.d.draft_kept":',):
            self.assertEqual(self.src.count(lang_key), 2)  # TR + EN


if __name__ == "__main__":
    unittest.main()
