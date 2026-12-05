"""Sunum Destesi (deck): pptx opens, slide count, Turkish text, notes, claim line, fonts, failure isolation."""

from __future__ import annotations

import io
import re
import sys
import unittest
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False

try:
    import pptx  # noqa: F401

    PPTX = True
except ImportError:
    PPTX = False

from engine import ext_deck as ed

RUN = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"
SIDS = ("S0850", "S1240")  # S1240 has a published allocation file, S0850 has not
FORBIDDEN = re.compile(r"en iyi|optimal|önerilen|\bbest\b|recommended", re.I)


def _texts(prs):
    out = []
    for slide in prs.slides:
        parts = []
        for shp in slide.shapes:
            if shp.has_text_frame:
                parts.append(shp.text_frame.text)
            if getattr(shp, "has_table", False) and shp.has_table:
                for row in shp.table.rows:
                    parts.extend(c.text for c in row.cells)
        out.append("\n".join(parts))
    return out


def _font_sizes(prs):
    sizes = []
    for slide in prs.slides:
        for shp in slide.shapes:
            frames = [shp.text_frame] if shp.has_text_frame else []
            if getattr(shp, "has_table", False) and shp.has_table:
                frames += [c.text_frame for row in shp.table.rows for c in row.cells]
            for tf in frames:
                for p in tf.paragraphs:
                    for r in p.runs:
                        if r.font.size is not None and r.text.strip():
                            sizes.append((r.font.size.pt, r.text))
    return sizes


class DeckUnitTests(unittest.TestCase):
    def test_strings_parity_and_wording(self):
        self.assertEqual(set(ed.STRINGS["tr"]), set(ed.STRINGS["en"]))
        for lang, table in ed.STRINGS.items():
            for key, text in table.items():
                self.assertNotRegex(text, FORBIDDEN, f"{lang}.{key}")
                self.assertEqual(sorted(re.findall(r"\{(\w+)\}", text)),
                                 sorted(re.findall(r"\{(\w+)\}", ed.STRINGS["tr"][key])), f"{lang}.{key}")
                self.assertNotRegex(text.lower(), r"yapay zek|\bai\b|ajan|agent", f"{lang}.{key}")

    def test_section_labels_are_human_readable(self):
        for name in ed.SECTIONS:
            for lang in ("tr", "en"):
                label = ed.section_label(lang, name)
                self.assertNotEqual(label, name)
                self.assertFalse(label.startswith("sec."), label)
        self.assertEqual(ed.section_label("tr", "maps"), "Portföy haritaları")
        self.assertEqual(ed.section_label("en", "title"), "Title slide")

    def test_failure_reason_has_no_local_path(self):
        class _Deck:
            def __init__(self):
                self.texts = []

            def slide(self, title, notes):
                self.texts += [title, notes]
                return object()

            def text(self, s, x, y, w, h, lines, **kw):
                self.texts += list(lines)

        class _Ctx:
            lang = "tr"

        eng = ed.DeckEngine(None, dossier=lambda: None, cockpit=lambda: None, feasible=lambda: None)

        def boom(deck, ctx):
            raise OSError(r"[Errno 2] No such file: 'C:\Users\someone\phd\runs\alloc.parquet' (İzDMP katmanı)")
        eng._slide_budget = boom
        deck, failed = _Deck(), []
        eng._section(deck, _Ctx(), "budget", failed)
        blob = "\n".join(deck.texts) + failed[0]["reason"]
        self.assertNotRegex(blob, r"[A-Za-z]:[\\/]")
        self.assertNotRegex(blob, r"(?i)iz\s*dmp")
        self.assertIn("[yerel yol]", failed[0]["reason"])

    def test_request_parsing(self):
        self.assertEqual(ed.parse_request(RUN, "S0001, S0002"), (RUN, ["S0001", "S0002"]))
        with self.assertRaises(ed.DeckInvalid):
            ed.parse_request(RUN, "S1,S2,S3,S4")
        with self.assertRaises(ed.DeckInvalid):
            ed.normalize_lang("de")


@unittest.skipUnless(TEST_CLIENT_AVAILABLE and PPTX, "FastAPI TestClient or python-pptx not available")
class DeckApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = TestClient(cls.app)
        try:
            cls.app.state.ext_dossier.resolve(RUN, list(SIDS))
            cls.real = True
        except Exception:  # noqa: BLE001
            cls.real = False

    def need_data(self):
        if not self.real:
            self.skipTest("yayımlanmış gündelik koşu yok")

    def test_status(self):
        r = self.client.get("/api/v1/ext/deck/status")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["ready"])
        self.assertEqual(body["max_solutions"], 3)
        self.assertEqual(body["provenance"]["status"], "exploratory")

    def test_bad_requests(self):
        self.assertEqual(self.client.get("/api/v1/ext/deck/deck.pptx", params={"run_id": RUN, "solutions": "S1,S2,S3,S4"}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/ext/deck/deck.pptx", params={"run_id": RUN, "solutions": "S0001", "lang": "de"}).status_code, 422)
        self.assertEqual(self.client.get("/api/v1/ext/deck/deck.pptx", params={"run_id": "no_such_run", "solutions": "S0001"}).status_code, 404)

    def test_deck_opens_with_notes_claim_and_turkish_text(self):
        self.need_data()
        from pptx import Presentation
        from pptx.util import Inches

        r = self.client.get("/api/v1/ext/deck/deck.pptx", params={"run_id": RUN, "solutions": ",".join(SIDS), "lang": "tr"})
        self.assertEqual(r.status_code, 200, r.text[:300])
        self.assertIn("presentationml", r.headers["content-type"])
        self.assertEqual(r.headers.get("x-deck-failed-sections"), "")
        prs = Presentation(io.BytesIO(r.content))
        self.assertEqual(prs.slide_width, Inches(13.333))
        self.assertEqual(prs.slide_height, Inches(7.5))
        n_expected = len(ed.SECTIONS) - 1 + len(SIDS)  # one map slide per portfolio
        self.assertEqual(len(prs.slides), n_expected)
        self.assertEqual(r.headers.get("x-deck-slides"), str(n_expected))
        texts = _texts(prs)
        self.assertIn(ed.CLAIM_TR, texts[0])
        joined = "\n".join(texts)
        for needle in ("Mevcut durum", "Cephe ve seçilen portföyler", "Portföy haritası · S0850", "Portföy haritası · S1240",
                       "Sağlamlık", "Hakkaniyet", "Bütçe–kazanç", "Etaplama", "Uygulanabilirlik", "Yöntem ve sınırlar",
                       "Sözleşme SHA-256", RUN, "Veri yok"):
            self.assertIn(needle, joined)
        self.assertNotRegex(joined, r"en iyi|optimal|önerilen")
        for i, slide in enumerate(prs.slides):
            self.assertTrue(slide.has_notes_slide, f"slide {i + 1} has no notes")
            self.assertRegex(slide.notes_slide.notes_text_frame.text, r"Kaynak", f"slide {i + 1} notes")
        sizes = _font_sizes(prs)
        self.assertTrue(sizes)
        for size, text in sizes:
            self.assertGreaterEqual(size, 12, text)  # footer 12 pt; body ≥ 14 pt
        self.assertTrue(any(s >= 24 for s, _ in sizes))
        body_sizes = [s for s, t in sizes if not t.startswith("PARETİZ ·") and not t.isdigit()]
        self.assertGreaterEqual(min(body_sizes), 13.5)

    def test_section_failure_is_isolated(self):
        self.need_data()
        from pptx import Presentation

        live = self.app.state.ext_deck
        eng = ed.DeckEngine(live.store, dossier=live.dossier, cockpit=live.cockpit, feasible=live.feasible)

        def boom(deck, ctx):
            raise RuntimeError("deneme hatası")
        eng._slide_budget = boom
        body, meta = eng.build(RUN, ["S1240"], "tr")
        self.assertEqual([f["section"] for f in meta["failed_sections"]], ["budget"])
        prs = Presentation(io.BytesIO(body))
        self.assertEqual(len(prs.slides), len(ed.SECTIONS))
        texts = _texts(prs)
        hit = [t for t in texts if "Bu bölüm kurulamadı: deneme hatası" in t]
        self.assertEqual(len(hit), 1)
        self.assertIn("Bütçe–kazanç", hit[0])
        self.assertIn("Etaplama", "\n".join(texts))
        self.assertIn("Bütçe–kazanç", texts[-1])  # listed under the sections that were not built
        self.assertFalse(eng._cache, "a deck with a failed section must not be cached")


if __name__ == "__main__":
    unittest.main()
