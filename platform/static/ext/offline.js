/* PARETİZ ext module: offline — Çevrimdışı Pano (Offline Dashboard).
 *
 * Picks one published run and 1–3 of its portfolios (slots also fill from
 * ext.on("portfolio")) and downloads a single self-contained HTML file from
 * /api/v1/ext/offline/dashboard.html: inlined MapLibre and ECharts, a vector map
 * with no tiles, portfolio switcher, candidate popups, objective table, front
 * scatter, equity summary where the allocation is published, claim boundary and
 * provenance. The file opens from disk or e-mail without a network connection.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const ID = "offline";
  const API = "/api/v1/ext/offline";
  const SLOTS = 3;
  const SID_RE = /^S\d{1,6}$/;

  ext.strings({
    tr: {
      "offline.title": "Çevrimdışı Pano",
      "offline.subtitle": "1–3 portföy için ağsız açılan tek HTML dosyası",
      "offline.intro": "Seçilen portföyler için tek bir HTML dosyası üretilir. Dosya internet bağlantısı olmadan, diskten ya da e-posta ekinden açılır: harita, portföy karşılaştırması, cephe grafiği, hakkaniyet özeti ve köken bilgisi dosyanın içindedir.",
      "offline.run": "Koşu",
      "offline.mode.gundelik": "Gündelik",
      "offline.mode.afet": "Afet",
      "offline.slot": "Portföy {n}",
      "offline.slot_ph": "S0007",
      "offline.lang": "Dosyanın açılış dili",
      "offline.lang.tr": "Türkçe",
      "offline.lang.en": "İngilizce",
      "offline.download": "HTML indir",
      "offline.building": "Dosya hazırlanıyor… (ilk derleme birkaç saniye sürebilir)",
      "offline.done": "{name} indirildi · {mb} MB",
      "offline.need": "En az bir geçerli çözüm kimliği girin (S0007 gibi).",
      "offline.bad": "Geçersiz kimlik: {id}",
      "offline.from_portfolio": "Seçili portföy boş yuvaya eklendi: {sid}",
      "offline.other_run": "Gelen portföy başka bir koşudan; koşu seçimi buna göre değişti.",
      "offline.clear": "Temizle",
      "offline.note": "Hakkaniyet özeti yalnız tahsis dosyası yayımlanmış çözümler için dosyaya girer; diğerlerinde Veri yok yazılır. Dosya sınırı 15 MB."
    },
    en: {
      "offline.title": "Offline Dashboard",
      "offline.subtitle": "A single HTML file for 1–3 portfolios that opens without a network",
      "offline.intro": "A single HTML file is built for the chosen portfolios. It opens from disk or an e-mail attachment without an internet connection: the map, portfolio comparison, front chart, equity summary and provenance are all inside the file.",
      "offline.run": "Run",
      "offline.mode.gundelik": "Everyday",
      "offline.mode.afet": "Disaster",
      "offline.slot": "Portfolio {n}",
      "offline.slot_ph": "S0007",
      "offline.lang": "Opening language of the file",
      "offline.lang.tr": "Turkish",
      "offline.lang.en": "English",
      "offline.download": "Download HTML",
      "offline.building": "Preparing the file… (the first build can take a few seconds)",
      "offline.done": "{name} downloaded · {mb} MB",
      "offline.need": "Enter at least one valid solution id (such as S0007).",
      "offline.bad": "Invalid id: {id}",
      "offline.from_portfolio": "The selected portfolio was added to a free slot: {sid}",
      "offline.other_run": "The incoming portfolio is from another run; the run selection changed accordingly.",
      "offline.clear": "Clear",
      "offline.note": "The equity summary enters the file only for solutions whose allocation file is published; the others read No data. File limit 15 MB."
    }
  });

  const S = { runs: [], runId: null, slots: ["", "", ""], lang: null, busy: false, msg: null, err: null };
  let panelApi = null, root = null;

  async function loadRuns() {
    try {
      const r = await ext.api("/api/v1/ext/decide/runs");
      S.runs = (r.runs || []).filter(x => !x.superseded);
      if (!S.runId) S.runId = r.default_run_id || (S.runs[0] && S.runs[0].run_id);
    } catch (e) { S.err = e.message; }
    render();
  }

  function render() {
    if (!root) return;
    const lang = S.lang || ext.lang();
    const runOpts = S.runs.map(r => `<option value="${esc(r.run_id)}"${r.run_id === S.runId ? " selected" : ""}>${esc((r.mode ? `${t(`offline.mode.${r.mode}`)} · ` : "") + r.run_id)}</option>`).join("");
    root.innerHTML = `
      <p class="off-intro">${esc(t("offline.intro"))}</p>
      <label class="off-field"><span>${esc(t("offline.run"))}</span><select class="off-run">${runOpts}</select></label>
      <div class="off-slots">${S.slots.map((v, i) => `<label class="off-field"><span>${esc(t("offline.slot", { n: i + 1 }))}</span>
        <input type="text" class="off-slot" data-i="${i}" value="${esc(v)}" placeholder="${esc(i === 0 ? t("offline.slot_ph") : "")}" spellcheck="false" autocomplete="off"></label>`).join("")}</div>
      <div class="off-row">
        <label class="off-field"><span>${esc(t("offline.lang"))}</span><select class="off-lang">
          <option value="tr"${lang === "tr" ? " selected" : ""}>${esc(t("offline.lang.tr"))}</option>
          <option value="en"${lang === "en" ? " selected" : ""}>${esc(t("offline.lang.en"))}</option></select></label>
        <button type="button" class="off-btn" data-off="clear">${esc(t("offline.clear"))}</button>
        <button type="button" class="off-btn primary" data-off="dl"${S.busy ? " disabled" : ""}>${esc(t("offline.download"))}</button>
      </div>
      <p class="off-status" aria-live="polite">${S.busy ? esc(t("offline.building")) : S.err ? `<span class="off-err">${esc(t("ext.error", { msg: S.err }))}</span>` : S.msg ? esc(S.msg) : ""}</p>
      <p class="off-note">${esc(t("offline.note"))}</p>`;
  }

  function sids() {
    const out = [];
    for (const raw of S.slots) {
      const v = String(raw || "").trim().toUpperCase();
      if (!v) continue;
      if (!SID_RE.test(v)) throw new Error(t("offline.bad", { id: v }));
      if (!out.includes(v)) out.push(v);
    }
    if (!out.length) throw new Error(t("offline.need"));
    return out;
  }

  async function download() {
    let list;
    try { list = sids(); } catch (e) { S.err = e.message; S.msg = null; render(); return; }
    S.busy = true; S.err = null; S.msg = null; render(); if (panelApi) panelApi.busy(true);
    try {
      const q = new URLSearchParams({ run_id: S.runId || "", solutions: list.join(","), lang: S.lang || ext.lang() });
      const res = await fetch(`${API}/dashboard.html?${q}`);
      if (!res.ok) {
        let detail = res.statusText; try { const j = await res.json(); if (typeof j.detail === "string") detail = j.detail; } catch (_) { /* keep status text */ }
        throw new Error(detail);
      }
      const blob = await res.blob();
      const cd = res.headers.get("Content-Disposition") || "";
      const m = /filename="([^"]+)"/.exec(cd);
      const name = m ? m[1] : `paretiz_pano_${list.join("-")}.html`;
      ext.download(name, blob, "text/html");
      S.msg = t("offline.done", { name, mb: (blob.size / 1048576).toLocaleString(P.locale ? P.locale() : undefined, { maximumFractionDigits: 1 }) });
    } catch (e) { S.err = e.message; }
    finally { S.busy = false; if (panelApi) panelApi.busy(false); render(); }
  }

  function bind() {
    if (root) return;
    root = document.createElement("div"); root.className = "off-root"; panelApi.body.appendChild(root);
    root.addEventListener("input", ev => { if (ev.target.classList.contains("off-slot")) S.slots[+ev.target.dataset.i] = ev.target.value; });
    root.addEventListener("change", ev => {
      if (ev.target.classList.contains("off-run")) S.runId = ev.target.value;
      else if (ev.target.classList.contains("off-lang")) S.lang = ev.target.value;
    });
    root.addEventListener("click", ev => {
      const act = ev.target.closest("[data-off]")?.dataset.off;
      if (act === "dl") download();
      else if (act === "clear") { S.slots = ["", "", ""]; S.msg = null; S.err = null; render(); }
    });
    root.addEventListener("keydown", ev => { if (ev.key === "Enter" && ev.target.classList.contains("off-slot")) { ev.preventDefault(); download(); } });
  }

  ext.on("portfolio", d => {
    if (!d || !d.solution_id) return;
    const sid = String(d.solution_id).toUpperCase();
    if (d.run_id && S.runId && d.run_id !== S.runId) {
      S.runId = String(d.run_id); S.slots = [sid, "", ""];
      if (root && panelApi && !panelApi.el.hidden) ext.toast(t("offline.other_run"));
    } else if (!S.slots.map(x => x.trim().toUpperCase()).includes(sid)) {
      const free = S.slots.findIndex(x => !x.trim());
      S.slots[free >= 0 ? free : SLOTS - 1] = sid;
      if (!S.runId && d.run_id) S.runId = String(d.run_id);
    }
    S.msg = t("offline.from_portfolio", { sid }); S.err = null;
    if (root) render();
  });
  ext.on("lang", () => { if (root) render(); });

  function open() {
    panelApi = ext.panel(ID, { titleKey: "offline.title", icon: "⤓" });
    panelApi.el.classList.add("off-panel");
    bind(); panelApi.show(); render();
    if (!S.runs.length) loadRuns();
  }

  ext.register({ id: ID, icon: "⤓", titleKey: "offline.title", subtitleKey: "offline.subtitle",
    keywords: ["çevrimdışı", "offline", "html", "pano", "dashboard", "paylaş", "share", "e-posta", "email", "portföy"], open });
})();
