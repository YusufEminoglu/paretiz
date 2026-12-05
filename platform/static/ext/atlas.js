/* PARETİZ ext module: atlas — Mahalle Karnesi ve Atlas / Neighbourhood Card and Atlas.
 *
 * In-app card for one FUR mahalle (identity, FUR percentiles, parks within 800 m, model candidates with their
 * selection frequency on the gündelik and afet fronts, optional before/after served share), a one-page A4 PDF
 * card and an ilçe atlas PDF built as a polled job (/api/v1/ext/atlas/*). Read-only and exploratory.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = s => ext.esc(s == null ? "" : String(s));
  const API = "/api/v1/ext/atlas";
  const SRC = "ext-atlas-src";

  ext.strings({
    tr: {
      "atlas.title": "Mahalle Karnesi ve Atlas",
      "atlas.subtitle": "Mahalle karnesi, ilçe atlası PDF",
      "atlas.ilce": "İlçe",
      "atlas.mahalle": "Mahalle",
      "atlas.pick": "Mahalle seçin veya haritada bir mahalleye tıklayın.",
      "atlas.loading": "Yükleniyor…",
      "atlas.error": "Yüklenemedi: {msg}",
      "atlas.no_data": "Veri yok",
      "atlas.identity": "Kimlik",
      "atlas.area": "Alan",
      "atlas.pop": "Nüfus (2024)",
      "atlas.density": "Nüfus yoğunluğu",
      "atlas.unit": "Birim kimliği",
      "atlas.indicators": "Göstergeler · FUR yüzdeliği",
      "atlas.need": "yüksek = ihtiyaç",
      "atlas.better": "yüksek = iyi",
      "atlas.pct_title": "391 FUR mahallesi içindeki yüzdelik",
      "atlas.parks": "800 m içindeki mevcut parklar",
      "atlas.parks_n": "{n} park; en yakın {k} gösteriliyor",
      "atlas.parks_none": "800 m içinde mevcut park yok.",
      "atlas.cands": "Mahalledeki ve 300 m yakınındaki model adayları",
      "atlas.cands_n": "{n} aday ({i} mahalle içinde); seçim sıklığı en yüksek {k} gösteriliyor",
      "atlas.cands_none": "Mahallede veya 300 m yakınında model adayı yok.",
      "atlas.cand": "Aday",
      "atlas.kind": "Tür",
      "atlas.where": "Konum",
      "atlas.inside": "içinde",
      "atlas.near": "yakın · {d} m",
      "atlas.f_daily": "Gündelik",
      "atlas.f_afet": "Afet",
      "atlas.freq_note": "Seçim sıklığı birleşik Pareto kümesindeki portföylerin payıdır; tercih ya da öneri değildir.",
      "atlas.equity": "Önce / sonra hizmet payı",
      "atlas.eq_run": "Koşu",
      "atlas.eq_sol": "Çözüm kimliği",
      "atlas.eq_apply": "Karşılaştır",
      "atlas.eq_clear": "Temizle",
      "atlas.eq_hint": "Tahsis dosyası yayımlanmış bir çözüm seçildiğinde mevcut durum (S0000) ile karşılaştırılır.",
      "atlas.eq_na": "Veri yok: {reason}",
      "atlas.before": "Önce (S0000)",
      "atlas.after": "Sonra ({sol})",
      "atlas.served": "Hizmet alan nüfus payı",
      "atlas.time": "Ortalama erişim süresi",
      "atlas.change": "Değişim",
      "atlas.use_sel": "Seçili portföyü kullan ({sol})",
      "atlas.card_pdf": "Karne PDF",
      "atlas.atlas_pdf": "İlçe atlası PDF",
      "atlas.job_running": "Atlas hazırlanıyor: {done}/{total} mahalle",
      "atlas.job_done": "Atlas hazır ({s} s).",
      "atlas.job_download": "Atlas PDF'ini indir",
      "atlas.job_error": "Atlas üretilemedi: {msg}",
      "atlas.locate_none": "Seçilen nokta bir FUR mahallesinde değil.",
      "atlas.runs": "Koşular: gündelik {d} · afet {a}",
      "atlas.run_missing": "yok",
      "atlas.kind.create": "Oluştur",
      "atlas.kind.upgrade": "İyileştir",
      "atlas.kind.protect": "Koru",
      "atlas.kind.connect": "Bağla",
      "atlas.follow": "Haritada mahalle seçimini izle"
    },
    en: {
      "atlas.title": "Neighbourhood Card and Atlas",
      "atlas.subtitle": "Neighbourhood card, district atlas PDF",
      "atlas.ilce": "District",
      "atlas.mahalle": "Neighbourhood",
      "atlas.pick": "Choose a neighbourhood or click one on the map.",
      "atlas.loading": "Loading…",
      "atlas.error": "Could not load: {msg}",
      "atlas.no_data": "No data",
      "atlas.identity": "Identity",
      "atlas.area": "Area",
      "atlas.pop": "Population (2024)",
      "atlas.density": "Population density",
      "atlas.unit": "Unit id",
      "atlas.indicators": "Indicators · FUR percentile",
      "atlas.need": "higher = need",
      "atlas.better": "higher = better",
      "atlas.pct_title": "Percentile within the 391 FUR neighbourhoods",
      "atlas.parks": "Existing parks within 800 m",
      "atlas.parks_n": "{n} parks; nearest {k} shown",
      "atlas.parks_none": "No existing park within 800 m.",
      "atlas.cands": "Model candidates in and within 300 m of the neighbourhood",
      "atlas.cands_n": "{n} candidates ({i} inside); the {k} with the highest selection frequency shown",
      "atlas.cands_none": "No model candidate in or within 300 m of the neighbourhood.",
      "atlas.cand": "Candidate",
      "atlas.kind": "Type",
      "atlas.where": "Location",
      "atlas.inside": "inside",
      "atlas.near": "near · {d} m",
      "atlas.f_daily": "Daily",
      "atlas.f_afet": "Disaster",
      "atlas.freq_note": "Selection frequency is the share of portfolios in the merged Pareto set; it is neither a preference nor a recommendation.",
      "atlas.equity": "Served share before / after",
      "atlas.eq_run": "Run",
      "atlas.eq_sol": "Solution id",
      "atlas.eq_apply": "Compare",
      "atlas.eq_clear": "Clear",
      "atlas.eq_hint": "A solution with a published allocation file is compared with the status quo (S0000).",
      "atlas.eq_na": "No data: {reason}",
      "atlas.before": "Before (S0000)",
      "atlas.after": "After ({sol})",
      "atlas.served": "Share of population served",
      "atlas.time": "Mean access time",
      "atlas.change": "Change",
      "atlas.use_sel": "Use selected portfolio ({sol})",
      "atlas.card_pdf": "Card PDF",
      "atlas.atlas_pdf": "District atlas PDF",
      "atlas.job_running": "Building atlas: {done}/{total} neighbourhoods",
      "atlas.job_done": "Atlas ready ({s} s).",
      "atlas.job_download": "Download the atlas PDF",
      "atlas.job_error": "The atlas could not be built: {msg}",
      "atlas.locate_none": "The selected point is not in a FUR neighbourhood.",
      "atlas.runs": "Runs: daily {d} · disaster {a}",
      "atlas.run_missing": "none",
      "atlas.kind.create": "Create",
      "atlas.kind.upgrade": "Upgrade",
      "atlas.kind.protect": "Protect",
      "atlas.kind.connect": "Connect",
      "atlas.follow": "Follow neighbourhood selection on the map"
    }
  });

  const S = { panel: null, status: null, ilce: "", unit: "", index: {}, card: null, error: null, run: "", sol: "", pending: null,
    job: null, jobTimer: 0, seq: 0, follow: true, opened: false };
  const lang = () => (ext.lang() === "en" ? "en" : "tr");
  const fmtN = (v, d = 1) => ext.fmt(v, d);
  const pct = (v, d = 0) => (v === null || v === undefined ? t("atlas.no_data") : (lang() === "en" ? `${ext.fmt(v * 100, d)}%` : `%${ext.fmt(v * 100, d)}`));
  const kindLabel = k => t(`atlas.kind.${["create", "upgrade", "protect", "connect"].includes(k) ? k : "create"}`, { fallback: k });

  /* ---------------------------------------------------------------- data */
  async function loadStatus() {
    if (S.status) return S.status;
    S.status = await ext.api(`${API}/status`);
    const runs = S.status.runs || {};
    if (!S.run) S.run = (runs.gundelik && runs.gundelik.run_id) || (runs.afet && runs.afet.run_id) || "";
    return S.status;
  }
  async function loadIndex(ilce) {
    if (!ilce) return [];
    if (!S.index[ilce]) S.index[ilce] = (await ext.api(`${API}/index?ilce=${encodeURIComponent(ilce)}`)).mahalle || [];
    return S.index[ilce];
  }
  function cardUrl(base, extra = {}) {
    const q = new URLSearchParams({ unit_id: S.unit, ...extra });
    if (S.run && S.sol) { q.set("run_id", S.run); q.set("solution_id", S.sol); }
    return `${API}/${base}?${q}`;
  }
  async function loadCard(unit) {
    if (!unit) return;
    const seq = ++S.seq;
    S.unit = unit; S.error = null;
    const ilce = unit.split("|")[0];
    if (ilce && ilce !== S.ilce) { S.ilce = ilce; try { await loadIndex(ilce); } catch (_) { /* index optional */ } }
    S.panel && S.panel.busy(true); render();
    try {
      const card = await ext.api(cardUrl("card", { geometry: "true" }));
      if (seq !== S.seq) return;
      S.card = card;
      S.panel && S.panel.setProvenance(card.provenance);
      drawOnMap(card);
    } catch (e) { if (seq === S.seq) { S.error = e.message; S.card = null; } }
    finally { if (seq === S.seq) { S.panel && S.panel.busy(false); render(); } }
  }
  function drawOnMap(card) {
    if (!card || !card.geometry) return;
    ext.whenMap(() => {
      const fc = { type: "FeatureCollection", features: [{ type: "Feature", properties: { unit_id: card.unit_id }, geometry: card.geometry }] };
      ext.setGeoJSON(SRC, fc);
      ext.addLayerOnce({ id: "ext-atlas-fill", type: "fill", source: SRC, paint: { "fill-color": "#1f9b8e", "fill-opacity": 0.12 } });
      ext.addLayerOnce({ id: "ext-atlas-line", type: "line", source: SRC, paint: { "line-color": "#14756a", "line-width": 2.6 } });
      ext.fitGeoJSON(fc, 80);
    });
  }

  /* ---------------------------------------------------------------- render */
  function opt(v, label, on) { return `<option value="${esc(v)}"${on ? " selected" : ""}>${esc(label)}</option>`; }
  function render() {
    if (!S.panel) return;
    const body = S.panel.body;
    const st = S.status;
    const ilces = st ? st.ilces || [] : [];
    const list = S.index[S.ilce] || [];
    const runs = (st && st.runs) || {};
    const runOpts = ["gundelik", "afet"].map(k => runs[k]).filter(Boolean);
    const focusId = document.activeElement && body.contains(document.activeElement) ? document.activeElement.id : "";
    body.innerHTML = `<div class="atlas-root">
      <div class="atlas-top">
        <label class="ext-field"><span>${esc(t("atlas.ilce"))}</span><select id="atlasIlce">${opt("", "—", !S.ilce)}${ilces.map(i => opt(i.ilce_key, `${i.name} · ${i.mahalle_count}`, i.ilce_key === S.ilce)).join("")}</select></label>
        <label class="ext-field"><span>${esc(t("atlas.mahalle"))}</span><select id="atlasUnit"${list.length ? "" : " disabled"}>${opt("", "—", !S.unit)}${list.map(m => opt(m.unit_id, m.mahalle, m.unit_id === S.unit)).join("")}</select></label>
      </div>
      <label class="atlas-check"><input type="checkbox" id="atlasFollow"${S.follow ? " checked" : ""}> ${esc(t("atlas.follow"))}</label>
      <details class="atlas-eq"${S.sol || S.eqOpen ? " open" : ""}><summary>${esc(t("atlas.equity"))}${S.sol ? ` · ${esc(S.sol)}` : ""}</summary>
        <div class="atlas-top">
          <label class="ext-field"><span>${esc(t("atlas.eq_run"))}</span><select id="atlasRun">${runOpts.map(r => opt(r.run_id, String(r.title || r.run_id).replace(/^full_fur_/, "").replace(/_/g, " "), r.run_id === S.run)).join("")}</select></label>
          <label class="ext-field"><span>${esc(t("atlas.eq_sol"))}</span><input type="text" id="atlasSol" value="${esc(S.sol)}" placeholder="S0007" spellcheck="false" autocomplete="off"></label>
        </div>
        <div class="ext-row"><button type="button" class="ext-btn" id="atlasEqApply">${esc(t("atlas.eq_apply"))}</button>
          ${S.sol ? `<button type="button" class="ext-btn" id="atlasEqClear">${esc(t("atlas.eq_clear"))}</button>` : ""}
          ${S.pending ? `<button type="button" class="ext-btn" id="atlasUseSel">${esc(t("atlas.use_sel", { sol: S.pending.solution_id }))}</button>` : ""}</div>
        <p class="ext-note">${esc(t("atlas.eq_hint"))}</p></details>
      <div class="ext-row">
        <button type="button" class="ext-btn primary" id="atlasCardPdf"${S.unit ? "" : " disabled"}>${esc(t("atlas.card_pdf"))}</button>
        <button type="button" class="ext-btn" id="atlasAtlasPdf"${S.ilce && !(S.job && S.job.status === "running") ? "" : " disabled"}>${esc(t("atlas.atlas_pdf"))}</button>
      </div>
      ${jobHtml()}
      <div class="atlas-card" aria-live="polite">${cardHtml()}</div></div>`;
    bind();
    if (focusId) { const el = body.querySelector(`#${focusId}`); if (el) el.focus(); }
  }
  function jobHtml() {
    const j = S.job; if (!j) return "";
    if (j.status === "error") return `<p class="atlas-err">${esc(t("atlas.job_error", { msg: j.error || "" }))}</p>`;
    if (j.ready) return `<p class="atlas-job">${esc(t("atlas.job_done", { s: fmtN(j.seconds, 1) }))} <a href="${esc(`${API}/jobs/${encodeURIComponent(j.job_id)}/pdf`)}" download>${esc(t("atlas.job_download"))}</a></p>`;
    const p = j.total ? j.done / j.total : 0;
    return `<div class="atlas-job"><span>${esc(t("atlas.job_running", { done: j.done, total: j.total }))}</span>
      <div class="atlas-progress" role="progressbar" aria-valuemin="0" aria-valuemax="${j.total}" aria-valuenow="${j.done}"><i style="width:${(p * 100).toFixed(1)}%"></i></div></div>`;
  }
  function cardHtml() {
    if (S.error) return `<p class="atlas-err">${esc(t("atlas.error", { msg: S.error }))}</p>`;
    const c = S.card;
    if (!c) return `<p class="ext-note">${esc(S.unit ? t("atlas.loading") : t("atlas.pick"))}</p>`;
    const id = c.identity, nd = t("atlas.no_data"), L = lang();
    const ind = c.indicators.map(i => {
      const unit = L === "tr" ? i.unit_tr : i.unit_en;
      const val = i.value === null ? nd : i.kind === "ratio" ? pct(i.value, 1) : `${fmtN(i.value, 2)}${unit && unit !== "0–1" ? ` ${unit}` : ""}`;
      const w = i.percentile === null ? 0 : Math.round(i.percentile * 100);
      return `<tr><th scope="row">${esc(L === "tr" ? i.label_tr : i.label_en)}<small>${esc(t(`atlas.${i.higher_is}`))}</small></th><td class="atlas-num">${esc(val)}</td>
        <td class="atlas-pct" title="${esc(t("atlas.pct_title"))}"><span class="atlas-bar${i.percentile === null ? " na" : ""}"><i style="width:${w}%"></i></span>${esc(pct(i.percentile))}</td></tr>`;
    }).join("");
    const parks = c.parks.slice(0, 8).map(p => `<li><span>${esc(p.name || nd)}</span><small>${esc(p.type || "")} · ${esc(p.area_m2 === null ? nd : `${fmtN(p.area_m2, 0)} m²`)} · ${esc(fmtN(p.distance_m, 0))} m</small></li>`).join("");
    const cands = c.candidates.slice(0, 10).map(x => `<tr><td class="atlas-mono">${esc(x.candidate_id)}</td><td>${esc(kindLabel(x.kind))}</td>
      <td>${esc(x.inside ? t("atlas.inside") : t("atlas.near", { d: fmtN(x.distance_m, 0) }))}</td><td class="atlas-num">${esc(pct(x.freq_gundelik, 1))}</td><td class="atlas-num">${esc(pct(x.freq_afet, 1))}</td></tr>`).join("");
    const eq = c.equity || {};
    let eqHtml = "";
    if (eq.status === "ok") {
      eqHtml = `<table class="ext-table atlas-tbl"><thead><tr><th></th><th>${esc(t("atlas.before"))}</th><th>${esc(t("atlas.after", { sol: eq.solution_id }))}</th><th>${esc(t("atlas.change"))}</th></tr></thead><tbody>
        <tr><th scope="row">${esc(t("atlas.served"))}</th><td class="atlas-num">${esc(pct(eq.share_before, 1))}</td><td class="atlas-num">${esc(pct(eq.share_after, 1))}</td><td class="atlas-num">${esc(eq.d_share_pp === null ? nd : `${fmtN(eq.d_share_pp, 2)} ${L === "tr" ? "yp" : "pp"}`)}</td></tr>
        <tr><th scope="row">${esc(t("atlas.time"))}</th><td class="atlas-num">${esc(eq.time_before_s === null ? nd : `${fmtN(eq.time_before_s, 0)} s`)}</td><td class="atlas-num">${esc(eq.time_after_s === null ? nd : `${fmtN(eq.time_after_s, 0)} s`)}</td><td class="atlas-num">${esc(eq.d_time_s === null ? nd : `${fmtN(eq.d_time_s, 0)} s`)}</td></tr></tbody></table>`;
    } else if (eq.status === "veri_yok") eqHtml = `<p class="ext-note">${esc(t("atlas.eq_na", { reason: eq.reason || "" }))}</p>`;
    const runs = c.runs || {};
    return `<header class="atlas-head"><h4>${esc(id.mahalle)}</h4><span>${esc(id.ilce)}</span></header>
      <dl class="atlas-dl"><dt>${esc(t("atlas.pop"))}</dt><dd>${esc(fmtN(id.pop, 0))}</dd>
        <dt>${esc(t("atlas.area"))}</dt><dd>${esc(id.area_km2 === null ? nd : `${fmtN(id.area_km2, 3)} km²`)}</dd>
        <dt>${esc(t("atlas.density"))}</dt><dd>${esc(id.density_per_km2 === null ? nd : `${fmtN(id.density_per_km2, 0)} / km²`)}</dd>
        <dt>${esc(t("atlas.unit"))}</dt><dd class="atlas-mono">${esc(c.unit_id)}</dd></dl>
      <h5>${esc(t("atlas.indicators"))}</h5><table class="ext-table atlas-tbl atlas-ind"><tbody>${ind}</tbody></table>
      <h5>${esc(t("atlas.parks"))}</h5>${c.parks.length ? `<p class="ext-note">${esc(t("atlas.parks_n", { n: c.parks_count_800, k: Math.min(8, c.parks.length) }))}</p><ul class="atlas-parks">${parks}</ul>` : `<p class="ext-note">${esc(t("atlas.parks_none"))}</p>`}
      <h5>${esc(t("atlas.cands"))}</h5>${c.candidates.length ? `<p class="ext-note">${esc(t("atlas.cands_n", { n: c.candidates_count, i: c.candidates_inside, k: Math.min(10, c.candidates.length) }))}</p>
        <div class="ext-table-wrap"><table class="ext-table atlas-tbl"><thead><tr><th>${esc(t("atlas.cand"))}</th><th>${esc(t("atlas.kind"))}</th><th>${esc(t("atlas.where"))}</th><th>${esc(t("atlas.f_daily"))}</th><th>${esc(t("atlas.f_afet"))}</th></tr></thead><tbody>${cands}</tbody></table></div>
        <p class="ext-note">${esc(t("atlas.freq_note"))}</p>` : `<p class="ext-note">${esc(t("atlas.cands_none"))}</p>`}
      ${eqHtml ? `<h5>${esc(t("atlas.equity"))}</h5>${eqHtml}` : ""}
      <p class="ext-note atlas-mono">${esc(t("atlas.runs", { d: (runs.gundelik && runs.gundelik.run_id) || t("atlas.run_missing"), a: (runs.afet && runs.afet.run_id) || t("atlas.run_missing") }))}</p>`;
  }
  function bind() {
    const q = s => S.panel.body.querySelector(s);
    q("#atlasIlce").addEventListener("change", async e => { S.ilce = e.target.value; S.unit = ""; S.card = null; S.job = null; render(); try { await loadIndex(S.ilce); } catch (err) { S.error = err.message; } render(); });
    q("#atlasUnit").addEventListener("change", e => { if (e.target.value) loadCard(e.target.value); });
    q("#atlasFollow").addEventListener("change", e => { S.follow = e.target.checked; });
    q(".atlas-eq").addEventListener("toggle", e => { S.eqOpen = e.target.open; });
    const run = q("#atlasRun"); if (run) run.addEventListener("change", e => { S.run = e.target.value; });
    q("#atlasEqApply").addEventListener("click", () => { S.sol = q("#atlasSol").value.trim(); if (S.unit) loadCard(S.unit); else render(); });
    q("#atlasSol").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); q("#atlasEqApply").click(); } });
    const clear = q("#atlasEqClear"); if (clear) clear.addEventListener("click", () => { S.sol = ""; if (S.unit) loadCard(S.unit); else render(); });
    const use = q("#atlasUseSel"); if (use) use.addEventListener("click", () => { S.run = S.pending.run_id; S.sol = S.pending.solution_id; if (S.unit) loadCard(S.unit); else render(); });
    q("#atlasCardPdf").addEventListener("click", () => { if (S.unit) window.open(cardUrl("card.pdf", { lang: lang() }), "_blank", "noopener"); });
    q("#atlasAtlasPdf").addEventListener("click", startJob);
  }

  /* ---------------------------------------------------------------- atlas job */
  async function startJob() {
    if (!S.ilce) return;
    clearTimeout(S.jobTimer);
    const payload = { ilce: S.ilce, lang: lang() };
    if (S.run && S.sol) { payload.run_id = S.run; payload.solution_id = S.sol; }
    try { S.job = await ext.api(`${API}/jobs`, { method: "POST", body: payload }); }
    catch (e) { S.job = { status: "error", error: e.message }; render(); return; }
    render(); poll();
  }
  async function poll() {
    if (!S.job || !S.job.job_id) return;
    try { S.job = await ext.api(`${API}/jobs/${encodeURIComponent(S.job.job_id)}`); }
    catch (e) { S.job = { status: "error", error: e.message }; }
    if (S.panel && !S.panel.el.hidden) {
      const holder = S.panel.body.querySelector(".atlas-job, .atlas-err");
      if (holder && S.job.status === "running") holder.outerHTML = jobHtml(); else render();
    }
    if (S.job.status === "running" || S.job.status === "queued") S.jobTimer = setTimeout(poll, 700);
    else if (S.job.ready) ext.toast(t("atlas.job_done", { s: fmtN(S.job.seconds, 1) }));
  }

  /* ---------------------------------------------------------------- selection from the map */
  function centroid(g) {
    if (!g) return null;
    if (g.type === "Point") return g.coordinates;
    const ring = g.type === "Polygon" ? g.coordinates[0] : g.type === "MultiPolygon" ? g.coordinates[0][0] : g.type === "LineString" ? g.coordinates : null;
    if (!ring || !ring.length) return null;
    let x = 0, y = 0; ring.forEach(c => { x += c[0]; y += c[1]; });
    return [x / ring.length, y / ring.length];
  }
  async function onSelect(d) {
    if (!d || !S.follow || !S.opened) return;
    const pr = d.properties || {};
    let unit = typeof pr.unit_id === "string" && pr.unit_id.includes("|") ? pr.unit_id : (pr.ilce_key && pr.mahalle_key ? `${pr.ilce_key}|${pr.mahalle_key}` : "");
    const isMahalle = d.layer === "mahalle" || Boolean(unit);
    const panelOpen = S.panel && !S.panel.el.hidden;
    if (!isMahalle && !panelOpen) return;
    if (!unit) {
      const c = centroid(d.geometry); if (!c) return;
      try { unit = (await ext.api(`${API}/locate?lon=${c[0]}&lat=${c[1]}`)).unit_id; }
      catch (_) { if (panelOpen) ext.toast(t("atlas.locate_none")); return; }
    }
    if (!panelOpen) S.panel.show();
    loadCard(unit);
  }
  ext.on("select", onSelect);
  ext.on("portfolio", d => { if (d && d.run_id && d.solution_id) { S.pending = { run_id: String(d.run_id), solution_id: String(d.solution_id) }; if (S.panel && !S.panel.el.hidden) render(); } });
  ext.on("lang", () => { if (S.panel) render(); });
  ext.on("panel-close", id => { if (id === "atlas") ext.removeByPrefix("ext-atlas"); });

  async function open(args) {
    if (!S.panel) S.panel = ext.panel("atlas", { titleKey: "atlas.title", wide: true, icon: "▤" });
    S.opened = true;
    S.panel.show();
    render();
    S.panel.busy(true);
    try { await loadStatus(); } catch (e) { S.error = e.message; }
    finally { S.panel.busy(false); }
    render();
    const unit = args && args.unit_id;
    if (unit) loadCard(unit); else if (S.card) drawOnMap(S.card);
  }

  ext.register({ id: "atlas", icon: "▤", titleKey: "atlas.title", subtitleKey: "atlas.subtitle",
    keywords: ["atlas", "karne", "mahalle", "neighbourhood", "card", "pdf", "ilçe", "district"], open });
  P.atlas = Object.freeze({ open, state: () => ({ unit: S.unit, ilce: S.ilce, card: S.card, job: S.job }) });
})();
