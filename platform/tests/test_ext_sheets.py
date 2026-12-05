"""Unit and HTTP contract tests for intervention sheets (/api/v1/ext/sheets/*).

Real-data tests read published runs and data layers and skip when they are absent. No network request leaves the process.
"""

from __future__ import annotations

import io
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.ext_sheets import MAX_TYPED, index_pages, parse_candidates, sheet_text, sheets_pdf  # noqa: E402
from engine import placenames  # noqa: E402

try:
    from fastapi.testclient import TestClient

    from api.main import create_app

    APP = create_app()
    client = TestClient(APP)
except (ImportError, RuntimeError):  # pragma: no cover
    APP = None
    client = None

try:
    import pypdf
except ImportError:  # pragma: no cover
    pypdf = None

JS = PLATFORM / "static" / "ext" / "sheets.js"
SAMPLE = ["CRE00297", "UPG00012"]


def _available() -> bool:
    if client is None:
        return False
    try:
        pool = APP.state.ext_sites.pool()
    except Exception:  # noqa: BLE001
        return False
    return all(c in pool.index for c in SAMPLE)


AVAILABLE = _available()


def _pages(body: bytes) -> int:
    if pypdf is not None:
        return len(pypdf.PdfReader(io.BytesIO(body)).pages)
    return len(re.findall(rb"/Type\s*/Page[^s]", body))


def _text(body: bytes) -> str | None:
    if pypdf is None:
        return None
    return "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(io.BytesIO(body)).pages)


class PureTests(unittest.TestCase):
    def test_parse_candidates(self):
        self.assertEqual(parse_candidates("A, B;B\nC"), ["A", "B", "C"])
        self.assertEqual(parse_candidates(["X", " X ", "Y"]), ["X", "Y"])
        self.assertEqual(parse_candidates(None), [])

    def test_text_with_missing_values(self):
        s = {"candidate_id": "CRE1", "kind": "create", "ilce": "BUCA", "mahalle": "INONU", "area_m2": 1200.0,
             "pop_400": None, "pop_800": None, "nearest_park_m": 80.0, "new_daily": {600: None}, "share_g": None, "share_a": None}
        text = sheet_text(s, "tr")
        self.assertIn("Buca ilçesi İnönü mahallesinde", text)
        self.assertIn("Veri yok", text)
        self.assertNotIn(" 0 kişi", text)
        self.assertIn("No data", sheet_text(s, "en"))

    def test_index_pages(self):
        self.assertEqual([index_pages(n) for n in (1, 60, 61, 120, 121)], [1, 1, 2, 2, 3])

    def test_placenames(self):
        info = placenames.source_info()
        if info["source"] is None:
            self.skipTest("mahalle name source unavailable")
        self.assertEqual(placenames.district_name("KARSIYAKA"), "Karşıyaka")
        self.assertEqual(placenames.mahalle_name("BUCA|INONU"), "İnönü")
        self.assertEqual(placenames.mahalle_name(mahalle_key="ASIK VEYSEL", ilce_key="KARABAGLAR"), "Aşık Veysel")
        self.assertEqual(placenames.place_name("BUCA", "BUCA|INONU"), "Buca · İnönü")
        self.assertEqual(placenames.mahalle_name("X|YENI YER"), "Yeni Yer")  # ASCII fallback keeps i dotted
        self.assertIsNone(placenames.mahalle_name(None))
        self.assertGreater(info["turkish_spelled"], 100)

    def test_js(self):
        try:
            res = subprocess.run(["node", "--check", str(JS)], capture_output=True, text=True, timeout=60)
        except FileNotFoundError:  # pragma: no cover
            self.skipTest("node unavailable")
        self.assertEqual(res.returncode, 0, res.stderr)
        src = JS.read_text(encoding="utf-8")
        self.assertIn('ext.on("portfolio"', src)
        self.assertNotRegex(src, r"https?://")


@unittest.skipIf(client is None, "FastAPI TestClient unavailable")
class ValidationTests(unittest.TestCase):
    def test_422(self):
        self.assertEqual(client.get("/api/v1/ext/sheets/resolve").status_code, 422)
        many = ",".join(f"CRE{i:05d}" for i in range(MAX_TYPED + 1))
        self.assertEqual(client.get("/api/v1/ext/sheets/resolve", params={"candidates": many}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/sheets/sheets.pdf", params={"candidates": "CRE00297", "lang": "de"}).status_code, 422)
        self.assertEqual(client.post("/api/v1/ext/sheets/jobs", json={"lang": "tr"}).status_code, 422)

    def test_404(self):
        self.assertEqual(client.get("/api/v1/ext/sheets/resolve", params={"run_id": "no_such_run_000", "solution_id": "S0001"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/sheets/jobs/doesnotexist").status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/sheets/jobs/doesnotexist/pdf").status_code, 404)


@unittest.skipIf(not AVAILABLE, "candidate pool or sample candidates unavailable")
class RealDataTests(unittest.TestCase):
    def test_unknown_candidate_and_solution_404(self):
        self.assertEqual(client.get("/api/v1/ext/sheets/resolve", params={"candidates": "CRE00297,NOPE999"}).status_code, 404)
        run = APP.state.ext_robust._find_assembled_run_id("gundelik")
        if run:
            self.assertEqual(client.get("/api/v1/ext/sheets/resolve", params={"run_id": run, "solution_id": "S9999999"}).status_code, 404)

    def test_pdf_pages_and_turkish_text(self):
        res = client.get("/api/v1/ext/sheets/sheets.pdf", params={"candidates": ",".join(SAMPLE), "lang": "tr"})
        self.assertEqual(res.status_code, 200, res.text[:300])
        self.assertTrue(res.content.startswith(b"%PDF"))
        self.assertEqual(_pages(res.content), 1 + index_pages(len(SAMPLE)) + len(SAMPLE))
        text = _text(res.content)
        if text is not None:
            for needle in ("Müdahale Föyleri", "Föy dizini", "Temel göstergeler", "Uygulanabilirlik", "Oluştur", "İyileştir", "İnönü",
                           "tez sonucu yalnız paretiz_core koşusudur", "Sayfa 4 / 4", *SAMPLE):
                self.assertIn(needle, text)
            self.assertNotRegex(text.lower(), r"\b(en iyi|optimal|önerilen)\b")

    def test_missing_values_print_veri_yok(self):
        data = APP.state.ext_sheets
        with mock.patch.object(data, "robust_rows", return_value={"gundelik": {}, "afet": {}}), \
                mock.patch.object(data, "shade_summary", return_value={"mean": None, "cool": None, "reason": "test"}):
            res = client.get("/api/v1/ext/sheets/sheets.pdf", params={"candidates": SAMPLE[0], "lang": "tr"})
        self.assertEqual(res.status_code, 200)
        text = _text(res.content)
        if text is None:
            self.skipTest("pypdf unavailable")
        page = text.split("Temel göstergeler", 1)[1]
        self.assertGreaterEqual(page.count("Veri yok"), 6)  # 2 shares, 2 classes, 2 shade rows

    def test_sheet_failure_is_isolated(self):
        data = APP.state.ext_sheets
        real = data.sheet

        def flaky(cid, *a, **k):
            if cid == SAMPLE[1]:
                raise RuntimeError("deneme föy arızası")
            return real(cid, *a, **k)
        with mock.patch.object(data, "sheet", side_effect=flaky):
            res = client.get("/api/v1/ext/sheets/sheets.pdf", params={"candidates": ",".join(SAMPLE)})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("X-Sheets-Failed"), SAMPLE[1])
        self.assertEqual(_pages(res.content), 1 + index_pages(len(SAMPLE)) + len(SAMPLE))
        text = _text(res.content)
        if text is not None:
            self.assertIn("deneme föy arızası", text)

    def test_job_lifecycle(self):
        start = client.post("/api/v1/ext/sheets/jobs", json={"candidates": SAMPLE, "lang": "en"})
        self.assertEqual(start.status_code, 200, start.text[:300])
        job = start.json()
        self.assertIn(job["status"], ("queued", "running"))
        self.assertEqual(job["total"], len(SAMPLE))
        deadline = time.time() + 180
        while time.time() < deadline:
            job = client.get(f"/api/v1/ext/sheets/jobs/{job['job_id']}").json()
            if job["status"] in ("done", "error"):
                break
            time.sleep(0.5)
        self.assertEqual(job["status"], "done", job)
        self.assertEqual(job["done"], len(SAMPLE))
        self.assertTrue(job["ready"])
        pdf = client.get(f"/api/v1/ext/sheets/jobs/{job['job_id']}/pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(_pages(pdf.content), 1 + index_pages(len(SAMPLE)) + len(SAMPLE))
        text = _text(pdf.content)
        if text is not None:
            self.assertIn("Intervention Sheets", text)

    def test_long_index_spans_pages(self):
        data = APP.state.ext_sheets
        ids = [f"FAKE{i:03d}" for i in range(65)]

        def fail(cid, *a, **k):
            raise RuntimeError("hızlı test")
        with mock.patch.object(data, "sheet", side_effect=fail), mock.patch.object(data, "robust_rows", return_value={}):
            pdf, meta = sheets_pdf(data, {"ids": ids, "run": None, "solution_id": None, "source": "typed"}, "tr")
        self.assertEqual(index_pages(65), 2)
        self.assertEqual(_pages(pdf), 1 + 2 + 65)
        self.assertEqual(len(meta["failed"]), 65)
        text = _text(pdf)
        if text is not None:
            self.assertIn("Föy dizini (2/2)", text)
            self.assertIn("FAKE064", text)

    def test_portfolio_resolve_and_preview(self):
        run = APP.state.ext_robust._find_assembled_run_id("gundelik")
        if not run:
            self.skipTest("no assembled run")
        res = client.get("/api/v1/ext/sheets/resolve", params={"run_id": run, "solution_id": "S0003"})
        if res.status_code == 422:  # empty portfolio in this run
            self.skipTest(res.json()["detail"])
        self.assertEqual(res.status_code, 200, res.text[:300])
        self.assertEqual(res.json()["source"], "portfolio")
        png = client.get("/api/v1/ext/sheets/preview.png", params={"candidate_id": SAMPLE[0]})
        self.assertEqual(png.status_code, 200)
        self.assertTrue(png.content.startswith(b"\x89PNG"))


class Review2Tests(unittest.TestCase):
    """Oversized candidate input fails fast; job queue cap; failure text without local paths."""

    def test_parse_rejects_oversized_input_fast(self):
        from engine.ext_sheets import MAX_RAW_ITEMS, SheetsInvalid
        ids = [f"CRE{i:05d}" for i in range(40000)]
        t0 = time.perf_counter()
        with self.assertRaises(SheetsInvalid):
            parse_candidates(ids)
        with self.assertRaises(SheetsInvalid):
            parse_candidates(",".join(ids))
        self.assertLess(time.perf_counter() - t0, 0.2)
        with self.assertRaises(SheetsInvalid):
            parse_candidates(["A"] * (MAX_RAW_ITEMS + 1))
        with self.assertRaises(SheetsInvalid):
            parse_candidates(["X" * 70000])
        self.assertEqual(parse_candidates(["A"] * MAX_RAW_ITEMS), ["A"])

    @unittest.skipIf(client is None, "FastAPI TestClient unavailable")
    def test_40k_ids_http_422_fast(self):
        ids = [f"CRE{i:05d}" for i in range(40000)]
        client.post("/api/v1/ext/sheets/jobs", json={"candidates": ["CRE00001"] * 2, "lang": "xx"})  # warm the route
        t0 = time.perf_counter()
        r = client.post("/api/v1/ext/sheets/jobs", json={"candidates": ids, "lang": "tr"})
        dt = time.perf_counter() - t0
        self.assertEqual(r.status_code, 422)
        self.assertLess(dt, 0.2, f"{dt:.3f} s")
        t0 = time.perf_counter()
        r = client.get("/api/v1/ext/sheets/resolve", params={"candidates": ",".join(ids[:600])})
        self.assertEqual(r.status_code, 422)
        self.assertLess(time.perf_counter() - t0, 0.2)

    def test_jobs_cap_and_safe_error(self):
        import threading
        import engine.ext_sheets as es
        gate = threading.Event()

        def slow_pdf(data, req, lang, progress=None):
            gate.wait(5)
            raise OSError("C:\\Users\\someone\\gizli\\roads.gpkg okunamadı")
        jobs = es.SheetsJobs(data=None)
        req = {"ids": ["A"], "source": "typed", "run": None}
        with mock.patch.object(es, "sheets_pdf", slow_pdf):
            a = jobs.start(req, "tr")
            jobs.start(req, "tr")
            with self.assertRaises(es.SheetsBusy):
                jobs.start(req, "tr")
            self.assertEqual(jobs.active(), 2)
            gate.set()
            deadline = time.time() + 5
            while jobs.active() and time.time() < deadline:
                time.sleep(0.02)
        err = jobs.get(a["job_id"])["error"]
        self.assertNotIn("Users", err)
        self.assertIn("(OSError)", err)
        self.assertEqual(jobs.active(), 0)

    @unittest.skipIf(client is None, "FastAPI TestClient unavailable")
    def test_http_429(self):
        jobs = APP.state.ext_sheets_jobs
        fake = {"q": {"status": "queued"}, "r": {"status": "running"}}
        req = {"ids": ["A"], "source": "typed", "run": None}
        with mock.patch.dict(jobs.jobs, fake), mock.patch.object(type(APP.state.ext_sheets), "resolve", return_value=req):
            r = client.post("/api/v1/ext/sheets/jobs", json={"candidates": ["A"], "lang": "tr"})
        self.assertEqual(r.status_code, 429, r.text[:200])


if __name__ == "__main__":
    unittest.main()
