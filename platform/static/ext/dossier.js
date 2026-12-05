/* PARETİZ ext module: dossier — Karar Dosyası / Decision Dossier.
 *
 * Picks a published run and up to three of its Pareto portfolios, previews which
 * sections can be built, and downloads one A4 PDF or one offline HTML file
 * (cover and provenance, comparison against the front, maps, robustness, equity,
 * phasing, candidate appendix). Portfolios announced with ext.emit("portfolio", …)
 * fill the next free slot. Nothing is ranked or recommended; the choice stays with
 * the user. Backend: /api/v1/ext/dossier/* (api/extensions/dossier.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/dossier";
  const ID = "dossier";
  const MAX = 3;
  const SECTIONS = ["cover", "comparison", "maps", "robustness", "equity", "phasing", "appendix"];

  ext.strings({
    tr: {
      "dossier.title": "Karar Dosyası",
      "dossier.subtitle": "1–3 portföy için PDF, Word ya da çevrimdışı HTML kanıt dosyası",
      "dossier.intro": "Aynı koşudan en çok üç Pareto portföyünü yan yana koyan bir dosya hazırlar: kapak ve köken, cephe karşılaştırması, haritalar, sağlamlık, hakkaniyet, etaplama ve aday eki. Dosya karşılaştırma içindir; portföy seçmez ve sıralamaz.",
      "dossier.run": "Koşu",
      "dossier.run_loading": "Koşular yükleniyor…",
      "dossier.no_runs": "Yayımlanmış koşu yok.",
      "dossier.superseded": "eskimiş",
      "dossier.slots": "Çözümler (en çok 3)",
      "dossier.slot": "{n}. çözüm",
      "dossier.slot_ph": "ör. S0007",
      "dossier.slot_clear": "{n}. çözümü temizle",
      "dossier.slot_ok": "Cephede var · {nc} yeni park, {nu} iyileştirme",
      "dossier.slot_bad": "Bu koşunun cephesinde yok",
      "dossier.slot_dup": "Aynı çözüm iki kez seçildi",
      "dossier.slot_wait": "Cephe yükleniyor…",
      "dossier.slots_hint": "Karar Odası ya da Pareto gezgininde seçilen portföy boş yuvaya kendiliğinden eklenir.",
      "dossier.added": "{sid} karar dosyasına eklendi ({n}. yuva).",
      "dossier.full": "Üç yuva dolu; {sid} eklenmedi. Önce bir yuvayı temizleyin.",
      "dossier.other_run": "{sid} başka bir koşudan geliyor; dosya tek koşunun portföylerini birleştirir. Yuvaları temizleyip yeniden deneyin.",
      "dossier.sections": "Bölümler",
      "dossier.sec.cover": "Kapak ve köken",
      "dossier.sec.comparison": "Yönetici karşılaştırması",
      "dossier.sec.maps": "Haritalar (EPSG:5253)",
      "dossier.sec.robustness": "Sağlamlık",
      "dossier.sec.equity": "Hakkaniyet",
      "dossier.sec.phasing": "Etaplama (3 etap)",
      "dossier.sec.appendix": "Aday eki",
      "dossier.st.ready": "Hazır",
      "dossier.st.partial": "Kısmi",
      "dossier.st.unavailable": "Kurulamaz",
      "dossier.st.pending": "…",
      "dossier.st.detail_equity": "Tahsis dosyası olan çözüm: {d}",
      "dossier.st.detail_phasing": "Etaplanabilir çözüm: {d}",
      "dossier.st.detail_appendix": "{d} aday",
      "dossier.cover_fixed": "Kapak her zaman dahildir.",
      "dossier.lang": "Dosya dili",
      "dossier.pdf": "PDF indir",
      "dossier.html": "HTML indir",
      "dossier.docx": "Word indir",
      "dossier.building": "Hazırlanıyor… {s} sn",
      "dossier.done": "{fmt} hazır ({s} sn).",
      "dossier.done_failed": "{fmt} hazır ({s} sn); kurulamayan bölüm: {list}.",
      "dossier.need_solution": "En az bir geçerli çözüm seçin.",
      "dossier.preview_err": "Ön izleme alınamadı: {msg}",
      "dossier.claim": "Keşifsel ve yayımlanmış kanıt derlemesi; tez sonucu yalnız paretiz_core koşusudur. Maliyet bağıl vekildir.",
      "dossier.portfolios": "{n} portföy · {c} farklı aday"
    },
    en: {
      "dossier.title": "Decision Dossier",
      "dossier.subtitle": "PDF, Word or offline HTML evidence file for 1–3 portfolios",
      "dossier.intro": "Builds one file that sets up to three Pareto portfolios of the same run side by side: cover and provenance, comparison against the front, maps, robustness, equity, phasing and a candidate appendix. The file supports comparison; it neither selects nor ranks portfolios.",
      "dossier.run": "Run",
      "dossier.run_loading": "Loading runs…",
      "dossier.no_runs": "No published run.",
      "dossier.superseded": "superseded",
      "dossier.slots": "Solutions (up to 3)",
      "dossier.slot": "Solution {n}",
      "dossier.slot_ph": "e.g. S0007",
      "dossier.slot_clear": "Clear solution {n}",
      "dossier.slot_ok": "On the front · {nc} new parks, {nu} upgrades",
      "dossier.slot_bad": "Not on this run's front",
      "dossier.slot_dup": "The same solution is selected twice",
      "dossier.slot_wait": "Loading the front…",
      "dossier.slots_hint": "A portfolio selected in the Decision Room or the Pareto explorer fills the next free slot automatically.",
      "dossier.added": "{sid} added to the dossier (slot {n}).",
      "dossier.full": "All three slots are taken; {sid} was not added. Clear a slot first.",
      "dossier.other_run": "{sid} comes from another run; a dossier combines portfolios of one run. Clear the slots and try again.",
      "dossier.sections": "Sections",
      "dossier.sec.cover": "Cover and provenance",
      "dossier.sec.comparison": "Executive comparison",
      "dossier.sec.maps": "Maps (EPSG:5253)",
      "dossier.sec.robustness": "Robustness",
      "dossier.sec.equity": "Equity",
      "dossier.sec.phasing": "Phasing (3 phases)",
      "dossier.sec.appendix": "Candidate appendix",
      "dossier.st.ready": "Ready",
      "dossier.st.partial": "Partial",
      "dossier.st.unavailable": "Cannot build",
      "dossier.st.pending": "…",
      "dossier.st.detail_equity": "Solutions with an allocation file: {d}",
      "dossier.st.detail_phasing": "Solutions that can be phased: {d}",
      "dossier.st.detail_appendix": "{d} candidates",
      "dossier.cover_fixed": "The cover is always included.",
      "dossier.lang": "File language",
      "dossier.pdf": "Download PDF",
      "dossier.html": "Download HTML",
      "dossier.docx": "Download Word",
      "dossier.building": "Preparing… {s} s",
      "dossier.done": "{fmt} ready ({s} s).",
      "dossier.done_failed": "{fmt} ready ({s} s); sections that could not be built: {list}.",
      "dossier.need_solution": "Select at least one valid solution.",
      "dossier.preview_err": "Preview unavailable: {msg}",
      "dossier.claim": "Exploratory compilation of published evidence; the thesis result is the paretiz_core run only. Cost is a relative proxy.",
      "dossier.portfolios": "{n} portfolios · {c} distinct candidates"
    }
  });

  const S = {
    ready: false,
    runs: null,
    runId: "",
    slots: ["", "", ""],
    front: null,        // Map id -> {nc, nu}
    frontFor: "",
    frontLoading: false,
    sections: new Set(SECTIONS),
    docLang: null,
    preview: null,
    previewErr: "",
    busy: null,          // "pdf" | "html" | null
    elapsed: 0,
    status: ""
  };
  let panelApi = null;
  let root = null;
  let previewTimer = 0;
  let previewSeq = 0;
  let tick = 0;

  const isOpen = () => !!(panelApi && !panelApi.el.hidden);
  const docLang = () => S.docLang || (ext.lang() === "en" ? "en" : "tr");

  function slotState(i) {
    const v = (S.slots[i] || "").trim();
    if (!v) return "empty";
    if (S.slots.findIndex(x => (x || "").trim() === v) !== i) return "dup";
    if (!S.front || S.frontFor !== S.runId) return "wait";
    return S.front.has(v) ? "ok" : "bad";
  }
  const validIds = () => S.slots.map((_, i) => slotState(i) === "ok" ? S.slots[i].trim() : null).filter(Boolean);

  /* ---------- data ---------- */
  async function loadRuns() {
    try {
      const data = await ext.api("/api/v1/final-runs");
      const runs = (data.runs || []).filter(r => !r.load_error);
      runs.sort((a, b) => (!!a.superseded - !!b.superseded) || ((b.run_id || "").includes("assembled") - (a.run_id || "").includes("assembled")));
      S.runs = runs;
      if (!S.runId && runs.length) S.runId = runs[0].run_id;
    } catch (e) {
      S.runs = [];
      S.status = t("ext.error", { msg: e.message });
    }
    render();
    if (S.runId) loadFront();
  }

  async function loadFront() {
    const rid = S.runId;
    if (!rid || (S.frontFor === rid && S.front)) { schedulePreview(); return; }
    S.frontLoading = true; S.front = null; S.frontFor = "";
    paintSlots();
    try {
      const f = await ext.api(`/api/v1/final-runs/${encodeURIComponent(rid)}/front`);
      if (rid !== S.runId) return;
      S.front = new Map((f.solutions || []).map(s => [String(s.id), { nc: s.nc || 0, nu: s.nu || 0 }]));
      S.frontFor = rid;
    } catch (e) {
      S.front = new Map(); S.frontFor = rid;
      S.status = t("ext.error", { msg: e.message });
    }
    S.frontLoading = false;
    render();
    schedulePreview();
  }

  function schedulePreview() {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(runPreview, 300);
  }

  async function runPreview() {
    const ids = validIds();
    const seq = ++previewSeq;
    if (!S.runId || !ids.length) { S.preview = null; S.previewErr = ""; paintSections(); return; }
    const q = new URLSearchParams({ run_id: S.runId, solutions: ids.join(","), sections: [...S.sections].join(","), lang: docLang() });
    try {
      const res = await ext.api(`${API}/preview?${q}`);
      if (seq !== previewSeq) return;
      S.preview = res; S.previewErr = "";
      if (panelApi && res.provenance) panelApi.setProvenance(res.provenance);
    } catch (e) {
      if (seq !== previewSeq) return;
      S.preview = null; S.previewErr = e.message;
    }
    paintSections();
  }

  async function download(fmt) {
    const ids = validIds();
    if (!ids.length) { S.status = t("dossier.need_solution"); paintStatus(); return; }
    if (S.busy) return;
    S.busy = fmt; S.elapsed = 0; S.status = "";
    const started = Date.now();
    tick = setInterval(() => { S.elapsed = Math.round((Date.now() - started) / 1000); paintActions(); }, 500);
    paintActions(); paintStatus();
    const q = new URLSearchParams({ run_id: S.runId, solutions: ids.join(","), sections: [...S.sections].join(","), lang: docLang() });
    try {
      const res = await fetch(`${API}/dossier.${fmt}?${q}`);
      if (!res.ok) {
        let msg = res.statusText;
        try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch (_) { /* keep status text */ }
        throw new Error(msg);
      }
      const blob = await res.blob();
      const cd = res.headers.get("Content-Disposition") || "";
      const m = /filename="([^"]+)"/.exec(cd);
      ext.download(m ? m[1] : `paretiz-dossier.${fmt}`, blob);
      const secs = res.headers.get("X-Dossier-Build-Seconds") || String((Date.now() - started) / 1000);
      const failed = (res.headers.get("X-Dossier-Failed-Sections") || "").split(",").filter(Boolean);
      const s = ext.fmt(parseFloat(secs), 1);
      S.status = failed.length
        ? t("dossier.done_failed", { fmt: fmt.toUpperCase(), s, list: failed.map(k => t(`dossier.sec.${k}`)).join(", ") })
        : t("dossier.done", { fmt: fmt.toUpperCase(), s });
    } catch (e) {
      S.status = t("ext.error", { msg: e.message });
    } finally {
      clearInterval(tick);
      S.busy = null;
      paintActions(); paintStatus();
    }
  }

  /* ---------- portfolio events ---------- */
  ext.on("portfolio", d => {
    if (!d || !d.solution_id) return;
    const sid = String(d.solution_id).trim();
    const rid = d.run_id ? String(d.run_id) : S.runId;
    const filled = S.slots.some(x => (x || "").trim());
    if (rid && rid !== S.runId) {
      if (filled) { ext.toast(t("dossier.other_run", { sid })); return; }
      S.runId = rid; S.front = null; S.frontFor = ""; S.preview = null;
    }
    if (S.slots.some(x => (x || "").trim() === sid)) return;
    const i = S.slots.findIndex(x => !(x || "").trim());
    if (i < 0) { ext.toast(t("dossier.full", { sid })); return; }
    S.slots[i] = sid;
    ext.toast(t("dossier.added", { sid, n: i + 1 }));
    if (root) render();
    if (S.ready) loadFront();
  });

  /* ---------- render ---------- */
  function runOptions() {
    if (S.runs === null) return `<option value="">${esc(t("dossier.run_loading"))}</option>`;
    if (!S.runs.length) return `<option value="">${esc(t("dossier.no_runs"))}</option>`;
    const list = S.runs.slice();
    if (S.runId && !list.some(r => r.run_id === S.runId)) list.unshift({ run_id: S.runId });
    return list.map(r => `<option value="${esc(r.run_id)}"${r.run_id === S.runId ? " selected" : ""}>${esc(r.run_id)}${r.superseded ? ` (${esc(t("dossier.superseded"))})` : ""}</option>`).join("");
  }

  function slotNote(i) {
    const st = slotState(i);
    if (st === "empty") return "";
    if (st === "dup") return t("dossier.slot_dup");
    if (st === "wait") return t("dossier.slot_wait");
    if (st === "bad") return t("dossier.slot_bad");
    const m = S.front.get(S.slots[i].trim()) || {};
    return t("dossier.slot_ok", { nc: m.nc || 0, nu: m.nu || 0 });
  }

  function render() {
    if (!panelApi) return;
    const lang = docLang();
    panelApi.body.innerHTML = `<div class="dossier-root">
      <p class="dossier-intro">${esc(t("dossier.intro"))}</p>
      <label class="dossier-field"><span class="dossier-lbl">${esc(t("dossier.run"))}</span>
        <select class="dossier-run" data-role="run">${runOptions()}</select></label>
      <fieldset class="dossier-box"><legend>${esc(t("dossier.slots"))}</legend>
        ${S.slots.map((v, i) => `<div class="dossier-slot" data-slot="${i}">
          <span class="dossier-slot-n" aria-hidden="true">${i + 1}</span>
          <input type="text" class="dossier-slot-in" data-role="slot" data-i="${i}" value="${esc(v)}" spellcheck="false" autocomplete="off"
            placeholder="${esc(t("dossier.slot_ph"))}" aria-label="${esc(t("dossier.slot", { n: i + 1 }))}" aria-describedby="dossier-note-${i}">
          <button type="button" class="dossier-x" data-role="clear" data-i="${i}" aria-label="${esc(t("dossier.slot_clear", { n: i + 1 }))}">×</button>
          <span class="dossier-note" id="dossier-note-${i}" data-st="${slotState(i)}">${esc(slotNote(i))}</span>
        </div>`).join("")}
        <p class="dossier-hint">${esc(t("dossier.slots_hint"))}</p>
      </fieldset>
      <fieldset class="dossier-box"><legend>${esc(t("dossier.sections"))}</legend>
        <ul class="dossier-secs" data-role="secs"></ul>
        <p class="dossier-hint" data-role="secs-sum"></p>
      </fieldset>
      <div class="dossier-row" role="group" aria-label="${esc(t("dossier.lang"))}">
        <span class="dossier-lbl">${esc(t("dossier.lang"))}</span>
        <span class="dossier-chips">
          <button type="button" class="dossier-chip" data-role="lang" data-lang="tr" aria-pressed="${lang === "tr"}">TR</button>
          <button type="button" class="dossier-chip" data-role="lang" data-lang="en" aria-pressed="${lang === "en"}">EN</button>
        </span>
      </div>
      <div class="dossier-actions" data-role="actions"></div>
      <p class="dossier-status" data-role="status" aria-live="polite"></p>
      <p class="dossier-claim">${esc(t("dossier.claim"))}</p>
    </div>`;
    root = panelApi.body.querySelector(".dossier-root");
    paintSections(); paintActions(); paintStatus();
  }

  function paintSlots() {
    if (!root) return;
    S.slots.forEach((_, i) => {
      const note = root.querySelector(`#dossier-note-${i}`);
      if (note) { note.dataset.st = slotState(i); note.textContent = slotNote(i); }
    });
  }

  function paintSections() {
    if (!root) return;
    const ul = root.querySelector("[data-role=secs]");
    if (!ul) return;
    const pv = S.preview && S.preview.sections;
    ul.innerHTML = SECTIONS.map(k => {
      const item = pv && pv[k];
      const st = item ? item.status : (validIds().length ? "pending" : "");
      let detail = "";
      if (item && item.detail) {
        if (k === "equity") detail = t("dossier.st.detail_equity", { d: item.detail });
        else if (k === "phasing") detail = t("dossier.st.detail_phasing", { d: item.detail });
        else if (k === "appendix") detail = t("dossier.st.detail_appendix", { d: item.detail });
        else if (item.status === "unavailable") detail = item.detail;
      }
      const fixed = k === "cover";
      return `<li class="dossier-sec">
        <label><input type="checkbox" data-role="sec" value="${k}"${S.sections.has(k) ? " checked" : ""}${fixed ? " disabled" : ""}>
          <span>${esc(t(`dossier.sec.${k}`))}</span></label>
        ${st ? `<span class="dossier-badge" data-st="${esc(st)}" title="${esc(detail)}">${esc(t(`dossier.st.${st}`))}</span>` : ""}
        ${detail ? `<small class="dossier-detail">${esc(detail)}</small>` : ""}
      </li>`;
    }).join("");
    const sum = root.querySelector("[data-role=secs-sum]");
    if (sum) {
      if (S.previewErr) { sum.textContent = t("dossier.preview_err", { msg: S.previewErr }); sum.dataset.err = "1"; }
      else if (S.preview) { sum.textContent = t("dossier.portfolios", { n: S.preview.solutions.length, c: S.preview.n_candidates }) + " · " + t("dossier.cover_fixed"); delete sum.dataset.err; }
      else { sum.textContent = t("dossier.cover_fixed"); delete sum.dataset.err; }
    }
  }

  function paintActions() {
    if (!root) return;
    const box = root.querySelector("[data-role=actions]");
    if (!box) return;
    const none = !validIds().length;
    const btn = fmt => {
      const busy = S.busy === fmt;
      const label = busy ? t("dossier.building", { s: S.elapsed }) : t(`dossier.${fmt}`);
      return `<button type="button" class="ext-btn${fmt === "pdf" ? " primary" : ""} dossier-dl" data-role="dl" data-fmt="${fmt}"
        ${none || S.busy ? "disabled" : ""} aria-busy="${busy}">${esc(label)}</button>`;
    };
    box.innerHTML = btn("pdf") + btn("docx") + btn("html");
  }

  function paintStatus() {
    if (!root) return;
    const el = root.querySelector("[data-role=status]");
    if (el) el.textContent = S.status || "";
  }

  /* ---------- events ---------- */
  function bind() {
    const body = panelApi.body;
    if (body.dataset.bound) return;
    body.dataset.bound = "1";
    body.addEventListener("change", ev => {
      const el = ev.target;
      if (el.dataset.role === "run") {
        S.runId = el.value; S.front = null; S.frontFor = ""; S.preview = null; S.status = "";
        render(); loadFront();
      } else if (el.dataset.role === "sec") {
        if (el.checked) S.sections.add(el.value); else S.sections.delete(el.value);
        S.sections.add("cover");
        schedulePreview();
      }
    });
    body.addEventListener("input", ev => {
      const el = ev.target;
      if (el.dataset.role !== "slot") return;
      S.slots[+el.dataset.i] = el.value.replace(/[\s,]+/g, "");
      if (el.value !== S.slots[+el.dataset.i]) el.value = S.slots[+el.dataset.i];
      paintSlots(); paintActions(); schedulePreview();
    });
    body.addEventListener("click", ev => {
      const el = ev.target.closest("[data-role]");
      if (!el) return;
      const role = el.dataset.role;
      if (role === "clear") {
        S.slots[+el.dataset.i] = "";
        render(); schedulePreview();
      } else if (role === "lang") {
        S.docLang = el.dataset.lang;
        root.querySelectorAll("[data-role=lang]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lang === S.docLang)));
        schedulePreview();
      } else if (role === "dl") {
        download(el.dataset.fmt);
      }
    });
  }

  ext.on("lang", () => { if (root) render(); });

  function open() {
    panelApi = ext.panel(ID, { titleKey: "dossier.title", icon: "▤" });
    panelApi.el.classList.add("dossier-panel");
    bind();
    render();
    panelApi.show();
    if (!S.ready) { S.ready = true; loadRuns(); }
    else if (S.runId) loadFront();
  }

  ext.register({
    id: ID,
    icon: "▤",
    titleKey: "dossier.title",
    subtitleKey: "dossier.subtitle",
    keywords: ["karar dosyası", "dosya", "rapor", "pdf", "html", "dossier", "report", "portföy", "karşılaştırma"],
    open
  });
})();
