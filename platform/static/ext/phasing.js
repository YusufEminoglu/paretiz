/* PARETİZ ext module: phasing — Etaplama / Portfolio Implementation Phasing.
 *
 * Exploratory scheduling of a published Pareto portfolio across 2..6 budget
 * phases using four ordering rules: saglamlik, erisim_maliyet, ilce_dengesi,
 * kullanici. No new optimisation is performed and no solution/ordering is
 * labelled best, optimal or recommended. Backend: /api/v1/ext/phasing/*.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/phasing";
  const RULES = ["saglamlik", "erisim_maliyet", "ilce_dengesi", "kullanici"];
  const RULE_COLORS = {
    saglamlik: "#1f9b8e",
    erisim_maliyet: "#cf9836",
    ilce_dengesi: "#5b7fb8",
    kullanici: "#9a6fb0",
  };
  const TYPE_COLORS = { create: "#1f9b8e", upgrade: "#cf9836" };

  ext.strings({
    tr: {
      "phasing.title": "Etaplama",
      "phasing.subtitle": "Seçili portföyün dönem bütçelerine göre uygulama zamanlaması",
      "phasing.warming": "Aday havuzu ve yaya ağı OD matrisi yükleniyor…",
      "phasing.warm_error": "Veri yüklenemedi: {msg}",
      "phasing.run": "Yayımlanmış koşu",
      "phasing.run_none": "Yayımlanmış koşu yok",
      "phasing.run_ready": "nihai",
      "phasing.run_not_ready": "nihai değil",
      "phasing.run_superseded": "yerine yenisi var",
      "phasing.sol": "Portföy (çözüm)",
      "phasing.sol_pick": "Portföy seçin",
      "phasing.sol_opt": "{id} · {nc} oluştur + {nu} iyileştir",
      "phasing.sol_empty": "Bu portföyde seçili aday yok (boş çözüm).",
      "phasing.rule": "Sıralama kuralı",
      "phasing.rule.saglamlik": "Sağlamlık (seçim sıklığı)",
      "phasing.rule.erisim_maliyet": "Erişim kazancı / bağıl maliyet",
      "phasing.rule.ilce_dengesi": "İlçe dengesi (açık talebe göre döngü)",
      "phasing.rule.kullanici": "Kullanıcı sırası",
      "phasing.n_phases": "Etap sayısı",
      "phasing.phase_opt": "{n} etap",
      "phasing.custom_shares": "Özel dönem bütçe payları (toplam 1)",
      "phasing.share_label": "{p}. etap payı",
      "phasing.shares_sum": "Toplam: {s}",
      "phasing.shares_bad": "Dönem bütçe paylarının toplamı 1 olmalıdır.",
      "phasing.compute": "Etaplamayı güncelle",
      "phasing.csv": "CSV indir",
      "phasing.mode_daily": "Gündelik erişim (N0)",
      "phasing.mode_emergency": "Afet toplanma (N1)",
      "phasing.cost_note": "Maliyet birimi bağıl maliyet vekili q_j'dir (TL değildir). Bu araç mevcut portföy için keşifsel zamanlama üretir; yeni optimizasyon yapmaz.",
      "phasing.od_note": "Erişim kazancı / maliyet kuralı ve kümülatif erişim değerleri yayımlanmış yaya OD'si (ext_sites) ile hesaplanan keşifsel ölçüdür; kapasiteli modelin U amacı değildir.",
      "phasing.tab.plan": "Plan",
      "phasing.tab.map": "Harita",
      "phasing.tab.curve": "Eğri",
      "phasing.kpi.cands": "Portföy adayı",
      "phasing.kpi.phases": "Etap sayısı",
      "phasing.kpi.cost": "Toplam bağıl maliyet",
      "phasing.kpi.cost_unit": "q_j · bağıl maliyet",
      "phasing.kpi.overrun": "Bütçe aşımı olan etap",
      "phasing.kpi.new_access": "{m} dk yeni erişen",
      "phasing.kpi.wnew": "ağırlıklı {v}",
      "phasing.gantt.title": "Dönemlere göre kümülatif bağıl maliyet planı",
      "phasing.gantt.x": "Kümülatif bağıl maliyet (q_j)",
      "phasing.gantt.start": "Başlangıç",
      "phasing.gantt.phase_cost": "Etap maliyeti",
      "phasing.gantt.target": "Hedef bütçe",
      "phasing.gantt.overrun": "Bütçe aşımı",
      "phasing.phase.budget": "Hedef bütçe: {v} bağıl maliyet",
      "phasing.phase.actual": "Etap maliyeti: {v} bağıl maliyet",
      "phasing.phase.cum": "Kümülatif: {v}",
      "phasing.phase.overrun_exceeds": "Bütçe aşımı · tekil aday etap bütçesini aşıyor (+{v})",
      "phasing.phase.overrun_residual": "Bütçe aşımı · kalan bütçeye sığmayan aday (+{v})",
      "phasing.phase.empty": "Bu etaba aday atanmadı.",
      "phasing.phase.count": "{n} aday ({nc} oluştur, {nu} iyileştir)",
      "phasing.phase.cum_access": "Etap sonu {m} dk yeni erişen: {v} kişi",
      "phasing.user_hint": "Kullanıcı sırası etkin: aşağıdaki aday fişlerindeki ↑ / ↓ düğmeleriyle sırayı değiştirip etaplamayı yeniden hesaplayabilirsiniz.",
      "phasing.user_reset": "Sözleşme sırasına sıfırla",
      "phasing.move_up": "Yukarı taşı",
      "phasing.move_down": "Aşağı taşı",
      "phasing.map.play": "Oynat",
      "phasing.map.pause": "Duraklat",
      "phasing.map.reset": "Başa al",
      "phasing.map.all": "Tümü",
      "phasing.map.step_readout": "{label} gösteriliyor · kümülatif {nc} aday · kümülatif bağıl maliyet {cost} · {m} dk yeni erişen: {pop} kişi",
      "phasing.map.all_readout": "Tüm etaplar ({np} etap, {nc} aday) gösteriliyor.",
      "phasing.map.legend_title": "Harita katmanı · etaplara göre aday alanlar",
      "phasing.map.overrun_leg": "Bütçe aşımı olan etap",
      "phasing.curve.title": "Kümülatif yeni erişen nüfus — kümülatif bağıl maliyet",
      "phasing.curve.thr": "Erişim eşiği",
      "phasing.curve.metric": "Gösterge",
      "phasing.curve.pop": "Kişi",
      "phasing.curve.wpop": "Kırılganlık-ağırlıklı",
      "phasing.curve.compare_btn": "Tüm 4 kuralı karşılaştır",
      "phasing.curve.comparing": "Kurallar karşılaştırılıyor…",
      "phasing.curve.x": "Kümülatif bağıl maliyet (q_j)",
      "phasing.curve.y": "Kümülatif yeni erişen ({m} dk)",
      "phasing.min_chip": "{m} dk",
      "phasing.n_cand": "{n} aday",
      "phasing.curve.start": "Başlangıç (0)",
      "phasing.cmp.rule": "Kural",
      "phasing.cmp.phases": "Etap",
      "phasing.cmp.overrun": "Aşım",
      "phasing.cmp.p1_cost": "1. etap maliyeti",
      "phasing.cmp.p1_gain": "1. etapta kazanılan ({m} dk)",
      "phasing.cmp.final_gain": "Son toplam ({m} dk)",
      "phasing.cmp.custom_fallback": "Kullanıcı sırası verilmediği için sözleşme sırası kullanıldı.",
      "phasing.pick_hint": "Etaplama görmek için yukarıdan bir koşu ve boş olmayan bir portföy seçin.",
      "phasing.loading_plan": "Etaplama hesaplanıyor…",
      "phasing.err": "Hata: {msg}"
    },
    en: {
      "phasing.title": "Phasing",
      "phasing.subtitle": "Implementation phasing of a selected portfolio across budget periods",
      "phasing.warming": "Loading the candidate pool and walking network OD matrix…",
      "phasing.warm_error": "Data could not be loaded: {msg}",
      "phasing.run": "Published run",
      "phasing.run_none": "No published run",
      "phasing.run_ready": "final",
      "phasing.run_not_ready": "not final",
      "phasing.run_superseded": "superseded",
      "phasing.sol": "Portfolio (solution)",
      "phasing.sol_pick": "Choose a portfolio",
      "phasing.sol_opt": "{id} · {nc} create + {nu} upgrade",
      "phasing.sol_empty": "This portfolio has no selected candidates (empty solution).",
      "phasing.rule": "Ordering rule",
      "phasing.rule.saglamlik": "Robustness (selection frequency)",
      "phasing.rule.erisim_maliyet": "Access gain / relative cost",
      "phasing.rule.ilce_dengesi": "District balance (round-robin by unmet need)",
      "phasing.rule.kullanici": "User-defined order",
      "phasing.n_phases": "Number of phases",
      "phasing.phase_opt": "{n} phases",
      "phasing.custom_shares": "Custom per-phase budget shares (must sum to 1)",
      "phasing.share_label": "Phase {p} share",
      "phasing.shares_sum": "Sum: {s}",
      "phasing.shares_bad": "Per-phase budget shares must sum to 1.",
      "phasing.compute": "Update phasing",
      "phasing.csv": "Download CSV",
      "phasing.mode_daily": "Everyday access (N0)",
      "phasing.mode_emergency": "Emergency assembly (N1)",
      "phasing.cost_note": "Cost is the relative cost proxy q_j (never TRY). This tool schedules an existing portfolio exploratorily; it does not optimise.",
      "phasing.od_note": "The access gain / cost rule and cumulative access values use the exploratory ext_sites evaluation on the published walking OD, not the U objective of the capacitated model.",
      "phasing.tab.plan": "Plan",
      "phasing.tab.map": "Map",
      "phasing.tab.curve": "Curve",
      "phasing.kpi.cands": "Portfolio candidates",
      "phasing.kpi.phases": "Phases",
      "phasing.kpi.cost": "Total relative cost",
      "phasing.kpi.cost_unit": "q_j · relative cost",
      "phasing.kpi.overrun": "Overrun phases",
      "phasing.kpi.new_access": "Newly within {m} min",
      "phasing.kpi.wnew": "weighted {v}",
      "phasing.gantt.title": "Cumulative relative cost schedule by phase",
      "phasing.gantt.x": "Cumulative relative cost (q_j)",
      "phasing.gantt.start": "Start",
      "phasing.gantt.phase_cost": "Phase cost",
      "phasing.gantt.target": "Target budget",
      "phasing.gantt.overrun": "Budget overrun",
      "phasing.phase.budget": "Target budget: {v} relative cost",
      "phasing.phase.actual": "Phase cost: {v} relative cost",
      "phasing.phase.cum": "Cumulative: {v}",
      "phasing.phase.overrun_exceeds": "Budget overrun · single candidate exceeds phase budget (+{v})",
      "phasing.phase.overrun_residual": "Budget overrun · candidate did not fit remaining budgets (+{v})",
      "phasing.phase.empty": "No candidate assigned to this phase.",
      "phasing.phase.count": "{n} candidates ({nc} create, {nu} upgrade)",
      "phasing.phase.cum_access": "End of phase new within {m} min: {v} persons",
      "phasing.user_hint": "User-defined order active: use ↑ / ↓ buttons on candidate chips below to reorder and re-pack phases.",
      "phasing.user_reset": "Reset to contract order",
      "phasing.move_up": "Move up",
      "phasing.move_down": "Move down",
      "phasing.map.play": "Play",
      "phasing.map.pause": "Pause",
      "phasing.map.reset": "Reset",
      "phasing.map.all": "All",
      "phasing.map.step_readout": "Showing up to {label} · {nc} cumulative candidates · cumulative relative cost {cost} · newly within {m} min: {pop} persons",
      "phasing.map.all_readout": "Showing all phases ({np} phases, {nc} candidates).",
      "phasing.map.legend_title": "Map layer · candidate sites by phase",
      "phasing.map.overrun_leg": "Phase with budget overrun",
      "phasing.curve.title": "Cumulative newly served population vs cumulative relative cost",
      "phasing.curve.thr": "Access threshold",
      "phasing.curve.metric": "Indicator",
      "phasing.curve.pop": "Persons",
      "phasing.curve.wpop": "Vulnerability-weighted",
      "phasing.curve.compare_btn": "Compare all 4 rules",
      "phasing.curve.comparing": "Comparing rules…",
      "phasing.curve.x": "Cumulative relative cost (q_j)",
      "phasing.curve.y": "Cumulative newly within {m} min",
      "phasing.min_chip": "{m} min",
      "phasing.n_cand": "{n} candidates",
      "phasing.curve.start": "Start (0)",
      "phasing.cmp.rule": "Rule",
      "phasing.cmp.phases": "Phases",
      "phasing.cmp.overrun": "Overrun",
      "phasing.cmp.p1_cost": "Phase 1 cost",
      "phasing.cmp.p1_gain": "Phase 1 gain ({m} min)",
      "phasing.cmp.final_gain": "Final total ({m} min)",
      "phasing.cmp.custom_fallback": "No user order given; contract order was used for the user rule.",
      "phasing.pick_hint": "Choose a published run and a non-empty portfolio above to compute phasing.",
      "phasing.loading_plan": "Computing phasing…",
      "phasing.err": "Error: {msg}"
    }
  });

  /* ---------------- state ---------------- */
  const S = {
    ready: false,
    warmError: null,
    tab: "plan",
    runs: [],
    runId: "",
    front: null,
    frontFor: "",
    solId: "",
    rule: "saglamlik",
    nPhases: 3,
    useCustomShares: false,
    shares: ["0.34", "0.33", "0.33"],
    customOrder: [],
    contractOrder: [],
    plan: null,
    planBusy: false,
    planError: null,
    compare: null,
    compareBusy: false,
    compareError: null,
    curveThr: 600,
    curveWeighted: false,
    mapStep: null, // null = all phases, or 1..P
    playing: false,
    focusId: null,
  };

  let panelApi = null;
  let bound = false;
  let playTimer = null;
  let planSeq = 0;
  let cmpSeq = 0;
  let mapBound = false;

  /* ---------------- helpers ---------------- */
  const isOpen = () => panelApi && !panelApi.el.hidden;
  const n0 = v => ext.fmt(v, 0);
  const n1 = v => ext.fmt(v, 1);
  const n2 = v => ext.fmt(v, 2);
  const nd = () => `<span class="phasing-nd">${esc(t("ext.no_data"))}</span>`;
  const val = (v, f = n0) => (v === null || v === undefined) ? nd() : esc(f(v));
  const opt = (value, label, selected) => `<option value="${esc(value)}"${selected ? " selected" : ""}>${esc(label)}</option>`;
  const phaseLabel = ph => ext.lang() === "en" ? ph.label_en : ph.label_tr;
  const ruleLabel = r => t(`phasing.rule.${r}`);

  function defaultSharesFor(k) {
    const base = Math.floor((100 / k)) / 100;
    const arr = Array.from({ length: k }, () => base.toFixed(2));
    const diff = +(1 - base * k).toFixed(2);
    arr[0] = (base + diff).toFixed(2);
    return arr;
  }

  function parsedShares() {
    if (!S.useCustomShares) return null;
    const vals = S.shares.map(v => parseFloat(String(v).replace(",", ".")));
    if (vals.length < 2 || vals.length > 6 || vals.some(v => !Number.isFinite(v) || v <= 0)) return { valid: false, sum: NaN, values: vals };
    const sum = vals.reduce((a, b) => a + b, 0);
    return { valid: Math.abs(sum - 1.0) <= 1e-4, sum, values: vals };
  }

  function runStamp(r) {
    const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(r.run_id || "");
    return m && S.runs.filter(x => x.title === r.title).length > 1 ? ` · ${m[1]}-${m[2]}-${m[3]} ${m[4]}:${m[5]}` : "";
  }

  function requestBody() {
    const body = {
      run_id: S.runId,
      solution_id: S.solId,
      rule: S.rule,
    };
    if (S.useCustomShares) {
      const ps = parsedShares();
      body.budget_shares = ps ? ps.values : [];
    } else {
      body.n_phases = S.nPhases;
    }
    if (S.rule === "kullanici" && S.customOrder.length) {
      body.custom_order = S.customOrder;
    }
    return body;
  }

  /* ---------------- data loading ---------------- */
  async function warmUp() {
    S.ready = false;
    S.warmError = null;
    render();
    try {
      let st = await ext.api(`${API}/status?warm=1`);
      while (!(st.pool_ready && st.network_ready)) {
        if (st.error) throw new Error(st.error);
        await new Promise(r => setTimeout(r, 700));
        st = await ext.api(`${API}/status`);
      }
      await loadRuns();
      S.ready = true;
      render();
      if (S.runId) await loadFront(S.solId || null);
    } catch (e) {
      S.warmError = e.message;
      render();
    }
  }

  async function loadRuns() {
    try {
      const data = await ext.api("/api/v1/final-runs");
      S.runs = (data.runs || []).filter(r => !r.load_error);
      if (!S.runId && S.runs.length) {
        S.runId = (S.runs.find(r => !r.superseded) || S.runs[0]).run_id;
      }
    } catch (_) {
      S.runs = [];
    }
  }

  async function loadFront(preferredSolId) {
    if (!S.runId) {
      S.front = null; S.frontFor = ""; S.solId = ""; S.plan = null; S.compare = null;
      render(); return;
    }
    S.frontFor = S.runId;
    S.front = null;
    S.plan = null;
    S.compare = null;
    S.planError = null;
    render();
    try {
      const f = await ext.api(`/api/v1/final-runs/${encodeURIComponent(S.runId)}/front`);
      S.front = f;
      const sols = (f && f.solutions) || [];
      const nonEmpty = sols.filter(s => (s.nc || 0) + (s.nu || 0) > 0);
      if (preferredSolId && sols.some(s => s.id === preferredSolId)) {
        S.solId = preferredSolId;
      } else if (S.solId && sols.some(s => s.id === S.solId)) {
        // keep
      } else if (nonEmpty.length) {
        S.solId = nonEmpty[Math.min(Math.floor(nonEmpty.length / 4), nonEmpty.length - 1)].id;
      } else {
        S.solId = sols[0] ? sols[0].id : "";
      }
      syncContractOrderFromFront();
    } catch (e) {
      S.planError = e.message;
    }
    render();
    if (S.solId) runPlan();
  }

  function syncContractOrderFromFront() {
    const sols = (S.front && S.front.solutions) || [];
    const sol = sols.find(s => s.id === S.solId);
    const ids = sol && Array.isArray(sol.ids) ? [...sol.ids] : [];
    S.contractOrder = ids;
    S.customOrder = [...ids];
  }

  async function runPlan() {
    stopPlay();
    if (!S.runId || !S.solId) { S.plan = null; renderBody(); clearMap(); return; }
    const sol = ((S.front && S.front.solutions) || []).find(s => s.id === S.solId);
    if (sol && (!sol.ids || !sol.ids.length)) {
      S.plan = null;
      S.planError = t("phasing.sol_empty");
      renderBody();
      clearMap();
      return;
    }
    if (S.useCustomShares) {
      const ps = parsedShares();
      if (!ps || !ps.valid) {
        S.planError = t("phasing.shares_bad");
        renderBody();
        return;
      }
    }
    if (S.rule === "kullanici" && !S.customOrder.length) syncContractOrderFromFront();
    const seq = ++planSeq;
    S.planBusy = true;
    S.planError = null;
    S.compare = null;
    S.compareError = null;
    panelApi && panelApi.busy(true);
    renderBody();
    try {
      const res = await ext.api(`${API}/plan`, { method: "POST", body: requestBody() });
      if (seq !== planSeq) return;
      S.plan = res;
      S.curveThr = res.access_threshold_s || 600;
      S.mapStep = null;
      if (!S.customOrder.length && Array.isArray(res.ordered_candidate_ids)) {
        S.customOrder = [...res.ordered_candidate_ids];
      }
      panelApi && panelApi.setProvenance(res.provenance);
      // Story map (and any other listener) can follow the phase order of this plan.
      ext.emit("phasing-order", {
        run_id: S.runId, solution_id: S.solId, rule: res.rule,
        candidate_ids: Array.isArray(res.ordered_candidate_ids) ? [...res.ordered_candidate_ids] : [],
        phases: (res.phases || []).map(p => ({ phase: p.phase, candidate_ids: [...(p.candidate_ids || [])] }))
      });
    } catch (e) {
      if (seq === planSeq) {
        S.plan = null;
        S.planError = e.message;
      }
    } finally {
      if (seq === planSeq) {
        S.planBusy = false;
        panelApi && panelApi.busy(false);
        renderBody();
        drawMap(true);
      }
    }
  }

  async function runCompareRules() {
    if (!S.runId || !S.solId) return;
    if (S.useCustomShares) {
      const ps = parsedShares();
      if (!ps || !ps.valid) { S.compareError = t("phasing.shares_bad"); renderCurveTab(); return; }
    }
    const seq = ++cmpSeq;
    S.compareBusy = true;
    S.compareError = null;
    renderCurveTab();
    try {
      const body = {
        run_id: S.runId,
        solution_id: S.solId,
      };
      if (S.useCustomShares) body.budget_shares = parsedShares().values;
      else body.n_phases = S.nPhases;
      if (S.rule === "kullanici" && S.customOrder.length) body.custom_order = S.customOrder;
      const res = await ext.api(`${API}/compare-rules`, { method: "POST", body });
      if (seq !== cmpSeq) return;
      S.compare = res;
      panelApi && panelApi.setProvenance(res.provenance);
    } catch (e) {
      if (seq === cmpSeq) S.compareError = e.message;
    } finally {
      if (seq === cmpSeq) {
        S.compareBusy = false;
        renderCurveTab();
      }
    }
  }

  async function downloadCsv() {
    if (!S.runId || !S.solId) return;
    try {
      const res = await fetch(`${API}/plan.csv`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(requestBody()),
      });
      if (!res.ok) {
        const txt = await res.text();
        let msg = res.statusText;
        try { msg = JSON.parse(txt).detail || msg; } catch (_) {}
        throw new Error(msg);
      }
      const blob = await res.blob();
      ext.download(`paretiz_etaplama_${S.solId}_${S.rule}.csv`, blob, "text/csv;charset=utf-8");
    } catch (e) {
      ext.toast(t("phasing.err", { msg: e.message }));
    }
  }

  /* ---------------- map layers & playback ---------------- */
  function stopPlay() {
    if (playTimer) {
      clearInterval(playTimer);
      playTimer = null;
    }
    S.playing = false;
  }

  function clearMap() {
    stopPlay();
    ext.removeByPrefix("ext-phasing-");
  }

  function bindMapEvents(m) {
    if (mapBound) return;
    mapBound = true;
    const onClick = e => {
      if (ext.isDrawing()) return;
      const f = e.features && e.features[0];
      if (!f || !f.properties) return;
      S.focusId = String(f.properties.candidate_id || "");
      drawFocus();
      const ph = f.properties.phase;
      const ilce = ext.placeName(f.properties.ilce, f.properties.mahalle);
      const cost = f.properties.cost_proxy !== null && f.properties.cost_proxy !== undefined ? n1(f.properties.cost_proxy) : t("ext.no_data");
      ext.toast(`${S.focusId} · ${ph}. etap · ${ilce} · ${cost}`);
    };
    ["ext-phasing-poly-fill", "ext-phasing-pts"].forEach(lid => {
      m.on("click", lid, onClick);
      m.on("mouseenter", lid, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = "pointer"; });
      m.on("mouseleave", lid, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = ""; });
    });
  }

  function ensureMapLayers() {
    const m = ext.getMap();
    if (!m) return false;
    const empty = { type: "FeatureCollection", features: [] };
    ["ext-phasing-poly", "ext-phasing-pts", "ext-phasing-focus"].forEach(src => {
      if (!m.getSource(src)) ext.setGeoJSON(src, empty);
    });
    ext.addLayerOnce({
      id: "ext-phasing-poly-fill",
      type: "fill",
      source: "ext-phasing-poly",
      filter: ["in", "$type", "Polygon", "MultiPolygon"],
      paint: {
        "fill-color": ["coalesce", ["get", "phase_color"], "#1f9b8e"],
        "fill-opacity": 0.48,
      },
    });
    ext.addLayerOnce({
      id: "ext-phasing-poly-line",
      type: "line",
      source: "ext-phasing-poly",
      paint: {
        "line-color": ["case", ["boolean", ["get", "overrun"], false], "#c96e52", ext.isDark() ? "#ece6da" : "#1f2b29"],
        "line-width": ["case", ["boolean", ["get", "overrun"], false], 2.2, 1.2],
      },
    });
    ext.addLayerOnce({
      id: "ext-phasing-pts",
      type: "circle",
      source: "ext-phasing-pts",
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 4.5, 13, 7, 16, 10],
        "circle-color": ["coalesce", ["get", "phase_color"], "#1f9b8e"],
        "circle-stroke-color": ["case", ["boolean", ["get", "overrun"], false], "#c96e52", "#ffffff"],
        "circle-stroke-width": ["case", ["boolean", ["get", "overrun"], false], 2.4, 1.6],
        "circle-opacity": 0.92,
      },
    });
    ext.addLayerOnce({
      id: "ext-phasing-focus",
      type: "circle",
      source: "ext-phasing-focus",
      paint: {
        "circle-radius": 11,
        "circle-color": "rgba(0,0,0,0)",
        "circle-stroke-color": "#c96e52",
        "circle-stroke-width": 3,
      },
    });
    bindMapEvents(m);
    return true;
  }

  function filteredGeoJSON() {
    const fc = S.plan && S.plan.geojson;
    if (!fc || !Array.isArray(fc.features)) return { type: "FeatureCollection", features: [] };
    const step = S.mapStep;
    const feats = step === null ? fc.features : fc.features.filter(f => (f.properties && f.properties.phase) <= step);
    return { type: "FeatureCollection", features: feats };
  }

  function filteredPointsGeoJSON(polyFC) {
    return {
      type: "FeatureCollection",
      features: (polyFC.features || [])
        .filter(f => f.properties && Number.isFinite(f.properties.lon) && Number.isFinite(f.properties.lat))
        .map(f => ({
          type: "Feature",
          geometry: { type: "Point", coordinates: [f.properties.lon, f.properties.lat] },
          properties: f.properties,
        })),
    };
  }

  function drawFocus() {
    ext.whenMap(() => {
      if (!isOpen() || !ensureMapLayers()) return;
      const fc = S.plan && S.plan.geojson;
      const feat = fc && S.focusId ? (fc.features || []).find(f => f.properties && f.properties.candidate_id === S.focusId) : null;
      const out = feat && Number.isFinite(feat.properties.lon) && Number.isFinite(feat.properties.lat)
        ? { type: "FeatureCollection", features: [{ type: "Feature", geometry: { type: "Point", coordinates: [feat.properties.lon, feat.properties.lat] }, properties: feat.properties }] }
        : { type: "FeatureCollection", features: [] };
      ext.setGeoJSON("ext-phasing-focus", out);
    });
  }

  function drawMap(fit = false) {
    ext.whenMap(() => {
      if (!isOpen() || !ensureMapLayers()) return;
      const polyFC = filteredGeoJSON();
      ext.setGeoJSON("ext-phasing-poly", polyFC);
      ext.setGeoJSON("ext-phasing-pts", filteredPointsGeoJSON(polyFC));
      drawFocus();
      if (fit && S.plan && S.plan.geojson && S.plan.geojson.features.length) {
        ext.fitGeoJSON(S.plan.geojson, 70);
      }
    });
  }

  function togglePlay() {
    if (!S.plan || !S.plan.phases || !S.plan.phases.length) return;
    if (S.playing) {
      stopPlay();
      renderMapTab();
      return;
    }
    const maxP = S.plan.phases.length;
    if (S.mapStep === null || S.mapStep >= maxP) S.mapStep = 1;
    S.playing = true;
    drawMap(false);
    renderMapTab();
    playTimer = setInterval(() => {
      if (!isOpen() || !S.plan) { stopPlay(); return; }
      if (S.mapStep === null) S.mapStep = 1;
      else if (S.mapStep < maxP) S.mapStep += 1;
      else {
        stopPlay();
        renderMapTab();
        return;
      }
      drawMap(false);
      renderMapTab();
    }, 1250);
  }

  /* ---------------- rendering ---------------- */
  function slot(name) {
    return panelApi && panelApi.body.querySelector(`[data-slot="${name}"]`);
  }

  function render() {
    if (!panelApi) return;
    const b = panelApi.body;
    if (!S.ready) {
      b.innerHTML = `<div class="phasing-root"><p class="phasing-loading" role="status">${S.warmError ? esc(t("phasing.warm_error", { msg: S.warmError })) : esc(t("phasing.warming"))}</p></div>`;
      return;
    }
    const runOpts = S.runs.length
      ? S.runs.map(r => opt(r.run_id, `${r.title || r.run_id}${runStamp(r)} · ${r.readiness && r.readiness.research_result_ready ? t("phasing.run_ready") : t("phasing.run_not_ready")}${r.superseded ? " · " + t("phasing.run_superseded") : ""}`, r.run_id === S.runId)).join("")
      : opt("", t("phasing.run_none"), true);
    const sols = (S.front && S.front.solutions) || [];
    const solOpts = opt("", t("phasing.sol_pick"), !S.solId) + sols.map(s => opt(s.id, t("phasing.sol_opt", { id: s.id, nc: s.nc, nu: s.nu }), s.id === S.solId)).join("");
    const ruleOpts = RULES.map(r => opt(r, ruleLabel(r), r === S.rule)).join("");
    const phaseOpts = [2, 3, 4, 5, 6].map(k => opt(String(k), t("phasing.phase_opt", { n: k }), k === S.nPhases)).join("");

    const ps = parsedShares();
    const sumText = ps && Number.isFinite(ps.sum) ? t("phasing.shares_sum", { s: ps.sum.toFixed(2) }) : t("phasing.shares_bad");
    const sharesInputs = S.shares.map((v, i) => `
      <label class="ext-field">${esc(t("phasing.share_label", { p: i + 1 }))}
        <input type="number" step="0.01" min="0.01" max="0.99" data-share-idx="${i}" value="${esc(v)}">
      </label>`).join("");

    const tabs = ["plan", "map", "curve"].map(k => `
      <button type="button" role="tab" id="phasing-tab-${k}" aria-controls="phasing-pane-${k}" aria-selected="${S.tab === k}" tabindex="${S.tab === k ? 0 : -1}" data-act="tab" data-tab="${k}">${esc(t(`phasing.tab.${k}`))}</button>
    `).join("");

    b.innerHTML = `<div class="phasing-root">
      <section class="phasing-controls">
        <div class="phasing-grid">
          <label class="ext-field">${esc(t("phasing.run"))}
            <select data-bind="run" ${S.runs.length ? "" : "disabled"}>${runOpts}</select>
          </label>
          <label class="ext-field">${esc(t("phasing.sol"))}
            <select data-bind="sol" ${sols.length ? "" : "disabled"}>${solOpts}</select>
          </label>
          <label class="ext-field">${esc(t("phasing.rule"))}
            <select data-bind="rule">${ruleOpts}</select>
          </label>
          <label class="ext-field">${esc(t("phasing.n_phases"))}
            <select data-bind="nPhases">${phaseOpts}</select>
          </label>
        </div>
        <div class="phasing-shares-box">
          <div class="phasing-shares-head">
            <label class="phasing-check">
              <input type="checkbox" data-bind="useCustomShares" ${S.useCustomShares ? "checked" : ""}>
              <span>${esc(t("phasing.custom_shares"))}</span>
            </label>
            ${S.useCustomShares ? `<span class="${ps && ps.valid ? "phasing-sum-ok" : "phasing-sum-bad"}" data-slot="shares-sum">${esc(sumText)}</span>` : ""}
          </div>
          ${S.useCustomShares ? `<div class="phasing-shares-grid">${sharesInputs}</div>` : ""}
        </div>
        <div class="phasing-actions">
          <div class="ext-row">
            <button type="button" class="ext-btn primary" data-act="compute" ${S.solId && !S.planBusy ? "" : "disabled"}>${esc(t("phasing.compute"))}</button>
            <button type="button" class="ext-btn" data-act="csv" ${S.plan ? "" : "disabled"}>${esc(t("phasing.csv"))}</button>
          </div>
          <span class="ext-note">${S.plan ? esc(t(`phasing.mode_${S.plan.mode}`)) : ""}</span>
        </div>
      </section>
      <p class="ext-note">${esc(t("phasing.cost_note"))}</p>
      <div class="ext-tabs" role="tablist" aria-label="${esc(t("phasing.title"))}">${tabs}</div>
      <div class="phasing-pane" id="phasing-pane-plan" role="tabpanel" aria-labelledby="phasing-tab-plan" ${S.tab === "plan" ? "" : "hidden"} data-slot="plan"></div>
      <div class="phasing-pane" id="phasing-pane-map" role="tabpanel" aria-labelledby="phasing-tab-map" ${S.tab === "map" ? "" : "hidden"} data-slot="map"></div>
      <div class="phasing-pane" id="phasing-pane-curve" role="tabpanel" aria-labelledby="phasing-tab-curve" ${S.tab === "curve" ? "" : "hidden"} data-slot="curve"></div>
    </div>`;

    renderBody();
  }

  function renderBody() {
    renderPlanTab();
    renderMapTab();
    renderCurveTab();
    const csvBtn = panelApi && panelApi.body.querySelector('[data-act="csv"]');
    if (csvBtn) csvBtn.disabled = !S.plan;
  }

  function kpi(label, value, sub) {
    return `<div class="ext-kpi"><b>${value}</b><span>${esc(label)}</span>${sub ? `<small>${esc(sub)}</small>` : ""}</div>`;
  }

  function renderPlanTab() {
    const el = slot("plan");
    if (!el) return;
    if (S.planBusy) {
      el.innerHTML = `<p class="ext-note" role="status">${esc(t("phasing.loading_plan"))}</p>`;
      return;
    }
    if (S.planError) {
      el.innerHTML = `<p class="phasing-err" role="alert">${esc(t("phasing.err", { msg: S.planError }))}</p>`;
      return;
    }
    if (!S.plan) {
      el.innerHTML = `<p class="ext-note">${esc(t("phasing.pick_hint"))}</p>`;
      return;
    }
    const p = S.plan;
    const thr = p.access_threshold_s || 600;
    const lastPhase = p.phases[p.phases.length - 1];
    const lastBand = lastPhase && (lastPhase.cumulative_totals || []).find(x => x.threshold_s === thr);

    const kpis = [
      kpi(t("phasing.kpi.cands"), esc(n0(p.n_candidates))),
      kpi(t("phasing.kpi.phases"), esc(n0(p.n_phases))),
      kpi(t("phasing.kpi.cost"), val(p.total_cost_proxy, n1), t("phasing.kpi.cost_unit")),
      kpi(t("phasing.kpi.overrun"), esc(n0(p.n_overrun_phases))),
      kpi(
        t("phasing.kpi.new_access", { m: thr / 60 }),
        lastBand ? val(lastBand.pop_new, n0) : nd(),
        lastBand && lastBand.wpop_new !== null ? t("phasing.kpi.wnew", { v: n0(lastBand.wpop_new) }) : ""
      ),
    ];

    const userBanner = p.rule === "kullanici"
      ? `<div class="phasing-warn"><div class="ext-row" style="justify-content:space-between"><span>${esc(t("phasing.user_hint"))}</span><button type="button" class="ext-btn" data-act="user-reset">${esc(t("phasing.user_reset"))}</button></div></div>`
      : "";
    const odBanner = p.rule === "erisim_maliyet"
      ? `<p class="phasing-warn">${esc(t("phasing.od_note"))}</p>`
      : "";

    let gIdx = 0;
    const totalOrderLen = S.customOrder.length;
    const phaseCards = p.phases.map(ph => {
      const band = (ph.cumulative_totals || []).find(x => x.threshold_s === thr);
      const distPills = Object.entries(ph.district_counts || {})
        .map(([ilce, cnt]) => `<span class="phasing-dist-pill">${esc(ilce === "Veri yok" ? t("ext.no_data") : ((ph.district_names || {})[ilce] || ext.districtName(ilce)))}: ${esc(n0(cnt))}</span>`)
        .join("");

      const chips = ph.candidates.length
        ? `<ul class="phasing-chips">${ph.candidates.map(c => {
            const curPos = gIdx++;
            const moveBtns = p.rule === "kullanici"
              ? `<button type="button" class="phasing-move-btn" data-act="move-up" data-idx="${curPos}" ${curPos === 0 ? "disabled" : ""} aria-label="${esc(t("phasing.move_up") + " " + c.candidate_id)}">↑</button>
                 <button type="button" class="phasing-move-btn" data-act="move-down" data-idx="${curPos}" ${curPos >= totalOrderLen - 1 ? "disabled" : ""} aria-label="${esc(t("phasing.move_down") + " " + c.candidate_id)}">↓</button>`
              : "";
            const sub = c.cost_proxy !== null && c.cost_proxy !== undefined ? n1(c.cost_proxy) : t("ext.no_data");
            return `<li class="phasing-chip">
              <span class="phasing-kind-dot" style="background:${TYPE_COLORS[c.kind] || "#888"}"></span>
              <button type="button" class="phasing-chip-btn" data-act="focus-cand" data-id="${esc(c.candidate_id)}">${esc(c.candidate_id)}</button>
              <small>${esc(ext.districtName(c.ilce || ""))} · ${esc(sub)}</small>
              ${moveBtns}
            </li>`;
          }).join("")}</ul>`
        : `<p class="ext-note">${esc(t("phasing.phase.empty"))}</p>`;

      const overrunBadge = ph.overrun
        ? `<span class="phasing-overrun-badge">${esc(t(ph.overrun_reason === "exceeds_phase_budget" ? "phasing.phase.overrun_exceeds" : "phasing.phase.overrun_residual", { v: ph.overrun_amount !== null ? n1(ph.overrun_amount) : t("ext.no_data") }))}</span>`
        : "";

      return `<article class="phasing-phase-card${ph.overrun ? " overrun" : ""}">
        <header class="phasing-phase-head">
          <div class="phasing-phase-title">
            <span class="phasing-swatch" style="background:${esc(ph.color)}"></span>
            <span>${esc(phaseLabel(ph))}</span>
            ${overrunBadge}
          </div>
          <div class="phasing-phase-meta">
            <span>${esc(t("phasing.phase.count", { n: ph.n_candidates, nc: ph.n_create, nu: ph.n_upgrade }))}</span>
          </div>
        </header>
        <div class="phasing-phase-meta">
          <span>${esc(t("phasing.phase.budget", { v: ph.target_budget !== null ? n1(ph.target_budget) : t("ext.no_data") }))}</span>
          <span>${esc(t("phasing.phase.actual", { v: ph.phase_cost !== null ? n1(ph.phase_cost) : t("ext.no_data") }))}</span>
          <span>${esc(t("phasing.phase.cum", { v: ph.cumulative_cost !== null ? n1(ph.cumulative_cost) : t("ext.no_data") }))}</span>
        </div>
        ${band && band.pop_new !== null ? `<p class="ext-note">${esc(t("phasing.phase.cum_access", { m: thr / 60, v: n0(band.pop_new) }))}</p>` : ""}
        <div class="phasing-districts">${distPills}</div>
        ${chips}
      </article>`;
    }).join("");

    el.innerHTML = `<div class="ext-kpis phasing-kpis">${kpis.join("")}</div>
      ${odBanner}${userBanner}
      <div class="phasing-chart-box">
        <h5>${esc(t("phasing.gantt.title"))}</h5>
        <div class="ext-chart phasing-gantt" data-slot="gantt" role="img" aria-label="${esc(t("phasing.gantt.title"))}"></div>
      </div>
      <div class="phasing-phases">${phaseCards}</div>`;

    drawGantt(p);
  }

  function drawGantt(p) {
    const el = slot("plan") && slot("plan").querySelector('[data-slot="gantt"]');
    if (!el) return;
    const rows = [...p.phases].reverse();
    let cumPrev = 0;
    const offsets = [];
    const durations = [];
    const startByPhase = new Map();
    for (const ph of p.phases) {
      startByPhase.set(ph.phase, cumPrev);
      cumPrev += (ph.phase_cost || 0);
    }
    for (const ph of rows) {
      offsets.push(startByPhase.get(ph.phase) || 0);
      durations.push({
        value: ph.phase_cost || 0,
        phase: ph,
        itemStyle: {
          color: ph.color,
          borderRadius: [0, 4, 4, 0],
          borderColor: ph.overrun ? "#c96e52" : "transparent",
          borderWidth: ph.overrun ? 2.5 : 0,
        },
      });
    }

    ext.chart(el, th => ({
      grid: { left: 74, right: 20, top: 14, bottom: 32 },
      tooltip: {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        confine: true,
        formatter: params => {
          const dItem = params.find(x => x.seriesIndex === 1);
          const ph = dItem && dItem.data && dItem.data.phase;
          if (!ph) return "";
          const st = startByPhase.get(ph.phase) || 0;
          const lines = [
            `<b>${esc(phaseLabel(ph))}</b> (${esc(n0(ph.n_candidates))})`,
            `${esc(t("phasing.gantt.start"))}: ${esc(n1(st))}`,
            `${esc(t("phasing.gantt.phase_cost"))}: ${ph.phase_cost !== null ? esc(n1(ph.phase_cost)) : esc(t("ext.no_data"))}`,
            `${esc(t("phasing.gantt.target"))}: ${ph.target_budget !== null ? esc(n1(ph.target_budget)) : esc(t("ext.no_data"))}`,
          ];
          if (ph.overrun) lines.push(`<span style="color:#c96e52"><b>${esc(t("phasing.gantt.overrun"))}</b></span>`);
          return lines.join("<br>");
        },
      },
      xAxis: {
        type: "value",
        name: t("phasing.gantt.x"),
        nameLocation: "middle",
        nameGap: 20,
        nameTextStyle: { color: th.muted, fontSize: 10.5 },
        axisLabel: { color: th.muted, fontSize: 10.5, formatter: v => n0(v) },
        splitLine: { lineStyle: { color: th.grid } },
      },
      yAxis: {
        type: "category",
        data: rows.map(ph => phaseLabel(ph)),
        axisLabel: { color: th.text, fontSize: 11 },
        axisLine: { lineStyle: { color: th.grid } },
      },
      series: [
        {
          name: "offset",
          type: "bar",
          stack: "gantt",
          silent: true,
          itemStyle: { borderColor: "transparent", color: "transparent" },
          emphasis: { itemStyle: { borderColor: "transparent", color: "transparent" } },
          data: offsets,
        },
        {
          name: t("phasing.gantt.phase_cost"),
          type: "bar",
          stack: "gantt",
          barMaxWidth: 24,
          label: {
            show: true,
            position: "inside",
            color: "#fff",
            fontSize: 10.5,
            formatter: pr => {
              const ph = pr.data && pr.data.phase;
              return ph ? `${ph.n_candidates}${ph.overrun ? " !" : ""}` : "";
            },
          },
          data: durations,
        },
      ],
    }));
  }

  function renderMapTab() {
    const el = slot("map");
    if (!el) return;
    if (!S.plan) {
      el.innerHTML = `<p class="ext-note">${esc(S.planError ? t("phasing.err", { msg: S.planError }) : t("phasing.pick_hint"))}</p>`;
      return;
    }
    const p = S.plan;
    const thr = p.access_threshold_s || 600;
    const stepPills = p.phases.map(ph => `
      <button type="button" class="ext-btn phasing-step-btn" data-act="map-step" data-step="${ph.phase}" aria-pressed="${S.mapStep === ph.phase}">${esc(phaseLabel(ph))}</button>
    `).join("") + `<button type="button" class="ext-btn phasing-step-btn" data-act="map-step" data-step="all" aria-pressed="${S.mapStep === null}">${esc(t("phasing.map.all"))}</button>`;

    const legendItems = p.phases.map(ph => {
      const dim = S.mapStep !== null && ph.phase > S.mapStep;
      return `<span class="phasing-leg-item${dim ? " dim" : ""}"><span class="phasing-swatch" style="background:${esc(ph.color)}"></span>${esc(phaseLabel(ph))}${ph.overrun ? " (!)" : ""}</span>`;
    }).join("") + (p.n_overrun_phases > 0
      ? `<span class="phasing-leg-item"><span class="phasing-swatch" style="background:transparent;border:2px solid #c96e52"></span>${esc(t("phasing.map.overrun_leg"))}</span>`
      : "");

    let readout = t("phasing.map.all_readout", { np: p.n_phases, nc: p.n_candidates });
    if (S.mapStep !== null) {
      const cur = p.phases.find(ph => ph.phase === S.mapStep);
      if (cur) {
        const cumCands = p.phases.filter(x => x.phase <= cur.phase).reduce((a, x) => a + x.n_candidates, 0);
        const band = (cur.cumulative_totals || []).find(x => x.threshold_s === thr);
        readout = t("phasing.map.step_readout", {
          label: phaseLabel(cur),
          nc: n0(cumCands),
          cost: cur.cumulative_cost !== null ? n1(cur.cumulative_cost) : t("ext.no_data"),
          m: thr / 60,
          pop: band && band.pop_new !== null ? n0(band.pop_new) : t("ext.no_data"),
        });
      }
    }

    el.innerHTML = `<div class="phasing-playbar">
        <button type="button" class="ext-btn primary" data-act="play">${esc(t(S.playing ? "phasing.map.pause" : "phasing.map.play"))}</button>
        <button type="button" class="ext-btn" data-act="play-reset">${esc(t("phasing.map.reset"))}</button>
        <div class="phasing-step-pills" role="group" aria-label="${esc(t("phasing.n_phases"))}">${stepPills}</div>
      </div>
      <div class="phasing-readout" role="status">${esc(readout)}</div>
      <div class="phasing-map-legend"><b style="flex-basis:100%">${esc(t("phasing.map.legend_title"))}</b>${legendItems}</div>`;
  }

  function renderCurveTab() {
    const el = slot("curve");
    if (!el) return;
    if (!S.plan) {
      el.innerHTML = `<p class="ext-note">${esc(S.planError ? t("phasing.err", { msg: S.planError }) : t("phasing.pick_hint"))}</p>`;
      return;
    }
    const thrBtns = [300, 600, 900].map(s => `
      <button type="button" data-act="curve-thr" data-thr="${s}" aria-pressed="${S.curveThr === s}">${esc(t("phasing.min_chip", { m: s / 60 }))}</button>
    `).join("");

    const cmpBtnLabel = S.compareBusy ? t("phasing.curve.comparing") : t("phasing.curve.compare_btn");
    const cmpErr = S.compareError ? `<p class="phasing-err" role="alert">${esc(t("phasing.err", { msg: S.compareError }))}</p>` : "";
    const cmpNote = S.compare && !S.compare.custom_order_provided
      ? `<p class="ext-note">${esc(t("phasing.cmp.custom_fallback"))}</p>`
      : "";

    let cmpTable = "";
    if (S.compare && S.compare.curves) {
      const m = S.curveThr / 60;
      const key = S.curveWeighted ? `wpop_new_${S.curveThr}` : `pop_new_${S.curveThr}`;
      const rows = (S.compare.rule_order || RULES).map(rk => {
        const c = S.compare.curves[rk];
        if (!c) return "";
        const p1 = c.points[0] || {};
        const pEnd = c.points[c.points.length - 1] || {};
        return `<tr>
          <th scope="row"><span class="phasing-swatch" style="background:${RULE_COLORS[rk]};margin-right:6px;vertical-align:-1px"></span>${esc(ruleLabel(rk))}</th>
          <td class="num">${esc(n0(c.n_phases))}</td>
          <td class="num">${esc(n0(c.n_overrun_phases))}</td>
          <td class="num">${val(p1.phase_cost, n1)}</td>
          <td class="num">${val(p1[key], n0)}</td>
          <td class="num">${val(pEnd[key], n0)}</td>
        </tr>`;
      }).join("");
      cmpTable = `<div class="ext-table-wrap"><table class="ext-table phasing-cmp-table">
        <thead><tr>
          <th scope="col">${esc(t("phasing.cmp.rule"))}</th>
          <th scope="col">${esc(t("phasing.cmp.phases"))}</th>
          <th scope="col">${esc(t("phasing.cmp.overrun"))}</th>
          <th scope="col">${esc(t("phasing.cmp.p1_cost"))}</th>
          <th scope="col">${esc(t("phasing.cmp.p1_gain", { m }))}</th>
          <th scope="col">${esc(t("phasing.cmp.final_gain", { m }))}</th>
        </tr></thead><tbody>${rows}</tbody></table></div>`;
    }

    el.innerHTML = `<div class="phasing-curve-bar">
        <div class="ext-row">
          <div class="phasing-seg" role="group" aria-label="${esc(t("phasing.curve.thr"))}">${thrBtns}</div>
          <div class="phasing-seg" role="group" aria-label="${esc(t("phasing.curve.metric"))}">
            <button type="button" data-act="curve-metric" data-w="0" aria-pressed="${!S.curveWeighted}">${esc(t("phasing.curve.pop"))}</button>
            <button type="button" data-act="curve-metric" data-w="1" aria-pressed="${S.curveWeighted}">${esc(t("phasing.curve.wpop"))}</button>
          </div>
        </div>
        <button type="button" class="ext-btn" data-act="compare-rules" ${S.compareBusy ? "disabled" : ""}>${esc(cmpBtnLabel)}</button>
      </div>
      <div class="phasing-chart-box">
        <h5>${esc(t("phasing.curve.title"))}</h5>
        <div class="ext-chart phasing-curve" data-slot="curve-chart" role="img" aria-label="${esc(t("phasing.curve.title"))}"></div>
      </div>
      <p class="ext-note">${esc(t("phasing.od_note"))}</p>
      ${cmpErr}${cmpNote}${cmpTable}`;

    drawCurveChart();
  }

  function drawCurveChart() {
    const el = slot("curve") && slot("curve").querySelector('[data-slot="curve-chart"]');
    if (!el || !S.plan) return;
    const thr = S.curveThr;
    const field = S.curveWeighted ? "wpop_new" : "pop_new";
    const series = [];

    if (S.compare && S.compare.curves) {
      const key = `${field}_${thr}`;
      for (const rk of (S.compare.rule_order || RULES)) {
        const c = S.compare.curves[rk];
        if (!c) continue;
        const pts = [[0, 0, t("phasing.curve.start"), 0]];
        for (const pt of c.points) {
          pts.push([pt.cumulative_cost ?? 0, pt[key] ?? 0, ext.lang() === "en" ? pt.label_en : pt.label_tr, pt.cumulative_candidates]);
        }
        series.push({
          name: ruleLabel(rk),
          type: "line",
          smooth: false,
          symbolSize: rk === S.rule ? 8 : 6,
          lineStyle: { width: rk === S.rule ? 3 : 2, color: RULE_COLORS[rk] },
          itemStyle: { color: RULE_COLORS[rk] },
          data: pts,
        });
      }
    } else {
      const pts = [[0, 0, t("phasing.curve.start"), 0]];
      let cumN = 0;
      for (const ph of S.plan.phases) {
        cumN += ph.n_candidates;
        const band = (ph.cumulative_totals || []).find(x => x.threshold_s === thr);
        pts.push([ph.cumulative_cost ?? 0, band ? (band[field] ?? 0) : 0, phaseLabel(ph), cumN]);
      }
      series.push({
        name: ruleLabel(S.plan.rule),
        type: "line",
        smooth: false,
        symbolSize: 8,
        lineStyle: { width: 3, color: RULE_COLORS[S.plan.rule] || "#1f9b8e" },
        itemStyle: { color: RULE_COLORS[S.plan.rule] || "#1f9b8e" },
        areaStyle: { opacity: 0.10, color: RULE_COLORS[S.plan.rule] || "#1f9b8e" },
        data: pts,
      });
    }

    ext.chart(el, th => ({
      grid: { left: 62, right: 16, top: 34, bottom: 38 },
      legend: { top: 0, type: "scroll", textStyle: { color: th.muted, fontSize: 11 } },
      tooltip: {
        trigger: "item",
        confine: true,
        formatter: pr => {
          const [cost, pop, lbl, nc] = pr.data || [];
          return `<b>${esc(pr.seriesName)}</b><br>${esc(lbl || "")} (${esc(t("phasing.n_cand", { n: n0(nc) }))})<br>${esc(t("phasing.curve.x"))}: ${esc(n1(cost))}<br>${esc(t("phasing.curve.y", { m: thr / 60 }))}: ${esc(n0(pop))}`;
        },
      },
      xAxis: {
        type: "value",
        name: t("phasing.curve.x"),
        nameLocation: "middle",
        nameGap: 24,
        nameTextStyle: { color: th.muted, fontSize: 10.5 },
        axisLabel: { color: th.muted, fontSize: 10.5, formatter: v => n0(v) },
        splitLine: { lineStyle: { color: th.grid } },
      },
      yAxis: {
        type: "value",
        name: t("phasing.curve.y", { m: thr / 60 }),
        nameTextStyle: { color: th.muted, fontSize: 10.5 },
        axisLabel: { color: th.muted, fontSize: 10.5, formatter: v => n0(v) },
        splitLine: { lineStyle: { color: th.grid } },
      },
      series,
    }));
  }

  /* ---------------- events ---------------- */
  function bind() {
    if (bound || !panelApi) return;
    bound = true;
    const root = panelApi.body;

    root.addEventListener("click", ev => {
      const el = ev.target.closest("[data-act]");
      if (!el || !root.contains(el)) return;
      const act = el.dataset.act;
      if (act === "tab") {
        S.tab = el.dataset.tab;
        render();
        return;
      }
      if (act === "compute") { runPlan(); return; }
      if (act === "csv") { downloadCsv(); return; }
      if (act === "compare-rules") { runCompareRules(); return; }
      if (act === "user-reset") { syncContractOrderFromFront(); runPlan(); return; }
      if (act === "move-up" || act === "move-down") {
        const idx = parseInt(el.dataset.idx, 10);
        const target = act === "move-up" ? idx - 1 : idx + 1;
        if (Number.isInteger(idx) && target >= 0 && target < S.customOrder.length) {
          const tmp = S.customOrder[idx];
          S.customOrder[idx] = S.customOrder[target];
          S.customOrder[target] = tmp;
          runPlan();
        }
        return;
      }
      if (act === "focus-cand") {
        const cid = el.dataset.id;
        S.focusId = cid;
        drawFocus();
        const feat = S.plan && S.plan.geojson && (S.plan.geojson.features || []).find(f => f.properties && f.properties.candidate_id === cid);
        if (feat) ext.fitGeoJSON({ type: "FeatureCollection", features: [feat] }, 140);
        return;
      }
      if (act === "play") { togglePlay(); return; }
      if (act === "play-reset") {
        stopPlay();
        S.mapStep = 1;
        drawMap(false);
        renderMapTab();
        return;
      }
      if (act === "map-step") {
        stopPlay();
        S.mapStep = el.dataset.step === "all" ? null : parseInt(el.dataset.step, 10);
        drawMap(false);
        renderMapTab();
        return;
      }
      if (act === "curve-thr") {
        S.curveThr = parseInt(el.dataset.thr, 10);
        renderCurveTab();
        return;
      }
      if (act === "curve-metric") {
        S.curveWeighted = el.dataset.w === "1";
        renderCurveTab();
        return;
      }
    });

    root.addEventListener("change", ev => {
      const el = ev.target;
      const b = el.dataset && el.dataset.bind;
      if (!b) return;
      if (b === "run") {
        S.runId = el.value;
        S.solId = "";
        loadFront(null);
        return;
      }
      if (b === "sol") {
        S.solId = el.value;
        syncContractOrderFromFront();
        runPlan();
        return;
      }
      if (b === "rule") {
        S.rule = el.value;
        if (S.rule === "kullanici" && S.plan && Array.isArray(S.plan.ordered_candidate_ids)) {
          S.customOrder = [...S.plan.ordered_candidate_ids];
        }
        runPlan();
        return;
      }
      if (b === "nPhases") {
        S.nPhases = parseInt(el.value, 10);
        S.shares = defaultSharesFor(S.nPhases);
        render();
        if (!S.useCustomShares) runPlan();
        return;
      }
      if (b === "useCustomShares") {
        S.useCustomShares = el.checked;
        if (S.useCustomShares && S.shares.length !== S.nPhases) {
          S.shares = defaultSharesFor(S.nPhases);
        }
        render();
        if (!S.useCustomShares) runPlan();
        return;
      }
    });

    root.addEventListener("input", ev => {
      const el = ev.target;
      if (el.dataset && el.dataset.shareIdx !== undefined) {
        const i = parseInt(el.dataset.shareIdx, 10);
        if (Number.isInteger(i) && i >= 0 && i < S.shares.length) {
          S.shares[i] = el.value;
          const ps = parsedShares();
          const sumEl = root.querySelector('[data-slot="shares-sum"]');
          if (sumEl) {
            sumEl.className = ps && ps.valid ? "phasing-sum-ok" : "phasing-sum-bad";
            sumEl.textContent = ps && Number.isFinite(ps.sum) ? t("phasing.shares_sum", { s: ps.sum.toFixed(2) }) : t("phasing.shares_bad");
          }
        }
      }
    });

    root.addEventListener("keydown", ev => {
      const tab = ev.target.closest && ev.target.closest("[role='tab']");
      if (tab && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) {
        const order = ["plan", "map", "curve"];
        const i = order.indexOf(S.tab);
        S.tab = order[(i + (ev.key === "ArrowRight" ? 1 : order.length - 1)) % order.length];
        render();
        const nt = root.querySelector(`#phasing-tab-${S.tab}`);
        nt && nt.focus();
      }
    });
  }

  ext.on("portfolio", d => {
    if (!d) return;
    const rid = d.run_id ? String(d.run_id) : "";
    const sid = d.solution_id ? String(d.solution_id) : "";
    if (!rid && !sid) return;
    if (rid && rid !== S.runId) {
      S.runId = rid;
      S.solId = sid;
      S.front = null;
      S.frontFor = "";
      S.plan = null;
      S.compare = null;
      if (S.ready && isOpen()) {
        render();
        loadFront(sid || null);
      }
    } else if (sid && sid !== S.solId) {
      S.solId = sid;
      syncContractOrderFromFront();
      S.plan = null;
      S.compare = null;
      if (S.ready && isOpen()) {
        render();
        runPlan();
      }
    }
  });

  ext.on("lang", () => { if (panelApi) render(); });
  ext.on("theme", () => { if (isOpen()) { ext.removeByPrefix("ext-phasing-poly-line"); drawMap(false); } });
  ext.on("panel-close", id => { if (id === "phasing") clearMap(); });
  ext.on("panel-open", id => { if (id === "phasing" && S.ready && S.plan) drawMap(false); });

  function open() {
    panelApi = ext.panel("phasing", { titleKey: "phasing.title", wide: true, icon: "◷" });
    panelApi.el.classList.add("phasing-panel");
    bind();
    panelApi.show();
    if (!S.ready) {
      warmUp();
    } else {
      render();
      if (S.runId && S.frontFor !== S.runId) loadFront(S.solId || null);
      else if (S.plan) drawMap(false);
    }
  }

  ext.register({
    id: "phasing",
    icon: "◷",
    titleKey: "phasing.title",
    subtitleKey: "phasing.subtitle",
    keywords: ["etap", "etaplama", "phasing", "zamanlama", "bütçe", "schedule", "gantt"],
    open,
  });
})();
