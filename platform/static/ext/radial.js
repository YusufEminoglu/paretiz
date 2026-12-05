/* PARETİZ ext module: radial — DİRİ-style radial / polar analytics.
 *
 * Tabs: (1) FUR → ilçe → need tier → mahalle sunburst, (2) mahalle profile radar
 * + up to four pinned mahalle, (3) ilçe nightingale rose / polar bar + top-N
 * ranking ring, (4) Pareto portfolio radar of a published final run.
 * Data: /api/v1/ext/radial/* (server-side percentiles and quantile tiers) and
 * /api/v1/final-runs/*. Everything is exploratory; missing stays "Veri yok".
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/radial";
  const MAX_PINS = 4, MAX_SOLUTIONS = 3, TOP_N = 12;
  const PIN_COLORS = ["#1f9b8e", "#ef9d80", "#cf9836", "#5b7fb8"];
  const SOL_COLORS = ["#1f9b8e", "#c96e52", "#cf9836"];
  const NO_DATA_COLOR = "#b9b0a3";

  ext.strings({
    tr: {
      "radial.title": "Radyal analitik",
      "radial.subtitle": "Sunburst, profil radarı, ilçe gülü, Pareto radarı",
      "radial.tab.sunburst": "Hiyerarşi",
      "radial.tab.profile": "Mahalle profili",
      "radial.tab.rose": "İlçe gülü",
      "radial.tab.pareto": "Pareto radarı",
      "radial.tabs_label": "Radyal görünümler",
      "radial.metric": "Gösterge",
      "radial.size": "Dilim boyutu",
      "radial.size.pop": "Nüfus",
      "radial.size.count": "Mahalle sayısı",
      "radial.tiers": "Kademe sayısı",
      "radial.need_dir": "İhtiyaç yönlü",
      "radial.need_dir_hint": "Açıkken, düşük değerin ihtiyaç anlamına geldiği göstergeler (ör. 2SFCA) ters çevrilir: dışa doğru = daha yüksek ihtiyaç/baskı.",
      "radial.crumb_label": "Gezinme yolu",
      "radial.fur": "FUR",
      "radial.fur_long": "İzmir FUR (11 ilçe)",
      "radial.tier_short": "K{n}",
      "radial.tier_long": "Kademe {n} / {k}",
      "radial.tier_none": "Veri yok",
      "radial.tier_range": "{lo} – {hi}",
      "radial.sunburst_note": "Halkalar: FUR → 11 ilçe → kantil kademeleri (K1 = en düşük değerler) → mahalle. Renk, değerin FUR mahalleleri içindeki sırasıdır (ilçe halkası: ilçe medyanı); boyut {size}. Bir mahalle dilimine tıklayınca harita oraya gider ve profil açılır; iç halkaya tıklayınca bir üst düzeye dönülür.",
      "radial.sunburst_aria": "{metric} göstergesine göre FUR, ilçe, kademe ve mahalle sunburst grafiği",
      "radial.pop_missing_note": "Nüfusu kaynakta bulunmayan {n} mahalle nüfus boyutlu görünümde çizilmez (sıfır sayılmaz); mahalle sayısı boyutunda görünürler.",
      "radial.value_missing_note": "Bu gösterge {n} mahallede yok; bu mahalleler gri “Veri yok” kademesindedir.",
      "radial.polarity.high": "Bu göstergede yüksek değer daha yüksek ihtiyaç veya baskı anlamına gelir.",
      "radial.polarity.low": "Bu göstergede düşük değer daha yüksek ihtiyaç anlamına gelir (renk ölçeği ters).",
      "radial.polarity.neutral": "Betimsel gösterge; yüksek değer iyi ya da kötü anlamına gelmez.",
      "radial.legend_rank": "renk = FUR içindeki sıra",
      "radial.legend_low": "düşük ihtiyaç",
      "radial.legend_high": "yüksek ihtiyaç",
      "radial.legend_low_val": "düşük değer",
      "radial.legend_high_val": "yüksek değer",
      "radial.tt.ilce": "İlçe",
      "radial.tt.mahalle": "Mahalle",
      "radial.tt.pop": "Nüfus",
      "radial.tt.value": "Değer",
      "radial.tt.median": "Medyan",
      "radial.tt.mean": "Ortalama",
      "radial.tt.pw_mean": "Nüfus ağırlıklı ortalama",
      "radial.tt.percentile": "FUR yüzdelik sırası",
      "radial.tt.count": "Mahalle",
      "radial.tt.valid": "{n} / {total} mahallede değer var",
      "radial.tt.click_mahalle": "Tıkla: haritada göster ve profili aç",
      "radial.tt.click_drill": "Tıkla: bu düzeye in",
      "radial.persons": "{v} kişi",
      "radial.pctl": "%{v}",
      "radial.select_mahalle": "Mahalle",
      "radial.select_placeholder": "Mahalle seçin…",
      "radial.show_on_map": "Haritada göster",
      "radial.pin": "Karşılaştırmaya ekle",
      "radial.unpin": "{name} karşılaştırmadan çıkar",
      "radial.pins_full": "En çok {n} mahalle karşılaştırılabilir.",
      "radial.pins_title": "Karşılaştırma ({n}/{max})",
      "radial.pins_empty": "Karşılaştırmak için en çok dört mahalleyi “Karşılaştırmaya ekle” ile sabitleyin.",
      "radial.profile_empty": "Haritada bir mahalleye tıklayın, sunburst'te bir mahalle dilimi seçin veya listeden seçin.",
      "radial.profile_head": "{mahalle} · {ilce}",
      "radial.profile_pop": "Nüfus: {v}",
      "radial.profile_note": "Eksen = FUR içindeki yüzdelik sıra (0–100, orta-sıra yöntemi). İlçe ortalaması ve FUR medyanı aynı dağılımda konumlanır. {dir}",
      "radial.profile_dir_on": "İhtiyaç yönlü: 2SFCA ters çevrildi (↺); dışa doğru = daha yüksek ihtiyaç/baskı.",
      "radial.profile_dir_off": "Ham yön: dışa doğru = daha yüksek değer.",
      "radial.series.mahalle": "Mahalle",
      "radial.series.ilce_mean": "İlçe ortalaması",
      "radial.series.fur_median": "FUR medyanı",
      "radial.col.indicator": "Gösterge",
      "radial.col.objective": "Amaç",
      "radial.col.mahalle": "Mahalle",
      "radial.col.ilce_mean": "İlçe ort.",
      "radial.col.fur_median": "FUR medyanı",
      "radial.col.pctl": "Yüzdelik",
      "radial.compare_aria": "Sabitlenen mahallelerin karşılaştırma radarı",
      "radial.profile_aria": "{name} mahallesinin gösterge profili radarı",
      "radial.rose_mode": "Biçim",
      "radial.rose_mode.bar": "Polar çubuk",
      "radial.rose_mode.rose": "Nightingale gülü",
      "radial.stat": "İlçe özeti",
      "radial.stat.median": "Medyan",
      "radial.stat.pw_mean": "Nüfus ağırlıklı ortalama",
      "radial.stat.mean": "Basit ortalama",
      "radial.rose_aria": "11 ilçenin {metric} {stat} değerleri",
      "radial.rose_note": "Her dilim bir ilçedir; uzunluk seçilen özet istatistiktir. Değeri olmayan ilçe çizilmez ve “Veri yok” olarak listelenir.",
      "radial.ring_title": "İhtiyaç yönünde ilk {n} mahalle",
      "radial.ring_aria": "{metric} göstergesinde ihtiyaç yönünde ilk {n} mahallenin radyal sıralaması",
      "radial.ring_note": "Saat yönünde sıra; çubuk uzunluğu ham değerdir (ölçek üst sınırı = FUR en yüksek değeri). Eşitlikte nüfusu büyük olan önce gelir. Betimsel sıralamadır; müdahale önceliği veya öneri değildir.",
      "radial.pareto_run": "Yayımlanmış nihai koşu",
      "radial.pareto_none": "Yayımlanmış nihai koşu bulunamadı.",
      "radial.pareto_superseded": "yerini yenisi aldı",
      "radial.pareto_solution": "Çözüm kimliği",
      "radial.pareto_add": "Radara ekle",
      "radial.pareto_placeholder": "ör. {id}",
      "radial.pareto_remove": "{id} çözümünü radardan çıkar",
      "radial.pareto_full": "En çok {n} çözüm üst üste çizilir.",
      "radial.pareto_unknown": "Bu koşuda “{id}” çözümü yok.",
      "radial.pareto_count": "{n} çözüm · {f} uygun",
      "radial.pareto_note": "Her eksen, çözümün amaç değerini bu cephedeki en düşük (0) ile en yüksek (1) değer arasına ölçekler. Tüm amaçlarda düşük değer daha iyidir; merkeze yakınlık o amaçta daha iyi demektir. Bu görünüm sıralama veya öneri yapmaz; çözümü siz seçersiniz.",
      "radial.pareto_empty": "Cepheden bir çözüm kimliği yazın veya listeden seçip “Radara ekle”ye basın (en çok üç).",
      "radial.pareto_aria": "Seçilen Pareto çözümlerinin cephe aralığına göre ölçeklenmiş amaç radarı",
      "radial.pareto_const": "cephede sabit",
      "radial.pareto_scaled": "Ölçekli (0–1)",
      "radial.pareto_raw": "Ham değer",
      "radial.pareto_range": "Cephe aralığı",
      "radial.pareto_mix": "{c} oluştur · {u} iyileştir",
      "radial.download_png": "Grafiği PNG indir",
      "radial.download_csv": "Tabloyu CSV indir",
      "radial.loading": "Yükleniyor…",
      "radial.flown": "Harita {name} mahallesine gitti.",
      "radial.metric.nufus": "2024 nüfusu",
      "radial.metric.nufus_yogunlugu": "Nüfus yoğunluğu",
      "radial.metric.yasli_orani": "65+ nüfus oranı",
      "radial.metric.bagimlilik_orani": "Yaş bağımlılığı oranı",
      "radial.metric.bina_yogunlugu": "Bina yoğunluğu",
      "radial.metric.ortalama_yol_egimi": "Ortalama yol eğimi",
      "radial.metric.ag_2sfca": "Gaussian ağ 2SFCA",
      "radial.metric.acil_yetersizlik": "Acil durum yetersizlik oranı",
      "radial.metric.kirilganlik": "Kırılganlık endeksi",
      "radial.metric.kirilgan_karsilanmayan": "Kırılgan karşılanmayan nüfus",
      "radial.metric.kapasite_baskisi": "Acil açık alan kapasite baskısı",
      "radial.metric.ortalama_erisim_suresi": "Ortalama acil erişim süresi",
      "radial.ind.nufus_yogunlugu": "Yoğunluk",
      "radial.ind.yasli_orani": "65+ oranı",
      "radial.ind.ortalama_yol_egimi": "Yol eğimi",
      "radial.ind.ag_2sfca": "2SFCA erişim",
      "radial.ind.acil_yetersizlik": "Acil yetersizlik",
      "radial.ind.kirilganlik": "Kırılganlık",
      "radial.ind.kapasite_baskisi": "Kapasite baskısı",
      "radial.ind.ortalama_erisim_suresi": "Erişim süresi",
      "radial.unit.kisi": "kişi",
      "radial.unit.kisi_km2": "kişi/km²",
      "radial.unit.oran": "oran",
      "radial.unit.bina_km2": "bina/km²",
      "radial.unit.pct": "%",
      "radial.unit.m2_kisi": "m²/kişi",
      "radial.unit.index01": "0–1",
      "radial.unit.saniye": "saniye",
      "radial.unit.adet": "adet",
      "radial.unit.m": "m",
      "radial.unit.m2": "m²"
    },
    en: {
      "radial.title": "Radial analytics",
      "radial.subtitle": "Sunburst, profile radar, district rose, Pareto radar",
      "radial.tab.sunburst": "Hierarchy",
      "radial.tab.profile": "Neighbourhood profile",
      "radial.tab.rose": "District rose",
      "radial.tab.pareto": "Pareto radar",
      "radial.tabs_label": "Radial views",
      "radial.metric": "Indicator",
      "radial.size": "Slice size",
      "radial.size.pop": "Population",
      "radial.size.count": "Neighbourhood count",
      "radial.tiers": "Number of tiers",
      "radial.need_dir": "Need-oriented",
      "radial.need_dir_hint": "When on, indicators where a low value means need (e.g. 2SFCA) are flipped: outward = higher need/pressure.",
      "radial.crumb_label": "Navigation path",
      "radial.fur": "FUR",
      "radial.fur_long": "İzmir FUR (11 districts)",
      "radial.tier_short": "T{n}",
      "radial.tier_long": "Tier {n} / {k}",
      "radial.tier_none": "No data",
      "radial.tier_range": "{lo} – {hi}",
      "radial.sunburst_note": "Rings: FUR → 11 districts → quantile tiers (T1 = lowest values) → neighbourhood. Colour is the value's rank among FUR neighbourhoods (district ring: district median); size is {size}. Clicking a neighbourhood slice flies the map there and opens its profile; clicking the inner ring goes up one level.",
      "radial.sunburst_aria": "Sunburst of FUR, districts, tiers and neighbourhoods by {metric}",
      "radial.pop_missing_note": "{n} neighbourhoods without source population are not drawn in the population-sized view (never counted as zero); they appear when sized by neighbourhood count.",
      "radial.value_missing_note": "This indicator is missing for {n} neighbourhoods; they sit in the grey “No data” tier.",
      "radial.polarity.high": "For this indicator a higher value means higher need or pressure.",
      "radial.polarity.low": "For this indicator a lower value means higher need (colour scale reversed).",
      "radial.polarity.neutral": "Descriptive indicator; a higher value is neither better nor worse.",
      "radial.legend_rank": "colour = rank within FUR",
      "radial.legend_low": "lower need",
      "radial.legend_high": "higher need",
      "radial.legend_low_val": "lower value",
      "radial.legend_high_val": "higher value",
      "radial.tt.ilce": "District",
      "radial.tt.mahalle": "Neighbourhood",
      "radial.tt.pop": "Population",
      "radial.tt.value": "Value",
      "radial.tt.median": "Median",
      "radial.tt.mean": "Mean",
      "radial.tt.pw_mean": "Population-weighted mean",
      "radial.tt.percentile": "FUR percentile",
      "radial.tt.count": "Neighbourhoods",
      "radial.tt.valid": "value present in {n} / {total} neighbourhoods",
      "radial.tt.click_mahalle": "Click: show on map and open profile",
      "radial.tt.click_drill": "Click: drill into this level",
      "radial.persons": "{v} people",
      "radial.pctl": "{v}%",
      "radial.select_mahalle": "Neighbourhood",
      "radial.select_placeholder": "Choose a neighbourhood…",
      "radial.show_on_map": "Show on map",
      "radial.pin": "Add to comparison",
      "radial.unpin": "Remove {name} from comparison",
      "radial.pins_full": "At most {n} neighbourhoods can be compared.",
      "radial.pins_title": "Comparison ({n}/{max})",
      "radial.pins_empty": "Pin up to four neighbourhoods with “Add to comparison” to compare them.",
      "radial.profile_empty": "Click a neighbourhood on the map, pick a neighbourhood slice in the sunburst, or choose one from the list.",
      "radial.profile_head": "{mahalle} · {ilce}",
      "radial.profile_pop": "Population: {v}",
      "radial.profile_note": "Axis = percentile within FUR (0–100, mid-rank). The district mean and the FUR median are placed on the same distribution. {dir}",
      "radial.profile_dir_on": "Need-oriented: 2SFCA flipped (↺); outward = higher need/pressure.",
      "radial.profile_dir_off": "Raw direction: outward = higher value.",
      "radial.series.mahalle": "Neighbourhood",
      "radial.series.ilce_mean": "District mean",
      "radial.series.fur_median": "FUR median",
      "radial.col.indicator": "Indicator",
      "radial.col.objective": "Objective",
      "radial.col.mahalle": "Neighbourhood",
      "radial.col.ilce_mean": "District mean",
      "radial.col.fur_median": "FUR median",
      "radial.col.pctl": "Percentile",
      "radial.compare_aria": "Comparison radar of the pinned neighbourhoods",
      "radial.profile_aria": "Indicator profile radar of {name}",
      "radial.rose_mode": "Form",
      "radial.rose_mode.bar": "Polar bar",
      "radial.rose_mode.rose": "Nightingale rose",
      "radial.stat": "District summary",
      "radial.stat.median": "Median",
      "radial.stat.pw_mean": "Population-weighted mean",
      "radial.stat.mean": "Simple mean",
      "radial.rose_aria": "{metric} {stat} of the 11 districts",
      "radial.rose_note": "Each slice is a district; its length is the chosen summary statistic. A district without a value is not drawn and is listed as “No data”.",
      "radial.ring_title": "Top {n} neighbourhoods in the need direction",
      "radial.ring_aria": "Radial ranking of the top {n} neighbourhoods in the need direction for {metric}",
      "radial.ring_note": "Ranked clockwise; bar length is the raw value (scale maximum = FUR maximum). Ties are ordered by larger population. A descriptive ranking; not an intervention priority or a recommendation.",
      "radial.pareto_run": "Published final run",
      "radial.pareto_none": "No published final run found.",
      "radial.pareto_superseded": "superseded",
      "radial.pareto_solution": "Solution ID",
      "radial.pareto_add": "Add to radar",
      "radial.pareto_placeholder": "e.g. {id}",
      "radial.pareto_remove": "Remove solution {id} from the radar",
      "radial.pareto_full": "At most {n} solutions are overlaid.",
      "radial.pareto_unknown": "Solution “{id}” is not in this run.",
      "radial.pareto_count": "{n} solutions · {f} feasible",
      "radial.pareto_note": "Each axis scales the solution's objective value between the lowest (0) and highest (1) value on this front. Lower is better for every objective; closer to the centre means better on that objective. This view does not rank or recommend; you choose the solution.",
      "radial.pareto_empty": "Type a solution ID from the front or pick one from the list and press “Add to radar” (up to three).",
      "radial.pareto_aria": "Objective radar of the chosen Pareto solutions scaled to the front range",
      "radial.pareto_const": "constant on front",
      "radial.pareto_scaled": "Scaled (0–1)",
      "radial.pareto_raw": "Raw value",
      "radial.pareto_range": "Front range",
      "radial.pareto_mix": "{c} create · {u} upgrade",
      "radial.download_png": "Download chart as PNG",
      "radial.download_csv": "Download table as CSV",
      "radial.loading": "Loading…",
      "radial.flown": "Map moved to {name}.",
      "radial.metric.nufus": "2024 population",
      "radial.metric.nufus_yogunlugu": "Population density",
      "radial.metric.yasli_orani": "Share of population 65+",
      "radial.metric.bagimlilik_orani": "Age dependency share",
      "radial.metric.bina_yogunlugu": "Building density",
      "radial.metric.ortalama_yol_egimi": "Mean road slope",
      "radial.metric.ag_2sfca": "Gaussian network 2SFCA",
      "radial.metric.acil_yetersizlik": "Emergency insufficiency rate",
      "radial.metric.kirilganlik": "Vulnerability index",
      "radial.metric.kirilgan_karsilanmayan": "Vulnerable unserved population",
      "radial.metric.kapasite_baskisi": "Emergency open-space capacity pressure",
      "radial.metric.ortalama_erisim_suresi": "Mean emergency access time",
      "radial.ind.nufus_yogunlugu": "Density",
      "radial.ind.yasli_orani": "65+ share",
      "radial.ind.ortalama_yol_egimi": "Road slope",
      "radial.ind.ag_2sfca": "2SFCA access",
      "radial.ind.acil_yetersizlik": "Emergency insufficiency",
      "radial.ind.kirilganlik": "Vulnerability",
      "radial.ind.kapasite_baskisi": "Capacity pressure",
      "radial.ind.ortalama_erisim_suresi": "Access time",
      "radial.unit.kisi": "people",
      "radial.unit.kisi_km2": "people/km²",
      "radial.unit.oran": "share",
      "radial.unit.bina_km2": "buildings/km²",
      "radial.unit.pct": "%",
      "radial.unit.m2_kisi": "m²/person",
      "radial.unit.index01": "0–1",
      "radial.unit.saniye": "seconds",
      "radial.unit.adet": "count",
      "radial.unit.m": "m",
      "radial.unit.m2": "m²"
    }
  });

  const UNIT_KEYS = { "kişi": "kisi", "kişi/km²": "kisi_km2", "oran": "oran", "bina/km²": "bina_km2", "%": "pct", "m²/kişi": "m2_kisi", "0–1": "index01", "saniye": "saniye", "adet": "adet", "m": "m", "m²": "m2" };
  const unitText = u => (UNIT_KEYS[u] ? t(`radial.unit.${UNIT_KEYS[u]}`) : (u || ""));
  const metricName = key => t(`radial.metric.${key}`, { fallback: key });
  const indName = key => t(`radial.ind.${key}`, { fallback: metricName(key) });
  const trTitle = s => String(s || "").toLocaleLowerCase("tr-TR").replace(/(^|[\s\-(/.])(\p{L})/gu, (m, a, b) => a + b.toLocaleUpperCase("tr-TR"));
  const num = v => (P.numOrNull ? P.numOrNull(v) : (Number.isFinite(+v) && v !== null ? +v : null));
  function fmtVal(v) {
    const n = num(v); if (n === null) return t("ext.no_data");
    const a = Math.abs(n), d = a === 0 ? 0 : a < 1 ? 3 : a < 10 ? 2 : a < 1000 ? 1 : 0;
    return n.toLocaleString(P.locale(), { maximumFractionDigits: d });
  }
  const fmtUnit = (v, u) => (num(v) === null ? t("ext.no_data") : `${fmtVal(v)} ${unitText(u)}`.trim());
  const fmtPop = v => (num(v) === null ? t("ext.no_data") : t("radial.persons", { v: Math.round(v).toLocaleString(P.locale()) }));
  const fmtPct = v => (num(v) === null ? t("ext.no_data") : t("radial.pctl", { v: Math.round(v) }));

  /* ---------- colour scale ---------- */
  function hexToRgb(h) { const x = parseInt(h.slice(1), 16); return [(x >> 16) & 255, (x >> 8) & 255, x & 255]; }
  function mix(stops, f) {
    f = Math.max(0, Math.min(1, f)); const s = (stops.length - 1) * f, i = Math.min(stops.length - 2, Math.floor(s)), r = s - i;
    const a = hexToRgb(stops[i]), b = hexToRgb(stops[i + 1]);
    return "#" + a.map((c, j) => Math.round(c + (b[j] - c) * r).toString(16).padStart(2, "0")).join("");
  }
  const NEED_STOPS = ["#e6f2ee", "#a9d6c9", "#f2c98a", "#e58a5f", "#b8462f", "#7a2618"];
  const NEUTRAL_STOPS = ["#e8f4f1", "#b5ddd5", "#6fbfb2", "#2f9a8c", "#156b62", "#0b463f"];
  /** Rank-based colour: the value's mid-rank position among FUR mahalle values (skew-proof). */
  function scaleFor(metric, sortedValues) {
    const stops = metric.polarity === "neutral" ? NEUTRAL_STOPS : NEED_STOPS;
    const flip = metric.polarity === "low", n = sortedValues.length;
    const lowerBound = (x, strict) => { let a = 0, b = n; while (a < b) { const m = (a + b) >> 1; if (strict ? sortedValues[m] < x : sortedValues[m] <= x) a = m + 1; else b = m; } return a; };
    return v => {
      const x = num(v); if (x === null || !n) return NO_DATA_COLOR;
      const below = lowerBound(x, true), atOrBelow = lowerBound(x, false);
      const f = (below + 0.5 * (atOrBelow - below)) / n;
      return mix(stops, flip ? 1 - f : f);
    };
  }
  function furSorted() { return [...S.unitIndex.values()].map(m => num(m.value)).filter(v => v !== null).sort((a, b) => a - b); }
  function inkOn(hex) {
    if (!hex || hex[0] !== "#") return "#fff";
    const [r, g, b] = hexToRgb(hex).map(c => { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.36 ? "#2d2925" : "#ffffff";
  }
  const styled = c => ({ itemStyle: { color: c }, label: { color: inkOn(c), textBorderWidth: 0 } });
  function tierColor(metric, tier, k) {
    if (tier === null || tier === undefined) return NO_DATA_COLOR;
    const stops = metric.polarity === "neutral" ? NEUTRAL_STOPS : NEED_STOPS;
    const f = k > 1 ? (tier - 1) / (k - 1) : 0.5;
    return mix(stops, metric.polarity === "low" ? 1 - f : f);
  }

  /* ---------- state ---------- */
  const S = {
    tab: "sunburst", metric: "acil_yetersizlik", size: "pop", k: 5, needDir: true,
    roseMode: "bar", stat: "median",
    meta: null, hier: null, dist: null, unitIndex: new Map(),
    rootId: "fur", profile: null, profileId: null, pins: [], pinProfiles: new Map(),
    runs: null, runId: null, front: null, solutions: [], solutionDraft: ""
  };
  let panel = null, built = false;

  const charts = {};
  function chartIn(id, opt) {
    const el = panel && panel.body.querySelector(`#${id}`); if (!el) return null;
    charts[id] = ext.chart(el, opt);
    return charts[id];
  }
  function disposeCharts() {
    Object.keys(charts).forEach(id => { const c = charts[id]; try { if (c && !c.isDisposed()) c.dispose(); } catch (_) { /* ignore */ } delete charts[id]; });
  }

  /* ---------- data loads ---------- */
  async function loadMeta() {
    if (S.meta) return S.meta;
    S.meta = await ext.api(`${API}/meta`);
    return S.meta;
  }
  async function loadHierarchy() {
    panel.busy(true);
    try {
      const [hier, dist] = await Promise.all([
        ext.api(`${API}/hierarchy?metric=${encodeURIComponent(S.metric)}&k=${S.k}`),
        ext.api(`${API}/districts?metric=${encodeURIComponent(S.metric)}`)
      ]);
      S.hier = hier; S.dist = dist; S.rootId = "fur";
      S.unitIndex = new Map();
      hier.tree.forEach(d => d.children.forEach(tn => tn.children.forEach(m => S.unitIndex.set(m.unit_id, m))));
      panel.setProvenance(hier.provenance);
    } finally { panel.busy(false); }
  }
  async function loadProfile(unitId) {
    if (!unitId) return;
    S.profileId = unitId;
    let prof = null;
    try { prof = await ext.api(`${API}/profile/${encodeURIComponent(unitId)}`); }
    catch (e) { if (S.profileId === unitId) ext.toast(t("ext.error", { msg: e.message })); }
    if (S.profileId !== unitId) return; // a newer selection superseded this request
    S.profile = prof;
    if (S.tab === "profile") renderTab();
  }
  async function ensurePinProfiles() {
    const missing = S.pins.filter(id => !S.pinProfiles.has(id));
    if (!missing.length) return;
    const res = await ext.api(`${API}/profiles?ids=${encodeURIComponent(missing.join(","))}`);
    res.profiles.forEach(p => S.pinProfiles.set(p.unit_id, p));
  }

  /* ---------- map / app selection ---------- */
  function displayName(unitId) {
    const m = S.unitIndex.get(unitId);
    return m ? trTitle(m.mahalle) : String(unitId || "").split("|").pop();
  }
  function districtName(key) {
    const d = S.meta && S.meta.districts.find(x => x.key === key); return d ? d.name : key;
  }
  function flyToMahalle(unitId) {
    const sel = document.getElementById("mahalleSelect");
    const opt = sel && [...sel.options].find(o => o.value === unitId);
    let handled = false;
    if (opt) { sel.value = unitId; sel.dispatchEvent(new Event("change")); handled = true; }
    const m = S.unitIndex.get(unitId), map = ext.getMap();
    if (!handled && m && m.bbox && map) {
      map.fitBounds([[m.bbox[0], m.bbox[1]], [m.bbox[2], m.bbox[3]]], { padding: 60, maxZoom: 15.5, duration: 700 });
    }
    if (!handled) loadProfile(unitId);
    ext.toast(t("radial.flown", { name: displayName(unitId) }), 2200);
  }
  ext.on("select", d => {
    const p = (d && d.properties) || {};
    const id = [p.unit_id, p.mahalle_unit_id, p.mahalle_key && p.ilce_key ? `${p.ilce_key}|${p.mahalle_key}` : null].find(v => v && (!S.unitIndex.size || S.unitIndex.has(v)));
    if (!id || !String(id).includes("|")) return;
    if (!panel || panel.el.hidden) { S.pendingId = id; return; } // no fetch for a closed panel; picked up on open
    if (id === S.profileId && S.profile) return;
    loadProfile(id);
  });

  /* ---------- shell ---------- */
  const TABS = ["sunburst", "profile", "rose", "pareto"];
  function shell() {
    const metrics = (S.meta && S.meta.metrics) || [];
    const mOpts = metrics.map(m => `<option value="${esc(m.key)}"${m.key === S.metric ? " selected" : ""}>${esc(metricName(m.key))} (${esc(unitText(m.unit))})</option>`).join("");
    panel.body.innerHTML = `
      <div class="ext-tabs radial-tabs" role="tablist" aria-label="${esc(t("radial.tabs_label"))}">
        ${TABS.map(id => `<button type="button" role="tab" id="radialTab-${id}" aria-controls="radialPane" aria-selected="${S.tab === id}" tabindex="${S.tab === id ? 0 : -1}" data-tab="${id}">${esc(t(`radial.tab.${id}`))}</button>`).join("")}
      </div>
      <div class="radial-controls ext-row" ${S.tab === "pareto" ? "hidden" : ""}>
        <label class="ext-field radial-grow" ${S.tab === "profile" ? "hidden" : ""}><span>${esc(t("radial.metric"))}</span><select data-ctl="metric">${mOpts}</select></label>
        <label class="ext-field" ${S.tab === "sunburst" ? "" : "hidden"}><span>${esc(t("radial.size"))}</span>
          <select data-ctl="size"><option value="pop"${S.size === "pop" ? " selected" : ""}>${esc(t("radial.size.pop"))}</option><option value="count"${S.size === "count" ? " selected" : ""}>${esc(t("radial.size.count"))}</option></select></label>
        <label class="ext-field" ${S.tab === "sunburst" ? "" : "hidden"}><span>${esc(t("radial.tiers"))}</span>
          <select data-ctl="k">${[3, 4, 5, 6, 7].map(k => `<option value="${k}"${k === S.k ? " selected" : ""}>${k}</option>`).join("")}</select></label>
        <label class="radial-check" title="${esc(t("radial.need_dir_hint"))}" ${S.tab === "profile" ? "" : "hidden"}><input type="checkbox" data-ctl="needDir"${S.needDir ? " checked" : ""}> <span>${esc(t("radial.need_dir"))}</span></label>
      </div>
      <div id="radialPane" class="radial-pane" role="tabpanel" aria-labelledby="radialTab-${S.tab}"></div>`;
    const tabs = panel.body.querySelector(".radial-tabs");
    tabs.addEventListener("click", ev => { const b = ev.target.closest("[data-tab]"); if (b) switchTab(b.dataset.tab, true); });
    tabs.addEventListener("keydown", ev => {
      const i = TABS.indexOf(S.tab); let n = null;
      if (ev.key === "ArrowRight") n = TABS[(i + 1) % TABS.length]; else if (ev.key === "ArrowLeft") n = TABS[(i + TABS.length - 1) % TABS.length];
      else if (ev.key === "Home") n = TABS[0]; else if (ev.key === "End") n = TABS[TABS.length - 1];
      if (n) { ev.preventDefault(); switchTab(n, true); }
    });
    panel.body.querySelector(".radial-controls").addEventListener("change", async ev => {
      const ctl = ev.target.dataset.ctl; if (!ctl) return;
      if (ctl === "metric") { S.metric = ev.target.value; await safe(loadHierarchy); }
      else if (ctl === "k") { S.k = +ev.target.value; await safe(loadHierarchy); }
      else if (ctl === "size") S.size = ev.target.value;
      else if (ctl === "needDir") S.needDir = ev.target.checked;
      renderTab();
    });
  }
  async function safe(fn) { try { await fn(); } catch (e) { ext.toast(t("ext.error", { msg: e.message })); } }
  function switchTab(id, focus) {
    if (id === S.tab) return;
    S.tab = id; disposeCharts(); shell(); renderTab();
    if (focus) panel.body.querySelector(`#radialTab-${id}`)?.focus();
  }
  function pane() { return panel.body.querySelector("#radialPane"); }
  const narrow = () => { const el = pane(); return !!el && el.clientWidth > 0 && el.clientWidth < 560; };
  function renderTab() {
    if (!panel) return;
    disposeCharts();
    if (S.tab !== "pareto" && S.hier) panel.setProvenance(S.hier.provenance);
    if (S.tab === "sunburst") renderSunburst();
    else if (S.tab === "profile") renderProfile();
    else if (S.tab === "rose") renderRose();
    else renderPareto();
  }
  function toolButtons(chartId, csvFn) {
    return `<div class="radial-tools">
      <button type="button" class="ext-btn radial-icon-btn" data-png="${chartId}" aria-label="${esc(t("radial.download_png"))}" title="${esc(t("radial.download_png"))}">PNG</button>
      ${csvFn ? `<button type="button" class="ext-btn radial-icon-btn" data-csv="1" aria-label="${esc(t("radial.download_csv"))}" title="${esc(t("radial.download_csv"))}">CSV</button>` : ""}
    </div>`;
  }
  function wireTools(root, csvFn, name) {
    root.querySelectorAll("[data-png]").forEach(b => b.addEventListener("click", () => {
      const c = charts[b.dataset.png]; if (!c) return;
      const url = c.getDataURL({ type: "png", pixelRatio: 2, backgroundColor: getComputedStyle(document.documentElement).getPropertyValue("--panel").trim() || "#fff" });
      const bin = atob(url.split(",")[1]), arr = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
      ext.download(`paretiz-radial-${name}.png`, new Blob([arr], { type: "image/png" }));
    }));
    root.querySelectorAll("[data-csv]").forEach(b => b.addEventListener("click", () => { const rows = csvFn(); if (rows.length) ext.download(`paretiz-radial-${name}.csv`, ext.toCSV(rows), "text/csv;charset=utf-8"); }));
  }
  const ttBox = th => ({
    backgroundColor: ext.isDark() ? "rgba(35,32,28,0.96)" : "rgba(255,255,255,0.97)",
    borderColor: ext.isDark() ? "#3d3730" : "#e3d7c6", textStyle: { color: th.text, fontSize: 12 }, extraCssText: "border-radius:10px;box-shadow:0 8px 22px rgba(0,0,0,.18);max-width:300px;white-space:normal;"
  });
  const ttRow = (k, v) => `<div class="radial-tt-row"><span>${esc(k)}</span><b>${esc(v)}</b></div>`;

  /* ---------- 1. sunburst ---------- */
  function sunburstData() {
    const h = S.hier, metric = h.metric, color = scaleFor(metric, furSorted()), dark = ext.isDark();
    const size = m => (S.size === "pop" ? num(m.pop) : 1);
    const ilce = h.tree.map(d => {
      const tiers = d.children.map(tn => {
        const leaves = tn.children.filter(m => (size(m) || 0) > 0).map(m => ({
          id: `m:${m.unit_id}`, name: trTitle(m.mahalle), value: size(m), _k: "m", _d: m,
          ...styled(color(m.value))
        }));
        return leaves.length ? {
          id: `t:${d.key}:${tn.tier ?? "na"}`, name: tn.tier === null ? t("radial.tier_none") : t("radial.tier_short", { n: tn.tier }),
          _k: "t", _d: { ...tn, ilce: d.key, children: undefined }, children: leaves,
          ...styled(tierColor(metric, tn.tier, h.k))
        } : null;
      }).filter(Boolean);
      return { id: `d:${d.key}`, name: d.name, _k: "d", _d: { ...d, children: undefined }, children: tiers, ...styled(color(d.median)) };
    });
    return [{ id: "fur", name: t("radial.fur"), _k: "f", _d: h.fur, children: ilce, itemStyle: { color: dark ? "#3cb8a9" : "#1f9b8e" } }];
  }
  function pathTo(id) {
    if (id === "fur") return ["fur"];
    if (id.startsWith("d:")) return ["fur", id];
    if (id.startsWith("t:")) { const [, d] = id.split(":"); return ["fur", `d:${d}`, id]; }
    return ["fur"];
  }
  function crumbLabel(id) {
    if (id === "fur") return t("radial.fur_long");
    if (id.startsWith("d:")) return districtName(id.slice(2));
    if (id.startsWith("t:")) { const tier = id.split(":")[2]; return tier === "na" ? t("radial.tier_none") : t("radial.tier_long", { n: tier, k: S.k }); }
    return id;
  }
  function renderCrumbs() {
    const nav = pane().querySelector(".radial-crumbs"); if (!nav) return;
    const path = pathTo(S.rootId);
    nav.innerHTML = `<ol>${path.map((id, i) => i === path.length - 1
      ? `<li><span aria-current="location">${esc(crumbLabel(id))}</span></li>`
      : `<li><button type="button" class="radial-crumb" data-node="${esc(id)}">${esc(crumbLabel(id))}</button></li>`).join("")}</ol>`;
  }
  function legendHtml(metric) {
    const h = S.hier;
    const lowLbl = metric.polarity === "neutral" ? t("radial.legend_low_val") : t("radial.legend_low");
    const highLbl = metric.polarity === "neutral" ? t("radial.legend_high_val") : t("radial.legend_high");
    const stops = metric.polarity === "neutral" ? NEUTRAL_STOPS : NEED_STOPS;
    const grad = `linear-gradient(90deg, ${stops.join(", ")})`;
    const tiers = h.tiers.map(r => `<li><i style="background:${tierColor(metric, r.tier, h.k)}"></i>${esc(t("radial.tier_short", { n: r.tier }))} <span>${esc(t("radial.tier_range", { lo: fmtVal(r.lo), hi: fmtVal(r.hi) }))}</span></li>`).join("");
    return `<div class="radial-legend">
      <div class="radial-ramp"><i style="background:${grad}"></i><span>${esc(lowLbl)}</span><span>${esc(highLbl)}</span><small>${esc(t("radial.legend_rank"))}</small></div>
      <ul class="radial-tier-list">${tiers}<li><i style="background:${NO_DATA_COLOR}"></i>${esc(t("radial.tier_none"))}</li></ul>
    </div>`;
  }
  function renderSunburst() {
    const el = pane(); const h = S.hier; if (!h) { el.innerHTML = `<p class="ext-note">${esc(t("radial.loading"))}</p>`; return; }
    const metric = h.metric;
    const notes = [t(`radial.polarity.${metric.polarity}`)];
    if (h.value_missing.length) notes.push(t("radial.value_missing_note", { n: h.value_missing.length }));
    if (S.size === "pop" && h.pop_missing.length) notes.push(t("radial.pop_missing_note", { n: h.pop_missing.length }));
    el.innerHTML = `
      <div class="radial-head"><nav class="radial-crumbs" aria-label="${esc(t("radial.crumb_label"))}"></nav>${toolButtons("radialSun", true)}</div>
      <div class="radial-sun-wrap">
        <div id="radialSun" class="ext-chart radial-chart-sun" role="img" aria-label="${esc(t("radial.sunburst_aria", { metric: metricName(metric.key) }))}"></div>
        ${legendHtml(metric)}
      </div>
      <p class="ext-note">${esc(t("radial.sunburst_note", { size: S.size === "pop" ? t("radial.size.pop").toLocaleLowerCase(P.locale()) : t("radial.size.count").toLocaleLowerCase(P.locale()) }))}</p>
      ${notes.map(n => `<p class="ext-note radial-note-soft">${esc(n)}</p>`).join("")}`;
    renderCrumbs();
    el.querySelector(".radial-crumbs").addEventListener("click", ev => {
      const b = ev.target.closest("[data-node]"); if (!b) return;
      S.rootId = b.dataset.node; charts.radialSun?.dispatchAction({ type: "sunburstRootToNode", targetNode: S.rootId }); renderCrumbs();
    });
    wireTools(el, () => [...S.unitIndex.values()].map(m => ({ unit_id: m.unit_id, ilce: m.ilce, mahalle: m.mahalle, nufus: m.pop, metrik: metric.key, deger: m.value, birim: metric.unit, kademe: m.tier, fur_yuzdelik: m.percentile })), `sunburst-${metric.key}`);
    const unit = unitText(metric.unit);
    const c = chartIn("radialSun", th => {
      const border = ext.isDark() ? "#23201c" : "#ffffff";
      return {
        aria: { enabled: true, label: { description: t("radial.sunburst_aria", { metric: metricName(metric.key) }) } },
        tooltip: {
          ...ttBox(th), formatter: p => {
            const d = p.data || {}, x = d._d || {};
            if (d._k === "m") return `<div class="radial-tt"><strong>${esc(trTitle(x.mahalle))}</strong><small>${esc(districtName(x.ilce))}</small>`
              + ttRow(metricName(metric.key), fmtUnit(x.value, metric.unit)) + ttRow(t("radial.tt.percentile"), fmtPct(x.percentile))
              + ttRow(t("radial.tt.pop"), fmtPop(x.pop)) + `<em>${esc(t("radial.tt.click_mahalle"))}</em></div>`;
            if (d._k === "t") return `<div class="radial-tt"><strong>${esc(x.tier === null ? t("radial.tier_none") : t("radial.tier_long", { n: x.tier, k: h.k }))}</strong><small>${esc(districtName(x.ilce))}</small>`
              + ttRow(t("radial.tt.count"), String(x.mahalle_count)) + ttRow(t("radial.tt.pop"), fmtPop(x.pop)) + `<em>${esc(t("radial.tt.click_drill"))}</em></div>`;
            if (d._k === "d") return `<div class="radial-tt"><strong>${esc(x.name)}</strong><small>${esc(metricName(metric.key))}</small>`
              + ttRow(t("radial.tt.median"), fmtUnit(x.median, metric.unit)) + ttRow(t("radial.tt.pw_mean"), fmtUnit(x.pop_weighted_mean, metric.unit))
              + ttRow(t("radial.tt.pop"), fmtPop(x.pop)) + ttRow(t("radial.tt.count"), String(x.mahalle_count))
              + `<small>${esc(t("radial.tt.valid", { n: x.valid_count, total: x.mahalle_count }))}</small><em>${esc(t("radial.tt.click_drill"))}</em></div>`;
            return `<div class="radial-tt"><strong>${esc(t("radial.fur_long"))}</strong>${ttRow(t("radial.tt.median"), fmtUnit(x.median, metric.unit))}${ttRow(t("radial.tt.pop"), fmtPop(x.pop))}<small>${esc(t("radial.tt.valid", { n: x.valid_count, total: x.mahalle_count }))}</small></div>`;
          }
        },
        series: {
          type: "sunburst", data: sunburstData(), radius: [0, "95%"], center: ["50%", "50%"], nodeClick: "rootToNode", sort: null,
          emphasis: { focus: "ancestor" }, itemStyle: { borderColor: border, borderWidth: 1 },
          label: { color: "#fff", fontSize: 10 },
          levels: [
            {},
            { r0: 0, r: "13%", label: { fontSize: 12, fontWeight: 700, rotate: 0, color: "#fff" }, itemStyle: { borderWidth: 2, borderColor: border } },
            { r0: "13%", r: "40%", label: narrow() ? { rotate: "radial", fontSize: 8.5, fontWeight: 700, minAngle: 10, overflow: "truncate", width: 46 } : { rotate: "tangential", fontSize: 11, fontWeight: 700, minAngle: 17 }, itemStyle: { borderWidth: 2, borderColor: border } },
            { r0: "40%", r: "56%", label: { rotate: "radial", fontSize: 9.5, minAngle: narrow() ? 12 : 5 }, itemStyle: { borderWidth: 1.2, borderColor: border } },
            { r0: "56%", r: "95%", label: { rotate: "radial", fontSize: 9, minAngle: narrow() ? 8 : 3.2, overflow: "truncate", width: narrow() ? 60 : 92 }, itemStyle: { borderWidth: 0.6, borderColor: border } }
          ]
        }
      };
    });
    if (!c) return;
    if (S.rootId !== "fur") c.dispatchAction({ type: "sunburstRootToNode", targetNode: S.rootId });
    c.on("click", p => {
      const d = p.data || {};
      if (d._k === "m") { flyToMahalle(d._d.unit_id); return; }
      if (d.id === S.rootId) { const path = pathTo(S.rootId); S.rootId = path[Math.max(0, path.length - 2)]; }
      else if (d.id) S.rootId = d.id;
      renderCrumbs();
    });
  }

  /* ---------- 2. profile + comparison ---------- */
  function radialValue(ind, pct) {
    const n = num(pct); if (n === null) return "-";
    return S.needDir && ind.polarity === "low" ? Math.round((100 - n) * 10) / 10 : n;
  }
  function radarIndicators(inds, th) {
    return inds.map(ind => ({ name: indName(ind.key) + (S.needDir && ind.polarity === "low" ? " ↺" : ""), max: 100, min: 0, color: th.text }));
  }
  function radarBase(th, inds) {
    return {
      indicator: radarIndicators(inds, th), radius: narrow() ? "44%" : "56%", center: ["50%", "47%"], splitNumber: 4, shape: "polygon",
      axisName: { color: th.text, fontSize: 10.5, fontWeight: 600, lineHeight: 13, formatter: n => (n.length > 11 && n.includes(" ") ? n.replace(" ", "\n") : n) }, nameGap: 8,
      splitLine: { lineStyle: { color: th.grid } }, axisLine: { lineStyle: { color: th.grid } },
      splitArea: { areaStyle: { color: ext.isDark() ? ["rgba(255,255,255,0.02)", "rgba(255,255,255,0.045)"] : ["rgba(31,155,142,0.025)", "rgba(31,155,142,0.06)"] } }
    };
  }
  function mahalleSelectHtml(id, selected) {
    const groups = new Map();
    [...S.unitIndex.values()].forEach(m => { if (!groups.has(m.ilce)) groups.set(m.ilce, []); groups.get(m.ilce).push(m); });
    const opts = [...groups.entries()].sort((a, b) => districtName(a[0]).localeCompare(districtName(b[0]), "tr")).map(([ilce, ms]) =>
      `<optgroup label="${esc(districtName(ilce))}">${ms.map(m => ({ m, n: trTitle(m.mahalle) })).sort((a, b) => a.n.localeCompare(b.n, "tr")).map(({ m, n }) => `<option value="${esc(m.unit_id)}"${m.unit_id === selected ? " selected" : ""}>${esc(n)}</option>`).join("")}</optgroup>`).join("");
    return `<select id="${id}"><option value="">${esc(t("radial.select_placeholder"))}</option>${opts}</select>`;
  }
  async function renderProfile() {
    const el = pane(), p = S.profile;
    const dirNote = S.needDir ? t("radial.profile_dir_on") : t("radial.profile_dir_off");
    const pinned = S.profileId && S.pins.includes(S.profileId);
    el.innerHTML = `
      <div class="ext-row radial-pick">
        <label class="ext-field radial-grow"><span>${esc(t("radial.select_mahalle"))}</span>${mahalleSelectHtml("radialMahSel", S.profileId)}</label>
        <button type="button" class="ext-btn" data-act="fly" ${p ? "" : "disabled"}>${esc(t("radial.show_on_map"))}</button>
        <button type="button" class="ext-btn primary" data-act="pin" ${p && !pinned ? "" : "disabled"}>${esc(t("radial.pin"))}</button>
      </div>
      <div class="radial-two">
        <section class="radial-card">
          ${p ? `<div class="radial-head"><div><h4>${esc(t("radial.profile_head", { mahalle: trTitle(p.mahalle), ilce: p.ilce_ad }))}</h4><small>${esc(t("radial.profile_pop", { v: fmtPop(p.pop) }))}</small></div>${toolButtons("radialProf", true)}</div>
            <div id="radialProf" class="ext-chart radial-chart-radar" role="img" aria-label="${esc(t("radial.profile_aria", { name: trTitle(p.mahalle) }))}"></div>
            <div class="ext-table-wrap radial-table"><table class="ext-table"><thead><tr><th scope="col">${esc(t("radial.col.indicator"))}</th><th scope="col">${esc(t("radial.col.mahalle"))}</th><th scope="col">${esc(t("radial.col.pctl"))}</th><th scope="col">${esc(t("radial.col.ilce_mean"))}</th><th scope="col">${esc(t("radial.col.fur_median"))}</th></tr></thead>
            <tbody>${p.indicators.map(ind => `<tr><th scope="row">${esc(metricName(ind.key))}</th><td class="num">${esc(fmtUnit(ind.value, ind.unit))}</td><td class="num">${esc(fmtPct(ind.percentile))}</td><td class="num">${esc(fmtUnit(ind.ilce_mean, ind.unit))}</td><td class="num">${esc(fmtUnit(ind.fur_median, ind.unit))}</td></tr>`).join("")}</tbody></table></div>`
            : `<p class="radial-empty">${esc(t("radial.profile_empty"))}</p>`}
        </section>
        <section class="radial-card">
          <div class="radial-head"><h4>${esc(t("radial.pins_title", { n: S.pins.length, max: MAX_PINS }))}</h4>${S.pins.length ? toolButtons("radialCmp", false) : ""}</div>
          <ul class="radial-chips">${S.pins.map((id, i) => `<li style="--chip:${PIN_COLORS[i]}"><span>${esc(displayName(id))}</span><button type="button" data-unpin="${esc(id)}" aria-label="${esc(t("radial.unpin", { name: displayName(id) }))}">×</button></li>`).join("")}</ul>
          ${S.pins.length ? `<div id="radialCmp" class="ext-chart radial-chart-radar" role="img" aria-label="${esc(t("radial.compare_aria"))}"></div>` : `<p class="radial-empty">${esc(t("radial.pins_empty"))}</p>`}
        </section>
      </div>
      <p class="ext-note">${esc(t("radial.profile_note", { dir: dirNote }))}</p>`;
    el.querySelector("#radialMahSel").addEventListener("change", ev => { if (ev.target.value) { loadProfile(ev.target.value); } });
    el.querySelector("[data-act=fly]").addEventListener("click", () => p && flyToMahalle(p.unit_id));
    el.querySelector("[data-act=pin]").addEventListener("click", () => {
      if (!p) return; if (S.pins.length >= MAX_PINS) { ext.toast(t("radial.pins_full", { n: MAX_PINS })); return; }
      if (!S.pins.includes(p.unit_id)) { S.pins.push(p.unit_id); S.pinProfiles.set(p.unit_id, p); } renderTab();
    });
    el.querySelectorAll("[data-unpin]").forEach(b => b.addEventListener("click", () => { S.pins = S.pins.filter(x => x !== b.dataset.unpin); renderTab(); }));
    wireTools(el, () => p ? p.indicators.map(ind => ({ unit_id: p.unit_id, gosterge: ind.key, birim: ind.unit, deger: ind.value, fur_yuzdelik: ind.percentile, ilce_ortalamasi: ind.ilce_mean, fur_medyani: ind.fur_median })) : [], p ? `profil-${p.unit_id.replace(/[^\w-]+/g, "_")}` : "profil");
    if (p) {
      const inds = p.indicators;
      const rows = [
        { name: trTitle(p.mahalle), vals: inds.map(i => ({ v: i.value, p: i.percentile })), color: "#1f9b8e", area: 0.28, width: 2.4, dash: "solid" },
        { name: t("radial.series.ilce_mean") + ` (${p.ilce_ad})`, vals: inds.map(i => ({ v: i.ilce_mean, p: i.ilce_mean_percentile })), color: "#cf9836", area: 0.08, width: 1.8, dash: "solid" },
        { name: t("radial.series.fur_median"), vals: inds.map(i => ({ v: i.fur_median, p: i.fur_median_percentile })), color: "#8a8076", area: 0, width: 1.6, dash: "dashed" }
      ];
      chartIn("radialProf", th => ({
        legend: { bottom: 0, textStyle: { color: th.text, fontSize: 11 }, itemWidth: 14, itemHeight: 8 },
        tooltip: { ...ttBox(th), trigger: "item", formatter: q => `<div class="radial-tt"><strong>${esc(q.name)}</strong>${inds.map((ind, i) => ttRow(indName(ind.key), `${fmtUnit(rows[q.dataIndex].vals[i].v, ind.unit)} · ${fmtPct(rows[q.dataIndex].vals[i].p)}`)).join("")}</div>` },
        radar: radarBase(th, inds),
        series: [{ type: "radar", symbolSize: 5, data: rows.map(r => ({ name: r.name, value: r.vals.map((x, i) => radialValue(inds[i], x.p)), itemStyle: { color: r.color }, lineStyle: { color: r.color, width: r.width, type: r.dash }, areaStyle: r.area ? { color: r.color, opacity: r.area } : undefined })) }]
      }));
    }
    if (S.pins.length) {
      try { await ensurePinProfiles(); } catch (e) { ext.toast(t("ext.error", { msg: e.message })); return; }
      if (S.tab !== "profile" || !pane().querySelector("#radialCmp")) return;
      const profs = S.pins.map(id => S.pinProfiles.get(id)).filter(Boolean);
      const inds = profs[0].indicators;
      chartIn("radialCmp", th => ({
        legend: { bottom: 0, textStyle: { color: th.text, fontSize: 11 }, itemWidth: 14, itemHeight: 8 },
        tooltip: { ...ttBox(th), trigger: "item", formatter: q => { const pr = profs[q.dataIndex]; return `<div class="radial-tt"><strong>${esc(q.name)}</strong><small>${esc(pr.ilce_ad)}</small>${pr.indicators.map(ind => ttRow(indName(ind.key), `${fmtUnit(ind.value, ind.unit)} · ${fmtPct(ind.percentile)}`)).join("")}</div>`; } },
        radar: radarBase(th, inds),
        series: [{ type: "radar", symbolSize: 4, data: profs.map((pr, i) => ({ name: trTitle(pr.mahalle), value: pr.indicators.map(ind => radialValue(ind, ind.percentile)), itemStyle: { color: PIN_COLORS[i] }, lineStyle: { color: PIN_COLORS[i], width: 2 }, areaStyle: { color: PIN_COLORS[i], opacity: 0.1 } })) }]
      }));
    }
  }

  /* ---------- 3. rose + ranking ring ---------- */
  function renderRose() {
    const el = pane(), h = S.hier, dist = S.dist; if (!h || !dist) { el.innerHTML = `<p class="ext-note">${esc(t("radial.loading"))}</p>`; return; }
    const metric = h.metric, statKey = { median: "median", pw_mean: "pop_weighted_mean", mean: "mean" }[S.stat];
    const color = scaleFor(metric, furSorted());
    const all = dist.districts.map(d => ({ ...d, v: num(d[statKey]) }));
    const rows = all.filter(d => d.v !== null).sort((a, b) => b.v - a.v);
    const missing = all.filter(d => d.v === null);
    const statName = t(`radial.stat.${S.stat}`);
    const sign = metric.polarity === "low" ? 1 : -1;
    const ranked = [...S.unitIndex.values()].filter(m => num(m.value) !== null).sort((a, b) => sign * (a.value - b.value) || ((num(b.pop) ?? -1) - (num(a.pop) ?? -1)) || a.unit_id.localeCompare(b.unit_id)).slice(0, TOP_N);
    el.innerHTML = `
      <div class="ext-row">
        <label class="ext-field"><span>${esc(t("radial.rose_mode"))}</span><select data-r="mode"><option value="bar"${S.roseMode === "bar" ? " selected" : ""}>${esc(t("radial.rose_mode.bar"))}</option><option value="rose"${S.roseMode === "rose" ? " selected" : ""}>${esc(t("radial.rose_mode.rose"))}</option></select></label>
        <label class="ext-field"><span>${esc(t("radial.stat"))}</span><select data-r="stat">${["median", "pw_mean", "mean"].map(s => `<option value="${s}"${S.stat === s ? " selected" : ""}>${esc(t(`radial.stat.${s}`))}</option>`).join("")}</select></label>
      </div>
      <div class="radial-two">
        <section class="radial-card">
          <div class="radial-head"><h4>${esc(metricName(metric.key))} · ${esc(statName)}</h4>${toolButtons("radialRose", true)}</div>
          <div id="radialRose" class="ext-chart radial-chart-rose" role="img" aria-label="${esc(t("radial.rose_aria", { metric: metricName(metric.key), stat: statName }))}"></div>
          ${missing.length ? `<p class="ext-note">${missing.map(d => esc(d.name)).join(", ")}: ${esc(t("ext.no_data"))}</p>` : ""}
          <p class="ext-note">${esc(t("radial.rose_note"))}</p>
        </section>
        <section class="radial-card">
          <div class="radial-head"><h4>${esc(t("radial.ring_title", { n: ranked.length }))}</h4>${toolButtons("radialRing", false)}</div>
          <div id="radialRing" class="ext-chart radial-chart-rose" role="img" aria-label="${esc(t("radial.ring_aria", { n: ranked.length, metric: metricName(metric.key) }))}"></div>
          <p class="ext-note">${esc(t(`radial.polarity.${metric.polarity}`))} ${esc(t("radial.ring_note"))}</p>
        </section>
      </div>`;
    el.querySelectorAll("[data-r]").forEach(s => s.addEventListener("change", ev => { if (ev.target.dataset.r === "mode") S.roseMode = ev.target.value; else S.stat = ev.target.value; renderTab(); }));
    wireTools(el, () => all.map(d => ({ ilce: d.key, ad: d.name, mahalle_sayisi: d.mahalle_count, degerli_mahalle: d.valid_count, nufus: d.pop, medyan: d.median, ortalama: d.mean, nufus_agirlikli_ortalama: d.pop_weighted_mean, birim: metric.unit })), `ilce-${metric.key}`);
    const ttD = th => ({ ...ttBox(th), trigger: "item", formatter: q => { const d = rows[q.dataIndex]; return d ? `<div class="radial-tt"><strong>${esc(d.name)}</strong>${ttRow(statName, fmtUnit(d.v, metric.unit))}${ttRow(t("radial.tt.pop"), fmtPop(d.pop))}<small>${esc(t("radial.tt.valid", { n: d.valid_count, total: d.mahalle_count }))}</small></div>` : ""; } });
    chartIn("radialRose", th => S.roseMode === "rose" ? {
      tooltip: ttD(th),
      series: [{ type: "pie", roseType: "radius", radius: ["12%", "78%"], center: ["50%", "52%"], itemStyle: { borderRadius: 4, borderColor: ext.isDark() ? "#23201c" : "#fff", borderWidth: 1.5 },
        label: { color: th.text, fontSize: 10.5, formatter: q => `${q.name}\n${fmtVal(q.value)}` }, labelLine: { lineStyle: { color: th.muted }, length: 6, length2: 6 },
        data: rows.map(d => ({ name: d.name, value: d.v, itemStyle: { color: color(d.v) } })) }]
    } : {
      tooltip: ttD(th),
      polar: { radius: ["10%", narrow() ? "54%" : "64%"], center: ["50%", "52%"] },
      angleAxis: { type: "category", data: rows.map(d => d.name), axisLabel: { color: th.text, fontSize: 10.5, interval: 0 }, axisLine: { lineStyle: { color: th.grid } }, axisTick: { show: false } },
      radiusAxis: { type: "value", axisLabel: { color: th.muted, fontSize: 9, formatter: v => fmtVal(v) }, splitLine: { lineStyle: { color: th.grid } }, axisLine: { show: false } },
      series: [{ type: "bar", coordinateSystem: "polar", barCategoryGap: "18%", data: rows.map(d => ({ value: d.v, itemStyle: { color: color(d.v), borderRadius: 3 } })) }]
    });
    chartIn("radialRing", th => ({
      tooltip: { ...ttBox(th), trigger: "item", formatter: q => { const m = ranked[q.dataIndex]; return m ? `<div class="radial-tt"><strong>${q.dataIndex + 1}. ${esc(trTitle(m.mahalle))}</strong><small>${esc(districtName(m.ilce))}</small>${ttRow(metricName(metric.key), fmtUnit(m.value, metric.unit))}${ttRow(t("radial.tt.percentile"), fmtPct(m.percentile))}${ttRow(t("radial.tt.pop"), fmtPop(m.pop))}<em>${esc(t("radial.tt.click_mahalle"))}</em></div>` : ""; } },
      polar: { radius: ["14%", narrow() ? "46%" : "58%"], center: ["50%", "52%"] },
      angleAxis: { type: "category", data: ranked.map((m, i) => `${i + 1}. ${trTitle(m.mahalle)}`), startAngle: 90, clockwise: true, axisLabel: { color: th.text, fontSize: 9.5, interval: 0, width: 92, overflow: "truncate" }, axisLine: { lineStyle: { color: th.grid } }, axisTick: { show: false } },
      radiusAxis: { type: "value", min: 0, max: num(h.fur.max) || undefined, axisLabel: { color: th.muted, fontSize: 9, formatter: v => fmtVal(v) }, splitLine: { lineStyle: { color: th.grid } }, axisLine: { show: false }, axisTick: { show: false } },
      series: [{ type: "bar", coordinateSystem: "polar", barCategoryGap: "22%", showBackground: true, backgroundStyle: { color: th.grid },
        data: ranked.map(m => ({ value: m.value, itemStyle: { color: color(m.value), borderRadius: 3 } })) }]
    }));
    charts.radialRing?.on("click", q => { const m = ranked[q.dataIndex]; if (m) flyToMahalle(m.unit_id); });
  }

  /* ---------- 4. Pareto portfolio radar ---------- */
  async function loadRuns() {
    if (S.runs) return;
    const res = await ext.api("/api/v1/final-runs");
    // Current runs first; several runs share a title, so the option label adds the run timestamp.
    S.runs = (res.runs || []).filter(r => r.solution_count > 0).sort((a, b) => (!!a.superseded - !!b.superseded));
    if (!S.runId && S.runs.length) S.runId = S.runs[0].run_id;
  }
  async function loadFront() {
    if (!S.runId) { S.front = null; return; }
    if (S.front && S.front.run_id === S.runId) return;
    panel.busy(true);
    try { S.front = await ext.api(`/api/v1/final-runs/${encodeURIComponent(S.runId)}/front`); S.solutions = []; }
    finally { panel.busy(false); }
  }
  function frontRanges(front) {
    const feas = front.solutions.filter(s => s.feasible !== false);
    return front.objectives.map((o, i) => {
      const vals = feas.map(s => num(s.v[i])).filter(v => v !== null);
      return { min: vals.length ? Math.min(...vals) : null, max: vals.length ? Math.max(...vals) : null };
    });
  }
  function runLabel(r) {
    const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})/.exec(r.run_id || "");
    return [r.title || r.run_id, m ? `${m[1]}-${m[2]}-${m[3]} ${m[4]}:${m[5]}` : "", String(r.solution_count), r.superseded ? t("radial.pareto_superseded") : ""].filter(Boolean).join(" · ");
  }
  const objLabel = o => t(o.label_key, { fallback: o.label || o.key });
  const objUnit = o => t(o.unit_key, { fallback: o.unit || "" });
  async function renderPareto() {
    const el = pane();
    panel.setProvenance({ status: "exploratory", assumptions: [t("radial.pareto_note")] });
    el.innerHTML = `<p class="ext-note">${esc(t("radial.loading"))}</p>`;
    try { await loadRuns(); await loadFront(); } catch (e) { el.innerHTML = `<p class="radial-empty">${esc(t("ext.error", { msg: e.message }))}</p>`; return; }
    if (S.tab !== "pareto") return;
    if (!S.runs.length || !S.front) { el.innerHTML = `<p class="radial-empty">${esc(t("radial.pareto_none"))}</p>`; return; }
    const f = S.front, ranges = frontRanges(f), objs = f.objectives;
    const byId = new Map(f.solutions.map(s => [s.id, s]));
    const chosen = S.solutions.map(id => byId.get(id)).filter(Boolean);
    const scaled = (s, i) => { const v = num(s.v[i]), r = ranges[i]; if (v === null || r.min === null) return null; return r.max > r.min ? (v - r.min) / (r.max - r.min) : null; };
    const feasibleN = f.solutions.filter(s => s.feasible !== false).length;
    el.innerHTML = `
      <div class="ext-row">
        <label class="ext-field radial-grow"><span>${esc(t("radial.pareto_run"))}</span><select data-p="run">${S.runs.map(r => `<option value="${esc(r.run_id)}"${r.run_id === S.runId ? " selected" : ""}>${esc(runLabel(r))}</option>`).join("")}</select></label>
      </div>
      <form class="ext-row radial-solform" data-p="form">
        <label class="ext-field radial-grow"><span>${esc(t("radial.pareto_solution"))} <small>${esc(t("radial.pareto_count", { n: f.solutions.length, f: feasibleN }))}</small></span>
          <input type="text" list="radialSolList" data-p="sol" value="${esc(S.solutionDraft)}" autocomplete="off" spellcheck="false" placeholder="${esc(f.solutions[0] ? t("radial.pareto_placeholder", { id: f.solutions[0].id }) : "")}">
          <datalist id="radialSolList">${f.solutions.map(s => `<option value="${esc(s.id)}">${esc(t("radial.pareto_mix", { c: s.nc, u: s.nu }))}</option>`).join("")}</datalist></label>
        <button type="submit" class="ext-btn primary" ${chosen.length >= MAX_SOLUTIONS ? `aria-disabled="true" title="${esc(t("radial.pareto_full", { n: MAX_SOLUTIONS }))}"` : ""}>${esc(t("radial.pareto_add"))}</button>
      </form>
      <ul class="radial-chips">${chosen.map((s, i) => `<li style="--chip:${SOL_COLORS[i]}"><span>${esc(s.id)} · ${esc(t("radial.pareto_mix", { c: s.nc, u: s.nu }))}</span><button type="button" data-unsol="${esc(s.id)}" aria-label="${esc(t("radial.pareto_remove", { id: s.id }))}">×</button></li>`).join("")}</ul>
      ${chosen.length ? `<div class="radial-two radial-two-wide">
        <section class="radial-card"><div class="radial-head"><h4>${esc(f.title || f.run_id)}</h4>${toolButtons("radialPareto", true)}</div>
          <div id="radialPareto" class="ext-chart radial-chart-radar" role="img" aria-label="${esc(t("radial.pareto_aria"))}"></div></section>
        <section class="radial-card"><div class="ext-table-wrap radial-table"><table class="ext-table"><thead><tr><th scope="col">${esc(t("radial.col.objective"))}</th><th scope="col">${esc(t("radial.pareto_range"))}</th>${chosen.map((s, i) => `<th scope="col"><i class="radial-dot" style="background:${SOL_COLORS[i]}"></i>${esc(s.id)}</th>`).join("")}</tr></thead>
          <tbody>${objs.map((o, i) => `<tr><th scope="row" title="${esc(objLabel(o))}">${esc(o.symbol || o.key)} <small>${esc(objUnit(o))}</small></th><td class="num">${esc(fmtVal(ranges[i].min))} – ${esc(fmtVal(ranges[i].max))}</td>${chosen.map(s => { const sc = scaled(s, i); return `<td class="num">${esc(fmtVal(s.v[i]))}<br><small>${sc === null ? esc(num(s.v[i]) === null ? t("ext.no_data") : t("radial.pareto_const")) : esc(sc.toLocaleString(P.locale(), { maximumFractionDigits: 3 }))}</small></td>`; }).join("")}</tr>`).join("")}</tbody></table></div>
          <p class="ext-note">${objs.map(o => `<span class="radial-objdef">${esc(objLabel(o))}</span>`).join("")}</p></section>
      </div>` : `<p class="radial-empty">${esc(t("radial.pareto_empty"))}</p>`}
      <p class="ext-note">${esc(t("radial.pareto_note"))}</p>`;
    el.querySelector("[data-p=run]").addEventListener("change", async ev => { S.runId = ev.target.value; S.solutions = []; S.solutionDraft = ""; disposeCharts(); await safe(loadFront); renderTab(); });
    const input = el.querySelector("[data-p=sol]");
    input.addEventListener("input", () => { S.solutionDraft = input.value; });
    el.querySelector("[data-p=form]").addEventListener("submit", ev => {
      ev.preventDefault();
      const id = input.value.trim(); if (!id) return;
      if (!byId.has(id)) { ext.toast(t("radial.pareto_unknown", { id })); return; }
      if (S.solutions.length >= MAX_SOLUTIONS) { ext.toast(t("radial.pareto_full", { n: MAX_SOLUTIONS })); return; }
      if (!S.solutions.includes(id)) S.solutions.push(id);
      S.solutionDraft = ""; renderTab();
      pane().querySelector("[data-p=sol]")?.focus();
    });
    el.querySelectorAll("[data-unsol]").forEach(b => b.addEventListener("click", () => { S.solutions = S.solutions.filter(x => x !== b.dataset.unsol); renderTab(); }));
    wireTools(el, () => chosen.flatMap(s => objs.map((o, i) => ({ run_id: f.run_id, solution_id: s.id, amac: o.key, birim: o.unit, deger: num(s.v[i]), cephe_min: ranges[i].min, cephe_max: ranges[i].max, olcekli_0_1: scaled(s, i) }))), `pareto-${f.run_id}`);
    if (chosen.length) chartIn("radialPareto", th => ({
      legend: { bottom: 0, textStyle: { color: th.text, fontSize: 11 }, itemWidth: 14, itemHeight: 8 },
      tooltip: { ...ttBox(th), trigger: "item", formatter: q => { const s = chosen[q.dataIndex]; return `<div class="radial-tt"><strong>${esc(s.id)}</strong><small>${esc(t("radial.pareto_mix", { c: s.nc, u: s.nu }))}</small>${objs.map((o, i) => { const sc = scaled(s, i); return ttRow(o.symbol || o.key, `${fmtVal(s.v[i])} ${objUnit(o)} · ${sc === null ? t("radial.pareto_const") : sc.toFixed(3)}`); }).join("")}</div>`; } },
      radar: { ...radarBase(th, []), indicator: objs.map(o => ({ name: `${o.symbol || o.key} ↓`, min: 0, max: 1, color: th.text })), radius: "60%" },
      series: [{ type: "radar", symbolSize: 5, data: chosen.map((s, i) => ({ name: s.id, value: objs.map((o, j) => { const v = scaled(s, j); return v === null ? "-" : Math.round(v * 1000) / 1000; }), itemStyle: { color: SOL_COLORS[i] }, lineStyle: { color: SOL_COLORS[i], width: 2.2 }, areaStyle: { color: SOL_COLORS[i], opacity: 0.12 } })) }]
    }));
  }

  /* ---------- open / lang ---------- */
  async function open(args) {
    if (!panel) panel = ext.panel("radial", { titleKey: "radial.title", wide: true, icon: "◔" });
    panel.el.classList.add("radial-panel");
    panel.show();
    if (args && args.tab && TABS.includes(args.tab)) S.tab = args.tab;
    if (!built) {
      panel.body.innerHTML = `<p class="ext-note">${esc(t("radial.loading"))}</p>`;
      try { await loadMeta(); await loadHierarchy(); }
      catch (e) { panel.body.innerHTML = `<p class="radial-empty">${esc(t("ext.error", { msg: e.message }))}</p>`; return; }
      built = true;
      const sel = document.getElementById("mahalleSelect");
      if (!S.profileId && !S.pendingId && sel && S.unitIndex.has(sel.value)) loadProfile(sel.value);
    }
    if (S.pendingId && S.unitIndex.has(S.pendingId) && S.pendingId !== S.profileId) loadProfile(S.pendingId);
    S.pendingId = null;
    disposeCharts(); shell(); renderTab();
  }
  ext.on("lang", () => { if (panel && built) { disposeCharts(); shell(); renderTab(); } });
  ext.on("panel-close", id => { if (id === "radial") disposeCharts(); });
  ext.on("panel-open", id => { if (id === "radial" && built && !Object.keys(charts).length) renderTab(); });

  ext.register({
    id: "radial", icon: "◔", titleKey: "radial.title", subtitleKey: "radial.subtitle",
    keywords: ["sunburst", "radar", "polar", "rose", "nightingale", "radyal", "halka", "profil", "pareto", "ilçe", "mahalle", "district", "neighbourhood"],
    open
  });
})();
