"""A4 "Portföy Karnesi" (portfolio scorecard) PDF, Turkish by default or English, for one Pareto portfolio of a published paretiz_core run.

Pattern: DİRİ ``platform/app/scorecard.py`` (ReportLab + matplotlib, Turkish-capable
TrueType font). Page 1 is the decision sheet (status, map, objectives against the
front's range, parallel-coordinates position). Page 2 is the evidence sheet
(interventions with audit class, ownership evidence, implementation instrument and
scenario flags, allocation summary, provenance and the claim boundary). All text
comes from the shared TR/EN string table (``static/i18n.json`` via ``engine.i18n``). Nothing is ranked or
recommended: the portfolio is one member of a Pareto set.
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from reportlab.lib import colors  # noqa: E402

from . import i18n  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    HRFlowable, Image, KeepInFrame, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

INK = colors.HexColor("#2d2925")
TEAL = colors.HexColor("#14756a")
TERRA = colors.HexColor("#c96e52")
MUTED = colors.HexColor("#6f665c")
RULE = colors.HexColor("#e3d7c6")
SAND = colors.HexColor("#f7f3ec")

CLAIM_KEYS = ("sc.claim.cost", "sc.claim.no_best", "sc.claim.ownership", "sc.claim.instrument", "sc.claim.disaster", "sc.claim.access")


def claim_boundary(lang: str = "tr") -> list[str]:
    return [i18n.t(lang, key) for key in CLAIM_KEYS]


CLAIM_BOUNDARY = claim_boundary("tr")

_FONT_CANDIDATES = (
    (r"C:\Windows\Fonts\DejaVuSans.ttf", r"C:\Windows\Fonts\DejaVuSans-Bold.ttf"),
    (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
)
_FONTS: tuple[str, str] | None = None


def _fonts() -> tuple[str, str]:
    """Register a Turkish-capable TrueType pair once (WinAnsi Helvetica has no ğ/ş/ı/İ)."""
    global _FONTS
    if _FONTS is not None:
        return _FONTS
    for regular, bold in _FONT_CANDIDATES:
        if Path(regular).exists() and Path(bold).exists():
            try:
                pdfmetrics.registerFont(TTFont("ParetizTR", regular))
                pdfmetrics.registerFont(TTFont("ParetizTR-Bold", bold))
                _FONTS = ("ParetizTR", "ParetizTR-Bold")
                return _FONTS
            except Exception:  # pragma: no cover - broken font file
                continue
    _FONTS = ("Helvetica", "Helvetica-Bold")
    return _FONTS


def fmt(value: Any, digits: int = 2, lang: str = "tr") -> str:
    """Locale number text (TR 1.234,5 · EN 1,234.5); missing values read "Veri yok"/"No data", never 0."""
    en = i18n.normalize_lang(lang) == "en"
    if value is None:
        return i18n.t(lang, "common.no_data")
    if isinstance(value, bool):
        return i18n.t(lang, "common.yes" if value else "common.no")
    if isinstance(value, (int, float)):
        if value != 0 and abs(value) < 1e-3:
            mantissa, exponent = f"{value:.3e}".split("e")
            return f"{mantissa if en else mantissa.replace('.', ',')}×10^{int(exponent)}"
        text = f"{value:,.{digits}f}"
        decimal = "." if en else ","
        if not en:
            text = text.replace(",", "§").replace(".", ",").replace("§", ".")
        return text.rstrip("0").rstrip(decimal) if decimal in text else text
    return str(value)


def pct(value: Any, lang: str = "tr") -> str:
    if value is None:
        return i18n.t(lang, "common.no_data")
    number = round(100 * float(value))
    return f"{number}%" if i18n.normalize_lang(lang) == "en" else f"%{number}"


def _items(lang: str, items: list[dict[str, Any]] | None, fallback: list[str] | None) -> list[str]:
    """Render structured {key, params} items (or raw text) from the API in ``lang``."""
    if items:
        return [i18n.t(lang, item["key"], **(item.get("params") or {})) if item.get("key") else str(item.get("text", "")) for item in items]
    return list(fallback or [])


def _map_png(portfolio: dict[str, Any], frequency: dict[str, Any] | None, lang: str = "tr") -> io.BytesIO | None:
    """Selected sites over the run's candidate pool and facility loads, drawn in EPSG:5253."""
    import geopandas as gpd
    from shapely.geometry import shape

    def frame(collection: dict[str, Any] | None) -> Any:
        feats = (collection or {}).get("features") or []
        if not feats:
            return None
        return gpd.GeoDataFrame([f["properties"] for f in feats], geometry=[shape(f["geometry"]) for f in feats], crs="EPSG:4326").to_crs(epsg=5253)

    sites = frame(portfolio.get("sites"))
    pool = frame((frequency or {}).get("sites"))
    facilities = frame(portfolio.get("facilities"))
    layers = [g for g in (pool, sites, facilities) if g is not None and len(g)]
    if not layers:
        return None
    fig, ax = plt.subplots(figsize=(6.8, 4.6), dpi=170)
    ax.set_facecolor("#f7f3ec")
    if pool is not None and len(pool):
        pool.plot(ax=ax, color="#d9cfc0", edgecolor="#b8ab98", linewidth=0.3)
    if facilities is not None and len(facilities):
        flows = facilities["flow"].astype(float)
        sizes = 8 + 120 * (flows / flows.max()) if flows.max() > 0 else 10
        colors_ = facilities["kind"].map({"existing": "#6f665c", "create": "#14756a", "upgrade": "#c96e52"}).fillna("#6f665c")
        facilities.plot(ax=ax, markersize=sizes, color=colors_, alpha=0.55, edgecolor="white", linewidth=0.4, zorder=3)
    if sites is not None and len(sites):
        for kind, color in (("create", "#14756a"), ("upgrade", "#c96e52")):
            part = sites[sites["kind"] == kind]
            if len(part):
                part.plot(ax=ax, facecolor=color, edgecolor="#2d2925", linewidth=0.6, alpha=0.9, zorder=4)
    xmin, ymin, xmax, ymax = gpd.GeoSeries(
        [g.geometry.union_all() for g in layers], crs="EPSG:5253").total_bounds
    pad = max(xmax - xmin, ymax - ymin) * 0.06 + 50
    ax.set_xlim(xmin - pad, xmax + pad)
    ax.set_ylim(ymin - pad, ymax + pad)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_color("#e3d7c6")
    # scale bar (rounded) and north arrow — EPSG:5253 metres
    span = (xmax - xmin + 2 * pad)
    nice = next(v for v in (100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000) if v >= span / 6)
    x0, y0 = xmin - pad * 0.4, ymin - pad * 0.55
    ax.plot([x0, x0 + nice], [y0, y0], color="#2d2925", linewidth=2.2, solid_capstyle="butt", zorder=6)
    ax.text(x0 + nice / 2, y0 + pad * 0.18, f"{nice:,} m".replace(",", "," if lang == "en" else "."), ha="center", va="bottom", fontsize=7, color="#2d2925")
    ax.annotate(i18n.t(lang, "sc.map.north"), xy=(0.95, 0.94), xytext=(0.95, 0.80), xycoords="axes fraction", ha="center", fontsize=8, fontweight="bold",
                arrowprops={"arrowstyle": "-|>", "color": "#2d2925", "lw": 1.2})
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    handles = [Patch(facecolor="#14756a", edgecolor="#2d2925", label=i18n.t(lang, "sc.map.create")),
               Patch(facecolor="#c96e52", edgecolor="#2d2925", label=i18n.t(lang, "sc.map.upgrade")),
               Patch(facecolor="#d9cfc0", edgecolor="#b8ab98", label=i18n.t(lang, "sc.map.pool")),
               Line2D([], [], marker="o", linestyle="", color="#6f665c", alpha=0.55, label=i18n.t(lang, "sc.map.load"))]
    ax.legend(handles=handles, loc="lower right", fontsize=6.5, frameon=True, facecolor="white", edgecolor="#e3d7c6")
    ax.set_title("EPSG:5253 · TUREF/TM27", fontsize=7, color="#6f665c", loc="left")
    buffer = io.BytesIO()
    fig.tight_layout(pad=0.4)
    fig.savefig(buffer, format="png")
    plt.close(fig)
    buffer.seek(0)
    return buffer


def _parallel_png(front: dict[str, Any], solution_id: str, lang: str = "tr") -> io.BytesIO | None:
    keys = [o["key"] for o in front["objectives"]]
    symbols = [o["symbol"] for o in front["objectives"]]
    rows = [s for s in front["solutions"] if all(v is not None for v in s["v"])]
    if not rows:
        return None
    mins = [min(r["v"][i] for r in rows) for i in range(len(keys))]
    maxs = [max(r["v"][i] for r in rows) for i in range(len(keys))]
    norm = lambda r: [((r["v"][i] - mins[i]) / (maxs[i] - mins[i])) if maxs[i] > mins[i] else 0.5 for i in range(len(keys))]  # noqa: E731
    fig, ax = plt.subplots(figsize=(6.8, 2.2), dpi=170)
    xs = list(range(len(keys)))
    for r in rows:
        ax.plot(xs, norm(r), color="#b8ab98", alpha=0.25 if len(rows) > 60 else 0.45, linewidth=0.6)
    chosen = next((r for r in rows if r["id"] == solution_id), None)
    if chosen:
        ax.plot(xs, norm(chosen), color="#14756a", linewidth=2.2, marker="o", markersize=3.5, zorder=5)
    ax.set_xticks(xs, [f"{s}\n(min {fmt(mins[i], 1, lang)} · max {fmt(maxs[i], 1, lang)})" for i, s in enumerate(symbols)], fontsize=6.5)
    ax.set_yticks([0, 1], [i18n.t(lang, "sc.par.low"), i18n.t(lang, "sc.par.high")], fontsize=6.5)
    ax.set_ylim(-0.05, 1.05)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.set_title(i18n.t(lang, "sc.par.title"), fontsize=7, color="#6f665c", loc="left")
    buffer = io.BytesIO()
    fig.tight_layout(pad=0.4)
    fig.savefig(buffer, format="png")
    plt.close(fig)
    buffer.seek(0)
    return buffer


def build_portfolio_scorecard(portfolio: dict[str, Any], front: dict[str, Any], frequency: dict[str, Any] | None,
                              provenance: dict[str, Any], lang: str = "tr") -> bytes:
    lang = i18n.normalize_lang(lang)
    T = lambda key, **params: i18n.t(lang, key, **params)  # noqa: E731
    na = T("common.no_data")
    body, bold = _fonts()
    styles = {
        "title": ParagraphStyle("t", fontName=bold, fontSize=16, leading=19, textColor=INK),
        "sub": ParagraphStyle("s", fontName=body, fontSize=8.5, leading=11, textColor=MUTED),
        "h": ParagraphStyle("h", fontName=bold, fontSize=10.5, leading=13, textColor=TEAL, spaceBefore=6, spaceAfter=3),
        "p": ParagraphStyle("p", fontName=body, fontSize=8.3, leading=11, textColor=INK),
        "small": ParagraphStyle("sm", fontName=body, fontSize=7, leading=9, textColor=INK),
        "cell": ParagraphStyle("c", fontName=body, fontSize=6.3, leading=7.6, textColor=INK),
        "head": ParagraphStyle("hc", fontName=bold, fontSize=6.3, leading=7.6, textColor=INK),
        "warn": ParagraphStyle("w", fontName=bold, fontSize=9, leading=12, textColor=colors.white),
    }
    ready = bool(portfolio["readiness"]["research_result_ready"])
    reasons = _items(lang, portfolio["readiness"].get("reason_items"), portfolio["readiness"].get("reasons"))
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=13 * mm,
                            title=T("sc.doc_title", solution=portfolio["solution_id"]), author="PARETİZ",
                            lang="en-GB" if lang == "en" else "tr-TR")
    story: list[Any] = []
    story.append(Paragraph(xml_escape(T("sc.title")), styles["title"]))
    story.append(Paragraph(xml_escape(T("sc.subtitle", run=portfolio["run_id"], solution=portfolio["solution_id"], seed=portfolio.get("seed"))
                                      + " · " + (front.get("title") or "")), styles["sub"]))
    status_text = T("sc.status.final") if ready else T("sc.status.not_final") + " · " + "; ".join(reasons)[:220]
    badge = Table([[Paragraph(xml_escape(status_text), styles["warn"])]], colWidths=[182 * mm])
    badge.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TEAL if ready else TERRA), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    story += [Spacer(1, 4), badge, Spacer(1, 5)]
    map_png = _map_png(portfolio, frequency, lang)
    story.append(Image(map_png, width=182 * mm, height=123 * mm) if map_png else Paragraph(xml_escape(T("sc.map.none")), styles["p"]))
    if not portfolio["input_check"]["all_match"]:
        story.append(Paragraph(xml_escape(T("sc.input_mismatch")), styles["small"]))
    story.append(Paragraph(xml_escape(T("sc.h.objectives")), styles["h"]))
    rows = [[T("sc.col.objective"), T("sc.col.value"), T("sc.col.front_min"), T("sc.col.front_max"), T("sc.col.share_below"), T("sc.col.unit")]]
    for o in portfolio["objectives"]:
        label = T(o["label_key"]) if o.get("label_key") else o["label"]
        unit = T(o["unit_key"]) if o.get("unit_key") else o["unit"]
        rows.append([Paragraph(xml_escape(label), styles["small"]), fmt(o["value"], 2, lang), fmt(o["front_min"], 2, lang),
                     fmt(o["front_max"], 2, lang), pct(o["share_at_or_below"], lang), Paragraph(xml_escape(unit), styles["small"])])
    table = Table(rows, colWidths=[62 * mm, 26 * mm, 24 * mm, 24 * mm, 22 * mm, 24 * mm])
    table.setStyle(_table_style(body, bold))
    story.append(table)
    par = _parallel_png(front, portfolio["solution_id"], lang)
    if par:
        story += [Spacer(1, 3), Image(par, width=182 * mm, height=59 * mm)]

    # Page 1 is a one-page summary shrunk to fit its frame; the intervention table and the rest flow over
    # further pages at their set size (see the end of this function).
    frame_w, frame_h = doc.width - 12, doc.height - 12
    page_one, story = story, []
    story.append(Paragraph(xml_escape(T("sc.h.interventions")), styles["h"]))
    cell = lambda text, style="cell": Paragraph(xml_escape(str(text)), styles[style])  # noqa: E731
    head = [T("sc.col.candidate"), T("sc.col.kind"), T("sc.col.district"), "ΔK", T("sc.col.q"), T("sc.col.audit"),
            T("sc.col.ownership"), T("sc.col.instrument"), T("sc.col.flags"), T("sc.col.frequency")]
    irows: list[list[Any]] = [[cell(h, "head") for h in head]]
    for c in portfolio["interventions"]:
        instrument = T("instr." + c["implementation_instrument"]) if c.get("implementation_instrument") else na
        if c.get("implementation_instrument_rule_code"):
            instrument += f" ({c['implementation_instrument_rule_code']})"
        if c.get("data_status") != "ok":
            irows.append([cell(c["candidate_id"]), cell(na), "", "", "", "", "", cell(instrument), "", cell(pct(c.get("frequency"), lang))])
            continue
        ownership = T("own." + c["ownership_class"]) if c.get("ownership_class") else na
        if c.get("own_acquisition_share") is not None:
            ownership += " " + T("sc.acq_share", share=pct(c["own_acquisition_share"], lang))
        flags = _items(lang, c.get("scenario_flag_items"), c.get("scenario_flags"))
        irows.append([cell(c["candidate_id"]), cell(c.get("kind") or ""), cell(c.get("ilce") or ""), cell(fmt(c.get("delta_capacity"), 0, lang)),
                      cell(fmt(c.get("cost_proxy"), 0, lang)), cell(T("audit." + c["audit_class"]) if c.get("audit_class") else na),
                      cell(ownership), cell(instrument), cell(", ".join(flags) or T("common.none")), cell(pct(c.get("frequency"), lang))])
    if len(irows) == 1:
        irows.append([cell(T("sc.no_interventions")), "", "", "", "", "", "", "", "", ""])
    itable = Table(irows, colWidths=[17 * mm, 12 * mm, 16 * mm, 10 * mm, 13 * mm, 20 * mm, 27 * mm, 31 * mm, 21 * mm, 15 * mm], repeatRows=1)
    itable.setStyle(_table_style(body, bold, size=6.3, pad=1.2))
    story.append(itable)
    dk = next((c.get("delta_capacity_field") for c in portfolio["interventions"] if c.get("delta_capacity_field")), None)
    story.append(Paragraph(xml_escape(T("sc.dk_note", field=dk or T("sc.no_field"))), styles["small"]))
    story.append(Paragraph(xml_escape(T("instr.note")), styles["small"]))

    story.append(Paragraph(xml_escape(T("sc.h.allocation")), styles["h"]))
    alloc = portfolio["allocation"]
    if alloc.get("status") == "dogrulandi":
        story.append(Paragraph(xml_escape(T(
            "sc.alloc.verified", rows=alloc["rows"], served=fmt(alloc["served_demand"], 2, lang), unserved=fmt(alloc.get("unserved_demand"), 2, lang),
            mean=fmt(alloc.get("mean_cost_served_s"), 2, lang), facilities=len(alloc["facilities"]))), styles["p"]))
        top = [[T("sc.col.facility"), T("sc.col.kind"), T("sc.col.flow"), T("sc.col.demand_nodes"), T("sc.col.mean_cost")]] + [
            [f["facility_id"], f["kind"], fmt(f["flow"], 2, lang), str(f["demand_nodes"]), fmt(f["mean_cost_s"], 2, lang)] for f in alloc["facilities"][:8]]
        t = Table(top, colWidths=[30 * mm, 22 * mm, 28 * mm, 28 * mm, 30 * mm])
        t.setStyle(_table_style(body, bold, size=6.8))
        story.append(t)
    else:
        reason = {"veri_yok": T("sc.alloc.no_file"), "hash_uyusmuyor": T("sc.alloc.hash_mismatch")}.get(alloc.get("status"), alloc.get("reason", ""))
        story.append(Paragraph(xml_escape(f"{na} · {reason}"), styles["p"]))

    story.append(Paragraph(xml_escape(T("sc.h.provenance")), styles["h"]))
    prov_rows = [
        [T("sc.prov.run"), portfolio["run_id"]],
        ["research_result_ready", "true" if ready else "false"],
        [T("sc.prov.manifest"), provenance.get("manifest_sha256") or na],
        [T("sc.prov.input"), provenance.get("input_contract_sha256") or na],
        [T("sc.prov.code"), provenance.get("code_revision") or na],
        [T("sc.prov.policy"), provenance.get("evaluation_policy") or na],
        [T("sc.prov.profile"), f"{provenance.get('profile') or '—'} · {provenance.get('scenario') or '—'}"],
        [T("sc.prov.crs"), provenance.get("crs") or na],
        [T("sc.prov.started"), provenance.get("started_at") or na],
        [T("sc.prov.instrument"), T("sc.prov.instrument_value")],
        [T("sc.prov.generated"), datetime.now(timezone.utc).isoformat(timespec="seconds") + " · " + T("sc.prov.readonly")],
    ]
    pt = Table([[k, Paragraph(xml_escape(str(v)), styles["small"])] for k, v in prov_rows], colWidths=[42 * mm, 140 * mm])
    pt.setStyle(_table_style(body, bold, size=6.8, header=False))
    story.append(pt)
    story.append(Paragraph(xml_escape(T("sc.h.claims")), styles["h"]))
    for line in claim_boundary(lang):
        story.append(Paragraph("• " + line, styles["p"]))
    story.append(Spacer(1, 4))
    story.append(HRFlowable(width="100%", color=RULE))
    story.append(Paragraph(xml_escape(T("sc.source")), styles["small"]))
    # Page 1 is a one-page summary (shrunk to fit if needed). The intervention table and the rest flow over as many
    # pages as they need at their set type size: shrinking a long table to one page made it unreadable (98 rows -> 1.9 pt).
    story = [KeepInFrame(frame_w, frame_h, page_one, mode="shrink"), PageBreak(), *story]

    from reportlab.pdfgen.canvas import Canvas

    class _NumberedCanvas(Canvas):
        """Two-pass page numbering: the footer shows 'page n / total'."""

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._saved: list[dict] = []

        def showPage(self) -> None:  # noqa: N802 (reportlab API)
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            total = len(self._saved)
            for state in self._saved:
                self.__dict__.update(state)
                self.saveState()
                self.setFont(body, 7)
                self.setFillColor(MUTED)
                self.drawString(14 * mm, 7 * mm, f"PARETİZ · {portfolio['run_id']} · {portfolio['solution_id']}")
                self.drawRightString(A4[0] - 14 * mm, 7 * mm, T("sc.page", page=self._pageNumber, total=total))
                self.restoreState()
                super().showPage()
            super().save()

    doc.build(story, canvasmaker=_NumberedCanvas)
    return buffer.getvalue()


def _table_style(body: str, bold: str, size: float = 7.4, header: bool = True, pad: float = 2) -> TableStyle:
    commands = [
        ("FONTNAME", (0, 0), (-1, -1), body),
        ("FONTSIZE", (0, 0), (-1, -1), size),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK),
        ("GRID", (0, 0), (-1, -1), 0.3, RULE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), pad),
        ("BOTTOMPADDING", (0, 0), (-1, -1), pad),
        ("LEFTPADDING", (0, 0), (-1, -1), 2 if pad < 2 else 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2 if pad < 2 else 6),
    ]
    if header:
        commands += [("FONTNAME", (0, 0), (-1, 0), bold), ("BACKGROUND", (0, 0), (-1, 0), SAND)]
    else:
        commands += [("FONTNAME", (0, 0), (0, -1), bold), ("BACKGROUND", (0, 0), (0, -1), SAND)]
    return TableStyle(commands)
