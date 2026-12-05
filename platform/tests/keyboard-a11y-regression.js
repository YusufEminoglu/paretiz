/* Klavye, ARIA, tema ve "nihai sonuç değil" geçidi regresyonu (gerçek Chromium). */
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

const baseUrl = process.env.PARKOPT_SMOKE_URL || "http://127.0.0.1:8765";

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    await context.addInitScript(() => { try { if (!sessionStorage.getItem("kbdTestInit")) { localStorage.removeItem("paretiz_theme"); sessionStorage.setItem("kbdTestInit", "1"); } } catch (_) {} });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded" });
    await page.waitForFunction(() => document.querySelector("#apiStatus")?.textContent.includes("Yerel API bağlı"), null, { timeout: 30000 });

    // Task tabs are a real ARIA tablist with roving tabindex.
    const tabs = page.locator('.top-nav [role="tab"]');
    assert.equal(await page.locator('.top-nav[role="tablist"]').count(), 1, "task nav must be a tablist");
    assert.equal(await tabs.count(), 5);
    assert.equal(await page.locator('.top-nav [role="tab"][aria-selected="true"]').count(), 1);
    await tabs.first().focus();
    await page.keyboard.press("ArrowRight");
    await page.waitForTimeout(300);
    assert.equal(await page.getAttribute('.top-nav [data-module="mahalle"]', "aria-selected"), "true", "ArrowRight should select Teşhis");
    assert.equal(await page.evaluate(() => document.activeElement?.dataset.module), "mahalle");
    await page.keyboard.press("End");
    await page.waitForTimeout(300);
    assert.equal(await page.getAttribute('.top-nav [data-module="gates"]', "aria-selected"), "true", "End should select Doğrula");

    // Alt+3 jumps to "Üret".
    await page.keyboard.press("Alt+3");
    await page.waitForTimeout(300);
    assert.equal(await page.getAttribute('.top-nav [data-module="pilot"]', "aria-selected"), "true");

    // Escape closes an open menu and returns focus to its opener.
    await page.click("#btnBasemapDropdown");
    assert.equal(await page.isVisible("#basemapDropdownMenu"), true);
    await page.keyboard.press("Escape");
    assert.equal(await page.isVisible("#basemapDropdownMenu"), false, "Escape should close the basemap menu");
    assert.equal(await page.evaluate(() => document.activeElement?.id), "btnBasemapDropdown");

    // "?" opens the shortcuts dialog; Escape closes it.
    await page.locator("body").press("?");
    assert.equal(await page.locator("#shortcutsDialog[open]").count(), 1, "? should open shortcuts");
    await page.keyboard.press("Escape");
    assert.equal(await page.locator("#shortcutsDialog[open]").count(), 0);

    // Theme: light by default, T toggles to dark and persists across reload.
    assert.equal(await page.getAttribute("html", "data-theme"), "light");
    await page.locator("body").press("t");
    assert.equal(await page.getAttribute("html", "data-theme"), "dark");
    assert.equal(await page.getAttribute("#themeToggle", "aria-pressed"), "true");
    await page.reload({ waitUntil: "domcontentloaded" });
    assert.equal(await page.getAttribute("html", "data-theme"), "dark", "theme should persist");
    await page.click("#themeToggle");
    assert.equal(await page.getAttribute("html", "data-theme"), "light");

    // Doğrula shows the final-run panel with an explicit empty/not-final state, never a fabricated result.
    await page.click('.top-nav [data-module="gates"]');
    await page.waitForSelector("#finalRunsPanel:not([hidden])", { timeout: 10000 });
    await page.waitForFunction(() => !document.querySelector("#finalRunsList")?.hasAttribute("aria-busy"), null, { timeout: 15000 });
    const finalText = await page.textContent("#finalRunsPanel");
    assert(/Henüz yayımlanmış nihai koşu yok|Nihai sonuç değil|Nihai tez sonucu/.test(finalText), "final runs panel must state its status");
    const pillState = await page.getAttribute("#finalRunHeaderBadge", "data-state");
    assert(["none", "not-final", "ready", "error"].includes(pillState), `header final-run badge state: ${pillState}`);

    // Every visible button has an accessible name.
    const unnamed = await page.evaluate(() => [...document.querySelectorAll("button")].filter(b => b.offsetParent !== null).filter(b => !(b.getAttribute("aria-label") || b.textContent.trim() || b.title)).map(b => b.id || b.className));
    assert.deepEqual(unnamed, [], `buttons without accessible name: ${unnamed.join(", ")}`);

    // Missing KPI values render as "Veri yok", never as 0.
    await page.click('.top-nav [data-module="compare"]');
    await page.waitForTimeout(800);
    const kpis = await page.$$eval("#metricStrip article b", nodes => nodes.map(n => n.textContent.trim()));
    assert(kpis.every(text => text !== "0" && text !== "0,00"), `KPI strip shows a zero placeholder: ${kpis.join(" | ")}`);

    assert.deepEqual(errors, [], `page errors: ${errors.join(" | ")}`);
    console.log("keyboard + a11y regression: ok");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
