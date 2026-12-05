/* PARETİZ ext module: mapux — desktop-GIS map tools.
 *
 * Five hub tools share one "active table" (a dataset from /api/v1/ext/mapux/dataset):
 *   mapux-table    Öznitelik tablosu (virtualised, sortable, searchable, map <-> row link, CSV/GeoJSON)
 *   mapux-query    Sorgu oluşturucu (field · operator · value rows, AND/OR, select by drawn polygon)
 *   mapux-thematic Tematik harita (quantile / equal / Jenks, 3–7 classes, ramps, legend, histogram)
 *   mapux-compare  Kaydırmalı karşılaştırma (second synced MapLibre map, CSS clip swipe, offline-capable)
 *   mapux-view     Görünüm ve baskı (bookmarks, layer opacity, print layout PNG, go-to coordinate)
 * plus a right-click coordinate menu on the main map. Every map id starts with "ext-mapux-".
 * Nothing here is a thesis result: panels carry the exploratory provenance badge.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const X = P.ext;
  const t = (key, params) => X.t(key, params);
  const esc = X.esc;
  const PFX = "ext-mapux-";
  const ROW_H = 28;
  const NODATA_COLOR = "#bdb6ab";
  const BOOKMARK_KEY = "paretiz_mapux_bookmarks";

  /* ------------------------------------------------------------------ strings */
  X.strings({
    tr: {
      "mapux.table.title": "Öznitelik tablosu",
      "mapux.table.subtitle": "Sırala, ara, satırdan haritaya git, CSV/GeoJSON",
      "mapux.query.title": "Sorgu oluşturucu",
      "mapux.query.subtitle": "Alan · işleç · değer, VE/VEYA, konuma göre seçim",
      "mapux.thematic.title": "Tematik harita",
      "mapux.thematic.subtitle": "Sınıflama, renk rampası, lejant ve histogram",
      "mapux.compare.title": "Kaydırmalı karşılaştırma",
      "mapux.compare.subtitle": "İki altlığı veya iki tematik durumu kaydırarak karşılaştır",
      "mapux.view.title": "Görünüm ve baskı",
      "mapux.view.subtitle": "Yer imleri, katman saydamlığı, baskı düzeni, koordinata git",
      "mapux.dataset": "Tablo",
      "mapux.choose_dataset": "Tablo seçin…",
      "mapux.group.intel": "Makale 01 göstergeleri",
      "mapux.group.interventions": "Müdahale adayları",
      "mapux.group.candidates": "Optimizasyon adayları",
      "mapux.group.layers": "Yerel katmanlar",
      "mapux.ds.intel_mahalle": "Mahalle göstergeleri",
      "mapux.ds.intel_h3": "H3 r9 grid göstergeleri",
      "mapux.ds.iv_protect": "Koru adayları",
      "mapux.ds.iv_upgrade": "İyileştir adayları",
      "mapux.ds.iv_create": "Oluştur adayları",
      "mapux.ds.iv_connect": "Bağla adayları",
      "mapux.ds.cand_create": "Yeni park adayları (create)",
      "mapux.ds.cand_upgrade": "İyileştirme adayları (upgrade)",
      "mapux.ds.layer_mahalle": "Mahalle sınırları",
      "mapux.ds.layer_ilce": "İlçe sınırları",
      "mapux.ds.layer_diri_park_bahceler": "DİRİ park ve bahçeler",
      "mapux.ds.layer_park_envanteri": "Kamusal açık alan envanteri",
      "mapux.ds.layer_toplanma_alanlari": "Acil durum toplanma alanları",
      "mapux.ds.layer_tehlike_indeksi": "Birleşik kırılganlık indeksi",
      "mapux.ds.layer_network_2sfca_250m": "Ağ 2SFCA · 250 m grid",
      "mapux.ds.layer_grid_150m": "150 m analiz grid'i",
      "mapux.ds.layer_adalar": "Ada/parsel blokları",
      "mapux.ds.layer_binalar_ibb": "İBB binaları",
      "mapux.ds.layer_yollar_ibb": "İBB yolları",
      "mapux.ds.layer_space_syntax_roads": "Space Syntax yol segmentleri",
      "mapux.viewport_hint": "Büyük katman: yalnız geçerli harita görünümü yüklenir (en çok {n} kayıt).",
      "mapux.reload_view": "Görünüm için yenile",
      "mapux.truncated": "Kesildi: {returned} / {total} kayıt yüklendi.",
      "mapux.loaded": "{n} kayıt · {f} alan",
      "mapux.load_slow": "Tablo yükleniyor; H3 grid ilk açılışta uzun sürebilir.",
      "mapux.no_dataset": "Önce bir tablo seçin.",
      "mapux.remove_layer": "Haritadan kaldır",
      "mapux.search": "Tabloda ara",
      "mapux.search_ph": "Tüm alanlarda ara…",
      "mapux.only_matched": "Yalnız sorguya uyanlar",
      "mapux.rows_shown": "{shown} / {total} satır",
      "mapux.rows_range": "{a}–{b} görünüyor",
      "mapux.zoom_selected": "Seçime yakınlaş",
      "mapux.clear_selection": "Seçimi temizle",
      "mapux.selected": "Seçili: {id}",
      "mapux.no_selection": "Seçim yok",
      "mapux.sort_hint": "Sıralamak için sütun başlığına tıklayın.",
      "mapux.grid_label": "{name} öznitelik tablosu",
      "mapux.export_none": "Dışa aktarılacak satır yok.",
      "mapux.select_not_in_table": "Seçilen nesne etkin tabloda yok.",
      "mapux.query.comb": "Birleştir",
      "mapux.query.all": "Tümü (VE)",
      "mapux.query.any": "Herhangi biri (VEYA)",
      "mapux.query.field": "Alan",
      "mapux.query.op": "İşleç",
      "mapux.query.value": "Değer",
      "mapux.query.value2": "Üst değer",
      "mapux.query.add": "+ Koşul ekle",
      "mapux.query.remove": "Koşulu kaldır",
      "mapux.query.location": "Konuma göre",
      "mapux.query.draw": "Çokgen çiz",
      "mapux.query.clear_poly": "Çokgeni kaldır",
      "mapux.query.poly_on": "Çokgen etkin: temsil noktası çokgen içinde kalan nesneler.",
      "mapux.query.poly_off": "Konum koşulu yok.",
      "mapux.query.mode": "Haritada",
      "mapux.query.mode_highlight": "Vurgula (diğerleri soluk)",
      "mapux.query.mode_filter": "Süz (diğerlerini gizle)",
      "mapux.query.apply": "Uygula",
      "mapux.query.clear": "Sorguyu temizle",
      "mapux.query.open_table": "Tabloda göster",
      "mapux.query.count": "{n} / {total} nesne koşulu sağlıyor",
      "mapux.query.no_rows": "Koşul yok: tüm nesneler sayılır.",
      "mapux.query.applied": "Sorgu uygulandı: {n} nesne.",
      "mapux.query.cleared": "Sorgu kaldırıldı.",
      "mapux.query.draw_failed": "Çizim iptal edildi.",
      "mapux.op.eq": "=", "mapux.op.ne": "≠", "mapux.op.gt": ">", "mapux.op.ge": "≥", "mapux.op.lt": "<", "mapux.op.le": "≤",
      "mapux.op.between": "arasında",
      "mapux.op.contains": "içerir",
      "mapux.op.ncontains": "içermez",
      "mapux.op.starts": "ile başlar",
      "mapux.op.in": "listede (virgülle)",
      "mapux.op.empty": "boş (Veri yok)",
      "mapux.op.nempty": "dolu",
      "mapux.op.true": "doğru",
      "mapux.op.false": "yanlış",
      "mapux.th.field": "Sayısal alan",
      "mapux.th.no_numeric": "Bu tabloda sayısal alan yok.",
      "mapux.th.method": "Sınıflama",
      "mapux.th.quantile": "Eş sayılı (quantile)",
      "mapux.th.equal": "Eşit aralık",
      "mapux.th.jenks": "Doğal kırılmalar (Jenks)",
      "mapux.th.classes": "Sınıf sayısı",
      "mapux.th.ramp": "Renk rampası",
      "mapux.th.ramp_teal": "Teal (sıralı)",
      "mapux.th.ramp_heat": "Isı (sıralı)",
      "mapux.th.ramp_diverge": "Iraksak",
      "mapux.th.ramp_grey": "Gri tonlama",
      "mapux.th.reverse": "Rampayı ters çevir",
      "mapux.th.opacity": "Saydamlık",
      "mapux.th.outline": "Sınır çizgisi",
      "mapux.th.remove": "Tematiği kaldır",
      "mapux.th.legend_toggle": "Lejantı göster",
      "mapux.th.stats": "n = {n} · Veri yok = {miss} · en az {min} · medyan {med} · en çok {max}",
      "mapux.th.hist": "Değer dağılımı ve sınıf sınırları",
      "mapux.th.hist_y": "Nesne",
      "mapux.th.classes_merged": "Yinelenen sınırlar birleşti: {k} sınıf.",
      "mapux.legend.close": "Lejantı gizle",
      "mapux.legend.nodata": "Veri yok ({n})",
      "mapux.legend.method": "{method} · {k} sınıf",
      "mapux.cmp.right": "Sağ taraf altlığı",
      "mapux.cmp.left_note": "Sol taraf: geçerli harita (tüm katmanlarıyla).",
      "mapux.cmp.theme_b": "Sağ tarafta tematik B",
      "mapux.cmp.none": "Yok (yalnız altlık)",
      "mapux.cmp.theme_b_note": "B, Tematik harita panelindeki sınıflama, sınıf sayısı ve rampayı kullanır.",
      "mapux.cmp.position": "Kaydırıcı konumu",
      "mapux.cmp.start": "Karşılaştırmayı başlat",
      "mapux.cmp.stop": "Karşılaştırmayı kapat",
      "mapux.cmp.handle": "Karşılaştırma kaydırıcısı",
      "mapux.cmp.right_legend": "Sağ taraf",
      "mapux.cmp.left_chip": "Geçerli",
      "mapux.cmp.offline_note": "Uzak altlık karoları ağ yoksa yüklenmez; Yerel altlık çevrimdışı çalışır.",
      "mapux.bm.local": "Yerel altlık (çevrimdışı)",
      "mapux.bm.positron": "Esri açık gri",
      "mapux.bm.dark": "Esri koyu gri",
      "mapux.bm.osm": "OpenStreetMap",
      "mapux.bm.satellite": "Esri uydu",
      "mapux.bm.topo": "Esri topografik",
      "mapux.tab.bookmarks": "Yer imleri",
      "mapux.tab.layers": "Katmanlar",
      "mapux.tab.print": "Baskı",
      "mapux.tab.coords": "Koordinat",
      "mapux.bk.name": "Yer imi adı",
      "mapux.bk.name_ph": "ör. Konak kıyı şeridi",
      "mapux.bk.save": "Geçerli görünümü kaydet",
      "mapux.bk.empty": "Kayıtlı yer imi yok.",
      "mapux.bk.go": "Git",
      "mapux.bk.delete": "Sil",
      "mapux.bk.delete_confirm": "Emin misiniz? Tekrar Sil",
      "mapux.bk.saved": "Yer imi kaydedildi.",
      "mapux.bk.storage_off": "Tarayıcı depolaması kapalı: yer imleri yalnız bu oturumda kalır.",
      "mapux.bk.export": "JSON indir",
      "mapux.bk.default_name": "Görünüm {n}",
      "mapux.ly.note": "Uygulama katmanlarının saydamlığı ve görünürlüğü (kaynağa göre gruplu).",
      "mapux.ly.refresh": "Listeyi yenile",
      "mapux.ly.empty": "Haritada ayarlanabilir katman yok.",
      "mapux.ly.visible": "Görünür",
      "mapux.ly.opacity_of": "{name} saydamlığı",
      "mapux.ly.basemap": "Altlık · {name}",
      "mapux.ly.mapux": "mapux · etkin tablo",
      "mapux.pr.title": "Başlık",
      "mapux.pr.default_title": "PARETİZ · İzmir FUR park portföyü",
      "mapux.pr.subtitle": "Alt başlık",
      "mapux.pr.legend": "Lejant",
      "mapux.pr.scale": "Ölçek çubuğu",
      "mapux.pr.north": "Kuzey oku",
      "mapux.pr.flat": "Dışa aktarırken eğimi sıfırla (doğru ölçek için)",
      "mapux.pr.preview": "Önizle",
      "mapux.pr.download": "PNG indir",
      "mapux.pr.rendering": "Harita işleniyor…",
      "mapux.pr.failed": "Harita görüntüsü alınamadı: {msg}",
      "mapux.pr.date": "Tarih: {date}",
      "mapux.pr.crs": "Görüntü Web Mercator (EPSG:3857), veri EPSG:4326; mesafe ve alan analizi EPSG:5253 (TUREF / TM27).",
      "mapux.pr.source": "Kaynak: {src}",
      "mapux.pr.basemap": "Altlık: {attr}",
      "mapux.pr.status": "Keşifsel · tez sonucu değil",
      "mapux.pr.pitch_note": "Harita eğik: ölçek çubuğu yalnız merkez için yaklaşıktır.",
      "mapux.pr.no_layer": "Etkin mapux tablosu yok",
      "mapux.co.crs": "Koordinat sistemi",
      "mapux.co.wgs": "WGS84 (EPSG:4326) · enlem, boylam",
      "mapux.co.tm": "TUREF / TM27 (EPSG:5253) · Doğu, Kuzey",
      "mapux.co.lat": "Enlem (°)",
      "mapux.co.lon": "Boylam (°)",
      "mapux.co.e": "Doğu E (m)",
      "mapux.co.n": "Kuzey N (m)",
      "mapux.co.go": "Koordinata git",
      "mapux.co.center": "Harita merkezi",
      "mapux.co.copy_center": "Merkezi kopyala",
      "mapux.co.result": "WGS84 {lat}, {lon} · EPSG:5253 E {e} m, N {n} m",
      "mapux.co.engine_server": "Dönüşüm: pyproj (sunucu).",
      "mapux.co.engine_js": "Dönüşüm: tarayıcıda TM27 formülü (yalnız gösterim).",
      "mapux.co.invalid": "Geçerli bir koordinat girin.",
      "mapux.co.outside": "Koordinat İzmir çevresinin çok dışında; yine de gidildi.",
      "mapux.co.paste_hint": "Enlem kutusuna \"38.42, 27.14\" biçiminde de yapıştırabilirsiniz.",
      "mapux.ctx.title": "Bu nokta",
      "mapux.ctx.copy_wgs": "WGS84 kopyala",
      "mapux.ctx.copy_tm": "EPSG:5253 kopyala",
      "mapux.ctx.mark": "İşaretle",
      "mapux.ctx.close": "Menüyü kapat",
      "mapux.copied": "Panoya kopyalandı: {v}",
      "mapux.copy_failed": "Kopyalanamadı; değer: {v}"
    },
    en: {
      "mapux.table.title": "Attribute table",
      "mapux.table.subtitle": "Sort, search, row-to-map link, CSV/GeoJSON",
      "mapux.query.title": "Query builder",
      "mapux.query.subtitle": "Field · operator · value, AND/OR, select by location",
      "mapux.thematic.title": "Thematic map",
      "mapux.thematic.subtitle": "Classification, colour ramp, legend and histogram",
      "mapux.compare.title": "Swipe compare",
      "mapux.compare.subtitle": "Swipe between two basemaps or two thematic states",
      "mapux.view.title": "View and print",
      "mapux.view.subtitle": "Bookmarks, layer opacity, print layout, go to coordinate",
      "mapux.dataset": "Table",
      "mapux.choose_dataset": "Choose a table…",
      "mapux.group.intel": "Paper 01 indicators",
      "mapux.group.interventions": "Intervention candidates",
      "mapux.group.candidates": "Optimisation candidates",
      "mapux.group.layers": "Local layers",
      "mapux.ds.intel_mahalle": "Neighbourhood indicators",
      "mapux.ds.intel_h3": "H3 r9 grid indicators",
      "mapux.ds.iv_protect": "Protect candidates",
      "mapux.ds.iv_upgrade": "Upgrade candidates",
      "mapux.ds.iv_create": "Create candidates",
      "mapux.ds.iv_connect": "Connect candidates",
      "mapux.ds.cand_create": "New-park candidates (create)",
      "mapux.ds.cand_upgrade": "Upgrade candidates (upgrade)",
      "mapux.ds.layer_mahalle": "Neighbourhood boundaries",
      "mapux.ds.layer_ilce": "District boundaries",
      "mapux.ds.layer_diri_park_bahceler": "DİRİ parks and gardens",
      "mapux.ds.layer_park_envanteri": "Public open-space inventory",
      "mapux.ds.layer_toplanma_alanlari": "Emergency assembly areas",
      "mapux.ds.layer_tehlike_indeksi": "Composite vulnerability index",
      "mapux.ds.layer_network_2sfca_250m": "Network 2SFCA · 250 m grid",
      "mapux.ds.layer_grid_150m": "150 m analysis grid",
      "mapux.ds.layer_adalar": "Urban blocks / parcels",
      "mapux.ds.layer_binalar_ibb": "İBB buildings",
      "mapux.ds.layer_yollar_ibb": "İBB roads",
      "mapux.ds.layer_space_syntax_roads": "Space Syntax road segments",
      "mapux.viewport_hint": "Large layer: only the current map view is loaded (at most {n} records).",
      "mapux.reload_view": "Reload for view",
      "mapux.truncated": "Truncated: {returned} of {total} records loaded.",
      "mapux.loaded": "{n} records · {f} fields",
      "mapux.load_slow": "Loading the table; the H3 grid can take a while the first time.",
      "mapux.no_dataset": "Choose a table first.",
      "mapux.remove_layer": "Remove from map",
      "mapux.search": "Search the table",
      "mapux.search_ph": "Search all fields…",
      "mapux.only_matched": "Only query matches",
      "mapux.rows_shown": "{shown} of {total} rows",
      "mapux.rows_range": "showing {a}–{b}",
      "mapux.zoom_selected": "Zoom to selection",
      "mapux.clear_selection": "Clear selection",
      "mapux.selected": "Selected: {id}",
      "mapux.no_selection": "No selection",
      "mapux.sort_hint": "Click a column header to sort.",
      "mapux.grid_label": "{name} attribute table",
      "mapux.export_none": "No rows to export.",
      "mapux.select_not_in_table": "The selected object is not in the active table.",
      "mapux.query.comb": "Combine",
      "mapux.query.all": "All (AND)",
      "mapux.query.any": "Any (OR)",
      "mapux.query.field": "Field",
      "mapux.query.op": "Operator",
      "mapux.query.value": "Value",
      "mapux.query.value2": "Upper value",
      "mapux.query.add": "+ Add condition",
      "mapux.query.remove": "Remove condition",
      "mapux.query.location": "By location",
      "mapux.query.draw": "Draw polygon",
      "mapux.query.clear_poly": "Remove polygon",
      "mapux.query.poly_on": "Polygon active: objects whose representative point lies inside.",
      "mapux.query.poly_off": "No location condition.",
      "mapux.query.mode": "On the map",
      "mapux.query.mode_highlight": "Highlight (others faded)",
      "mapux.query.mode_filter": "Filter (hide others)",
      "mapux.query.apply": "Apply",
      "mapux.query.clear": "Clear query",
      "mapux.query.open_table": "Show in table",
      "mapux.query.count": "{n} of {total} objects match",
      "mapux.query.no_rows": "No conditions: every object counts.",
      "mapux.query.applied": "Query applied: {n} objects.",
      "mapux.query.cleared": "Query removed.",
      "mapux.query.draw_failed": "Drawing cancelled.",
      "mapux.op.eq": "=", "mapux.op.ne": "≠", "mapux.op.gt": ">", "mapux.op.ge": "≥", "mapux.op.lt": "<", "mapux.op.le": "≤",
      "mapux.op.between": "between",
      "mapux.op.contains": "contains",
      "mapux.op.ncontains": "does not contain",
      "mapux.op.starts": "starts with",
      "mapux.op.in": "in list (comma-separated)",
      "mapux.op.empty": "empty (no data)",
      "mapux.op.nempty": "not empty",
      "mapux.op.true": "true",
      "mapux.op.false": "false",
      "mapux.th.field": "Numeric field",
      "mapux.th.no_numeric": "This table has no numeric field.",
      "mapux.th.method": "Classification",
      "mapux.th.quantile": "Quantile",
      "mapux.th.equal": "Equal interval",
      "mapux.th.jenks": "Natural breaks (Jenks)",
      "mapux.th.classes": "Classes",
      "mapux.th.ramp": "Colour ramp",
      "mapux.th.ramp_teal": "Teal (sequential)",
      "mapux.th.ramp_heat": "Heat (sequential)",
      "mapux.th.ramp_diverge": "Diverging",
      "mapux.th.ramp_grey": "Greyscale",
      "mapux.th.reverse": "Reverse ramp",
      "mapux.th.opacity": "Opacity",
      "mapux.th.outline": "Outline",
      "mapux.th.remove": "Remove thematic",
      "mapux.th.legend_toggle": "Show legend",
      "mapux.th.stats": "n = {n} · no data = {miss} · min {min} · median {med} · max {max}",
      "mapux.th.hist": "Value distribution and class breaks",
      "mapux.th.hist_y": "Objects",
      "mapux.th.classes_merged": "Duplicate breaks merged: {k} classes.",
      "mapux.legend.close": "Hide legend",
      "mapux.legend.nodata": "No data ({n})",
      "mapux.legend.method": "{method} · {k} classes",
      "mapux.cmp.right": "Right-side basemap",
      "mapux.cmp.left_note": "Left side: the current map (with all its layers).",
      "mapux.cmp.theme_b": "Thematic B on the right",
      "mapux.cmp.none": "None (basemap only)",
      "mapux.cmp.theme_b_note": "B uses the classification, class count and ramp of the Thematic map panel.",
      "mapux.cmp.position": "Swipe position",
      "mapux.cmp.start": "Start comparison",
      "mapux.cmp.stop": "Close comparison",
      "mapux.cmp.handle": "Comparison swipe handle",
      "mapux.cmp.right_legend": "Right side",
      "mapux.cmp.left_chip": "Current",
      "mapux.cmp.offline_note": "Remote basemap tiles need a network; the Local basemap works offline.",
      "mapux.bm.local": "Local basemap (offline)",
      "mapux.bm.positron": "Esri light grey",
      "mapux.bm.dark": "Esri dark grey",
      "mapux.bm.osm": "OpenStreetMap",
      "mapux.bm.satellite": "Esri imagery",
      "mapux.bm.topo": "Esri topographic",
      "mapux.tab.bookmarks": "Bookmarks",
      "mapux.tab.layers": "Layers",
      "mapux.tab.print": "Print",
      "mapux.tab.coords": "Coordinates",
      "mapux.bk.name": "Bookmark name",
      "mapux.bk.name_ph": "e.g. Konak waterfront",
      "mapux.bk.save": "Save current view",
      "mapux.bk.empty": "No saved bookmarks.",
      "mapux.bk.go": "Go",
      "mapux.bk.delete": "Delete",
      "mapux.bk.delete_confirm": "Sure? Delete again",
      "mapux.bk.saved": "Bookmark saved.",
      "mapux.bk.storage_off": "Browser storage is off: bookmarks last for this session only.",
      "mapux.bk.export": "Download JSON",
      "mapux.bk.default_name": "View {n}",
      "mapux.ly.note": "Opacity and visibility of the app's layers (grouped by source).",
      "mapux.ly.refresh": "Refresh list",
      "mapux.ly.empty": "No adjustable layers on the map.",
      "mapux.ly.visible": "Visible",
      "mapux.ly.opacity_of": "{name} opacity",
      "mapux.ly.basemap": "Basemap · {name}",
      "mapux.ly.mapux": "mapux · active table",
      "mapux.pr.title": "Title",
      "mapux.pr.default_title": "PARETİZ · İzmir FUR park portfolio",
      "mapux.pr.subtitle": "Subtitle",
      "mapux.pr.legend": "Legend",
      "mapux.pr.scale": "Scale bar",
      "mapux.pr.north": "North arrow",
      "mapux.pr.flat": "Reset pitch for export (true scale)",
      "mapux.pr.preview": "Preview",
      "mapux.pr.download": "Download PNG",
      "mapux.pr.rendering": "Rendering the map…",
      "mapux.pr.failed": "Could not capture the map: {msg}",
      "mapux.pr.date": "Date: {date}",
      "mapux.pr.crs": "Display Web Mercator (EPSG:3857), data EPSG:4326; distance and area analysis EPSG:5253 (TUREF / TM27).",
      "mapux.pr.source": "Source: {src}",
      "mapux.pr.basemap": "Basemap: {attr}",
      "mapux.pr.status": "Exploratory · not a thesis result",
      "mapux.pr.pitch_note": "Map is pitched: the scale bar is approximate at the centre only.",
      "mapux.pr.no_layer": "No active mapux table",
      "mapux.co.crs": "Coordinate system",
      "mapux.co.wgs": "WGS84 (EPSG:4326) · latitude, longitude",
      "mapux.co.tm": "TUREF / TM27 (EPSG:5253) · Easting, Northing",
      "mapux.co.lat": "Latitude (°)",
      "mapux.co.lon": "Longitude (°)",
      "mapux.co.e": "Easting E (m)",
      "mapux.co.n": "Northing N (m)",
      "mapux.co.go": "Go to coordinate",
      "mapux.co.center": "Map centre",
      "mapux.co.copy_center": "Copy centre",
      "mapux.co.result": "WGS84 {lat}, {lon} · EPSG:5253 E {e} m, N {n} m",
      "mapux.co.engine_server": "Transform: pyproj (server).",
      "mapux.co.engine_js": "Transform: TM27 formula in the browser (display only).",
      "mapux.co.invalid": "Enter a valid coordinate.",
      "mapux.co.outside": "The coordinate is far outside the İzmir area; moved there anyway.",
      "mapux.co.paste_hint": "You can also paste \"38.42, 27.14\" into the latitude box.",
      "mapux.ctx.title": "This point",
      "mapux.ctx.copy_wgs": "Copy WGS84",
      "mapux.ctx.copy_tm": "Copy EPSG:5253",
      "mapux.ctx.mark": "Mark",
      "mapux.ctx.close": "Close menu",
      "mapux.copied": "Copied to clipboard: {v}",
      "mapux.copy_failed": "Could not copy; value: {v}"
    }
  });

  /* ------------------------------------------------------------------ shared state */
  const S = {
    catalog: null, catalogProv: null, catalogPromise: null,
    dsId: "", data: new Map(), loadingId: "",
    match: null, matchMode: "highlight", queryRows: [], queryComb: "all", queryPoly: null,
    sel: null, sortKey: "", sortDir: 1, search: "", onlyMatched: true, view: [],
    theme: null, themeOpts: { field: "", method: "quantile", k: 5, ramp: "teal", reverse: false, opacity: 0.78, outline: true },
    legendOn: true, drawing: false, cmp: null, cmpOpts: { basemap: "local", field: "", pos: 50 },
    bookmarks: [], storageOk: true, opacity: new Map(), clickBound: false
  };
  const subs = new Set();
  const notify = what => subs.forEach(fn => { try { fn(what); } catch (e) { console.error("[mapux]", e); } });

  /* ------------------------------------------------------------------ helpers */
  const isNum = v => typeof v === "number" && Number.isFinite(v);
  const fmtNum = (v, digits) => (isNum(v) ? v.toLocaleString(P.locale(), { maximumFractionDigits: digits }) : t("ext.no_data"));
  const noData = () => `<span class="mapux-nd">${esc(t("ext.no_data"))}</span>`;
  function digitsFor(range) { const r = Math.abs(range); return r === 0 ? 2 : r < 1 ? 3 : r < 10 ? 2 : r < 1000 ? 1 : 0; }
  function parseNum(text) {
    if (text === null || text === undefined) return null;
    let s = String(text).trim().replace(/\s/g, "");
    if (!s) return null;
    if (s.includes(",") && !s.includes(".")) s = s.replace(",", ".");
    else s = s.replace(/,/g, "");
    const n = Number(s);
    return Number.isFinite(n) ? n : null;
  }
  const lower = v => String(v).toLocaleLowerCase(P.lang() === "en" ? "en" : "tr");
  const dsKey = id => id.replace(":", "_");
  function dsLabel(id) {
    const key = `mapux.ds.${dsKey(id)}`; const label = t(key, { fallback: "" });
    if (label) return label;
    const item = (S.catalog || []).find(d => d.id === id);
    return (item && item.title) || id;
  }
  const active = () => S.data.get(S.dsId) || null;
  function fieldMeta(name) { const d = active(); return d ? d.fields.find(f => f.name === name) : null; }
  function fieldLabel(meta) { if (!meta) return ""; return P.lang() === "tr" && meta.label ? meta.label : meta.name; }
  const visibleFields = d => d.fields.filter(f => !f.name.startsWith("__"));
  function lsGet(key) { try { return window.localStorage.getItem(key); } catch (_) { S.storageOk = false; return null; } }
  function lsSet(key, value) { try { window.localStorage.setItem(key, value); return true; } catch (_) { S.storageOk = false; return false; } }
  function copyText(value) {
    const ok = () => X.toast(t("mapux.copied", { v: value }));
    const fallback = () => {
      try {
        const ta = document.createElement("textarea"); ta.value = value; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
        document.body.appendChild(ta); ta.select(); const done = document.execCommand("copy"); ta.remove();
        done ? ok() : X.toast(t("mapux.copy_failed", { v: value }), 6000);
      } catch (_) { X.toast(t("mapux.copy_failed", { v: value }), 6000); }
    };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(value).then(ok, fallback); else fallback();
  }
  function debounce(fn, ms) { let h = 0; return (...a) => { clearTimeout(h); h = setTimeout(() => fn(...a), ms); }; }
  const today = () => new Date().toISOString().slice(0, 10);

  /* ---------- TM27 (EPSG:5253, GRS80, lon0 27°E, k0 1, FE 500 000) — display-only JS transform ---------- */
  const GRS = (() => { const a = 6378137.0, f = 1 / 298.257222101, e2 = f * (2 - f); return { a, e2, ep2: e2 / (1 - e2), lon0: 27 * Math.PI / 180 }; })();
  function tmForward(lon, lat) {
    const { a, e2, ep2, lon0 } = GRS; const phi = lat * Math.PI / 180, dl = lon * Math.PI / 180 - lon0;
    const s = Math.sin(phi), c = Math.cos(phi), tn = Math.tan(phi);
    const N = a / Math.sqrt(1 - e2 * s * s), T = tn * tn, C = ep2 * c * c, A = c * dl, e4 = e2 * e2, e6 = e4 * e2;
    const M = a * ((1 - e2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * phi - (3 * e2 / 8 + 3 * e4 / 32 + 45 * e6 / 1024) * Math.sin(2 * phi) + (15 * e4 / 256 + 45 * e6 / 1024) * Math.sin(4 * phi) - (35 * e6 / 3072) * Math.sin(6 * phi));
    const E = 500000 + N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * A ** 5 / 120);
    const Nn = M + N * tn * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24 + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * A ** 6 / 720);
    return { easting: E, northing: Nn };
  }
  function tmInverse(E, Nn) {
    const { a, e2, ep2, lon0 } = GRS; const e4 = e2 * e2, e6 = e4 * e2;
    const mu = Nn / (a * (1 - e2 / 4 - 3 * e4 / 64 - 5 * e6 / 256));
    const e1 = (1 - Math.sqrt(1 - e2)) / (1 + Math.sqrt(1 - e2));
    const p1 = mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * Math.sin(2 * mu) + (21 * e1 * e1 / 16 - 55 * e1 ** 4 / 32) * Math.sin(4 * mu) + (151 * e1 ** 3 / 96) * Math.sin(6 * mu) + (1097 * e1 ** 4 / 512) * Math.sin(8 * mu);
    const s = Math.sin(p1), c = Math.cos(p1), tn = Math.tan(p1);
    const C1 = ep2 * c * c, T1 = tn * tn, N1 = a / Math.sqrt(1 - e2 * s * s), R1 = a * (1 - e2) / Math.pow(1 - e2 * s * s, 1.5), D = (E - 500000) / N1;
    const lat = p1 - (N1 * tn / R1) * (D * D / 2 - (5 + 3 * T1 + 10 * C1 - 4 * C1 * C1 - 9 * ep2) * D ** 4 / 24 + (61 + 90 * T1 + 298 * C1 + 45 * T1 * T1 - 252 * ep2 - 3 * C1 * C1) * D ** 6 / 720);
    const lon = lon0 + (D - (1 + 2 * T1 + C1) * D ** 3 / 6 + (5 - 2 * C1 + 28 * T1 - 3 * C1 * C1 + 8 * ep2 + 24 * T1 * T1) * D ** 5 / 120) / c;
    return { lon: lon * 180 / Math.PI, lat: lat * 180 / Math.PI };
  }

  /* ---------- geometry helpers ---------- */
  function ringArea(r) { let s = 0; for (let i = 0, j = r.length - 1; i < r.length; j = i++) s += (r[j][0] + r[i][0]) * (r[j][1] - r[i][1]); return s / 2; }
  function ringCentroid(r) {
    let a = 0, cx = 0, cy = 0;
    for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const f = r[j][0] * r[i][1] - r[i][0] * r[j][1]; a += f; cx += (r[j][0] + r[i][0]) * f; cy += (r[j][1] + r[i][1]) * f; }
    if (Math.abs(a) < 1e-14) { const n = r.length || 1; return [r.reduce((s, p) => s + p[0], 0) / n, r.reduce((s, p) => s + p[1], 0) / n]; }
    return [cx / (3 * a), cy / (3 * a)];
  }
  /** Representative point: area centroid of the largest outer ring; line midpoint vertex; the point itself. */
  function repPoint(f) {
    if (f.__rp !== undefined) return f.__rp;
    const g = f.geometry; let p = null;
    if (g) {
      if (g.type === "Point") p = g.coordinates;
      else if (g.type === "MultiPoint") p = g.coordinates[0];
      else if (g.type === "LineString") p = g.coordinates[Math.floor(g.coordinates.length / 2)];
      else if (g.type === "MultiLineString") { const l = g.coordinates[0]; p = l && l[Math.floor(l.length / 2)]; }
      else if (g.type === "Polygon") p = ringCentroid(g.coordinates[0]);
      else if (g.type === "MultiPolygon") { let best = null, ba = -1; g.coordinates.forEach(poly => { const ar = Math.abs(ringArea(poly[0])); if (ar > ba) { ba = ar; best = poly[0]; } }); p = best && ringCentroid(best); }
    }
    f.__rp = p || null; return f.__rp;
  }
  function inRing(pt, ring) {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const xi = ring[i][0], yi = ring[i][1], xj = ring[j][0], yj = ring[j][1];
      if (((yi > pt[1]) !== (yj > pt[1])) && (pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi)) inside = !inside;
    }
    return inside;
  }
  function inPolygon(pt, poly) { if (!pt || !poly) return false; const rings = poly.geometry.coordinates; return inRing(pt, rings[0]) && !rings.slice(1).some(h => inRing(pt, h)); }
  function geomKind(d) {
    const g = d && d.features.find(f => f.geometry)?.geometry; const ty = g ? g.type : "";
    return /Point/.test(ty) ? "point" : /Line/.test(ty) ? "line" : "polygon";
  }

  /* ------------------------------------------------------------------ data */
  function loadCatalog() {
    if (S.catalogPromise) return S.catalogPromise;
    S.catalogPromise = X.api("/api/v1/ext/mapux/datasets").then(r => { S.catalog = r.datasets || []; S.catalogProv = r.provenance; S.layerLimit = r.layer_limit || 10000; notify("catalog"); return S.catalog; })
      .catch(e => { S.catalogPromise = null; throw e; });
    return S.catalogPromise;
  }
  function currentBbox() {
    const m = X.getMap(); if (!m) return null; const b = m.getBounds();
    return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map(v => v.toFixed(5)).join(",");
  }
  async function loadDataset(id, { reload = false } = {}) {
    if (!id) return null;
    if (!reload && S.data.has(id)) return S.data.get(id);
    await loadCatalog().catch(() => null);
    const meta = (S.catalog || []).find(d => d.id === id);
    let url = `/api/v1/ext/mapux/dataset?id=${encodeURIComponent(id)}`;
    if (meta && meta.viewport) { const bbox = currentBbox(); if (bbox) url += `&bbox=${encodeURIComponent(bbox)}`; }
    S.loadingId = id; notify("loading");
    let d;
    try { d = await X.api(url); } finally { S.loadingId = ""; }
    d.features = (d.features || []).filter(f => f && f.geometry);
    d.features.forEach((f, i) => { f.properties = f.properties || {}; f.properties.__i = i; f.properties.__m = 1; });
    d.viewport = Boolean(meta && meta.viewport);
    d.index = null;
    S.data.set(id, d);
    return d;
  }
  function idIndex(d) {
    if (d.index) return d.index;
    d.index = new Map();
    if (d.id_field) d.features.forEach((f, i) => { const v = f.properties[d.id_field]; if (v !== null && v !== undefined) d.index.set(String(v), i); });
    return d.index;
  }
  async function setActive(id, { reload = false } = {}) {
    if (!id) return;
    const changed = id !== S.dsId;
    S.dsId = id;
    if (changed) { S.match = null; S.sel = null; S.sortKey = ""; S.search = ""; S.queryRows = []; S.queryPoly = null; S.theme = null; S.themeOpts.field = ""; S.cmpOpts.field = ""; removeMapLayers(true); }
    notify("ds");
    try {
      if (S.dsId.includes("h3") && !S.data.has(id)) X.toast(t("mapux.load_slow"));
      await loadDataset(id, { reload });
      if (reload) { S.match = null; S.sel = null; }
      if (S.dsId !== id) return;
      renderMapData();
      notify("data");
    } catch (e) {
      X.toast(t("ext.error", { msg: e.message }), 6000);
      notify("error");
    }
  }

  /* ------------------------------------------------------------------ main-map rendering */
  const LAYER_IDS = ["fill", "line", "circle"].map(s => `${PFX}data-${s}`);
  function themeColorExpr(theme) {
    if (!theme) return null;
    const step = ["step", ["to-number", ["get", theme.field]], theme.colors[0]];
    theme.breaks.forEach((b, i) => step.push(b, theme.colors[i + 1]));
    return ["case", ["==", ["typeof", ["get", theme.field]], "number"], step, NODATA_COLOR];
  }
  function renderMapData() {
    const m = X.getMap(), d = active(); if (!m || !d) return;
    X.setGeoJSON(`${PFX}data`, d);
    const kind = geomKind(d), th = S.theme;
    const color = themeColorExpr(th) || "#1f9b8e";
    const baseOpacity = th ? th.opacity : (kind === "polygon" ? 0.22 : 0.9);
    const dim = ["==", ["get", "__m"], 0];
    const filter = S.match && S.matchMode === "filter" ? ["!=", ["get", "__m"], 0] : null;
    LAYER_IDS.forEach(id => { if (m.getLayer(id)) m.removeLayer(id); });
    if (kind === "polygon") {
      X.addLayerOnce({ id: `${PFX}data-fill`, type: "fill", source: `${PFX}data`, paint: { "fill-color": color, "fill-opacity": ["case", dim, 0.05, baseOpacity] } });
      X.addLayerOnce({ id: `${PFX}data-line`, type: "line", source: `${PFX}data`, paint: { "line-color": th ? (X.isDark() ? "rgba(255,255,255,.55)" : "rgba(45,41,37,.55)") : "#14756a", "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0.3, 14, 1.1], "line-opacity": th && !th.outline ? 0 : ["case", dim, 0.15, 0.9] } });
    } else if (kind === "line") {
      X.addLayerOnce({ id: `${PFX}data-line`, type: "line", source: `${PFX}data`, paint: { "line-color": color, "line-width": ["interpolate", ["linear"], ["zoom"], 9, 0.8, 15, 3], "line-opacity": ["case", dim, 0.08, th ? th.opacity : 0.9] } });
    } else {
      X.addLayerOnce({ id: `${PFX}data-circle`, type: "circle", source: `${PFX}data`, paint: { "circle-color": color, "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 2.5, 15, 6], "circle-opacity": ["case", dim, 0.08, th ? th.opacity : 0.9], "circle-stroke-color": "#ffffff", "circle-stroke-width": th && !th.outline ? 0 : 0.8, "circle-stroke-opacity": ["case", dim, 0.1, 0.9] } });
    }
    LAYER_IDS.forEach(id => { if (m.getLayer(id)) m.setFilter(id, filter); });
    bindMapClicks(m);
    renderSelection();
    renderLegend();
  }
  function removeMapLayers(keepData) {
    const m = X.getMap(); if (!m) return;
    X.removeByPrefix(`${PFX}data`); X.removeByPrefix(`${PFX}sel`);
    if (!keepData) { X.removeByPrefix(`${PFX}qpoly`); }
    renderLegend();
  }
  function bindMapClicks(m) {
    if (S.clickBound) return; S.clickBound = true;
    m.on("click", e => {
      if (S.drawing || X.isDrawing()) return;
      const layers = LAYER_IDS.filter(id => m.getLayer(id)); if (!layers.length) return;
      const hit = m.queryRenderedFeatures(e.point, { layers })[0]; if (!hit) return;
      const i = Number(hit.properties.__i); if (Number.isInteger(i)) select(i, { fit: false, scroll: true, from: "map" });
    });
    ["fill", "circle", "line"].forEach(s => {
      const id = `${PFX}data-${s}`;
      m.on("mouseenter", id, () => { if (!S.drawing) m.getCanvas().style.cursor = "pointer"; });
      m.on("mouseleave", id, () => { if (!S.drawing) m.getCanvas().style.cursor = ""; });
    });
  }
  function renderSelection() {
    const m = X.getMap(), d = active(); if (!m) return;
    const f = d && S.sel !== null ? d.features[S.sel] : null;
    X.setGeoJSON(`${PFX}sel`, { type: "FeatureCollection", features: f ? [{ type: "Feature", properties: {}, geometry: f.geometry }] : [] });
    X.addLayerOnce({ id: `${PFX}sel-fill`, type: "fill", source: `${PFX}sel`, filter: ["==", "$type", "Polygon"], paint: { "fill-color": "#f2b134", "fill-opacity": 0.28 } });
    X.addLayerOnce({ id: `${PFX}sel-casing`, type: "line", source: `${PFX}sel`, filter: ["!=", "$type", "Point"], paint: { "line-color": "#2d2925", "line-width": 5, "line-opacity": 0.55 } });
    X.addLayerOnce({ id: `${PFX}sel-line`, type: "line", source: `${PFX}sel`, filter: ["!=", "$type", "Point"], paint: { "line-color": "#f2b134", "line-width": 2.6 } });
    X.addLayerOnce({ id: `${PFX}sel-pt`, type: "circle", source: `${PFX}sel`, filter: ["==", "$type", "Point"], paint: { "circle-radius": 9, "circle-color": "rgba(242,177,52,.35)", "circle-stroke-color": "#f2b134", "circle-stroke-width": 3 } });
    [`${PFX}sel-fill`, `${PFX}sel-casing`, `${PFX}sel-line`, `${PFX}sel-pt`].forEach(id => { if (m.getLayer(id)) m.moveLayer(id); });
  }
  function select(i, { fit = true, scroll = true, from = "table" } = {}) {
    const d = active(); if (!d || i === null || !d.features[i]) { S.sel = null; renderSelection(); notify("sel"); return; }
    S.sel = i; renderSelection();
    if (fit) X.fitGeoJSON(d.features[i], 80);
    notify(scroll ? "sel-scroll" : "sel");
    if (from === "map") P.announce && P.announce(t("mapux.selected", { id: selLabel(d, i) }));
  }
  function selLabel(d, i) { const p = d.features[i].properties; return String(d.id_field && p[d.id_field] !== undefined && p[d.id_field] !== null ? p[d.id_field] : `#${i + 1}`); }

  // App selections (click on the app's own layers) → highlight the matching row.
  X.on("select", detail => {
    const d = active(); if (!d || !detail || !detail.properties) return;
    const props = detail.properties; const index = idIndex(d);
    const keys = [d.id_field, "unit_id", "candidate_id", "OBJECTID", "id"].filter(Boolean);
    for (const k of keys) { if (props[k] !== undefined && props[k] !== null && index.has(String(props[k]))) { select(index.get(String(props[k])), { fit: false, from: "app" }); return; } }
  });

  /* ------------------------------------------------------------------ dataset picker (shared) */
  function datasetSelectHtml(id) {
    const groups = ["intel", "interventions", "candidates", "layers"];
    const items = S.catalog || [];
    const opts = groups.map(g => {
      const rows = items.filter(d => d.group === g); if (!rows.length) return "";
      return `<optgroup label="${esc(t(`mapux.group.${g}`))}">${rows.map(d => `<option value="${esc(d.id)}"${d.id === S.dsId ? " selected" : ""}>${esc(dsLabel(d.id))}${isNum(d.feature_count) ? ` · ${esc(d.feature_count.toLocaleString(P.locale()))}` : ""}</option>`).join("")}</optgroup>`;
    }).join("");
    return `<label class="ext-field mapux-ds"><span>${esc(t("mapux.dataset"))}</span><select id="${id}"><option value=""${S.dsId ? "" : " selected"}>${esc(t("mapux.choose_dataset"))}</option>${opts}</select></label>`;
  }
  function bindDatasetSelect(root, id) {
    const sel = root.querySelector(`#${id}`); if (!sel) return;
    sel.addEventListener("change", () => setActive(sel.value));
  }
  function datasetStatusHtml() {
    const d = active();
    if (S.loadingId) return `<p class="ext-note mapux-status" role="status">${esc(t("ext.loading"))}</p>`;
    if (!d) return `<p class="ext-note mapux-status">${esc(t("mapux.no_dataset"))}</p>`;
    const parts = [esc(t("mapux.loaded", { n: d.features.length.toLocaleString(P.locale()), f: visibleFields(d).length }))];
    if (d.truncated) parts.push(`<span class="mapux-warn">${esc(t("mapux.truncated", { returned: (d.returned || d.features.length).toLocaleString(P.locale()), total: (d.total || 0).toLocaleString(P.locale()) }))}</span>`);
    if (d.viewport) parts.push(esc(t("mapux.viewport_hint", { n: (S.layerLimit || 10000).toLocaleString(P.locale()) })));
    return `<p class="ext-note mapux-status">${parts.join(" · ")}</p>`;
  }
  async function ensureCatalog(pnl) {
    try { await loadCatalog(); } catch (e) { pnl.body.innerHTML = `<p class="ext-note">${esc(t("ext.error", { msg: e.message }))}</p>`; return false; }
    return true;
  }

  /* ================================================================== TOOL 1: attribute table */
  let tablePanel = null;
  function openTable() {
    tablePanel = tablePanel || X.panel("mapux-table", { titleKey: "mapux.table.title", wide: true, icon: "▦" });
    tablePanel.show();
    ensureCatalog(tablePanel).then(ok => { if (!ok) return; if (!S.dsId) setActive("intel:mahalle"); else if (active()) renderMapData(); renderTable(); });
  }
  function computeView() {
    const d = active(); if (!d) { S.view = []; return; }
    let idx = d.features.map((_, i) => i);
    if (S.match && S.onlyMatched) idx = idx.filter(i => S.match[i]);
    const q = S.search.trim();
    if (q) {
      const ql = lower(q); const names = visibleFields(d).map(f => f.name);
      idx = idx.filter(i => { const p = d.features[i].properties; return names.some(n => p[n] !== null && p[n] !== undefined && lower(p[n]).includes(ql)); });
    }
    if (S.sortKey) {
      const k = S.sortKey, dir = S.sortDir, meta = d.fields.find(f => f.name === k);
      const coll = new Intl.Collator(P.locale(), { numeric: true, sensitivity: "base" });
      idx.sort((a, b) => {
        const va = d.features[a].properties[k], vb = d.features[b].properties[k];
        const na = va === null || va === undefined || va === "", nb = vb === null || vb === undefined || vb === "";
        if (na || nb) return na === nb ? a - b : na ? 1 : -1; // missing always last
        if (meta && meta.type === "number") return (va - vb) * dir || a - b;
        return coll.compare(String(va), String(vb)) * dir || a - b;
      });
    }
    S.view = idx;
  }
  function cellHtml(meta, v) {
    if (v === null || v === undefined || v === "") return `<td>${noData()}</td>`;
    if (meta.type === "number") return `<td class="num">${esc(fmtNum(v, digitsFor((meta.max ?? 0) - (meta.min ?? 0)) + 1))}</td>`;
    if (meta.type === "boolean") return `<td>${esc(v ? t("mapux.op.true") : t("mapux.op.false"))}</td>`;
    const s = String(v); return `<td title="${esc(s)}">${esc(s)}</td>`;
  }
  function renderTable() {
    if (!tablePanel || tablePanel.el.hidden) return;
    const d = active(), body = tablePanel.body;
    tablePanel.setProvenance(d ? d.provenance : S.catalogProv);
    const fields = d ? visibleFields(d) : [];
    body.innerHTML = `
      <div class="mapux-toolbar">
        ${datasetSelectHtml("mapuxTblDs")}
        <label class="ext-field mapux-grow"><span>${esc(t("mapux.search"))}</span><input type="search" id="mapuxTblSearch" placeholder="${esc(t("mapux.search_ph"))}" value="${esc(S.search)}"></label>
        ${d && d.viewport ? `<button type="button" class="ext-btn" data-act-mapux="reload">${esc(t("mapux.reload_view"))}</button>` : ""}
      </div>
      ${datasetStatusHtml()}
      ${S.match ? `<label class="mapux-check"><input type="checkbox" id="mapuxOnlyMatched"${S.onlyMatched ? " checked" : ""}> ${esc(t("mapux.only_matched"))}</label>` : ""}
      <div class="mapux-grid" id="mapuxGrid" tabindex="0" role="region" aria-label="${esc(t("mapux.grid_label", { name: d ? dsLabel(d.id) : "" }))}">
        ${d ? `<table class="ext-table mapux-table"><thead><tr><th scope="col" class="mapux-rowno">#</th>${fields.map(f => {
          const sorted = S.sortKey === f.name; const aria = sorted ? (S.sortDir > 0 ? "ascending" : "descending") : "none";
          return `<th scope="col" aria-sort="${aria}" class="${f.type === "number" ? "num" : ""}"><button type="button" data-sort="${esc(f.name)}" title="${esc(f.label ? `${f.label} (${f.name})` : f.name)}">${esc(f.name)}${f.unit ? ` <small>${esc(f.unit)}</small>` : ""}<span class="mapux-sort" aria-hidden="true">${sorted ? (S.sortDir > 0 ? "▲" : "▼") : ""}</span></button></th>`;
        }).join("")}</tr></thead><tbody id="mapuxTbody"></tbody></table>` : ""}
      </div>
      <div class="mapux-foot">
        <span class="ext-note" id="mapuxRowCount" aria-live="polite"></span>
        <span class="mapux-spacer"></span>
        <span class="ext-note" id="mapuxSelInfo"></span>
        <button type="button" class="ext-btn" data-act-mapux="zoomsel">${esc(t("mapux.zoom_selected"))}</button>
        <button type="button" class="ext-btn" data-act-mapux="clearsel">${esc(t("mapux.clear_selection"))}</button>
        <button type="button" class="ext-btn" data-act-mapux="csv">${esc(t("ext.download_csv"))}</button>
        <button type="button" class="ext-btn" data-act-mapux="geojson">${esc(t("ext.download_geojson"))}</button>
        <button type="button" class="ext-btn" data-act-mapux="remove">${esc(t("mapux.remove_layer"))}</button>
      </div>`;
    bindDatasetSelect(body, "mapuxTblDs");
    const search = body.querySelector("#mapuxTblSearch");
    search.addEventListener("input", debounce(() => { S.search = search.value; computeView(); paintRows(true); }, 180));
    body.querySelector("#mapuxOnlyMatched")?.addEventListener("change", ev => { S.onlyMatched = ev.target.checked; computeView(); paintRows(true); });
    body.querySelectorAll("[data-sort]").forEach(b => b.addEventListener("click", () => {
      const k = b.dataset.sort; if (S.sortKey === k) S.sortDir = -S.sortDir; else { S.sortKey = k; S.sortDir = 1; }
      renderTable();
    }));
    body.querySelectorAll("[data-act-mapux]").forEach(b => b.addEventListener("click", () => tableAction(b.dataset.actMapux)));
    const grid = body.querySelector("#mapuxGrid");
    grid.addEventListener("scroll", () => paintRows(false), { passive: true });
    grid.addEventListener("click", ev => { const tr = ev.target.closest("tr[data-i]"); if (tr) select(Number(tr.dataset.i), { fit: true, scroll: false }); });
    grid.addEventListener("keydown", ev => {
      if (!["ArrowDown", "ArrowUp", "Enter", "Home", "End"].includes(ev.key) || !S.view.length) return;
      ev.preventDefault();
      let pos = S.sel === null ? -1 : S.view.indexOf(S.sel);
      if (ev.key === "ArrowDown") pos = Math.min(S.view.length - 1, pos + 1);
      else if (ev.key === "ArrowUp") pos = Math.max(0, pos - 1);
      else if (ev.key === "Home") pos = 0;
      else if (ev.key === "End") pos = S.view.length - 1;
      else if (ev.key === "Enter" && S.sel !== null) { X.fitGeoJSON(active().features[S.sel], 80); return; }
      select(S.view[Math.max(0, pos)], { fit: false, scroll: true });
    });
    computeView(); paintRows(true);
  }
  function paintRows(reset) {
    if (!tablePanel) return;
    const d = active(), grid = tablePanel.body.querySelector("#mapuxGrid"), tb = tablePanel.body.querySelector("#mapuxTbody");
    const count = tablePanel.body.querySelector("#mapuxRowCount"), selInfo = tablePanel.body.querySelector("#mapuxSelInfo");
    if (selInfo) selInfo.textContent = d && S.sel !== null ? t("mapux.selected", { id: selLabel(d, S.sel) }) : t("mapux.no_selection");
    if (!d || !tb || !grid) { if (count) count.textContent = ""; return; }
    if (reset) grid.scrollTop = 0;
    const fields = visibleFields(d), n = S.view.length;
    const head = grid.querySelector("thead"); const hh = head ? head.offsetHeight : 30;
    const vis = Math.max(10, Math.ceil((grid.clientHeight || 340) / ROW_H) + 2);
    const start = Math.max(0, Math.floor(Math.max(0, grid.scrollTop - hh) / ROW_H) - 6), end = Math.min(n, start + vis + 12);
    let html = start > 0 ? `<tr class="mapux-spacer-row" style="height:${start * ROW_H}px" aria-hidden="true"><td colspan="${fields.length + 1}"></td></tr>` : "";
    for (let r = start; r < end; r++) {
      const i = S.view[r], p = d.features[i].properties;
      html += `<tr data-i="${i}" class="${i === S.sel ? "mapux-sel" : ""}${S.match && !S.match[i] ? " mapux-nomatch" : ""}" aria-selected="${i === S.sel}"><td class="mapux-rowno">${r + 1}</td>${fields.map(f => cellHtml(f, p[f.name])).join("")}</tr>`;
    }
    if (end < n) html += `<tr class="mapux-spacer-row" style="height:${(n - end) * ROW_H}px" aria-hidden="true"><td colspan="${fields.length + 1}"></td></tr>`;
    if (!n) html = `<tr><td colspan="${fields.length + 1}">${noData()}</td></tr>`;
    tb.innerHTML = html;
    if (count) {
      const firstVisible = Math.min(n, Math.floor(Math.max(0, grid.scrollTop) / ROW_H) + 1), lastVisible = Math.min(n, firstVisible + Math.floor((grid.clientHeight - hh) / ROW_H));
      count.textContent = `${t("mapux.rows_shown", { shown: n.toLocaleString(P.locale()), total: d.features.length.toLocaleString(P.locale()) })}${n ? ` · ${t("mapux.rows_range", { a: firstVisible.toLocaleString(P.locale()), b: Math.max(firstVisible, lastVisible).toLocaleString(P.locale()) })}` : ""}`;
    }
  }
  function scrollToSel() {
    if (!tablePanel || tablePanel.el.hidden || S.sel === null) return;
    const grid = tablePanel.body.querySelector("#mapuxGrid"); if (!grid) return;
    let pos = S.view.indexOf(S.sel);
    if (pos < 0) { // selected object hidden by search/query: clear the search so it can be shown
      if (S.search) { S.search = ""; const s = tablePanel.body.querySelector("#mapuxTblSearch"); if (s) s.value = ""; computeView(); pos = S.view.indexOf(S.sel); }
      if (pos < 0) { paintRows(false); return; }
    }
    const head = grid.querySelector("thead"), hh = head ? head.offsetHeight : 30;
    const top = pos * ROW_H, viewH = grid.clientHeight - hh;
    if (top < grid.scrollTop || top + ROW_H > grid.scrollTop + viewH) grid.scrollTop = Math.max(0, top - viewH / 2);
    paintRows(false);
  }
  function exportRows(kind) {
    const d = active(); if (!d) return;
    if (!tablePanel || tablePanel.el.hidden) computeView();
    if (!S.view.length) { X.toast(t("mapux.export_none")); return; }
    const fields = visibleFields(d).map(f => f.name);
    const name = `paretiz-mapux-${dsKey(d.id)}-${today()}`;
    if (kind === "csv") {
      const rows = S.view.map(i => { const p = d.features[i].properties, o = {}; fields.forEach(n => { o[n] = p[n]; }); const rp = repPoint(d.features[i]); o.rep_lon_4326 = rp ? +rp[0].toFixed(6) : null; o.rep_lat_4326 = rp ? +rp[1].toFixed(6) : null; return o; });
      X.download(`${name}.csv`, X.toCSV(rows, [...fields, "rep_lon_4326", "rep_lat_4326"]), "text/csv;charset=utf-8");
    } else {
      const fc = { type: "FeatureCollection", name, crs_note: "EPSG:4326", provenance: d.provenance || null,
        features: S.view.map(i => { const f = d.features[i], props = {}; fields.forEach(n => { props[n] = f.properties[n]; }); return { type: "Feature", properties: props, geometry: f.geometry }; }) };
      X.download(`${name}.geojson`, JSON.stringify(fc), "application/geo+json");
    }
  }
  function tableAction(act) {
    const d = active();
    if (act === "reload" && d) setActive(d.id, { reload: true });
    else if (act === "zoomsel" && d && S.sel !== null) X.fitGeoJSON(d.features[S.sel], 80);
    else if (act === "clearsel") select(null);
    else if (act === "csv" || act === "geojson") exportRows(act);
    else if (act === "remove") { removeMapLayers(false); S.theme = null; S.match = null; if (d) d.features.forEach(f => { f.properties.__m = 1; }); notify("theme"); }
  }

  /* ================================================================== TOOL 2: query builder */
  let queryPanel = null;
  const OPS = {
    number: ["eq", "ne", "gt", "ge", "lt", "le", "between", "empty", "nempty"],
    text: ["eq", "ne", "contains", "ncontains", "starts", "in", "empty", "nempty"],
    boolean: ["true", "false", "empty"]
  };
  const NO_VALUE = new Set(["empty", "nempty", "true", "false"]);
  function openQuery() {
    queryPanel = queryPanel || X.panel("mapux-query", { titleKey: "mapux.query.title", icon: "⧩" });
    queryPanel.show();
    ensureCatalog(queryPanel).then(ok => { if (!ok) return; if (!S.dsId) setActive("intel:mahalle"); else if (active()) renderMapData(); renderQuery(); });
  }
  function predicate(rows, comb, poly) {
    const d = active();
    const tests = rows.filter(r => r.field).map(r => {
      const meta = d.fields.find(f => f.name === r.field) || { type: "text" }; const k = r.field;
      const empty = v => v === null || v === undefined || v === "";
      if (r.op === "empty") return p => empty(p[k]);
      if (r.op === "nempty") return p => !empty(p[k]);
      if (r.op === "true") return p => p[k] === true;
      if (r.op === "false") return p => p[k] === false;
      if (meta.type === "number") {
        const a = parseNum(r.v), b = parseNum(r.v2);
        if (a === null) return () => false;
        const cmp = { eq: v => v === a, ne: v => v !== a, gt: v => v > a, ge: v => v >= a, lt: v => v < a, le: v => v <= a,
          between: v => b === null ? v >= a : v >= Math.min(a, b) && v <= Math.max(a, b) }[r.op] || (() => false);
        return p => isNum(p[k]) && cmp(p[k]);
      }
      const q = lower(r.v ?? "").trim();
      if (r.op === "in") { const set = new Set(q.split(",").map(s => s.trim()).filter(Boolean)); return p => !empty(p[k]) && set.has(lower(p[k]).trim()); }
      const f = { eq: s => s === q, ne: s => s !== q, contains: s => s.includes(q), ncontains: s => !s.includes(q), starts: s => s.startsWith(q) }[r.op] || (() => false);
      return p => (empty(p[k]) ? (r.op === "ne" || r.op === "ncontains") : f(lower(p[k]).trim()));
    });
    const attr = !tests.length ? () => true : comb === "any" ? p => tests.some(fn => fn(p)) : p => tests.every(fn => fn(p));
    return poly ? (f => inPolygon(repPoint(f), poly) && attr(f.properties)) : (f => attr(f.properties));
  }
  function evalQuery() {
    const d = active(); if (!d) return null;
    const pred = predicate(S.queryRows, S.queryComb, S.queryPoly);
    const m = new Uint8Array(d.features.length); let n = 0;
    d.features.forEach((f, i) => { if (pred(f)) { m[i] = 1; n++; } });
    return { mask: m, n };
  }
  function renderQuery() {
    if (!queryPanel || queryPanel.el.hidden) return;
    const d = active(), body = queryPanel.body;
    queryPanel.setProvenance(d ? d.provenance : S.catalogProv);
    const fields = d ? visibleFields(d) : [];
    const fieldOpts = sel => fields.map(f => `<option value="${esc(f.name)}"${f.name === sel ? " selected" : ""}>${esc(f.name)}${f.label && P.lang() === "tr" ? ` · ${esc(f.label)}` : ""}</option>`).join("");
    const rowHtml = (r, i) => {
      const meta = fields.find(f => f.name === r.field) || fields[0] || { type: "text" };
      const ops = OPS[meta.type] || OPS.text;
      if (!ops.includes(r.op)) r.op = ops[0];
      const numeric = meta.type === "number";
      return `<div class="mapux-qrow" data-row="${i}" role="group" aria-label="${esc(t("mapux.query.field"))} ${i + 1}">
        <select data-k="field" aria-label="${esc(t("mapux.query.field"))}">${fieldOpts(r.field)}</select>
        <select data-k="op" aria-label="${esc(t("mapux.query.op"))}">${ops.map(o => `<option value="${o}"${o === r.op ? " selected" : ""}>${esc(t(`mapux.op.${o}`))}</option>`).join("")}</select>
        ${NO_VALUE.has(r.op) ? "" : `<input data-k="v" type="text" inputmode="${numeric ? "decimal" : "text"}" value="${esc(r.v ?? "")}" aria-label="${esc(t("mapux.query.value"))}" placeholder="${esc(numeric && isNum(meta.min) ? `${fmtNum(meta.min, 3)} … ${fmtNum(meta.max, 3)}` : t("mapux.query.value"))}">`}
        ${r.op === "between" ? `<input data-k="v2" type="text" inputmode="decimal" value="${esc(r.v2 ?? "")}" aria-label="${esc(t("mapux.query.value2"))}" placeholder="${esc(t("mapux.query.value2"))}">` : ""}
        <button type="button" class="ext-panel-btn" data-rm="${i}" aria-label="${esc(t("mapux.query.remove"))}" title="${esc(t("mapux.query.remove"))}">×</button>
      </div>`;
    };
    body.innerHTML = `
      ${datasetSelectHtml("mapuxQDs")}
      ${datasetStatusHtml()}
      ${d ? `
      <div class="ext-row"><span class="mapux-lbl">${esc(t("mapux.query.comb"))}</span>
        <div class="mapux-seg" role="radiogroup" aria-label="${esc(t("mapux.query.comb"))}">
          <button type="button" role="radio" aria-checked="${S.queryComb === "all"}" data-comb="all">${esc(t("mapux.query.all"))}</button>
          <button type="button" role="radio" aria-checked="${S.queryComb === "any"}" data-comb="any">${esc(t("mapux.query.any"))}</button>
        </div></div>
      <div class="mapux-qrows">${S.queryRows.map(rowHtml).join("") || `<p class="ext-note">${esc(t("mapux.query.no_rows"))}</p>`}</div>
      <div class="ext-row"><button type="button" class="ext-btn" data-q="add">${esc(t("mapux.query.add"))}</button></div>
      <fieldset class="mapux-fs"><legend>${esc(t("mapux.query.location"))}</legend>
        <div class="ext-row"><button type="button" class="ext-btn" data-q="draw" aria-pressed="${Boolean(S.queryPoly)}">${esc(t("mapux.query.draw"))}</button>
        ${S.queryPoly ? `<button type="button" class="ext-btn" data-q="clearpoly">${esc(t("mapux.query.clear_poly"))}</button>` : ""}</div>
        <p class="ext-note">${esc(t(S.queryPoly ? "mapux.query.poly_on" : "mapux.query.poly_off"))}</p>
      </fieldset>
      <fieldset class="mapux-fs"><legend>${esc(t("mapux.query.mode"))}</legend>
        <label class="mapux-check"><input type="radio" name="mapuxQMode" value="highlight"${S.matchMode === "highlight" ? " checked" : ""}> ${esc(t("mapux.query.mode_highlight"))}</label>
        <label class="mapux-check"><input type="radio" name="mapuxQMode" value="filter"${S.matchMode === "filter" ? " checked" : ""}> ${esc(t("mapux.query.mode_filter"))}</label>
      </fieldset>
      <p class="mapux-count" id="mapuxQCount" aria-live="polite"></p>
      <div class="ext-row">
        <button type="button" class="ext-btn primary" data-q="apply">${esc(t("mapux.query.apply"))}</button>
        <button type="button" class="ext-btn" data-q="clear">${esc(t("mapux.query.clear"))}</button>
        <button type="button" class="ext-btn" data-q="table">${esc(t("mapux.query.open_table"))}</button>
      </div>` : ""}`;
    bindDatasetSelect(body, "mapuxQDs");
    if (!d) return;
    const live = debounce(updateCount, 120);
    body.querySelectorAll(".mapux-qrow").forEach(rowEl => {
      const i = Number(rowEl.dataset.row);
      rowEl.querySelectorAll("[data-k]").forEach(inp => {
        const ev = inp.tagName === "SELECT" ? "change" : "input";
        inp.addEventListener(ev, () => {
          S.queryRows[i][inp.dataset.k] = inp.value;
          if (inp.dataset.k !== "v" && inp.dataset.k !== "v2") { if (inp.dataset.k === "field") { S.queryRows[i].v = ""; S.queryRows[i].v2 = ""; } renderQuery(); } else live();
        });
      });
    });
    body.querySelectorAll("[data-rm]").forEach(b => b.addEventListener("click", () => { S.queryRows.splice(Number(b.dataset.rm), 1); renderQuery(); }));
    body.querySelectorAll("[data-comb]").forEach(b => b.addEventListener("click", () => { S.queryComb = b.dataset.comb; renderQuery(); }));
    body.querySelectorAll("input[name=mapuxQMode]").forEach(r => r.addEventListener("change", () => { S.matchMode = r.value; if (S.match) renderMapData(); }));
    body.querySelectorAll("[data-q]").forEach(b => b.addEventListener("click", () => queryAction(b.dataset.q)));
    updateCount();
  }
  function updateCount() {
    if (!queryPanel) return; const el = queryPanel.body.querySelector("#mapuxQCount"); const d = active(); if (!el || !d) return;
    const r = evalQuery(); el.textContent = t("mapux.query.count", { n: r.n.toLocaleString(P.locale()), total: d.features.length.toLocaleString(P.locale()) });
  }
  function applyMatch(mask) {
    const d = active(); if (!d) return;
    S.match = mask;
    d.features.forEach((f, i) => { f.properties.__m = mask ? mask[i] : 1; });
    renderMapData(); renderQpoly(); notify("match");
  }
  function renderQpoly() {
    const m = X.getMap(); if (!m) return;
    X.setGeoJSON(`${PFX}qpoly`, { type: "FeatureCollection", features: S.queryPoly ? [S.queryPoly] : [] });
    X.addLayerOnce({ id: `${PFX}qpoly-line`, type: "line", source: `${PFX}qpoly`, paint: { "line-color": "#c96e52", "line-width": 2, "line-dasharray": [3, 2] } });
    if (m.getLayer(`${PFX}qpoly-line`)) m.moveLayer(`${PFX}qpoly-line`);
  }
  async function queryAction(act) {
    const d = active(); if (!d) return;
    if (act === "add") { const f = visibleFields(d).find(x => x.type === "number") || visibleFields(d)[0]; S.queryRows.push({ field: f ? f.name : "", op: "", v: "", v2: "" }); renderQuery(); return; }
    if (act === "clearpoly") { S.queryPoly = null; renderQpoly(); renderQuery(); return; }
    if (act === "draw") {
      S.drawing = true;
      try { const poly = await X.draw("polygon"); S.queryPoly = poly; X.clearDraw(); renderQpoly(); }
      catch (_) { X.toast(t("mapux.query.draw_failed")); }
      finally { setTimeout(() => { S.drawing = false; }, 50); }
      renderQuery(); return;
    }
    if (act === "apply") {
      const r = evalQuery();
      const trivial = !S.queryRows.some(x => x.field) && !S.queryPoly;
      applyMatch(trivial ? null : r.mask);
      X.toast(t("mapux.query.applied", { n: r.n.toLocaleString(P.locale()) }));
      return;
    }
    if (act === "clear") { S.queryRows = []; S.queryPoly = null; applyMatch(null); renderQuery(); X.toast(t("mapux.query.cleared")); return; }
    if (act === "table") { S.onlyMatched = true; openTable(); }
  }

  /* ================================================================== TOOL 3: thematic */
  let themePanel = null;
  function numericFields(d) { return d ? visibleFields(d).filter(f => f.type === "number" && !/^(OBJECTID|__)/.test(f.name)) : []; }
  function buildTheme(field, o) {
    const d = active(); if (!d || !field) return null;
    const values = d.features.map(f => f.properties[field]).filter(isNum);
    if (!values.length) return { field, empty: true };
    let br = X.breaks(values, o.k, o.method).filter(isNum);
    br = [...new Set(br.map(v => +v.toPrecision(12)))].sort((a, b) => a - b);
    const min = Math.min(...values), max = Math.max(...values);
    br = br.filter(b => b > min && b <= max);
    const k = br.length + 1;
    let colors = X.ramp(o.ramp, Math.max(2, o.k)).slice();
    if (k < colors.length) colors = X.ramp(o.ramp, Math.max(2, k)).slice(0, k);
    if (k === 1) colors = [X.ramp(o.ramp, 3)[1]];
    if (o.reverse) colors.reverse();
    const counts = new Array(k).fill(0);
    values.forEach(v => { let c = 0; while (c < br.length && v >= br[c]) c++; counts[c]++; });
    const sorted = values.slice().sort((a, b) => a - b);
    const median = sorted.length % 2 ? sorted[(sorted.length - 1) / 2] : (sorted[sorted.length / 2 - 1] + sorted[sorted.length / 2]) / 2;
    return { field, method: o.method, kReq: o.k, k, breaks: br, colors, counts, min, max, median, n: values.length, missing: d.features.length - values.length, opacity: o.opacity, outline: o.outline, values, ramp: o.ramp, reverse: o.reverse };
  }
  function openThematic() {
    themePanel = themePanel || X.panel("mapux-thematic", { titleKey: "mapux.thematic.title", icon: "◧" });
    themePanel.show();
    ensureCatalog(themePanel).then(ok => { if (!ok) return; if (!S.dsId) setActive("intel:mahalle"); else if (active()) renderMapData(); renderThematic(); });
  }
  function applyTheme() {
    const o = S.themeOpts; const th = buildTheme(o.field, o);
    S.theme = th && !th.empty ? th : null;
    renderMapData(); refreshCompareTheme(); notify("theme");
  }
  function renderThematic() {
    if (!themePanel || themePanel.el.hidden) return;
    const d = active(), body = themePanel.body, o = S.themeOpts;
    themePanel.setProvenance(d ? d.provenance : S.catalogProv);
    const nf = numericFields(d);
    if (d && nf.length && !nf.some(f => f.name === o.field)) o.field = "";
    const rampSw = r => X.ramp(r, 5).map(c => `<i style="background:${c}"></i>`).join("");
    const th = S.theme;
    body.innerHTML = `
      ${datasetSelectHtml("mapuxThDs")}
      ${datasetStatusHtml()}
      ${d && !nf.length ? `<p class="ext-note">${esc(t("mapux.th.no_numeric"))}</p>` : ""}
      ${d && nf.length ? `
      <label class="ext-field"><span>${esc(t("mapux.th.field"))}</span><select id="mapuxThField"><option value="">—</option>${nf.map(f => `<option value="${esc(f.name)}"${f.name === o.field ? " selected" : ""}>${esc(fieldLabel(f))}${f.unit ? ` (${esc(f.unit)})` : ""}</option>`).join("")}</select></label>
      <div class="mapux-grid2">
        <label class="ext-field"><span>${esc(t("mapux.th.method"))}</span><select id="mapuxThMethod">${["quantile", "equal", "jenks"].map(m => `<option value="${m}"${m === o.method ? " selected" : ""}>${esc(t(`mapux.th.${m}`))}</option>`).join("")}</select></label>
        <label class="ext-field"><span>${esc(t("mapux.th.classes"))} · <output id="mapuxThKOut">${o.k}</output></span><input type="range" id="mapuxThK" min="3" max="7" step="1" value="${o.k}"></label>
      </div>
      <div class="ext-field"><span id="mapuxRampLbl">${esc(t("mapux.th.ramp"))}</span>
        <div class="mapux-ramps" role="radiogroup" aria-labelledby="mapuxRampLbl">${["teal", "heat", "diverge", "grey"].map(r => `<button type="button" role="radio" aria-checked="${r === o.ramp}" data-ramp="${r}" title="${esc(t(`mapux.th.ramp_${r}`))}"><span class="mapux-ramp-sw" aria-hidden="true">${rampSw(r)}</span><span>${esc(t(`mapux.th.ramp_${r}`))}</span></button>`).join("")}</div></div>
      <div class="ext-row">
        <label class="mapux-check"><input type="checkbox" id="mapuxThRev"${o.reverse ? " checked" : ""}> ${esc(t("mapux.th.reverse"))}</label>
        <label class="mapux-check"><input type="checkbox" id="mapuxThOutline"${o.outline ? " checked" : ""}> ${esc(t("mapux.th.outline"))}</label>
        <label class="mapux-check"><input type="checkbox" id="mapuxThLegend"${S.legendOn ? " checked" : ""}> ${esc(t("mapux.th.legend_toggle"))}</label>
      </div>
      <label class="ext-field"><span>${esc(t("mapux.th.opacity"))} · <output id="mapuxThOpOut">${Math.round(o.opacity * 100)}%</output></span><input type="range" id="mapuxThOp" min="0.1" max="1" step="0.05" value="${o.opacity}"></label>
      ${th ? `<p class="ext-note">${esc(t("mapux.th.stats", { n: th.n.toLocaleString(P.locale()), miss: th.missing.toLocaleString(P.locale()), min: fmtNum(th.min, digitsFor(th.max - th.min) + 1), med: fmtNum(th.median, digitsFor(th.max - th.min) + 1), max: fmtNum(th.max, digitsFor(th.max - th.min) + 1) }))}${th.k < th.kReq ? ` · ${esc(t("mapux.th.classes_merged", { k: th.k }))}` : ""}</p>
        <div class="mapux-legend-inline">${legendRowsHtml(th)}</div>
        <div class="ext-chart mapux-hist" id="mapuxHist" role="img" aria-label="${esc(t("mapux.th.hist"))}"></div>` : (o.field ? `<p class="ext-note">${noData()}</p>` : "")}
      <div class="ext-row"><button type="button" class="ext-btn" id="mapuxThRemove"${th ? "" : " disabled"}>${esc(t("mapux.th.remove"))}</button></div>` : ""}`;
    bindDatasetSelect(body, "mapuxThDs");
    if (!d || !nf.length) return;
    const q = s => body.querySelector(s);
    q("#mapuxThField").addEventListener("change", e => { o.field = e.target.value; applyTheme(); renderThematic(); });
    q("#mapuxThMethod").addEventListener("change", e => { o.method = e.target.value; applyTheme(); renderThematic(); });
    q("#mapuxThK").addEventListener("input", e => { q("#mapuxThKOut").textContent = e.target.value; });
    q("#mapuxThK").addEventListener("change", e => { o.k = Number(e.target.value); applyTheme(); renderThematic(); });
    body.querySelectorAll("[data-ramp]").forEach(b => b.addEventListener("click", () => { o.ramp = b.dataset.ramp; applyTheme(); renderThematic(); }));
    q("#mapuxThRev").addEventListener("change", e => { o.reverse = e.target.checked; applyTheme(); renderThematic(); });
    q("#mapuxThOutline").addEventListener("change", e => { o.outline = e.target.checked; applyTheme(); });
    q("#mapuxThLegend").addEventListener("change", e => { S.legendOn = e.target.checked; renderLegend(); });
    q("#mapuxThOp").addEventListener("input", e => { o.opacity = Number(e.target.value); q("#mapuxThOpOut").textContent = `${Math.round(o.opacity * 100)}%`; if (S.theme) { S.theme.opacity = o.opacity; renderMapData(); refreshCompareTheme(); } });
    q("#mapuxThRemove").addEventListener("click", () => { o.field = ""; S.theme = null; renderMapData(); refreshCompareTheme(); renderThematic(); notify("theme"); });
    if (th) renderHistogram(q("#mapuxHist"), th);
  }
  function classRanges(th) {
    const dg = digitsFor(th.max - th.min) + 1;
    const edges = [th.min, ...th.breaks, th.max];
    return th.colors.map((c, i) => ({ color: c, from: edges[i], to: edges[i + 1], count: th.counts[i], label: `${fmtNum(edges[i], dg)} – ${fmtNum(edges[i + 1], dg)}` }));
  }
  function legendRowsHtml(th) {
    return classRanges(th).map(r => `<div><i style="background:${r.color}"></i><span>${esc(r.label)}</span><small>${esc(r.count.toLocaleString(P.locale()))}</small></div>`).join("")
      + (th.missing ? `<div><i style="background:${NODATA_COLOR}"></i><span>${esc(t("mapux.legend.nodata", { n: th.missing.toLocaleString(P.locale()) }))}</span></div>` : "");
  }
  function renderHistogram(el, th) {
    if (!el) return;
    const bins = Math.min(30, Math.max(8, Math.round(Math.sqrt(th.n))));
    const lo = th.min, hi = th.max, w = (hi - lo) / bins || 1;
    const counts = new Array(bins).fill(0);
    th.values.forEach(v => { counts[Math.min(bins - 1, Math.floor((v - lo) / w))]++; });
    const dg = digitsFor(hi - lo) + 1;
    const colorAt = x => { let c = 0; while (c < th.breaks.length && x >= th.breaks[c]) c++; return th.colors[c]; };
    const data = counts.map((c, i) => { const x0 = lo + i * w; return { value: [x0 + w / 2, c], itemStyle: { color: colorAt(x0 + w / 2) } }; });
    X.chart(el, theme => ({
      grid: { left: 44, right: 26, top: 44, bottom: 34 },
      title: { text: t("mapux.th.hist"), left: 0, top: 0, textStyle: { fontSize: 12, fontWeight: 600, color: theme.text } },
      tooltip: { trigger: "item", formatter: p => `${esc(fmtNum(p.value[0] - w / 2, dg))} – ${esc(fmtNum(p.value[0] + w / 2, dg))}: <b>${esc(p.value[1].toLocaleString(P.locale()))}</b>` },
      xAxis: { type: "value", min: lo, max: hi, axisLabel: { color: theme.muted, fontSize: 10, formatter: v => fmtNum(v, dg) }, splitLine: { show: false }, axisLine: { lineStyle: { color: theme.grid } } },
      yAxis: { type: "value", name: t("mapux.th.hist_y"), nameTextStyle: { color: theme.muted, fontSize: 10 }, axisLabel: { color: theme.muted, fontSize: 10 }, splitLine: { lineStyle: { color: theme.grid } } },
      series: [{ type: "bar", data, barWidth: "92%", barGap: 0,
        markLine: { symbol: "none", silent: true, label: { show: false }, lineStyle: { color: theme.text, type: "dashed", width: 1 }, data: th.breaks.map(b => ({ xAxis: b })) } }]
    }));
  }
  /* legend overlay on the map */
  function renderLegend() {
    const host = document.getElementById("scene"); if (!host) return;
    let el = document.getElementById("mapuxLegend");
    const th = S.theme, d = active();
    if (!th || !S.legendOn || !d) { if (el) el.hidden = true; return; }
    if (!el) {
      el = document.createElement("aside"); el.id = "mapuxLegend"; el.className = "mapux-legend";
      el.addEventListener("click", ev => { if (ev.target.closest("[data-legend-close]")) { S.legendOn = false; el.hidden = true; const cb = themePanel && themePanel.body.querySelector("#mapuxThLegend"); if (cb) cb.checked = false; } });
      host.appendChild(el);
    }
    const meta = fieldMeta(th.field) || { name: th.field };
    el.hidden = false;
    el.setAttribute("aria-label", fieldLabel(meta));
    el.innerHTML = `<header><strong>${esc(fieldLabel(meta))}</strong>${meta.unit ? `<span class="mapux-unit">${esc(meta.unit)}</span>` : ""}<button type="button" class="ext-panel-btn" data-legend-close aria-label="${esc(t("mapux.legend.close"))}" title="${esc(t("mapux.legend.close"))}">×</button></header>
      <div class="mapux-legend-rows">${legendRowsHtml(th)}</div>
      <footer>${esc(dsLabel(d.id))} · ${esc(t("mapux.legend.method", { method: t(`mapux.th.${th.method}`), k: th.k }))}</footer>`;
  }

  /* ================================================================== TOOL 4: swipe compare */
  let cmpPanel = null;
  const BASEMAPS = ["local", "positron", "dark", "osm", "satellite", "topo"];
  function openCompare() {
    cmpPanel = cmpPanel || X.panel("mapux-compare", { titleKey: "mapux.compare.title", icon: "◫" });
    cmpPanel.show();
    loadCatalog().catch(() => null).finally(renderComparePanel);
  }
  function renderComparePanel() {
    if (!cmpPanel || cmpPanel.el.hidden) return;
    const o = S.cmpOpts, d = active(), nf = numericFields(d), body = cmpPanel.body;
    cmpPanel.setProvenance(d ? d.provenance : S.catalogProv);
    body.innerHTML = `
      <p class="ext-note">${esc(t("mapux.cmp.left_note"))}</p>
      <label class="ext-field"><span>${esc(t("mapux.cmp.right"))}</span><select id="mapuxCmpBm">${BASEMAPS.map(b => `<option value="${b}"${b === o.basemap ? " selected" : ""}>${esc(t(`mapux.bm.${b}`))}</option>`).join("")}</select></label>
      <label class="ext-field"><span>${esc(t("mapux.cmp.theme_b"))}${d ? ` · ${esc(dsLabel(d.id))}` : ""}</span><select id="mapuxCmpField"${nf.length ? "" : " disabled"}><option value="">${esc(t("mapux.cmp.none"))}</option>${nf.map(f => `<option value="${esc(f.name)}"${f.name === o.field ? " selected" : ""}>${esc(fieldLabel(f))}${f.unit ? ` (${esc(f.unit)})` : ""}</option>`).join("")}</select></label>
      <p class="ext-note">${esc(t("mapux.cmp.theme_b_note"))}</p>
      <label class="ext-field"><span>${esc(t("mapux.cmp.position"))} · <output id="mapuxCmpPosOut">${Math.round(o.pos)}%</output></span><input type="range" id="mapuxCmpPos" min="0" max="100" step="1" value="${Math.round(o.pos)}"></label>
      <div class="ext-row"><button type="button" class="ext-btn primary" id="mapuxCmpToggle" aria-pressed="${Boolean(S.cmp)}">${esc(t(S.cmp ? "mapux.cmp.stop" : "mapux.cmp.start"))}</button></div>
      <p class="ext-note">${esc(t("mapux.cmp.offline_note"))}</p>`;
    const q = s => body.querySelector(s);
    q("#mapuxCmpBm").addEventListener("change", e => { o.basemap = e.target.value; if (S.cmp) rebuildCompareStyle(); });
    q("#mapuxCmpField").addEventListener("change", e => { o.field = e.target.value; if (S.cmp) rebuildCompareStyle(); });
    q("#mapuxCmpPos").addEventListener("input", e => { o.pos = Number(e.target.value); q("#mapuxCmpPosOut").textContent = `${o.pos}%`; positionSwipe(); });
    q("#mapuxCmpToggle").addEventListener("click", () => { S.cmp ? stopCompare() : startCompare(); renderComparePanel(); });
  }
  function compareStyle() {
    const m = X.getMap(), o = S.cmpOpts, theme = document.documentElement.dataset.theme;
    const style = { version: 8, sources: {}, layers: [] };
    if (o.basemap === "local") {
      Object.assign(style.sources, P.localBasemapSources());
      style.layers.push(...P.localBasemapLayers(theme, "visible"));
    } else {
      const src = m && m.getStyle().sources[o.basemap];
      style.layers.push({ id: `${PFX}cmp-bg`, type: "background", paint: { "background-color": theme === "dark" ? "#1b1916" : "#f3eee5" } });
      if (src) { style.sources[o.basemap] = src; style.layers.push({ id: `${PFX}cmp-raster`, type: "raster", source: o.basemap }); }
    }
    const d = active();
    if (d && o.field) {
      const th = buildTheme(o.field, { ...S.themeOpts, field: o.field });
      if (th && !th.empty) {
        style.sources[`${PFX}cmp-data`] = { type: "geojson", data: d };
        const color = themeColorExpr(th), kind = geomKind(d);
        if (kind === "polygon") {
          style.layers.push({ id: `${PFX}cmp-fill`, type: "fill", source: `${PFX}cmp-data`, paint: { "fill-color": color, "fill-opacity": th.opacity } });
          if (th.outline) style.layers.push({ id: `${PFX}cmp-line`, type: "line", source: `${PFX}cmp-data`, paint: { "line-color": theme === "dark" ? "rgba(255,255,255,.55)" : "rgba(45,41,37,.55)", "line-width": 0.6 } });
        } else if (kind === "line") style.layers.push({ id: `${PFX}cmp-line`, type: "line", source: `${PFX}cmp-data`, paint: { "line-color": color, "line-width": 2, "line-opacity": th.opacity } });
        else style.layers.push({ id: `${PFX}cmp-pt`, type: "circle", source: `${PFX}cmp-data`, paint: { "circle-color": color, "circle-radius": 4, "circle-opacity": th.opacity } });
        S.cmpTheme = th;
      }
    } else S.cmpTheme = null;
    return style;
  }
  function startCompare() {
    const m = X.getMap(); if (!m || !window.maplibregl) { X.toast(t("ext.map_not_ready")); return; }
    const wrap = document.createElement("div"); wrap.className = "mapux-cmp"; wrap.id = "mapuxCompare";
    wrap.innerHTML = `<div class="mapux-cmp-map" aria-hidden="true"></div>
      <span class="mapux-cmp-chip mapux-cmp-chip-l" aria-hidden="true"></span><span class="mapux-cmp-chip mapux-cmp-chip-r" aria-hidden="true"></span>
      <div class="mapux-cmp-handle" role="slider" tabindex="0" aria-valuemin="0" aria-valuemax="100"><span aria-hidden="true">⟷</span></div>`;
    const container = m.getContainer();
    const ctrl = container.querySelector(".maplibregl-control-container");
    container.insertBefore(wrap, ctrl || null);
    const mapDiv = wrap.querySelector(".mapux-cmp-map");
    const c = m.getCenter();
    const cmap = new window.maplibregl.Map({ container: mapDiv, style: compareStyle(), center: [c.lng, c.lat], zoom: m.getZoom(), bearing: m.getBearing(), pitch: m.getPitch(), interactive: false, attributionControl: false, fadeDuration: 0 });
    const sync = () => cmap.jumpTo({ center: m.getCenter(), zoom: m.getZoom(), bearing: m.getBearing(), pitch: m.getPitch() });
    const resize = () => cmap.resize();
    m.on("move", sync); m.on("resize", resize);
    const handle = wrap.querySelector(".mapux-cmp-handle");
    handle.addEventListener("pointerdown", ev => {
      ev.preventDefault(); handle.setPointerCapture(ev.pointerId);
      const move = e => { const r = wrap.getBoundingClientRect(); S.cmpOpts.pos = Math.max(0, Math.min(100, (e.clientX - r.left) / r.width * 100)); positionSwipe(); };
      const up = () => { handle.removeEventListener("pointermove", move); handle.removeEventListener("pointerup", up); syncPosInput(); };
      handle.addEventListener("pointermove", move); handle.addEventListener("pointerup", up);
    });
    handle.addEventListener("keydown", ev => {
      const step = ev.shiftKey ? 10 : 2;
      if (ev.key === "ArrowLeft") S.cmpOpts.pos = Math.max(0, S.cmpOpts.pos - step);
      else if (ev.key === "ArrowRight") S.cmpOpts.pos = Math.min(100, S.cmpOpts.pos + step);
      else if (ev.key === "Home") S.cmpOpts.pos = 0; else if (ev.key === "End") S.cmpOpts.pos = 100; else return;
      ev.preventDefault(); positionSwipe(); syncPosInput();
    });
    S.cmp = { map: cmap, wrap, sync, resize, mainMap: m };
    positionSwipe();
  }
  function syncPosInput() { if (!cmpPanel) return; const i = cmpPanel.body.querySelector("#mapuxCmpPos"), o = cmpPanel.body.querySelector("#mapuxCmpPosOut"); if (i) i.value = String(Math.round(S.cmpOpts.pos)); if (o) o.textContent = `${Math.round(S.cmpOpts.pos)}%`; }
  function positionSwipe() {
    if (!S.cmp) return; const { wrap } = S.cmp, pos = S.cmpOpts.pos;
    wrap.querySelector(".mapux-cmp-map").style.clipPath = `inset(0 0 0 ${pos}%)`;
    const h = wrap.querySelector(".mapux-cmp-handle"); h.style.left = `${pos}%`;
    h.setAttribute("aria-valuenow", String(Math.round(pos))); h.setAttribute("aria-label", t("mapux.cmp.handle"));
    h.setAttribute("aria-valuetext", `${Math.round(pos)}%`);
    const l = wrap.querySelector(".mapux-cmp-chip-l"), r = wrap.querySelector(".mapux-cmp-chip-r");
    l.textContent = t("mapux.cmp.left_chip");
    const meta = S.cmpTheme ? fieldMeta(S.cmpTheme.field) : null;
    r.textContent = `${t(`mapux.bm.${S.cmpOpts.basemap}`)}${meta ? ` + ${fieldLabel(meta)}` : ""}`;
    l.style.right = `calc(${100 - pos}% + 14px)`; r.style.left = `calc(${pos}% + 14px)`;
    l.hidden = pos < 12; r.hidden = pos > 88;
    renderCmpLegend();
  }
  /** Legend of the right-hand (compare) thematic state; the left side keeps the main map legend. */
  function renderCmpLegend() {
    if (!S.cmp) return;
    let el = S.cmp.wrap.querySelector(".mapux-cmp-legend");
    const th = S.cmpTheme;
    const key = th ? `${P.lang()}|${th.field}|${th.method}|${th.k}|${th.breaks.join(",")}|${th.colors.join(",")}` : "";
    if (!th) { if (el) el.hidden = true; return; }
    if (!el) { el = document.createElement("aside"); el.className = "mapux-legend mapux-cmp-legend"; S.cmp.wrap.appendChild(el); }
    el.hidden = S.cmpOpts.pos > 88;
    if (el.dataset.key === key) return;
    el.dataset.key = key;
    const meta = fieldMeta(th.field) || { name: th.field };
    el.setAttribute("aria-label", `${t("mapux.cmp.right_legend")}: ${fieldLabel(meta)}`);
    el.innerHTML = `<header><strong>${esc(fieldLabel(meta))}</strong>${meta.unit ? `<span class="mapux-unit">${esc(meta.unit)}</span>` : ""}</header>
      <div class="mapux-legend-rows">${legendRowsHtml(th)}</div>
      <footer>${esc(t("mapux.cmp.right_legend"))} · ${esc(t("mapux.legend.method", { method: t(`mapux.th.${th.method}`), k: th.k }))}</footer>`;
  }
  function rebuildCompareStyle() { if (!S.cmp) return; S.cmp.map.setStyle(compareStyle()); positionSwipe(); }
  function refreshCompareTheme() { if (S.cmp && S.cmpOpts.field) rebuildCompareStyle(); }
  function stopCompare() {
    if (!S.cmp) return; const { map, wrap, sync, resize, mainMap } = S.cmp;
    mainMap.off("move", sync); mainMap.off("resize", resize);
    try { map.remove(); } catch (_) { /* already gone */ }
    wrap.remove(); S.cmp = null; S.cmpTheme = null;
  }
  X.on("theme", () => { if (S.cmp && S.cmpOpts.basemap === "local") P.recolorLocalBasemap(S.cmp.map, document.documentElement.dataset.theme); if (S.theme) renderMapData(); });

  /* ================================================================== TOOL 5: view & print */
  let viewPanel = null, viewTab = "bookmarks";
  function openView(args) {
    viewPanel = viewPanel || X.panel("mapux-view", { titleKey: "mapux.view.title", icon: "⌖" });
    if (args && args.tab) viewTab = args.tab;
    viewPanel.show(); viewPanel.setProvenance({ status: "exploratory", assumptions: [t("mapux.pr.crs")] });
    renderView();
  }
  function renderView() {
    if (!viewPanel || viewPanel.el.hidden) return;
    const tabs = ["bookmarks", "layers", "print", "coords"];
    viewPanel.body.innerHTML = `<div class="ext-tabs" role="tablist">${tabs.map(k => `<button type="button" role="tab" id="mapuxTab-${k}" aria-controls="mapuxTabPanel" aria-selected="${k === viewTab}" tabindex="${k === viewTab ? 0 : -1}" data-tab="${k}">${esc(t(`mapux.tab.${k}`))}</button>`).join("")}</div>
      <div id="mapuxTabPanel" role="tabpanel" aria-labelledby="mapuxTab-${viewTab}" class="mapux-tabpanel"></div>`;
    const tl = viewPanel.body.querySelector("[role=tablist]");
    tl.addEventListener("click", ev => { const b = ev.target.closest("[data-tab]"); if (b) { viewTab = b.dataset.tab; renderView(); viewPanel.body.querySelector(`#mapuxTab-${viewTab}`)?.focus(); } });
    tl.addEventListener("keydown", ev => {
      if (ev.key !== "ArrowRight" && ev.key !== "ArrowLeft") return;
      const i = tabs.indexOf(viewTab); viewTab = tabs[(i + (ev.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length]; renderView(); viewPanel.body.querySelector(`#mapuxTab-${viewTab}`)?.focus();
    });
    const panelEl = viewPanel.body.querySelector("#mapuxTabPanel");
    ({ bookmarks: renderBookmarks, layers: renderLayers, print: renderPrint, coords: renderCoords })[viewTab](panelEl);
  }

  /* ---- bookmarks ---- */
  function loadBookmarks() {
    const raw = lsGet(BOOKMARK_KEY);
    if (raw) { try { const arr = JSON.parse(raw); if (Array.isArray(arr)) S.bookmarks = arr.filter(b => b && Array.isArray(b.center) && isNum(b.zoom)); } catch (_) { /* ignore corrupt entry */ } }
  }
  function saveBookmarks() { lsSet(BOOKMARK_KEY, JSON.stringify(S.bookmarks)); }
  function renderBookmarks(el) {
    el.innerHTML = `
      <form class="mapux-bk-form" novalidate>
        <label class="ext-field mapux-grow"><span>${esc(t("mapux.bk.name"))}</span><input type="text" id="mapuxBkName" maxlength="80" placeholder="${esc(t("mapux.bk.name_ph"))}"></label>
        <button type="submit" class="ext-btn primary">${esc(t("mapux.bk.save"))}</button>
      </form>
      ${S.storageOk ? "" : `<p class="ext-note mapux-warn">${esc(t("mapux.bk.storage_off"))}</p>`}
      <ul class="mapux-bk-list">${S.bookmarks.length ? S.bookmarks.map((b, i) => `<li>
        <button type="button" class="mapux-bk-go" data-go="${i}"><strong>${esc(b.name)}</strong><small>${esc(b.center[1].toFixed(4))}°, ${esc(b.center[0].toFixed(4))}° · z${esc(b.zoom.toFixed(1))}${b.pitch ? ` · ${esc(Math.round(b.pitch))}°` : ""} · ${esc(new Date(b.saved).toLocaleDateString(P.locale()))}</small></button>
        <button type="button" class="ext-btn mapux-bk-del" data-del="${i}">${esc(t("mapux.bk.delete"))}</button></li>`).join("") : `<li class="ext-note">${esc(t("mapux.bk.empty"))}</li>`}</ul>
      ${S.bookmarks.length ? `<div class="ext-row"><button type="button" class="ext-btn" id="mapuxBkExport">${esc(t("mapux.bk.export"))}</button></div>` : ""}`;
    el.querySelector("form").addEventListener("submit", ev => {
      ev.preventDefault(); const m = X.getMap(); if (!m) { X.toast(t("ext.map_not_ready")); return; }
      const input = el.querySelector("#mapuxBkName"); const name = input.value.trim() || t("mapux.bk.default_name", { n: S.bookmarks.length + 1 });
      const c = m.getCenter();
      S.bookmarks.unshift({ name, center: [+c.lng.toFixed(6), +c.lat.toFixed(6)], zoom: +m.getZoom().toFixed(2), bearing: +m.getBearing().toFixed(1), pitch: +m.getPitch().toFixed(1), saved: new Date().toISOString() });
      S.bookmarks = S.bookmarks.slice(0, 60); saveBookmarks(); X.toast(t("mapux.bk.saved")); renderView();
    });
    el.querySelectorAll("[data-go]").forEach(b => b.addEventListener("click", () => { const bk = S.bookmarks[Number(b.dataset.go)]; const m = X.getMap(); if (bk && m) m.flyTo({ center: bk.center, zoom: bk.zoom, bearing: bk.bearing || 0, pitch: bk.pitch || 0, duration: 900 }); }));
    el.querySelectorAll("[data-del]").forEach(b => b.addEventListener("click", () => {
      if (b.dataset.armed !== "1") { b.dataset.armed = "1"; b.textContent = t("mapux.bk.delete_confirm"); b.classList.add("mapux-danger"); setTimeout(() => { if (b.isConnected) { b.dataset.armed = ""; b.textContent = t("mapux.bk.delete"); b.classList.remove("mapux-danger"); } }, 3500); return; }
      S.bookmarks.splice(Number(b.dataset.del), 1); saveBookmarks(); renderView();
    }));
    el.querySelector("#mapuxBkExport")?.addEventListener("click", () => X.download(`paretiz-mapux-yer-imleri-${today()}.json`, JSON.stringify({ crs: "EPSG:4326", bookmarks: S.bookmarks }, null, 2), "application/json"));
  }

  /* ---- layers: opacity + visibility ---- */
  const OPACITY_PROPS = { fill: ["fill-opacity"], line: ["line-opacity"], circle: ["circle-opacity", "circle-stroke-opacity"], raster: ["raster-opacity"], "fill-extrusion": ["fill-extrusion-opacity"], background: ["background-opacity"], symbol: ["text-opacity", "icon-opacity"], heatmap: ["heatmap-opacity"] };
  function scaleExpr(orig, f) {
    if (orig === undefined || orig === null) return f;
    if (typeof orig === "number") return +(orig * f).toFixed(4);
    if (Array.isArray(orig) && (orig[0] === "interpolate" || orig[0] === "step") && Array.isArray(orig[orig[0] === "interpolate" ? 2 : 1]) && orig[orig[0] === "interpolate" ? 2 : 1][0] === "zoom") {
      // interpolate: [op, type, input, z0, v0, z1, v1, …] → outputs at 4, 6, …; step: [op, input, v0, z1, v1, …] → 2, 4, …
      const out = orig.slice();
      for (let i = orig[0] === "interpolate" ? 4 : 2; i < out.length; i += 2) if (typeof out[i] === "number") out[i] = +(out[i] * f).toFixed(4);
      return out;
    }
    return ["*", orig, f];
  }
  function layerGroups() {
    const m = X.getMap(); if (!m) return [];
    const style = m.getStyle(); const groups = new Map();
    (style.layers || []).forEach(l => {
      if (!OPACITY_PROPS[l.type] || l.id.startsWith("ext-draw") || l.id.startsWith(`${PFX}sel`) || l.id.startsWith(`${PFX}qpoly`) || l.id.startsWith(`${PFX}mark`)) return;
      let key, label;
      if (l.id.startsWith("local-")) { key = "basemap-local"; label = t("mapux.ly.basemap", { name: t("mapux.bm.local") }); }
      else if (/-base$/.test(l.id)) { const b = l.id.replace(/-base$/, ""); key = `basemap-${b}`; label = t("mapux.ly.basemap", { name: t(`mapux.bm.${b}`, { fallback: b }) }); }
      else if (l.id.startsWith(`${PFX}data`)) { key = `${PFX}data`; label = `${t("mapux.ly.mapux")}${active() ? ` · ${dsLabel(active().id)}` : ""}`; }
      else { key = l.source || l.id; const lid = String(key).replace(/^paretiz-/, ""); label = t(`mapux.ds.layer_${lid}`, { fallback: lid.replace(/[-_]/g, " ") }); }
      if (!groups.has(key)) groups.set(key, { key, label, layers: [] });
      groups.get(key).layers.push(l);
    });
    return [...groups.values()].map(g => ({ ...g, visible: g.layers.some(l => (l.layout && l.layout.visibility) !== "none") }));
  }
  function setGroupOpacity(g, f) {
    const m = X.getMap(); if (!m) return;
    g.layers.forEach(l => (OPACITY_PROPS[l.type] || []).forEach(prop => {
      const k = `${l.id}|${prop}`;
      if (!S.opacity.has(k)) S.opacity.set(k, { orig: m.getPaintProperty(l.id, prop), f: 1 });
      const rec = S.opacity.get(k); rec.f = f;
      try { m.setPaintProperty(l.id, prop, f === 1 ? rec.orig : scaleExpr(rec.orig, f)); }
      catch (_) { try { m.setPaintProperty(l.id, prop, f); } catch (__) { /* property not settable */ } }
    }));
  }
  function groupFactor(g) { for (const l of g.layers) for (const prop of OPACITY_PROPS[l.type] || []) { const r = S.opacity.get(`${l.id}|${prop}`); if (r) return r.f; } return 1; }
  function renderLayers(el) {
    const groups = layerGroups().filter(g => g.visible || !g.key.startsWith("basemap-"));
    el.innerHTML = `<p class="ext-note">${esc(t("mapux.ly.note"))}</p>
      <div class="mapux-ly-list">${groups.length ? groups.map((g, i) => { const f = groupFactor(g); return `<div class="mapux-ly" data-g="${i}">
        <label class="mapux-check mapux-ly-name"><input type="checkbox" data-vis="${i}"${g.visible ? " checked" : ""} aria-label="${esc(t("mapux.ly.visible"))} · ${esc(g.label)}"> <span>${esc(g.label)}</span></label>
        <input type="range" min="0" max="1" step="0.05" value="${f}" data-op="${i}" aria-label="${esc(t("mapux.ly.opacity_of", { name: g.label }))}"><output>${Math.round(f * 100)}%</output></div>`; }).join("") : `<p class="ext-note">${esc(t("mapux.ly.empty"))}</p>`}</div>
      <div class="ext-row"><button type="button" class="ext-btn" id="mapuxLyRefresh">${esc(t("mapux.ly.refresh"))}</button></div>`;
    el.querySelectorAll("[data-op]").forEach(r => r.addEventListener("input", () => { const g = groups[Number(r.dataset.op)]; const f = Number(r.value); setGroupOpacity(g, f); r.nextElementSibling.textContent = `${Math.round(f * 100)}%`; }));
    el.querySelectorAll("[data-vis]").forEach(c => c.addEventListener("change", () => { const g = groups[Number(c.dataset.vis)]; const m = X.getMap(); g.layers.forEach(l => { try { m.setLayoutProperty(l.id, "visibility", c.checked ? "visible" : "none"); } catch (_) { /* gone */ } }); }));
    el.querySelector("#mapuxLyRefresh").addEventListener("click", renderView);
  }

  /* ---- print layout ---- */
  const PR = { title: "", subtitle: "", legend: true, scale: true, north: true, flat: true, url: "" };
  function renderPrint(el) {
    el.innerHTML = `
      <label class="ext-field"><span>${esc(t("mapux.pr.title"))}</span><input type="text" id="mapuxPrTitle" maxlength="120" value="${esc(PR.title || t("mapux.pr.default_title"))}"></label>
      <label class="ext-field"><span>${esc(t("mapux.pr.subtitle"))}</span><input type="text" id="mapuxPrSub" maxlength="160" value="${esc(PR.subtitle || (active() ? dsLabel(active().id) : ""))}"></label>
      <div class="ext-row">
        <label class="mapux-check"><input type="checkbox" data-pr="legend"${PR.legend ? " checked" : ""}> ${esc(t("mapux.pr.legend"))}</label>
        <label class="mapux-check"><input type="checkbox" data-pr="scale"${PR.scale ? " checked" : ""}> ${esc(t("mapux.pr.scale"))}</label>
        <label class="mapux-check"><input type="checkbox" data-pr="north"${PR.north ? " checked" : ""}> ${esc(t("mapux.pr.north"))}</label>
      </div>
      <label class="mapux-check"><input type="checkbox" data-pr="flat"${PR.flat ? " checked" : ""}> ${esc(t("mapux.pr.flat"))}</label>
      <div class="ext-row"><button type="button" class="ext-btn" id="mapuxPrPreview">${esc(t("mapux.pr.preview"))}</button><button type="button" class="ext-btn primary" id="mapuxPrDl">${esc(t("mapux.pr.download"))}</button></div>
      <p class="ext-note" id="mapuxPrStatus" aria-live="polite"></p>
      <div class="mapux-pr-preview">${PR.url ? `<img alt="${esc(t("mapux.pr.preview"))}" src="${PR.url}">` : ""}</div>`;
    const sync = () => { PR.title = el.querySelector("#mapuxPrTitle").value; PR.subtitle = el.querySelector("#mapuxPrSub").value; el.querySelectorAll("[data-pr]").forEach(c => { PR[c.dataset.pr] = c.checked; }); };
    el.querySelectorAll("input").forEach(i => i.addEventListener("change", sync));
    const run = async download => {
      sync(); const st = el.querySelector("#mapuxPrStatus"); st.textContent = t("mapux.pr.rendering"); viewPanel.busy(true);
      try {
        const canvas = await composeLayout();
        const blob = await new Promise((res, rej) => canvas.toBlob(b => (b ? res(b) : rej(new Error("toBlob"))), "image/png"));
        if (PR.url) URL.revokeObjectURL(PR.url);
        PR.url = URL.createObjectURL(blob);
        const pv = el.querySelector(".mapux-pr-preview"); if (pv) pv.innerHTML = `<img alt="${esc(t("mapux.pr.preview"))}" src="${PR.url}">`;
        st.textContent = `${canvas.width} × ${canvas.height} px`;
        if (download) X.download(`paretiz-harita-${today()}.png`, blob, "image/png");
      } catch (e) { st.textContent = t("mapux.pr.failed", { msg: e.message }); }
      finally { viewPanel.busy(false); }
    };
    el.querySelector("#mapuxPrPreview").addEventListener("click", () => run(false));
    el.querySelector("#mapuxPrDl").addEventListener("click", () => run(true));
  }
  /** Copy the WebGL canvas inside the render frame (no preserveDrawingBuffer needed). */
  function captureMap(m) {
    return new Promise((resolve, reject) => {
      let done = false;
      const grab = () => {
        m.once("render", () => {
          if (done) return; done = true;
          try { const c = m.getCanvas(), copy = document.createElement("canvas"); copy.width = c.width; copy.height = c.height; copy.getContext("2d").drawImage(c, 0, 0); resolve(copy); }
          catch (e) { reject(e); }
        });
        m.triggerRepaint();
      };
      const timer = setTimeout(grab, 5000);
      m.once("idle", () => { clearTimeout(timer); grab(); });
      m.triggerRepaint();
    });
  }
  function niceScale(maxMeters) {
    const p = Math.pow(10, Math.floor(Math.log10(maxMeters))); const n = maxMeters / p;
    return (n >= 5 ? 5 : n >= 2 ? 2 : 1) * p;
  }
  function attributionText() {
    const el = X.getMap()?.getContainer().querySelector(".maplibregl-ctrl-attrib-inner");
    return el ? el.textContent.replace(/\s+/g, " ").trim() : "";
  }
  function wrapText(ctx, text, maxW) {
    const words = String(text).split(" "); const lines = []; let line = "";
    words.forEach(w => { const test = line ? `${line} ${w}` : w; if (ctx.measureText(test).width > maxW && line) { lines.push(line); line = w; } else line = test; });
    if (line) lines.push(line); return lines;
  }
  async function composeLayout() {
    const m = X.getMap(); if (!m) throw new Error(t("ext.map_not_ready"));
    const cam = { center: m.getCenter(), zoom: m.getZoom(), bearing: m.getBearing(), pitch: m.getPitch() };
    const flatten = PR.flat && cam.pitch > 0.5;
    if (flatten) m.jumpTo({ pitch: 0 });
    let img;
    try { img = await captureMap(m); } finally { if (flatten) m.jumpTo({ pitch: cam.pitch }); }
    const cssW = m.getContainer().clientWidth || img.width; const s = img.width / cssW; // device pixel ratio of the map canvas
    const M = Math.round(22 * s), headH = Math.round((PR.subtitle ? 66 : 48) * s);
    const font = (w, px) => `${w} ${Math.round(px * s)}px "DM Sans", system-ui, sans-serif`;
    const W = img.width + 2 * M;
    const tmp = document.createElement("canvas").getContext("2d"); tmp.font = font(400, 11.5);
    const d = active();
    const srcParts = [];
    if (d) srcParts.push(`${dsLabel(d.id)} (${(d.provenance && d.provenance.inputs || []).join("; ") || d.id})`); else srcParts.push(t("mapux.pr.no_layer"));
    const footLines = [
      t("mapux.pr.date", { date: new Date().toLocaleString(P.locale()) }) + " · " + t("mapux.pr.status"),
      t("mapux.pr.crs"),
      ...wrapText(tmp, t("mapux.pr.source", { src: srcParts.join(" · ") }), W - 2 * M),
      ...wrapText(tmp, t("mapux.pr.basemap", { attr: attributionText() || t("ext.no_data") }), W - 2 * M)
    ];
    if (!flatten && cam.pitch > 0.5 && PR.scale) footLines.push(t("mapux.pr.pitch_note"));
    const lineH = Math.round(16 * s), footH = footLines.length * lineH + Math.round(16 * s);
    const H = headH + img.height + footH + M;
    const out = document.createElement("canvas"); out.width = W; out.height = H;
    const ctx = out.getContext("2d");
    ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = "#2d2925"; ctx.textBaseline = "alphabetic";
    ctx.font = font(700, 21); ctx.fillText(PR.title || t("mapux.pr.default_title"), M, M + Math.round(16 * s));
    if (PR.subtitle) { ctx.font = font(400, 13); ctx.fillStyle = "#6f665c"; ctx.fillText(PR.subtitle, M, M + Math.round(38 * s)); }
    const mx = M, my = headH;
    ctx.drawImage(img, mx, my);
    ctx.strokeStyle = "#2d2925"; ctx.lineWidth = Math.max(1, s); ctx.strokeRect(mx + 0.5, my + 0.5, img.width - 1, img.height - 1);
    const box = (x, y, w, h) => { ctx.fillStyle = "rgba(255,255,255,0.92)"; ctx.fillRect(x, y, w, h); ctx.strokeStyle = "rgba(45,41,37,0.35)"; ctx.lineWidth = Math.max(1, s * 0.8); ctx.strokeRect(x, y, w, h); };
    // north arrow (rotates with bearing)
    if (PR.north) {
      const r = Math.round(20 * s), cx = mx + img.width - r - Math.round(14 * s), cy = my + r + Math.round(14 * s);
      ctx.save(); ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.fillStyle = "rgba(255,255,255,0.92)"; ctx.fill(); ctx.strokeStyle = "rgba(45,41,37,0.4)"; ctx.stroke();
      ctx.translate(cx, cy); ctx.rotate(-cam.bearing * Math.PI / 180);
      ctx.beginPath(); ctx.moveTo(0, -r * 0.72); ctx.lineTo(r * 0.34, r * 0.45); ctx.lineTo(0, r * 0.22); ctx.closePath(); ctx.fillStyle = "#2d2925"; ctx.fill();
      ctx.beginPath(); ctx.moveTo(0, -r * 0.72); ctx.lineTo(-r * 0.34, r * 0.45); ctx.lineTo(0, r * 0.22); ctx.closePath(); ctx.fillStyle = "#a39a8e"; ctx.fill();
      ctx.restore();
      ctx.fillStyle = "#2d2925"; ctx.font = font(700, 11); ctx.textAlign = "center"; ctx.fillText(P.lang() === "en" ? "N" : "K", cx, cy + r + Math.round(13 * s)); ctx.textAlign = "left";
    }
    // scale bar (Web Mercator ground resolution at the centre; MapLibre tile size 512)
    if (PR.scale) {
      const mPerCssPx = 40075016.686 * Math.cos(cam.center.lat * Math.PI / 180) / (512 * Math.pow(2, cam.zoom));
      const meters = niceScale(mPerCssPx * 130), px = meters / mPerCssPx * s;
      const x0 = mx + Math.round(14 * s), y0 = my + img.height - Math.round(22 * s), bh = Math.round(6 * s);
      box(x0 - Math.round(8 * s), y0 - Math.round(24 * s), px + Math.round(16 * s) + Math.round(40 * s), Math.round(38 * s));
      for (let i = 0; i < 4; i++) { ctx.fillStyle = i % 2 ? "#ffffff" : "#2d2925"; ctx.fillRect(x0 + px * i / 4, y0, px / 4, bh); }
      ctx.strokeStyle = "#2d2925"; ctx.lineWidth = Math.max(1, s * 0.8); ctx.strokeRect(x0, y0, px, bh);
      ctx.fillStyle = "#2d2925"; ctx.font = font(600, 11);
      const label = meters >= 1000 ? `${(meters / 1000).toLocaleString(P.locale())} km` : `${meters.toLocaleString(P.locale())} m`;
      ctx.fillText("0", x0 - Math.round(3 * s), y0 - Math.round(5 * s)); ctx.fillText(label, x0 + px - ctx.measureText(label).width / 2, y0 - Math.round(5 * s));
    }
    // legend
    if (PR.legend && S.theme && d) {
      const th = S.theme, rows = classRanges(th); const meta = fieldMeta(th.field) || { name: th.field };
      const title = `${fieldLabel(meta)}${meta.unit ? ` (${meta.unit})` : ""}`;
      ctx.font = font(700, 12); const tw = ctx.measureText(title).width;
      ctx.font = font(400, 11); const rw = Math.max(...rows.map(r => ctx.measureText(r.label).width), th.missing ? ctx.measureText(t("mapux.legend.nodata", { n: th.missing })).width : 0);
      const rh = Math.round(17 * s), pad = Math.round(10 * s), sw = Math.round(16 * s);
      const bw = Math.max(tw, sw + pad + rw) + 2 * pad, bh = pad * 2 + Math.round(18 * s) + (rows.length + (th.missing ? 1 : 0)) * rh + Math.round(14 * s);
      const bx = mx + img.width - bw - Math.round(14 * s), by = my + img.height - bh - Math.round(14 * s);
      box(bx, by, bw, bh);
      ctx.fillStyle = "#2d2925"; ctx.font = font(700, 12); ctx.fillText(title, bx + pad, by + pad + Math.round(11 * s));
      ctx.font = font(400, 11);
      const all = [...rows, ...(th.missing ? [{ color: NODATA_COLOR, label: t("mapux.legend.nodata", { n: th.missing.toLocaleString(P.locale()) }) }] : [])];
      all.forEach((r, i) => { const y = by + pad + Math.round(22 * s) + i * rh; ctx.fillStyle = r.color; ctx.fillRect(bx + pad, y, sw, Math.round(11 * s)); ctx.strokeStyle = "rgba(45,41,37,.35)"; ctx.strokeRect(bx + pad, y, sw, Math.round(11 * s)); ctx.fillStyle = "#2d2925"; ctx.fillText(r.label, bx + pad + sw + Math.round(8 * s), y + Math.round(10 * s)); });
      ctx.fillStyle = "#6f665c"; ctx.font = font(400, 10); ctx.fillText(t("mapux.legend.method", { method: t(`mapux.th.${th.method}`), k: th.k }), bx + pad, by + bh - Math.round(8 * s));
    }
    // footer
    ctx.fillStyle = "#524c45"; ctx.font = font(400, 11.5);
    footLines.forEach((line, i) => ctx.fillText(line, M, headH + img.height + Math.round(20 * s) + i * lineH));
    return out;
  }

  /* ---- coordinates ---- */
  const CO = { crs: "wgs", a: "", b: "", last: null };
  function centerText() {
    const m = X.getMap(); if (!m) return t("ext.map_not_ready");
    const c = m.getCenter(), tm = tmForward(c.lng, c.lat);
    return t("mapux.co.result", { lat: c.lat.toFixed(6), lon: c.lng.toFixed(6), e: fmtNum(tm.easting, 2), n: fmtNum(tm.northing, 2) });
  }
  function renderCoords(el) {
    const wgs = CO.crs === "wgs";
    el.innerHTML = `
      <fieldset class="mapux-fs"><legend>${esc(t("mapux.co.crs"))}</legend>
        <label class="mapux-check"><input type="radio" name="mapuxCoCrs" value="wgs"${wgs ? " checked" : ""}> ${esc(t("mapux.co.wgs"))}</label>
        <label class="mapux-check"><input type="radio" name="mapuxCoCrs" value="tm"${wgs ? "" : " checked"}> ${esc(t("mapux.co.tm"))}</label>
      </fieldset>
      <form class="mapux-grid2" id="mapuxCoForm" novalidate>
        <label class="ext-field"><span>${esc(t(wgs ? "mapux.co.lat" : "mapux.co.e"))}</span><input type="text" inputmode="decimal" id="mapuxCoA" value="${esc(CO.a)}" placeholder="${wgs ? "38.4230" : "512400"}"></label>
        <label class="ext-field"><span>${esc(t(wgs ? "mapux.co.lon" : "mapux.co.n"))}</span><input type="text" inputmode="decimal" id="mapuxCoB" value="${esc(CO.b)}" placeholder="${wgs ? "27.1420" : "4254460"}"></label>
        <button type="submit" class="ext-btn primary mapux-span2">${esc(t("mapux.co.go"))}</button>
      </form>
      ${wgs ? `<p class="ext-note">${esc(t("mapux.co.paste_hint"))}</p>` : ""}
      <p class="mapux-count" id="mapuxCoOut" aria-live="polite">${CO.last ? esc(CO.last) : ""}</p>
      <div class="mapux-fs"><span class="mapux-lbl">${esc(t("mapux.co.center"))}</span><p class="ext-note mapux-mono" id="mapuxCoCenter">${esc(centerText())}</p>
        <button type="button" class="ext-btn" id="mapuxCoCopy">${esc(t("mapux.co.copy_center"))}</button></div>`;
    el.querySelectorAll("input[name=mapuxCoCrs]").forEach(r => r.addEventListener("change", () => { CO.crs = r.value; CO.a = ""; CO.b = ""; renderView(); }));
    const a = el.querySelector("#mapuxCoA"), b = el.querySelector("#mapuxCoB");
    a.addEventListener("input", () => {
      const parts = a.value.split(/[;,\s]+/).filter(Boolean);
      if (CO.crs === "wgs" && parts.length === 2 && a.value.includes(",") && !b.value) { a.value = parts[0]; b.value = parts[1]; }
      CO.a = a.value; CO.b = b.value;
    });
    b.addEventListener("input", () => { CO.b = b.value; });
    el.querySelector("#mapuxCoForm").addEventListener("submit", ev => { ev.preventDefault(); goToCoordinate(parseNum(a.value), parseNum(b.value)); });
    el.querySelector("#mapuxCoCopy").addEventListener("click", () => { const m = X.getMap(); if (!m) return; const c = m.getCenter(), tm = tmForward(c.lng, c.lat); copyText(`${c.lat.toFixed(6)}, ${c.lng.toFixed(6)} | EPSG:5253 E ${tm.easting.toFixed(2)} N ${tm.northing.toFixed(2)}`); });
  }
  async function goToCoordinate(a, b) {
    const m = X.getMap(); const out = viewPanel && viewPanel.body.querySelector("#mapuxCoOut");
    if (!m || a === null || b === null) { if (out) out.textContent = t("mapux.co.invalid"); return; }
    let lon, lat, e, n, engine = "server";
    const src = CO.crs === "wgs" ? "4326" : "5253";
    if (src === "4326" && (Math.abs(a) > 90 || Math.abs(b) > 180)) { if (out) out.textContent = t("mapux.co.invalid"); return; }
    try {
      const r = await X.api(`/api/v1/ext/mapux/transform?x=${encodeURIComponent(src === "4326" ? b : a)}&y=${encodeURIComponent(src === "4326" ? a : b)}&src=${src}`);
      ({ lon, lat, easting: e, northing: n } = r);
    } catch (_) {
      engine = "js";
      if (src === "4326") { lat = a; lon = b; ({ easting: e, northing: n } = tmForward(lon, lat)); } else { e = a; n = b; ({ lon, lat } = tmInverse(e, n)); }
    }
    if (!isNum(lon) || !isNum(lat) || Math.abs(lat) > 90) { if (out) out.textContent = t("mapux.co.invalid"); return; }
    CO.last = `${t("mapux.co.result", { lat: lat.toFixed(6), lon: lon.toFixed(6), e: fmtNum(e, 2), n: fmtNum(n, 2) })} · ${t(engine === "server" ? "mapux.co.engine_server" : "mapux.co.engine_js")}`;
    if (out) out.textContent = CO.last;
    if (lon < 25 || lon > 29.5 || lat < 37 || lat > 40) X.toast(t("mapux.co.outside"));
    markPoint([lon, lat]);
    m.flyTo({ center: [lon, lat], zoom: Math.max(m.getZoom(), 15), duration: 900 });
  }
  function markPoint(lngLat) {
    const m = X.getMap(); if (!m) return;
    X.setGeoJSON(`${PFX}mark`, { type: "FeatureCollection", features: [{ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: lngLat } }] });
    X.addLayerOnce({ id: `${PFX}mark-halo`, type: "circle", source: `${PFX}mark`, paint: { "circle-radius": 13, "circle-color": "rgba(201,110,82,.22)", "circle-stroke-color": "#c96e52", "circle-stroke-width": 1.5 } });
    X.addLayerOnce({ id: `${PFX}mark-dot`, type: "circle", source: `${PFX}mark`, paint: { "circle-radius": 4, "circle-color": "#c96e52", "circle-stroke-color": "#ffffff", "circle-stroke-width": 1.5 } });
    [`${PFX}mark-halo`, `${PFX}mark-dot`].forEach(id => m.getLayer(id) && m.moveLayer(id));
  }

  /* ---- right-click coordinate menu ---- */
  function closeCtx() { document.getElementById("mapuxCtx")?.remove(); }
  function openCtx(m, e) {
    closeCtx();
    const { lng, lat } = e.lngLat, tm = tmForward(lng, lat);
    const wgsText = `${lat.toFixed(6)}, ${lng.toFixed(6)}`, tmText = `${tm.easting.toFixed(2)}, ${tm.northing.toFixed(2)}`;
    const el = document.createElement("div"); el.id = "mapuxCtx"; el.className = "mapux-ctx"; el.setAttribute("role", "menu"); el.setAttribute("aria-label", t("mapux.ctx.title"));
    el.innerHTML = `<div class="mapux-ctx-head"><strong>${esc(t("mapux.ctx.title"))}</strong><button type="button" class="ext-panel-btn" data-c="close" aria-label="${esc(t("mapux.ctx.close"))}">×</button></div>
      <div class="mapux-ctx-val"><b>WGS84</b><span class="mapux-mono">${esc(wgsText)}</span></div>
      <div class="mapux-ctx-val"><b>EPSG:5253</b><span class="mapux-mono">E ${esc(fmtNum(tm.easting, 2))} · N ${esc(fmtNum(tm.northing, 2))}</span></div>
      <div class="mapux-ctx-acts"><button type="button" role="menuitem" class="ext-btn" data-c="wgs">${esc(t("mapux.ctx.copy_wgs"))}</button><button type="button" role="menuitem" class="ext-btn" data-c="tm">${esc(t("mapux.ctx.copy_tm"))}</button><button type="button" role="menuitem" class="ext-btn" data-c="mark">${esc(t("mapux.ctx.mark"))}</button></div>`;
    const host = m.getContainer(); host.appendChild(el);
    const W = host.clientWidth, H = host.clientHeight, w = el.offsetWidth, h = el.offsetHeight;
    el.style.left = `${Math.max(6, Math.min(W - w - 6, e.point.x + 8))}px`; el.style.top = `${Math.max(6, Math.min(H - h - 6, e.point.y + 8))}px`;
    el.addEventListener("click", ev => { const c = ev.target.closest("[data-c]")?.dataset.c; if (!c) return; if (c === "wgs") copyText(wgsText); if (c === "tm") copyText(`EPSG:5253 ${tmText}`); if (c === "mark") markPoint([lng, lat]); closeCtx(); });
    el.addEventListener("keydown", ev => { if (ev.key === "Escape") { ev.stopPropagation(); closeCtx(); m.getCanvas().focus(); } });
    el.querySelector("[data-c=wgs]").focus();
  }
  X.whenMap(m => {
    m.on("contextmenu", e => { if (S.drawing) return; e.preventDefault && e.preventDefault(); openCtx(m, e); });
    m.on("movestart", closeCtx); m.on("click", closeCtx);
    m.on("moveend", () => { const c = viewPanel && !viewPanel.el.hidden && viewPanel.body.querySelector("#mapuxCoCenter"); if (c) c.textContent = centerText(); });
  });

  /* ------------------------------------------------------------------ wiring */
  subs.add(what => {
    if (what === "sel" || what === "sel-scroll") { if (what === "sel-scroll") scrollToSel(); else paintRows(false); return; }
    if (what === "match") { renderTable(); updateCount(); return; }
    if (what === "theme") { renderThematic(); renderLegend(); if (cmpPanel && !cmpPanel.el.hidden) renderComparePanel(); return; }
    renderTable(); renderQuery(); renderThematic();
    if (cmpPanel && !cmpPanel.el.hidden) renderComparePanel();
  });
  X.on("lang", () => { renderTable(); renderQuery(); renderThematic(); renderComparePanel(); renderView(); renderLegend(); positionSwipe(); });
  X.on("panel-open", id => { if (id === "mapux-table") requestAnimationFrame(() => paintRows(false)); });
  // Closing the swipe panel ends the swipe (otherwise it stays on the map with no visible control). When every
  // mapux panel is closed, temporary overlays go; a thematic map or an applied query stays (removed via "Remove layer").
  X.on("panel-close", id => {
    if (id === "mapux-compare") stopCompare();
    if (!String(id).startsWith("mapux-")) return;
    if ([tablePanel, queryPanel, themePanel, cmpPanel, viewPanel].some(p => p && !p.el.hidden)) return;
    X.removeByPrefix(`${PFX}mark`);
    if (!S.theme && !S.match) { removeMapLayers(false); S.sel = null; }
  });
  loadBookmarks();

  X.register({ id: "mapux-table", icon: "▦", titleKey: "mapux.table.title", subtitleKey: "mapux.table.subtitle", keywords: ["attribute", "table", "öznitelik", "tablo", "csv", "geojson"], open: openTable });
  X.register({ id: "mapux-query", icon: "⧩", titleKey: "mapux.query.title", subtitleKey: "mapux.query.subtitle", keywords: ["query", "filter", "sorgu", "süz", "select by location"], open: openQuery });
  X.register({ id: "mapux-thematic", icon: "◧", titleKey: "mapux.thematic.title", subtitleKey: "mapux.thematic.subtitle", keywords: ["choropleth", "tematik", "jenks", "quantile", "legend", "lejant"], open: openThematic });
  X.register({ id: "mapux-compare", icon: "◫", titleKey: "mapux.compare.title", subtitleKey: "mapux.compare.subtitle", keywords: ["swipe", "compare", "karşılaştır", "basemap"], open: openCompare });
  X.register({ id: "mapux-view", icon: "⌖", titleKey: "mapux.view.title", subtitleKey: "mapux.view.subtitle", keywords: ["bookmark", "yer imi", "print", "baskı", "opacity", "coordinate", "koordinat", "EPSG:5253"], open: openView });

  // Small test/automation hook (read-only helpers + the TM27 functions).
  P.mapux = Object.freeze({ tmForward, tmInverse, state: () => ({ dsId: S.dsId, sel: S.sel, match: S.match ? S.match.reduce((a, b) => a + b, 0) : null, theme: S.theme ? { field: S.theme.field, k: S.theme.k, breaks: S.theme.breaks.slice() } : null, compare: Boolean(S.cmp), bookmarks: S.bookmarks.length }), composeLayout, setActive, select });
})();
