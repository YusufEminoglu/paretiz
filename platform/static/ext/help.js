/* PARETİZ ext module: help — Yardım ve Yöntem Kartları / Help and Method Cards.
 *
 * Searchable help centre listing every registered extension tool grouped like the hub
 * (Karar ve portföy, Senaryo ve etki, Mekânsal analiz, CBS araçları), KaTeX method cards
 * loaded lazily from static/vendor/katex-0.16.9 when the panel opens, and a floating
 * "Bu araç hakkında" chip shown on ext "tool-open" events.
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = s => ext.esc(s == null ? "" : String(s));

  const KATEX_CSS = "vendor/katex-0.16.9/katex.min.css";
  const KATEX_JS = "vendor/katex-0.16.9/katex.min.js";
  const KATEX_AUTO = "vendor/katex-0.16.9/contrib/auto-render.min.js";

  const HUB_GROUPS = ["karar", "etki", "analiz", "cbs"];
  const TOOL_GROUP = {
    decide: "karar", robust: "karar", equity: "karar", phasing: "karar", standards: "karar", dossier: "karar", story: "karar", multimap: "karar",
    cockpit: "karar", feasible: "karar", bundle: "karar", sheets: "karar", budget: "karar", flows: "karar", front3d: "karar", deck: "karar", offline: "karar", monitor: "karar",
    sites: "etki", whatif: "etki", disrupt: "etki", scenario: "etki", shade: "etki", coolwalk: "etki", crowding: "etki", site3d: "etki",
    spatial: "analiz", radial: "analiz", atlas: "analiz", evidence: "analiz", districts: "analiz",
    measure: "cbs", importer: "cbs", notes: "cbs", catalog: "cbs", plotsheet: "cbs",
    "mapux-table": "cbs", "mapux-query": "cbs", "mapux-thematic": "cbs", "mapux-compare": "cbs", "mapux-view": "cbs",
    "webgis-share": "cbs", "webgis-export": "cbs", "webgis-palette": "cbs", help: "cbs"
  };
  const TOOL_ORDER = [
    "cockpit", "decide", "front3d", "robust", "equity", "standards", "budget", "feasible", "flows", "phasing", "multimap", "story", "dossier", "deck", "offline", "monitor", "sheets", "bundle",
    "whatif", "disrupt", "scenario", "crowding", "sites", "site3d", "shade", "coolwalk",
    "spatial", "radial", "atlas", "evidence", "districts",
    "measure", "importer", "notes", "catalog", "plotsheet",
    "mapux-table", "mapux-query", "mapux-thematic", "mapux-compare", "mapux-view",
    "webgis-share", "webgis-export", "webgis-palette", "help"
  ];

  ext.strings({
    tr: {
      "help.title": "Yardım ve Yöntem Kartları",
      "help.subtitle": "Araç kılavuzu, varsayımlar, veri kaynakları ve formül kartları",
      "help.tab.tools": "Araçlar ({n})",
      "help.tab.methods": "Yöntem kartları ({n})",
      "help.tabs_aria": "Yardım bölümleri",
      "help.search_label": "Araç veya yöntem ara",
      "help.search_ph": "Araç, veri kaynağı, formül veya kavram ara…",
      "help.intro_tools": "Tüm keşifsel araçlar karar akışındaki dört menü grubuna göre sıralanır. Her kart neyi yanıtladığını, adımları, okuduğu veriyi ve sınırlarını gösterir; tez sonucu yalnızca yayımlanmış paretiz_core koşularıdır.",
      "help.intro_methods": "Platformdaki araçların kullandığı matematiksel tanımlar ve semboller aşağıda özetlenir. Formüller yerel KaTeX kitaplığıyla çizilir.",
      "help.group.karar": "Karar ve portföy",
      "help.group.etki": "Senaryo ve etki",
      "help.group.analiz": "Mekânsal analiz",
      "help.group.cbs": "CBS araçları",
      "help.group_count": "{n} araç",
      "help.sec.answers": "Neyi yanıtlar",
      "help.sec.steps": "Nasıl kullanılır",
      "help.sec.data": "Okuduğu veri",
      "help.sec.limits": "Sınırlar ve varsayımlar",
      "help.open_tool": "Aracı aç",
      "help.empty_tools": "Aramayla eşleşen araç bulunamadı.",
      "help.empty_methods": "Aramayla eşleşen yöntem kartı bulunamadı.",
      "help.symbols": "Semboller",
      "help.chip.text": "Bu araç hakkında",
      "help.chip.aria": "{tool} aracı hakkında yardımı aç",
      "help.chip.close": "İpucunu kapat",
      "help.no_guide": "Bu araç için ayrıntılı kılavuz henüz eklenmedi."
    },
    en: {
      "help.title": "Help and Method Cards",
      "help.subtitle": "Tool guide, assumptions, data sources and formula cards",
      "help.tab.tools": "Tools ({n})",
      "help.tab.methods": "Method cards ({n})",
      "help.tabs_aria": "Help sections",
      "help.search_label": "Search tools or methods",
      "help.search_ph": "Search tools, data sources, formulas or terms…",
      "help.intro_tools": "All exploratory tools are arranged under the four menu groups of the decision flow. Each card states what it answers, usage steps, input data and limits; thesis results are only the published paretiz_core runs.",
      "help.intro_methods": "Mathematical definitions and symbols used across the platform tools are summarised below. Formulas are typeset with the local KaTeX library.",
      "help.group.karar": "Decision and portfolio",
      "help.group.etki": "Scenario and impact",
      "help.group.analiz": "Spatial analysis",
      "help.group.cbs": "GIS tools",
      "help.group_count": "{n} tools",
      "help.sec.answers": "What it answers",
      "help.sec.steps": "How to use",
      "help.sec.data": "Data read",
      "help.sec.limits": "Limits and assumptions",
      "help.open_tool": "Open tool",
      "help.empty_tools": "No tools match the search query.",
      "help.empty_methods": "No method cards match the search query.",
      "help.symbols": "Symbols",
      "help.chip.text": "About this tool",
      "help.chip.aria": "Open help for {tool}",
      "help.chip.close": "Dismiss chip",
      "help.no_guide": "Detailed documentation has not been added for this tool yet."
    }
  });

  const TOOL_GUIDES = {
    decide: {
      tr: {
        answers: "Yayımlanmış Pareto cephesindeki baskın olmayan çözümler arasında istek düzeyi, amaç sınırı, ödünleşim oranı, paydaş uzlaşısı ve ağırlık sağlamlığı üzerinden seçim yapmaya yardım eder.",
        steps: [
          "Üstten gündelik veya afet koşusunu seçin.",
          "İstek düzeyi sekmesinde hedef değerleri kaydırarak ASF ile cepheden en yakın çözümü bulun ya da sınırlar sekmesinde aralık daraltın.",
          "Ödünleşim, paydaşlar ve ağırlık sağlamlığı sekmelerinde seçili çözümün komşularını ve duyarlılığını inceleyin.",
          "Benzer portföyler sekmesinde seçili çözüme aday kümesi bakımından en yakın çözümleri (Jaccard) görün; Taban modeller sekmesinde yayımlanmış MCLP, p-medyan ve p-merkez kayıtlarının cepheye göre konumunu inceleyin.",
          "Karar günlüğüne not ekleyip seçili portföyü öteki araçlara yayınlayın."
        ],
        data: "Yayımlanmış paretiz_core koşu sözleşmeleri ve birleşik Pareto cephesi (/api/v1/ext/decide/*).",
        limits: [
          "Yeni optimizasyon yapmaz ve yeni çözüm üretmez; yalnızca cephedeki mevcut çözümlerden seçim sunar.",
          "Normalleştirme cephenin kendi ideal–nadir aralığından yapılır; eksik amaç değeri taşıyan çözümler dışarıda bırakılır.",
          "Doğrusal ağırlıklı puanlama yalnız dışbükey zarftaki çözümleri öne çıkarır; seçim kullanıcıya aittir.",
          "Taban model kayıtları sözleşmede yazıldığı gibi gösterilir; yeniden çözülmez."
        ]
      },
      en: {
        answers: "Helps navigate non-dominated solutions on a published Pareto front via aspiration levels, objective bounds, trade-offs, stakeholder consensus and weight robustness.",
        steps: [
          "Pick the everyday or emergency published run at the top.",
          "Adjust aspiration levels to find the closest solution via ASF, or narrow intervals in the bounds tab.",
          "Inspect neighbouring trade-offs, stakeholder consensus sets and Dirichlet weight frequencies.",
          "Use the Similar portfolios tab for the solutions closest to the selected one by candidate set (Jaccard), and the Baseline models tab for where the published MCLP, p-median and p-center records sit against the front.",
          "Record notes in the SHA-256 decision log and broadcast the selected portfolio to other tools."
        ],
        data: "Published paretiz_core run contracts and assembled Pareto fronts (/api/v1/ext/decide/*).",
        limits: [
          "Performs no new optimisation and generates no new solutions; only filters existing front solutions.",
          "Normalisation uses the front's own ideal–nadir span; solutions with missing objectives are excluded.",
          "Linear weighted sums only surface convex-hull solutions; the final choice stays with the user.",
          "Baseline model records are shown as written in the contract; they are not re-solved."
        ]
      }
    },
    robust: {
      tr: {
        answers: "Duyarlılık senaryoları boyunca adayların Pareto cephelerinde ne sıklıkla seçildiğini, temel çekirdekte kalıp kalmadığını ve gündelik–afet ikili rolünü gösterir.",
        steps: [
          "Gündelik (N0) veya afet (N1) kipini ve seçim payı eşiğini belirleyin.",
          "Harita sekmesinde kararlı, koşullu ve nadir sınıflarını inceleyip adaya tıklayarak senaryo profilini açın.",
          "Matris sekmesinde en kalıcı adayların senaryo bazındaki seçim paylarını karşılaştırın.",
          "İkili rol sekmesinde iki kip arasındaki çapraz değerlendirmeyi ve ortak adayları inceleyin."
        ],
        data: "Birleşik koşu sözleşmeleri ile taban ve duyarlılık senaryolarının pareto_solutions listeleri (/api/v1/ext/robust/*).",
        limits: [
          "Yeni optimizasyon ya da yeniden değerlendirme yapmaz.",
          "Senaryo havuzunda yer almayan adayların payı Veri yok olarak kalır, sıfırla doldurulmaz.",
          "Yüksek seçim payı portföy tutarlılığını gösterir; sıralama ya da tercih oluşturmaz."
        ]
      },
      en: {
        answers: "Shows how frequently candidates are selected across sensitivity-scenario Pareto fronts, which ones persist across scenarios, and how they behave across daily and emergency regimes.",
        steps: [
          "Choose everyday (N0) or emergency (N1) mode and set the selection-share threshold.",
          "Inspect robust, conditional and rare classes on the map and click a candidate for its scenario profile.",
          "Compare top candidates across scenarios in the matrix heatmap.",
          "Examine cross-regime objectives and shared candidates in the dual-role tab."
        ],
        data: "Assembled run contracts and pareto_solutions lists across base and sensitivity runs (/api/v1/ext/robust/*).",
        limits: [
          "Runs no new optimisation or re-evaluation.",
          "Candidates absent from a scenario pool stay No data rather than being filled with zero.",
          "Selection share measures persistence across fronts and does not imply preference."
        ]
      }
    },
    equity: {
      tr: {
        answers: "Seçili portföyün kapasite kısıtlı tahsisini mevcut durum (S0000) ile karşılaştırarak mahalle bazında kazanan/kaybedenleri, eşitsizlik ölçütlerini ve kırılganlık dağılımını gösterir.",
        steps: [
          "Tahsis dosyası yayımlanmış koşuyu ve bir çözümü seçin.",
          "Harita sekmesinde hizmet payı değişimi, süre değişimi veya kazanan/kaybeden sınıflarını inceleyin.",
          "Dağılım sekmesinde Lorenz eğrisi, Gini, Theil T, Atkinson ve 90/10 değerlerini okuyun.",
          "Kırılganlık sekmesinde w_n beşlilerine göre fayda payını ve yoğunlaşma endeksini görün; isterseniz iki çözümü yan yana karşılaştırın."
        ],
        data: "Yayımlanmış çözüm tahsis parquet dosyaları, S0000 tabanı ve tf_demand_nodes (d_n, w_n, unit_id) (/api/v1/ext/equity/*).",
        limits: [
          "Tahsis akışları paretiz_core çıktısından SHA-256 doğrulamasıyla okunur; yeniden hesaplanmaz.",
          "Erişim süresi yalnız hizmet alan akışın ortalamasıdır; uzaktan yeni erişim ortalamayı yükseltebilir.",
          "Atkinson ε ≥ 1 sıfır değer içeren dağılımda tanımsız (Veri yok) kalır; talep düğümü olmayan mahalleler sıfır yazılmaz."
        ]
      },
      en: {
        answers: "Compares a portfolio's capacitated allocation against the status quo (S0000) to show mahalle winners and losers, distribution indices and vulnerability incidence.",
        steps: [
          "Pick a published run that has allocation files and select a solution.",
          "Inspect served-share change, access-time change or winner/loser classes on the map.",
          "Review Lorenz curves, Gini, Theil T, Atkinson and 90/10 ratios in the distribution tab.",
          "Check benefit share across w_n vulnerability quintiles and concentration index, or compare two solutions side by side."
        ],
        data: "Published allocation parquet files, S0000 status quo and tf_demand_nodes (d_n, w_n, unit_id) (/api/v1/ext/equity/*).",
        limits: [
          "Allocation flows are read with SHA-256 verification and never recomputed.",
          "Mean access time averages served flows only; serving distant demand can raise the mean.",
          "Atkinson ε ≥ 1 is undefined when zeros exist (No data); units without demand nodes stay null."
        ]
      }
    },
    standards: {
      tr: {
        answers: "Mevcut park arzını ve seçili portföyü 391 mahalle ve 11 ilçede kişi başı park alanı, 5/10 dk ağ yürüme yakınlığı, 300 m Öklid ve park büyüklük kademelerine göre ölçer.",
        steps: [
          "Mevcut durumu inceleyin ya da yukarıdan bir koşu ve çözüm seçerek portföy etkisini açın.",
          "Önce, Sonra ve Fark görünümleri arasında geçerek mahalle haritasını okuyun.",
          "Kurallar sekmesinde kişi başı alan veya yürüme eşiklerini düzenleyip uygulayın.",
          "İlçeler ve Açıklar sekmelerinde ilçe grafiklerini, büyüklük kademelerini ve açık tablosunu inceleyin."
        ],
        data: "Gündelik park envanteri (EPSG:5253), tf_demand_nodes, tf_od_node_facility ve tf_candidates (/api/v1/ext/standards/*).",
        limits: [
          "MPYY 10 m²/kişi planlama standardıdır ve mevcut park alanına göre okunur; 9 m²/kişi ise sık anılan referans değerdir.",
          "3-30-300 kuralının ağaç görünürlüğü ve %30 taç örtüsü bileşenleri veri eksikliği nedeniyle Veri yok kalır.",
          "İyileştirme (upgrade) adayları alan ya da park sayısı eklemez; yalnızca kapasite ekler."
        ]
      },
      en: {
        answers: "Compares existing park supply and an optional portfolio across 391 neighbourhoods and 11 districts against per-capita area, 5/10-min network walking proximity, 300 m Euclidean distance and size tiers.",
        steps: [
          "Inspect the baseline or pick a published run and solution to evaluate a portfolio.",
          "Switch between Before, After and Change views on the neighbourhood map.",
          "Adjust per-capita or proximity thresholds in the rules tab if desired.",
          "Review district charts, size tiers and the descriptive deficit table."
        ],
        data: "Daily park polygons (EPSG:5253), tf_demand_nodes, tf_od_node_facility and tf_candidates (/api/v1/ext/standards/*).",
        limits: [
          "10 m²/person (MPYY 2014) is a planning standard measured against existing park area; 9 m²/person is a commonly cited reference.",
          "The 3-tree visibility and 30% canopy components of 3-30-300 remain No data due to missing tree data.",
          "Upgrade candidates add capacity only, not park area or park count."
        ]
      }
    },
    phasing: {
      tr: {
        answers: "Seçili bir Pareto portföyünün adaylarını 2–6 bütçe dönemine ayırarak dönemlik maliyet ve kümülatif erişim eğrisini gösterir.",
        steps: [
          "Bir yayımlanmış koşu ve boş olmayan çözüm seçin.",
          "Sıralama kuralını (sağlamlık, erişim kazancı/maliyet, ilçe dengesi veya kullanıcı sırası), etap sayısını ve kipini seçin.",
          "Plan sekmesinde Gantt grafiğini ve bütçe aşımı uyarılarını inceleyin.",
          "Harita sekmesinde etapları canlandırın ve Eğri sekmesinde dört kuralın kümülatif erişim eğrilerini karşılaştırın."
        ],
        data: "Seçili koşu sözleşmesi, tf_candidates (q_j) ve yayımlanmış yaya OD matrisi (/api/v1/ext/phasing/*).",
        limits: [
          "Maliyet birimi bağıl vekil q_j değeridir; gerçek para birimi (TL) değildir.",
          "Kümülatif erişim kazancı keşifsel OD ölçüsüyle hesaplanır; kapasite kısıtlı modelin U amacı değildir.",
          "Bütçe parçalanmasında kalan aday en çok bütçesi kalan açık etaba aşım işaretiyle konur."
        ]
      },
      en: {
        answers: "Schedules the selected candidates of a published Pareto portfolio across 2–6 budget periods and plots phase costs alongside cumulative access curves.",
        steps: [
          "Choose a published run and a non-empty solution.",
          "Select an ordering rule (robustness, access gain per cost, district balance or custom order), phase count and access mode.",
          "Inspect the phase Gantt chart and any budget-overrun flags in the plan tab.",
          "Animate phases on the map and compare all four rules on the cumulative access curve."
        ],
        data: "Published run contract, tf_candidates (q_j) and published walking OD matrix (/api/v1/ext/phasing/*).",
        limits: [
          "Cost is the relative proxy q_j only, never currency.",
          "Cumulative access gain uses the exploratory OD measure rather than the capacitated U objective.",
          "Residual candidates that do not fit remaining budgets are placed in the phase with the largest remaining budget and flagged."
        ]
      }
    },
    multimap: {
      tr: {
        answers: "2 ila 8 eşzamanlı harita panelinde mahalle/H3 göstergelerini, seçim sıklığını ve farklı portföyleri imleç artısı ve fark analiziyle yan yana karşılaştırır.",
        steps: [
          "Üst araç çubuğundan panel sayısını (2–8) ya da Önce/Sonra ve 4 senaryo gibi hazır şablonları seçin.",
          "Her panelin altlığını ve tematik katmanını ayarlayın; eşzamanlı gezinme ve imleç artısını kullanın.",
          "Fark aracıyla iki portföy paneli arasındaki ortak ve farklı adaylar ile Jaccard örtüşmesini görün.",
          "Çoklu inceleme ile aynı noktayı tüm panellerde okuyun veya bileşik PNG indirin."
        ],
        data: "Mahalle ve H3 göstergeleri, koşu seçim sıklığı ve portföy geometrileri (/api/v1/intelligence/units, /api/v1/final-runs/*).",
        limits: [
          "Tam ekran harita üzerinde çalışan salt okunur görselleştirme aracıdır; yeni analiz hesaplamaz.",
          "Dar ekranda paneller en fazla iki sütun/satır düzeninde alt alta gösterilir.",
          "Kaydedilen panolar yalnızca tarayıcı yerel depolamasında saklanır."
        ]
      },
      en: {
        answers: "Compares 2 to 8 synchronised map panels side by side for neighbourhood/H3 indicators, selection frequencies and portfolios with crosshair and diff readouts.",
        steps: [
          "Choose the panel count (2–8) or apply a preset template such as Before/After or 4 scenarios.",
          "Configure each panel's basemap and thematic layer with synchronised panning and cursor crosshair.",
          "Open Diff to inspect shared vs unique candidates and Jaccard overlap between two portfolio panels.",
          "Click any point in multi-inspect mode or export a composite PNG."
        ],
        data: "Mahalle and H3 indicators, run selection frequency and portfolio geometries (/api/v1/intelligence/units, /api/v1/final-runs/*).",
        limits: [
          "Read-only visual comparison overlay; computes no new model indicators.",
          "On narrow screens panels stack into a compact layout.",
          "Saved boards are stored locally in the browser only."
        ]
      }
    },
    story: {
      tr: {
        answers: "Seçili bir Pareto portföyünün veya el ile girilen aday listesinin müdahalelerini 3B kamera turu ve açıklama kartlarıyla gezdirir.",
        steps: [
          "Kaynak olarak yayımlanmış portföyü veya aday kimlik listesini seçin.",
          "Durak sırasını (ilçe/batı-doğu veya etaplama sırası), durak süresini ve 3B bina seçeneğini belirleyin.",
          "Turu hazırla düğmesine basıp Oynat ile duraklar arasında gezinin.",
          "Gerekirse sunum moduna geçin ya da harita tuvalinden WebM video kaydı alın."
        ],
        data: "Yayımlanmış portföyler, aday geometrileri/kartları ve varsa Etaplama aracından gelen sıra olayı.",
        limits: [
          "Yalnız yayımlanmış alanları biçimlendirir; yeni hesap yapmaz ve müdahaleleri sıralamaz.",
          "Tek seferde en çok 60 aday tura alınır; geometrisi olmayan adaylar atlanır.",
          "Açıklamadaki 10 dk yeni erişim sayısı adayın tek başına etkisidir, portföy toplamı değildir."
        ]
      },
      en: {
        answers: "Runs a 3D guided camera tour with caption cards through the interventions of a published Pareto portfolio or a manual candidate list.",
        steps: [
          "Choose a published portfolio or enter a list of candidate IDs.",
          "Pick the stop ordering (district/west-to-east or phasing order), dwell seconds and 3D buildings option.",
          "Click Build tour and step or play through the stops.",
          "Switch to presentation mode or record a WebM video from the map canvas."
        ],
        data: "Published portfolios, candidate geometries/cards and optional phasing-order events.",
        limits: [
          "Formats published fields only; performs no new optimisation or ranking.",
          "At most 60 candidates are included per tour; candidates without geometry are skipped.",
          "Per-stop 10-min newly served counts reflect each candidate in isolation."
        ]
      }
    },
    dossier: {
      tr: {
        answers: "Aynı koşudan en çok üç Pareto portföyü için kapak, amaç karşılaştırması, EPSG:5253 harita, sağlamlık, hakkaniyet, etaplama ve aday ekini içeren PDF ya da çevrimdışı HTML kanıt dosyası üretir.",
        steps: [
          "Koşuyu seçin ve 1 ila 3 çözüm kimliğini yuvalara yazın ya da portföy seçimiyle doldurun.",
          "Dahil edilecek bölümleri ve çıktı dilini (TR/EN) seçin; bölüm hazırlık durumunu ön izlemede denetleyin.",
          "PDF indir veya HTML indir düğmesine basın."
        ],
        data: "Seçili koşu sözleşmesi ile robust, equity ve phasing motorlarının çıktıları (/api/v1/ext/dossier/*).",
        limits: [
          "Bir dosyadaki portföyler aynı koşudan gelmelidir; farklı koşuları tek dosyada birleştirmez.",
          "Tahsis dosyası olmayan çözümlerde hakkaniyet bölümü kurulmaz ve nedeni rapora yazılır.",
          "Maliyet bağıl vekildir (TL değildir); dosya portföyler arasında tercih bildirmez."
        ]
      },
      en: {
        answers: "Compiles an A4 PDF or self-contained offline HTML evidence dossier for 1–3 Pareto portfolios of one run with cover, comparison, EPSG:5253 maps, robustness, equity, phasing and appendix.",
        steps: [
          "Pick a published run and enter 1 to 3 solution IDs (or fill slots via portfolio selection).",
          "Toggle the desired sections, check readiness in the preview and choose the document language.",
          "Download the generated PDF or offline HTML file."
        ],
        data: "Published run contract together with outputs from the robust, equity and phasing engines (/api/v1/ext/dossier/*).",
        limits: [
          "Portfolios in a single dossier must belong to the same run.",
          "Solutions without an allocation file omit the equity section and print the reason.",
          "Costs are relative proxies only; the dossier never ranks portfolios."
        ]
      }
    },
    whatif: {
      tr: {
        answers: "Haritada çizilen yeni bir parkın veya kapatılan mevcut bir parkın yaya ağı üzerinde 5/10/15 dakikalık erişimi ve mahalleleri nasıl değiştirdiğini saniyeler içinde hesaplar.",
        steps: [
          "Gündelik (N0) veya afet (N1) kipini ve süre eşiklerini seçin.",
          "Haritada çokgen çizin, nokta ve alan girin ya da kapatmak için mevcut bir parka tıklayın.",
          "Yeni erişen nüfus kartlarını, etkilenen mahalle tablosunu ve 400 m içindeki model adaylarını inceleyin.",
          "İsterseniz en fazla 5 senaryoyu karşılaştırıp tek sayfa PDF raporu indirin."
        ],
        data: "A06 yaya ağı, yayımlanmış tf_od_node_facility tabanı, tf_demand_nodes ve model adayları (/api/v1/ext/whatif/*).",
        limits: [
          "Kapasite kısıtlı tahsis ve U/C/R/Q amaçları yeniden hesaplanmaz; erişim süresi min(taban, yeni) ile ölçülür.",
          "Yeni alanın çevresi 50 m aralıkla örneklenip düğümlere bağlanır; alan 100 m²–5 km² aralığında ve en az %90 FUR içinde olmalıdır.",
          "Tabanda 1800 s ötesindeki kişilerin önceki süresi bilinmediğinden Δt Veri yok kalır."
        ]
      },
      en: {
        answers: "Evaluates within seconds how drawing a new park or closing an existing park changes 5/10/15-min pedestrian network access and affected neighbourhoods.",
        steps: [
          "Pick everyday (N0) or emergency (N1) mode and choose the time thresholds.",
          "Draw a polygon on the map, enter a point with area, or click an existing park to close.",
          "Review newly served population cards, affected neighbourhoods and nearby model candidates within 400 m.",
          "Compare up to 5 scenarios or download a one-page PDF report."
        ],
        data: "A06 pedestrian network, published tf_od_node_facility baseline, tf_demand_nodes and model candidates (/api/v1/ext/whatif/*).",
        limits: [
          "Capacitated allocation and U/C/R/Q objectives are not recomputed; new time uses min(baseline, new).",
          "Site perimeters are sampled every 50 m; polygons must be within 100 m²–5 km² and at least 90% inside the FUR.",
          "Persons beyond the 1800 s OD cutoff have unknown baseline time, so Δt stays No data."
        ]
      }
    },
    disrupt: {
      tr: {
        answers: "Kapalı sokaklar, enkaz alanları veya hazır afet katmanları uygulandığında parka yürüme süresindeki kaybı ve seçili bir portföyün bu kaybı ne kadar yumuşattığını gösterir.",
        steps: [
          "Erişim kipini (N0/N1) ve kesinti etkisini (kenarı kaldır veya yavaşlatma katsayısı) seçin.",
          "Kapalı sokak çizgisi veya kapalı alan çokgeni çizin ya da hazır afet katmanlarından birini açın.",
          "İsterseniz seçili portföyün yumuşatma etkisini dahil edip Hesapla düğmesine basın.",
          "Erişimi kaybeden nüfusu, etkilenen mahalleleri, etki alanı daralan parkları ve senaryo karşılaştırmasını inceleyin."
        ],
        data: "A06 yaya ağı, mevcut park erişim noktaları, hazır afet katmanları ve seçili portföy (/api/v1/ext/disrupt/*).",
        limits: [
          "Kapasite kısıtlı tahsis ve U/C/R/Q yeniden hesaplanmaz; çok kaynaklı Dijkstra 1800 s kesiminde durur.",
          "Çizgi kapatmaları varsayılan 10 m tamponla kenarları keser; yan sokaklar ve paralel kenarlar etkilenmez.",
          "Portföy yumuşatmasında yalnız oluştur (create) adayları bozulmuş ağa yeni kaynak olarak eklenir."
        ]
      },
      en: {
        answers: "Estimates park access loss when streets or areas are closed or slowed by debris, and tests how much a selected portfolio's new parks soften the disruption.",
        steps: [
          "Select access mode (N0/N1) and closure effect (remove edges or apply a slowdown factor).",
          "Draw closed streets or closure polygons, or toggle a read-only hazard preset.",
          "Optionally include the active portfolio's softening effect and click Compute.",
          "Inspect persons losing access, affected neighbourhoods, shrinking park catchments and scenario comparisons."
        ],
        data: "A06 pedestrian network, existing facility access points, hazard presets and selected portfolio (/api/v1/ext/disrupt/*).",
        limits: [
          "Capacitated allocation and U/C/R/Q are not recomputed; multi-source Dijkstra stops at 1800 s.",
          "Line closures buffer along the drawn street (default 10 m) without closing intersecting side streets.",
          "Portfolio softening adds only create candidates as new sources on the disrupted network."
        ]
      }
    },
    scenario: {
      tr: {
        answers: "Yayımlanmış bir portföyü, çizilen yeni parkları, kapatılan parkları ve ağ kesintisini aynı yaya ağında tek değerlendirmede birleştirir; her bloğun sıralı katkısını gösterir.",
        steps: [
          "Erişim kipini (N0/N1) ve eşikleri seçin.",
          "Blokları ekleyin: a portföy (seçici ya da Karar Merkezi), b en çok 5 yeni park, c en çok 5 kapatılan park, d kapalı sokak/alan veya hazır afet katmanı.",
          "Bileşik senaryoyu hesaplayın; eşik başına erişen, yeni erişen, kaybeden ve erişilemez nüfusu ve ortalama Δt'yi okuyun.",
          "Sıralı katkı tablosunu, etkilenen mahalleleri ve en çok 5 kayıtlı senaryonun yan yana karşılaştırmasını inceleyin; tek sayfa PDF indirin."
        ],
        data: "A06 yaya ağı, yayımlanmış erişim noktaları, yayımlanmış koşu sözleşmeleri, hazır afet katmanları (/api/v1/ext/scenario/*).",
        limits: [
          "Sıralı katkı, sıraya bağlıdır: bloklar a → b → c → d sırasıyla eklenir; adımlar toplamı verir, ama bir bloğun payı başka sırada değişebilir.",
          "Kapasite kısıtlı tahsis ve U/C/R/Q yeniden hesaplanmaz; 1800 s ötesi süreler Veri yok kalır.",
          "Blok olmadan sonuç yayımlanmış tabanın aynısıdır; bu denetim her yanıtta raporlanır."
        ]
      },
      en: {
        answers: "Combines a published portfolio, drawn new parks, closed parks and network disruption in one evaluation on the same walking network, and shows each block's sequential contribution.",
        steps: [
          "Select the access mode (N0/N1) and thresholds.",
          "Add blocks: a portfolio (picker or Decision Centre), b up to 5 new parks, c up to 5 closed parks, d closed streets/areas or a hazard preset.",
          "Compute the composite scenario; read persons within reach, newly reached, losing access and unreachable per threshold, and the mean Δt.",
          "Inspect the sequential contribution table, affected neighbourhoods and the side-by-side comparison of up to 5 saved scenarios; download the one-page PDF."
        ],
        data: "A06 pedestrian network, published access points, published run contracts, hazard presets (/api/v1/ext/scenario/*).",
        limits: [
          "Sequential contribution depends on the order: blocks are added a → b → c → d; the steps add up to the total, but a block's share can change with another order.",
          "Capacitated allocation and U/C/R/Q are not recomputed; times beyond 1800 s stay No data.",
          "Without blocks the result equals the published baseline; this check is reported with every result."
        ]
      }
    },
    sites: {
      tr: {
        answers: "Oluştur, İyileştir, Koru ve Bağla aday havuzunu süzmeyi, her adayın çevresel bağlamını okumayı ve en fazla 12 adayla el ile senaryo eskizi oluşturmayı sağlar.",
        steps: [
          "Tür, ilçe, denetim sınıfı, mülkiyet ve alan aralıklarıyla aday havuzunu süzün.",
          "Bir adaya tıklayarak 400/800 m çevre nüfusunu, en yakın park mesafesini ve seçim sıklığını kartta inceleyin.",
          "Eskiz listesine aday ekleyip yayımlanmış OD üzerinden 5/10/15 dk yeni erişen nüfusu hesaplayın.",
          "Kayıtlı eskizleri yayımlanmış bir Pareto portföyü ile aynı ölçüt üzerinde yan yana karşılaştırın."
        ],
        data: "tf_candidates, Makale 01 aday tipolojisi/ihtiyaç göstergeleri ve tf_od_node_facility (/api/v1/ext/sites/*).",
        limits: [
          "Kapasite kısıtlı atama ve U/C/R/Q amaçları yeniden hesaplanmaz; sonuçlar keşifseldir.",
          "Koru ve Bağla adayları karar uzayında yer almaz ve senaryo eskizine katılamaz.",
          "Kesin dışlama adaylarının OD kaydı olmadığından erişim etkisi Veri yok kalır."
        ]
      },
      en: {
        answers: "Filters the create, upgrade, protect and connect candidate pool, inspects individual site context cards, and builds manual scenario sketches of up to 12 sites.",
        steps: [
          "Filter candidates by type, district, audit class, ownership and area range.",
          "Click a candidate to open its card with 400/800 m population, nearest park distance and front frequency.",
          "Add sites to a sketch and evaluate 5/10/15-min newly served population via published OD.",
          "Compare up to three saved sketches or compare a sketch alongside a published Pareto portfolio."
        ],
        data: "tf_candidates, Paper 01 candidate typology/need metrics and tf_od_node_facility (/api/v1/ext/sites/*).",
        limits: [
          "Capacitated allocation and U/C/R/Q objectives are not recomputed.",
          "Protect and connect candidates lie outside the create+upgrade decision space and cannot be sketched.",
          "Hard-exclusion candidates have no OD rows and remain No data in access evaluation."
        ]
      }
    },
    shade: {
      tr: {
        answers: "Seçilen bir park, aday alan veya çizilen çokgen üzerinde çevre binaların ürettiği gölge payını, saatlik gölge eğrisini, 12–16 serin saat özetini ve güneşlenme ızgarasını hesaplar.",
        steps: [
          "Haritadan bir park/aday seçin, kimlik girin ya da haritada çokgen çizin.",
          "Tarih seçin (en çok 4 tarih karşılaştırmaya eklenebilir) ve saat kaydırıcısıyla gölge haritasını oynatın.",
          "Gölge payını hesapla ile saatlik eğriyi, Güneşlenme ızgarası ile hücre bazlı güneş saatini üretin.",
          "Saatlik CSV, gölge poligonları veya güneşlenme ızgarasını GeoJSON olarak indirin."
        ],
        data: "İBB bina tabanları ve yükseklikleri (b_height), park/aday geometrileri ve NOAA/Meeus güneş denklemleri (/api/v1/ext/shade/*).",
        limits: [
          "Binalar düz zemin üzerinde düz çatılı prizma kabul edilir; arazi eğimi, ağaçlar, tenteler ve çatı biçimi modellenmez.",
          "Güneş yüksekliği 3° altındayken gölge hesaplanmaz ve güneş alçak olarak işaretlenir.",
          "Yüksekliği eksik binalar varsayılan olarak dışarıda tutulur; kat × 3 m varsayımı yalnız kullanıcı açarsa uygulanır."
        ]
      },
      en: {
        answers: "Computes building-cast shadow share, hourly shade curves, 12–16 h cool-hour summaries and a sun-hours grid over a selected park, candidate site or drawn polygon.",
        steps: [
          "Pick a park or candidate on the map, enter an ID or draw a polygon.",
          "Select up to 4 dates to compare and scrub or play the time-of-day slider for map shadows.",
          "Compute the hourly shade curve and optional sun-hours grid overlay.",
          "Download hourly CSV, shadow polygons or the sun-hours grid as GeoJSON."
        ],
        data: "IBB building footprints and heights (b_height), park/candidate geometries and NOAA/Meeus solar equations (/api/v1/ext/shade/*).",
        limits: [
          "Buildings are modelled as flat-roofed prisms on flat ground; terrain, trees, awnings and roof shapes are omitted.",
          "Steps with solar elevation below 3° are flagged as low sun rather than evaluated as zero.",
          "Buildings missing height are excluded unless the user enables the labelled storeys × 3 m assumption."
        ]
      }
    },
    coolwalk: {
      tr: {
        answers: "Seçilen bir başlangıç noktasından en yakın veya seçili parka giden en kısa yürüyüş rotası ile bina gölgesini tercih eden serin rotayı karşılaştırır ve park çevresinin gölgelilik özetini verir.",
        steps: [
          "Haritada yürüyüşün başlangıç noktasını ve hedef parkı (ya da en yakın parkı) seçin.",
          "Tarih, saat ve gölge ağırlığı λ değerini (0,5 / 1 / 2) ayarlayın.",
          "Rotaları hesapla düğmesine basarak iki rotanın süre, uzunluk ve gölge payını haritada ve kartlarda karşılaştırın.",
          "İsterseniz hedef park için 10 dakikalık çevredeki erişim rotalarının gölgelilik dağılımını hesaplayın."
        ],
        data: "A06 yaya ağı, İBB bina yükseklikleri ve NOAA güneş konumu (/api/v1/ext/coolwalk/*).",
        limits: [
          "Yalnız bina gölgesini hesaba katar; ağaç, saçak ve tente gölgesi modellenmez.",
          "Kenarlar ~10 m aralıkla örneklenir; başlangıç ve park çevre bağlantıları gölge ağırlığı almaz.",
          "Güneş yüksekliği 3° altındayken gölge ağırlıklı rota hesaplanmaz."
        ]
      },
      en: {
        answers: "Compares the shortest walking route from a chosen origin to the nearest or picked park against a shade-seeking route weighted by building shadows, plus park access coolness.",
        steps: [
          "Pick an origin point on the map and keep the nearest park or select a park/candidate.",
          "Choose date, time and shade weight λ (0.5 / 1 / 2).",
          "Compute routes to compare time, length and shaded fraction on the map and in summary cards.",
          "Optionally evaluate shade distribution across shortest routes within 10 minutes of the destination park."
        ],
        data: "A06 pedestrian network, IBB building heights and NOAA solar position (/api/v1/ext/coolwalk/*).",
        limits: [
          "Models building shade only; street trees, arcades and awnings are not represented.",
          "Edges are sampled every ~10 m; origin and park perimeter connectors are not shade-weighted.",
          "When solar elevation is below 3°, shade weighting is skipped and flagged."
        ]
      }
    },
    spatial: {
      tr: {
        answers: "Çizilen bölge veya mahalle için dasimetrik nüfus ve park özeti, Getis-Ord Gi* ve LISA sıcak nokta istatistikleri, park boşluğu analizi ve 5/10/15 dk servis bantları üretir.",
        steps: [
          "Bölge özeti, Sıcak nokta, Park boşluğu veya Servis bantları sekmesini açın.",
          "Çokgen/nokta çizin ya da mahalle/H3 ölçeği ve göstergeyi seçin.",
          "Çalıştır düğmesiyle harita katmanını ve grafikleri güncelleyin; gerekirse CSV veya GeoJSON indirin."
        ],
        data: "250 m dasimetrik nüfus gridi, mahalle/H3 göstergeleri, IBB yaya ağı ve mevcut parklar (/api/v1/ext/spatial/*, /api/v1/accessibility/service-area).",
        limits: [
          "Bölge özetinde 250 m grid hücresi içinde nüfus yoğunluğu tekdüze kabul edilir.",
          "Sıcak nokta p değerleri seçilen 99/199/499 koşullu permütasyon sayısına bağlıdır.",
          "Tüm hesaplar EPSG:5253 düzleminde yapılır; sonuçlar keşifsel teşhis niteliğindedir."
        ]
      },
      en: {
        answers: "Computes dasymetric zonal summaries, Getis-Ord Gi* and LISA hot-spot clusters, nearest-park access gaps and nested 5/10/15-min walking service bands.",
        steps: [
          "Open Zonal summary, Hot spots, Park gaps or Service bands.",
          "Draw a polygon/point on the map or pick a mahalle/H3 scale and indicator.",
          "Run the tool to update map overlays and charts, then export CSV or GeoJSON if needed."
        ],
        data: "250 m dasymetric population grid, mahalle/H3 indicators, IBB pedestrian network and existing parks (/api/v1/ext/spatial/*, /api/v1/accessibility/service-area).",
        limits: [
          "Zonal overlays assume uniform population density within each 250 m grid cell.",
          "Hot-spot pseudo p-values depend on the chosen 99/199/499 conditional permutations.",
          "All geometry metrics use EPSG:5253; diagnostics are exploratory."
        ]
      }
    },
    radial: {
      tr: {
        answers: "FUR, 11 ilçe ve mahalleleri hiyerarşik halka grafikte (sunburst), mahalle profil radarında, ilçe gülünde ve seçili Pareto çözümleri radarında görselleştirir.",
        steps: [
          "Hiyerarşi, Mahalle profili, İlçe gülü veya Pareto radarı sekmesini seçin.",
          "Göstergeyi seçin; bir mahalle dilimine tıklayarak haritada odaklanın veya profil radarına en fazla 4 mahalle iğneleyin.",
          "Pareto radarında yayımlanmış koşudan en fazla 3 çözümü karşılaştırın."
        ],
        data: "FUR mahalle/ilçe göstergeleri (/api/v1/ext/radial/*) ve yayımlanmış Pareto cepheleri (/api/v1/final-runs/*).",
        limits: [
          "Pareto radarı U, C, R ve Q amaçlarını cephe aralığına göre ölçekler; sıralama yapmaz.",
          "Eksik değerler boş bırakılır, sıfırla doldurulmaz."
        ]
      },
      en: {
        answers: "Visualises FUR, 11 districts and 391 neighbourhoods via hierarchical sunburst charts, multi-indicator profile radars, district polar roses and Pareto objective radars.",
        steps: [
          "Select Sunburst, Profile radar, District rose or Pareto radar.",
          "Pick an indicator, click slices to zoom the map or pin up to 4 neighbourhoods on the profile radar.",
          "In Pareto radar, select up to 3 solutions from a published run."
        ],
        data: "FUR mahalle/district indicators (/api/v1/ext/radial/*) and published Pareto fronts (/api/v1/final-runs/*).",
        limits: [
          "Pareto radar scales U, C, R and Q by the front span without ranking solutions.",
          "Missing values remain empty rather than being zero-filled."
        ]
      }
    },
    atlas: {
      tr: {
        answers: "391 FUR mahallesinden her biri için gösterge yüzdeliklerini, 800 m içindeki parkları, 300 m içindeki model adaylarını ve seçili portföyün hizmet payını tek kartta ve A4 PDF atlasında sunar.",
        steps: [
          "İlçe ve mahalle seçin ya da haritada bir mahalleye tıklayın.",
          "FUR yüzdeliklerini, yakındaki mevcut parkları ve aday seçim sıklıklarını inceleyin.",
          "İsterseniz tahsis dosyası olan bir çözümle önce/sonra hizmet payını karşılaştırın.",
          "Tek sayfa Karne PDF'i veya tüm ilçe için çok sayfalı İlçe atlası PDF'i oluşturun."
        ],
        data: "Makale 01 mahalle tablosu, parklar, adaylar, gündelik/afet seçim sıklıkları ve tahsis dosyaları (/api/v1/ext/atlas/*).",
        limits: [
          "Yüzdelikler 391 mahalle içinde eksik değerler hariç hesaplanır; eksik nüfus ve göstergeler Veri yok kalır.",
          "Parklar 800 m, adaylar 300 m Öklid mesafesiyle mahalle sınırından aranır.",
          "Seçim sıklığı portföylerdeki bulunma oranıdır; tercih anlamına gelmez."
        ]
      },
      en: {
        answers: "Provides a per-neighbourhood card with FUR percentiles, existing parks within 800 m, model candidates within 300 m and optional before/after served share, plus A4 PDF card and district atlas exports.",
        steps: [
          "Select a district and neighbourhood or click one on the map.",
          "Inspect FUR percentiles, nearby parks and candidate selection frequencies.",
          "Optionally link a solution with an allocation file to compare served share before and after.",
          "Generate a one-page PDF card or a multi-page district atlas PDF."
        ],
        data: "Paper 01 mahalle table, parks, candidates, daily/disaster selection frequencies and allocation files (/api/v1/ext/atlas/*).",
        limits: [
          "Percentiles exclude missing values across the 391 mahalles; missing indicators remain No data.",
          "Parks (800 m) and candidates (300 m) use Euclidean distance in EPSG:5253 from the mahalle boundary.",
          "Selection frequency reports front occurrence and is not a preference."
        ]
      }
    },
    measure: {
      tr: {
        answers: "Harita üzerinde jeodezik mesafe, çokgen alanı, sabit yarıçaplı çember/tampon ve ekrandaki çokgen katmanlarının alanını ölçer; kişi başı yeşil alan hesabına ve GeoJSON indirmeye izin verir.",
        steps: [
          "Mesafe, Alan, Çember / tampon veya Otomatik alan düğmesini seçin.",
          "Haritaya tıklayarak noktaları yerleştirin (çift tık veya Enter bitirir; Backspace geri alır).",
          "Ölçüm sonrasında nüfus girerek kişi başı m² karşılaştırmasını görün ve sonuçları GeoJSON olarak indirin."
        ],
        data: "Tarayıcı içi harita koordinatları ve ekrandaki çokgen katmanları (sunucuya istek atmaz).",
        limits: [
          "Hesaplamalar WGS84 küre yüzeyi üzerinde Haversine ve küresel fazlalık alanı (R = 6.371.008,8 m) kullanır.",
          "Otomatik alan modunda vektör karo (MVT) katmanları karo kenarında kesilmiş olabilir.",
          "Kişi başı m² yardımcısı referans amaçlı 9 m²/kişi değerini gösterir."
        ]
      },
      en: {
        answers: "Measures geodesic distance, polygon area, fixed-radius circles/buffers and rendered polygon areas directly on the map, with a per-capita area helper and GeoJSON export.",
        steps: [
          "Choose Distance, Area, Circle / buffer or Auto-area.",
          "Click points on the map (double-click or Enter finishes, Backspace undoes the last vertex).",
          "Optionally enter a population to inspect m²/person or download measurements as GeoJSON."
        ],
        data: "In-browser map coordinates and rendered polygon features (no server calls).",
        limits: [
          "Uses spherical Haversine distance and spherical-excess polygon area (R = 6,371,008.8 m).",
          "In Auto-area mode, vector-tile (MVT) polygons may be clipped at tile boundaries.",
          "The per-capita helper references 9 m²/person as an illustrative benchmark."
        ]
      }
    },
    importer: {
      tr: {
        answers: "Kullanıcının kendi GeoJSON, CSV, sıkıştırılmış Shapefile (.zip) veya GPKG katmanlarını geçici olarak haritaya yükleyip mahalle/H3 bölge özeti ve en yakın parka Öklid mesafesi almasını sağlar.",
        steps: [
          "Dosyayı panele veya haritanın üzerine sürükleyip bırakın; gerekirse CRS ya da CSV X/Y sütunlarını belirtin.",
          "Katmanlar sekmesinde renk, saydamlık ve görünürlüğü ayarlayın; Öznitelikler sekmesinde ilk 200 satırı inceleyin.",
          "Bölge özeti ve park sekmesinde mahalle/H3 özetini ya da nokta katmanları için Öklid park mesafesini çalıştırın."
        ],
        data: "Kullanıcı tarafından yüklenen yerel dosyalar (en çok 25 MB ve 50.000 nesne) ile mahalle/H3 ve park katmanları (/api/v1/ext/importer/*).",
        limits: [
          "Yüklenen katmanlar oturum deposunda (.local/uploads) tutulur ve 24 saat sonra otomatik silinir; tez veri deposuna yazılmaz.",
          "Analiz EPSG:5253 düzleminde, web gösterimi EPSG:4326'da yapılır.",
          "Nokta katmanlarında hesaplanan park uzaklığı yol ağı değil Öklid kuş uçuşu mesafesidir."
        ]
      },
      en: {
        answers: "Temporarily uploads user GeoJSON, CSV, zipped Shapefile or GPKG layers for styling, attribute preview, mahalle/H3 zonal summaries and Euclidean nearest-park distances.",
        steps: [
          "Drag and drop a file onto the panel or map, setting optional CRS or CSV coordinate columns.",
          "Style and toggle layers in Layers or inspect up to 200 rows in Attributes.",
          "Run mahalle/H3 zonal summaries or Euclidean park distance for point layers in the analysis tab."
        ],
        data: "User-uploaded files (up to 25 MB, 50,000 features) joined against mahalle/H3 units and parks (/api/v1/ext/importer/*).",
        limits: [
          "Uploads reside in temporary session storage (.local/uploads) and expire after 24 hours; source data is untouched.",
          "Spatial joins run in EPSG:5253; browser rendering uses EPSG:4326.",
          "Nearest-park distance for uploaded points is straight-line Euclidean, not network walking time."
        ]
      }
    },
    notes: {
      tr: {
        answers: "Katılımcı ve paydaşların harita üzerinde nokta, çizgi veya çokgen plan notları bırakmasını, yanıt ve destek oyu vermesini ve mahalle/H3 not yoğunluğunu görmesini sağlar.",
        steps: [
          "Nokta, Çizgi veya Çokgen seçerek haritada not konumunu çizin.",
          "Kategori, yazar adı ve not metnini girip isterseniz seçili portföye bağlayarak kaydedin.",
          "Mevcut notları kategoriye, duruma veya harita görünümüne göre süzün; yanıtlayıp destekleyin.",
          "Mahalle/H3 yoğunluğunu haritada açın veya GeoJSON/CSV ve SHA-256 zincir doğrulaması alın."
        ],
        data: "Yerel eklemeli olay günlüğü (.local/notes.json) (/api/v1/ext/notes/*).",
        limits: [
          "Plan notları katılımcı görüşleridir; bilimsel analiz ya da optimizasyon sonucu değildir.",
          "Her değişiklik önceki kaydın SHA-256 özetine bağlı eklemeli günlükte tutulur.",
          "Analitik CRS EPSG:5253, girdi ve harita gösterimi EPSG:4326'dır."
        ]
      },
      en: {
        answers: "Collects georeferenced point, line and polygon planning notes from workshops and stakeholders, with threaded replies, votes, status tracking and density overlays.",
        steps: [
          "Pick Point, Line or Polygon and draw the note geometry on the map.",
          "Choose a category, author label and text, optionally linking the active portfolio, then save.",
          "Filter notes by category, status or map extent, and add replies or support votes.",
          "Toggle mahalle/H3 density maps, verify the SHA-256 event chain or export GeoJSON/CSV."
        ],
        data: "Local append-only event log (.local/notes.json) (/api/v1/ext/notes/*).",
        limits: [
          "Notes record stakeholder and participant opinions rather than thesis or optimisation outputs.",
          "Every edit appends to a SHA-256 hash-chained log.",
          "Analytic operations use EPSG:5253 while map display and input use EPSG:4326."
        ]
      }
    },
    catalog: {
      tr: {
        answers: "Platformun kullandığı her veri setini tek listede gösterir: harita katmanları ve arkalarındaki dosyalar, tez nihai tf_* tabloları, Makale 01 kopyaları, yayımlanmış koşular, OGC koleksiyonları, araç çıktıları ve canlı OSM katmanları. Her kart kaynak ve atıf satırını, depoya göre yolu, boyutu, SHA-256 değerini, şemayı, okuyan araçları ve kökeni verir.",
        steps: [
          "Arama kutusuna ad, yol, araç ya da sahip yazın; tür düğmeleri ve kaynak listesiyle süzün, sütun başlıklarıyla sıralayın.",
          "Bir satıra tıklayın; kartta atıf, CRS, kayıt sayısı, SHA-256 denetimi ve alan şeması (boş paylarıyla) açılır.",
          "Haritada göster ile önizleme ekleyin, Öznitelik tablosu ile tabloyu açın ya da OGC dışa aktarımını ve CSV çıktılarını indirin.",
          "Köken ve okuyan araç çiplerine tıklayarak ilişkili veri setine ya da araca geçin; listenin tamamını CSV olarak indirin."
        ],
        data: "03_data_repository dosyaları ve manifestleri (copied_data_manifest*.csv, thesis_final_inputs.json), data/paper01/manifest.json, yayın manifesti, /api/v1/map/layers ve OGC koleksiyonları (/api/v1/ext/catalog/*).",
        limits: [
          "Katalog salt-okunurdur ve yalnız depoya göre yolları gösterir.",
          "DİRİ üzerinden aktarılan katmanlar İBB'ye atfedilir; OSM katmanları © OpenStreetMap katkıcıları (ODbL) olarak gösterilir.",
          "Büyük GeoJSON dosyalarında şema ilk 8 MB'tan örneklenir ve örneklem olarak etiketlenir; okunmayan kayıt sayısı Veri yok kalır.",
          "Okuyan araçlar kaynak kodun durağan taramasıdır; çalışma zamanı izlemesi değildir."
        ]
      },
      en: {
        answers: "Lists every dataset the platform uses in one place: map layers and the files behind them, thesis-final tf_* tables, Paper 01 copies, published runs, OGC collections, tool outputs and live OSM layers. Each card gives the source and attribution line, the repository-relative path, size, SHA-256, the schema, the tools that read it and its lineage.",
        steps: [
          "Type a name, path, tool or owner in the search box; filter with the kind buttons and the source list, sort with the column headers.",
          "Click a row; the card shows attribution, CRS, record count, the SHA-256 check and the field schema with null shares.",
          "Use Show on map for a preview, Attribute table to open the table, or download the OGC exports and CSV outputs.",
          "Click lineage and reader chips to move to the related dataset or tool; download the whole list as CSV."
        ],
        data: "03_data_repository files and manifests (copied_data_manifest*.csv, thesis_final_inputs.json), data/paper01/manifest.json, the publication manifest, /api/v1/map/layers and the OGC collections (/api/v1/ext/catalog/*).",
        limits: [
          "The catalogue is read-only and shows repository-relative paths only.",
          "Layers transferred through DİRİ are credited to İBB; OSM layers are shown as © OpenStreetMap contributors (ODbL).",
          "For large GeoJSON files the schema is sampled from the first 8 MB and labelled as a sample; an unread record count stays No data.",
          "Read-by is a static scan of the source code, not runtime tracing."
        ]
      }
    },
    plotsheet: {
      tr: {
        answers: "Harita görünümünü, bir ilçeyi, bir mahalleyi, yayımlanmış bir portföyün kapsamını ya da tüm FUR'u resmî kullanıma uygun, gerçek ölçekli vektör PDF paftaya dönüştürür (EPSG:5253, TUREF / TM27).",
        steps: [
          "Kapsamı seçin: harita görünümü (Geçerli görünümü kullan), ilçe, mahalle, portföy kapsamı ya da tüm FUR.",
          "Kâğıdı (A4, A3, A2), yönü ve ölçeği (1:1.000–1:50.000 ya da kapsama sığdır) seçin; bir paftanın kapladığı alan ve gerekirse pafta ağı haritada kesikli çerçeveyle görünür.",
          "Katmanları işaretleyin ve en çok bir tematik katman seçin (park alanı / kişi, hizmet payı değişimi, sağlamlık sınıfı); portföy katmanı ve hakkaniyet tematiği için Karar Odası'nda bir çözüm seçin.",
          "Ön izlemeye bakın, ardından PDF indirin. Tek paftaya sığmayan kapsam dizin sayfası ve en çok 30 paftalık bir iş olarak hazırlanır."
        ],
        data: "Mahalle ve ilçe sınırları, park envanteri, bina ve yol katmanları (İBB verisi); aday havuzu ve tematik katmanlar Standartlar, Hakkaniyet ve Sağlamlık araçlarından (/api/v1/ext/plotsheet/*).",
        limits: [
          "Ölçek grid ölçeğidir: 100 m zemin kâğıtta 100/ölçek m'dir; PDF %100 (gerçek boyut) yazdırılmalıdır.",
          "Binalar yalnız 1:5.000 ve daha büyük ölçekte, hiyerarşi 4–5 yolları 1:25.000 ve daha büyük ölçekte çizilir.",
          "Analitik katmanlı paftalar Keşifsel · tez sonucu değil satırını taşır; eksik değer taralı Veri yok olarak çizilir, 0 yazılmaz.",
          "Aynı anda en çok iki pafta işi kuyrukta ya da çalışıyor olabilir."
        ]
      },
      en: {
        answers: "Turns the map view, a district, a neighbourhood, the extent of a published portfolio or the whole FUR into a true-scale vector PDF map sheet for official use (EPSG:5253, TUREF / TM27).",
        steps: [
          "Choose the extent: map view (Use current view), district, neighbourhood, portfolio extent or the whole FUR.",
          "Choose the paper (A4, A3, A2), orientation and scale (1:1,000–1:50,000 or fit to extent); the area one sheet covers, and the sheet grid when needed, appear on the map as a dashed frame.",
          "Tick the layers and at most one thematic layer (park area per person, change in served share, robustness class); the portfolio layer and the equity layer need a solution chosen in the Decision Room.",
          "Check the preview, then download the PDF. An extent that does not fit one sheet is built as an index page plus at most 30 sheets in a job."
        ],
        data: "Neighbourhood and district boundaries, park inventory, building and road layers (İBB data); the candidate pool and thematic layers from the Standards, Equity and Robustness tools (/api/v1/ext/plotsheet/*).",
        limits: [
          "The scale is the grid scale: 100 m on the ground is 100/scale m on paper; print the PDF at 100% (actual size).",
          "Buildings are drawn only at 1:5,000 and larger scales, hierarchy 4–5 roads at 1:25,000 and larger scales.",
          "Sheets with analytic layers carry the line Exploratory · not a thesis result; a missing value is hatched as No data, never written as 0.",
          "At most two sheet jobs can be queued or running at the same time."
        ]
      }
    },
    cockpit: {
      tr: {
        answers: "Mevcut FUR durumunu, Pareto cephe aralıklarını, sağlamlık özetini, gündelik–afet ikili rolünü ve seçili portföyün hakkaniyet, standart ve etaplama özetini tek ekranda toplar.",
        steps: [
          "Üstten Gündelik veya Afet kipini seçin.",
          "Mevcut durum, cephe, sağlamlık, ikili rol ve ilçe grafiklerini inceleyin; kutulardaki bağlantılarla ayrıntı aracına geçin.",
          "Karar Odası'ndan bir portföy seçildiğinde portföy özet kartlarını ve beşli grafiğini görün.",
          "İsterseniz tüm panoyu çok sayfalı Excel çalışma kitabı (.xlsx) olarak indirin."
        ],
        data: "Yayımlanmış koşular ile equity, robust, standards ve phasing motorlarının çıktıları (/api/v1/ext/cockpit/*).",
        limits: [
          "Yeni optimizasyon yapmaz ve diz noktası ya da tercih edilen çözüm seçmez.",
          "Bir kutunun verisi yoksa Veri yok ve nedeni gösterilir, sıfır yazılmaz.",
          "Etaplama kutusu sabit olarak sağlamlık kuralını ve 3 eşit bütçeli etabı kullanır."
        ]
      },
      en: {
        answers: "Brings together FUR status quo, Pareto front ranges, robustness summary, daily–disaster dual role and the selected portfolio's equity, standards and phasing summary on one screen.",
        steps: [
          "Choose Daily or Disaster mode at the top.",
          "Inspect status quo, front, robustness, dual-role and district charts, clicking tile links to open detailed tools.",
          "When a portfolio is active, examine its front percentile radar and equity/standards/phasing tiles.",
          "Export the whole summary as a multi-sheet Excel workbook (.xlsx)."
        ],
        data: "Published runs aggregated via the equity, robust, standards and phasing engines (/api/v1/ext/cockpit/*).",
        limits: [
          "Performs no new optimisation and never picks a knee or preferred solution.",
          "Unavailable tiles show No data with a reason rather than zero.",
          "The portfolio phasing tile uses the robustness rule with 3 equal budget phases."
        ]
      }
    },
    feasible: {
      tr: {
        answers: "Seçili portföyün adaylarında denetim sınıfı, mülkiyet kanıtı, uygulama aracı, senaryo bayrakları ve maliyet vekili bileşenlerinin ne kadar yer tuttuğunu gösterir ve bunu aynı cephenin geri kalanıyla karşılaştırır.",
        steps: [
          "Koşuyu ve çözümü seçin ya da Karar Odası'ndan bir portföy yayınlayın.",
          "Özet sekmesinde kanıt sınıflarını, mülkiyet, denetim, araç ve bayrak tablolarını okuyun; haritada adaya tıklayarak kartını açın.",
          "Cephe ile sekmesinde portföyün değerlerini cephe medyanı ve %10–%90 aralığıyla karşılaştırın.",
          "İnceleme listesini ve ilçe tablosunu inceleyip CSV ya da Excel olarak indirin."
        ],
        data: "tf_candidates (denetim, mülkiyet, uygulama aracı, bayraklar, q_dev, q_acq, q_clear) ve koşu sözleşmesinin maliyet modeli ile kısıt denetimi (/api/v1/ext/feasible/*).",
        limits: [
          "Sınıf bir kanıt özetidir, aday hakkında hüküm vermez; yalnız neyin incelenmesi gerektiğini gösterir.",
          "Uygulama aracı R1–R5 kurallarıyla türetilmiş bir sınıflamadır, hukuki tespit değildir.",
          "Maliyet vekili göreli ve kalibre edilmemiş bir birimdir (RCU)."
        ]
      },
      en: {
        answers: "Shows how much of the selected portfolio rests on each audit class, ownership evidence, implementation instrument, scenario flag and cost-proxy component, and compares it with the rest of the same front.",
        steps: [
          "Pick the run and solution, or broadcast a portfolio from the Decision Room.",
          "Read the evidence classes and the ownership, audit, instrument and flag tables in Summary; click a candidate on the map for its card.",
          "Compare the portfolio with the front median and 10–90% range in Against the front.",
          "Review the list and district table, and download the list as CSV or Excel."
        ],
        data: "tf_candidates (audit, ownership, instrument, flags, q_dev, q_acq, q_clear) and the run contract's cost model and constraint audit (/api/v1/ext/feasible/*).",
        limits: [
          "The class summarises evidence and passes no judgement on a candidate; it only shows what needs review.",
          "The implementation instrument is a classification derived by rules R1–R5, not a legal determination.",
          "The cost proxy is a relative, uncalibrated unit (RCU)."
        ]
      }
    },
    bundle: {
      tr: {
        answers: "Seçili portföy için karar dosyasını, panoyu, GeoPackage katmanlarını, etaplamayı ve isteğe bağlı ilçe atlaslarını tek bir ZIP teslim paketinde toplar.",
        steps: [
          "Karar Odası'ndan bir portföy seçin ya da koşu ve çözümü elle girin.",
          "Dosya dilini seçin; isterseniz ilçe atlaslarını ve İngilizce README dosyasını ekleyin.",
          "Paketi başlatın; ilerlemeyi izleyin, gerekirse iptal edin.",
          "ZIP dosyasını indirip MANIFEST.json içindeki SHA-256 özetleriyle dosyaları doğrulayın."
        ],
        data: "Karar Dosyası, Karar Panosu, OGC GeoPackage dışa aktarımı ve Etaplama çıktıları (/api/v1/ext/bundle/*).",
        limits: [
          "Paket yeni hesap yapmaz; öteki araçların çıktılarını bir araya getirir.",
          "README dosyası iddia sınırını yazar: keşifsel çıktılar tez sonucu değildir.",
          "Büyük paketler arka planda üretilir ve birkaç dakika sürebilir."
        ]
      },
      en: {
        answers: "Collects the decision dossier, cockpit workbook, GeoPackage layers, phasing and optional district atlases of the selected portfolio into one ZIP delivery package.",
        steps: [
          "Pick a portfolio in the Decision Room or type the run and solution.",
          "Choose the file language and optionally add the district atlases and an English README.",
          "Start the build; follow the progress and cancel if needed.",
          "Download the ZIP and check every file against the SHA-256 digests in MANIFEST.json."
        ],
        data: "Outputs of the Decision Dossier, Cockpit, OGC GeoPackage export and Phasing tools (/api/v1/ext/bundle/*).",
        limits: [
          "The package computes nothing new; it gathers the outputs of other tools.",
          "The README states the claim boundary: exploratory outputs are not thesis results.",
          "Large packages are built in the background and can take a few minutes."
        ]
      }
    },
    crowding: {
      tr: {
        answers: "Yayımlanmış tahsise göre her parka atanan nüfusu modelin kullandığı kapasiteyle karşılaştırır: doluluk oranı, dolu parklar ve portföyün mevcut duruma göre yükü nasıl değiştirdiği.",
        steps: [
          "Tahsis dosyası olan bir koşu ve çözüm seçin.",
          "Haritada parkları doluluk sınıfına göre okuyun ve bir parka tıklayarak önce/sonra değerlerini görün.",
          "Dolu parklar ve mahalle payı tablolarını inceleyin.",
          "Sonuçları CSV olarak indirin."
        ],
        data: "SHA-256 doğrulanmış tahsis parquet dosyaları, tf_facilities_existing(_daily) ve tf_candidates kapasite sütunları (/api/v1/ext/crowding/*).",
        limits: [
          "Atanan kişi modelin kapasite kısıtlı atamasıdır; gözlenen ziyaretçi sayısı değildir.",
          "Kapasitesi eksik ya da sıfır olan tesisin doluluk oranı Veri yok kalır.",
          "Önce, aynı koşunun S0000 mevcut durum çözümüdür; yeniden atama yapılmaz."
        ]
      },
      en: {
        answers: "Compares the population the published allocation assigns to each park with the capacity the model used: load ratio, full parks and how the portfolio changes the load against the status quo.",
        steps: [
          "Pick a run and solution that has an allocation file.",
          "Read the parks on the map by load class and click one for its before/after values.",
          "Review the full-park and neighbourhood-share tables.",
          "Download the results as CSV."
        ],
        data: "SHA-256 verified allocation parquet files, tf_facilities_existing(_daily) and the tf_candidates capacity columns (/api/v1/ext/crowding/*).",
        limits: [
          "Assigned persons are the model's capacity-constrained assignment, not observed visitor counts.",
          "Facilities with missing or zero capacity keep a No data load ratio.",
          "Before is the run's own S0000 status quo; nothing is re-assigned."
        ]
      }
    },
    budget: {
      tr: {
        answers: "Yayımlanmış bir cephede göreli maliyet bütçesi (Q) arttıkça U, C, R ve hizmet alan kişi değerlerinden hangisine ulaşılabildiğini basamak eğrisi olarak gösterir; marjinal getiriyi, getirinin azaldığı bütçe dilimlerini ve bütçe duyarlılığı koşularıyla farkı okur.",
        steps: [
          "Yayımlanmış bir koşu seçin; gösterilecek değeri (U, C, R ya da hizmet alan kişi) belirleyin.",
          "Eğride bir noktaya tıklayın; o bütçede değeri sağlayan çözümün kartı açılır ve portföy haritada gösterilebilir.",
          "Marjinal getiri grafiğinde dilim getirisini, kayan ortalamayı ve başlangıç getirisinin %10'u eşiğini okuyun.",
          "İsterseniz Bütçe %5 ve Bütçe %20 duyarlılık koşularının eğrilerini aynı ızgarada açın.",
          "Bütçe sorusu kutusuna bir bütçe yazıp bütçe içindeki çözümleri ve +%10 bütçenin ne eklediğini görün; eğriyi CSV olarak indirin."
        ],
        data: "Yayımlanmış koşunun baskın olmayan çözümleri ve amaç yönleri (koşu sözleşmesi), sözleşmedeki served alanı ve varsa bütçe duyarlılığı koşuları (/api/v1/ext/budget/*).",
        limits: [
          "Yeni çözüm üretilmez, optimizasyon yeniden çalıştırılmaz; her değer cephedeki çözümler arasından bir seçimdir.",
          "Q göreli bir uygulama maliyeti göstergesidir (relative_proxy_only); TL değildir.",
          "Getiri azalma bölgesi betimleyici bir ayrımdır; bir bütçe önerisi değildir ve hiçbir bütçe ya da çözüm öne çıkarılmaz.",
          "Hizmet alan kişi değeri sözleşmede yoksa Veri yok gösterilir; eksik değer sıfırla doldurulmaz."
        ]
      },
      en: {
        answers: "Shows, as a step curve over a published front, which U, C, R and persons-served values are attainable as the relative cost budget (Q) grows; reads marginal returns, the budget ranges where returns fall off and the difference against the budget sensitivity runs.",
        steps: [
          "Pick a published run and the value to show (U, C, R or persons served).",
          "Click a point on the curve; the card of the solution that attains the value at that budget opens and its portfolio can be shown on the map.",
          "Read the segment return, the moving-average return and the 10% of initial return threshold in the marginal return chart.",
          "Optionally overlay the Budget 5% and Budget 20% sensitivity runs on the same grid.",
          "Type a budget in Budget question to list the solutions within it and what a 10% larger budget adds; download the curve as CSV."
        ],
        data: "Nondominated solutions and objective senses of the published run (run contract), the contract's served field and any budget sensitivity runs (/api/v1/ext/budget/*).",
        limits: [
          "No new solution is generated and nothing is re-optimised; every value is a selection among the front's solutions.",
          "Q is a relative implementation-cost proxy (relative_proxy_only), not Turkish lira.",
          "The diminishing-return zone is descriptive; it is not a budget recommendation and no budget or solution is singled out.",
          "Persons served shows No data when the contract lacks it; missing values are never zero-filled."
        ]
      }
    },
    flows: {
      tr: {
        answers: "Modelin kapasite kısıtlı atamasını mahalleden parka düz istek çizgileri olarak, mevcut durumda (S0000) ve yayımlanmış bir portföyden sonra gösterir; hizmet dışı kalan nüfusu da mahalle düzeyinde verir.",
        steps: [
          "Düğüm düzeyi tahsis dosyası olan bir koşu ve portföy seçin ya da Karar Odası'ndan gelen portföyü kullanın.",
          "Çizgi kipini (Tümü, Yalnız yeni parklar, S0000'a göre değişenler) ve Önce ya da Sonra görünümünü seçin.",
          "En az akış ve en çok çizgi sınırlarını ayarlayın; çizilen çizgiler haritanın görünüm kutusuyla da sınırlanır.",
          "Bir çizgiye, parka ya da mahalleye tıklayarak kartını açın: park hizmet alanını gölgeler, mahalle atandığı parkları ve hizmet dışı payı gösterir.",
          "Hizmet dışı talep katmanını açın ve çizgileri CSV olarak indirin."
        ],
        data: "SHA-256 doğrulanmış tahsis parquet dosyası (demand_id, facility_id, flow, cost), tf_demand_nodes (d_n, unit_id, connector_s_mean), tesis konumları (tf_facilities_existing(_daily), tf_candidates), eşik ayrımı için N0/N1 OD matrisi ve a01 mahalle katmanı (/api/v1/ext/flows/*).",
        limits: [
          "Çizgiler düz istek çizgisidir, ağ üzerindeki yol değildir; gösterilen model atamasıdır, gözlenen park kullanımı değildir.",
          "Süre, bağlantı süresi dahil akış ağırlıklı ağ maliyetidir; değişim yalnız ±0,5 kişinin üstünde sayılır.",
          "Hizmet dışı nüfus d_n − min(Σflow, d_n) olarak hesaplanır ve kapasite ile eşik (OD + bağlantı ≤ 600 sn gündelik, 900 sn afet) payına ayrılır; kural tahsisi yeniden üretemezse ayrım Veri yok gösterilir.",
          "Tahsis eşiğin ötesine atama yapmadığı için 10 ve 15 dk üstü paylar yapı gereği sıfırdır."
        ]
      },
      en: {
        answers: "Shows the model's capacity-limited assignment from neighbourhood to park as straight desire lines, for the status quo (S0000) and after a published portfolio, together with the unserved residents per neighbourhood.",
        steps: [
          "Pick a run with a node-level allocation file and a portfolio, or use the portfolio sent from the Decision Room.",
          "Choose the line mode (All, New parks only, Changed against S0000) and the Before or After view.",
          "Set the minimum flow and maximum line count; drawn lines are also limited by the map's view box.",
          "Click a line, park or neighbourhood for its card: a park shades its catchment, a neighbourhood lists its parks and unserved share.",
          "Turn on the unserved demand layer and download the lines as CSV."
        ],
        data: "SHA-256 verified allocation parquet (demand_id, facility_id, flow, cost), tf_demand_nodes (d_n, unit_id, connector_s_mean), facility locations (tf_facilities_existing(_daily), tf_candidates), the N0/N1 OD matrix for the threshold split and the a01 neighbourhood layer (/api/v1/ext/flows/*).",
        limits: [
          "Lines are straight desire lines, not network paths; they show the model's assignment, not observed park use.",
          "Time is the flow-weighted network cost including the connector; a change counts only above ±0.5 persons.",
          "Unserved residents are d_n − min(Σflow, d_n), split into capacity and threshold shares (OD + connector ≤ 600 s daily, 900 s disaster); the split shows No data when the rule does not reproduce the allocation.",
          "Shares beyond 10 and 15 min are zero by construction because the allocation never assigns beyond the threshold."
        ]
      }
    },
    front3d: {
      tr: {
        answers: "Yayımlanmış cepheyi üç boyutta gösterir: dört amaçtan (U, C, R, Q) seçilen üçü x, y ve z eksenlerinde, renk dördüncü amaçla ya da müdahale sayılarıyla, nokta boyutu hizmet alan kişiyle belirlenir.",
        steps: [
          "Bir koşu seçin ve x, y, z eksenlerine üç farklı amaç atayın.",
          "Rengi dördüncü amaca, yeni park ya da iyileştirme sayısına ya da bir adayı içeren çözümlere göre ayarlayın; boyutu hizmet alan kişi ya da sabit seçin.",
          "Sürükleyerek döndürün, tekerlekle yakınlaşın; hazır görünümlerle (eğik, üstten, yandan) cepheyi farklı açılardan okuyun.",
          "İsterseniz taban modelleri ve öteki kipin bu kipte değerlendirilmiş cephesini açın.",
          "Bir noktanın üzerine gelip değerlerini okuyun; tıklayınca o portföy öteki araçlara gönderilir. Görünümü PNG olarak alın."
        ],
        data: "Yayımlanmış koşunun cephesi, amaç birimleri ve yönleri (koşu sözleşmesi), yayımlanmış tahsisten hizmet alan kişi ve taban modeller (/api/v1/ext/front3d/*, /api/v1/ext/decide/runs, /api/v1/ext/decide/baselines).",
        limits: [
          "Hiçbir çözüm etiketlenmez, sıralanmaz ya da öne çıkarılmaz; ideal nokta her amacın en küçük değeridir, tek bir çözüm değildir.",
          "Her eksen cephedeki en küçük değerden en büyüğe uzanır; eksenler arası ölçek karşılaştırılamaz.",
          "Hizmet alan kişi yalnız tahsisi yayımlanmış çözümlerde vardır; ötekiler sabit boyutta çizilir.",
          "WebGL gerektirir; açılamazsa cephe çizilmez."
        ]
      },
      en: {
        answers: "Shows a published front in three dimensions: three of the four objectives (U, C, R, Q) on the x, y and z axes, colour by the fourth objective or by intervention counts, and point size by persons served.",
        steps: [
          "Pick a run and assign three different objectives to the x, y and z axes.",
          "Colour by the fourth objective, by the number of new parks or upgrades, or by the solutions that contain a candidate; size by persons served or fixed.",
          "Drag to rotate and scroll to zoom; read the front from different angles with the preset views (oblique, top, side).",
          "Optionally overlay the baseline models and the other mode's front evaluated in this mode.",
          "Hover a point to read its values; a click sends that portfolio to the other tools. Save the view as PNG."
        ],
        data: "Front, objective units and senses of the published run (run contract), persons served from the published allocation and the baseline models (/api/v1/ext/front3d/*, /api/v1/ext/decide/runs, /api/v1/ext/decide/baselines).",
        limits: [
          "No solution is labelled, ranked or singled out; the ideal point is each objective's smallest value, not a single solution.",
          "Each axis runs from the front's minimum to its maximum; scales are not comparable across axes.",
          "Persons served exists only for solutions with a published allocation; the others are drawn at a fixed size.",
          "Requires WebGL; without it the front is not drawn."
        ]
      }
    },
    site3d: {
      tr: {
        answers: "Bir aday ya da mevcut park çevresindeki binaları yüksekliğiyle, yolları ve parkları üç boyutta gösterir; seçilen tarih ve saatteki güneş konumuna göre gölgeleri çizer ve alanın gölge payını okur.",
        steps: [
          "Bir aday (CRE, UPG, PRO) ya da park (OS) kimliği girin, haritadaki seçimi kullanın ya da Karar Odası'ndan bir portföy gönderip müdahaleler arasında ileri geri geçin.",
          "Yarıçapı (100–500 m), tarihi (21 Mart, 21 Haziran, 25 Temmuz, 21 Aralık) ve saati seçin.",
          "Sürükleyerek döndürün, Shift ya da sağ tıkla kaydırın, tekerlekle yakınlaşın.",
          "Yüksekliği eksik binalar için isterseniz 3 m varsayımını açın.",
          "Güneş yönünü, yüksekliğini ve alanın gölge payını okuyun; görünümü PNG olarak alın."
        ],
        data: "İBB bina katmanı (taban izi ve b_height), aday ve park poligonları ile yarıçap içindeki yol eksenleri; güneş konumu NOAA/Meeus hesabıyla bulunur, gölge payı Gölge ve Güneş aracından okunur (/api/v1/ext/site3d/scene, /api/v1/ext/shade/analyze).",
        limits: [
          "Görünüm keşifseldir; hiçbir şey sıralanmaz.",
          "Yüksekliği olmayan bina varsayım kapalıyken yalnız taban izi olarak çizilir; varsayım açıkken 3 m etiketiyle gösterilir.",
          "Sahne en çok 6.000 bina parçası çizer; daha kalabalık çevrede yarıçap küçültülür ya da en yakın binalar gösterilir.",
          "Gölge payı tam saat hesabıdır; buçuklu saatlerde bir önceki tam saat gösterilir. Güneş alçaktayken gölge çizilmez; WebGL gerekir."
        ]
      },
      en: {
        answers: "Shows the buildings with their heights, roads and parks around one candidate or existing park in three dimensions; casts shadows from the sun position of the chosen date and time and reads the site's shaded share.",
        steps: [
          "Type a candidate (CRE, UPG, PRO) or park (OS) id, use the map selection, or send a portfolio from the Decision Room and step through its interventions.",
          "Choose the radius (100–500 m), the date (21 March, 21 June, 25 July, 21 December) and the time.",
          "Drag to rotate, Shift or right-drag to pan, scroll to zoom.",
          "Optionally turn on the 3 m assumption for buildings without a height.",
          "Read the sun azimuth and elevation and the site's shaded share; save the view as PNG."
        ],
        data: "İBB building layer (footprint and b_height), candidate and park polygons and road centrelines within the radius; the sun position follows NOAA/Meeus and the shaded share is read from Shade and Sun (/api/v1/ext/site3d/scene, /api/v1/ext/shade/analyze).",
        limits: [
          "The view is exploratory; nothing is ranked.",
          "Buildings without a height are drawn as footprints only unless the assumption is on; then they carry a 3 m label.",
          "The scene draws at most 6,000 building parts; in denser areas reduce the radius or show the nearest buildings.",
          "The shaded share is computed on the hour; half-hours show the previous full hour. No shadows are cast when the sun is low; WebGL is required."
        ]
      }
    },
    deck: {
      tr: {
        answers: "Aynı koşudan en çok üç portföy için toplantılarda kullanılacak, düzenlenebilir 16:9 bir PowerPoint destesi hazırlar: mevcut durum, cephe, portföy haritaları, sağlamlık, hakkaniyet, bütçe–kazanç, etaplama, uygulanabilirlik ve yöntem sınırları.",
        steps: [
          "Yayımlanmış bir koşu seçin.",
          "En çok üç portföy kimliği yazın ya da Karar Odası'ndan gelen portföylerin boş yuvalara eklenmesini bekleyin.",
          "Destenin dilini (TR ya da EN) seçin.",
          "PPTX indir'e tıklayın; dosya hazırlanınca slayt sayısı ve varsa kurulamayan bölümler bildirilir.",
          "Desteyi PowerPoint ya da LibreOffice'te açıp düzenleyin; her slaytın konuşmacı notunda sayıların kaynağı yazılıdır."
        ],
        data: "Yayımlanmış koşu sözleşmesi ile Karar Dosyası, Karar Panosu, Bütçe–Kazanç Eğrisi, Sağlamlık Atlası, Hakkaniyet Etkisi, Etaplama ve Uygulanabilirlik motorları (/api/v1/ext/deck/*).",
        limits: [
          "Deste yeni hesap yapmaz ve portföyleri sıralamaz; hiçbir çözüm öne çıkarılmaz.",
          "Cephe bir Pareto yaklaşımıdır; Q göreli maliyet göstergesidir, TL değildir.",
          "Tahsis dosyası yayımlanmamış portföylerin hakkaniyet değerleri Veri yok yazılır.",
          "Kurulamayan bir slayt desteyi durdurmaz; o slaytta nedeni yazılır."
        ]
      },
      en: {
        answers: "Prepares an editable 16:9 PowerPoint deck for meetings about up to three portfolios of the same run: status quo, front, portfolio maps, robustness, equity, budget and benefit, phasing, implementability and method limits.",
        steps: [
          "Pick a published run.",
          "Type up to three portfolio ids, or let portfolios sent from the Decision Room fill the free slots.",
          "Choose the deck language (TR or EN).",
          "Click Download PPTX; when the file is ready the slide count and any sections not built are reported.",
          "Open and edit the deck in PowerPoint or LibreOffice; each slide's speaker notes name the sources of its numbers."
        ],
        data: "The published run contract and the Decision Dossier, Decision Cockpit, Budget–Benefit Curve, Robustness Atlas, Equity Impact, Phasing and Implementability engines (/api/v1/ext/deck/*).",
        limits: [
          "The deck computes nothing new and does not rank portfolios; no solution is singled out.",
          "The front is a Pareto approximation; Q is a relative cost proxy, not Turkish lira.",
          "Equity values of portfolios without a published allocation file print No data.",
          "A slide that cannot be built does not stop the deck; the slide states the reason."
        ]
      }
    },
    offline: {
      tr: {
        answers: "Seçilen 1–3 portföy için internet bağlantısı olmadan, diskten ya da e-posta ekinden açılan tek bir HTML pano dosyası üretir: harita, portföy karşılaştırması, cephe grafiği, hakkaniyet özeti, iddia sınırı ve köken bilgisi dosyanın içindedir.",
        steps: [
          "Bir koşu seçin.",
          "En çok üç portföy kimliği girin ya da Karar Odası'ndan gelen portföyün boş yuvaya eklenmesini bekleyin.",
          "Dosyanın açılış dilini (Türkçe ya da İngilizce) seçin.",
          "HTML indir'e tıklayın ve dosyayı paylaşın; açan kişinin ağ bağlantısına ya da platforma ihtiyacı yoktur."
        ],
        data: "Yayımlanmış koşu sözleşmesi, a01 mahalle ve ilçe sınırları, park envanteri, tf_candidates aday geometrileri, Sağlamlık Atlası sınıfları ve tahsisi yayımlanmış çözümler için Hakkaniyet Etkisi özeti; MapLibre GL JS ve ECharts dosyanın içine gömülür (/api/v1/ext/offline/*).",
        limits: [
          "Harita altlık karo içermez; yalnız sınırlar, parklar ve adaylar çizilir.",
          "Geometriler dosya boyutu için sadeleştirilir; dosya sınırı 15 MB'dir.",
          "Hakkaniyet özeti yalnız tahsis dosyası yayımlanmış çözümlerde vardır; diğerlerinde Veri yok yazılır.",
          "Pano keşifseldir; portföyleri sıralamaz ve hiçbirini öne çıkarmaz."
        ]
      },
      en: {
        answers: "Builds one HTML dashboard file for 1–3 chosen portfolios that opens without an internet connection, from disk or an e-mail attachment: the map, portfolio comparison, front chart, equity summary, claim boundary and provenance are all inside the file.",
        steps: [
          "Pick a run.",
          "Enter up to three portfolio ids, or let the portfolio sent from the Decision Room fill a free slot.",
          "Choose the language the file opens in (Turkish or English).",
          "Click Download HTML and share the file; whoever opens it needs neither a network connection nor the platform."
        ],
        data: "The published run contract, a01 neighbourhood and district boundaries, the park inventory, tf_candidates geometries, Robustness Atlas classes and the Equity Impact summary for solutions with a published allocation; MapLibre GL JS and ECharts are embedded in the file (/api/v1/ext/offline/*).",
        limits: [
          "The map has no basemap tiles; only boundaries, parks and candidates are drawn.",
          "Geometries are simplified to keep the file small; the file limit is 15 MB.",
          "The equity summary exists only for solutions with a published allocation file; the others print No data.",
          "The dashboard is exploratory; it does not rank portfolios and singles none out."
        ]
      }
    },
    monitor: {
      tr: {
        answers: "Kabul edilen bir portföyün uygulamasını izler: her müdahalenin durumu (planlandı, proje, ihale, yapımda, tamamlandı, askıya alındı, iptal), planlanan ve gerçekleşen tarihleri, sorumlu birimi, gerçekleşen maliyeti, notları ve bağlantıları tek planda tutulur; ilerleme, gecikme ve etap takvimi buradan okunur.",
        steps: [
          "Yeni plan sekmesinde yayımlanmış koşuyu ve çözümü seçin ya da Karar Odası'ndan gelen portföyün forma aktarılmasını bekleyin; isterseniz etaplama kuralını, etap sayısını, başlangıç tarihini ve etap süresini girin.",
          "Müdahaleler sekmesinde durumu satır içinden değiştirin; bir satıra tıklayıp tarihleri, sorumlu birimi, gerçekleşen maliyeti, notu ve bağlantıları düzenleyin, değişiklik geçmişini okuyun.",
          "İlerleme sekmesinde durum dağılımını, etap ilerlemesini, geciken müdahaleleri ve plan ile gerçekleşen karşılaştırmasını izleyin; Takvim sekmesinde etapları ve müdahaleleri zaman çizelgesinde görün.",
          "Planı CSV, Excel ya da GeoJSON olarak indirin; olay zincirini doğrulayın."
        ],
        data: "Yayımlanmış koşu sözleşmesindeki portföy, Etaplama motoru, tf_candidates aday geometrileri ve yayımlanmış yaya OD'si; izleme kayıtları yerel .local/monitor.json olay günlüğünde (/api/v1/ext/monitor/*).",
        limits: [
          "Gerçekleşen maliyet kullanıcının girdiği tutardır; modelin birimsiz bağıl maliyet vekiliyle toplanmaz ve karşılaştırılmaz.",
          "Plan ile gerçekleşen karşılaştırmasındaki kişi sayıları yalnız tamamlanan müdahaleler için yayımlanmış yaya OD'sinden hesaplanan keşifsel beklentidir; ölçülmüş kullanım değildir.",
          "Geciken müdahale: planlanan bitişi bugünden önce olan, tamamlanmamış ve iptal edilmemiş müdahale.",
          "Bağlantılar yalnız adres olarak saklanır, açılmaz ve indirilmez. En çok 20 etkin plan ve plan başına 500 müdahale tutulur; silinen planın geçmişi günlükte kalır."
        ]
      },
      en: {
        answers: "Tracks the implementation of an adopted portfolio: each intervention's status (planned, design, tender, under construction, completed, suspended, cancelled), planned and actual dates, responsible unit, realised cost, notes and links are kept in one plan; progress, delays and the phase schedule are read here.",
        steps: [
          "In the New plan tab pick a published run and solution, or let the portfolio sent from the Decision Room fill the form; optionally set a phasing rule, the number of phases, a start date and the phase length.",
          "In the Interventions tab change the status inline; click a row to edit dates, responsible unit, realised cost, note and links, and to read the change history.",
          "Follow the status mix, phase progress, overdue interventions and the plan vs actual comparison in the Progress tab; see phases and interventions on the Timeline tab.",
          "Download the plan as CSV, Excel or GeoJSON; verify the event chain."
        ],
        data: "The portfolio of the published run contract, the Phasing engine, tf_candidates geometries and the published walking OD; monitoring records in the local .local/monitor.json event log (/api/v1/ext/monitor/*).",
        limits: [
          "The realised cost is the amount the user enters; it is never added to or compared with the model's unitless relative cost proxy.",
          "Person counts in the plan vs actual comparison are an exploratory expectation from the published walking OD for completed interventions only; they are not measured use.",
          "Overdue intervention: planned end before today, not completed and not cancelled.",
          "Links are stored as addresses only and are never opened or downloaded. At most 20 active plans and 500 interventions per plan are kept; a deleted plan's history stays in the log."
        ]
      }
    },
    evidence: {
      tr: {
        answers: "Yayımlanmış her koşunun nasıl üretildiğini ve denetlendiğini gösterir: sözleşmedeki kalite kapıları, sözleşmenin beyanı ile platformun nihai sonuç kararı, girdilerden araçlara uzanan köken, koşu kartı, kuşaklara göre hiperhacim ve yayımlanmış dosyaların bütünlük denetimi.",
        steps: [
          "Kapı matrisi sekmesinde koşu türünü süzün; her koşunun kapı durumunu ve geçmeyen kapıların sözleşmedeki iletilerini okuyun, matrisi CSV olarak indirin.",
          "Köken sekmesinde girdi dosyalarından temel, duyarlılık ve doğrulama koşularına, oradan birleşik koşulara ve bunları okuyan araçlara uzanan zinciri izleyin.",
          "Koşu kartı sekmesinde bir koşu seçip kod sürümünü, ortamı, NSGA-II ayarlarını, tohumları, belirlenimcilik ve MIP eşdeğerliği bloklarını inceleyin.",
          "Aynı kartta kuşaklara göre hiperhacim grafiğine ve yayımlanmış dosyaların SHA-256 bütünlük denetimine bakın."
        ],
        data: "Yayımlanmış koşu sözleşmeleri (result_contract.json), yayın manifesti ve sözleşmelerin yanındaki dosyalar, hv_by_generation.csv; nihai sonuç kararı engine.final_runs.readiness ile okunur (/api/v1/ext/evidence/*).",
        limits: [
          "Yalnız okur; koşu, kapı ya da etiket yeniden hesaplanmaz.",
          "Kapı başlıkları ve iletileri sözleşmeden olduğu gibi aktarılır; sözleşmede olmayan kapı raporlanmamış gösterilir, geçti sayılmaz.",
          "Sözleşmenin beyanı ile platformun etkin kararı ayrı gösterilir; ikisi farklı olabilir.",
          "Bütünlük denetimi dosyaları manifestteki SHA-256 değerleriyle karşılaştırır; dosyaları değiştirmez."
        ]
      },
      en: {
        answers: "Shows how every published run was produced and checked: the quality gates in its contract, the contract's own claim against the platform's final-result decision, the lineage from inputs to tools, the run card, hypervolume by generation and an integrity check of the published files.",
        steps: [
          "In Gate matrix, filter by run kind; read each run's gate status and the failing gates' messages from the contract, and download the matrix as CSV.",
          "In Lineage, follow the chain from input files to base, sensitivity and validation runs, then to assembled runs and the tools that read them.",
          "In Run card, pick a run and review the code revision, environment, NSGA-II settings, seeds and the determinism and MIP-equivalence blocks.",
          "On the same card, look at the hypervolume-by-generation chart and the SHA-256 integrity check of the published files."
        ],
        data: "Published run contracts (result_contract.json), the publish manifest and the files next to the contracts, hv_by_generation.csv; the final-result decision is read with engine.final_runs.readiness (/api/v1/ext/evidence/*).",
        limits: [
          "Read-only; no run, gate or label is recomputed.",
          "Gate titles and messages are quoted from the contract; a gate missing from the contract shows as not reported and never counts as passed.",
          "The contract's claim and the platform's effective decision are shown separately and can differ.",
          "The integrity check compares files with the SHA-256 values in the manifest; it never changes them."
        ]
      }
    },
    districts: {
      tr: {
        answers: "FUR'un 11 ilçesini yan yana gösterir: nüfus, park m²/kişi (MPYY 10), 5 ve 10 dakikalık yürüyüş payları, afet toplanma alanı m²/kişi (AFAD 1,5), model atamasında hizmet alan pay ve dolu parklara atanan sakin payı, seçili portföyün müdahale sayısı ve maliyet vekili payı, ilçedeki adayların sağlamlık sınıfları ve uygulanabilirlik kanıt sayıları; mevcut durum ve isteğe bağlı olarak portföy sonrası.",
        steps: [
          "Bir koşu ve tahsis dosyası yayımlanmış bir portföy seçin ya da Karar Odası'ndan gelen portföyü kullanın; koşu seçmezseniz yalnız standart göstergeleri görürsünüz.",
          "Durum düğmeleriyle önce (S0000) ve sonra (portföy) arasında geçin; tabloda sütun başlığına tıklayarak sıralayın, satır içi çubuklar ve referans çizgisi değeri gösterir.",
          "Küçük çoklu görünümünde her göstergeyi 11 ilçe için ayrı grafikte, Radar görünümünde seçtiğiniz 2–3 ilçeyi 11 ilçe içindeki yüzdelik konumlarıyla karşılaştırın.",
          "Harita görünümünde bir gösterge seçin; ilçe sınırları değere göre renklenir. Tabloyu CSV ya da XLSX olarak indirin."
        ],
        data: "Yeşil Alan Standartları, Hakkaniyet Etkisi, Park Kapasite Baskısı, Uygulanabilirlik ve Sağlamlık Atlası araçlarının hesapları; ilçe sınırları 391 mahallenin EPSG:5253'te birleştirilmesiyle (/api/v1/ext/districts/*).",
        limits: [
          "İlçeler alfabetik listelenir ve derecelendirilmez; sıralama kullanıcının seçimidir.",
          "Hizmet alan pay ve dolu park payı modelin kapasite kısıtlı atamasıdır, gözlenen kullanım değildir; tahsis dosyası olmayan çözümde Veri yok kalır.",
          "Radar ekseni 11 ilçe içindeki yüzdelik konumdur; iyilik ya da öncelik yargısı taşımaz.",
          "Portföy sütunları yalnız portföy seçildiğinde dolar; portföyün dokunmadığı ilçede 0 gerçek sıfırdır, eksik değer 0 ile doldurulmaz."
        ]
      },
      en: {
        answers: "Shows the 11 FUR districts side by side: population, park m² per person (spatial plan 10), 5- and 10-minute walking shares, disaster assembly area m² per person (AFAD 1.5), served share and the share of residents assigned to full parks under the model assignment, the selected portfolio's interventions and cost proxy share, robustness classes of the candidates in each district and implementability evidence counts; status quo and optionally after a portfolio.",
        steps: [
          "Choose a run and a portfolio with a published allocation file, or use the portfolio from the Decision Room; without a run only the standards indicators are shown.",
          "Switch between before (S0000) and after (portfolio) with the state buttons; sort the table by clicking a column header, inline bars and the reference tick show the value.",
          "In Small multiples see each indicator for the 11 districts in its own chart; in Radar compare 2–3 selected districts by their percentile position among the 11.",
          "In Map choose an indicator and the district outlines are coloured by its value. Download the table as CSV or XLSX."
        ],
        data: "Results of the Green-Space Standards, Equity Impact, Park Capacity Pressure, Implementability and Robustness Atlas tools; district outlines dissolved from the 391 neighbourhoods in EPSG:5253 (/api/v1/ext/districts/*).",
        limits: [
          "Districts are listed alphabetically and never ranked; sorting is the user's choice.",
          "Served share and full-park share are the model's capacity-constrained assignment, not observed use; they stay No data for solutions without an allocation file.",
          "A radar axis is the percentile position among the 11 districts; it carries no judgement of better or priority.",
          "Portfolio columns fill only when a portfolio is chosen; 0 in a district the portfolio does not touch is a real zero, missing values are never zero-filled."
        ]
      }
    },
    sheets: {
      tr: {
        answers: "Seçili portföyün her müdahalesi için kapak ve dizinle birlikte birer A4 proje föyü üretir: konum ve alan haritası, temel göstergeler ve kısa betimleyici paragraf.",
        steps: [
          "Bir portföy seçin ya da en çok 60 adaylık bir liste yazın.",
          "Dili ve föy kapsamını seçip üretimi başlatın.",
          "Hazır olan PDF dosyasını indirip föyleri inceleyin."
        ],
        data: "Aday Alan Gezgini, Sağlamlık Atlası, Gölge ve Güneş araçlarının motorları ile koşu sözleşmesi ve aday tablosu (/api/v1/ext/sheets/*).",
        limits: [
          "Föydeki her değer öteki araçlardan okunur; sıralama ya da öneri içermez.",
          "Okunamayan değer Veri yok olarak basılır, 0 yazılmaz.",
          "Gölge özeti tek bir gün (25 Temmuz) içindir."
        ]
      },
      en: {
        answers: "Builds one A4 project sheet for each intervention of the selected portfolio, with a cover and an index: site and location maps, key figures and a short descriptive paragraph.",
        steps: [
          "Pick a portfolio or type a list of at most 60 candidates.",
          "Choose the language and scope, then start the build.",
          "Download the finished PDF and review the sheets."
        ],
        data: "Engines of the Candidate Explorer, Robustness Atlas and Shade and Sun tools, plus the run contract and candidate table (/api/v1/ext/sheets/*).",
        limits: [
          "Every value on a sheet is read from other tools; there is no ranking or recommendation.",
          "A value that cannot be read prints No data, never 0.",
          "The shade summary covers a single day (25 July)."
        ]
      }
    },
    "mapux-table": {
      tr: {
        answers: "Mahalle göstergeleri, H3 grid, adaylar ve park katmanlarını sıralanabilir, aranabilir ve haritayla bağlantılı öznitelik tablosunda görüntüler.",
        steps: [
          "Üstten incelemek istediğiniz katmanı seçin.",
          "Sütun başlığına tıklayarak sıralayın veya arama kutusuyla satırları süzün.",
          "Bir satıra tıklayarak haritada o nesneye gidin; süzülmüş tabloyu CSV veya GeoJSON olarak indirin."
        ],
        data: "Yerel vektör katman öznitelik kümeleri (/api/v1/ext/mapux/*).",
        limits: [
          "Yalnızca salt okunur görüntüleme ve süzme sağlar; öznitelik düzenlemez.",
          "Web yanıtları EPSG:4326 taşır; alan ve mesafe sütunları EPSG:5253 kaynak değerleridir."
        ]
      },
      en: {
        answers: "Displays mahalle indicators, H3 cells, candidates and parks in a sortable, searchable attribute table linked to the map.",
        steps: [
          "Pick the dataset to inspect from the selector.",
          "Click column headers to sort or type in the search box to filter rows.",
          "Click any row to pan/zoom the map to that feature, or export filtered rows as CSV/GeoJSON."
        ],
        data: "Local vector dataset attributes (/api/v1/ext/mapux/*).",
        limits: [
          "Read-only browsing and filtering; attributes cannot be edited.",
          "Web geometries use EPSG:4326 while area/distance columns come from EPSG:5253."
        ]
      }
    },
    "mapux-query": {
      tr: {
        answers: "Alan, işleç ve değer koşullarıyla VE/VEYA mantıksal sorguları kurarak veya haritada çokgen çizerek eşleşen nesneleri süzer.",
        steps: [
          "Katman ve koşul satırlarını (alan, işleç, değer) tanımlayın.",
          "İsterseniz haritada çokgen çizerek konuma göre seçim ekleyin.",
          "Eşleşen nesneleri haritada vurgulayın ve CSV/GeoJSON olarak dışa aktarın."
        ],
        data: "Yerel mahalle, H3, aday ve park katmanları (/api/v1/ext/mapux/*).",
        limits: [
          "Yalnız mevcut katman öznitelikleri üzerinde süzme yapar; yeni metrik üretmez."
        ]
      },
      en: {
        answers: "Filters features using compound AND/OR attribute conditions or a drawn map polygon for select-by-location.",
        steps: [
          "Choose a layer and add field, operator and value rows.",
          "Optionally draw a polygon on the map to filter by spatial intersection.",
          "Highlight matching features on the map and export as CSV or GeoJSON."
        ],
        data: "Local mahalle, H3, candidate and park datasets (/api/v1/ext/mapux/*).",
        limits: [
          "Filters existing dataset attributes only and computes no new indicators."
        ]
      }
    },
    "mapux-thematic": {
      tr: {
        answers: "Seçilen sayısal göstergeyi eş sayılı, eş aralıklı veya Jenks doğal kırılma sınıflarıyla tematik koroplet haritaya ve sınıf histogramına dönüştürür.",
        steps: [
          "Katmanı ve sayısal alanı seçin.",
          "Sınıflama yöntemini (quantile, eşit aralık, Jenks), sınıf sayısını (3–7) ve renk rampasını belirleyin.",
          "Saydamlık ve sınır çizgisini ayarlayıp harita lejantı ile histogramı inceleyin."
        ],
        data: "Mahalle, H3, aday ve park sayısal alanları (/api/v1/ext/mapux/*).",
        limits: [
          "Jenks kırılmaları tarayıcıda örneklenmiş değerler üzerinde dinamik programlama ile hesaplanır.",
          "Eksik değerler sınıflamaya girmez ve ayrı gösterilir."
        ]
      },
      en: {
        answers: "Builds a choropleth map and class histogram from any numeric field using quantile, equal-interval or Jenks natural-breaks classification.",
        steps: [
          "Select a layer and a numeric attribute.",
          "Pick the classification method, class count (3–7) and colour ramp.",
          "Adjust opacity and borders while inspecting the legend and histogram."
        ],
        data: "Numeric attributes of mahalle, H3, candidate and park layers (/api/v1/ext/mapux/*).",
        limits: [
          "Jenks breaks run in the browser over sampled sorted values.",
          "Missing values are excluded from class breaks rather than treated as zero."
        ]
      }
    },
    "mapux-compare": {
      tr: {
        answers: "İki altlık haritayı veya iki tematik katman durumunu harita üzerinde kaydırılan bölücü perde ile yan yana karşılaştırır.",
        steps: [
          "Sol ve sağ taraf için altlık ya da tematik görünümü seçin.",
          "Harita üzerindeki dikey ayraç çubuğunu sürükleyerek iki durumu karşılaştırın.",
          "İşiniz bitince karşılaştırmayı kapatıp tek haritaya dönün."
        ],
        data: "Mevcut harita altlıkları ve aktif tematik katmanlar.",
        limits: [
          "Yalnız görsel perde karşılaştırmasıdır; nicel fark katmanı üretmez."
        ]
      },
      en: {
        answers: "Compares two basemaps or two thematic states across a draggable split-screen swipe divider.",
        steps: [
          "Select the left and right basemap or thematic view.",
          "Drag the vertical divider across the map to inspect differences.",
          "Close the comparison when done to return to the single map."
        ],
        data: "Available basemaps and active map layers.",
        limits: [
          "Visual split comparison only; computes no numeric difference raster or table."
        ]
      }
    },
    "mapux-view": {
      tr: {
        answers: "Adlandırılmış görünüm yer imleri, katman saydamlığı, WGS84 / EPSG:5253 koordinata gitme ve ölçek çubuklu baskı PNG düzeni sunar.",
        steps: [
          "Mevcut harita konumunu yer imi olarak kaydedin ya da EPSG:5253 / WGS84 koordinatı girip odaklanın.",
          "Katman saydamlıklarını ayarlayın.",
          "Başlık ve lejant seçenekleriyle baskı düzenini PNG olarak indirin."
        ],
        data: "Etkin harita görünümü, katman stilleri ve canlı koordinat dönüşümü (/api/v1/ext/mapux/transform).",
        limits: [
          "Baskı çıktısı harita tuvalinin anlık görüntüsüdür; vektör PDF üretimi için Karar Dosyası ya da Mahalle Atlası kullanılır."
        ]
      },
      en: {
        answers: "Provides named view bookmarks, layer opacity sliders, go-to-coordinate in WGS84 or EPSG:5253, and a print-ready PNG layout with scale bar and north arrow.",
        steps: [
          "Save bookmarks or enter WGS84 / EPSG:5253 coordinates to pan the map.",
          "Adjust layer opacities.",
          "Configure title and legend options and export a print-layout PNG."
        ],
        data: "Active map state, layer styles and coordinate transform endpoint (/api/v1/ext/mapux/transform).",
        limits: [
          "Print export captures a raster PNG of the canvas; vector PDF reports are built by Decision Dossier or Neighbourhood Atlas."
        ]
      }
    },
    "webgis-share": {
      tr: {
        answers: "QGIS/ArcGIS/GDAL için salt okunur OGC API – Features bağlantısı, görünümü koruyan kalıcı bağlantı (#), QR kodu ve sunum modu sağlar.",
        steps: [
          "OGC API adresini kopyalayıp QGIS veya GDAL katman ekleme sihirbazına yapıştırın.",
          "Mevcut harita merkezi, katmanlar ve açık aracı içeren kalıcı bağlantıyı kopyalayın ya da QR SVG indirin.",
          "Sunum moduyla (#present=1) yan panelleri gizleyerek tam harita görünümünü yeni sekmede açın."
        ],
        data: "OGC API Features uç noktaları (/api/v1/ext/ogc) ve mevcut arayüz durumu.",
        limits: [
          "OGC yanıtları CRS84 (EPSG:4326) web kopyasıdır; analitik veriler EPSG:5253'te kalır.",
          "Sunucu X-Frame-Options: DENY başlığı nedeniyle harici iframe gömme engellidir."
        ]
      },
      en: {
        answers: "Provides read-only OGC API – Features links for QGIS/ArcGIS/GDAL, stateful permalink URLs (#), downloadable QR codes and presentation mode.",
        steps: [
          "Copy the OGC API endpoint into QGIS or GDAL as an OGC API – Features layer.",
          "Copy the permalink capturing map centre, visible layers and active tool, or download its QR SVG.",
          "Launch presentation mode (#present=1) in a new tab to hide side panels."
        ],
        data: "OGC API Features endpoints (/api/v1/ext/ogc) and current UI state.",
        limits: [
          "OGC responses serve CRS84 (EPSG:4326) copies; analytic datasets remain in EPSG:5253.",
          "External iframe embedding is blocked by the server's X-Frame-Options: DENY header."
        ]
      }
    },
    "webgis-export": {
      tr: {
        answers: "Mahalle göstergelerini, H3 hücrelerini, aday türlerini ve parkları GeoJSON, CSV veya çift CRS'li GeoPackage (.gpkg) paketi olarak indirir.",
        steps: [
          "İndirilecek koleksiyonu seçin.",
          "İsterseniz yalnızca mevcut harita görünümüyle (bbox) sınırlayın.",
          "GeoJSON, CSV veya GeoPackage düğmesiyle indirmeyi başlatın."
        ],
        data: "OGC/WebGIS koleksiyonları (/api/v1/ext/ogc/collections/*).",
        limits: [
          "GeoPackage çıktısı hem EPSG:5253 analiz katmanını hem EPSG:4326 web katmanını içerir.",
          "Yalnız platformun salt okunur veri katmanlarını dışa aktarır."
        ]
      },
      en: {
        answers: "Exports mahalle indicators, H3 cells, candidate layers and parks as GeoJSON, CSV or dual-CRS GeoPackage (.gpkg) bundles.",
        steps: [
          "Select the collection to export.",
          "Optionally restrict the export to the current map bounding box.",
          "Choose GeoJSON, CSV or GeoPackage to download."
        ],
        data: "OGC/WebGIS collections (/api/v1/ext/ogc/collections/*).",
        limits: [
          "GeoPackage exports contain both EPSG:5253 analytic and EPSG:4326 display layers.",
          "Exports read-only platform layers only."
        ]
      }
    },
    "webgis-palette": {
      tr: {
        answers: "Ctrl+K (Cmd+K) ile açılan komut paleti sayesinde mahalle adı, aday kimliği (ör. CRE00041), park veya araç adına göre anında arama ve odaklanma sağlar.",
        steps: [
          "Ctrl+K (Mac'te Cmd+K) kısayoluna basın veya menüden Komut paleti'ni açın.",
          "Mahalle adı, aday kimliği veya araç adı yazmaya başlayın.",
          "Yukarı/aşağı oklarla sonucu seçip Enter ile haritaya odaklanın veya aracı açın."
        ],
        data: "Yerel arama dizini (/api/v1/ext/webgis/search-index) ve kayıtlı araç listesi.",
        limits: [
          "Yalnız dizine eklenen varlıkları ve kayıtlı araçları arar."
        ]
      },
      en: {
        answers: "Opens a Ctrl+K (Cmd+K) command palette to jump straight to neighbourhoods, candidate IDs (e.g. CRE00041), parks or tools.",
        steps: [
          "Press Ctrl+K (Cmd+K on Mac) or open Command palette from the menu.",
          "Type a neighbourhood name, candidate ID or tool title.",
          "Navigate results with arrow keys and press Enter to fly to the feature or launch the tool."
        ],
        data: "Local search index (/api/v1/ext/webgis/search-index) and registered tool list.",
        limits: [
          "Searches indexed spatial entities and registered extension tools only."
        ]
      }
    },
    help: {
      tr: {
        answers: "PARETİZ üzerindeki her aracın amacını, kullanım adımlarını, veri kaynaklarını, varsayımlarını ve arkasındaki matematiksel formül kartlarını tek pencerede sunar.",
        steps: [
          "Üstteki arama kutusuna araç adı, veri kaynağı veya formül kavramı yazın.",
          "Araçlar sekmesinde bir kartı açıp adımları ve sınırları okuyun; doğrudan açmak için Aracı aç düğmesini kullanın.",
          "Yöntem kartları sekmesinde yerel KaTeX ile çizilen formülleri ve sembol tanımlarını inceleyin."
        ],
        data: "PARETİZ.ext.listTools() kayıt listesi ve statik yöntem kartı tanımları (sunucu çağrısı yapmaz).",
        limits: [
          "Tamamen tarayıcı içinde çalışan salt okunur başvuru panelidir.",
          "Formül çizimi için yerel static/vendor/katex-0.16.9 dosyalarını panel açıldığında tembel yükler."
        ]
      },
      en: {
        answers: "Provides a searchable guide to every PARETİZ tool's purpose, workflow steps, input data, assumptions and underlying mathematical method cards in one panel.",
        steps: [
          "Type a tool name, data layer or formula keyword into the search box.",
          "Expand a tool card to read its steps and limits, and use Open tool to launch it directly.",
          "Switch to Method cards to inspect formulas and symbol definitions typeset locally with KaTeX."
        ],
        data: "PARETİZ.ext.listTools() registry and static method-card definitions (no server requests).",
        limits: [
          "Read-only in-browser reference panel.",
          "Loads local static/vendor/katex-0.16.9 assets lazily only when the panel opens."
        ]
      }
    }
  };

  const METHOD_CARDS = [
    {
      id: "asf",
      tools: ["decide"],
      formula: "\\text{ASF}(f, \\bar{z}) = \\max_{m=1,\\dots,M} (\\hat{f}_m - \\hat{z}_m) + \\rho \\sum_{m=1}^{M} (\\hat{f}_m - \\hat{z}_m)",
      tr: {
        title: "Artırılmış başarı ölçeklendirme işlevi (ASF)",
        symbols: [
          ["\\hat{f}_m", "cephede 0 (ideal) – 1 (nadir) aralığına normalleştirilmiş m. amaç değeri"],
          ["\\hat{z}_m", "m. amaç için normalleştirilmiş istek düzeyi (seçilmezse 1 = nadir)"],
          ["\\rho = 10^{-6}", "aynı en büyük sapmada toplam sapmayı ayıran artırma katsayısı"]
        ],
        note: "Wierzbicki yaklaşımı en küçük ASF değerini veren mevcut cephe çözümünü bulur; tüm hedefler karşılanamasa bile istek noktasına en yakın çözümü seçer."
      },
      en: {
        title: "Augmented achievement scalarising function (ASF)",
        symbols: [
          ["\\hat{f}_m", "normalised m-th objective on the front (0 = ideal, 1 = nadir)"],
          ["\\hat{z}_m", "normalised aspiration level for objective m (defaults to 1 = nadir)"],
          ["\\rho = 10^{-6}", "augmentation parameter breaking ties at equal Chebyshev gap"]
        ],
        note: "Wierzbicki's ASF returns the existing front solution with the smallest score, recovering a reachable solution even when all aspirations cannot be met simultaneously."
      }
    },
    {
      id: "dirichlet",
      tools: ["decide"],
      formula: "w \\sim \\text{Dirichlet}(\\alpha, \\dots, \\alpha), \\quad S(y, w) = \\sum_{m=1}^{M} w_m \\hat{f}_m(y), \\quad P(\\text{top-}k) = \\frac{1}{N} \\sum_{r=1}^{N} \\mathbf{1}\\{\\mathrm{rank}(y, w^{(r)}) \\le k\\}",
      tr: {
        title: "Dirichlet ağırlık örneklemesi ve P(ilk k)",
        symbols: [
          ["\\alpha", "yoğunlaşma parametresi (1: geniş belirsizlik, 5: orta, 20: eşit ağırlık çevresi)"],
          ["w_m", "toplamı 1 olan ve isteğe bağlı sınırları sağlayan örneklenmiş amaç ağırlığı"],
          ["N, k", "Monte Carlo çekiliş sayısı ve ilk k sıralama eşiği"]
        ],
        note: "Doğrusal toplam yalnızca cephenin dışbükey zarfındaki çözümleri ilk sıraya çıkarabilir; P(ilk k) = 0 olması çözümün elendiği anlamına gelmez."
      },
      en: {
        title: "Dirichlet weight sampling and P(top-k)",
        symbols: [
          ["\\alpha", "concentration parameter (1: wide uncertainty, 5: moderate, 20: near-equal)"],
          ["w_m", "sampled non-negative objective weight summing to 1 within optional bounds"],
          ["N, k", "number of Monte Carlo draws and top-k rank cutoff"]
        ],
        note: "Linear scalarisation can only place convex-hull solutions first; P(top-k) = 0 does not imply a solution is dominated or inferior."
      }
    },
    {
      id: "jaccard",
      tools: ["multimap", "robust", "dossier"],
      formula: "J(A, B) = \\frac{|A \\cap B|}{|A \\cup B|}",
      tr: {
        title: "Jaccard benzerliği",
        symbols: [
          ["A, B", "iki portföyün (veya iki seed kümesinin) seçtiği aday kimlik kümeleri"],
          ["|A \\cap B|", "her iki portföyde ortak seçilen aday sayısı"],
          ["|A \\cup B|", "iki portföyden en az birinde seçilen farklı aday sayısı"]
        ],
        note: "0 ile 1 arasında değer alır; 1 iki portföyün aday kümesinin birebir aynı olduğunu, 0 hiç ortak aday olmadığını gösterir."
      },
      en: {
        title: "Jaccard similarity",
        symbols: [
          ["A, B", "sets of candidate IDs selected in two portfolios (or seed sets)"],
          ["|A \\cap B|", "number of candidates present in both portfolios"],
          ["|A \\cup B|", "number of distinct candidates present in either portfolio"]
        ],
        note: "Ranges from 0 (disjoint candidate sets) to 1 (identical candidate sets)."
      }
    },
    {
      id: "gini",
      tools: ["equity", "cockpit", "dossier"],
      formula: "G = 1 - \\sum_{i=1}^{n} \\frac{w_i}{W}\\,(L_i + L_{i-1}), \\qquad L_i = \\frac{\\sum_{j=1}^{i} w_j x_{(j)}}{\\sum_{j=1}^{n} w_j x_{(j)}}",
      tr: {
        title: "Nüfus ağırlıklı Gini katsayısı",
        symbols: [
          ["x_{(j)}", "küçükten büyüğe sıralı gösterge değeri (ör. hizmet payı veya erişim süresi)"],
          ["w_i, W", "talep düğümü nüfusu ve toplam nüfus (W = \\sum w_i)"],
          ["L_i", "nüfusun en düşük i kesiminin kümülatif değer payı (L_0 = 0)"]
        ],
        note: "Lorenz eğrisi altındaki alanın yamuk yöntemiyle hesaplanan nüfus ağırlıklı eşitsizlik ölçüsüdür; ortalama sıfırsa tanımsız (Veri yok) kalır."
      },
      en: {
        title: "Population-weighted Gini coefficient",
        symbols: [
          ["x_{(j)}", "indicator sorted ascending (e.g. served share or access time)"],
          ["w_i, W", "demand-node population weight and total population (W = \\sum w_i)"],
          ["L_i", "cumulative share of value held by the lowest i units (L_0 = 0)"]
        ],
        note: "Computed via the trapezoidal Lorenz area weighted by population; undefined (No data) if total weighted value is zero."
      }
    },
    {
      id: "theil",
      tools: ["equity"],
      formula: "T = \\frac{1}{W} \\sum_{i=1}^{n} w_i \\frac{x_i}{\\mu} \\ln\\!\\left(\\frac{x_i}{\\mu}\\right), \\qquad \\mu = \\frac{1}{W}\\sum_{i=1}^{n} w_i x_i",
      tr: {
        title: "Theil T entropi endeksi",
        symbols: [
          ["x_i", "negatif olmayan gösterge değeri (0 \\ln 0 = 0 alınır)"],
          ["w_i, W", "nüfus ağırlığı ve toplam nüfus"],
          ["\\mu", "nüfus ağırlıklı ortalama"]
        ],
        note: "Genelleştirilmiş entropi ailesinin üst kuyruk değişimlerine duyarlı üyesidir; tam eşitlikte 0 değerini alır."
      },
      en: {
        title: "Theil T index",
        symbols: [
          ["x_i", "non-negative indicator value (with 0 \\ln 0 = 0)"],
          ["w_i, W", "population weight and total population"],
          ["\\mu", "population-weighted mean"]
        ],
        note: "An entropy-based inequality index sensitive to upper-tail differences; equals 0 under complete equality."
      }
    },
    {
      id: "atkinson",
      tools: ["equity"],
      formula: "A_\\varepsilon = 1 - \\frac{1}{\\mu}\\left(\\sum_{i=1}^{n} s_i\\, x_i^{1-\\varepsilon}\\right)^{\\frac{1}{1-\\varepsilon}} \\;(\\varepsilon \\neq 1), \\qquad A_1 = 1 - \\frac{1}{\\mu}\\exp\\!\\left(\\sum_{i=1}^{n} s_i \\ln x_i\\right)",
      tr: {
        title: "Atkinson eşitsizlik endeksi",
        symbols: [
          ["\\varepsilon", "eşitsizlikten kaçınma parametresi (0,5; 1; 2)"],
          ["s_i = w_i / W", "birim i'nin toplam nüfus içindeki payı"],
          ["\\mu", "nüfus ağırlıklı ortalama"]
        ],
        note: "ε büyüdükçe dağılımın en alt kesimindeki açıklar daha ağır tartılır; ε ≥ 1 iken herhangi bir birimde x_i = 0 varsa tanımsız (Veri yok) olur."
      },
      en: {
        title: "Atkinson index",
        symbols: [
          ["\\varepsilon", "inequality aversion parameter (e.g. 0.5, 1, 2)"],
          ["s_i = w_i / W", "population share of unit i"],
          ["\\mu", "population-weighted mean"]
        ],
        note: "Larger ε places more weight on the lower tail; undefined (No data) whenever ε ≥ 1 and any unit has x_i = 0."
      }
    },
    {
      id: "ci",
      tools: ["equity"],
      formula: "CI = \\frac{2}{\\mu} \\sum_{i=1}^{n} s_i\\,(h_i - \\mu)\\!\\left(R_i - \\tfrac{1}{2}\\right), \\qquad R_i = \\sum_{j < i} s_j + \\frac{s_i}{2}",
      tr: {
        title: "Kırılganlığa göre yoğunlaşma endeksi",
        symbols: [
          ["h_i", "birim i'nin hizmet payı değişimi (sonra − önce)"],
          ["s_i", "nüfus payı (kırılganlık ağırlığı w_n küçükten büyüğe sıralı)"],
          ["R_i", "sıralı kesirli nüfus konumu"],
          ["\\mu", "ortalama hizmet payı değişimi (sıfıra çok yakınsa tanımsız)"]
        ],
        note: "Pozitif değer hizmet artışının daha kırılgan (yüksek w_n) nüfus kesiminde yoğunlaştığını, negatif değer daha az kırılgan kesimde yoğunlaştığını gösterir."
      },
      en: {
        title: "Concentration index",
        symbols: [
          ["h_i", "change in served share (after − before) for unit i"],
          ["s_i", "population share sorted ascending by vulnerability weight w_n"],
          ["R_i", "fractional cumulative population rank"],
          ["\\mu", "mean change in served share (undefined when near zero)"]
        ],
        note: "Positive values indicate that service gains are concentrated among higher-vulnerability (higher w_n) groups; negative values indicate the opposite."
      }
    },
    {
      id: "selshare",
      tools: ["robust", "atlas", "cockpit"],
      formula: "\\pi_k = \\frac{1}{|S|} \\sum_{s \\in S} y_k^{(s)}",
      tr: {
        title: "Cephede seçim payı",
        symbols: [
          ["S", "ilgili senaryonun birleştirilmiş Pareto cephesindeki çözümler kümesi"],
          ["y_k^{(s)} \\in \\{0, 1\\}", "k adayının s çözümünde seçilip seçilmediğini gösteren gösterge"]
        ],
        note: "Tüm senaryolarda eşiğe (ör. 0,5) ulaşan adaylar kararlı, en az bir senaryoda ulaşanlar koşullu, hiç ulaşamayanlar nadir sınıfına konur."
      },
      en: {
        title: "Selection share on a front",
        symbols: [
          ["S", "set of non-dominated solutions on the scenario's assembled Pareto front"],
          ["y_k^{(s)} \\in \\{0, 1\\}", "binary indicator of whether candidate k is selected in solution s"]
        ],
        note: "Candidates meeting the threshold across all scenarios are classed as robust, in at least one as conditional, and in none as rare."
      }
    },
    {
      id: "dijkstra",
      tools: ["whatif", "disrupt", "scenario", "sites", "phasing", "standards"],
      formula: "t'_i = \\min\\!\\big(t^{\\text{taban}}_i,\\; d_G(S_{\\text{yeni}}, i)\\big), \\qquad \\Delta t_i = t'_i - t^{\\text{taban}}_i",
      tr: {
        title: "Çok kaynaklı Dijkstra ve min(taban, yeni)",
        symbols: [
          ["t^{\\text{taban}}_i", "talep düğümü i'nin yayımlanmış OD'den (1800 s kesim) mevcut arza en kısa süresi"],
          ["d_G(S_{\\text{yeni}}, i)", "çevresi 50 m aralıkla düğümlere bağlanan yeni kaynaklardan en kısa yol süresi"],
          ["\\Delta t_i", "süre değişimi (taban > 1800 s ise Veri yok)"]
        ],
        note: "Yeni park etkisinde çok kaynaklı Dijkstra en büyük eşikte kesilir; ağ kesintisinde mevcut arz bozulmuş çizge G' üzerinde yeniden çözülür."
      },
      en: {
        title: "Multi-source Dijkstra with min(baseline, new)",
        symbols: [
          ["t^{\\text{taban}}_i", "baseline walking time from demand node i to existing supply (1800 s cutoff)"],
          ["d_G(S_{\\text{yeni}}, i)", "shortest path time from virtual perimeter sources sampled every 50 m"],
          ["\\Delta t_i", "access time change (No data when baseline exceeds 1800 s)"]
        ],
        note: "For new parks, Dijkstra stops at the largest threshold; for network disruption, existing supply sources are re-routed on the disrupted graph."
      }
    },
    {
      id: "standards",
      tools: ["standards", "cockpit", "measure"],
      formula: "a_{\\text{kişi}} = \\frac{\\sum_{p} A_p}{P}, \\qquad \\Delta A_{\\text{açık}} = \\max\\!\\big(0,\\; s_{\\text{std}} \\cdot P - \\sum_{p} A_p\\big)",
      tr: {
        title: "Kişi başı park alanı ve standart açığı",
        symbols: [
          ["A_p", "birim içindeki gündelik park (ve portföyde oluştur) poligonlarının EPSG:5253 alanı (m²)"],
          ["P", "birimdeki talep düğümü nüfusu (\\sum d_n)"],
          ["s_{\\text{std}}", "hedef standart (MPYY 10 m²/kişi ya da 9 m²/kişi referansı)"]
        ],
        note: "Düğüm nüfusu olmayan mahallelerde kişi başı alan Veri yok kalır; iyileştirme adayları alan eklemez."
      },
      en: {
        title: "Per-capita park area and deficit",
        symbols: [
          ["A_p", "EPSG:5253 area (m²) of daily parks (plus create candidates in a portfolio)"],
          ["P", "demand-node population (\\sum d_n) inside the unit"],
          ["s_{\\text{std}}", "target standard (e.g. 10 m²/person MPYY or 9 m²/person reference)"]
        ],
        note: "Units without demand nodes remain No data; upgrade candidates add capacity rather than polygon area."
      }
    },
    {
      id: "solar",
      tools: ["shade", "coolwalk"],
      formula: "\\sin E_0 = \\sin\\phi\\sin\\delta + \\cos\\phi\\cos\\delta\\cos H, \\qquad \\mathbf{v} = -L\\,(\\sin A,\\; \\cos A), \\qquad L = \\min\\!\\big(h\\cot E,\\; L_{\\max}\\big)",
      tr: {
        title: "Güneş konumu (NOAA) ve prizma gölge boyu h·cot(E)",
        symbols: [
          ["\\phi, \\delta, H", "enlem, güneş deklinasyonu ve saat açısı (Meeus/NOAA, UTC+3)"],
          ["E, A", "atmosfer kırılması eklenmiş görünür güneş yüksekliği (E \\ge 3^\\circ) ve kuzeyden saat yönü azimut"],
          ["h, L, \\mathbf{v}", "bina yüksekliği, sınırlandırılmış gölge uzunluğu ve zemin öteleme vektörü"]
        ],
        note: "Bina gölgesi taban, ötelenmiş çatı ve kenar süpürme paralelkenarlarının Minkowski toplamıdır; ağaç ve arazi eğimi modellenmez."
      },
      en: {
        title: "Solar position (NOAA) and shadow length h·cot(E)",
        symbols: [
          ["\\phi, \\delta, H", "latitude, solar declination and hour angle (Meeus/NOAA, UTC+3)"],
          ["E, A", "refraction-corrected apparent elevation (E \\ge 3^\\circ) and azimuth clockwise from north"],
          ["h, L, \\mathbf{v}", "building height, capped horizontal shadow length and ground shift vector"]
        ],
        note: "Ground shadows equal the Minkowski sum of the building footprint and shift vector; trees and terrain slope are not modelled."
      }
    },
    {
      id: "coolwalk",
      tools: ["coolwalk"],
      formula: "c_e = t_e \\cdot (1 + \\lambda \\cdot s_e), \\qquad s_e = 1 - \\text{gölge payı}_e \\in [0, 1]",
      tr: {
        title: "Gölge ağırlıklı rota maliyeti t·(1 + λ·s)",
        symbols: [
          ["t_e", "kenar e üzerindeki temel yürüme süresi (uzunluk / 4,5 km/sa)"],
          ["s_e", "~10 m aralıkla örneklenen bina gölgesine göre kenarın güneşte kalan payı"],
          ["\\lambda \\ge 0", "gölge tercihi katsayısı (0 = yalnız en kısa süre)"]
        ],
        note: "Koridor içinde c_e toplamını en aza indiren serin rota, en kısa rota ile süre ve gölge payı yönünden karşılaştırılır."
      },
      en: {
        title: "Shade-weighted route cost t·(1 + λ·s)",
        symbols: [
          ["t_e", "base walking time on edge e (length / 4.5 km/h)"],
          ["s_e", "sunlit fraction of edge e sampled every ~10 m against building shadows"],
          ["\\lambda \\ge 0", "user shade-preference weight (0 reduces to shortest time)"]
        ],
        note: "Minimising the sum of c_e within the search corridor produces the cool route for side-by-side comparison with the shortest route."
      }
    },
    {
      id: "attainment",
      tools: ["budget"],
      formula: "f(B) = \\min_{s \\in F} \\{\\, U_s : Q_s \\le B \\,\\}, \\quad g_k = f(B_{k-1}) - f(B_k), \\quad r_k = \\frac{g_k}{B_k - B_{k-1}}, \\quad \\bar{r}_k = \\frac{\\sum_{j=k-w+1}^{k} g_j}{\\sum_{j=k-w+1}^{k} (B_j - B_{j-1})}, \\quad \\bar{r}_k < 0{,}1\\, \\bar{r}_0 \\Rightarrow k \\in \\mathcal{Z}",
      tr: {
        title: "Bütçeyle ulaşılabilen değer (basamak işlevi) ve getiri azalma kuralı",
        symbols: [
          ["F", "yayımlanmış koşunun baskın olmayan çözümleri"],
          ["Q_s,\\; U_s", "s çözümünün göreli maliyeti ve amaç değeri (C ve R için aynı tanım; hizmet alan kişide min yerine max)"],
          ["B_k", "gözlenen Q aralığına yayılmış k. bütçe düzeyi (K dilim)"],
          ["g_k,\\; r_k", "ardışık bütçe düzeyleri arasındaki iyileşme ve bütçe birimi başına karşılığı (marjinal getiri)"],
          ["w = \\lceil 0{,}1\\,K \\rceil", "kayan pencere: bütçe dilimlerinin %10'u, yani bütçe aralığının yaklaşık %10'u"],
          ["\\bar{r}_0", "başlangıç getirisi: ilk w dilimdeki toplam iyileşme / bütçe farkı"],
          ["\\mathcal{Z}", "getiri azalma bölgesindeki dilimler"]
        ],
        note: "f(B) yeni çözüm üretmez; Q ≤ B olan cephe çözümleri arasından ulaşılabilen değeri ve onu sağlayan çözümü okur, bu yüzden basamaklıdır. Pencere ortalaması başlangıç getirisinin %10'unun altına düşen dilimler getiri azalma bölgesinde sayılır; bu ayrım betimleyicidir, bir bütçe önerisi değildir."
      },
      en: {
        title: "Attainable value under a budget (step function) and diminishing-return rule",
        symbols: [
          ["F", "nondominated solutions of the published run"],
          ["Q_s,\\; U_s", "relative cost and objective value of solution s (same definition for C and R; max instead of min for persons served)"],
          ["B_k", "k-th budget level spread over the observed Q range (K segments)"],
          ["g_k,\\; r_k", "improvement between consecutive budget levels and its value per budget unit (marginal return)"],
          ["w = \\lceil 0{,}1\\,K \\rceil", "moving window: 10% of the budget segments, about 10% of the budget range"],
          ["\\bar{r}_0", "initial return: total improvement / budget difference over the first w segments"],
          ["\\mathcal{Z}", "segments in the diminishing-return zone"]
        ],
        note: "f(B) generates no new solution; it reads the value attainable among front solutions with Q ≤ B and the solution that attains it, hence the steps. Segments whose window mean falls below 10% of the initial return count as the diminishing-return zone; the rule is descriptive, not a budget recommendation."
      }
    },
    {
      id: "geodesic",
      tools: ["measure"],
      formula: "A = \\left| \\frac{R^2}{2} \\sum_{i=0}^{n-1} (\\lambda_{i+1} - \\lambda_i)\\big(2 + \\sin\\varphi_i + \\sin\\varphi_{i+1}\\big) \\right|",
      tr: {
        title: "Jeodezik çokgen alanı (küresel fazlalık)",
        symbols: [
          ["R = 6\\,371\\,008{,}8\\text{ m}", "ortalama küresel Dünya yarıçapı"],
          ["(\\lambda_i, \\varphi_i)", "radyan cinsinden i. köşenin boylam ve enlemi (\\lambda_n = \\lambda_0, \\varphi_n = \\varphi_0)"]
        ],
        note: "Ölçüm ve Çizim aracının tarayıcı içinde çizilen çokgenler ve 64 köşeli jeodezik çemberler için kullandığı küresel alan formülüdür."
      },
      en: {
        title: "Geodesic polygon area (spherical excess)",
        symbols: [
          ["R = 6\\,371\\,008{,}8\\text{ m}", "mean spherical Earth radius"],
          ["(\\lambda_i, \\varphi_i)", "longitude and latitude in radians of vertex i (\\lambda_n = \\lambda_0, \\varphi_n = \\varphi_0)"]
        ],
        note: "Spherical excess area formula used in-browser by Measure and Draw for polygons and 64-vertex geodesic circles."
      }
    }
  ];

  /* ---------- state ---------- */
  const S = {
    tab: "tools",
    query: "",
    expanded: new Set(),
    activeToolChip: null,
    katexState: "idle", // idle | loading | ready | error
    katexPromise: null
  };
  let panel = null;
  let chipEl = null;
  let listFocusedIndex = -1;

  function groupOf(id) {
    return TOOL_GROUP[id] || "cbs";
  }

  function rankOf(id) {
    const i = TOOL_ORDER.indexOf(id);
    return i < 0 ? 999 : i;
  }

  /* ---------- lazy KaTeX loader ---------- */
  function loadStylesheet(href) {
    if (document.querySelector(`link[href*="${href}"]`)) return Promise.resolve();
    return new Promise(resolve => {
      const link = document.createElement("link");
      link.rel = "stylesheet";
      link.href = href;
      link.onload = () => resolve();
      link.onerror = () => resolve();
      document.head.appendChild(link);
    });
  }

  function loadScript(src) {
    if (document.querySelector(`script[src*="${src}"]`)) return Promise.resolve();
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src;
      s.async = true;
      s.onload = () => resolve();
      s.onerror = () => reject(new Error(`Could not load ${src}`));
      document.head.appendChild(s);
    });
  }

  function ensureKatex() {
    if (window.katex && window.renderMathInElement) {
      S.katexState = "ready";
      return loadStylesheet(KATEX_CSS);
    }
    if (S.katexPromise) return S.katexPromise;
    S.katexState = "loading";
    const cssDone = loadStylesheet(KATEX_CSS);
    const jsDone = (window.katex ? Promise.resolve() : loadScript(KATEX_JS))
      .then(() => (window.renderMathInElement ? Promise.resolve() : loadScript(KATEX_AUTO)));
    S.katexPromise = Promise.all([cssDone, jsDone])
      .then(() => {
        S.katexState = window.katex ? "ready" : "error";
      })
      .catch(() => {
        S.katexState = "error";
      });
    return S.katexPromise;
  }

  function typesetMethods() {
    if (!panel || panel.el.hidden) return;
    const body = panel.body;
    if (window.katex && typeof window.katex.render === "function") {
      body.querySelectorAll(".help-formula[data-tex]").forEach(el => {
        if (el.dataset.katexDone === "1") return;
        try {
          window.katex.render(el.dataset.tex, el, { displayMode: true, throwOnError: false });
          el.dataset.katexDone = "1";
        } catch (_) { /* keep text fallback */ }
      });
    }
    if (typeof window.renderMathInElement === "function") {
      body.querySelectorAll(".help-symbols").forEach(el => {
        if (el.dataset.katexDone === "1") return;
        try {
          window.renderMathInElement(el, {
            delimiters: [{ left: "\\(", right: "\\)", display: false }],
            throwOnError: false
          });
          el.dataset.katexDone = "1";
        } catch (_) { /* keep text fallback */ }
      });
    }
  }

  /* ---------- filtering ---------- */
  function norm(s) {
    return String(s || "").toLocaleLowerCase(ext.lang() === "tr" ? "tr-TR" : "en");
  }

  function registeredTools() {
    const list = typeof ext.listTools === "function" ? ext.listTools() : [];
    return list.slice().sort((a, b) => {
      const ga = HUB_GROUPS.indexOf(groupOf(a.id));
      const gb = HUB_GROUPS.indexOf(groupOf(b.id));
      if (ga !== gb) return ga - gb;
      const ra = rankOf(a.id), rb = rankOf(b.id);
      if (ra !== rb) return ra - rb;
      return String(a.title || a.id).localeCompare(String(b.title || b.id), ext.lang() === "tr" ? "tr" : "en");
    });
  }

  function filterTools(tools, q) {
    if (!q) return tools;
    const lc = ext.lang() === "en" ? "en" : "tr";
    return tools.filter(tool => {
      const g = TOOL_GUIDES[tool.id]?.[lc];
      const hay = [
        tool.id, tool.title, tool.subtitle, ...(tool.keywords || []),
        g ? g.answers : "", g ? g.data : "",
        g ? g.steps.join(" ") : "", g ? g.limits.join(" ") : ""
      ].join(" ");
      return norm(hay).includes(q);
    });
  }

  function filterMethods(q) {
    if (!q) return METHOD_CARDS;
    const lc = ext.lang() === "en" ? "en" : "tr";
    return METHOD_CARDS.filter(card => {
      const c = card[lc];
      const hay = [
        card.id, c.title, card.formula, c.note,
        ...(card.tools || []),
        ...c.symbols.map(s => `${s[0]} ${s[1]}`)
      ].join(" ");
      return norm(hay).includes(q);
    });
  }

  /* ---------- rendering ---------- */
  function renderToolCard(tool, lc) {
    const g = TOOL_GUIDES[tool.id]?.[lc];
    const expanded = S.expanded.has(tool.id);
    const bodyHtml = g
      ? `<div class="help-tool-body" ${expanded ? "" : "hidden"}>
           <div><p class="help-block-label">${esc(t("help.sec.answers"))}</p><p class="help-answer">${esc(g.answers)}</p></div>
           <div><p class="help-block-label">${esc(t("help.sec.steps"))}</p><ol class="help-steps">${g.steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol></div>
           <div><p class="help-block-label">${esc(t("help.sec.data"))}</p><p class="help-data">${esc(g.data)}</p></div>
           <div><p class="help-block-label">${esc(t("help.sec.limits"))}</p><ul class="help-limits">${g.limits.map(l => `<li>${esc(l)}</li>`).join("")}</ul></div>
           <div class="help-tool-actions">
             <button type="button" class="help-open-btn" data-help-open="${esc(tool.id)}">${esc(t("help.open_tool"))}</button>
           </div>
         </div>`
      : `<div class="help-tool-body" ${expanded ? "" : "hidden"}>
           <p class="help-answer">${esc(t("help.no_guide"))}</p>
           <div class="help-tool-actions">
             <button type="button" class="help-open-btn" data-help-open="${esc(tool.id)}">${esc(t("help.open_tool"))}</button>
           </div>
         </div>`;

    return `<article class="help-tool-card" data-help-card="${esc(tool.id)}" data-expanded="${expanded ? "true" : "false"}">
      <button type="button" class="help-tool-head" data-help-toggle="${esc(tool.id)}" aria-expanded="${expanded ? "true" : "false"}">
        <span class="help-tool-icon" aria-hidden="true">${esc(tool.icon || "◆")}</span>
        <span class="help-tool-titles">
          <strong>${esc(tool.title || tool.id)}</strong>
          ${tool.subtitle ? `<small>${esc(tool.subtitle)}</small>` : ""}
        </span>
        <span class="help-tool-caret" aria-hidden="true">▾</span>
      </button>
      ${bodyHtml}
    </article>`;
  }

  function renderMethodCard(card, lc, titleById) {
    const c = card[lc];
    const chips = (card.tools || []).map(tid =>
      `<button type="button" class="help-method-chip" data-help-jump="${esc(tid)}">${esc(titleById.get(tid) || tid)}</button>`
    ).join("");
    const syms = c.symbols.map(([sym, desc]) =>
      `<li><span class="help-sym-code">\\(${esc(sym)}\\)</span> <span>${esc(desc)}</span></li>`
    ).join("");
    return `<article class="help-method-card" data-method-id="${esc(card.id)}">
      <header class="help-method-head">
        <h4>${esc(c.title)}</h4>
        <div class="help-method-tools">${chips}</div>
      </header>
      <div class="help-formula" data-tex="${esc(card.formula)}">$$${esc(card.formula)}$$</div>
      <div>
        <p class="help-block-label">${esc(t("help.symbols"))}</p>
        <ul class="help-symbols">${syms}</ul>
      </div>
      <p class="help-method-note">${esc(c.note)}</p>
    </article>`;
  }

  function buildShell() {
    panel = ext.panel("help", { titleKey: "help.title", wide: true, icon: "?" });
    panel.setProvenance({ status: "exploratory", assumptions: [] });
    panel.body.innerHTML = `<div class="help-root">
      <div class="help-search-row">
        <label class="help-search-wrap">
          <span class="sr-only" data-help-i18n="search_label"></span>
          <input id="helpSearch" type="search" autocomplete="off">
        </label>
      </div>
      <div class="help-tabs" role="tablist">
        <button type="button" class="help-tab" role="tab" data-help-tab="tools"></button>
        <button type="button" class="help-tab" role="tab" data-help-tab="methods"></button>
      </div>
      <div id="helpContent" class="help-content"></div>
    </div>`;

    const searchEl = panel.body.querySelector("#helpSearch");
    searchEl.addEventListener("input", () => {
      S.query = searchEl.value.trim();
      renderContent();
    });
    searchEl.addEventListener("keydown", ev => {
      if (ev.key === "ArrowDown") {
        const first = panel.body.querySelector("[data-help-toggle]");
        if (first) { ev.preventDefault(); first.focus(); }
      }
    });

    const tabsEl = panel.body.querySelector(".help-tabs");
    tabsEl.addEventListener("click", ev => {
      const b = ev.target.closest("[data-help-tab]");
      if (!b) return;
      S.tab = b.dataset.helpTab;
      renderContent();
    });
    tabsEl.addEventListener("keydown", ev => {
      if (ev.key === "ArrowLeft" || ev.key === "ArrowRight") {
        ev.preventDefault();
        S.tab = S.tab === "tools" ? "methods" : "tools";
        renderContent();
        panel.body.querySelector(`[data-help-tab="${S.tab}"]`)?.focus();
      }
    });

    const contentEl = panel.body.querySelector("#helpContent");
    contentEl.addEventListener("click", ev => {
      const tog = ev.target.closest("[data-help-toggle]");
      if (tog) {
        const id = tog.dataset.helpToggle;
        if (S.expanded.has(id)) S.expanded.delete(id);
        else S.expanded.add(id);
        renderContent();
        panel.body.querySelector(`[data-help-toggle="${CSS.escape ? CSS.escape(id) : id}"]`)?.focus();
        return;
      }
      const openBtn = ev.target.closest("[data-help-open]");
      if (openBtn) {
        const id = openBtn.dataset.helpOpen;
        if (id === "help") {
          panel.body.querySelector("#helpSearch")?.focus();
        } else {
          ext.open(id);
        }
        return;
      }
      const jumpBtn = ev.target.closest("[data-help-jump]");
      if (jumpBtn) {
        const id = jumpBtn.dataset.helpJump;
        S.tab = "tools";
        S.query = "";
        const inp = panel.body.querySelector("#helpSearch");
        if (inp) inp.value = "";
        S.expanded.add(id);
        renderContent();
        focusToolCard(id);
      }
    });

    contentEl.addEventListener("keydown", ev => {
      const btn = ev.target.closest("[data-help-toggle]");
      if (!btn) return;
      const items = [...contentEl.querySelectorAll("[data-help-toggle]")];
      const idx = items.indexOf(btn);
      if (idx < 0) return;
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        items[(idx + 1) % items.length]?.focus();
      } else if (ev.key === "ArrowUp") {
        ev.preventDefault();
        items[(idx - 1 + items.length) % items.length]?.focus();
      } else if (ev.key === "Home") {
        ev.preventDefault();
        items[0]?.focus();
      } else if (ev.key === "End") {
        ev.preventDefault();
        items[items.length - 1]?.focus();
      }
    });

    panel.el.addEventListener("keydown", ev => {
      if (ev.key === "/" && !/^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName)) {
        ev.preventDefault();
        searchEl.focus();
      }
    });
  }

  function renderContent() {
    if (!panel) return;
    const lc = ext.lang() === "en" ? "en" : "tr";
    const q = norm(S.query);
    const allTools = registeredTools();
    const matchedTools = filterTools(allTools, q);
    const matchedMethods = filterMethods(q);
    const titleById = new Map(allTools.map(x => [x.id, x.title || x.id]));

    const searchLabel = panel.body.querySelector('[data-help-i18n="search_label"]');
    const searchEl = panel.body.querySelector("#helpSearch");
    if (searchLabel) searchLabel.textContent = t("help.search_label");
    if (searchEl) {
      searchEl.placeholder = t("help.search_ph");
      searchEl.setAttribute("aria-label", t("help.search_label"));
    }

    const tabsEl = panel.body.querySelector(".help-tabs");
    if (tabsEl) tabsEl.setAttribute("aria-label", t("help.tabs_aria"));
    const tabTools = panel.body.querySelector('[data-help-tab="tools"]');
    const tabMethods = panel.body.querySelector('[data-help-tab="methods"]');
    if (tabTools) {
      tabTools.textContent = t("help.tab.tools", { n: matchedTools.length });
      tabTools.setAttribute("aria-selected", S.tab === "tools" ? "true" : "false");
    }
    if (tabMethods) {
      tabMethods.textContent = t("help.tab.methods", { n: matchedMethods.length });
      tabMethods.setAttribute("aria-selected", S.tab === "methods" ? "true" : "false");
    }

    const contentEl = panel.body.querySelector("#helpContent");
    if (!contentEl) return;

    if (S.tab === "tools") {
      if (!matchedTools.length) {
        contentEl.innerHTML = `<p class="help-intro">${esc(t("help.intro_tools"))}</p><p class="help-empty">${esc(t("help.empty_tools"))}</p>`;
        return;
      }
      const byGroup = new Map(HUB_GROUPS.map(g => [g, []]));
      matchedTools.forEach(tool => {
        const grp = groupOf(tool.id);
        if (!byGroup.has(grp)) byGroup.set(grp, []);
        byGroup.get(grp).push(tool);
      });
      const groupsHtml = HUB_GROUPS.map(grp => {
        const items = byGroup.get(grp) || [];
        if (!items.length) return "";
        return `<section class="help-group" data-help-group="${esc(grp)}">
          <div class="help-group-head">
            <h4 class="help-group-title">${esc(t(`help.group.${grp}`))}</h4>
            <span class="help-group-count">${esc(t("help.group_count", { n: items.length }))}</span>
          </div>
          <div class="help-tool-list">${items.map(tool => renderToolCard(tool, lc)).join("")}</div>
        </section>`;
      }).join("");
      contentEl.innerHTML = `<p class="help-intro">${esc(t("help.intro_tools"))}</p><div class="help-groups">${groupsHtml}</div>`;
    } else {
      if (!matchedMethods.length) {
        contentEl.innerHTML = `<p class="help-intro">${esc(t("help.intro_methods"))}</p><p class="help-empty">${esc(t("help.empty_methods"))}</p>`;
        return;
      }
      contentEl.innerHTML = `<p class="help-intro">${esc(t("help.intro_methods"))}</p><div class="help-methods">${matchedMethods.map(c => renderMethodCard(c, lc, titleById)).join("")}</div>`;
      ensureKatex().then(() => typesetMethods());
    }
  }

  function focusToolCard(toolId) {
    if (!panel) return;
    requestAnimationFrame(() => {
      const sel = CSS.escape ? CSS.escape(toolId) : toolId;
      const card = panel.body.querySelector(`[data-help-card="${sel}"]`);
      if (card) {
        card.scrollIntoView({ block: "nearest", behavior: "auto" });
        card.querySelector("[data-help-toggle]")?.focus();
      }
    });
  }

  /* ---------- "Bu araç hakkında" chip ----------
   * Non-intrusive by design: a small chip fixed to the bottom-left corner of the map, z-index below
   * every tool panel (panels start at 40), hidden after CHIP_MS, and hidden at once when an open
   * panel overlaps it, so it never sits over a panel or takes clicks meant for panel content. */
  const CHIP_MS = 6000;
  let chipTimer = null;

  function ensureChip() {
    if (chipEl) return chipEl;
    chipEl = document.createElement("div");
    chipEl.id = "extHelpChip";
    chipEl.className = "help-float-chip";
    chipEl.hidden = true;
    chipEl.innerHTML = `<button type="button" class="help-chip-btn" data-chip-act="open">
        <span class="help-chip-mark" aria-hidden="true">?</span>
        <span class="help-chip-label"></span>
      </button>
      <button type="button" class="help-chip-close" data-chip-act="close" aria-label="">×</button>`;
    (document.getElementById("scene") || document.body).appendChild(chipEl);
    chipEl.addEventListener("click", ev => {
      const act = ev.target.closest("[data-chip-act]")?.dataset.chipAct;
      if (act === "close") {
        hideChip();
      } else if (act === "open" && S.activeToolChip) {
        const id = S.activeToolChip;
        hideChip();
        open({ toolId: id });
      }
    });
    // keep it visible while the pointer or keyboard focus is on it
    chipEl.addEventListener("pointerenter", () => clearTimeout(chipTimer));
    chipEl.addEventListener("pointerleave", armChipTimer);
    chipEl.addEventListener("focusin", () => clearTimeout(chipTimer));
    chipEl.addEventListener("focusout", armChipTimer);
    return chipEl;
  }

  function armChipTimer() {
    clearTimeout(chipTimer);
    chipTimer = setTimeout(hideChip, CHIP_MS);
  }

  function updateChipText() {
    if (!chipEl || !S.activeToolChip) return;
    const tool = registeredTools().find(x => x.id === S.activeToolChip);
    const title = tool ? (tool.title || tool.id) : S.activeToolChip;
    const btn = chipEl.querySelector('[data-chip-act="open"]');
    const lbl = chipEl.querySelector(".help-chip-label");
    const cls = chipEl.querySelector('[data-chip-act="close"]');
    if (lbl) lbl.textContent = t("help.chip.text");
    if (btn) btn.setAttribute("aria-label", t("help.chip.aria", { tool: title }));
    if (btn) btn.title = t("help.chip.aria", { tool: title });
    if (cls) cls.setAttribute("aria-label", t("help.chip.close"));
  }

  function chipOverlapsPanel() {
    if (!chipEl || chipEl.hidden) return false;
    const c = chipEl.getBoundingClientRect();
    return [...document.querySelectorAll(".ext-panel, [role=\"dialog\"]")].some(p => {
      if (p.hidden) return false;
      const r = p.getBoundingClientRect();
      return r.width > 0 && !(r.right <= c.left || r.left >= c.right || r.bottom <= c.top || r.top >= c.bottom);
    });
  }

  function showChipFor(toolId) {
    if (!toolId || toolId === "help") {
      hideChip();
      return;
    }
    S.activeToolChip = toolId;
    ensureChip();
    updateChipText();
    chipEl.hidden = false;
    requestAnimationFrame(() => { if (chipOverlapsPanel()) hideChip(); });
    armChipTimer();
  }

  function hideChip() {
    clearTimeout(chipTimer);
    S.activeToolChip = null;
    if (chipEl) chipEl.hidden = true;
  }

  /* ---------- open ---------- */
  function open(args) {
    if (!panel) buildShell();
    const opts = args && typeof args === "object" ? args : {};
    if (opts.tab === "methods" || opts.tab === "tools") S.tab = opts.tab;
    if (opts.toolId) {
      S.tab = "tools";
      S.query = "";
      const inp = panel.body.querySelector("#helpSearch");
      if (inp) inp.value = "";
      S.expanded.add(opts.toolId);
    }
    hideChip();
    renderContent();
    panel.show();
    ensureKatex().then(() => typesetMethods());
    if (opts.toolId) {
      focusToolCard(opts.toolId);
    } else {
      requestAnimationFrame(() => panel.body.querySelector("#helpSearch")?.focus());
    }
  }

  /* ---------- events & registration ---------- */
  ext.on("tool-open", id => {
    if (id === "help") {
      hideChip();
      return;
    }
    showChipFor(id);
  });

  ext.on("panel-close", id => {
    if (id === S.activeToolChip) hideChip();
  });

  ext.on("panel-open", id => {
    if (id === "help") hideChip();
    else requestAnimationFrame(() => { if (chipOverlapsPanel()) hideChip(); });
  });

  ext.on("lang", () => {
    updateChipText();
    if (panel && !panel.el.hidden) renderContent();
  });

  window.addEventListener("resize", () => { if (chipOverlapsPanel()) hideChip(); });

  ext.register({
    id: "help",
    icon: "?",
    titleKey: "help.title",
    subtitleKey: "help.subtitle",
    keywords: ["yardım", "yöntem", "formül", "katex", "kılavuz", "varsayım", "help", "method", "formula", "guide", "assumptions"],
    open
  });

  P.help = Object.freeze({
    open,
    toolIds: () => Object.keys(TOOL_GUIDES),
    methodIds: () => METHOD_CARDS.map(c => c.id),
    guides: () => TOOL_GUIDES,
    methods: () => METHOD_CARDS
  });
})();
