/* PARETİZ ext module: sheets — Müdahale Föyleri / Intervention Sheets.
 *
 * Builds one A4 project sheet per intervention of a published portfolio (filled from
 * ext.on("portfolio")) or of a typed candidate list (≤ 60), as a polled job with
 * progress, and previews one sheet as an image. Nothing is ranked or recommended.
 * Backend: /api/v1/ext/sheets/* (api/extensions/sheets.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/sheets";
  const ID = "sheets";
  const MAX_TYPED = 60;

  ext.strings({
    tr: {
      "sheets.title": "Müdahale Föyleri",
      "sheets.subtitle": "Her müdahale için bir sayfalık proje föyü (PDF)",
      "sheets.intro": "Bir portföyün ya da girdiğiniz aday listesinin her müdahalesi için bir A4 föy hazırlar: yakın çevre haritası, 400/800 m nüfusu, tek başına ekleme etkisi, cephelerdeki seçim payı, gölge özeti ve uygulanabilirlik alanları. Föyler betimleyicidir; adaylar sıralanmaz.",
      "sheets.source": "Kaynak",
      "sheets.src.portfolio": "Portföy",
      "sheets.src.typed": "Aday listesi",
      "sheets.run": "Koşu",
      "sheets.runs_loading": "Koşular yükleniyor…",
      "sheets.solution": "Çözüm",
      "sheets.solution_ph": "ör. S0007",
      "sheets.portfolio_hint": "Karar Odası ya da Pareto gezgininde seçilen portföy buraya kendiliğinden gelir.",
      "sheets.typed": "Aday kimlikleri (virgül ya da satırla; en çok {n})",
      "sheets.typed_ph": "CRE00297, UPG00012",
      "sheets.lang": "Föy dili",
      "sheets.checking": "Denetleniyor…",
      "sheets.resolved": "{n} föy · {c} oluştur, {u} iyileştir",
      "sheets.resolved_other": ", {o} diğer",
      "sheets.too_many": "En çok {n} aday girilebilir.",
      "sheets.build": "Föyleri oluştur",
      "sheets.building": "Hazırlanıyor… {d} / {n}",
      "sheets.queued": "Sırada…",
      "sheets.done": "{n} föy hazır ({s} sn).",
      "sheets.failed_some": " Kurulamayan föy: {list}.",
      "sheets.download": "PDF indir",
      "sheets.preview": "Ön izleme",
      "sheets.preview_pick": "Aday",
      "sheets.preview_btn": "Föyü göster",
      "sheets.preview_alt": "{id} föyünün ön izlemesi",
      "sheets.preview_loading": "Föy çiziliyor…",
      "sheets.claim": "Keşifsel ve yayımlanmış kanıt derlemesi; tez sonucu yalnız paretiz_core koşusudur. Maliyet bağıl vekildir.",
      "sheets.other_run": "Portföy farklı bir koşudan geldi; koşu seçimi güncellendi."
    },
    en: {
      "sheets.title": "Intervention Sheets",
      "sheets.subtitle": "One-page project sheet for each intervention (PDF)",
      "sheets.intro": "Prepares one A4 sheet for each intervention of a portfolio or of a candidate list you enter: site map, population within 400/800 m, added-alone effect, selection share on the fronts, shade summary and implementability fields. The sheets are descriptive; candidates are not ranked.",
      "sheets.source": "Source",
      "sheets.src.portfolio": "Portfolio",
      "sheets.src.typed": "Candidate list",
      "sheets.run": "Run",
      "sheets.runs_loading": "Loading runs…",
      "sheets.solution": "Solution",
      "sheets.solution_ph": "e.g. S0007",
      "sheets.portfolio_hint": "A portfolio selected in the Decision Room or the Pareto explorer arrives here automatically.",
      "sheets.typed": "Candidate ids (comma or line separated; up to {n})",
      "sheets.typed_ph": "CRE00297, UPG00012",
      "sheets.lang": "Sheet language",
      "sheets.checking": "Checking…",
      "sheets.resolved": "{n} sheets · {c} create, {u} upgrade",
      "sheets.resolved_other": ", {o} other",
      "sheets.too_many": "At most {n} candidates can be entered.",
      "sheets.build": "Build sheets",
      "sheets.building": "Preparing… {d} / {n}",
      "sheets.queued": "Queued…",
      "sheets.done": "{n} sheets ready ({s} s).",
      "sheets.failed_some": " Sheets that could not be built: {list}.",
      "sheets.download": "Download PDF",
      "sheets.preview": "Preview",
      "sheets.preview_pick": "Candidate",
      "sheets.preview_btn": "Show sheet",
      "sheets.preview_alt": "Preview of the sheet for {id}",
      "sheets.preview_loading": "Drawing the sheet…",
      "sheets.claim": "Exploratory compilation of published evidence; the thesis result is the paretiz_core run only. Cost is a relative proxy.",
      "sheets.other_run": "The portfolio came from another run; the run selection was updated."
    }
  });

  const S = {
    ready: false, src: "portfolio", runs: null, runId: "", solutionId: "", typed: "", docLang: null,
    resolved: null, resolveErr: "", checking: false, job: null, jobErr: "", status: "", previewId: "", previewUrl: "", previewBusy: false
  };
  let panelApi = null, root = null, resolveTimer = 0, resolveSeq = 0, pollTimer = 0;
  const docLang = () => S.docLang || (ext.lang() === "en" ? "en" : "tr");
  const typedIds = () => [...new Set(S.typed.split(/[\s,;]+/).map(x => x.trim()).filter(Boolean))];

  function query() {
    const q = new URLSearchParams();
    if (S.src === "portfolio") { if (S.runId) q.set("run_id", S.runId); if (S.solutionId) q.set("solution_id", S.solutionId); }
    else { q.set("candidates", typedIds().join(",")); if (S.runId) q.set("run_id", S.runId); }
    return q;
  }
  function body() {
    return S.src === "portfolio" ? { run_id: S.runId, solution_id: S.solutionId, lang: docLang() }
      : { candidates: typedIds(), run_id: S.runId || null, lang: docLang() };
  }

  /* ---------- data ---------- */
  async function loadRuns() {
    try {
      const d = await ext.api("/api/v1/final-runs");
      const runs = (d.runs || []).filter(r => !r.load_error);
      runs.sort((a, b) => (!!a.superseded - !!b.superseded) || ((b.run_id || "").includes("assembled") - (a.run_id || "").includes("assembled")));
      S.runs = runs;
      if (!S.runId && runs.length) S.runId = runs[0].run_id;
    } catch (e) { S.runs = []; S.status = t("ext.error", { msg: e.message }); }
    render(); scheduleResolve();
  }
  function scheduleResolve() { clearTimeout(resolveTimer); resolveTimer = setTimeout(resolve, 350); }
  async function resolve() {
    const seq = ++resolveSeq;
    S.resolved = null; S.resolveErr = "";
    if (S.src === "portfolio" && (!S.runId || !S.solutionId)) { paintResolved(); return; }
    if (S.src === "typed") {
      const ids = typedIds();
      if (!ids.length) { paintResolved(); return; }
      if (ids.length > MAX_TYPED) { S.resolveErr = t("sheets.too_many", { n: MAX_TYPED }); paintResolved(); return; }
    }
    S.checking = true; paintResolved();
    try {
      const res = await ext.api(`${API}/resolve?${query()}`);
      if (seq !== resolveSeq) return;
      S.resolved = res;
      if (!res.candidates.some(c => c.candidate_id === S.previewId)) S.previewId = res.candidates.length ? res.candidates[0].candidate_id : "";
      if (panelApi && res.provenance) panelApi.setProvenance(res.provenance);
    } catch (e) {
      if (seq !== resolveSeq) return;
      S.resolveErr = e.message;
    }
    S.checking = false;
    paintResolved();
  }

  async function startJob() {
    if (!S.resolved || S.job && ["queued", "running"].includes(S.job.status)) return;
    S.jobErr = ""; S.status = "";
    try {
      S.job = await ext.api(`${API}/jobs`, { method: "POST", body: body() });
      paintJob(); poll();
    } catch (e) { S.jobErr = e.message; paintJob(); }
  }
  function poll() {
    clearTimeout(pollTimer);
    pollTimer = setTimeout(async () => {
      if (!S.job) return;
      try {
        S.job = await ext.api(`${API}/jobs/${encodeURIComponent(S.job.job_id)}`);
      } catch (e) { S.jobErr = e.message; paintJob(); return; }
      paintJob();
      if (S.job.status === "done") downloadPdf();
      else if (S.job.status !== "error") poll();
    }, 800);
  }
  async function downloadPdf() {
    if (!S.job || !S.job.ready) return;
    try {
      const res = await fetch(`${API}/jobs/${encodeURIComponent(S.job.job_id)}/pdf`);
      if (!res.ok) { let m = res.statusText; try { m = (await res.json()).detail || m; } catch (_) { /* keep */ } throw new Error(m); }
      const blob = await res.blob();
      const mm = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "");
      ext.download(mm ? mm[1] : "paretiz-mudahale-foyleri.pdf", blob);
    } catch (e) { S.jobErr = e.message; paintJob(); }
  }
  async function preview() {
    if (!S.previewId || S.previewBusy) return;
    S.previewBusy = true; paintPreview();
    const q = new URLSearchParams({ candidate_id: S.previewId, lang: docLang() });
    if (S.runId) q.set("run_id", S.runId);
    try {
      const res = await fetch(`${API}/preview.png?${q}`);
      if (!res.ok) { let m = res.statusText; try { m = (await res.json()).detail || m; } catch (_) { /* keep */ } throw new Error(m); }
      const blob = await res.blob();
      if (S.previewUrl) URL.revokeObjectURL(S.previewUrl);
      S.previewUrl = URL.createObjectURL(blob);
    } catch (e) { ext.toast(t("ext.error", { msg: e.message })); }
    S.previewBusy = false; paintPreview();
  }

  /* ---------- render ---------- */
  function runOptions() {
    if (S.runs === null) return `<option value="">${esc(t("sheets.runs_loading"))}</option>`;
    const list = S.runs.slice();
    if (S.runId && !list.some(r => r.run_id === S.runId)) list.unshift({ run_id: S.runId });
    return list.map(r => `<option value="${esc(r.run_id)}"${r.run_id === S.runId ? " selected" : ""}>${esc(r.run_id)}</option>`).join("");
  }
  function render() {
    if (!panelApi) return;
    const lang = docLang();
    panelApi.body.innerHTML = `<div class="sh-root">
      <p class="sh-intro">${esc(t("sheets.intro"))}</p>
      <div class="sh-row" role="group" aria-label="${esc(t("sheets.source"))}"><span class="sh-lbl">${esc(t("sheets.source"))}</span>
        <span class="sh-chips">${["portfolio", "typed"].map(k => `<button type="button" class="sh-chip" data-sh="src" data-v="${k}" aria-pressed="${S.src === k}">${esc(t(`sheets.src.${k}`))}</button>`).join("")}</span></div>
      <label class="sh-field"><span class="sh-lbl">${esc(t("sheets.run"))}</span><select class="sh-input" data-sh="run">${runOptions()}</select></label>
      ${S.src === "portfolio" ? `<label class="sh-field"><span class="sh-lbl">${esc(t("sheets.solution"))}</span>
          <input class="sh-input sh-mono" data-sh="sol" value="${esc(S.solutionId)}" placeholder="${esc(t("sheets.solution_ph"))}" spellcheck="false" autocomplete="off"></label>
        <p class="sh-hint">${esc(t("sheets.portfolio_hint"))}</p>`
        : `<label class="sh-field"><span class="sh-lbl">${esc(t("sheets.typed", { n: MAX_TYPED }))}</span>
          <textarea class="sh-input sh-mono" data-sh="typed" rows="3" placeholder="${esc(t("sheets.typed_ph"))}" spellcheck="false">${esc(S.typed)}</textarea></label>`}
      <p class="sh-resolved" data-role="resolved" aria-live="polite"></p>
      <div class="sh-row" role="group" aria-label="${esc(t("sheets.lang"))}"><span class="sh-lbl">${esc(t("sheets.lang"))}</span>
        <span class="sh-chips">${["tr", "en"].map(k => `<button type="button" class="sh-chip" data-sh="lang" data-v="${k}" aria-pressed="${lang === k}">${k.toUpperCase()}</button>`).join("")}</span></div>
      <div data-role="job"></div>
      <section class="sh-prev" data-role="preview"></section>
      <p class="sh-claim">${esc(t("sheets.claim"))}</p>
    </div>`;
    root = panelApi.body.querySelector(".sh-root");
    paintResolved(); paintJob(); paintPreview();
  }
  function paintResolved() {
    if (!root) return;
    const el = root.querySelector("[data-role=resolved]");
    if (S.checking) { el.textContent = t("sheets.checking"); el.dataset.st = ""; }
    else if (S.resolveErr) { el.textContent = S.resolveErr; el.dataset.st = "err"; }
    else if (S.resolved) {
      const c = S.resolved.candidates;
      const nc = c.filter(x => x.kind === "create").length, nu = c.filter(x => x.kind === "upgrade").length, no = c.length - nc - nu;
      el.textContent = t("sheets.resolved", { n: S.resolved.n, c: nc, u: nu }) + (no ? t("sheets.resolved_other", { o: no }) : "");
      el.dataset.st = "ok";
    } else { el.textContent = ""; el.dataset.st = ""; }
    paintJob(); paintPreview();
  }
  function paintJob() {
    if (!root) return;
    const el = root.querySelector("[data-role=job]");
    const j = S.job;
    const busy = j && ["queued", "running"].includes(j.status);
    const pctDone = j && j.total ? Math.round(100 * j.done / j.total) : 0;
    let msg = "";
    if (S.jobErr) msg = t("ext.error", { msg: S.jobErr });
    else if (j && j.status === "error") msg = t("ext.error", { msg: j.error || "" });
    else if (j && j.status === "done") msg = t("sheets.done", { n: j.total, s: ext.fmt(j.seconds, 1) }) + ((j.failed || []).length ? t("sheets.failed_some", { list: j.failed.join(", ") }) : "");
    el.innerHTML = `<div class="sh-actions">
        <button type="button" class="ext-btn primary sh-build" data-sh="build" ${!S.resolved || busy ? "disabled" : ""} aria-busy="${!!busy}">${esc(busy ? (j.status === "queued" ? t("sheets.queued") : t("sheets.building", { d: j.done, n: j.total })) : t("sheets.build"))}</button>
        ${j && j.ready ? `<button type="button" class="ext-btn" data-sh="dl">${esc(t("sheets.download"))}</button>` : ""}</div>
      ${busy ? `<div class="sh-bar" role="progressbar" aria-valuemin="0" aria-valuemax="${j.total}" aria-valuenow="${j.done}" aria-label="${esc(t("sheets.building", { d: j.done, n: j.total }))}"><i style="width:${pctDone}%"></i></div>` : ""}
      <p class="sh-status" aria-live="polite">${esc(msg)}</p>`;
  }
  function paintPreview() {
    if (!root) return;
    const el = root.querySelector("[data-role=preview]");
    const c = (S.resolved && S.resolved.candidates) || [];
    if (!c.length) { el.innerHTML = ""; return; }
    el.innerHTML = `<h4>${esc(t("sheets.preview"))}</h4>
      <div class="sh-row"><label class="sh-inline"><span class="sh-lbl">${esc(t("sheets.preview_pick"))}</span>
        <select class="sh-input" data-sh="pick">${c.map(x => `<option value="${esc(x.candidate_id)}"${x.candidate_id === S.previewId ? " selected" : ""}>${esc(x.candidate_id)}</option>`).join("")}</select></label>
        <button type="button" class="ext-btn" data-sh="preview" ${S.previewBusy ? "disabled" : ""}>${esc(S.previewBusy ? t("sheets.preview_loading") : t("sheets.preview_btn"))}</button></div>
      ${S.previewUrl ? `<a class="sh-img" href="${esc(S.previewUrl)}" target="_blank" rel="noopener"><img src="${esc(S.previewUrl)}" alt="${esc(t("sheets.preview_alt", { id: S.previewId }))}"></a>` : ""}`;
  }

  /* ---------- events ---------- */
  function bind() {
    const b = panelApi.body;
    if (b.dataset.bound) return;
    b.dataset.bound = "1";
    b.addEventListener("click", ev => {
      const el = ev.target.closest("[data-sh]");
      if (!el) return;
      const k = el.dataset.sh;
      if (k === "src") { S.src = el.dataset.v; render(); scheduleResolve(); }
      else if (k === "lang") { S.docLang = el.dataset.v; root.querySelectorAll("[data-sh=lang]").forEach(x => x.setAttribute("aria-pressed", String(x.dataset.v === S.docLang))); }
      else if (k === "build") startJob();
      else if (k === "dl") downloadPdf();
      else if (k === "preview") preview();
    });
    b.addEventListener("change", ev => {
      const el = ev.target;
      if (el.dataset.sh === "run") { S.runId = el.value; scheduleResolve(); }
      else if (el.dataset.sh === "pick") { S.previewId = el.value; }
    });
    b.addEventListener("input", ev => {
      const el = ev.target;
      if (el.dataset.sh === "sol") { S.solutionId = el.value.trim(); scheduleResolve(); }
      else if (el.dataset.sh === "typed") { S.typed = el.value; scheduleResolve(); }
    });
  }

  ext.on("portfolio", d => {
    if (!d || !d.solution_id) return;
    const rid = d.run_id ? String(d.run_id) : S.runId;
    if (rid && S.runId && rid !== S.runId && panelApi && !panelApi.el.hidden) ext.toast(t("sheets.other_run"));
    S.src = "portfolio"; S.runId = rid; S.solutionId = String(d.solution_id);
    if (root) { render(); scheduleResolve(); }
  });
  ext.on("lang", () => { if (root) render(); });
  ext.on("panel-close", id => { if (id === ID) clearTimeout(pollTimer); });

  function open() {
    panelApi = ext.panel(ID, { titleKey: "sheets.title", icon: "▧" });
    panelApi.el.classList.add("sheets-panel");
    bind(); render(); panelApi.show();
    if (!S.ready) { S.ready = true; loadRuns(); fetch(`${API}/status?warm=true`).catch(() => null); }
    else { scheduleResolve(); if (S.job && ["queued", "running"].includes(S.job.status)) poll(); }
  }

  ext.register({ id: ID, icon: "▧", titleKey: "sheets.title", subtitleKey: "sheets.subtitle",
    keywords: ["föy", "müdahale föyü", "proje", "sheet", "pdf", "aday", "intervention"], open });
})();
