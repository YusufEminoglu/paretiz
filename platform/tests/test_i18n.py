"""R2 (TR/EN language switch) and R5 (implementation instrument) — paper requests 2026-11-12.

String-table tests need no data. Explorer/scorecard tests use only real paretiz_core
validation runs from 06_analysis_outputs/final_runs (published into a temporary store)
and skip when none exists on the machine.
"""

from pathlib import Path
import io
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

PLATFORM = Path(__file__).resolve().parents[1]
STATIC = PLATFORM / "static"
sys.path.insert(0, str(PLATFORM))
sys.path.insert(0, str(PLATFORM / "tests"))

from engine import i18n
from engine.final_runs import (GATE_LABELS_TR, IMPLEMENTATION_INSTRUMENTS, METHOD_FAMILIES, REQUIRED_GATES, SOLUTION_LABELS,
                               normalize_contract, readiness, validate_contract)
from engine.run_explorer import AUDIT_TR, OWNERSHIP_TR, UNIT_KEYS, RunExplorer
from etl import publish

try:
    from fastapi.testclient import TestClient
    from api.main import create_app
    HAVE_CLIENT = True
except (ImportError, RuntimeError):
    HAVE_CLIENT = False

try:
    import pypdf
except ImportError:  # optional: text checks skip, page-count checks still run
    pypdf = None

UI_FILES = ("paretiz-ui.js", "final-runs.js", "pareto-explorer.js", "app.js", "territorial-window.js", "yontem.js")
PAGES = ("index.html", "yontem.html")
PLACEHOLDER = re.compile(r"\{(\w+)\}")
TEX = re.compile(r"\$\$.*?\$\$|\\\(.*?\\\)|\$[^$]*\$", re.S)


def placeholders(text):
    """{name} placeholders outside TeX (display, inline and dollar math), whose braces are not placeholders."""
    return set(PLACEHOLDER.findall(TEX.sub(" ", text)))


def table():
    return json.loads((STATIC / "i18n.json").read_text(encoding="utf-8"))


def literal_keys(text):
    """String-table keys used literally in JS/Python/HTML sources."""
    keys = set(re.findall(r"""\b(?:t|th|T|L|LE|i18n\.t)\(\s*(?:lang,\s*)?["'`]([a-z_]+\.[A-Za-z0-9_.]+)["'`]""", text))
    keys |= set(re.findall(r'data-i18n(?:-html|-default)?="([^"]+)"', text))
    keys |= {pair.split(":")[1].strip() for attr in re.findall(r'data-i18n-attr="([^"]+)"', text) for pair in attr.split(";")}
    return keys


def real_run_dirs():
    root = publish.DEFAULT_STAGING
    return sorted(p for p in root.glob("*") if (p / "result_contract.json").is_file()) if root.is_dir() else []


class StringTableTests(unittest.TestCase):
    def test_every_key_exists_in_both_languages_with_the_same_placeholders(self):
        data = table()
        self.assertEqual(set(data["tr"]), set(data["en"]), "TR and EN must define the same keys")
        for key, tr in data["tr"].items():
            en = data["en"][key]
            self.assertTrue(tr.strip() and en.strip(), key)
            self.assertEqual(placeholders(tr), placeholders(en), f"{key}: placeholders differ")

    def test_every_key_used_by_the_ui_scorecard_and_html_exists(self):
        keys = set(table()["tr"])
        sources = [STATIC / name for name in UI_FILES + PAGES] + [PLATFORM / "engine" / "scorecard.py",
                                                          PLATFORM / "engine" / "run_explorer.py", PLATFORM / "engine" / "final_runs.py"]
        used = set()
        for path in sources:
            used |= literal_keys(path.read_text(encoding="utf-8"))
        self.assertGreater(len(used), 150)
        self.assertEqual(sorted(used - keys), [])

    def test_dynamic_key_families_are_complete(self):
        keys = set(table()["en"])
        families = {
            "gate": REQUIRED_GATES, "gate.state": ("pass", "fail", "missing"), "method": METHOD_FAMILIES,
            "sollabel": SOLUTION_LABELS, "audit": AUDIT_TR, "own": OWNERSHIP_TR, "instr": IMPLEMENTATION_INSTRUMENTS,
            "obj": ("U", "C", "C_mean", "R", "Q"), "prov.status": ("pilot_not_final", "prototype_not_final", "exploratory"),
        }
        for prefix, codes in families.items():
            for code in codes:
                self.assertIn(f"{prefix}.{code}", keys)
        for key in UNIT_KEYS.values():
            self.assertIn(key, keys)
        # the browser derives unit keys by replacing spaces/hyphens; it must land on the same keys
        for raw, key in UNIT_KEYS.items():
            self.assertEqual("unit." + re.sub(r"[\s-]+", "_", raw), key)

    def test_turkish_stays_default_and_gate_names_come_from_the_table(self):
        self.assertEqual(i18n.DEFAULT_LANG, "tr")
        self.assertIn('<html lang="tr">', (STATIC / "index.html").read_text(encoding="utf-8"))
        self.assertIn('let LANG = storedLang() || "tr";', (STATIC / "paretiz-ui.js").read_text(encoding="utf-8"))
        self.assertEqual(GATE_LABELS_TR, {g: table()["tr"][f"gate.{g}"] for g in REQUIRED_GATES})
        self.assertEqual(i18n.t("xx", "ready.not_final"), "Nihai sonuç değil", "unknown language falls back to Turkish")
        self.assertEqual(i18n.normalize_lang("EN-gb"), "en")

    def test_english_uses_the_papers_terms(self):
        en = " ".join(table()["en"].values())
        for term in ("unmet vulnerability-weighted demand", "mean network cost per served person", "relative cost proxy",
                     "Pareto front", "Hypervolume", "conditional value-at-risk"):
            self.assertIn(term, en)
        self.assertEqual(table()["en"]["obj.U"], "U · unmet vulnerability-weighted demand")

    def test_missing_values_read_veri_yok_in_turkish(self):
        from engine.scorecard import fmt, pct

        self.assertEqual(fmt(None), "Veri yok")
        self.assertEqual(fmt(None, lang="en"), "No data")
        self.assertEqual(fmt(1234.5, 2, "en"), "1,234.5")
        self.assertEqual(fmt(1234.5), "1.234,5")
        self.assertEqual(pct(0.42), "%42")
        self.assertEqual(pct(0.42, "en"), "42%")
        self.assertEqual(pct(None, "en"), "No data")

    def test_choice_is_persisted_with_try_catch_and_assets_stay_local(self):
        ui = (STATIC / "paretiz-ui.js").read_text(encoding="utf-8")
        self.assertRegex(ui, r"try \{ const value = localStorage\.getItem\(LANG_KEY\)")
        self.assertRegex(ui, r"try \{ localStorage\.setItem\(LANG_KEY, LANG\); \} catch")
        self.assertIn('new URL("i18n.json', ui, "the table is fetched from this server, not a CDN")
        self.assertNotRegex((STATIC / "i18n.json").read_text(encoding="utf-8"), r"https?://")
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="langToggle"', html)
        for name in ("final-runs.js", "pareto-explorer.js", "app.js", "territorial-window.js", "yontem.js"):
            self.assertNotIn("paretiz_lang", (STATIC / name).read_text(encoding="utf-8"), "one persistence point: paretiz-ui.js")
        for name in ("final-runs.js", "pareto-explorer.js", "yontem.js"):
            self.assertNotIn("localStorage", (STATIC / name).read_text(encoding="utf-8"))
        self.assertIn('id="langToggle"', (STATIC / "yontem.html").read_text(encoding="utf-8"), "the manual has the same switch")

    def test_structured_reasons_render_in_both_languages(self):
        from test_final_runs import native_fixture

        view = normalize_contract(native_fixture())
        gating = readiness(view, contract_verified=False)
        self.assertEqual(gating["label"], "Nihai sonuç değil")
        keys = [item["key"] for item in gating["reason_items"]]
        self.assertIn("reason.not_verified", keys)
        self.assertIn("reason.failed_gates", keys)
        from engine.scorecard import _items

        en = _items("en", gating["reason_items"], None)
        self.assertIn("contract hash does not match the manifest", en)
        self.assertEqual(_items("tr", gating["reason_items"], None)[:len(gating["reasons"])], gating["reasons"])


TURKISH = re.compile(r"[çğıİöşüÇĞÖŞÜ]")
# Proper names keep their Turkish spelling in English (agencies, platforms, the study area's districts).
PROPER_NAMES = {"İzmir", "PARETİZ", "DİRİ", "İBB", "Türkçe", "Balçova", "Bayraklı", "Bornova", "Çiğli", "Güzelbahçe", "Karabağlar",
                "Karşıyaka", "Narlıdere"}


def turkish_words(text):
    return [w for w in re.findall(r"[^\W\d_]+", text) if TURKISH.search(w) and w not in PROPER_NAMES]


class MapScreenAndManualCoverageTests(unittest.TestCase):
    """app.js / index.html (main map screen) and yontem.html (methodology manual) read the same table."""

    def test_every_turkish_text_node_and_label_of_both_pages_is_keyed(self):
        from html.parser import HTMLParser

        class Walker(HTMLParser):
            SKIP = {"script", "style"}
            OWN = ("themeToggle", "langToggle")  # labelled by paretiz-ui.js from the table

            def __init__(self):
                super().__init__(convert_charrefs=True)
                self.stack, self.loose = [], []

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                keyed = any(name in attrs for name in ("data-i18n", "data-i18n-html", "data-i18n-default"))
                attr_keys = {pair.split(":")[0] for pair in (attrs.get("data-i18n-attr") or "").split(";") if pair}
                own = attrs.get("id") in self.OWN or bool(self.stack and self.stack[-1][2])
                for name in ("title", "aria-label", "placeholder", "alt"):
                    if turkish_words(attrs.get(name) or "") and name not in attr_keys and not own:
                        self.loose.append(f"<{tag} {name}={attrs[name]!r}>")
                if tag not in ("br", "img", "input", "meta", "link", "hr", "source", "wbr"):
                    self.stack.append((tag, keyed or bool(self.stack and self.stack[-1][1]), own))

            def handle_endtag(self, tag):
                while self.stack:
                    if self.stack.pop()[0] == tag:
                        break

            def handle_data(self, data):
                if not self.stack or any(tag in self.SKIP for tag, *_ in self.stack):
                    return
                tag, keyed, own = self.stack[-1]
                if turkish_words(data) and not keyed and not own:
                    self.loose.append(f"<{tag}> {data.strip()[:80]}")

        for page in PAGES:
            walker = Walker()
            walker.feed((STATIC / page).read_text(encoding="utf-8"))
            self.assertEqual(walker.loose, [], f"{page}: Turkish text without a string-table key")

    def test_no_turkish_ui_literal_is_left_in_the_map_screen_scripts(self):
        # Comparisons against Turkish data values (server family names, internal stage ids, server layer groups) are data.
        data_values = {"çalışma alanı", "bina düzeyi", "ağ", "Yerel çalışma", "İdari", "Yapı ve ulaşım", "Mülkiyet", "Park ve erişim",
                       "Kaynak arşivi"}
        for name in ("app.js", "territorial-window.js", "yontem.js"):
            code = (STATIC / name).read_text(encoding="utf-8")
            code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
            code = re.sub(r"(?m)^\s*//.*$|\s//\s.*$", "", code)
            literals = re.findall(r'"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`', code)
            loose = [text for pair in literals for text in pair if turkish_words(text) and text not in data_values
                     and not re.fullmatch(r"\^Kaynak · \(\.\+\)\$", text)]
            self.assertEqual(loose, [], f"{name}: Turkish UI text outside the string table")

    def test_map_screen_starts_after_the_table_and_rerenders_on_switch(self):
        app = (STATIC / "app.js").read_text(encoding="utf-8")
        self.assertIn("window.PARETIZ.i18nReady.then(function () {", app)
        self.assertIn("const L = (key, params) => window.PARETIZ.t(key, params);", app)
        self.assertIn('document.addEventListener("paretiz:lang"', app)
        self.assertNotIn('NumberFormat("tr-TR"', app, "numbers follow the active locale")
        ui = (STATIC / "paretiz-ui.js").read_text(encoding="utf-8")
        self.assertIn("data-i18n-default", ui, "script-owned initial text switches only while it is unchanged")

    def test_methodology_page_renders_in_english_from_the_table(self):
        data = table()
        html = (STATIC / "yontem.html").read_text(encoding="utf-8")
        keys = literal_keys(html) | literal_keys((STATIC / "yontem.js").read_text(encoding="utf-8"))
        self.assertGreater(len([k for k in keys if k.startswith("yontem.eq.")]), 10, "display equations are keyed")
        en = " ".join(data["en"][k] for k in keys) + " " + " ".join(v for k, v in data["en"].items() if k.startswith("yontem.step."))
        for term in ("unmet vulnerability-weighted demand", "mean network cost per served person", "relative cost proxy",
                     "Pareto front", "Hypervolume", "conditional value-at-risk"):
            self.assertIn(term, en)
        self.assertEqual(data["en"]["yontem.paretiz_yontem_kilavuzu"], "PARETİZ · Methodology Manual")
        for key in keys:
            self.assertEqual(turkish_words(data["en"][key]), [], f"{key}: Turkish word in the English text")
            # TeX keeps its delimiters so the local KaTeX copy can typeset it after the switch
            self.assertEqual(data["tr"][key].count("$$"), data["en"][key].count("$$"), key)
            self.assertEqual(data["tr"][key].count("\\("), data["en"][key].count("\\("), key)
        manual = (STATIC / "yontem.js").read_text(encoding="utf-8")
        body = manual[manual.index("function localize()"):]
        self.assertLess(body.index("ui.applyStatic();"), body.index("renderMath();"), "language first, then KaTeX")
        self.assertIn('src="vendor/katex-0.16.9/contrib/auto-render.min.js"', html)
        self.assertNotRegex(html, r'(src|href)="https?://')

    def test_english_missing_value_and_map_screen_terms(self):
        en = table()["en"]
        self.assertEqual(en["common.no_data"], "No data")
        self.assertEqual(en["app.veri_yok"], "No data")
        self.assertEqual(en["main.u_acik_kirilgan_talep"], "U (unmet vulnerability-weighted demand)")
        self.assertEqual(en["main.q_bagil_maliyet_vekili"], "Q (relative cost proxy)")
        for key, text in en.items():
            if key.startswith(("main.", "app.", "tw.", "layer", "ui.", "yontem.")):
                self.assertEqual(turkish_words(text), [], f"{key}: {text}")


@unittest.skipUnless(HAVE_CLIENT, "FastAPI not installed")
class MethodologyServedTests(unittest.TestCase):
    def test_manual_and_table_are_served_under_the_csp(self):
        client = TestClient(create_app())
        page = client.get("/yontem.html")
        self.assertEqual(page.status_code, 200)
        self.assertIn("script-src 'self'", page.headers["content-security-policy"])
        self.assertIn('data-i18n="yontem.eq.stage3"', page.text)
        self.assertEqual(client.get("/yontem.js").status_code, 200)


class ImplementationInstrumentTests(unittest.TestCase):
    def test_contract_instruments_are_carried_and_never_guessed(self):
        from test_final_runs import native_fixture

        raw = native_fixture()
        raw["pareto_solutions"][1]["selected_instruments"] = ["duzenleme_ortakligi_md18", "kamu_tasinmazi_tahsis"]
        view = normalize_contract(raw)
        self.assertEqual(validate_contract(view), [])
        picks = view["pareto_front"]["solutions"][1]["selected_interventions"]
        self.assertEqual([p["implementation_instrument"] for p in picks], ["duzenleme_ortakligi_md18", "kamu_tasinmazi_tahsis"])
        raw["pareto_solutions"][1]["selected_instruments"] = ["duzenleme_ortakligi_md18"]  # misaligned → not trusted
        self.assertEqual([p["implementation_instrument"] for p in normalize_contract(raw)["pareto_front"]["solutions"][1]["selected_interventions"]], [None, None])
        raw["pareto_solutions"][1]["selected_instruments"] = ["legal_decision", None]  # unknown class → None
        self.assertEqual([p["implementation_instrument"] for p in normalize_contract(raw)["pareto_front"]["solutions"][1]["selected_interventions"]], [None, None])
        del raw["pareto_solutions"][1]["selected_instruments"]
        self.assertEqual([p["implementation_instrument"] for p in normalize_contract(raw)["pareto_front"]["solutions"][1]["selected_interventions"]], [None, None])

    def test_instrument_source_precedence_and_rule_code(self):
        rule = "R4 mixed ownership, or mostly unparcelled land without public evidence (3194 md.18 DOP)"
        row = RunExplorer._instrument("duzenleme_ortakligi_md18", "duzenleme_ortakligi_md18", rule)
        self.assertEqual((row["implementation_instrument"], row["implementation_instrument_source"], row["implementation_instrument_rule_code"]),
                         ("duzenleme_ortakligi_md18", "result_contract", "R4"))
        self.assertEqual(row["implementation_instrument_tr"], "3194 md.18 DOP (md.13 sırasında ilk yol)")
        row = RunExplorer._instrument(None, "kamu_tasinmazi_tahsis", "R2 ownership_class == public_evidence")
        self.assertEqual((row["implementation_instrument"], row["implementation_instrument_source"]), ("kamu_tasinmazi_tahsis", "tf_candidates"))
        row = RunExplorer._instrument("plan_degisikligi_gerekli", "kamu_tasinmazi_tahsis", "R2 ownership_class == public_evidence")
        self.assertIsNone(row["implementation_instrument_rule"], "a table rule explaining a different class is not attached")
        row = RunExplorer._instrument(None, None, None)
        self.assertIsNone(row["implementation_instrument"])
        self.assertEqual(row["implementation_instrument_note_key"], "instr.note")

    def test_four_classes_have_tr_and_en_labels_and_a_legal_disclaimer(self):
        data = table()
        self.assertEqual({data["tr"][f"instr.{c}"] for c in IMPLEMENTATION_INSTRUMENTS},
                         # Ek L erratum (data contract v2 §2.4): 3194 md.13 order -- md.18 DOP first, md.10 last resort;
                         # public land under md.11 / md.13-b; codes unchanged
                         {"plan değişikliği gerekli", "kamu taşınmazından karşılama (3194 md.11 / md.13-b)",
                          "3194 md.10 imar programı + kamulaştırma (md.13 sırasında son yol)", "3194 md.18 DOP (md.13 sırasında ilk yol)"})
        self.assertIn("hukuki tespit değildir", data["tr"]["instr.note"])
        self.assertIn("not a legal determination", data["en"]["instr.note"])
        from engine.scorecard import claim_boundary

        self.assertTrue(any("hukuki tespit değildir" in line for line in claim_boundary("tr")))
        self.assertTrue(any("not a legal determination" in line for line in claim_boundary("en")))

    def test_explorer_shows_the_instrument_column_and_note(self):
        px = (STATIC / "pareto-explorer.js").read_text(encoding="utf-8")
        self.assertIn('ui.th("sc.col.instrument")', px)
        self.assertIn('ui.th("instr.note")', px)
        self.assertIn("data-instrument=", px)


@unittest.skipUnless(HAVE_CLIENT and real_run_dirs(), "no paretiz_core run or FastAPI on this machine")
class RealRunLanguageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.published = Path(cls.tmp.name) / "published"
        cls.run_ids = []
        for run_dir in real_run_dirs():
            publish.publish_run(run_dir, cls.published)
            cls.run_ids.append(json.loads((run_dir / "result_contract.json").read_text(encoding="utf-8"))["run_id"])
        cls.env = mock.patch.dict(os.environ, {"PARETIZ_PUBLISHED_DIR": str(cls.published)})
        cls.env.start()
        cls.client = TestClient(create_app())
        best = None
        for run_id in cls.run_ids:
            front = cls.client.get(f"/api/v1/final-runs/{run_id}/front").json()
            solution = max(front["solutions"], key=lambda s: len(s["ids"]))
            if best is None or len(solution["ids"]) > best[2]:
                best = (run_id, solution["id"], len(solution["ids"]))
        cls.run_id, cls.solution_id, _ = best

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.tmp.cleanup()

    def test_portfolio_carries_the_run_instrument(self):
        p = self.client.get(f"/api/v1/final-runs/{self.run_id}/portfolios/{self.solution_id}").json()
        self.assertTrue(p["interventions"])
        self.assertEqual(p["instrument_note_key"], "instr.note")
        for row in p["interventions"]:
            self.assertIn("implementation_instrument", row)
            value = row["implementation_instrument"]
            self.assertIn(value, set(IMPLEMENTATION_INSTRUMENTS) | {None})
            if value is not None:
                self.assertIn(row["implementation_instrument_source"], {"result_contract", "tf_candidates"})
        self.assertTrue(any(row["implementation_instrument"] for row in p["interventions"]), "validation runs report selected_instruments")
        self.assertTrue(all(o.get("label_key") for o in p["objectives"]))

    def _pdf(self, lang):
        response = self.client.get(f"/api/v1/final-runs/{self.run_id}/portfolios/{self.solution_id}/scorecard.pdf?lang={lang}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-language"], lang)
        return response.content

    def _text(self, body):
        reader = pypdf.PdfReader(io.BytesIO(body))
        return reader, " ".join((page.extract_text() or "") for page in reader.pages).replace("\n", " ")

    def test_scorecard_has_summary_page_plus_detail_pages_in_both_languages(self):
        for lang in ("tr", "en"):
            body = self._pdf(lang)
            self.assertGreaterEqual(len(re.findall(rb"/Type\s*/Page[^s]", body)), 2, lang)

    @unittest.skipIf(pypdf is None, "pypdf not installed")
    def test_scorecard_text_in_turkish_and_english(self):
        reader, tr = self._text(self._pdf("tr"))
        self.assertIn("Portföy Karnesi", reader.metadata.title)
        for phrase in ("Uygulama aracı", "hukuki tespit değildir", "Müdahaleler", f"Sayfa 2 / {len(reader.pages)}"):
            self.assertIn(phrase, tr)
        reader, en = self._text(self._pdf("en"))
        self.assertIn("Portfolio Scorecard", reader.metadata.title)
        for phrase in ("Implementation instrument", "not a legal determination", "unmet vulnerability-weighted demand",
                       "Scientific claim boundary", "NOT A FINAL RESULT", f"Page 2 / {len(reader.pages)}"):
            self.assertIn(phrase, en)
        self.assertNotIn("Müdahaleler", en)

    def test_long_intervention_list_flows_over_pages_at_readable_size(self):
        """Layout stress only: the real portfolio's rows are repeated (no value is invented or shown as a result).

        Page 1 stays a one-page summary; the intervention table is no longer shrunk onto a single page (a 98-row
        table printed at 1.9 pt), so a long list takes more pages and the footer shows the real total."""
        from engine.scorecard import build_portfolio_scorecard

        p = self.client.get(f"/api/v1/final-runs/{self.run_id}/portfolios/{self.solution_id}").json()
        front = self.client.get(f"/api/v1/final-runs/{self.run_id}/front").json()
        p["interventions"] = (p["interventions"] * 150)[:150]
        run = self.client.get(f"/api/v1/final-runs/{self.run_id}").json()
        for lang in ("tr", "en"):
            body = build_portfolio_scorecard(p, front, None, run["contract"]["provenance"], lang=lang)
            n = len(re.findall(rb"/Type\s*/Page[^s]", body))
            self.assertGreater(n, 2, lang)
            if pypdf is not None:
                _, text = self._text(body)
                self.assertIn(("Sayfa" if lang == "tr" else "Page") + f" {n} / {n}", text)

    def test_unknown_language_is_rejected(self):
        response = self.client.get(f"/api/v1/final-runs/{self.run_id}/portfolios/{self.solution_id}/scorecard.pdf?lang=de")
        self.assertEqual(response.status_code, 422)

    def test_page_and_string_table_are_served_under_the_csp(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn('id="langToggle"', page.text)
        strings = self.client.get("/i18n.json")
        self.assertEqual(strings.status_code, 200)
        self.assertIn("script-src 'self'", strings.headers["content-security-policy"])
        self.assertEqual(set(strings.json()["en"]), set(table()["tr"]))

    def test_readiness_and_gates_carry_keys_for_english(self):
        detail = self.client.get(f"/api/v1/final-runs/{self.run_id}").json()
        self.assertEqual(detail["readiness"]["label_key"], "ready.not_final")
        self.assertEqual(len(detail["readiness"]["gates"]), len(REQUIRED_GATES))
        self.assertTrue(detail["readiness"]["reason_items"])
        self.assertEqual(detail["provenance"]["assumption_keys"], ["prov.assumption.cost_proxy"])
        en = [i18n.t("en", f"gate.{g['gate']}") for g in detail["readiness"]["gates"]]
        self.assertIn("Dominance-clean merged Pareto front", en)


if __name__ == "__main__":
    unittest.main()
