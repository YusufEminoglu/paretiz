/* PARETİZ ext module: story — Hikâye Haritası / Story Map.
 *
 * A guided camera tour through the interventions of a published Pareto portfolio
 * (or a user-typed candidate list): an overview shot, one 3D stop per intervention
 * with a caption card, and a closing overview. Read-only: no optimisation, no new
 * computation beyond formatting the published fields; no portfolio or candidate is
 * labelled as preferable. Map sources/layers are prefixed "ext-story-" and removed,
 * the 3D building state and the camera restored when the tour closes.
 *
 * Pure ordering logic is exposed at window.PARETIZ_STORY_ORDER(items, opts) for tests.
 */
(function () {
  "use strict";

  /* ------------------------------------------------------------------ pure ordering */
  const DISTRICT_NAMES = { BALCOVA: "Balçova", BAYRAKLI: "Bayraklı", BORNOVA: "Bornova", BUCA: "Buca", CIGLI: "Çiğli", GAZIEMIR: "Gaziemir",
    GUZELBAHCE: "Güzelbahçe", KARABAGLAR: "Karabağlar", KARSIYAKA: "Karşıyaka", KONAK: "Konak", NARLIDERE: "Narlıdere" };
  const districtLabel = key => DISTRICT_NAMES[String(key ?? "").toUpperCase()] || String(key ?? "");
  const finite = v => typeof v === "number" && Number.isFinite(v);

  /** Normalises a "phasing-order" payload to an ordered id list: {candidate_ids}, {order}, or {phases:[{candidate_ids}]}. */
  function phasingIds(detail) {
    if (!detail) return [];
    if (Array.isArray(detail)) return detail.map(String);
    if (Array.isArray(detail.candidate_ids)) return detail.candidate_ids.map(String);
    if (Array.isArray(detail.order)) return detail.order.map(x => String(x && typeof x === "object" ? x.candidate_id ?? x.id : x));
    if (Array.isArray(detail.phases)) return detail.phases.flatMap(p => (p && (p.candidate_ids || (p.candidates || []).map(c => c.candidate_id))) || []).map(String);
    return [];
  }

  /**
   * Tour order. items: [{id, ilce, lon, lat}]. opts.mode "district" (default): district display name
   * (Turkish collation), then west→east (lon ascending), then id; items without a district or position go last.
   * opts.mode "phasing": ids in opts.order come first in that order; the rest follow in district order.
   */
  function orderStops(items, opts) {
    const o = opts || {};
    const list = (items || []).slice();
    const byDistrict = (a, b) => {
      const da = a.ilce ? districtLabel(a.ilce) : "", db = b.ilce ? districtLabel(b.ilce) : "";
      if (!da !== !db) return da ? -1 : 1;
      const c = da.localeCompare(db, "tr");
      if (c) return c;
      const la = finite(a.lon) ? a.lon : null, lb = finite(b.lon) ? b.lon : null;
      if ((la === null) !== (lb === null)) return la === null ? 1 : -1;
      if (la !== null && la !== lb) return la - lb;
      return String(a.id).localeCompare(String(b.id));
    };
    if (o.mode === "phasing" && Array.isArray(o.order) && o.order.length) {
      const rank = new Map(); o.order.forEach((id, i) => { if (!rank.has(String(id))) rank.set(String(id), i); });
      return list.sort((a, b) => {
        const ra = rank.has(String(a.id)) ? rank.get(String(a.id)) : Infinity, rb = rank.has(String(b.id)) ? rank.get(String(b.id)) : Infinity;
        if (ra !== rb) return ra - rb;
        return byDistrict(a, b);
      });
    }
    return list.sort(byDistrict);
  }

  /** [minX, minY, maxX, maxY] of a GeoJSON geometry, or null. */
  function bbox(geometry) {
    if (!geometry || !geometry.coordinates) return null;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const walk = c => { if (typeof c[0] === "number") { if (c[0] < minX) minX = c[0]; if (c[0] > maxX) maxX = c[0]; if (c[1] < minY) minY = c[1]; if (c[1] > maxY) maxY = c[1]; } else c.forEach(walk); };
    walk(geometry.coordinates);
    return Number.isFinite(minX) ? [minX, minY, maxX, maxY] : null;
  }
  orderStops.phasingIds = phasingIds;
  orderStops.bbox = bbox;
  window.PARETIZ_STORY_ORDER = orderStops;

  /* ------------------------------------------------------------------ module */
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const SRC = "ext-story";
  const KIND_COLORS = { create: "#1f9b8e", upgrade: "#cf9836", protect: "#5b7fb8", connect: "#9a6fb0" };
  const MAX_IDS = 60;
  const reduceMQ = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };
  const reduced = () => !!reduceMQ.matches;

  ext.strings({
    tr: {
      "story.title": "Hikâye Haritası",
      "story.subtitle": "Portföy müdahaleleri arasında 3B kamera turu, açıklama kartları ve video kaydı",
      "story.source": "Kaynak",
      "story.src_portfolio": "Yayımlanmış portföy",
      "story.src_manual": "Aday listesi",
      "story.run": "Yayımlanmış koşu",
      "story.run_none": "Yayımlanmış koşu yok",
      "story.sol": "Portföy (çözüm)",
      "story.sol_opt": "{id} · {n} müdahale ({nc} oluştur, {nu} iyileştir)",
      "story.sol_empty": "Bu koşuda müdahale içeren çözüm yok.",
      "story.manual_label": "Aday kimlikleri (virgül, boşluk veya satırla ayırın)",
      "story.manual_ph": "CRE00702, UPG00031 …",
      "story.manual_bad": "Geçerli aday kimliği bulunamadı.",
      "story.manual_cap": "En çok {n} aday alınır; fazlası atlandı.",
      "story.order": "Durak sırası",
      "story.order_district": "İlçe, sonra batıdan doğuya",
      "story.order_phasing": "Etaplama sırası",
      "story.phasing_wait": "Etaplama sırası için Etaplama aracında bu portföyü açın; sıra yayınlandığında seçilebilir.",
      "story.phasing_ok": "Etaplama sırası alındı ({n} aday).",
      "story.stop_s": "Durak süresi",
      "story.sec": "{n} sn",
      "story.speed": "Hız",
      "story.buildings": "3B bina yüksekliklerini göster",
      "story.build": "Turu hazırla",
      "story.play": "Oynat",
      "story.pause": "Duraklat",
      "story.prev": "Önceki durak",
      "story.next": "Sonraki durak",
      "story.end": "Turu kapat",
      "story.record": "Video kaydet",
      "story.recording": "Kayıt sürüyor… durdurmak için tıklayın",
      "story.rec_saved": "Video indirildi: {name}",
      "story.rec_failed": "Video kaydı başlatılamadı: {msg}",
      "story.rec_note": "Video, harita tuvalinden alınır; açıklama kartı her kareye çizilir.",
      "story.present": "Sunum modu",
      "story.settings": "Tur ayarları",
      "story.loading": "Portföy yükleniyor…",
      "story.cards_loading": "Aday kartları tamamlanıyor ({done}/{n})…",
      "story.no_geom": "{n} adayın geometrisi yok; turda atlandı.",
      "story.stops": "Duraklar",
      "story.overview": "Genel görünüm",
      "story.closing": "Kapanış: tüm portföy",
      "story.overview_text": "{label} · {n} müdahale. Tur, müdahaleleri {order} gezer.",
      "story.closing_text": "Turun sonu. Haritada portföyün {n} müdahalesi birlikte görünüyor.",
      "story.order_text_district": "ilçe ilçe, batıdan doğuya",
      "story.order_text_phasing": "etaplama sırasıyla",
      "story.manual_title": "Aday listesi",
      "story.kind.create": "Oluştur",
      "story.kind.upgrade": "İyileştir",
      "story.kind.protect": "Koru",
      "story.kind.connect": "Bağla",
      "story.kind.other": "Müdahale",
      "story.f.place": "Konum",
      "story.f.area": "Alan",
      "story.f.freq": "Cephede seçim sıklığı",
      "story.f.new10": "Tek başına 10 dk içinde yeni erişen",
      "story.persons": "{n} kişi",
      "story.freq_val": "%{p} ({k}/{n} çözüm)",
      "story.freq_pct": "%{p}",
      "story.s.base": "{place} içinde yer alan {area} büyüklüğünde bir {kind} müdahalesi.",
      "story.s.base_noarea": "{place} içinde yer alan bir {kind} müdahalesi.",
      "story.s.freq": "Bu aday, koşunun Pareto cephesindeki çözümlerin %{p} kadarında yer alıyor.",
      "story.s.new10": "Tek başına ele alındığında yaklaşık {n} kişi 10 dakikalık yürüyüşle ilk kez bir parka erişiyor.",
      "story.place_unknown": "konumu kayıtlı olmayan bir alan",
      "story.kind_lc.create": "oluşturma",
      "story.kind_lc.upgrade": "iyileştirme",
      "story.kind_lc.protect": "koruma",
      "story.kind_lc.connect": "bağlantı",
      "story.kind_lc.other": "park",
      "story.counter": "{i} / {n}",
      "story.dot": "{n}. durak: {id}",
      "story.note": "Tur yayımlanmış koşu alanlarını okur; yeni hesap yapmaz ve hiçbir müdahaleyi ötekilerin önüne koymaz. Yeni erişen nüfus, aday tek başına eklendiğinde gündelik (N0) ya da afet (N1) ağında 10 dakikada parka ilk kez erişen kişi sayısıdır ve keşifsel bir ölçüdür.",
      "story.keys": "Kısayollar: Boşluk oynat/duraklat, ← → durak, Esc kapat.",
      "story.need_map": "Harita henüz hazır değil.",
      "story.empty": "Turu hazırlamak için bir portföy seçin ya da aday listesi girin.",
      "story.exploratory": "Keşifsel"
    },
    en: {
      "story.title": "Story Map",
      "story.subtitle": "3D camera tour through portfolio interventions, caption cards and video capture",
      "story.source": "Source",
      "story.src_portfolio": "Published portfolio",
      "story.src_manual": "Candidate list",
      "story.run": "Published run",
      "story.run_none": "No published run",
      "story.sol": "Portfolio (solution)",
      "story.sol_opt": "{id} · {n} interventions ({nc} create, {nu} upgrade)",
      "story.sol_empty": "This run has no solution with interventions.",
      "story.manual_label": "Candidate ids (separate with commas, spaces or lines)",
      "story.manual_ph": "CRE00702, UPG00031 …",
      "story.manual_bad": "No valid candidate id found.",
      "story.manual_cap": "At most {n} candidates are used; the rest were skipped.",
      "story.order": "Stop order",
      "story.order_district": "District, then west to east",
      "story.order_phasing": "Phasing order",
      "story.phasing_wait": "For the phasing order, open this portfolio in the Phasing tool; the order becomes selectable once it is published.",
      "story.phasing_ok": "Phasing order received ({n} candidates).",
      "story.stop_s": "Stop duration",
      "story.sec": "{n} s",
      "story.speed": "Speed",
      "story.buildings": "Show 3D building heights",
      "story.build": "Prepare tour",
      "story.play": "Play",
      "story.pause": "Pause",
      "story.prev": "Previous stop",
      "story.next": "Next stop",
      "story.end": "Close tour",
      "story.record": "Record video",
      "story.recording": "Recording… click to stop",
      "story.rec_saved": "Video downloaded: {name}",
      "story.rec_failed": "Video capture could not start: {msg}",
      "story.rec_note": "The video is taken from the map canvas; the caption card is drawn into every frame.",
      "story.present": "Presentation mode",
      "story.settings": "Tour settings",
      "story.loading": "Loading portfolio…",
      "story.cards_loading": "Completing candidate cards ({done}/{n})…",
      "story.no_geom": "{n} candidates have no geometry; skipped in the tour.",
      "story.stops": "Stops",
      "story.overview": "Overview",
      "story.closing": "Closing: whole portfolio",
      "story.overview_text": "{label} · {n} interventions. The tour visits them {order}.",
      "story.closing_text": "End of the tour. The map shows all {n} interventions of the portfolio together.",
      "story.order_text_district": "district by district, west to east",
      "story.order_text_phasing": "in phasing order",
      "story.manual_title": "Candidate list",
      "story.kind.create": "Create",
      "story.kind.upgrade": "Upgrade",
      "story.kind.protect": "Protect",
      "story.kind.connect": "Connect",
      "story.kind.other": "Intervention",
      "story.f.place": "Location",
      "story.f.area": "Area",
      "story.f.freq": "Selection frequency on the front",
      "story.f.new10": "Newly reached within 10 min (alone)",
      "story.persons": "{n} people",
      "story.freq_val": "{p}% ({k}/{n} solutions)",
      "story.freq_pct": "{p}%",
      "story.s.base": "A {kind} intervention of {area} in {place}.",
      "story.s.base_noarea": "A {kind} intervention in {place}.",
      "story.s.freq": "This candidate appears in {p}% of the solutions on the run's Pareto front.",
      "story.s.new10": "Taken alone, about {n} people reach a park within a 10-minute walk for the first time.",
      "story.place_unknown": "an area without a recorded location",
      "story.kind_lc.create": "park creation",
      "story.kind_lc.upgrade": "park upgrade",
      "story.kind_lc.protect": "protection",
      "story.kind_lc.connect": "connection",
      "story.kind_lc.other": "park",
      "story.counter": "{i} / {n}",
      "story.dot": "Stop {n}: {id}",
      "story.note": "The tour reads published run fields; it computes nothing new and places no intervention ahead of the others. Newly reached population is the number of people who first reach a park within 10 minutes on the daily (N0) or emergency (N1) network when the candidate is added alone; it is an exploratory measure.",
      "story.keys": "Shortcuts: Space play/pause, ← → stops, Esc close.",
      "story.need_map": "The map is not ready yet.",
      "story.empty": "Pick a portfolio or enter a candidate list to prepare the tour.",
      "story.exploratory": "Exploratory"
    }
  });

  /* ------------------------------------------------------------------ state */
  const S = {
    source: "portfolio", runs: null, runId: "", front: null, frontFor: "", solId: "", manualText: "",
    order: "district", phasing: null, stopSec: 6, speed: 1, buildings: true,
    loading: false, error: null, info: [],
    tour: null,            // {label, file, ids, steps:[{kind, id?, feature?, row?}], fc, bounds}
    idx: 0, playing: false, token: 0, arrived: -1,
    saved: null,           // camera + 3D state before the tour
    pulse: 0, rec: null, cardsDone: 0, cardsN: 0, presentByStory: false
  };
  let panelApi = null, overlay = null;

  const kindKey = k => (["create", "upgrade", "protect", "connect"].includes(k) ? k : "other");
  const kindOf = id => { const p = String(id).slice(0, 3).toUpperCase(); return p === "CRE" || p === "CRN" ? "create" : p === "UPG" ? "upgrade" : p === "PRO" ? "protect" : p === "CON" ? "connect" : "other"; };
  const modeOfRun = runId => (/afet|emerg/i.test(String(runId || "")) ? "emergency" : "daily");
  const nf = (v, d = 0) => (finite(v) ? v.toLocaleString(P.locale(), { maximumFractionDigits: d }) : null);

  /* ------------------------------------------------------------------ data */
  async function loadRuns() {
    if (S.runs) return;
    try {
      const data = await ext.api("/api/v1/final-runs");
      S.runs = (data.runs || []).filter(r => !r.load_error);
      if (!S.runId && S.runs.length) S.runId = (S.runs.find(r => !r.superseded) || S.runs[0]).run_id;
    } catch (e) { S.runs = []; S.error = e.message; }
  }
  async function loadFront() {
    if (!S.runId) { S.front = null; return; }
    if (S.frontFor === S.runId && S.front) return;
    S.frontFor = S.runId; S.front = null; render();
    try {
      S.front = await ext.api(`/api/v1/final-runs/${encodeURIComponent(S.runId)}/front`);
      const sols = solutions();
      if (!sols.some(s => s.id === S.solId)) {
        const mid = sols.find(s => s.ids.length >= 5 && s.ids.length <= 30) || sols[0];
        S.solId = mid ? mid.id : "";
      }
    } catch (e) { S.error = e.message; }
    render();
  }
  const runTitle = id => { const r = (S.runs || []).find(x => x.run_id === id); return r && r.title ? `${r.title} · ${String(id).slice(0, 15)}` : String(id || ""); };
  const solutions = () => ((S.front && S.front.solutions) || []).filter(s => (s.ids || []).length > 0);
  function frontFrequency(id) {
    if (!S.front) return null;
    const sols = S.front.solutions || [];
    const k = sols.reduce((acc, s) => acc + ((s.ids || []).includes(id) ? 1 : 0), 0);
    return sols.length ? { share: k / sols.length, k, n: sols.length } : null;
  }
  function parseManual(text) {
    const ids = [...new Set(String(text || "").split(/[\s,;]+/).map(s => s.trim().toUpperCase()).filter(s => /^[A-Z]{2,4}\d{2,7}$/.test(s)))];
    return ids;
  }

  /** Candidate card from the sites tool (mahalle, newly reached population); null when unavailable. */
  async function card(id, runId) {
    const q = new URLSearchParams({ mode: modeOfRun(runId) }); if (runId) q.set("run_id", runId);
    try { return await ext.api(`/api/v1/ext/sites/candidates/${encodeURIComponent(id)}?${q}`); } catch (_) { return null; }
  }
  async function pool(tasks, n, onDone) {
    const queue = tasks.slice(); const workers = Array.from({ length: Math.min(n, queue.length) }, async () => {
      while (queue.length) { const job = queue.shift(); await job(); onDone && onDone(); }
    });
    await Promise.all(workers);
  }

  function rowFromCard(c, id) {
    return { id, kind: c ? c.type : kindOf(id), ilce: c ? c.ilce : null, mahalle: c ? c.mahalle || mahalleFromUnit(c.unit_id) : null,
      area_m2: c ? c.area_m2 : null, new10: c ? (modeOfRun(S.runId) === "emergency" ? c.new10_emergency : c.new10_daily) : null,
      lon: c ? c.lon : null, lat: c ? c.lat : null };
  }
  const mahalleFromUnit = u => (typeof u === "string" && u.includes("|") ? u.split("|").slice(1).join(" ") : null);

  async function buildTour() {
    if (S.loading) return;
    S.error = null; S.info = []; S.loading = true; render();
    try {
      let rows = [], features = [], label = "", file = "";
      const token = ++S.token;
      if (S.source === "portfolio") {
        if (!S.runId || !S.solId) throw new Error(t("story.empty"));
        const pf = await ext.api(`/api/v1/final-runs/${encodeURIComponent(S.runId)}/portfolios/${encodeURIComponent(S.solId)}`);
        const geo = new Map(((pf.sites && pf.sites.features) || []).map(f => [f.properties.candidate_id, f.geometry]));
        rows = (pf.interventions || []).map(r => ({ id: r.candidate_id, kind: r.kind || kindOf(r.candidate_id), ilce: r.ilce, mahalle: mahalleFromUnit(r.unit_id),
          area_m2: r.area_m2, freq: finite(r.frequency) ? r.frequency : null, new10: null, geometry: geo.get(r.candidate_id) || null }));
        label = `${S.solId}`; file = `story_${S.runId}_${S.solId}`;
      } else {
        let ids = parseManual(S.manualText);
        if (!ids.length) throw new Error(t("story.manual_bad"));
        if (ids.length > MAX_IDS) { S.info.push(t("story.manual_cap", { n: MAX_IDS })); ids = ids.slice(0, MAX_IDS); }
        const cards = await Promise.all(ids.map(id => card(id, S.runId)));
        rows = ids.map((id, i) => ({ ...rowFromCard(cards[i], id), _card: cards[i], geometry: cards[i] && cards[i].geometry || null,
          freq: cards[i] && cards[i].frequency && finite(cards[i].frequency.frequency) ? cards[i].frequency.frequency : null }));
        label = t("story.manual_title"); file = `story_manual_${ids.length}`;
      }
      if (token !== S.token) return;
      rows.forEach(r => {
        const b = bbox(r.geometry); r.bbox = b;
        if (b) { if (!finite(r.lon)) r.lon = (b[0] + b[2]) / 2; if (!finite(r.lat)) r.lat = (b[1] + b[3]) / 2; }
        const ff = frontFrequency(r.id); r.freqK = ff ? ff.k : null; r.freqN = ff ? ff.n : null; if (r.freq === null && ff) r.freq = ff.share;
      });
      const noGeom = rows.filter(r => !r.bbox);
      if (noGeom.length) S.info.push(t("story.no_geom", { n: noGeom.length }));
      rows = rows.filter(r => r.bbox);
      if (!rows.length) throw new Error(t("story.manual_bad"));
      const fc = { type: "FeatureCollection", features: rows.map(r => ({ type: "Feature", geometry: r.geometry, properties: { candidate_id: r.id, kind: kindKey(r.kind) } })) };
      const all = rows.map(r => r.bbox);
      const bounds = [[Math.min(...all.map(b => b[0])), Math.min(...all.map(b => b[1]))], [Math.max(...all.map(b => b[2])), Math.max(...all.map(b => b[3]))]];
      S.tour = { label, file, rows, fc, bounds, source: S.source, runId: S.runId, solId: S.solId, steps: [] };
      applyOrder();
      startSession();
      S.loading = false; render();
      if (S.source === "portfolio") fillCards(token);
    } catch (e) {
      S.loading = false; S.error = e.message; render();
    }
  }

  /** Mahalle names and newly reached population come from the sites tool's candidate card; filled in the background. */
  async function fillCards(token) {
    const tour = S.tour; if (!tour) return;
    S.cardsDone = 0; S.cardsN = tour.rows.length; render();
    await pool(tour.rows.map(r => async () => {
      if (token !== S.token && S.tour !== tour) return;
      const c = await card(r.id, tour.runId);
      if (c) {
        r.mahalle = c.mahalle || r.mahalle || mahalleFromUnit(c.unit_id);
        const v = modeOfRun(tour.runId) === "emergency" ? c.new10_emergency : c.new10_daily; r.new10 = finite(v) ? v : null;
        if (!r.ilce) r.ilce = c.ilce;
      }
    }), 4, () => { S.cardsDone++; if (S.tour === tour) { renderProgress(); if (stepRow(S.idx)) renderCaption(); } });
    if (S.tour === tour) { S.cardsN = 0; render(); renderCaption(); }
  }

  function applyOrder() {
    const tour = S.tour; if (!tour) return;
    const usePhasing = S.order === "phasing" && phasingUsable();
    const ordered = orderStops(tour.rows, usePhasing ? { mode: "phasing", order: S.phasing.ids } : { mode: "district" });
    tour.orderUsed = usePhasing ? "phasing" : "district";
    tour.steps = [{ kind: "overview" }, ...ordered.map(r => ({ kind: "stop", row: r })), { kind: "closing" }];
  }
  function phasingUsable() {
    if (!S.phasing || !S.phasing.ids.length) return false;
    const ids = S.tour ? S.tour.rows.map(r => r.id) : (S.source === "portfolio" ? ((solutions().find(s => s.id === S.solId) || {}).ids || []) : parseManual(S.manualText));
    if (S.phasing.solution_id && S.source === "portfolio" && (S.phasing.solution_id !== S.solId || (S.phasing.run_id && S.phasing.run_id !== S.runId))) return false;
    return ids.some(id => S.phasing.ids.includes(id));
  }
  const stepRow = i => (S.tour && S.tour.steps[i] && S.tour.steps[i].row) || null;

  /* ------------------------------------------------------------------ session / map */
  function buildingInputs() {
    return { tool: document.getElementById("tool3dBuildings"), layer: document.querySelector('#layerList input[data-layer-id="binalar_ibb"]') };
  }
  function setChecked(input, on) { if (input && input.checked !== on) { input.checked = on; input.dispatchEvent(new Event("change", { bubbles: true })); } }

  function startSession() {
    const m = ext.getMap(); if (!m) throw new Error(t("story.need_map"));
    if (!S.saved) {
      const b = buildingInputs();
      S.saved = { center: m.getCenter().toArray(), zoom: m.getZoom(), pitch: m.getPitch(), bearing: m.getBearing(),
        tool3d: b.tool ? b.tool.checked : null, layer: b.layer ? b.layer.checked : null };
    }
    apply3D();
    drawLayers();
    S.idx = 0; S.arrived = -1; stopPlayback();
    ensureOverlay(); overlay.hidden = false;
    // keep the map free for the tour: tuck the panel away on narrow screens, collapse it to its header otherwise
    if (panelApi) panelApi.el.classList.add(window.matchMedia && window.matchMedia("(max-width: 720px)").matches ? "story-tucked" : "ext-min");
    renderOverlay();
    goTo(0, false);
  }
  function apply3D() {
    const b = buildingInputs();
    if (!S.saved) return;
    if (S.buildings) setChecked(b.tool, true);
    else if (S.saved.tool3d === false) setChecked(b.tool, false);
  }
  function restore3D() {
    if (!S.saved) return;
    const b = buildingInputs();
    if (S.saved.tool3d !== null) setChecked(b.tool, S.saved.tool3d);
    if (S.saved.layer !== null) setChecked(buildingInputs().layer, S.saved.layer);
  }

  function drawLayers() {
    const m = ext.getMap(); if (!m || !S.tour) return;
    ext.removeByPrefix(SRC);
    ext.setGeoJSON(`${SRC}-src`, S.tour.fc);
    const color = ["match", ["get", "kind"], "create", KIND_COLORS.create, "upgrade", KIND_COLORS.upgrade, "protect", KIND_COLORS.protect, "connect", KIND_COLORS.connect, "#7a8b99"];
    const isPoly = ["==", ["geometry-type"], "Polygon"];
    ext.addLayerOnce({ id: `${SRC}-fill`, type: "fill", source: `${SRC}-src`, filter: ["any", isPoly, ["==", ["geometry-type"], "MultiPolygon"]], paint: { "fill-color": color, "fill-opacity": 0.28 } });
    ext.addLayerOnce({ id: `${SRC}-line`, type: "line", source: `${SRC}-src`, filter: ["!=", ["geometry-type"], "Point"], paint: { "line-color": color, "line-width": 1.6, "line-opacity": 0.9 } });
    ext.addLayerOnce({ id: `${SRC}-pt`, type: "circle", source: `${SRC}-src`, filter: ["==", ["geometry-type"], "Point"], paint: { "circle-radius": 6, "circle-color": color, "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } });
    ext.addLayerOnce({ id: `${SRC}-active-halo`, type: "line", source: `${SRC}-src`, filter: ["==", ["get", "candidate_id"], ""], layout: { "line-join": "round" }, paint: { "line-color": "#ffffff", "line-width": 7, "line-opacity": 0.85, "line-blur": 1 } });
    ext.addLayerOnce({ id: `${SRC}-active`, type: "line", source: `${SRC}-src`, filter: ["==", ["get", "candidate_id"], ""], layout: { "line-join": "round" }, paint: { "line-color": color, "line-width": 3.5 } });
    ext.addLayerOnce({ id: `${SRC}-active-pt`, type: "circle", source: `${SRC}-src`, filter: ["all", ["==", ["geometry-type"], "Point"], ["==", ["get", "candidate_id"], ""]], paint: { "circle-radius": 11, "circle-color": "rgba(0,0,0,0)", "circle-stroke-color": color, "circle-stroke-width": 3 } });
    startPulse();
  }
  function setActive(id) {
    const m = ext.getMap(); if (!m) return;
    const f = ["==", ["get", "candidate_id"], id || ""];
    [`${SRC}-active-halo`, `${SRC}-active`].forEach(l => m.getLayer(l) && m.setFilter(l, f));
    if (m.getLayer(`${SRC}-active-pt`)) m.setFilter(`${SRC}-active-pt`, ["all", ["==", ["geometry-type"], "Point"], f]);
  }
  function startPulse() {
    cancelAnimationFrame(S.pulse); S.pulse = 0;
    if (reduced()) return;
    let last = 0;
    const tick = now => {
      const m = ext.getMap();
      if (!S.tour || !m || !m.getLayer(`${SRC}-active`)) { S.pulse = 0; return; }
      if (now - last > 60) {
        last = now; const k = (Math.sin(now / 320) + 1) / 2;
        m.setPaintProperty(`${SRC}-active`, "line-width", 2.5 + 3 * k);
        m.setPaintProperty(`${SRC}-active-halo`, "line-width", 6 + 7 * k);
        m.setPaintProperty(`${SRC}-active-halo`, "line-opacity", 0.35 + 0.5 * (1 - k));
        if (m.getLayer(`${SRC}-active-pt`)) m.setPaintProperty(`${SRC}-active-pt`, "circle-radius", 9 + 6 * k);
      }
      S.pulse = requestAnimationFrame(tick);
    };
    S.pulse = requestAnimationFrame(tick);
  }

  function padding(m) {
    const c = m.getContainer(), w = c.clientWidth, h = c.clientHeight, narrow = w < 720;
    const p = { top: 50, right: 50, bottom: narrow ? Math.min(230, h * 0.42) : 120, left: narrow ? 30 : Math.min(380, w * 0.34) };
    if (p.left + p.right > w - 80) { p.left = 20; p.right = 20; }
    if (p.top + p.bottom > h - 80) { p.top = 20; p.bottom = Math.max(20, h - 120); }
    return p;
  }
  function cameraFor(step) {
    const m = ext.getMap(); if (!m || !S.tour) return null;
    if (step.kind !== "stop") {
      const cam = m.cameraForBounds(S.tour.bounds, { padding: padding(m), bearing: 0 }) || {};
      return { center: cam.center || m.getCenter(), zoom: Math.min(15, cam.zoom ?? 12), pitch: 0, bearing: 0 };
    }
    const b = step.row.bbox, pad = padding(m);
    const cam = m.cameraForBounds([[b[0], b[1]], [b[2], b[3]]], { padding: { top: pad.top + 40, bottom: pad.bottom + 40, left: pad.left + 40, right: pad.right + 40 }, bearing: m.getBearing() }) || {};
    const zoom = Math.max(15.3, Math.min(17.3, (cam.zoom ?? 16) - 0.3));
    return { center: [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2], zoom, pitch: 58, bearing: m.getBearing() - 12, offset: [narrowOffsetX(m), narrowOffsetY(m)] };
  }
  /** Screen offset that puts the stop in the part of the map not covered by the caption card and the control bar. */
  function freeOffset(m) {
    const c = m.getContainer(), cr = c.getBoundingClientRect(), w = cr.width, h = cr.height;
    const cap = overlay && !overlay.hidden ? overlay.querySelector(".story-caption").getBoundingClientRect() : null;
    const bar = overlay && !overlay.hidden ? overlay.querySelector(".story-bar").getBoundingClientRect() : null;
    if (!cap || !cap.width) return [0, -30];
    if (w >= 720) return [Math.round((cap.right - cr.left) / 2), bar ? -Math.round((cr.bottom - bar.top) / 3) : 0];
    const freeBottom = Math.max(80, cap.top - cr.top);
    return [0, Math.round(freeBottom / 2 + 24 - h / 2)];
  }
  const narrowOffsetX = m => freeOffset(m)[0];
  const narrowOffsetY = m => freeOffset(m)[1];

  /** Moves the camera to a step; resolves when the move ends (or is cancelled by a newer token). */
  function moveTo(i, token, animate) {
    return new Promise(resolve => {
      const m = ext.getMap(), step = S.tour && S.tour.steps[i];
      if (!m || !step) { resolve(); return; }
      const cam = cameraFor(step); if (!cam) { resolve(); return; }
      if (!animate || reduced()) { m.jumpTo(cam); S.arrived = i; resolve(); return; }
      const duration = Math.round(4200 / S.speed);
      let done = false;
      const finish = () => { if (done) return; done = true; m.off("moveend", onEnd); clearTimeout(timer); if (token === S.token) S.arrived = i; resolve(); };
      const onEnd = () => finish();
      const timer = setTimeout(finish, duration + 1500);
      m.on("moveend", onEnd);
      m.flyTo({ ...cam, duration, curve: 1.5, essential: true });
    });
  }
  /** Stays on a step for the stop duration with a slow bearing rotation; resolves early when the token changes. */
  function dwell(i, token) {
    return new Promise(resolve => {
      const m = ext.getMap(), step = S.tour && S.tour.steps[i];
      const ms = Math.round((step && step.kind !== "stop" ? Math.max(3, S.stopSec * 0.6) : S.stopSec) * 1000 / S.speed);
      if (m && step && step.kind === "stop" && !reduced()) m.easeTo({ bearing: m.getBearing() + 4 * S.stopSec, duration: ms, easing: x => x, essential: true });
      const start = performance.now();
      const tick = () => {
        if (token !== S.token) { resolve(false); return; }
        if (performance.now() - start >= ms) { resolve(true); return; }
        setTimeout(tick, 100);
      };
      tick();
    });
  }

  async function playFrom(i) {
    if (!S.tour) return;
    const token = ++S.token; S.playing = true; renderControls();
    for (let k = i; k < S.tour.steps.length; k++) {
      showStep(k);
      if (S.arrived !== k) await moveTo(k, token, true);
      if (token !== S.token) return;
      const ok = await dwell(k, token);
      if (!ok || token !== S.token) return;
    }
    S.playing = false;
    if (S.rec) stopRecording();
    renderControls(); render();
  }
  function stopPlayback() {
    S.token++; S.playing = false;
    const m = ext.getMap(); if (m && m.isMoving && m.isMoving()) m.stop();
    renderControls();
  }
  function togglePlay() {
    if (!S.tour) return;
    if (S.playing) { stopPlayback(); return; }
    playFrom(S.idx >= S.tour.steps.length - 1 ? 0 : S.idx);
  }
  function goTo(i, keepPlaying = S.playing) {
    if (!S.tour) return;
    i = Math.max(0, Math.min(S.tour.steps.length - 1, i));
    stopPlayback();
    if (keepPlaying) { S.arrived = -1; playFrom(i); return; }
    showStep(i);
    moveTo(i, S.token, true);
  }
  function showStep(i) {
    S.idx = i; S.arrived = S.arrived === i ? i : -1;
    const row = stepRow(i);
    setActive(row ? row.id : "");
    renderCaption(); renderProgress();
    const list = panelApi && panelApi.body.querySelector(".story-stops");
    if (list) list.querySelectorAll("li").forEach((li, k) => li.classList.toggle("on", k === i));
  }

  function endTour({ restoreCamera = true } = {}) {
    stopPlayback();
    if (S.rec) stopRecording();
    cancelAnimationFrame(S.pulse); S.pulse = 0;
    ext.removeByPrefix(SRC);
    if (overlay) overlay.hidden = true;
    if (panelApi) panelApi.el.classList.remove("story-tucked");
    if (S.presentByStory) setPresent(false);
    const m = ext.getMap();
    if (S.saved) {
      restore3D();
      if (m && restoreCamera) { const s = S.saved; if (reduced()) m.jumpTo(s); else m.easeTo({ center: s.center, zoom: s.zoom, pitch: s.pitch, bearing: s.bearing, duration: 900 }); }
    }
    S.saved = null; S.tour = null; S.idx = 0; S.arrived = -1;
    render();
  }

  /* ------------------------------------------------------------------ presentation */
  const presentOn = () => document.documentElement.classList.contains("webgis-present") || document.documentElement.classList.contains("story-present");
  function setPresent(on) {
    if (P.webgis && typeof P.webgis.setPresent === "function") P.webgis.setPresent(on);
    else { document.documentElement.classList.toggle("story-present", !!on); requestAnimationFrame(() => { const m = ext.getMap(); m && m.resize(); }); }
    S.presentByStory = !!on;
    renderControls();
    // the map area changed size: re-frame the current step once the layout has settled (paused tours only)
    setTimeout(() => { if (S.tour && !S.playing) moveTo(S.idx, S.token, true); }, 300);
  }

  /* ------------------------------------------------------------------ recording */
  const recMime = () => {
    if (typeof window.MediaRecorder === "undefined" || !window.HTMLCanvasElement || !HTMLCanvasElement.prototype.captureStream) return null;
    return ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"].find(x => { try { return MediaRecorder.isTypeSupported(x); } catch (_) { return false; } }) || null;
  };
  function startRecording() {
    const m = ext.getMap(), mime = recMime();
    if (!m || !mime || !S.tour) return;
    try {
      const src = m.getCanvas();
      const scale = Math.min(1, 1280 / src.width);
      const W = Math.round(src.width * scale / 2) * 2, H = Math.round(src.height * scale / 2) * 2;
      const frame = document.createElement("canvas"); frame.width = W; frame.height = H;
      const out = document.createElement("canvas"); out.width = W; out.height = H;
      const fctx = frame.getContext("2d"), octx = out.getContext("2d");
      // The map canvas has no preserved drawing buffer: copy it inside the render event, while the frame is still valid.
      const grab = () => { try { fctx.drawImage(src, 0, 0, W, H); } catch (_) { /* context lost */ } };
      m.on("render", grab); m.triggerRepaint();
      const stream = out.captureStream(30);
      const chunks = [];
      const rec = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: 6e6 });
      rec.ondataavailable = e => { if (e.data && e.data.size) chunks.push(e.data); };
      const name = `${(S.tour.file || "story").replace(/[^\w.-]+/g, "_")}.webm`;
      rec.onstop = () => { const blob = new Blob(chunks, { type: "video/webm" }); if (blob.size) { ext.download(name, blob, "video/webm"); ext.toast(t("story.rec_saved", { name })); } };
      let raf = 0;
      const compose = () => { octx.drawImage(frame, 0, 0); drawCaptionOnCanvas(octx, W, H, scale); raf = requestAnimationFrame(compose); };
      compose();
      rec.start(1000);
      S.rec = { rec, stop: () => { cancelAnimationFrame(raf); m.off("render", grab); try { rec.state !== "inactive" && rec.stop(); } catch (_) { /* already stopped */ } stream.getTracks().forEach(x => x.stop()); } };
      renderControls();
      stopPlayback(); S.arrived = -1; S.idx = 0; playFrom(0);
    } catch (e) {
      S.rec = null; ext.toast(t("story.rec_failed", { msg: e.message }));
    }
  }
  function stopRecording() { const r = S.rec; S.rec = null; if (r) r.stop(); renderControls(); }

  function wrap(ctx, text, maxW) {
    const words = String(text).split(/\s+/), lines = []; let line = "";
    words.forEach(w => { const test = line ? `${line} ${w}` : w; if (ctx.measureText(test).width > maxW && line) { lines.push(line); line = w; } else line = test; });
    if (line) lines.push(line);
    return lines;
  }
  function drawCaptionOnCanvas(ctx, W, H, scale) {
    const cap = captionData(); if (!cap) return;
    const dark = ext.isDark(), u = Math.max(0.95, Math.min(1.6, W / 1100));
    const pad = 14 * u, boxW = Math.min(W - 2 * pad, 460 * u), x = pad;
    ctx.save();
    ctx.font = `600 ${12 * u}px "DM Sans", system-ui, sans-serif`;
    const body = wrap(ctx, cap.sentence, boxW - 2 * pad);
    ctx.font = `${12 * u}px "DM Sans", system-ui, sans-serif`;
    const facts = cap.facts.map(f => `${f.label}: ${f.value}`);
    const lineH = 17 * u, h = pad * 2 + 22 * u + (cap.sub ? lineH : 0) + facts.length * lineH + 6 * u + body.length * lineH;
    const y = H - h - pad;
    ctx.fillStyle = dark ? "rgba(28,26,24,0.88)" : "rgba(251,248,242,0.92)";
    ctx.strokeStyle = dark ? "rgba(255,255,255,0.18)" : "rgba(0,0,0,0.14)";
    ctx.beginPath(); if (ctx.roundRect) ctx.roundRect(x, y, boxW, h, 12 * u); else ctx.rect(x, y, boxW, h); ctx.fill(); ctx.stroke();
    ctx.fillStyle = cap.color; ctx.fillRect(x, y + 12 * u, 4 * u, 22 * u);
    let cy = y + pad + 16 * u;
    ctx.fillStyle = dark ? "#ece6da" : "#2b2622";
    ctx.font = `700 ${16 * u}px "DM Sans", system-ui, sans-serif`; ctx.fillText(cap.title, x + pad, cy);
    if (cap.chip) { const tw = ctx.measureText(cap.title).width; ctx.font = `600 ${11 * u}px "DM Sans", system-ui, sans-serif`; ctx.fillStyle = cap.color; ctx.fillText(cap.chip, x + pad + tw + 10 * u, cy); }
    cy += 6 * u;
    ctx.fillStyle = dark ? "#a99f90" : "#6d6257"; ctx.font = `${12 * u}px "DM Sans", system-ui, sans-serif`;
    if (cap.sub) { cy += lineH; ctx.fillText(cap.sub, x + pad, cy); }
    facts.forEach(f => { cy += lineH; ctx.fillText(f, x + pad, cy); });
    cy += 6 * u;
    ctx.fillStyle = dark ? "#ece6da" : "#2b2622"; ctx.font = `600 ${12 * u}px "DM Sans", system-ui, sans-serif`;
    body.forEach(l => { cy += lineH; ctx.fillText(l, x + pad, cy); });
    // run label, top-left
    ctx.font = `600 ${11 * u}px "DM Sans", system-ui, sans-serif`;
    const tag = `PARETİZ · ${S.tour.label}${S.tour.runId && S.tour.source === "portfolio" ? " · " + S.tour.runId : ""} · ${t("story.exploratory")}`;
    const tw = Math.min(W - 2 * pad, ctx.measureText(tag).width + 16 * u);
    ctx.fillStyle = dark ? "rgba(28,26,24,0.8)" : "rgba(251,248,242,0.85)"; ctx.fillRect(pad, pad, tw, 22 * u);
    ctx.fillStyle = dark ? "#ece6da" : "#2b2622"; ctx.fillText(tag, pad + 8 * u, pad + 15 * u, tw - 16 * u);
    ctx.restore();
  }

  /* ------------------------------------------------------------------ caption content */
  function captionData() {
    if (!S.tour) return null;
    const step = S.tour.steps[S.idx]; if (!step) return null;
    const n = S.tour.rows.length;
    if (step.kind !== "stop") {
      const label = S.tour.source === "portfolio" ? `${t("story.sol")}: ${S.tour.label}` : S.tour.label;
      const sentence = step.kind === "overview"
        ? t("story.overview_text", { label, n, order: t(S.tour.orderUsed === "phasing" ? "story.order_text_phasing" : "story.order_text_district") })
        : t("story.closing_text", { n });
      const nc = S.tour.rows.filter(r => kindKey(r.kind) === "create").length, nu = S.tour.rows.filter(r => kindKey(r.kind) === "upgrade").length;
      return { title: t(step.kind === "overview" ? "story.overview" : "story.closing"), chip: "", color: "#5b7fb8",
        sub: S.tour.source === "portfolio" ? runTitle(S.tour.runId) : "", facts: [{ label: t("story.kind.create"), value: String(nc) }, { label: t("story.kind.upgrade"), value: String(nu) }], sentence };
    }
    const r = step.row, k = kindKey(r.kind);
    const place = ext.placeName(r.ilce, r.mahalle);
    const area = finite(r.area_m2) ? `${nf(r.area_m2, 0)} m²` : null;
    const pct = finite(r.freq) ? nf(r.freq * 100, r.freq < 0.1 ? 1 : 0) : null;
    const freqVal = pct === null ? null : (finite(r.freqK) && finite(r.freqN) ? t("story.freq_val", { p: pct, k: r.freqK, n: r.freqN }) : t("story.freq_pct", { p: pct }));
    const new10 = finite(r.new10) ? t("story.persons", { n: nf(r.new10, 0) }) : null;
    const nd = t("ext.no_data");
    const parts = [t(area ? "story.s.base" : "story.s.base_noarea", { place: place || t("story.place_unknown"), area: area || "", kind: t(`story.kind_lc.${k}`) })];
    if (pct !== null) parts.push(t("story.s.freq", { p: pct }));
    if (finite(r.new10) && r.new10 > 0) parts.push(t("story.s.new10", { n: nf(r.new10, 0) }));
    return {
      title: r.id, chip: t(`story.kind.${k}`), color: KIND_COLORS[k] || "#7a8b99", sub: place || nd,
      facts: [{ label: t("story.f.area"), value: area || nd }, { label: t("story.f.freq"), value: freqVal || nd }, { label: t("story.f.new10"), value: new10 || nd }],
      sentence: parts.join(" ")
    };
  }

  /* ------------------------------------------------------------------ overlay (caption + controls) */
  function ensureOverlay() {
    if (overlay) return;
    overlay = document.createElement("div");
    overlay.className = "story-overlay"; overlay.hidden = true;
    overlay.innerHTML = `<article class="story-caption" aria-live="polite"></article><div class="story-bar" role="toolbar"></div>`;
    (document.getElementById("scene") || document.body).appendChild(overlay);
    overlay.addEventListener("click", ev => {
      const b = ev.target.closest("[data-sact]"); if (!b) return;
      const a = b.dataset.sact;
      if (a === "play") togglePlay();
      else if (a === "prev") goTo(S.idx - 1);
      else if (a === "next") goTo(S.idx + 1);
      else if (a === "dot") goTo(+b.dataset.i);
      else if (a === "speed") { const sp = [0.5, 1, 2]; S.speed = sp[(sp.indexOf(S.speed) + 1) % sp.length]; renderControls(); render(); }
      else if (a === "rec") { if (S.rec) stopRecording(); else startRecording(); }
      else if (a === "present") setPresent(!presentOn());
      else if (a === "panel" && panelApi) {
        const el = panelApi.el, away = el.hidden || el.classList.contains("story-tucked") || el.classList.contains("ext-min");
        if (away) { el.classList.remove("story-tucked"); panelApi.show(); } else el.classList.add("story-tucked");
      }
      else if (a === "end") endTour();
    });
  }
  function renderOverlay() { renderCaption(); renderControls(); renderProgress(); }
  function renderCaption() {
    if (!overlay) return;
    const el = overlay.querySelector(".story-caption"), cap = captionData();
    if (!cap) { el.innerHTML = ""; return; }
    el.style.setProperty("--story-kind", cap.color);
    el.innerHTML = `<header><b class="story-cid">${esc(cap.title)}</b>${cap.chip ? `<span class="story-chip">${esc(cap.chip)}</span>` : ""}</header>
      ${cap.sub ? `<div class="story-place">${esc(cap.sub)}</div>` : ""}
      <dl>${cap.facts.map(f => `<div><dt>${esc(f.label)}</dt><dd>${esc(f.value)}</dd></div>`).join("")}</dl>
      <p>${esc(cap.sentence)}</p>`;
  }
  function renderControls() {
    if (!overlay || !S.tour) return;
    const bar = overlay.querySelector(".story-bar");
    const mime = recMime();
    const btn = (act, label, glyph, extra = "") => `<button type="button" class="story-btn" data-sact="${act}" aria-label="${esc(label)}" title="${esc(label)}" ${extra}>${glyph}</button>`;
    bar.setAttribute("aria-label", t("story.title"));
    bar.innerHTML = `<div class="story-bar-row">
        ${btn("prev", t("story.prev"), "&#9664;&#9664;")}
        ${btn("play", t(S.playing ? "story.pause" : "story.play"), S.playing ? "&#10074;&#10074;" : "&#9654;", `aria-pressed="${S.playing}"`)}
        ${btn("next", t("story.next"), "&#9654;&#9654;")}
        ${btn("speed", `${t("story.speed")}: ${S.speed}×`, `${String(S.speed).replace(".", P.lang() === "tr" ? "," : ".")}×`)}
        <span class="story-counter" aria-live="off"></span>
        <span class="story-spacer"></span>
        ${mime ? btn("rec", t(S.rec ? "story.recording" : "story.record"), S.rec ? "&#9632;" : "&#9679;", `aria-pressed="${!!S.rec}" data-rec="${S.rec ? 1 : 0}"`) : ""}
        ${btn("panel", t("story.settings"), "&#9881;")}
        ${btn("present", t("story.present"), "&#9974;", `aria-pressed="${presentOn()}"`)}
        ${btn("end", t("story.end"), "&#10005;")}
      </div><div class="story-dots" role="group"></div>`;
    bar.querySelector('[data-sact="play"]').classList.add("story-play");
    renderProgress();
  }
  function renderProgress() {
    if (!overlay || !S.tour) return;
    const dots = overlay.querySelector(".story-dots"), counter = overlay.querySelector(".story-counter");
    if (counter) counter.textContent = t("story.counter", { i: S.idx + 1, n: S.tour.steps.length });
    if (!dots) return;
    if (dots.childElementCount !== S.tour.steps.length) {
      dots.innerHTML = S.tour.steps.map((st, i) => {
        const label = st.kind === "stop" ? t("story.dot", { n: i, id: st.row.id }) : t(st.kind === "overview" ? "story.overview" : "story.closing");
        const k = st.kind === "stop" ? kindKey(st.row.kind) : "edge";
        return `<button type="button" class="story-dot" data-sact="dot" data-i="${i}" data-k="${k}" aria-label="${esc(label)}" title="${esc(label)}"></button>`;
      }).join("");
    }
    [...dots.children].forEach((d, i) => { d.classList.toggle("on", i === S.idx); d.classList.toggle("done", i < S.idx); if (i === S.idx) d.setAttribute("aria-current", "step"); else d.removeAttribute("aria-current"); });
    const st = panelApi && panelApi.body.querySelector(".story-cards");
    if (st) st.textContent = S.cardsN ? t("story.cards_loading", { done: S.cardsDone, n: S.cardsN }) : "";
  }

  /* keyboard: active while a tour is loaded */
  document.addEventListener("keydown", ev => {
    if (!S.tour || !overlay || overlay.hidden) return;
    const tag = (ev.target && ev.target.tagName) || "";
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(tag) || (ev.target && ev.target.isContentEditable)) return;
    const otherPanel = ev.target && ev.target.closest && ev.target.closest(".ext-panel");
    if (otherPanel && !(panelApi && otherPanel === panelApi.el)) return; // focus is in another tool: leave its keys alone
    if (ev.key === " " || ev.code === "Space") { if (tag === "BUTTON") return; ev.preventDefault(); togglePlay(); }
    else if (ev.key === "ArrowRight") { ev.preventDefault(); ev.stopPropagation(); goTo(S.idx + 1); }
    else if (ev.key === "ArrowLeft") { ev.preventDefault(); ev.stopPropagation(); goTo(S.idx - 1); }
    else if (ev.key === "Escape") { if (panelApi && panelApi.el.contains(ev.target)) return; ev.preventDefault(); endTour(); }
  }, true);

  /* ------------------------------------------------------------------ panel */
  function render() {
    if (!panelApi) return;
    const body = panelApi.body;
    const runs = S.runs || [];
    const sols = solutions();
    const phasingOk = phasingUsable();
    const sel = (v, cur) => (String(v) === String(cur) ? " selected" : "");
    const tour = S.tour;
    body.innerHTML = `
      <div class="ext-tabs story-src" role="tablist" aria-label="${esc(t("story.source"))}">
        <button type="button" role="tab" data-src="portfolio" aria-selected="${S.source === "portfolio"}">${esc(t("story.src_portfolio"))}</button>
        <button type="button" role="tab" data-src="manual" aria-selected="${S.source === "manual"}">${esc(t("story.src_manual"))}</button>
      </div>
      <label class="ext-field">${esc(t("story.run"))}
        <select data-k="run">${runs.length ? runs.map(r => `<option value="${esc(r.run_id)}"${sel(r.run_id, S.runId)}>${esc(r.title || r.run_id)} · ${esc(String(r.run_id).slice(0, 15))}</option>`).join("") : `<option value="">${esc(S.runs ? t("story.run_none") : t("ext.loading"))}</option>`}</select></label>
      ${S.source === "portfolio" ? `
        <label class="ext-field">${esc(t("story.sol"))}
          <select data-k="sol">${sols.length ? sols.map(s => `<option value="${esc(s.id)}"${sel(s.id, S.solId)}>${esc(t("story.sol_opt", { id: s.id, n: s.ids.length, nc: s.nc ?? 0, nu: s.nu ?? 0 }))}</option>`).join("") : `<option value="">${esc(S.front ? t("story.sol_empty") : t("ext.loading"))}</option>`}</select></label>` : `
        <label class="ext-field">${esc(t("story.manual_label"))}
          <textarea data-k="manual" rows="3" spellcheck="false" placeholder="${esc(t("story.manual_ph"))}">${esc(S.manualText)}</textarea></label>`}
      <div class="story-grid">
        <label class="ext-field">${esc(t("story.order"))}
          <select data-k="order"><option value="district"${sel("district", S.order)}>${esc(t("story.order_district"))}</option>
          <option value="phasing"${sel("phasing", S.order)}${phasingOk ? "" : " disabled"}>${esc(t("story.order_phasing"))}</option></select></label>
        <label class="ext-field">${esc(t("story.stop_s"))}
          <select data-k="stop">${[4, 6, 8, 10, 14].map(n => `<option value="${n}"${sel(n, S.stopSec)}>${esc(t("story.sec", { n }))}</option>`).join("")}</select></label>
        <label class="ext-field">${esc(t("story.speed"))}
          <select data-k="speed">${[0.5, 1, 2].map(n => `<option value="${n}"${sel(n, S.speed)}>${esc(String(n).replace(".", P.lang() === "tr" ? "," : "."))}×</option>`).join("")}</select></label>
      </div>
      <p class="ext-note">${esc(phasingOk ? t("story.phasing_ok", { n: S.phasing.ids.length }) : t("story.phasing_wait"))}</p>
      <label class="story-check"><input type="checkbox" data-k="buildings"${S.buildings ? " checked" : ""}> ${esc(t("story.buildings"))}</label>
      <div class="ext-row">
        <button type="button" class="ext-btn primary" data-act-s="build"${S.loading ? " disabled" : ""}>${esc(S.loading ? t("story.loading") : t("story.build"))}</button>
        ${tour ? `<button type="button" class="ext-btn" data-act-s="play" aria-pressed="${S.playing}">${esc(t(S.playing ? "story.pause" : "story.play"))}</button>` : ""}
        ${tour && recMime() ? `<button type="button" class="ext-btn" data-act-s="rec" aria-pressed="${!!S.rec}">${esc(t(S.rec ? "story.recording" : "story.record"))}</button>` : ""}
        ${tour ? `<button type="button" class="ext-btn" data-act-s="present" aria-pressed="${presentOn()}">${esc(t("story.present"))}</button>` : ""}
      </div>
      ${S.error ? `<p class="story-err" role="alert">${esc(S.error)}</p>` : ""}
      ${S.info.map(x => `<p class="ext-note">${esc(x)}</p>`).join("")}
      <p class="ext-note story-cards" aria-live="polite"></p>
      ${tour ? `<div class="story-stops-wrap"><h4>${esc(t("story.stops"))}</h4><ol class="story-stops">${tour.steps.map((st, i) => {
        const label = st.kind === "stop" ? `${st.row.id} · ${ext.placeName(st.row.ilce, st.row.mahalle) || t("ext.no_data")}` : t(st.kind === "overview" ? "story.overview" : "story.closing");
        const k = st.kind === "stop" ? kindKey(st.row.kind) : "edge";
        return `<li class="${i === S.idx ? "on" : ""}"><button type="button" data-goto="${i}"><i data-k="${k}"></i>${esc(label)}</button></li>`;
      }).join("")}</ol></div>` : `<p class="ext-note">${esc(t("story.empty"))}</p>`}
      ${recMime() ? `<p class="ext-note">${esc(t("story.rec_note"))}</p>` : ""}
      <p class="ext-note">${esc(t("story.keys"))}</p>
      <p class="ext-note">${esc(t("story.note"))}</p>`;
    panelApi.setProvenance({ status: "exploratory", assumptions: [t("story.note")] });
    renderProgress();
    if (overlay && S.tour) renderControls();
  }

  function bind() {
    if (panelApi.el._storyBound) return;
    panelApi.el._storyBound = true;
    const body = panelApi.body;
    body.addEventListener("click", ev => {
      const src = ev.target.closest("[data-src]");
      if (src) { S.source = src.dataset.src; render(); return; }
      const g = ev.target.closest("[data-goto]");
      if (g) { goTo(+g.dataset.goto); return; }
      const a = ev.target.closest("[data-act-s]"); if (!a) return;
      const act = a.dataset.actS;
      if (act === "build") buildTour();
      else if (act === "play") { togglePlay(); render(); }
      else if (act === "rec") { if (S.rec) stopRecording(); else startRecording(); render(); }
      else if (act === "present") { setPresent(!presentOn()); render(); }
    });
    body.addEventListener("change", ev => {
      const k = ev.target.dataset.k; if (!k) return;
      const v = ev.target.value;
      if (k === "run") { S.runId = v; S.front = null; S.frontFor = ""; S.solId = ""; loadFront(); }
      else if (k === "sol") { S.solId = v; render(); }
      else if (k === "order") { S.order = v; if (S.tour) { applyOrder(); S.idx = 0; renderOverlay(); render(); goTo(0, false); } }
      else if (k === "stop") S.stopSec = +v;
      else if (k === "speed") { S.speed = +v; renderControls(); }
      else if (k === "buildings") { S.buildings = ev.target.checked; if (S.tour) apply3D(); }
    });
    body.addEventListener("input", ev => { if (ev.target.dataset.k === "manual") S.manualText = ev.target.value; });
    body.addEventListener("keydown", ev => {
      const tab = ev.target.closest("[data-src]");
      if (tab && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) { ev.preventDefault(); S.source = S.source === "portfolio" ? "manual" : "portfolio"; render(); const nt = body.querySelector(`[data-src="${S.source}"]`); nt && nt.focus(); }
    });
  }

  async function open(args) {
    panelApi = ext.panel("story", { titleKey: "story.title", icon: "▶" });
    panelApi.el.classList.add("story-panel");
    bind();
    panelApi.show();
    render();
    await loadRuns(); render();
    await loadFront();
    if (args && args.autoBuild) buildTour();
  }

  ext.on("portfolio", d => {
    if (!d) return;
    if (d.run_id && d.solution_id) {
      S.source = "portfolio";
      const changedRun = String(d.run_id) !== S.runId;
      S.runId = String(d.run_id); S.solId = String(d.solution_id);
      if (changedRun) { S.front = null; S.frontFor = ""; }
      if (panelApi && !panelApi.el.hidden) loadFront().then(() => { if (!S.tour) render(); });
    } else if (Array.isArray(d.candidate_ids) && d.candidate_ids.length) {
      S.source = "manual"; S.manualText = d.candidate_ids.join(", ");
      render();
    }
  });
  ext.on("phasing-order", d => {
    const ids = phasingIds(d);
    S.phasing = ids.length ? { ids, run_id: d && d.run_id ? String(d.run_id) : "", solution_id: d && d.solution_id ? String(d.solution_id) : "" } : null;
    if (S.tour && S.order === "phasing") { applyOrder(); renderOverlay(); }
    render();
  });
  ext.on("lang", () => { render(); if (S.tour) renderOverlay(); });
  ext.on("theme", () => { if (S.tour) { drawLayers(); setActive((stepRow(S.idx) || {}).id || ""); } });
  ext.on("panel-close", id => { if (id === "story" && S.tour) endTour(); });

  ext.register({
    id: "story",
    icon: "▶",
    titleKey: "story.title",
    subtitleKey: "story.subtitle",
    keywords: ["hikaye", "hikâye", "story", "tur", "tour", "sunum", "presentation", "video", "kamera", "camera", "3b", "3d"],
    open
  });
})();
