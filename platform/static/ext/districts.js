/* PARETİZ ext module: districts — İlçe Karşılaştırma / District Comparison.
 *
 * The 11 FUR districts side by side, status quo and (optionally) after a published
 * portfolio: park m²/person, 5/10-min walk shares, emergency assembly m²/person,
 * served share and full-park share under the model's assignment, portfolio
 * interventions and cost proxy share, robustness classes, implementability counts.
 * Views: sortable table with inline bars, small multiples, radar (percentile across
 * the 11), choropleth on dissolved district outlines. Districts are never ranked;
 * sorting is the user's. Backend: /api/v1/ext/districts/* (api/extensions/districts.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/districts";
  const ID = "districts";
  const PFX = "ext-districts-";
  const RADAR_COLORS = ["#1f9b8e", "#c96e52", "#5b7fb8"];
  const VIEWS = ["table", "multi", "radar", "map"];

  ext.strings({
    tr: {
      "districts.title": "İlçe Karşılaştırma",
      "districts.subtitle": "11 ilçe yan yana: standartlar, model ataması, portföy, sağlamlık",
      "districts.explain": "Her değer kendi aracından okunur (Yeşil Alan Standartları, Hakkaniyet Etkisi, Park Kapasite Baskısı, Uygulanabilirlik, Sağlamlık Atlası). İlçeler alfabetik listelenir; sıralamayı siz seçersiniz, araç ilçeleri derecelendirmez.",
      "districts.run": "Koşu",
      "districts.no_run": "Koşu yok (yalnız standartlar)",
      "districts.solution": "Portföy (tahsis dosyası yayımlanmış)",
      "districts.sq_only": "Yalnız mevcut durum (S0000)",
      "districts.sol_opt": "{sid} · {n} aday",
      "districts.sol_event": "{sid} · Karar Odası'ndan",
      "districts.from_event": "Karar Odası'ndan gelen portföy kullanılıyor: {sid}",
      "districts.event_other_run": "Karar Odası'ndaki portföyün koşusu ({run}) bu listede yok.",
      "districts.state": "Durum",
      "districts.before": "Önce (mevcut durum)",
      "districts.after": "Sonra (portföy)",
      "districts.view.table": "Tablo",
      "districts.view.multi": "Küçük çoklu",
      "districts.view.radar": "Radar",
      "districts.view.map": "Harita",
      "districts.indicator": "Gösterge",
      "districts.view_lbl": "Görünüm",
      "districts.loading": "Kaynak araçlar okunuyor…",
      "districts.col.district": "İlçe",
      "districts.sort_hint": "Sütun başlığına tıklayarak sıralayın; ikinci tık yönü çevirir, üçüncü tık alfabetik düzene döner.",
      "districts.ref": "referans {v}",
      "districts.fur": "FUR toplamı",
      "districts.delta": "fark",
      "districts.pick": "Radar için seç",
      "districts.radar_hint": "Radar için tabloda 2–3 ilçe seçin. Eksen değeri 11 ilçe içindeki yüzdelik konumdur (en düşük 0, en yüksek 100); iyilik ya da öncelik yargısı taşımaz.",
      "districts.radar_max": "En çok 3 ilçe seçilebilir.",
      "districts.radar_need": "Henüz {n} ilçe seçili; en az 2 seçin.",
      "districts.multi_hint": "Her küçük grafik bir göstergedir; çubuklar 11 ilçe, kesikli çizgi standart referansıdır.",
      "districts.map_hint": "Harita seçili göstergeyi ilçe sınırlarında gösterir (391 mahalle EPSG:5253'te birleştirildi). Gri: Veri yok.",
      "districts.map_breaks": "Sınıflar: 11 ilçe değerinin eşit aralıkları",
      "districts.csv": "CSV indir",
      "districts.xlsx": "XLSX indir",
      "districts.notes": "Notlar",
      "districts.sources": "Kaynaklar: standartlar {std} · model ataması {eq} · kapasite {cr} · uygulanabilirlik {fe} · sağlamlık {rb} ({mode})",
      "districts.src_ok": "var",
      "districts.src_no": "yok",
      "districts.mode.gundelik": "gündelik",
      "districts.mode.afet": "afet",
      "districts.pf_only": "Portföy seçilince dolar",
      "districts.group.base": "Temel",
      "districts.group.daily": "Gündelik standartlar",
      "districts.group.emergency": "Afet standardı",
      "districts.group.model": "Model ataması",
      "districts.group.portfolio": "Portföy",
      "districts.group.robust": "Sağlamlık sınıfları",
      "districts.group.feasible": "Uygulanabilirlik",
      "districts.short.pop": "Nüfus",
      "districts.short.park_m2_pc": "Park m²/kişi",
      "districts.short.walk5": "5 dk yürüyüş",
      "districts.short.walk10": "10 dk yürüyüş",
      "districts.short.assembly_m2_pc": "Toplanma m²/kişi",
      "districts.short.served_share": "Hizmet alan pay",
      "districts.short.full_share": "Dolu park payı",
      "districts.short.n_interventions": "Müdahale",
      "districts.short.cost_share": "Maliyet payı",
      "districts.short.robust_kararli": "Her senaryoda",
      "districts.short.robust_kosullu": "Koşullu",
      "districts.short.robust_nadir": "Nadir",
      "districts.short.impl_review": "İnceleme",
      "districts.short.impl_process": "Edinim/plan",
      "districts.short.impl_verify": "Tescil",
      "districts.short.impl_public": "Kamu"
    },
    en: {
      "districts.title": "District Comparison",
      "districts.subtitle": "The 11 districts side by side: standards, model assignment, portfolio, robustness",
      "districts.explain": "Every value is read from its own tool (Green-Space Standards, Equity Impact, Park Capacity Pressure, Implementability, Robustness Atlas). Districts are listed alphabetically; you choose the sorting, the tool does not rank districts.",
      "districts.run": "Run",
      "districts.no_run": "No run (standards only)",
      "districts.solution": "Portfolio (with published allocations)",
      "districts.sq_only": "Status quo only (S0000)",
      "districts.sol_opt": "{sid} · {n} candidates",
      "districts.sol_event": "{sid} · from the Decision Room",
      "districts.from_event": "Using the portfolio from the Decision Room: {sid}",
      "districts.event_other_run": "The Decision Room portfolio's run ({run}) is not in this list.",
      "districts.state": "State",
      "districts.before": "Before (status quo)",
      "districts.after": "After (portfolio)",
      "districts.view.table": "Table",
      "districts.view.multi": "Small multiples",
      "districts.view.radar": "Radar",
      "districts.view.map": "Map",
      "districts.indicator": "Indicator",
      "districts.view_lbl": "View",
      "districts.loading": "Reading the source tools…",
      "districts.col.district": "District",
      "districts.sort_hint": "Click a column header to sort; a second click reverses, a third returns to alphabetical order.",
      "districts.ref": "reference {v}",
      "districts.fur": "FUR total",
      "districts.delta": "change",
      "districts.pick": "Select for radar",
      "districts.radar_hint": "Select 2–3 districts in the table for the radar. Each axis is the percentile position among the 11 districts (lowest 0, highest 100); it carries no judgement of better or priority.",
      "districts.radar_max": "At most 3 districts can be selected.",
      "districts.radar_need": "{n} district(s) selected; select at least 2.",
      "districts.multi_hint": "Each small chart is one indicator; bars are the 11 districts, the dashed line is the standard's reference.",
      "districts.map_hint": "The map shows the chosen indicator on district outlines (391 neighbourhoods dissolved in EPSG:5253). Grey: No data.",
      "districts.map_breaks": "Classes: equal intervals of the 11 district values",
      "districts.csv": "Download CSV",
      "districts.xlsx": "Download XLSX",
      "districts.notes": "Notes",
      "districts.sources": "Sources: standards {std} · model assignment {eq} · capacity {cr} · implementability {fe} · robustness {rb} ({mode})",
      "districts.src_ok": "yes",
      "districts.src_no": "no",
      "districts.mode.gundelik": "everyday",
      "districts.mode.afet": "disaster",
      "districts.pf_only": "Filled when a portfolio is chosen",
      "districts.group.base": "Base",
      "districts.group.daily": "Everyday standards",
      "districts.group.emergency": "Disaster standard",
      "districts.group.model": "Model assignment",
      "districts.group.portfolio": "Portfolio",
      "districts.group.robust": "Robustness classes",
      "districts.group.feasible": "Implementability",
      "districts.short.pop": "Population",
      "districts.short.park_m2_pc": "Park m²/person",
      "districts.short.walk5": "5-min walk",
      "districts.short.walk10": "10-min walk",
      "districts.short.assembly_m2_pc": "Assembly m²/person",
      "districts.short.served_share": "Served share",
      "districts.short.full_share": "Full-park share",
      "districts.short.n_interventions": "Interventions",
      "districts.short.cost_share": "Cost share",
      "districts.short.robust_kararli": "Every scenario",
      "districts.short.robust_kosullu": "Conditional",
      "districts.short.robust_nadir": "Rare",
      "districts.short.impl_review": "Review",
      "districts.short.impl_process": "Acquisition/plan",
      "districts.short.impl_verify": "Registry",
      "districts.short.impl_public": "Public"
    }
  });

  const S = { runs: [], run: "", sols: [], sol: "", state: "after", view: "table", ind: "park_m2_pc", res: null, geo: null,
    busy: false, event: null, sort: null, picked: [] };
  let panelApi = null, bound = false, reqSeq = 0;
  const isOpen = () => panelApi && !panelApi.el.hidden;
  const en = () => ext.lang() === "en";
  const nd = () => `<span class="districts-nd">${esc(t("ext.no_data"))}</span>`;
  const indicators = () => (S.res && S.res.indicators) || [];
  const indOf = id => indicators().find(i => i.id === id);
  const label = ind => en() ? ind.en : ind.tr;
  const short = id => t(`districts.short.${id}`);
  const stateKey = () => (!S.res || S.res.is_status_quo) ? "before" : S.state;

  function fmtVal(v, f) {
    if (v === null || v === undefined || !Number.isFinite(+v)) return null;
    if (f === "pct") { const s = ext.fmt(100 * v, 1); return en() ? `${s}%` : `%${s}`; }
    if (f === "int") return ext.fmt(v, 0);
    return ext.fmt(v, f === "2" ? 2 : 1);
  }
  function fmtDelta(v, f) {
    if (v === null || v === undefined || !Number.isFinite(+v) || Math.abs(v) < 1e-9) return "";
    const sign = v > 0 ? "+" : "−", a = Math.abs(v);
    const num = f === "pct" ? ext.fmt(100 * a, 1) : ext.fmt(a, f === "int" ? 0 : f === "2" ? 2 : 1);
    if (/^0([.,]0+)?$/.test(num)) return "";   // below display precision: no change shown
    return `${sign}${num}${f === "pct" ? ` ${en() ? "pts" : "puan"}` : ""}`;
  }
  const valueOf = (row, id, key = stateKey()) => { const c = row.values[id]; return c ? c[key] : null; };

  ext.on("portfolio", d => {
    if (!d || !d.run_id || !d.solution_id) return;
    S.event = { run: String(d.run_id), sid: String(d.solution_id) };
    if (isOpen()) applyEvent();
  });

  async function applyEvent() {
    if (!S.event) return;
    if (!S.runs.some(r => r.run_id === S.event.run)) { render(); return; }
    if (S.run !== S.event.run) { S.run = S.event.run; await loadSolutions(); }
    S.sol = S.event.sid; S.state = "after";
    await loadTable();
  }
  async function loadStatus() {
    try {
      const r = await ext.api(`${API}/status`);
      S.runs = r.runs || [];
      if (r.provenance) panelApi.setProvenance(r.provenance);
      if (S.event && S.runs.some(x => x.run_id === S.event.run)) return applyEvent();
      if (!S.run && S.runs.length) { S.run = S.runs[0].run_id; await loadSolutions(); }
      await loadTable();
    } catch (e) { render(); ext.toast(t("ext.error", { msg: e.message }), 6000); }
  }
  async function loadSolutions() {
    S.sols = [];
    if (!S.run) { render(); return; }
    try {
      const r = await ext.api(`${API}/solutions?run_id=${encodeURIComponent(S.run)}`);
      S.sols = r.solutions || [];
    } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 6000); }
    render();
  }
  async function loadGeo() {
    if (S.geo) return S.geo;
    try { S.geo = await ext.api(`${API}/geojson`); } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 6000); }
    return S.geo;
  }
  function query(extra = "") {
    const q = [];
    if (S.run) q.push(`run_id=${encodeURIComponent(S.run)}`);
    if (S.run && S.sol) q.push(`solution_id=${encodeURIComponent(S.sol)}`);
    if (extra) q.push(extra);
    return q.length ? `?${q.join("&")}` : "";
  }
  async function loadTable() {
    const seq = ++reqSeq;
    S.busy = true; panelApi.busy(true); render();
    try {
      const res = await ext.api(`${API}/table${query()}`);
      if (seq !== reqSeq) return;
      S.res = res; if (res.provenance) panelApi.setProvenance(res.provenance);
      if (!indOf(S.ind)) S.ind = "park_m2_pc";
    } catch (e) { if (seq === reqSeq) { S.res = null; ext.toast(t("ext.error", { msg: e.message }), 6000); } }
    finally { if (seq === reqSeq) { S.busy = false; panelApi.busy(false); render(); drawMap(); } }
  }

  /* ---------------- table ---------------- */
  function sortedRows() {
    const rows = [...((S.res && S.res.districts) || [])];
    if (!S.sort) return rows.sort((a, b) => a.ilce_ad.localeCompare(b.ilce_ad, "tr"));
    const { id, dir } = S.sort;
    const val = r => id === "_name" ? null : valueOf(r, id);
    if (id === "_name") return rows.sort((a, b) => dir * a.ilce_ad.localeCompare(b.ilce_ad, "tr"));
    return rows.sort((a, b) => {
      const x = val(a), y = val(b);
      if (x === null && y === null) return a.ilce_ad.localeCompare(b.ilce_ad, "tr");
      if (x === null) return 1; if (y === null) return -1;     // Veri yok always last, whatever the direction
      return dir * (x - y) || a.ilce_ad.localeCompare(b.ilce_ad, "tr");
    });
  }
  function columnMax(id) {
    const vals = (S.res.districts || []).flatMap(r => [r.values[id].before, r.values[id].after]).filter(v => v !== null && Number.isFinite(+v));
    return vals.length ? Math.max(...vals.map(Math.abs)) : null;
  }
  function tableHtml() {
    const inds = indicators(), k = stateKey(), rows = sortedRows();
    const max = Object.fromEntries(inds.map(i => [i.id, columnMax(i.id)]));
    const arrow = id => S.sort && S.sort.id === id ? (S.sort.dir > 0 ? " ▲" : " ▼") : "";
    const aria = id => S.sort && S.sort.id === id ? (S.sort.dir > 0 ? "ascending" : "descending") : "none";
    const groups = [];
    inds.forEach(i => { const g = groups[groups.length - 1]; if (g && g.key === i.group) g.n++; else groups.push({ key: i.group, n: 1 }); });
    const head1 = `<tr><th rowspan="2" class="districts-pick-h"><span class="districts-sr">${esc(t("districts.pick"))}</span></th><th rowspan="2" aria-sort="${aria("_name")}"><button type="button" class="districts-sort" data-sort="_name">${esc(t("districts.col.district"))}${arrow("_name")}</button></th>${groups.map(g => `<th colspan="${g.n}" class="districts-gh">${esc(t("districts.group." + g.key))}</th>`).join("")}</tr>`;
    const head2 = `<tr>${inds.map(i => `<th aria-sort="${aria(i.id)}" title="${esc(label(i))}${i.ref ? ` · ${esc(t("districts.ref", { v: ext.fmt(i.ref, 1) }))}` : ""}"><button type="button" class="districts-sort" data-sort="${esc(i.id)}">${esc(short(i.id))}${arrow(i.id)}</button></th>`).join("")}</tr>`;
    const bodyRows = rows.map(r => {
      const picked = S.picked.includes(r.ilce_key);
      const cells = inds.map(i => {
        const v = valueOf(r, i.id), c = r.values[i.id];
        if (v === null || v === undefined) return `<td class="num">${i.kind === "pf" && !S.res.solution_id ? `<span class="districts-nd" title="${esc(t("districts.pf_only"))}">—</span>` : nd()}</td>`;
        const w = max[i.id] ? Math.max(2, Math.round(100 * Math.abs(v) / max[i.id])) : 0;
        const refPos = i.ref && max[i.id] ? Math.min(100, 100 * i.ref / max[i.id]) : null;
        const below = i.ref ? v < i.ref : false;
        const d = k === "after" && i.kind === "ba" ? fmtDelta(c.delta, i.fmt) : "";
        return `<td class="num"><div class="districts-cell"><span>${esc(fmtVal(v, i.fmt))}</span>${d ? `<small class="districts-d">${esc(d)}</small>` : ""}</div>
          <div class="districts-bar" aria-hidden="true"><i class="${below ? "below" : ""}" style="width:${w}%"></i>${refPos !== null ? `<b style="left:${refPos.toFixed(1)}%"></b>` : ""}</div></td>`;
      }).join("");
      return `<tr data-key="${esc(r.ilce_key)}"><td class="districts-pick"><input type="checkbox" data-pick="${esc(r.ilce_key)}" ${picked ? "checked" : ""} aria-label="${esc(t("districts.pick"))}: ${esc(r.ilce_ad)}"></td><th scope="row" class="districts-name">${esc(r.ilce_ad)}</th>${cells}</tr>`;
    }).join("");
    const fur = S.res.fur || {};
    const furCell = id => {
      const map = { pop: fur.pop, park_m2_pc: fur[`park_m2_pc_${k}`], assembly_m2_pc: fur[`assembly_m2_pc_${k}`], served_share: fur[`served_share_${k}`],
        n_interventions: k === "after" ? fur.n_interventions : null };
      const i = indOf(id), v = map[id];
      // missing FUR total (no aggregate for this indicator, or source unavailable) = "Veri yok", never blank or 0
      return `<td class="num">${v === undefined || v === null || !Number.isFinite(+v) ? nd() : esc(fmtVal(v, i.fmt))}</td>`;
    };
    const foot = `<tr class="districts-fur"><td></td><th scope="row">${esc(t("districts.fur"))}</th>${inds.map(i => furCell(i.id)).join("")}</tr>`;
    return `<p class="districts-muted districts-small">${esc(t("districts.sort_hint"))}</p>
      <div class="ext-table-wrap districts-tw"><table class="ext-table districts-table"><thead>${head1}${head2}</thead><tbody>${bodyRows}</tbody><tfoot>${foot}</tfoot></table></div>`;
  }

  /* ---------------- small multiples ---------------- */
  function multiInds() { return indicators().filter(i => (S.res.districts || []).some(r => valueOf(r, i.id) !== null)); }
  function drawMulti() {
    const el = panelApi.body.querySelector(".districts-multi"); if (!el || !S.res) return;
    const inds = multiInds(), rows = sortedRows(), k = stateKey();
    const cols = el.clientWidth < 520 ? 2 : 3, cellH = 132, n = inds.length, nrows = Math.ceil(n / cols);
    el.style.height = `${Math.max(1, nrows) * cellH + 8}px`;
    const names = rows.map(r => r.ilce_ad);
    const showBefore = k === "after";
    ext.chart(el, th => {
      const grid = [], xAxis = [], yAxis = [], series = [], title = [];
      inds.forEach((ind, ix) => {
        const c = ix % cols, r = Math.floor(ix / cols), w = 100 / cols;
        grid.push({ left: `${c * w + 1}%`, width: `${w - 3}%`, top: r * cellH + 22, height: cellH - 40, containLabel: true });
        title.push({ text: short(ind.id), left: `${c * w + 2.5}%`, top: r * cellH + 2, textStyle: { fontSize: 11, fontWeight: 600, color: th.text } });
        xAxis.push({ gridIndex: ix, type: "category", data: names, axisLabel: { show: false }, axisTick: { show: false }, axisLine: { lineStyle: { color: th.grid } } });
        yAxis.push({ gridIndex: ix, type: "value", splitNumber: 2, axisLabel: { color: th.muted, fontSize: 9, formatter: v => ind.fmt === "pct" ? `${Math.round(v * 100)}` : Math.abs(v) >= 10000 ? `${ext.fmt(v / 1000, 0)}${en() ? "k" : "b"}` : ext.fmt(v, ind.fmt === "2" ? 1 : 0) }, splitLine: { lineStyle: { color: th.grid } } });
        const mk = ind.ref ? { silent: true, symbol: "none", lineStyle: { type: "dashed", color: "#c96e52" }, label: { show: false }, data: [{ yAxis: ind.ref }] } : undefined;
        if (showBefore && ind.kind === "ba") series.push({ name: t("districts.before"), type: "bar", xAxisIndex: ix, yAxisIndex: ix, barGap: "0%", data: rows.map(r => valueOf(r, ind.id, "before")), itemStyle: { color: "#9a9087" } });
        series.push({ name: t(k === "after" ? "districts.after" : "districts.before"), type: "bar", xAxisIndex: ix, yAxisIndex: ix, data: rows.map(r => valueOf(r, ind.id, k)), itemStyle: { color: "#1f9b8e" }, markLine: mk });
      });
      return { title, grid, xAxis, yAxis, series, animation: false,
        tooltip: { trigger: "item", formatter: p => { const ind = inds[p.seriesIndex === undefined ? 0 : series[p.seriesIndex].xAxisIndex]; return `${esc(p.name)}<br>${esc(short(ind.id))} · ${esc(p.seriesName)}: ${esc(fmtVal(p.value, ind.fmt) ?? t("ext.no_data"))}`; } } };
    });
  }

  /* ---------------- radar ---------------- */
  function drawRadar() {
    const el = panelApi.body.querySelector(".districts-radar"); if (!el || !S.res) return;
    const rows = (S.res.districts || []).filter(r => S.picked.includes(r.ilce_key));
    if (rows.length < 2) { const c = window.echarts && window.echarts.getInstanceByDom(el); if (c) c.dispose(); el.innerHTML = `<p class="districts-muted">${esc(t("districts.radar_need", { n: rows.length }))}</p>`; return; }
    el.innerHTML = "";
    const k = stateKey();
    const inds = indicators().filter(i => (S.res.districts || []).some(r => r.values[i.id][`pct_${k}`] !== null && r.values[i.id][`pct_${k}`] !== undefined));
    ext.chart(el, th => ({
      legend: { bottom: 0, textStyle: { color: th.text, fontSize: 11 } },
      tooltip: { trigger: "item", formatter: p => `${esc(p.name)}<br>${inds.map((i, j) => { const r = rows.find(x => x.ilce_ad === p.name); const v = valueOf(r, i.id, k); return `${esc(short(i.id))}: ${esc(fmtVal(v, i.fmt) ?? t("ext.no_data"))} (${p.value[j] === null ? "—" : Math.round(p.value[j])})`; }).join("<br>")}` },
      radar: { radius: "62%", center: ["50%", "48%"], indicator: inds.map(i => ({ name: short(i.id), max: 100, min: 0 })),
        axisName: { color: th.muted, fontSize: 10 }, splitLine: { lineStyle: { color: th.grid } }, splitArea: { show: false }, axisLine: { lineStyle: { color: th.grid } } },
      series: [{ type: "radar", data: rows.map((r, j) => ({ name: r.ilce_ad, value: inds.map(i => r.values[i.id][`pct_${k}`]),
        lineStyle: { color: RADAR_COLORS[j], width: 2 }, itemStyle: { color: RADAR_COLORS[j] }, areaStyle: { color: RADAR_COLORS[j], opacity: 0.12 } })) }]
    }));
  }

  /* ---------------- map ---------------- */
  function classColors(values, k = 5) {
    const v = values.filter(x => x !== null && Number.isFinite(x));
    if (!v.length) return { breaks: [], colors: [] };
    const lo = Math.min(...v), hi = Math.max(...v);
    const n = lo === hi ? 1 : k, step = (hi - lo) / n;
    return { breaks: Array.from({ length: n + 1 }, (_, i) => lo + i * step), colors: ext.ramp("teal", Math.max(n, 2)).slice(0, n) };
  }
  function legendHtml() {
    if (!S.res || !S.geo) return "";
    const ind = indOf(S.ind); if (!ind) return "";
    const vals = S.res.districts.map(r => valueOf(r, S.ind));
    const { breaks, colors } = classColors(vals);
    const items = colors.map((c, i) => `<span><i style="background:${c}"></i>${esc(fmtVal(breaks[i], ind.fmt))}–${esc(fmtVal(breaks[i + 1], ind.fmt))}</span>`).join("");
    return `<div class="districts-legend">${items}<span><i class="nd"></i>${esc(t("ext.no_data"))}</span></div><p class="districts-muted districts-small">${esc(t("districts.map_breaks"))}${ind.ref ? ` · ${esc(t("districts.ref", { v: ext.fmt(ind.ref, 1) }))}` : ""}</p>`;
  }
  function drawMap() {
    if (!isOpen() || S.view !== "map" || !S.res) { if (S.view !== "map") ext.removeByPrefix(PFX); return; }
    loadGeo().then(geo => {
      if (!geo || !isOpen() || S.view !== "map") return;
      const legendEl = panelApi.body.querySelector(".districts-map-legend"); if (legendEl) legendEl.innerHTML = legendHtml();
      ext.whenMap(m => {
        const ind = indOf(S.ind);
        const byKey = Object.fromEntries(S.res.districts.map(r => [r.ilce_key, r]));
        const vals = S.res.districts.map(r => valueOf(r, S.ind));
        const { breaks, colors } = classColors(vals);
        const colorOf = v => { if (v === null || v === undefined) return null; let i = colors.length - 1; for (let j = 0; j < colors.length; j++) { if (v <= breaks[j + 1] + 1e-12) { i = j; break; } } return colors[i]; };
        const feats = geo.features.map(f => {
          const r = byKey[f.properties.ilce_key]; const v = r ? valueOf(r, S.ind) : null;
          return { type: "Feature", geometry: f.geometry, properties: { k: f.properties.ilce_key, n: f.properties.ilce_ad, v, s: v === null ? t("ext.no_data") : fmtVal(v, ind.fmt), _c: colorOf(v) || (ext.isDark() ? "#4a443d" : "#d9d2c7"), nd: v === null ? 1 : 0 } };
        });
        ext.setGeoJSON(PFX + "poly", { type: "FeatureCollection", features: feats });
        ext.addLayerOnce({ id: PFX + "fill", type: "fill", source: PFX + "poly", paint: { "fill-color": ["get", "_c"], "fill-opacity": 0.66 } });
        ext.addLayerOnce({ id: PFX + "line", type: "line", source: PFX + "poly", paint: { "line-color": ext.isDark() ? "#f1ebe2" : "#2d2925", "line-width": 1.2, "line-opacity": 0.75 } });
        if (!m.__districtsBound) {
          m.__districtsBound = true;
          m.on("click", PFX + "fill", ev => {
            if (ext.isDrawing() || !ev.features || !ev.features.length) return;
            const p = ev.features[0].properties, i = indOf(S.ind);
            new window.maplibregl.Popup({ closeButton: true, maxWidth: "260px" }).setLngLat(ev.lngLat)
              .setHTML(`<strong>${esc(p.n)}</strong><br>${esc(i ? label(i) : "")}: ${esc(p.s)}`).addTo(m);
          });
          m.on("mouseenter", PFX + "fill", () => { m.getCanvas().style.cursor = "pointer"; });
          m.on("mouseleave", PFX + "fill", () => { m.getCanvas().style.cursor = ""; });
        }
        if (!S._fitted) { S._fitted = true; fitBelowPanel(m, geo); }
      });
    });
  }

  function fitBelowPanel(m, fc) {
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const walk = c => { if (typeof c[0] === "number") { minX = Math.min(minX, c[0]); maxX = Math.max(maxX, c[0]); minY = Math.min(minY, c[1]); maxY = Math.max(maxY, c[1]); } else c.forEach(walk); };
    fc.features.forEach(f => walk(f.geometry.coordinates));
    if (!Number.isFinite(minX)) return;
    const mr = m.getContainer().getBoundingClientRect(), pr = panelApi.el.getBoundingClientRect();
    // keep the outlines visible below the panel when it covers the upper part of the map
    const top = Math.max(30, Math.min(mr.height * 0.6, pr.bottom - mr.top + 16));
    m.fitBounds([[minX, minY], [maxX, maxY]], { padding: { top, bottom: 40, left: 30, right: 30 }, duration: 600 });
  }

  /* ---------------- rendering ---------------- */
  function sourcesLine(res) {
    const s = res.sources || {}, ok = x => t(x && x.available ? "districts.src_ok" : "districts.src_no");
    return t("districts.sources", { std: ok(s.standards), eq: ok(s.equity), cr: ok(s.crowding), fe: ok(s.feasible), rb: ok(s.robust),
      mode: t(`districts.mode.${(s.robust && s.robust.mode) || "gundelik"}`) });
  }
  function render() {
    if (!panelApi) return;
    const res = S.res;
    const runOpts = `<option value="">${esc(t("districts.no_run"))}</option>` + S.runs.map(r => `<option value="${esc(r.run_id)}" ${r.run_id === S.run ? "selected" : ""}>${esc(r.run_id)}</option>`).join("");
    const known = S.sols.some(s => s.solution_id === S.sol);
    const solOpts = `<option value="">${esc(t("districts.sq_only"))}</option>`
      + (S.sol && !known ? `<option value="${esc(S.sol)}" selected>${esc(t("districts.sol_event", { sid: S.sol }))}</option>` : "")
      + S.sols.map(s => `<option value="${esc(s.solution_id)}" ${s.solution_id === S.sol ? "selected" : ""}>${esc(t("districts.sol_opt", { sid: s.solution_id, n: s.n_selected }))}</option>`).join("");
    let ev = "";
    if (S.event) ev = S.runs.some(r => r.run_id === S.event.run) ? (S.sol === S.event.sid && S.run === S.event.run ? `<p class="districts-event">${esc(t("districts.from_event", { sid: S.event.sid }))}</p>` : "")
      : `<p class="districts-muted districts-small">${esc(t("districts.event_other_run", { run: S.event.run }))}</p>`;
    const indOpts = indicators().map(i => `<option value="${esc(i.id)}" ${i.id === S.ind ? "selected" : ""}>${esc(label(i))}</option>`).join("");
    const chips = (name, values, cur, lbl, disabled = false) => `<div class="districts-row" role="group" aria-label="${esc(lbl)}"><span class="districts-lbl">${esc(lbl)}</span>${values.map(v => `<button type="button" class="districts-chip" data-${name}="${v}" aria-pressed="${cur === v}" ${disabled ? "disabled" : ""}>${esc(t(name === "state" ? `districts.${v}` : `districts.view.${v}`))}</button>`).join("")}</div>`;
    const notes = res && res.notes && res.notes.length ? `<details class="districts-notes"><summary>${esc(t("districts.notes"))} (${res.notes.length})</summary><ul>${res.notes.map(n => `<li>${esc(en() ? n.en : n.tr)}</li>`).join("")}</ul></details>` : "";
    const exportMode = res && !res.is_status_quo ? "both" : "before";
    let viewHtml = "";
    if (res) {
      if (S.view === "table") viewHtml = tableHtml();
      else if (S.view === "multi") viewHtml = `<p class="districts-muted districts-small">${esc(t("districts.multi_hint"))}</p><div class="ext-chart districts-multi"></div>`;
      else if (S.view === "radar") viewHtml = `<p class="districts-muted districts-small">${esc(t("districts.radar_hint"))}</p><div class="districts-picks">${(res.districts || []).map(r => `<label><input type="checkbox" data-pick="${esc(r.ilce_key)}" ${S.picked.includes(r.ilce_key) ? "checked" : ""}> ${esc(r.ilce_ad)}</label>`).join("")}</div><div class="ext-chart districts-radar"></div>`;
      else viewHtml = `<label class="ext-field districts-field"><span>${esc(t("districts.indicator"))}</span><select data-ind>${indOpts}</select></label><p class="districts-muted districts-small">${esc(t("districts.map_hint"))}</p><div class="districts-map-legend">${legendHtml()}</div>`;
    }
    panelApi.body.innerHTML = `<div class="districts-root">
      <p class="districts-intro">${esc(t("districts.explain"))}</p>
      <div class="districts-pickers">
        <label class="ext-field districts-field"><span>${esc(t("districts.run"))}</span><select data-run>${runOpts}</select></label>
        <label class="ext-field districts-field"><span>${esc(t("districts.solution"))}</span><select data-sol ${S.run ? "" : "disabled"}>${solOpts}</select></label>
      </div>
      ${ev}
      ${chips("state", ["before", "after"], stateKey(), t("districts.state"), !res || res.is_status_quo)}
      ${chips("view", VIEWS, S.view, t("districts.view_lbl"))}
      ${S.busy ? `<p class="districts-muted">${esc(t("districts.loading"))}</p>` : ""}
      ${viewHtml}
      ${res ? `<p class="districts-muted districts-small">${esc(sourcesLine(res))}</p>${notes}
        <div class="districts-actions"><a class="ext-btn" href="${esc(`${API}/table.csv${query(`mode=${exportMode}`)}`)}" download>${esc(t("districts.csv"))}</a>
        <a class="ext-btn" href="${esc(`${API}/table.xlsx${query(`mode=${exportMode}`)}`)}" download>${esc(t("districts.xlsx"))}</a></div>` : ""}
    </div>`;
    if (res && S.view === "multi") drawMulti();
    if (res && S.view === "radar") drawRadar();
  }

  function togglePick(key, on) {
    S.picked = S.picked.filter(k => k !== key);
    if (on) { if (S.picked.length >= 3) { ext.toast(t("districts.radar_max")); render(); return; } S.picked.push(key); }
    render();
  }
  function bind() {
    if (bound) return; bound = true;
    const body = panelApi.body;
    body.addEventListener("change", async ev => {
      const el = ev.target;
      if (el.matches("[data-run]")) { S.run = el.value; S.sol = ""; S.res = null; await loadSolutions(); loadTable(); }
      else if (el.matches("[data-sol]")) { S.sol = el.value; if (S.sol) S.state = "after"; loadTable(); }
      else if (el.matches("[data-ind]")) { S.ind = el.value; drawMap(); }
      else if (el.matches("[data-pick]")) togglePick(el.dataset.pick, el.checked);
    });
    body.addEventListener("click", ev => {
      const s = ev.target.closest("button[data-sort]");
      if (s) {
        const id = s.dataset.sort;
        const first = id === "_name" ? 1 : -1;
        if (!S.sort || S.sort.id !== id) S.sort = { id, dir: first };
        else if (S.sort.dir === first) S.sort = { id, dir: -first };
        else S.sort = null;
        render(); return;
      }
      const st = ev.target.closest("button[data-state]");
      if (st) { S.state = st.dataset.state; render(); drawMap(); return; }
      const v = ev.target.closest("button[data-view]");
      if (v) { S.view = v.dataset.view; render(); drawMap(); }
    });
  }

  ext.on("lang", () => { if (panelApi) { render(); drawMap(); } });
  ext.on("theme", () => { if (isOpen() && S.res) { ext.removeByPrefix(PFX); render(); drawMap(); } });
  ext.on("panel-close", id => { if (id === ID) ext.removeByPrefix(PFX); });
  ext.on("panel-open", id => { if (id === ID) drawMap(); });

  function open(args) {
    panelApi = ext.panel(ID, { titleKey: "districts.title", wide: true, icon: "▦" });
    panelApi.el.classList.add("districts-panel");
    if (args && VIEWS.includes(args.view)) S.view = args.view;
    bind(); render(); panelApi.show();
    if (!S.runs.length && !S.res) loadStatus(); else { if (S.event) applyEvent(); drawMap(); }
  }

  ext.register({
    id: ID, icon: "▦", titleKey: "districts.title", subtitleKey: "districts.subtitle",
    keywords: ["ilçe", "district", "karşılaştırma", "comparison", "radar", "tablo", "table", "standart", "standard", "koroplet", "choropleth"],
    open
  });
})();
