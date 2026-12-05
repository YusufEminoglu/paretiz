/* PARETİZ ext module: multimap — Çoklu Harita / Multi-map.
 *
 * A full-screen grid of 2–8 synchronised MapLibre panels over the map area. Each panel shows one basemap and
 * one thematic layer: a mahalle or H3 indicator (/api/v1/intelligence/units), the selection-frequency map of a
 * published run (/api/v1/final-runs/{run}/frequency-map) or one portfolio of a run
 * (/api/v1/final-runs/{run}/portfolios/{solution_id}). Laser crosshair, multi-inspect, templates, portfolio
 * difference with Jaccard overlap, per-panel readout, composite PNG and saved boards (localStorage).
 * Read-only and exploratory: it never labels a portfolio as preferred; every panel shows its provenance.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = s => ext.esc(s == null ? "" : String(s));

  ext.strings({
    tr: {
      "multimap.title": "Çoklu Harita",
      "multimap.subtitle": "2–8 eşzamanlı harita, önce/sonra, senaryolar, fark",
      "multimap.dialog": "Çoklu harita görünümü",
      "multimap.close": "Çoklu haritayı kapat (Esc)",
      "multimap.layout": "Panel sayısı",
      "multimap.layout_n": "{n} panel",
      "multimap.narrow_note": "Dar ekranda en çok 2 panel alt alta gösterilir.",
      "multimap.sync": "Eşzamanlı",
      "multimap.sync_hint": "Merkez, yakınlaştırma, yön ve eğim tüm panellerde birlikte değişir",
      "multimap.cross": "İmleç artısı",
      "multimap.cross_hint": "İmlecin konumu diğer panellerde artı olarak görünür",
      "multimap.template": "Şablon",
      "multimap.tpl_none": "Şablon seçin…",
      "multimap.tpl_before_after": "Önce / Sonra",
      "multimap.tpl_scenarios": "4 senaryo",
      "multimap.tpl_matrix": "Gösterge matrisi",
      "multimap.tpl_apply": "Uygula",
      "multimap.tpl_run": "Koşu",
      "multimap.tpl_solution": "Portföy (çözüm kimliği)",
      "multimap.tpl_solutions": "Dört çözüm kimliği (virgülle)",
      "multimap.tpl_mode": "Karşılaştırma",
      "multimap.tpl_mode_runs": "Dört koşunun seçim sıklığı",
      "multimap.tpl_mode_portfolios": "Bir koşunun dört portföyü",
      "multimap.tpl_found": "Bulunan koşular: {list}",
      "multimap.tpl_missing": "Bu şablon için yeterli koşu bulunamadı.",
      "multimap.tpl_matrix_note": "Dört mahalle göstergesi: kırılganlık, ağ 2SFCA, nüfus yoğunluğu, acil durum yetersizliği.",
      "multimap.tpl_ba_note": "Sol panel mevcut durumu (S0000, müdahale yok), sağ panel seçilen portföyü gösterir.",
      "multimap.sc_gundelik": "Gündelik · taban",
      "multimap.sc_afet": "Afet · taban",
      "multimap.sc_b05": "Gündelik · bütçe %5",
      "multimap.sc_b20": "Gündelik · bütçe %20",
      "multimap.use_sel": "Seçimi kullan",
      "multimap.use_sel_n": "Seçimi kullan · {sol}",
      "multimap.use_sel_hint": "Son seçilen portföyü sıradaki boş panele koyar",
      "multimap.use_sel_none": "Henüz seçili portföy yok; Karar Odası ya da Pareto gezgininden bir portföy seçin.",
      "multimap.use_sel_done": "Portföy {sol} panel {i} içine kondu.",
      "multimap.diff": "Fark",
      "multimap.diff_hint": "İki portföy panelini aday düzeyinde karşılaştırır",
      "multimap.diff_need": "Fark için en az iki portföy paneli gerekir.",
      "multimap.diff_a": "A paneli",
      "multimap.diff_b": "B paneli",
      "multimap.diff_only_a": "Yalnız A",
      "multimap.diff_only_b": "Yalnız B",
      "multimap.diff_both": "Ortak",
      "multimap.diff_jaccard": "Jaccard örtüşmesi",
      "multimap.png": "PNG",
      "multimap.png_hint": "Tüm panelleri başlık ve lejantlarıyla tek görüntüde indirir",
      "multimap.png_done": "Bileşik görüntü hazırlandı.",
      "multimap.boards": "Panolar",
      "multimap.board_name": "Pano adı",
      "multimap.board_default": "Pano {n}",
      "multimap.board_save": "Panoyu kaydet",
      "multimap.board_load": "Aç",
      "multimap.board_delete": "Sil",
      "multimap.board_none": "Kayıtlı pano yok.",
      "multimap.board_saved": "Pano kaydedildi: {name}",
      "multimap.board_nostore": "Tarayıcı depolaması kullanılamıyor; pano kaydedilemedi.",
      "multimap.panel": "Panel {i}",
      "multimap.panel_cfg": "Panel {i} içeriği",
      "multimap.cfg_basemap": "Altlık",
      "multimap.cfg_layer": "Tematik katman",
      "multimap.cfg_metric": "Gösterge",
      "multimap.cfg_run": "Koşu",
      "multimap.cfg_solution": "Çözüm kimliği",
      "multimap.cfg_apply": "Uygula",
      "multimap.cfg_cancel": "Vazgeç",
      "multimap.kind_none": "Yok (yalnız altlık)",
      "multimap.kind_mahalle": "Mahalle göstergesi",
      "multimap.kind_h3": "H3 göstergesi",
      "multimap.kind_freq": "Seçim sıklığı (koşu)",
      "multimap.kind_portfolio": "Portföy (koşu + çözüm)",
      "multimap.bm.local": "Yerel altlık (çevrimdışı)",
      "multimap.bm.positron": "Esri açık gri",
      "multimap.bm.dark": "Esri koyu gri",
      "multimap.bm.osm": "OpenStreetMap",
      "multimap.bm.satellite": "Esri uydu",
      "multimap.bm.topo": "Esri topografik",
      "multimap.run_final": "nihai",
      "multimap.run_not_final": "nihai değil",
      "multimap.run_superseded": "yerini yenisi aldı",
      "multimap.empty_title": "Yalnız altlık",
      "multimap.loading": "Yükleniyor…",
      "multimap.error": "Yüklenemedi: {msg}",
      "multimap.status_quo": "Mevcut durum · müdahale yok",
      "multimap.freq_title": "Seçim sıklığı · {run}",
      "multimap.pf_title": "{sol} · {run}",
      "multimap.freq_unit": "portföylerdeki pay",
      "multimap.freq_note": "Seçim sıklığı birleşik Pareto kümesindeki portföylerin payıdır; tercih ya da öneri değildir.",
      "multimap.pf_count": "{n} müdahale",
      "multimap.pf_empty": "Bu portföyde müdahale yok.",
      "multimap.kind.create": "Oluştur",
      "multimap.kind.upgrade": "İyileştir",
      "multimap.kind.protect": "Koru",
      "multimap.kind.connect": "Bağla",
      "multimap.kind.other": "Diğer",
      "multimap.legend_range": "renk %5–%95 aralığı",
      "multimap.legend_toggle": "Lejantı aç / kapat",
      "multimap.zero": "0 payı göster",
      "multimap.zero_hint": "Seçim payı 0 olan (cephede hiç yer almayan) adayları soluk gri noktalar olarak gösterir",
      "multimap.zero_legend": "0 (cephede yok)",
      "multimap.legend_p5": "%5",
      "multimap.legend_med": "medyan",
      "multimap.legend_p95": "%95",
      "multimap.no_data": "Veri yok",
      "multimap.prov_diag": "Teşhis katmanı · keşifsel",
      "multimap.prov_final": "Nihai koşu çıktısı",
      "multimap.prov_not_final": "Nihai sonuç değil",
      "multimap.prov_superseded": "yerini yenisi aldı",
      "multimap.prov_inputs_ok": "girdi özetleri eşleşiyor",
      "multimap.prov_inputs_bad": "girdi özetleri eşleşmiyor",
      "multimap.view_note": "Keşifsel görünüm · tez sonucu değil",
      "multimap.readout": "Görünümde {n} öğe",
      "multimap.readout_area": "≈ {area} (görünen öğelerin tam geodezik alanı, yaklaşık)",
      "multimap.readout_none": "Görünümde öğe yok",
      "multimap.inspect": "Çoklu inceleme",
      "multimap.inspect_hint": "Bir panele tıklayın; aynı noktadaki öğe her panelde burada listelenir.",
      "multimap.inspect_none": "Bu noktada öğe yok",
      "multimap.inspect_close": "İncelemeyi kapat",
      "multimap.f.unit": "Birim",
      "multimap.f.value": "Değer",
      "multimap.f.candidate": "Aday",
      "multimap.f.kind": "Tür",
      "multimap.f.place": "Yer",
      "multimap.f.area": "Alan",
      "multimap.f.freq": "Seçim sıklığı",
      "multimap.f.instrument": "Uygulama aracı",
      "multimap.f.audit": "Denetim sınıfı",
      "multimap.f.h3": "H3 hücresi",
      "multimap.map_fail": "Harita oluşturulamadı (WebGL).",
      "multimap.bad_solution": "Geçersiz çözüm kimliği: {sol}"
    },
    en: {
      "multimap.title": "Multi-map",
      "multimap.subtitle": "2–8 synchronised maps, before/after, scenarios, difference",
      "multimap.dialog": "Multi-map view",
      "multimap.close": "Close multi-map (Esc)",
      "multimap.layout": "Number of panels",
      "multimap.layout_n": "{n} panels",
      "multimap.narrow_note": "On a narrow screen at most 2 panels are shown, stacked.",
      "multimap.sync": "Synchronised",
      "multimap.sync_hint": "Centre, zoom, bearing and pitch change together in all panels",
      "multimap.cross": "Cursor crosshair",
      "multimap.cross_hint": "The cursor position appears as a crosshair in the other panels",
      "multimap.template": "Template",
      "multimap.tpl_none": "Choose a template…",
      "multimap.tpl_before_after": "Before / After",
      "multimap.tpl_scenarios": "4 scenarios",
      "multimap.tpl_matrix": "Indicator matrix",
      "multimap.tpl_apply": "Apply",
      "multimap.tpl_run": "Run",
      "multimap.tpl_solution": "Portfolio (solution id)",
      "multimap.tpl_solutions": "Four solution ids (comma-separated)",
      "multimap.tpl_mode": "Comparison",
      "multimap.tpl_mode_runs": "Selection frequency of four runs",
      "multimap.tpl_mode_portfolios": "Four portfolios of one run",
      "multimap.tpl_found": "Runs found: {list}",
      "multimap.tpl_missing": "Not enough runs were found for this template.",
      "multimap.tpl_matrix_note": "Four mahalle indicators: vulnerability, network 2SFCA, population density, emergency insufficiency.",
      "multimap.tpl_ba_note": "The left panel shows the status quo (S0000, no interventions), the right panel the chosen portfolio.",
      "multimap.sc_gundelik": "Daily · base",
      "multimap.sc_afet": "Disaster · base",
      "multimap.sc_b05": "Daily · budget 5%",
      "multimap.sc_b20": "Daily · budget 20%",
      "multimap.use_sel": "Use selection",
      "multimap.use_sel_n": "Use selection · {sol}",
      "multimap.use_sel_hint": "Puts the last selected portfolio into the next free panel",
      "multimap.use_sel_none": "No portfolio selected yet; pick one in the Decision Room or the Pareto explorer.",
      "multimap.use_sel_done": "Portfolio {sol} placed in panel {i}.",
      "multimap.diff": "Difference",
      "multimap.diff_hint": "Compares two portfolio panels candidate by candidate",
      "multimap.diff_need": "The difference needs at least two portfolio panels.",
      "multimap.diff_a": "Panel A",
      "multimap.diff_b": "Panel B",
      "multimap.diff_only_a": "Only in A",
      "multimap.diff_only_b": "Only in B",
      "multimap.diff_both": "In both",
      "multimap.diff_jaccard": "Jaccard overlap",
      "multimap.png": "PNG",
      "multimap.png_hint": "Downloads all panels with titles and legends as one image",
      "multimap.png_done": "Composite image ready.",
      "multimap.boards": "Boards",
      "multimap.board_name": "Board name",
      "multimap.board_default": "Board {n}",
      "multimap.board_save": "Save board",
      "multimap.board_load": "Open",
      "multimap.board_delete": "Delete",
      "multimap.board_none": "No saved boards.",
      "multimap.board_saved": "Board saved: {name}",
      "multimap.board_nostore": "Browser storage is unavailable; the board was not saved.",
      "multimap.panel": "Panel {i}",
      "multimap.panel_cfg": "Panel {i} content",
      "multimap.cfg_basemap": "Basemap",
      "multimap.cfg_layer": "Thematic layer",
      "multimap.cfg_metric": "Indicator",
      "multimap.cfg_run": "Run",
      "multimap.cfg_solution": "Solution id",
      "multimap.cfg_apply": "Apply",
      "multimap.cfg_cancel": "Cancel",
      "multimap.kind_none": "None (basemap only)",
      "multimap.kind_mahalle": "Mahalle indicator",
      "multimap.kind_h3": "H3 indicator",
      "multimap.kind_freq": "Selection frequency (run)",
      "multimap.kind_portfolio": "Portfolio (run + solution)",
      "multimap.bm.local": "Local basemap (offline)",
      "multimap.bm.positron": "Esri light grey",
      "multimap.bm.dark": "Esri dark grey",
      "multimap.bm.osm": "OpenStreetMap",
      "multimap.bm.satellite": "Esri imagery",
      "multimap.bm.topo": "Esri topographic",
      "multimap.run_final": "final",
      "multimap.run_not_final": "not final",
      "multimap.run_superseded": "superseded",
      "multimap.empty_title": "Basemap only",
      "multimap.loading": "Loading…",
      "multimap.error": "Could not load: {msg}",
      "multimap.status_quo": "Status quo · no interventions",
      "multimap.freq_title": "Selection frequency · {run}",
      "multimap.pf_title": "{sol} · {run}",
      "multimap.freq_unit": "share of portfolios",
      "multimap.freq_note": "Selection frequency is the share of portfolios in the merged Pareto set; it is neither a preference nor a recommendation.",
      "multimap.pf_count": "{n} interventions",
      "multimap.pf_empty": "This portfolio has no interventions.",
      "multimap.kind.create": "Create",
      "multimap.kind.upgrade": "Upgrade",
      "multimap.kind.protect": "Protect",
      "multimap.kind.connect": "Connect",
      "multimap.kind.other": "Other",
      "multimap.legend_range": "colour spans 5–95%",
      "multimap.legend_toggle": "Show / hide legend",
      "multimap.zero": "Show share 0",
      "multimap.zero_hint": "Shows candidates with selection share 0 (never on that front) as faint grey dots",
      "multimap.zero_legend": "0 (not on the front)",
      "multimap.legend_p5": "5%",
      "multimap.legend_med": "median",
      "multimap.legend_p95": "95%",
      "multimap.no_data": "No data",
      "multimap.prov_diag": "Diagnostic layer · exploratory",
      "multimap.prov_final": "Final run output",
      "multimap.prov_not_final": "Not a final result",
      "multimap.prov_superseded": "superseded",
      "multimap.prov_inputs_ok": "input digests match",
      "multimap.prov_inputs_bad": "input digests do not match",
      "multimap.view_note": "Exploratory view · not a thesis result",
      "multimap.readout": "{n} features in view",
      "multimap.readout_area": "≈ {area} (full geodesic area of visible features, approximate)",
      "multimap.readout_none": "No features in view",
      "multimap.inspect": "Multi-inspect",
      "multimap.inspect_hint": "Click a panel; the feature at that point is listed here for every panel.",
      "multimap.inspect_none": "No feature at this point",
      "multimap.inspect_close": "Close inspection",
      "multimap.f.unit": "Unit",
      "multimap.f.value": "Value",
      "multimap.f.candidate": "Candidate",
      "multimap.f.kind": "Type",
      "multimap.f.place": "Place",
      "multimap.f.area": "Area",
      "multimap.f.freq": "Selection frequency",
      "multimap.f.instrument": "Implementation instrument",
      "multimap.f.audit": "Audit class",
      "multimap.f.h3": "H3 cell",
      "multimap.map_fail": "The map could not be created (WebGL).",
      "multimap.bad_solution": "Invalid solution id: {sol}"
    }
  });

  /* ---------------------------------------------------------------- constants */
  const BASEMAPS = ["local", "positron", "dark", "osm", "satellite", "topo"];
  const KINDS = ["none", "mahalle", "h3", "freq", "portfolio"];
  const LAYOUTS = [2, 3, 4, 6, 8];
  const MAX_PANELS = 8;
  const INSPECT_TOL = 6; // px half-size of the inspect query box, so small candidates are found at FUR zoom
  const STORE_KEY = "paretiz.multimap.boards.v1";
  const RAMP3 = ["#173f5f", "#168f83", "#e56f51"];
  const NULL_COLOR = "#87918d";
  const ZERO_COLOR = "#9aa0a6";
  const FREQ_BREAKS = [0.1, 0.25, 0.5, 0.75];
  const FREQ_COLORS = ["#fde4c4", "#fdb36b", "#f07b2f", "#c4410c", "#7a2604"];
  const KIND_COLORS = { create: "#c96e52", upgrade: "#1f9b8e", protect: "#5b7fb8", connect: "#9a6fb0", other: "#7a8b99" };
  const DIFF_COLORS = { a: "#2e9d4f", b: "#d1495b", both: "#8a8f98" };
  const UNIT_EN = { "kişi": "persons", "kişi/km²": "persons/km²", "oran": "ratio", "bina/km²": "buildings/km²", "m²/kişi": "m²/person", "saniye": "seconds", "adet": "count" };
  const METRIC_EN = {
    "mahalle.nufus": "2024 population", "mahalle.nufus_yogunlugu": "Population density", "mahalle.yasli_orani": "Share aged 65+",
    "mahalle.bagimlilik_orani": "Age dependency ratio", "mahalle.bina_yogunlugu": "Building density", "mahalle.ortalama_yol_egimi": "Mean road slope",
    "mahalle.ag_2sfca": "Gaussian network 2SFCA", "mahalle.acil_yetersizlik": "Emergency insufficiency rate", "mahalle.kirilganlik": "Vulnerability index",
    "mahalle.kirilgan_karsilanmayan": "Vulnerable unserved population", "mahalle.kapasite_baskisi": "Emergency open-space capacity pressure",
    "mahalle.ortalama_erisim_suresi": "Mean emergency access time", "h3.nufus": "H3 dasymetric population", "h3.ag_2sfca_400": "H3 · 400 m network 2SFCA",
    "h3.ag_2sfca_800": "H3 · 800 m network 2SFCA", "h3.ag_2sfca_1200": "H3 · 1200 m network 2SFCA", "h3.park_sayisi_800": "H3 · parks reached within 800 m",
    "h3.park_alani_800": "H3 · park area reached within 800 m", "h3.aga_baglanti": "H3 · distance to the pedestrian network"
  };
  const MATRIX_METRICS = ["kirilganlik", "ag_2sfca", "nufus_yogunlugu", "acil_yetersizlik"];

  /* ---------------------------------------------------------------- state */
  const S = {
    open: false, root: null, n: 4, sync: true, cross: true, lock: false, view: null,
    panels: Array.from({ length: MAX_PANELS }, () => newPanel()),
    catalog: null, runs: null, cache: new Map(), pending: null, diff: null, inspectAt: null, markers: [],
    showZero: false, tpl: "", tplMode: "runs", tplRun: "", tplSol: "", tplSols: "", ro: null, narrow: false, returnFocus: null
  };
  function newPanel(cfg) { return { cfg: { basemap: "local", kind: "none", metric: "", run: "", sol: "", title: "", titleKey: "", ...(cfg || {}) }, map: null, data: null, seq: 0, el: null, error: null, loading: false, readout: null }; }

  const NARROW = window.matchMedia ? window.matchMedia("(max-width: 699px)") : { matches: false, addEventListener() {} };
  const isDark = () => document.documentElement.dataset.theme === "dark";
  const lang = () => ext.lang();
  const effN = () => (S.narrow ? Math.min(S.n, 2) : S.n);
  const activePanels = () => S.panels.slice(0, effN());

  /* ---------------------------------------------------------------- data access */
  function cached(url) {
    if (!S.cache.has(url)) {
      const pr = ext.api(url).catch(e => { S.cache.delete(url); throw e; });
      S.cache.set(url, pr);
      while (S.cache.size > 24) S.cache.delete(S.cache.keys().next().value);
    }
    return S.cache.get(url);
  }
  async function loadCatalog() { if (!S.catalog) S.catalog = await cached("/api/v1/intelligence/catalog"); return S.catalog; }
  async function loadRuns() {
    if (S.runs) return S.runs;
    const res = await cached("/api/v1/final-runs");
    S.runs = (res.runs || []).filter(r => r && r.run_id && !r.load_error && (r.solution_count || 0) > 0)
      .sort((a, b) => (!!a.superseded - !!b.superseded) || String(b.run_id).localeCompare(String(a.run_id)));
    return S.runs;
  }
  const runById = id => (S.runs || []).find(r => r.run_id === id) || null;
  const runReady = r => !!(r && r.readiness && r.readiness.research_result_ready);
  function runStamp(r) { const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(r && r.run_id || ""); return m ? `${m[1]}-${m[2]}-${m[3]} ${m[4]}:${m[5]}` : ""; }
  function runShort(r) { if (!r) return ""; return String(r.title || r.run_id).replace(/^full_fur_/, "").replace(/_/g, " "); }
  function runOptionLabel(r) {
    return [runShort(r), runStamp(r), runReady(r) ? t("multimap.run_final") : t("multimap.run_not_final"), r.superseded ? t("multimap.run_superseded") : ""].filter(Boolean).join(" · ");
  }
  function defaultRun() { const runs = S.runs || []; return (runs.find(r => !r.superseded && /assembled_gundelik/.test(r.title || "")) || runs.find(r => !r.superseded) || runs[0] || {}).run_id || ""; }
  function metricLabel(scale, key) {
    const item = S.catalog && S.catalog.metrikler && S.catalog.metrikler[scale] && S.catalog.metrikler[scale][key];
    if (lang() === "en" && METRIC_EN[`${scale}.${key}`]) return METRIC_EN[`${scale}.${key}`];
    return item ? item.etiket : key;
  }
  const unitLabel = u => (lang() === "en" && UNIT_EN[u]) || u || "";
  function metricsOf(scale) { return Object.keys((S.catalog && S.catalog.metrikler && S.catalog.metrikler[scale]) || {}); }

  /* ---------------------------------------------------------------- geometry */
  const RAD = Math.PI / 180, R_EARTH = 6378137;
  function ringArea(c) {
    if (!c || c.length < 3) return 0;
    let a = 0;
    for (let i = 0; i < c.length; i++) { const p1 = c[i], p2 = c[(i + 1) % c.length]; a += (p2[0] - p1[0]) * RAD * (2 + Math.sin(p1[1] * RAD) + Math.sin(p2[1] * RAD)); }
    return Math.abs(a * R_EARTH * R_EARTH / 2);
  }
  function geodesicArea(g) {
    if (!g) return 0;
    const poly = rings => rings.reduce((s, r, i) => s + (i === 0 ? ringArea(r) : -ringArea(r)), 0);
    if (g.type === "Polygon") return Math.max(0, poly(g.coordinates));
    if (g.type === "MultiPolygon") return g.coordinates.reduce((s, p) => s + Math.max(0, poly(p)), 0);
    return 0;
  }
  function centroidOf(g) {
    if (!g) return null;
    if (g.type === "Point") return g.coordinates;
    const ring = g.type === "Polygon" ? g.coordinates[0] : g.type === "MultiPolygon" ? g.coordinates[0][0] : null;
    if (!ring || !ring.length) return null;
    let x = 0, y = 0; ring.forEach(c => { x += c[0]; y += c[1]; });
    return [x / ring.length, y / ring.length];
  }
  const featKey = p => (p && (p.candidate_id || p.unit_id || p.h3_index)) || "";
  function fmtArea(m2) {
    if (!Number.isFinite(m2)) return t("multimap.no_data");
    if (m2 >= 1e6) return `${ext.fmt(m2 / 1e6, 2)} km²`;
    if (m2 >= 1e4) return `${ext.fmt(m2 / 1e4, 2)} ha`;
    return `${ext.fmt(m2, 0)} m²`;
  }
  const fmtPct = v => (Number.isFinite(+v) && v !== null ? `${ext.fmt(+v * 100, 1)}%` : t("multimap.no_data"));

  /* ---------------------------------------------------------------- panel data */
  async function loadPanelData(p) {
    const c = p.cfg, seq = ++p.seq;
    p.error = null; p.data = null;
    if (c.kind === "none") return;
    p.loading = true; paintPanel(p);
    try {
      let data;
      if (c.kind === "mahalle" || c.kind === "h3") data = await indicatorData(c);
      else if (c.kind === "freq") data = await freqData(c);
      else if (c.kind === "portfolio") data = await portfolioData(c);
      if (seq !== p.seq) return;
      p.data = data;
    } catch (e) {
      if (seq !== p.seq) return;
      p.error = e && e.message ? e.message : String(e);
    } finally { if (seq === p.seq) p.loading = false; }
  }
  async function indicatorData(c) {
    const cat = await loadCatalog();
    const scale = c.kind, metric = c.metric || metricsOf(scale)[0];
    if (!metric) throw new Error(t("multimap.no_data"));
    c.metric = metric;
    const fc = await cached(`/api/v1/intelligence/units?scale=${encodeURIComponent(scale)}&metric=${encodeURIComponent(metric)}&limit=20000`);
    const pr = fc.properties || {};
    let lo = num(pr.yuzde5) ?? num(pr.minimum) ?? 0, mid = num(pr.medyan) ?? num(pr.ortalama), hi = num(pr.yuzde95) ?? num(pr.maksimum);
    if (!Number.isFinite(hi) || hi <= lo) hi = lo + 1;
    if (!Number.isFinite(mid) || mid <= lo || mid >= hi) mid = lo + (hi - lo) / 2;
    const prov = cat.provenance || {};
    return {
      kind: scale, fc, pts: null, geom: "polygon", ids: null, areaById: areaIndex(fc),
      stops: [lo, mid, hi], unit: pr.birim || "", label: metricLabel(scale, metric), stats: pr,
      prov: { tone: "diag", text: t("multimap.prov_diag"), tip: [prov.method, ...(prov.assumptions || []), pr.analitik_crs ? `CRS ${pr.analitik_crs} → ${pr.sunum_crs || "EPSG:4326"}` : ""].filter(Boolean).join(" · ") }
    };
  }
  function num(v) { if (v === null || v === undefined || v === "") return null; const n = +v; return Number.isFinite(n) ? n : null; }
  function areaIndex(fc) { const m = new Map(); (fc.features || []).forEach(f => { const k = featKey(f.properties); if (k && !m.has(k)) m.set(k, geodesicArea(f.geometry)); }); return m; }
  function pointsOf(fc) {
    return { type: "FeatureCollection", features: (fc.features || []).map(f => { const c = centroidOf(f.geometry); return c ? { type: "Feature", properties: f.properties, geometry: { type: "Point", coordinates: c } } : null; }).filter(Boolean) };
  }
  function runProv(run, inputCheck) {
    const r = runById(run) || {};
    const ready = runReady(r);
    const parts = [ready ? t("multimap.prov_final") : t("multimap.prov_not_final")];
    if (r.superseded) parts.push(t("multimap.prov_superseded"));
    const tip = [r.run_id, r.contract_sha256 ? `SHA-256 ${String(r.contract_sha256).slice(0, 12)}…` : "",
      inputCheck ? (inputCheck.all_match ? t("multimap.prov_inputs_ok") : t("multimap.prov_inputs_bad")) : "",
      r.readiness && r.readiness.label_key ? t(r.readiness.label_key, { fallback: r.readiness.label || "" }) : ""].filter(Boolean).join(" · ");
    return { tone: ready && !r.superseded ? "final" : "warn", text: parts.join(" · "), tip };
  }
  async function freqData(c) {
    await loadRuns();
    if (!c.run) c.run = defaultRun();
    if (!c.run) throw new Error(t("multimap.no_data"));
    const res = await cached(`/api/v1/final-runs/${encodeURIComponent(c.run)}/frequency-map`);
    const fc = res.sites || { type: "FeatureCollection", features: [] };
    return {
      kind: "freq", fc, pts: pointsOf(fc), geom: "polygon", ids: new Set(fc.features.map(f => featKey(f.properties)).filter(Boolean)), areaById: areaIndex(fc),
      unit: t("multimap.freq_unit"), label: t("multimap.freq_title", { run: runShort(runById(c.run)) || c.run }),
      note: res.note_key ? t(res.note_key, { fallback: t("multimap.freq_note") }) : t("multimap.freq_note"),
      prov: runProv(c.run, res.input_check)
    };
  }
  async function portfolioData(c) {
    await loadRuns();
    if (!c.run) c.run = defaultRun();
    const sol = String(c.sol || "").trim();
    if (!/^[A-Za-z0-9_.-]{1,40}$/.test(sol)) throw new Error(t("multimap.bad_solution", { sol }));
    const res = await cached(`/api/v1/final-runs/${encodeURIComponent(c.run)}/portfolios/${encodeURIComponent(sol)}`);
    const fc = res.sites || { type: "FeatureCollection", features: [] };
    const ids = new Set((res.interventions || []).map(x => x.candidate_id).concat(fc.features.map(f => featKey(f.properties))).filter(Boolean));
    const kinds = {}; fc.features.forEach(f => { const k = KIND_COLORS[f.properties && f.properties.kind] ? f.properties.kind : "other"; kinds[k] = (kinds[k] || 0) + 1; });
    return {
      kind: "portfolio", fc, pts: pointsOf(fc), geom: "polygon", ids, areaById: areaIndex(fc), kinds, sol,
      label: sol === "S0000" ? `${t("multimap.status_quo")} · ${runShort(runById(c.run))}` : t("multimap.pf_title", { sol, run: runShort(runById(c.run)) || c.run }),
      prov: runProv(c.run, res.input_check)
    };
  }

  /* ---------------------------------------------------------------- styles */
  function mainSourceSpec(id) {
    const m = ext.getMap(); if (!m) return null;
    try { const s = m.getSource(id); if (s && typeof s.serialize === "function") { const o = s.serialize(); if (o && o.tiles) return o; } } catch (_) { /* fall through */ }
    return null;
  }
  function colorExpr(p) {
    const d = p.data;
    if (d.kind === "mahalle" || d.kind === "h3") {
      const [lo, mid, hi] = d.stops;
      return ["case", ["==", ["get", "deger"], null], NULL_COLOR, ["interpolate", ["linear"], ["to-number", ["get", "deger"]], lo, RAMP3[0], mid, RAMP3[1], hi, RAMP3[2]]];
    }
    const role = diffRole(p);
    if (role) {
      const other = S.panels[role === "a" ? S.diff.b : S.diff.a];
      const otherIds = other && other.data && other.data.ids ? [...other.data.ids] : [];
      return ["case", ["in", ["get", "candidate_id"], ["literal", otherIds]], DIFF_COLORS.both, DIFF_COLORS[role]];
    }
    if (d.kind === "freq") {
      return ["step", ["coalesce", ["to-number", ["get", "frequency"]], 0], FREQ_COLORS[0], FREQ_BREAKS[0], FREQ_COLORS[1], FREQ_BREAKS[1], FREQ_COLORS[2], FREQ_BREAKS[2], FREQ_COLORS[3], FREQ_BREAKS[3], FREQ_COLORS[4]];
    }
    return ["match", ["get", "kind"], "create", KIND_COLORS.create, "upgrade", KIND_COLORS.upgrade, "protect", KIND_COLORS.protect, "connect", KIND_COLORS.connect, KIND_COLORS.other];
  }
  function panelStyle(p) {
    const theme = isDark() ? "dark" : "light";
    const style = { version: 8, sources: {}, layers: [] };
    const bm = p.cfg.basemap, remote = bm !== "local" ? mainSourceSpec(bm) : null;
    if (remote) {
      style.layers.push({ id: "mm-bg", type: "background", paint: { "background-color": theme === "dark" ? "#1b1916" : "#f3eee5" } });
      style.sources["mm-raster"] = remote;
      style.layers.push({ id: "mm-raster", type: "raster", source: "mm-raster" });
    } else {
      Object.assign(style.sources, P.localBasemapSources());
      style.layers.push(...P.localBasemapLayers(theme, "visible"));
    }
    const d = p.data;
    if (d && d.fc) {
      const outline = theme === "dark" || bm === "satellite" ? "rgba(255,255,255,.62)" : "rgba(45,41,37,.5)";
      style.sources["mm-src"] = { type: "geojson", data: d.fc };
      const color = colorExpr(p);
      if (d.kind === "mahalle" || d.kind === "h3") {
        style.layers.push({ id: "mm-fill", type: "fill", source: "mm-src", paint: { "fill-color": color, "fill-opacity": ["case", ["==", ["get", "deger"], null], 0.15, 0.72] } });
        style.layers.push({ id: "mm-line", type: "line", source: "mm-src", paint: { "line-color": theme === "dark" ? "rgba(255,255,255,.45)" : "rgba(255,255,255,.75)", "line-width": d.kind === "h3" ? 0.3 : 0.8 } });
      } else {
        style.sources["mm-pts"] = { type: "geojson", data: d.pts };
        // Selection share 0 = never on that front: hidden by default, or faint grey dots when "0 payı göster" is on,
        // so the candidates that were actually selected stand out.
        const isFreq = d.kind === "freq" && !diffRole(p);
        const share = ["coalesce", ["to-number", ["get", "frequency"]], 0];
        const pos = isFreq ? { filter: [">", share, 0] } : {};
        const zero = ["<=", share, 0];
        if (isFreq && S.showZero) {
          style.layers.push({ id: "mm-fill0", type: "fill", source: "mm-src", minzoom: 12, filter: zero, paint: { "fill-color": ZERO_COLOR, "fill-opacity": 0.35 } });
          style.layers.push({ id: "mm-pt0", type: "circle", source: "mm-pts", maxzoom: 14.5, filter: zero, paint: {
            "circle-color": ZERO_COLOR, "circle-opacity": 0.45, "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 1.2, 12, 1.8, 14, 2.6] } });
        }
        style.layers.push({ id: "mm-fill", type: "fill", source: "mm-src", minzoom: 12, ...pos, paint: { "fill-color": color, "fill-opacity": 0.78 } });
        style.layers.push({ id: "mm-line", type: "line", source: "mm-src", minzoom: 12, ...pos, paint: { "line-color": outline, "line-width": 0.7 } });
        style.layers.push({ id: "mm-pt", type: "circle", source: "mm-pts", maxzoom: 14.5, ...pos, layout: isFreq ? { "circle-sort-key": share } : {}, paint: {
          "circle-color": color, "circle-opacity": 0.9,
          // frequency points grow with the selection share (min ~2.5 px) and the most selected are drawn on top
          "circle-radius": d.kind === "portfolio" ? ["interpolate", ["linear"], ["zoom"], 9, 3.4, 12, 5, 14, 6.5]
            : ["interpolate", ["linear"], ["zoom"], 8, ["+", 2.5, ["*", 3, share]], 12, ["+", 3.4, ["*", 4, share]], 14, ["+", 4.5, ["*", 4, share]]],
          "circle-stroke-color": isFreq && theme !== "dark" && bm !== "satellite" ? "rgba(90,60,30,.45)" : theme === "dark" ? "#1b1916" : "#ffffff",
          "circle-stroke-width": d.kind === "portfolio" ? 1.2 : 0.6 } });
      }
    }
    return style;
  }
  const dataLayers = p => (p.data ? (p.data.kind === "mahalle" || p.data.kind === "h3" ? ["mm-fill"] : ["mm-fill", "mm-pt", "mm-fill0", "mm-pt0"]) : []);

  /* ---------------------------------------------------------------- maps */
  function cameraNow() {
    if (S.view) return S.view;
    const m = ext.getMap();
    if (m) { const c = m.getCenter(); return { center: [c.lng, c.lat], zoom: m.getZoom(), bearing: 0, pitch: 0 }; }
    return { center: [27.142, 38.423], zoom: 11, bearing: 0, pitch: 0 };
  }
  function ensureMap(p, i) {
    if (!window.maplibregl || !p.el) return;
    const style = panelStyle(p);
    if (p.map) { p.map.setStyle(style, { diff: false }); return; }
    const cam = cameraNow();
    let map;
    try {
      map = new window.maplibregl.Map({
        container: p.el.querySelector(".mm-mapdiv"), style, center: cam.center, zoom: cam.zoom, bearing: cam.bearing, pitch: cam.pitch,
        attributionControl: false, preserveDrawingBuffer: true, fadeDuration: 0, maxPitch: 70
      });
    } catch (e) { p.error = t("multimap.map_fail"); paintPanel(p); return; }
    p.map = map;
    map.on("move", () => onMove(i));
    map.on("idle", () => scheduleReadout(p));
    map.on("mousemove", e => moveCross(i, e.lngLat));
    map.on("mouseout", hideCross);
    map.on("click", e => inspect(e.lngLat));
    map.on("error", e => { if (e && e.error && /WebGL/i.test(String(e.error.message || ""))) { p.error = t("multimap.map_fail"); paintPanel(p); } });
  }
  function destroyMap(p) {
    if (!p.map) return;
    const m = p.map; p.map = null;
    try { m.remove(); } catch (_) { /* already gone */ }
  }
  function destroyAllMaps() { S.panels.forEach(destroyMap); }
  function onMove(i) {
    const src = S.panels[i].map; if (!src) return;
    const c = src.getCenter();
    const cam = { center: [c.lng, c.lat], zoom: src.getZoom(), bearing: src.getBearing(), pitch: src.getPitch() };
    if (S.lock) return;
    S.view = cam;
    if (!S.sync) return;
    S.lock = true;
    try { activePanels().forEach((p, j) => { if (j !== i && p.map) p.map.jumpTo(cam); }); } finally { S.lock = false; }
  }

  /* ---------------------------------------------------------------- crosshair */
  let crossRaf = 0, crossArgs = null;
  function moveCross(i, lngLat) {
    if (!S.cross) return;
    crossArgs = [i, lngLat];
    if (crossRaf) return;
    crossRaf = requestAnimationFrame(() => {
      crossRaf = 0; const [src, ll] = crossArgs || [];
      activePanels().forEach((p, j) => {
        const el = p.el && p.el.querySelector(".mm-cross"); if (!el) return;
        if (j === src || !p.map) { el.hidden = true; return; }
        const pt = p.map.project(ll), box = p.map.getContainer();
        if (pt.x < 0 || pt.y < 0 || pt.x > box.clientWidth || pt.y > box.clientHeight) { el.hidden = true; return; }
        el.hidden = false;
        el.querySelector(".mm-cross-h").style.transform = `translateY(${pt.y}px)`;
        el.querySelector(".mm-cross-v").style.transform = `translateX(${pt.x}px)`;
        el.querySelector(".mm-cross-dot").style.transform = `translate(${pt.x}px, ${pt.y}px)`;
      });
    });
  }
  function hideCross() { S.panels.forEach(p => { const el = p.el && p.el.querySelector(".mm-cross"); if (el) el.hidden = true; }); }

  /* ---------------------------------------------------------------- readout */
  function scheduleReadout(p) { clearTimeout(p._ro); p._ro = setTimeout(() => computeReadout(p), 60); }
  function computeReadout(p) {
    if (!p.map || !p.el) return;
    const layers = dataLayers(p).filter(id => p.map.getLayer(id));
    if (!layers.length) { p.readout = null; paintReadout(p); return; }
    let feats = [];
    try { feats = p.map.queryRenderedFeatures({ layers }); } catch (_) { feats = []; }
    const seen = new Set(); let area = 0;
    feats.forEach(f => { const k = featKey(f.properties); if (!k || seen.has(k)) return; seen.add(k); const a = p.data.areaById.get(k); if (Number.isFinite(a)) area += a; });
    p.readout = { n: seen.size, area: p.data.geom === "polygon" ? area : null };
    paintReadout(p);
  }
  function paintReadout(p) {
    const el = p.el && p.el.querySelector(".mm-readout"); if (!el) return;
    const r = p.readout;
    if (!r) { el.textContent = ""; el.title = ""; return; }
    if (!r.n) { el.textContent = t("multimap.readout_none"); el.title = ""; return; }
    el.textContent = `${t("multimap.readout", { n: ext.fmt(r.n, 0) })}${r.area !== null ? ` · ≈ ${fmtArea(r.area)}` : ""}`;
    el.title = r.area !== null ? t("multimap.readout_area", { area: fmtArea(r.area) }) : "";
  }

  /* ---------------------------------------------------------------- inspect */
  function inspect(lngLat) {
    if (ext.isDrawing && ext.isDrawing()) return;
    S.inspectAt = lngLat;
    S.markers.forEach(m => { try { m.remove(); } catch (_) { /* gone */ } });
    S.markers = [];
    activePanels().forEach(p => {
      if (!p.map) return;
      const el = document.createElement("div"); el.className = "mm-pin"; el.setAttribute("aria-hidden", "true");
      S.markers.push(new window.maplibregl.Marker({ element: el }).setLngLat(lngLat).addTo(p.map));
    });
    paintInspect();
  }
  function rowsFor(p, f) {
    const pr = f.properties || {}, d = p.data, rows = [];
    if (d.kind === "mahalle") {
      rows.push([t("multimap.f.place"), ext.placeName(pr.ilce_key, pr.mahalle_key) || pr.unit_id]);
      rows.push([d.label, `${pr.deger === null || pr.deger === undefined ? t("multimap.no_data") : ext.fmt(pr.deger, 3)} ${unitLabel(d.unit)}`]);
    } else if (d.kind === "h3") {
      rows.push([t("multimap.f.h3"), pr.h3_index || pr.unit_id]);
      rows.push([d.label, `${pr.deger === null || pr.deger === undefined ? t("multimap.no_data") : ext.fmt(pr.deger, 3)} ${unitLabel(d.unit)}`]);
    } else {
      rows.push([t("multimap.f.candidate"), pr.candidate_id]);
      rows.push([t("multimap.f.kind"), kindLabel(pr.kind)]);
      rows.push([t("multimap.f.place"), ext.placeName(pr.ilce, String(pr.unit_id || "").split("|")[1] || "")]);
      rows.push([t("multimap.f.area"), fmtArea(num(pr.area_m2))]);
      if (d.kind === "freq") rows.push([t("multimap.f.freq"), fmtPct(num(pr.frequency))]);
      if (pr.implementation_instrument_tr || pr.implementation_instrument) rows.push([t("multimap.f.instrument"), lang() === "en" ? pr.implementation_instrument || pr.implementation_instrument_tr : pr.implementation_instrument_tr || pr.implementation_instrument]);
    }
    return rows;
  }
  const kindLabel = k => t(`multimap.kind.${KIND_COLORS[k] ? k : "other"}`);
  function paintInspect() {
    const strip = S.root && S.root.querySelector(".mm-strip"); if (!strip) return;
    if (!S.inspectAt) { strip.hidden = true; return; }
    const ll = S.inspectAt;
    const cards = activePanels().map((p, i) => {
      let body;
      if (!p.map || !p.data) body = `<p class="mm-muted">${esc(p.data ? t("multimap.inspect_none") : t("multimap.empty_title"))}</p>`;
      else {
        const pt = p.map.project(ll), layers = dataLayers(p).filter(id => p.map.getLayer(id));
        let f = null;
        try { f = layers.length ? p.map.queryRenderedFeatures([[pt.x - INSPECT_TOL, pt.y - INSPECT_TOL], [pt.x + INSPECT_TOL, pt.y + INSPECT_TOL]], { layers })[0] : null; } catch (_) { f = null; }
        body = f ? `<dl>${rowsFor(p, f).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v === null || v === undefined || v === "" ? t("multimap.no_data") : v)}</dd>`).join("")}</dl>`
          : `<p class="mm-muted">${esc(t("multimap.inspect_none"))}</p>`;
      }
      return `<article class="mm-icard"><header><span class="mm-pnum">${i + 1}</span>${esc(panelTitle(p, i))}</header>${body}</article>`;
    }).join("");
    strip.hidden = false;
    strip.innerHTML = `<header class="mm-strip-head"><strong>${esc(t("multimap.inspect"))}</strong><span class="mm-muted mm-mono">${esc(ll.lng.toFixed(5))}°, ${esc(ll.lat.toFixed(5))}°</span>
      <button type="button" class="mm-x" data-mm="inspect-close" aria-label="${esc(t("multimap.inspect_close"))}">×</button></header><div class="mm-icards">${cards}</div>`;
  }
  function closeInspect() { S.inspectAt = null; S.markers.forEach(m => { try { m.remove(); } catch (_) { /* gone */ } }); S.markers = []; paintInspect(); }

  /* ---------------------------------------------------------------- diff */
  function portfolioPanels() { return activePanels().map((p, i) => ({ p, i })).filter(x => x.p.cfg.kind === "portfolio"); }
  function diffRole(p) {
    if (!S.diff) return null;
    const i = S.panels.indexOf(p);
    return i === S.diff.a ? "a" : i === S.diff.b ? "b" : null;
  }
  function diffStats() {
    if (!S.diff) return null;
    const A = S.panels[S.diff.a].data, B = S.panels[S.diff.b].data;
    if (!A || !B || !A.ids || !B.ids) return null;
    let both = 0; A.ids.forEach(id => { if (B.ids.has(id)) both++; });
    const onlyA = A.ids.size - both, onlyB = B.ids.size - both, union = onlyA + onlyB + both;
    return { onlyA, onlyB, both, jaccard: union ? both / union : null };
  }
  function toggleDiff() {
    if (S.diff) { S.diff = null; renderAllStyles(); paintBar(); return; }
    const pp = portfolioPanels();
    if (pp.length < 2) { ext.toast(t("multimap.diff_need")); return; }
    S.diff = { a: pp[0].i, b: pp[1].i };
    renderAllStyles(); paintBar();
  }
  function validateDiff() {
    if (!S.diff) return;
    const pp = portfolioPanels().map(x => x.i);
    if (!pp.includes(S.diff.a) || !pp.includes(S.diff.b) || S.diff.a === S.diff.b) S.diff = pp.length >= 2 ? { a: pp[0], b: pp[1] } : null;
  }
  function paintDiffBar() {
    const bar = S.root && S.root.querySelector(".mm-diffbar"); if (!bar) return;
    if (!S.diff) { bar.hidden = true; bar.innerHTML = ""; return; }
    const pp = portfolioPanels(), st = diffStats();
    const opts = sel => pp.map(x => `<option value="${x.i}"${x.i === sel ? " selected" : ""}>${esc(t("multimap.panel", { i: x.i + 1 }))} · ${esc(x.p.cfg.sol || "")}</option>`).join("");
    bar.hidden = false;
    bar.innerHTML = `<label class="mm-inline"><span>${esc(t("multimap.diff_a"))}</span><select data-mm="diff-a">${opts(S.diff.a)}</select></label>
      <label class="mm-inline"><span>${esc(t("multimap.diff_b"))}</span><select data-mm="diff-b">${opts(S.diff.b)}</select></label>
      <span class="mm-chip"><i style="background:${DIFF_COLORS.a}"></i>${esc(t("multimap.diff_only_a"))}: <b>${st ? ext.fmt(st.onlyA, 0) : "—"}</b></span>
      <span class="mm-chip"><i style="background:${DIFF_COLORS.b}"></i>${esc(t("multimap.diff_only_b"))}: <b>${st ? ext.fmt(st.onlyB, 0) : "—"}</b></span>
      <span class="mm-chip"><i style="background:${DIFF_COLORS.both}"></i>${esc(t("multimap.diff_both"))}: <b>${st ? ext.fmt(st.both, 0) : "—"}</b></span>
      <span class="mm-chip">${esc(t("multimap.diff_jaccard"))}: <b>${st && st.jaccard !== null ? ext.fmt(st.jaccard, 3) : esc(t("multimap.no_data"))}</b></span>`;
  }

  /* ---------------------------------------------------------------- legends + titles */
  function panelTitle(p, i) {
    if (p.cfg.titleKey && /^multimap\.sc_/.test(p.cfg.titleKey)) return `${t(p.cfg.titleKey)} · ${t("multimap.f.freq")}`;
    if (p.cfg.title) return p.cfg.title;
    if (p.data) return p.data.label;
    if (p.cfg.kind === "none") return `${t("multimap.empty_title")} · ${t(`multimap.bm.${p.cfg.basemap}`)}`;
    return t("multimap.panel", { i: i + 1 });
  }
  /** Legend model shared by the DOM legend and the PNG export. */
  function legendModel(p) {
    const d = p.data; if (!d) return null;
    const role = diffRole(p);
    if (role) {
      return { title: t("multimap.diff"), rows: [[DIFF_COLORS[role], t(role === "a" ? "multimap.diff_only_a" : "multimap.diff_only_b")], [DIFF_COLORS.both, t("multimap.diff_both")]] };
    }
    if (d.kind === "mahalle" || d.kind === "h3") {
      return { title: d.label, unit: unitLabel(d.unit), gradient: RAMP3, ticks: [[t("multimap.legend_p5"), d.stops[0]], [t("multimap.legend_med"), d.stops[1]], [t("multimap.legend_p95"), d.stops[2]]],
        rows: [[NULL_COLOR, t("multimap.no_data")]], foot: t("multimap.legend_range") };
    }
    if (d.kind === "freq") {
      const edges = [0, ...FREQ_BREAKS, 1];
      const rows = FREQ_COLORS.map((c, k) => [c, `${k === 0 ? ">" : ""}${Math.round(edges[k] * 100)}–${Math.round(edges[k + 1] * 100)}%`]);
      if (S.showZero) rows.unshift([ZERO_COLOR, t("multimap.zero_legend")]);
      return { title: t("multimap.f.freq"), unit: d.unit, rows, foot: d.note };
    }
    const rows = Object.keys(d.kinds || {}).map(k => [KIND_COLORS[k], `${kindLabel(k)} · ${ext.fmt(d.kinds[k], 0)}`]);
    return { title: t("multimap.pf_count", { n: ext.fmt(d.ids.size, 0) }), rows: rows.length ? rows : [], foot: rows.length ? "" : t("multimap.pf_empty") };
  }
  function legendHtml(p) {
    const L = legendModel(p); if (!L) return "";
    const fmtTick = v => ext.fmt(v, Math.abs(v) < 10 ? 2 : 0);
    const grad = L.gradient ? `<div class="mm-grad" style="background:linear-gradient(90deg,${L.gradient.join(",")})"></div>
      <div class="mm-ticks">${L.ticks.map(([k, v]) => `<span><small>${esc(k)}</small>${esc(fmtTick(v))}</span>`).join("")}</div>` : "";
    const full = `<header><strong>${esc(L.title)}</strong>${L.unit ? `<span class="mm-unit">${esc(L.unit)}</span>` : ""}</header>${grad}
      ${L.rows.map(([c, s]) => `<div class="mm-lrow"><i style="background:${esc(c)}"></i>${esc(s)}</div>`).join("")}
      ${L.foot ? `<footer>${esc(L.foot)}</footer>` : ""}`;
    if (effN() < 4) return full;
    // compact chip: title + colour strip; the full legend opens on click, hover or keyboard focus
    const cols = L.gradient || L.rows.map(r => r[0]);
    const strip = L.gradient ? `linear-gradient(90deg,${cols.join(",")})`
      : `linear-gradient(90deg,${cols.map((c, k) => `${c} ${(k * 100 / cols.length).toFixed(1)}% ${((k + 1) * 100 / cols.length).toFixed(1)}%`).join(",")})`;
    return `<button type="button" class="mm-lchip" data-mm="legend" aria-expanded="${p.legendOpen ? "true" : "false"}" title="${esc(t("multimap.legend_toggle"))}">
        <strong>${esc(L.title)}</strong><span class="mm-lstrip" style="background:${esc(strip)}"></span></button><div class="mm-lbody">${full}</div>`;
  }

  /* ---------------------------------------------------------------- DOM: overlay */
  function buildOverlay() {
    const host = document.getElementById("scene") || document.body;
    const root = document.createElement("div");
    root.className = "mm-overlay"; root.id = "multimapOverlay";
    root.setAttribute("role", "dialog"); root.setAttribute("aria-modal", "true"); root.tabIndex = -1;
    root.innerHTML = `<div class="mm-bar"></div><div class="mm-tpl" hidden></div><div class="mm-diffbar" hidden></div>
      <div class="mm-grid"></div><section class="mm-strip" hidden aria-live="polite"></section>`;
    host.appendChild(root);
    root.addEventListener("click", onClick);
    root.addEventListener("change", onChange);
    root.addEventListener("keydown", onKey);
    root.addEventListener("submit", ev => { ev.preventDefault(); const form = ev.target.closest(".mm-cfg"); if (form) applyCfg(+form.dataset.i); });
    S.root = root;
    if (window.ResizeObserver) { S.ro = new ResizeObserver(() => activePanels().forEach(p => p.map && p.map.resize())); S.ro.observe(root.querySelector(".mm-grid")); }
    return root;
  }
  function paintBar() {
    const bar = S.root.querySelector(".mm-bar");
    const layouts = S.narrow ? [1, 2] : LAYOUTS;
    const pend = S.pending;
    bar.innerHTML = `<h2 class="mm-title">${esc(t("multimap.title"))}</h2>
      <span class="mm-badge" title="${esc(t("multimap.view_note"))}">${esc(t("multimap.view_note"))}</span>
      <div class="mm-seg" role="group" aria-label="${esc(t("multimap.layout"))}">${layouts.map(n => `<button type="button" data-mm="n" data-n="${n}" aria-pressed="${effN() === n}" aria-label="${esc(t("multimap.layout_n", { n }))}">${n}</button>`).join("")}</div>
      <button type="button" class="mm-btn" data-mm="sync" aria-pressed="${S.sync}" title="${esc(t("multimap.sync_hint"))}">${esc(t("multimap.sync"))}</button>
      <button type="button" class="mm-btn" data-mm="cross" aria-pressed="${S.cross}" title="${esc(t("multimap.cross_hint"))}">${esc(t("multimap.cross"))}</button>
      ${activePanels().some(p => p.cfg.kind === "freq") ? `<button type="button" class="mm-btn" data-mm="zero" aria-pressed="${S.showZero}" title="${esc(t("multimap.zero_hint"))}">${esc(t("multimap.zero"))}</button>` : ""}
      <label class="mm-inline"><span class="mm-vh">${esc(t("multimap.template"))}</span><select data-mm="tpl" aria-label="${esc(t("multimap.template"))}">
        <option value="">${esc(t("multimap.tpl_none"))}</option>
        ${["before_after", "scenarios", "matrix"].map(k => `<option value="${k}"${S.tpl === k ? " selected" : ""}>${esc(t(`multimap.tpl_${k}`))}</option>`).join("")}</select></label>
      <button type="button" class="mm-btn" data-mm="use-sel" title="${esc(pend ? t("multimap.use_sel_hint") : t("multimap.use_sel_none"))}"${pend ? "" : ' aria-disabled="true"'}>${esc(pend ? t("multimap.use_sel_n", { sol: pend.solution_id }) : t("multimap.use_sel"))}</button>
      <button type="button" class="mm-btn" data-mm="diff" aria-pressed="${Boolean(S.diff)}" title="${esc(t("multimap.diff_hint"))}">${esc(t("multimap.diff"))}</button>
      <button type="button" class="mm-btn" data-mm="png" title="${esc(t("multimap.png_hint"))}">${esc(t("multimap.png"))}</button>
      <details class="mm-boards"><summary class="mm-btn">${esc(t("multimap.boards"))}</summary><div class="mm-boards-pop">${boardsHtml()}</div></details>
      <button type="button" class="mm-x mm-close" data-mm="close" aria-label="${esc(t("multimap.close"))}" title="${esc(t("multimap.close"))}">×</button>
      ${S.narrow && S.n > 2 ? `<p class="mm-note">${esc(t("multimap.narrow_note"))}</p>` : ""}`;
    S.root.setAttribute("aria-label", t("multimap.dialog"));
    paintTpl(); paintDiffBar();
  }
  function paintTpl() {
    const box = S.root.querySelector(".mm-tpl");
    if (!S.tpl) { box.hidden = true; box.innerHTML = ""; return; }
    box.hidden = false;
    const runs = S.runs || [];
    const runSel = (key, val) => `<label class="mm-inline"><span>${esc(t("multimap.tpl_run"))}</span><select data-mm="${key}">${runs.map(r => `<option value="${esc(r.run_id)}"${r.run_id === val ? " selected" : ""}>${esc(runOptionLabel(r))}</option>`).join("")}</select></label>`;
    let inner = "";
    if (S.tpl === "before_after") {
      inner = `${runSel("tpl-run", S.tplRun)}<label class="mm-inline"><span>${esc(t("multimap.tpl_solution"))}</span><input type="text" data-mm="tpl-sol" value="${esc(S.tplSol)}" size="8" spellcheck="false" autocomplete="off"></label>
        <p class="mm-note">${esc(t("multimap.tpl_ba_note"))}</p>`;
    } else if (S.tpl === "scenarios") {
      const found = scenarioRuns();
      inner = `<label class="mm-inline"><span>${esc(t("multimap.tpl_mode"))}</span><select data-mm="tpl-mode">
          <option value="runs"${S.tplMode === "runs" ? " selected" : ""}>${esc(t("multimap.tpl_mode_runs"))}</option>
          <option value="portfolios"${S.tplMode === "portfolios" ? " selected" : ""}>${esc(t("multimap.tpl_mode_portfolios"))}</option></select></label>
        ${S.tplMode === "portfolios" ? `${runSel("tpl-run", S.tplRun)}<label class="mm-inline"><span>${esc(t("multimap.tpl_solutions"))}</span><input type="text" data-mm="tpl-sols" value="${esc(S.tplSols)}" size="24" spellcheck="false" autocomplete="off"></label>`
          : `<p class="mm-note">${found.length ? esc(t("multimap.tpl_found", { list: found.map(f => f.label).join(", ") })) : esc(t("multimap.tpl_missing"))}</p>`}`;
    } else if (S.tpl === "matrix") inner = `<p class="mm-note">${esc(t("multimap.tpl_matrix_note"))}</p>`;
    box.innerHTML = `${inner}<button type="button" class="mm-btn primary" data-mm="tpl-apply">${esc(t("multimap.tpl_apply"))}</button>`;
  }
  function boardsHtml() {
    const boards = readBoards();
    return `<form class="mm-board-save" data-mm-form="board"><label class="mm-inline"><span class="mm-vh">${esc(t("multimap.board_name"))}</span>
        <input type="text" data-mm="board-name" placeholder="${esc(t("multimap.board_default", { n: boards.length + 1 }))}" aria-label="${esc(t("multimap.board_name"))}" maxlength="60"></label>
        <button type="button" class="mm-btn primary" data-mm="board-save">${esc(t("multimap.board_save"))}</button></form>
      ${boards.length ? `<ul class="mm-board-list">${boards.map((b, k) => `<li><span>${esc(b.name)}</span><small>${esc(String(b.n))} · ${esc(b.saved ? b.saved.slice(0, 10) : "")}</small>
        <button type="button" class="mm-btn" data-mm="board-load" data-k="${k}">${esc(t("multimap.board_load"))}</button>
        <button type="button" class="mm-btn" data-mm="board-del" data-k="${k}" aria-label="${esc(t("multimap.board_delete"))} · ${esc(b.name)}">${esc(t("multimap.board_delete"))}</button></li>`).join("")}</ul>`
        : `<p class="mm-note">${esc(t("multimap.board_none"))}</p>`}`;
  }

  /* ---------------------------------------------------------------- DOM: grid + panels */
  function layoutGrid() {
    const grid = S.root.querySelector(".mm-grid");
    const n = effN();
    grid.dataset.n = String(n);
    // destroy maps of panels that are no longer visible (WebGL contexts are a scarce resource)
    S.panels.forEach((p, i) => { if (i >= n) { destroyMap(p); if (p.el) { p.el.remove(); p.el = null; } } });
    activePanels().forEach((p, i) => {
      if (!p.el) {
        p.el = document.createElement("section"); p.el.className = "mm-panel"; p.el.dataset.i = String(i);
        p.el.innerHTML = `<header class="mm-phead"><span class="mm-pnum" aria-hidden="true">${i + 1}</span><strong class="mm-ptitle"></strong>
            <button type="button" class="mm-x mm-gear" data-mm="cfg" data-i="${i}" aria-expanded="false">⚙</button></header>
          <div class="mm-pmap"><div class="mm-mapdiv"></div><span class="mm-prov" hidden></span>
            <div class="mm-cross" hidden aria-hidden="true"><i class="mm-cross-h"></i><i class="mm-cross-v"></i><i class="mm-cross-dot"></i></div>
            <aside class="mm-legend" hidden></aside><div class="mm-status" hidden></div></div>
          <footer class="mm-pfoot"><span class="mm-readout"></span><span class="mm-attr"></span></footer>
          <form class="mm-cfg" data-i="${i}" hidden></form>`;
        grid.appendChild(p.el);
      }
      paintPanel(p);
    });
    // keep DOM order = panel order
    activePanels().forEach(p => grid.appendChild(p.el));
    requestAnimationFrame(() => activePanels().forEach((p, i) => { if (!p.map) ensureMap(p, i); else p.map.resize(); }));
  }
  function attributionOf(p) {
    if (p.cfg.basemap === "local") return t("ui.local_basemap_attribution", { fallback: "" });
    const s = mainSourceSpec(p.cfg.basemap);
    return s && s.attribution ? String(s.attribution) : "";
  }
  function paintPanel(p) {
    if (!p.el) return;
    const i = S.panels.indexOf(p);
    const title = panelTitle(p, i);
    p.el.querySelector(".mm-ptitle").textContent = title;
    p.el.querySelector(".mm-ptitle").title = title;
    p.el.setAttribute("aria-label", `${t("multimap.panel", { i: i + 1 })}: ${title}`);
    const gear = p.el.querySelector(".mm-gear");
    gear.setAttribute("aria-label", t("multimap.panel_cfg", { i: i + 1 })); gear.title = t("multimap.panel_cfg", { i: i + 1 });
    const prov = p.el.querySelector(".mm-prov");
    const pv = p.data && p.data.prov;
    prov.hidden = !pv; prov.className = `mm-prov${pv ? ` mm-prov-${pv.tone}` : ""}`;
    prov.textContent = pv ? pv.text : ""; prov.title = pv ? pv.tip : "";
    const role = diffRole(p);
    p.el.dataset.diff = role || "";
    const leg = p.el.querySelector(".mm-legend");
    const lh = legendHtml(p);
    leg.hidden = !lh; leg.innerHTML = lh;
    leg.classList.toggle("mm-legend-compact", effN() >= 4);
    leg.classList.toggle("open", effN() >= 4 && !!p.legendOpen);
    if (title) leg.setAttribute("aria-label", title);
    const lm = lh ? legendModel(p) : null;
    leg.title = lm && lm.foot ? lm.foot : "";
    const st = p.el.querySelector(".mm-status");
    st.hidden = !(p.loading || p.error);
    st.className = `mm-status${p.error ? " mm-status-err" : ""}`;
    st.textContent = p.error ? t("multimap.error", { msg: p.error }) : p.loading ? t("multimap.loading") : "";
    p.el.querySelector(".mm-attr").textContent = attributionOf(p);
    paintReadout(p);
  }
  function renderPanel(p) {
    const i = S.panels.indexOf(p);
    paintPanel(p);
    if (p.el) { if (p.map) p.map.setStyle(panelStyle(p), { diff: false }); else ensureMap(p, i); }
  }
  function renderAllStyles() { validateDiff(); activePanels().forEach(renderPanel); paintDiffBar(); }

  /* ---------------------------------------------------------------- panel config form */
  function openCfg(i) {
    const p = S.panels[i]; if (!p || !p.el) return;
    const form = p.el.querySelector(".mm-cfg"), gear = p.el.querySelector(".mm-gear");
    if (!form.hidden) { closeCfg(i); return; }
    S.panels.forEach((q, j) => { if (j !== i && q.el) closeCfg(j); });
    p.draft = { ...p.cfg };
    form.hidden = false; gear.setAttribute("aria-expanded", "true");
    paintCfg(i);
    Promise.all([loadCatalog().catch(() => null), loadRuns().catch(() => null)]).then(() => { if (!form.hidden) paintCfg(i); });
  }
  function closeCfg(i, focusGear) {
    const p = S.panels[i]; if (!p || !p.el) return;
    const form = p.el.querySelector(".mm-cfg"), gear = p.el.querySelector(".mm-gear");
    if (form.hidden) return;
    form.hidden = true; gear.setAttribute("aria-expanded", "false");
    if (focusGear) gear.focus();
  }
  function paintCfg(i) {
    const p = S.panels[i], d = p.draft, form = p.el.querySelector(".mm-cfg");
    const focusedKey = document.activeElement && form.contains(document.activeElement) ? document.activeElement.dataset.mm : null;
    const sel = (key, label, opts) => `<label class="mm-field"><span>${esc(label)}</span><select data-mm="${key}">${opts}</select></label>`;
    const opt = (v, label, on) => `<option value="${esc(v)}"${on ? " selected" : ""}>${esc(label)}</option>`;
    let extra = "";
    if (d.kind === "mahalle" || d.kind === "h3") {
      const ms = metricsOf(d.kind);
      extra = sel("cfg-metric", t("multimap.cfg_metric"), ms.length ? ms.map(k => opt(k, metricLabel(d.kind, k), k === d.metric)).join("") : opt("", t("multimap.loading"), true));
    } else if (d.kind === "freq" || d.kind === "portfolio") {
      const runs = S.runs || [];
      if (!d.run && runs.length) d.run = defaultRun();
      extra = sel("cfg-run", t("multimap.cfg_run"), runs.length ? runs.map(r => opt(r.run_id, runOptionLabel(r), r.run_id === d.run)).join("") : opt("", t("multimap.loading"), true));
      if (d.kind === "portfolio") extra += `<label class="mm-field"><span>${esc(t("multimap.cfg_solution"))}</span><input type="text" data-mm="cfg-sol" value="${esc(d.sol || "")}" placeholder="S0001" spellcheck="false" autocomplete="off"></label>`;
    }
    form.innerHTML = `<h3>${esc(t("multimap.panel_cfg", { i: i + 1 }))}</h3>
      ${sel("cfg-basemap", t("multimap.cfg_basemap"), BASEMAPS.map(b => opt(b, t(`multimap.bm.${b}`), b === d.basemap)).join(""))}
      ${sel("cfg-kind", t("multimap.cfg_layer"), KINDS.map(k => opt(k, t(`multimap.kind_${k}`), k === d.kind)).join(""))}
      ${extra}
      <div class="mm-row"><button type="submit" class="mm-btn primary">${esc(t("multimap.cfg_apply"))}</button><button type="button" class="mm-btn" data-mm="cfg-cancel" data-i="${i}">${esc(t("multimap.cfg_cancel"))}</button></div>`;
    const back = focusedKey && form.querySelector(`[data-mm="${focusedKey}"]`);
    (back || form.querySelector("select")).focus();
  }
  async function applyCfg(i) {
    const p = S.panels[i]; if (!p || !p.draft) return;
    const d = p.draft;
    const solInput = p.el && p.el.querySelector('[data-mm="cfg-sol"]');
    if (solInput) d.sol = solInput.value.trim();
    if (d.kind === "portfolio" && !String(d.sol || "").trim()) { const inp = p.el.querySelector('[data-mm="cfg-sol"]'); if (inp) inp.focus(); return; }
    const sameData = ["kind", "metric", "run", "sol"].every(k => d[k] === p.cfg[k]);
    p.cfg = { ...d, title: sameData ? p.cfg.title : "", titleKey: sameData ? p.cfg.titleKey : "" };
    closeCfg(i, true);
    if (!sameData) await loadPanelData(p);
    validateDiff(); renderPanel(p); paintDiffBar(); paintBar();
    if (S.diff) renderAllStyles();
  }

  /* ---------------------------------------------------------------- templates */
  function scenarioRuns() {
    const runs = S.runs || [];
    const pick = res => { for (const re of res) { const r = runs.find(x => !x.superseded && re.test(x.title || x.run_id)) || runs.find(x => re.test(x.title || x.run_id)); if (r) return r; } return null; };
    return [
      { key: "multimap.sc_gundelik", r: pick([/assembled_gundelik/, /base_gundelik/]) },
      { key: "multimap.sc_afet", r: pick([/assembled_afet/, /base_afet/]) },
      { key: "multimap.sc_b05", r: pick([/gundelik_budget_05/]) },
      { key: "multimap.sc_b20", r: pick([/gundelik_budget_20/]) }
    ].filter(x => x.r).map(x => ({ ...x, label: t(x.key) }));
  }
  async function chooseTemplate(k) {
    S.tpl = k;
    if (k) {
      await loadRuns().catch(() => null);
      if (!S.tplRun) S.tplRun = (S.pending && runById(S.pending.run_id) ? S.pending.run_id : defaultRun());
      if (!S.tplSol) S.tplSol = S.pending && S.pending.run_id === S.tplRun ? S.pending.solution_id : "S0001";
      if (!S.tplSols) S.tplSols = "S0001, S0002, S0003, S0004";
    }
    paintTpl();
  }
  async function applyTemplate() {
    const k = S.tpl; if (!k) return;
    await Promise.all([loadRuns().catch(() => null), loadCatalog().catch(() => null)]);
    let cfgs = [];
    const bm = S.panels[0].cfg.basemap || "local";
    // run maps start on the light local basemap so the candidate colours read clearly; each panel can still change it
    const runBm = "local";
    if (k === "before_after") {
      const run = S.tplRun || defaultRun(), sol = String(S.tplSol || "").trim() || "S0001";
      cfgs = [{ basemap: runBm, kind: "portfolio", run, sol: "S0000" }, { basemap: runBm, kind: "portfolio", run, sol }];
    } else if (k === "scenarios") {
      if (S.tplMode === "portfolios") {
        const sols = String(S.tplSols || "").split(/[,\s;]+/).filter(Boolean).slice(0, 4);
        cfgs = sols.map(sol => ({ basemap: runBm, kind: "portfolio", run: S.tplRun || defaultRun(), sol }));
      } else cfgs = scenarioRuns().map(x => ({ basemap: runBm, kind: "freq", run: x.r.run_id, titleKey: x.key }));
      if (!cfgs.length) { ext.toast(t("multimap.tpl_missing")); return; }
    } else if (k === "matrix") {
      const avail = metricsOf("mahalle");
      const ms = MATRIX_METRICS.filter(m => avail.includes(m)).concat(avail.filter(m => !MATRIX_METRICS.includes(m))).slice(0, 4);
      cfgs = ms.map(metric => ({ basemap: bm, kind: "mahalle", metric }));
    }
    S.tpl = "";
    await applyConfigs(cfgs.length, cfgs);
  }
  async function applyConfigs(n, cfgs) {
    S.diff = null; closeInspect();
    S.n = nearestLayout(n);
    cfgs.forEach((c, i) => { S.panels[i].cfg = { ...newPanel().cfg, ...c }; S.panels[i].data = null; S.panels[i].error = null; });
    for (let i = cfgs.length; i < S.n; i++) { S.panels[i].cfg = { ...newPanel().cfg, basemap: S.panels[i].cfg.basemap }; S.panels[i].data = null; S.panels[i].error = null; }
    paintBar(); layoutGrid();
    await Promise.all(activePanels().map(p => loadPanelData(p).then(() => renderPanel(p))));
    paintDiffBar();
    fitToData();
  }
  /** After a template or board with run panels: frame the union of the candidates shown (FUR scale for frequency maps). */
  function fitToData() {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const walk = c => { if (typeof c[0] === "number") { minX = Math.min(minX, c[0]); maxX = Math.max(maxX, c[0]); minY = Math.min(minY, c[1]); maxY = Math.max(maxY, c[1]); } else c.forEach(walk); };
    activePanels().forEach(p => { if (p.data && (p.data.kind === "portfolio" || p.data.kind === "freq")) p.data.fc.features.forEach(f => f.geometry && walk(f.geometry.coordinates)); });
    if (!Number.isFinite(minX)) return;
    const pad = (maxX - minX < 0.004 && maxY - minY < 0.004) ? 0.004 : 0;
    const bounds = [[minX - pad, minY - pad], [maxX + pad, maxY + pad]];
    const targets = activePanels().filter(p => p.map);
    (S.sync ? targets.slice(0, 1) : targets).forEach(p => { try { p.map.fitBounds(bounds, { padding: 24, maxZoom: 15, duration: 0 }); } catch (_) { /* container not sized yet */ } });
  }
  const nearestLayout = n => LAYOUTS.find(x => x >= n) || MAX_PANELS;

  /* ---------------------------------------------------------------- selection from other tools */
  ext.on("portfolio", d => {
    if (!d || !d.run_id || !d.solution_id) return;
    S.pending = { run_id: String(d.run_id), solution_id: String(d.solution_id) };
    if (S.open) paintBar();
  });
  async function useSelection() {
    const d = S.pending;
    if (!d) { ext.toast(t("multimap.use_sel_none")); return; }
    await loadRuns().catch(() => null);
    let i = activePanels().findIndex(p => p.cfg.kind === "none");
    if (i < 0) {
      if (!S.narrow && S.n < MAX_PANELS) { S.n = nearestLayout(S.n + 1); i = S.panels.slice(0, S.n).findIndex(p => p.cfg.kind === "none"); paintBar(); layoutGrid(); }
      if (i < 0) i = effN() - 1;
    }
    const p = S.panels[i];
    p.cfg = { ...p.cfg, kind: "portfolio", run: d.run_id, sol: d.solution_id, title: "", titleKey: "" };
    await loadPanelData(p); validateDiff(); renderPanel(p); paintDiffBar();
    ext.toast(t("multimap.use_sel_done", { sol: d.solution_id, i: i + 1 }));
  }

  /* ---------------------------------------------------------------- boards (localStorage) */
  function readBoards() { try { const v = JSON.parse(localStorage.getItem(STORE_KEY) || "[]"); return Array.isArray(v) ? v.filter(b => b && b.name && Array.isArray(b.panels)) : []; } catch (_) { return []; } }
  function writeBoards(list) { try { localStorage.setItem(STORE_KEY, JSON.stringify(list.slice(0, 30))); return true; } catch (_) { return false; } }
  function saveBoard() {
    const inp = S.root.querySelector('[data-mm="board-name"]');
    const boards = readBoards();
    const name = (inp && inp.value.trim()) || t("multimap.board_default", { n: boards.length + 1 });
    const board = { name, n: S.n, sync: S.sync, cross: S.cross, view: S.view || cameraNow(), saved: new Date().toISOString(),
      panels: S.panels.slice(0, S.n).map(p => ({ basemap: p.cfg.basemap, kind: p.cfg.kind, metric: p.cfg.metric, run: p.cfg.run, sol: p.cfg.sol, title: p.cfg.title, titleKey: p.cfg.titleKey })) };
    const next = [board, ...boards.filter(b => b.name !== name)];
    if (!writeBoards(next)) { ext.toast(t("multimap.board_nostore")); return; }
    ext.toast(t("multimap.board_saved", { name }));
    paintBar(); const det = S.root.querySelector(".mm-boards"); if (det) { det.open = true; const inp2 = det.querySelector('[data-mm="board-name"]'); if (inp2) inp2.focus(); }
  }
  async function loadBoard(k) {
    const b = readBoards()[k]; if (!b) return;
    S.sync = b.sync !== false; S.cross = b.cross !== false;
    if (b.view && Array.isArray(b.view.center)) { S.view = b.view; activePanels().forEach(p => p.map && p.map.jumpTo(b.view)); }
    const clean = c => ({ basemap: BASEMAPS.includes(c.basemap) ? c.basemap : "local", kind: KINDS.includes(c.kind) ? c.kind : "none", metric: String(c.metric || ""), run: String(c.run || ""), sol: String(c.sol || ""), title: String(c.title || ""), titleKey: /^multimap\.sc_\w+$/.test(String(c.titleKey || "")) ? c.titleKey : "" });
    await applyConfigs(Math.min(MAX_PANELS, b.panels.length), b.panels.slice(0, MAX_PANELS).map(clean));
  }
  function deleteBoard(k) { const boards = readBoards(); boards.splice(k, 1); writeBoards(boards); paintBar(); const det = S.root.querySelector(".mm-boards"); if (det) { det.open = true; det.querySelector("summary").focus(); } }

  /* ---------------------------------------------------------------- composite PNG */
  function exportPng() {
    const ps = activePanels().filter(p => p.map);
    if (!ps.length) return;
    const n = ps.length, grid = S.root.querySelector(".mm-grid");
    const cols = S.narrow ? 1 : (getComputedStyle(grid).gridTemplateColumns.split(" ").filter(Boolean).length || Math.ceil(Math.sqrt(n)));
    const rows = Math.ceil(n / cols);
    const c0 = ps[0].map.getCanvas();
    const dpr = c0.width / Math.max(1, c0.clientWidth);
    const W = Math.round(c0.clientWidth), H = Math.round(c0.clientHeight), head = 30, foot = 22, gap = 6, band = 34;
    const out = document.createElement("canvas");
    out.width = Math.round((cols * W + (cols + 1) * gap) * dpr);
    out.height = Math.round((rows * (H + head + foot) + (rows + 1) * gap + band) * dpr);
    const g = out.getContext("2d"); g.scale(dpr, dpr);
    const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    const bg = css("--bg") || "#f7f3ec", panel = css("--panel") || "#ffffff", ink = css("--ink") || "#2d2925", muted = css("--muted") || "#6f665c", line = css("--line") || "#e3d7c6";
    g.fillStyle = bg; g.fillRect(0, 0, out.width, out.height);
    const font = (w, s) => `${w} ${s}px "DM Sans", system-ui, sans-serif`;
    const clip = (txt, max) => { let s = String(txt || ""); if (g.measureText(s).width <= max) return s; while (s.length > 1 && g.measureText(`${s}…`).width > max) s = s.slice(0, -1); return `${s}…`; };
    ps.forEach((p, k) => {
      const col = k % cols, row = Math.floor(k / cols);
      const x = gap + col * (W + gap), y = gap + row * (H + head + foot + gap);
      const i = S.panels.indexOf(p);
      g.fillStyle = panel; g.fillRect(x, y, W, H + head + foot);
      g.strokeStyle = line; g.lineWidth = 1; g.strokeRect(x + 0.5, y + 0.5, W - 1, H + head + foot - 1);
      g.fillStyle = ink; g.font = font(700, 13); g.textBaseline = "middle";
      g.fillText(clip(`${i + 1}  ${panelTitle(p, i)}`, W - 16), x + 8, y + head / 2);
      try { g.drawImage(p.map.getCanvas(), x, y + head, W, H); } catch (_) { /* tainted or lost */ }
      drawLegend(g, p, x + 8, y + head + H - 8, Math.min(220, W - 16), { panel, ink, muted, line, font, clip });
      g.fillStyle = muted; g.font = font(500, 10.5);
      const pv = p.data && p.data.prov ? p.data.prov.text : "";
      const ro = p.readout && p.readout.n ? `${t("multimap.readout", { n: ext.fmt(p.readout.n, 0) })}${p.readout.area !== null ? ` · ≈ ${fmtArea(p.readout.area)}` : ""}` : "";
      g.fillText(clip([pv, ro, attributionOf(p)].filter(Boolean).join(" · "), W - 16), x + 8, y + head + H + foot / 2);
    });
    const yb = out.height / dpr - band;
    g.fillStyle = muted; g.font = font(600, 11.5);
    g.fillText(clip(`PARETİZ · ${t("multimap.title")} · ${new Date().toLocaleString(P.locale())} · ${t("multimap.view_note")}`, out.width / dpr - 2 * gap - 8), gap + 4, yb + band / 2);
    out.toBlob(blob => { if (!blob) return; ext.download(`paretiz-${lang() === "en" ? "multimap" : "coklu-harita"}-${new Date().toISOString().slice(0, 10)}.png`, blob, "image/png"); ext.toast(t("multimap.png_done")); }, "image/png");
  }
  function drawLegend(g, p, x, yBottom, w, s) {
    const L = legendModel(p); if (!L) return;
    const lineH = 15, rows = L.rows.length + (L.gradient ? 2 : 0) + 1;
    const h = rows * lineH + 10, y = yBottom - h;
    g.globalAlpha = 0.93; g.fillStyle = s.panel; g.fillRect(x, y, w, h); g.globalAlpha = 1;
    g.strokeStyle = s.line; g.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1);
    let cy = y + 5 + lineH / 2;
    g.fillStyle = s.ink; g.font = s.font(700, 11); g.textBaseline = "middle";
    g.fillText(s.clip(`${L.title}${L.unit ? ` (${L.unit})` : ""}`, w - 12), x + 6, cy); cy += lineH;
    if (L.gradient) {
      const gr = g.createLinearGradient(x + 6, 0, x + w - 6, 0); L.gradient.forEach((c, k) => gr.addColorStop(k / (L.gradient.length - 1), c));
      g.fillStyle = gr; g.fillRect(x + 6, cy - 5, w - 12, 10); cy += lineH;
      g.fillStyle = s.muted; g.font = s.font(500, 10);
      const fmtTick = v => ext.fmt(v, Math.abs(v) < 10 ? 2 : 0);
      g.textAlign = "left"; g.fillText(fmtTick(L.ticks[0][1]), x + 6, cy);
      g.textAlign = "center"; g.fillText(fmtTick(L.ticks[1][1]), x + w / 2, cy);
      g.textAlign = "right"; g.fillText(fmtTick(L.ticks[2][1]), x + w - 6, cy); g.textAlign = "left"; cy += lineH;
    }
    g.font = s.font(500, 10.5);
    L.rows.forEach(([c, label]) => { g.fillStyle = c; g.fillRect(x + 6, cy - 5, 10, 10); g.fillStyle = s.ink; g.fillText(s.clip(label, w - 30), x + 22, cy); cy += lineH; });
  }

  /* ---------------------------------------------------------------- events */
  function onClick(ev) {
    const b = ev.target.closest("[data-mm]"); if (!b || b.tagName === "SELECT" || b.tagName === "INPUT") return;
    const act = b.dataset.mm;
    if (act === "close") close();
    else if (act === "n") { S.n = +b.dataset.n; if (S.narrow && S.n > 2) S.n = 2; closeInspect(); validateDiff(); paintBar(); layoutGrid(); renderAllStyles(); }
    else if (act === "sync") { S.sync = !S.sync; if (S.sync && S.view) activePanels().forEach(p => p.map && p.map.jumpTo(S.view)); paintBar(); }
    else if (act === "cross") { S.cross = !S.cross; if (!S.cross) hideCross(); paintBar(); }
    else if (act === "zero") { S.showZero = !S.showZero; paintBar(); renderAllStyles(); }
    else if (act === "use-sel") useSelection();
    else if (act === "diff") toggleDiff();
    else if (act === "png") exportPng();
    else if (act === "tpl-apply") applyTemplate();
    else if (act === "board-save") saveBoard();
    else if (act === "board-load") loadBoard(+b.dataset.k);
    else if (act === "board-del") deleteBoard(+b.dataset.k);
    else if (act === "cfg") openCfg(+b.dataset.i);
    else if (act === "cfg-cancel") closeCfg(+b.dataset.i, true);
    else if (act === "inspect-close") closeInspect();
    else if (act === "legend") {
      const panelEl = b.closest(".mm-panel"), p = panelEl && S.panels[+panelEl.dataset.i]; if (!p) return;
      p.legendOpen = !p.legendOpen; b.setAttribute("aria-expanded", String(p.legendOpen)); b.closest(".mm-legend").classList.toggle("open", p.legendOpen);
    }
  }
  function onChange(ev) {
    const el = ev.target, act = el.dataset && el.dataset.mm; if (!act) return;
    if (act === "tpl") chooseTemplate(el.value);
    else if (act === "tpl-run") S.tplRun = el.value;
    else if (act === "tpl-sol") S.tplSol = el.value.trim();
    else if (act === "tpl-sols") S.tplSols = el.value;
    else if (act === "tpl-mode") { S.tplMode = el.value; paintTpl(); }
    else if (act === "diff-a" || act === "diff-b") {
      const v = +el.value; if (act === "diff-a") S.diff.a = v; else S.diff.b = v;
      if (S.diff.a === S.diff.b) { const other = portfolioPanels().map(x => x.i).find(j => j !== v); if (act === "diff-a") S.diff.b = other; else S.diff.a = other; }
      renderAllStyles();
    } else if (act.startsWith("cfg-")) {
      const form = el.closest(".mm-cfg"); if (!form) return;
      const p = S.panels[+form.dataset.i]; if (!p || !p.draft) return;
      const field = act.slice(4);
      p.draft[field === "basemap" ? "basemap" : field] = el.value;
      if (field === "kind") { p.draft.metric = ""; if (p.draft.kind === "mahalle" || p.draft.kind === "h3") p.draft.metric = metricsOf(p.draft.kind)[0] || ""; }
      if (field === "kind" || field === "run") paintCfg(+form.dataset.i);
    }
  }
  function onKey(ev) {
    if (ev.key === "Escape") {
      ev.stopPropagation(); ev.preventDefault();
      const openForm = S.root.querySelector(".mm-cfg:not([hidden])");
      if (openForm) { closeCfg(+openForm.dataset.i, true); return; }
      const det = S.root.querySelector(".mm-boards[open]");
      if (det) { det.open = false; det.querySelector("summary").focus(); return; }
      close();
      return;
    }
    if (ev.key === "Enter" && ev.target.dataset && ev.target.dataset.mm === "board-name") { ev.preventDefault(); saveBoard(); return; }
    if (ev.key === "Enter" && ev.target.dataset && (ev.target.dataset.mm === "tpl-sol" || ev.target.dataset.mm === "tpl-sols")) { ev.preventDefault(); S[ev.target.dataset.mm === "tpl-sol" ? "tplSol" : "tplSols"] = ev.target.value; applyTemplate(); return; }
    if (ev.key === "Tab") trapFocus(ev);
  }
  function trapFocus(ev) {
    const f = [...S.root.querySelectorAll("button, select, input, summary, [tabindex]:not([tabindex='-1'])")].filter(x => !x.disabled && x.getClientRects().length && !x.closest("[hidden]"));
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); }
    else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
  }
  function onNarrow() {
    const was = S.narrow; S.narrow = NARROW.matches;
    if (!S.open || was === S.narrow) return;
    S.root.classList.toggle("mm-narrow", S.narrow);
    closeInspect(); validateDiff(); paintBar(); layoutGrid(); renderAllStyles();
  }
  if (NARROW.addEventListener) NARROW.addEventListener("change", onNarrow);

  ext.on("lang", () => { if (!S.open) return; paintBar(); activePanels().forEach(p => { if (p.data) refreshLabels(p); paintPanel(p); }); paintInspect(); });
  ext.on("theme", () => { if (S.open) activePanels().forEach(renderPanel); });
  function refreshLabels(p) {
    const d = p.data, c = p.cfg;
    if (d.kind === "mahalle" || d.kind === "h3") { d.label = metricLabel(d.kind, c.metric); d.prov.text = t("multimap.prov_diag"); }
    else if (d.kind === "freq") { d.label = t("multimap.freq_title", { run: runShort(runById(c.run)) || c.run }); d.unit = t("multimap.freq_unit"); d.note = t("multimap.freq_note"); d.prov = { ...runProv(c.run, null), tip: d.prov.tip }; }
    else { d.label = d.sol === "S0000" ? `${t("multimap.status_quo")} · ${runShort(runById(c.run))}` : t("multimap.pf_title", { sol: d.sol, run: runShort(runById(c.run)) || c.run }); d.prov = { ...runProv(c.run, null), tip: d.prov.tip }; }
  }

  /* ---------------------------------------------------------------- open / close */
  function open(args) {
    if (!window.maplibregl) { ext.toast(t("ext.map_not_ready")); return; }
    if (S.open) { S.root.focus({ preventScroll: true }); return; }
    S.open = true; S.narrow = NARROW.matches;
    S.returnFocus = document.activeElement && document.activeElement !== document.body ? document.activeElement : document.getElementById("btnSpatialToolsHub");
    const root = buildOverlay();
    root.classList.toggle("mm-narrow", S.narrow);
    if (!S.view) S.view = cameraNow();
    // basemap default: follow the main map's current choice
    if (!S.panels.some(p => p.cfg.kind !== "none")) {
      const cur = document.querySelector("input[name=basemap]:checked");
      const bm = cur && BASEMAPS.includes(cur.value) ? cur.value : "local";
      S.panels.forEach(p => { p.cfg.basemap = bm; });
    }
    paintBar(); layoutGrid();
    Promise.all([loadCatalog().catch(() => null), loadRuns().catch(() => null)]).then(() => { if (S.open) paintBar(); });
    activePanels().forEach(p => { if (p.cfg.kind !== "none" && !p.data) loadPanelData(p).then(() => renderPanel(p)); });
    if (args && args.template) { chooseTemplate(args.template).then(applyTemplate); }
    root.focus({ preventScroll: true });
    const first = root.querySelector('[data-mm="n"][aria-pressed="true"]'); if (first) first.focus({ preventScroll: true });
  }
  function close() {
    if (!S.open) return;
    S.open = false;
    closeInspect();
    if (S.ro) { S.ro.disconnect(); S.ro = null; }
    destroyAllMaps();
    S.panels.forEach(p => { p.el = null; p.readout = null; clearTimeout(p._ro); });
    if (crossRaf) { cancelAnimationFrame(crossRaf); crossRaf = 0; }
    if (S.root) { S.root.remove(); S.root = null; }
    const back = S.returnFocus; S.returnFocus = null;
    if (back && back.isConnected && back.getClientRects().length) back.focus({ preventScroll: true });
  }
  document.addEventListener("keydown", ev => { if (ev.key === "Escape" && S.open && S.root && !S.root.contains(ev.target)) { ev.stopPropagation(); close(); } }, true);

  ext.register({ id: "multimap", icon: "▦", titleKey: "multimap.title", subtitleKey: "multimap.subtitle",
    keywords: ["multimap", "multi-map", "çoklu harita", "coklu", "karşılaştır", "compare", "önce sonra", "before after", "senaryo", "scenario", "swipe", "grid"], open });

  P.multimap = Object.freeze({
    open, close, state: () => ({ open: S.open, n: S.n, view: S.view, effective: effN(), sync: S.sync, cross: S.cross, maps: S.panels.filter(p => p.map).length,
      panels: activePanels().map(p => ({ ...p.cfg, loaded: Boolean(p.data), error: p.error, readout: p.readout })), diff: diffStats() }),
    /** Test helper: client coordinates of one rendered data feature in panel i (or null). */
    probe: i => {
      const p = S.panels[i]; if (!p || !p.map) return null;
      const layers = dataLayers(p).filter(id => p.map.getLayer(id)); if (!layers.length) return null;
      const f = p.map.queryRenderedFeatures({ layers }).find(x => x.geometry && x.geometry.type === "Point"); if (!f) return null;
      const pt = p.map.project(f.geometry.coordinates), r = p.map.getContainer().getBoundingClientRect();
      return { x: r.left + pt.x + 2, y: r.top + pt.y + 2, id: featKey(f.properties) };
    },
    applyTemplate: async (k, opts = {}) => { if (!S.open) open(); Object.assign(S, opts.mode ? { tplMode: opts.mode } : {}); await chooseTemplate(k); await applyTemplate(); }
  });
})();
