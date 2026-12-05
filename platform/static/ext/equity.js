/* PARETİZ ext module: equity — Hakkaniyet Etkisi / Equity Impact.
 *
 * Reads the allocation paretiz_core published for a solution and compares it with
 * the status quo (S0000) of the same run: mahalle before/after map, winners and
 * losers, Lorenz / Gini / Theil / Atkinson, benefit incidence by vulnerability
 * quintile and a side-by-side view of two solutions. Descriptive only: no solution
 * is ranked or marked. Backend: /api/v1/ext/equity/* (api/extensions/equity.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/equity";
  const SRC = "ext-equity-mah";
  const CLASS_COLORS = { gain: "#1f9b8e", none: "#b9b0a3", loss: "#c96e52" };

  ext.strings({
    tr: {
      "eq.title": "Hakkaniyet Etkisi",
      "eq.subtitle": "Portföyün mahalle, kırılganlık ve dağılım üzerindeki etkisi",
      "eq.run": "Yayımlanmış koşu",
      "eq.run_none": "Tahsis dosyası olan koşu yok",
      "eq.run_final": "nihai",
      "eq.run_not_final": "nihai değil",
      "eq.run_unsupported": "düğüm düzeyi değil",
      "eq.solution": "Çözüm",
      "eq.solution_hint": "Yalnız tahsis dosyası yayımlanmış çözümler listelenir ({n} çözüm; {m} çözümün tahsis dosyası yok).",
      "eq.sq": "mevcut durum",
      "eq.interventions": "{n} müdahale",
      "eq.no_alloc": "Bu çözüm için tahsis dosyası yok",
      "eq.no_alloc_event": "{id}: bu çözüm için tahsis dosyası yok; görünüm önceki çözümde kaldı.",
      "eq.event_other_run": "{id} başka bir koşudan ({run}); bu koşu hakkaniyet aracında açılamıyor.",
      "eq.pick": "Bir çözüm seçin.",
      "eq.sq_selected": "Mevcut durum seçili: önce ve sonra aynıdır. Farkı görmek için bir portföy seçin.",
      "eq.loading": "Tahsis dosyaları okunuyor…",
      "eq.tab.map": "Harita",
      "eq.tab.dist": "Dağılım",
      "eq.tab.vuln": "Kırılganlık",
      "eq.tab.cmp": "Karşılaştır",
      "eq.k.served": "Hizmet alan nüfus",
      "eq.k.share": "Hizmet payı",
      "eq.k.time": "Ortalama erişim süresi",
      "eq.k.rule": "5 dk kuralı uyumu",
      "eq.k.newly": "Yeni hizmet alan",
      "eq.k.lost": "Hizmeti azalan",
      "eq.k.classes": "Mahalle: {g} kazanan · {n} değişmeyen · {l} kaybeden · {d} veri yok",
      "eq.arrow": "{a} → {b}",
      "eq.metric": "Haritada",
      "eq.m.dshare": "Hizmet payı değişimi",
      "eq.m.dtime": "Erişim süresi değişimi",
      "eq.m.newly": "Yeni hizmet alan kişi",
      "eq.m.class": "Kazanan / kaybeden",
      "eq.u.pp": "yüzde puan",
      "eq.u.s": "saniye",
      "eq.u.persons": "kişi",
      "eq.lg.gain": "Kazanan",
      "eq.lg.none": "Değişim yok (tolerans içinde)",
      "eq.lg.loss": "Kaybeden",
      "eq.lg.nd": "Veri yok (talep düğümü yok)",
      "eq.lg.zero": "Değişim yok",
      "eq.lg.better": "iyileşme",
      "eq.lg.worse": "kötüleşme",
      "eq.tol": "Tolerans: hizmet payı ±{pp} yüzde puan; pay değişmediyse erişim süresi ±{s} s.",
      "eq.click_hint": "Ayrıntı için haritada bir mahalleye tıklayın.",
      "eq.card.before": "Önce",
      "eq.card.after": "Sonra",
      "eq.card.delta": "Fark",
      "eq.card.pop": "Talep nüfusu (düğüm)",
      "eq.card.class": "Sınıf",
      "eq.card.newly": "Yeni hizmet / azalan",
      "eq.time_note": "Erişim süresi yalnız hizmet alan nüfusun ortalamasıdır; uzaktan yeni hizmet alanlar ortalamayı artırabilir.",
      "eq.dist.var": "Değişken",
      "eq.dist.share": "Hizmet payı (kişi başına)",
      "eq.dist.time": "Erişim süresi (hizmet alanlar)",
      "eq.dist.lorenz": "Lorenz eğrisi",
      "eq.dist.equal": "Eşit dağılım",
      "eq.dist.before": "Önce (S0000)",
      "eq.dist.after": "Sonra",
      "eq.dist.cum_pop": "Kümülatif nüfus payı",
      "eq.dist.cum_val": "Kümülatif değer payı",
      "eq.dist.stat": "Ölçü",
      "eq.dist.mean": "Ortalama",
      "eq.dist.gini": "Gini",
      "eq.dist.theil": "Theil T",
      "eq.dist.atk": "Atkinson ε={e}",
      "eq.dist.r9010": "90/10 oranı",
      "eq.dist.undef": "Sıfır değer içeren dağılımda tanımsız ölçüler Veri yok olarak gösterilir.",
      "eq.dist.arrow_down": "azaldı",
      "eq.dist.arrow_up": "arttı",
      "eq.v.title": "Yeni hizmetin kırılganlık beşlilerine dağılımı",
      "eq.v.q": "B{q}",
      "eq.v.pop_share": "Nüfus payı",
      "eq.v.new_share": "Yeni hizmet alanların payı",
      "eq.v.ci": "Yoğunlaşma endeksi (w_n'ye göre sıralı)",
      "eq.v.ci_note": "Pozitif değer, hizmet payı artışının daha kırılgan kesimde yoğunlaştığını; negatif değer daha az kırılgan kesimde yoğunlaştığını gösterir.",
      "eq.v.field": "Kırılganlık alanı: tf_demand_nodes.w_n (U amacındaki ağırlık). B1 en az, B5 en kırılgan; beşliler nüfus ağırlıklıdır.",
      "eq.v.table_q": "Beşli",
      "eq.v.w_range": "w_n aralığı",
      "eq.v.share_ba": "Hizmet payı önce → sonra",
      "eq.v.newly": "Yeni hizmet",
      "eq.cmp.b": "İkinci çözüm",
      "eq.cmp.pick": "Karşılaştırmak için ikinci bir çözüm seçin.",
      "eq.cmp.col_sq": "Mevcut durum",
      "eq.cmp.map": "Harita",
      "eq.cmp.map_a": "A: hizmet payı değişimi",
      "eq.cmp.map_b": "B: hizmet payı değişimi",
      "eq.cmp.map_ba": "B − A: sonra hizmet payı farkı",
      "eq.cmp.note": "Her iki çözüm de aynı mevcut duruma göre okunur; tablo betimleyicidir, sıralama içermez.",
      "eq.cmp.gini_share": "Gini (hizmet payı)",
      "eq.cmp.gini_time": "Gini (erişim süresi)",
      "eq.cmp.ci": "Yoğunlaşma endeksi",
      "eq.cmp.mahalle": "Kazanan / kaybeden mahalle",
      "eq.dl": "İndir",
      "eq.join": "Eşleşme: tahsis satırlarının %{rate} kadarı talep düğümüne bağlandı; eşleşmeyen {n} satır ({f} kişi akış) ayrıca sayıldı.",
      "eq.rule_def": "5 dk kuralı: tahsis edilen tesise ağ yürüme maliyeti ≤ 300 s olan nüfus payı (≈ 375 m, 4,5 km/sa). Öklid 300 m ölçüsü değildir."
    },
    en: {
      "eq.title": "Equity Impact",
      "eq.subtitle": "How a portfolio changes access across neighbourhoods, vulnerability and distribution",
      "eq.run": "Published run",
      "eq.run_none": "No run with allocation files",
      "eq.run_final": "final",
      "eq.run_not_final": "not final",
      "eq.run_unsupported": "not node level",
      "eq.solution": "Solution",
      "eq.solution_hint": "Only solutions with a published allocation file are listed ({n} solutions; {m} have no allocation file).",
      "eq.sq": "status quo",
      "eq.interventions": "{n} interventions",
      "eq.no_alloc": "No allocation file for this solution",
      "eq.no_alloc_event": "{id}: no allocation file for this solution; the view keeps the previous solution.",
      "eq.event_other_run": "{id} is from another run ({run}), which cannot be opened in the equity tool.",
      "eq.pick": "Choose a solution.",
      "eq.sq_selected": "The status quo is selected: before and after are identical. Choose a portfolio to see the change.",
      "eq.loading": "Reading allocation files…",
      "eq.tab.map": "Map",
      "eq.tab.dist": "Distribution",
      "eq.tab.vuln": "Vulnerability",
      "eq.tab.cmp": "Compare",
      "eq.k.served": "Persons served",
      "eq.k.share": "Served share",
      "eq.k.time": "Mean access time",
      "eq.k.rule": "5-minute rule compliance",
      "eq.k.newly": "Newly served",
      "eq.k.lost": "Service reduced",
      "eq.k.classes": "Neighbourhoods: {g} gain · {n} no change · {l} loss · {d} no data",
      "eq.arrow": "{a} → {b}",
      "eq.metric": "Map shows",
      "eq.m.dshare": "Change in served share",
      "eq.m.dtime": "Change in access time",
      "eq.m.newly": "Newly served persons",
      "eq.m.class": "Gain / loss",
      "eq.u.pp": "percentage points",
      "eq.u.s": "seconds",
      "eq.u.persons": "persons",
      "eq.lg.gain": "Gain",
      "eq.lg.none": "No change (within tolerance)",
      "eq.lg.loss": "Loss",
      "eq.lg.nd": "No data (no demand node)",
      "eq.lg.zero": "No change",
      "eq.lg.better": "improvement",
      "eq.lg.worse": "deterioration",
      "eq.tol": "Tolerance: served share ±{pp} percentage points; if the share is unchanged, access time ±{s} s.",
      "eq.click_hint": "Click a neighbourhood on the map for details.",
      "eq.card.before": "Before",
      "eq.card.after": "After",
      "eq.card.delta": "Change",
      "eq.card.pop": "Demand population (nodes)",
      "eq.card.class": "Class",
      "eq.card.newly": "Newly served / reduced",
      "eq.time_note": "Access time is the mean over served persons only; people newly served from further away can raise the mean.",
      "eq.dist.var": "Variable",
      "eq.dist.share": "Served share (per person)",
      "eq.dist.time": "Access time (served persons)",
      "eq.dist.lorenz": "Lorenz curve",
      "eq.dist.equal": "Equal distribution",
      "eq.dist.before": "Before (S0000)",
      "eq.dist.after": "After",
      "eq.dist.cum_pop": "Cumulative population share",
      "eq.dist.cum_val": "Cumulative value share",
      "eq.dist.stat": "Measure",
      "eq.dist.mean": "Mean",
      "eq.dist.gini": "Gini",
      "eq.dist.theil": "Theil T",
      "eq.dist.atk": "Atkinson ε={e}",
      "eq.dist.r9010": "90/10 ratio",
      "eq.dist.undef": "Measures that are undefined for distributions containing zeros are shown as No data.",
      "eq.dist.arrow_down": "decreased",
      "eq.dist.arrow_up": "increased",
      "eq.v.title": "Newly served persons by vulnerability quintile",
      "eq.v.q": "Q{q}",
      "eq.v.pop_share": "Population share",
      "eq.v.new_share": "Share of newly served",
      "eq.v.ci": "Concentration index (ranked by w_n)",
      "eq.v.ci_note": "A positive value means the gain in served share is concentrated among the more vulnerable; a negative value, among the less vulnerable.",
      "eq.v.field": "Vulnerability field: tf_demand_nodes.w_n (the weight used in objective U). Q1 least, Q5 most vulnerable; quintiles are population weighted.",
      "eq.v.table_q": "Quintile",
      "eq.v.w_range": "w_n range",
      "eq.v.share_ba": "Served share before → after",
      "eq.v.newly": "Newly served",
      "eq.cmp.b": "Second solution",
      "eq.cmp.pick": "Choose a second solution to compare.",
      "eq.cmp.col_sq": "Status quo",
      "eq.cmp.map": "Map",
      "eq.cmp.map_a": "A: change in served share",
      "eq.cmp.map_b": "B: change in served share",
      "eq.cmp.map_ba": "B − A: difference in served share after",
      "eq.cmp.note": "Both solutions are read against the same status quo; the table is descriptive and contains no ranking.",
      "eq.cmp.gini_share": "Gini (served share)",
      "eq.cmp.gini_time": "Gini (access time)",
      "eq.cmp.ci": "Concentration index",
      "eq.cmp.mahalle": "Gain / loss neighbourhoods",
      "eq.dl": "Download",
      "eq.join": "Join: {rate}% of allocation rows matched a demand node; {n} unmatched rows ({f} persons of flow) are counted separately.",
      "eq.rule_def": "5-minute rule: share of population whose allocated facility is within 300 s of network walking cost (≈ 375 m at 4.5 km/h). This is not a Euclidean 300 m measure."
    }
  });

  const S = {
    ready: false, error: null, runs: [], runId: "", sols: null, solId: "", tab: "map", metric: "dshare",
    sum: null, fc: null, busy: false, msg: null, card: null, cmpId: "", cmp: null, cmpMap: "a", distVar: "served_share", params: null
  };
  let panelApi = null, bound = false, mapBound = false, seq = 0, cmpSeq = 0;

  /* ---------------- helpers ---------------- */
  const nd = () => `<span class="eq-nd">${esc(t("ext.no_data"))}</span>`;
  const num = v => (v === null || v === undefined || !Number.isFinite(+v)) ? null : +v;
  const f0 = v => num(v) === null ? nd() : esc(ext.fmt(v, 0));
  const f1 = v => num(v) === null ? nd() : esc(ext.fmt(v, 1));
  const f3 = v => num(v) === null ? nd() : esc(ext.fmt(v, 3));
  const pctText = v => { const x = ext.fmt(v * 100, 1); return ext.lang() === "en" ? `${x}%` : `%${x}`; };
  const pct = v => num(v) === null ? nd() : esc(pctText(v));
  const signed = (v, d = 1) => num(v) === null ? nd() : esc((v > 0 ? "+" : v < 0 ? "−" : "") + ext.fmt(Math.abs(v), d));
  const opt = (value, label, sel, dis) => `<option value="${esc(value)}"${sel ? " selected" : ""}${dis ? " disabled" : ""}>${esc(label)}</option>`;
  const isOpen = () => panelApi && !panelApi.el.hidden;
  const sqId = () => (S.sols && S.sols.status_quo_id) || "S0000";
  const hasAlloc = id => !!(S.sols && S.sols.solutions.some(s => s.solution_id === id));
  const placeOf = p => ([p.ilce_ad, p.mahalle_ad].filter(Boolean).join(" · ") || ext.placeName(p.ilce_key, p.mahalle_key)) || String(p.unit_id || "");

  /* ---------------- data ---------------- */
  async function init() {
    S.error = null; render();
    try {
      const st = await ext.api(`${API}/status`);
      S.runs = st.runs || []; S.params = st.params || null;
      const usable = S.runs.filter(r => r.supported);
      if (!S.runId || !S.runs.some(r => r.run_id === S.runId)) S.runId = usable.length ? usable[0].run_id : "";
      S.ready = true; panelApi && panelApi.setProvenance(st.provenance);
      render();
      if (S.runId) await loadSolutions();
    } catch (e) { S.error = e.message; render(); }
  }
  async function loadSolutions() {
    S.sols = null; S.sum = null; S.fc = null; S.cmp = null; S.card = null; render();
    try {
      S.sols = await ext.api(`${API}/solutions?run_id=${encodeURIComponent(S.runId)}`);
      const ids = S.sols.solutions.map(s => s.solution_id);
      if (!ids.includes(S.solId)) S.solId = ids.find(id => id !== sqId()) || ids[0] || "";
      if (!ids.includes(S.cmpId) || S.cmpId === S.solId) S.cmpId = "";
      render();
      if (S.solId) await loadSolution();
    } catch (e) { S.error = e.message; render(); }
  }
  async function loadSolution() {
    const my = ++seq; S.busy = true; S.msg = null; S.card = null; panelApi && panelApi.busy(true); render();
    try {
      const q = `run_id=${encodeURIComponent(S.runId)}&solution_id=${encodeURIComponent(S.solId)}`;
      const [sum, fc] = await Promise.all([ext.api(`${API}/summary?${q}`), ext.api(`${API}/mahalle?${q}`)]);
      if (my !== seq) return;
      S.sum = sum; S.fc = fc; S.error = null; panelApi && panelApi.setProvenance(sum.provenance);
      if (S.cmpId) await loadCompare(true);
    } catch (e) { if (my === seq) { S.error = e.message; S.sum = null; S.fc = null; } }
    finally { if (my === seq) { S.busy = false; panelApi && panelApi.busy(false); render(); drawMap(); } }
  }
  async function loadCompare(silent) {
    const my = ++cmpSeq;
    if (!S.cmpId || !S.solId) { S.cmp = null; if (!silent) { render(); drawMap(); } return; }
    let cmp = null, msg = null;
    try {
      cmp = await ext.api(`${API}/compare?run_id=${encodeURIComponent(S.runId)}&a=${encodeURIComponent(S.solId)}&b=${encodeURIComponent(S.cmpId)}`);
    } catch (e) { msg = e.message; }
    if (my !== cmpSeq) return; // a newer compare request superseded this one
    S.cmp = cmp; if (msg) S.msg = msg;
    if (!silent) { render(); drawMap(); }
  }

  /* ---------------- map ---------------- */
  function bindMap(m) {
    if (mapBound) return; mapBound = true;
    m.on("click", `${SRC}-fill`, e => {
      if (ext.isDrawing() || !isOpen()) return;
      const f = e.features && e.features[0]; if (!f) return;
      S.card = String(f.properties.unit_id || "");
      if (S.tab !== "map") S.tab = "map";
      render();
    });
    m.on("mouseenter", `${SRC}-fill`, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = "pointer"; });
    m.on("mouseleave", `${SRC}-fill`, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = ""; });
  }
  function ensureLayers() {
    const m = ext.getMap(); if (!m) return false;
    if (!m.getSource(SRC)) ext.setGeoJSON(SRC, { type: "FeatureCollection", features: [] });
    ext.addLayerOnce({ id: `${SRC}-fill`, type: "fill", source: SRC, paint: { "fill-color": ["coalesce", ["get", "_c"], "rgba(0,0,0,0)"], "fill-opacity": 0.66 } });
    ext.addLayerOnce({ id: `${SRC}-line`, type: "line", source: SRC, paint: { "line-color": ext.isDark() ? "rgba(255,255,255,0.30)" : "rgba(60,50,40,0.30)", "line-width": 0.6 } });
    ext.addLayerOnce({ id: `${SRC}-sel`, type: "line", source: SRC, filter: ["==", ["get", "unit_id"], ""], paint: { "line-color": ext.isDark() ? "#f2efe8" : "#2d2925", "line-width": 2.4 } });
    bindMap(m);
    return true;
  }
  /** Diverging classes symmetric around zero; `goodIsNegative` flips the colour sides (access time). */
  function divergingScale(values, goodIsNegative, unit, digits) {
    const R = ext.ramp("diverge", 7); // blue … neutral … red
    const finite = values.filter(v => Number.isFinite(v));
    const maxAbs = finite.length ? Math.max(...finite.map(Math.abs)) : 0;
    const steps = maxAbs > 0 ? [maxAbs / 3, (2 * maxAbs) / 3, maxAbs] : [];
    const good = [R[2], R[1], R[0]], bad = [R[4], R[5], R[6]];
    const eps = maxAbs * 1e-6 + 1e-9;
    const color = v => {
      if (!Number.isFinite(v)) return null;
      if (Math.abs(v) <= eps) return R[3];
      const isGood = goodIsNegative ? v < 0 : v > 0;
      let i = steps.findIndex(s => Math.abs(v) <= s + eps); if (i < 0) i = 2;
      return (isGood ? good : bad)[i];
    };
    const legend = [];
    const fmt = (x, sg) => (x === 0 ? "0" : `${sg}${ext.fmt(x, digits)}`);
    if (steps.length) {
      const sign = isGood => (goodIsNegative ? (isGood ? "−" : "+") : (isGood ? "+" : "−"));
      [2, 1, 0].forEach(i => legend.push({ c: good[i], label: `${fmt(i ? steps[i - 1] : 0, sign(true))} – ${fmt(steps[i], sign(true))} ${unit} · ${t("eq.lg.better")}` }));
      legend.push({ c: R[3], label: t("eq.lg.zero") });
      [0, 1, 2].forEach(i => legend.push({ c: bad[i], label: `${fmt(i ? steps[i - 1] : 0, sign(false))} – ${fmt(steps[i], sign(false))} ${unit} · ${t("eq.lg.worse")}` }));
    } else legend.push({ c: R[3], label: t("eq.lg.zero") });
    return { color, legend };
  }
  function sequentialScale(values, unit) {
    const R = ext.ramp("teal", 5);
    const pos = values.filter(v => Number.isFinite(v) && v > 0);
    const br = pos.length >= 4 ? ext.breaks(pos, 4, "quantile") : pos.length ? [Math.max(...pos)] : [];
    const color = v => { if (!Number.isFinite(v)) return null; if (v <= 0) return R[0]; let i = br.findIndex(b => v <= b); if (i < 0) i = br.length; return R[Math.min(i + 1, 4)]; };
    const legend = [{ c: R[0], label: `0 ${unit}` }];
    let lo = 0; br.forEach((b, i) => { legend.push({ c: R[Math.min(i + 1, 4)], label: `${ext.fmt(lo, 0)} – ${ext.fmt(b, 0)} ${unit}` }); lo = b; });
    if (pos.length && Math.max(...pos) > lo) legend.push({ c: R[Math.min(br.length + 1, 4)], label: `> ${ext.fmt(lo, 0)} ${unit}` });
    return { color, legend };
  }
  /** Returns {field values per unit, scale} for the active map mode. */
  function mapModel() {
    if (!S.fc) return null;
    const ndColor = ext.isDark() ? "#4a443c" : "#d9d2c7";
    let get, scale;
    if (S.tab === "cmp" && S.cmp) {
      const by = new Map(S.cmp.mahalle.map(r => [r.unit_id, r]));
      const key = S.cmpMap === "b" ? "d_share_pp_b" : S.cmpMap === "ba" ? "share_after_b_minus_a_pp" : "d_share_pp_a";
      get = p => { const r = by.get(p.unit_id); return r ? num(r[key]) : null; };
      scale = divergingScale(S.fc.features.map(f => get(f.properties)).filter(v => v !== null), false, t("eq.u.pp"), 1);
    } else if (S.metric === "class") {
      get = p => p.class || null;
      scale = { color: v => CLASS_COLORS[v] || null, legend: ["gain", "none", "loss"].map(k => ({ c: CLASS_COLORS[k], label: t(`eq.lg.${k}`) })) };
    } else if (S.metric === "dtime") {
      get = p => num(p.d_time_s);
      scale = divergingScale(S.fc.features.map(f => get(f.properties)).filter(v => v !== null), true, t("eq.u.s"), 0);
    } else if (S.metric === "newly") {
      get = p => num(p.newly_served);
      scale = sequentialScale(S.fc.features.map(f => get(f.properties)).filter(v => v !== null), t("eq.u.persons"));
    } else {
      get = p => num(p.d_share_pp);
      scale = divergingScale(S.fc.features.map(f => get(f.properties)).filter(v => v !== null), false, t("eq.u.pp"), 1);
    }
    scale.legend.push({ c: ndColor, label: t("eq.lg.nd") });
    return { get, scale, ndColor };
  }
  function drawMap() {
    if (!isOpen()) return;
    const model = mapModel();
    ext.whenMap(() => {
      if (!isOpen() || !ensureLayers()) return;
      const m = ext.getMap();
      if (!model) { ext.setGeoJSON(SRC, { type: "FeatureCollection", features: [] }); return; }
      const features = S.fc.features.map(f => {
        const v = model.get(f.properties), c = v === null ? null : model.scale.color(v);
        return { type: "Feature", geometry: f.geometry, properties: { unit_id: f.properties.unit_id, _c: c || model.ndColor } };
      });
      ext.setGeoJSON(SRC, { type: "FeatureCollection", features });
      if (m.getLayer(`${SRC}-sel`)) m.setFilter(`${SRC}-sel`, ["==", ["get", "unit_id"], S.card || ""]);
    });
    renderLegend(model);
  }
  function clearMap() { ext.removeByPrefix(SRC); }

  /* ---------------- rendering ---------------- */
  function runLabel(r) {
    const tag = !r.supported ? t("eq.run_unsupported") : r.research_result_ready ? t("eq.run_final") : t("eq.run_not_final");
    return `${r.title || r.run_id} · ${String(r.run_id).slice(-8)} · ${tag}`;
  }
  function solLabel(s) {
    const o = s.objectives || {};
    const parts = Object.keys(o).map(k => `${k} ${o[k] === null || o[k] === undefined ? t("ext.no_data") : ext.fmt(o[k], 0)}`);
    return `${s.solution_id}${s.status_quo ? ` · ${t("eq.sq")}` : ` · ${t("eq.interventions", { n: s.n_selected })}`} · ${parts.join(" · ")}`;
  }
  function solOptions(selected, exclude) {
    if (!S.sols) return "";
    return S.sols.solutions.filter(s => s.solution_id !== exclude).map(s => opt(s.solution_id, solLabel(s), s.solution_id === selected)).join("");
  }
  function render() {
    if (!panelApi) return;
    const body = panelApi.body;
    if (!S.ready) {
      body.innerHTML = S.error ? `<p class="eq-err" role="alert">${esc(t("ext.error", { msg: S.error }))}</p>` : `<p class="eq-loading">${esc(t("ext.loading"))}</p>`;
      return;
    }
    const runs = S.runs.length ? S.runs.map(r => opt(r.run_id, runLabel(r), r.run_id === S.runId, !r.supported)).join("") : opt("", t("eq.run_none"), true, true);
    const hint = S.sols ? t("eq.solution_hint", { n: S.sols.solutions.length, m: S.sols.without_allocation }) : "";
    body.innerHTML = `<div class="eq-root">
      <div class="eq-top">
        <label class="ext-field">${esc(t("eq.run"))}<select data-bind="run">${runs}</select></label>
        <label class="ext-field">${esc(t("eq.solution"))}<select data-bind="sol"${S.sols ? "" : " disabled"}>${S.sols ? solOptions(S.solId) : opt("", t("ext.loading"), true, true)}</select></label>
      </div>
      ${hint ? `<p class="ext-note">${esc(hint)}</p>` : ""}
      ${S.msg ? `<p class="eq-warn" role="status">${esc(S.msg)}</p>` : ""}
      ${S.error ? `<p class="eq-err" role="alert">${esc(t("ext.error", { msg: S.error }))}</p>` : ""}
      ${S.busy && !S.sum ? `<p class="eq-loading">${esc(t("eq.loading"))}</p>` : ""}
      ${S.sum ? kpis() : ""}
      <div class="ext-tabs" role="tablist">${["map", "dist", "vuln", "cmp"].map(k => `<button type="button" role="tab" data-tab="${k}" aria-selected="${S.tab === k}">${esc(t(`eq.tab.${k}`))}</button>`).join("")}</div>
      <div class="eq-pane" role="tabpanel">${S.sum ? pane() : ""}</div>
      ${S.sum ? `<div class="eq-dl"><span>${esc(t("eq.dl"))}</span>
        <button type="button" class="ext-btn" data-act="csv">${esc(t("ext.download_csv"))}</button>
        <button type="button" class="ext-btn" data-act="geojson">${esc(t("ext.download_geojson"))}</button></div>` : ""}
    </div>`;
    drawCharts();
    renderLegend(mapModel());
  }
  function kpis() {
    const s = S.sum, b = s.totals.before, a = s.totals.after, c = s.mahalle_classes;
    const sq = s.solution_id === sqId();
    const kp = (label, before, after) => `<div class="ext-kpi"><b>${after}</b><span>${esc(label)}</span><small>${esc(t("eq.card.before"))}: ${before}</small></div>`;
    return `${sq ? `<p class="eq-warn">${esc(t("eq.sq_selected"))}</p>` : ""}
      <div class="ext-kpis eq-kpis">
        ${kp(t("eq.k.served"), f0(b.served), f0(a.served))}
        ${kp(t("eq.k.share"), pct(b.served_share), pct(a.served_share))}
        ${kp(`${t("eq.k.time")} (s)`, f0(b.mean_time_s), f0(a.mean_time_s))}
        ${kp(t("eq.k.rule"), pct(b.rule_share), pct(a.rule_share))}
        <div class="ext-kpi"><b>${f0(s.totals.newly_served)}</b><span>${esc(t("eq.k.newly"))}</span><small>${esc(t("eq.k.lost"))}: ${f0(s.totals.lost_served)}</small></div>
      </div>
      <p class="ext-note">${esc(t("eq.k.classes", { g: c.gain, n: c.none, l: c.loss, d: c.no_data }))}</p>`;
  }
  function pane() {
    if (S.tab === "dist") return paneDist();
    if (S.tab === "vuln") return paneVuln();
    if (S.tab === "cmp") return paneCmp();
    return paneMap();
  }
  function paneMap() {
    const metrics = ["dshare", "dtime", "newly", "class"];
    const p = S.params || { tol_pp: 0.5, tol_s: 5 };
    return `<div class="eq-seg" role="group" aria-label="${esc(t("eq.metric"))}">${metrics.map(k => `<button type="button" class="ext-btn" data-metric="${k}" aria-pressed="${S.metric === k}">${esc(t(`eq.m.${k}`))}</button>`).join("")}</div>
      <div class="ext-legend eq-legend" data-slot="legend"></div>
      <p class="ext-note">${esc(S.metric === "class" ? t("eq.tol", { pp: ext.fmt(p.tol_pp, 1), s: ext.fmt(p.tol_s, 0) }) : S.metric === "dtime" ? t("eq.time_note") : t("eq.click_hint"))}</p>
      ${card()}
      <p class="ext-note">${esc(t("eq.rule_def"))}</p>
      ${joinNote()}`;
  }
  function joinNote() {
    const j = S.sum && S.sum.join && S.sum.join.after; if (!j) return "";
    const rate = num(j.match_rate_rows) === null ? t("ext.no_data") : ext.fmt(j.match_rate_rows * 100, 1);
    return `<p class="ext-note">${esc(t("eq.join", { rate, n: ext.fmt(j.rows_unmatched, 0), f: ext.fmt(j.unmatched_flow, 0) }))}</p>`;
  }
  function card() {
    if (!S.card || !S.fc) return "";
    const f = S.fc.features.find(x => String(x.properties.unit_id) === S.card); if (!f) return "";
    const p = f.properties;
    const cls = p.class ? t(`eq.lg.${p.class}`) : t("ext.no_data");
    return `<div class="eq-card" aria-live="polite">
      <h4>${esc(placeOf(p))}</h4>
      <table class="ext-table eq-card-table"><thead><tr><th></th><th>${esc(t("eq.card.before"))}</th><th>${esc(t("eq.card.after"))}</th><th>${esc(t("eq.card.delta"))}</th></tr></thead><tbody>
        <tr><td>${esc(t("eq.k.share"))}</td><td class="num">${pct(p.share_before)}</td><td class="num">${pct(p.share_after)}</td><td class="num">${signed(p.d_share_pp, 1)} ${esc(t("eq.u.pp"))}</td></tr>
        <tr><td>${esc(t("eq.k.time"))}</td><td class="num">${f0(p.time_before_s)}</td><td class="num">${f0(p.time_after_s)}</td><td class="num">${signed(p.d_time_s, 0)} s</td></tr>
        <tr><td>${esc(t("eq.k.rule"))}</td><td class="num">${pct(p.rule_before)}</td><td class="num">${pct(p.rule_after)}</td><td class="num"></td></tr>
      </tbody></table>
      <p class="ext-note">${esc(t("eq.card.pop"))}: ${f0(p.pop)} · ${esc(t("eq.card.newly"))}: ${f0(p.newly_served)} / ${f0(p.lost_served)} · ${esc(t("eq.card.class"))}: <span class="eq-cls eq-cls-${esc(p.class || "nd")}">${esc(cls)}</span></p>
    </div>`;
  }
  function renderLegend(model) {
    if (!panelApi) return;
    const el = panelApi.body.querySelector('[data-slot="legend"]'); if (!el) return;
    if (!model) { el.innerHTML = ""; return; }
    el.innerHTML = model.scale.legend.map(l => `<span><i style="background:${esc(l.c)}"></i>${esc(l.label)}</span>`).join("");
  }
  const STATS = [["mean", "eq.dist.mean", 3], ["gini", "eq.dist.gini", 3], ["theil_t", "eq.dist.theil", 3], ["atk:0.5", "eq.dist.atk", 3], ["atk:1", "eq.dist.atk", 3], ["atk:2", "eq.dist.atk", 3], ["ratio_90_10", "eq.dist.r9010", 2]];
  function statVal(d, key) { if (!d) return null; if (key.startsWith("atk:")) return num((d.atkinson || {})[key.slice(4)]); return num(d[key]); }
  function paneDist() {
    const dv = S.distVar, b = S.sum.distribution.before[dv], a = S.sum.distribution.after[dv];
    const rows = STATS.map(([key, label, dig]) => {
      const x = statVal(b, key), y = statVal(a, key);
      const name = key.startsWith("atk:") ? t(label, { e: key.slice(4) }) : t(label);
      let arrow = "";
      if (x !== null && y !== null && Math.abs(y - x) > 1e-9) arrow = `<span class="eq-arrow ${y < x ? "down" : "up"}" title="${esc(t(y < x ? "eq.dist.arrow_down" : "eq.dist.arrow_up"))}">${y < x ? "↓" : "↑"}</span>`;
      const fmtv = v => v === null ? nd() : esc(ext.fmt(v, dig));
      return `<tr><td>${esc(name)}</td><td class="num">${fmtv(x)}</td><td class="num">${fmtv(y)} ${arrow}</td></tr>`;
    }).join("");
    return `<div class="eq-seg" role="group" aria-label="${esc(t("eq.dist.var"))}">
        <button type="button" class="ext-btn" data-dist="served_share" aria-pressed="${dv === "served_share"}">${esc(t("eq.dist.share"))}</button>
        <button type="button" class="ext-btn" data-dist="access_time" aria-pressed="${dv === "access_time"}">${esc(t("eq.dist.time"))}</button></div>
      <h5>${esc(t("eq.dist.lorenz"))}</h5>
      <div class="ext-chart eq-chart" data-slot="lorenz" role="img" aria-label="${esc(t("eq.dist.lorenz"))}"></div>
      <div class="ext-table-wrap"><table class="ext-table"><thead><tr><th>${esc(t("eq.dist.stat"))}</th><th>${esc(t("eq.dist.before"))}</th><th>${esc(t("eq.dist.after"))}</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="ext-note">${esc(t("eq.dist.undef"))}</p>`;
  }
  function paneVuln() {
    const qs = S.sum.quintiles;
    const rows = qs.map(q => `<tr><td>${esc(t("eq.v.q", { q: q.quintile }))}</td>
      <td class="num">${q.w_min === null ? "" : esc(ext.fmt(q.w_min, 3))}–${q.w_max === null ? "" : esc(ext.fmt(q.w_max, 3))}</td>
      <td class="num">${pct(q.pop_share)}</td><td class="num">${pct(q.share_of_newly_served)}</td>
      <td class="num">${pct(q.share_before)} → ${pct(q.share_after)}</td><td class="num">${f0(q.newly_served)}</td></tr>`).join("");
    return `<h5>${esc(t("eq.v.title"))}</h5>
      <div class="ext-chart eq-chart" data-slot="quint" role="img" aria-label="${esc(t("eq.v.title"))}"></div>
      <div class="ext-kpis"><div class="ext-kpi"><b>${f3(S.sum.concentration_index)}</b><span>${esc(t("eq.v.ci"))}</span></div></div>
      <p class="ext-note">${esc(t("eq.v.ci_note"))}</p>
      <div class="ext-table-wrap"><table class="ext-table"><thead><tr><th>${esc(t("eq.v.table_q"))}</th><th>${esc(t("eq.v.w_range"))}</th><th>${esc(t("eq.v.pop_share"))}</th><th>${esc(t("eq.v.new_share"))}</th><th>${esc(t("eq.v.share_ba"))}</th><th>${esc(t("eq.v.newly"))}</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="ext-note">${esc(t("eq.v.field"))}</p>`;
  }
  function paneCmp() {
    const sel = `<label class="ext-field">${esc(t("eq.cmp.b"))}<select data-bind="cmp"><option value="">—</option>${solOptions(S.cmpId, S.solId)}</select></label>`;
    if (!S.cmpId || !S.cmp) return `${sel}<p class="ext-note">${esc(t("eq.cmp.pick"))}</p>`;
    const A = S.cmp.a, B = S.cmp.b, Q = S.cmp.status_quo;
    const row = (label, sq, a, b) => `<tr><td>${esc(label)}</td><td class="num">${sq}</td><td class="num">${a}</td><td class="num">${b}</td></tr>`;
    const cls = x => `${esc(ext.fmt(x.mahalle_classes.gain, 0))} / ${esc(ext.fmt(x.mahalle_classes.loss, 0))}`;
    const table = `<div class="ext-table-wrap"><table class="ext-table"><thead><tr><th></th><th>${esc(t("eq.cmp.col_sq"))}</th><th>A · ${esc(A.solution_id)}</th><th>B · ${esc(B.solution_id)}</th></tr></thead><tbody>
      ${row(t("eq.k.served"), f0(Q.totals.served), f0(A.totals.after.served), f0(B.totals.after.served))}
      ${row(t("eq.k.share"), pct(Q.totals.served_share), pct(A.totals.after.served_share), pct(B.totals.after.served_share))}
      ${row(`${t("eq.k.time")} (s)`, f0(Q.totals.mean_time_s), f0(A.totals.after.mean_time_s), f0(B.totals.after.mean_time_s))}
      ${row(t("eq.k.rule"), pct(Q.totals.rule_share), pct(A.totals.after.rule_share), pct(B.totals.after.rule_share))}
      ${row(t("eq.k.newly"), "", f0(A.totals.newly_served), f0(B.totals.newly_served))}
      ${row(t("eq.k.lost"), "", f0(A.totals.lost_served), f0(B.totals.lost_served))}
      ${row(t("eq.cmp.gini_share"), f3(Q.gini_share), f3(A.gini_share), f3(B.gini_share))}
      ${row(t("eq.cmp.gini_time"), f3(Q.gini_time), f3(A.gini_time), f3(B.gini_time))}
      ${row(t("eq.cmp.ci"), "", f3(A.concentration_index), f3(B.concentration_index))}
      ${row(t("eq.cmp.mahalle"), "", cls(A), cls(B))}
    </tbody></table></div>`;
    const maps = ["a", "b", "ba"].map(k => `<button type="button" class="ext-btn" data-cmpmap="${k}" aria-pressed="${S.cmpMap === k}">${esc(t(`eq.cmp.map_${k}`))}</button>`).join("");
    return `${sel}${table}<p class="ext-note">${esc(t("eq.cmp.note"))}</p>
      <h5>${esc(t("eq.cmp.map"))}</h5><div class="eq-seg" role="group" aria-label="${esc(t("eq.cmp.map"))}">${maps}</div>
      <div class="ext-legend eq-legend" data-slot="legend"></div>`;
  }
  function drawCharts() {
    if (!panelApi || !S.sum) return;
    const lz = panelApi.body.querySelector('[data-slot="lorenz"]');
    if (lz) {
      const dv = S.distVar, b = S.sum.distribution.before[dv].lorenz, a = S.sum.distribution.after[dv].lorenz;
      ext.chart(lz, th => ({
        grid: { left: 44, right: 12, top: 30, bottom: 40 },
        legend: { top: 0, textStyle: { color: th.text, fontSize: 11 } },
        tooltip: { trigger: "axis", valueFormatter: v => ext.fmt(v, 3) },
        xAxis: { type: "value", min: 0, max: 1, name: t("eq.dist.cum_pop"), nameLocation: "middle", nameGap: 26, axisLabel: { color: th.muted }, splitLine: { lineStyle: { color: th.grid } } },
        yAxis: { type: "value", min: 0, max: 1, name: t("eq.dist.cum_val"), nameLocation: "middle", nameGap: 32, axisLabel: { color: th.muted }, splitLine: { lineStyle: { color: th.grid } } },
        series: [
          { name: t("eq.dist.equal"), type: "line", data: [[0, 0], [1, 1]], symbol: "none", lineStyle: { color: th.muted, type: "dotted", width: 1 } },
          { name: t("eq.dist.before"), type: "line", data: b || [], symbol: "none", lineStyle: { color: th.palette[1], type: "dashed", width: 2 }, itemStyle: { color: th.palette[1] } },
          { name: t("eq.dist.after"), type: "line", data: a || [], symbol: "none", lineStyle: { color: th.palette[0], width: 2.2 }, itemStyle: { color: th.palette[0] } }
        ]
      }));
    }
    const qz = panelApi.body.querySelector('[data-slot="quint"]');
    if (qz) {
      const qs = S.sum.quintiles;
      ext.chart(qz, th => ({
        grid: { left: 44, right: 12, top: 30, bottom: 28 },
        legend: { top: 0, textStyle: { color: th.text, fontSize: 11 } },
        tooltip: { trigger: "axis", valueFormatter: v => v === null || v === undefined ? t("ext.no_data") : pctText(v) },
        xAxis: { type: "category", data: qs.map(q => t("eq.v.q", { q: q.quintile })), axisLabel: { color: th.muted } },
        yAxis: { type: "value", axisLabel: { color: th.muted, formatter: v => pctText(v) }, splitLine: { lineStyle: { color: th.grid } } },
        series: [
          { name: t("eq.v.pop_share"), type: "bar", data: qs.map(q => q.pop_share), itemStyle: { color: th.muted } },
          { name: t("eq.v.new_share"), type: "bar", data: qs.map(q => q.share_of_newly_served), itemStyle: { color: th.palette[0] } }
        ]
      }));
    }
  }

  /* ---------------- downloads ---------------- */
  async function downloadCsv() {
    try {
      const res = await fetch(`${API}/mahalle.csv?run_id=${encodeURIComponent(S.runId)}&solution_id=${encodeURIComponent(S.solId)}`);
      if (!res.ok) throw new Error(res.statusText);
      ext.download(`hakkaniyet_${S.solId}.csv`, await res.blob(), "text/csv");
    } catch (e) { ext.toast(t("ext.error", { msg: e.message })); }
  }
  function downloadGeoJSON() {
    if (!S.fc) return;
    ext.download(`hakkaniyet_${S.solId}.geojson`, JSON.stringify(S.fc), "application/geo+json");
  }

  /* ---------------- events ---------------- */
  function bind() {
    if (bound) return; bound = true;
    const root = panelApi.body;
    root.addEventListener("change", ev => {
      const b = ev.target.dataset && ev.target.dataset.bind; if (!b) return;
      if (b === "run") { S.runId = ev.target.value; S.solId = ""; S.cmpId = ""; loadSolutions(); }
      if (b === "sol") { S.solId = ev.target.value; if (S.cmpId === S.solId) S.cmpId = ""; loadSolution(); }
      if (b === "cmp") { S.cmpId = ev.target.value; loadCompare(false); }
    });
    root.addEventListener("click", ev => {
      const el = ev.target.closest("button"); if (!el) return;
      if (el.dataset.tab) { S.tab = el.dataset.tab; render(); drawMap(); return; }
      if (el.dataset.metric) { S.metric = el.dataset.metric; render(); drawMap(); return; }
      if (el.dataset.dist) { S.distVar = el.dataset.dist; render(); return; }
      if (el.dataset.cmpmap) { S.cmpMap = el.dataset.cmpmap; render(); drawMap(); return; }
      if (el.dataset.act === "csv") downloadCsv();
      if (el.dataset.act === "geojson") downloadGeoJSON();
    });
  }
  ext.on("portfolio", d => {
    if (!d || !d.solution_id || !S.ready) return;
    const id = String(d.solution_id), run = d.run_id ? String(d.run_id) : S.runId;
    const apply = () => {
      if (hasAlloc(id)) { if (id !== S.solId) { S.solId = id; if (S.cmpId === id) S.cmpId = ""; loadSolution(); } }
      else { S.msg = t("eq.no_alloc_event", { id }); render(); }
    };
    if (run !== S.runId) {
      const r = S.runs.find(x => x.run_id === run);
      if (!r || !r.supported) { S.msg = t("eq.event_other_run", { id, run }); render(); return; }
      S.runId = run; S.solId = id; loadSolutions().then(() => { if (!hasAlloc(id)) apply(); });
      return;
    }
    apply();
  });
  ext.on("lang", () => { if (panelApi && S.ready) { render(); drawMap(); } });
  ext.on("theme", () => { if (isOpen()) { ext.removeByPrefix(`${SRC}-line`); ext.removeByPrefix(`${SRC}-sel`); drawMap(); drawCharts(); } });
  ext.on("panel-close", id => { if (id === "equity") clearMap(); });
  ext.on("panel-open", id => { if (id === "equity" && S.sum) drawMap(); });

  function open() {
    panelApi = ext.panel("equity", { titleKey: "eq.title", wide: true, icon: "⚖" });
    panelApi.el.classList.add("eq-panel");
    bind();
    panelApi.show();
    if (!S.ready) init(); else { render(); drawMap(); }
  }

  ext.register({
    id: "equity", icon: "⚖", titleKey: "eq.title", subtitleKey: "eq.subtitle",
    keywords: ["hakkaniyet", "equity", "gini", "lorenz", "atkinson", "theil", "kırılganlık", "vulnerability", "mahalle", "adalet", "justice"],
    open
  });
})();
