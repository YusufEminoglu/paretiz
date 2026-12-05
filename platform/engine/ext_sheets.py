"""Müdahale Föyleri / Intervention Sheets (``engine.ext_sheets``).

One A4 project sheet per intervention of a published portfolio (or of a typed
candidate list of at most 60), after a cover and an index page:

* header: id, type, ilçe, mahalle, area (m² and ha), relative cost proxy,
* site map at about 1:2,500 in EPSG:5253 (candidate polygon, building footprints
  shaded by height, roads, existing parks, scale bar, north arrow) and a small
  location map with the 400/800 m rings,
* key figures (population within 400/800 m, nearest existing park, persons newly
  within 5/10/15 min if the site were added alone, selection share on the gündelik
  and afet fronts and robustness class, a 25 July shade summary, implementability
  fields from the run contract and candidate table) and a short neutral paragraph.

Every figure is read from the engines other extensions already hold (sites,
robustness, shade, run explorer); nothing is optimised or ranked. A value that
cannot be read prints "Veri yok" / "No data", never 0.
"""

from __future__ import annotations

import io
import logging
import math
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from datetime import date, datetime, timezone
from html import escape as _esc
from typing import Any, Callable

import numpy as np

MAX_TYPED = 60
MAX_RAW_ITEMS = 500           # raw typed items rejected before any dedupe work
MAX_RAW_CHARS = 64 * 1024     # raw typed text (or summed item lengths) rejected above this
MAX_ACTIVE_JOBS = 2           # queued + running sheet jobs; more -> SheetsBusy (HTTP 429)
INDEX_ROWS = 60  # index rows per page; more rows continue on the next index page
MAX_PORTFOLIO = 400
SHADE_YEAR = 2026
SHADE_DAY = (7, 25)
SHADE_BUDGET_S = 2.0
ROBUST_THRESHOLD = 0.5
RINGS_M = (400, 800)
SCALES = (2500, 5000, 10000, 20000)
MAP_W_MM, MAP_H_MM = 182.0, 104.0
INSET_MM = 58.0
KIND_COLORS = {"create": "#14756a", "upgrade": "#c96e52", "protect": "#5b7fb8", "connect": "#9a6fb0"}


class SheetsNotFound(LookupError):
    """Unknown run, solution, candidate or job."""


class SheetsInvalid(ValueError):
    """Bad request (no candidates, too many typed ids, bad language)."""


class SheetsBusy(RuntimeError):
    """Too many queued or running sheet jobs (HTTP 429)."""


log = logging.getLogger("paretiz.ext.sheets")
_PATH_RE = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/(?:Users|home|tmp|var|mnt|private|opt|srv)/)[^\s'\",;)]*")


def safe_reason(exc: BaseException, limit: int = 160) -> str:
    """Short client-facing failure text: message with local paths removed + exception class (full text is logged)."""
    text = _PATH_RE.sub("<yol>", str(exc).strip())
    text = " ".join(text.split())[:limit]
    name = exc.__class__.__name__
    return f"{text} ({name})" if text else name


STRINGS: dict[str, dict[str, str]] = {
    "tr": {
        "title": "Müdahale Föyleri",
        "subtitle": "Her müdahale için bir sayfalık proje föyü",
        "footer": "Keşifsel ve yayımlanmış kanıt derlemesi · tez sonucu yalnız paretiz_core koşusudur",
        "page": "Sayfa {page} / {total}",
        "no_data": "Veri yok",
        "source.portfolio": "Kaynak: yayımlanmış portföy {sid} · koşu {run}",
        "source.typed": "Kaynak: kullanıcının girdiği aday listesi ({n} aday) · başvuru koşusu {run}",
        "cover.count": "{n} föy",
        "cover.date": "Derleme tarihi",
        "cover.claims": "İddia sınırı",
        "cover.claim.1": "Föyler yayımlanmış dosyalardan derlenmiş betimleyici kayıtlardır; adaylar sıralanmaz ve hiçbiri öncelikli diye işaretlenmez.",
        "cover.claim.2": "Maliyet bağıl bir vekildir (relative_proxy_only), TL karşılığı değildir; uygulanabilirlik alanları kanıta dayalı sınıflamadır, hukuki tespit değildir.",
        "cover.claim.3": "Tek başına ekleme etkisi yayımlanmış yaya OD'si üzerinde keşifsel ölçüdür; kapasiteli modelin U amacı değildir.",
        "cover.claim.4": "Gölge özeti bina yüksekliklerinden düz çatılı prizma varsayımıyla hesaplanır; yüksekliği olmayan bina modele girmez.",
        "index": "Föy dizini",
        "col.no": "No",
        "col.id": "Aday",
        "col.kind": "Tür",
        "col.ilce": "İlçe",
        "col.mahalle": "Mahalle",
        "col.area": "Alan (m²)",
        "col.cost": "Bağıl maliyet",
        "col.page": "Sayfa",
        "kind.create": "Oluştur",
        "kind.upgrade": "İyileştir",
        "kind.protect": "Koru",
        "kind.connect": "Bağla",
        "head.area": "{m2} m² · {ha} ha",
        "head.cost": "Bağıl maliyet {q}",
        "map.title": "Yakın çevre · ölçek ≈ 1:{scale} · EPSG:5253",
        "map.inset": "Konum · 400 ve 800 m halkaları",
        "map.site": "Aday alanı",
        "map.building": "Bina (yükseklik)",
        "map.building_nh": "Bina (yükseklik yok)",
        "map.park": "Mevcut park",
        "map.road": "Yol",
        "map.ring": "400 / 800 m",
        "map.north": "K",
        "sec.figures": "Temel göstergeler",
        "sec.impl": "Uygulanabilirlik",
        "sec.text": "Özet",
        "f.pop400": "400 m içindeki nüfus",
        "f.pop800": "800 m içindeki nüfus",
        "f.nearest": "En yakın mevcut parka uzaklık",
        "f.new5": "Tek başına eklenirse 5 dk içine yeni giren kişi",
        "f.new10": "Tek başına eklenirse 10 dk içine yeni giren kişi",
        "f.new15": "Tek başına eklenirse 15 dk içine yeni giren kişi",
        "f.new10e": "Afet kipinde 10 dk içine yeni giren kişi",
        "f.share_g": "Gündelik cephede seçim payı",
        "f.share_a": "Afet cephesinde seçim payı",
        "f.class_g": "Sağlamlık sınıfı (gündelik, eşik 0,5)",
        "f.class_a": "Sağlamlık sınıfı (afet, eşik 0,5)",
        "f.shade": "Gölgeli alan payı, 25 Temmuz 06–20 ortalaması",
        "f.cool": "Gölgeli alan payı, 25 Temmuz 12–16 ortalaması",
        "f.freq_run": "Bu koşudaki seçim sıklığı",
        "i.audit": "Denetim sınıfı",
        "i.own": "Mülkiyet sınıfı",
        "i.public": "İBB mülkiyeti payı",
        "i.acq": "Edinim gerekebilecek pay",
        "i.instr": "Uygulama aracı",
        "i.plan": "Plan sınıfı",
        "i.flags": "Senaryo işaretleri",
        "i.none": "yok",
        "unit.m": "{v} m",
        "unit.persons": "{v} kişi",
        "cls.kararli": "Her senaryoda",
        "cls.kosullu": "Koşullu",
        "cls.nadir": "Nadir",
        "txt.intro": "{id}, {ilce} ilçesi {mahalle} mahallesinde {area} m² büyüklüğünde bir {kind} adayıdır.",
        "txt.kind.create": "yeni park",
        "txt.kind.upgrade": "mevcut alan iyileştirme",
        "txt.kind.protect": "koruma",
        "txt.kind.connect": "bağlantı",
        "txt.pop": "Alanın 400 m çevresinde yaklaşık {p400} kişi, 800 m çevresinde {p800} kişi yaşar.",
        "txt.nearest": "En yakın mevcut parka düz uzaklığı {d} m'dir.",
        "txt.new": "Tek başına eklendiğinde yaya ağında 10 dakika içine yeni giren nüfus {n10} kişidir.",
        "txt.share": "Gündelik kipin Pareto cephesindeki seçim payı {g}, afet kipindeki payı {a} olarak okunur.",
        "txt.missing": "Okunamayan göstergeler föyde Veri yok olarak gösterilmiştir.",
        "failed": "Bu föy oluşturulamadı: {reason}",
    },
    "en": {
        "title": "Intervention Sheets",
        "subtitle": "One-page project sheet for each intervention",
        "footer": "Exploratory compilation of published evidence · the thesis result is the paretiz_core run only",
        "page": "Page {page} / {total}",
        "no_data": "No data",
        "source.portfolio": "Source: published portfolio {sid} · run {run}",
        "source.typed": "Source: candidate list entered by the user ({n} candidates) · reference run {run}",
        "cover.count": "{n} sheets",
        "cover.date": "Compiled on",
        "cover.claims": "Claim boundary",
        "cover.claim.1": "The sheets are descriptive records compiled from published files; candidates are not ranked and none is marked as a priority.",
        "cover.claim.2": "Cost is a relative proxy (relative_proxy_only), not Turkish lira; implementability fields are evidence-based classes, not legal determinations.",
        "cover.claim.3": "The added-alone effect is an exploratory measure on the published walking OD, not the capacitated model's U objective.",
        "cover.claim.4": "The shade summary assumes flat-roofed prisms from building heights; buildings without a height are left out.",
        "index": "Sheet index",
        "col.no": "No",
        "col.id": "Candidate",
        "col.kind": "Type",
        "col.ilce": "District",
        "col.mahalle": "Neighbourhood",
        "col.area": "Area (m²)",
        "col.cost": "Relative cost",
        "col.page": "Page",
        "kind.create": "Create",
        "kind.upgrade": "Upgrade",
        "kind.protect": "Protect",
        "kind.connect": "Connect",
        "head.area": "{m2} m² · {ha} ha",
        "head.cost": "Relative cost {q}",
        "map.title": "Surroundings · scale ≈ 1:{scale} · EPSG:5253",
        "map.inset": "Location · 400 and 800 m rings",
        "map.site": "Candidate site",
        "map.building": "Building (height)",
        "map.building_nh": "Building (no height)",
        "map.park": "Existing park",
        "map.road": "Road",
        "map.ring": "400 / 800 m",
        "map.north": "N",
        "sec.figures": "Key figures",
        "sec.impl": "Implementability",
        "sec.text": "Summary",
        "f.pop400": "Population within 400 m",
        "f.pop800": "Population within 800 m",
        "f.nearest": "Distance to the nearest existing park",
        "f.new5": "Persons newly within 5 min if added alone",
        "f.new10": "Persons newly within 10 min if added alone",
        "f.new15": "Persons newly within 15 min if added alone",
        "f.new10e": "Newly within 10 min, disaster mode",
        "f.share_g": "Selection share on the daily front",
        "f.share_a": "Selection share on the disaster front",
        "f.class_g": "Robustness class (daily, threshold 0.5)",
        "f.class_a": "Robustness class (disaster, threshold 0.5)",
        "f.shade": "Shaded share, 25 July 06–20 mean",
        "f.cool": "Shaded share, 25 July 12–16 mean",
        "f.freq_run": "Selection frequency in this run",
        "i.audit": "Audit class",
        "i.own": "Ownership class",
        "i.public": "Share in metropolitan ownership",
        "i.acq": "Share likely to need acquisition",
        "i.instr": "Implementation instrument",
        "i.plan": "Plan class",
        "i.flags": "Scenario flags",
        "i.none": "none",
        "unit.m": "{v} m",
        "unit.persons": "{v} persons",
        "cls.kararli": "Every scenario",
        "cls.kosullu": "Conditional",
        "cls.nadir": "Rare",
        "txt.intro": "{id} is a {kind} candidate of {area} m² in {mahalle}, {ilce}.",
        "txt.kind.create": "new park",
        "txt.kind.upgrade": "existing-space upgrade",
        "txt.kind.protect": "protection",
        "txt.kind.connect": "connection",
        "txt.pop": "About {p400} people live within 400 m of the site and {p800} within 800 m.",
        "txt.nearest": "The straight-line distance to the nearest existing park is {d} m.",
        "txt.new": "Added alone, it brings {n10} people newly within a 10-minute walk on the network.",
        "txt.share": "Its selection share is {g} on the daily Pareto front and {a} on the disaster front.",
        "txt.missing": "Figures that could not be read are shown as No data.",
        "failed": "This sheet could not be built: {reason}",
    },
}


def T(lang: str, key: str, **params: Any) -> str:
    text = (STRINGS.get(lang) or STRINGS["tr"]).get(key) or STRINGS["tr"].get(key) or key
    try:
        return text.format(**params) if params else text
    except (KeyError, IndexError, ValueError):
        return text


def normalize_lang(lang: Any) -> str:
    value = str(lang or "tr").strip().lower()
    if value not in ("tr", "en"):
        raise SheetsInvalid("lang: tr | en")
    return value


def _f(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _s(value: Any) -> str | None:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return None
    text = str(value).strip()
    return text if text and text.lower() not in ("nan", "none", "<na>") else None


def fmt(value: Any, digits: int = 0, lang: str = "tr") -> str:
    from engine.ext_dossier import fmt as _fmt

    return _fmt(value, digits, lang)


def pct(value: Any, lang: str = "tr") -> str:
    from engine.ext_dossier import pct as _pct

    return _pct(value, lang)


def district(key: Any) -> str | None:
    from engine.placenames import district_name

    return district_name(key)


def mahalle_name(key: Any, unit_id: Any = None, ilce: Any = None) -> str | None:
    """Turkish display name (engine.placenames): unit_id first, then (ilce, mahalle key)."""
    from engine.placenames import mahalle_name as _mahalle_name

    if not _s(key) and not _s(unit_id):
        return None
    return _mahalle_name(unit_id=_s(unit_id), mahalle_key=_s(key), ilce_key=_s(ilce))


def parse_candidates(raw: Any) -> list[str]:
    """Typed candidate ids, deduplicated in order. Oversized input is rejected before any per-item work."""
    if raw is None:
        return []
    too_many = f"Aday listesi çok uzun: en çok {MAX_RAW_ITEMS} öğe ve {MAX_RAW_CHARS // 1024} KB kabul edilir."
    if isinstance(raw, (list, tuple)):
        if len(raw) > MAX_RAW_ITEMS:
            raise SheetsInvalid(too_many)
        items = [str(item) for item in raw]
        if sum(len(i) for i in items) > MAX_RAW_CHARS:
            raise SheetsInvalid(too_many)
    else:
        text = str(raw)
        if len(text) > MAX_RAW_CHARS:
            raise SheetsInvalid(too_many)
        items = text.replace(";", ",").replace("\n", ",").split(",")
        if len(items) > MAX_RAW_ITEMS:
            raise SheetsInvalid(too_many)
    return list(dict.fromkeys(c for c in (i.strip() for i in items) if c))


def _geom_paths(geom: Any) -> list[Any]:
    """Matplotlib paths (with holes) for a Polygon / MultiPolygon."""
    from matplotlib.path import Path as MPath

    polys = [geom] if geom.geom_type == "Polygon" else list(getattr(geom, "geoms", []))
    out = []
    for poly in polys:
        if poly.is_empty or poly.geom_type != "Polygon":
            continue
        verts, codes = [], []
        for ring in [poly.exterior, *poly.interiors]:
            xy = np.asarray(ring.coords)[:, :2]
            if len(xy) < 3:
                continue
            verts.append(xy)
            codes += [MPath.MOVETO] + [MPath.LINETO] * (len(xy) - 2) + [MPath.CLOSEPOLY]
        if verts:
            out.append(MPath(np.concatenate(verts), codes))
    return out


# --------------------------------------------------------------------------- data
class SheetsData:
    """Reads every sheet field from the engines on ``app.state`` (passed as zero-argument getters)."""

    def __init__(self, store: Any, *, sites: Callable[[], Any], robust: Callable[[], Any], shade: Callable[[], Any],
                 explorer: Callable[[], Any]):
        self.store = store
        self.sites, self.robust, self.shade, self.explorer = sites, robust, shade, explorer
        self._lock = threading.RLock()
        self._roads: Any = None
        self._shade_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sheets-shade")
        self._shade_busy: Any = None

    # ------------------------------------------------------------ request
    def resolve(self, run_id: str | None, solution_id: str | None, candidates: Any) -> dict[str, Any]:
        from engine.final_runs import ContractInvalid, FinalRunNotFound

        typed = parse_candidates(candidates)
        rid, sid = (run_id or "").strip() or None, (solution_id or "").strip() or None
        run = None
        if rid:
            try:
                run = self.store.get(rid)
            except (FinalRunNotFound, ContractInvalid) as exc:
                raise SheetsNotFound(f"Yayımlanmış böyle bir koşu yok: {rid}") from exc
        if sid:
            if run is None:
                raise SheetsInvalid("solution_id için run_id gerekli.")
            sol = next((s for s in run.contract["pareto_front"]["solutions"] if s["solution_id"] == sid), None)
            if sol is None:
                raise SheetsNotFound(f"Koşuda böyle bir çözüm yok: {sid}")
            ids = [str(i["candidate_id"]) for i in sol.get("selected_interventions") or []]
            if not ids:
                raise SheetsInvalid(f"{sid} boş bir portföydür; föy üretilecek müdahale yok.")
            if len(ids) > MAX_PORTFOLIO:
                raise SheetsInvalid(f"Portföyde {len(ids)} müdahale var; en çok {MAX_PORTFOLIO} föy üretilir.")
            source = "portfolio"
        else:
            if not typed:
                raise SheetsInvalid("Bir portföy (run_id + solution_id) ya da aday listesi (candidates) gerekli.")
            if len(typed) > MAX_TYPED:
                raise SheetsInvalid(f"Elle girilen liste en çok {MAX_TYPED} aday olabilir; gelen {len(typed)}.")
            pool = self.sites().pool()
            unknown = [c for c in typed if c not in pool.index]
            if unknown:
                raise SheetsNotFound(f"Aday havuzunda olmayan kimlik: {', '.join(unknown[:5])}")
            ids, source = typed, "typed"
        if run is None:  # reference run for implementability fields and frequencies
            ref = self.robust()._find_assembled_run_id("gundelik")
            try:
                run = self.store.get(ref) if ref else None
            except Exception:  # noqa: BLE001
                run = None
        return {"ids": ids, "run": run, "solution_id": sid, "source": source}

    # ------------------------------------------------------------ shared layers
    def roads(self) -> Any:
        with self._lock:
            if self._roads is None:
                frame = self.shade().spatial._load_vector("yollar_ibb")
                keep = [c for c in ("hierarchy_rank",) if c in frame.columns]
                frame = frame[keep + [frame.geometry.name]].to_crs(epsg=5253)
                frame = frame.loc[~frame.geometry.isna() & ~frame.geometry.is_empty].reset_index(drop=True)
                _ = frame.sindex
                self._roads = frame
        return self._roads

    def robust_rows(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for mode in ("gundelik", "afet"):
            try:
                m = self.robust().matrix(mode=mode, threshold=ROBUST_THRESHOLD)
                out[mode] = {r["candidate_id"]: r for r in m["candidates"]}
            except Exception:  # noqa: BLE001 - shares print Veri yok
                out[mode] = {}
        return out

    def warm(self) -> None:
        self.sites().pool()
        self.sites().network()
        self.roads()
        self.shade().parks()

    # ------------------------------------------------------------ one sheet
    def shade_summary(self, cid: str) -> dict[str, Any]:
        """25 July shade summary within ~2 s; otherwise Veri yok (the slow call is never queued twice)."""
        from engine import ext_shade as es

        if self._shade_busy is not None and not self._shade_busy.done():
            return {"mean": None, "cool": None, "reason": "busy"}

        def run() -> dict[str, Any]:
            shade = self.shade()
            target = shade.resolve_target({"type": "candidate", "id": cid})
            day = date(SHADE_YEAR, *SHADE_DAY)  # fixed year: the same sheet gives the same shade figures every year
            res = shade.analyze(target, [day], list(es.DEFAULT_HOURS))
            r0 = res["results"][0]
            return {"mean": _f(r0.get("mean_shaded_share")), "cool": _f((r0.get("cool_hours") or {}).get("mean_shaded_share")),
                    "reason": None}
        fut = self._shade_pool.submit(run)
        self._shade_busy = fut
        try:
            return fut.result(timeout=SHADE_BUDGET_S)
        except FutureTimeout:
            return {"mean": None, "cool": None, "reason": "timeout"}
        except Exception as exc:  # noqa: BLE001
            return {"mean": None, "cool": None, "reason": str(exc)[:120]}

    def sheet(self, cid: str, run: Any, robust_rows: dict[str, dict[str, Any]], with_shade: bool = True) -> dict[str, Any]:
        pool = self.sites().pool()
        r = pool.loc[cid] if cid in pool.index else None
        kind = _s(r.get("candidate_type")) if r is not None else None
        out: dict[str, Any] = {
            "candidate_id": cid, "kind": kind, "ilce": _s(r.get("ilce_key")) if r is not None else None,
            "mahalle": _s(r.get("mahalle")) if r is not None else None, "unit_id": _s(r.get("unit_id")) if r is not None else None,
            "area_m2": _f(r.get("area_m2")) if r is not None else None, "q_j": _f(r.get("q_j")) if r is not None else None,
            "pop_400": _f(r.get("pop_400")) if r is not None else None, "pop_800": _f(r.get("pop_800")) if r is not None else None,
            "nearest_park_m": _f(r.get("nearest_park_m")) if r is not None else None,
            "new_daily": {300: None, 600: None, 900: None},
            "new10_emergency": _f(r.get("alone_new_600_emergency")) if r is not None else None,
        }
        if r is not None and kind in ("create", "upgrade"):
            try:
                ev = self.sites().evaluate([cid], mode="daily", map_threshold=600)
                if cid not in (ev.get("unrouted") or []):
                    out["new_daily"] = {int(t["threshold_s"]): _f(t.get("pop_new")) for t in ev["totals"]}
            except Exception:  # noqa: BLE001
                pass
        for mode, key in (("gundelik", "g"), ("afet", "a")):
            rr = robust_rows.get(mode, {}).get(cid) or {}
            out[f"share_{key}"] = _f((rr.get("shares") or {}).get("base")) if rr else None
            out[f"class_{key}"] = rr.get("class") if rr else None
        impl: dict[str, Any] = {}
        if run is not None:
            try:
                row = self.explorer().candidate_rows(run, [cid])[0]
                impl = {"audit": row.get("audit_class"), "own": row.get("ownership_class"), "public": _f(row.get("own_public_share")),
                        "acq": _f(row.get("own_acquisition_share")), "instr": row.get("implementation_instrument"),
                        "plan": row.get("plan_class"), "flags": row.get("scenario_flag_items") or [],
                        "freq": _f(row.get("frequency")), "data_status": row.get("data_status")}
            except Exception:  # noqa: BLE001
                impl = {}
        out["impl"] = impl
        out["shade"] = self.shade_summary(cid) if with_shade and kind in ("create", "upgrade", "protect") else \
            {"mean": None, "cool": None, "reason": "skipped"}
        return out

    # ------------------------------------------------------------ maps
    def geometry(self, cid: str) -> Any:
        pool = self.sites().pool()
        if cid not in pool.index:
            return None
        return pool.loc[cid].geometry  # EPSG:5253

    def site_map_png(self, cid: str, kind: str | None, lang: str, dpi: int = 150) -> tuple[bytes, int]:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.collections import LineCollection, PatchCollection, PolyCollection
        from matplotlib.figure import Figure
        from matplotlib.patches import Patch, PathPatch
        from shapely.geometry import box


        geom = self.geometry(cid)
        if geom is None or geom.is_empty:
            raise LookupError("aday geometrisi yok")
        w_in, h_in = MAP_W_MM / 25.4, MAP_H_MM / 25.4
        minx, miny, maxx, maxy = geom.bounds
        gw, gh = (maxx - minx) * 1.25 + 60, (maxy - miny) * 1.25 + 60
        scale = next((s for s in SCALES if gw <= MAP_W_MM / 1000 * s and gh <= MAP_H_MM / 1000 * s), SCALES[-1])
        vw, vh = MAP_W_MM / 1000 * scale, MAP_H_MM / 1000 * scale
        cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
        x0, x1, y0, y1 = cx - vw / 2, cx + vw / 2, cy - vh / 2, cy + vh / 2
        view = box(x0, y0, x1, y1)
        fig = Figure(figsize=(w_in, h_in), dpi=dpi)
        FigureCanvasAgg(fig)
        ax = fig.add_axes((0, 0, 1, 1))
        ax.set_facecolor("#f7f3ec")
        # roads
        try:
            roads = self.roads()
            sub = roads.iloc[roads.sindex.query(view, predicate="intersects")]
            segs = []
            for g in sub.geometry:
                for part in getattr(g, "geoms", [g]):
                    segs.append(np.asarray(part.coords)[:, :2])
            if segs:
                ax.add_collection(LineCollection(segs, colors="#ffffff", linewidths=3.2, zorder=2))
                ax.add_collection(LineCollection(segs, colors="#cfc4b3", linewidths=0.6, zorder=2.1))
        except Exception:  # noqa: BLE001 - map stays readable without roads
            pass
        # parks
        try:
            parks = self.shade().parks()
            psub = parks.iloc[parks.sindex.query(view, predicate="intersects")]
            pp = [PathPatch(p) for g in psub.geometry for p in _geom_paths(g.intersection(view))]
            if pp:
                ax.add_collection(PatchCollection(pp, facecolor="#a9d39e", edgecolor="#5f9a55", linewidth=0.4, alpha=0.9, zorder=3))
        except Exception:  # noqa: BLE001
            pass
        # buildings shaded by height
        has_nh = False
        try:
            scene = self.shade().scene_for(view, pad=0.0)
            idx = scene.query(view)
            polys, cols = [], []
            for i in idx:
                g = scene.geoms[i]
                h = scene.heights[i]
                for part in getattr(g, "geoms", [g]):
                    polys.append(np.asarray(part.exterior.coords)[:, :2])
                    if np.isfinite(h):
                        t = max(0.0, min(1.0, h / 40.0))
                        v = int(round(214 - 150 * t))
                        cols.append(f"#{v:02x}{v:02x}{min(255, v + 8):02x}")
                    else:
                        has_nh = True
                        cols.append("#ece6dc")
            if polys:
                ax.add_collection(PolyCollection(polys, facecolors=cols, edgecolors="#8d8579", linewidths=0.25, zorder=4))
        except Exception:  # noqa: BLE001
            pass
        color = KIND_COLORS.get(kind or "", "#14756a")
        if geom.geom_type in ("LineString", "MultiLineString"):
            segs = [np.asarray(p.coords)[:, :2] for p in getattr(geom, "geoms", [geom])]
            ax.add_collection(LineCollection(segs, colors=color, linewidths=3.0, zorder=6))
        else:
            ax.add_collection(PatchCollection([PathPatch(p) for p in _geom_paths(geom)], facecolor=color, edgecolor="#2d2925",
                                              linewidth=1.4, alpha=0.55, zorder=6))
            ax.add_collection(PatchCollection([PathPatch(p) for p in _geom_paths(geom)], facecolor="none", edgecolor=color,
                                              linewidth=2.2, zorder=6.5))
        for radius in RINGS_M:
            ring = geom.buffer(radius, quad_segs=16).boundary
            for part in getattr(ring, "geoms", [ring]):
                c = np.asarray(part.coords)
                ax.plot(c[:, 0], c[:, 1], color="#2d2925", linewidth=0.8, linestyle=(0, (5, 3)), zorder=7)
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color("#e3d7c6")
        nice = next(v for v in (25, 50, 100, 200, 250, 500, 1000, 2000) if v >= vw / 6)
        bx, by = x0 + vw * 0.03, y0 + vh * 0.06
        ax.plot([bx, bx + nice], [by, by], color="#2d2925", linewidth=2.6, solid_capstyle="butt", zorder=9)
        ax.text(bx + nice / 2, by + vh * 0.02, f"{nice} m", ha="center", va="bottom", fontsize=7, color="#2d2925", zorder=9)
        ax.annotate(T(lang, "map.north"), xy=(0.965, 0.95), xytext=(0.965, 0.80), xycoords="axes fraction", ha="center", fontsize=8,
                    fontweight="bold", arrowprops={"arrowstyle": "-|>", "color": "#2d2925", "lw": 1.2}, zorder=9)
        handles = [Patch(facecolor=color, edgecolor="#2d2925", alpha=0.7, label=T(lang, "map.site")),
                   Patch(facecolor="#7d7d85", edgecolor="#8d8579", label=T(lang, "map.building")),
                   Patch(facecolor="#a9d39e", edgecolor="#5f9a55", label=T(lang, "map.park"))]
        if has_nh:
            handles.insert(2, Patch(facecolor="#ece6dc", edgecolor="#8d8579", label=T(lang, "map.building_nh")))
        leg = ax.legend(handles=handles, loc="upper left", fontsize=7, frameon=True, facecolor="white", edgecolor="#e3d7c6")
        leg.set_zorder(10)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=dpi)
        return buf.getvalue(), scale

    def inset_png(self, cid: str, kind: str | None, lang: str, dpi: int = 150) -> bytes:
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.collections import LineCollection, PatchCollection
        from matplotlib.figure import Figure
        from matplotlib.patches import PathPatch
        from shapely.geometry import box


        geom = self.geometry(cid)
        ring = geom.buffer(RINGS_M[-1], quad_segs=16)
        minx, miny, maxx, maxy = ring.bounds
        side = max(maxx - minx, maxy - miny) * 1.08
        cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
        x0, x1, y0, y1 = cx - side / 2, cx + side / 2, cy - side / 2, cy + side / 2
        view = box(x0, y0, x1, y1)
        size = INSET_MM / 25.4
        fig = Figure(figsize=(size, size), dpi=dpi)
        FigureCanvasAgg(fig)
        ax = fig.add_axes((0, 0, 1, 1))
        ax.set_facecolor("#f7f3ec")
        try:
            roads = self.roads()
            sub = roads.iloc[roads.sindex.query(view, predicate="intersects")]
            segs = [np.asarray(p.coords)[:, :2] for g in sub.geometry for p in getattr(g, "geoms", [g])]
            if segs:
                ax.add_collection(LineCollection(segs, colors="#cfc4b3", linewidths=0.35, zorder=2))
        except Exception:  # noqa: BLE001
            pass
        try:
            parks = self.shade().parks()
            psub = parks.iloc[parks.sindex.query(view, predicate="intersects")]
            pp = [PathPatch(p) for g in psub.geometry for p in _geom_paths(g.intersection(view))]
            if pp:
                ax.add_collection(PatchCollection(pp, facecolor="#a9d39e", edgecolor="none", alpha=0.9, zorder=3))
        except Exception:  # noqa: BLE001
            pass
        color = KIND_COLORS.get(kind or "", "#14756a")
        if geom.geom_type in ("LineString", "MultiLineString"):
            segs = [np.asarray(p.coords)[:, :2] for p in getattr(geom, "geoms", [geom])]
            ax.add_collection(LineCollection(segs, colors=color, linewidths=2.0, zorder=5))
        else:
            ax.add_collection(PatchCollection([PathPatch(p) for p in _geom_paths(geom)], facecolor=color, edgecolor="#2d2925",
                                              linewidth=0.6, zorder=5))
        for radius in RINGS_M:
            rb = geom.buffer(radius, quad_segs=16).boundary
            for part in getattr(rb, "geoms", [rb]):
                c = np.asarray(part.coords)
                ax.plot(c[:, 0], c[:, 1], color="#2d2925", linewidth=0.7, linestyle=(0, (4, 2.5)), zorder=6)
            top = geom.buffer(radius, quad_segs=16).bounds[3]
            ax.text(cx, top - side * 0.01, f"{radius} m", ha="center", va="top", fontsize=6.5, color="#2d2925", zorder=7,
                    bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.8})
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color("#e3d7c6")
        nice = next(v for v in (100, 200, 250, 500, 1000, 2000) if v >= side / 5)
        bx, by = x0 + side * 0.05, y0 + side * 0.05
        ax.plot([bx, bx + nice], [by, by], color="#2d2925", linewidth=2.2, solid_capstyle="butt", zorder=8)
        ax.text(bx + nice / 2, by + side * 0.02, f"{nice} m", ha="center", va="bottom", fontsize=6.5, color="#2d2925", zorder=8)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=dpi)
        return buf.getvalue()


# --------------------------------------------------------------------------- PDF
def index_pages(n: int) -> int:
    """Number of index pages for ``n`` sheets (the PDF has 1 + index_pages(n) + n pages)."""
    return max(1, math.ceil(n / INDEX_ROWS))


def _label(lang: str, table: str, value: Any) -> str:
    from engine import i18n

    if not value:
        return T(lang, "no_data")
    text = i18n.t(lang, f"{table}.{value}")
    return text if text and text != f"{table}.{value}" else str(value)


def _cls(lang: str, value: Any) -> str:
    return T(lang, f"cls.{value}") if value in ("kararli", "kosullu", "nadir") else T(lang, "no_data")


def sheet_text(s: dict[str, Any], lang: str) -> str:
    na = T(lang, "no_data")
    parts = [T(lang, "txt.intro", id=s["candidate_id"], ilce=district(s.get("ilce")) or na, mahalle=mahalle_name(s.get("mahalle"), s.get("unit_id"), s.get("ilce")) or na,
               area=fmt(s.get("area_m2"), 0, lang), kind=T(lang, f"txt.kind.{s.get('kind')}") if s.get("kind") else na)]
    missing = False
    if s.get("pop_400") is not None and s.get("pop_800") is not None:
        parts.append(T(lang, "txt.pop", p400=fmt(s["pop_400"], 0, lang), p800=fmt(s["pop_800"], 0, lang)))
    else:
        missing = True
    if s.get("nearest_park_m") is not None:
        parts.append(T(lang, "txt.nearest", d=fmt(s["nearest_park_m"], 0, lang)))
    else:
        missing = True
    n10 = (s.get("new_daily") or {}).get(600)
    if n10 is not None:
        parts.append(T(lang, "txt.new", n10=fmt(n10, 0, lang)))
    else:
        missing = True
    if s.get("share_g") is not None or s.get("share_a") is not None:
        parts.append(T(lang, "txt.share", g=pct(s.get("share_g"), lang), a=pct(s.get("share_a"), lang)))
    else:
        missing = True
    if missing:
        parts.append(T(lang, "txt.missing"))
    return " ".join(parts)


def _styles() -> tuple[dict[str, Any], str, str]:
    from engine.ext_dossier import _pdf_fonts, _pdf_styles

    body, bold = _pdf_fonts()
    st = _pdf_styles(body, bold)
    from reportlab.lib.styles import ParagraphStyle

    from engine.scorecard import INK, MUTED

    st["sid"] = ParagraphStyle("sid", fontName=bold, fontSize=17, leading=20, textColor=INK)
    st["meta"] = ParagraphStyle("smeta", fontName=body, fontSize=9, leading=12, textColor=MUTED)
    st["cap"] = ParagraphStyle("scap", fontName=body, fontSize=7.2, leading=9, textColor=MUTED)
    return st, body, bold


def _kv(rows: list[list[str]], widths: list[float], st: dict[str, Any], body: str, bold: str) -> Any:
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table

    from engine.scorecard import _table_style

    t = Table([[Paragraph(_esc(a), st["cell"]), Paragraph(_esc(b), st["cell_r"])] for a, b in rows], colWidths=[w * mm for w in widths])
    t.setStyle(_table_style(body, bold, size=7.4, pad=1.7, header=False))
    return t


def sheet_flowables(data: SheetsData, s: dict[str, Any], lang: str, st: dict[str, Any], body: str, bold: str) -> list[Any]:
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, Paragraph, Spacer, Table, TableStyle

    na = T(lang, "no_data")
    kind = s.get("kind")
    color = colors.HexColor(KIND_COLORS.get(kind or "", "#14756a"))
    badge = Table([[Paragraph(_esc(T(lang, f"kind.{kind}") if kind else na), st["band"])]], colWidths=[30 * mm])
    badge.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), color), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    area = s.get("area_m2")
    meta = " · ".join([district(s.get("ilce")) or na, mahalle_name(s.get("mahalle"), s.get("unit_id"), s.get("ilce")) or na,
                       T(lang, "head.area", m2=fmt(area, 0, lang), ha=fmt(area / 10000 if area is not None else None, 2, lang)),
                       T(lang, "head.cost", q=fmt(s.get("q_j"), 0, lang))])
    head = Table([[Paragraph(_esc(s["candidate_id"]), st["sid"]), badge]], colWidths=[152 * mm, 30 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    out: list[Any] = [head, Paragraph(_esc(meta), st["meta"]), Spacer(1, 4)]
    try:
        png, scale = data.site_map_png(s["candidate_id"], kind, lang)
        out += [Image(io.BytesIO(png), width=MAP_W_MM * mm, height=MAP_H_MM * mm),
                Paragraph(_esc(T(lang, "map.title", scale=fmt(scale, 0, lang))), st["cap"])]
    except Exception as exc:  # noqa: BLE001
        out.append(Paragraph(_esc(f"{na} · {exc}"), st["note"]))
    nd = (s.get("new_daily") or {})
    sh = s.get("shade") or {}
    figures = [
        [T(lang, "f.pop400"), T(lang, "unit.persons", v=fmt(s.get("pop_400"), 0, lang)) if s.get("pop_400") is not None else na],
        [T(lang, "f.pop800"), T(lang, "unit.persons", v=fmt(s.get("pop_800"), 0, lang)) if s.get("pop_800") is not None else na],
        [T(lang, "f.nearest"), T(lang, "unit.m", v=fmt(s.get("nearest_park_m"), 0, lang)) if s.get("nearest_park_m") is not None else na],
        [T(lang, "f.new5"), fmt(nd.get(300), 0, lang)],
        [T(lang, "f.new10"), fmt(nd.get(600), 0, lang)],
        [T(lang, "f.new15"), fmt(nd.get(900), 0, lang)],
        [T(lang, "f.new10e"), fmt(s.get("new10_emergency"), 0, lang)],
        [T(lang, "f.share_g"), pct(s.get("share_g"), lang)],
        [T(lang, "f.share_a"), pct(s.get("share_a"), lang)],
        [T(lang, "f.class_g"), _cls(lang, s.get("class_g"))],
        [T(lang, "f.class_a"), _cls(lang, s.get("class_a"))],
        [T(lang, "f.shade"), pct(sh.get("mean"), lang)],
        [T(lang, "f.cool"), pct(sh.get("cool"), lang)],
    ]
    impl = s.get("impl") or {}
    flags = impl.get("flags") or []
    from engine import i18n

    flag_text = ", ".join(i18n.t(lang, f["key"], **(f.get("params") or {})) for f in flags) if flags else (T(lang, "i.none") if impl else na)
    impl_rows = [
        [T(lang, "f.freq_run"), pct(impl.get("freq"), lang)],
        [T(lang, "i.audit"), _label(lang, "audit", impl.get("audit"))],
        [T(lang, "i.own"), _label(lang, "own", impl.get("own"))],
        [T(lang, "i.public"), pct(impl.get("public"), lang)],
        [T(lang, "i.acq"), pct(impl.get("acq"), lang)],
        [T(lang, "i.instr"), _label(lang, "instr", impl.get("instr"))],
        [T(lang, "i.plan"), impl.get("plan") or na],
        [T(lang, "i.flags"), flag_text],
    ]
    try:
        inset = Image(io.BytesIO(data.inset_png(s["candidate_id"], kind, lang)), width=INSET_MM * mm, height=INSET_MM * mm)
        left: list[Any] = [inset, Paragraph(_esc(T(lang, "map.inset")), st["cap"])]
    except Exception:  # noqa: BLE001
        left = [Paragraph(_esc(na), st["note"])]
    right = [Paragraph(_esc(T(lang, "sec.figures")), st["h2"]), _kv(figures, [80, 40], st, body, bold)]
    grid = Table([[left, right]], colWidths=[62 * mm, 120 * mm])
    grid.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                              ("TOPPADDING", (0, 0), (-1, -1), 0)]))
    out += [Spacer(1, 4), grid,
            Paragraph(_esc(T(lang, "sec.impl")), st["h2"]), _kv(impl_rows, [62, 120], st, body, bold),
            Paragraph(_esc(T(lang, "sec.text")), st["h2"]), Paragraph(_esc(sheet_text(s, lang)), st["p"])]
    return out


def sheets_pdf(data: SheetsData, req: dict[str, Any], lang: str, progress: Callable[[int, int], None] | None = None,
               with_shade: bool = True) -> tuple[bytes, dict[str, Any]]:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import KeepInFrame, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from engine.scorecard import MUTED, RULE, SAND, TERRA, TEAL, _table_style

    t0 = time.perf_counter()
    st, body, bold = _styles()
    ids, run = req["ids"], req.get("run")
    run_id = run.run_id if run is not None else "—"
    n = len(ids)
    robust_rows = data.robust_rows()
    sheets: list[dict[str, Any]] = []
    failed: list[str] = []
    timings: list[float] = []
    if progress:
        progress(0, n)
    for i, cid in enumerate(ids):
        ts = time.perf_counter()
        try:
            sheets.append(data.sheet(cid, run, robust_rows, with_shade=with_shade))
        except Exception as exc:  # noqa: BLE001 - the sheet prints its reason
            failed.append(cid)
            sheets.append({"candidate_id": cid, "error": str(exc) or type(exc).__name__})
        timings.append(time.perf_counter() - ts)
        if progress:
            progress(i + 1, n)
    na = T(lang, "no_data")
    frame_w, frame_h = 182 * mm, 263 * mm
    story: list[Any] = [Paragraph(_esc(T(lang, "title")), st["title"]), Paragraph(_esc(T(lang, "subtitle")), st["sub"])]
    band = Table([[Paragraph(_esc(T(lang, "cover.count", n=n)), st["band"])]], colWidths=[182 * mm])
    band.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TEAL), ("LEFTPADDING", (0, 0), (-1, -1), 7),
                              ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    source = T(lang, "source.portfolio", sid=req.get("solution_id"), run=run_id) if req["source"] == "portfolio" else \
        T(lang, "source.typed", n=n, run=run_id)
    story += [Spacer(1, 8), band, Spacer(1, 6), Paragraph(_esc(source), st["p"]),
              Paragraph(_esc(f"{T(lang, 'cover.date')}: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"), st["p"])]
    lines = [Paragraph(_esc(T(lang, "cover.claims")), st["boxh"])] + [Paragraph("• " + _esc(T(lang, f"cover.claim.{k}")), st["p"]) for k in range(1, 5)]
    box = Table([[lines]], colWidths=[182 * mm])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SAND), ("BOX", (0, 0), (-1, -1), 0.8, TERRA),
                             ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                             ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story += [Spacer(1, 10), box, PageBreak()]
    # index: 60 rows per page (header repeated); k = ceil(n / 60) pages, sheet i is on page 1 + k + i
    k = index_pages(n)
    head = [T(lang, f"col.{c}") for c in ("no", "id", "kind", "ilce", "mahalle", "area", "cost", "page")]
    cell = lambda v, h=False: Paragraph(_esc(v), st["head" if h else "cell"])  # noqa: E731
    rows = []
    for i, s in enumerate(sheets):
        rows.append([str(i + 1), s["candidate_id"], T(lang, f"kind.{s.get('kind')}") if s.get("kind") else na,
                     district(s.get("ilce")) or na, mahalle_name(s.get("mahalle"), s.get("unit_id"), s.get("ilce")) or na,
                     fmt(s.get("area_m2"), 0, lang), fmt(s.get("q_j"), 0, lang), str(1 + k + i + 1)])
    for page in range(k):
        chunk = rows[page * INDEX_ROWS:(page + 1) * INDEX_ROWS]
        itab = Table([[cell(v, True) for v in head]] + [[cell(v) for v in row] for row in chunk],
                     colWidths=[w * mm for w in (10, 22, 20, 26, 46, 22, 22, 14)], repeatRows=1)
        itab.setStyle(_table_style(body, bold, size=7.2, pad=1.3))
        title = T(lang, "index") + (f" ({page + 1}/{k})" if k > 1 else "")
        story += [KeepInFrame(frame_w, frame_h, [Paragraph(_esc(title), st["h"]), itab], mode="shrink"), PageBreak()]
    for i, s in enumerate(sheets):
        if s.get("error"):
            flow: list[Any] = [Paragraph(_esc(s["candidate_id"]), st["sid"]), Paragraph(_esc(T(lang, "failed", reason=s["error"])), st["err"])]
        else:
            try:
                flow = sheet_flowables(data, s, lang, st, body, bold)
            except Exception as exc:  # noqa: BLE001
                failed.append(s["candidate_id"])
                flow = [Paragraph(_esc(s["candidate_id"]), st["sid"]), Paragraph(_esc(T(lang, "failed", reason=str(exc))), st["err"])]
        story.append(KeepInFrame(frame_w, frame_h, flow, mode="shrink"))
        if i < n - 1:
            story.append(PageBreak())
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

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=16 * mm,
                            title=T(lang, "title"), author="PARETİZ", subject=run_id, lang="en-GB" if lang == "en" else "tr-TR")
    doc.build(story, canvasmaker=_Numbered)
    _ = colors
    meta = {"n": n, "failed": failed, "seconds": round(time.perf_counter() - t0, 2),
            "per_sheet_s": round(float(np.mean(timings)), 3) if timings else None}
    return buf.getvalue(), meta


def preview_png(data: SheetsData, cid: str, run: Any, lang: str, dpi: int = 90) -> bytes:
    """One sheet rendered to PNG (PyMuPDF when installed; otherwise the site map alone)."""
    req = {"ids": [cid], "run": run, "solution_id": None, "source": "typed"}
    pdf, _ = sheets_pdf(data, req, lang)
    try:
        import pymupdf
    except ImportError:
        try:
            import fitz as pymupdf  # type: ignore[no-redef]
        except ImportError:
            kind = _s(data.sites().pool().loc[cid].get("candidate_type"))
            return data.site_map_png(cid, kind, lang, dpi=110)[0]
    doc = pymupdf.open(stream=pdf, filetype="pdf")
    return doc[2].get_pixmap(dpi=dpi).tobytes("png")


# --------------------------------------------------------------------------- jobs
class SheetsJobs:
    """In-process sheet builds polled by job id (one worker; finished jobs are kept briefly)."""

    def __init__(self, data: SheetsData, keep: int = 6):
        self.data = data
        self.keep = keep
        self.jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._sem = threading.Semaphore(1)

    def active(self) -> int:
        with self._lock:
            return sum(1 for j in self.jobs.values() if j["status"] in ("queued", "running"))

    def start(self, req: dict[str, Any], lang: str) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:12]
        run = req.get("run")
        job = {"job_id": job_id, "lang": lang, "status": "queued", "done": 0, "total": len(req["ids"]), "error": None,
               "started": time.time(), "seconds": None, "per_sheet_s": None, "failed": [], "pdf": None,
               "run_id": run.run_id if run is not None else None, "solution_id": req.get("solution_id"), "source": req["source"]}
        with self._lock:
            if sum(1 for j in self.jobs.values() if j["status"] in ("queued", "running")) >= MAX_ACTIVE_JOBS:
                raise SheetsBusy(f"Aynı anda en çok {MAX_ACTIVE_JOBS} föy işi kuyrukta ya da çalışıyor olabilir; biri bitince yeniden deneyin.")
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
                    pdf, meta = sheets_pdf(self.data, req, lang, progress=prog)
                    job.update({"pdf": pdf, "seconds": meta["seconds"], "per_sheet_s": meta["per_sheet_s"], "failed": meta["failed"],
                                "status": "done"})
                except Exception as exc:  # noqa: BLE001 - reported to the poller
                    log.exception("sheets job %s failed", job_id)
                    job["status"], job["error"] = "error", safe_reason(exc)

        threading.Thread(target=run_job, name=f"sheets-{job_id}", daemon=True).start()
        return self.public(job)

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self.jobs.get(job_id)
        if job is None:
            raise SheetsNotFound("Böyle bir föy işi yok.")
        return job

    @staticmethod
    def public(job: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in job.items() if k != "pdf"} | {"ready": job["pdf"] is not None}
