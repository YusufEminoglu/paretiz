/* PARETİZ ext module: bundle — Teslim Paketi / Delivery Package.
 *
 * One click builds a ZIP for one published portfolio (run_id + solution_id, filled by
 * the "portfolio" event of the Decision Room): README with the claim boundary, the
 * Decision Dossier (PDF + HTML), the Cockpit workbook, a GeoPackage, the phasing CSV,
 * optional ilçe atlases and a MANIFEST.json with SHA-256 of every file. Built as a
 * background job with progress and cancel. Backend: /api/v1/ext/bundle/* (api/extensions/bundle.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/bundle";
  const ID = "bundle";

  ext.strings({
    tr: {
      "bundle.title": "Teslim Paketi",
      "bundle.subtitle": "Seçili portföy için tek ZIP: dosya, pano, GeoPackage, etaplar, MANIFEST",
      "bundle.intro": "Yayımlanmış bir portföyün okunabilir çıktılarını tek bir ZIP dosyasında toplar. Her dosyanın SHA-256 özeti MANIFEST.json'da listelenir; kurulamayan parça README'de nedeniyle yazılır.",
      "bundle.run": "Koşu (run_id)",
      "bundle.solution": "Çözüm (solution_id)",
      "bundle.from_event": "Karar Odası'ndan gelen portföy: {run} · {sol} ({n} aday)",
      "bundle.no_event": "Karar Odası'nda bir portföy seçildiğinde alanlar kendiliğinden dolar; kimlikleri elle de yazabilirsiniz.",
      "bundle.lang": "Dosya dili",
      "bundle.atlas": "Portföyün dokunduğu ilçelerin mahalle atlasını ekle (yavaş; ilçe başına birkaç saniye)",
      "bundle.readme_en": "İngilizce README de ekle",
      "bundle.contents": "Paket içeriği",
      "bundle.c.readme": "README.md: kimlik, iddia sınırı, içerik, kurulamayan parçalar",
      "bundle.c.dossier": "dossier.pdf ve dossier.html (Karar Dosyası)",
      "bundle.c.cockpit": "cockpit.xlsx (Karar Panosu)",
      "bundle.c.gpkg": "portfolio.gpkg: adaylar, mahalle hakkaniyeti (tahsis varsa), mahalle standartları, sağlamlık sınıfları; EPSG:5253 + EPSG:4326",
      "bundle.c.phases": "phases.csv (Etaplama)",
      "bundle.c.atlas": "atlas/*.pdf (isteğe bağlı)",
      "bundle.c.manifest": "MANIFEST.json: her dosyanın SHA-256 ve boyutu",
      "bundle.build": "Paketi oluştur",
      "bundle.cancel": "İptal et",
      "bundle.download": "ZIP indir",
      "bundle.need": "Koşu ve çözüm kimliği gerekli.",
      "bundle.status.queued": "Sırada",
      "bundle.status.running": "Hazırlanıyor",
      "bundle.status.done": "Hazır",
      "bundle.status.error": "Hata",
      "bundle.status.cancelled": "İptal edildi",
      "bundle.step.dossier": "Karar Dosyası",
      "bundle.step.cockpit": "Karar Panosu",
      "bundle.step.gpkg": "GeoPackage",
      "bundle.step.phases": "Etaplama",
      "bundle.step.atlas": "Atlas",
      "bundle.st.pending": "bekliyor",
      "bundle.st.running": "sürüyor",
      "bundle.st.done": "tamam",
      "bundle.st.failed": "kurulamadı",
      "bundle.st.cancelled": "iptal",
      "bundle.sec": "{v} sn",
      "bundle.failed": "Kurulamayan parçalar (README'de de yazılı)",
      "bundle.size": "{mb} MB · {n} dosya · {s} sn",
      "bundle.history": "Son paketler",
      "bundle.history_note": "Sunucu son {n} paketi geçici olarak tutar.",
      "bundle.none": "Henüz paket yok."
    },
    en: {
      "bundle.title": "Delivery Package",
      "bundle.subtitle": "One ZIP for the selected portfolio: dossier, cockpit, GeoPackage, phases, MANIFEST",
      "bundle.intro": "Collects the readable outputs of a published portfolio in one ZIP file. MANIFEST.json lists the SHA-256 of every file; a part that cannot be built is listed in the README with its reason.",
      "bundle.run": "Run (run_id)",
      "bundle.solution": "Solution (solution_id)",
      "bundle.from_event": "Portfolio from the Decision Room: {run} · {sol} ({n} candidates)",
      "bundle.no_event": "The fields fill in once a portfolio is selected in the Decision Room; you can also type the identifiers.",
      "bundle.lang": "Document language",
      "bundle.atlas": "Add the neighbourhood atlas of the districts the portfolio touches (slow; a few seconds per district)",
      "bundle.readme_en": "Also add an English README",
      "bundle.contents": "Package contents",
      "bundle.c.readme": "README.md: identifiers, claim boundary, contents, parts that could not be built",
      "bundle.c.dossier": "dossier.pdf and dossier.html (Decision Dossier)",
      "bundle.c.cockpit": "cockpit.xlsx (Decision Cockpit)",
      "bundle.c.gpkg": "portfolio.gpkg: candidates, neighbourhood equity (with an allocation), neighbourhood standards, robustness classes; EPSG:5253 + EPSG:4326",
      "bundle.c.phases": "phases.csv (Phasing)",
      "bundle.c.atlas": "atlas/*.pdf (optional)",
      "bundle.c.manifest": "MANIFEST.json: SHA-256 and size of every file",
      "bundle.build": "Build package",
      "bundle.cancel": "Cancel",
      "bundle.download": "Download ZIP",
      "bundle.need": "Run and solution identifiers are required.",
      "bundle.status.queued": "Queued",
      "bundle.status.running": "Building",
      "bundle.status.done": "Ready",
      "bundle.status.error": "Error",
      "bundle.status.cancelled": "Cancelled",
      "bundle.step.dossier": "Decision Dossier",
      "bundle.step.cockpit": "Decision Cockpit",
      "bundle.step.gpkg": "GeoPackage",
      "bundle.step.phases": "Phasing",
      "bundle.step.atlas": "Atlas",
      "bundle.st.pending": "waiting",
      "bundle.st.running": "running",
      "bundle.st.done": "done",
      "bundle.st.failed": "not built",
      "bundle.st.cancelled": "cancelled",
      "bundle.sec": "{v} s",
      "bundle.failed": "Parts not built (also listed in the README)",
      "bundle.size": "{mb} MB · {n} files · {s} s",
      "bundle.history": "Recent packages",
      "bundle.history_note": "The server keeps the last {n} packages temporarily.",
      "bundle.none": "No package yet."
    }
  });

  const S = { run: "", sol: "", lang: "tr", atlas: false, readmeEn: false, event: null, job: null, jobs: [], keep: 3, runs: [] };
  let panelApi = null, bound = false, timer = null;
  const isOpen = () => panelApi && !panelApi.el.hidden;
  const active = j => j && (j.status === "queued" || j.status === "running");

  ext.on("portfolio", d => {
    if (!d || !d.run_id || !d.solution_id) return;
    S.event = { run: String(d.run_id), sol: String(d.solution_id), n: (d.candidate_ids || []).length };
    S.run = S.event.run; S.sol = S.event.sol;
    if (isOpen()) render();
  });

  async function loadStatus() {
    try {
      const st = await ext.api(`${API}/status`);
      S.jobs = st.jobs || []; S.keep = st.keep_jobs || 3;
      if (!S.job && S.jobs.length) S.job = S.jobs[0];
      if (st.provenance) panelApi.setProvenance(st.provenance);
    } catch (_) { /* history is optional */ }
    try {
      if (!S.runs.length) {
        const r = await ext.api("/api/v1/final-runs");
        const list = Array.isArray(r) ? r : (r.runs || []);
        S.runs = list.map(x => typeof x === "string" ? x : x.run_id).filter(Boolean).slice(0, 400);
      }
    } catch (_) { /* free text still works */ }
    if (isOpen()) { render(); if (active(S.job)) poll(); }
  }
  async function start() {
    if (!S.run.trim() || !S.sol.trim()) { ext.toast(t("bundle.need"), 4000); return; }
    try {
      const job = await ext.api(`${API}/jobs`, { method: "POST", body: { run_id: S.run.trim(), solution_id: S.sol.trim(), lang: S.lang, include_atlas: S.atlas, readme_en: S.readmeEn } });
      S.job = job; if (job.provenance) panelApi.setProvenance(job.provenance);
      render(); poll();
    } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 6000); }
  }
  async function cancel() {
    if (!S.job) return;
    try { S.job = { ...S.job, ...(await ext.api(`${API}/jobs/${encodeURIComponent(S.job.job_id)}/cancel`, { method: "POST" })) }; renderJob(); } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 5000); }
  }
  function poll() {
    clearTimeout(timer);
    if (!S.job || !isOpen()) return;
    timer = setTimeout(async () => {
      try {
        S.job = await ext.api(`${API}/jobs/${encodeURIComponent(S.job.job_id)}`);
        renderJob();
        if (active(S.job)) poll(); else loadHistory();
      } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 5000); }
    }, 900);
  }
  async function loadHistory() { try { const st = await ext.api(`${API}/status`); S.jobs = st.jobs || []; renderHistory(); } catch (_) { /* optional */ } }

  /* ---------------- rendering ---------------- */
  const dl = j => `${API}/jobs/${encodeURIComponent(j.job_id)}/download`;
  function jobHtml(j) {
    if (!j) return "";
    const pct = Math.round(100 * (j.status === "done" ? 1 : (j.progress || 0)));
    const steps = (j.steps || []).map(s => `<li class="bundle-st ${esc(s.status)}"><span>${esc(t("bundle.step." + s.item))}</span><small>${esc(t("bundle.st." + s.status))}${s.seconds !== undefined && s.seconds !== null ? ` · ${esc(t("bundle.sec", { v: ext.fmt(s.seconds, 1) }))}` : ""}</small></li>`).join("");
    const failed = (j.failed || []).length ? `<div class="bundle-failed"><strong>${esc(t("bundle.failed"))}</strong><ul>${j.failed.map(f => `<li><code>${esc(f.item)}</code>: ${esc(f.reason)}</li>`).join("")}</ul></div>` : "";
    const size = j.status === "done" && j.bytes ? `<p class="bundle-muted">${esc(t("bundle.size", { mb: ext.fmt(j.bytes / 1048576, 1), n: (j.files || []).length, s: ext.fmt(j.seconds, 0) }))}</p>` : "";
    return `<div class="bundle-job" data-status="${esc(j.status)}">
      <div class="bundle-jobhead"><strong>${esc(t("bundle.status." + j.status))}</strong><code title="${esc(j.run_id)}">${esc(j.solution_id)}</code></div>
      <div class="bundle-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}" aria-label="${esc(t("bundle.status." + j.status))}"><i style="width:${pct}%"></i></div>
      ${j.label && active(j) ? `<p class="bundle-muted">${esc(j.label)}</p>` : ""}
      ${steps ? `<ul class="bundle-steps">${steps}</ul>` : ""}
      ${j.error ? `<p class="bundle-err">${esc(t("ext.error", { msg: j.error }))}</p>` : ""}
      ${failed}${size}
      <div class="bundle-actions">${active(j) ? `<button type="button" class="ext-btn" data-cancel ${j.cancel_requested ? "disabled" : ""}>${esc(t("bundle.cancel"))}</button>` : ""}
        ${j.ready ? `<a class="ext-btn primary" href="${esc(dl(j))}" download>${esc(t("bundle.download"))}</a>` : ""}</div>
    </div>`;
  }
  function historyHtml() {
    const rows = (S.jobs || []).filter(j => !S.job || j.job_id !== S.job.job_id);
    if (!rows.length) return "";
    return `<h5>${esc(t("bundle.history"))}</h5><ul class="bundle-hist">${rows.map(j => `<li><span class="bundle-hid"><code title="${esc(j.run_id)}">${esc(j.solution_id)}</code> <small>${esc(t("bundle.status." + j.status))}</small></span>
      ${j.ready ? `<a href="${esc(dl(j))}" download>${esc(t("bundle.download"))}</a>` : ""}</li>`).join("")}</ul>
      <p class="bundle-muted bundle-small">${esc(t("bundle.history_note", { n: S.keep }))}</p>`;
  }
  function renderJob() { const el = panelApi && panelApi.body.querySelector(".bundle-jobwrap"); if (el) el.innerHTML = jobHtml(S.job); const b = panelApi && panelApi.body.querySelector("[data-build]"); if (b) b.disabled = active(S.job); }
  function renderHistory() { const el = panelApi && panelApi.body.querySelector(".bundle-histwrap"); if (el) el.innerHTML = historyHtml(); }
  function render() {
    if (!panelApi) return;
    const ev = S.event ? `<p class="bundle-event">${esc(t("bundle.from_event", { run: S.event.run, sol: S.event.sol, n: S.event.n }))}</p>` : `<p class="bundle-muted bundle-small">${esc(t("bundle.no_event"))}</p>`;
    const opts = S.runs.map(r => `<option value="${esc(r)}"></option>`).join("");
    panelApi.body.innerHTML = `<div class="bundle-root">
      <p class="bundle-intro">${esc(t("bundle.intro"))}</p>
      ${ev}
      <label class="ext-field bundle-field"><span>${esc(t("bundle.run"))}</span><input type="text" data-run value="${esc(S.run)}" list="bundleRuns" spellcheck="false" autocomplete="off"></label>
      <datalist id="bundleRuns">${opts}</datalist>
      <label class="ext-field bundle-field"><span>${esc(t("bundle.solution"))}</span><input type="text" data-sol value="${esc(S.sol)}" spellcheck="false" autocomplete="off"></label>
      <div class="bundle-row"><span class="bundle-lbl">${esc(t("bundle.lang"))}</span>
        <button type="button" class="bundle-chip" data-lang="tr" aria-pressed="${S.lang === "tr"}">TR</button><button type="button" class="bundle-chip" data-lang="en" aria-pressed="${S.lang === "en"}">EN</button></div>
      <label class="bundle-check"><input type="checkbox" data-atlas ${S.atlas ? "checked" : ""}><span>${esc(t("bundle.atlas"))}</span></label>
      <label class="bundle-check"><input type="checkbox" data-readme ${S.readmeEn ? "checked" : ""}><span>${esc(t("bundle.readme_en"))}</span></label>
      <details class="bundle-contents"><summary>${esc(t("bundle.contents"))}</summary><ul>${["readme", "dossier", "cockpit", "gpkg", "phases", "atlas", "manifest"].map(k => `<li>${esc(t("bundle.c." + k))}</li>`).join("")}</ul></details>
      <div class="bundle-actions"><button type="button" class="ext-btn primary" data-build ${active(S.job) ? "disabled" : ""}>${esc(t("bundle.build"))}</button></div>
      <div class="bundle-jobwrap" aria-live="polite">${S.job ? jobHtml(S.job) : `<p class="bundle-muted">${esc(t("bundle.none"))}</p>`}</div>
      <div class="bundle-histwrap">${historyHtml()}</div>
    </div>`;
  }

  function bind() {
    if (bound) return; bound = true;
    const body = panelApi.body;
    body.addEventListener("click", ev => {
      const el = ev.target.closest("button"); if (!el) return;
      if (el.dataset.build !== undefined) start();
      else if (el.dataset.cancel !== undefined) cancel();
      else if (el.dataset.lang) { S.lang = el.dataset.lang; body.querySelectorAll("[data-lang]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lang === S.lang))); }
    });
    body.addEventListener("input", ev => {
      if (ev.target.matches("[data-run]")) S.run = ev.target.value;
      else if (ev.target.matches("[data-sol]")) S.sol = ev.target.value;
    });
    body.addEventListener("change", ev => {
      if (ev.target.matches("[data-atlas]")) S.atlas = ev.target.checked;
      else if (ev.target.matches("[data-readme]")) S.readmeEn = ev.target.checked;
    });
  }

  ext.on("lang", () => { if (panelApi) render(); });
  ext.on("panel-close", id => { if (id === ID) clearTimeout(timer); });
  ext.on("panel-open", id => { if (id === ID && active(S.job)) poll(); });

  function open() {
    panelApi = ext.panel(ID, { titleKey: "bundle.title", icon: "▣" });
    panelApi.el.classList.add("bundle-panel");
    bind(); render(); panelApi.show();
    loadStatus();
  }

  ext.register({
    id: ID, icon: "▣", titleKey: "bundle.title", subtitleKey: "bundle.subtitle",
    keywords: ["teslim", "paket", "delivery", "package", "zip", "manifest", "indir", "download", "geopackage", "dossier"],
    open
  });
})();
