/* PARETİZ ext module: crowding — Park Kapasite Baskısı / Park Capacity Pressure.
 *
 * Per park: persons the model assigned (Σ flow of the published, SHA-256 verified
 * allocation) against the capacity the model used, before (S0000) and after a published
 * portfolio. Map circles sized by assigned persons and coloured by load class, saturated
 * parks, load distribution, mahalle share of residents assigned to full parks.
 * The allocation is the model's capacity-constrained assignment, not visitor counts.
 * Backend: /api/v1/ext/crowding/* (api/extensions/crowding.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/crowding";
  const ID = "crowding";
  const PFX = "ext-crowding-";
  const COL = { lt50: "#6aa84f", "50_90": "#cf9836", "90_100": "#ef7d4f", full: "#b2182b", nd: "#8a8178" };
  const CLASSES = ["lt50", "50_90", "90_100", "full"];

  ext.strings({
    tr: {
      "crowding.title": "Park Kapasite Baskısı",
      "crowding.subtitle": "Parklara atanan nüfus ve kapasite: doluluk, dolu parklar, mahalle payı",
      "crowding.explain": "Atanan kişi, modelin kapasite kısıtlı atamasıdır (yayımlanmış ve SHA-256 ile doğrulanmış tahsis dosyası); gözlenen ziyaretçi sayısı değildir. Kapasite, modelin kullandığı sütundur.",
      "crowding.run": "Koşu (tahsis dosyası yayımlanmış)",
      "crowding.solution": "Portföy",
      "crowding.sq_only": "Yalnız mevcut durum (S0000)",
      "crowding.sol_opt": "{sid} · {n} aday",
      "crowding.from_event": "Karar Odası'ndan gelen portföy kullanılıyor: {sid}",
      "crowding.event_other_run": "Karar Odası'ndaki portföy ({run}) tahsis dosyası olan bir koşuya ait değil.",
      "crowding.view": "Görünüm",
      "crowding.view.before": "Önce (S0000)",
      "crowding.view.after": "Sonra (portföy)",
      "crowding.loading": "Tahsis dosyaları okunuyor…",
      "crowding.model": "Kapasite: {col} ({cand} adaylar için) · birim kişi · {rule}",
      "crowding.k.assigned": "atanan kişi",
      "crowding.k.cap": "toplam kapasite",
      "crowding.k.full": "dolu park",
      "crowding.k.share_full": "atananların dolu parklardaki payı",
      "crowding.k.missing": "kapasitesi sıfır ya da eksik (Veri yok)",
      "crowding.check": "Denetim: atanan toplam, sözleşmedeki hizmet edilen nüfustan {v} kişi farklı (yuvarlama).",
      "crowding.cls.lt50": "< %50",
      "crowding.cls.50_90": "%50–90",
      "crowding.cls.90_100": "%90–100",
      "crowding.cls.full": "Dolu",
      "crowding.cls.nd": "Kapasite Veri yok",
      "crowding.legend": "Daire alanı atanan kişiyle orantılı; renk doluluk sınıfı.",
      "crowding.h.dist": "Doluluk dağılımı (park sayısı)",
      "crowding.h.sat": "Dolu parklar (sonra)",
      "crowding.h.sat_before": "Dolu parklar (önce)",
      "crowding.h.mahalle": "Dolu parklara atanan sakinlerin payı (mahalle)",
      "crowding.h.new": "Portföyle açılan alanlar",
      "crowding.col.park": "Park",
      "crowding.col.assigned": "Atanan",
      "crowding.col.cap": "Kapasite",
      "crowding.col.load": "Doluluk",
      "crowding.col.cost": "Ort. süre sn",
      "crowding.col.place": "İlçe · mahalle",
      "crowding.col.before": "Önce",
      "crowding.col.after": "Sonra",
      "crowding.col.dpp": "Δ puan",
      "crowding.col.kind": "Tür",
      "crowding.kind.existing": "Mevcut",
      "crowding.kind.create": "Oluştur",
      "crowding.kind.upgrade": "İyileştir",
      "crowding.more": "İlk {n} gösteriliyor, toplam {m}.",
      "crowding.none": "Yok.",
      "crowding.csv": "CSV indir",
      "crowding.chart.before": "Önce",
      "crowding.chart.after": "Sonra",
      "crowding.upgrade_note": "İyileştir adayı modelde sıfır mevcut kapasiteli ayrı bir alandır; kapasitesinin tamamı kazançtır."
    },
    en: {
      "crowding.title": "Park Capacity Pressure",
      "crowding.subtitle": "Population assigned to parks against capacity: load, full parks, neighbourhood share",
      "crowding.explain": "Assigned persons are the model's capacity-constrained assignment (the published, SHA-256 verified allocation file), not observed visitor counts. Capacity is the column the model used.",
      "crowding.run": "Run (with published allocations)",
      "crowding.solution": "Portfolio",
      "crowding.sq_only": "Status quo only (S0000)",
      "crowding.sol_opt": "{sid} · {n} candidates",
      "crowding.from_event": "Using the portfolio from the Decision Room: {sid}",
      "crowding.event_other_run": "The Decision Room portfolio ({run}) is not from a run with published allocations.",
      "crowding.view": "View",
      "crowding.view.before": "Before (S0000)",
      "crowding.view.after": "After (portfolio)",
      "crowding.loading": "Reading allocation files…",
      "crowding.model": "Capacity: {col} ({cand} for candidates) · unit persons · {rule}",
      "crowding.k.assigned": "assigned persons",
      "crowding.k.cap": "total capacity",
      "crowding.k.full": "full parks",
      "crowding.k.share_full": "share of assigned persons in full parks",
      "crowding.k.missing": "with zero or missing capacity (No data)",
      "crowding.check": "Check: the assigned total differs from the served population in the contract by {v} persons (rounding).",
      "crowding.cls.lt50": "< 50%",
      "crowding.cls.50_90": "50–90%",
      "crowding.cls.90_100": "90–100%",
      "crowding.cls.full": "Full",
      "crowding.cls.nd": "Capacity No data",
      "crowding.legend": "Circle area is proportional to assigned persons; colour is the load class.",
      "crowding.h.dist": "Load distribution (number of parks)",
      "crowding.h.sat": "Full parks (after)",
      "crowding.h.sat_before": "Full parks (before)",
      "crowding.h.mahalle": "Share of residents assigned to full parks (neighbourhood)",
      "crowding.h.new": "Sites opened by the portfolio",
      "crowding.col.park": "Park",
      "crowding.col.assigned": "Assigned",
      "crowding.col.cap": "Capacity",
      "crowding.col.load": "Load",
      "crowding.col.cost": "Mean time s",
      "crowding.col.place": "District · neighbourhood",
      "crowding.col.before": "Before",
      "crowding.col.after": "After",
      "crowding.col.dpp": "Δ pts",
      "crowding.col.kind": "Type",
      "crowding.kind.existing": "Existing",
      "crowding.kind.create": "Create",
      "crowding.kind.upgrade": "Upgrade",
      "crowding.more": "Showing the first {n} of {m}.",
      "crowding.none": "None.",
      "crowding.csv": "Download CSV",
      "crowding.chart.before": "Before",
      "crowding.chart.after": "After",
      "crowding.upgrade_note": "In the model an upgrade candidate is a separate site with zero current capacity; its whole capacity is the gain."
    }
  });

  const S = { runs: [], run: null, sols: [], sol: "", view: "after", res: null, busy: false, event: null, model: null };
  let panelApi = null, bound = false, reqSeq = 0;
  const isOpen = () => panelApi && !panelApi.el.hidden;
  const num = (v, d = 0) => ext.fmt(v, d);
  const nd = () => `<span class="crowding-nd">${esc(t("ext.no_data"))}</span>`;
  const numOr = (v, d = 0) => (v === null || v === undefined || !Number.isFinite(+v)) ? nd() : esc(num(v, d));
  const pct = v => (v === null || v === undefined) ? nd() : esc(`${ext.lang() === "en" ? "" : "%"}${num(100 * v, 1)}${ext.lang() === "en" ? "%" : ""}`);
  const viewKey = () => (S.view === "before" || !S.res || S.res.is_status_quo) ? "before" : "after";

  ext.on("portfolio", d => {
    if (!d || !d.run_id || !d.solution_id) return;
    S.event = { run: String(d.run_id), sid: String(d.solution_id) };
    if (isOpen()) applyEvent();
  });

  async function applyEvent() {
    if (!S.event) return;
    if (!S.runs.some(r => r.run_id === S.event.run)) { render(); return; }
    if (S.run !== S.event.run) { S.run = S.event.run; await loadSolutions(); }
    if (S.sols.some(s => s.solution_id === S.event.sid)) { S.sol = S.event.sid; await evaluate(); } else render();
  }
  async function loadRuns() {
    try {
      const r = await ext.api(`${API}/runs`);
      S.runs = r.runs || [];
      if (r.provenance) panelApi.setProvenance(r.provenance);
      if (S.event && S.runs.some(x => x.run_id === S.event.run)) return applyEvent();
      if (!S.run && S.runs.length) { S.run = S.runs[0].run_id; await loadSolutions(); await evaluate(); }
      else render();
    } catch (e) { render(); ext.toast(t("ext.error", { msg: e.message }), 6000); }
  }
  async function loadSolutions() {
    if (!S.run) return;
    try {
      const r = await ext.api(`${API}/solutions?run_id=${encodeURIComponent(S.run)}`);
      S.sols = (r.solutions || []).filter(s => !s.status_quo);
      S.model = r.model || null;
      if (S.sol && !S.sols.some(s => s.solution_id === S.sol)) S.sol = "";
    } catch (e) { S.sols = []; ext.toast(t("ext.error", { msg: e.message }), 6000); }
    render();
  }
  async function evaluate() {
    if (!S.run) return;
    const seq = ++reqSeq;
    S.busy = true; panelApi.busy(true); render();
    try {
      const q = `run_id=${encodeURIComponent(S.run)}${S.sol ? `&solution_id=${encodeURIComponent(S.sol)}` : ""}`;
      const res = await ext.api(`${API}/evaluate?${q}`);
      if (seq !== reqSeq) return;
      S.res = res; if (res.provenance) panelApi.setProvenance(res.provenance);
    } catch (e) { if (seq === reqSeq) { S.res = null; ext.toast(t("ext.error", { msg: e.message }), 6000); } }
    finally { if (seq === reqSeq) { S.busy = false; panelApi.busy(false); render(); drawMap(); } }
  }

  /* ---------------- map ---------------- */
  function features() {
    const k = viewKey();
    return (S.res.facilities || []).filter(f => f.lon !== null && f[`assigned_${k}`] !== null && (f[`capacity_${k}`] !== null || f[`assigned_${k}`] > 0))
      .map(f => ({ type: "Feature", geometry: { type: "Point", coordinates: [f.lon, f.lat] },
        properties: { id: f.facility_id, a: f[`assigned_${k}`] || 0, _c: COL[f[`class_${k}`] || "nd"], cls: f[`class_${k}`] || "nd", newp: f.new_site ? 1 : 0 } }));
  }
  function drawMap() {
    ext.whenMap(m => {
      if (!isOpen()) return;
      if (!S.res) { ext.removeByPrefix(PFX); return; }
      ext.setGeoJSON(PFX + "pts", { type: "FeatureCollection", features: features() });
      ext.addLayerOnce({ id: PFX + "pts", type: "circle", source: PFX + "pts", paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, ["+", 1.5, ["*", 0.04, ["sqrt", ["get", "a"]]]], 15, ["+", 3, ["*", 0.12, ["sqrt", ["get", "a"]]]]],
        "circle-color": ["get", "_c"], "circle-opacity": 0.78,
        "circle-stroke-color": ["case", ["==", ["get", "newp"], 1], ext.isDark() ? "#ffffff" : "#2d2925", ext.isDark() ? "#1d1a17" : "#ffffff"],
        "circle-stroke-width": ["case", ["==", ["get", "newp"], 1], 2, 0.6] } });
      if (!m.__crowdingBound) {
        m.__crowdingBound = true;
        m.on("click", PFX + "pts", ev => {
          if (ext.isDrawing() || !ev.features || !ev.features.length) return;
          const id = ev.features[0].properties.id; const f = (S.res.facilities || []).find(x => x.facility_id === id); if (!f) return;
          const k = viewKey();
          const html = `<strong>${esc(f.facility_id)}</strong>${f.name ? ` · ${esc(ext.titleTR(f.name))}` : ""}<br>${esc(t("crowding.col.assigned"))}: ${numOr(f[`assigned_${k}`])} · ${esc(t("crowding.col.cap"))}: ${numOr(f[`capacity_${k}`])}<br>${esc(t("crowding.col.load"))}: ${pct(f[`load_${k}`])}`;
          new window.maplibregl.Popup({ closeButton: true, maxWidth: "260px" }).setLngLat(ev.lngLat).setHTML(html).addTo(m);
        });
      }
    });
  }

  /* ---------------- rendering ---------------- */
  function kpis(res) {
    const k = viewKey(), tt = res[`totals_${k}`];
    const card = (v, label) => `<div class="crowding-kpi"><b>${v}</b><span>${esc(label)}</span></div>`;
    return `<div class="crowding-kpis">${card(numOr(tt.assigned), t("crowding.k.assigned"))}${card(numOr(tt.capacity_total), t("crowding.k.cap"))}
      ${card(`${esc(num(tt.by_class.full, 0))} / ${esc(num(tt.facilities, 0))}`, t("crowding.k.full"))}${card(pct(tt.share_assigned_in_full_parks), t("crowding.k.share_full"))}</div>
      ${tt.capacity_missing ? `<p class="crowding-muted crowding-small">${esc(num(tt.capacity_missing, 0))} ${esc(t("crowding.k.missing"))}</p>` : ""}
      ${tt.served_check_diff !== null ? `<p class="crowding-muted crowding-small">${esc(t("crowding.check", { v: num(tt.served_check_diff, 2) }))}</p>` : ""}`;
  }
  function legend() {
    return `<div class="crowding-legend">${[...CLASSES, "nd"].map(c => `<span><i style="background:${COL[c]}"></i>${esc(t("crowding.cls." + c))}</span>`).join("")}</div>
      <p class="crowding-muted crowding-small">${esc(t("crowding.legend"))}</p>`;
  }
  function table(head, rows) {
    return `<div class="ext-table-wrap crowding-tw"><table class="ext-table crowding-table"><thead><tr>${head.map(h => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
  }
  function satTable(res) {
    const k = viewKey();
    const all = (res.facilities || []).filter(f => f[`class_${k}`] === "full").sort((a, b) => (b[`assigned_${k}`] || 0) - (a[`assigned_${k}`] || 0));
    if (!all.length) return `<p class="crowding-muted">${esc(t("crowding.none"))}</p>`;
    const top = all.slice(0, 60);
    return table([t("crowding.col.park"), t("crowding.col.assigned"), t("crowding.col.cap"), t("crowding.col.cost")], top.map(f => `<tr tabindex="0" data-fly="${esc(f.lon)},${esc(f.lat)}">
      <td class="crowding-place"><code>${esc(f.facility_id)}</code> ${esc(f.name ? ext.titleTR(f.name) : f.kind && f.kind !== "existing" ? t("crowding.kind." + f.kind) : "")}</td>
      <td class="num">${numOr(f[`assigned_${k}`])}</td><td class="num">${numOr(f[`capacity_${k}`])}</td><td class="num">${numOr(f[`mean_cost_${k}_s`])}</td></tr>`))
      + (all.length > top.length ? `<p class="crowding-muted crowding-small">${esc(t("crowding.more", { n: top.length, m: num(all.length, 0) }))}</p>` : "");
  }
  function newSites(res) {
    if (res.is_status_quo) return "";
    const rows = (res.facilities || []).filter(f => f.new_site).sort((a, b) => (b.assigned_after || 0) - (a.assigned_after || 0));
    if (!rows.length) return "";
    const hasUpg = rows.some(f => f.kind === "upgrade");
    return `<h5>${esc(t("crowding.h.new"))} (${esc(num(rows.length, 0))})</h5>${table([t("crowding.col.park"), t("crowding.col.kind"), t("crowding.col.assigned"), t("crowding.col.cap"), t("crowding.col.load")],
      rows.slice(0, 60).map(f => `<tr tabindex="0" data-fly="${esc(f.lon)},${esc(f.lat)}"><td><code>${esc(f.facility_id)}</code></td><td>${esc(f.kind ? t("crowding.kind." + f.kind) : t("ext.no_data"))}</td>
        <td class="num">${numOr(f.assigned_after)}</td><td class="num">${numOr(f.capacity_after)}</td><td class="num">${pct(f.load_after)}</td></tr>`))}
      ${hasUpg ? `<p class="crowding-muted crowding-small">${esc(t("crowding.upgrade_note"))}</p>` : ""}`;
  }
  function mahalleTable(res) {
    const rows = (res.mahalle || []).filter(m => m.share_full_after !== null).sort((a, b) => (b.share_full_after - a.share_full_after) || (b.pop - a.pop)).slice(0, 40);
    if (!rows.length) return `<p class="crowding-muted">${esc(t("crowding.none"))}</p>`;
    return table([t("crowding.col.place"), t("crowding.col.before"), t("crowding.col.after"), t("crowding.col.dpp")], rows.map(m => `<tr>
      <td class="crowding-place">${esc([m.ilce_ad, m.mahalle_ad].filter(Boolean).join(" · ") || ext.placeName(m.ilce, m.mahalle) || m.unit_id)}</td><td class="num">${pct(m.share_full_before)}</td><td class="num">${pct(m.share_full_after)}</td>
      <td class="num">${m.delta_pp === null ? nd() : Math.abs(m.delta_pp) < 0.05 ? "0" : esc((m.delta_pp > 0 ? "+" : "−") + num(Math.abs(m.delta_pp), 1))}</td></tr>`));
  }
  function drawChart(res) {
    const el = panelApi.body.querySelector(".crowding-chart"); if (!el) return;
    const hb = res.totals_before.histogram, ha = res.totals_after.histogram;
    const labels = hb.counts.map((_, i) => `${i * 10}–${(i + 1) * 10}`).concat([t("crowding.cls.full")]);
    const vb = hb.counts.concat([hb.full]), va = ha.counts.concat([ha.full]);
    ext.chart(el, th => ({
      grid: { left: 44, right: 10, top: 26, bottom: 46 },
      legend: { top: 0, textStyle: { color: th.text, fontSize: 11 }, data: res.is_status_quo ? [t("crowding.chart.before")] : [t("crowding.chart.before"), t("crowding.chart.after")] },
      tooltip: { trigger: "axis" },
      xAxis: { type: "category", data: labels, axisLabel: { color: th.muted, fontSize: 9.5, rotate: 40 }, name: "%", nameTextStyle: { color: th.muted } },
      yAxis: { type: "log", logBase: 10, min: 1, axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { lineStyle: { color: th.grid } } },
      series: [{ name: t("crowding.chart.before"), type: "bar", data: vb.map(v => v || null), itemStyle: { color: "#7a8b99" } }]
        .concat(res.is_status_quo ? [] : [{ name: t("crowding.chart.after"), type: "bar", data: va.map(v => v || null), itemStyle: { color: "#1f9b8e" } }])
    }));
  }
  function render() {
    if (!panelApi) return;
    const res = S.res;
    const runOpts = S.runs.map(r => `<option value="${esc(r.run_id)}" ${r.run_id === S.run ? "selected" : ""}>${esc(r.run_id)}</option>`).join("");
    const solOpts = `<option value="">${esc(t("crowding.sq_only"))}</option>` + S.sols.map(s => `<option value="${esc(s.solution_id)}" ${s.solution_id === S.sol ? "selected" : ""}>${esc(t("crowding.sol_opt", { sid: s.solution_id, n: s.n_selected }))}</option>`).join("");
    let ev = "";
    if (S.event) ev = S.runs.some(r => r.run_id === S.event.run) ? (S.sol === S.event.sid ? `<p class="crowding-event">${esc(t("crowding.from_event", { sid: S.event.sid }))}</p>` : "")
      : `<p class="crowding-muted crowding-small">${esc(t("crowding.event_other_run", { run: S.event.run }))}</p>`;
    const model = res ? res.model : S.model;
    panelApi.body.innerHTML = `<div class="crowding-root">
      <p class="crowding-intro">${esc(t("crowding.explain"))}</p>
      <label class="ext-field crowding-field"><span>${esc(t("crowding.run"))}</span><select data-run>${runOpts}</select></label>
      <label class="ext-field crowding-field"><span>${esc(t("crowding.solution"))}</span><select data-sol>${solOpts}</select></label>
      ${ev}
      ${model ? `<p class="crowding-muted crowding-small">${esc(t("crowding.model", { col: model.existing_col, cand: model.candidate_col, rule: ext.lang() === "en" ? model.rule_en : model.rule_tr }))}</p>` : ""}
      ${res && !res.is_status_quo ? `<div class="crowding-row"><span class="crowding-lbl">${esc(t("crowding.view"))}</span>${["before", "after"].map(v => `<button type="button" class="crowding-chip" data-view="${v}" aria-pressed="${S.view === v}">${esc(t("crowding.view." + v))}</button>`).join("")}</div>` : ""}
      ${S.busy ? `<p class="crowding-muted">${esc(t("crowding.loading"))}</p>` : ""}
      ${res ? `${kpis(res)}${legend()}
        <h5>${esc(t("crowding.h.dist"))}</h5><div class="ext-chart crowding-chart"></div>
        <h5>${esc(t(viewKey() === "before" && !res.is_status_quo ? "crowding.h.sat_before" : res.is_status_quo ? "crowding.h.sat_before" : "crowding.h.sat"))} (${esc(num(res[`totals_${viewKey()}`].by_class.full, 0))})</h5>${satTable(res)}
        ${newSites(res)}
        <h5>${esc(t("crowding.h.mahalle"))}</h5>${mahalleTable(res)}
        <div class="crowding-actions"><a class="ext-btn" href="${esc(`${API}/facilities.csv?run_id=${encodeURIComponent(res.run_id)}${res.is_status_quo ? "" : `&solution_id=${encodeURIComponent(res.solution_id)}`}`)}" download>${esc(t("crowding.csv"))}</a></div>` : ""}
    </div>`;
    if (res) drawChart(res);
  }

  function fly(spec) {
    const [lon, lat] = String(spec).split(",").map(Number);
    const m = ext.getMap(); if (m && Number.isFinite(lon) && Number.isFinite(lat)) m.flyTo({ center: [lon, lat], zoom: Math.max(m.getZoom(), 15), duration: 700 });
  }
  function bind() {
    if (bound) return; bound = true;
    const body = panelApi.body;
    body.addEventListener("change", async ev => {
      if (ev.target.matches("[data-run]")) { S.run = ev.target.value; S.sol = ""; S.res = null; await loadSolutions(); evaluate(); }
      else if (ev.target.matches("[data-sol]")) { S.sol = ev.target.value; evaluate(); }
    });
    body.addEventListener("click", ev => {
      const b = ev.target.closest("button[data-view]");
      if (b) { S.view = b.dataset.view; render(); drawMap(); return; }
      const tr = ev.target.closest("tr[data-fly]"); if (tr) fly(tr.dataset.fly);
    });
    body.addEventListener("keydown", ev => { const tr = ev.target.closest("tr[data-fly]"); if (tr && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); fly(tr.dataset.fly); } });
  }

  ext.on("lang", () => { if (panelApi) render(); });
  ext.on("theme", () => { if (isOpen() && S.res) { ext.removeByPrefix(PFX); drawMap(); render(); } });
  ext.on("panel-close", id => { if (id === ID) ext.removeByPrefix(PFX); });
  ext.on("panel-open", id => { if (id === ID && S.res) drawMap(); });

  function open() {
    panelApi = ext.panel(ID, { titleKey: "crowding.title", icon: "◉" });
    panelApi.el.classList.add("crowding-panel");
    bind(); render(); panelApi.show();
    if (!S.runs.length) loadRuns(); else { if (S.event) applyEvent(); drawMap(); }
  }

  ext.register({
    id: ID, icon: "◉", titleKey: "crowding.title", subtitleKey: "crowding.subtitle",
    keywords: ["kapasite", "capacity", "doluluk", "load", "kalabalık", "crowding", "park", "tahsis", "allocation", "dolu"],
    open
  });
})();
