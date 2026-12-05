/* PARETİZ ext module: importer — Veri İçe Aktarma (Import Data).
 *
 * Temporary per-session upload of GeoJSON, CSV (lon/lat or x/y), zipped
 * Shapefile (.zip) and GeoPackage (.gpkg), reprojected on the server to
 * EPSG:5253 (analysis) + EPSG:4326 (display). Includes map-wide drag-and-drop,
 * upload progress, per-layer styling/visibility/zoom/delete, 200-row attribute
 * preview, mahalle/H3 zonal summary choropleth + CSV/GeoJSON export, and
 * Euclidean (Öklid) nearest-park distance for point layers.
 *
 * All uploaded strings/attributes are treated as untrusted and escaped via
 * ext.esc(). Map ids are prefixed "ext-importer-".
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const X = P.ext;
  const t = (key, params) => X.t(key, params);
  const esc = s => X.esc(s == null ? "" : String(s));
  const PFX = "ext-importer-";
  const API = "/api/v1/ext/importer";
  const NODATA_COLOR = "#bdb6ab";
  const PALETTE = ["#1f9b8e", "#c96e52", "#d49a2a", "#4a74b4", "#8a5cb8", "#5f9e53"];

  /* ------------------------------------------------------------------ strings */
  X.strings({
    tr: {
      "importer.title": "Veri İçe Aktar",
      "importer.subtitle": "GeoJSON, CSV, Shapefile (.zip), GPKG ve bölge özeti",
      "importer.tab.layers": "Katmanlar",
      "importer.tab.table": "Öznitelikler",
      "importer.tab.analysis": "Bölge özeti ve park",
      "importer.tabs_label": "Veri içe aktarma sekmeleri",
      "importer.drop.title": "Dosyayı buraya veya haritanın üzerine sürükleyin",
      "importer.drop.sub": "GeoJSON, CSV (lon/lat veya x/y), .zip Shapefile, .gpkg · En fazla 25 MB, 50.000 nesne",
      "importer.drop.map_overlay": "Haritaya eklemek için dosyayı bırakın (GeoJSON, CSV, .zip Shapefile, GPKG)",
      "importer.pick_file": "Dosya seç",
      "importer.retry_file": "Seçili dosyayı yeniden yükle: {name}",
      "importer.options.title": "CRS, CSV sütunları ve GPKG katmanı (isteğe bağlı)",
      "importer.opt.name": "Katman adı",
      "importer.opt.name_ph": "ör. Örnek park noktaları",
      "importer.opt.crs": "Kaynak CRS",
      "importer.opt.crs_auto": "Otomatik algıla",
      "importer.opt.crs_custom": "Özel CRS kodu…",
      "importer.opt.crs_custom_ph": "ör. EPSG:32635",
      "importer.opt.lon": "CSV Boylam / X sütunu",
      "importer.opt.lat": "CSV Enlem / Y sütunu",
      "importer.opt.col_ph": "Otomatik",
      "importer.opt.layer": "GPKG katman adı",
      "importer.opt.layer_ph": "İlk katman",
      "importer.progress.uploading": "Yükleniyor… %{pct}",
      "importer.progress.processing": "Sunucuda EPSG:5253 dönüşümü yapılıyor…",
      "importer.layers.empty": "Henüz geçici katman yüklenmedi. Oturum yüklemeleri 24 saat sonra otomatik silinir.",
      "importer.layers.heading": "Yüklü geçici katmanlar ({n})",
      "importer.geom.Point": "Nokta",
      "importer.geom.LineString": "Çizgi",
      "importer.geom.Polygon": "Çokgen",
      "importer.geom.Mixed": "Karma",
      "importer.geom.Unknown": "Bilinmiyor",
      "importer.meta.features": "{n} nesne",
      "importer.meta.crs": "Algılanan CRS: {crs} → EPSG:5253 / 4326",
      "importer.meta.bbox": "Sınır (WGS84): {bbox}",
      "importer.style.color": "Renk",
      "importer.style.opacity": "Saydamlık",
      "importer.style.size": "Boyut / kalınlık",
      "importer.act.show": "Göster",
      "importer.act.hide": "Gizle",
      "importer.act.zoom": "Yakınlaş",
      "importer.act.attrs": "Öznitelikler",
      "importer.act.zonal": "Bölge özeti",
      "importer.act.delete": "Sil",
      "importer.deleted": "Katman silindi: {name}",
      "importer.uploaded": "Katman eklendi: {name} ({n} nesne)",
      "importer.warn_skipped": "{n} boş veya geçersiz geometri dışarıda bırakıldı.",
      "importer.network_error": "Ağ hatası",
      "importer.schema_failed": "Öznitelik tablosu okunamadı: {msg}",
      "importer.prov_default": "Oturum yüklemeleri 24 saat sonra otomatik silinir; EPSG:5253 analiz, EPSG:4326 gösterim.",
      "importer.active_layer": "Etkin katman",
      "importer.choose_layer": "Katman seçin…",
      "importer.no_layer": "Önce Katmanlar sekmesinden bir dosya yükleyin veya seçin.",
      "importer.table.note": "İlk {shown} / {total} satır gösteriliyor. Yüklenen değerler salt-okunur önizlenir.",
      "importer.table.empty": "Öznitelik sütunu yok.",
      "importer.zonal.heading": "Bölge özeti (EPSG:5253 mekânsal birleştirme)",
      "importer.zonal.scale": "Ölçek",
      "importer.zonal.scale_mahalle": "Mahalle (391)",
      "importer.zonal.scale_h3": "H3 r9 hücre",
      "importer.zonal.stat": "İstatistik",
      "importer.zonal.stat_count": "Sayım (adet)",
      "importer.zonal.stat_sum": "Toplam (sayısal / uzunluk / alan)",
      "importer.zonal.stat_mean": "Ortalama",
      "importer.zonal.stat_density": "Yoğunluk / alan payı",
      "importer.zonal.field": "Sayısal alan (isteğe bağlı)",
      "importer.zonal.field_none": "Yok (sayım / çizgi uzunluğu / alan payı)",
      "importer.zonal.run": "Bölge özetini hesapla",
      "importer.zonal.clear": "Analiz katmanını temizle",
      "importer.zonal.legend": "Bölge özeti · {stat} ({unit})",
      "importer.zonal.nodata": "Veri yok",
      "importer.zonal.k.hits": "Eşleşen birim",
      "importer.zonal.k.feats": "Katılan nesne",
      "importer.zonal.k.min": "En az",
      "importer.zonal.k.max": "En çok",
      "importer.zonal.method": "Hesaplama EPSG:5253 düzleminde yapılır; eksik değerler 'Veri yok' (null) kalır, sıfırla doldurulmaz.",
      "importer.park.heading": "En yakın parka Öklid mesafesi (EPSG:5253)",
      "importer.park.intro": "Yüklenen nokta katmanından mevcut gündelik park poligonlarına kuş uçuşu (Öklid) uzaklık hesaplar; yol ağı engellerini ve eğimi içermez.",
      "importer.park.point_only": "En yakın park (Öklid) mesafesi yalnızca nokta katmanları için hesaplanır.",
      "importer.park.run": "Öklid park mesafesini hesapla",
      "importer.park.k.median": "Medyan (Öklid)",
      "importer.park.k.min_max": "En az / En çok",
      "importer.park.k.w300": "≤ 300 m",
      "importer.park.k.w800": "≤ 800 m",
      "importer.park.legend": "Öklid en yakın park mesafesi (m)",
      "importer.park.band.near": "≤ 300 m",
      "importer.park.band.mid": "300–800 m",
      "importer.park.band.far": "> 800 m",
      "importer.popup.layer": "Yüklü katman",
      "importer.popup.empty": "Öznitelik yok."
    },
    en: {
      "importer.title": "Import Data",
      "importer.subtitle": "GeoJSON, CSV, Shapefile (.zip), GPKG and zonal summary",
      "importer.tab.layers": "Layers",
      "importer.tab.table": "Attributes",
      "importer.tab.analysis": "Zonal & parks",
      "importer.tabs_label": "Import data tabs",
      "importer.drop.title": "Drop a file here or anywhere on the map",
      "importer.drop.sub": "GeoJSON, CSV (lon/lat or x/y), .zip Shapefile, .gpkg · Max 25 MB, 50,000 features",
      "importer.drop.map_overlay": "Drop file to import onto map (GeoJSON, CSV, .zip Shapefile, GPKG)",
      "importer.pick_file": "Choose file",
      "importer.retry_file": "Re-upload selected file: {name}",
      "importer.options.title": "CRS, CSV columns and GPKG layer (optional)",
      "importer.opt.name": "Layer name",
      "importer.opt.name_ph": "e.g. Sample park points",
      "importer.opt.crs": "Source CRS",
      "importer.opt.crs_auto": "Auto-detect",
      "importer.opt.crs_custom": "Custom CRS code…",
      "importer.opt.crs_custom_ph": "e.g. EPSG:32635",
      "importer.opt.lon": "CSV Lon / X column",
      "importer.opt.lat": "CSV Lat / Y column",
      "importer.opt.col_ph": "Auto",
      "importer.opt.layer": "GPKG layer name",
      "importer.opt.layer_ph": "First layer",
      "importer.progress.uploading": "Uploading… {pct}%",
      "importer.progress.processing": "Reprojecting to EPSG:5253 on server…",
      "importer.layers.empty": "No temporary layers uploaded yet. Session uploads expire automatically after 24 hours.",
      "importer.layers.heading": "Uploaded session layers ({n})",
      "importer.geom.Point": "Point",
      "importer.geom.LineString": "Line",
      "importer.geom.Polygon": "Polygon",
      "importer.geom.Mixed": "Mixed",
      "importer.geom.Unknown": "Unknown",
      "importer.meta.features": "{n} features",
      "importer.meta.crs": "Detected CRS: {crs} → EPSG:5253 / 4326",
      "importer.meta.bbox": "Bounds (WGS84): {bbox}",
      "importer.style.color": "Colour",
      "importer.style.opacity": "Opacity",
      "importer.style.size": "Size / width",
      "importer.act.show": "Show",
      "importer.act.hide": "Hide",
      "importer.act.zoom": "Zoom to",
      "importer.act.attrs": "Attributes",
      "importer.act.zonal": "Zonal summary",
      "importer.act.delete": "Delete",
      "importer.deleted": "Layer removed: {name}",
      "importer.uploaded": "Layer added: {name} ({n} features)",
      "importer.warn_skipped": "{n} empty or invalid geometries were left out.",
      "importer.network_error": "Network error",
      "importer.schema_failed": "The attribute table could not be read: {msg}",
      "importer.prov_default": "Session uploads are deleted automatically after 24 hours; analysis in EPSG:5253, display in EPSG:4326.",
      "importer.active_layer": "Active layer",
      "importer.choose_layer": "Choose a layer…",
      "importer.no_layer": "Upload or select a layer in the Layers tab first.",
      "importer.table.note": "Showing first {shown} of {total} rows. Uploaded values are shown read-only.",
      "importer.table.empty": "No attribute columns.",
      "importer.zonal.heading": "Zonal summary (EPSG:5253 spatial join)",
      "importer.zonal.scale": "Scale",
      "importer.zonal.scale_mahalle": "Neighbourhood (391)",
      "importer.zonal.scale_h3": "H3 r9 cells",
      "importer.zonal.stat": "Statistic",
      "importer.zonal.stat_count": "Count",
      "importer.zonal.stat_sum": "Sum (numeric / length / area)",
      "importer.zonal.stat_mean": "Mean",
      "importer.zonal.stat_density": "Density / area share",
      "importer.zonal.field": "Numeric field (optional)",
      "importer.zonal.field_none": "None (count / line length / area share)",
      "importer.zonal.run": "Compute zonal summary",
      "importer.zonal.clear": "Clear analysis layer",
      "importer.zonal.legend": "Zonal summary · {stat} ({unit})",
      "importer.zonal.nodata": "No data",
      "importer.zonal.k.hits": "Matched units",
      "importer.zonal.k.feats": "Features joined",
      "importer.zonal.k.min": "Min",
      "importer.zonal.k.max": "Max",
      "importer.zonal.method": "Computed in EPSG:5253; missing values remain 'No data' (null) and are never zero-filled.",
      "importer.park.heading": "Euclidean distance to nearest park (EPSG:5253)",
      "importer.park.intro": "Computes straight-line (Euclidean) distance from uploaded points to existing everyday-supply park polygons; does not account for road barriers or slope.",
      "importer.park.point_only": "Nearest-park Euclidean distance is available for point layers only.",
      "importer.park.run": "Compute Euclidean park distance",
      "importer.park.k.median": "Median (Euclidean)",
      "importer.park.k.min_max": "Min / Max",
      "importer.park.k.w300": "≤ 300 m",
      "importer.park.k.w800": "≤ 800 m",
      "importer.park.legend": "Euclidean nearest-park distance (m)",
      "importer.park.band.near": "≤ 300 m",
      "importer.park.band.mid": "300–800 m",
      "importer.park.band.far": "> 800 m",
      "importer.popup.layer": "Uploaded layer",
      "importer.popup.empty": "No attributes."
    }
  });

  /* ------------------------------------------------------------------ state */
  const S = {
    pnl: null,
    tab: "layers",
    layers: [],
    activeId: "",
    styles: new Map(),     // layerId -> { color, opacity, size, visible }
    geojsonCache: new Map(),
    schemaCache: new Map(),
    schemaPending: new Map(),   // layerId -> in-flight promise (one request per layer)
    schemaFailed: new Map(),    // layerId -> error message (never re-requested from render)
    analysisSeq: 0,             // zonal / near-parks request sequence; stale responses are dropped
    zonalResult: null,
    zonalOpts: { scale: "mahalle", stat: "count", field: "" },
    nearParksResult: null,
    pendingFile: null,
    error: "",
    warnings: [],
    busyUpload: false,
    progressPct: 0,
    progressIndet: false,
    mapDropBound: false,
    mapClickBound: false,
    optsOpen: false,
    opts: { name: "", crsMode: "", crsCustom: "", lon: "", lat: "", layer: "" }
  };

  function layerById(id) {
    return S.layers.find(l => l.id === id) || null;
  }

  function ensureStyle(layer, indexHint) {
    if (!S.styles.has(layer.id)) {
      const idx = typeof indexHint === "number" ? indexHint : S.styles.size;
      const defSize = layer.geometry_type === "Polygon" ? 1.5 : layer.geometry_type === "LineString" ? 2.5 : 5;
      S.styles.set(layer.id, {
        color: PALETTE[idx % PALETTE.length],
        opacity: layer.geometry_type === "Polygon" ? 0.35 : 0.85,
        size: defSize,
        visible: true
      });
    }
    return S.styles.get(layer.id);
  }

  function formatBbox(b) {
    if (!Array.isArray(b) || b.length !== 4) return "—";
    return `${b[0].toFixed(4)}, ${b[1].toFixed(4)} – ${b[2].toFixed(4)}, ${b[3].toFixed(4)}`;
  }

  function formatNum(v, digits = 2) {
    if (v === null || v === undefined || !Number.isFinite(Number(v))) return t("ext.no_data");
    return Number(v).toLocaleString(P.locale(), { maximumFractionDigits: digits });
  }

  /* ------------------------------------------------------------------ MapLibre layers */
  function layerSourceId(id) { return `${PFX}lyr-${id}-src`; }
  function layerIdsFor(id) {
    return [`${PFX}lyr-${id}-fill`, `${PFX}lyr-${id}-line`, `${PFX}lyr-${id}-pt`];
  }

  function renderLayerOnMap(layer, fc) {
    const m = X.getMap();
    if (!m || !fc) return;
    const st = ensureStyle(layer);
    const srcId = layerSourceId(layer.id);
    X.setGeoJSON(srcId, fc);

    const vis = st.visible ? "visible" : "none";
    const fillId = `${PFX}lyr-${layer.id}-fill`;
    const lineId = `${PFX}lyr-${layer.id}-line`;
    const ptId = `${PFX}lyr-${layer.id}-pt`;

    const hasPoly = layer.geometry_type === "Polygon" || layer.geometry_type === "Mixed";
    const hasLine = layer.geometry_type === "LineString" || layer.geometry_type === "Mixed";
    const hasPt = layer.geometry_type === "Point" || layer.geometry_type === "Mixed";

    if (hasPoly) {
      X.addLayerOnce({
        id: fillId, type: "fill", source: srcId,
        filter: ["in", ["geometry-type"], ["literal", ["Polygon", "MultiPolygon"]]],
        layout: { visibility: vis },
        paint: { "fill-color": st.color, "fill-opacity": st.opacity }
      });
      X.addLayerOnce({
        id: lineId, type: "line", source: srcId,
        filter: ["in", ["geometry-type"], ["literal", ["Polygon", "MultiPolygon", "LineString", "MultiLineString"]]],
        layout: { visibility: vis },
        paint: { "line-color": st.color, "line-width": Math.max(0.5, st.size), "line-opacity": Math.min(1, st.opacity + 0.2) }
      });
    } else if (hasLine) {
      X.addLayerOnce({
        id: lineId, type: "line", source: srcId,
        layout: { visibility: vis },
        paint: { "line-color": st.color, "line-width": st.size, "line-opacity": st.opacity }
      });
    }
    if (hasPt) {
      X.addLayerOnce({
        id: ptId, type: "circle", source: srcId,
        filter: ["in", ["geometry-type"], ["literal", ["Point", "MultiPoint"]]],
        layout: { visibility: vis },
        paint: {
          "circle-color": st.color,
          "circle-radius": st.size,
          "circle-opacity": st.opacity,
          "circle-stroke-color": X.isDark() ? "#171513" : "#ffffff",
          "circle-stroke-width": 1.2
        }
      });
    }
    bindMapClicks(m);
  }

  function applyLayerStyleToMap(layer) {
    const m = X.getMap();
    if (!m) return;
    const st = ensureStyle(layer);
    const vis = st.visible ? "visible" : "none";
    const fillId = `${PFX}lyr-${layer.id}-fill`;
    const lineId = `${PFX}lyr-${layer.id}-line`;
    const ptId = `${PFX}lyr-${layer.id}-pt`;
    if (m.getLayer(fillId)) {
      m.setLayoutProperty(fillId, "visibility", vis);
      m.setPaintProperty(fillId, "fill-color", st.color);
      m.setPaintProperty(fillId, "fill-opacity", st.opacity);
    }
    if (m.getLayer(lineId)) {
      m.setLayoutProperty(lineId, "visibility", vis);
      m.setPaintProperty(lineId, "line-color", st.color);
      m.setPaintProperty(lineId, "line-width", Math.max(0.5, st.size));
      m.setPaintProperty(lineId, "line-opacity", layer.geometry_type === "Polygon" ? Math.min(1, st.opacity + 0.2) : st.opacity);
    }
    if (m.getLayer(ptId)) {
      m.setLayoutProperty(ptId, "visibility", vis);
      m.setPaintProperty(ptId, "circle-color", st.color);
      m.setPaintProperty(ptId, "circle-radius", st.size);
      m.setPaintProperty(ptId, "circle-opacity", st.opacity);
      m.setPaintProperty(ptId, "circle-stroke-color", X.isDark() ? "#171513" : "#ffffff");
    }
  }

  function removeLayerFromMap(layerId) {
    const m = X.getMap();
    if (!m) return;
    layerIdsFor(layerId).forEach(lid => { if (m.getLayer(lid)) m.removeLayer(lid); });
    const srcId = layerSourceId(layerId);
    if (m.getSource(srcId)) m.removeSource(srcId);
  }

  function zoomToLayer(layer) {
    const m = X.getMap();
    if (!m || !Array.isArray(layer.bbox_4326) || layer.bbox_4326.length !== 4) return;
    const b = layer.bbox_4326;
    m.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: 60, maxZoom: 16, duration: 550 });
  }

  function bindMapClicks(m) {
    if (S.mapClickBound || !m) return;
    S.mapClickBound = true;
    m.on("click", ev => {
      if (X.isDrawing()) return;
      const candidates = [];
      S.layers.forEach(l => layerIdsFor(l.id).forEach(id => { if (m.getLayer(id)) candidates.push(id); }));
      if (!candidates.length) return;
      const hits = m.queryRenderedFeatures(ev.point, { layers: candidates });
      if (!hits || !hits.length) return;
      const hit = hits[0];
      const props = hit.properties || {};
      const entries = Object.entries(props).slice(0, 12);
      const rows = entries.length
        ? entries.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${v === null || v === undefined ? `<em>${esc(t("ext.no_data"))}</em>` : esc(v)}</td></tr>`).join("")
        : `<tr><td colspan="2">${esc(t("importer.popup.empty"))}</td></tr>`;
      const html = `<div class="imp-popup"><strong>${esc(t("importer.popup.layer"))}</strong><table>${rows}</table></div>`;
      if (window.maplibregl && window.maplibregl.Popup) {
        new window.maplibregl.Popup({ maxWidth: "280px" }).setLngLat(ev.lngLat).setHTML(html).addTo(m);
      }
    });
  }

  function clearAnalysisLayers() {
    X.removeByPrefix(`${PFX}zonal`);
    X.removeByPrefix(`${PFX}nearparks`);
    S.zonalResult = null;
    S.nearParksResult = null;
  }

  function buildZonalStyle(fc) {
    const vals = (fc.features || []).map(f => f.properties && f.properties.value).filter(v => typeof v === "number" && Number.isFinite(v));
    const unique = Array.from(new Set(vals)).sort((a, b) => a - b);
    const k = Math.min(5, Math.max(2, unique.length || 2));
    const colors = X.ramp("teal", k);
    let brks = unique.length > 1 ? X.breaks(vals, k, "quantile") : [];
    // Ensure strictly increasing breaks for MapLibre step expression
    const cleanBrks = [];
    brks.forEach(b => { if (!cleanBrks.length || b > cleanBrks[cleanBrks.length - 1]) cleanBrks.push(b); });
    const usedColors = colors.slice(0, cleanBrks.length + 1);
    let fillExpr;
    if (!vals.length) {
      fillExpr = NODATA_COLOR;
    } else if (!cleanBrks.length) {
      fillExpr = ["case", ["==", ["typeof", ["get", "value"]], "number"], usedColors[usedColors.length - 1], NODATA_COLOR];
    } else {
      const step = ["step", ["to-number", ["get", "value"]], usedColors[0]];
      cleanBrks.forEach((b, i) => step.push(b, usedColors[i + 1]));
      fillExpr = ["case", ["==", ["typeof", ["get", "value"]], "number"], step, NODATA_COLOR];
    }
    return { fillExpr, breaks: cleanBrks, colors: usedColors, min: unique[0], max: unique[unique.length - 1] };
  }

  function renderZonalOnMap(fc) {
    const m = X.getMap();
    if (!m || !fc) return null;
    X.removeByPrefix(`${PFX}zonal`);
    X.removeByPrefix(`${PFX}nearparks`);
    const style = buildZonalStyle(fc);
    const srcId = `${PFX}zonal-src`;
    X.setGeoJSON(srcId, fc);
    X.addLayerOnce({
      id: `${PFX}zonal-fill`, type: "fill", source: srcId,
      paint: { "fill-color": style.fillExpr, "fill-opacity": 0.68 }
    });
    X.addLayerOnce({
      id: `${PFX}zonal-line`, type: "line", source: srcId,
      paint: {
        "line-color": X.isDark() ? "rgba(255,255,255,0.42)" : "rgba(45,41,37,0.42)",
        "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0.4, 14, 1.2]
      }
    });
    // Keep uploaded layer above zonal polygons so user can inspect both
    S.layers.forEach(l => layerIdsFor(l.id).forEach(id => { if (m.getLayer(id)) m.moveLayer(id); }));
    return style;
  }

  function renderNearParksOnMap(fc) {
    const m = X.getMap();
    if (!m || !fc) return;
    X.removeByPrefix(`${PFX}zonal`);
    X.removeByPrefix(`${PFX}nearparks`);
    const srcId = `${PFX}nearparks-src`;
    X.setGeoJSON(srcId, fc);
    X.addLayerOnce({
      id: `${PFX}nearparks-pt`, type: "circle", source: srcId,
      paint: {
        "circle-radius": 6.5,
        "circle-color": [
          "case",
          ["!=", ["typeof", ["get", "near_park_euclid_m"]], "number"], NODATA_COLOR,
          ["step", ["to-number", ["get", "near_park_euclid_m"]], "#1f9b8e", 300, "#d49a2a", 800, "#c96e52"]
        ],
        "circle-stroke-color": X.isDark() ? "#171513" : "#ffffff",
        "circle-stroke-width": 1.5,
        "circle-opacity": 0.92
      }
    });
  }

  /* ------------------------------------------------------------------ API calls */
  async function loadLayerGeojson(layer) {
    if (S.geojsonCache.has(layer.id)) return S.geojsonCache.get(layer.id);
    const fc = await X.api(`${API}/layer/${encodeURIComponent(layer.id)}.geojson`);
    S.geojsonCache.set(layer.id, fc);
    return fc;
  }

  async function ensureLayerDisplayed(layer) {
    try {
      const fc = await loadLayerGeojson(layer);
      if (!layerById(layer.id)) return; // deleted or expired while loading
      renderLayerOnMap(layer, fc);
    } catch (e) {
      X.toast(t("ext.error", { msg: e.message }), 4500);
    }
  }

  let layersSeq = 0;
  async function refreshLayers() {
    const my = ++layersSeq;
    const res = await X.api(`${API}/layers`);
    if (my !== layersSeq) return; // a newer listing is on its way
    if (S.pnl && res.provenance) S.pnl.setProvenance(res.provenance);
    S.layers = res.layers || [];
    const alive = new Set(S.layers.map(l => l.id));
    Array.from(S.styles.keys()).forEach(id => {
      if (!alive.has(id)) {
        removeLayerFromMap(id);
        S.styles.delete(id);
        forgetLayer(id);
      }
    });
    S.layers.forEach((l, i) => ensureStyle(l, i));
    if (S.activeId && !alive.has(S.activeId)) S.activeId = "";
    if (!S.activeId && S.layers.length) S.activeId = S.layers[0].id;
    render();
    for (const l of S.layers) {
      if (ensureStyle(l).visible) await ensureLayerDisplayed(l);
    }
  }

  function ensureSchema(layerId) {
    if (!layerId) return Promise.resolve(null);
    if (S.schemaCache.has(layerId)) return Promise.resolve(S.schemaCache.get(layerId));
    if (S.schemaFailed.has(layerId)) return Promise.reject(new Error(S.schemaFailed.get(layerId)));
    if (S.schemaPending.has(layerId)) return S.schemaPending.get(layerId);
    const req = X.api(`${API}/layer/${encodeURIComponent(layerId)}/schema`)
      .then(data => { S.schemaCache.set(layerId, data); return data; })
      .catch(e => { S.schemaFailed.set(layerId, e.message || String(e)); throw e; })
      .finally(() => { S.schemaPending.delete(layerId); });
    S.schemaPending.set(layerId, req);
    return req;
  }
  function forgetLayer(layerId) {
    S.geojsonCache.delete(layerId);
    S.schemaCache.delete(layerId);
    S.schemaPending.delete(layerId);
    S.schemaFailed.delete(layerId);
  }

  function uploadFile(file) {
    if (!file) return;
    S.pendingFile = file;
    S.error = "";
    S.warnings = [];
    S.busyUpload = true;
    S.progressPct = 0;
    S.progressIndet = false;
    render();

    const fd = new FormData();
    fd.append("file", file, file.name);
    if (S.opts.name.trim()) fd.append("name", S.opts.name.trim());
    const crsVal = S.opts.crsMode === "__custom__" ? S.opts.crsCustom.trim() : S.opts.crsMode.trim();
    if (crsVal) fd.append("crs", crsVal);
    if (S.opts.lon.trim()) fd.append("lon_col", S.opts.lon.trim());
    if (S.opts.lat.trim()) fd.append("lat_col", S.opts.lat.trim());
    if (S.opts.layer.trim()) fd.append("layer", S.opts.layer.trim());

    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API}/upload`);
    xhr.setRequestHeader("Accept", "application/json");
    xhr.upload.onprogress = ev => {
      if (ev.lengthComputable && ev.total > 0) {
        S.progressPct = Math.round((ev.loaded / ev.total) * 100);
        S.progressIndet = S.progressPct >= 100;
        updateProgressDom();
      }
    };
    xhr.upload.onload = () => {
      S.progressPct = 100;
      S.progressIndet = true;
      updateProgressDom();
    };
    xhr.onload = async () => {
      S.busyUpload = false;
      S.progressIndet = false;
      let data = null;
      try { data = xhr.responseText ? JSON.parse(xhr.responseText) : null; } catch (_) { data = null; }
      if (xhr.status >= 200 && xhr.status < 300 && data && data.layer) {
        S.pendingFile = null;
        S.error = "";
        const layer = data.layer;
        if (S.pnl && data.provenance) S.pnl.setProvenance(data.provenance);
        if (layer.skipped_empty_geometries) {
          S.warnings.push(t("importer.warn_skipped", { n: layer.skipped_empty_geometries }));
        }
        S.layers = [layer, ...S.layers.filter(l => l.id !== layer.id)];
        ensureStyle(layer, S.layers.length - 1);
        S.activeId = layer.id;
        S.zonalOpts.field = "";
        S.tab = "layers";
        render();
        await ensureLayerDisplayed(layer);
        zoomToLayer(layer);
        X.toast(t("importer.uploaded", { name: layer.name, n: layer.feature_count }));
      } else {
        const msg = data && data.detail
          ? (typeof data.detail === "string" ? data.detail : (data.detail.message || JSON.stringify(data.detail)))
          : (xhr.statusText || `HTTP ${xhr.status}`);
        S.error = msg;
        S.optsOpen = true;
        render();
      }
    };
    xhr.onerror = () => {
      S.busyUpload = false;
      S.progressIndet = false;
      S.error = t("ext.error", { msg: t("importer.network_error") });
      render();
    };
    xhr.send(fd);
  }

  function updateProgressDom() {
    if (!S.pnl) return;
    const box = S.pnl.body.querySelector(".imp-progress");
    if (!box) return;
    box.hidden = !S.busyUpload;
    const label = box.querySelector(".imp-progress-label");
    const fill = box.querySelector(".imp-progress-fill");
    if (label) label.textContent = S.progressIndet ? t("importer.progress.processing") : t("importer.progress.uploading", { pct: S.progressPct });
    if (fill) {
      fill.classList.toggle("is-indeterminate", S.progressIndet);
      fill.style.width = S.progressIndet ? "" : `${S.progressPct}%`;
    }
  }

  async function deleteLayer(layerId) {
    const layer = layerById(layerId);
    try {
      await X.api(`${API}/layer/${encodeURIComponent(layerId)}`, { method: "DELETE" });
      removeLayerFromMap(layerId);
      S.layers = S.layers.filter(l => l.id !== layerId);
      S.styles.delete(layerId);
      forgetLayer(layerId);
      if (S.activeId === layerId) {
        S.activeId = S.layers[0] ? S.layers[0].id : "";
        clearAnalysisLayers();
      }
      render();
      if (layer) X.toast(t("importer.deleted", { name: layer.name }));
    } catch (e) {
      S.error = e.message;
      render();
    }
  }

  async function runZonal() {
    const layer = layerById(S.activeId);
    if (!layer || !S.pnl) return;
    const my = ++S.analysisSeq, layerId = layer.id;
    const stale = () => my !== S.analysisSeq || S.activeId !== layerId;
    S.error = "";
    S.pnl.busy(true);
    try {
      const qs = new URLSearchParams({
        scale: S.zonalOpts.scale,
        stat: S.zonalOpts.stat
      });
      if (S.zonalOpts.field) qs.set("field", S.zonalOpts.field);
      const res = await X.api(`${API}/layer/${encodeURIComponent(layer.id)}/zonal?${qs.toString()}`);
      if (stale()) return;
      if (res.provenance) S.pnl.setProvenance(res.provenance);
      S.nearParksResult = null;
      const style = renderZonalOnMap(res);
      S.zonalResult = { fc: res, style };
      render();
    } catch (e) {
      if (stale()) return;
      S.error = e.message;
      render();
    } finally {
      if (my === S.analysisSeq) S.pnl.busy(false);
    }
  }

  async function runNearParks() {
    const layer = layerById(S.activeId);
    if (!layer || !S.pnl) return;
    const my = ++S.analysisSeq, layerId = layer.id;
    const stale = () => my !== S.analysisSeq || S.activeId !== layerId;
    S.error = "";
    S.pnl.busy(true);
    try {
      const res = await X.api(`${API}/layer/${encodeURIComponent(layer.id)}/near-parks`);
      if (stale()) return;
      if (res.provenance) S.pnl.setProvenance(res.provenance);
      S.zonalResult = null;
      renderNearParksOnMap(res);
      S.nearParksResult = res;
      render();
    } catch (e) {
      if (stale()) return;
      S.error = e.message;
      render();
    } finally {
      if (my === S.analysisSeq) S.pnl.busy(false);
    }
  }

  /* ------------------------------------------------------------------ downloads */
  function downloadZonalGeoJSON() {
    if (!S.zonalResult) return;
    const props = S.zonalResult.fc.properties || {};
    X.download(`paretiz-zonal-${props.scale || "mahalle"}-${props.stat || "count"}.geojson`,
      JSON.stringify(S.zonalResult.fc, null, 2), "application/geo+json");
  }

  function downloadZonalCSV() {
    if (!S.zonalResult) return;
    const props = S.zonalResult.fc.properties || {};
    const rows = (S.zonalResult.fc.features || []).map(f => f.properties || {});
    X.download(`paretiz-zonal-${props.scale || "mahalle"}-${props.stat || "count"}.csv`,
      X.toCSV(rows), "text/csv;charset=utf-8");
  }

  function downloadNearParksGeoJSON() {
    if (!S.nearParksResult) return;
    X.download("paretiz-near-parks-euclid.geojson",
      JSON.stringify(S.nearParksResult, null, 2), "application/geo+json");
  }

  function downloadNearParksCSV() {
    if (!S.nearParksResult) return;
    const rows = (S.nearParksResult.features || []).map(f => f.properties || {});
    X.download("paretiz-near-parks-euclid.csv",
      X.toCSV(rows), "text/csv;charset=utf-8");
  }

  /* ------------------------------------------------------------------ map-wide drag & drop */
  function hasFiles(ev) {
    const types = ev && ev.dataTransfer && ev.dataTransfer.types;
    return Boolean(types && Array.from(types).includes("Files"));
  }

  function bindMapDrop() {
    if (S.mapDropBound) return;
    const host = document.getElementById("scene") || document.getElementById("maplibre");
    if (!host) return;
    S.mapDropBound = true;

    const overlay = document.createElement("div");
    overlay.className = "imp-map-drop-overlay";
    overlay.hidden = true;
    const setOverlayText = () => { overlay.textContent = t("importer.drop.map_overlay"); };
    setOverlayText();
    X.on("lang", setOverlayText);
    host.appendChild(overlay);

    let depth = 0;
    host.addEventListener("dragenter", ev => {
      if (!hasFiles(ev)) return;
      ev.preventDefault();
      depth += 1;
      overlay.hidden = false;
    });
    host.addEventListener("dragover", ev => {
      if (!hasFiles(ev)) return;
      ev.preventDefault();
      if (ev.dataTransfer) ev.dataTransfer.dropEffect = "copy";
      overlay.hidden = false;
    });
    host.addEventListener("dragleave", ev => {
      if (!hasFiles(ev)) return;
      depth = Math.max(0, depth - 1);
      if (depth === 0) overlay.hidden = true;
    });
    host.addEventListener("drop", ev => {
      if (!hasFiles(ev)) return;
      ev.preventDefault();
      depth = 0;
      overlay.hidden = true;
      const file = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0];
      if (!file) return;
      open();
      uploadFile(file);
    });
  }

  /* ------------------------------------------------------------------ rendering */
  function renderLayerCardsHtml() {
    if (!S.layers.length) {
      return `<p class="ext-note">${esc(t("importer.layers.empty"))}</p>`;
    }
    const cards = S.layers.map((layer, idx) => {
      const st = ensureStyle(layer, idx);
      const isAct = layer.id === S.activeId;
      const geomLabel = t(`importer.geom.${layer.geometry_type}`, { fallback: layer.geometry_type || "—" });
      const sizeMax = layer.geometry_type === "Polygon" ? 5 : 14;
      return `<article class="imp-card${isAct ? " is-active" : ""}" data-imp-id="${esc(layer.id)}">
        <div class="imp-card-head">
          <div class="imp-card-title">
            <strong title="${esc(layer.name)}">${esc(layer.name)}</strong>
          </div>
          <span class="imp-badge">${esc(geomLabel)} · ${esc(t("importer.meta.features", { n: formatNum(layer.feature_count, 0) }))}</span>
        </div>
        <div class="imp-meta">
          <span>${esc(t("importer.meta.crs", { crs: layer.detected_crs || "—" }))}</span>
          <span class="imp-mono">${esc(t("importer.meta.bbox", { bbox: formatBbox(layer.bbox_4326) }))}</span>
        </div>
        <div class="imp-style-row">
          <label><span>${esc(t("importer.style.color"))}</span>
            <input type="color" class="imp-color-pick" data-imp-style="color" value="${esc(st.color)}" aria-label="${esc(t("importer.style.color"))}">
          </label>
          <label><span>${esc(t("importer.style.opacity"))} (${Math.round(st.opacity * 100)}%)</span>
            <input type="range" min="0.1" max="1" step="0.05" data-imp-style="opacity" value="${st.opacity}">
          </label>
          <label><span>${esc(t("importer.style.size"))} (${st.size})</span>
            <input type="range" min="0.5" max="${sizeMax}" step="0.5" data-imp-style="size" value="${st.size}">
          </label>
        </div>
        <div class="imp-card-actions">
          <button type="button" class="ext-btn" data-imp-act="toggle" aria-pressed="${st.visible ? "true" : "false"}">${esc(t(st.visible ? "importer.act.hide" : "importer.act.show"))}</button>
          <button type="button" class="ext-btn" data-imp-act="zoom">${esc(t("importer.act.zoom"))}</button>
          <button type="button" class="ext-btn" data-imp-act="attrs">${esc(t("importer.act.attrs"))}</button>
          <button type="button" class="ext-btn" data-imp-act="zonal">${esc(t("importer.act.zonal"))}</button>
          <button type="button" class="ext-btn imp-btn-danger" data-imp-act="delete">${esc(t("importer.act.delete"))}</button>
        </div>
      </article>`;
    }).join("");
    return `<p class="ext-note"><strong>${esc(t("importer.layers.heading", { n: S.layers.length }))}</strong></p>
      <div class="imp-layer-list">${cards}</div>`;
  }

  function renderLayersPaneHtml() {
    const crsVal = S.opts.crsMode;
    const retryBtn = S.pendingFile
      ? `<button type="button" class="ext-btn primary" id="impRetryBtn">${esc(t("importer.retry_file", { name: S.pendingFile.name }))}</button>`
      : "";
    return `<div class="imp-pane" id="impPane-layers"${S.tab === "layers" ? "" : " hidden"}>
      <div class="imp-dropzone" id="impDropzone">
        <strong>${esc(t("importer.drop.title"))}</strong>
        <small>${esc(t("importer.drop.sub"))}</small>
        <input class="imp-file-input" id="impFileInput" type="file" accept=".geojson,.json,.csv,.zip,.gpkg">
        <div class="ext-row">
          <button type="button" class="ext-btn primary" id="impPickBtn">${esc(t("importer.pick_file"))}</button>
          ${retryBtn}
        </div>
      </div>
      <div class="imp-progress" ${S.busyUpload ? "" : "hidden"}>
        <span class="imp-progress-label">${esc(S.progressIndet ? t("importer.progress.processing") : t("importer.progress.uploading", { pct: S.progressPct }))}</span>
        <div class="imp-progress-track"><div class="imp-progress-fill${S.progressIndet ? " is-indeterminate" : ""}" style="width:${S.progressIndet ? 45 : S.progressPct}%"></div></div>
      </div>
      <details class="imp-options"${S.optsOpen ? " open" : ""}>
        <summary>${esc(t("importer.options.title"))}</summary>
        <div class="imp-options-grid">
          <label class="ext-field imp-field imp-full"><span>${esc(t("importer.opt.name"))}</span>
            <input type="text" id="impOptName" value="${esc(S.opts.name)}" placeholder="${esc(t("importer.opt.name_ph"))}">
          </label>
          <label class="ext-field imp-field${crsVal === "__custom__" ? "" : " imp-full"}"><span>${esc(t("importer.opt.crs"))}</span>
            <select id="impOptCrs">
              <option value=""${crsVal === "" ? " selected" : ""}>${esc(t("importer.opt.crs_auto"))}</option>
              <option value="EPSG:4326"${crsVal === "EPSG:4326" ? " selected" : ""}>EPSG:4326 (WGS84)</option>
              <option value="EPSG:5253"${crsVal === "EPSG:5253" ? " selected" : ""}>EPSG:5253 (TUREF / TM27)</option>
              <option value="EPSG:32635"${crsVal === "EPSG:32635" ? " selected" : ""}>EPSG:32635 (UTM 35N)</option>
              <option value="EPSG:3857"${crsVal === "EPSG:3857" ? " selected" : ""}>EPSG:3857 (Web Mercator)</option>
              <option value="__custom__"${crsVal === "__custom__" ? " selected" : ""}>${esc(t("importer.opt.crs_custom"))}</option>
            </select>
          </label>
          ${crsVal === "__custom__" ? `<label class="ext-field imp-field"><span>EPSG</span>
            <input type="text" id="impOptCrsCustom" value="${esc(S.opts.crsCustom)}" placeholder="${esc(t("importer.opt.crs_custom_ph"))}">
          </label>` : ""}
          <label class="ext-field imp-field"><span>${esc(t("importer.opt.lon"))}</span>
            <input type="text" id="impOptLon" value="${esc(S.opts.lon)}" placeholder="${esc(t("importer.opt.col_ph"))}">
          </label>
          <label class="ext-field imp-field"><span>${esc(t("importer.opt.lat"))}</span>
            <input type="text" id="impOptLat" value="${esc(S.opts.lat)}" placeholder="${esc(t("importer.opt.col_ph"))}">
          </label>
          <label class="ext-field imp-field imp-full"><span>${esc(t("importer.opt.layer"))}</span>
            <input type="text" id="impOptLayer" value="${esc(S.opts.layer)}" placeholder="${esc(t("importer.opt.layer_ph"))}">
          </label>
        </div>
      </details>
      ${renderLayerCardsHtml()}
    </div>`;
  }

  function layerSelectorHtml(id) {
    const opts = S.layers.map(l => `<option value="${esc(l.id)}"${l.id === S.activeId ? " selected" : ""}>${esc(l.name)} (${formatNum(l.feature_count, 0)})</option>`).join("");
    return `<label class="ext-field imp-field"><span>${esc(t("importer.active_layer"))}</span>
      <select id="${id}">
        <option value=""${S.activeId ? "" : " selected"}>${esc(t("importer.choose_layer"))}</option>
        ${opts}
      </select>
    </label>`;
  }

  function renderTablePaneHtml() {
    if (S.tab !== "table") return `<div class="imp-pane" id="impPane-table" hidden></div>`;
    const layer = layerById(S.activeId);
    if (!layer) {
      return `<div class="imp-pane" id="impPane-table">${layerSelectorHtml("impTableLayer")}<p class="ext-note">${esc(t("importer.no_layer"))}</p></div>`;
    }
    const schema = S.schemaCache.get(layer.id);
    if (!schema && S.schemaFailed.has(layer.id)) {
      return `<div class="imp-pane" id="impPane-table">${layerSelectorHtml("impTableLayer")}<p class="ext-note" role="alert">${esc(t("importer.schema_failed", { msg: S.schemaFailed.get(layer.id) }))}</p></div>`;
    }
    if (!schema) {
      if (!S.schemaPending.has(layer.id)) {
        const id = layer.id;
        ensureSchema(id).then(() => { if (S.tab === "table" && S.activeId === id) render(); })
          .catch(() => { if (S.tab === "table" && S.activeId === id) render(); });
      }
      return `<div class="imp-pane" id="impPane-table">${layerSelectorHtml("impTableLayer")}<p class="ext-note">${esc(t("ext.loading"))}</p></div>`;
    }
    const fields = schema.fields || [];
    const rows = schema.preview_rows || [];
    let bodyHtml;
    if (!fields.length) {
      bodyHtml = `<p class="ext-note">${esc(t("importer.table.empty"))}</p>`;
    } else {
      const ths = fields.map(f => `<th scope="col">${esc(f.name)}</th>`).join("");
      const trs = rows.map(row => {
        const tds = fields.map(f => {
          const val = row[f.name];
          if (val === null || val === undefined || val === "") {
            return `<td><span class="imp-nd">${esc(t("ext.no_data"))}</span></td>`;
          }
          const cls = f.type === "number" ? ' class="num"' : "";
          return `<td${cls} title="${esc(val)}">${esc(f.type === "number" ? formatNum(val, 4) : val)}</td>`;
        }).join("");
        return `<tr>${tds}</tr>`;
      }).join("");
      bodyHtml = `<p class="ext-note">${esc(t("importer.table.note", { shown: rows.length, total: schema.total || layer.feature_count }))}</p>
        <div class="ext-table-wrap imp-table-wrap"><table class="ext-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table></div>`;
    }
    return `<div class="imp-pane" id="impPane-table">${layerSelectorHtml("impTableLayer")}${bodyHtml}</div>`;
  }

  function renderZonalResultHtml() {
    if (!S.zonalResult) return "";
    const { fc, style } = S.zonalResult;
    const p = fc.properties || {};
    const brks = style.breaks || [];
    const colors = style.colors || [];
    const legendItems = colors.map((col, idx) => {
      let label;
      if (!brks.length) {
        label = formatNum(style.min, 2);
      } else if (idx === 0) {
        label = `≤ ${formatNum(brks[0], 2)}`;
      } else if (idx === colors.length - 1) {
        label = `> ${formatNum(brks[idx - 1], 2)}`;
      } else {
        label = `${formatNum(brks[idx - 1], 2)} – ${formatNum(brks[idx], 2)}`;
      }
      return `<li><i style="background:${esc(col)}"></i><span>${esc(label)}</span></li>`;
    }).join("");
    return `<div class="ext-kpis imp-kpis">
      <div class="ext-kpi"><span>${esc(t("importer.zonal.k.hits"))}</span><b>${formatNum(p.units_with_hits, 0)} / ${formatNum(p.units_total, 0)}</b></div>
      <div class="ext-kpi"><span>${esc(t("importer.zonal.k.feats"))}</span><b>${formatNum(p.matched_features, 0)}</b></div>
      <div class="ext-kpi"><span>${esc(t("importer.zonal.k.min"))}</span><b>${formatNum(p.min, 2)}</b></div>
      <div class="ext-kpi"><span>${esc(t("importer.zonal.k.max"))}</span><b>${formatNum(p.max, 2)}</b></div>
    </div>
    <div class="imp-legendbox">
      <h4>${esc(t("importer.zonal.legend", { stat: t(`importer.zonal.stat_${p.stat}`), unit: p.unit || "" }))}</h4>
      <ul class="imp-legend-list">
        ${legendItems}
        <li><i style="background:${NODATA_COLOR}"></i><span>${esc(t("importer.zonal.nodata"))}</span></li>
      </ul>
    </div>
    <p class="ext-note">${esc(t("importer.zonal.method"))}</p>
    <div class="imp-actions-end">
      <button type="button" class="ext-btn" id="impDlZonalCsv">${esc(t("ext.download_csv"))}</button>
      <button type="button" class="ext-btn" id="impDlZonalGeo">${esc(t("ext.download_geojson"))}</button>
    </div>`;
  }

  function renderNearParksResultHtml() {
    if (!S.nearParksResult) return "";
    const p = S.nearParksResult.properties || {};
    return `<div class="ext-kpis imp-kpis">
      <div class="ext-kpi"><span>${esc(t("importer.park.k.median"))}</span><b>${formatNum(p.median_m, 1)} m</b></div>
      <div class="ext-kpi"><span>${esc(t("importer.park.k.min_max"))}</span><b>${formatNum(p.min_m, 0)} / ${formatNum(p.max_m, 0)} m</b></div>
      <div class="ext-kpi"><span>${esc(t("importer.park.k.w300"))}</span><b>${formatNum(p.within_300m, 0)}</b></div>
      <div class="ext-kpi"><span>${esc(t("importer.park.k.w800"))}</span><b>${formatNum(p.within_800m, 0)}</b></div>
    </div>
    <div class="imp-legendbox">
      <h4>${esc(t("importer.park.legend"))}</h4>
      <ul class="imp-legend-list">
        <li><i style="background:#1f9b8e"></i><span>${esc(t("importer.park.band.near"))}</span></li>
        <li><i style="background:#d49a2a"></i><span>${esc(t("importer.park.band.mid"))}</span></li>
        <li><i style="background:#c96e52"></i><span>${esc(t("importer.park.band.far"))}</span></li>
        <li><i style="background:${NODATA_COLOR}"></i><span>${esc(t("importer.zonal.nodata"))}</span></li>
      </ul>
    </div>
    <div class="imp-actions-end">
      <button type="button" class="ext-btn" id="impDlParkCsv">${esc(t("ext.download_csv"))}</button>
      <button type="button" class="ext-btn" id="impDlParkGeo">${esc(t("ext.download_geojson"))}</button>
    </div>`;
  }

  function renderAnalysisPaneHtml() {
    if (S.tab !== "analysis") return `<div class="imp-pane" id="impPane-analysis" hidden></div>`;
    const layer = layerById(S.activeId);
    if (!layer) {
      return `<div class="imp-pane" id="impPane-analysis">${layerSelectorHtml("impAnaLayer")}<p class="ext-note">${esc(t("importer.no_layer"))}</p></div>`;
    }
    const numFields = (layer.fields || []).filter(f => f.type === "number");
    const fieldOpts = numFields.map(f => `<option value="${esc(f.name)}"${f.name === S.zonalOpts.field ? " selected" : ""}>${esc(f.name)}</option>`).join("");
    const isPoint = layer.geometry_type === "Point";
    return `<div class="imp-pane" id="impPane-analysis">
      ${layerSelectorHtml("impAnaLayer")}
      <div class="imp-legendbox">
        <h4>${esc(t("importer.zonal.heading"))}</h4>
        <div class="imp-form-grid">
          <label class="ext-field imp-field"><span>${esc(t("importer.zonal.scale"))}</span>
            <select id="impZonalScale">
              <option value="mahalle"${S.zonalOpts.scale === "mahalle" ? " selected" : ""}>${esc(t("importer.zonal.scale_mahalle"))}</option>
              <option value="h3"${S.zonalOpts.scale === "h3" ? " selected" : ""}>${esc(t("importer.zonal.scale_h3"))}</option>
            </select>
          </label>
          <label class="ext-field imp-field"><span>${esc(t("importer.zonal.stat"))}</span>
            <select id="impZonalStat">
              <option value="count"${S.zonalOpts.stat === "count" ? " selected" : ""}>${esc(t("importer.zonal.stat_count"))}</option>
              <option value="sum"${S.zonalOpts.stat === "sum" ? " selected" : ""}>${esc(t("importer.zonal.stat_sum"))}</option>
              <option value="mean"${S.zonalOpts.stat === "mean" ? " selected" : ""}>${esc(t("importer.zonal.stat_mean"))}</option>
              <option value="density"${S.zonalOpts.stat === "density" ? " selected" : ""}>${esc(t("importer.zonal.stat_density"))}</option>
            </select>
          </label>
          <label class="ext-field imp-field imp-full"><span>${esc(t("importer.zonal.field"))}</span>
            <select id="impZonalField">
              <option value=""${S.zonalOpts.field === "" ? " selected" : ""}>${esc(t("importer.zonal.field_none"))}</option>
              ${fieldOpts}
            </select>
          </label>
        </div>
        <div class="ext-row">
          <button type="button" class="ext-btn primary" id="impRunZonalBtn">${esc(t("importer.zonal.run"))}</button>
          ${(S.zonalResult || S.nearParksResult) ? `<button type="button" class="ext-btn" id="impClearAnalysisBtn">${esc(t("importer.zonal.clear"))}</button>` : ""}
        </div>
        ${renderZonalResultHtml()}
      </div>
      <div class="imp-legendbox">
        <h4>${esc(t("importer.park.heading"))}</h4>
        <p class="ext-note">${esc(t(isPoint ? "importer.park.intro" : "importer.park.point_only"))}</p>
        <div class="ext-row">
          <button type="button" class="ext-btn" id="impRunParkBtn"${isPoint ? "" : " disabled"}>${esc(t("importer.park.run"))}</button>
        </div>
        ${renderNearParksResultHtml()}
      </div>
    </div>`;
  }

  function render() {
    if (!S.pnl) return;
    const errHtml = S.error ? `<p class="imp-error" role="alert">${esc(S.error)}</p>` : "";
    const warnHtml = S.warnings.map(w => `<p class="imp-warn">${esc(w)}</p>`).join("");
    S.pnl.body.innerHTML = `
      <div class="ext-tabs imp-tabs" role="tablist" aria-label="${esc(t("importer.tabs_label"))}">
        <button type="button" role="tab" data-imp-tab="layers" aria-selected="${S.tab === "layers"}">${esc(t("importer.tab.layers"))}</button>
        <button type="button" role="tab" data-imp-tab="table" aria-selected="${S.tab === "table"}">${esc(t("importer.tab.table"))}</button>
        <button type="button" role="tab" data-imp-tab="analysis" aria-selected="${S.tab === "analysis"}">${esc(t("importer.tab.analysis"))}</button>
      </div>
      ${errHtml}${warnHtml}
      ${renderLayersPaneHtml()}
      ${renderTablePaneHtml()}
      ${renderAnalysisPaneHtml()}
    `;
    bindPanelEvents();
  }

  function bindPanelEvents() {
    const body = S.pnl.body;
    body.querySelectorAll("[data-imp-tab]").forEach(btn => {
      btn.addEventListener("click", () => { S.tab = btn.dataset.impTab; render(); });
    });

    // Upload controls
    const dz = body.querySelector("#impDropzone");
    const fileInput = body.querySelector("#impFileInput");
    const pickBtn = body.querySelector("#impPickBtn");
    const retryBtn = body.querySelector("#impRetryBtn");
    if (pickBtn && fileInput) pickBtn.addEventListener("click", () => fileInput.click());
    if (fileInput) {
      fileInput.addEventListener("change", () => {
        if (fileInput.files && fileInput.files[0]) uploadFile(fileInput.files[0]);
      });
    }
    if (retryBtn) retryBtn.addEventListener("click", () => { if (S.pendingFile) uploadFile(S.pendingFile); });
    if (dz) {
      dz.addEventListener("dragover", ev => { if (hasFiles(ev)) { ev.preventDefault(); dz.classList.add("is-over"); } });
      dz.addEventListener("dragleave", () => dz.classList.remove("is-over"));
      dz.addEventListener("drop", ev => {
        if (!hasFiles(ev)) return;
        ev.preventDefault();
        ev.stopPropagation();
        dz.classList.remove("is-over");
        if (ev.dataTransfer.files && ev.dataTransfer.files[0]) uploadFile(ev.dataTransfer.files[0]);
      });
    }

    // Upload options state sync
    const optDet = body.querySelector(".imp-options");
    if (optDet) optDet.addEventListener("toggle", () => { S.optsOpen = optDet.open; });
    const bindOpt = (sel, key, reRender) => {
      const el = body.querySelector(sel);
      if (!el) return;
      el.addEventListener("input", () => { S.opts[key] = el.value; });
      if (reRender) el.addEventListener("change", () => { S.opts[key] = el.value; render(); });
    };
    bindOpt("#impOptName", "name", false);
    bindOpt("#impOptCrs", "crsMode", true);
    bindOpt("#impOptCrsCustom", "crsCustom", false);
    bindOpt("#impOptLon", "lon", false);
    bindOpt("#impOptLat", "lat", false);
    bindOpt("#impOptLayer", "layer", false);

    // Layer cards
    body.querySelectorAll(".imp-card").forEach(card => {
      const id = card.dataset.impId;
      const layer = layerById(id);
      if (!layer) return;
      const st = ensureStyle(layer);
      card.querySelectorAll("[data-imp-style]").forEach(inp => {
        inp.addEventListener("input", () => {
          const prop = inp.dataset.impStyle;
          st[prop] = prop === "color" ? inp.value : Number(inp.value);
          applyLayerStyleToMap(layer);
          const lbl = inp.closest("label")?.querySelector("span");
          if (lbl && prop === "opacity") lbl.textContent = `${t("importer.style.opacity")} (${Math.round(st.opacity * 100)}%)`;
          if (lbl && prop === "size") lbl.textContent = `${t("importer.style.size")} (${st.size})`;
        });
      });
      card.querySelectorAll("[data-imp-act]").forEach(btn => {
        btn.addEventListener("click", async () => {
          const act = btn.dataset.impAct;
          if (act === "toggle") {
            st.visible = !st.visible;
            if (st.visible) await ensureLayerDisplayed(layer);
            else applyLayerStyleToMap(layer);
            render();
          } else if (act === "zoom") {
            zoomToLayer(layer);
          } else if (act === "attrs") {
            S.activeId = layer.id;
            S.tab = "table";
            render();
          } else if (act === "zonal") {
            S.activeId = layer.id;
            S.zonalOpts.field = "";
            S.tab = "analysis";
            render();
          } else if (act === "delete") {
            deleteLayer(layer.id);
          }
        });
      });
    });

    // Active layer selectors in table/analysis tabs
    ["#impTableLayer", "#impAnaLayer"].forEach(sel => {
      const el = body.querySelector(sel);
      if (el) {
        el.addEventListener("change", () => {
          S.activeId = el.value;
          S.zonalOpts.field = "";
          S.zonalResult = null;
          S.nearParksResult = null;
          render();
        });
      }
    });

    // Zonal & nearest park controls
    const bindZ = (sel, key) => {
      const el = body.querySelector(sel);
      if (el) el.addEventListener("change", () => { S.zonalOpts[key] = el.value; });
    };
    bindZ("#impZonalScale", "scale");
    bindZ("#impZonalStat", "stat");
    bindZ("#impZonalField", "field");

    const runZ = body.querySelector("#impRunZonalBtn");
    if (runZ) runZ.addEventListener("click", runZonal);
    const runP = body.querySelector("#impRunParkBtn");
    if (runP) runP.addEventListener("click", runNearParks);
    const clrA = body.querySelector("#impClearAnalysisBtn");
    if (clrA) clrA.addEventListener("click", () => { clearAnalysisLayers(); render(); });

    const dlZC = body.querySelector("#impDlZonalCsv");
    if (dlZC) dlZC.addEventListener("click", downloadZonalCSV);
    const dlZG = body.querySelector("#impDlZonalGeo");
    if (dlZG) dlZG.addEventListener("click", downloadZonalGeoJSON);
    const dlPC = body.querySelector("#impDlParkCsv");
    if (dlPC) dlPC.addEventListener("click", downloadNearParksCSV);
    const dlPG = body.querySelector("#impDlParkGeo");
    if (dlPG) dlPG.addEventListener("click", downloadNearParksGeoJSON);
  }

  /* ------------------------------------------------------------------ open & lifecycle */
  function open() {
    S.pnl = S.pnl || X.panel("importer", { titleKey: "importer.title", icon: "📥" });
    S.pnl.show();
    if (!S.pnl.el._prov) {
      S.pnl.setProvenance({ status: "exploratory", assumptions: [t("importer.prov_default")] });
    }
    bindMapDrop();
    render();
    refreshLayers().catch(e => { S.error = e.message; render(); });
  }

  X.on("lang", () => { if (S.pnl && !S.pnl.el.hidden) render(); });
  X.on("theme", () => {
    S.layers.forEach(applyLayerStyleToMap);
    if (S.zonalResult) renderZonalOnMap(S.zonalResult.fc);
    if (S.nearParksResult) renderNearParksOnMap(S.nearParksResult);
  });
  X.whenMap(() => {
    bindMapDrop();
    // Restore any existing session layers silently on startup
    X.api(`${API}/layers`).then(res => {
      if (!res || !Array.isArray(res.layers) || !res.layers.length) return;
      S.layers = res.layers;
      S.layers.forEach((l, i) => ensureStyle(l, i));
      if (!S.activeId) S.activeId = S.layers[0].id;
      S.layers.forEach(l => ensureLayerDisplayed(l));
      if (S.pnl && !S.pnl.el.hidden) render();
    }).catch(() => null);
  });

  X.register({
    id: "importer",
    titleKey: "importer.title",
    subtitleKey: "importer.subtitle",
    icon: "📥",
    keywords: ["import", "upload", "geojson", "csv", "shapefile", "gpkg", "zonal", "veri", "yükle", "içe aktar", "bölge"],
    open
  });
})();
