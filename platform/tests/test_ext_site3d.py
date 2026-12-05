"""3D Site View extension (/api/v1/ext/site3d/*): scene shape, local coordinates, limits, static front-end checks.

Real-data tests read the local building, park, road and candidate layers and skip when they are absent.
No network request leaves the process.
"""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine import ext_site3d as e3  # noqa: E402

try:
    from fastapi.testclient import TestClient

    from api.main import create_app

    APP = create_app()
    client = TestClient(APP)
except (ImportError, RuntimeError):  # pragma: no cover
    APP = None
    client = None

JS = PLATFORM / "static" / "ext" / "site3d.js"
CSS = PLATFORM / "static" / "ext" / "site3d.css"
INDEX = PLATFORM / "static" / "index.html"
SAMPLE = "CRE00297"


def _available() -> bool:
    if client is None:
        return False
    try:
        return SAMPLE in APP.state.ext_shade.candidates().index
    except Exception:  # noqa: BLE001
        return False


AVAILABLE = _available()


def _ring_area(flat: list[float]) -> float:
    xs, ys = flat[0::2], flat[1::2]
    n = len(xs)
    return 0.5 * sum(xs[i] * ys[(i + 1) % n] - xs[(i + 1) % n] * ys[i] for i in range(n))


class PureTests(unittest.TestCase):
    def test_parse_radius(self):
        self.assertEqual(e3.parse_radius("250"), 250)
        self.assertEqual(e3.parse_radius(100), 100)
        self.assertEqual(e3.parse_radius(500.0), 500)
        for bad in (99, 501, "x", None, float("nan")):
            with self.assertRaises(ValueError):
                e3.parse_radius(bad)

    def test_parse_target(self):
        self.assertEqual(e3.parse_target("candidate", " cre00297 "), {"type": "candidate", "id": "CRE00297"})
        for kind, tid in (("polygon", "X"), ("candidate", ""), ("park", "A" * 41)):
            with self.assertRaises(ValueError):
                e3.parse_target(kind, tid)

    def test_rings_orientation_and_local_origin(self):
        from shapely.geometry import Polygon

        outer = [(1000, 2000), (1000, 2010), (1010, 2010), (1010, 2000)]  # clockwise on purpose
        hole = [(1002, 2002), (1004, 2002), (1004, 2004), (1002, 2004)]  # counter-clockwise on purpose
        rings = e3.polygon_rings(Polygon(outer, [hole]), 1005.0, 2005.0)
        self.assertEqual(len(rings), 1)
        self.assertEqual(len(rings[0]), 2)
        self.assertGreater(_ring_area(rings[0][0]), 0)  # outer CCW
        self.assertLess(_ring_area(rings[0][1]), 0)  # hole CW
        self.assertEqual(len(rings[0][0]), 8)  # closing vertex dropped
        self.assertTrue(all(-5.0 <= v <= 5.0 for v in rings[0][0]))

    def test_sun_path(self):
        sp = e3.sun_path(date(2026, 6, 21), 38.42, 27.13)
        self.assertEqual(sp["step_min"], 30)
        times = [r["time"] for r in sp["path"]]
        self.assertEqual(times[0], "05:00")
        self.assertEqual(times[-1], "21:00")
        self.assertEqual(len(times), 33)
        noon = max(sp["path"], key=lambda r: r["elevation"])
        self.assertAlmostEqual(noon["elevation"], 75.0, delta=1.0)
        self.assertTrue(sp["path"][0]["sun_low"])


class StaticTests(unittest.TestCase):
    def test_files_and_index_lines(self):
        self.assertTrue(JS.is_file() and CSS.is_file())
        html = INDEX.read_text(encoding="utf-8")
        self.assertEqual(html.count('href="ext/site3d.css?v=20261205c"'), 1)
        self.assertEqual(html.count('src="ext/site3d.js?v=20261205c"'), 1)
        self.assertLess(html.index('ext/site3d.css'), html.index('ext/site3d.js'))
        self.assertGreater(html.index('src="ext/site3d.js'), html.index('src="ext/ext-core.js'))
        self.assertGreater(html.index('src="ext/site3d.js'), html.index('vendor/three-0.160.0/three.min.js'))

    def test_node_check(self):
        try:
            res = subprocess.run(["node", "--check", str(JS)], capture_output=True, text=True, timeout=60)
        except FileNotFoundError:  # pragma: no cover
            self.skipTest("node unavailable")
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_strings_parity_and_no_external_urls(self):
        src = JS.read_text(encoding="utf-8")
        tr = src[src.index("tr: {"):src.index("en: {")]
        en = src[src.index("en: {"):src.index("const S = {")]
        keys = lambda block: set(re.findall(r'"(site3d\.[\w.]+)"\s*:', block))  # noqa: E731
        self.assertTrue(keys(tr))
        self.assertEqual(keys(tr), keys(en))
        used = set(re.findall(r'"(site3d\.[a-z_]+(?:\.[a-z_0-9]+)?)"', src.replace(tr, "").replace(en, "")))
        self.assertTrue(used <= keys(tr), used - keys(tr))
        for path in (JS, CSS):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"https?://", path.name)
        self.assertNotRegex(src.lower(), r"\b(yapay zek|ai-generated|claude|agent)\b")

    def test_events_and_dispose_path(self):
        src = JS.read_text(encoding="utf-8")
        for needle in ('ext.on("portfolio"', 'ext.on("select"', 'ext.on("panel-close"', "renderer.dispose()", "forceContextLoss()",
                       "geometry.dispose()", "shadow.map.dispose()", "renderLists.dispose()", "renderer.info.memory",
                       "PCFSoftShadowMap", "cancelAnimationFrame", "removeEventListener", "ro.disconnect()", "keydown"):
            self.assertIn(needle, src)
        self.assertIn("/api/v1/ext/site3d", src)
        self.assertIn("/api/v1/ext/shade/analyze", src)

    def test_panel_close_cancels_pending_load(self):
        """Regression: closing mid-load let the pending fetch's finally() build a WebGL viewer and fire loadShade."""
        src = JS.read_text(encoding="utf-8")
        close = src[src.index('ext.on("panel-close"'):src.index("function open(")]
        self.assertIn("S.req++", close)
        self.assertIn("S.loadAbort.abort()", close)
        load = src[src.index("async function load()"):src.index("async function loadSun()")]
        self.assertIn("signal: ctl.signal", load)
        fin = load[load.index("finally"):]
        self.assertIn("isOpen()", fin[:fin.index("ensureViewer()")])
        shade = src[src.index("async function loadShade()"):src.index("function setTarget(")]
        self.assertIn("!isOpen()", shade[:120])


@unittest.skipIf(client is None, "FastAPI TestClient unavailable")
class ValidationTests(unittest.TestCase):
    def test_422(self):
        for q in ("target=polygon&id=CRE00297", "target=candidate&id=", "target=candidate&id=CRE00297&radius=50",
                  "target=candidate&id=CRE00297&radius=501", "target=candidate&id=CRE00297&date=2026-13-01"):
            self.assertEqual(client.get(f"/api/v1/ext/site3d/scene?{q}").status_code, 422, q)
        self.assertEqual(client.get("/api/v1/ext/site3d/sun?date=nope").status_code, 422)

    def test_status(self):
        res = client.get("/api/v1/ext/site3d/status")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["limits"]["max_buildings"], 6000)
        self.assertEqual(body["provenance"]["status"], "exploratory")


@unittest.skipUnless(AVAILABLE, "candidate and building layers unavailable")
class RealDataTests(unittest.TestCase):
    def test_404_unknown_ids(self):
        self.assertEqual(client.get("/api/v1/ext/site3d/scene?target=candidate&id=CRE99999999").status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/site3d/scene?target=park&id=OS99999999").status_code, 404)

    def test_scene_shape_and_local_coordinates(self):
        res = client.get(f"/api/v1/ext/site3d/scene?target=candidate&id={SAMPLE}&radius=250&date=2026-07-25")
        self.assertEqual(res.status_code, 200, res.text)
        d = res.json()
        self.assertEqual(d["target"]["id"], SAMPLE)
        self.assertEqual(d["target"]["kind"], "create")
        self.assertEqual(d["origin"]["crs"], "EPSG:5253")
        self.assertEqual(d["radius_m"], 250)
        # the target is centred: the area-weighted centroid of its rings is ~(0, 0)
        ax = ay = at = 0.0
        for poly in d["target"]["rings"]:
            for k, ring in enumerate(poly):
                xs, ys = ring[0::2], ring[1::2]
                n = len(xs)
                for i in range(n):
                    j = (i + 1) % n
                    cr = xs[i] * ys[j] - xs[j] * ys[i]
                    at += cr
                    ax += (xs[i] + xs[j]) * cr
                    ay += (ys[i] + ys[j]) * cr
        at *= 0.5
        self.assertAlmostEqual(at, d["target"]["area_m2"], delta=d["target"]["area_m2"] * 0.01)
        self.assertLess(abs(ax / (6 * at)), 1.0)
        self.assertLess(abs(ay / (6 * at)), 1.0)
        b = d["buildings"]
        self.assertGreater(b["n_parts"], 0)
        self.assertLessEqual(b["n_parts"], e3.MAX_BUILDINGS)
        self.assertEqual(len(b["rings"]), len(b["h"]))
        self.assertEqual(len(b["rings"]), len(b["dist"]))
        self.assertEqual(b["dist"], sorted(b["dist"]))  # nearest first
        self.assertTrue(all(h is None or h > 0 for h in b["h"]))
        self.assertEqual(b["missing"], [i for i, h in enumerate(b["h"]) if h is None])
        self.assertEqual(b["n_missing_height"], len(b["missing"]))
        lim = 250 + max(abs(v) for v in d["extent"])
        for poly in b["rings"][:300]:
            self.assertGreater(_ring_area(poly[0]), 0)  # outer rings CCW for outward walls
            self.assertTrue(all(abs(v) <= lim for v in poly[0]))
        self.assertIsInstance(d["roads"], list)
        self.assertIsInstance(d["parks"], list)
        self.assertTrue(all(len(r["line"]) >= 4 and len(r["line"]) % 2 == 0 for r in d["roads"]))
        self.assertEqual(d["sun"]["date"], "2026-07-25")
        self.assertEqual(len(d["sun"]["path"]), 33)
        self.assertEqual(d["provenance"]["status"], "exploratory")
        self.assertTrue(any("b_height" in a for a in d["provenance"]["assumptions"]))
        # cache per (target, radius)
        again = client.get(f"/api/v1/ext/site3d/scene?target=candidate&id={SAMPLE}&radius=250&date=2026-12-21").json()
        self.assertEqual(again["cache"], "hit")
        self.assertEqual(again["buildings"]["n_parts"], b["n_parts"])
        self.assertEqual(again["sun"]["date"], "2026-12-21")

    def test_413_beyond_building_limit_and_truncate(self):
        with mock.patch.object(e3, "MAX_BUILDINGS", 10):
            res = client.get(f"/api/v1/ext/site3d/scene?target=candidate&id={SAMPLE}&radius=150")
            self.assertEqual(res.status_code, 413, res.text)
            res = client.get(f"/api/v1/ext/site3d/scene?target=candidate&id={SAMPLE}&radius=150&truncate=true")
            self.assertEqual(res.status_code, 200, res.text)
            b = res.json()["buildings"]
            self.assertTrue(b["truncated"])
            self.assertEqual(b["n_parts"], 10)
            self.assertGreater(b["n_in_radius"], 10)

    def test_park_target(self):
        parks = APP.state.ext_shade.parks()
        pid = str(parks.index[0])
        res = client.get(f"/api/v1/ext/site3d/scene?target=park&id={pid}&radius=100")
        self.assertIn(res.status_code, (200, 413), res.text)
        if res.status_code == 200:
            d = res.json()
            self.assertEqual(d["target"]["kind"], "park")
            self.assertTrue(all(p["id"] != pid for p in d["parks"] or []))


if __name__ == "__main__":
    unittest.main()
