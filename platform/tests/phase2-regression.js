/* Faz 2 regresyonu (gerçek Chromium, yalnız gerçek paretiz_core çıktıları):
 * Pareto gezgini (saçılım matrisi, paralel koordinatlar, fırça, portföy, karşılaştırma, harita),
 * portföy karnesi PDF'i, yöntem kılavuzu (KaTeX + doğrulanmış kaynaklar), MVT bina/yol karoları,
 * yerel çevrimdışı altlık ve parmak izi temelli yenileme. Ekran görüntüleri .local/visual-qa/. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const baseUrl = process.env.PARKOPT_SMOKE_URL || "http://127.0.0.1:8765";
const outDir = path.resolve(__dirname, "..", ".local", "visual-qa");
const TILE_HOSTS = ["server.arcgisonline.com", "tile.openstreetmap.org", "s3.amazonaws.com"];

/** Page texts of a PDF via pypdf (same extractor as tests/test_i18n.py). */
function pdfPageTexts(bytes) {
  const os = require("node:os");
  const { execFileSync } = require("node:child_process");
  const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "paretiz-sc-")), "scorecard.pdf");
  fs.writeFileSync(file, bytes);
  const code = "import json,sys,pypdf; r=pypdf.PdfReader(sys.argv[1]); print(json.dumps([(p.extract_text() or '') for p in r.pages]))";
  const [cmd, ...pre] = process.env.PARETIZ_PYTHON ? [process.env.PARETIZ_PYTHON] : process.platform === "win32" ? ["py", "-3.13"] : ["python3"];
  try {
    return JSON.parse(execFileSync(cmd, [...pre, "-c", code, file], { encoding: "utf-8", env: { ...process.env, PYTHONIOENCODING: "utf-8" } }));
  } finally {
    fs.rmSync(path.dirname(file), { recursive: true, force: true });
  }
}

async function ready(page) {
  await page.waitForFunction(() => document.querySelector("#apiStatus")?.textContent.includes("Yerel API bağlı"), null, { timeout: 30000 });
}

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const errors = [];
  try {
    for (const theme of ["light", "dark"]) {
      const context = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
      await context.addInitScript(t => { try { localStorage.setItem("paretiz_theme", t); localStorage.removeItem("paretiz_visible_layers"); } catch (_) {} }, theme);
      const page = await context.newPage();
      page.on("pageerror", e => errors.push(`${theme}: ${e.message}`));
      page.on("console", m => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(`${theme} console: ${m.text()}`); });
      const external = [];
      page.on("request", r => { const u = new URL(r.url()); if (!["127.0.0.1", "localhost"].includes(u.hostname) && !u.protocol.startsWith("data") && !u.protocol.startsWith("blob") && !TILE_HOSTS.some(h => u.hostname.endsWith(h))) external.push(r.url()); });
      await page.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded" });
      await ready(page);

      // --- Pareto explorer
      await page.click('.top-nav [data-module="gates"]');
      await page.click("#finalRunsPanel [data-open-explorer]");
      await page.waitForSelector("#paretoExplorer:not([hidden])");
      await page.waitForFunction(() => document.querySelectorAll("#pxMatrix circle.px-pt").length > 0, null, { timeout: 30000 });
      const front = await page.evaluate(() => window.PARETIZ_EXPLORER.state.data);
      assert(front.solutions.length > 0, "explorer needs a published run");
      assert.equal(front.objectives.length, 4);
      const ready_ = await page.textContent("#pxReady");
      assert(/Nihai sonuç değil|Nihai tez sonucu/.test(ready_), "readiness badge visible");
      assert.equal(await page.locator("#pxPortfolio .px-port-head").count(), 0, "no portfolio may be auto-selected");
      const lines = await page.locator("#pxParallel polyline").count();
      assert(lines >= front.solutions.filter(s => s.v.every(v => v !== null)).length, "every complete solution draws a parallel-coordinate line");
      // 2D brush in the first scatter cell (U×C)
      const cell = page.locator("#pxMatrix rect.px-hit").first();
      const box = await cell.boundingBox();
      await page.mouse.move(box.x + box.width * 0.05, box.y + box.height * 0.05);
      await page.mouse.down();
      await page.mouse.move(box.x + box.width * 0.95, box.y + box.height * 0.95, { steps: 6 });
      await page.mouse.up();
      await page.waitForFunction(() => /fırça içinde/.test(document.querySelector("#pxSelectionCount")?.textContent || ""));
      const items = page.locator("#pxSelection .px-sel-item");
      assert((await items.count()) > 0, "brush should select portfolios");
      await items.first().click();
      await page.waitForSelector("#pxPortfolio .px-port-head", { timeout: 30000 });
      const portfolioText = await page.textContent("#pxPortfolio");
      assert(/KULLANICI SEÇİMİ/.test(portfolioText) && /öneri değildir/.test(portfolioText), "focus is labelled as user-driven");
      await page.click("#pxAddCompare");
      const second = items.nth(Math.min(1, (await items.count()) - 1));
      const secondId = ((await second.textContent()) || "").split(" ·")[0].trim();
      await second.click();
      await page.waitForFunction(id => document.querySelector("#pxPortfolio h4")?.textContent.trim() === id, secondId, { timeout: 30000 });
      await page.click("#pxAddCompare");
      await page.waitForSelector("#pxCompare table");
      const compareCols = await page.locator("#pxCompare thead th").count();
      assert(compareCols >= 3, `compare table lists both pinned portfolios (${compareCols - 1})`);
      // scorecard PDF link
      const pdfHref = await page.getAttribute("#pxPortfolio a.px-pdf", "href");
      const pdf = await page.request.get(`${baseUrl}${pdfHref}`);
      assert.equal(pdf.status(), 200);
      assert.equal(pdf.headers()["content-type"], "application/pdf");
      const bytes = await pdf.body();
      assert.equal(bytes.subarray(0, 4).toString(), "%PDF");
      // Since 7012bcf (19 Nov) page 1 is a one-page summary and the intervention table flows over as many pages as it
      // needs at readable size, so the page count depends on the portfolio size (>= 2), not a fixed two.
      const pageCount = (bytes.toString("latin1").match(/\/Type\s*\/Page[^s]/g) || []).length;
      assert(pageCount >= 2, `scorecard has a summary page plus detail pages (${pageCount})`);
      const portfolioJson = await (await page.request.get(`${baseUrl}${pdfHref.replace(/\/scorecard\.pdf(\?.*)?$/, "")}`)).json();
      const pages = pdfPageTexts(bytes);
      assert.equal(pages.length, pageCount, "pypdf sees the same page count");
      pages.forEach((text, i) => assert(text.includes(`Sayfa ${i + 1} / ${pageCount}`), `page ${i + 1} footer shows the real total`));
      assert(!pages[0].includes("Müdahaleler"), "page 1 is the summary (intervention table starts on page 2)");
      assert(pages[1].includes("Müdahaleler"), "intervention table starts on page 2");
      const detailText = pages.slice(1).join(" ").replace(/\s+/g, "");
      const missingRows = (portfolioJson.interventions || []).map(c => c.candidate_id).filter(id => !detailText.includes(String(id).replace(/\s+/g, "")));
      assert.deepEqual(missingRows, [], `intervention table is complete (${(portfolioJson.interventions || []).length} rows)`);
      await page.waitForTimeout(1500);
      await page.screenshot({ path: path.join(outDir, `p2-pareto-gezgini-${theme}.png`) });
      await page.click('[data-px-map="frequency"]');
      await page.waitForTimeout(1200);
      await page.locator("#pxMap").screenshot({ path: path.join(outDir, `p2-secim-sikligi-haritasi-${theme}.png`) });
      await page.locator("#pxSeeds").scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(outDir, `p2-pareto-seedler-${theme}.png`) });
      await page.keyboard.press("Escape"); // clears brush
      await page.keyboard.press("Escape"); // closes explorer
      assert.equal(await page.isHidden("#paretoExplorer"), true, "Esc closes the explorer");

      // --- MVT buildings + roads, local offline basemap
      if (theme === "light") {
        const tiles = [];
        page.on("response", r => { if (/\/api\/v1\/map\/tiles\/(binalar_ibb|yollar_ibb)\/\d+\/\d+\/\d+\.pbf/.test(r.url())) tiles.push(r.status()); });
        await page.click('.top-nav [data-module="scene"]');
        await page.click("#btnBasemapDropdown");
        await page.check('input[name=basemap][value=local]');
        const vis = await page.evaluate(() => window.__paretizTest.basemapVisibility());
        assert.equal(vis["local-bg"], "visible"); assert.equal(vis["satellite-base"], "none");
        await page.locator('#layerList input[data-layer-id="binalar_ibb"]').check();
        await page.locator('#layerList input[data-layer-id="yollar_ibb"]').check();
        await page.evaluate(() => window.__paretizTest.setView({ center: [27.1365, 38.4237], zoom: 15.6, pitch: 0 }));
        await page.waitForFunction(() => window.__paretizTest.getRenderedBuildingCount() > 50, null, { timeout: 30000 });
        // let every visible tile finish parsing before the screenshot
        let last = -1;
        for (let i = 0; i < 12; i += 1) { await page.waitForTimeout(700); const n = await page.evaluate(() => window.__paretizTest.getRenderedBuildingCount()); if (n === last) break; last = n; }
        assert(tiles.some(s => s === 200), "vector tiles are served");
        const bboxCalls = await page.evaluate(() => performance.getEntriesByType("resource").filter(e => /map\/layer\/binalar_ibb\?/.test(e.name)).length);
        assert.equal(bboxCalls, 0, "buildings no longer use capped bbox GeoJSON");
        assert.match(await page.locator('#layerList input[data-layer-id="binalar_ibb"]').locator("xpath=..").locator(".layer-count").innerText(), /karo z15\+/);
        await page.screenshot({ path: path.join(outDir, "p2-mvt-yerel-altlik-light.png") });
        // fingerprint-based refresh: no 5 s data polling
        const fp = await page.evaluate(() => document.documentElement.dataset.servedFingerprint);
        const health = await (await page.request.get(`${baseUrl}/api/health`)).json();
        assert.equal(fp, health.source_fingerprint);
        const before = await page.evaluate(() => performance.getEntriesByType("resource").filter(e => /\/api\/v1\/(study|dashboard\/overview)/.test(e.name)).length);
        await page.waitForTimeout(12000);
        const after = await page.evaluate(() => performance.getEntriesByType("resource").filter(e => /\/api\/v1\/(study|dashboard\/overview)/.test(e.name)).length);
        assert.equal(after, before, "data is not re-polled every 5 s");
      }
      assert.deepEqual(external, [], `external non-tile requests: ${external.join(", ")}`);

      // --- methodology manual
      const manual = await context.newPage();
      manual.on("pageerror", e => errors.push(`${theme} yontem: ${e.message}`));
      await manual.goto(`${baseUrl}/yontem.html`, { waitUntil: "domcontentloaded" });
      await manual.waitForFunction(() => document.documentElement.dataset.mathRendered === "true" && document.querySelectorAll(".ref-list li").length > 10, null, { timeout: 20000 });
      const katex = await manual.locator(".katex").count();
      assert(katex > 15, `equations rendered with local KaTeX (${katex})`);
      assert.equal(await manual.locator(".katex-error").count(), 0, "no KaTeX parse errors");
      const fnCards = await manual.locator(".eq-card .fn").allTextContents();
      assert(fnCards.some(t => /evaluator\.cvar/.test(t)) && fnCards.some(t => /epsilon_constraint_UQ/.test(t)) && fnCards.some(t => /run_nsga2/.test(t)), "cards map to paretiz_core functions");
      const dois = await manual.locator(".ref-list a").count();
      assert(dois > 10, "references carry DOIs");
      await manual.screenshot({ path: path.join(outDir, `p2-yontem-kilavuzu-${theme}.png`) });
      await manual.locator("#degerlendirici").scrollIntoViewIfNeeded();
      await manual.screenshot({ path: path.join(outDir, `p2-yontem-degerlendirici-${theme}.png`) });
      if (theme === "light") await manual.pdf({ path: path.join(outDir, "p2-yontem-kilavuzu-baski.pdf"), format: "A4" });
      await context.close();
    }
  } finally {
    await browser.close();
  }
  assert.deepEqual(errors, [], `page errors: ${errors.join(" | ")}`);
  console.log("phase 2 regression: ok");
})().catch(error => { console.error(error); process.exit(1); });
