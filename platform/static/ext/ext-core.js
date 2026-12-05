/* PARETİZ extension core — shared helpers for static/ext/*.js tool modules.
 *
 * A module calls PARETIZ.ext.register({...}) once; core adds its button to the
 * "Keşifsel Araçlar" hub menu (group "GELİŞMİŞ CBS"), gives it a floating panel,
 * and offers map, chart, draw, fetch and download helpers. Extension results are
 * exploratory: every panel shows the provenance badge of what it displays.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  const tools = new Map();
  const listeners = new Map();
  const charts = new Set();
  let map = null;
  const mapWaiters = [];
  let zTop = 40;

  const CORE_STRINGS = {
    tr: {
      "ext.group": "GELİŞMİŞ CBS VE ANALİTİK",
      "ext.group.karar": "KARAR VE PORTFÖY",
      "ext.group.etki": "SENARYO VE ETKİ",
      "ext.group.analiz": "MEKÂNSAL ANALİZ",
      "ext.group.cbs": "CBS ARAÇLARI",
      "ext.close": "Kapat",
      "ext.minimize": "Küçült",
      "ext.loading": "Yükleniyor…",
      "ext.error": "Hata: {msg}",
      "ext.no_data": "Veri yok",
      "ext.exploratory": "Keşifsel · tez sonucu değil",
      "ext.download_csv": "CSV indir",
      "ext.download_geojson": "GeoJSON indir",
      "ext.download_png": "PNG indir",
      "ext.draw_hint_polygon": "Haritaya tıklayarak çokgen çizin; çift tıklayarak veya Enter ile bitirin, Esc iptal.",
      "ext.draw_hint_line": "Haritaya tıklayarak çizgi çizin; çift tıklayarak veya Enter ile bitirin, Esc iptal.",
      "ext.draw_hint_point": "Haritada bir noktaya tıklayın; Esc iptal.",
      "ext.map_not_ready": "Harita henüz hazır değil.",
      "ext.prov_tip_en": "",
      "ext.ss.label": "Listede ara",
      "ext.ss.placeholder": "Ara: S0850, 75 müdahale…",
      "ext.ss.count": "{n} / {total}",
      "ext.ss.count_tip": "Eşleşen seçenek / tüm seçenekler",
      "ext.ss.none": "Eşleşme yok",
      "ext.ss.more": "+{n} sonuç daha; aramayı daraltın",
      "ext.ss.hint": "Yukarı/aşağı ok ile gezinin, Enter ile seçin, Esc ile temizleyin."
    },
    en: {
      "ext.group": "ADVANCED GIS AND ANALYTICS",
      "ext.group.karar": "DECISION AND PORTFOLIO",
      "ext.group.etki": "SCENARIO AND IMPACT",
      "ext.group.analiz": "SPATIAL ANALYSIS",
      "ext.group.cbs": "GIS TOOLS",
      "ext.close": "Close",
      "ext.minimize": "Minimise",
      "ext.loading": "Loading…",
      "ext.error": "Error: {msg}",
      "ext.no_data": "No data",
      "ext.exploratory": "Exploratory · not a thesis result",
      "ext.download_csv": "Download CSV",
      "ext.download_geojson": "Download GeoJSON",
      "ext.download_png": "Download PNG",
      "ext.draw_hint_polygon": "Click on the map to draw a polygon; double-click or Enter to finish, Esc to cancel.",
      "ext.draw_hint_line": "Click on the map to draw a line; double-click or Enter to finish, Esc to cancel.",
      "ext.draw_hint_point": "Click a point on the map; Esc to cancel.",
      "ext.map_not_ready": "The map is not ready yet.",
      "ext.prov_tip_en": "Exploratory result computed from published inputs; the full list of assumptions is shown in Turkish in the Turkish interface.",
      "ext.ss.label": "Search the list",
      "ext.ss.placeholder": "Search: S0850, 75 interventions…",
      "ext.ss.count": "{n} / {total}",
      "ext.ss.count_tip": "Matching options / all options",
      "ext.ss.none": "No matches",
      "ext.ss.more": "+{n} more results; refine the search",
      "ext.ss.hint": "Use the up/down arrows to move, Enter to choose, Esc to clear."
    }
  };

  const t = (key, params) => P.t(key, params);
  const esc = P.escapeHtml;
  const lang = () => P.lang();

  /* ---------- events ---------- */
  function on(name, fn) { if (!listeners.has(name)) listeners.set(name, new Set()); listeners.get(name).add(fn); return () => listeners.get(name).delete(fn); }
  function emit(name, detail) { (listeners.get(name) || []).forEach(fn => { try { fn(detail); } catch (e) { console.error("[ext]", name, e); } }); }

  /* ---------- map ---------- */
  document.addEventListener("paretiz:map-ready", ev => { map = ev.detail.map; mapWaiters.splice(0).forEach(fn => fn(map)); emit("map-ready", map); });
  document.addEventListener("paretiz:select", ev => emit("select", ev.detail));
  document.addEventListener("paretiz:lang", ev => emit("lang", ev.detail));
  document.addEventListener("paretiz:theme", ev => { charts.forEach(c => rethemeChart(c)); emit("theme", ev.detail); });
  function getMap() { return map || (P.getMap && P.getMap()) || null; }
  /** Runs fn once the style has loaded. `map` is only set by paretiz:map-ready (fired from the load event), so a
   * loaded()==false during panning or tile loading no longer parks fn on a "load" event that never fires again. */
  function whenMap(fn) {
    if (!map) { const m = P.getMap && P.getMap(); if (m && m.isStyleLoaded && m.isStyleLoaded()) map = m; }
    if (map) fn(map); else mapWaiters.push(fn);
  }
  function setGeoJSON(sourceId, data) {
    const m = getMap(); if (!m) return null;
    const src = m.getSource(sourceId);
    if (src) src.setData(data); else m.addSource(sourceId, { type: "geojson", data });
    return m.getSource(sourceId);
  }
  function addLayerOnce(spec, beforeId) { const m = getMap(); if (!m) return; if (!m.getLayer(spec.id)) m.addLayer(spec, beforeId && m.getLayer(beforeId) ? beforeId : undefined); }
  function removeByPrefix(prefix) {
    const m = getMap(); if (!m) return;
    (m.getStyle().layers || []).filter(l => l.id.startsWith(prefix)).forEach(l => m.removeLayer(l.id));
    Object.keys(m.getStyle().sources || {}).filter(id => id.startsWith(prefix)).forEach(id => m.removeSource(id));
  }
  function fitGeoJSON(fc, padding = 60) {
    const m = getMap(); if (!m || !fc) return;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const walk = c => { if (typeof c[0] === "number") { minX = Math.min(minX, c[0]); maxX = Math.max(maxX, c[0]); minY = Math.min(minY, c[1]); maxY = Math.max(maxY, c[1]); } else c.forEach(walk); };
    (fc.features || [fc]).forEach(f => f.geometry && walk(f.geometry.coordinates));
    if (Number.isFinite(minX)) m.fitBounds([[minX, minY], [maxX, maxY]], { padding, maxZoom: 16, duration: 600 });
  }

  /* ---------- fetch ---------- */
  async function api(path, { method = "GET", body, signal } = {}) {
    const res = await fetch(path, { method, signal, headers: { Accept: "application/json", ...(body ? { "Content-Type": "application/json" } : {}) }, body: body ? JSON.stringify(body) : undefined });
    const text = await res.text();
    let data = null; try { data = text ? JSON.parse(text) : null; } catch (_) { data = { detail: text }; }
    if (!res.ok) { const msg = data && (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) || res.statusText; throw new Error(msg); }
    return data;
  }

  /* ---------- panels ---------- */
  const NARROW = window.matchMedia ? window.matchMedia("(max-width: 720px)") : { matches: false };
  /** Before a panel opens: on narrow screens only one panel is visible; on wide screens the other open
   * panels collapse to their headers and the new panel opens below that header stack (unless dragged). */
  function arrange(target) {
    const others = [...document.querySelectorAll(".ext-panel")].filter(p => p !== target && !p.hidden);
    if (NARROW.matches) { others.forEach(p => p._api && p._api.hide()); return; }
    others.forEach(p => p.classList.add("ext-min"));
    if (target.dataset.dragged) return;
    const stacked = others.filter(p => !p.dataset.dragged).sort((a, b) => (parseFloat(a.style.top) || 64) - (parseFloat(b.style.top) || 64));
    stacked.forEach((p, i) => { p.style.top = `${64 + i * 40}px`; p.style.left = ""; p.style.right = ""; });
    target.style.top = `${64 + stacked.length * 40}px`;
  }
  function panel(id, { titleKey, title, wide = false, icon = "" } = {}) {
    let el = document.getElementById(`extPanel-${id}`);
    if (el) return el._api;
    el = document.createElement("section");
    el.id = `extPanel-${id}`; el.className = "ext-panel" + (wide ? " ext-panel-wide" : "");
    el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "false"); el.tabIndex = -1; el.hidden = true;
    el.innerHTML = `<header class="ext-panel-head"><span class="ext-panel-icon" aria-hidden="true">${esc(icon)}</span><h3 class="ext-panel-title"></h3>
      <span class="ext-panel-prov" hidden></span>
      <button type="button" class="ext-panel-btn" data-act="min" aria-label="${esc(t("ext.minimize"))}">–</button>
      <button type="button" class="ext-panel-btn" data-act="close" aria-label="${esc(t("ext.close"))}">×</button></header>
      <div class="ext-panel-body"></div>`;
    (document.getElementById("scene") || document.body).appendChild(el);
    const head = el.querySelector(".ext-panel-head"), body = el.querySelector(".ext-panel-body"), titleEl = el.querySelector(".ext-panel-title");
    const setTitle = () => { titleEl.textContent = titleKey ? t(titleKey) : (title || id); el.setAttribute("aria-label", titleEl.textContent); };
    setTitle(); on("lang", () => {
      setTitle(); if (el._prov) api_.setProvenance(el._prov);
      el.querySelector("[data-act=min]").setAttribute("aria-label", t("ext.minimize")); el.querySelector("[data-act=close]").setAttribute("aria-label", t("ext.close"));
    });
    const api_ = {
      el, body,
      show() {
        // Keyboard users: a panel opened from the (now hidden) hub menu or the palette would leave focus on <body>,
        // so Esc and Tab would not reach it. Move focus into the panel then, and give it back on close.
        const prev = document.activeElement, lost = !prev || prev === document.body || !prev.getClientRects().length;
        el.hidden = false; el.classList.remove("ext-min"); el.style.zIndex = String(++zTop);
        arrange(el); // after un-hiding, so panel-close handlers of hidden siblings already see this panel open
        if (lost && !el.contains(prev)) { el._return = document.getElementById("btnSpatialToolsHub"); el.focus({ preventScroll: true }); }
        else if (!el.contains(prev)) el._return = prev;
        emit("panel-open", id); requestAnimationFrame(() => charts.forEach(c => c.resize()));
      },
      hide() {
        const hadFocus = el.contains(document.activeElement);
        el.hidden = true; emit("panel-close", id);
        if (hadFocus && el._return && el._return.isConnected && el._return.getClientRects().length) el._return.focus({ preventScroll: true });
      },
      toggle() { el.hidden ? api_.show() : api_.hide(); },
      setProvenance(prov) { el._prov = prov; const b = el.querySelector(".ext-panel-prov"); if (!prov) { b.hidden = true; return; } b.hidden = false; b.textContent = prov.status === "final_run" ? t("prov.status.final_run", { fallback: "final_run" }) : t("ext.exploratory"); b.title = lang() === "en" && !(prov.assumptions_en || []).length
          ? t("ext.prov_tip_en") : ((lang() === "en" ? prov.assumptions_en : prov.assumptions) || []).join(" · "); },
      busy(on_) { el.classList.toggle("ext-busy", !!on_); }
    };
    el._api = api_;
    el.addEventListener("click", ev => { const act = ev.target.closest("[data-act]")?.dataset.act; if (act === "close") api_.hide(); if (act === "min") { if (el.classList.contains("ext-min")) api_.show(); else el.classList.add("ext-min"); return; }
      if (!act && el.classList.contains("ext-min") && ev.target.closest(".ext-panel-head")) api_.show(); });
    el.addEventListener("mousedown", () => { el.style.zIndex = String(++zTop); });
    el.addEventListener("keydown", ev => { if (ev.key === "Escape") { ev.stopPropagation(); api_.hide(); } });
    // drag by header
    head.addEventListener("pointerdown", ev => {
      if (ev.target.closest("button")) return;
      const host = el.offsetParent || document.body, r = el.getBoundingClientRect(), hr = host.getBoundingClientRect();
      const dx = ev.clientX - r.left, dy = ev.clientY - r.top;
      head.setPointerCapture(ev.pointerId);
      const move = e => { el.style.left = `${Math.max(0, Math.min(hr.width - 80, e.clientX - hr.left - dx))}px`; el.style.top = `${Math.max(0, Math.min(hr.height - 40, e.clientY - hr.top - dy))}px`; el.style.right = "auto"; el.dataset.dragged = "1"; };
      const up = () => { head.removeEventListener("pointermove", move); head.removeEventListener("pointerup", up); };
      head.addEventListener("pointermove", move); head.addEventListener("pointerup", up);
    });
    return api_;
  }

  /* ---------- registry + hub menu ---------- */
  /* Tools are listed in four groups so the menu reads like the decision flow; ids missing here fall back to "cbs". */
  const HUB_GROUPS = ["karar", "etki", "analiz", "cbs"];
  const TOOL_GROUP = {
    decide: "karar", robust: "karar", equity: "karar", phasing: "karar", standards: "karar", dossier: "karar", story: "karar", multimap: "karar",
    cockpit: "karar", feasible: "karar", bundle: "karar", crowding: "karar", sheets: "karar", flows: "karar", budget: "karar", front3d: "karar", offline: "karar", deck: "karar", monitor: "karar",
    scenario: "etki", sites: "etki", whatif: "etki", disrupt: "etki", shade: "etki", coolwalk: "etki",
    spatial: "analiz", radial: "analiz", atlas: "analiz", evidence: "analiz", districts: "analiz", site3d: "etki",
    measure: "cbs", importer: "cbs", notes: "cbs", help: "cbs", catalog: "cbs", plotsheet: "cbs"
  };
  const TOOL_ORDER = ["cockpit", "decide", "front3d", "budget", "robust", "equity", "flows", "crowding", "standards", "feasible", "phasing", "multimap", "story", "dossier", "sheets", "deck", "bundle", "offline", "monitor",
    "scenario", "whatif", "disrupt", "sites", "shade", "coolwalk", "districts", "spatial", "radial", "atlas"];
  function groupOf(id) { return TOOL_GROUP[id] || "cbs"; }
  function hubList(groupKey = "cbs") {
    const menu = document.getElementById("spatialToolsHubMenu"); if (!menu) return null;
    let group = menu.querySelector(`.ext-hub-group[data-group="${groupKey}"]`);
    if (!group) {
      HUB_GROUPS.forEach(key => {
        if (menu.querySelector(`.ext-hub-group[data-group="${key}"]`)) return;
        const g = document.createElement("div"); g.className = "ext-hub-group"; g.dataset.group = key;
        g.innerHTML = `<div class="hub-menu-header ext-hub-header"><span></span></div><div class="hub-tools-list ext-hub-list"></div>`;
        menu.appendChild(g);
        const setH = () => { g.querySelector(".ext-hub-header span").textContent = t(`ext.group.${key}`); }; setH(); on("lang", setH);
      });
      group = menu.querySelector(`.ext-hub-group[data-group="${groupKey}"]`);
    }
    return group.querySelector(".ext-hub-list");
  }
  function register(def) {
    if (!def || !def.id || tools.has(def.id)) return;
    tools.set(def.id, def);
    P.i18nReady.then(() => {
      const list = hubList(groupOf(def.id)); if (!list) return;
      const btn = document.createElement("button");
      btn.type = "button"; btn.className = "hub-tool-item"; btn.dataset.tool = `ext-${def.id}`; btn.dataset.extTool = def.id;
      const paint = () => { btn.innerHTML = `<span class="tool-emoji">${esc(def.icon || "◆")}</span><div><strong>${esc(t(def.titleKey))}</strong><small>${esc(def.subtitleKey ? t(def.subtitleKey) : "")}</small></div>`; };
      paint(); on("lang", paint);
      btn.addEventListener("click", () => { const menu = document.getElementById("spatialToolsHubMenu"); if (menu) menu.hidden = true; open(def.id); });
      const rank = id => { const i = TOOL_ORDER.indexOf(id); return i < 0 ? 999 : i; };
      const next = [...list.children].find(el => rank(el.dataset.extTool) > rank(def.id));
      list.insertBefore(btn, next || null);
    });
  }
  function open(id, args) { const def = tools.get(id); if (!def) return; try { def.open && def.open(args); } catch (e) { console.error(e); toast(t("ext.error", { msg: e.message })); } emit("tool-open", id); }
  function listTools() { return [...tools.values()].map(d => ({ id: d.id, title: t(d.titleKey), subtitle: d.subtitleKey ? t(d.subtitleKey) : "", icon: d.icon, keywords: d.keywords || [] })); }

  /* ---------- charts (ECharts 5, local vendor) ---------- */
  function cssVar(name, fb) { const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim(); return v || fb; }
  function isDark() { return document.documentElement.dataset.theme === "dark"; }
  function chartTheme() {
    return {
      text: cssVar("--ink", isDark() ? "#ece6da" : "#2b2622"),
      muted: cssVar("--muted", isDark() ? "#a99f90" : "#6d6257"),
      grid: isDark() ? "rgba(255,255,255,0.10)" : "rgba(0,0,0,0.08)",
      bg: "transparent",
      palette: ["#1f9b8e", "#ef9d80", "#cf9836", "#5b7fb8", "#9a6fb0", "#6aa84f", "#c7546a", "#3c8dad", "#b07d48", "#7a8b99", "#d4a017"]
    };
  }
  function chart(el, option) {
    if (!window.echarts) { el.textContent = t("ext.no_data"); return null; }
    let c = window.echarts.getInstanceByDom(el) || window.echarts.init(el, null, { renderer: "canvas" });
    charts.forEach(x => { if (x.isDisposed()) charts.delete(x); });
    c._extOption = option; applyChart(c); charts.add(c);
    if (!el._extRO) { el._extRO = new ResizeObserver(() => { const live = window.echarts.getInstanceByDom(el); if (live && !live.isDisposed()) live.resize(); }); el._extRO.observe(el); }
    return c;
  }
  function applyChart(c) {
    const th = chartTheme();
    const base = { backgroundColor: th.bg, color: th.palette, textStyle: { color: th.text, fontFamily: "DM Sans, system-ui, sans-serif" }, animationDuration: 500 };
    const opt = typeof c._extOption === "function" ? c._extOption(th) : c._extOption;
    c.setOption({ ...base, ...opt }, true);
  }
  function rethemeChart(c) { if (c.isDisposed && c.isDisposed()) { charts.delete(c); return; } applyChart(c); }

  /* ---------- drawing (polygon / line / point) on MapLibre ---------- */
  function draw(mode = "polygon") {
    cancelDraw();
    return new Promise((resolve, reject) => {
      const m = getMap(); if (!m) { reject(new Error(t("ext.map_not_ready"))); return; }
      const SRC = "ext-draw-src", coords = [];
      const fc = () => {
        const feats = coords.map(c => ({ type: "Feature", properties: { k: "v" }, geometry: { type: "Point", coordinates: c } }));
        if (coords.length >= 2) feats.push({ type: "Feature", properties: { k: "l" }, geometry: mode === "polygon" && coords.length >= 3 ? { type: "Polygon", coordinates: [[...coords, coords[0]]] } : { type: "LineString", coordinates: coords } });
        return { type: "FeatureCollection", features: feats };
      };
      setGeoJSON(SRC, fc());
      addLayerOnce({ id: "ext-draw-fill", type: "fill", source: SRC, filter: ["==", "$type", "Polygon"], paint: { "fill-color": "#1f9b8e", "fill-opacity": 0.18 } });
      addLayerOnce({ id: "ext-draw-line", type: "line", source: SRC, filter: ["!=", "$type", "Point"], paint: { "line-color": "#1f9b8e", "line-width": 2.5, "line-dasharray": [2, 1] } });
      addLayerOnce({ id: "ext-draw-pt", type: "circle", source: SRC, filter: ["==", "$type", "Point"], paint: { "circle-radius": 4.5, "circle-color": "#fff", "circle-stroke-color": "#1f9b8e", "circle-stroke-width": 2 } });
      const hint = toast(t(`ext.draw_hint_${mode}`), 0);
      const canvas = m.getCanvas(); const prevCursor = canvas.style.cursor; canvas.style.cursor = "crosshair";
      m.doubleClickZoom.disable();
      drawing = true;
      const cleanup = () => { drawing = false; activeCancel = null; m.off("click", click); m.off("dblclick", finish); document.removeEventListener("keydown", key, true); canvas.style.cursor = prevCursor; setTimeout(() => m.doubleClickZoom.enable(), 0); hint && hint.remove(); };
      const click = e => { coords.push([e.lngLat.lng, e.lngLat.lat]); setGeoJSON(SRC, fc()); if (mode === "point") finish(); };
      const finish = e => {
        if (e && e.preventDefault) e.preventDefault();
        // A double-click also fires two clicks: drop the trailing vertices that repeat the previous one (< ~1 m apart).
        if (e && e.type === "dblclick") while (coords.length > 1 && Math.abs(coords.at(-1)[0] - coords.at(-2)[0]) < 1e-5 && Math.abs(coords.at(-1)[1] - coords.at(-2)[1]) < 1e-5) coords.pop();
        const need = mode === "polygon" ? 3 : mode === "line" ? 2 : 1;
        if (coords.length < need) return;
        cleanup();
        const geometry = mode === "polygon" ? { type: "Polygon", coordinates: [[...coords, coords[0]]] } : mode === "line" ? { type: "LineString", coordinates: coords } : { type: "Point", coordinates: coords[0] };
        resolve({ type: "Feature", properties: {}, geometry });
      };
      activeCancel = () => { cleanup(); removeByPrefix("ext-draw"); reject(new Error("cancelled")); };
      const key = e => {
        // Typing in a form field of any panel must not edit or end the drawing.
        if (isTypingTarget(e)) return;
        if (e.key === "Escape") { e.stopPropagation(); activeCancel(); } else if (e.key === "Enter") finish(); else if (e.key === "Backspace" && coords.length) { coords.pop(); setGeoJSON(SRC, fc()); }
      };
      m.on("click", click); m.on("dblclick", finish); document.addEventListener("keydown", key, true);
    });
  }
  /** True when a key event comes from a text field — including the searchable-select box, whose input sits in a
   * shadow root (the document sees its host DIV as e.target, so the real origin is composedPath()[0]). */
  function isTypingTarget(e) {
    const origin = (e.composedPath && e.composedPath()[0]) || e.target;
    for (const el of [origin, e.target]) {
      if (!el || !el.tagName) continue;
      if (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName)) return true;
      if (el.closest && el.closest(".ext-ss-host")) return true;
    }
    return false;
  }
  let activeCancel = null;
  /** Stops a draw in progress (its promise rejects with "cancelled"). */
  function cancelDraw() { const c = activeCancel; activeCancel = null; if (c) c(); }
  function clearDraw() { cancelDraw(); removeByPrefix("ext-draw"); }
  let drawing = false;
  /** True while ext.draw() collects vertices; other map click handlers should ignore clicks then. */
  function isDrawing() { return drawing; }

  /* ---------- place names ---------- */
  const DISTRICTS = { BALCOVA: "Balçova", BAYRAKLI: "Bayraklı", BORNOVA: "Bornova", BUCA: "Buca", CIGLI: "Çiğli", GAZIEMIR: "Gaziemir",
    GUZELBAHCE: "Güzelbahçe", KARABAGLAR: "Karabağlar", KARSIYAKA: "Karşıyaka", KONAK: "Konak", NARLIDERE: "Narlıdere" };
  /** "AŞIK VEYSEL" → "Aşık Veysel" (Turkish casing). */
  const titleTR = s => { const str = String(s ?? ""), loc = /[ÇĞİÖŞÜçğıöşü]/.test(str) ? "tr-TR" : "en"; return str.toLocaleLowerCase(loc).replace(/(^|[\s\-(/.])(\p{L})/gu, (m, a, b) => a + b.toLocaleUpperCase(loc)); };
  /** District key (ASCII, upper case) → display name; unknown keys are title-cased. */
  const districtName = key => DISTRICTS[String(key ?? "").toUpperCase()] || titleTR(key);
  /** "Karabağlar · Aşık Veysel" from an ilçe key and a mahalle name/key (either may be missing). */
  const placeName = (ilce, mahalle) => [ilce ? districtName(ilce) : "", mahalle ? titleTR(mahalle) : ""].filter(Boolean).join(" · ");

  /* ---------- misc ---------- */
  function toast(message, ms = 3200) {
    let host = document.getElementById("extToastHost");
    if (!host) { host = document.createElement("div"); host.id = "extToastHost"; host.className = "ext-toast-host"; host.setAttribute("aria-live", "polite"); document.body.appendChild(host); }
    const el = document.createElement("div"); el.className = "ext-toast"; el.textContent = message; host.appendChild(el);
    if (ms > 0) setTimeout(() => el.remove(), ms);
    return el;
  }
  function download(filename, content, type = "application/octet-stream") {
    const blob = content instanceof Blob ? content : new Blob([content], { type });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = filename; document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }
  function toCSV(rows, columns) {
    if (!rows || !rows.length) return "";
    const cols = columns || Object.keys(rows[0]);
    const cell = v => { if (v === null || v === undefined) return ""; const s = String(v); return /[",;\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
    return "﻿" + [cols.join(","), ...rows.map(r => cols.map(c => cell(r[c])).join(","))].join("\n");
  }
  function fmt(v, digits = 1) { const n = P.numOrNull ? P.numOrNull(v) : (Number.isFinite(+v) ? +v : null); return n === null ? t("ext.no_data") : n.toLocaleString(P.locale(), { maximumFractionDigits: digits }); }
  /** Quantile / equal-interval / Jenks-like (ckmeans) class breaks for choropleths. */
  function breaks(values, k = 5, method = "quantile") {
    const v = values.filter(Number.isFinite).sort((a, b) => a - b); if (!v.length) return [];
    if (method === "equal") { const lo = v[0], hi = v[v.length - 1]; return Array.from({ length: k - 1 }, (_, i) => lo + (hi - lo) * (i + 1) / k); }
    if (method === "jenks") return ckmeansBreaks(v, k);
    return Array.from({ length: k - 1 }, (_, i) => v[Math.min(v.length - 1, Math.floor(v.length * (i + 1) / k))]);
  }
  function ckmeansBreaks(v, k) {
    // Fisher-Jenks natural breaks via dynamic programming on (sampled) sorted values.
    const step = Math.max(1, Math.floor(v.length / 600)); const x = v.filter((_, i) => i % step === 0); const n = x.length; k = Math.min(k, n);
    const pre = [0], pre2 = [0]; x.forEach((a, i) => { pre.push(pre[i] + a); pre2.push(pre2[i] + a * a); });
    const ssq = (i, j) => { const s = pre[j + 1] - pre[i], s2 = pre2[j + 1] - pre2[i], c = j - i + 1; return s2 - s * s / c; };
    const D = Array.from({ length: k }, () => new Array(n).fill(Infinity)), B = Array.from({ length: k }, () => new Array(n).fill(0));
    for (let j = 0; j < n; j++) D[0][j] = ssq(0, j);
    for (let q = 1; q < k; q++) for (let j = q; j < n; j++) for (let i = q; i <= j; i++) { const c = D[q - 1][i - 1] + ssq(i, j); if (c < D[q][j]) { D[q][j] = c; B[q][j] = i; } }
    const out = []; let j = n - 1; for (let q = k - 1; q > 0; q--) { const i = B[q][j]; out.unshift(x[i]); j = i - 1; }
    return out;
  }
  function ramp(name = "teal", k = 5) {
    const R = {
      teal: ["#e8f4f1", "#b5ddd5", "#6fbfb2", "#2f9a8c", "#156b62", "#0b463f", "#062c28"],
      heat: ["#fff1e0", "#fdd0a2", "#fdae6b", "#f16913", "#c4410c", "#8c2d04", "#5a1c02"],
      diverge: ["#2166ac", "#67a9cf", "#d1e5f0", "#f7f7f7", "#fddbc7", "#ef8a62", "#b2182b"],
      grey: ["#f2f2f2", "#d0d0d0", "#a8a8a8", "#7f7f7f", "#575757", "#333333", "#1a1a1a"]
    };
    const r = R[name] || R.teal; if (k >= r.length) return r;
    return Array.from({ length: k }, (_, i) => r[Math.round(i * (r.length - 1) / (k - 1))]);
  }

  /* ---------- searchable long selects ----------
   * A <select> with more than SS_MIN options inside an ext panel or overlay (e.g. the 2,789–2,856 Pareto
   * solutions of a run) gets a small search box just above it. The select stays the source of truth: picking a
   * match sets select.value and dispatches "change", so the tool's own handlers run unchanged. The box lives in a
   * shadow root, so it is never the label's control, never part of a tool's FormData or querySelectorAll, and its
   * events do not reach the tools' delegated handlers. Opt out with data-ext-plain on the select or an ancestor. */
  const SS_MIN = 150, SS_SHOW = 60;
  const SS_SCOPE = ".ext-panel, #cockpitOverlay, #multimapOverlay, .story-overlay, [data-ext-overlay]";
  const SS_CSS = `
    :host { display: block; min-width: 0; }
    .ss { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
    .row { display: flex; align-items: center; gap: 6px; min-width: 0; }
    input { flex: 1 1 auto; min-width: 0; width: 100%; box-sizing: border-box; font: inherit; font-size: 12px; color: var(--ink, #2b2622);
      background: var(--panel3, #fff); border: 1px solid var(--line2, rgba(0,0,0,.16)); border-radius: 8px; padding: 4px 8px; }
    input::placeholder { color: var(--muted, #6d6257); opacity: .85; }
    input::-webkit-search-cancel-button { display: none; }
    input:focus-visible { outline: 2px solid var(--teal, #1f9b8e); outline-offset: 1px; }
    input:disabled { opacity: .5; }
    .count { flex: 0 0 auto; font: 11px "JetBrains Mono", ui-monospace, monospace; color: var(--muted, #6d6257); white-space: nowrap; }
    ul { list-style: none; margin: 0; padding: 3px; max-height: 190px; overflow: auto; border: 1px solid var(--line2, rgba(0,0,0,.16));
      border-radius: 8px; background: var(--panel3, #fff); color: var(--ink, #2b2622); }
    ul[hidden] { display: none; }
    li { font-size: 12px; padding: 4px 7px; border-radius: 6px; cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    li[aria-selected="true"] { font-weight: 700; }
    li.active { background: var(--teal-bg, #e2f3f0); box-shadow: inset 2px 0 0 var(--teal, #1f9b8e); }
    li:hover { background: var(--teal-bg, #e2f3f0); }
    li.note { cursor: default; color: var(--muted, #6d6257); font-style: italic; background: none; box-shadow: none; }
    @media (forced-colors: active) { li.active { outline: 2px solid Highlight; } }`;
  const ssRecords = new Map();   // select -> record
  let ssSeq = 0, ssQueued = false, ssRefocus = null;
  /** Lower-case, accent-folded text so "mudahale", "müdahale" and "MÜDAHALE" all match. */
  const ssNorm = s => String(s || "").toLocaleLowerCase("tr").replace(/ı/g, "i").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, " ").trim();
  const ssEligible = sel => !sel.multiple && sel.options.length > SS_MIN && !sel.closest("[data-ext-plain]") && !!sel.closest(SS_SCOPE);
  const ssSig = sel => { const o = sel.options, n = o.length; return n ? `${n}|${o[0].value}|${o[0].text}|${o[n - 1].value}|${o[n - 1].text}` : "0"; };
  /** Text of the field label around the select, without the option texts. */
  function ssFieldName(sel) {
    const lab = sel.labels && sel.labels[0]; if (!lab) return sel.getAttribute("aria-label") || "";
    let s = ""; lab.childNodes.forEach(n => { if (n === sel || n.nodeName === "SELECT" || (n.classList && n.classList.contains("ext-ss-host"))) return; s += n.textContent || ""; });
    return s.replace(/\s+/g, " ").trim();
  }
  /** Identity of a select across a tool re-render (same panel, same attributes) for focus hand-over. */
  const ssKey = sel => { const box = sel.closest(SS_SCOPE); return `${box ? box.id || box.className : ""}|${sel.getAttributeNames().filter(a => a !== "disabled" && a !== "style").map(a => `${a}=${sel.getAttribute(a)}`).sort().join("&")}`; };

  function ssEnhance(sel) {
    const id = `ss${++ssSeq}`;
    const host = document.createElement("div");
    host.className = "ext-ss-host";
    const root = host.attachShadow({ mode: "open" });
    root.innerHTML = `<style>${SS_CSS}</style><div class="ss"><div class="row">
      <input type="search" role="combobox" autocomplete="off" spellcheck="false" aria-autocomplete="list" aria-expanded="false" aria-controls="${id}-lb" aria-describedby="${id}-hint">
      <span class="count" aria-live="polite"></span></div>
      <ul role="listbox" id="${id}-lb" hidden></ul><span id="${id}-hint" hidden></span></div>`;
    const input = root.querySelector("input"), count = root.querySelector(".count"), list = root.querySelector("ul"), hint = root.querySelector(`#${id}-hint`);
    const rec = { sel, host, input, count, list, sig: "", items: [], matches: [], active: 0, open: false };

    rec.labels = () => {
      const name = ssFieldName(sel);
      input.setAttribute("aria-label", name ? `${t("ext.ss.label")}: ${name}` : t("ext.ss.label"));
      input.placeholder = t("ext.ss.placeholder"); count.title = t("ext.ss.count_tip"); hint.textContent = t("ext.ss.hint");
    };
    rec.items_ = () => {
      const sig = ssSig(sel); if (sig === rec.sig) return rec.items;
      rec.sig = sig;
      rec.items = [...sel.options].filter(o => !o.disabled).map(o => ({ value: o.value, text: o.text, norm: ssNorm(`${o.text} ${o.value}`) }));
      return rec.items;
    };
    rec.filter = () => {
      const items = rec.items_(), toks = ssNorm(input.value).split(" ").filter(Boolean);
      rec.matches = toks.length ? items.filter(it => toks.every(tk => it.norm.includes(tk))) : items;
      count.textContent = t("ext.ss.count", { n: rec.matches.length.toLocaleString(P.locale ? P.locale() : undefined), total: items.length.toLocaleString(P.locale ? P.locale() : undefined) });
    };
    rec.paint = () => {
      rec.filter();
      const show = rec.open && input.value.trim() !== "";
      list.hidden = !show; input.setAttribute("aria-expanded", String(show));
      if (!show) { input.removeAttribute("aria-activedescendant"); list.textContent = ""; return; }
      rec.active = Math.max(0, Math.min(rec.active, rec.matches.length - 1));
      const frag = document.createDocumentFragment();
      rec.matches.slice(0, SS_SHOW).forEach((it, i) => {
        const li = document.createElement("li"); li.id = `${id}-o${i}`; li.setAttribute("role", "option"); li.dataset.i = String(i);
        li.setAttribute("aria-selected", String(it.value === sel.value)); li.textContent = it.text; li.title = it.text;
        if (i === rec.active) li.classList.add("active");
        frag.appendChild(li);
      });
      const extra = rec.matches.length - SS_SHOW;
      if (!rec.matches.length || extra > 0) {
        const li = document.createElement("li"); li.className = "note"; li.setAttribute("role", "presentation");
        li.textContent = rec.matches.length ? t("ext.ss.more", { n: extra.toLocaleString(P.locale ? P.locale() : undefined) }) : t("ext.ss.none");
        frag.appendChild(li);
      }
      list.textContent = ""; list.appendChild(frag);
      if (rec.matches.length) { input.setAttribute("aria-activedescendant", `${id}-o${rec.active}`); const a = list.querySelector("li.active"); a && a.scrollIntoView({ block: "nearest" }); }
      else input.removeAttribute("aria-activedescendant");
    };
    rec.pick = i => {
      const it = rec.matches[i]; if (!it || sel.disabled) return;
      input.value = ""; rec.open = false; rec.active = 0; rec.paint();
      ssRefocus = { key: ssKey(sel), until: Date.now() + 30000 };
      if (sel.value !== it.value) { sel.value = it.value; sel.dispatchEvent(new Event("change", { bubbles: true })); }
      if (host.isConnected) input.focus({ preventScroll: true });
    };
    /** After a mutation: repaint only when the option list itself changed. */
    rec.sync = force => { input.disabled = sel.disabled; const sig = ssSig(sel); if (!force && sig === rec.seen) return; rec.seen = sig; if (rec.open || input.value) rec.paint(); else rec.filter(); };

    input.addEventListener("input", () => { rec.open = true; rec.active = 0; rec.paint(); });
    input.addEventListener("focus", () => { if (input.value) { rec.open = true; rec.paint(); } });
    input.addEventListener("blur", () => setTimeout(() => { if (root.activeElement !== input) { rec.open = false; rec.paint(); } }, 120));
    input.addEventListener("keydown", ev => {
      const k = ev.key;
      if (k === "ArrowDown" || k === "ArrowUp") {
        ev.preventDefault(); if (!rec.open) rec.open = true;
        const n = Math.min(rec.matches.length, SS_SHOW); if (n) rec.active = (rec.active + (k === "ArrowDown" ? 1 : n - 1)) % n;
        rec.paint();
      } else if (k === "Home" || k === "End") {
        if (!rec.open || !input.value) return;
        ev.preventDefault(); rec.active = k === "Home" ? 0 : Math.min(rec.matches.length, SS_SHOW) - 1; rec.paint();
      } else if (k === "Enter") {
        ev.preventDefault();   // never submit the tool's form
        if (input.value.trim() && rec.matches.length) rec.pick(rec.active);
      } else if (k === "Escape") {
        if (!input.value) return;   // empty box: let Esc reach the panel (closes it)
        ev.preventDefault(); ev.stopPropagation(); input.value = ""; rec.open = false; rec.active = 0; rec.paint();
      }
    });
    list.addEventListener("mousedown", ev => ev.preventDefault());   // keep focus in the box
    list.addEventListener("click", ev => { const li = ev.target.closest("li[data-i]"); if (li) rec.pick(+li.dataset.i); });
    // Keep the box's own events away from the tools' delegated handlers, the label's click forwarding and the
    // global shortcuts (they would see the shadow host, not an input). Esc on an empty box still closes the panel.
    root.addEventListener("click", ev => { ev.preventDefault(); ev.stopPropagation(); });
    ["input", "keyup", "keypress"].forEach(type => host.addEventListener(type, ev => ev.stopPropagation()));
    host.addEventListener("keydown", ev => { if (!(ev.key === "Escape" && !input.value) && ev.key !== "Tab") ev.stopPropagation(); });

    sel.before(host);
    ssRecords.set(sel, rec);
    rec.labels(); rec.sync();
    if (ssRefocus && ssRefocus.until > Date.now() && ssRefocus.key === ssKey(sel)) {
      const a = document.activeElement;
      if (!a || a === document.body || !a.isConnected || !a.getClientRects().length) input.focus({ preventScroll: true });
    }
  }
  function ssDrop(sel, rec) { ssRecords.delete(sel); if (rec.host.isConnected) rec.host.remove(); }
  function ssScan() {
    ssQueued = false;
    ssRecords.forEach((rec, sel) => {
      if (!sel.isConnected || !rec.host.isConnected || rec.host.nextElementSibling !== sel || !ssEligible(sel)) ssDrop(sel, rec);
      else rec.sync();
    });
    document.querySelectorAll(SS_SCOPE).forEach(box => box.querySelectorAll("select").forEach(sel => { if (!ssRecords.has(sel) && ssEligible(sel)) ssEnhance(sel); }));
  }
  function ssQueue() { if (ssQueued) return; ssQueued = true; if (window.requestAnimationFrame) window.requestAnimationFrame(ssScan); else setTimeout(ssScan, 0); }
  function ssStart() {
    new MutationObserver(muts => {
      // ignore mutations that only touch our own hosts; anything else may add, remove or refill a select
      if (muts.some(m => !(m.target.classList && m.target.classList.contains("ext-ss-host")))) ssQueue();
    }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["disabled", "hidden", "data-ext-plain"] });
    // A pick usually re-renders the tool (often twice: busy, then loaded); the new box takes focus back until the
    // user moves on to anything else.
    const forget = ev => { if (!(ev.target && ev.target.closest && ev.target.closest(".ext-ss-host"))) ssRefocus = null; };
    document.addEventListener("focusin", forget, true); document.addEventListener("pointerdown", forget, true);
    on("lang", () => ssRecords.forEach(rec => { rec.labels(); rec.sync(true); }));
    ssQueue();
  }

  P.i18nReady.then(() => {
    P.extendStrings && P.extendStrings(CORE_STRINGS);
    if (document.body) ssStart(); else document.addEventListener("DOMContentLoaded", ssStart, { once: true });
  });

  P.ext = Object.freeze({
    register, open, listTools, on, emit, getMap, whenMap, isDrawing, isTypingTarget, titleTR, districtName, placeName, setGeoJSON, addLayerOnce, removeByPrefix, fitGeoJSON,
    api, panel, chart, chartTheme, isDark, draw, clearDraw, toast, download, toCSV, fmt, breaks, ramp, t, esc, lang,
    strings: table => P.i18nReady.then(() => P.extendStrings(table))
  });
})();
