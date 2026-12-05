/* PARETİZ ext module: webgis — OGC API connection + share/permalink/QR/embed, command palette (Ctrl/Cmd+K),
 * export bundle (GeoJSON · CSV · GeoPackage), onboarding tour, presentation mode (#present=1) and PWA manifest link.
 * Restores state only through public behaviour: DOM inputs + their change events, ?mahalle= and ext.open(). */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P) return;

  /* ---------- earliest: capture the permalink hash before app.js rewrites it to #<module> ---------- */
  // With a warm cache app.js may already have replaced the hash with "#<module>" before this script runs;
  // the navigation timing entry still holds the URL the page was opened with.
  const INITIAL_HASH = (() => {
    const live = location.hash || "";
    if (/(^#|&)(v=1|present=1)(&|$)/.test(live)) return live;
    try { const nav = performance.getEntriesByType("navigation")[0]; const h = nav ? new URL(nav.name).hash : ""; if (/(^#|&)(v=1|present=1)(&|$)/.test(h)) return h; } catch (_) { /* no timing entry */ }
    return live;
  })();
  const parseHash = hash => { const out = {}; String(hash || "").replace(/^#/, "").split("&").forEach(part => { if (!part) return; const i = part.indexOf("="); const k = decodeURIComponent(i < 0 ? part : part.slice(0, i)); out[k] = i < 0 ? "" : decodeURIComponent(part.slice(i + 1)); }); return out; };
  const INITIAL = parseHash(INITIAL_HASH);
  const IS_PERMALINK = INITIAL.v === "1";
  const lsGet = key => { try { return localStorage.getItem(key); } catch (_) { return null; } };
  const lsSet = (key, value) => { try { localStorage.setItem(key, value); } catch (_) { /* private mode */ } };
  if (INITIAL.present === "1") document.documentElement.classList.add("webgis-present");
  // ?mahalle= is app.js's own selection contract; seed it from the permalink before the picker is populated.
  if (IS_PERMALINK && INITIAL.u) { try { const url = new URL(location.href); if (!url.searchParams.get("mahalle")) { url.searchParams.set("mahalle", INITIAL.u); history.replaceState(history.state, "", url); } } catch (_) { /* ignore */ } }

  const STRINGS = {
    tr: {
      "webgis.share.title": "Bağlan / Paylaş",
      "webgis.share.subtitle": "OGC API, kalıcı bağlantı, QR, gömme",
      "webgis.export.title": "Dışa aktarım paketi",
      "webgis.export.subtitle": "GeoJSON · CSV · GeoPackage",
      "webgis.palette.title": "Komut paleti",
      "webgis.palette.subtitle": "Mahalle, aday, araç ve eylem ara (Ctrl+K)",
      "webgis.palette.placeholder": "Mahalle, aday kimliği, araç veya eylem ara…",
      "webgis.palette.label": "Komut paleti araması",
      "webgis.palette.empty": "Sonuç yok",
      "webgis.palette.hint": "↑↓ gez · Enter seç · Esc kapat",
      "webgis.palette.loading_index": "Arama dizini yükleniyor…",
      "webgis.palette.button": "Ara",
      "webgis.palette.count": "{n} sonuç",
      "webgis.group.action": "Eylem",
      "webgis.group.tool": "Araç",
      "webgis.group.basemap": "Altlık",
      "webgis.group.layer": "Katman",
      "webgis.group.module": "Görev",
      "webgis.group.mahalle": "Mahalle",
      "webgis.group.candidate": "Aday",
      "webgis.kind.create": "Oluştur",
      "webgis.kind.upgrade": "İyileştir",
      "webgis.kind.protect": "Koru",
      "webgis.kind.connect": "Bağla",
      "webgis.act.share": "Bağlantı ve paylaşım panelini aç",
      "webgis.act.export": "Dışa aktarım paketini aç",
      "webgis.act.copy_permalink": "Bu görünümün kalıcı bağlantısını kopyala",
      "webgis.act.copy_ogc": "OGC API adresini kopyala",
      "webgis.act.present_on": "Sunum modunu aç",
      "webgis.act.present_off": "Sunum modundan çık",
      "webgis.act.tour": "Tanıtım turunu yeniden oynat",
      "webgis.act.theme": "Açık / koyu tema",
      "webgis.act.lang": "Dili değiştir (English)",
      "webgis.act.shortcuts": "Klavye kısayolları",
      "webgis.act.home": "Başlangıç görünümüne dön",
      "webgis.act.layer_on": "Göster: {name}",
      "webgis.act.layer_off": "Gizle: {name}",
      "webgis.ogc.heading": "OGC API – Features",
      "webgis.ogc.lead": "QGIS, ArcGIS Pro ve GDAL bu adrese doğrudan bağlanır (salt-okunur, CRS84; analitik kopya EPSG:5253).",
      "webgis.ogc.copy": "Kopyala",
      "webgis.ogc.copied": "Panoya kopyalandı",
      "webgis.ogc.copy_failed": "Kopyalanamadı; metni seçip elle kopyalayın.",
      "webgis.ogc.qgis_heading": "QGIS'te aç",
      "webgis.ogc.qgis_1": "Katman ▸ Katman Ekle ▸ WFS / OGC API – Features Katmanı Ekle.",
      "webgis.ogc.qgis_2": "Yeni ▸ Ad: PARETİZ; URL alanına yukarıdaki adresi yapıştırın.",
      "webgis.ogc.qgis_3": "WFS Sürümü: OGC API – Features seçin ▸ Tamam.",
      "webgis.ogc.qgis_4": "Bağlan ▸ koleksiyonu seçin (ör. mahalle) ▸ Ekle. Büyük katmanlarda \"Yalnız görünür alandaki nesneleri getir\" seçeneğini açın.",
      "webgis.ogc.qgis_auth": "Sunucu PARETIZ_AUTH_FILE ile çalışıyorsa bağlantıda Kimlik Doğrulama ▸ Temel (Basic) yapılandırması ekleyin; aksi hâlde yalnız bu makine erişebilir.",
      "webgis.ogc.arcgis": "ArcGIS Pro: Ekle ▸ Bağlantılar ▸ Sunucu ▸ Yeni OGC API Sunucusu ▸ aynı URL.",
      "webgis.ogc.gdal": "GDAL / ogr2ogr:",
      "webgis.ogc.collections": "Koleksiyonlar",
      "webgis.ogc.items_url": "Nesne adresi",
      "webgis.ogc.loading": "Koleksiyonlar okunuyor…",
      "webgis.ogc.final": "Nihai koşu",
      "webgis.ogc.exploratory": "Keşifsel",
      "webgis.perma.heading": "Bu görünümün kalıcı bağlantısı",
      "webgis.perma.lead": "Merkez, yakınlık, eğim, yön, altlık, görünür katmanlar, seçili mahalle ve açık araç bağlantıya yazılır.",
      "webgis.perma.qr": "Kalıcı bağlantının QR kodu",
      "webgis.perma.qr_too_long": "Bağlantı QR kodu için çok uzun; daha az katman açın.",
      "webgis.perma.update_address": "Adres çubuğuna yaz",
      "webgis.perma.download_qr": "QR (SVG) indir",
      "webgis.embed.heading": "Sunum modu ve gömme",
      "webgis.embed.lead": "Sunum modu yan panelleri gizler; harita ve lejant kalır. Gömme kodu salt-okunur sunum görünümünü açar.",
      "webgis.embed.present": "Sunum modunu aç",
      "webgis.embed.frame_note": "Not: sunucu şu an X-Frame-Options: DENY ve frame-ancestors 'none' gönderiyor; başka bir sayfaya gömmek için bu başlıkların izin verilen kaynakla güncellenmesi gerekir. Yeni sekmede açmak her zaman çalışır.",
      "webgis.embed.iframe_title": "PARETİZ sunum görünümü",
      "webgis.present.exit": "Sunumdan çık",
      "webgis.present.on": "Sunum modu açık · çıkmak için Esc",
      "webgis.export.lead": "Analitik katmanları indirin. GeoPackage iki katman içerir: EPSG:5253 analitik kopya + EPSG:4326 web kopyası (tek geometri sütunu).",
      "webgis.export.view_only": "Yalnız görünür harita alanı",
      "webgis.export.selected": "Seçilenleri indir",
      "webgis.export.format": "Biçim",
      "webgis.export.none_selected": "Önce en az bir koleksiyon seçin.",
      "webgis.export.started": "{name} indiriliyor…",
      "webgis.export.done": "{name} indirildi ({size})",
      "webgis.export.failed": "{name} indirilemedi: {msg}",
      "webgis.export.slow_note": "H3 ve büyük koleksiyonlar ilk istekte birkaç saniye hazırlanır.",
      "webgis.export.collection": "Koleksiyon",
      "webgis.tour.step": "{i} / {n}",
      "webgis.tour.next": "İleri",
      "webgis.tour.prev": "Geri",
      "webgis.tour.skip": "Turu kapat",
      "webgis.tour.done": "Bitir",
      "webgis.tour.label": "Tanıtım turu",
      "webgis.tour.hub.title": "Araç merkezi",
      "webgis.tour.hub.body": "Mekânsal analiz ve CBS araçları buradan açılır; Gelişmiş CBS grubunda Bağlan / Paylaş ve Dışa aktarım da vardır.",
      "webgis.tour.layers.title": "Katmanlar",
      "webgis.tour.layers.body": "Mahalle, park, yol ve risk katmanlarını açıp kapatın; ↓ düğmesi görünür alanı GeoJSON olarak indirir.",
      "webgis.tour.tools.title": "Harita araçları",
      "webgis.tour.tools.body": "Başlangıç görünümü, yakınlık, 3B eğim, pusula ve EPSG:5253 metrik ölçüm.",
      "webgis.tour.modules.title": "Karar görevleri",
      "webgis.tour.modules.body": "Keşfet, Teşhis, Üret, Karşılaştır, Doğrula — Alt+1…5 ile de geçilir.",
      "webgis.tour.final.title": "Nihai koşular",
      "webgis.tour.final.body": "Yayımlanmış paretiz_core koşularının durumu; yalnız kapıları geçen koşular tez sonucudur.",
      "webgis.tour.palette.title": "Komut paleti",
      "webgis.tour.palette.body": "Ctrl+K (Mac: ⌘K) ile mahalle, aday, araç ve eylemleri arayın; turu buradan yeniden oynatabilirsiniz.",
      "webgis.shortcut.palette": "Komut paleti: mahalle, aday, araç, eylem ara",
      "webgis.restore.done": "Kalıcı bağlantıdaki görünüm geri yüklendi"
    },
    en: {
      "webgis.share.title": "Connect / Share",
      "webgis.share.subtitle": "OGC API, permalink, QR, embed",
      "webgis.export.title": "Export bundle",
      "webgis.export.subtitle": "GeoJSON · CSV · GeoPackage",
      "webgis.palette.title": "Command palette",
      "webgis.palette.subtitle": "Search neighbourhoods, candidates, tools and actions (Ctrl+K)",
      "webgis.palette.placeholder": "Search neighbourhood, candidate id, tool or action…",
      "webgis.palette.label": "Command palette search",
      "webgis.palette.empty": "No results",
      "webgis.palette.hint": "↑↓ move · Enter select · Esc close",
      "webgis.palette.loading_index": "Loading search index…",
      "webgis.palette.button": "Search",
      "webgis.palette.count": "{n} results",
      "webgis.group.action": "Action",
      "webgis.group.tool": "Tool",
      "webgis.group.basemap": "Basemap",
      "webgis.group.layer": "Layer",
      "webgis.group.module": "Task",
      "webgis.group.mahalle": "Neighbourhood",
      "webgis.group.candidate": "Candidate",
      "webgis.kind.create": "Create",
      "webgis.kind.upgrade": "Upgrade",
      "webgis.kind.protect": "Protect",
      "webgis.kind.connect": "Connect",
      "webgis.act.share": "Open the connect and share panel",
      "webgis.act.export": "Open the export bundle",
      "webgis.act.copy_permalink": "Copy a permalink to this view",
      "webgis.act.copy_ogc": "Copy the OGC API address",
      "webgis.act.present_on": "Enter presentation mode",
      "webgis.act.present_off": "Leave presentation mode",
      "webgis.act.tour": "Replay the onboarding tour",
      "webgis.act.theme": "Light / dark theme",
      "webgis.act.lang": "Switch language (Türkçe)",
      "webgis.act.shortcuts": "Keyboard shortcuts",
      "webgis.act.home": "Back to the start view",
      "webgis.act.layer_on": "Show: {name}",
      "webgis.act.layer_off": "Hide: {name}",
      "webgis.ogc.heading": "OGC API – Features",
      "webgis.ogc.lead": "QGIS, ArcGIS Pro and GDAL connect to this address directly (read-only, CRS84; analytic copy EPSG:5253).",
      "webgis.ogc.copy": "Copy",
      "webgis.ogc.copied": "Copied to clipboard",
      "webgis.ogc.copy_failed": "Could not copy; select the text and copy it manually.",
      "webgis.ogc.qgis_heading": "Open in QGIS",
      "webgis.ogc.qgis_1": "Layer ▸ Add Layer ▸ Add WFS / OGC API – Features Layer.",
      "webgis.ogc.qgis_2": "New ▸ Name: PARETİZ; paste the address above into URL.",
      "webgis.ogc.qgis_3": "WFS Version: choose OGC API – Features ▸ OK.",
      "webgis.ogc.qgis_4": "Connect ▸ pick a collection (e.g. mahalle) ▸ Add. For large layers tick \"Only request features overlapping the view extent\".",
      "webgis.ogc.qgis_auth": "If the server runs with PARETIZ_AUTH_FILE, add an Authentication ▸ Basic configuration to the connection; otherwise only this machine can connect.",
      "webgis.ogc.arcgis": "ArcGIS Pro: Insert ▸ Connections ▸ Server ▸ New OGC API Server ▸ same URL.",
      "webgis.ogc.gdal": "GDAL / ogr2ogr:",
      "webgis.ogc.collections": "Collections",
      "webgis.ogc.items_url": "Items address",
      "webgis.ogc.loading": "Reading collections…",
      "webgis.ogc.final": "Final run",
      "webgis.ogc.exploratory": "Exploratory",
      "webgis.perma.heading": "Permalink to this view",
      "webgis.perma.lead": "Centre, zoom, pitch, bearing, basemap, visible layers, selected neighbourhood and open tool are written into the link.",
      "webgis.perma.qr": "QR code of the permalink",
      "webgis.perma.qr_too_long": "The link is too long for a QR code; turn off some layers.",
      "webgis.perma.update_address": "Write to address bar",
      "webgis.perma.download_qr": "Download QR (SVG)",
      "webgis.embed.heading": "Presentation mode and embedding",
      "webgis.embed.lead": "Presentation mode hides the side rails and keeps the map and legend. The embed code opens the read-only presentation view.",
      "webgis.embed.present": "Enter presentation mode",
      "webgis.embed.frame_note": "Note: the server currently sends X-Frame-Options: DENY and frame-ancestors 'none'; embedding in another page needs these headers updated with the allowed origin. Opening in a new tab always works.",
      "webgis.embed.iframe_title": "PARETİZ presentation view",
      "webgis.present.exit": "Leave presentation",
      "webgis.present.on": "Presentation mode on · Esc to leave",
      "webgis.export.lead": "Download the analytic layers. The GeoPackage holds two layers: the EPSG:5253 analytic copy + the EPSG:4326 web copy (single geometry column).",
      "webgis.export.view_only": "Visible map area only",
      "webgis.export.selected": "Download selected",
      "webgis.export.format": "Format",
      "webgis.export.none_selected": "Select at least one collection first.",
      "webgis.export.started": "Downloading {name}…",
      "webgis.export.done": "{name} downloaded ({size})",
      "webgis.export.failed": "{name} could not be downloaded: {msg}",
      "webgis.export.slow_note": "H3 and large collections take a few seconds to prepare on the first request.",
      "webgis.export.collection": "Collection",
      "webgis.tour.step": "{i} / {n}",
      "webgis.tour.next": "Next",
      "webgis.tour.prev": "Back",
      "webgis.tour.skip": "Close tour",
      "webgis.tour.done": "Finish",
      "webgis.tour.label": "Onboarding tour",
      "webgis.tour.hub.title": "Tool hub",
      "webgis.tour.hub.body": "Spatial analysis and GIS tools open here; the Advanced GIS group also holds Connect / Share and Export.",
      "webgis.tour.layers.title": "Layers",
      "webgis.tour.layers.body": "Switch neighbourhood, park, road and risk layers on and off; the ↓ button downloads the visible area as GeoJSON.",
      "webgis.tour.tools.title": "Map tools",
      "webgis.tour.tools.body": "Start view, zoom, 3D pitch, compass and EPSG:5253 metric measurement.",
      "webgis.tour.modules.title": "Decision tasks",
      "webgis.tour.modules.body": "Explore, Diagnose, Generate, Compare, Validate — also reachable with Alt+1…5.",
      "webgis.tour.final.title": "Final runs",
      "webgis.tour.final.body": "Status of published paretiz_core runs; only runs that pass the gates are thesis results.",
      "webgis.tour.palette.title": "Command palette",
      "webgis.tour.palette.body": "Press Ctrl+K (Mac: ⌘K) to search neighbourhoods, candidates, tools and actions; replay this tour from there.",
      "webgis.shortcut.palette": "Command palette: search neighbourhoods, candidates, tools, actions",
      "webgis.restore.done": "View restored from the permalink"
    }
  };

  const OGC_PATH = "/api/v1/ext/ogc";
  const TOUR_KEY = "paretiz_webgis_tour_done";
  const t = (key, params) => P.t(key, params);
  const esc = v => P.escapeHtml(v);
  const isTyping = el => !!el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
  const $ = sel => document.querySelector(sel);
  const ogcUrl = () => `${location.origin}${OGC_PATH}`;
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  async function waitFor(fn, timeout = 20000, step = 200) { const end = Date.now() + timeout; for (;;) { let v = null; try { v = fn(); } catch (_) { v = null; } if (v) return v; if (Date.now() > end) return null; await sleep(step); } }
  const fold = s => String(s ?? "").toLocaleLowerCase("tr-TR").replace(/[ıİ]/g, "i").replace(/ğ/g, "g").replace(/ü/g, "u").replace(/ş/g, "s").replace(/ö/g, "o").replace(/ç/g, "c").normalize("NFD").replace(/[̀-ͯ]/g, "");
  const fmtBytes = n => n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} kB`;

  async function copyText(text) {
    try { await navigator.clipboard.writeText(text); P.ext.toast(t("webgis.ogc.copied")); return true; }
    catch (_) {
      const ta = document.createElement("textarea"); ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0"; document.body.appendChild(ta); ta.select();
      let ok = false; try { ok = document.execCommand("copy"); } catch (_) { ok = false; }
      ta.remove(); P.ext.toast(t(ok ? "webgis.ogc.copied" : "webgis.ogc.copy_failed")); return ok;
    }
  }

  /* ================================================================== QR (byte mode, ECC M→L, v1–40) */
  const QR = (() => {
    const ECC = { L: [-1, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28, 28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30],
      M: [-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28] };
    const BLOCKS = { L: [-1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25],
      M: [-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49] };
    const FORMAT = { L: 1, M: 0 };
    const rawModules = v => { let r = (16 * v + 128) * v + 64; if (v >= 2) { const n = Math.floor(v / 7) + 2; r -= (25 * n - 10) * n - 55; if (v >= 7) r -= 36; } return r; };
    const dataCodewords = (v, e) => Math.floor(rawModules(v) / 8) - ECC[e][v] * BLOCKS[e][v];
    const gmul = (x, y) => { let z = 0; for (let i = 7; i >= 0; i--) { z = (z << 1) ^ ((z >>> 7) * 0x11d); z ^= ((y >>> i) & 1) * x; } return z & 0xff; };
    const rsDivisor = deg => { const r = new Array(deg - 1).fill(0); r.push(1); let root = 1; for (let i = 0; i < deg; i++) { for (let j = 0; j < r.length; j++) { r[j] = gmul(r[j], root); if (j + 1 < r.length) r[j] ^= r[j + 1]; } root = gmul(root, 2); } return r; };
    const rsRemainder = (data, div) => { const r = div.map(() => 0); data.forEach(b => { const f = b ^ r.shift(); r.push(0); div.forEach((c, i) => { r[i] ^= gmul(c, f); }); }); return r; };
    const alignPos = v => { if (v === 1) return []; const n = Math.floor(v / 7) + 2, size = v * 4 + 17; const step = v === 32 ? 26 : Math.ceil((v * 4 + 4) / (n * 2 - 2)) * 2; const out = [6]; for (let p = size - 7; out.length < n; p -= step) out.splice(1, 0, p); return out; };

    function encode(text) {
      const bytes = Array.from(new TextEncoder().encode(text));
      let ver = 0, ecl = "M";
      for (const e of ["M", "L"]) { for (let v = 1; v <= 40; v++) { const cc = v < 10 ? 8 : 16; if (4 + cc + bytes.length * 8 <= dataCodewords(v, e) * 8) { ver = v; break; } } if (ver) { ecl = e; break; } }
      if (!ver) return null;
      const bits = []; const put = (val, len) => { for (let i = len - 1; i >= 0; i--) bits.push((val >>> i) & 1); };
      put(4, 4); put(bytes.length, ver < 10 ? 8 : 16); bytes.forEach(b => put(b, 8));
      const cap = dataCodewords(ver, ecl) * 8;
      put(0, Math.min(4, cap - bits.length)); put(0, (8 - bits.length % 8) % 8);
      for (let pad = 0xec; bits.length < cap; pad ^= 0xec ^ 0x11) put(pad, 8);
      const data = []; for (let i = 0; i < bits.length; i += 8) data.push(bits.slice(i, i + 8).reduce((a, b) => (a << 1) | b, 0));
      // ECC + interleave
      const nb = BLOCKS[ecl][ver], el = ECC[ecl][ver], raw = Math.floor(rawModules(ver) / 8), nShort = nb - raw % nb, shortLen = Math.floor(raw / nb);
      const div = rsDivisor(el), blocks = [];
      for (let i = 0, k = 0; i < nb; i++) { const d = data.slice(k, k + shortLen - el + (i < nShort ? 0 : 1)); k += d.length; const ecc = rsRemainder(d, div); if (i < nShort) d.push(0); blocks.push(d.concat(ecc)); }
      const words = []; for (let i = 0; i < blocks[0].length; i++) blocks.forEach((b, j) => { if (i !== shortLen - el || j >= nShort) words.push(b[i]); });
      // matrix
      const size = ver * 4 + 17, mod = Array.from({ length: size }, () => new Array(size).fill(false)), fn = Array.from({ length: size }, () => new Array(size).fill(false));
      const setF = (x, y, d) => { mod[y][x] = d; fn[y][x] = true; };
      for (let i = 0; i < size; i++) { setF(6, i, i % 2 === 0); setF(i, 6, i % 2 === 0); }
      const finder = (cx, cy) => { for (let dy = -4; dy <= 4; dy++) for (let dx = -4; dx <= 4; dx++) { const d = Math.max(Math.abs(dx), Math.abs(dy)), x = cx + dx, y = cy + dy; if (x >= 0 && x < size && y >= 0 && y < size) setF(x, y, d !== 2 && d !== 4); } };
      finder(3, 3); finder(size - 4, 3); finder(3, size - 4);
      const ap = alignPos(ver), last = ap.length - 1;
      ap.forEach((ax, i) => ap.forEach((ay, j) => { if ((i === 0 && j === 0) || (i === 0 && j === last) || (i === last && j === 0)) return; for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) setF(ax + dx, ay + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1); }));
      const drawFormat = mask => {
        const d = (FORMAT[ecl] << 3) | mask; let rem = d; for (let i = 0; i < 10; i++) rem = (rem << 1) ^ ((rem >>> 9) * 0x537);
        const b = ((d << 10) | rem) ^ 0x5412, bit = i => ((b >>> i) & 1) !== 0;
        for (let i = 0; i <= 5; i++) setF(8, i, bit(i));
        setF(8, 7, bit(6)); setF(8, 8, bit(7)); setF(7, 8, bit(8));
        for (let i = 9; i < 15; i++) setF(14 - i, 8, bit(i));
        for (let i = 0; i < 8; i++) setF(size - 1 - i, 8, bit(i));
        for (let i = 8; i < 15; i++) setF(8, size - 15 + i, bit(i));
        setF(8, size - 8, true);
      };
      drawFormat(0);
      if (ver >= 7) { let rem = ver; for (let i = 0; i < 12; i++) rem = (rem << 1) ^ ((rem >>> 11) * 0x1f25); const b = (ver << 12) | rem; for (let i = 0; i < 18; i++) { const bit = ((b >>> i) & 1) !== 0, a = size - 11 + i % 3, c = Math.floor(i / 3); setF(a, c, bit); setF(c, a, bit); } }
      // codewords (zig-zag)
      let bi = 0; const total = words.length * 8;
      for (let right = size - 1; right >= 1; right -= 2) { if (right === 6) right = 5; for (let vert = 0; vert < size; vert++) for (let j = 0; j < 2; j++) { const x = right - j, up = ((right + 1) & 2) === 0, y = up ? size - 1 - vert : vert; if (!fn[y][x] && bi < total) { mod[y][x] = ((words[bi >>> 3] >>> (7 - (bi & 7))) & 1) !== 0; bi++; } } }
      const maskFn = [(x, y) => (x + y) % 2 === 0, (x, y) => y % 2 === 0, x => x % 3 === 0, (x, y) => (x + y) % 3 === 0, (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0, (x, y) => (x * y) % 2 + (x * y) % 3 === 0, (x, y) => ((x * y) % 2 + (x * y) % 3) % 2 === 0, (x, y) => ((x + y) % 2 + (x * y) % 3) % 2 === 0];
      const applyMask = m => { for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (!fn[y][x] && maskFn[m](x, y)) mod[y][x] = !mod[y][x]; };
      const penalty = () => {
        let p = 0, dark = 0;
        for (let y = 0; y < size; y++) { let run = 1; for (let x = 1; x < size; x++) { if (mod[y][x] === mod[y][x - 1]) { run++; if (run === 5) p += 3; else if (run > 5) p++; } else run = 1; } }
        for (let x = 0; x < size; x++) { let run = 1; for (let y = 1; y < size; y++) { if (mod[y][x] === mod[y - 1][x]) { run++; if (run === 5) p += 3; else if (run > 5) p++; } else run = 1; } }
        for (let y = 0; y < size - 1; y++) for (let x = 0; x < size - 1; x++) { const c = mod[y][x]; if (c === mod[y][x + 1] && c === mod[y + 1][x] && c === mod[y + 1][x + 1]) p += 3; }
        const pat = [true, false, true, true, true, false, true];
        for (let y = 0; y < size; y++) for (let x = 0; x + 7 <= size; x++) { if (pat.every((v, k) => mod[y][x + k] === v)) { const before = x >= 4 && [1, 2, 3, 4].every(k => !mod[y][x - k]), after = x + 11 <= size && [7, 8, 9, 10].every(k => !mod[y][x + k]); if (before || after) p += 40; } }
        for (let x = 0; x < size; x++) for (let y = 0; y + 7 <= size; y++) { if (pat.every((v, k) => mod[y + k][x] === v)) { const before = y >= 4 && [1, 2, 3, 4].every(k => !mod[y - k][x]), after = y + 11 <= size && [7, 8, 9, 10].every(k => !mod[y + k][x]); if (before || after) p += 40; } }
        mod.forEach(row => row.forEach(c => { if (c) dark++; }));
        p += Math.floor(Math.abs(dark * 20 - size * size * 10) / (size * size)) * 10;
        return p;
      };
      let best = 0, bestP = Infinity;
      for (let m = 0; m < 8; m++) { applyMask(m); drawFormat(m); const pv = penalty(); if (pv < bestP) { bestP = pv; best = m; } applyMask(m); }
      applyMask(best); drawFormat(best);
      return { size, modules: mod, version: ver, ecl, mask: best };
    }
    function svg(text, { quiet = 4, title = "" } = {}) {
      const q = encode(text); if (!q) return null;
      const n = q.size + quiet * 2; let d = "";
      q.modules.forEach((row, y) => row.forEach((c, x) => { if (c) d += `M${x + quiet},${y + quiet}h1v1h-1z`; }));
      return { markup: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${n} ${n}" shape-rendering="crispEdges" role="img" aria-label="${esc(title)}"><rect width="${n}" height="${n}" fill="#fff"/><path d="${d}" fill="#111"/></svg>`, qr: q };
    }
    return { encode, svg };
  })();

  /* ================================================================== view state ⇄ permalink */
  let lastTool = null;
  function openToolId() {
    if (!lastTool) return null;
    const panel = document.getElementById(`extPanel-${lastTool}`);
    return panel && panel.hidden ? null : lastTool;
  }
  function captureState() {
    const s = { v: "1" };
    const m = P.ext.getMap();
    if (m) {
      const c = m.getCenter();
      s.c = `${c.lng.toFixed(5)},${c.lat.toFixed(5)}`; s.z = m.getZoom().toFixed(2); s.p = String(Math.round(m.getPitch())); s.b = String(Math.round(m.getBearing()));
    }
    const mod = $(".top-nav button.top-nav-active")?.dataset.module; if (mod) s.m = mod;
    const bm = document.querySelector("input[name=basemap]:checked")?.value; if (bm) s.bm = bm;
    const layerInputs = [...document.querySelectorAll("#layerList input[data-layer-id]")];
    if (layerInputs.length) s.l = layerInputs.filter(i => i.checked).map(i => i.dataset.layerId).join(",");
    const unit = new URLSearchParams(location.search).get("mahalle"); if (unit) s.u = unit;
    const tool = openToolId(); if (tool && tool !== "webgis-share") s.t = tool;
    return s;
  }
  function stateToHash(s) { return "#" + Object.entries(s).filter(([, v]) => v !== undefined && v !== null).map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(v).replace(/%2C/g, ",").replace(/%7C/g, "|")}`).join("&"); }
  function permalink(extra = {}) { return `${location.origin}${location.pathname}${stateToHash({ ...captureState(), ...extra })}`; }

  async function restoreFromPermalink(s) {
    await P.i18nReady;
    if (s.m) { const btn = await waitFor(() => document.querySelector(`.top-nav button[data-module="${CSS.escape(s.m)}"]`), 8000); if (btn && !btn.classList.contains("top-nav-active")) btn.click(); }
    const map = await new Promise(resolve => P.ext.whenMap(resolve));
    if (s.bm) { const input = document.querySelector(`input[name=basemap][value="${CSS.escape(s.bm)}"]`); if (input && !input.checked) { input.checked = true; input.dispatchEvent(new Event("change", { bubbles: true })); } }
    if (typeof s.l === "string") {
      const wanted = new Set(s.l.split(",").filter(Boolean));
      const inputs = await waitFor(() => { const list = [...document.querySelectorAll("#layerList input[data-layer-id]")]; return list.length ? list : null; }, 20000);
      (inputs || []).forEach(input => { const want = wanted.has(input.dataset.layerId); if (input.checked !== want && !input.disabled) { input.checked = want; input.dispatchEvent(new Event("change", { bubbles: true })); } });
    }
    if (s.u) {
      // Select the mahalle through the app's own picker (its change handler selects and flies there).
      const select = await waitFor(() => { const el = $("#mahalleSelect"); return el && [...el.options].some(o => o.value === s.u) ? el : null; }, 20000);
      if (select && select.value !== s.u) { select.value = s.u; select.dispatchEvent(new Event("change")); }
      if (select) { await sleep(150); await waitFor(() => !map.isMoving(), 4000, 100); }
    }
    if (s.c) {
      const [lng, lat] = s.c.split(",").map(Number), zoom = Number(s.z), pitch = Number(s.p), bearing = Number(s.b);
      if (Number.isFinite(lng) && Number.isFinite(lat)) map.jumpTo({ center: [lng, lat], ...(Number.isFinite(zoom) ? { zoom } : {}), ...(Number.isFinite(pitch) ? { pitch } : {}), ...(Number.isFinite(bearing) ? { bearing } : {}) });
    }
    if (s.t) { const ok = await waitFor(() => P.ext.listTools().some(x => x.id === s.t), 8000); if (ok) P.ext.open(s.t); }
    if (s.present !== "1") P.ext.toast(t("webgis.restore.done"));
  }

  /* ================================================================== presentation mode */
  let exitBtn = null;
  function setPresent(on) {
    document.documentElement.classList.toggle("webgis-present", !!on);
    if (on && !exitBtn) {
      exitBtn = document.createElement("button"); exitBtn.type = "button"; exitBtn.className = "webgis-present-exit"; exitBtn.id = "webgisPresentExit";
      exitBtn.addEventListener("click", () => setPresent(false));
      document.body.appendChild(exitBtn);
    }
    if (exitBtn) { exitBtn.hidden = !on; exitBtn.textContent = t("webgis.present.exit"); }
    const parts = location.hash.replace(/^#/, "").split("&").filter(part => part && part !== "present=1");
    if (on) parts.push("present=1");
    const nextHash = parts.length ? `#${parts.join("&")}` : "";
    if (nextHash !== location.hash) history.replaceState(history.state, "", `${location.pathname}${location.search}${nextHash}`);
    requestAnimationFrame(() => { const m = P.ext.getMap(); if (m) m.resize(); });
    if (on) P.ext.toast(t("webgis.present.on"), 1800);
  }
  // Esc leaves presentation mode unless a panel, dialog or the palette handles it first (they stop propagation).
  document.addEventListener("keydown", ev => { if (ev.key === "Escape" && document.documentElement.classList.contains("webgis-present") && !ev.defaultPrevented && !(paletteEl && !paletteEl.hidden) && !document.querySelector("dialog[open]")) setPresent(false); });
  window.addEventListener("hashchange", () => { const want = parseHash(location.hash).present === "1"; if (want !== document.documentElement.classList.contains("webgis-present")) setPresent(want); });

  /* ================================================================== search index */
  let indexPromise = null, searchIndex = null;
  function loadIndex() {
    if (!indexPromise) indexPromise = P.ext.api("/api/v1/ext/webgis/search-index").then(d => { searchIndex = d; return d; }).catch(() => { indexPromise = null; return null; });
    return indexPromise;
  }

  /* ================================================================== command palette */
  let paletteEl = null, paletteInput = null, paletteList = null, paletteItems = [], activeIdx = 0, paletteReturnFocus = null;
  function staticItems() {
    const items = [];
    const act = (id, label, run, kw = "") => items.push({ group: "action", id: `act-${id}`, label, kw, run });
    act("share", t("webgis.act.share"), () => P.ext.open("webgis-share"), "ogc qgis qr embed paylas share link");
    act("export", t("webgis.act.export"), () => P.ext.open("webgis-export"), "gpkg geopackage csv geojson indir download");
    act("perma", t("webgis.act.copy_permalink"), () => copyText(permalink()), "permalink baglanti url");
    act("ogc", t("webgis.act.copy_ogc"), () => copyText(ogcUrl()), "ogc api features wfs qgis arcgis gdal");
    const presentOn = document.documentElement.classList.contains("webgis-present");
    act("present", t(presentOn ? "webgis.act.present_off" : "webgis.act.present_on"), () => setPresent(!presentOn), "sunum presentation present");
    act("tour", t("webgis.act.tour"), () => startTour(), "tur tour onboarding yardim help");
    act("theme", t("webgis.act.theme"), () => $("#themeToggle")?.click(), "tema theme dark koyu");
    act("lang", t("webgis.act.lang"), () => $("#langToggle")?.click(), "dil language english turkce");
    act("shortcuts", t("webgis.act.shortcuts"), () => $("#shortcutsOpen")?.click(), "kisayol shortcuts keyboard");
    act("home", t("webgis.act.home"), () => $("#ctrlHome")?.click(), "home baslangic reset");
    P.ext.listTools().forEach(tool => items.push({ group: "tool", id: `tool-${tool.id}`, label: tool.title, sub: tool.subtitle, icon: tool.icon, kw: (tool.keywords || []).join(" "), run: () => P.ext.open(tool.id) }));
    document.querySelectorAll(".top-nav button[data-module]").forEach(btn => items.push({ group: "module", id: `mod-${btn.dataset.module}`, label: btn.querySelector("strong")?.textContent || btn.dataset.module, sub: btn.querySelector("small")?.textContent || "", run: () => btn.click() }));
    document.querySelectorAll("input[name=basemap]").forEach(input => items.push({ group: "basemap", id: `bm-${input.value}`, label: input.closest("label")?.querySelector(".bm-opt-name")?.textContent || input.value, kw: input.value, checked: input.checked, run: () => { input.checked = true; input.dispatchEvent(new Event("change", { bubbles: true })); } }));
    document.querySelectorAll("#layerList input[data-layer-id]").forEach(input => { if (input.disabled) return; const name = input.parentElement?.querySelector("span")?.textContent || input.dataset.layerId; items.push({ group: "layer", id: `layer-${input.dataset.layerId}`, label: t(input.checked ? "webgis.act.layer_off" : "webgis.act.layer_on", { name }), kw: input.dataset.layerId, run: () => { input.checked = !input.checked; input.dispatchEvent(new Event("change", { bubbles: true })); } }); });
    return items;
  }
  function dataItems() {
    const items = [];
    const opts = [...document.querySelectorAll("#mahalleSelect option")].filter(o => o.hasAttribute("value") && o.value);
    const seen = new Set();
    opts.forEach(o => { seen.add(o.value); const [ilce] = o.value.split("|"); items.push({ group: "mahalle", id: `mh-${o.value}`, label: o.textContent, sub: P.ext.districtName(ilce), kw: `${o.value} ${o.textContent}`, run: () => flyMahalle(o.value) }); });
    if (searchIndex) {
      (searchIndex.mahalle || []).forEach(r => { if (seen.has(r.id)) return; items.push({ group: "mahalle", id: `mh-${r.id}`, label: P.ext.titleTR(r.mahalle_key || r.id), sub: P.ext.districtName(r.ilce_key || ""), kw: r.id, run: () => flyMahalle(r.id, r.bbox) }); });
      (searchIndex.candidates || []).forEach(r => items.push({ group: "candidate", id: `cd-${r.id}`, label: r.id, sub: `${t(`webgis.kind.${r.kind}`)} · ${r.unit_id || ""}`, kw: `${r.kind} ${r.unit_id || ""}`, run: () => flyCandidate(r) }));
    }
    return items;
  }
  function flyMahalle(unitId, bbox) {
    const select = $("#mahalleSelect");
    const option = select && [...select.options].find(o => o.value === unitId);
    if (option) { select.value = unitId; select.dispatchEvent(new Event("change", { bubbles: true })); return; }
    const m = P.ext.getMap(); if (m && bbox) m.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { padding: 80, maxZoom: 16, duration: 650 });
  }
  async function flyCandidate(r) {
    const m = P.ext.getMap(); if (!m) { P.ext.toast(t("ext.map_not_ready")); return; }
    if (r.bbox) m.fitBounds([[r.bbox[0], r.bbox[1]], [r.bbox[2], r.bbox[3]]], { padding: 120, maxZoom: 17, duration: 650 });
    try {
      const feature = await P.ext.api(`${OGC_PATH}/collections/candidates-${encodeURIComponent(r.kind)}/items/${encodeURIComponent(r.id)}`);
      const fc = { type: "FeatureCollection", features: [{ type: "Feature", geometry: feature.geometry, properties: { id: r.id } }] };
      P.ext.whenMap(() => {
        P.ext.setGeoJSON("ext-webgis-hl", fc);
        P.ext.addLayerOnce({ id: "ext-webgis-hl-line", type: "line", source: "ext-webgis-hl", paint: { "line-color": "#ef9d80", "line-width": 3.5 } });
        P.ext.addLayerOnce({ id: "ext-webgis-hl-pt", type: "circle", source: "ext-webgis-hl", filter: ["==", "$type", "Point"], paint: { "circle-radius": 7, "circle-color": "#ef9d80", "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
      });
    } catch (e) { P.ext.toast(t("ext.error", { msg: e.message })); }
  }
  function score(q, item) {
    if (!q) return item.group === "action" || item.group === "tool" ? 1 : item.group === "module" ? 0.8 : 0;
    const hay = fold(`${item.label} ${item.sub || ""} ${item.kw || ""}`);
    const label = fold(item.label);
    if (label === q) return 1000;
    if (label.startsWith(q)) return 600 - label.length * 0.1;
    const wordStart = hay.indexOf(" " + q); if (wordStart >= 0) return 450 - wordStart * 0.05;
    const idx = hay.indexOf(q); if (idx >= 0) return 350 - idx * 0.05;
    // subsequence with consecutive bonus
    let s = 0, pos = -1, streak = 0;
    for (const ch of q) { if (ch === " ") continue; const next = hay.indexOf(ch, pos + 1); if (next < 0) return 0; streak = next === pos + 1 ? streak + 1 : 0; s += 1 + streak * 2 + (next === 0 || hay[next - 1] === " " || hay[next - 1] === "|" ? 3 : 0); pos = next; }
    return s * 4 - (pos - q.length) * 0.05;
  }
  const GROUP_WEIGHT = { action: 30, tool: 28, module: 20, mahalle: 18, layer: 10, basemap: 8, candidate: 0 };
  function renderPalette() {
    const q = fold(paletteInput.value.trim());
    const all = staticItems().concat(dataItems());
    const ranked = all.map(item => ({ item, s: score(q, item) })).filter(x => x.s > 0).map(x => ({ ...x, s: x.s + (GROUP_WEIGHT[x.item.group] || 0) * (q ? 0.05 : 1) }));
    ranked.sort((a, b) => b.s - a.s);
    paletteItems = ranked.slice(0, 60).map(x => x.item);
    activeIdx = Math.min(activeIdx, Math.max(0, paletteItems.length - 1));
    paletteList.innerHTML = paletteItems.length ? paletteItems.map((item, i) => `<li role="option" id="webgisPalOpt${i}" class="webgis-pal-opt" data-i="${i}" aria-selected="${i === activeIdx}">
        <span class="webgis-pal-group">${esc(t(`webgis.group.${item.group}`))}</span>
        <span class="webgis-pal-label">${item.icon ? `<span aria-hidden="true">${esc(item.icon)}</span> ` : ""}${esc(item.label)}${item.checked ? " ✓" : ""}</span>
        ${item.sub ? `<span class="webgis-pal-sub">${esc(item.sub)}</span>` : ""}</li>`).join("")
      : `<li class="webgis-pal-empty" role="presentation">${esc(t(searchIndex || !q ? "webgis.palette.empty" : "webgis.palette.loading_index"))}</li>`;
    paletteInput.setAttribute("aria-activedescendant", paletteItems.length ? `webgisPalOpt${activeIdx}` : "");
    paletteInput.setAttribute("aria-expanded", paletteItems.length ? "true" : "false");
    paletteEl.querySelector(".webgis-pal-count").textContent = t("webgis.palette.count", { n: paletteItems.length });
    paletteList.querySelector(`[data-i="${activeIdx}"]`)?.scrollIntoView({ block: "nearest" });
  }
  function moveActive(delta) {
    if (!paletteItems.length) return;
    activeIdx = (activeIdx + delta + paletteItems.length) % paletteItems.length;
    paletteList.querySelectorAll(".webgis-pal-opt").forEach(li => li.setAttribute("aria-selected", String(Number(li.dataset.i) === activeIdx)));
    paletteInput.setAttribute("aria-activedescendant", `webgisPalOpt${activeIdx}`);
    paletteList.querySelector(`[data-i="${activeIdx}"]`)?.scrollIntoView({ block: "nearest" });
  }
  function choose(i) {
    const item = paletteItems[i]; if (!item) return;
    closePalette(false);
    try { item.run(); } catch (e) { P.ext.toast(t("ext.error", { msg: e.message })); }
  }
  function buildPalette() {
    paletteEl = document.createElement("div");
    paletteEl.className = "webgis-palette"; paletteEl.id = "webgisPalette"; paletteEl.hidden = true;
    paletteEl.innerHTML = `<div class="webgis-pal-backdrop" data-close="1"></div>
      <div class="webgis-pal-box" role="dialog" aria-modal="true" aria-labelledby="webgisPalTitle">
        <h2 id="webgisPalTitle" class="webgis-sr"></h2>
        <div class="webgis-pal-head"><span class="webgis-pal-icon" aria-hidden="true">⌕</span>
          <input id="webgisPalInput" type="text" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="webgisPalList" autocomplete="off" spellcheck="false">
          <kbd class="webgis-pal-kbd">Esc</kbd></div>
        <ul id="webgisPalList" class="webgis-pal-list" role="listbox"></ul>
        <div class="webgis-pal-foot"><span class="webgis-pal-hint"></span><span class="webgis-pal-count"></span></div>
      </div>`;
    document.body.appendChild(paletteEl);
    paletteInput = paletteEl.querySelector("#webgisPalInput"); paletteList = paletteEl.querySelector("#webgisPalList");
    paletteEl.addEventListener("click", ev => { if (ev.target.dataset.close) closePalette(); const li = ev.target.closest(".webgis-pal-opt"); if (li) choose(Number(li.dataset.i)); });
    paletteList.addEventListener("mousemove", ev => { const li = ev.target.closest(".webgis-pal-opt"); if (li && Number(li.dataset.i) !== activeIdx) { activeIdx = Number(li.dataset.i); moveActive(0); } });
    paletteInput.addEventListener("input", () => { activeIdx = 0; renderPalette(); });
    paletteInput.addEventListener("keydown", ev => {
      if (ev.key === "ArrowDown") { ev.preventDefault(); moveActive(1); }
      else if (ev.key === "ArrowUp") { ev.preventDefault(); moveActive(-1); }
      else if (ev.key === "Home" && ev.ctrlKey) { ev.preventDefault(); activeIdx = 0; moveActive(0); }
      else if (ev.key === "End" && ev.ctrlKey) { ev.preventDefault(); activeIdx = paletteItems.length - 1; moveActive(0); }
      else if (ev.key === "Enter") { ev.preventDefault(); choose(activeIdx); }
      else if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); closePalette(); }
      else if (ev.key === "Tab") { ev.preventDefault(); }
    });
    paintPaletteStrings();
  }
  function paintPaletteStrings() {
    if (!paletteEl) return;
    paletteEl.querySelector("#webgisPalTitle").textContent = t("webgis.palette.title");
    paletteInput.placeholder = t("webgis.palette.placeholder"); paletteInput.setAttribute("aria-label", t("webgis.palette.label"));
    paletteList.setAttribute("aria-label", t("webgis.palette.title"));
    paletteEl.querySelector(".webgis-pal-hint").textContent = t("webgis.palette.hint");
  }
  function openPalette(initial = "") {
    if (!paletteEl) buildPalette();
    paletteReturnFocus = document.activeElement;
    P.ext.removeByPrefix("ext-webgis-hl"); // the previous candidate highlight goes with a new search
    paletteEl.hidden = false; paletteInput.value = initial; activeIdx = 0; renderPalette();
    requestAnimationFrame(() => paletteInput.focus());
    if (!searchIndex) loadIndex().then(() => { if (!paletteEl.hidden) renderPalette(); });
  }
  function closePalette(restoreFocus = true) {
    if (!paletteEl || paletteEl.hidden) return;
    paletteEl.hidden = true; paletteInput.setAttribute("aria-expanded", "false");
    if (restoreFocus && paletteReturnFocus && document.contains(paletteReturnFocus)) paletteReturnFocus.focus();
  }
  document.addEventListener("keydown", ev => {
    if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && !ev.shiftKey && (ev.key === "k" || ev.key === "K")) {
      if (paletteEl && !paletteEl.hidden) { ev.preventDefault(); closePalette(); return; }
      if (isTyping(ev.target)) return;
      ev.preventDefault(); openPalette();
    }
  });

  /* ================================================================== share panel */
  let sharePanel = null, collectionsCache = null;
  function loadCollections() {
    if (!collectionsCache) collectionsCache = P.ext.api(`${OGC_PATH}/collections?lang=${P.lang()}`).catch(e => { collectionsCache = null; throw e; });
    return collectionsCache;
  }
  function renderShare() {
    if (!sharePanel) return;
    const url = ogcUrl(), link = permalink(), present = permalink({ present: "1" });
    const iframe = `<iframe src="${present}" width="960" height="600" style="border:0" loading="lazy" title="${esc(t("webgis.embed.iframe_title"))}"></iframe>`;
    const qr = QR.svg(link, { title: t("webgis.perma.qr") });
    sharePanel.body.innerHTML = `
      <section class="webgis-sec"><h4>${esc(t("webgis.ogc.heading"))}</h4><p class="ext-note">${esc(t("webgis.ogc.lead"))}</p>
        <div class="webgis-copyrow"><input type="text" readonly id="webgisOgcUrl" value="${esc(url)}" aria-label="${esc(t("webgis.ogc.heading"))}"><button type="button" class="ext-btn primary" data-copy="#webgisOgcUrl">${esc(t("webgis.ogc.copy"))}</button></div>
        <details class="webgis-steps" open><summary>${esc(t("webgis.ogc.qgis_heading"))}</summary>
          <ol>${[1, 2, 3, 4].map(i => `<li>${esc(t(`webgis.ogc.qgis_${i}`))}</li>`).join("")}</ol>
          <p class="ext-note">${esc(t("webgis.ogc.qgis_auth"))}</p>
          <p class="ext-note">${esc(t("webgis.ogc.arcgis"))}</p>
          <p class="ext-note">${esc(t("webgis.ogc.gdal"))} <code>ogrinfo "OAPIF:${esc(url)}"</code></p>
        </details>
        <details class="webgis-steps"><summary>${esc(t("webgis.ogc.collections"))}</summary><div id="webgisCollList" class="webgis-coll-list">${esc(t("webgis.ogc.loading"))}</div></details>
      </section>
      <section class="webgis-sec"><h4>${esc(t("webgis.perma.heading"))}</h4><p class="ext-note">${esc(t("webgis.perma.lead"))}</p>
        <div class="webgis-copyrow"><input type="text" readonly id="webgisPermalink" value="${esc(link)}" aria-label="${esc(t("webgis.perma.heading"))}"><button type="button" class="ext-btn primary" data-copy="#webgisPermalink">${esc(t("webgis.ogc.copy"))}</button></div>
        <div class="webgis-qr-row"><div class="webgis-qr" id="webgisQr">${qr ? qr.markup : `<p class="ext-note">${esc(t("webgis.perma.qr_too_long"))}</p>`}</div>
          <div class="webgis-qr-actions"><button type="button" class="ext-btn" data-act-webgis="address">${esc(t("webgis.perma.update_address"))}</button>
          ${qr ? `<button type="button" class="ext-btn" data-act-webgis="qr">${esc(t("webgis.perma.download_qr"))}</button><small class="ext-note">QR v${qr.qr.version}-${qr.qr.ecl}</small>` : ""}</div></div>
      </section>
      <section class="webgis-sec"><h4>${esc(t("webgis.embed.heading"))}</h4><p class="ext-note">${esc(t("webgis.embed.lead"))}</p>
        <textarea readonly id="webgisEmbed" rows="3" aria-label="${esc(t("webgis.embed.heading"))}">${esc(iframe)}</textarea>
        <div class="ext-row"><button type="button" class="ext-btn" data-copy="#webgisEmbed">${esc(t("webgis.ogc.copy"))}</button><button type="button" class="ext-btn primary" data-act-webgis="present">${esc(t("webgis.embed.present"))}</button></div>
        <p class="ext-note webgis-warn">${esc(t("webgis.embed.frame_note"))}</p>
      </section>`;
    sharePanel.setProvenance({ status: "exploratory", assumptions: [] });
    loadCollections().then(data => {
      const host = sharePanel.body.querySelector("#webgisCollList"); if (!host) return;
      host.innerHTML = `<ul>${(data.collections || []).map(c => `<li><b>${esc(c.title)}</b> <code>${esc(c.id)}</code>${c.run_id ? ` <span class="webgis-chip final">${esc(t("webgis.ogc.final"))}</span>` : ""}<br><small><a href="${esc(`${url}/collections/${encodeURIComponent(c.id)}/items?limit=10`)}" target="_blank" rel="noopener">${esc(t("webgis.ogc.items_url"))}</a></small></li>`).join("")}</ul>`;
    }).catch(e => { const host = sharePanel.body.querySelector("#webgisCollList"); if (host) host.textContent = t("ext.error", { msg: e.message }); });
  }
  function openShare() {
    if (!sharePanel) {
      sharePanel = P.ext.panel("webgis-share", { titleKey: "webgis.share.title", icon: "🔗", wide: false });
      sharePanel.el.classList.add("webgis-panel");
      sharePanel.body.addEventListener("click", ev => {
        const copy = ev.target.closest("[data-copy]"); if (copy) { const field = sharePanel.body.querySelector(copy.dataset.copy); if (field) { field.select?.(); copyText(field.value); } return; }
        const act = ev.target.closest("[data-act-webgis]")?.dataset.actWebgis;
        if (act === "present") setPresent(true);
        if (act === "address") { const hash = new URL(sharePanel.body.querySelector("#webgisPermalink").value).hash; history.replaceState(history.state, "", `${location.pathname}${location.search}${hash}`); }
        if (act === "qr") { const q = QR.svg(sharePanel.body.querySelector("#webgisPermalink").value, { quiet: 4, title: t("webgis.perma.qr") }); if (q) P.ext.download("paretiz-permalink-qr.svg", q.markup, "image/svg+xml"); }
      });
      P.ext.whenMap(m => m.on("moveend", () => { if (sharePanel && !sharePanel.el.hidden) refreshPermalinkOnly(); }));
    }
    renderShare(); sharePanel.show();
  }
  function refreshPermalinkOnly() {
    const input = sharePanel.body.querySelector("#webgisPermalink"); if (!input) return;
    const link = permalink(); if (input.value === link) return;
    input.value = link;
    const qr = QR.svg(link, { title: t("webgis.perma.qr") }); const host = sharePanel.body.querySelector("#webgisQr"); if (host) host.innerHTML = qr ? qr.markup : `<p class="ext-note">${esc(t("webgis.perma.qr_too_long"))}</p>`;
    const emb = sharePanel.body.querySelector("#webgisEmbed"); if (emb) emb.value = `<iframe src="${permalink({ present: "1" })}" width="960" height="600" style="border:0" loading="lazy" title="${esc(t("webgis.embed.iframe_title"))}"></iframe>`;
  }

  /* ================================================================== export panel */
  let exportPanel = null;
  function viewBbox() { const m = P.ext.getMap(); if (!m) return null; const b = m.getBounds(), cl = (v, lim) => Math.max(-lim, Math.min(lim, v)); return [cl(b.getWest(), 180), cl(b.getSouth(), 90), cl(b.getEast(), 180), cl(b.getNorth(), 90)].map(v => v.toFixed(5)).join(","); }
  async function downloadCollection(c, fmt, viewOnly) {
    const bbox = viewOnly ? viewBbox() : null;
    const url = `${OGC_PATH}/export/${encodeURIComponent(c.id)}.${fmt}${bbox ? `?bbox=${bbox}` : ""}`;
    const name = `${c.title} (${fmt.toUpperCase()})`;
    const hint = P.ext.toast(t("webgis.export.started", { name }), 0);
    try {
      const res = await fetch(url, { headers: { Accept: "*/*" } });
      if (!res.ok) { let msg = res.statusText; try { const j = await res.json(); msg = j.description || j.detail || msg; } catch (_) { /* not json */ } throw new Error(msg); }
      const blob = await res.blob();
      P.ext.download(`paretiz-${c.id}${bbox ? "-view" : ""}.${fmt}`, blob);
      P.ext.toast(t("webgis.export.done", { name, size: fmtBytes(blob.size) }));
    } catch (e) { P.ext.toast(t("webgis.export.failed", { name, msg: e.message }), 6000); }
    finally { hint.remove(); }
  }
  function renderExport() {
    if (!exportPanel) return;
    exportPanel.body.innerHTML = `<p class="ext-note">${esc(t("webgis.export.lead"))}</p>
      <label class="webgis-check"><input type="checkbox" id="webgisViewOnly"> ${esc(t("webgis.export.view_only"))}</label>
      <div class="ext-table-wrap"><table class="ext-table webgis-export-table"><thead><tr><th scope="col"><span class="webgis-sr">✓</span></th><th scope="col">${esc(t("webgis.export.collection"))}</th><th scope="col">GeoJSON</th><th scope="col">CSV</th><th scope="col">GPKG</th></tr></thead><tbody id="webgisExportRows"><tr><td colspan="5">${esc(t("webgis.ogc.loading"))}</td></tr></tbody></table></div>
      <div class="ext-row"><label class="ext-field">${esc(t("webgis.export.format"))}<select id="webgisExportFmt"><option value="geojson">GeoJSON</option><option value="csv">CSV</option><option value="gpkg">GeoPackage</option></select></label>
        <button type="button" class="ext-btn primary" id="webgisExportSelected">${esc(t("webgis.export.selected"))}</button></div>
      <p class="ext-note">${esc(t("webgis.export.slow_note"))}</p>`;
    exportPanel.setProvenance({ status: "exploratory", assumptions: [] });
    loadCollections().then(data => {
      const rows = exportPanel.body.querySelector("#webgisExportRows"); if (!rows) return;
      exportPanel._collections = data.collections || [];
      rows.innerHTML = exportPanel._collections.map((c, i) => `<tr><td><input type="checkbox" data-sel="${i}" aria-label="${esc(c.title)}"></td>
        <td><b>${esc(c.title)}</b><br><small><code>${esc(c.id)}</code> <span class="webgis-chip ${c.run_id ? "final" : ""}">${esc(t(c.run_id ? "webgis.ogc.final" : "webgis.ogc.exploratory"))}</span></small></td>
        ${["geojson", "csv", "gpkg"].map(f => `<td><button type="button" class="ext-btn webgis-dl" data-dl="${i}" data-fmt="${f}" aria-label="${esc(`${c.title} ${f.toUpperCase()}`)}">↓</button></td>`).join("")}</tr>`).join("");
    }).catch(e => { const rows = exportPanel.body.querySelector("#webgisExportRows"); if (rows) rows.innerHTML = `<tr><td colspan="5">${esc(t("ext.error", { msg: e.message }))}</td></tr>`; });
  }
  function openExport() {
    if (!exportPanel) {
      exportPanel = P.ext.panel("webgis-export", { titleKey: "webgis.export.title", icon: "⇩", wide: true });
      exportPanel.el.classList.add("webgis-panel");
      exportPanel.body.addEventListener("click", async ev => {
        const viewOnly = !!exportPanel.body.querySelector("#webgisViewOnly")?.checked;
        const dl = ev.target.closest("[data-dl]");
        if (dl) { const c = exportPanel._collections[Number(dl.dataset.dl)]; dl.disabled = true; await downloadCollection(c, dl.dataset.fmt, viewOnly); dl.disabled = false; return; }
        if (ev.target.closest("#webgisExportSelected")) {
          const picked = [...exportPanel.body.querySelectorAll("[data-sel]:checked")].map(x => exportPanel._collections[Number(x.dataset.sel)]);
          if (!picked.length) { P.ext.toast(t("webgis.export.none_selected")); return; }
          const fmt = exportPanel.body.querySelector("#webgisExportFmt").value;
          exportPanel.busy(true);
          try { for (const c of picked) await downloadCollection(c, fmt, viewOnly); } finally { exportPanel.busy(false); }
        }
      });
    }
    renderExport(); exportPanel.show();
  }

  /* ================================================================== onboarding tour */
  const TOUR_STEPS = [
    { key: "modules", sel: ".top-nav" },
    { key: "hub", sel: "#btnSpatialToolsHub" },
    { key: "layers", sel: "#leftRail .layer-panel-card, #layerList" },
    { key: "tools", sel: ".map-bottom-controls" },
    { key: "final", sel: "#finalRunHeaderBadge" },
    { key: "palette", sel: "#webgisPaletteBtn" }
  ];
  let tourEl = null, tourIdx = 0, tourSteps = [], tourReturn = null;
  function startTour() {
    tourSteps = TOUR_STEPS.filter(s => { const el = document.querySelector(s.sel); return el && el.getClientRects().length; });
    if (!tourSteps.length) return;
    if (document.documentElement.classList.contains("webgis-present")) setPresent(false);
    tourReturn = document.activeElement;
    if (!tourEl) {
      tourEl = document.createElement("div"); tourEl.className = "webgis-tour"; tourEl.hidden = true;
      tourEl.innerHTML = `<div class="webgis-tour-spot" aria-hidden="true"></div>
        <div class="webgis-tour-pop" role="dialog" aria-modal="false" aria-labelledby="webgisTourTitle" aria-describedby="webgisTourBody" tabindex="-1">
          <div class="webgis-tour-step"></div><h3 id="webgisTourTitle"></h3><p id="webgisTourBody"></p>
          <div class="webgis-tour-actions"><button type="button" class="ext-btn" data-tour="skip"></button><span></span><button type="button" class="ext-btn" data-tour="prev"></button><button type="button" class="ext-btn primary" data-tour="next"></button></div>
        </div>`;
      document.body.appendChild(tourEl);
      tourEl.addEventListener("click", ev => { const a = ev.target.closest("[data-tour]")?.dataset.tour; if (a === "skip") endTour(); if (a === "prev") showStep(tourIdx - 1); if (a === "next") { if (tourIdx >= tourSteps.length - 1) endTour(); else showStep(tourIdx + 1); } });
      tourEl.addEventListener("keydown", ev => { if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); endTour(); } else if (ev.key === "ArrowRight") showStep(Math.min(tourIdx + 1, tourSteps.length - 1)); else if (ev.key === "ArrowLeft") showStep(Math.max(0, tourIdx - 1)); });
      window.addEventListener("resize", () => { if (tourEl && !tourEl.hidden) showStep(tourIdx); });
    }
    tourEl.hidden = false; showStep(0);
  }
  function showStep(i) {
    if (!tourEl || i < 0 || i >= tourSteps.length) return;
    tourIdx = i;
    const step = tourSteps[i], target = document.querySelector(step.sel);
    const pop = tourEl.querySelector(".webgis-tour-pop"), spot = tourEl.querySelector(".webgis-tour-spot");
    tourEl.querySelector(".webgis-tour-step").textContent = `${t("webgis.tour.label")} · ${t("webgis.tour.step", { i: i + 1, n: tourSteps.length })}`;
    tourEl.querySelector("#webgisTourTitle").textContent = t(`webgis.tour.${step.key}.title`);
    tourEl.querySelector("#webgisTourBody").textContent = t(`webgis.tour.${step.key}.body`);
    tourEl.querySelector("[data-tour=skip]").textContent = t("webgis.tour.skip");
    tourEl.querySelector("[data-tour=prev]").textContent = t("webgis.tour.prev");
    tourEl.querySelector("[data-tour=prev]").disabled = i === 0;
    tourEl.querySelector("[data-tour=next]").textContent = t(i === tourSteps.length - 1 ? "webgis.tour.done" : "webgis.tour.next");
    target?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
    const r = target ? target.getBoundingClientRect() : { left: innerWidth / 2, top: innerHeight / 2, width: 0, height: 0, right: innerWidth / 2, bottom: innerHeight / 2 };
    const pad = 6;
    Object.assign(spot.style, { left: `${r.left - pad}px`, top: `${r.top - pad}px`, width: `${r.width + pad * 2}px`, height: `${r.height + pad * 2}px` });
    const pw = Math.min(340, innerWidth - 24); pop.style.width = `${pw}px`;
    const ph = pop.offsetHeight || 170;
    let top = r.bottom + 12; if (top + ph > innerHeight - 8) top = Math.max(8, r.top - ph - 12);
    let left = Math.min(Math.max(12, r.left), innerWidth - pw - 12);
    if (innerWidth < 560) { left = 12; top = Math.min(Math.max(8, top), innerHeight - ph - 8); }
    Object.assign(pop.style, { left: `${left}px`, top: `${top}px` });
    pop.focus({ preventScroll: true });
  }
  function endTour() {
    if (tourEl) tourEl.hidden = true;
    lsSet(TOUR_KEY, "1");
    if (tourReturn && document.contains(tourReturn)) tourReturn.focus?.();
  }

  /* ================================================================== shell additions (no index.html edits) */
  function addPaletteButton() {
    if (document.getElementById("webgisPaletteBtn")) return;
    const anchor = document.getElementById("shortcutsOpen"); if (!anchor) return;
    const btn = document.createElement("button"); btn.type = "button"; btn.id = "webgisPaletteBtn"; btn.className = "icon-toggle webgis-pal-btn";
    btn.setAttribute("aria-haspopup", "dialog"); btn.setAttribute("aria-keyshortcuts", "Control+K Meta+K");
    btn.addEventListener("click", () => openPalette());
    anchor.parentElement.insertBefore(btn, anchor);
    const paint = () => { const mac = /Mac|iPhone|iPad/.test(navigator.platform || ""); btn.innerHTML = `<span aria-hidden="true">⌕</span><span class="theme-toggle-label">${esc(t("webgis.palette.button"))}</span><kbd aria-hidden="true">${mac ? "⌘" : "Ctrl"}K</kbd>`; btn.title = t("webgis.palette.subtitle"); btn.setAttribute("aria-label", t("webgis.palette.title")); };
    paint(); P.ext.on("lang", paint);
  }
  function addShortcutRow() {
    const dl = document.querySelector("#shortcutsDialog dl"); if (!dl || dl.querySelector(".webgis-shortcut")) return;
    const row = document.createElement("div"); row.className = "webgis-shortcut";
    const paint = () => { row.innerHTML = `<dt><kbd>Ctrl</kbd> / <kbd>⌘</kbd> + <kbd>K</kbd></dt><dd>${esc(t("webgis.shortcut.palette"))}</dd>`; };
    paint(); P.ext.on("lang", paint); dl.appendChild(row);
  }
  function addManifestLink() {
    if (document.querySelector('link[rel="manifest"]')) return;
    const link = document.createElement("link"); link.rel = "manifest"; link.href = "/api/v1/ext/webgis/manifest.webmanifest"; link.crossOrigin = "use-credentials";
    document.head.appendChild(link);
    if (!document.querySelector('meta[name="theme-color"]')) { const meta = document.createElement("meta"); meta.name = "theme-color"; meta.content = "#14756a"; document.head.appendChild(meta); }
  }

  /* ================================================================== registration */
  P.ext.strings(STRINGS);
  P.ext.register({ id: "webgis-share", titleKey: "webgis.share.title", subtitleKey: "webgis.share.subtitle", icon: "🔗", keywords: ["ogc", "qgis", "arcgis", "gdal", "permalink", "qr", "embed", "iframe", "paylaş", "bağlan"], open: openShare });
  P.ext.register({ id: "webgis-export", titleKey: "webgis.export.title", subtitleKey: "webgis.export.subtitle", icon: "⇩", keywords: ["export", "geopackage", "gpkg", "csv", "geojson", "indir"], open: openExport });
  P.ext.register({ id: "webgis-palette", titleKey: "webgis.palette.title", subtitleKey: "webgis.palette.subtitle", icon: "⌕", keywords: ["search", "ara", "palette"], open: () => openPalette() });
  P.ext.on("tool-open", id => { if (id !== "webgis-palette") lastTool = id; });
  P.ext.on("lang", () => {
    paintPaletteStrings(); if (paletteEl && !paletteEl.hidden) renderPalette();
    collectionsCache = null;
    if (sharePanel && !sharePanel.el.hidden) renderShare();
    if (exportPanel && !exportPanel.el.hidden) renderExport();
    if (tourEl && !tourEl.hidden) showStep(tourIdx);
    if (exitBtn) exitBtn.textContent = t("webgis.present.exit");
  });

  P.i18nReady.then(() => {
    addPaletteButton(); addShortcutRow(); addManifestLink();
    if (INITIAL.present === "1") setPresent(true);
    if (IS_PERMALINK) restoreFromPermalink(INITIAL).catch(e => console.error("[webgis] restore", e));
    // First visit: tour, never in presentation/embedded views or automated browsers.
    const embedded = (() => { try { return window.self !== window.top; } catch (_) { return true; } })();
    if (!lsGet(TOUR_KEY) && !IS_PERMALINK && INITIAL.present !== "1" && !embedded && !navigator.webdriver) setTimeout(() => { if (!lsGet(TOUR_KEY)) startTour(); }, 1800);
  });

  P.webgis = Object.freeze({ permalink, captureState, openPalette, closePalette, startTour, setPresent, qr: QR });
})();
