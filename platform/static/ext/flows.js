/* PARETİZ ext module: flows — Tahsis Akışları / Allocation Flows.
 *
 * Desire lines mahalle → park from the model's published, SHA-256 verified capacity-constrained
 * allocation, before (S0000) and after a published portfolio. Line width by persons, colour by
 * walking minutes (or by change class against S0000). Click a line, a mahalle or a park for its
 * detail card; unserved demand per mahalle as a separate layer. Straight lines, not network
 * paths; model assignment, not observed behaviour. Backend: /api/v1/ext/flows/* (api/extensions/flows.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/flows";
  const ID = "flows";
  const PFX = "ext-flows-";
  const SQ = "S0000";
  const MIN_STOPS = [[0, "#1a9e8f"], [5, "#8cc084"], [10, "#e9b949"], [15, "#e0703a"], [20, "#b2182b"]];
  const CHG = { added: "#2166ac", increased: "#67a9cf", decreased: "#ef8a62", removed: "#b2182b" };
  const UNS = [[0, "#fff1e0"], [0.25, "#fdd0a2"], [0.5, "#fdae6b"], [0.75, "#e6550d"], [1, "#8c2d04"]];
  const CATCH = ["#d6efe9", "#9fd6cb", "#5fb7a8", "#24897b", "#0b5a50"];

  ext.strings({
    tr: {
      "flows.title": "Tahsis Akışları",
      "flows.subtitle": "Mahalleden parka atanan nüfus: istek çizgileri, değişim, hizmet dışı talep",
      "flows.explain": "Çizgiler, modelin kapasite kısıtlı atamasını mahalleden parka düz istek çizgisi olarak gösterir; ağ üzerindeki yol değildir ve gözlenen park kullanımı değildir. Kaynak, yayımlanmış ve SHA-256 ile doğrulanmış tahsis dosyasıdır.",
      "flows.run": "Koşu (düğüm düzeyi tahsis dosyası olan)",
      "flows.solution": "Portföy",
      "flows.sq_only": "Yalnız mevcut durum (S0000)",
      "flows.sol_opt": "{sid} · {n} aday",
      "flows.from_event": "Karar Odası'ndan gelen portföy kullanılıyor: {sid}",
      "flows.event_other_run": "Karar Odası'ndaki portföy ({run}) düğüm düzeyi tahsis dosyası olan bir koşuya ait değil.",
      "flows.mode": "Çizgiler",
      "flows.mode.all": "Tümü",
      "flows.mode.new": "Yalnız yeni parklar",
      "flows.mode.changed": "S0000'a göre değişenler",
      "flows.view": "Görünüm",
      "flows.view.before": "Önce (S0000)",
      "flows.view.after": "Sonra (portföy)",
      "flows.min_flow": "En az akış: {v} kişi",
      "flows.min_delta": "En az değişim: {v} kişi",
      "flows.top": "En çok çizgi: {v}",
      "flows.unserved_layer": "Hizmet dışı talep katmanı (mahalle)",
      "flows.loading": "Tahsis dosyaları okunuyor…",
      "flows.counts": "Görünümde {inview} çizginin {shown} tanesi çiziliyor ({flow} kişi). Koşu toplamı {total} çizgi.",
      "flows.truncated": "Süzgeç nedeniyle bazı çizgiler çizilmedi; yakınlaşınca görünüm kutusu daralır.",
      "flows.no_loc": "{n} çizginin park konumu yok (Veri yok), çizilmedi.",
      "flows.k.mean": "ortalama süre",
      "flows.k.median": "ortanca süre",
      "flows.k.b10": "10 dk üstü akış payı",
      "flows.k.b15": "15 dk üstü akış payı",
      "flows.k.served": "hizmet alan nüfus",
      "flows.k.unserved": "hizmet dışı nüfus payı",
      "flows.k.newshare": "yeni parklara atananların payı",
      "flows.min": "{v} dk",
      "flows.arrow": "{a} → {b}",
      "flows.thr": "Koşunun erişim eşiği {v} dk; tahsis bu eşiğin ötesine atama yapmaz, bu yüzden eşik üstü paylar yapı gereği sıfırdır.",
      "flows.check": "Denetim: çizgi akışlarının toplamı sözleşmedeki hizmet alan nüfustan {v} kişi farklı (yuvarlama).",
      "flows.h.summary": "Özet: önce → sonra",
      "flows.h.changes": "S0000'a göre çizgi değişimi",
      "flows.h.legend": "Lejant",
      "flows.h.unserved": "Hizmet dışı talep",
      "flows.chg.added": "Eklenen",
      "flows.chg.increased": "Artan",
      "flows.chg.decreased": "Azalan",
      "flows.chg.removed": "Kaldırılan",
      "flows.chg.unchanged": "Değişmeyen",
      "flows.chg_row": "{n} çizgi · {f} kişi",
      "flows.legend.width": "Çizgi kalınlığı atanan kişiyle, renk ortalama yürüme süresiyle (dk) artar.",
      "flows.legend.width_chg": "Çizgi kalınlığı değişen kişi sayısıyla artar.",
      "flows.legend.desire": "Düz istek çizgisi: mahallenin nüfus ağırlıklı talep merkezinden parka.",
      "flows.legend.unserved": "Hizmet dışı nüfus payı (model sonucu: kapasite ya da erişim eşiği; gözlenen davranış değildir).",
      "flows.legend.nd": "Veri yok",
      "flows.click_hint": "Ayrıntı için bir çizgiye, parka ya da mahalleye tıklayın.",
      "flows.d.mahalle": "Mahalle",
      "flows.d.park": "Park",
      "flows.d.line": "İstek çizgisi",
      "flows.d.close": "Ayrıntıyı kapat",
      "flows.d.pop": "nüfus (d_n toplamı)",
      "flows.d.unserved": "hizmet dışı",
      "flows.d.split": "Hizmet dışı kalan {un} kişinin {cap} kişisi eşik içinde parkı olduğu hâlde kapasite kalmadığı için, {thr} kişisi eşik içinde açık park olmadığı için atanmadı.",
      "flows.d.split_nd": "Kapasite / eşik ayrımı: Veri yok.",
      "flows.d.no_demand": "Bu mahallede talep düğümü yok; değerler Veri yok.",
      "flows.d.assigned": "atanan kişi",
      "flows.d.capacity": "kapasite ({col})",
      "flows.d.catch": "Hizmet alanı haritada mahalle payına göre gölgelendi.",
      "flows.d.new_site": "Portföyle açılan alan; önce durumu yok.",
      "flows.col.park": "Park",
      "flows.col.mahalle": "Mahalle",
      "flows.col.persons": "Kişi",
      "flows.col.min": "Dk",
      "flows.col.share": "Pay",
      "flows.col.change": "Değişim",
      "flows.open_mahalle": "Mahalle ayrıntısı",
      "flows.open_park": "Park ayrıntısı",
      "flows.kind.existing": "Mevcut",
      "flows.kind.create": "Oluştur",
      "flows.kind.upgrade": "İyileştir",
      "flows.more": "İlk {n} gösteriliyor, toplam {m}.",
      "flows.none": "Yok.",
      "flows.csv": "Çizgileri CSV indir",
      "flows.need_portfolio": "Bu kip için bir portföy seçin."
    },
    en: {
      "flows.title": "Allocation Flows",
      "flows.subtitle": "Population assigned from neighbourhood to park: desire lines, change, unserved demand",
      "flows.explain": "Lines show the model's capacity-constrained assignment from neighbourhood to park as straight desire lines; they are not network paths and not observed park use. The source is the published, SHA-256 verified allocation file.",
      "flows.run": "Run (with node-level allocation files)",
      "flows.solution": "Portfolio",
      "flows.sq_only": "Status quo only (S0000)",
      "flows.sol_opt": "{sid} · {n} candidates",
      "flows.from_event": "Using the portfolio from the Decision Room: {sid}",
      "flows.event_other_run": "The Decision Room portfolio ({run}) is not from a run with node-level allocation files.",
      "flows.mode": "Lines",
      "flows.mode.all": "All",
      "flows.mode.new": "New parks only",
      "flows.mode.changed": "Changed vs S0000",
      "flows.view": "View",
      "flows.view.before": "Before (S0000)",
      "flows.view.after": "After (portfolio)",
      "flows.min_flow": "Minimum flow: {v} persons",
      "flows.min_delta": "Minimum change: {v} persons",
      "flows.top": "Maximum lines: {v}",
      "flows.unserved_layer": "Unserved demand layer (neighbourhood)",
      "flows.loading": "Reading allocation files…",
      "flows.counts": "Drawing {shown} of {inview} lines in view ({flow} persons). Run total {total} lines.",
      "flows.truncated": "Some lines are not drawn because of the filters; zooming in narrows the view box.",
      "flows.no_loc": "{n} lines have no park location (No data) and are not drawn.",
      "flows.k.mean": "mean time",
      "flows.k.median": "median time",
      "flows.k.b10": "share of flow beyond 10 min",
      "flows.k.b15": "share of flow beyond 15 min",
      "flows.k.served": "population served",
      "flows.k.unserved": "share of population unserved",
      "flows.k.newshare": "share assigned to new parks",
      "flows.min": "{v} min",
      "flows.arrow": "{a} → {b}",
      "flows.thr": "The run's access threshold is {v} min; the allocation assigns nothing beyond it, so shares above the threshold are zero by construction.",
      "flows.check": "Check: the sum of line flows differs from the served population in the contract by {v} persons (rounding).",
      "flows.h.summary": "Summary: before → after",
      "flows.h.changes": "Line change against S0000",
      "flows.h.legend": "Legend",
      "flows.h.unserved": "Unserved demand",
      "flows.chg.added": "Added",
      "flows.chg.increased": "Increased",
      "flows.chg.decreased": "Decreased",
      "flows.chg.removed": "Removed",
      "flows.chg.unchanged": "Unchanged",
      "flows.chg_row": "{n} lines · {f} persons",
      "flows.legend.width": "Line width grows with assigned persons, colour with mean walking time (min).",
      "flows.legend.width_chg": "Line width grows with the number of persons changed.",
      "flows.legend.desire": "Straight desire line: from the population-weighted demand centre of the neighbourhood to the park.",
      "flows.legend.unserved": "Share of population unserved (model result: capacity or access threshold; not observed behaviour).",
      "flows.legend.nd": "No data",
      "flows.click_hint": "Click a line, a park or a neighbourhood for details.",
      "flows.d.mahalle": "Neighbourhood",
      "flows.d.park": "Park",
      "flows.d.line": "Desire line",
      "flows.d.close": "Close details",
      "flows.d.pop": "population (sum of d_n)",
      "flows.d.unserved": "unserved",
      "flows.d.split": "Of the {un} unserved persons, {cap} have a park within the threshold that had no capacity left and {thr} have no open park within the threshold.",
      "flows.d.split_nd": "Capacity / threshold split: No data.",
      "flows.d.no_demand": "This neighbourhood has no demand node; values are No data.",
      "flows.d.assigned": "assigned persons",
      "flows.d.capacity": "capacity ({col})",
      "flows.d.catch": "The catchment is shaded on the map by neighbourhood share.",
      "flows.d.new_site": "Site opened by the portfolio; no before state.",
      "flows.col.park": "Park",
      "flows.col.mahalle": "Neighbourhood",
      "flows.col.persons": "Persons",
      "flows.col.min": "Min",
      "flows.col.share": "Share",
      "flows.col.change": "Change",
      "flows.open_mahalle": "Neighbourhood details",
      "flows.open_park": "Park details",
      "flows.kind.existing": "Existing",
      "flows.kind.create": "Create",
      "flows.kind.upgrade": "Upgrade",
      "flows.more": "Showing the first {n} of {m}.",
      "flows.none": "None.",
      "flows.csv": "Download lines as CSV",
      "flows.need_portfolio": "Choose a portfolio for this mode."
    }
  });

  const S = { runs: [], run: null, sols: [], sol: "", mode: "all", view: "after", minFlow: 0, top: 2000, unserved: false,
    lines: null, summary: null, units: null, detail: null, busy: false, event: null };
  let panelApi = null, bound = false, seq = 0, lineSeq = 0, moveTimer = null, mapBound = null;
  const isOpen = () => panelApi && !panelApi.el.hidden;
  const sid = () => S.sol || SQ;
  const isSQ = () => sid() === SQ;
  const viewKey = () => (isSQ() || S.view === "before") ? "before" : "after";
  const nd = () => `<span class="flows-nd">${esc(t("ext.no_data"))}</span>`;
  const okNum = v => v !== null && v !== undefined && Number.isFinite(+v);
  const num = (v, d = 0) => okNum(v) ? esc(ext.fmt(v, d)) : nd();
  const mins = (s, d = 1) => okNum(s) ? esc(t("flows.min", { v: ext.fmt(s / 60, d) })) : nd();
  const pct = v => okNum(v) ? esc(`${ext.lang() === "en" ? "" : "%"}${ext.fmt(100 * v, 1)}${ext.lang() === "en" ? "%" : ""}`) : nd();
  const place = (ilce, mah, fb) => esc(ext.placeName(ilce, mah) || fb || "");
  const parkName = f => f.name || f.fname ? ext.titleTR(f.name || f.fname) : (f.kind ? t("flows.kind." + f.kind) : "");
  const q = o => Object.entries(o).filter(([, v]) => v !== null && v !== undefined && v !== "").map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");

  ext.on("portfolio", d => {
    if (!d || !d.run_id || !d.solution_id) return;
    S.event = { run: String(d.run_id), sid: String(d.solution_id) };
    if (isOpen()) applyEvent();
  });

  async function applyEvent() {
    if (!S.event) return;
    if (!S.runs.some(r => r.run_id === S.event.run)) { render(); return; }
    if (S.run !== S.event.run) { S.run = S.event.run; await loadSolutions(); }
    if (S.sols.some(s => s.solution_id === S.event.sid)) { S.sol = S.event.sid; S.detail = null; await loadAll(); } else render();
  }
  async function loadRuns() {
    try {
      const r = await ext.api(`${API}/status`);
      S.runs = r.runs || [];
      if (r.provenance) panelApi.setProvenance(r.provenance);
      if (S.event && S.runs.some(x => x.run_id === S.event.run)) return applyEvent();
      if (!S.run && S.runs.length) { S.run = S.runs[0].run_id; await loadSolutions(); await loadAll(); } else render();
    } catch (e) { render(); ext.toast(t("ext.error", { msg: e.message }), 6000); }
  }
  async function loadSolutions() {
    if (!S.run) return;
    try {
      const r = await ext.api(`${API}/solutions?${q({ run_id: S.run })}`);
      S.sols = (r.solutions || []).filter(s => !s.status_quo);
      if (S.sol && !S.sols.some(s => s.solution_id === S.sol)) S.sol = "";
    } catch (e) { S.sols = []; ext.toast(t("ext.error", { msg: e.message }), 6000); }
    render();
  }
  async function loadAll() {
    if (!S.run) return;
    const my = ++seq;
    S.busy = true; panelApi.busy(true); render();
    try {
      const base = { run_id: S.run, solution_id: sid() };
      const [sum, units] = await Promise.all([ext.api(`${API}/summary?${q(base)}`), ext.api(`${API}/units?${q(base)}`)]);
      if (my !== seq) return;
      S.summary = sum; S.units = units;
      if (sum.provenance) panelApi.setProvenance(sum.provenance);
      await loadLines(true);
    } catch (e) { if (my === seq) { S.summary = null; S.units = null; S.lines = null; ext.toast(t("ext.error", { msg: e.message }), 6000); } }
    finally { if (my === seq) { S.busy = false; panelApi.busy(false); render(); drawMap(); } }
  }
  function bboxStr() {
    const m = ext.getMap(); if (!m) return "";
    const b = m.getBounds(), c = v => Math.max(-180, Math.min(180, v)).toFixed(5);
    return `${c(b.getWest())},${Math.max(-90, b.getSouth()).toFixed(5)},${c(b.getEast())},${Math.min(90, b.getNorth()).toFixed(5)}`;
  }
  function lineQuery() {
    const mode = isSQ() && S.mode !== "all" ? "all" : S.mode;
    return { run_id: S.run, solution_id: sid(), mode, view: viewKey(), min_flow: S.minFlow, top: S.top, bbox: bboxStr() };
  }
  async function loadLines(inner) {
    if (!S.run) return;
    const my = ++lineSeq;
    try {
      const res = await ext.api(`${API}/lines?${q(lineQuery())}`);
      if (my !== lineSeq) return;
      S.lines = res;
    } catch (e) { if (my === lineSeq) { S.lines = null; ext.toast(t("ext.error", { msg: e.message }), 6000); } }
    if (!inner && my === lineSeq) { renderCounts(); drawMap(); }
  }

  /* ---------------- map ---------------- */
  const interp = (stops, prop) => ["interpolate", ["linear"], ["coalesce", ["get", prop], 0], ...stops.flat()];
  function facilityPoints() {
    const agg = new Map(), key = S.lines.value_key;
    (S.lines.features || []).forEach(f => {
      const p = f.properties, c = f.geometry.coordinates[1];
      const a = agg.get(p.facility_id) || { v: 0, c, newp: p.new ? 1 : 0 };
      a.v += Math.abs(p[key] || 0); agg.set(p.facility_id, a);
    });
    return { type: "FeatureCollection", features: [...agg].map(([id, a]) => ({ type: "Feature", geometry: { type: "Point", coordinates: a.c }, properties: { id, v: a.v, newp: a.newp } })) };
  }
  function catchExpr() {
    const d = S.detail;
    if (!d || d.type !== "facility" || !d.data) return "rgba(0,0,0,0)";
    const k = viewKey() === "before" && d.data.before ? "share_before" : "share_after";
    const pairs = [];
    (d.data.mahalle || []).forEach(m => { const s = m[k]; if (okNum(s) && s > 0) pairs.push(String(m.unit_id), CATCH[Math.min(4, Math.floor(s * 5))]); });
    return pairs.length ? ["match", ["get", "unit_id"], ...pairs, "rgba(0,0,0,0)"] : "rgba(0,0,0,0)";
  }
  function drawMap() {
    ext.whenMap(m => {
      if (!isOpen()) return;
      if (!S.lines || !S.units) { ext.removeByPrefix(PFX); return; }
      const dark = ext.isDark(), vk = viewKey(), changed = S.lines.mode === "changed";
      ext.setGeoJSON(PFX + "units", S.units);
      ext.addLayerOnce({ id: PFX + "hit", type: "fill", source: PFX + "units", paint: { "fill-color": "#000", "fill-opacity": 0 } });
      ext.addLayerOnce({ id: PFX + "unserved", type: "fill", source: PFX + "units", paint: { "fill-opacity": 0.55 } });
      m.setPaintProperty(PFX + "unserved", "fill-color", ["case", ["==", ["get", `share_${vk}`], null], dark ? "#4a4540" : "#cfc8bd", interp(UNS, `share_${vk}`)]);
      m.setLayoutProperty(PFX + "unserved", "visibility", S.unserved ? "visible" : "none");
      ext.addLayerOnce({ id: PFX + "catch", type: "fill", source: PFX + "units", paint: { "fill-opacity": 0.6 } });
      m.setPaintProperty(PFX + "catch", "fill-color", catchExpr());
      const selU = S.detail && S.detail.type === "mahalle" ? S.detail.id : "";
      ext.addLayerOnce({ id: PFX + "sel", type: "line", source: PFX + "units", paint: { "line-color": dark ? "#ffffff" : "#2d2925", "line-width": 2.2 } });
      m.setFilter(PFX + "sel", ["==", ["get", "unit_id"], selU]);
      ext.setGeoJSON(PFX + "lines", S.lines);
      const key = S.lines.value_key, vmax = Math.max(1, (S.lines.range && S.lines.range.max) || 1);
      ext.addLayerOnce({ id: PFX + "lines", type: "line", source: PFX + "lines", layout: { "line-cap": "round" }, paint: { "line-opacity": 0.78 } });
      m.setPaintProperty(PFX + "lines", "line-width", ["interpolate", ["linear"], ["sqrt", ["abs", ["coalesce", ["get", key], 0]]], 0, 0.4, Math.sqrt(vmax), 7]);
      m.setPaintProperty(PFX + "lines", "line-color", changed ? ["match", ["get", "change"], "added", CHG.added, "increased", CHG.increased, "decreased", CHG.decreased, "removed", CHG.removed, "#8a8178"]
        : ["case", ["==", ["get", "cost_min"], null], "#8a8178", interp(MIN_STOPS, "cost_min")]);
      ext.setGeoJSON(PFX + "pts", facilityPoints());
      ext.addLayerOnce({ id: PFX + "pts", type: "circle", source: PFX + "pts", paint: {} });
      m.setPaintProperty(PFX + "pts", "circle-radius", ["interpolate", ["linear"], ["sqrt", ["get", "v"]], 0, 2.5, Math.sqrt(Math.max(1, vmax * 3)), 9]);
      m.setPaintProperty(PFX + "pts", "circle-color", dark ? "#ece6da" : "#2d2925");
      m.setPaintProperty(PFX + "pts", "circle-opacity", 0.85);
      m.setPaintProperty(PFX + "pts", "circle-stroke-color", ["case", ["==", ["get", "newp"], 1], "#1f9b8e", dark ? "#1d1a17" : "#ffffff"]);
      m.setPaintProperty(PFX + "pts", "circle-stroke-width", ["case", ["==", ["get", "newp"], 1], 2.5, 1]);
      bindMap(m);
    });
  }
  function bindMap(m) {
    if (mapBound === m) return;
    unbindMap();
    mapBound = m;
    m.on("click", onMapClick); m.on("moveend", onMove);
  }
  function unbindMap() { if (mapBound) { mapBound.off("click", onMapClick); mapBound.off("moveend", onMove); mapBound = null; } clearTimeout(moveTimer); }
  function onMove() { if (!isOpen()) return; clearTimeout(moveTimer); moveTimer = setTimeout(() => loadLines(false), 350); }
  function onMapClick(ev) {
    if (!isOpen() || ext.isDrawing()) return;
    const m = ext.getMap(); if (!m) return;
    const box = [[ev.point.x - 4, ev.point.y - 4], [ev.point.x + 4, ev.point.y + 4]];
    const layers = [PFX + "pts", PFX + "lines", PFX + "hit"].filter(id => m.getLayer(id));
    const hits = m.queryRenderedFeatures(box, { layers });
    const pick = id => hits.find(f => f.layer.id === PFX + id);
    const pt = pick("pts"), ln = pick("lines"), un = pick("hit");
    if (pt) openFacility(pt.properties.id);
    else if (ln) openLine(ln.properties);
    else if (un && un.properties.unit_id) openMahalle(un.properties.unit_id);
  }

  /* ---------------- detail ---------------- */
  async function openMahalle(unit) {
    S.detail = { type: "mahalle", id: unit, data: null }; renderDetail(); drawMap();
    try {
      const d = await ext.api(`${API}/mahalle/${encodeURIComponent(unit)}?${q({ run_id: S.run, solution_id: sid() })}`);
      if (S.detail && S.detail.id === unit) { S.detail.data = d; renderDetail(); }
    } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 6000); }
  }
  async function openFacility(fid) {
    S.detail = { type: "facility", id: fid, data: null }; renderDetail();
    try {
      const d = await ext.api(`${API}/facility/${encodeURIComponent(fid)}?${q({ run_id: S.run, solution_id: sid() })}`);
      if (S.detail && S.detail.id === fid) { S.detail.data = d; renderDetail(); drawMap(); }
    } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 6000); }
  }
  function openLine(p) { S.detail = { type: "line", id: `${p.unit_id}>${p.facility_id}`, data: p }; renderDetail(); drawMap(); }
  function closeDetail() { S.detail = null; renderDetail(); drawMap(); }

  function table(head, rows, cls = "") {
    return `<div class="ext-table-wrap flows-tw"><table class="ext-table flows-table ${cls}"><thead><tr>${head.map(h => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
  }
  const chgBadge = c => c ? `<span class="flows-chg" style="--c:${CHG[c] || "#8a8178"}">${esc(t("flows.chg." + c))}</span>` : "";
  function mahalleCard(d) {
    if (!d.has_demand) return `<p class="flows-muted">${esc(t("flows.d.no_demand"))}</p>`;
    const vk = viewKey(), s = d[vk];
    const rows = (d.facilities || []).filter(f => okNum(f[`flow_${vk}`])).sort((a, b) => b[`flow_${vk}`] - a[`flow_${vk}`]);
    const top = rows.slice(0, 40);
    const split = okNum(s.unserved_capacity) ? t("flows.d.split", { un: ext.fmt(s.unserved, 0), cap: ext.fmt(s.unserved_capacity, 0), thr: ext.fmt(s.unserved_threshold, 0) }) : t("flows.d.split_nd");
    return `<div class="flows-kpis">${kpi(num(d.pop), t("flows.d.pop"))}${kpi(pct(s.unserved_share), t("flows.d.unserved"))}${kpi(num(s.assigned), t("flows.d.assigned"))}${kpi(mins(s.mean_s), t("flows.k.mean"))}</div>
      ${!isSQ() && vk === "after" ? `<p class="flows-muted flows-small">${esc(t("flows.d.unserved"))}: ${pct(d.before.unserved_share)} → ${pct(d.after.unserved_share)}</p>` : ""}
      <p class="flows-muted flows-small">${esc(split)}</p>
      ${top.length ? table([t("flows.col.park"), t("flows.col.persons"), t("flows.col.min"), t("flows.col.share")].concat(isSQ() ? [] : [t("flows.col.change")]),
        top.map(f => `<tr tabindex="0" data-fac="${esc(f.facility_id)}"><td class="flows-place"><code>${esc(f.facility_id)}</code> ${esc(parkName(f))}</td>
          <td class="num">${num(f[`flow_${vk}`])}</td><td class="num">${okNum(f[`cost_${vk}_min`]) ? esc(ext.fmt(f[`cost_${vk}_min`], 1)) : nd()}</td><td class="num">${pct(f[`share_${vk}`])}</td>
          ${isSQ() ? "" : `<td>${chgBadge(f.change === "unchanged" ? "" : f.change)}</td>`}</tr>`))
        + (rows.length > top.length ? `<p class="flows-muted flows-small">${esc(t("flows.more", { n: top.length, m: rows.length }))}</p>` : "")
        : `<p class="flows-muted">${esc(t("flows.none"))}</p>`}`;
  }
  function facilityCard(d) {
    const vk = viewKey() === "before" && d.before ? "before" : "after", s = d[vk];
    const rows = (d.mahalle || []).filter(m => okNum(m[`flow_${vk}`])).sort((a, b) => b[`flow_${vk}`] - a[`flow_${vk}`]);
    const top = rows.slice(0, 40);
    return `<p class="flows-muted flows-small">${esc(d.kind ? t("flows.kind." + d.kind) : "")}${d.new ? ` · ${esc(t("flows.d.new_site"))}` : ""}</p>
      <div class="flows-kpis">${kpi(num(s && s.assigned), t("flows.d.assigned"))}${kpi(num(d.capacity), t("flows.d.capacity", { col: d.capacity_col }))}${kpi(mins(s && s.mean_s), t("flows.k.mean"))}${kpi(num(s && s.mahalle), t("flows.col.mahalle"))}</div>
      ${!d.new && !isSQ() && d.before && d.after ? `<p class="flows-muted flows-small">${esc(t("flows.d.assigned"))}: ${num(d.before.assigned)} → ${num(d.after.assigned)}</p>` : ""}
      ${top.length ? `<p class="flows-muted flows-small">${esc(t("flows.d.catch"))}</p>` + table([t("flows.col.mahalle"), t("flows.col.persons"), t("flows.col.share"), t("flows.col.min")],
        top.map(m => `<tr tabindex="0" data-unit="${esc(m.unit_id)}"><td class="flows-place">${place(m.ilce, m.mahalle, m.unit_id)}</td><td class="num">${num(m[`flow_${vk}`])}</td>
          <td class="num">${pct(m[`share_${vk}`])}</td><td class="num">${okNum(m[`cost_${vk}_min`]) ? esc(ext.fmt(m[`cost_${vk}_min`], 1)) : nd()}</td></tr>`))
        + (rows.length > top.length ? `<p class="flows-muted flows-small">${esc(t("flows.more", { n: top.length, m: rows.length }))}</p>` : "")
        : `<p class="flows-muted">${esc(t("flows.none"))}</p>`}`;
  }
  function lineCard(p) {
    const changed = p.change !== undefined;
    const body = changed
      ? `<div class="flows-kpis">${kpi(`${num(p.flow_before)} → ${num(p.flow_after)}`, t("flows.col.persons"))}${kpi(chgBadge(p.change), t("flows.col.change"))}
         ${kpi(`${okNum(p.cost_before_min) ? esc(ext.fmt(p.cost_before_min, 1)) : nd()} → ${okNum(p.cost_after_min) ? esc(ext.fmt(p.cost_after_min, 1)) : nd()}`, t("flows.col.min"))}</div>`
      : `<div class="flows-kpis">${kpi(num(p.flow), t("flows.d.assigned"))}${kpi(okNum(p.cost_min) ? esc(t("flows.min", { v: ext.fmt(p.cost_min, 1) })) : nd(), t("flows.k.mean"))}</div>`;
    return `${body}<p class="flows-muted flows-small">${esc(t("flows.legend.desire"))}</p>
      <div class="flows-row"><button type="button" class="flows-chip" data-goto-unit="${esc(p.unit_id)}">${esc(t("flows.open_mahalle"))}</button>
      <button type="button" class="flows-chip" data-goto-fac="${esc(p.facility_id)}">${esc(t("flows.open_park"))}</button></div>`;
  }
  function renderDetail() {
    const host = panelApi && panelApi.body.querySelector(".flows-detail"); if (!host) return;
    const d = S.detail;
    if (!d) { host.innerHTML = `<p class="flows-muted flows-small">${esc(t("flows.click_hint"))}</p>`; return; }
    let title = "", body = `<p class="flows-muted">${esc(t("ext.loading"))}</p>`;
    if (d.type === "line") {
      const p = d.data;
      title = `${t("flows.d.line")}: ${t("flows.arrow", { a: ext.placeName(p.ilce, p.mahalle) || p.unit_id, b: `${p.facility_id}${p.fname ? " " + ext.titleTR(p.fname) : ""}` })}`;
      body = lineCard(p);
    } else if (d.type === "mahalle") {
      title = `${t("flows.d.mahalle")}: ${d.data ? ext.placeName(d.data.ilce, d.data.mahalle) || d.id : d.id}`;
      if (d.data) body = mahalleCard(d.data);
    } else {
      title = `${t("flows.d.park")}: ${d.id}${d.data && d.data.name ? " · " + ext.titleTR(d.data.name) : ""}`;
      if (d.data) body = facilityCard(d.data);
    }
    host.innerHTML = `<div class="flows-card"><div class="flows-card-head"><h5>${esc(title)}</h5><button type="button" class="ext-panel-btn" data-close-detail aria-label="${esc(t("flows.d.close"))}">×</button></div>${body}</div>`;
  }

  /* ---------------- panel ---------------- */
  const kpi = (v, label) => `<div class="flows-kpi"><b>${v}</b><span>${esc(label)}</span></div>`;
  function summaryBlock(s) {
    const b = s.before, a = s.after, sq = s.is_status_quo;
    const ba = (x, y, f) => sq ? f(x) : `${f(x)} → ${f(y)}`;
    const served = v => pct(okNum(v) ? v / s.demand_total : null);
    const thr = s.params.access_threshold_s;
    const chg = sq ? "" : `<h5>${esc(t("flows.h.changes"))}</h5><div class="flows-chgs">${["added", "increased", "decreased", "removed"].map(c =>
      `<div><i style="background:${CHG[c]}"></i><span>${esc(t("flows.chg." + c))}</span><small>${esc(t("flows.chg_row", { n: ext.fmt(s.changes[c].lines, 0), f: ext.fmt(s.changes[c].flow, 0) }))}</small></div>`).join("")}</div>`;
    return `<h5>${esc(t("flows.h.summary"))}</h5>
      <div class="flows-kpis">${kpi(ba(b.mean_s, a.mean_s, v => mins(v)), t("flows.k.mean"))}${kpi(ba(b.median_s, a.median_s, v => mins(v)), t("flows.k.median"))}
        ${kpi(ba(b.beyond_10min, a.beyond_10min, pct), t("flows.k.b10"))}${kpi(ba(b.beyond_15min, a.beyond_15min, pct), t("flows.k.b15"))}
        ${kpi(ba(b.served, a.served, served), t("flows.k.served"))}${kpi(ba(b.unserved_share, a.unserved_share, pct), t("flows.k.unserved"))}
        ${sq ? "" : kpi(pct(s.new_facility_share), t("flows.k.newshare"))}</div>
      ${okNum(thr) ? `<p class="flows-muted flows-small">${esc(t("flows.thr", { v: ext.fmt(thr / 60, 0) }))}</p>` : ""}
      ${okNum(a.check_diff) ? `<p class="flows-muted flows-small">${esc(t("flows.check", { v: ext.fmt(a.check_diff, 2) }))}</p>` : ""}${chg}`;
  }
  function legend() {
    const changed = S.lines && S.lines.mode === "changed";
    const ramp = changed ? ["added", "increased", "decreased", "removed"].map(c => `<span><i class="flows-sw" style="background:${CHG[c]}"></i>${esc(t("flows.chg." + c))}</span>`).join("")
      : `<span class="flows-ramp"><i style="background:linear-gradient(90deg,${MIN_STOPS.map(s => s[1]).join(",")})"></i><small>${MIN_STOPS.map(s => esc(String(s[0]))).join(" · ")} ${esc(t("flows.min", { v: "" }).trim())}</small></span>`;
    const uns = S.unserved ? `<div class="flows-legend"><span class="flows-ramp"><i style="background:linear-gradient(90deg,${UNS.map(s => s[1]).join(",")})"></i><small>0 – 100 %</small></span>
      <span><i class="flows-sw flows-sw-nd"></i>${esc(t("flows.legend.nd"))}</span></div><p class="flows-muted flows-small">${esc(t("flows.legend.unserved"))}</p>` : "";
    return `<h5>${esc(t("flows.h.legend"))}</h5><div class="flows-legend">${ramp}</div>
      <p class="flows-muted flows-small">${esc(t(changed ? "flows.legend.width_chg" : "flows.legend.width"))} ${esc(t("flows.legend.desire"))}</p>${uns}`;
  }
  function countsHtml() {
    const c = S.lines && S.lines.counts; if (!c) return "";
    return `<p class="flows-muted flows-small">${esc(t("flows.counts", { shown: ext.fmt(c.shown, 0), inview: ext.fmt(c.after_filter, 0), flow: ext.fmt(c.flow_shown, 0), total: ext.fmt(c.lines_total, 0) }))}</p>
      ${c.truncated ? `<p class="flows-muted flows-small">${esc(t("flows.truncated"))}</p>` : ""}
      ${c.lines_without_location ? `<p class="flows-muted flows-small">${esc(t("flows.no_loc", { n: ext.fmt(c.lines_without_location, 0) }))}</p>` : ""}`;
  }
  function renderCounts() {
    const el = panelApi && panelApi.body.querySelector(".flows-counts"); if (el) el.innerHTML = countsHtml();
    const lg = panelApi && panelApi.body.querySelector(".flows-legend-box"); if (lg) lg.innerHTML = legend();
    const a = panelApi && panelApi.body.querySelector("a[data-csv]"); if (a) a.href = `${API}/lines.csv?${q(lineQuery())}`;
  }
  function render() {
    if (!panelApi) return;
    const runOpts = S.runs.map(r => `<option value="${esc(r.run_id)}" ${r.run_id === S.run ? "selected" : ""}>${esc(r.run_id)}</option>`).join("");
    const solOpts = `<option value="">${esc(t("flows.sq_only"))}</option>` + S.sols.map(s => `<option value="${esc(s.solution_id)}" ${s.solution_id === S.sol ? "selected" : ""}>${esc(t("flows.sol_opt", { sid: s.solution_id, n: s.n_selected }))}</option>`).join("");
    let ev = "";
    if (S.event) ev = S.runs.some(r => r.run_id === S.event.run) ? (S.sol === S.event.sid ? `<p class="flows-event">${esc(t("flows.from_event", { sid: S.event.sid }))}</p>` : "")
      : `<p class="flows-muted flows-small">${esc(t("flows.event_other_run", { run: S.event.run }))}</p>`;
    const modes = ["all", "new", "changed"].map(md => `<button type="button" class="flows-chip" data-mode="${md}" aria-pressed="${S.mode === md}" ${md !== "all" && isSQ() ? "disabled" : ""}>${esc(t("flows.mode." + md))}</button>`).join("");
    const views = !isSQ() && S.mode !== "changed" ? `<div class="flows-row" role="group" aria-label="${esc(t("flows.view"))}"><span class="flows-lbl">${esc(t("flows.view"))}</span>${["before", "after"].map(v =>
      `<button type="button" class="flows-chip" data-view="${v}" aria-pressed="${S.view === v}" ${v === "before" && S.mode === "new" ? "disabled" : ""}>${esc(t("flows.view." + v))}</button>`).join("")}</div>` : "";
    const minKey = S.mode === "changed" ? "flows.min_delta" : "flows.min_flow";
    panelApi.body.innerHTML = `<div class="flows-root">
      <p class="flows-intro">${esc(t("flows.explain"))}</p>
      <label class="flows-field"><span>${esc(t("flows.run"))}</span><select data-run>${runOpts}</select></label>
      <label class="flows-field"><span>${esc(t("flows.solution"))}</span><select data-sol>${solOpts}</select></label>
      ${ev}
      <div class="flows-row" role="group" aria-label="${esc(t("flows.mode"))}"><span class="flows-lbl">${esc(t("flows.mode"))}</span>${modes}</div>
      ${isSQ() ? `<p class="flows-muted flows-small">${esc(t("flows.need_portfolio"))}</p>` : ""}
      ${views}
      <label class="flows-field flows-slider"><span data-minlbl>${esc(t(minKey, { v: ext.fmt(S.minFlow, 0) }))}</span><input type="range" min="0" max="1000" step="5" value="${S.minFlow}" data-min></label>
      <label class="flows-field flows-slider"><span data-toplbl>${esc(t("flows.top", { v: ext.fmt(S.top, 0) }))}</span><input type="range" min="100" max="10000" step="100" value="${S.top}" data-top></label>
      <label class="flows-check"><input type="checkbox" data-unserved ${S.unserved ? "checked" : ""}> <span>${esc(t("flows.unserved_layer"))}</span></label>
      ${S.busy ? `<p class="flows-muted">${esc(t("flows.loading"))}</p>` : ""}
      <div class="flows-counts">${countsHtml()}</div>
      <div class="flows-detail"></div>
      ${S.summary ? summaryBlock(S.summary) : ""}
      <div class="flows-legend-box">${S.lines ? legend() : ""}</div>
      ${S.lines ? `<div class="flows-actions"><a class="ext-btn" data-csv href="${esc(`${API}/lines.csv?${q(lineQuery())}`)}" download>${esc(t("flows.csv"))}</a></div>` : ""}
    </div>`;
    renderDetail();
  }

  function bind() {
    if (bound) return; bound = true;
    const body = panelApi.body;
    body.addEventListener("change", async ev => {
      const el = ev.target;
      if (el.matches("[data-run]")) { S.run = el.value; S.sol = ""; S.detail = null; S.lines = S.summary = S.units = null; await loadSolutions(); loadAll(); }
      else if (el.matches("[data-sol]")) { S.sol = el.value; S.detail = null; if (isSQ()) S.mode = "all"; loadAll(); }
      else if (el.matches("[data-min]")) { S.minFlow = +el.value; loadLines(false); }
      else if (el.matches("[data-top]")) { S.top = +el.value; loadLines(false); }
      else if (el.matches("[data-unserved]")) { S.unserved = el.checked; renderCounts(); drawMap(); }
    });
    body.addEventListener("input", ev => {
      const el = ev.target;
      if (el.matches("[data-min]")) body.querySelector("[data-minlbl]").textContent = t(S.mode === "changed" ? "flows.min_delta" : "flows.min_flow", { v: ext.fmt(+el.value, 0) });
      if (el.matches("[data-top]")) body.querySelector("[data-toplbl]").textContent = t("flows.top", { v: ext.fmt(+el.value, 0) });
    });
    body.addEventListener("click", ev => {
      const b = ev.target.closest("button");
      if (b && b.dataset.mode) { S.mode = b.dataset.mode; if (S.mode === "new") S.view = "after"; render(); loadLines(false); return; }
      if (b && b.dataset.view) { S.view = b.dataset.view; render(); loadLines(false); if (S.detail && S.detail.type !== "line") renderDetail(); return; }
      if (b && b.hasAttribute("data-close-detail")) { closeDetail(); return; }
      if (b && b.dataset.gotoUnit) { openMahalle(b.dataset.gotoUnit); return; }
      if (b && b.dataset.gotoFac) { openFacility(b.dataset.gotoFac); return; }
      rowAct(ev.target.closest("tr[data-fac], tr[data-unit]"));
    });
    body.addEventListener("keydown", ev => { const tr = ev.target.closest("tr[data-fac], tr[data-unit]"); if (tr && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); rowAct(tr); } });
  }
  function rowAct(tr) {
    if (!tr) return;
    if (tr.dataset.fac) openFacility(tr.dataset.fac); else if (tr.dataset.unit) openMahalle(tr.dataset.unit);
  }

  ext.on("lang", () => { if (panelApi) render(); });
  ext.on("theme", () => { if (isOpen() && S.lines) { ext.removeByPrefix(PFX); drawMap(); } });
  ext.on("panel-close", id => { if (id === ID) { unbindMap(); ext.removeByPrefix(PFX); } });
  ext.on("panel-open", id => { if (id === ID && S.lines) drawMap(); });

  function open() {
    panelApi = ext.panel(ID, { titleKey: "flows.title", icon: "⇢" });
    panelApi.el.classList.add("flows-panel");
    bind(); render(); panelApi.show();
    if (!S.runs.length) loadRuns(); else { if (S.event) applyEvent(); else if (S.run) loadLines(false); drawMap(); }
  }

  ext.register({
    id: ID, icon: "⇢", titleKey: "flows.title", subtitleKey: "flows.subtitle",
    keywords: ["akış", "flow", "tahsis", "allocation", "istek çizgisi", "desire line", "hizmet alanı", "catchment", "hizmet dışı", "unserved"],
    open
  });
})();
