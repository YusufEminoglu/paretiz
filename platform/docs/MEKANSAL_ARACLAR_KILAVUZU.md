# PARETİZ mekânsal araçlar kılavuzu

Bu belge, harita üzerindeki "Keşifsel Araçlar" menüsünün "GELİŞMİŞ CBS" grubundaki araçları anlatır. Araçların hepsi keşif amaçlıdır. Ürettikleri sayılar tez sonucu değildir; her panelin başlığındaki "Keşifsel" rozeti, üzerine gelindiğinde hesaplamanın varsayımlarını gösterir. Verisi olmayan birimler "Veri yok" olarak gösterilir, sıfırla doldurulmaz. Mesafe, alan ve tampon hesapları EPSG:5253 (TM27) üzerinde yapılır; harita yalnızca gösterim için WGS84 kullanır.

Araçlara iki yoldan ulaşılır: harita üstündeki "Keşifsel Araçlar" düğmesi veya her yerde çalışan Ctrl+K (Mac'te Cmd+K) komut paleti. Paletten mahalle adı, aday kimliği (ör. CRE00041) ya da araç adı yazmak yeterlidir.

Keşifsel Araçlar menüsü karar akışına göre dört gruba ayrılır: Karar ve portföy, Senaryo ve etki, Mekânsal analiz ve CBS araçları. Sağdaki aktif görev kartı içinde yer alan adım çipleri o karar adımına ait araçlara tek tıkla geçmeyi sağlar; Karar Odası'ndan seçilen portföy ise harita üzerindeki portföy bağlamı şeridi üzerinden ilgili öteki araçlara taşınır.

Birden fazla panel açıldığında yeni panel öne gelir, öbürleri başlık çubuğuna katlanır. Katlanmış bir başlığa tıklamak o paneli yeniden açar. Paneller başlıktan sürüklenebilir; Esc paneli kapatır. Dar ekranda (telefon) aynı anda tek panel görünür.

## Radyal analitik

DİRİ panosundaki halka grafik düzeninin PARETİZ karşılığı.

- **Hiyerarşi:** FUR, 11 ilçe, seçilen göstergenin kantil kademeleri ve mahalleler iç içe halkalarda. Dilim büyüklüğü nüfus, renk göstergenin FUR içindeki sırası. Bir mahalle dilimine tıklamak haritayı o mahalleye götürür ve seçer.
- **Mahalle profili:** Seçili mahallenin 6 ila 8 göstergesi FUR yüzdeliği olarak; aynı ilçenin ortalaması ve FUR medyanı ile birlikte. Haritada bir mahalleye tıklamak profili günceller. En fazla 4 mahalle iğnelenip tek radarda karşılaştırılabilir.
- **İlçe gülü:** 11 ilçenin seçilen göstergeye göre polar çubuk grafiği ve ihtiyaç yönünde ilk N mahallelik sıralama halkası.
- **Pareto radarı:** Yayımlanmış bir nihai koşunun cephesinden en fazla 3 çözümün U, C, R, Q değerleri cephe aralığına göre ölçeklenmiş olarak. Dördünde de küçük değer daha iyidir. Araç sıralama ya da öneri yapmaz; çözümü kullanıcı seçer.

## Mekânsal Analiz Araç Kutusu

- **Bölge özeti:** Haritada çokgen çizin, nokta ve yarıçap seçin ya da seçili mahalleyi kullanın. Nüfus, 250 m dasimetrik grid hücrelerinin bölgeyle kesişen alan payı ile bölüştürülür (hücre içinde yoğunluk eşit kabul edilir). Ayrıca park alanı ve kişi başı park alanı, bina sayısı ve taban alanı, bölgedeki Oluştur/İyileştir adayları ve nüfus ağırlıklı erişim göstergeleri hesaplanır. Sonuç GeoJSON veya CSV olarak indirilebilir.
- **Sıcak nokta:** Mahalle veya H3 göstergesi için Getis-Ord Gi* ve yerel Moran's I (LISA: Yüksek-Yüksek, Düşük-Düşük, Yüksek-Düşük, Düşük-Yüksek, anlamsız). Komşuluk ölçütü kraliçe komşuluğu veya k en yakın komşu olarak seçilir. Anlamlılık 99, 199 veya 499 koşullu permütasyonla, sabit tohumla hesaplanır. Moran saçılım grafiği global I değerini gösterir.
- **Park boşluğu:** Mahalle veya H3 merkezlerinden en yakın parka ağ mesafesi ve kuş uçuşu mesafe. Seçilen eşiğin (300, 500, 800 m) dışında kalan nüfus haritada gösterilir ve en büyük boşluklar listelenir.
- **Servis bantları:** Bir nokta için 5, 10 ve 15 dakikalık yaya servis alanları iç içe çizilir. Her bandın kapsadığı nüfus ve park alanı verilir.

## Harita araçları (mapux)

- **Öznitelik tablosu:** Mahalle göstergeleri, H3 grid, adaylar ve parklar. Sıralama, arama ve sayfalama yapılabilir. Satıra tıklamak haritada o nesneye gider; haritada seçilen nesnenin satırı vurgulanır. Süzülmüş küme CSV veya GeoJSON olarak indirilebilir.
- **Sorgu oluşturucu:** "alan, işleç, değer" satırları VE/VEYA ile bağlanır, eşleşen kayıt sayısı anında görünür. Çizilen bir çokgenle konuma göre seçim de yapılabilir.
- **Tematik harita:** Sayısal bir alan seçilir ve eş sayılı, eş aralıklı veya doğal kırılma (Jenks) ile 3 ila 7 sınıfa ayrılır. Renk rampası (gri tonlama dahil), saydamlık ve sınır çizgisi ayarlanabilir. Lejant birimleriyle haritada görünür, histogram sınıf sınırlarını gösterir.
- **Kaydırmalı karşılaştırma:** İki altlık ya da iki tematik durum, kaydırma çubuğuyla yan yana karşılaştırılır.
- **Görünüm ve baskı:** Adlandırılmış yer imleri, katman saydamlıkları, koordinata git (WGS84 veya EPSG:5253 Doğu/Kuzey) ve baskı düzeni. Baskı düzeni haritayı başlık, lejant, ölçek çubuğu, kuzey oku, tarih, CRS notu ve kaynak satırıyla birlikte PNG olarak verir. Haritaya sağ tıklamak koordinatı kopyalar.

## Aday Alan Gezgini

- **Gezgin:** Oluştur, İyileştir, Koru ve Bağla adayları; tür, ilçe, denetim sınıfı, mülkiyet, alan aralığı ve ihtiyaç eşiğine göre süzülür. Aday kartında öznitelikler, havuz yüzdeliklerine göre küçük bir radar, 400 ve 800 m çevresindeki nüfus, en yakın parka uzaklık ve seçilen nihai koşuda adayın seçilme sıklığı yer alır.
- **Senaryo eskizi:** Kullanıcı birkaç adayı elle seçer (en fazla 12). Araç, 5, 10 ve 15 dakika içinde parka yeni erişen nüfusu, eklenen park alanını ve mahalle düzeyindeki önce/sonra değişimini yayımlanmış yaya OD matrisiyle hesaplar. Optimizasyon yoktur, öneri yoktur. Kapasite kısıtlı atama ve U/C/R/Q amaçları yeniden hesaplanmaz. Kesin dışlama adaylarının OD kaydı olmadığından erişim etkileri "Veri yok" olarak kalır. Eskizler tarayıcıda saklanır; en fazla 3 eskiz yan yana karşılaştırılabilir ve GeoJSON veya CSV olarak indirilebilir.
- **Karşılaştır:** Yayımlanmış bir Pareto portföyünün adayları haritaya bindirilir ve aynı keşifsel erişim ölçüsüyle eskizle yan yana gösterilir. Bu karşılaştırma betimleyicidir, sıralama yapmaz.

## Bağlan, paylaş, dışa aktar

- **OGC API, Features:** `http://<sunucu>/api/v1/ext/ogc` adresi QGIS, ArcGIS Pro ve GDAL'a salt okunur katman olarak eklenebilir. QGIS'te: Katman, Katman Ekle, WFS / OGC API Features Katmanı Ekle, Yeni; URL alanına adresi yapıştırın, sürüm olarak "OGC API - Features" seçin. Koleksiyonlar: mahalle göstergeleri, H3 grid, aday türleri, parklar ve varsa yayımlanmış koşuların portföy sıklığı. Sunucu `PARETIZ_AUTH_FILE` ile çalışıyorsa bağlantıya Temel (Basic) kimlik doğrulaması eklenmelidir.
- **Kalıcı bağlantı ve QR:** Harita merkezi, yakınlık, eğim, yön, altlık, görünür katmanlar, seçili mahalle ve açık araç bağlantının `#` kısmına yazılır. Bağlantı açıldığında aynı görünüm kurulur. QR kodu SVG olarak indirilebilir.
- **Sunum modu:** `#present=1` yan panelleri gizler, harita ve lejant kalır. Sunucu güvenlik başlıkları (X-Frame-Options: DENY) yüzünden başka bir sayfaya iframe ile gömme şu an çalışmaz; sunum bağlantısı yeni sekmede açılır.
- **Dışa aktarım paketi:** Her koleksiyon GeoJSON, CSV veya GeoPackage olarak indirilir; istenirse yalnız görünür alan. GeoPackage dosyası EPSG:5253 analiz kopyasını ve EPSG:4326 web kopyasını içerir.
- **Tanıtım turu:** İlk ziyarette bir kez gösterilir; komut paletinden yeniden başlatılabilir.

## Karar Odası

Yayımlanmış Pareto cephelerindeki baskın olmayan çözümler arasında gezinmek için kullanılır; yeni optimizasyon yapmaz ve yeni çözüm üretmez. Seçilen portföy öteki araçlara yayınlanır ve seçim her zaman kullanıcıda kalır.

- İstek düzeyi sekmesi, normalleştirilmiş cephede Wierzbicki artırılmış başarı ölçeklendirme işleviyle (\(\rho = 10^{-6}\)) girilen hedeflere en yakın mevcut çözümü bulur.
- Sınırlar sekmesi her amaç için alt ve üst kabul aralıkları daraltarak kalan çözümleri süzer.
- Ödünleşim sekmesi seçili çözümün en yakın komşularıyla gerçek birimlerdeki değişim oranlarını gösterir.
- Paydaşlar sekmesi en fazla beş profil tanımlayıp ortak kabul edilen uzlaşı kümesini çıkarır.
- Ağırlık sağlamlığı sekmesi Dirichlet örneklemesiyle ağırlık belirsizliği altında ilk 1 ve ilk k içinde yer alma sıklıklarını hesaplar.
- Benzer portföyler sekmesi seçili çözüme aday kümesi bakımından en yakın cephe çözümlerini Jaccard benzerliğiyle listeler.
- Taban modeller sekmesi yayımlanmış MCLP, p-medyan ve p-merkez kayıtlarını sözleşmede yazıldığı gibi gösterir, cepheye göre baskınlık konumlarını ve en yakın cephe çözümlerini verir; taban modeller yeniden çözülmez.
- Karar günlüğü sekmesi SHA-256 özet zinciriyle eklemeli yerel karar notları tutar.

## Sağlamlık Atlası

Yayımlanmış birleşik koşuları ve duyarlılık senaryolarını aday düzeyinde inceleyen salt okunur atlas.

- Gündelik (N0) ve Afet (N1) kiplerinde her adayın senaryo Pareto cephelerindeki seçim payı hesaplanır ve seçilen eşiğe göre kararlı, koşullu veya nadir olarak sınıflandırılır.
- Harita görünümü adayları sınıflarına ve temel cephe payına göre gösterir; tıklanan adayın senaryo profili açılır.
- Matris sekmesi ortalama paya göre önde gelen adayların senaryo bazındaki paylarını ısı haritasıyla sunar; senaryo havuzunda olmayan adaylar Veri yok olarak kalır.
- İkili rol sekmesi gündelik cephesi çözümlerini afet rejiminde, afet cephesi çözümlerini gündelik rejimde çapraz değerlendirir ve iki kipte de seçilen adayları listeler.

## Hakkaniyet Etkisi

Yayımlanmış tahsis dosyası bulunan bir çözümü aynı koşunun mevcut durumu (S0000) ile karşılaştırır; tahsis akışları yeniden hesaplanmaz.

- Mahalle ve ilçe düzeyinde hizmet payı değişimi, erişim süresi değişimi ve tanımlanan toleranslara göre kazanan ya da kaybeden birimler haritada gösterilir.
- Dağılım sekmesi kişi ağırlıklı Lorenz eğrisi, Gini katsayısı, Theil T, Atkinson endeksi ve 90/10 oranını hesaplar; sıfır değerli dağılımda tanımsız ölçüler Veri yok olarak kalır.
- Kırılganlık sekmesi tf_demand_nodes.w_n ağırlığına göre nüfus ağırlıklı beşlilerdeki fayda payını ve yoğunlaşma endeksini verir.
- Karşılaştır sekmesi aynı koşudan iki farklı çözümün hakkaniyet ölçütlerini yan yana koyar.

## Yeşil Alan Standartları

Mevcut gündelik park arzını ve seçili bir portföyü 391 mahalle ile 11 ilçe ölçeğinde yaygın yeşil alan ölçütleriyle karşılaştırır.

- Kişi başı park alanı MPYY 10 m²/kişi planlama standardı ve sık anılan 9 m²/kişi referans değeriyle ölçülür; talep düğümü bulunmayan 4 mahalle Veri yok olarak kalır.
- Yakınlık ölçütleri yayımlanmış OD matrisi üzerinden 5 dakika ve 10 dakika yaya ağı kapsamasını, EPSG:5253 düzleminde ise 300 m Öklid kapsamasını verir.
- 3-30-300 yaklaşımının görünür ağaç ve taç örtüsü bileşenleri ağaç verisi olmadığından Veri yok olarak raporlanır.
- Portföy incelenirken oluştur adayları hem alan hem erişim ekler; iyileştirme adayları yalnız kapasite ve yakınlıkta hesaba katılır.

## Etaplama

Seçili bir Pareto portföyünün adaylarını 2 ila 6 bütçe dönemine ayıran keşifsel zamanlama aracıdır; maliyetler TL değil sözleşmedeki bağıl vekil q_j değeridir.

- Sağlamlık (seçim sıklığı), erişim kazancı / bağıl maliyet, ilçe dengesi ve kullanıcının elle düzenlediği sıra olmak üzere dört sıralama kuralı desteklenir.
- Plan sekmesi dönem bütçelerini Gantt grafiğiyle gösterir ve kalan bütçeye sığmayan adayları aşım işaretiyle açık etaba ekler.
- Harita sekmesi etapları dönemlere göre canlandırır; Eğri sekmesi dört kuralın kümülatif yeni erişim eğrilerini yayımlanmış OD üzerinde karşılaştırır.

## Çoklu Harita

Harita alanı üzerinde 2 ila 8 eşzamanlı panel açarak altlıkları, mahalle/H3 göstergelerini, seçim sıklıklarını ve portföyleri yan yana görmeyi sağlar.

- Eşzamanlı gezinme tüm panellerin merkez, yakınlaşma, yön ve eğimini birlikte günceller; imleç artısı öteki panellerde konumu işaretler.
- Önce / Sonra, 4 senaryo ve Gösterge matrisi hazır şablonları tek tıkla yerleşim kurar.
- Fark görünümü iki portföy paneli arasındaki yalnız A, yalnız B ve ortak adayları Jaccard örtüşmesiyle birlikte hesaplar.
- Çoklu inceleme aynı noktadaki öğeleri tüm panellerde listeler; bileşik görüntü PNG olarak indirilebilir ve panolar tarayıcıda saklanabilir.

## Hikâye Haritası

Seçili bir portföyün veya girilen en çok 60 adaylık listenin müdahalelerini 3B kamera turuyla gezer.

- Duraklar ilçe ve batı-doğu sırasına ya da Etaplama aracından gelen dönem sırasına göre dizilir.
- Her durakta adayın yeri, alanı, cephedeki seçim sıklığı ve tek başına 10 dakikalık yürüme erişimiyle kazandırdığı tahmini nüfus kart üzerinde gösterilir.
- Tur oynatılabilir, duraklatılabilir, sunum moduna alınabilir ve harita tuvalinden açıklama kartlarıyla birlikte WebM videosu olarak kaydedilebilir.

## Karar Dosyası

Aynı yayımlanmış koşudan 1 ila 3 Pareto portföyü için çok bölümlü A4 PDF veya çevrimdışı HTML kanıt dosyası derler.

- Kapak ve köken, amaç aralıklarına göre yönetici karşılaştırması, EPSG:5253 haritalar, sağlamlık, hakkaniyet, 3 etaplı zamanlama ve aday eki bölümleri ön izlenip seçilebilir.
- Tahsis dosyası bulunmayan ya da kurulamayan bölümler belgeyi durdurmaz, nedenini o bölümde açıkça yazar ve portföyler arasında sıralama yapmaz.

## Hızlı Etki: Yeni Park

Haritada yeni bir park çokgeni çizerek, nokta ve alan girerek ya da mevcut bir parkı kapatarak yaya ağı üzerindeki erişim etkisini hızlıca ölçer.

- A06 yaya ağı üzerinde gündelik (N0) ve afet (N1) kiplerinde çok kaynaklı Dijkstra çalıştırılır; alan çevresi 50 m aralıkla en yakın düğümlere bağlanır.
- Yeni erişim süresi min(taban, yeni) kuralıyla bulunur; 5/10/15 dakikalık eşiklerde yeni erişen veya erişimi azalan nüfus ve etkilenen mahalleler raporlanır.
- Kapasite kısıtlı tahsis ve U/C/R/Q amaçları yeniden hesaplanmaz; en fazla 5 senaryo karşılaştırılıp tek sayfa PDF indirilebilir.

## Ağ Kesintisi

Kapalı sokak çizgileri, enkaz çokgenleri veya hazır afet katmanları uygulandığında en yakın parka yaya erişimindeki kaybı hesaplar.

- Çizgi kapatmaları varsayılan 10 m tamponla kenarları kaldırır ya da belirlenen katsayıyla yavaşlatır; kavşaktaki yan sokaklar açık kalır.
- Çok kaynaklı Dijkstra 1800 s kesiminde durur; bu sınırın ötesine düşen nüfus erişilemez olarak sayılır ve Δt Veri yok kalır.
- Seçili bir portföydeki oluştur adayları aynı bozulmuş ağa eklenerek kesinti etkisini ne kadar yumuşattığı incelenebilir.

## Bileşik Senaryo

Ayrı araçlardaki müdahaleleri tek değerlendirmede birleştirir: yayımlanmış bir portföyün oluştur adayları (a), en çok 5 çizilen yeni park (b), en çok 5 kapatılan park (c) ve kapalı sokak, kapalı alan ya da hazır afet katmanları (d) aynı A06 yaya ağında, gündelik (N0) veya afet (N1) kipinde birlikte hesaplanır.

- Önce, seçili kipin mevcut arzının bozulmamış ağdaki süresidir ve yayımlanmış tabanı yeniden üretir; blok eklenmezse sonuç tabanın aynısıdır ve bu denetim her yanıtta gösterilir.
- 5/10/15 dakikalık eşiklerde erişen, yeni erişen ve erişimi kaybeden nüfus, 30 dakika içinde hiçbir kaynağa ulaşamayan nüfus ve bilinen sürelerde ortalama Δt raporlanır; etkilenen mahalleler Türkçe adlarıyla listelenir.
- Sıralı katkı tablosu blokları a → b → c → d sırasıyla tek tek ekler; adımların toplamı toplam değişimi verir, fakat sıralı katkı sıraya bağlıdır.
- Haritada Δt düğümleri, kapatmalar, yeni ve kapatılan parklar ile portföy adayları gösterilir; oturumda en çok 5 senaryo yan yana karşılaştırılır ve tek sayfa PDF indirilebilir. Kapasite, atama ve U/C/R/Q yeniden hesaplanmaz.

## Gölge ve Güneş

Seçilen bir park, aday alan veya çizilen çokgen üzerinde çevre binaların ürettiği gölgeyi ve güneşlenme saatlerini modeller.

- Güneş azimut ve yüksekliği UTC+3 yerel saatle NOAA/Meeus denklemlerinden hesaplanır; 3° altındaki güneş yüksekliklerinde gölge hesaplanmaz.
- İBB binaları düz çatılı prizma kabul edilerek taban, ötelenmiş çatı ve kenar süpürme paralelkenarlarının Minkowski toplamıyla EPSG:5253 düzleminde gölge çıkarılır.
- En çok 4 tarih saatlik gölge grafiğinde karşılaştırılabilir; 12–16 serin saat özeti, güneşlenme ızgarası ve GeoJSON/CSV çıktıları alınabilir.

## Serin Yürüyüş

Bir başlangıç noktasından en yakın veya seçili parka giden en kısa yürüyüş rotası ile bina gölgesini gözeten serin rotayı karşılaştırır.

- Kenarlar yaklaşık 10 m aralıkla bina gölgesi açısından örneklenir ve serin rota süre × (1 + λ · güneşte kalan pay) maliyetini en aza indirir.
- Ağaç, saçak ve tente gölgesi modellenmez; başlangıç ve park çevre bağlantıları gölge ağırlığı almaz.
- Seçili park için 10 dakikalık çevredeki talep düğümlerinden gelen en kısa rotaların gölge payı dağılımı da özetlenebilir.

## Mahalle Karnesi ve Atlas

İzmir FUR içindeki 391 mahallenin her biri için tek sayfalık karne ve ilçe düzeyinde çok sayfalı PDF atlası üretir.

- Makale 01 göstergelerinin 391 mahalle içindeki yüzdelikleri, 800 m içindeki mevcut parklar ve 300 m içindeki adayların gündelik/afet seçim sıklıkları listelenir.
- Tahsis dosyası olan bir çözüm seçilirse S0000'a göre önce/sonra hizmet payı da karneye eklenir.

## Ölçüm ve Çizim

Tamamen tarayıcı içinde çalışan jeodezik mesafe, alan, çember/tampon ve ekrandaki çokgen alanı ölçüm aracıdır.

- Mesafeler Haversine, çokgen alanları küresel fazlalık formülüyle hesaplanır; 64 köşeli jeodezik çemberler çizilebilir.
- Seçili alan için nüfus girilerek kişi başı m² karşılaştırması yapılabilir ve tüm ölçümler GeoJSON olarak indirilebilir.

## Veri İçe Aktar

Kullanıcının kendi GeoJSON, CSV, sıkıştırılmış Shapefile veya GeoPackage dosyalarını geçici oturum katmanı olarak haritaya ekler.

- Yüklenen dosyalar sunucuda analiz için EPSG:5253'e, harita gösterimi için EPSG:4326'ya dönüştürülür ve 24 saat sonra otomatik silinir.
- Öznitelik önizlemesi, mahalle veya H3 bölge özeti ve nokta katmanları için en yakın parka Öklid mesafesi hesabı yapılabilir.

## Plan Notları ve Katılım

Planlama atölyelerinde harita üzerinde nokta, çizgi ve çokgen biçiminde konumlandırılmış katılımcı notları toplar.

- Her not kategori, durum, yanıt ve destek oyu alabilir; gerekirse seçili portföye, mahalleye veya adaya bağlanır.
- Tüm değişiklikler SHA-256 özet zincirli yerel olay günlüğüne yazılır; mahalle/H3 yoğunluk haritası ile GeoJSON/CSV çıktısı alınabilir.
- Notlar katılımcı görüşüdür; bilimsel analiz ya da optimizasyon sonucu değildir.

## Veri Kataloğu

Platformun kullandığı her veri setini aranabilir tek bir listede toplar: harita katmanları ve arkalarındaki dosyalar, tez nihai tf_* tabloları, Makale 01 kopyaları, yayımlanmış koşular, OGC koleksiyonları, araç çıktıları ve canlı OSM katmanları. Hiçbir dosyayı değiştirmez; yalnız depoya göre yolları gösterir.

- Her kart başlığı (TR/EN), türü, geometri tipini, kayıt sayısını, analitik CRS ile web CRS'ini, kaynak ve atıf satırını, boyutu, son değişiklik zamanını ve manifestte kayıtlıysa SHA-256 değerini verir. SHA-256 dosyadan yeniden hesaplanıp manifestle karşılaştırılır; çok büyük dosyalarda bu adım atlanır ve kartta yazılır.
- DİRİ üzerinden aktarılan katmanlar İBB'ye atfedilir. Tez çalışmasında üretilen tablolar tez çalışması olarak, OSM ve Overpass katmanları © OpenStreetMap katkıcıları (ODbL) olarak gösterilir. Kaynak kaydı bulunmayan dosyada Veri yok yazılır.
- Şema alan adlarını, türlerini ve boş paylarını gösterir. Parquet dosyalarında boş sayıları sütun istatistiklerinden tam olarak okunur; büyük metin dosyalarında ilk kayıtlardan örneklenir ve örneklem olarak etiketlenir.
- Okuyan araçlar, kaynak kodda dosya ya da tablo adının geçtiği modüllerin durağan taramasıdır. Köken çipleri manifestlerdeki üretim adımlarını, Makale 01 kopyalarının özgün dosyalarını, OGC koleksiyonlarını ve araç çıktılarının okuduğu koşuları birbirine bağlar.
- Kart üzerinden katman haritada önizlenebilir, öznitelik tablosu açılabilir, OGC dışa aktarımları ve araç CSV çıktıları indirilebilir; liste süzülmüş hâliyle CSV olarak alınabilir.

## Karar Panosu

Seçilen kip için FUR mevcut durumunu, Pareto cephe aralıklarını, sağlamlık özetini, gündelik–afet ikili rolünü ve etkin portföyün özetini tek ekranda toplar.

- Her kutu bağımsız kurulur; verisi sağlanamayan kutu nedenini belirterek Veri yok gösterir ve asla sıfır yazmaz.
- Panodaki özet tablolar çok sayfalı Excel çalışma kitabı olarak indirilebilir.

## Uygulanabilirlik

Seçili portföyün adaylarında denetim sınıfının, mülkiyet kanıtının, uygulama aracının, senaryo bayraklarının ve maliyet vekili bileşenlerinin payını gösterir ve bu payları aynı cephenin bütün çözümleriyle karşılaştırır.

- Her aday tek bir kanıt sınıfı alır: inceleme gerektirir, arazi edinimi veya plan/imar süreci, tescil doğrulanmalı, kamu mülkiyeti kanıtı. Sınıf bir kanıt özetidir; aday hakkında hüküm vermez.
- Koşunun kendi kısıt denetimi sözleşmede yazıldığı gibi gösterilir.
- Maliyet vekili koşunun maliyet modelindeki c_acq ve c_clear katsayılarıyla q_dev, q_acq ve q_clear bileşenlerinden yeniden kurulur; göreli ve kalibre edilmemiş bir birimdir.
- İnceleme listesi CSV ve Excel olarak indirilebilir; ilçe tablosu aynı özeti ilçe ilçe verir.

## Park Kapasite Baskısı

Yayımlanmış tahsis dosyasına göre her parka atanan nüfusu modelin kullandığı kapasiteyle karşılaştırır ve portföyün yükü mevcut duruma (S0000) göre nasıl değiştirdiğini gösterir.

- Atanan kişi modelin kapasite kısıtlı atamasıdır; gözlenen ziyaretçi sayısı değildir.
- Kapasitesi eksik ya da sıfır olan tesisin doluluk oranı Veri yok kalır.
- Sonuçlar CSV olarak indirilebilir.

## Müdahale Föyleri

Seçili portföyün her müdahalesi için kapak ve dizinle birlikte birer A4 proje föyü üretir: alan ve konum haritası, temel göstergeler ve kısa betimleyici bir paragraf.

- Föydeki her değer öteki araçların motorlarından okunur; sıralama ya da öneri içermez.
- Okunamayan değer Veri yok olarak basılır.

## Teslim Paketi

Seçili portföy için Karar Dosyası, Karar Panosu, GeoPackage katmanları, etaplama ve isteğe bağlı ilçe atlaslarını tek bir ZIP dosyasında toplar.

- Her dosyanın SHA-256 özeti ve boyutu MANIFEST.json dosyasında listelenir.
- README dosyası iddia sınırını yazar; kurulamayan bir parça nedeniyle birlikte belirtilir.
- Paket arka planda hazırlanır; ilerleme izlenebilir ve iş iptal edilebilir.

## Bütçe–Kazanç Eğrisi

Yayımlanmış bir cephede göreli maliyet bütçesi (Q) arttıkça U, C, R ve hizmet alan kişi değerlerinden hangisine ulaşılabildiğini basamak eğrisi olarak gösterir. Her bütçe düzeyindeki değer, maliyeti bu bütçeyi aşmayan cephe çözümleri arasında ulaşılabilen değerdir; yeni çözüm üretilmez ve optimizasyon yeniden çalıştırılmaz.

- Q göreli bir uygulama maliyeti göstergesidir; TL değildir. Amaç yönleri koşu sözleşmesinden okunur, hizmet alan kişide büyük değer daha çok kişi demektir.
- Eğride bir noktaya tıklamak o bütçede değeri sağlayan çözümün kartını açar; portföy haritada gösterilebilir.
- Marjinal getiri, ardışık bütçe düzeyleri arasındaki iyileşmenin bütçe farkına oranıdır. Bütçe aralığının %10'u genişliğindeki kayan pencerenin ortalama getirisi başlangıç getirisinin %10'unun altına düştüğünde dilim getiri azalma bölgesinde sayılır. Bu ayrım betimleyicidir; bir bütçe önerisi değildir.
- Bütçe %5 ve Bütçe %20 duyarlılık koşuları yayımlanmışsa eğrileri aynı ızgarada açılabilir.
- Bütçe sorusu, yazılan bütçe içindeki çözümleri, ulaşılabilen değerleri ve %10 daha büyük bir bütçenin ne eklediğini listeler. Eğri CSV olarak indirilebilir.

## Tahsis Akışları

Modelin kapasite kısıtlı atamasını mahalleden parka düz istek çizgileri olarak, mevcut durumda (S0000) ve yayımlanmış bir portföyden sonra gösterir; hizmet dışı kalan nüfusu da mahalle düzeyinde verir.

- Düğüm düzeyi tahsis dosyası olan bir koşu ve portföy seçilir ya da Karar Odası'ndan gelen portföy kullanılır.
- Çizgi kipi Tümü, Yalnız yeni parklar ya da S0000'a göre değişenler olabilir; Önce ve Sonra görünümleri arasında geçilir. En az akış ve en çok çizgi sınırları ayarlanır, çizilen çizgiler haritanın görünüm kutusuyla da sınırlanır.
- Bir parka tıklamak hizmet alanını mahalle payına göre gölgeler; bir mahalleye tıklamak atandığı parkları ve hizmet dışı payı gösterir.
- Kaynak SHA-256 ile doğrulanmış tahsis dosyasıdır (demand_id, facility_id, flow, cost); talep düğümleri, tesis konumları, eşik ayrımı için N0/N1 OD matrisi ve mahalle katmanı birlikte okunur.
- Çizgiler ağ üzerindeki yol değildir; gösterilen model atamasıdır, gözlenen park kullanımı değildir. Süre bağlantı süresi dahil akış ağırlıklı ağ maliyetidir ve değişim yalnız ±0,5 kişinin üstünde sayılır.
- Hizmet dışı nüfus d_n − min(Σflow, d_n) olarak hesaplanır ve kapasite ile erişim eşiği (OD + bağlantı ≤ 600 sn gündelik, 900 sn afet) payına ayrılır. Kural tahsisi yeniden üretemezse ayrım Veri yok gösterilir. Tahsis eşiğin ötesine atama yapmadığı için 10 ve 15 dk üstü paylar yapı gereği sıfırdır.
- Hizmet dışı talep katmanı açılabilir; çizgiler CSV olarak indirilebilir.

## 3B Pareto Cephesi

Yayımlanmış cepheyi üç boyutta gösterir: dört amaçtan (U, C, R, Q) seçilen üçü x, y ve z eksenlerinde yer alır, renk dördüncü amaçla, yeni park ya da iyileştirme sayısıyla veya bir adayı içeren çözümlerle belirlenir, nokta boyutu hizmet alan kişiyi gösterir.

- Her eksen cephedeki en küçük değerden en büyüğe uzanır; köşeye yaklaşmak üç eksende de daha düşük değer demektir. İdeal nokta her amacın en küçük değeridir, tek bir çözüm değildir.
- Bir noktanın üzerine gelmek değerlerini gösterir; tıklamak o portföyü öteki araçlara gönderir.
- Taban modeller ve öteki kipin bu kipte değerlendirilmiş cephesi isteğe bağlı olarak eklenebilir.
- Hiçbir çözüm etiketlenmez ya da sıralanmaz. Hizmet alan kişi yalnız tahsisi yayımlanmış çözümlerde vardır; ötekiler sabit boyutta çizilir. Görünüm PNG olarak alınabilir.

## 3B Alan Görünümü

Bir aday ya da mevcut park çevresindeki binaları yüksekliğiyle, yolları ve parkları üç boyutta gösterir; seçilen tarih ve saatteki güneş konumuna göre gölgeleri çizer.

- Aday (CRE, UPG, PRO) ya da park (OS) kimliği girilir, haritadaki seçim kullanılır ya da Karar Odası'ndan gelen portföyün müdahaleleri arasında ileri geri geçilir.
- Yarıçap 100–500 m arasındadır; tarih 21 Mart, 21 Haziran, 25 Temmuz ya da 21 Aralık seçilebilir. Güneş konumu NOAA/Meeus hesabıyla bulunur.
- Bina yüksekliği İBB bina katmanındaki b_height alanından okunur. Yüksekliği olmayan bina varsayılan olarak yalnız taban izi çizilir; kullanıcı isterse 3 m varsayımı etiketiyle gösterilir.
- Alanın gölge payı Gölge ve Güneş aracının tam saatlik hesabından okunur; buçuklu saatlerde bir önceki tam saat gösterilir.
- Sahne en çok 6.000 bina parçası çizer; daha kalabalık çevrede yarıçap küçültülür ya da en yakın binalar gösterilir. Görünüm keşifseldir ve PNG olarak alınabilir.

## Sunum Destesi

Aynı koşudan en çok üç portföy için toplantılarda kullanılacak, düzenlenebilir 16:9 bir PowerPoint destesi hazırlar.

- Slaytlar sırasıyla şunlardır: kapak ve iddia sınırı, mevcut durum, portföylerin işaretlendiği cephe ve amaç tablosu, her portföy için bir harita (EPSG:5253), sağlamlık, hakkaniyet, bütçe–kazanç, etaplama, uygulanabilirlik, yöntem ve sınırlar.
- Sayılar Karar Dosyası, Karar Panosu, Bütçe–Kazanç Eğrisi, Sağlamlık Atlası, Hakkaniyet Etkisi, Etaplama ve Uygulanabilirlik araçlarının motorlarından okunur; deste yeni hesap yapmaz ve portföyleri sıralamaz.
- Her slaytın konuşmacı notunda sayıların kaynağı yazılıdır. Son slayt koşu kimliğini ve sözleşmenin SHA-256 özetini verir.
- Tahsis dosyası yayımlanmamış portföylerin hakkaniyet değerleri Veri yok yazılır. Kurulamayan bir slayt desteyi durdurmaz; o slaytta nedeni yazılır.

## Çevrimdışı Pano

Seçilen 1–3 portföy için internet bağlantısı olmadan açılan tek bir HTML dosyası üretir; dosya diskten ya da e-posta ekinden açılabilir.

- Harita, portföy karşılaştırma tablosu, cephe grafiği, hakkaniyet özeti, iddia sınırı ve köken bilgisi dosyanın içindedir. MapLibre GL JS ve ECharts dosyaya gömülür; harita altlık karo kullanmaz, yalnız sınırları, parkları ve adayları çizer.
- Dosya Türkçe ya da İngilizce açılabilir. Geometriler dosya boyutu için sadeleştirilir; dosya sınırı 15 MB'dir.
- Hakkaniyet özeti yalnız tahsis dosyası yayımlanmış çözümler için dosyaya girer; diğerlerinde Veri yok yazılır.

## Uygulama İzleme

Menüde Karar ve portföy grubundadır. Kabul edilen bir portföyün uygulamasını izlemek için yayımlanmış bir koşu ve çözümden izleme planı kurar. Plan Karar Odası'ndan seçilen portföyle doldurulabilir ve isteğe bağlı olarak Etaplama aracının kurallarından biriyle (sağlamlık, erişim kazancı / bağıl maliyet, ilçe dengesi) 2–6 etaba bölünür. Başlangıç tarihi ve etap süresi girilirse her müdahalenin planlanan tarihleri etap pencerelerinden doldurulur.

- Her müdahale için durum (planlandı, proje, ihale, yapımda, tamamlandı, askıya alındı, iptal), planlanan ve gerçekleşen başlangıç ve bitiş tarihleri, sorumlu birim, gerçekleşen maliyet, not ve en çok 10 bağlantı tutulur. Bağlantılar yalnız http(s) adresi olarak saklanır; platform bu adresleri açmaz ya da indirmez.
- Gerçekleşen maliyet kullanıcının girdiği tutardır ve ayrı gösterilir. Modelin bağıl maliyet vekili q_j birimsizdir; iki büyüklük toplanmaz, oranlanmaz ve karşılaştırılmaz. Girilmemiş değerler Veri yok olarak kalır.
- İlerleme sekmesi durumlara göre müdahale sayısını ve alan payını, etap ilerlemesini, geciken müdahaleleri (planlanan bitişi bugünden önce olan, tamamlanmamış ve iptal edilmemiş) gösterir. Harita adayları duruma göre renklendirir; geometri yayımlanmış portföyden okunur.
- Plan ile gerçekleşen karşılaştırması, tamamlanan müdahalelerle 5, 10 ve 15 dakikada yeni erişmesi beklenen kişi sayısını plandaki tüm müdahalelerinkiyle yan yana verir. Sayılar yayımlanmış yaya OD'si üzerinde Aday Alan Gezgini ölçüsüyle hesaplanan keşifsel beklentidir, ölçülmüş kullanım değildir.
- Takvim sekmesi etapları ya da seçilen etabın müdahalelerini zaman çizelgesinde gösterir: açık çubuk planlanan pencere, koyu çubuk gerçekleşen süredir. Müdahaleler sekmesinde durum satır içinden değiştirilir; bir satır açıldığında alanlar düzenlenir ve değişiklik geçmişi kimin neyi neye çevirdiğiyle okunur.
- Her değişiklik yerel .local/monitor.json dosyasındaki SHA-256 zincirli, yalnız eklemeli olay günlüğüne yazılır; güncel durum günlükten türetilir ve zincir panelden doğrulanabilir. Silinen plan listeden kalkar, geçmişi günlükte kalır. En çok 20 etkin plan ve plan başına 500 müdahale tutulur. Plan CSV, Excel ya da GeoJSON olarak indirilir; tablo dosyalarında formül olarak okunabilecek hücreler metne çevrilir.

## Kanıt Gezgini

Yayımlanmış her koşunun nasıl üretildiğini ve denetlendiğini gösterir. Yalnız yayımlanmış koşu sözleşmelerini ve yayın manifestini okur; hiçbir koşu, kapı ya da etiket yeniden hesaplanmaz.

- Kapı matrisi her koşunun kalite kapılarını gösterir. Kapı başlıkları ve geçmeyen kapıların iletileri sözleşmeden olduğu gibi aktarılır; sözleşmede olmayan bir kapı raporlanmamış gösterilir ve geçti sayılmaz. Matris CSV olarak indirilebilir.
- Nihai sonuç kararı iki biçimde verilir: sözleşmenin kendi beyanı ve platformun etkin kararı. İkisi farklı olabilir.
- Köken sekmesi girdi dosyalarından temel, duyarlılık ve doğrulama koşularına, oradan birleşik koşulara ve bunları okuyan araçlara uzanan zinciri çizer.
- Koşu kartı kod sürümünü, ortamı, NSGA-II ayarlarını, tohumları, belirlenimcilik ve MIP eşdeğerliği bloklarını ve kuşaklara göre hiperhacmi gösterir. Bütünlük denetimi yayımlanmış dosyaları manifestteki SHA-256 değerleriyle karşılaştırır; dosyaları değiştirmez.

## Harita Paftası

Harita görünümünü, bir ilçeyi, bir mahalleyi, yayımlanmış bir portföyün kapsamını ya da tüm FUR'u resmî kullanıma uygun vektör PDF paftaya dönüştürür. Menüde CBS araçları grubundadır. Pafta EPSG:5253 (TUREF / TM27) grid koordinatlarında gerçek ölçekle çizilir: 100 m zemin kâğıtta 100/ölçek m'dir ve PDF %100 (gerçek boyut) yazdırıldığında bu oran korunur.

- Kâğıt A4, A3 ya da A2, yön dikey ya da yatay, ölçek 1:1.000, 1:2.000, 1:2.500, 1:5.000, 1:10.000, 1:25.000, 1:50.000 ya da kapsama sığdır seçilir. Panel açıkken bir paftanın zeminde kapladığı alan haritada kesikli çerçeveyle gösterilir ve harita kaydırıldıkça yenilenir.
- Katmanlar: Türkçe adlı mahalle ve ilçe sınırları, mevcut parklar, yüksekliğe göre tonlanan binalar (yalnız 1:5.000 ve daha büyük ölçekte), hiyerarşiye göre yollar, türe göre model adayları ve seçili portföy. En çok bir tematik katman eklenir: mahalle park alanı / kişi, mevcut duruma (S0000) göre hizmet alan nüfus payı değişimi (yalnız tahsis dosyası yayımlanmış çözümlerde) ya da adayların sağlamlık sınıfı. Değeri okunamayan mahalle taralı Veri yok olarak çizilir.
- Her sayfada TM27 grid işaretli ve E/N etiketli harita çerçevesi, lejant, grafik ve sayısal ölçek, grid kuzeyi oku ve başlık bloğu bulunur. Başlık bloğu başlığı, alt başlığı, koşu ve çözümü, tarihi, pafta numarasını, koordinat sistemini ve İBB veri atfını taşır; analitik katman içeren paftalarda Keşifsel · tez sonucu değil satırı yazılır.
- Kapsam seçilen ölçekte tek paftaya sığmazsa çıktı bir dizin sayfası ile en çok 30 paftadan oluşur (satır harfi ve sütun numarasıyla A1, A2, B1 …). Tek pafta doğrudan indirilir; çok paftalı çıktı ilerlemesi izlenen bir iş olarak hazırlanır ve aynı anda en çok iki iş çalışabilir.

## İlçe Karşılaştırma

FUR'un 11 ilçesini mevcut durumda ve isteğe bağlı olarak seçili bir portföyden sonra yan yana gösterir. Menüde Mekânsal analiz grubundadır. Değerler kendi araçlarından okunur: park m²/kişi (MPYY 10 m²), 5 ve 10 dakikalık yürüyüş payları ve afet toplanma alanı m²/kişi (AFAD 1,5 m²) Yeşil Alan Standartları'ndan; model atamasında hizmet alan pay Hakkaniyet Etkisi'nden; dolu parklara atanan sakin payı Park Kapasite Baskısı'ndan; müdahale sayısı, maliyet vekili payı ve kanıt sınıfları Uygulanabilirlik'ten; ilçedeki adayların sağlamlık sınıfları Sağlamlık Atlası'ndan.

- İlçeler alfabetik listelenir ve araç onları derecelendirmez. Tabloda sütun başlığına tıklayarak sıralama yapılır; Veri yok olan ilçeler her yönde sona kalır. Satır içi çubuklar değeri, ince çizgi standart referansını gösterir; referansın altındaki değerler ayrı renkle çizilir.
- Hizmet alan pay ve dolu park payı aynı koşunun S0000 çözümüne göre önce/sonra okunur ve yalnız tahsis dosyası yayımlanmış çözümlerde bulunur; diğerlerinde Veri yok yazılır. Portföy sütunları yalnız portföy seçildiğinde dolar.
- Radar görünümü tabloda seçilen 2–3 ilçeyi her göstergede 11 ilçe içindeki yüzdelik konumla (en düşük 0, en yüksek 100) çizer; bu ölçek iyilik ya da öncelik yargısı taşımaz.
- Harita görünümü seçilen göstergeyi, 391 mahallenin EPSG:5253'te birleştirilmesiyle elde edilen ilçe sınırlarında eşit aralıklı beş sınıfla gösterir. Tablo CSV ya da XLSX olarak indirilir; boş hücre Veri yok demektir.

## Yardım ve Yöntem Kartları

Menüdeki tüm araçları dört grup altında aramayı, kullanım adımlarını ve varsayımlarını okumayı sağlar; bir araç açıldığında haritanın sol alt köşesinde birkaç saniye görünen küçük "Bu araç hakkında" ipucuyla doğrudan ilgili kılavuza açılır. İpucu araç panellerinin altında kalır ve panel içeriğine yapılan tıklamaları engellemez.

- Yöntem kartları sekmesi ASF, Dirichlet ağırlık örneklemesi, Jaccard, Gini, Theil T, Atkinson, yoğunlaşma endeksi, seçim payı, Dijkstra, standart açığı, güneş/gölge, serin rota, jeodezik alan ile bütçeyle ulaşılabilen değer ve getiri azalma kuralı formüllerini yerel KaTeX ile gösterir.

## Geliştirici notu

Her araç iki parçadan oluşur: `static/ext/<ad>.js` ve `api/extensions/<ad>.py`. Python modülü `register(app, ctx)` işlevini tanımlar ve `create_app` tarafından `/api/*` 404 yakalayıcısından önce yüklenir. Bir modülün yüklenmesi başarısız olursa öbürleri çalışmaya devam eder. Ön yüz modülü `PARETIZ.ext.register({...})` ile menüye eklenir; ortak paneller, grafikler (yerel ECharts 5.4.3), çizim, indirme ve dize tabloları `static/ext/ext-core.js` içindedir. Testler: `tests/test_ext_*.py`.
