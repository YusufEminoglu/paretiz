/* PARETİZ ext module: flow — ties the extension tools to the five-step decision workflow.
 *
 * 1. "Bu adımın araçları": a chip row inside the AKTİF GÖREV card (#decisionOverview) listing the
 *    registered ext tools that belong to the active task (Keşfet, Teşhis, Üret, Karşılaştır, Doğrula).
 *    The active task is read from the top navigation (button.top-nav-active[data-module]) through a
 *    MutationObserver on its class attributes; app.js is not modified.
 * 2. "Portföy bağlamı": a pill at the top of the map showing the portfolio announced with
 *    ext.emit("portfolio", {run_id, solution_id, candidate_ids}); click reopens Karar Odası, × clears it.
 * 3. A one-time, dismissible "Yeni araçlar" hint next to the Keşifsel Araçlar button (localStorage flag).
 * Nothing here computes or ranks anything; it only links existing tools.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;

  const STEP_TOOLS = {
    scene: ["importer", "measure", "atlas", "mapux-thematic", "multimap"],
    mahalle: ["standards", "spatial", "radial", "shade", "atlas"],
    pilot: ["sites", "whatif", "disrupt", "coolwalk"],
    compare: ["decide", "robust", "equity", "multimap"],
    gates: ["dossier", "phasing", "story", "notes"]
  };
  const PORTFOLIO_KEY = "paretiz.flow.portfolio";
  const HINT_KEY = "paretiz.flow.hint_seen.v1";
  const lsGet = k => { try { return window.localStorage.getItem(k); } catch (_) { return null; } };
  const lsSet = (k, v) => { try { window.localStorage.setItem(k, v); } catch (_) { /* private mode */ } };
  const lsDel = k => { try { window.localStorage.removeItem(k); } catch (_) { /* private mode */ } };

  ext.strings({
    tr: {
      "flow.tools_title": "Bu adımın araçları",
      "flow.tools_aria": "{step} adımının keşifsel araçları",
      "flow.none": "Bu adım için yüklü araç yok.",
      "flow.open_tool": "{tool} aracını aç",
      "flow.step.scene": "Keşfet",
      "flow.step.mahalle": "Teşhis",
      "flow.step.pilot": "Üret",
      "flow.step.compare": "Karşılaştır",
      "flow.step.gates": "Doğrula",
      "flow.pf_label": "Portföy bağlamı",
      "flow.pf_text": "{run} · çözüm {sol} · {n} aday",
      "flow.pf_open": "Karar Odası'nı aç: {text}",
      "flow.pf_clear": "Portföy bağlamını temizle",
      "flow.hint_title": "Yeni araçlar",
      "flow.hint_body": "Gölge ve güneş, serin yürüyüş, karar odası, sağlamlık ve hakkaniyet araçları Keşifsel Araçlar menüsünde. Her karar adımının araçları sağdaki aktif görev kartında da listelenir.",
      "flow.hint_ok": "Anladım"
    },
    en: {
      "flow.tools_title": "Tools for this step",
      "flow.tools_aria": "Exploratory tools of the {step} step",
      "flow.none": "No tool is loaded for this step.",
      "flow.open_tool": "Open {tool}",
      "flow.step.scene": "Explore",
      "flow.step.mahalle": "Diagnose",
      "flow.step.pilot": "Generate",
      "flow.step.compare": "Compare",
      "flow.step.gates": "Validate",
      "flow.pf_label": "Portfolio context",
      "flow.pf_text": "{run} · solution {sol} · {n} candidates",
      "flow.pf_open": "Open the Decision Room: {text}",
      "flow.pf_clear": "Clear the portfolio context",
      "flow.hint_title": "New tools",
      "flow.hint_body": "Shade and sun, cool walk, decision room, robustness and equity tools are in the Exploratory Tools menu. The tools of each decision step are also listed in the active task card on the right.",
      "flow.hint_ok": "Got it"
    }
  });

  /* ---------- active task ---------- */
  function activeStep() {
    const btn = document.querySelector(".top-nav button.top-nav-active[data-module]");
    const mod = btn ? btn.dataset.module : (location.hash || "").slice(1);
    return STEP_TOOLS[mod] ? mod : null;
  }
  function toolsFor(step) {
    const reg = new Map(ext.listTools().map(x => [x.id, x]));
    return (STEP_TOOLS[step] || []).filter(id => reg.has(id)).map(id => reg.get(id));
  }

  /* ---------- chip row ---------- */
  let lastKey = "";
  function renderChips(force = false) {
    const card = document.getElementById("decisionOverview");
    if (!card) return;
    const step = activeStep();
    let row = document.getElementById("flowStepTools");
    if (!step) { if (row) row.hidden = true; lastKey = ""; return; }
    const tools = toolsFor(step);
    const key = `${step}|${ext.lang()}|${tools.map(x => x.id).join(",")}`;
    if (!force && key === lastKey && row && !row.hidden) return;
    lastKey = key;
    if (!row) {
      row = document.createElement("div");
      row.id = "flowStepTools"; row.className = "flow-tools";
      const actions = card.querySelector(".decision-quick-actions");
      if (actions && actions.parentNode === card) card.insertBefore(row, actions); else card.appendChild(row);
      row.addEventListener("click", ev => {
        const b = ev.target.closest("[data-flow-tool]"); if (!b) return;
        ext.open(b.dataset.flowTool);
      });
    }
    row.hidden = false;
    const stepName = t(`flow.step.${step}`);
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", t("flow.tools_aria", { step: stepName }));
    row.innerHTML = `<span class="flow-tools-title">${esc(t("flow.tools_title"))}</span>` + (tools.length
      ? `<div class="flow-chips">${tools.map(x => `<button type="button" class="flow-chip" data-flow-tool="${esc(x.id)}" title="${esc(x.subtitle || x.title)}" aria-label="${esc(t("flow.open_tool", { tool: x.title }))}"><span class="flow-chip-icon" aria-hidden="true">${esc(x.icon || "◆")}</span><span class="flow-chip-text">${esc(x.title)}</span></button>`).join("")}</div>`
      : `<p class="flow-none">${esc(t("flow.none"))}</p>`);
  }
  let pending = 0;
  function scheduleChips() { cancelAnimationFrame(pending); pending = requestAnimationFrame(() => renderChips()); }
  function observeNav() {
    const nav = document.querySelector(".top-nav");
    if (nav) new MutationObserver(scheduleChips).observe(nav, { attributes: true, attributeFilter: ["class"], subtree: true });
    window.addEventListener("hashchange", scheduleChips);
  }

  /* ---------- portfolio pill ---------- */
  let portfolio = null;
  function shortRun(id) {
    const s = String(id || "").split(/[\\/]/).filter(Boolean).pop() || "";
    return s.length > 26 ? `${s.slice(0, 12)}…${s.slice(-12)}` : s;
  }
  function renderPill() {
    const host = document.getElementById("scene") || document.body;
    let pill = document.getElementById("flowPortfolioPill");
    if (!portfolio) { if (pill) pill.remove(); return; }
    if (!pill) {
      pill = document.createElement("div");
      pill.id = "flowPortfolioPill"; pill.className = "flow-pill"; pill.setAttribute("role", "status");
      host.appendChild(pill);
      pill.addEventListener("click", ev => {
        const act = ev.target.closest("[data-flow-act]"); if (!act) return;
        if (act.dataset.flowAct === "clear") setPortfolio(null);
        else ext.open("decide");
      });
    }
    const n = Array.isArray(portfolio.candidate_ids) ? portfolio.candidate_ids.length : null;
    const text = t("flow.pf_text", { run: shortRun(portfolio.run_id) || t("ext.no_data"), sol: portfolio.solution_id ?? t("ext.no_data"), n: n === null ? t("ext.no_data") : n });
    pill.title = String(portfolio.run_id || "");
    pill.innerHTML = `<button type="button" class="flow-pill-main" data-flow-act="open" aria-label="${esc(t("flow.pf_open", { text }))}"><span class="flow-pill-label">${esc(t("flow.pf_label"))}</span><span class="flow-pill-text">${esc(text)}</span></button>`
      + `<button type="button" class="flow-pill-x" data-flow-act="clear" aria-label="${esc(t("flow.pf_clear"))}">×</button>`;
  }
  function setPortfolio(p) {
    portfolio = p && (p.run_id || p.solution_id) ? { run_id: p.run_id ?? null, solution_id: p.solution_id ?? null, candidate_ids: Array.isArray(p.candidate_ids) ? p.candidate_ids.map(String) : null } : null;
    if (portfolio) lsSet(PORTFOLIO_KEY, JSON.stringify(portfolio)); else lsDel(PORTFOLIO_KEY);
    renderPill();
  }
  function restorePortfolio() {
    const raw = lsGet(PORTFOLIO_KEY); if (!raw) return;
    try { const p = JSON.parse(raw); if (p && typeof p === "object") { portfolio = p; renderPill(); } } catch (_) { lsDel(PORTFOLIO_KEY); }
  }

  /* ---------- one-time hint ---------- */
  function showHint() {
    if (lsGet(HINT_KEY)) return;
    const hub = document.getElementById("mapSpatialToolsHub");
    if (!hub || document.getElementById("flowHint")) return;
    const box = document.createElement("div");
    box.id = "flowHint"; box.className = "flow-hint"; box.setAttribute("role", "note");
    const paint = () => {
      box.innerHTML = `<strong class="flow-hint-title">${esc(t("flow.hint_title"))}</strong><p>${esc(t("flow.hint_body"))}</p><button type="button" class="flow-hint-ok">${esc(t("flow.hint_ok"))}</button>`;
    };
    paint();
    hub.appendChild(box);
    const dismiss = () => { lsSet(HINT_KEY, "1"); box.remove(); off(); };
    const off = ext.on("lang", paint);
    box.addEventListener("click", ev => { if (ev.target.closest(".flow-hint-ok")) dismiss(); });
    box.addEventListener("keydown", ev => { if (ev.key === "Escape") dismiss(); });
    document.getElementById("btnSpatialToolsHub")?.addEventListener("click", dismiss, { once: true });
  }

  /* ---------- wiring ---------- */
  ext.on("portfolio", setPortfolio);
  ext.on("lang", () => { renderChips(true); renderPill(); });
  P.i18nReady.then(() => {
    const start = () => {
      observeNav(); renderChips(true); restorePortfolio(); showHint();
      // tools whose scripts load after this one register late: refresh once they are in
      setTimeout(() => renderChips(true), 600);
    };
    if (document.readyState === "complete") start(); else window.addEventListener("load", start, { once: true });
  });
})();
