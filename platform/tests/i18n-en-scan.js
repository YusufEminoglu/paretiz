/* TR/EN kapsama taraması (gerçek Chromium): kayıtlı "en" seçimiyle ana harita ekranı (beş görev sekmesi,
 * keşifsel araç ve altlık menüleri, kısayol penceresi) ve yöntem kılavuzu açılır; görünür DOM metni ile
 * görünür öğelerin title/aria-label/placeholder öznitelikleri Türkçeye özgü harf (ç ğ ı İ ö ş ü) için
 * taranır. Yer adları (İzmir, Karşıyaka, mahalle adları) ve özel adlar (PARETİZ, DİRİ, İBB) izinlidir;
 * mahalle adları API'nin mahalle katmanından okunur. Yöntem kılavuzu İngilizce başlık, KaTeX ile
 * işlenmiş denklemler ve makale terimleriyle açılmalıdır. Dış istek ve sayfa hatası olmamalı. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const baseUrl = process.env.PARKOPT_SMOKE_URL || "http://127.0.0.1:8765";
const outDir = path.resolve(__dirname, "..", ".local", "visual-qa");
const TILE_HOSTS = ["server.arcgisonline.com", "tile.openstreetmap.org", "s3.amazonaws.com"];
const TURKISH = /[çğıİöşüÇĞÖŞÜ]/;
// Proper names that keep their Turkish spelling in English text (districts of the İzmir FUR, agencies, platforms).
const ALLOW = new Set([
  "İzmir", "İZMİR", "PARETİZ", "DİRİ", "İBB", "Balçova", "Bayraklı", "Bornova", "Buca", "Çiğli", "Gaziemir", "Güzelbahçe",
  "Karabağlar", "Karşıyaka", "Konak", "Narlıdere", "Yer-Sis", "TÜBİTAK", "Türkiye", "Türkçe", "TR"
]);

/** Visible text tokens and visible-element attribute values that still carry Turkish-only letters. */
async function turkishLeftovers(page, scope = "body", allow = ALLOW) {
  const found = await page.evaluate(({ scope, pattern }) => {
    const re = new RegExp(pattern);
    const root = document.querySelector(scope) || document.body;
    const visible = el => {
      if (!el || el.closest("[hidden], [aria-hidden='true'], .katex-mathml, script, style, template, noscript")) return false;
      const box = el.getBoundingClientRect(); const cs = getComputedStyle(el);
      return box.width > 0 && box.height > 0 && cs.visibility !== "hidden" && cs.display !== "none" && Number(cs.opacity) > 0;
    };
    const out = [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = node.nodeValue.trim();
      if (text && re.test(text) && visible(node.parentElement)) out.push({ where: node.parentElement.id || node.parentElement.className || node.parentElement.tagName, text });
    }
    // CSS-generated labels (::before / ::after content) are visible text too
    root.querySelectorAll("*").forEach(el => {
      if (!visible(el)) return;
      for (const pseudo of ["::before", "::after"]) {
        const content = getComputedStyle(el, pseudo).content;
        if (content && content !== "none" && re.test(content)) out.push({ where: `${el.id || el.className}${pseudo}`, text: content });
      }
    });
    root.querySelectorAll("[title], [aria-label], [placeholder]").forEach(el => {
      if (!visible(el)) return;
      for (const attr of ["title", "aria-label", "placeholder"]) {
        const value = el.getAttribute(attr);
        if (value && re.test(value)) out.push({ where: `${el.id || el.tagName}@${attr}`, text: value });
      }
    });
    return out;
  }, { scope, pattern: TURKISH.source });
  return found
    .map(item => ({ ...item, words: item.text.split(/[^\p{L}\p{N}-]+/u).filter(w => TURKISH.test(w) && !allow.has(w) && !allow.has(w.replace(/[-’'].*$/, ""))) }))
    .filter(item => item.words.length);
}

async function placeNames(page) {
  // Neighbourhood (mahalle) and district names are proper nouns; read them from the served layer, not from a hand list.
  return page.evaluate(async () => {
    const names = new Set();
    try {
      const response = await fetch("/api/v1/map/layer/mahalle?limit=2000", { headers: { Accept: "application/json" } });
      if (response.ok) {
        const data = await response.json();
        (data.features || []).forEach(f => Object.values(f.properties || {}).forEach(v => { if (typeof v === "string" && v.length < 60) v.split(/[^\p{L}\p{N}-]+/u).forEach(w => w && names.add(w)); }));
      }
    } catch (_) { /* no names: the static allowlist still applies */ }
    return [...names];
  });
}

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  const errors = [];
  const external = [];
  try {
    const context = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
    await context.addInitScript(() => { try { localStorage.setItem("paretiz_lang", "en"); localStorage.removeItem("paretiz_visible_layers"); } catch (_) {} });
    const page = await context.newPage();
    page.on("pageerror", e => errors.push(e.message));
    page.on("console", m => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errors.push(`console: ${m.text()}`); });
    page.on("request", r => { const u = new URL(r.url()); if (!["127.0.0.1", "localhost"].includes(u.hostname) && !/^(data|blob)/.test(u.protocol) && !TILE_HOSTS.some(h => u.hostname.endsWith(h))) external.push(r.url()); });

    await page.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded" });
    await page.waitForFunction(() => /Local API connected/.test(document.querySelector("#apiStatus")?.textContent || ""), null, { timeout: 45000 });
    assert.equal(await page.evaluate(() => document.documentElement.lang), "en");
    const allow = new Set([...ALLOW, ...(await placeNames(page))]);
    const leftovers = [];
    const scan = async (label, scope) => {
      await page.waitForTimeout(900);
      for (const item of await turkishLeftovers(page, scope, allow)) leftovers.push(`[${label}] ${item.where}: ${item.text.slice(0, 140)}`);
    };

    for (const module of ["scene", "mahalle", "pilot", "compare", "gates"]) {
      await page.click(`.top-nav [data-module="${module}"]`);
      await scan(module);
    }
    await page.click('.top-nav [data-module="scene"]');
    await page.click("#btnSpatialToolsHub");
    await scan("tools-menu", "#spatialToolsHubMenu");
    await page.keyboard.press("Escape");
    await page.click("#btnBasemapDropdown");
    await scan("basemap-menu", "#basemapDropdownMenu");
    await page.keyboard.press("Escape");
    await page.click("#shortcutsOpen");
    await scan("shortcuts", "#shortcutsDialog");
    await page.keyboard.press("Escape");
    // missing values read "No data" in English
    const badges = await page.$$eval(".veri-yok", nodes => nodes.map(n => n.textContent.trim()));
    assert(badges.every(text => text === "No data"), `missing-value badges in English: ${[...new Set(badges)].join(", ")}`);
    await page.screenshot({ path: path.join(outDir, "i18n-main-en.png") });

    // switching to Turkish re-renders the map screen chrome without a reload
    await page.click("#langToggle");
    await page.waitForFunction(() => document.documentElement.lang === "tr");
    await page.waitForFunction(() => /Yerel API bağlı/.test(document.querySelector("#apiStatus")?.textContent || ""));
    assert.equal((await page.textContent('.top-nav [data-module="gates"] strong')).trim(), "Doğrula");
    await page.click("#langToggle");
    await page.waitForFunction(() => document.documentElement.lang === "en");
    assert.equal((await page.textContent('.top-nav [data-module="gates"] strong')).trim(), "Validate");

    // --- methodology manual in English (same stored choice, same table)
    const manual = await context.newPage();
    manual.on("pageerror", e => errors.push(`yontem: ${e.message}`));
    manual.on("request", r => { const u = new URL(r.url()); if (!["127.0.0.1", "localhost"].includes(u.hostname) && !/^(data|blob)/.test(u.protocol)) external.push(r.url()); });
    await manual.goto(`${baseUrl}/yontem.html`, { waitUntil: "domcontentloaded" });
    await manual.waitForFunction(() => document.documentElement.dataset.mathRendered === "true" && document.documentElement.dataset.i18nApplied === "en", null, { timeout: 30000 });
    await manual.waitForFunction(() => document.querySelectorAll("#refList li").length > 0, null, { timeout: 30000 });
    assert.equal(await manual.evaluate(() => document.documentElement.lang), "en");
    assert(/methodology/i.test(await manual.title()), "English page title");
    assert((await manual.locator(".katex").count()) > 5, "equations rendered by the local KaTeX");
    assert.equal(await manual.locator(".katex-error").count(), 0, "no KaTeX errors");
    const text = await manual.textContent("body");
    for (const term of ["unmet vulnerability-weighted demand", "mean network cost per served person", "relative cost proxy",
                        "Pareto front", "hypervolume", "conditional value-at-risk"]) {
      assert(text.toLowerCase().includes(term.toLowerCase()), `methodology uses the papers' term "${term}"`);
    }
    for (const item of await turkishLeftovers(manual, "body", allow)) leftovers.push(`[yontem] ${item.where}: ${item.text.slice(0, 140)}`);
    await manual.screenshot({ path: path.join(outDir, "i18n-yontem-en.png"), fullPage: false });

    assert.deepEqual(leftovers, [], `untranslated visible strings in English mode:\n${leftovers.join("\n")}`);
    assert.deepEqual(external, [], "no external request");
    assert.deepEqual(errors, [], "no page errors");
    console.log("i18n-en-scan: OK");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
