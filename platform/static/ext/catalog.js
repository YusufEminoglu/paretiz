/* PARETİZ ext module: catalog — Veri Kataloğu (Data Catalogue).
 *
 * A searchable inventory of every dataset the platform uses: map layers and the files behind them,
 * thesis-final tf_* tables, Paper 01 copies, published final runs, OGC collections, the outputs of the
 * analytic tools and the live OSM layers. Each card shows the source/owner and attribution line, the
 * repository-relative path, size, SHA-256 (with a re-check), the field schema with null shares, the tools
 * that read the dataset and its lineage, plus actions: map preview, attribute table (mapux), downloads.
 * Data comes from /api/v1/ext/catalog/*; nothing is computed or modified here.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const ID = "catalog";
  const API = "/api/v1/ext/catalog";
  const PREV = "catalog-prev";
  const KINDS = ["vector", "table", "run", "derived", "other"];
  const GROUPS = ["thesis_final", "paper01", "data_repository", "runs", "ogc", "derived", "osm"];

  ext.strings({
    tr: {
      "catalog.title": "Veri Kataloğu",
      "catalog.subtitle": "Platformun kullandığı tüm veri setleri: kaynak, şema, köken, okuyan araçlar",
      "catalog.intro": "Katman, tablo, koşu ve araç çıktılarının envanteri. Bir satıra tıklayınca kaynak ve atıf, şema, köken ve eylemler açılır.",
      "catalog.search": "Ara (ad, yol, araç, sahip)",
      "catalog.group": "Kaynak",
      "catalog.group.all": "Tüm kaynaklar",
      "catalog.group.thesis_final": "Tez nihai tabloları (tf_*)",
      "catalog.group.paper01": "Makale 01 kopyaları",
      "catalog.group.data_repository": "Veri deposu",
      "catalog.group.runs": "Yayımlanmış koşular",
      "catalog.group.ogc": "OGC koleksiyonları",
      "catalog.group.derived": "Araç çıktıları",
      "catalog.group.osm": "OpenStreetMap (canlı)",
      "catalog.kind.all": "Tümü",
      "catalog.kind.vector": "Vektör",
      "catalog.kind.table": "Tablo",
      "catalog.kind.run": "Koşu",
      "catalog.kind.derived": "Türetilmiş",
      "catalog.kind.other": "Diğer",
      "catalog.col.title": "Veri seti",
      "catalog.col.kind": "Tür",
      "catalog.col.count": "Kayıt",
      "catalog.col.size": "Boyut",
      "catalog.shown": "{n} / {total} veri seti",
      "catalog.csv": "CSV",
      "catalog.csv_title": "Süzülmüş listeyi CSV olarak indir",
      "catalog.refresh": "Yenile",
      "catalog.empty": "Aramaya uyan veri seti yok.",
      "catalog.k.id": "Kimlik",
      "catalog.k.geometry": "Geometri",
      "catalog.k.count": "Kayıt sayısı",
      "catalog.k.crs": "CRS",
      "catalog.k.owner": "Kaynak / sahip",
      "catalog.k.attribution": "Atıf",
      "catalog.k.path": "Yol (depoya göre)",
      "catalog.k.size": "Boyut",
      "catalog.k.sha": "SHA-256",
      "catalog.k.modified": "Son değişiklik",
      "catalog.k.role": "Rol",
      "catalog.k.endpoint": "Uç nokta",
      "catalog.k.format": "Biçim",
      "catalog.k.run": "Koşu durumu",
      "catalog.k.layers": "Katmanlar / sayfalar",
      "catalog.k.source_path": "Özgün yol",
      "catalog.count_unit.solutions": "{n} çözüm",
      "catalog.count_sampled": "toplam okunmadı",
      "catalog.crs_web": "web {crs}",
      "catalog.sha.match": "manifestle aynı",
      "catalog.sha.mismatch": "manifestten farklı",
      "catalog.sha.not_checked": "büyük dosya, yeniden hesaplanmadı",
      "catalog.sha.missing": "dosya yok",
      "catalog.sha.from": "kaynak: {src}",
      "catalog.run.ready": "araştırma sonucu olarak hazır",
      "catalog.run.not_ready": "araştırma sonucu olarak hazır değil",
      "catalog.run.superseded": "yerine yenisi yayımlandı",
      "catalog.act.map_on": "Haritada göster",
      "catalog.act.map_off": "Haritadan kaldır",
      "catalog.act.table": "Öznitelik tablosu",
      "catalog.act.tool": "Aracı aç",
      "catalog.act.downloads": "İndir",
      "catalog.map_loaded": "Haritada {n} kayıt gösteriliyor{more}.",
      "catalog.map_more": " (toplam {total}; ilk {n})",
      "catalog.map_viewport": "Büyük katman: yalnız harita görünümündeki kayıtlar yüklenir.",
      "catalog.map_zoom_osm": "OSM sorgusu için yakınlaşın (en çok 0,08°).",
      "catalog.map_post": "Bu çıktı araç içinden üretilir; haritada göstermek için aracı açın.",
      "catalog.readers": "Okuyan araçlar",
      "catalog.readers_none": "Kaynak kodda bu dosya adı geçmiyor.",
      "catalog.readers_note": "Durağan kod taraması: dosya ya da tablo adının geçtiği modüller.",
      "catalog.lineage": "Köken",
      "catalog.lineage_none": "Kayıtlı köken bağlantısı yok.",
      "catalog.rel.upstream": "girdi",
      "catalog.rel.downstream": "çıktı",
      "catalog.rel.copy": "kopya",
      "catalog.rel.ogc": "OGC",
      "catalog.rel.producer": "üreten araç",
      "catalog.schema": "Şema",
      "catalog.schema_loading": "Şema okunuyor…",
      "catalog.schema_none": "Bu veri seti için alan şeması yok.",
      "catalog.schema.field": "Alan",
      "catalog.schema.type": "Tür",
      "catalog.schema.nulls": "Boş payı",
      "catalog.schema.sampled": "örneklem",
      "catalog.files": "Koşu dosyaları",
      "catalog.unavailable": "Uç nokta bu sunucuda kayıtlı değil.",
      "catalog.post_method": "POST · parametreli",
      "catalog.dl_run": "koşu {run}",
      "catalog.close_detail": "Kartı kapat"
    },
    en: {
      "catalog.title": "Data Catalogue",
      "catalog.subtitle": "Every dataset the platform uses: source, schema, lineage, reading tools",
      "catalog.intro": "Inventory of layers, tables, runs and tool outputs. Click a row to open its source and attribution, schema, lineage and actions.",
      "catalog.search": "Search (name, path, tool, owner)",
      "catalog.group": "Source",
      "catalog.group.all": "All sources",
      "catalog.group.thesis_final": "Thesis-final tables (tf_*)",
      "catalog.group.paper01": "Paper 01 copies",
      "catalog.group.data_repository": "Data repository",
      "catalog.group.runs": "Published runs",
      "catalog.group.ogc": "OGC collections",
      "catalog.group.derived": "Tool outputs",
      "catalog.group.osm": "OpenStreetMap (live)",
      "catalog.kind.all": "All",
      "catalog.kind.vector": "Vector",
      "catalog.kind.table": "Table",
      "catalog.kind.run": "Run",
      "catalog.kind.derived": "Derived",
      "catalog.kind.other": "Other",
      "catalog.col.title": "Dataset",
      "catalog.col.kind": "Kind",
      "catalog.col.count": "Records",
      "catalog.col.size": "Size",
      "catalog.shown": "{n} / {total} datasets",
      "catalog.csv": "CSV",
      "catalog.csv_title": "Download the filtered list as CSV",
      "catalog.refresh": "Refresh",
      "catalog.empty": "No dataset matches the search.",
      "catalog.k.id": "Identifier",
      "catalog.k.geometry": "Geometry",
      "catalog.k.count": "Record count",
      "catalog.k.crs": "CRS",
      "catalog.k.owner": "Source / owner",
      "catalog.k.attribution": "Attribution",
      "catalog.k.path": "Path (repository-relative)",
      "catalog.k.size": "Size",
      "catalog.k.sha": "SHA-256",
      "catalog.k.modified": "Last modified",
      "catalog.k.role": "Role",
      "catalog.k.endpoint": "Endpoint",
      "catalog.k.format": "Format",
      "catalog.k.run": "Run status",
      "catalog.k.layers": "Layers / sheets",
      "catalog.k.source_path": "Original path",
      "catalog.count_unit.solutions": "{n} solutions",
      "catalog.count_sampled": "total not read",
      "catalog.crs_web": "web {crs}",
      "catalog.sha.match": "matches the manifest",
      "catalog.sha.mismatch": "differs from the manifest",
      "catalog.sha.not_checked": "large file, not recomputed",
      "catalog.sha.missing": "file missing",
      "catalog.sha.from": "source: {src}",
      "catalog.run.ready": "ready as a research result",
      "catalog.run.not_ready": "not ready as a research result",
      "catalog.run.superseded": "superseded by a newer run",
      "catalog.act.map_on": "Show on map",
      "catalog.act.map_off": "Remove from map",
      "catalog.act.table": "Attribute table",
      "catalog.act.tool": "Open tool",
      "catalog.act.downloads": "Download",
      "catalog.map_loaded": "{n} records shown on the map{more}.",
      "catalog.map_more": " (total {total}; first {n})",
      "catalog.map_viewport": "Large layer: only records in the current map view are loaded.",
      "catalog.map_zoom_osm": "Zoom in for an OSM query (at most 0.08°).",
      "catalog.map_post": "This output is produced inside its tool; open the tool to show it on the map.",
      "catalog.readers": "Read by",
      "catalog.readers_none": "No source module mentions this file name.",
      "catalog.readers_note": "Static code scan: modules in which the file or table name occurs.",
      "catalog.lineage": "Lineage",
      "catalog.lineage_none": "No recorded lineage link.",
      "catalog.rel.upstream": "input",
      "catalog.rel.downstream": "output",
      "catalog.rel.copy": "copy",
      "catalog.rel.ogc": "OGC",
      "catalog.rel.producer": "producing tool",
      "catalog.schema": "Schema",
      "catalog.schema_loading": "Reading schema…",
      "catalog.schema_none": "No field schema for this dataset.",
      "catalog.schema.field": "Field",
      "catalog.schema.type": "Type",
      "catalog.schema.nulls": "Null share",
      "catalog.schema.sampled": "sample",
      "catalog.files": "Run files",
      "catalog.unavailable": "The endpoint is not registered on this server.",
      "catalog.post_method": "POST · with parameters",
      "catalog.dl_run": "run {run}",
      "catalog.close_detail": "Close card"
    }
  });

  const S = { items: [], status: null, q: "", kind: "", group: "", sort: "title", dir: 1, sel: null, detail: null, schema: null,
    schemaErr: null, err: null, loading: false, mapOn: null, mapMsg: null };
  let panelApi = null, root = null, searchTimer = null;

  /* ---------- helpers ---------- */
  const lang = () => ext.lang();
  const title = it => (lang() === "en" ? it.title_en : it.title_tr) || it.title_tr || it.id;
  const fold = s => String(s ?? "").replace(/[ıİ]/g, "i").replace(/[şŞ]/g, "s").replace(/[ğĞ]/g, "g").replace(/[çÇ]/g, "c").replace(/[öÖ]/g, "o").replace(/[üÜ]/g, "u").toLocaleLowerCase("en");
  const loc = () => (P.locale ? P.locale() : undefined);
  const num = n => (n === null || n === undefined ? null : Number(n).toLocaleString(loc()));
  function bytes(b) {
    if (b === null || b === undefined) return null;
    const u = ["B", "KB", "MB", "GB"]; let v = b, i = 0;
    while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
    return `${v.toLocaleString(loc(), { maximumFractionDigits: i ? 1 : 0 })} ${u[i]}`;
  }
  const nd = () => `<span class="cat-nd">${esc(t("ext.no_data"))}</span>`;
  const dateStr = s => { if (!s) return null; const d = new Date(s); return Number.isNaN(d.getTime()) ? s : d.toLocaleString(loc(), { dateStyle: "medium", timeStyle: "short" }); };
  const owner = it => (lang() === "en" ? it.owner_en : it.owner) || it.owner;
  function countLabel(it, unit = true) {
    if (it.count === null || it.count === undefined) return null;
    if (unit && it.count_unit === "solutions") return t("catalog.count_unit.solutions", { n: num(it.count) });
    return num(it.count);
  }
  function hay(it) {
    return fold([it.id, it.title_tr, it.title_en, it.path, it.owner, it.owner_en, it.role, it.format, it.geometry_type, it.layer_id, it.ogc_id, it.producing_tool, it.endpoint,
      ...(it.readers || []).map(r => r.tool)].join(" "));
  }
  function cssVar(name, fb) { const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim(); return v || fb; }

  function filtered() {
    const terms = fold(S.q).split(/\s+/).filter(Boolean);
    let rows = S.items.filter(it => (!S.group || it.group === S.group) && terms.every(term => it._hay.includes(term)));
    const counts = Object.fromEntries(KINDS.map(k => [k, 0]));
    rows.forEach(it => { counts[it.kind] = (counts[it.kind] || 0) + 1; });
    const all = rows.length;
    if (S.kind) rows = rows.filter(it => it.kind === S.kind);
    const coll = new Intl.Collator(loc(), { numeric: true, sensitivity: "base" });
    const key = { title: it => title(it), kind: it => KINDS.indexOf(it.kind), count: it => it.count, size: it => it.bytes }[S.sort];
    rows = rows.slice().sort((a, b) => {
      const va = key(a), vb = key(b);
      const na = va === null || va === undefined, nb = vb === null || vb === undefined;
      if (na || nb) return na === nb ? coll.compare(title(a), title(b)) : na ? 1 : -1; // missing values always last
      if (typeof va === "number") return ((va - vb) * S.dir) || coll.compare(title(a), title(b));
      return coll.compare(String(va), String(vb)) * S.dir;
    });
    return { rows, counts, all };
  }

  /* ---------- data ---------- */
  async function load() {
    S.loading = true; S.err = null; render();
    if (panelApi) panelApi.busy(true);
    try {
      const [status, list] = await Promise.all([ext.api(`${API}/status`), ext.api(`${API}/items?limit=5000`)]);
      S.status = status; S.items = (list.items || []).map(it => ({ ...it, _hay: hay(it) }));
      if (panelApi) panelApi.setProvenance(status.provenance);
    } catch (e) { S.err = e.message; }
    finally { S.loading = false; if (panelApi) panelApi.busy(false); render(); }
  }

  async function select(id) {
    if (!id) return;
    S.sel = id; S.detail = null; S.schema = null; S.schemaErr = null; S.mapMsg = null; renderDetail();
    try { S.detail = await ext.api(`${API}/item/${encodeURIComponent(id)}`); }
    catch (e) { S.detail = { id, error: e.message }; }
    if (S.sel !== id) return;
    renderList(); renderDetail();
    const card = root && root.querySelector(".cat-detail");
    if (card && card.scrollIntoView) card.scrollIntoView({ block: "nearest", behavior: "smooth" });
    try { S.schema = await ext.api(`${API}/item/${encodeURIComponent(id)}/schema`); }
    catch (e) { S.schemaErr = e.message; }
    if (S.sel === id) renderDetail();
  }

  /* ---------- map preview ---------- */
  function clearPreview() { ext.removeByPrefix(PREV); S.mapOn = null; }
  function viewBbox(m) { const b = m.getBounds(); return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()]; }
  async function togglePreview() {
    const d = S.detail; if (!d || !d.actions || !d.actions.map) return;
    if (S.mapOn === d.id) { clearPreview(); S.mapMsg = null; renderDetail(); return; }
    const m = ext.getMap(); if (!m) { ext.toast(t("ext.map_not_ready")); return; }
    const a = d.actions.map;
    const box = viewBbox(m);
    const params = new URLSearchParams();
    let url = a.endpoint;
    if (a.type === "osm") {
      if (box[2] - box[0] > 0.08 || box[3] - box[1] > 0.08) { ext.toast(t("catalog.map_zoom_osm")); return; }
      params.set("bbox", box.map(v => v.toFixed(5)).join(",")); params.set("limit", "3000");
    } else {
      params.set("limit", a.viewport_only ? "2000" : "5000");
      if (a.viewport_only) params.set("bbox", box.map(v => v.toFixed(5)).join(","));
    }
    url += `?${params}`;
    if (panelApi) panelApi.busy(true);
    try {
      const res = await ext.api(url);
      const fc = res.features && res.features.type === "FeatureCollection" ? res.features : (res.type === "FeatureCollection" ? res : { type: "FeatureCollection", features: res.features || [] });
      clearPreview();
      ext.setGeoJSON(PREV, fc);
      const teal = cssVar("--teal", "#1f9b8e"), accent = cssVar("--coral", "#ef9d80");
      ext.addLayerOnce({ id: `${PREV}-fill`, type: "fill", source: PREV, filter: ["==", "$type", "Polygon"], paint: { "fill-color": teal, "fill-opacity": 0.22 } });
      ext.addLayerOnce({ id: `${PREV}-line`, type: "line", source: PREV, filter: ["!=", "$type", "Point"], paint: { "line-color": teal, "line-width": 1.4 } });
      ext.addLayerOnce({ id: `${PREV}-pt`, type: "circle", source: PREV, filter: ["==", "$type", "Point"], paint: { "circle-radius": 3.5, "circle-color": accent, "circle-stroke-color": "#ffffff", "circle-stroke-width": 0.8 } });
      S.mapOn = d.id;
      const n = fc.features.length;
      const total = res.total ?? res.numberMatched ?? null;
      const more = total !== null && total > n ? t("catalog.map_more", { total: num(total), n: num(n) }) : "";
      S.mapMsg = t("catalog.map_loaded", { n: num(n), more }) + (a.viewport_only ? ` ${t("catalog.map_viewport")}` : "");
      if (!a.viewport_only && a.type !== "osm" && n) ext.fitGeoJSON(fc);
    } catch (e) { S.mapMsg = t("ext.error", { msg: e.message }); }
    finally { if (panelApi) panelApi.busy(false); renderDetail(); }
  }

  function openTable(dataset) {
    ext.open("mapux-table");
    // A cold mapux catalogue can render its table before the dataset arrives: activate again once it is loaded.
    const go = () => { if (P.mapux && P.mapux.setActive) Promise.resolve(P.mapux.setActive(dataset)).then(() => P.mapux.setActive(dataset)).catch(() => {}); };
    if (P.mapux) go(); else setTimeout(go, 300);
  }

  /* ---------- rendering ---------- */
  function render() {
    if (!root) return;
    const groupOpts = [`<option value="">${esc(t("catalog.group.all"))}</option>`]
      .concat(GROUPS.map(g => `<option value="${g}"${S.group === g ? " selected" : ""}>${esc(t(`catalog.group.${g}`))}${S.status && S.status.by_group ? ` (${S.status.by_group[g] || 0})` : ""}</option>`)).join("");
    root.innerHTML = `
      <p class="ext-note cat-intro">${esc(t("catalog.intro"))}</p>
      <div class="cat-toolbar">
        <input type="search" class="cat-q" value="${esc(S.q)}" placeholder="${esc(t("catalog.search"))}" aria-label="${esc(t("catalog.search"))}" spellcheck="false" autocomplete="off">
        <select class="cat-group" aria-label="${esc(t("catalog.group"))}">${groupOpts}</select>
      </div>
      <div class="cat-kinds" role="group" aria-label="${esc(t("catalog.col.kind"))}"></div>
      <div class="cat-meta"><span class="cat-shown" aria-live="polite"></span><span class="cat-spacer"></span>
        <button type="button" class="ext-btn cat-small" data-cat="refresh">${esc(t("catalog.refresh"))}</button>
        <a class="ext-btn cat-small cat-csv" href="#" download title="${esc(t("catalog.csv_title"))}">${esc(t("catalog.csv"))}</a></div>
      <div class="cat-list ext-table-wrap"></div>
      <div class="cat-detail-host"></div>`;
    renderList(); renderDetail();
  }

  function renderList() {
    if (!root) return;
    const { rows, counts, all } = filtered();
    const kinds = root.querySelector(".cat-kinds");
    kinds.innerHTML = [["", all]].concat(KINDS.map(k => [k, counts[k] || 0])).map(([k, n]) =>
      `<button type="button" class="cat-chip" data-kind="${k}" aria-pressed="${S.kind === k}">${esc(t(k ? `catalog.kind.${k}` : "catalog.kind.all"))} <b>${esc(num(n))}</b></button>`).join("");
    root.querySelector(".cat-shown").textContent = S.loading ? t("ext.loading") : t("catalog.shown", { n: num(rows.length), total: num(S.items.length) });
    const csv = root.querySelector(".cat-csv");
    const qs = new URLSearchParams(); if (S.q) qs.set("q", S.q); if (S.kind) qs.set("kind", S.kind); if (S.group) qs.set("group", S.group);
    csv.href = `${API}/catalog.csv${qs.toString() ? `?${qs}` : ""}`;
    const list = root.querySelector(".cat-list");
    if (S.err) { list.innerHTML = `<p class="ext-note cat-err">${esc(t("ext.error", { msg: S.err }))}</p>`; return; }
    if (!rows.length) { list.innerHTML = `<p class="ext-note cat-pad">${esc(S.loading ? t("ext.loading") : t("catalog.empty"))}</p>`; return; }
    const arrow = k => (S.sort === k ? (S.dir > 0 ? " ▲" : " ▼") : "");
    const th = (k, label, cls = "") => `<th class="${cls}" aria-sort="${S.sort === k ? (S.dir > 0 ? "ascending" : "descending") : "none"}"><button type="button" data-sort="${k}">${esc(label)}${arrow(k)}</button></th>`;
    list.innerHTML = `<table class="ext-table cat-table"><thead><tr>${th("title", t("catalog.col.title"))}${th("kind", t("catalog.col.kind"))}${th("count", t("catalog.col.count"), "num")}${th("size", t("catalog.col.size"), "num")}</tr></thead><tbody>${
      rows.map(it => `<tr data-id="${esc(it.id)}" class="${S.sel === it.id ? "cat-on" : ""}" tabindex="0" aria-selected="${S.sel === it.id}">
        <td class="cat-tcell"><span class="cat-name">${esc(title(it))}</span><small>${esc([owner(it), it.format].filter(Boolean).join(" · "))}</small></td>
        <td><span class="cat-badge cat-k-${esc(it.kind)}">${esc(t(`catalog.kind.${it.kind}`))}</span></td>
        <td class="num">${countLabel(it, false) !== null ? esc(countLabel(it, false)) : nd()}</td>
        <td class="num">${it.bytes !== null && it.bytes !== undefined ? esc(bytes(it.bytes)) : nd()}</td></tr>`).join("")}</tbody></table>`;
  }

  function kv(label, valueHtml) { return `<dt>${esc(label)}</dt><dd>${valueHtml === null || valueHtml === undefined || valueHtml === "" ? nd() : valueHtml}</dd>`; }

  function renderDetail() {
    if (!root) return;
    const host = root.querySelector(".cat-detail-host");
    if (!S.sel) { host.innerHTML = ""; return; }
    const d = S.detail;
    if (!d) { host.innerHTML = `<section class="cat-detail"><p class="ext-note">${esc(t("ext.loading"))}</p></section>`; return; }
    if (d.error) { host.innerHTML = `<section class="cat-detail"><p class="ext-note cat-err">${esc(t("ext.error", { msg: d.error }))}</p></section>`; return; }
    const en = lang() === "en";
    const sha = d.sha256 ? `<code class="cat-mono" title="${esc(d.sha256)}">${esc(d.sha256.slice(0, 16))}…</code>${d.sha256_check ? ` <span class="cat-sha cat-sha-${esc(d.sha256_check.status)}">${esc(t(`catalog.sha.${d.sha256_check.status}`))}</span>` : ""}${d.sha256_source ? `<small class="cat-sub">${esc(t("catalog.sha.from", { src: d.sha256_source }))}</small>` : ""}` : null;
    let count = countLabel(d) !== null ? esc(countLabel(d)) : null;
    if (count === null && S.schema && S.schema.count !== null && S.schema.count !== undefined) count = esc(num(S.schema.count));
    if (count === null && S.schema && S.schema.rows_sampled) count = `${nd()} <small class="cat-sub">${esc(t("catalog.count_sampled"))}</small>`;
    const crsNative = d.crs || (S.schema && S.schema.crs) || null;
    const crs = crsNative ? `${esc(crsNative)}${d.display_crs ? ` · <span class="cat-sub-inline">${esc(t("catalog.crs_web", { crs: d.display_crs }))}</span>` : ""}` : null;
    const geom = d.geometry_type || (S.schema && S.schema.geometry_type) || null;
    let runLine = null;
    if (d.kind === "run") runLine = esc([d.status, d.research_result_ready ? t("catalog.run.ready") : t("catalog.run.not_ready"), d.superseded ? t("catalog.run.superseded") : ""].filter(Boolean).join(" · "));
    const endpoint = d.endpoint ? `<code class="cat-mono">${esc(d.endpoint)}</code>${d.method === "POST" ? ` <small class="cat-sub-inline">${esc(t("catalog.post_method"))}</small>` : ""}${d.available === false ? `<small class="cat-sub cat-err">${esc(t("catalog.unavailable"))}</small>` : ""}` : null;
    const layers = Array.isArray(d.layers) && d.layers.length ? esc(d.layers.join(", ")) : (S.schema && Array.isArray(S.schema.layers) && S.schema.layers.length > 1 ? esc(S.schema.layers.join(", ")) : "");

    const a = d.actions || {};
    const btns = [];
    if (a.map) btns.push(`<button type="button" class="ext-btn primary" data-cat="map" aria-pressed="${S.mapOn === d.id}">${esc(S.mapOn === d.id ? t("catalog.act.map_off") : t("catalog.act.map_on"))}</button>`);
    if (a.table) btns.push(`<button type="button" class="ext-btn" data-cat="table" data-ds="${esc(a.table.dataset)}">${esc(t("catalog.act.table"))}</button>`);
    if (a.open_tool && ext.listTools().some(x => x.id === a.open_tool)) btns.push(`<button type="button" class="ext-btn" data-cat="tool" data-tool="${esc(a.open_tool)}">${esc(t("catalog.act.tool"))}</button>`);
    const dls = (a.downloads || []).map(x => `<a class="cat-dl" href="${esc(x.href)}" download>${esc(x.label)}${x.run_id ? ` <small>${esc(t("catalog.dl_run", { run: x.run_id.slice(0, 16) }))}${x.solution_id ? ` · ${esc(x.solution_id)}` : ""}</small>` : ""}</a>`).join("");

    const relLabel = r => t(`catalog.rel.${r}`);
    const lineage = (d.lineage || []).length
      ? `<div class="cat-chips">${d.lineage.map(c => `<button type="button" class="cat-lchip cat-rel-${esc(c.rel)}" data-goto="${esc(c.id)}" title="${esc(c.id)}"><i>${esc(relLabel(c.rel))}</i>${esc(en ? (c.label_en || c.label) : c.label)}</button>`).join("")}</div>`
      : `<p class="ext-note">${esc(t("catalog.lineage_none"))}</p>`;
    const toolIds = new Set(ext.listTools().map(x => x.id));
    const readers = (d.readers || []).length
      ? `<div class="cat-chips">${d.readers.map(r => { const open = toolIds.has(r.tool); return `<${open ? "button type=\"button\"" : "span"} class="cat-rchip${open ? " cat-click" : ""}" ${open ? `data-tool="${esc(r.tool)}" data-cat="tool"` : ""} title="${esc((r.modules || []).join(", "))}">${esc(r.tool)}</${open ? "button" : "span"}>`; }).join("")}</div><p class="ext-note">${esc(t("catalog.readers_note"))}</p>`
      : `<p class="ext-note">${esc(t("catalog.readers_none"))}</p>`;

    host.innerHTML = `<section class="cat-detail" aria-labelledby="catDetailTitle">
      <header class="cat-dhead"><span class="cat-badge cat-k-${esc(d.kind)}">${esc(t(`catalog.kind.${d.kind}`))}</span>
        <h4 id="catDetailTitle">${esc(title(d))}</h4>
        <button type="button" class="ext-panel-btn" data-cat="close" aria-label="${esc(t("catalog.close_detail"))}">×</button></header>
      <p class="cat-attr">${esc(en ? d.attribution_en : d.attribution_tr)}</p>
      <dl class="cat-kv">
        ${kv(t("catalog.k.id"), `<code class="cat-mono">${esc(d.id)}</code>`)}
        ${kv(t("catalog.k.owner"), d.owner ? esc(owner(d)) : null)}
        ${kv(t("catalog.k.format"), d.format ? esc(d.format) : null)}
        ${d.kind === "vector" || d.kind === "derived" || geom ? kv(t("catalog.k.geometry"), geom ? esc(geom) : null) : ""}
        ${kv(t("catalog.k.count"), count)}
        ${d.kind === "vector" || crsNative ? kv(t("catalog.k.crs"), crs) : ""}
        ${d.path ? kv(t("catalog.k.path"), `<code class="cat-mono cat-path">${esc(d.path)}</code>`) : ""}
        ${d.source_path ? kv(t("catalog.k.source_path"), `<code class="cat-mono cat-path">${esc(d.source_path)}</code>`) : ""}
        ${d.bytes !== null && d.bytes !== undefined ? kv(t("catalog.k.size"), esc(bytes(d.bytes))) : ""}
        ${d.group !== "derived" && d.group !== "osm" && d.group !== "ogc" ? kv(t("catalog.k.sha"), sha) : ""}
        ${d.modified ? kv(t("catalog.k.modified"), esc(dateStr(d.modified))) : ""}
        ${d.role ? kv(t("catalog.k.role"), esc(en || !d.description_tr ? d.role : d.description_tr)) : ""}
        ${endpoint ? kv(t("catalog.k.endpoint"), endpoint) : ""}
        ${runLine ? kv(t("catalog.k.run"), runLine) : ""}
        ${layers ? kv(t("catalog.k.layers"), layers) : ""}
      </dl>
      ${btns.length ? `<div class="cat-actions">${btns.join("")}</div>` : ""}
      ${S.mapMsg && S.mapOn === d.id ? `<p class="ext-note" aria-live="polite">${esc(S.mapMsg)}</p>` : (S.mapMsg ? `<p class="ext-note cat-err">${esc(S.mapMsg)}</p>` : "")}
      ${dls ? `<div class="cat-dls"><span class="cat-h">${esc(t("catalog.act.downloads"))}</span>${dls}</div>` : ""}
      <h5 class="cat-h">${esc(t("catalog.lineage"))}</h5>${lineage}
      <h5 class="cat-h">${esc(t("catalog.readers"))}</h5>${readers}
      <h5 class="cat-h">${esc(d.kind === "run" ? t("catalog.files") : t("catalog.schema"))}</h5>${schemaHtml(d)}
    </section>`;
  }

  function schemaHtml(d) {
    if (S.schemaErr) return `<p class="ext-note cat-err">${esc(t("ext.error", { msg: S.schemaErr }))}</p>`;
    const s = S.schema;
    if (!s) return `<p class="ext-note">${esc(t("catalog.schema_loading"))}</p>`;
    const note = `<p class="ext-note">${esc(lang() === "en" ? (s.note_en || "") : (s.note_tr || ""))}</p>`;
    if (d.kind === "run" && Array.isArray(s.files) && s.files.length) {
      return `<div class="ext-table-wrap cat-schema"><table class="ext-table"><thead><tr><th>${esc(t("catalog.k.path"))}</th><th class="num">${esc(t("catalog.k.size"))}</th><th>SHA-256</th></tr></thead><tbody>${
        s.files.map(f => `<tr><td class="cat-mono">${esc(f.path)}</td><td class="num">${f.bytes !== null && f.bytes !== undefined ? esc(bytes(f.bytes)) : nd()}</td><td class="cat-mono" title="${esc(f.sha256 || "")}">${f.sha256 ? esc(String(f.sha256).slice(0, 12)) + "…" : nd()}</td></tr>`).join("")}</tbody></table></div>${note}`;
    }
    if (!Array.isArray(s.fields) || !s.fields.length) return `<p class="ext-note">${esc(t("catalog.schema_none"))}</p>${note}`;
    const bar = share => {
      if (share === null || share === undefined) return nd();
      const pct = share * 100;
      return `<span class="cat-bar" aria-hidden="true"><i style="width:${Math.max(0, Math.min(100, pct)).toFixed(1)}%"></i></span><span class="cat-pct">${esc(pct.toLocaleString(loc(), { maximumFractionDigits: pct < 1 && pct > 0 ? 2 : 1 }))} %</span>`;
    };
    return `<div class="ext-table-wrap cat-schema"><table class="ext-table"><thead><tr><th>${esc(t("catalog.schema.field"))}</th><th>${esc(t("catalog.schema.type"))}</th><th class="num">${esc(t("catalog.schema.nulls"))}</th></tr></thead><tbody>${
      s.fields.map(f => `<tr><td class="cat-mono">${esc(f.name)}${f.sampled ? ` <small class="cat-samp">${esc(t("catalog.schema.sampled"))}</small>` : ""}</td><td class="cat-type">${esc(f.type)}</td><td class="num cat-nullcell">${bar(f.null_share)}</td></tr>`).join("")}</tbody></table></div>${note}`;
  }

  /* ---------- events ---------- */
  function bind() {
    if (root) return;
    root = document.createElement("div"); root.className = "cat-root"; panelApi.body.appendChild(root);
    root.addEventListener("input", ev => {
      if (ev.target.classList.contains("cat-q")) { S.q = ev.target.value; clearTimeout(searchTimer); searchTimer = setTimeout(renderList, 160); }
    });
    root.addEventListener("change", ev => { if (ev.target.classList.contains("cat-group")) { S.group = ev.target.value; renderList(); } });
    root.addEventListener("click", ev => {
      const kindBtn = ev.target.closest("[data-kind]");
      if (kindBtn) { S.kind = kindBtn.dataset.kind; renderList(); return; }
      const sortBtn = ev.target.closest("[data-sort]");
      if (sortBtn) { const k = sortBtn.dataset.sort; if (S.sort === k) S.dir = -S.dir; else { S.sort = k; S.dir = k === "title" || k === "kind" ? 1 : -1; } renderList(); return; }
      const go = ev.target.closest("[data-goto]");
      if (go) { select(go.dataset.goto); return; }
      const act = ev.target.closest("[data-cat]")?.dataset.cat;
      if (act === "refresh") { load(); return; }
      if (act === "map") { togglePreview(); return; }
      if (act === "table") { openTable(ev.target.closest("[data-ds]").dataset.ds); return; }
      if (act === "tool") { const id = ev.target.closest("[data-tool]").dataset.tool; ext.open(id); return; }
      if (act === "close") { S.sel = null; S.detail = null; S.schema = null; renderList(); renderDetail(); return; }
      const row = ev.target.closest("tr[data-id]");
      if (row) select(row.dataset.id);
    });
    root.addEventListener("keydown", ev => {
      const row = ev.target.closest && ev.target.closest("tr[data-id]");
      if (!row) return;
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); select(row.dataset.id); }
      else if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault(); const next = ev.key === "ArrowDown" ? row.nextElementSibling : row.previousElementSibling; if (next) next.focus();
      }
    });
  }

  ext.on("lang", () => { if (root) render(); });
  ext.on("panel-close", id => { if (id === ID && S.mapOn) { clearPreview(); S.mapMsg = null; } });

  function open(args) {
    panelApi = ext.panel(ID, { titleKey: "catalog.title", icon: "▤" });
    panelApi.el.classList.add("cat-panel");
    bind(); panelApi.show(); render();
    if (!S.items.length && !S.loading) load();
    if (args && args.id) select(args.id);
  }

  ext.register({ id: ID, icon: "▤", titleKey: "catalog.title", subtitleKey: "catalog.subtitle",
    keywords: ["katalog", "catalog", "catalogue", "veri", "data", "dataset", "metadata", "üst veri", "şema", "schema", "köken", "lineage", "sha-256", "atıf", "attribution"], open });
})();
