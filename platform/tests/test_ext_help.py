"""Static, i18n, tool-coverage, KaTeX-laziness, manual and Node checks for static/ext/help.*."""

from pathlib import Path
import re
import shutil
import subprocess
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
STATIC = PLATFORM / "static"
EXT_DIR = STATIC / "ext"
HELP_JS = EXT_DIR / "help.js"
HELP_CSS = EXT_DIR / "help.css"
INDEX_HTML = STATIC / "index.html"
MANUAL_MD = PLATFORM / "docs" / "MEKANSAL_ARACLAR_KILAVUZU.md"
NODE = shutil.which("node")

REQUIRED_TOOL_IDS = {
    "decide", "robust", "equity", "standards", "phasing", "multimap", "story", "dossier",
    "whatif", "disrupt", "shade", "coolwalk", "atlas", "measure", "importer", "notes", "cockpit", "help",
    "feasible", "bundle", "crowding",
    "budget", "flows", "site3d", "front3d",
    "deck", "offline", "evidence", "catalog",
    "scenario", "districts", "monitor", "plotsheet",
}
REQUIRED_METHOD_IDS = {
    "asf", "dirichlet", "jaccard", "gini", "theil", "atkinson", "ci",
    "selshare", "dijkstra", "standards", "solar", "coolwalk", "geodesic",
    "attainment",
}


def _parse_registered_tool_ids() -> set[str]:
    """Parse every tool id passed to PARETIZ.ext.register({...}) in static/ext/*.js."""
    found: set[str] = set()
    for path in sorted(EXT_DIR.glob("*.js")):
        if path.name == "ext-core.js":
            continue
        src = path.read_text(encoding="utf-8")
        id_match = re.search(r'\bconst\s+ID\s*=\s*"([^"]+)"', src)
        const_id = id_match.group(1) if id_match else None
        for m in re.finditer(r'\bregister\s*\(\s*\{([^}]+)\}', src, re.S):
            block = m.group(1)
            lit = re.search(r'\bid\s*:\s*"([^"]+)"', block)
            if lit:
                found.add(lit.group(1))
            elif re.search(r'\bid\s*:\s*ID\b', block) and const_id:
                found.add(const_id)
    return found


def _parse_strings_block(src: str, lang: str) -> dict[str, str]:
    block = re.search(r"ext\.strings\(\{(.*?)\n  \}\);", src, re.S)
    assert block, "ext.strings block missing"
    lang_block = re.search(rf"\b{lang}:\s*\{{(.*?)\n    \}}", block.group(1), re.S)
    assert lang_block, f"{lang} strings block missing"
    return dict(re.findall(r'"(help\.[\w.]+)":\s*"((?:[^"\\]|\\.)*)"', lang_block.group(1)))


class HelpFilesAndIndexTests(unittest.TestCase):
    def test_files_exist(self):
        self.assertTrue(HELP_JS.is_file(), "static/ext/help.js missing")
        self.assertTrue(HELP_CSS.is_file(), "static/ext/help.css missing")
        self.assertTrue(MANUAL_MD.is_file(), "docs/MEKANSAL_ARACLAR_KILAVUZU.md missing")
        self.assertTrue(Path(__file__).is_file())

    def test_index_html_includes_help_assets_once_and_at_end(self):
        html = INDEX_HTML.read_text(encoding="utf-8")
        css_refs = re.findall(r'href="ext/help\.css[^"]*"', html)
        js_refs = re.findall(r'src="ext/help\.js[^"]*"', html)
        self.assertEqual(css_refs, ['href="ext/help.css?v=20261205c"'])
        self.assertEqual(js_refs, ['src="ext/help.js?v=20261205c"'])
        self.assertLess(html.find('href="ext/cockpit.css'), html.find('href="ext/help.css'))
        self.assertLess(html.find('src="ext/cockpit.js'), html.find('src="ext/help.js'))


class HelpCoverageAndStringsTests(unittest.TestCase):
    def test_tr_en_string_table_parity(self):
        src = HELP_JS.read_text(encoding="utf-8")
        tr = _parse_strings_block(src, "tr")
        en = _parse_strings_block(src, "en")
        self.assertEqual(set(tr), set(en))
        self.assertGreaterEqual(len(tr), 20)
        for key in tr:
            self.assertEqual(
                sorted(re.findall(r"\{(\w+)\}", tr[key])),
                sorted(re.findall(r"\{(\w+)\}", en[key])),
                f"placeholder mismatch for {key}",
            )

    def test_no_external_urls_or_ai_wording(self):
        for path in (HELP_JS, HELP_CSS):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"https?://", path.name)
            self.assertNotIn("@import", text, path.name)
            self.assertNotRegex(text, r"\beval\(|new Function\(|\balert\(|\bconfirm\(|\bprompt\(", path.name)
            self.assertNotRegex(text.lower(), r"yapay zek|\bai\b|agent|ajan", path.name)
        src = HELP_JS.read_text(encoding="utf-8")
        self.assertIn('ext.on("tool-open"', src)
        self.assertIn("ext.esc", src)

    def test_katex_local_vendor_paths_only(self):
        src = HELP_JS.read_text(encoding="utf-8")
        for rel in (
            "vendor/katex-0.16.9/katex.min.css",
            "vendor/katex-0.16.9/katex.min.js",
            "vendor/katex-0.16.9/contrib/auto-render.min.js",
        ):
            self.assertIn(rel, src)
            self.assertTrue((STATIC / rel).is_file(), f"missing vendored asset {rel}")
        # KaTeX assets are referenced inside ensureKatex(), not loaded at top level
        self.assertLess(src.find("function ensureKatex"), src.find("loadStylesheet(KATEX_CSS)"))


class ManualDocTests(unittest.TestCase):
    def test_manual_contains_hub_intro_and_new_tool_sections(self):
        md = MANUAL_MD.read_text(encoding="utf-8")
        for needle in (
            "Karar ve portföy",
            "Senaryo ve etki",
            "Mekânsal analiz",
            "CBS araçları",
            "adım çipleri",
            "## Karar Odası",
            "## Sağlamlık Atlası",
            "## Hakkaniyet Etkisi",
            "## Yeşil Alan Standartları",
            "## Etaplama",
            "## Çoklu Harita",
            "## Hikâye Haritası",
            "## Karar Dosyası",
            "## Hızlı Etki: Yeni Park",
            "## Ağ Kesintisi",
            "## Bileşik Senaryo",
            "## Gölge ve Güneş",
            "## Serin Yürüyüş",
            "## Mahalle Karnesi ve Atlas",
            "## Ölçüm ve Çizim",
            "## Veri İçe Aktar",
            "## Plan Notları ve Katılım",
            "## Karar Panosu",
            "## Uygulanabilirlik",
            "## Park Kapasite Baskısı",
            "## Müdahale Föyleri",
            "## Teslim Paketi",
            "## Bütçe–Kazanç Eğrisi",
            "## Tahsis Akışları",
            "## 3B Pareto Cephesi",
            "## 3B Alan Görünümü",
            "## Sunum Destesi",
            "## Çevrimdışı Pano",
            "## Kanıt Gezgini",
            "## İlçe Karşılaştırma",
            "## Veri Kataloğu",
            "## Uygulama İzleme",
            "Benzer portföyler",
            "Taban modeller",
            "## Yardım ve Yöntem Kartları",
            "## Geliştirici notu",
        ):
            self.assertIn(needle, md)
        # New sections must not use bold run-in labels
        new_part = md[md.index("## Karar Odası"):md.index("## Geliştirici notu")]
        self.assertNotRegex(new_part, r"(?m)^-\s+\*\*[^*]+[:.]\*\*")
        self.assertNotRegex(md.lower(), r"yapay zek|\bai\b|agent|ajan")


class HelpChipNonIntrusiveTests(unittest.TestCase):
    """The tool chip must stay under every panel (z 40+) and never be raised above them."""

    def test_chip_sits_below_panels(self):
        css = HELP_CSS.read_text(encoding="utf-8")
        block = re.search(r"\.help-float-chip\s*\{([^}]*)\}", css).group(1)
        z = int(re.search(r"z-index:\s*(\d+)", block).group(1))
        self.assertLess(z, 40)
        self.assertIn("bottom:", block)
        self.assertNotIn("!important", css[css.index("@media (max-width: 720px)"):])

    def test_chip_auto_hides_and_panel_not_raised(self):
        js = HELP_JS.read_text(encoding="utf-8")
        self.assertIn("CHIP_MS = 6000", js)
        self.assertIn("chipOverlapsPanel", js)
        self.assertNotRegex(js, r"zIndex\s*=\s*\"\d{3,}\"")


@unittest.skipIf(NODE is None, "node executable unavailable")
class HelpNodeRuntimeTests(unittest.TestCase):
    def test_node_check(self):
        result = subprocess.run([NODE, "--check", str(HELP_JS)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_every_registered_tool_and_method_card_via_vm(self):
        registered_ids = sorted(_parse_registered_tool_ids())
        self.assertTrue(REQUIRED_TOOL_IDS.issubset(set(registered_ids)),
                        f"Missing tool ids from parsed register(): {REQUIRED_TOOL_IDS - set(registered_ids)}")

        script = r"""
const fs = require("fs");
const vm = require("vm");
const helpCode = fs.readFileSync(process.argv[1], "utf8");
const registeredIds = JSON.parse(process.argv[2]);

const appended = [];
const listeners = new Map();
const makeEl = (tag) => ({
  tagName: tag.toUpperCase(),
  style: {},
  dataset: {},
  hidden: false,
  className: "",
  attributes: {},
  children: [],
  _listeners: {},
  setAttribute(k, v) { this.attributes[k] = String(v); },
  getAttribute(k) { return this.attributes[k]; },
  addEventListener(ev, fn) { (this._listeners[ev] = this._listeners[ev] || []).push(fn); },
  appendChild(c) { this.children.push(c); return c; },
  querySelector() { return makeEl("div"); },
  querySelectorAll() { return []; },
  scrollIntoView() {},
  focus() {},
  getBoundingClientRect() { return { left: 100, top: 64, right: 500, bottom: 400 }; },
  classList: { add(){}, remove(){}, toggle(){}, contains(){ return false; } }
});

const strings = { tr: {}, en: {} };
let regDef = null;
const panelObj = {
  el: makeEl("section"),
  body: makeEl("div"),
  show() { this.el.hidden = false; },
  hide() { this.el.hidden = true; },
  setProvenance() {}
};

const sandbox = {
  CSS: { escape: s => String(s) },
  requestAnimationFrame: fn => fn(),
  window: {
    innerWidth: 1280,
    addEventListener() {},
    PARETIZ: {
      ext: {
        t: (k) => strings.tr[k] || k,
        esc: (s) => String(s),
        lang: () => "tr",
        strings: (tbl) => { Object.assign(strings.tr, tbl.tr || {}); Object.assign(strings.en, tbl.en || {}); },
        on: (ev, fn) => { if (!listeners.has(ev)) listeners.set(ev, []); listeners.get(ev).push(fn); },
        emit: (ev, d) => { (listeners.get(ev) || []).forEach(fn => fn(d)); },
        panel: () => panelObj,
        register: (def) => { regDef = def; },
        open: () => {},
        listTools: () => registeredIds.map(id => ({ id, title: id, subtitle: "", icon: "◆", keywords: [] }))
      }
    }
  },
  document: {
    head: { appendChild(el) { appended.push(el); if (typeof el.onload === "function") el.onload(); } },
    body: makeEl("body"),
    createElement: (tag) => makeEl(tag),
    getElementById: (id) => (id === "scene" ? sandbox.document.body : makeEl("div")),
    querySelector: () => null,
    querySelectorAll: () => []
  },
  setTimeout: (f, ms) => { const h = setTimeout(f, ms); if (h && h.unref) h.unref(); return h; }, clearTimeout, console, Math, Array, Object, String, Boolean, Number, JSON, Map, Set, Promise
};
sandbox.window.window = sandbox.window;
sandbox.window.document = sandbox.document;
vm.runInNewContext(helpCode, sandbox, { filename: "help.js" });

const loadedBeforeOpen = appended.length;
// Simulate tool-open event for another tool
sandbox.window.PARETIZ.ext.emit("tool-open", "decide");
const chipShownAfterToolOpen = sandbox.document.body.children.length > 0 && !sandbox.document.body.children[0].hidden;

// Now open help panel -> should trigger lazy KaTeX asset loading
regDef.open({ tab: "methods" });
setTimeout(() => {
  const appendedHrefs = appended.map(el => el.href || el.src).filter(Boolean);
  const helpApi = sandbox.window.PARETIZ.help;
  const guides = helpApi.guides();
  const methods = helpApi.methods();
  console.log(JSON.stringify({
    regId: regDef && regDef.id,
    loadedBeforeOpen,
    chipShownAfterToolOpen,
    appendedHrefs,
    guideIds: Object.keys(guides),
    guides,
    methodIds: methods.map(m => m.id),
    methods
  }));
}, 10);
"""
        import json
        res = subprocess.run(
            [NODE, "-e", script, str(HELP_JS), json.dumps(registered_ids)],
            capture_output=True, text=True, check=True,
        )
        out = json.loads(res.stdout)
        self.assertEqual(out["regId"], "help")
        self.assertEqual(out["loadedBeforeOpen"], 0, "KaTeX must not load before help panel opens")
        self.assertTrue(out["chipShownAfterToolOpen"], "Floating chip should appear on tool-open")
        self.assertIn("vendor/katex-0.16.9/katex.min.css", out["appendedHrefs"])
        self.assertIn("vendor/katex-0.16.9/katex.min.js", out["appendedHrefs"])
        for href in out["appendedHrefs"]:
            self.assertTrue(href.startswith("vendor/katex-0.16.9/"), f"unexpected lazy asset: {href}")

        guide_ids = set(out["guideIds"])
        missing_guides = set(registered_ids) - guide_ids
        self.assertFalse(missing_guides, f"Missing help entries for registered tools: {sorted(missing_guides)}")

        for tid, entry in out["guides"].items():
            self.assertEqual(set(entry.keys()), {"tr", "en"}, tid)
            for lc in ("tr", "en"):
                sub = entry[lc]
                self.assertEqual(set(sub.keys()), {"answers", "steps", "data", "limits"}, f"{tid}.{lc}")
                self.assertTrue(sub["answers"].strip(), f"{tid}.{lc}.answers empty")
                self.assertTrue(3 <= len(sub["steps"]) <= 5, f"{tid}.{lc}.steps count={len(sub['steps'])}")
                self.assertTrue(sub["data"].strip(), f"{tid}.{lc}.data empty")
                self.assertGreaterEqual(len(sub["limits"]), 1, f"{tid}.{lc}.limits empty")

        method_ids = set(out["methodIds"])
        self.assertEqual(method_ids, REQUIRED_METHOD_IDS)
        for m in out["methods"]:
            self.assertTrue(m["formula"].strip(), m["id"])
            self.assertEqual(len(m["tr"]["symbols"]), len(m["en"]["symbols"]), m["id"])
            self.assertGreaterEqual(len(m["tr"]["symbols"]), 2, m["id"])
            self.assertTrue(m["tr"]["title"].strip() and m["en"]["title"].strip(), m["id"])
            self.assertTrue(m["tr"]["note"].strip() and m["en"]["note"].strip(), m["id"])


if __name__ == "__main__":
    unittest.main()
