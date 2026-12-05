/* PARETİZ ext module: front3d — 3B Pareto Cephesi (3D Pareto Front).
 *
 * A three.js view of a published front: any three of the four objectives
 * (U, C, R, Q; units and senses from the run contract) on x/y/z, coloured by the
 * fourth objective, by n_create / n_upgrade or by whether a solution contains a
 * chosen candidate, sized by served persons where the allocation is published.
 * Every axis runs from the front's minimum at the origin to its maximum, so
 * "lower is better" points the same way on all three. One InstancedMesh draws
 * the front; hover shows a tooltip (raycast), a click fetches the portfolio and
 * emits ext.emit("portfolio", {run_id, solution_id, candidate_ids}). Overlays:
 * the other mode's base front evaluated in this mode's objective space, and the
 * published baseline models. No solution is labelled or ranked. Data:
 * /api/v1/ext/front3d/*, /api/v1/ext/decide/runs, /api/v1/ext/decide/baselines.
 * Uses the vendored UMD three.js (global THREE); orbit/pan/zoom are implemented
 * here. Closing the panel disposes geometries, materials, label textures and
 * the renderer.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const ID = "front3d";
  const API = "/api/v1/ext/front3d";
  const KEYS = ["U", "C", "R", "Q"];
  const L = 100; // cube edge in scene units
  const RAMP = ["#2d1e5c", "#3b4f8f", "#2f7f8f", "#3aa37f", "#8cc65a", "#e3d94b"];
  const COL_IN = "#e4572e", COL_OUT = "#b9b2a6", COL_CROSS = "#c96e52", COL_BASE = "#1d2340";

  ext.strings({
    tr: {
      "front3d.title": "3B Pareto Cephesi",
      "front3d.subtitle": "Dört amacın üçü eksende, dördüncüsü renkte",
      "front3d.run": "Koşu",
      "front3d.mode.gundelik": "Gündelik",
      "front3d.mode.afet": "Afet",
      "front3d.axis.x": "x ekseni",
      "front3d.axis.y": "y ekseni",
      "front3d.axis.z": "z ekseni",
      "front3d.color": "Renk",
      "front3d.color.fourth": "Dördüncü amaç ({k})",
      "front3d.color.nc": "Yeni park sayısı",
      "front3d.color.nu": "İyileştirme sayısı",
      "front3d.color.cand": "Adayı içeren çözümler",
      "front3d.cand": "Aday kimliği",
      "front3d.cand_ph": "CRE00297",
      "front3d.cand_apply": "Vurgula",
      "front3d.cand_share": "{id}: {n} çözümde (%{p})",
      "front3d.cand_none": "{id} bu cephenin hiçbir çözümünde yok.",
      "front3d.in": "adayı içeriyor",
      "front3d.out": "içermiyor",
      "front3d.size": "Boyut",
      "front3d.size.served": "Hizmet alan kişi",
      "front3d.size.fixed": "Sabit",
      "front3d.size_note": "Hizmet alan kişi yalnız tahsisi yayımlanmış {n} çözümde var; diğerleri sabit boyutta (Veri yok).",
      "front3d.cross": "Öteki kipin cephesi (bu kipte değerlendirilmiş)",
      "front3d.cross_note": "{n} çözüm · kaynak {run}",
      "front3d.cross_na": "Çapraz değerlendirme bu koşu için yok.",
      "front3d.baselines": "Taban modeller",
      "front3d.base_note": "{n} taban model gösteriliyor; amaç değeri olmayan {m} model çizilmedi.",
      "front3d.view.home": "Eğik görünüm",
      "front3d.view.top": "Üstten",
      "front3d.view.side_x": "Yandan (x–y)",
      "front3d.view.side_z": "Yandan (z–y)",
      "front3d.view.ideal": "İdeal noktaya bak",
      "front3d.ideal": "İdeal nokta (her amacın cephedeki en küçük değeri; tek bir çözüm değil)",
      "front3d.lower": "düşük değer başlangıçta",
      "front3d.axes_note": "Her eksen cephedeki en küçük değerden (köşe) en büyüğe uzanır; üç eksende de köşeye yaklaşmak o amaçta daha düşük değer demektir.",
      "front3d.hover_hint": "Bir noktanın üzerine gelin; tıklayınca o portföy öteki araçlara gönderilir.",
      "front3d.sent": "{sid} portföyü gönderildi ({n} müdahale).",
      "front3d.loading": "Cephe yükleniyor…",
      "front3d.no_webgl": "Bu tarayıcıda WebGL açılamadı; 3B cephe çizilemiyor.",
      "front3d.n": "{n} çözüm",
      "front3d.tip.nc": "Yeni park",
      "front3d.tip.nu": "İyileştirme",
      "front3d.tip.served": "Hizmet alan kişi",
      "front3d.tip.cross": "Öteki kip çözümü",
      "front3d.tip.base": "Taban model",
      "front3d.tip.status": "Durum",
      "front3d.snapshot": "PNG al",
      "front3d.help": "Sürükleyin: döndür · Sağ tık ya da Shift ile sürükleyin: kaydır · Tekerlek ya da +/−: yakınlaş · Ok tuşları: döndür · Esc: kapat",
      "front3d.viewport": "3B Pareto cephesi. Ok tuşlarıyla döndürün, artı ve eksiyle yakınlaşın.",
      "front3d.distinct": "Üç eksen farklı amaçlar olmalı.",
      "front3d.legend": "Renk ölçeği",
      "front3d.current": "Seçili portföy: {sid}",
      "front3d.obj.U": "U · karşılanmayan talep",
      "front3d.obj.C": "C · ortalama erişim maliyeti",
      "front3d.obj.R": "R · kuyruk erişim riski",
      "front3d.obj.Q": "Q · uygulama maliyeti vekili",
      "front3d.unit.U": "ağırlıklı kişi",
      "front3d.unit.C": "sn",
      "front3d.unit.R": "sn",
      "front3d.unit.Q": "bağıl",
      "front3d.status.not_proven": "optimumu kanıtlanmamış"
    },
    en: {
      "front3d.title": "3D Pareto Front",
      "front3d.subtitle": "Three of the four objectives on axes, the fourth in colour",
      "front3d.run": "Run",
      "front3d.mode.gundelik": "Everyday",
      "front3d.mode.afet": "Disaster",
      "front3d.axis.x": "x axis",
      "front3d.axis.y": "y axis",
      "front3d.axis.z": "z axis",
      "front3d.color": "Colour",
      "front3d.color.fourth": "Fourth objective ({k})",
      "front3d.color.nc": "Number of new parks",
      "front3d.color.nu": "Number of upgrades",
      "front3d.color.cand": "Solutions containing a candidate",
      "front3d.cand": "Candidate id",
      "front3d.cand_ph": "CRE00297",
      "front3d.cand_apply": "Highlight",
      "front3d.cand_share": "{id}: in {n} solutions ({p}%)",
      "front3d.cand_none": "{id} is in no solution of this front.",
      "front3d.in": "contains the candidate",
      "front3d.out": "does not",
      "front3d.size": "Size",
      "front3d.size.served": "Served persons",
      "front3d.size.fixed": "Fixed",
      "front3d.size_note": "Served persons exist only for the {n} solutions with a published allocation; the others use a fixed size (No data).",
      "front3d.cross": "Other mode's front (evaluated in this mode)",
      "front3d.cross_note": "{n} solutions · source {run}",
      "front3d.cross_na": "No cross-evaluation for this run.",
      "front3d.baselines": "Baseline models",
      "front3d.base_note": "{n} baseline models shown; {m} models without objective values are not drawn.",
      "front3d.view.home": "Oblique view",
      "front3d.view.top": "Top",
      "front3d.view.side_x": "Side (x–y)",
      "front3d.view.side_z": "Side (z–y)",
      "front3d.view.ideal": "Look at the ideal point",
      "front3d.ideal": "Ideal point (each objective's smallest value on the front; not a single solution)",
      "front3d.lower": "low value at the origin",
      "front3d.axes_note": "Each axis runs from the front's smallest value (corner) to its largest; on all three axes, nearer the corner means a lower value of that objective.",
      "front3d.hover_hint": "Hover over a point; a click sends that portfolio to the other tools.",
      "front3d.sent": "Portfolio {sid} sent ({n} interventions).",
      "front3d.loading": "Loading the front…",
      "front3d.no_webgl": "WebGL could not start in this browser; the 3D front cannot be drawn.",
      "front3d.n": "{n} solutions",
      "front3d.tip.nc": "New parks",
      "front3d.tip.nu": "Upgrades",
      "front3d.tip.served": "Served persons",
      "front3d.tip.cross": "Other-mode solution",
      "front3d.tip.base": "Baseline model",
      "front3d.tip.status": "Status",
      "front3d.snapshot": "Save PNG",
      "front3d.help": "Drag: orbit · Right-drag or Shift-drag: pan · Wheel or +/−: zoom · Arrow keys: orbit · Esc: close",
      "front3d.viewport": "3D Pareto front. Use the arrow keys to orbit, plus and minus to zoom.",
      "front3d.distinct": "The three axes must be different objectives.",
      "front3d.legend": "Colour scale",
      "front3d.current": "Selected portfolio: {sid}",
      "front3d.obj.U": "U · unserved demand",
      "front3d.obj.C": "C · mean access cost",
      "front3d.obj.R": "R · tail access risk",
      "front3d.obj.Q": "Q · implementation cost proxy",
      "front3d.unit.U": "weighted persons",
      "front3d.unit.C": "s",
      "front3d.unit.R": "s",
      "front3d.unit.Q": "relative",
      "front3d.status.not_proven": "optimality not proven"
    }
  });

  const S = {
    runs: [], runId: null, front: null, cross: null, baselines: null, axes: ["U", "C", "R"], color: "fourth", size: "served",
    cand: "", member: null, showCross: false, showBase: true, loading: false, error: null, req: 0, current: null, hover: null, buildMs: null, lastDispose: null
  };
  let panelApi = null, root = null, V = null;

  /* ---------- helpers ---------- */
  const fourth = () => KEYS.find(k => !S.axes.includes(k));
  const objMeta = k => (S.front && S.front.objectives.find(o => o.key === k)) || {};
  const locale = () => (P.locale ? P.locale() : undefined);
  function fmtVal(k, v) {
    if (v === null || v === undefined || !Number.isFinite(+v)) return t("ext.no_data");
    const span = (objMeta(k).max ?? 0) - (objMeta(k).min ?? 0);
    const d = span > 1000 ? 0 : span > 10 ? 1 : span > 1 ? 2 : 3;
    return (+v).toLocaleString(locale(), { maximumFractionDigits: d, minimumFractionDigits: d });
  }
  const fmtInt = v => (v === null || v === undefined || !Number.isFinite(+v)) ? t("ext.no_data") : Math.round(+v).toLocaleString(locale());
  function niceTicks(lo, hi, n = 5) {
    const span = hi - lo; if (!(span > 0)) return [lo];
    const raw = span / n, mag = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / mag;
    const step = (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * mag;
    const out = []; for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
    return out;
  }
  function rampColor(THREE, u) {
    u = Math.max(0, Math.min(1, u)); const x = u * (RAMP.length - 1), i = Math.min(RAMP.length - 2, Math.floor(x)), f = x - i;
    return new THREE.Color(RAMP[i]).lerp(new THREE.Color(RAMP[i + 1]), f);
  }
  function scaleOf(k) { const o = objMeta(k); const lo = o.min, hi = o.max; return v => (v === null || !Number.isFinite(v) || !(hi > lo)) ? null : (v - lo) / (hi - lo) * L; }

  /* ---------- viewer (orbit/pan/zoom as in site3d) ---------- */
  function createViewer(host) {
    const THREE = window.THREE; if (!THREE) throw new Error("THREE");
    const canvas = document.createElement("canvas"); canvas.className = "f3-canvas";
    const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    host.appendChild(canvas);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, 1, 1, 5000);
    scene.add(new THREE.HemisphereLight(0xffffff, 0x666666, 1.6));
    const key = new THREE.DirectionalLight(0xffffff, 1.6); key.position.set(150, 260, 120); scene.add(key);
    const content = new THREE.Group(); scene.add(content);
    const orbit = { theta: 0.78, phi: 1.05, dist: 270, target: new THREE.Vector3(L / 2, L / 2, L / 2) };
    const v = { THREE, renderer, scene, camera, content, orbit, host, canvas, raf: 0, listeners: [], ro: null, pick: [], onFrame: null };
    v.applyCamera = () => {
      const o = orbit; o.phi = Math.max(0.02, Math.min(Math.PI - 0.02, o.phi)); o.dist = Math.max(40, Math.min(1200, o.dist));
      const sp = Math.sin(o.phi);
      camera.position.set(o.target.x + o.dist * sp * Math.sin(o.theta), o.target.y + o.dist * Math.cos(o.phi), o.target.z + o.dist * sp * Math.cos(o.theta));
      camera.up.set(0, 1, 0);
      if (o.phi < 0.03) camera.up.set(-Math.sin(o.theta), 0, -Math.cos(o.theta));
      camera.lookAt(o.target);
    };
    v.render = () => { v.raf = 0; v.applyCamera(); renderer.render(scene, camera); if (v.onFrame) v.onFrame(v); };
    v.request = () => { if (!v.raf) v.raf = requestAnimationFrame(v.render); };
    v.resize = () => { const w = Math.max(1, host.clientWidth), h = Math.max(1, host.clientHeight); renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); v.request(); };
    v.ro = new ResizeObserver(() => v.resize()); v.ro.observe(host);
    v.theme = () => { scene.background = new THREE.Color(ext.isDark() ? "#1b1916" : "#f7f5f0"); v.request(); };
    const listen = (el, ev, fn, opt) => { el.addEventListener(ev, fn, opt); v.listeners.push([el, ev, fn, opt]); };
    const pts = new Map(); let mode = null, last = null, pinch = 0, downAt = null;
    const pan = (dx, dy) => {
      const k = orbit.dist * 2 * Math.tan(camera.fov * Math.PI / 360) / Math.max(1, host.clientHeight);
      const right = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 0), up = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 1);
      orbit.target.addScaledVector(right, -dx * k).addScaledVector(up, dy * k);
    };
    const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
    v.pickAt = (cx, cy) => {
      const r = canvas.getBoundingClientRect(); ndc.set((cx - r.left) / r.width * 2 - 1, -(cy - r.top) / r.height * 2 + 1);
      ray.setFromCamera(ndc, camera);
      const hits = ray.intersectObjects(v.pick, false);
      return hits.length ? { obj: hits[0].object, id: hits[0].instanceId } : null;
    };
    listen(canvas, "contextmenu", e => e.preventDefault());
    listen(canvas, "pointerdown", e => {
      canvas.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]); downAt = [e.clientX, e.clientY];
      if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch = Math.hypot(a[0] - b[0], a[1] - b[1]); mode = "pinch"; }
      else { mode = (e.button === 2 || e.shiftKey) ? "pan" : "orbit"; last = [e.clientX, e.clientY]; }
      host.focus({ preventScroll: true });
    });
    listen(canvas, "pointermove", e => {
      if (!pts.has(e.pointerId)) { if (v.onHover) v.onHover(e); return; }
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      if (mode === "pinch" && pts.size === 2) { const [a, b] = [...pts.values()]; const d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pinch > 0 && d > 0) orbit.dist *= pinch / d; pinch = d; v.request(); return; }
      if (!last) return;
      const dx = e.clientX - last[0], dy = e.clientY - last[1]; last = [e.clientX, e.clientY];
      if (mode === "orbit") { orbit.theta -= dx * 0.006; orbit.phi -= dy * 0.005; } else if (mode === "pan") pan(dx, dy);
      v.request();
    });
    const up = e => {
      const wasClick = downAt && pts.size === 1 && Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) < 5 && mode === "orbit";
      pts.delete(e.pointerId); if (!pts.size) { mode = null; last = null; } else if (mode === "pinch" && pts.size < 2) mode = null;
      if (wasClick && v.onClick) v.onClick(e);
      downAt = null;
    };
    listen(canvas, "pointerup", up); listen(canvas, "pointercancel", e => { pts.delete(e.pointerId); mode = null; last = null; downAt = null; });
    listen(canvas, "pointerleave", () => { if (v.onLeave) v.onLeave(); });
    listen(canvas, "wheel", e => { e.preventDefault(); orbit.dist *= Math.exp(Math.sign(e.deltaY) * Math.min(0.25, Math.abs(e.deltaY) / 600)); v.request(); }, { passive: false });
    listen(host, "keydown", e => {
      let used = true;
      if (e.key === "ArrowLeft") orbit.theta += 0.08; else if (e.key === "ArrowRight") orbit.theta -= 0.08;
      else if (e.key === "ArrowUp") orbit.phi -= 0.05; else if (e.key === "ArrowDown") orbit.phi += 0.05;
      else if (e.key === "+" || e.key === "=") orbit.dist *= 0.85; else if (e.key === "-" || e.key === "_") orbit.dist /= 0.85;
      else used = false;
      if (used) { e.preventDefault(); e.stopPropagation(); v.request(); }
    });
    v.theme(); v.resize();
    return v;
  }
  function disposeObject(obj) {
    obj.traverse(o => {
      if (o.geometry) o.geometry.dispose();
      const mats = Array.isArray(o.material) ? o.material : (o.material ? [o.material] : []);
      mats.forEach(m => { Object.values(m).forEach(val => { if (val && val.isTexture) val.dispose(); }); m.dispose(); });
      if (o.isInstancedMesh && o.dispose) o.dispose();
    });
    while (obj.children.length) obj.remove(obj.children[0]);
  }
  function destroyViewer() {
    if (!V) return;
    const v = V; V = null;
    if (v.raf) cancelAnimationFrame(v.raf);
    v.listeners.forEach(([el, ev, fn, opt]) => el.removeEventListener(ev, fn, opt));
    if (v.ro) v.ro.disconnect();
    const before = { ...v.renderer.info.memory };
    disposeObject(v.content);
    v.renderer.renderLists.dispose();
    const after = { ...v.renderer.info.memory };
    v.renderer.dispose(); v.renderer.forceContextLoss(); v.canvas.remove();
    S.lastDispose = { before, after };
  }

  /* ---------- label sprites ---------- */
  function textSprite(THREE, text, { size = 3.2, color, bold = false, align = "center" } = {}) {
    const px = 48, pad = 8, font = `${bold ? 700 : 500} ${px}px "DM Sans", system-ui, sans-serif`;
    const c = document.createElement("canvas"), g = c.getContext("2d"); g.font = font;
    const w = Math.ceil(g.measureText(text).width) + pad * 2, h = px + pad * 2;
    c.width = w; c.height = h; g.font = font; g.fillStyle = color || (ext.isDark() ? "#f1ebe2" : "#2d2925"); g.textBaseline = "middle";
    g.fillText(text, pad, h / 2);
    const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false }));
    sp.scale.set(size * w / h, size, 1);
    sp.center.set(align === "left" ? 0 : align === "right" ? 1 : 0.5, 0.5);
    sp.renderOrder = 10;
    return sp;
  }

  /* ---------- scene ---------- */
  function buildScene() {
    const v = V, THREE = v.THREE, f = S.front; if (!v || !f) return;
    const t0 = performance.now();
    disposeObject(v.content); v.pick = [];
    const dark = ext.isDark(), ink = dark ? "#f1ebe2" : "#2d2925", muted = dark ? "#b1a696" : "#6f665c";
    const gridCol = dark ? 0x4a443c : 0xd9d0c2;
    // grid planes through the origin corner (floor x–z, back walls x–y and z–y)
    const gridMat = new THREE.LineBasicMaterial({ color: gridCol });
    const grid = (axisA, axisB) => {
      const pos = [], tA = niceTicks(objMeta(S.axes[axisA]).min, objMeta(S.axes[axisA]).max), tB = niceTicks(objMeta(S.axes[axisB]).min, objMeta(S.axes[axisB]).max);
      const sA = scaleOf(S.axes[axisA]), sB = scaleOf(S.axes[axisB]);
      const P3 = (a, b) => { const p = [0, 0, 0]; p[axisA] = a; p[axisB] = b; return p; };
      [0, L].concat(tA.map(sA)).forEach(a => { if (a === null || a < 0 || a > L) return; pos.push(...P3(a, 0), ...P3(a, L)); });
      [0, L].concat(tB.map(sB)).forEach(b => { if (b === null || b < 0 || b > L) return; pos.push(...P3(0, b), ...P3(L, b)); });
      const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      return new THREE.LineSegments(g, gridMat);
    };
    v.content.add(grid(0, 2), grid(0, 1), grid(2, 1));
    // axes, ticks and titles
    const axisMat = new THREE.LineBasicMaterial({ color: dark ? 0xd6cdc0 : 0x524c45 });
    const axGeo = new THREE.BufferGeometry(); axGeo.setAttribute("position", new THREE.Float32BufferAttribute([0, 0, 0, L * 1.08, 0, 0, 0, 0, 0, 0, L * 1.08, 0, 0, 0, 0, 0, 0, L * 1.08], 3));
    v.content.add(new THREE.LineSegments(axGeo, axisMat));
    S.axes.forEach((k, ai) => {
      const sc = scaleOf(k);
      niceTicks(objMeta(k).min, objMeta(k).max).forEach(val => {
        const p = sc(val); if (p === null || p < -0.01 || p > L + 0.01) return;
        const sp = textSprite(THREE, fmtVal(k, val), { size: 4.2, color: muted, align: ai === 1 ? "right" : ai === 2 ? "left" : "center" });
        const pos = [0, 0, 0]; pos[ai] = p;
        if (ai === 0) { pos[2] = L + 7; } else if (ai === 1) { pos[0] = -3; pos[2] = L + 3; } else { pos[0] = L + 4; }
        sp.position.set(pos[0], pos[1], pos[2]); v.content.add(sp);
      });
      const title = `${k} · ${t(`front3d.obj.${k}`).split(" · ")[1] || k} (${t(`front3d.unit.${k}`)})`;
      const sp = textSprite(THREE, title, { size: 5, color: ink, bold: true, align: ai === 2 ? "left" : "center" });
      const pos = [0, 0, 0];
      if (ai === 0) { pos[0] = L / 2; pos[2] = L + 17; } else if (ai === 1) { pos[1] = L + 9; pos[2] = L; } else { pos[0] = L + 30; pos[2] = L / 2; }
      sp.position.set(pos[0], pos[1], pos[2]); v.content.add(sp);
    });
    const origin = new THREE.Mesh(new THREE.OctahedronGeometry(1.6), new THREE.MeshBasicMaterial({ color: dark ? 0xf1ebe2 : 0x2d2925, wireframe: true }));
    v.content.add(origin);
    const oLab = textSprite(THREE, t("front3d.ideal").split(" (")[0], { size: 4, color: muted, align: "right" }); oLab.position.set(-4, -4, 0); v.content.add(oLab);
    // front points
    const sx = scaleOf(S.axes[0]), sy = scaleOf(S.axes[1]), sz = scaleOf(S.axes[2]);
    const n = f.n, vals = f.values, served = f.served;
    const sv = served.filter(x => x !== null), sMin = sv.length ? Math.min(...sv) : 0, sMax = sv.length ? Math.max(...sv) : 1;
    const geo = new THREE.IcosahedronGeometry(1, 1);
    const mat = new THREE.MeshLambertMaterial({ color: 0xffffff });
    const mesh = new THREE.InstancedMesh(geo, mat, n);
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), pos = new THREE.Vector3(), scl = new THREE.Vector3();
    const ck = fourth(), cs = scaleOf(ck);
    const cvals = S.color === "nc" ? f.n_create : S.color === "nu" ? f.n_upgrade : null;
    const cmin = cvals ? Math.min(...cvals) : 0, cmax = cvals ? Math.max(...cvals) : 1;
    const member = S.color === "cand" && S.member ? new Set(S.member.indices) : null;
    let placed = 0;
    for (let i = 0; i < n; i++) {
      const x = sx(vals[S.axes[0]][i]), y = sy(vals[S.axes[1]][i]), z = sz(vals[S.axes[2]][i]);
      let r = 0.85;
      if (S.size === "served" && served[i] !== null) r = 0.75 + 1.35 * (sMax > sMin ? (served[i] - sMin) / (sMax - sMin) : 0.5);
      if (x === null || y === null || z === null) { scl.set(0, 0, 0); pos.set(0, 0, 0); }
      else { pos.set(x, y, z); placed++; }
      let col;
      if (member) { const inn = member.has(i); col = new THREE.Color(inn ? COL_IN : COL_OUT); if (!inn) r *= 0.6; }
      else if (cvals) col = rampColor(THREE, cmax > cmin ? (cvals[i] - cmin) / (cmax - cmin) : 0.5);
      else { const c = cs(vals[ck][i]); col = c === null ? new THREE.Color(COL_OUT) : rampColor(THREE, c / L); }
      if (x !== null && y !== null && z !== null) scl.set(r, r, r);
      m4.compose(pos, q, scl); mesh.setMatrixAt(i, m4); mesh.setColorAt(i, col);
    }
    mesh.instanceMatrix.needsUpdate = true; if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    mesh.computeBoundingSphere(); mesh.userData.kind = "front";
    v.content.add(mesh); v.pick.push(mesh); v.front = mesh;
    // other mode's front, cross-evaluated
    if (S.showCross && S.cross && S.cross.available) {
      const cv = S.cross.values, cn = S.cross.n;
      const cm = new THREE.InstancedMesh(new THREE.TetrahedronGeometry(1.05), new THREE.MeshLambertMaterial({ color: COL_CROSS, transparent: true, opacity: 0.55 }), cn);
      for (let i = 0; i < cn; i++) {
        const x = sx(cv[S.axes[0]][i]), y = sy(cv[S.axes[1]][i]), z = sz(cv[S.axes[2]][i]);
        if (x === null || y === null || z === null) scl.set(0, 0, 0); else { pos.set(x, y, z); scl.set(1, 1, 1); }
        m4.compose(pos, q, scl); cm.setMatrixAt(i, m4);
      }
      cm.instanceMatrix.needsUpdate = true; cm.computeBoundingSphere(); cm.userData.kind = "cross";
      v.content.add(cm); v.pick.push(cm);
    }
    // baselines
    if (S.showBase && S.baselines) {
      S.baselines.filter(b => b.has_objectives).forEach(b => {
        const o = b.objectives; const x = sx(o[S.axes[0]]), y = sy(o[S.axes[1]]), z = sz(o[S.axes[2]]);
        if (x === null || y === null || z === null) return;
        const bm = new THREE.Mesh(new THREE.BoxGeometry(3.2, 3.2, 3.2), new THREE.MeshLambertMaterial({ color: dark ? 0xe3d94b : COL_BASE }));
        bm.position.set(x, y, z); bm.userData = { kind: "base", base: b }; v.content.add(bm); v.pick.push(bm);
        const lab = textSprite(THREE, b.model, { size: 4.6, color: ink, bold: true, align: "left" }); lab.position.set(x + 3, y + 3, z); v.content.add(lab);
      });
    }
    // current portfolio ring
    v.ring = new THREE.Mesh(new THREE.TorusGeometry(3.2, 0.35, 8, 32), new THREE.MeshBasicMaterial({ color: COL_IN }));
    v.ring.visible = false; v.content.add(v.ring);
    placeRing();
    S.buildMs = Math.round(performance.now() - t0);
    S.placed = placed;
    v.request();
  }
  function placeRing() {
    if (!V || !V.ring || !S.front) return;
    const i = S.current ? S.front.ids.indexOf(S.current) : -1;
    if (i < 0) { V.ring.visible = false; V.request(); return; }
    const p = [0, 1, 2].map(a => scaleOf(S.axes[a])(S.front.values[S.axes[a]][i]));
    if (p.some(x => x === null)) { V.ring.visible = false; return; }
    V.ring.position.set(p[0], p[1], p[2]); V.ring.visible = true; V.request();
  }
  function onFrame(v) { if (v.ring && v.ring.visible) v.ring.quaternion.copy(v.camera.quaternion); }

  /* ---------- views ---------- */
  function setView(kind) {
    if (!V) return; const o = V.orbit; o.target.set(L / 2, L / 2, L / 2);
    if (kind === "top") { o.theta = 0; o.phi = 0.02; o.dist = 280; }
    else if (kind === "side_x") { o.theta = 0; o.phi = Math.PI / 2; o.dist = 280; }
    else if (kind === "side_z") { o.theta = Math.PI / 2; o.phi = Math.PI / 2; o.dist = 280; }
    else if (kind === "ideal") { o.target.set(0, 0, 0); o.theta = Math.PI / 4; o.phi = Math.acos(1 / Math.sqrt(3)); o.dist = 360; }
    else { o.theta = 0.78; o.phi = 1.05; o.dist = 270; }
    V.request();
  }

  /* ---------- tooltip + click ---------- */
  function tipHtml(hit) {
    const f = S.front, k3 = S.axes.concat(fourth());
    if (hit.obj.userData.kind === "front") {
      const i = hit.id;
      return `<strong>${esc(f.ids[i])}</strong>${k3.map(k => `<div><span>${esc(k)}</span><b>${esc(fmtVal(k, f.values[k][i]))}</b> <small>${esc(t(`front3d.unit.${k}`))}</small></div>`).join("")}
        <div><span>${esc(t("front3d.tip.nc"))}</span><b>${esc(fmtInt(f.n_create[i]))}</b></div><div><span>${esc(t("front3d.tip.nu"))}</span><b>${esc(fmtInt(f.n_upgrade[i]))}</b></div>
        <div><span>${esc(t("front3d.tip.served"))}</span><b>${esc(fmtInt(f.served[i]))}</b></div>`;
    }
    if (hit.obj.userData.kind === "cross") {
      const c = S.cross, i = hit.id;
      return `<strong>${esc(t("front3d.tip.cross"))} · ${esc(c.ids[i] || "")}</strong>${k3.map(k => `<div><span>${esc(k)}</span><b>${esc(fmtVal(k, c.values[k][i]))}</b></div>`).join("")}`;
    }
    const b = hit.obj.userData.base;
    return `<strong>${esc(t("front3d.tip.base"))} · ${esc(b.model)}</strong>${k3.map(k => `<div><span>${esc(k)}</span><b>${esc(fmtVal(k, b.objectives[k]))}</b></div>`).join("")}
      <div><span>${esc(t("front3d.tip.status"))}</span><b>${esc(b.status === "not_proven" ? t("front3d.status.not_proven") : String(b.status || ""))}</b></div>`;
  }
  let hoverRaf = 0, hoverEv = null;
  function onHover(e) {
    hoverEv = e; if (hoverRaf) return;
    hoverRaf = requestAnimationFrame(() => {
      hoverRaf = 0; if (!V || !root) return;
      const tip = root.querySelector(".f3-tip"); const hit = V.pickAt(hoverEv.clientX, hoverEv.clientY);
      if (!hit) { tip.hidden = true; V.canvas.style.cursor = ""; return; }
      const r = V.host.getBoundingClientRect();
      tip.innerHTML = tipHtml(hit); tip.hidden = false;
      const x = hoverEv.clientX - r.left, y = hoverEv.clientY - r.top;
      tip.style.left = `${Math.min(x + 14, r.width - tip.offsetWidth - 6)}px`; tip.style.top = `${Math.max(6, Math.min(y + 14, r.height - tip.offsetHeight - 6))}px`;
      V.canvas.style.cursor = hit.obj.userData.kind === "front" ? "pointer" : "";
    });
  }
  async function onClick(e) {
    if (!V) return; const hit = V.pickAt(e.clientX, e.clientY);
    if (!hit || hit.obj.userData.kind !== "front") return;
    const sid = S.front.ids[hit.id];
    try {
      const p = await ext.api(`${API}/portfolio?${new URLSearchParams({ run_id: S.runId, solution_id: sid })}`);
      S.current = sid; placeRing(); paintInfo();
      ext.emit("portfolio", { run_id: S.runId, solution_id: sid, candidate_ids: p.candidate_ids });
      ext.toast(t("front3d.sent", { sid, n: p.candidate_ids.length }));
    } catch (err) { ext.toast(t("ext.error", { msg: err.message })); }
  }

  /* ---------- data ---------- */
  async function loadRuns() {
    try {
      const r = await ext.api("/api/v1/ext/decide/runs");
      S.runs = (r.runs || []).filter(x => x.assembled && !x.superseded || x.preferred);
      if (!S.runId) S.runId = r.default_run_id || (S.runs[0] && S.runs[0].run_id);
    } catch (e) { S.error = e.message; }
  }
  const isOpen = () => !!(panelApi && panelApi.el && !panelApi.el.hidden);
  async function loadFront() {
    if (!S.runId) { render(); return; }
    const req = ++S.req; S.loading = true; S.error = null; S.member = null; render(); if (panelApi) panelApi.busy(true);
    try {
      const q = new URLSearchParams({ run_id: S.runId });
      const [f, b] = await Promise.all([ext.api(`${API}/front?${q}`), ext.api(`/api/v1/ext/decide/baselines?${q}`).catch(() => null)]);
      if (req !== S.req) return;
      S.front = f; S.baselines = b ? b.baselines : null; S.cross = null;
      if (panelApi) panelApi.setProvenance(f.provenance);
      if (S.cand) await loadMember();
      if (S.showCross) await loadCross();
    } catch (e) { if (req === S.req) { S.front = null; S.error = e.message; } }
    finally {
      // a panel closed mid-load (S.req bumped on panel-close) must not get a new WebGL renderer
      if (req === S.req) { S.loading = false; if (panelApi) panelApi.busy(false); render(); if (isOpen()) { ensureViewer(); if (V) buildScene(); } }
    }
  }
  async function loadCross() {
    if (S.cross || !S.runId) return;
    try { S.cross = await ext.api(`${API}/cross?${new URLSearchParams({ run_id: S.runId })}`); } catch (_) { S.cross = { available: false }; }
  }
  async function loadMember() {
    if (!S.cand) { S.member = null; return; }
    try { S.member = await ext.api(`${API}/membership?${new URLSearchParams({ run_id: S.runId, candidate_id: S.cand })}`); }
    catch (e) { S.member = null; ext.toast(t("ext.error", { msg: e.message })); }
  }

  /* ---------- UI ---------- */
  function ensureViewer() {
    if (V || !root || !S.front) return;
    const host = root.querySelector(".f3-view"); if (!host) return;
    try { V = createViewer(host); V.onFrame = onFrame; V.onHover = onHover; V.onClick = onClick; V.onLeave = () => { const tip = root && root.querySelector(".f3-tip"); if (tip) tip.hidden = true; }; }
    catch (_) { V = null; const m = root.querySelector(".f3-msg"); if (m) { m.hidden = false; m.textContent = t("front3d.no_webgl"); } }
  }
  function legendHtml() {
    const f = S.front; if (!f) return "";
    if (S.color === "cand") {
      if (!S.member) return "";
      return `<span class="f3-chip"><i style="background:${COL_IN}"></i>${esc(t("front3d.in"))}</span><span class="f3-chip"><i style="background:${COL_OUT}"></i>${esc(t("front3d.out"))}</span>`;
    }
    let lo, hi, label;
    if (S.color === "nc" || S.color === "nu") { const a = S.color === "nc" ? f.n_create : f.n_upgrade; lo = fmtInt(Math.min(...a)); hi = fmtInt(Math.max(...a)); label = t(`front3d.color.${S.color}`); }
    else { const k = fourth(); lo = fmtVal(k, objMeta(k).min); hi = fmtVal(k, objMeta(k).max); label = `${t(`front3d.obj.${k}`)} (${t(`front3d.unit.${k}`)})`; }
    return `<span>${esc(label)}</span><span class="f3-ramp-lab">${esc(lo)}</span><span class="f3-ramp" style="background:linear-gradient(90deg,${RAMP.join(",")})"></span><span class="f3-ramp-lab">${esc(hi)}</span>`;
  }
  function paintInfo() {
    if (!root) return;
    const el = root.querySelector(".f3-info"); if (!el) return;
    const f = S.front; if (!f) { el.innerHTML = ""; return; }
    const nServed = f.served.filter(x => x !== null).length;
    const notes = [];
    if (S.size === "served") notes.push(t("front3d.size_note", { n: fmtInt(nServed) }));
    if (S.color === "cand" && S.member) notes.push(S.member.n ? t("front3d.cand_share", { id: S.member.candidate_id, n: fmtInt(S.member.n), p: (S.member.share * 100).toLocaleString(locale(), { maximumFractionDigits: 1 }) }) : t("front3d.cand_none", { id: S.member.candidate_id }));
    if (S.showCross) notes.push(S.cross && S.cross.available ? t("front3d.cross_note", { n: fmtInt(S.cross.n), run: S.cross.source_run_id || "" }) : (S.cross ? t("front3d.cross_na") : t("ext.loading")));
    if (S.showBase && S.baselines) { const drawn = S.baselines.filter(b => b.has_objectives).length; notes.push(t("front3d.base_note", { n: drawn, m: S.baselines.length - drawn })); }
    if (S.current) notes.push(t("front3d.current", { sid: S.current }));
    el.innerHTML = `<div class="f3-legend" aria-label="${esc(t("front3d.legend"))}">${legendHtml()}</div>${notes.map(n => `<p class="f3-small">${esc(n)}</p>`).join("")}`;
  }
  function render() {
    if (!root) return;
    const f = S.front;
    const opt = (k, sel) => KEYS.map(x => `<option value="${x}"${x === sel ? " selected" : ""}>${esc(t(`front3d.obj.${x}`))}</option>`).join("");
    const runOpts = S.runs.map(r => `<option value="${esc(r.run_id)}"${r.run_id === S.runId ? " selected" : ""}>${esc((r.mode ? t(`front3d.mode.${r.mode}`) + " · " : "") + r.run_id + (r.solution_count ? ` (${r.solution_count})` : ""))}</option>`).join("");
    const colorOpts = [["fourth", t("front3d.color.fourth", { k: fourth() })], ["nc", t("front3d.color.nc")], ["nu", t("front3d.color.nu")], ["cand", t("front3d.color.cand")]]
      .map(([k, l]) => `<option value="${k}"${k === S.color ? " selected" : ""}>${esc(l)}</option>`).join("");
    const top = `
      <div class="f3-bar">
        <label class="f3-field f3-run"><span>${esc(t("front3d.run"))}</span><select class="f3-runsel">${runOpts}</select></label>
        <div class="f3-axes">${["x", "y", "z"].map((a, i) => `<label class="f3-field"><span>${esc(t(`front3d.axis.${a}`))}</span><select data-axis="${i}">${opt(a, S.axes[i])}</select></label>`).join("")}</div>
      </div>
      <div class="f3-bar">
        <label class="f3-field"><span>${esc(t("front3d.color"))}</span><select class="f3-color">${colorOpts}</select></label>
        <label class="f3-field"${S.color === "cand" ? "" : " hidden"}><span>${esc(t("front3d.cand"))}</span><span class="f3-row"><input type="text" class="f3-cand" value="${esc(S.cand)}" placeholder="${esc(t("front3d.cand_ph"))}" spellcheck="false" autocomplete="off"><button type="button" class="f3-btn primary" data-f3="cand">${esc(t("front3d.cand_apply"))}</button></span></label>
        <label class="f3-field"><span>${esc(t("front3d.size"))}</span><select class="f3-size"><option value="served"${S.size === "served" ? " selected" : ""}>${esc(t("front3d.size.served"))}</option><option value="fixed"${S.size === "fixed" ? " selected" : ""}>${esc(t("front3d.size.fixed"))}</option></select></label>
        <label class="f3-check"><input type="checkbox" class="f3-cross"${S.showCross ? " checked" : ""}> ${esc(t("front3d.cross"))}</label>
        <label class="f3-check"><input type="checkbox" class="f3-base"${S.showBase ? " checked" : ""}> ${esc(t("front3d.baselines"))}</label>
      </div>
      ${S.loading ? `<p class="f3-note">${esc(t("front3d.loading"))}</p>` : ""}${S.error ? `<p class="f3-err">${esc(t("ext.error", { msg: S.error }))}</p>` : ""}
      ${f ? `<p class="f3-small">${esc(t("front3d.n", { n: fmtInt(f.n) }))} · ${esc(t("front3d.axes_note"))}</p>` : ""}`;
    const views = ["home", "top", "side_x", "side_z", "ideal"].map(k => `<button type="button" class="f3-btn" data-f3-view="${k}">${esc(t(`front3d.view.${k}`))}</button>`).join("");
    let stage = root.querySelector(".f3-stage");
    if (!stage) {
      root.innerHTML = `<div class="f3-top"></div><div class="f3-stage"><div class="f3-view" tabindex="0" role="img"></div><div class="f3-tip" hidden></div><p class="f3-msg" hidden></p></div><div class="f3-bottom"></div>`;
      stage = root.querySelector(".f3-stage");
    }
    root.querySelector(".f3-top").innerHTML = top;
    root.querySelector(".f3-bottom").innerHTML = `<div class="f3-views">${views}<button type="button" class="f3-btn" data-f3="png">${esc(t("front3d.snapshot"))}</button></div>
      <div class="f3-info"></div><p class="f3-small">${esc(t("front3d.hover_hint"))} ${esc(t("front3d.help"))}</p>`;
    stage.hidden = !f;
    root.querySelector(".f3-view").setAttribute("aria-label", t("front3d.viewport"));
    paintInfo();
    if (V) V.request();
  }
  function snapshot() {
    if (!V || !S.front) return;
    V.render();
    V.canvas.toBlob(b => { if (b) ext.download(`front3d_${S.runId}_${S.axes.join("")}.png`, b, "image/png"); }, "image/png");
  }
  function bind() {
    if (root) return;
    root = document.createElement("div"); root.className = "f3-root"; panelApi.body.appendChild(root);
    root.addEventListener("change", async ev => {
      const el = ev.target;
      if (el.classList.contains("f3-runsel")) { S.runId = el.value; S.current = null; loadFront(); return; }
      if (el.dataset.axis !== undefined) {
        const i = +el.dataset.axis, nv = el.value, j = S.axes.indexOf(nv);
        if (j >= 0 && j !== i) S.axes[j] = S.axes[i]; // swap keeps the three axes distinct
        S.axes[i] = nv; render(); if (V) buildScene(); return;
      }
      if (el.classList.contains("f3-color")) { S.color = el.value; if (S.color === "cand" && S.cand && !S.member) await loadMember(); render(); if (V) buildScene(); return; }
      if (el.classList.contains("f3-size")) { S.size = el.value; paintInfo(); if (V) buildScene(); return; }
      if (el.classList.contains("f3-cross")) { S.showCross = el.checked; paintInfo(); if (S.showCross) await loadCross(); paintInfo(); if (V) buildScene(); return; }
      if (el.classList.contains("f3-base")) { S.showBase = el.checked; paintInfo(); if (V) buildScene(); }
    });
    root.addEventListener("click", async ev => {
      const btn = ev.target.closest("button"); if (!btn) return;
      if (btn.dataset.f3View) { setView(btn.dataset.f3View); return; }
      if (btn.dataset.f3 === "cand") { S.cand = root.querySelector(".f3-cand").value.trim().toUpperCase(); await loadMember(); paintInfo(); if (V) buildScene(); }
      else if (btn.dataset.f3 === "png") snapshot();
    });
    root.addEventListener("keydown", ev => { if (ev.key === "Enter" && ev.target.classList.contains("f3-cand")) { ev.preventDefault(); root.querySelector("[data-f3=cand]").click(); } });
  }

  ext.on("portfolio", d => {
    if (!d || !d.solution_id) return;
    if (d.run_id && S.runId && d.run_id !== S.runId) return;
    S.current = String(d.solution_id); placeRing(); paintInfo();
  });
  ext.on("lang", () => { if (root) { render(); if (V) buildScene(); } });
  ext.on("theme", () => { if (V) { V.theme(); buildScene(); } });
  ext.on("panel-close", id => {
    if (id !== ID) return;
    if (S.loading) { S.req++; S.loading = false; S.front = null; if (panelApi) panelApi.busy(false); } // reopen reloads
    const tip = root && root.querySelector(".f3-tip"); if (tip) tip.hidden = true; destroyViewer();
  });

  async function open() {
    panelApi = ext.panel(ID, { titleKey: "front3d.title", icon: "◭", wide: true });
    panelApi.el.classList.add("f3-panel");
    bind(); panelApi.show(); render();
    if (!S.runs.length) await loadRuns();
    if (!S.front) loadFront();
    else { render(); ensureViewer(); if (V) buildScene(); }
  }

  /** Read-only diagnostics for the visual check. */
  window.PARETIZ_FRONT3D = Object.freeze({
    stats: () => ({ open: !!V, memory: V ? { ...V.renderer.info.memory } : null, render: V ? { ...V.renderer.info.render } : null,
      lastDispose: S.lastDispose, buildMs: S.buildMs, placed: S.placed || 0, run: S.runId, axes: S.axes.slice(), current: S.current }),
    bench: (frames = 60) => {
      if (!V) return null;
      const gl = V.renderer.getContext(), px = new Uint8Array(4), t0 = performance.now();
      for (let i = 0; i < frames; i++) { V.orbit.theta += 0.01; V.applyCamera(); V.renderer.render(V.scene, V.camera); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); }
      const ms = (performance.now() - t0) / frames; return { ms_per_frame: Math.round(ms * 10) / 10, fps: Math.round(1000 / ms) };
    },
    view: k => setView(k),
    rotate: (dTheta, dPhi) => { if (V) { V.orbit.theta += dTheta || 0; V.orbit.phi += dPhi || 0; V.request(); } }
  });

  ext.register({ id: ID, icon: "◭", titleKey: "front3d.title", subtitleKey: "front3d.subtitle",
    keywords: ["pareto", "cephe", "front", "3b", "3d", "amaç", "objective", "portföy", "portfolio", "ödünleşim", "trade-off"], open });
})();
