"""Unit and HTTP contract tests for the decision dossier (/api/v1/ext/dossier/*).

The HTTP tests read published runs and skip when they are absent. No network request leaves the process.
"""

from __future__ import annotations

import io
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.ext_dossier import (DossierInvalid, fmt, jaccard, parse_request, pct, render_html,  # noqa: E402
                                render_pdf)

try:
    import docx as python_docx
except ImportError:  # pragma: no cover
    python_docx = None


def _docx_parts(body: bytes) -> tuple[str, list[str]]:
    import xml.dom.minidom
    import zipfile

    with zipfile.ZipFile(io.BytesIO(body)) as z:
        names = z.namelist()
        xml_text = z.read("word/document.xml").decode("utf-8")
    xml.dom.minidom.parseString(xml_text.encode("utf-8"))  # well-formed
    return xml_text, names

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

PREFERRED_RUN = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"


def _page_count(body: bytes) -> int:
    if pypdf is not None:
        return len(pypdf.PdfReader(io.BytesIO(body)).pages)
    return len(re.findall(rb"/Type\s*/Page[^s]", body))


def _pdf_text(body: bytes) -> str | None:
    if pypdf is None:
        return None
    return "\n".join(page.extract_text() or "" for page in pypdf.PdfReader(io.BytesIO(body)).pages)


def _sample() -> tuple[str, list[str]] | None:
    """A published run with at least three non-empty solutions, one of them with an allocation file."""
    if client is None:
        return None
    try:
        runs = client.get("/api/v1/final-runs").json().get("runs") or []
    except Exception:  # noqa: BLE001
        return None
    ids = [r["run_id"] for r in runs if not r.get("load_error")]
    order = ([PREFERRED_RUN] if PREFERRED_RUN in ids else []) + [r for r in ids if r != PREFERRED_RUN and "assembled" in r]
    for rid in order[:3]:
        front = client.get(f"/api/v1/final-runs/{rid}/front")
        if front.status_code != 200:
            continue
        sols = [s["id"] for s in front.json()["solutions"] if (s.get("nc") or 0) + (s.get("nu") or 0) > 0]
        if len(sols) < 3:
            continue
        equity = APP.state.ext_equity if hasattr(APP.state, "ext_equity") else None
        with_alloc: list[str] = []
        if equity is not None:
            try:
                with_alloc = [s["solution_id"] for s in equity.solutions(rid)["solutions"] if s["n_selected"] > 0][:2]
            except Exception:  # noqa: BLE001
                with_alloc = []
        picked = list(dict.fromkeys(with_alloc + sols))[:3]
        return rid, picked
    return None


SAMPLE = _sample()


class PureHelperTests(unittest.TestCase):
    def test_parse_request_limits(self):
        rid, sids, secs = parse_request("R1", "S1, S2,S2")
        self.assertEqual((rid, sids), ("R1", ["S1", "S2"]))
        self.assertEqual(secs[0], "cover")
        with self.assertRaises(DossierInvalid):
            parse_request("R1", "S1,S2,S3,S4")
        with self.assertRaises(DossierInvalid):
            parse_request("R1", "")
        with self.assertRaises(DossierInvalid):
            parse_request("R1", "R1:S1,R2:S2")
        with self.assertRaises(DossierInvalid):
            parse_request("R1", "S1", "maps,nope")
        self.assertEqual(parse_request("R1", "R1:S1", "maps")[2], ["cover", "maps"])

    def test_missing_values_never_zero(self):
        self.assertEqual(fmt(None, 2, "tr"), "Veri yok")
        self.assertEqual(fmt(float("nan"), 2, "en"), "No data")
        self.assertEqual(pct(None, "tr"), "Veri yok")
        self.assertEqual(fmt(1234.5, 1, "tr"), "1.234,5")
        self.assertEqual(fmt(1234.5, 1, "en"), "1,234.5")
        self.assertEqual(pct(0.37, "tr"), "%37")
        self.assertIsNone(jaccard(set(), set()))
        self.assertAlmostEqual(jaccard({"a", "b"}, {"b", "c"}), 1 / 3)

    def test_renderers_on_synthetic_document(self):
        doc = {"run_id": "R1", "solutions": ["S1"], "failed": [], "lang": "tr", "sections": [
            {"section": "cover", "heading": {"t": "title", "text": "Karar Dosyası"},
             "blocks": [{"t": "p", "text": "Çğıöşü İ"}, {"t": "box", "title": "İddia sınırı", "lines": ["a", "b"]}]},
            {"section": "appendix", "heading": {"t": "h", "text": "Aday eki"},
             "blocks": [{"t": "table", "head": ["A", "B"], "rows": [[str(i), "x"] for i in range(120)], "widths": [40, 40],
                         "repeat": True}]},
        ]}
        body = render_pdf(doc, "tr")
        self.assertTrue(body.startswith(b"%PDF"))
        self.assertGreaterEqual(_page_count(body), 3)
        html_text = render_html(doc, "tr")
        self.assertIn("Çğıöşü İ", html_text)
        self.assertNotRegex(html_text, r'(?:src|href)\s*=\s*["\']https?://')


@unittest.skipIf(client is None, "FastAPI TestClient unavailable")
class HttpContractTests(unittest.TestCase):
    def test_status(self):
        res = client.get("/api/v1/ext/dossier/status")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["max_solutions"], 3)
        self.assertEqual([s["key"] for s in body["sections"]][0], "cover")
        self.assertEqual(body["provenance"]["status"], "exploratory")

    def test_validation_errors(self):
        self.assertEqual(client.get("/api/v1/ext/dossier/dossier.pdf", params={"run_id": "x", "solutions": "S1,S2,S3,S4"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/dossier/preview", params={"run_id": "x"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/dossier/dossier.pdf",
                                    params={"run_id": "R_A", "solutions": "R_A:S1,R_B:S2"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/dossier/dossier.pdf",
                                    params={"run_id": "no_such_run_000", "solutions": "S0001"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/dossier/dossier.pdf",
                                    params={"run_id": "x", "solutions": "S1", "lang": "de"}).status_code, 422)


@unittest.skipIf(SAMPLE is None, "no published run with three non-empty portfolios")
class RealDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_id, cls.sids = SAMPLE

    def get(self, fmt_: str, sids: list[str], **extra):
        params = {"run_id": self.run_id, "solutions": ",".join(sids), **extra}
        return client.get(f"/api/v1/ext/dossier/dossier.{fmt_}", params=params)

    def test_unknown_solution_404(self):
        self.assertEqual(self.get("pdf", ["S9999999"]).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/dossier/preview",
                                    params={"run_id": self.run_id, "solutions": "S9999999"}).status_code, 404)

    def test_preview_lists_every_section(self):
        res = client.get("/api/v1/ext/dossier/preview", params={"run_id": self.run_id, "solutions": ",".join(self.sids)})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(set(body["sections"]), {"cover", "comparison", "maps", "robustness", "equity", "phasing", "appendix"})
        self.assertEqual(len(body["solutions"]), len(self.sids))
        self.assertIn(body["sections"]["equity"]["status"], {"ready", "partial", "unavailable"})

    def test_pdf_one_solution(self):
        res = self.get("pdf", self.sids[:1])
        self.assertEqual(res.status_code, 200, res.text[:400])
        self.assertTrue(res.content.startswith(b"%PDF"))
        self.assertGreaterEqual(_page_count(res.content), 4)
        text = _pdf_text(res.content)
        if text is not None:
            self.assertIn("Karar Dosyası", text)
            self.assertIn("Sağlamlık", text)
            self.assertIn("tez sonucu yalnız paretiz_core koşusudur", text)
            self.assertNotRegex(text.lower(), r"\b(en iyi|optimal|önerilen)\b")

    def test_pdf_three_solutions_english(self):
        res = self.get("pdf", self.sids, lang="en")
        self.assertEqual(res.status_code, 200, res.text[:400])
        self.assertTrue(res.content.startswith(b"%PDF"))
        self.assertGreaterEqual(_page_count(res.content), 4)
        self.assertLess(float(res.headers["X-Dossier-Build-Seconds"]), 60.0)
        text = _pdf_text(res.content)
        if text is not None:
            self.assertIn("Decision Dossier", text)
            for sid in self.sids:
                self.assertIn(sid, text)
            self.assertNotRegex(text.lower(), r"\b(best|optimal|recommended)\b")

    def test_html_is_offline(self):
        res = self.get("html", self.sids)
        self.assertEqual(res.status_code, 200, res.text[:400])
        self.assertIn("text/html", res.headers["content-type"])
        page = res.text
        self.assertIn("<!doctype html>", page.lower())
        self.assertIn("Karar Dosyası", page)
        self.assertIn("data:image/png;base64,", page)
        self.assertNotRegex(page, r'(?:src|href)\s*=\s*["\']?(?:https?:)?//')
        self.assertNotIn("<link", page)

    def test_section_failure_is_isolated(self):
        engine = APP.state.ext_dossier
        engine.clear_cache()
        try:
            with mock.patch.object(engine, "_build_robustness", side_effect=RuntimeError("deneme arızası 42")):
                res = self.get("pdf", self.sids[:1], sections="comparison,robustness")
            self.assertEqual(res.status_code, 200, res.text[:400])
            self.assertTrue(res.content.startswith(b"%PDF"))
            self.assertEqual(res.headers.get("X-Dossier-Failed-Sections"), "robustness")
            text = _pdf_text(res.content)
            if text is not None:
                self.assertIn("deneme arızası 42", text)
                self.assertIn("Yönetici karşılaştırması", text)
        finally:
            engine.clear_cache()

    def test_docx_export(self):
        res = self.get("docx", self.sids)
        self.assertEqual(res.status_code, 200, res.text[:400])
        self.assertIn("wordprocessingml", res.headers["content-type"])
        self.assertTrue(res.content.startswith(b"PK"))
        xml_text, names = _docx_parts(res.content)
        self.assertTrue(any(n.startswith("word/media/") and n.endswith(".png") for n in names), names)
        for needle in ("Karar Dosyası", "İddia sınırı", "Sağlamlık", "Şekil 1.", "Tablo 1."):
            self.assertIn(needle, xml_text)
        self.assertIn('w:tblHeader', xml_text)
        plain = re.sub(r"<[^>]+>", " ", xml_text).lower()
        self.assertNotRegex(plain, r"\b(en iyi|optimal|önerilen)\b")
        if python_docx is not None:
            d = python_docx.Document(io.BytesIO(res.content))
            heads = [p.text for p in d.paragraphs if p.style.name.startswith("Heading")]
            self.assertIn("Yönetici karşılaştırması", heads)
            self.assertGreater(len(d.tables), 3)
            self.assertTrue(any("S0" in c.text for c in d.tables[1].rows[0].cells) or len(d.tables[1].rows) > 1)
            sec = d.sections[0]
            self.assertAlmostEqual(sec.left_margin.cm, 2.0, places=1)
            self.assertAlmostEqual(sec.page_width.cm, 21.0, places=1)
            footer = " ".join(p.text for p in sec.footer.paragraphs)
            self.assertIn("tez sonucu yalnız paretiz_core koşusudur", footer)

    def test_docx_section_failure_is_isolated(self):
        engine = APP.state.ext_dossier
        engine.clear_cache()
        try:
            with mock.patch.object(engine, "_build_maps", side_effect=RuntimeError("deneme arızası docx")):
                res = self.get("docx", self.sids[:1], sections="comparison,maps")
            self.assertEqual(res.status_code, 200, res.text[:400])
            self.assertEqual(res.headers.get("X-Dossier-Failed-Sections"), "maps")
            xml_text, _ = _docx_parts(res.content)
            self.assertIn("deneme arızası docx", xml_text)
            self.assertIn("Yönetici karşılaştırması", xml_text)
        finally:
            engine.clear_cache()

    def test_cache_hit(self):
        first = self.get("html", self.sids[:1], sections="comparison")
        second = self.get("html", self.sids[:1], sections="comparison")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.headers.get("X-Dossier-Cached"), "1")
        self.assertEqual(first.content, second.content)


if __name__ == "__main__":
    unittest.main()
