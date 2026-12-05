/* PARETİZ ext module: notes — Plan Notları ve Katılım (Plan Notes & Participation).
 *
 * Lightweight participatory GIS layer for planning workshops: georeferenced
 * notes (Point / LineString / Polygon), editable categories, status workflow,
 * one-level threaded replies, idempotent votes, GeoJSON/CSV exports, SHA-256
 * chain check, MapLibre clustering + category symbols, mahalle heat overlay,
 * and touch-friendly workshop mode.
 *
 * Backend: /api/v1/ext/notes/* (api/extensions/notes.py, engine/ext_notes.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = s => ext.esc(s == null ? "" : String(s));

  const API = "/api/v1/ext/notes";
  const PFX = "ext-notes-";
  const SRC_PTS = `${PFX}pts`;
  const SRC_GEOMS = `${PFX}geoms`;
  const SRC_HEAT = `${PFX}heat-src`;
  const AUTHOR_KEY = "paretiz_ext_notes_author_v1";
  const STATUSES = ["açık", "ele alındı", "kapandı"];
  // Default categories are stored in Turkish on the server; English mode shows their translation. User-made categories stay as typed.
  const CAT_EN = { "Öneri": "Suggestion", "Sorun": "Problem", "Soru": "Question", "Saha gözlemi": "Field observation", "Karar notu": "Decision note" };
  const catLabel = c => (ext.lang() === "en" && CAT_EN[c]) ? CAT_EN[c] : c;
  const SHAPES = ["circle", "triangle", "diamond", "square", "hexagon"];
  const SHAPE_GLYPHS = { circle: "●", triangle: "▲", diamond: "◆", square: "■", hexagon: "⬡" };
  const PALETTE = ["#1f9b8e", "#c7546a", "#5b7fb8", "#cf9836", "#9a6fb0", "#6aa84f", "#3c8dad", "#b07d48"];

  ext.strings({
    tr: {
      "notes.title": "Plan Notları ve Katılım",
      "notes.subtitle": "Haritada nokta, çizgi, çokgen plan notları, yanıtlar, oylar ve atölye modu",
      "notes.intro": "Katılımcı ve paydaş notları atölye görüşleridir; bilimsel analiz ya da optimizasyon sonucu değildir.",
      "notes.workshop": "Atölye modu",
      "notes.heat": "Mahalle yoğunluğu",
      "notes.heat_h3": "H3 yoğunluğu",
      "notes.heat_none": "Yoğunluk için eşleşen not yok.",
      "notes.heat_legend": "Mahalle not sayısı (maks. {max})",
      "notes.add_title": "Yeni plan notu ekle",
      "notes.add_cta": "Haritada not konumu seç",
      "notes.draw.point": "Nokta",
      "notes.draw.line": "Çizgi",
      "notes.draw.polygon": "Çokgen",
      "notes.draw.waiting": "Haritaya tıklayarak geometri çizin… (Esc iptal)",
      "notes.draw.ready_point": "Nokta seçildi ({lon}, {lat})",
      "notes.draw.ready_line": "Çizgi çizildi ({n} köşe)",
      "notes.draw.ready_polygon": "Çokgen çizildi ({n} köşe)",
      "notes.draw.redraw": "Yeniden çiz",
      "notes.draw.cancel": "Vazgeç",
      "notes.form.category": "Kategori",
      "notes.form.cat_edit": "Kategorileri düzenle",
      "notes.form.cat_add_ph": "Yeni kategori adı…",
      "notes.form.cat_add": "Ekle",
      "notes.form.cat_save": "Listeyi kaydet",
      "notes.form.cat_reset": "Varsayılana dön",
      "notes.form.text": "Not metni",
      "notes.form.text_ph": "Gözlem, öneri veya sorunuzu yazın…",
      "notes.form.author": "Yazan",
      "notes.form.author_ph": "Ad veya kurum etiketi",
      "notes.form.author_auth": "Oturum kullanıcısı: {user}",
      "notes.form.links": "İsteğe bağlı bağlantılar",
      "notes.form.candidate": "Aday kimliği",
      "notes.form.mahalle": "Mahalle",
      "notes.form.attach_portfolio": "Seçili portföye bağla ({run} · {sol})",
      "notes.form.save": "Notu kaydet",
      "notes.form.need_geom": "Önce haritada nokta, çizgi veya çokgen çizin.",
      "notes.form.need_text": "Not metni boş olamaz.",
      "notes.saved": "Plan notu kaydedildi.",
      "notes.filter.search": "Notlarda ara…",
      "notes.a11y.filters": "Süzgeçler",
      "notes.a11y.cat_delete": "{c} kategorisini sil",
      "notes.a11y.status": "Durum",
      "notes.filter.all_cats": "Tüm kategoriler",
      "notes.filter.all_status": "Tüm durumlar",
      "notes.filter.bbox": "Yalnız harita görünümü",
      "notes.count": "{shown} / {total} not",
      "notes.empty": "Kriterlere uyan plan notu yok.",
      "notes.status.açık": "Açık",
      "notes.status.ele alındı": "Ele alındı",
      "notes.status.kapandı": "Kapandı",
      "notes.vote": "Destekle",
      "notes.voted": "Desteklendi",
      "notes.focus": "Haritada göster",
      "notes.edit": "Düzenle",
      "notes.save_edit": "Kaydet",
      "notes.cancel_edit": "İptal",
      "notes.replies": "Yanıtlar ({n})",
      "notes.reply_ph": "Yanıt yazın…",
      "notes.reply_send": "Yanıtla",
      "notes.export_geojson": "GeoJSON indir",
      "notes.export_csv": "CSV indir",
      "notes.verify": "Zinciri doğrula",
      "notes.verified_ok": "Zincir doğrulandı · {n} olay",
      "notes.verified_bad": "Zincir bozuk ({reason})",
      "notes.prov": "Katılımcı görüşü · tez ya da optimizasyon sonucu değildir",
      "notes.err": "Hata: {msg}"
    },
    en: {
      "notes.title": "Plan Notes and Participation",
      "notes.subtitle": "Georeferenced point, line and polygon notes, replies, votes and workshop mode",
      "notes.intro": "Participant and stakeholder notes are workshop opinions, not scientific analysis or optimisation results.",
      "notes.workshop": "Workshop mode",
      "notes.heat": "Mahalle density",
      "notes.heat_h3": "H3 density",
      "notes.heat_none": "No notes match for density.",
      "notes.heat_legend": "Notes per mahalle (max {max})",
      "notes.add_title": "Add a plan note",
      "notes.add_cta": "Pick location on map",
      "notes.draw.point": "Point",
      "notes.draw.line": "Line",
      "notes.draw.polygon": "Polygon",
      "notes.draw.waiting": "Click on the map to draw geometry… (Esc to cancel)",
      "notes.draw.ready_point": "Point selected ({lon}, {lat})",
      "notes.draw.ready_line": "Line drawn ({n} vertices)",
      "notes.draw.ready_polygon": "Polygon drawn ({n} vertices)",
      "notes.draw.redraw": "Redraw",
      "notes.draw.cancel": "Cancel",
      "notes.form.category": "Category",
      "notes.form.cat_edit": "Edit categories",
      "notes.form.cat_add_ph": "New category name…",
      "notes.form.cat_add": "Add",
      "notes.form.cat_save": "Save list",
      "notes.form.cat_reset": "Reset defaults",
      "notes.form.text": "Note text",
      "notes.form.text_ph": "Write your observation, suggestion or question…",
      "notes.form.author": "Author",
      "notes.form.author_ph": "Name or organisation label",
      "notes.form.author_auth": "Signed-in user: {user}",
      "notes.form.links": "Optional links",
      "notes.form.candidate": "Candidate ID",
      "notes.form.mahalle": "Mahalle",
      "notes.form.attach_portfolio": "Link to selected portfolio ({run} · {sol})",
      "notes.form.save": "Save note",
      "notes.form.need_geom": "Draw a point, line or polygon on the map first.",
      "notes.form.need_text": "Note text cannot be empty.",
      "notes.saved": "Plan note saved.",
      "notes.filter.search": "Search notes…",
      "notes.a11y.filters": "Filters",
      "notes.a11y.cat_delete": "Delete category {c}",
      "notes.a11y.status": "Status",
      "notes.filter.all_cats": "All categories",
      "notes.filter.all_status": "All statuses",
      "notes.filter.bbox": "Map viewport only",
      "notes.count": "{shown} / {total} notes",
      "notes.empty": "No plan notes match the current filters.",
      "notes.status.açık": "Open",
      "notes.status.ele alındı": "In review",
      "notes.status.kapandı": "Closed",
      "notes.vote": "Support",
      "notes.voted": "Supported",
      "notes.focus": "Show on map",
      "notes.edit": "Edit",
      "notes.save_edit": "Save",
      "notes.cancel_edit": "Cancel",
      "notes.replies": "Replies ({n})",
      "notes.reply_ph": "Write a reply…",
      "notes.reply_send": "Reply",
      "notes.export_geojson": "Download GeoJSON",
      "notes.export_csv": "Download CSV",
      "notes.verify": "Verify chain",
      "notes.verified_ok": "Chain verified · {n} events",
      "notes.verified_bad": "Chain broken ({reason})",
      "notes.prov": "Participant opinions · not a thesis or optimisation result",
      "notes.err": "Error: {msg}"
    }
  });

  const S = {
    user: "yerel",
    authEnabled: false,
    categories: ["Öneri", "Sorun", "Soru", "Saha gözlemi", "Karar notu"],
    defaultCategories: ["Öneri", "Sorun", "Soru", "Saha gözlemi", "Karar notu"],
    draftCategories: null,
    catEditorOpen: false,
    notes: [],
    total: 0,
    verify: null,
    filters: { q: "", category: "", status: "", useBbox: false },
    draftMode: "point",
    draftGeom: null,
    drawing: false,
    drawToken: 0,
    form: { category: "Öneri", text: "", author: "", candidate_id: "", mahalle: "", attachPortfolio: true },
    activePortfolio: null,
    workshopMode: false,
    heatMode: null, // null | "mahalle"
    heatData: null,
    selectedNoteId: null,
    editingNoteId: null,
    editingText: "",
    replyDrafts: {},
    clusterMarkers: [],
    mapBound: false
  };

  let pnl = null;
  let root = null;
  let searchTimer = null;

  /* ---------------------------------------------------------------- helpers */
  function readAuthor() { try { return localStorage.getItem(AUTHOR_KEY) || ""; } catch (_) { return ""; } }
  function writeAuthor(v) { try { localStorage.setItem(AUTHOR_KEY, v); } catch (_) { /* ignore */ } }
  function effectiveAuthor() {
    if (S.authEnabled) return S.user || "yerel";
    return (S.form.author || "").trim() || S.user || "yerel";
  }
  function catStyle(cat) {
    const idx = S.categories.indexOf(cat);
    const i = idx >= 0 ? idx : Math.abs(hashStr(String(cat || "")));
    const color = PALETTE[i % PALETTE.length];
    const shape = SHAPES[i % SHAPES.length];
    return { color, shape, glyph: SHAPE_GLYPHS[shape] || "●", iconId: `${PFX}sym-${shape}-${color.slice(1)}` };
  }
  function hashStr(s) {
    let h = 0;
    for (let i = 0; i < s.length; i++) h = ((h << 5) - h + s.charCodeAt(i)) | 0;
    return h;
  }
  function fmtDate(iso) {
    if (!iso) return "";
    try { return new Date(iso).toLocaleString(P.locale ? P.locale() : undefined, { dateStyle: "short", timeStyle: "short" }); }
    catch (_) { return String(iso); }
  }
  function queryParams() {
    const p = new URLSearchParams();
    if (S.filters.category) p.set("category", S.filters.category);
    if (S.filters.status) p.set("status", S.filters.status);
    if (S.filters.q.trim()) p.set("q", S.filters.q.trim());
    if (S.filters.useBbox) {
      const m = ext.getMap();
      if (m) {
        const b = m.getBounds();
        p.set("bbox", `${b.getWest().toFixed(6)},${b.getSouth().toFixed(6)},${b.getEast().toFixed(6)},${b.getNorth().toFixed(6)}`);
      }
    }
    const qs = p.toString();
    return qs ? `?${qs}` : "";
  }
  function errToast(e) {
    if (e && e.name === "AbortError") return;
    ext.toast(t("notes.err", { msg: (e && e.message) || String(e) }));
  }

  /* ---------------------------------------------------------------- map icons, layers & clustering */
  function drawShapeIcon(m, iconId, shape, color) {
    if (m.hasImage(iconId)) return;
    const size = 28;
    const c = document.createElement("canvas");
    c.width = size;
    c.height = size;
    const ctx = c.getContext("2d");
    const cx = size / 2, cy = size / 2, r = 9;
    ctx.clearRect(0, 0, size, size);
    ctx.beginPath();
    if (shape === "circle") {
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
    } else if (shape === "triangle") {
      ctx.moveTo(cx, cy - r - 1);
      ctx.lineTo(cx + r + 1, cy + r - 1);
      ctx.lineTo(cx - r - 1, cy + r - 1);
      ctx.closePath();
    } else if (shape === "diamond") {
      ctx.moveTo(cx, cy - r - 1);
      ctx.lineTo(cx + r + 1, cy);
      ctx.lineTo(cx, cy + r + 1);
      ctx.lineTo(cx - r - 1, cy);
      ctx.closePath();
    } else if (shape === "square") {
      ctx.rect(cx - r + 1, cy - r + 1, (r - 1) * 2, (r - 1) * 2);
    } else {
      for (let k = 0; k < 6; k++) {
        const a = (Math.PI / 3) * k - Math.PI / 2;
        const x = cx + r * Math.cos(a), y = cy + r * Math.sin(a);
        if (k === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.closePath();
    }
    ctx.fillStyle = color;
    ctx.fill();
    ctx.lineWidth = 2.4;
    ctx.strokeStyle = "#ffffff";
    ctx.stroke();
    const img = ctx.getImageData(0, 0, size, size);
    m.addImage(iconId, { width: size, height: size, data: new Uint8Array(img.data.buffer) });
  }

  function clearClusterMarkers() {
    S.clusterMarkers.forEach(mk => { try { mk.remove(); } catch (_) { /* ignore */ } });
    S.clusterMarkers = [];
  }

  function syncClusterMarkers() {
    clearClusterMarkers();
    const m = ext.getMap();
    if (!m || !pnl || pnl.el.hidden || !m.getLayer(`${PFX}clusters`)) return;
    if (!window.maplibregl) return;
    const feats = m.queryRenderedFeatures({ layers: [`${PFX}clusters`] }) || [];
    const seen = new Set();
    feats.forEach(f => {
      const cid = f.properties && f.properties.cluster_id;
      if (cid == null || seen.has(cid)) return;
      seen.add(cid);
      const cnt = f.properties.point_count_abbreviated || f.properties.point_count || "";
      const coords = f.geometry && f.geometry.coordinates;
      if (!coords) return;
      const el = document.createElement("div");
      el.className = "nt-cluster-lbl";
      el.textContent = String(cnt);
      const mk = new window.maplibregl.Marker({ element: el, anchor: "center" }).setLngLat(coords).addTo(m);
      S.clusterMarkers.push(mk);
    });
  }

  function ensureMapLayers() {
    const m = ext.getMap();
    if (!m || !pnl || pnl.el.hidden) return;
    const beforeId = m.getLayer(`${PFX}poly-fill`) ? `${PFX}poly-fill` : undefined;

    if (S.heatMode && S.heatData && S.heatData.features) {
      ext.setGeoJSON(SRC_HEAT, S.heatData.features);
      const maxC = Math.max(1, Number(S.heatData.max_count) || 1);
      ext.addLayerOnce({
        id: `${PFX}heat-fill`,
        type: "fill",
        source: SRC_HEAT,
        paint: {
          "fill-color": [
            "case",
            ["==", ["coalesce", ["get", "count"], 0], 0], "rgba(0,0,0,0)",
            ["interpolate", ["linear"], ["get", "count"],
              1, "#fde0c2",
              Math.max(2, Math.ceil(maxC * 0.5)), "#f16913",
              Math.max(3, maxC), "#8c2d04"
            ]
          ],
          "fill-opacity": ["case", ["==", ["coalesce", ["get", "count"], 0], 0], 0, 0.48]
        }
      }, beforeId);
      ext.addLayerOnce({
        id: `${PFX}heat-line`,
        type: "line",
        source: SRC_HEAT,
        filter: [">", ["coalesce", ["get", "count"], 0], 0],
        paint: { "line-color": ext.isDark() ? "rgba(255,255,255,0.45)" : "rgba(90,30,10,0.45)", "line-width": 1.2 }
      }, beforeId);
    } else {
      if (m.getLayer(`${PFX}heat-fill`)) m.removeLayer(`${PFX}heat-fill`);
      if (m.getLayer(`${PFX}heat-line`)) m.removeLayer(`${PFX}heat-line`);
      if (m.getSource(SRC_HEAT)) m.removeSource(SRC_HEAT);
    }

    const geomFeatures = [];
    const ptFeatures = [];
    const iconSpecs = new Map();
    S.notes.forEach(n => {
      const st = catStyle(n.category);
      iconSpecs.set(st.iconId, st);
      const sel = n.id === S.selectedNoteId;
      if (n.geometry.type !== "Point") {
        geomFeatures.push({
          type: "Feature",
          id: n.id,
          geometry: n.geometry,
          properties: { note_id: n.id, color: st.color, selected: sel }
        });
      }
      ptFeatures.push({
        type: "Feature",
        geometry: { type: "Point", coordinates: [n.lon, n.lat] },
        properties: { note_id: n.id, category: n.category, color: st.color, icon: st.iconId, selected: sel }
      });
    });

    iconSpecs.forEach(st => drawShapeIcon(m, st.iconId, st.shape, st.color));

    ext.setGeoJSON(SRC_GEOMS, { type: "FeatureCollection", features: geomFeatures });
    ext.addLayerOnce({
      id: `${PFX}poly-fill`,
      type: "fill",
      source: SRC_GEOMS,
      filter: ["==", "$type", "Polygon"],
      paint: {
        "fill-color": ["coalesce", ["get", "color"], "#1f9b8e"],
        "fill-opacity": ["case", ["boolean", ["get", "selected"], false], 0.36, 0.2]
      }
    });
    ext.addLayerOnce({
      id: `${PFX}line`,
      type: "line",
      source: SRC_GEOMS,
      paint: {
        "line-color": ["coalesce", ["get", "color"], "#1f9b8e"],
        "line-width": ["case", ["boolean", ["get", "selected"], false], 4, 2.6]
      }
    });

    const ptsData = { type: "FeatureCollection", features: ptFeatures };
    const ptSrc = m.getSource(SRC_PTS);
    if (ptSrc) {
      ptSrc.setData(ptsData);
    } else {
      m.addSource(SRC_PTS, {
        type: "geojson",
        data: ptsData,
        cluster: true,
        clusterMaxZoom: 13,
        clusterRadius: 42
      });
    }
    ext.addLayerOnce({
      id: `${PFX}clusters`,
      type: "circle",
      source: SRC_PTS,
      filter: ["has", "point_count"],
      paint: {
        "circle-color": ["step", ["get", "point_count"], "#1f9b8e", 5, "#cf9836", 15, "#c7546a"],
        "circle-radius": ["step", ["get", "point_count"], 15, 5, 19, 15, 24],
        "circle-stroke-width": 2,
        "circle-stroke-color": "#ffffff"
      }
    });
    ext.addLayerOnce({
      id: `${PFX}unclustered`,
      type: "symbol",
      source: SRC_PTS,
      filter: ["!", ["has", "point_count"]],
      layout: {
        "icon-image": ["get", "icon"],
        "icon-size": ["case", ["boolean", ["get", "selected"], false], 1.25, 1.0],
        "icon-allow-overlap": true,
        "icon-ignore-placement": true
      }
    });

    bindMapEvents(m);
    requestAnimationFrame(syncClusterMarkers);
  }

  function onMapClick(e) {
    if (!pnl || pnl.el.hidden || S.drawing || ext.isDrawing()) return;
    const m = ext.getMap();
    if (!m) return;
    const layers = [`${PFX}clusters`, `${PFX}unclustered`, `${PFX}line`, `${PFX}poly-fill`].filter(id => m.getLayer(id));
    if (!layers.length) return;
    const hits = m.queryRenderedFeatures(e.point, { layers });
    if (!hits.length) return;
    const top = hits[0];
    if (top.layer.id === `${PFX}clusters`) {
      const cid = top.properties.cluster_id;
      const src = m.getSource(SRC_PTS);
      if (src && src.getClusterExpansionZoom) {
        src.getClusterExpansionZoom(cid, (err, zoom) => {
          if (!err && Number.isFinite(zoom)) m.easeTo({ center: top.geometry.coordinates, zoom });
        });
      }
      return;
    }
    const nid = top.properties && top.properties.note_id;
    if (nid) {
      S.selectedNoteId = nid;
      ensureMapLayers();
      renderList();
      const card = root && root.querySelector(`[data-note-id="${CSS.escape(nid)}"]`);
      if (card) card.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }

  function onMapIdleOrMove() {
    if (!pnl || pnl.el.hidden) return;
    syncClusterMarkers();
    if (S.filters.useBbox) scheduleListRefresh();
  }

  function onStyleData() {
    const m = ext.getMap();
    if (m && pnl && !pnl.el.hidden && !m.getSource(SRC_PTS)) ensureMapLayers();
  }

  function bindMapEvents(m) {
    if (S.mapBound) return;
    S.mapBound = true;
    m.on("click", onMapClick);
    m.on("moveend", onMapIdleOrMove);
    m.on("idle", syncClusterMarkers);
    m.on("styledata", onStyleData);
  }

  function unbindMapEvents() {
    const m = ext.getMap();
    if (m && S.mapBound) {
      m.off("click", onMapClick);
      m.off("moveend", onMapIdleOrMove);
      m.off("idle", syncClusterMarkers);
      m.off("styledata", onStyleData);
    }
    S.mapBound = false;
  }

  function cleanupMap() {
    S.drawToken += 1;
    S.drawing = false;
    ext.clearDraw();
    clearClusterMarkers();
    unbindMapEvents();
    ext.removeByPrefix(PFX);
  }

  /* ---------------------------------------------------------------- data calls */
  async function loadStatus() {
    try {
      const res = await ext.api(`${API}/status`);
      S.user = res.user || "yerel";
      S.authEnabled = !!res.auth_enabled;
      if (Array.isArray(res.categories) && res.categories.length) S.categories = res.categories;
      if (Array.isArray(res.default_categories)) S.defaultCategories = res.default_categories;
      if (!S.categories.includes(S.form.category)) S.form.category = S.categories[0];
      if (S.authEnabled) S.form.author = S.user;
      else if (!S.form.author) S.form.author = readAuthor() || "";
    } catch (e) { errToast(e); }
  }

  async function loadNotes() {
    try {
      const res = await ext.api(`${API}/notes${queryParams()}`);
      S.notes = res.notes || [];
      S.total = Number(res.total) || S.notes.length;
      S.verify = res.verify || null;
      if (Array.isArray(res.categories) && res.categories.length) S.categories = res.categories;
      if (S.heatMode) await refreshHeat(true);
      ext.whenMap(() => ensureMapLayers());
    } catch (e) { errToast(e); }
    renderList();
    renderStatusBar();
  }

  async function refreshHeat(silent) {
    if (!S.heatMode) { S.heatData = null; ensureMapLayers(); return; }
    try {
      const p = new URLSearchParams({ mode: S.heatMode });
      if (S.filters.category) p.set("category", S.filters.category);
      if (S.filters.status) p.set("status", S.filters.status);
      S.heatData = await ext.api(`${API}/heat?${p.toString()}`);
      if (!silent && !S.heatData.matched_notes) ext.toast(t("notes.heat_none"));
      ext.whenMap(() => ensureMapLayers());
    } catch (e) { errToast(e); }
    renderHeatLegend();
  }

  function scheduleListRefresh() {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadNotes, 240);
  }

  async function startDraw(mode) {
    S.draftMode = mode;
    const token = ++S.drawToken;
    S.drawing = true;
    renderComposer();
    try {
      const feat = await ext.draw(mode);
      if (token !== S.drawToken) return;
      S.drawing = false;
      S.draftGeom = feat.geometry;
      ext.clearDraw();
      renderComposer();
    } catch (err) {
      if (token !== S.drawToken) return;
      S.drawing = false;
      ext.clearDraw();
      if (err && err.message !== "cancelled") errToast(err);
      renderComposer();
    }
  }

  function cancelDraftDraw() {
    S.drawToken += 1;
    S.drawing = false;
    ext.clearDraw();
    renderComposer();
  }

  async function submitNote() {
    if (!S.draftGeom) { ext.toast(t("notes.form.need_geom")); return; }
    const text = (S.form.text || "").trim();
    if (!text) { ext.toast(t("notes.form.need_text")); return; }
    if (!S.authEnabled && S.form.author.trim()) writeAuthor(S.form.author.trim());
    const body = {
      geometry: S.draftGeom,
      category: S.form.category,
      text,
      author: S.authEnabled ? undefined : (S.form.author.trim() || undefined),
      candidate_id: S.workshopMode ? undefined : (S.form.candidate_id.trim() || undefined),
      mahalle: S.workshopMode ? undefined : (S.form.mahalle.trim() || undefined),
      portfolio: (!S.workshopMode && S.form.attachPortfolio && S.activePortfolio) ? S.activePortfolio : undefined
    };
    pnl.busy(true);
    try {
      await ext.api(`${API}/notes`, { method: "POST", body });
      S.draftGeom = null;
      S.form.text = "";
      ext.toast(t("notes.saved"));
      await loadNotes();
      renderComposer();
    } catch (e) { errToast(e); }
    finally { pnl.busy(false); }
  }

  async function saveCategoriesList(list) {
    try {
      const res = await ext.api(`${API}/categories`, {
        method: "PUT",
        body: { categories: list, author: effectiveAuthor() }
      });
      S.categories = res.categories || S.categories;
      if (!S.categories.includes(S.form.category)) S.form.category = S.categories[0];
      S.draftCategories = null;
      S.catEditorOpen = false;
      renderComposer();
      renderFilters();
      ext.whenMap(() => ensureMapLayers());
    } catch (e) { errToast(e); }
  }

  async function patchNote(noteId, patch) {
    try {
      await ext.api(`${API}/notes/${encodeURIComponent(noteId)}`, {
        method: "PATCH",
        body: { ...patch, author: effectiveAuthor() }
      });
      S.editingNoteId = null;
      S.editingText = "";
      await loadNotes();
    } catch (e) { errToast(e); }
  }

  async function sendReply(noteId) {
    const text = (S.replyDrafts[noteId] || "").trim();
    if (!text) return;
    try {
      await ext.api(`${API}/notes/${encodeURIComponent(noteId)}/reply`, {
        method: "POST",
        body: { text, author: effectiveAuthor() }
      });
      S.replyDrafts[noteId] = "";
      await loadNotes();
    } catch (e) { errToast(e); }
  }

  async function sendVote(noteId) {
    try {
      await ext.api(`${API}/notes/${encodeURIComponent(noteId)}/vote`, {
        method: "POST",
        body: { author: effectiveAuthor() }
      });
      await loadNotes();
    } catch (e) { errToast(e); }
  }

  async function runVerify() {
    try {
      S.verify = await ext.api(`${API}/verify`);
      renderStatusBar();
    } catch (e) { errToast(e); }
  }

  function focusNote(noteId) {
    const n = S.notes.find(x => x.id === noteId);
    if (!n) return;
    S.selectedNoteId = noteId;
    ensureMapLayers();
    renderList();
    ext.whenMap(m => {
      if (n.geometry.type === "Point") {
        m.easeTo({ center: n.geometry.coordinates, zoom: Math.max(m.getZoom(), 15), duration: 500 });
      } else {
        ext.fitGeoJSON(n.geometry, 80);
      }
    });
  }

  /* ---------------------------------------------------------------- rendering */
  function renderShell() {
    if (!pnl) return;
    pnl.body.innerHTML = `<div class="nt-root ${S.workshopMode ? "nt-workshop" : ""}">
      <p class="ext-note">${esc(t("notes.intro"))}</p>
      <div class="nt-toggles">
        <label class="nt-switch"><input type="checkbox" data-bind="workshop" ${S.workshopMode ? "checked" : ""}><span>${esc(t("notes.workshop"))}</span></label>
        <label class="nt-switch"><input type="checkbox" data-bind="heat" ${S.heatMode === "mahalle" ? "checked" : ""}><span>${esc(t("notes.heat"))}</span></label>
      </div>
      <div class="nt-heat-legend" hidden></div>
      <section class="nt-composer" aria-label="${esc(t("notes.add_title"))}"></section>
      <section class="nt-filters" aria-label="${esc(t("notes.a11y.filters"))}"></section>
      <div class="nt-toolbar">
        <span class="nt-count"></span>
        <div class="nt-exports">
          <a class="ext-btn nt-exp" data-exp="geojson" href="${API}/export.geojson" download>${esc(t("notes.export_geojson"))}</a>
          <a class="ext-btn nt-exp" data-exp="csv" href="${API}/export.csv" download>${esc(t("notes.export_csv"))}</a>
        </div>
      </div>
      <div class="nt-list" aria-live="polite"></div>
      <footer class="nt-foot">
        <span class="nt-verify"></span>
        <button type="button" class="ext-btn nt-vbtn" data-act="verify">${esc(t("notes.verify"))}</button>
      </footer>
      <p class="nt-prov">${esc(t("notes.prov"))}</p>
    </div>`;
    root = pnl.body.querySelector(".nt-root");
    renderHeatLegend();
    renderComposer();
    renderFilters();
    renderList();
    renderStatusBar();
  }

  function renderHeatLegend() {
    const el = root && root.querySelector(".nt-heat-legend");
    if (!el) return;
    if (!S.heatMode || !S.heatData) { el.hidden = true; el.innerHTML = ""; return; }
    el.hidden = false;
    el.innerHTML = `<span>${esc(t("notes.heat_legend", { max: S.heatData.max_count || 0 }))}</span>
      <span class="nt-ramp" aria-hidden="true"><i style="background:#fde0c2"></i><i style="background:#f16913"></i><i style="background:#8c2d04"></i></span>`;
  }

  function geomSummaryText() {
    if (!S.draftGeom) return "";
    if (S.draftGeom.type === "Point") {
      return t("notes.draw.ready_point", { lon: S.draftGeom.coordinates[0].toFixed(4), lat: S.draftGeom.coordinates[1].toFixed(4) });
    }
    if (S.draftGeom.type === "LineString") {
      return t("notes.draw.ready_line", { n: S.draftGeom.coordinates.length });
    }
    const ring = (S.draftGeom.coordinates && S.draftGeom.coordinates[0]) || [];
    return t("notes.draw.ready_polygon", { n: Math.max(0, ring.length - 1) });
  }

  function renderComposer() {
    const box = root && root.querySelector(".nt-composer");
    if (!box) return;
    const catOpts = S.categories.map(c => {
      const st = catStyle(c);
      return `<option value="${esc(c)}" ${S.form.category === c ? "selected" : ""}>${esc(st.glyph)} ${esc(catLabel(c))}</option>`;
    }).join("");

    const catEditorHtml = (!S.workshopMode && S.catEditorOpen) ? (() => {
      const items = (S.draftCategories || S.categories).map((c, i) => `
        <span class="nt-cat-pill"><span>${esc(catLabel(c))}</span>
          ${(S.draftCategories || S.categories).length > 1 ? `<button type="button" data-act="cat-del" data-idx="${i}" aria-label="${esc(t("notes.a11y.cat_delete", { c }))}">×</button>` : ""}
        </span>`).join("");
      return `<div class="nt-cat-editor">
        <div class="nt-cat-pills">${items}</div>
        <div class="ext-row">
          <input type="text" data-bind="cat-new" maxlength="60" placeholder="${esc(t("notes.form.cat_add_ph"))}">
          <button type="button" class="ext-btn" data-act="cat-add">${esc(t("notes.form.cat_add"))}</button>
        </div>
        <div class="ext-row">
          <button type="button" class="ext-btn primary" data-act="cat-save">${esc(t("notes.form.cat_save"))}</button>
          <button type="button" class="ext-btn" data-act="cat-reset">${esc(t("notes.form.cat_reset"))}</button>
        </div>
      </div>`;
    })() : "";

    const portHtml = (!S.workshopMode && S.activePortfolio && S.activePortfolio.solution_id) ? `
      <label class="nt-check">
        <input type="checkbox" data-bind="attach-port" ${S.form.attachPortfolio ? "checked" : ""}>
        <span>${esc(t("notes.form.attach_portfolio", { run: S.activePortfolio.run_id || "", sol: S.activePortfolio.solution_id }))}</span>
      </label>` : "";

    const linksHtml = S.workshopMode ? "" : `
      <details class="nt-links" ${(S.form.candidate_id || S.form.mahalle || S.activePortfolio) ? "open" : ""}>
        <summary>${esc(t("notes.form.links"))}</summary>
        <div class="nt-links-grid">
          <label class="ext-field">${esc(t("notes.form.candidate"))}<input type="text" data-bind="cand" maxlength="64" value="${esc(S.form.candidate_id)}"></label>
          <label class="ext-field">${esc(t("notes.form.mahalle"))}<input type="text" data-bind="mahalle" maxlength="120" value="${esc(S.form.mahalle)}"></label>
        </div>
        ${portHtml}
      </details>`;

    box.innerHTML = `
      <div class="nt-comp-head">
        <strong>${esc(t("notes.add_title"))}</strong>
        ${S.workshopMode ? `<button type="button" class="ext-btn primary nt-big-cta" data-act="draw-quick">${esc(t("notes.add_cta"))}</button>` : ""}
      </div>
      <div class="nt-draw-modes" role="group" aria-label="${esc(t("notes.add_title"))}">
        ${["point", "line", "polygon"].map(m => `<button type="button" class="ext-btn nt-draw-btn ${S.drawing && S.draftMode === m ? "active" : ""}" data-act="draw" data-mode="${m}" aria-pressed="${S.draftMode === m && (S.drawing || !!S.draftGeom)}">${esc(t(`notes.draw.${m}`))}</button>`).join("")}
      </div>
      ${S.drawing ? `<div class="nt-draw-status"><span>${esc(t("notes.draw.waiting"))}</span><button type="button" class="ext-btn" data-act="draw-cancel">${esc(t("notes.draw.cancel"))}</button></div>` : ""}
      ${!S.drawing && S.draftGeom ? `<div class="nt-draw-status ok"><span>${esc(geomSummaryText())}</span><button type="button" class="ext-btn" data-act="draw-clear">${esc(t("notes.draw.cancel"))}</button></div>` : ""}
      <div class="nt-form-grid">
        <label class="ext-field">${esc(t("notes.form.category"))}
          <div class="nt-cat-row">
            <select data-bind="cat">${catOpts}</select>
            ${S.workshopMode ? "" : `<button type="button" class="ext-btn nt-cat-btn" data-act="cat-toggle" title="${esc(t("notes.form.cat_edit"))}">✎</button>`}
          </div>
        </label>
        <label class="ext-field">${esc(t("notes.form.author"))}
          ${S.authEnabled
            ? `<input type="text" value="${esc(S.user)}" readonly aria-label="${esc(t("notes.form.author_auth", { user: S.user }))}">`
            : `<input type="text" data-bind="author" maxlength="80" value="${esc(S.form.author)}" placeholder="${esc(t("notes.form.author_ph"))}">`}
        </label>
      </div>
      ${catEditorHtml}
      <label class="ext-field">${esc(t("notes.form.text"))}
        <textarea data-bind="text" maxlength="2000" rows="${S.workshopMode ? 3 : 2}" placeholder="${esc(t("notes.form.text_ph"))}">${esc(S.form.text)}</textarea>
        <small class="nt-char">${S.form.text.length} / 2000</small>
      </label>
      ${linksHtml}
      <button type="button" class="ext-btn primary nt-save-btn" data-act="save">${esc(t("notes.form.save"))}</button>`;
  }

  function renderFilters() {
    const box = root && root.querySelector(".nt-filters");
    if (!box) return;
    box.innerHTML = `
      <input type="search" data-bind="q" value="${esc(S.filters.q)}" placeholder="${esc(t("notes.filter.search"))}" aria-label="${esc(t("notes.filter.search"))}">
      <div class="nt-filter-row">
        <select data-bind="fcat" aria-label="${esc(t("notes.form.category"))}">
          <option value="">${esc(t("notes.filter.all_cats"))}</option>
          ${S.categories.map(c => `<option value="${esc(c)}" ${S.filters.category === c ? "selected" : ""}>${esc(catLabel(c))}</option>`).join("")}
        </select>
        <select data-bind="fst" aria-label="${esc(t("notes.a11y.status"))}">
          <option value="">${esc(t("notes.filter.all_status"))}</option>
          ${STATUSES.map(st => `<option value="${esc(st)}" ${S.filters.status === st ? "selected" : ""}>${esc(t(`notes.status.${st}`))}</option>`).join("")}
        </select>
      </div>
      <label class="nt-check"><input type="checkbox" data-bind="fbbox" ${S.filters.useBbox ? "checked" : ""}><span>${esc(t("notes.filter.bbox"))}</span></label>`;
  }

  function renderStatusBar() {
    if (!root) return;
    const cnt = root.querySelector(".nt-count");
    if (cnt) cnt.textContent = t("notes.count", { shown: S.notes.length, total: S.total });
    const qs = queryParams();
    const gj = root.querySelector('[data-exp="geojson"]');
    const csv = root.querySelector('[data-exp="csv"]');
    if (gj) gj.href = `${API}/export.geojson${qs}`;
    if (csv) csv.href = `${API}/export.csv${qs}`;
    const vEl = root.querySelector(".nt-verify");
    if (vEl && S.verify) {
      vEl.className = `nt-verify ${S.verify.verified ? "ok" : "bad"}`;
      vEl.textContent = S.verify.verified
        ? t("notes.verified_ok", { n: S.verify.n_events || 0 })
        : t("notes.verified_bad", { reason: S.verify.reason || "?" });
    }
  }

  function renderList() {
    const box = root && root.querySelector(".nt-list");
    if (!box) return;
    renderStatusBar();
    if (!S.notes.length) {
      box.innerHTML = `<p class="nt-empty">${esc(t("notes.empty"))}</p>`;
      return;
    }
    const me = effectiveAuthor();
    box.innerHTML = S.notes.map(n => {
      const st = catStyle(n.category);
      const isSel = n.id === S.selectedNoteId;
      const isOwner = S.authEnabled ? (n.auth_user === S.user || n.author === S.user) : (n.author === me);
      const voted = Array.isArray(n.voters) && n.voters.includes(me);
      const isEditing = S.editingNoteId === n.id;

      const links = [
        n.mahalle ? `<span class="nt-tag">📍 ${esc(n.mahalle)}</span>` : "",
        n.candidate_id ? `<span class="nt-tag">◆ ${esc(n.candidate_id)}</span>` : "",
        n.portfolio && n.portfolio.solution_id ? `<span class="nt-tag">⬡ ${esc(n.portfolio.solution_id)}</span>` : ""
      ].filter(Boolean).join("");

      const statusChips = STATUSES.map(s => `
        <button type="button" class="nt-chip ${n.status === s ? "is-on" : ""}" data-act="status" data-nid="${esc(n.id)}" data-st="${esc(s)}" ${isOwner ? "" : "disabled"}>${esc(t(`notes.status.${s}`))}</button>`).join("");

      const bodyHtml = isEditing
        ? `<div class="nt-editbox">
            <textarea data-bind="edit-text" maxlength="2000" rows="3">${esc(S.editingText)}</textarea>
            <div class="ext-row">
              <button type="button" class="ext-btn primary" data-act="edit-save" data-nid="${esc(n.id)}">${esc(t("notes.save_edit"))}</button>
              <button type="button" class="ext-btn" data-act="edit-cancel">${esc(t("notes.cancel_edit"))}</button>
            </div>
          </div>`
        : `<p class="nt-text">${esc(n.text)}</p>`;

      const repliesHtml = (n.replies || []).map(r => `
        <li class="nt-reply">
          <div class="nt-reply-meta"><strong>${esc(r.author)}</strong><small>${esc(fmtDate(r.created_at))}</small></div>
          <p>${esc(r.text)}</p>
        </li>`).join("");

      return `<article class="nt-card ${isSel ? "is-sel" : ""}" data-note-id="${esc(n.id)}">
        <header class="nt-card-head">
          <span class="nt-cat-badge" style="--cat-c:${esc(st.color)}"><i>${esc(st.glyph)}</i> ${esc(catLabel(n.category))}</span>
          <span class="nt-geom-tag">${esc(n.geometry.type)}</span>
          <div class="nt-status-row">${statusChips}</div>
        </header>
        ${bodyHtml}
        ${links ? `<div class="nt-tags">${links}</div>` : ""}
        <div class="nt-meta">
          <span><strong>${esc(n.author)}</strong> · <small>${esc(fmtDate(n.created_at))}</small></span>
          <div class="nt-card-acts">
            <button type="button" class="ext-btn nt-vote ${voted ? "is-voted" : ""}" data-act="vote" data-nid="${esc(n.id)}" aria-pressed="${voted}">${esc(voted ? t("notes.voted") : t("notes.vote"))} · ${esc(n.votes)}</button>
            <button type="button" class="ext-btn" data-act="focus" data-nid="${esc(n.id)}">${esc(t("notes.focus"))}</button>
            ${isOwner && !isEditing ? `<button type="button" class="ext-btn" data-act="edit" data-nid="${esc(n.id)}">${esc(t("notes.edit"))}</button>` : ""}
          </div>
        </div>
        <details class="nt-replies" ${n.reply_count ? "open" : ""}>
          <summary>${esc(t("notes.replies", { n: n.reply_count || 0 }))}</summary>
          ${repliesHtml ? `<ul class="nt-reply-list">${repliesHtml}</ul>` : ""}
          <div class="nt-reply-form">
            <input type="text" data-bind="reply" data-nid="${esc(n.id)}" maxlength="2000" value="${esc(S.replyDrafts[n.id] || "")}" placeholder="${esc(t("notes.reply_ph"))}">
            <button type="button" class="ext-btn" data-act="reply" data-nid="${esc(n.id)}">${esc(t("notes.reply_send"))}</button>
          </div>
        </details>
      </article>`;
    }).join("");
  }

  /* ---------------------------------------------------------------- DOM events */
  function attachHandlers() {
    if (!pnl || pnl.body._ntBound) return;
    pnl.body._ntBound = true;

    pnl.body.addEventListener("input", ev => {
      const el = ev.target;
      const b = el.dataset.bind;
      if (!b) return;
      if (b === "text") {
        S.form.text = el.value;
        const cc = root && root.querySelector(".nt-char");
        if (cc) cc.textContent = `${S.form.text.length} / 2000`;
      } else if (b === "author") {
        S.form.author = el.value;
      } else if (b === "cand") {
        S.form.candidate_id = el.value;
      } else if (b === "mahalle") {
        S.form.mahalle = el.value;
      } else if (b === "edit-text") {
        S.editingText = el.value;
      } else if (b === "reply") {
        S.replyDrafts[el.dataset.nid] = el.value;
      } else if (b === "q") {
        S.filters.q = el.value;
        scheduleListRefresh();
      }
    });

    pnl.body.addEventListener("change", ev => {
      const el = ev.target;
      const b = el.dataset.bind;
      if (!b) return;
      if (b === "workshop") {
        S.workshopMode = !!el.checked;
        renderShell();
      } else if (b === "heat") {
        S.heatMode = el.checked ? "mahalle" : null;
        refreshHeat(false);
      } else if (b === "cat") {
        S.form.category = el.value;
      } else if (b === "attach-port") {
        S.form.attachPortfolio = !!el.checked;
      } else if (b === "fcat") {
        S.filters.category = el.value;
        loadNotes();
      } else if (b === "fst") {
        S.filters.status = el.value;
        loadNotes();
      } else if (b === "fbbox") {
        S.filters.useBbox = !!el.checked;
        loadNotes();
      }
    });

    pnl.body.addEventListener("click", ev => {
      const btn = ev.target.closest("[data-act]");
      if (!btn) return;
      const act = btn.dataset.act;
      if (act === "draw") {
        startDraw(btn.dataset.mode || "point");
      } else if (act === "draw-quick") {
        startDraw(S.draftMode || "point");
      } else if (act === "draw-cancel") {
        cancelDraftDraw();
      } else if (act === "draw-clear") {
        S.draftGeom = null;
        renderComposer();
      } else if (act === "save") {
        submitNote();
      } else if (act === "cat-toggle") {
        S.catEditorOpen = !S.catEditorOpen;
        S.draftCategories = S.catEditorOpen ? [...S.categories] : null;
        renderComposer();
      } else if (act === "cat-del") {
        const idx = Number(btn.dataset.idx);
        if (S.draftCategories && S.draftCategories.length > 1) {
          S.draftCategories.splice(idx, 1);
          renderComposer();
        }
      } else if (act === "cat-add") {
        const inp = root && root.querySelector('[data-bind="cat-new"]');
        const val = inp ? inp.value.trim() : "";
        if (val && S.draftCategories && !S.draftCategories.includes(val)) {
          S.draftCategories.push(val);
          renderComposer();
        }
      } else if (act === "cat-save") {
        if (S.draftCategories && S.draftCategories.length) saveCategoriesList(S.draftCategories);
      } else if (act === "cat-reset") {
        saveCategoriesList([...S.defaultCategories]);
      } else if (act === "status") {
        patchNote(btn.dataset.nid, { status: btn.dataset.st });
      } else if (act === "vote") {
        sendVote(btn.dataset.nid);
      } else if (act === "focus") {
        focusNote(btn.dataset.nid);
      } else if (act === "edit") {
        const n = S.notes.find(x => x.id === btn.dataset.nid);
        if (n) { S.editingNoteId = n.id; S.editingText = n.text; renderList(); }
      } else if (act === "edit-save") {
        patchNote(btn.dataset.nid, { text: S.editingText });
      } else if (act === "edit-cancel") {
        S.editingNoteId = null; S.editingText = ""; renderList();
      } else if (act === "reply") {
        sendReply(btn.dataset.nid);
      } else if (act === "verify") {
        runVerify();
      }
    });
  }

  /* ---------------------------------------------------------------- lifecycle & bus */
  ext.on("portfolio", detail => {
    if (detail && detail.solution_id) {
      S.activePortfolio = { run_id: detail.run_id || null, solution_id: detail.solution_id };
    } else {
      S.activePortfolio = null;
    }
    if (pnl && !pnl.el.hidden) renderComposer();
  });

  ext.on("select", detail => {
    if (!detail || !detail.properties) return;
    const p = detail.properties;
    const cid = p.candidate_id || p.id;
    const mah = p.mahalle || p.mahalle_key || p.unit_id;
    if (cid && !S.form.candidate_id) S.form.candidate_id = String(cid);
    if (mah && !S.form.mahalle) S.form.mahalle = String(mah);
    if (pnl && !pnl.el.hidden) renderComposer();
  });

  ext.on("panel-close", id => {
    if (id === "notes") cleanupMap();
  });

  ext.on("lang", () => {
    if (pnl && !pnl.el.hidden) renderShell();
  });

  ext.on("theme", () => {
    if (pnl && !pnl.el.hidden && S.heatMode) ext.whenMap(() => ensureMapLayers());
  });

  async function open() {
    pnl = ext.panel("notes", { titleKey: "notes.title", icon: "📌" });
    pnl.el.classList.add("nt-panel");
    pnl.setProvenance({ status: "exploratory", assumptions: [t("notes.intro")] });
    pnl.show();
    attachHandlers();
    renderShell();
    await loadStatus();
    renderShell();
    await loadNotes();
  }

  ext.register({
    id: "notes",
    titleKey: "notes.title",
    subtitleKey: "notes.subtitle",
    icon: "📌",
    keywords: ["not", "katılım", "atölye", "yorum", "notes", "participation", "workshop"],
    open
  });
})();
