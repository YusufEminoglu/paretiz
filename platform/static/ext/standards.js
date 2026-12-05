/* PARETİZ ext module: standards — Yeşil Alan Standartları / Green-Space Standards.
 *
 * Exploratory benchmark of existing daily park supply (and an optional
 * published portfolio) against per-capita area, walking/Euclidean proximity
 * and park size-tier standards across 391 mahalles and 11 districts.
 * Backend: /api/v1/ext/standards/* (api/extensions/standards.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/standards";
  const SRC = "ext-std-mah";

  ext.strings({
    tr: {
      "std.title": "Yeşil Alan Standartları",
      "std.subtitle": "Mahalle ve ilçe ölçeğinde kişi başı alan, yakınlık ve park büyüklüğü ölçütleri",
      "std.run": "Yayımlanmış koşu",
      "std.run_none": "Yayımlanmış koşu yok (yalnız mevcut durum)",
      "std.run_final": "nihai",
      "std.run_not_final": "nihai değil",
      "std.sol": "Portföy (çözüm)",
      "std.sol_none": "Mevcut durum (portföy yok)",
      "std.sol_opt": "{id} · {nc} oluştur + {nu} iyileştir",
      "std.sol_empty": "{id} · boş portföy",
      "std.view": "Görünüm",
      "std.v.before": "Önce",
      "std.v.after": "Sonra",
      "std.v.diff": "Fark",
      "std.no_portfolio_diff": "Fark görünümü için yukarıdan bir portföy seçin; şu an yalnızca mevcut durum gösteriliyor.",
      "std.loading": "Standart ölçütleri hesaplanıyor…",
      "std.tab.map": "Harita",
      "std.tab.rules": "Kurallar",
      "std.tab.districts": "İlçeler",
      "std.tab.deficits": "Açıklar",
      "std.k.m2pp": "Kişi başı park alanı",
      "std.k.area": "Toplam park alanı",
      "std.k.deficit": "MPYY ({thr} m²/kişi) mahalle açığı toplamı",
      "std.k.no_rules": "Etkin kural yok",
      "std.k.rule_off": "Kural kapalı",
      "std.k.def_missing": "{n} mahallede veri yok",
      "std.k.walk5": "{m} dk yürüyüş kapsama",
      "std.k.euclid": "Öklid {d} m kapsama",
      "std.k.comply": "Etkin kuralları sağlayan",
      "std.k.mah_unit": "{m} / {n} mahalle",
      "std.k.parks_cnt": "{n} park",
      "std.map.mode": "Harita ölçütü",
      "std.m.m2_pp": "Kişi başı alan (m²/kişi)",
      "std.m.compliance": "Uyum haritası",
      "std.m.proximity": "Yakınlık haritası",
      "std.comp_rule": "Uyum kuralı",
      "std.comp_all": "Tüm etkin kurallar",
      "std.prox_rule": "Yakınlık ölçüsü",
      "std.px.walk_5m": "5 dk yürüyüş (ağ)",
      "std.px.walk_10m": "10 dk yürüyüş (ağ)",
      "std.px.euclid_300m": "Öklid 300 m (kuş uçuşu)",
      "std.lg.meets": "Sağlıyor",
      "std.lg.fails": "Sağlamıyor",
      "std.lg.nd": "Veri yok (talep düğümü yok)",
      "std.lg.zero": "Değişim yok",
      "std.lg.better": "artış / iyileşme",
      "std.lg.worse": "azalış",
      "std.click_hint": "Ayrıntı için haritada bir mahalleye tıklayın.",
      "std.card.pop": "Talep nüfusu (düğüm)",
      "std.card.parks": "Günlük park sayısı",
      "std.card.area": "Park alanı",
      "std.card.m2pp": "Kişi başı alan",
      "std.card.def_mpyy": "MPYY açığı",
      "std.card.def_who": "WHO referans açığı",
      "std.card.tiers": "Büyüklük kademeleri",
      "std.card.count": "Sayı",
      "std.card.ha": "Alan (ha)",
      "std.card.pop_ha": "Kişi / ha",
      "std.rules.intro": "Eşikleri düzenleyip kuralları açıp kapatabilirsiniz. Planlama standardı, mevcut alan ölçüsüdür; '3' (ağaç görünürlüğü) ve '30' (%30 taç örtüsü) bileşenleri ağaç verisi olmadığından Veri yok olarak kalır.",
      "std.rules.threshold": "Eşik",
      "std.rules.target_share": "Hedef kapsama (%)",
      "std.rules.apply": "Kuralları uygula",
      "std.rules.reset": "Varsayılana sıfırla",
      "std.rules.fixed": "Sabit kademeler / veri yok",
      "std.dist.chart": "İlçelere göre kişi başı park alanı ve standart eşiği",
      "std.dist.table": "İlçe özeti",
      "std.dist.tiers_title": "FUR park büyüklük kademeleri (bütünü)",
      "std.col.ilce": "İlçe",
      "std.col.mahalle": "Mahalle",
      "std.col.pop": "Nüfus",
      "std.col.parks": "Park",
      "std.col.area_ha": "Alan (ha)",
      "std.col.m2pp": "m²/kişi",
      "std.col.def": "Açık (m²)",
      "std.col.walk5": "5 dk %",
      "std.col.euclid": "Öklid %",
      "std.col.comp": "Uyum",
      "std.def.note": "Betimleyici açık tablosudur; sıralama öncelik veya normatif öneri değildir. Bir satıra tıklayınca harita o mahalleye uçar.",
      "std.def.search": "Mahalle veya ilçe ara…",
      "std.def.filter_ilce": "İlçe süzgeci",
      "std.def.all_ilce": "Tüm ilçeler",
      "std.def.count": "{n} mahalle gösteriliyor",
      "std.upgrade_note": "İyileştirme (upgrade) adayları alan/sayı eklemez, kapasite ekler; yakınlıkta yalnızca erişimi değiştirenler hesaba katılır.",
      "std.portfolio_meta": "Portföy: {nc} yeni park (+{ha} ha) · {nu} iyileştirme (alan artışı 0).",
      "std.dl": "İndir",
      "std.u.m2": "m²",
      "std.u.m2pp": "m²/kişi",
      "std.u.pp": "yüzde puan",
      "std.mode": "Kip",
      "std.mode.daily": "Gündelik",
      "std.mode.emergency": "Afet",
      "std.mode.auto": "Seçilen koşu bir afet koşusu olduğu için Afet kipine geçildi.",
      "std.mode.auto_daily": "Seçilen koşu bir gündelik koşu olduğu için Gündelik kipe geçildi.",
      "std.e.subtitle": "Afet kipi: S2 kısa süreli barınma senaryosunun kullanılabilir toplanma alanı ve N1 bozulmuş ağda yürüyüş erişimi",
      "std.e.k.m2pp": "Kişi başı toplanma alanı",
      "std.e.k.area": "Kullanılabilir toplanma alanı",
      "std.e.k.deficit": "{thr} m²/kişi mahalle açığı toplamı",
      "std.e.k.walk5": "{m} dk afet yürüyüşü (N1)",
      "std.e.k.walk10": "{m} dk afet yürüyüşü (N1)",
      "std.e.k.sites_cnt": "{n} kapasiteli alan",
      "std.e.k.cap": "Kapasite: {n} kişi",
      "std.e.k.run_thr": "Koşu eşiği {s} s içinde: {v}",
      "std.e.m.m2_pp": "Toplanma alanı (m²/kişi)",
      "std.e.px.ewalk_5m": "5 dk afet yürüyüşü (N1 + bağlantı)",
      "std.e.px.ewalk_10m": "10 dk afet yürüyüşü (N1 + bağlantı)",
      "std.e.card.sites": "Kapasiteli alan sayısı",
      "std.e.card.zero": "Kapasitesi 0 olan alan",
      "std.e.card.cap": "Kapasite (kişi)",
      "std.e.card.area": "Kullanılabilir toplanma alanı",
      "std.e.card.m2pp": "Kişi başı toplanma alanı",
      "std.e.card.def": "Açık · {thr} m²/kişi",
      "std.e.rules.intro": "Afet kipi planlama referanslarıdır, yasal uyum denetimi değildir. Alan, S2 senaryosunda kenar çekilmesi, enkaz gölgesi ve eğim düşülmüş kullanılabilir toplanma alanıdır (usable_m2_S2; model kapasitesi = alan / 3,5 m² kişi başı). 1,0 ve 2,5 m²/kişi değişkenleri birleşik uyum sayımına katılmaz. Yürüyüş süresi N1 ağ maliyetine düğüm bağlantı süresi eklenerek hesaplanır.",
      "std.e.rules.variant": "Değişken",
      "std.e.dist.chart": "İlçelere göre kişi başı kullanılabilir toplanma alanı ve referans eşikler",
      "std.e.col.sites": "Alan",
      "std.e.col.area": "Toplanma (m²)",
      "std.e.col.walk10": "10 dk %",
      "std.e.upgrade_note": "Afet kipinde yeni alan (create) ve iyileştirme (upgrade) adaylarının ikisi de dK_S2 kapasitesi ve kullanılabilir toplanma alanı ekler. Kapasitesi 0 olan mevcut alanlar 0 m² sayılır; eksik veri değildir.",
      "std.e.portfolio_meta": "Portföy: {nc} yeni alan · {nu} iyileştirme · +{m2} m² kullanılabilir toplanma alanı (+{k} kişi kapasite).",
      "std.e.scenario_warn": "Bu koşunun kapasite senaryosu ({s}) S2 değil; tablo S2 kullanılabilir alanlarıyla hesaplanır.",
      "std.e.daily_run_warn": "Seçilen koşu gündelik bir koşu; afet kipinde yalnız adayların S2 kapasitesi okunur."
    },
    en: {
      "std.title": "Green-Space Standards",
      "std.subtitle": "Per-capita area, proximity and park-size metrics by neighbourhood and district",
      "std.run": "Published run",
      "std.run_none": "No published run (baseline only)",
      "std.run_final": "final",
      "std.run_not_final": "not final",
      "std.sol": "Portfolio (solution)",
      "std.sol_none": "Status quo (no portfolio)",
      "std.sol_opt": "{id} · {nc} create + {nu} upgrade",
      "std.sol_empty": "{id} · empty portfolio",
      "std.view": "View",
      "std.v.before": "Before",
      "std.v.after": "After",
      "std.v.diff": "Change",
      "std.no_portfolio_diff": "Select a portfolio above to inspect changes; currently showing the baseline only.",
      "std.loading": "Evaluating green-space standards…",
      "std.tab.map": "Map",
      "std.tab.rules": "Rules",
      "std.tab.districts": "Districts",
      "std.tab.deficits": "Deficits",
      "std.k.m2pp": "Park area per person",
      "std.k.area": "Total park area",
      "std.k.deficit": "Sum of mahalle deficits at {thr} m²/person",
      "std.k.no_rules": "No active rule",
      "std.k.rule_off": "Rule disabled",
      "std.k.def_missing": "No data in {n} mahalles",
      "std.k.walk5": "{m}-min walk coverage",
      "std.k.euclid": "Euclidean {d} m coverage",
      "std.k.comply": "Meeting enabled rules",
      "std.k.mah_unit": "{m} / {n} mahalles",
      "std.k.parks_cnt": "{n} parks",
      "std.map.mode": "Map metric",
      "std.m.m2_pp": "Area per person (m²/person)",
      "std.m.compliance": "Compliance map",
      "std.m.proximity": "Proximity map",
      "std.comp_rule": "Compliance rule",
      "std.comp_all": "All enabled rules",
      "std.prox_rule": "Proximity measure",
      "std.px.walk_5m": "5-min walk (network)",
      "std.px.walk_10m": "10-min walk (network)",
      "std.px.euclid_300m": "Euclidean 300 m (straight-line)",
      "std.lg.meets": "Meets",
      "std.lg.fails": "Does not meet",
      "std.lg.nd": "No data (no demand nodes)",
      "std.lg.zero": "No change",
      "std.lg.better": "increase / improvement",
      "std.lg.worse": "decrease",
      "std.click_hint": "Click a mahalle on the map for details.",
      "std.card.pop": "Demand population (nodes)",
      "std.card.parks": "Daily park count",
      "std.card.area": "Park area",
      "std.card.m2pp": "Area per person",
      "std.card.def_mpyy": "Spatial plan deficit",
      "std.card.def_who": "WHO benchmark deficit",
      "std.card.tiers": "Park size tiers",
      "std.card.count": "Count",
      "std.card.ha": "Area (ha)",
      "std.card.pop_ha": "Persons / ha",
      "std.rules.intro": "Toggle rules and edit thresholds below. The 10 m²/person figure is a planning standard measured here against existing park area; the '3' (visible trees) and '30' (30% canopy) components require tree data and stay No data.",
      "std.rules.threshold": "Threshold",
      "std.rules.target_share": "Target coverage (%)",
      "std.rules.apply": "Apply rules",
      "std.rules.reset": "Reset defaults",
      "std.rules.fixed": "Fixed tiers / no data",
      "std.dist.chart": "Per-capita park area by district vs. standard threshold",
      "std.dist.table": "District summary",
      "std.dist.tiers_title": "FUR park size tiers (overall)",
      "std.col.ilce": "District",
      "std.col.mahalle": "Mahalle",
      "std.col.pop": "Population",
      "std.col.parks": "Parks",
      "std.col.area_ha": "Area (ha)",
      "std.col.m2pp": "m²/person",
      "std.col.def": "Deficit (m²)",
      "std.col.walk5": "5m %",
      "std.col.euclid": "Euclid %",
      "std.col.comp": "Meets",
      "std.def.note": "Descriptive deficit listing; sorting is not a normative priority ranking. Click any row to fly to the mahalle.",
      "std.def.search": "Search mahalle or district…",
      "std.def.filter_ilce": "District filter",
      "std.def.all_ilce": "All districts",
      "std.def.count": "Showing {n} mahalles",
      "std.upgrade_note": "Upgrade candidates add capacity, not park area or count; in proximity they only affect nodes whose access improves.",
      "std.portfolio_meta": "Portfolio: {nc} create (+{ha} ha) · {nu} upgrade (0 added area).",
      "std.dl": "Download",
      "std.u.m2": "m²",
      "std.u.m2pp": "m²/person",
      "std.u.pp": "pp",
      "std.mode": "Mode",
      "std.mode.daily": "Everyday",
      "std.mode.emergency": "Emergency",
      "std.mode.auto": "Switched to Emergency mode because the selected run is an emergency run.",
      "std.mode.auto_daily": "Switched to Everyday mode because the selected run is an everyday run.",
      "std.e.subtitle": "Emergency mode: usable assembly area of the S2 short-term shelter scenario and walking access on the degraded N1 network",
      "std.e.k.m2pp": "Assembly area per person",
      "std.e.k.area": "Usable assembly area",
      "std.e.k.deficit": "Sum of mahalle deficits at {thr} m²/person",
      "std.e.k.walk5": "{m}-min emergency walk (N1)",
      "std.e.k.walk10": "{m}-min emergency walk (N1)",
      "std.e.k.sites_cnt": "{n} sites with capacity",
      "std.e.k.cap": "Capacity: {n} persons",
      "std.e.k.run_thr": "Within run threshold {s} s: {v}",
      "std.e.m.m2_pp": "Assembly area (m²/person)",
      "std.e.px.ewalk_5m": "5-min emergency walk (N1 + connector)",
      "std.e.px.ewalk_10m": "10-min emergency walk (N1 + connector)",
      "std.e.card.sites": "Sites with capacity",
      "std.e.card.zero": "Sites with zero capacity",
      "std.e.card.cap": "Capacity (persons)",
      "std.e.card.area": "Usable assembly area",
      "std.e.card.m2pp": "Assembly area per person",
      "std.e.card.def": "Deficit · {thr} m²/person",
      "std.e.rules.intro": "Emergency mode rules are planning references, not legal compliance checks. Area is the S2 usable assembly area after edge setback, debris shadow and slope deductions (usable_m2_S2; model capacity = area / 3.5 m² per person). The 1.0 and 2.5 m²/person variants are not part of the combined count. Walking time is the N1 network cost plus the node connector time.",
      "std.e.rules.variant": "Variant",
      "std.e.dist.chart": "Usable assembly area per person by district vs. reference thresholds",
      "std.e.col.sites": "Sites",
      "std.e.col.area": "Assembly (m²)",
      "std.e.col.walk10": "10m %",
      "std.e.upgrade_note": "In emergency mode both create and upgrade candidates add dK_S2 capacity and usable assembly area. Existing sites with zero capacity count as 0 m², not as missing data.",
      "std.e.portfolio_meta": "Portfolio: {nc} create · {nu} upgrade · +{m2} m² usable assembly area (+{k} persons capacity).",
      "std.e.scenario_warn": "This run's capacity scenario ({s}) is not S2; the table uses S2 usable areas.",
      "std.e.daily_run_warn": "The selected run is an everyday run; emergency mode only reads the candidates' S2 capacity."
    }
  });

  const S = {
    ready: false,
    busy: false,
    error: null,
    msg: null,
    runs: [],
    runId: "",
    sols: [],
    solId: "",
    defaultRules: [],
    rulesDraft: [],
    evalMah: null,
    evalIlce: null,
    tab: "map",
    view: "after",      // before | after | diff
    mapMetric: "m2_pp", // m2_pp | compliance | proximity
    compRule: "all",    // all | mpyy_10 | who_9 | walk_5m | walk_10m | euclid_300m
    proxRule: "walk_5m",// walk_5m | walk_10m | euclid_300m
    cardId: "",
    sortKey: "deficit",
    sortDesc: true,
    search: "",
    filterIlce: "",
    mode: "daily",      // daily | emergency
    rulesByMode: {}
  };
  /* Field and rule map per mode; daily values reproduce the original daily view exactly. */
  const MODE_CFG = {
    daily: {
      m2pp: "m2_per_person", area: "park_area_m2", count: "park_count", defRule: "mpyy_10", refRule: "who_9",
      comp: ["all", "mpyy_10", "who_9", "walk_5m", "walk_10m", "euclid_300m"],
      prox: ["walk_5m", "walk_10m", "euclid_300m"], kpiProx: ["walk_5m", "euclid_300m"], thrDefault: 10
    },
    emergency: {
      m2pp: "assembly_m2_per_person", area: "assembly_m2", count: "site_count", defRule: "afad_1_5", refRule: "afad_2_5",
      comp: ["all", "afad_1_5", "afad_1_0", "afad_2_5", "ewalk_5m", "ewalk_10m"],
      prox: ["ewalk_5m", "ewalk_10m"], kpiProx: ["ewalk_5m", "ewalk_10m"], thrDefault: 1.5
    }
  };
  const isEm = () => S.mode === "emergency";
  const MC = () => MODE_CFG[S.mode] || MODE_CFG.daily;
  const pxLabel = id => t(id.startsWith("ewalk") ? `std.e.px.${id}` : `std.px.${id}`);
  const runRole = id => { const s = String(id || "").toLowerCase(); return /afet/.test(s) ? "emergency" : /gundelik/.test(s) ? "daily" : null; };
  let panelApi = null, bound = false, mapBound = false, seq = 0;

  /* ---------------- helpers ---------------- */
  const isTR = () => ext.lang() !== "en";
  const nd = () => `<span class="std-nd">${esc(t("ext.no_data"))}</span>`;
  const num = v => (v === null || v === undefined || !Number.isFinite(+v)) ? null : +v;
  const f0 = v => num(v) === null ? nd() : esc(ext.fmt(v, 0));
  const f1 = v => num(v) === null ? nd() : esc(ext.fmt(v, 1));
  const f2 = v => num(v) === null ? nd() : esc(ext.fmt(v, 2));
  const pctText = v => { const x = ext.fmt(v * 100, 1); return isTR() ? `%${x}` : `${x}%`; };
  const pct = v => num(v) === null ? nd() : esc(pctText(v));
  const signed = (v, d = 1) => num(v) === null ? nd() : esc((v > 0 ? "+" : v < 0 ? "−" : "") + ext.fmt(Math.abs(v), d));
  const opt = (value, label, sel, dis) => `<option value="${esc(value)}"${sel ? " selected" : ""}${dis ? " disabled" : ""}>${esc(label)}</option>`;
  const isOpen = () => panelApi && !panelApi.el.hidden;
  const placeOf = p => ([p.ilce_ad, p.mahalle_ad].filter(Boolean).join(" · ") || ext.placeName(p.ilce_key, p.mahalle_key)) || String(p.unit_id || "");
  const effectiveView = () => (S.solId ? S.view : "before");
  const suffix = () => effectiveView() === "before" ? "before" : "after";
  const activeRule = id => (S.evalMah && S.evalMah.rules || S.rulesDraft).find(r => r.id === id);
  const mpyyThreshold = () => { const r = activeRule("mpyy_10"); return r && num(r.threshold) ? +r.threshold : 10; };
  const whoThreshold = () => { const r = activeRule("who_9"); return r && num(r.threshold) ? +r.threshold : 9; };
  const thrOf = (id, fb) => { const r = activeRule(id); return r && num(r.threshold) ? +r.threshold : fb; };
  const defThreshold = () => thrOf(MC().defRule, MC().thrDefault);
  const fmtThr = v => ext.fmt(v, Number.isInteger(v) ? 0 : Number.isInteger(Math.round(v * 1000) / 100) ? 1 : 2);
  const ruleOn = id => { const r = activeRule(id); return !r || r.enabled !== false; };
  // deficit sums are null ("Veri yok") when any populated mahalle is unknown; never zero-filled
  const haOf = v => num(v) === null ? nd() : `${f1(v / 10000)} ha`;
  const haDiff = (a, b) => (num(a) === null || num(b) === null) ? nd() : `${signed((a - b) / 10000, 1)} ha`;
  const defMissing = (f, rid) => { const n = num(f[`mahalle_deficit_sum_${rid}_n_missing`]);
    return n ? ` · ${esc(t("std.k.def_missing", { n: ext.fmt(n, 0) }))}` : ""; };
  // combined-compliance KPI: "no active rule" instead of a no-data count
  const compOf = (f, cc, suf, diff) => {
    if (cc.status === "no_rules" || cc.n_rules === 0) return { val: esc(t("std.k.no_rules")), before: esc(t("std.k.no_rules")) };
    const b = num(cc.meets_before), a = num(cc.meets_after);
    const val = diff ? ((a === null || b === null) ? nd() : signed(a - b, 0))
      : (num(cc[`meets_${suf}`]) === null ? nd() : esc(t("std.k.mah_unit", { m: ext.fmt(cc[`meets_${suf}`], 0), n: ext.fmt(f.populated_mahalle_count, 0) })));
    return { val, before: b === null ? nd() : esc(ext.fmt(b, 0)) };
  };
  function rulesParam() {
    if (!S.rulesDraft.length) return "";
    const out = {};
    S.rulesDraft.forEach(r => {
      const entry = { enabled: !!r.enabled };
      if (r.editable && num(r.threshold) !== null) entry.threshold = +r.threshold;
      if (r.target_share !== null && r.target_share !== undefined && num(r.target_share) !== null) entry.target_share = +r.target_share;
      out[r.id] = entry;
    });
    return JSON.stringify(out);
  }

  function queryString(scale) {
    const qs = new URLSearchParams();
    if (scale) qs.set("scale", scale);
    if (S.runId && S.solId) { qs.set("run_id", S.runId); qs.set("solution_id", S.solId); }
    const rp = rulesParam();
    if (rp) qs.set("rules", rp);
    if (isEm()) qs.set("mode", "emergency");
    return qs.toString();
  }

  async function rulesFor(mode) {
    if (!S.rulesByMode[mode]) {
      const res = await ext.api(`${API}/rules${mode === "emergency" ? "?mode=emergency" : ""}`);
      S.rulesByMode[mode] = res.rules || [];
    }
    return S.rulesByMode[mode];
  }

  async function setMode(mode, opts = {}) {
    if (!MODE_CFG[mode]) return;
    if (mode === S.mode && !opts.force) { if (opts.evaluate !== false) await evaluateAll(); return; }
    try {
      const rules = await rulesFor(mode);
      S.mode = mode;
      S.defaultRules = rules;
      S.rulesDraft = JSON.parse(JSON.stringify(rules));
      S.evalMah = null; S.evalIlce = null;
      S.compRule = "all";
      S.proxRule = MODE_CFG[mode].prox[0];
      S.sortKey = "deficit"; S.sortDesc = true;
      if (opts.msg) S.msg = opts.msg;
    } catch (e) { S.error = e.message; render(); return; }
    if (opts.evaluate !== false) await evaluateAll(); else render();
  }

  /* ---------------- data loading ---------------- */
  async function init() {
    S.error = null; render();
    try {
      const [rulesRes, runsRes] = await Promise.all([
        ext.api(`${API}/rules`),
        ext.api("/api/v1/final-runs").catch(() => ({ runs: [] }))
      ]);
      S.defaultRules = rulesRes.rules || [];
      S.rulesByMode.daily = S.defaultRules;
      S.rulesDraft = JSON.parse(JSON.stringify(S.defaultRules));
      S.runs = (runsRes.runs || []).filter(r => !r.load_error);
      const activeRun = S.runs.find(r => !r.superseded) || S.runs[0];
      if (!S.runId && activeRun) S.runId = activeRun.run_id;
      S.ready = true;
      panelApi && panelApi.setProvenance(rulesRes.provenance);
      render();
      if (S.runId) await loadSolutions(false);
      await evaluateAll();
    } catch (e) {
      S.error = e.message;
      render();
    }
  }

  async function loadSolutions(andEvaluate = true) {
    S.sols = [];
    if (!S.runId) { S.solId = ""; if (andEvaluate) await evaluateAll(); else render(); return; }
    try {
      const front = await ext.api(`/api/v1/final-runs/${encodeURIComponent(S.runId)}/front`);
      S.sols = front.solutions || [];
      if (S.solId && !S.sols.some(s => s.id === S.solId)) S.solId = "";
    } catch (e) {
      S.sols = [];
      S.solId = "";
      S.msg = e.message;
    }
    if (andEvaluate) await evaluateAll(); else render();
  }

  async function evaluateAll() {
    const my = ++seq;
    S.busy = true; S.error = null;
    panelApi && panelApi.busy(true);
    render();
    try {
      const [mah, ilce] = await Promise.all([
        ext.api(`${API}/evaluate?${queryString("mahalle")}`),
        ext.api(`${API}/evaluate?${queryString("ilce")}`)
      ]);
      if (my !== seq) return;
      if ((mah.mode || "daily") !== S.mode) return;
      S.evalMah = mah;
      S.evalIlce = ilce;
      if (mah.rules) S.rulesDraft = JSON.parse(JSON.stringify(mah.rules));
      if (S.solId && S.view === "before") S.view = "after";
      panelApi && panelApi.setProvenance(mah.provenance);
    } catch (e) {
      if (my === seq) S.error = e.message;
    } finally {
      if (my === seq) {
        S.busy = false;
        panelApi && panelApi.busy(false);
        render();
        drawMap();
      }
    }
  }

  /* ---------------- map ---------------- */
  function bindMap(m) {
    if (mapBound) return; mapBound = true;
    m.on("click", `${SRC}-fill`, e => {
      if (ext.isDrawing() || !isOpen()) return;
      const f = e.features && e.features[0]; if (!f) return;
      S.cardId = String(f.properties.unit_id || "");
      if (S.tab !== "map") S.tab = "map";
      render();
      updateSelectionFilter();
    });
    m.on("mouseenter", `${SRC}-fill`, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = "pointer"; });
    m.on("mouseleave", `${SRC}-fill`, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = ""; });
  }

  function ensureLayers() {
    const m = ext.getMap(); if (!m) return false;
    if (!m.getSource(SRC)) ext.setGeoJSON(SRC, { type: "FeatureCollection", features: [] });
    ext.addLayerOnce({ id: `${SRC}-fill`, type: "fill", source: SRC, paint: { "fill-color": ["coalesce", ["get", "_c"], "rgba(0,0,0,0)"], "fill-opacity": 0.68 } });
    ext.addLayerOnce({ id: `${SRC}-line`, type: "line", source: SRC, paint: { "line-color": ext.isDark() ? "rgba(255,255,255,0.28)" : "rgba(60,50,40,0.28)", "line-width": 0.6 } });
    ext.addLayerOnce({ id: `${SRC}-sel`, type: "line", source: SRC, filter: ["==", ["get", "unit_id"], ""], paint: { "line-color": ext.isDark() ? "#f2efe8" : "#2d2925", "line-width": 2.5 } });
    bindMap(m);
    return true;
  }

  function updateSelectionFilter() {
    const m = ext.getMap();
    if (m && m.getLayer(`${SRC}-sel`)) m.setFilter(`${SRC}-sel`, ["==", ["get", "unit_id"], S.cardId || ""]);
  }

  function divergingZeroScale(values, unit, digits) {
    const R = ext.ramp("diverge", 7);
    const finite = values.filter(Number.isFinite);
    const maxAbs = finite.length ? Math.max(...finite.map(Math.abs)) : 0;
    const steps = maxAbs > 0 ? [maxAbs / 3, (2 * maxAbs) / 3, maxAbs] : [];
    const good = [R[2], R[1], R[0]], bad = [R[4], R[5], R[6]];
    const eps = maxAbs * 1e-6 + 1e-9;
    const color = v => {
      if (!Number.isFinite(v)) return null;
      if (Math.abs(v) <= eps) return R[3];
      let i = steps.findIndex(s => Math.abs(v) <= s + eps); if (i < 0) i = 2;
      return (v > 0 ? good : bad)[i];
    };
    const legend = [];
    if (steps.length) {
      [2, 1, 0].forEach(i => legend.push({ c: good[i], label: `+${ext.fmt(i ? steps[i - 1] : 0, digits)} – +${ext.fmt(steps[i], digits)} ${unit} · ${t("std.lg.better")}` }));
      legend.push({ c: R[3], label: t("std.lg.zero") });
      [0, 1, 2].forEach(i => legend.push({ c: bad[i], label: `−${ext.fmt(i ? steps[i - 1] : 0, digits)} – −${ext.fmt(steps[i], digits)} ${unit} · ${t("std.lg.worse")}` }));
    } else legend.push({ c: R[3], label: t("std.lg.zero") });
    return { color, legend };
  }

  function thresholdDivergingScale(thr, unit, dg = 1) {
    // Diverging around the threshold: red/orange below threshold, sky/teal at or above threshold
    const cFail2 = "#b2182b", cFail1 = "#ef8a62", cOk1 = "#67a9cf", cOk2 = "#1f9b8e";
    const cuts = [thr * 0.5, thr, thr * 1.5];
    const color = v => {
      if (!Number.isFinite(v)) return null;
      if (v < cuts[0]) return cFail2;
      if (v < cuts[1]) return cFail1;
      if (v < cuts[2]) return cOk1;
      return cOk2;
    };
    const legend = [
      { c: cFail2, label: `< ${ext.fmt(cuts[0], dg)} ${unit}` },
      { c: cFail1, label: `${ext.fmt(cuts[0], dg)} – < ${ext.fmt(cuts[1], dg)} ${unit}` },
      { c: cOk1, label: `${ext.fmt(cuts[1], dg)} – < ${ext.fmt(cuts[2], dg)} ${unit}` },
      { c: cOk2, label: `≥ ${ext.fmt(cuts[2], dg)} ${unit}` }
    ];
    return { color, legend };
  }

  function proximityShareScale() {
    const R = ext.ramp("teal", 5);
    const cuts = [0.25, 0.50, 0.80, 0.95];
    const color = v => {
      if (!Number.isFinite(v)) return null;
      if (v < cuts[0]) return R[0];
      if (v < cuts[1]) return R[1];
      if (v < cuts[2]) return R[2];
      if (v < cuts[3]) return R[3];
      return R[4];
    };
    const legend = [
      { c: R[0], label: isTR() ? "< %25" : "< 25%" },
      { c: R[1], label: isTR() ? "%25 – %50" : "25% – 50%" },
      { c: R[2], label: isTR() ? "%50 – %80" : "50% – 80%" },
      { c: R[3], label: isTR() ? "%80 – %95" : "80% – 95%" },
      { c: R[4], label: isTR() ? "≥ %95" : "≥ 95%" }
    ];
    return { color, legend };
  }

  function mapModel() {
    if (!S.evalMah || !S.evalMah.features) return null;
    const ndColor = ext.isDark() ? "#4a443c" : "#d9d2c7";
    const ev = effectiveView();
    const suf = suffix();
    let get, scale;
    if (S.mapMetric === "compliance") {
      const key = `compliant_${S.compRule}_${suf}`;
      get = p => (p[key] === true ? "ok" : p[key] === false ? "no" : null);
      const cOk = "#1f9b8e", cNo = "#c96e52";
      scale = {
        color: v => (v === "ok" ? cOk : v === "no" ? cNo : null),
        legend: [{ c: cOk, label: t("std.lg.meets") }, { c: cNo, label: t("std.lg.fails") }]
      };
    } else if (S.mapMetric === "proximity") {
      if (ev === "diff") {
        const key = `${S.proxRule}_share_delta_pp`;
        get = p => num(p[key]);
        scale = divergingZeroScale(S.evalMah.features.map(f => get(f.properties)).filter(v => v !== null), t("std.u.pp"), 1);
      } else {
        const key = `${S.proxRule}_share_${suf}`;
        get = p => num(p[key]);
        scale = proximityShareScale();
      }
    } else {
      const k = MC().m2pp;
      if (ev === "diff") {
        get = p => num(p[`${k}_delta`]);
        scale = divergingZeroScale(S.evalMah.features.map(f => get(f.properties)).filter(v => v !== null), t("std.u.m2pp"), 2);
      } else {
        get = p => num(p[`${k}_${suf}`]);
        scale = isEm() ? thresholdDivergingScale(defThreshold(), t("std.u.m2pp"), 2) : thresholdDivergingScale(mpyyThreshold(), t("std.u.m2pp"));
      }
    }
    scale.legend.push({ c: ndColor, label: t("std.lg.nd") });
    return { get, scale, ndColor };
  }

  function drawMap() {
    if (!isOpen()) return;
    const model = mapModel();
    ext.whenMap(() => {
      if (!isOpen() || !ensureLayers()) return;
      if (!model) { ext.setGeoJSON(SRC, { type: "FeatureCollection", features: [] }); return; }
      const features = S.evalMah.features.map(f => {
        const v = model.get(f.properties);
        const c = v === null ? null : model.scale.color(v);
        return { type: "Feature", geometry: f.geometry, properties: { unit_id: f.properties.unit_id, _c: c || model.ndColor } };
      });
      ext.setGeoJSON(SRC, { type: "FeatureCollection", features });
      updateSelectionFilter();
    });
    renderLegend(model);
  }

  function clearMap() { ext.removeByPrefix(SRC); }

  function renderLegend(model) {
    if (!panelApi) return;
    const el = panelApi.body.querySelector('[data-slot="legend"]'); if (!el) return;
    if (!model) { el.innerHTML = ""; return; }
    el.innerHTML = model.scale.legend.map(l => `<span><i style="background:${esc(l.c)}"></i>${esc(l.label)}</span>`).join("");
  }

  /* ---------------- rendering ---------------- */
  function runLabel(r) {
    const tag = r.research_result_ready ? t("std.run_final") : t("std.run_not_final");
    return `${r.title || r.run_id} · ${String(r.run_id).slice(-8)} · ${tag}`;
  }

  function solLabel(s) {
    const nc = s.nc || 0, nu = s.nu || 0;
    return (nc + nu) > 0 ? t("std.sol_opt", { id: s.id, nc, nu }) : t("std.sol_empty", { id: s.id });
  }

  function render() {
    if (!panelApi) return;
    const body = panelApi.body;
    if (!S.ready) {
      body.innerHTML = S.error ? `<p class="std-err" role="alert">${esc(t("ext.error", { msg: S.error }))}</p>` : `<p class="std-loading">${esc(t("std.loading"))}</p>`;
      return;
    }
    const runsHtml = S.runs.length
      ? S.runs.map(r => opt(r.run_id, runLabel(r), r.run_id === S.runId)).join("")
      : opt("", t("std.run_none"), true, true);
    const solsHtml = [opt("", t("std.sol_none"), !S.solId)]
      .concat(S.sols.map(s => opt(s.id, solLabel(s), s.id === S.solId))).join("");
    const ev = effectiveView();
    const pm = S.evalMah && S.evalMah.portfolio;
    let portNote = "";
    const portWarn = [];
    if (pm && pm.portfolio_applied) {
      if (isEm()) {
        portNote = t("std.e.portfolio_meta", { nc: ext.fmt(pm.n_create, 0), nu: ext.fmt(pm.n_upgrade, 0), m2: ext.fmt(pm.added_assembly_m2 || 0, 0), k: ext.fmt(pm.added_capacity_persons || 0, 0) });
        if (pm.run_role === "gundelik") portWarn.push(t("std.e.daily_run_warn"));
        else if (pm.scenario_matches === false && pm.run_scenario) portWarn.push(t("std.e.scenario_warn", { s: pm.run_scenario }));
      } else {
        portNote = t("std.portfolio_meta", { nc: ext.fmt(pm.n_create, 0), ha: ext.fmt((pm.added_area_m2 || 0) / 10000, 1), nu: ext.fmt(pm.n_upgrade, 0) });
      }
    }
    const modeRow = `<div class="std-view-row std-mode-row">
        <span class="ext-note">${esc(t("std.mode"))}</span>
        <div class="std-seg" role="group" aria-label="${esc(t("std.mode"))}">
          ${["daily", "emergency"].map(m => `<button type="button" class="ext-btn" data-mode="${m}" aria-pressed="${S.mode === m}">${esc(t(`std.mode.${m}`))}</button>`).join("")}
        </div>
      </div>
      ${isEm() ? `<p class="ext-note std-mode-sub">${esc(t("std.e.subtitle"))}</p>` : ""}`;

    body.innerHTML = `<div class="std-root${isEm() ? " is-emergency" : ""}">
      ${modeRow}
      <div class="std-top">
        <label class="ext-field">${esc(t("std.run"))}<select data-bind="run"${S.runs.length ? "" : " disabled"}>${runsHtml}</select></label>
        <label class="ext-field">${esc(t("std.sol"))}<select data-bind="sol"${S.runs.length ? "" : " disabled"}>${solsHtml}</select></label>
      </div>
      <div class="std-view-row">
        <span class="ext-note">${esc(t("std.view"))}</span>
        <div class="std-seg" role="group" aria-label="${esc(t("std.view"))}">
          ${["before", "after", "diff"].map(v => `<button type="button" class="ext-btn" data-view="${v}" aria-pressed="${S.view === v}"${!S.solId && v !== "before" ? " disabled" : ""}>${esc(t(`std.v.${v}`))}</button>`).join("")}
        </div>
      </div>
      ${portNote ? `<p class="ext-note">${esc(portNote)}</p>` : ""}
      ${portWarn.map(w => `<p class="std-warn">${esc(w)}</p>`).join("")}
      ${!S.solId && S.view === "diff" ? `<p class="std-warn">${esc(t("std.no_portfolio_diff"))}</p>` : ""}
      ${S.msg ? `<p class="std-warn" role="status">${esc(S.msg)}</p>` : ""}
      ${S.error ? `<p class="std-err" role="alert">${esc(t("ext.error", { msg: S.error }))}</p>` : ""}
      ${S.busy && !S.evalMah ? `<p class="std-loading">${esc(t("std.loading"))}</p>` : ""}
      ${S.evalMah ? kpis(ev) : ""}
      <div class="ext-tabs" role="tablist">
        ${["map", "rules", "districts", "deficits"].map(k => `<button type="button" role="tab" data-tab="${k}" aria-selected="${S.tab === k}">${esc(t(`std.tab.${k}`))}</button>`).join("")}
      </div>
      <div class="std-pane" role="tabpanel">${S.evalMah ? pane(ev) : ""}</div>
      ${S.evalMah ? `<div class="std-dl"><span>${esc(t("std.dl"))}</span>
        <button type="button" class="ext-btn" data-act="csv">${esc(t("ext.download_csv"))}</button>
        <button type="button" class="ext-btn" data-act="geojson">${esc(t("ext.download_geojson"))}</button></div>` : ""}
    </div>`;
    drawCharts();
    renderLegend(mapModel());
  }

  function kpisEmergency(ev) {
    const f = S.evalMah.fur_totals;
    const cc = f.compliance_counts || {};
    const allCc = cc.all || {}, c15Raw = cc.afad_1_5 || {};
    const suf = ev === "before" ? "before" : "after";
    const diff = ev === "diff";
    const u = esc(t("std.u.m2pp")), ppU = esc(t("std.u.pp"));
    const m2Val = diff ? `${signed(f.assembly_m2_per_person_delta, 2)} ${u}` : `${f2(f[`assembly_m2_per_person_${suf}`])} ${u}`;
    const areaVal = diff ? haDiff(f.assembly_m2_after, f.assembly_m2_before) : haOf(f[`assembly_m2_${suf}`]);
    const defB = f.mahalle_deficit_sum_afad_1_5_before, defA = f.mahalle_deficit_sum_afad_1_5_after;
    const defVal = diff ? haDiff(defA, defB) : haOf(f[`mahalle_deficit_sum_afad_1_5_${suf}`]);
    const w5Val = diff ? `${signed(f.ewalk_5m_share_delta_pp, 1)} ${ppU}` : pct(f[`ewalk_5m_share_${suf}`]);
    const w10Val = diff ? `${signed(f.ewalk_10m_share_delta_pp, 1)} ${ppU}` : pct(f[`ewalk_10m_share_${suf}`]);
    const c15Off = c15Raw.status === "disabled" || !ruleOn("afad_1_5");
    const c15 = c15Off ? { val: esc(t("std.k.rule_off")), before: esc(t("std.k.rule_off")) } : compOf(f, c15Raw, suf, diff);
    const comp = compOf(f, allCc, suf, diff);
    const rt = f.run_access_threshold;
    const rtNote = rt && num(rt.threshold_s) !== null
      ? `<small>${esc(t("std.e.k.run_thr", { s: ext.fmt(rt.threshold_s, 0), v: "" }))}${pct(rt.share_before)}${S.solId ? ` → ${pct(rt.share_after)}` : ""}</small>` : "";
    const r15 = activeRule("afad_1_5");
    const thr15 = fmtThr(thrOf("afad_1_5", 1.5));
    const r15Title = r15 ? (isTR() ? r15.title_tr : r15.title_en) : `${thr15} ${t("std.u.m2pp")}`;
    return `<div class="ext-kpis std-kpis">
      <div class="ext-kpi"><b>${m2Val}</b><span>${esc(t("std.e.k.m2pp"))}</span><small>${esc(t("std.v.before"))}: ${f2(f.assembly_m2_per_person_before)}</small></div>
      <div class="ext-kpi"><b>${areaVal}</b><span>${esc(t("std.e.k.area"))}</span><small>${esc(t("std.e.k.sites_cnt", { n: ext.fmt(f[`site_count_${suf}`], 0) }))} · ${esc(t("std.e.k.cap", { n: ext.fmt(f[`capacity_persons_${suf}`], 0) }))}</small></div>
      <div class="ext-kpi"><b>${defVal}</b><span>${esc(t("std.e.k.deficit", { thr: thr15 }))}</span><small>${esc(t("std.v.before"))}: ${haOf(defB)}${defMissing(f, "afad_1_5")}</small></div>
      <div class="ext-kpi"><b>${w5Val}</b><span>${esc(t("std.e.k.walk5", { m: fmtThr(thrOf("ewalk_5m", 300) / 60) }))}</span><small>${esc(t("std.v.before"))}: ${pct(f.ewalk_5m_share_before)}</small></div>
      <div class="ext-kpi"><b>${w10Val}</b><span>${esc(t("std.e.k.walk10", { m: fmtThr(thrOf("ewalk_10m", 600) / 60) }))}</span><small>${esc(t("std.v.before"))}: ${pct(f.ewalk_10m_share_before)}</small>${rtNote}</div>
      <div class="ext-kpi"><b>${c15.val}</b><span>${esc(r15Title)}</span><small>${esc(t("std.v.before"))}: ${c15.before}</small></div>
      <div class="ext-kpi"><b>${comp.val}</b><span>${esc(t("std.k.comply"))}</span><small>${esc(t("std.v.before"))}: ${comp.before}</small></div>
    </div>`;
  }

  function kpis(ev) {
    if (isEm()) return kpisEmergency(ev);
    const f = S.evalMah.fur_totals;
    const cc = f.compliance_counts || {};
    const allCc = cc.all || {};
    const suf = ev === "before" ? "before" : "after";
    const diff = ev === "diff";
    const m2Val = diff ? `${signed(f.m2_per_person_delta, 2)} ${esc(t("std.u.m2pp"))}` : `${f2(f[`m2_per_person_${suf}`])} ${esc(t("std.u.m2pp"))}`;
    const areaVal = diff ? `+${ext.fmt((f.park_area_m2_delta || 0) / 10000, 1)} ha` : `${f1((f[`park_area_m2_${suf}`] || 0) / 10000)} ha`;
    const defKey = `mahalle_deficit_sum_mpyy_10_${suf}`;
    const defVal = diff ? haDiff(f.mahalle_deficit_sum_mpyy_10_after, f.mahalle_deficit_sum_mpyy_10_before) : haOf(f[defKey]);
    const w5Val = diff ? `${signed(f.walk_5m_share_delta_pp, 1)} ${esc(t("std.u.pp"))}` : pct(f[`walk_5m_share_${suf}`]);
    const e3Val = diff ? `${signed(f.euclid_300m_share_delta_pp, 1)} ${esc(t("std.u.pp"))}` : pct(f[`euclid_300m_share_${suf}`]);
    const comp = compOf(f, allCc, suf, diff);
    return `<div class="ext-kpis std-kpis">
      <div class="ext-kpi"><b>${m2Val}</b><span>${esc(t("std.k.m2pp"))}</span><small>${esc(t("std.v.before"))}: ${f2(f.m2_per_person_before)}</small></div>
      <div class="ext-kpi"><b>${areaVal}</b><span>${esc(t("std.k.area"))}</span><small>${esc(t("std.k.parks_cnt", { n: ext.fmt(f[`park_count_${suf}`], 0) }))}</small></div>
      <div class="ext-kpi"><b>${defVal}</b><span>${esc(t("std.k.deficit", { thr: fmtThr(mpyyThreshold()) }))}</span><small>${esc(t("std.v.before"))}: ${haOf(f.mahalle_deficit_sum_mpyy_10_before)}${defMissing(f, "mpyy_10")}</small></div>
      <div class="ext-kpi"><b>${w5Val}</b><span>${esc(t("std.k.walk5", { m: fmtThr(thrOf("walk_5m", 300) / 60) }))}</span><small>${esc(t("std.v.before"))}: ${pct(f.walk_5m_share_before)}</small></div>
      <div class="ext-kpi"><b>${e3Val}</b><span>${esc(t("std.k.euclid", { d: fmtThr(thrOf("euclid_300m", 300)) }))}</span><small>${esc(t("std.v.before"))}: ${pct(f.euclid_300m_share_before)}</small></div>
      <div class="ext-kpi"><b>${comp.val}</b><span>${esc(t("std.k.comply"))}</span><small>${esc(t("std.v.before"))}: ${comp.before}</small></div>
    </div>`;
  }

  function pane(ev) {
    if (S.tab === "rules") return paneRules();
    if (S.tab === "districts") return paneDistricts(ev);
    if (S.tab === "deficits") return paneDeficits(ev);
    return paneMap(ev);
  }

  function paneMap(ev) {
    const metrics = ["m2_pp", "compliance", "proximity"];
    const compOpts = MC().comp.map(id => {
      const lbl = id === "all" ? t("std.comp_all") : (isTR() ? (activeRule(id)?.title_tr || id) : (activeRule(id)?.title_en || id));
      return opt(id, lbl, S.compRule === id);
    }).join("");
    const proxOpts = MC().prox.map(id => opt(id, pxLabel(id), S.proxRule === id)).join("");
    const metricLabel = k => (isEm() && k === "m2_pp") ? t("std.e.m.m2_pp") : t(`std.m.${k}`);
    return `<div class="std-seg" role="group" aria-label="${esc(t("std.map.mode"))}">
        ${metrics.map(k => `<button type="button" class="ext-btn" data-mapmetric="${k}" aria-pressed="${S.mapMetric === k}">${esc(metricLabel(k))}</button>`).join("")}
      </div>
      ${S.mapMetric === "compliance" ? `<label class="ext-field">${esc(t("std.comp_rule"))}<select data-bind="compRule">${compOpts}</select></label>` : ""}
      ${S.mapMetric === "proximity" ? `<label class="ext-field">${esc(t("std.prox_rule"))}<select data-bind="proxRule">${proxOpts}</select></label>` : ""}
      <div class="ext-legend std-legend" data-slot="legend"></div>
      <p class="ext-note">${esc(t("std.click_hint"))}</p>
      ${isEm() ? mahalleCardEmergency() : mahalleCard(ev)}
      <p class="ext-note">${esc(t(isEm() ? "std.e.upgrade_note" : "std.upgrade_note"))}</p>`;
  }

  function mahalleCardEmergency() {
    if (!S.cardId || !S.evalMah) return "";
    const feat = S.evalMah.features.find(f => String(f.properties.unit_id) === S.cardId);
    if (!feat) return "";
    const p = feat.properties;
    const badge = v => v === true ? `<span class="std-badge std-badge-ok">${esc(t("std.lg.meets"))}</span>`
      : v === false ? `<span class="std-badge std-badge-no">${esc(t("std.lg.fails"))}</span>`
      : `<span class="std-badge std-badge-nd">${esc(t("ext.no_data"))}</span>`;
    const defRows = ["afad_1_5", "afad_1_0", "afad_2_5"].map(id => `<tr><td>${esc(t("std.e.card.def", { thr: ext.fmt(thrOf(id, 0), 2) }))} (${esc(t("std.u.m2"))})</td>
        <td class="num">${f0(p[`deficit_m2_${id}_before`])}</td><td class="num">${f0(p[`deficit_m2_${id}_after`])}</td><td class="num">${signed(p[`deficit_m2_${id}_delta`], 0)}</td></tr>`).join("");
    const proxRows = MC().prox.map(id => `<tr><td>${esc(pxLabel(id))}</td><td class="num">${pct(p[`${id}_share_before`])}</td><td class="num">${pct(p[`${id}_share_after`])}</td><td class="num">${signed(p[`${id}_share_delta_pp`], 1)}</td></tr>`).join("");
    return `<div class="std-card" aria-live="polite">
      <h4>${esc(placeOf(p))} ${badge(p.compliant_all_after)}</h4>
      <p class="ext-note">${esc(t("std.card.pop"))}: ${f0(p.pop)} · ${esc(t("std.e.card.sites"))}: ${f0(p.site_count_before)} → ${f0(p.site_count_after)} · ${esc(t("std.e.card.zero"))}: ${f0(p.zero_capacity_sites)}</p>
      <div class="ext-table-wrap"><table class="ext-table">
        <thead><tr><th></th><th>${esc(t("std.v.before"))}</th><th>${esc(t("std.v.after"))}</th><th>${esc(t("std.v.diff"))}</th></tr></thead>
        <tbody>
          <tr><td>${esc(t("std.e.card.area"))} (${esc(t("std.u.m2"))})</td><td class="num">${f0(p.assembly_m2_before)}</td><td class="num">${f0(p.assembly_m2_after)}</td><td class="num">${signed(p.assembly_m2_delta, 0)}</td></tr>
          <tr><td>${esc(t("std.e.card.cap"))}</td><td class="num">${f0(p.capacity_persons_before)}</td><td class="num">${f0(p.capacity_persons_after)}</td><td class="num">${signed(p.capacity_persons_delta, 0)}</td></tr>
          <tr><td>${esc(t("std.e.card.m2pp"))}</td><td class="num">${f2(p.assembly_m2_per_person_before)}</td><td class="num">${f2(p.assembly_m2_per_person_after)}</td><td class="num">${signed(p.assembly_m2_per_person_delta, 2)}</td></tr>
          ${defRows}
          ${proxRows}
        </tbody>
      </table></div>
    </div>`;
  }

  function mahalleCard() {
    if (!S.cardId || !S.evalMah) return "";
    const feat = S.evalMah.features.find(f => String(f.properties.unit_id) === S.cardId);
    if (!feat) return "";
    const p = feat.properties;
    const badge = v => v === true ? `<span class="std-badge std-badge-ok">${esc(t("std.lg.meets"))}</span>`
      : v === false ? `<span class="std-badge std-badge-no">${esc(t("std.lg.fails"))}</span>`
      : `<span class="std-badge std-badge-nd">${esc(t("ext.no_data"))}</span>`;
    const tierRows = (S.evalMah.tiers || []).map(tr => {
      const k = tr.key;
      const lbl = isTR() ? tr.label_tr : tr.label_en;
      return `<tr><td>${esc(lbl)}</td>
        <td class="num">${f0(p[`tier_${k}_count_before`])} → ${f0(p[`tier_${k}_count_after`])}</td>
        <td class="num">${f2(p[`tier_${k}_area_ha_before`])} → ${f2(p[`tier_${k}_area_ha_after`])}</td>
        <td class="num">${f0(p[`tier_${k}_pop_per_ha_after`])}</td></tr>`;
    }).join("");
    return `<div class="std-card" aria-live="polite">
      <h4>${esc(placeOf(p))} ${badge(p.compliant_all_after)}</h4>
      <p class="ext-note">${esc(t("std.card.pop"))}: ${f0(p.pop)} · ${esc(t("std.card.parks"))}: ${f0(p.park_count_before)} → ${f0(p.park_count_after)}</p>
      <div class="ext-table-wrap"><table class="ext-table">
        <thead><tr><th></th><th>${esc(t("std.v.before"))}</th><th>${esc(t("std.v.after"))}</th><th>${esc(t("std.v.diff"))}</th></tr></thead>
        <tbody>
          <tr><td>${esc(t("std.card.area"))} (${esc(t("std.u.m2"))})</td><td class="num">${f0(p.park_area_m2_before)}</td><td class="num">${f0(p.park_area_m2_after)}</td><td class="num">${signed(p.park_area_m2_delta, 0)}</td></tr>
          <tr><td>${esc(t("std.card.m2pp"))}</td><td class="num">${f2(p.m2_per_person_before)}</td><td class="num">${f2(p.m2_per_person_after)}</td><td class="num">${signed(p.m2_per_person_delta, 2)}</td></tr>
          <tr><td>${esc(t("std.card.def_mpyy"))}</td><td class="num">${f0(p.deficit_m2_mpyy_10_before)}</td><td class="num">${f0(p.deficit_m2_mpyy_10_after)}</td><td class="num">${signed(p.deficit_m2_mpyy_10_delta, 0)}</td></tr>
          <tr><td>${esc(t("std.card.def_who"))}</td><td class="num">${f0(p.deficit_m2_who_9_before)}</td><td class="num">${f0(p.deficit_m2_who_9_after)}</td><td class="num">${signed(p.deficit_m2_who_9_delta, 0)}</td></tr>
          <tr><td>${esc(t("std.px.walk_5m"))}</td><td class="num">${pct(p.walk_5m_share_before)}</td><td class="num">${pct(p.walk_5m_share_after)}</td><td class="num">${signed(p.walk_5m_share_delta_pp, 1)}</td></tr>
          <tr><td>${esc(t("std.px.walk_10m"))}</td><td class="num">${pct(p.walk_10m_share_before)}</td><td class="num">${pct(p.walk_10m_share_after)}</td><td class="num">${signed(p.walk_10m_share_delta_pp, 1)}</td></tr>
          <tr><td>${esc(t("std.px.euclid_300m"))}</td><td class="num">${pct(p.euclid_300m_share_before)}</td><td class="num">${pct(p.euclid_300m_share_after)}</td><td class="num">${signed(p.euclid_300m_share_delta_pp, 1)}</td></tr>
          <tr><td>3-30-300 (3 / 30)</td><td class="num">${nd()}</td><td class="num">${nd()}</td><td class="num"></td></tr>
        </tbody>
      </table></div>
      <h5>${esc(t("std.card.tiers"))}</h5>
      <div class="ext-table-wrap"><table class="ext-table">
        <thead><tr><th></th><th>${esc(t("std.card.count"))}</th><th>${esc(t("std.card.ha"))}</th><th>${esc(t("std.card.pop_ha"))} (${esc(t("std.v.after"))})</th></tr></thead>
        <tbody>${tierRows}</tbody>
      </table></div>
    </div>`;
  }

  function paneRules() {
    const cards = S.rulesDraft.map(r => {
      const title = isTR() ? r.title_tr : r.title_en;
      const src = isTR() ? r.source_tr : r.source_en;
      const note = isTR() ? r.note_tr : r.note_en;
      const unitLbl = isTR() ? r.unit_tr : r.unit_en;
      const statusBadge = (!r.data_available ? `<span class="std-badge std-badge-nd">${esc(t("ext.no_data"))}</span>` : "")
        + (r.variant_of ? `<span class="std-badge std-badge-var">${esc(t("std.e.rules.variant"))}</span>` : "");
      const thrInput = r.editable
        ? `<label>${esc(t("std.rules.threshold"))} (${esc(unitLbl)}): <input type="number" data-rule-thr="${esc(r.id)}" min="${esc(r.min)}" max="${esc(r.max)}" step="${esc(r.step)}" value="${esc(r.threshold)}"></label>`
        : `<span class="ext-note">${esc(t("std.rules.fixed"))}</span>`;
      const shareInput = (r.target_share !== null && r.target_share !== undefined)
        ? `<label>${esc(t("std.rules.target_share"))}: <input type="number" data-rule-share="${esc(r.id)}" min="5" max="100" step="5" value="${esc(Math.round(r.target_share * 100))}"></label>`
        : "";
      return `<article class="std-rule-card${r.enabled ? "" : " is-off"}">
        <div class="std-rule-head">
          <label class="std-rule-toggle"><input type="checkbox" data-rule-en="${esc(r.id)}"${r.enabled ? " checked" : ""}><span>${esc(title)}</span></label>
          ${statusBadge}
        </div>
        <div class="std-rule-inputs">${thrInput}${shareInput}</div>
        <p class="std-rule-src">${esc(src)}</p>
        ${note ? `<p class="std-rule-note">${esc(note)}</p>` : ""}
      </article>`;
    }).join("");
    return `<p class="ext-note">${esc(t(isEm() ? "std.e.rules.intro" : "std.rules.intro"))}</p>
      <div class="std-rule-actions">
        <button type="button" class="ext-btn primary" data-act="apply-rules">${esc(t("std.rules.apply"))}</button>
        <button type="button" class="ext-btn" data-act="reset-rules">${esc(t("std.rules.reset"))}</button>
      </div>
      <div class="std-rule-list">${cards}</div>`;
  }

  function paneDistrictsEmergency(ev) {
    const ilces = (S.evalIlce && S.evalIlce.districts) || [];
    const suf = ev === "before" ? "before" : "after";
    const rows = ilces.map(r => `<tr>
      <td>${esc(r.ilce_ad || ext.districtName(r.ilce_key))}</td>
      <td class="num">${f0(r.pop)}</td>
      <td class="num">${f0(r[`site_count_${suf}`])}</td>
      <td class="num">${f0(r[`assembly_m2_${suf}`])}</td>
      <td class="num">${f2(r[`assembly_m2_per_person_${suf}`])}</td>
      <td class="num">${f0(r[`mahalle_deficit_sum_afad_1_5_${suf}`])}</td>
      <td class="num">${pct(r[`ewalk_5m_share_${suf}`])}</td>
      <td class="num">${pct(r[`ewalk_10m_share_${suf}`])}</td>
    </tr>`).join("");
    const f = S.evalMah.fur_totals;
    const furRow = `<tr class="std-fur-row">
      <td><b>FUR</b></td>
      <td class="num">${f0(f.pop)}</td>
      <td class="num">${f0(f[`site_count_${suf}`])}</td>
      <td class="num">${f0(f[`assembly_m2_${suf}`])}</td>
      <td class="num">${f2(f[`assembly_m2_per_person_${suf}`])}</td>
      <td class="num">${f0(f[`mahalle_deficit_sum_afad_1_5_${suf}`])}</td>
      <td class="num">${pct(f[`ewalk_5m_share_${suf}`])}</td>
      <td class="num">${pct(f[`ewalk_10m_share_${suf}`])}</td>
    </tr>`;
    return `<h5>${esc(t("std.e.dist.chart"))}</h5>
      <div class="ext-chart std-chart" data-slot="districtChart" role="img" aria-label="${esc(t("std.e.dist.chart"))}"></div>
      <h5>${esc(t("std.dist.table"))}</h5>
      <div class="ext-table-wrap"><table class="ext-table">
        <thead><tr><th>${esc(t("std.col.ilce"))}</th><th>${esc(t("std.col.pop"))}</th><th>${esc(t("std.e.col.sites"))}</th><th>${esc(t("std.e.col.area"))}</th><th>${esc(t("std.col.m2pp"))}</th><th>${esc(t("std.col.def"))}</th><th>${esc(t("std.col.walk5"))}</th><th>${esc(t("std.e.col.walk10"))}</th></tr></thead>
        <tbody>${rows}${furRow}</tbody>
      </table></div>`;
  }

  function paneDistricts(ev) {
    if (isEm()) return paneDistrictsEmergency(ev);
    const ilces = (S.evalIlce && S.evalIlce.districts) || [];
    const suf = ev === "before" ? "before" : "after";
    const rows = ilces.map(r => `<tr>
      <td>${esc(r.ilce_ad || ext.districtName(r.ilce_key))}</td>
      <td class="num">${f0(r.pop)}</td>
      <td class="num">${f0(r[`park_count_${suf}`])}</td>
      <td class="num">${f1((r[`park_area_m2_${suf}`] || 0) / 10000)}</td>
      <td class="num">${f2(r[`m2_per_person_${suf}`])}</td>
      <td class="num">${f0(r[`mahalle_deficit_sum_mpyy_10_${suf}`])}</td>
      <td class="num">${pct(r[`walk_5m_share_${suf}`])}</td>
      <td class="num">${pct(r[`euclid_300m_share_${suf}`])}</td>
    </tr>`).join("");
    const f = S.evalMah.fur_totals;
    const tierRows = (S.evalMah.tiers || []).map(tr => {
      const k = tr.key;
      const lbl = isTR() ? tr.label_tr : tr.label_en;
      return `<tr><td>${esc(lbl)}</td>
        <td class="num">${f0(f[`tier_${k}_count_before`])} → ${f0(f[`tier_${k}_count_after`])}</td>
        <td class="num">${f1(f[`tier_${k}_area_ha_before`])} → ${f1(f[`tier_${k}_area_ha_after`])}</td>
        <td class="num">${f0(f[`tier_${k}_pop_per_ha_${suf}`])}</td></tr>`;
    }).join("");
    return `<h5>${esc(t("std.dist.chart"))}</h5>
      <div class="ext-chart std-chart" data-slot="districtChart" role="img" aria-label="${esc(t("std.dist.chart"))}"></div>
      <h5>${esc(t("std.dist.table"))}</h5>
      <div class="ext-table-wrap"><table class="ext-table">
        <thead><tr><th>${esc(t("std.col.ilce"))}</th><th>${esc(t("std.col.pop"))}</th><th>${esc(t("std.col.parks"))}</th><th>${esc(t("std.col.area_ha"))}</th><th>${esc(t("std.col.m2pp"))}</th><th>${esc(t("std.col.def"))}</th><th>${esc(t("std.col.walk5"))}</th><th>${esc(t("std.col.euclid"))}</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>
      <h5>${esc(t("std.dist.tiers_title"))}</h5>
      <div class="ext-table-wrap"><table class="ext-table">
        <thead><tr><th></th><th>${esc(t("std.card.count"))}</th><th>${esc(t("std.card.ha"))}</th><th>${esc(t("std.card.pop_ha"))}</th></tr></thead>
        <tbody>${tierRows}</tbody>
      </table></div>`;
  }

  function sortVal(p, key, suf) {
    if (key === "mahalle") return String(p.mahalle_key || "");
    if (key === "ilce") return String(p.ilce_key || "");
    if (key === "pop") return num(p.pop);
    const c = MC();
    if (key === "m2pp") return num(p[`${c.m2pp}_${suf}`]);
    if (key === "deficit") return num(p[`deficit_m2_${c.defRule}_${suf}`]);
    if (key === "walk5") return num(p[`${c.kpiProx[0]}_share_${suf}`]);
    if (key === "euclid") return num(p[`${c.kpiProx[1]}_share_${suf}`]);
    return null;
  }

  function paneDeficits(ev) {
    const suf = ev === "before" ? "before" : "after";
    const mc = MC();
    const feats = S.evalMah.features || [];
    const ilceList = [...new Set(feats.map(f => f.properties.ilce_key))].sort();
    const q = S.search.trim().toLowerCase();
    const filtered = feats.filter(f => {
      const p = f.properties;
      if (S.filterIlce && p.ilce_key !== S.filterIlce) return false;
      if (q) {
        const hay = `${p.mahalle_key || ""} ${p.ilce_key || ""} ${p.mahalle_ad || ""} ${ext.placeName(p.ilce_key, p.mahalle_key)}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    filtered.sort((a, b) => {
      const va = sortVal(a.properties, S.sortKey, suf), vb = sortVal(b.properties, S.sortKey, suf);
      if (va === null && vb === null) return 0;
      if (va === null) return 1;
      if (vb === null) return -1;
      const cmp = typeof va === "string" ? va.localeCompare(vb) : (va - vb);
      return S.sortDesc ? -cmp : cmp;
    });
    const th = (key, lbl) => {
      const cls = S.sortKey === key ? (S.sortDesc ? "is-sorted" : "is-sorted-asc") : "";
      return `<th class="${cls}" data-sort="${key}">${esc(lbl)}</th>`;
    };
    const rows = filtered.map(f => {
      const p = f.properties;
      const sel = String(p.unit_id) === S.cardId ? " is-sel" : "";
      const comp = p[`compliant_all_${suf}`];
      const badge = comp === true ? `<span class="std-badge std-badge-ok">${esc(t("std.lg.meets"))}</span>`
        : comp === false ? `<span class="std-badge std-badge-no">${esc(t("std.lg.fails"))}</span>` : nd();
      return `<tr class="std-table-row${sel}" data-fly="${esc(p.unit_id)}">
        <td>${esc(p.mahalle_ad || ext.titleTR(p.mahalle_key))}</td>
        <td>${esc(p.ilce_ad || ext.districtName(p.ilce_key))}</td>
        <td class="num">${f0(p.pop)}</td>
        <td class="num">${f2(p[`${mc.m2pp}_${suf}`])}</td>
        <td class="num">${f0(p[`deficit_m2_${mc.defRule}_${suf}`])}</td>
        <td class="num">${pct(p[`${mc.kpiProx[0]}_share_${suf}`])}</td>
        <td class="num">${pct(p[`${mc.kpiProx[1]}_share_${suf}`])}</td>
        <td>${badge}</td>
      </tr>`;
    }).join("");
    const ilceOpts = [opt("", t("std.def.all_ilce"), !S.filterIlce)]
      .concat(ilceList.map(k => opt(k, ext.districtName(k), S.filterIlce === k))).join("");
    return `<p class="ext-note">${esc(t("std.def.note"))}</p>
      <div class="std-filter-row">
        <input type="search" data-bind="search" value="${esc(S.search)}" placeholder="${esc(t("std.def.search"))}" aria-label="${esc(t("std.def.search"))}">
        <select data-bind="filterIlce" aria-label="${esc(t("std.def.filter_ilce"))}">${ilceOpts}</select>
      </div>
      <p class="ext-note">${esc(t("std.def.count", { n: ext.fmt(filtered.length, 0) }))}</p>
      <div class="ext-table-wrap"><table class="ext-table">
        <thead><tr>
          ${th("mahalle", t("std.col.mahalle"))}${th("ilce", t("std.col.ilce"))}${th("pop", t("std.col.pop"))}
          ${th("m2pp", t("std.col.m2pp"))}${th("deficit", t("std.col.def"))}${th("walk5", t("std.col.walk5"))}
          ${th("euclid", t(isEm() ? "std.e.col.walk10" : "std.col.euclid"))}<th>${esc(t("std.col.comp"))}</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table></div>`;
  }

  function drawCharts() {
    if (!panelApi || !S.evalIlce) return;
    const el = panelApi.body.querySelector('[data-slot="districtChart"]');
    if (!el) return;
    const k = MC().m2pp;
    const ds = [...(S.evalIlce.districts || [])].sort((a, b) => (a[`${k}_after`] || 0) - (b[`${k}_after`] || 0));
    const thr = mpyyThreshold();
    const who = whoThreshold();
    const ev = effectiveView();
    const names = ds.map(d => d.ilce_ad || ext.districtName(d.ilce_key));
    const marks = isEm()
      ? [
          { name: "1,5", yAxis: thrOf("afad_1_5", 1.5), lineStyle: { color: "#c96e52", type: "dashed", width: 1.5 } },
          { name: "1,0", yAxis: thrOf("afad_1_0", 1.0), label: { position: "insideEndBottom" }, lineStyle: { color: "#5b7fb8", type: "dotted", width: 1.3 } },
          { name: "2,5", yAxis: thrOf("afad_2_5", 2.5), label: { position: "insideEndTop" }, lineStyle: { color: "#8a6bb0", type: "dotted", width: 1.3 } }
        ]
      : [
          { name: "MPYY", yAxis: thr, lineStyle: { color: "#c96e52", type: "dashed", width: 1.5 } },
          { name: "WHO*", yAxis: who, lineStyle: { color: "#5b7fb8", type: "dotted", width: 1.3 } }
        ];
    const series = ev === "diff"
      ? [{ name: t("std.v.diff"), type: "bar", data: ds.map(d => d[`${k}_delta`]), itemStyle: { color: "#1f9b8e" } }]
      : [
          {
            name: t("std.v.before"), type: "bar", data: ds.map(d => d[`${k}_before`]),
            itemStyle: { color: "#b9b0a3" },
            markLine: {
              symbol: "none",
              label: isEm() ? { formatter: p => ext.fmt(p.value, 1), fontSize: 10 } : { formatter: p => `${p.name}: ${ext.fmt(p.value, 1)}`, fontSize: 10 },
              data: marks
            }
          },
          ...(S.solId ? [{ name: t("std.v.after"), type: "bar", data: ds.map(d => d[`${k}_after`]), itemStyle: { color: "#1f9b8e" } }] : [])
        ];
    ext.chart(el, th => ({
      grid: { left: 44, right: isEm() ? 44 : 14, top: 32, bottom: 56 },
      legend: { top: 0, textStyle: { color: th.text, fontSize: 11 } },
      tooltip: { trigger: "axis", valueFormatter: v => v === null ? t("ext.no_data") : `${ext.fmt(v, 2)} ${t("std.u.m2pp")}` },
      xAxis: { type: "category", data: names, axisLabel: { color: th.muted, rotate: 32, fontSize: 10.5 } },
      yAxis: { type: "value", name: t("std.u.m2pp"), nameTextStyle: { color: th.muted, fontSize: 10 }, axisLabel: { color: th.muted }, splitLine: { lineStyle: { color: th.grid } } },
      series
    }));
  }

  /* ---------------- downloads ---------------- */
  async function downloadCsv() {
    try {
      const scale = S.tab === "districts" ? "ilce" : "mahalle";
      const res = await fetch(`${API}/evaluate.csv?${queryString(scale)}`);
      if (!res.ok) throw new Error(res.statusText);
      const tag = S.solId || "mevcut";
      ext.download(`standartlar_${isEm() ? "afet_" : ""}${scale}_${tag}.csv`, await res.blob(), "text/csv");
    } catch (e) { ext.toast(t("ext.error", { msg: e.message })); }
  }

  function downloadGeoJSON() {
    if (!S.evalMah) return;
    const tag = S.solId || "mevcut";
    ext.download(`standartlar_${isEm() ? "afet_" : ""}mahalle_${tag}.geojson`, JSON.stringify(S.evalMah), "application/geo+json");
  }

  /* ---------------- events ---------------- */
  function syncRuleInputs() {
    if (!panelApi) return;
    const root = panelApi.body;
    root.querySelectorAll("[data-rule-en]").forEach(el => {
      const r = S.rulesDraft.find(x => x.id === el.dataset.ruleEn);
      if (r) r.enabled = !!el.checked;
    });
    root.querySelectorAll("[data-rule-thr]").forEach(el => {
      const r = S.rulesDraft.find(x => x.id === el.dataset.ruleThr);
      const v = parseFloat(el.value);
      if (r && Number.isFinite(v)) r.threshold = v;
    });
    root.querySelectorAll("[data-rule-share]").forEach(el => {
      const r = S.rulesDraft.find(x => x.id === el.dataset.ruleShare);
      const v = parseFloat(el.value);
      if (r && Number.isFinite(v)) r.target_share = v / 100.0;
    });
  }

  function flyToMahalle(unitId) {
    if (!S.evalMah) return;
    const feat = S.evalMah.features.find(f => String(f.properties.unit_id) === String(unitId));
    if (!feat) return;
    S.cardId = String(unitId);
    S.tab = "map";
    render();
    drawMap();
    ext.whenMap(() => ext.fitGeoJSON(feat, 70));
  }

  function bind() {
    if (bound) return; bound = true;
    const root = panelApi.body;
    root.addEventListener("change", ev => {
      const b = ev.target.dataset && ev.target.dataset.bind;
      if (b === "run") {
        S.runId = ev.target.value; S.solId = "";
        const role = runRole(S.runId);
        if (role && role !== S.mode) {
          setMode(role, { evaluate: false, msg: t(role === "emergency" ? "std.mode.auto" : "std.mode.auto_daily") }).then(() => loadSolutions(true));
        } else loadSolutions(true);
        return;
      }
      if (b === "sol") { S.solId = ev.target.value; evaluateAll(); return; }
      if (b === "compRule") { S.compRule = ev.target.value; drawMap(); return; }
      if (b === "proxRule") { S.proxRule = ev.target.value; drawMap(); return; }
      if (b === "filterIlce") { S.filterIlce = ev.target.value; render(); return; }
      if (ev.target.dataset && (ev.target.dataset.ruleEn || ev.target.dataset.ruleThr || ev.target.dataset.ruleShare)) {
        syncRuleInputs();
        if (ev.target.dataset.ruleEn) render();
      }
    });
    root.addEventListener("input", ev => {
      if (ev.target.dataset && ev.target.dataset.bind === "search") {
        S.search = ev.target.value;
        const pos = ev.target.selectionStart;
        render();
        const inp = root.querySelector('[data-bind="search"]');
        if (inp) { inp.focus(); if (pos !== null) inp.setSelectionRange(pos, pos); }
      }
    });
    root.addEventListener("click", ev => {
      const tr = ev.target.closest("tr[data-fly]");
      if (tr) { flyToMahalle(tr.dataset.fly); return; }
      const th = ev.target.closest("th[data-sort]");
      if (th) {
        const k = th.dataset.sort;
        if (S.sortKey === k) S.sortDesc = !S.sortDesc; else { S.sortKey = k; S.sortDesc = (k !== "mahalle" && k !== "ilce"); }
        render(); return;
      }
      const el = ev.target.closest("button"); if (!el) return;
      if (el.dataset.tab) { S.tab = el.dataset.tab; render(); drawMap(); return; }
      if (el.dataset.view) { S.view = el.dataset.view; render(); drawMap(); return; }
      if (el.dataset.mode) { if (el.dataset.mode !== S.mode) { S.msg = null; setMode(el.dataset.mode); } return; }
      if (el.dataset.mapmetric) { S.mapMetric = el.dataset.mapmetric; render(); drawMap(); return; }
      if (el.dataset.act === "apply-rules") { syncRuleInputs(); evaluateAll(); return; }
      if (el.dataset.act === "reset-rules") { S.rulesDraft = JSON.parse(JSON.stringify(S.defaultRules)); evaluateAll(); return; }
      if (el.dataset.act === "csv") downloadCsv();
      if (el.dataset.act === "geojson") downloadGeoJSON();
    });
  }

  ext.on("portfolio", async d => {
    if (!d || !d.solution_id || !S.ready) return;
    const rid = d.run_id ? String(d.run_id) : S.runId;
    const sid = String(d.solution_id);
    const role = runRole(rid);
    if (role === "emergency" && S.mode !== "emergency") {
      await setMode("emergency", { evaluate: false, msg: t("std.mode.auto") });
      S.solId = sid;
      if (rid !== S.runId) { S.runId = rid; loadSolutions(true); } else evaluateAll();
      return;
    }
    if (rid && rid !== S.runId) {
      S.runId = rid;
      S.solId = sid;
      loadSolutions(true);
    } else if (sid !== S.solId) {
      S.solId = sid;
      evaluateAll();
    }
  });
  ext.on("lang", () => { if (panelApi && S.ready) { render(); drawMap(); } });
  ext.on("theme", () => { if (isOpen()) { ext.removeByPrefix(`${SRC}-line`); ext.removeByPrefix(`${SRC}-sel`); drawMap(); drawCharts(); } });
  ext.on("panel-close", id => { if (id === "standards") clearMap(); });
  ext.on("panel-open", id => { if (id === "standards" && S.evalMah) drawMap(); });

  function open() {
    panelApi = ext.panel("standards", { titleKey: "std.title", wide: true, icon: "🌿" });
    panelApi.el.classList.add("std-panel");
    bind();
    panelApi.show();
    if (!S.ready) init(); else { render(); drawMap(); }
  }

  ext.register({
    id: "standards",
    icon: "🌿",
    titleKey: "std.title",
    subtitleKey: "std.subtitle",
    keywords: ["standart", "standards", "mpyy", "who", "3-30-300", "kişi başı", "yeşil alan", "park", "açık", "deficit"],
    open
  });
})();
