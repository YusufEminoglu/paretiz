"""Offline dashboard extension (/api/v1/ext/offline/*): self-contained HTML, no remote references, size cap, renders offline.

Real-data tests read the published final runs and skip when they are absent. The render test opens the generated
file via file:// in Playwright with every non-file request aborted; it skips when node or Playwright is missing.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine import ext_offline as eo  # noqa: E402

try:
    from fastapi.testclient import TestClient

    from api.main import create_app

    APP = create_app()
    client = TestClient(APP)
except (ImportError, RuntimeError):  # pragma: no cover
    APP = None
    client = None

JS = PLATFORM / "static" / "ext" / "offline.js"
CSS = PLATFORM / "static" / "ext" / "offline.css"
INDEX = PLATFORM / "static" / "index.html"
SOLUTIONS = "S0007,S0100,S2060"
# URLs that occur only inside the vendored library text (XML namespaces, license and issue links, attribution).
VENDOR_URL_ALLOW = re.compile(r"^https?://(www\.w3\.org/|github\.com/(maplibre|mapbox|ecomfe)/|maplibre\.org/?$|www\.apache\.org/licenses/)")


def _gundelik_run() -> str | None:
    if client is None:
        return None
    try:
        rows = client.get("/api/v1/ext/decide/runs").json().get("runs", [])
    except Exception:  # noqa: BLE001
        return None
    return next((r["run_id"] for r in rows if r.get("preferred") and r.get("mode") == "gundelik"), None)


RUN = _gundelik_run()
_HTML_CACHE: dict[str, bytes] = {}


def _html() -> bytes:
    if "body" not in _HTML_CACHE:
        res = client.get(f"/api/v1/ext/offline/dashboard.html?run_id={RUN}&solutions={SOLUTIONS}&lang=tr")
        assert res.status_code == 200, res.text[:300]
        _HTML_CACHE["body"] = res.content
        _HTML_CACHE["cd"] = res.headers.get("content-disposition", "").encode()
    return _HTML_CACHE["body"]


def _scripts_split(text: str) -> tuple[str, list[str]]:
    """(document without <script>/<style> bodies, list of inline script/style bodies)."""
    bodies: list[str] = []

    def keep(m: re.Match) -> str:
        bodies.append(m.group(2))
        return m.group(1) + m.group(3)

    outer = re.sub(r"(<(?:script|style)[^>]*>)(.*?)(</(?:script|style)>)", keep, text, flags=re.S)
    return outer, bodies


class PureTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(eo.parse_solutions(" s0007, S0100 ,S0007"), ["S0007", "S0100"])
        for bad in (None, "", "S1,S2,S3,S4", "X12", "S0007;S0008"):
            with self.assertRaises(eo.OfflineInvalid):
                eo.parse_solutions(bad)
        self.assertEqual(eo.parse_lang("EN"), "en")
        with self.assertRaises(eo.OfflineInvalid):
            eo.parse_lang("de")

    def test_inline_escaping(self):
        self.assertNotIn("</script", eo._inline_js("var a='</script>';\n//# sourceMappingURL=x.map"))
        self.assertNotIn("sourceMappingURL", eo._inline_js("x\n//# sourceMappingURL=maplibre-gl.js.map"))
        self.assertNotIn("</", eo._safe_json({"a": "</script><b>"}))

    def test_safe_json_escapes_every_lt(self):
        """Regression: only "</" was escaped, so "<!--<script" in data could break the inline JSON block."""
        name = "Park <!--<script> x </script>"
        out = eo._safe_json({"parks": [{"n": name}]})
        self.assertNotIn("<", out)
        self.assertNotIn("<!--", out)
        self.assertEqual(json.loads(out)["parks"][0]["n"], name)

    def test_failures_are_not_cached(self):
        """Regression: robust_rows / base_layers failures were cached permanently as {} / parks None."""
        calls = {"robust": 0, "shade": 0}

        class BadRobust:
            def matrix(self, **kw):
                calls["robust"] += 1
                raise OSError("robust unavailable")

        class BadShade:
            def parks(self):
                calls["shade"] += 1
                raise OSError("parks unavailable")

        d = eo.OfflineData(None, PLATFORM, sites=lambda: None, shade=lambda: BadShade(), robust=lambda: BadRobust(),
                           equity=lambda: None)
        self.assertEqual(d.robust_rows("gundelik"), {})
        self.assertEqual(d.robust_rows("gundelik"), {})
        self.assertEqual(calls["robust"], 2)
        self.assertNotIn("gundelik", d._robust)
        if not (PLATFORM / eo.MAHALLE_SOURCE).is_file():
            self.skipTest("mahalle source unavailable")
        base = d.base_layers()
        self.assertIsNone(base["parks"])
        self.assertIsNone(d._base)
        d.base_layers()
        self.assertEqual(calls["shade"], 2)


class StaticTests(unittest.TestCase):
    def test_panel_files(self):
        self.assertTrue(JS.is_file() and CSS.is_file())
        html = INDEX.read_text(encoding="utf-8")
        self.assertEqual(html.count('href="ext/offline.css?v=20261205c"'), 1)
        self.assertEqual(html.count('src="ext/offline.js?v=20261205c"'), 1)
        try:
            res = subprocess.run(["node", "--check", str(JS)], capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)
        except FileNotFoundError:  # pragma: no cover
            pass
        src = JS.read_text(encoding="utf-8")
        tr = src[src.index("tr: {"):src.index("en: {")]
        en = src[src.index("en: {"):src.index("const S = {")]
        keys = lambda b: set(re.findall(r'"(offline\.[\w.]+)"\s*:', b))  # noqa: E731
        self.assertEqual(keys(tr), keys(en))
        self.assertIn('ext.on("portfolio"', src)
        for path in (JS, CSS):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"https?://")


@unittest.skipIf(client is None, "FastAPI TestClient unavailable")
class ValidationTests(unittest.TestCase):
    def test_422(self):
        rid = RUN or "x"
        for q in (f"run_id={rid}", f"run_id={rid}&solutions=S1,S2,S3,S4", f"run_id={rid}&solutions=ABC",
                  f"run_id={rid}&solutions=S0007&lang=de", "solutions=S0007"):
            self.assertEqual(client.get(f"/api/v1/ext/offline/dashboard.html?{q}").status_code, 422, q)

    def test_404(self):
        self.assertEqual(client.get("/api/v1/ext/offline/dashboard.html?run_id=no_such_run&solutions=S0001").status_code, 404)
        if RUN:
            self.assertEqual(client.get(f"/api/v1/ext/offline/dashboard.html?run_id={RUN}&solutions=S0007,S99999").status_code, 404)


@unittest.skipUnless(RUN, "published runs unavailable")
class FileTests(unittest.TestCase):
    def test_attachment_size_run_and_claim(self):
        body = _html()
        self.assertIn(b"attachment;", _HTML_CACHE["cd"])
        self.assertIn(b".html", _HTML_CACHE["cd"])
        self.assertLess(len(body), eo.MAX_BYTES)
        text = body.decode("utf-8")
        self.assertTrue(text.startswith("<!doctype html>"))
        self.assertIn(RUN, text)
        self.assertIn(eo.CLAIM_TR[:60], json.loads(re.search(r'<script type="application/json" id="paretiz-data">(.*?)</script>', text, re.S).group(1))["claim"]["tr"])
        data = json.loads(re.search(r'<script type="application/json" id="paretiz-data">(.*?)</script>', text, re.S).group(1))
        self.assertEqual([p["id"] for p in data["portfolios"]], SOLUTIONS.split(","))
        self.assertEqual(len(data["run"]["contract_sha256"] or ""), 64)
        self.assertTrue(data["generated_at"].endswith("Z"))
        self.assertGreater(len(data["layers"]["mahalle"]["features"]), 300)
        self.assertEqual(len(data["layers"]["districts"]["features"]), 11)
        self.assertGreater(len(data["candidates"]["features"]), 0)
        props = data["candidates"]["features"][0]["properties"]
        for k in ("id", "k", "i", "m", "a", "sh", "rc", "p0"):
            self.assertIn(k, props)
        self.assertTrue(any(f["properties"]["i"] == "Karşıyaka" for f in data["layers"]["districts"]["features"]))
        # S0007 has a published allocation; S0100 does not → equity "Veri yok" in the file
        eq = {p["id"]: p["equity"]["available"] for p in data["portfolios"]}
        self.assertTrue(eq["S0007"])
        self.assertFalse(eq["S0100"])
        # coordinates are EPSG:4326
        lon, lat = data["candidate_points"]["features"][0]["geometry"]["coordinates"]
        self.assertTrue(26.5 < lon < 27.6 and 38.2 < lat < 38.7)

    def test_no_remote_references(self):
        text = _html().decode("utf-8")
        outer, bodies = _scripts_split(text)
        # nothing outside the inline script/style bodies points to the network
        self.assertNotRegex(outer, r"https?://")
        # no src/href/url() to an external host anywhere, no remote fetch/XHR literal
        # MapLibre's own attribution/logo code carries href="https://maplibre.org/"; both controls are switched off in the file.
        refs = re.findall(r"""(?:src|href)\s*=\s*["']?\s*((?:https?:)?//[^"'\s>]*)""", text)
        self.assertEqual([r for r in refs if r != "https://maplibre.org/"], [])
        self.assertLessEqual(len(refs), 2)
        self.assertIn("attributionControl: false, maplibreLogo: false", text)
        self.assertNotRegex(text, r"""url\(\s*["']?\s*(?:https?:)?//""")
        self.assertNotRegex(text, r"""fetch\(\s*["'`]\s*(?:https?:)?//""")
        self.assertNotRegex(text, r"""\.open\(\s*["'][A-Z]+["']\s*,\s*["'`]\s*(?:https?:)?//""")
        self.assertNotRegex(text, r"sourceMappingURL")
        # the only URLs inside script/style bodies are the vendored namespaces, license links and attribution
        data_body = next(b for b in bodies if b.lstrip().startswith("{\"lang\""))
        self.assertNotRegex(data_body, r"https?://")
        urls = set(re.findall(r"https?://[^\s\"'<>)\\]+", "\n".join(bodies)))
        self.assertTrue(urls, "expected the vendored namespace URIs")
        self.assertEqual({u for u in urls if not VENDOR_URL_ALLOW.match(u)}, set())
        # content security policy forbids network connections
        self.assertIn("default-src 'none'", text)

    def test_renders_offline_in_browser(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node unavailable")
        env = dict(os.environ)
        default_modules = Path(os.environ.get("APPDATA", "")) / "npm" / "node_modules"
        if "NODE_PATH" not in env and default_modules.is_dir():
            env["NODE_PATH"] = str(default_modules)
        probe = subprocess.run([node, "-e", "require('playwright')"], capture_output=True, text=True, env=env, timeout=60)
        if probe.returncode != 0:
            self.skipTest("playwright unavailable")
        tmp = Path(tempfile.mkdtemp(prefix="paretiz_offline_"))
        try:
            page = tmp / "pano.html"
            page.write_bytes(_html())
            script = tmp / "render.js"
            script.write_text(RENDER_JS, encoding="utf-8")
            res = subprocess.run([node, str(script), str(page)], capture_output=True, text=True, env=env, timeout=240)
            self.assertEqual(res.returncode, 0, res.stderr[-2000:])
            out = json.loads(res.stdout.strip().splitlines()[-1])
            self.assertEqual(out["requests"], [], "the file must not request anything over the network")
            self.assertEqual(out["errors"], [])
            self.assertGreater(out["counts"]["mah"], 100)
            self.assertGreater(out["counts"]["dist"], 0)
            self.assertGreater(out["counts"]["cand"], 0)
            self.assertGreater(out["inked"], 0.2, "map canvas should be drawn")
            self.assertIn("S0007", out["tabs"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


RENDER_JS = r"""
const { chromium } = require("playwright");
const { pathToFileURL } = require("node:url");
(async () => {
  const browser = await chromium.launch({ headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 950 } });
  const requests = [], errors = [];
  await ctx.route("**/*", r => { const u = r.request().url(); if (/^(file|data|blob):/.test(u)) return r.continue(); requests.push(u); return r.abort(); });
  const page = await ctx.newPage();
  page.on("request", r => { if (!/^(file|data|blob):/.test(r.url())) requests.push(r.url()); });
  page.on("pageerror", e => errors.push(String(e)));
  page.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto(pathToFileURL(process.argv[2]).href, { waitUntil: "load" });
  await page.waitForFunction(() => { const m = window.PARETIZ_OFFLINE && window.PARETIZ_OFFLINE.map(); return m && m.loaded() && m.isStyleLoaded() && !m.isMoving(); }, null, { timeout: 90000 });
  await page.waitForTimeout(500);
  const counts = await page.evaluate(() => { const m = window.PARETIZ_OFFLINE.map(); const q = ids => m.queryRenderedFeatures({ layers: ids }).length; return { mah: q(["mah-fill"]), dist: q(["dist-line"]), cand: q(["cand-fill", "cand-pt"]) }; });
  const inked = await page.evaluate(() => {
    const c = window.PARETIZ_OFFLINE.map().getCanvas(), w = 64, h = 64, o = document.createElement("canvas"); o.width = w; o.height = h;
    const g = o.getContext("2d"); g.drawImage(c, 0, 0, w, h); const d = g.getImageData(0, 0, w, h).data; let n = 0;
    for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 0) n++; return n / (w * h);
  });
  const tabs = await page.evaluate(() => document.getElementById("tabs").textContent);
  console.log(JSON.stringify({ requests, errors, counts, inked, tabs }));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


if __name__ == "__main__":
    unittest.main()
