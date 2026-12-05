/* PARETİZ ext module: budget — Bütçe–Kazanç Eğrisi / Budget–Benefit Curve.
 *
 * Descriptive reading of a published Pareto front along its relative
 * implementation-cost axis Q (not TL): what the front reaches among its
 * solutions within a budget (step curve), marginal returns per budget unit,
 * the budget_05 / budget_20 sensitivity fronts, and a budget question.
 * Nothing is generated, re-optimised or labelled best.
 * Backend: /api/v1/ext/budget/* (api/extensions/budget.py, engine/ext_budget.py).
 * Emits ext.emit("portfolio", {run_id, solution_id, candidate_ids}).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/budget";
  const SRC = "ext-budget-sites";
  const SERIES = ["U", "C", "R", "served"];

  ext.strings({
    tr: {
      "budget.title": "Bütçe–Kazanç Eğrisi",
      "budget.subtitle": "Göreli maliyet bütçesiyle cephede ulaşılabilen değerler, marjinal getiri ve bütçe duyarlılığı",
      "budget.run": "Yayımlanmış koşu",
      "budget.run.gundelik": "Gündelik",
      "budget.run.afet": "Afet",
      "budget.run.other": "Diğer",
      "budget.run.opt": "{mode} · {title} · {n} çözüm{flag}",
      "budget.run.superseded": " · yerine yenisi var",
      "budget.run.none": "Yayımlanmış koşu yok.",
      "budget.intro": "Her bütçe düzeyinde, maliyeti (Q) bu bütçeyi aşmayan cephe çözümleri arasında ulaşılabilen değer gösterilir. Q göreli bir maliyet göstergesidir, TL değildir. Yeni çözüm üretilmez; seçim sizindir.",
      "budget.loading": "Eğri hesaplanıyor…",
      "budget.kpi.n": "baskın olmayan çözüm",
      "budget.kpi.q": "Q aralığı (göreli birim)",
      "budget.kpi.cap": "koşu bütçe tavanı",
      "budget.kpi.cap_share": "aday maliyet toplamına oranı %{p}",
      "budget.kpi.range": "{key} aralığı",
      "budget.series": "Gösterilen değer",
      "budget.s.U": "U · karşılanmayan ağırlıklı talep",
      "budget.s.C": "C · kişi başı ortalama ağ maliyeti",
      "budget.s.R": "R · kuyruk erişim riski (CVaR)",
      "budget.s.served": "Hizmet alan kişi",
      "budget.short.U": "U",
      "budget.short.C": "C",
      "budget.short.R": "R",
      "budget.short.served": "Hizmet alan",
      "budget.unit.weighted persons": "ağırlıklı kişi",
      "budget.unit.seconds": "sn",
      "budget.unit.relative_proxy_only": "göreli birim",
      "budget.unit.persons": "kişi",
      "budget.sense.min": "küçük olan daha az ihtiyaç ya da süre demektir",
      "budget.sense.max": "büyük olan daha çok kişi demektir",
      "budget.axis.budget": "Bütçe B (Q, göreli birim)",
      "budget.axis.rate": "{key} / bütçe birimi",
      "budget.curve.name": "Cephede ulaşılabilen {key}",
      "budget.cap.line": "koşu tavanı",
      "budget.zone.label": "getiri azalma bölgesi",
      "budget.tip.level": "B = {b} ({p} · Q üst değeri)",
      "budget.tip.value": "{key}: {v}",
      "budget.tip.sid": "çözüm {sid}",
      "budget.tip.within": "{n} çözüm bütçe içinde",
      "budget.overlay": "Bütçe duyarlılığı eğrilerini göster (Bütçe %5 · temel · Bütçe %20)",
      "budget.overlay.none": "Bu koşu için yayımlanmış bütçe duyarlılığı koşusu yok (Veri yok).",
      "budget.overlay.missing": "{label}: yayımlanmış cephe okunamadı (Veri yok).",
      "budget.overlay.note": "Eğriler ortak bütçe ızgarasında okunur. Bir cephenin en yüksek Q değerinden sonra tüm çözümleri bütçe içindedir, eğri yataylaşır. Tavan payları aday maliyet toplamına göredir.",
      "budget.overlay.base": "{label} (tavan %{p})",
      "budget.marg.title": "Marjinal getiri",
      "budget.marg.note": "Çubuk: ardışık bütçe düzeyleri arasında {key} değerindeki iyileşme / bütçe farkı. Çizgi: bütçe aralığının son %{w}'luk dilimindeki ortalama getiri. Kesikli çizgi: başlangıç getirisinin %{f}'u. Dikey eksen: {key} / bütçe birimi.",
      "budget.marg.bar": "dilim getirisi",
      "budget.marg.smooth": "kayan ortalama getiri",
      "budget.marg.thr": "başlangıcın %{f}'u",
      "budget.flat.none": "{key} için incelenen bütçe aralığında getiri azalma bölgesi yok: kayan ortalama getirinin başlangıç getirisine oranı en düşük %{r}.",
      "budget.flat.onset": "{key} için getiri azalma bölgesi B ≈ {b} ({p} · Q üst değeri) düzeyinden itibaren başlıyor. Bu düzeye kadar alınan iyileşmenin cephedeki toplam {key} iyileşmesine oranı %{s}.",
      "budget.flat.zones": "{key} için ara bölgelerde getiri azalıyor ({n} bölge), ancak bütçe artışıyla yeniden yükseliyor.",
      "budget.flat.no_initial": "{key} için başlangıç getirisi sıfır ya da Veri yok; getiri azalma bölgesi tanımlanamıyor.",
      "budget.flat.desc": "Bu ayrım betimleyicidir; bir bütçe önerisi değildir.",
      "budget.q.title": "Bütçe sorusu",
      "budget.q.value": "Bütçe",
      "budget.q.mode": "Birim",
      "budget.q.mode.rel": "göreli birim (Q)",
      "budget.q.mode.pct": "Q üst değerinin %'si",
      "budget.q.ask": "Sor",
      "budget.q.hint": "Bir bütçe yazın; bu bütçe içindeki çözümler ve ulaşılabilen en düşük U, C, R değerleri listelenir.",
      "budget.q.bad": "Geçerli bir bütçe girin (0 ya da daha büyük; yüzde için 0–100).",
      "budget.q.head": "B = {b} göreli birim ({p} · Q üst değeri): {n} çözüm bütçe içinde.",
      "budget.q.below": "Bu bütçe cephedeki en düşük Q değerinin altında; bütçe içinde çözüm yok (Veri yok).",
      "budget.q.covers": "Bu bütçe cephedeki tüm çözümleri kapsıyor; bütçe artışı cephede yeni çözüm eklemiyor.",
      "budget.q.min": "bu bütçeyle cephede ulaşılabilen en düşük {key}",
      "budget.noun.served": "hizmet alan kişi sayısı",
      "budget.q.max": "bu bütçeyle cephede ulaşılabilen en yüksek {key}",
      "budget.q.plus": "+%{p} bütçe (B = {b}) eklerse",
      "budget.q.plus_n": "{n} çözüm daha bütçe içine girer.",
      "budget.q.plus_none": "Bütçe içine yeni çözüm girmez.",
      "budget.q.gain": "{key}: {v1} → {v2} ({d})",
      "budget.q.same": "{key}: değişmez ({v})",
      "budget.q.list": "Bütçe içindeki çözümler (Q'ya göre, ilk {n})",
      "budget.card.title": "Seçili çözüm",
      "budget.card.hint": "Eğride bir noktaya tıklayın; o bütçede değeri sağlayan çözüm burada açılır.",
      "budget.card.create": "{n} yeni park",
      "budget.card.upgrade": "{n} iyileştirme",
      "budget.card.qshare": "Q / cephedeki en yüksek Q: %{p}",
      "budget.card.run": "Koşu: {run}",
      "budget.map": "Haritada göster",
      "budget.map.hide": "Haritadan kaldır",
      "budget.map.loading": "Portföy yükleniyor…",
      "budget.map.shown": "{id}: {n} müdahale haritada.",
      "budget.map.empty": "Bu portföyün geometrisi yok (Veri yok).",
      "budget.csv": "Eğriyi CSV indir",
      "budget.prov": "Köken: {run} · sözleşme {sha} · {status}",
      "budget.prov.ready": "nihai koşu",
      "budget.prov.not_ready": "nihai sonuç değil",
      "budget.served.missing": "Bu koşuda hizmet alan kişi alanı yok (Veri yok)."
    },
    en: {
      "budget.title": "Budget–Benefit Curve",
      "budget.subtitle": "Values reachable on the front within a relative-cost budget, marginal returns and budget sensitivity",
      "budget.run": "Published run",
      "budget.run.gundelik": "Daily",
      "budget.run.afet": "Disaster",
      "budget.run.other": "Other",
      "budget.run.opt": "{mode} · {title} · {n} solutions{flag}",
      "budget.run.superseded": " · superseded",
      "budget.run.none": "No published run.",
      "budget.intro": "For each budget level the chart shows the value reachable among front solutions whose cost (Q) does not exceed that budget. Q is a relative cost proxy, not TL. No new solution is generated; the choice is yours.",
      "budget.loading": "Computing the curve…",
      "budget.kpi.n": "nondominated solutions",
      "budget.kpi.q": "Q range (relative units)",
      "budget.kpi.cap": "run budget cap",
      "budget.kpi.cap_share": "{p}% of the total candidate cost",
      "budget.kpi.range": "{key} range",
      "budget.series": "Shown value",
      "budget.s.U": "U · unmet weighted demand",
      "budget.s.C": "C · mean network cost per person",
      "budget.s.R": "R · tail access risk (CVaR)",
      "budget.s.served": "Persons served",
      "budget.short.U": "U",
      "budget.short.C": "C",
      "budget.short.R": "R",
      "budget.short.served": "Served",
      "budget.unit.weighted persons": "weighted persons",
      "budget.unit.seconds": "s",
      "budget.unit.relative_proxy_only": "relative units",
      "budget.unit.persons": "persons",
      "budget.sense.min": "lower means less need or less time",
      "budget.sense.max": "higher means more people",
      "budget.axis.budget": "Budget B (Q, relative units)",
      "budget.axis.rate": "{key} per budget unit",
      "budget.curve.name": "{key} reachable on the front",
      "budget.cap.line": "run cap",
      "budget.zone.label": "diminishing-returns zone",
      "budget.tip.level": "B = {b} ({p} of max Q)",
      "budget.tip.value": "{key}: {v}",
      "budget.tip.sid": "solution {sid}",
      "budget.tip.within": "{n} solutions within budget",
      "budget.overlay": "Show budget sensitivity curves (Budget 5% · base · Budget 20%)",
      "budget.overlay.none": "No published budget sensitivity run for this run (No data).",
      "budget.overlay.missing": "{label}: published front could not be read (No data).",
      "budget.overlay.note": "Curves are read on a common budget grid. Beyond a front's maximum Q all its solutions are within budget and the curve stays flat. Cap shares refer to the total candidate cost.",
      "budget.overlay.base": "{label} (cap {p}%)",
      "budget.marg.title": "Marginal returns",
      "budget.marg.note": "Bars: improvement in {key} between consecutive budget levels / budget difference. Line: mean return over the trailing {w}% of the budget range. Dashed line: {f}% of the initial return. Vertical axis: {key} per budget unit.",
      "budget.marg.bar": "segment return",
      "budget.marg.smooth": "moving mean return",
      "budget.marg.thr": "{f}% of initial",
      "budget.flat.none": "No diminishing-returns zone for {key} in the examined budget range: the moving mean return stays at or above {r}% of the initial return.",
      "budget.flat.onset": "For {key} the diminishing-returns zone starts at B ≈ {b} ({p} of max Q). Up to that level {s}% of the total {key} improvement on the front is reached.",
      "budget.flat.zones": "For {key} returns diminish in intermediate zones ({n} zones) but rise again with more budget.",
      "budget.flat.no_initial": "For {key} the initial return is zero or missing; no diminishing-returns zone can be defined.",
      "budget.flat.desc": "This distinction is descriptive; it is not a budget recommendation.",
      "budget.q.title": "Budget question",
      "budget.q.value": "Budget",
      "budget.q.mode": "Unit",
      "budget.q.mode.rel": "relative units (Q)",
      "budget.q.mode.pct": "% of max Q",
      "budget.q.ask": "Ask",
      "budget.q.hint": "Type a budget; the solutions within it and the lowest U, C, R reachable are listed.",
      "budget.q.bad": "Enter a valid budget (0 or more; 0–100 for a percentage).",
      "budget.q.head": "B = {b} relative units ({p} of max Q): {n} solutions within budget.",
      "budget.q.below": "This budget is below the lowest Q on the front; no solution is within budget (No data).",
      "budget.q.covers": "This budget covers every solution on the front; more budget adds no new solution on this front.",
      "budget.q.min": "lowest {key} reachable on the front with this budget",
      "budget.noun.served": "number of persons served",
      "budget.q.max": "highest {key} reachable on the front with this budget",
      "budget.q.plus": "With +{p}% budget (B = {b})",
      "budget.q.plus_n": "{n} more solutions come within budget.",
      "budget.q.plus_none": "No new solution comes within budget.",
      "budget.q.gain": "{key}: {v1} → {v2} ({d})",
      "budget.q.same": "{key}: unchanged ({v})",
      "budget.q.list": "Solutions within budget (by Q, first {n})",
      "budget.card.title": "Selected solution",
      "budget.card.hint": "Click a point on the curve; the solution reaching that value at that budget opens here.",
      "budget.card.create": "{n} new parks",
      "budget.card.upgrade": "{n} upgrades",
      "budget.card.qshare": "Q / max Q on the front: {p}%",
      "budget.card.run": "Run: {run}",
      "budget.map": "Show on map",
      "budget.map.hide": "Remove from map",
      "budget.map.loading": "Loading portfolio…",
      "budget.map.shown": "{id}: {n} interventions on the map.",
      "budget.map.empty": "This portfolio has no geometry (No data).",
      "budget.csv": "Download curve CSV",
      "budget.prov": "Source: {run} · contract {sha} · {status}",
      "budget.prov.ready": "final run",
      "budget.prov.not_ready": "not a final result",
      "budget.served.missing": "This run has no persons-served field (No data)."
    }
  });

  const S = {
    runs: [], runId: null, steps: 60, key: "U", data: null, overlayOn: false, overlay: null,
    sel: null, q: null, qText: "", qMode: "pct", mapShown: null, error: null, loading: false, portCache: new Map()
  };
  let panelApi = null, root = null, bound = false, reqSeq = 0;

  /* ---------------------------------------------------------------- helpers */
  const num = (v, d = 1) => ext.fmt(v, d);
  const nd = () => `<span class="bg-nd">${esc(t("ext.no_data"))}</span>`;
  const pct = (v, d = 1) => (v === null || v === undefined || !Number.isFinite(+v)) ? t("ext.no_data") : `%${(+v * 100).toLocaleString(P.locale(), { maximumFractionDigits: d })}`;
  const pctEn = (v, d = 1) => (v === null || v === undefined || !Number.isFinite(+v)) ? t("ext.no_data") : `${(+v * 100).toLocaleString(P.locale(), { maximumFractionDigits: d })}%`;
  const share = (v, d = 1) => ext.lang() === "en" ? pctEn(v, d) : pct(v, d);
  const plain = (v, d = 1) => (v === null || v === undefined || !Number.isFinite(+v)) ? t("ext.no_data") : (+v * 100).toLocaleString(P.locale(), { maximumFractionDigits: d });
  const digits = key => key === "C" || key === "R" ? 2 : 0;
  const objMeta = key => (S.data && S.data.front.objectives.find(o => o.id === key)) || null;
  function unitOf(key) {
    if (key === "served") return t("budget.unit.persons");
    const o = objMeta(key); if (!o) return "";
    const k = `budget.unit.${o.unit}`, s = t(k); return s === k ? o.unit : s;
  }
  const senseOf = key => S.data && S.data.front.series_sense ? S.data.front.series_sense[key] : "min";
  const label = key => t(`budget.s.${key}`);
  const short = key => t(`budget.short.${key}`);
  const noun = key => key === "served" ? t("budget.noun.served") : short(key);
  function err(e) { S.error = e && e.message ? e.message : String(e); paint(); }
  const sel = q => root && root.querySelector(q);

  /* ---------------------------------------------------------------- data */
  async function loadRuns() {
    const res = await ext.api(`${API}/status`);
    S.runs = res.runs || [];
    if (!S.runId || !S.runs.some(r => r.run_id === S.runId)) S.runId = res.default_run_id;
    if (res.defaults && res.defaults.steps) S.steps = res.defaults.steps;
  }
  async function loadCurve() {
    if (!S.runId) { paint(); return; }
    const seq = ++reqSeq;
    S.loading = true; S.error = null; S.data = null; S.overlay = null; S.q = null; S.sel = null; paint();
    try {
      const params = new URLSearchParams({ run_id: S.runId, steps: String(S.steps) });
      if (S.overlayOn) params.set("overlay_sensitivity", "true");
      const res = await ext.api(`${API}/curve?${params}`);
      if (seq !== reqSeq) return;
      S.data = res; S.overlay = res.overlay || null;
      if (!res.series[S.key]) S.key = res.front.series[0];
      panelApi && panelApi.setProvenance(res.provenance);
    } catch (e) { if (seq === reqSeq) S.error = e.message; }
    finally { if (seq === reqSeq) { S.loading = false; paint(); if (S.qText) ask(); } }
  }
  async function loadOverlay() {
    if (!S.data) return;
    const seq = reqSeq;
    try {
      const params = new URLSearchParams({ run_id: S.runId, steps: String(S.steps), overlay_sensitivity: "true" });
      const res = await ext.api(`${API}/curve?${params}`);
      if (seq !== reqSeq) return;
      S.overlay = res.overlay || null; drawCurve();
      paintOverlayNote();
    } catch (e) { err(e); }
  }

  /* ---------------------------------------------------------------- budget question */
  async function ask() {
    const raw = String(S.qText || "").trim().replace(/\s/g, "").replace(",", ".");
    const v = Number(raw);
    const box = sel(".bg-qres");
    if (!raw || !Number.isFinite(v) || v < 0 || (S.qMode === "pct" && v > 100)) { S.q = { error: t("budget.q.bad") }; paintQuery(); return; }
    const params = new URLSearchParams({ run_id: S.runId });
    if (S.qMode === "pct") params.set("share", String(v / 100)); else params.set("budget", String(v));
    if (box) box.innerHTML = `<p class="ext-note">${esc(t("ext.loading"))}</p>`;
    try { S.q = await ext.api(`${API}/query?${params}`); }
    catch (e) { S.q = { error: e.message }; }
    paintQuery();
  }

  /* ---------------------------------------------------------------- selection + map */
  async function portfolio(runId, sid) {
    const key = `${runId}|${sid}`;
    if (S.portCache.has(key)) return S.portCache.get(key);
    const res = await ext.api(`/api/v1/final-runs/${encodeURIComponent(runId)}/portfolios/${encodeURIComponent(sid)}`);
    if (S.portCache.size > 12) S.portCache.delete(S.portCache.keys().next().value);
    S.portCache.set(key, res);
    return res;
  }
  function recordFromPortfolio(res) {
    const objectives = {}; (res.objectives || []).forEach(o => { objectives[o.key] = o.value; });
    const kinds = (res.interventions || []).map(r => r.kind);
    const q = (res.objectives || []).find(o => o.key === "Q");
    return { solution_id: res.solution_id, objectives, served: null, servedUnknown: true,
      n_create: kinds.filter(k => k === "create").length, n_upgrade: kinds.filter(k => k === "upgrade").length,
      q_share_of_max: q && q.front_max ? q.value / q.front_max : null };
  }
  async function select(sid, runId = S.runId) {
    if (!sid) return;
    const rec = runId === S.runId && ((S.data && S.data.records[sid]) || (S.q && S.q.records && S.q.records[sid]));
    S.sel = { sid, runId, rec: rec || null, loading: !rec };
    paintCard(); drawCurve();
    if (!rec) {
      try { const res = await portfolio(runId, sid); if (S.sel && S.sel.sid === sid && S.sel.runId === runId) { S.sel.rec = recordFromPortfolio(res); S.sel.loading = false; paintCard(); } }
      catch (e) { if (S.sel) { S.sel.loading = false; S.sel.error = e.message; paintCard(); } }
    }
    const card = sel(".bg-card"); if (card) card.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
  function clearMap() { ext.removeByPrefix(SRC); S.mapShown = null; }
  async function toggleMap(sid, runId) {
    const key = `${runId}|${sid}`;
    if (S.mapShown === key) { clearMap(); paintCard(); return; }
    const hint = ext.toast(t("budget.map.loading"), 0);
    try {
      const res = await portfolio(runId, sid);
      const fc = res.sites || { type: "FeatureCollection", features: [] };
      const candidateIds = (res.interventions || []).map(r => r.candidate_id).filter(Boolean);
      ext.whenMap(() => {
        ext.setGeoJSON(SRC, fc);
        ext.addLayerOnce({ id: `${SRC}-fill`, type: "fill", source: SRC, filter: ["==", "$type", "Polygon"], paint: { "fill-color": ["match", ["get", "kind"], "upgrade", "#cf9836", "#1f9b8e"], "fill-opacity": 0.45 } });
        ext.addLayerOnce({ id: `${SRC}-line`, type: "line", source: SRC, filter: ["!=", "$type", "Point"], paint: { "line-color": ext.isDark() ? "#f1ebe2" : "#2d2925", "line-width": 1.4 } });
        ext.addLayerOnce({ id: `${SRC}-pt`, type: "circle", source: SRC, filter: ["==", "$type", "Point"], paint: { "circle-radius": 5, "circle-color": "#1f9b8e", "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } });
        if (fc.features.length) ext.fitGeoJSON(fc);
      });
      S.mapShown = key;
      ext.emit("portfolio", { run_id: runId, solution_id: sid, candidate_ids: candidateIds });
      ext.toast(fc.features.length ? t("budget.map.shown", { id: sid, n: fc.features.length }) : t("budget.map.empty"));
    } catch (e) { ext.toast(t("ext.error", { msg: e.message })); }
    finally { hint.remove(); }
    paintCard();
  }

  /* ---------------------------------------------------------------- render */
  function runOptions() {
    if (!S.runs.length) return `<option value="">${esc(t("budget.run.none"))}</option>`;
    return S.runs.map(r => {
      const mode = t(r.mode === "afet" ? "budget.run.afet" : r.mode === "gundelik" ? "budget.run.gundelik" : "budget.run.other");
      const txt = t("budget.run.opt", { mode, title: r.title || r.run_id, n: r.solution_count ?? "?", flag: r.superseded ? t("budget.run.superseded") : "" });
      return `<option value="${esc(r.run_id)}"${r.run_id === S.runId ? " selected" : ""} title="${esc(r.run_id)}">${esc(txt)}</option>`;
    }).join("");
  }
  function skeleton() {
    return `<div class="bg-root">
      <label class="ext-field bg-run">${esc(t("budget.run"))}<select data-bind="run">${runOptions()}</select></label>
      <p class="ext-note">${esc(t("budget.intro"))}</p>
      <div class="bg-main"></div>
    </div>`;
  }
  function paint() {
    if (!panelApi) return;
    if (!root) { panelApi.body.innerHTML = skeleton(); root = panelApi.body.querySelector(".bg-root"); }
    const runSel = sel("[data-bind=run]"); if (runSel) runSel.innerHTML = runOptions();
    const main = sel(".bg-main");
    if (window.echarts) main.querySelectorAll(".bg-chart").forEach(el => { const c = window.echarts.getInstanceByDom(el); if (c) c.dispose(); if (el._extRO) el._extRO.disconnect(); });
    if (S.error) { main.innerHTML = `<p class="bg-err" role="alert">${esc(t("ext.error", { msg: S.error }))}</p>`; return; }
    if (S.loading || !S.data) { main.innerHTML = `<p class="ext-note bg-loading">${esc(S.runId ? t("budget.loading") : t("budget.run.none"))}</p>`; return; }
    const d = S.data, f = d.front;
    const segs = SERIES.filter(k => d.series[k]).map(k => `<button type="button" class="bg-seg-btn" role="tab" data-key="${esc(k)}" aria-selected="${k === S.key}">${esc(short(k))}</button>`).join("");
    const capShare = f.budget_cap_share_of_total;
    main.innerHTML = `
      <div class="ext-kpis bg-kpis">
        <div class="ext-kpi"><b>${esc(num(f.n_solutions, 0))}</b><span>${esc(t("budget.kpi.n"))}</span></div>
        <div class="ext-kpi"><b>${esc(num(f.q_min, 0))}–${esc(num(f.q_max, 0))}</b><span>${esc(t("budget.kpi.q"))}</span></div>
        <div class="ext-kpi"><b>${f.budget_cap === null || f.budget_cap === undefined ? esc(t("ext.no_data")) : esc(num(f.budget_cap, 0))}</b><span>${esc(t("budget.kpi.cap"))}${capShare !== null && capShare !== undefined ? ` · ${esc(t("budget.kpi.cap_share", { p: plain(capShare, 1) }))}` : ""}</span></div>
      </div>
      <div class="bg-seg" role="tablist" aria-label="${esc(t("budget.series"))}">${segs}</div>
      <p class="bg-small bg-keyline"></p>
      <div class="bg-chart" id="bgCurve" role="img"></div>
      <label class="bg-check"><input type="checkbox" data-bind="overlay"${S.overlayOn ? " checked" : ""}> <span>${esc(t("budget.overlay"))}</span></label>
      <p class="ext-note bg-ovnote"></p>
      <h5>${esc(t("budget.marg.title"))}</h5>
      <div class="bg-chart bg-chart-s" id="bgMarg" role="img"></div>
      <p class="ext-note bg-margnote"></p>
      <p class="bg-flat" aria-live="polite"></p>
      <h5>${esc(t("budget.q.title"))}</h5>
      <form class="bg-qform" novalidate>
        <label class="ext-field bg-qv">${esc(t("budget.q.value"))}<input type="text" inputmode="decimal" data-bind="qval" value="${esc(S.qText)}" autocomplete="off"></label>
        <label class="ext-field bg-qm">${esc(t("budget.q.mode"))}<select data-bind="qmode">
          <option value="pct"${S.qMode === "pct" ? " selected" : ""}>${esc(t("budget.q.mode.pct"))}</option>
          <option value="rel"${S.qMode === "rel" ? " selected" : ""}>${esc(t("budget.q.mode.rel"))}</option></select></label>
        <button type="submit" class="ext-btn primary bg-qbtn">${esc(t("budget.q.ask"))}</button>
      </form>
      <div class="bg-qres" aria-live="polite"><p class="ext-note">${esc(t("budget.q.hint"))}</p></div>
      <div class="bg-card"></div>
      <div class="ext-row bg-actions"><button type="button" class="ext-btn" data-act-b="csv">${esc(t("budget.csv"))}</button></div>
      <p class="bg-prov"></p>`;
    paintKey(); drawCurve(); drawMarginal(); paintOverlayNote(); paintQuery(); paintCard(); paintProv();
  }
  function paintKey() {
    const el = sel(".bg-keyline"); if (!el || !S.data) return;
    const s = S.data.series[S.key]; const vals = s.values.filter(v => v !== null);
    const lo = Math.min(...vals), hi = Math.max(...vals);
    el.innerHTML = `${esc(label(S.key))} · ${esc(unitOf(S.key))} · ${esc(t(senseOf(S.key) === "max" ? "budget.sense.max" : "budget.sense.min"))}<br>${esc(t("budget.kpi.range", { key: short(S.key) }))}: <b>${esc(num(lo, digits(S.key)))}</b> – <b>${esc(num(hi, digits(S.key)))}</b>`;
    if (S.key === "served" && S.data.front.served && !S.data.front.served.available) el.innerHTML += `<br>${esc(t("budget.served.missing"))}`;
  }
  function paintProv() {
    const el = sel(".bg-prov"); if (!el || !S.data) return;
    const p = S.data.provenance || {};
    const sha = (p.inputs || []).map(x => String(x)).find(x => x.startsWith("contract_sha256=")) || "";
    el.textContent = t("budget.prov", { run: S.runId, sha: sha.replace("contract_sha256=", "").slice(0, 12) || t("ext.no_data"), status: t(p.research_result_ready ? "budget.prov.ready" : "budget.prov.not_ready") });
    el.title = (p.assumptions || []).join(" · ");
  }
  function paintOverlayNote() {
    const el = sel(".bg-ovnote"); if (!el || !S.data) return;
    if (!S.data.sensitivity_available || !S.data.sensitivity_available.length) { el.textContent = t("budget.overlay.none"); const cb = sel("[data-bind=overlay]"); if (cb) cb.disabled = true; return; }
    if (!S.overlayOn) { el.textContent = ""; return; }
    const miss = S.overlay ? S.overlay.scenarios.filter(s => !s.available).map(s => t("budget.overlay.missing", { label: ext.lang() === "en" ? s.label_en : s.label_tr })) : [];
    el.textContent = [t("budget.overlay.note"), ...miss].join(" ");
  }

  /* ---------------------------------------------------------------- charts */
  const OV_COLORS = { budget_05: 3, base: 0, budget_20: 1 };
  function drawCurve() {
    const box = sel("#bgCurve"); if (!box || !S.data) return;
    const d = S.data, key = S.key, s = d.series[key], m = d.marginal[key] || {};
    const dg = digits(key), qmax = d.front.q_max;
    box.setAttribute("aria-label", t("budget.curve.name", { key: label(key) }));
    const useOv = S.overlayOn && S.overlay && S.overlay.levels && S.overlay.levels.length;
    const selPt = [];
    const main = d.levels.map((b, i) => {
      if (S.sel && S.sel.runId === S.runId && s.ids[i] === S.sel.sid && s.values[i] !== null) selPt.push([b, s.values[i]]);
      return [b, s.values[i], s.ids[i], d.n_within[i], S.runId];
    });
    const zones = (m.zones || []).map(z => [{ xAxis: z.from_budget, name: t("budget.zone.label") }, { xAxis: z.to_budget }]);
    const cap = d.front.budget_cap;
    ext.chart(box, th => {
      const series = [];
      if (useOv) {
        S.overlay.scenarios.filter(sc => sc.available).forEach(sc => {
          const lb = ext.lang() === "en" ? sc.label_en : sc.label_tr;
          const nm = sc.key === "base" && sc.budget_share ? t("budget.overlay.base", { label: lb, p: plain(sc.budget_share, 0) }) : lb;
          const color = th.palette[OV_COLORS[sc.key] ?? 4];
          series.push({
            name: nm, type: "line", step: "end", showSymbol: false, symbolSize: 6, data: S.overlay.levels.map((b, i) => [b, sc.series[key] ? sc.series[key][i] : null, sc.ids[key] ? sc.ids[key][i] : null, null, sc.run_id]),
            lineStyle: { width: sc.key === "base" ? 2.6 : 1.8, color }, itemStyle: { color }, connectNulls: false, z: sc.key === "base" ? 4 : 3,
            markLine: sc.budget_cap ? { symbol: "none", silent: true, label: { show: false }, lineStyle: { color, type: "dotted", width: 1 }, data: [{ xAxis: sc.budget_cap }] } : undefined
          });
        });
      } else {
        series.push({
          name: t("budget.curve.name", { key: short(key) }), type: "line", step: "end", data: main, showSymbol: true, symbolSize: 4,
          lineStyle: { width: 2.4, color: th.palette[0] }, itemStyle: { color: th.palette[0] }, z: 3,
          markArea: zones.length ? { silent: true, itemStyle: { color: ext.isDark() ? "rgba(255,255,255,.07)" : "rgba(60,50,40,.07)" }, label: { color: th.muted, fontSize: 10, position: "insideTop" }, data: zones } : undefined,
          markLine: cap !== null && cap !== undefined ? { symbol: "none", silent: true, lineStyle: { color: th.muted, type: "dashed" }, label: { formatter: t("budget.cap.line"), color: th.muted, fontSize: 10, position: "insideEndTop" }, data: [{ xAxis: cap }] } : undefined
        });
      }
      if (selPt.length && !useOv) series.push({ name: "sel", type: "scatter", data: selPt.slice(0, 1), symbol: "diamond", symbolSize: 13, itemStyle: { color: th.palette[1], borderColor: th.text, borderWidth: 1 }, z: 6, silent: true, tooltip: { show: false } });
      return {
        grid: { left: 52, right: 14, top: useOv ? 34 : 12, bottom: 42 },
        legend: useOv ? { top: 0, textStyle: { color: th.muted, fontSize: 10.5 }, itemWidth: 14, itemHeight: 8, data: series.filter(x => x.name !== "sel").map(x => x.name) } : { show: false },
        tooltip: { trigger: "item", confine: true, formatter: p => {
          const v = p.data; if (!v) return "";
          const lines = [esc(p.seriesName), esc(t("budget.tip.level", { b: num(v[0], 0), p: share(qmax ? v[0] / qmax : null) })),
            esc(t("budget.tip.value", { key: short(key), v: num(v[1], dg) }))];
          if (v[2]) lines.push(esc(t("budget.tip.sid", { sid: v[2] })));
          if (v[3] !== null && v[3] !== undefined) lines.push(esc(t("budget.tip.within", { n: v[3] })));
          return lines.join("<br>");
        } },
        xAxis: { type: "value", min: "dataMin", max: "dataMax", name: t("budget.axis.budget"), nameLocation: "middle", nameGap: 26, nameTextStyle: { color: th.muted, fontSize: 10.5 },
          axisLabel: { color: th.muted, fontSize: 10, hideOverlap: true, showMaxLabel: false, formatter: v => compact(v) }, splitLine: { lineStyle: { color: th.grid } } },
        yAxis: { type: "value", scale: true,
          axisLabel: { color: th.muted, fontSize: 10, formatter: v => compact(v) }, splitLine: { lineStyle: { color: th.grid } } },
        series
      };
    });
    const c = window.echarts && window.echarts.getInstanceByDom(box);
    if (c && !box._bgClick) {
      box._bgClick = true;
      c.on("click", p => { if (p && p.data && p.data[2]) select(p.data[2], p.data[4] || S.runId); });
    }
  }
  function compact(v) {
    const a = Math.abs(v);
    if (a >= 1e6) return `${(v / 1e6).toLocaleString(P.locale(), { maximumFractionDigits: 2 })} M`;
    if (a >= 1e4) return `${(v / 1e3).toLocaleString(P.locale(), { maximumFractionDigits: 0 })} k`;
    return v.toLocaleString(P.locale(), { maximumFractionDigits: 2 });
  }
  function drawMarginal() {
    const box = sel("#bgMarg"); if (!box || !S.data) return;
    const d = S.data, key = S.key, m = d.marginal[key];
    const note = sel(".bg-margnote"), flatEl = sel(".bg-flat");
    if (!m) { box.textContent = t("ext.no_data"); return; }
    const mid = d.levels.slice(1).map((b, i) => (b + d.levels[i]) / 2);
    box.setAttribute("aria-label", t("budget.marg.title"));
    const dg = key === "C" || key === "R" ? 6 : 3;
    ext.chart(box, th => ({
      grid: { left: 52, right: 14, top: 28, bottom: 30 },
      legend: { top: 0, textStyle: { color: th.muted, fontSize: 10.5 }, itemWidth: 12, itemHeight: 8 },
      tooltip: { trigger: "axis", confine: true, formatter: ps => {
        const i = ps[0].dataIndex;
        return [esc(t("budget.tip.level", { b: `${num(d.levels[i], 0)}–${num(d.levels[i + 1], 0)}`, p: share(d.share_of_max[i + 1]) })),
          ...ps.map(p => `${esc(p.seriesName)}: ${esc(num(p.value[1], dg))}`)].join("<br>");
      } },
      xAxis: { type: "value", min: d.levels[0], max: d.levels[d.levels.length - 1], axisLabel: { color: th.muted, fontSize: 10, hideOverlap: true, showMaxLabel: false, formatter: v => compact(v) }, splitLine: { show: false } },
      yAxis: { type: "value", axisLabel: { color: th.muted, fontSize: 10, formatter: v => compact(v) }, splitLine: { lineStyle: { color: th.grid } } },
      series: [
        { name: t("budget.marg.bar"), type: "bar", barWidth: "70%", data: mid.map((x, i) => ({ value: [x, m.rates[i]], itemStyle: { color: m.flat[i] ? (ext.isDark() ? "rgba(220,210,195,.35)" : "rgba(60,50,40,.28)") : th.palette[0] } })) },
        { name: t("budget.marg.smooth"), type: "line", showSymbol: false, data: mid.map((x, i) => [x, m.smoothed_rates[i]]), lineStyle: { color: th.palette[2], width: 2 }, itemStyle: { color: th.palette[2] },
          markLine: m.threshold_rate ? { symbol: "none", silent: true, lineStyle: { color: th.palette[6], type: "dashed" }, label: { show: false }, data: [{ yAxis: m.threshold_rate }] } : undefined }
      ]
    }));
    if (note) note.textContent = t("budget.marg.note", { key: short(key), w: 10, f: 10 });
    if (flatEl) {
      const k = short(key); let txt;
      if (!m.initial_rate || m.initial_rate <= 0) txt = t("budget.flat.no_initial", { key: k });
      else if (m.onset_budget !== null && m.onset_budget !== undefined) txt = t("budget.flat.onset", { key: k, b: num(m.onset_budget, 0), p: share(d.front.q_max ? m.onset_budget / d.front.q_max : null), s: plain(m.share_of_gain_at_onset, 1) });
      else if (m.zones && m.zones.length) txt = t("budget.flat.zones", { key: k, n: m.zones.length });
      else {
        const sm = (m.smoothed_rates || []).filter(v => v !== null);
        txt = t("budget.flat.none", { key: k, r: sm.length ? plain(Math.min(...sm) / m.initial_rate, 0) : t("ext.no_data") });
      }
      flatEl.textContent = `${txt} ${t("budget.flat.desc")}`;
    }
  }

  /* ---------------------------------------------------------------- query + card */
  function sidBtn(sid) { return sid ? `<button type="button" class="bg-sid" data-sid="${esc(sid)}">${esc(sid)}</button>` : nd(); }
  function paintQuery() {
    const box = sel(".bg-qres"); if (!box) return;
    const q = S.q;
    if (!q) { box.innerHTML = `<p class="ext-note">${esc(t("budget.q.hint"))}</p>`; return; }
    if (q.error) { box.innerHTML = `<p class="bg-err" role="alert">${esc(q.error)}</p>`; return; }
    const keys = SERIES.filter(k => q.attainable[k]);
    const head = `<p class="bg-qhead">${esc(t("budget.q.head", { b: num(q.budget, 0), p: share(q.share_of_max), n: num(q.n_within, 0) }))}</p>`
      + (q.below_front ? `<p class="bg-status warn">${esc(t("budget.q.below"))}</p>` : "")
      + (q.covers_front ? `<p class="bg-status info">${esc(t("budget.q.covers"))}</p>` : "");
    const rows = keys.map(k => {
      const a = q.attainable[k], sense = senseOf(k);
      return `<li><span class="bg-qk">${esc(short(k))}</span><span class="bg-qt">${esc(t(sense === "max" ? "budget.q.max" : "budget.q.min", { key: noun(k) }))}</span>
        <b class="bg-qv2">${a.value === null ? nd() : esc(num(a.value, digits(k)))}</b>${sidBtn(a.solution_id)}</li>`;
    }).join("");
    const p = q.plus;
    const plusRows = keys.map(k => {
      const a = q.attainable[k], b = p.attainable[k];
      if (a.value === null || b.value === null) return `<li>${esc(short(k))}: ${nd()}</li>`;
      if (!b.improvement) return `<li>${esc(t("budget.q.same", { key: short(k), v: num(a.value, digits(k)) }))}</li>`;
      const sign = senseOf(k) === "max" ? "+" : "−";
      return `<li>${esc(t("budget.q.gain", { key: short(k), v1: num(a.value, digits(k)), v2: num(b.value, digits(k)), d: `${sign}${num(Math.abs(b.improvement), digits(k))}` }))} ${sidBtn(b.solution_id)}</li>`;
    }).join("");
    const list = q.within_ids.slice(0, 12).map(sidBtn).join(" ");
    box.innerHTML = `${head}<ul class="bg-qlist">${rows}</ul>
      <div class="bg-plus"><p class="bg-small"><b>${esc(t("budget.q.plus", { p: Math.round(p.share * 100), b: num(p.budget, 0) }))}</b> · ${esc(p.n_new ? t("budget.q.plus_n", { n: num(p.n_new, 0) }) : t("budget.q.plus_none"))}</p><ul class="bg-pluslist">${plusRows}</ul></div>
      ${q.n_within ? `<details class="bg-within"><summary>${esc(t("budget.q.list", { n: Math.min(12, q.n_within) }))}</summary><div class="bg-sids">${list}</div></details>` : ""}`;
  }
  function paintCard() {
    const box = sel(".bg-card"); if (!box) return;
    if (!S.sel) { box.innerHTML = `<p class="ext-note">${esc(t("budget.card.hint"))}</p>`; return; }
    const { sid, runId, rec } = S.sel;
    if (S.sel.error) { box.innerHTML = `<p class="bg-err">${esc(t("ext.error", { msg: S.sel.error }))}</p>`; return; }
    if (!rec) { box.innerHTML = `<p class="ext-note">${esc(t("ext.loading"))}</p>`; return; }
    const obj = rec.objectives || {};
    const keys = ["U", "C", "R", "Q"].filter(k => k in obj);
    const rows = keys.map(k => `<div class="bg-orow"><span>${esc(k === "Q" ? "Q" : short(k))}</span><b>${obj[k] === null || obj[k] === undefined ? nd() : esc(num(obj[k], k === "C" || k === "R" ? 2 : 0))}</b></div>`).join("")
      + `<div class="bg-orow"><span>${esc(short("served"))}</span><b>${rec.served === null || rec.served === undefined ? nd() : esc(num(rec.served, 0))}</b></div>`;
    const shown = S.mapShown === `${runId}|${sid}`;
    box.innerHTML = `<div class="bg-card-in">
      <div class="bg-card-head"><div><small>${esc(t("budget.card.title"))}</small><h4>${esc(sid)}</h4></div>
        <div class="bg-chips"><span class="bg-chip">${esc(t("budget.card.create", { n: rec.n_create }))}</span><span class="bg-chip up">${esc(t("budget.card.upgrade", { n: rec.n_upgrade }))}</span></div></div>
      <div class="bg-orows">${rows}</div>
      <p class="bg-small">${esc(t("budget.card.qshare", { p: plain(rec.q_share_of_max, 1) }))}${runId !== S.runId ? ` · ${esc(t("budget.card.run", { run: runId }))}` : ""}</p>
      <div class="ext-row"><button type="button" class="ext-btn${shown ? "" : " primary"}" data-act-b="map" aria-pressed="${shown}">${esc(t(shown ? "budget.map.hide" : "budget.map"))}</button></div>
    </div>`;
  }

  /* ---------------------------------------------------------------- events */
  function bind() {
    if (bound) return; bound = true;
    const body = panelApi.body;
    body.addEventListener("change", ev => {
      const b = ev.target.dataset && ev.target.dataset.bind;
      if (b === "run") { S.runId = ev.target.value; clearMap(); loadCurve(); }
      else if (b === "overlay") { S.overlayOn = ev.target.checked; if (S.overlayOn && !S.overlay) loadOverlay(); else { drawCurve(); paintOverlayNote(); } }
      else if (b === "qmode") { S.qMode = ev.target.value; }
    });
    body.addEventListener("input", ev => { if (ev.target.dataset && ev.target.dataset.bind === "qval") S.qText = ev.target.value; });
    body.addEventListener("submit", ev => { if (ev.target.classList.contains("bg-qform")) { ev.preventDefault(); ask(); } });
    body.addEventListener("click", ev => {
      const seg = ev.target.closest(".bg-seg-btn");
      if (seg) { S.key = seg.dataset.key; root.querySelectorAll(".bg-seg-btn").forEach(b => b.setAttribute("aria-selected", String(b === seg))); paintKey(); drawCurve(); drawMarginal(); return; }
      const sidB = ev.target.closest(".bg-sid"); if (sidB) { select(sidB.dataset.sid, S.runId); return; }
      const act = ev.target.closest("[data-act-b]"); if (!act) return;
      if (act.dataset.actB === "csv") {
        const a = document.createElement("a");
        a.href = `${API}/curve.csv?${new URLSearchParams({ run_id: S.runId, steps: String(S.steps) })}`; a.download = ""; document.body.appendChild(a); a.click(); setTimeout(() => a.remove(), 200);
      } else if (act.dataset.actB === "map" && S.sel) toggleMap(S.sel.sid, S.sel.runId);
    });
    body.addEventListener("keydown", ev => {
      const seg = ev.target.closest && ev.target.closest(".bg-seg-btn"); if (!seg || !["ArrowLeft", "ArrowRight"].includes(ev.key)) return;
      const btns = [...root.querySelectorAll(".bg-seg-btn")]; const i = btns.indexOf(seg);
      const nxt = btns[(i + (ev.key === "ArrowRight" ? 1 : btns.length - 1)) % btns.length]; nxt.focus(); nxt.click();
    });
  }

  ext.on("lang", () => { if (panelApi && !panelApi.el.hidden) { root = null; paint(); } });
  ext.on("theme", () => { if (S.mapShown) { const m = ext.getMap(); if (m && m.getLayer(`${SRC}-line`)) m.setPaintProperty(`${SRC}-line`, "line-color", ext.isDark() ? "#f1ebe2" : "#2d2925"); } });
  ext.on("panel-close", id => { if (id === "budget") clearMap(); });

  async function open(args) {
    panelApi = ext.panel("budget", { titleKey: "budget.title", icon: "◔" });
    panelApi.el.classList.add("bg-panel");
    bind();
    if (args && args.run_id) S.runId = String(args.run_id);
    panelApi.show();
    paint();
    if (!S.runs.length) {
      panelApi.busy(true);
      try { await loadRuns(); } catch (e) { err(e); }
      finally { panelApi.busy(false); }
      await loadCurve();
    } else if (!S.data || (args && args.run_id)) await loadCurve();
  }

  ext.register({
    id: "budget", icon: "◔", titleKey: "budget.title", subtitleKey: "budget.subtitle",
    keywords: ["bütçe", "budget", "maliyet", "cost", "getiri", "returns", "marjinal", "marginal", "kazanç", "benefit", "duyarlılık", "sensitivity"],
    open
  });
})();
