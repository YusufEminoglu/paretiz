"""Karar Dosyası / Decision Dossier (``engine.ext_dossier``).

Compiles one A4 PDF (ReportLab + matplotlib) or one self-contained offline HTML
file for 1–3 Pareto portfolios of the same published ``paretiz_core`` run:

1. cover (run label, solutions, claim boundary, provenance),
2. executive comparison (objectives against the front range, counts, relative cost, Jaccard overlap),
3. maps in EPSG:5253 (district boundaries, candidates by type, scale bar, north arrow),
4. robustness (selection-share classes and a candidate × scenario heat table, via :mod:`engine.ext_robust`),
5. equity (before/after against the status quo, inequality indices, quintile incidence, via :mod:`engine.ext_equity`),
6. phasing (rule ``saglamlik``, 3 phases, via :mod:`engine.ext_phasing`),
7. candidate appendix.

Every value is read from published files or from the engines above; nothing is
optimised, re-allocated or ranked, and no portfolio is presented as preferable.
Missing values print "Veri yok" / "No data", never 0. Each section is built in
isolation: a section that cannot be built prints its reason instead of failing the
whole document.
"""

from __future__ import annotations

import base64
import html
import io
import json
import math
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

SECTIONS = ("cover", "comparison", "maps", "robustness", "equity", "phasing", "appendix")
MAX_SOLUTIONS = 3
ROBUST_THRESHOLD = 0.5
HEAT_TOP = 15
PHASING_RULE = "saglamlik"
PHASING_PHASES = 3
PHASING_THRESHOLD_S = 600
CACHE_SIZE = 12
LANGS = ("tr", "en")

KIND_COLORS = {"create": "#14756a", "upgrade": "#c96e52"}
SHARED_EDGE = "#2d2925"


class DossierNotFound(LookupError):
    """Unknown run or solution."""


class DossierInvalid(ValueError):
    """Bad request (too many solutions, mixed runs, unknown section, bad language)."""


class DossierUnavailable(RuntimeError):
    """The published run store cannot be read."""


# --------------------------------------------------------------------------- strings
STRINGS: dict[str, dict[str, str]] = {
    "tr": {
        "title": "Karar Dosyası",
        "subtitle": "Yayımlanmış Pareto portföylerinin yan yana kanıt derlemesi",
        "footer": "Keşifsel ve yayımlanmış kanıt derlemesi · tez sonucu yalnız paretiz_core koşusudur",
        "page": "Sayfa {page} / {total}",
        "no_data": "Veri yok",
        "sec.cover": "Kapak",
        "sec.comparison": "Yönetici karşılaştırması",
        "sec.maps": "Haritalar",
        "sec.robustness": "Sağlamlık",
        "sec.equity": "Hakkaniyet",
        "sec.phasing": "Etaplama",
        "sec.appendix": "Aday eki",
        "sec.failed": "Bu bölüm oluşturulamadı: {reason}",
        "sec.skipped": "Bu bölüm dosyaya dahil edilmedi.",
        "cover.run": "Koşu",
        "cover.mode": "Kip",
        "cover.scenario": "Senaryo",
        "cover.profile": "Profil",
        "cover.label": "Koşu etiketi",
        "cover.title_run": "Koşu başlığı",
        "cover.ready": "Araştırma sonucu hazır (research_result_ready)",
        "cover.date": "Derleme tarihi",
        "cover.solutions": "Dosyadaki çözümler",
        "cover.col.solution": "Çözüm",
        "cover.col.seed": "Tohum",
        "cover.col.create": "Yeni park",
        "cover.col.upgrade": "İyileştirme",
        "cover.col.feasible": "Kısıtlara uygun",
        "cover.claims": "İddia sınırı",
        "cover.claim.1": "Çözümler sezgisel Pareto yaklaşımıdır: birbirine baskın olmayan seçenekler kümesidir, tek bir kazanan yoktur.",
        "cover.claim.2": "Sistem portföy seçmez ve sıralamaz; bu dosya karşılaştırma içindir, seçim karar vericinindir.",
        "cover.claim.3": "Maliyet bağıl bir vekildir (relative_proxy_only); TL karşılığı değildir.",
        "cover.claim.4": "Sağlamlık, hakkaniyet ve etaplama bölümleri yayımlanmış dosyalar üzerindeki keşifsel okumalardır.",
        "cover.provenance": "Köken",
        "cover.sections": "Bölümler",
        "prov.run": "Koşu kimliği",
        "prov.contract": "Sözleşme SHA-256",
        "prov.code": "Kod sürümü",
        "prov.manifest": "Manifest SHA-256",
        "prov.policy": "Değerlendirme politikası",
        "prov.input": "Girdi sözleşmesi SHA-256",
        "prov.published": "Yayımlanma",
        "prov.started": "Koşu başlangıcı",
        "prov.crs": "Analitik CRS",
        "prov.generated": "Derleyen",
        "prov.generated_value": "engine.ext_dossier · salt-okunur · {ts}",
        "mode.daily": "GÜNDELİK",
        "mode.emergency": "AFET",
        "yes": "evet",
        "no": "hayır",
        "kind.create": "Yeni park",
        "kind.upgrade": "İyileştirme",
        "cmp.objectives": "Amaçlar ve cephedeki konum",
        "cmp.col.objective": "Amaç",
        "cmp.col.unit": "Birim",
        "cmp.col.sense": "Yön",
        "cmp.col.range": "Cephe aralığı (en düşük – en yüksek)",
        "cmp.cell": "{value}\n%{pct} konum",
        "cmp.note": "Hücre: amaç değeri ve altında yüzdelik konum, yani cephedeki çözümlerin bu değere eşit ya da daha düşük olanlarının payı (yüzdelik konum). ↓ modelde küçültülen amaç. {n} çözümlük cephe.",
        "cmp.counts": "Müdahale sayıları ve bağıl maliyet",
        "cmp.row.n_create": "Yeni park (create)",
        "cmp.row.n_upgrade": "İyileştirme (upgrade)",
        "cmp.row.n_total": "Toplam müdahale",
        "cmp.row.cost": "Σ q_j bağıl maliyet vekili",
        "cmp.row.cost_missing": "q_j eksik aday",
        "cmp.row.feasible": "Kısıtlara uygun",
        "cmp.jaccard": "Portföy örtüşmesi (Jaccard)",
        "cmp.jaccard_note": "Jaccard = ortak aday / toplam farklı aday. 1 aynı portföy, 0 hiç ortak aday yok.",
        "cmp.jaccard_one": "Tek portföy seçildi; örtüşme tablosu için en az iki çözüm gerekir.",
        "cmp.shared_all": "Tüm seçili portföylerde ortak aday: {n}",
        "map.title": "{solution} · {nc} yeni park, {nu} iyileştirme",
        "map.create": "Yeni park",
        "map.upgrade": "İyileştirme",
        "map.shared": "Diğer seçili portföylerle ortak",
        "map.district": "İlçe sınırı",
        "map.north": "K",
        "map.none": "Bu portföyde haritalanabilir aday yok.",
        "map.note": "Tüm haritalar aynı kapsamdadır (çalışma alanı ilçeleri, EPSG:5253 TUREF/TM27). Küçük alanlar okunabilirlik için noktayla da işaretlenmiştir.",
        "rob.intro": "Seçim payları {mode} kipinin birleşik koşusundan ({run}) ve {k} duyarlılık senaryosundan okunur; eşik {thr}. Her senaryoda = tüm senaryolarda pay ≥ eşik; koşullu = en az birinde; nadir = hiçbirinde.",
        "rob.classes": "Sağlamlık sınıflarına göre aday payı",
        "rob.col.class": "Sınıf",
        "rob.heat": "{solution} · en yüksek ortalama paya sahip {n} aday × senaryo",
        "rob.col.candidate": "Aday",
        "rob.col.kind": "Tür",
        "rob.col.class_short": "Sınıf",
        "rob.cell_n": "{n} (%{pct})",
        "rob.heat_note": "Hücre: adayın o senaryonun Pareto cephesindeki çözümlerde yer alma payı. Veri yok = aday o senaryonun havuzunda değil.",
        "cls.kararli": "Her senaryoda",
        "cls.kosullu": "Koşullu",
        "cls.nadir": "Nadir",
        "cls.veri_yok": "Veri yok",
        "eq.intro": "Önce = aynı koşunun mevcut durum çözümü ({sq}); sonra = seçilen çözüm. Tahsis dosyaları SHA-256 ile doğrulanır, yeniden hesaplanmaz.",
        "eq.none": "Bu çözüm için tahsis dosyası yok.",
        "eq.title": "{solution}",
        "eq.col.metric": "Ölçü",
        "eq.col.before": "Önce ({sq})",
        "eq.col.after": "Sonra ({solution})",
        "eq.col.diff": "Fark",
        "eq.served": "Hizmet alan kişi",
        "eq.served_share": "Hizmet alan nüfus payı",
        "eq.mean_time": "Ortalama erişim süresi (sn)",
        "eq.rule_share": "5 dk kuralı vekilini karşılayan pay",
        "eq.newly": "Yeni hizmet alan kişi",
        "eq.lost": "Hizmeti kaybeden kişi",
        "eq.net": "Net değişim (kişi)",
        "eq.gini_share": "Gini · hizmet payı",
        "eq.theil_share": "Theil T · hizmet payı",
        "eq.atk_share": "Atkinson ε=0,5 · hizmet payı",
        "eq.gini_time": "Gini · erişim süresi",
        "eq.atk_time": "Atkinson ε=1 · erişim süresi",
        "eq.ci": "Yoğunlaşma endeksi (kırılganlığa göre)",
        "eq.chart_title": "Kırılganlık beşlisine göre fayda payı",
        "eq.chart_pop": "Nüfus payı",
        "eq.chart_new": "Yeni hizmet alanların payı",
        "eq.chart_x": "B1 en az kırılgan · B5 en kırılgan",
        "ph.intro": "Kural: sağlamlık (seçim sıklığı azalan); {n} eşit bütçeli etap; erişim kipi {mode}. Maliyet bağıl vekildir. Kümülatif yeni erişen nüfus, yayımlanmış yaya OD'si üzerinde keşifsel ölçüdür; kapasiteli modelin U amacı değildir.",
        "ph.title": "{solution} · toplam bağıl maliyet {cost}",
        "ph.col.phase": "Etap",
        "ph.col.count": "Aday (yeni / iyileştirme)",
        "ph.col.cost": "Etap maliyeti",
        "ph.col.cum_cost": "Kümülatif maliyet",
        "ph.col.served": "10 dk içinde yeni erişen (kümülatif)",
        "ph.col.note": "Not",
        "ph.overrun": "bütçe aşımı",
        "ph.failed": "{solution}: etaplama kurulamadı · {reason}",
        "app.intro": "Seçili portföylerdeki tüm adaylar ({n}). Seçim sıklığı koşu sözleşmesinden, sağlamlık sınıfı {mode} kipi senaryolarından (eşik {thr}) okunur.",
        "app.col.candidate": "Aday",
        "app.col.kind": "Tür",
        "app.col.district": "İlçe",
        "app.col.mahalle": "Mahalle",
        "app.col.area": "Alan (m²)",
        "app.col.freq": "Seçim sıklığı",
        "app.col.class": "Sağlamlık sınıfı",
        "app.col.portfolios": "Portföy",
    },
    "en": {
        "title": "Decision Dossier",
        "subtitle": "Side-by-side evidence compilation of published Pareto portfolios",
        "footer": "Exploratory compilation of published evidence · the thesis result is the paretiz_core run only",
        "page": "Page {page} / {total}",
        "no_data": "No data",
        "sec.cover": "Cover",
        "sec.comparison": "Executive comparison",
        "sec.maps": "Maps",
        "sec.robustness": "Robustness",
        "sec.equity": "Equity",
        "sec.phasing": "Phasing",
        "sec.appendix": "Candidate appendix",
        "sec.failed": "This section could not be built: {reason}",
        "sec.skipped": "This section was not included.",
        "cover.run": "Run",
        "cover.mode": "Mode",
        "cover.scenario": "Scenario",
        "cover.profile": "Profile",
        "cover.label": "Run label",
        "cover.title_run": "Run title",
        "cover.ready": "Research result ready (research_result_ready)",
        "cover.date": "Compiled on",
        "cover.solutions": "Solutions in this dossier",
        "cover.col.solution": "Solution",
        "cover.col.seed": "Seed",
        "cover.col.create": "New park",
        "cover.col.upgrade": "Upgrade",
        "cover.col.feasible": "Feasible",
        "cover.claims": "Claim boundary",
        "cover.claim.1": "The solutions are a heuristic Pareto approximation: a set of mutually non-dominated options with no single winner.",
        "cover.claim.2": "The system neither selects nor ranks portfolios; this dossier supports comparison and the choice stays with the decision maker.",
        "cover.claim.3": "Cost is a relative proxy (relative_proxy_only), not Turkish lira.",
        "cover.claim.4": "The robustness, equity and phasing sections are exploratory readings of published files.",
        "cover.provenance": "Provenance",
        "cover.sections": "Sections",
        "prov.run": "Run id",
        "prov.contract": "Contract SHA-256",
        "prov.code": "Code revision",
        "prov.manifest": "Manifest SHA-256",
        "prov.policy": "Evaluation policy",
        "prov.input": "Input contract SHA-256",
        "prov.published": "Published",
        "prov.started": "Run started",
        "prov.crs": "Analytic CRS",
        "prov.generated": "Compiled by",
        "prov.generated_value": "engine.ext_dossier · read-only · {ts}",
        "mode.daily": "DAILY",
        "mode.emergency": "DISASTER",
        "yes": "yes",
        "no": "no",
        "kind.create": "New park",
        "kind.upgrade": "Upgrade",
        "cmp.objectives": "Objectives and position on the front",
        "cmp.col.objective": "Objective",
        "cmp.col.unit": "Unit",
        "cmp.col.sense": "Sense",
        "cmp.col.range": "Front range (lowest – highest)",
        "cmp.cell": "{value}\npctl {pct}",
        "cmp.note": "Cell: objective value and below it the percentile position (pctl), i.e. the share of front solutions at or below this value. ↓ objective minimised by the model. Front of {n} solutions.",
        "cmp.counts": "Intervention counts and relative cost",
        "cmp.row.n_create": "New parks (create)",
        "cmp.row.n_upgrade": "Upgrades",
        "cmp.row.n_total": "Total interventions",
        "cmp.row.cost": "Σ q_j relative cost proxy",
        "cmp.row.cost_missing": "Candidates without q_j",
        "cmp.row.feasible": "Feasible",
        "cmp.jaccard": "Portfolio overlap (Jaccard)",
        "cmp.jaccard_note": "Jaccard = shared candidates / distinct candidates. 1 identical portfolios, 0 no shared candidate.",
        "cmp.jaccard_one": "One portfolio selected; the overlap table needs at least two solutions.",
        "cmp.shared_all": "Candidates shared by all selected portfolios: {n}",
        "map.title": "{solution} · {nc} new parks, {nu} upgrades",
        "map.create": "New park",
        "map.upgrade": "Upgrade",
        "map.shared": "Shared with other selected portfolios",
        "map.district": "District boundary",
        "map.north": "N",
        "map.none": "No mappable candidate in this portfolio.",
        "map.note": "All maps share one extent (study-area districts, EPSG:5253 TUREF/TM27). Small sites are also marked with a dot for legibility.",
        "rob.intro": "Selection shares are read from the {mode} assembled run ({run}) and {k} sensitivity scenarios; threshold {thr}. Every scenario = share ≥ threshold in all scenarios; conditional = in at least one; rare = in none.",
        "rob.classes": "Share of candidates by robustness class",
        "rob.col.class": "Class",
        "rob.heat": "{solution} · {n} candidates with the highest mean share × scenario",
        "rob.col.candidate": "Candidate",
        "rob.col.kind": "Type",
        "rob.col.class_short": "Class",
        "rob.cell_n": "{n} ({pct}%)",
        "rob.heat_note": "Cell: share of that scenario's Pareto-front solutions that include the candidate. No data = the candidate is not in that scenario's pool.",
        "cls.kararli": "Every scenario",
        "cls.kosullu": "Conditional",
        "cls.nadir": "Rare",
        "cls.veri_yok": "No data",
        "eq.intro": "Before = the status-quo solution of the same run ({sq}); after = the selected solution. Allocation files are SHA-256 verified and never recomputed.",
        "eq.none": "No allocation file for this solution.",
        "eq.title": "{solution}",
        "eq.col.metric": "Measure",
        "eq.col.before": "Before ({sq})",
        "eq.col.after": "After ({solution})",
        "eq.col.diff": "Change",
        "eq.served": "Persons served",
        "eq.served_share": "Share of population served",
        "eq.mean_time": "Mean access time (s)",
        "eq.rule_share": "Share meeting the 5-min rule proxy",
        "eq.newly": "Newly served persons",
        "eq.lost": "Persons losing service",
        "eq.net": "Net change (persons)",
        "eq.gini_share": "Gini · served share",
        "eq.theil_share": "Theil T · served share",
        "eq.atk_share": "Atkinson ε=0.5 · served share",
        "eq.gini_time": "Gini · access time",
        "eq.atk_time": "Atkinson ε=1 · access time",
        "eq.ci": "Concentration index (by vulnerability)",
        "eq.chart_title": "Benefit share by vulnerability quintile",
        "eq.chart_pop": "Population share",
        "eq.chart_new": "Share of newly served",
        "eq.chart_x": "Q1 least vulnerable · Q5 most vulnerable",
        "ph.intro": "Rule: robustness (selection frequency, descending); {n} equal-budget phases; access mode {mode}. Cost is a relative proxy. Cumulative newly served population is an exploratory measure on the published walking OD, not the capacitated model's U objective.",
        "ph.title": "{solution} · total relative cost {cost}",
        "ph.col.phase": "Phase",
        "ph.col.count": "Candidates (new / upgrade)",
        "ph.col.cost": "Phase cost",
        "ph.col.cum_cost": "Cumulative cost",
        "ph.col.served": "Newly within 10 min (cumulative)",
        "ph.col.note": "Note",
        "ph.overrun": "budget overrun",
        "ph.failed": "{solution}: phasing could not be built · {reason}",
        "app.intro": "All candidates in the selected portfolios ({n}). Selection frequency comes from the run contract; the robustness class from the {mode} scenarios (threshold {thr}).",
        "app.col.candidate": "Candidate",
        "app.col.kind": "Type",
        "app.col.district": "District",
        "app.col.mahalle": "Neighbourhood",
        "app.col.area": "Area (m²)",
        "app.col.freq": "Selection frequency",
        "app.col.class": "Robustness class",
        "app.col.portfolios": "Portfolio",
    },
}


def T(lang: str, key: str, **params: Any) -> str:
    table = STRINGS.get(lang) or STRINGS["tr"]
    text = table.get(key) or STRINGS["tr"].get(key) or key
    try:
        return text.format(**params) if params else text
    except (KeyError, IndexError, ValueError):
        return text


def normalize_lang(lang: Any) -> str:
    value = str(lang or "tr").strip().lower()
    if value not in LANGS:
        raise DossierInvalid("lang: tr | en")
    return value


def _f(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def fmt(value: Any, digits: int = 2, lang: str = "tr") -> str:
    """Locale number (TR 1.234,5 · EN 1,234.5); missing → Veri yok / No data."""
    number = _f(value)
    if number is None:
        return T(lang, "no_data")
    text = f"{number:,.{digits}f}"
    if lang != "en":
        text = text.replace(",", "§").replace(".", ",").replace("§", ".")
    decimal = "." if lang == "en" else ","
    if decimal in text:
        text = text.rstrip("0").rstrip(decimal)
    return "0" if text in ("-0", "") else text


def pct_num(value: Any) -> str | None:
    number = _f(value)
    return None if number is None else str(int(round(100 * number)))


def pct(value: Any, lang: str = "tr") -> str:
    p = pct_num(value)
    if p is None:
        return T(lang, "no_data")
    return f"{p}%" if lang == "en" else f"%{p}"


def kind_label(kind: Any, lang: str) -> str:
    if kind in ("create", "upgrade"):
        return T(lang, f"kind.{kind}")
    return str(kind) if kind else T(lang, "no_data")


SCEN_SHORT = {"base": ("Temel", "Base"), "tau_420": ("τ 420 sn", "τ 420 s"), "tau_900": ("τ 900 sn", "τ 900 s"),
              "budget_05": ("Bütçe %5", "Budget 5%"), "budget_20": ("Bütçe %20", "Budget 20%"), "cacq_2": ("Edinim ×2", "Acq. ×2"),
              "pool_conditional": ("Koşullu havuz", "Cond. pool"), "pool_noflags": ("İşaretsiz havuz", "Unflagged pool"),
              "beta_0": ("β=0", "β=0"), "beta_2": ("β=2", "β=2")}


def district_name(key: Any) -> str | None:
    from engine.placenames import district_name as _district_name

    return _district_name(key)


def _scen_short(scen: dict[str, Any], lang: str) -> str:
    pair = SCEN_SHORT.get(str(scen.get("key")))
    if pair:
        return pair[1] if lang == "en" else pair[0]
    return str(scen.get("label_en" if lang == "en" else "label_tr") or scen.get("key"))


def jaccard(a: set[str], b: set[str]) -> float | None:
    union = a | b
    return (len(a & b) / len(union)) if union else None


def parse_request(run_id: Any, solutions: Any, sections: Any = None) -> tuple[str, list[str], list[str]]:
    """Validate ``run_id`` + ``solutions`` (comma list; ``RUN:SID`` tokens must name the same run) + ``sections``."""
    rid = str(run_id or "").strip()
    if not rid:
        raise DossierInvalid("run_id gerekli.")
    raw = [tok.strip() for tok in str(solutions or "").split(",") if tok.strip()]
    sids: list[str] = []
    for tok in raw:
        sep = ":" if ":" in tok else None
        if sep:
            run_part, sid = tok.rsplit(sep, 1)
            run_part, sid = run_part.strip(), sid.strip()
            if run_part and run_part != rid:
                raise DossierInvalid("Karar dosyası tek bir koşunun portföylerini birleştirir; farklı koşulardan çözüm karıştırılamaz.")
            tok = sid
        if tok and tok not in sids:
            sids.append(tok)
    if not sids:
        raise DossierInvalid("En az bir çözüm kimliği gerekli (solutions=S0001,S0002).")
    if len(sids) > MAX_SOLUTIONS:
        raise DossierInvalid(f"En çok {MAX_SOLUTIONS} çözüm seçilebilir; gelen {len(sids)}.")
    if sections is None or str(sections).strip() == "":
        secs = list(SECTIONS)
    else:
        asked = [s.strip().lower() for s in str(sections).split(",") if s.strip()]
        unknown = [s for s in asked if s not in SECTIONS]
        if unknown:
            raise DossierInvalid(f"Bilinmeyen bölüm: {', '.join(unknown)}. Beklenen: {', '.join(SECTIONS)}")
        secs = [s for s in SECTIONS if s == "cover" or s in asked]
    return rid, sids, secs


def _mode_of(run: Any) -> str:
    try:
        from engine.ext_phasing import infer_mode_from_run

        return infer_mode_from_run(run.run_id, run.contract)
    except Exception:  # noqa: BLE001
        return "emergency" if "afet" in run.run_id.lower() else "daily"


def _robust_mode(mode: str) -> str:
    return "afet" if mode == "emergency" else "gundelik"


# --------------------------------------------------------------------------- request context
class _Ctx:
    """Per-request lazily computed shared inputs (portfolios, robustness matrix, pool)."""

    def __init__(self, engine: "DossierEngine", run: Any, sids: list[str], lang: str):
        self.engine, self.run, self.sids, self.lang = engine, run, sids, lang
        self.mode = _mode_of(run)
        self._memo: dict[str, Any] = {}

    def memo(self, key: str, fn: Callable[[], Any]) -> Any:
        if key in self._memo:
            value = self._memo[key]
            if isinstance(value, Exception):
                raise value
            return value
        try:
            value = fn()
        except Exception as exc:  # noqa: BLE001 - remembered so each dependent section reports the same reason
            self._memo[key] = exc
            raise
        self._memo[key] = value
        return value

    def solution(self, sid: str) -> dict[str, Any]:
        for sol in self.run.contract["pareto_front"]["solutions"]:
            if sol["solution_id"] == sid:
                return sol
        raise DossierNotFound(sid)

    def ids(self, sid: str) -> list[str]:
        return [i["candidate_id"] for i in self.solution(sid).get("selected_interventions") or []]

    def candidate_rows(self, sid: str) -> list[dict[str, Any]]:
        def build() -> list[dict[str, Any]]:
            explorer = self.engine.explorer()
            sol = self.solution(sid)
            instruments = {i["candidate_id"]: i.get("implementation_instrument") for i in sol.get("selected_interventions") or []}
            return explorer.candidate_rows(self.run, self.ids(sid), instruments)
        return self.memo(f"rows:{sid}", build)

    def robust_matrix(self) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            data = self.engine.robust().matrix(mode=_robust_mode(self.mode), threshold=ROBUST_THRESHOLD)
            data["by_id"] = {r["candidate_id"]: r for r in data["candidates"]}
            return data
        return self.memo("robust", build)

    def pool_mahalle(self) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            pool = self.engine.sites().pool()
            if "mahalle" not in pool.columns:
                return {}
            return {str(k): v for k, v in pool["mahalle"].items() if isinstance(v, str) and v}
        return self.memo("mahalle", build)


# --------------------------------------------------------------------------- engine
class DossierEngine:
    """Builds dossier blocks once per request key and renders them to PDF or HTML."""

    def __init__(self, store: Any, thesis_root: Path, platform_root: Path, *,
                 explorer: Callable[[], Any], robust: Callable[[], Any], equity: Callable[[], Any],
                 phasing: Callable[[], Any], sites: Callable[[], Any]):
        self.store = store
        self.thesis_root = Path(thesis_root)
        self.platform_root = Path(platform_root)
        self.explorer, self.robust, self.equity, self.phasing, self.sites = explorer, robust, equity, phasing, sites
        self._cache: OrderedDict[tuple, tuple[bytes, dict[str, Any]]] = OrderedDict()
        self._lock = threading.RLock()
        self._districts: Any = None
        self.last_timings: dict[str, float] = {}

    # ------------------------------------------------------------ helpers
    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def run(self, run_id: str) -> Any:
        from engine.final_runs import ContractInvalid, FinalRunNotFound

        try:
            return self.store.get(run_id)
        except FinalRunNotFound as exc:
            raise DossierNotFound(f"Yayımlanmış böyle bir koşu yok: {run_id}") from exc
        except ContractInvalid as exc:
            raise DossierUnavailable(f"Koşu sözleşmesi geçersiz: {exc}") from exc
        except OSError as exc:
            raise DossierUnavailable(f"Koşu deposu okunamadı: {exc}") from exc

    def resolve(self, run_id: str, sids: list[str]) -> Any:
        run = self.run(run_id)
        known = {s["solution_id"] for s in run.contract["pareto_front"]["solutions"]}
        missing = [s for s in sids if s not in known]
        if missing:
            raise DossierNotFound(f"Koşuda böyle bir çözüm yok: {', '.join(missing)}")
        return run

    def districts(self) -> Any:
        """Study-area district boundaries (mahalle polygons dissolved by ilce_key) in EPSG:5253."""
        if self._districts is not None:
            return self._districts
        with self._lock:
            if self._districts is None:
                import geopandas as gpd

                path = self.sites()._p01("a01_fur_mahalle.parquet")
                m = gpd.read_parquet(path, columns=["ilce_key", "geometry"]).to_crs(epsg=5253)
                m["geometry"] = m.geometry.buffer(0)
                d = m.dissolve(by="ilce_key").reset_index()
                # close slivers between mahalle polygons so only district outlines remain
                d["geometry"] = d.geometry.buffer(60).buffer(-60).simplify(25, preserve_topology=True)
                self._districts = d
        return self._districts

    # ------------------------------------------------------------ preview
    def preview(self, run_id: str, sids: list[str], sections: list[str], lang: str) -> dict[str, Any]:
        run = self.resolve(run_id, sids)
        ctx = _Ctx(self, run, sids, lang)
        sols = []
        for sid in sids:
            sol = ctx.solution(sid)
            kinds = [i.get("kind") for i in sol.get("selected_interventions") or []]
            sols.append({"solution_id": sid, "n_create": kinds.count("create"), "n_upgrade": kinds.count("upgrade"),
                         "n_total": len(kinds), "feasible": bool(sol.get("feasible"))})
        out: dict[str, Any] = {}
        for name in SECTIONS:
            item: dict[str, Any] = {"included": name in sections, "label": T(lang, f"sec.{name}")}
            try:
                item.update(self._preview_section(name, ctx))
            except Exception as exc:  # noqa: BLE001
                item.update({"status": "unavailable", "detail": str(exc) or type(exc).__name__})
            out[name] = item
        union = sorted({c for sid in sids for c in ctx.ids(sid)})
        return {"run_id": run.run_id, "run_title": run.contract.get("title"), "mode": ctx.mode,
                "contract_sha256": run.entry.get("contract_sha256"), "solutions": sols, "n_candidates": len(union),
                "sections": out, "lang": lang}

    def _preview_section(self, name: str, ctx: _Ctx) -> dict[str, Any]:
        lang = ctx.lang
        if name in ("cover", "comparison"):
            return {"status": "ready", "detail": ""}
        if name == "maps":
            explorer = self.explorer()
            ok = explorer._tf_path("tf_candidates.parquet").is_file()
            self.sites()._p01("a01_fur_mahalle.parquet")
            return {"status": "ready" if ok else "unavailable", "detail": "" if ok else "tf_candidates.parquet"}
        if name == "robustness" or name == "appendix":
            rid = self.robust()._find_assembled_run_id(_robust_mode(ctx.mode))
            if name == "appendix":
                n = len({c for sid in ctx.sids for c in ctx.ids(sid)})
                return {"status": "ready" if n else "partial", "detail": f"{n}",
                        "robust_run_id": rid}
            return {"status": "ready" if rid else "unavailable", "detail": rid or T(lang, "no_data")}
        if name == "equity":
            eq = self.equity()
            per = {}
            for sid in ctx.sids:
                per[sid] = eq.allocation_path(ctx.run, ctx.solution(sid)) is not None
            n_ok = sum(per.values())
            status = "ready" if n_ok == len(per) else ("partial" if n_ok else "unavailable")
            return {"status": status, "detail": f"{n_ok}/{len(per)}", "per_solution": per}
        if name == "phasing":
            per = {sid: len(ctx.ids(sid)) > 0 for sid in ctx.sids}
            n_ok = sum(per.values())
            status = "ready" if n_ok == len(per) else ("partial" if n_ok else "unavailable")
            return {"status": status, "detail": f"{n_ok}/{len(per)}", "per_solution": per}
        return {"status": "ready", "detail": ""}

    # ------------------------------------------------------------ build
    def build(self, run_id: str, sids: list[str], sections: list[str], lang: str, fmt_: str) -> tuple[bytes, dict[str, Any]]:
        run = self.resolve(run_id, sids)
        key = (run.run_id, run.entry.get("contract_sha256"), tuple(sids), tuple(sections), lang, fmt_)
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return hit[0], {**hit[1], "cached": True}
        t0 = time.perf_counter()
        ctx = _Ctx(self, run, sids, lang)
        doc = self.blocks(ctx, sections)
        t1 = time.perf_counter()
        if fmt_ == "pdf":
            body = render_pdf(doc, lang)
        elif fmt_ == "docx":
            body = render_docx(doc, lang)
        else:
            body = render_html(doc, lang).encode("utf-8")
        t2 = time.perf_counter()
        meta = {"collect_s": round(t1 - t0, 2), "render_s": round(t2 - t1, 2), "total_s": round(t2 - t0, 2),
                "failed_sections": doc["failed"], "cached": False}
        self.last_timings = meta
        if doc["failed"]:  # a transient section failure must not be served from cache later
            return body, meta
        with self._lock:
            self._cache[key] = (body, meta)
            while len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
        return body, meta

    def _prewarm(self, ctx: _Ctx, sections: list[str]) -> None:
        """Load the slow shared inputs (walking network, robustness matrix, districts) side by side.

        Errors are swallowed here: each section calls the same loader again and reports its own reason.
        """
        jobs: list[Callable[[], Any]] = []
        if "phasing" in sections or "appendix" in sections:
            jobs.append(lambda: (self.sites().pool(), self.sites().network()))
        if "robustness" in sections or "appendix" in sections:
            jobs.append(ctx.robust_matrix)
        if "maps" in sections:
            jobs.append(lambda: (self.districts(), self.explorer()._candidates()))
        if len(jobs) < 2:
            return

        def safe(fn: Callable[[], Any]) -> None:
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass
        threads = [threading.Thread(target=safe, args=(fn,), daemon=True) for fn in jobs]
        for th in threads:
            th.start()
        for th in threads:
            th.join(timeout=60)

    def blocks(self, ctx: _Ctx, sections: list[str]) -> dict[str, Any]:
        lang = ctx.lang
        out: list[dict[str, Any]] = []
        failed: list[dict[str, str]] = []
        self._prewarm(ctx, sections)
        for name in SECTIONS:
            if name not in sections:
                continue
            heading = {"t": "title" if name == "cover" else "h", "text": T(lang, "title") if name == "cover" else T(lang, f"sec.{name}"),
                       "section": name}
            try:
                body = getattr(self, f"_build_{name}")(ctx)
            except Exception as exc:  # noqa: BLE001 - one section must not take the dossier down
                reason = (str(exc) or type(exc).__name__).strip()
                failed.append({"section": name, "reason": reason})
                body = [{"t": "error", "text": T(lang, "sec.failed", reason=reason)}]
            out.append({"section": name, "heading": heading, "blocks": body})
        return {"sections": out, "failed": failed, "run_id": ctx.run.run_id, "lang": lang,
                "solutions": list(ctx.sids)}

    # ------------------------------------------------------------ sections
    def _build_cover(self, ctx: _Ctx) -> list[dict[str, Any]]:
        lang, run = ctx.lang, ctx.run
        c = run.contract
        prov = c.get("provenance") or {}
        na = T(lang, "no_data")
        mode = T(lang, f"mode.{ctx.mode}")
        scenario = prov.get("scenario") or (c.get("labels") or {}).get("scenario") or na
        profile = prov.get("profile") or (c.get("labels") or {}).get("profile") or na
        ready = bool(c.get("research_result_ready"))
        now = datetime.now(timezone.utc)
        blocks: list[dict[str, Any]] = [
            {"t": "sub", "text": T(lang, "subtitle")},
            {"t": "band", "text": f"{mode} · {scenario} · {profile}"},
            {"t": "kv", "rows": [
                [T(lang, "cover.run"), run.run_id],
                [T(lang, "cover.title_run"), c.get("title") or na],
                [T(lang, "cover.mode"), mode],
                [T(lang, "cover.scenario"), str(scenario)],
                [T(lang, "cover.profile"), str(profile)],
                [T(lang, "cover.ready"), T(lang, "yes" if ready else "no")],
                [T(lang, "cover.date"), now.strftime("%Y-%m-%d %H:%M UTC")],
            ], "widths": [62, 120]},
            {"t": "h2", "text": T(lang, "cover.solutions")},
        ]
        rows = []
        for sid in ctx.sids:
            sol = ctx.solution(sid)
            kinds = [i.get("kind") for i in sol.get("selected_interventions") or []]
            rows.append([sid, str(sol.get("seed")) if sol.get("seed") is not None else na, str(kinds.count("create")),
                         str(kinds.count("upgrade")), T(lang, "yes" if sol.get("feasible") else "no")])
        blocks.append({"t": "table", "head": [T(lang, "cover.col.solution"), T(lang, "cover.col.seed"), T(lang, "cover.col.create"),
                                              T(lang, "cover.col.upgrade"), T(lang, "cover.col.feasible")],
                       "rows": rows, "widths": [40, 30, 37, 37, 38], "num_from": 1})
        blocks.append({"t": "box", "title": T(lang, "cover.claims"),
                       "lines": [T(lang, f"cover.claim.{i}") for i in range(1, 5)]})
        raw_manifest: dict[str, Any] = {}
        try:
            if c.get("native_schema"):
                raw_manifest = (self.explorer()._raw(run).get("manifest") or {})
        except Exception:  # noqa: BLE001
            raw_manifest = {}
        code = None
        rev = raw_manifest.get("code_revision")
        if isinstance(rev, dict) and rev.get("head"):
            dirty = rev.get("dirty_paretiz_core") or rev.get("dirty_repo")
            code = f"{rev['head']}{' +dirty' if dirty else ''} · manifest"
        elif isinstance(rev, str) and rev:
            code = f"{rev} · manifest"
        code = code or prov.get("code_revision")
        blocks.append({"t": "h2", "text": T(lang, "cover.provenance")})
        blocks.append({"t": "kv", "mono": True, "rows": [
            [T(lang, "prov.run"), run.run_id],
            [T(lang, "prov.contract"), run.entry.get("contract_sha256") or na],
            [T(lang, "prov.code"), code or na],
            [T(lang, "prov.manifest"), raw_manifest.get("manifest_sha256") or prov.get("manifest_sha256") or na],
            [T(lang, "prov.policy"), prov.get("evaluation_policy") or na],
            [T(lang, "prov.input"), prov.get("input_contract_sha256") or na],
            [T(lang, "prov.started"), prov.get("started_at") or na],
            [T(lang, "prov.published"), run.entry.get("published_at") or na],
            [T(lang, "prov.crs"), prov.get("crs") or "EPSG:5253"],
            [T(lang, "prov.generated"), T(lang, "prov.generated_value", ts=now.isoformat(timespec="seconds"))],
        ], "widths": [52, 130]})
        return blocks

    def _build_comparison(self, ctx: _Ctx) -> list[dict[str, Any]]:
        lang, run = ctx.lang, ctx.run
        explorer = self.explorer()
        meta = explorer.objective_meta(run)
        direction = {o["key"]: o.get("direction") or o.get("sense") for o in run.contract["objectives"]}
        from engine import i18n as _i18n

        positions = {sid: {p["key"]: p for p in explorer.front_position(run, ctx.solution(sid)["objective_values"])} for sid in ctx.sids}
        n_front = len(run.contract["pareto_front"]["solutions"])
        n = len(ctx.sids)
        sol_w = min(34.0, (182 - 48 - 24 - 12 - 34) / n)
        widths = [48, 24, 12] + [sol_w] * n + [182 - 48 - 24 - 12 - sol_w * n]
        head = [T(lang, "cmp.col.objective"), T(lang, "cmp.col.unit"), T(lang, "cmp.col.sense")] + list(ctx.sids) + [T(lang, "cmp.col.range")]
        rows = []
        for m in meta:
            key = m["key"]
            label = _i18n.t(lang, m["label_key"]) if m.get("label_key") else m["label"]
            unit = _i18n.t(lang, m["unit_key"]) if m.get("unit_key") else m["unit"]
            sense = {"minimize": "↓", "min": "↓", "maximize": "↑", "max": "↑"}.get(str(direction.get(key) or "").lower(), "↓")
            cells = []
            for sid in ctx.sids:
                p = positions[sid].get(key) or {}
                value = fmt(p.get("value"), 2, lang)
                share = pct_num(p.get("share_at_or_below"))
                cells.append(value if share is None else T(lang, "cmp.cell", value=value, pct=share))
            any_p = next(iter(positions.values())).get(key) or {}
            rng = f"{fmt(any_p.get('front_min'), 2, lang)} – {fmt(any_p.get('front_max'), 2, lang)}"
            name = label if label[:1] == str(m["symbol"])[:1] else f"{m['symbol']} · {label}"
            rows.append([name, unit, sense] + cells + [rng])
        blocks: list[dict[str, Any]] = [
            {"t": "h2", "text": T(lang, "cmp.objectives")},
            {"t": "table", "head": head, "rows": rows, "widths": widths, "num_from": 3},
            {"t": "small", "text": T(lang, "cmp.note", n=fmt(n_front, 0, lang))},
            {"t": "h2", "text": T(lang, "cmp.counts")},
        ]
        crow: dict[str, list[str]] = {k: [] for k in ("n_create", "n_upgrade", "n_total", "cost", "cost_missing", "feasible")}
        for sid in ctx.sids:
            sol = ctx.solution(sid)
            kinds = [i.get("kind") for i in sol.get("selected_interventions") or []]
            crow["n_create"].append(str(kinds.count("create")))
            crow["n_upgrade"].append(str(kinds.count("upgrade")))
            crow["n_total"].append(str(len(kinds)))
            try:
                costs = [_f(r.get("cost_proxy")) for r in ctx.candidate_rows(sid)]
                known = [v for v in costs if v is not None]
                crow["cost"].append(fmt(sum(known), 0, lang) if known else T(lang, "no_data"))
                crow["cost_missing"].append(str(len(costs) - len(known)))
            except Exception:  # noqa: BLE001
                crow["cost"].append(T(lang, "no_data"))
                crow["cost_missing"].append(T(lang, "no_data"))
            crow["feasible"].append(T(lang, "yes" if sol.get("feasible") else "no"))
        cw = min(40.0, (182 - 70) / n)
        blocks.append({"t": "table", "head": [""] + list(ctx.sids),
                       "rows": [[T(lang, f"cmp.row.{k}")] + v for k, v in crow.items()],
                       "widths": [70] + [cw] * n, "num_from": 1})
        blocks.append({"t": "h2", "text": T(lang, "cmp.jaccard")})
        sets = {sid: set(ctx.ids(sid)) for sid in ctx.sids}
        if n < 2:
            blocks.append({"t": "p", "text": T(lang, "cmp.jaccard_one")})
        else:
            jw = min(34.0, (182 - 40) / n)
            jrows = [[a] + [fmt(jaccard(sets[a], sets[b]), 2, lang) for b in ctx.sids] for a in ctx.sids]
            blocks.append({"t": "table", "head": [""] + list(ctx.sids), "rows": jrows, "widths": [40] + [jw] * n, "num_from": 1})
            shared = set.intersection(*sets.values())
            blocks.append({"t": "small", "text": T(lang, "cmp.jaccard_note") + " " + T(lang, "cmp.shared_all", n=len(shared))})
        return blocks

    def _build_maps(self, ctx: _Ctx) -> list[dict[str, Any]]:
        lang = ctx.lang
        explorer = self.explorer()
        frame = explorer._candidates()
        if frame is None:
            raise RuntimeError("tf_candidates.parquet okunamadı")
        districts = self.districts()
        sets = {sid: set(ctx.ids(sid)) for sid in ctx.sids}
        blocks: list[dict[str, Any]] = [{"t": "small", "text": T(lang, "map.note")}]
        for i, sid in enumerate(ctx.sids):
            others = set().union(*(sets[o] for o in ctx.sids if o != sid)) if len(ctx.sids) > 1 else set()
            kinds = [it.get("kind") for it in ctx.solution(sid).get("selected_interventions") or []]
            png = _portfolio_map_png(frame, districts, ctx.ids(sid), others, lang)
            title = T(lang, "map.title", solution=sid, nc=kinds.count("create"), nu=kinds.count("upgrade"))
            if png is None:
                blocks += [{"t": "h2", "text": title}, {"t": "p", "text": T(lang, "map.none")}]
            else:
                blocks.append({"t": "figure", "title": title, "png": png, "w": 182, "h": 112, "alt": title})
        return blocks

    def _build_robustness(self, ctx: _Ctx) -> list[dict[str, Any]]:
        lang = ctx.lang
        m = ctx.robust_matrix()
        scen = m["scenarios"]
        by_id = m["by_id"]
        blocks: list[dict[str, Any]] = [{"t": "p", "text": T(lang, "rob.intro", mode=T(lang, f"mode.{ctx.mode}"), run=m.get("assembled_run_id"),
                                                             k=max(0, len(scen) - 1), thr=fmt(ROBUST_THRESHOLD, 2, lang))},
                                        {"t": "h2", "text": T(lang, "rob.classes")}]
        classes = ("kararli", "kosullu", "nadir", "veri_yok")
        rows = []
        n = len(ctx.sids)
        for cls in classes:
            row = [T(lang, f"cls.{cls}")]
            for sid in ctx.sids:
                ids = ctx.ids(sid)
                cnt = sum(1 for c in ids if (by_id.get(c) or {}).get("class", "veri_yok") == cls)
                share = pct_num(cnt / len(ids)) if ids else None
                row.append(T(lang, "rob.cell_n", n=cnt, pct=share) if share is not None else T(lang, "no_data"))
            rows.append(row)
        cw = min(40.0, (182 - 60) / n)
        blocks.append({"t": "table", "head": [T(lang, "rob.col.class")] + list(ctx.sids), "rows": rows, "widths": [60] + [cw] * n, "num_from": 1})
        k = len(scen)
        sw = (182 - 19 - 17 - 20) / max(1, k)
        for sid in ctx.sids:
            ids = ctx.ids(sid)
            cand = [by_id.get(c) or {"candidate_id": c, "class": "veri_yok", "shares": {}, "mean_share": None,
                                     "kind": None} for c in ids]
            cand.sort(key=lambda r: (-(r.get("mean_share") if r.get("mean_share") is not None else -1.0), r["candidate_id"]))
            top = cand[:HEAT_TOP]
            head = [T(lang, "rob.col.candidate"), T(lang, "rob.col.kind"), T(lang, "rob.col.class_short")] + \
                   [_scen_short(s, lang) for s in scen]
            hrows, bg = [], {}
            for ri, r in enumerate(top, start=1):
                cells = [r["candidate_id"], kind_label(r.get("kind"), lang), T(lang, f"cls.{r.get('class') or 'veri_yok'}")]
                for ci, s in enumerate(scen):
                    v = _f((r.get("shares") or {}).get(s["key"]))
                    cells.append(fmt(v, 2, lang))
                    bg[(ri, 3 + ci)] = _heat(v)
                hrows.append(cells)
            title = T(lang, "rob.heat", solution=sid, n=len(top))
            if not hrows:
                blocks += [{"t": "h2", "text": title}, {"t": "p", "text": T(lang, "no_data")}]
                continue
            blocks.append({"t": "table", "title": title, "head": head, "rows": hrows, "widths": [19, 17, 20] + [sw] * k,
                           "num_from": 3, "bg": bg, "keep": True})
        legend = " · ".join(f"{_scen_short(s, lang)} = {s.get('label_en' if lang == 'en' else 'label_tr') or s['key']}" for s in scen)
        blocks.append({"t": "small", "text": T(lang, "rob.heat_note") + " " + legend})
        return blocks

    def _build_equity(self, ctx: _Ctx) -> list[dict[str, Any]]:
        from engine.ext_equity import STATUS_QUO_ID

        lang = ctx.lang
        eq = self.equity()
        blocks: list[dict[str, Any]] = [{"t": "p", "text": T(lang, "eq.intro", sq=STATUS_QUO_ID)}]
        for sid in ctx.sids:
            title = T(lang, "eq.title", solution=sid)
            if eq.allocation_path(ctx.run, ctx.solution(sid)) is None:
                blocks += [{"t": "h2", "text": title}, {"t": "note", "text": T(lang, "eq.none")}]
                continue
            try:
                s = eq.summary(ctx.run.run_id, sid)
            except Exception as exc:  # noqa: BLE001 - per portfolio
                blocks += [{"t": "h2", "text": title}, {"t": "error", "text": T(lang, "sec.failed", reason=str(exc) or type(exc).__name__)}]
                continue
            tb, ta = s["totals"]["before"], s["totals"]["after"]
            db, da = s["distribution"]["before"], s["distribution"]["after"]

            def diff(a: Any, b: Any) -> float | None:
                a, b = _f(a), _f(b)
                return None if a is None or b is None else b - a

            def pp(a: Any, b: Any) -> str:
                d = diff(a, b)
                if d is None:
                    return T(lang, "no_data")
                return f"{'+' if d >= 0 else ''}{fmt(100 * d, 2, lang)} {'pp' if lang == 'en' else 'yp'}"

            def sgn(v: Any, digits: int = 0) -> str:
                v = _f(v)
                return T(lang, "no_data") if v is None else (("+" if v >= 0 else "") + fmt(v, digits, lang))

            rows = [
                [T(lang, "eq.served"), fmt(tb["served"], 0, lang), fmt(ta["served"], 0, lang), sgn(diff(tb["served"], ta["served"]))],
                [T(lang, "eq.served_share"), pct(tb["served_share"], lang), pct(ta["served_share"], lang), pp(tb["served_share"], ta["served_share"])],
                [T(lang, "eq.mean_time"), fmt(tb["mean_time_s"], 1, lang), fmt(ta["mean_time_s"], 1, lang), sgn(diff(tb["mean_time_s"], ta["mean_time_s"]), 1)],
                [T(lang, "eq.rule_share"), pct(tb["rule_share"], lang), pct(ta["rule_share"], lang), pp(tb["rule_share"], ta["rule_share"])],
                [T(lang, "eq.gini_share"), fmt(db["served_share"].get("gini"), 3, lang), fmt(da["served_share"].get("gini"), 3, lang),
                 sgn(diff(db["served_share"].get("gini"), da["served_share"].get("gini")), 3)],
                [T(lang, "eq.theil_share"), fmt(db["served_share"].get("theil_t"), 3, lang), fmt(da["served_share"].get("theil_t"), 3, lang),
                 sgn(diff(db["served_share"].get("theil_t"), da["served_share"].get("theil_t")), 3)],
                [T(lang, "eq.atk_share"), fmt((db["served_share"].get("atkinson") or {}).get("0.5"), 3, lang),
                 fmt((da["served_share"].get("atkinson") or {}).get("0.5"), 3, lang),
                 sgn(diff((db["served_share"].get("atkinson") or {}).get("0.5"), (da["served_share"].get("atkinson") or {}).get("0.5")), 3)],
                [T(lang, "eq.gini_time"), fmt(db["access_time"].get("gini"), 3, lang), fmt(da["access_time"].get("gini"), 3, lang),
                 sgn(diff(db["access_time"].get("gini"), da["access_time"].get("gini")), 3)],
                [T(lang, "eq.atk_time"), fmt((db["access_time"].get("atkinson") or {}).get("1"), 3, lang),
                 fmt((da["access_time"].get("atkinson") or {}).get("1"), 3, lang),
                 sgn(diff((db["access_time"].get("atkinson") or {}).get("1"), (da["access_time"].get("atkinson") or {}).get("1")), 3)],
            ]
            tot = s["totals"]
            rows2 = [
                [T(lang, "eq.newly"), fmt(tot.get("newly_served"), 0, lang)],
                [T(lang, "eq.lost"), fmt(tot.get("lost_served"), 0, lang)],
                [T(lang, "eq.net"), sgn(tot.get("net_served"))],
                [T(lang, "eq.ci"), fmt(s.get("concentration_index"), 3, lang)],
            ]
            png = _quintile_png(s.get("quintiles") or [], lang)
            blocks.append({"t": "equity", "title": title,
                           "table": {"head": [T(lang, "eq.col.metric"), T(lang, "eq.col.before", sq=STATUS_QUO_ID),
                                              T(lang, "eq.col.after", solution=sid), T(lang, "eq.col.diff")],
                                     "rows": rows, "widths": [62, 40, 40, 40], "num_from": 1},
                           "side": {"rows": rows2, "widths": [62, 30]},
                           "png": png, "w": 88, "h": 52, "alt": T(lang, "eq.chart_title")})
        return blocks

    def _build_phasing(self, ctx: _Ctx) -> list[dict[str, Any]]:
        lang = ctx.lang
        engine = self.phasing()
        blocks: list[dict[str, Any]] = [{"t": "p", "text": T(lang, "ph.intro", n=PHASING_PHASES, mode=T(lang, f"mode.{ctx.mode}"))}]
        for sid in ctx.sids:
            try:
                plan = engine.plan(run_id=ctx.run.run_id, solution_id=sid, rule=PHASING_RULE, n_phases=PHASING_PHASES,
                                   include_geojson=False)
            except Exception as exc:  # noqa: BLE001 - e.g. empty portfolio
                blocks.append({"t": "note", "text": T(lang, "ph.failed", solution=sid, reason=str(exc) or type(exc).__name__)})
                continue
            rows = []
            for ph in plan["phases"]:
                by_thr = {t_["threshold_s"]: t_ for t_ in ph.get("cumulative_totals") or []}
                served = (by_thr.get(PHASING_THRESHOLD_S) or {}).get("pop_new")
                label = ph.get("label_en" if lang == "en" else "label_tr") or str(ph.get("phase"))
                rows.append([label, f"{ph.get('n_candidates', 0)} ({ph.get('n_create', 0)} / {ph.get('n_upgrade', 0)})",
                             fmt(ph.get("phase_cost"), 0, lang), fmt(ph.get("cumulative_cost"), 0, lang), fmt(served, 0, lang),
                             T(lang, "ph.overrun") if ph.get("overrun") else ""])
            blocks.append({"t": "table", "title": T(lang, "ph.title", solution=sid, cost=fmt(plan.get("total_cost_proxy"), 0, lang)),
                           "head": [T(lang, "ph.col.phase"), T(lang, "ph.col.count"), T(lang, "ph.col.cost"), T(lang, "ph.col.cum_cost"),
                                    T(lang, "ph.col.served"), T(lang, "ph.col.note")],
                           "rows": rows, "widths": [22, 36, 28, 30, 40, 26], "num_from": 1, "keep": True})
        return blocks

    def _build_appendix(self, ctx: _Ctx) -> list[dict[str, Any]]:
        lang = ctx.lang
        member: dict[str, list[str]] = {}
        for sid in ctx.sids:
            for c in ctx.ids(sid):
                member.setdefault(c, []).append(sid)
        ids = sorted(member)
        rows_by_id: dict[str, dict[str, Any]] = {}
        for sid in ctx.sids:
            try:
                for r in ctx.candidate_rows(sid):
                    rows_by_id.setdefault(r["candidate_id"], r)
            except Exception:  # noqa: BLE001
                pass
        try:
            by_class = ctx.robust_matrix()["by_id"]
        except Exception:  # noqa: BLE001 - class prints Veri yok
            by_class = {}
        try:
            mahalle = ctx.pool_mahalle()
        except Exception:  # noqa: BLE001
            mahalle = {}
        freq = {str(r.get("candidate_id")): r.get("frequency") for r in ctx.run.contract.get("selection_frequency") or []}
        na = T(lang, "no_data")
        rows = []
        for cid in ids:
            r = rows_by_id.get(cid) or {}
            kind = r.get("kind") or next((i.get("kind") for sid in ctx.sids for i in ctx.solution(sid).get("selected_interventions") or []
                                          if i["candidate_id"] == cid), None)
            from engine.placenames import mahalle_name as _mahalle_name

            mah = _mahalle_name(r.get("unit_id")) or (_mahalle_name(mahalle_key=mahalle.get(cid), ilce_key=r.get("ilce")) if mahalle.get(cid) else None)
            rows.append([cid, kind_label(kind, lang), district_name(r.get("ilce")) or na, mah or na, fmt(r.get("area_m2"), 0, lang),
                         pct(freq.get(cid), lang), T(lang, f"cls.{(by_class.get(cid) or {}).get('class') or 'veri_yok'}"),
                         " · ".join(member[cid])])
        return [
            {"t": "p", "text": T(lang, "app.intro", n=len(ids), mode=T(lang, f"mode.{ctx.mode}"), thr=fmt(ROBUST_THRESHOLD, 2, lang))},
            {"t": "table", "head": [T(lang, "app.col.candidate"), T(lang, "app.col.kind"), T(lang, "app.col.district"), T(lang, "app.col.mahalle"),
                                    T(lang, "app.col.area"), T(lang, "app.col.freq"), T(lang, "app.col.class"), T(lang, "app.col.portfolios")],
             "rows": rows, "widths": [19, 19, 24, 36, 18, 18, 22, 26], "num_from": 4, "num_to": 5, "repeat": True},
        ]


# --------------------------------------------------------------------------- figures
def _heat(value: float | None) -> str:
    if value is None:
        return "#ece6dc"
    v = max(0.0, min(1.0, value))
    a, b = (0xf7, 0xf3, 0xec), (0x14, 0x75, 0x6a)
    return "#" + "".join(f"{int(round(x + (y - x) * v)):02x}" for x, y in zip(a, b))


def _dark_bg(hex_: str) -> bool:
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    return (0.299 * r + 0.587 * g + 0.114 * b) < 140


def _mpl_font() -> None:
    import matplotlib

    matplotlib.rcParams["font.family"] = "DejaVu Sans"


def _portfolio_map_png(frame: Any, districts: Any, ids: list[str], others: set[str], lang: str) -> bytes | None:
    """One portfolio over study-area district boundaries, EPSG:5253, scale bar and north arrow (scorecard style)."""
    import geopandas as gpd
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    _mpl_font()
    present = [c for c in ids if c in frame.index]
    if not present:
        return None
    sub = gpd.GeoDataFrame(frame.loc[present, ["candidate_id", "candidate_type", "geometry"]].copy(), geometry="geometry",
                           crs=frame.crs).to_crs(epsg=5253)
    sub["shared"] = sub["candidate_id"].isin(others)
    W, H = 7.17, 4.41
    fig, ax = plt.subplots(figsize=(W, H), dpi=170)
    ax.set_facecolor("#fbf8f3")
    xmin, ymin, xmax, ymax = districts.total_bounds
    districts.plot(ax=ax, facecolor="#f1ebe1", edgecolor="#a99c89", linewidth=0.5, zorder=1)
    for _, d in districts.iterrows():
        p = d.geometry.representative_point()
        name = district_name(d["ilce_key"]) or str(d["ilce_key"])
        ax.text(p.x, p.y, name, fontsize=5.6, color="#8a7f71", ha="center", va="center", zorder=2)
    for kind, color in KIND_COLORS.items():
        part = sub[sub["candidate_type"] == kind]
        if len(part):
            part.plot(ax=ax, facecolor=color, edgecolor=color, linewidth=0.4, zorder=3)
            pts = part.geometry.representative_point()
            ax.scatter(pts.x, pts.y, s=9, color=color, edgecolors="white", linewidths=0.35, zorder=4)
    sh = sub[sub["shared"]]
    if len(sh):
        pts = sh.geometry.representative_point()
        ax.scatter(pts.x, pts.y, s=26, facecolors="none", edgecolors=SHARED_EDGE, linewidths=0.7, zorder=5)
    # fill the frame: grow the shorter side to the figure aspect
    pad = max(xmax - xmin, ymax - ymin) * 0.03
    xmin, xmax, ymin, ymax = xmin - pad, xmax + pad, ymin - pad, ymax + pad
    target = W / H
    w, h = xmax - xmin, ymax - ymin
    if w / h < target:
        grow = (h * target - w) / 2
        xmin, xmax = xmin - grow, xmax + grow
    else:
        grow = (w / target - h) / 2
        ymin, ymax = ymin - grow, ymax + grow
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_color("#e3d7c6")
    span = xmax - xmin
    nice = next(v for v in (500, 1000, 2000, 2500, 5000, 10000, 20000, 25000, 50000) if v >= span / 7)
    x0, y0 = xmin + span * 0.03, ymin + (ymax - ymin) * 0.05
    ax.plot([x0, x0 + nice], [y0, y0], color="#2d2925", linewidth=2.4, solid_capstyle="butt", zorder=6)
    label = f"{nice / 1000:g} km" if nice >= 1000 else f"{nice} m"
    ax.text(x0 + nice / 2, y0 + (ymax - ymin) * 0.018, label, ha="center", va="bottom", fontsize=7, color="#2d2925", zorder=6)
    ax.annotate(T(lang, "map.north"), xy=(0.965, 0.95), xytext=(0.965, 0.82), xycoords="axes fraction", ha="center", fontsize=8,
                fontweight="bold", arrowprops={"arrowstyle": "-|>", "color": "#2d2925", "lw": 1.2}, zorder=6)
    handles = [Patch(facecolor=KIND_COLORS["create"], edgecolor=KIND_COLORS["create"], label=T(lang, "map.create")),
               Patch(facecolor=KIND_COLORS["upgrade"], edgecolor=KIND_COLORS["upgrade"], label=T(lang, "map.upgrade")),
               Patch(facecolor="#f1ebe1", edgecolor="#a99c89", label=T(lang, "map.district"))]
    if others:
        handles.append(Line2D([], [], marker="o", linestyle="", markerfacecolor="none", markeredgecolor=SHARED_EDGE,
                              label=T(lang, "map.shared")))
    ax.legend(handles=handles, loc="upper left", fontsize=7, frameon=True, facecolor="white", edgecolor="#e3d7c6")
    ax.set_title("EPSG:5253 · TUREF/TM27", fontsize=7, color="#6f665c", loc="left")
    buf = io.BytesIO()
    fig.tight_layout(pad=0.3)
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def _quintile_png(quintiles: list[dict[str, Any]], lang: str) -> bytes | None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    _mpl_font()
    if not quintiles:
        return None
    prefix = "Q" if lang == "en" else "B"
    labels = [f"{prefix}{q.get('quintile', i + 1)}" for i, q in enumerate(quintiles)]
    pop = [_f(q.get("pop_share")) for q in quintiles]
    new = [_f(q.get("share_of_newly_served")) for q in quintiles]
    fig, ax = plt.subplots(figsize=(3.6, 2.13), dpi=190)
    xs = list(range(len(labels)))
    wbar = 0.38
    ax.bar([x - wbar / 2 for x in xs], [100 * v if v is not None else 0 for v in pop], wbar, color="#c9bda9", label=T(lang, "eq.chart_pop"))
    ax.bar([x + wbar / 2 for x in xs], [100 * v if v is not None else 0 for v in new], wbar, color="#14756a", label=T(lang, "eq.chart_new"))
    for x, v in zip(xs, new):
        if v is None:
            ax.text(x + wbar / 2, 1, T(lang, "no_data"), rotation=90, fontsize=6.5, ha="center", va="bottom", color="#6f665c")
    ax.set_xticks(xs, labels, fontsize=7)
    ax.tick_params(axis="y", labelsize=7)
    ax.set_ylabel("%", fontsize=7)
    ax.set_xlabel(T(lang, "eq.chart_x"), fontsize=7, color="#6f665c")
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.legend(fontsize=6.6, frameon=False, loc="upper left")
    ax.set_title(T(lang, "eq.chart_title"), fontsize=7.5, color="#2d2925", loc="left")
    buf = io.BytesIO()
    fig.tight_layout(pad=0.3)
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


# --------------------------------------------------------------------------- PDF
_PDF_FONTS: tuple[str, str] | None = None


def _pdf_fonts() -> tuple[str, str]:
    """DejaVu Sans shipped with matplotlib (Turkish glyphs, arrows); falls back to the scorecard font pair."""
    global _PDF_FONTS
    if _PDF_FONTS is not None:
        return _PDF_FONTS
    try:
        import matplotlib
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        base = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
        regular, bold = base / "DejaVuSans.ttf", base / "DejaVuSans-Bold.ttf"
        if regular.is_file() and bold.is_file():
            pdfmetrics.registerFont(TTFont("DossierDV", str(regular)))
            pdfmetrics.registerFont(TTFont("DossierDV-Bold", str(bold)))
            _PDF_FONTS = ("DossierDV", "DossierDV-Bold")
            return _PDF_FONTS
    except Exception:  # noqa: BLE001
        pass
    from engine.scorecard import _fonts

    _PDF_FONTS = _fonts()
    return _PDF_FONTS


def _pdf_flowables(blocks: list[dict[str, Any]], st: dict[str, Any], body: str, bold: str) -> list[Any]:
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import CondPageBreak, Image, KeepTogether, Paragraph, Spacer, Table, TableStyle

    from engine.scorecard import INK, MUTED, RULE, SAND, TEAL, TERRA, _table_style

    esc = lambda s: html.escape(str(s), quote=False)  # noqa: E731
    out: list[Any] = []

    def table(b: dict[str, Any]) -> Any:
        num_from = b.get("num_from", 99)
        num_to = b.get("num_to", 999)

        def cell(text: Any, ci: int, head: bool = False, white: bool = False) -> Any:
            style = st["head"] if head else (st["cell_r"] if num_from <= ci <= num_to and not head else st["cell"])
            if white:
                style = st["cell_rw"]
            return Paragraph(esc(text).replace("\n", "<br/>"), style)
        bg = b.get("bg") or {}
        data = []
        if b.get("head"):
            data.append([cell(h, i, head=True) for i, h in enumerate(b["head"])])
        off = 1 if b.get("head") else 0
        for ri, row in enumerate(b["rows"]):
            data.append([cell(v, ci, white=bool(bg.get((ri + off, ci)) and _dark_bg(bg[(ri + off, ci)])))
                         for ci, v in enumerate(row)])
        t = Table(data, colWidths=[w * mm for w in b["widths"]], repeatRows=off if b.get("head") else 0)
        style = _table_style(body, bold, size=7.2, pad=1.6, header=bool(b.get("head")))
        for (r, c), color in bg.items():
            style.add("BACKGROUND", (c, r), (c, r), colors.HexColor(color))
        t.setStyle(style)
        return t

    for b in blocks:
        kind = b["t"]
        if kind == "title":
            out.append(Paragraph(esc(b["text"]), st["title"]))
        elif kind == "h":
            out.append(Paragraph(esc(b["text"]), st["h"]))
        elif kind == "h2":
            out.append(Paragraph(esc(b["text"]), st["h2"]))
        elif kind == "sub":
            out.append(Paragraph(esc(b["text"]), st["sub"]))
        elif kind == "p":
            out.append(Paragraph(esc(b["text"]), st["p"]))
        elif kind == "small":
            out += [Spacer(1, 2), Paragraph(esc(b["text"]), st["small"])]
        elif kind == "note":
            out.append(Paragraph(esc(b["text"]), st["note"]))
        elif kind == "error":
            box = Table([[Paragraph(esc(b["text"]), st["err"])]], colWidths=[182 * mm])
            box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fbe9e2")),
                                     ("BOX", (0, 0), (-1, -1), 0.6, TERRA), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                                     ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
            out += [Spacer(1, 3), box]
        elif kind == "band":
            band = Table([[Paragraph(esc(b["text"]), st["band"])]], colWidths=[182 * mm])
            band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TEAL), ("LEFTPADDING", (0, 0), (-1, -1), 7),
                                      ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
            out += [Spacer(1, 6), band, Spacer(1, 6)]
        elif kind == "kv":
            vstyle = st["mono"] if b.get("mono") else st["cell"]
            t = Table([[Paragraph(esc(k), st["head"]), Paragraph(esc(v), vstyle)] for k, v in b["rows"]],
                      colWidths=[w * mm for w in b["widths"]])
            t.setStyle(_table_style(body, bold, size=7.4, pad=1.8, header=False))
            out.append(t)
        elif kind == "table":
            t = table(b)
            if b.get("title"):
                head = Paragraph(esc(b["title"]), st["h2"])
                out.append(KeepTogether([head, t]) if b.get("keep") else head)
                if not b.get("keep"):
                    out.append(t)
            else:
                out.append(t)
        elif kind == "box":
            lines = [Paragraph(esc(b["title"]), st["boxh"])] + [Paragraph("• " + esc(line), st["p"]) for line in b["lines"]]
            box = Table([[lines]], colWidths=[182 * mm])
            box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SAND), ("BOX", (0, 0), (-1, -1), 0.8, TERRA),
                                     ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                                     ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
            out += [Spacer(1, 7), box, Spacer(1, 3)]
        elif kind == "figure":
            img = Image(io.BytesIO(b["png"]), width=b["w"] * mm, height=b["h"] * mm)
            out.append(KeepTogether([Paragraph(esc(b["title"]), st["h2"]), img]))
        elif kind == "equity":
            parts: list[Any] = [Paragraph(esc(b["title"]), st["h2"]), table(b["table"]), Spacer(1, 3)]
            side = Table([[Paragraph(esc(k), st["cell"]), Paragraph(esc(v), st["cell_r"])] for k, v in b["side"]["rows"]],
                         colWidths=[w * mm for w in b["side"]["widths"]])
            side.setStyle(_table_style(body, bold, size=7.2, pad=1.6, header=False))
            right: Any = Image(io.BytesIO(b["png"]), width=b["w"] * mm, height=b["h"] * mm) if b.get("png") else Paragraph("", st["p"])
            pair = Table([[side, right]], colWidths=[92 * mm, 90 * mm])
            pair.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                      ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
            parts.append(pair)
            out += [CondPageBreak(110 * mm), KeepTogether(parts)]
        _ = (INK, MUTED, RULE)
    return out


def _pdf_styles(body: str, bold: str) -> dict[str, Any]:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.styles import ParagraphStyle

    from engine.scorecard import INK, MUTED, TEAL, TERRA

    return {
        "title": ParagraphStyle("dt", fontName=bold, fontSize=24, leading=29, textColor=INK, spaceAfter=2),
        "sub": ParagraphStyle("ds", fontName=body, fontSize=10, leading=13, textColor=MUTED),
        "band": ParagraphStyle("db", fontName=bold, fontSize=11, leading=14, textColor=colors.white),
        "h": ParagraphStyle("dh", fontName=bold, fontSize=14, leading=18, textColor=TEAL, spaceBefore=2, spaceAfter=5),
        "h2": ParagraphStyle("dh2", fontName=bold, fontSize=9.6, leading=12.5, textColor=INK, spaceBefore=7, spaceAfter=3),
        "boxh": ParagraphStyle("dbh", fontName=bold, fontSize=9.6, leading=12.5, textColor=TERRA, spaceAfter=2),
        "p": ParagraphStyle("dp", fontName=body, fontSize=8.4, leading=11.4, textColor=INK, spaceAfter=2),
        "small": ParagraphStyle("dsm", fontName=body, fontSize=7.2, leading=9.4, textColor=MUTED),
        "note": ParagraphStyle("dn", fontName=body, fontSize=8.4, leading=11.4, textColor=MUTED, leftIndent=6, spaceAfter=4),
        "err": ParagraphStyle("de", fontName=body, fontSize=8.4, leading=11.4, textColor=colors.HexColor("#9a4a33")),
        "cell": ParagraphStyle("dc", fontName=body, fontSize=7.2, leading=8.8, textColor=INK),
        "cell_r": ParagraphStyle("dcr", fontName=body, fontSize=7.2, leading=8.8, textColor=INK, alignment=TA_RIGHT),
        "cell_rw": ParagraphStyle("dcw", fontName=body, fontSize=7.2, leading=8.8, textColor=colors.white, alignment=TA_RIGHT),
        "head": ParagraphStyle("dhc", fontName=bold, fontSize=7.2, leading=8.8, textColor=INK),
        "mono": ParagraphStyle("dm", fontName=body, fontSize=7.2, leading=8.8, textColor=INK, wordWrap="CJK"),
    }


def _section_flowables(sec: dict[str, Any], st: dict[str, Any], body: str, bold: str, lang: str) -> list[Any]:
    try:
        return _pdf_flowables([sec["heading"]] + sec["blocks"], st, body, bold)
    except Exception as exc:  # noqa: BLE001
        return _pdf_flowables([sec["heading"], {"t": "error", "text": T(lang, "sec.failed", reason=str(exc) or type(exc).__name__)}],
                              st, body, bold)


def render_pdf(doc: dict[str, Any], lang: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import PageBreak, SimpleDocTemplate

    from engine.scorecard import MUTED, RULE

    body, bold = _pdf_fonts()
    st = _pdf_styles(body, bold)
    run_id = doc["run_id"]
    footer = T(lang, "footer")

    class _Numbered(Canvas):
        def __init__(self, *a: Any, **k: Any) -> None:
            super().__init__(*a, **k)
            self._saved: list[dict] = []

        def showPage(self) -> None:  # noqa: N802
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            total = len(self._saved)
            for state in self._saved:
                self.__dict__.update(state)
                self.saveState()
                self.setStrokeColor(RULE)
                self.setLineWidth(0.5)
                self.line(14 * mm, 12.5 * mm, A4[0] - 14 * mm, 12.5 * mm)
                self.setFont(body, 7)
                self.setFillColor(MUTED)
                self.drawString(14 * mm, 8.6 * mm, footer)
                self.drawString(14 * mm, 5.4 * mm, f"PARETİZ · {run_id}")
                self.drawRightString(A4[0] - 14 * mm, 5.4 * mm, T(lang, "page", page=self._pageNumber, total=total))
                self.restoreState()
                super().showPage()
            super().save()

    def assemble(secs: list[dict[str, Any]]) -> list[Any]:
        story: list[Any] = []
        for i, sec in enumerate(secs):
            if i:
                story.append(PageBreak())
            story += _section_flowables(sec, st, body, bold, lang)
        return story

    def build(story: list[Any]) -> bytes:
        buf = io.BytesIO()
        d = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=13 * mm, bottomMargin=17 * mm,
                              title=T(lang, "title") + " · " + ", ".join(doc["solutions"]), author="PARETİZ",
                              subject=run_id, lang="en-GB" if lang == "en" else "tr-TR")
        d.build(story, canvasmaker=_Numbered)
        return buf.getvalue()

    sections = doc["sections"]
    try:
        return build(assemble(sections))
    except Exception:  # noqa: BLE001 - find the section whose layout fails and replace it with its reason
        fixed = []
        for sec in sections:
            try:
                build(_section_flowables(sec, st, body, bold, lang))
                fixed.append(sec)
            except Exception as exc:  # noqa: BLE001
                reason = str(exc).splitlines()[0][:300] if str(exc) else type(exc).__name__
                doc["failed"].append({"section": sec["section"], "reason": reason})
                fixed.append({**sec, "blocks": [{"t": "error", "text": T(lang, "sec.failed", reason=reason)}]})
        return build(assemble(fixed))


# --------------------------------------------------------------------------- HTML
_HTML_CSS = """
:root{--bg:#f7f3ec;--paper:#fff;--ink:#2d2925;--muted:#6f665c;--rule:#e3d7c6;--sand:#f7f3ec;--teal:#14756a;--terra:#c96e52;--err-bg:#fbe9e2;--err:#9a4a33}
@media (prefers-color-scheme:dark){:root{--bg:#1d1a17;--paper:#26221e;--ink:#eee6da;--muted:#b3a796;--rule:#4a4239;--sand:#302a24;--teal:#4fb3a5;--terra:#e08a6c;--err-bg:#3a2620;--err:#f0a68c}
 img.fig{background:#fff}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 "DejaVu Sans",system-ui,-apple-system,"Segoe UI",Arial,sans-serif}
main{max-width:860px;margin:0 auto;padding:16px}
section.sec{background:var(--paper);border:1px solid var(--rule);border-radius:12px;padding:18px 20px;margin:0 0 16px;overflow-wrap:anywhere}
h1{font-size:30px;margin:0 0 2px}
h2{font-size:20px;color:var(--teal);margin:0 0 10px}
h3{font-size:15px;margin:16px 0 6px}
p{margin:6px 0}
.sub{color:var(--muted)}
.small{color:var(--muted);font-size:12px}
.note{color:var(--muted);padding-left:8px;border-left:3px solid var(--rule)}
.err{background:var(--err-bg);color:var(--err);border:1px solid var(--terra);border-radius:8px;padding:8px 10px}
.band{background:var(--teal);color:#fff;font-weight:700;border-radius:8px;padding:8px 12px;margin:10px 0}
.box{background:var(--sand);border:1px solid var(--terra);border-radius:10px;padding:10px 14px;margin:12px 0}
.box h4{margin:0 0 4px;color:var(--terra)}
.box ul{margin:0;padding-left:18px}
.tw{overflow-x:auto;margin:6px 0}
table{border-collapse:collapse;width:100%;font-size:12.5px}
th,td{border:1px solid var(--rule);padding:3px 6px;text-align:left;vertical-align:middle}
th{background:var(--sand)}
td.n{text-align:right;font-variant-numeric:tabular-nums}
table.kv th{width:34%}
table.kv td{font-family:"DejaVu Sans Mono",ui-monospace,monospace;font-size:12px}
img.fig{max-width:100%;height:auto;display:block;border:1px solid var(--rule);border-radius:6px}
.pair{display:flex;flex-wrap:wrap;gap:12px;align-items:flex-start}
.pair>*{flex:1 1 300px;min-width:0}
footer{color:var(--muted);font-size:12px;text-align:center;padding:8px 0 24px}
@media print{body{background:#fff}section.sec{border:0;break-before:page}}
"""


def _html_blocks(blocks: list[dict[str, Any]]) -> str:
    e = lambda s: html.escape(str(s))  # noqa: E731
    out: list[str] = []

    def table(b: dict[str, Any]) -> str:
        num_from, num_to = b.get("num_from", 99), b.get("num_to", 999)
        bg = b.get("bg") or {}
        off = 1 if b.get("head") else 0
        rows = []
        if b.get("head"):
            rows.append("<thead><tr>" + "".join(f"<th>{e(h)}</th>" for h in b["head"]) + "</tr></thead>")
        body = []
        for ri, row in enumerate(b["rows"]):
            cells = []
            for ci, v in enumerate(row):
                color = bg.get((ri + off, ci))
                style = f' style="background:{color};color:{"#fff" if _dark_bg(color) else "#2d2925"}"' if color else ""
                cls = ' class="n"' if num_from <= ci <= num_to else ""
                cells.append(f"<td{cls}{style}>{e(v).replace(chr(10), '<br>')}</td>")
            body.append("<tr>" + "".join(cells) + "</tr>")
        rows.append("<tbody>" + "".join(body) + "</tbody>")
        return f'<div class="tw"><table>{"".join(rows)}</table></div>'

    def img(png: bytes | None, alt: str) -> str:
        if not png:
            return ""
        return f'<img class="fig" alt="{e(alt)}" src="data:image/png;base64,{base64.b64encode(png).decode("ascii")}">'

    for b in blocks:
        k = b["t"]
        if k == "title":
            out.append(f"<h1>{e(b['text'])}</h1>")
        elif k == "h":
            out.append(f"<h2>{e(b['text'])}</h2>")
        elif k == "h2":
            out.append(f"<h3>{e(b['text'])}</h3>")
        elif k == "sub":
            out.append(f'<p class="sub">{e(b["text"])}</p>')
        elif k == "p":
            out.append(f"<p>{e(b['text'])}</p>")
        elif k == "small":
            out.append(f'<p class="small">{e(b["text"])}</p>')
        elif k == "note":
            out.append(f'<p class="note">{e(b["text"])}</p>')
        elif k == "error":
            out.append(f'<p class="err" role="note">{e(b["text"])}</p>')
        elif k == "band":
            out.append(f'<div class="band">{e(b["text"])}</div>')
        elif k == "kv":
            out.append('<div class="tw"><table class="kv">' + "".join(f"<tr><th>{e(a)}</th><td>{e(v)}</td></tr>" for a, v in b["rows"]) + "</table></div>")
        elif k == "table":
            if b.get("title"):
                out.append(f"<h3>{e(b['title'])}</h3>")
            out.append(table(b))
        elif k == "box":
            out.append(f'<div class="box"><h4>{e(b["title"])}</h4><ul>' + "".join(f"<li>{e(x)}</li>" for x in b["lines"]) + "</ul></div>")
        elif k == "figure":
            out.append(f"<h3>{e(b['title'])}</h3>{img(b['png'], b.get('alt', ''))}")
        elif k == "equity":
            side = '<div class="tw"><table>' + "".join(f'<tr><th>{e(a)}</th><td class="n">{e(v)}</td></tr>' for a, v in b["side"]["rows"]) + "</table></div>"
            out.append(f"<h3>{e(b['title'])}</h3>{table(b['table'])}<div class=\"pair\"><div>{side}</div><div>{img(b.get('png'), b.get('alt', ''))}</div></div>")
    return "".join(out)


def render_html(doc: dict[str, Any], lang: str) -> str:
    e = lambda s: html.escape(str(s))  # noqa: E731
    parts = []
    for sec in doc["sections"]:
        try:
            inner = _html_blocks([sec["heading"]] + sec["blocks"])
        except Exception as exc:  # noqa: BLE001
            inner = _html_blocks([sec["heading"], {"t": "error", "text": T(lang, "sec.failed", reason=str(exc) or type(exc).__name__)}])
        parts.append(f'<section class="sec" id="sec-{e(sec["section"])}">{inner}</section>')
    meta = json.dumps({"run_id": doc["run_id"], "solutions": doc["solutions"], "status": "exploratory",
                       "engine": "engine.ext_dossier"}, ensure_ascii=True)
    title = f"{T(lang, 'title')} · {', '.join(doc['solutions'])}"
    return (f'<!doctype html><html lang="{"en" if lang == "en" else "tr"}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title>'
            f'<meta name="generator" content="PARETİZ engine.ext_dossier"><style>{_HTML_CSS}</style>'
            f'<script type="application/json" id="paretiz-provenance">{meta}</script></head><body><main>'
            + "".join(parts)
            + f'<footer>{e(T(lang, "footer"))} · PARETİZ · {e(doc["run_id"])}</footer></main></body></html>')


# --------------------------------------------------------------------------- DOCX (python-docx)
DOCX_LABELS = {"tr": {"figure": "Şekil", "table": "Tablo"}, "en": {"figure": "Figure", "table": "Table"}}


def _docx_shade(element: Any, hex_: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    pr = element.get_or_add_tcPr() if hasattr(element, "get_or_add_tcPr") else element.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_.lstrip("#").upper())
    pr.append(shd)


def _docx_field(paragraph: Any, instr: str) -> None:
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), instr)
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "1"
    run.append(text)
    fld.append(run)
    paragraph._p.append(fld)


class _DocxWriter:
    """Translates dossier blocks into Word objects with built-in styles and numbered captions."""

    def __init__(self, lang: str, run_id: str, solutions: list[str]):
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Cm, Pt, RGBColor

        self.Cm, self.Pt, self.RGB, self.ALIGN = Cm, Pt, RGBColor, WD_ALIGN_PARAGRAPH
        self.lang = lang
        self.n_fig = 0
        self.n_tab = 0
        self.last_heading = ""
        d = Document()
        self.d = d
        sec = d.sections[0]
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
        for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
            setattr(sec, side, Cm(2.0))
        sec.footer_distance = Cm(1.0)
        normal = d.styles["Normal"]
        normal.font.name = "Calibri"
        normal.font.size = Pt(10)
        rpr = normal.element.get_or_add_rPr()
        lang_el = OxmlElement("w:lang")
        lang_el.set(qn("w:val"), "en-GB" if lang == "en" else "tr-TR")
        rpr.append(lang_el)
        for name, size, color in (("Heading 1", 16, "14756A"), ("Heading 2", 12, "2D2925"), ("Title", 26, "2D2925")):
            st = d.styles[name]
            st.font.size = Pt(size)
            st.font.color.rgb = RGBColor.from_string(color)
            st.font.name = "Calibri"
        cap = d.styles["Caption"]
        cap.font.size, cap.font.italic = Pt(9), False
        cap.font.color.rgb = RGBColor.from_string("6F665C")
        core = d.core_properties
        core.title = T(lang, "title") + " · " + ", ".join(solutions)
        core.author = "PARETİZ"
        core.subject = run_id
        core.language = "en-GB" if lang == "en" else "tr-TR"
        # footer: claim line, run id and page x / y
        foot = sec.footer
        p = foot.paragraphs[0]
        p.text = ""
        r = p.add_run(T(lang, "footer"))
        r.font.size, r.font.color.rgb = Pt(8), RGBColor.from_string("6F665C")
        p2 = foot.add_paragraph()
        r2 = p2.add_run(f"PARETİZ · {run_id} · " + ("Page " if lang == "en" else "Sayfa "))
        r2.font.size, r2.font.color.rgb = Pt(8), RGBColor.from_string("6F665C")
        _docx_field(p2, "PAGE")
        r3 = p2.add_run(" / ")
        r3.font.size = Pt(8)
        _docx_field(p2, "NUMPAGES")

    # ---------------------------------------------------------------- helpers
    def caption(self, kind: str, text: str) -> None:
        if kind == "figure":
            self.n_fig += 1
            n = self.n_fig
        else:
            self.n_tab += 1
            n = self.n_tab
        p = self.d.add_paragraph(style="Caption")
        r = p.add_run(f"{DOCX_LABELS[self.lang][kind]} {n}. ")
        r.bold = True
        p.add_run(text)
        if kind == "table":
            p.paragraph_format.keep_with_next = True

    def table(self, head: list[str] | None, rows: list[list[Any]], widths: list[float], num_from: int = 99, num_to: int = 999,
              bg: dict | None = None, size: float = 8.0, kv: bool = False) -> None:
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        total = sum(widths) or 1
        cm = [17.0 * w / total for w in widths]
        n_cols = len(widths)
        t = self.d.add_table(rows=0, cols=n_cols)
        t.style = self.d.styles["Table Grid"]
        t.autofit = False
        bg = bg or {}
        off = 0
        if head:
            cells = t.add_row().cells
            for i, h in enumerate(head):
                self._cell(cells[i], h, size, bold=True, right=False)
                _docx_shade(cells[i]._tc, "#F7F3EC")
            tr_pr = t.rows[0]._tr.get_or_add_trPr()
            hdr = OxmlElement("w:tblHeader")
            hdr.set(qn("w:val"), "true")
            tr_pr.append(hdr)
            off = 1
        for ri, row in enumerate(rows):
            cells = t.add_row().cells
            for ci in range(n_cols):
                value = row[ci] if ci < len(row) else ""
                color = bg.get((ri + off, ci))
                self._cell(cells[ci], value, size, bold=kv and ci == 0, right=num_from <= ci <= num_to,
                           white=bool(color and _dark_bg(color)))
                if color:
                    _docx_shade(cells[ci]._tc, color)
                elif kv and ci == 0:
                    _docx_shade(cells[ci]._tc, "#F7F3EC")
        for row in t.rows:
            row_pr = row._tr.get_or_add_trPr()
            cant = OxmlElement("w:cantSplit")
            row_pr.append(cant)
            for ci, cell in enumerate(row.cells):
                cell.width = self.Cm(cm[ci])
        self.d.add_paragraph().paragraph_format.space_after = self.Pt(2)

    def _cell(self, cell: Any, value: Any, size: float, bold: bool = False, right: bool = False, white: bool = False) -> None:
        cell.text = ""
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = self.Pt(0)
        lines = str(value).split("\n")
        for i, line in enumerate(lines):
            run = p.add_run(line)
            run.font.size = self.Pt(size)
            run.bold = bold
            if white:
                run.font.color.rgb = self.RGB.from_string("FFFFFF")
            if i < len(lines) - 1:
                run.add_break()
        if right:
            p.alignment = self.ALIGN.RIGHT

    def para(self, text: str, size: float | None = None, color: str | None = None, italic: bool = False, bold: bool = False,
             style: str | None = None) -> Any:
        p = self.d.add_paragraph(style=style) if style else self.d.add_paragraph()
        r = p.add_run(text)
        if size:
            r.font.size = self.Pt(size)
        if color:
            r.font.color.rgb = self.RGB.from_string(color)
        r.italic, r.bold = italic, bold
        return p

    def picture(self, png: bytes, width_cm: float) -> None:
        self.d.add_picture(io.BytesIO(png), width=self.Cm(width_cm))
        self.d.paragraphs[-1].alignment = self.ALIGN.CENTER
        self.d.paragraphs[-1].paragraph_format.keep_with_next = True

    # ---------------------------------------------------------------- blocks
    def blocks(self, blocks: list[dict[str, Any]]) -> None:
        for i, b in enumerate(blocks):
            k = b["t"]
            nxt = blocks[i + 1] if i + 1 < len(blocks) else {}
            if k == "title":
                self.d.add_heading(b["text"], level=0)
            elif k == "h":
                self.d.add_heading(b["text"], level=1)
                self.last_heading = b["text"]
            elif k == "h2":
                self.last_heading = b["text"]
                # an untitled table right after takes this text as its caption: do not print it twice
                if not (nxt.get("t") == "table" and not nxt.get("title")):
                    self.d.add_heading(b["text"], level=2)
            elif k == "sub":
                self.para(b["text"], size=12, color="6F665C")
            elif k == "p":
                self.para(b["text"])
            elif k == "small":
                self.para(b["text"], size=8.5, color="6F665C")
            elif k == "note":
                self.para(b["text"], color="6F665C", italic=True)
            elif k == "error":
                p = self.para(b["text"], color="9A4A33", bold=True)
                _docx_shade(p._p, "#FBE9E2")
            elif k == "band":
                p = self.para(b["text"], size=12, color="FFFFFF", bold=True)
                _docx_shade(p._p, "#14756A")
            elif k == "kv":
                self.table(None, b["rows"], b["widths"], kv=True, size=8.5)
            elif k == "table":
                self.caption("table", b.get("title") or self.last_heading)
                self.table(b.get("head"), b["rows"], b["widths"], b.get("num_from", 99), b.get("num_to", 999), b.get("bg"))
            elif k == "box":
                t = self.d.add_table(rows=1, cols=1)
                t.style = self.d.styles["Table Grid"]
                cell = t.rows[0].cells[0]
                _docx_shade(cell._tc, "#F7F3EC")
                cell.text = ""
                head = cell.paragraphs[0].add_run(b["title"])
                head.bold = True
                head.font.color.rgb = self.RGB.from_string("C96E52")
                for line in b["lines"]:
                    cp = cell.add_paragraph(style="List Bullet")
                    cp.add_run(line)
                cell.width = self.Cm(17.0)
                self.d.add_paragraph()
            elif k == "figure":
                self.picture(b["png"], 17.0)
                self.caption("figure", b["title"])
            elif k == "equity":
                self.caption("table", b["title"])
                tb = b["table"]
                self.table(tb["head"], tb["rows"], tb["widths"], tb.get("num_from", 99))
                self.table(None, b["side"]["rows"], b["side"]["widths"], num_from=1, kv=True)
                if b.get("png"):
                    self.picture(b["png"], 11.0)
                    self.caption("figure", f"{b['title']} · {b.get('alt', '')}")

    def section_break(self) -> None:
        from docx.enum.text import WD_BREAK

        self.d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def bytes(self) -> bytes:
        buf = io.BytesIO()
        self.d.save(buf)
        return buf.getvalue()


def render_docx(doc: dict[str, Any], lang: str) -> bytes:
    """Editable Word file from the dossier document model (python-docx; A4, 2 cm margins, numbered captions)."""
    w = _DocxWriter(lang, doc["run_id"], doc["solutions"])
    for i, sec in enumerate(doc["sections"]):
        if i:
            w.section_break()
        try:
            w.blocks([sec["heading"]] + sec["blocks"])
        except Exception as exc:  # noqa: BLE001 - the rest of the document still builds
            reason = str(exc) or type(exc).__name__
            doc["failed"].append({"section": sec["section"], "reason": reason})
            w.blocks([{"t": "error", "text": T(lang, "sec.failed", reason=reason)}])
    return w.bytes()
