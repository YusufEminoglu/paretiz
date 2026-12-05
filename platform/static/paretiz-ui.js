/* PARETİZ ortak arayüz yardımcıları: "Veri yok" rozetleri, köken (provenance) bloğu,
 * açık/koyu tema, TR/EN dil anahtarı ve klavye/ARIA davranışları. app.js'ten önce yüklenir;
 * dış kaynak kullanmaz. Dizgiler tek tablodan gelir: static/i18n.json (sunucu da aynı dosyayı okur). */
(function () {
  "use strict";

  /* ---------------- Dil: Türkçe (varsayılan) / İngilizce ---------------- */
  const LANG_KEY = "paretiz_lang";
  const LANGS = ["tr", "en"];
  const STRINGS_URL = new URL("i18n.json?v=20261205c", (document.currentScript && document.currentScript.src) || window.location.href).href;
  let STRINGS = null;
  function storedLang() {
    try { const value = localStorage.getItem(LANG_KEY); return LANGS.includes(value) ? value : null; } catch (_) { return null; }
  }
  let LANG = storedLang() || "tr";
  document.documentElement.lang = LANG;
  const i18nReady = window.fetch(STRINGS_URL, { headers: { Accept: "application/json" } })
    .then(response => (response.ok ? response.json() : null))
    .then(data => { STRINGS = data; })
    .catch(() => { STRINGS = null; });

  function lang() { return LANG; }
  function locale() { return LANG === "en" ? "en-GB" : "tr-TR"; }
  /** String-table text for key; {name} placeholders are filled from params. Unknown key → params.fallback or the key. */
  function t(key, params = {}) {
    let text = STRINGS?.[LANG]?.[key];
    if (text === undefined) text = STRINGS?.tr?.[key];
    if (text === undefined) return "fallback" in params ? params.fallback : key;
    return text.replace(/\{(\w+)\}/g, (match, name) => (name in params ? String(params[name]) : match));
  }
  /** Raw table text of key in a given language (no fallback), e.g. to match a Turkish server message to its key. */
  function text(code, key) { return STRINGS?.[code]?.[key] ?? ""; }
  /** Merge an extension's own {tr:{}, en:{}} table (static/ext/*.js); existing keys are never overwritten. */
  function extendStrings(table) {
    if (!STRINGS) STRINGS = { tr: {}, en: {} };
    for (const code of Object.keys(table || {})) {
      STRINGS[code] = STRINGS[code] || {};
      for (const [key, value] of Object.entries(table[code])) if (!(key in STRINGS[code])) STRINGS[code][key] = value;
    }
  }
  function keysWithPrefix(prefix) { return Object.keys(STRINGS?.tr || {}).filter(key => key.startsWith(prefix)); }
  /** Same as t() for innerHTML templates: placeholder values are HTML-escaped, the authored text is not. */
  function th(key, params = {}) {
    const safe = {};
    Object.entries(params).forEach(([name, value]) => { safe[name] = name === "fallback" ? value : escapeHtml(value); });
    return t(key, safe);
  }
  /** Structured {key, params} items from the API (reasons, flags) in the current language. */
  function itemsText(items, fallback = []) {
    if (!Array.isArray(items) || !items.length) return fallback || [];
    return items.map(item => (item.key ? t(item.key, item.params || {}) : String(item.text ?? "")));
  }
  function pct(value) {
    const n = numOrNull(value);
    if (n === null) return t("common.no_data", { fallback: "Veri yok" });
    return LANG === "en" ? `${Math.round(n * 100)}%` : `%${Math.round(n * 100)}`;
  }
  function applyStatic(root = document) {
    if (!STRINGS) return;
    root.querySelectorAll("[data-i18n]").forEach(node => {
      const text = t(node.dataset.i18n, { fallback: null });
      if (text !== null) node.textContent = text;
    });
    // Initial text of nodes that scripts later overwrite: switched only while it still shows a table value.
    root.querySelectorAll("[data-i18n-default]").forEach(node => {
      const key = node.dataset.i18nDefault;
      const current = node.textContent.trim();
      if (LANGS.some(code => STRINGS?.[code]?.[key] === current)) node.textContent = t(key);
    });
    root.querySelectorAll("[data-i18n-html]").forEach(node => {
      const html = t(node.dataset.i18nHtml, { fallback: null });
      if (html !== null) node.innerHTML = html;
    });
    root.querySelectorAll("[data-i18n-attr]").forEach(node => {
      node.dataset.i18nAttr.split(";").forEach(pair => {
        const [attr, key] = pair.split(":").map(part => part.trim());
        const text = attr && key ? t(key, { fallback: null }) : null;
        if (text !== null) node.setAttribute(attr, text);
      });
    });
  }
  function syncLangToggle() {
    // CSS-generated labels (content: var(--label-…)) follow the table as well
    document.documentElement.style.setProperty("--label-inputs", JSON.stringify(t("ui.inputs", { fallback: "GİRDİLER" })));
    const button = document.getElementById("langToggle");
    if (!button) return;
    button.setAttribute("aria-pressed", String(LANG === "en"));
    button.setAttribute("aria-label", t("lang.switch", { fallback: LANG === "en" ? "Switch to Turkish" : "İngilizceye geç" }));
    button.title = button.getAttribute("aria-label");
    const label = button.querySelector(".theme-toggle-label");
    if (label) label.textContent = LANG.toUpperCase();
  }
  function setLang(next) {
    LANG = LANGS.includes(next) ? next : "tr";
    try { localStorage.setItem(LANG_KEY, LANG); } catch (_) { /* private mode: language still applies for this page */ }
    document.documentElement.lang = LANG;
    applyStatic();
    syncLangToggle();
    applyTheme(document.documentElement.dataset.theme);
    document.dispatchEvent(new CustomEvent("paretiz:lang", { detail: { lang: LANG } }));
  }

  const STATUS_CLASS = {
    final_run: "prov-final",
    pilot_not_final: "prov-pilot",
    prototype_not_final: "prov-prototype",
    exploratory: "prov-exploratory"
  };

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
  }

  /** Finite number or null. Never turns a missing value into 0. */
  function numOrNull(value) {
    if (value === null || value === undefined || value === "" || typeof value === "boolean") return null;
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  }

  function missingBadge(reason = "") {
    const badge = document.createElement("span");
    badge.className = "veri-yok";
    badge.textContent = t("common.no_data", { fallback: "Veri yok" });
    if (reason) {
      badge.title = reason;
      badge.setAttribute("aria-label", t("common.no_data_reason", { reason, fallback: `Veri yok: ${reason}` }));
    }
    return badge;
  }

  function missingHtml(reason = "") {
    const label = escapeHtml(t("common.no_data", { fallback: "Veri yok" }));
    return `<span class="veri-yok"${reason ? ` title="${escapeHtml(reason)}" aria-label="${escapeHtml(t("common.no_data_reason", { reason, fallback: `Veri yok: ${reason}` }))}"` : ""}>${label}</span>`;
  }

  function setMissing(selector, reason = "") {
    const el = typeof selector === "string" ? document.querySelector(selector) : selector;
    if (!el) return;
    el.replaceChildren(missingBadge(reason));
  }


  /** Text for a numeric result; missing values render as a "Veri yok" badge (HTML). */
  /** Locale number that never rounds a small non-zero value to "0" or a near-1 ratio to "1". */
  function formatNumber(n, digits = 3) {
    const abs = Math.abs(n);
    if (n !== 0 && abs < 1e-3) {
      const [mantissa, exponent] = n.toExponential(3).split("e");
      const sup = { "-": "⁻", "+": "", 0: "⁰", 1: "¹", 2: "²", 3: "³", 4: "⁴", 5: "⁵", 6: "⁶", 7: "⁷", 8: "⁸", 9: "⁹" };
      return `${LANG === "en" ? mantissa : mantissa.replace(".", ",")}×10${[...exponent].map(ch => sup[ch] ?? ch).join("")}`;
    }
    if (abs < 1) return new Intl.NumberFormat(locale(), { maximumSignificantDigits: Math.max(digits + 2, 5) }).format(n);
    return new Intl.NumberFormat(locale(), { maximumFractionDigits: digits }).format(n);
  }

  function valueHtml(value, digits = 3) {
    const n = numOrNull(value);
    if (n === null) return missingHtml();
    return escapeHtml(formatNumber(n, digits));
  }

  /** Set a node to a formatted number or to the "Veri yok" badge. */
  function setValue(selector, value, reason = "") {
    const el = typeof selector === "string" ? document.querySelector(selector) : selector;
    if (!el) return;
    const n = numOrNull(value);
    if (n === null) el.replaceChildren(missingBadge(reason));
    else el.textContent = new Intl.NumberFormat(locale(), { maximumFractionDigits: 3 }).format(n);
  }

  function provStatusLabel(prov) {
    if (prov.status === "final_run") return t(prov.thesis_result ? "ready.final" : "ready.not_final", { fallback: prov.status_label || prov.status });
    if (LANG === "tr") return prov.status_label || prov.status;
    return t(`prov.status.${prov.status}`, { fallback: prov.status_label || prov.status });
  }

  /** Render a provenance block (method, engine, inputs, assumptions, pending data, status). */
  function renderProvenance(prov, { compact = false } = {}) {
    const box = document.createElement("details");
    box.className = `provenance-block ${STATUS_CLASS[prov?.status] || "prov-exploratory"}`;
    if (!prov) {
      box.innerHTML = `<summary><span class="prov-status">${th("prov.none_title")}</span></summary><p>${th("prov.none_body")}</p>`;
      return box;
    }
    const list = (title, items) => items && items.length
      ? `<dt>${escapeHtml(title)}</dt><dd><ul>${items.map(item => `<li>${escapeHtml(typeof item === "string" ? item : JSON.stringify(item))}</li>`).join("")}</ul></dd>`
      : "";
    const when = prov.computed_at ? new Date(prov.computed_at) : null;
    const assumptions = prov.assumption_keys ? prov.assumption_keys.map(key => t(key)) : prov.assumptions;
    const pending = itemsText(prov.pending_items, prov.pending_data);
    box.innerHTML = `
      <summary>
        <span class="prov-status">${escapeHtml(provStatusLabel(prov))}</span>
        <span class="prov-method">${escapeHtml(prov.method || "")}</span>
      </summary>
      <dl>
        <dt>${th("prov.engine")}</dt><dd><code>${escapeHtml(prov.engine || "—")}</code></dd>
        ${prov.run_id ? `<dt>${th("prov.run")}</dt><dd><code>${escapeHtml(prov.run_id)}</code></dd>` : ""}
        ${prov.code_revision ? `<dt>${th("prov.code")}</dt><dd><code>${escapeHtml(prov.code_revision)}</code></dd>` : ""}
        ${list(t("prov.inputs"), prov.inputs)}
        ${compact ? "" : list(t("prov.assumptions"), assumptions)}
        ${list(t("prov.pending"), pending)}
        <dt>${th("prov.computed")}</dt><dd>${when && !Number.isNaN(when.valueOf()) ? escapeHtml(when.toLocaleString(locale())) : "—"}</dd>
        <dt>${th("prov.thesis")}</dt><dd>${prov.thesis_result ? th("prov.yes") : `<strong>${th("prov.no")}</strong>`}</dd>
      </dl>`;
    return box;
  }

  /* ---------------- Yerel (çevrimdışı) altlık ----------------
   * No external tiles: a theme-aware background plus the İBB road network served as
   * vector tiles by this server (/api/v1/map/tiles/yollar_ibb). Consistent with DİRİ's
   * local vector-tile approach; works with the network cable unplugged. */
  const LOCAL_PALETTE = {
    light: { bg: "#f3eee5", minor: "#ddd3c3", major: "#c9b99f", water: "#dbe9e6" },
    dark: { bg: "#1b1916", minor: "#36302a", major: "#4b4339", water: "#16302d" }
  };
  function localBasemapSources() {
    return {
      "local-roads": {
        type: "vector",
        tiles: [`${window.location.origin}/api/v1/map/tiles/yollar_ibb/{z}/{x}/{y}.pbf`],
        minzoom: 10, maxzoom: 16,
        get attribution() { return t("ui.local_basemap_attribution"); }
      }
    };
  }
  function localBasemapLayers(theme, visibility = "visible") {
    const c = LOCAL_PALETTE[theme === "dark" ? "dark" : "light"];
    const width = (a, b) => ["interpolate", ["linear"], ["zoom"], 10, a, 16, b];
    return [
      { id: "local-bg", type: "background", layout: { visibility }, paint: { "background-color": c.bg } },
      { id: "local-roads-minor", type: "line", source: "local-roads", "source-layer": "yollar_ibb", minzoom: 13,
        filter: [">", ["coalesce", ["to-number", ["get", "hierarchy_rank"]], 5], 3],
        layout: { visibility, "line-cap": "round" }, paint: { "line-color": c.minor, "line-width": width(0.3, 2.4) } },
      { id: "local-roads-major", type: "line", source: "local-roads", "source-layer": "yollar_ibb",
        filter: ["<=", ["coalesce", ["to-number", ["get", "hierarchy_rank"]], 5], 3],
        layout: { visibility, "line-cap": "round" }, paint: { "line-color": c.major, "line-width": width(0.8, 4.2) } }
    ];
  }
  function localBasemapLayerIds() { return ["local-bg", "local-roads-minor", "local-roads-major"]; }
  function recolorLocalBasemap(map, theme) {
    const c = LOCAL_PALETTE[theme === "dark" ? "dark" : "light"];
    try {
      if (map.getLayer("local-bg")) map.setPaintProperty("local-bg", "background-color", c.bg);
      if (map.getLayer("local-roads-minor")) map.setPaintProperty("local-roads-minor", "line-color", c.minor);
      if (map.getLayer("local-roads-major")) map.setPaintProperty("local-roads-major", "line-color", c.major);
    } catch (_) { /* style not ready */ }
  }
  function localBasemapStyle(theme) {
    return { version: 8, sources: localBasemapSources(), layers: localBasemapLayers(theme, "visible") };
  }

  /* ---------------- Tema: açık (varsayılan) / koyu ---------------- */
  const THEME_KEY = "paretiz_theme";
  function storedTheme() {
    try { return localStorage.getItem(THEME_KEY); } catch (_) { return null; }
  }
  function applyTheme(theme) {
    const next = theme === "dark" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    document.documentElement.style.colorScheme = next;
    const button = document.getElementById("themeToggle");
    if (button) {
      button.setAttribute("aria-pressed", String(next === "dark"));
      button.setAttribute("aria-label", next === "dark" ? t("theme.to_light", { fallback: "Açık temaya geç" }) : t("theme.to_dark", { fallback: "Koyu temaya geç" }));
      button.title = button.getAttribute("aria-label");
      const label = button.querySelector(".theme-toggle-label");
      if (label) label.textContent = next === "dark" ? t("theme.dark", { fallback: "Koyu" }) : t("theme.light", { fallback: "Açık" });
    }
    document.dispatchEvent(new CustomEvent("paretiz:theme", { detail: { theme: next } }));
  }
  applyTheme(storedTheme() || "light");

  /* ---------------- Ekran okuyucu duyuruları ---------------- */
  function announce(message) {
    let region = document.getElementById("srAnnouncer");
    if (!region) {
      region = document.createElement("div");
      region.id = "srAnnouncer";
      region.className = "sr-only";
      region.setAttribute("role", "status");
      region.setAttribute("aria-live", "polite");
      document.body.append(region);
    }
    region.textContent = "";
    window.setTimeout(() => { region.textContent = message; }, 30);
  }

  /* ---------------- Klavye ve ARIA ---------------- */
  function setupTabs() {
    const nav = document.querySelector(".top-nav");
    if (!nav) return;
    const tabs = [...nav.querySelectorAll("button[data-module]")];
    nav.setAttribute("role", "tablist");
    nav.setAttribute("aria-label", t("ui.decision_tasks", { fallback: "Karar görevleri" }));
    nav.dataset.i18nAttr = "aria-label:ui.decision_tasks";
    const sync = () => tabs.forEach(tab => {
      const active = tab.classList.contains("top-nav-active");
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
    });
    tabs.forEach((tab, index) => {
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-keyshortcuts", `Alt+${index + 1}`);
      tab.addEventListener("click", () => {
        window.setTimeout(sync, 0);
        const name = tab.querySelector("strong")?.textContent || tab.dataset.module;
        announce(t("ui.task_opened", { name }));
      });
      tab.addEventListener("keydown", event => {
        const keys = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1 };
        if (!(event.key in keys)) return;
        event.preventDefault();
        const next = tabs[(keys[event.key] + tabs.length) % tabs.length];
        next.focus();
        next.click();
      });
    });
    new MutationObserver(sync).observe(nav, { subtree: true, attributes: true, attributeFilter: ["class"] });
    sync();
  }

  const DISMISSIBLE = [
    "#shortcutsDialog[open]",
    ".map-floating-drawer:not([hidden])",
    "#spatialToolsHubMenu:not([hidden])",
    "#basemapDropdownMenu:not([hidden])",
    "#mapSelection:not([hidden])"
  ];
  const OPENERS = {
    spatialToolsHubMenu: "btnSpatialToolsHub",
    basemapDropdownMenu: "btnBasemapDropdown"
  };

  function closeTopmost() {
    for (const selector of DISMISSIBLE) {
      const el = document.querySelector(selector);
      if (!el) continue;
      if (el.tagName === "DIALOG") { el.close(); return true; }
      el.hidden = true;
      const opener = OPENERS[el.id] && document.getElementById(OPENERS[el.id]);
      if (opener) { opener.setAttribute("aria-expanded", "false"); opener.focus(); }
      return true;
    }
    return false;
  }

  function isTyping(target) {
    return target && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));
  }

  function setupKeyboard() {
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && closeTopmost()) { event.preventDefault(); return; }
      if (event.altKey && !event.ctrlKey && !event.metaKey && /^[1-5]$/.test(event.key)) {
        const tab = document.querySelectorAll(".top-nav button[data-module]")[Number(event.key) - 1];
        if (tab) { event.preventDefault(); tab.click(); tab.focus(); }
        return;
      }
      if (isTyping(event.target)) return;
      if (event.key === "?" || (event.shiftKey && event.key === "/")) {
        const dialog = document.getElementById("shortcutsDialog");
        if (dialog && !dialog.open) { event.preventDefault(); dialog.showModal(); }
      } else if (event.key.toLowerCase() === "t" && !event.ctrlKey && !event.metaKey && !event.altKey) {
        document.getElementById("themeToggle")?.click();
      }
    });
    document.getElementById("shortcutsClose")?.addEventListener("click", () => document.getElementById("shortcutsDialog")?.close());
    document.getElementById("shortcutsOpen")?.addEventListener("click", () => document.getElementById("shortcutsDialog")?.showModal());
  }

  function labelIconButtons() {
    // Icon-only buttons need an accessible name; reuse their title when no label exists.
    document.querySelectorAll("button").forEach(button => {
      const text = button.textContent.replace(/[\s×＋－⌂📐🧭📏▾]/g, "");
      if (!button.getAttribute("aria-label") && !text && button.title) {
        button.setAttribute("aria-label", button.title);
        // the accessible name follows the title's string-table key when the language changes
        const titleKey = /(?:^|;)\s*title:([\w.]+)/.exec(button.dataset.i18nAttr || "")?.[1];
        if (titleKey) button.dataset.i18nAttr += `;aria-label:${titleKey}`;
      }
      if (!button.getAttribute("aria-label") && button.textContent.trim() === "×") {
        button.setAttribute("aria-label", t("main.kapat", { fallback: "Kapat" }));
        if (!button.dataset.i18nAttr) button.dataset.i18nAttr = "aria-label:main.kapat";
      }
    });
    document.querySelectorAll("[aria-expanded]").forEach(button => {
      const target = button.getAttribute("aria-controls");
      if (!target) {
        const guess = { btnSpatialToolsHub: "spatialToolsHubMenu", btnBasemapDropdown: "basemapDropdownMenu", toggleLayerPanel: "layerPanelBody" }[button.id];
        if (guess) button.setAttribute("aria-controls", guess);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    applyTheme(document.documentElement.dataset.theme);
    document.getElementById("themeToggle")?.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      try { localStorage.setItem(THEME_KEY, next); } catch (_) { /* private mode: theme still applies for this page */ }
      applyTheme(next);
      announce(next === "dark" ? t("theme.announce_dark") : t("theme.announce_light"));
    });
    document.getElementById("langToggle")?.addEventListener("click", () => {
      setLang(LANG === "en" ? "tr" : "en");
      announce(t("lang.announce"));
    });
    i18nReady.then(() => { applyStatic(); syncLangToggle(); applyTheme(document.documentElement.dataset.theme); });
    setupTabs();
    setupKeyboard();
    labelIconButtons();
  });

  window.PARETIZ = { localBasemapSources, localBasemapLayers, localBasemapLayerIds, recolorLocalBasemap, localBasemapStyle, escapeHtml, formatNumber, numOrNull, missingBadge, missingHtml, setMissing, setValue, valueHtml, renderProvenance, announce, applyTheme,
    i18nReady, t, th, text, keysWithPrefix, extendStrings, lang, locale, setLang, applyStatic, itemsText, pct };
})();
