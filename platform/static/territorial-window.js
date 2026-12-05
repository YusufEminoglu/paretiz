(function () {
  "use strict";

  const config = window.PARKOPT_CONFIG;
  const L = (key, params) => window.PARETIZ.t(key, params);
  const $ = selector => document.querySelector(selector);
  const state = {
    scale: "mahalle",
    catalog: null,
    map: null,
    mapReady: null,
    currentData: null,
    opener: null,
    requestId: 0,
    cache: new Map(),
  };

  const defaultMetrics = { mahalle: "acil_yetersizlik", h3: "ag_2sfca_800" };
  const scaleMeta = {
    mahalle: { get title() { return L("tw.mahalle_analiz_haritasi"); }, get eyebrow() { return L("tw.mahalle_olcegi"); }, get unit() { return L("tw.unit_mahalle"); } },
    h3: { get title() { return L("tw.h3_grid_analiz_haritasi"); }, get eyebrow() { return L("tw.gercek_h3_r9_olcegi"); }, get unit() { return L("tw.h3_hucresi"); } },
  };

  function number(value, digits = 2) {
    const numeric = Number(value);
    if (!Number.isFinite(numeric)) return "—";
    return new Intl.NumberFormat("tr-TR", { maximumFractionDigits: digits }).format(numeric);
  }

  function escapeHtml(value) {
    return String(value ?? "—").replace(/[&<>'"]/g, character => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;"
    })[character]);
  }

  async function requestJson(path) {
    const response = await window.fetch(config.apiBaseUrl + path, { headers: { Accept: "application/json" } });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
    return payload;
  }

  async function loadCatalog() {
    if (state.catalog) return state.catalog;
    state.catalog = await requestJson(config.endpoints.intelligenceCatalog);
    if ($("#mahalleTopCount")) $("#mahalleTopCount").textContent = number(state.catalog.mahalle_sayisi, 0);
    if ($("#gridTopCount")) $("#gridTopCount").textContent = number(state.catalog.h3_grid_sayisi, 0);
    return state.catalog;
  }

  function mapStyle() {
    return {
      version: 8,
      sources: {
        satellite: {
          type: "raster",
          tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
          tileSize: 256,
          attribution: "© Esri World Imagery",
        },
      },
      layers: [{ id: "territorial-base", type: "raster", source: "satellite" }],
    };
  }

  function ensureMap() {
    if (state.mapReady) return state.mapReady;
    if (!window.maplibregl) return Promise.reject(new Error(L("tw.maplibre_harita_motoru_yuklenemedi")));
    state.map = new window.maplibregl.Map({
      container: "territorialMapCanvas",
      style: mapStyle(),
      center: [27.142, 38.423],
      zoom: 10.3,
      pitch: 0,
      bearing: 0,
      attributionControl: true,
    });
    state.map.addControl(new window.maplibregl.NavigationControl({ visualizePitch: true }), "bottom-right");
    state.mapReady = new Promise((resolve, reject) => {
      state.map.once("load", () => {
        state.map.on("click", event => {
          if (!state.map.getLayer("territorial-window-fill")) return;
          const features = state.map.queryRenderedFeatures(event.point, { layers: ["territorial-window-fill"] });
          if (features[0]) renderSelection(features[0].properties || {});
        });
        state.map.on("mousemove", event => {
          if (!state.map.getLayer("territorial-window-fill")) return;
          const features = state.map.queryRenderedFeatures(event.point, { layers: ["territorial-window-fill"] });
          state.map.getCanvas().style.cursor = features.length ? "pointer" : "";
        });
        resolve(state.map);
      });
      state.map.once("error", event => {
        if (!state.map.loaded()) reject(event.error || new Error(L("tw.analiz_haritasi_baslatilamadi")));
      });
    });
    return state.mapReady;
  }

  function populateMetrics() {
    const select = $("#territorialWindowMetric");
    const metrics = state.catalog?.metrikler?.[state.scale] || {};
    if (!select) return;
    const previous = select.value;
    select.replaceChildren(...Object.entries(metrics).map(([key, item]) => {
      const option = document.createElement("option");
      option.value = key;
      option.textContent = `${item.etiket} · ${item.birim}`;
      return option;
    }));
    select.value = Object.hasOwn(metrics, previous) ? previous : defaultMetrics[state.scale];
  }

  function updateScaleUi() {
    const meta = scaleMeta[state.scale];
    $("#territorialWindowTitle").textContent = meta.title;
    $("#territorialWindowScaleEyebrow").textContent = meta.eyebrow;
    document.querySelectorAll("[data-territorial-scale]").forEach(button => {
      const active = button.dataset.territorialScale === state.scale;
      button.setAttribute("aria-selected", String(active));
      button.tabIndex = active ? 0 : -1;
    });
    document.querySelectorAll("[data-territorial-open]").forEach(button => {
      const active = button.dataset.territorialOpen === state.scale && !$("#territorialMapWindow").hidden;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    populateMetrics();
    $("#territorialWindowGiniResults").hidden = true;
    $("#territorialWindowGiniNote").textContent = L("tw.secili_olcek_ve_gosterge_icin");
    $("#territorialWindowSelectionTitle").textContent = L("tw.henuz_secim_yok");
    $("#territorialWindowSelectionFacts").innerHTML = `<p>${window.PARETIZ.th("tw.pick_unit_hint", { unit: meta.unit })}</p>`;
  }

  function removeAnalysisLayers() {
    ["territorial-window-boundary", "territorial-window-outline", "territorial-window-fill"].forEach(id => {
      if (state.map?.getLayer(id)) state.map.removeLayer(id);
    });
    if (state.map?.getSource("territorial-window-boundary-source")) state.map.removeSource("territorial-window-boundary-source");
    if (state.map?.getSource("territorial-window-source")) state.map.removeSource("territorial-window-source");
  }

  function geoBounds(data) {
    const bounds = new window.maplibregl.LngLatBounds();
    const visit = coordinates => {
      if (!Array.isArray(coordinates)) return;
      if (coordinates.length >= 2 && Number.isFinite(Number(coordinates[0])) && Number.isFinite(Number(coordinates[1]))) {
        bounds.extend([Number(coordinates[0]), Number(coordinates[1])]);
        return;
      }
      coordinates.forEach(visit);
    };
    (data.features || []).forEach(feature => visit(feature.geometry?.coordinates));
    return bounds.isEmpty() ? null : bounds;
  }

  async function addAnalysisLayer(data) {
    removeAnalysisLayers();
    const props = data.properties || {};
    let minimum = Number.isFinite(Number(props.yuzde5)) ? Number(props.yuzde5) : Number(props.minimum || 0);
    let midpoint = Number.isFinite(Number(props.medyan)) ? Number(props.medyan) : Number(props.ortalama);
    let maximum = Number.isFinite(Number(props.yuzde95)) ? Number(props.yuzde95) : Number(props.maksimum);
    if (!Number.isFinite(minimum)) minimum = 0;
    if (!Number.isFinite(maximum) || maximum <= minimum) maximum = minimum + 1;
    if (!Number.isFinite(midpoint) || midpoint <= minimum || midpoint >= maximum) midpoint = minimum + (maximum - minimum) / 2;
    state.map.addSource("territorial-window-source", { type: "geojson", data });
    state.map.addLayer({
      id: "territorial-window-fill",
      type: "fill",
      source: "territorial-window-source",
      paint: {
        "fill-color": ["case", ["==", ["get", "deger"], null], "#87918d",
          ["interpolate", ["linear"], ["to-number", ["get", "deger"]],
            minimum, "#173f5f", midpoint, "#168f83", maximum, "#e56f51"]],
        "fill-opacity": ["case", ["==", ["get", "deger"], null], .13, .73],
      },
    });
    state.map.addLayer({
      id: "territorial-window-outline",
      type: "line",
      source: "territorial-window-source",
      paint: {
        "line-color": ["case", ["==", ["get", "deger"], null], "rgba(210,220,216,.28)", "rgba(255,255,255,.78)"],
        "line-width": state.scale === "h3" ? .4 : 1.15,
      },
    });
    if (state.scale === "h3" && props.fur_boundary) {
      state.map.addSource("territorial-window-boundary-source", {
        type: "geojson",
        data: { type: "Feature", properties: {}, geometry: props.fur_boundary },
      });
      state.map.addLayer({
        id: "territorial-window-boundary",
        type: "line",
        source: "territorial-window-boundary-source",
        paint: { "line-color": "#f7f2dc", "line-width": 2.2, "line-opacity": .92 },
      });
    }
    const bounds = geoBounds(data);
    if (bounds) state.map.fitBounds(bounds, { padding: 42, duration: 650, maxZoom: state.scale === "h3" ? 11.5 : 11.2 });
    await new Promise(resolve => {
      let finished = false;
      const complete = () => {
        if (finished) return;
        finished = true;
        state.map.off("idle", complete);
        resolve();
      };
      state.map.on("idle", complete);
      window.setTimeout(complete, 4000);
    });
    const rendered = state.map.queryRenderedFeatures({ layers: ["territorial-window-fill"] }).length;
    $("#territorialMapCanvas").dataset.renderedFeatureCount = String(rendered);
  }

  function renderSummary(data) {
    const props = data.properties || {};
    $("#territorialWindowMetricTitle").textContent = props.metrik_etiketi || L("tw.gosterge");
    $("#territorialWindowUniverse").textContent = L("tw.label_pair", { v1: props.evren || L("main.izmir_fur_analiz_evreni"), v2: props.birim || "—" });
    $("#territorialWindowCount").textContent = number(props.donen_kayit, 0);
    $("#territorialWindowMin").textContent = number(props.minimum);
    $("#territorialWindowMean").textContent = number(props.ortalama);
    $("#territorialWindowMax").textContent = number(props.maksimum);
    $("#territorialWindowLegendText").textContent = L("tw.saglam_renk_araligi_5_95", { metrik_etiketi: props.metrik_etiketi, birim: props.birim });
    const h3Counts = state.scale === "h3"
      ? L("tw.deger_null", { v1: number(props.gecerli_deger_sayisi, 0), v2: number(props.null_hucre_sayisi, 0) })
      : "";
    $("#territorialWindowSourceState").textContent = `${number(props.donen_kayit, 0)} ${scaleMeta[state.scale].unit}${h3Counts} · EPSG:5253`;
    $("#territorialWindowMapStatus").textContent = state.scale === "h3"
      ? L("tw.haritada_gercek_h3_r_tam", { metrik_etiketi: props.metrik_etiketi, h3_resolution: props.h3_resolution })
      : L("tw.haritada_yalniz_mahalle_geometrileri", { metrik_etiketi: props.metrik_etiketi });
  }

  function renderSelection(properties) {
    const metric = properties.metrik_etiketi || L("tw.gosterge");
    const title = state.scale === "mahalle"
      ? (properties.mahalle_key || properties.unit_id || L("tw.mahalle"))
      : (properties.h3_index || properties.unit_id || L("tw.h3_hucresi"));
    const facts = state.scale === "mahalle"
      ? [
          [metric, `${number(properties.deger)} ${properties.birim || ""}`],
          [L("tw.ilce"), properties.ilce_key],
          [L("tw.nufus"), number(properties.pop_total, 0)],
          [L("tw.kirilganlik"), number(properties.vulnerability_index, 3)],
          [L("tw.acil_yetersizlik"), number(properties.insufficiency_rate, 3)],
          [L("tw.ag_2sfca"), L("tw.m2_kisi", { v1: number(properties.gaussian_2sfca_m2_per_person) })],
        ]
      : [
          [metric, `${number(properties.deger)} ${properties.birim || ""}`],
          [L("tw.h3_indeksi"), properties.h3_index || properties.unit_id],
          [L("tw.h3_cozunurlugu"), `r${properties.h3_resolution}`],
          [L("tw.fur_ile_ortusme"), `%${number(Number(properties.fur_overlap_share) * 100, 1)}`],
          [L("tw.kaynak_250_m_hucresi"), number(properties.source_250m_cell_count, 0)],
          [L("tw.dasimetrik_nufus"), number(properties.population_2024_dasymetric, 1)],
          [L("tw.aga_baglanti"), `${number(properties.green_2sfca_network_snap_distance_m)} m`],
          [L("tw.800_m_ag_2sfca"), L("tw.m2_kisi", { v1: number(properties.green_2sfca_800m_access_m2_per_person) })],
        ];
    $("#territorialWindowSelectionTitle").textContent = title;
    $("#territorialWindowSelectionFacts").innerHTML = `<dl>${facts.map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`).join("")}</dl>`;
  }

  async function loadMapData() {
    const requestId = ++state.requestId;
    const metric = $("#territorialWindowMetric")?.value || defaultMetrics[state.scale];
    const cacheKey = `${state.scale}:${metric}`;
    const button = $("#btnRefreshTerritorialMap");
    button.disabled = true;
    button.textContent = L("tw.gercek_veri_yukleniyor");
    $("#territorialWindowMapStatus").textContent = L("tw.icin_kaynak_geometriler_okunuyor", { v1: scaleMeta[state.scale].title });
    try {
      await ensureMap();
      let data = state.cache.get(cacheKey);
      if (!data) {
        const params = new URLSearchParams({ scale: state.scale, metric, limit: "20000" });
        data = await requestJson(`${config.endpoints.intelligenceUnits}?${params}`);
        state.cache.set(cacheKey, data);
      }
      if (requestId !== state.requestId) return;
      state.currentData = data;
      await addAnalysisLayer(data);
      if (requestId !== state.requestId) return;
      renderSummary(data);
    } catch (error) {
      $("#territorialWindowMapStatus").textContent = error instanceof Error ? error.message : L("tw.analiz_haritasi_yuklenemedi");
    } finally {
      if (requestId === state.requestId) {
        button.disabled = false;
        button.textContent = L("tw.haritayi_guncelle");
      }
    }
  }

  async function setScale(scale, { reload = true } = {}) {
    if (!Object.hasOwn(scaleMeta, scale)) return;
    state.scale = scale;
    // Reflect the requested scale at once; the window is already visible while the catalogue loads.
    document.querySelectorAll("[data-territorial-scale]").forEach(button => {
      const active = button.dataset.territorialScale === scale;
      button.setAttribute("aria-selected", String(active));
      button.tabIndex = active ? 0 : -1;
    });
    await loadCatalog();
    updateScaleUi();
    if (reload) await loadMapData();
  }

  async function openWindow(scale, opener) {
    state.opener = opener || document.activeElement;
    const modal = $("#territorialMapWindow");
    modal.hidden = false;
    document.body.classList.add("territorial-window-open");
    await setScale(scale, { reload: false });
    requestAnimationFrame(async () => {
      try {
        await ensureMap();
        state.map.resize();
        await loadMapData();
      } catch (error) {
        $("#territorialWindowMapStatus").textContent = error instanceof Error ? error.message : L("tw.harita_acilamadi");
      }
    });
    $("#btnCloseTerritorialWindow")?.focus({ preventScroll: true });
  }

  function closeWindow() {
    $("#territorialMapWindow").hidden = true;
    document.body.classList.remove("territorial-window-open");
    document.querySelectorAll("[data-territorial-open]").forEach(button => {
      button.classList.remove("active");
      button.setAttribute("aria-pressed", "false");
    });
    state.opener?.focus?.({ preventScroll: true });
  }

  async function runSpatialGini() {
    const metric = $("#territorialWindowMetric")?.value || defaultMetrics[state.scale];
    const button = $("#btnTerritorialWindowGini");
    button.disabled = true;
    button.textContent = L("tw.komsuluklar_hesaplaniyor");
    $("#territorialWindowGiniNote").textContent = L("tw.simetrik_k_en_yakin_komsu");
    try {
      const params = new URLSearchParams({
        scale: state.scale,
        metric,
        k_neighbors: $("#territorialWindowK").value || "8",
        permutations: $("#territorialWindowPermutations").value || "99",
        seed: "42",
      });
      const data = await requestJson(`${config.endpoints.intelligenceInequality}?${params}`);
      $("#territorialWindowGiniResults").hidden = false;
      $("#territorialWindowGiniClassic").textContent = number(data.gini, 4);
      $("#territorialWindowGiniShare").textContent = `%${number(Number(data.mekansal_gini_payi) * 100, 1)}`;
      $("#territorialWindowPolarization").textContent = number(data.mekansal_kutuplasma, 3);
      $("#territorialWindowP").textContent = data.p_sim == null ? "—" : number(data.p_sim, 4);
      $("#territorialWindowGiniNote").textContent = L("tw.birim_k_permutasyon", { yorum: data.yorum, gozlem_sayisi: data.gozlem_sayisi, k_komsu: data.k_komsu, permutasyon: data.permutasyon });
    } catch (error) {
      $("#territorialWindowGiniNote").textContent = error instanceof Error ? error.message : L("tw.spatial_gini_hesaplanamadi");
    } finally {
      button.disabled = false;
      button.textContent = L("tw.spatial_gini_hesapla");
    }
  }

  document.querySelectorAll("[data-territorial-open]").forEach(button => {
    button.addEventListener("click", () => openWindow(button.dataset.territorialOpen, button));
  });
  document.querySelectorAll("[data-territorial-scale]").forEach(button => {
    button.addEventListener("click", () => setScale(button.dataset.territorialScale));
  });
  $("#btnCloseTerritorialWindow")?.addEventListener("click", closeWindow);
  $("#btnRefreshTerritorialMap")?.addEventListener("click", loadMapData);
  $("#territorialWindowMetric")?.addEventListener("change", () => {
    $("#territorialWindowGiniResults").hidden = true;
    loadMapData();
  });
  $("#btnTerritorialWindowGini")?.addEventListener("click", runSpatialGini);
  window.addEventListener("keydown", event => {
    if (event.key === "Escape" && !$("#territorialMapWindow")?.hidden) closeWindow();
  });

  window.PARETIZ.i18nReady.then(loadCatalog).catch(() => {
    if ($("#mahalleTopCount")) $("#mahalleTopCount").textContent = "—";
    if ($("#gridTopCount")) $("#gridTopCount").textContent = "—";
  });
})();
