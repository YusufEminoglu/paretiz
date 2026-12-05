/* Görsel QA: ana görünümlerin açık/koyu ekran görüntüleri -> platform/.local/visual-qa/.
 * Ayrıca her sayfada konsol hatası, dış (CDN) istek ve yatay taşma denetlenir.
 * Kullanım (API 8765'te çalışırken):  node tests/visual-qa-capture.js */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const baseUrl = process.env.PARKOPT_SMOKE_URL || "http://127.0.0.1:8765";
const outDir = path.resolve(__dirname, "..", ".local", "visual-qa");
const TILE_HOSTS = ["server.arcgisonline.com", "tile.openstreetmap.org", "basemaps.cartocdn.com", "s3.amazonaws.com"];

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const report = { shots: [], consoleErrors: [], externalNonTile: [], overflow: [] };
  try {
    for (const theme of ["light", "dark"]) {
      const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
      await context.addInitScript(t => { try { localStorage.setItem("paretiz_theme", t); localStorage.removeItem("paretiz_visible_layers"); } catch (_) {} }, theme);
      const page = await context.newPage();
      page.on("console", m => { if (m.type() === "error") report.consoleErrors.push(`${theme}: ${m.text()}`); });
      page.on("pageerror", e => report.consoleErrors.push(`${theme} pageerror: ${e.message}`));
      page.on("request", r => {
        const u = new URL(r.url());
        if (u.origin !== new URL(baseUrl).origin && !u.protocol.startsWith("data") && !u.protocol.startsWith("blob") && !TILE_HOSTS.some(h => u.hostname.endsWith(h))) report.externalNonTile.push(r.url());
      });
      await page.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded" });
      await page.waitForFunction(() => document.querySelector("#apiStatus")?.textContent.includes("Yerel API bağlı"), null, { timeout: 30000 });
      await page.waitForTimeout(2500);
      const modules = [["scene", "01-kesfet"], ["mahalle", "02-teshis"], ["pilot", "03-uret"], ["compare", "04-karsilastir"], ["gates", "05-dogrula"]];
      for (const [mod, name] of modules) {
        await page.click(`.top-nav button[data-module="${mod}"]`);
        await page.waitForTimeout(mod === "mahalle" || mod === "compare" ? 2500 : 1200);
        const file = path.join(outDir, `${name}-${theme}.png`);
        await page.screenshot({ path: file });
        report.shots.push(path.basename(file));
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        if (overflow > 1) report.overflow.push(`${name}-${theme}: ${overflow}px`);
      }
      // right-rail detail of the validation task (final runs + gates)
      const rail = await page.$("#finalRunsPanel");
      if (rail) { await rail.scrollIntoViewIfNeeded(); await page.waitForTimeout(400); await rail.screenshot({ path: path.join(outDir, `05-nihai-kosular-panel-${theme}.png`) }); report.shots.push(`05-nihai-kosular-panel-${theme}.png`); }
      // When paretiz_core runs are published, open the first one and capture its detail (gates, quality, table).
      if (await page.locator(".final-run-item").count()) {
        await page.locator(".final-run-item").first().click();
        await page.waitForSelector("#finalRunDetail .final-table", { timeout: 20000 });
        await page.locator("#finalRunDetail").scrollIntoViewIfNeeded();
        await page.waitForTimeout(500);
        await page.screenshot({ path: path.join(outDir, `05-nihai-kosu-detay-${theme}.png`) });
        report.shots.push(`05-nihai-kosu-detay-${theme}.png`);
        const label = await page.textContent("#finalRunDetail .final-badge");
        if (label.trim() !== "Nihai sonuç değil" && label.trim() !== "Nihai tez sonucu") report.consoleErrors.push(`${theme}: unexpected readiness badge ${label}`);
      }
      // shortcuts dialog
      await page.keyboard.press("Escape");
      await page.locator("body").press("?");
      await page.waitForTimeout(300);
      if (await page.locator("#shortcutsDialog[open]").count()) {
        await page.screenshot({ path: path.join(outDir, `kisayollar-${theme}.png`) });
        report.shots.push(`kisayollar-${theme}.png`);
        await page.keyboard.press("Escape");
      }
      await context.close();
    }
    // narrow viewport
    const narrow = await browser.newContext({ viewport: { width: 820, height: 1000 } });
    const np = await narrow.newPage();
    await np.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded" });
    await np.waitForFunction(() => document.querySelector("#apiStatus")?.textContent.includes("Yerel API bağlı"), null, { timeout: 30000 });
    await np.waitForTimeout(2000);
    await np.screenshot({ path: path.join(outDir, "dar-ekran-820-light.png"), fullPage: false });
    report.shots.push("dar-ekran-820-light.png");
    const ov = await np.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (ov > 1) report.overflow.push(`narrow-820: ${ov}px`);
    await narrow.close();
  } finally {
    await browser.close();
  }
  fs.writeFileSync(path.join(outDir, "report.json"), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
  assert.equal(report.externalNonTile.length, 0, `external non-tile requests: ${report.externalNonTile.join(", ")}`);
  assert.equal(report.consoleErrors.length, 0, `console errors: ${report.consoleErrors.join(" | ")}`);
  console.log("visual qa capture: ok");
})().catch(error => { console.error(error); process.exit(1); });
