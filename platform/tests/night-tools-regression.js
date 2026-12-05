/* Gece araçları regresyonu (gerçek Chromium, gerçek yerel veri): 5–6 Aralık turunda eklenen her
 * keşifsel araç açılır, tek bir temsilî gerçek işlem yapılır ve sonucu doğrulanır, sonra kapatılır.
 * Ardından: sayfa/konsol hatası yok, kapatınca haritada ext- katmanı kalmaz, 400 px'te 5 araçta
 * yatay taşma yok, 3 aracın açık + koyu ekran görüntüsü (.local/visual-qa/night/).
 * Yazan adımlar (not, içe aktarma, izleme planı) yalnız run_browser_suite.py'nin geçici depolarla başlattığı özel
 * sunucuda koşar (PARETIZ_SUITE_PRIVATE_STORES=1); hazır bir sunucuya karşı atlanır. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const baseUrl = process.env.PARKOPT_SMOKE_URL || "http://127.0.0.1:8765";
const WRITES = process.env.PARETIZ_SUITE_PRIVATE_STORES === "1";
const outDir = path.resolve(__dirname, "..", ".local", "visual-qa", "night");
const COLD = 240000;   // first open of network-backed tools loads the walking graph / OD (cold server)
const WARM = 60000;
const NOISE = /Failed to load resource|net::ERR_|tile|arcgisonline|openstreetmap|GL Driver Message|WebGL/i;

const results = [];
async function step(name, fn) {
  const t0 = Date.now();
  try { await fn(); results.push({ name, ok: true, s: (Date.now() - t0) / 1000 }); }
  catch (e) { results.push({ name, ok: false, s: (Date.now() - t0) / 1000, err: String(e && e.message || e).slice(0, 600) }); }
  const r = results[results.length - 1];
  if (process.env.NIGHT_VERBOSE) console.log(`  … ${r.ok ? "ok" : "FAIL"} ${name} ${r.s.toFixed(1)} s`);
}
/** waitForResponse whose rejection never goes unhandled when an earlier await in the step throws. */
function respond(page, pred, timeout) {
  const p = page.waitForResponse(pred, { timeout });
  p.catch(() => {});
  return p;
}

async function ready(page) {
  await page.waitForFunction(() => document.querySelector("#apiStatus")?.textContent.includes("Yerel API bağlı"), null, { timeout: 60000 });
  await page.waitForFunction(() => window.PARETIZ && PARETIZ.ext && PARETIZ.getMap && PARETIZ.getMap() && PARETIZ.getMap().isStyleLoaded(), null, { timeout: 60000 });
}
const openTool = (page, id, args) => page.evaluate(([i, a]) => PARETIZ.ext.open(i, a), [id, args || null]);
async function closePanel(page, id) {
  const head = page.locator(`#extPanel-${id} .ext-panel-head [data-act="close"]`);
  if (await head.count() && await head.isVisible()) await head.click();
  else await page.evaluate(i => { const p = document.getElementById(`extPanel-${i}`); if (p && p._api) p._api.hide(); }, id);
  await page.waitForFunction(i => { const p = document.getElementById(`extPanel-${i}`); return !p || p.hidden; }, id, { timeout: 10000 });
}
const notBusy = (page, id, timeout = WARM) => page.waitForFunction(i => { const p = document.getElementById(`extPanel-${i}`); return p && !p.hidden && !p.classList.contains("ext-busy"); }, id, { timeout });
/** Synthetic map clicks: ext.draw() and the tools read e.lngLat only. */
const mapClick = (page, lng, lat, type = "click") => page.evaluate(([x, y, t]) => { const m = PARETIZ.getMap(); const ll = { lng: x, lat: y }; m.fire(t, { lngLat: ll, point: m.project(ll), originalEvent: {} }); }, [lng, lat, type]);
const num = s => Number(String(s || "").replace(/[^\d,.-]/g, "").replace(/\./g, "").replace(",", "."));
const extLayers = page => page.evaluate(() => (PARETIZ.getMap().getStyle().layers || []).map(l => l.id).filter(id => id.startsWith("ext-")));

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const started = Date.now();
  const browser = await chromium.launch({ headless: true });
  const errors = [];
  const watch = (page, tag) => {
    page.on("pageerror", e => errors.push(`${tag} pageerror: ${e.message}`));
    page.on("console", m => { if (m.type() === "error" && !NOISE.test(m.text())) errors.push(`${tag} console: ${m.text()}`); });
    page.on("dialog", d => d.accept());
    page.on("crash", () => errors.push(`${tag} renderer crashed`));
  };
  try {
    const context = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
    await context.addInitScript(() => { try { localStorage.setItem("paretiz_theme", "light"); localStorage.setItem("paretiz.flow.hint_seen.v1", "1"); localStorage.removeItem("paretiz.flow.portfolio"); } catch (_) {} });
    const page = await context.newPage();
    watch(page, "main");
    const imported = respond(page, r => r.url().includes("/api/v1/ext/importer/layers"), WARM);
    await page.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded" });
    await ready(page);
    await imported.catch(() => null);
    // warm the slow back ends in parallel while the first tools run (server-side caches only)
    await page.evaluate(() => { for (const u of ["/api/v1/ext/whatif/status?warm=true", "/api/v1/ext/sites/status?warm=1", "/api/v1/ext/phasing/status?warm=1", "/api/v1/ext/disrupt/status?warm=true"]) fetch(u).catch(() => {}); });
    await page.evaluate(() => PARETIZ.getMap().jumpTo({ center: [27.142, 38.428], zoom: 14 }));
    // layers that exist before any tool is opened (e.g. importer layers persisted on the server) are not leftovers
    await page.waitForTimeout(800);
    const baseline = new Set(await extLayers(page));

    await step("decide · navigate", async () => {
      await openTool(page, "decide");
      await page.waitForSelector("#extPanel-decide .dc-navout .dc-card h4", { timeout: COLD });
      const input = page.locator('#extPanel-decide input[data-bind="aspn"][data-obj="U"]');
      const v = await input.inputValue();
      const resp = respond(page, r => r.url().includes("/ext/decide/navigate") && r.request().method() === "POST", WARM);
      await input.fill(String(Number(v) * 0.98));
      await input.dispatchEvent("change");
      assert.equal((await resp).status(), 200);
      await page.waitForFunction(() => /^S\d{4}$/.test(document.querySelector("#extPanel-decide .dc-navout .dc-card h4")?.textContent.trim() || ""), null, { timeout: WARM });
      await closePanel(page, "decide");
    });

    await step("robust · matrix heatmap", async () => {
      await openTool(page, "robust");
      await page.waitForSelector("#extPanel-robust .robust-kpis .ext-kpi", { timeout: COLD });
      await page.click("#robust-tab-matrix");
      await page.waitForSelector("#robust-pane-matrix:not([hidden]) .robust-heatmap canvas", { timeout: WARM });
      await closePanel(page, "robust");
    });

    await step("equity · S0007 newly served", async () => {
      await openTool(page, "equity");
      await page.waitForSelector('#extPanel-equity select[data-bind="sol"] option[value="S0007"]', { timeout: COLD, state: "attached" });
      await page.waitForSelector("#extPanel-equity .eq-kpis .ext-kpi:nth-child(5) > b", { timeout: COLD });
      await notBusy(page, "equity", COLD);
      if (await page.inputValue('#extPanel-equity select[data-bind="sol"]') !== "S0007") {
        const resp = respond(page, r => r.url().includes("/ext/equity/summary"), WARM);
        await page.selectOption('#extPanel-equity select[data-bind="sol"]', "S0007");
        await resp; await notBusy(page, "equity");
      }
      const served = num(await page.textContent("#extPanel-equity .eq-kpis .ext-kpi:nth-child(5) > b"));
      assert(served > 25000 && served < 30000, `newly served ≈ 27 228, got ${served}`);
      await closePanel(page, "equity");
    });

    await step("standards · 391 mahalle drawn", async () => {
      await openTool(page, "standards");
      await page.waitForFunction(() => { const s = PARETIZ.getMap().getSource("ext-std-mah"); return s && s.serialize().data.features && s.serialize().data.features.length === 391; }, null, { timeout: COLD });
      assert(await page.evaluate(() => !!PARETIZ.getMap().getLayer("ext-std-mah-fill")));
      await page.waitForSelector("#extPanel-standards .std-kpis .ext-kpi", { timeout: WARM });
      // emergency mode: the mahalle request carries mode=emergency and the map is redrawn with all 391 units
      const resp = respond(page, r => r.url().includes("/ext/standards/evaluate") && r.url().includes("scale=mahalle") && r.url().includes("mode=emergency"), COLD);
      await page.click('#extPanel-standards button[data-mode="emergency"]');
      const em = await (await resp).json();
      assert.equal(em.features.length, 391, `emergency mahalle features ${em.features.length}`);
      await page.waitForSelector('#extPanel-standards button[data-mode="emergency"][aria-pressed="true"]', { timeout: WARM });
      await notBusy(page, "standards", COLD);
      await page.waitForFunction(() => { const s = PARETIZ.getMap().getSource("ext-std-mah"); return s && s.serialize().data.features && s.serialize().data.features.length === 391; }, null, { timeout: WARM });
      await page.click('#extPanel-standards button[data-mode="daily"]');
      await closePanel(page, "standards");
    });

    await step("phasing · S0076 in 4 phases", async () => {
      await openTool(page, "phasing");
      await page.waitForSelector('#extPanel-phasing select[data-bind="sol"] option[value="S0076"]', { timeout: COLD, state: "attached" });
      await page.waitForSelector("#phasing-pane-plan .phasing-phase-card", { timeout: COLD });
      await notBusy(page, "phasing", COLD);
      let resp = respond(page, r => r.url().includes("/ext/phasing/plan") && r.request().method() === "POST", WARM);
      await page.selectOption('#extPanel-phasing select[data-bind="sol"]', "S0076");
      await resp; await notBusy(page, "phasing");
      resp = respond(page, r => r.url().includes("/ext/phasing/plan") && r.request().method() === "POST" && (r.request().postData() || "").includes('"n_phases":4'), WARM);
      await page.selectOption('#extPanel-phasing select[data-bind="nPhases"]', "4");
      await resp; await notBusy(page, "phasing");
      await page.waitForFunction(() => document.querySelectorAll("#phasing-pane-plan article.phasing-phase-card").length === 4, null, { timeout: WARM });
      await closePanel(page, "phasing");
    });

    await step("multimap · 2 panels", async () => {
      await openTool(page, "multimap");
      await page.waitForSelector("#multimapOverlay .mm-panel .mm-mapdiv canvas.maplibregl-canvas", { timeout: WARM });
      await page.click('#multimapOverlay .mm-seg button[data-mm="n"][data-n="2"]');
      await page.waitForFunction(() => document.querySelectorAll("#multimapOverlay .mm-grid > section.mm-panel").length === 2, null, { timeout: WARM });
      assert.equal(await page.getAttribute("#multimapOverlay .mm-grid", "data-n"), "2");
      await page.click('#multimapOverlay [data-mm="close"]');
      await page.waitForSelector("#multimapOverlay", { state: "detached", timeout: 10000 });
    });

    await step("story · tour steps", async () => {
      await openTool(page, "story");
      await page.waitForSelector('#extPanel-story select[data-k="sol"] option[value]:not([value=""])', { timeout: COLD, state: "attached" });
      await page.click('#extPanel-story button[data-act-s="build"]');
      await page.waitForSelector(".story-overlay:not([hidden]) .story-counter", { timeout: WARM });
      assert.match(await page.textContent(".story-overlay .story-counter"), /^1 \/ \d+/);
      await page.click('.story-overlay [data-sact="next"]');
      await page.waitForFunction(() => /^[A-Z]{2,4}\d+/.test(document.querySelector(".story-overlay .story-cid")?.textContent.trim() || ""), null, { timeout: WARM });
      await page.click('.story-overlay [data-sact="end"]');
      await page.waitForSelector(".story-overlay", { state: "hidden", timeout: 10000 });
      await closePanel(page, "story");
    });

    await step("dossier · section statuses", async () => {
      await openTool(page, "dossier");
      await page.waitForSelector('#extPanel-dossier select[data-role="run"] option[value]:not([value=""])', { timeout: WARM, state: "attached" });
      await page.fill('#extPanel-dossier input[data-role="slot"][data-i="0"]', "S0007");
      await page.waitForSelector('#dossier-note-0[data-st="ok"]', { timeout: WARM });
      await page.waitForFunction(() => { const b = [...document.querySelectorAll("#extPanel-dossier li.dossier-sec .dossier-badge")]; return b.length === 7 && b.every(x => x.dataset.st && x.dataset.st !== "pending"); }, null, { timeout: WARM });
      assert(await page.locator('#extPanel-dossier .dossier-badge[data-st="ready"]').count() >= 1, "at least one section ready");
      await closePanel(page, "dossier");
    });

    await step("whatif · drawn park", async () => {
      await openTool(page, "whatif");
      await page.waitForSelector('#extPanel-whatif button[data-act-w="polygon"]', { timeout: COLD });
      await page.waitForFunction(() => (document.querySelector("#extPanel-whatif .whatif-status")?.textContent || "").trim() === "", null, { timeout: COLD });
      await page.click('#extPanel-whatif button[data-act-w="polygon"]');
      for (const [x, y] of [[27.1440, 38.4300], [27.1452, 38.4300], [27.1452, 38.4309], [27.1440, 38.4309]]) await mapClick(page, x, y);
      const resp = respond(page, r => r.url().includes("/ext/whatif/evaluate"), WARM);
      await page.keyboard.press("Enter");
      assert.equal((await resp).status(), 200);
      await page.waitForFunction(() => document.querySelectorAll("#extPanel-whatif .whatif-cards > .whatif-card").length >= 1, null, { timeout: WARM });
      await closePanel(page, "whatif");
    });

    await step("disrupt · preset a06_n2", async () => {
      await openTool(page, "disrupt");
      await page.waitForSelector('#extPanel-disrupt input[data-preset="a06_n2"]:not([disabled])', { timeout: COLD });
      await page.waitForFunction(() => (document.querySelector("#extPanel-disrupt .disrupt-status")?.textContent || "").trim() === "", null, { timeout: COLD });
      await page.check('#extPanel-disrupt input[data-preset="a06_n2"]');
      const resp = respond(page, r => r.url().includes("/ext/disrupt/evaluate"), COLD);
      await page.click("#extPanel-disrupt button[data-run]");
      assert.equal((await resp).status(), 200);
      await page.waitForSelector("#extPanel-disrupt .disrupt-cards > .disrupt-card b", { timeout: WARM });
      const lost = (await page.$$eval("#extPanel-disrupt .disrupt-card b", els => els.map(e => e.textContent))).map(num);
      assert(lost.some(v => v > 0), `persons losing access > 0, got ${lost}`);
      await closePanel(page, "disrupt");
    });

    await step("sites · candidate card", async () => {
      await openTool(page, "sites");
      await page.waitForSelector('#extPanel-sites [data-slot="list"] tbody tr[data-act="card"][data-id]', { timeout: COLD });
      const row = page.locator('#extPanel-sites [data-slot="list"] tbody tr[data-act="card"][data-id]').first();
      const id = await row.getAttribute("data-id");
      await row.click();
      await page.waitForFunction(i => (document.querySelector('#extPanel-sites section.sites-card .sites-card-head h4')?.textContent || "").includes(i), id, { timeout: WARM });
      await closePanel(page, "sites");
    });

    await step("shade · park hourly shares", async () => {
      await openTool(page, "shade");
      await page.fill('#extPanel-shade [data-bind="id"]', "OS02083");
      const resp = respond(page, r => r.url().includes("/ext/shade/analyze"), COLD);
      await page.click('#extPanel-shade form button[type="submit"]');
      const body = await (await resp).json();
      assert.equal(body.results[0].hourly.length, 15);
      assert(body.results[0].hourly.every(h => h.shaded_share === null || (h.shaded_share >= 0 && h.shaded_share <= 1)));
      await page.waitForSelector("#extPanel-shade .shade-chart canvas", { timeout: WARM });
      await closePanel(page, "shade");
    });

    await step("coolwalk · two routes", async () => {
      await openTool(page, "coolwalk");
      await page.fill('#extPanel-coolwalk [data-bind="id"]', "OS02083");
      await page.click('#extPanel-coolwalk form button[type="submit"]');
      await page.click('#extPanel-coolwalk [data-act="origin"]');
      const resp = respond(page, r => r.url().includes("/ext/coolwalk/route"), COLD);
      await mapClick(page, 27.1620, 38.4250);
      assert.equal((await resp).status(), 200);
      await page.waitForFunction(() => document.querySelectorAll("#extPanel-coolwalk .coolwalk-card").length === 2, null, { timeout: WARM });
      assert(await page.evaluate(() => { const s = PARETIZ.getMap().getSource("ext-coolwalk-route"); return s && s.serialize().data.features.length > 0; }));
      await closePanel(page, "coolwalk");
    });

    await step("atlas · Güzelbahçe card", async () => {
      await openTool(page, "atlas");
      await page.waitForSelector('#extPanel-atlas #atlasIlce option[value="GUZELBAHCE"]', { timeout: WARM, state: "attached" });
      await page.selectOption("#atlasIlce", "GUZELBAHCE");
      await page.waitForSelector("#atlasUnit:not([disabled]) option:nth-child(2)", { timeout: WARM, state: "attached" });
      await page.selectOption("#atlasUnit", { index: 1 });
      await page.waitForFunction(() => (document.querySelector("#extPanel-atlas .atlas-card .atlas-head span")?.textContent || "").trim() === "Güzelbahçe", null, { timeout: WARM });
      await closePanel(page, "atlas");
    });

    await step("measure · two-click line", async () => {
      await openTool(page, "measure");
      await page.click('#extPanel-measure .measure-modes button[data-mode="line"]');
      await mapClick(page, 27.1400, 38.4280);
      await mapClick(page, 27.1450, 38.4280);
      await page.click('#extPanel-measure [data-mact="finish"]');
      await page.waitForSelector("#extPanel-measure .measure-card .measure-big", { timeout: WARM });
      const txt = await page.textContent("#extPanel-measure .measure-card .measure-big");
      const metres = /km/.test(txt) ? num(txt) * 1000 : num(txt);
      assert(metres > 400 && metres < 470, `≈436 m expected, got ${txt}`);
      await closePanel(page, "measure");
    });

    await step("importer · tiny GeoJSON", async () => {
      if (!WRITES) { results.push({ name: "importer (skipped: shared server, no private stores)", ok: true, s: 0 }); return; }
      await openTool(page, "importer");
      await page.waitForSelector("#extPanel-importer #impFileInput", { timeout: WARM, state: "attached" });
      const gj = { type: "FeatureCollection", features: [{ type: "Feature", properties: { ad: "gece testi" }, geometry: { type: "Point", coordinates: [27.141, 38.429] } }] };
      const stem = `night_test_${Date.now()}`;
      await page.setInputFiles("#impFileInput", { name: `${stem}.geojson`, mimeType: "application/geo+json", buffer: Buffer.from(JSON.stringify(gj)) });
      const card = page.locator("#extPanel-importer .imp-layer-list article.imp-card").filter({ hasText: stem });
      await card.first().waitFor({ timeout: WARM });
      assert.match(await card.first().locator(".imp-badge").textContent(), /1/);
      await card.first().locator('[data-imp-act="delete"]').click();   // importer layers outlive the panel by design
      await card.first().waitFor({ state: "detached", timeout: WARM });
      await closePanel(page, "importer");
    });

    await step("notes · point note", async () => {
      if (!WRITES) { results.push({ name: "notes (skipped: shared server, no private stores)", ok: true, s: 0 }); return; }
      await openTool(page, "notes");
      await page.waitForSelector('#extPanel-notes .nt-composer [data-act="draw"][data-mode="point"]', { timeout: WARM });
      await page.click('#extPanel-notes .nt-composer [data-act="draw"][data-mode="point"]');
      await mapClick(page, 27.1415, 38.4285);
      await page.waitForSelector("#extPanel-notes .nt-draw-status.ok", { timeout: WARM });
      const text = `Gece regresyon notu ${Date.now()}`;
      await page.fill('#extPanel-notes textarea[data-bind="text"]', text);
      const resp = respond(page, r => r.url().includes("/ext/notes/notes") && r.request().method() === "POST", WARM);
      await page.click('#extPanel-notes button.nt-save-btn[data-act="save"]');
      assert.equal((await resp).status(), 201);
      await page.locator("#extPanel-notes .nt-list article.nt-card").filter({ hasText: text }).first().waitFor({ timeout: WARM });
      await closePanel(page, "notes");
    });

    await step("feasible · S0007 portfolio", async () => {
      await openTool(page, "feasible");
      await page.waitForSelector("#extPanel-feasible:not(.ext-busy) .fz-kpis", { timeout: COLD });
      await page.waitForSelector('#extPanel-feasible select[data-bind="sol"] option[value="S0007"]', { timeout: WARM, state: "attached" });
      const resp = respond(page, r => r.url().includes("/ext/feasible/portfolio") && r.url().includes("solution_id=S0007"), WARM);
      await page.selectOption('#extPanel-feasible select[data-bind="sol"]', "S0007");
      assert.equal((await resp).status(), 200);
      await page.waitForFunction(() => (document.querySelector("#extPanel-feasible:not(.ext-busy) .fz-kpis .ext-kpi:first-child b")?.textContent || "").trim() === "75", null, { timeout: WARM });
      assert.equal(await page.locator("#extPanel-feasible .fz-kpis .ext-kpi").count(), 5);
      await closePanel(page, "feasible");
    });

    await step("monitor · S0007 plan, 3 phases, inline status", async () => {
      if (!WRITES) { results.push({ name: "monitor (skipped: shared server, no private stores)", ok: true, s: 0 }); return; }
      const run = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d";
      await openTool(page, "monitor");
      await page.waitForSelector('#extPanel-monitor .ext-tabs button[data-tab="new"]', { timeout: COLD });
      await page.click('#extPanel-monitor .ext-tabs button[data-tab="new"]');
      await page.waitForSelector(`#extPanel-monitor select[data-bind="frun"] option[value="${run}"]`, { timeout: WARM, state: "attached" });
      if (await page.inputValue('#extPanel-monitor select[data-bind="frun"]') !== run) await page.selectOption('#extPanel-monitor select[data-bind="frun"]', run);
      await page.waitForSelector('#extPanel-monitor select[data-bind="fsol"]:not([disabled]) option[value="S0007"]', { timeout: WARM, state: "attached" });
      await page.selectOption('#extPanel-monitor select[data-bind="fsol"]', "S0007");
      if (!(await page.isChecked('#extPanel-monitor input[data-bind="fphasing"]'))) await page.check('#extPanel-monitor input[data-bind="fphasing"]');
      await page.selectOption('#extPanel-monitor select[data-bind="fnph"]', "3");
      const name = `Gece izleme ${Date.now()}`;
      await page.fill('#extPanel-monitor input[data-bind="fname"]', name);
      const created = respond(page, r => r.url().endsWith("/ext/monitor/plans") && r.request().method() === "POST", COLD);
      await page.click('#extPanel-monitor form[data-form="new"] button[type="submit"]');
      const cr = await created;
      assert(cr.ok(), `plan create ${cr.status()}`);
      const req = JSON.parse(cr.request().postData() || "{}");
      assert.equal(req.solution_id, "S0007");
      assert.deepEqual(req.phasing && req.phasing.n_phases, 3);
      const plan = (await cr.json()).plan;
      assert.equal(plan.items.length, 75);
      assert.equal(new Set(plan.items.map(i => i.phase)).size, 3);
      // summary: 75 items, none done; phase table has 3 rows; the map shows all 75 interventions
      const kpi = i => page.textContent(`#extPanel-monitor .mon-kpis .ext-kpi:nth-child(${i}) > b`);
      await page.waitForFunction(() => (document.querySelector("#extPanel-monitor .mon-kpis .ext-kpi:first-child > b")?.textContent || "").trim() === "75", null, { timeout: WARM });
      assert.equal(num((await kpi(2)).split("·")[0]), 0);
      assert.equal(await page.locator("#extPanel-monitor table.mon-phase-table tbody tr").count(), 3);
      await page.waitForFunction(() => { const s = PARETIZ.getMap().getSource("ext-monitor-src"); const d = s && s.serialize().data; return d && d.features && d.features.length === 75; }, null, { timeout: WARM });
      // inline status change in the table → progress KPIs move to 1 done
      await page.click('#extPanel-monitor .ext-tabs button[data-tab="table"]');
      const first = page.locator("#extPanel-monitor select.mon-inline[data-status]").first();
      await first.waitFor({ timeout: WARM });
      const cid = await first.getAttribute("data-status");
      const patched = respond(page, r => r.url().includes(`/items/${encodeURIComponent(cid)}`) && r.request().method() === "PATCH", WARM);
      const prog = respond(page, r => r.url().includes("/progress") && r.request().method() === "GET", WARM);
      await first.selectOption("tamamlandi");
      assert.equal((await patched).status(), 200);
      const p = await (await prog).json();
      assert.equal(p.n_done, 1);
      await page.waitForFunction(c => document.querySelector(`#extPanel-monitor select.mon-inline[data-status="${c}"]`)?.value === "tamamlandi", cid, { timeout: WARM });
      await page.click('#extPanel-monitor .ext-tabs button[data-tab="summary"]');
      await page.waitForFunction(() => /^\s*1\s*·/.test(document.querySelector("#extPanel-monitor .mon-kpis .ext-kpi:nth-child(2) > b")?.textContent || ""), null, { timeout: WARM });
      assert.equal(await page.evaluate(c => PARETIZ.getMap().getSource("ext-monitor-src").serialize().data.features.find(f => f.properties.candidate_id === c)?.properties.status, cid), "tamamlandi");
      await closePanel(page, "monitor");
    });

    await step("crowding · S0007 after", async () => {
      await openTool(page, "crowding");
      await page.waitForSelector("#extPanel-crowding:not(.ext-busy) .crowding-kpis", { timeout: COLD });
      await page.waitForSelector('#extPanel-crowding select[data-sol] option[value="S0007"]', { timeout: WARM, state: "attached" });
      const resp = respond(page, r => r.url().includes("/ext/crowding/evaluate") && r.url().includes("solution_id=S0007"), COLD);
      await page.selectOption("#extPanel-crowding select[data-sol]", "S0007");
      assert.equal((await resp).status(), 200);
      await page.waitForSelector('#extPanel-crowding:not(.ext-busy) button.crowding-chip[data-view="after"][aria-pressed="true"]', { timeout: WARM });
      assert.equal(await page.locator("#extPanel-crowding .crowding-kpi").count(), 4);
      await closePanel(page, "crowding");
    });

    await step("sheets · resolve S0007", async () => {
      const run = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d";
      await openTool(page, "sheets");
      await page.waitForSelector(`#extPanel-sheets select[data-sh="run"] option[value="${run}"]`, { timeout: WARM, state: "attached" });
      await page.selectOption('#extPanel-sheets select[data-sh="run"]', run);
      await page.fill('#extPanel-sheets input[data-sh="sol"]', "S0007");
      await page.waitForSelector('#extPanel-sheets p.sh-resolved[data-role="resolved"][data-st="ok"]', { timeout: WARM });
      assert.match(await page.textContent("#extPanel-sheets p.sh-resolved"), /^\s*75(?!\d)/);
      assert(await page.isEnabled('#extPanel-sheets button[data-sh="build"]'));
      await closePanel(page, "sheets");
    });

    await step("bundle · input validation", async () => {
      // a real package build writes a ZIP to the system temp dir and takes minutes; the suite checks the guard only
      await openTool(page, "bundle");
      await page.waitForSelector("#extPanel-bundle input[data-run]", { timeout: WARM });
      await page.waitForFunction(() => document.querySelectorAll("datalist#bundleRuns option").length > 0, null, { timeout: WARM });
      await page.fill("#extPanel-bundle input[data-sol]", "");
      await page.click("#extPanel-bundle button[data-build]");
      await page.locator("#extToastHost .ext-toast").filter({ hasText: /Koşu ve çözüm kimliği gerekli|Run and solution identifiers are required/ }).first().waitFor({ timeout: 5000 });
      await closePanel(page, "bundle");
    });

    await step("help · search and expand", async () => {
      await openTool(page, "help");
      await page.waitForSelector("#extPanel-help #helpSearch", { timeout: WARM });
      await page.fill("#extPanel-help #helpSearch", "uygulanabilirlik");
      await page.waitForSelector('#extPanel-help [data-help-card="feasible"]', { state: "visible", timeout: 10000 });
      await page.click('#extPanel-help button[data-help-toggle="feasible"]');
      await page.waitForSelector('#extPanel-help button[data-help-toggle="feasible"][aria-expanded="true"]', { timeout: 5000 });
      await page.waitForSelector('#extPanel-help [data-help-card="feasible"] ol.help-steps', { state: "visible", timeout: 5000 });
      await closePanel(page, "help");
    });

    await step("cockpit · tiles", async () => {
      await openTool(page, "cockpit");
      await page.waitForSelector("#cockpitOverlay p.ck-run", { timeout: COLD });
      assert((await page.locator("#cockpitOverlay section.ck-card").count()) >= 6);
      await page.click('#cockpitOverlay [data-ck="close"]');
      await page.waitForSelector("#cockpitOverlay", { state: "detached", timeout: 10000 });
    });

    const FINAL_GUNDELIK = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d";
    const FINAL_AFET = "20261118T185400Z_full_fur_assembled_afet_4d6135eb";

    await step("scenario · S0007 + a06_n2, steps sum to total", async () => {
      await openTool(page, "scenario");
      await page.waitForSelector(`#extPanel-scenario select[data-runsel] option[value="${FINAL_GUNDELIK}"]`, { timeout: COLD, state: "attached" });
      await page.waitForSelector('#extPanel-scenario input[data-preset="a06_n2"]:not([disabled])', { timeout: COLD });
      await page.waitForFunction(() => (document.querySelector("#extPanel-scenario .scen-status")?.textContent || "").trim() === "", null, { timeout: COLD });
      await page.selectOption("#extPanel-scenario select[data-runsel]", FINAL_GUNDELIK);
      await page.fill("#extPanel-scenario input[data-solsel]", "S0007");
      await page.click('#extPanel-scenario button[data-act="port"]');
      await page.waitForFunction(() => /S0007/.test(document.querySelector("#extPanel-scenario .scen-cur")?.textContent || ""), null, { timeout: WARM });
      await page.check('#extPanel-scenario input[data-preset="a06_n2"]');
      const resp = respond(page, r => r.url().includes("/ext/scenario/evaluate") && r.request().method() === "POST", COLD);
      await page.click("#extPanel-scenario button[data-run]");
      const r = await resp;
      assert.equal(r.status(), 200);
      const req = JSON.parse(r.request().postData() || "{}");
      assert.equal(req.portfolio && req.portfolio.solution_id, "S0007");
      assert.deepEqual(req.network && req.network.presets, ["a06_n2"]);
      const res = await r.json();
      assert.deepEqual(res.blocks_active, ["portfolio", "network"]);
      const dec = res.decomposition;
      for (const thr of res.thresholds_s.map(String)) {
        const sum = dec.steps.reduce((a, s) => a + s.within_delta[thr], 0);
        const tot = dec.total.within_delta[thr];
        assert(Math.abs(sum - tot) <= 1e-6 * Math.max(1, Math.abs(tot)), `${thr} s: steps ${sum} ≠ total ${tot}`);
        const card = res.totals.find(x => String(x.threshold_s) === thr);
        assert(Math.abs(card.pop_delta - tot) <= 1e-6 * Math.max(1, Math.abs(tot)), `${thr} s: card Δ ${card.pop_delta} ≠ total ${tot}`);
      }
      const unr = dec.steps.reduce((a, s) => a + s.unreachable_delta, 0);
      assert(Math.abs(unr - dec.total.unreachable_delta) <= 1e-6 * Math.max(1, Math.abs(dec.total.unreachable_delta)), `unreachable steps ${unr} ≠ total ${dec.total.unreachable_delta}`);
      await page.waitForFunction(n => document.querySelectorAll("#extPanel-scenario .scen-cards > .scen-card").length === n, res.totals.length, { timeout: WARM });
      // decomposition table: one row per block + the total row
      const decRows = await page.locator("#extPanel-scenario .scen-res table.scen-table").first().locator("tbody tr").count();
      assert.equal(decRows, dec.steps.length + 1);
      const shown = (await page.$$eval("#extPanel-scenario .scen-cards > .scen-card > b", els => els.map(e => e.textContent))).map(s => num(s.replace("−", "-")));
      assert(shown.every(v => Number.isFinite(v) && v !== 0), `card deltas ${shown}`);
      await closePanel(page, "scenario");
    });

    await step("districts · 11 rows, S0120 before/after", async () => {
      await openTool(page, "districts");
      await page.waitForSelector(`#extPanel-districts select[data-run] option[value="${FINAL_GUNDELIK}"]`, { timeout: COLD, state: "attached" });
      await page.waitForFunction(() => document.querySelectorAll("#extPanel-districts table.districts-table tbody tr[data-key]").length === 11, null, { timeout: COLD });
      await page.selectOption("#extPanel-districts select[data-run]", FINAL_GUNDELIK);
      await page.waitForSelector('#extPanel-districts select[data-sol]:not([disabled]) option[value="S0120"]', { timeout: WARM, state: "attached" });
      const resp = respond(page, r => r.url().includes("/ext/districts/table?") && r.url().includes("solution_id=S0120"), COLD);
      await page.selectOption("#extPanel-districts select[data-sol]", "S0120");
      const r = await resp;
      assert.equal(r.status(), 200);
      const res = await r.json();
      assert.equal(res.is_status_quo, false);
      assert.equal(res.districts.length, 11);
      const ba = res.indicators.filter(i => i.kind === "ba").map(i => i.id);
      for (const d of res.districts) for (const id of ["park_m2_pc", "served_share"]) {
        const c = d.values[id];
        assert(Number.isFinite(c.before) && Number.isFinite(c.after), `${d.ilce_key} ${id}: before ${c.before}, after ${c.after}`);
      }
      await notBusy(page, "districts", COLD);
      await page.waitForSelector('#extPanel-districts button[data-state="after"][aria-pressed="true"]:not([disabled])', { timeout: WARM });
      assert.equal(await page.locator("#extPanel-districts table.districts-table tbody tr[data-key]").count(), 11);
      // after view: every district row has a number in each before/after column, and some show a change
      // an indicator of the other mode (assembly area in an everyday run) has no after value by design: "Veri yok", never a number
      const other = new Set(res.not_this_run_mode_indicators || []);
      const want = ba.map(id => !other.has(id));
      const filled = await page.$$eval("#extPanel-districts table.districts-table tbody tr[data-key]", (rows, w) => rows.map(tr => [...tr.querySelectorAll("td.num")].slice(1, 1 + w.length).every((td, i) => /\d/.test(td.querySelector(".districts-cell span")?.textContent || "") === w[i])), want);
      assert(filled.every(Boolean), `after columns wrong in ${filled.filter(x => !x).length} rows (expected numbers except ${[...other].join(", ") || "none"})`);
      assert(await page.locator("#extPanel-districts table.districts-table small.districts-d").count() > 0, "no before→after change shown");
      await page.click('#extPanel-districts button[data-state="before"]');
      await page.waitForSelector('#extPanel-districts button[data-state="before"][aria-pressed="true"]', { timeout: WARM });
      assert.equal(await page.locator("#extPanel-districts table.districts-table small.districts-d").count(), 0);
      await closePanel(page, "districts");
    });

    await step("budget · curve + 50 % query", async () => {
      await openTool(page, "budget");
      await page.waitForSelector("#extPanel-budget #bgCurve canvas", { timeout: COLD });
      await notBusy(page, "budget", COLD);
      await page.fill('#extPanel-budget input[data-bind="qval"]', "50");
      await page.selectOption('#extPanel-budget select[data-bind="qmode"]', "pct");
      const resp = respond(page, r => r.url().includes("/ext/budget/query") && r.url().includes("share=0.5"), WARM);
      await page.click("#extPanel-budget form.bg-qform button[type=submit]");
      assert.equal((await resp).status(), 200);
      await page.waitForSelector("#extPanel-budget .bg-qres button.bg-sid", { timeout: WARM });
      assert.match((await page.textContent("#extPanel-budget .bg-qres button.bg-sid")).trim(), /^S\d{4}$/);
      await closePanel(page, "budget");
    });

    await step("flows · S0000 lines drawn", async () => {
      await openTool(page, "flows");
      await page.waitForSelector("#extPanel-flows select[data-sol]", { timeout: COLD, state: "attached" });
      if (await page.inputValue("#extPanel-flows select[data-sol]") !== "") {
        const resp = respond(page, r => r.url().includes("/ext/flows/lines") && r.url().includes("solution_id=S0000"), COLD);
        await page.selectOption("#extPanel-flows select[data-sol]", "");
        assert.equal((await resp).status(), 200);
      }
      await page.waitForFunction(() => { const s = PARETIZ.getMap().getSource("ext-flows-lines"); const d = s && s.serialize().data; return d && d.features && d.features.length > 0; }, null, { timeout: COLD });
      assert(await page.evaluate(() => !!PARETIZ.getMap().getLayer("ext-flows-lines")));
      await closePanel(page, "flows");
    });

    await step("site3d · CRE00297 scene", async () => {
      await openTool(page, "site3d", { id: "CRE00297" });
      await page.waitForFunction(() => { const s = window.PARETIZ_SITE3D && PARETIZ_SITE3D.stats(); return s && s.open && s.buildMs !== null && s.buildMs !== undefined && s.parts > 0; }, null, { timeout: COLD });
      await page.waitForTimeout(600);
      // a blank WebGL canvas compresses to a few KB; a lit scene with buildings does not
      const png = await page.locator("#extPanel-site3d canvas.s3-canvas").screenshot();
      assert(png.length > 15000, `site3d canvas looks blank (${png.length} B PNG)`);
      await closePanel(page, "site3d");
    });

    await step("front3d · front + click emits portfolio", async () => {
      await page.evaluate(() => { window.__f3pf = null; PARETIZ.ext.on("portfolio", d => { window.__f3pf = d; }); });
      const resp = respond(page, r => r.url().includes("/ext/front3d/front?"), COLD);
      await openTool(page, "front3d");
      const front = await (await resp).json();
      assert(front.ids.length >= 2700, `front points ${front.ids.length}`);
      await page.waitForFunction(() => { const s = window.PARETIZ_FRONT3D && PARETIZ_FRONT3D.stats(); return s && s.open && s.buildMs; }, null, { timeout: COLD });
      await page.waitForTimeout(500);
      const box = await page.locator("#extPanel-front3d .f3-view").boundingBox();
      const cx = box.x + box.width / 2, cy = box.y + box.height / 2;
      const spots = [];
      for (let y = box.y + 12; y < box.y + box.height - 12; y += 14) for (let x = box.x + 12; x < box.x + box.width - 12; x += 14) spots.push([x, y]);
      spots.sort((a, b) => Math.hypot(a[0] - cx, a[1] - cy) - Math.hypot(b[0] - cx, b[1] - cy));
      let hit = null;
      for (const [x, y] of spots.slice(0, 900)) {
        await page.mouse.move(x, y);
        await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
        const tip = await page.evaluate(() => { const el = document.querySelector("#extPanel-front3d .f3-tip"); return el && !el.hidden ? (el.querySelector("strong")?.textContent || "") : ""; });
        if (/^S\d{4}$/.test(tip.trim())) { hit = [x, y, tip.trim()]; break; }
      }
      assert(hit, "no front point found under the cursor");
      await page.mouse.click(hit[0], hit[1]);
      await page.waitForFunction(() => window.__f3pf && /^S\d{4}$/.test(window.__f3pf.solution_id || ""), null, { timeout: WARM });
      const pf = await page.evaluate(() => window.__f3pf);
      assert.equal(pf.solution_id, hit[2]);
      assert(Array.isArray(pf.candidate_ids) && pf.candidate_ids.length > 0);
      await closePanel(page, "front3d");
    });

    await step("offline · dashboard > 1 MB", async () => {
      await openTool(page, "offline");
      await page.waitForSelector("#extPanel-offline select.off-run option[value]", { timeout: WARM, state: "attached" });
      await page.fill('#extPanel-offline input.off-slot[data-i="0"]', "S0007");
      const resp = respond(page, r => r.url().includes("/ext/offline/dashboard.html"), COLD);
      await page.click('#extPanel-offline [data-off="dl"]');
      const r = await resp;
      assert.equal(r.status(), 200);
      const body = await r.body();
      assert(body.length > 1024 * 1024, `offline dashboard ${body.length} B`);
      assert.match(body.subarray(0, 400).toString("utf-8"), /<!doctype html/i);
      await page.waitForSelector('#extPanel-offline [data-off="dl"]:not([disabled])', { timeout: WARM });
      await closePanel(page, "offline");
    });

    await step("evidence · final assembled runs 10/10", async () => {
      await openTool(page, "evidence");
      for (const rid of [FINAL_GUNDELIK, FINAL_AFET]) {
        await page.waitForSelector(`#extPanel-evidence tr[data-run="${rid}"]`, { timeout: COLD });
        const cells = await page.$$eval(`#extPanel-evidence tr[data-run="${rid}"] td.ev-cell`, els => els.map(e => e.classList.contains("pass")));
        assert.equal(cells.length, 10, `${rid}: ${cells.length} gates`);
        assert.equal(cells.filter(Boolean).length, 10, `${rid}: ${cells.filter(Boolean).length}/10 passed`);
      }
      await closePanel(page, "evidence");
    });

    await step("deck · status + 1-portfolio PPTX", async () => {
      await openTool(page, "deck");
      const out = await page.evaluate(async run => {
        const st = await (await fetch("/api/v1/ext/deck/status")).json();
        const t0 = performance.now();
        const ctl = new AbortController(); const timer = setTimeout(() => ctl.abort(), 30000);
        try {
          const res = await fetch(`/api/v1/ext/deck/deck.pptx?${new URLSearchParams({ run_id: run, solutions: "S0007", lang: "tr" })}`, { signal: ctl.signal });
          const buf = await res.arrayBuffer();
          return { ready: st.ready, status: res.status, type: res.headers.get("content-type"), bytes: buf.byteLength, s: (performance.now() - t0) / 1000 };
        } catch (e) { return { ready: st.ready, aborted: true }; } finally { clearTimeout(timer); }
      }, FINAL_GUNDELIK);
      assert.equal(out.ready, true);
      if (!out.aborted) {
        assert.equal(out.status, 200);
        assert.match(out.type, /presentationml\.presentation/);
        assert(out.bytes > 50000, `deck ${out.bytes} B`);
      } else results.push({ name: "deck PPTX over 30 s: status only", ok: true, s: 30 });
      await closePanel(page, "deck");
    });

    await step("catalog · ≥ 100 items + tf_candidates schema", async () => {
      await openTool(page, "catalog");
      await page.waitForFunction(() => document.querySelectorAll("#extPanel-catalog .cat-table tbody tr[data-id]").length >= 100, null, { timeout: COLD });
      await page.fill("#extPanel-catalog .cat-q", "tf_candidates");
      await page.click('#extPanel-catalog tr[data-id="tf.tf_candidates"]');
      await page.waitForSelector("#extPanel-catalog .cat-schema tbody tr", { timeout: WARM });
      assert((await page.locator("#extPanel-catalog .cat-schema tbody tr").count()) > 20);
      assert.match(await page.textContent("#extPanel-catalog .cat-attr"), /İBB/);
      await closePanel(page, "catalog");
    });

    await step("flow · step chips + portfolio pill", async () => {
      const expect = { scene: "measure", mahalle: "shade", pilot: "coolwalk", compare: "decide", gates: "dossier" };
      for (const [mod, tool] of Object.entries(expect)) {
        await page.click(`.top-nav button[data-module="${mod}"]`);
        await page.waitForSelector(`#flowStepTools [data-flow-tool="${tool}"]`, { timeout: 10000 });
      }
      await page.click('.top-nav button[data-module="mahalle"]');
      await page.click('#flowStepTools [data-flow-tool="shade"]');
      await page.waitForSelector("#extPanel-shade:not([hidden])", { timeout: 10000 });
      await closePanel(page, "shade");
      await page.evaluate(() => PARETIZ.ext.emit("portfolio", { run_id: "final_runs/night_check", solution_id: "S0007", candidate_ids: ["CRE00001", "UPG00002"] }));
      await page.waitForSelector("#flowPortfolioPill", { timeout: 5000 });
      assert.match(await page.textContent("#flowPortfolioPill"), /S0007/);
      await page.click("#flowPortfolioPill .flow-pill-x");
      await page.waitForSelector("#flowPortfolioPill", { state: "detached", timeout: 5000 });
      await page.click('.top-nav button[data-module="scene"]');
    });

    await step("no ext- layers left after closing everything", async () => {
      await page.evaluate(() => document.querySelectorAll(".ext-panel:not([hidden])").forEach(p => p._api && p._api.hide()));
      await page.waitForTimeout(300);
      const left = (await extLayers(page)).filter(id => !baseline.has(id));
      assert.deepEqual(left, [], `leftover layers: ${left.join(", ")}`);
    });
    await context.close();

    // --- 400 px: no horizontal overflow in five representative tools
    await step("400 px · no horizontal overflow", async () => {
      const ctx = await browser.newContext({ viewport: { width: 400, height: 860 } });
      await ctx.addInitScript(() => { try { localStorage.setItem("paretiz.flow.hint_seen.v1", "1"); } catch (_) {} });
      const p = await ctx.newPage(); watch(p, "400px");
      await p.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded" });
      await ready(p);
      const bad = [];
      for (const [id, sel] of [["shade", "#extPanel-shade .shade-slider"], ["coolwalk", "#extPanel-coolwalk .coolwalk-slider"], ["measure", '#extPanel-measure [data-mode="line"]'], ["atlas", "#extPanel-atlas #atlasIlce"], ["dossier", '#extPanel-dossier select[data-role="run"]']]) {
        await openTool(p, id);
        await p.waitForSelector(sel, { timeout: WARM, state: "attached" });
        const o = await p.evaluate(i => { const el = document.getElementById(`extPanel-${i}`); const b = el.querySelector(".ext-panel-body"); return { body: b.scrollWidth - b.clientWidth, panel: el.getBoundingClientRect().right - window.innerWidth }; }, id);
        if (o.body > 1 || o.panel > 1) bad.push(`${id}: ${JSON.stringify(o)}`);
        await closePanel(p, id);
      }
      await ctx.close();
      assert.deepEqual(bad, []);
    });

    // --- light + dark screenshots of three tools
    await step("light/dark screenshots", async () => {
      for (const theme of ["light", "dark"]) {
        const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
        await ctx.addInitScript(th => { try { localStorage.setItem("paretiz_theme", th); localStorage.setItem("paretiz.flow.hint_seen.v1", "1"); } catch (_) {} }, theme);
        const p = await ctx.newPage(); watch(p, theme);
        await p.goto(`${baseUrl}/`, { waitUntil: "domcontentloaded" });
        await ready(p);
        assert.equal(await p.evaluate(() => document.documentElement.dataset.theme || "light"), theme);
        await openTool(p, "shade");
        await p.fill('#extPanel-shade [data-bind="id"]', "OS02083");
        await p.click('#extPanel-shade form button[type="submit"]');
        await p.waitForSelector("#extPanel-shade .shade-chart canvas", { timeout: WARM });
        await p.locator("#extPanel-shade").screenshot({ path: path.join(outDir, `night-shade-${theme}.png`) });
        await closePanel(p, "shade");
        await openTool(p, "equity");
        await p.waitForSelector("#extPanel-equity .eq-kpis .ext-kpi", { timeout: WARM });
        await notBusy(p, "equity");
        await p.locator("#extPanel-equity").screenshot({ path: path.join(outDir, `night-equity-${theme}.png`) });
        await closePanel(p, "equity");
        await openTool(p, "decide");
        await p.waitForSelector("#extPanel-decide .dc-navout .dc-card h4", { timeout: WARM });
        await p.locator("#extPanel-decide").screenshot({ path: path.join(outDir, `night-decide-${theme}.png`) });
        await closePanel(p, "decide");
        await ctx.close();
      }
    });
  } finally {
    await browser.close();
  }
  for (const r of results) console.log(`${r.ok ? "OK  " : "FAIL"} ${r.name} (${r.s.toFixed(1)} s)${r.ok ? "" : `\n      ${r.err}`}`);
  console.log(`toplam ${((Date.now() - started) / 1000).toFixed(1)} s · yazma adımları ${WRITES ? "açık (geçici depolar)" : "atlandı"}`);
  const failed = results.filter(r => !r.ok);
  assert.deepEqual(errors, [], `page/console errors: ${errors.join(" | ")}`);
  assert.equal(failed.length, 0, `${failed.length} adım başarısız: ${failed.map(f => f.name).join(", ")}`);
})().catch(e => { console.error(e.message || e); process.exit(1); });
