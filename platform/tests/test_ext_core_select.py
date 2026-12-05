"""Searchable long selects in the extension core (static/ext/ext-core.js): static contract checks.

The browser behaviour (filter, Enter pick, focus hand-over, cleanup, 400 px, light/dark) is exercised by
Playwright; these checks keep the core's syntax, TR/EN strings and the non-invasive contract in place.
"""

from pathlib import Path
import re
import shutil
import subprocess
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
CORE_JS = PLATFORM / "static" / "ext" / "ext-core.js"
CORE_CSS = PLATFORM / "static" / "ext" / "ext-core.css"
SRC = CORE_JS.read_text(encoding="utf-8")


def _string_table(lang: str) -> dict[str, str]:
    block = re.search(r"const CORE_STRINGS = \{(.*?)\n  \};", SRC, re.S).group(1)
    part = re.search(rf"\n    {lang}: \{{(.*?)\n    \}}", block, re.S).group(1)
    return dict(re.findall(r'"([\w.]+)":\s*"((?:[^"\\]|\\.)*)"', part))


class CoreSyntaxTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_node_check(self):
        res = subprocess.run(["node", "--check", str(CORE_JS)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)


class StringParityTests(unittest.TestCase):
    def test_tr_en_same_keys(self):
        tr, en = _string_table("tr"), _string_table("en")
        self.assertEqual(set(tr), set(en))

    def test_search_strings_present_and_filled(self):
        tr, en = _string_table("tr"), _string_table("en")
        keys = {k for k in tr if k.startswith("ext.ss.")}
        self.assertGreaterEqual(keys, {"ext.ss.label", "ext.ss.placeholder", "ext.ss.count", "ext.ss.none", "ext.ss.more", "ext.ss.hint"})
        for k in keys:
            self.assertTrue(tr[k].strip() and en[k].strip(), k)
        self.assertIn("{n}", tr["ext.ss.count"])
        self.assertIn("{total}", en["ext.ss.count"])
        # every ext.ss.* key used in the code exists in both tables
        used = set(re.findall(r't\("(ext\.ss\.[\w.]+)"', SRC))
        self.assertTrue(used)
        self.assertLessEqual(used, set(tr))

    def test_no_ai_wording(self):
        text = " ".join(_string_table("tr").values()) + " " + " ".join(_string_table("en").values())
        self.assertNotRegex(text.lower(), r"\b(ai|yapay zek|llm|gpt|claude|agent)\b")


class ContractTests(unittest.TestCase):
    def test_threshold_scope_and_opt_out(self):
        self.assertRegex(SRC, r"SS_MIN = 150\b")
        self.assertIn("options.length > SS_MIN", SRC)
        self.assertIn('closest("[data-ext-plain]")', SRC)
        self.assertIn(".ext-panel", re.search(r"const SS_SCOPE = \"([^\"]+)\"", SRC).group(1))
        self.assertIn("!sel.multiple", SRC)

    def test_select_stays_source_of_truth(self):
        # a pick writes the select and fires the tool's own change handler
        self.assertIn("sel.value = it.value", SRC)
        self.assertIn('sel.dispatchEvent(new Event("change", { bubbles: true }))', SRC)
        # the box never submits the tool's form, never becomes the label's control
        self.assertIn('attachShadow({ mode: "open" })', SRC)
        self.assertIn("sel.before(host)", SRC)

    def test_observer_and_cleanup(self):
        self.assertIn("new MutationObserver", SRC)
        self.assertRegex(SRC, r"!sel\.isConnected .*ssDrop\(sel, rec\)")
        self.assertIn("rec.host.remove()", SRC)

    def test_keyboard_and_aria(self):
        for needle in ('role="combobox"', 'role="listbox"', "aria-activedescendant", "aria-expanded", "aria-controls",
                       '"ArrowDown"', '"Escape"', '"Enter"', 'aria-live="polite"'):
            self.assertIn(needle, SRC, needle)

    def test_public_api_unchanged(self):
        api = re.search(r"P\.ext = Object\.freeze\(\{(.*?)\}\);", SRC, re.S).group(1)
        names = {n.strip().split(":")[0] for n in api.replace("\n", " ").split(",") if n.strip()}
        expected = {"register", "open", "listTools", "on", "emit", "getMap", "whenMap", "isDrawing", "titleTR", "districtName",
                    "placeName", "setGeoJSON", "addLayerOnce", "removeByPrefix", "fitGeoJSON", "api", "panel", "chart",
                    "chartTheme", "isDark", "draw", "clearDraw", "toast", "download", "toCSV", "fmt", "breaks", "ramp", "t",
                    "esc", "lang", "strings", "isTypingTarget"}
        self.assertEqual(names, expected)

    def test_css_host_rule(self):
        css = CORE_CSS.read_text(encoding="utf-8")
        self.assertIn(".ext-ss-host", css)
        # inner styles use theme tokens, so light and dark both follow paretiz-theme.css
        inner = re.search(r"const SS_CSS = `(.*?)`;", SRC, re.S).group(1)
        for token in ("var(--panel3", "var(--ink", "var(--muted", "var(--teal"):
            self.assertIn(token, inner)


if __name__ == "__main__":
    unittest.main()
