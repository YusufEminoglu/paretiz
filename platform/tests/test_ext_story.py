"""Static contracts for the Hikâye Haritası / Story Map extension (static/ext/story.js, frontend only)."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
STATIC = PLATFORM / "static"
JS = STATIC / "ext" / "story.js"
CSS = STATIC / "ext" / "story.css"
INDEX = STATIC / "index.html"
NODE = shutil.which("node")


def _string_tables(src: str) -> dict[str, set[str]]:
    """Keys of the tr / en tables passed to ext.strings({...})."""
    start = src.index("ext.strings(")
    block = src[start:src.index("\n  });", start)]
    en_at = block.index("\n    en: {")
    keys = re.compile(r'"(story\.[^"]+)"\s*:')
    return {"tr": set(keys.findall(block[:en_at])), "en": set(keys.findall(block[en_at:]))}


class StoryStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = JS.read_text(encoding="utf-8")
        cls.css = CSS.read_text(encoding="utf-8")
        cls.index = INDEX.read_text(encoding="utf-8")

    def test_files_exist(self):
        self.assertTrue(JS.is_file())
        self.assertTrue(CSS.is_file())

    def test_index_includes_once(self):
        self.assertEqual(len(re.findall(r'<link rel="stylesheet" href="ext/story\.css\?v=[^"]+">', self.index)), 1)
        self.assertEqual(len(re.findall(r'<script src="ext/story\.js\?v=[^"]+"></script>', self.index)), 1)
        self.assertGreater(self.index.index("ext/story.js"), self.index.index("ext/ext-core.js"))
        self.assertGreater(self.index.index("ext/story.css"), self.index.index("ext/ext-core.css"))

    def test_no_external_urls(self):
        for name, text in (("js", self.js), ("css", self.css)):
            self.assertIsNone(re.search(r"https?://|//cdn|@import", text), f"external reference in story.{name}")

    def test_strings_complete(self):
        tables = _string_tables(self.js)
        self.assertEqual(tables["tr"], tables["en"], "tr and en tables differ")
        used = set(re.findall(r'\bt\("(story\.[^"]+)"', self.js))
        self.assertTrue(used)
        missing = sorted(used - tables["tr"])
        self.assertEqual(missing, [], f"keys used but not defined: {missing}")
        # keys built from templates
        for prefix in ("story.kind.", "story.kind_lc."):
            for kind in ("create", "upgrade", "protect", "connect", "other"):
                self.assertIn(prefix + kind, tables["tr"])
                self.assertIn(prefix + kind, tables["en"])
        for key in ("story.order_text_district", "story.order_text_phasing", "story.s.base", "story.s.base_noarea"):
            self.assertIn(key, tables["tr"])

    def test_no_ai_wording_or_preference_labels(self):
        low = self.js.lower()
        for word in ("yapay zek", "artificial intelligence", " ai ", "ajan", "optimal", "en iyi", "önerilen", "recommended", " best"):
            self.assertNotIn(word, low, word)

    def test_feature_hooks(self):
        js = self.js
        self.assertIn('ext.register({\n    id: "story"', js)
        self.assertIn('ext.on("portfolio"', js)
        self.assertIn('ext.on("phasing-order"', js)
        self.assertIn("ext.esc", js)
        self.assertIn("prefers-reduced-motion", js)
        self.assertIn("captureStream", js)
        self.assertIn("MediaRecorder", js)
        self.assertIn("video/webm;codecs=vp9", js)
        self.assertIn("video/webm;codecs=vp8", js)
        self.assertIn("tool3dBuildings", js)
        self.assertIn("setPresent", js)
        self.assertIn("/api/v1/ext/sites/candidates/", js)
        self.assertIn("/portfolios/", js)
        # cleanup: layers removed, 3D state and camera restored on close
        end = js[js.index("function endTour("):]
        end = end[:end.index("\n  }\n")]
        for needle in ("removeByPrefix(SRC)", "restore3D()", "S.saved = null", "easeTo"):
            self.assertIn(needle, end)
        self.assertIn('id === "story" && S.tour) endTour()', js)

    def test_theme_tokens_and_narrow(self):
        self.assertIn("var(--panel", self.css)
        self.assertIn("var(--ink", self.css)
        self.assertIn("var(--glass", self.css)
        self.assertIn("@media (max-width: 720px)", self.css)
        self.assertIn("prefers-reduced-motion", self.css)

    @unittest.skipUnless(NODE, "node yok")
    def test_node_check(self):
        res = subprocess.run([NODE, "--check", str(JS)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)

    @unittest.skipUnless(NODE, "node yok")
    def test_tour_order_in_vm(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const code = fs.readFileSync(process.argv[1], "utf8");
const sandbox = { window: { PARETIZ: null }, Math, Number, Array, Object, String, Boolean, JSON, Map, Set, Date, console };
vm.runInNewContext(code, sandbox, { filename: "story.js" });
const order = sandbox.window.PARETIZ_STORY_ORDER;
if (typeof order !== "function") throw new Error("PARETIZ_STORY_ORDER not exposed");
const items = [
  { id: "CRE00010", ilce: "KONAK", lon: 27.14, lat: 38.41 },
  { id: "CRE00011", ilce: "BUCA", lon: 27.20, lat: 38.38 },
  { id: "UPG00001", ilce: "CIGLI", lon: 27.06, lat: 38.55 },
  { id: "CRE00012", ilce: "BUCA", lon: 27.15, lat: 38.39 },
  { id: "CRE00013", ilce: null, lon: 27.00, lat: 38.40 },
  { id: "CRE00014", ilce: "BORNOVA", lon: 27.22, lat: 38.46 },
  { id: "CRE00015", ilce: "KONAK", lon: null, lat: null },
  { id: "UPG00002", ilce: "KONAK", lon: 27.10, lat: 38.42 }
];
const input = JSON.stringify(items);
const district = order(items).map(x => x.id);
const phasing = order(items, { mode: "phasing", order: ["CRE00014", "UPG00002", "NOT_IN_LIST", "CRE00011"] }).map(x => x.id);
const emptyPhasing = order(items, { mode: "phasing", order: [] }).map(x => x.id);
const ids = order.phasingIds({ phases: [{ candidate_ids: ["A1", "B2"] }, { candidate_ids: ["C3"] }] });
const ids2 = order.phasingIds({ order: [{ candidate_id: "X" }, "Y"] });
const bb = order.bbox({ type: "Polygon", coordinates: [[[27.1, 38.4], [27.2, 38.4], [27.2, 38.5], [27.1, 38.4]]] });
process.stdout.write(JSON.stringify({ district, phasing, emptyPhasing, ids, ids2, bb, untouched: JSON.stringify(items) === input }));
"""
        proc = subprocess.run([NODE, "-e", script, str(JS)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        # Turkish collation: Bornova < Buca < Çiğli < Konak; west→east inside a district; no-position last; no district last.
        expected = ["CRE00014", "CRE00012", "CRE00011", "UPG00001", "UPG00002", "CRE00010", "CRE00015", "CRE00013"]
        self.assertEqual(out["district"], expected)
        self.assertEqual(out["phasing"][:3], ["CRE00014", "UPG00002", "CRE00011"])
        self.assertEqual(out["phasing"][3:], [i for i in expected if i not in ("CRE00014", "UPG00002", "CRE00011")])
        self.assertEqual(out["emptyPhasing"], expected)
        self.assertEqual(out["ids"], ["A1", "B2", "C3"])
        self.assertEqual(out["ids2"], ["X", "Y"])
        self.assertEqual(out["bb"], [27.1, 38.4, 27.2, 38.5])
        self.assertTrue(out["untouched"], "ordering must not mutate the input list")


if __name__ == "__main__":
    unittest.main()
