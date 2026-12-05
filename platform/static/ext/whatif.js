/* PARETİZ ext module: whatif — Hızlı Etki: Yeni Park / Rapid Impact: New Park.
 *
 * The user draws a park polygon, places a point with an area, or picks an existing
 * park to close; the backend routes the site on the published pedestrian network
 * (same costs and facility-access rule as the published OD) and compares it with the
 * published baseline. Exploratory only: nothing is optimised, ranked or recommended.
 * Backend: /api/v1/ext/whatif/* (api/extensions/whatif.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/whatif";
  const ID = "whatif";
  const PFX = "ext-whatif-";
  const MAX_SCEN = 5;
  const THR_CHOICES = [300, 600, 900, 1200];
  const SITE_NEW = "#14756a", SITE_CLOSE = "#c96e52", CAND = "#7a4fb0";

  ext.strings({
    tr: {
      "whatif.title": "Hızlı Etki: Yeni Park",
      "whatif.subtitle": "Haritada park çiz ya da kapat; yaya ağı üzerinde erişim etkisi",
      "whatif.intro": "Yeni bir park alanı çizin, bir nokta ve alan girin ya da mevcut bir parkı seçerek kapatılmasını sınayın. Süreler yayımlanmış yaya ağı ve erişim kuralıyla hesaplanır; sonuç keşifseldir.",
      "whatif.mode": "Erişim kipi",
      "whatif.mode.daily": "Gündelik (N0)",
      "whatif.mode.emergency": "Afet toplanma (N1)",
      "whatif.mode_hint.daily": "Mevcut gündelik park arzı; bozulmamış yaya ağı, 4,5 km/sa.",
      "whatif.mode_hint.emergency": "Mevcut acil toplanma alanları; eğim ve enkaz yavaşlamalı ağ (N1). Çizilen alanın toplanma için uygun olduğu varsayılır.",
      "whatif.thr": "Eşikler",
      "whatif.min": "{m} dk",
      "whatif.act.polygon": "Çokgen çiz",
      "whatif.act.point": "Nokta + alan",
      "whatif.act.close": "Park kapat",
      "whatif.act.cancel": "Çizimi iptal et",
      "whatif.area": "Alan (m²)",
      "whatif.hint_close": "Kapatılacak mevcut parkın içine tıklayın; Esc iptal.",
      "whatif.no_park": "Tıklanan noktanın 30 m yakınında seçili kipin arzında bir park yok.",
      "whatif.not_closable": "Bu parkın yayımlanmış OD'si yok; kapatma hesaplanamaz.",
      "whatif.warming": "Yaya ağı ve taban OD yükleniyor (ilk açılışta birkaç saniye)…",
      "whatif.ready": "Ağ hazır.",
      "whatif.computing": "Hesaplanıyor…",
      "whatif.empty": "Henüz senaryo yok. Yukarıdaki düğmelerden biriyle başlayın.",
      "whatif.kind.new": "Yeni park",
      "whatif.kind.close": "Kapatma",
      "whatif.src.drawn": "çokgen",
      "whatif.src.point_area": "nokta + alan",
      "whatif.src.existing_park": "mevcut park",
      "whatif.card.new": "yeni erişen kişi",
      "whatif.card.lost": "erişimi kaybeden kişi",
      "whatif.card.w": "ağırlıklı (d·w) {v}",
      "whatif.card.gain": "ort. kısalma",
      "whatif.card.loss": "ort. uzama",
      "whatif.sec": "{v} sn",
      "whatif.card.m2": "{v} m²/yeni kişi",
      "whatif.card.unknown": "{v} kişinin önceki süresi 30 dk ötesinde (Δt Veri yok)",
      "whatif.sum.site": "Alan {a} m² · jeodezik {g} m²",
      "whatif.sum.access": "Erişim: {p} çevre noktası → {n} ağ düğümü · en kısa bağlantı {c} m",
      "whatif.sum.far": "En yakın ağ düğümü 200 m'den uzak; süreleri temkinli okuyun.",
      "whatif.sum.improved": "Süresi kısalan: {p} kişi ({n} düğüm) · ortalama {g} sn",
      "whatif.sum.worsened": "Süresi uzayan: {p} kişi ({n} düğüm) · ortalama {g} sn",
      "whatif.sum.hull": "Etkilenen alanın dışbükey zarfı {v} km²",
      "whatif.sum.time": "Hesap süresi {v} ms",
      "whatif.h.mahalle": "En çok etkilenen mahalleler",
      "whatif.h.nearby": "400 m içindeki model adayları",
      "whatif.h.compare": "Senaryo karşılaştırması",
      "whatif.no_mahalle": "Etkilenen mahalle yok.",
      "whatif.no_nearby": "400 m içinde model adayı yok.",
      "whatif.overlap": "çakışıyor (%{v})",
      "whatif.dist": "{v} m",
      "whatif.col.place": "İlçe · mahalle",
      "whatif.col.aff": "Etkilenen",
      "whatif.col.chg": "Ort. değişim sn",
      "whatif.col.within": "{m} dk içi Δ",
      "whatif.cmp.kpi": "Gösterge",
      "whatif.cmp.mode": "Kip",
      "whatif.cmp.area": "Alan m²",
      "whatif.cmp.new": "{m} dk yeni / kayıp",
      "whatif.cmp.w": "{m} dk ağırlıklı",
      "whatif.cmp.improved": "Süresi değişen kişi",
      "whatif.cmp.mean": "Ort. Δt sn",
      "whatif.cmp.near": "Yakın aday (çakışan)",
      "whatif.cmp.note": "En çok {n} senaryo tutulur; en eski olan düşer. Başlığa tıklayınca senaryo haritada gösterilir.",
      "whatif.cmp.remove": "Senaryoyu kaldır",
      "whatif.cmp.show": "Haritada göster",
      "whatif.pdf": "PDF rapor",
      "whatif.pdf_busy": "PDF hazırlanıyor…",
      "whatif.legend.nodes_new": "Süresi kısalan talep düğümü (sn)",
      "whatif.legend.nodes_close": "Süresi uzayan talep düğümü (sn)",
      "whatif.legend.cand": "Model adayı (400 m)",
      "whatif.legend.hull": "Etkilenen alan zarfı",
      "whatif.legend.unknown": "Δt Veri yok",
      "whatif.type.create": "Oluştur",
      "whatif.type.upgrade": "İyileştir",
      "whatif.note": "Önce = yayımlanmış OD'den mevcut arza en kısa süre; sonra = min(önce, yeni alana süre). Kapasite, atama ve U/C/R/Q yeniden hesaplanmaz. Nüfus ağ düğümüne aktarılmış bina nüfusudur."
    },
    en: {
      "whatif.title": "Rapid Impact: New Park",
      "whatif.subtitle": "Draw or close a park; access impact on the walking network",
      "whatif.intro": "Draw a new park, place a point with an area, or pick an existing park to test its closure. Times use the published walking network and access rule; the result is exploratory.",
      "whatif.mode": "Access mode",
      "whatif.mode.daily": "Everyday (N0)",
      "whatif.mode.emergency": "Emergency assembly (N1)",
      "whatif.mode_hint.daily": "Existing everyday park supply; undisrupted walking network, 4.5 km/h.",
      "whatif.mode_hint.emergency": "Existing emergency assembly areas; network with slope and debris slowdown (N1). The drawn site is assumed to qualify for assembly.",
      "whatif.thr": "Thresholds",
      "whatif.min": "{m} min",
      "whatif.act.polygon": "Draw polygon",
      "whatif.act.point": "Point + area",
      "whatif.act.close": "Close a park",
      "whatif.act.cancel": "Cancel drawing",
      "whatif.area": "Area (m²)",
      "whatif.hint_close": "Click inside the existing park to close; Esc to cancel.",
      "whatif.no_park": "No park of the selected mode's supply within 30 m of the clicked point.",
      "whatif.not_closable": "This park has no published OD; its closure cannot be computed.",
      "whatif.warming": "Loading the walking network and baseline OD (a few seconds on first use)…",
      "whatif.ready": "Network ready.",
      "whatif.computing": "Computing…",
      "whatif.empty": "No scenario yet. Start with one of the buttons above.",
      "whatif.kind.new": "New park",
      "whatif.kind.close": "Closure",
      "whatif.src.drawn": "polygon",
      "whatif.src.point_area": "point + area",
      "whatif.src.existing_park": "existing park",
      "whatif.card.new": "newly served persons",
      "whatif.card.lost": "persons losing access",
      "whatif.card.w": "weighted (d·w) {v}",
      "whatif.card.gain": "mean shortening",
      "whatif.card.loss": "mean lengthening",
      "whatif.sec": "{v} s",
      "whatif.card.m2": "{v} m² per new person",
      "whatif.card.unknown": "{v} persons had a previous time beyond 30 min (Δt No data)",
      "whatif.sum.site": "Area {a} m² · geodesic {g} m²",
      "whatif.sum.access": "Access: {p} perimeter points → {n} network nodes · shortest connector {c} m",
      "whatif.sum.far": "The nearest network node is over 200 m away; read the times with care.",
      "whatif.sum.improved": "Shorter time: {p} persons ({n} nodes) · mean {g} s",
      "whatif.sum.worsened": "Longer time: {p} persons ({n} nodes) · mean {g} s",
      "whatif.sum.hull": "Convex hull of the affected area {v} km²",
      "whatif.sum.time": "Computed in {v} ms",
      "whatif.h.mahalle": "Most affected neighbourhoods",
      "whatif.h.nearby": "Model candidates within 400 m",
      "whatif.h.compare": "Scenario comparison",
      "whatif.no_mahalle": "No neighbourhood affected.",
      "whatif.no_nearby": "No model candidate within 400 m.",
      "whatif.overlap": "overlaps ({v}%)",
      "whatif.dist": "{v} m",
      "whatif.col.place": "District · neighbourhood",
      "whatif.col.aff": "Affected",
      "whatif.col.chg": "Mean change s",
      "whatif.col.within": "Δ within {m} min",
      "whatif.cmp.kpi": "Indicator",
      "whatif.cmp.mode": "Mode",
      "whatif.cmp.area": "Area m²",
      "whatif.cmp.new": "{m} min new / lost",
      "whatif.cmp.w": "{m} min weighted",
      "whatif.cmp.improved": "Persons with a changed time",
      "whatif.cmp.mean": "Mean Δt s",
      "whatif.cmp.near": "Nearby candidates (overlapping)",
      "whatif.cmp.note": "Up to {n} scenarios are kept; the oldest drops out. Click a column heading to show that scenario on the map.",
      "whatif.cmp.remove": "Remove scenario",
      "whatif.cmp.show": "Show on map",
      "whatif.pdf": "PDF report",
      "whatif.pdf_busy": "Preparing the PDF…",
      "whatif.legend.nodes_new": "Demand node with a shorter time (s)",
      "whatif.legend.nodes_close": "Demand node with a longer time (s)",
      "whatif.legend.cand": "Model candidate (400 m)",
      "whatif.legend.hull": "Affected area hull",
      "whatif.legend.unknown": "Δt No data",
      "whatif.type.create": "Create",
      "whatif.type.upgrade": "Upgrade",
      "whatif.note": "Before = shortest time to the existing supply from the published OD; after = min(before, time to the new site). Capacity, allocation and U/C/R/Q are not recomputed. Population is building population snapped to network nodes."
    }
  });

  const S = { mode: "daily", thresholds: [300, 600, 900], area: 10000, scen: [], cur: null, seq: 0, busy: false, drawing: null, ready: false, err: null };
  let panelApi = null, bound = false, pollTimer = null;

  const isOpen = () => panelApi && !panelApi.el.hidden;
  const num = (v, d = 0) => ext.fmt(v, d);
  const nd = () => `<span class="whatif-nd">${esc(t("ext.no_data"))}</span>`;
  const numOr = (v, d = 0) => (v === null || v === undefined || !Number.isFinite(+v)) ? nd() : esc(num(v, d));
  const minutes = s => num(s / 60, 1);
  const current = () => S.scen.find(x => x.id === S.cur) || null;

  /* ---------------- API ---------------- */
  async function warm() {
    try {
      const st = await ext.api(`${API}/status?warm=true`);
      S.ready = !!(st.graph_ready && st.context_ready && st.baseline_ready);
      S.err = st.error || null;
      if (!S.ready && !S.err && isOpen()) { clearTimeout(pollTimer); pollTimer = setTimeout(warm, 1500); }
    } catch (e) { S.err = e.message; }
    if (isOpen()) renderStatus();
  }
  function request(base) {
    return { ...base, mode: S.mode, thresholds: S.thresholds.slice() };
  }
  async function evaluate(base, replaceId) {
    const body = request(base);
    S.busy = true; panelApi.busy(true); renderStatus(); renderActions();
    try {
      const res = await ext.api(`${API}/evaluate`, { method: "POST", body });
      const label = `#${replaceId ? (S.scen.find(x => x.id === replaceId) || {}).n : S.seq + 1}`;
      if (replaceId && S.scen.some(x => x.id === replaceId)) {
        const sc = S.scen.find(x => x.id === replaceId); sc.req = body; sc.res = res; S.cur = sc.id;
      } else {
        S.seq += 1;
        const sc = { id: `s${S.seq}`, n: S.seq, label, req: body, res };
        S.scen.push(sc); while (S.scen.length > MAX_SCEN) S.scen.shift();
        S.cur = sc.id;
      }
      S.ready = true;
      panelApi.setProvenance(res.provenance);
      render(); drawMap(true);
    } catch (e) {
      ext.toast(t("ext.error", { msg: e.message }), 6000);
    } finally {
      S.busy = false; panelApi.busy(false); renderStatus(); renderActions();
    }
  }
  async function pdf() {
    const sc = current(); if (!sc) return;
    const note = ext.toast(t("whatif.pdf_busy"), 0);
    try {
      const res = await fetch(`${API}/report.pdf?lang=${encodeURIComponent(ext.lang())}`, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/pdf" }, body: JSON.stringify(sc.req) });
      if (!res.ok) { let msg = res.statusText; try { msg = (await res.json()).detail || msg; } catch (_) { /* keep status text */ } throw new Error(msg); }
      const blob = await res.blob();
      ext.download(`paretiz_hizli_etki_${sc.n}.pdf`, blob, "application/pdf");
    } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 6000); }
    finally { note.remove(); }
  }

  /* ---------------- drawing ---------------- */
  async function start(kind) {
    if (S.busy) return;
    if (S.drawing) { ext.clearDraw(); return; }
    S.drawing = kind; renderActions();
    // narrow screens: the panel covers the map, so fold it to its header while the user draws
    const narrow = window.matchMedia && window.matchMedia("(max-width: 720px)").matches;
    if (narrow) panelApi.el.classList.add("ext-min");
    try {
      if (kind === "polygon") {
        const f = await ext.draw("polygon");
        ext.clearDraw(); S.drawing = null; renderActions();
        await evaluate({ geometry: f.geometry });
      } else if (kind === "point") {
        const area = Number(S.area);
        if (!Number.isFinite(area) || area <= 0) throw new Error(t("whatif.area"));
        const f = await ext.draw("point");
        ext.clearDraw(); S.drawing = null; renderActions();
        await evaluate({ point: f.geometry.coordinates, area_m2: area });
      } else if (kind === "close") {
        const hint = ext.toast(t("whatif.hint_close"), 0);
        let f;
        try { f = await ext.draw("point"); } finally { hint.remove(); }
        ext.clearDraw(); S.drawing = null; renderActions();
        const [lon, lat] = f.geometry.coordinates;
        const r = await ext.api(`${API}/park-at?lon=${lon}&lat=${lat}&mode=${S.mode}`);
        if (!r.park) { ext.toast(t("whatif.no_park"), 5000); return; }
        if (!r.park.closable) { ext.toast(t("whatif.not_closable"), 5000); return; }
        await evaluate({ close_park_id: r.park.facility_id });
      }
    } catch (e) {
      if (e && e.message !== "cancelled") ext.toast(t("ext.error", { msg: e.message }), 6000);
    } finally {
      S.drawing = null;
      if (isOpen()) { renderActions(); if (narrow) panelApi.el.classList.remove("ext-min"); }
    }
  }

  /* ---------------- map ---------------- */
  function ensureLayers() {
    const m = ext.getMap(); if (!m) return false;
    const empty = { type: "FeatureCollection", features: [] };
    ["site", "nodes", "hull", "cand"].forEach(k => { if (!m.getSource(PFX + k)) ext.setGeoJSON(PFX + k, empty); });
    ext.addLayerOnce({ id: PFX + "hull", type: "line", source: PFX + "hull", paint: { "line-color": "#5b7fb8", "line-width": 1.4, "line-dasharray": [3, 2], "line-opacity": 0.85 } });
    ext.addLayerOnce({ id: PFX + "cand-fill", type: "fill", source: PFX + "cand", paint: { "fill-color": CAND, "fill-opacity": ["case", ["get", "overlaps"], 0.35, 0.12] } });
    ext.addLayerOnce({ id: PFX + "cand-line", type: "line", source: PFX + "cand", paint: { "line-color": CAND, "line-width": ["case", ["get", "overlaps"], 2.4, 1.3], "line-dasharray": [2, 1.5] } });
    ext.addLayerOnce({ id: PFX + "site-fill", type: "fill", source: PFX + "site", paint: { "fill-color": ["get", "_c"], "fill-opacity": 0.3 } });
    ext.addLayerOnce({ id: PFX + "site-line", type: "line", source: PFX + "site", paint: { "line-color": ["get", "_c"], "line-width": 2.6 } });
    ext.addLayerOnce({ id: PFX + "nodes", type: "circle", source: PFX + "nodes", paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, ["interpolate", ["linear"], ["get", "d"], 0, 2, 200, 5], 16, ["interpolate", ["linear"], ["get", "d"], 0, 4, 200, 10]],
      "circle-color": ["get", "_c"], "circle-opacity": 0.9,
      "circle-stroke-color": ext.isDark() ? "#1d1a17" : "#ffffff", "circle-stroke-width": 0.6 } });
    return true;
  }
  function nodeColour(res) {
    const close = res.kind === "close";
    const vals = (res.nodes.features || []).map(f => f.properties.dt_s).filter(v => v !== null).map(v => Math.abs(v));
    const ramp = ext.ramp(close ? "heat" : "teal", 5).slice(1);
    const br = vals.length >= 4 ? ext.breaks(vals, 4, "quantile") : vals.length ? [Math.max(...vals)] : [];
    const col = v => { if (v === null || v === undefined) return "#8a8178"; const a = Math.abs(v); let i = br.findIndex(b => a <= b); if (i < 0) i = br.length; return ramp[Math.min(i, ramp.length - 1)]; };
    const legend = []; let lo = 0;
    br.forEach((b, i) => { legend.push({ c: ramp[Math.min(i, ramp.length - 1)], label: `${num(lo, 0)}–${num(b, 0)}` }); lo = b; });
    if (vals.length && Math.max(...vals) > lo) legend.push({ c: ramp[Math.min(br.length, ramp.length - 1)], label: `> ${num(lo, 0)}` });
    return { col, legend };
  }
  function drawMap(zoom) {
    ext.whenMap(() => {
      if (!isOpen() || !ensureLayers()) return;
      const sc = current();
      const empty = { type: "FeatureCollection", features: [] };
      if (!sc) { ["site", "nodes", "hull", "cand"].forEach(k => ext.setGeoJSON(PFX + k, empty)); return; }
      const res = sc.res, close = res.kind === "close";
      const site = { type: "FeatureCollection", features: [{ type: "Feature", geometry: res.geometry, properties: { _c: close ? SITE_CLOSE : SITE_NEW } }] };
      ext.setGeoJSON(PFX + "site", site);
      const { col } = nodeColour(res);
      ext.setGeoJSON(PFX + "nodes", { type: "FeatureCollection", features: (res.nodes.features || []).map(f => ({ ...f, properties: { ...f.properties, _c: col(f.properties.dt_s) } })) });
      ext.setGeoJSON(PFX + "hull", res.hull ? { type: "FeatureCollection", features: [{ type: "Feature", geometry: res.hull, properties: {} }] } : empty);
      ext.setGeoJSON(PFX + "cand", { type: "FeatureCollection", features: (res.nearby_candidates || []).map(c => ({ type: "Feature", geometry: c.geometry, properties: { id: c.id, overlaps: !!c.overlaps } })) });
      if (zoom) ext.fitGeoJSON(res.hull ? { type: "FeatureCollection", features: [{ type: "Feature", geometry: res.hull }, site.features[0]] } : site, 70);
    });
  }
  function clearMap() { ext.removeByPrefix(PFX); }

  /* ---------------- rendering ---------------- */
  function chips() {
    const modes = ["daily", "emergency"].map(m => `<button type="button" class="whatif-chip" data-mode="${m}" aria-pressed="${S.mode === m}">${esc(t(`whatif.mode.${m}`))}</button>`).join("");
    const thr = THR_CHOICES.map(s => `<button type="button" class="whatif-chip" data-thr="${s}" aria-pressed="${S.thresholds.includes(s)}">${esc(t("whatif.min", { m: s / 60 }))}</button>`).join("");
    return `<div class="whatif-row"><span class="whatif-lbl">${esc(t("whatif.mode"))}</span><div class="whatif-chips" role="group" aria-label="${esc(t("whatif.mode"))}">${modes}</div></div>
      <p class="whatif-hint">${esc(t(`whatif.mode_hint.${S.mode}`))}</p>
      <div class="whatif-row"><span class="whatif-lbl">${esc(t("whatif.thr"))}</span><div class="whatif-chips" role="group" aria-label="${esc(t("whatif.thr"))}">${thr}</div></div>`;
  }
  function actionsHtml() {
    const b = (k, key) => `<button type="button" class="ext-btn${S.drawing === k ? " primary" : ""}" data-act-w="${k}" aria-pressed="${S.drawing === k}" ${S.busy ? "disabled" : ""}>${esc(S.drawing === k ? t("whatif.act.cancel") : t(key))}</button>`;
    return `${b("polygon", "whatif.act.polygon")}
      <span class="whatif-pt">${b("point", "whatif.act.point")}<label class="whatif-area"><span class="whatif-vh">${esc(t("whatif.area"))}</span>
        <input type="number" min="100" max="2000000" step="100" value="${esc(String(S.area))}" data-area aria-label="${esc(t("whatif.area"))}" title="${esc(t("whatif.area"))}"><small>m²</small></label></span>
      ${b("close", "whatif.act.close")}`;
  }
  function renderActions() { const el = panelApi && panelApi.body.querySelector(".whatif-actions"); if (el) el.innerHTML = actionsHtml(); }
  function renderStatus() {
    const el = panelApi && panelApi.body.querySelector(".whatif-status"); if (!el) return;
    if (S.err) el.innerHTML = `<p class="whatif-err">${esc(t("ext.error", { msg: S.err }))}</p>`;
    else if (S.busy) el.innerHTML = `<p class="whatif-muted">${esc(t("whatif.computing"))}</p>`;
    else if (!S.ready) el.innerHTML = `<p class="whatif-muted">${esc(t("whatif.warming"))}</p>`;
    else el.innerHTML = "";
  }
  function cards(res) {
    const close = res.kind === "close";
    return `<div class="whatif-cards">${res.totals.map(x => {
      const main = close ? x.pop_lost : x.pop_new, w = close ? x.wpop_lost : x.wpop_new, dt = close ? x.mean_loss_lost_s : x.mean_gain_new_s;
      const unk = close ? x.pop_lost_after_unknown : x.pop_new_before_unknown;
      return `<div class="whatif-card${close ? " close" : ""}"><span class="whatif-card-thr">${esc(t("whatif.min", { m: minutes(x.threshold_s) }))}</span>
        <b>${numOr(main)}</b><span>${esc(t(close ? "whatif.card.lost" : "whatif.card.new"))}</span>
        <small>${esc(t("whatif.card.w", { v: num(w, 1) }))}</small>
        <small>${esc(t(close ? "whatif.card.loss" : "whatif.card.gain"))} ${dt === null ? nd() : esc(t("whatif.sec", { v: num(dt, 0) }))}</small>
        ${!close && x.m2_per_new_person !== null ? `<small>${esc(t("whatif.card.m2", { v: num(x.m2_per_new_person, 1) }))}</small>` : ""}
        ${unk > 0 ? `<small class="whatif-muted">${esc(t("whatif.card.unknown", { v: num(unk, 0) }))}</small>` : ""}</div>`;
    }).join("")}</div>`;
  }
  function summary(res) {
    const s = res.site, a = res.access, close = res.kind === "close";
    const lines = [];
    const head = close ? `${t("whatif.kind.close")} · ${s.park_id || ""}${s.name ? " · " + ext.titleTR(s.name) : ""}` : `${t("whatif.kind.new")} · ${t("whatif.src." + s.source)}`;
    lines.push(`<strong>${esc(head)}</strong> · ${esc(t(`whatif.mode.${res.mode}`))}`);
    lines.push(esc(t("whatif.sum.site", { a: num(s.area_m2, 0), g: num(s.area_geodesic_m2, 0) })));
    if (a) lines.push(esc(t("whatif.sum.access", { p: a.points, n: a.distinct_nodes, c: num(a.min_connector_m, 0) })));
    if (a && a.flag === "far_connector") lines.push(`<span class="whatif-warn">${esc(t("whatif.sum.far"))}</span>`);
    lines.push(close ? esc(t("whatif.sum.worsened", { p: num(res.worsened_pop, 0), n: res.worsened_nodes, g: res.mean_loss_s === null ? t("ext.no_data") : num(res.mean_loss_s, 0) }))
      : esc(t("whatif.sum.improved", { p: num(res.improved_pop, 0), n: res.improved_nodes, g: res.mean_gain_s === null ? t("ext.no_data") : num(res.mean_gain_s, 0) })));
    if (res.hull_area_km2 !== null && res.hull_area_km2 !== undefined) lines.push(esc(t("whatif.sum.hull", { v: num(res.hull_area_km2, 2) })));
    lines.push(`<span class="whatif-muted">${esc(t("whatif.sum.time", { v: num(res.elapsed_ms, 0) }))}</span>`);
    return `<ul class="whatif-sum">${lines.map(l => `<li>${l}</li>`).join("")}</ul>`;
  }
  function legend(res) {
    const close = res.kind === "close"; const { legend: lg } = nodeColour(res);
    const items = lg.map(x => `<span><i style="background:${esc(x.c)}"></i>${esc(x.label)}</span>`).join("");
    return `<div class="ext-legend whatif-legend"><strong>${esc(t(close ? "whatif.legend.nodes_close" : "whatif.legend.nodes_new"))}</strong>${items}
      <span><i style="background:#8a8178"></i>${esc(t("whatif.legend.unknown"))}</span>
      <span><i class="line" style="border-color:${CAND}"></i>${esc(t("whatif.legend.cand"))}</span>
      <span><i class="line" style="border-color:#5b7fb8"></i>${esc(t("whatif.legend.hull"))}</span></div>`;
  }
  function mahalleTable(res) {
    const rows = res.mahalle_top || [];
    if (!rows.length) return `<p class="whatif-muted">${esc(t("whatif.no_mahalle"))}</p>`;
    const thr = res.thresholds_s[Math.min(1, res.thresholds_s.length - 1)];
    return `<div class="ext-table-wrap whatif-tw"><table class="ext-table whatif-table"><thead><tr><th>${esc(t("whatif.col.place"))}</th><th>${esc(t("whatif.col.aff"))}</th><th>${esc(t("whatif.col.chg"))}</th><th>${esc(t("whatif.col.within", { m: minutes(thr) }))}</th></tr></thead><tbody>
      ${rows.map(m => `<tr tabindex="0" data-fly="${esc(m.lon)},${esc(m.lat)}" title="${esc(t("whatif.cmp.show"))}"><td class="whatif-place">${esc(ext.placeName(m.ilce, m.mahalle) || m.unit_id)}</td>
        <td class="num">${numOr(m.affected_pop)}</td><td class="num">${numOr(m.mean_change_s)}</td><td class="num">${numOr(m.delta_within[String(thr)])}</td></tr>`).join("")}
      </tbody></table></div>`;
  }
  function nearbyList(res) {
    const rows = res.nearby_candidates || [];
    if (!rows.length) return `<p class="whatif-muted">${esc(t("whatif.no_nearby"))}</p>`;
    return `<ul class="whatif-near">${rows.slice(0, 20).map(c => `<li class="${c.overlaps ? "ov" : ""}"><code>${esc(c.id)}</code>
      <span>${esc(c.type ? t("whatif.type." + c.type) : t("ext.no_data"))}</span>
      <small>${c.overlaps ? esc(t("whatif.overlap", { v: num(100 * (c.overlap_share_of_site || 0), 0) })) : esc(t("whatif.dist", { v: num(c.dist_m, 0) }))}</small></li>`).join("")}</ul>`;
  }
  function compareTable() {
    if (S.scen.length < 1) return "";
    const thrs = [...new Set(S.scen.flatMap(s => s.res.thresholds_s))].sort((a, b) => a - b);
    const cols = S.scen.map(s => `<th scope="col" class="${s.id === S.cur ? "cur" : ""}"><button type="button" class="whatif-sbtn" data-show="${esc(s.id)}" title="${esc(t("whatif.cmp.show"))}">${esc(s.label)} <small>${esc(t(s.res.kind === "close" ? "whatif.kind.close" : "whatif.kind.new"))}</small></button>
      <button type="button" class="whatif-x" data-del="${esc(s.id)}" aria-label="${esc(t("whatif.cmp.remove"))} ${esc(s.label)}">×</button></th>`).join("");
    const row = (label, fn) => `<tr><th scope="row">${esc(label)}</th>${S.scen.map(s => `<td class="num${s.id === S.cur ? " cur" : ""}">${fn(s.res)}</td>`).join("")}</tr>`;
    const tot = (res, thr) => res.totals.find(x => x.threshold_s === thr);
    const rows = [
      row(t("whatif.cmp.mode"), r => esc(r.network)),
      row(t("whatif.cmp.area"), r => numOr(r.site.area_m2)),
      ...thrs.map(thr => row(t("whatif.cmp.new", { m: minutes(thr) }), r => { const x = tot(r, thr); return x ? `${esc(num(x.pop_new, 0))} / ${esc(num(x.pop_lost, 0))}` : nd(); })),
      ...thrs.map(thr => row(t("whatif.cmp.w", { m: minutes(thr) }), r => { const x = tot(r, thr); return x ? esc(num(r.kind === "close" ? x.wpop_lost : x.wpop_new, 1)) : nd(); })),
      row(t("whatif.cmp.improved"), r => numOr(r.kind === "close" ? r.worsened_pop : r.improved_pop)),
      row(t("whatif.cmp.mean"), r => { const v = r.kind === "close" ? r.mean_loss_s : r.mean_gain_s; return v === null ? nd() : esc((r.kind === "close" ? "+" : "−") + num(v, 0)); }),
      row(t("whatif.cmp.near"), r => esc(`${(r.nearby_candidates || []).length} (${(r.nearby_candidates || []).filter(c => c.overlaps).length})`))
    ];
    return `<h5>${esc(t("whatif.h.compare"))}</h5><div class="ext-table-wrap whatif-tw"><table class="ext-table whatif-cmp"><thead><tr><th scope="col">${esc(t("whatif.cmp.kpi"))}</th>${cols}</tr></thead><tbody>${rows.join("")}</tbody></table></div>
      <p class="whatif-muted whatif-small">${esc(t("whatif.cmp.note", { n: MAX_SCEN }))}</p>`;
  }
  function render() {
    if (!panelApi) return;
    const sc = current();
    const res = sc && sc.res;
    panelApi.body.innerHTML = `<div class="whatif-root">
      <p class="whatif-intro">${esc(t("whatif.intro"))}</p>
      ${chips()}
      <div class="whatif-actions">${actionsHtml()}</div>
      <div class="whatif-status" aria-live="polite"></div>
      ${res ? `<section class="whatif-res" aria-label="${esc(sc.label)}">
        <div class="whatif-reshead"><h4>${esc(sc.label)}</h4><button type="button" class="ext-btn" data-pdf>${esc(t("whatif.pdf"))}</button></div>
        ${summary(res)}${cards(res)}${legend(res)}
        <h5>${esc(t("whatif.h.mahalle"))}</h5>${mahalleTable(res)}
        <h5>${esc(t("whatif.h.nearby"))}</h5>${nearbyList(res)}
      </section>` : `<p class="whatif-muted">${esc(t("whatif.empty"))}</p>`}
      ${compareTable()}
      <p class="ext-note whatif-small">${esc(t("whatif.note"))}</p>
    </div>`;
    renderStatus();
  }

  /* ---------------- events ---------------- */
  function bind() {
    if (bound) return; bound = true;
    const body = panelApi.body;
    body.addEventListener("click", ev => {
      const el = ev.target.closest("button, tr[data-fly]"); if (!el) return;
      if (el.dataset.actW) { start(el.dataset.actW); return; }
      if (el.dataset.mode) { if (S.mode === el.dataset.mode) return; S.mode = el.dataset.mode; reevaluate(); return; }
      if (el.dataset.thr) {
        const v = Number(el.dataset.thr); const has = S.thresholds.includes(v);
        if (has && S.thresholds.length === 1) return;
        S.thresholds = has ? S.thresholds.filter(x => x !== v) : [...S.thresholds, v].sort((a, b) => a - b);
        reevaluate(); return;
      }
      if (el.dataset.pdf !== undefined) { pdf(); return; }
      if (el.dataset.show) { S.cur = el.dataset.show; const sc = current(); if (sc) panelApi.setProvenance(sc.res.provenance); render(); drawMap(true); return; }
      if (el.dataset.del) { S.scen = S.scen.filter(x => x.id !== el.dataset.del); if (S.cur === el.dataset.del) S.cur = S.scen.length ? S.scen[S.scen.length - 1].id : null; render(); drawMap(false); return; }
      if (el.dataset.fly) fly(el.dataset.fly);
    });
    body.addEventListener("keydown", ev => { const tr = ev.target.closest("tr[data-fly]"); if (tr && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); fly(tr.dataset.fly); } });
    body.addEventListener("change", ev => { if (ev.target.matches("[data-area]")) { const v = Number(ev.target.value); if (Number.isFinite(v) && v > 0) S.area = v; } });
  }
  function fly(spec) {
    const [lon, lat] = String(spec).split(",").map(Number);
    const m = ext.getMap(); if (m && Number.isFinite(lon) && Number.isFinite(lat)) m.flyTo({ center: [lon, lat], zoom: Math.max(m.getZoom(), 14.5), duration: 700 });
  }
  function reevaluate() {
    const sc = current();
    if (sc && !S.busy) { const base = { ...sc.req }; delete base.mode; delete base.thresholds; evaluate(base, sc.id); }
    else render();
  }

  ext.on("lang", () => { if (panelApi) render(); });
  ext.on("theme", () => { if (isOpen() && current()) { ext.removeByPrefix(PFX + "nodes"); drawMap(false); } });
  ext.on("panel-close", id => { if (id === ID) { if (S.drawing) ext.clearDraw(); S.drawing = null; clearTimeout(pollTimer); clearMap(); } });
  ext.on("panel-open", id => { if (id === ID && current()) drawMap(false); });

  function open() {
    panelApi = ext.panel(ID, { titleKey: "whatif.title", icon: "✚" });
    panelApi.el.classList.add("whatif-panel");
    bind();
    render();
    panelApi.show();
    if (!S.ready) warm();
    else if (current()) drawMap(false);
  }

  ext.register({
    id: ID, icon: "✚", titleKey: "whatif.title", subtitleKey: "whatif.subtitle",
    keywords: ["yeni park", "new park", "etki", "impact", "what-if", "erişim", "access", "kapat", "close", "senaryo", "scenario", "izokron"],
    open
  });
})();
