/* PARETİZ ext module: feasible — Uygulanabilirlik / Implementability.
 *
 * Evidence reading of a published portfolio: audit class, ownership evidence,
 * implementation instrument, scenario flags and cost-proxy components of the
 * selected candidates, compared with the whole Pareto front of the same run.
 * The class is an evidence summary ("inceleme gerektirir"), never a verdict;
 * the contract's own constraint audit is shown as reported.
 * Backend: /api/v1/ext/feasible/* (api/extensions/feasible.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/feasible";
  const SRC = "ext-feasible-pts";
  const CLASS_COLORS = { review: "#c96e52", process: "#d49a2a", verify: "#5b7fb8", public: "#1f9b8e" };
  const CLASSES = ["review", "process", "verify", "public"];
  const METRICS = ["n_candidates", "cost_total", "share_n_process_ownership", "share_cost_acquisition", "share_area_acquisition",
    "share_n_public_evidence", "share_n_review", "share_n_flagged", "share_n_plan_amendment"];

  ext.strings({
    tr: {
      "fz.title": "Uygulanabilirlik",
      "fz.subtitle": "Portföyün mülkiyet, denetim, uygulama aracı ve maliyet kanıtı",
      "fz.run": "Yayımlanmış koşu",
      "fz.run_final": "nihai",
      "fz.run_not_final": "nihai değil",
      "fz.solution": "Çözüm",
      "fz.interventions": "{n} müdahale",
      "fz.pick": "Bir çözüm seçin.",
      "fz.event_unknown": "{id} bu koşunun çözümleri arasında yok; görünüm değişmedi.",
      "fz.event_other_run": "{id} başka bir koşudan ({run}); koşu değiştirildi.",
      "fz.tab.summary": "Özet",
      "fz.tab.front": "Cephe ile",
      "fz.tab.risk": "İnceleme listesi",
      "fz.tab.district": "İlçe",
      "fz.cls.review": "İnceleme gerektirir",
      "fz.cls.process": "Arazi edinimi veya plan/imar süreci",
      "fz.cls.verify": "Tescil doğrulanmalı",
      "fz.cls.public": "Kamu mülkiyeti kanıtı",
      "fz.cls.veri_yok": "Veri yok",
      "fz.cls_note": "Sınıf bir kanıt özetidir, aday hakkında hüküm vermez. Kural sırası: inceleme → arazi/plan süreci → tescil → kamu kanıtı.",
      "fz.k.n": "Aday",
      "fz.k.cost": "Maliyet vekili (RCU)",
      "fz.k.acq": "Edinim bileşeninin maliyet payı",
      "fz.k.area_acq": "Edinim olası alan payı",
      "fz.k.audit": "Koşunun kısıt denetimi",
      "fz.audit_pass": "geçti (sözleşme)",
      "fz.audit_fail": "geçmedi (sözleşme)",
      "fz.cost_note": "Maliyet vekili göreli birimdir (kalibre edilmemiş): q = q_dev + c_acq·q_acq + c_clear·q_clear; c_acq = {acq}, c_clear = {clear} koşunun maliyet modelinden.",
      "fz.by.class": "Kanıt sınıfı",
      "fz.by.ownership": "Mülkiyet kanıtı",
      "fz.by.audit": "Denetim sınıfı",
      "fz.by.instrument": "Uygulama aracı",
      "fz.by.flag": "Senaryo bayrağı",
      "fz.col.value": "Değer",
      "fz.col.n": "Aday",
      "fz.col.share_n": "Aday payı",
      "fz.col.share_cost": "Maliyet payı",
      "fz.no_flag": "bayrak yok",
      "fz.flag_multi": "Bir aday birden fazla bayrak taşıyabilir; paylar toplamı %100'ü aşabilir.",
      "fz.m.n_candidates": "Aday sayısı",
      "fz.m.cost_total": "Maliyet vekili (RCU)",
      "fz.m.share_n_process_ownership": "Edinim olası / karma mülkiyetli aday payı",
      "fz.m.share_cost_acquisition": "Edinim bileşeninin maliyet payı",
      "fz.m.share_area_acquisition": "Edinim olası alan payı",
      "fz.m.share_n_public_evidence": "Kamu mülkiyeti kanıtlı aday payı",
      "fz.m.share_n_review": "Koşullu inceleme / veri yetersiz aday payı",
      "fz.m.share_n_flagged": "Senaryo bayraklı aday payı",
      "fz.m.share_n_plan_amendment": "Plan değişikliği gereken aday payı",
      "fz.f.this": "Bu portföy",
      "fz.f.median": "Cephe medyanı",
      "fz.f.range": "Cephe %10–%90",
      "fz.f.pos": "Cephe ≤ bu",
      "fz.f.note": "Aynı koşunun {n} Pareto çözümü üzerinden betimleyici karşılaştırma; sıralama ya da öneri değildir.",
      "fz.f.sentence": "Bu portföyde {metric} {v}; cephe medyanı {m}.",
      "fz.r.note": "Arazi edinimi, plan/imar süreci, tescil doğrulaması ya da inceleme gerektiren adaylar (önce inceleme, sonra maliyet). {n} aday.",
      "fz.r.none": "Bu portföyde inceleme listesine giren aday yok.",
      "fz.r.id": "Aday",
      "fz.r.class": "Sınıf",
      "fz.r.reasons": "Gerekçe",
      "fz.r.ilce": "İlçe",
      "fz.r.cost": "Maliyet",
      "fz.d.ilce": "İlçe",
      "fz.d.acq": "Edinim maliyet payı",
      "fz.d.share": "Portföy maliyet payı",
      "fz.dl_xlsx": "Excel indir",
      "fz.click_hint": "Haritada bir adaya tıklayın.",
      "fz.card.kind": "Tür",
      "fz.missing_ids": "Aday tablosunda bulunmayan {n} kimlik ayrıca sayıldı.",
      "fz.src.result_contract": "koşu sözleşmesi",
      "fz.src.tf_candidates": "aday tablosu"
    },
    en: {
      "fz.title": "Implementability",
      "fz.subtitle": "Ownership, audit, instrument and cost evidence of a portfolio",
      "fz.run": "Published run",
      "fz.run_final": "final",
      "fz.run_not_final": "not final",
      "fz.solution": "Solution",
      "fz.interventions": "{n} interventions",
      "fz.pick": "Choose a solution.",
      "fz.event_unknown": "{id} is not among this run's solutions; the view is unchanged.",
      "fz.event_other_run": "{id} is from another run ({run}); the run was switched.",
      "fz.tab.summary": "Summary",
      "fz.tab.front": "Against the front",
      "fz.tab.risk": "Review list",
      "fz.tab.district": "District",
      "fz.cls.review": "Needs review",
      "fz.cls.process": "Land acquisition or plan/zoning process",
      "fz.cls.verify": "Title to be verified",
      "fz.cls.public": "Public-ownership evidence",
      "fz.cls.veri_yok": "No data",
      "fz.cls_note": "The class summarises evidence; it is not a verdict on feasibility. Rule order: review → land/plan process → title check → public evidence.",
      "fz.k.n": "Candidates",
      "fz.k.cost": "Cost proxy (RCU)",
      "fz.k.acq": "Acquisition component share of cost",
      "fz.k.area_acq": "Area share where acquisition is likely",
      "fz.k.audit": "Run constraint audit",
      "fz.audit_pass": "passed (contract)",
      "fz.audit_fail": "not passed (contract)",
      "fz.cost_note": "The cost proxy is a relative, uncalibrated unit: q = q_dev + c_acq·q_acq + c_clear·q_clear; c_acq = {acq}, c_clear = {clear} from the run's cost model.",
      "fz.by.class": "Evidence class",
      "fz.by.ownership": "Ownership evidence",
      "fz.by.audit": "Audit class",
      "fz.by.instrument": "Implementation instrument",
      "fz.by.flag": "Scenario flag",
      "fz.col.value": "Value",
      "fz.col.n": "Candidates",
      "fz.col.share_n": "Share of candidates",
      "fz.col.share_cost": "Share of cost",
      "fz.no_flag": "no flag",
      "fz.flag_multi": "A candidate can carry several flags; shares can add up to more than 100%.",
      "fz.m.n_candidates": "Number of candidates",
      "fz.m.cost_total": "Cost proxy (RCU)",
      "fz.m.share_n_process_ownership": "Share of candidates with likely acquisition / mixed ownership",
      "fz.m.share_cost_acquisition": "Acquisition component share of cost",
      "fz.m.share_area_acquisition": "Area share where acquisition is likely",
      "fz.m.share_n_public_evidence": "Share of candidates with public-ownership evidence",
      "fz.m.share_n_review": "Share of candidates under conditional review / insufficient data",
      "fz.m.share_n_flagged": "Share of candidates with a scenario flag",
      "fz.m.share_n_plan_amendment": "Share of candidates needing a plan amendment",
      "fz.f.this": "This portfolio",
      "fz.f.median": "Front median",
      "fz.f.range": "Front 10–90%",
      "fz.f.pos": "Front ≤ this",
      "fz.f.note": "Descriptive comparison across the run's {n} Pareto solutions; no ranking or recommendation.",
      "fz.f.sentence": "In this portfolio, {metric} is {v}; the front median is {m}.",
      "fz.r.note": "Candidates that need land acquisition, a plan/zoning process, a title check or a review (review first, then cost). {n} candidates.",
      "fz.r.none": "No candidate of this portfolio is on the review list.",
      "fz.r.id": "Candidate",
      "fz.r.class": "Class",
      "fz.r.reasons": "Reasons",
      "fz.r.ilce": "District",
      "fz.r.cost": "Cost",
      "fz.d.ilce": "District",
      "fz.d.acq": "Acquisition cost share",
      "fz.d.share": "Share of portfolio cost",
      "fz.dl_xlsx": "Download Excel",
      "fz.click_hint": "Click a candidate on the map.",
      "fz.card.kind": "Type",
      "fz.missing_ids": "{n} ids missing from the candidate table were counted separately.",
      "fz.src.result_contract": "run contract",
      "fz.src.tf_candidates": "candidate table"
    }
  });

  const S = { ready: false, error: null, runs: [], runId: "", sols: null, solId: "", tab: "summary", res: null, busy: false, msg: null, card: null };
  let panelApi = null, bound = false, mapBound = false, seq = 0;

  /* ---------------- helpers ---------------- */
  const num = v => (v === null || v === undefined || !Number.isFinite(+v)) ? null : +v;
  const nd = () => `<span class="fz-nd">${esc(t("ext.no_data"))}</span>`;
  const f0 = v => num(v) === null ? nd() : esc(ext.fmt(v, 0));
  const pctText = v => { const x = ext.fmt(v * 100, 1); return ext.lang() === "en" ? `${x}%` : `%${x}`; };
  const pct = v => num(v) === null ? nd() : esc(pctText(v));
  const isShare = m => m.startsWith("share_");
  const mval = (m, v) => num(v) === null ? nd() : (isShare(m) ? pct(v) : f0(v));
  const isOpen = () => panelApi && !panelApi.el.hidden;
  const opt = (value, label, sel) => `<option value="${esc(value)}"${sel ? " selected" : ""}>${esc(label)}</option>`;
  const clsName = c => t(`fz.cls.${c || "veri_yok"}`);
  function valueName(dim, v) {
    if (v === null || v === undefined || v === "veri_yok") return t("ext.no_data");
    if (dim === "class") return clsName(v);
    if (dim === "ownership") return t(`own.${v}`, { fallback: v });
    if (dim === "audit") return t(`audit.${v}`, { fallback: v });
    if (dim === "instrument") return t(`instr.${v}`, { fallback: v });
    if (dim === "flag") return flagName(v);
    return String(v);
  }
  function flagName(v) {
    const m = /^coastal_band_(\d+)$/.exec(String(v));
    return m ? t("flag.coastal_band", { band: m[1] }) : t(`flag.${v}`, { fallback: v });
  }
  function reasonName(r) {
    const [kind, value] = String(r).split(":");
    if (kind === "audit") return t(`audit.${value}`, { fallback: value });
    if (kind === "own") return value === "missing" ? t("ext.no_data") : t(`own.${value}`, { fallback: value });
    if (kind === "instr") return t(`instr.${value}`, { fallback: value });
    if (kind === "flag") return flagName(value);
    return t("ext.no_data");
  }

  /* ---------------- data ---------------- */
  async function init() {
    S.error = null; render();
    try {
      const st = await ext.api(`${API}/status`);
      S.runs = st.runs || [];
      if (!S.runId || !S.runs.some(r => r.run_id === S.runId)) S.runId = S.runs.length ? S.runs[0].run_id : "";
      S.ready = true; panelApi && panelApi.setProvenance(st.provenance);
      render();
      if (S.runId) await loadSolutions();
    } catch (e) { S.error = e.message; render(); }
  }
  async function loadSolutions(preferId) {
    const my = ++seq;
    S.sols = null; S.res = null; S.card = null; render();
    try {
      const sols = await ext.api(`${API}/solutions?run_id=${encodeURIComponent(S.runId)}`);
      if (my !== seq) return;
      S.sols = sols;
      const ids = sols.solutions.map(s => s.solution_id);
      if (preferId && ids.includes(preferId)) S.solId = preferId;
      else if (!ids.includes(S.solId)) S.solId = (sols.solutions.find(s => s.n_selected > 0) || sols.solutions[0] || {}).solution_id || "";
      render();
      if (S.solId) await loadPortfolio();
    } catch (e) { if (my === seq) { S.error = e.message; render(); } }
  }
  async function loadPortfolio() {
    const my = ++seq, run = S.runId, sol = S.solId;
    S.busy = true; S.card = null; panelApi && panelApi.busy(true); render();
    try {
      const res = await ext.api(`${API}/portfolio?run_id=${encodeURIComponent(run)}&solution_id=${encodeURIComponent(sol)}`);
      if (my !== seq || run !== S.runId || sol !== S.solId) return;
      S.res = res; S.error = null; panelApi && panelApi.setProvenance(res.provenance);
    } catch (e) { if (my === seq) { S.error = e.message; S.res = null; } }
    finally { if (my === seq) { S.busy = false; panelApi && panelApi.busy(false); render(); drawMap(); } }
  }

  /* ---------------- map ---------------- */
  function bindMap(m) {
    if (mapBound) return; mapBound = true;
    m.on("click", SRC, e => {
      if (ext.isDrawing() || !isOpen()) return;
      const f = e.features && e.features[0]; if (!f) return;
      S.card = String(f.properties.candidate_id || ""); S.tab = "summary"; render(); drawMap();
    });
    m.on("mouseenter", SRC, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = "pointer"; });
    m.on("mouseleave", SRC, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = ""; });
  }
  function drawMap() {
    if (!isOpen()) return;
    ext.whenMap(m => {
      if (!isOpen()) return;
      const fc = S.res ? S.res.map : { type: "FeatureCollection", features: [] };
      ext.setGeoJSON(SRC, fc);
      ext.addLayerOnce({ id: SRC, type: "circle", source: SRC, paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 4, 14, 8],
        "circle-color": ["match", ["get", "impl_class"], "review", CLASS_COLORS.review, "process", CLASS_COLORS.process,
          "verify", CLASS_COLORS.verify, "public", CLASS_COLORS.public, "#9a9389"],
        "circle-stroke-color": ext.isDark() ? "#171513" : "#ffffff", "circle-stroke-width": 1.4 } });
      ext.addLayerOnce({ id: `${SRC}-sel`, type: "circle", source: SRC, filter: ["==", ["get", "candidate_id"], ""], paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 8, 14, 13], "circle-color": "rgba(0,0,0,0)",
        "circle-stroke-color": ext.isDark() ? "#f2efe8" : "#2d2925", "circle-stroke-width": 2.2 } });
      if (m.getLayer(`${SRC}-sel`)) m.setFilter(`${SRC}-sel`, ["==", ["get", "candidate_id"], S.card || ""]);
      bindMap(m);
    });
  }
  function clearMap() { ext.removeByPrefix(SRC); }

  /* ---------------- render ---------------- */
  function render() {
    if (!panelApi) return;
    const body = panelApi.body;
    if (!S.ready) {
      body.innerHTML = S.error ? `<p class="fz-err" role="alert">${esc(t("ext.error", { msg: S.error }))}</p>` : `<p class="fz-loading">${esc(t("ext.loading"))}</p>`;
      return;
    }
    const runs = S.runs.map(r => opt(r.run_id, `${r.title || r.run_id} · ${String(r.run_id).slice(-8)} · ${r.research_result_ready ? t("fz.run_final") : t("fz.run_not_final")}`, r.run_id === S.runId)).join("");
    const sols = S.sols ? S.sols.solutions.map(s => {
      const o = s.objectives || {}; const parts = Object.keys(o).map(k => `${k} ${num(o[k]) === null ? t("ext.no_data") : ext.fmt(o[k], 0)}`);
      return opt(s.solution_id, `${s.solution_id} · ${t("fz.interventions", { n: s.n_selected })} · ${parts.join(" · ")}`, s.solution_id === S.solId);
    }).join("") : opt("", t("ext.loading"), true);
    body.innerHTML = `<div class="fz-root">
      <div class="fz-top">
        <label class="ext-field">${esc(t("fz.run"))}<select data-bind="run">${runs}</select></label>
        <label class="ext-field">${esc(t("fz.solution"))}<select data-bind="sol"${S.sols ? "" : " disabled"}>${sols}</select></label>
      </div>
      ${S.msg ? `<p class="fz-warn" role="status">${esc(S.msg)}</p>` : ""}
      ${S.error ? `<p class="fz-err" role="alert">${esc(t("ext.error", { msg: S.error }))}</p>` : ""}
      ${S.res ? kpis() : (S.busy ? `<p class="fz-loading">${esc(t("ext.loading"))}</p>` : "")}
      <div class="ext-tabs" role="tablist">${["summary", "front", "risk", "district"].map(k => `<button type="button" role="tab" data-tab="${k}" aria-selected="${S.tab === k}">${esc(t(`fz.tab.${k}`))}</button>`).join("")}</div>
      <div class="fz-pane" role="tabpanel">${S.res ? pane() : ""}</div>
    </div>`;
    drawCharts();
  }
  function kpis() {
    const r = S.res, tt = r.totals, ok = r.constraint_audit.passed;
    return `<div class="ext-kpis fz-kpis">
        <div class="ext-kpi"><b>${f0(tt.n_candidates)}</b><span>${esc(t("fz.k.n"))}</span></div>
        <div class="ext-kpi"><b>${f0(tt.cost_total)}</b><span>${esc(t("fz.k.cost"))}</span></div>
        <div class="ext-kpi"><b>${pct(tt.share_cost_acquisition)}</b><span>${esc(t("fz.k.acq"))}</span></div>
        <div class="ext-kpi"><b>${pct(tt.share_area_acquisition)}</b><span>${esc(t("fz.k.area_acq"))}</span></div>
        <div class="ext-kpi"><b class="fz-audit ${ok ? "ok" : "no"}">${esc(t(ok ? "fz.audit_pass" : "fz.audit_fail"))}</b><span>${esc(t("fz.k.audit"))}</span></div>
      </div>
      <div class="fz-classbar" role="img" aria-label="${esc(t("fz.by.class"))}">${CLASSES.map(c => {
        const row = r.by_class.find(x => x.value === c); const s = row ? row.share_n : 0;
        return s > 0 ? `<span style="flex:${s};background:${CLASS_COLORS[c]}" title="${esc(clsName(c))}: ${esc(pctText(s))}"></span>` : "";
      }).join("")}</div>
      <div class="ext-legend fz-legend">${CLASSES.map(c => `<span><i style="background:${CLASS_COLORS[c]}"></i>${esc(clsName(c))}</span>`).join("")}</div>
      ${tt.candidate_ids_missing && tt.candidate_ids_missing.length ? `<p class="ext-note">${esc(t("fz.missing_ids", { n: tt.candidate_ids_missing.length }))}</p>` : ""}`;
  }
  function pane() {
    if (S.tab === "front") return paneFront();
    if (S.tab === "risk") return paneRisk();
    if (S.tab === "district") return paneDistrict();
    return paneSummary();
  }
  function table(dim, rows, extraNote) {
    const body = rows.map(r => `<tr><td>${esc(valueName(dim, r.value))}</td><td class="num">${f0(r.n)}</td><td class="num">${pct(r.share_n)}</td><td class="num">${pct(r.share_cost)}</td></tr>`).join("");
    return `<h5>${esc(t(`fz.by.${dim}`))}</h5><div class="ext-table-wrap"><table class="ext-table"><thead><tr><th>${esc(t("fz.col.value"))}</th><th>${esc(t("fz.col.n"))}</th><th>${esc(t("fz.col.share_n"))}</th><th>${esc(t("fz.col.share_cost"))}</th></tr></thead><tbody>${body}</tbody></table></div>${extraNote ? `<p class="ext-note">${esc(extraNote)}</p>` : ""}`;
  }
  function paneSummary() {
    const r = S.res, cm = r.cost_model;
    const flags = r.by_flag.filter(x => x.value !== "veri_yok");
    return `${card()}<p class="ext-note">${esc(t("fz.click_hint"))} ${esc(t("fz.cls_note"))}</p>
      ${table("class", r.by_class)}
      ${table("ownership", r.by_ownership)}
      ${table("audit", r.by_audit)}
      ${table("instrument", r.by_instrument)}
      ${flags.length ? table("flag", flags, t("fz.flag_multi")) : `<h5>${esc(t("fz.by.flag"))}</h5><p class="ext-note">${esc(t("fz.no_flag"))}</p>`}
      <p class="ext-note">${esc(t("fz.cost_note", { acq: ext.fmt(cm.c_acq, 2), clear: ext.fmt(cm.c_clear, 2) }))}</p>`;
  }
  function card() {
    if (!S.card || !S.res) return "";
    const it = S.res.items.find(i => i.candidate_id === S.card); if (!it) return "";
    const src = it.instrument_source ? ` (${t(`fz.src.${it.instrument_source}`)})` : "";
    return `<div class="fz-card" aria-live="polite"><h4>${esc(it.candidate_id)} <small>${esc(it.ilce_ad || ext.districtName(it.ilce_key || ""))}</small></h4>
      <dl class="fz-dl">
        <dt>${esc(t("fz.r.class"))}</dt><dd><span class="fz-cls" style="--c:${CLASS_COLORS[it.impl_class] || "#9a9389"}">${esc(clsName(it.impl_class))}</span></dd>
        <dt>${esc(t("fz.card.kind"))}</dt><dd>${esc(it.kind || t("ext.no_data"))}</dd>
        <dt>${esc(t("fz.by.audit"))}</dt><dd>${esc(valueName("audit", it.audit_class))}</dd>
        <dt>${esc(t("fz.by.ownership"))}</dt><dd>${esc(valueName("ownership", it.ownership_class))} · ${pct(it.acquisition_area_share)}</dd>
        <dt>${esc(t("fz.by.instrument"))}</dt><dd>${esc(valueName("instrument", it.implementation_instrument) + src)}</dd>
        <dt>${esc(t("fz.by.flag"))}</dt><dd>${esc(it.flags.length ? it.flags.map(flagName).join(", ") : t("fz.no_flag"))}</dd>
        <dt>${esc(t("fz.r.cost"))}</dt><dd>${f0(it.cost_total)}</dd>
      </dl></div>`;
  }
  function paneFront() {
    const fc = S.res.front_comparison;
    const rows = METRICS.map(m => { const c = fc[m] || {};
      return `<tr><td>${esc(t(`fz.m.${m}`))}</td><td class="num">${mval(m, c.value)}</td><td class="num">${mval(m, c.front_median)}</td>
        <td class="num">${mval(m, c.front_p10)} – ${mval(m, c.front_p90)}</td><td class="num">${pct(c.share_at_or_below)}</td></tr>`; }).join("");
    const a = fc.share_n_process_ownership || {};
    const sentence = num(a.value) !== null && num(a.front_median) !== null
      ? `<p class="fz-sentence">${esc(t("fz.f.sentence", { metric: t("fz.m.share_n_process_ownership").toLocaleLowerCase(ext.lang() === "en" ? "en" : "tr-TR"), v: pctText(a.value), m: pctText(a.front_median) }))}</p>` : "";
    return `${sentence}<div class="ext-chart fz-chart" data-slot="front" role="img" aria-label="${esc(t("fz.tab.front"))}"></div>
      <div class="ext-table-wrap"><table class="ext-table"><thead><tr><th></th><th>${esc(t("fz.f.this"))}</th><th>${esc(t("fz.f.median"))}</th><th>${esc(t("fz.f.range"))}</th><th>${esc(t("fz.f.pos"))}</th></tr></thead><tbody>${rows}</tbody></table></div>
      <p class="ext-note">${esc(t("fz.f.note", { n: ext.fmt(S.res.front_solutions, 0) }))}</p>`;
  }
  function paneRisk() {
    const list = S.res.risk_list;
    const dl = `<div class="fz-dl-row"><button type="button" class="ext-btn" data-act="csv">${esc(t("ext.download_csv"))}</button>
      <button type="button" class="ext-btn" data-act="xlsx">${esc(t("fz.dl_xlsx"))}</button></div>`;
    if (!list.length) return `<p class="ext-note">${esc(t("fz.r.none"))}</p>${dl}`;
    const rows = list.slice(0, 400).map(i => `<tr data-cid="${esc(i.candidate_id)}"><td>${esc(i.candidate_id)}</td>
      <td><span class="fz-cls" style="--c:${CLASS_COLORS[i.impl_class] || "#9a9389"}">${esc(clsName(i.impl_class))}</span></td>
      <td class="fz-reasons">${esc((i.reasons || []).map(reasonName).join(" · "))}</td><td>${esc(i.ilce_ad || ext.districtName(i.ilce_key || ""))}</td>
      <td class="num">${f0(i.cost_total)}</td></tr>`).join("");
    return `<p class="ext-note">${esc(t("fz.r.note", { n: list.length }))}</p>${dl}
      <div class="ext-table-wrap fz-risk"><table class="ext-table"><thead><tr><th>${esc(t("fz.r.id"))}</th><th>${esc(t("fz.r.class"))}</th><th>${esc(t("fz.r.reasons"))}</th><th>${esc(t("fz.r.ilce"))}</th><th>${esc(t("fz.r.cost"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  function paneDistrict() {
    const rows = S.res.districts.map(d => `<tr><td>${esc(d.ilce_key ? (d.ilce_ad || ext.districtName(d.ilce_key)) : t("ext.no_data"))}</td><td class="num">${f0(d.n)}</td>
      ${CLASSES.map(c => `<td class="num">${f0(d[`n_${c}`])}</td>`).join("")}<td class="num">${pct(d.share_cost_acquisition)}</td><td class="num">${pct(d.share_cost_of_portfolio)}</td></tr>`).join("");
    return `<div class="ext-table-wrap"><table class="ext-table"><thead><tr><th>${esc(t("fz.d.ilce"))}</th><th>${esc(t("fz.col.n"))}</th>
      ${CLASSES.map(c => `<th title="${esc(clsName(c))}"><i class="fz-dot" style="background:${CLASS_COLORS[c]}"></i>${esc(clsName(c).split(" ")[0])}</th>`).join("")}
      <th>${esc(t("fz.d.acq"))}</th><th>${esc(t("fz.d.share"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  function drawCharts() {
    if (!panelApi || !S.res) return;
    const el = panelApi.body.querySelector('[data-slot="front"]'); if (!el) return;
    const ms = METRICS.filter(isShare), fc = S.res.front_comparison;
    ext.chart(el, th => ({
      grid: { left: 8, right: 16, top: 26, bottom: 8, containLabel: true },
      legend: { top: 0, textStyle: { color: th.text, fontSize: 11 }, data: [t("fz.f.range"), t("fz.f.median"), t("fz.f.this")] },
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: v => Array.isArray(v) ? v.map(pctText).join(" – ") : (v === null || v === undefined ? t("ext.no_data") : pctText(v)) },
      xAxis: { type: "value", min: 0, axisLabel: { color: th.muted, formatter: v => pctText(v) }, splitLine: { lineStyle: { color: th.grid } } },
      yAxis: { type: "category", inverse: true, data: ms.map(m => t(`fz.m.${m}`)), axisLabel: { color: th.text, width: 150, overflow: "break", fontSize: 10.5 } },
      series: [
        { name: t("fz.f.range"), type: "bar", stack: "r", data: ms.map(m => num(fc[m].front_p10)), itemStyle: { color: "transparent" }, silent: true, barWidth: 10, tooltip: { show: false } },
        { name: t("fz.f.range"), type: "bar", stack: "r", data: ms.map(m => (num(fc[m].front_p90) !== null && num(fc[m].front_p10) !== null) ? fc[m].front_p90 - fc[m].front_p10 : null), itemStyle: { color: th.grid.replace(/0\.\d+\)/, "0.35)") }, barWidth: 10 },
        { name: t("fz.f.median"), type: "scatter", symbol: "rect", symbolSize: [3, 16], data: ms.map(m => num(fc[m].front_median)), itemStyle: { color: th.muted } },
        { name: t("fz.f.this"), type: "scatter", symbolSize: 11, data: ms.map(m => num(fc[m].value)), itemStyle: { color: th.palette[1] } }
      ]
    }));
  }

  /* ---------------- downloads ---------------- */
  async function download(kind) {
    try {
      const res = await fetch(`${API}/risk.${kind}?run_id=${encodeURIComponent(S.runId)}&solution_id=${encodeURIComponent(S.solId)}`);
      if (!res.ok) throw new Error(res.statusText);
      ext.download(`inceleme_listesi_${S.solId}.${kind}`, await res.blob());
    } catch (e) { ext.toast(t("ext.error", { msg: e.message })); }
  }

  /* ---------------- events ---------------- */
  function bind() {
    if (bound) return; bound = true;
    const root = panelApi.body;
    root.addEventListener("change", ev => {
      const b = ev.target.dataset && ev.target.dataset.bind; if (!b) return;
      S.msg = null;
      if (b === "run") { S.runId = ev.target.value; S.solId = ""; loadSolutions(); }
      if (b === "sol") { S.solId = ev.target.value; loadPortfolio(); }
    });
    root.addEventListener("click", ev => {
      const row = ev.target.closest("tr[data-cid]");
      if (row) { S.card = row.dataset.cid; S.tab = "summary"; render(); drawMap(); return; }
      const el = ev.target.closest("button"); if (!el) return;
      if (el.dataset.tab) { S.tab = el.dataset.tab; render(); return; }
      if (el.dataset.act === "csv") download("csv");
      if (el.dataset.act === "xlsx") download("xlsx");
    });
  }
  ext.on("portfolio", d => {
    if (!d || !d.solution_id || !S.ready) return;
    const id = String(d.solution_id), run = d.run_id ? String(d.run_id) : S.runId;
    if (run !== S.runId) {
      if (!S.runs.some(r => r.run_id === run)) return;
      S.runId = run; S.msg = t("fz.event_other_run", { id, run }); loadSolutions(id); return;
    }
    if (S.sols && !S.sols.solutions.some(s => s.solution_id === id)) { S.msg = t("fz.event_unknown", { id }); render(); return; }
    if (id !== S.solId) { S.solId = id; S.msg = null; loadPortfolio(); }
  });
  ext.on("lang", () => { if (panelApi && S.ready) render(); });
  ext.on("theme", () => { if (isOpen()) { clearMap(); drawMap(); } });
  ext.on("panel-close", id => { if (id === "feasible") clearMap(); });
  ext.on("panel-open", id => { if (id === "feasible" && S.res) drawMap(); });

  function open() {
    panelApi = ext.panel("feasible", { titleKey: "fz.title", wide: true, icon: "▦" });
    panelApi.el.classList.add("fz-panel");
    bind();
    panelApi.show();
    if (!S.ready) init(); else { render(); drawMap(); }
  }

  ext.register({
    id: "feasible", icon: "▦", titleKey: "fz.title", subtitleKey: "fz.subtitle",
    keywords: ["uygulanabilirlik", "implementability", "mülkiyet", "ownership", "kamulaştırma", "acquisition", "denetim", "audit", "inceleme", "review"],
    open
  });
})();
