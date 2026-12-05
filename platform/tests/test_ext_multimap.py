"""Static contracts for the Çoklu Harita / Multi-map extension (static/ext/multimap.js, frontend only)."""

from pathlib import Path
import re
import shutil
import subprocess
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
STATIC = PLATFORM / "static"
JS = STATIC / "ext" / "multimap.js"
CSS = STATIC / "ext" / "multimap.css"
INDEX = STATIC / "index.html"


def _string_tables(src: str) -> dict[str, set[str]]:
    """Keys of the tr / en tables passed to ext.strings({...})."""
    start = src.index("ext.strings(")
    block = src[start:src.index("\n  });", start)]
    en_at = block.index("\n    en: {")
    keys = re.compile(r'"(multimap\.[^"]+)"\s*:')
    return {"tr": set(keys.findall(block[:en_at])), "en": set(keys.findall(block[en_at:]))}


class MultimapStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = JS.read_text(encoding="utf-8")
        cls.css = CSS.read_text(encoding="utf-8")
        cls.index = INDEX.read_text(encoding="utf-8")

    def test_files_exist(self):
        self.assertTrue(JS.is_file())
        self.assertTrue(CSS.is_file())

    def test_index_includes_once(self):
        self.assertEqual(len(re.findall(r'<link rel="stylesheet" href="ext/multimap\.css\?v=[^"]+">', self.index)), 1)
        self.assertEqual(len(re.findall(r'<script src="ext/multimap\.js\?v=[^"]+"></script>', self.index)), 1)
        # after ext-core (it needs PARETIZ.ext)
        self.assertGreater(self.index.index("ext/multimap.js"), self.index.index("ext/ext-core.js"))
        self.assertGreater(self.index.index("ext/multimap.css"), self.index.index("ext/ext-core.css"))

    def test_no_external_urls(self):
        for name, text in (("js", self.js), ("css", self.css)):
            self.assertIsNone(re.search(r"https?://|//cdn|@import", text), f"external reference in multimap.{name}")

    def test_strings_complete(self):
        tables = _string_tables(self.js)
        self.assertEqual(tables["tr"], tables["en"], "tr and en tables differ")
        used = set(re.findall(r'\bt\("(multimap\.[^"]+)"', self.js))
        self.assertTrue(used)
        missing = sorted(used - tables["tr"])
        self.assertEqual(missing, [], f"keys used but not defined: {missing}")
        # template-built keys
        for prefix, values in (("multimap.bm.", ["local", "positron", "dark", "osm", "satellite", "topo"]),
                               ("multimap.kind_", ["none", "mahalle", "h3", "freq", "portfolio"]),
                               ("multimap.kind.", ["create", "upgrade", "protect", "connect", "other"]),
                               ("multimap.tpl_", ["before_after", "scenarios", "matrix"])):
            for v in values:
                self.assertIn(prefix + v, tables["tr"])
                self.assertIn(prefix + v, tables["en"])

    def test_no_ai_wording_or_preference_labels(self):
        low = self.js.lower()
        for word in ("yapay zek", "artificial intelligence", " ai ", "agent", "ajan", "optimal", "en iyi", "önerilen", "recommended"):
            self.assertNotIn(word, low, word)

    def test_node_check(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node yok")
        res = subprocess.run([node, "--check", str(JS)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_map_lifecycle(self):
        created = len(re.findall(r"new\s+(?:window\.)?maplibregl\.Map\(", self.js))
        self.assertGreaterEqual(created, 1)
        destroy = self.js[self.js.index("function destroyMap("):]
        destroy = destroy[:destroy.index("\n  }\n")]
        self.assertGreaterEqual(len(re.findall(r"\bm\.remove\(\)", destroy)), created, "every map needs a remove() path")
        self.assertIn("p.map = null", destroy)
        self.assertIn("preserveDrawingBuffer: true", self.js)
        # close() tears every map down; layout changes free maps of hidden panels
        close_body = self.js[self.js.index("function close()"):]
        close_body = close_body[:close_body.index("\n  }\n")]
        self.assertIn("destroyAllMaps()", close_body)
        self.assertIn("MAX_PANELS = 8", self.js)

    def test_registered_and_escaped(self):
        self.assertIn('ext.register({ id: "multimap"', self.js)
        self.assertIn('ext.on("portfolio"', self.js)
        self.assertIn("localStorage", self.js)
        self.assertRegex(self.js, r"try \{[^}]*localStorage")
        self.assertIn("ext.esc", self.js)

    def test_theme_tokens(self):
        self.assertIn("var(--panel", self.css)
        self.assertIn("var(--ink", self.css)
        self.assertIn("@media (max-width: 699px)", self.css)


if __name__ == "__main__":
    unittest.main()
