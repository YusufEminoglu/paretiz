/* PARETİZ ext module: deck — Sunum Destesi / Slide Deck.
 *
 * Picks a published run and up to three of its Pareto portfolios and downloads one
 * editable 16:9 PowerPoint file for meetings: title and claim line, status quo,
 * front with the portfolios marked, one map per portfolio, robustness, equity,
 * budget–benefit, phasing, implementability, method and limits. Every slide has
 * speaker notes naming its sources. Portfolios announced with ext.emit("portfolio", …)
 * fill the next free slot. Nothing is ranked or recommended; the choice stays with
 * the user. Backend: /api/v1/ext/deck/* (api/extensions/deck.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/deck";
  const ID = "deck";
  const MAX = 3;

  ext.strings({
    tr: {
      "deck.title": "Sunum Destesi",
      "deck.subtitle": "Toplantılar için 1–3 portföyün düzenlenebilir PowerPoint destesi",
      "deck.intro": "Aynı koşudan en çok üç portföy için 16:9 düzenlenebilir bir sunum hazırlar: mevcut durum, cephe, portföy haritaları, sağlamlık, hakkaniyet, bütçe–kazanç, etaplama, uygulanabilirlik ve yöntem sınırları. Her slaytın konuşmacı notunda sayıların kaynağı yazılıdır.",
      "deck.run": "Koşu",
      "deck.run_loading": "Koşular yükleniyor…",
      "deck.no_runs": "Yayımlanmış koşu yok.",
      "deck.superseded": "eskimiş",
      "deck.slots": "Portföyler (en çok 3)",
      "deck.slot": "{n}. portföy",
      "deck.slot_ph": "ör. S0850",
      "deck.slot_clear": "{n}. portföyü temizle",
      "deck.slot_ok": "Cephede var · {nc} yeni park, {nu} iyileştirme",
      "deck.slot_bad": "Bu koşunun cephesinde yok",
      "deck.slot_dup": "Aynı portföy iki kez seçildi",
      "deck.slot_wait": "Cephe yükleniyor…",
      "deck.slots_hint": "Karar Odası'nda ya da öteki araçlarda seçilen portföy boş yuvaya kendiliğinden eklenir.",
      "deck.added": "{sid} sunum destesine eklendi ({n}. yuva).",
      "deck.full": "Üç yuva dolu; {sid} eklenmedi. Önce bir yuvayı temizleyin.",
      "deck.other_run": "{sid} başka bir koşudan geliyor; deste tek koşunun portföylerini birleştirir. Yuvaları temizleyip yeniden deneyin.",
      "deck.lang": "Deste dili",
      "deck.download": "PPTX indir",
      "deck.building": "Hazırlanıyor… {s} sn",
      "deck.need_solution": "En az bir geçerli portföy seçin.",
      "deck.done": "Deste indirildi: {n} slayt, {s} sn.",
      "deck.done_failed": "Deste indirildi: {n} slayt, {s} sn. Kurulamayan bölümler: {list} (nedeni slaytta yazılı).",
      "deck.claim": "Deste keşifsel bir karar destek çıktısıdır; portföyler Pareto yaklaşımından gelir, hiçbiri öne çıkarılmaz. Q göreli maliyet göstergesidir, TL değildir.",
      "deck.sec.title": "Kapak",
      "deck.sec.status_quo": "Mevcut durum",
      "deck.sec.front": "Cephe ve seçilen portföyler",
      "deck.sec.maps": "Portföy haritaları",
      "deck.sec.robustness": "Sağlamlık",
      "deck.sec.equity": "Hakkaniyet",
      "deck.sec.budget": "Bütçe–kazanç",
      "deck.sec.phasing": "Etaplama",
      "deck.sec.feasible": "Uygulanabilirlik",
      "deck.sec.method": "Yöntem ve sınırlar"
    },
    en: {
      "deck.title": "Slide Deck",
      "deck.subtitle": "Editable PowerPoint deck of 1–3 portfolios for meetings",
      "deck.intro": "Prepares an editable 16:9 deck for up to three portfolios of the same run: status quo, front, portfolio maps, robustness, equity, budget and benefit, phasing, implementability and method limits. Each slide's speaker notes name the sources of its numbers.",
      "deck.run": "Run",
      "deck.run_loading": "Loading runs…",
      "deck.no_runs": "No published run.",
      "deck.superseded": "superseded",
      "deck.slots": "Portfolios (up to 3)",
      "deck.slot": "Portfolio {n}",
      "deck.slot_ph": "e.g. S0850",
      "deck.slot_clear": "Clear portfolio {n}",
      "deck.slot_ok": "On the front · {nc} new parks, {nu} upgrades",
      "deck.slot_bad": "Not on this run's front",
      "deck.slot_dup": "Same portfolio picked twice",
      "deck.slot_wait": "Loading the front…",
      "deck.slots_hint": "A portfolio picked in the Decision Room or another tool fills the next free slot.",
      "deck.added": "{sid} added to the slide deck (slot {n}).",
      "deck.full": "All three slots are full; {sid} was not added. Clear a slot first.",
      "deck.other_run": "{sid} comes from another run; a deck combines portfolios of one run. Clear the slots and try again.",
      "deck.lang": "Deck language",
      "deck.download": "Download PPTX",
      "deck.building": "Preparing… {s} s",
      "deck.need_solution": "Pick at least one valid portfolio.",
      "deck.done": "Deck downloaded: {n} slides, {s} s.",
      "deck.done_failed": "Deck downloaded: {n} slides, {s} s. Sections not built: {list} (the reason is on the slide).",
      "deck.claim": "The deck is an exploratory decision-support output; portfolios come from a Pareto approximation and none is singled out. Q is a relative cost proxy, not Turkish lira.",
      "deck.sec.title": "Title slide",
      "deck.sec.status_quo": "Status quo",
      "deck.sec.front": "Front and selected portfolios",
      "deck.sec.maps": "Portfolio maps",
      "deck.sec.robustness": "Robustness",
      "deck.sec.equity": "Equity",
      "deck.sec.budget": "Budget and benefit",
      "deck.sec.phasing": "Phasing",
      "deck.sec.feasible": "Implementability",
      "deck.sec.method": "Method and limits"
    }
  });

  const S = { ready: false, runs: null, runId: "", slots: ["", "", ""], front: null, frontFor: "", docLang: null, busy: false, elapsed: 0, status: "" };
  let panelApi = null;
  let root = null;
  let tick = 0;
  const docLang = () => S.docLang || (ext.lang() === "en" ? "en" : "tr");

  function slotState(i) {
    const v = (S.slots[i] || "").trim();
    if (!v) return "empty";
    if (S.slots.findIndex(x => (x || "").trim() === v) !== i) return "dup";
    if (!S.front || S.frontFor !== S.runId) return "wait";
    return S.front.has(v) ? "ok" : "bad";
  }
  const validIds = () => S.slots.map((_, i) => slotState(i) === "ok" ? S.slots[i].trim() : null).filter(Boolean);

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
    if (!rid || (S.frontFor === rid && S.front)) return;
    S.front = null; S.frontFor = "";
    paintSlots();
    try {
      const f = await ext.api(`/api/v1/final-runs/${encodeURIComponent(rid)}/front`);
      if (rid !== S.runId) return;
      S.front = new Map((f.solutions || []).map(s => [String(s.id), { nc: s.nc || 0, nu: s.nu || 0 }]));
    } catch (e) {
      S.front = new Map();
      S.status = t("ext.error", { msg: e.message });
    }
    S.frontFor = rid;
    paintSlots(); paintActions(); paintStatus();
  }

  async function download() {
    const ids = validIds();
    if (!ids.length) { S.status = t("deck.need_solution"); paintStatus(); return; }
    if (S.busy) return;
    S.busy = true; S.elapsed = 0; S.status = "";
    const started = Date.now();
    tick = setInterval(() => { S.elapsed = Math.round((Date.now() - started) / 1000); paintActions(); }, 500);
    paintActions(); paintStatus();
    const q = new URLSearchParams({ run_id: S.runId, solutions: ids.join(","), lang: docLang() });
    try {
      const res = await fetch(`${API}/deck.pptx?${q}`);
      if (!res.ok) {
        let msg = res.statusText;
        try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch (_) { /* keep status text */ }
        throw new Error(msg);
      }
      const blob = await res.blob();
      const m = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "");
      ext.download(m ? m[1] : "paretiz-sunum.pptx", blob);
      const s = ext.fmt(parseFloat(res.headers.get("X-Deck-Build-Seconds") || String((Date.now() - started) / 1000)), 1);
      const n = res.headers.get("X-Deck-Slides") || "";
      const failed = (res.headers.get("X-Deck-Failed-Sections") || "").split(",").filter(Boolean);
      S.status = failed.length ? t("deck.done_failed", { n, s, list: failed.map(k => t(`deck.sec.${k}`)).join(", ") }) : t("deck.done", { n, s });
    } catch (e) {
      S.status = t("ext.error", { msg: e.message });
    } finally {
      clearInterval(tick);
      S.busy = false;
      paintActions(); paintStatus();
    }
  }

  ext.on("portfolio", d => {
    if (!d || !d.solution_id) return;
    const sid = String(d.solution_id).trim();
    const rid = d.run_id ? String(d.run_id) : S.runId;
    const filled = S.slots.some(x => (x || "").trim());
    if (rid && rid !== S.runId) {
      if (filled) { ext.toast(t("deck.other_run", { sid })); return; }
      S.runId = rid; S.front = null; S.frontFor = "";
    }
    if (S.slots.some(x => (x || "").trim() === sid)) return;
    const i = S.slots.findIndex(x => !(x || "").trim());
    if (i < 0) { ext.toast(t("deck.full", { sid })); return; }
    S.slots[i] = sid;
    ext.toast(t("deck.added", { sid, n: i + 1 }));
    if (root) render();
    if (S.ready) loadFront();
  });

  function runOptions() {
    if (S.runs === null) return `<option value="">${esc(t("deck.run_loading"))}</option>`;
    if (!S.runs.length) return `<option value="">${esc(t("deck.no_runs"))}</option>`;
    const list = S.runs.slice();
    if (S.runId && !list.some(r => r.run_id === S.runId)) list.unshift({ run_id: S.runId });
    return list.map(r => `<option value="${esc(r.run_id)}"${r.run_id === S.runId ? " selected" : ""}>${esc(r.run_id)}${r.superseded ? ` (${esc(t("deck.superseded"))})` : ""}</option>`).join("");
  }

  function slotNote(i) {
    const st = slotState(i);
    if (st === "empty") return "";
    if (st === "ok") { const m = S.front.get(S.slots[i].trim()) || {}; return t("deck.slot_ok", { nc: m.nc || 0, nu: m.nu || 0 }); }
    return t(`deck.slot_${st}`);
  }

  function render() {
    if (!panelApi) return;
    const lang = docLang();
    panelApi.body.innerHTML = `<div class="deck-root">
      <p class="deck-intro">${esc(t("deck.intro"))}</p>
      <label class="deck-field"><span class="deck-lbl">${esc(t("deck.run"))}</span>
        <select class="deck-run" data-role="run">${runOptions()}</select></label>
      <fieldset class="deck-box"><legend>${esc(t("deck.slots"))}</legend>
        ${S.slots.map((v, i) => `<div class="deck-slot">
          <span class="deck-slot-n" aria-hidden="true">${i + 1}</span>
          <input type="text" class="deck-slot-in" data-role="slot" data-i="${i}" value="${esc(v)}" spellcheck="false" autocomplete="off"
            placeholder="${esc(t("deck.slot_ph"))}" aria-label="${esc(t("deck.slot", { n: i + 1 }))}" aria-describedby="deck-note-${i}">
          <button type="button" class="deck-x" data-role="clear" data-i="${i}" aria-label="${esc(t("deck.slot_clear", { n: i + 1 }))}">×</button>
          <span class="deck-note" id="deck-note-${i}" data-st="${slotState(i)}">${esc(slotNote(i))}</span>
        </div>`).join("")}
        <p class="deck-hint">${esc(t("deck.slots_hint"))}</p>
      </fieldset>
      <div class="deck-row" role="group" aria-label="${esc(t("deck.lang"))}">
        <span class="deck-lbl">${esc(t("deck.lang"))}</span>
        <span class="deck-chips">
          <button type="button" class="deck-chip" data-role="lang" data-lang="tr" aria-pressed="${lang === "tr"}">TR</button>
          <button type="button" class="deck-chip" data-role="lang" data-lang="en" aria-pressed="${lang === "en"}">EN</button>
        </span>
      </div>
      <div class="deck-actions" data-role="actions"></div>
      <p class="deck-status" data-role="status" aria-live="polite"></p>
      <p class="deck-claim">${esc(t("deck.claim"))}</p>
    </div>`;
    root = panelApi.body.querySelector(".deck-root");
    paintActions(); paintStatus();
  }

  function paintSlots() {
    if (!root) return;
    S.slots.forEach((_, i) => {
      const note = root.querySelector(`#deck-note-${i}`);
      if (note) { note.dataset.st = slotState(i); note.textContent = slotNote(i); }
    });
  }

  function paintActions() {
    if (!root) return;
    const box = root.querySelector("[data-role=actions]");
    if (!box) return;
    const label = S.busy ? t("deck.building", { s: S.elapsed }) : t("deck.download");
    box.innerHTML = `<button type="button" class="ext-btn primary deck-dl" data-role="dl" ${!validIds().length || S.busy ? "disabled" : ""}
      aria-busy="${S.busy}">${esc(label)}</button>`;
  }

  function paintStatus() {
    if (!root) return;
    const el = root.querySelector("[data-role=status]");
    if (el) el.textContent = S.status || "";
  }

  function bind() {
    const body = panelApi.body;
    if (body.dataset.bound) return;
    body.dataset.bound = "1";
    body.addEventListener("change", ev => {
      const el = ev.target;
      if (el.dataset.role === "run") {
        S.runId = el.value; S.front = null; S.frontFor = ""; S.status = "";
        render(); loadFront();
      }
    });
    body.addEventListener("input", ev => {
      const el = ev.target;
      if (el.dataset.role !== "slot") return;
      S.slots[+el.dataset.i] = el.value.replace(/[\s,]+/g, "");
      if (el.value !== S.slots[+el.dataset.i]) el.value = S.slots[+el.dataset.i];
      paintSlots(); paintActions();
    });
    body.addEventListener("click", ev => {
      const el = ev.target.closest("[data-role]");
      if (!el) return;
      const role = el.dataset.role;
      if (role === "clear") {
        S.slots[+el.dataset.i] = "";
        render();
      } else if (role === "lang") {
        S.docLang = el.dataset.lang;
        root.querySelectorAll("[data-role=lang]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lang === S.docLang)));
      } else if (role === "dl") {
        download();
      }
    });
  }

  ext.on("lang", () => { if (root) render(); });

  function open() {
    panelApi = ext.panel(ID, { titleKey: "deck.title", icon: "▭" });
    panelApi.el.classList.add("deck-panel");
    bind();
    render();
    panelApi.show();
    if (!S.ready) { S.ready = true; loadRuns(); }
    else if (S.runId) loadFront();
  }

  ext.register({
    id: ID,
    icon: "▭",
    titleKey: "deck.title",
    subtitleKey: "deck.subtitle",
    keywords: ["sunum", "deste", "slayt", "powerpoint", "pptx", "toplantı", "presentation", "slides", "deck", "meeting", "portföy"],
    open
  });
})();
