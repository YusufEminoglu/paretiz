/* Dizgiler static/i18n.json tablosundan gelir (TR varsayılan, EN); uygulama tablo yüklendikten sonra başlar. */
window.PARETIZ.i18nReady.then(function () {
  const config = window.PARKOPT_CONFIG;
  const L = (key, params) => window.PARETIZ.t(key, params);
  const LOC = () => window.PARETIZ.locale();
  const $ = (selector) => document.querySelector(selector);
  let apiErrorToastTimer = null;
  function showApiError(message) {
    let toast = $("#apiErrorToast");
    if (!toast) {
      toast = document.createElement("div");
      toast.id = "apiErrorToast";
      toast.className = "api-error-toast";
      toast.setAttribute("role", "alert");
      toast.setAttribute("aria-live", "assertive");
      document.body.append(toast);
    }
    toast.textContent = message;
    toast.hidden = false;
    window.clearTimeout(apiErrorToastTimer);
    apiErrorToastTimer = window.setTimeout(() => { toast.hidden = true; }, 7000);
  }
  const fetch = async (input, init = undefined) => {
    const response = await window.fetch(input, init);
    if (response.ok) return response;
    let detail = "";
    try {
      const payload = await response.clone().json();
      detail = typeof payload?.detail === "string" ? payload.detail : typeof payload?.message === "string" ? payload.message : "";
    } catch (_) { /* Non-JSON error bodies still carry an HTTP status. */ }
    const error = new Error(detail || `HTTP ${response.status}`);
    error.status = response.status;
    if (String(init?.method || "GET").toUpperCase() !== "GET") {
      showApiError(L("app.analysis_failed_detail", { detail: detail || `HTTP ${response.status}` }));
    }
    throw error;
  };
  const profileHints = {
    get adult() { return L("app.standart_yurume_hizi_ve_temel"); }, get older_adult() { return L("app.dusurulmus_hiz_ve_egim_duyarliligi"); }, get child() { return L("app.daha_kisa_erisim_esigi_ve"); }, get stroller() { return L("app.merdiven_cezasi_ve_yuzey_surekliligi"); }, get wheelchair() { return L("app.azami_egim_basamaksiz_gecis_ve"); }, get thermal_sensitive() { return L("app.golge_ve_isi_surtunmesiyle_artirilmis"); }
  };
  const get = async (path) => { const response = await fetch(config.apiBaseUrl + path, { headers: { Accept: "application/json" } }); if (!response.ok) throw new Error(response.status); return response.json(); };
  const first = (...values) => values.find(value => value !== undefined && value !== null && value !== "");
  const renderValue = value => value === undefined || value === null || value === "" ? "—" : String(value);
  const { missingBadge, setMissing, numOrNull, missingHtml, renderProvenance } = window.PARETIZ;
  // innerHTML audit (2026-11): every data-derived string interpolated into markup goes through esc().
  const esc = window.PARETIZ.escapeHtml;
  const LE = (key, params) => esc(L(key, params));
  const renderNumber = value => typeof value === "number" ? new Intl.NumberFormat(LOC(), { maximumFractionDigits: 2 }).format(value) : renderValue(value);
  function setMetrics(source) {
    const metrics = source.metrics || source.kpis || source.summary || source;
    const values = {
      unmet: first(metrics.unmet_demand, metrics.unmet, metrics.unserved_demand),
      access: first(metrics.p90_access_cost, metrics.p90),
      cost: first(metrics.budget_proxy, metrics.prototype_budget_proxy, metrics.cost, metrics.portfolio_cost),
      stability: first(metrics.stability_core, metrics.stable_candidates_all_prototype_seeds, metrics.stability, metrics.stable_candidates)
    };
    const put = (id, value, formatter) => { if (value === undefined || value === null || value === "") setMissing(id, L("app.bu_ozet_bu_degeri_raporlamiyor")); else $(id).textContent = formatter(value); };
    put("#unmetMetric", values.unmet, renderValue);
    put("#p90Metric", values.access, renderValue);
    put("#costMetric", values.cost, renderNumber);
    put("#stabilityMetric", values.stability, renderValue);
    if (!$("#riskMetric").textContent.trim() || $("#riskMetric").textContent.trim() === "—") setMissing("#riskMetric", L("app.prototip_ozette_cvar_yok"));
    const isPrototype = source.evidence_status === "prototype_evidence_not_final" || metrics.prototype_budget_proxy !== undefined;
    if (isPrototype) {
      const note = value => value === undefined || value === null ? L("app.prototip_ozette_yok") : L("app.a11_a12_prototip_ozeti_nihai");
      $("#unmetNote").textContent = note(values.unmet);
      $("#p90Note").textContent = note(values.access);
      $("#riskNote").textContent = L("app.prototip_ozette_yok");
      $("#costNote").textContent = note(values.cost);
      $("#stabilityNote").textContent = note(values.stability);
      if (metrics.stable_candidates_all_prototype_seeds !== undefined) $("#stabilityTitle").textContent = L("app.3_seedde_ortak_aday");
    }
  }
  function setReadiness(id, state, label) { const item = $(id); item.dataset.state = state; item.querySelector("b").textContent = label; }
  function hasFeatures(payload) { return featureCollections(payload).some(collection => Array.isArray(collection.features) && collection.features.length); }
  function registeredRuns(payload) { return Array.isArray(payload) ? payload : Array.isArray(payload?.runs) ? payload.runs : []; }
  function runStatusLabel(status) { return status === "registered_not_executed" ? L("app.kaydedildi_henuz_yurutulmedi") : renderValue(status); }
  function formatRunDate(value) { const date = new Date(value); return Number.isNaN(date.valueOf()) ? renderValue(value) : new Intl.DateTimeFormat(LOC(), { dateStyle: "short", timeStyle: "short" }).format(date); }
  function renderRecentRuns(payload) {
    const runs = registeredRuns(payload), list = $("#recentRuns"), empty = $("#recentRunsEmpty");
    const integrity = payload?.integrity, integrityState = $("#runIntegrityState");
    if (integrityState) {
      integrityState.textContent = integrity?.verified
        ? L("app.sha_256_butunluk_zinciri_dogrulandi", { record_count: integrity.record_count })
        : L("app.kayit_butunlugu_dogrulanamadi");
    }
    $("#recentRunsCount").textContent = L("app.kayit", { length: runs.length }); list.replaceChildren();
    if (!runs.length) { list.hidden = true; empty.hidden = false; return runs; }
    runs.slice(0, 5).forEach(run => {
      const item = document.createElement("li");
      item.style.cursor = "pointer";
      const name = document.createElement("strong");
      const details = document.createElement("span");
      const state = document.createElement("span");
      const scenario = run.scenario || {};
      name.textContent = scenario.name || run.name || run.id;
      const shaShort = run.record_sha256 ? ` · 🔒 ${run.record_sha256.slice(0, 8)}…` : "";
      details.textContent = `${scenario.profile_id || run.profile_id || L("app.profil_yok")} · ${formatRunDate(run.created_at)}${shaShort}`;
      state.textContent = runStatusLabel(run.status);
      state.className = "run-state";
      item.append(name, details, state);
      item.title = `ID: ${run.id}\nSHA-256: ${run.record_sha256 || "—"}\nProfil: ${scenario.profile_id || "—"}`;
      item.addEventListener("click", () => {
        if ($("#runName")) $("#runName").textContent = scenario.name || run.name || run.id;
        if ($("#validationState")) $("#validationState").textContent = run.record_sha256 ? L("app.dogrulandi", { v1: run.record_sha256.slice(0, 12) }) : runStatusLabel(run.status);
        if ($("#prototypeEvidence")) {
          $("#prototypeEvidence").hidden = false;
          $("#prototypeEvidence").textContent = L("app.kayit_id_crs_epsg_5253", { id: run.id, v2: run.record_sha256 || L("common.none") });
        }
      });
      list.append(item);
    });
    list.hidden = false; empty.hidden = true; return runs;
  }
  function renderExperimentArtifacts(payload) {
    const artifacts = Array.isArray(payload?.artifacts) ? payload.artifacts : [];
    const list = $("#experimentArtifacts"), empty = $("#experimentArtifactsEmpty"), integrity = payload?.integrity;
    const integrityState = $("#artifactIntegrityState");
    if (integrityState) {
      integrityState.textContent = integrity?.verified
        ? L("app.pilot_kanit_zinciri_dogrulandi_paket", { artifact_count: integrity.artifact_count })
        : L("app.pilot_kanit_zinciri_dogrulanamadi");
    }
    if ($("#experimentArtifactsCount")) $("#experimentArtifactsCount").textContent = `${payload?.total ?? artifacts.length} paket`;
    if (!list || !empty) return artifacts;
    list.replaceChildren();
    if (!artifacts.length) { list.hidden = true; empty.hidden = false; return artifacts; }
    artifacts.slice(0, 5).forEach(artifact => {
      const item = document.createElement("li"), name = document.createElement("strong");
      const details = document.createElement("span"), state = document.createElement("span");
      const manifest = artifact.execution_manifest || {};
      item.style.cursor = "pointer";
      name.textContent = artifact.summary?.experiment_id || artifact.id;
      details.textContent = `${artifact.profile_id} · ${artifact.scenario} · ${formatRunDate(artifact.created_at)} · ${artifact.record_sha256?.slice(0, 8) || L("app.hash_yok")}…`;
      state.className = "run-state";
      state.textContent = artifact.scientific_status === "pilot_not_final" ? L("app.pilot_kaniti_nihai_degil") : renderValue(artifact.scientific_status);
      item.title = `Artifact ID: ${artifact.id}\nRecord SHA-256: ${artifact.record_sha256}\nManifest SHA-256: ${manifest.manifest_sha256 || "—"}`;
      item.addEventListener("click", () => {
        if ($("#runName")) $("#runName").textContent = artifact.summary?.experiment_id || artifact.id;
        if ($("#validationState")) $("#validationState").textContent = L("app.pilot_muhru_dogrulandi", { v1: artifact.record_sha256.slice(0, 12) });
        if ($("#prototypeEvidence")) {
          $("#prototypeEvidence").hidden = false;
          $("#prototypeEvidence").textContent = L("app.pilot_kanit_paketi_manifest_sonuc", { id: artifact.id, v2: manifest.manifest_sha256 || L("common.none"), outcome_sha256: artifact.outcome_sha256 });
        }
      });
      item.append(name, details, state); list.append(item);
    });
    list.hidden = false; empty.hidden = true; return artifacts;
  }
  function updateReadiness({ api, studyArea, overview, runs }) {
    setReadiness("#readyApi", api ? "ready" : "unavailable", api ? L("app.bagli") : L("app.ulasilamiyor"));
    setReadiness("#readyMap", hasFeatures(studyArea) ? "ready" : api ? "limited" : "waiting", hasFeatures(studyArea) ? L("app.geometri_yuklendi") : api ? L("app.geometri_yok") : L("app.geometri_bekleniyor"));
    const hasOverview = overview && Object.keys(overview).length > 0;
    setReadiness("#readyOverview", hasOverview ? "ready" : api ? "limited" : "waiting", hasOverview ? L("app.ozet_yuklendi") : api ? L("app.ozet_yok") : L("app.ozet_bekleniyor"));
    const records = registeredRuns(runs);
    setReadiness("#readyRun", records.length ? "ready" : "waiting", records.length ? L("app.kayit_son_kayit_yurutulmedi", { length: records.length }) : L("app.kayit_yok"));
  }
  const svgNs = "http://www.w3.org/2000/svg";
  let mapHasHeightMetric = false;
  let mapLibre = null;
  let mapReady = false;
  // The left drawer is a stable, local work menu. It is deliberately not
  // coupled to the catalogue request: a delayed dashboard request must never
  // make the map's layer controls disappear or look as though they are remote.
  const PINNED_LOCAL_LAYERS = [
    { id: "ilce", get title() { return L("app.ilce_sinirlari"); }, group: "Yerel çalışma", kind: "polygon", available: true },
    { id: "mahalle", get title() { return L("app.mahalle_sinirlari"); }, group: "Yerel çalışma", kind: "polygon", available: true },
    { id: "diri_park_bahceler", get title() { return L("app.diri_park_ve_bahceler"); }, group: "Yerel çalışma", kind: "polygon", available: true },
    { id: "toplanma_alanlari", get title() { return L("app.acil_toplanma_alanlari"); }, group: "Yerel çalışma", kind: "point", available: true },
    { id: "binalar_ibb", get title() { return L("app.ibb_bina_yukseklikleri"); }, group: "Yerel çalışma", kind: "polygon", available: true },
    { id: "yollar_ibb", get title() { return L("app.yaya_yol_agi"); }, group: "Yerel çalışma", kind: "line", available: true },
    { id: "tehlike_indeksi", get title() { return L("app.tehlike_indeksi"); }, group: "Analiz", kind: "polygon", available: true },
    { id: "grid_150m", get title() { return L("app.150_m_analiz_izgarasi"); }, group: "Analiz", kind: "polygon", available: true },
    { id: "network_2sfca_250m", get title() { return L("app.2sfca_erisim_alani"); }, group: "Analiz", kind: "polygon", available: true },
    { id: "adalar", get title() { return L("app.ada_parsel_bloklari"); }, group: "Yerel çalışma", kind: "polygon", available: true }
  ];
  let layerCatalog = [...PINNED_LOCAL_LAYERS];
  let selectedFeature = null;
  const mapSources = new Map();
  const pendingMapLayers = new Map();
  // Large layers are served as Mapbox Vector Tiles (api /map/tiles, DİRİ encoder): the browser only
  // loads what is on screen. Buildings appear from z15, roads from z10 (arterials) / z13 (all).
  const TILE_LAYERS = Object.freeze({ binalar_ibb: { minzoom: 15, maxzoom: 16 }, yollar_ibb: { minzoom: 10, maxzoom: 16 } });
  const pendingTileLayers = new Set();
  const loadingMapLayers = new Set();
  const queuedMapLayerRefreshes = new Set();
  const layerRequestVersions = new Map();
  const activeLayerIds = new Set();
  const layerRuntimeState = new Map();
  let activeLayersInitialized = false;
  let parkPreviewClickBound = false;
  let parkPreviewRequest = 0;

  const profileRibbonItems = [
    { id: "adult", icon: "🚶", get label() { return L("app.yetiskin"); } },
    { id: "child", icon: "🧒", get label() { return L("app.cocuk"); } },
    { id: "older_adult", icon: "🧓", get label() { return L("app.yasli"); } },
    { id: "wheelchair", icon: "♿", get label() { return L("app.engelli"); } },
    { id: "stroller", icon: "👩‍🍼", get label() { return L("app.bebekli"); } },
    { id: "thermal_sensitive", icon: "☀", get label() { return L("app.termal"); } }
  ];

  function initializeWorkspaceLayout() {
    $("#toolIsochrone")?.remove();
    const toolDock = $("#mapToolDock");
    ["measureDrawer", "spaceSyntaxDrawer", "accessibilityDrawer", "routingDrawer", "layerDrawer"]
      .forEach(id => { const panel = $("#" + id); if (panel && toolDock) toolDock.append(panel); });
    const resultDock = $("#rightAnalysisDock");
    ["metricStrip", "dashboardPanel", "datamgmtPanel", "equityPanel", "analyticsPanel", "territorialIntelligencePanel", "mahallePanel", "rankingPanel", "pilotPanel", "mcdaPanel", "gatesPanel", "exportPanel", "readinessPanel"]
      .forEach(id => { const panel = $("#" + id); if (panel && resultDock) resultDock.append(panel); });
    // Keep navigation and every resulting module in the right-side work area;
    // the map itself is now a persistent canvas rather than an output column.
    const moduleNav = $(".subnav");
    if (moduleNav && resultDock) {
      moduleNav.classList.add("right-module-nav");
      resultDock.prepend(moduleNav);
    }
    ["datamgmtPanel", "equityPanel", "analyticsPanel", "territorialIntelligencePanel", "mahallePanel", "rankingPanel", "pilotPanel", "mcdaPanel", "gatesPanel", "exportPanel"]
      .forEach(id => { const panel = $("#" + id); if (panel) panel.hidden = true; });

    const rightRail = $("#rightRail");
    if (rightRail && !$("#evidenceVault")) {
      const vault = document.createElement("details");
      vault.id = "evidenceVault";
      vault.className = "evidence-vault";
      const summary = document.createElement("summary");
      summary.innerHTML = `<span><b data-i18n="app.vault_title">${LE("app.vault_title")}</b><small data-i18n="app.vault_sub">${LE("app.vault_sub")}</small></span><span class="vault-state">${LE("app.kapali")}</span>`;
      vault.append(summary);
      const content = document.createElement("div");
      content.className = "evidence-vault-content";
      [...rightRail.querySelectorAll(":scope > .evidence, :scope > .objective-legend-sidebar, :scope > .recent-runs, :scope > .next-action")]
        .forEach(section => content.append(section));
      vault.append(content);
      rightRail.append(vault);
      vault.addEventListener("toggle", () => {
        const state = vault.querySelector(".vault-state");
        if (state) state.textContent = vault.open ? L("app.acik") : L("app.kapali");
        if (!vault.open) rightRail.scrollTop = 0;
      });
    }
    document.body.classList.add("workspace-ready");
  }

  function setActiveProfile(profileId) {
    const selected = profileRibbonItems.some(item => item.id === profileId) ? profileId : "adult";
    ["pilotProfile", "routeProfile", "routeProfileDrawer", "accessibilityProfile", "accessibilityProfileDrawer"].forEach(id => {
      const select = $("#" + id);
      if (select && Array.from(select.options || []).some(option => option.value === selected)) select.value = selected;
    });
    document.querySelectorAll(".profile-ribbon button").forEach(button => {
      const active = button.dataset.profile === selected;
      button.classList.toggle("selected", active);
      button.setAttribute("aria-checked", String(active));
    });
    const label = profileRibbonItems.find(item => item.id === selected)?.label || selected;
    if ($("#activeProfilePill")) $("#activeProfilePill").textContent = L("app.profil", { label });
    ["#routeProfileHint", "#routeProfileHintDrawer"].forEach(selector => {
      const hint = $(selector);
      if (hint) hint.textContent = profileHints[selected] || L("app.profil_tanimi_yerel_api_den");
    });
  }

  function initializeProfileRibbons() {
    document.querySelectorAll(".profile-ribbon").forEach(ribbon => {
      const target = $("#" + ribbon.dataset.profileTarget);
      ribbon.replaceChildren();
      profileRibbonItems.forEach(item => {
        const button = document.createElement("button");
        button.type = "button";
        button.dataset.profile = item.id;
        button.title = item.label;
        button.setAttribute("role", "radio");
        button.innerHTML = `<span class="profile-icon" aria-hidden="true">${esc(item.icon)}</span><span class="profile-label">${esc(item.label)}</span>`;
        button.addEventListener("click", () => setActiveProfile(item.id));
        ribbon.append(button);
      });
      if (target) setActiveProfile(target.value || "adult");
    });
    document.querySelectorAll(".avatar-ribbon button").forEach(button => button.addEventListener("click", () => {
      document.querySelectorAll(".avatar-ribbon button").forEach(item => {
        const selected = item === button;
        item.classList.toggle("selected", selected);
        item.setAttribute("aria-pressed", String(selected));
      });
    }));
  }

  initializeWorkspaceLayout();
  initializeProfileRibbons();
  $("#pilotMode")?.addEventListener("change", event => {
    const emergency = event.currentTarget.value === "emergency_assembly";
    if ($("#activePlanningMode")) $("#activePlanningMode").textContent = emergency ? L("app.acil_toplanma_n1_n2") : L("app.gundelik_erisim_n0");
  });
  $("#toggleLayerPanel")?.addEventListener("click", event => {
    const body = $("#layerPanelBody");
    if (!body) return;
    const collapsed = !body.hidden;
    body.hidden = collapsed;
    $("#leftRail")?.classList.toggle("is-collapsed", collapsed);
    $("#workspace")?.classList.toggle("layers-collapsed", collapsed);
    event.currentTarget.textContent = collapsed ? L("app.katman_panelini_ac") : L("app.katman_panelini_daralt");
    event.currentTarget.title = collapsed ? L("app.katman_panelini_genislet") : L("app.katman_panelini_harita_icin_daralt");
    event.currentTarget.setAttribute("aria-expanded", String(!collapsed));
    window.setTimeout(() => mapLibre?.resize(), 240);
  });
  $(".map-toolbar")?.addEventListener("click", () => requestAnimationFrame(() => {
    const workspace = $(".workspace-main");
    if (workspace) workspace.scrollTop = 0;
  }));
  let mapMoveTimer = null;
  let mapMoveBound = false;
  function featureCollections(payload) { if (!payload) return []; if (payload.type === "FeatureCollection") return [payload]; if (payload.type === "Feature") return [{ type: "FeatureCollection", features: [payload] }]; return Object.values(payload).flatMap(value => value && typeof value === "object" && !Array.isArray(value) ? featureCollections(value) : []); }
  function allCoordinates(geometry, result = []) { if (!geometry) return result; const visit = value => Array.isArray(value[0]) ? value.forEach(visit) : result.push(value); visit(geometry.coordinates); return result; }
  function featurePath(geometry, project) { if (!geometry) return ""; const line = points => points.map((point, index) => `${index ? "L" : "M"}${project(point).join(",")}`).join(" "); if (geometry.type === "Polygon") return geometry.coordinates.map(ring => line(ring) + " Z").join(" "); if (geometry.type === "MultiPolygon") return geometry.coordinates.flatMap(polygon => polygon.map(ring => line(ring) + " Z")).join(" "); if (geometry.type === "LineString") return line(geometry.coordinates); if (geometry.type === "MultiLineString") return geometry.coordinates.map(line).join(" "); return ""; }
  function labelFor(feature) { const p = feature.properties || {}; return p.name || p.mahalle || p.mahalle_key || p.neighborhood || p.unit_id || p.candidate_id || p.ad || p.id || L("app.adsiz_mekansal_kayit"); }
  const mahalleContextCache = new Map();
  function renderMahalleContext(payload) {
    let node = $("#mahalleContext");
    if (!node) { node = document.createElement("p"); node.id = "mahalleContext"; node.className = "mahalle-context-readout"; $("#mahallePanel")?.append(node); }
    if (!payload) { node.textContent = L("app.mahalle_baglami_yuklenemedi"); return; }
    const counts = payload.counts || {}, measurements = payload.measurements || {}, format = value => new Intl.NumberFormat(LOC(), { maximumFractionDigits: 1 }).format(value);
    const parts = [];
    if (Number.isFinite(counts.binalar_ibb)) parts.push(`${format(counts.binalar_ibb)} bina`);
    if (Number.isFinite(counts.yollar_ibb)) parts.push(`${format(counts.yollar_ibb)} yol`);
    if (Number.isFinite(measurements.road_length_km)) parts.push(L("app.km_yol_uzunlugu", { v1: format(measurements.road_length_km) }));
    if (Number.isFinite(counts.park_envanteri)) parts.push(L("app.acik_alan", { v1: format(counts.park_envanteri) }));
    if (Number.isFinite(counts.toplanma_alanlari)) parts.push(L("app.toplanma_alani", { v1: format(counts.toplanma_alanlari) }));
    node.textContent = parts.length ? L("app.sinir_ici_gercek_baglam", { v1: parts.join(" · ") }) : L("app.bu_mahalle_icin_kesisen_yerel");
  }
  async function loadMahalleContext(unitId) {
    if (!unitId) return;
    let node = $("#mahalleContext");
    if (!node) { node = document.createElement("p"); node.id = "mahalleContext"; node.className = "mahalle-context-readout"; $("#mahallePanel")?.append(node); }
    if (mahalleContextCache.has(unitId)) { renderMahalleContext(mahalleContextCache.get(unitId)); return; }
    node.textContent = L("app.sinir_ici_bina_yol_ve");
    try { const payload = await get(`${config.endpoints.mahalleContext}/${encodeURIComponent(unitId)}/context`); mahalleContextCache.set(unitId, payload); renderMahalleContext(payload); } catch (_) { node.textContent = L("app.mahalle_baglami_api_tarafindan_uretilemedi"); }
  }
  function showTooltip(event, text) { const box = $("#scene").getBoundingClientRect(), tip = $("#mapTooltip"); tip.textContent = text; tip.hidden = false; tip.style.left = `${Math.max(10, event.clientX - box.left + 12)}px`; tip.style.top = `${Math.max(44, event.clientY - box.top + 12)}px`; }
  function hideTooltip() { $("#mapTooltip").hidden = true; }
  function isParkLayer(layer) { return ["diri_park_bahceler", "park_envanteri"].includes(layer); }
  function featureCenter(geometry) {
    const points = allCoordinates(geometry);
    if (!points.length) return null;
    return points.reduce((sum, point) => [sum[0] + point[0], sum[1] + point[1]], [0, 0]).map(value => value / points.length);
  }
  function clearParkServicePreview() {
    parkPreviewRequest += 1;
    if (!mapLibre) return;
    if (mapLibre.getLayer("paretiz-park-service-buildings-fill")) mapLibre.removeLayer("paretiz-park-service-buildings-fill");
    if (mapLibre.getLayer("paretiz-park-service-buildings-line")) mapLibre.removeLayer("paretiz-park-service-buildings-line");
    if (mapLibre.getSource("paretiz-park-service-buildings")) mapLibre.removeSource("paretiz-park-service-buildings");
  }
  function renderParkServicePanel(title, props, preview = null) {
    let panel = $("#parkServicePanel");
    if (!panel) {
      panel = document.createElement("section");
      panel.id = "parkServicePanel";
      panel.className = "park-service-panel";
      $("#rightAnalysisDock")?.prepend(panel);
    }
    const area = first(props.area_m2, props.area, props.alani_m2, props.shape_area);
    const demand = preview?.demand;
    panel.replaceChildren();
    panel.hidden = false;
    panel.innerHTML = `<div class="section-title"><h3>${LE("app.park_review_title")}</h3><span class="pill">${LE("app.yerel_vektor")}</span></div><strong class="park-service-name"></strong><div class="park-service-kpis"><div><span>${LE("app.area")}</span><b>${Number.isFinite(Number(area)) ? `${renderNumber(Number(area))} m²` : LE("app.kayitta_yok")}</b></div><div><span>${LE("app.service_candidate_buildings")}</span><b>${preview ? renderNumber(preview.count) : L("app.hesaplaniyor")}</b></div><div><span>${LE("app.building_demand")}</span><b>${preview && demand !== null ? L("app.kisi", { v1: renderNumber(demand) }) : L("app.kayitta_yok")}</b></div></div><p class="hint">${LE("app.park_preview_hint")}</p><div class="park-service-actions"><button class="secondary" id="btnOpenParkAnalysis" type="button">${LE("app.go_spatial_analysis")}</button><button class="btn-text" id="btnClearParkPreview" type="button">${LE("app.clear_preview")}</button></div>`;
    panel.querySelector(".park-service-name").textContent = title || L("app.adsiz_park");
    $("#btnOpenParkAnalysis")?.addEventListener("click", () => {
      const analytics = $("#analyticsPanel");
      if (analytics) { analytics.hidden = false; analytics.scrollIntoView({ behavior: "smooth", block: "start" }); }
    });
    $("#btnClearParkPreview")?.addEventListener("click", () => { clearParkServicePreview(); panel.hidden = true; });
  }
  async function previewParkServiceBuildings(title, props, geometry) {
    const center = featureCenter(geometry);
    if (!center) return;
    const requestId = ++parkPreviewRequest;
    renderParkServicePanel(title, props);
    const latitudePad = 0.008, longitudePad = latitudePad / Math.max(.2, Math.cos(center[1] * Math.PI / 180));
    const bbox = [center[0] - longitudePad, center[1] - latitudePad, center[0] + longitudePad, center[1] + latitudePad].join(",");
    try {
      const page = await get(`${config.endpoints.mapLayer}/binalar_ibb?limit=650&bbox=${encodeURIComponent(bbox)}`);
      if (requestId !== parkPreviewRequest) return;
      const features = page?.features?.features || [];
      const selected = features.filter(feature => {
        const point = featureCenter(feature.geometry);
        if (!point) return false;
        const dx = (point[0] - center[0]) * 111320 * Math.cos(center[1] * Math.PI / 180);
        const dy = (point[1] - center[1]) * 111320;
        return Math.hypot(dx, dy) <= 800;
      });
      const demandFields = ["population", "pop_total", "demand", "demand_total", "nufus"];
      const demandValues = selected.map(feature => Number(first(...demandFields.map(key => feature.properties?.[key])))).filter(Number.isFinite);
      const demand = demandValues.length ? demandValues.reduce((sum, value) => sum + value, 0) : null;
      renderParkServicePanel(title, props, { count: selected.length, demand });
      if (requestId !== parkPreviewRequest) return;
      if (mapLibre?.getLayer("paretiz-park-service-buildings-fill")) mapLibre.removeLayer("paretiz-park-service-buildings-fill");
      if (mapLibre?.getLayer("paretiz-park-service-buildings-line")) mapLibre.removeLayer("paretiz-park-service-buildings-line");
      if (mapLibre?.getSource("paretiz-park-service-buildings")) mapLibre.removeSource("paretiz-park-service-buildings");
      if (!mapLibre || !selected.length) return;
      mapLibre.addSource("paretiz-park-service-buildings", { type: "geojson", data: { type: "FeatureCollection", features: selected } });
      mapLibre.addLayer({ id: "paretiz-park-service-buildings-fill", type: "fill", source: "paretiz-park-service-buildings", paint: { "fill-color": "#a855f7", "fill-opacity": .52 } });
      mapLibre.addLayer({ id: "paretiz-park-service-buildings-line", type: "line", source: "paretiz-park-service-buildings", paint: { "line-color": "#f5d0fe", "line-width": 1.2, "line-opacity": .95 } });
      if (!parkPreviewClickBound) {
        mapLibre.on("click", "paretiz-park-service-buildings-fill", event => {
          const building = event.features?.[0];
          if (building) selectSpatialObject(labelFor(building), building.properties || {}, "binalar_ibb", building.geometry);
        });
        parkPreviewClickBound = true;
      }
    } catch (error) {
      if (requestId !== parkPreviewRequest) return;
      renderParkServicePanel(title, props, { count: 0, demand: null });
      console.warn("park service preview unavailable:", error);
    }
  }
  function selectSpatialObject(title, props = {}, layer = "", geometry = null) {
    if (window.PARETIZ.ext?.isDrawing?.()) return; // clicks while an ext tool draws a zone are vertices, not selections
    selectedFeature = { type: "Feature", properties: props, geometry, layer };
    document.dispatchEvent(new CustomEvent("paretiz:select", { detail: { title, properties: props, layer, geometry } }));
    $("#selectionTitle").textContent = title || L("app.adsiz_mekansal_kayit");
    const spec = layerCatalog.find(item => item.id === layer);
    const sourceInfo = props.source || spec?.source || (layer ? L("app.katmani", { layer }) : L("app.yerel_vektor"));
    const dateInfo = props.osm_timestamp || props.date || props.timestamp || props.yil || null;
    const idInfo = props.candidate_id || props.unit_id || props.osm_id || props.id || null;
    const metaParts = [];
    if (idInfo) metaParts.push(`ID: ${idInfo}`);
    metaParts.push(L("app.kaynak", { sourceInfo }));
    if (dateInfo) metaParts.push(`Tarih: ${dateInfo}`);
    metaParts.push("CRS: EPSG:5253 analitik / EPSG:4326 web");
    $("#selectionMeta").textContent = metaParts.join(" · ");
    const attributes = $("#selectionProperties"); attributes.replaceChildren(); Object.entries(props).forEach(([key, value]) => { if (value === null || value === undefined || typeof value === "object") return; const row = document.createElement("div"), keyNode = document.createElement("b"), valueNode = document.createElement("span"); row.className = "property-row"; keyNode.textContent = key; valueNode.textContent = typeof value === "number" ? renderNumber(value) : String(value); row.append(keyNode, valueNode); attributes.append(row); });
    $("#mapSelection").hidden = false;
    $("#mahalleLayer").textContent = layer || L("app.vektor");
    if (isParkLayer(layer)) previewParkServiceBuildings(title, props, geometry);
    else { clearParkServicePreview(); const parkPanel = $("#parkServicePanel"); if (parkPanel) parkPanel.hidden = true; }
    if (layer === "mahalle" || props.mahalle_key || props.unit_id) {
      loadMahalleContext(props.unit_id || props.mahalle_key || props.mahalle);
      const selectedUnit = props.unit_id || props.mahalle_key || props.mahalle; if (selectedUnit) { const url = new URL(window.location.href); url.searchParams.set("mahalle", selectedUnit); window.history.replaceState({}, "", url); }
      $("#mahalleTitle").textContent = title;
      $("#mahallePopulation").textContent = renderNumber(first(props.pop_total, props.pop_total_2024, props.population));
      $("#mahalleDensity").textContent = renderNumber(first(props.pop_density_per_km2, props.density, props.road_density));
      $("#mahalleEvidence").textContent = L("app.yerel_kayit");
      $("#mahalleNote").textContent = L("app.mahalle_secimi_aktif_bina_yol");
      const coverage = Number(props.building_coverage), elderly = Number(props.elderly_65_plus_share);
      const accessBar = $("#accessBar"), vulnerabilityBar = $("#vulnerabilityBar");
      const accessValue = $("#accessValue"), vulnerabilityValue = $("#vulnerabilityValue");
      if (accessBar) accessBar.style.width = Number.isFinite(coverage) ? `${Math.max(0, Math.min(100, coverage * (coverage <= 1 ? 100 : 1)))}%` : "0%";
      if (vulnerabilityBar) vulnerabilityBar.style.width = Number.isFinite(elderly) ? `${Math.max(0, Math.min(100, elderly * (elderly <= 1 ? 100 : 1)))}%` : "0%";
      if (accessValue) accessValue.textContent = Number.isFinite(coverage) ? `${renderNumber(coverage * (coverage <= 1 ? 100 : 1))}%` : L("app.veri_yok");
      if (vulnerabilityValue) vulnerabilityValue.textContent = Number.isFinite(elderly) ? `${renderNumber(elderly * (elderly <= 1 ? 100 : 1))}%` : L("app.veri_yok");
    }
  }
  function flyToFeature(feature) {
    if (!mapLibre || !feature?.geometry) return;
    const coordinates = allCoordinates(feature.geometry), xs = coordinates.map(point => point[0]), ys = coordinates.map(point => point[1]);
    if (!coordinates.length) return;
    const center = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...ys) + Math.max(...ys)) / 2];
    mapLibre.flyTo({ center, zoom: Math.max(13, mapLibre.getZoom()), pitch: mapLibre.getPitch(), duration: 650 });
  }
  function downloadChartCsv(label, rows, unit) {
    if (!rows || !rows.length) return;
    const header = [L("app.sira"), L("app.mahalle"), L("app.ilce"), L("app.deger", { unit })];
    const csvRows = [header.join(",")];
    rows.forEach(row => {
      const line = [
        row.rank ?? "",
        `"${String(row.mahalle || row.unit_id || "").replace(/"/g, '""')}"`,
        `"${String(row.ilce || "").replace(/"/g, '""')}"`,
        `"${row.value ?? ""}"`
      ];
      csvRows.push(line.join(","));
    });
    const blob = new Blob(["\uFEFF" + csvRows.join("\r\n")], { type: "text/csv;charset=utf-8;" });
    const link = document.createElement("a");
    const safeLabel = String(label || "grafik").toLowerCase().replace(/[^a-z0-9_-]+/gi, "_");
    link.href = URL.createObjectURL(blob);
    link.download = `paretiz-${safeLabel}-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(link.href);
  }
  function renderMetricCharts(payloads) {
    let panel = $("#metricCharts");
    if (!panel) { panel = document.createElement("article"); panel.id = "metricCharts"; panel.className = "insight-card insight-wide metric-charts-card"; $("#dashboardPanel")?.append(panel); }
    if (!panel.isConnected) return;
    panel.replaceChildren();
    const head = document.createElement("div"); head.className = "card-head";
    const title = document.createElement("div"), eyebrow = document.createElement("p"), heading = document.createElement("h3"); eyebrow.className = "eyebrow"; eyebrow.textContent = L("app.gercek_mahalle_karsilastirmasi"); heading.textContent = L("app.mekansal_sinyaller_ayni_olcekte"); title.append(eyebrow, heading); head.append(title); panel.append(head);
    const chartGrid = document.createElement("div"); chartGrid.className = "metric-chart-grid";
    [{ payload: payloads?.[0], get label() { return L("app.nufus"); }, unit: L("app.kisi_2") }, { payload: payloads?.[1], get label() { return L("app.65_nufus_payi"); }, unit: "%" }, { payload: payloads?.[2], get label() { return L("app.ortalama_yol_egimi"); }, unit: "%" }].forEach(spec => {
      const card = document.createElement("div"); card.className = "metric-chart"; card.setAttribute("role", "region"); card.setAttribute("aria-label", L("app.karsilastirma_grafigi", { label: spec.label }));
      const cardHead = document.createElement("div"); cardHead.className = "metric-chart-head";
      const chartTitle = document.createElement("h4"); chartTitle.textContent = spec.label;
      const rows = Array.isArray(spec.payload?.rows) ? spec.payload.rows.slice(0, 5) : [];
      const csvBtn = document.createElement("button"); csvBtn.type = "button"; csvBtn.className = "chart-csv-btn"; csvBtn.textContent = L("app.csv_indir"); csvBtn.title = L("app.siralamasini_csv_olarak_indir", { label: spec.label }); csvBtn.disabled = !rows.length;
      csvBtn.addEventListener("click", () => downloadChartCsv(spec.label, rows, spec.unit));
      cardHead.append(chartTitle, csvBtn); card.append(cardHead);
      const max = Math.max(...rows.map(row => Number(row.value)).filter(Number.isFinite), 0);
      rows.forEach(row => {
        const line = document.createElement("div"); line.className = "metric-chart-row"; const label = document.createElement("span"); label.textContent = row.mahalle || row.unit_id || L("app.adsiz_mahalle"); const value = document.createElement("b"); value.textContent = `${renderNumber(row.value)} ${spec.unit}`;
        const track = document.createElement("div"); track.className = "metric-chart-track"; track.setAttribute("role", "progressbar"); track.setAttribute("aria-valuenow", String(row.value)); track.setAttribute("aria-valuemin", "0"); track.setAttribute("aria-valuemax", String(max)); track.setAttribute("aria-label", `${label.textContent}: ${value.textContent}`);
        const fill = document.createElement("i"); fill.style.width = `${max > 0 ? Math.max(4, Math.min(100, Number(row.value) / max * 100)) : 0}%`; track.append(fill); line.append(label, value, track); card.append(line);
      });
      if (!rows.length) { const empty = document.createElement("p"); empty.className = "metric-chart-empty"; empty.textContent = L("app.bu_metrik_icin_gercek_veri"); card.append(empty); }
      chartGrid.append(card);
    });
    panel.append(chartGrid); const note = document.createElement("p"); note.className = "card-note"; note.textContent = L("app.kaynak_a01_mahalle_ara_urunu"); panel.append(note);
  }
  function renderDashboardOverview(overview, catalog) {
    const items = Array.isArray(overview?.inventory) ? overview.inventory : [];
    const area = items.find(item => String(item.family || "").toLowerCase().includes("çalışma alanı")) || items[0];
    const buildings = items.find(item => String(item.family || "").toLowerCase().includes("bina düzeyi"));
    const roads = catalog?.layers?.find(item => item.id === "yollar_ibb");
    const countFromRows = value => { const parts = String(value || "").split("+").map(item => item.trim()).filter(Boolean); return parts.length ? parts[parts.length - 1] : "—"; };
    if ($("#inventoryMahalle")) $("#inventoryMahalle").textContent = area ? countFromRows(area.rows) : "—";
    if ($("#inventoryBuildings")) $("#inventoryBuildings").textContent = buildings ? countFromRows(buildings.rows) : "—";
    if ($("#inventoryRoads")) $("#inventoryRoads").textContent = roads?.feature_count ? new Intl.NumberFormat(LOC()).format(roads.feature_count) : "—";
  }
  function renderRankings(payload) {
    const body = $("#rankingRows"); body.replaceChildren();
    const rows = Array.isArray(payload?.rows) ? payload.rows : [];
    rows.forEach(row => { const tr = document.createElement("tr"); [row.rank, row.mahalle || row.unit_id, row.ilce, renderNumber(row.value)].forEach(value => { const td = document.createElement("td"); td.textContent = renderValue(value); tr.append(td); }); body.append(tr); });
    if (!rows.length) { const tr = document.createElement("tr"), td = document.createElement("td"); td.colSpan = 4; td.textContent = L("app.siralanabilir_gercek_veri_bulunamadi"); tr.append(td); body.append(tr); }
    $("#rankingNote").textContent = rows.length ? L("app.kaynak_a01_mahalle_ara_urunu_2", { metric: payload.metric }) : L("app.mahalle_siralamasi_api_tarafindan_uretilemedi");
  }
  function renderDataHealth(payload) {
    if (!payload) return;
    $("#readinessNote").textContent = L("app.yerel_vektor_kaynagi_erisilebilir_bu", { available: payload.available, total: payload.total });
  }
  async function loadRankings(metric = $("#rankingMetric")?.value || "pop_total") { const descending = $("#rankingDescending")?.checked !== false; try { renderRankings(await get(`${config.endpoints.mahalleRankings}?metric=${encodeURIComponent(metric)}&limit=8&descending=${descending}`)); } catch (_) { renderRankings(null); } }
  function catalogLayerTotal(layerId) {
    const value = Number(layerCatalog.find(layer => layer.id === layerId)?.feature_count);
    return Number.isFinite(value) ? value : null;
  }
  function layerCountLabel(layerId, runtime = null) {
    const format = value => new Intl.NumberFormat(LOC()).format(value);
    const catalogTotal = catalogLayerTotal(layerId);
    if (runtime?.status === "loading") return L("app.yukleniyor");
    if (runtime?.status === "error") return L("app.hata_yeniden_ac");
    if (runtime?.tiled) {
      const minzoom = TILE_LAYERS[layerId]?.minzoom;
      return `${catalogTotal === null ? "" : `${L("app.count_total", { n: format(catalogTotal) })}\n`}${L("app.count_tiles", { z: minzoom })}`;
    }
    if (Number.isFinite(Number(runtime?.returned))) {
      const visible = L("app.gor", { v1: format(Number(runtime.returned)), v2: runtime.truncated ? "+" : "" });
      return catalogTotal === null ? visible : `${L("app.count_total", { n: format(catalogTotal) })}\n${visible}`;
    }
    return catalogTotal === null ? L("app.count_local") : L("app.count_total", { n: format(catalogTotal) });
  }
  function updateLayerLoadState(layerId, payload) {
    layerRuntimeState.set(layerId, { ...(layerRuntimeState.get(layerId) || {}), ...payload });
    const count = document.querySelector(`#layerList input[data-layer-id="${CSS.escape(layerId)}"]`)?.parentElement?.querySelector(".layer-count");
    if (!count) return;
    if (payload?.status === "loading") { count.textContent = layerCountLabel(layerId, payload); count.dataset.state = "loading"; return; }
    if (payload?.status === "error") { count.textContent = layerCountLabel(layerId, payload); count.dataset.state = "error"; return; }
    if (payload?.tiled) { count.textContent = layerCountLabel(layerId, payload); count.title = L("app.vektor_karo_mvt_yalniz_ekrandaki"); count.dataset.state = "ready"; return; }
    if (Number.isFinite(Number(payload?.returned))) {
      const format = value => new Intl.NumberFormat(LOC()).format(value);
      const catalogTotal = catalogLayerTotal(layerId);
      count.textContent = layerCountLabel(layerId, payload);
      count.title = L("app.katman_toplami_yuklendi_gorunur_bbox", { v1: catalogTotal === null ? "—" : format(catalogTotal), v2: format(payload.returned), v3: format(payload.total ?? payload.returned), v4: payload.truncated ? L("app.at_request_limit") : "" });
      count.dataset.state = "ready";
    }
  }

  // A deterministic cartographic stack.  MapLibre otherwise keeps the most
  // recently loaded GeoJSON on top, which makes layer order depend on click
  // timing rather than on the spatial meaning of the data.
  const LAYER_RENDER_RANK = Object.freeze({
    ilce: 100,
    mahalle: 200,
    grid_150m: 300,
    tehlike_indeksi: 310,
    network_2sfca_250m: 320,
    adalar: 400,
    diri_park_bahceler: 420,
    park_envanteri: 425,
    binalar_ibb: 500,
    yollar_ibb: 600,
    space_syntax_roads: 610,
    toplanma_alanlari: 700
  });
  function renderRankFor(layerId) {
    if (Object.prototype.hasOwnProperty.call(LAYER_RENDER_RANK, layerId)) return LAYER_RENDER_RANK[layerId];
    const spec = layerCatalog.find(item => item.id === layerId);
    if (spec?.kind === "point") return 700;
    if (spec?.kind === "line") return 600;
    return 450;
  }
  function syncMapLayerOrder() {
    if (!mapLibre || !mapReady) return;
    [...mapSources.keys()]
      .sort((a, b) => renderRankFor(a) - renderRankFor(b) || a.localeCompare(b))
      .forEach(layerId => {
        const sourceId = `paretiz-${layerId}`;
        // Move low-to-high: each subsequent layer is guaranteed to be above
        // its predecessor, while analysis/selection overlays added later stay
        // at the top where they remain legible.
        [`${sourceId}-fill`, `${sourceId}-casing`, `${sourceId}-line`, `${sourceId}-circle`]
          .forEach(id => { if (mapLibre.getLayer(id)) mapLibre.moveLayer(id); });
      });
  }

  function roadLaneCountExpression() {
    const rawLanes = ["to-number", ["coalesce",
      ["get", "lanes"],
      ["get", "lane_count"],
      ["get", "SERITSAYISI"],
      ["get", "SERITSAYIS"],
      ["get", "serit"],
      ["/", ["to-number", ["get", "road_width_m"], 7], 3.5],
      2
    ], 2];
    return ["max", 1, ["min", 8, rawLanes]];
  }

  function roadWidthByZoom(extraWidth = 0) {
    const lanes = roadLaneCountExpression();
    const atZoom = factor => {
      const value = ["*", lanes, factor];
      return extraWidth ? ["+", value, extraWidth] : value;
    };
    // DİRİ cartography: real lane count controls the apparent carriageway;
    // zoom only changes its screen scale. Physical width is a fallback when
    // lane attributes are absent, never the default driver.
    return ["interpolate", ["linear"], ["zoom"],
      9, atZoom(0.28),
      12, atZoom(0.72),
      15, atZoom(1.44),
      18, atZoom(3.12)
    ];
  }

  function tileUrl(layerId) {
    return `${window.location.origin}${config.apiBaseUrl}/map/tiles/${encodeURIComponent(layerId)}/{z}/{x}/{y}.pbf`;
  }
  function addTileLayer(layerId) {
    if (!mapLibre) return;
    if (!mapReady) { pendingTileLayers.add(layerId); return; }
    const spec = TILE_LAYERS[layerId];
    const sourceId = `paretiz-${layerId}`;
    if (!mapLibre.getSource(sourceId)) {
      mapLibre.addSource(sourceId, { type: "vector", tiles: [tileUrl(layerId)], minzoom: spec.minzoom, maxzoom: spec.maxzoom, attribution: L("app.ibb_yerel_salt_okunur") });
    }
    const base = { source: sourceId, "source-layer": layerId };
    if (layerId === "yollar_ibb") {
      if (!mapLibre.getLayer(`${sourceId}-casing`)) mapLibre.addLayer({ id: `${sourceId}-casing`, type: "line", ...base,
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": "rgba(34, 51, 56, .66)", "line-width": roadWidthByZoom(1.4), "line-opacity": ["interpolate", ["linear"], ["zoom"], 9, .34, 13, .62, 16, .82] } });
      if (!mapLibre.getLayer(`${sourceId}-line`)) mapLibre.addLayer({ id: `${sourceId}-line`, type: "line", ...base,
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": ["case", ["<=", ["coalesce", ["to-number", ["get", "hierarchy_rank"]], 9], 3], "#f7f4eb", "#e9ddc5"],
                 "line-width": roadWidthByZoom(), "line-opacity": ["interpolate", ["linear"], ["zoom"], 9, .55, 12, .78, 16, .94] } });
    } else if (!mapLibre.getLayer(`${sourceId}-fill`)) {
      mapLibre.addLayer({ id: `${sourceId}-fill`, type: "fill-extrusion", ...base,
        paint: { "fill-extrusion-color": "#e9aa56", "fill-extrusion-opacity": 0.72,
                 "fill-extrusion-height": extrusionActive ? ["coalesce", ["to-number", ["get", "b_height"]], 12] : 0, "fill-extrusion-base": 0 } });
    }
    const clickable = mapLibre.getLayer(`${sourceId}-fill`) ? `${sourceId}-fill` : `${sourceId}-line`;
    if (!mapSources.has(layerId)) {
      mapLibre.on("click", clickable, event => {
        const feature = event.features?.[0];
        if (feature) selectSpatialObject(labelFor(feature), feature.properties || {}, layerId, feature.geometry);
      });
      mapLibre.on("mouseenter", clickable, () => { mapLibre.getCanvas().style.cursor = "pointer"; });
      mapLibre.on("mouseleave", clickable, () => { mapLibre.getCanvas().style.cursor = ""; });
    }
    mapSources.set(layerId, { tiled: true });
    syncMapLayerOrder();
    updateLayerLoadState(layerId, { status: "ready", tiled: true });
  }

  function addMapLibreLayer(layerId, geojson) {
    if (!mapLibre || !geojson) return;
    const rawFeatures = Array.isArray(geojson.features)
      ? geojson.features
      : (Array.isArray(geojson.features?.features)
        ? geojson.features.features
        : (Array.isArray(geojson) ? geojson : []));
    if (!mapReady) { pendingMapLayers.set(layerId, { type: "FeatureCollection", features: rawFeatures }); return; }
    
    const sourceId = `paretiz-${layerId}`;
    const data = { type: "FeatureCollection", features: rawFeatures };
    const existingSource = mapLibre.getSource(sourceId);
    if (existingSource) {
      existingSource.setData(data);
      const spec = layerCatalog.find(item => item.id === layerId) || {};
      const rendered = layerId === "yollar_ibb"
        ? mapLibre.getLayer(`${sourceId}-casing`) && mapLibre.getLayer(`${sourceId}-line`)
        : spec.kind === "point" || layerId === "toplanma_alanlari"
          ? mapLibre.getLayer(`${sourceId}-circle`)
          : spec.kind === "line" || layerId === "space_syntax_roads"
            ? mapLibre.getLayer(`${sourceId}-line`)
            : mapLibre.getLayer(`${sourceId}-fill`);
      if (rendered) {
        mapSources.set(layerId, data);
        syncMapLayerOrder();
        updateLayerLoadState(layerId, { status: "ready", returned: rawFeatures.length, total: geojson.total ?? rawFeatures.length, truncated: Boolean(geojson.truncated) });
        return;
      }
    }
    if (mapLibre.getLayer(`${sourceId}-fill`)) mapLibre.removeLayer(`${sourceId}-fill`);
    if (mapLibre.getLayer(`${sourceId}-casing`)) mapLibre.removeLayer(`${sourceId}-casing`);
    if (mapLibre.getLayer(`${sourceId}-line`)) mapLibre.removeLayer(`${sourceId}-line`);
    if (mapLibre.getLayer(`${sourceId}-circle`)) mapLibre.removeLayer(`${sourceId}-circle`);

    // GeoJSON sources are internally tiled and simplified by MapLibre. The
    // tighter tolerance for roads preserves their shape; broad thematic areas
    // receive a slightly larger tolerance for a responsive DİRİ-like view.
    if (!existingSource) {
      mapLibre.addSource(sourceId, {
        type: "geojson",
        data,
        buffer: layerId === "yollar_ibb" ? 96 : 64,
        tolerance: layerId === "yollar_ibb" ? 0.15 : 0.45,
        maxzoom: layerId === "yollar_ibb" ? 16 : 14
      });
    }

    const spec = layerCatalog.find(item => item.id === layerId) || {};
    const colors = {
      mahalle: "#69d8c8",
      ilce: "#d8eee8",
      binalar_ibb: "#e9aa56",
      yollar_ibb: "#9fb9b5",
      space_syntax_roads: "#38bdf8",
      diri_park_bahceler: "#43b86b",
      toplanma_alanlari: "#ef6f61",
      park_envanteri: "#79d88a",
      tehlike_indeksi: "#e77b70",
      grid_150m: "#8eaaa5",
      network_2sfca_250m: "#34d399",
      adalar: "#d8c29b"
    };
    const color = colors[layerId] || "#69d8c8";

    if (layerId === "yollar_ibb") {
      const roadWidth = roadWidthByZoom();
      mapLibre.addLayer({
        id: `${sourceId}-casing`,
        type: "line",
        source: sourceId,
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": "rgba(34, 51, 56, .66)",
          "line-width": roadWidthByZoom(1.4),
          "line-opacity": ["interpolate", ["linear"], ["zoom"], 9, .34, 13, .62, 16, .82]
        }
      });
      mapLibre.addLayer({
        id: `${sourceId}-line`,
        type: "line",
        source: sourceId,
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": ["case", [">=", ["coalesce", ["to-number", ["get", "hierarchy_rank"]], 9], 7], "#f7f4eb", "#e9ddc5"],
          "line-width": roadWidth,
          "line-opacity": ["interpolate", ["linear"], ["zoom"], 9, .55, 12, .78, 16, .94]
        }
      });
    } else if (spec.kind === "line" || layerId === "space_syntax_roads") {
      const lineWidth = layerId === "space_syntax_roads"
        ? ["interpolate", ["linear"], ["zoom"], 9, 1.0, 14, 3.2]
        : ["interpolate", ["linear"], ["zoom"], 9, 0.6, 14, 2.2];
      mapLibre.addLayer({
        id: `${sourceId}-line`,
        type: "line",
        source: sourceId,
        paint: { "line-color": color, "line-opacity": 0.85, "line-width": lineWidth }
      });
    } else if (spec.kind === "point" || layerId === "toplanma_alanlari") {
      mapLibre.addLayer({
        id: `${sourceId}-circle`,
        type: "circle",
        source: sourceId,
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 3.5, 15, 8],
          "circle-color": color,
          "circle-stroke-color": "#fff",
          "circle-stroke-width": 1.4,
          "circle-opacity": 0.92
        }
      });
    } else if (layerId === "binalar_ibb") {
      const heightField = "b_height";
      mapLibre.addLayer({
        id: `${sourceId}-fill`,
        type: "fill-extrusion",
        source: sourceId,
        paint: {
          "fill-extrusion-color": color,
          "fill-extrusion-opacity": 0.72,
          "fill-extrusion-height": extrusionActive ? ["coalesce", ["to-number", ["get", heightField]], 12] : 0,
          "fill-extrusion-base": 0
        }
      });
    } else {
      mapLibre.addLayer({
        id: `${sourceId}-fill`,
        type: "fill",
        source: sourceId,
        paint: { "fill-color": color, "fill-opacity": layerId === "mahalle" ? 0.08 : 0.22, "fill-outline-color": color }
      });
      mapLibre.addLayer({
        id: `${sourceId}-line`,
        type: "line",
        source: sourceId,
        paint: { "line-color": color, "line-opacity": 0.65, "line-width": layerId === "mahalle" ? 1.2 : 0.8 }
      });
    }

    const clickable = mapLibre.getLayer(`${sourceId}-circle`) ? `${sourceId}-circle` : mapLibre.getLayer(`${sourceId}-fill`) ? `${sourceId}-fill` : `${sourceId}-line`;
    mapLibre.on("click", clickable, event => {
      const feature = event.features?.[0];
      if (feature) {
        selectSpatialObject(labelFor(feature), feature.properties || {}, layerId, feature.geometry);
        flyToFeature(feature);
      }
    });
    mapLibre.on("mouseenter", clickable, () => { mapLibre.getCanvas().style.cursor = "pointer"; });
    mapLibre.on("mouseleave", clickable, () => { mapLibre.getCanvas().style.cursor = ""; });
    mapSources.set(layerId, data);
    syncMapLayerOrder();
    updateLayerLoadState(layerId, { status: "ready", returned: rawFeatures.length, total: geojson.total ?? rawFeatures.length, truncated: Boolean(geojson.truncated) });
  }

  function wgs84ToTurefTM27(lng, lat) {
    const a = 6378137.0, f = 1.0 / 298.257222101, b = a * (1.0 - f);
    const e2 = (a*a - b*b) / (a*a), ep2 = (a*a - b*b) / (b*b), k0 = 1.0;
    const lon0 = 27.0 * Math.PI / 180.0;
    const phi = lat * Math.PI / 180.0, lam = lng * Math.PI / 180.0, dLam = lam - lon0;
    const sinPhi = Math.sin(phi), cosPhi = Math.cos(phi), tanPhi = Math.tan(phi);
    const N = a / Math.sqrt(1.0 - e2 * sinPhi * sinPhi);
    const T = tanPhi * tanPhi, C = ep2 * cosPhi * cosPhi, A = cosPhi * dLam;
    const e4 = e2 * e2, e6 = e4 * e2;
    const M = a * ((1.0 - e2/4.0 - 3.0*e4/64.0 - 5.0*e6/256.0)*phi - (3.0*e2/8.0 + 3.0*e4/32.0 + 45.0*e6/1024.0)*Math.sin(2.0*phi) + (15.0*e4/256.0 + 45.0*e6/1024.0)*Math.sin(4.0*phi) - (35.0*e6/3072.0)*Math.sin(6.0*phi));
    const easting = 500000.0 + k0 * N * (A + (1.0 - T + C) * Math.pow(A, 3) / 6.0 + (5.0 - 18.0*T + T*T + 72.0*C - 58.0*ep2) * Math.pow(A, 5) / 120.0);
    const northing = k0 * (M + N * tanPhi * (Math.pow(A, 2) / 2.0 + (5.0 - T + 9.0*C + 4.0*C*C) * Math.pow(A, 4) / 24.0 + (61.0 - 58.0*T + T*T + 600.0*C - 330.0*ep2) * Math.pow(A, 6) / 720.0));
    return { easting, northing };
  }

  // Offline fallback: if the remote raster basemap keeps failing, switch to the local style (no external tiles).
  function attachBasemapFallback() {
    let remoteTileErrors = 0;
    mapLibre.on("error", event => {
      const sourceId = event?.sourceId || event?.source?.id;
      if (!["satellite", "positron", "dark", "osm", "topo"].includes(sourceId)) return;
      remoteTileErrors += 1;
      if (remoteTileErrors === 4) {
        const local = document.querySelector("input[name=basemap][value=local]");
        if (local && !local.checked) { local.checked = true; local.dispatchEvent(new Event("change")); }
        showApiError(L("app.uzak_altlik_karolari_yuklenemedi_yerel"));
      }
    });
  }
  function setBasemap(val) {
    if (!mapLibre) return;
    ["dark-base", "positron-base", "satellite-base", "osm-base", "topo-base"].forEach(layerId => {
      if (mapLibre.getLayer(layerId)) mapLibre.setLayoutProperty(layerId, "visibility", layerId === `${val}-base` ? "visible" : "none");
    });
    window.PARETIZ.localBasemapLayerIds().forEach(layerId => {
      if (mapLibre.getLayer(layerId)) mapLibre.setLayoutProperty(layerId, "visibility", val === "local" ? "visible" : "none");
    });
  }
  document.addEventListener("paretiz:theme", event => {
    if (mapLibre && mapReady) window.PARETIZ.recolorLocalBasemap(mapLibre, event.detail.theme);
  });

  function initMapLibre() {
    if (!window.maplibregl || mapLibre) return;
    const mapContainer = document.getElementById("maplibre") ? "maplibre" : "mapLibre";
    mapLibre = new window.maplibregl.Map({
      container: mapContainer,
      center: [27.142, 38.423],
      zoom: 11.4,
      pitch: 40,
      bearing: -10,
      attributionControl: true,
      style: {
        version: 8,
        sources: {
          // CARTO's keyless basemaps return an "API key required" watermark (DİRİ note 30.09.2026);
          // the light/dark canvases are served by Esri as in DİRİ.
          positron: {
            type: "raster",
            tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"],
            tileSize: 256,
            maxzoom: 16,
            attribution: "© Esri, HERE, Garmin, © OpenStreetMap"
          },
          dark: {
            type: "raster",
            tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"],
            tileSize: 256,
            maxzoom: 16,
            attribution: "© Esri, HERE, Garmin, © OpenStreetMap"
          },
          ...window.PARETIZ.localBasemapSources(),
          osm: {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            attribution: "© OpenStreetMap contributors"
          },
          satellite: {
            type: "raster",
            tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
            tileSize: 256,
            attribution: "© Esri World Imagery"
          },
          topo: {
            type: "raster",
            tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}"],
            tileSize: 256,
            attribution: "© Esri World Topo"
          },
          "global-terrain-dem": {
            type: "raster-dem",
            tiles: ["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"],
            encoding: "terrarium",
            tileSize: 256,
            maxzoom: 15
          }
        },
        layers: [
          ...window.PARETIZ.localBasemapLayers(document.documentElement.dataset.theme, "none"),
          { id: "positron-base", type: "raster", source: "positron", layout: { visibility: "none" } },
          { id: "dark-base", type: "raster", source: "dark", layout: { visibility: "none" } },
          { id: "osm-base", type: "raster", source: "osm", layout: { visibility: "none" } },
          { id: "satellite-base", type: "raster", source: "satellite", layout: { visibility: "visible" } },
          { id: "topo-base", type: "raster", source: "topo", layout: { visibility: "none" } }
        ]
      }
    });
    attachBasemapFallback();
    window.__paretizTest = Object.freeze({
      basemapVisibility() {
        return Object.fromEntries(["local-bg", "satellite-base", "positron-base"].map(id => [id, mapLibre.getLayer(id) ? mapLibre.getLayoutProperty(id, "visibility") || "visible" : null]));
      },
      projectLngLat(lngLat) {
        const point = mapLibre.project(lngLat);
        const box = mapLibre.getContainer().getBoundingClientRect();
        return { x: box.left + point.x, y: box.top + point.y };
      },
      getPaintProperty(layerId, property) {
        return mapLibre.getPaintProperty(layerId, property);
      },
      setView({ center, zoom, pitch = 0, bearing = 0 }) {
        mapLibre.jumpTo({ center, zoom, pitch, bearing });
      },
      getRenderedRoadLaneCounts() {
        const layerId = "paretiz-yollar_ibb-line";
        if (!mapLibre.getLayer(layerId)) return [];
        return mapLibre.queryRenderedFeatures({ layers: [layerId] })
          .map(feature => Number(
            feature.properties?.lanes
            ?? feature.properties?.lane_count
            ?? feature.properties?.SERITSAYISI
            ?? feature.properties?.SERITSAYIS
            ?? feature.properties?.serit
            ?? (Number(feature.properties?.road_width_m) / 3.5)
            ?? 2
          ))
          .filter(Number.isFinite);
      },
      getRenderedBuildingCount() {
        const layerId = "paretiz-binalar_ibb-fill";
        if (!mapLibre.getLayer(layerId)) return 0;
        return mapLibre.queryRenderedFeatures({ layers: [layerId] }).length;
      },
      getCamera() {
        const center = mapLibre.getCenter();
        return { center: [center.lng, center.lat], zoom: mapLibre.getZoom(), pitch: mapLibre.getPitch() };
      }
    });

    mapLibre.addControl(new window.maplibregl.ScaleControl({ maxWidth: 140, unit: "metric" }), "bottom-right");
    
    const scene = $("#scene");
    if (scene && window.ResizeObserver) {
      new ResizeObserver(() => mapLibre?.resize()).observe(scene);
    }

    const updateReadout = (lngLat) => {
      const center = lngLat || mapLibre.getCenter();
      const { easting, northing } = wgs84ToTurefTM27(center.lng, center.lat);
      const c5253 = $("#coord5253"), c4326 = $("#coord4326");
      if (c5253) c5253.textContent = `E: ${new Intl.NumberFormat(LOC(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(easting)} m · N: ${new Intl.NumberFormat(LOC(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(northing)} m`;
      if (c4326) c4326.textContent = `${center.lng.toFixed(4)}°${L("app.dir_e")} · ${center.lat.toFixed(4)}°${L("app.dir_n")} · z${mapLibre.getZoom().toFixed(1)} · p${Math.round(mapLibre.getPitch())}°`;
    };
    mapLibre.on("move", () => updateReadout());
    mapLibre.on("mousemove", (e) => updateReadout(e.lngLat));

    window.PARETIZ.getMap = () => mapLibre;
    mapLibre.on("load", () => {
      mapReady = true;
      document.dispatchEvent(new CustomEvent("paretiz:map-ready", { detail: { map: mapLibre } }));
      pendingMapLayers.forEach((data, layerId) => addMapLibreLayer(layerId, data));
      pendingMapLayers.clear();
      pendingTileLayers.forEach(layerId => addTileLayer(layerId));
      pendingTileLayers.clear();
      updateReadout();
      mapLibre.resize();
      const emptyState = $("#emptyState");
      if (emptyState) emptyState.hidden = true;
      const svg = $("#mapSvg");
      if (svg) svg.hidden = true;
      $("#sceneDataState").textContent = L("app.3b_harita_motoru_hazir_esri");
      setupMapRouteClick();
      setupMapAccessibilityClick();
      setupMeasurementTool();
      setupBottomRightControls();
    });
  }
  function drawMap(studyArea, createCandidates, upgradeCandidates) {
    initMapLibre();
    if (typeof installMapExportControl === "function") installMapExportControl();
    if (mapLibre && !mapMoveBound) {
      mapMoveBound = true;
      mapLibre.on("moveend", scheduleMapDataRefresh);
      // The first fit/boundary movement can finish before the listener is
      // registered. Trigger the same extent refresh once explicitly.
      scheduleMapDataRefresh();
    }
    const studyFeatures = featureCollections(studyArea).flatMap(collection => collection.features || []), candidates = [...featureCollections(createCandidates).flatMap(c => c.features || []).map(feature => ({ feature, kind: "create" })), ...featureCollections(upgradeCandidates).flatMap(c => c.features || []).map(feature => ({ feature, kind: "upgrade" }))], coordinates = [...studyFeatures, ...candidates.map(item => item.feature)].flatMap(feature => allCoordinates(feature.geometry));
    if (!coordinates.length) return;
    const xs = coordinates.map(point => point[0]), ys = coordinates.map(point => point[1]), minX = Math.min(...xs), maxX = Math.max(...xs), minY = Math.min(...ys), maxY = Math.max(...ys), pad = 34, scale = Math.min((760 - pad * 2) / Math.max(maxX - minX, 1e-9), (540 - pad * 2) / Math.max(maxY - minY, 1e-9)), project = ([x, y]) => [pad + (x - minX) * scale, 540 - pad - (y - minY) * scale], svg = $("#mapSvg");
    if (svg) {
      svg.innerHTML = ""; mapHasHeightMetric = studyFeatures.some(feature => { const p = feature.properties || {}; return ["height", "height_metric", "elevation", "value"].some(key => Number.isFinite(Number(p[key]))); });
      studyFeatures.forEach((feature, index) => { const shape = document.createElementNS(svgNs, "path"), props = feature.properties || {}, isNeighborhood = /mahalle|neighbo(u)?rhood/i.test(String(props.layer || props.kind || props.type || "")) || index > 0, select = () => { svg.querySelectorAll(".neighborhood.selected").forEach(item => item.classList.remove("selected")); shape.classList.add("selected"); const state = $("#sceneDataState"); if (state) state.textContent = L("app.secili_mahalle", { v1: labelFor(feature) }); selectSpatialObject(labelFor(feature), props, isNeighborhood ? "mahalle" : "fur", feature.geometry); }; shape.setAttribute("d", featurePath(feature.geometry, project)); shape.setAttribute("class", isNeighborhood ? "neighborhood" : "area"); shape.setAttribute("tabindex", "0"); shape.setAttribute("role", "button"); shape.setAttribute("aria-label", labelFor(feature)); shape.addEventListener("pointerenter", event => showTooltip(event, labelFor(feature))); shape.addEventListener("pointermove", event => showTooltip(event, labelFor(feature))); shape.addEventListener("pointerleave", hideTooltip); shape.addEventListener("click", select); shape.addEventListener("keydown", event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); } }); svg.append(shape); });
      candidates.forEach(({ feature, kind }) => { const vertices = allCoordinates(feature.geometry); if (!vertices.length) return; const coords = vertices.reduce((sum, vertex) => [sum[0] + vertex[0], sum[1] + vertex[1]], [0, 0]).map(value => value / vertices.length); const [cx, cy] = project(coords), point = document.createElementNS(svgNs, "circle"); point.setAttribute("cx", cx); point.setAttribute("cy", cy); point.setAttribute("r", "4"); point.setAttribute("class", `candidate-point candidate-${kind}`); point.setAttribute("tabindex", "0"); point.setAttribute("role", "img"); point.setAttribute("aria-label", L("app.adayi", { kind, v2: labelFor(feature) })); point.addEventListener("pointerenter", event => showTooltip(event, L("app.adayi_2", { kind, v2: labelFor(feature) }))); point.addEventListener("pointerleave", hideTooltip); point.addEventListener("click", () => selectSpatialObject(L("app.adayi_3", { v1: kind === "create" ? "Create" : "Upgrade" }), feature.properties || {}, kind, feature.geometry)); svg.append(point); });
      svg.hidden = mapLibre !== null;
    }
    const emptyState = $("#emptyState"); if (emptyState) emptyState.hidden = true;
    const sceneState = $("#sceneDataState"); if (sceneState) sceneState.textContent = mapLibre ? L("app.esri_uydu_yerel_vektorler_yukleniyor") : L("app.gercek_calisma_alani_geometrisi_yuklendi");
  }
  const SAVED_LAYERS_KEY = "paretiz_visible_layers";
  function getSavedLayers() {
    try { const saved = localStorage.getItem(SAVED_LAYERS_KEY); return saved ? JSON.parse(saved) : null; } catch (_) { return null; }
  }
  function saveVisibleLayers(layerIds) {
    try { localStorage.setItem(SAVED_LAYERS_KEY, JSON.stringify(layerIds)); } catch (_) {}
  }
  function initializeActiveLayers() {
    if (activeLayersInitialized) return;
    const savedRaw = getSavedLayers();
    // Start with a legible planning base. High-density point layers are explicit
    // analyst choices; enabling them by default obscured the map and its hierarchy.
    const defaults = ["mahalle", "diri_park_bahceler"];
    const selected = Array.isArray(savedRaw) ? savedRaw : defaults;
    selected.forEach(id => {
      if (id === "park_envanteri") {
        activeLayerIds.add("diri_park_bahceler");
        activeLayerIds.add("toplanma_alanlari");
      } else activeLayerIds.add(id);
    });
    activeLayersInitialized = true;
  }
  function setLayerActive(layerId, active) {
    if (active) activeLayerIds.add(layerId); else activeLayerIds.delete(layerId);
    saveVisibleLayers([...activeLayerIds]);
    document.querySelectorAll(`#layerList input[data-layer-id="${CSS.escape(layerId)}"]`).forEach(input => { input.checked = active; });
  }
  const LAYER_GROUPS = { "İdari": "layergroup.admin", "Yapı ve ulaşım": "layergroup.buildings_transport", "Analiz": "layergroup.analysis", "Mülkiyet": "layergroup.ownership",
    "Park ve erişim": "layergroup.parks_access", "Risk": "layergroup.risk", "Kaynak arşivi": "layergroup.source_archive", "Yerel çalışma": "layergroup.local_study" };
  /** Layer titles come from the string table by id; server titles (Turkish) are the fallback for unknown layers. */
  function layerTitle(layer) {
    const discoveredSource = /^Kaynak · (.+)$/.exec(layer.title || "");
    if (discoveredSource) return L("layer.discovered", { name: discoveredSource[1] });
    return L(`layer.${layer.id}`, { fallback: layer.title || layer.id });
  }
  function groupLabel(group) { return LAYER_GROUPS[group] ? L(LAYER_GROUPS[group]) : group; }
  function renderLayerCatalog(catalog) {
    if (Array.isArray(catalog?.layers)) {
      const discovered = new Map(catalog.layers.map(layer => [layer.id, layer]));
      layerCatalog = PINNED_LOCAL_LAYERS.map(layer => { const api = discovered.get(layer.id) || {}; return { ...layer, ...api, title: layerTitle({ ...layer, ...api }), group: groupLabel(api.group || layer.group) }; });
    }
    const list = $("#layerList");
    if (!list) return;
    initializeActiveLayers();
    list.replaceChildren();
    const filter = $("#layerSearch")?.value?.trim().toLocaleLowerCase("tr-TR") || "";
    layerCatalog.filter(layer => !filter || String(layer.title).toLocaleLowerCase("tr-TR").includes(filter) || String(layer.group).toLocaleLowerCase("tr-TR").includes(filter)).forEach((layer, index) => {
      const label = document.createElement("div"); label.className = "layer-row";
      const input = document.createElement("input"); input.type = "checkbox"; input.dataset.layerId = layer.id;
      input.checked = activeLayerIds.has(layer.id);
      input.disabled = !layer.available;
      const text = document.createElement("span"); text.textContent = layer.title;
      const count = document.createElement("small"); count.className = "layer-count";
      const runtime = layerRuntimeState.get(layer.id);
      count.textContent = layer.available ? layerCountLabel(layer.id, runtime) : L("common.none");
      if (runtime?.status) count.dataset.state = runtime.status;
      const download = document.createElement("button"); download.type = "button"; download.className = "layer-download"; download.textContent = "↓"; download.title = L("app.gorunur_alan_geojson_indir"); download.disabled = !layer.available;
      download.addEventListener("click", event => { event.stopPropagation(); const params = new URLSearchParams({ limit: "10000" }), bbox = mapReady ? osmBbox() : null; if (bbox) params.set("bbox", bbox); const link = document.createElement("a"); link.href = `${config.endpoints.mapLayer}/${encodeURIComponent(layer.id)}/download?${params}`; link.download = `paretiz-${layer.id}.geojson`; document.body.append(link); link.click(); link.remove(); });
      label.append(input, text, count, download); list.append(label);
      input.addEventListener("change", async () => {
        setLayerActive(layer.id, input.checked);
        [`paretiz-${layer.id}-fill`, `paretiz-${layer.id}-casing`, `paretiz-${layer.id}-line`, `paretiz-${layer.id}-circle`]
          .forEach(mapLayerId => { if (mapLibre?.getLayer(mapLayerId)) mapLibre.setLayoutProperty(mapLayerId, "visibility", input.checked ? "visible" : "none"); });
        if (!input.checked) return;
        await loadVectorLayer(layer.id);
      });
      if (input.checked && layer.available && !mapSources.has(layer.id) && !loadingMapLayers.has(layer.id)) loadVectorLayer(layer.id);
    });
  }
  async function refreshLayerCatalog() {
    const button = $("#btnRefreshLayers");
    if (button) { button.disabled = true; button.textContent = L("app.yukleniyor_2"); }
    try {
      const catalog = await get(config.endpoints.mapLayers);
      renderLayerCatalog(catalog);
      renderCatalogTable(catalog);
    } catch (_) {
      renderLayerCatalog({ layers: layerCatalog });
    } finally {
      if (button) { button.disabled = false; button.textContent = "↻ Yenile"; }
    }
  }
  $("#btnRefreshLayers")?.addEventListener("click", refreshLayerCatalog);
  $("#layerSearch")?.addEventListener("input", () => renderLayerCatalog({ layers: layerCatalog }));
  renderLayerCatalog({ layers: layerCatalog });
  function populateMahallePicker(studyArea) {
    const select = $("#mahalleSelect"); if (!select) return;
    const features = featureCollections(studyArea?.mahalle || studyArea).flatMap(collection => collection.features || []).filter(feature => feature.properties?.unit_id || feature.properties?.mahalle_key || feature.properties?.mahalle);
    select.replaceChildren();
    if (!features.length) { const option = document.createElement("option"); option.textContent = L("app.mahalle_verisi_yok"); select.append(option); return; }
    features.forEach(feature => { const props = feature.properties || {}, option = document.createElement("option"); option.value = props.unit_id || props.mahalle_key || props.mahalle; option.textContent = labelFor(feature); option._feature = feature; select.append(option); });
    select.onchange = () => { const feature = select.selectedOptions[0]?._feature; if (feature) { selectSpatialObject(labelFor(feature), feature.properties || {}, "mahalle", feature.geometry); flyToFeature(feature); } };
    const requested = new URLSearchParams(window.location.search).get("mahalle"), requestedOption = [...select.options].find(option => option.value === requested); if (requestedOption) { select.value = requestedOption.value; select.dispatchEvent(new Event("change")); }
  }
  async function loadVectorLayer(layerId, { force = false } = {}) {
    const layer = layerCatalog.find(item => item.id === layerId); if (!layer?.available) return;
    if (TILE_LAYERS[layerId]) { addTileLayer(layerId); return; }
    if (loadingMapLayers.has(layerId)) {
      // A map may be moved again before an earlier BBOX request resolves. Do
      // not drop that newer extent: run one fresh request immediately after.
      if (force) {
        layerRequestVersions.set(layerId, (layerRequestVersions.get(layerId) || 0) + 1);
        queuedMapLayerRefreshes.add(layerId);
      }
      return;
    }
    if (!force && mapSources.has(layerId)) return;
    const requestVersion = (layerRequestVersions.get(layerId) || 0) + 1;
    layerRequestVersions.set(layerId, requestVersion);
    loadingMapLayers.add(layerId);
    updateLayerLoadState(layerId, { status: "loading" });
    try {
      const zoom = mapReady ? mapLibre?.getZoom() || 11 : 11;
      const limit = layerId === "binalar_ibb"
        ? (zoom < 12 ? 2500 : zoom < 13.5 ? 5000 : zoom < 15 ? 7500 : 10000)
        : layerId === "yollar_ibb"
          ? (zoom < 12 ? 1400 : zoom < 14 ? 2800 : 4800)
          : 650;
      const bbox = mapReady ? mapLayerBbox() : null, params = new URLSearchParams({ limit: String(limit) });
      if (bbox) params.set("bbox", bbox);
      const data = await get(`${config.endpoints.mapLayer}/${encodeURIComponent(layerId)}?${params}`);
      // A completed request must not re-enable a layer the user switched off.
      if (activeLayerIds.has(layerId) && layerRequestVersions.get(layerId) === requestVersion) {
        addMapLibreLayer(layerId, data);
      }
    } catch (error) {
      if (layerRequestVersions.get(layerId) === requestVersion) {
        updateLayerLoadState(layerId, { status: "error", message: error?.message || String(error) });
      }
      console.warn(`Layer ${layerId} viewport refresh failed:`, error);
    } finally {
      loadingMapLayers.delete(layerId);
      if (queuedMapLayerRefreshes.delete(layerId)) loadVectorLayer(layerId, { force: true });
    }
  }
  function visibleLocalLayerIds() { initializeActiveLayers(); return [...activeLayerIds]; }
  function scheduleMapDataRefresh() {
    window.clearTimeout(mapMoveTimer);
    mapMoveTimer = window.setTimeout(() => {
      // Tiled layers refresh themselves; only bbox-paged GeoJSON layers would need a refetch here.
      visibleLocalLayerIds().filter(layerId => !TILE_LAYERS[layerId] && ["binalar_ibb", "yollar_ibb"].includes(layerId)).forEach(layerId => loadVectorLayer(layerId, { force: true }));
    }, 700);
  }
  function osmBbox() { if (!mapLibre || !mapReady) return null; const bounds = mapLibre.getBounds(); return [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()].map(value => value.toFixed(5)).join(","); }
  function mapLayerBbox() {
    if (!mapLibre || !mapReady) return null;
    // Fetch a buffered local window, rather than one exact screen rectangle.
    // This prevents a visible gap while the user pans a short distance and the
    // next BBOX request is in flight.
    const bounds = mapLibre.getBounds(), pad = 0.28;
    const width = bounds.getEast() - bounds.getWest(), height = bounds.getNorth() - bounds.getSouth();
    return [
      bounds.getWest() - width * pad,
      bounds.getSouth() - height * pad,
      bounds.getEast() + width * pad,
      bounds.getNorth() + height * pad
    ].map(value => value.toFixed(5)).join(",");
  }
  function setProfileOptions(profiles) {
    const items = Array.isArray(profiles) ? profiles : profiles.items || profiles.profiles || [];
    if (!items.length) return;
    const selects = [$("#pilotProfile"), $("#routeProfile"), $("#routeProfileDrawer"), $("#accessibilityProfile")].filter(Boolean);
    selects.forEach(select => { const selected = select.value; select.innerHTML = ""; items.forEach(profile => { const option = document.createElement("option"); option.value = profile.id; option.textContent = profile.label_tr || profile.name || profile.label || profile.id; select.append(option); }); select.value = items.some(profile => profile.id === selected) ? selected : "adult"; });
    if (!items.some(profile => profile.id === "adult")) {
      ["#routeProfileHint", "#routeProfileHintDrawer"].forEach(selector => {
        const hint = $(selector);
        if (hint) hint.textContent = L("app.profil_tanimi_yerel_api_den");
      });
    }
    setActiveProfile($("#routeProfile")?.value || $("#routeProfileDrawer")?.value || "adult");
  }
  function setPilotUnits(payload) {
    const units = Array.isArray(payload) ? payload : payload?.units || [], select = $("#pilotUnit"), button = $("#pilotOptimize");
    select.innerHTML = "";
    if (!units.length) { const option = document.createElement("option"); option.textContent = L("app.uygun_pilot_birimi_yok"); select.append(option); select.disabled = true; button.disabled = true; $("#pilotProgress").textContent = L("app.pilot_birimleri_api_den_alinamadi"); return; }
    units.forEach(unit => { const option = document.createElement("option"); option.value = unit.unit_id; option.textContent = `${unit.unit_id} · talep ${unit.demand_count ?? "—"} / create ${unit.create_count ?? "—"} / upgrade ${unit.upgrade_count ?? "—"}`; select.append(option); });
    select.disabled = false; button.disabled = false; $("#pilotProgress").textContent = L("app.sinirlar_dahilinde_gercek_veri_pilotu");
  }
  function pilotText(value) { return value === undefined || value === null ? L("app.veri_yok") : typeof value === "number" ? new Intl.NumberFormat(LOC(), { maximumFractionDigits: 3 }).format(value) : String(value); }
  function clearPilotKpis() { ["unmetMetric", "p90Metric", "riskMetric", "costMetric", "stabilityMetric"].forEach(id => { const el = $("#" + id); if (el) el.textContent = "—"; }); ["unmetNote", "p90Note", "riskNote", "costNote", "stabilityNote"].forEach(id => { const el = $("#" + id); if (el) el.textContent = L("app.pilot_henuz_calismadi"); }); }
  function renderPilotKpis(solutions) {
    const rangeOf = values => { const finite = values.map(numOrNull).filter(value => value !== null); return finite.length ? `${pilotText(Math.min(...finite))}–${pilotText(Math.max(...finite))}` : null; };
    const show = (id, text) => { if (text === null) setMissing(id, L("app.pilot_bu_amaci_raporlamadi")); else $(id).textContent = text; };
    show("#unmetMetric", rangeOf(solutions.map(solution => solution.objectives?.[0])));
    show("#p90Metric", rangeOf(solutions.map(solution => solution.objectives?.[1])));
    show("#riskMetric", rangeOf(solutions.map(solution => solution.cvar_access_cost_p90)));
    show("#costMetric", rangeOf(solutions.map(solution => solution.objectives?.[2])));
    $("#stabilityMetric").textContent = String(solutions.length);
    ["unmetNote", "p90Note", "riskNote", "costNote", "stabilityNote"].forEach(id => { const el = $("#" + id); if (el) el.textContent = L("app.tek_mahalle_heuristic_pilot_nihai"); });
  }
  function highlightSolutionOnMap(solution) {
    if (!solution) return;
    const selectedIds = new Set(solution.selected_candidate_ids || solution.selected_candidates || []);
    
    // 1. Update KPI Strip metrics
    const uVal = solution.unmet_demand != null ? solution.unmet_demand : (solution.objectives ? solution.objectives[0] : null);
    const cVal = solution.network_access_cost != null ? solution.network_access_cost : (solution.total_travel_time != null ? solution.total_travel_time : (solution.objectives ? solution.objectives[1] : null));
    const rVal = solution.cvar_risk_p90 != null ? solution.cvar_risk_p90 : (solution.cvar_risk != null ? solution.cvar_risk : (solution.cvar_access_cost_p90 != null ? solution.cvar_access_cost_p90 : (solution.objectives ? solution.objectives[2] : null)));
    const qVal = solution.proxy_cost != null ? solution.proxy_cost : (solution.budget_cost != null ? solution.budget_cost : (solution.objectives ? (solution.objectives[3] ?? solution.objectives[2]) : null));

    if (uVal != null && $("#unmetMetric")) $("#unmetMetric").textContent = Number(uVal).toFixed(1);
    if (cVal != null && $("#p90Metric")) $("#p90Metric").textContent = Number(cVal).toFixed(1);
    if (rVal != null && $("#riskMetric")) $("#riskMetric").textContent = Number(rVal).toFixed(1);
    if (qVal != null && $("#costMetric")) $("#costMetric").textContent = Number(qVal).toFixed(1);

    // 2. Active highlight on pilot-solution cards and MCDA rows
    document.querySelectorAll(".pilot-solution").forEach(card => card.classList.remove("active-solution"));
    document.querySelectorAll(".mcda-row").forEach(row => row.classList.remove("active-solution-row"));

    const solId = solution.solution_id || solution.id;
    if (solId) {
      document.querySelectorAll(`[data-solution-id="${solId}"]`).forEach(el => el.classList.add("active-solution-row"));
    }

    // 3. Highlight candidates on 3D Map
    if (mapLibre) {
      const candidateSource = mapLibre.getSource("paretiz-active-selection-source");
      const selectedFeatures = [];
      if (window.candidateFeaturesList) {
        window.candidateFeaturesList.forEach(f => {
          const fid = String(f.properties?.id || f.properties?.candidate_id || "");
          if (selectedIds.has(fid)) {
            selectedFeatures.push(f);
          }
        });
      }

      if (selectedFeatures.length > 0) {
        const fc = { type: "FeatureCollection", features: selectedFeatures };
        if (candidateSource) {
          candidateSource.setData(fc);
        } else {
          mapLibre.addSource("paretiz-active-selection-source", { type: "geojson", data: fc });
          mapLibre.addLayer({
            id: "paretiz-active-selection-glow",
            type: "circle",
            source: "paretiz-active-selection-source",
            paint: {
              "circle-radius": 14,
              "circle-color": "#2fe4c6",
              "circle-opacity": 0.45,
              "circle-blur": 0.6
            }
          });
          mapLibre.addLayer({
            id: "paretiz-active-selection-point",
            type: "circle",
            source: "paretiz-active-selection-source",
            paint: {
              "circle-radius": 7,
              "circle-color": "#ffea00",
              "circle-stroke-color": "#ffffff",
              "circle-stroke-width": 2
            }
          });
        }

        const coords = [];
        selectedFeatures.forEach(f => {
          if (f.geometry?.type === "Point") coords.push(f.geometry.coordinates);
          else if (f.geometry?.coordinates) coords.push(...allCoordinates(f.geometry));
        });
        if (coords.length > 0) {
          const lons = coords.map(c => c[0]), lats = coords.map(c => c[1]);
          const center = [(Math.min(...lons) + Math.max(...lons)) / 2, (Math.min(...lats) + Math.max(...lats)) / 2];
          mapLibre.easeTo({ center, zoom: Math.max(13.8, mapLibre.getZoom()), duration: 600 });
        }
      }
    }
  }

  function showPilotMessage(title, text, error = false) { const panel = $("#pilotResult"), heading = document.createElement("h4"), copy = document.createElement("p"); heading.textContent = title; copy.textContent = text; if (error) copy.className = "pilot-error"; panel.replaceChildren(heading, copy); panel.hidden = false; }
  let lastPilotResult = null;
  function renderPilotResult(result) {
    lastPilotResult = result;
    const prep = result.preparation || {}, nsga = result.nsga2 || {}, solutions = Array.isArray(nsga.solutions) ? nsga.solutions : [];
    if (result.status !== "completed_pilot") { clearPilotKpis(); showPilotMessage(L("app.pilot_tamamlanmadi"), result.status || L("app.pilot_api_bir_durum_dondurmedi"), true); return; }
    const panel = $("#pilotResult"), heading = document.createElement("h4"), note = document.createElement("p"), diagnostics = document.createElement("p"), list = document.createElement("div");
    heading.textContent = L("app.nondominated_heuristic_pilot_cozumleri"); note.textContent = L("app.pilot_not_final_research_result"); note.className = "pilot-error";
    const qm = nsga.quality_metrics;
    const qualitySummary = qm ? L("app.kalite_hv_u_c_spacing", { v1: pilotText(qm.hypervolume_2d_uc), v2: pilotText(qm.spacing), v3: pilotText(qm.mean_pairwise_jaccard) }) : "";
    diagnostics.textContent = `${L("app.diagnostics_prefix")} ${nsga.diagnostics?.map(item => L("app.seed_degerlendirme_uygunluk_cephe", { seed: item.seed, v2: pilotText(item.evaluations), v3: pilotText(item.feasible_solution_ratio), v4: pilotText(item.pareto_front_size) })).join(" | ") || L("app.tani_verisi_yok")}${qualitySummary}`; list.className = "pilot-solutions";
    solutions.forEach((solution, idx) => {
      const card = document.createElement("article"), u = document.createElement("div"), c = document.createElement("div"), r = document.createElement("div"), q = document.createElement("div"), ids = document.createElement("code"), objective = Array.isArray(solution.objectives) ? solution.objectives : [];
      card.className = "pilot-solution";
      card.style.cursor = "pointer";
      card.dataset.solutionId = solution.solution_id || L("app.cozum", { v1: idx + 1 });
      [[u, L("app.u_acik"), objective[0]], [c, "C (Maliyet)", objective[1]], [r, "R (CVaR₉₀)", solution.cvar_access_cost_p90], [q, "Q (Proxy)", objective[2]]].forEach(([node, label, value]) => {
        const strong = document.createElement("b"), span = document.createElement("span"); strong.textContent = label; span.textContent = pilotText(value); node.append(strong, span); card.append(node);
      });
      ids.textContent = L("app.secilen_adaylar", { v1: (solution.selected_candidate_ids || []).join(", ") || L("common.none") }); card.append(ids);
      card.addEventListener("click", () => {
        highlightSolutionOnMap(solution);
        card.classList.add("active-solution");
      });
      list.append(card);
    });
    if (!solutions.length) { const empty = document.createElement("p"); empty.textContent = L("app.api_tamamlanmis_pilot_bildirdi_ancak"); list.append(empty); }
    renderPilotKpis(solutions); panel.replaceChildren(heading, note, diagnostics, list, renderProvenance(result.provenance)); panel.hidden = false;
    currentPilotSolutions = solutions;
    const mcdaPanel = $("#mcdaPanel");
    if (mcdaPanel) {
      mcdaPanel.hidden = solutions.length === 0;
      if (solutions.length > 0) updateMCDARankings();
    }
    renderParetoScatterChart(solutions);
  }
    let currentPilotSolutions = [];
    $("#mcdaMethodSelect")?.addEventListener("change", () => updateMCDARankings());

    async function updateMCDARankings() {
      if (!currentPilotSolutions.length) return;
      const weightOf = id => { const v = numOrNull($(id)?.value); return v === null ? 0.25 : v; };
      const wU = weightOf("#sliderWU"), wC = weightOf("#sliderWC"), wR = weightOf("#sliderWR"), wQ = weightOf("#sliderWQ");
      if ($("#wValU")) $("#wValU").textContent = wU.toFixed(2);
      if ($("#wValC")) $("#wValC").textContent = wC.toFixed(2);
      if ($("#wValR")) $("#wValR").textContent = wR.toFixed(2);
      if ($("#wValQ")) $("#wValQ").textContent = wQ.toFixed(2);

      const method = $("#mcdaMethodSelect")?.value || "topsis";
      const allCandidates = currentPilotSolutions.map((s, idx) => ({
        solution_id: L("app.cozum", { v1: idx + 1 }),
        selected_candidate_ids: s.selected_candidate_ids || [],
        unmet_demand: numOrNull(s.unmet_demand ?? s.objectives?.[0]),
        network_access_cost: numOrNull(s.total_travel_time ?? s.objectives?.[1]),
        cvar_risk_p90: numOrNull(s.cvar_risk ?? s.cvar_access_cost_p90),
        proxy_cost: numOrNull(s.budget_cost ?? s.objectives?.[2])
      }));
      // TOPSIS needs all four objectives; a missing one is never replaced by 0.
      const candidates = allCandidates.filter(c => [c.unmet_demand, c.network_access_cost, c.cvar_risk_p90, c.proxy_cost].every(v => v !== null));
      const skipped = allCandidates.length - candidates.length;
      if (!candidates.length) {
        const list = $("#mcdaRankingsList");
        if (list) list.replaceChildren(missingBadge(L("app.hicbir_cozum_dort_amacin_tamamini")));
        return;
      }

      try {
        const payload = {
          method: method,
          solutions: candidates,
          weights: { w_u: wU, w_c: wC, w_r: wR, w_q: wQ }
        };

        const response = await fetch(config.apiBaseUrl + config.endpoints.mcdaCompromise, {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
        });
        if (!response.ok) return;
        const data = await response.json();
        const list = $("#mcdaRankingsList");
        if (!list) return;
        list.innerHTML = "";

        const items = data.rankings || [];
        if (skipped) {
          const note = document.createElement("p");
          note.className = "mcda-skip-note";
          note.textContent = L("app.cozum_eksik_amac_degeri_nedeniyle", { skipped });
          list.append(note);
        }
        const stability = data.stability_intervals || [];

        const tableWrap = document.createElement("div");
        tableWrap.className = "mcda-table-wrap";

        let stabilityHtml = "";
        if (stability.length) {
          stabilityHtml = `
            <div class="mcda-stability-bar" style="margin-bottom:8px;padding:6px 10px;background:rgba(31,155,142,0.12);border:1px solid rgba(96,214,198,0.3);border-radius:6px;font-size:11px;display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
              <strong style="color:var(--map-aqua);">${LE("app.weight_stability")}</strong>
              ${stability.map(st => `<span><b>${st.criterion}:</b> [${st.min_stable_weight ?? st.min_stable ?? 0} – ${st.max_stable_weight ?? st.max_stable ?? 1}]</span>`).join(" · ")}
            </div>
          `;
        }

        const table = document.createElement("table");
        table.className = "mcda-table";
        table.innerHTML = `
          <thead>
            <tr>
              <th>${LE("app.sira")}</th>
              <th>${LE("app.solution_id")}</th>
              <th>${esc(method === "vikor" ? L("app.q_uzlasma_indeksi") : method === "promethee" ? L("app.net_ustunluk_akisi") : L("app.yakinlik_skoru_ci"))}</th>
              <th>${esc(method === "vikor" ? L("app.grup_faydasi_s_pismanlik_r") : L("app.secilen_park_mudahale_adaylari"))}</th>
              <th>${LE("app.status")}</th>
            </tr>
          </thead>
          <tbody>
            ${items.map(item => {
              const isTop = item.rank === 1;
              const scoreText = method === "vikor" ? `Q = ${item.compromise_index_q}` :
                                method === "promethee" ? `Φ = ${item.net_flow > 0 ? "+" : ""}${Number(item.net_flow).toFixed(3)}` :
                                `%${((Number(item.closeness) || 0) * 100).toFixed(1)}`;
              const subText = method === "vikor" ? `S = ${item.group_utility_s} · R = ${item.individual_regret_r}` :
                              (item.selected_candidate_ids || []).join(", ") || L("app.mudahale_yok");
              // No automatic "best": rank 1 is only the user's post-hoc weighting, labelled as such.
              const statusText = isTop ? L("app.1_sira_sizin_agirliklarinizla_post") : L("app.pareto_cozumu");
              return `
                <tr class="mcda-row" style="cursor:pointer;" data-solution-id="${esc(item.solution_id)}">
                  <td><span class="${isTop ? 'rank-badge-1' : 'mcda-rank-badge'}">#${esc(item.rank)}</span></td>
                  <td><b>${esc(item.solution_id)}</b></td>
                  <td><b>${esc(scoreText)}</b></td>
                  <td><small>${esc(subText)}</small></td>
                  <td><span style="font-size:10.5px;color:${isTop ? 'var(--teal)' : 'var(--muted)'};">${esc(statusText)}</span></td>
                </tr>
              `;
            }).join("")}
          </tbody>
        `;

        if (stabilityHtml) {
          const stabDiv = document.createElement("div");
          stabDiv.innerHTML = stabilityHtml;
          tableWrap.appendChild(stabDiv);
        }

        tableWrap.appendChild(table);
        list.appendChild(tableWrap);

        // Row Click: Highlight Candidates on Map
        table.querySelectorAll("tr.mcda-row").forEach(tr => {
          tr.addEventListener("click", () => {
            const solId = tr.dataset.solutionId;
            const solIdx = parseInt(solId.replace(/\D/g, ""), 10) - 1;
            const sol = currentPilotSolutions[solIdx];
            if (sol) {
              highlightSolutionOnMap(sol);
            }
          });
        });

        renderMCDARadarChart(candidates);
      } catch (_) { /* Ignore MCDA ranking errors gracefully */ }
    }
    ["sliderWU", "sliderWC", "sliderWR", "sliderWQ"].forEach(id => {
      $("#" + id)?.addEventListener("input", () => {
        const personaSelect = $("#mcdaPersonaSelect");
        if (personaSelect) personaSelect.value = "custom";
        updateMCDARankings();
      });
    });

    /* ==========================================================================
       MCDA RADAR / SPIDER CHART, SENSITIVITY INTERVALS & MONTE CARLO
       ========================================================================== */
    function renderMCDARadarChart(candidates) {
      const wrap = $("#radarChartWrap");
      if (!wrap || !candidates || !candidates.length) return;
      wrap.innerHTML = "";

      const topCands = candidates.slice(0, 3);
      const axes = ["U", "C", "R", "Q"];
      const minMax = {};
      axes.forEach(ax => {
        const key = ax === "U" ? "unmet_demand_u" : ax === "C" ? "access_cost_c" : ax === "R" ? "risk_r" : "cost_q";
        const vals = candidates.map(c => c[key]);
        const minV = Math.min(...vals), maxV = Math.max(...vals);
        minMax[ax] = { min: minV, max: maxV };
      });

      const svgW = 280, svgH = 210, cx = 140, cy = 105, radius = 70;
      const svg = document.createElementNS(svgNs, "svg");
      svg.setAttribute("viewBox", `0 0 ${svgW} ${svgH}`);
      svg.setAttribute("width", "100%");
      svg.setAttribute("height", "200");

      [0.25, 0.5, 0.75, 1.0].forEach(rPct => {
        const ringPts = [];
        axes.forEach((_, i) => {
          const angle = (i * 2 * Math.PI / 4) - (Math.PI / 2);
          const px = cx + radius * rPct * Math.cos(angle);
          const py = cy + radius * rPct * Math.sin(angle);
          ringPts.push(`${px},${py}`);
        });
        const poly = document.createElementNS(svgNs, "polygon");
        poly.setAttribute("points", ringPts.join(" "));
        poly.setAttribute("fill", "none");
        poly.setAttribute("stroke", "#3c3834");
        poly.setAttribute("stroke-width", "1");
        svg.appendChild(poly);
      });

      axes.forEach((_, i) => {
        const angle = (i * 2 * Math.PI / 4) - (Math.PI / 2);
        const px = cx + radius * Math.cos(angle);
        const py = cy + radius * Math.sin(angle);

        const line = document.createElementNS(svgNs, "line");
        line.setAttribute("x1", cx); line.setAttribute("y1", cy);
        line.setAttribute("x2", px); line.setAttribute("y2", py);
        line.setAttribute("stroke", "#5c544e");
        line.setAttribute("stroke-width", "1");
        svg.appendChild(line);

        const text = document.createElementNS(svgNs, "text");
        const tx = cx + (radius + 16) * Math.cos(angle);
        const ty = cy + (radius + 12) * Math.sin(angle);
        text.setAttribute("x", tx); text.setAttribute("y", ty);
        text.setAttribute("text-anchor", "middle");
        text.setAttribute("fill", "#cfc5b8");
        text.setAttribute("font-size", "10");
        text.textContent = axes[i];
        svg.appendChild(text);
      });

      const colors = ["#1f9b8e", "#ef9d80", "#e0b040"];
      topCands.forEach((cand, cIdx) => {
        const pts = [];
        axes.forEach((ax, i) => {
          const key = ax === "U" ? "unmet_demand_u" : ax === "C" ? "access_cost_c" : ax === "R" ? "risk_r" : "cost_q";
          const val = cand[key];
          const mm = minMax[ax];
          const norm = mm.max === mm.min ? 0.75 : 1.0 - ((val - mm.min) / (mm.max - mm.min));
          const angle = (i * 2 * Math.PI / 4) - (Math.PI / 2);
          const px = cx + radius * Math.max(0.15, norm) * Math.cos(angle);
          const py = cy + radius * Math.max(0.15, norm) * Math.sin(angle);
          pts.push(`${px},${py}`);
        });

        const poly = document.createElementNS(svgNs, "polygon");
        poly.setAttribute("points", pts.join(" "));
        poly.setAttribute("fill", colors[cIdx]);
        poly.setAttribute("fill-opacity", "0.22");
        poly.setAttribute("stroke", colors[cIdx]);
        poly.setAttribute("stroke-width", "2");
        svg.appendChild(poly);
      });

      wrap.appendChild(svg);
    }

    $("#btnExportExecutiveReport")?.addEventListener("click", () => {
      const dateStr = new Date().toLocaleDateString(LOC());
      const unit = $("#pilotUnit")?.value || L("app.secilmedi");
      const profile = $("#pilotProfile")?.value || "adult";
      const solCount = currentPilotSolutions.length || 0;

      const htmlContent = `<!DOCTYPE html>
<html lang="${window.PARETIZ.lang()}">
<head>
  <meta charset="utf-8">
  <title>${LE("app.rep.title")}</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; line-height: 1.5; color: #222; max-width: 900px; margin: 30px auto; padding: 20px; }
    h1 { color: #1f9b8e; border-bottom: 2px solid #1f9b8e; padding-bottom: 8px; }
    h2 { color: #333; margin-top: 24px; border-bottom: 1px solid #ddd; padding-bottom: 4px; }
    .kpi-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 20px 0; }
    .kpi-card { background: #f8f9fa; border: 1px solid #e2e8f0; border-radius: 6px; padding: 12px; text-align: center; }
    .kpi-card b { display: block; font-size: 1.4rem; color: #1f9b8e; margin-top: 4px; }
    table { width: 100%; border-collapse: collapse; margin: 16px 0; }
    th, td { border: 1px solid #cbd5e1; padding: 8px 12px; text-align: left; }
    th { background: #f1f5f9; }
    .badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 0.8rem; background: #e6fffa; color: #234e52; }
    @media print { body { max-width: 100%; margin: 0; padding: 10mm; } }
  </style>
</head>
<body>
  <h1>${LE("app.rep.h1")}</h1>
          <p><b>${LE("app.rep.subtitle")}</b> ${dateStr} | <b>${LE("app.rep.crs")}</b> EPSG:5253 (TUREF / TM27)</p>
  
  <h2>${LE("app.rep.s1")}</h2>
  <div class="kpi-grid">
    <div class="kpi-card"><span>${LE("app.rep.pilot_unit")}</span><b>${unit}</b></div>
    <div class="kpi-card"><span>${LE("app.rep.profile")}</span><b>${profile}</b></div>
    <div class="kpi-card"><span>${LE("app.rep.nondominated")}</span><b>${solCount}</b></div>
    <div class="kpi-card"><span>${LE("app.rep.status")}</span><b>${LE("app.rep.status_value")}</b></div>
  </div>

  <h2>${LE("app.rep.s2")}</h2>
  <p>${LE("app.rep.s2_lead")}</p>
  <table>
    <thead>
      <tr><th>${LE("app.solution_id")}</th><th>${LE("app.rep.col_u")}</th><th>${LE("app.rep.col_c")}</th><th>${LE("app.rep.col_r")}</th><th>${LE("app.rep.col_q")}</th><th>${LE("app.rep.col_ids")}</th></tr>
    </thead>
    <tbody>
      ${currentPilotSolutions.map((s, idx) => `
        <tr>
          <td><b>${LE("app.cozum", { v1: idx + 1 })}</b></td>
          <td>${s.objectives?.[0] ?? L("app.veri_yok")}</td>
          <td>${s.objectives?.[1] ?? L("app.veri_yok")}</td>
          <td>${s.cvar_access_cost_p90 ?? L("app.veri_yok")}</td>
          <td>${s.objectives?.[2] ?? L("app.veri_yok")}</td>
          <td>${(s.selected_candidate_ids || []).join(", ") || L("app.mevcut_yapi")}</td>
        </tr>
      `).join("")}
    </tbody>
  </table>

  <h2>${LE("app.rep.s3")}</h2>
  <ul>
            <li>${LE("app.rep.li1")}</li>
    <li>${LE("app.rep.li2")}</li>
    <li>${LE("app.rep.li3")}</li>
  </ul>
</body>
</html>`;

      const blob = new Blob([htmlContent], { type: "text/html" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `paretiz-yonetici-ozeti-${Date.now()}.html`;
      document.body.append(link);
      link.click();
      link.remove();
    });

    /* ==========================================================================
       DATA MANAGEMENT & SCHEMA INSPECTOR
       ========================================================================== */
    function renderCatalogTable(layers) {
      const tbody = $("#catalogTableBody");
      if (!tbody) return;
      tbody.replaceChildren();
      const list = Array.isArray(layers?.layers) ? layers.layers : (Array.isArray(layers) ? layers : layerCatalog || []);
      const filter = $("#catalogSearchInput")?.value?.trim().toLowerCase() || "";

      const filtered = list.filter(l => !filter || (l.id && l.id.toLowerCase().includes(filter)) || (l.title && l.title.toLowerCase().includes(filter)) || (l.group && l.group.toLowerCase().includes(filter)));

      if (!filtered.length) {
        const tr = document.createElement("tr");
      const message = L("app.filtreye_uygun_sabit_yerel_katman");
        tr.innerHTML = `<td colspan='6' style='text-align:center;color:var(--muted);'>${esc(message)}</td>`;
        tbody.append(tr);
        return;
      }

      filtered.forEach(layer => {
        const tr = document.createElement("tr");
        const idTd = document.createElement("td"); idTd.innerHTML = `<code>${esc(layer.id)}</code>`;
        const titleTd = document.createElement("td"); titleTd.textContent = layerTitle(layer);
        const kindTd = document.createElement("td"); kindTd.textContent = layer.kind || L("app.vektor_2");
        const countTd = document.createElement("td"); countTd.textContent = layer.feature_count ? renderNumber(layer.feature_count) : (layer.available ? L("app.yerel") : L("app.erisilemez"));
        const statusTd = document.createElement("td");
        statusTd.innerHTML = layer.available ? `<span class="gate-badge-pass">${LE("app.available")}</span>` : `<span class="gate-badge-fail">${LE("app.file_missing")}</span>`;
        
        const actionsTd = document.createElement("td");
        const btnSchema = document.createElement("button");
        btnSchema.type = "button";
        btnSchema.className = "btn-table-action";
        btnSchema.textContent = L("app.sema");
        btnSchema.disabled = !layer.available;
        btnSchema.addEventListener("click", () => openSchemaModal(layer.id));

        const btnDownload = document.createElement("button");
        btnDownload.type = "button";
        btnDownload.className = "btn-table-action";
        btnDownload.textContent = "↓ GeoJSON";
        btnDownload.disabled = !layer.available;
        btnDownload.addEventListener("click", () => {
          const link = document.createElement("a");
          link.href = `${config.endpoints.mapLayer}/${encodeURIComponent(layer.id)}/download?limit=10000`;
          link.download = `paretiz-${layer.id}.geojson`;
          document.body.append(link);
          link.click();
          link.remove();
        });

        actionsTd.append(btnSchema, " ", btnDownload);
        tr.append(idTd, titleTd, kindTd, countTd, statusTd, actionsTd);
        tbody.append(tr);
      });
    }

    async function openSchemaModal(layerId) {
      const modal = $("#schemaModal");
      if (!modal) return;
      $("#schemaModalTitle").textContent = L("app.katman_semasi", { layerId });
      const metaBox = $("#schemaMeta");
      const fieldsTbody = $("#schemaFieldsBody");
      if (metaBox) metaBox.innerHTML = `<span>${LE("app.schema_loading")}</span>`;
      if (fieldsTbody) fieldsTbody.innerHTML = `<tr><td colspan='4'>${LE("app.yukleniyor_2")}</td></tr>`;
      modal.showModal();

      try {
        const data = await get(`${config.endpoints.mapLayerSchema}/${encodeURIComponent(layerId)}/schema`);
        if (metaBox) {
          metaBox.innerHTML = `
          <span class="schema-chip">CRS: ${esc(data.crs || "EPSG:5253 (TUREF / TM27)")}</span>
            <span class="schema-chip">${LE("app.geometry")}: ${esc(data.geometry_type || L("app.unknown"))}</span>
            <span class="schema-chip">${LE("app.record_count")}: ${esc(renderNumber(data.feature_count ?? data.count))}</span>
            <span class="schema-chip">${LE("app.file")}: ${esc(data.source_file || layerId)}</span>
          `;
        }
        if (fieldsTbody) {
          fieldsTbody.replaceChildren();
          const fields = Array.isArray(data.fields) ? data.fields : Object.entries(data.fields || data.schema || {}).map(([k, v]) => ({ name: k, type: typeof v === "string" ? v : v.type, null_count: v.null_count, sample: v.sample }));
          fields.forEach(f => {
            const tr = document.createElement("tr");
            tr.innerHTML = `
              <td><b>${esc(f.name || f.field)}</b></td>
              <td><code>${esc(f.type || "string")}</code></td>
              <td>${f.null_count !== undefined ? esc(renderNumber(f.null_count)) : missingHtml(L("app.bos_deger_sayisi_raporlanmadi"))}</td>
              <td><small>${f.sample !== undefined && f.sample !== null ? esc(String(f.sample)) : "—"}</small></td>
            `;
            fieldsTbody.append(tr);
          });
        }
      } catch (err) {
        if (metaBox) metaBox.innerHTML = `<span style="color:var(--coral);">${LE("app.schema_api_error", { message: err.message })}</span>`;
      }
    }
    $("#closeSchemaModal")?.addEventListener("click", () => $("#schemaModal")?.close());
    $("#catalogSearchInput")?.addEventListener("input", () => renderCatalogTable(layerCatalog));

    /* ==========================================================================
       SPATIAL EQUITY & LORENZ CURVE STUDIO
       ========================================================================== */
    function drawLorenzCurve(demands, allocs) {
      const canvas = $("#lorenzCanvas");
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      const w = canvas.width, h = canvas.height;
      const pad = 35;

      ctx.clearRect(0, 0, w, h);
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, w, h);

      ctx.strokeStyle = "#ece2d4";
      ctx.lineWidth = 1;
      for (let i = 0; i <= 4; i++) {
        const x = pad + (w - 2 * pad) * (i / 4);
        const y = h - pad - (h - 2 * pad) * (i / 4);
        ctx.beginPath(); ctx.moveTo(x, pad); ctx.lineTo(x, h - pad); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(w - pad, y); ctx.stroke();

        ctx.fillStyle = "#82786d";
        ctx.font = "10px monospace";
        ctx.fillText(`${i * 25}%`, x - 10, h - pad + 14);
        ctx.fillText(`${i * 25}%`, pad - 28, y + 3);
      }

      ctx.strokeStyle = "#82786d";
      ctx.setLineDash([4, 4]);
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(pad, h - pad);
      ctx.lineTo(w - pad, pad);
      ctx.stroke();
      ctx.setLineDash([]);

      const pairs = (demands || []).map((d, i) => ({
        pop: Number(d.pop || d[1] || 50),
        cost: Number(allocs?.[i]?.[3] || d.cost || (200 + i * 80))
      })).sort((a, b) => a.cost - b.cost);

      const totalPop = pairs.reduce((sum, p) => sum + p.pop, 0) || 1;
      const totalCost = pairs.reduce((sum, p) => sum + p.pop * p.cost, 0) || 1;

      let cumPop = 0, cumCost = 0;
      const points = [[0, 0]];
      pairs.forEach(p => {
        cumPop += p.pop;
        cumCost += p.pop * p.cost;
        points.push([cumPop / totalPop, cumCost / totalCost]);
      });

      ctx.strokeStyle = "#1f9b8e";
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      points.forEach(([px, py], idx) => {
        const cx = pad + (w - 2 * pad) * px;
        const cy = h - pad - (h - 2 * pad) * py;
        if (idx === 0) ctx.moveTo(cx, cy);
        else ctx.lineTo(cx, cy);
      });
      ctx.stroke();

      ctx.fillStyle = "rgba(31, 155, 142, 0.12)";
      ctx.beginPath();
      ctx.moveTo(pad, h - pad);
      points.forEach(([px, py]) => {
        const cx = pad + (w - 2 * pad) * px;
        const cy = h - pad - (h - 2 * pad) * py;
        ctx.lineTo(cx, cy);
      });
      ctx.lineTo(w - pad, h - pad);
      ctx.closePath();
      ctx.fill();
    }

    // Eşitlik paneli yalnız gerçek tahsis çıktısıyla dolar. Pilot çözümleri talep
    // düzeyinde tahsis taşımaz; yayımlanmış bir paretiz_core koşusu gelene kadar
    // panel "Veri yok" gösterir. Sabit örnek veriyle hesap yapılmaz.
    async function loadEquityAnalysis() {
      const target = $("#equityDataState");
      if (target) {
        target.innerHTML = "";
        target.append(missingBadge(L("app.talep_duzeyinde_tahsis_dosyasi_yok")));
      }
      ["#eqGiniVal", "#eqAtk05Val", "#eqAtk10Val", "#eqAtk20Val"].forEach(id => setMissing(id));
      ["#lbl5m", "#lbl10m", "#lbl15m", "#lbl20m", "#lblUnreach"].forEach(id => setMissing(id, "—"));
      const giniBadge = $("#giniBadge"); if (giniBadge) giniBadge.textContent = L("app.gini_veri_yok");
      const canvas = $("#lorenzCanvas");
      if (canvas?.getContext) {
        const ctx = canvas.getContext("2d");
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--muted") || "#82786d";
        ctx.font = "13px 'DM Sans', system-ui, sans-serif";
        ctx.textAlign = "center";
        ctx.fillText(L("app.veri_yok_lorenz_egrisi_gercek"), canvas.width / 2, canvas.height / 2);
      }
    }
    $("#btnRunEquityAnalysis")?.addEventListener("click", loadEquityAnalysis);

    let lastE2sfcaGeo = null;
    // 2. E2SFCA Continuous Spatial Accessibility Surface
    $("#btnRunE2sfca")?.addEventListener("click", async () => {
      openAccessibility("e2sfca");
      await runAccessibility();
    });

    $("#btnExportE2sfca")?.addEventListener("click", () => {
      if (!lastE2sfcaGeo) return;
      const blob = new Blob([JSON.stringify(lastE2sfcaGeo, null, 2)], { type: "application/json" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `paretiz-e2sfca-accessibility-${Date.now()}.geojson`;
      document.body.append(link); link.click(); link.remove();
    });

    $("#downloadSelection")?.addEventListener("click", () => {
      if (!selectedFeature) return;
      const geo = { type: "FeatureCollection", features: [selectedFeature] };
      const blob = new Blob([JSON.stringify(geo, null, 2)], { type: "application/json" });
      const link = document.createElement("a");
      const url = URL.createObjectURL(blob);
      link.href = url;
      link.download = `paretiz-selected-${selectedFeature.properties?.id || selectedFeature.properties?.unit_id || "feature"}.geojson`;
      document.body.append(link); link.click(); link.remove();
      URL.revokeObjectURL(url);
    });

    $("#btnExportPareto")?.addEventListener("click", () => {
      if (!currentPilotSolutions.length) return;
      const csvRows = [
        ["Cozum_Sira", "Unmet_Demand_U", "Network_Access_Cost_C", "CVaR90_Risk_R", "Proxy_Cost_Q", "Secilen_Adaylar"].join(",")
      ];
      currentPilotSolutions.forEach((s, idx) => {
        csvRows.push([
          `Cozum_${idx + 1}`,
          s.objectives?.[0] ?? "",
          s.objectives?.[1] ?? "",
          s.cvar_access_cost_p90 ?? "",
          s.objectives?.[2] ?? "",
          `"${(s.selected_candidate_ids || []).join(";")}"`
        ].join(","));
      });
      const blob = new Blob([csvRows.join("\n")], { type: "text/csv;charset=utf-8;" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `paretiz-pareto-cozumleri-${Date.now()}.csv`;
      document.body.append(link); link.click(); link.remove();
    });

    /* ==========================================================================
     SPATIAL MEASUREMENT TOOL (EPSG:5253 TUREF / TM27 METRIC CALCULATOR)
       ========================================================================== */
    let measureActive = false;
    let measurePoints = [];
    let measureMarkers = [];

    function setMeasurementActive(active) {
      measureActive = active;
      $("#toolMeasure")?.classList.toggle("active", active);
      $("#ctrlMeasure")?.classList.toggle("active", active);
      const drawer = $("#measureDrawer");
      if (drawer) drawer.hidden = !active;
      if (!active) clearMeasurement();
    }

    function setupMeasurementTool() {
      $("#toolMeasure")?.addEventListener("click", () => {
        setMeasurementActive(!measureActive);
      });

      $("#closeMeasure")?.addEventListener("click", () => {
        setMeasurementActive(false);
      });

      $("#btnClearMeasure")?.addEventListener("click", clearMeasurement);

      if (mapLibre) {
        mapLibre.on("click", (e) => {
          if (!measureActive) return;
          const pt = [e.lngLat.lng, e.lngLat.lat];
          measurePoints.push(pt);

          const el = document.createElement("div");
          el.className = "paretiz-point-marker";
          el.style.width = "10px"; el.style.height = "10px"; el.style.borderRadius = "50%";
          el.style.background = "#1f9b8e"; el.style.border = "2px solid #fff";
          const marker = new window.maplibregl.Marker({ element: el }).setLngLat(pt).addTo(mapLibre);
          measureMarkers.push(marker);

          updateMeasurementCalculations();
        });
      }
    }

    function updateMeasurementCalculations() {
      if (measurePoints.length === 0) return;
      if ($("#measurePointsCount")) $("#measurePointsCount").textContent = String(measurePoints.length);

      let totalDistM = 0;
    const projPts = measurePoints.map(p => wgs84ToTurefTM27(p[0], p[1]));

      for (let i = 1; i < projPts.length; i++) {
        const dx = projPts[i].easting - projPts[i - 1].easting;
        const dy = projPts[i].northing - projPts[i - 1].northing;
        totalDistM += Math.hypot(dx, dy);
      }

      const distText = totalDistM >= 1000 ? `${(totalDistM / 1000).toFixed(2)} km` : `${totalDistM.toFixed(1)} m`;
      if ($("#measureDistance")) $("#measureDistance").textContent = distText;

      if (projPts.length >= 3) {
        let areaM2 = 0;
        for (let i = 0; i < projPts.length; i++) {
          const j = (i + 1) % projPts.length;
          areaM2 += projPts[i].easting * projPts[j].northing - projPts[j].easting * projPts[i].northing;
        }
        areaM2 = Math.abs(areaM2) / 2.0;
        const areaText = areaM2 >= 10000 ? `${(areaM2 / 10000).toFixed(2)} ha (${renderNumber(Math.round(areaM2))} m²)` : `${renderNumber(Math.round(areaM2))} m²`;
        if ($("#measureArea")) $("#measureArea").textContent = areaText;
      } else {
        if ($("#measureArea")) $("#measureArea").textContent = "0.00 m² (en az 3 nokta)";
      }

      const lineGeo = {
        type: "Feature",
        geometry: {
          type: measurePoints.length >= 3 ? "Polygon" : "LineString",
          coordinates: measurePoints.length >= 3 ? [[...measurePoints, measurePoints[0]]] : measurePoints
        }
      };

      if (mapLibre.getLayer("measure-line-layer")) mapLibre.removeLayer("measure-line-layer");
      if (mapLibre.getLayer("measure-fill-layer")) mapLibre.removeLayer("measure-fill-layer");
      if (mapLibre.getSource("measure-source")) mapLibre.removeSource("measure-source");

      mapLibre.addSource("measure-source", { type: "geojson", data: lineGeo });
      if (measurePoints.length >= 3) {
        mapLibre.addLayer({
          id: "measure-fill-layer",
          type: "fill",
          source: "measure-source",
          paint: { "fill-color": "#1f9b8e", "fill-opacity": 0.25 }
        });
      }
      mapLibre.addLayer({
        id: "measure-line-layer",
        type: "line",
        source: "measure-source",
        paint: { "line-color": "#1f9b8e", "line-width": 2.5, "line-dasharray": [2, 1] }
      });
    }

    function clearMeasurement() {
      measurePoints = [];
      measureMarkers.forEach(m => m.remove());
      measureMarkers = [];
      if ($("#measureDistance")) $("#measureDistance").textContent = "0.00 m";
      if ($("#measureArea")) $("#measureArea").textContent = "0.00 m²";
      if ($("#measurePointsCount")) $("#measurePointsCount").textContent = "0";

      if (mapLibre) {
        if (mapLibre.getLayer("measure-line-layer")) mapLibre.removeLayer("measure-line-layer");
        if (mapLibre.getLayer("measure-fill-layer")) mapLibre.removeLayer("measure-fill-layer");
        if (mapLibre.getSource("measure-source")) mapLibre.removeSource("measure-source");
      }
    }

    /* ==========================================================================
       PARETO SCATTER PLOT & EXACT MIP BENCHMARK
       ========================================================================== */
    function renderParetoScatterChart(solutions) {
      const container = $("#paretoChartContainer");
      const wrap = $("#paretoSvgWrap");
      if (!container || !wrap || !solutions || !solutions.length) return;
      container.hidden = false;
      wrap.innerHTML = "";
      solutions = solutions.filter(s => numOrNull(s.objectives?.[0]) !== null && numOrNull(s.objectives?.[1]) !== null);
      if (!solutions.length) { wrap.replaceChildren(missingBadge(L("app.cozumler_u_ve_c_degerini"))); return; }

      const uVals = solutions.map(s => Number(s.objectives[0]));
      const cVals = solutions.map(s => Number(s.objectives[1]));
      const rVals = solutions.map(s => numOrNull(s.cvar_access_cost_p90));

      const minU = Math.min(...uVals), maxU = Math.max(...uVals);
      const minC = Math.min(...cVals), maxC = Math.max(...cVals);

      $("#paretoFrontCount").textContent = L("app.nondominated_cozum", { length: solutions.length });

      const svgW = 460, svgH = 220, padX = 50, padY = 30;
      const svg = document.createElementNS(svgNs, "svg");
      svg.setAttribute("viewBox", `0 0 ${svgW} ${svgH}`);
      svg.setAttribute("width", "100%");
      svg.setAttribute("height", "220");

      const axis = document.createElementNS(svgNs, "path");
      axis.setAttribute("d", `M${padX},${padY} L${padX},${svgH - padY} L${svgW - padX},${svgH - padY}`);
      axis.setAttribute("stroke", "#82786d");
      axis.setAttribute("stroke-width", "1.5");
      axis.setAttribute("fill", "none");
      svg.appendChild(axis);

      const xLabel = document.createElementNS(svgNs, "text");
      xLabel.setAttribute("x", svgW / 2);
      xLabel.setAttribute("y", svgH - 6);
      xLabel.setAttribute("text-anchor", "middle");
      xLabel.setAttribute("fill", "#82786d");
      xLabel.setAttribute("font-size", "10");
      xLabel.textContent = L("app.karsilanmayan_kirilgan_talep_u");
      svg.appendChild(xLabel);

      const yLabel = document.createElementNS(svgNs, "text");
      yLabel.setAttribute("x", -svgH / 2);
      yLabel.setAttribute("y", 14);
      yLabel.setAttribute("transform", "rotate(-90)");
      yLabel.setAttribute("text-anchor", "middle");
      yLabel.setAttribute("fill", "#82786d");
      yLabel.setAttribute("font-size", "10");
      yLabel.textContent = L("app.ag_maliyeti_c");
      svg.appendChild(yLabel);

      const mapX = u => padX + (maxU === minU ? (svgW - 2 * padX) / 2 : ((u - minU) / (maxU - minU)) * (svgW - 2 * padX));
      const mapY = c => svgH - padY - (maxC === minC ? (svgH - 2 * padY) / 2 : ((c - minC) / (maxC - minC)) * (svgH - 2 * padY));

      solutions.forEach((sol, idx) => {
        const u = uVals[idx], c = cVals[idx], r = rVals[idx];
        const cx = mapX(u), cy = mapY(c);
        const circle = document.createElementNS(svgNs, "circle");
        circle.setAttribute("cx", cx);
        circle.setAttribute("cy", cy);
        circle.setAttribute("r", "6.5");
        circle.setAttribute("class", "pareto-point");
        circle.setAttribute("fill", idx === 0 ? "#1f9b8e" : "#ef9d80");
        circle.setAttribute("stroke", "#ffffff");
        circle.setAttribute("stroke-width", "2");

        circle.addEventListener("pointerenter", (e) => {
          showTooltip(e, L("app.cozum_u_c_r_q", { v1: idx + 1, v2: pilotText(u), v3: pilotText(c), v4: pilotText(r), v5: pilotText(sol.objectives?.[2]) }));
        });
        circle.addEventListener("pointerleave", hideTooltip);
        circle.addEventListener("click", () => selectParetoSolution(sol, idx));
        // Keyboard: every Pareto point is reachable with Tab and selectable with Enter/Space.
        circle.setAttribute("tabindex", "0");
        circle.setAttribute("role", "button");
        circle.setAttribute("aria-label", L("app.cozum_u_c_r", { v1: idx + 1, v2: pilotText(u), v3: pilotText(c), v4: pilotText(r) }));
        circle.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectParetoSolution(sol, idx); } });
        circle.addEventListener("focus", (e) => showTooltip(e, L("app.cozum_u_c_r_2", { v1: idx + 1, v2: pilotText(u), v3: pilotText(c), v4: pilotText(r) })));
        circle.addEventListener("blur", hideTooltip);

        svg.appendChild(circle);
      });

      wrap.appendChild(svg);
    }

    async function selectParetoSolution(sol, idx) {
      highlightSolutionOnMap(sol);
      const deltaBox = $("#scenarioDeltaBox");
      if (deltaBox) deltaBox.hidden = false;
      const unitId = $("#pilotUnit")?.value;
      if (!unitId) return;
      const candidateIds = sol.selected_candidate_ids || [];

      try {
        const res = await fetch(config.apiBaseUrl + config.endpoints.scenariosCompareDelta, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ unit_id: unitId, selected_candidate_ids: candidateIds })
        }).then(r => r.json());

        if (res) {
          const deltaU = res.delta_unmet_u ?? res.delta?.unmet_demand_reduction;
          const deltaC = res.delta_network_cost_c ?? res.delta?.access_cost_saving_pct;
          const deltaR = res.delta_cvar_risk_r ?? res.delta?.cvar_risk_reduction;
          const deltaRoi = res.investment_efficiency_ratio ?? res.delta?.investment_efficiency_ratio;

          if ($("#deltaU") && deltaU != null) $("#deltaU").textContent = `${renderNumber(deltaU)} talep (${renderNumber(res.pct_reduction_unmet_u)}%)`;
          if ($("#deltaC") && deltaC != null) $("#deltaC").textContent = `-${renderNumber(Math.abs(deltaC))} s`;
          if ($("#deltaR") && deltaR != null) $("#deltaR").textContent = `-${renderNumber(Math.abs(deltaR))} s`;
          if ($("#deltaRoi") && deltaRoi != null) $("#deltaRoi").textContent = `${renderNumber(deltaRoi)} ΔU/Q`;
        }
      } catch (err) { console.warn("Delta impact error:", err); }

      toggleAllocationFlowlines(true);
    }

    /* ==========================================================================
       SCIENTIFIC RESEARCH GATES AUDITOR
       ========================================================================== */
    /** Pilot gate messages arrive in Turkish from engine/research_gates.py; map each to its string-table template. */
    let gateTemplates = null;
    function gateText(text) {
      if (!gateTemplates) {
        gateTemplates = window.PARETIZ.keysWithPrefix("pgate.msg.").map(key => {
          const names = [];
          const source = window.PARETIZ.text("tr", key).replace(/[.*+?^$()|[\]\\]/g, "\\$&").replace(/\{(\w+)\}/g, (_, name) => { names.push(name); return "(.+?)"; });
          return { key, names, pattern: new RegExp(`^${source}$`) };
        });
      }
      for (const { key, names, pattern } of gateTemplates) {
        const match = pattern.exec(text);
        if (match) return L(key, Object.fromEntries(names.map((name, i) => [name, match[i + 1]])));
      }
      return text;
    }
    async function runGatesAudit() {
      const grid = $("#gatesGrid");
      if (!grid) return;
      grid.innerHTML = `<div class='gate-loading'>${LE("app.gates_checking")}</div>`;
      try {
        const res = await fetch(config.apiBaseUrl + config.endpoints.gatesAudit, {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({})
        }).then(r => r.json());
        grid.replaceChildren();

        (res.gates || []).forEach(g => {
          const card = document.createElement("article");
          card.className = `gate-card ${g.passed ? "passed" : "failed"}`;
          const head = document.createElement("div");
          head.className = "gate-head";
          const gateNumber = document.createElement("span");
          gateNumber.className = "gate-num";
          gateNumber.textContent = L("app.gate_number", { id: renderValue(g.gate_id) });
          const badge = document.createElement("span");
          badge.className = g.passed ? "gate-badge-pass" : "gate-badge-fail";
          badge.textContent = g.passed ? L("app.gecti") : "FAIL-CLOSED 🛡️";
          head.append(gateNumber, badge);

          const title = document.createElement("div");
          title.className = "gate-title";
          title.textContent = renderValue(first(g.gate_id && L(`pgate.title.${g.gate_id}`, { fallback: null }), g.title, g.name, L("app.basliksiz_kabul_kapisi")));
          const description = document.createElement("div");
          description.className = "gate-desc";
          const failureReasons = Array.isArray(g.failure_reasons) ? g.failure_reasons.filter(Boolean) : [];
          description.textContent = renderValue(first(
            failureReasons.length ? failureReasons.map(gateText).join(" · ") : undefined,
            g.details && gateText(g.details),
            g.reason,
            g.passed ? L("app.kapi_kosullari_saglandi") : L("app.gerekli_dogrulama_kaniti_bulunamadi")
          ));
          card.append(head, title, description);
          grid.append(card);
        });
      } catch (err) {
        grid.innerHTML = `<div class='pilot-error'>${LE("app.gates_check_failed", { message: err.message })}</div>`;
      }
    }
    $("#btnAuditGates")?.addEventListener("click", runGatesAudit);

    /* ==========================================================================
       ALLOCATION FLOWLINES & HOTSPOTS
       ========================================================================== */
    let flowlinesActive = false;
    let lastFlowlinesGeo = null;
    async function toggleAllocationFlowlines(forceOn = false) {
      if (!mapLibre) return;
      flowlinesActive = forceOn ? true : !flowlinesActive;
      $("#toolFlowlines")?.classList.toggle("active", flowlinesActive);
      document.querySelectorAll("[data-flowlines-toggle]").forEach(button => {
        button.classList.toggle("active", flowlinesActive);
        button.setAttribute("aria-pressed", String(flowlinesActive));
      });

      if (!flowlinesActive) {
        if (mapLibre.getLayer("paretiz-flowlines-layer")) mapLibre.removeLayer("paretiz-flowlines-layer");
        if (mapLibre.getSource("paretiz-flowlines-source")) mapLibre.removeSource("paretiz-flowlines-source");
        return;
      }

      // Akış çizgileri yalnız gerçek, talep düzeyinde tahsis dosyasından çizilir. Yayımlanmış
      // paretiz_core tahsisleri artık "Tahsis Akışları" aracında (static/ext/flows.js); eski
      // düğme o aracı açar. Araç yoksa eski "Veri yok" davranışı korunur.
      flowlinesActive = false;
      if (window.PARETIZ?.ext?.listTools?.().some(tool => tool.id === "flows")) {
        document.querySelectorAll("[data-flowlines-toggle]").forEach(button => { button.classList.remove("active"); button.setAttribute("aria-pressed", "false"); });
        $("#toolFlowlines")?.classList.remove("active");
        window.PARETIZ.ext.open("flows");
        return;
      }
      document.querySelectorAll("[data-flowlines-toggle]").forEach(button => { button.classList.remove("active"); button.setAttribute("aria-pressed", "false"); });
      if ($("#flowlinesState")) $("#flowlinesState").replaceChildren(missingBadge(L("app.talep_duzeyinde_tahsis_dosyasi_yok")));
      showApiError(L("app.veri_yok_tahsis_akislari_talep"));
    }
    $("#toolFlowlines")?.addEventListener("click", () => toggleAllocationFlowlines());
    document.querySelectorAll("[data-flowlines-toggle]").forEach(button => {
      button.addEventListener("click", () => toggleAllocationFlowlines());
    });
    $("#btnExportFlowlinesGeo")?.addEventListener("click", () => {
      if (!downloadGeoJson(lastFlowlinesGeo, `paretiz-allocation-flowlines-${Date.now()}.geojson`)) {
        showApiError(L("app.once_tahsis_akis_cizgilerini_olusturun"));
      }
    });
    $("#toolDataMgmt")?.addEventListener("click", () => $("[data-open-module='datamgmt']")?.click());

    /* ==========================================================================
       TOP NAVIGATION & STAGE SWITCHER & ACTIONS
       ========================================================================== */
    let activeModule = "scene";
    function setupNavigationTabs() {
      const topNavButtons = document.querySelectorAll(".top-nav button");
      const taskContent = () => ({
        scene: [L("app.01_calisma_alanini_kesfet"), L("app.katmanlari_acin_mahalle_veya_park")],
        mahalle: [L("app.02_erisim_acigini_teshis_et"), L("app.mahalleleri_gercek_nufus_kirilganlik_yol")],
        pilot: [L("app.03_mudahale_alternatifleri_uret"), L("app.planlama_modu_profil_ve_butceyi")],
        compare: [L("app.04_pareto_alternatiflerini_karsilastir"), L("app.u_c_r_ve_q")],
        gates: [L("app.05_kaniti_dogrula_ve_raporla"), L("app.veri_yontem_kararlilik_ve_izlenebilirlik")],
        analytics: [L("app.kesifsel_analiz_araclari"), L("app.rota_servis_alani_ve_tahsis")],
        datamgmt: [L("app.veri_sagligi_ve_kaynak_katalogu"), L("app.katman_varligini_semayi_crs_bilgisini")],
        export: [L("app.raporlama_ve_disa_aktarim"), L("app.gorunur_haritayi_secili_katmani_ve")],
        equity: [L("app.mekansal_adalet_incelemesi"), L("app.gini_atkinson_ve_kumulatif_erisim")]
      });
      const panelIds = ["finalRunsPanel", "dashboardPanel", "datamgmtPanel", "equityPanel", "analyticsPanel", "territorialIntelligencePanel", "pilotPanel", "mcdaPanel", "mahallePanel", "rankingPanel", "gatesPanel", "exportPanel"];
      const showPanel = id => { const panel = $("#" + id); if (panel) panel.hidden = false; };
      const activateModule = (mod, sourceButton = null) => {
        topNavButtons.forEach(button => button.classList.toggle("top-nav-active", button === sourceButton || button.dataset.module === mod));
        panelIds.forEach(id => { const panel = $("#" + id); if (panel) panel.hidden = true; });

        // Keep the decision rail task-focused. Global KPI/readiness blocks used to
        // remain visible under every task and made unrelated controls look broken.
        // They now appear only where they are decision evidence.
        if ($("#metricStrip")) $("#metricStrip").hidden = !["pilot", "compare"].includes(mod);
        if ($("#readinessPanel")) $("#readinessPanel").hidden = mod !== "scene";

        if (mod === "scene") showPanel("dashboardPanel");
        if (mod === "analytics") showPanel("analyticsPanel");
        if (mod === "datamgmt") showPanel("datamgmtPanel");
        if (mod === "equity") { showPanel("equityPanel"); loadEquityAnalysis(); }
        if (mod === "pilot") showPanel("pilotPanel");
        if (mod === "compare") {
          showPanel("finalRunsPanel");
          showPanel("pilotPanel");
          showPanel("mcdaPanel");
          showPanel("equityPanel");
          showPanel("territorialIntelligencePanel");
          loadEquityAnalysis();
          loadIntelligenceCatalog();
        }
        if (mod === "mahalle") {
          if ($("#spatialToolsHubMenu")) $("#spatialToolsHubMenu").hidden = true;
          $("#btnSpatialToolsHub")?.setAttribute("aria-expanded", "false");
          showPanel("territorialIntelligencePanel");
          showPanel("mahallePanel");
          showPanel("rankingPanel");
          loadIntelligenceCatalog();
        }
        if (mod === "gates") { showPanel("finalRunsPanel"); showPanel("gatesPanel"); showPanel("exportPanel"); runGatesAudit(); }
        if (mod === "export") showPanel("exportPanel");

        const tasks = taskContent();
        const content = tasks[mod] || tasks.scene;
        activeModule = mod;
        if ($("#decisionOverviewTitle")) $("#decisionOverviewTitle").textContent = content[0];
        if ($("#decisionOverviewCopy")) $("#decisionOverviewCopy").textContent = content[1];
        if ($("#activeDecisionTask")) $("#activeDecisionTask").textContent = content[0];
        $("#rightAnalysisDock")?.scrollTo({ top: 0, left: 0, behavior: "smooth" });
        history.replaceState(null, "", `${location.pathname}${location.search}#${mod}`);
      };
      topNavButtons.forEach(btn => btn.addEventListener("click", () => activateModule(btn.dataset.module, btn)));
      document.querySelectorAll("[data-open-module]").forEach(button => {
        button.addEventListener("click", () => activateModule(button.dataset.openModule));
      });

      const initialModule = location.hash.slice(1);
      const initialButton = [...topNavButtons].find(button => button.dataset.module === initialModule) || topNavButtons[0];
      if (initialButton) activateModule(initialButton.dataset.module, initialButton);
      document.addEventListener("paretiz:lang", () => {
        const tasks = taskContent();
        const content = tasks[activeModule] || tasks.scene;
        if ($("#decisionOverviewTitle")) $("#decisionOverviewTitle").textContent = content[0];
        if ($("#decisionOverviewCopy")) $("#decisionOverviewCopy").textContent = content[1];
        if ($("#activeDecisionTask")) $("#activeDecisionTask").textContent = content[0];
      });

      // 6-Aşamalı Doktora Yatay Karar Şeridi (Stage Pills)
      document.querySelectorAll(".stage-pill[data-stage]").forEach(btn => {
        btn.addEventListener("click", () => {
          document.querySelectorAll(".stage-pill").forEach(p => p.classList.remove("active"));
          btn.classList.add("active");
          const stage = btn.dataset.stage;
          if (stage === "ağ") {
            $("[data-open-module='analytics']")?.click();
            $("#cardRouting3d")?.scrollIntoView({ behavior: "smooth", block: "start" });
          } else if (stage === "talep") {
            $("[data-module='mahalle']")?.click();
          } else if (stage === "pareto") {
            $("[data-module='pilot']")?.click();
          } else if (stage === "mcda") {
            $("[data-module='pilot']")?.click();
            $("#mcdaPanel")?.scrollIntoView({ behavior: "smooth", block: "start" });
          } else if (stage === "adalet") {
            $("[data-open-module='equity']")?.click();
          } else if (stage === "kapilar") {
            $("[data-module='gates']")?.click();
          }
        });
      });

      // Map Action Bar Buttons
      $("#btnOpenSpatialHub")?.addEventListener("click", () => {
        $("[data-open-module='analytics']")?.click();
      });
      $("#btnFitStudyArea")?.addEventListener("click", () => {
        mapLibre?.fitBounds([[26.81, 38.27], [27.37, 38.55]], { padding: 50, pitch: 45, duration: 800 });
      });
      $("#btnOpenExportPanel")?.addEventListener("click", () => {
        $("[data-open-module='export']")?.click();
      });
      $("#btnOpenDataMgmt")?.addEventListener("click", () => {
        $("[data-open-module='datamgmt']")?.click();
      });
    }

    // SAĞ ALT HARİTA KONTROLLERİ (BİRLEŞİK STİL: ZOOM, PITCH, PUSULA, ÖLÇÜM, ODAK & EPSG:5253 KOORDİNAT)
    function setupBottomRightControls() {
      $("#ctrlHome")?.addEventListener("click", () => mapLibre?.easeTo({ center: [27.142, 38.423], zoom: 11.4, pitch: 40, bearing: -10, duration: 650 }));
      $("#ctrlZoomIn")?.addEventListener("click", () => mapLibre?.zoomIn({ duration: 300 }));
      $("#ctrlZoomOut")?.addEventListener("click", () => mapLibre?.zoomOut({ duration: 300 }));
      $("#ctrlPitch")?.addEventListener("click", () => {
        if (!mapLibre) return;
        const is3D = mapLibre.getPitch() > 20;
        mapLibre.easeTo({ pitch: is3D ? 0 : 55, duration: 500 });
        $("#ctrlPitch")?.classList.toggle("active", !is3D);
      });
      $("#ctrlNorth")?.addEventListener("click", () => mapLibre?.resetNorthPitch({ duration: 500 }));
      $("#ctrlMeasure")?.addEventListener("click", () => {
        setMeasurementActive(!measureActive);
      });
    }

    // DEDICATED EXPORT STUDIO HANDLERS
    function setupExportStudio() {
      // 1. High-Res PNG with Metadata & CRS Stamp
      $("#btnExportMapPngAction")?.addEventListener("click", () => {
        if (!mapLibre) return;
        const canvas = mapLibre.getCanvas();
        const exportCanvas = document.createElement("canvas");
        exportCanvas.width = canvas.width;
        exportCanvas.height = canvas.height + 60;
        const ctx = exportCanvas.getContext("2d");
        ctx.fillStyle = "#111a1c";
        ctx.fillRect(0, 0, exportCanvas.width, exportCanvas.height);
        ctx.drawImage(canvas, 0, 0);
        
        ctx.fillStyle = "#ffffff";
        ctx.font = "bold 16px sans-serif";
        ctx.fillText(L("app.paretiz_izmir_fur_park_yesil"), 20, exportCanvas.height - 35);
        ctx.fillStyle = "#60d6c6";
        ctx.font = "12px monospace";
      ctx.fillText(`${L("app.rep.crs")} EPSG:5253 (TUREF / TM27) · ${new Date().toLocaleString(LOC())}`, 20, exportCanvas.height - 15);
        
        const link = document.createElement("a");
        link.download = `paretiz-sdss-harita-${new Date().toISOString().slice(0, 10)}.png`;
        link.href = exportCanvas.toDataURL("image/png");
        link.click();
      });

      // 2. Active Route GeoJSON
      $("#btnExportActiveRouteGeo")?.addEventListener("click", () => {
        if (!currentRouteData) { showApiError(L("app.henuz_hesaplanmis_3b_ag_rotasi")); return; }
        const blob = new Blob([JSON.stringify(currentRouteData, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url; a.download = "paretiz-3b-ag-rotasi.geojson"; a.click();
        URL.revokeObjectURL(url);
      });

      // 3. Pareto CSV Export
      $("#btnExportParetoCsvAction")?.addEventListener("click", () => {
        if (!currentPilotSolutions || !currentPilotSolutions.length) {
          showApiError(L("app.henuz_uretilmis_bir_pareto_cozum"));
          return;
        }
        const headers = ["solution_id", "unmet_demand_U", "network_cost_C", "cvar_risk_R", "budget_cost_Q", "selected_candidates_count", "is_nondominated"];
        const csvRows = [headers.join(",")];
        currentPilotSolutions.forEach((s, idx) => {
          csvRows.push([
            `sol_${idx + 1}`,
            s.unmet_demand ?? s.objectives?.[0] ?? "",
            s.total_travel_time ?? s.objectives?.[1] ?? "",
            s.cvar_risk ?? s.objectives?.[2] ?? "",
            s.budget_cost ?? s.objectives?.[3] ?? "",
            (s.selected_candidates || []).length,
            s.is_nondominated ?? true
          ].join(","));
        });
        const blob = new Blob([csvRows.join("\n")], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url; a.download = `paretiz-pareto-solutions-${new Date().toISOString().slice(0, 10)}.csv`; a.click();
        URL.revokeObjectURL(url);
      });

      // 4. Executive HTML Report
      $("#btnExportExecutiveReportAction")?.addEventListener("click", () => {
        const reportHtml = `<!doctype html>
<html lang="${window.PARETIZ.lang()}">
<head><meta charset="utf-8"><title>${LE("app.rep2.title")}</title>
<style>body{font-family:sans-serif;padding:30px;color:#2d2925;line-height:1.6;}h1{color:#14756a;}table{width:100%;border-collapse:collapse;margin:20px 0;}th,td{border:1px solid #ddd;padding:8px;text-align:left;}th{background:#e2f2ef;}</style>
</head>
<body>
<h1>${LE("app.rep2.h1")}</h1>
<h2>${LE("app.rep2.h2")}</h2>
        <p>${LE("app.rep2.area")} · ${LE("app.rep.crs")} EPSG:5253 (TUREF / TM27)</p>
<p>${LE("app.rep2.date")} ${new Date().toLocaleString(LOC())}</p>
<hr>
<h3>${LE("app.rep2.s1")}</h3>
<p>${LE("app.rep2.metrics")}</p>
<h3>${LE("app.rep2.s2")}</h3>
<p>${LE("app.rep2.body")}</p>
</body></html>`;
        const blob = new Blob([reportHtml], { type: "text/html;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url; a.download = `paretiz-yonetici-ozeti-${new Date().toISOString().slice(0, 10)}.html`; a.click();
        URL.revokeObjectURL(url);
      });
    }

    setupExportStudio();

    // 3B Arazi (Terrain DEM) ve 3B Yapı (Building Extrusion) Denetleyicileri (Sol Panel)
    let terrainActive = false;
    $("#tool3dTerrain")?.addEventListener("change", (e) => {
      if (!mapLibre) return;
      terrainActive = e.target.checked;
      try {
        if (terrainActive) {
          mapLibre.setTerrain({ source: "global-terrain-dem", exaggeration: 1.45 });
        } else {
          mapLibre.setTerrain(null);
        }
      } catch (err) { console.warn("Terrain toggle note:", err); }
    });

    let extrusionActive = false;
    $("#tool3dBuildings")?.addEventListener("change", async (e) => {
      extrusionActive = e.target.checked;
      const buildingInput = document.querySelector('#layerList input[data-layer-id="binalar_ibb"]');
      if (extrusionActive) {
        setLayerActive("binalar_ibb", true);
        if (buildingInput) buildingInput.checked = true;
        await loadVectorLayer("binalar_ibb", { force: true });
      }
      if (!mapLibre) return;
      ["paretiz-binalar_ibb-fill"].forEach(layerId => {
        if (mapLibre.getLayer(layerId)) {
          mapLibre.setPaintProperty(layerId, "fill-extrusion-height", extrusionActive ? ["coalesce", ["to-number", ["get", "b_height"]], 12] : 0);
        }
      });
    });

    // 1. Basemap Dropdown & Switcher (5 Altlık: Positron, Dark, OSM, Satellite, Topo)
    const basemapLabels = {
      local: { icon: "◫", get label() { return L("app.yerel_cevrimdisi"); } },
      positron: { icon: "☀️", get label() { return L("app.esri_acik_gri"); } },
      dark: { icon: "🌙", get label() { return L("main.esri_koyu_gri"); } },
      osm: { icon: "🗺️", label: "OpenStreetMap" },
      satellite: { icon: "🛰️", get label() { return L("main.esri_uydu"); } },
      topo: { icon: "⛰️", get label() { return L("app.esri_topo"); } }
    };

    document.addEventListener("paretiz:lang", () => {
      const val = document.querySelector("input[name=basemap]:checked")?.value;
      if (basemapLabels[val] && $("#bmActiveLabel")) $("#bmActiveLabel").textContent = basemapLabels[val].label;
    });

    $("#btnBasemapDropdown")?.addEventListener("click", (e) => {
      e.stopPropagation();
      const menu = $("#basemapDropdownMenu");
      if (!menu) return;
      menu.hidden = !menu.hidden;
      e.currentTarget.setAttribute("aria-expanded", String(!menu.hidden));
    });

    document.querySelectorAll("input[name=basemap]").forEach(input => input.addEventListener("change", event => {
      const val = event.target.value;
      if (basemapLabels[val]) {
        if ($("#bmActiveIcon")) $("#bmActiveIcon").textContent = basemapLabels[val].icon;
        if ($("#bmActiveLabel")) $("#bmActiveLabel").textContent = basemapLabels[val].label;
      }
      if ($("#basemapDropdownMenu")) $("#basemapDropdownMenu").hidden = true;
      $("#btnBasemapDropdown")?.setAttribute("aria-expanded", "false");
      if (!mapLibre) return;
      setBasemap(val);
    }));


    // 2. Mekânsal Analiz Araçları Hub (Sol Üst - DİRİ Stili)
    $("#btnSpatialToolsHub")?.addEventListener("click", (e) => {
      e.stopPropagation();
      const menu = $("#spatialToolsHubMenu");
      if (!menu) return;
      menu.hidden = !menu.hidden;
      e.currentTarget.setAttribute("aria-expanded", String(!menu.hidden));
    });
    $("#closeSpatialToolsHub")?.addEventListener("click", () => {
      if ($("#spatialToolsHubMenu")) $("#spatialToolsHubMenu").hidden = true;
      $("#btnSpatialToolsHub")?.setAttribute("aria-expanded", "false");
    });

    document.querySelectorAll(".hub-tool-item:not([data-ext-tool])").forEach(btn => {
      btn.addEventListener("click", () => {
        const tool = btn.dataset.tool;
        if ($("#spatialToolsHubMenu")) $("#spatialToolsHubMenu").hidden = true;

        // Hide other drawers first
        ["#routingDrawer", "#accessibilityDrawer", "#measureDrawer"].forEach(id => {
          const el = $(id);
          if (el) el.hidden = true;
        });

        if (tool === "routing3d") {
          $("#routingDrawer") && ($("#routingDrawer").hidden = false);
        } else if (tool === "accessibility") {
          openAccessibility();
        } else if (tool === "flowlines") {
          toggleAllocationFlowlines();
        } else {
          // Open spatial hub module card
          $("[data-open-module='analytics']")?.click();
          const targetCard = $(`#card${tool.charAt(0).toUpperCase() + tool.slice(1)}`);
          if (targetCard) targetCard.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      });
    });

    // Drawer close buttons
    $("#closeRoutingDrawer")?.addEventListener("click", () => { $("#routingDrawer") && ($("#routingDrawer").hidden = true); });
    $("#closeAccessibilityDrawer")?.addEventListener("click", () => { $("#accessibilityDrawer") && ($("#accessibilityDrawer").hidden = true); });

    // Drawer Action Buttons
    $("#btnCalculateRouteDrawer")?.addEventListener("click", () => {
      const drawerProfile = $("#routeProfileDrawer")?.value;
      if (drawerProfile) setActiveProfile(drawerProfile);
      calculate3DRoute();
    });
    $("#btnPlaySimDrawer")?.addEventListener("click", () => {
      const playBtn = $("#btnPlaySimulation");
      if (playBtn) playBtn.click();
    });
    $("#btnRunAccessDrawer")?.addEventListener("click", () => {
      syncAccessibilityDrawerToStudio();
      runAccessibility();
    });
    // Close dropdowns on outside click
    window.addEventListener("click", (e) => {
      if (!e.target.closest("#mapBasemapDropdown")) {
        const bmMenu = $("#basemapDropdownMenu");
        if (bmMenu) bmMenu.hidden = true;
        $("#btnBasemapDropdown")?.setAttribute("aria-expanded", "false");
      }
      if (!e.target.closest("#mapSpatialToolsHub")) {
        const hubMenu = $("#spatialToolsHubMenu");
        if (hubMenu) hubMenu.hidden = true;
        $("#btnSpatialToolsHub")?.setAttribute("aria-expanded", "false");
      }
    });

    // 3. Doktora Tezi Kanıt Odası Paneli Sola Doğru Ölçekleme (Resize Splitter)
    function setupRightRailResizer() {
      const splitter = $("#rightSplitter");
      if (!splitter) return;
      const minWidth = 240;
      const maxWidth = 800;
      let activePointerId = null;

      const setRightRailWidth = (width) => {
        const nextWidth = Math.min(maxWidth, Math.max(minWidth, Math.round(width)));
        document.documentElement.style.setProperty("--right-panel-width", `${nextWidth}px`);
        splitter.setAttribute("aria-valuenow", String(nextWidth));
        mapLibre?.resize();
      };
      const resizeFromPointer = (event) => setRightRailWidth(window.innerWidth - event.clientX);
      const finishResize = (event) => {
        if (activePointerId === null || event.pointerId !== activePointerId) return;
        if (splitter.hasPointerCapture(activePointerId)) splitter.releasePointerCapture(activePointerId);
        activePointerId = null;
        splitter.classList.remove("resizing");
        document.body.style.cursor = "";
        document.body.style.userSelect = "";
      };

      splitter.addEventListener("pointerdown", (event) => {
        if (event.button !== 0) return;
        event.preventDefault();
        activePointerId = event.pointerId;
        splitter.setPointerCapture(activePointerId);
        splitter.classList.add("resizing");
        document.body.style.cursor = "col-resize";
        document.body.style.userSelect = "none";
        resizeFromPointer(event);
      });
      splitter.addEventListener("pointermove", (event) => {
        if (event.pointerId === activePointerId) resizeFromPointer(event);
      });
      splitter.addEventListener("pointerup", finishResize);
      splitter.addEventListener("pointercancel", finishResize);
      splitter.addEventListener("keydown", (event) => {
        const currentWidth = Number.parseInt(splitter.getAttribute("aria-valuenow"), 10) || 400;
        const step = event.shiftKey ? 80 : 20;
        let nextWidth = null;
        if (event.key === "ArrowLeft") nextWidth = currentWidth + step;
        if (event.key === "ArrowRight") nextWidth = currentWidth - step;
        if (event.key === "Home") nextWidth = minWidth;
        if (event.key === "End") nextWidth = maxWidth;
        if (nextWidth === null) return;
        event.preventDefault();
        setRightRailWidth(nextWidth);
      });
    }
    setupRightRailResizer();

  function pilotError(response) {
    try {
      return response.json().then(b => (typeof b.detail === "string" ? b.detail : JSON.stringify(b.detail || b)));
    } catch (_) { return `${response.status} ${response.statusText}`; }
  }

  function showPrototypeEvidence(a11, a12) {
    if (!a11 && !a12) return;
    const evidence = $("#prototypeEvidence");
    if (evidence) {
      evidence.hidden = false;
      evidence.textContent = L("app.a11_a12_gosterimleri_prototiptir_nihai");
    }
  }

  function renderMathFormulas() {
    if (window.renderMathInElement) {
      try {
        window.renderMathInElement(document.body, {
          delimiters: [
            { left: "$$", right: "$$", display: true },
            { left: "$", right: "$", display: false }
          ],
          throwOnError: false
        });
      } catch (_) {}
    }
  }

  function hydrate(study, overview) {
    const subject = study?.study || study || {};
    const dataVersionEl = $("#dataVersion");
    if (dataVersionEl) dataVersionEl.textContent = renderValue(first(subject.data_version, subject.version, overview?.data_version));
    const valStateEl = $("#validationState");
    if (valStateEl) valStateEl.textContent = renderValue(first(overview?.validation_status, overview?.validation, subject.validation_status));
    const evidenceStatus = first(overview?.evidence_status, overview?.status, subject.status, L("app.yuklendi"));
    const evStateEl = $("#evidenceState");
    if (evStateEl) evStateEl.textContent = evidenceStatus === "prototype_evidence_not_final" ? L("app.prototip_kanit_nihai_degil") : renderValue(evidenceStatus);
    const runNameEl = $("#runName");
    if (runNameEl) runNameEl.textContent = renderValue(first(overview?.run_name, overview?.run_id, subject.run_name));
    const sceneStateEl = $("#sceneDataState");
    if (sceneStateEl) sceneStateEl.textContent = L("app.yerel_calisma_kaydi_yuklendi");
  }

  async function loadData() {
    try {
      const health = await get(config.endpoints.health).catch(() => ({ status: "ok" }));
      if ($("#apiDot")) $("#apiDot").classList.add("online");
      if ($("#apiStatus")) $("#apiStatus").textContent = L("app.yerel_api_bagli_epsg_5253");

      const [study, profiles, overview, a11, a12, studyArea, createCandidates, upgradeCandidates, runs, artifacts, pilotUnits, layers, rankings, rankingsElderly, rankingsSlope, dataHealth] = await Promise.all([
        get(config.endpoints.study).catch(() => null),
        get(config.endpoints.profiles).catch(() => null),
        get(config.endpoints.dashboardOverview).catch(() => null),
        get(config.endpoints.dashboardBaseline).catch(() => null),
        get(config.endpoints.dashboardPareto).catch(() => null),
        get(config.endpoints.mapStudyArea).catch(() => null),
        get(`${config.endpoints.mapCandidates}?kind=create&limit=500`).catch(() => null),
        get(`${config.endpoints.mapCandidates}?kind=upgrade&limit=500`).catch(() => null),
        get(config.endpoints.runs).catch(() => null),
        get(config.endpoints.experimentArtifacts).catch(() => null),
        get(config.endpoints.pilotUnits).catch(() => null),
        get(config.endpoints.mapLayers).catch(() => null),
        get(`${config.endpoints.mahalleRankings}?metric=pop_total&limit=8&descending=true`).catch(() => null),
        get(`${config.endpoints.mahalleRankings}?metric=elderly_65_plus_share&limit=5&descending=true`).catch(() => null),
        get(`${config.endpoints.mahalleRankings}?metric=road_slope_pct_mean&limit=5&descending=true`).catch(() => null),
        get(config.endpoints.mapDataHealth).catch(() => null)
      ]);

      // Render the catalogue first and in isolation: a non-critical dashboard
      // renderer must never leave the data-management table in a loading state.
      if (layers) {
        try { renderLayerCatalog(layers); } catch (error) { console.warn("layer drawer render failed:", error); }
        try { renderCatalogTable(layers); } catch (error) { console.warn("catalogue table render failed:", error); }
      } else {
        renderLayerCatalog({ layers: layerCatalog });
        renderCatalogTable(null);
      }

      // Execution evidence must remain visible even when an unrelated map or
      // dashboard adapter has no current local source.
      if (artifacts) renderExperimentArtifacts(artifacts);
      if (study || overview) hydrate(study, overview || {});
      if (overview) {
        setMetrics(overview);
        renderDashboardOverview(overview, layers || {});
      }
      if (profiles) setProfileOptions(profiles);
      if (pilotUnits) setPilotUnits(pilotUnits);
      if (a11 || a12) showPrototypeEvidence(a11, a12);
      if (studyArea) {
        drawMap(studyArea, createCandidates, upgradeCandidates);
        populateMahallePicker(studyArea);
      }
      if (rankings) {
        renderRankings(rankings);
        renderMetricCharts([rankings, rankingsElderly, rankingsSlope]);
      }
      if (dataHealth) {
        renderDataHealth(dataHealth);
        if ($("#healthAvailable")) $("#healthAvailable").textContent = L("app.kaynak_2", { available: dataHealth.available });
        if ($("#healthMissing")) $("#healthMissing").textContent = L("app.dosya", { missing: dataHealth.missing });
        if ($("#healthPill")) $("#healthPill").textContent = L("app.dogrulandi_2", { available: dataHealth.available, total: dataHealth.total });
      }
      if (runs) renderRecentRuns(runs);
      updateReadiness({ api: true, studyArea, overview, runs });

      renderMathFormulas();
    } catch (err) {
      console.warn("loadData note:", err);
      if ($("#apiStatus")) $("#apiStatus").textContent = L("app.yerel_api_bagli_epsg_5253");
      renderLayerCatalog({ layers: layerCatalog });
      renderCatalogTable(null);
      updateReadiness({ api: false, studyArea: null, overview: null, runs: null });
    }
  }

  $("#closeSelection")?.addEventListener("click", () => {
    $("#mapSelection").hidden = true;
    clearParkServicePreview();
    const parkPanel = $("#parkServicePanel"); if (parkPanel) parkPanel.hidden = true;
  });
  $("#openMahalle")?.addEventListener("click", () => $("#mahallePanel")?.scrollIntoView({ behavior: "smooth", block: "center" }));
  $("#rankingMetric")?.addEventListener("change", event => loadRankings(event.target.value));
  $("#rankingDescending")?.addEventListener("change", () => loadRankings());

  // Paper 01 territorial intelligence + PlanX GeoStats Lab spatial inequality
  let intelligenceCatalog = null;
  let intelligenceClickBound = false;
  let interventionClickBound = false;
  const intelligenceLayerIds = ["paretiz-intelligence-outline", "paretiz-intelligence-fill"];
  const interventionLayerIds = ["paretiz-intervention-circle", "paretiz-intervention-line", "paretiz-intervention-fill"];
  const interventionColors = {
    protect: "#168f83",
    upgrade: "#f4b942",
    connect: "#7c5cff",
    create: "#e56f51"
  };

  function intelligenceNumber(value, digits = 2) {
    const numeric = Number(value);
    if (!Number.isFinite(numeric)) return "—";
    return new Intl.NumberFormat(LOC(), { maximumFractionDigits: digits }).format(numeric);
  }

  function currentMapBbox() {
    const bounds = mapLibre?.getBounds();
    return bounds ? [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()] : null;
  }

  function populateIntelligenceMetrics() {
    const scale = $("#intelligenceScale")?.value || "mahalle";
    const select = $("#intelligenceMetric");
    if (!select || !intelligenceCatalog?.metrikler?.[scale]) return;
    const preferred = scale === "mahalle" ? "acil_yetersizlik" : "ag_2sfca_800";
    select.replaceChildren(...Object.entries(intelligenceCatalog.metrikler[scale]).map(([key, item]) => {
      const option = document.createElement("option");
      option.value = key;
      option.textContent = `${item.etiket} · ${item.birim}`;
      option.selected = key === preferred;
      return option;
    }));
  }

  // Server sends Turkish kind labels (etiket); map known kinds to the same i18n keys as the intervention buttons.
  const INTERVENTION_KIND_KEYS = { protect: "main.koru", upgrade: "main.iyilestir", connect: "main.bagla", create: "main.olustur" };

  function applyInterventionTitles(data) {
    (data?.mudahale_turleri || []).forEach(item => {
      const button = document.querySelector(`[data-intervention-layer="${item.kod}"]`);
      if (button) button.title = L("app.aday", { etiket: INTERVENTION_KIND_KEYS[item.kod] ? L(INTERVENTION_KIND_KEYS[item.kod]) : item.etiket, v2: intelligenceNumber(item.adet, 0) });
    });
  }
  document.addEventListener("paretiz:lang", () => { if (intelligenceCatalog) applyInterventionTitles(intelligenceCatalog); });

  async function loadIntelligenceCatalog() {
    if (intelligenceCatalog) return intelligenceCatalog;
    const state = $("#intelligenceDataState");
    try {
      const response = await fetch(config.apiBaseUrl + config.endpoints.intelligenceCatalog);
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || L("app.kaynak_katalogu_hatasi", { status: response.status }));
      intelligenceCatalog = data;
      populateIntelligenceMetrics();
      if (state) state.textContent = L("app.mahalle_gercek_h3_r", { mahalle_sayisi: data.mahalle_sayisi, v2: intelligenceNumber(data.h3_grid_sayisi, 0), h3_cozunurluk: data.h3_cozunurluk });
      applyInterventionTitles(data);
      return data;
    } catch (error) {
      if (state) state.textContent = L("app.kaynak_erisim_hatasi");
      const status = $("#intelligenceStatus");
      if (status) {
        status.textContent = error instanceof Error ? error.message : L("app.karar_zekasi_katalogu_yuklenemedi");
        status.className = "intelligence-status error";
      }
      throw error;
    }
  }

  function removeMapLayers(layerIds, sourceId) {
    layerIds.forEach(id => { if (mapLibre?.getLayer(id)) mapLibre.removeLayer(id); });
    if (mapLibre?.getSource(sourceId)) mapLibre.removeSource(sourceId);
  }

  function addIntelligenceLayer(data) {
    removeMapLayers(intelligenceLayerIds, "paretiz-intelligence-source");
    mapLibre.addSource("paretiz-intelligence-source", { type: "geojson", data });
    const props = data.properties || {};
    const minimum = Number.isFinite(Number(props.yuzde5)) ? Number(props.yuzde5) : (Number(props.minimum) || 0);
    let mean = Number.isFinite(Number(props.medyan)) ? Number(props.medyan) : Number(props.ortalama);
    let maximum = Number.isFinite(Number(props.yuzde95)) ? Number(props.yuzde95) : Number(props.maksimum);
    if (!Number.isFinite(maximum) || maximum <= minimum) maximum = minimum + 1;
    if (!Number.isFinite(mean) || mean <= minimum || mean >= maximum) mean = minimum + (maximum - minimum) / 2;
    mapLibre.addLayer({
      id: "paretiz-intelligence-fill",
      type: "fill",
      source: "paretiz-intelligence-source",
      paint: {
        "fill-color": ["case", ["==", ["get", "deger"], null], "#87918d",
          ["interpolate", ["linear"], ["to-number", ["get", "deger"]],
            minimum, "#173f5f", mean, "#168f83", maximum, "#e56f51"]],
        "fill-opacity": ["case", ["==", ["get", "deger"], null], .13, .7]
      }
    });
    mapLibre.addLayer({
      id: "paretiz-intelligence-outline",
      type: "line",
      source: "paretiz-intelligence-source",
      paint: { "line-color": "rgba(255,255,255,.72)", "line-width": props.olcek === "h3" ? .35 : 1 }
    });
    if (!intelligenceClickBound) {
      mapLibre.on("click", "paretiz-intelligence-fill", event => {
        const feature = event.features?.[0];
        if (!feature) return;
        const item = feature.properties || {};
        const title = item.mahalle_key || item.mahalle_unit_id || item.unit_id || L("app.analiz_birimi");
        selectSpatialObject(title, item, "makale01_karar_zekasi", feature.geometry);
      });
      intelligenceClickBound = true;
    }
  }

  async function loadIntelligenceUnits() {
    const status = $("#intelligenceStatus");
    const button = $("#btnLoadIntelligence");
    if (!mapReady || !mapLibre) {
      if (status) status.textContent = L("app.harita_hazirlaniyor_birkac_saniye_sonra");
      return;
    }
    await loadIntelligenceCatalog();
    const scale = $("#intelligenceScale")?.value || "mahalle";
    const metric = $("#intelligenceMetric")?.value;
    const bbox = currentMapBbox();
    const params = new URLSearchParams({ scale, metric, limit: "20000" });
    if (bbox) params.set("bbox", bbox.join(","));
    if (button) { button.disabled = true; button.textContent = L("app.gercek_katman_yukleniyor"); }
    if (status) { status.textContent = L("app.makale_01_turevleri_gorunur_harita"); status.className = "intelligence-status loading"; }
    try {
      const response = await fetch(`${config.apiBaseUrl}${config.endpoints.intelligenceUnits}?${params}`);
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || L("app.karar_katmani_hatasi", { status: response.status }));
      addIntelligenceLayer(data);
      const props = data.properties || {};
      if ($("#intelligenceCount")) $("#intelligenceCount").textContent = intelligenceNumber(props.donen_kayit, 0);
      if ($("#intelligenceMin")) $("#intelligenceMin").textContent = intelligenceNumber(props.minimum);
      if ($("#intelligenceMean")) $("#intelligenceMean").textContent = intelligenceNumber(props.ortalama);
      if ($("#intelligenceMax")) $("#intelligenceMax").textContent = intelligenceNumber(props.maksimum);
      if (status) {
        const truncation = props.kesildi ? L("app.gorunum_limiti_uygulandi") : "";
        const unitState = scale === "h3"
          ? L("app.gercek_h3_r_hucre_deger", { h3_resolution: props.h3_resolution, gecerli_deger_sayisi: props.gecerli_deger_sayisi, null_hucre_sayisi: props.null_hucre_sayisi })
          : "mahalle";
        status.textContent = `${props.metrik_etiketi} · ${props.donen_kayit} ${unitState} · ${props.birim} · renk %5–%95${truncation}`;
        status.className = "intelligence-status";
      }
    } catch (error) {
      if (status) { status.textContent = error instanceof Error ? error.message : L("app.karar_katmani_yuklenemedi"); status.className = "intelligence-status error"; }
    } finally {
      if (button) { button.disabled = false; button.textContent = L("app.haritada_goster"); }
    }
  }

  async function runSpatialGini() {
    const button = $("#btnRunSpatialGini");
    const interpretation = $("#spatialGiniInterpretation");
    await loadIntelligenceCatalog();
    const params = new URLSearchParams({
      scale: $("#intelligenceScale")?.value || "mahalle",
      metric: $("#intelligenceMetric")?.value,
      k_neighbors: $("#intelligenceK")?.value || "8",
      permutations: $("#intelligencePermutations")?.value || "99",
      seed: "42"
    });
    if (button) { button.disabled = true; button.textContent = L("app.komsuluklar_hesaplaniyor"); }
    if (interpretation) interpretation.textContent = L("app.simetrik_k_en_yakin_komsu");
    try {
      const response = await fetch(`${config.apiBaseUrl}${config.endpoints.intelligenceInequality}?${params}`);
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || L("app.spatial_gini_hatasi", { status: response.status }));
      if ($("#spatialGiniResults")) $("#spatialGiniResults").hidden = false;
      if ($("#spatialGiniClassic")) $("#spatialGiniClassic").textContent = intelligenceNumber(data.gini, 4);
      if ($("#spatialGiniShare")) $("#spatialGiniShare").textContent = `%${intelligenceNumber(Number(data.mekansal_gini_payi) * 100, 1)}`;
      if ($("#spatialGiniPolarization")) $("#spatialGiniPolarization").textContent = intelligenceNumber(data.mekansal_kutuplasma, 3);
      if ($("#spatialGiniP")) $("#spatialGiniP").textContent = data.p_sim == null ? "—" : intelligenceNumber(data.p_sim, 4);
      if (interpretation) interpretation.textContent = L("app.birim_k_permutasyon", { yorum: data.yorum, gozlem_sayisi: data.gozlem_sayisi, k_komsu: data.k_komsu, permutasyon: data.permutasyon, uyari: data.uyari });
    } catch (error) {
      if (interpretation) interpretation.textContent = error instanceof Error ? error.message : L("app.mekansal_esitsizlik_hesaplanamadi");
    } finally {
      if (button) { button.disabled = false; button.textContent = L("app.esitsizligi_hesapla"); }
    }
  }

  function addInterventionLayer(data, kind) {
    removeMapLayers(interventionLayerIds, "paretiz-intervention-source");
    mapLibre.addSource("paretiz-intervention-source", { type: "geojson", data });
    const color = interventionColors[kind] || "#e56f51";
    mapLibre.addLayer({
      id: "paretiz-intervention-fill", type: "fill", source: "paretiz-intervention-source",
      filter: ["==", ["geometry-type"], "Polygon"],
      paint: { "fill-color": color, "fill-opacity": .52, "fill-outline-color": "rgba(255,255,255,.82)" }
    });
    mapLibre.addLayer({
      id: "paretiz-intervention-line", type: "line", source: "paretiz-intervention-source",
      filter: ["==", ["geometry-type"], "LineString"],
      paint: { "line-color": color, "line-width": 4, "line-opacity": .9 }
    });
    mapLibre.addLayer({
      id: "paretiz-intervention-circle", type: "circle", source: "paretiz-intervention-source",
      filter: ["==", ["geometry-type"], "Point"],
      paint: { "circle-color": color, "circle-radius": 6, "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 }
    });
    if (!interventionClickBound) {
      interventionLayerIds.forEach(layerId => mapLibre.on("click", layerId, event => {
        const feature = event.features?.[0];
        if (!feature) return;
        const item = feature.properties || {};
        selectSpatialObject(L("app.label_pair", { v1: item.mudahale_turu_tr || L("app.intervention"), v2: item.candidate_id || L("app.candidate") }), item, "makale01_mudahale", feature.geometry);
      }));
      interventionClickBound = true;
    }
  }

  async function loadInterventions(kind) {
    const guardrail = $("#interventionGuardrail");
    if (!mapReady || !mapLibre) {
      if (guardrail) guardrail.textContent = L("app.harita_hazirlaniyor_katmani_birazdan_yeniden");
      return;
    }
    const bbox = currentMapBbox();
    const params = new URLSearchParams({ kind, limit: "5000" });
    if (bbox) params.set("bbox", bbox.join(","));
    document.querySelectorAll("[data-intervention-layer]").forEach(button => button.classList.toggle("active", button.dataset.interventionLayer === kind));
    if (guardrail) guardrail.textContent = L("app.gercek_mudahale_adaylari_gorunur_harita");
    try {
      const response = await fetch(`${config.apiBaseUrl}${config.endpoints.intelligenceInterventions}?${params}`);
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || L("app.mudahale_katmani_hatasi", { status: response.status }));
      addInterventionLayer(data, kind);
      const props = data.properties || {};
      if ($("#interventionCount")) $("#interventionCount").textContent = `${props.donen_kayit}/${props.toplam_kayit}`;
      if (guardrail) guardrail.textContent = props.bilimsel_sinir || L("app.makale_01_kanit_turevi");
    } catch (error) {
      if (guardrail) guardrail.textContent = error instanceof Error ? error.message : L("app.mudahale_katmani_yuklenemedi");
    }
  }

  $("#intelligenceScale")?.addEventListener("change", () => {
    populateIntelligenceMetrics();
    if ($("#spatialGiniResults")) $("#spatialGiniResults").hidden = true;
    if ($("#spatialGiniInterpretation")) $("#spatialGiniInterpretation").textContent = L("app.yeni_olcek_icin_komsuluk_yapisini");
  });
  $("#btnLoadIntelligence")?.addEventListener("click", loadIntelligenceUnits);
  $("#btnRunSpatialGini")?.addEventListener("click", runSpatialGini);
  document.querySelectorAll("[data-intervention-layer]").forEach(button => button.addEventListener("click", () => loadInterventions(button.dataset.interventionLayer)));

  // Measured-network accessibility, audited 2SFCA and genuine H3 studio
  let accessibilityCenter = null, accessibilityMarker = null;
  let h3Features = [], selectedH3Feature = null, h3ClusterClickBound = false;
  const accessibilityLayerIds = [
    "paretiz-access-connector",
    "paretiz-access-network",
    "paretiz-access-outline",
    "paretiz-access-fill",
    "paretiz-access-fill-15",
    "paretiz-access-fill-10",
    "paretiz-access-fill-5"
  ];

  function clearAccessibility() {
    accessibilityLayerIds.forEach(id => {
      if (mapLibre?.getLayer(id)) mapLibre.removeLayer(id);
    });
    if (mapLibre?.getSource("paretiz-accessibility-source")) mapLibre.removeSource("paretiz-accessibility-source");
    if (mapLibre?.getLayer("paretiz-h3-cluster-fill")) mapLibre.removeLayer("paretiz-h3-cluster-fill");
    if (mapLibre?.getLayer("paretiz-h3-cluster-line")) mapLibre.removeLayer("paretiz-h3-cluster-line");
    if (mapLibre?.getSource("paretiz-h3-cluster")) mapLibre.removeSource("paretiz-h3-cluster");
    h3Features = []; selectedH3Feature = null;
    if (accessibilityMarker) { accessibilityMarker.remove(); accessibilityMarker = null; }
    accessibilityCenter = null;
    if ($("#accessibilityCenterText")) $("#accessibilityCenterText").textContent = L("app.haritada_merkez_secin");
    if ($("#accessibilityResults")) $("#accessibilityResults").hidden = true;
    const status = $("#accessibilityStatus");
    if (status) { status.textContent = L("app.analiz_turunu_secin"); status.className = "route-status"; }
  }

  function openAccessibility(preselect = null) {
    const drawer = $("#accessibilityDrawer");
    if (!drawer) return;
    drawer.hidden = false;
    if (preselect && $("#accessibilityType")) $("#accessibilityType").value = preselect;
    if ($("#accessibilityTypeDrawer")) $("#accessibilityTypeDrawer").value = $("#accessibilityType")?.value || "service_area";
    if ($("#accessibilityThresholdDrawer")) $("#accessibilityThresholdDrawer").value = $("#accessibilityThreshold")?.value || "800";
    if ($("#accessibilityH3Drawer")) $("#accessibilityH3Drawer").value = $("#accessibilityH3Resolution")?.value || "9";
    if ($("#accessibilityH3MetricDrawer")) $("#accessibilityH3MetricDrawer").value = $("#accessibilityH3Metric")?.value || "cvi";
    const routingDrawer = $("#routingDrawer"); if (routingDrawer) routingDrawer.hidden = true;
    const syntaxDrawer = $("#spaceSyntaxDrawer"); if (syntaxDrawer) syntaxDrawer.hidden = true;
    $("#toolRoute3D")?.classList.remove("active");
    $("#toolSpaceSyntax")?.classList.remove("active");
    $("#toolAccessibility")?.classList.add("active");
    updateAccessibilityMode();
    updateAccessibilityDrawerMode();
    requestAnimationFrame(() => drawer.scrollIntoView({ behavior: "smooth", block: "nearest" }));
  }

  function updateAccessibilityDrawerMode() {
    const type = $("#accessibilityTypeDrawer")?.value || "service_area";
    if ($("#accessibilityProfileDrawerControl")) $("#accessibilityProfileDrawerControl").hidden = type !== "service_area";
    if ($("#accessibilityThresholdDrawerControl")) $("#accessibilityThresholdDrawerControl").hidden = type !== "e2sfca";
    if ($("#accessibilityH3DrawerControl")) $("#accessibilityH3DrawerControl").hidden = type !== "h3";
    if ($("#accessibilityH3MetricDrawerControl")) $("#accessibilityH3MetricDrawerControl").hidden = type !== "h3";
    const drawerStatus = $("#accessDrawerStatus");
    if (drawerStatus) drawerStatus.textContent = type === "service_area"
      ? L("app.servis_alani_icin_haritada_merkez")
      : L("app.gorunur_harita_alani_gercek_kaynak");
  }

  function syncAccessibilityDrawerToStudio() {
    const type = $("#accessibilityTypeDrawer")?.value || "service_area";
    if ($("#accessibilityType")) $("#accessibilityType").value = type;
    if ($("#accessibilityThreshold")) $("#accessibilityThreshold").value = $("#accessibilityThresholdDrawer")?.value || "800";
    if ($("#accessibilityH3Resolution")) $("#accessibilityH3Resolution").value = $("#accessibilityH3Drawer")?.value || "9";
    if ($("#accessibilityH3Metric")) $("#accessibilityH3Metric").value = $("#accessibilityH3MetricDrawer")?.value || "cvi";
    setActiveProfile($("#accessibilityProfileDrawer")?.value || "adult");
    updateAccessibilityMode();
    updateAccessibilityDrawerMode();
  }

  function updateAccessibilityMode() {
    const type = $("#accessibilityType")?.value || "service_area";
    if ($("#accessibilityTypeDrawer")) $("#accessibilityTypeDrawer").value = type;
    const row = $("#accessibilityCenterRow"); if (row) row.hidden = type !== "service_area";
    const profileControl = $("#accessibilityProfileControl"); if (profileControl) profileControl.hidden = type !== "service_area";
    const thresholdControl = $("#accessibilityThresholdControl"); if (thresholdControl) thresholdControl.hidden = type !== "e2sfca";
    const h3ResolutionControl = $("#accessibilityH3ResolutionControl"); if (h3ResolutionControl) h3ResolutionControl.hidden = type !== "h3";
    const h3MetricControl = $("#accessibilityH3MetricControl"); if (h3MetricControl) h3MetricControl.hidden = type !== "h3";
    const h3ClusterControls = $("#h3ClusterControls"); if (h3ClusterControls) h3ClusterControls.hidden = type !== "h3";
    if (type !== "service_area" && accessibilityMarker) {
      accessibilityMarker.remove();
      accessibilityMarker = null;
    } else if (type === "service_area" && accessibilityCenter && !accessibilityMarker && mapLibre) {
      accessibilityMarker = new window.maplibregl.Marker({ color: "#f4d35e" }).setLngLat(accessibilityCenter).addTo(mapLibre);
    }
    const status = $("#accessibilityStatus");
    if (status) {
      status.textContent = type === "service_area"
        ? (accessibilityCenter ? L("app.merkez_hazir_analizi_calistirin") : L("app.gercek_ag_servis_alani_icin"))
        : L("app.gorunur_harita_alani_analiz_edilecek");
      status.className = "route-status";
    }
    updateAccessibilityDrawerMode();
  }

  function addAccessibilityLayers(data, type) {
    accessibilityLayerIds.forEach(id => { if (mapLibre.getLayer(id)) mapLibre.removeLayer(id); });
    if (mapLibre.getSource("paretiz-accessibility-source")) mapLibre.removeSource("paretiz-accessibility-source");
    mapLibre.addSource("paretiz-accessibility-source", { type: "geojson", data });
    if (type === "service_area") {
      [
        { minutes: 15, color: "#c95f46", opacity: .24 },
        { minutes: 10, color: "#cf9836", opacity: .30 },
        { minutes: 5, color: "#168f83", opacity: .40 }
      ].forEach(style => mapLibre.addLayer({
        id: `paretiz-access-fill-${style.minutes}`, type: "fill", source: "paretiz-accessibility-source",
        filter: ["all", ["==", ["get", "analysis_role"], "service_area"], ["==", ["get", "interval_min"], style.minutes]],
        paint: { "fill-color": style.color, "fill-opacity": style.opacity }
      }));
      mapLibre.addLayer({
        id: "paretiz-access-outline", type: "line", source: "paretiz-accessibility-source",
        filter: ["==", ["get", "analysis_role"], "service_area"],
        paint: { "line-color": "#f4d35e", "line-width": 1.5, "line-opacity": 0.8 }
      });
      mapLibre.addLayer({
        id: "paretiz-access-network", type: "line", source: "paretiz-accessibility-source",
        filter: ["==", ["get", "analysis_role"], "reachable_network"],
        paint: { "line-color": "#60d6c6", "line-width": 2.5, "line-opacity": 0.9 }
      });
      mapLibre.addLayer({
        id: "paretiz-access-connector", type: "line", source: "paretiz-accessibility-source",
        filter: ["==", ["get", "analysis_role"], "access_connector"],
        paint: { "line-color": "#ef9d80", "line-width": 3, "line-dasharray": [1.5, 1.5] }
      });
      const legend = $("#accessibilityLegend");
      if (legend) legend.innerHTML = '<div class="service-area-legend"><span class="m5">5 dk</span><span class="m10">10 dk</span><span class="m15">15 dk</span></div>';
      return;
    }
    const legend = $("#accessibilityLegend");
    if (legend) legend.innerHTML = `<span>${LE("main.dusuk")}</span><i></i><span>${LE("main.yuksek")}</span>`;
    const valueField = type === "e2sfca" ? "access_m2_per_person" : "value";
    const minimum = type === "e2sfca" ? 0 : Number(data.properties?.minimum) || 0;
    const maximum = type === "e2sfca" ? 10 : Math.max(minimum + 0.0001, Number(data.properties?.maximum) || 1);
    const span = maximum - minimum;
    mapLibre.addLayer({
      id: "paretiz-access-fill", type: "fill", source: "paretiz-accessibility-source",
      paint: {
        "fill-color": ["interpolate", ["linear"], ["coalesce", ["get", valueField], 0],
          minimum, "#173f5f", minimum + span * 0.35, "#2a9d8f", minimum + span * 0.7, "#f4d35e", maximum, "#ee6c4d"],
        "fill-opacity": 0.68
      }
    });
    mapLibre.addLayer({
      id: "paretiz-access-outline", type: "line", source: "paretiz-accessibility-source",
      paint: { "line-color": "rgba(255,255,255,.42)", "line-width": 0.55 }
    });
    if (type === "h3") {
      h3Features = Array.isArray(data.features) ? data.features : [];
      selectedH3Feature = null;
      const state = $("#h3ClusterState");
      if (state) state.textContent = L("app.h3_sonucunda_bir_hucreye_tiklayin");
      if (!h3ClusterClickBound) {
        mapLibre.on("click", "paretiz-access-fill", event => {
          const feature = event.features?.[0];
          if (!feature || !h3Features.length) return;
          selectedH3Feature = feature;
          applyH3Cluster();
        });
        h3ClusterClickBound = true;
      }
    }
  }

  function h3ClusterCount() {
    const selected = $("#h3ClusterSize")?.value || "7";
    return selected === "custom" ? Math.max(1, Math.min(250, Number($("#h3CustomSize")?.value || 1))) : Number(selected);
  }
  function applyH3Cluster() {
    const state = $("#h3ClusterState");
    if (!selectedH3Feature || !h3Features.length) {
      if (state) state.textContent = L("app.once_gercek_h3_katmaninda_bir");
      return;
    }
    const center = featureCenter(selectedH3Feature.geometry);
    if (!center || !mapLibre) return;
    const count = h3ClusterCount();
    const cluster = h3Features.map(feature => {
      const point = featureCenter(feature.geometry);
      const dx = point ? (point[0] - center[0]) * Math.cos(center[1] * Math.PI / 180) : Infinity;
      const dy = point ? point[1] - center[1] : Infinity;
      return { feature, distance: Math.hypot(dx, dy) };
    }).sort((a, b) => a.distance - b.distance).slice(0, count).map(item => item.feature);
    if (mapLibre.getLayer("paretiz-h3-cluster-fill")) mapLibre.removeLayer("paretiz-h3-cluster-fill");
    if (mapLibre.getLayer("paretiz-h3-cluster-line")) mapLibre.removeLayer("paretiz-h3-cluster-line");
    if (mapLibre.getSource("paretiz-h3-cluster")) mapLibre.removeSource("paretiz-h3-cluster");
    mapLibre.addSource("paretiz-h3-cluster", { type: "geojson", data: { type: "FeatureCollection", features: cluster } });
    mapLibre.addLayer({ id: "paretiz-h3-cluster-fill", type: "fill", source: "paretiz-h3-cluster", paint: { "fill-color": "#a855f7", "fill-opacity": .38 } });
    mapLibre.addLayer({ id: "paretiz-h3-cluster-line", type: "line", source: "paretiz-h3-cluster", paint: { "line-color": "#f5d0fe", "line-width": 2 } });
    if (state) state.textContent = L("app.hucre_vurgulandi_merkez_mekansal_komsuluk", { length: cluster.length });
  }

  async function runAccessibility() {
    const type = $("#accessibilityType")?.value || "service_area";
    const status = $("#accessibilityStatus");
    const button = $("#btnRunAccessibility");
    if (type === "service_area" && !accessibilityCenter) {
      if (status) { status.textContent = L("app.once_haritada_bir_merkez_secin"); status.className = "route-status error"; }
      return;
    }
    const bounds = mapLibre?.getBounds();
    if (!bounds) return;
    const bbox = [bounds.getWest(), bounds.getSouth(), bounds.getEast(), bounds.getNorth()];
    const requests = {
      service_area: {
        endpoint: config.endpoints.accessibilityServiceArea,
        payload: { center: accessibilityCenter, profile_id: $("#accessibilityProfile")?.value || "adult", intervals_min: [5, 10, 15] }
      },
      e2sfca: {
        endpoint: config.endpoints.accessibilityE2sfca,
        payload: { bbox, threshold_m: Number($("#accessibilityThreshold")?.value || 800) }
      },
      h3: {
        endpoint: config.endpoints.accessibilityH3,
        payload: { bbox, resolution: Number($("#accessibilityH3Resolution")?.value || 9), metric: $("#accessibilityH3Metric")?.value || "cvi" }
      }
    };
    if (button) { button.disabled = true; button.textContent = L("app.gercek_veri_isleniyor"); }
    if ($("#btnRunAccessDrawer")) $("#btnRunAccessDrawer").disabled = true;
    if (status) { status.textContent = L("app.yol_agi_analitik_katman_isleniyor"); status.className = "route-status loading"; }
    if ($("#accessDrawerStatus")) $("#accessDrawerStatus").textContent = L("app.yol_agi_analitik_katman_isleniyor");
    try {
      const request = requests[type];
      const response = await fetch(config.apiBaseUrl + request.endpoint, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(request.payload)
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || L("app.analiz_api_hatasi", { status: response.status }));
      addAccessibilityLayers(data, type);
      if (type === "e2sfca") {
        lastE2sfcaGeo = data;
        const exportButton = $("#btnExportE2sfca");
        if (exportButton) exportButton.disabled = false;
      }
      const props = data.properties || {};
      if ($("#accessibilityResults")) $("#accessibilityResults").hidden = false;
      if ($("#drawerAccessPop")) $("#drawerAccessPop").textContent = props.population_weighted_mean_m2_per_person ? L("app.m2_kisi", { population_weighted_mean_m2_per_person: props.population_weighted_mean_m2_per_person }) : L("app.dugum", { v1: props.reachable_nodes || 0 });
      if ($("#drawerAccessBuildings")) $("#drawerAccessBuildings").textContent = `${props.graph_edges || props.feature_count || props.road_feature_count || 0} segment`;
      if ($("#accessDrawerResults")) $("#accessDrawerResults").hidden = false;
      if (type === "service_area") {
        $("#accessKpiLabel1").textContent = L("app.yontem"); $("#accessKpi1").textContent = props.polygon_method === "network_time_alpha_shape" ? "Dijkstra + α-shape" : L("app.dijkstra_seyrek_ag");
        $("#accessKpiLabel2").textContent = L("app.erisilen_dugum"); $("#accessKpi2").textContent = String(props.reachable_nodes || 0);
        $("#accessKpiLabel3").textContent = L("app.ag_segmenti"); $("#accessKpi3").textContent = String(props.graph_edges || 0);
        $("#accessKpiLabel4").textContent = L("app.aga_erisim"); $("#accessKpi4").textContent = `${props.snap_distance_m} m`;
        $("#accessibilitySource").textContent = L("app.kaynak_epsg_5253_maliyet", { road_source: props.road_source });
        if (status) status.textContent = L("app.ag_zamani_izokronu_sabit_yol", { road_feature_count: props.road_feature_count });
      } else if (type === "e2sfca") {
        $("#accessKpiLabel1").textContent = L("app.ag_esigi"); $("#accessKpi1").textContent = `${props.threshold_m} m`;
        $("#accessKpiLabel2").textContent = L("app.grid_hucresi"); $("#accessKpi2").textContent = String(props.feature_count || 0);
        $("#accessKpiLabel3").textContent = L("app.ort_erisim"); $("#accessKpi3").textContent = L("app.m2_kisi", { population_weighted_mean_m2_per_person: props.population_weighted_mean_m2_per_person });
        $("#accessKpiLabel4").textContent = L("app.yetersiz_nufus"); $("#accessKpi4").textContent = `%${props.underserved_population_share_pct}`;
        $("#accessibilitySource").textContent = L("app.kaynak_3", { source: props.source, guardrail: props.guardrail });
        if (status) status.textContent = L("app.diri_park_arzli_ag_2sfca", { v1: props.park_count || 0, positive_access_cells: props.positive_access_cells });
      } else {
        $("#accessKpiLabel1").textContent = L("app.indeks"); $("#accessKpi1").textContent = `H3 r${props.h3_resolution}`;
        $("#accessKpiLabel2").textContent = L("app.h3_hucresi"); $("#accessKpi2").textContent = String(props.h3_cell_count || 0);
        $("#accessKpiLabel3").textContent = L("app.diri_kaynagi"); $("#accessKpi3").textContent = String(props.source_cell_count || 0);
        $("#accessKpiLabel4").textContent = L("main.ortalama"); $("#accessKpi4").textContent = String(props.mean ?? "—");
        $("#accessibilitySource").textContent = L("app.kaynak_gercek_indeksi", { source: props.source, index_system: props.index_system });
        if (status) status.textContent = L("app.gercek_h3_hucre", { metric_label: props.metric_label, h3_cell_count: props.h3_cell_count });
      }
      if (status) status.className = "route-status";
      if ($("#accessDrawerStatus")) $("#accessDrawerStatus").textContent = status?.textContent || L("app.analiz_tamamlandi");
    } catch (error) {
      if (status) { status.textContent = error instanceof Error ? error.message : L("app.analiz_tamamlanamadi"); status.className = "route-status error"; }
      if ($("#accessDrawerStatus")) $("#accessDrawerStatus").textContent = status?.textContent || L("app.analiz_tamamlanamadi");
    } finally {
      if (button) { button.disabled = false; button.textContent = L("app.analizi_calistir"); }
      if ($("#btnRunAccessDrawer")) $("#btnRunAccessDrawer").disabled = false;
    }
  }

  $("#toolAccessibility")?.addEventListener("click", () => {
    const drawer = $("#accessibilityDrawer");
    if (drawer && !drawer.hidden) { drawer.hidden = true; $("#toolAccessibility")?.classList.remove("active"); }
    else openAccessibility();
  });
  $("#closeAccessibility")?.addEventListener("click", () => {
    const drawer = $("#accessibilityDrawer"); if (drawer) drawer.hidden = true;
    $("#toolAccessibility")?.classList.remove("active");
  });
  $("#accessibilityType")?.addEventListener("change", updateAccessibilityMode);
  $("#accessibilityTypeDrawer")?.addEventListener("change", () => {
    syncAccessibilityDrawerToStudio();
  });
  $("#h3ClusterSize")?.addEventListener("change", event => { const control = $("#h3CustomSizeControl"); if (control) control.hidden = event.target.value !== "custom"; });
  $("#btnApplyH3Cluster")?.addEventListener("click", applyH3Cluster);
  $("#btnRunAccessibility")?.addEventListener("click", runAccessibility);
  $("#btnClearAccessibility")?.addEventListener("click", clearAccessibility);
  function setupMapAccessibilityClick() {
    if (!mapLibre) return;
    mapLibre.on("click", event => {
      const drawer = $("#accessibilityDrawer");
      if (!drawer || drawer.hidden || $("#accessibilityType")?.value !== "service_area") return;
      accessibilityCenter = [event.lngLat.lng, event.lngLat.lat];
      if ($("#accessibilityCenterText")) $("#accessibilityCenterText").textContent = `${event.lngLat.lng.toFixed(5)}°${L("app.dir_e")}, ${event.lngLat.lat.toFixed(5)}°${L("app.dir_n")}`;
      if (accessibilityMarker) accessibilityMarker.remove();
      accessibilityMarker = new window.maplibregl.Marker({ color: "#f4d35e" }).setLngLat(accessibilityCenter).addTo(mapLibre);
      updateAccessibilityMode();
      runAccessibility();
    });
  }

  // 3D Routing Studio (zero2route3d + DİRİ)
  let routeStops = [], routeMarkers = [], routePendingStop = false;
  let currentRouteData = null, avatarMarker = null, avatarVisual = null, animFrame = null;

  function routeStopLabel(index) { return String.fromCharCode(65 + index); }

  function renderRouteStops() {
    const list = $("#routeStopsList");
    const drawerList = $("#routeStopsListDrawer");
    [list, drawerList].filter(Boolean).forEach(target => {
      target.replaceChildren();
      const rowCount = Math.max(2, routeStops.length);
      for (let index = 0; index < rowCount; index++) {
        const row = document.createElement("div");
        row.className = "route-pt";
        const tag = document.createElement("b");
        tag.className = `pt-tag ${index === 0 ? "a" : "b"}`;
        tag.textContent = routeStopLabel(index);
        const text = document.createElement("span");
        const point = routeStops[index];
        text.textContent = point ? `${point[0].toFixed(5)}°${L("app.dir_e")}, ${point[1].toFixed(5)}°${L("app.dir_n")}` : L("app.haritaya_tiklayin");
        row.append(tag, text);
        if (point && routeStops.length > 2) {
          const remove = document.createElement("button");
          remove.type = "button";
          remove.className = "route-stop-remove";
          remove.textContent = "×";
          remove.title = L("app.duragini_kaldir", { v1: routeStopLabel(index) });
          remove.addEventListener("click", () => {
            routeStops.splice(index, 1);
            renderRouteMarkers();
            renderRouteStops();
            if (routeStops.length >= 2) calculate3DRoute();
          });
          row.append(remove);
        }
        target.append(row);
      }
    });
  }

  function renderRouteMarkers() {
    routeMarkers.forEach(marker => marker.remove());
    routeMarkers = [];
    routeStops.forEach((point, index) => {
      const label = routeStopLabel(index);
      const element = document.createElement("div");
      element.className = `paretiz-point-marker marker-${index === 0 ? "a" : "b"}`;
      element.innerHTML = `<div class="marker-pulse-ring ${index === 0 ? "a" : "b"}"></div><div class="marker-badge ${index === 0 ? "a" : "b"}">${esc(label)} · ${index === 0 ? L("app.baslangic") : index === routeStops.length - 1 ? L("app.hedef") : L("app.ara_durak")}</div><div class="marker-pin ${index === 0 ? "a" : "b"}"><span>${label}</span></div>`;
      // Keep stop coordinates independent from marker-label dimensions. This
      // prevents intermediate markers appearing to drift as the map zooms.
      const lngLat = [Number(point[0].toFixed(7)), Number(point[1].toFixed(7))];
      routeMarkers.push(new window.maplibregl.Marker({ element, anchor: "bottom", offset: [0, 0], pitchAlignment: "map", rotationAlignment: "map" }).setLngLat(lngLat).addTo(mapLibre));
    });
  }

  renderRouteStops();
  
  $("#toolRoute3D")?.addEventListener("click", () => {
    const drawer = $("#routingDrawer");
    if (!drawer) return;
    const isHidden = drawer.hidden;
    drawer.hidden = !isHidden;
    if (isHidden) {
      const syntaxDrawer = $("#spaceSyntaxDrawer");
      if (syntaxDrawer) syntaxDrawer.hidden = true;
      $("#toolSpaceSyntax")?.classList.remove("active");
      const accessibilityDrawer = $("#accessibilityDrawer");
      if (accessibilityDrawer) accessibilityDrawer.hidden = true;
      $("#toolAccessibility")?.classList.remove("active");
    }
    $("#toolRoute3D")?.classList.toggle("active", isHidden);
    if (isHidden) requestAnimationFrame(() => drawer.scrollIntoView({ behavior: "smooth", block: "nearest" }));
  });
  $("#closeRouting")?.addEventListener("click", () => {
    const drawer = $("#routingDrawer");
    if (drawer) drawer.hidden = true;
    $("#toolRoute3D")?.classList.remove("active");
  });

  function clearRoute() {
    routeStops = []; routePendingStop = false; currentRouteData = null;
    if (animFrame) { cancelAnimationFrame(animFrame); animFrame = null; }
    if (avatarVisual) { avatarVisual.dispose(); avatarVisual = null; }
    if (avatarMarker) { avatarMarker.remove(); avatarMarker = null; }
    routeMarkers.forEach(marker => marker.remove()); routeMarkers = [];
    renderRouteStops();
    const res = $("#routingResults"); if (res) res.hidden = true;
    const playBtn = $("#btnPlaySimulation"); if (playBtn) playBtn.disabled = true;
    const hud = $("#simHud"); if (hud) hud.hidden = true;
    const status = $("#routeStatus");
    if (status) { status.textContent = L("app.baslangic_ve_hedef_icin_haritada"); status.className = "route-status"; }
    if (mapLibre) {
      if (mapLibre.getLayer("paretiz-route-connectors-line")) mapLibre.removeLayer("paretiz-route-connectors-line");
      if (mapLibre.getSource("paretiz-route-connectors")) mapLibre.removeSource("paretiz-route-connectors");
      if (mapLibre.getLayer("paretiz-route-line-glow")) mapLibre.removeLayer("paretiz-route-line-glow");
      if (mapLibre.getLayer("paretiz-route-line-3d")) mapLibre.removeLayer("paretiz-route-line-3d");
      if (mapLibre.getSource("paretiz-route-source")) mapLibre.removeSource("paretiz-route-source");
      if (mapLibre.getLayer("paretiz-isochrones-fill")) mapLibre.removeLayer("paretiz-isochrones-fill");
      if (mapLibre.getLayer("paretiz-isochrones-line")) mapLibre.removeLayer("paretiz-isochrones-line");
      if (mapLibre.getSource("paretiz-isochrones-source")) mapLibre.removeSource("paretiz-isochrones-source");
    }
  }
  $("#btnClearRoute")?.addEventListener("click", clearRoute);
  $("#btnClearRouteDrawer")?.addEventListener("click", clearRoute);
  function beginAddingIntermediateStop() {
    if (routeStops.length < 2) {
      const status = $("#routeStatus");
      if (status) status.textContent = L("app.once_a_ve_b_noktalarini");
      return;
    }
    if (routeStops.length >= 26) return;
    routePendingStop = true;
    const status = $("#routeStatus");
    if (status) { status.textContent = L("app.ara_duragi_icin_haritaya_tiklayin", { v1: routeStopLabel(routeStops.length) }); status.className = "route-status"; }
  }
  $("#btnAddRouteStop")?.addEventListener("click", beginAddingIntermediateStop);
  $("#btnAddRouteStopDrawer")?.addEventListener("click", beginAddingIntermediateStop);

  async function calculate3DRoute() {
    if (routeStops.length < 2) {
      showApiError(L("app.lutfen_once_haritaya_tiklayarak_a"));
      return;
    }
    const profileId = $("#routeProfile")?.value || "adult";
    const scenario = $("#routeScenario")?.value || "N0_undisrupted";
    const payload = { waypoints: routeStops, profile_id: profileId, scenario: scenario };
    const status = $("#routeStatus");
    const buttons = [$("#btnCalculateRoute"), $("#btnCalculateRouteDrawer")].filter(Boolean);
    if (status) {
      status.textContent = L("app.gercek_ibb_yol_agi_yukleniyor");
      status.className = "route-status loading";
    }
    buttons.forEach(button => { button.disabled = true; button.textContent = L("app.yol_agi_hesaplaniyor"); });
    try {
      const response = await fetch(config.apiBaseUrl + config.endpoints.routingCalculate, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail || L("app.rota_api_hatasi", { status: response.status }));
      currentRouteData = body;
      const props = currentRouteData.properties || {};
      if (!props.is_network_route || props.status !== "completed_network_route_3d") {
        throw new Error(L("app.api_bagli_gercek_yol_agi"));
      }
      
      if ($("#resDistance")) $("#resDistance").textContent = L("app.m_ag_m_toplam", { distance_m: props.distance_m, total_access_distance_m: props.total_access_distance_m });
      if ($("#resDuration")) $("#resDuration").textContent = `${props.duration_min} dk`;
      if ($("#resSlope")) $("#resSlope").textContent = props.max_slope_pct == null ? L("app.dem_verisi_yok") : `%${props.max_slope_pct} (ort: %${props.avg_slope_pct})`;
      if ($("#resCalories")) $("#resCalories").textContent = props.calories_kcal == null ? L("app.veri_yok") : `${props.calories_kcal} kcal`;
      if ($("#resAda")) $("#resAda").textContent = props.ada_compliant == null ? L("app.ada_veri_yetersiz") : L("app.ada_state", { state: props.ada_compliant ? L("app.ada_ok") : L("app.ada_not_ok") });
      if ($("#resThermal")) $("#resThermal").textContent = props.thermal_comfort_score == null ? L("app.termal_konfor_veri_yok") : L("app.termal_konfor", { thermal_comfort_score: props.thermal_comfort_score });
      if ($("#resCircuity")) $("#resCircuity").textContent = props.circuity_ratio == null ? L("app.dolambaclilik_veri_yok") : L("app.dolambaclilik_x_kus_ucusu_m", { circuity_ratio: props.circuity_ratio, crow_distance_m: props.crow_distance_m });
      if ($("#drawerRouteDist")) $("#drawerRouteDist").textContent = `${props.distance_m} m`;
      if ($("#drawerRouteDur")) $("#drawerRouteDur").textContent = `${props.duration_min} dk`;
      if ($("#drawerRouteSlope")) $("#drawerRouteSlope").textContent = props.max_slope_pct == null ? L("app.dem_yok") : `%${props.max_slope_pct}`;
      if ($("#routingDrawerResults")) $("#routingDrawerResults").hidden = false;
      if ($("#resNetworkSource")) {
        const elevation = props.elevation_source ? ` · DEM: ${props.elevation_source}` : L("app.dem_yok_2");
        $("#resNetworkSource").textContent = L("app.kaynak_yol_objesi", { route_source: props.route_source, network_feature_count: props.network_feature_count, elevation });
      }

      const warnBox = $("#routeWarnings");
      if (warnBox) {
        warnBox.innerHTML = (props.warnings || []).map(w => `<span class="route-warn-badge">${esc(w)}</span>`).join("");
      }
      const res = $("#routingResults"); if (res) res.hidden = false;
      const playBtn = $("#btnPlaySimulation");
      if (playBtn) { playBtn.disabled = !(props.waypoints?.length > 1); playBtn.textContent = L("app.3b_kamera_animasyonunu_baslat"); }
      if (status) {
        const legText = props.is_multi_stop_route ? L("app.durak_etap", { stop_count: props.stop_count, v2: props.legs?.length || 0 }) : "";
        status.textContent = L("app.gercek_ag_rotasi_yol_a", { legText, network_feature_count: props.network_feature_count, origin_snap_distance_m: props.origin_snap_distance_m, v4: routeStopLabel(routeStops.length - 1), destination_snap_distance_m: props.destination_snap_distance_m });
        status.className = "route-status";
      }

      // Render 3D Route Line on MapLibre
      if (mapLibre) {
        if (mapLibre.getLayer("paretiz-route-line-3d")) mapLibre.removeLayer("paretiz-route-line-3d");
        if (mapLibre.getLayer("paretiz-route-line-glow")) mapLibre.removeLayer("paretiz-route-line-glow");
        if (mapLibre.getLayer("paretiz-route-connectors-line")) mapLibre.removeLayer("paretiz-route-connectors-line");
        if (mapLibre.getSource("paretiz-route-connectors")) mapLibre.removeSource("paretiz-route-connectors");
        if (mapLibre.getSource("paretiz-route-source")) mapLibre.removeSource("paretiz-route-source");
        
        mapLibre.addSource("paretiz-route-source", { type: "geojson", data: currentRouteData });
        mapLibre.addLayer({
          id: "paretiz-route-line-glow",
          type: "line",
          source: "paretiz-route-source",
          paint: { "line-color": "#60d6c6", "line-width": 12, "line-opacity": 0.24, "line-blur": 5 }
        });
        mapLibre.addLayer({
          id: "paretiz-route-line-3d",
          type: "line",
          source: "paretiz-route-source",
          paint: {
            "line-color": "#60d6c6",
            "line-width": 5,
            "line-opacity": 0.95
          }
        });
        const connectors = props.access_connectors || [];
        if (connectors.length) {
          mapLibre.addSource("paretiz-route-connectors", {
            type: "geojson",
            data: {
              type: "FeatureCollection",
              features: connectors.map(connector => ({
                type: "Feature",
                properties: { role: connector.role },
                geometry: { type: connector.type, coordinates: connector.coordinates }
              }))
            }
          });
          mapLibre.addLayer({
            id: "paretiz-route-connectors-line",
            type: "line",
            source: "paretiz-route-connectors",
            paint: {
              "line-color": "#ef9d80",
              "line-width": 3,
              "line-dasharray": [1.5, 1.5],
              "line-opacity": 0.95
            }
          });
        }
        const coordinates = currentRouteData.geometry?.coordinates || [];
        if (coordinates.length > 1) {
          const firstCoordinate = [coordinates[0][0], coordinates[0][1]];
          const bounds = coordinates.reduce(
            (box, coordinate) => box.extend([coordinate[0], coordinate[1]]),
            new window.maplibregl.LngLatBounds(firstCoordinate, firstCoordinate)
          );
          mapLibre.fitBounds(bounds, { padding: 90, pitch: 50, duration: 900 });
        }
      }
    } catch (err) {
      currentRouteData = null;
      const results = $("#routingResults"); if (results) results.hidden = true;
      const playBtn = $("#btnPlaySimulation"); if (playBtn) playBtn.disabled = true;
      if (status) { status.textContent = err instanceof Error ? err.message : L("app.rota_hesaplanamadi"); status.className = "route-status error"; }
      console.error("3D route error:", err);
    } finally {
      buttons.forEach(button => {
        button.disabled = false;
        button.textContent = button.id === "btnCalculateRouteDrawer" ? L("app.hesapla") : L("app.3b_ag_rotasi_hesapla");
      });
    }
  }
  $("#btnCalculateRoute")?.addEventListener("click", calculate3DRoute);

  function createThreeAvatarMarker(profileId, styleId) {
    const element = document.createElement("div");
    element.className = "route-avatar";
    const profileIcons = { adult: "🏃", older_adult: "🧓", child: "🧒", stroller: "👩‍🍼", wheelchair: "♿", thermal_sensitive: "☂️" };
    
    if (!window.THREE) {
      element.classList.add("avatar-fallback");
      element.innerHTML = `<span>${profileIcons[profileId] || "🏃"}</span>`;
      return { element, update() {}, dispose() {} };
    }
    
    const THREE = window.THREE;
    const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    renderer.setSize(42, 56, false);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    element.append(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.OrthographicCamera(-1.3, 1.3, 1.8, -1.8, 0.1, 40);
    camera.position.set(4.5, 3.2, 6.5);
    camera.lookAt(0, 1.2, 0);

    scene.add(new THREE.HemisphereLight(0xffffff, 0x1a2e30, 2.6));
    const key = new THREE.DirectionalLight(0xffffff, 3.4);
    key.position.set(4, 7, 5);
    scene.add(key);

    const palette = {
      urban: { shirt: 0x1f9b8e, trousers: 0x24343d, accent: 0xef9d80 },
      sport: { shirt: 0xe06b50, trousers: 0x1f2937, accent: 0x60d6c6 },
      night: { shirt: 0x6366f1, trousers: 0x0f172a, accent: 0xfacc15 }
    }[styleId] || { shirt: 0x1f9b8e, trousers: 0x24343d, accent: 0xef9d80 };

    const skinMat = new THREE.MeshStandardMaterial({ color: 0xdca682, roughness: 0.8 });
    const shirtMat = new THREE.MeshStandardMaterial({ color: palette.shirt, roughness: 0.7 });
    const pantsMat = new THREE.MeshStandardMaterial({ color: palette.trousers, roughness: 0.75 });
    const accentMat = new THREE.MeshStandardMaterial({ color: palette.accent, roughness: 0.55, metalness: 0.15 });
    const darkMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.5, metalness: 0.3 });
    const silverHairMat = new THREE.MeshStandardMaterial({ color: 0xd1d5db, roughness: 0.9 });
    const parasolMat = new THREE.MeshStandardMaterial({ color: 0xfef08a, roughness: 0.4, transparent: true, opacity: 0.9 });

    const person = new THREE.Group();
    scene.add(person);

    const mesh = (geom, mat, parent = person) => {
      const m = new THREE.Mesh(geom, mat);
      parent.add(m);
      return m;
    };

    const isChild = profileId === "child";
    const isOlder = profileId === "older_adult";
    const isWheelchair = profileId === "wheelchair";
    const isStroller = profileId === "stroller";
    const isThermal = profileId === "thermal_sensitive";

    if (isChild) person.scale.setScalar(0.72);
    if (isOlder) person.rotation.z = -0.07;

    // Head, Hair, Torso
    const torso = mesh(new THREE.CapsuleGeometry(0.34, 0.68, 6, 12), shirtMat);
    torso.position.y = isWheelchair ? 1.35 : 1.55;

    const head = mesh(new THREE.SphereGeometry(0.28, 20, 16), skinMat);
    head.position.y = isWheelchair ? 2.15 : 2.38;

    const hairMat = isOlder ? silverHairMat : darkMat;
    const hair = mesh(new THREE.SphereGeometry(0.29, 20, 12, 0, Math.PI * 2, 0, Math.PI / 2), hairMat);
    hair.position.y = isWheelchair ? 2.22 : 2.45;

    // Arms
    const leftArm = new THREE.Group(), rightArm = new THREE.Group();
    leftArm.position.set(-0.42, isWheelchair ? 1.65 : 1.86, 0);
    rightArm.position.set(0.42, isWheelchair ? 1.65 : 1.86, 0);
    person.add(leftArm);
    person.add(rightArm);

    mesh(new THREE.CapsuleGeometry(0.1, 0.68, 4, 8), shirtMat, leftArm).position.y = -0.34;
    mesh(new THREE.CapsuleGeometry(0.1, 0.68, 4, 8), shirtMat, rightArm).position.y = -0.34;

    // Legs & Shoes
    const leftLeg = new THREE.Group(), rightLeg = new THREE.Group();
    leftLeg.position.set(-0.18, isWheelchair ? 0.95 : 1.08, 0);
    rightLeg.position.set(0.18, isWheelchair ? 0.95 : 0, 0);
    person.add(leftLeg);
    person.add(rightLeg);

    mesh(new THREE.CapsuleGeometry(0.12, 0.78, 4, 8), pantsMat, leftLeg).position.y = -0.42;
    mesh(new THREE.CapsuleGeometry(0.12, 0.78, 4, 8), pantsMat, rightLeg).position.y = -0.42;
    mesh(new THREE.BoxGeometry(0.24, 0.15, 0.44), darkMat, leftLeg).position.set(0, -0.88, 0.1);
    mesh(new THREE.BoxGeometry(0.24, 0.15, 0.44), darkMat, rightLeg).position.set(0, -0.88, 0.1);

    // Profile-Specific Accessories
    let wheelL = null, wheelR = null, parasolDome = null;

    if (isWheelchair) {
      leftLeg.rotation.x = rightLeg.rotation.x = -1.15;
      leftArm.rotation.x = rightArm.rotation.x = 0.55;
      const seat = mesh(new THREE.BoxGeometry(0.85, 0.1, 0.75), darkMat);
      seat.position.set(0, 0.78, 0);
      const backrest = mesh(new THREE.BoxGeometry(0.85, 0.75, 0.08), darkMat);
      backrest.position.set(0, 1.22, -0.35);

      wheelL = mesh(new THREE.TorusGeometry(0.52, 0.065, 10, 28), accentMat);
      wheelL.rotation.y = Math.PI / 2;
      wheelL.position.set(-0.52, 0.58, 0);

      wheelR = mesh(new THREE.TorusGeometry(0.52, 0.065, 10, 28), accentMat);
      wheelR.rotation.y = Math.PI / 2;
      wheelR.position.set(0.52, 0.58, 0);
    } else if (isStroller) {
      leftArm.rotation.x = rightArm.rotation.x = -0.65;
      const basket = mesh(new THREE.BoxGeometry(0.72, 0.36, 0.75), accentMat);
      basket.position.set(0, 0.72, 0.72);
      basket.rotation.x = -0.15;
      const canopy = mesh(new THREE.SphereGeometry(0.38, 12, 10, 0, Math.PI, 0, Math.PI / 2), darkMat);
      canopy.position.set(0, 0.95, 0.65);
      canopy.rotation.x = -0.3;

      wheelL = mesh(new THREE.TorusGeometry(0.2, 0.045, 8, 20), darkMat);
      wheelL.position.set(-0.35, 0.32, 0.72);
      wheelR = mesh(new THREE.TorusGeometry(0.2, 0.045, 8, 20), darkMat);
      wheelR.position.set(0.35, 0.32, 0.72);

      const handle = mesh(new THREE.CylinderGeometry(0.03, 0.03, 1.1, 8), darkMat);
      handle.position.set(0, 1.15, 0.32);
      handle.rotation.x = -0.7;
    } else if (isOlder) {
      const cane = mesh(new THREE.CylinderGeometry(0.025, 0.03, 1.42, 8), accentMat);
      cane.position.set(0.55, 0.72, 0.18);
      cane.rotation.z = -0.06;
      const caneHandle = mesh(new THREE.TorusGeometry(0.08, 0.025, 6, 12, Math.PI), accentMat);
      caneHandle.position.set(0.55, 1.42, 0.18);
      caneHandle.rotation.x = Math.PI / 2;
    } else if (isChild) {
      const backpack = mesh(new THREE.BoxGeometry(0.48, 0.52, 0.28), accentMat);
      backpack.position.set(0, 1.48, -0.32);
      const cap = mesh(new THREE.CylinderGeometry(0.32, 0.32, 0.06, 16), accentMat);
      cap.position.set(0, 2.52, 0.08);
      cap.rotation.x = 0.1;
    } else if (isThermal) {
      const pole = mesh(new THREE.CylinderGeometry(0.02, 0.02, 1.9, 8), darkMat);
      pole.position.set(0.42, 2.1, 0.15);
      pole.rotation.z = -0.15;
      parasolDome = mesh(new THREE.SphereGeometry(0.72, 16, 10, 0, Math.PI * 2, 0, Math.PI / 2.2), parasolMat);
      parasolDome.position.set(0.42, 3.0, 0.15);
      parasolDome.rotation.x = Math.PI;
    }

    const groundShadow = mesh(new THREE.CircleGeometry(0.68, 28), new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.28 }));
    groundShadow.rotation.x = -Math.PI / 2;
    groundShadow.position.y = -0.04;

    renderer.render(scene, camera);

    return {
      element,
      update(phase, bearing) {
        const strideAmp = isOlder ? 0.32 : isChild ? 0.65 : 0.55;
        const stride = isWheelchair ? 0 : Math.sin(phase) * strideAmp;

        if (!isWheelchair) {
          leftLeg.rotation.x = stride;
          rightLeg.rotation.x = -stride;
          if (!isStroller) {
            leftArm.rotation.x = -stride * 0.75;
            rightArm.rotation.x = stride * 0.75;
          }
          person.position.y = Math.abs(Math.sin(phase * 2)) * 0.04;
        } else {
          leftLeg.rotation.x = rightLeg.rotation.x = -1.15;
          leftArm.rotation.x = rightArm.rotation.x = 0.55 + Math.sin(phase) * 0.25;
          person.position.y = 0;
        }

        person.rotation.y = THREE.MathUtils.degToRad(-bearing * 0.2);

        if (wheelL) { wheelL.rotation.x -= 0.1; }
        if (wheelR) { wheelR.rotation.x -= 0.1; }
        if (parasolDome) { parasolDome.rotation.y += 0.02; }

        renderer.render(scene, camera);
      },
      dispose() {
        scene.traverse(obj => {
          obj.geometry?.dispose?.();
          if (Array.isArray(obj.material)) obj.material.forEach(m => m.dispose());
          else obj.material?.dispose?.();
        });
        renderer.dispose();
      }
    };
  }

  function stopSimulation() {
    if (animFrame) { cancelAnimationFrame(animFrame); animFrame = null; }
    const playButton = $("#btnPlaySimulation");
    const drawerPlayButton = $("#btnPlaySimDrawer");
    if (playButton) { playButton.disabled = false; playButton.textContent = "↻ 3B Animasyonu Tekrar Oynat"; }
    if (drawerPlayButton) { drawerPlayButton.disabled = false; drawerPlayButton.textContent = L("app.3b_simulasyonu_tekrar_oynat"); }
  }

  function playSimulation() {
    const waypoints = currentRouteData?.properties?.waypoints || [];
    if (waypoints.length < 2 || !mapLibre) return;
    if (animFrame) {
      stopSimulation();
      return;
    }
    if (avatarVisual) { avatarVisual.dispose(); avatarVisual = null; }
    if (avatarMarker) avatarMarker.remove();

    const hud = $("#simHud");
    if (hud) hud.hidden = false;
    const playButton = $("#btnPlaySimulation");
    const drawerPlayButton = $("#btnPlaySimDrawer");
    if (playButton) { playButton.disabled = false; playButton.textContent = "⏹ 3B Animasyonu Durdur"; }
    if (drawerPlayButton) { drawerPlayButton.disabled = false; drawerPlayButton.textContent = L("app.3b_simulasyonu_durdur"); }

    const styleId = document.querySelector(".avatar-ribbon button.selected")?.dataset.avatarStyle || "urban";
    avatarVisual = createThreeAvatarMarker($("#routeProfile")?.value || "adult", styleId);
    const markerElement = avatarVisual.element;
    avatarMarker = new window.maplibregl.Marker({ element: markerElement, anchor: "bottom" })
      .setLngLat([waypoints[0].lon, waypoints[0].lat])
      .addTo(mapLibre);

    const routeDistance = Number(waypoints.at(-1).dist_m) || 1;
    const durationMs = Math.min(18000, Math.max(8000, routeDistance * 5));
    const startedAt = performance.now();

    function frame(now) {
      const progress = Math.min(1, (now - startedAt) / durationMs);
      const targetDistance = progress * routeDistance;
      let index = 1;
      while (index < waypoints.length && Number(waypoints[index].dist_m) < targetDistance) index++;
      index = Math.min(index, waypoints.length - 1);
      const previous = waypoints[index - 1];
      const next = waypoints[index];
      const segmentLength = Math.max(0.001, Number(next.dist_m) - Number(previous.dist_m));
      const local = Math.max(0, Math.min(1, (targetDistance - Number(previous.dist_m)) / segmentLength));
      const interpolate = (a, b) => Number(a) + (Number(b) - Number(a)) * local;
      const longitude = interpolate(previous.lon, next.lon);
      const latitude = interpolate(previous.lat, next.lat);
      const bearing = interpolate(previous.bearing_deg || 0, next.bearing_deg || 0);
      const elevation = previous.ele == null || next.ele == null ? null : interpolate(previous.ele, next.ele);
      const slope = previous.slope_pct == null || next.slope_pct == null ? null : interpolate(previous.slope_pct, next.slope_pct);
      const speed = interpolate(previous.speed_mps || 0, next.speed_mps || 0);

      avatarMarker.setLngLat([longitude, latitude]);
      avatarVisual.update(progress * Math.PI * 20, bearing);

      if ($("#simProgress")) $("#simProgress").textContent = `%${Math.round(progress * 100)}`;
      if ($("#simSpeed")) $("#simSpeed").textContent = `${speed.toFixed(2)} m/s`;
      if ($("#simElev")) $("#simElev").textContent = elevation == null ? L("app.dem_verisi_yok") : `${elevation.toFixed(1)} m`;
      if ($("#simSlope")) $("#simSlope").textContent = slope == null ? "—" : `%${slope.toFixed(1)}`;
      if ($("#simBearing")) $("#simBearing").textContent = `${Math.round(bearing)}°`;

      if (progress < 1) {
        animFrame = requestAnimationFrame(frame);
      } else {
        stopSimulation();
      }
    }

    // Keep the user's map view and bearing fixed; the avatar alone turns as
    // it follows the network heading.
    animFrame = requestAnimationFrame(frame);
  }
  $("#btnPlaySimulation")?.addEventListener("click", playSimulation);
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && animFrame) stopSimulation();
  });

  // Map Click Handler for Route Origin/Destination Setting
  function setupMapRouteClick() {
    if (!mapLibre) return;
    mapLibre.on("click", event => {
      const drawer = $("#routingDrawer");
      if (!drawer || drawer.hidden) return;
      const pt = [Number(event.lngLat.lng.toFixed(7)), Number(event.lngLat.lat.toFixed(7))];
      if (routeStops.length < 2 || routePendingStop) {
        routeStops.push(pt);
        routePendingStop = false;
        renderRouteStops();
        renderRouteMarkers();
        if (routeStops.length >= 2) calculate3DRoute();
      }
    });
  }
  $("#pilotOptimize")?.addEventListener("click", async () => {
    const button = $("#pilotOptimize"), unitId = $("#pilotUnit").value, budget = Number($("#pilotBudget").value);
    clearPilotKpis();
    if (!unitId || !Number.isFinite(budget) || budget < 0) { showPilotMessage(L("app.pilot_dogrulanamadi"), L("app.bir_birim_sec_ve_sifir"), true); return; }
    const payload = {
      unit_id: unitId,
      profile_id: $("#pilotProfile").value,
      planning_mode: $("#pilotMode")?.value || "everyday_accessibility",
      scenario: $("#pilotScenario").value,
      budget_proxy: budget,
      max_demands: 10,
      max_existing_parks: 8,
      max_create_candidates: 4,
      max_upgrade_candidates: 4,
      population_size: 12,
      generations: 4,
      max_evaluations: 60,
      seed: 101
    };
    button.disabled = true; button.setAttribute("aria-busy", "true"); button.textContent = L("app.pilot_araniyor"); $("#pilotProgress").textContent = L("app.gercek_ag_maliyeti_ve_kapasite");
    try {
      const response = await fetch(config.apiBaseUrl + config.endpoints.pilotOptimize, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(payload) });
      if (!response.ok) { showPilotMessage(L("app.pilot_api_hatasi"), await pilotError(response), true); $("#pilotProgress").textContent = L("app.pilot_tamamlanamadi"); return; }
      const result = await response.json(); renderPilotResult(result); $("#pilotProgress").textContent = result.status === "completed_pilot" ? L("app.pilot_tamamlandi_tez_sonucu_degildir") : L("app.pilot_engellendi", { v1: result.status || L("app.unknown_reason") });
    } catch (error) { showPilotMessage(L("app.pilot_baglanti_hatasi"), error instanceof Error ? error.message : L("app.yerel_api_ye_erisilemedi"), true); $("#pilotProgress").textContent = L("app.pilot_baglantisi_kurulamadi"); }
    finally { button.disabled = false; button.removeAttribute("aria-busy"); button.textContent = L("app.pilot_pareto_ara"); }
  });
  $("#runButton").addEventListener("click", async () => {
    const button = $("#runButton"), profileId = $("#routeProfile")?.value || $("#routeProfileDrawer")?.value || "adult", budgetProxy = Number($("#budget").value);
    const interventionTypes = [...document.querySelectorAll(".chip.on")].map(item => item.dataset.intervention);
    if (!profileId || !Number.isFinite(budgetProxy) || !interventionTypes.length) { $("#nextTitle").textContent = L("app.senaryo_dogrulanamadi"); $("#nextCopy").textContent = L("app.bir_profil_butce_ve_en"); return; }
    const payload = { name: `paretiz-${profileId}-${Date.now()}`, profile_id: profileId, budget_proxy: budgetProxy, intervention_types: interventionTypes, seeds: [101, 202, 303, 404, 505, 606, 707, 808, 909, 1010] };
    button.disabled = true; button.textContent = L("app.calisma_kaydediliyor");
    try {
      const validationResponse = await fetch(config.apiBaseUrl + config.endpoints.scenarioValidate, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(payload) });
      if (!validationResponse.ok) throw new Error(validationResponse.status);
      const validation = await validationResponse.json();
      if (!validation.valid) throw new Error("scenario_invalid");
      const response = await fetch(config.apiBaseUrl + config.endpoints.runs, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(payload) });
      if (!response.ok) throw new Error(response.status);
      const registered = await response.json(); const status = first(registered.status, registered.run?.status);
      $("#runName").textContent = renderValue(first(registered.name, registered.run?.name, registered.id, registered.run?.id));
      $("#evidenceState").textContent = status === "registered_not_executed" ? L("app.saved") : renderValue(status);
      setReadiness("#readyRun", "ready", status === "registered_not_executed" ? L("app.kaydedildi_yurutulmedi") : L("app.kayit_guncellendi"));
      $("#nextTitle").textContent = status === "registered_not_executed" ? L("app.calisma_kaydedildi_henuz_yurutulmedi") : L("app.calisma_kaydi_guncellendi");
      $("#nextCopy").textContent = status === "registered_not_executed" ? L("app.bu_kayit_yalnizca_deney_tanimidir") : L("app.sunucunun_bildirdigi_calisma_durumu_kanit");
      try { const runs = await get(config.endpoints.runs); const records = renderRecentRuns(runs); setReadiness("#readyRun", records.length ? "ready" : "waiting", records.length ? L("app.kayit_son_kayit_yurutulmedi", { length: records.length }) : L("app.kayit_yok")); } catch (_) { /* Registration succeeded; only the refreshed list is unavailable. */ }
    } catch (_) { $("#nextTitle").textContent = L("app.calisma_kaydedilemedi"); $("#nextCopy").textContent = L("app.yerel_api_calistirma_kaydini_kabul"); }
  });

  setupNavigationTabs();
  initMapLibre();
  loadData();
  renderMathFormulas();
  // Language switch (paretiz-ui.js has already re-applied the static data-i18n text): re-render what app.js wrote.
  document.addEventListener("paretiz:lang", () => {
    initializeProfileRibbons();
    const vault = $("#evidenceVault");
    const vaultState = vault?.querySelector(".vault-state");
    if (vaultState) vaultState.textContent = vault.open ? L("app.acik") : L("app.kapali");
    const layerToggle = $("#toggleLayerPanel");
    if (layerToggle && $("#layerPanelBody")?.hidden) { layerToggle.textContent = L("app.katman_panelini_ac"); layerToggle.title = L("app.katman_panelini_genislet"); }
    if ($("#pilotMode")) $("#pilotMode").dispatchEvent(new Event("change"));
    if (lastPilotResult) renderPilotResult(lastPilotResult); else clearPilotKpis();
    loadData();
    renderMathFormulas();
  });
  // Instead of re-fetching all data every 5 s, watch the open /api/health probe: a new source
  // fingerprint means the server runs new code (offer a reload); a new publication timestamp means
  // new paretiz_core runs (refresh the run list and summaries).
  let servedFingerprint = null, publishedStamp;
  async function watchServer() {
    try {
      const health = await window.fetch("/api/health", { cache: "no-store", headers: { Accept: "application/json" } }).then(r => r.json());
      if (servedFingerprint && health.source_fingerprint && health.source_fingerprint !== servedFingerprint) showReloadNotice();
      servedFingerprint = servedFingerprint || health.source_fingerprint;
      const stamp = health.final_runs?.generated_at ?? null;
      if (publishedStamp !== undefined && stamp !== publishedStamp) {
        window.PARETIZ_FINAL_RUNS?.load();
        loadData();
      }
      publishedStamp = stamp;
      document.documentElement.dataset.servedFingerprint = servedFingerprint || "";
    } catch (_) { /* server temporarily unreachable; next probe retries */ }
  }
  function showReloadNotice() {
    if ($("#reloadNotice")) return;
    const box = document.createElement("div");
    box.id = "reloadNotice"; box.className = "reload-notice"; box.setAttribute("role", "status");
    const text = document.createElement("span"); text.textContent = L("app.sunucu_yeni_kodla_yeniden_baslatildi");
    const button = document.createElement("button"); button.type = "button"; button.className = "primary"; button.textContent = L("app.sayfayi_yenile");
    button.addEventListener("click", () => window.location.reload());
    box.append(text, button); document.body.append(box);
  }
  watchServer();
  window.setInterval(watchServer, config.healthPollMs || 30000);
});
