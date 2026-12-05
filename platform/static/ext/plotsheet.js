/* PARETİZ ext module: plotsheet — Harita Paftası / Map Sheet.
 *
 * Frames the current map view, a district, a mahalle, a published portfolio or the whole FUR and builds a vector
 * PDF map sheet in EPSG:5253 at a true standard scale (/api/v1/ext/plotsheet/*). The footprint of one sheet at the
 * chosen paper and scale (and the tiling grid when several sheets are needed) is drawn live on the map.
 * One sheet downloads directly; several sheets (index page + N sheets, at most 30) run as a polled job.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = s => ext.esc(s == null ? "" : String(s));
  const API = "/api/v1/ext/plotsheet";
  const SRC = "ext-plotsheet-src";
  const SCALES = [1000, 2000, 2500, 5000, 10000, 25000, 50000];
  const LAYERS = ["mahalle", "ilce", "parks", "buildings", "roads", "candidates", "portfolio"];

  ext.strings({
    tr: {
      "plotsheet.title": "Harita Paftası",
      "plotsheet.subtitle": "Gerçek ölçekli vektör PDF pafta (EPSG:5253)",
      "plotsheet.extent": "Kapsam",
      "plotsheet.ext.view": "Harita görünümü",
      "plotsheet.ext.ilce": "İlçe",
      "plotsheet.ext.mahalle": "Mahalle",
      "plotsheet.ext.portfolio": "Portföy kapsamı",
      "plotsheet.ext.fur": "Tüm FUR",
      "plotsheet.use_view": "Geçerli görünümü kullan",
      "plotsheet.ilce": "İlçe",
      "plotsheet.mahalle": "Mahalle",
      "plotsheet.paper": "Kâğıt",
      "plotsheet.orientation": "Yön",
      "plotsheet.portrait": "Dikey",
      "plotsheet.landscape": "Yatay",
      "plotsheet.scale": "Ölçek",
      "plotsheet.fit": "Kapsama sığdır",
      "plotsheet.layers": "Katmanlar",
      "plotsheet.layer.mahalle": "Mahalle sınırları ve adları",
      "plotsheet.layer.ilce": "İlçe sınırları ve adları",
      "plotsheet.layer.parks": "Mevcut parklar",
      "plotsheet.layer.buildings": "Binalar (yüksekliğe göre, 1:5.000 ve büyük)",
      "plotsheet.layer.roads": "Yollar (hiyerarşiye göre)",
      "plotsheet.layer.candidates": "Model adayları (türe göre)",
      "plotsheet.layer.portfolio": "Seçili portföy",
      "plotsheet.thematic": "Tematik katman",
      "plotsheet.them.none": "Yok",
      "plotsheet.them.standards": "Park alanı / kişi (standartlar)",
      "plotsheet.them.equity": "Hizmet payı değişimi (hakkaniyet)",
      "plotsheet.them.robust": "Sağlamlık sınıfı",
      "plotsheet.title_in": "Başlık",
      "plotsheet.subtitle_in": "Alt başlık",
      "plotsheet.title_ph": "Boş bırakılırsa kapsamın adı",
      "plotsheet.portfolio": "Portföy",
      "plotsheet.no_portfolio": "Karar Odası'nda bir çözüm seçildiğinde burada görünür; ya da koşu ve çözüm kimliğini yazın.",
      "plotsheet.run": "Koşu",
      "plotsheet.sol": "Çözüm",
      "plotsheet.portfolio_needed": "Portföy kapsamı, portföy katmanı ve hakkaniyet tematiği için bir çözüm gerekir.",
      "plotsheet.plan": "{n} pafta · 1:{scale} · bir pafta {w} × {h} m zemin",
      "plotsheet.plan_one": "1 pafta · 1:{scale} · {w} × {h} m zemin",
      "plotsheet.plan_tiled": "Kapsam bu ölçekte tek paftaya sığmıyor: dizin sayfası + {n} pafta üretilir.",
      "plotsheet.plan_clipped": "Görünüm FUR çevresine kırpıldı.",
      "plotsheet.no_bld": "Binalar yalnız 1:5.000 ve daha büyük ölçekte çizilir.",
      "plotsheet.preview": "Ön izleme",
      "plotsheet.download": "PDF indir",
      "plotsheet.download_n": "{n} paftayı hazırla",
      "plotsheet.job_running": "Paftalar hazırlanıyor: {done}/{total} sayfa",
      "plotsheet.job_done": "Paftalar hazır ({s} s).",
      "plotsheet.job_download": "PDF'i indir",
      "plotsheet.job_error": "Paftalar üretilemedi: {msg}",
      "plotsheet.error": "İstek yapılamadı: {msg}",
      "plotsheet.loading": "Hesaplanıyor…",
      "plotsheet.print_note": "PDF'i %100 (gerçek boyut) yazdırın; ölçek EPSG:5253 grid ölçeğidir. Analitik katmanlar keşifseldir, tez sonucu değildir.",
      "plotsheet.preview_alt": "Paftanın düşük çözünürlüklü ön izlemesi",
      "plotsheet.footprint": "Haritada pafta izini göster"
    },
    en: {
      "plotsheet.title": "Map Sheet",
      "plotsheet.subtitle": "True-scale vector PDF sheet (EPSG:5253)",
      "plotsheet.extent": "Extent",
      "plotsheet.ext.view": "Map view",
      "plotsheet.ext.ilce": "District",
      "plotsheet.ext.mahalle": "Neighbourhood",
      "plotsheet.ext.portfolio": "Portfolio extent",
      "plotsheet.ext.fur": "Whole FUR",
      "plotsheet.use_view": "Use current view",
      "plotsheet.ilce": "District",
      "plotsheet.mahalle": "Neighbourhood",
      "plotsheet.paper": "Paper",
      "plotsheet.orientation": "Orientation",
      "plotsheet.portrait": "Portrait",
      "plotsheet.landscape": "Landscape",
      "plotsheet.scale": "Scale",
      "plotsheet.fit": "Fit to extent",
      "plotsheet.layers": "Layers",
      "plotsheet.layer.mahalle": "Neighbourhood boundaries and names",
      "plotsheet.layer.ilce": "District boundaries and names",
      "plotsheet.layer.parks": "Existing parks",
      "plotsheet.layer.buildings": "Buildings (by height, 1:5,000 and larger)",
      "plotsheet.layer.roads": "Roads (by hierarchy)",
      "plotsheet.layer.candidates": "Model candidates (by type)",
      "plotsheet.layer.portfolio": "Selected portfolio",
      "plotsheet.thematic": "Thematic layer",
      "plotsheet.them.none": "None",
      "plotsheet.them.standards": "Park area per person (standards)",
      "plotsheet.them.equity": "Change in served share (equity)",
      "plotsheet.them.robust": "Robustness class",
      "plotsheet.title_in": "Title",
      "plotsheet.subtitle_in": "Subtitle",
      "plotsheet.title_ph": "Left empty: the name of the extent",
      "plotsheet.portfolio": "Portfolio",
      "plotsheet.no_portfolio": "Appears here when a solution is chosen in the Decision Room; or type the run and solution ids.",
      "plotsheet.run": "Run",
      "plotsheet.sol": "Solution",
      "plotsheet.portfolio_needed": "The portfolio extent, the portfolio layer and the equity layer need a solution.",
      "plotsheet.plan": "{n} sheets · 1:{scale} · one sheet covers {w} × {h} m",
      "plotsheet.plan_one": "1 sheet · 1:{scale} · {w} × {h} m on the ground",
      "plotsheet.plan_tiled": "The extent does not fit one sheet at this scale: an index page + {n} sheets are built.",
      "plotsheet.plan_clipped": "The view was clipped to the FUR surroundings.",
      "plotsheet.no_bld": "Buildings are drawn only at 1:5,000 and larger scales.",
      "plotsheet.preview": "Preview",
      "plotsheet.download": "Download PDF",
      "plotsheet.download_n": "Build {n} sheets",
      "plotsheet.job_running": "Building sheets: {done}/{total} pages",
      "plotsheet.job_done": "Sheets ready ({s} s).",
      "plotsheet.job_download": "Download the PDF",
      "plotsheet.job_error": "The sheets could not be built: {msg}",
      "plotsheet.error": "Request failed: {msg}",
      "plotsheet.loading": "Computing…",
      "plotsheet.print_note": "Print the PDF at 100% (actual size); the scale is the EPSG:5253 grid scale. Analytic layers are exploratory, not a thesis result.",
      "plotsheet.preview_alt": "Low-resolution preview of the sheet",
      "plotsheet.footprint": "Show the sheet footprint on the map"
    }
  });

  const S = { panel: null, status: null, error: null, extType: "view", ilce: "", unit: "", paper: "A4", orient: "landscape", scale: "5000",
    layers: new Set(["mahalle", "ilce", "parks", "buildings", "roads"]), thematic: "none", title: "", subtitle: "", run: "", sol: "",
    plan: null, planErr: null, planSeq: 0, planTimer: 0, job: null, jobTimer: 0, preview: null, previewBusy: false, footprint: true,
    moveBound: false };
  const lang = () => (ext.lang() === "en" ? "en" : "tr");
  const nf = v => Number(v).toLocaleString(lang() === "en" ? "en-GB" : "tr-TR", { maximumFractionDigits: 0 });

  /* ---------------------------------------------------------------- request */
  function viewBbox() {
    const m = ext.getMap(); if (!m) return null;
    const b = m.getBounds();
    return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map(v => +v.toFixed(6));
  }
  function params() {
    const q = { paper: S.paper, orientation: S.orient, scale: S.scale, layers: [...S.layers].join(","), thematic: S.thematic, lang: lang() };
    if (S.extType === "view") { const b = viewBbox(); if (b) q.bbox = b.join(","); }
    else if (S.extType === "ilce") q.ilce = S.ilce;
    else if (S.extType === "mahalle") q.unit_id = S.unit;
    else q.extent = S.extType;
    if (S.run && S.sol) { q.run_id = S.run; q.solution_id = S.sol; }
    if (S.title) q.title = S.title;
    if (S.subtitle) q.subtitle = S.subtitle;
    return q;
  }
  function ready() {
    if (S.extType === "ilce" && !S.ilce) return false;
    if (S.extType === "mahalle" && !S.unit) return false;
    if (needsPortfolio() && !(S.run && S.sol)) return false;
    return true;
  }
  const needsPortfolio = () => S.extType === "portfolio" || S.layers.has("portfolio") || S.thematic === "equity";
  const qs = q => new URLSearchParams(q).toString();

  /* ---------------------------------------------------------------- plan + footprint */
  function schedulePlan(ms = 250) { clearTimeout(S.planTimer); S.planTimer = setTimeout(loadPlan, ms); }
  async function loadPlan() {
    if (!S.panel || S.panel.el.hidden) return;
    if (!ready()) { S.plan = null; S.planErr = null; drawFootprint(); renderPlan(); return; }
    const seq = ++S.planSeq;
    try {
      const plan = await ext.api(`${API}/plan?${qs(params())}`);
      if (seq !== S.planSeq) return;
      S.plan = plan; S.planErr = null;
      S.panel.setProvenance(plan.provenance);
    } catch (e) { if (seq !== S.planSeq) return; S.plan = null; S.planErr = e.message; }
    drawFootprint(); renderPlan();
  }
  function drawFootprint() {
    ext.whenMap(() => {
      const fc = S.footprint && S.plan ? S.plan.tiles : { type: "FeatureCollection", features: [] };
      ext.setGeoJSON(SRC, fc);
      ext.addLayerOnce({ id: "ext-plotsheet-fill", type: "fill", source: SRC, paint: { "fill-color": "#c96e52", "fill-opacity": 0.06 } });
      ext.addLayerOnce({ id: "ext-plotsheet-line", type: "line", source: SRC, paint: { "line-color": "#b0452a", "line-width": 2, "line-dasharray": [3, 1.5] } });
    });
  }
  function bindMove() {
    if (S.moveBound) return;
    ext.whenMap(m => { m.on("moveend", () => { if (S.extType === "view" && S.panel && !S.panel.el.hidden) schedulePlan(300); }); S.moveBound = true; });
  }

  /* ---------------------------------------------------------------- render */
  const opt = (v, label, on) => `<option value="${esc(v)}"${on ? " selected" : ""}>${esc(label)}</option>`;
  function render() {
    if (!S.panel) return;
    const st = S.status || {};
    const dists = st.districts || [];
    const mahs = (st.mahalle || []).filter(m => !S.ilce || m.ilce_key === S.ilce);
    const body = S.panel.body;
    const focusId = document.activeElement && body.contains(document.activeElement) ? document.activeElement.id : "";
    const extTypes = ["view", "ilce", "mahalle", "portfolio", "fur"];
    body.innerHTML = `<div class="plotsheet-root">
      ${S.error ? `<p class="plotsheet-err">${esc(t("plotsheet.error", { msg: S.error }))}</p>` : ""}
      <div class="plotsheet-grid">
        <label class="ext-field"><span>${esc(t("plotsheet.extent"))}</span><select id="psExt">${extTypes.map(k => opt(k, t(`plotsheet.ext.${k}`), k === S.extType)).join("")}</select></label>
        <div class="plotsheet-viewbtn">${S.extType === "view" ? `<button type="button" class="ext-btn" id="psUseView">${esc(t("plotsheet.use_view"))}</button>` : ""}</div>
        ${S.extType === "ilce" || S.extType === "mahalle" ? `<label class="ext-field"><span>${esc(t("plotsheet.ilce"))}</span><select id="psIlce">${opt("", "—", !S.ilce)}${dists.map(d => opt(d.ilce_key, d.name, d.ilce_key === S.ilce)).join("")}</select></label>` : ""}
        ${S.extType === "mahalle" ? `<label class="ext-field"><span>${esc(t("plotsheet.mahalle"))}</span><select id="psUnit">${opt("", "—", !S.unit)}${mahs.map(m => opt(m.unit_id, S.ilce ? m.name : `${m.name} · ${m.ilce}`, m.unit_id === S.unit)).join("")}</select></label>` : ""}
        <label class="ext-field"><span>${esc(t("plotsheet.paper"))}</span><select id="psPaper">${["A4", "A3", "A2"].map(p => opt(p, p, p === S.paper)).join("")}</select></label>
        <label class="ext-field"><span>${esc(t("plotsheet.orientation"))}</span><select id="psOrient">${["landscape", "portrait"].map(o => opt(o, t(`plotsheet.${o}`), o === S.orient)).join("")}</select></label>
        <label class="ext-field"><span>${esc(t("plotsheet.scale"))}</span><select id="psScale">${opt("fit", t("plotsheet.fit"), S.scale === "fit")}${SCALES.map(s => opt(String(s), `1:${nf(s)}`, String(s) === S.scale)).join("")}</select></label>
        <label class="ext-field"><span>${esc(t("plotsheet.thematic"))}</span><select id="psThem">${["none", "standards", "equity", "robust"].map(k => opt(k, t(`plotsheet.them.${k}`), k === S.thematic)).join("")}</select></label>
      </div>
      <fieldset class="plotsheet-layers"><legend>${esc(t("plotsheet.layers"))}</legend>
        ${LAYERS.map(l => `<label class="plotsheet-check"><input type="checkbox" data-layer="${l}"${S.layers.has(l) ? " checked" : ""}> ${esc(t(`plotsheet.layer.${l}`))}</label>`).join("")}
      </fieldset>
      <details class="plotsheet-box"${S.run || needsPortfolio() ? " open" : ""}><summary>${esc(t("plotsheet.portfolio"))}${S.sol ? ` · ${esc(S.sol)}` : ""}</summary>
        <div class="plotsheet-grid">
          <label class="ext-field"><span>${esc(t("plotsheet.run"))}</span><input type="text" id="psRun" value="${esc(S.run)}" spellcheck="false" autocomplete="off"></label>
          <label class="ext-field"><span>${esc(t("plotsheet.sol"))}</span><input type="text" id="psSol" value="${esc(S.sol)}" placeholder="S0007" spellcheck="false" autocomplete="off"></label>
        </div>
        <p class="ext-note">${esc(S.run && S.sol ? "" : t("plotsheet.no_portfolio"))}</p>
      </details>
      <div class="plotsheet-grid">
        <label class="ext-field"><span>${esc(t("plotsheet.title_in"))}</span><input type="text" id="psTitle" maxlength="120" value="${esc(S.title)}" placeholder="${esc(t("plotsheet.title_ph"))}"></label>
        <label class="ext-field"><span>${esc(t("plotsheet.subtitle_in"))}</span><input type="text" id="psSub" maxlength="120" value="${esc(S.subtitle)}"></label>
      </div>
      <label class="plotsheet-check"><input type="checkbox" id="psFoot"${S.footprint ? " checked" : ""}> ${esc(t("plotsheet.footprint"))}</label>
      <div class="plotsheet-plan" aria-live="polite"></div>
      <div class="ext-row">
        <button type="button" class="ext-btn" id="psPreview">${esc(t("plotsheet.preview"))}</button>
        <button type="button" class="ext-btn primary" id="psDownload"></button>
      </div>
      <div class="plotsheet-job"></div>
      <div class="plotsheet-preview"></div>
      <p class="ext-note">${esc(t("plotsheet.print_note"))}</p>
    </div>`;
    bind();
    renderPlan(); renderJob(); renderPreview();
    if (focusId) { const el = body.querySelector(`#${focusId}`); if (el) el.focus(); }
  }
  function renderPlan() {
    if (!S.panel) return;
    const box = S.panel.body.querySelector(".plotsheet-plan"); if (!box) return;
    const btn = S.panel.body.querySelector("#psDownload"), prev = S.panel.body.querySelector("#psPreview");
    const p = S.plan;
    let html = "";
    if (!ready() && needsPortfolio() && !(S.run && S.sol)) html = `<p class="ext-note">${esc(t("plotsheet.portfolio_needed"))}</p>`;
    else if (S.planErr) html = `<p class="plotsheet-err">${esc(t("plotsheet.error", { msg: S.planErr }))}</p>`;
    else if (p) {
      const [w, h] = p.sheet_ground_m;
      html = `<p class="plotsheet-sum">${esc(t(p.sheets > 1 ? "plotsheet.plan" : "plotsheet.plan_one", { n: p.sheets, scale: nf(p.scale), w: nf(w), h: nf(h) }))}</p>`;
      if (p.sheets > 1) html += `<p class="ext-note">${esc(t("plotsheet.plan_tiled", { n: p.sheets }))}</p>`;
      if (p.clipped_to_fur) html += `<p class="ext-note">${esc(t("plotsheet.plan_clipped"))}</p>`;
      if (S.layers.has("buildings") && !p.buildings_drawn) html += `<p class="ext-note">${esc(t("plotsheet.no_bld"))}</p>`;
    } else if (ready()) html = `<p class="ext-note">${esc(t("plotsheet.loading"))}</p>`;
    box.innerHTML = html;
    const ok = !!p && !S.planErr;
    const running = S.job && (S.job.status === "running" || S.job.status === "queued");
    if (btn) { btn.textContent = p && p.sheets > 1 ? t("plotsheet.download_n", { n: p.sheets }) : t("plotsheet.download"); btn.disabled = !ok || running; }
    if (prev) prev.disabled = !ok || S.previewBusy;
  }
  function renderJob() {
    const box = S.panel && S.panel.body.querySelector(".plotsheet-job"); if (!box) return;
    const j = S.job;
    if (!j) { box.innerHTML = ""; return; }
    if (j.status === "error") { box.innerHTML = `<p class="plotsheet-err">${esc(t("plotsheet.job_error", { msg: j.error || "" }))}</p>`; return; }
    if (j.ready) { box.innerHTML = `<p class="ext-note">${esc(t("plotsheet.job_done", { s: ext.fmt(j.seconds, 1) }))} <a href="${esc(`${API}/jobs/${encodeURIComponent(j.job_id)}/pdf`)}" download>${esc(t("plotsheet.job_download"))}</a></p>`; return; }
    const frac = j.total ? j.done / j.total : 0;
    box.innerHTML = `<p class="ext-note">${esc(t("plotsheet.job_running", { done: j.done, total: j.total }))}</p>
      <div class="plotsheet-progress" role="progressbar" aria-valuemin="0" aria-valuemax="${esc(j.total)}" aria-valuenow="${esc(j.done)}"><i style="width:${(frac * 100).toFixed(1)}%"></i></div>`;
  }
  function renderPreview() {
    const box = S.panel && S.panel.body.querySelector(".plotsheet-preview"); if (!box) return;
    box.innerHTML = S.preview ? `<img src="${esc(S.preview)}" alt="${esc(t("plotsheet.preview_alt"))}">` : (S.previewBusy ? `<p class="ext-note">${esc(t("plotsheet.loading"))}</p>` : "");
  }
  function bind() {
    const q = s => S.panel.body.querySelector(s);
    const changed = () => { clearPreview(); schedulePlan(); };
    q("#psExt").addEventListener("change", e => { S.extType = e.target.value; render(); changed(); });
    const uv = q("#psUseView"); if (uv) uv.addEventListener("click", () => { S.extType = "view"; changed(); });
    const il = q("#psIlce"); if (il) il.addEventListener("change", e => { S.ilce = e.target.value; S.unit = ""; render(); changed(); });
    const un = q("#psUnit"); if (un) un.addEventListener("change", e => { S.unit = e.target.value; const m = (S.status.mahalle || []).find(x => x.unit_id === S.unit); if (m && !S.ilce) S.ilce = m.ilce_key; changed(); });
    q("#psPaper").addEventListener("change", e => { S.paper = e.target.value; changed(); });
    q("#psOrient").addEventListener("change", e => { S.orient = e.target.value; changed(); });
    q("#psScale").addEventListener("change", e => { S.scale = e.target.value; changed(); });
    q("#psThem").addEventListener("change", e => { S.thematic = e.target.value; render(); changed(); });
    S.panel.body.querySelectorAll("[data-layer]").forEach(cb => cb.addEventListener("change", e => { const l = e.target.dataset.layer; if (e.target.checked) S.layers.add(l); else S.layers.delete(l); renderPlan(); changed(); }));
    q("#psRun").addEventListener("change", e => { S.run = e.target.value.trim(); changed(); });
    q("#psSol").addEventListener("change", e => { S.sol = e.target.value.trim(); changed(); });
    q("#psTitle").addEventListener("change", e => { S.title = e.target.value.trim(); clearPreview(); });
    q("#psSub").addEventListener("change", e => { S.subtitle = e.target.value.trim(); clearPreview(); });
    q("#psFoot").addEventListener("change", e => { S.footprint = e.target.checked; drawFootprint(); });
    q("#psPreview").addEventListener("click", loadPreview);
    q("#psDownload").addEventListener("click", download);
  }

  /* ---------------------------------------------------------------- preview + download */
  function clearPreview() { if (S.preview) { URL.revokeObjectURL(S.preview); S.preview = null; renderPreview(); } }
  async function fetchBlob(url) {
    const res = await fetch(url);
    if (!res.ok) { let msg = res.statusText; try { const d = await res.json(); msg = typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail); } catch (_) { /* text body */ } throw new Error(msg); }
    return { blob: await res.blob(), name: ((res.headers.get("Content-Disposition") || "").match(/filename="([^"]+)"/) || [])[1] };
  }
  async function loadPreview() {
    if (!ready()) return;
    clearPreview(); S.previewBusy = true; renderPreview(); renderPlan();
    try { const { blob } = await fetchBlob(`${API}/preview.png?${qs({ ...params(), dpi: 45 })}`); S.preview = URL.createObjectURL(blob); }
    catch (e) { ext.toast(t("plotsheet.error", { msg: e.message }), 6000); }
    finally { S.previewBusy = false; renderPreview(); renderPlan(); }
  }
  async function download() {
    if (!S.plan) return;
    if (S.plan.sheets <= 1) {
      S.panel.busy(true);
      try { const { blob, name } = await fetchBlob(`${API}/sheet.pdf?${qs(params())}`); ext.download(name || "paretiz-harita-paftasi.pdf", blob); }
      catch (e) { ext.toast(t("plotsheet.error", { msg: e.message }), 6000); }
      finally { S.panel.busy(false); }
      return;
    }
    clearTimeout(S.jobTimer);
    const p = params(), body = { ...p, layers: [...S.layers], scale: S.scale };
    try { S.job = await ext.api(`${API}/jobs`, { method: "POST", body }); }
    catch (e) { S.job = { status: "error", error: e.message }; }
    renderJob(); renderPlan(); if (S.job.job_id) poll();
  }
  async function poll() {
    if (!S.job || !S.job.job_id) return;
    try { S.job = await ext.api(`${API}/jobs/${encodeURIComponent(S.job.job_id)}`); }
    catch (e) { S.job = { status: "error", error: e.message }; }
    renderJob(); renderPlan();
    if (S.job.status === "running" || S.job.status === "queued") S.jobTimer = setTimeout(poll, 700);
    else if (S.job.ready) ext.toast(t("plotsheet.job_done", { s: ext.fmt(S.job.seconds, 1) }));
  }

  /* ---------------------------------------------------------------- events */
  ext.on("portfolio", d => {
    if (!d || !d.run_id || !d.solution_id) return;
    S.run = String(d.run_id); S.sol = String(d.solution_id);
    if (S.panel && !S.panel.el.hidden) { render(); schedulePlan(); }
  });
  ext.on("lang", () => { if (S.panel) { render(); schedulePlan(); } });
  ext.on("panel-close", id => { if (id === "plotsheet") { clearTimeout(S.planTimer); ext.removeByPrefix("ext-plotsheet"); } });

  async function open(args) {
    if (!S.panel) S.panel = ext.panel("plotsheet", { titleKey: "plotsheet.title", wide: true, icon: "▦" });
    if (args && args.unit_id) { S.extType = "mahalle"; S.unit = String(args.unit_id); S.ilce = S.unit.split("|")[0]; }
    S.panel.show();
    render();
    bindMove();
    if (!S.status) {
      S.panel.busy(true);
      try { S.status = await ext.api(`${API}/status`); S.error = null; } catch (e) { S.error = e.message; }
      finally { S.panel.busy(false); }
      render();
    }
    schedulePlan(0);
  }

  ext.register({ id: "plotsheet", icon: "▦", titleKey: "plotsheet.title", subtitleKey: "plotsheet.subtitle",
    keywords: ["pafta", "harita", "pdf", "ölçek", "baskı", "map sheet", "print", "scale", "tm27", "epsg:5253"], open });
  P.plotsheet = Object.freeze({ open, state: () => ({ plan: S.plan, job: S.job, extType: S.extType, scale: S.scale, paper: S.paper }) });
})();
