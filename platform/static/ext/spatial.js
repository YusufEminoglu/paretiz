/* PARETİZ ext module: spatial — Mekânsal Analiz Araç Kutusu.
 * Four exploratory tools on the real local layers (EPSG:5253 on the server):
 * zonal summary, Gi* and LISA hot spots, nearest-park gaps, service-area band coverage.
 * Map ids are prefixed "ext-spatial-". All UI text comes from the string table below. */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const X = P.ext;
  const t = (k, p) => X.t(k, p);
  const esc = s => X.esc(s == null ? "" : String(s));
  const PFX = "ext-spatial-";
  const API = "/api/v1/ext/spatial";

  X.strings({
    tr: {
      "spatial.title": "Mekânsal Analiz Araç Kutusu",
      "spatial.subtitle": "Bölge özeti, sıcak nokta, park boşluğu, servis bantları",
      "spatial.tab.zonal": "Bölge özeti",
      "spatial.tab.hot": "Sıcak nokta",
      "spatial.tab.gap": "Park boşluğu",
      "spatial.tab.band": "Servis bantları",
      "spatial.tabs_label": "Analiz araçları",
      "spatial.run": "Çalıştır",
      "spatial.clear": "Haritadan temizle",
      "spatial.no_data": "Veri yok",
      "spatial.timing": "{ms} ms",
      "spatial.cancelled": "Çizim iptal edildi.",
      "spatial.warming": "Katmanlar hazırlanıyor (ilk çağrıda H3 ve yol ağı kurulur)…",
      "spatial.unit.m2": "m²",
      "spatial.unit.km2": "km²",
      "spatial.unit.m": "m",
      "spatial.unit.person": "kişi",
      "spatial.unit.m2pp": "m²/kişi",
      "spatial.unit.count": "adet",
      "spatial.unit.min": "dk",
      "spatial.unit.share": "oran",
      "spatial.unit.index": "endeks (FUR = 100)",
      "spatial.unit.s": "saniye",
      "spatial.unit.ratio01": "0–1",

      "spatial.zonal.intro": "Bir çokgen çizin veya nokta + yarıçap seçin; nüfus, park arzı, bina, aday ve erişim göstergeleri EPSG:5253'te alan-ağırlıklı hesaplanır.",
      "spatial.zonal.mode": "Bölge tanımı",
      "spatial.zonal.mode_polygon": "Çokgen çiz",
      "spatial.zonal.mode_buffer": "Nokta + tampon",
      "spatial.zonal.mode_select": "Seçili mahalle/nesne",
      "spatial.zonal.radius": "Yarıçap (m)",
      "spatial.zonal.draw": "Haritada tanımla",
      "spatial.zonal.no_selection": "Haritada çokgen bir nesne seçin (ör. mahalle), sonra yeniden deneyin.",
      "spatial.zonal.k.area": "Alan",
      "spatial.zonal.k.pop": "Nüfus (250 m grid)",
      "spatial.zonal.k.pop_mah": "Nüfus (mahalle kontrolü)",
      "spatial.zonal.pop_partial": "kısmi: {n} mahallede nüfus verisi yok",
      "spatial.zonal.k.park_area": "Kamusal park/yeşil alan",
      "spatial.zonal.k.park_pp": "Park alanı / kişi",
      "spatial.zonal.k.park_count": "Park sayısı",
      "spatial.zonal.k.bld_count": "Bina sayısı",
      "spatial.zonal.k.bld_cov": "Bina taban alanı",
      "spatial.zonal.k.create": "Oluştur adayı",
      "spatial.zonal.k.upgrade": "İyileştir adayı",
      "spatial.zonal.cov_sub": "kaplama {pct}",
      "spatial.zonal.chart_title": "Bölge değeri / FUR nüfus-ağırlıklı ortalaması",
      "spatial.zonal.chart_note": "100 = FUR ortalaması. Erişim göstergelerinde (m²/kişi) yüksek değer daha iyi; ihtiyaç göstergelerinde (yetersizlik, kırılganlık, yaşlı oranı) yüksek değer daha fazla ihtiyaç demektir.",
      "spatial.zonal.zone": "Bölge",
      "spatial.zonal.fur": "FUR",
      "spatial.zonal.mah_title": "Bölgeyle kesişen mahalleler (bölüştürülmüş nüfusa göre)",
      "spatial.zonal.col.mahalle": "Mahalle",
      "spatial.zonal.col.share": "Alan payı",
      "spatial.zonal.col.pop": "Bölüştürülen nüfus",
      "spatial.zonal.method": "Yöntem: 250 m dasimetrik nüfus hücreleri bölgeyle kesişen alan payıyla bölüştürülür (hücre içi homojen yoğunluk). Park alanı kırpılmış kamusal açık alan envanteri (gündelik arz); bina = ağırlık merkezi bölgede kalan İBB binaları.",
      "spatial.m.park_pp": "Park alanı / kişi",
      "spatial.m.g400": "400 m ağ 2SFCA",
      "spatial.m.g800": "800 m ağ 2SFCA",
      "spatial.m.g1200": "1200 m ağ 2SFCA",
      "spatial.m.gauss": "Gaussian ağ 2SFCA (mahalle)",
      "spatial.m.insuff": "Acil durum yetersizlik oranı",
      "spatial.m.vuln": "Kırılganlık endeksi",
      "spatial.m.elderly": "65+ nüfus oranı",
      "spatial.m.capacity": "Acil açık alan kapasite baskısı",

      "spatial.hot.intro": "Seçili metrikte istatistiksel olarak anlamlı yığılmaları bulur: Getis-Ord Gi* (sıcak/soğuk nokta) ve Yerel Moran's I (LISA).",
      "spatial.hot.scale": "Ölçek",
      "spatial.scale.mahalle": "Mahalle (391)",
      "spatial.scale.h3": "H3 r9 hücre",
      "spatial.hot.metric": "Metrik",
      "spatial.hot.weights": "Komşuluk",
      "spatial.hot.w_queen": "Queen bitişikliği",
      "spatial.hot.w_knn": "k en yakın komşu",
      "spatial.hot.k": "k",
      "spatial.hot.perm": "Permütasyon",
      "spatial.hot.seed": "Tohum",
      "spatial.hot.view": "Harita",
      "spatial.hot.view_gi": "Gi* sıcak/soğuk nokta",
      "spatial.hot.view_lisa": "LISA kümeleri",
      "spatial.hot.k.moran": "Global Moran's I",
      "spatial.hot.k.p": "Sözde p (permütasyon)",
      "spatial.hot.k.z": "z (permütasyon)",
      "spatial.hot.k.n": "Geçerli birim",
      "spatial.hot.k.n_sub": "{nulls} null dışarıda · {islands} ada",
      "spatial.hot.k.hot": "Sıcak nokta (≥%90)",
      "spatial.hot.k.cold": "Soğuk nokta (≥%90)",
      "spatial.hot.legend_gi": "Gi* · güven düzeyi (koşullu permütasyon)",
      "spatial.hot.legend_lisa": "LISA kümeleri · α = 0,05",
      "spatial.hot.gi.3": "Sıcak nokta · %99",
      "spatial.hot.gi.2": "Sıcak nokta · %95",
      "spatial.hot.gi.1": "Sıcak nokta · %90",
      "spatial.hot.gi.0": "Anlamlı değil",
      "spatial.hot.gi.-1": "Soğuk nokta · %90",
      "spatial.hot.gi.-2": "Soğuk nokta · %95",
      "spatial.hot.gi.-3": "Soğuk nokta · %99",
      "spatial.hot.lisa.HH": "Yüksek–Yüksek (HH)",
      "spatial.hot.lisa.LL": "Düşük–Düşük (LL)",
      "spatial.hot.lisa.HL": "Yüksek–Düşük aykırı (HL)",
      "spatial.hot.lisa.LH": "Düşük–Yüksek aykırı (LH)",
      "spatial.hot.lisa.ns": "Anlamlı değil",
      "spatial.hot.lisa.no_data": "Veri yok (analiz dışı)",
      "spatial.hot.lisa.island": "Komşusuz (ada)",
      "spatial.hot.scatter_title": "Moran saçılım grafiği · I = {I}",
      "spatial.hot.scatter_clip": "Okunabilirlik için eksenler ±{lim} ile sınırlı; {n} aykırı birim görünüm dışında (hesaba dahil).",
      "spatial.hot.scatter_x": "Standartlaştırılmış değer (z)",
      "spatial.hot.scatter_y": "Mekânsal gecikme (Wz)",
      "spatial.hot.top_hot": "En güçlü sıcak noktalar",
      "spatial.hot.top_cold": "En güçlü soğuk noktalar",
      "spatial.hot.col.unit": "Birim",
      "spatial.hot.col.value": "Değer",
      "spatial.hot.col.giz": "Gi* z",
      "spatial.hot.col.p": "p",
      "spatial.hot.method": "Komşu sayısı ortalaması {k}. Sözde p: {perm} koşullu permütasyon, tohum {seed}; çoklu karşılaştırma düzeltmesi yoktur, sonuç komşuluk tanımına duyarlıdır.",

      "spatial.gap.intro": "Her birimden en yakın kamusal parka mesafe; eşik üzerindeki 'park çölü' birimleri nüfusla ağırlıklandırılır.",
      "spatial.gap.mode": "Mesafe türü",
      "spatial.gap.mode_network": "Yol ağı (İBB yolları)",
      "spatial.gap.mode_euclid": "Kuş uçuşu (düz çizgi)",
      "spatial.gap.threshold": "Eşik (m)",
      "spatial.gap.k.pop": "Eşik dışındaki nüfus",
      "spatial.gap.k.pop_sub": "nüfusun {pct}",
      "spatial.gap.k.units": "Park çölü birimi",
      "spatial.gap.k.median": "Medyan mesafe",
      "spatial.gap.k.null": "Mesafe yok (Veri yok)",
      "spatial.gap.k.null_sub": "{n} birim · {pop} kişi",
      "spatial.gap.legend": "En yakın parka {mode} mesafe",
      "spatial.gap.legend_desert": "Eşik dışı (park çölü) — kalın çerçeve",
      "spatial.gap.curve_title": "Eşik dışında kalan nüfus payı · ağ ve kuş uçuşu",
      "spatial.gap.curve_note": "Ortak küme: {units} birim, {pop} kişi (iki mesafenin ve nüfusun bulunduğu birimler).",
      "spatial.gap.top": "En büyük boşluklar (nüfus × eşik aşımı)",
      "spatial.gap.col.unit": "Birim",
      "spatial.gap.col.pop": "Nüfus",
      "spatial.gap.col.dist": "Mesafe",
      "spatial.gap.col.excess": "Aşım",
      "spatial.gap.col.score": "kişi·km",
      "spatial.gap.none": "Bu eşikte park çölü birimi yok.",
      "spatial.gap.straight_warning": "Kuş uçuşu mesafe ağ engellerini (otoyol, dere, eğim) yok sayar; yalnız karşılaştırma içindir.",
      "spatial.gap.method": "Ağ: {nodes} düğüm, {edges} kenar; en büyük bileşen {share}. Parka {tol} m içindeki düğümler giriş kabul edilir ({parks}/{total} park bağlı). {snap} m'den uzak bağlantı veya {limit} m üstü ağ mesafesi null.",

      "spatial.band.intro": "Bir nokta seçin; ölçülmüş İBB yol ağı üzerindeki yürüme servis alanları (POST /api/v1/accessibility/service-area) iç içe bantlar olarak çizilir ve her bantta nüfus ile park alanı hesaplanır.",
      "spatial.band.profile": "Yaya profili",
      "spatial.band.intervals": "Bantlar (dk)",
      "spatial.band.pick": "Haritada nokta seç",
      "spatial.band.profile.adult": "Standart yetişkin",
      "spatial.band.profile.older_adult": "Yaşlı yaya",
      "spatial.band.profile.child": "Çocuk",
      "spatial.band.profile.stroller": "Bebek arabalı",
      "spatial.band.profile.wheelchair": "Tekerlekli sandalye",
      "spatial.band.col.band": "Bant",
      "spatial.band.col.area": "Halka alanı",
      "spatial.band.col.pop": "Halka nüfusu",
      "spatial.band.col.cum_pop": "Kümülatif nüfus",
      "spatial.band.col.park": "Halka park alanı",
      "spatial.band.col.cum_park": "Kümülatif park",
      "spatial.band.col.pp": "m²/kişi (kümülatif)",
      "spatial.band.col.parks": "Park (kümülatif)",
      "spatial.band.chart_title": "Bant başına kapsanan nüfus ve park alanı",
      "spatial.band.legend": "Yürüme servis alanı bantları",
      "spatial.band.band_label": "{a}–{b} dk",
      "spatial.band.snap": "Ağa bağlantı {m} m · {nodes} erişilen düğüm",
      "spatial.band.method": "Bantlar kümülatif servis alanlarının halka farkıdır (EPSG:5253). Nüfus 250 m dasimetrik gridden alan-ağırlıklı; park alanı kırpılmış gündelik arz poligonları."
    },
    en: {
      "spatial.title": "Spatial Analysis Toolbox",
      "spatial.subtitle": "Zonal summary, hot spots, park gaps, service bands",
      "spatial.tab.zonal": "Zonal summary",
      "spatial.tab.hot": "Hot spots",
      "spatial.tab.gap": "Park gaps",
      "spatial.tab.band": "Service bands",
      "spatial.tabs_label": "Analysis tools",
      "spatial.run": "Run",
      "spatial.clear": "Clear from map",
      "spatial.no_data": "No data",
      "spatial.timing": "{ms} ms",
      "spatial.cancelled": "Drawing cancelled.",
      "spatial.warming": "Preparing layers (H3 and the road network are built on first use)…",
      "spatial.unit.m2": "m²",
      "spatial.unit.km2": "km²",
      "spatial.unit.m": "m",
      "spatial.unit.person": "people",
      "spatial.unit.m2pp": "m²/person",
      "spatial.unit.count": "count",
      "spatial.unit.min": "min",
      "spatial.unit.share": "share",
      "spatial.unit.index": "index (FUR = 100)",
      "spatial.unit.s": "seconds",
      "spatial.unit.ratio01": "0–1",

      "spatial.zonal.intro": "Draw a polygon or pick a point + radius; population, park supply, buildings, candidates and access indicators are area-weighted in EPSG:5253.",
      "spatial.zonal.mode": "Zone definition",
      "spatial.zonal.mode_polygon": "Draw polygon",
      "spatial.zonal.mode_buffer": "Point + buffer",
      "spatial.zonal.mode_select": "Selected neighbourhood/feature",
      "spatial.zonal.radius": "Radius (m)",
      "spatial.zonal.draw": "Define on map",
      "spatial.zonal.no_selection": "Select a polygon feature on the map (e.g. a neighbourhood), then try again.",
      "spatial.zonal.k.area": "Area",
      "spatial.zonal.k.pop": "Population (250 m grid)",
      "spatial.zonal.k.pop_mah": "Population (neighbourhood check)",
      "spatial.zonal.pop_partial": "partial: no population data in {n} neighbourhoods",
      "spatial.zonal.k.park_area": "Public park/green area",
      "spatial.zonal.k.park_pp": "Park area per person",
      "spatial.zonal.k.park_count": "Parks",
      "spatial.zonal.k.bld_count": "Buildings",
      "spatial.zonal.k.bld_cov": "Building footprint",
      "spatial.zonal.k.create": "Create candidates",
      "spatial.zonal.k.upgrade": "Upgrade candidates",
      "spatial.zonal.cov_sub": "coverage {pct}",
      "spatial.zonal.chart_title": "Zone value / FUR population-weighted mean",
      "spatial.zonal.chart_note": "100 = FUR mean. For access indicators (m²/person) higher is better; for need indicators (insufficiency, vulnerability, elderly share) higher means more need.",
      "spatial.zonal.zone": "Zone",
      "spatial.zonal.fur": "FUR",
      "spatial.zonal.mah_title": "Neighbourhoods intersecting the zone (by apportioned population)",
      "spatial.zonal.col.mahalle": "Neighbourhood",
      "spatial.zonal.col.share": "Area share",
      "spatial.zonal.col.pop": "Apportioned population",
      "spatial.zonal.method": "Method: 250 m dasymetric population cells are apportioned by their area share inside the zone (uniform density within a cell). Park area is the clipped public open-space inventory (everyday supply); buildings = IBB buildings whose centroid falls inside the zone.",
      "spatial.m.park_pp": "Park area per person",
      "spatial.m.g400": "400 m network 2SFCA",
      "spatial.m.g800": "800 m network 2SFCA",
      "spatial.m.g1200": "1200 m network 2SFCA",
      "spatial.m.gauss": "Gaussian network 2SFCA (neighbourhood)",
      "spatial.m.insuff": "Emergency insufficiency rate",
      "spatial.m.vuln": "Vulnerability index",
      "spatial.m.elderly": "Population share 65+",
      "spatial.m.capacity": "Emergency open-space capacity pressure",

      "spatial.hot.intro": "Finds statistically significant clustering in the chosen metric: Getis-Ord Gi* (hot/cold spots) and Local Moran's I (LISA).",
      "spatial.hot.scale": "Scale",
      "spatial.scale.mahalle": "Neighbourhood (391)",
      "spatial.scale.h3": "H3 r9 cell",
      "spatial.hot.metric": "Metric",
      "spatial.hot.weights": "Neighbours",
      "spatial.hot.w_queen": "Queen contiguity",
      "spatial.hot.w_knn": "k nearest neighbours",
      "spatial.hot.k": "k",
      "spatial.hot.perm": "Permutations",
      "spatial.hot.seed": "Seed",
      "spatial.hot.view": "Map",
      "spatial.hot.view_gi": "Gi* hot/cold spots",
      "spatial.hot.view_lisa": "LISA clusters",
      "spatial.hot.k.moran": "Global Moran's I",
      "spatial.hot.k.p": "Pseudo p (permutation)",
      "spatial.hot.k.z": "z (permutation)",
      "spatial.hot.k.n": "Valid units",
      "spatial.hot.k.n_sub": "{nulls} null excluded · {islands} islands",
      "spatial.hot.k.hot": "Hot spots (≥90%)",
      "spatial.hot.k.cold": "Cold spots (≥90%)",
      "spatial.hot.legend_gi": "Gi* · confidence (conditional permutation)",
      "spatial.hot.legend_lisa": "LISA clusters · α = 0.05",
      "spatial.hot.gi.3": "Hot spot · 99%",
      "spatial.hot.gi.2": "Hot spot · 95%",
      "spatial.hot.gi.1": "Hot spot · 90%",
      "spatial.hot.gi.0": "Not significant",
      "spatial.hot.gi.-1": "Cold spot · 90%",
      "spatial.hot.gi.-2": "Cold spot · 95%",
      "spatial.hot.gi.-3": "Cold spot · 99%",
      "spatial.hot.lisa.HH": "High–High (HH)",
      "spatial.hot.lisa.LL": "Low–Low (LL)",
      "spatial.hot.lisa.HL": "High–Low outlier (HL)",
      "spatial.hot.lisa.LH": "Low–High outlier (LH)",
      "spatial.hot.lisa.ns": "Not significant",
      "spatial.hot.lisa.no_data": "No data (not analysed)",
      "spatial.hot.lisa.island": "No neighbours (island)",
      "spatial.hot.scatter_title": "Moran scatterplot · I = {I}",
      "spatial.hot.scatter_clip": "Axes are limited to ±{lim} for readability; {n} outlying units fall outside the view (still included in the statistics).",
      "spatial.hot.scatter_x": "Standardised value (z)",
      "spatial.hot.scatter_y": "Spatial lag (Wz)",
      "spatial.hot.top_hot": "Strongest hot spots",
      "spatial.hot.top_cold": "Strongest cold spots",
      "spatial.hot.col.unit": "Unit",
      "spatial.hot.col.value": "Value",
      "spatial.hot.col.giz": "Gi* z",
      "spatial.hot.col.p": "p",
      "spatial.hot.method": "Mean neighbours {k}. Pseudo p: {perm} conditional permutations, seed {seed}; no multiple-comparison correction, and results depend on the neighbour definition.",

      "spatial.gap.intro": "Distance from each unit to the nearest public park; 'park desert' units beyond the threshold are weighted by population.",
      "spatial.gap.mode": "Distance type",
      "spatial.gap.mode_network": "Road network (IBB roads)",
      "spatial.gap.mode_euclid": "Straight line (as the crow flies)",
      "spatial.gap.threshold": "Threshold (m)",
      "spatial.gap.k.pop": "Population beyond threshold",
      "spatial.gap.k.pop_sub": "{pct} of population",
      "spatial.gap.k.units": "Park-desert units",
      "spatial.gap.k.median": "Median distance",
      "spatial.gap.k.null": "No distance (no data)",
      "spatial.gap.k.null_sub": "{n} units · {pop} people",
      "spatial.gap.legend": "{mode} distance to nearest park",
      "spatial.gap.legend_desert": "Beyond threshold (park desert) — bold outline",
      "spatial.gap.curve_title": "Population share beyond threshold · network vs straight line",
      "spatial.gap.curve_note": "Common set: {units} units, {pop} people (units with both distances and population).",
      "spatial.gap.top": "Largest gaps (population × excess distance)",
      "spatial.gap.col.unit": "Unit",
      "spatial.gap.col.pop": "Population",
      "spatial.gap.col.dist": "Distance",
      "spatial.gap.col.excess": "Excess",
      "spatial.gap.col.score": "person·km",
      "spatial.gap.none": "No park-desert units at this threshold.",
      "spatial.gap.straight_warning": "Straight-line distance ignores network barriers (motorways, streams, slope); for comparison only.",
      "spatial.gap.method": "Network: {nodes} nodes, {edges} edges; largest component {share}. Nodes within {tol} m of a park count as entrances ({parks}/{total} parks connected). Connections beyond {snap} m or network distances above {limit} m are null.",

      "spatial.band.intro": "Pick a point; walking service areas over the measured IBB road network (POST /api/v1/accessibility/service-area) are drawn as nested bands, with population and park area per band.",
      "spatial.band.profile": "Pedestrian profile",
      "spatial.band.intervals": "Bands (min)",
      "spatial.band.pick": "Pick a point on the map",
      "spatial.band.profile.adult": "Standard adult",
      "spatial.band.profile.older_adult": "Older pedestrian",
      "spatial.band.profile.child": "Child",
      "spatial.band.profile.stroller": "With stroller",
      "spatial.band.profile.wheelchair": "Wheelchair",
      "spatial.band.col.band": "Band",
      "spatial.band.col.area": "Ring area",
      "spatial.band.col.pop": "Ring population",
      "spatial.band.col.cum_pop": "Cumulative population",
      "spatial.band.col.park": "Ring park area",
      "spatial.band.col.cum_park": "Cumulative park",
      "spatial.band.col.pp": "m²/person (cumulative)",
      "spatial.band.col.parks": "Parks (cumulative)",
      "spatial.band.chart_title": "Population and park area covered per band",
      "spatial.band.legend": "Walking service-area bands",
      "spatial.band.band_label": "{a}–{b} min",
      "spatial.band.snap": "Network connection {m} m · {nodes} reachable nodes",
      "spatial.band.method": "Bands are ring differences of the cumulative service areas (EPSG:5253). Population is area-weighted from the 250 m dasymetric grid; park area is clipped everyday-supply polygons."
    }
  });

  /* metric labels for the hot-spot selector (server keys → string keys) */
  const METRIC_LABELS = {
    tr: { nufus: "Nüfus", nufus_yogunlugu: "Nüfus yoğunluğu", yasli_orani: "65+ nüfus oranı", bagimlilik_orani: "Yaş bağımlılığı oranı", bina_yogunlugu: "Bina yoğunluğu", ortalama_yol_egimi: "Ortalama yol eğimi", ag_2sfca: "Gaussian ağ 2SFCA", acil_yetersizlik: "Acil durum yetersizlik oranı", kirilganlik: "Kırılganlık endeksi", kirilgan_karsilanmayan: "Kırılgan karşılanmayan nüfus", kapasite_baskisi: "Acil açık alan kapasite baskısı", ortalama_erisim_suresi: "Ortalama acil erişim süresi", ag_2sfca_400: "400 m ağ 2SFCA", ag_2sfca_800: "800 m ağ 2SFCA", ag_2sfca_1200: "1200 m ağ 2SFCA", park_sayisi_800: "800 m içinde erişilen park", park_alani_800: "800 m içinde erişilen park alanı", aga_baglanti: "Yaya ağına bağlantı mesafesi" },
    en: { nufus: "Population", nufus_yogunlugu: "Population density", yasli_orani: "Population share 65+", bagimlilik_orani: "Age dependency share", bina_yogunlugu: "Building density", ortalama_yol_egimi: "Mean road slope", ag_2sfca: "Gaussian network 2SFCA", acil_yetersizlik: "Emergency insufficiency rate", kirilganlik: "Vulnerability index", kirilgan_karsilanmayan: "Vulnerable unserved population", kapasite_baskisi: "Emergency open-space capacity pressure", ortalama_erisim_suresi: "Mean emergency access time", ag_2sfca_400: "400 m network 2SFCA", ag_2sfca_800: "800 m network 2SFCA", ag_2sfca_1200: "1200 m network 2SFCA", park_sayisi_800: "Parks reachable within 800 m", park_alani_800: "Park area reachable within 800 m", aga_baglanti: "Distance to pedestrian network" }
  };
  const UNIT_EN = { "kişi": "people", "kişi/km²": "people/km²", "oran": "share", "bina/km²": "buildings/km²", "%": "%", "m²/kişi": "m²/person", "0–1": "0–1", "saniye": "seconds", "adet": "count", "m²": "m²", "m": "m" };
  const unitText = u => (X.lang() === "en" ? (UNIT_EN[u] || u) : u);
  const metricLabel = m => (METRIC_LABELS[X.lang()] || METRIC_LABELS.tr)[m.key] || m.label_tr;

  /* palettes */
  const GI_COLORS = { "3": "#b2182b", "2": "#ef8a62", "1": "#fddbc7", "0": "#d9d4cc", "-1": "#d1e5f0", "-2": "#67a9cf", "-3": "#2166ac" };
  const LISA_COLORS = { HH: "#c7354a", LL: "#2c6fb2", HL: "#f0a38f", LH: "#93bfe3", ns: "#d9d4cc", island: "#9a9187", no_data: "#bdb6ab" };
  const NODATA_COLOR = "#bdb6ab";
  const GAP_COLORS = ["#e8f4f1", "#b5ddd5", "#fdd0a2", "#f16913", "#8c2d04"];
  const BAND_COLORS = ["#156b62", "#2f9a8c", "#6fbfb2", "#b5ddd5", "#e8f4f1", "#f2f2f2"];

  const state = {
    tab: "zonal", catalog: null, panel: null, lastSelect: null,
    zonal: { mode: "polygon", radius: 500, result: null },
    hot: { scale: "mahalle", metric: "ag_2sfca", weights: "queen", k: 8, perm: 199, seed: 42, view: "gi", result: null },
    gap: { scale: "mahalle", mode: "network", threshold: 500, result: null },
    band: { profile: "adult", intervals: "5,10,15", result: null, service: null }
  };

  /* ---------- formatting ---------- */
  const num = v => (v === null || v === undefined || !Number.isFinite(+v) ? null : +v);
  const ND = () => `<span class="ext-sp-nd">${esc(t("spatial.no_data"))}</span>`;
  const fmt = (v, d = 0) => { const n = num(v); return n === null ? null : n.toLocaleString(X.lang() === "en" ? "en-GB" : "tr-TR", { maximumFractionDigits: d, minimumFractionDigits: 0 }); };
  const fmtH = (v, d = 0, unit = "") => { const s = fmt(v, d); return s === null ? ND() : `${esc(s)}${unit ? `<small> ${esc(unit)}</small>` : ""}`; };
  const pct = v => { const n = num(v); if (n === null) return t("spatial.no_data"); const s = (n * 100).toLocaleString(X.lang() === "en" ? "en-GB" : "tr-TR", { maximumFractionDigits: 1 }); return X.lang() === "en" ? `${s}%` : `%${s}`; };
  const sigDigits = v => { const n = num(v); if (n === null) return 0; const a = Math.abs(n); return a >= 100 ? 0 : a >= 10 ? 1 : a >= 1 ? 2 : 3; };
  const kpi = (label, valueHtml, sub) => `<div class="ext-kpi"><b>${valueHtml}</b><span>${esc(label)}</span>${sub ? `<em class="ext-sp-sub">${esc(sub)}</em>` : ""}</div>`;
  const areaHtml = m2 => { const n = num(m2); if (n === null) return ND(); return n >= 1e5 ? fmtH(n / 1e4, 1, "ha") : fmtH(n, 0, t("spatial.unit.m2")); };

  /* ---------- map helpers ---------- */
  function map() { return X.getMap(); }
  function setVisible(prefix, on) {
    const m = map(); if (!m) return;
    (m.getStyle().layers || []).filter(l => l.id.startsWith(prefix)).forEach(l => m.setLayoutProperty(l.id, "visibility", on ? "visible" : "none"));
  }
  function showOnly(tab) {
    ["zonal", "hot", "gap", "band"].forEach(k => setVisible(`${PFX}${k}`, k === tab));
  }
  /** fitBounds that keeps the feature visible beside (or above) the floating panel. */
  function fit(fc, pad = 40) {
    const m = map(); if (!m || !fc) return;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    const walk = c => { if (typeof c[0] === "number") { minX = Math.min(minX, c[0]); maxX = Math.max(maxX, c[0]); minY = Math.min(minY, c[1]); maxY = Math.max(maxY, c[1]); } else c.forEach(walk); };
    (fc.features || [fc]).forEach(f => f && f.geometry && walk(f.geometry.coordinates));
    if (!Number.isFinite(minX)) return;
    const cr = m.getCanvas().getBoundingClientRect();
    const padding = { top: pad, bottom: pad, left: pad, right: pad };
    const el = state.panel && !state.panel.el.hidden ? state.panel.el : null;
    if (el) {
      const r = el.getBoundingClientRect();
      const freeRight = cr.right - r.right, freeLeft = r.left - cr.left, freeTop = r.top - cr.top;
      if (Math.max(freeLeft, freeRight) >= 220) {
        if (freeLeft >= freeRight) padding.right = Math.min(cr.width - 160, cr.right - r.left + pad);
        else padding.left = Math.min(cr.width - 160, r.right - cr.left + pad);
      } else if (freeTop >= 160) {
        padding.bottom = Math.min(cr.height - 120, cr.bottom - r.top + 12);
        padding.top = 16;
      }
    }
    m.fitBounds([[minX, minY], [maxX, maxY]], { padding, maxZoom: 16, duration: 600 });
  }
  function clearTool(tab) { X.removeByPrefix(`${PFX}${tab}`); if (tab === "zonal" || tab === "band") X.clearDraw(); }

  /* ---------- panel skeleton ---------- */
  function build() {
    const panel = X.panel("spatial", { titleKey: "spatial.title", wide: false, icon: "◎" });
    panel.el.classList.add("ext-sp");
    state.panel = panel;
    render();
    X.on("lang", () => { render(); rerenderResults(); });
    X.on("theme", () => { rerenderResults(); });
    X.on("select", d => { state.lastSelect = d; });
    X.on("panel-close", id => { if (id === "spatial") { ["zonal", "hot", "gap", "band"].forEach(k => setVisible(`${PFX}${k}`, false)); X.clearDraw(); } });
    return panel;
  }

  function render() {
    const p = state.panel; if (!p) return;
    const tabs = ["zonal", "hot", "gap", "band"];
    p.body.innerHTML = `
      <div class="ext-tabs" role="tablist" aria-label="${esc(t("spatial.tabs_label"))}">
        ${tabs.map(k => `<button type="button" role="tab" id="extSpTab-${k}" aria-controls="extSpPane-${k}" aria-selected="${state.tab === k}" tabindex="${state.tab === k ? 0 : -1}" data-sp-tab="${k}">${esc(t(`spatial.tab.${k}`))}</button>`).join("")}
      </div>
      ${tabs.map(k => `<div class="ext-sp-pane" role="tabpanel" id="extSpPane-${k}" aria-labelledby="extSpTab-${k}" ${state.tab === k ? "" : "hidden"}></div>`).join("")}`;
    const list = p.body.querySelector(".ext-tabs");
    list.addEventListener("click", ev => { const b = ev.target.closest("[data-sp-tab]"); if (b) selectTab(b.dataset.spTab); });
    list.addEventListener("keydown", ev => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(ev.key)) return;
      const i = tabs.indexOf(state.tab);
      const next = ev.key === "Home" ? 0 : ev.key === "End" ? tabs.length - 1 : (i + (ev.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
      selectTab(tabs[next]); p.body.querySelector(`#extSpTab-${tabs[next]}`).focus(); ev.preventDefault();
    });
    renderZonalForm(); renderHotForm(); renderGapForm(); renderBandForm();
  }
  function pane(k) { return state.panel.body.querySelector(`#extSpPane-${k}`); }
  function selectTab(k) {
    state.tab = k;
    state.panel.body.querySelectorAll("[data-sp-tab]").forEach(b => { const on = b.dataset.spTab === k; b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; });
    state.panel.body.querySelectorAll(".ext-sp-pane").forEach(el => { el.hidden = el.id !== `extSpPane-${k}`; });
    showOnly(k);
    const res = state[k] && state[k].result;
    state.panel.setProvenance(res ? res.provenance : null);
    requestAnimationFrame(() => pane(k).querySelectorAll(".ext-chart").forEach(el => { const c = window.echarts && window.echarts.getInstanceByDom(el); if (c) c.resize(); }));
  }
  function rerenderResults() {
    if (state.zonal.result) renderZonalResult();
    if (state.hot.result) { renderHotResult(); paintHotLayer(); }
    if (state.gap.result) renderGapResult();
    if (state.band.result) renderBandResult();
  }
  const resultBox = k => pane(k).querySelector(".ext-sp-result");
  function errorBox(k, msg) { const el = resultBox(k); if (el) el.innerHTML = `<p class="ext-sp-error" role="alert">${esc(t("ext.error", { msg }))}</p>`; }
  async function busy(fn) {
    const p = state.panel; p.busy(true);
    try { return await fn(); } finally { p.busy(false); }
  }
  const actions = k => `<div class="ext-row ext-sp-actions"><button type="button" class="ext-btn" data-sp-act="csv">${esc(t("ext.download_csv"))}</button><button type="button" class="ext-btn" data-sp-act="geojson">${esc(t("ext.download_geojson"))}</button><button type="button" class="ext-btn" data-sp-act="clear">${esc(t("spatial.clear"))}</button></div>`;

  /* ================= 1. ZONAL ================= */
  function renderZonalForm() {
    const z = state.zonal, el = pane("zonal");
    el.innerHTML = `
      <p class="ext-note">${esc(t("spatial.zonal.intro"))}</p>
      <fieldset class="ext-sp-seg"><legend>${esc(t("spatial.zonal.mode"))}</legend>
        ${["polygon", "buffer", "select"].map(m => `<label><input type="radio" name="extSpZMode" value="${m}" ${z.mode === m ? "checked" : ""}> ${esc(t(`spatial.zonal.mode_${m}`))}</label>`).join("")}
      </fieldset>
      <div class="ext-row">
        <label class="ext-field" ${z.mode === "buffer" ? "" : "hidden"} data-sp-radius>${esc(t("spatial.zonal.radius"))}
          <input type="number" min="25" max="5000" step="25" value="${z.radius}" id="extSpRadius"></label>
        <button type="button" class="ext-btn primary" id="extSpZRun">${esc(z.mode === "select" ? t("spatial.run") : t("spatial.zonal.draw"))}</button>
      </div>
      <div class="ext-sp-result" aria-live="polite"></div>`;
    el.querySelectorAll('input[name="extSpZMode"]').forEach(r => r.addEventListener("change", () => { z.mode = r.value; renderZonalForm(); if (z.result) renderZonalResult(); }));
    el.querySelector("#extSpRadius").addEventListener("change", ev => { z.radius = Math.max(25, Math.min(5000, +ev.target.value || 500)); });
    el.querySelector("#extSpZRun").addEventListener("click", runZonal);
    if (z.result) renderZonalResult();
  }
  async function runZonal() {
    const z = state.zonal;
    let geometry;
    try {
      if (z.mode === "select") {
        const g = state.lastSelect && state.lastSelect.geometry;
        if (!g || !/Polygon/.test(g.type)) { X.toast(t("spatial.zonal.no_selection")); return; }
        geometry = g;
      } else {
        const f = await X.draw(z.mode === "buffer" ? "point" : "polygon");
        geometry = f.geometry;
      }
    } catch (e) { if (e && e.message === "cancelled") X.toast(t("spatial.cancelled")); else X.toast(t("ext.error", { msg: e.message })); return; }
    await busy(async () => {
      try {
        const res = await X.api(`${API}/zonal`, { method: "POST", body: { geometry, radius_m: z.mode === "buffer" ? z.radius : null } });
        z.result = res;
        X.clearDraw();
        paintZone();
        renderZonalResult();
        state.panel.setProvenance(res.provenance);
      } catch (e) { X.clearDraw(); errorBox("zonal", e.message); }
    });
  }
  function paintZone() {
    const res = state.zonal.result; if (!res) return;
    X.whenMap(() => {
      X.setGeoJSON(`${PFX}zonal-src`, { type: "FeatureCollection", features: [res.zone] });
      X.addLayerOnce({ id: `${PFX}zonal-fill`, type: "fill", source: `${PFX}zonal-src`, paint: { "fill-color": "#1f9b8e", "fill-opacity": 0.14 } });
      X.addLayerOnce({ id: `${PFX}zonal-line`, type: "line", source: `${PFX}zonal-src`, paint: { "line-color": "#14756a", "line-width": 2.2 } });
      fit({ type: "FeatureCollection", features: [res.zone] }, 50);
      showOnly("zonal");
    });
  }
  const ZONAL_METRICS = [
    ["park_m2_per_person", "spatial.m.park_pp", "m2pp", "access"],
    ["green_2sfca_400m_access_m2_per_person", "spatial.m.g400", "m2pp", "access"],
    ["green_2sfca_800m_access_m2_per_person", "spatial.m.g800", "m2pp", "access"],
    ["green_2sfca_1200m_access_m2_per_person", "spatial.m.g1200", "m2pp", "access"],
    ["gaussian_2sfca_m2_per_person", "spatial.m.gauss", "m2pp", "access"],
    ["insufficiency_rate", "spatial.m.insuff", "share", "need"],
    ["vulnerability_index", "spatial.m.vuln", "ratio01", "need"],
    ["elderly_65_plus_share", "spatial.m.elderly", "share", "need"]
  ];
  function zonalRows() {
    const s = state.zonal.result.summary;
    return ZONAL_METRICS.map(([key, label, unit, kind]) => {
      const zone = key === "park_m2_per_person" ? s.park_m2_per_person : s.metrics[key];
      const ref = s.reference[key];
      return { key, label: t(label), unit: t(`spatial.unit.${unit}`), kind, zone: num(zone), ref: num(ref), index: num(zone) !== null && num(ref) ? (num(zone) / num(ref)) * 100 : null };
    });
  }
  function renderZonalResult() {
    const res = state.zonal.result, box = resultBox("zonal"); if (!res || !box) return;
    const s = res.summary;
    const covPct = num(s.building_coverage) === null ? null : t("spatial.zonal.cov_sub", { pct: pct(s.building_coverage) });
    box.innerHTML = `
      <div class="ext-kpis">
        ${kpi(t("spatial.zonal.k.area"), fmtH(s.area_km2, 2, t("spatial.unit.km2")))}
        ${kpi(t("spatial.zonal.k.pop"), fmtH(s.population_grid, 0, t("spatial.unit.person")), `${t("spatial.zonal.k.pop_mah")}: ${fmt(s.population_mahalle, 0) ?? t("spatial.no_data")}${s.mahalle_pop_missing_count ? ` (${t("spatial.zonal.pop_partial", { n: s.mahalle_pop_missing_count })})` : ""}`)}
        ${kpi(t("spatial.zonal.k.park_area"), areaHtml(s.park_area_m2), num(s.park_share) === null ? "" : pct(s.park_share))}
        ${kpi(t("spatial.zonal.k.park_pp"), fmtH(s.park_m2_per_person, 1, t("spatial.unit.m2pp")))}
        ${kpi(t("spatial.zonal.k.park_count"), fmtH(s.park_count, 0))}
        ${kpi(t("spatial.zonal.k.bld_count"), fmtH(s.building_count, 0))}
        ${kpi(t("spatial.zonal.k.bld_cov"), areaHtml(s.building_footprint_m2), covPct)}
        ${kpi(t("spatial.zonal.k.create"), fmtH(s.candidates_create, 0))}
        ${kpi(t("spatial.zonal.k.upgrade"), fmtH(s.candidates_upgrade, 0))}
      </div>
      <h4 class="ext-sp-h">${esc(t("spatial.zonal.chart_title"))} <small>${esc(t("spatial.unit.index"))}</small></h4>
      <div class="ext-chart ext-sp-chart-md" id="extSpZChart" role="img" aria-label="${esc(t("spatial.zonal.chart_title"))}"></div>
      <p class="ext-note">${esc(t("spatial.zonal.chart_note"))}</p>
      ${s.mahalle && s.mahalle.length ? `<h4 class="ext-sp-h">${esc(t("spatial.zonal.mah_title"))}</h4>
      <div class="ext-table-wrap ext-sp-table-sm"><table class="ext-table"><thead><tr><th>${esc(t("spatial.zonal.col.mahalle"))}</th><th>${esc(t("spatial.zonal.col.share"))}</th><th>${esc(t("spatial.zonal.col.pop"))}</th></tr></thead><tbody>
      ${s.mahalle.slice(0, 12).map(r => `<tr><td>${esc(X.placeName(r.ilce, r.mahalle))}</td><td class="num">${esc(pct(r.area_share))}</td><td class="num">${fmtH(r.population_apportioned, 0)}</td></tr>`).join("")}
      </tbody></table></div>` : ""}
      <p class="ext-note">${esc(t("spatial.zonal.method"))} · ${esc(t("spatial.timing", { ms: fmt(res.timing_ms, 0) }))}</p>
      ${actions("zonal")}`;
    const rows = zonalRows();
    X.chart(box.querySelector("#extSpZChart"), th => ({
      grid: { left: 8, right: 34, top: 8, bottom: 22, containLabel: true },
      tooltip: { trigger: "item", formatter: p => { const r = rows[p.dataIndex]; return `<b>${esc(r.label)}</b><br>${esc(t("spatial.zonal.zone"))}: ${r.zone === null ? esc(t("spatial.no_data")) : esc(fmt(r.zone, sigDigits(r.zone)))} ${esc(r.unit)}<br>${esc(t("spatial.zonal.fur"))}: ${r.ref === null ? esc(t("spatial.no_data")) : esc(fmt(r.ref, sigDigits(r.ref)))} ${esc(r.unit)}`; } },
      xAxis: { type: "value", min: 0, axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { lineStyle: { color: th.grid } } },
      yAxis: { type: "category", inverse: true, data: rows.map(r => r.label), axisLabel: { color: th.text, fontSize: 11, width: 190, overflow: "truncate" }, axisTick: { show: false } },
      series: [{
        type: "bar", barMaxWidth: 14,
        data: rows.map(r => ({ value: r.index === null ? 0 : Math.round(r.index), itemStyle: { color: r.index === null ? "transparent" : r.kind === "access" ? "#1f9b8e" : "#cf9836", borderRadius: [0, 4, 4, 0] } })),
        label: { show: true, position: "right", color: th.muted, fontSize: 10, formatter: p => rows[p.dataIndex].index === null ? t("spatial.no_data") : String(p.value) },
        markLine: { symbol: "none", silent: true, data: [{ xAxis: 100 }], lineStyle: { color: th.muted, type: "dashed" }, label: { show: false } }
      }]
    }));
    bindActions("zonal", zonalCSV, zonalGeoJSON);
  }
  function zonalCSV() {
    const s = state.zonal.result.summary;
    const base = [
      ["area_km2", s.area_km2, "km2"], ["population_grid", s.population_grid, "persons"], ["population_mahalle", s.population_mahalle, "persons"],
      ["park_area_m2", s.park_area_m2, "m2"], ["park_count", s.park_count, "count"], ["park_m2_per_person", s.park_m2_per_person, "m2/person"],
      ["building_count", s.building_count, "count"], ["building_footprint_m2", s.building_footprint_m2, "m2"], ["building_coverage", s.building_coverage, "share"],
      ["candidates_create", s.candidates_create, "count"], ["candidates_upgrade", s.candidates_upgrade, "count"]
    ].map(([k, v, u]) => ({ indicator: k, zone: v, fur_reference: "", unit: u }));
    const metrics = zonalRows().map(r => ({ indicator: r.key, zone: r.zone, fur_reference: r.ref, unit: r.unit }));
    return X.toCSV([...base, ...metrics], ["indicator", "zone", "fur_reference", "unit"]);
  }
  function zonalGeoJSON() {
    const r = state.zonal.result, s = r.summary;
    const props = { mode: r.mode, radius_m: r.radius_m, ...Object.fromEntries(Object.entries(s).filter(([k, v]) => typeof v !== "object" || v === null)), ...Object.fromEntries(Object.entries(s.metrics).map(([k, v]) => [`zone_${k}`, v])), provenance_status: r.provenance.status };
    return { type: "FeatureCollection", features: [{ ...r.zone, properties: props }] };
  }

  /* ================= 2. HOT SPOT ================= */
  function renderHotForm() {
    const h = state.hot, el = pane("hot");
    const metrics = (state.catalog && state.catalog.metrics[h.scale]) || [];
    if (metrics.length && !metrics.some(m => m.key === h.metric)) h.metric = metrics[0].key;
    el.innerHTML = `
      <p class="ext-note">${esc(t("spatial.hot.intro"))}</p>
      <div class="ext-sp-form">
        <label class="ext-field">${esc(t("spatial.hot.scale"))}<select id="extSpHScale">${["mahalle", "h3"].map(s => `<option value="${s}" ${h.scale === s ? "selected" : ""}>${esc(t(`spatial.scale.${s}`))}</option>`).join("")}</select></label>
        <label class="ext-field ext-sp-grow">${esc(t("spatial.hot.metric"))}<select id="extSpHMetric">${metrics.map(m => `<option value="${esc(m.key)}" ${h.metric === m.key ? "selected" : ""}>${esc(metricLabel(m))} (${esc(unitText(m.unit))})</option>`).join("")}</select></label>
        <label class="ext-field">${esc(t("spatial.hot.weights"))}<select id="extSpHW"><option value="queen" ${h.weights === "queen" ? "selected" : ""}>${esc(t("spatial.hot.w_queen"))}</option><option value="knn" ${h.weights === "knn" ? "selected" : ""}>${esc(t("spatial.hot.w_knn"))}</option></select></label>
        <label class="ext-field ext-sp-narrow" ${h.weights === "knn" ? "" : "hidden"}>${esc(t("spatial.hot.k"))}<input type="number" id="extSpHK" min="2" max="24" value="${h.k}"></label>
        <label class="ext-field">${esc(t("spatial.hot.perm"))}<select id="extSpHPerm">${[99, 199, 499].map(n => `<option ${h.perm === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        <label class="ext-field ext-sp-narrow">${esc(t("spatial.hot.seed"))}<input type="number" id="extSpHSeed" min="0" value="${h.seed}"></label>
        <button type="button" class="ext-btn primary" id="extSpHRun">${esc(t("spatial.run"))}</button>
      </div>
      <div class="ext-sp-result" aria-live="polite"></div>`;
    const $ = s => el.querySelector(s);
    $("#extSpHScale").addEventListener("change", ev => { h.scale = ev.target.value; renderHotForm(); });
    $("#extSpHMetric").addEventListener("change", ev => { h.metric = ev.target.value; });
    $("#extSpHW").addEventListener("change", ev => { h.weights = ev.target.value; renderHotForm(); });
    $("#extSpHK").addEventListener("change", ev => { h.k = Math.max(2, Math.min(24, +ev.target.value || 8)); });
    $("#extSpHPerm").addEventListener("change", ev => { h.perm = +ev.target.value; });
    $("#extSpHSeed").addEventListener("change", ev => { h.seed = Math.max(0, Math.floor(+ev.target.value || 0)); });
    $("#extSpHRun").addEventListener("click", runHot);
    if (h.result) renderHotResult();
  }
  async function runHot() {
    const h = state.hot;
    await busy(async () => {
      try {
        const q = new URLSearchParams({ scale: h.scale, metric: h.metric, weights: h.weights, k: h.k, permutations: h.perm, seed: h.seed });
        const res = await X.api(`${API}/hotspot?${q}`);
        h.result = res;
        renderHotResult(); paintHotLayer(true);
        state.panel.setProvenance(res.provenance);
      } catch (e) { errorBox("hot", e.message); }
    });
  }
  function paintHotLayer(doFit) {
    const res = state.hot.result; if (!res) return;
    X.whenMap(() => {
      X.setGeoJSON(`${PFX}hot-src`, res);
      const color = state.hot.view === "gi"
        ? ["match", ["to-string", ["get", "gi_class"]], ...Object.entries(GI_COLORS).flat(), NODATA_COLOR]
        : ["match", ["get", "lisa"], ...Object.entries(LISA_COLORS).flat(), NODATA_COLOR];
      X.addLayerOnce({ id: `${PFX}hot-fill`, type: "fill", source: `${PFX}hot-src`, paint: { "fill-color": color, "fill-opacity": 0.78 } });
      X.addLayerOnce({ id: `${PFX}hot-line`, type: "line", source: `${PFX}hot-src`, paint: { "line-color": X.isDark() ? "rgba(20,18,16,0.55)" : "rgba(255,255,255,0.7)", "line-width": res.properties.scale === "h3" ? 0.25 : 0.6 } });
      const m = map();
      m.setPaintProperty(`${PFX}hot-fill`, "fill-color", color);
      m.setPaintProperty(`${PFX}hot-line`, "line-color", X.isDark() ? "rgba(20,18,16,0.55)" : "rgba(255,255,255,0.7)");
      m.setPaintProperty(`${PFX}hot-line`, "line-width", res.properties.scale === "h3" ? 0.25 : 0.6);
      if (doFit) fit(res, 30);
      showOnly("hot");
    });
  }
  function renderHotResult() {
    const h = state.hot, res = h.result, box = resultBox("hot"); if (!res || !box) return;
    const pr = res.properties, g = pr.global_moran || {};
    const hot = (pr.gi_counts["1"] || 0) + (pr.gi_counts["2"] || 0) + (pr.gi_counts["3"] || 0);
    const cold = (pr.gi_counts["-1"] || 0) + (pr.gi_counts["-2"] || 0) + (pr.gi_counts["-3"] || 0);
    const legend = h.view === "gi"
      ? ["3", "2", "1", "0", "-1", "-2", "-3"].map(k => `<li><i style="background:${GI_COLORS[k]}"></i>${esc(t(`spatial.hot.gi.${k}`))} <b>${esc(fmt(pr.gi_counts[k] || 0))}</b></li>`).join("")
      : ["HH", "LL", "HL", "LH", "ns", "island", "no_data"].filter(k => k !== "no_data" || pr.lisa_counts[k]).map(k => `<li><i style="background:${LISA_COLORS[k]}"></i>${esc(t(`spatial.hot.lisa.${k}`))} <b>${esc(fmt(pr.lisa_counts[k] || 0))}</b></li>`).join("");
    const metric = ((state.catalog && state.catalog.metrics[pr.scale]) || []).find(m => m.key === pr.metric) || { key: pr.metric, label_tr: pr.label_tr, unit: pr.unit };
    const feats = res.features.map(f => f.properties).filter(p => p.gi_z !== null);
    const topHot = feats.filter(p => p.gi_class > 0).sort((a, b) => b.gi_z - a.gi_z).slice(0, 5);
    const topCold = feats.filter(p => p.gi_class < 0).sort((a, b) => a.gi_z - b.gi_z).slice(0, 5);
    // Moran scatter: axis range from the 99th percentile so a few extreme z-scores do not flatten the cloud.
    const pts = res.scatter || [];
    let sxx = 0, sxy = 0; pts.forEach(p => { sxx += p[0] * p[0]; sxy += p[0] * p[1]; });
    const slope = sxx > 0 ? sxy / sxx : 0;
    const mags = pts.map(p => Math.max(Math.abs(p[0]), Math.abs(p[1]))).sort((a, b) => a - b);
    const lim = Math.max(2, Math.ceil(mags.length ? mags[Math.min(mags.length - 1, Math.floor(mags.length * 0.99))] : 1));
    const clipped = mags.filter(v => v > lim).length;
    const table = (rows, title) => `<div><h4 class="ext-sp-h">${esc(title)}</h4>${rows.length ? `<div class="ext-table-wrap ext-sp-table-sm"><table class="ext-table"><thead><tr><th>${esc(t("spatial.hot.col.unit"))}</th><th>${esc(t("spatial.hot.col.value"))}</th><th>${esc(t("spatial.hot.col.giz"))}</th><th>${esc(t("spatial.hot.col.p"))}</th></tr></thead><tbody>${rows.map(r => `<tr data-sp-unit="${esc(r.unit_id)}" tabindex="0"><td>${esc(r.label)}</td><td class="num">${fmtH(r.value, sigDigits(r.value))}</td><td class="num">${esc(fmt(r.gi_z, 2))}</td><td class="num">${esc(fmt(r.gi_p, 3))}</td></tr>`).join("")}</tbody></table></div>` : `<p class="ext-note">${ND()}</p>`}</div>`;
    box.innerHTML = `
      <div class="ext-kpis">
        ${kpi(t("spatial.hot.k.moran"), g.I === null || g.I === undefined ? ND() : esc(fmt(g.I, 3)), `E[I] = ${fmt(g.expected_I, 4) ?? "—"}`)}
        ${kpi(t("spatial.hot.k.p"), g.p_sim == null ? ND() : esc(fmt(g.p_sim, 3)), `${pr.permutations} · seed ${pr.seed}`)}
        ${kpi(t("spatial.hot.k.z"), g.z_sim == null ? ND() : esc(fmt(g.z_sim, 2)))}
        ${kpi(t("spatial.hot.k.n"), esc(fmt(pr.n_valid)), t("spatial.hot.k.n_sub", { nulls: fmt(pr.n_null), islands: fmt(pr.islands) }))}
        ${kpi(t("spatial.hot.k.hot"), esc(fmt(hot)))}
        ${kpi(t("spatial.hot.k.cold"), esc(fmt(cold)))}
      </div>
      <div class="ext-row ext-sp-viewrow" role="group" aria-label="${esc(t("spatial.hot.view"))}">
        <span class="ext-sp-label">${esc(t("spatial.hot.view"))}</span>
        <button type="button" class="ext-btn" aria-pressed="${h.view === "gi"}" data-sp-view="gi">${esc(t("spatial.hot.view_gi"))}</button>
        <button type="button" class="ext-btn" aria-pressed="${h.view === "lisa"}" data-sp-view="lisa">${esc(t("spatial.hot.view_lisa"))}</button>
      </div>
      <div class="ext-sp-split">
        <div class="ext-sp-legendbox">
          <h4 class="ext-sp-h">${esc(h.view === "gi" ? t("spatial.hot.legend_gi") : t("spatial.hot.legend_lisa"))}</h4>
          <p class="ext-sp-metric">${esc(metricLabel(metric))} <small>(${esc(unitText(metric.unit))})</small></p>
          <ul class="ext-legend ext-sp-legend">${legend}</ul>
        </div>
        <div class="ext-sp-scatterbox">
          <h4 class="ext-sp-h">${esc(t("spatial.hot.scatter_title", { I: fmt(g.I, 3) ?? t("spatial.no_data") }))}</h4>
          <div class="ext-chart ext-sp-chart-md" id="extSpHScatter" role="img" aria-label="${esc(t("spatial.hot.scatter_title", { I: fmt(g.I, 3) ?? "" }))}"></div>
          ${clipped ? `<p class="ext-note">${esc(t("spatial.hot.scatter_clip", { lim, n: fmt(clipped) }))}</p>` : ""}
        </div>
      </div>
      <div class="ext-sp-two">${table(topHot, t("spatial.hot.top_hot"))}${table(topCold, t("spatial.hot.top_cold"))}</div>
      <p class="ext-note">${esc(t("spatial.hot.method", { k: fmt(pr.mean_neighbors, 1), perm: pr.permutations, seed: pr.seed }))} · ${esc(t("spatial.timing", { ms: fmt(res.timing_ms, 0) }))}</p>
      ${actions("hot")}`;
    box.querySelectorAll("[data-sp-view]").forEach(b => b.addEventListener("click", () => { h.view = b.dataset.spView; renderHotResult(); paintHotLayer(false); }));
    box.querySelectorAll("[data-sp-unit]").forEach(tr => { const go = () => flyToUnit(res, tr.dataset.spUnit); tr.addEventListener("click", go); tr.addEventListener("keydown", e => { if (e.key === "Enter") go(); }); });
    const groups = ["HH", "LL", "HL", "LH", "ns", "island"];
    X.chart(box.querySelector("#extSpHScatter"), th => ({
      grid: { left: 8, right: 12, top: 10, bottom: 8, containLabel: true },
      tooltip: { trigger: "item", formatter: p => p.seriesType === "scatter" ? `<b>${esc(p.data[3])}</b><br>z ${esc(fmt(p.data[0], 2))} · Wz ${esc(fmt(p.data[1], 2))}<br>${esc(t(`spatial.hot.lisa.${p.data[2]}`))}` : "" },
      xAxis: { type: "value", name: t("spatial.hot.scatter_x"), nameLocation: "middle", nameGap: 22, nameTextStyle: { color: th.muted, fontSize: 10 }, min: -lim, max: lim, axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { lineStyle: { color: th.grid } } },
      yAxis: { type: "value", name: t("spatial.hot.scatter_y"), nameLocation: "middle", nameGap: 26, nameTextStyle: { color: th.muted, fontSize: 10 }, min: -lim, max: lim, axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { lineStyle: { color: th.grid } } },
      series: [
        ...groups.map(gk => ({ name: t(`spatial.hot.lisa.${gk}`), type: "scatter", symbolSize: pts.length > 2000 ? 3 : 5, large: pts.length > 2000, itemStyle: { color: LISA_COLORS[gk], opacity: gk === "ns" ? 0.55 : 0.9 }, data: pts.filter(p => p[2] === gk) })),
        { type: "line", silent: true, symbol: "none", data: [[-lim, -lim * slope], [lim, lim * slope]], lineStyle: { color: th.text, width: 1.4 }, z: 5 },
        { type: "line", silent: true, symbol: "none", data: [[-lim, 0], [lim, 0]], lineStyle: { color: th.muted, width: 0.8, type: "dashed" } },
        { type: "line", silent: true, symbol: "none", data: [[0, -lim], [0, lim]], lineStyle: { color: th.muted, width: 0.8, type: "dashed" } }
      ]
    }));
    bindActions("hot", () => X.toCSV(res.features.map(f => f.properties), ["unit_id", "label", "value", "z", "lag", "lisa_I", "lisa_p", "lisa", "gi_z", "gi_p", "gi_class", "neighbors"]), () => res);
  }
  function flyToUnit(fc, id) {
    const f = fc.features.find(x => String(x.properties.unit_id) === String(id));
    if (f) fit({ type: "FeatureCollection", features: [f] }, 80);
  }

  /* ================= 3. GAP FINDER ================= */
  function renderGapForm() {
    const g = state.gap, el = pane("gap");
    el.innerHTML = `
      <p class="ext-note">${esc(t("spatial.gap.intro"))}</p>
      <div class="ext-sp-form">
        <label class="ext-field">${esc(t("spatial.hot.scale"))}<select id="extSpGScale">${["mahalle", "h3"].map(s => `<option value="${s}" ${g.scale === s ? "selected" : ""}>${esc(t(`spatial.scale.${s}`))}</option>`).join("")}</select></label>
        <label class="ext-field">${esc(t("spatial.gap.mode"))}<select id="extSpGMode"><option value="network" ${g.mode === "network" ? "selected" : ""}>${esc(t("spatial.gap.mode_network"))}</option><option value="euclid" ${g.mode === "euclid" ? "selected" : ""}>${esc(t("spatial.gap.mode_euclid"))}</option></select></label>
        <label class="ext-field ext-sp-narrow">${esc(t("spatial.gap.threshold"))}<input type="number" id="extSpGT" list="extSpGTList" min="50" max="5000" step="50" value="${g.threshold}"><datalist id="extSpGTList"><option value="300"><option value="500"><option value="800"><option value="1000"></datalist></label>
        <button type="button" class="ext-btn primary" id="extSpGRun">${esc(t("spatial.run"))}</button>
      </div>
      <div class="ext-sp-result" aria-live="polite"></div>`;
    const $ = s => el.querySelector(s);
    $("#extSpGScale").addEventListener("change", ev => { g.scale = ev.target.value; });
    $("#extSpGMode").addEventListener("change", ev => { g.mode = ev.target.value; if (g.result) { renderGapResult(); } });
    $("#extSpGT").addEventListener("change", ev => { g.threshold = Math.max(50, Math.min(5000, +ev.target.value || 500)); ev.target.value = g.threshold; if (g.result) renderGapResult(); });
    $("#extSpGRun").addEventListener("click", runGap);
    if (g.result) renderGapResult();
  }
  async function runGap() {
    const g = state.gap;
    if (g.result && g.result.properties.scale === g.scale) { renderGapResult(true); return; }
    const hint = X.toast(t("spatial.warming"), 0);
    await busy(async () => {
      try {
        const res = await X.api(`${API}/gaps?scale=${encodeURIComponent(g.scale)}`);
        g.result = res;
        renderGapResult(true);
        state.panel.setProvenance(res.provenance);
      } catch (e) { errorBox("gap", e.message); } finally { hint.remove(); }
    });
  }
  function gapClassify() {
    const g = state.gap, res = g.result, key = g.mode === "network" ? "d_network" : "d_euclid";
    const thr = g.threshold;
    const breaks = [300, 500, 800, 1000];
    res.features.forEach(f => {
      const p = f.properties, d = num(p[key]);
      p._d = d;
      p._cls = d === null ? -1 : breaks.filter(b => d > b).length;
      p._desert = d !== null && d > thr ? 1 : 0;
      p._excess = d !== null && d > thr ? d - thr : 0;
      p._score = d !== null && d > thr && num(p.pop) !== null ? (num(p.pop) * (d - thr)) / 1000 : 0;
    });
    return key;
  }
  function paintGapLayer(doFit) {
    const res = state.gap.result; if (!res) return;
    X.whenMap(() => {
      X.setGeoJSON(`${PFX}gap-src`, res);
      const fill = ["match", ["get", "_cls"], -1, NODATA_COLOR, 0, GAP_COLORS[0], 1, GAP_COLORS[1], 2, GAP_COLORS[2], 3, GAP_COLORS[3], 4, GAP_COLORS[4], NODATA_COLOR];
      X.addLayerOnce({ id: `${PFX}gap-fill`, type: "fill", source: `${PFX}gap-src`, paint: { "fill-color": fill, "fill-opacity": ["case", ["==", ["get", "_cls"], -1], 0.35, 0.78] } });
      X.addLayerOnce({ id: `${PFX}gap-line`, type: "line", source: `${PFX}gap-src`, paint: { "line-color": "rgba(255,255,255,0.6)", "line-width": 0.4 } });
      X.addLayerOnce({ id: `${PFX}gap-desert`, type: "line", source: `${PFX}gap-src`, filter: ["==", ["get", "_desert"], 1], paint: { "line-color": "#7a1f12", "line-width": res.properties.scale === "h3" ? 1.2 : 2.2 } });
      if (doFit) fit(res, 30);
      showOnly("gap");
    });
  }
  function renderGapResult(fit) {
    const g = state.gap, res = g.result, box = resultBox("gap"); if (!res || !box) return;
    gapClassify();
    paintGapLayer(fit);
    const pr = res.properties, props = res.features.map(f => f.properties);
    const valid = props.filter(p => p._d !== null && num(p.pop) !== null);
    const totalPop = valid.reduce((s, p) => s + num(p.pop), 0);
    const deserts = props.filter(p => p._desert);
    const desertPop = deserts.reduce((s, p) => s + (num(p.pop) || 0), 0);
    const ds = valid.map(p => p._d).sort((a, b) => a - b);
    const median = ds.length ? ds[Math.floor(ds.length / 2)] : null;
    const nulls = props.filter(p => p._d === null);
    const nullPop = nulls.reduce((s, p) => s + (num(p.pop) || 0), 0);
    const top = deserts.filter(p => p._score > 0).sort((a, b) => b._score - a._score).slice(0, 12);
    const modeLabel = g.mode === "network" ? t("spatial.gap.mode_network") : t("spatial.gap.mode_euclid");
    const legendLabels = ["≤ 300 m", "300–500 m", "500–800 m", "800–1000 m", "> 1000 m"];
    box.innerHTML = `
      ${g.mode === "euclid" ? `<p class="ext-sp-warn">${esc(t("spatial.gap.straight_warning"))}</p>` : ""}
      <div class="ext-kpis">
        ${kpi(t("spatial.gap.k.pop"), fmtH(desertPop, 0, t("spatial.unit.person")), t("spatial.gap.k.pop_sub", { pct: totalPop ? pct(desertPop / totalPop) : t("spatial.no_data") }))}
        ${kpi(t("spatial.gap.k.units"), esc(fmt(deserts.length)), `> ${fmt(g.threshold)} m`)}
        ${kpi(t("spatial.gap.k.median"), fmtH(median, 0, "m"), modeLabel)}
        ${kpi(t("spatial.gap.k.null"), esc(fmt(nulls.length)), t("spatial.gap.k.null_sub", { n: fmt(nulls.length), pop: fmt(nullPop) }))}
      </div>
      <div class="ext-sp-split">
        <div class="ext-sp-legendbox">
          <h4 class="ext-sp-h">${esc(t("spatial.gap.legend", { mode: modeLabel }))}</h4>
          <ul class="ext-legend ext-sp-legend">
            ${legendLabels.map((l, i) => `<li><i style="background:${GAP_COLORS[i]}"></i>${esc(l)}</li>`).join("")}
            <li><i style="background:${NODATA_COLOR};opacity:.6"></i>${esc(t("spatial.no_data"))}</li>
            <li><i class="ext-sp-outline"></i>${esc(t("spatial.gap.legend_desert"))} (> ${esc(fmt(g.threshold))} m)</li>
          </ul>
        </div>
        <div class="ext-sp-scatterbox">
          <h4 class="ext-sp-h">${esc(t("spatial.gap.curve_title"))}</h4>
          <div class="ext-chart ext-sp-chart-sm" id="extSpGChart" role="img" aria-label="${esc(t("spatial.gap.curve_title"))}"></div>
          <p class="ext-note">${esc(t("spatial.gap.curve_note", { units: fmt(pr.curve[0] && pr.curve[0].units_compared), pop: fmt(pr.curve[0] && pr.curve[0].population_compared) }))}</p>
        </div>
      </div>
      <h4 class="ext-sp-h">${esc(t("spatial.gap.top"))}</h4>
      ${top.length ? `<div class="ext-table-wrap ext-sp-table-sm"><table class="ext-table"><thead><tr><th>${esc(t("spatial.gap.col.unit"))}</th><th>${esc(t("spatial.gap.col.pop"))}</th><th>${esc(t("spatial.gap.col.dist"))}</th><th>${esc(t("spatial.gap.col.excess"))}</th><th>${esc(t("spatial.gap.col.score"))}</th></tr></thead><tbody>
        ${top.map(p => `<tr data-sp-unit="${esc(p.unit_id)}" tabindex="0"><td>${esc(p.label)}</td><td class="num">${fmtH(p.pop, 0)}</td><td class="num">${fmtH(p._d, 0, "m")}</td><td class="num">${fmtH(p._excess, 0, "m")}</td><td class="num">${fmtH(p._score, 0)}</td></tr>`).join("")}
      </tbody></table></div>` : `<p class="ext-note">${esc(t("spatial.gap.none"))}</p>`}
      <p class="ext-note">${esc(t("spatial.gap.method", { nodes: fmt(pr.graph.n_nodes), edges: fmt(pr.graph.n_edges), share: pct(pr.graph.largest_component_share), tol: 50, parks: fmt(pr.graph.parks_connected), total: fmt(pr.graph.parks_total), snap: fmt(pr.snap_limit_m), limit: fmt(pr.network_limit_m) }))} · ${esc(t("spatial.timing", { ms: fmt(res.timing_ms, 0) }))}</p>
      ${actions("gap")}`;
    box.querySelectorAll("[data-sp-unit]").forEach(tr => { const go = () => flyToUnit(res, tr.dataset.spUnit); tr.addEventListener("click", go); tr.addEventListener("keydown", e => { if (e.key === "Enter") go(); }); });
    const curve = pr.curve || [];
    X.chart(box.querySelector("#extSpGChart"), th => ({
      grid: { left: 8, right: 10, top: 26, bottom: 6, containLabel: true },
      legend: { top: 0, textStyle: { color: th.muted, fontSize: 10 }, itemWidth: 10, itemHeight: 8 },
      tooltip: { trigger: "axis", valueFormatter: v => (v === null || v === undefined ? t("spatial.no_data") : pct(v / 100)) },
      xAxis: { type: "category", data: curve.map(r => `${r.threshold_m} m`), axisLabel: { color: th.muted, fontSize: 10 } },
      yAxis: { type: "value", axisLabel: { color: th.muted, fontSize: 10, formatter: v => `${v}%` }, splitLine: { lineStyle: { color: th.grid } } },
      series: [
        { name: t("spatial.gap.mode_network"), type: "bar", barMaxWidth: 16, itemStyle: { color: "#1f9b8e", borderRadius: [3, 3, 0, 0] }, data: curve.map(r => (num(r.network_share_beyond) === null ? null : +(r.network_share_beyond * 100).toFixed(2))) },
        { name: t("spatial.gap.mode_euclid"), type: "bar", barMaxWidth: 16, itemStyle: { color: "#cf9836", borderRadius: [3, 3, 0, 0] }, data: curve.map(r => (num(r.euclid_share_beyond) === null ? null : +(r.euclid_share_beyond * 100).toFixed(2))) }
      ]
    }));
    bindActions("gap",
      () => X.toCSV(props.map(p => ({ unit_id: p.unit_id, label: p.label, population: p.pop, distance_network_m: p.d_network, distance_straight_line_m: p.d_euclid, mode: g.mode, threshold_m: g.threshold, park_desert: p._d === null ? "" : p._desert, excess_m: p._d === null ? "" : p._excess, person_km: p._d === null ? "" : p._score }))),
      () => ({ type: "FeatureCollection", features: res.features.map(f => ({ type: "Feature", geometry: f.geometry, properties: { unit_id: f.properties.unit_id, label: f.properties.label, population: f.properties.pop, distance_network_m: f.properties.d_network, distance_straight_line_m: f.properties.d_euclid, park_desert: f.properties._d === null ? null : f.properties._desert, threshold_m: g.threshold, mode: g.mode } })) }));
  }

  /* ================= 4. SERVICE BANDS ================= */
  function renderBandForm() {
    const b = state.band, el = pane("band");
    el.innerHTML = `
      <p class="ext-note">${esc(t("spatial.band.intro"))}</p>
      <div class="ext-sp-form">
        <label class="ext-field">${esc(t("spatial.band.profile"))}<select id="extSpBProf">${["adult", "older_adult", "child", "stroller", "wheelchair"].map(p => `<option value="${p}" ${b.profile === p ? "selected" : ""}>${esc(t(`spatial.band.profile.${p}`))}</option>`).join("")}</select></label>
        <label class="ext-field">${esc(t("spatial.band.intervals"))}<select id="extSpBInt">${["5,10,15", "5,10,15,20", "3,6,9,12", "10,20,30"].map(v => `<option ${b.intervals === v ? "selected" : ""}>${v}</option>`).join("")}</select></label>
        <button type="button" class="ext-btn primary" id="extSpBRun">${esc(t("spatial.band.pick"))}</button>
      </div>
      <div class="ext-sp-result" aria-live="polite"></div>`;
    el.querySelector("#extSpBProf").addEventListener("change", ev => { b.profile = ev.target.value; });
    el.querySelector("#extSpBInt").addEventListener("change", ev => { b.intervals = ev.target.value; });
    el.querySelector("#extSpBRun").addEventListener("click", runBand);
    if (b.result) renderBandResult();
  }
  async function runBand() {
    const b = state.band;
    let point;
    try { point = (await X.draw("point")).geometry.coordinates; }
    catch (e) { if (e && e.message === "cancelled") X.toast(t("spatial.cancelled")); else X.toast(t("ext.error", { msg: e.message })); return; }
    await busy(async () => {
      try {
        const intervals = b.intervals.split(",").map(Number);
        const sa = await X.api("/api/v1/accessibility/service-area", { method: "POST", body: { center: point, intervals_min: intervals, profile_id: b.profile } });
        const bands = sa.features.filter(f => f.properties.analysis_role === "service_area").map(f => ({ interval_min: f.properties.interval_min, geometry: f.geometry }));
        const cov = await X.api(`${API}/band-coverage`, { method: "POST", body: { bands } });
        b.service = sa; b.result = cov; b.center = point;
        X.clearDraw();
        paintBands();
        renderBandResult();
        state.panel.setProvenance(cov.provenance);
      } catch (e) { clearTool("band"); b.result = null; state.panel.setProvenance(null); errorBox("band", e.message); }
    });
  }
  function paintBands() {
    const b = state.band; if (!b.result) return;
    const rows = b.result.bands;
    const fc = { type: "FeatureCollection", features: rows.map((r, i) => r.ring_geometry ? { type: "Feature", geometry: r.ring_geometry, properties: { i, interval_min: r.interval_min } } : null).filter(Boolean) };
    const net = { type: "FeatureCollection", features: b.service.features.filter(f => f.properties.analysis_role !== "service_area") };
    const center = { type: "FeatureCollection", features: [{ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: b.center } }] };
    X.whenMap(() => {
      X.setGeoJSON(`${PFX}band-src`, fc);
      X.setGeoJSON(`${PFX}band-net-src`, net);
      X.setGeoJSON(`${PFX}band-pt-src`, center);
      const color = ["match", ["get", "i"], ...BAND_COLORS.flatMap((c, i) => [i, c]), "#cccccc"];
      X.addLayerOnce({ id: `${PFX}band-fill`, type: "fill", source: `${PFX}band-src`, paint: { "fill-color": color, "fill-opacity": 0.42 } });
      X.addLayerOnce({ id: `${PFX}band-line`, type: "line", source: `${PFX}band-src`, paint: { "line-color": color, "line-width": 1.6 } });
      X.addLayerOnce({ id: `${PFX}band-net`, type: "line", source: `${PFX}band-net-src`, paint: { "line-color": "#14756a", "line-width": 0.9, "line-opacity": 0.55 } });
      X.addLayerOnce({ id: `${PFX}band-pt`, type: "circle", source: `${PFX}band-pt-src`, paint: { "circle-radius": 6, "circle-color": "#c96e52", "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
      fit(fc, 40);
      showOnly("band");
    });
  }
  function renderBandResult() {
    const b = state.band, res = b.result, box = resultBox("band"); if (!res || !box) return;
    const rows = res.bands;
    const label = i => t("spatial.band.band_label", { a: i === 0 ? 0 : fmt(rows[i - 1].interval_min), b: fmt(rows[i].interval_min) });
    const sp = b.service && b.service.properties || {};
    box.innerHTML = `
      <div class="ext-sp-split">
        <div class="ext-sp-legendbox">
          <h4 class="ext-sp-h">${esc(t("spatial.band.legend"))}</h4>
          <ul class="ext-legend ext-sp-legend">${rows.map((r, i) => `<li><i style="background:${BAND_COLORS[i]};opacity:.8"></i>${esc(label(i))}</li>`).join("")}<li><i class="ext-sp-netline"></i>${esc(t("spatial.band.profile"))}: ${esc(t(`spatial.band.profile.${b.profile}`))}</li></ul>
          <p class="ext-note">${esc(t("spatial.band.snap", { m: fmt(sp.snap_distance_m, 1), nodes: fmt(sp.reachable_nodes) }))}</p>
        </div>
        <div class="ext-sp-scatterbox">
          <h4 class="ext-sp-h">${esc(t("spatial.band.chart_title"))}</h4>
          <div class="ext-chart ext-sp-chart-sm" id="extSpBChart" role="img" aria-label="${esc(t("spatial.band.chart_title"))}"></div>
        </div>
      </div>
      <div class="ext-table-wrap"><table class="ext-table"><thead><tr>
        <th>${esc(t("spatial.band.col.band"))}</th><th>${esc(t("spatial.band.col.area"))}</th><th>${esc(t("spatial.band.col.pop"))}</th><th>${esc(t("spatial.band.col.cum_pop"))}</th><th>${esc(t("spatial.band.col.park"))}</th><th>${esc(t("spatial.band.col.cum_park"))}</th><th>${esc(t("spatial.band.col.pp"))}</th><th>${esc(t("spatial.band.col.parks"))}</th></tr></thead><tbody>
        ${rows.map((r, i) => { const ring = r.band || {}; const c = r.cumulative || {}; return `<tr><td><i class="ext-sp-sw" style="background:${BAND_COLORS[i]}"></i>${esc(label(i))}</td><td class="num">${fmtH(ring.area_km2, 2, "km²")}</td><td class="num">${fmtH(ring.population_grid, 0)}</td><td class="num">${fmtH(c.population_grid, 0)}</td><td class="num">${fmtH(ring.park_area_m2, 0, "m²")}</td><td class="num">${fmtH(c.park_area_m2, 0, "m²")}</td><td class="num">${fmtH(c.park_m2_per_person, 1)}</td><td class="num">${fmtH(c.park_count, 0)}</td></tr>`; }).join("")}
      </tbody></table></div>
      <p class="ext-note">${esc(t("spatial.band.method"))} · ${esc(t("spatial.timing", { ms: fmt(res.timing_ms, 0) }))}</p>
      ${actions("band")}`;
    X.chart(box.querySelector("#extSpBChart"), th => ({
      grid: { left: 8, right: 8, top: 26, bottom: 6, containLabel: true },
      legend: { top: 0, textStyle: { color: th.muted, fontSize: 10 }, itemWidth: 10, itemHeight: 8 },
      tooltip: { trigger: "axis", valueFormatter: v => (v === null || v === undefined ? t("spatial.no_data") : fmt(v, 0)) },
      xAxis: { type: "category", data: rows.map((r, i) => label(i)), axisLabel: { color: th.muted, fontSize: 10 } },
      yAxis: [
        { type: "value", name: t("spatial.unit.person"), nameTextStyle: { color: th.muted, fontSize: 10 }, axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { lineStyle: { color: th.grid } } },
        { type: "value", name: t("spatial.unit.m2"), nameTextStyle: { color: th.muted, fontSize: 10 }, axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { show: false } }
      ],
      series: [
        { name: t("spatial.band.col.pop"), type: "bar", barMaxWidth: 22, itemStyle: { color: "#5b7fb8", borderRadius: [3, 3, 0, 0] }, data: rows.map(r => (r.band ? num(r.band.population_grid) : null)) },
        { name: t("spatial.band.col.park"), type: "bar", yAxisIndex: 1, barMaxWidth: 22, itemStyle: { color: "#1f9b8e", borderRadius: [3, 3, 0, 0] }, data: rows.map(r => (r.band ? num(r.band.park_area_m2) : null)) }
      ]
    }));
    bindActions("band",
      () => X.toCSV(rows.map((r, i) => ({ band: label(i), interval_min: r.interval_min, profile: b.profile, ring_area_km2: r.band && r.band.area_km2, ring_population: r.band && r.band.population_grid, cumulative_population: r.cumulative.population_grid, ring_park_m2: r.band && r.band.park_area_m2, cumulative_park_m2: r.cumulative.park_area_m2, cumulative_park_m2_per_person: r.cumulative.park_m2_per_person, cumulative_parks: r.cumulative.park_count }))),
      () => ({ type: "FeatureCollection", features: rows.filter(r => r.ring_geometry).map(r => ({ type: "Feature", geometry: r.ring_geometry, properties: { interval_min: r.interval_min, profile: b.profile, ...Object.fromEntries(Object.entries(r.band || {}).map(([k, v]) => [`ring_${k}`, v])), ...Object.fromEntries(Object.entries(r.cumulative || {}).map(([k, v]) => [`cum_${k}`, v])) } })) }));
  }

  /* ---------- shared actions ---------- */
  function bindActions(k, csv, geojson) {
    const box = resultBox(k); if (!box) return;
    const stamp = new Date().toISOString().slice(0, 10);
    box.querySelector('[data-sp-act="csv"]').addEventListener("click", () => X.download(`paretiz_spatial_${k}_${stamp}.csv`, csv(), "text/csv;charset=utf-8"));
    box.querySelector('[data-sp-act="geojson"]').addEventListener("click", () => X.download(`paretiz_spatial_${k}_${stamp}.geojson`, JSON.stringify(geojson()), "application/geo+json"));
    box.querySelector('[data-sp-act="clear"]').addEventListener("click", () => { clearTool(k); state[k].result = null; box.innerHTML = ""; state.panel.setProvenance(null); });
  }

  /* ---------- open ---------- */
  async function loadCatalog() {
    if (state.catalog) return;
    try {
      state.catalog = await X.api(`${API}/catalog`);
      renderHotForm();
    } catch (e) { X.toast(t("ext.error", { msg: e.message })); }
  }
  function open(args) {
    const p = state.panel || build();
    if (args && args.tab) selectTab(args.tab);
    p.show();
    X.whenMap(() => showOnly(state.tab));
    loadCatalog();
  }

  X.register({
    id: "spatial", icon: "◎", titleKey: "spatial.title", subtitleKey: "spatial.subtitle",
    keywords: ["zonal", "bölge", "hot spot", "sıcak nokta", "gi*", "getis", "moran", "lisa", "park çölü", "park desert", "gap", "boşluk", "isochrone", "izokron", "servis alanı", "service area", "buffer", "tampon"],
    open
  });
})();
