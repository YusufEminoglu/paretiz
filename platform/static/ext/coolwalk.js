/* PARETİZ ext module: coolwalk — Serin Yürüyüş (Cool Walk).
 *
 * Origin click → destination park (nearest by network, or picked) → shortest
 * route and a shade-seeking route (time × (1 + λ·sunlit)) for one instant;
 * both drawn segment by segment as shaded / sunlit. A park-level summary shows
 * how shaded the shortest access routes are. Building shade only; exploratory.
 * Data: /api/v1/ext/coolwalk/*.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/coolwalk";
  const PREFIX = "ext-coolwalk";
  const PRESETS = [["hot_day", 7, 25], ["summer_solstice", 6, 21], ["spring_equinox", 3, 21], ["winter_solstice", 12, 21]];
  const LAMBDAS = [0.5, 1, 2];
  const T_MIN = 6 * 60, T_MAX = 20 * 60, T_STEP = 15;
  const COL = { shade: "#2f4a8a", sun: "#f0a030", none: "#8c8c8c", short: "#5d5750", cool: "#1f9b8e" };

  ext.strings({
    tr: {
      "coolwalk.title": "Serin Yürüyüş",
      "coolwalk.subtitle": "Gölgeli rota ve park erişim serinliği",
      "coolwalk.origin": "Başlangıç",
      "coolwalk.pick_origin": "Haritada başlangıç seç",
      "coolwalk.origin_set": "Başlangıç: {lat}, {lon}",
      "coolwalk.no_origin": "Haritada evin ya da yürüyüşün başladığı noktayı seçin.",
      "coolwalk.dest": "Hedef park",
      "coolwalk.dest_nearest": "En yakın park (ağ üzerinden)",
      "coolwalk.dest_pick": "Haritadan park ya da aday seç",
      "coolwalk.dest_pick_hint": "Haritada bir parka ya da aday alana tıklayın.",
      "coolwalk.dest_id": "Park veya aday kimliği",
      "coolwalk.dest_id_ph": "ör. OS02083",
      "coolwalk.load": "Getir",
      "coolwalk.dest_label_park": "Park {id}",
      "coolwalk.dest_label_candidate": "Aday {id}",
      "coolwalk.dest_bad": "Bu nesne park ya da aday değil.",
      "coolwalk.date": "Tarih",
      "coolwalk.preset.hot_day": "Sıcak gün (25 Temmuz)",
      "coolwalk.preset.summer_solstice": "21 Haziran",
      "coolwalk.preset.spring_equinox": "21 Mart",
      "coolwalk.preset.winter_solstice": "21 Aralık",
      "coolwalk.time": "Saat",
      "coolwalk.lambda": "Gölge ağırlığı λ",
      "coolwalk.lambda_hint": "Serin rota süre × (1 + λ · güneşte kalan pay) toplamını en aza indirir; λ büyüdükçe gölge daha çok tercih edilir.",
      "coolwalk.run": "Rotaları hesapla",
      "coolwalk.short": "En kısa rota",
      "coolwalk.cool": "Serin rota",
      "coolwalk.length": "Uzunluk",
      "coolwalk.minutes": "Süre",
      "coolwalk.shaded": "Gölgede",
      "coolwalk.extra": "Serin rota {v} dk daha uzun sürüyor.",
      "coolwalk.same": "Bu saatte iki rota aynı; daha gölgeli bir seçenek bulunmadı.",
      "coolwalk.sun": "Güneş: azimut {az}°, yükseklik {el}°",
      "coolwalk.sun_low": "Güneş 3° altında; doğrudan güneş yok, gölge payı hesaplanmaz.",
      "coolwalk.m": "{v} m",
      "coolwalk.min": "{v} dk",
      "coolwalk.pct": "%{v}",
      "coolwalk.legend_shade": "Gölgede",
      "coolwalk.legend_sun": "Güneşte",
      "coolwalk.legend_short": "En kısa (ince, sol)",
      "coolwalk.legend_cool": "Serin (kalın, sağ)",
      "coolwalk.timing": "{ms} ms · koridor {b} m",
      "coolwalk.access": "Park erişim serinliği",
      "coolwalk.access_run": "Bu park için hesapla (25 Temmuz 15:00)",
      "coolwalk.access_note": "10 dakikalık yürüme mesafesindeki talep düğümlerinden en çok 200'ünden parka giden en kısa rotaların bina gölgesindeki payı. Yalnız güneş ve bina gölgesi; ağaçlar modellenmez. Keşifseldir.",
      "coolwalk.access_mean": "Ortalama gölge payı",
      "coolwalk.access_median": "Ortanca",
      "coolwalk.access_low": "%20'den az gölgeli rota",
      "coolwalk.access_n": "Örneklenen düğüm",
      "coolwalk.access_chart": "Rotaların gölge payı dağılımı",
      "coolwalk.routes_n": "{v} rota",
      "coolwalk.need_dest": "Önce bir park ya da aday hedef seçin veya rotaları hesaplayın.",
      "coolwalk.dl_geojson": "Rotalar GeoJSON",
      "coolwalk.dl_csv": "Özet CSV",
      "coolwalk.method": "Yaya ağı ve erişim kuralı Hızlı Etki aracıyla, bina gölgesi Gölge ve Güneş aracıyla aynıdır. Kenarlar yaklaşık 10 m aralıkla örneklenir. Ağaç, saçak ve tente modellenmez; sonuçlar keşifseldir ve rota önermez."
    },
    en: {
      "coolwalk.title": "Cool Walk",
      "coolwalk.subtitle": "Shaded route and park access coolness",
      "coolwalk.origin": "Origin",
      "coolwalk.pick_origin": "Pick origin on map",
      "coolwalk.origin_set": "Origin: {lat}, {lon}",
      "coolwalk.no_origin": "Pick the home or starting point of the walk on the map.",
      "coolwalk.dest": "Destination park",
      "coolwalk.dest_nearest": "Nearest park (by network)",
      "coolwalk.dest_pick": "Pick a park or candidate on map",
      "coolwalk.dest_pick_hint": "Click a park or a candidate site on the map.",
      "coolwalk.dest_id": "Park or candidate id",
      "coolwalk.dest_id_ph": "e.g. OS02083",
      "coolwalk.load": "Load",
      "coolwalk.dest_label_park": "Park {id}",
      "coolwalk.dest_label_candidate": "Candidate {id}",
      "coolwalk.dest_bad": "This feature is not a park or a candidate.",
      "coolwalk.date": "Date",
      "coolwalk.preset.hot_day": "Hot day (25 July)",
      "coolwalk.preset.summer_solstice": "21 June",
      "coolwalk.preset.spring_equinox": "21 March",
      "coolwalk.preset.winter_solstice": "21 December",
      "coolwalk.time": "Time",
      "coolwalk.lambda": "Shade weight λ",
      "coolwalk.lambda_hint": "The cool route minimises time × (1 + λ · sunlit share); a larger λ favours shade more.",
      "coolwalk.run": "Compute routes",
      "coolwalk.short": "Shortest route",
      "coolwalk.cool": "Cool route",
      "coolwalk.length": "Length",
      "coolwalk.minutes": "Time",
      "coolwalk.shaded": "In shade",
      "coolwalk.extra": "The cool route takes {v} min longer.",
      "coolwalk.same": "At this time both routes are the same; no shadier option was found.",
      "coolwalk.sun": "Sun: azimuth {az}°, elevation {el}°",
      "coolwalk.sun_low": "Sun below 3°; no direct sun, no shaded share is computed.",
      "coolwalk.m": "{v} m",
      "coolwalk.min": "{v} min",
      "coolwalk.pct": "{v}%",
      "coolwalk.legend_shade": "In shade",
      "coolwalk.legend_sun": "In sun",
      "coolwalk.legend_short": "Shortest (thin, left)",
      "coolwalk.legend_cool": "Cool (thick, right)",
      "coolwalk.timing": "{ms} ms · corridor {b} m",
      "coolwalk.access": "Park access coolness",
      "coolwalk.access_run": "Compute for this park (25 July 15:00)",
      "coolwalk.access_note": "Share in building shade of the shortest routes to the park from up to 200 demand nodes within a 10-minute walk. Sun and building shade only; trees are not modelled. Exploratory.",
      "coolwalk.access_mean": "Mean shaded share",
      "coolwalk.access_median": "Median",
      "coolwalk.access_low": "Routes under 20% shade",
      "coolwalk.access_n": "Sampled nodes",
      "coolwalk.access_chart": "Distribution of route shaded shares",
      "coolwalk.routes_n": "{v} routes",
      "coolwalk.need_dest": "First pick a park or candidate destination, or compute the routes.",
      "coolwalk.dl_geojson": "Routes GeoJSON",
      "coolwalk.dl_csv": "Summary CSV",
      "coolwalk.method": "The walking network and access rule are those of the Rapid Impact tool; building shade is that of the Shade and Sun tool. Edges are sampled about every 10 m. Trees, eaves and awnings are not modelled; results are exploratory and do not recommend a route."
    }
  });

  const S = { origin: null, dest: null, picking: false, date: "", minutes: 15 * 60, lam: 1, res: null, access: null, abort: null, timer: null, busyN: 0, drawing: false };
  let panelApi = null, accessChart = null;
  const pad2 = n => String(n).padStart(2, "0");
  const hhmm = m => `${pad2(Math.floor(m / 60))}:${pad2(m % 60)}`;
  const presetDate = key => { const p = PRESETS.find(x => x[0] === key); return p ? `${new Date().getFullYear()}-${pad2(p[1])}-${pad2(p[2])}` : ""; };
  const num = (v, d = 0) => ext.fmt(v, d);
  const pct = v => (v === null || v === undefined) ? t("ext.no_data") : t("coolwalk.pct", { v: (100 * v).toLocaleString(P.locale(), { maximumFractionDigits: 0 }) });
  const isOpen = () => panelApi && !panelApi.el.hidden;
  function busy(d) { S.busyN = Math.max(0, S.busyN + d); panelApi && panelApi.busy(S.busyN > 0); }
  function fail(e) { if (e && e.name === "AbortError") return; ext.toast(t("ext.error", { msg: e && e.message ? e.message : String(e) })); }

  function idDest(raw) {
    const id = String(raw || "").trim().toUpperCase();
    if (/^OS\d+$/.test(id)) return { type: "park", id };
    if (/^(CRE|CRN|UPG|PRO)\d+$/.test(id)) return { type: "candidate", id };
    return null;
  }
  ext.on("select", detail => {
    if (!isOpen() || !S.picking || ext.isDrawing()) return;
    const p = (detail && detail.properties) || {};
    const d = p.os_id ? { type: "park", id: String(p.os_id) } : idDest(p.candidate_id || p.id);
    if (!d) { ext.toast(t("coolwalk.dest_bad")); return; }
    S.picking = false; S.dest = d; render(); run();
  });

  /* ---------- map ---------- */
  function routeFC() {
    const feats = [];
    if (S.res) for (const key of ["shortest", "cool"]) (S.res.routes[key].features || []).forEach(f => feats.push({ ...f, properties: { ...f.properties, route: key, s: f.properties.shaded === null ? "none" : f.properties.shaded ? "shade" : "sun" } }));
    return { type: "FeatureCollection", features: feats };
  }
  function draw() {
    ext.whenMap(m => {
      const tg = S.res && S.res.target && S.res.target.geometry;
      ext.setGeoJSON(`${PREFIX}-target`, { type: "FeatureCollection", features: tg ? [{ type: "Feature", properties: {}, geometry: tg }] : [] });
      ext.addLayerOnce({ id: `${PREFIX}-target-line`, type: "line", source: `${PREFIX}-target`, paint: { "line-color": COL.cool, "line-width": 2.2, "line-dasharray": [3, 1.5] } });
      ext.setGeoJSON(`${PREFIX}-route`, routeFC());
      const color = ["match", ["get", "s"], "shade", COL.shade, "sun", COL.sun, COL.none];
      ext.addLayerOnce({ id: `${PREFIX}-route-short-case`, type: "line", source: `${PREFIX}-route`, filter: ["==", ["get", "route"], "shortest"],
        layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": COL.short, "line-width": 6, "line-offset": -4, "line-opacity": 0.85 } });
      ext.addLayerOnce({ id: `${PREFIX}-route-short`, type: "line", source: `${PREFIX}-route`, filter: ["==", ["get", "route"], "shortest"],
        layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": color, "line-width": 3.5, "line-offset": -4 } });
      ext.addLayerOnce({ id: `${PREFIX}-route-cool-case`, type: "line", source: `${PREFIX}-route`, filter: ["==", ["get", "route"], "cool"],
        layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": COL.cool, "line-width": 9, "line-offset": 4, "line-opacity": 0.9 } });
      ext.addLayerOnce({ id: `${PREFIX}-route-cool`, type: "line", source: `${PREFIX}-route`, filter: ["==", ["get", "route"], "cool"],
        layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": color, "line-width": 5.5, "line-offset": 4 } });
      const o = S.origin ? [{ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: S.origin } }] : [];
      ext.setGeoJSON(`${PREFIX}-origin`, { type: "FeatureCollection", features: o });
      ext.addLayerOnce({ id: `${PREFIX}-origin-pt`, type: "circle", source: `${PREFIX}-origin`, paint: { "circle-radius": 7, "circle-color": "#ffffff", "circle-stroke-color": COL.cool, "circle-stroke-width": 3 } });
      [`${PREFIX}-target-line`, `${PREFIX}-origin-pt`].forEach(id => m.getLayer(id) && m.moveLayer(id));
    });
  }

  /* ---------- data ---------- */
  function schedule(ms = 300) { clearTimeout(S.timer); S.timer = setTimeout(run, ms); }
  async function run(fit = false) {
    if (!S.origin) return;
    if (S.abort) S.abort.abort();
    const ctrl = new AbortController(); S.abort = ctrl;
    busy(1);
    try {
      const body = { origin: S.origin, destination: S.dest || { type: "nearest" }, date: S.date, time: hhmm(S.minutes), lambda: S.lam };
      const res = await ext.api(`${API}/route`, { method: "POST", body, signal: ctrl.signal });
      if (ctrl.signal.aborted) return;
      const first = !S.res;
      S.res = res; panelApi.setProvenance(res.provenance);
      if (!S.dest) S.destAuto = { type: res.target.type, id: res.target.id };
      draw(); render();
      if (fit || first) { const f = routeFC(); if (f.features.length) ext.fitGeoJSON(f, 90); }
    } catch (e) { fail(e); }
    finally { busy(-1); }
  }
  async function runAccess() {
    const d = S.dest || S.destAuto;
    if (!d) { ext.toast(t("coolwalk.need_dest")); return; }
    busy(1);
    try {
      const res = await ext.api(`${API}/park_access`, { method: "POST", body: { target: d } });
      S.access = res; panelApi.setProvenance(res.provenance); render();
    } catch (e) { fail(e); }
    finally { busy(-1); }
  }
  async function pickOrigin() {
    S.picking = false;
    S.drawing = true;
    try {
      const f = await ext.draw("point");
      ext.removeByPrefix("ext-draw");
      S.origin = f.geometry.coordinates.map(v => Math.round(v * 1e6) / 1e6);
      draw(); render(); run(true);
    } catch (e) { if (e && e.message !== "cancelled") fail(e); }
    finally { S.drawing = false; }
  }

  /* ---------- render ---------- */
  function routeCard(key) {
    const r = S.res.routes[key];
    return `<div class="coolwalk-card coolwalk-card-${key}">
      <div class="coolwalk-card-h">${esc(t(`coolwalk.${key === "shortest" ? "short" : "cool"}`))}</div>
      <dl><div><dt>${esc(t("coolwalk.length"))}</dt><dd>${esc(t("coolwalk.m", { v: num(r.length_m, 0) }))}</dd></div>
      <div><dt>${esc(t("coolwalk.minutes"))}</dt><dd>${esc(t("coolwalk.min", { v: num(r.time_min, 1) }))}</dd></div>
      <div><dt>${esc(t("coolwalk.shaded"))}</dt><dd>${esc(pct(r.shaded_share))}</dd></div></dl></div>`;
  }
  function render() {
    if (!panelApi) return;
    const b = panelApi.body;
    const d = S.dest || S.destAuto;
    const destLabel = d ? t(`coolwalk.dest_label_${d.type}`, { id: d.id }) + (S.res && S.res.target && S.res.target.label ? ` · ${ext.titleTR(S.res.target.label)}` : "") : "";
    const presets = PRESETS.map(([k]) => `<button type="button" class="ext-btn coolwalk-chip" data-act="preset" data-key="${esc(k)}" aria-pressed="${S.date === presetDate(k)}">${esc(t(`coolwalk.preset.${k}`))}</button>`).join("");
    const lams = LAMBDAS.map(l => `<button type="button" class="ext-btn coolwalk-chip" data-act="lam" data-v="${l}" aria-pressed="${S.lam === l}">${esc(l.toLocaleString(P.locale()))}</button>`).join("");
    let result = "";
    if (S.res) {
      const r = S.res, sun = r.sun;
      const sunTxt = sun.sun_low ? t("coolwalk.sun_low") : t("coolwalk.sun", { az: num(sun.azimuth, 0), el: num(sun.elevation, 0) });
      const diff = r.same_route ? t("coolwalk.same") : t("coolwalk.extra", { v: num(r.extra_min, 1) });
      result = `<div class="coolwalk-cards">${routeCard("shortest")}${routeCard("cool")}</div>
        <p class="ext-note">${esc(diff)}</p>
        <p class="ext-note">${esc(sunTxt)} · ${esc(t("coolwalk.timing", { ms: Math.round(r.timing_ms), b: num(r.corridor.buffer_m, 0) }))}</p>
        <div class="coolwalk-legend">
          <span><i style="background:${COL.shade}"></i>${esc(t("coolwalk.legend_shade"))}</span>
          <span><i style="background:${COL.sun}"></i>${esc(t("coolwalk.legend_sun"))}</span>
          <span><i class="ring" style="border-color:${COL.short}"></i>${esc(t("coolwalk.legend_short"))}</span>
          <span><i class="ring thick" style="border-color:${COL.cool}"></i>${esc(t("coolwalk.legend_cool"))}</span>
        </div>`;
    }
    let access = "";
    if (S.access) {
      const a = S.access;
      access = `<div class="ext-kpis">
        <div class="ext-kpi"><b>${esc(pct(a.mean_shaded_share))}</b><span>${esc(t("coolwalk.access_mean"))}</span></div>
        <div class="ext-kpi"><b>${esc(pct(a.median_shaded_share))}</b><span>${esc(t("coolwalk.access_median"))}</span></div>
        <div class="ext-kpi"><b>${esc(pct(a.share_routes_lt_20pct))}</b><span>${esc(t("coolwalk.access_low"))}</span></div>
        <div class="ext-kpi"><b>${esc(num(a.sampled, 0))}</b><span>${esc(t("coolwalk.access_n"))}</span></div></div>
        ${a.histogram ? `<div class="ext-chart coolwalk-chart" role="img" aria-label="${esc(t("coolwalk.access_chart"))}"></div>` : ""}`;
    }
    b.innerHTML = `
      <section class="coolwalk-sec"><h4 class="coolwalk-h">${esc(t("coolwalk.origin"))}</h4>
        <div class="ext-row"><button type="button" class="ext-btn" data-act="origin">${esc(t("coolwalk.pick_origin"))}</button></div>
        <p class="ext-note">${esc(S.origin ? t("coolwalk.origin_set", { lat: S.origin[1].toFixed(5), lon: S.origin[0].toFixed(5) }) : t("coolwalk.no_origin"))}</p></section>
      <section class="coolwalk-sec"><h4 class="coolwalk-h">${esc(t("coolwalk.dest"))}</h4>
        <div class="ext-row">
          <button type="button" class="ext-btn coolwalk-chip" data-act="nearest" aria-pressed="${!S.dest}">${esc(t("coolwalk.dest_nearest"))}</button>
          <button type="button" class="ext-btn coolwalk-chip" data-act="pick" aria-pressed="${S.picking}">${esc(t("coolwalk.dest_pick"))}</button>
        </div>
        <form class="coolwalk-idform"><label class="ext-field coolwalk-grow">${esc(t("coolwalk.dest_id"))}<input type="text" data-bind="id" placeholder="${esc(t("coolwalk.dest_id_ph"))}" autocomplete="off" spellcheck="false"></label>
          <button type="submit" class="ext-btn">${esc(t("coolwalk.load"))}</button></form>
        ${destLabel ? `<p class="ext-note coolwalk-wrap">${esc(destLabel)}</p>` : ""}</section>
      <section class="coolwalk-sec"><h4 class="coolwalk-h">${esc(t("coolwalk.date"))}</h4>
        <div class="coolwalk-chips">${presets}</div>
        <input type="date" class="coolwalk-date" data-bind="date" value="${esc(S.date)}" aria-label="${esc(t("coolwalk.date"))}">
        <div class="coolwalk-time-row"><input type="range" class="coolwalk-slider" data-bind="time" min="${T_MIN}" max="${T_MAX}" step="${T_STEP}" value="${S.minutes}" aria-label="${esc(t("coolwalk.time"))}"><output class="coolwalk-clock">${hhmm(S.minutes)}</output></div>
        <div class="coolwalk-lam" role="group" aria-label="${esc(t("coolwalk.lambda"))}"><span>${esc(t("coolwalk.lambda"))}</span>${lams}</div>
        <p class="ext-note">${esc(t("coolwalk.lambda_hint"))}</p></section>
      <div class="ext-row"><button type="button" class="ext-btn primary" data-act="run" ${S.origin ? "" : "disabled"}>${esc(t("coolwalk.run"))}</button></div>
      ${result}
      <section class="coolwalk-sec"><h4 class="coolwalk-h">${esc(t("coolwalk.access"))}</h4>
        <p class="ext-note">${esc(t("coolwalk.access_note"))}</p>
        <div class="ext-row"><button type="button" class="ext-btn" data-act="access" ${(S.dest || S.destAuto) ? "" : "disabled"}>${esc(t("coolwalk.access_run"))}</button></div>
        ${access}</section>
      <div class="ext-row"><button type="button" class="ext-btn" data-act="dl-geojson" ${S.res ? "" : "disabled"}>${esc(t("coolwalk.dl_geojson"))}</button>
        <button type="button" class="ext-btn" data-act="dl-csv" ${S.res ? "" : "disabled"}>${esc(t("coolwalk.dl_csv"))}</button></div>
      <p class="ext-note">${esc(t("coolwalk.method"))}</p>`;
    if (S.access && S.access.histogram) renderAccessChart();
  }
  function renderAccessChart() {
    const el = panelApi.body.querySelector(".coolwalk-chart"); if (!el) return;
    const h = S.access.histogram;
    accessChart = ext.chart(el, th => ({
      grid: { left: 36, right: 10, top: 16, bottom: 30 },
      tooltip: { trigger: "axis", valueFormatter: v => t("coolwalk.routes_n", { v }) },
      xAxis: { type: "category", data: h.map(b => `${Math.round(b.from * 100)}–${Math.round(b.to * 100)}`), axisLabel: { color: th.muted, fontSize: 9 }, name: "%", nameTextStyle: { color: th.muted } },
      yAxis: { type: "value", minInterval: 1, axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { lineStyle: { color: th.grid } } },
      series: [{ type: "bar", data: h.map(b => ({ value: b.n, itemStyle: { color: b.to <= 0.2 ? COL.sun : COL.shade } })), barCategoryGap: "15%" }]
    }));
  }
  function updateClock() { const c = panelApi && panelApi.body.querySelector(".coolwalk-clock"); if (c) c.textContent = hhmm(S.minutes); }

  /* ---------- downloads ---------- */
  function dlGeoJSON() {
    if (!S.res) return;
    const fc = { ...routeFC(), properties: { date: S.res.date, time: S.res.time, lambda: S.res.lambda, target: S.res.target.id, provenance: S.res.provenance } };
    ext.download(`paretiz_coolwalk_${S.res.date}_${S.res.time.replace(":", "")}.geojson`, JSON.stringify(fc), "application/geo+json");
  }
  function dlCSV() {
    if (!S.res) return;
    const r = S.res;
    const rows = ["shortest", "cool"].map(k => ({ route: k, date: r.date, time: r.time, lambda: r.lambda, origin_lon: r.origin.lon, origin_lat: r.origin.lat,
      target_type: r.target.type, target_id: r.target.id, length_m: r.routes[k].length_m, time_min: r.routes[k].time_min,
      shaded_share: r.routes[k].shaded_share, sun_elevation: r.sun.elevation, provenance_status: r.provenance.status }));
    ext.download(`paretiz_coolwalk_${r.date}.csv`, ext.toCSV(rows), "text/csv;charset=utf-8");
  }

  /* ---------- events ---------- */
  function bind() {
    const root = panelApi.body;
    if (root.dataset.bound) return; root.dataset.bound = "1";
    root.addEventListener("click", ev => {
      const btn = ev.target.closest("[data-act]"); if (!btn) return;
      const a = btn.dataset.act;
      if (a === "origin") pickOrigin();
      else if (a === "nearest") { S.dest = null; S.picking = false; S.access = null; render(); run(true); }
      else if (a === "pick") { if (S.drawing) ext.clearDraw(); S.picking = !S.picking; render(); if (S.picking) ext.toast(t("coolwalk.dest_pick_hint")); }
      else if (a === "preset") { S.date = presetDate(btn.dataset.key); render(); schedule(0); }
      else if (a === "lam") { S.lam = Number(btn.dataset.v); render(); schedule(0); }
      else if (a === "run") run(true);
      else if (a === "access") runAccess();
      else if (a === "dl-geojson") dlGeoJSON();
      else if (a === "dl-csv") dlCSV();
    });
    root.addEventListener("submit", ev => {
      ev.preventDefault();
      const d = idDest(root.querySelector("[data-bind=id]").value);
      if (!d) { ext.toast(t("coolwalk.dest_bad")); return; }
      S.dest = d; S.picking = false; S.access = null; render(); run(true);
    });
    root.addEventListener("input", ev => { if (ev.target.dataset.bind === "time") { S.minutes = Number(ev.target.value); updateClock(); schedule(350); } });
    root.addEventListener("change", ev => { if (ev.target.dataset.bind === "date" && ev.target.value) { S.date = ev.target.value; render(); schedule(0); } });
  }
  function cleanup() {
    clearTimeout(S.timer); if (S.abort) S.abort.abort();
    S.picking = false; if (S.drawing) ext.clearDraw(); // never cancel a draw another tool started
    ext.removeByPrefix(PREFIX);
    if (accessChart && !accessChart.isDisposed()) accessChart.dispose();
    accessChart = null;
  }
  ext.on("lang", () => { if (panelApi) render(); });
  ext.on("panel-close", id => { if (id === "coolwalk") cleanup(); });

  function open() {
    panelApi = ext.panel("coolwalk", { titleKey: "coolwalk.title", icon: "☂" });
    panelApi.el.classList.add("coolwalk-panel");
    if (!S.date) S.date = presetDate("hot_day");
    bind(); panelApi.show(); render(); draw();
  }

  ext.register({
    id: "coolwalk", icon: "☂", titleKey: "coolwalk.title", subtitleKey: "coolwalk.subtitle",
    keywords: ["serin", "gölge", "rota", "yürüyüş", "cool", "shade", "route", "walk", "park"],
    open
  });
})();
