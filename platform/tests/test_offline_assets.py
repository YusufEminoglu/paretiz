"""The shell must load no external script, stylesheet or font (no CDN); only map tiles may be remote."""

from pathlib import Path
import re
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
STATIC = PLATFORM / "static"
sys.path.insert(0, str(PLATFORM))

# Basemap raster tiles are data, not code; they are the only permitted remote hosts and are
# also pinned by the Content-Security-Policy (img-src/connect-src) in api/main.py.
TILE_HOSTS = ("server.arcgisonline.com", "tile.openstreetmap.org", "s3.amazonaws.com")
SVG_NS = "http://www.w3.org/2000/svg"
SHELL_FILES = ["index.html", "yontem.html", "app.js", "config.js", "territorial-window.js", "paretiz-ui.js", "final-runs.js", "pareto-explorer.js", "yontem.js", "i18n.json", "styles.css", "paretiz-theme.css", "yontem.css", "pilot.css", "readiness.css", "runs.css"]


class OfflineAssetTests(unittest.TestCase):
    def test_index_loads_only_local_scripts_styles_and_fonts(self):
        for page in ("index.html", "yontem.html"):
            self._check_page(page)

    def _check_page(self, page):
        html = (STATIC / page).read_text(encoding="utf-8")
        refs = re.findall(r'<(?:script|link)\b[^>]*\b(?:src|href)="([^"]+)"', html)
        self.assertTrue(refs)
        for ref in refs:
            self.assertFalse(re.match(r"^(https?:)?//", ref), f"external asset in {page}: {ref}")
            if ref.startswith("data:"):
                continue
            path = STATIC / ref.split("?", 1)[0]
            self.assertTrue(path.is_file(), f"{page} references a missing local asset: {ref}")

    def test_no_external_url_outside_the_tile_allowlist(self):
        for name in SHELL_FILES:
            path = STATIC / name
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            for url in re.findall(r"https?://[^\s\"'`)<>]+", text):
                if url.startswith(SVG_NS):
                    continue
                host = re.sub(r"^https?://", "", url).split("/", 1)[0]
                self.assertTrue(any(host.endswith(tile) for tile in TILE_HOSTS), f"{name}: external URL {url}")

    def test_no_dynamic_script_injection_or_css_import(self):
        for name in ("app.js", "territorial-window.js", "paretiz-ui.js", "final-runs.js", "pareto-explorer.js", "yontem.js"):
            text = (STATIC / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"createElement\(\s*[\"']script[\"']\s*\)", f"{name} injects scripts")
            self.assertNotIn("importScripts(", text)
        for name in ("styles.css", "paretiz-theme.css", "yontem.css", "vendor/fonts/fonts.css"):
            text = (STATIC / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"@import\s+url\(\s*[\"']?https?:", name)
            self.assertNotRegex(text, r"url\(\s*[\"']?https?:", name)

    def test_vendored_libraries_and_fonts_are_present(self):
        expected = [
            "vendor/maplibre-gl-4.7.1/maplibre-gl.js",
            "vendor/maplibre-gl-4.7.1/maplibre-gl.css",
            "vendor/three-0.160.0/three.min.js",
            "vendor/katex-0.16.9/katex.min.js",
            "vendor/katex-0.16.9/katex.min.css",
            "vendor/katex-0.16.9/contrib/auto-render.min.js",
            "vendor/katex-0.16.9/fonts/KaTeX_Main-Regular.woff2",
            "vendor/fonts/fonts.css",
            "vendor/fonts/dm-sans-latin-ext-opsz-normal.woff2",
            "vendor/fonts/dm-serif-display-latin-400-normal.woff2",
            "vendor/fonts/jetbrains-mono-latin-wght-normal.woff2",
        ]
        for rel in expected:
            self.assertTrue((STATIC / rel).is_file() and (STATIC / rel).stat().st_size > 0, rel)
        fonts_css = (STATIC / "vendor/fonts/fonts.css").read_text(encoding="utf-8")
        for src in re.findall(r'url\("([^"]+)"\)', fonts_css):
            self.assertTrue((STATIC / "vendor/fonts" / src).is_file(), f"fonts.css points to missing {src}")
        # Turkish glyphs (ğ ş ı İ) live in the latin-ext subset, which must be declared.
        self.assertIn("U+0100-02AF", fonts_css)

    def test_katex_css_fonts_resolve_locally(self):
        css = (STATIC / "vendor/katex-0.16.9/katex.min.css").read_text(encoding="utf-8")
        woff2 = set(re.findall(r"url\((fonts/[^)]+\.woff2)\)", css))
        self.assertTrue(woff2)
        for rel in woff2:
            self.assertTrue((STATIC / "vendor/katex-0.16.9" / rel).is_file(), rel)

    def test_served_shell_has_a_strict_script_policy(self):
        try:
            from fastapi.testclient import TestClient
            from api.main import create_app
        except (ImportError, RuntimeError):
            self.skipTest("FastAPI / TestClient unavailable")
        client = TestClient(create_app())
        response = client.get("/")
        self.assertEqual(response.status_code, 200)
        policy = response.headers["content-security-policy"]
        self.assertIn("script-src 'self'", policy)
        self.assertNotIn("unsafe-eval", policy)
        self.assertNotIn("cartocdn", policy, "CARTO keyless tiles watermark; removed like in DİRİ")
        self.assertNotIn("cdn", policy.split("script-src", 1)[1].split(";", 1)[0])


if __name__ == "__main__":
    unittest.main()
