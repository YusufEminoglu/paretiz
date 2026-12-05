/* PARETİZ ext module: scenario — Bileşik Senaryo / Composite Scenario.
 *
 * Combines, in ONE evaluation on the published pedestrian network, a published
 * portfolio's create candidates (a), up to five drawn new parks (b), up to five
 * closed existing parks (c) and network closures / hazard presets (d). A sequential
 * decomposition adds the blocks in the fixed order a → b → c → d; it is order
 * dependent. Exploratory only: nothing is optimised, ranked or recommended.
 * Backend: /api/v1/ext/scenario/* (api/extensions/scenario.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/scenario";
  const ID = "scenario";
  const PFX = "ext-scenario-";
  const MAX_SCEN = 5, MAX_PARKS = 5;
  const THR_CHOICES = [300, 600, 900, 1200];
  const BLOCKS = ["portfolio", "new_parks", "closed_parks", "network"];
  const C_NEW = "#14756a", C_CLOSED = "#6f665c", C_PORT = "#7a4fb0", C_CLOSE = "#c96e52", C_EDGE = "#b2182b";

  ext.strings({
    tr: {
      "scenario.title": "Bileşik Senaryo",
      "scenario.subtitle": "Portföy, yeni park, park kapatma ve ağ kesintisi tek değerlendirmede",
      "scenario.intro": "Ayrı araçlardaki müdahaleleri birleştirin: yayımlanmış bir portföy, çizdiğiniz yeni parklar, kapattığınız parklar ve kapalı sokaklar ya da afet katmanları aynı yaya ağında birlikte değerlendirilir. Sonuç keşifseldir.",
      "scenario.mode": "Erişim kipi",
      "scenario.mode.daily": "Gündelik (N0)",
      "scenario.mode.emergency": "Afet toplanma (N1)",
      "scenario.thr": "Eşikler",
      "scenario.min": "{m} dk",
      "scenario.block.portfolio": "a · Portföy",
      "scenario.block.new_parks": "b · Yeni parklar",
      "scenario.block.closed_parks": "c · Kapatılan parklar",
      "scenario.block.network": "d · Ağ kesintisi",
      "scenario.port.none": "Portföy seçilmedi.",
      "scenario.port.from": "Koşu {run} · çözüm {sol} · {n} aday",
      "scenario.port.user": "Kullanıcı listesi · {n} aday (yayımlanmış bir çözüme bağlı değil)",
      "scenario.port.rm": "Koşu kipi: {m}",
      "scenario.port.rm.daily": "gündelik",
      "scenario.port.rm.emergency": "afet",
      "scenario.port.rm.none": "bilinmiyor",
      "scenario.port.cross": "Kip farkı: portföy {r} koşusundan, değerlendirme {m} kipinde.",
      "scenario.port.allow": "Kip farkına izin ver (kipler arası karşılaştırma)",
      "scenario.connector": "Kaynak bağlantısı her iki kipte 4,5 km/sa taban hızındadır; afet kipinde yalnız ağ kenarları N1 maliyetini taşır.",
      "scenario.port.run": "Koşu",
      "scenario.port.sol": "Çözüm",
      "scenario.port.use": "Portföyü ekle",
      "scenario.port.clear": "Portföyü çıkar",
      "scenario.port.hint": "Karar Merkezi ya da cephe görünümünde bir çözüm seçildiğinde buraya kendiliğinden gelir.",
      "scenario.act.polygon": "Park çokgeni çiz",
      "scenario.act.point": "Nokta + alan",
      "scenario.act.close": "Park seç ve kapat",
      "scenario.act.line": "Kapalı sokak (çizgi)",
      "scenario.act.area": "Kapalı alan (çokgen)",
      "scenario.act.cancel": "Çizimi iptal et",
      "scenario.area": "Alan (m²)",
      "scenario.max": "En çok {n} öğe.",
      "scenario.hint_close": "Kapatılacak mevcut parkın içine tıklayın; Esc iptal.",
      "scenario.no_park": "Tıklanan noktanın 30 m yakınında seçili kipin arzında bir park yok.",
      "scenario.not_closable": "Bu parkın yayımlanmış erişim verisi yok; kapatma hesaplanamaz.",
      "scenario.item.polygon": "Çokgen park",
      "scenario.item.point": "Nokta + {a} m²",
      "scenario.item.line": "Kapalı sokak",
      "scenario.item.area": "Kapalı alan",
      "scenario.effect": "Etki",
      "scenario.effect.remove": "Kaldır",
      "scenario.effect.slow": "Yavaşlat ×",
      "scenario.presets": "Hazır afet katmanları (salt okunur)",
      "scenario.preset.a06_n2": "Makale 01 A06 N2 kapanma senaryosu",
      "scenario.preset.debris_rockfall": "Moloz akması / kaya düşmesi bölgeleri (İBB, DİRİ)",
      "scenario.remove": "Kaldır",
      "scenario.run": "Bileşik senaryoyu hesapla",
      "scenario.computing": "Hesaplanıyor…",
      "scenario.warming": "Yaya ağı ve taban yükleniyor (ilk açılışta birkaç saniye)…",
      "scenario.empty_blocks": "Blok yok: sonuç yayımlanmış tabanın aynısıdır (denetim).",
      "scenario.empty": "Henüz senaryo yok. Blokları ekleyip hesaplayın.",
      "scenario.res.blocks": "Etkin bloklar: {b}",
      "scenario.res.none": "yok (bozulmamış taban)",
      "scenario.card.within": "eşik içinde (önce → sonra)",
      "scenario.card.new": "+{v} yeni erişen",
      "scenario.card.lost": "−{v} erişimi kaybeden",
      "scenario.kpi.unreach": "30 dk içinde kaynağa ulaşamayan",
      "scenario.kpi.unreach_v": "önce {b} → sonra {a}",
      "scenario.kpi.dt": "Ortalama Δt (bilinen süreler)",
      "scenario.kpi.changed": "Süresi değişen kişi: {i} kısalan · {w} uzayan",
      "scenario.sec": "{v} sn",
      "scenario.check": "Bozulmamış ağ denetimi: yayımlanmış tabanla en büyük fark {v} sn ({n} düğüm).",
      "scenario.h.dec": "Sıralı katkı (a → b → c → d)",
      "scenario.dec.note": "Sıralı katkı, sıraya bağlıdır: bloklar bu sırayla tek tek eklenir; adımların toplamı toplam değişimi verir, fakat bir bloğun payı sıra değişirse değişebilir.",
      "scenario.col.block": "Blok",
      "scenario.col.unr": "Erişilemez Δ",
      "scenario.col.total": "Toplam",
      "scenario.h.mahalle": "En çok etkilenen mahalleler",
      "scenario.col.place": "İlçe · mahalle",
      "scenario.col.aff": "Etkilenen",
      "scenario.col.dt": "Ort. Δt sn",
      "scenario.col.within": "Δ {m} dk içi",
      "scenario.no_mahalle": "Etkilenen mahalle yok.",
      "scenario.h.compare": "Kaydedilen senaryoları karşılaştır",
      "scenario.cmp.kpi": "Gösterge",
      "scenario.cmp.mode": "Kip",
      "scenario.cmp.blocks": "Bloklar",
      "scenario.cmp.delta": "{m} dk içi Δ",
      "scenario.cmp.unreach": "Erişilemez Δ",
      "scenario.cmp.dt": "Ort. Δt sn",
      "scenario.cmp.note": "Oturumda en çok {n} senaryo saklanır; en eskisi düşer. Sütun başlığına tıklayınca o senaryo haritada gösterilir.",
      "scenario.cmp.show": "Haritada göster",
      "scenario.cmp.remove": "Senaryoyu sil",
      "scenario.pdf": "PDF raporu",
      "scenario.pdf_busy": "PDF hazırlanıyor…",
      "scenario.legend.dt": "Süre değişimi Δt (sn)",
      "scenario.legend.shorter": "kısalan",
      "scenario.legend.longer": "uzayan",
      "scenario.legend.lost": "erişilemez hâle gelen",
      "scenario.legend.new": "yeni park",
      "scenario.legend.closed": "kapatılan park",
      "scenario.legend.port": "portföy adayı",
      "scenario.legend.edges": "kapalı/yavaş kenar",
      "scenario.trunc": "Haritada en büyük {n} değişim gösteriliyor.",
      "scenario.note": "Önce = seçili kipin mevcut arzı, bozulmamış ağda. Sonra = tüm etkin bloklar birlikte. Kapasite, atama ve U/C/R/Q yeniden hesaplanmaz. Nüfus ağ düğümüne aktarılmış bina nüfusudur; 30 dk ötesi süreler Veri yok."
    },
    en: {
      "scenario.title": "Composite Scenario",
      "scenario.subtitle": "Portfolio, new parks, park closures and network disruption in one evaluation",
      "scenario.intro": "Combine interventions from separate tools: a published portfolio, new parks you draw, parks you close and closed streets or hazard layers are evaluated together on the same walking network. The result is exploratory.",
      "scenario.mode": "Access mode",
      "scenario.mode.daily": "Everyday (N0)",
      "scenario.mode.emergency": "Emergency assembly (N1)",
      "scenario.thr": "Thresholds",
      "scenario.min": "{m} min",
      "scenario.block.portfolio": "a · Portfolio",
      "scenario.block.new_parks": "b · New parks",
      "scenario.block.closed_parks": "c · Closed parks",
      "scenario.block.network": "d · Network disruption",
      "scenario.port.none": "No portfolio selected.",
      "scenario.port.from": "Run {run} · solution {sol} · {n} candidates",
      "scenario.port.user": "User list · {n} candidates (not tied to a published solution)",
      "scenario.port.rm": "Run mode: {m}",
      "scenario.port.rm.daily": "everyday",
      "scenario.port.rm.emergency": "emergency",
      "scenario.port.rm.none": "unknown",
      "scenario.port.cross": "Mode mismatch: the portfolio comes from a {r} run, the evaluation is in the {m} mode.",
      "scenario.port.allow": "Allow the mode mismatch (cross-mode comparison)",
      "scenario.connector": "Source connectors use the 4.5 km/h base speed in both modes; in the emergency mode only the network edges carry the N1 cost.",
      "scenario.port.run": "Run",
      "scenario.port.sol": "Solution",
      "scenario.port.use": "Add portfolio",
      "scenario.port.clear": "Remove portfolio",
      "scenario.port.hint": "A solution picked in the Decision Centre or a front view arrives here automatically.",
      "scenario.act.polygon": "Draw park polygon",
      "scenario.act.point": "Point + area",
      "scenario.act.close": "Pick a park to close",
      "scenario.act.line": "Closed street (line)",
      "scenario.act.area": "Closed area (polygon)",
      "scenario.act.cancel": "Cancel drawing",
      "scenario.area": "Area (m²)",
      "scenario.max": "At most {n} items.",
      "scenario.hint_close": "Click inside the existing park to close; Esc cancels.",
      "scenario.no_park": "No park of the selected mode's supply within 30 m of the click.",
      "scenario.not_closable": "This park has no published access data; closing cannot be computed.",
      "scenario.item.polygon": "Polygon park",
      "scenario.item.point": "Point + {a} m²",
      "scenario.item.line": "Closed street",
      "scenario.item.area": "Closed area",
      "scenario.effect": "Effect",
      "scenario.effect.remove": "Remove",
      "scenario.effect.slow": "Slow ×",
      "scenario.presets": "Hazard presets (read-only)",
      "scenario.preset.a06_n2": "Paper 01 A06 N2 closure scenario",
      "scenario.preset.debris_rockfall": "Debris flow / rockfall zones (İBB, DİRİ)",
      "scenario.remove": "Remove",
      "scenario.run": "Compute composite scenario",
      "scenario.computing": "Computing…",
      "scenario.warming": "Loading the walking network and baseline (a few seconds on first open)…",
      "scenario.empty_blocks": "No blocks: the result equals the published baseline (check).",
      "scenario.empty": "No scenario yet. Add blocks and compute.",
      "scenario.res.blocks": "Active blocks: {b}",
      "scenario.res.none": "none (intact baseline)",
      "scenario.card.within": "within threshold (before → after)",
      "scenario.card.new": "+{v} newly reached",
      "scenario.card.lost": "−{v} losing access",
      "scenario.kpi.unreach": "No source within 30 min",
      "scenario.kpi.unreach_v": "before {b} → after {a}",
      "scenario.kpi.dt": "Mean Δt (known times)",
      "scenario.kpi.changed": "Persons with a changed time: {i} shorter · {w} longer",
      "scenario.sec": "{v} s",
      "scenario.check": "Intact-network check: largest difference to the published baseline {v} s ({n} nodes).",
      "scenario.h.dec": "Sequential contribution (a → b → c → d)",
      "scenario.dec.note": "Sequential contribution depends on the order: blocks are added one at a time in this order; the steps add up to the total change, but a block's share can change with another order.",
      "scenario.col.block": "Block",
      "scenario.col.unr": "Unreachable Δ",
      "scenario.col.total": "Total",
      "scenario.h.mahalle": "Most affected neighbourhoods",
      "scenario.col.place": "District · neighbourhood",
      "scenario.col.aff": "Affected",
      "scenario.col.dt": "Mean Δt s",
      "scenario.col.within": "Δ within {m} min",
      "scenario.no_mahalle": "No neighbourhood affected.",
      "scenario.h.compare": "Compare saved scenarios",
      "scenario.cmp.kpi": "Indicator",
      "scenario.cmp.mode": "Mode",
      "scenario.cmp.blocks": "Blocks",
      "scenario.cmp.delta": "Δ within {m} min",
      "scenario.cmp.unreach": "Unreachable Δ",
      "scenario.cmp.dt": "Mean Δt s",
      "scenario.cmp.note": "Up to {n} scenarios are kept in the session; the oldest drops out. Click a column heading to show that scenario on the map.",
      "scenario.cmp.show": "Show on map",
      "scenario.cmp.remove": "Remove scenario",
      "scenario.pdf": "PDF report",
      "scenario.pdf_busy": "Preparing the PDF…",
      "scenario.legend.dt": "Change in time Δt (s)",
      "scenario.legend.shorter": "shorter",
      "scenario.legend.longer": "longer",
      "scenario.legend.lost": "now unreachable",
      "scenario.legend.new": "new park",
      "scenario.legend.closed": "closed park",
      "scenario.legend.port": "portfolio candidate",
      "scenario.legend.edges": "closed/slowed edge",
      "scenario.trunc": "The map shows the {n} largest changes.",
      "scenario.note": "Before = the selected mode's existing supply on the intact network. After = all active blocks together. Capacity, allocation and U/C/R/Q are not recomputed. Population is building population snapped to network nodes; times beyond 30 min are No data."
    }
  });

  const S = { mode: "daily", thresholds: [300, 600, 900], area: 10000, port: null, runs: null, runSel: "", solSel: "", allowCross: false,
    parks: [], closed: [], closures: [], effect: "remove", factor: 3, presets: new Set(), presetInfo: [],
    scen: [], cur: null, seq: 0, iseq: 0, busy: false, drawing: null, ready: false, err: null };
  let panelApi = null, bound = false, pollTimer = null;

  const isOpen = () => !!(panelApi && !panelApi.el.hidden);
  const num = (v, d = 0) => ext.fmt(v, d);
  const nd = () => `<span class="scen-nd">${esc(t("ext.no_data"))}</span>`;
  const numOr = (v, d = 0) => (v === null || v === undefined || !Number.isFinite(+v)) ? nd() : esc(num(v, d));
  const signed = (v, d = 0) => (v === null || v === undefined || !Number.isFinite(+v)) ? nd() : esc((v > 0 ? "+" : v < 0 ? "−" : "") + num(Math.abs(v), d));
  const minutes = s => num(s / 60, 1);
  const current = () => S.scen.find(x => x.id === S.cur) || null;
  const EMPTY = { type: "FeatureCollection", features: [] };

  ext.on("portfolio", d => {
    if (d && Array.isArray(d.candidate_ids)) {
      S.port = { run_id: d.run_id || null, solution_id: d.solution_id || null, candidate_ids: d.candidate_ids.map(String) };
      if (isOpen()) render();
    }
  });

  /* ---------------- API ---------------- */
  async function warm() {
    try {
      const st = await ext.api(`${API}/status?warm=true`);
      S.presetInfo = st.presets || [];
      S.ready = !!st.ready; S.err = st.error || null;
      if (!S.ready && !S.err && isOpen()) { clearTimeout(pollTimer); pollTimer = setTimeout(warm, 1500); }
    } catch (e) { S.err = e.message; }
    if (isOpen()) renderStatus();
  }
  async function loadRuns() {
    if (S.runs) return;
    try { S.runs = (await ext.api(`${API}/runs`)).runs || []; } catch (_) { S.runs = []; }
    if (!S.runSel && S.runs.length) S.runSel = (S.runs.find(r => r.mode === S.mode && r.preferred) || S.runs[0]).run_id;
    if (isOpen()) render();
  }
  function request() {
    const body = { mode: S.mode, thresholds: S.thresholds.slice() };
    if (S.port) {
      body.portfolio = S.port.candidate_ids ? { ...S.port } : { run_id: S.port.run_id, solution_id: S.port.solution_id };
      if (!body.portfolio.run_id) { delete body.portfolio.run_id; delete body.portfolio.solution_id; }   // user list
      if (S.allowCross) body.allow_cross_mode = true;
    }
    if (S.parks.length) body.new_parks = S.parks.map(p => p.geometry ? { geometry: p.geometry } : { point: p.point, area_m2: p.area_m2 });
    if (S.closed.length) body.closed_parks = S.closed.map(c => c.id);
    if (S.closures.length || S.presets.size) {
      body.network = { closures: S.closures.map(c => c.geometry), presets: [...S.presets], effect: S.effect };
      if (S.effect === "slow") body.network.factor = S.factor;
    }
    return body;
  }
  async function run(body, replaceId) {
    if (S.busy) return;
    body = body || request();
    S.busy = true; panelApi.busy(true); renderStatus(); setDisabled(true);
    try {
      const res = await ext.api(`${API}/evaluate`, { method: "POST", body });
      if (!isOpen()) return;
      const old = replaceId && S.scen.find(x => x.id === replaceId);
      if (old) { old.req = body; old.res = res; S.cur = old.id; }
      else {
        S.seq += 1;
        const sc = { id: `c${S.seq}`, n: S.seq, label: `#${S.seq}`, req: body, res };
        S.scen.push(sc); while (S.scen.length > MAX_SCEN) S.scen.shift();
        S.cur = sc.id;
      }
      S.ready = true;
      panelApi.setProvenance(res.provenance);
      render(); drawMap(true);
    } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 6000); }
    finally { S.busy = false; if (panelApi) panelApi.busy(false); if (isOpen()) { renderStatus(); setDisabled(false); } }
  }
  async function pdf() {
    const sc = current(); if (!sc) return;
    const note = ext.toast(t("scenario.pdf_busy"), 0);
    try {
      const res = await fetch(`${API}/report.pdf?lang=${encodeURIComponent(ext.lang())}`, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/pdf" }, body: JSON.stringify(sc.req) });
      if (!res.ok) { let msg = res.statusText; try { msg = (await res.json()).detail || msg; } catch (_) { /* keep status text */ } throw new Error(msg); }
      ext.download(`paretiz_bilesik_senaryo_${sc.n}.pdf`, await res.blob(), "application/pdf");
    } catch (e) { ext.toast(t("ext.error", { msg: e.message }), 6000); }
    finally { note.remove(); }
  }

  /* ---------------- drawing ---------------- */
  async function start(kind) {
    if (S.busy) return;
    if (S.drawing) { ext.clearDraw(); return; }
    const full = (kind === "polygon" || kind === "point") ? S.parks.length >= MAX_PARKS : kind === "close" ? S.closed.length >= MAX_PARKS : false;
    if (full) { ext.toast(t("scenario.max", { n: MAX_PARKS }), 4000); return; }
    S.drawing = kind; render();
    const narrow = window.matchMedia && window.matchMedia("(max-width: 720px)").matches;
    if (narrow) panelApi.el.classList.add("ext-min");
    let hint = null;
    try {
      if (kind === "close") hint = ext.toast(t("scenario.hint_close"), 0);
      const mode = kind === "polygon" ? "polygon" : kind === "line" ? "line" : kind === "area" ? "polygon" : "point";
      const f = await ext.draw(mode);
      ext.clearDraw();
      S.iseq += 1;
      if (kind === "polygon") S.parks.push({ id: S.iseq, kind, geometry: f.geometry });
      else if (kind === "point") {
        const a = Number(S.area);
        if (!Number.isFinite(a) || a <= 0) throw new Error(t("scenario.area"));
        S.parks.push({ id: S.iseq, kind, point: f.geometry.coordinates, area_m2: a });
      } else if (kind === "line" || kind === "area") S.closures.push({ id: S.iseq, kind, geometry: f.geometry });
      else if (kind === "close") {
        const [lon, lat] = f.geometry.coordinates;
        const r = await ext.api(`/api/v1/ext/whatif/park-at?lon=${lon}&lat=${lat}&mode=${S.mode}`);
        if (!r.park) ext.toast(t("scenario.no_park"), 5000);
        else if (!r.park.closable) ext.toast(t("scenario.not_closable"), 5000);
        else if (!S.closed.some(c => c.id === r.park.facility_id)) S.closed.push({ id: r.park.facility_id, name: r.park.name, mode: S.mode, geometry: r.park.geometry });
      }
    } catch (e) {
      if (e && e.message !== "cancelled") ext.toast(t("ext.error", { msg: e.message }), 6000);
    } finally {
      if (hint) hint.remove();
      S.drawing = null;
      if (isOpen()) { if (narrow) panelApi.el.classList.remove("ext-min"); render(); drawDraft(); }
    }
  }

  /* ---------------- map ---------------- */
  function ensureLayers() {
    const m = ext.getMap(); if (!m) return false;
    ["draft", "preset", "closures", "edges", "port", "newp", "closedp", "nodes"].forEach(k => { if (!m.getSource(PFX + k)) ext.setGeoJSON(PFX + k, EMPTY); });
    ext.addLayerOnce({ id: PFX + "preset-fill", type: "fill", source: PFX + "preset", paint: { "fill-color": "#8c2d04", "fill-opacity": 0.12 } });
    ext.addLayerOnce({ id: PFX + "closures-fill", type: "fill", source: PFX + "closures", paint: { "fill-color": C_CLOSE, "fill-opacity": 0.22 } });
    ext.addLayerOnce({ id: PFX + "edges", type: "line", source: PFX + "edges", paint: { "line-color": C_EDGE, "line-width": ["interpolate", ["linear"], ["zoom"], 11, 1.1, 16, 3.2], "line-opacity": 0.9 } });
    ext.addLayerOnce({ id: PFX + "port-fill", type: "fill", source: PFX + "port", paint: { "fill-color": C_PORT, "fill-opacity": 0.22 } });
    ext.addLayerOnce({ id: PFX + "port-line", type: "line", source: PFX + "port", paint: { "line-color": C_PORT, "line-width": 1.3, "line-dasharray": [2, 1.5] } });
    ext.addLayerOnce({ id: PFX + "closedp-fill", type: "fill", source: PFX + "closedp", paint: { "fill-color": C_CLOSED, "fill-opacity": 0.4 } });
    ext.addLayerOnce({ id: PFX + "closedp-line", type: "line", source: PFX + "closedp", paint: { "line-color": "#2d2925", "line-width": 1.8, "line-dasharray": [1, 1] } });
    ext.addLayerOnce({ id: PFX + "newp-fill", type: "fill", source: PFX + "newp", paint: { "fill-color": C_NEW, "fill-opacity": 0.35 } });
    ext.addLayerOnce({ id: PFX + "newp-line", type: "line", source: PFX + "newp", paint: { "line-color": C_NEW, "line-width": 2.4 } });
    ext.addLayerOnce({ id: PFX + "draft-fill", type: "fill", source: PFX + "draft", filter: ["==", "$type", "Polygon"], paint: { "fill-color": ["get", "_c"], "fill-opacity": 0.18 } });
    ext.addLayerOnce({ id: PFX + "draft-line", type: "line", source: PFX + "draft", filter: ["!=", "$type", "Point"], paint: { "line-color": ["get", "_c"], "line-width": 2.6, "line-dasharray": [2, 1.2] } });
    ext.addLayerOnce({ id: PFX + "draft-pt", type: "circle", source: PFX + "draft", filter: ["==", "$type", "Point"], paint: { "circle-radius": 6, "circle-color": ["get", "_c"], "circle-opacity": 0.6, "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } });
    ext.addLayerOnce({ id: PFX + "nodes", type: "circle", source: PFX + "nodes", paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 11, ["interpolate", ["linear"], ["get", "d"], 0, 2, 200, 5], 16, ["interpolate", ["linear"], ["get", "d"], 0, 4, 200, 10]],
      "circle-color": ["get", "_c"], "circle-opacity": 0.92, "circle-stroke-color": ext.isDark() ? "#1d1a17" : "#ffffff", "circle-stroke-width": 0.6 } });
    return true;
  }
  function draftFC() {
    const feats = [];
    S.parks.forEach(p => feats.push({ type: "Feature", geometry: p.geometry || { type: "Point", coordinates: p.point }, properties: { _c: C_NEW } }));
    S.closed.forEach(c => c.geometry && feats.push({ type: "Feature", geometry: c.geometry, properties: { _c: C_CLOSED } }));
    S.closures.forEach(c => feats.push({ type: "Feature", geometry: c.geometry, properties: { _c: C_CLOSE } }));
    return { type: "FeatureCollection", features: feats };
  }
  function drawDraft() { ext.whenMap(() => { if (isOpen() && ensureLayers()) ext.setGeoJSON(PFX + "draft", draftFC()); }); }
  // diverging scale: shorter times teal, longer terra, now unreachable dark
  const DT_STEPS = [-300, -120, -30, 0, 30, 120, 300];
  const DT_COLS = ["#0b4f47", "#14756a", "#5fb3a6", "#a9d6cd", "#f2c4a8", "#e08a63", "#c96e52", "#8c2d04"];
  function dtColour(p) {
    if (p.state === "lost") return ext.isDark() ? "#f2ece2" : "#2d2925";
    if (p.dt_s === null || p.dt_s === undefined) return C_NEW;
    let i = DT_STEPS.findIndex(b => p.dt_s <= b); if (i < 0) i = DT_STEPS.length;
    return DT_COLS[i];
  }
  function drawMap(zoom) {
    ext.whenMap(() => {
      if (!isOpen() || !ensureLayers()) return;
      drawDraft();
      const sc = current();
      if (!sc) { ["preset", "closures", "edges", "port", "newp", "closedp", "nodes"].forEach(k => ext.setGeoJSON(PFX + k, EMPTY)); return; }
      const r = sc.res;
      ext.setGeoJSON(PFX + "preset", { type: "FeatureCollection", features: (r.preset_fc || []).flatMap(fc => fc.features || []) });
      ext.setGeoJSON(PFX + "closures", r.closures || EMPTY);
      ext.setGeoJSON(PFX + "edges", r.edges_fc || EMPTY);
      ext.setGeoJSON(PFX + "port", r.portfolio_fc || EMPTY);
      ext.setGeoJSON(PFX + "newp", r.new_parks_fc || EMPTY);
      ext.setGeoJSON(PFX + "closedp", r.closed_parks_fc || EMPTY);
      ext.setGeoJSON(PFX + "nodes", { type: "FeatureCollection", features: ((r.nodes || {}).features || []).map(f => ({ ...f, properties: { ...f.properties, _c: dtColour(f.properties) } })) });
      const m = ext.getMap();
      if (zoom && r.bbox && m) m.fitBounds([[r.bbox[0], r.bbox[1]], [r.bbox[2], r.bbox[3]]], { padding: 60, maxZoom: 16, duration: 600 });
    });
  }
  function clearMap() { ext.removeByPrefix(PFX); }

  /* ---------------- rendering ---------------- */
  const chip = (attr, val, on, label) => `<button type="button" class="scen-chip" ${attr}="${esc(String(val))}" aria-pressed="${on}">${esc(label)}</button>`;
  const btn = (k, key) => `<button type="button" class="ext-btn${S.drawing === k ? " primary" : ""}" data-act="${k}" aria-pressed="${S.drawing === k}" ${S.busy ? "disabled" : ""}>${esc(S.drawing === k ? t("scenario.act.cancel") : t(key))}</button>`;
  const xbtn = (list, id, label) => `<button type="button" class="scen-x" data-rm="${list}" data-id="${esc(String(id))}" aria-label="${esc(t("scenario.remove"))} ${esc(label)}">×</button>`;
  function controls() {
    const modes = ["daily", "emergency"].map(m => chip("data-mode", m, S.mode === m, t(`scenario.mode.${m}`))).join("");
    const thr = THR_CHOICES.map(s => chip("data-thr", s, S.thresholds.includes(s), t("scenario.min", { m: s / 60 }))).join("");
    return `<div class="scen-row"><span class="scen-lbl">${esc(t("scenario.mode"))}</span><div class="scen-chips" role="group" aria-label="${esc(t("scenario.mode"))}">${modes}</div></div>
      <div class="scen-row"><span class="scen-lbl">${esc(t("scenario.thr"))}</span><div class="scen-chips" role="group" aria-label="${esc(t("scenario.thr"))}">${thr}</div></div>`;
  }
  function blockPortfolio() {
    const p = S.port;
    const runs = S.runs || [];
    let count = p && p.candidate_ids ? p.candidate_ids.length : null;
    if (p && count === null) { const rr = runs.find(r => r.run_id === p.run_id); const so = rr && rr.solutions.find(s => s[0] === p.solution_id); count = so ? so[1] : null; }
    const nTxt = count === null ? "—" : num(count, 0);
    const head = !p ? esc(t("scenario.port.none"))
      : !p.run_id ? esc(t("scenario.port.user", { n: nTxt }))
      : esc(t("scenario.port.from", { run: p.run_id.slice(0, 16), sol: p.solution_id || "—", n: nTxt }));
    const rm = p && p.run_id ? runModeOf(p.run_id) : null;
    const rmLine = p && p.run_id ? `<p class="scen-hint">${esc(t("scenario.port.rm", { m: t(`scenario.port.rm.${rm || "none"}`) }))}</p>` : "";
    const cross = rm && rm !== S.mode
      ? `<p class="scen-err" role="status">${esc(t("scenario.port.cross", { r: t(`scenario.port.rm.${rm}`), m: t(`scenario.port.rm.${S.mode}`) }))}</p>
         <label class="scen-check"><input type="checkbox" data-allowcross ${S.allowCross ? "checked" : ""}> ${esc(t("scenario.port.allow"))}</label>` : "";
    const run = runs.find(r => r.run_id === S.runSel);
    const runOpts = runs.map(r => `<option value="${esc(r.run_id)}"${r.run_id === S.runSel ? " selected" : ""}>${esc(r.run_id.slice(0, 16) + " · " + (r.mode || "") + (r.preferred ? " ★" : ""))}</option>`).join("");
    const sols = run ? run.solutions.filter(s => s[1] > 0).map(s => `<option value="${esc(s[0])}">${esc(s[0])} · ${esc(String(s[1]))}</option>`).join("") : "";
    return `<fieldset class="scen-block"><legend>${esc(t("scenario.block.portfolio"))}</legend>
      <p class="scen-cur">${head}${p ? ` ${xbtn("port", "p", t("scenario.port.clear"))}` : ""}</p>${rmLine}${cross}
      <div class="scen-row scen-pick"><label><span>${esc(t("scenario.port.run"))}</span><select data-runsel>${runOpts}</select></label>
        <label><span>${esc(t("scenario.port.sol"))}</span><input data-solsel list="${PFX}sols" value="${esc(S.solSel)}" placeholder="S0007" size="7"></label>
        <datalist id="${PFX}sols">${sols}</datalist>
        <button type="button" class="ext-btn" data-act="port" ${S.busy ? "disabled" : ""}>${esc(t("scenario.port.use"))}</button></div>
      <p class="scen-hint">${esc(t("scenario.port.hint"))}</p></fieldset>`;
  }
  function blockParks() {
    const items = S.parks.map((p, i) => `<li><span>${i + 1}. ${esc(p.geometry ? t("scenario.item.polygon") : t("scenario.item.point", { a: num(p.area_m2, 0) }))}</span>${xbtn("parks", p.id, String(i + 1))}</li>`).join("");
    return `<fieldset class="scen-block"><legend>${esc(t("scenario.block.new_parks"))} <small>${S.parks.length}/${MAX_PARKS}</small></legend>
      <div class="scen-actions">${btn("polygon", "scenario.act.polygon")}<span class="scen-pt">${btn("point", "scenario.act.point")}
        <label class="scen-area"><span class="scen-vh">${esc(t("scenario.area"))}</span><input type="number" min="100" max="2000000" step="100" value="${esc(String(S.area))}" data-area aria-label="${esc(t("scenario.area"))}"><small>m²</small></label></span></div>
      ${items ? `<ul class="scen-items">${items}</ul>` : ""}</fieldset>`;
  }
  function blockClosed() {
    const items = S.closed.map(c => `<li><span><code>${esc(c.id)}</code>${c.name ? " · " + esc(ext.titleTR(c.name)) : ""}</span>${xbtn("closed", c.id, c.id)}</li>`).join("");
    return `<fieldset class="scen-block"><legend>${esc(t("scenario.block.closed_parks"))} <small>${S.closed.length}/${MAX_PARKS}</small></legend>
      <div class="scen-actions">${btn("close", "scenario.act.close")}</div>${items ? `<ul class="scen-items">${items}</ul>` : ""}</fieldset>`;
  }
  function blockNetwork() {
    const items = S.closures.map((c, i) => `<li><span>${i + 1}. ${esc(t(`scenario.item.${c.kind}`))}</span>${xbtn("closures", c.id, String(i + 1))}</li>`).join("");
    const presets = (S.presetInfo.length ? S.presetInfo : [{ id: "a06_n2", available: true }, { id: "debris_rockfall", available: true }]).map(p =>
      `<label class="scen-check"><input type="checkbox" data-preset="${esc(p.id)}" ${S.presets.has(p.id) ? "checked" : ""} ${p.available === false ? "disabled" : ""}> ${esc(t(`scenario.preset.${p.id}`))}</label>`).join("");
    return `<fieldset class="scen-block"><legend>${esc(t("scenario.block.network"))}</legend>
      <div class="scen-actions">${btn("line", "scenario.act.line")}${btn("area", "scenario.act.area")}</div>
      ${items ? `<ul class="scen-items">${items}</ul>` : ""}
      <div class="scen-row"><span class="scen-lbl">${esc(t("scenario.effect"))}</span><div class="scen-chips">${chip("data-eff", "remove", S.effect === "remove", t("scenario.effect.remove"))}${chip("data-eff", "slow", S.effect === "slow", t("scenario.effect.slow"))}
        <input type="number" class="scen-num" min="1.5" max="20" step="0.5" value="${esc(String(S.factor))}" data-factor aria-label="${esc(t("scenario.effect.slow"))}" ${S.effect === "slow" ? "" : "disabled"}></div></div>
      <div class="scen-presets" role="group" aria-label="${esc(t("scenario.presets"))}"><span class="scen-lbl">${esc(t("scenario.presets"))}</span>${presets}</div></fieldset>`;
  }
  function renderStatus() {
    const el = panelApi && panelApi.body.querySelector(".scen-status"); if (!el) return;
    if (S.err) el.innerHTML = `<p class="scen-err">${esc(t("ext.error", { msg: S.err }))}</p>`;
    else if (S.busy) el.innerHTML = `<p class="scen-muted">${esc(t("scenario.computing"))}</p>`;
    else if (!S.ready) el.innerHTML = `<p class="scen-muted">${esc(t("scenario.warming"))}</p>`;
    else el.innerHTML = "";
  }
  function setDisabled(on) { if (!panelApi) return; panelApi.body.querySelectorAll("[data-act], [data-run]").forEach(b => { b.disabled = on; }); }
  const blockNames = r => (r.blocks_active || []).length ? r.blocks_active.map(b => t(`scenario.block.${b}`)).join(", ") : t("scenario.res.none");
  function result(sc) {
    const r = sc.res;
    const cards = r.totals.map(x => `<div class="scen-card"><span class="scen-card-thr">${esc(t("scenario.min", { m: minutes(x.threshold_s) }))}</span>
      <b>${signed(x.pop_delta)}</b><span>${esc(t("scenario.card.within"))}</span>
      <small>${esc(num(x.pop_before, 0))} → ${esc(num(x.pop_after, 0))}</small>
      <small class="pos">${esc(t("scenario.card.new", { v: num(x.pop_new, 0) }))}</small><small class="neg">${esc(t("scenario.card.lost", { v: num(x.pop_lost, 0) }))}</small></div>`).join("");
    const chk = r.intact_check || {};
    const kpis = `<ul class="scen-sum">
      <li><strong>${esc(t("scenario.res.blocks", { b: blockNames(r) }))}</strong> · ${esc(t(`scenario.mode.${r.mode}`))}</li>
      <li>${esc(t("scenario.kpi.unreach"))}: ${esc(t("scenario.kpi.unreach_v", { b: num(r.unreachable_before, 0), a: num(r.unreachable_after, 0) }))}</li>
      <li>${esc(t("scenario.kpi.dt"))}: ${r.mean_dt_all_s === null ? nd() : esc(t("scenario.sec", { v: num(r.mean_dt_all_s, 1) }))}</li>
      <li>${esc(t("scenario.kpi.changed", { i: num(r.improved_pop, 0), w: num(r.worsened_pop, 0) }))}</li>
      <li class="scen-muted">${esc(t("scenario.check", { v: chk.max_abs_diff_s === null || chk.max_abs_diff_s === undefined ? t("ext.no_data") : num(chk.max_abs_diff_s, 4), n: num(chk.nodes_compared, 0) }))}</li>
      ${r.portfolio ? `<li>${esc(r.portfolio.source === "user_list" ? t("scenario.port.user", { n: num(r.portfolio.candidates, 0) }) : t("scenario.port.rm", { m: t(`scenario.port.rm.${r.portfolio.run_mode || "none"}`) }))}</li>` : ""}
      ${(r.warnings || []).map(w => `<li class="scen-err" role="status"><strong>${esc(ext.lang() === "en" ? (w.en || w.tr) : (w.tr || w.en))}</strong></li>`).join("")}
      ${r.mode === "emergency" ? `<li class="scen-muted">${esc(t("scenario.connector"))}</li>` : ""}
      ${(r.blocks_active || []).length ? "" : `<li class="scen-muted">${esc(t("scenario.empty_blocks"))}</li>`}</ul>`;
    return `<section class="scen-res" aria-label="${esc(sc.label)}">
      <div class="scen-reshead"><h4>${esc(sc.label)}</h4><button type="button" class="ext-btn" data-pdf>${esc(t("scenario.pdf"))}</button></div>
      ${kpis}<div class="scen-cards">${cards}</div>${legend(r)}${decTable(r)}
      <h5>${esc(t("scenario.h.mahalle"))}</h5>${mahalleTable(r)}</section>`;
  }
  function legend(r) {
    const sw = DT_COLS.map(c => `<i style="background:${c}"></i>`).join("");
    const extra = [];
    if ((r.new_parks_fc || {}).features && r.new_parks_fc.features.length) extra.push(`<span><i class="sq" style="background:${C_NEW}"></i>${esc(t("scenario.legend.new"))}</span>`);
    if ((r.closed_parks_fc || {}).features && r.closed_parks_fc.features.length) extra.push(`<span><i class="sq" style="background:${C_CLOSED}"></i>${esc(t("scenario.legend.closed"))}</span>`);
    if ((r.portfolio_fc || {}).features && r.portfolio_fc.features.length) extra.push(`<span><i class="sq" style="background:${C_PORT}"></i>${esc(t("scenario.legend.port"))}</span>`);
    if ((r.edges_fc || {}).features && r.edges_fc.features.length) extra.push(`<span><i class="ln" style="border-color:${C_EDGE}"></i>${esc(t("scenario.legend.edges"))}</span>`);
    return `<div class="ext-legend scen-legend"><strong>${esc(t("scenario.legend.dt"))}</strong>
      <span class="scen-ramp"><small>${esc(t("scenario.legend.shorter"))}</small>${sw}<small>${esc(t("scenario.legend.longer"))}</small></span>
      <span><i style="background:${ext.isDark() ? "#f2ece2" : "#2d2925"}"></i>${esc(t("scenario.legend.lost"))}</span>${extra.join("")}
      ${r.nodes_truncated ? `<small class="scen-muted">${esc(t("scenario.trunc", { n: num((r.nodes.features || []).length, 0) }))}</small>` : ""}</div>`;
  }
  function decTable(r) {
    const dec = r.decomposition || {}; if (!(dec.steps || []).length) return "";
    const thrs = r.thresholds_s.map(String);
    const head = `<tr><th scope="col">${esc(t("scenario.col.block"))}</th>${thrs.map(x => `<th scope="col">${esc(t("scenario.min", { m: minutes(+x) }))}</th>`).join("")}<th scope="col">${esc(t("scenario.col.unr"))}</th></tr>`;
    const rows = dec.steps.map(s => `<tr><th scope="row">${esc(t(`scenario.block.${s.block}`))}</th>${thrs.map(x => `<td class="num">${signed(s.within_delta[x])}</td>`).join("")}<td class="num">${signed(s.unreachable_delta)}</td></tr>`).join("");
    const tot = `<tr class="tot"><th scope="row">${esc(t("scenario.col.total"))}</th>${thrs.map(x => `<td class="num">${signed(dec.total.within_delta[x])}</td>`).join("")}<td class="num">${signed(dec.total.unreachable_delta)}</td></tr>`;
    return `<h5>${esc(t("scenario.h.dec"))}</h5><div class="ext-table-wrap scen-tw"><table class="ext-table scen-table"><thead>${head}</thead><tbody>${rows}${tot}</tbody></table></div>
      <p class="scen-note">${esc(t("scenario.dec.note"))}</p>`;
  }
  function mahalleTable(r) {
    const rows = r.mahalle_top || [];
    if (!rows.length) return `<p class="scen-muted">${esc(t("scenario.no_mahalle"))}</p>`;
    const thr = r.thresholds_s[Math.min(1, r.thresholds_s.length - 1)];
    return `<div class="ext-table-wrap scen-tw"><table class="ext-table scen-table"><thead><tr><th>${esc(t("scenario.col.place"))}</th><th>${esc(t("scenario.col.aff"))}</th><th>${esc(t("scenario.col.dt"))}</th><th>${esc(t("scenario.col.within", { m: minutes(thr) }))}</th></tr></thead><tbody>
      ${rows.map(m => `<tr tabindex="0" data-fly="${esc(m.lon)},${esc(m.lat)}" title="${esc(t("scenario.cmp.show"))}"><td class="scen-place">${esc([m.ilce, m.mahalle].filter(Boolean).join(" · ") || m.unit_id)}</td>
        <td class="num">${numOr(m.affected_pop)}</td><td class="num">${signed(m.mean_dt_s, 0)}</td><td class="num">${signed(m.delta_within[String(thr)])}</td></tr>`).join("")}
      </tbody></table></div>`;
  }
  function compareTable() {
    if (!S.scen.length) return "";
    const thrs = [...new Set(S.scen.flatMap(s => s.res.thresholds_s))].sort((a, b) => a - b);
    const cols = S.scen.map(s => `<th scope="col" class="${s.id === S.cur ? "cur" : ""}"><button type="button" class="scen-sbtn" data-show="${esc(s.id)}" title="${esc(t("scenario.cmp.show"))}">${esc(s.label)}</button>
      <button type="button" class="scen-x" data-del="${esc(s.id)}" aria-label="${esc(t("scenario.cmp.remove"))} ${esc(s.label)}">×</button></th>`).join("");
    const row = (label, fn) => `<tr><th scope="row">${esc(label)}</th>${S.scen.map(s => `<td class="num${s.id === S.cur ? " cur" : ""}">${fn(s.res)}</td>`).join("")}</tr>`;
    const tot = (r, thr) => r.totals.find(x => x.threshold_s === thr);
    const rows = [
      row(t("scenario.cmp.mode"), r => esc(r.network)),
      row(t("scenario.cmp.blocks"), r => esc((r.blocks_active || []).map(b => t(`scenario.block.${b}`).split(" ")[0]).join("") || "—")),
      ...thrs.map(thr => row(t("scenario.cmp.delta", { m: minutes(thr) }), r => { const x = tot(r, thr); return x ? signed(x.pop_delta) : nd(); })),
      row(t("scenario.cmp.unreach"), r => signed(r.unreachable_delta)),
      row(t("scenario.cmp.dt"), r => signed(r.mean_dt_all_s, 1))
    ];
    return `<h5>${esc(t("scenario.h.compare"))}</h5><div class="ext-table-wrap scen-tw"><table class="ext-table scen-cmp"><thead><tr><th scope="col">${esc(t("scenario.cmp.kpi"))}</th>${cols}</tr></thead><tbody>${rows.join("")}</tbody></table></div>
      <p class="scen-note">${esc(t("scenario.cmp.note", { n: MAX_SCEN }))}</p>`;
  }
  function render() {
    if (!panelApi) return;
    const sc = current();
    panelApi.body.innerHTML = `<div class="scen-root">
      <p class="scen-intro">${esc(t("scenario.intro"))}</p>
      ${controls()}
      ${blockPortfolio()}${blockParks()}${blockClosed()}${blockNetwork()}
      <div class="scen-runrow"><button type="button" class="ext-btn primary" data-run ${S.busy ? "disabled" : ""}>${esc(t("scenario.run"))}</button></div>
      <div class="scen-status" aria-live="polite"></div>
      ${sc ? result(sc) : `<p class="scen-muted">${esc(t("scenario.empty"))}</p>`}
      ${compareTable()}
      <p class="ext-note scen-note">${esc(t("scenario.note"))}</p>
    </div>`;
    renderStatus();
  }

  /* ---------------- events ---------------- */
  function bind() {
    if (bound) return; bound = true;
    const body = panelApi.body;
    body.addEventListener("click", ev => {
      const el = ev.target.closest("button, tr[data-fly]"); if (!el) return;
      if (el.dataset.act === "port") { pickPortfolio(); return; }
      if (el.dataset.act) { start(el.dataset.act); return; }
      if (el.dataset.run !== undefined) { run(); return; }
      if (el.dataset.mode) {
        if (S.mode === el.dataset.mode) return;
        S.mode = el.dataset.mode;
        // closed parks belong to one mode's supply: drop the others
        S.closed = S.closed.filter(c => c.mode === S.mode);
        render(); drawDraft(); return;
      }
      if (el.dataset.thr) {
        const v = Number(el.dataset.thr); const has = S.thresholds.includes(v);
        if (has && S.thresholds.length === 1) return;
        S.thresholds = has ? S.thresholds.filter(x => x !== v) : [...S.thresholds, v].sort((a, b) => a - b);
        const sc = current();
        if (sc && !S.busy) run({ ...sc.req, thresholds: S.thresholds.slice() }, sc.id); else render();
        return;
      }
      if (el.dataset.eff) { S.effect = el.dataset.eff; render(); return; }
      if (el.dataset.rm) {
        const id = el.dataset.id;
        if (el.dataset.rm === "port") { S.port = null; S.allowCross = false; }
        else if (el.dataset.rm === "parks") S.parks = S.parks.filter(p => String(p.id) !== id);
        else if (el.dataset.rm === "closed") S.closed = S.closed.filter(c => String(c.id) !== id);
        else if (el.dataset.rm === "closures") S.closures = S.closures.filter(c => String(c.id) !== id);
        render(); drawDraft(); return;
      }
      if (el.dataset.pdf !== undefined) { pdf(); return; }
      if (el.dataset.show) { S.cur = el.dataset.show; const sc = current(); if (sc) panelApi.setProvenance(sc.res.provenance); render(); drawMap(true); return; }
      if (el.dataset.del) { S.scen = S.scen.filter(x => x.id !== el.dataset.del); if (S.cur === el.dataset.del) S.cur = S.scen.length ? S.scen[S.scen.length - 1].id : null; render(); drawMap(false); return; }
      if (el.dataset.fly) fly(el.dataset.fly);
    });
    body.addEventListener("keydown", ev => { const tr = ev.target.closest("tr[data-fly]"); if (tr && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); fly(tr.dataset.fly); } });
    body.addEventListener("change", ev => {
      const el = ev.target;
      if (el.matches("[data-area]")) { const v = Number(el.value); if (Number.isFinite(v) && v > 0) S.area = v; }
      else if (el.matches("[data-factor]")) { const v = Number(el.value); if (Number.isFinite(v) && v >= 1.5 && v <= 20) S.factor = v; }
      else if (el.matches("[data-preset]")) { if (el.checked) S.presets.add(el.dataset.preset); else S.presets.delete(el.dataset.preset); }
      else if (el.matches("[data-runsel]")) { S.runSel = el.value; render(); }
      else if (el.matches("[data-allowcross]")) { S.allowCross = !!el.checked; }
      else if (el.matches("[data-solsel]")) { S.solSel = el.value.trim().toUpperCase(); }
    });
  }
  // run mode of a published run: the runs list (server-side) first, the run id as a fallback
  function runModeOf(runId) {
    const rr = (S.runs || []).find(r => r.run_id === runId);
    if (rr && rr.mode) return rr.mode;
    const low = String(runId || "").toLowerCase();
    return low.includes("afet") ? "emergency" : (low.includes("gundelik") || low.includes("daily")) ? "daily" : null;
  }
  function pickPortfolio() {
    const inp = panelApi.body.querySelector("[data-solsel]");
    const sol = (inp ? inp.value : S.solSel).trim().toUpperCase();
    if (!S.runSel || !sol) return;
    S.solSel = sol;
    S.port = { run_id: S.runSel, solution_id: sol, candidate_ids: null };
    render();
  }
  function fly(spec) {
    const [lon, lat] = String(spec).split(",").map(Number);
    const m = ext.getMap(); if (m && Number.isFinite(lon) && Number.isFinite(lat)) m.flyTo({ center: [lon, lat], zoom: Math.max(m.getZoom(), 14), duration: 700 });
  }

  ext.on("lang", () => { if (panelApi) render(); });
  ext.on("theme", () => { if (isOpen() && current()) { ext.removeByPrefix(PFX + "nodes"); drawMap(false); } });
  ext.on("panel-close", id => { if (id === ID) { if (S.drawing) ext.clearDraw(); S.drawing = null; clearTimeout(pollTimer); clearMap(); } });
  ext.on("panel-open", id => { if (id === ID) drawMap(false); });

  function open() {
    panelApi = ext.panel(ID, { titleKey: "scenario.title", icon: "⧉" });
    panelApi.el.classList.add("scen-panel");
    bind();
    render();
    panelApi.show();
    if (!S.ready) warm();
    loadRuns();
    drawMap(false);
  }

  ext.register({
    id: ID, icon: "⧉", titleKey: "scenario.title", subtitleKey: "scenario.subtitle",
    keywords: ["bileşik", "senaryo", "composite", "scenario", "portföy", "portfolio", "yeni park", "kapat", "kesinti", "disruption", "birleşik"],
    open
  });
})();
