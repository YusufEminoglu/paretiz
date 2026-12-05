"""Sunum Destesi / Slide Deck (``engine.ext_deck``).

Builds one editable 16:9 PowerPoint file (python-pptx) for meetings about 1–3
Pareto portfolios of the same published ``paretiz_core`` run:

title · Mevcut durum · Cephe ve seçilen portföyler · one map per portfolio ·
Sağlamlık · Hakkaniyet · Bütçe–kazanç · Etaplama · Uygulanabilirlik · Yöntem ve sınırlar.

Every number is read through the engines other tools already use: the decision
dossier's request context and figures (:mod:`engine.ext_dossier`, imported, not
modified), the cockpit status quo (:mod:`engine.ext_cockpit`), the budget
attainment curve (:mod:`engine.ext_budget`), phasing and implementability. Nothing
is optimised, re-allocated or ranked and no portfolio is presented as preferable.
Missing values print "Veri yok" / "No data", never 0. Each slide is built in
isolation: a slide that cannot be built says why instead of failing the deck.
Speaker notes name the source of every number on the slide.
"""

from __future__ import annotations

import io
import json
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Callable

from engine import ext_dossier as dz
from engine.ext_catalog import scrub_text

SECTIONS = ("title", "status_quo", "front", "maps", "robustness", "equity", "budget", "phasing", "feasible", "method")
MAX_SOLUTIONS = dz.MAX_SOLUTIONS
CACHE_SIZE = 8
BUDGET_STEPS = 120
TOP_CANDIDATES = 6

TEAL = "1F9B8E"
TEAL_D = "14756A"
TEAL_BG = "E2F2EF"
INK = "2D2925"
INK2 = "524C45"
MUTED = "6F665C"
LINE = "E3D7C6"
SAND = "F7F3EC"
WARN = "9A4A33"
PF_COLORS = ("#14756a", "#c96e52", "#5b6fb3")

CLAIM_TR = ("Keşifsel karar destek çıktısıdır: portföyler NSGA-II ile bulunmuş bir Pareto yaklaşımından gelir, "
            "hiçbiri öne çıkarılmaz ve seçim karar verenindir; Q göreli maliyet göstergesidir, TL değildir.")
CLAIM_EN = ("Exploratory decision-support output: the portfolios come from an NSGA-II Pareto approximation, "
            "none is singled out and the choice stays with the decision maker; Q is a relative cost proxy, not Turkish lira.")

STRINGS: dict[str, dict[str, str]] = {
    "tr": {
        "deck.title": "Park müdahale portföyleri",
        "deck.subtitle": "İzmir FUR · {mode} kip · portföy sayısı: {n}",
        "title.run": "Koşu: {run}",
        "title.solutions": "Portföyler: {list}",
        "title.date": "Hazırlanma: {date}",
        "claim": CLAIM_TR,
        "footer": "PARETİZ · keşifsel · {run}",
        "failed": "Bu bölüm kurulamadı: {reason}",
        "failed_notes": "Bölüm kurulamadı; neden: {reason}. Öteki slaytlar bundan etkilenmez.",
        "mode.daily": "gündelik",
        "mode.emergency": "afet",
        "sec.status_quo": "Mevcut durum",
        "sec.front": "Cephe ve seçilen portföyler",
        "sec.maps": "Portföy haritası · {sid}",
        "sec.maps_all": "Portföy haritaları",
        "sec.title": "Kapak",
        "sec.robustness": "Sağlamlık",
        "sec.equity": "Hakkaniyet",
        "sec.budget": "Bütçe–kazanç",
        "sec.phasing": "Etaplama",
        "sec.feasible": "Uygulanabilirlik",
        "sec.method": "Yöntem ve sınırlar",
        "sq.pop": "FUR nüfusu",
        "sq.parks": "Park sayısı",
        "sq.m2": "Kişi başı park alanı (standart {std} m²)",
        "sq.failing": "Standardın altındaki mahalle",
        "sq.walk5": "5 dk yürüme içinde park",
        "sq.served": "Kapasite içinde parka atanan",
        "sq.gini": "Hizmet payı Gini katsayısı",
        "sq.time": "Atananların ortalama erişim süresi",
        "sq.of": "{a} / {b}",
        "sq.sec": "{v} sn",
        "sq.note": "Mevcut durum (S0000): yakınlık yüksek, parkların taşıyabileceği nüfus ise sınırlı.",
        "front.col.obj": "Amaç",
        "front.col.range": "Cephe aralığı",
        "front.row.n": "Müdahale (yeni / iyileştirme)",
        "front.x": "Q · göreli uygulama maliyeti (TL değil)",
        "front.y": "U · karşılanmayan ağırlıklı talep",
        "front.all": "Cephedeki çözümler ({n})",
        "front.note": "{n} baskın olmayan çözüm · ↓ küçük değer daha az ihtiyaç, süre ya da maliyet demektir.",
        "map.counts": "{nc} yeni park · {nu} iyileştirme",
        "map.q": "Q = {q} göreli birim",
        "map.u": "U = {u} ağırlıklı kişi",
        "map.c": "C̄ = {c} sn · R = {r} sn",
        "map.shared": "Öteki portföylerle ortak: {n} aday",
        "map.only": "Yalnız bu portföyde: {n} aday",
        "map.none": "Bu portföyün aday geometrisi yok (Veri yok).",
        "map.crs": "Harita EPSG:5253 (TM27) üzerinde çizildi.",
        "rob.col.class": "Sınıf",
        "rob.col.cand": "Aday",
        "rob.col.district": "İlçe",
        "rob.col.share": "Ort. pay",
        "rob.col.in": "Portföy",
        "rob.top": "Senaryolar boyunca en sık seçilen adaylar",
        "rob.all": "Hepsi",
        "rob.note": "{k} senaryo, seçim payı eşiği {thr}; sınıflar Sağlamlık Atlası ile aynıdır.",
        "eq.col.metric": "Gösterge",
        "eq.served": "Hizmet alan kişi",
        "eq.share": "Hizmet payı",
        "eq.newly": "Yeni hizmet alan",
        "eq.net": "Net değişim",
        "eq.gini": "Gini (hizmet payı)",
        "eq.ci": "Yoğunlaşma endeksi (w_n)",
        "eq.none": "Seçilen portföylerin hiçbirinin tahsis dosyası yayımlanmamış; hakkaniyet etkisi Veri yok. Tahsisli bir çözüm seçildiğinde bu slayt dolar.",
        "eq.chart": "Kırılganlık beşlilerine göre hizmet payı · {sid}",
        "eq.na": "Veri yok",
        "bud.cap": "koşu bütçe tavanı",
        "bud.curve": "Bütçeyle ulaşılabilen en düşük U",
        "bud.x": "Bütçe B (Q, göreli birim)",
        "bud.y": "U · ağırlıklı kişi",
        "bud.col.pf": "Portföy",
        "bud.col.q": "Q (Q üst değerine oranı)",
        "bud.col.u": "U",
        "bud.col.a": "Bu bütçede en düşük U (çözüm)",
        "bud.note": "Eğri cephe çözümleri arasından seçimdir; yeni çözüm üretilmez ve bir bütçe önerisi değildir.",
        "ph.col.pf": "Portföy",
        "ph.col.phase": "Etap",
        "ph.col.n": "Aday",
        "ph.col.cost": "Etap maliyeti",
        "ph.col.cum": "Birikimli",
        "ph.col.pop": "10 dk içinde yeni erişen",
        "ph.overrun": " (aşım)",
        "ph.note": "Kural: sağlamlık (seçim sıklığı), 3 eşit bütçeli etap; maliyet göreli birimdir.",
        "fe.col.class": "Kanıt sınıfı",
        "fe.review": "İnceleme gerektirir",
        "fe.process": "Arazi edinimi veya plan/imar süreci",
        "fe.verify": "Tescil doğrulanmalı",
        "fe.public": "Kamu mülkiyeti kanıtı",
        "fe.list": "İnceleme listesi",
        "fe.acq": "Edinim bileşeninin maliyet payı",
        "fe.note": "Sınıf bir kanıt özetidir, aday hakkında hüküm vermez; yalnız neyin incelenmesi gerektiğini gösterir.",
        "me.1": "Portföyler NSGA-II ile bulunmuş baskın olmayan çözümlerdir (Pareto yaklaşımı); kesin optimum kanıtı değildir.",
        "me.2": "Amaçlar: U kırılganlık ağırlıklı karşılanmayan talep, C̄ ortalama ağ maliyeti, R kuyruk erişim riski, Q göreli uygulama maliyeti.",
        "me.3": "Q göreli bir maliyet göstergesidir; TL değildir ve kalibre edilmemiştir.",
        "me.4": "Atamalar modelin kapasite kısıtlı tahsisidir; gözlenen park kullanımı değildir.",
        "me.5": "Bütün çıktılar keşifseldir; tez sonucu değildir. Eksik değerler Veri yok yazılır.",
        "me.prov": "Köken",
        "me.run": "Koşu",
        "me.sha": "Sözleşme SHA-256",
        "me.mode": "Kip",
        "me.made": "Üretim",
        "me.failed": "Kurulamayan bölümler",
        "me.none": "yok",
        "n.title": "Kaynak: yayımlanmış koşu sözleşmesi {run} (SHA-256 {sha}). Portföyler: {list}.",
        "n.status_quo": "Kaynak: Karar Panosu (engine.ext_cockpit) mevcut durum kutuları. Nüfus, park sayısı, m²/kişi ve 5 dk yürüme payı Yeşil Alan Standartları motorundan (engine.ext_standards); atanan nüfus, ortalama süre ve Gini S0000 tahsis dosyasından (engine.ext_equity).",
        "n.front": "Kaynak: koşu sözleşmesindeki pareto_front çözümlerinin amaç değerleri. Tablodaki yüzde, cephe çözümlerinin bu değere eşit ya da daha düşük olan payıdır (RunExplorer.front_position).",
        "n.map": "Kaynak: tf_candidates.parquet aday geometrileri, a01_fur_mahalle ilçe sınırları, EPSG:5253. Amaç değerleri koşu sözleşmesinden.",
        "n.robustness": "Kaynak: Sağlamlık Atlası (engine.ext_robust), birleşik koşu {run}, sekiz senaryodaki seçim payları.",
        "n.equity": "Kaynak: Hakkaniyet Etkisi (engine.ext_equity), SHA-256 doğrulanmış tahsis dosyaları; önce = S0000. Tahsisli çözümler: {list}.",
        "n.budget": "Kaynak: Bütçe–Kazanç Eğrisi (engine.ext_budget), Q ≤ B olan cephe çözümleri arasında ulaşılabilen U; tavan koşu manifestinden.",
        "n.phasing": "Kaynak: Etaplama (engine.ext_phasing), kural saglamlik, 3 etap, yeni erişen nüfus 600 sn eşiğinde birikimli.",
        "n.feasible": "Kaynak: Uygulanabilirlik (engine.ext_feasible), tf_candidates denetim, mülkiyet ve uygulama aracı alanları ile koşunun maliyet modeli.",
        "n.method": "Kaynak: koşu sözleşmesi ve yayın manifesti; bu deste {made} tarihinde üretildi.",
    },
    "en": {
        "deck.title": "Park intervention portfolios",
        "deck.subtitle": "İzmir FUR · {mode} mode · portfolios: {n}",
        "title.run": "Run: {run}",
        "title.solutions": "Portfolios: {list}",
        "title.date": "Prepared: {date}",
        "claim": CLAIM_EN,
        "footer": "PARETİZ · exploratory · {run}",
        "failed": "This section could not be built: {reason}",
        "failed_notes": "Section not built; reason: {reason}. The other slides are not affected.",
        "mode.daily": "daily",
        "mode.emergency": "disaster",
        "sec.status_quo": "Status quo",
        "sec.front": "Front and selected portfolios",
        "sec.maps": "Portfolio map · {sid}",
        "sec.maps_all": "Portfolio maps",
        "sec.title": "Title slide",
        "sec.robustness": "Robustness",
        "sec.equity": "Equity",
        "sec.budget": "Budget and benefit",
        "sec.phasing": "Phasing",
        "sec.feasible": "Implementability",
        "sec.method": "Method and limits",
        "sq.pop": "FUR population",
        "sq.parks": "Parks",
        "sq.m2": "Park area per person (standard {std} m²)",
        "sq.failing": "Neighbourhoods below the standard",
        "sq.walk5": "Park within a 5 min walk",
        "sq.served": "Assigned within park capacity",
        "sq.gini": "Gini of served share",
        "sq.time": "Mean access time of the assigned",
        "sq.of": "{a} / {b}",
        "sq.sec": "{v} s",
        "sq.note": "Status quo (S0000): proximity is high, the population parks can carry is limited.",
        "front.col.obj": "Objective",
        "front.col.range": "Front range",
        "front.row.n": "Interventions (new / upgrade)",
        "front.x": "Q · relative implementation cost (not TRY)",
        "front.y": "U · unmet weighted demand",
        "front.all": "Front solutions ({n})",
        "front.note": "{n} nondominated solutions · ↓ a smaller value means less need, time or cost.",
        "map.counts": "{nc} new parks · {nu} upgrades",
        "map.q": "Q = {q} relative units",
        "map.u": "U = {u} weighted persons",
        "map.c": "C̄ = {c} s · R = {r} s",
        "map.shared": "Shared with the other portfolios: {n} candidates",
        "map.only": "Only in this portfolio: {n} candidates",
        "map.none": "This portfolio has no candidate geometry (No data).",
        "map.crs": "Map drawn in EPSG:5253 (TM27).",
        "rob.col.class": "Class",
        "rob.col.cand": "Candidate",
        "rob.col.district": "District",
        "rob.col.share": "Mean share",
        "rob.col.in": "Portfolio",
        "rob.top": "Candidates selected most often across scenarios",
        "rob.all": "All",
        "rob.note": "{k} scenarios, selection share threshold {thr}; classes as in the Robustness Atlas.",
        "eq.col.metric": "Indicator",
        "eq.served": "Persons served",
        "eq.share": "Served share",
        "eq.newly": "Newly served",
        "eq.net": "Net change",
        "eq.gini": "Gini (served share)",
        "eq.ci": "Concentration index (w_n)",
        "eq.none": "None of the selected portfolios has a published allocation file; equity impact is No data. Pick an allocated solution to fill this slide.",
        "eq.chart": "Served share by vulnerability quintile · {sid}",
        "eq.na": "No data",
        "bud.cap": "run budget cap",
        "bud.curve": "Lowest U attainable within the budget",
        "bud.x": "Budget B (Q, relative units)",
        "bud.y": "U · weighted persons",
        "bud.col.pf": "Portfolio",
        "bud.col.q": "Q (share of max Q)",
        "bud.col.u": "U",
        "bud.col.a": "Lowest U at this budget (solution)",
        "bud.note": "The curve is a selection among front solutions; nothing new is generated and it is not a budget recommendation.",
        "ph.col.pf": "Portfolio",
        "ph.col.phase": "Phase",
        "ph.col.n": "Candidates",
        "ph.col.cost": "Phase cost",
        "ph.col.cum": "Cumulative",
        "ph.col.pop": "Newly within 10 min",
        "ph.overrun": " (overrun)",
        "ph.note": "Rule: robustness (selection frequency), 3 equal-budget phases; cost in relative units.",
        "fe.col.class": "Evidence class",
        "fe.review": "Needs review",
        "fe.process": "Land acquisition or plan/zoning process",
        "fe.verify": "Registry to verify",
        "fe.public": "Public ownership evidence",
        "fe.list": "Review list",
        "fe.acq": "Acquisition share of cost",
        "fe.note": "The class summarises evidence and passes no judgement on a candidate; it only shows what needs review.",
        "me.1": "Portfolios are nondominated solutions found by NSGA-II (Pareto approximation), not proven optima.",
        "me.2": "Objectives: U vulnerability-weighted unmet demand, C̄ mean network cost, R tail access risk, Q relative implementation cost.",
        "me.3": "Q is a relative cost proxy; it is not Turkish lira and is not calibrated.",
        "me.4": "Assignments are the model's capacity-limited allocation, not observed park use.",
        "me.5": "All outputs are exploratory, not thesis results. Missing values print No data.",
        "me.prov": "Provenance",
        "me.run": "Run",
        "me.sha": "Contract SHA-256",
        "me.mode": "Mode",
        "me.made": "Generated",
        "me.failed": "Sections not built",
        "me.none": "none",
        "n.title": "Source: published run contract {run} (SHA-256 {sha}). Portfolios: {list}.",
        "n.status_quo": "Source: Decision Cockpit (engine.ext_cockpit) status-quo tiles. Population, parks, m² per person and 5 min walk share from the Green Space Standards engine (engine.ext_standards); assigned population, mean time and Gini from the S0000 allocation (engine.ext_equity).",
        "n.front": "Source: objective values of the pareto_front solutions in the run contract. The percentage is the share of front solutions at or below the value (RunExplorer.front_position).",
        "n.map": "Source: tf_candidates.parquet geometries, a01_fur_mahalle district outlines, EPSG:5253. Objective values from the run contract.",
        "n.robustness": "Source: Robustness Atlas (engine.ext_robust), assembled run {run}, selection shares in eight scenarios.",
        "n.equity": "Source: Equity Impact (engine.ext_equity), SHA-256 verified allocation files; before = S0000. Allocated solutions: {list}.",
        "n.budget": "Source: Budget–Benefit Curve (engine.ext_budget), lowest U attainable among front solutions with Q ≤ B; cap from the run manifest.",
        "n.phasing": "Source: Phasing (engine.ext_phasing), rule saglamlik, 3 phases, newly reached population cumulative at the 600 s threshold.",
        "n.feasible": "Source: Implementability (engine.ext_feasible), tf_candidates audit, ownership and instrument fields and the run's cost model.",
        "n.method": "Source: run contract and publish manifest; this deck was generated at {made}.",
    },
}


def T(lang: str, key: str, **params: Any) -> str:
    table = STRINGS.get(lang) or STRINGS["tr"]
    text = table.get(key) or STRINGS["tr"].get(key) or key
    return text.format(**params) if params else text


def section_label(lang: str, name: str) -> str:
    """Display label of a section's internal name (the map section spans one slide per portfolio)."""
    return T(lang, "sec.maps_all" if name == "maps" else f"sec.{name}")


class DeckNotFound(LookupError):
    """Unknown run or solution."""


class DeckInvalid(ValueError):
    """Bad request."""


class DeckUnavailable(RuntimeError):
    """python-pptx or the run store is unavailable."""


def parse_request(run_id: Any, solutions: Any) -> tuple[str, list[str]]:
    try:
        rid, sids, _ = dz.parse_request(run_id, solutions, None)
    except dz.DossierInvalid as exc:
        raise DeckInvalid(scrub_text(exc)) from exc
    return rid, sids


def normalize_lang(lang: Any) -> str:
    try:
        return dz.normalize_lang(lang)
    except dz.DossierInvalid as exc:
        raise DeckInvalid(scrub_text(exc)) from exc


# --------------------------------------------------------------------------- pptx helpers
class _Pptx:
    """Thin layout layer over python-pptx: white 16:9 slides, teal accent, ≥ 14 pt body, ≥ 24 pt titles."""

    W, H = 13.333, 7.5

    def __init__(self, footer: str):
        from pptx import Presentation
        from pptx.util import Inches

        self.prs = Presentation()
        self.prs.slide_width = Inches(self.W)
        self.prs.slide_height = Inches(self.H)
        self.footer = footer
        self.n = 0

    # -------------------------------------------------- primitives
    @staticmethod
    def rgb(hex_: str) -> Any:
        from pptx.dml.color import RGBColor

        return RGBColor.from_string(hex_.lstrip("#").upper())

    def text(self, slide: Any, x: float, y: float, w: float, h: float, paras: list[Any], size: float = 16,
             color: str = INK, bold: bool = False, align: str = "left", anchor: str = "top", fill: str | None = None) -> Any:
        """paras: list of str or (str, {size, color, bold, bullet}) tuples."""
        from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
        from pptx.util import Inches, Pt

        box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = box.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = Inches(0.08)
        tf.margin_top = tf.margin_bottom = Inches(0.04)
        tf.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}[anchor]
        if fill:
            box.fill.solid()
            box.fill.fore_color.rgb = self.rgb(fill)
        for i, item in enumerate(paras):
            txt, opt = (item, {}) if isinstance(item, str) else item
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[opt.get("align", align)]
            if opt.get("space"):
                p.space_before = Pt(opt["space"])
            run = p.add_run()
            run.text = (("• " if opt.get("bullet") else "") + str(txt))
            f = run.font
            f.size = Pt(opt.get("size", size))
            f.bold = bool(opt.get("bold", bold))
            f.color.rgb = self.rgb(opt.get("color", color))
        return box

    def rect(self, slide: Any, x: float, y: float, w: float, h: float, fill: str, line: str | None = None, rounded: bool = False) -> Any:
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.util import Inches, Pt

        shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
                                     Inches(x), Inches(y), Inches(w), Inches(h))
        shp.fill.solid()
        shp.fill.fore_color.rgb = self.rgb(fill)
        if line:
            shp.line.color.rgb = self.rgb(line)
            shp.line.width = Pt(0.75)
        else:
            shp.line.fill.background()
        shp.shadow.inherit = False
        from pptx.oxml.ns import qn

        style = shp._element.find(qn("p:style"))
        if style is not None:  # theme effect reference draws a shadow in some viewers
            shp._element.remove(style)
        if rounded:
            shp.adjustments[0] = 0.08
        return shp

    def slide(self, title: str, notes: str) -> Any:
        """Blank white slide with a teal accent bar, the title and the footer."""
        from pptx.util import Inches  # noqa: F401

        s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self.n += 1
        self.rect(s, 0.0, 0.0, self.W, 0.12, TEAL)
        self.rect(s, 0.55, 0.42, 0.1, 0.62, TEAL_D)
        self.text(s, 0.75, 0.32, 11.9, 0.8, [title], size=28, bold=True, color=INK, anchor="middle")
        self.rect(s, 0.55, 1.18, self.W - 1.1, 0.02, LINE)
        self.text(s, 0.55, 7.0, 10.5, 0.38, [self.footer], size=12, color=MUTED, anchor="middle")
        self.text(s, self.W - 1.55, 7.0, 1.0, 0.38, [str(self.n)], size=12, color=MUTED, align="right", anchor="middle")
        s.notes_slide.notes_text_frame.text = notes
        return s

    def table(self, slide: Any, x: float, y: float, w: float, head: list[str], rows: list[list[str]], widths: list[float],
              size: float = 14, row_h: float = 0.42, num_from: int = 1, title: str | None = None) -> float:
        """Header in teal, banded body rows; returns the bottom edge in inches."""
        from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
        from pptx.util import Inches, Pt

        if title:
            self.text(slide, x, y, w, 0.42, [title], size=16, bold=True, color=TEAL_D)
            y += 0.46
        n_rows = len(rows) + 1
        gt = slide.shapes.add_table(n_rows, len(head), Inches(x), Inches(y), Inches(w), Inches(row_h * n_rows))
        tbl = gt.table
        tbl.first_row = True
        tbl.horz_banding = False
        total = sum(widths)
        for ci, cw in enumerate(widths):
            tbl.columns[ci].width = Inches(w * cw / total)
        for ri in range(n_rows):
            tbl.rows[ri].height = Inches(row_h)
            for ci in range(len(head)):
                cell = tbl.cell(ri, ci)
                value = head[ci] if ri == 0 else (rows[ri - 1][ci] if ci < len(rows[ri - 1]) else "")
                cell.margin_left = cell.margin_right = Inches(0.07)
                cell.margin_top = cell.margin_bottom = Inches(0.03)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                cell.fill.solid()
                cell.fill.fore_color.rgb = self.rgb(TEAL_D if ri == 0 else ("FFFFFF" if ri % 2 else SAND))
                tf = cell.text_frame
                tf.word_wrap = True
                for li, line in enumerate(str(value).split("\n")):
                    p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
                    p.alignment = PP_ALIGN.RIGHT if (ri > 0 and ci >= num_from) else PP_ALIGN.LEFT
                    run = p.add_run()
                    run.text = line
                    run.font.size = Pt(size)
                    run.font.bold = ri == 0
                    run.font.color.rgb = self.rgb("FFFFFF" if ri == 0 else INK)
        return y + row_h * n_rows

    def picture(self, slide: Any, png: bytes, x: float, y: float, w: float, h: float) -> tuple[float, float, float, float]:
        """Fit the image inside the box, keeping its aspect ratio; centred horizontally."""
        from PIL import Image
        from pptx.util import Inches

        with Image.open(io.BytesIO(png)) as im:
            pw, ph = im.size
        scale = min(w / pw, h / ph)
        dw, dh = pw * scale, ph * scale
        dx = x + (w - dw) / 2
        slide.shapes.add_picture(io.BytesIO(png), Inches(dx), Inches(y), Inches(dw), Inches(dh))
        return dx, y, dw, dh

    def kpi(self, slide: Any, x: float, y: float, w: float, h: float, value: str, label: str) -> None:
        self.rect(slide, x, y, w, h, TEAL_BG, rounded=True)
        self.text(slide, x + 0.12, y + 0.1, w - 0.24, h * 0.5, [value], size=28, bold=True, color=TEAL_D, anchor="bottom")
        self.text(slide, x + 0.12, y + h * 0.55, w - 0.24, h * 0.42, [label], size=14, color=INK2)

    def bytes(self) -> bytes:
        buf = io.BytesIO()
        self.prs.save(buf)
        return buf.getvalue()


# --------------------------------------------------------------------------- figures
def _front_png(points: list[tuple[float, float]], marks: list[tuple[str, float, float]], lang: str) -> bytes | None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    dz._mpl_font()
    if not points:
        return None
    fig, ax = plt.subplots(figsize=(7.2, 4.6), dpi=170)
    xs, ys = zip(*points)
    ax.scatter(xs, ys, s=6, c="#b9b0a4", alpha=0.55, linewidths=0, label=T(lang, "front.all", n=len(points)))
    for i, (sid, q, u) in enumerate(marks):
        col = PF_COLORS[i % len(PF_COLORS)]
        ax.scatter([q], [u], s=90, c=col, edgecolors="white", linewidths=1.2, zorder=5, label=sid)
        _label(ax, i, sid, q, u, col)
    ax.set_xlabel(T(lang, "front.x"), fontsize=11)
    ax.set_ylabel(T(lang, "front.y"), fontsize=11)
    ax.tick_params(labelsize=9.5)
    ax.ticklabel_format(style="plain", useOffset=False)
    _thousands(ax, lang)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(fontsize=9.5, frameon=False, loc="upper right")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


LABEL_OFFSETS = ((28, 26), (34, -30), (-62, 30))


def _label(ax: Any, i: int, sid: str, x: float, y: float, col: str) -> None:
    """Staggered labels with leader lines so that portfolios close together stay readable."""
    dx, dy = LABEL_OFFSETS[i % len(LABEL_OFFSETS)]
    ax.annotate(sid, (x, y), xytext=(dx, dy), textcoords="offset points", fontsize=11, color=col, fontweight="bold",
                ha="left" if dx > 0 else "right", va="center",
                arrowprops={"arrowstyle": "-", "color": col, "lw": 0.9, "shrinkA": 0, "shrinkB": 4})


def _thousands(ax: Any, lang: str) -> None:
    from matplotlib.ticker import FuncFormatter

    def f(v: float, _pos: Any) -> str:
        return dz.fmt(v, 0, lang)
    ax.xaxis.set_major_formatter(FuncFormatter(f))
    ax.yaxis.set_major_formatter(FuncFormatter(f))


def _budget_png(levels: list[float], values: list[float | None], cap: float | None, marks: list[tuple[str, float, float]],
                lang: str) -> bytes | None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    dz._mpl_font()
    pts = [(b, v) for b, v in zip(levels, values) if v is not None]
    if not pts:
        return None
    fig, ax = plt.subplots(figsize=(7.4, 4.4), dpi=170)
    bx, by = zip(*pts)
    ax.step(bx, by, where="post", color="#" + TEAL_D, lw=2.0, label=T(lang, "bud.curve"))
    if cap:
        ax.axvline(cap, color="#" + MUTED, lw=1.0, ls="--")
        ax.annotate(T(lang, "bud.cap"), (cap, max(by)), xytext=(-5, 0), textcoords="offset points", ha="right", va="top",
                    fontsize=9.5, color="#" + MUTED, rotation=90)
    for i, (sid, q, u) in enumerate(marks):
        col = PF_COLORS[i % len(PF_COLORS)]
        ax.scatter([q], [u], s=80, c=col, edgecolors="white", linewidths=1.2, zorder=5)
        _label(ax, i, sid, q, u, col)
    ax.set_xlabel(T(lang, "bud.x"), fontsize=11)
    ax.set_ylabel(T(lang, "bud.y"), fontsize=11)
    ax.tick_params(labelsize=9.5)
    _thousands(ax, lang)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(fontsize=9.5, frameon=False, loc="lower left")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


# --------------------------------------------------------------------------- engine
class DeckEngine:
    """Collects slide content through the shared engines and writes one .pptx per request key."""

    def __init__(self, store: Any, *, dossier: Callable[[], Any], cockpit: Callable[[], Any], feasible: Callable[[], Any]):
        self.store = store
        self.dossier, self.cockpit, self.feasible = dossier, cockpit, feasible
        self._cache: OrderedDict[tuple, tuple[bytes, dict[str, Any]]] = OrderedDict()
        self._lock = threading.RLock()
        self.last_timings: dict[str, Any] = {}

    @staticmethod
    def available() -> bool:
        try:
            import pptx  # noqa: F401
        except ImportError:
            return False
        return True

    def resolve(self, run_id: str, sids: list[str]) -> Any:
        try:
            return self.dossier().resolve(run_id, sids)
        except dz.DossierNotFound as exc:
            raise DeckNotFound(scrub_text(exc)) from exc
        except dz.DossierUnavailable as exc:
            raise DeckUnavailable(scrub_text(exc)) from exc

    def build(self, run_id: str, sids: list[str], lang: str) -> tuple[bytes, dict[str, Any]]:
        if not self.available():
            raise DeckUnavailable("python-pptx kurulu değil.")
        run = self.resolve(run_id, sids)
        key = (run.run_id, run.entry.get("contract_sha256"), tuple(sids), lang)
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return hit[0], {**hit[1], "cached": True}
        t0 = time.perf_counter()
        ctx = dz._Ctx(self.dossier(), run, sids, lang)
        made = datetime.now(timezone.utc)
        deck = _Pptx(T(lang, "footer", run=run.run_id))
        failed: list[dict[str, str]] = []
        ctx.deck_made, ctx.deck_failed = made, failed
        for name in SECTIONS:
            self._section(deck, ctx, name, failed)
        body = deck.bytes()
        meta = {"total_s": round(time.perf_counter() - t0, 2), "slides": deck.n, "failed_sections": failed, "cached": False}
        self.last_timings = meta
        if not failed:
            with self._lock:
                self._cache[key] = (body, meta)
                while len(self._cache) > CACHE_SIZE:
                    self._cache.popitem(last=False)
        return body, meta

    def _section(self, deck: _Pptx, ctx: Any, name: str, failed: list[dict[str, str]]) -> None:
        lang = ctx.lang
        try:
            getattr(self, f"_slide_{name}")(deck, ctx)
        except Exception as exc:  # noqa: BLE001 - one slide must not take the deck down
            # scrubbed: an absolute local path or a forbidden name never reaches the slide, notes or metadata
            reason = scrub_text((str(exc) or type(exc).__name__).strip())
            failed.append({"section": name, "reason": reason})
            title = T(lang, "deck.title") if name == "title" else section_label(lang, name)
            s = deck.slide(title, T(lang, "failed_notes", reason=reason))
            deck.text(s, 0.75, 1.5, 11.8, 1.2, [T(lang, "failed", reason=reason)], size=18, color=WARN)

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _mode_key(ctx: Any) -> str:
        return "afet" if ctx.mode == "emergency" else "gundelik"

    @staticmethod
    def _objectives(ctx: Any, sid: str) -> dict[str, float | None]:
        vals = ctx.solution(sid).get("objective_values") or {}
        return {k: dz._f(v) for k, v in vals.items()}

    @staticmethod
    def _kinds(ctx: Any, sid: str) -> tuple[int, int]:
        kinds = [i.get("kind") for i in ctx.solution(sid).get("selected_interventions") or []]
        return kinds.count("create"), kinds.count("upgrade")

    def _raw_contract(self, run: Any) -> dict[str, Any] | None:
        try:
            path = self.store.published_dir / run.entry["contract_path"]
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError, AttributeError):
            return None
        return raw if isinstance(raw, dict) else None

    # ------------------------------------------------------------------ slides
    def _slide_title(self, deck: _Pptx, ctx: Any) -> None:
        lang, run = ctx.lang, ctx.run
        made = ctx.deck_made
        s = deck.prs.slides.add_slide(deck.prs.slide_layouts[6])
        deck.n += 1
        deck.rect(s, 0.0, 0.0, deck.W, 0.12, TEAL)
        deck.rect(s, 0.0, 0.12, 0.38, deck.H - 0.12, TEAL_D)
        deck.text(s, 1.0, 1.25, 11.3, 1.1, [T(lang, "deck.title")], size=40, bold=True, color=INK)
        deck.text(s, 1.0, 2.35, 11.3, 0.6, [T(lang, "deck.subtitle", mode=T(lang, f"mode.{ctx.mode}"), n=len(ctx.sids))],
                  size=22, color=TEAL_D)
        deck.text(s, 1.0, 3.2, 11.3, 1.4, [
            (T(lang, "title.run", run=run.run_id), {"size": 16, "color": INK2}),
            (T(lang, "title.solutions", list=" · ".join(ctx.sids)), {"size": 16, "color": INK2, "space": 4}),
            (T(lang, "title.date", date=made.strftime("%Y-%m-%d")), {"size": 16, "color": INK2, "space": 4}),
        ])
        deck.rect(s, 1.0, 5.05, 11.3, 1.25, TEAL_BG, rounded=True)
        deck.text(s, 1.2, 5.12, 10.9, 1.1, [T(lang, "claim")], size=16, color=INK, anchor="middle")
        deck.text(s, 1.0, 6.85, 11.3, 0.4, ["PARETİZ"], size=14, bold=True, color=TEAL_D)
        sha = run.entry.get("contract_sha256") or T(lang, "eq.na")
        s.notes_slide.notes_text_frame.text = T(lang, "n.title", run=run.run_id, sha=sha, list=", ".join(ctx.sids))

    def _slide_status_quo(self, deck: _Pptx, ctx: Any) -> None:
        lang = ctx.lang
        cockpit = self.cockpit()
        try:
            res = cockpit.summary(self._mode_key(ctx), ctx.run.run_id, None)
        except Exception:  # noqa: BLE001 - non-assembled runs: read the mode's status quo
            res = cockpit.summary(self._mode_key(ctx), None, None)
        tiles = res.get("tiles") or {}
        st = (tiles.get("sq_standards") or {}).get("data") or {}
        sv = (tiles.get("sq_service") or {}).get("data") or {}
        if not st and not sv:
            reasons = "; ".join(str((tiles.get(k) or {}).get("reason") or "") for k in ("sq_standards", "sq_service")).strip("; ")
            raise RuntimeError(reasons or T(lang, "eq.na"))
        na = T(lang, "eq.na")
        cards = [
            (dz.fmt(st.get("pop"), 0, lang), T(lang, "sq.pop")),
            (dz.fmt(st.get("park_count"), 0, lang), T(lang, "sq.parks")),
            (dz.fmt(st.get("m2_per_person"), 2, lang) + " m²" if st.get("m2_per_person") is not None else na,
             T(lang, "sq.m2", std=dz.fmt(st.get("standard_m2"), 0, lang))),
            (T(lang, "sq.of", a=dz.fmt(st.get("mahalle_failing"), 0, lang), b=dz.fmt(st.get("mahalle_count"), 0, lang)),
             T(lang, "sq.failing")),
            (dz.pct(st.get("walk_5m_share"), lang), T(lang, "sq.walk5")),
            (dz.pct(sv.get("served_share"), lang), T(lang, "sq.served") + f" ({dz.fmt(sv.get('served'), 0, lang)})"),
            (dz.fmt(sv.get("gini_share"), 3, lang), T(lang, "sq.gini")),
            (T(lang, "sq.sec", v=dz.fmt(sv.get("mean_time_s"), 0, lang)), T(lang, "sq.time")),
        ]
        s = deck.slide(T(lang, "sec.status_quo"), T(lang, "n.status_quo"))
        cw, ch, gx, gy = 2.88, 2.05, 0.2, 0.25
        for i, (value, label) in enumerate(cards):
            r, c = divmod(i, 4)
            deck.kpi(s, 0.6 + c * (cw + gx), 1.5 + r * (ch + gy), cw, ch, value, label)
        deck.text(s, 0.6, 6.15, 12.1, 0.6, [T(lang, "sq.note")], size=16, color=INK2)

    def _slide_front(self, deck: _Pptx, ctx: Any) -> None:
        lang, run = ctx.lang, ctx.run
        sols = run.contract["pareto_front"]["solutions"]
        pts = []
        for sol in sols:
            ov = sol.get("objective_values") or {}
            q, u = dz._f(ov.get("Q")), dz._f(ov.get("U"))
            if q is not None and u is not None:
                pts.append((q, u))
        marks = []
        for sid in ctx.sids:
            o = self._objectives(ctx, sid)
            if o.get("Q") is not None and o.get("U") is not None:
                marks.append((sid, o["Q"], o["U"]))
        png = _front_png(pts, marks, lang)
        explorer = self.dossier().explorer()
        meta = explorer.objective_meta(run)
        positions = {sid: {p["key"]: p for p in explorer.front_position(run, ctx.solution(sid)["objective_values"])} for sid in ctx.sids}
        units = {"weighted_persons": "ağ. kişi" if lang == "tr" else "w. persons", "seconds": "sn" if lang == "tr" else "s",
                 "relative_proxy_only": "göreli" if lang == "tr" else "relative"}
        rows = []
        for m in meta:
            key = m["key"]
            unit = str(m.get("unit_key") or "").replace("unit.", "")
            label = f"{m.get('symbol') or key} ({units.get(unit, m.get('unit') or '')})"
            cells = []
            for sid in ctx.sids:
                p = positions[sid].get(key) or {}
                share = dz.pct_num(p.get("share_at_or_below"))
                cells.append(dz.fmt(p.get("value"), 1 if key in ("C", "R") else 0, lang) + (f" ({'%' if lang == 'tr' else ''}{share}{'%' if lang == 'en' else ''})" if share is not None else ""))
            anyp = next(iter(positions.values())).get(key) or {}
            dg = 1 if key in ("C", "R") else 0
            rows.append([label] + cells + [f"{dz.fmt(anyp.get('front_min'), dg, lang)} – {dz.fmt(anyp.get('front_max'), dg, lang)}"])
        rows.append([T(lang, "front.row.n")] + [f"{self._kinds(ctx, sid)[0]} / {self._kinds(ctx, sid)[1]}" for sid in ctx.sids] + [""])
        s = deck.slide(T(lang, "sec.front"), T(lang, "n.front"))
        if png:
            deck.picture(s, png, 0.4, 1.4, 5.95, 5.3)
        n = len(ctx.sids)
        deck.table(s, 6.5, 1.5, 6.4, [T(lang, "front.col.obj")] + list(ctx.sids) + [T(lang, "front.col.range")], rows,
                   [1.75] + [1.8] * n + [2.0], size=14, row_h=0.62)
        deck.text(s, 6.5, 6.05, 6.4, 0.8, [T(lang, "front.note", n=dz.fmt(len(sols), 0, lang))], size=14, color=MUTED)

    def _slide_maps(self, deck: _Pptx, ctx: Any) -> None:
        lang = ctx.lang
        d = self.dossier()
        frame = d.explorer()._candidates()
        if frame is None:
            raise RuntimeError("tf_candidates.parquet okunamadı")
        districts = d.districts()
        sets = {sid: set(ctx.ids(sid)) for sid in ctx.sids}
        for sid in ctx.sids:
            others = set().union(*(sets[o] for o in ctx.sids if o != sid)) if len(ctx.sids) > 1 else set()
            png = dz._portfolio_map_png(frame, districts, ctx.ids(sid), others, lang)
            nc, nu = self._kinds(ctx, sid)
            o = self._objectives(ctx, sid)
            s = deck.slide(T(lang, "sec.maps", sid=sid), T(lang, "n.map"))
            if png:
                deck.picture(s, png, 0.45, 1.35, 8.75, 5.55)
            else:
                deck.text(s, 0.6, 1.6, 8.4, 1.0, [T(lang, "map.none")], size=18, color=WARN)
            lines: list[Any] = [
                (T(lang, "map.counts", nc=nc, nu=nu), {"size": 20, "bold": True, "color": TEAL_D}),
                (T(lang, "map.q", q=dz.fmt(o.get("Q"), 0, lang)), {"size": 16, "space": 10}),
                (T(lang, "map.u", u=dz.fmt(o.get("U"), 0, lang)), {"size": 16, "space": 6}),
                (T(lang, "map.c", c=dz.fmt(o.get("C"), 1, lang), r=dz.fmt(o.get("R"), 1, lang)), {"size": 16, "space": 6}),
            ]
            if len(ctx.sids) > 1:
                shared = len(sets[sid] & others)
                lines += [(T(lang, "map.shared", n=shared), {"size": 16, "space": 10}),
                          (T(lang, "map.only", n=len(sets[sid]) - shared), {"size": 16, "space": 6})]
            lines.append((T(lang, "map.crs"), {"size": 14, "color": MUTED, "space": 14}))
            deck.text(s, 9.35, 1.55, 3.6, 5.2, lines, size=16)

    def _slide_robustness(self, deck: _Pptx, ctx: Any) -> None:
        lang = ctx.lang
        m = ctx.robust_matrix()
        by_id = m["by_id"]
        rows = []
        for cls in ("kararli", "kosullu", "nadir", "veri_yok"):
            row = [dz.T(lang, f"cls.{cls}")]
            for sid in ctx.sids:
                ids = ctx.ids(sid)
                cnt = sum(1 for c in ids if (by_id.get(c) or {}).get("class", "veri_yok") == cls)
                row.append(f"{cnt} ({dz.pct(cnt / len(ids), lang)})" if ids else T(lang, "eq.na"))
            rows.append(row)
        member: dict[str, list[str]] = {}
        for sid in ctx.sids:
            for c in ctx.ids(sid):
                member.setdefault(c, []).append(sid)
        cand = [by_id[c] for c in member if c in by_id and by_id[c].get("mean_share") is not None]
        cand.sort(key=lambda r: (-r["mean_share"], r["candidate_id"]))
        top = cand[:TOP_CANDIDATES]
        trows = [[r["candidate_id"], dz.district_name(r.get("district")) or str(r.get("district") or T(lang, "eq.na")),
                  dz.T(lang, f"cls.{r.get('class') or 'veri_yok'}"), dz.fmt(r.get("mean_share"), 2, lang),
                  T(lang, "rob.all") if len(member[r["candidate_id"]]) == len(ctx.sids) else " · ".join(member[r["candidate_id"]])]
                 for r in top]
        s = deck.slide(T(lang, "sec.robustness"), T(lang, "n.robustness", run=m.get("assembled_run_id")))
        n = len(ctx.sids)
        deck.table(s, 0.6, 1.45, 5.0, [T(lang, "rob.col.class")] + list(ctx.sids), rows, [1.9] + [1.4] * n, row_h=0.5)
        if trows:
            deck.table(s, 5.95, 1.45, 6.95, [T(lang, "rob.col.cand"), T(lang, "rob.col.district"), T(lang, "rob.col.class"),
                                             T(lang, "rob.col.share"), T(lang, "rob.col.in")], trows,
                       [1.3, 1.3, 1.35, 1.05, 1.95], row_h=0.48, num_from=3, title=T(lang, "rob.top"))
        scen = m.get("scenarios") or []
        deck.text(s, 0.6, 6.15, 12.1, 0.6, [T(lang, "rob.note", k=len(scen), thr=dz.fmt(dz.ROBUST_THRESHOLD, 2, lang))],
                  size=14, color=MUTED)

    def _slide_equity(self, deck: _Pptx, ctx: Any) -> None:
        lang = ctx.lang
        eq = self.dossier().equity()
        na = T(lang, "eq.na")
        summaries: dict[str, Any] = {}
        for sid in ctx.sids:
            if eq.allocation_path(ctx.run, ctx.solution(sid)) is None:
                continue
            summaries[sid] = eq.summary(ctx.run.run_id, sid)
        s = deck.slide(T(lang, "sec.equity"), T(lang, "n.equity", list=", ".join(summaries) or na))
        if not summaries:
            deck.text(s, 0.75, 1.6, 11.8, 1.6, [T(lang, "eq.none")], size=18, color=INK2)
            return
        first = next(iter(summaries.values()))
        tb = first["totals"]["before"]
        db = first["distribution"]["before"]["served_share"]

        def col(sid: str) -> list[str]:
            if sid not in summaries:
                return [na] * 6
            sm = summaries[sid]
            ta, tot = sm["totals"]["after"], sm["totals"]
            da = sm["distribution"]["after"]["served_share"]
            net = dz._f(tot.get("net_served"))
            return [dz.fmt(ta.get("served"), 0, lang), dz.pct(ta.get("served_share"), lang), dz.fmt(tot.get("newly_served"), 0, lang),
                    na if net is None else ("+" if net >= 0 else "") + dz.fmt(net, 0, lang), dz.fmt(da.get("gini"), 3, lang),
                    dz.fmt(sm.get("concentration_index"), 3, lang)]
        labels = [T(lang, "eq.served"), T(lang, "eq.share"), T(lang, "eq.newly"), T(lang, "eq.net"), T(lang, "eq.gini"), T(lang, "eq.ci")]
        before = [dz.fmt(tb.get("served"), 0, lang), dz.pct(tb.get("served_share"), lang), "—", "—", dz.fmt(db.get("gini"), 3, lang), "—"]
        cols = {sid: col(sid) for sid in ctx.sids}
        rows = [[labels[i], before[i]] + [cols[sid][i] for sid in ctx.sids] for i in range(len(labels))]
        n = len(ctx.sids)
        deck.table(s, 0.6, 1.5, 6.9, [T(lang, "eq.col.metric"), "S0000"] + list(ctx.sids), rows, [2.4, 1.3] + [1.3] * n, row_h=0.55)
        sid0 = next(iter(summaries))
        png = dz._quintile_png(summaries[sid0].get("quintiles") or [], lang)
        if png:
            deck.text(s, 7.75, 1.45, 5.2, 0.5, [T(lang, "eq.chart", sid=sid0)], size=16, bold=True, color=TEAL_D)
            deck.picture(s, png, 7.75, 2.0, 5.2, 3.9)

    def _slide_budget(self, deck: _Pptx, ctx: Any) -> None:
        from engine import ext_budget as eb

        lang, run = ctx.lang, ctx.run
        front = eb.budget_front(run.contract, self._raw_contract(run), run.run_id)
        cv = eb.curve(front, BUDGET_STEPS)
        series = cv["series"].get("U") or {}
        marks, rows = [], []
        na = T(lang, "eq.na")
        for sid in ctx.sids:
            o = self._objectives(ctx, sid)
            q, u = o.get("Q"), o.get("U")
            if q is None or u is None:
                rows.append([sid, na, na, na])
                continue
            marks.append((sid, q, u))
            a, asid = front.attain("U", q)
            share = q / front.q_max if front.q_max > 0 else None
            rows.append([sid, f"{dz.fmt(q, 0, lang)}\n({dz.pct(share, lang)})", dz.fmt(u, 0, lang),
                         f"{dz.fmt(a, 0, lang)}\n({asid or na})"])
        png = _budget_png(cv["levels"], series.get("values") or [], front.budget_cap, marks, lang)
        s = deck.slide(T(lang, "sec.budget"), T(lang, "n.budget"))
        if png:
            deck.picture(s, png, 0.4, 1.4, 6.85, 4.6)
        bottom = deck.table(s, 7.45, 1.5, 5.45, [T(lang, "bud.col.pf"), T(lang, "bud.col.q"), T(lang, "bud.col.u"), T(lang, "bud.col.a")],
                            rows, [1.0, 1.55, 1.25, 1.65], row_h=0.8)
        deck.text(s, 7.45, bottom + 0.2, 5.45, 1.2, [T(lang, "bud.note")], size=14, color=MUTED)

    def _slide_phasing(self, deck: _Pptx, ctx: Any) -> None:
        lang = ctx.lang
        engine = self.dossier().phasing()
        rows = []
        for sid in ctx.sids:
            plan = engine.plan(run_id=ctx.run.run_id, solution_id=sid, rule=dz.PHASING_RULE, n_phases=dz.PHASING_PHASES,
                               include_geojson=False)
            for ph in plan["phases"]:
                by_thr = {x["threshold_s"]: x for x in ph.get("cumulative_totals") or []}
                pop = (by_thr.get(dz.PHASING_THRESHOLD_S) or {}).get("pop_new")
                label = ph.get("label_en" if lang == "en" else "label_tr") or str(ph.get("phase"))
                rows.append([sid if ph.get("phase") == 1 else "", label + (T(lang, "ph.overrun") if ph.get("overrun") else ""),
                             f"{ph.get('n_candidates', 0)} ({ph.get('n_create', 0)} / {ph.get('n_upgrade', 0)})",
                             dz.fmt(ph.get("phase_cost"), 0, lang), dz.fmt(ph.get("cumulative_cost"), 0, lang), dz.fmt(pop, 0, lang)])
        s = deck.slide(T(lang, "sec.phasing"), T(lang, "n.phasing"))
        row_h = 0.42 if len(rows) <= 9 else 0.36
        bottom = deck.table(s, 0.6, 1.45, 12.1, [T(lang, "ph.col.pf"), T(lang, "ph.col.phase"), T(lang, "ph.col.n"), T(lang, "ph.col.cost"),
                                                 T(lang, "ph.col.cum"), T(lang, "ph.col.pop")], rows,
                            [1.3, 1.8, 1.8, 1.9, 1.9, 2.4], row_h=row_h, num_from=2)
        deck.text(s, 0.6, min(bottom + 0.15, 6.3), 12.1, 0.5, [T(lang, "ph.note")], size=14, color=MUTED)

    def _slide_feasible(self, deck: _Pptx, ctx: Any) -> None:
        lang = ctx.lang
        fe = self.feasible()
        res = {sid: fe.portfolio(ctx.run.run_id, sid) for sid in ctx.sids}
        rows = []
        for cls in ("review", "process", "verify", "public"):
            row = [T(lang, f"fe.{cls}")]
            for sid in ctx.sids:
                by = {b["value"]: b for b in res[sid].get("by_class") or []}
                n_all = (res[sid].get("totals") or {}).get("n_candidates") or 0
                cnt = (by.get(cls) or {}).get("n", 0)
                row.append(f"{cnt} ({dz.pct(cnt / n_all, lang)})" if n_all else T(lang, "eq.na"))
            rows.append(row)
        rows.append([T(lang, "fe.list")] + [str(len(res[sid].get("risk_list") or [])) for sid in ctx.sids])
        rows.append([T(lang, "fe.acq")] + [dz.pct((res[sid].get("totals") or {}).get("share_cost_acquisition"), lang) for sid in ctx.sids])
        s = deck.slide(T(lang, "sec.feasible"), T(lang, "n.feasible"))
        n = len(ctx.sids)
        bottom = deck.table(s, 0.6, 1.5, 4.6 + 2.0 * n, [T(lang, "fe.col.class")] + list(ctx.sids), rows, [4.6] + [2.0] * n,
                            row_h=0.55)
        deck.text(s, 0.6, bottom + 0.25, 12.1, 0.7, [T(lang, "fe.note")], size=14, color=MUTED)

    def _slide_method(self, deck: _Pptx, ctx: Any) -> None:
        lang, run = ctx.lang, ctx.run
        made, failed = ctx.deck_made, ctx.deck_failed
        s = deck.slide(T(lang, "sec.method"), T(lang, "n.method", made=made.isoformat(timespec="seconds")))
        deck.text(s, 0.6, 1.45, 12.1, 2.9, [(T(lang, f"me.{i}"), {"bullet": True, "size": 16, "space": 6 if i > 1 else 0})
                                            for i in range(1, 6)], size=16)
        deck.text(s, 0.6, 3.95, 12.1, 0.45, [T(lang, "me.prov")], size=16, bold=True, color=TEAL_D)
        failed_txt = ", ".join(section_label(lang, f["section"]) for f in failed) or T(lang, "me.none")
        rows = [[T(lang, "me.run"), run.run_id],
                [T(lang, "me.sha"), run.entry.get("contract_sha256") or T(lang, "eq.na")],
                [T(lang, "me.mode"), T(lang, f"mode.{ctx.mode}")],
                [T(lang, "me.made"), made.strftime("%Y-%m-%d %H:%M UTC")],
                [T(lang, "me.failed"), failed_txt]]
        deck.text(s, 0.6, 4.4, 12.1, 2.4, [(f"{k}: {v}", {"size": 14, "color": INK2, "space": 2}) for k, v in rows], size=14)
