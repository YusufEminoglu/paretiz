/* PARETİZ ext module: evidence — Kanıt Gezgini / Evidence Explorer.
 *
 * Read-only view of how every published run was produced and checked: the ten §7
 * gates per run (titles and failure messages quoted from each contract), the
 * lineage input files → input sets → runs → assembled runs → platform tools,
 * a per-run card (code revision, environment, settings, runtime, determinism,
 * re-evaluations, quality against the exact reference, HV by generation) and an
 * integrity re-hash of the published files. Nothing is re-run or re-labelled.
 * Backend: /api/v1/ext/evidence/* (api/extensions/evidence.py, engine/ext_evidence.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/evidence";
  const TABS = ["matrix", "lineage", "card"];

  ext.strings({
    tr: {
      "ev.title": "Kanıt Gezgini",
      "ev.subtitle": "Yayımlanmış her koşunun nasıl üretildiği ve denetlendiği: kapılar, köken, koşu kartı, bütünlük",
      "ev.tabs": "Kanıt Gezgini sekmeleri",
      "ev.tab.matrix": "Kapı matrisi",
      "ev.tab.lineage": "Köken",
      "ev.tab.card": "Koşu kartı",
      "ev.intro": "Bu görünüm yalnız yayımlanmış koşu sözleşmelerini ve yayın manifestini okur. Kapı başlıkları ve iletileri sözleşmeden olduğu gibi aktarılır; raporlanmamış bir kapı geçti sayılmaz.",
      "ev.loading": "Sözleşmeler okunuyor…",
      "ev.kind": "Koşu türü",
      "ev.kind.all": "Tümü",
      "ev.kind.assembled": "Birleşik",
      "ev.kind.base": "Temel",
      "ev.kind.sensitivity": "Duyarlılık",
      "ev.kind.validation": "Doğrulama",
      "ev.kind.pilot": "Pilot",
      "ev.kind.other": "Diğer",
      "ev.superseded": "Yerine yenisi gelen koşuları göster",
      "ev.sup": "yerine yenisi var",
      "ev.regated": "yeniden kapılandı → {run}",
      "ev.regated_short": "yeniden kapılandı",
      "ev.st.pass": "geçti",
      "ev.st.fail": "geçmedi",
      "ev.st.na": "raporlanmamış",
      "ev.col.run": "Koşu",
      "ev.col.ready": "Nihai",
      "ev.ready.yes": "nihai",
      "ev.ready.no": "nihai değil",
      "ev.ready.claimed": "Sözleşme beyanı: {v}",
      "ev.ready.effective": "Platform kararı: {v}",
      "ev.yes": "evet",
      "ev.no": "hayır",
      "ev.n_rows": "{n} koşu",
      "ev.tally": "Geçen / geçmeyen / raporlanmamış",
      "ev.legend": "Kapılar",
      "ev.fails.title": "Geçmeyen kapıların iletileri (sözleşmeden aynen)",
      "ev.fails.count": "{n} koşu",
      "ev.fails.none": "Bu süzgeçte geçmeyen kapı yok.",
      "ev.csv": "Matrisi CSV indir",
      "ev.open_card": "Kartı aç",
      "ev.lin.note": "Soldan sağa: girdi dosyaları (SHA-256'nın ilk 8 hanesi) → girdi kümesi → temel, duyarlılık ve doğrulama koşuları → birleşik koşular → bu koşu türlerini okuyan platform araçları. Her koşu türü bir köşeli ayraçla toplanır; araç sütunu araçların kaynak kodundan çıkarılır. Kesikli çizgi yeniden kapılandırmayı gösterir; eski ve yerine yenisi gelen koşular yalnız kutu işaretliyken görünür. ✓ nihai koşu.",
      "ev.lin.col0": "Girdi dosyaları",
      "ev.lin.col1": "Girdi kümesi",
      "ev.lin.col2": "Koşular",
      "ev.lin.col3": "Birleşik",
      "ev.lin.col4": "Araçlar",
      "ev.lin.val": "doğrulama {g} · {n} koşu",
      "ev.card.pick": "Koşu",
      "ev.card.none": "Bir koşu seçin.",
      "ev.sec.gates": "Kapılar",
      "ev.sec.ready": "Nihai sonuç kararı",
      "ev.sec.code": "Kod sürümü",
      "ev.sec.env": "Ortam",
      "ev.sec.settings": "NSGA-II ayarları",
      "ev.sec.seeds": "Tohumlar",
      "ev.sec.runtime": "Çalışma süresi ve değerlendirici",
      "ev.sec.det": "Belirlenimcilik",
      "ev.sec.mip": "MIP eşdeğerliği",
      "ev.sec.d3": "D3 / Ek K yeniden değerlendirme",
      "ev.sec.valek": "Doğrulama (Ek K)",
      "ev.sec.bl": "Bina düzeyi yeniden değerlendirme",
      "ev.sec.qve": "Kesin referansa göre kalite",
      "ev.sec.front": "Birleşik cephe",
      "ev.sec.inputs": "Girdiler",
      "ev.sec.files": "Yayımlanmış dosyalar ve bütünlük",
      "ev.sec.hv": "Kuşaklara göre hiperhacim",
      "ev.sec.lineage": "Köken",
      "ev.wall": "Duvar saati süresi",
      "ev.seconds": "{v} sn ({h} sa)",
      "ev.packages": "Paketler",
      "ev.seed": "Tohum",
      "ev.status": "Durum",
      "ev.evals": "Değerlendirme",
      "ev.secs": "Süre (sn)",
      "ev.feas": "Uygun oran",
      "ev.archive": "Arşiv",
      "ev.hv.src.published_csv": "Kaynak: yayımlanmış hv_by_generation.csv",
      "ev.hv.src.base_run_published_csv": "Kaynak: temel koşunun yayımlanmış hv_by_generation.csv dosyası ({run})",
      "ev.hv.src.contract_hv_curve": "Kaynak: sözleşmedeki tohum başına hv_curve",
      "ev.hv.none": "Bu koşu için kuşak başına hiperhacim kaydı yok (Veri yok).",
      "ev.hv.axis": "Kuşak",
      "ev.verify": "Bütünlük denetimi yap",
      "ev.verify.ok": "Tüm dosyalar manifestle eşleşiyor ({n} dosya).",
      "ev.verify.bad": "{m} / {n} dosya eşleşmiyor ya da yok.",
      "ev.verify.file": "Dosya",
      "ev.verify.unverifiable": "Doğrulanamaz (manifestte sha256 yok)",
      "ev.verify.exp": "Manifest",
      "ev.verify.act": "Hesaplanan",
      "ev.verify.res": "Sonuç",
      "ev.verify.match": "eşleşiyor",
      "ev.verify.mismatch": "eşleşmiyor",
      "ev.verify.missing": "dosya yok",
      "ev.base_run": "Temel koşu",
      "ev.sens_runs": "Duyarlılık koşuları",
      "ev.val_runs": "Doğrulama koşuları",
      "ev.kv.more": "{n} alan daha",
      "ev.reasons": "Gerekçeler",
      "ev.extra": "Ek bilgi",
      "ev.load_error": "Sözleşme okunamadı ({e}).",
      "ev.qve.k": "K",
      "ev.qve.obj": "Amaçlar",
      "ev.qve.hv": "HV oranı",
      "ev.qve.igd": "IGD+",
      "ev.qve.eps": "ε (toplamsal)",
      "ev.qve.median": "HV oranı medyanı {v} ({n} doğrulama koşusu)"
    },
    en: {
      "ev.title": "Evidence Explorer",
      "ev.subtitle": "How every published run was produced and checked: gates, lineage, run card, integrity",
      "ev.tabs": "Evidence Explorer tabs",
      "ev.tab.matrix": "Gates matrix",
      "ev.tab.lineage": "Lineage",
      "ev.tab.card": "Run card",
      "ev.intro": "This view reads only the published run contracts and the publish manifest. Gate titles and messages are quoted from the contract as they are; a gate that is not reported is never counted as passed.",
      "ev.loading": "Reading contracts…",
      "ev.kind": "Run kind",
      "ev.kind.all": "All",
      "ev.kind.assembled": "Assembled",
      "ev.kind.base": "Base",
      "ev.kind.sensitivity": "Sensitivity",
      "ev.kind.validation": "Validation",
      "ev.kind.pilot": "Pilot",
      "ev.kind.other": "Other",
      "ev.superseded": "Show superseded runs",
      "ev.sup": "superseded",
      "ev.regated": "re-gated → {run}",
      "ev.regated_short": "re-gated",
      "ev.st.pass": "passed",
      "ev.st.fail": "failed",
      "ev.st.na": "not reported",
      "ev.col.run": "Run",
      "ev.col.ready": "Final",
      "ev.ready.yes": "final",
      "ev.ready.no": "not final",
      "ev.ready.claimed": "Contract claim: {v}",
      "ev.ready.effective": "Platform decision: {v}",
      "ev.yes": "yes",
      "ev.no": "no",
      "ev.n_rows": "{n} runs",
      "ev.tally": "Passed / failed / not reported",
      "ev.legend": "Gates",
      "ev.fails.title": "Messages of failed gates (verbatim from the contract)",
      "ev.fails.count": "{n} runs",
      "ev.fails.none": "No failed gate under this filter.",
      "ev.csv": "Download matrix CSV",
      "ev.open_card": "Open card",
      "ev.lin.note": "Left to right: input files (first 8 characters of the SHA-256) → input set → base, sensitivity and validation runs → assembled runs → platform tools that read these run kinds. Each run kind is gathered by a bracket; the tools column is derived from the tools' source code. A dashed line marks re-gating; older and superseded runs appear only when the box is ticked. ✓ final run.",
      "ev.lin.col0": "Input files",
      "ev.lin.col1": "Input set",
      "ev.lin.col2": "Runs",
      "ev.lin.col3": "Assembled",
      "ev.lin.col4": "Tools",
      "ev.lin.val": "validation {g} · {n} runs",
      "ev.card.pick": "Run",
      "ev.card.none": "Choose a run.",
      "ev.sec.gates": "Gates",
      "ev.sec.ready": "Final-result decision",
      "ev.sec.code": "Code revision",
      "ev.sec.env": "Environment",
      "ev.sec.settings": "NSGA-II settings",
      "ev.sec.seeds": "Seeds",
      "ev.sec.runtime": "Runtime and evaluator",
      "ev.sec.det": "Determinism",
      "ev.sec.mip": "MIP equivalence",
      "ev.sec.d3": "D3 / Ek K re-evaluation",
      "ev.sec.valek": "Validation (Ek K)",
      "ev.sec.bl": "Building-level re-evaluation",
      "ev.sec.qve": "Quality against the exact reference",
      "ev.sec.front": "Merged front",
      "ev.sec.inputs": "Inputs",
      "ev.sec.files": "Published files and integrity",
      "ev.sec.hv": "Hypervolume by generation",
      "ev.sec.lineage": "Lineage",
      "ev.wall": "Wall-clock time",
      "ev.seconds": "{v} s ({h} h)",
      "ev.packages": "Packages",
      "ev.seed": "Seed",
      "ev.status": "Status",
      "ev.evals": "Evaluations",
      "ev.secs": "Time (s)",
      "ev.feas": "Feasible rate",
      "ev.archive": "Archive",
      "ev.hv.src.published_csv": "Source: published hv_by_generation.csv",
      "ev.hv.src.base_run_published_csv": "Source: the base run's published hv_by_generation.csv ({run})",
      "ev.hv.src.contract_hv_curve": "Source: per-seed hv_curve in the contract",
      "ev.hv.none": "No per-generation hypervolume record for this run (No data).",
      "ev.hv.axis": "Generation",
      "ev.verify": "Run integrity check",
      "ev.verify.ok": "All files match the manifest ({n} files).",
      "ev.verify.bad": "{m} of {n} files do not match or are missing.",
      "ev.verify.file": "File",
      "ev.verify.unverifiable": "Not verifiable (no sha256 in manifest)",
      "ev.verify.exp": "Manifest",
      "ev.verify.act": "Computed",
      "ev.verify.res": "Result",
      "ev.verify.match": "match",
      "ev.verify.mismatch": "mismatch",
      "ev.verify.missing": "missing",
      "ev.base_run": "Base run",
      "ev.sens_runs": "Sensitivity runs",
      "ev.val_runs": "Validation runs",
      "ev.kv.more": "{n} more fields",
      "ev.reasons": "Reasons",
      "ev.extra": "Extra",
      "ev.load_error": "Contract could not be read ({e}).",
      "ev.qve.k": "K",
      "ev.qve.obj": "Objectives",
      "ev.qve.hv": "HV ratio",
      "ev.qve.igd": "IGD+",
      "ev.qve.eps": "ε (additive)",
      "ev.qve.median": "Median HV ratio {v} ({n} validation runs)"
    }
  });

  const S = { tab: "matrix", kind: "all", sup: true, matrix: null, lineage: null, linSup: false, runId: null, card: null, hv: null, verify: null, error: null, gates: [] };
  let panelApi = null, bound = false;
  const sel = q => panelApi && panelApi.body.querySelector(q);
  const nd = () => `<span class="ev-nd">${esc(t("ext.no_data"))}</span>`;
  const lang = () => (ext.lang && ext.lang()) || "tr";
  const gateLabel = g => (lang() === "en" ? g.label_en : g.label_tr);
  const yn = v => v === true ? t("ev.yes") : v === false ? t("ev.no") : t("ext.no_data");
  const num = (v, d = 2) => ext.fmt(v, d);
  const shortRun = rid => String(rid || "").replace(/^\d{8}T\d{6}Z_/, "");

  /* ------------------------------------------------------------ data */
  async function loadMatrix() {
    S.error = null; S.matrix = null; paint();
    try {
      const p = new URLSearchParams({ include_superseded: String(S.sup) }); if (S.kind !== "all") p.set("kind", S.kind);
      const res = await ext.api(`${API}/matrix?${p}`);
      S.matrix = res; S.gates = res.gates; panelApi.setProvenance(res.provenance);
      if (!S.runId) { const a = res.rows.find(r => r.kind === "assembled" && r.readiness && r.readiness.research_result_ready); S.runId = a ? a.run_id : (res.rows[0] || {}).run_id; }
    } catch (e) { S.error = e.message; }
    paint();
  }
  async function loadLineage() {
    S.lineage = null; paint();
    try { S.lineage = await ext.api(`${API}/lineage?include_superseded=${S.linSup}`); } catch (e) { S.error = e.message; }
    paint();
  }
  async function loadCard() {
    if (!S.runId) { paint(); return; }
    S.card = null; S.hv = null; S.verify = null; paint();
    const rid = S.runId;
    try {
      const [card, hv] = await Promise.all([ext.api(`${API}/run?run_id=${encodeURIComponent(rid)}`), ext.api(`${API}/hv?run_id=${encodeURIComponent(rid)}`)]);
      if (rid !== S.runId) return;
      S.card = card; S.hv = hv;
    } catch (e) { S.error = e.message; }
    paint();
  }
  async function runVerify() {
    const box = sel(".ev-verify-res"); if (box) box.innerHTML = `<p class="ext-note">${esc(t("ext.loading"))}</p>`;
    try { S.verify = await ext.api(`${API}/verify?run_id=${encodeURIComponent(S.runId)}`); } catch (e) { S.verify = { error: e.message }; }
    paintVerify();
  }

  /* ------------------------------------------------------------ render */
  function shell() {
    const tabs = TABS.map(k => `<button type="button" role="tab" class="ev-tab" data-tab="${k}" aria-selected="${S.tab === k}" tabindex="${S.tab === k ? 0 : -1}">${esc(t(`ev.tab.${k}`))}</button>`).join("");
    return `<div class="ev-root"><div class="ext-tabs ev-tabs" role="tablist" aria-label="${esc(t("ev.tabs"))}">${tabs}</div>
      <p class="ext-note">${esc(t("ev.intro"))}</p><div class="ev-pane" role="tabpanel"></div></div>`;
  }
  function paint() {
    if (!panelApi) return;
    if (!panelApi.body.querySelector(".ev-root")) panelApi.body.innerHTML = shell();
    panelApi.body.querySelectorAll(".ev-tab").forEach(b => { const on = b.dataset.tab === S.tab; b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; });
    const pane = sel(".ev-pane");
    if (window.echarts) pane.querySelectorAll(".ev-chart").forEach(el => { const c = window.echarts.getInstanceByDom(el); if (c) c.dispose(); if (el._extRO) el._extRO.disconnect(); });
    if (S.error) { pane.innerHTML = `<p class="ev-err" role="alert">${esc(t("ext.error", { msg: S.error }))}</p>`; return; }
    if (S.tab === "matrix") pane.innerHTML = matrixHtml();
    else if (S.tab === "lineage") pane.innerHTML = lineageHtml();
    else { pane.innerHTML = cardHtml(); drawHv(); paintVerify(); }
  }

  /* --- gates matrix */
  const ST_ICON = { pass: "✓", fail: "✗", na: "–" };
  function readyBadge(r) {
    const eff = r.readiness ? r.readiness.research_result_ready : null;
    const cls = eff === true ? "ok" : eff === false ? "no" : "nd";
    const tip = [t("ev.ready.claimed", { v: yn(r.research_result_ready_claimed) }), t("ev.ready.effective", { v: yn(eff) })].join(" · ");
    return `<span class="ev-ready ${cls}" title="${esc(tip)}">${esc(eff === true ? t("ev.ready.yes") : eff === false ? t("ev.ready.no") : t("ext.no_data"))}</span>`;
  }
  function matrixHtml() {
    const kinds = ["all", "assembled", "base", "sensitivity", "validation", "pilot", "other"];
    const counts = S.matrix ? S.matrix.kind_counts : {};
    const opts = kinds.map(k => `<option value="${k}"${S.kind === k ? " selected" : ""}>${esc(t(`ev.kind.${k}`))}${k !== "all" && counts[k] !== undefined ? ` (${counts[k]})` : ""}</option>`).join("");
    const top = `<div class="ev-filters"><label class="ext-field">${esc(t("ev.kind"))}<select data-bind="kind">${opts}</select></label>
      <label class="ev-check"><input type="checkbox" data-bind="sup"${S.sup ? " checked" : ""}> <span>${esc(t("ev.superseded"))}</span></label>
      <button type="button" class="ext-btn" data-act="csv">${esc(t("ev.csv"))}</button></div>`;
    if (!S.matrix) return `${top}<p class="ext-note ev-loading">${esc(t("ev.loading"))}</p>`;
    const G = S.matrix.gates;
    const head = `<tr><th scope="col" class="ev-th-run">${esc(t("ev.col.run"))}</th><th scope="col">${esc(t("ev.col.ready"))}</th>${G.map((g, i) => `<th scope="col" class="ev-th-g" title="${esc(gateLabel(g))}">G${i + 1}</th>`).join("")}</tr>`;
    const body = S.matrix.rows.map(r => {
      const tagList = [r.superseded ? `<span class="ev-tag">${esc(t("ev.sup"))}</span>` : "", r.regated_by_run ? `<span class="ev-tag" title="${esc(r.regated_by_run)}">${esc(t("ev.regated_short"))}</span>` : ""].join("");
      const tags = tagList ? `<span class="ev-tags">${tagList}</span>` : "";
      const cells = r.gates.map((g, i) => {
        const tip = [`G${i + 1} · ${gateLabel(G[i])}`, g.title ? `“${g.title}”` : "", t(`ev.st.${g.status}`), ...g.messages].filter(Boolean).join("\n");
        return `<td class="ev-cell ${g.status}" title="${esc(tip)}"><span aria-hidden="true">${ST_ICON[g.status]}</span><span class="ev-vh">${esc(t(`ev.st.${g.status}`))}</span></td>`;
      }).join("");
      return `<tr data-run="${esc(r.run_id)}" tabindex="0"><th scope="row" class="ev-run"><span class="ev-kind k-${esc(r.kind)}">${esc(t(`ev.kind.${r.kind}`))}</span> <span class="ev-rk" title="${esc(r.run_id)}">${esc(shortRun(r.run_id))}</span>${tags}</th><td>${readyBadge(r)}</td>${cells}</tr>`;
    }).join("");
    const tally = S.matrix.tally;
    const foot = `<tr class="ev-tally"><th scope="row" colspan="2">${esc(t("ev.tally"))}</th>${G.map(g => { const x = tally[g.gate_id]; return `<td>${x.pass}/${x.fail}/${x.na}</td>`; }).join("")}</tr>`;
    const legend = `<details class="ev-legend"><summary>${esc(t("ev.legend"))}</summary><ol>${G.map(g => `<li><b>${esc(g.gate_id)}</b> · ${esc(gateLabel(g))}</li>`).join("")}</ol></details>`;
    // failed messages grouped (verbatim)
    const groups = new Map();
    S.matrix.rows.forEach(r => r.gates.forEach((g, i) => { if (g.status !== "fail") return; const key = `G${i + 1}|${g.messages.join(" | ") || "—"}`; if (!groups.has(key)) groups.set(key, { gi: i, msg: g.messages, runs: [] }); groups.get(key).runs.push(r.run_id); }));
    const fails = groups.size ? `<ul class="ev-fails">${[...groups.values()].sort((a, b) => a.gi - b.gi || b.runs.length - a.runs.length).map(x => `<li><span class="ev-fail-g">G${x.gi + 1}</span> <span class="ev-quote">${x.msg.length ? x.msg.map(m => `“${esc(m)}”`).join("<br>") : "—"}</span> <span class="ev-fail-n" title="${esc(x.runs.join("\n"))}">${esc(t("ev.fails.count", { n: x.runs.length }))}</span></li>`).join("")}</ul>` : `<p class="ext-note">${esc(t("ev.fails.none"))}</p>`;
    return `${top}<p class="ev-small">${esc(t("ev.n_rows", { n: S.matrix.rows.length }))}</p>
      <div class="ev-mwrap"><table class="ev-matrix"><thead>${head}</thead><tbody>${body}</tbody><tfoot>${foot}</tfoot></table></div>
      ${legend}<h5>${esc(t("ev.fails.title"))}</h5>${fails}`;
  }

  /* --- lineage SVG */
  const KIND_COLOR = { input_file: "#7a8b99", input_set: "#5b7fb8", base: "#1f9b8e", sensitivity: "#cf9836", validation: "#9a6fb0", assembled: "#14756a", tool: "#c96e52", pilot: "#3c8dad", other: "#7a8b99" };
  function lineageHtml() {
    const top = `<div class="ev-filters"><label class="ev-check"><input type="checkbox" data-bind="linsup"${S.linSup ? " checked" : ""}> <span>${esc(t("ev.superseded"))}</span></label></div>
      <p class="ext-note">${esc(t("ev.lin.note"))}</p>`;
    if (!S.lineage) return `${top}<p class="ext-note ev-loading">${esc(t("ev.loading"))}</p>`;
    return `${top}<div class="ev-svgwrap">${lineageSvg(S.lineage)}</div>`;
  }
  function lineageSvg(L) {
    const colX = [8, 186, 318, 560, 770], colW = [168, 118, 222, 190, 102], rowH = 19, top = 30, W = 880;
    const byCol = [[], [], [], [], []];
    const order = { base: 0, sensitivity: 1, validation: 2, other: 3, assembled: 0 };
    L.nodes.forEach(n => byCol[n.col].push(n));
    byCol.forEach((arr, c) => arr.sort((a, b) => (c === 2 ? ((order[a.kind] ?? 9) - (order[b.kind] ?? 9)) || String(a.mode).localeCompare(String(b.mode)) : 0) || String(a.label).localeCompare(String(b.label))));
    const maxN = Math.max(...byCol.map(a => a.length));
    const H = top + maxN * rowH + 10;
    const pos = {};
    byCol.forEach((arr, c) => { const off = top + (maxN - arr.length) * rowH / 2; arr.forEach((n, i) => { pos[n.id] = { x: colX[c], y: off + i * rowH, w: colW[c] }; }); });
    const dark = ext.isDark();
    const ink = dark ? "#ece6da" : "#2b2622", line = dark ? "rgba(236,230,218,.28)" : "rgba(43,38,34,.22)", bg = dark ? "#2a2622" : "#fffdf9";
    // Tools: one edge per (run-kind group → tool), drawn from a bracket that spans the group's nodes.
    const groups = {};
    L.nodes.forEach(n => { if ((n.col === 2 || n.col === 3) && !n.superseded && n.kind) { const g = groups[n.kind] || (groups[n.kind] = { col: n.col, y0: Infinity, y1: -Infinity }); const p = pos[n.id]; g.y0 = Math.min(g.y0, p.y); g.y1 = Math.max(g.y1, p.y + 15); } });
    const KIND_ORDER = ["assembled", "base", "sensitivity", "validation"];
    let brackets = "";
    Object.entries(groups).forEach(([k, g]) => {
      const bx = colX[g.col] + colW[g.col] + 5 + (g.col === 2 ? KIND_ORDER.indexOf(k) * 3 : 0); g.x = bx; g.mid = (g.y0 + g.y1) / 2;
      brackets += `<path d="M${bx - 3},${g.y0 + 2} H${bx} V${g.y1 - 2} H${bx - 3}" fill="none" stroke="${KIND_COLOR[k] || line}" stroke-width="1.3"/>`;
    });
    const toolEdges = [];
    Object.entries(L.consumers || {}).forEach(([k, tools]) => {
      const g = groups[k]; if (!g) return;
      tools.forEach(tool => { const b = pos[`tool:${tool}`]; if (!b) return; const x1 = g.x, y1 = g.mid, x2 = b.x, y2 = b.y + 7, mx = (x1 + x2) / 2 + 20;
        toolEdges.push(`<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" stroke="${KIND_COLOR[k] || line}" stroke-opacity="0.55" stroke-width="1.1"/>`); });
    });
    const edges = L.edges.filter(e => e.kind !== "reads").map(e => {
      const a = pos[e.from], b = pos[e.to]; if (!a || !b) return "";
      const x1 = a.x + a.w, y1 = a.y + 7, x2 = b.x, y2 = b.y + 7, mx = (x1 + x2) / 2;
      return `<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" fill="none" stroke="${e.kind === "regated" ? KIND_COLOR.assembled : line}" stroke-width="${e.kind === "regated" ? 1.6 : 1}"${e.kind === "regated" ? ' stroke-dasharray="4 3"' : ""}/>`;
    }).join("");
    const label = n => {
      if (n.kind === "validation") return t("ev.lin.val", { g: n.group, n: (n.run_ids || []).length });
      if (n.run_id) return shortRun(n.run_id);
      return n.label;
    };
    const nodes = L.nodes.map(n => {
      const p = pos[n.id]; const col = KIND_COLOR[n.kind] || KIND_COLOR.other;
      const txt = label(n); const max = Math.floor((p.w - 12) / 5.9); const shown = txt.length > max ? `${txt.slice(0, max - 1)}…` : txt;
      const ready = n.ready === true ? " ✓" : "";
      const tip = [n.run_id || n.label, n.sha256 ? `sha256 ${n.sha256}` : "", n.files ? Object.entries(n.files).map(([k, v]) => `${k} · ${String(v).slice(0, 12)}`).join("\n") : "", n.run_ids ? n.run_ids.join("\n") : ""].filter(Boolean).join("\n");
      return `<g class="ev-node${n.run_id ? " ev-click" : ""}"${n.run_id ? ` data-run="${esc(n.run_id)}" tabindex="0" role="button"` : ""} opacity="${n.superseded ? 0.5 : 1}"><title>${esc(tip)}</title>
        <rect x="${p.x}" y="${p.y}" width="${p.w}" height="15" rx="4" fill="${bg}" stroke="${col}" stroke-width="1.3"/>
        <rect x="${p.x}" y="${p.y}" width="4" height="15" rx="2" fill="${col}"/>
        <text x="${p.x + 8}" y="${p.y + 11}" font-size="9" fill="${ink}" font-family="JetBrains Mono, ui-monospace, monospace">${esc(shown)}${ready}</text></g>`;
    }).join("");
    const heads = [0, 1, 2, 3, 4].map(c => `<text x="${colX[c]}" y="14" font-size="10.5" font-weight="700" fill="${ink}" font-family="DM Sans, system-ui, sans-serif">${esc(t(`ev.lin.col${c}`))}</text>`).join("");
    return `<svg class="ev-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMinYMin meet" role="img" aria-label="${esc(t("ev.tab.lineage"))}" xmlns="http://www.w3.org/2000/svg">${heads}${edges}${toolEdges.join("")}${brackets}${nodes}</svg>`;
  }

  /* --- run card */
  function kv(obj, depth = 0) {
    if (obj === null || obj === undefined) return nd();
    if (typeof obj === "boolean") return `<span class="ev-bool ${obj ? "ok" : "no"}">${esc(yn(obj))}</span>`;
    if (typeof obj === "number") return `<span class="ev-num">${esc(Number.isInteger(obj) ? obj.toLocaleString(P.locale()) : num(obj, 6))}</span>`;
    if (typeof obj !== "object") return `<span class="ev-str">${esc(String(obj))}</span>`;
    if (Array.isArray(obj)) {
      if (!obj.length) return nd();
      if (obj.every(v => v === null || typeof v !== "object")) { const shown = obj.slice(0, 12).map(v => v === null ? t("ext.no_data") : String(v)).join(", "); return `<span class="ev-str">${esc(shown)}${obj.length > 12 ? ` … (${obj.length})` : ""}</span>`; }
      return obj.slice(0, 8).map(v => `<div class="ev-sub">${kv(v, depth + 1)}</div>`).join("") + (obj.length > 8 ? `<p class="ev-small">${esc(t("ev.kv.more", { n: obj.length - 8 }))}</p>` : "");
    }
    const keys = Object.keys(obj); if (!keys.length) return nd();
    if (depth > 3) return `<span class="ev-str">${esc(JSON.stringify(obj).slice(0, 200))}</span>`;
    return `<dl class="ev-kv">${keys.map(k => `<dt>${esc(k)}</dt><dd>${kv(obj[k], depth + 1)}</dd>`).join("")}</dl>`;
  }
  function reasons(r) {
    const items = r.reason_items || [];
    if (!items.length) return r.reasons || [];
    return items.map(it => { if (it.key) { const s = t(it.key, it.params || {}); return s === it.key ? (it.text || it.key) : s; } return it.text || ""; }).filter(Boolean);
  }
  function section(key, html, open = false) { return `<details class="ev-sec"${open ? " open" : ""}><summary>${esc(t(key))}</summary><div class="ev-sec-body">${html}</div></details>`; }
  function runPicker() {
    const rows = S.matrix ? S.matrix.rows : [];
    const opts = rows.map(r => `<option value="${esc(r.run_id)}"${r.run_id === S.runId ? " selected" : ""}>${esc(t(`ev.kind.${r.kind}`))} · ${esc(shortRun(r.run_id))}${r.superseded ? ` · ${esc(t("ev.sup"))}` : ""}</option>`).join("");
    return `<label class="ext-field ev-pick">${esc(t("ev.card.pick"))}<select data-bind="run">${opts || `<option value="${esc(S.runId || "")}">${esc(S.runId || "")}</option>`}</select></label>`;
  }
  function runLink(rid) { return rid ? `<button type="button" class="ev-link" data-run="${esc(rid)}">${esc(shortRun(rid))}</button>` : nd(); }
  function cardHtml() {
    const pick = runPicker();
    if (!S.runId) return `${pick}<p class="ext-note">${esc(t("ev.card.none"))}</p>`;
    if (!S.card) return `${pick}<p class="ext-note ev-loading">${esc(t("ev.loading"))}</p>`;
    const c = S.card;
    if (c.load_error) return `${pick}<p class="ev-err">${esc(t("ev.load_error", { e: c.load_error }))}</p>`;
    const G = S.gates.length ? S.gates : c.gates;
    const gates = `<ol class="ev-glist">${c.gates.map((g, i) => `<li class="${g.status}"><span class="ev-gst">${ST_ICON[g.status]} ${esc(t(`ev.st.${g.status}`))}</span> <b>G${i + 1}</b> ${esc(gateLabel(G[i] || g))}
      ${g.title ? `<div class="ev-small">${esc(g.gate_id)} · “${esc(g.title)}”</div>` : `<div class="ev-small">${esc(g.gate_id)}</div>`}
      ${g.messages.length ? `<ul class="ev-msgs">${g.messages.map(m => `<li class="ev-quote">“${esc(m)}”</li>`).join("")}</ul>` : ""}
      ${g.extra && Object.keys(g.extra).length ? `<div class="ev-small">${esc(t("ev.extra"))}: ${esc(JSON.stringify(g.extra))}</div>` : ""}</li>`).join("")}</ol>`;
    const r = c.readiness || {};
    const ready = `<p>${readyBadge(c)} ${esc(t("ev.ready.claimed", { v: yn(c.research_result_ready_claimed) }))} · ${esc(t("ev.ready.effective", { v: yn(r.research_result_ready) }))}</p>
      ${reasons(r).length ? `<p class="ev-small">${esc(t("ev.reasons"))}:</p><ul class="ev-msgs">${reasons(r).map(x => `<li class="ev-quote">${esc(x)}</li>`).join("")}</ul>` : ""}
      ${c.superseded ? `<p class="ev-tag">${esc(t("ev.sup"))}</p>` : ""}${c.regated_by_run ? `<p class="ev-small">${esc(t("ev.regated", { run: "" }))}${runLink(c.regated_by_run)}</p>` : ""}`;
    const env = { ...c.environment }; const pk = env.packages || {}; delete env.packages;
    const envHtml = kv(env) + (Object.keys(pk).length ? `<p class="ev-small"><b>${esc(t("ev.packages"))}</b></p><div class="ev-pk">${Object.entries(pk).map(([k, v]) => `<span>${esc(k)} ${esc(v)}</span>`).join("")}</div>` : "");
    const seeds = c.seeds && c.seeds.length ? `<div class="ext-table-wrap"><table class="ext-table ev-tbl"><thead><tr><th>${esc(t("ev.seed"))}</th><th>${esc(t("ev.status"))}</th><th>${esc(t("ev.evals"))}</th><th>${esc(t("ev.secs"))}</th><th>${esc(t("ev.feas"))}</th><th>${esc(t("ev.archive"))}</th></tr></thead><tbody>${c.seeds.map(s => `<tr><td>${esc(s.seed ?? "")}</td><td>${esc(s.status ?? t("ext.no_data"))}</td><td>${esc(num(s.n_evaluations, 0))}</td><td>${esc(num(s.seconds, 0))}</td><td>${esc(num(s.feasibility_rate, 3))}</td><td>${esc(num(s.archive_size, 0))}</td></tr>`).join("")}</tbody></table></div>` : kv(c.seed_list);
    const ws = c.wall_seconds;
    const runtime = `<p><b>${esc(t("ev.wall"))}:</b> ${ws === null || ws === undefined ? nd() : esc(t("ev.seconds", { v: num(ws, 0), h: num(ws / 3600, 2) }))}</p>${kv(c.evaluator_stats)}`;
    const q = c.quality_vs_exact;
    let qve = nd();
    if (q) {
      const rows = q.validation_runs || [];
      const hv = rows.map(x => x.hv_ratio).filter(v => v !== null && v !== undefined).sort((a, b) => a - b);
      const med = hv.length ? (hv.length % 2 ? hv[(hv.length - 1) / 2] : (hv[hv.length / 2 - 1] + hv[hv.length / 2]) / 2) : null;
      qve = (q.merged ? kv(q.merged) : "") + (rows.length ? `<p class="ev-small">${esc(t("ev.qve.median", { v: num(med, 4), n: rows.length }))}</p><div class="ext-table-wrap"><table class="ext-table ev-tbl"><thead><tr><th>${esc(t("ev.col.run"))}</th><th>${esc(t("ev.qve.k"))}</th><th>${esc(t("ev.qve.obj"))}</th><th>${esc(t("ev.qve.hv"))}</th><th>${esc(t("ev.qve.igd"))}</th><th>${esc(t("ev.qve.eps"))}</th></tr></thead><tbody>${rows.map(x => `<tr><td>${runLink(x.run_id)}</td><td>${esc(x.K ?? "")}</td><td>${esc(x.objectives ?? "")}</td><td>${esc(num(x.hv_ratio, 4))}</td><td>${esc(num(x.igd_plus, 4))}</td><td>${esc(num(x.additive_epsilon, 4))}</td></tr>`).join("")}</tbody></table></div>` : "");
    }
    const inputs = `<dl class="ev-kv"><dt>adapter</dt><dd>${esc(c.inputs.adapter ?? t("ext.no_data"))}</dd><dt>input_set</dt><dd class="ev-hash">${esc(c.inputs.input_set ?? t("ext.no_data"))}</dd>${Object.entries(c.inputs.files || {}).map(([k, v]) => `<dt>${esc(k)}</dt><dd class="ev-hash" title="${esc(v)}">${esc(String(v).slice(0, 16))}…</dd>`).join("")}</dl>`;
    const lin = `<dl class="ev-kv"><dt>${esc(t("ev.base_run"))}</dt><dd>${runLink(c.base_run_id)}</dd>
      <dt>${esc(t("ev.sens_runs"))}</dt><dd>${(c.sensitivity_runs || []).length ? c.sensitivity_runs.map(s => `<div>${esc(s.factor)} · ${esc(s.scenario || "")} ${runLink(s.run_id)}</div>`).join("") : nd()}</dd>
      <dt>${esc(t("ev.val_runs"))}</dt><dd>${(c.validation_runs || []).length ? esc(String(c.validation_runs.length)) : nd()}</dd>
      ${c.regated_from ? `<dt>regated_from</dt><dd>${runLink(c.regated_from)} ${esc(c.regated_by || "")}</dd>` : ""}</dl>`;
    const files = `<div class="ev-files">${kv(c.published_files)}</div><button type="button" class="ext-btn primary" data-act="verify">${esc(t("ev.verify"))}</button><div class="ev-verify-res" aria-live="polite"></div>`;
    const hv = `<p class="ev-small ev-hvsrc"></p><div class="ev-chart" id="evHv" role="img" aria-label="${esc(t("ev.sec.hv"))}"></div>`;
    return `${pick}
      <div class="ev-cardhead"><h4 title="${esc(c.run_id)}">${esc(shortRun(c.run_id))}</h4><span class="ev-kind k-${esc(c.kind)}">${esc(t(`ev.kind.${c.kind}`))}</span>
        <span class="ev-small">${esc(c.schema || "")} · ${esc(c.published_at || "")}</span></div>
      ${section("ev.sec.ready", ready, true)}${section("ev.sec.gates", gates, c.gates.some(g => g.status !== "pass"))}${section("ev.sec.code", kv(c.code_revision))}${section("ev.sec.env", envHtml)}
      ${section("ev.sec.settings", kv(c.settings))}${section("ev.sec.seeds", seeds)}${section("ev.sec.runtime", runtime)}
      ${section("ev.sec.det", kv(c.determinism))}${section("ev.sec.mip", kv(c.mip_equivalence))}${section("ev.sec.d3", kv({ d3_reevaluation: c.d3_reevaluation, ekK_reevaluation: c.ekK_reevaluation }))}
      ${section("ev.sec.valek", kv(c.validation_ekK))}${section("ev.sec.bl", kv(c.building_level_reevaluation))}${section("ev.sec.qve", qve)}
      ${section("ev.sec.front", kv(c.merged_front))}${section("ev.sec.inputs", inputs)}${section("ev.sec.lineage", lin)}
      ${section("ev.sec.hv", hv, true)}${section("ev.sec.files", files, true)}`;
  }
  function drawHv() {
    const box = sel("#evHv"), src = sel(".ev-hvsrc"); if (!box || !S.hv) return;
    const h = S.hv;
    if (!h.series || !h.series.length) { box.innerHTML = `<p class="ext-note">${esc(t("ev.hv.none"))}</p>`; box.classList.add("empty"); if (src) src.textContent = ""; return; }
    if (src) src.textContent = t(`ev.hv.src.${h.source}`, { run: shortRun(h.base_run_id) }) + (h.path ? ` · ${h.path}` : "");
    ext.chart(box, th => ({
      grid: { left: 52, right: 12, top: 30, bottom: 34 },
      legend: { type: "scroll", top: 0, textStyle: { color: th.muted, fontSize: 10 }, itemWidth: 12, itemHeight: 6 },
      tooltip: { trigger: "axis", confine: true, valueFormatter: v => num(v, 4) },
      xAxis: { type: "value", name: t("ev.hv.axis"), nameLocation: "middle", nameGap: 22, nameTextStyle: { color: th.muted, fontSize: 10.5 }, minInterval: 1, axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { show: false } },
      yAxis: { type: "value", scale: true, axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { lineStyle: { color: th.grid } } },
      series: h.series.map(s => ({ name: String(s.seed), type: "line", showSymbol: false, lineStyle: { width: 1.4 }, data: s.generation.map((g, i) => [g, s.hv[i]]) }))
    }));
  }
  function paintVerify() {
    const box = sel(".ev-verify-res"); if (!box || !S.verify) return;
    const v = S.verify;
    if (v.error) { box.innerHTML = `<p class="ev-err">${esc(v.error)}</p>`; return; }
    const rows = v.rows.map(r => `<tr class="${r.ok ? "ok" : "no"}"><td class="ev-path">${esc(r.path)}</td><td class="ev-hash" title="${esc(r.expected_sha256 || "")}">${r.expected_sha256 ? esc(String(r.expected_sha256).slice(0, 12)) : nd()}</td><td class="ev-hash" title="${esc(r.actual_sha256 || "")}">${r.actual_sha256 ? esc(r.actual_sha256.slice(0, 12)) : nd()}</td><td>${esc(r.ok ? t("ev.verify.match") : r.verifiable === false ? t("ev.verify.unverifiable") : r.exists ? t("ev.verify.mismatch") : t("ev.verify.missing"))}</td></tr>`).join("");
    box.innerHTML = `<p class="ev-status ${v.ok ? "ok" : "no"}">${esc(v.ok ? t("ev.verify.ok", { n: v.n_files }) : t("ev.verify.bad", { m: v.n_mismatch, n: v.n_files }))}</p>
      <div class="ext-table-wrap"><table class="ext-table ev-tbl"><thead><tr><th>${esc(t("ev.verify.file"))}</th><th>${esc(t("ev.verify.exp"))}</th><th>${esc(t("ev.verify.act"))}</th><th>${esc(t("ev.verify.res"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  /* ------------------------------------------------------------ events */
  function openCard(rid) { S.runId = rid; S.tab = "card"; paint(); loadCard(); }
  function switchTab(tab) {
    S.tab = tab; paint();
    if (tab === "lineage" && !S.lineage) loadLineage();
    if (tab === "card" && S.runId && (!S.card || S.card.run_id !== S.runId)) loadCard();
  }
  function bind() {
    if (bound) return; bound = true;
    const body = panelApi.body;
    body.addEventListener("click", ev => {
      const tab = ev.target.closest(".ev-tab"); if (tab) { switchTab(tab.dataset.tab); return; }
      const act = ev.target.closest("[data-act]");
      if (act && act.dataset.act === "csv") {
        const p = new URLSearchParams({ include_superseded: String(S.sup) }); if (S.kind !== "all") p.set("kind", S.kind);
        const a = document.createElement("a"); a.href = `${API}/matrix.csv?${p}`; a.download = ""; document.body.appendChild(a); a.click(); setTimeout(() => a.remove(), 200); return;
      }
      if (act && act.dataset.act === "verify") { runVerify(); return; }
      const run = ev.target.closest("[data-run]"); if (run && !ev.target.closest("select")) openCard(run.dataset.run);
    });
    body.addEventListener("keydown", ev => {
      const tab = ev.target.closest && ev.target.closest(".ev-tab");
      if (tab && ["ArrowLeft", "ArrowRight"].includes(ev.key)) { const i = TABS.indexOf(tab.dataset.tab); const nxt = TABS[(i + (ev.key === "ArrowRight" ? 1 : TABS.length - 1)) % TABS.length]; switchTab(nxt); sel(`.ev-tab[data-tab="${nxt}"]`).focus(); return; }
      const run = ev.target.closest && ev.target.closest("[data-run]");
      if (run && (ev.key === "Enter" || ev.key === " ") && run.tagName !== "BUTTON") { ev.preventDefault(); openCard(run.dataset.run); }
    });
    body.addEventListener("change", ev => {
      const b = ev.target.dataset && ev.target.dataset.bind;
      if (b === "kind") { S.kind = ev.target.value; loadMatrix(); }
      else if (b === "sup") { S.sup = ev.target.checked; loadMatrix(); }
      else if (b === "linsup") { S.linSup = ev.target.checked; loadLineage(); }
      else if (b === "run") { S.runId = ev.target.value; loadCard(); }
    });
  }

  ext.on("lang", () => { if (panelApi && !panelApi.el.hidden) { panelApi.body.innerHTML = ""; paint(); } });
  ext.on("theme", () => { if (panelApi && !panelApi.el.hidden && S.tab === "lineage") paint(); });

  async function open(args) {
    panelApi = ext.panel("evidence", { titleKey: "ev.title", icon: "▤", wide: true });
    panelApi.el.classList.add("ev-panel");
    bind();
    if (args && args.run_id) { S.runId = String(args.run_id); S.tab = "card"; }
    panelApi.show();
    paint();
    if (!S.matrix) await loadMatrix();
    if (S.tab === "card") loadCard();
  }

  ext.register({
    id: "evidence", icon: "▤", titleKey: "ev.title", subtitleKey: "ev.subtitle",
    keywords: ["kanıt", "evidence", "kapı", "gate", "jüri", "jury", "köken", "lineage", "bütünlük", "integrity", "sha256", "manifest", "determinism"],
    open
  });
})();
