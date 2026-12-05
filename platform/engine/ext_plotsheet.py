"""Harita Paftası / Map Sheet (``engine.ext_plotsheet``).

A server-side vector PDF map sheet in EPSG:5253 (TUREF / TM27) at a true,
standard scale. The user frames the current map view, a district, a mahalle or
the extent of a published portfolio and chooses the paper (A4/A3/A2), the
orientation, the scale (1:1,000 … 1:50,000 or "fit") and the layers:

* mahalle and district boundaries with Turkish labels,
* existing parks, buildings shaded by height (only at 1:5,000 and larger scales),
  roads by hierarchy class, model candidates by type,
* a published portfolio (outline and ids),
* at most one thematic layer: park area per person (standards engine), the
  change in served share against the status quo (equity engine, when an
  allocation exists) or the robustness class of candidates (robustness engine).

Every page carries a map frame with TM27 grid ticks labelled E/N, a legend, a
graphic and a numeric scale, a north arrow and a title block (title, subtitle,
run/solution, date, sheet number, CRS, data sources and, for analytic layers,
the claim line). When the extent does not fit one sheet at the chosen scale the
output is an index page plus N sheets (at most 30).

Drawing is done with ReportLab on a canvas whose page size is the paper size in
points; the map transform is ``pt = (X - x0) * 1000 / scale * mm``, so 100 m on
the ground is ``100 / scale`` m on paper. Nothing is optimised or ranked; a value
that cannot be read is drawn as "Veri yok" (hatched), never as 0.
"""

from __future__ import annotations

import io
import logging
import math
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np

log = logging.getLogger("paretiz.ext.plotsheet")

PAPERS: dict[str, tuple[float, float]] = {"A4": (210.0, 297.0), "A3": (297.0, 420.0), "A2": (420.0, 594.0)}
ORIENTATIONS = ("portrait", "landscape")
SCALES = (1000, 2000, 2500, 5000, 10000, 25000, 50000)
FIT_STEPS = (1000, 1250, 1500, 2000, 2500, 3000, 4000, 5000, 7500, 10000, 12500, 15000, 20000, 25000, 30000, 40000, 50000,
             60000, 75000, 100000, 150000, 200000, 250000, 300000, 400000, 500000)
LAYERS = ("mahalle", "ilce", "parks", "buildings", "roads", "candidates", "portfolio")
DEFAULT_LAYERS = ("mahalle", "ilce", "parks", "buildings", "roads")
THEMATIC = ("none", "standards", "equity", "robust")
ANALYTIC_LAYERS = ("candidates", "portfolio")
BUILDINGS_MAX_SCALE = 5000          # buildings only at 1:5,000 and larger scales
MINOR_ROADS_MAX_SCALE = 25000       # hierarchy 4–5 only at 1:25,000 and larger scales
LABEL_IDS_MAX_SCALE = 10000         # portfolio ids printed at 1:10,000 and larger scales
MAX_SHEETS = 30
MAX_ACTIVE_JOBS = 2
MAX_TEXT = 120
FUR_BUFFER_M = 2000.0
ANALYSIS_EPSG = 5253
MM = 72.0 / 25.4                    # points per millimetre

# Colours (print palette). The three "probe" colours are used by nothing else, so the scale bar and the
# grid ticks can be found again in the PDF drawing commands (tests measure true scale from them).
INK = "#2d2925"
MUTED = "#6f665c"
RULE = "#cfc4b3"
TEAL = "#14756a"
TERRA = "#c96e52"
MAP_BG = "#fbf9f5"
PARK_FILL, PARK_EDGE = "#b9dcae", "#5f9a55"
MAH_EDGE = "#8d8579"
ILCE_EDGE = "#3d3833"
TICK_COLOR = "#222222"              # probe: grid ticks
BAR_OUTLINE = "#1a1a1a"             # probe: scale bar outline
BAR_FILL = "#000000"
TILE_EDGE = "#b0452a"
KIND_COLORS = {"create": "#14756a", "upgrade": "#c96e52", "protect": "#5b7fb8", "connect": "#9a6fb0"}
ROAD_STYLE = {1: (1.5, "#7d7166"), 2: (1.1, "#958a7e"), 3: (0.75, "#aaa094"), 4: (0.35, "#c4bbae")}
BUILDING_CLASSES = ((0, 6, "#d9d6d0"), (6, 12, "#bdb8b0"), (12, 21, "#9f998f"), (21, 30, "#827b71"), (30, math.inf, "#625b52"))
BUILDING_NO_H = "#ece7df"
STANDARDS_BREAKS = ((0, 1, "#f1ebd9"), (1, 3, "#d6e6c3"), (3, 5, "#a9d39e"), (5, 10, "#6fb27a"), (10, math.inf, "#2f7f55"))
EQUITY_BREAKS = ((-math.inf, None, "#c7546a"), (None, None, "#eeeae2"), (None, 2, "#cfe3d6"), (2, 5, "#8cc4a8"),
                 (5, 15, "#3e9a7c"), (15, math.inf, "#14614f"))
ROBUST_COLORS = {"kararli": "#14614f", "kosullu": "#cf9836", "nadir": "#b9b2a6"}
NO_DATA_FILL = "#e4e0d8"


class PlotNotFound(LookupError):
    """Unknown run, solution, mahalle, district or job (HTTP 404)."""


class PlotInvalid(ValueError):
    """Bad request: paper, scale, layers, extent outside the FUR … (HTTP 422)."""


class PlotTooLarge(ValueError):
    """Above the caps (more than 30 sheets) (HTTP 413)."""


class PlotBusy(RuntimeError):
    """Too many queued or running sheet jobs (HTTP 429)."""


class PlotUnavailable(RuntimeError):
    """A data layer could not be read (HTTP 503)."""


_PATH_RE = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/(?:Users|home|tmp|var|mnt|private|opt|srv)/)[^\s'\",;)]*")


def safe_reason(exc: BaseException, limit: int = 160) -> str:
    text = " ".join(_PATH_RE.sub("<yol>", str(exc).strip()).split())[:limit]
    return f"{text} ({exc.__class__.__name__})" if text else exc.__class__.__name__


# --------------------------------------------------------------------------- strings
STRINGS: dict[str, dict[str, str]] = {
    "tr": {
        "doc": "Harita Paftası",
        "index_title": "Pafta dizini",
        "index_sub": "{n} pafta · ölçek 1:{scale} · {paper} {orient}",
        "portrait": "dikey", "landscape": "yatay",
        "default.bbox": "Harita görünümü",
        "default.fur": "İzmir işlevsel kent bölgesi (FUR)",
        "default.portfolio": "Portföy {sid}",
        "row.sheet": "Pafta", "row.scale": "Ölçek", "row.run": "Koşu / çözüm", "row.date": "Tarih", "row.crs": "Koordinat sistemi",
        "sheet_no": "{no} / {n} ({code})", "sheet_one": "1 / 1", "index_no": "Dizin · {n} pafta",
        "crs": "TUREF / TM27 (EPSG:5253)",
        "src.base": "Kaynak: mahalle ve ilçe sınırları, park envanteri, bina ve yol katmanları İzmir Büyükşehir Belediyesi (İBB) verisidir; tez çalışmasında işlendi.",
        "src.analytic": "Adaylar, portföy ve tematik katmanlar: PARETİZ tez çalışması, girdiler İBB verisinden türetildi.",
        "claim": "Keşifsel · tez sonucu değil",
        "print": "%100 (gerçek boyut) yazdırın; ölçek grid ölçeğidir.",
        "legend": "Lejant",
        "scale": "Ölçek", "graphic": "Grafik ölçek", "north": "K", "grid_north": "Grid kuzeyi (TM27)",
        "lg.mahalle": "Mahalle sınırı", "lg.ilce": "İlçe sınırı", "lg.park": "Mevcut park",
        "lg.road1": "Yol · hiyerarşi 1", "lg.road2": "Yol · hiyerarşi 2", "lg.road3": "Yol · hiyerarşi 3", "lg.road4": "Yol · hiyerarşi 4–5",
        "lg.road_minor_off": "Hiyerarşi 4–5 yolları 1:25.000 ve büyük ölçekte çizilir",
        "lg.bld": "Bina yüksekliği", "lg.bld_off": "Binalar 1:5.000 ve büyük ölçekte çizilir",
        "lg.bld_nh": "yükseklik yok",
        "lg.cand": "Model adayı", "kind.create": "Oluştur", "kind.upgrade": "İyileştir", "kind.protect": "Koru", "kind.connect": "Bağla",
        "lg.portfolio": "Portföy müdahalesi ({sid})",
        "lg.std": "Park alanı / kişi (m²) · {when}", "lg.std.before": "mevcut durum", "lg.std.after": "portföy sonrası",
        "lg.eq": "Hizmet alan nüfus payı değişimi (yp) · {sid}",
        "lg.eq.loss": "kayıp (< −0,5)", "lg.eq.none": "değişim yok (±0,5)",
        "lg.rob": "Sağlamlık sınıfı ({mode}, eşik 0,5)", "rob.kararli": "Her senaryoda", "rob.kosullu": "Koşullu", "rob.nadir": "Nadir",
        "rob.mode.gundelik": "gündelik", "rob.mode.afet": "afet",
        "lg.nodata": "Veri yok",
        "lg.tile": "Pafta sınırı ve numarası",
        "lg.region": "Seçilen kapsam",
        "row.sheet_scale": "Pafta ölçeği",
        "page": "Sayfa {page} / {total}",
    },
    "en": {
        "doc": "Map Sheet",
        "index_title": "Sheet index",
        "index_sub": "{n} sheets · scale 1:{scale} · {paper} {orient}",
        "portrait": "portrait", "landscape": "landscape",
        "default.bbox": "Map view",
        "default.fur": "İzmir functional urban region (FUR)",
        "default.portfolio": "Portfolio {sid}",
        "row.sheet": "Sheet", "row.scale": "Scale", "row.run": "Run / solution", "row.date": "Date", "row.crs": "Coordinate system",
        "sheet_no": "{no} / {n} ({code})", "sheet_one": "1 / 1", "index_no": "Index · {n} sheets",
        "crs": "TUREF / TM27 (EPSG:5253)",
        "src.base": "Source: neighbourhood and district boundaries, park inventory, building and road layers are İzmir Metropolitan Municipality (İBB) data, processed in the thesis work.",
        "src.analytic": "Candidates, portfolio and thematic layers: PARETİZ thesis work, inputs derived from İBB data.",
        "claim": "Exploratory · not a thesis result",
        "print": "Print at 100% (actual size); the scale is the grid scale.",
        "legend": "Legend",
        "scale": "Scale", "graphic": "Graphic scale", "north": "N", "grid_north": "Grid north (TM27)",
        "lg.mahalle": "Neighbourhood boundary", "lg.ilce": "District boundary", "lg.park": "Existing park",
        "lg.road1": "Road · hierarchy 1", "lg.road2": "Road · hierarchy 2", "lg.road3": "Road · hierarchy 3", "lg.road4": "Road · hierarchy 4–5",
        "lg.road_minor_off": "Hierarchy 4–5 roads are drawn at 1:25,000 and larger scales",
        "lg.bld": "Building height", "lg.bld_off": "Buildings are drawn at 1:5,000 and larger scales",
        "lg.bld_nh": "no height",
        "lg.cand": "Model candidate", "kind.create": "Create", "kind.upgrade": "Upgrade", "kind.protect": "Protect", "kind.connect": "Connect",
        "lg.portfolio": "Portfolio intervention ({sid})",
        "lg.std": "Park area per person (m²) · {when}", "lg.std.before": "status quo", "lg.std.after": "after the portfolio",
        "lg.eq": "Change in served share (pp) · {sid}",
        "lg.eq.loss": "loss (< −0.5)", "lg.eq.none": "no change (±0.5)",
        "lg.rob": "Robustness class ({mode}, threshold 0.5)", "rob.kararli": "Every scenario", "rob.kosullu": "Conditional", "rob.nadir": "Rare",
        "rob.mode.gundelik": "daily", "rob.mode.afet": "disaster",
        "lg.nodata": "No data",
        "lg.tile": "Sheet boundary and number",
        "lg.region": "Selected extent",
        "row.sheet_scale": "Sheet scale",
        "page": "Page {page} / {total}",
    },
}


def T(lang: str, key: str, **params: Any) -> str:
    text = (STRINGS.get(lang) or STRINGS["tr"]).get(key) or STRINGS["tr"].get(key) or key
    try:
        return text.format(**params) if params else text
    except (KeyError, IndexError, ValueError):
        return text


def num(value: float, lang: str, digits: int = 0) -> str:
    """Thousands-grouped number: TR 25.000 / 2,5 · EN 25,000 / 2.5."""
    text = f"{value:,.{digits}f}"
    if lang == "tr":
        text = text.replace(",", "§").replace(".", ",").replace("§", ".")
    return text


def tr_upper(text: str) -> str:
    return text.replace("i", "İ").replace("ı", "I").upper()


# --------------------------------------------------------------------------- request parsing
def _f(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _text(value: Any, name: str) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())
    if len(text) > MAX_TEXT:
        raise PlotInvalid(f"{name} en çok {MAX_TEXT} karakter olabilir.")
    return text or None


def parse_scale(value: Any) -> int | None:
    """'fit' → None; '1:5000', '5000', 5000 → 5000; anything else → PlotInvalid."""
    if value is None or str(value).strip().lower() in ("", "fit", "sigdir", "sığdır", "auto"):
        return None
    raw = str(value).strip().replace(".", "").replace(",", "").replace(" ", "")
    if raw.startswith("1:"):
        raw = raw[2:]
    try:
        scale = int(raw)
    except ValueError as exc:
        raise PlotInvalid(f"Geçersiz ölçek: {value}. Seçenekler: {', '.join(f'1:{s}' for s in SCALES)} ya da fit.") from exc
    if scale not in SCALES:
        raise PlotInvalid(f"Desteklenmeyen ölçek 1:{scale}. Seçenekler: {', '.join(f'1:{s}' for s in SCALES)} ya da fit.")
    return scale


def parse_layers(value: Any) -> list[str]:
    if value is None:
        return list(DEFAULT_LAYERS)
    items = value if isinstance(value, (list, tuple)) else str(value).split(",")
    if len(items) > 20:
        raise PlotInvalid("Katman listesi çok uzun.")
    out = list(dict.fromkeys(str(i).strip().lower() for i in items if str(i).strip()))
    bad = [i for i in out if i not in LAYERS]
    if bad:
        raise PlotInvalid(f"Bilinmeyen katman: {', '.join(bad[:5])}. Katmanlar: {', '.join(LAYERS)}.")
    return out


def parse_bbox(value: Any) -> tuple[float, float, float, float]:
    items = value if isinstance(value, (list, tuple)) else str(value).split(",")
    if len(items) != 4:
        raise PlotInvalid("bbox dört sayı olmalıdır: batı,güney,doğu,kuzey (EPSG:4326).")
    vals = [_f(v) for v in items]
    if any(v is None for v in vals):
        raise PlotInvalid("bbox sayısal olmalıdır.")
    w, s, e, n = vals  # type: ignore[misc]
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):
        raise PlotInvalid("bbox geçersiz: batı < doğu ve güney < kuzey olmalı (EPSG:4326 derece).")
    return w, s, e, n


def parse_request(params: dict[str, Any]) -> dict[str, Any]:
    """Validated sheet request from query parameters or a JSON body (raises PlotInvalid)."""
    if not isinstance(params, dict):
        raise PlotInvalid("İstek gövdesi JSON nesnesi olmalıdır.")
    paper = str(params.get("paper") or "A4").strip().upper()
    if paper not in PAPERS:
        raise PlotInvalid(f"Desteklenmeyen kâğıt: {params.get('paper')}. Seçenekler: A4, A3, A2.")
    orient = str(params.get("orientation") or "landscape").strip().lower()
    orient = {"dikey": "portrait", "yatay": "landscape"}.get(orient, orient)
    if orient not in ORIENTATIONS:
        raise PlotInvalid("orientation: portrait | landscape")
    lang = str(params.get("lang") or "tr").strip().lower()
    if lang not in ("tr", "en"):
        raise PlotInvalid("lang: tr | en")
    thematic = str(params.get("thematic") or "none").strip().lower()
    if thematic not in THEMATIC:
        raise PlotInvalid(f"Bilinmeyen tematik katman: {thematic}. Seçenekler: {', '.join(THEMATIC)}.")
    rob_mode = str(params.get("robust_mode") or "").strip().lower() or None
    if rob_mode not in (None, "gundelik", "afet"):
        raise PlotInvalid("robust_mode: gundelik | afet")
    run_id = (str(params.get("run_id") or "").strip() or None)
    sid = (str(params.get("solution_id") or "").strip() or None)
    if bool(run_id) != bool(sid):
        raise PlotInvalid("run_id ve solution_id birlikte verilmelidir.")
    for name, val in (("run_id", run_id), ("solution_id", sid)):
        if val and (len(val) > 160 or not re.fullmatch(r"[A-Za-z0-9_.\-]+", val)):
            raise PlotInvalid(f"Geçersiz {name}.")
    layers = parse_layers(params.get("layers"))
    # extent: explicit object, or flat keys (bbox / unit_id / ilce / extent=portfolio|fur)
    ext = params.get("extent")
    if isinstance(ext, dict):
        extent = dict(ext)
    else:
        kind = str(ext or "").strip().lower()
        if params.get("bbox") is not None and kind in ("", "bbox", "view"):
            extent = {"type": "bbox", "bbox": params.get("bbox")}
        elif params.get("unit_id") and kind in ("", "mahalle"):
            extent = {"type": "mahalle", "unit_id": params.get("unit_id")}
        elif params.get("ilce") and kind in ("", "ilce"):
            extent = {"type": "ilce", "ilce": params.get("ilce")}
        elif kind in ("portfolio", "fur"):
            extent = {"type": kind}
        elif kind:
            raise PlotInvalid("extent: bbox | mahalle | ilce | portfolio | fur")
        else:
            raise PlotInvalid("Bir kapsam gerekli: bbox, unit_id, ilce ya da extent=portfolio|fur.")
    etype = str(extent.get("type") or "").lower()
    if etype in ("bbox", "view"):
        extent = {"type": "bbox", "bbox": parse_bbox(extent.get("bbox"))}
    elif etype == "mahalle":
        uid = str(extent.get("unit_id") or "").strip()
        if not uid or len(uid) > 120:
            raise PlotInvalid("mahalle kapsamı için unit_id gerekli.")
        extent = {"type": "mahalle", "unit_id": uid}
    elif etype == "ilce":
        key = str(extent.get("ilce") or "").strip()
        if not key or len(key) > 60:
            raise PlotInvalid("ilçe kapsamı için ilce gerekli.")
        extent = {"type": "ilce", "ilce": key}
    elif etype in ("portfolio", "fur"):
        extent = {"type": etype}
    else:
        raise PlotInvalid("extent.type: bbox | mahalle | ilce | portfolio | fur")
    needs_portfolio = etype == "portfolio" or "portfolio" in layers or thematic == "equity"
    if needs_portfolio and not (run_id and sid):
        raise PlotInvalid("Portföy kapsamı, portföy katmanı ve hakkaniyet tematiği için run_id ve solution_id gerekli.")
    return {"paper": paper, "orientation": orient, "scale": parse_scale(params.get("scale")), "layers": layers,
            "thematic": thematic, "robust_mode": rob_mode, "run_id": run_id, "solution_id": sid, "lang": lang,
            "title": _text(params.get("title"), "title"), "subtitle": _text(params.get("subtitle"), "subtitle"),
            "extent": extent}


# --------------------------------------------------------------------------- layout
def layout(paper: str, orientation: str) -> dict[str, Any]:
    """Page, map frame and title strip in millimetres (origin bottom-left, like the PDF)."""
    w, h = PAPERS[paper]
    if orientation == "landscape":
        w, h = h, w
    m = {"A4": 8.0, "A3": 10.0, "A2": 12.0}[paper]
    strip = {"A4": 47.0, "A3": 54.0, "A2": 62.0}[paper]
    fs = {"A4": 6.3, "A3": 7.3, "A2": 8.5}[paper]
    gut = fs * 0.95 + 2.6             # tick label gutter (mm) on the left and bottom
    fx, fy = m + gut, m + strip + gut
    fw, fh = w - m - 1.5 - fx, h - m - 1.5 - fy
    return {"page": (w, h), "margin": m, "frame": (fx, fy, fw, fh), "strip": (m, m, w - 2 * m, strip), "fs": fs, "gutter": gut,
            "paper": paper, "orientation": orientation}


def sheet_ground(lay: dict[str, Any], scale: int) -> tuple[float, float]:
    """Ground size (m) covered by one map frame at 1:scale."""
    _, _, fw, fh = lay["frame"]
    return fw * scale / 1000.0, fh * scale / 1000.0


def fit_scale(lay: dict[str, Any], width_m: float, height_m: float, pad: float = 1.04) -> int:
    _, _, fw, fh = lay["frame"]
    need = max(width_m * pad * 1000.0 / fw, height_m * pad * 1000.0 / fh, 1.0)
    return next((s for s in FIT_STEPS if s >= need), FIT_STEPS[-1])


def grid_interval(ground_w: float, ground_h: float) -> int:
    span = max(ground_w, ground_h)
    return next((v for v in (50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000, 25000, 50000) if span / v <= 8), 100000)


def tiles_for(bounds: tuple[float, float, float, float], gw: float, gh: float, region: Any) -> tuple[list[dict[str, Any]], int]:
    """Sheet grid centred on the extent; tiles that do not touch the region are dropped. Returns (tiles, grid count)."""
    from shapely.geometry import box

    minx, miny, maxx, maxy = bounds
    nx = max(1, math.ceil((maxx - minx) / gw - 1e-9))
    ny = max(1, math.ceil((maxy - miny) / gh - 1e-9))
    if nx * ny > 20 * MAX_SHEETS:   # far above the cap: no per-tile geometry test needed
        return [], nx * ny
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    ox, top = cx - nx * gw / 2, cy + ny * gh / 2
    out = []
    for r in range(ny):
        for c in range(nx):
            b = (ox + c * gw, top - (r + 1) * gh, ox + (c + 1) * gw, top - r * gh)
            if region is not None and not region.intersects(box(*b)):
                continue
            code = f"{_row_code(r)}{c + 1}"
            out.append({"row": r, "col": c, "code": code, "bounds": b})
    for i, t in enumerate(out):
        t["no"] = i + 1
    return out, len(out)


def _row_code(r: int) -> str:
    letters = ""
    r += 1
    while r:
        r, rem = divmod(r - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


# --------------------------------------------------------------------------- data
class PlotData:
    """Reads layers from the engines held on ``app.state`` (passed as zero-argument getters)."""

    def __init__(self, store: Any, platform_root: Path, *, sites: Callable[[], Any], shade: Callable[[], Any],
                 roads: Callable[[], Any], robust: Callable[[], Any], equity: Callable[[], Any], standards: Callable[[], Any]):
        self.store = store
        self.platform_root = Path(platform_root)
        self.sites, self.shade, self.roads_src = sites, shade, roads
        self.robust, self.equity, self.standards = robust, equity, standards
        self._lock = threading.RLock()
        self._mah: Any = None
        self._ilce: Any = None
        self._fur: Any = None
        self._thematic_cache: dict[tuple, dict[str, Any]] = {}

    # ------------------------------------------------------------ boundaries
    def mahalle(self) -> Any:
        with self._lock:
            if self._mah is None:
                import geopandas as gpd

                from engine.placenames import _source_path, tr_title

                path = _source_path()
                if path is None:
                    raise PlotUnavailable("Mahalle sınırları bulunamadı (a01_fur_mahalle.parquet).")
                frame = gpd.read_parquet(path, columns=["unit_id", "ilce_key", "mahalle_key", "mahalle_src", "geometry"])
                frame = frame.to_crs(epsg=ANALYSIS_EPSG)
                frame["name"] = [tr_title(s if isinstance(s, str) and s.strip() else k) for s, k in zip(frame["mahalle_src"], frame["mahalle_key"])]
                frame["unit_id"] = frame["unit_id"].astype(str)
                frame = frame.reset_index(drop=True)
                _ = frame.sindex
                self._mah = frame
        return self._mah

    def districts(self) -> Any:
        with self._lock:
            if self._ilce is None:
                import geopandas as gpd

                from engine.placenames import district_name

                mah = self.mahalle()
                g = mah[["ilce_key", "geometry"]].dissolve(by="ilce_key").reset_index()
                g["geometry"] = g.geometry.buffer(0.5).buffer(-0.5)   # close sliver gaps between mahalle polygons
                g["name"] = g["ilce_key"].map(district_name)
                self._ilce = gpd.GeoDataFrame(g, geometry="geometry", crs=mah.crs)
        return self._ilce

    def fur(self) -> Any:
        with self._lock:
            if self._fur is None:
                union = self.districts().geometry.union_all()
                self._fur = {"geom": union, "zone": union.buffer(FUR_BUFFER_M).simplify(50)}
        return self._fur

    def lists(self) -> dict[str, Any]:
        mah = self.mahalle()
        dist = self.districts()
        from engine.placenames import district_name

        rows = sorted(({"unit_id": r.unit_id, "ilce_key": r.ilce_key, "ilce": district_name(r.ilce_key), "name": r.name}
                       for r in mah.itertuples()), key=lambda r: (r["ilce"] or "", r["name"]))
        return {"districts": sorted(({"ilce_key": k, "name": n} for k, n in zip(dist["ilce_key"], dist["name"])), key=lambda r: r["name"]),
                "mahalle": rows}

    # ------------------------------------------------------------ portfolio
    def portfolio(self, run_id: str, sid: str) -> dict[str, Any]:
        from engine.final_runs import ContractInvalid, FinalRunNotFound

        try:
            run = self.store.get(run_id)
        except (FinalRunNotFound, ContractInvalid) as exc:
            raise PlotNotFound(f"Yayımlanmış böyle bir koşu yok: {run_id}") from exc
        sol = next((s for s in run.contract["pareto_front"]["solutions"] if s["solution_id"] == sid), None)
        if sol is None:
            raise PlotNotFound(f"Koşuda böyle bir çözüm yok: {sid}")
        ids = [str(i["candidate_id"]) for i in sol.get("selected_interventions") or []]
        return {"run_id": run.run_id, "solution_id": sid, "ids": ids, "title": run.contract.get("title")}

    # ------------------------------------------------------------ extent
    def resolve(self, spec: dict[str, Any]) -> dict[str, Any]:
        """Extent region (EPSG:5253), default title, portfolio ids and the sheet plan."""
        import geopandas as gpd
        from shapely.geometry import box

        from engine.placenames import district_name

        ext = spec["extent"]
        fur = self.fur()
        port = self.portfolio(spec["run_id"], spec["solution_id"]) if spec.get("run_id") and spec.get("solution_id") else None
        clipped = False
        if ext["type"] == "bbox":
            w, s, e, n = ext["bbox"]
            poly = gpd.GeoSeries([box(w, s, e, n)], crs=4326).to_crs(epsg=ANALYSIS_EPSG).iloc[0]
            if not poly.intersects(fur["zone"]):
                raise PlotInvalid("Seçilen kapsam İzmir FUR alanının dışında; haritayı FUR içine getirin.")
            zone_box = box(*fur["zone"].bounds)
            region = poly.intersection(zone_box)
            clipped = region.area < poly.area * 0.999
            title = T(spec["lang"], "default.bbox")
        elif ext["type"] == "mahalle":
            mah = self.mahalle()
            hit = mah[mah["unit_id"] == ext["unit_id"]]
            if not len(hit):
                raise PlotNotFound(f"Böyle bir FUR mahallesi yok: {ext['unit_id']}")
            region = hit.geometry.iloc[0]
            title = f"{district_name(hit['ilce_key'].iloc[0])} · {hit['name'].iloc[0]}"
        elif ext["type"] == "ilce":
            dist = self.districts()
            hit = dist[dist["ilce_key"].str.upper() == ext["ilce"].upper()]
            if not len(hit):
                raise PlotNotFound(f"Böyle bir FUR ilçesi yok: {ext['ilce']}")
            region = hit.geometry.iloc[0]
            title = str(hit["name"].iloc[0])
        elif ext["type"] == "portfolio":
            assert port is not None
            if not port["ids"]:
                raise PlotInvalid(f"{port['solution_id']} boş bir portföydür; kapsam çıkarılamaz.")
            pool = self.sites().pool()
            geoms = [pool.loc[c].geometry for c in port["ids"] if c in pool.index]
            if not geoms:
                raise PlotNotFound("Portföy adaylarının geometrisi bulunamadı.")
            region = gpd.GeoSeries(geoms, crs=ANALYSIS_EPSG).union_all().buffer(150)
            title = T(spec["lang"], "default.portfolio", sid=port["solution_id"])
        else:  # fur
            region = fur["geom"]
            title = T(spec["lang"], "default.fur")
        if region.is_empty:
            raise PlotInvalid("Kapsam boş.")
        lay = layout(spec["paper"], spec["orientation"])
        minx, miny, maxx, maxy = region.bounds
        ew, eh = max(maxx - minx, 1.0), max(maxy - miny, 1.0)
        if spec["scale"] is None:
            scale = fit_scale(lay, ew, eh, pad=1.0 if ext["type"] == "bbox" else 1.06)
            gw, gh = sheet_ground(lay, scale)
            cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
            tiles = [{"no": 1, "row": 0, "col": 0, "code": "A1", "bounds": (cx - gw / 2, cy - gh / 2, cx + gw / 2, cy + gh / 2)}]
            grid_n = 1
        else:
            scale = spec["scale"]
            gw, gh = sheet_ground(lay, scale)
            pad = 0.0 if ext["type"] == "bbox" else 0.03
            b = (minx - ew * pad, miny - eh * pad, maxx + ew * pad, maxy + eh * pad)
            tiles, grid_n = tiles_for(b, gw, gh, region.buffer(max(ew, eh) * pad) if pad else region)
        n = len(tiles) if tiles else grid_n
        if n > MAX_SHEETS:
            raise PlotTooLarge(f"Bu kapsam 1:{num(scale, 'tr')} ölçekte {n} pafta gerektirir; en çok {MAX_SHEETS} pafta üretilir. "
                               "Daha küçük bir ölçek, daha büyük kâğıt ya da daha dar bir kapsam seçin.")
        return {"spec": spec, "layout": lay, "scale": scale, "sheet_ground_m": (gw, gh), "tiles": tiles, "region": region,
                "default_title": title, "portfolio": port, "clipped": clipped, "fit": spec["scale"] is None}

    # ------------------------------------------------------------ thematic values
    def thematic(self, plan: dict[str, Any]) -> dict[str, Any] | None:
        spec = plan["spec"]
        kind = spec["thematic"]
        if kind == "none":
            return None
        rid, sid = spec.get("run_id"), spec.get("solution_id")
        key = (kind, rid, sid, spec.get("robust_mode"))
        with self._lock:
            if key in self._thematic_cache:
                return self._thematic_cache[key]
        if kind == "standards":
            try:
                ev = self.standards().evaluate(scale="mahalle", run_id=rid, solution_id=sid, include_geometry=False)
            except Exception as exc:  # noqa: BLE001
                raise PlotInvalid(f"Standartlar katmanı okunamadı: {safe_reason(exc)}") from exc
            field = "m2_per_person_after" if rid else "m2_per_person_before"
            values = {str(r.get("unit_id")): _f(r.get(field)) for r in ev.get("rows") or []}
            out = {"kind": kind, "by_unit": values, "when": "after" if rid else "before"}
        elif kind == "equity":
            eq = self.equity()
            if eq is None:
                raise PlotInvalid("Hakkaniyet motoru yüklü değil.")
            try:
                rows = eq.mahalle_rows(rid, sid)
            except Exception as exc:  # noqa: BLE001 - no allocation / no status quo / unknown solution
                raise PlotInvalid(f"Bu çözüm için hizmet payı değişimi okunamadı (tahsis dosyası gerekli): {safe_reason(exc)}") from exc
            out = {"kind": kind, "by_unit": {str(r.get("unit_id")): _f(r.get("d_share_pp")) for r in rows}, "sid": sid}
        else:  # robust
            mode = spec.get("robust_mode") or ("afet" if rid and "afet" in rid else "gundelik")
            try:
                m = self.robust().matrix(mode=mode, threshold=0.5)
            except Exception as exc:  # noqa: BLE001
                raise PlotInvalid(f"Sağlamlık sınıfları okunamadı: {safe_reason(exc)}") from exc
            out = {"kind": kind, "by_candidate": {str(r["candidate_id"]): r.get("class") for r in m.get("candidates") or []},
                   "mode": mode, "run_id": m.get("assembled_run_id")}
        with self._lock:
            self._thematic_cache[key] = out
            while len(self._thematic_cache) > 8:
                self._thematic_cache.pop(next(iter(self._thematic_cache)))
        return out

    def warm(self) -> None:
        self.mahalle()
        self.districts()
        self.fur()


# --------------------------------------------------------------------------- drawing helpers
def _hex(c: str) -> Any:
    from reportlab.lib import colors

    return colors.HexColor(c)


def _fonts() -> tuple[str, str]:
    from engine.ext_dossier import _pdf_fonts

    return _pdf_fonts()


class _Map:
    """Ground (EPSG:5253) → page points for one map frame."""

    def __init__(self, bounds: tuple[float, float, float, float], frame_mm: tuple[float, float, float, float], scale: float):
        self.x0, self.y0, self.x1, self.y1 = bounds
        fx, fy, fw, fh = frame_mm
        self.fx, self.fy, self.fw, self.fh = fx * MM, fy * MM, fw * MM, fh * MM
        self.k = 1000.0 / scale * MM          # points per ground metre
        self.scale = scale

    def xy(self, arr: np.ndarray) -> np.ndarray:
        out = np.empty_like(arr, dtype=float)
        out[:, 0] = self.fx + (arr[:, 0] - self.x0) * self.k
        out[:, 1] = self.fy + (arr[:, 1] - self.y0) * self.k
        return out

    def pt(self, x: float, y: float) -> tuple[float, float]:
        return self.fx + (x - self.x0) * self.k, self.fy + (y - self.y0) * self.k


def _add_poly(path: Any, mp: _Map, geom: Any) -> int:
    """Adds Polygon/MultiPolygon rings to a ReportLab path; returns vertex count."""
    n = 0
    polys = [geom] if geom.geom_type == "Polygon" else [g for g in getattr(geom, "geoms", []) if g.geom_type == "Polygon"]
    for poly in polys:
        if poly.is_empty:
            continue
        for ring in (poly.exterior, *poly.interiors):
            xy = np.asarray(ring.coords)[:, :2]
            if len(xy) < 3:
                continue
            p = mp.xy(xy)
            path.moveTo(p[0, 0], p[0, 1])
            for x, y in p[1:]:
                path.lineTo(x, y)
            path.close()
            n += len(p)
    return n


def _add_line(path: Any, mp: _Map, geom: Any) -> int:
    n = 0
    if geom.geom_type in ("Polygon", "MultiPolygon"):
        geom = geom.boundary
    parts = [geom] if geom.geom_type in ("LineString", "LinearRing") else list(getattr(geom, "geoms", []))
    for part in parts:
        if part.is_empty or part.geom_type not in ("LineString", "LinearRing"):
            continue
        xy = np.asarray(part.coords)[:, :2]
        if len(xy) < 2:
            continue
        p = mp.xy(xy)
        path.moveTo(p[0, 0], p[0, 1])
        for x, y in p[1:]:
            path.lineTo(x, y)
        n += len(p)
    return n


def _clip(geoms: Any, view: Any, tol: float) -> list[Any]:
    import shapely

    arr = np.asarray(geoms, dtype=object)
    if not len(arr):
        return []
    arr = shapely.intersection(arr, view)
    if tol > 0:
        arr = shapely.simplify(arr, tol, preserve_topology=True)
    return [g for g in arr if g is not None and not g.is_empty]


def _fill_paths(c: Any, mp: _Map, geoms: list[Any], fill: str | None, stroke: str | None, width: float = 0.3,
                alpha: float = 1.0, dash: list[float] | None = None) -> None:
    from reportlab.pdfgen.canvas import FILL_EVEN_ODD

    if not geoms:
        return
    path = c.beginPath()
    n = sum(_add_poly(path, mp, g) for g in geoms)
    if not n:
        return
    c.saveState()
    if fill:
        c.setFillColor(_hex(fill))
        c.setFillAlpha(alpha)
    if stroke:
        c.setStrokeColor(_hex(stroke))
        c.setLineWidth(width)
        c.setLineJoin(1)
        if dash:
            c.setDash(dash)
    c.drawPath(path, stroke=1 if stroke else 0, fill=1 if fill else 0, fillMode=FILL_EVEN_ODD)
    c.restoreState()


def _line_paths(c: Any, mp: _Map, geoms: list[Any], color: str, width: float, dash: list[float] | None = None,
                cap: int = 1) -> None:
    if not geoms:
        return
    path = c.beginPath()
    n = sum(_add_line(path, mp, g) for g in geoms)
    if not n:
        return
    c.saveState()
    c.setStrokeColor(_hex(color))
    c.setLineWidth(width)
    c.setLineCap(cap)
    c.setLineJoin(1)
    if dash:
        c.setDash(dash)
    c.drawPath(path, stroke=1, fill=0)
    c.restoreState()


def _hatch(c: Any, mp: _Map, geoms: list[Any], spacing: float = 3.0) -> None:
    """'Veri yok' polygons: light grey with diagonal hatching (never drawn as a value)."""
    if not geoms:
        return
    _fill_paths(c, mp, geoms, NO_DATA_FILL, None, alpha=0.85)
    path = c.beginPath()
    if not sum(_add_poly(path, mp, g) for g in geoms):
        return
    c.saveState()
    c.clipPath(path, stroke=0, fill=0, fillMode=1)
    c.setStrokeColor(_hex("#9c958a"))
    c.setLineWidth(0.35)
    x0, y0, x1, y1 = mp.fx, mp.fy, mp.fx + mp.fw, mp.fy + mp.fh
    span = (x1 - x0) + (y1 - y0)
    s = 0.0
    while s < span:
        c.line(x0 + s, y0, x0 + s - (y1 - y0), y1)
        s += spacing * MM
    c.restoreState()


class _Labels:
    """Greedy label placement: a label is skipped when it would overlap one already placed."""

    def __init__(self, frame: tuple[float, float, float, float]):
        self.boxes: list[tuple[float, float, float, float]] = []
        self.frame = frame

    def free(self, b: tuple[float, float, float, float]) -> bool:
        fx, fy, fw, fh = self.frame
        if b[0] < fx + 2 or b[1] < fy + 2 or b[2] > fx + fw - 2 or b[3] > fy + fh - 2:
            return False
        return not any(b[0] < o[2] and b[2] > o[0] and b[1] < o[3] and b[3] > o[1] for o in self.boxes)

    def place(self, c: Any, x: float, y: float, text: str, font: str, size: float, color: str = INK, bg_alpha: float = 0.72,
              spacing: float = 0.0) -> bool:
        from reportlab.pdfbase.pdfmetrics import stringWidth

        w = stringWidth(text, font, size) + spacing * max(0, len(text) - 1)
        pad = size * 0.22
        b = (x - w / 2 - pad, y - size * 0.32 - pad, x + w / 2 + pad, y + size * 0.78 + pad)
        if not self.free(b):
            return False
        self.boxes.append(b)
        c.saveState()
        c.setFillColor(_hex("#ffffff"))
        c.setFillAlpha(bg_alpha)
        c.roundRect(b[0], b[1], b[2] - b[0], b[3] - b[1], size * 0.25, stroke=0, fill=1)
        c.setFillAlpha(1)
        c.setFillColor(_hex(color))
        t = c.beginText()
        t.setTextOrigin(x - w / 2, y)
        t.setFont(font, size)
        if spacing:
            t.setCharSpace(spacing)
        t.textOut(text)
        c.drawText(t)
        c.restoreState()
        return True


def _subset(frame: Any, view: Any) -> Any:
    idx = frame.sindex.query(view, predicate="intersects")
    return frame.iloc[idx]


# --------------------------------------------------------------------------- page drawing
def draw_map(c: Any, data: PlotData, plan: dict[str, Any], bounds: tuple[float, float, float, float], scale: float,
             them: dict[str, Any] | None, *, index_tiles: list[dict[str, Any]] | None = None) -> list[tuple]:
    """Draws one map frame; returns the legend items actually used."""
    from shapely.geometry import box

    spec = plan["spec"]
    lang = spec["lang"]
    lay = plan["layout"]
    body, bold = _fonts()
    fs = lay["fs"]
    mp = _Map(bounds, lay["frame"], scale)
    fx, fy, fw, fh = mp.fx, mp.fy, mp.fw, mp.fh
    pad_m = 4.0 / mp.k                      # 4 pt of slack around the frame
    view = box(bounds[0] - pad_m, bounds[1] - pad_m, bounds[2] + pad_m, bounds[3] + pad_m)
    tol = 0.12 * scale / 1000.0             # 0.12 mm on paper
    layers = set(spec["layers"]) if index_tiles is None else {"mahalle", "ilce"}
    legend: list[tuple] = []
    labels = _Labels((fx, fy, fw, fh))

    c.saveState()
    clip = c.beginPath()
    clip.rect(fx, fy, fw, fh)
    c.clipPath(clip, stroke=0, fill=0)
    c.setFillColor(_hex(MAP_BG))
    c.rect(fx, fy, fw, fh, stroke=0, fill=1)

    mah = _subset(data.mahalle(), view)
    # thematic choropleth (mahalle) under everything else
    if them and them["kind"] in ("standards", "equity") and index_tiles is None:
        groups: dict[str, list[Any]] = {}
        nodata: list[Any] = []
        for uid, g in zip(mah["unit_id"], _clip_aligned(mah.geometry.values, view, tol)):
            if g is None:
                continue
            v = them["by_unit"].get(uid)
            col = _class_color(them["kind"], v)
            if col is None:
                nodata.append(g)
            else:
                groups.setdefault(col, []).append(g)
        for col, gs in groups.items():
            _fill_paths(c, mp, gs, col, None, alpha=0.78)
        _hatch(c, mp, nodata)
        legend.append(("them", them))
    # parks
    if "parks" in layers:
        try:
            parks = _subset(data.shade().parks(), view)
            _fill_paths(c, mp, _clip(parks.geometry.values, view, tol), PARK_FILL, PARK_EDGE, width=0.35)
            legend.append(("fill", PARK_FILL, PARK_EDGE, T(lang, "lg.park")))
        except Exception:  # noqa: BLE001 - the sheet stays readable without parks
            log.warning("plotsheet: parks unavailable", exc_info=True)
    # roads by hierarchy (minor roads only at large scales)
    if "roads" in layers:
        try:
            roads = _subset(data.roads_src(), view)
            ranks = roads["hierarchy_rank"].to_numpy(dtype=float) if "hierarchy_rank" in roads.columns else np.full(len(roads), 5.0)
            ranks = np.where(np.isfinite(ranks), np.clip(ranks, 1, 4), 4).astype(int)
            classes = [4, 3, 2, 1] if scale <= MINOR_ROADS_MAX_SCALE else [3, 2, 1]
            for rk in classes:
                sel = roads.geometry.values[ranks == rk]
                width, col = ROAD_STYLE[rk]
                width = width * (1.0 if scale <= 10000 else 0.8)
                _line_paths(c, mp, _clip(sel, view, tol), col, width)
            for rk in (1, 2, 3, 4):
                if rk in classes:
                    legend.append(("line", ROAD_STYLE[rk][1], ROAD_STYLE[rk][0], T(lang, f"lg.road{rk}")))
            if 4 not in classes:
                legend.append(("note", T(lang, "lg.road_minor_off")))
        except Exception:  # noqa: BLE001
            log.warning("plotsheet: roads unavailable", exc_info=True)
    # buildings shaded by height (only at 1:5,000 and larger scales)
    if "buildings" in layers:
        if scale <= BUILDINGS_MAX_SCALE:
            try:
                scene = data.shade().scene_for(view, pad=0.0)
                idx = scene.query(view)
                geoms = np.asarray([scene.geoms[i] for i in idx], dtype=object)
                hts = np.asarray([scene.heights[i] for i in idx], dtype=float)
                clipped = _clip_aligned(geoms, view, tol * 0.5)
                has_nh = False
                for lo, hi, col in BUILDING_CLASSES:
                    sel = [g for g, h in zip(clipped, hts) if g is not None and np.isfinite(h) and lo <= h < hi]
                    _fill_paths(c, mp, sel, col, "#7d766c", width=0.12)
                nh = [g for g, h in zip(clipped, hts) if g is not None and not np.isfinite(h)]
                if nh:
                    has_nh = True
                    _fill_paths(c, mp, nh, BUILDING_NO_H, "#9c958a", width=0.12)
                legend.append(("bld", has_nh))
            except Exception:  # noqa: BLE001
                log.warning("plotsheet: buildings unavailable", exc_info=True)
        else:
            legend.append(("note", T(lang, "lg.bld_off")))
    # boundaries
    if "mahalle" in layers:
        mgeoms = _clip(mah.geometry.values, view, tol)
        if index_tiles is None and scale <= 10000:
            _line_paths(c, mp, mgeoms, "#ffffff", 1.8)
        _line_paths(c, mp, mgeoms, MAH_EDGE, 0.6 if index_tiles is None else 0.3, dash=[2.2, 1.4])
        legend.append(("line_dash", MAH_EDGE, 0.6, T(lang, "lg.mahalle")))
    dist = _subset(data.districts(), view)
    if "ilce" in layers:
        _line_paths(c, mp, _clip(dist.geometry.values, view, tol), "#ffffff", 3.2)
        _line_paths(c, mp, _clip(dist.geometry.values, view, tol), ILCE_EDGE, 1.25, dash=[6, 1.6, 1.2, 1.6])
        legend.append(("line_ilce", ILCE_EDGE, 1.25, T(lang, "lg.ilce")))
    # candidates by type (or by robustness class)
    port_ids = set((plan.get("portfolio") or {}).get("ids") or [])
    pool = None
    if index_tiles is None and ("candidates" in layers or "portfolio" in layers or (them and them["kind"] == "robust")):
        try:
            pool = data.sites().pool()
        except Exception as exc:  # noqa: BLE001
            raise PlotUnavailable(f"Aday havuzu okunamadı: {safe_reason(exc)}") from exc
    if pool is not None and (("candidates" in layers) or (them and them["kind"] == "robust")):
        sub = _subset(pool, view)
        if them and them["kind"] == "robust":
            cls = them["by_candidate"]
            sub = sub[[cid in cls for cid in sub.index]]
            for key in ("nadir", "kosullu", "kararli", None):
                sel = sub[[cls.get(cid) == key for cid in sub.index]] if key else sub[[cls.get(cid) not in ROBUST_COLORS for cid in sub.index]]
                col = ROBUST_COLORS.get(key or "", NO_DATA_FILL)
                _draw_candidates(c, mp, sel, view, tol, col, scale)
            legend.append(("them", them))
        else:
            kinds = sub["candidate_type"].astype(str).to_numpy() if "candidate_type" in sub.columns else np.array([""] * len(sub))
            used = []
            for kind in ("connect", "protect", "upgrade", "create"):
                sel = sub[kinds == kind]
                if len(sel):
                    used.append(kind)
                _draw_candidates(c, mp, sel, view, tol, KIND_COLORS[kind], scale)
            legend.append(("cands", [k for k in ("create", "upgrade", "protect", "connect") if k in used] or ["create"]))
    if pool is not None and "portfolio" in layers and port_ids:
        sub = _subset(pool, view)
        sel = sub[[cid in port_ids for cid in sub.index]]
        polys = [g for g in _clip(sel.geometry.values, view, tol) if g.geom_type in ("Polygon", "MultiPolygon")]
        lines = [g for g in _clip(sel.geometry.values, view, tol) if g.geom_type not in ("Polygon", "MultiPolygon")]
        _fill_paths(c, mp, polys, None, "#ffffff", width=3.2)
        _fill_paths(c, mp, polys, None, INK, width=1.5)
        _line_paths(c, mp, lines, "#ffffff", 3.6)
        _line_paths(c, mp, lines, INK, 1.8)
        legend.append(("portfolio", plan["portfolio"]["solution_id"]))
        if scale <= LABEL_IDS_MAX_SCALE:
            for cid, g in zip(sel.index, sel.geometry.values):
                inter = g.intersection(view)
                if inter.is_empty:
                    continue
                p = inter.representative_point()
                x, y = mp.pt(p.x, p.y)
                labels.place(c, x, y + fs * 1.1, str(cid), bold, fs * 0.9, INK, bg_alpha=0.85)
    # labels: districts first (bold, spaced capitals), then mahalle names
    if "ilce" in layers:
        for name, g in zip(dist["name"], dist.geometry.values):
            inter = g.intersection(view)
            if inter.is_empty:
                continue
            p = inter.representative_point()
            x, y = mp.pt(p.x, p.y)
            size = fs * (1.75 if index_tiles is None else 1.45)
            labels.place(c, x, y, tr_upper(str(name)), bold, size, ILCE_EDGE, bg_alpha=0.6, spacing=size * 0.12)
    if "mahalle" in layers and index_tiles is None:
        from reportlab.pdfbase.pdfmetrics import stringWidth

        size = fs * (1.25 if scale <= 5000 else 1.02)
        order = np.argsort(-mah.geometry.area.to_numpy())
        for i in order:
            g = mah.geometry.values[i]
            inter = g.intersection(view)
            if inter.is_empty:
                continue
            bx = inter.bounds
            name = str(mah["name"].values[i])
            wpt = stringWidth(name, body, size)
            if (bx[2] - bx[0]) * mp.k < wpt * 0.8 or (bx[3] - bx[1]) * mp.k < size * 1.6:
                continue
            p = inter.representative_point()
            x, y = mp.pt(p.x, p.y)
            labels.place(c, x, y, name, body, size, "#4a443d")
    # sheet index: tile rectangles and numbers
    if index_tiles is not None:
        fur = data.fur()["geom"]
        _line_paths(c, mp, _clip([fur], view, tol), ILCE_EDGE, 1.6)
        region = _clip([plan["region"]], view, tol)
        polys = [g for g in region if g.geom_type in ("Polygon", "MultiPolygon")]
        _fill_paths(c, mp, polys, TEAL, TEAL, width=1.0, alpha=0.16)
        legend.append(("fill", "#c5e0db", TEAL, T(lang, "lg.region")))
        for tile in index_tiles:
            r = box(*tile["bounds"])
            _fill_paths(c, mp, [r], None, TILE_EDGE, width=1.1)
            cx, cy = r.centroid.x, r.centroid.y
            x, y = mp.pt(cx, cy)
            c.saveState()
            c.setFillColor(_hex(TILE_EDGE))
            c.setFont(bold, fs * 2.0)
            c.drawCentredString(x, y, str(tile["no"]))
            c.setFont(body, fs * 1.05)
            c.drawCentredString(x, y - fs * 1.4, tile["code"])
            c.restoreState()
        legend.append(("tile",))
    c.restoreState()   # end clip
    _frame_and_grid(c, mp, lay, scale)
    return legend


def _clip_aligned(geoms: Any, view: Any, tol: float) -> list[Any]:
    """Like _clip but keeps positions (None for empty), so values stay aligned with geometries."""
    import shapely

    arr = np.asarray(geoms, dtype=object)
    if not len(arr):
        return []
    arr = shapely.intersection(arr, view)
    if tol > 0:
        arr = shapely.simplify(arr, tol, preserve_topology=True)
    return [None if (g is None or g.is_empty) else g for g in arr]


def _class_color(kind: str, v: float | None) -> str | None:
    if v is None:
        return None
    if kind == "standards":
        return next(col for lo, hi, col in STANDARDS_BREAKS if lo <= v < hi) if v >= 0 else None
    from engine.ext_equity import TOL_PP

    if v < -TOL_PP:
        return EQUITY_BREAKS[0][2]
    if v <= TOL_PP:
        return EQUITY_BREAKS[1][2]
    if v < 2:
        return EQUITY_BREAKS[2][2]
    if v < 5:
        return EQUITY_BREAKS[3][2]
    if v < 15:
        return EQUITY_BREAKS[4][2]
    return EQUITY_BREAKS[5][2]


def _draw_candidates(c: Any, mp: _Map, sel: Any, view: Any, tol: float, color: str, scale: float) -> None:
    if not len(sel):
        return
    geoms = _clip(sel.geometry.values, view, tol)
    polys = [g for g in geoms if g.geom_type in ("Polygon", "MultiPolygon")]
    lines = [g for g in geoms if g.geom_type not in ("Polygon", "MultiPolygon")]
    _fill_paths(c, mp, polys, color, color, width=0.6 if scale <= 10000 else 0.35, alpha=0.55)
    _line_paths(c, mp, lines, color, 1.4 if scale <= 10000 else 0.8)


def _frame_and_grid(c: Any, mp: _Map, lay: dict[str, Any], scale: float) -> None:
    """Neat line, TM27 grid ticks on four sides, grid crosses inside and E/N labels (bottom, left)."""
    body, _ = _fonts()
    fs = lay["fs"]
    fx, fy, fw, fh = mp.fx, mp.fy, mp.fw, mp.fh
    gw, gh = fw / mp.k, fh / mp.k
    step = grid_interval(gw, gh)
    tick = 2.2 * MM
    c.saveState()
    c.setStrokeColor(_hex(INK))
    c.setLineWidth(0.9)
    c.rect(fx, fy, fw, fh, stroke=1, fill=0)
    c.setLineWidth(0.3)
    c.rect(fx - 0.9 * MM, fy - 0.9 * MM, fw + 1.8 * MM, fh + 1.8 * MM, stroke=1, fill=0)
    c.setStrokeColor(_hex(TICK_COLOR))
    c.setLineWidth(0.5)
    c.setFont(body, fs * 0.92)
    c.setFillColor(_hex(INK))
    from reportlab.pdfbase.pdfmetrics import stringWidth

    xs = [v for v in np.arange(math.ceil(mp.x0 / step) * step, mp.x1 + 1e-6, step)]
    ys = [v for v in np.arange(math.ceil(mp.y0 / step) * step, mp.y1 + 1e-6, step)]
    last = -1e9
    for e in xs:
        x = mp.fx + (e - mp.x0) * mp.k
        if x < fx + 0.5 or x > fx + fw - 0.5:
            continue
        c.line(x, fy, x, fy + tick)
        c.line(x, fy + fh, x, fy + fh - tick)
        label = f"E {int(round(e))}"
        w = stringWidth(label, body, fs * 0.92)
        if x - w / 2 > last + 3 and x - w / 2 > fx - 4 * MM and x + w / 2 < fx + fw + 2:
            c.drawCentredString(x, fy - 0.9 * MM - fs * 0.92 - 0.6 * MM, label)
            last = x + w / 2
    last = -1e9
    for n in ys:
        y = mp.fy + (n - mp.y0) * mp.k
        if y < fy + 0.5 or y > fy + fh - 0.5:
            continue
        c.line(fx, y, fx + tick, y)
        c.line(fx + fw, y, fx + fw - tick, y)
        label = f"N {int(round(n))}"
        w = stringWidth(label, body, fs * 0.92)
        if y - w / 2 > last + 3 and y + w / 2 < fy + fh + 2:
            c.saveState()
            c.translate(fx - 0.9 * MM - 1.2 * MM, y)
            c.rotate(90)
            c.drawCentredString(0, 0, label)
            c.restoreState()
            last = y + w / 2
    # grid crosses inside the frame
    c.setStrokeColor(_hex("#6f665c"))
    c.setLineWidth(0.35)
    arm = 1.6 * MM
    for e in xs:
        x = mp.fx + (e - mp.x0) * mp.k
        for n in ys:
            y = mp.fy + (n - mp.y0) * mp.k
            if fx + 4 * MM < x < fx + fw - 4 * MM and fy + 4 * MM < y < fy + fh - 4 * MM:
                c.line(x - arm, y, x + arm, y)
                c.line(x, y - arm, x, y + arm)
    c.restoreState()


def _nice_bar(max_m: float) -> tuple[float, int]:
    vals = (10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000, 25000, 50000)
    length = max((v for v in vals if v <= max_m), default=10)
    segs = 5 if str(int(length)).startswith("25") else 4
    return float(length), segs


def _len_label(m: float, lang: str) -> str:
    if m >= 1000:
        km = m / 1000
        return f"{num(km, lang, 0 if km == int(km) else 1)} km"
    return f"{num(m, lang, 0)} m"


def draw_strip(c: Any, plan: dict[str, Any], scale: float, legend: list[tuple], sheet_label: str, *, title: str, subtitle: str | None,
               analytic: bool) -> None:
    """Title block (left), legend (middle), numeric/graphic scale and north arrow (right)."""
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfbase.pdfmetrics import stringWidth

    spec = plan["spec"]
    lang = spec["lang"]
    lay = plan["layout"]
    body, bold = _fonts()
    fs = lay["fs"]
    sx, sy, sw, sh = (v * MM for v in lay["strip"])
    tw, lw = sw * 0.40, sw * 0.37
    bw = sw - tw - lw
    c.saveState()
    c.setStrokeColor(_hex(INK))
    c.setLineWidth(0.6)
    c.rect(sx, sy, sw, sh, stroke=1, fill=0)
    c.setLineWidth(0.35)
    c.line(sx + tw, sy, sx + tw, sy + sh)
    c.line(sx + tw + lw, sy, sx + tw + lw, sy + sh)
    pad = 2.4 * MM

    # ---------------- title block (shrinks to fit)
    port = plan.get("portfolio")
    run_txt = f"{port['solution_id']} · {port['run_id']}" if port else "—"
    date_txt = datetime.now(timezone.utc).strftime("%d.%m.%Y" if lang == "tr" else "%Y-%m-%d")
    rows = [(T(lang, "row.sheet"), sheet_label), (T(lang, "row.scale"), f"1:{num(scale, lang)}"), (T(lang, "row.run"), run_txt),
            (T(lang, "row.date"), date_txt), (T(lang, "row.crs"), T(lang, "crs"))]
    sources = [T(lang, "src.base")] + ([T(lang, "src.analytic")] if analytic else [])
    inner = tw - 2 * pad
    for f in (1.0, 0.92, 0.85, 0.78, 0.72, 0.66):
        ts, ss, rs, qs = fs * 1.75 * f, fs * 1.05 * f, fs * 0.98 * f, fs * 0.82 * f
        tl = simpleSplit(title, bold, ts, inner)[:2]
        sl = simpleSplit(subtitle, body, ss, inner)[:2] if subtitle else []
        label_w = max(stringWidth(a, body, rs) for a, _ in rows) + 1.6 * MM
        rl = [(a, _wrap_hard(b, body, rs, inner - label_w, 2)) for a, b in rows]
        srcl = [ln for s in sources for ln in simpleSplit(s, body, qs, inner)]
        h = len(tl) * ts * 1.15 + len(sl) * ss * 1.2 + 0.8 * MM + sum(len(v) for _, v in rl) * rs * 1.25 + 0.8 * MM + len(srcl) * qs * 1.2 \
            + (fs * 1.0 * f * 1.4 if analytic else 0)
        if h <= sh - 2 * pad:
            break
    y = sy + sh - pad
    c.setFillColor(_hex(INK))
    for ln in tl:
        y -= ts
        c.setFont(bold, ts)
        c.drawString(sx + pad, y, ln)
        y -= ts * 0.15
    c.setFillColor(_hex(MUTED))
    for ln in sl:
        y -= ss
        c.setFont(body, ss)
        c.drawString(sx + pad, y, ln)
        y -= ss * 0.2
    y -= 0.8 * MM
    for a, vals in rl:
        for j, v in enumerate(vals):
            y -= rs
            if j == 0:
                c.setFillColor(_hex(MUTED))
                c.setFont(body, rs)
                c.drawString(sx + pad, y, a)
            c.setFillColor(_hex(INK))
            c.setFont(body, rs)
            c.drawString(sx + pad + label_w, y, v)
            y -= rs * 0.25
    y -= 0.8 * MM
    c.setFillColor(_hex(MUTED))
    for ln in srcl:
        y -= qs
        c.setFont(body, qs)
        c.drawString(sx + pad, y, ln)
        y -= qs * 0.2
    if analytic:
        y -= fs * f * 1.1
        c.setFillColor(_hex(TERRA))
        c.setFont(bold, fs * f)
        c.drawString(sx + pad, y, T(lang, "claim"))

    # ---------------- legend
    _draw_legend(c, plan, legend, sx + tw, sy, lw, sh, pad)

    # ---------------- scale block
    bx = sx + tw + lw
    c.setFillColor(_hex(MUTED))
    c.setFont(body, fs * 0.95)
    c.drawString(bx + pad, sy + sh - pad - fs, T(lang, "scale"))
    c.setFillColor(_hex(INK))
    big = min(fs * 2.3, (bw - 2 * pad - 12 * MM) / max(1, stringWidth(f"1:{num(scale, lang)}", bold, 1)))
    c.setFont(bold, big)
    c.drawString(bx + pad, sy + sh - pad - fs - 1.2 * MM - big, f"1:{num(scale, lang)}")
    # north arrow (grid north) at top right of the block
    ax, ay = bx + bw - pad - 4.2 * MM, sy + sh - pad - 12.5 * MM
    p = c.beginPath()
    p.moveTo(ax, ay + 10 * MM)
    p.lineTo(ax - 2.6 * MM, ay)
    p.lineTo(ax, ay + 2.6 * MM)
    p.close()
    c.setFillColor(_hex(INK))
    c.setStrokeColor(_hex(INK))
    c.setLineWidth(0.6)
    c.drawPath(p, stroke=1, fill=1)
    p = c.beginPath()
    p.moveTo(ax, ay + 10 * MM)
    p.lineTo(ax + 2.6 * MM, ay)
    p.lineTo(ax, ay + 2.6 * MM)
    p.close()
    c.setFillColor(_hex("#ffffff"))
    c.drawPath(p, stroke=1, fill=1)
    c.setFillColor(_hex(INK))
    c.setFont(bold, fs * 1.3)
    c.drawCentredString(ax, ay + 10.8 * MM, T(lang, "north"))
    c.setFillColor(_hex(MUTED))
    c.setFont(body, fs * 0.72)
    c.drawRightString(bx + bw - pad, ay - fs * 0.95, T(lang, "grid_north"))
    # graphic scale bar: 0 … L, alternating black / white segments
    avail = bw - 2 * pad - 4 * MM
    length, segs = _nice_bar(avail / MM * scale / 1000.0)
    bar_w = length * 1000.0 / scale * MM
    bar_h = 1.6 * MM
    bar_x, bar_y = bx + pad + 1 * MM, sy + pad + fs * 2.2 + 3.2 * MM
    seg = bar_w / segs
    for i in range(segs):
        c.setFillColor(_hex(BAR_FILL if i % 2 == 0 else "#ffffff"))
        c.rect(bar_x + i * seg, bar_y, seg, bar_h, stroke=0, fill=1)
    c.setStrokeColor(_hex(BAR_OUTLINE))
    c.setLineWidth(0.5)
    c.rect(bar_x, bar_y, bar_w, bar_h, stroke=1, fill=0)
    c.setFillColor(_hex(INK))
    c.setFont(body, fs * 0.85)
    c.drawCentredString(bar_x, bar_y + bar_h + 1.0 * MM, "0")
    c.drawCentredString(bar_x + bar_w / 2, bar_y + bar_h + 1.0 * MM, _len_label(length / 2, lang).split(" ")[0])
    c.drawCentredString(bar_x + bar_w, bar_y + bar_h + 1.0 * MM, _len_label(length, lang))
    c.setFillColor(_hex(MUTED))
    c.setFont(body, fs * 0.78)
    c.drawString(bx + pad, bar_y - fs * 0.9 - 0.8 * MM, T(lang, "graphic"))
    for k, ln in enumerate(simpleSplit(T(lang, "print"), body, fs * 0.72, bw - 2 * pad)[:2]):
        c.drawString(bx + pad, sy + pad + fs * 0.75 - k * fs * 0.85 + fs * 0.6, ln)
    c.restoreState()


def _wrap_hard(text: str, font: str, size: float, width: float, max_lines: int) -> list[str]:
    """Word wrap that also breaks tokens longer than the width (run ids); the last line ends with … when cut."""
    from reportlab.pdfbase.pdfmetrics import stringWidth

    lines: list[str] = []
    cur = ""
    for word in str(text).split(" "):
        cand = f"{cur} {word}" if cur else word
        if stringWidth(cand, font, size) <= width:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        cur = ""
        for ch in word:
            if stringWidth(cur + ch, font, size) > width and cur:
                lines.append(cur)
                cur = ""
            cur += ch
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        last = lines[max_lines - 1]
        while last and stringWidth(last + "…", font, size) > width:
            last = last[:-1]
        lines = lines[:max_lines - 1] + [last + "…"]
    return lines or ["—"]


def _legend_items(plan: dict[str, Any], legend: list[tuple]) -> list[tuple]:
    """Flattens the draw-time legend into rows: (swatch kind, style…, label)."""
    lang = plan["spec"]["lang"]
    out: list[tuple] = []
    seen = set()
    for item in legend:
        key = item[0] if item[0] not in ("line", "note", "fill") else item
        if key in seen:
            continue
        seen.add(key)
        kind = item[0]
        if kind == "them":
            th = item[1]
            if th["kind"] == "standards":
                out.append(("head", T(lang, "lg.std", when=T(lang, f"lg.std.{th['when']}"))))
                for lo, hi, col in STANDARDS_BREAKS:
                    lab = f"< {num(hi, lang)}" if lo == 0 else (f"≥ {num(lo, lang)}" if hi == math.inf else f"{num(lo, lang)} – {num(hi, lang)}")
                    out.append(("fill", col, None, lab))
                out.append(("hatch", T(lang, "lg.nodata")))
            elif th["kind"] == "equity":
                out.append(("head", T(lang, "lg.eq", sid=th["sid"])))
                labs = [T(lang, "lg.eq.loss"), T(lang, "lg.eq.none"), "0,5 – 2" if lang == "tr" else "0.5 – 2", "2 – 5", "5 – 15", "≥ 15"]
                for (_, _, col), lab in zip(EQUITY_BREAKS, labs):
                    out.append(("fill", col, None, lab))
                out.append(("hatch", T(lang, "lg.nodata")))
            else:
                out.append(("head", T(lang, "lg.rob", mode=T(lang, f"rob.mode.{th['mode']}"))))
                for key2 in ("kararli", "kosullu", "nadir"):
                    out.append(("fill", ROBUST_COLORS[key2], ROBUST_COLORS[key2], T(lang, f"rob.{key2}")))
        elif kind == "fill":
            out.append(("fill", item[1], item[2], item[3]))
        elif kind in ("line", "line_dash", "line_ilce"):
            out.append((kind, item[1], item[2], item[3]))
        elif kind == "bld":
            out.append(("head", T(lang, "lg.bld")))
            labs = ["< 6 m", "6 – 12 m", "12 – 21 m", "21 – 30 m", "≥ 30 m"]
            for (_, _, col), lab in zip(BUILDING_CLASSES, labs):
                out.append(("fill", col, "#7d766c", lab))
            if item[1]:
                out.append(("fill", BUILDING_NO_H, "#9c958a", T(lang, "lg.bld_nh")))
        elif kind == "cands":
            out.append(("head", T(lang, "lg.cand")))
            for k in item[1]:
                out.append(("fill", KIND_COLORS[k], KIND_COLORS[k], T(lang, f"kind.{k}")))
        elif kind == "portfolio":
            out.append(("outline", INK, None, T(lang, "lg.portfolio", sid=item[1])))
        elif kind == "tile":
            out.append(("outline", TILE_EDGE, None, T(lang, "lg.tile")))
        elif kind == "note":
            out.append(("note", item[1]))
    # notes last
    return [r for r in out if r[0] != "note"] + [r for r in out if r[0] == "note"]


def _legend_slots(items: list[tuple], per_col: int) -> list[tuple[int, int]]:
    """(column, row) for each legend row; a heading never ends a column (it moves to the top of the next one)."""
    out, col, row = [], 0, 0
    for r in items:
        if row >= per_col or (r[0] == "head" and row >= per_col - 2 and per_col > 3):
            col, row = col + 1, 0
        out.append((col, row))
        row += 1
    return out


def _draw_legend(c: Any, plan: dict[str, Any], legend: list[tuple], x: float, y: float, w: float, h: float, pad: float) -> None:
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfbase.pdfmetrics import stringWidth

    lang = plan["spec"]["lang"]
    body, bold = _fonts()
    fs = plan["layout"]["fs"]
    items = _legend_items(plan, legend)
    c.setFillColor(_hex(MUTED))
    c.setFont(body, fs * 0.95)
    c.drawString(x + pad, y + h - pad - fs, T(lang, "legend"))
    top = y + h - pad - fs - 1.6 * MM
    avail_h = top - (y + pad)
    main = [r for r in items if r[0] != "note"]
    notes = [r for r in items if r[0] == "note"]
    for f in (1.0, 0.92, 0.85, 0.78, 0.72, 0.66, 0.6):
        size = fs * 0.86 * f
        line = size * 1.42
        note_lines = [ln for r in notes for ln in simpleSplit(r[1], body, size * 0.92, w - 2 * pad)]
        rows_h = avail_h - len(note_lines) * size * 1.15
        per_col = max(1, int(rows_h // line))
        slots = _legend_slots(main, per_col)
        cols = (slots[-1][0] + 1) if slots else 1
        col_w = (w - 2 * pad) / cols
        sw_w = 4.6 * MM * f
        widest = max([stringWidth(r[-1], bold if r[0] == "head" else body, size) + (0 if r[0] == "head" else sw_w + 1.4 * MM)
                      for r in main] or [0])
        if widest <= col_w - 1 * MM and cols <= 4:
            break
    for (col, row), r in zip(slots, main):
        cx = x + pad + col * col_w
        cy = top - (row + 1) * line + line * 0.3
        kind = r[0]
        label = r[-1]
        if kind == "head":
            c.setFillColor(_hex(INK))
            c.setFont(bold, size)
            text = simpleSplit(label, bold, size, col_w - 1 * MM)[0]
            c.drawString(cx, cy, text)
            continue
        sx, sy, shh = cx, cy - size * 0.1, size * 0.95
        c.saveState()
        if kind == "fill":
            c.setFillColor(_hex(r[1]))
            if r[2]:
                c.setStrokeColor(_hex(r[2]))
                c.setLineWidth(0.4)
            c.rect(sx, sy, sw_w, shh, stroke=1 if r[2] else 0, fill=1)
        elif kind == "hatch":
            c.setFillColor(_hex(NO_DATA_FILL))
            c.rect(sx, sy, sw_w, shh, stroke=0, fill=1)
            p = c.beginPath()
            p.rect(sx, sy, sw_w, shh)
            c.clipPath(p, stroke=0, fill=0)
            c.setStrokeColor(_hex("#9c958a"))
            c.setLineWidth(0.35)
            for k in range(-2, 8):
                c.line(sx + k * 1.4 * MM, sy, sx + k * 1.4 * MM - shh, sy + shh)
        elif kind == "outline":
            c.setStrokeColor(_hex(r[1]))
            c.setLineWidth(1.2)
            c.rect(sx, sy, sw_w, shh, stroke=1, fill=0)
        elif kind in ("line", "line_dash", "line_ilce"):
            c.setStrokeColor(_hex(r[1]))
            c.setLineWidth(float(r[2]))
            if kind == "line_dash":
                c.setDash([2.2, 1.4])
            if kind == "line_ilce":
                c.setDash([6, 1.6, 1.2, 1.6])
            c.line(sx, sy + shh / 2, sx + sw_w, sy + shh / 2)
        c.restoreState()
        c.setFillColor(_hex(INK))
        c.setFont(body, size)
        text = simpleSplit(label, body, size, col_w - sw_w - 2 * MM)[0] if stringWidth(label, body, size) > col_w - sw_w - 2 * MM else label
        c.drawString(sx + sw_w + 1.4 * MM, cy, text)
    ny = y + pad + len(note_lines) * size * 1.15 - size
    c.setFillColor(_hex(MUTED))
    c.setFont(body, size * 0.92)
    for ln in note_lines:
        c.drawString(x + pad, ny, ln)
        ny -= size * 1.15


# --------------------------------------------------------------------------- PDF
def render_pdf(data: PlotData, plan: dict[str, Any], progress: Callable[[int, int], None] | None = None,
               max_pages: int | None = None) -> tuple[bytes, dict[str, Any]]:
    from reportlab.pdfgen.canvas import Canvas

    t0 = time.perf_counter()
    spec = plan["spec"]
    lang = spec["lang"]
    lay = plan["layout"]
    tiles = plan["tiles"]
    them = data.thematic(plan)
    analytic = bool(them) or any(layer in spec["layers"] for layer in ANALYTIC_LAYERS)
    title = spec.get("title") or plan["default_title"]
    multi = len(tiles) > 1
    pages = (1 + len(tiles)) if multi else 1
    if max_pages is not None:
        pages = min(pages, max_pages)
    W, H = lay["page"]
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(W * MM, H * MM), pageCompression=1)
    c.setTitle(f"{T(lang, 'doc')} · {title}")
    c.setAuthor("PARETİZ")
    c.setSubject(f"EPSG:{ANALYSIS_EPSG} · 1:{plan['scale']} · {spec['paper']} {spec['orientation']}")
    c.setKeywords([f"scale=1:{plan['scale']}", f"crs=EPSG:{ANALYSIS_EPSG}", f"sheets={len(tiles)}"])
    c.setCreator("PARETİZ engine.ext_plotsheet")
    done = 0
    if progress:
        progress(0, pages)

    def page_border() -> None:
        m = lay["margin"] * 0.5 * MM
        c.setStrokeColor(_hex(RULE))
        c.setLineWidth(0.4)
        c.rect(m, m, W * MM - 2 * m, H * MM - 2 * m, stroke=1, fill=0)
        body, _ = _fonts()
        c.setFont(body, lay["fs"] * 0.7)
        c.setFillColor(_hex(MUTED))
        c.drawRightString(W * MM - m - 1.5 * MM, m + 1.2 * MM, T(lang, "page", page=done + 1, total=pages_total))

    pages_total = (1 + len(tiles)) if multi else 1
    if multi:
        # index page: whole tiling grid at a fitted scale
        xs = [t["bounds"][0] for t in tiles] + [t["bounds"][2] for t in tiles]
        ys = [t["bounds"][1] for t in tiles] + [t["bounds"][3] for t in tiles]
        gb = (min(xs), min(ys), max(xs), max(ys))
        iscale = fit_scale(lay, gb[2] - gb[0], gb[3] - gb[1], pad=1.04)
        gw, gh = sheet_ground(lay, iscale)
        cx, cy = (gb[0] + gb[2]) / 2, (gb[1] + gb[3]) / 2
        ib = (cx - gw / 2, cy - gh / 2, cx + gw / 2, cy + gh / 2)
        legend = draw_map(c, data, plan, ib, iscale, None, index_tiles=tiles)
        sub = T(lang, "index_sub", n=len(tiles), scale=num(plan["scale"], lang), paper=spec["paper"], orient=T(lang, spec["orientation"]))
        draw_strip(c, plan, iscale, legend, T(lang, "index_no", n=len(tiles)), title=f"{title} · {T(lang, 'index_title')}",
                   subtitle=" · ".join(v for v in (spec.get("subtitle"), sub) if v), analytic=analytic)
        page_border()
        c.showPage()
        done += 1
        if progress:
            progress(done, pages)
    for tile in tiles:
        if done >= pages:
            break
        legend = draw_map(c, data, plan, tile["bounds"], plan["scale"], them)
        label = T(lang, "sheet_no", no=tile["no"], n=len(tiles), code=tile["code"]) if multi else T(lang, "sheet_one")
        draw_strip(c, plan, plan["scale"], legend, label, title=title, subtitle=spec.get("subtitle"), analytic=analytic)
        page_border()
        c.showPage()
        done += 1
        if progress:
            progress(done, pages)
    c.save()
    meta = {"pages": done, "sheets": len(tiles), "scale": plan["scale"], "seconds": round(time.perf_counter() - t0, 2)}
    return buf.getvalue(), meta


def preview_png(data: PlotData, plan: dict[str, Any], dpi: int = 40) -> bytes:
    """First page (index page when tiled) at low resolution."""
    pdf, _ = render_pdf(data, plan, max_pages=1)
    try:
        import pymupdf
    except ImportError:  # pragma: no cover
        import fitz as pymupdf  # type: ignore[no-redef]
    doc = pymupdf.open(stream=pdf, filetype="pdf")
    return doc[0].get_pixmap(dpi=max(20, min(int(dpi), 72))).tobytes("png")


def plan_public(plan: dict[str, Any]) -> dict[str, Any]:
    """JSON summary of a plan: scale, sheet size and the tiles as EPSG:4326 GeoJSON (for the map footprint)."""
    import geopandas as gpd
    from shapely.geometry import box, mapping

    lay = plan["layout"]
    tiles = plan["tiles"]
    geo = gpd.GeoSeries([box(*t["bounds"]).segmentize(200) for t in tiles], crs=ANALYSIS_EPSG).to_crs(4326) if tiles else []
    feats = [{"type": "Feature", "properties": {"no": t["no"], "code": t["code"]}, "geometry": mapping(g)} for t, g in zip(tiles, geo)]
    gw, gh = plan["sheet_ground_m"]
    spec = plan["spec"]
    return {"scale": plan["scale"], "fit": plan["fit"], "paper": spec["paper"], "orientation": spec["orientation"],
            "page_mm": list(lay["page"]), "frame_mm": [round(v, 2) for v in lay["frame"]],
            "sheet_ground_m": [round(gw, 1), round(gh, 1)], "sheets": len(tiles), "pages": len(tiles) + (1 if len(tiles) > 1 else 0),
            "max_sheets": MAX_SHEETS, "clipped_to_fur": plan["clipped"], "title": spec.get("title") or plan["default_title"],
            "buildings_drawn": "buildings" in spec["layers"] and plan["scale"] <= BUILDINGS_MAX_SCALE,
            "tiles": {"type": "FeatureCollection", "features": feats}}


# --------------------------------------------------------------------------- jobs
class PlotJobs:
    """In-process multi-sheet builds polled by job id (one worker; at most two queued or running)."""

    def __init__(self, data: PlotData, keep: int = 6):
        self.data = data
        self.keep = keep
        self.jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._sem = threading.Semaphore(1)

    def active(self) -> int:
        with self._lock:
            return sum(1 for j in self.jobs.values() if j["status"] in ("queued", "running"))

    def start(self, plan: dict[str, Any]) -> dict[str, Any]:
        spec = plan["spec"]
        job_id = uuid.uuid4().hex[:12]
        n = len(plan["tiles"])
        job = {"job_id": job_id, "lang": spec["lang"], "status": "queued", "done": 0, "total": n + (1 if n > 1 else 0), "sheets": n,
               "scale": plan["scale"], "paper": spec["paper"], "orientation": spec["orientation"], "error": None,
               "started": time.time(), "seconds": None, "pdf": None, "title": spec.get("title") or plan["default_title"],
               "run_id": spec.get("run_id"), "solution_id": spec.get("solution_id")}
        with self._lock:
            if sum(1 for j in self.jobs.values() if j["status"] in ("queued", "running")) >= MAX_ACTIVE_JOBS:
                raise PlotBusy(f"Aynı anda en çok {MAX_ACTIVE_JOBS} pafta işi kuyrukta ya da çalışıyor olabilir; biri bitince yeniden deneyin.")
            self.jobs[job_id] = job
            finished = [k for k, j in self.jobs.items() if j["status"] in ("done", "error")]
            for k in finished[:-self.keep]:
                self.jobs.pop(k, None)

        def run_job() -> None:
            with self._sem:
                job["status"] = "running"
                try:
                    def prog(done: int, total: int) -> None:
                        job["done"], job["total"] = done, total
                    pdf, meta = render_pdf(self.data, plan, progress=prog)
                    job.update({"pdf": pdf, "seconds": meta["seconds"], "status": "done"})
                except Exception as exc:  # noqa: BLE001 - reported to the poller
                    log.exception("plotsheet job %s failed", job_id)
                    job["status"], job["error"] = "error", safe_reason(exc)

        threading.Thread(target=run_job, name=f"plotsheet-{job_id}", daemon=True).start()
        return self.public(job)

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self.jobs.get(job_id)
        if job is None:
            raise PlotNotFound("Böyle bir pafta işi yok.")
        return job

    @staticmethod
    def public(job: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in job.items() if k != "pdf"} | {"ready": job["pdf"] is not None}
