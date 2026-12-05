# PARETİZ HTTP arayüzü kılavuzu

Bu kılavuz PARETİZ platformunun HTTP arayüzünü, platformu kuran bilgi işlem personeli ve platformun çıktılarını kendi araçlarıyla (QGIS, ArcGIS Pro, GDAL, Python, R, Excel) okumak isteyen araştırmacılar için anlatır. Arayüz salt okunurdur: yayımlanmış `paretiz_core` koşularını ve mevcut veri katmanlarını sunar, hiçbir uç nokta optimizasyon çalıştırmaz. Yazan uç noktalar yalnızca üç yerel depoya yazar: plan notları, karar günlüğü ve karar oturumları, içe aktarılan geçici katmanlar.

Örneklerdeki kimlikler yer tutucudur. `RUN` yayımlanmış bir gündelik kip koşusunun tam kimliğini, `S0007` ve `S0120` o koşunun cephesindeki iki çözümü temsil eder; kendi yayımlanmış koşunuzun kimliklerini `GET /api/v1/final-runs` yanıtından alın:

```powershell
$RUN = "<RUN_ID>"   # PowerShell
```

```bash
RUN="<RUN_ID>"          # bash / Git Bash
```

Rotalar ezbere değil, sunucunun ürettiği `/openapi.json` belgesinden alınmıştır. Bu sürümde (3.0.0) belge 260 yol ve 268 işlem içerir; bunların 200 işlemi araçlara ait `/api/v1/ext/*` altındadır ve Ek A'da tam listesi verilmiştir.

## 1. Sunucuyu başlatma

Bağımlılıklar bir kez kurulur, sonra sunucu depo kökünden başlatılır (README ile aynı komutlar):

```bash
python -m pip install -e ".[platform]"
python -m uvicorn api.main:app --app-dir platform --host 127.0.0.1 --port 8765
```

Bağımlılıklar kuruluysa platform klasöründeki başlatıcı da kullanılabilir. Başlatıcı sunucuyu her zaman yalnız `127.0.0.1` üzerinde ve düşük öncelikte (BelowNormal) çalıştırır, böylece masaüstü kullanımı yavaşlamaz:

```powershell
.\platform\start_local.ps1                     # yalnız bu makine, port 8765
.\platform\start_local.ps1 -Port 8790          # başka port
.\platform\start_local.ps1 -KullaniciDosyasi C:\guvenli\paretiz-kullanicilar.txt
```

Uygulama `http://127.0.0.1:8765/` adresinde açılır. Sunucu açıldıktan yaklaşık 3 saniye sonra arka planda bir ısınma adımı başlar: yaya ağı, OD matrisi, sağlamlık matrisleri, bina ve yol katmanları ile yayımlanmış sözleşmeler belleğe alınır. Durumu `GET /api/v1/ext/warmup/status` gösterir. Isınmayı kapatmak için sunucu başlamadan önce `PARETIZ_WARMUP=0` verilir; bu durumda her aracın ilk isteği kendi girdisini yükler ve birkaç saniye daha uzun sürer.

Yerel depoların yeri ortam değişkenleriyle değiştirilebilir. Test ve deneme sunucularında bunları geçici bir klasöre yönlendirmek, gerçek not ve karar günlüğünün kirlenmesini önler.

| Değişken | Ne işe yarar |
|---|---|
| `PARETIZ_AUTH_FILE` | HTTP Basic kullanıcı dosyası; tanımlıysa her istek kimlik doğrulaması ister |
| `PARETIZ_WARMUP` | `0` ise arka plan ısınması çalışmaz |
| `PARETIZ_NOTES_PATH` | Plan notları deposu (JSON) |
| `PARETIZ_DECISION_LOG` | Karar günlüğü (JSON, özet zinciriyle) |
| `PARETIZ_DECIDE_SESSIONS` | Kaydedilmiş karar oturumları klasörü |
| `PARETIZ_IMPORTER_UPLOAD_DIR` | İçe aktarılan katmanların geçici klasörü |
| `PARETIZ_PUBLISHED_DIR` | Yayımlanmış koşu kopyalarının klasörü (varsayılan `.local/published`) |
| `PARKOPT_RUN_STORAGE_ROOT`, `PARKOPT_RUN_STORAGE_PATH` | Yerel deney tanımı kayıt deposu |

## 2. Erişim ve kimlik doğrulama

Varsayılan kip yalnız bu makinedir. `PARETIZ_AUTH_FILE` tanımlı değilse sunucu yalnız loopback adresinden (`127.0.0.1`, `::1`) gelen istekleri yanıtlar. Başka bir adresten gelen istek, sunucu yanlışlıkla `--host 0.0.0.0` ile açılmış olsa bile 403 alır:

```json
{"code": "LOCAL_ONLY", "message": "PARETİZ yalnızca bu makineye hizmet verir. Ağdan erişim için PARETIZ_AUTH_FILE ile kullanıcı dosyası tanımlayın ya da kimlik doğrulayan bir ters vekil kullanın."}
```

Ağdan kullanım için HTTP Basic açılır. Kullanıcı dosyasında her satır `ad:pbkdf2_sha256$yineleme$tuz$özet` biçimindedir; parolalar dosyada açık durmaz (PBKDF2-HMAC-SHA256, 310 000 yineleme). Kullanıcı eklemek ve silmek için platform klasöründe:

```powershell
$env:PARETIZ_AUTH_FILE = "C:\guvenli\paretiz-kullanicilar.txt"
py -3.13 -m api.access add-user ibb_bt        # parola en az 12 karakter, iki kez sorulur
py -3.13 -m api.access remove-user ibb_bt
.\start_local.ps1 -KullaniciDosyasi $env:PARETIZ_AUTH_FILE
```

Bu kipte kimlik bilgisi olmayan ya da yanlış olan istek `401` ve `WWW-Authenticate: Basic realm="PARETIZ", charset="UTF-8"` başlığı alır (`{"code": "AUTH_REQUIRED", ...}`). Değişken tanımlı olduğu hâlde dosya yoksa sunucu kapıyı açmaz, `503` ve `AUTH_MISCONFIGURED` döner. Doğrulanmış bir `Authorization` başlığı 10 dakika boyunca SHA-256 özetiyle hatırlanır, böylece harita oturumunun yüzlerce isteği PBKDF2 maliyetini tekrar ödemez.

Basic kimlik doğrulama parolayı şifrelemeden taşır. Ağ üzerinde kullanılacaksa sunucu TLS sonlandıran bir ters vekilin (IIS, nginx, Caddy) arkasına konmalı, vekilden yalnız HTTPS açılmalıdır. Başlatıcı sunucuyu yine `127.0.0.1` üzerinde dinletir; dış dünyaya açılan tek kapı vekil olur.

```bash
curl -u ibb_bt:PAROLA "https://paretiz.ornek.local/api/v1/final-runs"
```

`/api/health` her iki kipte de kimlik doğrulamasız açıktır. Tez verisi taşımaz, izleme araçları için düşünülmüştür.

## 3. Sağlık, parmak izi ve API belgeleri

```bash
curl -s http://127.0.0.1:8765/api/health
```

```json
{"status": "ok", "service": "paretiz", "version": "3.0.0",
 "source_fingerprint": "<16 hex>",
 "execution": "pilot_runner_available_final_results_from_paretiz_core_only",
 "final_runs": {"state": "published", "generated_at": "<ISO 8601>", "run_count": <n>, "published_dir": "published"},
 "auth_mode": "loopback_only"}
```

`source_fingerprint`, sunucunun açılış anında okuduğu kaynak dosyalardan (Python modülleri, statik dosyalar, sözleşmeler) hesaplanan kısa bir özettir. İki işe yarar. Tarayıcı arayüzü sağlık ucunu 30 saniyede bir okur; parmak izi değişirse "Sayfayı yenile" bildirimi gösterir. Tarayıcı test takımı (`tests/run_browser_suite.py`) da bir porta bağlanmadan önce bu değeri çalışma ağacından hesapladığı değerle karşılaştırır, uyuşmazsa eski kodu test etmek yerine açık hata verir. Kurulum sonrası denetimde "sunucu gerçekten bu sürümü mü sunuyor" sorusunun cevabı bu alandır. `auth_mode` alanı `loopback_only` ya da `http_basic` olur, `final_runs.run_count` yayımlanmış koşu sayısını verir. Aynı içerik kimlik doğrulamalı `GET /api/v1/health` adresinden de alınabilir.

Etkileşimli belge `http://127.0.0.1:8765/docs` adresindedir (Swagger UI). Makinece okunur sözleşme `http://127.0.0.1:8765/openapi.json` adresindedir ve istemci kodu üretmek için kullanılabilir:

```bash
curl -s http://127.0.0.1:8765/openapi.json -o paretiz-openapi.json
```

## 4. Ortak kurallar

Bütün yanıtlar UTF-8'dir. JSON yanıtlar 1 KB'tan büyükse ve istemci `Accept-Encoding: gzip` gönderirse sıkıştırılır (`curl --compressed`). Büyük ve değişmeyen katmanlar `ETag` taşır; istemci `If-None-Match` ile aynı etiketi gönderirse sunucu gövdesiz `304` döner. Etiket taşımayan yanıtlar `Cache-Control: no-store` ile gelir, yani ara belleğe alınmaz.

`run_id` her zaman yayımlanmış bir koşunun tam kimliğidir, `solution_id` o koşunun Pareto çözümüdür (`S0000` mevcut durum, sonrakiler `S0001`, `S0002`…). Çözüm listesi `GET /api/v1/final-runs/{run_id}` ya da araçların kendi `.../solutions?run_id=` uçlarından alınır. Kip adları araca göre iki biçimde geçer: koşu tarafında `gundelik` / `afet`, ağ tarafında `daily` / `emergency`. Her tablo hangisini beklediğini parametre sütununda gösterir.

Koordinatlar istekte ve yanıtta WGS84 boylam, enlem sırasıyladır (`[27.1446, 38.4304]`). Mesafe, alan ve tampon hesapları sunucuda EPSG:5253 (TM27) üzerinde yapılır; GeoPackage dışa aktarımları her iki CRS'teki katmanı birlikte verir.

## 5. Araç grupları ve ana rotalar

### 5.1 Karar ve portföy

| Yöntem | Yol | Ana parametreler | Ne döner |
|---|---|---|---|
| GET | `/api/v1/final-runs` | yok | Yayımlanmış koşuların özeti, kapı durumu, `research_result_ready` |
| GET | `/api/v1/final-runs/{run_id}` | `run_id` | Koşu ayrıntısı, amaçlar, çözüm listesi, köken |
| GET | `/api/v1/final-runs/{run_id}/portfolios/{solution_id}` | `run_id`, `solution_id` | Portföy: müdahaleler, alanlar, tahsis, kısıt denetimi |
| GET | `/api/v1/ext/cockpit/summary` | `mode` (gundelik/afet), `run_id`, `solution_id` | Karar Panosu kutucukları |
| GET | `/api/v1/ext/decide/front-summary` | `run_id`, `points` | Cephe özeti, amaç dağılımları (çeyrekler) |
| POST | `/api/v1/ext/decide/navigate` | gövde: `run_id`, `aspirations` {U, C, R, Q}, `k` | İstek düzeyine en yakın mevcut çözüm ve alternatifler |
| GET | `/api/v1/ext/decide/tradeoffs` | `run_id`, `solution_id`, `k` | Komşu çözümlerle ödünleşim oranları |
| GET | `/api/v1/ext/budget/curve` | `run_id`, `steps`, `overlay_sensitivity` | Bütçe–kazanç eğrisi |
| GET | `/api/v1/ext/budget/query` | `run_id`, `budget` ya da `share` | Verilen bütçe payına düşen cephe çözümü |
| GET | `/api/v1/ext/robust/matrix` | `mode`, `threshold` | Aday × duyarlılık senaryosu seçim matrisi |
| GET | `/api/v1/ext/robust/dual-role` | yok | GÜNDELİK–AFET ikili rol sınıfları |
| GET | `/api/v1/ext/equity/summary` | `run_id`, `solution_id` | Hakkaniyet göstergeleri, yeni hizmet alan nüfus |
| GET | `/api/v1/ext/flows/summary` | `run_id`, `solution_id` | Tahsis akışlarının özeti |
| GET | `/api/v1/ext/crowding/evaluate` | `run_id`, `solution_id` | Park başına kapasite baskısı, önce/sonra |
| GET | `/api/v1/ext/standards/summary` | `run_id`, `solution_id`, `rules`, `mode` | Yeşil alan standartlarına uyum özeti |
| GET | `/api/v1/ext/feasible/portfolio` | `run_id`, `solution_id` | Uygulanabilirlik sınıfları ve risk sayıları |
| POST | `/api/v1/ext/phasing/plan` | gövde: `run_id`, `solution_id`, `n_phases`, `rule`, `budget_shares` | Etap planı, etap başına erişim kazancı |
| GET | `/api/v1/ext/districts/table` | `run_id`, `solution_id`, `mode` | İlçe göstergeleri, önce/sonra/fark |
| GET | `/api/v1/ext/evidence/matrix` | `kind`, `include_superseded` | Koşu × kapı kanıt matrisi |
| GET | `/api/v1/ext/dossier/preview` | `run_id`, `solutions`, `sections`, `lang` | Karar Dosyası bölümlerinin hazır olup olmadığı |
| GET | `/api/v1/ext/sheets/resolve` | `run_id`, `solution_id`, `candidates` | Föy üretilecek aday listesi |
| GET | `/api/v1/ext/front3d/front` | `run_id` | 3B cephe noktaları |

Örnekler:

```bash
# S0007 portföyü: müdahaleler, alanlar ve tahsis
curl -s "http://127.0.0.1:8765/api/v1/final-runs/$RUN/portfolios/S0007" -o s0007.json

# İlçe Karşılaştırma: S0120 öncesi ve sonrası
curl -s --compressed "http://127.0.0.1:8765/api/v1/ext/districts/table?run_id=$RUN&solution_id=S0120"
```

İlçe tablosunda her göstergenin hücresi `before`, `after`, `delta` ve iki yüzdelik alanı taşır. `kind` alanı `ba` olan göstergeler (park m²/kişi, 5 ve 10 dakikalık yürüme payı, toplanma alanı m²/kişi, hizmet alan ve tam park payı) önce/sonra değer verir; `pf` göstergeleri (müdahale sayısı, maliyet payı, uygulanabilirlik sayıları) yalnız portföy seçildiğinde dolar; `static` göstergeler portföyden bağımsızdır.

### 5.2 Senaryo ve etki

| Yöntem | Yol | Ana parametreler | Ne döner |
|---|---|---|---|
| GET | `/api/v1/ext/scenario/status` | `warm` | Ağın ve tabanın yüklenme durumu, hazır ön ayarlar |
| GET | `/api/v1/ext/scenario/runs` | yok | Portföy seçilebilecek koşular ve çözümleri |
| POST | `/api/v1/ext/scenario/evaluate` | gövde: `mode`, `thresholds`, `portfolio`, `new_parks`, `closed_parks`, `network` | Bileşik senaryo: eşik başına önce/sonra nüfus, sıralı katkı tablosu, mahalle etkileri, harita katmanları |
| POST | `/api/v1/ext/whatif/evaluate` | gövde: `mode`, `geometry` ya da `point` + `area_m2` ya da `close_park_id`, `thresholds` | Hızlı Etki: yeni park ya da kapatılan park etkisi |
| GET | `/api/v1/ext/whatif/park-at` | `lon`, `lat`, `mode` | Noktadaki mevcut park ve kapatılabilir olup olmadığı |
| POST | `/api/v1/ext/disrupt/evaluate` | gövde: `mode`, `closures`, `presets`, `effect`, `factor`, `buffer_m`, `thresholds`, `portfolio` | Ağ Kesintisi: erişimini kaybeden nüfus, etkilenen kenarlar |
| GET | `/api/v1/ext/sites/pool` | `types`, `ilce`, `audit`, `own`, `area_min`, `area_max`, `need_min`, `q`, `sort`, `limit` | Aday havuzu süzgeci |
| GET | `/api/v1/ext/sites/candidates/{candidate_id}` | `run_id`, `mode` | Aday kartı |
| POST | `/api/v1/ext/shade/analyze` | gövde: `target` {`type`: park/candidate, `id`} ya da geometri, `date`, `hours` | Saatlik gölge payları |
| POST | `/api/v1/ext/coolwalk/route` | gövde: `origin` [boylam, enlem], `destination` {`type`, `id`}, `date`, `time`, `lambda` | En kısa ve serin iki yaya rotası |
| GET | `/api/v1/ext/site3d/scene` | `target`, `id`, `radius`, `date` | 3B sahne (binalar, park, aday) |

Bileşik Senaryo gövdesinde bloklar a → b → c → d sırasıyla eklenir ve `decomposition.steps` her bloğun sıralı katkısını verir. Adımların toplamı `decomposition.total` değerine eşittir; bu toplam aynı zamanda eşik kartlarındaki `pop_delta` değeridir. Katkı sıraya bağlıdır, yanıtta `order_dependent: true` bunu belirtir. En çok 5 yeni park ve 5 kapatılan park verilebilir; `network.presets` için hazır değerler `a06_n2` (Makale 01 A06 N2 kapanma senaryosu) ve `debris_rockfall` (İBB moloz akması / kaya düşmesi bölgeleri) şeklindedir.

```bash
curl -s -X POST "http://127.0.0.1:8765/api/v1/ext/scenario/evaluate" \
  -H "Content-Type: application/json" \
  -d '{"mode":"daily","thresholds":[300,600,900],
       "portfolio":{"run_id":"<RUN_ID>","solution_id":"S0007"},
       "network":{"presets":["a06_n2"],"effect":"remove"}}' -o senaryo.json

# Aynı senaryonun PDF raporu
curl -s -X POST "http://127.0.0.1:8765/api/v1/ext/scenario/report.pdf?lang=tr" \
  -H "Content-Type: application/json" \
  -d '{"mode":"daily","portfolio":{"run_id":"<RUN_ID>","solution_id":"S0007"},"network":{"presets":["a06_n2"]}}' \
  -o bilesik_senaryo.pdf
```

PowerShell ile aynı istek:

```powershell
$body = @{
  mode       = "daily"
  thresholds = @(300, 600, 900)
  portfolio  = @{ run_id = $RUN; solution_id = "S0007" }
  network    = @{ presets = @("a06_n2"); effect = "remove" }
} | ConvertTo-Json -Depth 5
$r = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8765/api/v1/ext/scenario/evaluate" `
     -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
$r.decomposition.steps | Select-Object block, unreachable_delta
$r.totals | Select-Object threshold_s, pop_before, pop_after, pop_delta
```

Windows PowerShell 5.1 gövdeyi varsayılan olarak ANSI kod sayfasıyla gönderdiğinden Türkçe karakter içeren gövdeler yukarıdaki gibi UTF-8 bayt dizisine çevrilmelidir. Kimlik doğrulamalı sunucuda `-Credential (Get-Credential)` eklenir; PowerShell 5.1 Basic başlığını ilk istekte göndermediği için gerekirse başlık elle verilir: `-Headers @{ Authorization = "Basic " + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("ibb_bt:PAROLA")) }`.

### 5.3 Mekânsal analiz

| Yöntem | Yol | Ana parametreler | Ne döner |
|---|---|---|---|
| GET | `/api/v1/ext/spatial/catalog` | yok | Araç kutusundaki göstergeler ve ölçekler |
| GET | `/api/v1/ext/spatial/hotspot` | `scale` (mahalle/h3), `metric`, `weights` (queen/knn), `k`, `permutations`, `seed` | Getis-Ord Gi*, yerel Moran's I, global I |
| GET | `/api/v1/ext/spatial/gaps` | `scale` | Park boşluğu: en yakın parka ağ ve kuş uçuşu mesafe |
| POST | `/api/v1/ext/spatial/zonal` | gövde: `geometry`, `radius_m` | Bölge özeti: nüfus, park alanı, bina, aday, erişim |
| GET | `/api/v1/ext/radial/meta` | yok | Radyal analitik göstergeleri |
| GET | `/api/v1/ext/radial/districts` | `metric` | İlçe gülü verisi |
| GET | `/api/v1/ext/atlas/index` | `ilce` | İlçedeki mahalleler ve `unit_id` değerleri |
| GET | `/api/v1/ext/atlas/card` | `unit_id`, `run_id`, `solution_id`, `geometry` | Mahalle karnesi verisi |
| GET | `/api/v1/mahalle/{unit_id}` | `unit_id` | Mahalle profili |
| GET | `/api/v1/intelligence/units` | `scale`, `metric`, `bbox`, `limit` | Mahalle ya da H3 gösterge tablosu |

Mahalle kimliği `İLÇE|MAHALLE` biçimindedir; URL içinde dikey çizgi `%7C` olarak yazılır:

```bash
curl -s "http://127.0.0.1:8765/api/v1/ext/atlas/index?ilce=ILCE"
curl -s "http://127.0.0.1:8765/api/v1/ext/atlas/card?unit_id=ILCE%7CMAHALLE&run_id=$RUN&solution_id=S0007"
curl -s "http://127.0.0.1:8765/api/v1/ext/spatial/hotspot?scale=mahalle&metric=ag_2sfca&weights=queen&permutations=199&seed=42"
```

### 5.4 CBS araçları

| Yöntem | Yol | Ana parametreler | Ne döner |
|---|---|---|---|
| GET | `/api/v1/map/layers` | yok | Haritadaki katman kataloğu |
| GET | `/api/v1/ext/catalog/items` | `q`, `kind`, `group`, `sort`, `desc`, `limit`, `offset` | Veri kataloğu (100'den fazla kalem) |
| GET | `/api/v1/ext/catalog/item/{item_id}/schema` | `item_id` (ör. `tf.tf_candidates`) | Alan adları, türler, kaynak ve atıf |
| GET | `/api/v1/ext/mapux/datasets` | yok | Öznitelik tablosu ve sorgu için veri kümeleri |
| GET | `/api/v1/ext/mapux/transform` | `x`, `y`, `src` (4326 ya da 5253) | WGS84 ↔ EPSG:5253 dönüşümü |
| GET | `/api/v1/ext/importer/layers` | yok | İçe aktarılmış geçici katmanlar |
| POST | `/api/v1/ext/importer/upload` | çok parçalı form, `file` alanı (.geojson, .json, .csv, .zip Shapefile, .gpkg) | Yeni katmanın kimliği, öğe sayısı, şeması |
| GET | `/api/v1/ext/notes/notes` | `category`, `status`, `bbox`, `mahalle`, `candidate`, `run_id`, `solution_id`, `q` | Plan notları |
| POST | `/api/v1/ext/notes/notes` | gövde: `text`, `geometry`, isteğe bağlı kategori, yazar, bağlam | Yeni not (`201`) |
| GET | `/api/v1/ext/webgis/status` | yok | Web CBS kabuğunun durumu |

```bash
# Katalogda tf_candidates tablosunun şeması
curl -s "http://127.0.0.1:8765/api/v1/ext/catalog/item/tf.tf_candidates/schema"

# Küçük bir GeoJSON dosyasını geçici katman olarak yükleme
curl -s -F "file=@mahalle_gozlemleri.geojson;type=application/geo+json" "http://127.0.0.1:8765/api/v1/ext/importer/upload"
```

## 6. OGC API – Features (QGIS, ArcGIS Pro, GDAL)

Platform, okuduğu katmanların bir bölümünü OGC API – Features Part 1 (Core + GeoJSON) olarak da sunar. Uygunluk sınıfları `http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core` ve `.../conf/geojson` şeklindedir. Giriş sayfası `/api/v1/ext/ogc/`, koleksiyonlar `/api/v1/ext/ogc/collections` adresindedir. Yanıtlar CRS84'tür (boylam, enlem); analitik kopyalar EPSG:5253'te kalır. Eksik değerler `null` olarak gelir, hiçbir değer doldurulmaz.

| Koleksiyon | İçerik |
|---|---|
| `mahalle` | Mahalle karar göstergeleri |
| `h3` | H3 r9 grid (2SFCA) |
| `candidates-protect`, `candidates-upgrade`, `candidates-connect`, `candidates-create` | Aday müdahaleler (Koru, İyileştir, Bağla, Oluştur) |
| `parks` | Kamusal açık alan envanteri |
| `diri-parks` | DİRİ park ve bahçeler |
| `final-frequency-<RUN_ID>` | Nihai gündelik koşu, adayların seçim sıklığı |
| `final-frequency-<RUN_ID_AFET>` | Nihai afet koşu, adayların seçim sıklığı |
| `robust_gundelik`, `robust_afet` | Sağlamlık Atlası, aday seçim payları |
| `equity_gundelik_status_quo`, `equity_afet_status_quo` | Hakkaniyet göstergeleri, mevcut durum (S0000) |
| `standards_mahalle` | Yeşil alan standartları, mahalle, mevcut durum |
| `notes` | Plan notları (salt okunur) |

Öğeler sayfalanır: `limit` varsayılan 1 000, en çok 10 000'dir (aralık dışı değer reddedilmez, sınıra çekilir); `offset` ve `bbox` (CRS84, `minx,miny,maxx,maxy`) desteklenir. `f=json` (varsayılan), `f=geojson` ve `f=csv` biçimleri vardır. Tek öğe `/collections/{cid}/items/{fid}` adresinden gelir. Bütün koleksiyon tek dosya olarak `/api/v1/ext/ogc/export/{cid}.gpkg`, `.geojson` ya da `.csv` biçiminde indirilebilir; GeoPackage dosyası aynı katmanı `{cid}_epsg5253` ve `{cid}_epsg4326` adlarıyla iki kez içerir.

```bash
curl -s "http://127.0.0.1:8765/api/v1/ext/ogc/collections" | python -m json.tool | more
curl -s "http://127.0.0.1:8765/api/v1/ext/ogc/collections/mahalle/items?limit=10&bbox=27.10,38.40,27.16,38.44"
curl -s "http://127.0.0.1:8765/api/v1/ext/ogc/export/robust_gundelik.gpkg" -o robust_gundelik.gpkg
```

GDAL'ın `OAPIF` sürücüsüyle :

```bash
ogrinfo "OAPIF:http://127.0.0.1:8765/api/v1/ext/ogc"
ogrinfo -so "OAPIF:http://127.0.0.1:8765/api/v1/ext/ogc" standards_mahalle
ogr2ogr -f GPKG standartlar.gpkg "OAPIF:http://127.0.0.1:8765/api/v1/ext/ogc" standards_mahalle -t_srs EPSG:5253
ogr2ogr -f GPKG saglamlik.gpkg "OAPIF:http://127.0.0.1:8765/api/v1/ext/ogc" robust_gundelik robust_afet
```

Kimlik doğrulamalı sunucuda GDAL'a `--config GDAL_HTTP_AUTH BASIC --config GDAL_HTTP_USERPWD ibb_bt:PAROLA` verilir. İlk koleksiyon listesi soğuk sunucuda birkaç saniye sürebilir, çünkü nihai koşuların seçim sıklığı katmanları o anda hazırlanır; sonraki listelemeler ara bellekten gelir.

QGIS'te (3.28 ve sonrası):

1. Katman → Katman Ekle → WFS / OGC API – Features Katmanı Ekle.
2. Yeni bağlantı açın. Ad: `PARETİZ`; URL: `http://127.0.0.1:8765/api/v1/ext/ogc`. Sürüm alanında "OGC API – Features" seçin ya da otomatik algılamaya bırakın.
3. Kimlik doğrulamalı sunucuda Kimlik Doğrulama sekmesinde Basic yapılandırması ekleyin.
4. Bağlan düğmesiyle koleksiyonlar listelenir. Katmanı seçip Ekle'ye basın. Büyük katmanlarda "Yalnız harita kapsamındaki öğeleri getir" seçeneği isteği `bbox` ile sınırlar.
5. Analiz için katmanı EPSG:5253'e dışa aktarın ya da doğrudan `.gpkg` dışa aktarımını kullanın; GeoPackage içindeki `_epsg5253` katmanı alan ve mesafe hesabına hazırdır.

ArcGIS Pro 3.x'te Ekle → Bağlantılar → Sunucu → Yeni OGC API Sunucusu yolundan aynı URL girilir. ArcGIS'in desteklemediği bir durum olursa GeoPackage dışa aktarımı her iki yazılımda da doğrudan açılır.

## 7. Köken bloğu ve durum değerleri

Hesaplanan her yanıt bir `provenance` bloğu taşır. Arayüzdeki "Keşifsel" ve "Nihai koşu" rozetleri bu bloktan okunur.

| Alan | Anlamı |
|---|---|
| `method` | Hesabın kısa adı |
| `engine` | Hesabı yapan modül (ör. `engine.ext_scenario`) |
| `inputs` | Kullanılan veri dosyaları ve katmanlar |
| `references` | Yönteme ait kaynaklar |
| `assumptions` | Varsayımlar ve hesap kuralları, düz metin |
| `pending_data` | Henüz bağlanmamış veriler |
| `status` | Aşağıdaki dört değerden biri |
| `status_label` | Durumun Türkçe etiketi |
| `thesis_result` | Platformun kendi hesapladığı her yanıtta `false` |
| `computed_at` | Hesap zamanı (UTC, ISO 8601) |
| `run_id` | Yanıt bir yayımlanmış koşuya dayanıyorsa o koşu |
| `code_revision` | Varsa kod sürümü |

| `status` | Etiket | Ne zaman |
|---|---|---|
| `final_run` | Nihai koşu (paretiz_core) | Yayımlanmış bir `paretiz_core` koşusundan okunan değer. Tez bulgusu sayılması için ayrıca o koşunun sözleşmesinde `research_result_ready` doğru olmalıdır. |
| `exploratory` | Keşifsel · tez sonucu değil | Araçların etkileşimli hesapları (senaryo, etki, mekânsal analiz, OGC kopyaları). |
| `pilot_not_final` | Pilot · nihai değil | Platformun sınırlı tek mahalle pilotu. |
| `prototype_not_final` | Prototip · nihai değil | A11/A12 TİK1 prototip kataloğu. |

`research_result_ready`, koşu tamamlanmış, on doğrulama kapısının hepsi geçmiş ve sözleşme özeti manifestle eşleşiyorsa doğru olur. Aksi hâlde arayüz koşuyu "Nihai sonuç değil" olarak gösterir.

## 8. "Veri yok" kuralı

Bir değer hesaplanamıyorsa JSON'da `null` olarak gelir, sıfırla ya da ortalamayla doldurulmaz. Arayüz bu değerleri "Veri yok" olarak yazar; CSV ve Excel dışa aktarımlarında hücre boş kalır. Örnekler: OD kaydı olmayan kesin dışlama adaylarının erişim etkisi, 30 dakika içinde hiçbir parka ulaşamayan kişilerin Δt değeri, portföy seçilmeden istenen portföy göstergeleri. İstemci tarafında `null` değerleri ortalamaya, toplama ya da sıralamaya katmadan önce ayrıca ele almak gerekir. İlçe tablosunda sıralama yapılırken "Veri yok" hücreleri yönden bağımsız olarak en sona konur.

## 9. Hata kodları

Hata gövdeleri FastAPI biçimindedir (`{"detail": "..."}`), erişim katmanınınkiler `{"code": "...", "message": "..."}` biçimindedir. Ayrıntı metni Türkçedir ve neyin eksik olduğunu söyler.

| Kod | Anlamı | Tipik örnek |
|---|---|---|
| 304 | Değişmedi | `If-None-Match` ile gönderilen ETag hâlâ geçerli |
| 400 | OGC parametresi geçersiz | `bbox` dört sayı değil, `bbox-crs` CRS84 değil, `offset` negatif |
| 401 | Kimlik doğrulama gerekli ya da hatalı | Basic kipinde başlık yok veya parola yanlış (`AUTH_REQUIRED`) |
| 403 | Yalnız yerel erişim | Loopback kipinde başka makineden gelen istek (`LOCAL_ONLY`) |
| 404 | Bulunamadı | Yayımlanmamış `run_id`, koşuda olmayan `solution_id` (ör. `S9999`), bilinmeyen iş ya da koleksiyon, tanımsız bir `/api/` yolu |
| 409 | Kaynak bu işlem için hazır değil ya da çakışma | Bitmemiş paket, föy ya da atlas işinin dosyası istendi; karar oturumu sınırı (100) doldu; tahsis dosyası doğrulanamadı; not deposuna yazılamadı |
| 413 | İstek ya da çıktı boyut sınırını aşıyor | 25 MB'tan büyük yükleme, geçici depo 30 katman / 500 MB sınırı, gölge veya 3B sahne için fazla büyük hedef alan, 15 MB'ı aşacak çevrimdışı pano |
| 415 | Desteklenmeyen dosya türü | İçe aktarmada `.txt` gibi bir uzantı |
| 422 | Parametre ya da gövde geçersiz | Sayı beklenen yerde metin (`threshold=abc`), 1–3 dışında çözüm sayısı, ağa 300 m'den uzak başlangıç noktası, 500'den fazla öğeli ZIP |
| 429 | Çok fazla eşzamanlı iş | Aynı anda en çok 2 paket ya da 2 föy işi; yanıt `Retry-After` başlığı taşır (paket 15 s, föy 10 s) |
| 502 | Koşu sözleşmesi geçersiz | Yayımlanmış kopyanın sözleşmesi şemayla uyuşmuyor |
| 503 | Kaynak geçici olarak kullanılamıyor | Veri dosyası okunamadı, ağ henüz yüklenmedi, yayımlanmış koşu deposu okunamadı, `PARETIZ_AUTH_FILE` gösterdiği dosya yok (`AUTH_MISCONFIGURED`) |

503 alan bir isteği birkaç saniye sonra tekrarlamak çoğu zaman yeterlidir; araçların `.../status?warm=true` uçları yüklemeyi önceden başlatır.

## 10. Dosya çıktıları

| Biçim | Rota | Not |
|---|---|---|
| PDF | `GET /api/v1/final-runs/{run_id}/portfolios/{solution_id}/scorecard.pdf?lang=tr` | Portföy karnesi (A4) |
| PDF | `GET /api/v1/ext/dossier/dossier.pdf?run_id=&solutions=&sections=&lang=` | Karar Dosyası, en çok 3 çözüm |
| DOCX | `GET /api/v1/ext/dossier/dossier.docx?...` | Karar Dosyası, düzenlenebilir |
| HTML | `GET /api/v1/ext/dossier/dossier.html?...` | Karar Dosyası, tek dosya |
| PPTX | `GET /api/v1/ext/deck/deck.pptx?run_id=&solutions=&lang=` | Sunum destesi; `X-Deck-Slides` başlığı slayt sayısını verir |
| XLSX | `GET /api/v1/ext/cockpit/summary.xlsx?mode=&run_id=&solution_id=&lang=` | Karar Panosu, 7 sayfa |
| XLSX / CSV | `GET /api/v1/ext/districts/table.xlsx` ve `table.csv` (`mode=both` önce ve sonra) | İlçe Karşılaştırma |
| XLSX / CSV | `GET /api/v1/ext/feasible/risk.xlsx` ve `risk.csv` | Uygulanabilirlik riskleri |
| CSV | `equity/mahalle.csv`, `crowding/facilities.csv`, `flows/lines.csv`, `robust/matrix.csv`, `standards/evaluate.csv`, `budget/curve.csv`, `evidence/matrix.csv`, `catalog/catalog.csv`, `decide/log.csv`, `decide/sessions.csv`, `notes/export.csv` | Araç tabloları |
| GeoJSON | `notes/export.geojson`, `importer/layer/{layer_id}.geojson`, `ogc/export/{cid}.geojson` | Vektör katmanlar |
| GPKG | `GET /api/v1/ext/ogc/export/{cid}.gpkg` | İki CRS'te aynı katman |
| PDF | `POST /api/v1/ext/scenario/report.pdf`, `whatif/report.pdf`, `disrupt/report.pdf` (`?lang=`) | Senaryo raporları; gövde `evaluate` ile aynı |
| PDF | `GET /api/v1/ext/atlas/card.pdf?unit_id=&lang=` | Tek mahalle karnesi |
| PDF | `GET /api/v1/ext/atlas/atlas.pdf?ilce=` ya da `POST /api/v1/ext/atlas/jobs` → `GET .../jobs/{job_id}` → `GET .../jobs/{job_id}/pdf` | İlçe atlası; uzun sürdüğünden iş olarak |
| PDF | `POST /api/v1/ext/sheets/jobs` → `GET .../jobs/{job_id}` → `GET .../jobs/{job_id}/pdf` | Müdahale föyleri |
| ZIP | `POST /api/v1/ext/bundle/jobs` → `GET .../jobs/{job_id}` → `GET .../jobs/{job_id}/download` | Teslim Paketi: PDF, Excel, GeoPackage, MANIFEST, README |
| HTML | `GET /api/v1/ext/offline/dashboard.html?run_id=&solutions=&lang=` | Sunucusuz açılan çevrimdışı pano, 1–3 portföy |

Uzun süren çıktılar iş olarak çalışır. `POST .../jobs` hemen bir `job_id` ve `status: running` döner; durum ucu `queued`, `running`, `done`, `error` ya da `cancelled` değerlerinden birini verir. İş bitmeden dosya istenirse `409` gelir. Paket işi `POST /api/v1/ext/bundle/jobs/{job_id}/cancel` ile durdurulabilir.

```bash
JOB=$(curl -s -X POST http://127.0.0.1:8765/api/v1/ext/bundle/jobs -H "Content-Type: application/json" \
      -d '{"run_id":"<RUN_ID>","solution_id":"S0007","lang":"tr"}' | python -c "import sys,json;print(json.load(sys.stdin)['job_id'])")
curl -s http://127.0.0.1:8765/api/v1/ext/bundle/jobs/$JOB            # status: running → done
curl -s http://127.0.0.1:8765/api/v1/ext/bundle/jobs/$JOB/download -o paretiz_teslim_S0007.zip
```

İndirme yanıtı `X-Paretiz-Status: exploratory` ve sözleşme özetini taşıyan `X-Bundle-Contract-Sha256` başlıklarıyla gelir.

## 11. Sınırlar

| Konu | Sınır | Aşılınca |
|---|---|---|
| Teslim paketi işleri | Aynı anda en çok 2 (kuyrukta ya da çalışan); son 3 bitmiş paket saklanır | 429 |
| Teslim paketi boyutu | 300 MB | İş `error` durumuna geçer |
| Föy işleri | Aynı anda en çok 2; elle girilen liste en çok 60 aday, portföy en çok 400 müdahale, ham liste 500 öğe / 64 KB | 429 / 422 |
| Karar Dosyası, sunum destesi, çevrimdışı pano | En çok 3 çözüm | 422 |
| Çevrimdışı pano | 15 MB | 413 |
| İçe aktarma | Dosya 25 MB, ZIP açılmış hâli 125 MB ve 500 öğe, katman başına 50 000 öğe; geçici depoda en çok 30 katman ve 500 MB | 413 / 422 |
| Karar oturumları | Oturum başına 64 KB, en çok 100 oturum | 422 / 409 |
| Notlar | Metin 2 000, yazar 80 karakter; en çok 20 kategori; geometri en çok 2 000 köşe | 422 |
| Bileşik Senaryo | En çok 5 yeni park, 5 kapatılan park; 30 dakika (1 800 s) erişim kesimi | 422 |
| Ağ Kesintisi | En çok 30 çizilmiş kapanma, kapanma çevresi en çok 200 km | 422 |
| Gölge ve Güneş | Çizilen alan 1 km², hedef alan 2 km², gölge kutusu 2,5 km², en çok 40 000 hücre, 2 000 köşe | 413 / 422 |
| Serin Yürüyüş | Başlangıç ağa en çok 300 m, uç noktalar arası en çok 4 km | 422 / 413 |
| OGC öğeleri | `limit` en çok 10 000 (sınıra çekilir) | |
| Veri kataloğu | `limit` 1–5 000 | 422 |
| Bütçe eğrisi | En çok 400 adım | 422 |
| Tahsis akışları | `top` en çok 20 000 çizgi | 422 |

Sunucu tek kullanıcılı bir yerel çalışma için tasarlanmıştır. Kurum içinde birden fazla kişiye açılacaksa iş sınırları bilinçli olarak düşük tutulmuştur; yoğun dışa aktarma işleri sırayla çalıştırılmalıdır.

## 12. Bu kılavuz nasıl doğrulandı

Rota tabloları ve Ek A, `TestClient(create_app()).get("/openapi.json")` çıktısından alındı. Tablolardaki ve örneklerdeki rotalar geçici not, karar günlüğü, oturum ve içe aktarma depolarıyla açılan bir `TestClient` üzerinden çağrılarak denetlendi; OGC uçları GDAL `OAPIF` sürücüsüyle okundu.

## English summary

PARETİZ exposes a read-only HTTP API (FastAPI, version 3.0.0) over published `paretiz_core` runs and the platform's data layers; no endpoint runs an optimisation. Start it with `py -3.13 -m uvicorn api.main:app --app-dir platform --host 127.0.0.1 --port 8765` or `start_local.ps1`. By default only loopback clients are served (other addresses get 403 `LOCAL_ONLY`); setting `PARETIZ_AUTH_FILE` switches to HTTP Basic with PBKDF2-hashed users (`py -3.13 -m api.access add-user NAME`), which should sit behind a TLS reverse proxy. `/api/health` is always open and returns the version, the source fingerprint (used by the UI's reload prompt and by the browser test suite to refuse stale servers) and the auth mode. Interactive docs are at `/docs`, the contract at `/openapi.json` (268 operations, 200 of them under `/api/v1/ext/*`, listed in Appendix A).

Section 5 tabulates the main routes of the four tool groups (decision and portfolio, scenario and impact, spatial analysis, GIS tools) with key parameters and payloads, with curl and PowerShell examples using the daily final run `<RUN_ID>` and portfolio `S0007`. Section 6 documents the OGC API – Features service (16 collections, including the robustness, equity, standards and notes collections), with GDAL `OAPIF`, QGIS and ArcGIS Pro instructions and GeoPackage exports carrying both EPSG:5253 and EPSG:4326 layers. Every computed payload carries a `provenance` block whose `status` is `final_run`, `exploratory`, `pilot_not_final` or `prototype_not_final`; missing values are `null` ("Veri yok") and are never imputed. Sections 9–11 list error codes (400, 401, 403, 404, 409, 413, 415, 422, 429, 502, 503), file exports (PDF, DOCX, PPTX, XLSX, CSV, GeoJSON, GPKG, ZIP, HTML) and limits (two concurrent bundle and sheet jobs, 25 MB uploads, 15 MB offline dashboard, 300 MB bundles). Every route and example in this guide was called through `TestClient` and returned the expected status code.

## Ek A. Bütün `/api/v1/ext/*` rotaları

Toplam 200 işlem, 35 araç. Tablo `/openapi.json` dosyasından üretildi (sıra araç adına göre).

### Mahalle Karnesi ve Atlas (`atlas`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/atlas/status` | Atlas Status |
| GET | `/api/v1/ext/atlas/index` | Atlas Index |
| GET | `/api/v1/ext/atlas/locate` | Atlas Locate |
| GET | `/api/v1/ext/atlas/card` | Atlas Card |
| GET | `/api/v1/ext/atlas/card.pdf` | Atlas Card Pdf |
| GET | `/api/v1/ext/atlas/atlas.pdf` | Atlas Atlas Pdf |
| POST | `/api/v1/ext/atlas/jobs` | Atlas Job Start |
| GET | `/api/v1/ext/atlas/jobs/{job_id}` | Atlas Job |
| GET | `/api/v1/ext/atlas/jobs/{job_id}/pdf` | Atlas Job Pdf |

### Bütçe–Kazanç Eğrisi (`budget`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/budget/status` | Budget Status |
| GET | `/api/v1/ext/budget/curve` | Budget Curve |
| GET | `/api/v1/ext/budget/curve.csv` | Budget Curve Csv |
| GET | `/api/v1/ext/budget/query` | Budget Query |

### Teslim Paketi (`bundle`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/bundle/status` | Bundle Status |
| POST | `/api/v1/ext/bundle/jobs` | Bundle Start |
| GET | `/api/v1/ext/bundle/jobs/{job_id}` | Bundle Job |
| POST | `/api/v1/ext/bundle/jobs/{job_id}/cancel` | Bundle Cancel |
| GET | `/api/v1/ext/bundle/jobs/{job_id}/download` | Bundle Download |

### Veri Kataloğu (`catalog`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/catalog/status` | Catalog Status |
| GET | `/api/v1/ext/catalog/items` | Catalog Items |
| GET | `/api/v1/ext/catalog/item/{item_id}/schema` | Catalog Item Schema |
| GET | `/api/v1/ext/catalog/item/{item_id}` | Catalog Item |
| GET | `/api/v1/ext/catalog/catalog.csv` | Catalog Csv |

### Karar Panosu (`cockpit`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/cockpit/status` | Cockpit Status |
| GET | `/api/v1/ext/cockpit/summary` | Cockpit Summary |
| GET | `/api/v1/ext/cockpit/sensitivity` | Cockpit Sensitivity |
| GET | `/api/v1/ext/cockpit/summary.xlsx` | Cockpit Xlsx |

### Serin Yürüyüş (`coolwalk`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/coolwalk/status` | Coolwalk Status |
| POST | `/api/v1/ext/coolwalk/route` | Coolwalk Route |
| POST | `/api/v1/ext/coolwalk/park_access` | Coolwalk Park Access |

### Park Kapasite Baskısı (`crowding`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/crowding/status` | Crowding Status |
| GET | `/api/v1/ext/crowding/runs` | Crowding Runs |
| GET | `/api/v1/ext/crowding/solutions` | Crowding Solutions |
| GET | `/api/v1/ext/crowding/evaluate` | Crowding Evaluate |
| GET | `/api/v1/ext/crowding/facilities.csv` | Crowding Csv |

### Karar Odası (`decide`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/decide/status` | Decide Status |
| GET | `/api/v1/ext/decide/runs` | Decide Runs |
| GET | `/api/v1/ext/decide/front-summary` | Decide Front Summary |
| POST | `/api/v1/ext/decide/navigate` | Decide Navigate |
| POST | `/api/v1/ext/decide/bounds` | Decide Bounds |
| GET | `/api/v1/ext/decide/tradeoffs` | Decide Tradeoffs |
| POST | `/api/v1/ext/decide/group` | Decide Group |
| POST | `/api/v1/ext/decide/weight-robustness` | Decide Weights |
| POST | `/api/v1/ext/decide/similar` | Decide Similar |
| GET | `/api/v1/ext/decide/baselines` | Decide Baselines |
| GET | `/api/v1/ext/decide/baselines/sites` | Decide Baseline Sites |
| GET | `/api/v1/ext/decide/sessions` | Decide Sessions |
| POST | `/api/v1/ext/decide/sessions` | Decide Session Save |
| GET | `/api/v1/ext/decide/sessions/verify` | Decide Sessions Verify |
| GET | `/api/v1/ext/decide/sessions.csv` | Decide Sessions Csv |
| POST | `/api/v1/ext/decide/sessions/validate` | Decide Session Validate |
| GET | `/api/v1/ext/decide/sessions/by-name` | Decide Session Get Q |
| DELETE | `/api/v1/ext/decide/sessions/by-name` | Decide Session Delete Q |
| GET | `/api/v1/ext/decide/sessions/{name}` | Decide Session Get |
| DELETE | `/api/v1/ext/decide/sessions/{name}` | Decide Session Delete |
| GET | `/api/v1/ext/decide/log` | Decide Log |
| POST | `/api/v1/ext/decide/log` | Decide Log Add |
| GET | `/api/v1/ext/decide/log/verify` | Decide Log Verify |
| GET | `/api/v1/ext/decide/log.csv` | Decide Log Csv |
| GET | `/api/v1/ext/decide/log.json` | Decide Log Json |

### Sunum Destesi (`deck`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/deck/status` | Deck Status |
| GET | `/api/v1/ext/deck/deck.pptx` | Deck Pptx |

### Ağ Kesintisi (`disrupt`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/disrupt/status` | Disrupt Status |
| GET | `/api/v1/ext/disrupt/preset/{preset_id}` | Disrupt Preset |
| POST | `/api/v1/ext/disrupt/evaluate` | Disrupt Evaluate |
| POST | `/api/v1/ext/disrupt/report.pdf` | Disrupt Report |

### İlçe Karşılaştırma (`districts`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/districts/status` | Districts Status |
| GET | `/api/v1/ext/districts/solutions` | Districts Solutions |
| GET | `/api/v1/ext/districts/table` | Districts Table |
| GET | `/api/v1/ext/districts/geojson` | Districts Geojson |
| GET | `/api/v1/ext/districts/table.csv` | Districts Table Csv |
| GET | `/api/v1/ext/districts/table.xlsx` | Districts Table Xlsx |

### Karar Dosyası (`dossier`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/dossier/status` | Dossier Status |
| GET | `/api/v1/ext/dossier/preview` | Dossier Preview |
| GET | `/api/v1/ext/dossier/dossier.pdf` | Dossier Pdf |
| GET | `/api/v1/ext/dossier/dossier.html` | Dossier Html |
| GET | `/api/v1/ext/dossier/dossier.docx` | Dossier Docx |

### Hakkaniyet Etkisi (`equity`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/equity/status` | Equity Status |
| GET | `/api/v1/ext/equity/solutions` | Equity Solutions |
| GET | `/api/v1/ext/equity/summary` | Equity Summary |
| GET | `/api/v1/ext/equity/mahalle` | Equity Mahalle |
| GET | `/api/v1/ext/equity/compare` | Equity Compare |
| GET | `/api/v1/ext/equity/mahalle.csv` | Equity Mahalle Csv |

### Kanıt Gezgini (`evidence`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/evidence/status` | Evidence Status |
| GET | `/api/v1/ext/evidence/matrix` | Evidence Matrix |
| GET | `/api/v1/ext/evidence/matrix.csv` | Evidence Matrix Csv |
| GET | `/api/v1/ext/evidence/lineage` | Evidence Lineage |
| GET | `/api/v1/ext/evidence/run` | Evidence Run |
| GET | `/api/v1/ext/evidence/hv` | Evidence Hv |
| GET | `/api/v1/ext/evidence/verify` | Evidence Verify |

### Uygulanabilirlik (`feasible`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/feasible/status` | Feasible Status |
| GET | `/api/v1/ext/feasible/solutions` | Feasible Solutions |
| GET | `/api/v1/ext/feasible/front` | Feasible Front |
| GET | `/api/v1/ext/feasible/portfolio` | Feasible Portfolio |
| GET | `/api/v1/ext/feasible/risk.csv` | Feasible Risk Csv |
| GET | `/api/v1/ext/feasible/risk.xlsx` | Feasible Risk Xlsx |

### Tahsis Akışları (`flows`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/flows/status` | Flows Status |
| GET | `/api/v1/ext/flows/solutions` | Flows Solutions |
| GET | `/api/v1/ext/flows/lines` | Flows Lines |
| GET | `/api/v1/ext/flows/lines.csv` | Flows Lines Csv |
| GET | `/api/v1/ext/flows/units` | Flows Units |
| GET | `/api/v1/ext/flows/summary` | Flows Summary |
| GET | `/api/v1/ext/flows/mahalle/{unit_id}` | Flows Mahalle |
| GET | `/api/v1/ext/flows/facility/{facility_id}` | Flows Facility |

### 3B Cephe (`front3d`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/front3d/front` | Front3D Front |
| GET | `/api/v1/ext/front3d/membership` | Front3D Membership |
| GET | `/api/v1/ext/front3d/portfolio` | Front3D Portfolio |
| GET | `/api/v1/ext/front3d/cross` | Front3D Cross |

### Veri İçe Aktarma (`importer`)

| Yöntem | Yol | Özet |
|---|---|---|
| POST | `/api/v1/ext/importer/upload` | Importer Upload |
| GET | `/api/v1/ext/importer/layers` | Importer Layers |
| GET | `/api/v1/ext/importer/layer/{layer_id}.geojson` | Importer Layer Geojson |
| GET | `/api/v1/ext/importer/layer/{layer_id}/schema` | Importer Layer Schema |
| DELETE | `/api/v1/ext/importer/layer/{layer_id}` | Importer Layer Delete |
| GET | `/api/v1/ext/importer/layer/{layer_id}/zonal` | Importer Layer Zonal |
| GET | `/api/v1/ext/importer/layer/{layer_id}/near-parks` | Importer Layer Near Parks |

### Harita araçları (`mapux`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/mapux/datasets` | Mapux Datasets |
| GET | `/api/v1/ext/mapux/dataset` | Mapux Dataset |
| GET | `/api/v1/ext/mapux/transform` | Mapux Transform |

### Plan Notları (`notes`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/notes/status` | Notes Status |
| GET | `/api/v1/ext/notes/categories` | Notes Get Categories |
| PUT | `/api/v1/ext/notes/categories` | Notes Put Categories |
| GET | `/api/v1/ext/notes/notes` | Notes List |
| POST | `/api/v1/ext/notes/notes` | Notes Create |
| GET | `/api/v1/ext/notes/notes/{note_id}` | Notes Get |
| PATCH | `/api/v1/ext/notes/notes/{note_id}` | Notes Patch |
| POST | `/api/v1/ext/notes/notes/{note_id}/reply` | Notes Reply |
| POST | `/api/v1/ext/notes/notes/{note_id}/vote` | Notes Vote |
| GET | `/api/v1/ext/notes/export.geojson` | Notes Export Geojson |
| GET | `/api/v1/ext/notes/export.csv` | Notes Export Csv |
| GET | `/api/v1/ext/notes/verify` | Notes Verify |
| GET | `/api/v1/ext/notes/heat` | Notes Heat |

### Çevrimdışı Pano (`offline`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/offline/status` | Offline Status |
| GET | `/api/v1/ext/offline/dashboard.html` | Offline Dashboard |

### OGC API – Features (`ogc`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/ogc/` | Ogc Landing |
| GET | `/api/v1/ext/ogc/conformance` | Ogc Conformance |
| GET | `/api/v1/ext/ogc/collections` | Ogc Collections |
| GET | `/api/v1/ext/ogc/collections/{cid}` | Ogc Collection |
| GET | `/api/v1/ext/ogc/collections/{cid}/items` | Ogc Items |
| GET | `/api/v1/ext/ogc/collections/{cid}/items/{fid}` | Ogc Item |
| GET | `/api/v1/ext/ogc/export/{cid}.gpkg` | Ogc Export Gpkg |
| GET | `/api/v1/ext/ogc/export/{cid}.geojson` | Ogc Export Geojson |
| GET | `/api/v1/ext/ogc/export/{cid}.csv` | Ogc Export Csv |

### Etaplama (`phasing`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/phasing/status` | Phasing Status |
| POST | `/api/v1/ext/phasing/plan` | Phasing Plan |
| POST | `/api/v1/ext/phasing/compare-rules` | Phasing Compare Rules |
| POST | `/api/v1/ext/phasing/plan.csv` | Phasing Plan Csv |

### Radyal analitik (`radial`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/radial/meta` | Radial Meta |
| GET | `/api/v1/ext/radial/hierarchy` | Radial Hierarchy |
| GET | `/api/v1/ext/radial/districts` | Radial Districts |
| GET | `/api/v1/ext/radial/profile/{unit_id}` | Radial Profile |
| GET | `/api/v1/ext/radial/profiles` | Radial Profiles |

### Sağlamlık Atlası (`robust`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/robust/status` | Robust Status |
| GET | `/api/v1/ext/robust/matrix` | Robust Matrix |
| GET | `/api/v1/ext/robust/candidate/{candidate_id}` | Robust Candidate |
| GET | `/api/v1/ext/robust/dual-role` | Robust Dual Role |
| GET | `/api/v1/ext/robust/matrix.csv` | Robust Matrix Csv |

### Bileşik Senaryo (`scenario`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/scenario/status` | Scenario Status |
| GET | `/api/v1/ext/scenario/runs` | Scenario Runs |
| POST | `/api/v1/ext/scenario/evaluate` | Scenario Evaluate |
| POST | `/api/v1/ext/scenario/report.pdf` | Scenario Report |

### Gölge ve Güneş (`shade`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/shade/status` | Shade Status |
| GET | `/api/v1/ext/shade/sun` | Shade Sun |
| POST | `/api/v1/ext/shade/analyze` | Shade Analyze |
| POST | `/api/v1/ext/shade/sunhours` | Shade Sunhours |
| GET | `/api/v1/ext/shade/shadows` | Shade Shadows |

### Müdahale Föyleri (`sheets`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/sheets/status` | Sheets Status |
| GET | `/api/v1/ext/sheets/resolve` | Sheets Resolve |
| GET | `/api/v1/ext/sheets/sheets.pdf` | Sheets Sync |
| POST | `/api/v1/ext/sheets/jobs` | Sheets Job Start |
| GET | `/api/v1/ext/sheets/jobs/{job_id}` | Sheets Job |
| GET | `/api/v1/ext/sheets/jobs/{job_id}/pdf` | Sheets Job Pdf |
| GET | `/api/v1/ext/sheets/preview.png` | Sheets Preview |

### 3B Alan Görünümü (`site3d`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/site3d/status` | Site3D Status |
| GET | `/api/v1/ext/site3d/scene` | Site3D Scene |
| GET | `/api/v1/ext/site3d/sun` | Site3D Sun |

### Aday Alan Gezgini (`sites`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/sites/status` | Sites Status |
| GET | `/api/v1/ext/sites/facets` | Sites Facets |
| GET | `/api/v1/ext/sites/pool` | Sites Pool |
| GET | `/api/v1/ext/sites/candidates/{candidate_id}` | Sites Candidate |
| GET | `/api/v1/ext/sites/mahalle` | Sites Mahalle |
| POST | `/api/v1/ext/sites/sketch/evaluate` | Sites Evaluate |

### Mekânsal Analiz Araç Kutusu (`spatial`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/spatial/catalog` | Ext Spatial Catalog |
| POST | `/api/v1/ext/spatial/zonal` | Ext Spatial Zonal |
| GET | `/api/v1/ext/spatial/hotspot` | Ext Spatial Hotspot |
| GET | `/api/v1/ext/spatial/gaps` | Ext Spatial Gaps |
| POST | `/api/v1/ext/spatial/band-coverage` | Ext Spatial Band Coverage |

### Yeşil Alan Standartları (`standards`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/standards/status` | Standards Status |
| GET | `/api/v1/ext/standards/rules` | Standards Rules |
| GET | `/api/v1/ext/standards/evaluate` | Standards Evaluate |
| GET | `/api/v1/ext/standards/summary` | Standards Summary |
| GET | `/api/v1/ext/standards/evaluate.csv` | Standards Evaluate Csv |

### Isınma (`warmup`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/warmup/status` | Warmup Status |

### Web CBS kabuğu (`webgis`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/webgis/manifest.webmanifest` | Webgis Manifest |
| GET | `/api/v1/ext/webgis/icon.svg` | Webgis Icon |
| GET | `/api/v1/ext/webgis/search-index` | Webgis Search Index |
| GET | `/api/v1/ext/webgis/status` | Webgis Status |

### Hızlı Etki (`whatif`)

| Yöntem | Yol | Özet |
|---|---|---|
| GET | `/api/v1/ext/whatif/status` | Whatif Status |
| GET | `/api/v1/ext/whatif/park-at` | Whatif Park At |
| POST | `/api/v1/ext/whatif/evaluate` | Whatif Evaluate |
| POST | `/api/v1/ext/whatif/report.pdf` | Whatif Report |
