/* PARETİZ ext module: measure — Ölçüm ve Çizim (Measure and Draw).
 * Frontend-only geodesic measurement extension (distance, polygon area + per-capita
 * helper, 64-vertex geodesic circle/buffer, auto-area of rendered polygons, GeoJSON export).
 * Pure math is exposed at window.PARETIZ_MEASURE_MATH = { ringArea, haversine, geodesicCircle }.
 * All map sources/layers are prefixed "ext-measure-" and cleaned up when the panel closes.
 */
(function () {
  "use strict";

  const R = 6371008.8;
  const DEG2RAD = Math.PI / 180;
  const RAD2DEG = 180 / Math.PI;
  const BENCHMARK_M2_PER_PERSON = 9;

  /* ------------------------------------------------------------------ pure geodesic math */
  function ringArea(ring) {
    if (!Array.isArray(ring) || ring.length < 3) return 0;
    let total = 0;
    for (let i = 0; i < ring.length; i++) {
      const p1 = ring[i];
      const p2 = ring[(i + 1) % ring.length];
      if (!p1 || !p2) continue;
      const lon1 = Number(p1[0]), lat1 = Number(p1[1]);
      const lon2 = Number(p2[0]), lat2 = Number(p2[1]);
      if (!Number.isFinite(lon1) || !Number.isFinite(lat1) || !Number.isFinite(lon2) || !Number.isFinite(lat2)) continue;
      total += (lon2 - lon1) * DEG2RAD * (2 + Math.sin(lat1 * DEG2RAD) + Math.sin(lat2 * DEG2RAD));
    }
    return Math.abs(total * R * R / 2);
  }

  function haversine(p1, p2) {
    if (!p1 || !p2) return 0;
    const lon1 = Number(p1[0]), lat1 = Number(p1[1]);
    const lon2 = Number(p2[0]), lat2 = Number(p2[1]);
    if (!Number.isFinite(lon1) || !Number.isFinite(lat1) || !Number.isFinite(lon2) || !Number.isFinite(lat2)) return 0;
    const dLat = (lat2 - lat1) * DEG2RAD;
    const dLon = (lon2 - lon1) * DEG2RAD;
    const lat1r = lat1 * DEG2RAD;
    const lat2r = lat2 * DEG2RAD;
    const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1r) * Math.cos(lat2r) * Math.sin(dLon / 2) ** 2;
    const c = 2 * Math.atan2(Math.sqrt(Math.max(0, a)), Math.sqrt(Math.max(0, 1 - a)));
    return R * c;
  }

  function geodesicCircle(center, radiusM, steps = 64) {
    if (!center || !Number.isFinite(Number(radiusM)) || Number(radiusM) <= 0) return [];
    const lon = Number(center[0]), lat = Number(center[1]);
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) return [];
    const n = Math.max(8, Math.round(Number(steps) || 64));
    const lat1 = lat * DEG2RAD;
    const lon1 = lon * DEG2RAD;
    const delta = Number(radiusM) / R;
    const sinLat1 = Math.sin(lat1), cosLat1 = Math.cos(lat1);
    const sinDelta = Math.sin(delta), cosDelta = Math.cos(delta);
    const ring = [];
    for (let i = 0; i < n; i++) {
      const brng = (i / n) * 2 * Math.PI;
      const sinLat2 = sinLat1 * cosDelta + cosLat1 * sinDelta * Math.cos(brng);
      const lat2 = Math.asin(Math.max(-1, Math.min(1, sinLat2)));
      const lon2 = lon1 + Math.atan2(
        Math.sin(brng) * sinDelta * cosLat1,
        cosDelta - sinLat1 * sinLat2
      );
      ring.push([lon2 * RAD2DEG, lat2 * RAD2DEG]);
    }
    if (ring.length) ring.push([ring[0][0], ring[0][1]]);
    return ring;
  }

  const rootGlobal = typeof window !== "undefined" ? window : globalThis;
  rootGlobal.PARETIZ_MEASURE_MATH = { ringArea, haversine, geodesicCircle };

  const P = rootGlobal.PARETIZ;
  if (!P || !P.ext) return;
  const X = P.ext;
  const t = (key, params) => X.t(key, params);
  const esc = s => X.esc(s == null ? "" : String(s));
  const PFX = "ext-measure-";
  const SRC = `${PFX}src`;

  /* ------------------------------------------------------------------ strings */
  X.strings({
    tr: {
      "measure.title": "Ölçüm ve Çizim",
      "measure.subtitle": "Jeodezik mesafe, alan, çember/tampon ve katman alanı",
      "measure.mode.label": "Ölçüm aracı",
      "measure.mode.line": "Mesafe",
      "measure.mode.polygon": "Alan",
      "measure.mode.circle": "Çember / tampon",
      "measure.mode.auto": "Otomatik alan",
      "measure.hint.idle": "Başlamak için yukarıdan bir ölçüm aracı seçin.",
      "measure.hint.paused": "Ölçüm duraklatıldı: başka bir araç açık. Sürdürmek için bu paneli öne alın ya da aracı yeniden seçin.",
      "measure.hint.line": "Haritaya tıklayarak noktaları ekleyin; çift tık veya Enter bitirir, Backspace son noktayı siler, Esc iptal.",
      "measure.hint.polygon": "Haritaya tıklayarak köşeleri ekleyin; çift tık veya Enter kapatır, Backspace son köşeyi siler, Esc iptal.",
      "measure.hint.circle": "Yarıçapı metre cinsinden girin ve haritada merkez noktasına tıklayın; Esc iptal.",
      "measure.hint.auto": "Haritada görünür bir çokgene tıklayın; jeodezik alanı ölçülür, Esc iptal.",
      "measure.circle.radius": "Yarıçap (m)",
      "measure.circle.invalid_radius": "Geçerli ve sıfırdan büyük bir yarıçap (m) girin.",
      "measure.act.undo": "Son noktayı sil",
      "measure.act.finish": "Bitir",
      "measure.act.cancel": "İptal",
      "measure.act.clear": "Tümünü temizle",
      "measure.act.download": "GeoJSON indir",
      "measure.act.delete": "Sil",
      "measure.act.zoom": "Yakınlaş",
      "measure.live.title": "Canlı önizleme",
      "measure.live.points": "{n} nokta",
      "measure.live.total_len": "Toplam mesafe",
      "measure.live.last_seg": "Son parça",
      "measure.live.area": "Alan",
      "measure.live.perim": "Çevre",
      "measure.live.radius": "Yarıçap",
      "measure.res.title": "Ölçüm sonucu",
      "measure.res.segments": "Parça uzunlukları",
      "measure.res.segment_n": "Parça {n}",
      "measure.res.parts": "{n} parça",
      "measure.res.holes": "{n} boşluk",
      "measure.res.declared": "Öznitelikte {field}: {val} ({diff}% ölçüme göre)",
      "measure.auto.none": "Bu noktada görünür çokgen bulunamadı; bir çokgen katmanı açıp tekrar deneyin.",
      "measure.auto.src_geojson": "Kaynak GeoJSON geometrisi (not: vektör karo katmanlarında geometri karo kenarında kesilebilir).",
      "measure.auto.src_rendered": "Ekrandaki katman geometrisi — vektör karo (MVT) katmanlarında geometri karo kenarında kesilebilir.",
      "measure.auto.default_name": "Çokgen {n}",
      "measure.kind.line": "Mesafe {n}",
      "measure.kind.polygon": "Alan {n}",
      "measure.kind.circle": "Çember r = {r}",
      "measure.percap.title": "Kişi başı yeşil alan yardımcısı",
      "measure.percap.pop": "Nüfus (kişi)",
      "measure.percap.pop_ph": "ör. 5000",
      "measure.percap.no_area": "Kişi başı alan hesabı için bir alan, çember veya otomatik alan ölçün.",
      "measure.percap.enter_pop": "Seçili alan ({area}) için nüfus girin.",
      "measure.percap.value": "{val} m²/kişi",
      "measure.percap.cmp_above": "Kentsel yeşil alanlar için sık anılan 9 m²/kişi ölçütünden +{diff} m²/kişi yüksek (×{ratio}).",
      "measure.percap.cmp_below": "Kentsel yeşil alanlar için sık anılan 9 m²/kişi ölçütünden −{diff} m²/kişi düşük (×{ratio}).",
      "measure.percap.cmp_equal": "Kentsel yeşil alanlar için sık anılan 9 m²/kişi ölçütüyle eşit (×1,00).",
      "measure.list.title": "Kayıtlı ölçümler ({n})",
      "measure.list.empty": "Henüz kayıtlı ölçüm yok.",
      "measure.export.empty": "İndirilecek ölçüm yok.",
      "measure.cancelled": "Ölçüm modu kapatıldı.",
      "measure.need_more": "Bitirmek için daha fazla nokta gerekli."
    },
    en: {
      "measure.title": "Measure and Draw",
      "measure.subtitle": "Geodesic distance, area, circle/buffer and feature area",
      "measure.mode.label": "Measure tool",
      "measure.mode.line": "Distance",
      "measure.mode.polygon": "Area",
      "measure.mode.circle": "Circle / buffer",
      "measure.mode.auto": "Auto-area",
      "measure.hint.idle": "Choose a measurement tool above to begin.",
      "measure.hint.paused": "Measuring is paused: another tool is open. Bring this panel forward or choose the tool again to resume.",
      "measure.hint.line": "Click on the map to place points; double-click or Enter finishes, Backspace removes the last vertex, Esc cancels.",
      "measure.hint.polygon": "Click on the map to place corners; double-click or Enter closes, Backspace removes the last vertex, Esc cancels.",
      "measure.hint.circle": "Enter a radius in metres and click a centre point on the map; Esc cancels.",
      "measure.hint.auto": "Click any visible polygon on the map to measure its geodesic area; Esc cancels.",
      "measure.circle.radius": "Radius (m)",
      "measure.circle.invalid_radius": "Enter a valid radius in metres greater than zero.",
      "measure.act.undo": "Remove last vertex",
      "measure.act.finish": "Finish",
      "measure.act.cancel": "Cancel",
      "measure.act.clear": "Clear all",
      "measure.act.download": "Download GeoJSON",
      "measure.act.delete": "Delete",
      "measure.act.zoom": "Zoom",
      "measure.live.title": "Live preview",
      "measure.live.points": "{n} vertices",
      "measure.live.total_len": "Total distance",
      "measure.live.last_seg": "Last segment",
      "measure.live.area": "Area",
      "measure.live.perim": "Perimeter",
      "measure.live.radius": "Radius",
      "measure.res.title": "Measurement result",
      "measure.res.segments": "Segment lengths",
      "measure.res.segment_n": "Segment {n}",
      "measure.res.parts": "{n} parts",
      "measure.res.holes": "{n} holes",
      "measure.res.declared": "Attribute {field}: {val} ({diff}% vs measured)",
      "measure.auto.none": "No visible polygon found at this point; turn on a polygon layer and try again.",
      "measure.auto.src_geojson": "Source GeoJSON geometry (note: vector-tile geometry may be clipped at tile edges).",
      "measure.auto.src_rendered": "Rendered layer geometry — on vector-tile layers, geometry may be clipped at tile edges.",
      "measure.auto.default_name": "Polygon {n}",
      "measure.kind.line": "Distance {n}",
      "measure.kind.polygon": "Area {n}",
      "measure.kind.circle": "Circle r = {r}",
      "measure.percap.title": "Per-capita green space helper",
      "measure.percap.pop": "Population (people)",
      "measure.percap.pop_ph": "e.g. 5000",
      "measure.percap.no_area": "Measure an area, circle or polygon feature to compute m² per person.",
      "measure.percap.enter_pop": "Enter a population for the selected area ({area}).",
      "measure.percap.value": "{val} m²/person",
      "measure.percap.cmp_above": "{diff} m²/person above the 9 m²/person benchmark often quoted for urban green space (×{ratio}).",
      "measure.percap.cmp_below": "{diff} m²/person below the 9 m²/person benchmark often quoted for urban green space (×{ratio}).",
      "measure.percap.cmp_equal": "Equal to the 9 m²/person benchmark often quoted for urban green space (×1.00).",
      "measure.list.title": "Measured results ({n})",
      "measure.list.empty": "No measurements yet.",
      "measure.export.empty": "No measurements to download.",
      "measure.cancelled": "Measurement mode closed.",
      "measure.need_more": "More vertices are needed to finish."
    }
  });

  /* ------------------------------------------------------------------ state & helpers */
  const COLORS = { line: "#1f9b8e", polygon: "#1f9b8e", circle: "#cf9836", auto: "#5b7fb8" };
  const S = {
    mode: null,
    draft: [],
    hover: null,
    radiusM: 500,
    popText: "",
    items: [],
    selectedId: null,
    nextSeq: 1,
    drawToken: 0,
    ownsDraw: false,
    paused: false,
    markers: [],
    listenersBound: false,
    styledataBound: false
  };
  let pnl = null;
  const urlCache = new Map();

  function locale() { return P.locale ? P.locale() : (X.lang() === "en" ? "en-GB" : "tr-TR"); }
  function fmtNum(v, maxDigits = 1) {
    if (!Number.isFinite(v)) return "—";
    return v.toLocaleString(locale(), { maximumFractionDigits: maxDigits });
  }
  function fmtLen(m) {
    if (!Number.isFinite(m)) return "—";
    if (m < 1000) return `${fmtNum(m, m < 10 ? 1 : 0)} m`;
    return `${fmtNum(m / 1000, 2)} km`;
  }
  function fmtArea(m2) {
    if (!Number.isFinite(m2)) return "—";
    const m2Str = `${fmtNum(m2, m2 < 100 ? 1 : 0)} m²`;
    if (m2 >= 10000) return `${fmtNum(m2 / 10000, 2)} ha (${m2Str})`;
    return m2Str;
  }
  function fmtAreaShort(m2) {
    if (!Number.isFinite(m2)) return "—";
    if (m2 < 10000) return `${fmtNum(m2, 0)} m²`;
    if (m2 < 1e6) return `${fmtNum(m2 / 10000, 2)} ha`;
    return `${fmtNum(m2 / 1e6, 3)} km²`;
  }
  function segmentLengths(coords) {
    const out = [];
    for (let i = 1; i < coords.length; i++) out.push(haversine(coords[i - 1], coords[i]));
    return out;
  }
  function lineLength(coords) {
    return segmentLengths(coords).reduce((acc, d) => acc + d, 0);
  }
  function geometryMeasure(geometry) {
    if (!geometry) return { area: 0, perimeter: 0, parts: 0, holes: 0 };
    const polys = geometry.type === "Polygon" ? [geometry.coordinates]
      : geometry.type === "MultiPolygon" ? geometry.coordinates : [];
    let area = 0, perimeter = 0, holes = 0;
    polys.forEach(rings => {
      rings.forEach((ring, idx) => {
        const a = ringArea(ring);
        if (idx === 0) {
          area += a;
          perimeter += lineLength(ring);
        } else {
          area -= a;
          holes += 1;
        }
      });
    });
    return { area: Math.max(0, area), perimeter, parts: polys.length, holes };
  }
  function ringCentroid(ring) {
    if (!Array.isArray(ring) || !ring.length) return null;
    let a = 0, cx = 0, cy = 0;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const f = ring[j][0] * ring[i][1] - ring[i][0] * ring[j][1];
      a += f;
      cx += (ring[j][0] + ring[i][0]) * f;
      cy += (ring[j][1] + ring[i][1]) * f;
    }
    if (Math.abs(a) < 1e-14) {
      const n = ring.length;
      return [ring.reduce((s, p) => s + p[0], 0) / n, ring.reduce((s, p) => s + p[1], 0) / n];
    }
    return [cx / (3 * a), cy / (3 * a)];
  }
  function primaryRing(geometry) {
    if (!geometry) return null;
    if (geometry.type === "Polygon") return geometry.coordinates[0];
    if (geometry.type === "MultiPolygon") {
      let best = null, bestA = -1;
      geometry.coordinates.forEach(poly => {
        const a = ringArea(poly[0]);
        if (a > bestA) { bestA = a; best = poly[0]; }
      });
      return best;
    }
    return null;
  }
  function midpoint(a, b) { return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; }
  function parsePosNum(text) {
    if (text === null || text === undefined) return null;
    const cleaned = String(text).trim().replace(/\s+/g, "").replace(",", ".");
    if (!cleaned) return null;
    const n = Number(cleaned);
    return Number.isFinite(n) && n > 0 ? n : null;
  }

  /* ------------------------------------------------------------------ source lookup for auto-area */
  function sameProps(a = {}, b = {}) {
    const keys = Object.keys(a).filter(k => typeof a[k] !== "object" && a[k] !== undefined);
    if (!keys.length) return false;
    return keys.every(k => String(a[k]) === String(b?.[k]));
  }
  async function sourceFeatures(m, sourceId) {
    const src = sourceId ? m.getSource(sourceId) : null;
    if (!src || src.type !== "geojson") return null;
    let data = null;
    try { data = src.serialize && src.serialize().data; } catch (_) { data = null; }
    if (typeof data === "string") {
      if (!urlCache.has(data)) {
        urlCache.set(data, fetch(data).then(r => (r.ok ? r.json() : null)).catch(() => null));
      }
      data = await urlCache.get(data);
    }
    return data && Array.isArray(data.features) ? data.features : null;
  }
  function featureTitle(props, layerId, seq) {
    const p = props || {};
    const raw = p.name || p.YESILADI || p.ADI || p.ad || p.mahalle_adi || p.MAHALLE_ADI ||
      p.mahalle || p.ilce_adi || p.display_name || p.candidate_id || p.unit_id ||
      (p.adano ? `${p.adano}/${p.parselno ?? ""}` : null) || layerId;
    return raw ? String(raw) : t("measure.auto.default_name", { n: seq });
  }

  /* ------------------------------------------------------------------ map layers & markers */
  function clearMarkers() {
    S.markers.forEach(mk => { try { mk.remove(); } catch (_) { /* ignore */ } });
    S.markers = [];
  }
  function addMarker(m, lngLat, text, cls) {
    if (!m || !lngLat || !rootGlobal.maplibregl) return;
    const el = document.createElement("div");
    el.className = cls ? `measure-map-label ${cls}` : "measure-map-label";
    el.textContent = text;
    const mk = new rootGlobal.maplibregl.Marker({ element: el, anchor: "center" }).setLngLat(lngLat).addTo(m);
    S.markers.push(mk);
  }
  function ensureLayers(m) {
    if (!m) return;
    X.setGeoJSON(SRC, { type: "FeatureCollection", features: [] });
    X.addLayerOnce({
      id: `${PFX}fill`,
      type: "fill",
      source: SRC,
      filter: ["==", "$type", "Polygon"],
      paint: {
        "fill-color": ["coalesce", ["get", "color"], "#1f9b8e"],
        "fill-opacity": ["case", ["boolean", ["get", "draft"], false], 0.14, 0.22]
      }
    });
    X.addLayerOnce({
      id: `${PFX}line`,
      type: "line",
      source: SRC,
      filter: ["!=", "$type", "Point"],
      paint: {
        "line-color": ["coalesce", ["get", "color"], "#1f9b8e"],
        "line-width": ["case", ["boolean", ["get", "selected"], false], 3.5, 2.4],
        "line-dasharray": ["case", ["boolean", ["get", "draft"], false], ["literal", [2, 2]], ["literal", [1, 0]]]
      }
    });
    X.addLayerOnce({
      id: `${PFX}pt`,
      type: "circle",
      source: SRC,
      filter: ["==", "$type", "Point"],
      paint: {
        "circle-radius": 4.2,
        "circle-color": "#ffffff",
        "circle-stroke-color": ["coalesce", ["get", "color"], "#1f9b8e"],
        "circle-stroke-width": 2
      }
    });
  }
  function removeMapVisuals() {
    clearMarkers();
    X.removeByPrefix(PFX);
  }
  function renderMap() {
    const m = X.getMap();
    if (!m || !pnl || pnl.el.hidden) return;
    if (!m.getSource(SRC)) ensureLayers(m);
    clearMarkers();
    const features = [];

    S.items.forEach(item => {
      const isSel = item.id === S.selectedId;
      const color = isSel ? "#c96e52" : (COLORS[item.mode] || "#1f9b8e");
      features.push({
        type: "Feature",
        properties: { color, selected: isSel, draft: false },
        geometry: item.geometry
      });
      if (item.mode === "line") {
        const coords = item.geometry.coordinates;
        coords.forEach(pt => features.push({ type: "Feature", properties: { color }, geometry: { type: "Point", coordinates: pt } }));
        for (let i = 1; i < coords.length; i++) {
          addMarker(m, midpoint(coords[i - 1], coords[i]), fmtLen(haversine(coords[i - 1], coords[i])), isSel ? "is-sel" : "");
        }
        if (coords.length >= 2) {
          addMarker(m, coords[coords.length - 1], `Σ ${fmtLen(item.lengthM)}`, `is-total${isSel ? " is-sel" : ""}`);
        }
      } else if (item.mode === "polygon") {
        const ring = item.geometry.coordinates[0] || [];
        for (let i = 0; i < ring.length - 1; i++) {
          features.push({ type: "Feature", properties: { color }, geometry: { type: "Point", coordinates: ring[i] } });
          if (ring.length <= 20) {
            addMarker(m, midpoint(ring[i], ring[i + 1]), fmtLen(haversine(ring[i], ring[i + 1])), isSel ? "is-sel" : "");
          }
        }
        const c = ringCentroid(ring);
        if (c) addMarker(m, c, fmtAreaShort(item.areaM2), `is-total${isSel ? " is-sel" : ""}`);
      } else if (item.mode === "circle") {
        const ring = item.geometry.coordinates[0] || [];
        if (item.center) {
          features.push({ type: "Feature", properties: { color }, geometry: { type: "Point", coordinates: item.center } });
          if (ring.length) {
            const edgePt = ring[Math.floor((ring.length - 1) / 4)] || ring[0];
            features.push({
              type: "Feature",
              properties: { color, draft: true },
              geometry: { type: "LineString", coordinates: [item.center, edgePt] }
            });
            addMarker(m, midpoint(item.center, edgePt), `r ${fmtLen(item.radiusM)}`, isSel ? "is-sel" : "");
          }
          addMarker(m, item.center, fmtAreaShort(item.areaM2), `is-total${isSel ? " is-sel" : ""}`);
        }
      } else if (item.mode === "auto") {
        const ring = primaryRing(item.geometry);
        const c = ring ? ringCentroid(ring) : null;
        if (c) addMarker(m, c, fmtAreaShort(item.areaM2), `is-total${isSel ? " is-sel" : ""}`);
      }
    });

    // Live rubber-band preview
    if (S.mode === "line" && S.draft.length >= 1) {
      const live = S.hover ? [...S.draft, S.hover] : [...S.draft];
      S.draft.forEach(pt => features.push({ type: "Feature", properties: { color: COLORS.line }, geometry: { type: "Point", coordinates: pt } }));
      if (live.length >= 2) {
        features.push({ type: "Feature", properties: { color: COLORS.line, draft: true }, geometry: { type: "LineString", coordinates: live } });
        for (let i = 1; i < live.length; i++) {
          addMarker(m, midpoint(live[i - 1], live[i]), fmtLen(haversine(live[i - 1], live[i])), "is-draft");
        }
        addMarker(m, live[live.length - 1], `Σ ${fmtLen(lineLength(live))}`, "is-draft is-total");
      }
    } else if (S.mode === "polygon" && S.draft.length >= 1) {
      const live = S.hover ? [...S.draft, S.hover] : [...S.draft];
      S.draft.forEach(pt => features.push({ type: "Feature", properties: { color: COLORS.polygon }, geometry: { type: "Point", coordinates: pt } }));
      if (live.length === 2) {
        features.push({ type: "Feature", properties: { color: COLORS.polygon, draft: true }, geometry: { type: "LineString", coordinates: live } });
        addMarker(m, midpoint(live[0], live[1]), fmtLen(haversine(live[0], live[1])), "is-draft");
      } else if (live.length >= 3) {
        const ring = [...live, live[0]];
        features.push({ type: "Feature", properties: { color: COLORS.polygon, draft: true }, geometry: { type: "Polygon", coordinates: [ring] } });
        for (let i = 0; i < ring.length - 1; i++) {
          addMarker(m, midpoint(ring[i], ring[i + 1]), fmtLen(haversine(ring[i], ring[i + 1])), "is-draft");
        }
        const c = ringCentroid(ring);
        if (c) addMarker(m, c, fmtAreaShort(ringArea(ring)), "is-draft is-total");
      }
    } else if (S.mode === "circle" && S.hover && S.radiusM > 0) {
      const ring = geodesicCircle(S.hover, S.radiusM, 64);
      if (ring.length) {
        features.push({ type: "Feature", properties: { color: COLORS.circle, draft: true }, geometry: { type: "Polygon", coordinates: [ring] } });
        features.push({ type: "Feature", properties: { color: COLORS.circle }, geometry: { type: "Point", coordinates: S.hover } });
        const area = ringArea(ring);
        addMarker(m, S.hover, `r ${fmtLen(S.radiusM)} · ${fmtAreaShort(area)}`, "is-draft is-total");
      }
    }

    const src = m.getSource(SRC);
    if (src) src.setData({ type: "FeatureCollection", features });
  }

  /* ------------------------------------------------------------------ measurement recording */
  function addItem(item) {
    S.items.push(item);
    S.selectedId = item.id;
    renderMap();
    renderPanel();
  }

  function recordLine(coords) {
    const segs = segmentLengths(coords);
    const total = segs.reduce((a, b) => a + b, 0);
    const seq = S.nextSeq++;
    addItem({
      id: `m-${seq}`,
      seq,
      mode: "line",
      title: t("measure.kind.line", { n: seq }),
      geometry: { type: "LineString", coordinates: coords },
      lengthM: total,
      segmentsM: segs,
      areaM2: null,
      perimeterM: null
    });
  }

  function recordPolygon(ring) {
    const areaM2 = ringArea(ring);
    const perimeterM = lineLength(ring);
    const segmentsM = segmentLengths(ring);
    const seq = S.nextSeq++;
    addItem({
      id: `m-${seq}`,
      seq,
      mode: "polygon",
      title: t("measure.kind.polygon", { n: seq }),
      geometry: { type: "Polygon", coordinates: [ring] },
      lengthM: null,
      segmentsM,
      areaM2,
      perimeterM
    });
  }

  function recordCircle(center, radiusM) {
    const ring = geodesicCircle(center, radiusM, 64);
    if (!ring.length) return;
    const areaM2 = ringArea(ring);
    const perimeterM = lineLength(ring);
    const seq = S.nextSeq++;
    addItem({
      id: `m-${seq}`,
      seq,
      mode: "circle",
      title: t("measure.kind.circle", { r: fmtLen(radiusM) }),
      geometry: { type: "Polygon", coordinates: [ring] },
      center,
      radiusM,
      areaM2,
      perimeterM,
      lengthM: null,
      segmentsM: null
    });
  }

  async function recordAutoAreaAt(lngLat) {
    const m = X.getMap();
    if (!m) return;
    const pt = m.project(lngLat);
    const pad = 4;
    const box = [[pt.x - pad, pt.y - pad], [pt.x + pad, pt.y + pad]];
    const feats = m.queryRenderedFeatures(box).filter(f => {
      const lid = f.layer && f.layer.id ? f.layer.id : "";
      if (!lid || lid.startsWith(PFX) || lid.startsWith("ext-draw")) return false;
      const gtype = f.geometry && f.geometry.type ? f.geometry.type : "";
      return /Polygon/.test(gtype);
    });
    const hit = feats[0];
    if (!hit) {
      X.toast(t("measure.auto.none"));
      return;
    }
    let geometry = hit.geometry;
    let geomOrigin = "rendered";
    const all = await sourceFeatures(m, hit.source);
    if (all) {
      const match = (hit.id != null && all.find(f => f.id === hit.id)) ||
        all.find(f => sameProps(hit.properties, f.properties));
      if (match && match.geometry && /Polygon/.test(match.geometry.type || "")) {
        geometry = match.geometry;
        geomOrigin = "geojson";
      }
    }
    const meas = geometryMeasure(geometry);
    const p = hit.properties || {};
    const seq = S.nextSeq++;
    const title = featureTitle(p, hit.layer.id, seq);
    const declared = ["area_m2", "alan_m2", "polygon_area_m2", "tapualan", "parsel_alan_m2", "b_area", "declared_area_m2", "guvenli_alan_m2"]
      .map(k => [k, Number(p[k])])
      .filter(([, v]) => Number.isFinite(v) && v > 0);
    addItem({
      id: `m-${seq}`,
      seq,
      mode: "auto",
      title,
      geometry,
      areaM2: meas.area,
      perimeterM: meas.perimeter,
      parts: meas.parts,
      holes: meas.holes,
      sourceLayer: hit.layer.id,
      geomOrigin,
      declaredAttrs: declared,
      lengthM: null,
      segmentsM: null
    });
  }

  /* ------------------------------------------------------------------ drawing loop via ext.draw */
  function bindMapListeners() {
    const m = X.getMap();
    if (!m) return;
    if (!S.listenersBound) {
      S.listenersBound = true;
      m.on("click", onMapClick);
      m.on("mousemove", onMapMove);
      document.addEventListener("keydown", onDocKey, true);
    }
    if (!S.styledataBound) {
      S.styledataBound = true;
      m.on("styledata", () => {
        if (pnl && !pnl.el.hidden && !m.getSource(SRC)) renderMap();
      });
    }
  }

  function onMapClick(e) {
    if (!S.mode || !pnl || pnl.el.hidden) return;
    if (S.mode === "line" || S.mode === "polygon") {
      S.draft.push([e.lngLat.lng, e.lngLat.lat]);
      renderMap();
      updateLiveBox();
    }
  }

  function onMapMove(e) {
    if (!S.mode || !pnl || pnl.el.hidden) return;
    S.hover = [e.lngLat.lng, e.lngLat.lat];
    if (S.mode === "circle" || S.draft.length) {
      renderMap();
      updateLiveBox();
    }
  }

  function onDocKey(e) {
    if (!S.mode || !pnl || pnl.el.hidden) return;
    if (X.isTypingTarget ? X.isTypingTarget(e) : (e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName))) return;
    if (e.key === "Backspace" && S.draft.length) {
      S.draft.pop();
      renderMap();
      updateLiveBox();
    }
  }

  /** Ends a draw that measure started (never another tool's) and invalidates its pending promise. */
  function stopOwnDraw() {
    S.drawToken += 1;
    if (S.ownsDraw) { S.ownsDraw = false; X.clearDraw(); }
  }
  function measureActive() { return !!(pnl && !pnl.el.hidden && !pnl.el.classList.contains("ext-min")); }
  function pauseMeasure() {
    if (!S.mode || S.paused) return;
    S.paused = true;
    stopOwnDraw();
    S.draft = [];
    S.hover = null;
    renderMap();
    renderPanel();
  }
  function resumeMeasure() {
    if (!S.paused) return;
    S.paused = false;
    if (S.mode && measureActive()) armDraw();
    renderMap();
    renderPanel();
  }

  function armDraw() {
    if (!S.mode || S.paused || !measureActive()) return;
    const drawKind = S.mode === "line" ? "line" : S.mode === "polygon" ? "polygon" : "point";
    const token = ++S.drawToken;
    S.draft = [];
    renderMap();
    updateLiveBox();
    S.ownsDraw = true;
    X.draw(drawKind).then(async feat => {
      if (token !== S.drawToken) return;
      S.ownsDraw = false;
      const expectedMode = S.mode;
      X.clearDraw();
      S.draft = [];
      if (expectedMode === "line") {
        recordLine(feat.geometry.coordinates);
      } else if (expectedMode === "polygon") {
        recordPolygon(feat.geometry.coordinates[0]);
      } else if (expectedMode === "circle") {
        if (!(S.radiusM > 0)) {
          X.toast(t("measure.circle.invalid_radius"));
        } else {
          recordCircle(feat.geometry.coordinates, S.radiusM);
        }
      } else if (expectedMode === "auto") {
        await recordAutoAreaAt(feat.geometry.coordinates);
      }
      if (token === S.drawToken && S.mode === expectedMode && !S.paused && measureActive()) {
        armDraw();
      }
    }).catch(err => {
      if (token !== S.drawToken) return;
      S.ownsDraw = false;
      // If another tool's draw replaced ours, leave it running; otherwise remove our leftover draw layers.
      if (!X.isDrawing()) X.clearDraw();
      S.draft = [];
      S.hover = null;
      if (err && err.message === "cancelled") {
        S.mode = null;
        renderMap();
        renderPanel();
        X.toast(t("measure.cancelled"));
      } else if (err) {
        S.mode = null;
        renderMap();
        renderPanel();
        X.toast(t("ext.error", { msg: err.message || String(err) }));
      }
    });
  }

  function setMode(nextMode) {
    const target = S.mode === nextMode ? null : nextMode;
    stopOwnDraw();
    S.paused = false;
    S.draft = [];
    S.hover = null;
    S.mode = target;
    if (S.mode) {
      bindMapListeners();
      armDraw();
    }
    renderMap();
    renderPanel();
  }

  function finishCurrent() {
    if (S.mode !== "line" && S.mode !== "polygon") return;
    const need = S.mode === "polygon" ? 3 : 2;
    if (S.draft.length < need) {
      X.toast(t("measure.need_more"));
      return;
    }
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
  }

  function undoCurrent() {
    if (!S.draft.length) return;
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Backspace", bubbles: true }));
  }

  function cancelCurrent() {
    if (!S.mode) return;
    stopOwnDraw();
    S.paused = false;
    S.draft = [];
    S.hover = null;
    S.mode = null;
    renderMap();
    renderPanel();
  }

  /* ------------------------------------------------------------------ UI rendering */
  function selectedItem() {
    if (S.selectedId) {
      const found = S.items.find(it => it.id === S.selectedId);
      if (found) return found;
    }
    return S.items.length ? S.items[S.items.length - 1] : null;
  }

  function activeAreaItem() {
    const sel = selectedItem();
    if (sel && Number.isFinite(sel.areaM2)) return sel;
    for (let i = S.items.length - 1; i >= 0; i--) {
      if (Number.isFinite(S.items[i].areaM2)) return S.items[i];
    }
    return null;
  }

  function liveBoxHtml() {
    if (S.mode === "line") {
      const pts = S.hover && S.draft.length ? [...S.draft, S.hover] : S.draft;
      const segs = segmentLengths(pts);
      const total = segs.reduce((a, b) => a + b, 0);
      const last = segs.length ? segs[segs.length - 1] : 0;
      return `
        <div class="measure-card measure-live">
          <div class="measure-card-head">
            <strong>${esc(t("measure.live.title"))}</strong>
            <span class="measure-mono">${esc(t("measure.live.points", { n: S.draft.length }))}</span>
          </div>
          <div class="measure-kv-grid">
            <div><span>${esc(t("measure.live.total_len"))}</span><b>${esc(fmtLen(total))}</b></div>
            <div><span>${esc(t("measure.live.last_seg"))}</span><b>${esc(fmtLen(last))}</b></div>
          </div>
        </div>`;
    }
    if (S.mode === "polygon") {
      const pts = S.hover && S.draft.length ? [...S.draft, S.hover] : S.draft;
      const ring = pts.length >= 3 ? [...pts, pts[0]] : pts;
      const area = ring.length >= 4 ? ringArea(ring) : 0;
      const perim = ring.length >= 2 ? lineLength(ring) : 0;
      return `
        <div class="measure-card measure-live">
          <div class="measure-card-head">
            <strong>${esc(t("measure.live.title"))}</strong>
            <span class="measure-mono">${esc(t("measure.live.points", { n: S.draft.length }))}</span>
          </div>
          <div class="measure-kv-grid">
            <div><span>${esc(t("measure.live.area"))}</span><b>${esc(fmtArea(area))}</b></div>
            <div><span>${esc(t("measure.live.perim"))}</span><b>${esc(fmtLen(perim))}</b></div>
          </div>
        </div>`;
    }
    if (S.mode === "circle") {
      const r = Number(S.radiusM) || 0;
      const area = r > 0 ? Math.PI * r * r : 0;
      return `
        <div class="measure-card measure-live">
          <div class="measure-card-head"><strong>${esc(t("measure.live.title"))}</strong></div>
          <div class="measure-kv-grid">
            <div><span>${esc(t("measure.live.radius"))}</span><b>${esc(fmtLen(r))}</b></div>
            <div><span>${esc(t("measure.live.area"))}</span><b>${esc(fmtArea(area))}</b></div>
          </div>
        </div>`;
    }
    return "";
  }

  function updateLiveBox() {
    if (!pnl || pnl.el.hidden) return;
    const host = pnl.body.querySelector("#measureLiveBox");
    if (host) host.innerHTML = liveBoxHtml();
    const undoBtn = pnl.body.querySelector("[data-mact='undo']");
    const finBtn = pnl.body.querySelector("[data-mact='finish']");
    if (undoBtn) undoBtn.disabled = !S.draft.length;
    if (finBtn) {
      const need = S.mode === "polygon" ? 3 : 2;
      finBtn.disabled = !(S.mode === "line" || S.mode === "polygon") || S.draft.length < need;
    }
  }

  function perCapitaOutputHtml() {
    const item = activeAreaItem();
    if (!item || !(item.areaM2 > 0)) {
      return `<p class="ext-note">${esc(t("measure.percap.no_area"))}</p>`;
    }
    const pop = parsePosNum(S.popText);
    if (pop === null) {
      return `<p class="ext-note">${esc(t("measure.percap.enter_pop", { area: fmtAreaShort(item.areaM2) }))}</p>`;
    }
    const m2pp = item.areaM2 / pop;
    const diff = m2pp - BENCHMARK_M2_PER_PERSON;
    const ratio = fmtNum(m2pp / BENCHMARK_M2_PER_PERSON, 2);
    const valStr = fmtNum(m2pp, 2);
    let cmpText;
    if (Math.abs(diff) < 0.005) {
      cmpText = t("measure.percap.cmp_equal");
    } else if (diff > 0) {
      cmpText = t("measure.percap.cmp_above", { diff: fmtNum(diff, 2), ratio });
    } else {
      cmpText = t("measure.percap.cmp_below", { diff: fmtNum(Math.abs(diff), 2), ratio });
    }
    return `
      <div class="measure-percap-val">${esc(t("measure.percap.value", { val: valStr }))}</div>
      <p class="ext-note">${esc(cmpText)}</p>`;
  }

  function updatePerCapitaOutput() {
    if (!pnl || pnl.el.hidden) return;
    const out = pnl.body.querySelector("#measurePerCapOut");
    if (out) out.innerHTML = perCapitaOutputHtml();
  }

  function selectedResultHtml() {
    const s = selectedItem();
    if (!s) return "";
    if (s.mode === "line") {
      const segRows = (s.segmentsM || []).map((d, idx) =>
        `<li><span>${esc(t("measure.res.segment_n", { n: idx + 1 }))}</span><b class="measure-mono">${esc(fmtLen(d))}</b></li>`
      ).join("");
      return `
        <div class="measure-card">
          <div class="measure-card-head">
            <strong>${esc(s.title)}</strong>
            <span class="measure-badge">${esc(t("measure.mode.line"))}</span>
          </div>
          <div class="measure-big">${esc(fmtLen(s.lengthM))}</div>
          ${segRows ? `<div class="measure-subhead">${esc(t("measure.res.segments"))}</div><ol class="measure-segs">${segRows}</ol>` : ""}
        </div>`;
    }
    const extraMeta = [];
    if (s.mode === "circle") extraMeta.push(`${t("measure.live.radius")}: ${fmtLen(s.radiusM)}`);
    if (s.parts > 1) extraMeta.push(t("measure.res.parts", { n: s.parts }));
    if (s.holes > 0) extraMeta.push(t("measure.res.holes", { n: s.holes }));
    const declaredHtml = (s.declaredAttrs || []).map(([k, v]) => {
      const diff = s.areaM2 > 0 ? ((v - s.areaM2) / s.areaM2) * 100 : 0;
      return `<div class="ext-note">${esc(t("measure.res.declared", { field: k, val: fmtAreaShort(v), diff: `${diff >= 0 ? "+" : ""}${diff.toFixed(0)}` }))}</div>`;
    }).join("");
    const autoNote = s.mode === "auto"
      ? `<p class="ext-note measure-warn-note">${esc(s.geomOrigin === "geojson" ? t("measure.auto.src_geojson") : t("measure.auto.src_rendered"))}</p>`
      : "";
    return `
      <div class="measure-card">
        <div class="measure-card-head">
          <strong>${esc(s.title)}</strong>
          <span class="measure-badge">${esc(t(`measure.mode.${s.mode}`))}</span>
        </div>
        <div class="measure-big">${esc(fmtArea(s.areaM2))}</div>
        <div class="measure-meta">${esc(t("measure.live.perim"))}: <b>${esc(fmtLen(s.perimeterM))}</b>${extraMeta.length ? ` · ${esc(extraMeta.join(" · "))}` : ""}</div>
        ${declaredHtml}
        ${autoNote}
      </div>`;
  }

  function renderPanel() {
    if (!pnl || pnl.el.hidden) return;
    pnl.setProvenance({ status: "exploratory", thesis_result: false, assumptions: ["EPSG:4326 spherical geodesic (R = 6371008.8 m)"] });
    const hintKey = S.mode ? (S.paused ? "measure.hint.paused" : `measure.hint.${S.mode}`) : "measure.hint.idle";
    const need = S.mode === "polygon" ? 3 : 2;
    const isPolyOrLine = S.mode === "line" || S.mode === "polygon";
    const listHtml = S.items.length
      ? S.items.map(it => {
          const val = it.mode === "line" ? fmtLen(it.lengthM) : fmtAreaShort(it.areaM2);
          const selCls = it.id === S.selectedId ? " is-selected" : "";
          return `
            <li class="measure-item${selCls}" data-id="${esc(it.id)}">
              <button type="button" class="measure-item-btn" data-select="${esc(it.id)}">
                <span class="measure-item-title">${esc(it.title)}</span>
                <b class="measure-mono">${esc(val)}</b>
              </button>
              <button type="button" class="ext-panel-btn measure-item-zoom" data-zoom="${esc(it.id)}" title="${esc(t("measure.act.zoom"))}" aria-label="${esc(t("measure.act.zoom"))}">⌖</button>
              <button type="button" class="ext-panel-btn measure-item-del" data-del="${esc(it.id)}" title="${esc(t("measure.act.delete"))}" aria-label="${esc(t("measure.act.delete"))}">×</button>
            </li>`;
        }).join("")
      : `<li class="measure-empty">${esc(t("measure.list.empty"))}</li>`;

    pnl.body.innerHTML = `
      <div class="measure-modes" role="group" aria-label="${esc(t("measure.mode.label"))}">
        ${["line", "polygon", "circle", "auto"].map(m =>
          `<button type="button" class="ext-btn" data-mode="${m}" aria-pressed="${S.mode === m}">${esc(t(`measure.mode.${m}`))}</button>`
        ).join("")}
      </div>

      ${S.mode === "circle" ? `
        <div class="measure-circle-bar">
          <label class="ext-field measure-grow">
            <span>${esc(t("measure.circle.radius"))}</span>
            <input type="number" id="measureRadius" min="1" max="100000" step="10" value="${esc(S.radiusM)}">
          </label>
          <div class="measure-presets">
            ${[100, 300, 500, 800, 1000].map(r =>
              `<button type="button" class="ext-btn measure-preset${Number(S.radiusM) === r ? " is-active" : ""}" data-radius="${r}">${r} m</button>`
            ).join("")}
          </div>
        </div>` : ""}

      <p class="ext-note measure-hint">${esc(t(hintKey))}</p>

      ${S.mode ? `
        <div class="ext-row measure-draw-acts">
          ${isPolyOrLine ? `<button type="button" class="ext-btn" data-mact="undo"${S.draft.length ? "" : " disabled"}>${esc(t("measure.act.undo"))}</button>` : ""}
          ${isPolyOrLine ? `<button type="button" class="ext-btn primary" data-mact="finish"${S.draft.length >= need ? "" : " disabled"}>${esc(t("measure.act.finish"))}</button>` : ""}
          <button type="button" class="ext-btn" data-mact="cancel">${esc(t("measure.act.cancel"))}</button>
        </div>` : ""}

      <div id="measureLiveBox">${liveBoxHtml()}</div>
      ${selectedResultHtml()}

      <section class="measure-card measure-percap">
        <div class="measure-card-head"><strong>${esc(t("measure.percap.title"))}</strong></div>
        <label class="ext-field">
          <span>${esc(t("measure.percap.pop"))}</span>
          <input type="number" id="measurePop" min="1" step="1" value="${esc(S.popText)}" placeholder="${esc(t("measure.percap.pop_ph"))}">
        </label>
        <div id="measurePerCapOut" class="measure-percap-out">${perCapitaOutputHtml()}</div>
      </section>

      <section class="measure-results">
        <div class="measure-card-head">
          <strong>${esc(t("measure.list.title", { n: S.items.length }))}</strong>
        </div>
        <ol class="measure-list">${listHtml}</ol>
      </section>

      <div class="ext-row measure-foot">
        <button type="button" class="ext-btn" data-mact="clear"${S.items.length ? "" : " disabled"}>${esc(t("measure.act.clear"))}</button>
        <button type="button" class="ext-btn primary" data-mact="download"${S.items.length ? "" : " disabled"}>${esc(t("measure.act.download"))}</button>
      </div>
    `;

    pnl.body.querySelectorAll("[data-mode]").forEach(btn => {
      btn.addEventListener("click", () => setMode(btn.dataset.mode));
    });
    const radInput = pnl.body.querySelector("#measureRadius");
    if (radInput) {
      radInput.addEventListener("input", () => {
        const v = parsePosNum(radInput.value);
        if (v !== null) {
          S.radiusM = v;
          renderMap();
          updateLiveBox();
        }
      });
    }
    pnl.body.querySelectorAll("[data-radius]").forEach(btn => {
      btn.addEventListener("click", () => {
        S.radiusM = Number(btn.dataset.radius);
        if (radInput) radInput.value = String(S.radiusM);
        pnl.body.querySelectorAll("[data-radius]").forEach(b => b.classList.toggle("is-active", Number(b.dataset.radius) === S.radiusM));
        renderMap();
        updateLiveBox();
      });
    });
    const popInput = pnl.body.querySelector("#measurePop");
    if (popInput) {
      popInput.addEventListener("input", () => {
        S.popText = popInput.value;
        updatePerCapitaOutput();
      });
    }
    pnl.body.querySelectorAll("[data-mact]").forEach(btn => {
      btn.addEventListener("click", () => {
        const act = btn.dataset.mact;
        if (act === "undo") undoCurrent();
        else if (act === "finish") finishCurrent();
        else if (act === "cancel") cancelCurrent();
        else if (act === "clear") clearAll();
        else if (act === "download") downloadGeoJSON();
      });
    });
    pnl.body.querySelectorAll("[data-select]").forEach(btn => {
      btn.addEventListener("click", () => {
        S.selectedId = btn.dataset.select;
        renderMap();
        renderPanel();
      });
    });
    pnl.body.querySelectorAll("[data-zoom]").forEach(btn => {
      btn.addEventListener("click", () => {
        const item = S.items.find(it => it.id === btn.dataset.zoom);
        if (!item) return;
        S.selectedId = item.id;
        X.fitGeoJSON({ type: "Feature", properties: {}, geometry: item.geometry }, 70);
        renderMap();
        renderPanel();
      });
    });
    pnl.body.querySelectorAll("[data-del]").forEach(btn => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.del;
        S.items = S.items.filter(it => it.id !== id);
        if (S.selectedId === id) S.selectedId = S.items.length ? S.items[S.items.length - 1].id : null;
        renderMap();
        renderPanel();
      });
    });
  }

  function clearAll() {
    S.items = [];
    S.selectedId = null;
    S.draft = [];
    renderMap();
    renderPanel();
  }

  function downloadGeoJSON() {
    if (!S.items.length) {
      X.toast(t("measure.export.empty"));
      return;
    }
    const pop = parsePosNum(S.popText);
    const features = S.items.map(it => {
      const props = {
        id: it.id,
        name: it.title,
        mode: it.mode,
        crs_display: "EPSG:4326",
        geodesic_sphere_radius_m: R
      };
      if (it.mode === "line") {
        props.length_m = Number(it.lengthM.toFixed(2));
        props.length_km = Number((it.lengthM / 1000).toFixed(4));
        props.segment_lengths_m = (it.segmentsM || []).map(d => Number(d.toFixed(2)));
        props.vertex_count = it.geometry.coordinates.length;
      } else {
        props.area_m2 = Number(it.areaM2.toFixed(2));
        props.area_ha = Number((it.areaM2 / 10000).toFixed(4));
        props.perimeter_m = Number(it.perimeterM.toFixed(2));
        if (it.mode === "circle") {
          props.radius_m = Number(it.radiusM.toFixed(2));
          props.center = it.center;
        }
        if (it.mode === "auto") {
          props.source_layer = it.sourceLayer;
          props.geometry_origin = it.geomOrigin;
          props.tile_clip_warning = true;
        }
        if (pop !== null && it.areaM2 > 0) {
          props.population = pop;
          props.area_m2_per_person = Number((it.areaM2 / pop).toFixed(2));
        }
      }
      return { type: "Feature", properties: props, geometry: it.geometry };
    });
    const fc = { type: "FeatureCollection", features };
    const dateTag = new Date().toISOString().slice(0, 10);
    X.download(`paretiz_measure_${dateTag}.geojson`, JSON.stringify(fc, null, 2), "application/geo+json");
  }

  /* ------------------------------------------------------------------ lifecycle */
  function openMeasure(args) {
    if (!pnl) {
      pnl = X.panel("measure", { titleKey: "measure.title", icon: "📏" });
      // Minimising the panel (ext-core only toggles a class) pauses an armed measure mode.
      new MutationObserver(() => { if (pnl.el.classList.contains("ext-min")) pauseMeasure(); }).observe(pnl.el, { attributes: true, attributeFilter: ["class"] });
    }
    pnl.show();
    S.paused = false;
    if (args && typeof args.mode === "string" && ["line", "polygon", "circle", "auto"].includes(args.mode)) {
      S.mode = args.mode;
    }
    X.whenMap(() => {
      bindMapListeners();
      if (S.mode) armDraw();
      renderMap();
    });
    renderPanel();
  }

  X.on("panel-open", id => { if (id === "measure") resumeMeasure(); else pauseMeasure(); });

  X.on("panel-close", id => {
    if (id !== "measure") return;
    stopOwnDraw(); // only clears the draw if measure started it
    S.paused = false;
    S.mode = null;
    S.draft = [];
    S.hover = null;
    removeMapVisuals();
  });

  X.on("lang", () => {
    if (pnl && !pnl.el.hidden) {
      renderMap();
      renderPanel();
    }
  });

  X.register({
    id: "measure",
    titleKey: "measure.title",
    subtitleKey: "measure.subtitle",
    icon: "📏",
    keywords: ["measure", "ölçüm", "çizim", "distance", "mesafe", "area", "alan", "circle", "çember", "tampon", "buffer"],
    open: openMeasure
  });
})();
