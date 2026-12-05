/* R2 TR/EN dil anahtarı regresyonu (gerçek Chromium, yalnız yayımlanmış paretiz_core koşuları):
 * kayıtlı "en" seçimiyle sayfa İngilizce açılır (nihai koşular paneli, kapı adları, köken bloğu,
 * Pareto gezgini, uygulama aracı sütunu, karne bağlantısı ?lang=en); anahtar Türkçeye döner ve
 * seçim yeniden yüklemede korunur. Dış istek ve sayfa hatası olmamalı. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const baseUrl = process.env.PARKOPT_SMOKE_URL || "http://127.0.0.1:8765";
const outDir = path.resolve(__dirname, "..", ".local", "visual-qa");
const TILE_HOSTS = ["server.arcgisonline.com", "tile.openstreetmap.org", "s3.amazonaws.com"];

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const errors = [];
  const external = [];
  try {
    const context = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
    await context.addInitScript(() => {
      try { if (!sessionStorage.getItem("i18n-test-seeded")) { localStorage.setItem("paretiz_lang", "en"); sessionStorage.setItem("i18n-test-seeded", "1"); } } catch (_) {}
    });
    const page = await context.newPage();
    page.on("pageerror", e => errors.push(e.message));
    page.on("console", m => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(`console: ${m.text()}`); });
    page.on("request", r => { const u = new URL(r.url()); if (!["127.0.0.1", "localhost"].includes(u.hostname) && !/^(data|blob)/.test(u.protocol) && !TILE_HOSTS.some(h => u.hostname.endsWith(h))) external.push(r.url()); });
    await page.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded" });
    await page.waitForFunction(() => document.querySelector("#apiStatus")?.textContent.includes("API"), null, { timeout: 30000 });

    // --- English from the stored choice
    assert.equal(await page.evaluate(() => document.documentElement.lang), "en");
    await page.waitForFunction(() => document.querySelector("#langToggle .theme-toggle-label")?.textContent === "EN");
    assert.equal(await page.getAttribute("#langToggle", "aria-pressed"), "true");
    await page.click('.top-nav [data-module="gates"]');
    await page.waitForFunction(() => document.querySelector("#finalRunsTitle")?.textContent === "Final Runs");
    await page.waitForSelector("#finalRunsList .final-run-item", { timeout: 30000 });
    const listText = await page.textContent("#finalRunsList");
    assert(/Not a final result|Final thesis result/.test(listText), "readiness badge in English");
    assert(/solutions · \d+ seeds/.test(listText), "run meta in English");
    await page.locator("#finalRunsList .final-run-item").first().click();
    await page.waitForSelector("#finalRunDetail .final-gates li", { timeout: 30000 });
    const detail = await page.textContent("#finalRunDetail");
    for (const phrase of ["§7 acceptance gates", "Dominance-clean merged Pareto front", "Hypervolume", "Thesis result?"]) {
      assert(detail.includes(phrase), `final-run detail shows "${phrase}"`);
    }
    // Readiness-dependent wording: a run that passes all gates says so; a run that does not lists its pending data.
    const runReady = await page.locator("#finalRunDetail .final-warning").count() === 0;
    if (runReady) {
      assert(detail.includes("Yes (all gates passed)"), 'ready final-run detail shows "Yes (all gates passed)"');
      assert(!detail.includes("Pending data"), "a ready run lists no pending data");
    } else {
      assert(detail.includes("Pending data"), 'not-ready final-run detail shows "Pending data"');
    }
    assert(!/Kabul kapıları|Geçmedi|Bekleyen veri/.test(detail), "no Turkish labels left in the English detail");

    // --- Pareto explorer in English
    await page.click("#finalRunsPanel [data-open-explorer]");
    await page.waitForSelector("#paretoExplorer:not([hidden])");
    await page.waitForFunction(() => document.querySelectorAll("#pxMatrix circle.px-pt").length > 0, null, { timeout: 30000 });
    const status = await page.textContent("#pxStatus");
    assert(/Pareto portfolios · \d+ seeds/.test(status), `explorer status in English: ${status}`);
    assert.equal((await page.textContent('[data-px-map="frequency"]')).trim(), "Selection frequency");
    assert.equal(await page.locator("#pxPortfolio .px-port-head").count(), 0, "no portfolio may be auto-selected");
    const withSites = await page.evaluate(() => window.PARETIZ_EXPLORER.state.data.solutions.find(s => s.ids.length)?.id);
    assert(withSites, "a portfolio with interventions exists");
    await page.fill("#pxGotoId", withSites);
    await page.click('#pxGoto button[type="submit"]');
    await page.waitForSelector("#pxPortfolio .px-int-table", { timeout: 30000 });
    const head = await page.textContent("#pxPortfolio .px-int-table thead");
    assert(head.includes("Implementation instrument"), "instrument column in English");
    const instruments = await page.$$eval("#pxPortfolio [data-instrument]", cells => cells.map(c => [c.dataset.instrument, c.textContent.trim()]));
    assert(instruments.length > 0);
    for (const [code, text] of instruments) {
      if (code) assert(/plan amendment|allocation of public land|Art\. 10|Art\. 18/.test(text), `instrument ${code} labelled in English: ${text}`);
      else assert.equal(text, "No data");
    }
    assert((await page.textContent("#pxPortfolio .px-instrument-note")).includes("not a legal determination"));
    assert((await page.textContent("#pxPortfolio .px-port-head")).includes("USER CHOICE"));
    const href = await page.getAttribute("#pxPortfolio a.px-pdf", "href");
    assert(href.endsWith("?lang=en"), "scorecard link asks for the English PDF");
    const pdf = await page.request.get(`${baseUrl}${href}`);
    assert.equal(pdf.status(), 200);
    assert.equal(pdf.headers()["content-language"], "en");
    assert(((await pdf.body()).toString("latin1").match(/\/Type\s*\/Page[^s]/g) || []).length === 2, "English scorecard has two pages");
    await page.screenshot({ path: path.join(outDir, "i18n-explorer-en.png") });

    // --- Switch back to Turkish without reloading: everything re-renders, choice persists
    await page.click("#pxClose");
    await page.click("#langToggle");
    await page.waitForFunction(() => document.documentElement.lang === "tr");
    assert.equal(await page.evaluate(() => localStorage.getItem("paretiz_lang")), "tr");
    await page.waitForFunction(() => document.querySelector("#finalRunsTitle")?.textContent === "Nihai Koşular");
    await page.waitForFunction(() => /§7 kabul kapıları/.test(document.querySelector("#finalRunDetail")?.textContent || ""), null, { timeout: 30000 });
    await page.click("#finalRunsPanel [data-open-explorer]");
    await page.waitForFunction(() => /Pareto portföyü/.test(document.querySelector("#pxStatus")?.textContent || ""), null, { timeout: 30000 });
    await page.click("#pxClose");
    await page.reload({ waitUntil: "domcontentloaded" });
    await page.waitForFunction(() => document.querySelector("#langToggle .theme-toggle-label")?.textContent === "TR");
    assert.equal(await page.evaluate(() => document.documentElement.lang), "tr");

    assert.deepEqual(external, [], "no external request");
    assert.deepEqual(errors, [], "no page errors");
    console.log("i18n-regression: OK");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
