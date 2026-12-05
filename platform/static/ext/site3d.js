/* PARETİZ ext module: site3d — 3B Alan Görünümü (3D Site View).
 *
 * A three.js scene around one model candidate or one existing park: buildings
 * extruded by b_height (coloured by height class), the target footprint (a
 * translucent volume for "create", an outline otherwise), existing parks, road
 * centrelines, and a directional sun placed by the NOAA/Meeus azimuth and
 * elevation of the chosen date and time, casting soft shadow-map shadows on the
 * ground. Data: /api/v1/ext/site3d/scene (local metres, EPSG:5253 minus the
 * target centroid). The shaded-share readout comes from /api/v1/ext/shade/analyze.
 * Everything is exploratory; missing values stay "Veri yok". Uses the vendored
 * UMD build static/vendor/three-0.160.0/three.min.js (global THREE); the orbit,
 * pan and zoom controls are implemented here. Closing the panel disposes every
 * geometry, material, the shadow map and the renderer.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const ID = "site3d";
  const API = "/api/v1/ext/site3d";
  const SHADE_API = "/api/v1/ext/shade/analyze";
  const DATES = [["jun21", 6, 21], ["mar21", 3, 21], ["dec21", 12, 21], ["jul25", 7, 25]];
  const T_FROM = 6, T_TO = 20, T_STEP_MIN = 30;
  const RADII = [100, 150, 250, 350, 500];
  const H_BREAKS = [6, 12, 20, 35];
  const H_COLORS = ["#efe6d6", "#d8c8ad", "#b9a587", "#8e7f6c", "#5e564c"];
  const MISSING_COLOR = "#a9a9a9";
  const KIND_COLORS = { create: "#1f9b8e", upgrade: "#c96e52", protect: "#5b7fb8", park: "#3f8f3a" };
  const ASSUMED_H = 3;

  ext.strings({
    tr: {
      "site3d.title": "3B Alan Görünümü",
      "site3d.subtitle": "Aday ya da park çevresinde bina, gölge ve güneş",
      "site3d.id": "Aday ya da park kimliği",
      "site3d.id_ph": "CRE00297 ya da OS…",
      "site3d.show": "Göster",
      "site3d.use_sel": "Haritadaki seçimi kullan",
      "site3d.no_sel": "Haritada bir aday ya da park seçili değil.",
      "site3d.bad_id": "Kimlik tanınmadı. Aday (CRE, UPG, PRO) ya da park (OS) kimliği girin.",
      "site3d.radius": "Yarıçap",
      "site3d.date": "Tarih",
      "site3d.d.jun21": "21 Haziran",
      "site3d.d.mar21": "21 Mart",
      "site3d.d.dec21": "21 Aralık",
      "site3d.d.jul25": "25 Temmuz",
      "site3d.time": "Saat",
      "site3d.assume": "Yüksekliği eksik binaları 3 m varsay",
      "site3d.assume_note": "{n} binanın yüksekliği yok; varsayım kapalıyken yalnız taban izi çizilir.",
      "site3d.no_missing": "Çevredeki bütün binaların yüksekliği var.",
      "site3d.snapshot": "PNG al",
      "site3d.reset_view": "Görünümü sıfırla",
      "site3d.portfolio": "Portföy",
      "site3d.prev": "Önceki",
      "site3d.next": "Sonraki",
      "site3d.pf_pos": "{i} / {n} · {sid}",
      "site3d.empty": "Bir aday ya da park kimliği girin, haritadaki seçimi kullanın ya da Karar Odası'ndan bir portföy gönderin.",
      "site3d.loading": "Sahne hazırlanıyor…",
      "site3d.too_many": "Çevrede çok bina var. Yarıçapı küçültebilir ya da en yakın binalarla sınırlayabilirsiniz.",
      "site3d.truncate": "En yakın 6.000 binayı göster",
      "site3d.truncated": "Yalnız en yakın {n} bina parçası çiziliyor.",
      "site3d.no_webgl": "Bu tarayıcıda WebGL açılamadı; 3B görünüm çizilemiyor.",
      "site3d.sun": "Güneş",
      "site3d.sun_val": "Yön {az}° · yükseklik {el}°",
      "site3d.sun_low": "Güneş alçakta ya da ufkun altında; gölge çizilmez.",
      "site3d.shade": "Gölge payı ({time})",
      "site3d.shade_wait": "hesaplanıyor…",
      "site3d.shade_note": "Gölge payı Gölge ve Güneş aracının tam saatlik hesabından okunur; buçuklu saatlerde bir önceki tam saat gösterilir.",
      "site3d.counts": "{b} bina · {p} park · {r} yol parçası",
      "site3d.heights": "Bina yüksekliği",
      "site3d.h_missing": "yükseklik yok (3 m varsayım)",
      "site3d.kind.create": "Yeni park adayı",
      "site3d.kind.upgrade": "İyileştirme adayı",
      "site3d.kind.protect": "Koruma adayı",
      "site3d.kind.park": "Mevcut park",
      "site3d.area": "{a} m²",
      "site3d.scale": "{m} m",
      "site3d.north": "K",
      "site3d.help": "Sürükleyin: döndür · Sağ tık ya da Shift ile sürükleyin: kaydır · Tekerlek ya da +/−: yakınlaş · Ok tuşları: döndür · Esc: kapat",
      "site3d.viewport": "3B sahne. Ok tuşlarıyla döndürün, artı ve eksiyle yakınlaşın.",
      "site3d.caption": "{id} · {date} {time} · keşifsel görünüm",
      "site3d.open_btn": "3B görünüm"
    },
    en: {
      "site3d.title": "3D Site View",
      "site3d.subtitle": "Buildings, shadow and sun around a candidate or park",
      "site3d.id": "Candidate or park id",
      "site3d.id_ph": "CRE00297 or OS…",
      "site3d.show": "Show",
      "site3d.use_sel": "Use the map selection",
      "site3d.no_sel": "No candidate or park is selected on the map.",
      "site3d.bad_id": "Id not recognised. Enter a candidate (CRE, UPG, PRO) or park (OS) id.",
      "site3d.radius": "Radius",
      "site3d.date": "Date",
      "site3d.d.jun21": "21 June",
      "site3d.d.mar21": "21 March",
      "site3d.d.dec21": "21 December",
      "site3d.d.jul25": "25 July",
      "site3d.time": "Time",
      "site3d.assume": "Assume 3 m for buildings without height",
      "site3d.assume_note": "{n} buildings have no height; with the assumption off only their footprint is drawn.",
      "site3d.no_missing": "Every building nearby has a height.",
      "site3d.snapshot": "Save PNG",
      "site3d.reset_view": "Reset view",
      "site3d.portfolio": "Portfolio",
      "site3d.prev": "Previous",
      "site3d.next": "Next",
      "site3d.pf_pos": "{i} / {n} · {sid}",
      "site3d.empty": "Enter a candidate or park id, use the map selection, or send a portfolio from the Decision Room.",
      "site3d.loading": "Preparing the scene…",
      "site3d.too_many": "There are too many buildings nearby. Reduce the radius or limit the view to the nearest buildings.",
      "site3d.truncate": "Show the nearest 6,000 buildings",
      "site3d.truncated": "Only the nearest {n} building parts are drawn.",
      "site3d.no_webgl": "WebGL could not start in this browser; the 3D view cannot be drawn.",
      "site3d.sun": "Sun",
      "site3d.sun_val": "Azimuth {az}° · elevation {el}°",
      "site3d.sun_low": "The sun is low or below the horizon; no shadow is drawn.",
      "site3d.shade": "Shaded share ({time})",
      "site3d.shade_wait": "computing…",
      "site3d.shade_note": "The shaded share is read from the Shade and Sun tool's hourly computation; at half hours the previous full hour is shown.",
      "site3d.counts": "{b} buildings · {p} parks · {r} road segments",
      "site3d.heights": "Building height",
      "site3d.h_missing": "no height (3 m assumption)",
      "site3d.kind.create": "New park candidate",
      "site3d.kind.upgrade": "Upgrade candidate",
      "site3d.kind.protect": "Protection candidate",
      "site3d.kind.park": "Existing park",
      "site3d.area": "{a} m²",
      "site3d.scale": "{m} m",
      "site3d.north": "N",
      "site3d.help": "Drag: orbit · Right-drag or Shift-drag: pan · Wheel or +/−: zoom · Arrow keys: orbit · Esc: close",
      "site3d.viewport": "3D scene. Use the arrow keys to orbit, plus and minus to zoom.",
      "site3d.caption": "{id} · {date} {time} · exploratory view",
      "site3d.open_btn": "3D view"
    }
  });

  const S = {
    target: null, radius: 250, dateKey: "jun21", tIdx: 14, assume: false, truncate: false,
    data: null, sun: null, error: null, tooMany: false, loading: false, req: 0, loadAbort: null,
    shade: { key: null, rows: null, busy: false, abort: null },
    portfolio: null, pIdx: 0, lastSel: null, lastDispose: null, buildMs: null
  };
  let panelApi = null, root = null, V = null;

  /* ---------- helpers ---------- */
  const nTimes = () => (T_TO - T_FROM) * 60 / T_STEP_MIN + 1;
  const timeOf = i => { const m = T_FROM * 60 + i * T_STEP_MIN; return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`; };
  const isoDate = key => { const d = DATES.find(x => x[0] === key) || DATES[0]; return `${new Date().getFullYear()}-${String(d[1]).padStart(2, "0")}-${String(d[2]).padStart(2, "0")}`; };
  function idTarget(raw) {
    const id = String(raw || "").trim().toUpperCase();
    if (/^OS\d+$/.test(id)) return { type: "park", id };
    if (/^(CRE|UPG|PRO|CRN)\d+$/.test(id)) return { type: "candidate", id };
    return null;
  }
  function targetFromSelect(detail) {
    const p = (detail && detail.properties) || {};
    if (p.os_id) return idTarget(p.os_id) || { type: "park", id: String(p.os_id) };
    return idTarget(p.candidate_id || p.id);
  }
  const cssVar = (n, fb) => (getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb);
  function heightColor(h) { let k = 0; while (k < H_BREAKS.length && h >= H_BREAKS[k]) k++; return H_COLORS[k]; }
  const fmtNum = (v, d = 0) => (v === null || v === undefined || !Number.isFinite(+v)) ? t("ext.no_data") : (+v).toLocaleString(P.locale ? P.locale() : undefined, { maximumFractionDigits: d });

  /* ---------- three.js viewer ---------- */
  function createViewer(host) {
    const THREE = window.THREE;
    if (!THREE) throw new Error("THREE");
    const canvas = document.createElement("canvas");
    canvas.className = "s3-canvas";
    let renderer;
    try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false, preserveDrawingBuffer: false }); }
    catch (e) { throw new Error("webgl"); }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    host.appendChild(canvas);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, 1, 1, 8000);
    const hemi = new THREE.HemisphereLight(0xffffff, 0x8a8070, 0.75);
    scene.add(hemi);
    const sun = new THREE.DirectionalLight(0xfff4e0, 2.6);
    sun.castShadow = true;
    const maxTex = renderer.capabilities.maxTextureSize || 4096;
    sun.shadow.mapSize.set(Math.min(4096, maxTex), Math.min(4096, maxTex));
    sun.shadow.bias = -0.0004;
    sun.shadow.normalBias = 0.35;
    sun.shadow.radius = 3;
    scene.add(sun); scene.add(sun.target);
    const content = new THREE.Group(); scene.add(content);
    const orbit = { theta: -0.45, phi: 0.95, dist: 700, target: new THREE.Vector3(0, 0, 0), home: null };
    const v = { THREE, renderer, scene, camera, hemi, sun, content, orbit, host, canvas, raf: 0, half: 400, listeners: [], ro: null, onFrame: null, missingGroup: null };

    v.applyCamera = () => {
      const o = orbit;
      o.phi = Math.max(0.08, Math.min(1.48, o.phi));
      o.dist = Math.max(40, Math.min(v.half * 6, o.dist));
      const sp = Math.sin(o.phi);
      camera.position.set(o.target.x + o.dist * sp * Math.sin(o.theta), o.target.y + o.dist * Math.cos(o.phi), o.target.z + o.dist * sp * Math.cos(o.theta));
      camera.lookAt(o.target);
      camera.near = Math.max(1, o.dist / 200); camera.far = o.dist + v.half * 8; camera.updateProjectionMatrix();
    };
    v.render = () => { v.raf = 0; v.applyCamera(); renderer.render(scene, camera); if (v.onFrame) v.onFrame(v); };
    v.request = () => { if (!v.raf) v.raf = requestAnimationFrame(v.render); };
    v.resize = () => {
      const w = Math.max(1, host.clientWidth), h = Math.max(1, host.clientHeight);
      renderer.setSize(w, h, false); camera.aspect = w / h; v.request();
    };
    v.ro = new ResizeObserver(() => v.resize()); v.ro.observe(host);

    v.setSun = (az, el) => {
      const lit = Number.isFinite(az) && Number.isFinite(el) && el >= 3;
      if (!lit) { sun.intensity = 0; sun.castShadow = false; hemi.intensity = 1.1; v.request(); return; }
      const a = az * Math.PI / 180, e = el * Math.PI / 180, D = v.half * 3;
      sun.position.set(Math.sin(a) * Math.cos(e) * D, Math.sin(e) * D, -Math.cos(a) * Math.cos(e) * D);
      sun.target.position.set(0, 0, 0);
      sun.intensity = 1.6 + 1.8 * Math.min(1, Math.sin(e) * 1.6);
      hemi.intensity = 0.6 + 0.2 * Math.sin(e);
      sun.castShadow = true;
      const c = sun.shadow.camera, r = v.half * 1.05;
      c.left = -r; c.right = r; c.top = r; c.bottom = -r; c.near = 1; c.far = D * 2.2; c.updateProjectionMatrix();
      v.request();
    };
    v.theme = () => {
      const dark = ext.isDark();
      scene.background = new THREE.Color(dark ? "#1b1916" : "#eef1f2");
      hemi.color.set(dark ? "#c9d3e0" : "#ffffff"); hemi.groundColor.set(dark ? "#3a342d" : "#8a8070");
      content.traverse(o => { if (o.userData.themeColor) o.material.color.set(o.userData.themeColor(dark)); });
      v.request();
    };
    /* controls: orbit / pan / zoom, mouse, touch and keyboard */
    const pts = new Map(); let mode = null, last = null, pinch = 0;
    const listen = (el, ev, fn, opt) => { el.addEventListener(ev, fn, opt); v.listeners.push([el, ev, fn, opt]); };
    const pan = (dx, dy) => {
      const k = orbit.dist * 2 * Math.tan(camera.fov * Math.PI / 360) / Math.max(1, host.clientHeight);
      const ct = Math.cos(orbit.theta), st = Math.sin(orbit.theta);
      orbit.target.x += (-dx * ct - dy * st) * k;
      orbit.target.z += (dx * st - dy * ct) * k;
      const lim = v.half; orbit.target.x = Math.max(-lim, Math.min(lim, orbit.target.x)); orbit.target.z = Math.max(-lim, Math.min(lim, orbit.target.z));
    };
    listen(canvas, "contextmenu", e => e.preventDefault());
    listen(canvas, "pointerdown", e => {
      canvas.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]);
      if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = Math.hypot(a[0] - b[0], a[1] - b[1]); mode = "pinch"; }
      else { mode = (e.button === 2 || e.shiftKey) ? "pan" : "orbit"; last = [e.clientX, e.clientY]; }
      host.focus({ preventScroll: true });
    });
    listen(canvas, "pointermove", e => {
      if (!pts.has(e.pointerId)) return;
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      if (mode === "pinch" && pts.size === 2) {
        const [a, b] = [...pts.values()]; const d = Math.hypot(a[0] - b[0], a[1] - b[1]);
        if (pinch > 0 && d > 0) orbit.dist *= pinch / d; pinch = d; v.request(); return;
      }
      if (!last) return;
      const dx = e.clientX - last[0], dy = e.clientY - last[1]; last = [e.clientX, e.clientY];
      if (mode === "orbit") { orbit.theta -= dx * 0.006; orbit.phi -= dy * 0.005; } else if (mode === "pan") pan(dx, dy);
      v.request();
    });
    const up = e => { pts.delete(e.pointerId); if (pts.size < 2 && mode === "pinch") { mode = null; last = null; } if (!pts.size) { mode = null; last = null; } };
    listen(canvas, "pointerup", up); listen(canvas, "pointercancel", up);
    listen(canvas, "wheel", e => { e.preventDefault(); orbit.dist *= Math.exp(Math.sign(e.deltaY) * Math.min(0.25, Math.abs(e.deltaY) / 600)); v.request(); }, { passive: false });
    listen(host, "keydown", e => {
      let used = true;
      if (e.key === "ArrowLeft") orbit.theta += 0.08;
      else if (e.key === "ArrowRight") orbit.theta -= 0.08;
      else if (e.key === "ArrowUp") orbit.phi -= 0.05;
      else if (e.key === "ArrowDown") orbit.phi += 0.05;
      else if (e.key === "+" || e.key === "=") orbit.dist *= 0.85;
      else if (e.key === "-" || e.key === "_") orbit.dist /= 0.85;
      else used = false;
      if (used) { e.preventDefault(); e.stopPropagation(); v.request(); }
    });
    v.theme(); v.resize();
    return v;
  }

  function disposeObject(root_) {
    root_.traverse(o => {
      if (o.geometry) o.geometry.dispose();
      const mats = Array.isArray(o.material) ? o.material : (o.material ? [o.material] : []);
      mats.forEach(m => { Object.values(m).forEach(val => { if (val && val.isTexture) val.dispose(); }); m.dispose(); });
    });
    while (root_.children.length) root_.remove(root_.children[0]);
  }

  /** Disposes geometries, materials, textures, the shadow map and the WebGL context; records renderer.info.memory. */
  function destroyViewer() {
    if (!V) return;
    const v = V; V = null;
    if (v.raf) cancelAnimationFrame(v.raf);
    v.listeners.forEach(([el, ev, fn, opt]) => el.removeEventListener(ev, fn, opt));
    if (v.ro) v.ro.disconnect();
    const before = { ...v.renderer.info.memory };
    disposeObject(v.content);
    if (v.sun.shadow && v.sun.shadow.map) { v.sun.shadow.map.dispose(); v.sun.shadow.map = null; }
    v.renderer.renderLists.dispose();
    const after = { ...v.renderer.info.memory };
    v.renderer.dispose();
    v.renderer.forceContextLoss();
    v.canvas.remove();
    S.lastDispose = { before, after };
  }

  /* ---------- scene content ---------- */
  function ringsToShape(THREE, rings) {
    const toV = flat => { const out = []; for (let i = 0; i < flat.length; i += 2) out.push(new THREE.Vector2(flat[i], flat[i + 1])); return out; };
    const shape = new THREE.Shape(toV(rings[0]));
    rings.slice(1).forEach(h => shape.holes.push(new THREE.Path(toV(h))));
    return shape;
  }

  /** One merged, non-indexed prism geometry (walls + flat roofs) with per-vertex colours.
   * Local (x east, y north, h up) maps to three.js (x, h, −y). Outer rings arrive CCW and holes CW,
   * so the wall triangles (a0, b0, b1) and (a0, b1, a1) face outwards. */
  function buildPrisms(THREE, list) {
    const pos = [], col = [];
    const c = new THREE.Color();
    for (const { rings, h, color } of list) {
      c.set(color);
      const push = (x, y, z) => { pos.push(x, y, z); col.push(c.r, c.g, c.b); };
      for (const ring of rings) {
        const n = ring.length / 2;
        for (let i = 0; i < n; i++) {
          const j = (i + 1) % n;
          const ax = ring[2 * i], ay = ring[2 * i + 1], bx = ring[2 * j], by = ring[2 * j + 1];
          push(ax, 0, -ay); push(bx, 0, -by); push(bx, h, -by);
          push(ax, 0, -ay); push(bx, h, -by); push(ax, h, -ay);
        }
      }
      const contour = [], holes = [], all = [];
      const toV = flat => { const out = []; for (let i = 0; i < flat.length; i += 2) out.push(new THREE.Vector2(flat[i], flat[i + 1])); return out; };
      const outer = toV(rings[0]); contour.push(...outer); all.push(...outer);
      rings.slice(1).forEach(r => { const hv = toV(r); holes.push(hv); all.push(...hv); });
      let faces;
      try { faces = THREE.ShapeUtils.triangulateShape(contour, holes); } catch (_) { faces = []; }
      for (const [a, b, d] of faces) {
        const A = all[a], B = all[b], D = all[d];
        if (!A || !B || !D) continue;
        const area = (B.x - A.x) * (D.y - A.y) - (D.x - A.x) * (B.y - A.y);
        const tri = area >= 0 ? [A, B, D] : [A, D, B];
        tri.forEach(p => push(p.x, h, -p.y));
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
    g.computeVertexNormals();
    g.computeBoundingSphere();
    return g;
  }

  function lineGeometry(THREE, lines, closed, y) {
    const pos = [];
    for (const flat of lines) {
      const n = flat.length / 2;
      for (let i = 0; i < n - (closed ? 0 : 1); i++) {
        const j = (i + 1) % n;
        pos.push(flat[2 * i], y, -flat[2 * i + 1], flat[2 * j], y, -flat[2 * j + 1]);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    return g;
  }

  function buildMissing() {
    const v = V, THREE = v.THREE, d = S.data; if (!d) return;
    if (v.missingGroup) { disposeObject(v.missingGroup); v.content.remove(v.missingGroup); }
    const grp = new THREE.Group(); v.missingGroup = grp; v.content.add(grp);
    const b = d.buildings, list = b.missing.map(i => ({ rings: b.rings[i], h: ASSUMED_H, color: MISSING_COLOR }));
    if (!list.length) return;
    if (S.assume) {
      const mesh = new THREE.Mesh(buildPrisms(THREE, list), new THREE.MeshLambertMaterial({ vertexColors: true }));
      mesh.castShadow = true; mesh.receiveShadow = true; grp.add(mesh);
    } else {
      const lines = new THREE.LineSegments(lineGeometry(THREE, list.flatMap(x => x.rings), true, 0.12), new THREE.LineBasicMaterial({ color: 0x8a8a8a }));
      grp.add(lines);
    }
    v.request();
  }

  function buildScene() {
    const v = V, THREE = v.THREE, d = S.data;
    if (!v || !d) return;
    const t0 = performance.now();
    disposeObject(v.content); v.missingGroup = null;
    const ext_ = d.extent; // [minx, miny, maxx, maxy] local
    v.half = Math.max(Math.abs(ext_[0]), Math.abs(ext_[1]), Math.abs(ext_[2]), Math.abs(ext_[3]), 120) + 30;
    // ground
    const gsize = v.half * 2.6;
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(gsize, gsize), new THREE.MeshLambertMaterial({ color: ext.isDark() ? "#3b3832" : "#e9e4da" }));
    ground.rotation.x = -Math.PI / 2; ground.receiveShadow = true;
    ground.userData.themeColor = dark => dark ? "#3b3832" : "#e9e4da";
    v.content.add(ground);
    // radius ring (study extent) as a faint line on the ground
    // parks
    if (Array.isArray(d.parks) && d.parks.length) {
      const mat = new THREE.MeshLambertMaterial({ color: ext.isDark() ? "#4f7a43" : "#a9d39e", polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
      d.parks.forEach(p => p.rings.forEach(r => {
        const m = new THREE.Mesh(new THREE.ShapeGeometry(ringsToShape(THREE, r)), mat);
        m.rotation.x = -Math.PI / 2; m.position.y = 0.04; m.receiveShadow = true; m.userData.themeColor = dark => dark ? "#4f7a43" : "#a9d39e"; v.content.add(m);
      }));
    }
    // roads
    if (Array.isArray(d.roads) && d.roads.length) {
      const g = lineGeometry(THREE, d.roads.map(r => r.line), false, 0.15);
      const lines = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: ext.isDark() ? "#8c8578" : "#9b927f" }));
      lines.userData.themeColor = dark => dark ? "#8c8578" : "#9b927f";
      v.content.add(lines);
    }
    // buildings with height
    const b = d.buildings, list = [];
    for (let i = 0; i < b.rings.length; i++) if (b.h[i] !== null) list.push({ rings: b.rings[i], h: b.h[i], color: heightColor(b.h[i]) });
    if (list.length) {
      const mesh = new THREE.Mesh(buildPrisms(THREE, list), new THREE.MeshLambertMaterial({ vertexColors: true }));
      mesh.castShadow = true; mesh.receiveShadow = true; v.content.add(mesh);
    }
    buildMissing();
    // target
    const kind = d.target.type === "park" ? "park" : (d.target.kind || "create");
    const color = KIND_COLORS[kind] || KIND_COLORS.create;
    const fillMat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: kind === "create" ? 0.22 : 0.16, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 });
    d.target.rings.forEach(r => {
      const m = new THREE.Mesh(new THREE.ShapeGeometry(ringsToShape(THREE, r)), fillMat);
      m.rotation.x = -Math.PI / 2; m.position.y = 0.08; m.renderOrder = 2; v.content.add(m);
    });
    const outline = new THREE.LineSegments(lineGeometry(THREE, d.target.rings.flat(), true, 0.2), new THREE.LineBasicMaterial({ color }));
    outline.renderOrder = 3; v.content.add(outline);
    if (kind === "create") {
      const vol = new THREE.Mesh(buildPrisms(THREE, d.target.rings.map(r => ({ rings: r, h: 6, color }))),
        new THREE.MeshLambertMaterial({ vertexColors: true, transparent: true, opacity: 0.28, depthWrite: false, side: THREE.DoubleSide }));
      vol.renderOrder = 4; v.content.add(vol);
      const top = new THREE.LineSegments(lineGeometry(THREE, d.target.rings.flat(), true, 6), new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.8 }));
      v.content.add(top);
    }
    // a vertical marker keeps small targets findable in a wide view
    const beaconH = Math.max(40, S.radius * 0.18);
    const beacon = new THREE.Mesh(new THREE.CylinderGeometry(1.2, 1.2, beaconH, 10), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.75 }));
    beacon.position.set(0, beaconH / 2, 0); v.content.add(beacon);
    const cap = new THREE.Mesh(new THREE.SphereGeometry(4, 16, 12), new THREE.MeshBasicMaterial({ color }));
    cap.position.set(0, beaconH, 0); v.content.add(cap);
    S.buildMs = Math.round(performance.now() - t0);
    // camera home
    const o = v.orbit; o.target.set(0, 0, 0); o.theta = -0.45; o.phi = 0.95; o.dist = Math.max(220, (S.radius + 120) * 2.0);
    o.home = { theta: o.theta, phi: o.phi, dist: o.dist };
    applySun();
  }

  function sunRow() {
    const path = S.sun && S.sun.path; if (!path) return null;
    return path.find(r => r.time === timeOf(S.tIdx)) || null;
  }
  function applySun() {
    if (!V) return;
    const r = sunRow();
    V.setSun(r ? r.azimuth : NaN, r ? r.elevation : NaN);
    paintReadout();
  }

  /* ---------- overlay: north arrow + scale ---------- */
  function onFrame(v) {
    if (!root) return;
    const THREE = v.THREE, cam = v.camera, w = v.host.clientWidth, h = v.host.clientHeight;
    const a = new THREE.Vector3(v.orbit.target.x, 0, v.orbit.target.z).project(cam);
    const b = new THREE.Vector3(v.orbit.target.x, 0, v.orbit.target.z - 50).project(cam);
    const ang = Math.atan2((b.x - a.x) * w, (b.y - a.y) * h);
    const arrow = root.querySelector(".s3-north");
    if (arrow) arrow.style.transform = `rotate(${ang}rad)`;
    const mpp = v.orbit.dist * 2 * Math.tan(cam.fov * Math.PI / 360) / Math.max(1, h);
    const nice = [5, 10, 20, 50, 100, 200, 500, 1000].find(m => m / mpp >= 50) || 1000;
    const bar = root.querySelector(".s3-scale");
    if (bar) { bar.style.width = `${Math.round(nice / mpp)}px`; bar.querySelector("span").textContent = t("site3d.scale", { m: nice }); }
  }

  /* ---------- data ---------- */
  const isOpen = () => !!(panelApi && panelApi.el && !panelApi.el.hidden);
  async function load() {
    if (!S.target) return;
    const req = ++S.req;
    if (S.loadAbort) S.loadAbort.abort();
    const ctl = new AbortController(); S.loadAbort = ctl;
    S.loading = true; S.error = null; S.tooMany = false; render();
    if (panelApi) panelApi.busy(true);
    try {
      const q = new URLSearchParams({ target: S.target.type, id: S.target.id, radius: String(S.radius), date: isoDate(S.dateKey), truncate: S.truncate ? "true" : "false" });
      const res = await fetch(`${API}/scene?${q}`, { headers: { Accept: "application/json" }, signal: ctl.signal });
      const body = await res.json().catch(() => ({}));
      if (req !== S.req) return;
      if (res.status === 413 && !S.truncate) { S.tooMany = true; S.data = null; S.error = typeof body.detail === "string" ? body.detail : null; return; }
      if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : res.statusText);
      S.data = body; S.sun = body.sun;
      if (panelApi) panelApi.setProvenance(body.provenance);
    } catch (e) {
      if (req !== S.req || (e && e.name === "AbortError")) return;
      S.data = null; S.error = e.message || String(e);
    } finally {
      if (req === S.req) {
        S.loadAbort = null;
        S.loading = false; if (panelApi) panelApi.busy(false);
        render();
        // a panel closed mid-load must not get a new WebGL renderer or a shade request
        if (S.data && isOpen()) { ensureViewer(); if (V) buildScene(); loadShade(); }
      }
    }
  }
  async function loadSun() {
    if (!S.data) return;
    const q = new URLSearchParams({ date: isoDate(S.dateKey), lat: String(S.data.target.lat), lon: String(S.data.target.lon) });
    try { S.sun = await ext.api(`${API}/sun?${q}`); } catch (_) { S.sun = null; }
    applySun(); loadShade();
  }
  async function loadShade() {
    if (!S.data || !S.target || !isOpen()) return;
    const key = `${S.target.type}:${S.target.id}:${isoDate(S.dateKey)}`;
    if (S.shade.key === key && (S.shade.rows || S.shade.busy)) { paintReadout(); return; }
    if (S.shade.abort) S.shade.abort.abort();
    const ctl = new AbortController();
    S.shade = { key, rows: null, busy: true, abort: ctl, failed: false };
    paintReadout();
    try {
      const hours = []; for (let h = T_FROM; h <= T_TO; h++) hours.push(h);
      const res = await ext.api(SHADE_API, { method: "POST", signal: ctl.signal, body: { target: { type: S.target.type, id: S.target.id }, dates: [isoDate(S.dateKey)], hours } });
      if (S.shade.key !== key) return;
      const rows = {}; ((res.results && res.results[0] && res.results[0].hourly) || []).forEach(r => { rows[r.time] = r; });
      S.shade.rows = rows;
    } catch (e) {
      if (S.shade.key !== key || (e && e.name === "AbortError")) return;
      S.shade.failed = true;
    } finally { if (S.shade.key === key) { S.shade.busy = false; paintReadout(); } }
  }

  function setTarget(tg, opts = {}) {
    if (!tg) return;
    S.target = tg; S.truncate = false; S.data = null;
    if (!opts.keepPortfolio && S.portfolio) {
      const i = S.portfolio.ids.indexOf(tg.id); if (i >= 0) S.pIdx = i;
    }
    load();
  }

  /* ---------- UI ---------- */
  function ensureViewer() {
    if (V || !root) return;
    const host = root.querySelector(".s3-view"); if (!host) return;
    try { V = createViewer(host); V.onFrame = onFrame; }
    catch (e) { V = null; const msg = root.querySelector(".s3-msg"); if (msg) { msg.hidden = false; msg.textContent = t("site3d.no_webgl"); } }
  }

  function paintReadout() {
    if (!root) return;
    const el = root.querySelector(".s3-readout"); if (!el) return;
    const r = sunRow(), time = timeOf(S.tIdx);
    const sunTxt = !r ? t("ext.no_data") : (r.sun_low ? t("site3d.sun_low") : t("site3d.sun_val", { az: fmtNum(r.azimuth, 1), el: fmtNum(r.elevation, 1) }));
    const hour = `${time.slice(0, 2)}:00`;
    let shadeTxt;
    if (S.shade.busy) shadeTxt = t("site3d.shade_wait");
    else {
      const row = S.shade.rows && S.shade.rows[hour];
      shadeTxt = row && row.shaded_share !== null && row.shaded_share !== undefined ? `%${fmtNum(row.shaded_share * 100, 1)}` : t("ext.no_data");
      if (P.lang && P.lang() === "en" && shadeTxt.startsWith("%")) shadeTxt = `${shadeTxt.slice(1)}%`;
    }
    el.innerHTML = `<div><span>${esc(t("site3d.sun"))} · ${esc(time)}</span><strong>${esc(sunTxt)}</strong></div>
      <div title="${esc(t("site3d.shade_note"))}"><span>${esc(t("site3d.shade", { time: hour }))}</span><strong>${esc(shadeTxt)}</strong></div>`;
    const tl = root.querySelector(".s3-time-val"); if (tl) tl.textContent = time;
  }

  function render() {
    if (!root) return;
    const d = S.data;
    const pf = S.portfolio && S.portfolio.ids.length ? S.portfolio : null;
    const b = d && d.buildings;
    const kind = d ? (d.target.type === "park" ? "park" : (d.target.kind || "create")) : null;
    const dateBtns = DATES.map(([k]) => `<button type="button" data-s3-date="${k}" aria-pressed="${S.dateKey === k}">${esc(t(`site3d.d.${k}`))}</button>`).join("");
    const head = `
      <div class="s3-bar">
        <label class="s3-field"><span>${esc(t("site3d.id"))}</span>
          <span class="s3-row"><input type="text" class="s3-id" value="${esc(S.target ? S.target.id : "")}" placeholder="${esc(t("site3d.id_ph"))}" spellcheck="false" autocomplete="off">
          <button type="button" class="s3-btn primary" data-s3="go">${esc(t("site3d.show"))}</button></span></label>
        <button type="button" class="s3-btn" data-s3="sel">${esc(t("site3d.use_sel"))}</button>
        <label class="s3-field s3-narrow"><span>${esc(t("site3d.radius"))}</span>
          <select class="s3-radius">${RADII.map(r => `<option value="${r}"${r === S.radius ? " selected" : ""}>${r} m</option>`).join("")}</select></label>
      </div>
      ${pf ? `<div class="s3-pf"><span>${esc(t("site3d.portfolio"))}</span>
        <button type="button" class="s3-btn" data-s3="prev" aria-label="${esc(t("site3d.prev"))}">‹ ${esc(t("site3d.prev"))}</button>
        <span class="s3-pf-pos">${esc(t("site3d.pf_pos", { i: S.pIdx + 1, n: pf.ids.length, sid: pf.solution_id || "" }))}</span>
        <button type="button" class="s3-btn" data-s3="next" aria-label="${esc(t("site3d.next"))}">${esc(t("site3d.next"))} ›</button></div>` : ""}`;
    let status = "";
    if (S.loading) status = `<p class="s3-note">${esc(t("site3d.loading"))}</p>`;
    else if (S.tooMany) status = `<div class="s3-warn"><p>${esc(t("site3d.too_many"))}</p>${S.error ? `<p class="s3-small">${esc(S.error)}</p>` : ""}<button type="button" class="s3-btn" data-s3="truncate">${esc(t("site3d.truncate"))}</button></div>`;
    else if (S.error) status = `<p class="s3-err">${esc(t("ext.error", { msg: S.error }))}</p>`;
    else if (!d) status = `<p class="s3-note">${esc(t("site3d.empty"))}</p>`;
    const info = d ? `<div class="s3-info">
        <span class="s3-kind" style="--k:${KIND_COLORS[kind] || KIND_COLORS.create}"><i></i>${esc(t(`site3d.kind.${kind}`))}</span>
        <strong>${esc(d.target.id)}</strong>${d.target.label ? ` <span>${esc(d.target.label)}</span>` : ""}
        <span class="s3-muted">${esc(t("site3d.area", { a: fmtNum(d.target.area_m2, 0) }))}</span>
        <span class="s3-muted">${esc(t("site3d.counts", { b: fmtNum(b.n_parts, 0), p: d.parks ? fmtNum(d.parks.length, 0) : t("ext.no_data"), r: d.roads ? fmtNum(d.roads.length, 0) : t("ext.no_data") }))}</span>
        ${b.truncated ? `<span class="s3-warn-inline">${esc(t("site3d.truncated", { n: fmtNum(b.n_parts, 0) }))}</span>` : ""}
      </div>` : "";
    const legend = `<div class="s3-legend" aria-label="${esc(t("site3d.heights"))}"><span>${esc(t("site3d.heights"))}</span>
      ${H_COLORS.map((c, i) => `<span class="s3-chip"><i style="background:${c}"></i>${i === 0 ? `&lt;${H_BREAKS[0]}` : i === H_COLORS.length - 1 ? `≥${H_BREAKS[i - 1]}` : `${H_BREAKS[i - 1]}–${H_BREAKS[i]}`} m</span>`).join("")}
      <span class="s3-chip"><i style="background:${MISSING_COLOR}"></i>${esc(t("site3d.h_missing"))}</span></div>`;
    const controls = d ? `
      <div class="s3-ctl">
        <div class="s3-dates" role="group" aria-label="${esc(t("site3d.date"))}">${dateBtns}</div>
        <label class="s3-time"><span>${esc(t("site3d.time"))} <b class="s3-time-val">${esc(timeOf(S.tIdx))}</b></span>
          <input type="range" class="s3-slider" min="0" max="${nTimes() - 1}" step="1" value="${S.tIdx}" aria-valuetext="${esc(timeOf(S.tIdx))}"></label>
        <div class="s3-readout" aria-live="polite"></div>
        <div class="s3-tools">
          <label class="s3-check"><input type="checkbox" class="s3-assume"${S.assume ? " checked" : ""}${b.n_missing_height ? "" : " disabled"}> ${esc(t("site3d.assume"))}</label>
          <button type="button" class="s3-btn" data-s3="home">${esc(t("site3d.reset_view"))}</button>
          <button type="button" class="s3-btn" data-s3="png">${esc(t("site3d.snapshot"))}</button>
        </div>
        <p class="s3-small">${esc(b.n_missing_height ? t("site3d.assume_note", { n: fmtNum(b.n_missing_height, 0) }) : t("site3d.no_missing"))}</p>
        ${legend}
        <p class="s3-small">${esc(t("site3d.help"))}</p>
      </div>` : "";
    // keep the viewport element (and its WebGL canvas) across re-renders
    let view = root.querySelector(".s3-stage");
    if (!view) {
      root.innerHTML = `<div class="s3-top"></div><div class="s3-stage" ${d ? "" : "hidden"}>
          <div class="s3-view" tabindex="0" role="img" aria-label="${esc(t("site3d.viewport"))}"></div>
          <div class="s3-north" aria-hidden="true"><svg viewBox="0 0 24 24" width="30" height="30"><text x="12" y="7" text-anchor="middle" class="s3-nt">${esc(t("site3d.north"))}</text><polygon points="12,8.5 15,15.5 9,15.5" class="s3-n"/><polygon points="12,22.5 15,15.5 9,15.5" class="s3-s"/></svg></div>
          <div class="s3-scale" aria-hidden="true"><span></span></div>
          <p class="s3-msg" hidden></p></div><div class="s3-bottom"></div>`;
      view = root.querySelector(".s3-stage");
    }
    root.querySelector(".s3-top").innerHTML = head + info + status;
    root.querySelector(".s3-bottom").innerHTML = controls;
    view.hidden = !d;
    view.querySelector(".s3-nt").textContent = t("site3d.north");
    view.querySelector(".s3-view").setAttribute("aria-label", t("site3d.viewport"));
    paintReadout();
    if (V) V.request();
  }

  function snapshot() {
    if (!V || !S.data) return;
    V.render();
    const src = V.renderer.domElement, w = src.width, h = src.height;
    const c = document.createElement("canvas"); c.width = w; c.height = h;
    const g = c.getContext("2d"); g.drawImage(src, 0, 0);
    const s = Math.max(1, w / 900);
    const date = t(`site3d.d.${S.dateKey}`), time = timeOf(S.tIdx);
    const caption = t("site3d.caption", { id: S.data.target.id, date, time });
    g.font = `${Math.round(13 * s)}px "DM Sans", system-ui, sans-serif`;
    const tw = g.measureText(caption).width;
    g.fillStyle = "rgba(255,255,255,0.85)"; g.fillRect(8 * s, h - 30 * s, tw + 16 * s, 22 * s);
    g.fillStyle = "#2d2925"; g.fillText(caption, 16 * s, h - 14 * s);
    // north arrow
    const arrow = root.querySelector(".s3-north"); const m = /rotate\(([-\d.e]+)rad\)/.exec(arrow ? arrow.style.transform : "");
    const ang = m ? parseFloat(m[1]) : 0, cx = w - 30 * s, cy = 30 * s;
    g.save(); g.translate(cx, cy); g.rotate(ang);
    g.fillStyle = "rgba(255,255,255,0.85)"; g.beginPath(); g.arc(0, 0, 18 * s, 0, Math.PI * 2); g.fill();
    g.fillStyle = "#2d2925"; g.beginPath(); g.moveTo(0, -14 * s); g.lineTo(7 * s, 8 * s); g.lineTo(0, 3 * s); g.lineTo(-7 * s, 8 * s); g.closePath(); g.fill();
    g.restore();
    c.toBlob(blob => { if (blob) ext.download(`site3d_${S.data.target.id}_${isoDate(S.dateKey)}_${time.replace(":", "")}.png`, blob, "image/png"); }, "image/png");
  }

  function bind() {
    if (root) return;
    root = document.createElement("div"); root.className = "s3-root";
    panelApi.body.appendChild(root);
    root.addEventListener("click", ev => {
      const btn = ev.target.closest("button"); if (!btn || !root.contains(btn)) return;
      if (btn.dataset.s3Date) { S.dateKey = btn.dataset.s3Date; root.querySelectorAll("[data-s3-date]").forEach(x => x.setAttribute("aria-pressed", String(x.dataset.s3Date === S.dateKey))); loadSun(); return; }
      const act = btn.dataset.s3;
      if (act === "go") { const tg = idTarget(root.querySelector(".s3-id").value); if (!tg) { ext.toast(t("site3d.bad_id")); return; } setTarget(tg); }
      else if (act === "sel") { const tg = targetFromSelect(S.lastSel); if (!tg) { ext.toast(t("site3d.no_sel")); return; } setTarget(tg); }
      else if (act === "truncate") { S.truncate = true; load(); }
      else if (act === "prev" || act === "next") {
        const pf = S.portfolio; if (!pf || !pf.ids.length) return;
        S.pIdx = (S.pIdx + (act === "next" ? 1 : -1) + pf.ids.length) % pf.ids.length;
        setTarget(idTarget(pf.ids[S.pIdx]) || { type: "candidate", id: pf.ids[S.pIdx] }, { keepPortfolio: true });
      }
      else if (act === "home" && V && V.orbit.home) { Object.assign(V.orbit, V.orbit.home); V.orbit.target.set(0, 0, 0); V.request(); }
      else if (act === "png") snapshot();
    });
    root.addEventListener("keydown", ev => { if (ev.key === "Enter" && ev.target.classList.contains("s3-id")) { ev.preventDefault(); root.querySelector("[data-s3=go]").click(); } });
    root.addEventListener("input", ev => {
      if (ev.target.classList.contains("s3-slider")) { S.tIdx = +ev.target.value; ev.target.setAttribute("aria-valuetext", timeOf(S.tIdx)); applySun(); }
    });
    root.addEventListener("change", ev => {
      if (ev.target.classList.contains("s3-radius")) { S.radius = +ev.target.value; S.truncate = false; if (S.target) load(); }
      else if (ev.target.classList.contains("s3-assume")) { S.assume = ev.target.checked; if (V) buildMissing(); }
    });
  }

  /* ---------- events ---------- */
  ext.on("select", detail => { if (targetFromSelect(detail)) S.lastSel = detail; });
  ext.on("portfolio", d => {
    const ids = (d && Array.isArray(d.candidate_ids)) ? d.candidate_ids.map(String) : [];
    S.portfolio = ids.length ? { run_id: d.run_id || null, solution_id: d.solution_id || "", ids } : null;
    S.pIdx = 0;
    if (panelApi && !panelApi.el.hidden) { if (S.portfolio) setTarget(idTarget(ids[0]) || { type: "candidate", id: ids[0] }, { keepPortfolio: true }); else render(); }
  });
  ext.on("lang", () => { if (root) render(); });
  ext.on("theme", () => { if (V) { V.theme(); } });
  ext.on("panel-close", id => {
    if (id !== ID) return;
    // invalidate and abort a pending scene request so its finally() cannot rebuild the viewer
    const wasLoading = S.loading;
    S.req++;
    if (S.loadAbort) { S.loadAbort.abort(); S.loadAbort = null; }
    if (wasLoading) { S.loading = false; if (panelApi) panelApi.busy(false); }
    if (S.shade.abort) S.shade.abort.abort();
    S.shade = { key: null, rows: null, busy: false, abort: null };
    destroyViewer();
  });

  function open(args) {
    panelApi = ext.panel(ID, { titleKey: "site3d.title", icon: "⬢", wide: true });
    panelApi.el.classList.add("s3-panel");
    bind();
    panelApi.show();
    render();
    const tg = args && (args.id ? (idTarget(args.id) || (args.type ? { type: args.type, id: String(args.id) } : null)) : null);
    if (tg) setTarget(tg);
    else if (!S.target && S.portfolio) setTarget(idTarget(S.portfolio.ids[0]) || { type: "candidate", id: S.portfolio.ids[0] }, { keepPortfolio: true });
    else if (S.data) { ensureViewer(); if (V) buildScene(); loadShade(); }
    else if (S.target && !S.tooMany && !S.error) load(); // a load cancelled by panel-close resumes
  }

  /** Read-only diagnostics for the visual check: memory counters, build time and a frame-time probe. */
  window.PARETIZ_SITE3D = Object.freeze({
    stats: () => ({ open: !!V, memory: V ? { ...V.renderer.info.memory } : null, render: V ? { ...V.renderer.info.render } : null,
      lastDispose: S.lastDispose, buildMs: S.buildMs, parts: S.data ? S.data.buildings.n_parts : 0 }),
    bench: (frames = 60) => {
      if (!V) return null;
      const t0 = performance.now();
      const gl = V.renderer.getContext(), px = new Uint8Array(4);
      for (let i = 0; i < frames; i++) { V.orbit.theta += 0.01; V.applyCamera(); V.renderer.render(V.scene, V.camera); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); }
      const ms = (performance.now() - t0) / frames;
      return { ms_per_frame: Math.round(ms * 10) / 10, fps: Math.round(1000 / ms) };
    },
    loadSynthetic: n => { // stress test: n box buildings on a grid, using the current target
      if (!S.data) return null;
      const side = Math.ceil(Math.sqrt(n)), step = 2 * S.data.extent[2] / side, rings = [], h = [], dist = [];
      for (let i = 0; i < n; i++) { const x = -S.data.extent[2] + (i % side) * step, y = -S.data.extent[2] + Math.floor(i / side) * step, s = step * 0.6;
        rings.push([[x, y, x + s, y, x + s, y + s, x, y + s]]); h.push(3 + (i * 7) % 40); dist.push(0); }
      S.data = { ...S.data, buildings: { ...S.data.buildings, rings, h, dist, missing: [], n_parts: n } };
      buildScene(); return S.buildMs;
    }
  });

  ext.register({
    id: ID, icon: "⬢", titleKey: "site3d.title", subtitleKey: "site3d.subtitle",
    keywords: ["3b", "3d", "üç boyut", "bina", "building", "gölge", "shadow", "güneş", "sun", "alan", "site", "aday", "park"],
    open
  });
})();
