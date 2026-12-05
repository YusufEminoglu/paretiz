"""Workflow integration extension (static/ext/flow.*): static checks + opt-in Playwright check.

The browser check runs only when ``PARETIZ_FLOW_URL`` points at a running local
server (e.g. ``http://127.0.0.1:8795``); it needs Node with Playwright reachable
through ``NODE_PATH`` (default: the global npm folder).
"""

from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
JS = PLATFORM / "static" / "ext" / "flow.js"
CSS = PLATFORM / "static" / "ext" / "flow.css"
INDEX = PLATFORM / "static" / "index.html"
STEPS = {"scene", "mahalle", "pilot", "compare", "gates"}


def _strings(src: str, lang: str) -> dict[str, str]:
    block = re.search(rf"\b{lang}: \{{(.*?)\n    \}}", src, re.S)
    assert block, lang
    return dict(re.findall(r'"(flow\.[^"]+)":\s*"((?:[^"\\]|\\.)*)"', block.group(1)))


class FlowStaticTests(unittest.TestCase):
    def test_files_and_index_lines_once(self):
        self.assertTrue(JS.is_file() and CSS.is_file())
        html = INDEX.read_text(encoding="utf-8")
        self.assertEqual(html.count('href="ext/flow.css?v=20261205c"'), 1)
        self.assertEqual(html.count('src="ext/flow.js?v=20261205c"'), 1)
        # inside the ext block, after the core (later tools may be appended below it)
        self.assertLess(html.find('href="ext/ext-core.css'), html.find('href="ext/flow.css'))
        self.assertLess(html.find('src="ext/ext-core.js'), html.find('src="ext/flow.js'))

    def test_string_parity_tr_en(self):
        src = JS.read_text(encoding="utf-8")
        tr, en = _strings(src, "tr"), _strings(src, "en")
        self.assertEqual(set(tr), set(en))
        self.assertGreaterEqual(len(tr), 15)
        for step in STEPS:
            self.assertIn(f"flow.step.{step}", tr)
        for key in tr:
            self.assertEqual(sorted(re.findall(r"\{(\w+)\}", tr[key])), sorted(re.findall(r"\{(\w+)\}", en[key])), key)
        for text in list(tr.values()) + list(en.values()):
            self.assertNotRegex(text.lower(), r"yapay zek|\bai\b|agent|ajan")

    def test_step_map_covers_five_tasks(self):
        src = JS.read_text(encoding="utf-8")
        block = re.search(r"const STEP_TOOLS = \{(.*?)\};", src, re.S).group(1)
        self.assertEqual(set(re.findall(r"(\w+): \[", block)), STEPS)
        self.assertIn('"coolwalk"', block)
        self.assertIn('"decide"', block)

    def test_no_external_urls_and_no_app_edits(self):
        for path in (JS, CSS):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"https?://")
            self.assertNotIn("@import", text)
        src = JS.read_text(encoding="utf-8")
        self.assertIn("MutationObserver", src)
        self.assertIn('ext.on("portfolio"', src)
        self.assertRegex(src, r"try \{ window\.localStorage")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_node_check(self):
        result = subprocess.run(["node", "--check", str(JS)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


BROWSER_SCRIPT = r"""
const { chromium } = require('playwright');
const base = process.env.PARETIZ_FLOW_URL;
const shots = process.env.FLOW_SHOTS;
(async () => {
  const browser = await chromium.launch({ headless: true });
  const out = { steps: {}, errors: [] };
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.on('pageerror', e => out.errors.push(e.message));
    await page.goto(base + '/', { waitUntil: 'load' });
    await page.waitForFunction(() => window.PARETIZ && window.PARETIZ.ext && document.getElementById('flowStepTools'), null, { timeout: 30000 });
    out.hint = await page.locator('#flowHint').count();
    for (const mod of ['scene', 'mahalle', 'pilot', 'compare', 'gates']) {
      await page.click(`.top-nav button[data-module="${mod}"]`);
      await page.waitForTimeout(400);
      const ids = await page.$$eval('#flowStepTools [data-flow-tool]', els => els.map(e => e.dataset.flowTool));
      out.steps[mod] = ids;
      if (shots) await page.locator('#decisionOverview').screenshot({ path: `${shots}/flow_${mod}.png` });
    }
    // a chip opens its tool
    await page.click('.top-nav button[data-module="pilot"]');
    await page.waitForTimeout(300);
    const first = await page.$eval('#flowStepTools [data-flow-tool]', e => e.dataset.flowTool);
    await page.click(`#flowStepTools [data-flow-tool="${first}"]`);
    await page.waitForTimeout(800);
    out.opened = first;
    out.panelVisible = await page.evaluate(id => { const p = document.getElementById('extPanel-' + id); return !!p && !p.hidden; }, first);
    // portfolio pill
    await page.evaluate(() => window.PARETIZ.ext.emit('portfolio', { run_id: 'final_runs/gundelik_base_2026', solution_id: 'S0042', candidate_ids: ['CRE00001', 'UPG00002', 'CRE00003'] }));
    await page.waitForTimeout(300);
    out.pill = await page.$eval('#flowPortfolioPill', e => e.textContent);
    if (shots) await page.screenshot({ path: `${shots}/flow_pill.png` });
    await page.click('#flowPortfolioPill .flow-pill-main');
    await page.waitForTimeout(800);
    out.decideOpen = await page.evaluate(() => { const p = document.getElementById('extPanel-decide'); return !!p && !p.hidden; });
    await page.click('#flowPortfolioPill .flow-pill-x');
    out.pillAfterClear = await page.locator('#flowPortfolioPill').count();
    // narrow layout: no horizontal overflow in the card
    await page.setViewportSize({ width: 400, height: 860 });
    await page.waitForTimeout(400);
    out.narrowOverflow = await page.evaluate(() => { const r = document.getElementById('flowStepTools'); return r ? r.scrollWidth - r.clientWidth : null; });
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
"""


@unittest.skipUnless(os.environ.get("PARETIZ_FLOW_URL") and shutil.which("node"), "set PARETIZ_FLOW_URL to a running local server")
class FlowBrowserTests(unittest.TestCase):
    def test_workflow_chips_and_portfolio_pill(self):
        base = os.environ["PARETIZ_FLOW_URL"].rstrip("/")
        self.assertRegex(base, r"^http://(127\.0\.0\.1|localhost):\d+$")
        self.assertFalse(base.endswith(":8765"), "the shared port 8765 is reserved")
        node_path = os.environ.get("NODE_PATH") or str(Path(os.environ.get("APPDATA", "")) / "npm" / "node_modules")
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "flow_check.js"
            script.write_text(BROWSER_SCRIPT, encoding="utf-8")
            env = {**os.environ, "NODE_PATH": node_path, "PARETIZ_FLOW_URL": base,
                   "FLOW_SHOTS": os.environ.get("FLOW_SHOTS", tmp)}
            result = subprocess.run(["node", str(script)], capture_output=True, text=True, env=env, timeout=180)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        out = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(out["errors"], [])
        for mod in STEPS:
            self.assertTrue(out["steps"][mod], mod)
        self.assertIn("coolwalk", out["steps"]["pilot"])
        self.assertIn("decide", out["steps"]["compare"])
        self.assertIn("shade", out["steps"]["mahalle"])
        self.assertTrue(out["panelVisible"], out["opened"])
        self.assertIn("S0042", out["pill"])
        self.assertIn("3", out["pill"])
        self.assertTrue(out["decideOpen"])
        self.assertEqual(out["pillAfterClear"], 0)
        self.assertLessEqual(out["narrowOverflow"] or 0, 0)
        self.assertEqual(out["hint"], 1)


if __name__ == "__main__":
    unittest.main()
