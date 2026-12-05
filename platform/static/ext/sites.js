/* PARETİZ ext module: sites — Aday Alan Gezgini & Senaryo Eskizi.
 *
 * Candidate explorer (filter/sort the real create/upgrade/protect/connect pool,
 * candidate card with pool-percentile radar and context) and a manual scenario
 * sketch: the user hand-picks up to 12 candidates and gets an exploratory
 * before/after walking-access evaluation from the published OD. No optimisation,
 * no ranking, no recommendation. Backend: /api/v1/ext/sites/* (api/extensions/sites.py).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/sites";
  const STORE_KEY = "paretiz_ext_sites_sketches_v1";
  const MAX_SAVED = 20;
  const TYPE_COLORS = { create: "#1f9b8e", upgrade: "#cf9836", protect: "#5b7fb8", connect: "#9a6fb0" };
  const TYPES = ["create", "upgrade", "protect", "connect"];
  const SORTS = ["priority_rank", "area_m2", "insufficiency_rate", "vulnerability_index", "pop_400", "pop_800", "nearest_park_m", "alone_new_600", "q_j", "candidate_id"];
  const TABLE_ROWS = 250;

  ext.strings({
    tr: {
      "sites.title": "Aday Alan Gezgini",
      "sites.subtitle": "Aday havuzu, aday kartı ve el ile senaryo eskizi",
      "sites.tab.explore": "Gezgin",
      "sites.tab.sketch": "Senaryo eskizi",
      "sites.tab.compare": "Karşılaştır",
      "sites.mode": "Erişim kipi",
      "sites.mode.daily": "Gündelik park erişimi (N0)",
      "sites.mode.emergency": "Afet toplanma (N1)",
      "sites.mode_hint_daily": "Gündelik kip: mevcut gündelik park arzı (3.604 alan) ve bozulmamış yaya ağı (N0, 4,5 km/sa). İyileştir adayları zaten bu arzdadır; erişim süresini değiştirmez.",
      "sites.mode_hint_emergency": "Afet kipi: 1.713 uygun acil toplanma alanı ve eğim + enkaz yavaşlamalı ağ (N1). Kapasite alanı ΔK S2 (günler, temel).",
      "sites.run": "Yayımlanmış koşu",
      "sites.run_none": "Yayımlanmış koşu yok",
      "sites.run_hint": "Seçim sıklığı ve portföy karşılaştırması bu koşudan okunur.",
      "sites.run_ready": "nihai",
      "sites.run_not_ready": "nihai değil",
      "sites.run_superseded": "yerine yenisi var",
      "sites.warming": "Aday havuzu ve ağ OD matrisi yükleniyor (ilk açılışta ~10 sn)…",
      "sites.warm_error": "Veri yüklenemedi: {msg}",
      "sites.f.types": "Tür",
      "sites.f.ilce": "İlçe",
      "sites.f.all": "Tümü",
      "sites.f.audit": "Denetim sınıfı",
      "sites.f.own": "Mülkiyet",
      "sites.f.area_min": "Alan ≥ (m²)",
      "sites.f.area_max": "Alan ≤ (m²)",
      "sites.f.need_min": "Yetersizlik ≥ (0–1)",
      "sites.f.vuln_min": "Kırılganlık ≥ (0–1)",
      "sites.f.search": "Ara (kimlik, mahalle)",
      "sites.f.sort": "Sırala",
      "sites.f.desc": "Azalan",
      "sites.f.reset": "Süzgeci sıfırla",
      "sites.type.create": "Oluştur",
      "sites.type.upgrade": "İyileştir",
      "sites.type.protect": "Koru",
      "sites.type.connect": "Bağla",
      "sites.sort.priority_rank": "Makale 01 öncelik sırası",
      "sites.sort.area_m2": "Alan",
      "sites.sort.insufficiency_rate": "Yetersizlik oranı",
      "sites.sort.vulnerability_index": "Kırılganlık endeksi",
      "sites.sort.pop_400": "400 m nüfus",
      "sites.sort.pop_800": "800 m nüfus",
      "sites.sort.nearest_park_m": "En yakın park uzaklığı",
      "sites.sort.alone_new_600": "Tek başına 10 dk yeni erişen",
      "sites.sort.q_j": "q_j maliyet vekili",
      "sites.sort.candidate_id": "Kimlik",
      "sites.count": "{n} aday · tabloda ilk {m}, haritada {k}",
      "sites.count_trunc": "Süzgeç {n} aday döndürdü; haritada ilk {k} gösteriliyor. Daraltmak için süzgeç kullanın.",
      "sites.none": "Süzgece uyan aday yok.",
      "sites.col.id": "Aday",
      "sites.col.type": "Tür",
      "sites.col.place": "İlçe · mahalle",
      "sites.col.area": "Alan m²",
      "sites.col.audit": "Denetim",
      "sites.col.own": "Mülkiyet",
      "sites.col.need": "Yetersizlik",
      "sites.col.new10": "10 dk yeni",
      "sites.col.q": "q_j",
      "sites.col.add": "Eskiz",
      "sites.table_caption": "Aday havuzu; satıra tıklayınca aday kartı açılır.",
      "sites.add": "Eskize ekle",
      "sites.added": "Eskizde",
      "sites.remove": "Eskizden çıkar",
      "sites.not_sketchable": "Koru/Bağla adayları karar uzayının (oluştur + iyileştir) dışında; eskize eklenemez.",
      "sites.warn_hard": "{id} kesin dışlama sınıfında: OD'si yok, erişim etkisi hesaplanmaz (Veri yok).",
      "sites.cap_reached": "Eskizde en çok {n} aday olabilir.",
      "sites.card.title": "Aday kartı",
      "sites.card.empty": "Tablodan veya haritadan bir aday seçin.",
      "sites.card.zoom": "Haritada göster",
      "sites.card.close": "Kartı kapat",
      "sites.card.attrs": "Öznitelikler",
      "sites.card.radar": "Havuz yüzdeliği (aynı türdeki adaylar arasında)",
      "sites.card.radar_note": "Her eksen ham değerin aynı türdeki havuzda yüzdelik sırasıdır (0–100); yüksek değer iyi ya da kötü anlamına gelmez. Eksik eksen boş kalır.",
      "sites.card.context": "Yakın bağlam",
      "sites.card.freq": "Yayımlanmış koşuda seçim sıklığı",
      "sites.card.freq_none": "Koşu seçilmedi.",
      "sites.card.freq_missing": "Bu koşu okunamadı.",
      "sites.card.freq_value": "Seçim sıklığı {v} · Pareto önünde {n}/{m} portföy",
      "sites.card.freq_absent": "Bu koşunun sıklık tablosunda yok · Pareto önünde {n}/{m} portföy",
      "sites.card.freq_seeds": "Seed payı {v}",
      "sites.card.need_from_unit": "Yetersizlik ve kırılganlık bu aday için mahalle değerinden alınmıştır (veri sözleşmesi v2 ile eklenen aday).",
      "sites.card.unrouted": "Bu adayın ağ OD'si yok (kesin dışlama); erişim etkisi hesaplanamaz.",
      "sites.card.in_daily": "Bu alan zaten gündelik park arzında; gündelik kipte erişim süresini değiştirmez.",
      "sites.a.area": "Alan",
      "sites.a.length": "Uzunluk",
      "sites.a.place": "İlçe · mahalle",
      "sites.a.audit": "Denetim sınıfı",
      "sites.a.audit_reasons": "Denetim gerekçesi",
      "sites.a.own": "Mülkiyet sınıfı",
      "sites.a.instr": "Uygulama aracı",
      "sites.a.plan": "Plan sınıfı",
      "sites.a.q": "q_j (bağıl maliyet vekili, TL değil)",
      "sites.a.dk": "ΔK kapasite (kişi) S0 / S1 / S2 / S3 / gündelik",
      "sites.a.need": "Yetersizlik oranı",
      "sites.a.vuln": "Kırılganlık endeksi",
      "sites.a.rank": "Makale 01 öncelik sırası",
      "sites.a.trigger": "Tetikleyici",
      "sites.a.final_class": "Tipoloji sınıfı (A13)",
      "sites.a.access_points": "Erişim noktası",
      "sites.a.public_share": "İBB mülkiyet payı",
      "sites.a.acq_share": "Edinim olası payı",
      "sites.a.hz_soft": "ZE zemin payı",
      "sites.a.fault": "Faya uzaklık",
      "sites.a.slope": "Ortalama eğim",
      "sites.c.pop400": "400 m içinde nüfus",
      "sites.c.pop800": "800 m içinde nüfus",
      "sites.c.nearest": "En yakın diğer park",
      "sites.c.reach10": "10 dk içinde erişen (tek başına)",
      "sites.c.new10": "10 dk içine yeni giren (tek başına)",
      "sites.c.note": "Nüfus: ağ düğümüne aktarılmış bina nüfusu; 400/800 m ve park uzaklığı Öklid, EPSG:5253, aday kenarından. 10 dk değerleri seçili kipte yayımlanmış yaya OD'sinden.",
      "sites.ax.area": "Alan",
      "sites.ax.need": "Yetersizlik",
      "sites.ax.vuln": "Kırılganlık",
      "sites.ax.pop400": "400 m nüfus",
      "sites.ax.new10": "10 dk yeni erişen",
      "sites.ax.isolation": "Parka uzaklık",
      "sites.ax.cost": "q_j maliyet",
      "sites.sk.intro": "Birkaç aday seçin; seçim değiştikçe keşifsel önce/sonra erişim anında hesaplanır. Bu bir optimizasyon ya da öneri değildir.",
      "sites.sk.name": "Eskiz adı",
      "sites.sk.default_name": "Eskiz {n}",
      "sites.sk.picks": "Seçilen adaylar ({n}/{max})",
      "sites.sk.empty": "Henüz aday seçilmedi. Gezgin sekmesinde “Eskize ekle” düğmesini kullanın.",
      "sites.sk.clear": "Temizle",
      "sites.sk.similar": "Cephede benzerini bul",
      "sites.sk.save": "Kaydet",
      "sites.sk.saved": "Eskiz kaydedildi.",
      "sites.sk.save_failed": "Tarayıcı depolaması kullanılamıyor; eskiz yalnız bu oturumda duruyor.",
      "sites.sk.evaluating": "Hesaplanıyor…",
      "sites.sk.eval_done": "Değerlendirme {ms} ms",
      "sites.sk.results": "Keşifsel değerlendirme",
      "sites.k.area_create": "Yeni park alanı (oluştur)",
      "sites.k.area_upgrade": "İyileştirilen alan",
      "sites.k.q": "Σ q_j (TL değil)",
      "sites.k.cap": "Σ ΔK ({field})",
      "sites.k.new": "{m} dk içine yeni giren",
      "sites.k.wnew": "ağırlıklı {v}",
      "sites.k.improved": "Süresi kısalan nüfus",
      "sites.k.gain": "ort. kazanç {v} sn",
      "sites.k.mahalle": "Etkilenen mahalle",
      "sites.warn.unrouted": "OD'si olmayan aday (erişime katılmadı): {ids}",
      "sites.warn.not_sketchable": "Eskize katılmayan aday: {ids}",
      "sites.warn.cap_missing": "{n} adayın kapasite değeri yok.",
      "sites.warn.q_missing": "{n} adayın q_j değeri yok.",
      "sites.ch.new_title": "Yeni erişim kazanan nüfus",
      "sites.ch.persons": "Kişi",
      "sites.ch.weighted": "Kırılganlık-ağırlıklı",
      "sites.ch.ba_title": "En çok değişen mahalleler · {m} dk içinde nüfus payı",
      "sites.ch.before": "Önce",
      "sites.ch.after": "Sonra",
      "sites.ch.no_change": "Bu eşikte hiçbir mahallede değişim yok.",
      "sites.map.thr": "Harita eşiği",
      "sites.map.min": "{m} dk",
      "sites.map.legend": "Mahalle değişimi · {m} dk içinde nüfus payı (yüzde puan)",
      "sites.map.no_change": "değişim yok",
      "sites.map.no_pop": "nüfus yok · Veri yok",
      "sites.saved.title": "Kayıtlı eskizler",
      "sites.saved.empty": "Kayıtlı eskiz yok.",
      "sites.saved.load": "Aç",
      "sites.saved.delete": "Sil",
      "sites.saved.compare": "Karşılaştırmaya al",
      "sites.saved.n": "{n} aday",
      "sites.export.geojson": "GeoJSON indir",
      "sites.export.csv": "Mahalle CSV indir",
      "sites.pf.title": "Yayımlanmış Pareto portföyü ile karşılaştır",
      "sites.pf.solution": "Portföy",
      "sites.pf.pick": "Portföy seçin",
      "sites.pf.show": "Haritada göster ve değerlendir",
      "sites.pf.hide": "Portföyü kaldır",
      "sites.pf.opt": "{id} · {nc} oluştur + {nu} iyileştir",
      "sites.pf.note": "Betimleyici karşılaştırma: portföy adayları aynı keşifsel erişim ölçüsüyle değerlendirilir; koşunun U/C/R/Q değerleri değildir ve sıralama yapılmaz.",
      "sites.pf.mode_hint": "Bu koşu “{mode}” kipine karşılık geliyor.",
      "sites.pf.none": "Bu koşunun portföyü boş.",
      "sites.pf.label": "Portföy {id}",
      "sites.pf.overlap": "Eskizle ortak aday: {n}",
      "sites.cmp.intro": "En çok üç kayıtlı eskiz ve seçili portföy yan yana; tümü seçili kipte yeniden değerlendirilir. Betimleyicidir, sıralama yoktur.",
      "sites.cmp.empty": "Karşılaştırmak için Senaryo eskizi sekmesinde eskiz kaydedip “Karşılaştırmaya al” deyin.",
      "sites.cmp.max": "En çok üç eskiz karşılaştırılabilir.",
      "sites.cmp.metric": "Gösterge",
      "sites.cmp.current": "Geçerli eskiz",
      "sites.cmp.chart": "Yeni erişen nüfus (kişi)",
      "sites.cmp.n": "Aday sayısı",
      "sites.err": "Hata: {msg}"
    },
    en: {
      "sites.title": "Candidate Site Explorer",
      "sites.subtitle": "Candidate pool, candidate card and manual scenario sketch",
      "sites.tab.explore": "Explorer",
      "sites.tab.sketch": "Scenario sketch",
      "sites.tab.compare": "Compare",
      "sites.mode": "Access mode",
      "sites.mode.daily": "Everyday park access (N0)",
      "sites.mode.emergency": "Emergency assembly (N1)",
      "sites.mode_hint_daily": "Everyday mode: existing everyday park supply (3,604 spaces) on the intact walking network (N0, 4.5 km/h). Upgrade candidates are already in this supply, so they do not change walking times.",
      "sites.mode_hint_emergency": "Emergency mode: 1,713 eligible assembly areas on the slope + debris slowdown network (N1). Capacity field ΔK S2 (days, base).",
      "sites.run": "Published run",
      "sites.run_none": "No published run",
      "sites.run_hint": "Selection frequency and the portfolio comparison are read from this run.",
      "sites.run_ready": "final",
      "sites.run_not_ready": "not final",
      "sites.run_superseded": "superseded",
      "sites.warming": "Loading the candidate pool and network OD matrix (~10 s on first open)…",
      "sites.warm_error": "Data could not be loaded: {msg}",
      "sites.f.types": "Type",
      "sites.f.ilce": "District",
      "sites.f.all": "All",
      "sites.f.audit": "Audit class",
      "sites.f.own": "Ownership",
      "sites.f.area_min": "Area ≥ (m²)",
      "sites.f.area_max": "Area ≤ (m²)",
      "sites.f.need_min": "Insufficiency ≥ (0–1)",
      "sites.f.vuln_min": "Vulnerability ≥ (0–1)",
      "sites.f.search": "Search (id, neighbourhood)",
      "sites.f.sort": "Sort",
      "sites.f.desc": "Descending",
      "sites.f.reset": "Reset filters",
      "sites.type.create": "Create",
      "sites.type.upgrade": "Upgrade",
      "sites.type.protect": "Protect",
      "sites.type.connect": "Connect",
      "sites.sort.priority_rank": "Paper 01 priority rank",
      "sites.sort.area_m2": "Area",
      "sites.sort.insufficiency_rate": "Insufficiency rate",
      "sites.sort.vulnerability_index": "Vulnerability index",
      "sites.sort.pop_400": "Population within 400 m",
      "sites.sort.pop_800": "Population within 800 m",
      "sites.sort.nearest_park_m": "Distance to nearest park",
      "sites.sort.alone_new_600": "Newly within 10 min (alone)",
      "sites.sort.q_j": "q_j cost proxy",
      "sites.sort.candidate_id": "Id",
      "sites.count": "{n} candidates · first {m} in the table, {k} on the map",
      "sites.count_trunc": "The filter returned {n} candidates; the map shows the first {k}. Narrow the filter to see the rest.",
      "sites.none": "No candidate matches the filter.",
      "sites.col.id": "Candidate",
      "sites.col.type": "Type",
      "sites.col.place": "District · neighbourhood",
      "sites.col.area": "Area m²",
      "sites.col.audit": "Audit",
      "sites.col.own": "Ownership",
      "sites.col.need": "Insufficiency",
      "sites.col.new10": "New 10 min",
      "sites.col.q": "q_j",
      "sites.col.add": "Sketch",
      "sites.table_caption": "Candidate pool; click a row to open the candidate card.",
      "sites.add": "Add to sketch",
      "sites.added": "In sketch",
      "sites.remove": "Remove from sketch",
      "sites.not_sketchable": "Protect/connect candidates are outside the decision space (create + upgrade) and cannot be sketched.",
      "sites.warn_hard": "{id} is a hard exclusion: it has no OD, so no access effect is computed (No data).",
      "sites.cap_reached": "A sketch can hold at most {n} candidates.",
      "sites.card.title": "Candidate card",
      "sites.card.empty": "Pick a candidate in the table or on the map.",
      "sites.card.zoom": "Show on map",
      "sites.card.close": "Close card",
      "sites.card.attrs": "Attributes",
      "sites.card.radar": "Pool percentile (among candidates of the same type)",
      "sites.card.radar_note": "Each axis is the percentile rank of the raw value within the same-type pool (0–100); a high value is neither good nor bad. Missing axes stay empty.",
      "sites.card.context": "Nearby context",
      "sites.card.freq": "Selection frequency in the published run",
      "sites.card.freq_none": "No run selected.",
      "sites.card.freq_missing": "This run could not be read.",
      "sites.card.freq_value": "Selection frequency {v} · in {n}/{m} Pareto portfolios",
      "sites.card.freq_absent": "Not in this run's frequency table · in {n}/{m} Pareto portfolios",
      "sites.card.freq_seeds": "Share of seeds {v}",
      "sites.card.need_from_unit": "Insufficiency and vulnerability are taken from the neighbourhood value for this candidate (added in data contract v2).",
      "sites.card.unrouted": "This candidate has no network OD (hard exclusion); its access effect cannot be computed.",
      "sites.card.in_daily": "This space is already in the everyday park supply; in everyday mode it does not change walking times.",
      "sites.a.area": "Area",
      "sites.a.length": "Length",
      "sites.a.place": "District · neighbourhood",
      "sites.a.audit": "Audit class",
      "sites.a.audit_reasons": "Audit reasons",
      "sites.a.own": "Ownership class",
      "sites.a.instr": "Implementation instrument",
      "sites.a.plan": "Plan class",
      "sites.a.q": "q_j (relative cost proxy, not TRY)",
      "sites.a.dk": "ΔK capacity (persons) S0 / S1 / S2 / S3 / everyday",
      "sites.a.need": "Insufficiency rate",
      "sites.a.vuln": "Vulnerability index",
      "sites.a.rank": "Paper 01 priority rank",
      "sites.a.trigger": "Trigger",
      "sites.a.final_class": "Typology class (A13)",
      "sites.a.access_points": "Access points",
      "sites.a.public_share": "Municipal ownership share",
      "sites.a.acq_share": "Acquisition-likely share",
      "sites.a.hz_soft": "ZE soil share",
      "sites.a.fault": "Distance to fault",
      "sites.a.slope": "Mean slope",
      "sites.c.pop400": "Population within 400 m",
      "sites.c.pop800": "Population within 800 m",
      "sites.c.nearest": "Nearest other park",
      "sites.c.reach10": "Reached within 10 min (alone)",
      "sites.c.new10": "Newly within 10 min (alone)",
      "sites.c.note": "Population: building population snapped to network nodes; 400/800 m and park distance are Euclidean, EPSG:5253, from the site edge. 10-minute values come from the published walking OD in the selected mode.",
      "sites.ax.area": "Area",
      "sites.ax.need": "Insufficiency",
      "sites.ax.vuln": "Vulnerability",
      "sites.ax.pop400": "Pop. 400 m",
      "sites.ax.new10": "New within 10 min",
      "sites.ax.isolation": "Distance to park",
      "sites.ax.cost": "q_j cost",
      "sites.sk.intro": "Pick a few candidates; the exploratory before/after access updates instantly as the selection changes. This is not an optimisation or a recommendation.",
      "sites.sk.name": "Sketch name",
      "sites.sk.default_name": "Sketch {n}",
      "sites.sk.picks": "Picked candidates ({n}/{max})",
      "sites.sk.empty": "No candidate picked yet. Use “Add to sketch” in the Explorer tab.",
      "sites.sk.clear": "Clear",
      "sites.sk.similar": "Find similar on the front",
      "sites.sk.save": "Save",
      "sites.sk.saved": "Sketch saved.",
      "sites.sk.save_failed": "Browser storage is unavailable; the sketch is kept for this session only.",
      "sites.sk.evaluating": "Computing…",
      "sites.sk.eval_done": "Evaluated in {ms} ms",
      "sites.sk.results": "Exploratory evaluation",
      "sites.k.area_create": "New park area (create)",
      "sites.k.area_upgrade": "Upgraded area",
      "sites.k.q": "Σ q_j (not TRY)",
      "sites.k.cap": "Σ ΔK ({field})",
      "sites.k.new": "Newly within {m} min",
      "sites.k.wnew": "weighted {v}",
      "sites.k.improved": "Population with shorter time",
      "sites.k.gain": "mean gain {v} s",
      "sites.k.mahalle": "Neighbourhoods affected",
      "sites.warn.unrouted": "Candidates without OD (not in the access effect): {ids}",
      "sites.warn.not_sketchable": "Candidates left out of the sketch: {ids}",
      "sites.warn.cap_missing": "{n} candidates have no capacity value.",
      "sites.warn.q_missing": "{n} candidates have no q_j value.",
      "sites.ch.new_title": "Population gaining access",
      "sites.ch.persons": "Persons",
      "sites.ch.weighted": "Vulnerability-weighted",
      "sites.ch.ba_title": "Most changed neighbourhoods · share of population within {m} min",
      "sites.ch.before": "Before",
      "sites.ch.after": "After",
      "sites.ch.no_change": "No neighbourhood changes at this threshold.",
      "sites.map.thr": "Map threshold",
      "sites.map.min": "{m} min",
      "sites.map.legend": "Neighbourhood change · share of population within {m} min (percentage points)",
      "sites.map.no_change": "no change",
      "sites.map.no_pop": "no population · No data",
      "sites.saved.title": "Saved sketches",
      "sites.saved.empty": "No saved sketch.",
      "sites.saved.load": "Open",
      "sites.saved.delete": "Delete",
      "sites.saved.compare": "Add to comparison",
      "sites.saved.n": "{n} candidates",
      "sites.export.geojson": "Download GeoJSON",
      "sites.export.csv": "Download neighbourhood CSV",
      "sites.pf.title": "Compare with a published Pareto portfolio",
      "sites.pf.solution": "Portfolio",
      "sites.pf.pick": "Choose a portfolio",
      "sites.pf.show": "Show on map and evaluate",
      "sites.pf.hide": "Remove portfolio",
      "sites.pf.opt": "{id} · {nc} create + {nu} upgrade",
      "sites.pf.note": "Descriptive comparison: the portfolio's candidates are evaluated with the same exploratory access measure; these are not the run's U/C/R/Q values and nothing is ranked.",
      "sites.pf.mode_hint": "This run corresponds to the “{mode}” mode.",
      "sites.pf.none": "This run's portfolio is empty.",
      "sites.pf.label": "Portfolio {id}",
      "sites.pf.overlap": "Candidates shared with the sketch: {n}",
      "sites.cmp.intro": "Up to three saved sketches and the selected portfolio side by side; all are re-evaluated in the selected mode. Descriptive only, no ranking.",
      "sites.cmp.empty": "To compare, save a sketch in the Scenario sketch tab and choose “Add to comparison”.",
      "sites.cmp.max": "At most three sketches can be compared.",
      "sites.cmp.metric": "Indicator",
      "sites.cmp.current": "Current sketch",
      "sites.cmp.chart": "Population newly within reach (persons)",
      "sites.cmp.n": "Candidates",
      "sites.err": "Error: {msg}"
    }
  });

  /* ---------------- state ---------------- */
  const S = {
    tab: "explore", mode: "daily", maxPicks: 12, ready: false, warmError: null,
    facets: null, rows: [], total: 0, returned: 0, prov: null, listError: null,
    f: { types: ["create", "upgrade"], ilce: "", audit: "", own: "", areaMin: "", areaMax: "", needMin: "", vulnMin: "", q: "", sort: "priority_rank", desc: false },
    card: null, cardId: null, cardError: null,
    picks: [], pickInfo: {}, name: "", evalRes: null, evalBusy: false, evalError: null, mapThr: 600,
    runs: [], runId: "", front: null, solId: "", portIds: [], portRes: null, portError: null,
    saved: [], compare: [], cmpRes: {}, cmpBusy: false,
    mahalle: null
  };
  let panelApi = null, bound = false, listTimer = null, evalTimer = null, listSeq = 0, evalSeq = 0, mapBound = false;

  /* ---------------- helpers ---------------- */
  const n0 = v => ext.fmt(v, 0);
  const n1 = v => ext.fmt(v, 1);
  const pct = v => (v === null || v === undefined || !Number.isFinite(+v)) ? t("ext.no_data") : (P.pct ? P.pct(v) : `${Math.round(v * 100)}%`);
  const nd = () => `<span class="sites-nd">${esc(t("ext.no_data"))}</span>`;
  const val = (v, f = n0) => (v === null || v === undefined) ? nd() : esc(f(v));
  const typeName = k => t(`sites.type.${k}`);
  const auditName = k => k ? t(`audit.${k}`, { fallback: k }) : t("ext.no_data");
  const ownName = k => k ? t(`own.${k}`, { fallback: k }) : t("ext.no_data");
  const instrName = k => k ? t(`instr.${k}`, { fallback: k }) : t("ext.no_data");
  const modeKey = () => S.mode === "emergency" ? "emergency" : "daily";
  const sortField = s => s === "alone_new_600" ? `alone_new_600_${modeKey()}` : s;
  function readStore() { try { const raw = localStorage.getItem(STORE_KEY); const v = raw ? JSON.parse(raw) : []; return Array.isArray(v) ? v.filter(x => x && Array.isArray(x.ids)) : []; } catch (_) { return []; } }
  function writeStore() { try { localStorage.setItem(STORE_KEY, JSON.stringify(S.saved.slice(0, MAX_SAVED))); return true; } catch (_) { return false; } }
  function opt(value, label, selected) { return `<option value="${esc(value)}"${selected ? " selected" : ""}>${esc(label)}</option>`; }

  /* ---------------- data ---------------- */
  async function warmUp() {
    S.ready = false; S.warmError = null; render();
    try {
      let st = await ext.api(`${API}/status?warm=1`);
      S.maxPicks = st.max_picks || 12;
      while (!(st.pool_ready && st.network_ready)) {
        if (st.error) throw new Error(st.error);
        await new Promise(r => setTimeout(r, 700));
        st = await ext.api(`${API}/status`);
      }
      S.ready = true;
      const [facets] = await Promise.all([ext.api(`${API}/facets`), loadRuns()]);
      S.facets = facets;
      render();
      loadList();
    } catch (e) { S.warmError = e.message; render(); }
  }
  async function loadRuns() {
    try {
      const data = await ext.api("/api/v1/final-runs");
      S.runs = (data.runs || []).filter(r => !r.load_error);
      if (!S.runId && S.runs.length) S.runId = (S.runs.find(r => !r.superseded) || S.runs[0]).run_id;
    } catch (_) { S.runs = []; }
  }
  function listQuery() {
    const f = S.f, q = new URLSearchParams();
    q.set("types", f.types.join(","));
    if (f.ilce) q.set("ilce", f.ilce);
    if (f.audit) q.set("audit", f.audit);
    if (f.own) q.set("own", f.own);
    if (f.areaMin !== "") q.set("area_min", f.areaMin);
    if (f.areaMax !== "") q.set("area_max", f.areaMax);
    if (f.needMin !== "") q.set("need_min", f.needMin);
    if (f.vulnMin !== "") q.set("vuln_min", f.vulnMin);
    if (f.q) q.set("q", f.q);
    q.set("sort", sortField(f.sort)); q.set("desc", f.desc ? "true" : "false"); q.set("limit", "1500");
    return q.toString();
  }
  async function loadList() {
    if (!S.ready) return;
    const seq = ++listSeq;
    if (!S.f.types.length) { S.rows = []; S.total = 0; S.returned = 0; renderList(); drawPool(); return; }
    panelApi && panelApi.busy(true);
    try {
      const data = await ext.api(`${API}/pool?${listQuery()}`);
      if (seq !== listSeq) return;
      S.rows = data.rows || []; S.total = data.total; S.returned = data.returned; S.prov = data.provenance; S.listError = null;
      S.rows.forEach(r => { if (S.picks.includes(r.id)) S.pickInfo[r.id] = r; });
      panelApi && panelApi.setProvenance(data.provenance);
    } catch (e) { if (seq === listSeq) { S.listError = e.message; S.rows = []; } }
    finally { if (seq === listSeq) { panelApi && panelApi.busy(false); renderList(); drawPool(); } }
  }
  function scheduleList() { clearTimeout(listTimer); listTimer = setTimeout(loadList, 260); }
  async function openCard(id, { zoom = false, switchTab = true } = {}) {
    if (!id) return;
    S.cardId = id; S.cardError = null;
    if (switchTab && S.tab !== "explore") { S.tab = "explore"; render(); }
    renderCard(true);
    try {
      const q = `?mode=${S.mode}` + (S.runId ? `&run_id=${encodeURIComponent(S.runId)}` : "");
      const card = await ext.api(`${API}/candidates/${encodeURIComponent(id)}${q}`);
      if (S.cardId !== id) return;
      S.card = card;
      if (S.picks.includes(id)) S.pickInfo[id] = { ...(S.pickInfo[id] || {}), ...card };
      drawSelected(zoom);
    } catch (e) { if (S.cardId === id) { S.card = null; S.cardError = e.message; } }
    renderCard(false);
    highlightRow();
  }
  function evalBody(ids, extra = {}) { return { candidate_ids: ids, mode: S.mode, map_threshold: S.mapThr, ...extra }; }
  function scheduleEval() { clearTimeout(evalTimer); evalTimer = setTimeout(runEval, 180); }
  async function runEval() {
    const seq = ++evalSeq;
    if (!S.picks.length) { S.evalRes = null; S.evalError = null; renderSketch(); drawChange(); drawPicks(); return; }
    S.evalBusy = true; renderSketchStatus();
    try {
      const res = await ext.api(`${API}/sketch/evaluate`, { method: "POST", body: evalBody(S.picks) });
      if (seq !== evalSeq) return;
      S.evalRes = res; S.evalError = null;
      (res.sites || []).forEach(p => { S.pickInfo[p.id] = { sketchable: true, ...p, ...(S.pickInfo[p.id] || {}) }; });
      panelApi && panelApi.setProvenance(res.provenance);
    } catch (e) { if (seq === evalSeq) { S.evalError = e.message; S.evalRes = null; } }
    finally { if (seq === evalSeq) { S.evalBusy = false; renderSketch(); drawChange(); drawPicks(); } }
  }
  async function ensureMahalle() {
    if (S.mahalle) return S.mahalle;
    S.mahalle = await ext.api(`${API}/mahalle`);
    return S.mahalle;
  }
  async function loadFront() {
    S.frontFor = S.runId;
    S.front = null; S.solId = ""; S.portIds = []; S.portRes = null; S.portError = null;
    if (!S.runId) { renderPortfolio(); return; }
    try { S.front = await ext.api(`/api/v1/final-runs/${encodeURIComponent(S.runId)}/front`); }
    catch (e) { S.portError = e.message; }
    renderPortfolio(); drawPortfolio();
  }
  async function evalPortfolio() {
    const sol = S.front && (S.front.solutions || []).find(s => s.id === S.solId);
    if (!sol) return;
    S.portIds = sol.ids || []; S.portRes = null; S.portError = null;
    drawPortfolio();
    if (!S.portIds.length) { renderPortfolio(); return; }
    renderPortfolio(true);
    try {
      S.portRes = await ext.api(`${API}/sketch/evaluate`, { method: "POST", body: evalBody(S.portIds, { source: "final_run", run_id: S.runId, solution_id: S.solId }) });
    } catch (e) { S.portError = e.message; }
    renderPortfolio(); drawPortfolio(); renderCompareIfOpen();
  }

  /* ---------------- picks ---------------- */
  function addPick(id, info) {
    if (S.picks.includes(id)) return;
    const row = info || S.rows.find(r => r.id === id) || (S.card && S.card.id === id ? S.card : null);
    if (row && row.sketchable === false) { ext.toast(t("sites.not_sketchable")); return; }
    if (S.picks.length >= S.maxPicks) { ext.toast(t("sites.cap_reached", { n: S.maxPicks })); return; }
    S.picks.push(id); if (row) S.pickInfo[id] = row;
    if (row && row.audit === "hard_exclusion") ext.toast(t("sites.warn_hard", { id }), 5000);
    afterPicksChanged();
  }
  function removePick(id) { S.picks = S.picks.filter(x => x !== id); afterPicksChanged(); }
  function afterPicksChanged() { renderList(); renderCard(false); renderSketch(); drawPicks(); scheduleEval(); }

  /* ---------------- map ---------------- */
  function poolFC(rows) {
    return { type: "FeatureCollection", features: rows.filter(r => Number.isFinite(r.lon) && Number.isFinite(r.lat)).map(r => ({ type: "Feature", geometry: { type: "Point", coordinates: [r.lon, r.lat] }, properties: { id: r.id, type: r.type } })) };
  }
  function bindMap(m) {
    if (mapBound) return; mapBound = true;
    const click = e => { if (ext.isDrawing()) return; const f = e.features && e.features[0]; if (f && f.properties && f.properties.id) openCard(String(f.properties.id)); };
    ["ext-sites-pool", "ext-sites-picks", "ext-sites-port"].forEach(id => {
      m.on("click", id, click);
      m.on("mouseenter", id, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = "pointer"; });
      m.on("mouseleave", id, () => { if (!ext.isDrawing()) m.getCanvas().style.cursor = ""; });
    });
  }
  function ensureLayers() {
    const m = ext.getMap(); if (!m) return false;
    const empty = { type: "FeatureCollection", features: [] };
    ["ext-sites-chg", "ext-sites-sel", "ext-sites-pool", "ext-sites-port", "ext-sites-picks"].forEach(s => { if (!m.getSource(s)) ext.setGeoJSON(s, empty); });
    ext.addLayerOnce({ id: "ext-sites-chg-fill", type: "fill", source: "ext-sites-chg", paint: { "fill-color": ["coalesce", ["get", "_c"], "rgba(0,0,0,0)"], "fill-opacity": 0.62 } });
    ext.addLayerOnce({ id: "ext-sites-chg-line", type: "line", source: "ext-sites-chg", paint: { "line-color": ext.isDark() ? "rgba(255,255,255,0.28)" : "rgba(60,50,40,0.28)", "line-width": 0.6 } });
    ext.addLayerOnce({ id: "ext-sites-sel-fill", type: "fill", source: "ext-sites-sel", filter: ["==", "$type", "Polygon"], paint: { "fill-color": "#1f9b8e", "fill-opacity": 0.28 } });
    ext.addLayerOnce({ id: "ext-sites-sel-line", type: "line", source: "ext-sites-sel", paint: { "line-color": "#0b463f", "line-width": 2.4 } });
    ext.addLayerOnce({ id: "ext-sites-pool", type: "circle", source: "ext-sites-pool", paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 2.2, 13, 4.5, 16, 7],
      "circle-color": ["match", ["get", "type"], "create", TYPE_COLORS.create, "upgrade", TYPE_COLORS.upgrade, "protect", TYPE_COLORS.protect, TYPE_COLORS.connect],
      "circle-stroke-color": "#ffffff", "circle-stroke-width": 0.6, "circle-opacity": 0.85 } });
    ext.addLayerOnce({ id: "ext-sites-port", type: "circle", source: "ext-sites-port", paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 5, 14, 9], "circle-color": "rgba(0,0,0,0)",
      "circle-stroke-color": "#7a4fb0", "circle-stroke-width": 2.4 } });
    ext.addLayerOnce({ id: "ext-sites-picks", type: "circle", source: "ext-sites-picks", paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 4.5, 14, 8], "circle-color": "#c96e52",
      "circle-stroke-color": "#ffffff", "circle-stroke-width": 2 } });
    bindMap(m);
    return true;
  }
  function drawPool() { ext.whenMap(() => { if (!isOpen() || !ensureLayers()) return; ext.setGeoJSON("ext-sites-pool", poolFC(S.rows)); }); }
  function drawPicks() {
    ext.whenMap(() => {
      if (!isOpen() || !ensureLayers()) return;
      const rows = S.picks.map(id => S.pickInfo[id]).filter(Boolean);
      ext.setGeoJSON("ext-sites-picks", poolFC(rows));
    });
  }
  function drawSelected(zoom) {
    ext.whenMap(() => {
      if (!isOpen() || !ensureLayers()) return;
      const fc = S.card && S.card.geometry ? { type: "FeatureCollection", features: [{ type: "Feature", geometry: S.card.geometry, properties: { id: S.card.id } }] } : { type: "FeatureCollection", features: [] };
      ext.setGeoJSON("ext-sites-sel", fc);
      if (zoom && fc.features.length) ext.fitGeoJSON(fc, 120);
    });
  }
  function drawPortfolio() {
    ext.whenMap(() => {
      if (!isOpen() || !ensureLayers()) return;
      const rows = S.portIds.length && S.portRes ? (S.portRes.sites || []) : [];
      ext.setGeoJSON("ext-sites-port", poolFC(rows));
    });
  }
  function changeClasses(res) {
    const pos = res.mahalle.map(m => m.delta_pp).filter(v => Number.isFinite(v) && v > 0);
    const neg = res.mahalle.map(m => m.delta_pp).filter(v => Number.isFinite(v) && v < 0).map(v => -v);
    const ramp = ext.ramp("diverge", 7); // [blue … neutral … red]; gains are shown in the teal/blue half
    const posCols = [ramp[2], ramp[1], ramp[0]], negCols = [ramp[4], ramp[5], ramp[6]];
    const pb = pos.length >= 3 ? ext.breaks(pos, 3, "quantile") : pos.length ? [Math.max(...pos)] : [];
    const nb = neg.length >= 3 ? ext.breaks(neg, 3, "quantile") : neg.length ? [Math.max(...neg)] : [];
    const cls = v => {
      if (v === null || v === undefined || !Number.isFinite(v)) return null;
      if (Math.abs(v) < 1e-9) return { c: ramp[3], k: "zero" };
      const arr = v > 0 ? pb : nb, cols = v > 0 ? posCols : negCols, a = Math.abs(v);
      let i = arr.findIndex(b => a <= b); if (i < 0) i = arr.length; i = Math.min(i, cols.length - 1);
      return { c: cols[i], k: (v > 0 ? "p" : "n") + i };
    };
    const legend = [];
    const edges = (arr, max) => { const out = []; let lo = 0; arr.forEach(b => { out.push([lo, b]); lo = b; }); if (max > lo || !out.length) out.push([lo, max]); return out.slice(0, 3); };
    if (pos.length) edges(pb, Math.max(...pos)).forEach((e, i) => legend.push({ c: posCols[Math.min(i, 2)], label: `+${n1(e[0])} – +${n1(e[1])}` }));
    if (neg.length) edges(nb, Math.max(...neg)).forEach((e, i) => legend.push({ c: negCols[Math.min(i, 2)], label: `−${n1(e[0])} – −${n1(e[1])}` }));
    legend.push({ c: ramp[3], label: t("sites.map.no_change") });
    legend.push({ c: "nd", label: t("sites.map.no_pop") });
    return { cls, legend };
  }
  async function drawChange() {
    if (!isOpen()) return;
    const res = S.evalRes;
    if (!res) { ext.whenMap(() => { if (ensureLayers()) ext.setGeoJSON("ext-sites-chg", { type: "FeatureCollection", features: [] }); }); return; }
    let fc; try { fc = await ensureMahalle(); } catch (_) { return; }
    const { cls } = changeClasses(res);
    const by = new Map(res.mahalle.map(m => [m.unit_id, m]));
    const features = (fc.features || []).map(f => {
      const m = by.get(f.properties.unit_id); const c = m ? cls(m.delta_pp) : null;
      return { type: "Feature", geometry: f.geometry, properties: { unit_id: f.properties.unit_id, _c: c ? c.c : (ext.isDark() ? "#4a443c" : "#d9d2c7"), dpp: m ? m.delta_pp : null } };
    });
    ext.whenMap(() => { if (isOpen() && ensureLayers()) ext.setGeoJSON("ext-sites-chg", { type: "FeatureCollection", features }); });
  }
  function clearMap() { ext.removeByPrefix("ext-sites-"); } // delegated layer handlers stay valid for re-added layers
  function redrawAll() { drawPool(); drawPicks(); drawSelected(false); drawChange(); drawPortfolio(); }

  /* ---------------- rendering ---------------- */
  function isOpen() { return panelApi && !panelApi.el.hidden; }
  function render() {
    if (!panelApi) return;
    const b = panelApi.body;
    if (!S.ready) {
      b.innerHTML = `<div class="sites-root"><p class="sites-loading" role="status">${S.warmError ? esc(t("sites.warm_error", { msg: S.warmError })) : esc(t("sites.warming"))}</p></div>`;
      return;
    }
    const tabs = ["explore", "sketch", "compare"].map(k => `<button type="button" role="tab" id="sites-tab-${k}" aria-controls="sites-pane-${k}" aria-selected="${S.tab === k}" tabindex="${S.tab === k ? 0 : -1}" data-act="tab" data-tab="${k}">${esc(t(`sites.tab.${k}`))}${k === "sketch" && S.picks.length ? ` <span class="sites-count">${S.picks.length}</span>` : ""}</button>`).join("");
    const runOpts = S.runs.length ? S.runs.map(r => opt(r.run_id, `${r.title || r.run_id}${runStamp(r)} · ${r.readiness && r.readiness.research_result_ready ? t("sites.run_ready") : t("sites.run_not_ready")}${r.superseded ? " · " + t("sites.run_superseded") : ""}`, r.run_id === S.runId)).join("") : opt("", t("sites.run_none"), true);
    b.innerHTML = `<div class="sites-root">
      <div class="sites-top">
        <label class="ext-field">${esc(t("sites.mode"))}
          <select data-bind="mode">${opt("daily", t("sites.mode.daily"), S.mode === "daily")}${opt("emergency", t("sites.mode.emergency"), S.mode === "emergency")}</select></label>
        <label class="ext-field sites-run">${esc(t("sites.run"))}
          <select data-bind="run" ${S.runs.length ? "" : "disabled"} title="${esc(t("sites.run_hint"))}">${runOpts}</select></label>
      </div>
      <p class="ext-note">${esc(t(S.mode === "emergency" ? "sites.mode_hint_emergency" : "sites.mode_hint_daily"))}</p>
      <div class="ext-tabs" role="tablist" aria-label="${esc(t("sites.title"))}">${tabs}</div>
      <div class="sites-pane" id="sites-pane-explore" role="tabpanel" aria-labelledby="sites-tab-explore" ${S.tab === "explore" ? "" : "hidden"}>
        ${filtersHtml()}
        <div class="sites-list" data-slot="list"></div>
        <section class="sites-card" data-slot="card" aria-live="polite"></section>
      </div>
      <div class="sites-pane" id="sites-pane-sketch" role="tabpanel" aria-labelledby="sites-tab-sketch" ${S.tab === "sketch" ? "" : "hidden"}>
        <div data-slot="sketch"></div>
        <section class="sites-sec" data-slot="portfolio"></section>
        <section class="sites-sec" data-slot="saved"></section>
      </div>
      <div class="sites-pane" id="sites-pane-compare" role="tabpanel" aria-labelledby="sites-tab-compare" ${S.tab === "compare" ? "" : "hidden"}>
        <div data-slot="compare"></div>
      </div>
    </div>`;
    if (S.tab === "explore") { renderList(); renderCard(false); }
    if (S.tab === "sketch") { renderSketch(); renderPortfolio(); renderSaved(); if (S.runId && S.frontFor !== S.runId) loadFront(); }
    if (S.tab === "compare") renderCompare();
  }
  function filtersHtml() {
    const f = S.f, fc = S.facets || { ilce: [], audit: [], own: [], types: {} };
    const chips = TYPES.map(k => `<label class="sites-chip"><input type="checkbox" data-bind="type" value="${k}" ${f.types.includes(k) ? "checked" : ""}><i style="background:${TYPE_COLORS[k]}"></i>${esc(typeName(k))} <small>${esc(n0(fc.types[k]))}</small></label>`).join("");
    const sel = (bind, list, cur, nameFn) => `<select data-bind="${bind}">${opt("", t("sites.f.all"), !cur)}${list.map(v => opt(v, nameFn(v), v === cur)).join("")}</select>`;
    const num = (bind, v, step, label) => `<label class="ext-field">${esc(t(label))}<input type="number" inputmode="decimal" min="0" step="${step}" data-bind="${bind}" value="${esc(v)}"></label>`;
    return `<fieldset class="sites-filters"><legend class="sites-vh">${esc(t("sites.f.types"))}</legend>
      <div class="sites-chips" role="group" aria-label="${esc(t("sites.f.types"))}">${chips}</div>
      <div class="sites-fgrid">
        <label class="ext-field">${esc(t("sites.f.ilce"))}${sel("ilce", fc.ilce, f.ilce, v => ext.districtName(v))}</label>
        <label class="ext-field">${esc(t("sites.f.audit"))}${sel("audit", fc.audit, f.audit, auditName)}</label>
        <label class="ext-field">${esc(t("sites.f.own"))}${sel("own", fc.own, f.own, ownName)}</label>
        ${num("areaMin", f.areaMin, 100, "sites.f.area_min")}
        ${num("areaMax", f.areaMax, 100, "sites.f.area_max")}
        ${num("needMin", f.needMin, 0.05, "sites.f.need_min")}
        ${num("vulnMin", f.vulnMin, 0.05, "sites.f.vuln_min")}
        <label class="ext-field">${esc(t("sites.f.search"))}<input type="search" data-bind="q" value="${esc(f.q)}" autocomplete="off"></label>
        <label class="ext-field">${esc(t("sites.f.sort"))}<select data-bind="sort">${SORTS.map(s => opt(s, t(`sites.sort.${s}`), s === f.sort)).join("")}</select></label>
      </div>
      <div class="ext-row">
        <label class="sites-chip"><input type="checkbox" data-bind="desc" ${f.desc ? "checked" : ""}>${esc(t("sites.f.desc"))}</label>
        <button type="button" class="ext-btn" data-act="reset">${esc(t("sites.f.reset"))}</button>
      </div></fieldset>`;
  }
  function slot(name) { return panelApi && panelApi.body.querySelector(`[data-slot="${name}"]`); }
  function renderList() {
    const el = slot("list"); if (!el) return;
    if (S.listError) { el.innerHTML = `<p class="sites-err" role="alert">${esc(t("sites.err", { msg: S.listError }))}</p>`; return; }
    if (!S.rows.length) { el.innerHTML = `<p class="ext-note">${esc(t("sites.none"))}</p>`; return; }
    const shown = S.rows.slice(0, TABLE_ROWS), nkey = `new10_${modeKey()}`;
    const head = ["id", "type", "place", "area", "audit", "own", "need", "new10", "q", "add"].map(k => `<th scope="col">${esc(t(`sites.col.${k}`))}</th>`).join("");
    const body = shown.map(r => {
      const inSk = S.picks.includes(r.id);
      const btn = r.sketchable ? `<button type="button" class="sites-add${inSk ? " on" : ""}" data-act="${inSk ? "unpick" : "pick"}" data-id="${esc(r.id)}" aria-pressed="${inSk}" aria-label="${esc((inSk ? t("sites.remove") : t("sites.add")) + " " + r.id)}">${inSk ? "✓" : "+"}</button>` : `<span class="sites-muted" title="${esc(t("sites.not_sketchable"))}">—</span>`;
      return `<tr data-act="card" data-id="${esc(r.id)}" tabindex="0" class="${r.id === S.cardId ? "sel" : ""}">
        <td><b>${esc(r.id)}</b></td><td><span class="sites-dot" style="background:${TYPE_COLORS[r.type]}"></span>${esc(typeName(r.type))}</td>
        <td class="sites-place">${esc(ext.placeName(r.ilce, r.mahalle))}</td>
        <td class="num">${val(r.type === "connect" ? r.length_m : r.area_m2)}</td>
        <td>${r.audit ? esc(auditName(r.audit)) : nd()}</td><td>${r.own ? esc(ownName(r.own)) : nd()}</td>
        <td class="num">${val(r.need, v => ext.fmt(v, 2))}</td><td class="num">${val(r[nkey])}</td><td class="num">${val(r.q_j)}</td><td>${btn}</td></tr>`;
    }).join("");
    const trunc = S.total > S.returned ? `<p class="ext-note">${esc(t("sites.count_trunc", { n: n0(S.total), k: n0(S.returned) }))}</p>` : "";
    el.innerHTML = `<p class="sites-summary">${esc(t("sites.count", { n: n0(S.total), m: n0(shown.length), k: n0(S.returned) }))}</p>${trunc}
      <div class="ext-table-wrap sites-table-wrap"><table class="ext-table sites-table"><caption class="sites-vh">${esc(t("sites.table_caption"))}</caption><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  }
  function highlightRow() {
    const el = slot("list"); if (!el) return;
    el.querySelectorAll("tr.sel").forEach(tr => tr.classList.remove("sel"));
    const tr = [...el.querySelectorAll("tr[data-id]")].find(x => x.dataset.id === S.cardId);
    if (tr) { tr.classList.add("sel"); }
  }
  function renderCard(loading) {
    const el = slot("card"); if (!el) return;
    if (!S.cardId) { el.innerHTML = `<p class="ext-note sites-card-empty">${esc(t("sites.card.empty"))}</p>`; return; }
    if (loading && (!S.card || S.card.id !== S.cardId)) { el.innerHTML = `<p class="ext-note" role="status">${esc(t("ext.loading"))}</p>`; return; }
    if (S.cardError) { el.innerHTML = `<p class="sites-err" role="alert">${esc(t("sites.err", { msg: S.cardError }))}</p>`; return; }
    const c = S.card; if (!c) return;
    const inSk = S.picks.includes(c.id), m = modeKey();
    const dk = c.dK || {};
    const attrs = [
      c.type === "connect" ? ["sites.a.length", val(c.length_m)] : ["sites.a.area", c.area_m2 === null ? nd() : esc(n0(c.area_m2)) + " m²"],
      ["sites.a.place", esc(ext.placeName(c.ilce, c.mahalle)) || nd()],
      ["sites.a.audit", c.audit ? esc(auditName(c.audit)) : nd()],
      ["sites.a.own", c.own ? esc(ownName(c.own)) : nd()],
      ["sites.a.instr", c.instr ? esc(instrName(c.instr)) : nd()],
      ["sites.a.plan", c.plan_class ? esc(c.plan_class) : nd()],
      ["sites.a.q", val(c.q_j)],
      ["sites.a.dk", ["dK_S0", "dK_S1", "dK_S2", "dK_S3", "dK_DAILY"].map(k => val(dk[k])).join(" / ")],
      ["sites.a.need", val(c.need, v => ext.fmt(v, 3))],
      ["sites.a.vuln", val(c.vuln, v => ext.fmt(v, 3))],
      ["sites.a.rank", val(c.rank)],
      ["sites.a.final_class", c.final_class ? esc(c.final_class) : nd()],
      ["sites.a.access_points", val(c.access_points)],
      ["sites.a.public_share", c.own_public_share === null ? nd() : esc(pct(c.own_public_share))],
      ["sites.a.acq_share", c.own_acquisition_share === null ? nd() : esc(pct(c.own_acquisition_share))],
      ["sites.a.hz_soft", c.hz_soil_ZE_share === null ? nd() : esc(pct(c.hz_soil_ZE_share))],
      ["sites.a.fault", c.hz_fault_dist_m === null ? nd() : esc(n0(c.hz_fault_dist_m)) + " m"],
      ["sites.a.slope", c.slope_mean_pct === null ? nd() : "%" + esc(n1(c.slope_mean_pct))]
    ];
    if (c.audit_reasons) attrs.splice(3, 0, ["sites.a.audit_reasons", esc(c.audit_reasons)]);
    if (c.trigger) attrs.push(["sites.a.trigger", esc(c.trigger)]);
    const ctx = [
      ["sites.c.pop400", val(c.pop_400)], ["sites.c.pop800", val(c.pop_800)],
      ["sites.c.nearest", c.nearest_park_m === null ? nd() : esc(n0(c.nearest_park_m)) + " m"],
      ["sites.c.reach10", val(c[`reach10_${m}`])], ["sites.c.new10", val(c[`new10_${m}`])]
    ];
    const notes = [];
    if (c.need_from_unit) notes.push(t("sites.card.need_from_unit"));
    if (c.sketchable && !c.routed) notes.push(t("sites.card.unrouted"));
    if (c.in_daily_supply_already && S.mode === "daily") notes.push(t("sites.card.in_daily"));
    if (!c.sketchable) notes.push(t("sites.not_sketchable"));
    el.innerHTML = `<header class="sites-card-head">
        <h4><span class="sites-dot" style="background:${TYPE_COLORS[c.type]}"></span>${esc(c.id)} <small>${esc(typeName(c.type))}</small></h4>
        <div class="ext-row">
          <button type="button" class="ext-btn" data-act="zoom">${esc(t("sites.card.zoom"))}</button>
          ${c.sketchable ? `<button type="button" class="ext-btn ${inSk ? "" : "primary"}" data-act="${inSk ? "unpick" : "pick"}" data-id="${esc(c.id)}" aria-pressed="${inSk}">${esc(inSk ? t("sites.remove") : t("sites.add"))}</button>` : ""}
          <button type="button" class="ext-panel-btn" data-act="card-close" aria-label="${esc(t("sites.card.close"))}">×</button>
        </div></header>
      ${notes.length ? `<ul class="sites-notes">${notes.map(n => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
      <div class="sites-card-grid">
        <div><h5>${esc(t("sites.card.attrs"))}</h5><dl class="sites-dl">${attrs.map(([k, v]) => `<dt>${esc(t(k))}</dt><dd>${v}</dd>`).join("")}</dl></div>
        <div><h5>${esc(t("sites.card.radar"))}</h5><div class="ext-chart sites-radar" data-slot="radar" role="img" aria-label="${esc(t("sites.card.radar"))}"></div>
          <p class="ext-note">${esc(t("sites.card.radar_note"))}</p>
          <h5>${esc(t("sites.card.context"))}</h5><dl class="sites-dl">${ctx.map(([k, v]) => `<dt>${esc(t(k))}</dt><dd>${v}</dd>`).join("")}</dl>
          <p class="ext-note">${esc(t("sites.c.note"))}</p>
          <h5>${esc(t("sites.card.freq"))}</h5><p class="sites-freq">${freqHtml(c.frequency)}</p></div>
      </div>`;
    drawRadar(c);
  }
  function freqHtml(f) {
    if (!f) return esc(t("sites.card.freq_none"));
    if (f.error) return esc(t("sites.card.freq_missing"));
    const base = f.frequency !== null && f.frequency !== undefined
      ? t("sites.card.freq_value", { v: pct(f.frequency), n: n0(f.front_solutions_with_candidate), m: n0(f.front_solutions) })
      : t("sites.card.freq_absent", { n: n0(f.front_solutions_with_candidate), m: n0(f.front_solutions) });
    const seeds = f.share_of_seeds !== null && f.share_of_seeds !== undefined ? " · " + t("sites.card.freq_seeds", { v: pct(f.share_of_seeds) }) : "";
    return `${esc(base + seeds)}<br><small>${esc(f.title || f.run_id)} · ${esc(f.research_result_ready ? t("sites.run_ready") : t("sites.run_not_ready"))}</small>`;
  }
  function drawRadar(c) {
    const el = slot("card") && slot("card").querySelector('[data-slot="radar"]'); if (!el) return;
    const axes = c.radar || [];
    const values = axes.map(a => (a.pct === null || a.pct === undefined ? "-" : Math.round(a.pct * 100)));
    ext.chart(el, th => ({
      tooltip: { trigger: "item", confine: true, formatter: () => axes.map((a, i) => `${esc(t(a.key))}: ${values[i] === "-" ? esc(t("ext.no_data")) : values[i]}`).join("<br>") },
      radar: { radius: "62%", center: ["50%", "54%"], splitNumber: 4, indicator: axes.map(a => ({ name: t(a.key), max: 100 })),
        axisName: { color: th.muted, fontSize: 10.5 }, splitLine: { lineStyle: { color: th.grid } }, splitArea: { show: false }, axisLine: { lineStyle: { color: th.grid } } },
      series: [{ type: "radar", symbolSize: 4, data: [{ value: values, name: c.id, areaStyle: { opacity: 0.18 }, lineStyle: { width: 2, color: TYPE_COLORS[c.type] }, itemStyle: { color: TYPE_COLORS[c.type] } }] }]
    }));
  }
  function renderSketchStatus() {
    const el = panelApi && panelApi.body.querySelector('[data-slot="evalstatus"]');
    if (el) el.textContent = S.evalBusy ? t("sites.sk.evaluating") : (S.evalRes ? t("sites.sk.eval_done", { ms: n1(S.evalRes.elapsed_ms) }) : "");
  }
  function renderSketch() {
    const el = slot("sketch"); if (!el) return;
    const name = S.name || t("sites.sk.default_name", { n: S.saved.length + 1 });
    const chips = S.picks.map(id => { const r = S.pickInfo[id] || {}; return `<li class="sites-pick"><span class="sites-dot" style="background:${TYPE_COLORS[r.type] || "#888"}"></span><button type="button" class="sites-linkbtn" data-act="card" data-id="${esc(id)}">${esc(id)}</button><small>${esc(r.mahalle ? ext.titleTR(r.mahalle) : ext.districtName(r.ilce || ""))}</small><button type="button" class="sites-x" data-act="unpick" data-id="${esc(id)}" aria-label="${esc(t("sites.remove") + " " + id)}">×</button></li>`; }).join("");
    el.innerHTML = `<p class="ext-note">${esc(t("sites.sk.intro"))}</p>
      <div class="sites-skhead">
        <label class="ext-field">${esc(t("sites.sk.name"))}<input type="text" data-bind="name" maxlength="60" value="${esc(name)}"></label>
        <div class="ext-row">
          <button type="button" class="ext-btn primary" data-act="save" ${S.picks.length ? "" : "disabled"}>${esc(t("sites.sk.save"))}</button>
          <button type="button" class="ext-btn" data-act="clear" ${S.picks.length ? "" : "disabled"}>${esc(t("sites.sk.clear"))}</button>
          <button type="button" class="ext-btn" data-act="export-geojson" ${S.picks.length ? "" : "disabled"}>${esc(t("sites.export.geojson"))}</button>
          <button type="button" class="ext-btn" data-act="export-csv" ${S.evalRes ? "" : "disabled"}>${esc(t("sites.export.csv"))}</button>
          <button type="button" class="ext-btn" data-act="find-similar" ${S.picks.length ? "" : "disabled"}>${esc(t("sites.sk.similar"))}</button>
        </div></div>
      <h5>${esc(t("sites.sk.picks", { n: S.picks.length, max: S.maxPicks }))}</h5>
      ${S.picks.length ? `<ul class="sites-picks">${chips}</ul>` : `<p class="ext-note">${esc(t("sites.sk.empty"))}</p>`}
      <div class="sites-results" data-slot="results"></div>`;
    renderResults();
  }
  function kpi(label, value, sub) { return `<div class="ext-kpi"><b>${value}</b><span>${esc(label)}</span>${sub ? `<small>${esc(sub)}</small>` : ""}</div>`; }
  function kpisHtml(r) {
    const tiles = [
      kpi(t("sites.k.area_create"), esc(n0(r.area_create_m2)) + " m²"),
      kpi(t("sites.k.area_upgrade"), esc(n0(r.area_upgrade_m2)) + " m²"),
      kpi(t("sites.k.q"), val(r.q_sum)),
      kpi(t("sites.k.cap", { field: r.capacity_field }), val(r.capacity_sum)),
      ...r.totals.map(x => kpi(t("sites.k.new", { m: x.minutes }), esc(n0(x.pop_new)), t("sites.k.wnew", { v: n0(x.wpop_new) }))),
      kpi(t("sites.k.improved"), esc(n0(r.improved_pop)), r.mean_gain_s === null ? t("ext.no_data") : t("sites.k.gain", { v: n0(r.mean_gain_s) })),
      kpi(t("sites.k.mahalle"), esc(n0(r.mahalle_changed)))
    ];
    return `<div class="ext-kpis sites-kpis">${tiles.join("")}</div>`;
  }
  function warningsHtml(r) {
    const w = [];
    if (r.unrouted && r.unrouted.length) w.push(t("sites.warn.unrouted", { ids: r.unrouted.join(", ") }));
    if (r.not_sketchable && r.not_sketchable.length) w.push(t("sites.warn.not_sketchable", { ids: r.not_sketchable.join(", ") }));
    if (r.capacity_missing) w.push(t("sites.warn.cap_missing", { n: r.capacity_missing }));
    if (r.q_missing) w.push(t("sites.warn.q_missing", { n: r.q_missing }));
    return w.length ? `<ul class="sites-notes">${w.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
  }
  function renderResults() {
    const el = slot("results"); if (!el) return;
    if (!S.picks.length) { el.innerHTML = ""; return; }
    if (S.evalError) { el.innerHTML = `<p class="sites-err" role="alert">${esc(t("sites.err", { msg: S.evalError }))}</p>`; return; }
    const r = S.evalRes;
    const thr = [300, 600, 900].map(s => `<button type="button" class="ext-btn" data-act="thr" data-thr="${s}" aria-pressed="${S.mapThr === s}">${esc(t("sites.map.min", { m: s / 60 }))}</button>`).join("");
    if (!r) { el.innerHTML = `<p class="ext-note" role="status" data-slot="evalstatus">${esc(t("sites.sk.evaluating"))}</p>`; return; }
    const { legend } = changeClasses(r);
    el.innerHTML = `<div class="sites-reshead"><h5>${esc(t("sites.sk.results"))}</h5><span class="sites-badge">${esc(t("ext.exploratory"))}</span><span class="ext-note" role="status" data-slot="evalstatus"></span></div>
      ${warningsHtml(r)}${kpisHtml(r)}
      <div class="sites-charts">
        <div><h5>${esc(t("sites.ch.new_title"))}</h5><div class="ext-chart sites-chart" data-slot="ch-new" role="img" aria-label="${esc(t("sites.ch.new_title"))}"></div></div>
        <div><h5>${esc(t("sites.ch.ba_title", { m: S.mapThr / 60 }))}</h5>${r.top_mahalle.length ? `<div class="ext-chart sites-chart" data-slot="ch-ba" role="img" aria-label="${esc(t("sites.ch.ba_title", { m: S.mapThr / 60 }))}"></div>` : `<p class="ext-note">${esc(t("sites.ch.no_change"))}</p>`}</div>
      </div>
      <div class="sites-maptools"><span class="ext-note">${esc(t("sites.map.thr"))}</span><div class="ext-row" role="group" aria-label="${esc(t("sites.map.thr"))}">${thr}</div></div>
      <div class="ext-legend sites-legend"><b>${esc(t("sites.map.legend", { m: S.mapThr / 60 }))}</b>${legend.map(l => `<span>${l.c === "nd" ? `<i class="sites-nd-swatch"></i>` : `<i style="background:${l.c}"></i>`}${esc(l.label)}</span>`).join("")}</div>
`;
    renderSketchStatus();
    drawResultCharts(r);
  }
  function mahName(uid) { const s = String(uid || ""); const i = s.indexOf("|"); return i >= 0 ? s.slice(i + 1) : s; }
  function drawResultCharts(r) {
    const a = slot("results") && slot("results").querySelector('[data-slot="ch-new"]');
    if (a) ext.chart(a, th => ({
      grid: { left: 54, right: 12, top: 30, bottom: 26 }, legend: { top: 0, textStyle: { color: th.muted, fontSize: 11 } },
      tooltip: { trigger: "axis", confine: true, valueFormatter: v => n0(v) },
      xAxis: { type: "category", data: r.totals.map(x => t("sites.map.min", { m: x.minutes })), axisLabel: { color: th.muted }, axisLine: { lineStyle: { color: th.grid } } },
      yAxis: { type: "value", axisLabel: { color: th.muted, formatter: v => n0(v) }, splitLine: { lineStyle: { color: th.grid } } },
      series: [
        { name: t("sites.ch.persons"), type: "bar", barMaxWidth: 26, data: r.totals.map(x => x.pop_new), itemStyle: { color: "#1f9b8e", borderRadius: [3, 3, 0, 0] } },
        { name: t("sites.ch.weighted"), type: "bar", barMaxWidth: 26, data: r.totals.map(x => x.wpop_new), itemStyle: { color: "#ef9d80", borderRadius: [3, 3, 0, 0] } }
      ]
    }));
    const b = slot("results") && slot("results").querySelector('[data-slot="ch-ba"]');
    if (b) {
      const top = r.top_mahalle.slice(0, 8).reverse();
      ext.chart(b, th => ({
        grid: { left: 112, right: 16, top: 30, bottom: 24 }, legend: { top: 0, textStyle: { color: th.muted, fontSize: 11 } },
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, confine: true, valueFormatter: v => `${ext.fmt(v, 1)}%` },
        xAxis: { type: "value", max: 100, axisLabel: { color: th.muted, formatter: "{value}%" }, splitLine: { lineStyle: { color: th.grid } } },
        yAxis: { type: "category", data: top.map(m => mahName(m.unit_id)), axisLabel: { color: th.text, fontSize: 10.5, width: 104, overflow: "truncate" } },
        series: [
          { name: t("sites.ch.before"), type: "bar", barGap: "10%", barMaxWidth: 10, data: top.map(m => m.share_before === null ? "-" : m.share_before * 100), itemStyle: { color: th.muted } },
          { name: t("sites.ch.after"), type: "bar", barMaxWidth: 10, data: top.map(m => m.share_after === null ? "-" : m.share_after * 100), itemStyle: { color: "#2166ac" } }
        ]
      }));
    }
  }
  function renderPortfolio(busy) {
    const el = slot("portfolio"); if (!el) return;
    if (!S.runs.length) { el.innerHTML = `<h5>${esc(t("sites.pf.title"))}</h5><p class="ext-note">${esc(t("sites.run_none"))}</p>`; return; }
    const sols = (S.front && S.front.solutions) || [];
    const hint = modeFromRun(S.runId);
    const opts = opt("", t("sites.pf.pick"), !S.solId) + sols.map(s => opt(s.id, t("sites.pf.opt", { id: s.id, nc: s.nc, nu: s.nu }), s.id === S.solId)).join("");
    let res = "";
    if (S.portError) res = `<p class="sites-err" role="alert">${esc(t("sites.err", { msg: S.portError }))}</p>`;
    else if (busy) res = `<p class="ext-note" role="status">${esc(t("sites.sk.evaluating"))}</p>`;
    else if (S.solId && !S.portIds.length) res = `<p class="ext-note">${esc(t("sites.pf.none"))}</p>`;
    else if (S.portRes) {
      const overlap = S.portIds.filter(id => S.picks.includes(id)).length;
      res = `<p class="ext-note">${esc(t("sites.pf.label", { id: S.solId }))} · ${esc(t("sites.pf.overlap", { n: overlap }))}</p>${warningsHtml(S.portRes)}${kpisHtml(S.portRes)}`;
    }
    el.innerHTML = `<h5>${esc(t("sites.pf.title"))}</h5>
      <p class="ext-note">${esc(t("sites.pf.note"))}${hint && hint !== S.mode ? " " + esc(t("sites.pf.mode_hint", { mode: t(`sites.mode.${hint}`) })) : ""}</p>
      <div class="ext-row"><label class="ext-field sites-grow">${esc(t("sites.pf.solution"))}<select data-bind="sol" ${sols.length ? "" : "disabled"}>${opts}</select></label>
        ${S.portIds.length ? `<button type="button" class="ext-btn" data-act="pf-hide">${esc(t("sites.pf.hide"))}</button>` : ""}</div>${res}`;
  }
  function renderSaved() {
    const el = slot("saved"); if (!el) return;
    if (!S.saved.length) { el.innerHTML = `<h5>${esc(t("sites.saved.title"))}</h5><p class="ext-note">${esc(t("sites.saved.empty"))}</p>`; return; }
    el.innerHTML = `<h5>${esc(t("sites.saved.title"))}</h5><ul class="sites-saved">${S.saved.map(s => `<li>
      <span><b>${esc(s.name)}</b> <small>${esc(t("sites.saved.n", { n: s.ids.length }))} · ${esc(t(`sites.mode.${s.mode === "emergency" ? "emergency" : "daily"}`))}</small></span>
      <span class="ext-row"><button type="button" class="ext-btn" data-act="load" data-sid="${esc(s.id)}">${esc(t("sites.saved.load"))}</button>
      <button type="button" class="ext-btn" data-act="cmp-add" data-sid="${esc(s.id)}" aria-pressed="${S.compare.includes(s.id)}">${esc(t("sites.saved.compare"))}</button>
      <button type="button" class="ext-btn" data-act="del" data-sid="${esc(s.id)}">${esc(t("sites.saved.delete"))}</button></span></li>`).join("")}</ul>`;
  }
  async function renderCompare() {
    const el = slot("compare"); if (!el) return;
    const cols = S.compare.map(id => S.saved.find(s => s.id === id)).filter(Boolean);
    if (!cols.length && !S.portRes && !S.evalRes) { el.innerHTML = `<p class="ext-note">${esc(t("sites.cmp.intro"))}</p><p class="ext-note">${esc(t("sites.cmp.empty"))}</p>`; return; }
    el.innerHTML = `<p class="ext-note">${esc(t("sites.cmp.intro"))}</p><p class="ext-note" role="status">${esc(t("sites.sk.evaluating"))}</p>`;
    const entries = [];
    if (S.evalRes && S.picks.length) entries.push({ label: t("sites.cmp.current"), res: S.evalRes });
    for (const s of cols) {
      const key = `${s.id}|${S.mode}|${s.ids.join(",")}`;
      if (!S.cmpRes[key]) {
        try { S.cmpRes[key] = await ext.api(`${API}/sketch/evaluate`, { method: "POST", body: { candidate_ids: s.ids, mode: S.mode, map_threshold: 600 } }); }
        catch (e) { S.cmpRes[key] = { error: e.message }; }
      }
      entries.push({ label: s.name, res: S.cmpRes[key] });
    }
    if (S.portRes) entries.push({ label: t("sites.pf.label", { id: S.solId }), res: S.portRes });
    if (slot("compare") !== el) return;
    const ok = entries.filter(e => e.res && !e.res.error);
    const metric = (label, fn) => `<tr><th scope="row">${esc(label)}</th>${entries.map(e => `<td class="num">${e.res && !e.res.error ? fn(e.res) : esc(t("sites.err", { msg: (e.res && e.res.error) || "" }))}</td>`).join("")}</tr>`;
    const rows = [
      metric(t("sites.cmp.n"), r => esc(n0(r.used.length))),
      metric(t("sites.k.area_create"), r => esc(n0(r.area_create_m2))),
      metric(t("sites.k.area_upgrade"), r => esc(n0(r.area_upgrade_m2))),
      metric(t("sites.k.q"), r => val(r.q_sum)),
      metric(t("sites.k.cap", { field: (ok[0] && ok[0].res.capacity_field) || "ΔK" }), r => val(r.capacity_sum)),
      ...[0, 1, 2].map(i => metric(t("sites.k.new", { m: [5, 10, 15][i] }), r => esc(n0(r.totals[i].pop_new)))),
      ...[0, 1, 2].map(i => metric(`${t("sites.k.new", { m: [5, 10, 15][i] })} · ${t("sites.ch.weighted")}`, r => esc(n0(r.totals[i].wpop_new)))),
      metric(t("sites.k.improved"), r => esc(n0(r.improved_pop))),
      metric(t("sites.k.mahalle"), r => esc(n0(r.mahalle_changed)))
    ].join("");
    el.innerHTML = `<p class="ext-note">${esc(t("sites.cmp.intro"))}</p>
      <div class="ext-table-wrap"><table class="ext-table sites-cmp"><thead><tr><th scope="col">${esc(t("sites.cmp.metric"))}</th>${entries.map(e => `<th scope="col">${esc(e.label)}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>
      <h5>${esc(t("sites.cmp.chart"))}</h5><div class="ext-chart sites-chart" data-slot="ch-cmp" role="img" aria-label="${esc(t("sites.cmp.chart"))}"></div>`;
    const c = el.querySelector('[data-slot="ch-cmp"]');
    ext.chart(c, th => ({
      grid: { left: 58, right: 12, top: 34, bottom: 26 }, legend: { top: 0, type: "scroll", textStyle: { color: th.muted, fontSize: 11 } },
      tooltip: { trigger: "axis", confine: true, valueFormatter: v => n0(v) },
      xAxis: { type: "category", data: [5, 10, 15].map(m => t("sites.map.min", { m })), axisLabel: { color: th.muted } },
      yAxis: { type: "value", axisLabel: { color: th.muted, formatter: v => n0(v) }, splitLine: { lineStyle: { color: th.grid } } },
      series: ok.map((e, i) => ({ name: e.label, type: "bar", barMaxWidth: 22, data: e.res.totals.map(x => x.pop_new), itemStyle: { color: ["#1f9b8e", "#cf9836", "#5b7fb8", "#7a4fb0"][i % 4], borderRadius: [3, 3, 0, 0] } }))
    }));
  }
  function renderCompareIfOpen() { if (S.tab === "compare") renderCompare(); }
  /** Several published runs share a title; the run_id timestamp tells them apart. */
  function runStamp(r) { const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(r.run_id || ""); return m && S.runs.filter(x => x.title === r.title).length > 1 ? ` · ${m[1]}-${m[2]}-${m[3]} ${m[4]}:${m[5]}` : ""; }
  function modeFromRun(id) { const s = String(id || "").toLowerCase(); return s.includes("afet") ? "emergency" : (s.includes("gundelik") || s.includes("daily")) ? "daily" : null; }

  /* ---------------- export / storage ---------------- */
  async function exportGeoJSON() {
    if (!S.picks.length) return;
    const cards = await Promise.all(S.picks.map(id => ext.api(`${API}/candidates/${encodeURIComponent(id)}`).catch(() => null)));
    const r = S.evalRes;
    const features = cards.filter(Boolean).map(c => ({ type: "Feature", geometry: c.geometry, properties: {
      candidate_id: c.id, type: c.type, ilce: c.ilce, unit_id: c.unit_id, mahalle: c.mahalle, area_m2: c.area_m2, audit_class: c.audit,
      ownership_class: c.own, implementation_instrument: c.instr, q_j: c.q_j, insufficiency_rate: c.need, vulnerability_index: c.vuln,
      pop_400: c.pop_400, pop_800: c.pop_800, nearest_park_m: c.nearest_park_m } }));
    const fc = { type: "FeatureCollection", name: S.name || "sketch", features,
      properties: { sketch_name: S.name || t("sites.sk.default_name", { n: S.saved.length + 1 }), mode: S.mode, status: "exploratory", thesis_result: false,
        evaluation: r ? { totals: r.totals, area_create_m2: r.area_create_m2, area_upgrade_m2: r.area_upgrade_m2, q_sum: r.q_sum, capacity_field: r.capacity_field, capacity_sum: r.capacity_sum, unrouted: r.unrouted } : null,
        provenance: r ? r.provenance : null, crs_note: "EPSG:4326 display copy; analysis CRS EPSG:5253" } };
    ext.download(`paretiz_eskiz_${Date.now()}.geojson`, JSON.stringify(fc, null, 1), "application/geo+json");
  }
  function exportCSV() {
    const r = S.evalRes; if (!r) return;
    const rows = r.mahalle.map(m => ({ unit_id: m.unit_id, pop: m.pop, [`pop_within_${r.map_threshold_s}s_before`]: m.before, [`pop_within_${r.map_threshold_s}s_after`]: m.after, delta: m.delta, share_before: m.share_before, share_after: m.share_after, delta_pp: m.delta_pp, mode: r.mode, status: "exploratory" }));
    ext.download(`paretiz_eskiz_mahalle_${Date.now()}.csv`, ext.toCSV(rows), "text/csv;charset=utf-8");
  }
  function saveSketch() {
    if (!S.picks.length) return;
    const name = (S.name || t("sites.sk.default_name", { n: S.saved.length + 1 })).slice(0, 60);
    const existing = S.saved.find(s => s.name === name);
    const rec = { id: existing ? existing.id : `sk${Date.now().toString(36)}`, name, ids: [...S.picks], mode: S.mode, created: new Date().toISOString(),
      info: Object.fromEntries(S.picks.map(id => { const r = S.pickInfo[id] || {}; return [id, { type: r.type, lon: r.lon, lat: r.lat, mahalle: r.mahalle, ilce: r.ilce }]; })) };
    if (existing) Object.assign(existing, rec); else S.saved.unshift(rec);
    S.saved = S.saved.slice(0, MAX_SAVED);
    ext.toast(writeStore() ? t("sites.sk.saved") : t("sites.sk.save_failed"));
    renderSaved(); render();
  }
  function loadSketch(id) {
    const s = S.saved.find(x => x.id === id); if (!s) return;
    S.picks = s.ids.slice(0, S.maxPicks); S.name = s.name;
    S.picks.forEach(pid => { if (!S.pickInfo[pid] && s.info && s.info[pid]) S.pickInfo[pid] = { id: pid, sketchable: true, ...s.info[pid] }; });
    if (s.mode && s.mode !== S.mode) { S.mode = s.mode; render(); }
    afterPicksChanged();
  }

  /* ---------------- events ---------------- */
  function bind() {
    if (bound || !panelApi) return; bound = true;
    const root = panelApi.body;
    root.addEventListener("click", ev => {
      const el = ev.target.closest("[data-act]"); if (!el || !root.contains(el)) return;
      const act = el.dataset.act, id = el.dataset.id;
      if (act === "tab") { S.tab = el.dataset.tab; render(); return; }
      if (act === "pick") { ev.stopPropagation(); addPick(id); return; }
      if (act === "unpick") { ev.stopPropagation(); removePick(id); return; }
      if (act === "card") { openCard(id, { zoom: true }); return; }
      if (act === "card-close") { S.cardId = null; S.card = null; renderCard(false); drawSelected(false); highlightRow(); return; }
      if (act === "zoom") { drawSelected(true); return; }
      if (act === "reset") { S.f = { types: ["create", "upgrade"], ilce: "", audit: "", own: "", areaMin: "", areaMax: "", needMin: "", vulnMin: "", q: "", sort: "priority_rank", desc: false }; render(); loadList(); return; }
      if (act === "clear") { S.picks = []; S.evalRes = null; afterPicksChanged(); return; }
      if (act === "find-similar") { if (S.picks.length) ext.open("decide", { tab: "similar", candidate_ids: S.picks.slice() }); return; }
      if (act === "save") { saveSketch(); return; }
      if (act === "export-geojson") { exportGeoJSON(); return; }
      if (act === "export-csv") { exportCSV(); return; }
      if (act === "thr") { S.mapThr = +el.dataset.thr; scheduleEval(); return; }
      if (act === "load") { loadSketch(el.dataset.sid); return; }
      if (act === "del") { S.saved = S.saved.filter(s => s.id !== el.dataset.sid); S.compare = S.compare.filter(x => x !== el.dataset.sid); writeStore(); renderSaved(); return; }
      if (act === "cmp-add") {
        const sid = el.dataset.sid;
        if (S.compare.includes(sid)) S.compare = S.compare.filter(x => x !== sid);
        else if (S.compare.length >= 3) { ext.toast(t("sites.cmp.max")); return; }
        else S.compare.push(sid);
        renderSaved(); return;
      }
      if (act === "pf-hide") { S.solId = ""; S.portIds = []; S.portRes = null; renderPortfolio(); drawPortfolio(); return; }
    });
    root.addEventListener("keydown", ev => {
      const tr = ev.target.closest && ev.target.closest("tr[data-act='card']");
      if (tr && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); openCard(tr.dataset.id, { zoom: true }); }
      const tab = ev.target.closest && ev.target.closest("[role='tab']");
      if (tab && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) {
        const order = ["explore", "sketch", "compare"]; const i = order.indexOf(S.tab);
        S.tab = order[(i + (ev.key === "ArrowRight" ? 1 : order.length - 1)) % order.length]; render();
        const nt = root.querySelector(`#sites-tab-${S.tab}`); nt && nt.focus();
      }
    });
    root.addEventListener("change", ev => {
      const el = ev.target, b = el.dataset && el.dataset.bind; if (!b) return;
      if (b === "type") { S.f.types = [...root.querySelectorAll('input[data-bind="type"]:checked')].map(x => x.value); scheduleList(); return; }
      if (b === "desc") { S.f.desc = el.checked; scheduleList(); return; }
      if (["ilce", "audit", "own", "sort"].includes(b)) { S.f[b] = el.value; scheduleList(); return; }
      if (b === "mode") {
        S.mode = el.value; S.cmpRes = {}; render(); scheduleEval();
        if (S.cardId) openCard(S.cardId, { switchTab: false });
        if (S.f.sort === "alone_new_600") scheduleList();
        if (S.solId) evalPortfolio();
        return;
      }
      if (b === "run") { S.runId = el.value; loadFront(); if (S.cardId) openCard(S.cardId, { switchTab: false }); return; }
      if (b === "sol") { S.solId = el.value; if (S.solId) evalPortfolio(); else { S.portIds = []; S.portRes = null; renderPortfolio(); drawPortfolio(); } return; }
      if (b === "name") { S.name = el.value.trim(); return; }
    });
    root.addEventListener("input", ev => {
      const el = ev.target, b = el.dataset && el.dataset.bind; if (!b) return;
      if (["areaMin", "areaMax", "needMin", "vulnMin", "q"].includes(b)) { S.f[b] = el.value.trim(); scheduleList(); }
      if (b === "name") S.name = el.value.trim();
    });
  }

  ext.on("select", detail => {
    if (!isOpen() || !S.ready) return;
    const id = detail && detail.properties && (detail.properties.candidate_id || detail.properties.id);
    if (id && /^(CRE|CRN|UPG|PRO|CON)\d+/i.test(String(id)) && id !== S.cardId) openCard(String(id));
  });
  ext.on("lang", () => { if (panelApi) render(); });
  ext.on("theme", () => { if (isOpen()) { ext.removeByPrefix("ext-sites-chg-line"); redrawAll(); } });
  ext.on("panel-close", id => { if (id === "sites") clearMap(); });
  ext.on("panel-open", id => { if (id === "sites" && S.ready) redrawAll(); });

  function open() {
    panelApi = ext.panel("sites", { titleKey: "sites.title", wide: true, icon: "⌖" });
    panelApi.el.classList.add("sites-panel");
    bind();
    S.saved = readStore();
    panelApi.show();
    if (!S.ready) warmUp(); else { render(); redrawAll(); }
  }

  /** Read-only hook for other tools (Karar Odası "Benzer portföyler"): the current sketch's candidate ids. */
  window.PARETIZ_SITES_SKETCH = () => S.picks.slice();

  ext.register({
    id: "sites", icon: "⌖", titleKey: "sites.title", subtitleKey: "sites.subtitle",
    keywords: ["aday", "candidate", "site", "eskiz", "sketch", "senaryo", "scenario", "park", "portföy", "portfolio"],
    open
  });
})();
