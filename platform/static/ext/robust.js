/* PARETİZ ext module: robust — Sağlamlık Atlası / Robustness Atlas.
 *
 * Read-only inspection of published assembled contracts and sensitivity runs:
 * (1) Map of candidate robustness classes (kararli / kosullu / nadir) sized by
 *     base selection share, with click -> scenario bar profile and fly-to;
 * (2) Top-N (20/50/100) × scenario selection-share heatmap;
 * (3) Gündelik ↔ Afet dual-role cross-evaluation scatter & shared-front list;
 * (4) Threshold slider, mode switch, CSV & GeoJSON download, and portfolio
 *     event highlighting.
 *
 * Backend: /api/v1/ext/robust/* (api/extensions/robust.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/robust";

  const CLASS_COLORS = {
    kararli: "#1f9b8e",
    kosullu: "#cf9836",
    nadir: "#7a8b99"
  };

  ext.strings({
    tr: {
      "robust.title": "Sağlamlık Atlası",
      "robust.subtitle": "Senaryo duyarlılığı, seçim payı matrisi ve ikili rol",
      "robust.prov_badge": "Yayımlanmış koşulardan okunur · yeni hesap yok",
      "robust.mode": "Çalışma kipi",
      "robust.mode.gundelik": "Gündelik (N0)",
      "robust.mode.afet": "Afet (N1)",
      "robust.threshold": "Seçim payı eşiği",
      "robust.tab.map": "Harita",
      "robust.tab.matrix": "Matris",
      "robust.tab.dual": "İkili rol",
      "robust.dl.csv": "CSV indir",
      "robust.dl.geojson": "GeoJSON indir",
      "robust.kpi.total": "Havuzdaki aday",
      "robust.kpi.kararli": "Kararlı",
      "robust.kpi.kosullu": "Koşullu",
      "robust.kpi.nadir": "Nadir",
      "robust.kpi.core": "Temel çekirdek",
      "robust.kpi.noise": "Seed gürültü tabanı",
      "robust.kpi.noise_sub": "medyan Jaccard",
      "robust.cls.kararli": "Kararlı",
      "robust.cls.kosullu": "Koşullu",
      "robust.cls.nadir": "Nadir",
      "robust.cls.all": "Tümü",
      "robust.map.intro": "Her nokta seçili kipteki adaydır; renk tüm duyarlılık senaryolarındaki eşik sağlamlığını, boyut temel cephedeki seçim payını gösterir. Bir adaya tıklayarak senaryo profilini açın.",
      "robust.map.leg_kararli": "Kararlı (tüm senaryolarda ≥ eşik)",
      "robust.map.leg_kosullu": "Koşullu (en az bir senaryoda ≥ eşik)",
      "robust.map.leg_nadir": "Nadir (hiçbir senaryoda eşiğe ulaşmaz)",
      "robust.map.leg_size": "Daire boyutu: temel cephe seçim payı",
      "robust.map.leg_port": "Seçili portföy vurgusu",
      "robust.port.active": "Portföy vurgusu: {n} aday haritada işaretli",
      "robust.port.clear": "Vurguyu kaldır",
      "robust.filter.class": "Sınıf",
      "robust.filter.search": "Ara (kimlik, ilçe)",
      "robust.col.id": "Aday",
      "robust.col.place": "İlçe",
      "robust.col.class": "Sınıf",
      "robust.col.base": "Temel",
      "robust.col.mean": "Ort.",
      "robust.list.shown": "{m} / {n} aday gösteriliyor",
      "robust.profile.empty": "Haritadan veya listeden bir aday seçerek senaryolar arası seçim payı profilini inceleyin.",
      "robust.profile.fly": "Haritada odakla",
      "robust.profile.kind": "Tür",
      "robust.profile.district": "İlçe",
      "robust.profile.base": "Temel cephe payı",
      "robust.profile.seed": "Seed payı",
      "robust.profile.mean": "Senaryo ortalaması",
      "robust.profile.other": "Diğer kip temel payı",
      "robust.profile.core": "Temel çekirdekte",
      "robust.profile.yes": "Evet",
      "robust.profile.no": "Hayır",
      "robust.profile.chart": "Senaryolara göre seçim payı (%)",
      "robust.profile.thr_line": "Eşik",
      "robust.matrix.intro": "Ortalama seçim payına göre en yüksek N adayın senaryo bazındaki seçim payları (%). Senaryo havuzunda bulunmayan adaylar boş (Veri yok) gösterilir.",
      "robust.matrix.topn": "Gösterilecek aday sayısı",
      "robust.matrix.top_opt": "İlk {n} aday",
      "robust.matrix.share": "Seçim payı",
      "robust.dual.intro": "Gündelik cephesi çözümlerinin afet rejiminde, afet cephesi çözümlerinin gündelik rejimde çapraz değerlendirmesi ve her iki kipte seçilen adaylar.",
      "robust.dual.obj": "Amaç ekseni",
      "robust.dual.obj_U": "U · Açık kırılgan talep",
      "robust.dual.obj_C": "C · Ortalama ağ maliyeti (sn)",
      "robust.dual.obj_R": "R · CVaR₉₀ kuyruk riski (sn)",
      "robust.dual.obj_Q": "Q · Bağıl maliyet vekili",
      "robust.dual.ax_g": "Gündelik rejimi değeri",
      "robust.dual.ax_a": "Afet rejimi değeri",
      "robust.dual.ser_g": "Gündelik cephesi (afette değerlendirilen)",
      "robust.dual.ser_a": "Afet cephesi (gündelikte değerlendirilen)",
      "robust.dual.k_both": "İki kipte seçilen aday",
      "robust.dual.k_ge50": "İkisinde de ≥ %50",
      "robust.dual.k_g": "Gündelik cephesi adayı",
      "robust.dual.k_a": "Afet cephesi adayı",
      "robust.dual.list_title": "Her iki kipte seçilen adaylar ({n})",
      "robust.dual.search": "İkili rol adaylarında ara",
      "robust.dual.col_g": "Gündelik",
      "robust.dual.col_a": "Afet",
      "robust.dual.col_min": "Alt sınır",
      "robust.dual.within_budget": "Diğer bütçe içinde",
      "robust.dual.dropped": "Diğer havuz dışı aday",
      "robust.kind.create": "Oluştur",
      "robust.kind.upgrade": "İyileştir",
      "robust.kind.unknown": "Diğer",
      "robust.loading": "Yayımlanmış koşular okunuyor…",
      "robust.unavailable": "Yayımlanmış sağlamlık verisi kullanılamıyor: {msg}",
      "robust.err": "Hata: {msg}"
    },
    en: {
      "robust.title": "Robustness Atlas",
      "robust.subtitle": "Sensitivity across scenarios, selection matrix and dual role",
      "robust.prov_badge": "Read from published runs · no new computation",
      "robust.mode": "Access mode",
      "robust.mode.gundelik": "Everyday (N0)",
      "robust.mode.afet": "Emergency (N1)",
      "robust.threshold": "Selection share threshold",
      "robust.tab.map": "Map",
      "robust.tab.matrix": "Matrix",
      "robust.tab.dual": "Dual role",
      "robust.dl.csv": "Download CSV",
      "robust.dl.geojson": "Download GeoJSON",
      "robust.kpi.total": "Pool candidates",
      "robust.kpi.kararli": "Robust",
      "robust.kpi.kosullu": "Conditional",
      "robust.kpi.nadir": "Rare",
      "robust.kpi.core": "Base core",
      "robust.kpi.noise": "Seed noise floor",
      "robust.kpi.noise_sub": "median Jaccard",
      "robust.cls.kararli": "Robust",
      "robust.cls.kosullu": "Conditional",
      "robust.cls.nadir": "Rare",
      "robust.cls.all": "All",
      "robust.map.intro": "Each point is a candidate in the active mode; colour shows threshold persistence across sensitivity scenarios and size shows base front share. Click a candidate to open its scenario profile.",
      "robust.map.leg_kararli": "Robust (≥ threshold in all scenarios)",
      "robust.map.leg_kosullu": "Conditional (≥ threshold in at least one)",
      "robust.map.leg_nadir": "Rare (below threshold everywhere)",
      "robust.map.leg_size": "Circle size: base front selection share",
      "robust.map.leg_port": "Highlighted portfolio",
      "robust.port.active": "Portfolio highlight: {n} candidates marked on map",
      "robust.port.clear": "Clear highlight",
      "robust.filter.class": "Class",
      "robust.filter.search": "Search (id, district)",
      "robust.col.id": "Candidate",
      "robust.col.place": "District",
      "robust.col.class": "Class",
      "robust.col.base": "Base",
      "robust.col.mean": "Mean",
      "robust.list.shown": "Showing {m} / {n} candidates",
      "robust.profile.empty": "Select a candidate on the map or table to inspect its scenario selection-share profile.",
      "robust.profile.fly": "Fly to site",
      "robust.profile.kind": "Type",
      "robust.profile.district": "District",
      "robust.profile.base": "Base front share",
      "robust.profile.seed": "Seed share",
      "robust.profile.mean": "Mean across scenarios",
      "robust.profile.other": "Other mode base share",
      "robust.profile.core": "In base core",
      "robust.profile.yes": "Yes",
      "robust.profile.no": "No",
      "robust.profile.chart": "Selection share by scenario (%)",
      "robust.profile.thr_line": "Threshold",
      "robust.matrix.intro": "Selection shares (%) of the top N candidates by mean share across sensitivity scenarios. Candidates absent from a scenario pool remain blank (No data).",
      "robust.matrix.topn": "Top candidates",
      "robust.matrix.top_opt": "Top {n}",
      "robust.matrix.share": "Selection share",
      "robust.dual.intro": "Cross-regime evaluation of everyday front solutions under emergency conditions and vice versa, plus candidates selected in both modes.",
      "robust.dual.obj": "Objective axis",
      "robust.dual.obj_U": "U · Unserved weighted demand",
      "robust.dual.obj_C": "C · Mean network cost (s)",
      "robust.dual.obj_R": "R · CVaR₉₀ tail risk (s)",
      "robust.dual.obj_Q": "Q · Relative cost proxy",
      "robust.dual.ax_g": "Everyday regime value",
      "robust.dual.ax_a": "Emergency regime value",
      "robust.dual.ser_g": "Everyday front (evaluated in emergency)",
      "robust.dual.ser_a": "Emergency front (evaluated in everyday)",
      "robust.dual.k_both": "Selected in both modes",
      "robust.dual.k_ge50": "Both ≥ 50%",
      "robust.dual.k_g": "Everyday front sites",
      "robust.dual.k_a": "Emergency front sites",
      "robust.dual.list_title": "Candidates selected in both modes ({n})",
      "robust.dual.search": "Search dual-role candidates",
      "robust.dual.col_g": "Everyday",
      "robust.dual.col_a": "Emergency",
      "robust.dual.col_min": "Min share",
      "robust.dual.within_budget": "Within other budget",
      "robust.dual.dropped": "Not in other pool",
      "robust.kind.create": "Create",
      "robust.kind.upgrade": "Upgrade",
      "robust.kind.unknown": "Other",
      "robust.loading": "Reading published runs…",
      "robust.unavailable": "Published robustness data unavailable: {msg}",
      "robust.err": "Error: {msg}"
    }
  });

  const S = {
    tab: "map",
    mode: "gundelik",
    threshold: 0.5,
    topN: 20,
    dualObj: "U",
    classFilter: "all",
    search: "",
    dualSearch: "",
    matrix: null,
    matrixErr: null,
    loadingMatrix: false,
    candId: null,
    candProfile: null,
    candErr: null,
    loadingCand: false,
    dual: null,
    dualErr: null,
    loadingDual: false,
    portfolioIds: [],
    portfolioMeta: null
  };

  let panelApi = null;
  let bound = false;
  let mapBound = false;
  let thrTimer = null;
  let matrixSeq = 0;
  let candSeq = 0;

  /* ---------------- formatting helpers ---------------- */
  const n0 = v => ext.fmt(v, 0);
  const n2 = v => ext.fmt(v, 2);
  const pct = v => (v === null || v === undefined || !Number.isFinite(+v)) ? null : `${ext.fmt(v * 100, 1)}%`;
  const nd = () => `<span class="robust-nd">${esc(t("ext.no_data"))}</span>`;
  const pctHtml = v => { const s = pct(v); return s === null ? nd() : esc(s); };
  const opt = (val, label, sel) => `<option value="${esc(val)}"${sel ? " selected" : ""}>${esc(label)}</option>`;
  const scenLabel = s => ext.lang() === "en" ? (s.label_en || s.key) : (s.label_tr || s.key);
  const kindLabel = k => t(`robust.kind.${k || "unknown"}`, { fallback: k || "" });
  const classLabel = c => t(`robust.cls.${c}`, { fallback: c || "" });
  const isOpen = () => panelApi && !panelApi.el.hidden;
  const slot = name => panelApi && panelApi.body.querySelector(`[data-slot="${name}"]`);

  /* ---------------- API loading ---------------- */
  async function loadMatrix() {
    const seq = ++matrixSeq;
    S.loadingMatrix = true;
    S.matrixErr = null;
    panelApi && panelApi.busy(true);
    try {
      const data = await ext.api(`${API}/matrix?mode=${encodeURIComponent(S.mode)}&threshold=${encodeURIComponent(S.threshold.toFixed(2))}`);
      if (seq !== matrixSeq) return;
      S.matrix = data;
      panelApi && panelApi.setProvenance(data.provenance);
    } catch (e) {
      if (seq === matrixSeq) S.matrixErr = e.message;
    } finally {
      if (seq === matrixSeq) {
        S.loadingMatrix = false;
        panelApi && panelApi.busy(false);
        render();
        drawMap();
        if (S.candId) loadCandidate(S.candId, { fly: false });
      }
    }
  }

  async function loadCandidate(id, { fly = true } = {}) {
    if (!id) return;
    S.candId = id;
    S.loadingCand = true;
    S.candErr = null;
    const seq = ++candSeq;
    renderProfile();
    highlightMapSelection();
    try {
      const data = await ext.api(`${API}/candidate/${encodeURIComponent(id)}?mode=${encodeURIComponent(S.mode)}&threshold=${encodeURIComponent(S.threshold.toFixed(2))}`);
      if (seq !== candSeq) return;
      S.candProfile = data;
      if (fly) flyToCandidate(data);
    } catch (e) {
      if (seq === candSeq) {
        S.candProfile = null;
        S.candErr = e.message;
      }
    } finally {
      if (seq === candSeq) {
        S.loadingCand = false;
        renderProfile();
        highlightMapSelection();
      }
    }
  }

  async function loadDualRole() {
    if (S.dual || S.loadingDual) return;
    S.loadingDual = true;
    S.dualErr = null;
    renderDual();
    try {
      S.dual = await ext.api(`${API}/dual-role`);
    } catch (e) {
      S.dualErr = e.message;
    } finally {
      S.loadingDual = false;
      renderDual();
    }
  }

  function scheduleMatrix() {
    clearTimeout(thrTimer);
    thrTimer = setTimeout(loadMatrix, 160);
  }

  /* ---------------- MapLibre layers ---------------- */
  function pointsFC(rows) {
    return {
      type: "FeatureCollection",
      features: (rows || [])
        .filter(r => Number.isFinite(r.lon) && Number.isFinite(r.lat))
        .map(r => ({
          type: "Feature",
          geometry: { type: "Point", coordinates: [r.lon, r.lat] },
          properties: {
            candidate_id: r.candidate_id,
            class: r.class,
            base_share: r.base_share,
            mean_share: r.mean_share,
            district: r.district || ""
          }
        }))
    };
  }

  function bindMapHandlers(m) {
    if (mapBound) return;
    mapBound = true;
    m.on("click", "ext-robust-pts", ev => {
      if (ext.isDrawing()) return;
      const f = ev.features && ev.features[0];
      if (f && f.properties && f.properties.candidate_id) {
        selectCandidate(String(f.properties.candidate_id), { fly: true, switchTab: false });
      }
    });
    m.on("mouseenter", "ext-robust-pts", () => {
      if (!ext.isDrawing()) m.getCanvas().style.cursor = "pointer";
    });
    m.on("mouseleave", "ext-robust-pts", () => {
      if (!ext.isDrawing()) m.getCanvas().style.cursor = "";
    });
  }

  function ensureMapLayers() {
    const m = ext.getMap();
    if (!m) return false;
    const empty = { type: "FeatureCollection", features: [] };
    ["ext-robust-pts", "ext-robust-port", "ext-robust-sel"].forEach(src => {
      if (!m.getSource(src)) ext.setGeoJSON(src, empty);
    });
    const stroke = ext.isDark() ? "#1b1815" : "#ffffff";
    ext.addLayerOnce({
      id: "ext-robust-pts",
      type: "circle",
      source: "ext-robust-pts",
      paint: {
        "circle-radius": [
          "interpolate", ["linear"], ["coalesce", ["get", "base_share"], 0],
          0, 3.2,
          0.25, 5.5,
          0.5, 8.2,
          1.0, 12.5
        ],
        "circle-color": [
          "match", ["get", "class"],
          "kararli", CLASS_COLORS.kararli,
          "kosullu", CLASS_COLORS.kosullu,
          CLASS_COLORS.nadir
        ],
        "circle-opacity": ["case", ["==", ["get", "base_share"], null], 0.45, 0.88],
        "circle-stroke-color": stroke,
        "circle-stroke-width": 0.9
      }
    });
    ext.addLayerOnce({
      id: "ext-robust-port",
      type: "circle",
      source: "ext-robust-port",
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 6.5, 14, 11],
        "circle-color": "rgba(0,0,0,0)",
        "circle-stroke-color": "#c96e52",
        "circle-stroke-width": 2.6
      }
    });
    ext.addLayerOnce({
      id: "ext-robust-sel",
      type: "circle",
      source: "ext-robust-sel",
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 8, 14, 13],
        "circle-color": "rgba(0,0,0,0)",
        "circle-stroke-color": ext.isDark() ? "#f1ebe2" : "#141210",
        "circle-stroke-width": 2.6
      }
    });
    bindMapHandlers(m);
    return true;
  }

  function drawMap() {
    ext.whenMap(() => {
      if (!isOpen() || !ensureMapLayers()) return;
      const rows = filteredMapRows();
      ext.setGeoJSON("ext-robust-pts", pointsFC(rows));
      drawPortfolioHighlight();
      highlightMapSelection();
    });
  }

  function drawPortfolioHighlight() {
    ext.whenMap(() => {
      if (!isOpen() || !ensureMapLayers()) return;
      if (!S.portfolioIds.length || !S.matrix) {
        ext.setGeoJSON("ext-robust-port", { type: "FeatureCollection", features: [] });
        return;
      }
      const wanted = new Set(S.portfolioIds);
      const rows = (S.matrix.candidates || []).filter(r => wanted.has(r.candidate_id));
      ext.setGeoJSON("ext-robust-port", pointsFC(rows));
    });
  }

  function highlightMapSelection() {
    ext.whenMap(() => {
      if (!isOpen() || !ensureMapLayers()) return;
      if (!S.candId) {
        ext.setGeoJSON("ext-robust-sel", { type: "FeatureCollection", features: [] });
        return;
      }
      const row = (S.candProfile && S.candProfile.candidate_id === S.candId)
        ? S.candProfile
        : (S.matrix && (S.matrix.candidates || []).find(r => r.candidate_id === S.candId));
      ext.setGeoJSON("ext-robust-sel", row && Number.isFinite(row.lon) && Number.isFinite(row.lat) ? pointsFC([row]) : { type: "FeatureCollection", features: [] });
    });
  }

  function flyToCandidate(row) {
    const m = ext.getMap();
    if (!m || !row || !Number.isFinite(row.lon) || !Number.isFinite(row.lat)) return;
    m.flyTo({ center: [row.lon, row.lat], zoom: Math.max(m.getZoom(), 13.8), duration: 550 });
  }

  function clearMap() {
    ext.removeByPrefix("ext-robust-");
  }

  function selectCandidate(id, { fly = true, switchTab = false } = {}) {
    if (switchTab && S.tab !== "map") {
      S.tab = "map";
      render();
    }
    loadCandidate(id, { fly });
    highlightTableRow();
  }

  function highlightTableRow() {
    const listEl = slot("map-list");
    if (!listEl) return;
    listEl.querySelectorAll("tr.sel").forEach(tr => tr.classList.remove("sel"));
    const match = [...listEl.querySelectorAll("tr[data-cid]")].find(tr => tr.dataset.cid === S.candId);
    if (match) match.classList.add("sel");
  }

  /* ---------------- filtering & exports ---------------- */
  function filteredMapRows() {
    const rows = (S.matrix && S.matrix.candidates) || [];
    const q = S.search.trim().toUpperCase();
    return rows.filter(r => {
      if (S.classFilter !== "all" && r.class !== S.classFilter) return false;
      if (q) {
        const hay = `${r.candidate_id} ${r.district || ""} ${ext.districtName(r.district || "")}`.toUpperCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  async function downloadCSV() {
    try {
      const url = `${API}/matrix.csv?mode=${encodeURIComponent(S.mode)}&threshold=${encodeURIComponent(S.threshold.toFixed(2))}`;
      const res = await fetch(url);
      if (!res.ok) throw new Error(res.statusText);
      const blob = await res.blob();
      ext.download(`paretiz_saglamlik_${S.mode}_e${Math.round(S.threshold * 100)}.csv`, blob, "text/csv;charset=utf-8");
    } catch (e) {
      ext.toast(t("robust.err", { msg: e.message }));
    }
  }

  function downloadGeoJSON() {
    if (!S.matrix) return;
    const rows = filteredMapRows().filter(r => Number.isFinite(r.lon) && Number.isFinite(r.lat));
    const features = rows.map(r => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [r.lon, r.lat] },
      properties: {
        candidate_id: r.candidate_id,
        kind: r.kind,
        district: r.district,
        unit_id: r.unit_id,
        class: r.class,
        base_share: r.base_share,
        seed_share: r.seed_share,
        mean_share: r.mean_share,
        n_present: r.n_present,
        n_above_threshold: r.n_above_threshold,
        in_base_core: r.in_base_core,
        ...(r.shares || {})
      }
    }));
    const fc = {
      type: "FeatureCollection",
      name: `robust_${S.mode}_t${Math.round(S.threshold * 100)}`,
      properties: {
        mode: S.mode,
        threshold: S.threshold,
        assembled_run_id: S.matrix.assembled_run_id,
        source_run_ids: S.matrix.source_run_ids,
        provenance_note: t("robust.prov_badge"),
        crs_note: "EPSG:4326 display copy; analysis CRS EPSG:5253"
      },
      features
    };
    ext.download(`paretiz_saglamlik_${S.mode}_e${Math.round(S.threshold * 100)}.geojson`, JSON.stringify(fc, null, 1), "application/geo+json");
  }

  /* ---------------- rendering ---------------- */
  function render() {
    if (!panelApi) return;
    const b = panelApi.body;
    const runIds = (S.matrix && S.matrix.source_run_ids) || [];
    const tabs = ["map", "matrix", "dual"].map(k =>
      `<button type="button" role="tab" id="robust-tab-${k}" aria-controls="robust-pane-${k}" aria-selected="${S.tab === k}" tabindex="${S.tab === k ? 0 : -1}" data-act="tab" data-tab="${k}">${esc(t(`robust.tab.${k}`))}</button>`
    ).join("");

    const kpis = S.matrix ? renderKpisHtml(S.matrix) : "";
    const errHtml = S.matrixErr ? `<p class="robust-err" role="alert">${esc(t("robust.unavailable", { msg: S.matrixErr }))}</p>` : "";
    const loadingHtml = (!S.matrix && S.loadingMatrix) ? `<p class="ext-note" role="status">${esc(t("robust.loading"))}</p>` : "";

    b.innerHTML = `<div class="robust-root">
      <div class="robust-prov-bar">
        <span class="robust-prov-badge" title="${esc(runIds.join(", "))}">${esc(t("robust.prov_badge"))}</span>
        ${S.matrix ? `<span class="robust-prov-runs">${esc(S.matrix.assembled_run_id || "")}</span>` : ""}
      </div>
      <div class="robust-controls">
        <div class="ext-field">
          <span>${esc(t("robust.mode"))}</span>
          <div class="robust-seg" role="group" aria-label="${esc(t("robust.mode"))}">
            <button type="button" data-act="mode" data-mode="gundelik" aria-pressed="${S.mode === "gundelik"}">${esc(t("robust.mode.gundelik"))}</button>
            <button type="button" data-act="mode" data-mode="afet" aria-pressed="${S.mode === "afet"}">${esc(t("robust.mode.afet"))}</button>
          </div>
        </div>
        <label class="ext-field">
          <span>${esc(t("robust.threshold"))}</span>
          <div class="robust-slider-row">
            <input type="range" min="0.05" max="0.95" step="0.05" value="${esc(S.threshold.toFixed(2))}" data-bind="threshold" aria-label="${esc(t("robust.threshold"))}">
            <span class="robust-slider-val" data-slot="thr-val">${esc(Math.round(S.threshold * 100))}%</span>
          </div>
        </label>
        <div class="robust-downloads">
          <button type="button" class="ext-btn" data-act="dl-csv" ${S.matrix ? "" : "disabled"}>${esc(t("robust.dl.csv"))}</button>
          <button type="button" class="ext-btn" data-act="dl-geojson" ${S.matrix ? "" : "disabled"}>${esc(t("robust.dl.geojson"))}</button>
        </div>
      </div>
      ${errHtml}${loadingHtml}${kpis}
      <div class="ext-tabs" role="tablist" aria-label="${esc(t("robust.title"))}">${tabs}</div>
      <div class="robust-pane" id="robust-pane-map" role="tabpanel" aria-labelledby="robust-tab-map" ${S.tab === "map" ? "" : "hidden"}></div>
      <div class="robust-pane" id="robust-pane-matrix" role="tabpanel" aria-labelledby="robust-tab-matrix" ${S.tab === "matrix" ? "" : "hidden"}></div>
      <div class="robust-pane" id="robust-pane-dual" role="tabpanel" aria-labelledby="robust-tab-dual" ${S.tab === "dual" ? "" : "hidden"}></div>
    </div>`;

    if (S.tab === "map") renderMapTab();
    if (S.tab === "matrix") renderMatrixTab();
    if (S.tab === "dual") {
      renderDual();
      if (!S.dual && !S.loadingDual) loadDualRole();
    }
  }

  function renderKpisHtml(m) {
    const c = m.counts || {};
    const jacc = m.seed_noise_floor && m.seed_noise_floor.jaccard_vs_full_core ? m.seed_noise_floor.jaccard_vs_full_core.median : null;
    const tile = (label, valHtml, sub) => `<div class="ext-kpi"><b>${valHtml}</b><span>${esc(label)}</span>${sub ? `<small>${esc(sub)}</small>` : ""}</div>`;
    return `<div class="ext-kpis robust-kpis">
      ${tile(t("robust.kpi.total"), esc(n0(c.total)))}
      ${tile(t("robust.kpi.kararli"), esc(n0(c.kararli)))}
      ${tile(t("robust.kpi.kosullu"), esc(n0(c.kosullu)))}
      ${tile(t("robust.kpi.nadir"), esc(n0(c.nadir)))}
      ${tile(t("robust.kpi.core"), esc(n0(c.base_core)))}
      ${tile(t("robust.kpi.noise"), jacc === null || jacc === undefined ? nd() : esc(n2(jacc)), t("robust.kpi.noise_sub"))}
    </div>`;
  }

  function renderMapTab() {
    const pane = panelApi && panelApi.body.querySelector("#robust-pane-map");
    if (!pane) return;
    if (!S.matrix) { pane.innerHTML = ""; return; }
    const portHtml = S.portfolioIds.length
      ? `<div class="robust-port-bar"><span>${esc(t("robust.port.active", { n: S.portfolioIds.length }))}</span><button type="button" class="ext-btn" data-act="clear-port">${esc(t("robust.port.clear"))}</button></div>`
      : "";
    pane.innerHTML = `<p class="ext-note">${esc(t("robust.map.intro"))}</p>
      <div class="robust-legend">
        <span class="robust-legend-item"><i class="robust-swatch" style="background:${CLASS_COLORS.kararli}"></i>${esc(t("robust.map.leg_kararli"))}</span>
        <span class="robust-legend-item"><i class="robust-swatch" style="background:${CLASS_COLORS.kosullu}"></i>${esc(t("robust.map.leg_kosullu"))}</span>
        <span class="robust-legend-item"><i class="robust-swatch" style="background:${CLASS_COLORS.nadir}"></i>${esc(t("robust.map.leg_nadir"))}</span>
        <span class="robust-legend-item"><small>${esc(t("robust.map.leg_size"))}</small></span>
        ${S.portfolioIds.length ? `<span class="robust-legend-item"><i class="robust-swatch-ring"></i>${esc(t("robust.map.leg_port"))}</span>` : ""}
      </div>
      ${portHtml}
      <div class="robust-map-grid">
        <div class="robust-list-col">
          <div class="robust-filter-row">
            <select data-bind="classFilter" aria-label="${esc(t("robust.filter.class"))}">
              ${opt("all", t("robust.cls.all"), S.classFilter === "all")}
              ${opt("kararli", t("robust.cls.kararli"), S.classFilter === "kararli")}
              ${opt("kosullu", t("robust.cls.kosullu"), S.classFilter === "kosullu")}
              ${opt("nadir", t("robust.cls.nadir"), S.classFilter === "nadir")}
            </select>
            <input type="search" data-bind="search" value="${esc(S.search)}" placeholder="${esc(t("robust.filter.search"))}" aria-label="${esc(t("robust.filter.search"))}" autocomplete="off">
          </div>
          <div data-slot="map-list"></div>
        </div>
        <div class="robust-profile-col" data-slot="profile" aria-live="polite"></div>
      </div>`;
    renderMapList();
    renderProfile();
  }

  function renderMapList() {
    const el = slot("map-list");
    if (!el || !S.matrix) return;
    const rows = filteredMapRows();
    const shown = rows.slice(0, 150);
    const body = shown.map(r => `<tr data-act="pick-cand" data-cid="${esc(r.candidate_id)}" tabindex="0" class="${r.candidate_id === S.candId ? "sel" : ""}">
      <td><b>${esc(r.candidate_id)}</b></td>
      <td>${r.district ? esc(r.ilce_ad || ext.districtName(r.district)) : nd()}</td>
      <td><span class="robust-badge robust-badge-${esc(r.class)}">${esc(classLabel(r.class))}</span></td>
      <td class="num">${pctHtml(r.base_share)}</td>
      <td class="num">${pctHtml(r.mean_share)}</td>
    </tr>`).join("");
    el.innerHTML = `<p class="ext-note">${esc(t("robust.list.shown", { m: n0(shown.length), n: n0(rows.length) }))}</p>
      <div class="ext-table-wrap robust-table-wrap">
        <table class="ext-table robust-table">
          <thead><tr><th>${esc(t("robust.col.id"))}</th><th>${esc(t("robust.col.place"))}</th><th>${esc(t("robust.col.class"))}</th><th>${esc(t("robust.col.base"))}</th><th>${esc(t("robust.col.mean"))}</th></tr></thead>
          <tbody>${body}</tbody>
        </table>
      </div>`;
  }

  function renderProfile() {
    const el = slot("profile");
    if (!el) return;
    if (!S.candId) {
      el.innerHTML = `<div class="robust-card"><p class="ext-note">${esc(t("robust.profile.empty"))}</p></div>`;
      return;
    }
    if (S.loadingCand && (!S.candProfile || S.candProfile.candidate_id !== S.candId)) {
      el.innerHTML = `<div class="robust-card"><p class="ext-note" role="status">${esc(t("ext.loading"))}</p></div>`;
      return;
    }
    if (S.candErr) {
      el.innerHTML = `<div class="robust-card"><p class="robust-err" role="alert">${esc(t("robust.err", { msg: S.candErr }))}</p></div>`;
      return;
    }
    const c = S.candProfile;
    if (!c) return;
    el.innerHTML = `<div class="robust-card">
      <div class="robust-card-head">
        <h4>${esc(c.candidate_id)} <span class="robust-badge robust-badge-${esc(c.class)}">${esc(classLabel(c.class))}</span></h4>
        <button type="button" class="ext-btn" data-act="fly-cand">${esc(t("robust.profile.fly"))}</button>
      </div>
      <dl class="robust-dl">
        <dt>${esc(t("robust.profile.kind"))}</dt><dd>${esc(kindLabel(c.kind))}</dd>
        <dt>${esc(t("robust.profile.district"))}</dt><dd>${c.district ? esc([c.ilce_ad || ext.districtName(c.district), c.mahalle_ad].filter(Boolean).join(" · ")) : nd()}</dd>
        <dt>${esc(t("robust.profile.base"))}</dt><dd>${pctHtml(c.base_share)}</dd>
        <dt>${esc(t("robust.profile.seed"))}</dt><dd>${pctHtml(c.seed_share)}</dd>
        <dt>${esc(t("robust.profile.mean"))}</dt><dd>${pctHtml(c.mean_share)}</dd>
        <dt>${esc(t("robust.profile.other"))}</dt><dd>${pctHtml(c.other_mode_base_share)}</dd>
        <dt>${esc(t("robust.profile.core"))}</dt><dd>${esc(c.in_base_core ? t("robust.profile.yes") : t("robust.profile.no"))}</dd>
      </dl>
      <h5>${esc(t("robust.profile.chart"))}</h5>
      <div class="ext-chart robust-profile-chart" data-slot="profile-chart" role="img" aria-label="${esc(t("robust.profile.chart"))}"></div>
    </div>`;
    const chEl = el.querySelector('[data-slot="profile-chart"]');
    drawProfileChart(chEl, c);
  }

  function drawProfileChart(el, c) {
    if (!el) return;
    const scens = c.scenarios || [];
    const labels = scens.map(scenLabel);
    const values = scens.map(s => (s.share === null || s.share === undefined) ? "-" : +(s.share * 100).toFixed(2));
    const thrPct = +(S.threshold * 100).toFixed(1);
    ext.chart(el, th => ({
      grid: { left: 42, right: 16, top: 24, bottom: 68 },
      tooltip: {
        trigger: "axis",
        confine: true,
        formatter: params => {
          const p = params && params[0];
          if (!p) return "";
          const s = scens[p.dataIndex];
          const v = (s && s.share !== null && s.share !== undefined) ? `${ext.fmt(s.share * 100, 1)}%` : t("ext.no_data");
          return `<b>${esc(scenLabel(s))}</b><br>${esc(v)}`;
        }
      },
      xAxis: {
        type: "category",
        data: labels,
        axisLabel: { color: th.muted, fontSize: 10.5, rotate: 28, interval: 0 },
        axisLine: { lineStyle: { color: th.grid } }
      },
      yAxis: {
        type: "value",
        min: 0,
        max: 100,
        axisLabel: { color: th.muted, formatter: "{value}%" },
        splitLine: { lineStyle: { color: th.grid } }
      },
      series: [{
        type: "bar",
        barMaxWidth: 26,
        data: values.map(v => ({
          value: v,
          itemStyle: {
            color: (v !== "-" && v >= thrPct) ? CLASS_COLORS.kararli : CLASS_COLORS.nadir,
            borderRadius: [3, 3, 0, 0]
          }
        })),
        markLine: {
          silent: true,
          symbol: "none",
          lineStyle: { color: "#c96e52", type: "dashed", width: 1.5 },
          label: { formatter: `${t("robust.profile.thr_line")} ${thrPct}%`, color: th.text, fontSize: 10.5 },
          data: [{ yAxis: thrPct }]
        }
      }]
    }));
  }

  /* ---------------- Matrix Heatmap Tab ---------------- */
  function renderMatrixTab() {
    const pane = panelApi && panelApi.body.querySelector("#robust-pane-matrix");
    if (!pane) return;
    if (!S.matrix) { pane.innerHTML = ""; return; }
    const topNOpts = [20, 50, 100].map(n => opt(String(n), t("robust.matrix.top_opt", { n }), S.topN === n)).join("");
    pane.innerHTML = `<div class="robust-matrix-bar">
        <p class="ext-note" style="flex:1 1 260px">${esc(t("robust.matrix.intro"))}</p>
        <label class="ext-field"><span>${esc(t("robust.matrix.topn"))}</span>
          <select data-bind="topN">${topNOpts}</select>
        </label>
      </div>
      <div class="robust-heatmap-wrap">
        <div class="robust-heatmap" data-slot="heatmap" role="img" aria-label="${esc(t("robust.tab.matrix"))}"></div>
      </div>`;
    drawHeatmap();
  }

  function drawHeatmap() {
    const el = slot("heatmap");
    if (!el || !S.matrix) return;
    const scens = S.matrix.scenarios || [];
    const top = (S.matrix.candidates || [])
      .slice()
      .sort((a, b) => (b.mean_share ?? -1) - (a.mean_share ?? -1) || a.candidate_id.localeCompare(b.candidate_id))
      .slice(0, S.topN)
      .reverse();

    el.style.height = `${Math.max(360, top.length * 16 + 115)}px`;
    const xLabels = scens.map(scenLabel);
    const yLabels = top.map(r => `${r.candidate_id}${r.district ? " · " + (r.ilce_ad || ext.districtName(r.district)) : ""}`);
    const data = [];
    top.forEach((cand, yi) => {
      scens.forEach((sc, xi) => {
        const raw = (cand.shares || {})[sc.key];
        data.push([xi, yi, (raw === null || raw === undefined) ? "-" : +(raw * 100).toFixed(1)]);
      });
    });

    const chart = ext.chart(el, th => ({
      grid: { left: 155, right: 20, top: 36, bottom: 72 },
      tooltip: {
        position: "top",
        confine: true,
        formatter: p => {
          const [xi, yi, val] = p.value || [];
          const cand = top[yi];
          const sc = scens[xi];
          if (!cand || !sc) return "";
          const shown = val === "-" ? t("ext.no_data") : `${ext.fmt(val, 1)}%`;
          return `<b>${esc(cand.candidate_id)}</b> · ${esc(cand.district ? (cand.ilce_ad || ext.districtName(cand.district)) : t("ext.no_data"))}<br>${esc(scenLabel(sc))}: <b>${esc(shown)}</b>`;
        }
      },
      xAxis: {
        type: "category",
        data: xLabels,
        axisLabel: { color: th.muted, fontSize: 10.5, rotate: 25, interval: 0 },
        splitArea: { show: false }
      },
      yAxis: {
        type: "category",
        data: yLabels,
        axisLabel: { color: th.text, fontSize: 10.5, width: 145, overflow: "truncate" },
        splitArea: { show: false }
      },
      visualMap: {
        min: 0,
        max: 100,
        calculable: false,
        orient: "horizontal",
        left: "center",
        top: 2,
        itemWidth: 12,
        itemHeight: 160,
        text: ["100%", "0%"],
        textStyle: { color: th.muted, fontSize: 10.5 },
        inRange: {
          color: ext.isDark()
            ? ["#2a2621", "#1d4e48", "#1f9b8e", "#6fd3c5"]
            : ["#f2ece2", "#b5ddd5", "#2f9a8c", "#0b463f"]
        }
      },
      series: [{
        name: t("robust.matrix.share"),
        type: "heatmap",
        data,
        itemStyle: { borderColor: ext.isDark() ? "#23201c" : "#ffffff", borderWidth: 1 }
      }]
    }));
    if (chart) {
      chart.off("click");
      chart.on("click", params => {
        const idx = params && params.value && params.value[1];
        const cand = Number.isInteger(idx) ? top[idx] : null;
        if (cand) selectCandidate(cand.candidate_id, { fly: true, switchTab: true });
      });
    }
  }

  /* ---------------- Dual-Role Tab ---------------- */
  function renderDual() {
    const pane = panelApi && panelApi.body.querySelector("#robust-pane-dual");
    if (!pane) return;
    if (S.loadingDual && !S.dual) {
      pane.innerHTML = `<p class="ext-note" role="status">${esc(t("robust.loading"))}</p>`;
      return;
    }
    if (S.dualErr) {
      pane.innerHTML = `<p class="robust-err" role="alert">${esc(t("robust.err", { msg: S.dualErr }))}</p>`;
      return;
    }
    if (!S.dual) {
      pane.innerHTML = `<p class="ext-note">${esc(t("robust.loading"))}</p>`;
      return;
    }

    const d = S.dual;
    const cc = d.candidate_counts || {};
    const objOpts = ["U", "C", "R", "Q"].map(k => opt(k, t(`robust.dual.obj_${k}`), S.dualObj === k)).join("");
    const q = S.dualSearch.trim().toUpperCase();
    const list = (d.dual_candidates || []).filter(r => {
      if (!q) return true;
      return `${r.candidate_id} ${r.district || ""} ${ext.districtName(r.district || "")}`.toUpperCase().includes(q);
    });
    const shown = list.slice(0, 150);
    const rowsHtml = shown.map(r => `<tr data-act="pick-cand-dual" data-cid="${esc(r.candidate_id)}" tabindex="0">
      <td><b>${esc(r.candidate_id)}</b></td>
      <td>${r.district ? esc(r.ilce_ad || ext.districtName(r.district)) : nd()}</td>
      <td>${esc(kindLabel(r.kind))}</td>
      <td class="num">${pctHtml(r.gundelik_share)}</td>
      <td class="num">${pctHtml(r.afet_share)}</td>
      <td class="num">${pctHtml(r.min_share)}</td>
    </tr>`).join("");

    pane.innerHTML = `<div class="robust-dual-bar">
        <p class="ext-note" style="flex:1 1 260px">${esc(t("robust.dual.intro"))}</p>
        <label class="ext-field"><span>${esc(t("robust.dual.obj"))}</span>
          <select data-bind="dualObj">${objOpts}</select>
        </label>
      </div>
      <div class="ext-kpis robust-kpis">
        <div class="ext-kpi"><b>${esc(n0(cc.both_selected))}</b><span>${esc(t("robust.dual.k_both"))}</span></div>
        <div class="ext-kpi"><b>${esc(n0(cc.both_ge_50))}</b><span>${esc(t("robust.dual.k_ge50"))}</span></div>
        <div class="ext-kpi"><b>${esc(n0(cc.gundelik_selected))}</b><span>${esc(t("robust.dual.k_g"))}</span></div>
        <div class="ext-kpi"><b>${esc(n0(cc.afet_selected))}</b><span>${esc(t("robust.dual.k_a"))}</span></div>
      </div>
      <div class="ext-chart robust-scatter" data-slot="dual-scatter" role="img" aria-label="${esc(t("robust.tab.dual"))}"></div>
      <div class="robust-dual-bar">
        <h5>${esc(t("robust.dual.list_title", { n: n0(list.length) }))}</h5>
        <input type="search" data-bind="dualSearch" value="${esc(S.dualSearch)}" placeholder="${esc(t("robust.dual.search"))}" aria-label="${esc(t("robust.dual.search"))}" autocomplete="off">
      </div>
      <div class="ext-table-wrap robust-dual-table-wrap">
        <table class="ext-table robust-table">
          <thead><tr><th>${esc(t("robust.col.id"))}</th><th>${esc(t("robust.col.place"))}</th><th>${esc(t("robust.profile.kind"))}</th><th>${esc(t("robust.dual.col_g"))}</th><th>${esc(t("robust.dual.col_a"))}</th><th>${esc(t("robust.dual.col_min"))}</th></tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>`;
    drawDualScatter();
  }

  function drawDualScatter() {
    const el = slot("dual-scatter");
    if (!el || !S.dual) return;
    const obj = S.dualObj || "U";
    const gb = S.dual.gundelik_base || {};
    const ab = S.dual.afet_base || {};
    const gPts = [];
    for (let i = 0; i < (gb.n || 0); i++) {
      const gx = gb.own && gb.own[obj] ? gb.own[obj][i] : null;
      const gy = gb.other && gb.other[obj] ? gb.other[obj][i] : null;
      if (gx !== null && gy !== null) gPts.push([gx, gy, gb.solution_id[i], gb.within_other_budget[i], gb.dropped_candidates[i]]);
    }
    const aPts = [];
    for (let i = 0; i < (ab.n || 0); i++) {
      const ax = ab.other && ab.other[obj] ? ab.other[obj][i] : null;
      const ay = ab.own && ab.own[obj] ? ab.own[obj][i] : null;
      if (ax !== null && ay !== null) aPts.push([ax, ay, ab.solution_id[i], ab.within_other_budget[i], ab.upgrades_without_effect[i]]);
    }
    const fmtVal = v => ext.fmt(v, obj === "C" || obj === "R" ? 1 : 0);
    ext.chart(el, th => ({
      grid: { left: 68, right: 18, top: 40, bottom: 42 },
      legend: { top: 4, textStyle: { color: th.muted, fontSize: 11 } },
      tooltip: {
        trigger: "item",
        confine: true,
        formatter: p => {
          const [xv, yv, sid, wb, extra] = p.value || [];
          return `<b>${esc(sid)}</b> · ${esc(p.seriesName)}<br>`
            + `${esc(t("robust.dual.ax_g"))}: <b>${esc(fmtVal(xv))}</b><br>`
            + `${esc(t("robust.dual.ax_a"))}: <b>${esc(fmtVal(yv))}</b><br>`
            + `${esc(t("robust.dual.within_budget"))}: ${esc(wb === null || wb === undefined ? t("ext.no_data") : (wb ? t("robust.profile.yes") : t("robust.profile.no")))}`
            + (extra !== null && extra !== undefined ? `<br>${esc(t("robust.dual.dropped"))}: ${esc(n0(extra))}` : "");
        }
      },
      xAxis: {
        type: "value",
        scale: true,
        name: t("robust.dual.ax_g"),
        nameLocation: "middle",
        nameGap: 26,
        nameTextStyle: { color: th.muted, fontSize: 11 },
        axisLabel: { color: th.muted, formatter: v => fmtVal(v) },
        splitLine: { lineStyle: { color: th.grid } }
      },
      yAxis: {
        type: "value",
        scale: true,
        name: t("robust.dual.ax_a"),
        nameTextStyle: { color: th.muted, fontSize: 11 },
        axisLabel: { color: th.muted, formatter: v => fmtVal(v) },
        splitLine: { lineStyle: { color: th.grid } }
      },
      series: [
        {
          name: t("robust.dual.ser_g"),
          type: "scatter",
          symbolSize: 5,
          large: true,
          itemStyle: { color: "#1f9b8e", opacity: 0.6 },
          data: gPts
        },
        {
          name: t("robust.dual.ser_a"),
          type: "scatter",
          symbolSize: 5,
          large: true,
          itemStyle: { color: "#c96e52", opacity: 0.6 },
          data: aPts
        }
      ]
    }));
  }

  /* ---------------- events ---------------- */
  function bind() {
    if (bound || !panelApi) return;
    bound = true;
    const root = panelApi.body;
    root.addEventListener("click", ev => {
      const btn = ev.target.closest("[data-act]");
      if (!btn || !root.contains(btn)) return;
      const act = btn.dataset.act;
      if (act === "tab") { S.tab = btn.dataset.tab; render(); return; }
      if (act === "mode") {
        if (S.mode !== btn.dataset.mode) {
          S.mode = btn.dataset.mode;
          loadMatrix();
        }
        return;
      }
      if (act === "dl-csv") { downloadCSV(); return; }
      if (act === "dl-geojson") { downloadGeoJSON(); return; }
      if (act === "clear-port") {
        S.portfolioIds = [];
        S.portfolioMeta = null;
        renderMapTab();
        drawPortfolioHighlight();
        return;
      }
      if (act === "pick-cand") {
        selectCandidate(btn.dataset.cid, { fly: true, switchTab: false });
        return;
      }
      if (act === "pick-cand-dual") {
        selectCandidate(btn.dataset.cid, { fly: true, switchTab: true });
        return;
      }
      if (act === "fly-cand" && S.candProfile) {
        flyToCandidate(S.candProfile);
      }
    });

    root.addEventListener("input", ev => {
      const el = ev.target;
      const b = el.dataset && el.dataset.bind;
      if (!b) return;
      if (b === "threshold") {
        S.threshold = Math.min(0.95, Math.max(0.05, parseFloat(el.value) || 0.5));
        const valEl = slot("thr-val");
        if (valEl) valEl.textContent = `${Math.round(S.threshold * 100)}%`;
        scheduleMatrix();
      } else if (b === "search") {
        S.search = el.value;
        renderMapList();
        drawMap();
      } else if (b === "dualSearch") {
        S.dualSearch = el.value;
        renderDual();
      }
    });

    root.addEventListener("change", ev => {
      const el = ev.target;
      const b = el.dataset && el.dataset.bind;
      if (!b) return;
      if (b === "classFilter") {
        S.classFilter = el.value;
        renderMapList();
        drawMap();
      } else if (b === "topN") {
        S.topN = parseInt(el.value, 10) || 20;
        drawHeatmap();
      } else if (b === "dualObj") {
        S.dualObj = el.value;
        drawDualScatter();
      }
    });

    root.addEventListener("keydown", ev => {
      const tr = ev.target.closest && ev.target.closest("tr[data-cid]");
      if (tr && (ev.key === "Enter" || ev.key === " ")) {
        ev.preventDefault();
        selectCandidate(tr.dataset.cid, { fly: true, switchTab: tr.dataset.act === "pick-cand-dual" });
      }
    });
  }

  ext.on("portfolio", d => {
    if (!d || !Array.isArray(d.candidate_ids)) return; // malformed payload: keep the current highlight
    const ids = d.candidate_ids.map(String);
    S.portfolioIds = ids;
    S.portfolioMeta = d || null;
    if (isOpen()) {
      if (S.tab === "map") renderMapTab();
      drawPortfolioHighlight();
    }
  });
  ext.on("lang", () => { if (panelApi) render(); });
  ext.on("theme", () => { if (isOpen()) { clearMap(); drawMap(); } });
  ext.on("panel-close", id => { if (id === "robust") clearMap(); });
  ext.on("panel-open", id => { if (id === "robust" && S.matrix) drawMap(); });

  function open() {
    panelApi = ext.panel("robust", { titleKey: "robust.title", wide: true, icon: "◈" });
    panelApi.el.classList.add("robust-panel");
    bind();
    panelApi.show();
    if (!S.matrix && !S.loadingMatrix) {
      render();
      loadMatrix();
    } else {
      render();
      drawMap();
    }
  }

  ext.register({
    id: "robust",
    icon: "◈",
    titleKey: "robust.title",
    subtitleKey: "robust.subtitle",
    keywords: ["sağlamlık", "robust", "duyarlılık", "sensitivity", "çekirdek", "core", "ikili rol", "dual", "gündelik", "afet"],
    open
  });
})();
