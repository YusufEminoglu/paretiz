"""Static, i18n, and geodesic-math tests for the measure frontend extension."""
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
STATIC = PLATFORM / "static"
MEASURE_JS = STATIC / "ext" / "measure.js"
MEASURE_CSS = STATIC / "ext" / "measure.css"
INDEX_HTML = STATIC / "index.html"
NODE = shutil.which("node")

EARTH_R = 6371008.8


def py_ring_area(ring):
    total = 0.0
    for i in range(len(ring)):
        lon1, lat1 = ring[i]
        lon2, lat2 = ring[(i + 1) % len(ring)]
        total += math.radians(lon2 - lon1) * (
            2.0 + math.sin(math.radians(lat1)) + math.sin(math.radians(lat2))
        )
    return abs(total * EARTH_R * EARTH_R / 2.0)


def py_haversine(p1, p2):
    lon1, lat1 = p1
    lon2, lat2 = p2
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2.0) ** 2
    )
    return 2.0 * EARTH_R * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


class MeasureFilesAndIndexTests(unittest.TestCase):
    def test_files_exist(self):
        self.assertTrue(MEASURE_JS.is_file(), "static/ext/measure.js missing")
        self.assertTrue(MEASURE_CSS.is_file(), "static/ext/measure.css missing")
        self.assertTrue(Path(__file__).is_file())

    def test_index_html_includes_assets_once(self):
        html = INDEX_HTML.read_text(encoding="utf-8")
        css_refs = re.findall(r'href="ext/measure\.css[^"]*"', html)
        js_refs = re.findall(r'src="ext/measure\.js[^"]*"', html)
        self.assertEqual(len(css_refs), 1, f"expected 1 measure.css link, found {css_refs}")
        self.assertEqual(len(js_refs), 1, f"expected 1 measure.js script, found {js_refs}")

    def test_no_external_urls_or_unsafe_calls(self):
        for path in (MEASURE_JS, MEASURE_CSS):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"https?://", path.name)
            self.assertNotRegex(text, r"\beval\(|new Function\(|\balert\(|\bconfirm\(|\bprompt\(", path.name)
        js_text = MEASURE_JS.read_text(encoding="utf-8")
        self.assertIn('const PFX = "ext-measure-"', js_text)


class MeasureStringsTests(unittest.TestCase):
    def test_tr_en_tables_and_all_used_keys_match(self):
        text = MEASURE_JS.read_text(encoding="utf-8")
        start = text.index("X.strings({")
        end = text.index("/* ------------------------------------------------------------------ state & helpers */")
        block = text[start:end]
        tr_block = block[block.index("tr: {"):block.index("en: {")]
        en_block = block[block.index("en: {"):]
        pair_re = re.compile(r'"(measure\.[\w.]+)":\s*"((?:[^"\\]|\\.)*)"')
        tr_map = dict(pair_re.findall(tr_block))
        en_map = dict(pair_re.findall(en_block))

        self.assertGreaterEqual(len(tr_map), 30)
        self.assertEqual(set(tr_map), set(en_map))
        for key in tr_map:
            self.assertEqual(
                set(re.findall(r"\{(\w+)\}", tr_map[key])),
                set(re.findall(r"\{(\w+)\}", en_map[key])),
                f"placeholder mismatch for {key}",
            )

        body = text[end:]
        used_literal = set(re.findall(r'\bt\(\s*"(measure\.[\w.]+)"', body))
        used_interp = {
            f"measure.mode.{m}" for m in ("line", "polygon", "circle", "auto")
        } | {
            f"measure.hint.{m}" for m in ("idle", "line", "polygon", "circle", "auto")
        }
        all_used = used_literal | used_interp
        missing_tr = [k for k in sorted(all_used) if k not in tr_map]
        missing_en = [k for k in sorted(all_used) if k not in en_map]
        self.assertFalse(missing_tr, f"missing in tr: {missing_tr}")
        self.assertFalse(missing_en, f"missing in en: {missing_en}")


@unittest.skipIf(NODE is None, "node executable unavailable")
class MeasureNodeMathTests(unittest.TestCase):
    def _eval_math(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const code = fs.readFileSync(process.argv[1], "utf8");
const sandbox = {
  window: { PARETIZ: null },
  Math, Number, Array, Object, String, Boolean, JSON, Map, Set, Date,
  console,
};
sandbox.globalThis = sandbox.window;
vm.runInNewContext(code, sandbox, { filename: "measure.js" });
const m = sandbox.window.PARETIZ_MEASURE_MATH;
if (!m || typeof m.ringArea !== "function" || typeof m.haversine !== "function" || typeof m.geodesicCircle !== "function") {
  throw new Error("PARETIZ_MEASURE_MATH not exposed cleanly");
}
const sq = [[27.10, 38.40], [27.11, 38.40], [27.11, 38.41], [27.10, 38.41], [27.10, 38.40]];
const p1 = [27.1287, 38.4189];
const p2 = [27.1105, 38.4594];
const ring = m.geodesicCircle([27.14, 38.42], 500, 64);
const radii = ring.slice(0, 64).map(pt => m.haversine([27.14, 38.42], pt));
process.stdout.write(JSON.stringify({
  squareArea: m.ringArea(sq),
  dist: m.haversine(p1, p2),
  circleLen: ring.length,
  circleClosed: ring[0][0] === ring[ring.length - 1][0] && ring[0][1] === ring[ring.length - 1][1],
  circleArea: m.ringArea(ring),
  minR: Math.min(...radii),
  maxR: Math.max(...radii),
}));
"""
        proc = subprocess.run(
            [NODE, "-e", script, str(MEASURE_JS)],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout)

    def test_geodesic_area_distance_and_circle(self):
        res = self._eval_math()
        sq = [[27.10, 38.40], [27.11, 38.40], [27.11, 38.41], [27.10, 38.41], [27.10, 38.40]]
        ref_area = py_ring_area(sq)
        rel_area_err = abs(res["squareArea"] - ref_area) / ref_area
        self.assertLess(rel_area_err, 0.005, f"area={res['squareArea']} ref={ref_area}")

        p1 = (27.1287, 38.4189)
        p2 = (27.1105, 38.4594)
        ref_dist = py_haversine(p1, p2)
        rel_dist_err = abs(res["dist"] - ref_dist) / ref_dist
        self.assertLess(rel_dist_err, 0.001, f"dist={res['dist']} ref={ref_dist}")

        self.assertEqual(res["circleLen"], 65)
        self.assertTrue(res["circleClosed"])
        self.assertLess(abs(res["minR"] - 500.0) / 500.0, 0.001)
        self.assertLess(abs(res["maxR"] - 500.0) / 500.0, 0.001)
        ref_circle_area = math.pi * 500.0 * 500.0
        self.assertLess(abs(res["circleArea"] - ref_circle_area) / ref_circle_area, 0.005)


if __name__ == "__main__":
    unittest.main()
