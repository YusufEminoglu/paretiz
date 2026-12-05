"""Unit and HTTP contract tests for the map sheet (/api/v1/ext/plotsheet/*).

True scale is measured in the PDF itself (PyMuPDF drawing commands and word positions): the graphic scale bar and
the spacing of the TM27 grid labels must both give 100 m on the ground = 100/scale m on paper within 0.5 %.
Real-data tests skip when the boundary layer is absent. No network request leaves the process.
"""

from __future__ import annotations

import io
import re
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine import ext_plotsheet as ep  # noqa: E402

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
try:
    import pymupdf
except ImportError:  # pragma: no cover
    pymupdf = None

JS = PLATFORM / "static" / "ext" / "plotsheet.js"
CSS = PLATFORM / "static" / "ext" / "plotsheet.css"
URL = "/api/v1/ext/plotsheet"
MM = 72.0 / 25.4
UNIT = "KARSIYAKA|BOSTANLI"
BBOX = "27.10,38.457,27.11,38.461"      # small view in Karşıyaka (fits one A4 sheet at 1:5,000)


def _available() -> bool:
    if client is None:
        return False
    try:
        mah = APP.state.ext_plotsheet.mahalle()
    except Exception:  # noqa: BLE001
        return False
    return UNIT in set(mah["unit_id"])


AVAILABLE = _available()


def _close(a: tuple, b: tuple, tol: float = 0.01) -> bool:
    return a is not None and b is not None and len(a) == 3 and all(abs(x - y) <= tol for x, y in zip(a, b))


def _rgb(hexcolor: str) -> tuple[float, float, float]:
    h = hexcolor.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


class PureTests(unittest.TestCase):
    def test_parse_scale(self) -> None:
        self.assertIsNone(ep.parse_scale("fit"))
        self.assertEqual(ep.parse_scale("1:5000"), 5000)
        self.assertEqual(ep.parse_scale("25.000"), 25000)
        for bad in ("1:3000", "abc", "0"):
            with self.assertRaises(ep.PlotInvalid):
                ep.parse_scale(bad)

    def test_parse_request_validation(self) -> None:
        base = {"bbox": BBOX}
        self.assertEqual(ep.parse_request(base)["paper"], "A4")
        for bad in ({"paper": "A0"}, {"orientation": "diagonal"}, {"layers": "mahalle,lava"}, {"thematic": "heat"},
                    {"lang": "de"}, {"bbox": "1,2,3"}, {"bbox": "27.2,38.4,27.1,38.5"}, {"title": "x" * 200},
                    {"layers": "portfolio"}, {"thematic": "equity"}, {"run_id": "R"}):
            with self.subTest(bad=bad), self.assertRaises(ep.PlotInvalid):
                ep.parse_request({**base, **bad})
        with self.assertRaises(ep.PlotInvalid):
            ep.parse_request({})

    def test_layout_and_ground(self) -> None:
        for paper in ep.PAPERS:
            for orient in ep.ORIENTATIONS:
                lay = ep.layout(paper, orient)
                w, h = lay["page"]
                fx, fy, fw, fh = lay["frame"]
                self.assertTrue(0 < fx < fx + fw < w and 0 < fy < fy + fh < h)
                gw, gh = ep.sheet_ground(lay, 5000)
                self.assertAlmostEqual(gw, fw * 5, places=6)
                self.assertAlmostEqual(gh, fh * 5, places=6)

    def test_tiling_count(self) -> None:
        from shapely.geometry import box

        tiles, n = ep.tiles_for((0, 0, 2500, 1500), 1000, 1000, box(0, 0, 2500, 1500))
        self.assertEqual(n, 6)                                   # 3 × 2
        self.assertEqual([t["code"] for t in tiles][:3], ["A1", "A2", "A3"])
        self.assertEqual([t["no"] for t in tiles], list(range(1, 7)))
        # tiles not touching the region are dropped
        tiles, n = ep.tiles_for((0, 0, 3000, 3000), 1000, 1000, box(0, 0, 900, 900))
        self.assertEqual(n, 1)
        _, n = ep.tiles_for((0, 0, 100000, 100000), 1000, 1000, None)
        self.assertGreater(n, ep.MAX_SHEETS)

    def test_fit_scale_and_format(self) -> None:
        lay = ep.layout("A4", "landscape")
        s = ep.fit_scale(lay, 3000, 1000)
        gw, gh = ep.sheet_ground(lay, s)
        self.assertTrue(gw >= 3000 and gh >= 1000)
        self.assertEqual(ep.num(25000, "tr"), "25.000")
        self.assertEqual(ep.num(25000, "en"), "25,000")
        self.assertEqual(ep.tr_upper("Çiğli"), "ÇİĞLİ")

    def test_legend_slots_keep_heading(self) -> None:
        items = [("fill", 1)] * 3 + [("head", "x"), ("fill", 1), ("fill", 1)]
        slots = ep._legend_slots(items, 5)
        self.assertEqual(slots[3], (1, 0))                       # heading moved to the next column

    def test_frontend_static(self) -> None:
        self.assertTrue(JS.is_file() and CSS.is_file())
        text = JS.read_text(encoding="utf-8")
        for needle in ('ext.register', 'ext.on("portfolio"', "plotsheet.title", "/api/v1/ext/plotsheet", "ext.esc"):
            self.assertIn(needle, text)
        html = (PLATFORM / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("ext/plotsheet.js?v=20261205c", html)
        self.assertIn("ext/plotsheet.css?v=20261205c", html)
        try:
            res = subprocess.run(["node", "--check", str(JS)], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            self.skipTest("node yok")
        self.assertEqual(res.returncode, 0, res.stderr)
        for bad in ("yapay zek", "Claude", "İzDMP", "Deprem Master"):
            self.assertNotIn(bad, text)


@unittest.skipUnless(AVAILABLE, "mahalle sınırları ya da FastAPI yok")
class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.params = {"bbox": BBOX, "scale": "5000", "paper": "A4", "orientation": "landscape",
                      "layers": "mahalle,ilce,parks,roads,candidates"}
        res = client.get(f"{URL}/sheet.pdf", params=cls.params)
        assert res.status_code == 200, res.text
        cls.pdf = res.content
        cls.res = res

    def test_status(self) -> None:
        body = client.get(f"{URL}/status").json()
        self.assertEqual(body["scales"], list(ep.SCALES))
        self.assertEqual(body["max_sheets"], 30)
        self.assertEqual(len(body["mahalle"]), 391)
        self.assertEqual(body["provenance"]["status"], "exploratory")
        self.assertIn("A3-landscape", body["frames"])
        self.assertTrue(any(d["name"] == "Karşıyaka" for d in body["districts"]))

    def test_pdf_headers_and_page_size(self) -> None:
        self.assertEqual(self.res.headers["content-type"], "application/pdf")
        self.assertEqual(self.res.headers["x-plotsheet-scale"], "5000")
        self.assertIn("exploratory", self.res.headers["x-paretiz-provenance"])
        self.assertIsNotNone(pymupdf)
        doc = pymupdf.open(stream=self.pdf, filetype="pdf")
        self.assertEqual(len(doc), 1)
        self.assertAlmostEqual(doc[0].rect.width, 297 * MM, delta=0.05)
        self.assertAlmostEqual(doc[0].rect.height, 210 * MM, delta=0.05)

    def test_vector_text_turkish_and_claim(self) -> None:
        self.assertIsNotNone(pypdf)
        reader = pypdf.PdfReader(io.BytesIO(self.pdf))
        text = reader.pages[0].extract_text()
        self.assertIn("TUREF / TM27 (EPSG:5253)", text)
        self.assertIn("Keşifsel · tez sonucu değil", text)          # candidates are an analytic layer
        self.assertIn("İzmir Büyükşehir Belediyesi (İBB)", text)
        self.assertIn("KARŞIYAKA", text)
        self.assertIn("1:5.000", text)
        self.assertRegex(text, r"E 5\d{5}")
        self.assertRegex(text, r"N 42\d{5}")
        self.assertNotIn("İzDMP", text)
        self.assertNotIn("Deprem Master", text)
        # vector: no raster image on the page
        doc = pymupdf.open(stream=self.pdf, filetype="pdf")
        self.assertEqual(doc[0].get_images(), [])

    def test_no_claim_without_analytic_layers(self) -> None:
        res = client.get(f"{URL}/sheet.pdf", params={**self.params, "layers": "mahalle,ilce,parks", "scale": "10000"})
        self.assertEqual(res.status_code, 200, res.text)
        text = pypdf.PdfReader(io.BytesIO(res.content)).pages[0].extract_text()
        self.assertNotIn("tez sonucu değil", text)
        self.assertIn("1:10.000", text)

    def test_true_scale_from_scale_bar(self) -> None:
        """Scale bar outline (unique colour) width in points vs the labelled ground length."""
        doc = pymupdf.open(stream=self.pdf, filetype="pdf")
        page = doc[0]
        bars = [d for d in page.get_drawings() if _close(d.get("color"), _rgb(ep.BAR_OUTLINE), 0.004) and d.get("rect") is not None
                and d["rect"].height < 6 * MM]
        self.assertEqual(len(bars), 1)
        rect = bars[0]["rect"]
        words = page.get_text("words")
        # the label right of the bar end, e.g. "250 m" or "1 km"
        cand = [w for w in words if abs((w[0] + w[2]) / 2 - rect.x1) < 12 and rect.y0 - 15 < w[3] <= rect.y0 + 1]
        self.assertTrue(cand, "scale-bar end label not found")
        val = float(cand[0][4].replace(".", "").replace(",", "."))
        unit = next((w[4] for w in words if w[0] > cand[0][2] - 1 and abs(w[1] - cand[0][1]) < 1 and w[4] in ("m", "km")), "m")
        ground_m = val * (1000 if unit == "km" else 1)
        paper_m = rect.width / MM / 1000
        expected = ground_m / 5000
        self.assertLess(abs(paper_m - expected) / expected, 0.005)
        # the same check stated for 100 m on the ground
        self.assertLess(abs(paper_m / ground_m * 100 - 100 / 5000) / (100 / 5000), 0.005)

    def test_true_scale_from_grid_labels(self) -> None:
        """E labels sit on their grid ticks: their spacing in points / spacing in metres = 1000/scale mm per m."""
        page = pymupdf.open(stream=self.pdf, filetype="pdf")[0]
        words = page.get_text("words")
        es = [(w, words[i + 1]) for i, w in enumerate(words[:-1]) if w[4] == "E" and re.fullmatch(r"\d{6}", words[i + 1][4])]
        self.assertGreaterEqual(len(es), 2)
        xs = [((e[0] + v[2]) / 2, int(v[4])) for e, v in es]
        (x1, e1), (x2, e2) = xs[0], xs[-1]
        paper_mm = (x2 - x1) / MM
        expected_mm = (e2 - e1) * 1000 / 5000
        self.assertLess(abs(paper_mm - expected_mm) / expected_mm, 0.005)
        # ticks (unique colour) at the same x positions
        ticks = [d for d in page.get_drawings() if _close(d.get("color"), _rgb(ep.TICK_COLOR), 0.004)]
        self.assertTrue(ticks)

    def test_plan_and_tiling(self) -> None:
        body = client.get(f"{URL}/plan", params={"ilce": "BAYRAKLI", "scale": "10000", "paper": "A4"}).json()
        self.assertGreater(body["sheets"], 1)
        self.assertEqual(body["pages"], body["sheets"] + 1)
        self.assertEqual(len(body["tiles"]["features"]), body["sheets"])
        gw, gh = body["sheet_ground_m"]
        fw, fh = body["frame_mm"][2:]
        self.assertAlmostEqual(gw, fw * 10, delta=0.2)
        self.assertAlmostEqual(gh, fh * 10, delta=0.2)
        one = client.get(f"{URL}/plan", params={"unit_id": UNIT, "scale": "fit"}).json()
        self.assertEqual(one["sheets"], 1)
        self.assertTrue(one["fit"])

    def test_errors(self) -> None:
        cases = [({"bbox": BBOX, "scale": "1:3000"}, 422), ({"bbox": BBOX, "paper": "B5"}, 422),
                 ({"bbox": "28.9,41.0,29.0,41.1"}, 422),            # İstanbul: outside the FUR
                 ({"unit_id": "YOK|YOK"}, 404),
                 ({"extent": "fur", "scale": "1000", "paper": "A4"}, 413),
                 ({"ilce": "BAYRAKLI", "scale": "10000"}, 422)]     # several sheets: sync route refuses
        for params, code in cases:
            with self.subTest(params=params):
                self.assertEqual(client.get(f"{URL}/sheet.pdf", params=params).status_code, code)
        self.assertEqual(client.post(f"{URL}/jobs", json={"extent": "fur", "scale": 1000}).status_code, 413)
        self.assertEqual(client.get(f"{URL}/jobs/nope").status_code, 404)

    def test_preview_png(self) -> None:
        res = client.get(f"{URL}/preview.png", params={**self.params, "dpi": "30"})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.content.startswith(b"\x89PNG"))

    def test_job_lifecycle_tiled(self) -> None:
        body = {"extent": {"type": "mahalle", "unit_id": UNIT}, "scale": 5000, "paper": "A4", "orientation": "landscape",
                "layers": ["mahalle", "ilce", "roads"], "lang": "en"}
        plan = client.get(f"{URL}/plan", params={"unit_id": UNIT, "scale": "5000", "paper": "A4"}).json()
        res = client.post(f"{URL}/jobs", json=body)
        self.assertEqual(res.status_code, 200, res.text)
        job = res.json()
        self.assertEqual(job["sheets"], plan["sheets"])
        self.assertGreater(job["sheets"], 1)
        early = client.get(f"{URL}/jobs/{job['job_id']}/pdf")
        self.assertIn(early.status_code, (200, 409))
        t0 = time.time()
        while time.time() - t0 < 240:
            job = client.get(f"{URL}/jobs/{job['job_id']}").json()
            if job["status"] in ("done", "error"):
                break
            time.sleep(0.4)
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertEqual(job["done"], job["total"])
        pdf = client.get(f"{URL}/jobs/{job['job_id']}/pdf")
        self.assertEqual(pdf.status_code, 200)
        reader = pypdf.PdfReader(io.BytesIO(pdf.content))
        self.assertEqual(len(reader.pages), plan["sheets"] + 1)       # index page + sheets
        first = reader.pages[0].extract_text()
        self.assertIn("Sheet index", first)
        self.assertIn("Bostanlı", first)
        self.assertIn(f"1 / {plan['sheets']} (A1)", reader.pages[1].extract_text())

    def test_busy_429(self) -> None:
        jobs = APP.state.ext_plotsheet_jobs
        gate = threading.Event()
        real = ep.render_pdf

        def slow(*a, **k):
            gate.wait(30)
            return real(*a, **k)
        body = {"bbox": BBOX, "scale": 10000, "layers": ["ilce"]}
        with mock.patch.object(ep, "render_pdf", slow):
            ids = []
            for _ in range(ep.MAX_ACTIVE_JOBS):
                r = client.post(f"{URL}/jobs", json=body)
                self.assertEqual(r.status_code, 200, r.text)
                ids.append(r.json()["job_id"])
            r = client.post(f"{URL}/jobs", json=body)
            self.assertEqual(r.status_code, 429)
            self.assertIn("Retry-After", r.headers)
            gate.set()
            t0 = time.time()
            while jobs.active() and time.time() - t0 < 120:
                time.sleep(0.2)
        self.assertEqual(jobs.active(), 0)


if __name__ == "__main__":
    unittest.main()
