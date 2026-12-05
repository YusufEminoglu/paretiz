/* PARETİZ ext module: decide — Karar Odası / Decision Room.
 *
 * Interpretable navigation over the published Pareto fronts: aspiration levels
 * (reference point, augmented ASF), bounds filter, k-NN trade-offs, stakeholder
 * profiles with a consensus set, Monte Carlo weight robustness and a local
 * hash-chained decision log. It only selects among existing nondominated
 * solutions; nothing is generated, re-optimised or labelled best.
 * Backend: /api/v1/ext/decide/* (api/extensions/decide.py, engine/ext_decide.py).
 * Emits ext.emit("portfolio", {run_id, solution_id, candidate_ids}).
 */
(function () {
  "use strict";
  const P = window.PARETIZ;
  if (!P || !P.ext) return;
  const ext = P.ext;
  const t = (k, p) => ext.t(k, p);
  const esc = ext.esc;
  const API = "/api/v1/ext/decide";
  const TABS = ["asp", "bounds", "trade", "group", "weights", "log", "similar", "baselines"];
  const MAX_PROFILES = 5;
  const AUTHOR_KEY = "paretiz_ext_decide_author_v1";
  const SRC = "ext-decide-sites";
  // The app's module router rewrites location.hash (#scene …) during start-up, so a shared #decide= link is read now.
  const BOOT_HASH = (() => {
    if (/^#decide=/.test(location.hash || "")) return location.hash;
    try { const nav = performance.getEntriesByType("navigation")[0]; return nav ? new URL(nav.name).hash : ""; } catch (_) { return ""; }
  })();
  const BOUND_TWIN = { bmin: "bminn", bminn: "bmin", bmax: "bmaxn", bmaxn: "bmax" };

  ext.strings({
    tr: {
      "decide.title": "Karar Odası",
      "decide.subtitle": "Yayımlanmış Pareto cephesinde istek düzeyi, sınır, ödünleşim, paydaş ve ağırlık gezinmesi",
      "decide.tabs": "Karar Odası sekmeleri",
      "decide.tab.asp": "İstek düzeyi",
      "decide.tab.bounds": "Sınırlar",
      "decide.tab.trade": "Ödünleşim",
      "decide.tab.group": "Paydaşlar",
      "decide.tab.weights": "Ağırlık sağlamlığı",
      "decide.tab.log": "Karar günlüğü",
      "decide.run": "Yayımlanmış koşu",
      "decide.run.gundelik": "Gündelik",
      "decide.run.afet": "Afet",
      "decide.run.other": "Diğer",
      "decide.run.opt": "{mode} · {title} · {n} çözüm{flag}",
      "decide.run.final": "",
      "decide.run.not_final": " · nihai değil",
      "decide.run.superseded": " · yerine yenisi var",
      "decide.run.none": "Yayımlanmış koşu yok.",
      "decide.open_explorer": "Pareto gezginini aç",
      "decide.intro": "Bu oda yalnız yayımlanmış koşunun baskın olmayan çözümleri arasında seçim yapmanıza yardım eder; yeni çözüm üretmez. Seçim sizindir.",
      "decide.loading": "Cephe yükleniyor…",
      "decide.n_solutions": "{n} baskın olmayan çözüm",
      "decide.n_excluded": "{n} çözüm eksik amaç değeri nedeniyle dışarıda (Veri yok).",
      "decide.sense.min": "küçük olan iyi",
      "decide.sense.max": "büyük olan iyi",
      "decide.ideal": "ideal",
      "decide.nadir": "nadir",
      "decide.obj.U": "Karşılanmayan ağırlıklı talep (U)",
      "decide.obj.C": "Kişi başı ortalama ağ maliyeti (C)",
      "decide.obj.R": "Üst kuyruk erişim riski (R)",
      "decide.obj.Q": "Bağıl uygulama maliyeti (Q)",
      "decide.unit.weighted persons": "ağırlıklı kişi",
      "decide.unit.seconds": "sn",
      "decide.unit.relative_proxy_only": "bağıl vekil, TL değil",
      "decide.use": "Kullan",
      "decide.use_hint": "Kullanılmayan amaç için istek düzeyi kötü uç (nadir) kabul edilir.",
      "decide.reset": "Ortancaya dön",
      "decide.nav.closest": "İstek düzeyine en yakın çözüm",
      "decide.nav.none_active": "En az bir amaç için istek düzeyi seçin.",
      "decide.nav.met": "karşılandı",
      "decide.nav.not_met": "karşılanmadı",
      "decide.nav.all_met": "Tüm istek düzeyleri karşılanıyor. Cephede tümünü karşılayan {n} çözüm var.",
      "decide.nav.not_all_met": "Bu istek düzeylerinin tümünü aynı anda karşılayan çözüm cephede yok; gösterilen çözüm başarı ölçeklendirme işlevine göre en az sapandır.",
      "decide.nav.distance": "İstek noktasına uzaklık (normalleştirilmiş)",
      "decide.nav.alts": "Yakın seçenekler",
      "decide.nav.asf_note": "Artırılmış başarı ölçeklendirme işlevi (Wierzbicki, ρ = 10⁻⁶), normalleştirilmiş cephede birim ağırlıkla. Sonuç bir öneri değil, verdiğiniz istek düzeylerine en yakın mevcut çözümdür.",
      "decide.sol.id": "Çözüm",
      "decide.sol.create": "Oluştur",
      "decide.sol.upgrade": "İyileştir",
      "decide.sol.position": "Cephedeki konum (0 ideal, 1 nadir)",
      "decide.show_map": "Haritada göster",
      "decide.hide_map": "Haritadan kaldır",
      "decide.map_loading": "Portföy geometrisi yükleniyor…",
      "decide.map_empty": "Bu portföyün haritalanabilir adayı yok.",
      "decide.map_shown": "{id}: {n} aday haritada.",
      "decide.to_trade": "Ödünleşime bak",
      "decide.to_log": "Not ekle",
      "decide.make_current": "Bu çözümü seç",
      "decide.current": "Seçili çözüm: {id}",
      "decide.no_current": "Henüz çözüm seçilmedi. İstek düzeyi sekmesinden ya da bir tablodan seçin.",
      "decide.b.intro": "Her amaç için kabul aralığını daraltın; aralıkta kalan çözüm sayısı anında güncellenir.",
      "decide.b.min": "en az",
      "decide.b.max": "en çok",
      "decide.b.survivors": "{n} / {m} çözüm sınırların içinde",
      "decide.b.none": "Bu sınırlar içinde çözüm kalmadı.",
      "decide.b.x": "Yatay eksen",
      "decide.b.y": "Dikey eksen",
      "decide.b.all": "Tüm cephe",
      "decide.b.in": "Sınır içi",
      "decide.b.cur": "Seçili",
      "decide.b.reset": "Sınırları sıfırla",
      "decide.b.click_hint": "Grafikte bir noktaya tıklayarak o çözümü seçebilirsiniz.",
      "decide.tr.intro": "Seçili çözümün normalleştirilmiş cephedeki en yakın {k} komşusu. Δ = komşu − seçili, gerçek birimlerde.",
      "decide.tr.neighbour": "Komşu",
      "decide.tr.dist": "Uzaklık",
      "decide.tr.pair": "Ödünleşim çifti",
      "decide.tr.gain": "Kazanılan",
      "decide.tr.give": "Verilen",
      "decide.tr.rate_title": "1 birim {give} karşılığı kazanılan {gain}",
      "decide.tr.no_pair": "Bu çift için komşular arasında ödünleşim yok (iki amaçta birlikte iyileşme ya da kötüleşme).",
      "decide.tr.note": "Oran iki somut çözüm arasındaki farkın oranıdır; türev ya da marjinal fiyat değildir.",
      "decide.tr.better": "daha iyi",
      "decide.tr.worse": "daha kötü",
      "decide.g.intro": "En çok beş paydaş profili tanımlayın. Bir profil, çözüm tüm eşiklerini karşılıyorsa onu kabul eder.",
      "decide.g.add": "Profil ekle",
      "decide.g.remove": "Profili sil",
      "decide.g.name": "Profil adı",
      "decide.g.default_name": "Paydaş {n}",
      "decide.g.kind": "Tercih biçimi",
      "decide.g.kind.asp": "Eşik (istek düzeyi)",
      "decide.g.kind.bounds": "Aralık (en az–en çok)",
      "decide.g.thr.min": "en çok",
      "decide.g.thr.max": "en az",
      "decide.g.empty_profile": "{name}: en az bir eşik girin.",
      "decide.g.run": "Uzlaşıyı hesapla",
      "decide.g.max": "En çok {n} profil.",
      "decide.g.consensus": "Uzlaşı kümesi: {n} çözüm tüm profillerce kabul ediliyor.",
      "decide.g.consensus_empty": "Uzlaşı kümesi boş: hiçbir çözüm tüm profillerce kabul edilmiyor. En çok profilin ({k}/{p}) kabul ettiği {n} çözüm aşağıda.",
      "decide.g.nobody": "Uzlaşı kümesi boş ve hiçbir profil hiçbir çözümü kabul etmiyor; eşikleri gevşetin.",
      "decide.g.per_profile": "{name}: {n} çözüm",
      "decide.g.hist": "Kaç profilin kabul ettiği · çözüm sayısı",
      "decide.g.hist_x": "Kabul eden profil sayısı",
      "decide.g.accepted_by": "Kabul eden",
      "decide.w.intro": "Ağırlık belirsizliği altında post-hoc sıralama sıklığı; Pareto kümesinin yerine geçmez.",
      "decide.w.alpha": "Dirichlet α",
      "decide.w.alpha1": "α = 1 (geniş belirsizlik)",
      "decide.w.alpha5": "α = 5 (orta)",
      "decide.w.alpha20": "α = 20 (eşit ağırlık çevresinde)",
      "decide.w.bounds": "İsteğe bağlı ağırlık sınırları (0–1)",
      "decide.w.run": "Çalıştır",
      "decide.w.meta": "{n} çekiliş · tohum {seed} · α = {alpha} · en az bir kez ilk sırada: {t1} çözüm, ilk {k} içinde: {tk} çözüm",
      "decide.w.p_topk": "P(ilk {k})",
      "decide.w.p_top1": "P(ilk 1)",
      "decide.w.note": "Puan normalleştirilmiş amaçların ağırlıklı toplamıdır (küçük = ideale yakın). Doğrusal toplam yalnız cephenin dışbükey zarfındaki çözümleri öne çıkarabilir; sıfır sıklık bir çözümün kötü olduğu anlamına gelmez.",
      "decide.w.rank": "#",
      "decide.l.intro": "Seçili çözüm için gerekçe notu bırakın. Kayıtlar bu bilgisayarda SHA-256 zinciriyle saklanır; sonradan değiştirilen kayıt doğrulamada görünür.",
      "decide.l.author": "Yazan (etiket)",
      "decide.l.note": "Not",
      "decide.l.note_ph": "Bu çözümü neden incelemeye aldınız?",
      "decide.l.context": "İstek düzeylerini ve sınırları kayda ekle",
      "decide.l.save": "Günlüğe ekle",
      "decide.l.saved": "Not günlüğe eklendi.",
      "decide.l.need_note": "Not boş olamaz.",
      "decide.l.list": "Kayıtlar",
      "decide.l.only_run": "Yalnız bu koşu",
      "decide.l.empty": "Henüz kayıt yok.",
      "decide.l.verified": "Zincir doğrulandı · {n} kayıt",
      "decide.l.broken": "Zincir bozuk: {n}. kayıtta ({reason})",
      "decide.l.verify": "Doğrula",
      "decide.l.csv": "CSV indir",
      "decide.l.json": "JSON indir",
      "decide.prov": "Kaynak koşu {run} · {status} · yöntem: post-hoc gezinme, yalnız mevcut çözümler arasında seçim",
      "decide.prov.final": "nihai koşu",
      "decide.prov.not_final": "nihai sonuç değil",
      "decide.tab.similar": "Benzer portföyler",
      "decide.sim.intro": "Elle hazırlanmış bir aday kümesine (eskiz, not ya da yazılan kimlikler) aday bileşimi en çok benzeyen yayımlanmış cephe çözümlerini bulur. Benzerlik yalnız aday örtüşmesidir; bir değerlendirme ya da sıralama değildir.",
      "decide.sim.ids": "Aday kimlikleri (virgül, boşluk ya da satırla ayırın)",
      "decide.sim.ids_ph": "CRE00623, UPG00012 …",
      "decide.sim.from_sketch": "Eskizden al",
      "decide.sim.sketch_empty": "Aday Alan Gezgini eskizi boş.",
      "decide.sim.no_sketch": "Aday Alan Gezgini henüz açılmadı; eskiz okunamıyor.",
      "decide.sim.scope": "Kapsam",
      "decide.sim.scope_both": "Gündelik ve afet birleştirilmiş koşular",
      "decide.sim.scope_run": "Yalnız seçili koşu",
      "decide.sim.run": "Benzerlerini bul",
      "decide.sim.need_ids": "En az bir aday kimliği girin.",
      "decide.sim.n_ids": "{n} kimlik",
      "decide.sim.unknown": "Tanınmayan kimlik (hesaba katılmadı): {ids}",
      "decide.sim.coverage": "Cephe kapsamı: eskizdeki {n} adaydan {on} tanesi ({share}) cephede en az bir çözümde var; seçim sıklığı ortancası {med} (cephede görünenler arasında {medon}).",
      "decide.sim.none": "Bu koşuda eskizle ortak adayı olan çözüm yok.",
      "decide.sim.overlapping": "{n} çözüm en az bir adayı paylaşıyor; en benzer {k} tanesi:",
      "decide.sim.col.jac": "Benzerlik",
      "decide.sim.col.w": "q ağırlıklı",
      "decide.sim.col.shared": "Ortak",
      "decide.sim.col.diff": "+ / −",
      "decide.sim.plus": "Çözümde olup eskizde olmayan (+{n})",
      "decide.sim.minus": "Eskizde olup çözümde olmayan (−{n})",
      "decide.sim.pctl": "yüzdelik {p}",
      "decide.sim.note": "Benzerlik = Jaccard (ortak aday / birleşim). q ağırlıklı = Σq_j ortak / Σq_j birleşim (bağıl maliyet vekili). Yüzdelik: cephedeki çözümlerin bu değere eşit ya da altında kalan payı.",
      "decide.sim.err_run": "{run}: {msg}",
      "decide.tab.baselines": "Taban modeller",
      "decide.bl.intro": "Yayımlanmış tek amaçlı taban modeller (MCLP, p-medyan, p-merkez; bütçeli türleri) Pareto cephesinin yanında. Değerler dosyadan okunur, yeniden çözülmez.",
      "decide.bl.none": "Bu koşu taban model kaydı taşımıyor.",
      "decide.bl.file": "Tam ölçekli taban dosyası: {file} · bitiş {at}",
      "decide.bl.file_missing": "Tam ölçekli taban dosyası bu depoda bulunamadı ({file}); dosyadaki durumlar: {statuses}",
      "decide.bl.budgeted": "bütçeli",
      "decide.bl.proven": "kanıtlanmış optimum",
      "decide.bl.not_proven": "kanıtlanmadı",
      "decide.bl.file_status": "dosyada: {s}",
      "decide.bl.stages": "Çözüm aşamaları",
      "decide.bl.gap": "MIP boşluğu {g}",
      "decide.bl.sec": "{s} sn",
      "decide.bl.budget": "Bütçe (q_j) {b}",
      "decide.bl.within": "bütçe içinde",
      "decide.bl.over": "bütçe dışında",
      "decide.bl.no_obj": "Dosyada amaç değeri yok (Veri yok); cepheye göre konumu gösterilemez.",
      "decide.bl.pos": "Cephedeki {n} çözüm bu tabanı baskılıyor; taban {m} cephe çözümünü baskılıyor.",
      "decide.bl.pos_nd": "Cephedeki hiçbir çözüm bu tabanı baskılamıyor; taban {m} cephe çözümünü baskılıyor.",
      "decide.bl.cands": "{n} aday ({c} oluştur, {u} iyileştir)",
      "decide.bl.no_cands": "Dosyada seçili aday yok.",
      "decide.bl.nearest_j": "Aday bileşimi en yakın cephe çözümü: {id} · Jaccard {j} ({k} ortak aday)",
      "decide.bl.nearest_o": "Amaç uzayında en yakın cephe çözümü: {id} (normalleştirilmiş uzaklık {d})",
      "decide.bl.series": "Taban modeller",
      "decide.ex.title": "Kesin referans",
      "decide.ex.intro": "Azaltılmış örneklerde (küçük aday kümeleri) bütün olası portföyler ya da ε-kısıt MIP ile kesin Pareto cephesi bulunmuş ve sezgisel cepheyle karşılaştırılmıştır. Ölçüler tam ölçekli cephe için değil, yöntemin bu örneklerdeki başarımı içindir.",
      "decide.ex.proven": "Kesin referans noktalarının tümü dosyada kanıtlanmış optimum olarak işaretli.",
      "decide.ex.not_proven": "Dosyada kesin referans noktalarının tümü kanıtlanmış optimum olarak işaretli değil.",
      "decide.ex.n_runs": "{n} doğrulama örneği",
      "decide.ex.hv": "Hiper hacim oranı",
      "decide.ex.hv_help": "Sezgisel cephenin, kesin cephenin kapladığı hacmin ne kadarını kapladığı (1 = tamamı).",
      "decide.ex.igd": "IGD+",
      "decide.ex.igd_help": "Kesin cephedeki noktalardan sezgisel cepheye ortalama ek uzaklık, normalleştirilmiş (0 = fark yok).",
      "decide.ex.eps": "Toplamsal ε",
      "decide.ex.eps_help": "Sezgisel cephenin kesin cephedeki her noktaya yetişmesi için gereken en büyük kayma, normalleştirilmiş (0 = fark yok).",
      "decide.ex.rec": "Bulunan referans noktası payı",
      "decide.ex.rec_help": "Kesin cephe noktalarından sezgisel cephede birebir bulunanların payı.",
      "decide.ex.range": "en az {min} · ortanca {med} · en çok {max}",
      "decide.ex.milp_ok": "Orta ölçekli ağ–MILP karşılaştırmalarının tümü dosyada başarılı.",
      "decide.ex.runs": "Örnek bazında",
      "decide.ex.col.run": "Örnek",
      "decide.ex.none": "Bu koşu kesin referans ölçüsü taşımıyor.",
      "decide.ss.title": "Karar oturumu",
      "decide.ss.intro": "Koşu, istek düzeyleri, sınırlar, paydaş profilleri, ağırlık ayarları, seçili çözüm ve benzer portföy kimlikleri adlı bir oturum olarak saklanır. Kayıtlar bu bilgisayarda SHA-256 zincirindedir; silme yalnız bir silme kaydı ekler.",
      "decide.ss.name": "Oturum adı",
      "decide.ss.default_name": "Oturum {d}",
      "decide.ss.save": "Kaydet",
      "decide.ss.saved": "Oturum kaydedildi: {name}",
      "decide.ss.list": "Kayıtlı oturumlar",
      "decide.ss.empty": "Kayıtlı oturum yok.",
      "decide.ss.count": "{n} / {max} oturum",
      "decide.ss.hidden": "{n} eski oturumun adı artık geçerli değil; listede gösterilmiyor ve bir sonraki kayıtta kapatılacak.",
      "decide.ss.bad_name": "Oturum adı yalnız harf, rakam, boşluk ve - _ . ( ) , içerebilir (en çok 60 karakter; verify, validate, by-name ayrılmış).",
      "decide.ss.open": "Aç",
      "decide.ss.delete": "Sil",
      "decide.ss.deleted": "Oturum silindi: {name}",
      "decide.ss.confirm_delete": "“{name}” oturumu silinsin mi? Zincire bir silme kaydı eklenir.",
      "decide.ss.restored": "Oturum geri yüklendi: {name}",
      "decide.ss.row": "{run} · {at}",
      "decide.ss.export": "JSON olarak dışa aktar",
      "decide.ss.import": "JSON içe aktar",
      "decide.ss.import_big": "Dosya çok büyük (en çok 128 KB).",
      "decide.ss.import_bad": "Dosya okunamadı: {msg}",
      "decide.ss.link": "Paylaşılabilir bağlantı",
      "decide.ss.link_copied": "Bağlantı panoya kopyalandı.",
      "decide.ss.link_ready": "Bağlantı hazır; kutudan kopyalayabilirsiniz.",
      "decide.ss.link_too_long": "Oturum bağlantı için çok büyük ({n} karakter, sınır 2.048). Benzer portföy kimliklerini ya da paydaş profillerini azaltın veya JSON olarak dışa aktarın.",
      "decide.ss.link_bad": "Bağlantıdaki oturum okunamadı: {msg}",
      "decide.ss.run_missing": "Oturumdaki koşu ({run}) yayımlanmış koşular arasında yok; varsayılan koşu açıldı.",
      "decide.ss.verified": "Oturum zinciri doğrulandı · {n} kayıt",
      "decide.ss.broken": "Oturum zinciri bozuk: {n}. kayıtta ({reason})",
      "decide.error": "Hata: {msg}"
    },
    en: {
      "decide.title": "Decision Room",
      "decide.subtitle": "Aspiration, bounds, trade-off, stakeholder and weight navigation on the published Pareto front",
      "decide.tabs": "Decision Room tabs",
      "decide.tab.asp": "Aspiration levels",
      "decide.tab.bounds": "Bounds",
      "decide.tab.trade": "Trade-offs",
      "decide.tab.group": "Stakeholders",
      "decide.tab.weights": "Weight robustness",
      "decide.tab.log": "Decision log",
      "decide.run": "Published run",
      "decide.run.gundelik": "Daily",
      "decide.run.afet": "Disaster",
      "decide.run.other": "Other",
      "decide.run.opt": "{mode} · {title} · {n} solutions{flag}",
      "decide.run.final": "",
      "decide.run.not_final": " · not final",
      "decide.run.superseded": " · superseded",
      "decide.run.none": "No published run.",
      "decide.open_explorer": "Open the Pareto explorer",
      "decide.intro": "This room only helps you choose among the nondominated solutions of a published run; it generates no new solution. The choice is yours.",
      "decide.loading": "Loading the front…",
      "decide.n_solutions": "{n} nondominated solutions",
      "decide.n_excluded": "{n} solutions left out because an objective value is missing (No data).",
      "decide.sense.min": "lower is better",
      "decide.sense.max": "higher is better",
      "decide.ideal": "ideal",
      "decide.nadir": "nadir",
      "decide.obj.U": "Vulnerability-weighted unmet demand (U)",
      "decide.obj.C": "Mean network cost per served person (C)",
      "decide.obj.R": "Upper-tail access risk (R)",
      "decide.obj.Q": "Relative implementation cost (Q)",
      "decide.unit.weighted persons": "weighted persons",
      "decide.unit.seconds": "s",
      "decide.unit.relative_proxy_only": "relative proxy, not currency",
      "decide.use": "Use",
      "decide.use_hint": "An unused objective takes its worst end (nadir) as aspiration level.",
      "decide.reset": "Back to median",
      "decide.nav.closest": "Solution closest to the aspiration levels",
      "decide.nav.none_active": "Choose an aspiration level for at least one objective.",
      "decide.nav.met": "met",
      "decide.nav.not_met": "not met",
      "decide.nav.all_met": "All aspiration levels are met. {n} solutions on the front meet all of them.",
      "decide.nav.not_all_met": "No solution on the front meets all these aspiration levels at once; the one shown deviates least by the achievement scalarising function.",
      "decide.nav.distance": "Distance to the aspiration point (normalised)",
      "decide.nav.alts": "Nearby options",
      "decide.nav.asf_note": "Augmented achievement scalarising function (Wierzbicki, ρ = 10⁻⁶) on the normalised front with unit weights. The result is not a recommendation but the existing solution closest to your aspiration levels.",
      "decide.sol.id": "Solution",
      "decide.sol.create": "Create",
      "decide.sol.upgrade": "Upgrade",
      "decide.sol.position": "Position on the front (0 ideal, 1 nadir)",
      "decide.show_map": "Show on map",
      "decide.hide_map": "Remove from map",
      "decide.map_loading": "Loading portfolio geometry…",
      "decide.map_empty": "This portfolio has no mappable candidate.",
      "decide.map_shown": "{id}: {n} candidates on the map.",
      "decide.to_trade": "See trade-offs",
      "decide.to_log": "Add note",
      "decide.make_current": "Select this solution",
      "decide.current": "Selected solution: {id}",
      "decide.no_current": "No solution selected yet. Pick one in the Aspiration levels tab or from a table.",
      "decide.b.intro": "Narrow the acceptable range of each objective; the number of solutions inside updates at once.",
      "decide.b.min": "min",
      "decide.b.max": "max",
      "decide.b.survivors": "{n} / {m} solutions within bounds",
      "decide.b.none": "No solution is left within these bounds.",
      "decide.b.x": "Horizontal axis",
      "decide.b.y": "Vertical axis",
      "decide.b.all": "Whole front",
      "decide.b.in": "Within bounds",
      "decide.b.cur": "Selected",
      "decide.b.reset": "Reset bounds",
      "decide.b.click_hint": "Click a point in the chart to select that solution.",
      "decide.tr.intro": "The {k} nearest neighbours of the selected solution on the normalised front. Δ = neighbour − selected, in real units.",
      "decide.tr.neighbour": "Neighbour",
      "decide.tr.dist": "Distance",
      "decide.tr.pair": "Trade-off pair",
      "decide.tr.gain": "Gained",
      "decide.tr.give": "Given up",
      "decide.tr.rate_title": "{gain} gained per 1 unit of {give}",
      "decide.tr.no_pair": "No neighbour trades these two objectives (both improve or both worsen).",
      "decide.tr.note": "A rate is the ratio of differences between two concrete solutions; it is not a derivative or a marginal price.",
      "decide.tr.better": "better",
      "decide.tr.worse": "worse",
      "decide.g.intro": "Define up to five stakeholder profiles. A profile accepts a solution when it meets all of its thresholds.",
      "decide.g.add": "Add profile",
      "decide.g.remove": "Remove profile",
      "decide.g.name": "Profile name",
      "decide.g.default_name": "Stakeholder {n}",
      "decide.g.kind": "Preference form",
      "decide.g.kind.asp": "Threshold (aspiration level)",
      "decide.g.kind.bounds": "Range (min–max)",
      "decide.g.thr.min": "at most",
      "decide.g.thr.max": "at least",
      "decide.g.empty_profile": "{name}: enter at least one threshold.",
      "decide.g.run": "Compute consensus",
      "decide.g.max": "At most {n} profiles.",
      "decide.g.consensus": "Consensus set: {n} solutions are accepted by every profile.",
      "decide.g.consensus_empty": "The consensus set is empty: no solution is accepted by every profile. The {n} solutions accepted by the most profiles ({k}/{p}) are listed below.",
      "decide.g.nobody": "The consensus set is empty and no profile accepts any solution; relax the thresholds.",
      "decide.g.per_profile": "{name}: {n} solutions",
      "decide.g.hist": "Accepted by how many profiles · number of solutions",
      "decide.g.hist_x": "Accepting profiles",
      "decide.g.accepted_by": "Accepted by",
      "decide.w.intro": "Post-hoc ranking frequency under weight uncertainty; it does not replace the Pareto set.",
      "decide.w.alpha": "Dirichlet α",
      "decide.w.alpha1": "α = 1 (wide uncertainty)",
      "decide.w.alpha5": "α = 5 (moderate)",
      "decide.w.alpha20": "α = 20 (around equal weights)",
      "decide.w.bounds": "Optional weight bounds (0–1)",
      "decide.w.run": "Run",
      "decide.w.meta": "{n} draws · seed {seed} · α = {alpha} · ranked first at least once: {t1} solutions, within the first {k}: {tk} solutions",
      "decide.w.p_topk": "P(top {k})",
      "decide.w.p_top1": "P(top 1)",
      "decide.w.note": "The score is the weighted sum of normalised objectives (lower = closer to the ideal). A linear sum can only bring solutions on the convex hull of the front forward; a zero frequency does not make a solution poor.",
      "decide.w.rank": "#",
      "decide.l.intro": "Leave a rationale note for the selected solution. Records are kept on this computer in a SHA-256 chain; a record changed afterwards shows up in verification.",
      "decide.l.author": "Author (label)",
      "decide.l.note": "Note",
      "decide.l.note_ph": "Why did you take this solution under review?",
      "decide.l.context": "Attach the aspiration levels and bounds to the record",
      "decide.l.save": "Add to log",
      "decide.l.saved": "Note added to the log.",
      "decide.l.need_note": "The note cannot be empty.",
      "decide.l.list": "Records",
      "decide.l.only_run": "This run only",
      "decide.l.empty": "No records yet.",
      "decide.l.verified": "Chain verified · {n} records",
      "decide.l.broken": "Chain broken at record {n} ({reason})",
      "decide.l.verify": "Verify",
      "decide.l.csv": "Download CSV",
      "decide.l.json": "Download JSON",
      "decide.prov": "Source run {run} · {status} · method: post-hoc navigation, selection among existing solutions only",
      "decide.prov.final": "final run",
      "decide.prov.not_final": "not a final result",
      "decide.tab.similar": "Similar portfolios",
      "decide.sim.intro": "Finds the published front solutions whose candidate composition is most similar to a hand-made candidate set (a sketch, a note or typed ids). Similarity is candidate overlap only; it is not an evaluation or a ranking.",
      "decide.sim.ids": "Candidate ids (separate with commas, spaces or lines)",
      "decide.sim.ids_ph": "CRE00623, UPG00012 …",
      "decide.sim.from_sketch": "Take from sketch",
      "decide.sim.sketch_empty": "The candidate explorer sketch is empty.",
      "decide.sim.no_sketch": "The candidate explorer has not been opened yet; no sketch to read.",
      "decide.sim.scope": "Scope",
      "decide.sim.scope_both": "Daily and disaster assembled runs",
      "decide.sim.scope_run": "Selected run only",
      "decide.sim.run": "Find similar",
      "decide.sim.need_ids": "Enter at least one candidate id.",
      "decide.sim.n_ids": "{n} ids",
      "decide.sim.unknown": "Unrecognised ids (left out): {ids}",
      "decide.sim.coverage": "Front coverage: {on} of the {n} sketch candidates ({share}) appear in at least one front solution; median selection frequency {med} ({medon} among those on the front).",
      "decide.sim.none": "No solution in this run shares a candidate with the sketch.",
      "decide.sim.overlapping": "{n} solutions share at least one candidate; the {k} most similar:",
      "decide.sim.col.jac": "Similarity",
      "decide.sim.col.w": "q-weighted",
      "decide.sim.col.shared": "Shared",
      "decide.sim.col.diff": "+ / −",
      "decide.sim.plus": "In the solution, not in the sketch (+{n})",
      "decide.sim.minus": "In the sketch, not in the solution (−{n})",
      "decide.sim.pctl": "percentile {p}",
      "decide.sim.note": "Similarity = Jaccard (shared candidates / union). q-weighted = Σq_j shared / Σq_j union (relative cost proxy). Percentile: share of front solutions at or below this value.",
      "decide.sim.err_run": "{run}: {msg}",
      "decide.tab.baselines": "Baseline models",
      "decide.bl.intro": "Published single-objective baseline models (MCLP, p-median, p-center; budgeted variants) next to the Pareto front. Values are read from the file, not solved again.",
      "decide.bl.none": "This run carries no baseline model record.",
      "decide.bl.file": "Full-scale baseline file: {file} · finished {at}",
      "decide.bl.file_missing": "The full-scale baseline file was not found in this repository ({file}); statuses in the record: {statuses}",
      "decide.bl.budgeted": "budgeted",
      "decide.bl.proven": "proven optimal",
      "decide.bl.not_proven": "not proven",
      "decide.bl.file_status": "in file: {s}",
      "decide.bl.stages": "Solve stages",
      "decide.bl.gap": "MIP gap {g}",
      "decide.bl.sec": "{s} s",
      "decide.bl.budget": "Budget (q_j) {b}",
      "decide.bl.within": "within budget",
      "decide.bl.over": "over budget",
      "decide.bl.no_obj": "The file has no objective values (No data); its position against the front cannot be shown.",
      "decide.bl.pos": "{n} front solutions dominate this baseline; it dominates {m} front solutions.",
      "decide.bl.pos_nd": "No front solution dominates this baseline; it dominates {m} front solutions.",
      "decide.bl.cands": "{n} candidates ({c} create, {u} upgrade)",
      "decide.bl.no_cands": "The file lists no selected candidates.",
      "decide.bl.nearest_j": "Front solution closest in candidate composition: {id} · Jaccard {j} ({k} shared candidates)",
      "decide.bl.nearest_o": "Front solution closest in objective space: {id} (normalised distance {d})",
      "decide.bl.series": "Baseline models",
      "decide.ex.title": "Exact reference",
      "decide.ex.intro": "On reduced instances (small candidate sets) the exact Pareto front was found by full enumeration or ε-constraint MIP and compared with the heuristic front. The measures describe the method on these instances, not the full-scale front.",
      "decide.ex.proven": "All exact reference points are marked proven optimal in the file.",
      "decide.ex.not_proven": "The file does not mark all exact reference points as proven optimal.",
      "decide.ex.n_runs": "{n} validation instances",
      "decide.ex.hv": "Hypervolume ratio",
      "decide.ex.hv_help": "How much of the volume covered by the exact front the heuristic front covers (1 = all of it).",
      "decide.ex.igd": "IGD+",
      "decide.ex.igd_help": "Mean extra distance from exact front points to the heuristic front, normalised (0 = no difference).",
      "decide.ex.eps": "Additive ε",
      "decide.ex.eps_help": "Largest shift the heuristic front needs to reach every exact point, normalised (0 = no difference).",
      "decide.ex.rec": "Share of reference points recovered",
      "decide.ex.rec_help": "Share of exact front points found exactly on the heuristic front.",
      "decide.ex.range": "min {min} · median {med} · max {max}",
      "decide.ex.milp_ok": "All medium-scale network–MILP comparisons passed in the file.",
      "decide.ex.runs": "Per instance",
      "decide.ex.col.run": "Instance",
      "decide.ex.none": "This run carries no exact-reference measures.",
      "decide.ss.title": "Decision session",
      "decide.ss.intro": "The run, aspiration levels, bounds, stakeholder profiles, weight settings, selected solution and similar-portfolio ids are kept as a named session. Records stay on this computer in a SHA-256 chain; deleting only adds a delete record.",
      "decide.ss.name": "Session name",
      "decide.ss.default_name": "Session {d}",
      "decide.ss.save": "Save",
      "decide.ss.saved": "Session saved: {name}",
      "decide.ss.list": "Saved sessions",
      "decide.ss.empty": "No saved sessions.",
      "decide.ss.count": "{n} / {max} sessions",
      "decide.ss.hidden": "{n} older sessions have names that are no longer valid; they are hidden and will be closed on the next save.",
      "decide.ss.bad_name": "A session name may only contain letters, digits, space and - _ . ( ) , (at most 60 characters; verify, validate, by-name are reserved).",
      "decide.ss.open": "Open",
      "decide.ss.delete": "Delete",
      "decide.ss.deleted": "Session deleted: {name}",
      "decide.ss.confirm_delete": "Delete the session “{name}”? A delete record is added to the chain.",
      "decide.ss.restored": "Session restored: {name}",
      "decide.ss.row": "{run} · {at}",
      "decide.ss.export": "Export as JSON",
      "decide.ss.import": "Import JSON",
      "decide.ss.import_big": "The file is too large (128 KB at most).",
      "decide.ss.import_bad": "The file could not be read: {msg}",
      "decide.ss.link": "Shareable link",
      "decide.ss.link_copied": "Link copied to the clipboard.",
      "decide.ss.link_ready": "Link ready; copy it from the box.",
      "decide.ss.link_too_long": "The session is too large for a link ({n} characters, limit 2,048). Reduce the similar-portfolio ids or stakeholder profiles, or export it as JSON.",
      "decide.ss.link_bad": "The session in the link could not be read: {msg}",
      "decide.ss.run_missing": "The session's run ({run}) is not among the published runs; the default run was opened.",
      "decide.ss.verified": "Session chain verified · {n} records",
      "decide.ss.broken": "Session chain broken at record {n} ({reason})",
      "decide.error": "Error: {msg}"
    }
  });

  /* ---------------------------------------------------------------- state */
  const S = {
    runs: [], runId: null, sum: null, pts: null, tab: "asp",
    asp: {}, use: {}, nav: null, navErr: null,
    bounds: {}, surv: null, axes: { x: "Q", y: "U" },
    cur: null, trade: null, pair: null,
    profiles: [], groupRes: null,
    alpha: 5, wb: {}, mc: null,
    simText: "", simScope: "both", simRes: null, simOpen: null, simPending: false, base: null, baseErr: null, sessions: null, sessOpen: false, pendingRestore: null, keepCur: false,
    log: null, onlyRun: true, mapShown: null
  };
  let panelApi = null, root = null;
  let navTimer = null, navCtl = null, bTimer = null, bCtl = null;

  /* ---------------------------------------------------------------- helpers */
  const objs = () => (S.sum ? S.sum.objectives : []);
  const obj = id => objs().find(o => o.id === id);
  const objLabel = o => { const k = `decide.obj.${o.id}`, v = t(k); return v && v !== k ? v : `${o.name} (${o.id})`; };
  const unitLabel = u => { const k = `decide.unit.${u}`, v = t(k); return v && v !== k ? v : (u || ""); };
  const digitsFor = v => { const a = Math.abs(v); return a >= 10000 ? 0 : a >= 100 ? 1 : a >= 1 ? 2 : 4; };
  const num = (v, d) => (v === null || v === undefined || !Number.isFinite(+v)) ? t("ext.no_data") : (+v).toLocaleString(P.locale ? P.locale() : undefined, { maximumFractionDigits: d === undefined ? digitsFor(+v) : d });
  const pct = v => (v === null || v === undefined) ? t("ext.no_data") : `${(100 * v).toLocaleString(P.locale ? P.locale() : undefined, { maximumFractionDigits: 1 })}%`;
  const nd = () => `<span class="dc-nd">${esc(t("ext.no_data"))}</span>`;
  const stepOf = o => { const s = Math.abs(o.max - o.min) / 400; return s > 0 ? s : 1; };
  const sel = q => root && root.querySelector(q);

  function err(e) { if (e && e.name === "AbortError") return; console.error("[decide]", e); ext.toast(t("decide.error", { msg: e && e.message || String(e) })); }

  function provLine() {
    if (!S.sum || !S.sum.provenance) return "";
    const p = S.sum.provenance;
    return `<p class="dc-prov">${esc(t("decide.prov", { run: S.runId, status: t(p.research_result_ready ? "decide.prov.final" : "decide.prov.not_final") }))}</p>`;
  }

  function solCard(rec, { title, extra = "", actions = true } = {}) {
    if (!rec) return "";
    const rows = objs().map(o => {
      const v = rec.objectives ? rec.objectives[o.id] : null, z = rec.normalised ? rec.normalised[o.id] : null;
      const met = rec.aspirations_met && o.id in rec.aspirations_met ? `<span class="dc-met ${rec.aspirations_met[o.id] ? "ok" : "no"}">${esc(t(rec.aspirations_met[o.id] ? "decide.nav.met" : "decide.nav.not_met"))}</span>` : "";
      const bar = z === null || z === undefined ? "" : `<span class="dc-pos" aria-hidden="true"><i style="left:calc(${Math.max(0, Math.min(1, z)) * 100}% - 4px)"></i></span>`;
      return `<div class="dc-orow"><span class="dc-olab">${esc(o.id)}</span><span class="dc-oval">${v === null || v === undefined ? nd() : esc(num(v))} <small>${esc(unitLabel(o.unit))}</small></span>${bar}${met}</div>`;
    }).join("");
    return `<article class="dc-card" aria-label="${esc(title || rec.solution_id)}">
      <header class="dc-card-head"><div><small>${esc(title || t("decide.sol.id"))}</small><h4>${esc(rec.solution_id)}</h4></div>
        <div class="dc-chips"><span class="dc-chip">${esc(t("decide.sol.create"))} ${esc(num(rec.n_create, 0))}</span><span class="dc-chip">${esc(t("decide.sol.upgrade"))} ${esc(num(rec.n_upgrade, 0))}</span></div></header>
      <div class="dc-orows" title="${esc(t("decide.sol.position"))}">${rows}</div>
      ${extra}
      ${actions ? `<div class="dc-actions">
        <button type="button" class="ext-btn primary" data-act="map" data-sid="${esc(rec.solution_id)}">${esc(S.mapShown === `${S.runId}|${rec.solution_id}` ? t("decide.hide_map") : t("decide.show_map"))}</button>
        <button type="button" class="ext-btn" data-act="goto-trade" data-sid="${esc(rec.solution_id)}">${esc(t("decide.to_trade"))}</button>
        <button type="button" class="ext-btn" data-act="goto-log" data-sid="${esc(rec.solution_id)}">${esc(t("decide.to_log"))}</button></div>` : ""}
    </article>`;
  }

  function recordById(sid) {
    if (!S.pts) return null;
    const i = S.pts.ids.indexOf(sid); if (i < 0) return null;
    const objectives = {}, normalised = {};
    S.pts.keys.forEach((k, j) => {
      const v = S.pts.values[i][j], o = obj(k); objectives[k] = v;
      const span = o ? (o.nadir - o.ideal) : 0; normalised[k] = o && span !== 0 ? (v - o.ideal) / span : 0;
    });
    return { solution_id: sid, objectives, normalised, n_create: S.pts.n_create[i], n_upgrade: S.pts.n_upgrade[i] };
  }
  function setCurrent(sid, rec) {
    if (!sid) return;
    S.cur = rec && rec.solution_id === sid ? rec : (recordById(sid) || { solution_id: sid });
    S.trade = null; S.tradeFor = null; S.tradeErr = null;
  }

  /* ---------------------------------------------------------------- data */
  async function loadRuns() {
    const res = await ext.api(`${API}/runs`);
    S.runs = res.runs || [];
    if (!S.runId || !S.runs.some(r => r.run_id === S.runId)) S.runId = res.default_run_id || (S.runs[0] && S.runs[0].run_id) || null;
  }
  async function loadFront() {
    if (!S.runId) { render(); return; }
    S.sum = null; S.pts = null; S.nav = null; S.surv = null; S.cur = null; S.trade = null; S.groupRes = null; S.mc = null; S.base = null; S.baseErr = null;
    clearMap(); render();
    panelApi.busy(true);
    try {
      const res = await ext.api(`${API}/front-summary?run_id=${encodeURIComponent(S.runId)}&points=true`);
      S.sum = res; S.pts = res.points;
      panelApi.setProvenance({ status: "exploratory", assumptions: res.provenance ? res.provenance.assumptions : [] });
      S.asp = {}; S.use = {}; S.bounds = {};
      res.objectives.forEach(o => { S.asp[o.id] = o.quantiles["50"]; S.use[o.id] = true; S.bounds[o.id] = { min: o.min, max: o.max }; });
      const ids = res.objectives.map(o => o.id);
      if (!ids.includes(S.axes.x)) S.axes.x = ids[ids.length - 1];
      if (!ids.includes(S.axes.y)) S.axes.y = ids[0];
      S.pair = { gain: ids[0], give: ids[ids.length - 1] };
      if (!S.profiles.length) S.profiles = [newProfile(1), newProfile(2)];
      else S.profiles.forEach(p => { p.thr = {}; p.lo = {}; p.hi = {}; });
      S.wb = {};
      if (S.pendingRestore) {
        const { sess, label } = S.pendingRestore; S.pendingRestore = null;
        applyLoaded(sess);
        if (label) ext.toast(t("decide.ss.restored", { name: label }));
        if (S.simText && S.tab === "similar") setTimeout(runSimilar, 0);
      }
    } catch (e) { err(e); }
    finally { panelApi.busy(false); }
    render();
    runNav(); runBounds(); loadBaselines();
  }

  function activeAsp() { const out = {}; objs().forEach(o => { if (S.use[o.id] && Number.isFinite(+S.asp[o.id])) out[o.id] = +S.asp[o.id]; }); return out; }
  function scheduleNav() { clearTimeout(navTimer); navTimer = setTimeout(runNav, 220); }
  async function runNav() {
    if (!S.sum) return;
    const asp = activeAsp();
    if (!Object.keys(asp).length) { S.nav = null; S.navErr = t("decide.nav.none_active"); paintNav(); return; }
    if (navCtl) navCtl.abort(); navCtl = new AbortController();
    try {
      S.nav = await ext.api(`${API}/navigate`, { method: "POST", body: { run_id: S.runId, aspirations: asp, k: 5 }, signal: navCtl.signal });
      S.navErr = null;
      if (S.keepCur) S.keepCur = false; // a restored session keeps its selected solution
      else setCurrent(S.nav.solution.solution_id, S.nav.solution);
    } catch (e) { if (e.name === "AbortError") return; S.nav = null; S.navErr = e.message; }
    paintNav();
  }

  function activeBounds() {
    const out = {};
    objs().forEach(o => { const b = S.bounds[o.id]; if (!b) return; const r = {}; if (Number.isFinite(+b.min) && +b.min > o.min) r.min = +b.min; if (Number.isFinite(+b.max) && +b.max < o.max) r.max = +b.max; if (Object.keys(r).length) out[o.id] = r; });
    return out;
  }
  function scheduleBounds() { clearTimeout(bTimer); bTimer = setTimeout(runBounds, 200); }
  async function runBounds() {
    if (!S.sum) return;
    if (bCtl) bCtl.abort(); bCtl = new AbortController();
    try {
      const res = await ext.api(`${API}/bounds`, { method: "POST", body: { run_id: S.runId, bounds: activeBounds() }, signal: bCtl.signal });
      S.surv = res;
    } catch (e) { if (e.name === "AbortError") return; err(e); }
    if (S.tab === "bounds") paintBounds();
  }

  async function loadTrade() {
    if (!S.cur) { paintTrade(); return; }
    const sid = S.cur.solution_id;
    try {
      const res = await ext.api(`${API}/tradeoffs?run_id=${encodeURIComponent(S.runId)}&solution_id=${encodeURIComponent(sid)}&k=8`);
      if (S.cur && S.cur.solution_id === sid) { S.trade = res; S.cur = { ...S.cur, ...res.solution }; }
    } catch (e) { S.tradeErr = e.message || String(e); err(e); }
    paintTrade();
  }

  function newProfile(n) { return { name: t("decide.g.default_name", { n }), kind: "asp", thr: {}, lo: {}, hi: {} }; }
  function profilePayload() {
    const out = [];
    for (const p of S.profiles) {
      const body = { name: p.name };
      if (p.kind === "asp") {
        const a = {}; Object.entries(p.thr).forEach(([k, v]) => { if (v !== "" && v !== null && Number.isFinite(+v)) a[k] = +v; });
        if (!Object.keys(a).length) throw new Error(t("decide.g.empty_profile", { name: p.name }));
        body.aspirations = a;
      } else {
        const b = {};
        objs().forEach(o => { const r = {}; const lo = p.lo[o.id], hi = p.hi[o.id];
          if (lo !== undefined && lo !== "" && Number.isFinite(+lo)) r.min = +lo; if (hi !== undefined && hi !== "" && Number.isFinite(+hi)) r.max = +hi;
          if (Object.keys(r).length) b[o.id] = r; });
        if (!Object.keys(b).length) throw new Error(t("decide.g.empty_profile", { name: p.name }));
        body.bounds = b;
      }
      out.push(body);
    }
    return out;
  }
  async function runGroup() {
    let profiles; try { profiles = profilePayload(); } catch (e) { ext.toast(e.message); return; }
    panelApi.busy(true);
    try { S.groupRes = await ext.api(`${API}/group`, { method: "POST", body: { run_id: S.runId, profiles } }); }
    catch (e) { err(e); }
    finally { panelApi.busy(false); }
    paintGroupResult();
  }

  async function runWeights() {
    const wb = {};
    Object.entries(S.wb).forEach(([k, r]) => { const o = {}; if (r.min !== "" && r.min !== undefined && Number.isFinite(+r.min)) o.min = +r.min; if (r.max !== "" && r.max !== undefined && Number.isFinite(+r.max)) o.max = +r.max; if (Object.keys(o).length) wb[k] = o; });
    panelApi.busy(true);
    try { S.mc = await ext.api(`${API}/weight-robustness`, { method: "POST", body: { run_id: S.runId, alpha: S.alpha, weight_bounds: wb } }); }
    catch (e) { err(e); }
    finally { panelApi.busy(false); }
    paintWeights();
  }

  async function loadLog() {
    try { S.log = await ext.api(`${API}/log${S.onlyRun && S.runId ? `?run_id=${encodeURIComponent(S.runId)}` : ""}`); }
    catch (e) { err(e); }
    paintLog();
  }
  function readAuthor() { try { return localStorage.getItem(AUTHOR_KEY) || ""; } catch (_) { return ""; } }
  function writeAuthor(v) { try { localStorage.setItem(AUTHOR_KEY, v); } catch (_) { /* storage unavailable */ } }
  async function saveNote() {
    if (!S.cur) { ext.toast(t("decide.no_current")); return; }
    const note = (sel("[data-bind=note]") || {}).value || "", author = (sel("[data-bind=author]") || {}).value || "";
    if (!note.trim()) { ext.toast(t("decide.l.need_note")); return; }
    writeAuthor(author.trim());
    const withCtx = sel("[data-bind=ctx]") && sel("[data-bind=ctx]").checked;
    const body = { run_id: S.runId, solution_id: S.cur.solution_id, note, author: author.trim(), context: S.tab };
    if (withCtx) { body.aspirations = activeAsp(); body.bounds = activeBounds(); }
    try { await ext.api(`${API}/log`, { method: "POST", body }); ext.toast(t("decide.l.saved")); const ta = sel("[data-bind=note]"); if (ta) ta.value = ""; }
    catch (e) { err(e); }
    loadLog();
  }

  /* ---------------------------------------------------------------- map */
  function clearMap() { ext.removeByPrefix(SRC); S.mapShown = null; }
  async function toggleMap(sid, runId = S.runId) {
    const key = `${runId}|${sid}`;
    if (S.mapShown === key) { clearMap(); repaint(); return; }
    const hint = ext.toast(t("decide.map_loading"), 0);
    try {
      const res = await ext.api(`/api/v1/final-runs/${encodeURIComponent(runId)}/portfolios/${encodeURIComponent(sid)}`);
      const fc = res.sites || { type: "FeatureCollection", features: [] };
      const candidateIds = (res.interventions || []).map(r => r.candidate_id).filter(Boolean);
      ext.whenMap(() => {
        ext.setGeoJSON(SRC, fc);
        ext.addLayerOnce({ id: `${SRC}-fill`, type: "fill", source: SRC, filter: ["==", "$type", "Polygon"], paint: { "fill-color": ["match", ["get", "kind"], "upgrade", "#cf9836", "#1f9b8e"], "fill-opacity": 0.45 } });
        ext.addLayerOnce({ id: `${SRC}-line`, type: "line", source: SRC, filter: ["!=", "$type", "Point"], paint: { "line-color": ext.isDark() ? "#f1ebe2" : "#2d2925", "line-width": 1.4 } });
        ext.addLayerOnce({ id: `${SRC}-pt`, type: "circle", source: SRC, filter: ["==", "$type", "Point"], paint: { "circle-radius": 5, "circle-color": "#1f9b8e", "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } });
        if (fc.features.length) ext.fitGeoJSON(fc);
      });
      S.mapShown = key;
      ext.emit("portfolio", { run_id: runId, solution_id: sid, candidate_ids: candidateIds });
      ext.toast(fc.features.length ? t("decide.map_shown", { id: sid, n: fc.features.length }) : t("decide.map_empty"));
    } catch (e) { err(e); }
    finally { hint.remove(); }
    repaint();
  }

  /* ---------------------------------------------------------------- render */
  function runOptions() {
    if (!S.runs.length) return `<option value="">${esc(t("decide.run.none"))}</option>`;
    return S.runs.map(r => {
      const mode = t(r.mode === "afet" ? "decide.run.afet" : r.mode === "gundelik" ? "decide.run.gundelik" : "decide.run.other");
      const flag = (r.research_result_ready ? t("decide.run.final") : t("decide.run.not_final")) + (r.superseded ? t("decide.run.superseded") : "");
      return `<option value="${esc(r.run_id)}" ${r.run_id === S.runId ? "selected" : ""} title="${esc(r.run_id)}">${esc(t("decide.run.opt", { mode, title: r.title || r.run_id, n: num(r.solution_count, 0), flag }))}</option>`;
    }).join("");
  }

  function render() {
    if (!panelApi) return;
    disposeCharts(panelApi.body);
    const explorer = window.PARETIZ_EXPLORER && typeof window.PARETIZ_EXPLORER.open === "function";
    panelApi.body.innerHTML = `<div class="dc-root">
      <div class="dc-top">
        <label class="ext-field dc-run">${esc(t("decide.run"))}<select data-bind="run">${runOptions()}</select></label>
        ${explorer ? `<button type="button" class="ext-btn dc-px" data-act="explorer">${esc(t("decide.open_explorer"))}</button>` : ""}
      </div>
      <p class="ext-note">${esc(t("decide.intro"))}</p>
      ${sessionsBlock()}
      ${S.sum ? `<p class="dc-meta">${esc(t("decide.n_solutions", { n: num(S.sum.n_solutions, 0) }))}${S.sum.excluded_missing_ids && S.sum.excluded_missing_ids.length ? ` · ${esc(t("decide.n_excluded", { n: S.sum.excluded_missing_ids.length }))}` : ""}</p>` : ""}
      <div class="ext-tabs dc-tabs" role="tablist" aria-label="${esc(t("decide.tabs"))}">
        ${TABS.map(k => `<button type="button" role="tab" id="dcTab-${k}" aria-controls="dcPane" aria-selected="${S.tab === k}" tabindex="${S.tab === k ? 0 : -1}" data-tab="${k}">${esc(t(`decide.tab.${k}`))}</button>`).join("")}
      </div>
      <div id="dcPane" class="dc-pane" role="tabpanel" aria-labelledby="dcTab-${S.tab}" tabindex="0"></div>
      <div class="dc-provwrap">${provLine()}</div>
    </div>`;
    root = panelApi.body.querySelector(".dc-root");
    if (S.sessOpen) paintSessions();
    paintPane();
  }
  function repaint() { if (root) paintPane(); }
  function pane() { return root && root.querySelector("#dcPane"); }

  function disposeCharts(scope) {
    if (!scope || !window.echarts) return;
    scope.querySelectorAll(".ext-chart").forEach(c => { const inst = window.echarts.getInstanceByDom(c); if (inst && !inst.isDisposed()) inst.dispose(); });
  }
  function paintPane() {
    const el = pane(); if (!el) return;
    disposeCharts(el);
    if (!S.sum) { el.innerHTML = `<p class="dc-loading">${esc(S.runId ? t("decide.loading") : t("decide.run.none"))}</p>`; return; }
    ({ asp: paintAsp, bounds: paintBounds, trade: paintTrade, group: paintGroup, weights: paintWeights, log: paintLog, similar: paintSimilar, baselines: paintBaselines })[S.tab]();
  }

  /* --- tab 1: aspiration levels */
  function sliderRow(o) {
    const v = S.asp[o.id], step = stepOf(o), on = !!S.use[o.id];
    const idealLeft = o.ideal <= o.nadir;
    const sense = t(o.sense === "max" ? "decide.sense.max" : "decide.sense.min");
    return `<div class="dc-slider ${on ? "" : "off"}">
      <div class="dc-slider-head">
        <label class="dc-use"><input type="checkbox" data-bind="use" data-obj="${esc(o.id)}" ${on ? "checked" : ""}> <span>${esc(objLabel(o))}</span></label>
        <small>${esc(sense)} · ${esc(unitLabel(o.unit))}</small>
      </div>
      <div class="dc-slider-body">
        <input type="range" min="${o.min}" max="${o.max}" step="${step}" value="${v}" data-bind="asp" data-obj="${esc(o.id)}" aria-label="${esc(objLabel(o))}" ${on ? "" : "disabled"}>
        <input type="number" class="dc-numbox" min="${o.min}" max="${o.max}" step="any" value="${+(+v).toPrecision(8)}" data-bind="aspn" data-obj="${esc(o.id)}" aria-label="${esc(objLabel(o))}" ${on ? "" : "disabled"}>
      </div>
      <div class="dc-ends"><span>${esc(t(idealLeft ? "decide.ideal" : "decide.nadir"))} ${esc(num(o.min))}</span><span>${esc(t(idealLeft ? "decide.nadir" : "decide.ideal"))} ${esc(num(o.max))}</span></div>
    </div>`;
  }
  function paintAsp() {
    const el = pane();
    el.innerHTML = `<div class="dc-sliders">${objs().map(sliderRow).join("")}</div>
      <div class="ext-row"><button type="button" class="ext-btn" data-act="asp-reset">${esc(t("decide.reset"))}</button><span class="ext-note">${esc(t("decide.use_hint"))}</span></div>
      <div class="dc-navout" aria-live="polite"></div>`;
    paintNav();
  }
  function paintNav() {
    const box = S.tab === "asp" && root && root.querySelector(".dc-navout"); if (!box) return;
    if (S.navErr) { box.innerHTML = `<p class="dc-err">${esc(S.navErr)}</p>`; return; }
    if (!S.nav) { box.innerHTML = `<p class="dc-loading">${esc(t("ext.loading"))}</p>`; return; }
    const n = S.nav;
    const status = n.all_met ? t("decide.nav.all_met", { n: num(n.n_meeting_all, 0) }) : t("decide.nav.not_all_met");
    const extra = `<p class="dc-status ${n.all_met ? "ok" : "warn"}">${esc(status)}</p>
      <p class="dc-small">${esc(t("decide.nav.distance"))}: <b>${esc(num(n.solution.distance_to_aspiration, 3))}</b></p>`;
    const alts = (n.alternatives || []).map(a => `<li><button type="button" class="dc-link" data-act="pick" data-sid="${esc(a.solution_id)}">${esc(a.solution_id)}</button>
      <span>${objs().map(o => `${esc(o.id)} ${esc(num(a.objectives[o.id]))}`).join(" · ")}</span><small>${esc(num(a.distance_to_aspiration, 3))}</small></li>`).join("");
    const picked = S.cur && S.cur.solution_id !== n.solution.solution_id ? solCard(S.cur, { title: t("decide.current", { id: S.cur.solution_id }) }) : "";
    box.innerHTML = picked + solCard(n.solution, { title: t("decide.nav.closest"), extra }) +
      (alts ? `<h5>${esc(t("decide.nav.alts"))}</h5><ul class="dc-alts">${alts}</ul>` : "") +
      `<p class="ext-note">${esc(t("decide.nav.asf_note"))}</p>`;
  }

  /* --- tab 2: bounds */
  function paintBounds() {
    const el = pane(); if (!el || S.tab !== "bounds") return;
    if (!el.querySelector(".dc-bounds")) {
      const opts = which => objs().map(o => `<option value="${esc(o.id)}" ${S.axes[which] === o.id ? "selected" : ""}>${esc(objLabel(o))}</option>`).join("");
      el.innerHTML = `<p class="ext-note">${esc(t("decide.b.intro"))}</p>
        <div class="dc-bounds">${objs().map(o => { const b = S.bounds[o.id]; const step = stepOf(o); return `<fieldset class="dc-brow"><legend>${esc(objLabel(o))} <small>${esc(unitLabel(o.unit))}</small></legend>
          <div class="dc-dual"><input type="range" min="${o.min}" max="${o.max}" step="${step}" value="${b.min}" data-bind="bmin" data-obj="${esc(o.id)}" aria-label="${esc(objLabel(o))} ${esc(t("decide.b.min"))}">
          <input type="range" min="${o.min}" max="${o.max}" step="${step}" value="${b.max}" data-bind="bmax" data-obj="${esc(o.id)}" aria-label="${esc(objLabel(o))} ${esc(t("decide.b.max"))}"></div>
          <div class="dc-bnums"><label>${esc(t("decide.b.min"))}<input type="number" step="any" value="${+(+b.min).toPrecision(8)}" data-bind="bminn" data-obj="${esc(o.id)}"></label>
          <label>${esc(t("decide.b.max"))}<input type="number" step="any" value="${+(+b.max).toPrecision(8)}" data-bind="bmaxn" data-obj="${esc(o.id)}"></label></div></fieldset>`; }).join("")}</div>
        <div class="ext-row dc-survrow"><span class="dc-surv" aria-live="polite"></span><button type="button" class="ext-btn" data-act="b-reset">${esc(t("decide.b.reset"))}</button></div>
        <div class="dc-axes"><label class="ext-field">${esc(t("decide.b.x"))}<select data-bind="ax" data-axis="x">${opts("x")}</select></label>
        <label class="ext-field">${esc(t("decide.b.y"))}<select data-bind="ax" data-axis="y">${opts("y")}</select></label></div>
        <div class="ext-chart dc-chart" id="dcScatter" role="img" aria-label="${esc(t("decide.b.all"))}"></div>
        <p class="ext-note">${esc(t("decide.b.click_hint"))}</p>
        <div class="dc-curbox"></div>`;
    }
    const s = el.querySelector(".dc-surv");
    if (s) s.textContent = S.surv ? (S.surv.n_survivors ? t("decide.b.survivors", { n: num(S.surv.n_survivors, 0), m: num(S.surv.n_total, 0) }) : t("decide.b.none")) : t("ext.loading");
    drawScatter();
    const cb = el.querySelector(".dc-curbox"); if (cb) cb.innerHTML = S.cur ? solCard(S.cur, { title: t("decide.current", { id: S.cur.solution_id }) }) : "";
  }
  function drawScatter(boxSel = "#dcScatter") {
    const box = root && root.querySelector(boxSel); if (!box || !S.pts) return;
    const xi = S.pts.keys.indexOf(S.axes.x), yi = S.pts.keys.indexOf(S.axes.y);
    const inSet = boxSel === "#dcScatter" && S.surv ? new Set(S.surv.survivor_ids) : null;
    const all = [], inn = [], cur = [];
    S.pts.ids.forEach((id, i) => { const p = [S.pts.values[i][xi], S.pts.values[i][yi], id]; if (inSet && inSet.has(id)) inn.push(p); else all.push(p); if (S.cur && S.cur.solution_id === id) cur.push(p); });
    const ox = obj(S.axes.x), oy = obj(S.axes.y);
    const c = ext.chart(box, th => ({
      grid: { left: 58, right: 12, top: 26, bottom: 40, containLabel: false },
      legend: { top: 0, textStyle: { color: th.muted, fontSize: 11 }, itemWidth: 10, itemHeight: 10 },
      tooltip: { trigger: "item", formatter: p => `${esc(p.data[2])}${p.data[3] === "base" ? ` · ${esc(t("decide.bl.series"))}` : ""}<br>${esc(S.axes.x)}: ${esc(num(p.data[0]))}<br>${esc(S.axes.y)}: ${esc(num(p.data[1]))}` },
      xAxis: { type: "value", scale: true, name: `${S.axes.x} · ${unitLabel(ox.unit)}`, nameLocation: "middle", nameGap: 26, nameTextStyle: { color: th.muted, fontSize: 11 }, axisLabel: { color: th.muted, fontSize: 10, hideOverlap: true }, splitLine: { lineStyle: { color: th.grid } } },
      yAxis: { type: "value", scale: true, name: `${S.axes.y} · ${unitLabel(oy.unit)}`, nameTextStyle: { color: th.muted, fontSize: 11, align: "left" }, axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { lineStyle: { color: th.grid } } },
      series: [
        { name: t("decide.b.all"), type: "scatter", data: all, symbolSize: 3.5, itemStyle: { color: ext.isDark() ? "rgba(220,210,195,.28)" : "rgba(60,50,40,.22)" }, large: true },
        { name: t("decide.b.in"), type: "scatter", data: inn, symbolSize: 5, itemStyle: { color: th.palette[0], opacity: 0.85 } },
        { name: t("decide.b.cur"), type: "scatter", data: cur, symbolSize: 13, symbol: "diamond", itemStyle: { color: th.palette[1], borderColor: th.text, borderWidth: 1 }, z: 5 },
        ...baseSeries(xi, yi, th)
      ]
    }));
    if (c && !box._dcClick) {
      box._dcClick = true;
      c.on("click", p => {
        if (!p || !p.data) return;
        if (p.data[3] === "base") { S.baseFocus = p.data[4]; if (S.tab !== "baselines") switchTab("baselines"); else paintBaselines(); return; }
        if (p.data[2]) { setCurrent(p.data[2]); if (S.tab === "bounds") paintBounds(); else paintPane(); }
      });
    }
  }

  /* --- baselines (published, read-only) */
  const BASE_SYMBOL = { mclp: "triangle", p_median: "rect", p_center: "pin" };
  function baseLabel(b) {
    const fam = { mclp: "MCLP", p_median: "p-medyan", p_center: "p-merkez" }[b.family] || b.model;
    const famEn = { mclp: "MCLP", p_median: "p-median", p_center: "p-center" }[b.family] || b.model;
    const name = ext.lang && ext.lang() === "en" ? famEn : fam;
    return `${name}${b.p !== null && b.p !== undefined ? ` · p = ${b.p}` : ""}${b.budgeted ? ` · ${t("decide.bl.budgeted")}` : ""}`;
  }
  function baseSeries(xi, yi, th) {
    if (!S.base || !S.pts) return [];
    const kx = S.pts.keys[xi], ky = S.pts.keys[yi];
    return S.base.baselines.filter(b => b.objectives && b.objectives[kx] !== null && b.objectives[ky] !== null && b.objectives[kx] !== undefined).map((b, i) => ({
      name: t("decide.bl.series"), type: "scatter", z: 6,
      data: [[b.objectives[kx], b.objectives[ky], baseLabel(b), "base", b.id]],
      symbol: BASE_SYMBOL[b.family] || "triangle", symbolSize: S.baseFocus === b.id ? 18 : 13,
      itemStyle: { color: th.palette[3 + (i % 4)], borderColor: th.text, borderWidth: 1 },
      label: { show: true, position: "right", formatter: p => p.data[2], color: th.text, fontSize: 10 }
    }));
  }
  async function loadBaselines() {
    if (!S.runId) return;
    const rid = S.runId;
    try { const res = await ext.api(`${API}/baselines?run_id=${encodeURIComponent(rid)}`); if (rid === S.runId) { S.base = res; S.baseErr = null; } }
    catch (e) { if (rid === S.runId) { S.base = null; S.baseErr = e.message; } }
    if (S.tab === "baselines") paintBaselines(); else if (S.tab === "bounds") drawScatter();
  }
  async function toggleBaseMap(id) {
    const key = `base|${S.runId}|${id}`;
    if (S.mapShown === key) { clearMap(); paintBaselines(); return; }
    const hint = ext.toast(t("decide.map_loading"), 0);
    try {
      const fc = await ext.api(`${API}/baselines/sites?run_id=${encodeURIComponent(S.runId)}&baseline_id=${encodeURIComponent(id)}`);
      ext.whenMap(() => {
        ext.setGeoJSON(SRC, { type: "FeatureCollection", features: fc.features });
        ext.addLayerOnce({ id: `${SRC}-fill`, type: "fill", source: SRC, filter: ["==", "$type", "Polygon"], paint: { "fill-color": ["match", ["get", "kind"], "upgrade", "#cf9836", "#1f9b8e"], "fill-opacity": 0.45 } });
        ext.addLayerOnce({ id: `${SRC}-line`, type: "line", source: SRC, filter: ["!=", "$type", "Point"], paint: { "line-color": ext.isDark() ? "#f1ebe2" : "#2d2925", "line-width": 1.4 } });
        ext.addLayerOnce({ id: `${SRC}-pt`, type: "circle", source: SRC, filter: ["==", "$type", "Point"], paint: { "circle-radius": 5, "circle-color": "#1f9b8e", "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } });
        if (fc.features.length) ext.fitGeoJSON(fc);
      });
      S.mapShown = key;
      const ids = fc.candidate_ids || [];
      // Baselines are not front solutions: other tools fetch /final-runs/{run}/portfolios/{id} on "portfolio",
      // so a baseline gets its own event and is drawn by this tool only.
      if (ids.length) ext.emit("baseline-portfolio", { run_id: S.runId, baseline_id: id, model: fc.model, candidate_ids: ids });
      ext.toast(fc.features.length ? t("decide.map_shown", { id: fc.model, n: fc.features.length }) : t("decide.map_empty"));
    } catch (e) { err(e); }
    finally { hint.remove(); }
    paintBaselines();
  }
  const gapPct = g => `${(100 * g).toLocaleString(P.locale ? P.locale() : undefined, { maximumSignificantDigits: 3 })}%`;
  function baseCard(b) {
    const proven = b.proven_optimal;
    const status = `<span class="dc-met ${proven ? "ok" : "no"}">${esc(proven ? t("decide.bl.proven") : t("decide.bl.not_proven"))}</span> <small>${esc(t("decide.bl.file_status", { s: b.status ?? t("ext.no_data") }))}</small>`;
    const stages = (b.records || []).map(r => `<li><code>${esc(r.stage || "")}</code> · ${esc(r.status ?? t("ext.no_data"))}${r.mip_gap !== null ? ` · ${esc(t("decide.bl.gap", { g: gapPct(r.mip_gap) }))}` : ""}${r.seconds !== null ? ` · ${esc(t("decide.bl.sec", { s: num(r.seconds, 0) }))}` : ""}</li>`).join("");
    const objRow = objs().map(o => `<span><b>${esc(o.id)}</b> ${b.objectives[o.id] === null || b.objectives[o.id] === undefined ? nd() : esc(num(b.objectives[o.id]))}${b.position ? ` <small>${esc(t("decide.sim.pctl", { p: pct(b.position.percentiles[o.id]) }))}</small>` : ""}</span>`).join("");
    const pos = b.position ? (b.position.dominated_by ? t("decide.bl.pos", { n: num(b.position.dominated_by, 0), m: num(b.position.dominates, 0) }) : t("decide.bl.pos_nd", { m: num(b.position.dominates, 0) })) : t("decide.bl.no_obj");
    const nj = b.nearest_jaccard, no = b.nearest_objective;
    const shown = S.mapShown === `base|${S.runId}|${b.id}`;
    return `<article class="dc-card dc-base ${S.baseFocus === b.id ? "focus" : ""}" id="dcBase-${esc(b.id.replace(/[^A-Za-z0-9_-]/g, "_"))}">
      <header class="dc-card-head"><div><small>${esc(b.source === "full_scale" ? "full_scale_baselines" : "baselines")}</small><h4>${esc(baseLabel(b))}</h4></div><div class="dc-chips">${status}</div></header>
      <p class="dc-small">${b.budget !== null ? esc(t("decide.bl.budget", { b: num(b.budget, 0) })) + " · " : ""}${b.within_budget === true ? esc(t("decide.bl.within")) : b.within_budget === false ? esc(t("decide.bl.over")) : ""}${b.max_mip_gap !== null ? ` · ${esc(t("decide.bl.gap", { g: gapPct(b.max_mip_gap) }))}` : ""}</p>
      <div class="dc-simobj">${objRow}</div>
      <p class="dc-small">${esc(pos)}</p>
      <p class="dc-small">${b.n_candidates ? esc(t("decide.bl.cands", { n: b.n_candidates, c: b.n_create, u: b.n_upgrade })) : esc(t("decide.bl.no_cands"))}</p>
      ${nj ? `<p class="dc-small">${esc(t("decide.bl.nearest_j", { id: nj.solution_id, j: pct(nj.jaccard), k: nj.n_shared }))} <button type="button" class="dc-link" data-act="pick" data-sid="${esc(nj.solution_id)}">${esc(nj.solution_id)}</button></p>` : ""}
      ${no ? `<p class="dc-small">${esc(t("decide.bl.nearest_o", { id: no.solution_id, d: num(no.distance, 3) }))} <button type="button" class="dc-link" data-act="pick" data-sid="${esc(no.solution_id)}">${esc(no.solution_id)}</button></p>` : ""}
      ${stages ? `<details class="dc-details"><summary>${esc(t("decide.bl.stages"))}</summary><ul class="dc-stages">${stages}</ul></details>` : ""}
      ${b.n_candidates ? `<div class="dc-actions"><button type="button" class="ext-btn primary" data-act="base-map" data-bid="${esc(b.id)}">${esc(shown ? t("decide.hide_map") : t("decide.show_map"))}</button></div>` : ""}
    </article>`;
  }
  function exactCard(e) {
    if (!e || !e.available) return `<section class="dc-card"><h4>${esc(t("decide.ex.title"))}</h4><p class="dc-small">${esc(t("decide.ex.none"))}</p></section>`;
    const metric = (key, label, help, fmt) => { const s = e.summary[key]; if (!s) return ""; return `<div class="dc-exm"><div><b>${esc(t(label))}</b> <span class="dc-mono">${esc(s.n === 1 ? fmt(s.median) : t("decide.ex.range", { min: fmt(s.min), med: fmt(s.median), max: fmt(s.max) }))}</span></div><small>${esc(t(help))}</small></div>`; };
    const f4 = v => num(v, 4);
    const rows = e.runs.map(r => `<tr><td>${esc([r.district, r.K !== null && r.K !== undefined ? `K${r.K}` : "", r.objectives].filter(Boolean).join(" · "))}</td><td class="num">${esc(num(r.hv_ratio, 4))}</td><td class="num">${esc(num(r.igd_plus, 4))}</td><td class="num">${esc(num(r.additive_epsilon, 4))}</td><td class="num">${esc(pct(r.reference_points_recovered))}</td></tr>`).join("");
    return `<section class="dc-card dc-exact"><h4>${esc(t("decide.ex.title"))}</h4>
      <p class="dc-small">${esc(t("decide.ex.intro"))}</p>
      <p class="dc-status ${e.all_proven_optimal ? "ok" : "warn"}">${esc(t(e.all_proven_optimal ? "decide.ex.proven" : "decide.ex.not_proven"))}${e.network_vs_milp_medium_all_ok ? " " + esc(t("decide.ex.milp_ok")) : ""}</p>
      <p class="dc-small">${esc(t("decide.ex.n_runs", { n: e.runs.length }))}${e.source ? ` · ${esc(e.source)}` : ""}</p>
      ${metric("hv_ratio", "decide.ex.hv", "decide.ex.hv_help", f4)}${metric("igd_plus", "decide.ex.igd", "decide.ex.igd_help", f4)}${metric("additive_epsilon", "decide.ex.eps", "decide.ex.eps_help", f4)}${metric("reference_points_recovered", "decide.ex.rec", "decide.ex.rec_help", pct)}
      ${rows ? `<details class="dc-details"><summary>${esc(t("decide.ex.runs"))}</summary><div class="ext-table-wrap dc-twrap"><table class="ext-table dc-table"><thead><tr><th scope="col">${esc(t("decide.ex.col.run"))}</th><th scope="col" class="num">HV</th><th scope="col" class="num">IGD+</th><th scope="col" class="num">ε</th><th scope="col" class="num">%</th></tr></thead><tbody>${rows}</tbody></table></div></details>` : ""}
    </section>`;
  }
  function paintBaselines() {
    const el = pane(); if (!el || S.tab !== "baselines") return;
    disposeCharts(el);
    if (S.baseErr) { el.innerHTML = `<p class="dc-err">${esc(S.baseErr)}</p>`; return; }
    if (!S.base) { el.innerHTML = `<p class="dc-loading">${esc(t("ext.loading"))}</p>`; return; }
    const B = S.base, fs = B.full_scale;
    const fileLine = fs ? (fs.found ? t("decide.bl.file", { file: fs.file, at: fs.finished_utc || t("ext.no_data") }) : t("decide.bl.file_missing", { file: fs.file || t("ext.no_data"), statuses: (fs.statuses || []).map(x => x.join(": ")).join(", ") })) : "";
    const opts = which => objs().map(o => `<option value="${esc(o.id)}" ${S.axes[which] === o.id ? "selected" : ""}>${esc(objLabel(o))}</option>`).join("");
    el.innerHTML = `<p class="ext-note">${esc(t("decide.bl.intro"))}</p>
      ${fileLine ? `<p class="dc-small">${esc(fileLine)}</p>` : ""}
      ${B.baselines.some(b => b.has_objectives) ? `<div class="dc-axes"><label class="ext-field">${esc(t("decide.b.x"))}<select data-bind="ax" data-axis="x">${opts("x")}</select></label>
        <label class="ext-field">${esc(t("decide.b.y"))}<select data-bind="ax" data-axis="y">${opts("y")}</select></label></div>
        <div class="ext-chart dc-chart" id="dcBaseScatter" role="img" aria-label="${esc(t("decide.bl.series"))}"></div>` : ""}
      ${B.baselines.length ? B.baselines.map(baseCard).join("") : `<p class="dc-status warn">${esc(t("decide.bl.none"))}</p>`}
      ${exactCard(B.exact)}`;
    drawScatter("#dcBaseScatter");
    if (S.baseFocus) { const f = el.querySelector(".dc-base.focus"); if (f) f.scrollIntoView({ block: "nearest" }); }
  }

  /* --- tab 3: trade-offs */
  function paintTrade() {
    const el = pane(); if (!el || S.tab !== "trade") return;
    if (!S.cur) { el.innerHTML = `<p class="dc-loading">${esc(t("decide.no_current"))}</p>`; return; }
    if (!S.trade || S.trade.solution.solution_id !== S.cur.solution_id) {
      if (S.tradeFor === S.cur.solution_id && S.tradeErr) { el.innerHTML = `<p class="dc-err">${esc(S.tradeErr)}</p>`; return; }
      el.innerHTML = `<p class="dc-loading">${esc(t("ext.loading"))}</p>`;
      if (S.tradeFor !== S.cur.solution_id) { S.tradeFor = S.cur.solution_id; S.tradeErr = null; loadTrade(); }
      return;
    }
    const tr = S.trade, keys = objs().map(o => o.id);
    const head = `<tr><th scope="col">${esc(t("decide.tr.neighbour"))}</th>${keys.map(k => `<th scope="col" class="num">Δ${esc(k)}</th>`).join("")}<th scope="col" class="num">${esc(t("decide.tr.dist"))}</th></tr>`;
    const rows = tr.neighbours.map(nb => `<tr><td><button type="button" class="dc-link" data-act="pick" data-sid="${esc(nb.solution_id)}">${esc(nb.solution_id)}</button></td>${keys.map(k => {
      const d = nb.delta[k], imp = nb.improvement[k];
      const cls = imp > 0 ? "better" : imp < 0 ? "worse" : "";
      return `<td class="num ${cls}" title="${esc(imp > 0 ? t("decide.tr.better") : imp < 0 ? t("decide.tr.worse") : "")}">${d === null ? nd() : esc((d > 0 ? "+" : "") + num(d))}</td>`;
    }).join("")}<td class="num">${esc(num(nb.distance, 3))}</td></tr>`).join("");
    const opt = (cur) => keys.map(k => `<option value="${esc(k)}" ${cur === k ? "selected" : ""}>${esc(k)}</option>`).join("");
    el.innerHTML = solCard(S.cur, { title: t("decide.current", { id: S.cur.solution_id }) }) +
      `<p class="ext-note">${esc(t("decide.tr.intro", { k: tr.k }))}</p>
      <div class="ext-table-wrap dc-twrap"><table class="ext-table dc-table"><thead>${head}</thead><tbody>${rows}</tbody></table></div>
      <div class="dc-axes"><label class="ext-field">${esc(t("decide.tr.gain"))}<select data-bind="pair" data-side="gain">${opt(S.pair.gain)}</select></label>
      <label class="ext-field">${esc(t("decide.tr.give"))}<select data-bind="pair" data-side="give">${opt(S.pair.give)}</select></label></div>
      <div class="dc-rate"></div>
      <p class="ext-note">${esc(t("decide.tr.note"))}</p>`;
    paintRate();
  }
  function paintRate() {
    const box = root && root.querySelector(".dc-rate"); if (!box || !S.trade) return;
    const { gain, give } = S.pair;
    const og = obj(gain), ov = obj(give);
    const title = t("decide.tr.rate_title", { gain: `${gain} (${unitLabel(og.unit)})`, give: `${give} (${unitLabel(ov.unit)})` });
    const data = S.trade.neighbours.map(nb => { const ex = (nb.exchanges || []).find(e => e.gain === gain && e.give === give); return ex ? [nb.solution_id, ex.rate] : null; }).filter(Boolean);
    if (gain === give || !data.length) { box.innerHTML = `<h5>${esc(title)}</h5><p class="dc-small">${esc(t("decide.tr.no_pair"))}</p>`; return; }
    box.innerHTML = `<h5>${esc(title)}</h5><div class="ext-chart dc-chart-sm" id="dcRate" role="img" aria-label="${esc(title)}"></div>`;
    ext.chart(box.querySelector("#dcRate"), th => ({
      grid: { left: 62, right: 14, top: 8, bottom: 26 },
      tooltip: { trigger: "item", formatter: p => `${esc(p.name)}: ${esc(num(p.value))}` },
      xAxis: { type: "value", axisLabel: { color: th.muted, fontSize: 10, hideOverlap: true }, splitLine: { lineStyle: { color: th.grid } } },
      yAxis: { type: "category", data: data.map(d => d[0]), inverse: true, axisLabel: { color: th.muted, fontSize: 10 } },
      series: [{ type: "bar", data: data.map(d => d[1]), itemStyle: { color: th.palette[0], borderRadius: [0, 3, 3, 0] }, barMaxWidth: 14 }]
    }));
  }

  /* --- tab 4: stakeholders */
  function profileCard(p, i) {
    const fields = objs().map(o => {
      if (p.kind === "asp") {
        const lab = t(o.sense === "max" ? "decide.g.thr.max" : "decide.g.thr.min");
        return `<label class="dc-pf">${esc(o.id)} <small>${esc(lab)}</small><input type="number" step="any" value="${p.thr[o.id] ?? ""}" placeholder="${esc(num(o.quantiles["50"]))}" data-bind="pthr" data-i="${i}" data-obj="${esc(o.id)}" aria-label="${esc(p.name)} ${esc(objLabel(o))} ${esc(lab)}"></label>`;
      }
      return `<div class="dc-pf dc-pf2"><span>${esc(o.id)}</span><input type="number" step="any" value="${p.lo[o.id] ?? ""}" placeholder="${esc(num(o.min))}" data-bind="plo" data-i="${i}" data-obj="${esc(o.id)}" aria-label="${esc(p.name)} ${esc(o.id)} ${esc(t("decide.b.min"))}">
        <input type="number" step="any" value="${p.hi[o.id] ?? ""}" placeholder="${esc(num(o.max))}" data-bind="phi" data-i="${i}" data-obj="${esc(o.id)}" aria-label="${esc(p.name)} ${esc(o.id)} ${esc(t("decide.b.max"))}"></div>`;
    }).join("");
    return `<fieldset class="dc-profile"><legend class="dc-vh">${esc(p.name)}</legend>
      <div class="dc-phead"><input type="text" maxlength="60" value="${esc(p.name)}" data-bind="pname" data-i="${i}" aria-label="${esc(t("decide.g.name"))}">
      <select data-bind="pkind" data-i="${i}" aria-label="${esc(t("decide.g.kind"))}"><option value="asp" ${p.kind === "asp" ? "selected" : ""}>${esc(t("decide.g.kind.asp"))}</option><option value="bounds" ${p.kind === "bounds" ? "selected" : ""}>${esc(t("decide.g.kind.bounds"))}</option></select>
      <button type="button" class="ext-panel-btn" data-act="p-del" data-i="${i}" aria-label="${esc(t("decide.g.remove"))}" title="${esc(t("decide.g.remove"))}">×</button></div>
      <div class="dc-pfields">${fields}</div></fieldset>`;
  }
  function paintGroup() {
    const el = pane(); if (!el || S.tab !== "group") return;
    el.innerHTML = `<p class="ext-note">${esc(t("decide.g.intro"))}</p>
      <div class="dc-profiles">${S.profiles.map(profileCard).join("")}</div>
      <div class="ext-row"><button type="button" class="ext-btn" data-act="p-add" ${S.profiles.length >= MAX_PROFILES ? "disabled" : ""}>${esc(t("decide.g.add"))}</button>
      <button type="button" class="ext-btn primary" data-act="g-run" ${S.profiles.length ? "" : "disabled"}>${esc(t("decide.g.run"))}</button>
      <small class="ext-note">${esc(t("decide.g.max", { n: MAX_PROFILES }))}</small></div>
      <div class="dc-gout" aria-live="polite"></div>`;
    paintGroupResult();
  }
  function paintGroupResult() {
    const box = root && root.querySelector(".dc-gout"); if (!box || !S.groupRes) { if (box) box.innerHTML = ""; return; }
    const g = S.groupRes;
    let status;
    if (!g.consensus_empty) status = `<p class="dc-status ok">${esc(t("decide.g.consensus", { n: num(g.n_consensus, 0) }))}</p>`;
    else if (g.max_acceptance === 0) status = `<p class="dc-status warn">${esc(t("decide.g.nobody"))}</p>`;
    else status = `<p class="dc-status warn">${esc(t("decide.g.consensus_empty", { n: num(g.most_accepted.length, 0), k: g.max_acceptance, p: g.n_profiles }))}</p>`;
    const per = g.profiles.map(p => `<div class="ext-kpi"><b>${esc(num(p.n_acceptable, 0))}</b><span>${esc(p.name)}</span></div>`).join("");
    const list = (g.consensus_empty ? g.most_accepted : g.consensus_ids.map(id => ({ ...(recordById(id) || { solution_id: id }), accepted_by: g.profiles.map(p => p.name) }))).slice(0, 15);
    const keys = objs().map(o => o.id);
    const rows = list.map(r => `<tr><td><button type="button" class="dc-link" data-act="pick" data-sid="${esc(r.solution_id)}">${esc(r.solution_id)}</button></td>${keys.map(k => `<td class="num">${r.objectives ? esc(num(r.objectives[k])) : nd()}</td>`).join("")}<td>${esc((r.accepted_by || []).join(", "))}</td></tr>`).join("");
    box.innerHTML = status + `<div class="ext-kpis">${per}</div>
      <h5>${esc(t("decide.g.hist"))}</h5><div class="ext-chart dc-chart-sm" id="dcHist" role="img" aria-label="${esc(t("decide.g.hist"))}"></div>
      ${rows ? `<div class="ext-table-wrap dc-twrap"><table class="ext-table dc-table"><thead><tr><th scope="col">${esc(t("decide.sol.id"))}</th>${keys.map(k => `<th scope="col" class="num">${esc(k)}</th>`).join("")}<th scope="col">${esc(t("decide.g.accepted_by"))}</th></tr></thead><tbody>${rows}</tbody></table></div>` : ""}`;
    ext.chart(box.querySelector("#dcHist"), th => ({
      grid: { left: 52, right: 10, top: 10, bottom: 34 },
      tooltip: { trigger: "axis" },
      xAxis: { type: "category", data: g.acceptance_histogram.map(h => String(h.n_profiles)), name: t("decide.g.hist_x"), nameLocation: "middle", nameGap: 22, nameTextStyle: { color: th.muted, fontSize: 11 }, axisLabel: { color: th.muted } },
      yAxis: { type: "value", axisLabel: { color: th.muted, fontSize: 10 }, splitLine: { lineStyle: { color: th.grid } } },
      series: [{ type: "bar", data: g.acceptance_histogram.map((h, i) => ({ value: h.n_solutions, itemStyle: { color: i === g.n_profiles ? th.palette[0] : th.palette[9] } })), barMaxWidth: 28 }]
    }));
  }

  /* --- tab 5: weight robustness */
  function paintWeights() {
    const el = pane(); if (!el || S.tab !== "weights") return;
    const wbRows = objs().map(o => { const r = S.wb[o.id] || {}; return `<div class="dc-pf dc-pf2"><span>${esc(o.id)}</span>
      <input type="number" min="0" max="1" step="0.05" value="${r.min ?? ""}" placeholder="0" data-bind="wmin" data-obj="${esc(o.id)}" aria-label="${esc(o.id)} ${esc(t("decide.b.min"))}">
      <input type="number" min="0" max="1" step="0.05" value="${r.max ?? ""}" placeholder="1" data-bind="wmax" data-obj="${esc(o.id)}" aria-label="${esc(o.id)} ${esc(t("decide.b.max"))}"></div>`; }).join("");
    let out = "";
    if (S.mc) {
      const m = S.mc, keys = objs().map(o => o.id);
      const rows = m.rows.map((r, i) => `<tr><td class="num">${i + 1}</td><td><button type="button" class="dc-link" data-act="pick" data-sid="${esc(r.solution_id)}">${esc(r.solution_id)}</button></td>
        <td class="dc-pcell"><span class="dc-pbar" aria-hidden="true"><i style="width:${(100 * r.p_topk).toFixed(1)}%"></i></span><span>${esc(pct(r.p_topk))}</span></td>
        <td class="num">${esc(pct(r.p_top1))}</td>${keys.map(k => `<td class="num">${esc(num(r.objectives[k]))}</td>`).join("")}</tr>`).join("");
      out = `<p class="dc-small">${esc(t("decide.w.meta", { n: num(m.n_draws, 0), seed: m.seed, alpha: m.alpha, t1: m.n_ever_top1, k: m.k, tk: m.n_ever_topk }))}</p>
        <div class="ext-table-wrap dc-twrap"><table class="ext-table dc-table"><thead><tr><th scope="col" class="num">${esc(t("decide.w.rank"))}</th><th scope="col">${esc(t("decide.sol.id"))}</th>
        <th scope="col">${esc(t("decide.w.p_topk", { k: m.k }))}</th><th scope="col" class="num">${esc(t("decide.w.p_top1"))}</th>${keys.map(k => `<th scope="col" class="num">${esc(k)}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>`;
    }
    el.innerHTML = `<p class="dc-status info">${esc(t("decide.w.intro"))}</p>
      <div class="dc-wtop"><label class="ext-field">${esc(t("decide.w.alpha"))}<select data-bind="alpha">${[1, 5, 20].map(a => `<option value="${a}" ${S.alpha === a ? "selected" : ""}>${esc(t(`decide.w.alpha${a}`))}</option>`).join("")}</select></label>
      <button type="button" class="ext-btn primary" data-act="w-run">${esc(t("decide.w.run"))}</button></div>
      <details class="dc-details" ${Object.keys(S.wb).length ? "open" : ""}><summary>${esc(t("decide.w.bounds"))}</summary><div class="dc-pfields">${wbRows}</div></details>
      <div aria-live="polite">${out}</div>
      <p class="ext-note">${esc(t("decide.w.note"))}</p>`;
  }

  /* --- tab 6: decision log */
  function paintLog() {
    const el = pane(); if (!el || S.tab !== "log") return;
    if (!el.querySelector(".dc-logform")) {
      el.innerHTML = `<p class="ext-note">${esc(t("decide.l.intro"))}</p>
        <div class="dc-logform">
          <p class="dc-small dc-logcur"></p>
          <label class="ext-field">${esc(t("decide.l.author"))}<input type="text" maxlength="80" data-bind="author" value="${esc(readAuthor())}"></label>
          <label class="ext-field">${esc(t("decide.l.note"))}<textarea rows="3" maxlength="2000" data-bind="note" placeholder="${esc(t("decide.l.note_ph"))}"></textarea></label>
          <label class="dc-use"><input type="checkbox" data-bind="ctx" checked> <span>${esc(t("decide.l.context"))}</span></label>
          <div class="ext-row"><button type="button" class="ext-btn primary" data-act="l-save">${esc(t("decide.l.save"))}</button></div>
        </div>
        <div class="dc-loghead"><h5>${esc(t("decide.l.list"))}</h5>
          <label class="dc-use"><input type="checkbox" data-bind="onlyrun" ${S.onlyRun ? "checked" : ""}> <span>${esc(t("decide.l.only_run"))}</span></label></div>
        <div class="ext-row"><span class="dc-verify" aria-live="polite"></span><button type="button" class="ext-btn" data-act="l-verify">${esc(t("decide.l.verify"))}</button>
          <a class="ext-btn" data-href="csv" href="#" download>${esc(t("decide.l.csv"))}</a><a class="ext-btn" data-href="json" href="#" download>${esc(t("decide.l.json"))}</a></div>
        <ol class="dc-loglist"></ol>`;
      if (!S.log) { loadLog(); }
    }
    const curEl = el.querySelector(".dc-logcur");
    curEl.textContent = S.cur ? t("decide.current", { id: S.cur.solution_id }) : t("decide.no_current");
    el.querySelector("[data-act=l-save]").disabled = !S.cur;
    const q = S.onlyRun && S.runId ? `?run_id=${encodeURIComponent(S.runId)}` : "";
    el.querySelector("[data-href=csv]").href = `${API}/log.csv${q}`;
    el.querySelector("[data-href=json]").href = `${API}/log.json${q}`;
    const v = S.log && S.log.verify, badge = el.querySelector(".dc-verify");
    if (v) { badge.className = `dc-verify ${v.verified ? "ok" : "bad"}`; badge.textContent = v.verified ? t("decide.l.verified", { n: v.n_records ?? 0 }) : t("decide.l.broken", { n: v.broken_at ?? "?", reason: v.reason || "" }); }
    const list = el.querySelector(".dc-loglist");
    const recs = (S.log && S.log.records) || [];
    list.innerHTML = recs.length ? recs.map(r => `<li class="dc-logrec"><div class="dc-logmeta"><b>#${esc(r.seq)}</b> <button type="button" class="dc-link" data-act="pick-run" data-run="${esc(r.run_id)}" data-sid="${esc(r.solution_id)}">${esc(r.solution_id)}</button>
      <small>${esc(new Date(r.created_at).toLocaleString(P.locale ? P.locale() : undefined))}${r.author ? ` · ${esc(r.author)}` : ""}</small></div>
      <p>${esc(r.note)}</p><code title="SHA-256">${esc(String(r.record_sha256).slice(0, 16))}…</code></li>`).join("") : `<li class="dc-small">${esc(t("decide.l.empty"))}</li>`;
  }

  /* --- tab 7: similar front portfolios */
  function simIds() { return [...new Set(String(S.simText || "").split(/[\s,;]+/).map(x => x.trim()).filter(Boolean))]; }
  function takeSketch() {
    const getter = window.PARETIZ_SITES_SKETCH;
    if (typeof getter !== "function") { ext.toast(t("decide.sim.no_sketch")); return; }
    const ids = getter() || [];
    if (!ids.length) { ext.toast(t("decide.sim.sketch_empty")); return; }
    S.simText = ids.join(", "); S.simRes = null;
    if (S.tab === "similar") paintSimilar();
    runSimilar();
  }
  let simSeq = 0;
  async function runSimilar() {
    const ids = simIds();
    if (!ids.length) { ext.toast(t("decide.sim.need_ids")); return; }
    const my = ++simSeq;
    const body = { candidate_ids: ids, k: 10 };
    if (S.simScope === "run" && S.runId) body.run_id = S.runId;
    panelApi.busy(true);
    try { const res = await ext.api(`${API}/similar`, { method: "POST", body }); if (my === simSeq) { S.simRes = res; S.simOpen = null; } }
    catch (e) { if (my === simSeq) { S.simRes = { error: e.message }; } }
    finally { if (my === simSeq) panelApi.busy(false); }
    if (S.tab === "similar") paintSimilar();
  }
  function simRunBlock(r) {
    const mode = t(r.mode === "afet" ? "decide.run.afet" : r.mode === "gundelik" ? "decide.run.gundelik" : "decide.run.other");
    const head = `<h5>${esc(mode)} · <span class="dc-mono">${esc(r.run_id)}</span></h5>`;
    if (r.error) return head + `<p class="dc-err">${esc(t("decide.sim.err_run", { run: mode, msg: r.error }))}</p>`;
    const cv = r.coverage;
    const cov = `<p class="dc-small">${esc(t("decide.sim.coverage", { n: r.n_sketch, on: cv.n_on_front, share: pct(cv.share_on_front), med: pct(cv.median_frequency), medon: cv.median_frequency_on_front === null ? t("ext.no_data") : pct(cv.median_frequency_on_front) }))}</p>`;
    if (!r.matches.length) return head + cov + `<p class="dc-status warn">${esc(t("decide.sim.none"))}</p>`;
    const rows = r.matches.map(m => {
      const key = `${r.run_id}|${m.solution_id}`, open_ = S.simOpen === key, shown = S.mapShown === key;
      const detail = open_ ? `<tr class="dc-simdet"><td colspan="5">
        <div class="dc-simobj">${(S.sum ? objs() : Object.keys(m.objectives).map(id => ({ id, unit: "" }))).map(o => `<span><b>${esc(o.id)}</b> ${esc(num(m.objectives[o.id]))} <small>${esc(unitLabel(o.unit))} · ${esc(t("decide.sim.pctl", { p: pct(m.percentiles[o.id]) }))}</small></span>`).join("")}
          <span><b>${esc(t("decide.sol.create"))}</b> ${esc(num(m.n_create, 0))} · <b>${esc(t("decide.sol.upgrade"))}</b> ${esc(num(m.n_upgrade, 0))}</span></div>
        <div class="dc-diff"><div><h6>${esc(t("decide.sim.plus", { n: m.only_in_solution.length }))}</h6><p class="dc-plus">${m.only_in_solution.length ? m.only_in_solution.map(c => `<span>+${esc(c)}</span>`).join(" ") : nd()}</p></div>
          <div><h6>${esc(t("decide.sim.minus", { n: m.only_in_sketch.length }))}</h6><p class="dc-minus">${m.only_in_sketch.length ? m.only_in_sketch.map(c => `<span>−${esc(c)}</span>`).join(" ") : nd()}</p></div></div>
        <div class="dc-actions"><button type="button" class="ext-btn primary" data-act="sim-map" data-run="${esc(r.run_id)}" data-sid="${esc(m.solution_id)}">${esc(shown ? t("decide.hide_map") : t("decide.show_map"))}</button></div></td></tr>` : "";
      return `<tr class="${open_ ? "sel" : ""}"><td><button type="button" class="dc-link" data-act="sim-open" data-run="${esc(r.run_id)}" data-sid="${esc(m.solution_id)}" aria-expanded="${open_}">${esc(m.solution_id)}</button></td>
        <td class="dc-pcell"><span class="dc-pbar" aria-hidden="true"><i style="width:${(100 * m.jaccard).toFixed(1)}%"></i></span><span>${esc(pct(m.jaccard))}</span></td>
        <td class="num">${m.weighted_overlap === null ? nd() : esc(pct(m.weighted_overlap))}</td><td class="num">${esc(num(m.n_shared, 0))}</td>
        <td class="num"><span class="dc-plus">+${esc(m.only_in_solution.length)}</span> <span class="dc-minus">−${esc(m.only_in_sketch.length)}</span></td></tr>${detail}`;
    }).join("");
    return head + cov + `<p class="dc-small">${esc(t("decide.sim.overlapping", { n: num(r.n_overlapping_solutions, 0), k: r.matches.length }))}</p>
      <div class="ext-table-wrap dc-twrap dc-simwrap"><table class="ext-table dc-table"><thead><tr><th scope="col">${esc(t("decide.sol.id"))}</th><th scope="col">${esc(t("decide.sim.col.jac"))}</th>
      <th scope="col" class="num">${esc(t("decide.sim.col.w"))}</th><th scope="col" class="num">${esc(t("decide.sim.col.shared"))}</th><th scope="col" class="num">${esc(t("decide.sim.col.diff"))}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  function paintSimilar() {
    const el = pane(); if (!el || S.tab !== "similar") return;
    disposeCharts(el);
    const n = simIds().length;
    let out = "";
    if (S.simRes && S.simRes.error) out = `<p class="dc-err">${esc(S.simRes.error)}</p>`;
    else if (S.simRes) {
      out = (S.simRes.unknown_ids && S.simRes.unknown_ids.length ? `<p class="dc-status warn">${esc(t("decide.sim.unknown", { ids: S.simRes.unknown_ids.join(", ") }))}</p>` : "") +
        S.simRes.runs.map(simRunBlock).join("");
    }
    el.innerHTML = `<p class="ext-note">${esc(t("decide.sim.intro"))}</p>
      <label class="ext-field">${esc(t("decide.sim.ids"))}<textarea class="dc-simtext" rows="3" data-bind="simtext" placeholder="${esc(t("decide.sim.ids_ph"))}">${esc(S.simText)}</textarea></label>
      <div class="dc-simbar"><label class="ext-field">${esc(t("decide.sim.scope"))}<select data-bind="simscope">
        <option value="both" ${S.simScope === "both" ? "selected" : ""}>${esc(t("decide.sim.scope_both"))}</option>
        <option value="run" ${S.simScope === "run" ? "selected" : ""}>${esc(t("decide.sim.scope_run"))}</option></select></label>
        <div class="ext-row"><button type="button" class="ext-btn" data-act="sim-sketch">${esc(t("decide.sim.from_sketch"))}</button>
        <button type="button" class="ext-btn primary" data-act="sim-run">${esc(t("decide.sim.run"))}</button>
        ${n ? `<small class="ext-note">${esc(t("decide.sim.n_ids", { n }))}</small>` : ""}</div></div>
      <div class="dc-simout" aria-live="polite">${out}</div>
      <p class="ext-note">${esc(t("decide.sim.note"))}</p>`;
  }

  /* --- decision sessions: save / restore / export / import / shareable link */
  const LINK_MAX = 2048;
  const SESSION_NAME_RE = /^[\p{L}\p{N} _\-.(),]+$/u;
  const RESERVED_NAMES = new Set(["verify", "validate", "by-name", "sessions.csv"]);
  const IMPORT_MAX = 128 * 1024;
  function snapshot() {
    const clean = o => Object.fromEntries(Object.entries(o || {}).filter(([, v]) => v !== "" && v !== null && v !== undefined && Number.isFinite(+v)).map(([k, v]) => [k, +v]));
    const out = { v: 1, run_id: S.runId, tab: S.tab, asp: clean(S.asp), use: { ...S.use }, bounds: {}, axes: { ...S.axes },
      profiles: S.profiles.map(pr => ({ name: pr.name, kind: pr.kind, thr: clean(pr.thr), lo: clean(pr.lo), hi: clean(pr.hi) })),
      alpha: S.alpha, wb: {}, cur: S.cur ? S.cur.solution_id : null, sim: { ids: simIds(), scope: S.simScope } };
    // only bounds that narrow the front are stored (full range = no bound)
    objs().forEach(o => { const b = S.bounds[o.id]; if (!b) return; const r = {}; if (+b.min > o.min) r.min = +b.min; if (+b.max < o.max) r.max = +b.max; if (Object.keys(r).length) out.bounds[o.id] = { min: r.min ?? null, max: r.max ?? null }; });
    Object.entries(S.wb).forEach(([k, r]) => { const lo = r.min === "" || r.min === undefined ? null : +r.min, hi = r.max === "" || r.max === undefined ? null : +r.max; if (lo !== null || hi !== null) out.wb[k] = { min: lo, max: hi }; });
    return out;
  }
  /** Applies a validated session to a loaded front: unknown objectives are ignored, bounds clipped to the front. */
  function applyLoaded(sess) {
    const ids = objs().map(o => o.id);
    Object.entries(sess.asp || {}).forEach(([k, v]) => { if (ids.includes(k)) S.asp[k] = v; });
    Object.entries(sess.use || {}).forEach(([k, v]) => { if (ids.includes(k)) S.use[k] = v; });
    Object.entries(sess.bounds || {}).forEach(([k, r]) => { const o = obj(k); if (!o) return;
      S.bounds[k] = { min: r.min === null ? o.min : Math.max(o.min, Math.min(o.max, r.min)), max: r.max === null ? o.max : Math.max(o.min, Math.min(o.max, r.max)) }; });
    if (sess.axes && ids.includes(sess.axes.x)) S.axes.x = sess.axes.x;
    if (sess.axes && ids.includes(sess.axes.y)) S.axes.y = sess.axes.y;
    if (Array.isArray(sess.profiles) && sess.profiles.length) S.profiles = sess.profiles.map(pr => ({ name: pr.name, kind: pr.kind, thr: { ...pr.thr }, lo: { ...pr.lo }, hi: { ...pr.hi } }));
    if (sess.alpha) S.alpha = Number(sess.alpha);
    S.wb = {}; Object.entries(sess.wb || {}).forEach(([k, r]) => { if (ids.includes(k)) S.wb[k] = { min: r.min ?? "", max: r.max ?? "" }; });
    if (sess.sim) { S.simText = (sess.sim.ids || []).join(", "); S.simScope = sess.sim.scope || "both"; S.simRes = null; }
    if (sess.tab && TABS.includes(sess.tab)) S.tab = sess.tab;
    if (sess.cur && S.pts && S.pts.ids.includes(sess.cur)) { setCurrent(sess.cur); S.keepCur = true; }
  }
  async function restoreSession(sess, label) {
    if (!sess) return;
    S.pendingRestore = { sess, label };
    if (sess.run_id && S.runs.length && !S.runs.some(r => r.run_id === sess.run_id)) ext.toast(t("decide.ss.run_missing", { run: sess.run_id }));
    else if (sess.run_id) S.runId = sess.run_id;
    if (S.runs.length) await loadFront();
  }
  async function loadSessions() {
    try { S.sessions = await ext.api(`${API}/sessions?limit=100`); } catch (e) { S.sessions = { error: e.message }; }
    paintSessions();
  }
  function paintSessions() {
    const box = panelApi && panelApi.body.querySelector(".dc-sesslist"); if (!box) return;
    const ss = S.sessions;
    if (!ss) { box.innerHTML = `<p class="dc-small">${esc(t("ext.loading"))}</p>`; return; }
    if (ss.error) { box.innerHTML = `<p class="dc-err">${esc(ss.error)}</p>`; return; }
    const v = ss.verify || {};
    const badge = `<span class="dc-verify ${v.verified ? "ok" : "bad"}">${esc(v.verified ? t("decide.ss.verified", { n: v.n_records ?? 0 }) : t("decide.ss.broken", { n: v.broken_at ?? "?", reason: v.reason || "" }))}</span>`;
    const rows = ss.sessions.map(r => `<li><div><b>${esc(r.name)}</b><small>${esc(t("decide.ss.row", { run: r.run_id || t("ext.no_data"), at: new Date(r.updated_at).toLocaleString(P.locale ? P.locale() : undefined) }))}</small></div>
      <div class="dc-sessbtns"><button type="button" class="ext-btn" data-act="ss-open" data-name="${esc(r.name)}">${esc(t("decide.ss.open"))}</button>
      <button type="button" class="ext-btn" data-act="ss-export" data-name="${esc(r.name)}" aria-label="${esc(t("decide.ss.export") + " " + r.name)}">JSON</button>
      <button type="button" class="ext-panel-btn" data-act="ss-del" data-name="${esc(r.name)}" aria-label="${esc(t("decide.ss.delete") + " " + r.name)}" title="${esc(t("decide.ss.delete"))}">×</button></div></li>`).join("");
    const meta = `<p class="dc-small">${esc(t("decide.ss.count", { n: ss.n_sessions, max: ss.max_sessions }))}</p>${ss.n_hidden_invalid ? `<p class="dc-status warn">${esc(t("decide.ss.hidden", { n: ss.n_hidden_invalid }))}</p>` : ""}`;
    box.innerHTML = `<h5>${esc(t("decide.ss.list"))}</h5>${badge}${meta}${rows ? `<ul class="dc-sessrows">${rows}</ul>` : `<p class="dc-small">${esc(t("decide.ss.empty"))}</p>`}`;
  }
  async function saveSession() {
    const input = panelApi.body.querySelector("[data-bind=ssname]");
    const d = new Date(), two = n => String(n).padStart(2, "0");
    const stamp = `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}.${two(d.getMinutes())}`; // local time, name-safe
    const name = (input && input.value.trim()) || t("decide.ss.default_name", { d: stamp });
    if (!SESSION_NAME_RE.test(name) || name.length > 60 || !/[\p{L}\p{N}]/u.test(name) || RESERVED_NAMES.has(name.toLowerCase())) { ext.toast(t("decide.ss.bad_name")); return; }
    try { await ext.api(`${API}/sessions`, { method: "POST", body: { name, session: snapshot() } }); ext.toast(t("decide.ss.saved", { name })); if (input) input.value = ""; }
    catch (e) { err(e); }
    loadSessions();
  }
  async function openSession(name) {
    try { const res = await ext.api(`${API}/sessions/by-name?name=${encodeURIComponent(name)}`); await restoreSession(res.session, name); }
    catch (e) { err(e); }
  }
  async function deleteSession(name) {
    if (!window.confirm(t("decide.ss.confirm_delete", { name }))) return;
    try { await ext.api(`${API}/sessions/by-name?name=${encodeURIComponent(name)}`, { method: "DELETE" }); ext.toast(t("decide.ss.deleted", { name })); }
    catch (e) { err(e); }
    loadSessions();
  }
  async function exportSession(name) {
    try {
      const doc = name ? await ext.api(`${API}/sessions/by-name?name=${encodeURIComponent(name)}`)
        : { schema: "paretiz.decide_session/1", name: t("decide.ss.default_name", { d: new Date().toISOString().slice(0, 16) }), session: (await ext.api(`${API}/sessions/validate`, { method: "POST", body: { session: snapshot() } })).session };
      const out = { schema: doc.schema, name: doc.name, saved_at: doc.saved_at || new Date().toISOString(), session: doc.session };
      const safe = String(out.name).replace(/[^A-Za-z0-9ÇĞİÖŞÜçğıöşü_-]+/g, "_").slice(0, 60);
      ext.download(`paretiz_karar_oturumu_${safe}.json`, JSON.stringify(out, null, 1), "application/json");
    } catch (e) { err(e); }
  }
  async function importSession(file) {
    if (!file) return;
    if (file.size > IMPORT_MAX) { ext.toast(t("decide.ss.import_big")); return; }
    try {
      const doc = JSON.parse(await file.text());
      const res = await ext.api(`${API}/sessions/validate`, { method: "POST", body: { session: doc } });
      await restoreSession(res.session, doc && doc.name ? String(doc.name) : file.name);
    } catch (e) { ext.toast(t("decide.ss.import_bad", { msg: e.message })); }
  }
  function b64urlEncode(str) { const bytes = new TextEncoder().encode(str); let bin = ""; bytes.forEach(b => { bin += String.fromCharCode(b); }); return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); }
  function b64urlDecode(s) { const b64 = s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4); const bin = atob(b64); return new TextDecoder().decode(Uint8Array.from(bin, c => c.charCodeAt(0))); }
  async function shareLink() {
    let session;
    try { session = (await ext.api(`${API}/sessions/validate`, { method: "POST", body: { session: snapshot() } })).session; } catch (e) { err(e); return; }
    // compact form: drop empty containers and nulls
    const compact = JSON.parse(JSON.stringify(session, (k, v) => (v === null || (v && typeof v === "object" && !Array.isArray(v) && !Object.keys(v).length) || (Array.isArray(v) && !v.length) ? undefined : v)));
    const enc = b64urlEncode(JSON.stringify(compact));
    const box = panelApi.body.querySelector("[data-bind=sslink]");
    if (enc.length > LINK_MAX) { ext.toast(t("decide.ss.link_too_long", { n: enc.length })); if (box) { box.value = ""; box.hidden = true; } return; }
    const url = `${location.origin}${location.pathname}${location.search}#decide=${enc}`;
    if (box) { box.hidden = false; box.value = url; box.select(); }
    try { await navigator.clipboard.writeText(url); ext.toast(t("decide.ss.link_copied")); } catch (_) { ext.toast(t("decide.ss.link_ready")); }
  }
  /** On page load: #decide=<base64url json> (≤ 2 KB) opens Karar Odası with that session after server-side validation. */
  async function restoreFromHash() {
    const m = /^#decide=([A-Za-z0-9_-]+)$/.exec(BOOT_HASH);
    if (!m) return;
    if (m[1].length > LINK_MAX) { ext.toast(t("decide.ss.link_too_long", { n: m[1].length })); return; }
    try {
      const raw = JSON.parse(b64urlDecode(m[1]));
      const res = await ext.api(`${API}/sessions/validate`, { method: "POST", body: { session: raw } });
      ext.open("decide", { restore: res.session });
    } catch (e) { ext.toast(t("decide.ss.link_bad", { msg: e.message })); }
  }
  function sessionsBlock() {
    return `<details class="dc-details dc-sess" ${S.sessOpen ? "open" : ""}><summary>${esc(t("decide.ss.title"))}</summary>
      <p class="dc-small">${esc(t("decide.ss.intro"))}</p>
      <div class="dc-sessform"><label class="ext-field">${esc(t("decide.ss.name"))}<input type="text" maxlength="60" data-bind="ssname"></label>
        <button type="button" class="ext-btn primary" data-act="ss-save">${esc(t("decide.ss.save"))}</button></div>
      <div class="ext-row dc-sessio"><button type="button" class="ext-btn" data-act="ss-export">${esc(t("decide.ss.export"))}</button>
        <label class="ext-btn dc-file">${esc(t("decide.ss.import"))}<input type="file" accept=".json,application/json" data-bind="ssimport"></label>
        <button type="button" class="ext-btn" data-act="ss-link">${esc(t("decide.ss.link"))}</button></div>
      <input type="text" class="dc-linkbox" data-bind="sslink" readonly hidden aria-label="${esc(t("decide.ss.link"))}">
      <div class="dc-sesslist"></div></details>`;
  }

  /* ---------------------------------------------------------------- events */
  function switchTab(k, focus) {
    if (!TABS.includes(k)) return;
    S.tab = k;
    root.querySelectorAll(".dc-tabs [role=tab]").forEach(b => { const on = b.dataset.tab === k; b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; if (on && focus) b.focus(); });
    const p = pane(); p.setAttribute("aria-labelledby", `dcTab-${k}`);
    disposeCharts(p); p.innerHTML = ""; paintPane();
    if (k === "log") loadLog();
  }
  function pick(sid) { setCurrent(sid); if (S.tab === "asp") paintNav(); else paintPane(); }

  function bind() {
    const body = panelApi.body;
    if (body._dcBound) return; body._dcBound = true;
    body.addEventListener("click", ev => {
      const tab = ev.target.closest("[role=tab][data-tab]"); if (tab && root && root.contains(tab)) { switchTab(tab.dataset.tab); return; }
      const b = ev.target.closest("[data-act]"); if (!b || !body.contains(b)) return;
      const act = b.dataset.act, sid = b.dataset.sid;
      if (act === "explorer") { try { window.PARETIZ_EXPLORER.open(S.runId, b); } catch (e) { err(e); } }
      else if (act === "map") toggleMap(sid);
      else if (act === "goto-trade") { setCurrent(sid, S.cur && S.cur.solution_id === sid ? S.cur : null); switchTab("trade", true); }
      else if (act === "goto-log") { setCurrent(sid, S.cur && S.cur.solution_id === sid ? S.cur : null); switchTab("log", true); }
      else if (act === "pick") pick(sid);
      else if (act === "pick-run") { if (b.dataset.run === S.runId) pick(sid); }
      else if (act === "asp-reset") { objs().forEach(o => { S.asp[o.id] = o.quantiles["50"]; S.use[o.id] = true; }); paintAsp(); runNav(); }
      else if (act === "b-reset") { objs().forEach(o => { S.bounds[o.id] = { min: o.min, max: o.max }; }); pane().innerHTML = ""; paintBounds(); runBounds(); }
      else if (act === "p-add") { if (S.profiles.length < MAX_PROFILES) { S.profiles.push(newProfile(S.profiles.length + 1)); paintGroup(); } }
      else if (act === "p-del") { S.profiles.splice(+b.dataset.i, 1); S.groupRes = null; paintGroup(); }
      else if (act === "g-run") runGroup();
      else if (act === "w-run") runWeights();
      else if (act === "l-save") saveNote();
      else if (act === "l-verify") loadLog();
      else if (act === "sim-sketch") takeSketch();
      else if (act === "sim-run") runSimilar();
      else if (act === "sim-open") { const key = `${b.dataset.run}|${sid}`; S.simOpen = S.simOpen === key ? null : key; paintSimilar(); }
      else if (act === "sim-map") toggleMap(sid, b.dataset.run);
      else if (act === "base-map") toggleBaseMap(b.dataset.bid);
      else if (act === "ss-save") saveSession();
      else if (act === "ss-open") openSession(b.dataset.name);
      else if (act === "ss-del") deleteSession(b.dataset.name);
      else if (act === "ss-export") exportSession(b.dataset.name || null);
      else if (act === "ss-link") shareLink();
    });
    body.addEventListener("keydown", ev => {
      const tab = ev.target.closest && ev.target.closest(".dc-tabs [role=tab]"); if (!tab) return;
      const i = TABS.indexOf(tab.dataset.tab);
      let n = null;
      if (ev.key === "ArrowRight") n = (i + 1) % TABS.length; else if (ev.key === "ArrowLeft") n = (i - 1 + TABS.length) % TABS.length;
      else if (ev.key === "Home") n = 0; else if (ev.key === "End") n = TABS.length - 1;
      if (n !== null) { ev.preventDefault(); switchTab(TABS[n], true); }
    });
    const onField = ev => {
      const el = ev.target, bnd = el.dataset && el.dataset.bind; if (!bnd) return;
      const id = el.dataset.obj, live = ev.type === "input";
      if (bnd === "run" && !live) { S.runId = el.value; S.log = null; loadFront(); return; }
      if (bnd === "use" && !live) { S.use[id] = el.checked; paintAsp(); scheduleNav(); return; }
      if (bnd === "asp" || bnd === "aspn") {
        const v = parseFloat(el.value); if (!Number.isFinite(v)) return;
        S.asp[id] = v;
        const twin = root.querySelector(`[data-bind=${bnd === "asp" ? "aspn" : "asp"}][data-obj="${CSS.escape(id)}"]`); if (twin) twin.value = bnd === "asp" ? +v.toPrecision(8) : v;
        scheduleNav(); return;
      }
      if (bnd in BOUND_TWIN) {
        let v = parseFloat(el.value); if (!Number.isFinite(v)) return;
        const side = bnd.startsWith("bmin") ? "min" : "max", b = S.bounds[id], isBox = bnd.endsWith("n");
        if (side === "min" && v > b.max) v = b.max;
        if (side === "max" && v < b.min) v = b.min;
        b[side] = v;
        const twin = root.querySelector(`[data-bind=${BOUND_TWIN[bnd]}][data-obj="${CSS.escape(id)}"]`);
        if (twin) twin.value = isBox ? v : +v.toPrecision(8);
        if (!live && isBox) el.value = +v.toPrecision(8);
        scheduleBounds();
        return;
      }
      if (bnd === "ax" && !live) { S.axes[el.dataset.axis] = el.value; drawScatter(S.tab === "baselines" ? "#dcBaseScatter" : "#dcScatter"); return; }
      if (bnd === "pair" && !live) { S.pair[el.dataset.side] = el.value; paintRate(); return; }
      if (bnd === "pname") { const p = S.profiles[+el.dataset.i]; if (p) p.name = el.value.trim() || t("decide.g.default_name", { n: +el.dataset.i + 1 }); return; }
      if (bnd === "pkind" && !live) { const p = S.profiles[+el.dataset.i]; if (p) { p.kind = el.value; paintGroup(); } return; }
      if (bnd === "pthr" || bnd === "plo" || bnd === "phi") { const p = S.profiles[+el.dataset.i]; if (p) p[{ pthr: "thr", plo: "lo", phi: "hi" }[bnd]][id] = el.value.trim(); return; }
      if (bnd === "alpha" && !live) { S.alpha = +el.value; return; }
      if (bnd === "wmin" || bnd === "wmax") { S.wb[id] = S.wb[id] || {}; S.wb[id][bnd === "wmin" ? "min" : "max"] = el.value.trim(); if (S.wb[id].min === "" && S.wb[id].max === "") delete S.wb[id]; return; }
      if (bnd === "onlyrun" && !live) { S.onlyRun = el.checked; loadLog(); return; }
      if (bnd === "simtext") { S.simText = el.value; return; }
      if (bnd === "ssimport" && !live) { const f = el.files && el.files[0]; el.value = ""; importSession(f); return; }
      if (bnd === "simscope" && !live) { S.simScope = el.value; return; }
    };
    body.addEventListener("input", onField);
    body.addEventListener("change", onField);
    body.addEventListener("toggle", ev => { if (ev.target.classList && ev.target.classList.contains("dc-sess")) { S.sessOpen = ev.target.open; if (S.sessOpen) loadSessions(); } }, true);
  }

  ext.on("lang", () => { if (panelApi && !panelApi.el.hidden) render(); });
  ext.on("theme", () => { if (S.mapShown) { const m = ext.getMap(); if (m && m.getLayer(`${SRC}-line`)) m.setPaintProperty(`${SRC}-line`, "line-color", ext.isDark() ? "#f1ebe2" : "#2d2925"); } });
  ext.on("panel-close", id => { if (id === "decide") clearMap(); });

  async function open(args) {
    panelApi = ext.panel("decide", { titleKey: "decide.title", icon: "◈" });
    panelApi.el.classList.add("dc-panel");
    bind();
    if (args && TABS.includes(args.tab)) S.tab = args.tab;
    if (args && args.restore && typeof args.restore === "object") {
      S.pendingRestore = { sess: args.restore, label: null };
      if (args.restore.run_id) S.runId = args.restore.run_id;
    }
    if (args && Array.isArray(args.candidate_ids) && args.candidate_ids.length) {
      S.simText = args.candidate_ids.map(String).join(", "); S.simRes = null; S.simPending = true;
    }
    panelApi.show();
    if (S.simPending) { S.simPending = false; runSimilar(); }
    if (!S.runs.length) {
      render(); panelApi.busy(true);
      try { await loadRuns(); } catch (e) { err(e); }
      finally { panelApi.busy(false); }
      if (S.pendingRestore && S.pendingRestore.sess.run_id && S.runId !== S.pendingRestore.sess.run_id) ext.toast(t("decide.ss.run_missing", { run: S.pendingRestore.sess.run_id }));
      await loadFront();
    } else if (S.pendingRestore) await loadFront();
    else render();
  }

  P.i18nReady.then(() => { if (/^#decide=/.test(BOOT_HASH)) restoreFromHash(); });

  ext.register({
    id: "decide", icon: "◈", titleKey: "decide.title", subtitleKey: "decide.subtitle",
    keywords: ["karar", "decision", "pareto", "istek", "aspiration", "referans", "reference point", "uzlaşı", "consensus", "paydaş", "stakeholder", "ağırlık", "weight", "ödünleşim", "trade-off", "günlük", "log"],
    open
  });
})();
