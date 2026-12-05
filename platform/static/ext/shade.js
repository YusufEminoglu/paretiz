/* PARETİZ ext module: shade — Gölge ve Güneş (Shade and Sun).
 *
 * Target = an existing park, a model candidate or a drawn polygon. Hourly shaded
 * share (up to four dates on one chart), a shadow map that follows a time slider
 * (with play), a sun-hours grid overlay and the 12–16 h "serin saat" summary.
 * Data: /api/v1/ext/shade/*. Everything is exploratory; missing stays "Veri yok".
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/shade";
  const PREFIX = "ext-shade";
  const PRESETS = [
    ["summer_solstice", 6, 21], ["spring_equinox", 3, 21], ["autumn_equinox", 9, 23], ["winter_solstice", 12, 21], ["hot_day", 7, 25]
  ];
  const MAX_DATES = 4;
  const SERIES_COLORS = ["#1f9b8e", "#c96e52", "#cf9836", "#5b7fb8"];
  const SUN_RAMP = ["#283a6e", "#4b5d8f", "#7b7f9e", "#b59a77", "#e3b54f", "#f6d55c"];
  const T_MIN = 6 * 60, T_MAX = 20 * 60, T_STEP = 15;

  ext.strings({
    tr: {
      "shade.title": "Gölge ve Güneş",
      "shade.subtitle": "Bina gölgesi, güneşlenme saati, serin saat",
      "shade.target": "Hedef alan",
      "shade.pick": "Haritadan seç",
      "shade.pick_hint": "Haritada bir park, aday alan veya çokgen nesneye tıklayın.",
      "shade.draw": "Çokgen çiz",
      "shade.id_label": "Park veya aday kimliği",
      "shade.id_ph": "ör. OS02083 veya CRE00001",
      "shade.load": "Getir",
      "shade.no_target": "Henüz hedef yok. Haritadan bir park ya da aday seçin, kimlik yazın veya çokgen çizin.",
      "shade.target_park": "Park {id}",
      "shade.target_candidate": "Aday {id}",
      "shade.target_polygon": "Çizilen alan",
      "shade.area": "{v} m²",
      "shade.not_polygon": "Seçilen nesne alansal değil; bir park, aday alan veya çokgen seçin.",
      "shade.date": "Tarih",
      "shade.preset.summer_solstice": "21 Haziran",
      "shade.preset.spring_equinox": "21 Mart",
      "shade.preset.autumn_equinox": "23 Eylül",
      "shade.preset.winter_solstice": "21 Aralık",
      "shade.preset.hot_day": "Sıcak gün (25 Temmuz)",
      "shade.compare_add": "Karşılaştırmaya ekle",
      "shade.compare_full": "En çok {n} tarih karşılaştırılır.",
      "shade.compare_remove": "{d} tarihini çıkar",
      "shade.compare_label": "Karşılaştırılan tarihler",
      "shade.time": "Saat",
      "shade.play": "Oynat",
      "shade.pause": "Duraklat",
      "shade.sun_pos": "Güneş: azimut {az}°, yükseklik {el}°",
      "shade.sun_low": "Güneş {min}° altında; gölge hesaplanmaz.",
      "shade.sun_times": "Doğuş {rise} · tepe {noon} ({el}°) · batış {set}",
      "shade.show_shadows": "Gölgeleri haritada göster",
      "shade.storey": "Yüksekliği eksik binalarda kat × 3 m varsay",
      "shade.storey_hint": "Varsayım; açıkken sonuçlarda ayrıca belirtilir.",
      "shade.view3d": "3B görünüm",
      "shade.no_buildings_layer": "Binaları 3B görmek için katman listesinden İBB binaları katmanını açın.",
      "shade.analyze": "Gölge payını hesapla",
      "shade.sunhours": "Güneşlenme ızgarası",
      "shade.sun_overlay": "Izgarayı haritada göster",
      "shade.chart_title": "Saatlik gölge payı (%)",
      "shade.chart_aria": "Hedef alanın saatlik gölgede kalan payı, seçili tarihler için",
      "shade.axis_share": "Gölge payı %",
      "shade.kpi.mean_share": "Gün içi ortalama gölge payı",
      "shade.kpi.cool_mean": "Serin saat: 12–16 ortalama gölge",
      "shade.kpi.cool_always": "12–16 boyunca hep gölgede",
      "shade.kpi.open_ground": "Açık zemin",
      "shade.kpi.buildings": "300 m içindeki bina",
      "shade.kpi.missing": "Yüksekliği eksik bina",
      "shade.kpi.assumed": "Kat varsayımlı bina",
      "shade.kpi.sun_mean": "Ortalama güneşlenme",
      "shade.kpi.sun_range": "En az – en çok",
      "shade.kpi.possible": "Olası güneşlenme",
      "shade.kpi.ge2": "≥ 2 saat güneş alan pay",
      "shade.hours_v": "{v} sa",
      "shade.pct_v": "%{v}",
      "shade.cool_not_summer": "Seçilen tarih yaz ayı değil; serin saat özeti yine de bu tarih için verilir.",
      "shade.legend": "Doğrudan güneş saati ({d})",
      "shade.legend_cell": "{c} m hücre, {s} dk adım",
      "shade.zoom_in": "Gölge haritası için yakınlaşın (görünüm çok geniş).",
      "shade.shadow_count": "{n} gölge parçası · {ms} ms",
      "shade.dl_csv": "Saatlik CSV",
      "shade.dl_shadows": "Gölgeler GeoJSON",
      "shade.dl_grid": "Izgara GeoJSON",
      "shade.method": "Binalar düz çatılı prizma kabul edilir (b_height); gölge, taban, ötelenmiş çatı ve kenar süpürme alanlarının birleşimidir. Güneş konumu NOAA/Meeus denklemleriyle, yerel saat UTC+3. Arazi, ağaç ve çatı biçimi modellenmez; güneş 3° altındayken adım hesaplanmaz. Sonuçlar keşifseldir, alan önermez.",
      "shade.err_too_large": "Alan hesap sınırını aşıyor: {msg}",
      "shade.timing": "Hesap süresi {ms} ms"
    },
    en: {
      "shade.title": "Shade and Sun",
      "shade.subtitle": "Building shadow, sun hours, cool hours",
      "shade.target": "Target area",
      "shade.pick": "Pick on map",
      "shade.pick_hint": "Click a park, a candidate site or any polygon feature on the map.",
      "shade.draw": "Draw polygon",
      "shade.id_label": "Park or candidate id",
      "shade.id_ph": "e.g. OS02083 or CRE00001",
      "shade.load": "Load",
      "shade.no_target": "No target yet. Pick a park or a candidate on the map, type an id or draw a polygon.",
      "shade.target_park": "Park {id}",
      "shade.target_candidate": "Candidate {id}",
      "shade.target_polygon": "Drawn area",
      "shade.area": "{v} m²",
      "shade.not_polygon": "The selected feature is not an area; pick a park, a candidate site or a polygon.",
      "shade.date": "Date",
      "shade.preset.summer_solstice": "21 June",
      "shade.preset.spring_equinox": "21 March",
      "shade.preset.autumn_equinox": "23 September",
      "shade.preset.winter_solstice": "21 December",
      "shade.preset.hot_day": "Hot day (25 July)",
      "shade.compare_add": "Add to comparison",
      "shade.compare_full": "At most {n} dates can be compared.",
      "shade.compare_remove": "Remove {d}",
      "shade.compare_label": "Compared dates",
      "shade.time": "Time",
      "shade.play": "Play",
      "shade.pause": "Pause",
      "shade.sun_pos": "Sun: azimuth {az}°, elevation {el}°",
      "shade.sun_low": "Sun below {min}°; no shadow is computed.",
      "shade.sun_times": "Sunrise {rise} · noon {noon} ({el}°) · sunset {set}",
      "shade.show_shadows": "Show shadows on the map",
      "shade.storey": "Assume storeys × 3 m where height is missing",
      "shade.storey_hint": "An assumption; flagged in the results when on.",
      "shade.view3d": "3D view",
      "shade.no_buildings_layer": "Turn on the İBB buildings layer in the layer list to see buildings in 3D.",
      "shade.analyze": "Compute shaded share",
      "shade.sunhours": "Sun-hours grid",
      "shade.sun_overlay": "Show the grid on the map",
      "shade.chart_title": "Hourly shaded share (%)",
      "shade.chart_aria": "Hourly shaded share of the target area for the selected dates",
      "shade.axis_share": "Shaded %",
      "shade.kpi.mean_share": "Mean shaded share over the day",
      "shade.kpi.cool_mean": "Cool hours: mean shade 12–16",
      "shade.kpi.cool_always": "Shaded throughout 12–16",
      "shade.kpi.open_ground": "Open ground",
      "shade.kpi.buildings": "Buildings within 300 m",
      "shade.kpi.missing": "Buildings with missing height",
      "shade.kpi.assumed": "Buildings with assumed storeys",
      "shade.kpi.sun_mean": "Mean sun hours",
      "shade.kpi.sun_range": "Min – max",
      "shade.kpi.possible": "Possible sunshine",
      "shade.kpi.ge2": "Share with ≥ 2 h of sun",
      "shade.hours_v": "{v} h",
      "shade.pct_v": "{v}%",
      "shade.cool_not_summer": "The selected date is not in summer; the cool-hours summary is still given for it.",
      "shade.legend": "Hours of direct sun ({d})",
      "shade.legend_cell": "{c} m cells, {s} min steps",
      "shade.zoom_in": "Zoom in for the shadow map (the view is too wide).",
      "shade.shadow_count": "{n} shadow parts · {ms} ms",
      "shade.dl_csv": "Hourly CSV",
      "shade.dl_shadows": "Shadows GeoJSON",
      "shade.dl_grid": "Grid GeoJSON",
      "shade.method": "Buildings are flat-roofed prisms (b_height); a shadow is the union of the footprint, the shifted roof and the swept edges. Sun position from the NOAA/Meeus equations, local time UTC+3. Terrain, trees and roof shapes are not modelled; steps with the sun below 3° are not computed. Results are exploratory and do not recommend a site.",
      "shade.err_too_large": "The area exceeds the computation limit: {msg}",
      "shade.timing": "Computed in {ms} ms"
    }
  });

  const S = {
    target: null, dates: [], date: "", minutes: 12 * 60, playing: false, playTimer: null,
    showShadows: true, showSun: true, storey: false, picking: false,
    analysis: null, sun: null, sunGrid: null, shadows: null, shadowNote: "", sunInfo: null,
    abortShadow: null, debounce: null, moveHandler: null, busyCount: 0, drawing: false
  };
  let panelApi = null;

  const pad2 = n => String(n).padStart(2, "0");
  const hhmm = m => `${pad2(Math.floor(m / 60))}:${pad2(m % 60)}`;
  const yearNow = () => new Date().getFullYear();
  const presetDate = key => { const p = PRESETS.find(x => x[0] === key); return p ? `${yearNow()}-${pad2(p[1])}-${pad2(p[2])}` : ""; };
  const fmtNum = (v, d = 0) => ext.fmt(v, d);
  const pct = v => (v === null || v === undefined || !Number.isFinite(+v)) ? t("ext.no_data") : t("shade.pct_v", { v: (100 * v).toLocaleString(P.locale(), { maximumFractionDigits: 1 }) });
  const hrs = v => (v === null || v === undefined || !Number.isFinite(+v)) ? t("ext.no_data") : t("shade.hours_v", { v: (+v).toLocaleString(P.locale(), { maximumFractionDigits: 1 }) });
  const dateLabel = iso => { const p = PRESETS.find(x => presetDate(x[0]) === iso); if (p) return t(`shade.preset.${p[0]}`); try { return new Date(`${iso}T12:00:00`).toLocaleDateString(P.locale(), { day: "numeric", month: "long", year: "numeric" }); } catch (_) { return iso; } };
  const isOpen = () => panelApi && !panelApi.el.hidden;

  function busy(delta) { S.busyCount = Math.max(0, S.busyCount + delta); panelApi && panelApi.busy(S.busyCount > 0); }
  function fail(e) {
    if (e && e.name === "AbortError") return;
    const msg = e && e.message ? e.message : String(e);
    ext.toast(t("ext.error", { msg }));
  }

  /* ---------- target ---------- */
  function targetBody() {
    const tg = S.target; if (!tg) return null;
    return tg.type === "polygon" ? { type: "polygon", geometry: tg.geometry } : { type: tg.type, id: tg.id };
  }
  function setTarget(tg) {
    S.target = tg; S.analysis = null; S.sunGrid = null;
    ext.removeByPrefix(`${PREFIX}-sun`);
    drawTarget(); render();
    analyze();
  }
  function idTarget(raw) {
    const id = String(raw || "").trim().toUpperCase();
    if (/^OS\d+$/.test(id)) return { type: "park", id };
    if (/^(CRE|CRN|UPG|PRO)\d+$/.test(id)) return { type: "candidate", id };
    return null;
  }
  function targetFromSelect(detail) {
    const p = (detail && detail.properties) || {};
    if (p.os_id) return { type: "park", id: String(p.os_id) };
    const cid = p.candidate_id || p.id;
    if (cid && idTarget(cid)) return idTarget(cid);
    const g = detail && detail.geometry;
    if (g && (g.type === "Polygon" || g.type === "MultiPolygon")) return { type: "polygon", geometry: g, label: detail.title || null };
    return null;
  }
  function startPick() {
    if (S.drawing) ext.clearDraw();
    S.picking = !S.picking; render();
    if (S.picking) ext.toast(t("shade.pick_hint"));
  }
  async function startDraw() {
    S.picking = false;
    S.drawing = true;
    try {
      const feat = await ext.draw("polygon");
      ext.removeByPrefix("ext-draw");
      setTarget({ type: "polygon", geometry: feat.geometry });
    } catch (e) { if (e && e.message !== "cancelled") fail(e); }
    finally { S.drawing = false; }
  }
  ext.on("select", detail => {
    if (!isOpen() || !S.picking || ext.isDrawing()) return;
    const tg = targetFromSelect(detail);
    if (!tg) { ext.toast(t("shade.not_polygon")); return; }
    S.picking = false;
    setTarget(tg);
  });

  /* ---------- map layers ---------- */
  function buildingLayerId() {
    const m = ext.getMap(); if (!m) return undefined;
    const l = (m.getStyle().layers || []).find(x => x.type === "fill-extrusion" && !x.id.startsWith(PREFIX));
    return l ? l.id : undefined;
  }
  function drawTarget() {
    ext.whenMap(() => {
      const geom = S.analysis && S.analysis.target ? S.analysis.target.geometry : (S.target && S.target.geometry);
      const fc = { type: "FeatureCollection", features: geom ? [{ type: "Feature", properties: {}, geometry: geom }] : [] };
      ext.setGeoJSON(`${PREFIX}-target`, fc);
      ext.addLayerOnce({ id: `${PREFIX}-target-line`, type: "line", source: `${PREFIX}-target`, paint: { "line-color": "#1f9b8e", "line-width": 2.4, "line-dasharray": [3, 1.5] } });
    });
  }
  function drawShadows() {
    ext.whenMap(m => {
      const fc = S.showShadows && S.shadows ? S.shadows : { type: "FeatureCollection", features: [] };
      ext.setGeoJSON(`${PREFIX}-shadow`, { type: "FeatureCollection", features: fc.features || [] });
      ext.addLayerOnce({ id: `${PREFIX}-shadow-fill`, type: "fill", source: `${PREFIX}-shadow`,
        paint: { "fill-color": ext.isDark() ? "#05070f" : "#1d2340", "fill-opacity": 0.38 } }, buildingLayerId());
      if (m.getLayer(`${PREFIX}-shadow-fill`)) m.setPaintProperty(`${PREFIX}-shadow-fill`, "fill-color", ext.isDark() ? "#05070f" : "#1d2340");
      if (m.getLayer(`${PREFIX}-target-line`)) m.moveLayer(`${PREFIX}-target-line`);
    });
  }
  function rampColor(v, max) {
    if (!Number.isFinite(v)) return null;
    const x = max > 0 ? Math.max(0, Math.min(1, v / max)) : 0;
    return SUN_RAMP[Math.min(SUN_RAMP.length - 1, Math.floor(x * (SUN_RAMP.length - 1) + 1e-9))];
  }
  function drawSunGrid() {
    const g = S.sunGrid;
    ext.removeByPrefix(`${PREFIX}-sun`);
    if (!g || !S.showSun) return;
    ext.whenMap(m => {
      const cv = document.createElement("canvas"); cv.width = g.nx; cv.height = g.ny;
      const ctx = cv.getContext("2d"); const img = ctx.createImageData(g.nx, g.ny);
      const max = g.possible_hours || g.max || 1;
      g.values.forEach((v, i) => {
        const c = v === null ? null : rampColor(v, max); if (!c) return;
        const n = parseInt(c.slice(1), 16);
        img.data[i * 4] = (n >> 16) & 255; img.data[i * 4 + 1] = (n >> 8) & 255; img.data[i * 4 + 2] = n & 255; img.data[i * 4 + 3] = 215;
      });
      ctx.putImageData(img, 0, 0);
      m.addSource(`${PREFIX}-sun`, { type: "image", url: cv.toDataURL("image/png"), coordinates: g.corners });
      ext.addLayerOnce({ id: `${PREFIX}-sun-layer`, type: "raster", source: `${PREFIX}-sun`, paint: { "raster-opacity": 0.8, "raster-resampling": "nearest", "raster-fade-duration": 0 } }, buildingLayerId());
      if (m.getLayer(`${PREFIX}-shadow-fill`)) m.moveLayer(`${PREFIX}-shadow-fill`, buildingLayerId());
      if (m.getLayer(`${PREFIX}-target-line`)) m.moveLayer(`${PREFIX}-target-line`);
    });
  }

  /* ---------- data ---------- */
  function viewBbox() {
    const m = ext.getMap(); if (!m) return null;
    const b = m.getBounds();
    return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()];
  }
  /** Mirrors the server limits (2.5 km² view, 3 km diagonal) so wide views never send a request that would get 413. */
  const MAX_VIEW_M2 = 2.5e6, MAX_VIEW_DIAG_M = 3000, MIN_SHADOW_ZOOM = 13;
  function boxFits(box) {
    if (!box) return false;
    const lat = (box[1] + box[3]) / 2 * Math.PI / 180;
    const w = (box[2] - box[0]) * 111320 * Math.cos(lat), h = (box[3] - box[1]) * 110540;
    return w * h <= MAX_VIEW_M2 * 0.98 && Math.hypot(w, h) <= MAX_VIEW_DIAG_M * 0.98;
  }
  function targetBbox() {
    const g = S.analysis && S.analysis.target && S.analysis.target.geometry; if (!g) return null;
    let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
    const walk = x => { if (typeof x[0] === "number") { a = Math.min(a, x[0]); c = Math.max(c, x[0]); b = Math.min(b, x[1]); d = Math.max(d, x[1]); } else x.forEach(walk); };
    walk(g.coordinates);
    const px = 0.004, py = 0.003;
    return [a - px, b - py, c + px, d + py];
  }
  async function loadShadows() {
    if (!isOpen()) return;
    if (S.abortShadow) S.abortShadow.abort();
    const ctrl = new AbortController(); S.abortShadow = ctrl;
    const date = S.date || presetDate("summer_solstice");
    const q = box => `${API}/shadows?bbox=${box.map(v => v.toFixed(6)).join(",")}&date=${encodeURIComponent(date)}&time=${hhmm(S.minutes)}&assume_storey=${S.storey}`;
    const m = ext.getMap(); if (!m) return;
    let box = viewBbox();
    if (m.getZoom() < MIN_SHADOW_ZOOM || !boxFits(box)) box = boxFits(targetBbox()) ? targetBbox() : null;
    if (!box) {
      S.shadows = null; S.shadowNote = t("shade.zoom_in");
      drawShadows(); renderTime();
      await loadSun(); renderTime();
      return;
    }
    try {
      const res = await ext.api(q(box), { signal: ctrl.signal });
      if (ctrl.signal.aborted) return;
      S.shadows = res; S.sunInfo = res.sun; S.shadowNote = t("shade.shadow_count", { n: (res.features || []).length, ms: Math.round(res.timing_ms) });
      panelApi.setProvenance(res.provenance);
    } catch (e) {
      if (e.name === "AbortError") return;
      S.shadows = null; S.shadowNote = t("shade.zoom_in");
      await loadSun();
    }
    drawShadows(); renderTime();
  }
  async function loadSun() {
    const date = S.date || presetDate("summer_solstice");
    const tg = S.analysis && S.analysis.target;
    const ll = tg ? `&lat=${tg.lat}&lon=${tg.lon}` : "";
    try { const r = await ext.api(`${API}/sun?date=${encodeURIComponent(date)}&time=${hhmm(S.minutes)}${ll}`); S.sunInfo = { azimuth: r.azimuth, elevation: r.elevation, sun_low: r.sun_low }; S.sunTimes = r.sun_times; }
    catch (e) { fail(e); }
  }
  function scheduleShadows(ms = 220) {
    clearTimeout(S.debounce);
    if (!S.showShadows) { renderTime(); return; }
    S.debounce = setTimeout(loadShadows, ms);
  }
  async function analyze() {
    if (!S.target) return;
    const dates = [...new Set([S.date, ...S.dates])].slice(0, MAX_DATES);
    busy(1);
    try {
      const res = await ext.api(`${API}/analyze`, { method: "POST", body: { target: targetBody(), dates, assume_storey: S.storey } });
      S.analysis = res; panelApi.setProvenance(res.provenance);
      drawTarget();
      const g = res.target && res.target.geometry;
      if (g) ext.fitGeoJSON({ type: "FeatureCollection", features: [{ type: "Feature", geometry: g }] }, 80);
      render();
      scheduleShadows(700);
    } catch (e) { S.analysis = null; render(); fail(e); }
    finally { busy(-1); }
  }
  async function sunhours(geojson = false) {
    if (!S.target) return null;
    busy(1);
    try {
      const res = await ext.api(`${API}/sunhours`, { method: "POST", body: { target: targetBody(), date: S.date, assume_storey: S.storey, geojson } });
      if (!geojson) { S.sunGrid = res; S.showSun = true; drawSunGrid(); render(); }
      return res;
    } catch (e) { fail(e); return null; }
    finally { busy(-1); }
  }

  /* ---------- play ---------- */
  function stopPlay() { S.playing = false; clearTimeout(S.playTimer); S.playTimer = null; renderTime(); }
  function togglePlay() {
    if (S.playing) { stopPlay(); return; }
    S.playing = true; renderTime();
    const step = async () => {
      if (!S.playing || !isOpen()) return;
      S.minutes = S.minutes + T_STEP > T_MAX ? T_MIN : S.minutes + T_STEP;
      syncSlider();
      if (S.showShadows) await loadShadows(); else { await loadSun(); renderTime(); }
      if (S.playing) S.playTimer = setTimeout(step, 450);
    };
    step();
  }
  function syncSlider() { const el = panelApi && panelApi.body.querySelector("[data-bind=time]"); if (el) el.value = String(S.minutes); renderTime(); }

  /* ---------- render ---------- */
  function targetLabel() {
    const tg = S.target; if (!tg) return "";
    const a = S.analysis && S.analysis.target;
    const base = tg.type === "park" ? t("shade.target_park", { id: tg.id }) : tg.type === "candidate" ? t("shade.target_candidate", { id: tg.id }) : t("shade.target_polygon");
    const name = a && a.label ? ` · ${ext.titleTR(a.label)}` : "";
    const area = a ? ` · ${t("shade.area", { v: fmtNum(a.area_m2, 0) })}` : "";
    return base + name + area;
  }
  function kpi(label, value) { return `<div class="ext-kpi"><b>${esc(value)}</b><span>${esc(label)}</span></div>`; }
  function render() {
    if (!panelApi) return;
    const body = panelApi.body;
    const presetBtns = PRESETS.map(([k]) => { const d = presetDate(k); return `<button type="button" class="ext-btn shade-chip" data-act="preset" data-key="${esc(k)}" aria-pressed="${S.date === d}">${esc(t(`shade.preset.${k}`))}</button>`; }).join("");
    const order = [...new Set([S.date, ...S.dates])];
    const cmp = S.dates.map((d, i) => `<span class="shade-date-chip" style="--chip:${SERIES_COLORS[Math.max(0, order.indexOf(d)) % SERIES_COLORS.length]}">${esc(dateLabel(d))}<button type="button" class="shade-x" data-act="rm-date" data-i="${i}" aria-label="${esc(t("shade.compare_remove", { d: dateLabel(d) }))}">×</button></span>`).join("");
    const a = S.analysis;
    const r0 = a && a.results && a.results[0];
    let kpis = "", notes = "";
    if (r0) {
      const b = a.buildings || {};
      kpis = kpi(t("shade.kpi.mean_share"), pct(r0.mean_shaded_share)) + kpi(t("shade.kpi.cool_mean"), pct(r0.cool_hours && r0.cool_hours.mean_shaded_share))
        + kpi(t("shade.kpi.cool_always"), pct(r0.cool_hours && r0.cool_hours.always_shaded_share)) + kpi(t("shade.kpi.open_ground"), t("shade.area", { v: fmtNum(a.open_ground_m2, 0) }))
        + kpi(t("shade.kpi.buildings"), fmtNum(b.n_buildings, 0)) + kpi(t("shade.kpi.missing"), fmtNum(b.n_missing_height, 0))
        + (b.assume_storey ? kpi(t("shade.kpi.assumed"), fmtNum(b.n_assumed_height, 0)) : "");
      if (r0.cool_hours && !r0.cool_hours.summer) notes += `<p class="ext-note">${esc(t("shade.cool_not_summer"))}</p>`;
      const st = r0.sun || {};
      notes += `<p class="ext-note">${esc(t("shade.sun_times", { rise: st.sunrise || t("ext.no_data"), noon: st.solar_noon || t("ext.no_data"), el: fmtNum(st.noon_elevation, 1), set: st.sunset || t("ext.no_data") }))} · ${esc(t("shade.timing", { ms: Math.round(a.timing_ms) }))}</p>`;
    }
    const g = S.sunGrid;
    const sunBlock = g ? `<div class="ext-kpis">${kpi(t("shade.kpi.sun_mean"), hrs(g.mean))}${kpi(t("shade.kpi.sun_range"), `${hrs(g.min)} – ${hrs(g.max)}`)}${kpi(t("shade.kpi.possible"), hrs(g.possible_hours))}${kpi(t("shade.kpi.ge2"), pct(g.share_ge_2h))}</div>
      <div class="shade-legend" role="img" aria-label="${esc(t("shade.legend", { d: dateLabel(g.date) }))}">
        <div class="shade-legend-title">${esc(t("shade.legend", { d: dateLabel(g.date) }))}</div>
        <div class="shade-legend-bar" style="background:linear-gradient(90deg,${SUN_RAMP.join(",")})"></div>
        <div class="shade-legend-ticks"><span>0</span><span>${esc(hrs(g.possible_hours / 2))}</span><span>${esc(hrs(g.possible_hours))}</span></div>
        <p class="ext-note">${esc(t("shade.legend_cell", { c: fmtNum(g.cell_m, 1), s: g.step_min }))}</p>
      </div>
      <label class="shade-check"><input type="checkbox" data-bind="showSun" ${S.showSun ? "checked" : ""}> ${esc(t("shade.sun_overlay"))}</label>` : "";
    const has3d = !!buildingLayerId();
    body.innerHTML = `
      <section class="shade-sec" aria-label="${esc(t("shade.target"))}">
        <h4 class="shade-h">${esc(t("shade.target"))}</h4>
        <div class="ext-row">
          <button type="button" class="ext-btn" data-act="pick" aria-pressed="${S.picking}">${esc(t("shade.pick"))}</button>
          <button type="button" class="ext-btn" data-act="draw">${esc(t("shade.draw"))}</button>
        </div>
        <form class="shade-idform" data-act="idform">
          <label class="ext-field shade-grow">${esc(t("shade.id_label"))}<input type="text" data-bind="id" placeholder="${esc(t("shade.id_ph"))}" autocomplete="off" spellcheck="false"></label>
          <button type="submit" class="ext-btn">${esc(t("shade.load"))}</button>
        </form>
        <p class="ext-note shade-target-label">${esc(S.target ? targetLabel() : t("shade.no_target"))}</p>
      </section>
      <section class="shade-sec" aria-label="${esc(t("shade.date"))}">
        <h4 class="shade-h">${esc(t("shade.date"))}</h4>
        <div class="shade-chips">${presetBtns}</div>
        <div class="ext-row">
          <input type="date" class="shade-date" data-bind="date" value="${esc(S.date)}" aria-label="${esc(t("shade.date"))}">
          <button type="button" class="ext-btn" data-act="add-date">${esc(t("shade.compare_add"))}</button>
        </div>
        ${S.dates.length ? `<div class="shade-chips" aria-label="${esc(t("shade.compare_label"))}">${cmp}</div>` : ""}
      </section>
      <section class="shade-sec" aria-label="${esc(t("shade.time"))}">
        <div class="shade-time-row">
          <button type="button" class="ext-btn shade-play" data-act="play"></button>
          <input type="range" class="shade-slider" data-bind="time" min="${T_MIN}" max="${T_MAX}" step="${T_STEP}" value="${S.minutes}" aria-label="${esc(t("shade.time"))}">
          <output class="shade-clock"></output>
        </div>
        <p class="ext-note shade-sunline" aria-live="polite"></p>
        <label class="shade-check"><input type="checkbox" data-bind="showShadows" ${S.showShadows ? "checked" : ""}> ${esc(t("shade.show_shadows"))}</label>
        <label class="shade-check" title="${esc(t("shade.storey_hint"))}"><input type="checkbox" data-bind="storey" ${S.storey ? "checked" : ""}> ${esc(t("shade.storey"))}</label>
        <div class="ext-row"><button type="button" class="ext-btn" data-act="view3d">${esc(t("shade.view3d"))}</button></div>
        ${has3d ? "" : `<p class="ext-note">${esc(t("shade.no_buildings_layer"))}</p>`}
      </section>
      <div class="ext-row shade-actions">
        <button type="button" class="ext-btn primary" data-act="analyze" ${S.target ? "" : "disabled"}>${esc(t("shade.analyze"))}</button>
        <button type="button" class="ext-btn" data-act="sunhours" ${S.target ? "" : "disabled"}>${esc(t("shade.sunhours"))}</button>
      </div>
      ${r0 ? `<h4 class="shade-h">${esc(t("shade.chart_title"))}</h4><div class="ext-chart shade-chart" role="img" aria-label="${esc(t("shade.chart_aria"))}"></div><div class="ext-kpis">${kpis}</div>${notes}` : ""}
      ${sunBlock}
      <div class="ext-row shade-dl">
        <button type="button" class="ext-btn" data-act="dl-csv" ${r0 ? "" : "disabled"}>${esc(t("shade.dl_csv"))}</button>
        <button type="button" class="ext-btn" data-act="dl-shadows" ${S.shadows && S.shadows.features && S.shadows.features.length ? "" : "disabled"}>${esc(t("shade.dl_shadows"))}</button>
        <button type="button" class="ext-btn" data-act="dl-grid" ${S.target ? "" : "disabled"}>${esc(t("shade.dl_grid"))}</button>
      </div>
      <p class="ext-note">${esc(t("shade.method"))}</p>`;
    renderTime();
    if (r0) renderChart();
  }
  function renderTime() {
    if (!panelApi) return;
    const body = panelApi.body;
    const clock = body.querySelector(".shade-clock"); if (clock) clock.textContent = hhmm(S.minutes);
    const play = body.querySelector(".shade-play"); if (play) { play.textContent = S.playing ? "❚❚" : "▶"; play.setAttribute("aria-label", t(S.playing ? "shade.pause" : "shade.play")); play.setAttribute("aria-pressed", String(S.playing)); }
    const line = body.querySelector(".shade-sunline");
    if (line) {
      const s = S.sunInfo;
      let txt = s ? (s.sun_low ? t("shade.sun_low", { min: 3 }) : t("shade.sun_pos", { az: fmtNum(s.azimuth, 1), el: fmtNum(s.elevation, 1) })) : "";
      if (S.shadowNote && S.showShadows) txt += (txt ? " · " : "") + S.shadowNote;
      line.textContent = txt;
    }
    const dl = body.querySelector("[data-act=dl-shadows]"); if (dl) dl.disabled = !(S.shadows && S.shadows.features && S.shadows.features.length);
    updateChartMarker();
  }
  let chartInst = null;
  function renderChart() {
    const el = panelApi.body.querySelector(".shade-chart"); if (!el || !S.analysis) return;
    const res = S.analysis.results || [];
    const cats = (res[0] ? res[0].hourly : []).map(h => h.time);
    chartInst = ext.chart(el, th => ({
      grid: { left: 44, right: 12, top: 34, bottom: 28 },
      legend: { top: 0, type: "scroll", textStyle: { color: th.text, fontSize: 11 } },
      tooltip: { trigger: "axis", valueFormatter: v => (v === null || v === undefined) ? t("ext.no_data") : `${v.toLocaleString(P.locale(), { maximumFractionDigits: 1 })} %` },
      xAxis: { type: "category", data: cats, axisLabel: { color: th.muted, fontSize: 10 }, axisLine: { lineStyle: { color: th.grid } } },
      yAxis: { type: "value", min: 0, max: 100, name: t("shade.axis_share"), nameTextStyle: { color: th.muted, fontSize: 10 }, axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { lineStyle: { color: th.grid } } },
      series: res.map((r, i) => ({
        name: dateLabel(r.date), type: "line", smooth: false, connectNulls: false, symbolSize: 5,
        lineStyle: { width: 2, color: SERIES_COLORS[i % SERIES_COLORS.length] }, itemStyle: { color: SERIES_COLORS[i % SERIES_COLORS.length] },
        data: r.hourly.map(h => h.shaded_share === null ? null : Math.round(h.shaded_share * 1000) / 10),
        markLine: i === 0 ? markLine(th) : undefined
      }))
    }));
  }
  function markLine(th) {
    const x = hhmm(Math.round(S.minutes / 60) * 60);
    return { silent: true, symbol: "none", label: { show: false }, lineStyle: { color: th.muted, type: "dashed" }, data: [{ xAxis: x }] };
  }
  function updateChartMarker() {
    if (!chartInst || chartInst.isDisposed() || !S.analysis) return;
    chartInst.setOption({ series: [{ markLine: markLine(ext.chartTheme()) }] });
  }

  /* ---------- downloads ---------- */
  function downloadCSV() {
    const a = S.analysis; if (!a) return;
    const rows = [];
    a.results.forEach(r => r.hourly.forEach(h => rows.push({
      target_type: a.target.type, target_id: a.target.id || "", date: r.date, time: h.time, azimuth_deg: h.azimuth, elevation_deg: h.elevation,
      shaded_share: h.shaded_share, shaded_m2: h.shaded_m2, sun_below_threshold: h.sun_low, provenance_status: a.provenance.status
    })));
    ext.download(`paretiz_shade_${a.target.id || "polygon"}.csv`, ext.toCSV(rows), "text/csv;charset=utf-8");
  }
  function downloadShadows() {
    if (!S.shadows) return;
    const fc = { type: "FeatureCollection", features: S.shadows.features, properties: { date: S.shadows.date, time: S.shadows.time, sun: S.shadows.sun, provenance: S.shadows.provenance } };
    ext.download(`paretiz_shadows_${S.shadows.date}_${S.shadows.time.replace(":", "")}.geojson`, JSON.stringify(fc), "application/geo+json");
  }
  async function downloadGrid() {
    const res = await sunhours(true); if (!res || !res.cells) return;
    const fc = { ...res.cells, properties: { date: res.date, cell_m: res.cell_m, step_min: res.step_min, possible_hours: res.possible_hours, provenance: res.provenance } };
    ext.download(`paretiz_sunhours_${res.date}.geojson`, JSON.stringify(fc), "application/geo+json");
  }

  /* ---------- events ---------- */
  function setDate(d) {
    if (!d) return;
    S.date = d;
    render(); scheduleShadows();
    if (S.target) analyze();
    if (S.sunGrid) sunhours();
  }
  function bind() {
    const root = panelApi.body;
    if (root.dataset.bound) return; root.dataset.bound = "1";
    root.addEventListener("click", ev => {
      const btn = ev.target.closest("[data-act]"); if (!btn || btn.tagName === "FORM") return;
      const act = btn.dataset.act;
      if (act === "pick") startPick();
      else if (act === "draw") startDraw();
      else if (act === "preset") setDate(presetDate(btn.dataset.key));
      else if (act === "add-date") {
        if (!S.date) return;
        if (S.dates.includes(S.date)) return;
        if (S.dates.length >= MAX_DATES) { ext.toast(t("shade.compare_full", { n: MAX_DATES })); return; }
        S.dates.push(S.date);
        render(); if (S.target) analyze();
      } else if (act === "rm-date") {
        S.dates.splice(Number(btn.dataset.i), 1);
        render(); if (S.target) analyze();
      } else if (act === "play") togglePlay();
      else if (act === "view3d") ext.whenMap(m => m.easeTo({ pitch: m.getPitch() > 20 ? 0 : 55, duration: 700 }));
      else if (act === "analyze") analyze();
      else if (act === "sunhours") sunhours();
      else if (act === "dl-csv") downloadCSV();
      else if (act === "dl-shadows") downloadShadows();
      else if (act === "dl-grid") downloadGrid();
    });
    root.addEventListener("submit", ev => {
      ev.preventDefault();
      const input = root.querySelector("[data-bind=id]");
      const tg = idTarget(input && input.value);
      if (!tg) { ext.toast(t("shade.not_polygon")); return; }
      S.picking = false; setTarget(tg);
    });
    root.addEventListener("input", ev => {
      const el = ev.target; const b = el.dataset && el.dataset.bind;
      if (b === "time") { S.minutes = Number(el.value); if (S.playing) stopPlay(); renderTime(); if (S.showShadows) scheduleShadows(); else loadSun().then(renderTime); }
    });
    root.addEventListener("change", ev => {
      const el = ev.target; const b = el.dataset && el.dataset.bind;
      if (b === "date" && el.value) setDate(el.value);
      else if (b === "showShadows") { S.showShadows = el.checked; if (S.showShadows) scheduleShadows(0); else { S.shadows = null; drawShadows(); loadSun().then(renderTime); } }
      else if (b === "showSun") { S.showSun = el.checked; drawSunGrid(); }
      else if (b === "storey") { S.storey = el.checked; if (S.target) analyze(); scheduleShadows(); if (S.sunGrid) sunhours(); }
    });
  }
  function attachMap() {
    ext.whenMap(m => {
      if (S.moveHandler) return;
      S.moveHandler = () => { if (isOpen() && S.showShadows) scheduleShadows(350); };
      m.on("moveend", S.moveHandler);
    });
  }
  function cleanup() {
    stopPlay();
    clearTimeout(S.debounce);
    if (S.abortShadow) S.abortShadow.abort();
    S.picking = false;
    if (S.drawing) ext.clearDraw(); // never cancel a draw another tool started
    const m = ext.getMap();
    if (m && S.moveHandler) m.off("moveend", S.moveHandler);
    S.moveHandler = null;
    ext.removeByPrefix(PREFIX);
    if (chartInst && !chartInst.isDisposed()) chartInst.dispose();
    chartInst = null;
  }

  ext.on("lang", () => { if (panelApi) render(); });
  ext.on("theme", () => { if (isOpen()) drawShadows(); });
  ext.on("panel-close", id => { if (id === "shade") cleanup(); });

  function open() {
    panelApi = ext.panel("shade", { titleKey: "shade.title", icon: "◐" });
    panelApi.el.classList.add("shade-panel");
    if (!S.date) S.date = presetDate("summer_solstice");
    bind();
    panelApi.show();
    render();
    attachMap();
    drawTarget();
    if (S.sunGrid) drawSunGrid();
    if (S.showShadows) scheduleShadows(0); else loadSun().then(renderTime);
  }

  ext.register({
    id: "shade", icon: "◐", titleKey: "shade.title", subtitleKey: "shade.subtitle",
    keywords: ["gölge", "güneş", "shade", "shadow", "sun", "serin", "cool", "bina", "building", "park"],
    open
  });
})();
