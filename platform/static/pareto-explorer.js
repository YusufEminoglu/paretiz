/* PARETİZ Pareto gezgini — yayımlanmış bir paretiz_core koşusunun birleşik Pareto kümesini
 * salt-okunur inceler: saçılım matrisi + paralel koordinatlar (fırçalama), kaynak seed ve
 * kesin referans karşılaştırması, seçim sıklığı haritası, seçili portföy haritası/özeti ve
 * 2–3 portföyün yan yana karşılaştırması. Otomatik "en iyi" seçimi YOKTUR: her vurgu
 * kullanıcının fırçası ya da tıklamasıdır ve öyle etiketlenir. Dizgiler static/i18n.json (TR/EN). */
(function () {
  "use strict";
  const config = window.PARKOPT_CONFIG;
  const ui = window.PARETIZ;
  const esc = ui.escapeHtml;
  const t = ui.t;
  const $ = selector => document.querySelector(selector);
  const SVG = "http://www.w3.org/2000/svg";
  // Okabe–Ito based categorical palette (colour-blind safe), extended to 10 seeds.
  const SEED_COLORS = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#8C6D31", "#6A3D9A", "#999933", "#44AA99"];

  const state = {
    runId: null, data: null, brush2d: null, axisBrush: {}, colorBy: "seed", seedFocus: "all", showExact: true,
    focus: null, compare: [], map: null, mapMode: "frequency", portfolioCache: new Map(), opener: null
  };

  const api = path => window.fetch(config.apiBaseUrl + path, { headers: { Accept: "application/json" } }).then(r => {
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  });
  const el = (tag, attrs = {}, ns = null) => {
    const node = ns ? document.createElementNS(ns, tag) : document.createElement(tag);
    Object.entries(attrs).forEach(([k, v]) => { if (v !== undefined && v !== null) node.setAttribute(k, v); });
    return node;
  };
  const fmt = (v, d = 3) => (v === null || v === undefined ? t("common.no_data") : ui.formatNumber(v, d));
  const objLabel = o => (o.label_key ? t(o.label_key, { fallback: o.label }) : o.label);
  const unitText = o => (o.unit_key ? t(o.unit_key, { fallback: o.unit }) : o.unit);
  const codeLabel = (prefix, code, fallback) => (code ? t(`${prefix}.${code}`, { fallback: fallback || code }) : t("common.no_data"));
  function instrumentText(c) {
    if (!c.implementation_instrument) return t("common.no_data");
    const label = codeLabel("instr", c.implementation_instrument, c.implementation_instrument_tr);
    return c.implementation_instrument_rule_code ? `${label} (${c.implementation_instrument_rule_code})` : label;
  }

  /* ------------------------------------------------------------ selection model */
  function keys() { return state.data.objectives.map(o => o.key); }
  function extent(i) {
    const vals = state.data.solutions.map(s => s.v[i]).filter(v => v !== null);
    if (state.showExact && state.data.exact_front) state.data.exact_front.points.forEach(p => { if (p[i] !== null) vals.push(p[i]); });
    const min = Math.min(...vals), max = Math.max(...vals);
    return min === max ? [min - 1, max + 1] : [min, max];
  }
  function inBrush(s) {
    if (s.v.some(v => v === null)) return false;
    if (state.brush2d) {
      const { xi, yi, x, y } = state.brush2d;
      if (s.v[xi] < x[0] || s.v[xi] > x[1] || s.v[yi] < y[0] || s.v[yi] > y[1]) return false;
    }
    for (const [i, r] of Object.entries(state.axisBrush)) {
      if (s.v[i] < r[0] || s.v[i] > r[1]) return false;
    }
    return true;
  }
  function brushActive() { return Boolean(state.brush2d) || Object.keys(state.axisBrush).length > 0; }
  function selected() { return state.data.solutions.filter(inBrush); }
  function seedColor(seed) {
    const seeds = state.data.seeds.map(s => s.seed);
    const index = seeds.indexOf(seed);
    return SEED_COLORS[(index >= 0 ? index : 0) % SEED_COLORS.length];
  }
  function ramp(t) { // sequential teal ramp, light -> dark
    const a = [214, 239, 233], b = [20, 117, 106];
    return `rgb(${a.map((c, k) => Math.round(c + (b[k] - c) * t)).join(",")})`;
  }
  function pointColor(s) {
    if (state.colorBy === "seed") return seedColor(s.seed);
    const i = keys().indexOf(state.colorBy);
    const [min, max] = extent(i);
    return ramp((s.v[i] - min) / (max - min || 1));
  }
  function emphasised(s) {
    const seedOk = state.seedFocus === "all" || String(s.seed) === state.seedFocus;
    return seedOk && (!brushActive() || inBrush(s));
  }

  /* ------------------------------------------------------------ scatter matrix */
  function renderMatrix() {
    const wrap = $("#pxMatrix");
    const k = keys();
    const n = k.length, cell = 148, pad = 26;
    const size = n * cell;
    const svg = el("svg", { viewBox: `0 0 ${size + pad} ${size + pad}`, class: "px-matrix-svg", role: "group",
      "aria-label": t("px.matrix_aria", { n: state.data.solutions.length, k: n }) }, SVG);
    const meta = state.data.objectives;
    for (let row = 0; row < n; row += 1) {
      for (let col = 0; col < n; col += 1) {
        const g = el("g", { transform: `translate(${pad + col * cell},${row * cell})` }, SVG);
        svg.append(g);
        if (row === col) {
          const [min, max] = extent(row);
          g.append(el("rect", { x: 4, y: 4, width: cell - 8, height: cell - 8, class: "px-diag" }, SVG));
          const t = el("text", { x: cell / 2, y: cell / 2 - 4, class: "px-diag-symbol", "text-anchor": "middle" }, SVG); t.textContent = meta[row].symbol; g.append(t);
          const u = el("text", { x: cell / 2, y: cell / 2 + 14, class: "px-diag-unit", "text-anchor": "middle" }, SVG); u.textContent = unitText(meta[row]); g.append(u);
          const r = el("text", { x: cell / 2, y: cell - 14, class: "px-diag-unit", "text-anchor": "middle" }, SVG); r.textContent = `${fmt(min, 1)} – ${fmt(max, 1)}`; g.append(r);
          continue;
        }
        if (col > row) continue;
        const xi = col, yi = row;
        const [x0, x1] = extent(xi), [y0, y1] = extent(yi);
        const sx = v => 8 + (v - x0) / (x1 - x0) * (cell - 16), sy = v => cell - 8 - (v - y0) / (y1 - y0) * (cell - 16);
        g.append(el("rect", { x: 2, y: 2, width: cell - 4, height: cell - 4, class: "px-cell" }, SVG));
        if (state.showExact && state.data.exact_front) {
          state.data.exact_front.points.forEach(p => {
            if (p[xi] === null || p[yi] === null) return;
            g.append(el("circle", { cx: sx(p[xi]), cy: sy(p[yi]), r: 3.2, class: "px-exact" }, SVG));
          });
        }
        state.data.solutions.forEach(s => {
          if (s.v[xi] === null || s.v[yi] === null) return;
          const on = emphasised(s);
          const c = el("circle", { cx: sx(s.v[xi]), cy: sy(s.v[yi]), r: s.id === state.focus ? 4.6 : 2.4,
            fill: pointColor(s), class: `px-pt${on ? "" : " px-dim"}${s.id === state.focus ? " px-focus" : ""}${state.compare.includes(s.id) ? " px-cmp" : ""}`,
            "data-id": s.id }, SVG);
          g.append(c);
        });
        if (state.brush2d && state.brush2d.xi === xi && state.brush2d.yi === yi) {
          const b = state.brush2d;
          g.append(el("rect", { x: sx(b.x[0]), y: sy(b.y[1]), width: sx(b.x[1]) - sx(b.x[0]), height: sy(b.y[0]) - sy(b.y[1]), class: "px-brush" }, SVG));
        }
        if (row === n - 1) { const t = el("text", { x: cell / 2, y: cell + 16, class: "px-axis", "text-anchor": "middle" }, SVG); t.textContent = meta[xi].symbol; g.append(t); }
        if (col === 0) { const t = el("text", { x: -10, y: cell / 2, class: "px-axis", "text-anchor": "middle", transform: `rotate(-90 -10 ${cell / 2})` }, SVG); t.textContent = meta[yi].symbol; g.append(t); }
        attachBrush(g, cell, { xi, yi, x0, x1, y0, y1 });
      }
    }
    svg.addEventListener("click", event => {
      const id = event.target?.dataset?.id;
      if (id) focusPortfolio(id);
    });
    wrap.replaceChildren(svg);
  }

  function attachBrush(g, cell, dom) {
    const hit = el("rect", { x: 2, y: 2, width: cell - 4, height: cell - 4, class: "px-hit" }, SVG);
    g.append(hit);
    let start = null, box = null;
    const local = e => {
      const p = g.ownerSVGElement.createSVGPoint(); p.x = e.clientX; p.y = e.clientY;
      return p.matrixTransform(g.getScreenCTM().inverse());
    };
    hit.addEventListener("pointerdown", e => {
      start = local(e); hit.setPointerCapture(e.pointerId);
      box = el("rect", { class: "px-brush", x: start.x, y: start.y, width: 0, height: 0 }, SVG); g.append(box);
    });
    hit.addEventListener("pointermove", e => {
      if (!start) return;
      const p = local(e);
      box.setAttribute("x", Math.min(p.x, start.x)); box.setAttribute("y", Math.min(p.y, start.y));
      box.setAttribute("width", Math.abs(p.x - start.x)); box.setAttribute("height", Math.abs(p.y - start.y));
    });
    hit.addEventListener("pointerup", e => {
      if (!start) return;
      const p = local(e);
      const dx = Math.abs(p.x - start.x), dy = Math.abs(p.y - start.y);
      const invX = v => dom.x0 + (v - 8) / (cell - 16) * (dom.x1 - dom.x0);
      const invY = v => dom.y0 + (cell - 8 - v) / (cell - 16) * (dom.y1 - dom.y0);
      if (dx < 3 && dy < 3) {
        // a click: pick the nearest point in this cell (user-driven focus, not a recommendation)
        const near = nearest(dom, invX(p.x), invY(p.y));
        start = null; box?.remove();
        if (near) focusPortfolio(near.id);
        return;
      }
      state.brush2d = { xi: dom.xi, yi: dom.yi, x: [invX(Math.min(p.x, start.x)), invX(Math.max(p.x, start.x))], y: [invY(Math.max(p.y, start.y)), invY(Math.min(p.y, start.y))] };
      start = null;
      refresh();
    });
  }
  function nearest(dom, x, y) {
    let best = null, bestD = Infinity;
    const rx = dom.x1 - dom.x0 || 1, ry = dom.y1 - dom.y0 || 1;
    state.data.solutions.forEach(s => {
      if (s.v[dom.xi] === null || s.v[dom.yi] === null) return;
      const d = ((s.v[dom.xi] - x) / rx) ** 2 + ((s.v[dom.yi] - y) / ry) ** 2;
      if (d < bestD) { bestD = d; best = s; }
    });
    return bestD < 0.004 ? best : null;
  }

  /* ------------------------------------------------------------ parallel coordinates */
  function renderParallel() {
    const wrap = $("#pxParallel");
    const k = keys(), meta = state.data.objectives;
    const W = 640, H = 230, top = 22, bottom = 30, left = 40, right = 72;
    const xs = k.map((_, i) => left + i * (W - left - right) / (k.length - 1));
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, class: "px-parallel-svg", role: "group",
      "aria-label": t("px.parallel_aria") }, SVG);
    const sy = (i, v) => { const [a, b] = extent(i); return top + (1 - (v - a) / (b - a)) * (H - top - bottom); };
    const lines = el("g", {}, SVG); svg.append(lines);
    const draw = (s, cls, color) => {
      if (s.v.some(v => v === null)) return;
      lines.append(el("polyline", { points: s.v.map((v, i) => `${xs[i]},${sy(i, v)}`).join(" "), class: cls, stroke: color, "data-id": s.id }, SVG));
    };
    state.data.solutions.filter(s => !emphasised(s)).forEach(s => draw(s, "px-line px-dim", "#b8ab98"));
    state.data.solutions.filter(emphasised).forEach(s => draw(s, "px-line", pointColor(s)));
    state.compare.forEach(id => { const s = state.data.solutions.find(x => x.id === id); if (s) draw(s, "px-line px-cmp-line", "#2d2925"); });
    if (state.focus) { const s = state.data.solutions.find(x => x.id === state.focus); if (s) draw(s, "px-line px-focus-line", "#c96e52"); }
    k.forEach((key, i) => {
      const g = el("g", {}, SVG); svg.append(g);
      g.append(el("line", { x1: xs[i], x2: xs[i], y1: top, y2: H - bottom, class: "px-pc-axis" }, SVG));
      const lab = el("text", { x: xs[i], y: H - 10, "text-anchor": "middle", class: "px-axis" }, SVG); lab.textContent = meta[i].symbol; g.append(lab);
      const [a, b] = extent(i);
      const hi = el("text", { x: xs[i] + 4, y: top - 6, class: "px-tick" }, SVG); hi.textContent = fmt(b, 1); g.append(hi);
      const lo = el("text", { x: xs[i] + 4, y: H - bottom + 12, class: "px-tick" }, SVG); lo.textContent = fmt(a, 1); g.append(lo);
      const r = state.axisBrush[i];
      if (r) g.append(el("rect", { x: xs[i] - 7, y: sy(i, r[1]), width: 14, height: sy(i, r[0]) - sy(i, r[1]), class: "px-axis-brush" }, SVG));
      const hit = el("rect", { x: xs[i] - 12, y: top, width: 24, height: H - top - bottom, class: "px-hit", tabindex: "0", role: "slider",
        "aria-label": t("px.axis_aria", { label: objLabel(meta[i]) }) }, SVG);
      g.append(hit);
      let startY = null;
      const toV = y => a + (1 - (y - top) / (H - top - bottom)) * (b - a);
      const localY = e => { const p = svg.createSVGPoint(); p.x = e.clientX; p.y = e.clientY; return p.matrixTransform(svg.getScreenCTM().inverse()).y; };
      hit.addEventListener("pointerdown", e => { startY = localY(e); hit.setPointerCapture(e.pointerId); });
      hit.addEventListener("pointerup", e => {
        if (startY === null) return;
        const y = localY(e);
        if (Math.abs(y - startY) < 3) delete state.axisBrush[i];
        else state.axisBrush[i] = [toV(Math.max(y, startY)), toV(Math.min(y, startY))];
        startY = null; refresh();
      });
      hit.addEventListener("keydown", e => { if (e.key === "Escape" && state.axisBrush[i]) { e.stopPropagation(); delete state.axisBrush[i]; refresh(); } });
    });
    svg.addEventListener("click", event => { const id = event.target?.dataset?.id; if (id) focusPortfolio(id); });
    wrap.replaceChildren(svg);
  }

  /* ------------------------------------------------------------ seeds (per-seed vs merged) */
  function renderSeeds() {
    const box = $("#pxSeeds");
    const seeds = state.data.seeds;
    if (!seeds.length) { box.replaceChildren(ui.missingBadge(t("px.seeds_missing"))); return; }
    const W = 300, H = 130, pad = 22;
    const maxLen = Math.max(...seeds.map(s => s.hv_curve.length));
    const all = seeds.flatMap(s => s.hv_curve).filter(v => v !== null);
    const lo = Math.min(...all), hi = Math.max(...all);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, class: "px-hv-svg", role: "img", "aria-label": t("px.hv_aria") }, SVG);
    seeds.forEach(s => {
      const pts = s.hv_curve.map((v, i) => v === null ? null : `${pad + i / Math.max(1, maxLen - 1) * (W - 2 * pad)},${H - pad - (v - lo) / (hi - lo || 1) * (H - 2 * pad)}`).filter(Boolean);
      const focus = state.seedFocus === String(s.seed);
      svg.append(el("polyline", { points: pts.join(" "), fill: "none", stroke: seedColor(s.seed), "stroke-width": focus ? 2.6 : 1.1, opacity: state.seedFocus === "all" || focus ? 1 : 0.25 }, SVG));
    });
    const label = el("text", { x: pad, y: 12, class: "px-tick" }, SVG); label.textContent = t("px.hv_range", { lo: fmt(lo, 3), hi: fmt(hi, 3), n: maxLen }); svg.append(label);
    const rows = seeds.map(s => {
      const q = s.quality_vs_exact || {};
      const contributed = state.data.solutions.filter(x => x.seed === s.seed).length;
      return `<tr><td><span class="px-swatch" style="background:${seedColor(s.seed)}"></span>${esc(s.seed)}</td><td>${esc(s.status)}</td>
        <td class="num">${ui.valueHtml(s.hv_final, 4)}</td><td class="num">${ui.valueHtml(q.hv_ratio, 4)}</td><td class="num">${ui.valueHtml(q.igd_plus, 4)}</td>
        <td class="num">${ui.valueHtml(s.feasibility_rate, 3)}</td><td class="num">${esc(contributed)}</td></tr>`;
    }).join("");
    const table = document.createElement("div");
    table.className = "table-scroll";
    table.innerHTML = `<table class="final-table"><caption>${ui.th("px.seed_caption")}</caption>
      <thead><tr><th>${ui.th("px.col.seed")}</th><th>${ui.th("fr.col.status")}</th><th>HV</th><th>${ui.th("px.col.hv_ratio")}</th><th>IGD+</th><th>${ui.th("px.col.feas")}</th><th>${ui.th("px.col.contrib")}</th></tr></thead><tbody>${rows}</tbody></table>`;
    const note = document.createElement("p");
    note.className = "px-note";
    note.textContent = t("px.seed_note");
    box.replaceChildren(svg, table, note);
  }

  /* ------------------------------------------------------------ selection list + compare */
  function renderSelection() {
    const list = $("#pxSelection");
    const sel = brushActive() ? selected() : [];
    $("#pxSelectionCount").textContent = brushActive() ? t("px.sel_count", { n: sel.length, total: state.data.solutions.length }) : t("px.sel_none", { total: state.data.solutions.length });
    if (!brushActive()) { list.replaceChildren(); return; }
    const ul = document.createElement("ul");
    ul.className = "px-sel-list";
    sel.slice(0, 60).forEach(s => {
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.type = "button"; b.className = "px-sel-item";
      b.textContent = `${s.id} · ${state.data.objectives.map((o, i) => `${o.symbol} ${fmt(s.v[i], 1)}`).join(" · ")} · ${s.nc} create / ${s.nu} upgrade`;
      b.addEventListener("click", () => focusPortfolio(s.id));
      li.append(b); ul.append(li);
    });
    list.replaceChildren(ul);
    if (sel.length > 60) { const more = document.createElement("p"); more.className = "px-note"; more.textContent = t("px.sel_more"); list.append(more); }
  }

  function jaccard(a, b) {
    const A = new Set(a), B = new Set(b);
    const inter = [...A].filter(x => B.has(x)).length, union = new Set([...A, ...B]).size;
    return union ? inter / union : 1;
  }
  function renderCompare() {
    const box = $("#pxCompare");
    if (!state.compare.length) { box.innerHTML = `<p class="px-note">${ui.th("px.cmp_empty")}</p>`; return; }
    const sols = state.compare.map(id => state.data.solutions.find(s => s.id === id)).filter(Boolean);
    const allIds = [...new Set(sols.flatMap(s => s.ids))].sort();
    const head = `<tr><th scope="col">${ui.th("px.col.criterion")}</th>${sols.map(s => `<th scope="col">${esc(s.id)} <button type="button" class="px-x" data-remove="${esc(s.id)}" aria-label="${ui.th("px.cmp_remove", { id: s.id })}">×</button></th>`).join("")}</tr>`;
    const objRows = state.data.objectives.map((o, i) => `<tr><th scope="row">${esc(o.symbol)} <small>${esc(unitText(o))}</small></th>${sols.map(s => `<td class="num">${ui.valueHtml(s.v[i], 2)}</td>`).join("")}</tr>`).join("");
    const kindRow = `<tr><th scope="row">create / upgrade</th>${sols.map(s => `<td class="num">${esc(s.nc)} / ${esc(s.nu)}</td>`).join("")}</tr>`;
    const seedRow = `<tr><th scope="row">${ui.th("px.source_seed")}</th>${sols.map(s => `<td class="num">${esc(s.seed ?? "—")}</td>`).join("")}</tr>`;
    const candRows = allIds.map(id => `<tr><th scope="row"><code>${esc(id)}</code></th>${sols.map(s => `<td>${s.ids.includes(id) ? "●" : ""}</td>`).join("")}</tr>`).join("");
    const pairs = [];
    for (let a = 0; a < sols.length; a += 1) for (let b = a + 1; b < sols.length; b += 1) pairs.push(`${esc(sols[a].id)}–${esc(sols[b].id)}: ${ui.formatNumber(jaccard(sols[a].ids, sols[b].ids), 3)}`);
    box.innerHTML = `<div class="table-scroll"><table class="final-table px-compare-table"><caption>${ui.th("px.cmp_caption")}</caption><thead>${head}</thead>
      <tbody>${objRows}${kindRow}${seedRow}${candRows || `<tr><td colspan="${sols.length + 1}">${ui.th("px.cmp_no_interventions")}</td></tr>`}</tbody></table></div>
      <p class="px-note">${ui.th("px.jaccard")}: ${pairs.join(" · ") || "—"}</p>`;
    box.querySelectorAll("[data-remove]").forEach(btn => btn.addEventListener("click", () => {
      state.compare = state.compare.filter(id => id !== btn.dataset.remove); refresh();
    }));
  }

  /* ------------------------------------------------------------ focus portfolio + map */
  async function focusPortfolio(id) {
    state.focus = id;
    refresh();
    const box = $("#pxPortfolio");
    box.setAttribute("aria-busy", "true");
    // Replace the previous portfolio at once so its buttons cannot act on a stale selection.
    box.innerHTML = `<p class="px-note">${ui.th("px.loading", { id })}</p>`;
    try {
      let p = state.portfolioCache.get(id);
      if (!p) { p = await api(`/final-runs/${encodeURIComponent(state.runId)}/portfolios/${encodeURIComponent(id)}`); state.portfolioCache.set(id, p); }
      if (state.focus !== id) return;
      renderPortfolio(p);
      state.mapMode = "portfolio";
      syncMapTabs();
      drawMap();
      ui.announce(t("px.focus_announce", { id }));
    } catch (error) {
      box.innerHTML = `<p class="final-warning" role="alert">${ui.th("px.portfolio_error", { error: error.message })}</p>`;
    } finally { box.removeAttribute("aria-busy"); }
  }

  function renderPortfolio(p) {
    const box = $("#pxPortfolio");
    const objRows = p.objectives.map(o => `<tr><th scope="row">${esc(o.symbol)}</th><td class="num">${ui.valueHtml(o.value, 2)}</td><td class="num">${ui.valueHtml(o.front_min, 2)}</td><td class="num">${ui.valueHtml(o.front_max, 2)}</td><td class="num">${o.share_at_or_below === null ? ui.missingHtml() : esc(ui.pct(o.share_at_or_below))}</td></tr>`).join("");
    const flagsText = c => ui.itemsText(c.scenario_flag_items, c.scenario_flags || []).join(", ") || t("common.none");
    const instrumentCell = c => `<td${c.implementation_instrument_rule ? ` title="${esc(c.implementation_instrument_rule)}"` : ""} data-instrument="${esc(c.implementation_instrument || "")}">${c.implementation_instrument ? esc(instrumentText(c)) : ui.missingHtml()}</td>`;
    const intRows = p.interventions.map(c => `<tr><td><code>${esc(c.candidate_id)}</code></td><td>${esc(c.kind || "—")}</td><td>${esc(codeLabel("audit", c.audit_class, c.audit_class_tr))}</td><td>${esc(codeLabel("own", c.ownership_class, c.ownership_class_tr))}</td>${instrumentCell(c)}<td>${esc(flagsText(c))}</td><td class="num">${ui.valueHtml(c.delta_capacity, 0)}</td><td class="num">${ui.valueHtml(c.cost_proxy, 0)}</td></tr>`).join("");
    const a = p.allocation || {};
    const allocReason = a.status === "veri_yok" ? t("sc.alloc.no_file") : a.status === "hash_uyusmuyor" ? t("sc.alloc.hash_mismatch") : (a.reason || t("sc.alloc.no_file"));
    const alloc = a.status === "dogrulandi"
      ? ui.th("px.alloc_verified", { served: fmt(a.served_demand, 1), unserved: fmt(a.unserved_demand, 1), mean: fmt(a.mean_cost_served_s, 1), n: a.facilities.length })
      : `${ui.missingHtml(allocReason)}`;
    const inputWarn = p.input_check?.all_match ? "" : `<p class="final-warning">${ui.th("sc.input_mismatch")}</p>`;
    const pdf = `${config.apiBaseUrl}/final-runs/${encodeURIComponent(p.run_id)}/portfolios/${encodeURIComponent(p.solution_id)}/scorecard.pdf${ui.lang() === "en" ? "?lang=en" : ""}`;
    box.innerHTML = `
      <header class="px-port-head"><div><p class="eyebrow">${ui.th("px.port_eyebrow")}</p><h4>${esc(p.solution_id)}</h4>
        <p class="px-note">${ui.th("px.port_meta", { seed: p.seed ?? "—", feasible: t(p.feasible ? "px.feasible" : "px.infeasible") })}</p></div>
        <div class="px-port-actions"><button type="button" class="btn-secondary" id="pxAddCompare">${ui.th("px.add_compare")}</button>
        <a class="btn-secondary px-pdf" href="${esc(pdf)}" target="_blank" rel="noopener">${ui.th("px.scorecard")}</a></div></header>
      ${inputWarn}
      <div class="table-scroll"><table class="final-table"><caption>${ui.th("px.obj_caption")}</caption>
        <thead><tr><th>${ui.th("sc.col.objective")}</th><th>${ui.th("sc.col.value")}</th><th>${ui.th("sc.col.front_min")}</th><th>${ui.th("sc.col.front_max")}</th><th>${ui.th("sc.col.share_below")}</th></tr></thead><tbody>${objRows}</tbody></table></div>
      <div class="table-scroll"><table class="final-table px-int-table"><caption>${ui.th("sc.h.interventions")}</caption><thead><tr><th>${ui.th("sc.col.candidate")}</th><th>${ui.th("sc.col.kind")}</th><th>${ui.th("sc.col.audit")}</th><th>${ui.th("sc.col.ownership")}</th><th>${ui.th("sc.col.instrument")}</th><th>${ui.th("sc.col.flags")}</th><th>ΔK</th><th>${ui.th("sc.col.q")}</th></tr></thead>
        <tbody>${intRows || `<tr><td colspan="8">${ui.th("sc.no_interventions")}</td></tr>`}</tbody></table></div>
      <p class="px-note px-instrument-note">${ui.th("instr.note")}</p>
      <p class="px-note">${alloc}</p>`;
    $("#pxAddCompare")?.addEventListener("click", () => {
      if (!state.compare.includes(p.solution_id)) {
        if (state.compare.length >= 3) state.compare.shift();
        state.compare.push(p.solution_id);
      }
      refresh();
      $("#pxCompare")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  }

  function ensureMap() {
    if (state.map || !window.maplibregl) return state.map;
    state.map = new window.maplibregl.Map({
      container: "pxMap", style: ui.localBasemapStyle(document.documentElement.dataset.theme),
      center: [27.14, 38.42], zoom: 12, attributionControl: true
    });
    state.map.addControl(new window.maplibregl.NavigationControl({ showCompass: false }), "top-right");
    state.map.addControl(new window.maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
    state.map.on("load", () => { state.mapLoaded = true; drawMap(); });
    document.addEventListener("paretiz:theme", event => ui.recolorLocalBasemap(state.map, event.detail.theme));
    return state.map;
  }
  function setSource(id, data) {
    const map = state.map;
    if (map.getSource(id)) map.getSource(id).setData(data);
    else map.addSource(id, { type: "geojson", data });
  }
  async function drawMap() {
    if (!ensureMap() || !state.mapLoaded) return;
    const map = state.map;
    const empty = { type: "FeatureCollection", features: [] };
    let freq = state.freqCache;
    if (!freq) {
      try { freq = state.freqCache = await api(`/final-runs/${encodeURIComponent(state.runId)}/frequency-map`); }
      catch (error) { $("#pxMapStatus").textContent = t("px.freq_error", { error: error.message }); freq = { sites: empty }; }
    }
    const portfolio = state.focus ? state.portfolioCache.get(state.focus) : null;
    setSource("px-freq", freq.sites || empty);
    setSource("px-sites", state.mapMode === "portfolio" && portfolio ? portfolio.sites : empty);
    setSource("px-fac", state.mapMode === "portfolio" && portfolio?.facilities ? portfolio.facilities : empty);
    if (!map.getLayer("px-freq-fill")) {
      map.addLayer({ id: "px-freq-fill", type: "fill", source: "px-freq", paint: {
        "fill-color": ["interpolate", ["linear"], ["coalesce", ["get", "frequency"], 0], 0, "#efe7da", 0.5, "#6cc3b5", 1, "#0b5f55"],
        "fill-opacity": 0.85, "fill-outline-color": "#6f665c" } });
      map.addLayer({ id: "px-freq-line", type: "line", source: "px-freq", paint: { "line-color": "#6f665c", "line-width": 0.6 } });
      map.addLayer({ id: "px-fac-circle", type: "circle", source: "px-fac", paint: {
        "circle-radius": ["interpolate", ["linear"], ["sqrt", ["coalesce", ["get", "flow"], 0]], 0, 2, 40, 16],
        "circle-color": ["match", ["get", "kind"], "create", "#14756a", "upgrade", "#c96e52", "#6f665c"],
        "circle-opacity": 0.55, "circle-stroke-color": "#ffffff", "circle-stroke-width": 0.8 } });
      map.addLayer({ id: "px-sites-fill", type: "fill", source: "px-sites", paint: {
        "fill-color": ["match", ["get", "kind"], "create", "#14756a", "upgrade", "#c96e52", "#2d2925"], "fill-opacity": 0.9 } });
      map.addLayer({ id: "px-sites-line", type: "line", source: "px-sites", paint: { "line-color": "#2d2925", "line-width": 1.6 } });
      map.on("click", "px-freq-fill", e => {
        const p = e.features?.[0]?.properties || {};
        new window.maplibregl.Popup().setLngLat(e.lngLat).setDOMContent(popupNode(p)).addTo(map);
      });
    }
    const showFreq = state.mapMode === "frequency";
    map.setPaintProperty("px-freq-fill", "fill-opacity", showFreq ? 0.85 : 0.25);
    const target = state.mapMode === "portfolio" && portfolio?.sites?.features?.length ? portfolio.sites : freq.sites;
    const bounds = new window.maplibregl.LngLatBounds();
    (target?.features || []).forEach(f => visit(f.geometry?.coordinates, c => bounds.extend(c)));
    (state.mapMode === "portfolio" && portfolio?.facilities?.features || []).forEach(f => visit(f.geometry?.coordinates, c => bounds.extend(c)));
    if (!bounds.isEmpty()) map.fitBounds(bounds, { padding: 40, maxZoom: 16, duration: 400 });
    const check = (portfolio || freq).input_check;
    $("#pxMapStatus").textContent = state.mapMode === "portfolio" && portfolio
      ? t("px.map_portfolio", { id: portfolio.solution_id, sites: portfolio.sites.features.length, fac: portfolio.facilities?.features?.length ?? 0, check: t(check?.all_match ? "px.geom_match" : "px.geom_mismatch") })
      : t("px.map_freq", { n: freq.sites?.features?.length ?? 0 });
  }
  function visit(coords, fn) {
    if (!Array.isArray(coords)) return;
    if (typeof coords[0] === "number") { fn(coords); return; }
    coords.forEach(c => visit(c, fn));
  }
  function popupNode(p) {
    const div = document.createElement("div");
    div.className = "px-popup";
    const strong = document.createElement("strong"); strong.textContent = p.candidate_id || t("px.popup.candidate");
    const lines = [
      [t("sc.col.kind"), p.kind], [t("px.popup.freq"), ui.pct(p.frequency)],
      [t("px.popup.seed_share"), ui.pct(p.share_of_seeds)],
      [t("px.popup.audit"), codeLabel("audit", p.audit_class, p.audit_class_tr)], [t("px.popup.ownership"), codeLabel("own", p.ownership_class, p.ownership_class_tr)],
      [t("sc.col.instrument"), instrumentText(p)]
    ];
    div.append(strong);
    lines.forEach(([k, v]) => { const row = document.createElement("div"); row.textContent = `${k}: ${v ?? t("common.no_data")}`; div.append(row); });
    return div;
  }
  function syncMapTabs() {
    document.querySelectorAll("[data-px-map]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.pxMap === state.mapMode)));
  }

  /* ------------------------------------------------------------ orchestration */
  function refresh() {
    if (!state.data) return;
    renderMatrix(); renderParallel(); renderSeeds(); renderSelection(); renderCompare();
    $("#pxClearBrush").disabled = !brushActive();
  }

  async function loadRun(runId) {
    state.runId = runId; state.brush2d = null; state.axisBrush = {}; state.focus = null; state.compare = [];
    state.portfolioCache.clear(); state.freqCache = null;
    await ui.i18nReady;
    $("#pxStatus").textContent = t("px.loading_run");
    try {
      state.data = await api(`/final-runs/${encodeURIComponent(runId)}/front`);
    } catch (error) {
      $("#pxStatus").textContent = t("fr.read_error", { error: error.message });
      return;
    }
    state.colorBy = "seed";
    state.seedFocus = "all";
    renderHeader();
    $("#pxShowExact").disabled = !state.data.exact_front;
    $("#pxPortfolio").innerHTML = `<p class="px-note">${ui.th("px.pick_hint")}</p>`;
    state.mapMode = "frequency"; syncMapTabs();
    refresh();
    drawMap();
  }

  function option(value, text) { const o = document.createElement("option"); o.value = value; o.textContent = text; return o; }
  function renderHeader() {
    const d = state.data;
    const ready = d.readiness?.research_result_ready;
    const badge = $("#pxReady");
    badge.className = ready ? "final-badge final-badge-ready" : "final-badge final-badge-not-final";
    badge.textContent = t(ready ? "ready.final" : "ready.not_final");
    badge.title = ui.itemsText(d.readiness?.reason_items, d.readiness?.reasons || []).join(" · ");
    $("#pxTitle").textContent = d.title || d.run_id;
    $("#pxStatus").textContent = t("px.status", {
      n: d.solutions.length, seeds: d.seeds.length,
      cost: t(d.cost_definition === "mean_per_served" ? "px.cost_mean" : "px.cost_total"),
      exact: d.exact_front ? t("px.exact_n", { n: d.exact_front.points.length }) : t("px.exact_none")
    });
    const colorSel = $("#pxColorBy");
    colorSel.replaceChildren(option("seed", t("px.source_seed")), ...d.objectives.map(o => option(o.key, t("px.color_obj", { symbol: o.symbol }))));
    colorSel.value = state.colorBy;
    const seedSel = $("#pxSeedFocus");
    seedSel.replaceChildren(option("all", t("px.seed_all")), ...d.seeds.map(s => option(String(s.seed), t("px.seed_n", { seed: s.seed }))));
    seedSel.value = state.seedFocus;
  }

  /** Language switch: re-render every visible text from the cached run, no refetch. */
  function relabel() {
    if ($("#paretoExplorer")?.hidden || !state.data) return;
    renderHeader();
    [...$("#pxRun").options].forEach(o => {
      const r = state.runs?.find(x => x.run_id === o.value);
      if (r) o.textContent = runOptionText(r);
    });
    refresh();
    const focused = state.focus && state.portfolioCache.get(state.focus);
    if (focused) renderPortfolio(focused);
    else $("#pxPortfolio").innerHTML = `<p class="px-note">${ui.th("px.pick_hint")}</p>`;
    drawMap();
  }
  function runOptionText(r) {
    return t("px.run_option", { title: r.title || r.run_id, superseded: r.superseded ? ` (${t("fr.superseded")})` : "", n: r.solution_count });
  }

  async function openExplorer(runId = null, opener = null) {
    state.opener = opener || document.activeElement;
    const win = $("#paretoExplorer");
    win.hidden = false;
    document.body.classList.add("px-open");
    const list = await api("/final-runs").catch(() => ({ runs: [] }));
    const sel = $("#pxRun");
    const runs = (list.runs || []).filter(r => !r.load_error);
    state.runs = runs;
    let showOld = $("#pxShowSuperseded").checked;
    if (!showOld && runs.length && runs.every(r => r.superseded)) {
      // No current run yet (paretiz_core is re-running): show the replaced runs, clearly labelled.
      showOld = true;
      $("#pxShowSuperseded").checked = true;
    }
    const visible = runs.filter(r => showOld || !r.superseded);
    await ui.i18nReady;
    sel.replaceChildren(...visible.map(r => option(r.run_id, runOptionText(r))));
    if (!visible.length) {
      $("#pxStatus").textContent = t("px.no_runs");
      return;
    }
    const target = visible.find(r => r.run_id === runId) ? runId : visible[0].run_id;
    sel.value = target;
    ensureMap();
    setTimeout(() => state.map?.resize(), 50);
    await loadRun(target);
    $("#pxClose").focus({ preventScroll: true });
  }
  function closeExplorer() {
    $("#paretoExplorer").hidden = true;
    document.body.classList.remove("px-open");
    state.opener?.focus?.({ preventScroll: true });
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (!$("#paretoExplorer")) return;
    $("#pxClose").addEventListener("click", closeExplorer);
    $("#pxRun").addEventListener("change", e => loadRun(e.target.value));
    $("#pxShowSuperseded").addEventListener("change", () => openExplorer(state.runId));
    $("#pxColorBy").addEventListener("change", e => { state.colorBy = e.target.value; refresh(); });
    $("#pxSeedFocus").addEventListener("change", e => { state.seedFocus = e.target.value; refresh(); });
    $("#pxShowExact").addEventListener("change", e => { state.showExact = e.target.checked; refresh(); });
    $("#pxClearBrush").addEventListener("click", () => { state.brush2d = null; state.axisBrush = {}; refresh(); });
    $("#pxGoto").addEventListener("submit", e => {
      e.preventDefault();
      const id = $("#pxGotoId").value.trim();
      if (state.data?.solutions.some(s => s.id === id)) focusPortfolio(id); else ui.announce(t("px.not_in_run", { id }));
    });
    document.querySelectorAll("[data-px-map]").forEach(b => b.addEventListener("click", () => { state.mapMode = b.dataset.pxMap; syncMapTabs(); drawMap(); }));
    document.querySelectorAll("[data-open-explorer]").forEach(b => b.addEventListener("click", () => openExplorer(null, b)));
    document.addEventListener("paretiz:lang", relabel);
    document.addEventListener("keydown", e => {
      if (e.key === "Escape" && !$("#paretoExplorer").hidden && !document.querySelector("#shortcutsDialog[open]")) {
        if (brushActive()) { state.brush2d = null; state.axisBrush = {}; refresh(); } else closeExplorer();
        e.stopImmediatePropagation();
      }
    }, true);
  });
  window.PARETIZ_EXPLORER = { open: openExplorer, close: closeExplorer, state };
})();
