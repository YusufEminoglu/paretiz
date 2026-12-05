/* PARETİZ ext module: disrupt — Ağ Kesintisi / Network Disruption.
 *
 * The user draws closed streets (lines, buffered) and closed areas (polygons), or
 * switches on a read-only hazard preset; edges touching them are removed or slowed,
 * and nearest-park times from one multi-source Dijkstra on the intact and on the
 * disrupted walking network are compared. A published portfolio (ext "portfolio"
 * event) can be added to see how much its new parks soften the disruption.
 * Exploratory only. Backend: /api/v1/ext/disrupt/* (api/extensions/disrupt.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/disrupt";
  const ID = "disrupt";
  const PFX = "ext-disrupt-";
  const MAX_SCEN = 5;
  const THR_CHOICES = [300, 600, 900, 1200];
  const RED = "#b2182b", CLOSE_FILL = "#c96e52";

  ext.strings({
    tr: {
      "disrupt.title": "Ağ Kesintisi",
      "disrupt.subtitle": "Kapalı sokak ya da enkaz alanı çiz; parka erişim kaybı",
      "disrupt.intro": "Kapalı sokakları çizgi, enkaz ya da kapalı alanları çokgen olarak çizin veya hazır bir afet katmanı seçin. Bu kenarlar kaldırıldığında (ya da yavaşladığında) en yakın parka yürüme süresinin nasıl değiştiği yayımlanmış yaya ağıyla hesaplanır; sonuç keşifseldir.",
      "disrupt.mode": "Erişim kipi",
      "disrupt.mode.daily": "Gündelik (N0)",
      "disrupt.mode.emergency": "Afet toplanma (N1)",
      "disrupt.thr": "Eşikler",
      "disrupt.min": "{m} dk",
      "disrupt.effect": "Etki",
      "disrupt.effect.remove": "Kenarı kaldır",
      "disrupt.effect.slow": "Yavaşlat ×",
      "disrupt.factor": "Yavaşlatma katsayısı",
      "disrupt.buffer": "Çizgi tamponu (m)",
      "disrupt.draw.line": "Kapalı sokak çiz",
      "disrupt.draw.polygon": "Kapalı alan çiz",
      "disrupt.draw.cancel": "Çizimi iptal et",
      "disrupt.closures": "Çizilen kapatmalar",
      "disrupt.closure.line": "Sokak {i}",
      "disrupt.closure.polygon": "Alan {i}",
      "disrupt.closure.remove": "Kapatmayı kaldır",
      "disrupt.no_closures": "Henüz kapatma yok.",
      "disrupt.clear": "Kapatmaları temizle",
      "disrupt.presets": "Hazır afet katmanları (salt okunur)",
      "disrupt.preset.a06_n2": "Makale 01 A06 N2 kapanma senaryosu",
      "disrupt.preset.debris_rockfall": "Moloz akması / kaya düşmesi bölgeleri (İBB, DİRİ)",
      "disrupt.preset_na": "kaynak yok",
      "disrupt.portfolio": "Portföyün yumuşatma etkisini de hesapla",
      "disrupt.portfolio_none": "Karar Odası'nda bir portföy seçildiğinde burada kullanılabilir.",
      "disrupt.portfolio_info": "Koşu {run} · çözüm {sol} · {n} aday",
      "disrupt.run": "Hesapla",
      "disrupt.need": "Önce bir kapatma çizin ya da hazır katman seçin.",
      "disrupt.warming": "Yaya ağı ve taban süreleri yükleniyor (ilk açılışta birkaç saniye)…",
      "disrupt.computing": "Hesaplanıyor…",
      "disrupt.empty": "Henüz senaryo yok.",
      "disrupt.card.lost": "erişimi kaybeden kişi",
      "disrupt.card.w": "ağırlıklı (d·w) {v}",
      "disrupt.card.dt": "ort. uzama",
      "disrupt.card.unreach": "{v} kişi 30 dk içinde hiçbir parka ulaşamıyor",
      "disrupt.sec": "{v} sn",
      "disrupt.sum.edges": "Etkilenen kenar: {n} ({km} km) · {e}",
      "disrupt.sum.unreach": "30 dk içinde parka ulaşamaz hâle gelen: {p} kişi ({n} düğüm)",
      "disrupt.sum.worse": "Süresi uzayan: {p} kişi · ortalama {g} sn",
      "disrupt.sum.check": "Bozulmamış ağ yayımlanmış tabanı {v} sn farkla yeniden üretiyor ({n} düğüm).",
      "disrupt.sum.trunc": "Haritada en çok etkilenen {n} düğüm / kenar gösteriliyor; sayılar tümünü kapsar.",
      "disrupt.sum.time": "Hesap süresi {v} ms",
      "disrupt.effect_text.remove": "kaldırıldı",
      "disrupt.effect_text.slow": "×{f} yavaşlatıldı",
      "disrupt.h.mahalle": "En çok etkilenen mahalleler",
      "disrupt.h.parks": "Etki alanı en çok daralan parklar",
      "disrupt.h.port": "Portföyün yumuşatma etkisi",
      "disrupt.h.compare": "Senaryo karşılaştırması",
      "disrupt.none": "Etkilenen yok.",
      "disrupt.col.place": "İlçe · mahalle",
      "disrupt.col.aff": "Etkilenen",
      "disrupt.col.chg": "Ort. uzama sn",
      "disrupt.col.park": "Park",
      "disrupt.col.before": "Önce",
      "disrupt.col.after": "Sonra",
      "disrupt.col.thr": "Eşik",
      "disrupt.col.lw": "Kayıp (portföysüz)",
      "disrupt.col.lp": "Kayıp (portföylü)",
      "disrupt.col.rec": "Geri kazanılan",
      "disrupt.port.info": "{n} oluştur adayı ağa eklendi; {o} aday oluştur türünde değil, kullanılmadı.",
      "disrupt.cmp.kpi": "Gösterge",
      "disrupt.cmp.mode": "Kip",
      "disrupt.cmp.edges": "Etkilenen kenar (km)",
      "disrupt.cmp.lost": "{m} dk kayıp",
      "disrupt.cmp.unreach": "Erişilemez kişi",
      "disrupt.cmp.worse": "Süresi uzayan kişi",
      "disrupt.cmp.mean": "Ort. uzama sn",
      "disrupt.cmp.port": "{m} dk geri kazanılan",
      "disrupt.cmp.note": "En çok {n} senaryo tutulur; en eski olan düşer. Başlığa tıklayınca senaryo haritada gösterilir.",
      "disrupt.cmp.remove": "Senaryoyu kaldır",
      "disrupt.cmp.show": "Haritada göster",
      "disrupt.pdf": "PDF rapor",
      "disrupt.pdf_busy": "PDF hazırlanıyor…",
      "disrupt.legend.nodes": "Süresi uzayan talep düğümü (sn)",
      "disrupt.legend.unreach": "Erişilemez hâle gelen",
      "disrupt.legend.edges": "Etkilenen kenar",
      "disrupt.legend.closure": "Kapatma",
      "disrupt.note": "Alan kapatması değdiği her kenarı, çizgi kapatması yalnız sokak boyunca tampon içinde kalan kenarları etkiler; kavşakta dokunan yan sokaklar açık kalır. Kapasite ve atama yeniden hesaplanmaz. Nüfus ağ düğümüne aktarılmış bina nüfusudur."
    },
    en: {
      "disrupt.title": "Network Disruption",
      "disrupt.subtitle": "Draw a closed street or debris area; loss of park access",
      "disrupt.intro": "Draw closed streets as lines and debris or closed areas as polygons, or pick a hazard preset. The change in walking time to the nearest park when these edges are removed (or slowed) is computed on the published walking network; the result is exploratory.",
      "disrupt.mode": "Access mode",
      "disrupt.mode.daily": "Everyday (N0)",
      "disrupt.mode.emergency": "Emergency assembly (N1)",
      "disrupt.thr": "Thresholds",
      "disrupt.min": "{m} min",
      "disrupt.effect": "Effect",
      "disrupt.effect.remove": "Remove edge",
      "disrupt.effect.slow": "Slow down ×",
      "disrupt.factor": "Slowdown factor",
      "disrupt.buffer": "Line buffer (m)",
      "disrupt.draw.line": "Draw closed street",
      "disrupt.draw.polygon": "Draw closed area",
      "disrupt.draw.cancel": "Cancel drawing",
      "disrupt.closures": "Drawn closures",
      "disrupt.closure.line": "Street {i}",
      "disrupt.closure.polygon": "Area {i}",
      "disrupt.closure.remove": "Remove closure",
      "disrupt.no_closures": "No closure yet.",
      "disrupt.clear": "Clear closures",
      "disrupt.presets": "Hazard presets (read-only)",
      "disrupt.preset.a06_n2": "Paper 01 A06 N2 closure scenario",
      "disrupt.preset.debris_rockfall": "Debris flow / rockfall zones (İBB, DİRİ)",
      "disrupt.preset_na": "source missing",
      "disrupt.portfolio": "Also compute the softening by the portfolio",
      "disrupt.portfolio_none": "Available once a portfolio is selected in the Decision Room.",
      "disrupt.portfolio_info": "Run {run} · solution {sol} · {n} candidates",
      "disrupt.run": "Compute",
      "disrupt.need": "Draw a closure or pick a preset first.",
      "disrupt.warming": "Loading the walking network and baseline times (a few seconds on first use)…",
      "disrupt.computing": "Computing…",
      "disrupt.empty": "No scenario yet.",
      "disrupt.card.lost": "persons losing access",
      "disrupt.card.w": "weighted (d·w) {v}",
      "disrupt.card.dt": "mean lengthening",
      "disrupt.card.unreach": "{v} persons cannot reach any park within 30 min",
      "disrupt.sec": "{v} s",
      "disrupt.sum.edges": "Affected edges: {n} ({km} km) · {e}",
      "disrupt.sum.unreach": "Left with no park within 30 min: {p} persons ({n} nodes)",
      "disrupt.sum.worse": "Longer time: {p} persons · mean {g} s",
      "disrupt.sum.check": "The intact network reproduces the published baseline within {v} s ({n} nodes).",
      "disrupt.sum.trunc": "The map shows the {n} most affected nodes / edges; the counts cover all of them.",
      "disrupt.sum.time": "Computed in {v} ms",
      "disrupt.effect_text.remove": "removed",
      "disrupt.effect_text.slow": "slowed ×{f}",
      "disrupt.h.mahalle": "Most affected neighbourhoods",
      "disrupt.h.parks": "Parks whose catchment shrinks most",
      "disrupt.h.port": "Softening by the portfolio",
      "disrupt.h.compare": "Scenario comparison",
      "disrupt.none": "None affected.",
      "disrupt.col.place": "District · neighbourhood",
      "disrupt.col.aff": "Affected",
      "disrupt.col.chg": "Mean lengthening s",
      "disrupt.col.park": "Park",
      "disrupt.col.before": "Before",
      "disrupt.col.after": "After",
      "disrupt.col.thr": "Threshold",
      "disrupt.col.lw": "Lost (no portfolio)",
      "disrupt.col.lp": "Lost (with portfolio)",
      "disrupt.col.rec": "Recovered",
      "disrupt.port.info": "{n} create candidates added to the network; {o} candidates are not of create type and were not used.",
      "disrupt.cmp.kpi": "Indicator",
      "disrupt.cmp.mode": "Mode",
      "disrupt.cmp.edges": "Affected edges (km)",
      "disrupt.cmp.lost": "{m} min lost",
      "disrupt.cmp.unreach": "Unreachable persons",
      "disrupt.cmp.worse": "Persons with a longer time",
      "disrupt.cmp.mean": "Mean lengthening s",
      "disrupt.cmp.port": "{m} min recovered",
      "disrupt.cmp.note": "Up to {n} scenarios are kept; the oldest drops out. Click a column heading to show that scenario on the map.",
      "disrupt.cmp.remove": "Remove scenario",
      "disrupt.cmp.show": "Show on map",
      "disrupt.pdf": "PDF report",
      "disrupt.pdf_busy": "Preparing the PDF…",
      "disrupt.legend.nodes": "Demand node with a longer time (s)",
      "disrupt.legend.unreach": "Now unreachable",
      "disrupt.legend.edges": "Affected edge",
      "disrupt.legend.closure": "Closure",
      "disrupt.note": "An area closure affects every edge it touches; a line closure only the edges running along the street inside its buffer, so cross streets touching at a junction stay open. Capacity and allocation are not recomputed. Population is building population snapped to network nodes."
    }
  });

  const S = { mode: "daily", thresholds: [300, 600, 900], effect: "remove", factor: 3, buffer: 10, closures: [], presets: new Set(), presetInfo: [],
    usePort: false, port: null, scen: [], cur: null, seq: 0, busy: false, drawing: null, ready: false, err: null, cseq: 0 };
  let panelApi = null, bound = false, pollTimer = null;

  const isOpen = () => panelApi && !panelApi.el.hidden;
  const num = (v, d = 0) => ext.fmt(v, d);
  const nd = () => `<span class="disrupt-nd">${esc(t("ext.no_data"))}</span>`;
  const numOr = (v, d = 0) => (v === null || v === undefined || !Number.isFinite(+v)) ? nd() : esc(num(v, d));
  const minutes = s => num(s / 60, 1);
  const current = () => S.scen.find(x => x.id === S.cur) || null;

  ext.on("portfolio", detail => { if (detail && Array.isArray(detail.candidate_ids)) { S.port = { run_id: detail.run_id, solution_id: detail.solution_id, candidate_ids: detail.candidate_ids.slice() }; if (isOpen()) render(); } });

  /* ---------------- API ---------------- */
  async function warm() {
    try {
      const st = await ext.api(`${API}/status?warm=true`);
      S.presetInfo = st.presets || [];
      const w = st.whatif || {};
      S.ready = !!(w.graph_ready && w.context_ready && w.baseline_ready && (st.intact_ready || []).length === 2);
      S.err = w.error || null;
      if (!S.ready && !S.err && isOpen()) { clearTimeout(pollTimer); pollTimer = setTimeout(warm, 1500); }
    } catch (e) { S.err = e.message; }
    if (isOpen()) render();
  }
  function request() {
    const body = { closures: S.closures.map(c => c.geometry), mode: S.mode, thresholds: S.thresholds.slice(), effect: S.effect,
      buffer_m: S.buffer, presets: [...S.presets] };
    if (S.effect === "slow") body.factor = S.factor;
    if (S.usePort && S.port) body.portfolio = { ...S.port };
    return body;
  }
  async function run() {
    if (S.busy) return;
    if (!S.closures.length && !S.presets.size) { ext.toast(t("disrupt.need"), 4000); return; }
    const body = request();
    S.busy = true; panelApi.busy(true); renderStatus(); setRunDisabled(true);
    try {
      const res = await ext.api(`${API}/evaluate`, { method: "POST", body });
      S.seq += 1;
      const sc = { id: `d${S.seq}`, n: S.seq, label: `#${S.seq}`, req: body, res };
      S.scen.push(sc); while (S.scen.length > MAX_SCEN) S.scen.shift();
      S.cur = sc.id; S.ready = true;
      panelApi.setProvenance(res.provenance);
      render(); drawMap(true);
    } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 6000); }
    finally { S.busy = false; panelApi.busy(false); renderStatus(); setRunDisabled(false); }
  }
  async function pdf() {
    const sc = current(); if (!sc) return;
    const note = ext.toast(t("disrupt.pdf_busy"), 0);
    try {
      const res = await fetch(`${API}/report.pdf?lang=${encodeURIComponent(ext.lang())}`, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/pdf" }, body: JSON.stringify(sc.req) });
      if (!res.ok) { let msg = res.statusText; try { msg = (await res.json()).detail || msg; } catch (_) { /* keep status text */ } throw new Error(msg); }
      ext.download(`paretiz_ag_kesintisi_${sc.n}.pdf`, await res.blob(), "application/pdf");
    } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 6000); }
    finally { note.remove(); }
  }

  /* ---------------- drawing ---------------- */
  async function draw(kind) {
    if (S.busy) return;
    if (S.drawing) { ext.clearDraw(); return; }
    S.drawing = kind; renderDraw();
    const narrow = window.matchMedia && window.matchMedia("(max-width: 720px)").matches;
    if (narrow) panelApi.el.classList.add("ext-min");
    try {
      const f = await ext.draw(kind);
      ext.clearDraw();
      S.cseq += 1;
      S.closures.push({ id: S.cseq, kind, geometry: f.geometry });
    } catch (e) {
      if (e && e.message !== "cancelled") ext.toast(t("ext.error", { msg: e.message }), 6000);
    } finally {
      S.drawing = null;
      if (isOpen()) { if (narrow) panelApi.el.classList.remove("ext-min"); render(); drawDraft(); }
    }
  }

  /* ---------------- map ---------------- */
  const EMPTY = { type: "FeatureCollection", features: [] };
  function ensureLayers() {
    const m = ext.getMap(); if (!m) return false;
    ["draft", "closures", "preset", "edges", "nodes"].forEach(k => { if (!m.getSource(PFX + k)) ext.setGeoJSON(PFX + k, EMPTY); });
    const dark = ext.isDark();
    ext.addLayerOnce({ id: PFX + "preset-fill", type: "fill", source: PFX + "preset", paint: { "fill-color": "#8c2d04", "fill-opacity": 0.12 } });
    ext.addLayerOnce({ id: PFX + "closures-fill", type: "fill", source: PFX + "closures", paint: { "fill-color": CLOSE_FILL, "fill-opacity": 0.25 } });
    ext.addLayerOnce({ id: PFX + "closures-line", type: "line", source: PFX + "closures", paint: { "line-color": "#8c2d04", "line-width": 1.2 } });
    ext.addLayerOnce({ id: PFX + "draft-fill", type: "fill", source: PFX + "draft", filter: ["==", "$type", "Polygon"], paint: { "fill-color": CLOSE_FILL, "fill-opacity": 0.18 } });
    ext.addLayerOnce({ id: PFX + "draft-line", type: "line", source: PFX + "draft", paint: { "line-color": CLOSE_FILL, "line-width": 3, "line-dasharray": [2, 1.2] } });
    ext.addLayerOnce({ id: PFX + "edges", type: "line", source: PFX + "edges", paint: { "line-color": RED, "line-width": ["interpolate", ["linear"], ["zoom"], 11, 1.2, 16, 3.5], "line-opacity": 0.9 } });
    ext.addLayerOnce({ id: PFX + "nodes", type: "circle", source: PFX + "nodes", paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, ["interpolate", ["linear"], ["get", "d"], 0, 2, 200, 5], 16, ["interpolate", ["linear"], ["get", "d"], 0, 4, 200, 10]],
      "circle-color": ["get", "_c"], "circle-opacity": 0.92, "circle-stroke-color": dark ? "#1d1a17" : "#ffffff", "circle-stroke-width": 0.6 } });
    return true;
  }
  function drawDraft() {
    ext.whenMap(() => {
      if (!isOpen() || !ensureLayers()) return;
      ext.setGeoJSON(PFX + "draft", { type: "FeatureCollection", features: S.closures.map(c => ({ type: "Feature", geometry: c.geometry, properties: { id: c.id } })) });
    });
  }
  function nodeColour(res) {
    const vals = (res.nodes.features || []).map(f => f.properties.dt_s).filter(v => v !== null);
    const ramp = ext.ramp("heat", 5).slice(1);
    const br = vals.length >= 4 ? ext.breaks(vals, 4, "quantile") : vals.length ? [Math.max(...vals)] : [];
    const col = p => { if (p.unreach || p.dt_s === null) return ext.isDark() ? "#f2ece2" : "#2d2925"; let i = br.findIndex(b => p.dt_s <= b); if (i < 0) i = br.length; return ramp[Math.min(i, ramp.length - 1)]; };
    const legend = []; let lo = 0;
    br.forEach((b, i) => { legend.push({ c: ramp[Math.min(i, ramp.length - 1)], label: `${num(lo, 0)}–${num(b, 0)}` }); lo = b; });
    return { col, legend };
  }
  function drawMap(zoom) {
    ext.whenMap(() => {
      if (!isOpen() || !ensureLayers()) return;
      drawDraft();
      const sc = current();
      if (!sc) { ["closures", "preset", "edges", "nodes"].forEach(k => ext.setGeoJSON(PFX + k, EMPTY)); return; }
      const res = sc.res; const { col } = nodeColour(res);
      ext.setGeoJSON(PFX + "closures", res.closures || EMPTY);
      ext.setGeoJSON(PFX + "preset", { type: "FeatureCollection", features: (res.preset_fc || []).flatMap(fc => fc.features || []) });
      ext.setGeoJSON(PFX + "edges", res.edges_fc || EMPTY);
      ext.setGeoJSON(PFX + "nodes", { type: "FeatureCollection", features: (res.nodes.features || []).map(f => ({ ...f, properties: { ...f.properties, _c: col(f.properties) } })) });
      const m = ext.getMap();
      if (zoom && res.bbox && m) m.fitBounds([[res.bbox[0], res.bbox[1]], [res.bbox[2], res.bbox[3]]], { padding: 60, maxZoom: 16, duration: 600 });
    });
  }
  function clearMap() { ext.removeByPrefix(PFX); }

  /* ---------------- rendering ---------------- */
  const chip = (attr, val, on, label) => `<button type="button" class="disrupt-chip" ${attr}="${esc(String(val))}" aria-pressed="${on}">${esc(label)}</button>`;
  function controls() {
    const modes = ["daily", "emergency"].map(m => chip("data-mode", m, S.mode === m, t(`disrupt.mode.${m}`))).join("");
    const thr = THR_CHOICES.map(s => chip("data-thr", s, S.thresholds.includes(s), t("disrupt.min", { m: s / 60 }))).join("");
    const eff = `${chip("data-eff", "remove", S.effect === "remove", t("disrupt.effect.remove"))}${chip("data-eff", "slow", S.effect === "slow", t("disrupt.effect.slow"))}
      <input type="number" class="disrupt-num" min="1.5" max="20" step="0.5" value="${esc(String(S.factor))}" data-factor aria-label="${esc(t("disrupt.factor"))}" title="${esc(t("disrupt.factor"))}" ${S.effect === "slow" ? "" : "disabled"}>`;
    return `<div class="disrupt-row"><span class="disrupt-lbl">${esc(t("disrupt.mode"))}</span><div class="disrupt-chips" role="group" aria-label="${esc(t("disrupt.mode"))}">${modes}</div></div>
      <div class="disrupt-row"><span class="disrupt-lbl">${esc(t("disrupt.thr"))}</span><div class="disrupt-chips" role="group" aria-label="${esc(t("disrupt.thr"))}">${thr}</div></div>
      <div class="disrupt-row"><span class="disrupt-lbl">${esc(t("disrupt.effect"))}</span><div class="disrupt-chips" role="group" aria-label="${esc(t("disrupt.effect"))}">${eff}</div></div>`;
  }
  function drawHtml() {
    const b = (k, key) => `<button type="button" class="ext-btn${S.drawing === k ? " primary" : ""}" data-draw="${k}" aria-pressed="${S.drawing === k}" ${S.busy ? "disabled" : ""}>${esc(S.drawing === k ? t("disrupt.draw.cancel") : t(key))}</button>`;
    return `${b("line", "disrupt.draw.line")}${b("polygon", "disrupt.draw.polygon")}
      <label class="disrupt-buf"><span>${esc(t("disrupt.buffer"))}</span><input type="number" class="disrupt-num" min="1" max="50" step="1" value="${esc(String(S.buffer))}" data-buffer></label>`;
  }
  function renderDraw() { const el = panelApi && panelApi.body.querySelector(".disrupt-draw"); if (el) el.innerHTML = drawHtml(); }
  function closuresHtml() {
    const list = S.closures.length ? `<ul class="disrupt-clist">${S.closures.map((c, i) => `<li><span class="disrupt-ck ${c.kind}" aria-hidden="true"></span>${esc(t(`disrupt.closure.${c.kind}`, { i: i + 1 }))}
        <button type="button" class="disrupt-x" data-delc="${c.id}" aria-label="${esc(t("disrupt.closure.remove"))} ${i + 1}">×</button></li>`).join("")}</ul>
        <button type="button" class="ext-btn disrupt-small" data-clear>${esc(t("disrupt.clear"))}</button>` : `<p class="disrupt-muted">${esc(t("disrupt.no_closures"))}</p>`;
    const presets = (S.presetInfo || []).map(p => `<label class="disrupt-check"><input type="checkbox" data-preset="${esc(p.id)}" ${S.presets.has(p.id) ? "checked" : ""} ${p.available ? "" : "disabled"}>
        <span>${esc(t(`disrupt.preset.${p.id}`))}${p.available ? "" : ` <small>(${esc(t("disrupt.preset_na"))})</small>`}</span></label>`).join("");
    const port = S.port ? `<label class="disrupt-check"><input type="checkbox" data-port ${S.usePort ? "checked" : ""}><span>${esc(t("disrupt.portfolio"))}<br><small>${esc(t("disrupt.portfolio_info", { run: S.port.run_id || "—", sol: S.port.solution_id || "—", n: S.port.candidate_ids.length }))}</small></span></label>`
      : `<p class="disrupt-muted disrupt-small">${esc(t("disrupt.portfolio_none"))}</p>`;
    return `<h5>${esc(t("disrupt.closures"))}</h5>${list}
      ${presets ? `<h5>${esc(t("disrupt.presets"))}</h5><div class="disrupt-presets">${presets}</div>` : ""}
      ${port}`;
  }
  function setRunDisabled(on) { const b = panelApi && panelApi.body.querySelector("[data-run]"); if (b) b.disabled = !!on; renderDraw(); }
  function renderStatus() {
    const el = panelApi && panelApi.body.querySelector(".disrupt-status"); if (!el) return;
    if (S.err) el.innerHTML = `<p class="disrupt-err">${esc(t("ext.error", { msg: S.err }))}</p>`;
    else if (S.busy) el.innerHTML = `<p class="disrupt-muted">${esc(t("disrupt.computing"))}</p>`;
    else if (!S.ready) el.innerHTML = `<p class="disrupt-muted">${esc(t("disrupt.warming"))}</p>`;
    else el.innerHTML = "";
  }
  function cards(res) {
    return `<div class="disrupt-cards">${res.totals.map(x => `<div class="disrupt-card"><span class="disrupt-card-thr">${esc(t("disrupt.min", { m: minutes(x.threshold_s) }))}</span>
      <b>${numOr(x.pop_lost)}</b><span>${esc(t("disrupt.card.lost"))}</span>
      <small>${esc(t("disrupt.card.w", { v: num(x.wpop_lost, 1) }))}</small>
      <small>${esc(t("disrupt.card.dt"))} ${x.mean_loss_lost_s === null ? nd() : esc(t("disrupt.sec", { v: num(x.mean_loss_lost_s, 0) }))}</small></div>`).join("")}</div>`;
  }
  function summary(res) {
    const eff = res.effect === "slow" ? t("disrupt.effect_text.slow", { f: num(res.factor, 1) }) : t("disrupt.effect_text.remove");
    const lines = [
      `<strong>${esc(t(`disrupt.mode.${res.mode}`))}</strong> · ${esc(t("disrupt.sum.edges", { n: num(res.edges.affected, 0), km: num(res.edges.affected_km, 2), e: eff }))}`,
      esc(t("disrupt.sum.unreach", { p: num(res.unreachable_pop, 0), n: num(res.unreachable_nodes, 0) })),
      esc(t("disrupt.sum.worse", { p: num(res.worsened_pop, 0), g: res.mean_loss_s === null ? t("ext.no_data") : num(res.mean_loss_s, 0) })),
      `<span class="disrupt-muted">${esc(t("disrupt.sum.check", { v: num(res.intact_check.max_abs_diff_s, 4), n: num(res.intact_check.nodes_compared, 0) }))}</span>`
    ];
    if (res.nodes_truncated || res.edges_truncated) lines.push(`<span class="disrupt-muted">${esc(t("disrupt.sum.trunc", { n: `${num((res.nodes.features || []).length, 0)} / ${num((res.edges_fc.features || []).length, 0)}` }))}</span>`);
    lines.push(`<span class="disrupt-muted">${esc(t("disrupt.sum.time", { v: num(res.elapsed_ms, 0) }))}</span>`);
    return `<ul class="disrupt-sum">${lines.map(l => `<li>${l}</li>`).join("")}</ul>`;
  }
  function legend(res) {
    const { legend: lg } = nodeColour(res);
    return `<div class="ext-legend disrupt-legend"><strong>${esc(t("disrupt.legend.nodes"))}</strong>${lg.map(x => `<span><i style="background:${esc(x.c)}"></i>${esc(x.label)}</span>`).join("")}
      <span><i class="unreach"></i>${esc(t("disrupt.legend.unreach"))}</span><span><i class="line" style="border-color:${RED}"></i>${esc(t("disrupt.legend.edges"))}</span>
      <span><i class="area"></i>${esc(t("disrupt.legend.closure"))}</span></div>`;
  }
  function table(head, rows) {
    return `<div class="ext-table-wrap disrupt-tw"><table class="ext-table disrupt-table"><thead><tr>${head.map(h => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
  }
  function mahalleTable(res) {
    const rows = res.mahalle_top || [];
    if (!rows.length) return `<p class="disrupt-muted">${esc(t("disrupt.none"))}</p>`;
    return table([t("disrupt.col.place"), t("disrupt.col.aff"), t("disrupt.col.chg")], rows.map(m => `<tr tabindex="0" data-fly="${esc(m.lon)},${esc(m.lat)}" title="${esc(t("disrupt.cmp.show"))}">
      <td class="disrupt-place">${esc(ext.placeName(m.ilce, m.mahalle) || m.unit_id)}</td><td class="num">${numOr(m.affected_pop)}</td><td class="num">${numOr(m.mean_change_s)}</td></tr>`));
  }
  function parksTable(res) {
    const rows = res.parks_top || [];
    if (!rows.length) return `<p class="disrupt-muted">${esc(t("disrupt.none"))}</p>`;
    return table([t("disrupt.col.park"), t("disrupt.col.before"), t("disrupt.col.after")], rows.map(p => `<tr tabindex="0" ${p.lon !== null ? `data-fly="${esc(p.lon)},${esc(p.lat)}"` : ""}>
      <td class="disrupt-place"><code>${esc(p.facility_id)}</code> ${esc(p.name ? ext.titleTR(p.name) : "")}</td><td class="num">${numOr(p.catchment_before)}</td><td class="num">${numOr(p.catchment_after)}</td></tr>`));
  }
  function portTable(res) {
    const p = res.portfolio; if (!p) return "";
    return `<h5>${esc(t("disrupt.h.port"))}</h5><p class="disrupt-muted disrupt-small">${esc(t("disrupt.port.info", { n: p.create_used, o: p.not_create }))}</p>
      ${table([t("disrupt.col.thr"), t("disrupt.col.lw"), t("disrupt.col.lp"), t("disrupt.col.rec")], p.totals.map(x => `<tr><td>${esc(t("disrupt.min", { m: minutes(x.threshold_s) }))}</td>
        <td class="num">${numOr(x.lost_without)}</td><td class="num">${numOr(x.lost_with)}</td><td class="num">${numOr(x.recovered)}</td></tr>`))}`;
  }
  function compareTable() {
    if (!S.scen.length) return "";
    const thrs = [...new Set(S.scen.flatMap(s => s.res.thresholds_s))].sort((a, b) => a - b);
    const cols = S.scen.map(s => `<th scope="col" class="${s.id === S.cur ? "cur" : ""}"><button type="button" class="disrupt-sbtn" data-show="${esc(s.id)}" title="${esc(t("disrupt.cmp.show"))}">${esc(s.label)}</button>
      <button type="button" class="disrupt-x" data-del="${esc(s.id)}" aria-label="${esc(t("disrupt.cmp.remove"))} ${esc(s.label)}">×</button></th>`).join("");
    const row = (label, fn) => `<tr><th scope="row">${esc(label)}</th>${S.scen.map(s => `<td class="num${s.id === S.cur ? " cur" : ""}">${fn(s.res)}</td>`).join("")}</tr>`;
    const tot = (res, thr) => res.totals.find(x => x.threshold_s === thr);
    const rows = [
      row(t("disrupt.cmp.mode"), r => esc(r.network + (r.effect === "slow" ? ` ×${num(r.factor, 1)}` : ""))),
      row(t("disrupt.cmp.edges"), r => esc(`${num(r.edges.affected, 0)} (${num(r.edges.affected_km, 1)})`)),
      ...thrs.map(thr => row(t("disrupt.cmp.lost", { m: minutes(thr) }), r => { const x = tot(r, thr); return x ? esc(num(x.pop_lost, 0)) : nd(); })),
      row(t("disrupt.cmp.unreach"), r => numOr(r.unreachable_pop)),
      row(t("disrupt.cmp.worse"), r => numOr(r.worsened_pop)),
      row(t("disrupt.cmp.mean"), r => numOr(r.mean_loss_s)),
      ...thrs.map(thr => row(t("disrupt.cmp.port", { m: minutes(thr) }), r => { const x = r.portfolio && r.portfolio.totals.find(y => y.threshold_s === thr); return x ? esc(num(x.recovered, 0)) : nd(); }))
    ];
    return `<h5>${esc(t("disrupt.h.compare"))}</h5><div class="ext-table-wrap disrupt-tw"><table class="ext-table disrupt-cmp"><thead><tr><th scope="col">${esc(t("disrupt.cmp.kpi"))}</th>${cols}</tr></thead><tbody>${rows.join("")}</tbody></table></div>
      <p class="disrupt-muted disrupt-small">${esc(t("disrupt.cmp.note", { n: MAX_SCEN }))}</p>`;
  }
  function render() {
    if (!panelApi) return;
    const sc = current(), res = sc && sc.res;
    panelApi.body.innerHTML = `<div class="disrupt-root">
      <p class="disrupt-intro">${esc(t("disrupt.intro"))}</p>
      ${controls()}
      <div class="disrupt-draw">${drawHtml()}</div>
      <div class="disrupt-inputs">${closuresHtml()}</div>
      <div class="disrupt-runrow"><button type="button" class="ext-btn primary" data-run ${S.busy ? "disabled" : ""}>${esc(t("disrupt.run"))}</button></div>
      <div class="disrupt-status" aria-live="polite"></div>
      ${res ? `<section class="disrupt-res" aria-label="${esc(sc.label)}">
        <div class="disrupt-reshead"><h4>${esc(sc.label)}</h4><button type="button" class="ext-btn" data-pdf>${esc(t("disrupt.pdf"))}</button></div>
        ${summary(res)}${cards(res)}${legend(res)}
        <h5>${esc(t("disrupt.h.mahalle"))}</h5>${mahalleTable(res)}
        <h5>${esc(t("disrupt.h.parks"))}</h5>${parksTable(res)}
        ${portTable(res)}
      </section>` : `<p class="disrupt-muted">${esc(t("disrupt.empty"))}</p>`}
      ${compareTable()}
      <p class="ext-note disrupt-small">${esc(t("disrupt.note"))}</p>
    </div>`;
    renderStatus();
  }

  /* ---------------- events ---------------- */
  function fly(spec) {
    const [lon, lat] = String(spec).split(",").map(Number);
    const m = ext.getMap(); if (m && Number.isFinite(lon) && Number.isFinite(lat)) m.flyTo({ center: [lon, lat], zoom: Math.max(m.getZoom(), 14.5), duration: 700 });
  }
  function bind() {
    if (bound) return; bound = true;
    const body = panelApi.body;
    body.addEventListener("click", ev => {
      const el = ev.target.closest("button, tr[data-fly]"); if (!el) return;
      const ds = el.dataset;
      if (ds.draw) return void draw(ds.draw);
      if (ds.mode) { S.mode = ds.mode; return void render(); }
      if (ds.thr) {
        const v = Number(ds.thr), has = S.thresholds.includes(v);
        if (has && S.thresholds.length === 1) return;
        S.thresholds = has ? S.thresholds.filter(x => x !== v) : [...S.thresholds, v].sort((a, b) => a - b);
        return void render();
      }
      if (ds.eff) { S.effect = ds.eff; return void render(); }
      if (ds.delc) { S.closures = S.closures.filter(c => String(c.id) !== ds.delc); render(); return void drawDraft(); }
      if (ds.clear !== undefined) { S.closures = []; render(); return void drawDraft(); }
      if (ds.run !== undefined) return void run();
      if (ds.pdf !== undefined) return void pdf();
      if (ds.show) { S.cur = ds.show; const sc = current(); if (sc) panelApi.setProvenance(sc.res.provenance); render(); return void drawMap(true); }
      if (ds.del) { S.scen = S.scen.filter(x => x.id !== ds.del); if (S.cur === ds.del) S.cur = S.scen.length ? S.scen[S.scen.length - 1].id : null; render(); return void drawMap(false); }
      if (ds.fly) fly(ds.fly);
    });
    body.addEventListener("keydown", ev => { const tr = ev.target.closest("tr[data-fly]"); if (tr && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); fly(tr.dataset.fly); } });
    body.addEventListener("change", ev => {
      const el = ev.target;
      if (el.matches("[data-factor]")) { const v = Number(el.value); if (Number.isFinite(v) && v >= 1.5 && v <= 20) S.factor = v; else el.value = S.factor; }
      else if (el.matches("[data-buffer]")) { const v = Number(el.value); if (Number.isFinite(v) && v >= 1 && v <= 50) S.buffer = v; else el.value = S.buffer; }
      else if (el.matches("[data-preset]")) { if (el.checked) S.presets.add(el.dataset.preset); else S.presets.delete(el.dataset.preset); }
      else if (el.matches("[data-port]")) S.usePort = el.checked;
    });
  }

  ext.on("lang", () => { if (panelApi) render(); });
  ext.on("theme", () => { if (isOpen()) { ext.removeByPrefix(PFX + "nodes"); drawMap(false); } });
  ext.on("panel-close", id => { if (id === ID) { if (S.drawing) ext.clearDraw(); S.drawing = null; clearTimeout(pollTimer); clearMap(); } });
  ext.on("panel-open", id => { if (id === ID) drawMap(false); });

  function open() {
    panelApi = ext.panel(ID, { titleKey: "disrupt.title", icon: "⛔" });
    panelApi.el.classList.add("disrupt-panel");
    bind(); render(); panelApi.show();
    if (!S.ready || !S.presetInfo.length) warm(); else drawMap(false);
  }

  ext.register({
    id: ID, icon: "⛔", titleKey: "disrupt.title", subtitleKey: "disrupt.subtitle",
    keywords: ["kesinti", "disruption", "kapalı sokak", "closed street", "enkaz", "debris", "afet", "disaster", "erişim", "access", "dayanıklılık", "resilience"],
    open
  });
})();
