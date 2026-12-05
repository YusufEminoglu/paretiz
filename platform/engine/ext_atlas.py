"""Mahalle Karnesi ve Atlas / Neighbourhood Card and Atlas — read-only engine.

One card per FUR mahalle (391): identity, FUR percentiles of key indicators from the
Paper 01 mahalle table, existing parks within 800 m, model candidates in or near the
mahalle with their selection frequency on the published gündelik and afet assembled
fronts, and (when an equity engine and a solution with allocation are given) the
served share before/after. Outputs: JSON card, one-page A4 PDF card (TR default, EN
option) and an ilçe atlas PDF (cover + index + one page per mahalle).

Nothing is optimised, ranked or recommended. Missing values stay ``None`` ("Veri yok"),
never 0. Distances and areas are computed in EPSG:5253.
"""
from __future__ import annotations

import io
import math
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from xml.sax.saxutils import escape as xml_escape

import numpy as np

TF_DIR = Path("03_data_repository") / "02_interim" / "thesis_final"
PARK_RADIUS_M = 800.0
NEAR_CANDIDATE_M = 300.0
MAX_CARD_PARKS = 8
MAX_CARD_CANDIDATES = 10
CONTENT_W_MM = 176.0
CONTENT_H_MM = 262.0


# key, source field, TR label, EN label, unit TR, unit EN, kind (ratio → %), higher_is ("need" | "better")
INDICATORS: tuple[tuple[str, str, str, str, str, str, str, str], ...] = (
    ("vulnerability", "vulnerability_index", "Kırılganlık endeksi", "Vulnerability index", "0–1", "0–1", "num", "need"),
    ("sfca", "gaussian_2sfca_m2_per_person", "Gündelik ağ 2SFCA", "Everyday network 2SFCA", "m²/kişi", "m²/person", "num", "better"),
    ("park_pc", "park_m2_per_person", "Mevcut park alanı / kişi", "Existing park area per person", "m²/kişi", "m²/person", "num", "better"),
    ("insufficiency", "insufficiency_rate", "Acil durum yetersizlik oranı", "Emergency insufficiency rate", "%", "%", "ratio", "need"),
    ("vuln_unserved", "vulnerable_unserved_population", "Kırılgan karşılanmayan nüfus", "Vulnerable unserved population", "kişi", "persons", "num", "need"),
    ("pressure", "capacity_pressure", "Acil açık alan kapasite baskısı", "Emergency open-space capacity pressure", "oran", "ratio", "num", "need"),
    ("access_s", "mean_cost_s", "Ortalama acil erişim süresi", "Mean emergency access time", "s", "s", "num", "need"),
    ("elderly", "elderly_65_plus_share", "65+ nüfus payı", "Share aged 65+", "%", "%", "ratio", "need"),
)

KIND_TR = {"create": "Oluştur", "upgrade": "İyileştir", "protect": "Koru", "connect": "Bağla"}
KIND_EN = {"create": "Create", "upgrade": "Upgrade", "protect": "Protect", "connect": "Connect"}

TEXT: dict[str, dict[str, str]] = {
    "tr": {
        "card": "Mahalle Karnesi", "atlas": "Mahalle Atlası", "exploratory": "Keşifsel · tez sonucu değil",
        "identity": "Kimlik", "ilce": "İlçe", "mahalle": "Mahalle", "unit": "Birim kimliği", "area": "Alan",
        "pop": "Nüfus (2024)", "density": "Nüfus yoğunluğu", "indicators": "Göstergeler ve FUR yüzdeliği",
        "ind": "Gösterge", "value": "Değer", "pct": "FUR yüzdeliği", "reading": "Okuma",
        "need": "yüksek = ihtiyaç", "better": "yüksek = iyi",
        "parks": "800 m içindeki mevcut parklar", "parks_n": "{n} park (en yakın {k} gösteriliyor)", "parks_none": "800 m içinde mevcut park yok.",
        "name": "Ad", "type": "Tür", "dist": "Uzaklık",
        "cands": "Mahalledeki ve yakınındaki model adayları", "cands_n": "{n} aday (seçim sıklığı en yüksek {k} gösteriliyor)",
        "cands_none": "Mahallede veya 300 m yakınında model adayı yok.", "cand": "Aday", "where": "Konum", "inside": "içinde",
        "near": "yakın", "f_daily": "Gündelik sıklık", "f_afet": "Afet sıklık",
        "equity": "Önce / sonra hizmet payı", "eq_none": "Bir çözüm seçildiğinde mevcut durum (S0000) ile karşılaştırma burada görünür.",
        "eq_unavailable": "Veri yok: {reason}", "before": "Önce (S0000)", "after": "Sonra ({sol})", "served_share": "Hizmet alan nüfus payı",
        "access_time": "Ortalama erişim süresi", "change": "Değişim",
        "map_title": "EPSG:5253 · TUREF/TM27", "north": "K", "lg_mahalle": "Mahalle", "lg_ring": "800 m çevre", "lg_park": "Mevcut park",
        "lg_cand": "Aday (renk = gündelik sıklık)", "lg_cand0": "Aday (sıklık 0 / Veri yok)",
        "notes": "Kaynaklar ve sınırlar",
        "note1": "Göstergeler Makale 01 mahalle tablosundan (data/paper01, SHA-256 manifestli); yüzdelik 391 FUR mahallesi içinde, eksik değerler hariç.",
        "note2": "Seçim sıklığı birleşik Pareto kümesindeki portföylerin payıdır; tercih ya da öneri değildir. Hiçbir çözüm en iyi diye işaretlenmez.",
        "note3": "Park ve aday uzaklıkları Öklid, EPSG:5253, mahalle sınırından. Park alanı / kişi: mahalleye atanmış parkların net alanı / nüfus.",
        "runs": "Koşular: gündelik {d} · afet {a}", "generated": "Üretim: {t}", "page": "Sayfa {n}",
        "no_data": "Veri yok", "cover_sub": "{ilce} ilçesi · {n} mahalle", "index": "Dizin", "idx_page": "Sayfa",
        "cover_note": "Her sayfa bir mahallenin karnesidir. Değerler okunmuş yayımlanmış verilerdir; bu belge keşifsel bir okuma aracıdır, tez sonucu değildir.",
        "run_missing": "yayımlanmış koşu yok",
    },
    "en": {
        "card": "Neighbourhood Card", "atlas": "Neighbourhood Atlas", "exploratory": "Exploratory · not a thesis result",
        "identity": "Identity", "ilce": "District", "mahalle": "Neighbourhood", "unit": "Unit id", "area": "Area",
        "pop": "Population (2024)", "density": "Population density", "indicators": "Indicators and FUR percentile",
        "ind": "Indicator", "value": "Value", "pct": "FUR percentile", "reading": "Reading",
        "need": "higher = need", "better": "higher = better",
        "parks": "Existing parks within 800 m", "parks_n": "{n} parks (nearest {k} shown)", "parks_none": "No existing park within 800 m.",
        "name": "Name", "type": "Type", "dist": "Distance",
        "cands": "Model candidates in and near the neighbourhood", "cands_n": "{n} candidates (the {k} with the highest selection frequency shown)",
        "cands_none": "No model candidate in or within 300 m of the neighbourhood.", "cand": "Candidate", "where": "Location", "inside": "inside",
        "near": "near", "f_daily": "Daily frequency", "f_afet": "Disaster frequency",
        "equity": "Served share before / after", "eq_none": "Choose a solution to compare it with the status quo (S0000) here.",
        "eq_unavailable": "No data: {reason}", "before": "Before (S0000)", "after": "After ({sol})", "served_share": "Share of population served",
        "access_time": "Mean access time", "change": "Change",
        "map_title": "EPSG:5253 · TUREF/TM27", "north": "N", "lg_mahalle": "Neighbourhood", "lg_ring": "800 m ring", "lg_park": "Existing park",
        "lg_cand": "Candidate (colour = daily frequency)", "lg_cand0": "Candidate (frequency 0 / no data)",
        "notes": "Sources and limits",
        "note1": "Indicators from the Paper 01 neighbourhood table (data/paper01, SHA-256 manifest); percentiles within the 391 FUR neighbourhoods, missing values excluded.",
        "note2": "Selection frequency is the share of portfolios in the merged Pareto set; it is neither a preference nor a recommendation. No solution is marked as best.",
        "note3": "Park and candidate distances are Euclidean in EPSG:5253 from the neighbourhood boundary. Park area per person: net area of parks assigned to the neighbourhood / population.",
        "runs": "Runs: daily {d} · disaster {a}", "generated": "Generated: {t}", "page": "Page {n}",
        "no_data": "No data", "cover_sub": "{ilce} district · {n} neighbourhoods", "index": "Index", "idx_page": "Page",
        "cover_note": "Each page is one neighbourhood card. Values are read from published data; this document is an exploratory reading aid, not a thesis result.",
        "run_missing": "no published run",
    },
}


class AtlasNotFound(LookupError):
    pass


class AtlasUnavailable(RuntimeError):
    pass


class AtlasBusy(RuntimeError):
    """Too many queued or running atlas jobs (HTTP 429)."""


MAX_ACTIVE_JOBS = 2  # queued + running atlas jobs; more -> AtlasBusy (HTTP 429), same rule as bundle / sheets


def _lang(lang: str | None) -> str:
    return "en" if str(lang or "").lower().startswith("en") else "tr"


def tx(lang: str, key: str, **params: Any) -> str:
    text = TEXT[_lang(lang)].get(key) or TEXT["tr"].get(key) or key
    return text.format(**params) if params else text


def _f(value: Any) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def tr_title(text: Any) -> str:
    """Turkish title case; shared rules live in :mod:`engine.placenames`."""
    from engine.placenames import tr_title as _tr_title

    return _tr_title(text)


def district_name(key: Any) -> str:
    from engine.placenames import district_name as _district_name

    return _district_name(key) or ""


def fmt(value: Any, digits: int = 1, lang: str = "tr") -> str:
    if value is None:
        return tx(lang, "no_data")
    if isinstance(value, (int, float)):
        text = f"{value:,.{digits}f}"
        if _lang(lang) == "tr":
            text = text.replace(",", "§").replace(".", ",").replace("§", ".")
        dec = "," if _lang(lang) == "tr" else "."
        return text.rstrip("0").rstrip(dec) if dec in text else text
    return str(value)


def pct(value: Any, lang: str = "tr", digits: int = 0) -> str:
    if value is None:
        return tx(lang, "no_data")
    n = fmt(100 * float(value), digits, lang)
    return f"%{n}" if _lang(lang) == "tr" else f"{n}%"


# ====================================================================== data
class AtlasData:
    def __init__(self, thesis_root: Path, platform_root: Path, paper_intelligence: Any, store: Any,
                 equity_provider: Callable[[], Any] | None = None):
        self.thesis_root = Path(thesis_root)
        self.platform_root = Path(platform_root)
        self.pi = paper_intelligence
        self.store = store
        self.equity_provider = equity_provider or (lambda: None)
        self._lock = threading.RLock()
        self._base: dict[str, Any] | None = None
        self._freq: dict[tuple[str, str], dict[str, float | None]] = {}
        self._eq_cache: dict[tuple[str, str], dict[str, Any]] = {}
        self.timings: dict[str, float] = {}

    def _tf(self, name: str) -> Path:
        path = self.thesis_root / TF_DIR / name
        if not path.is_file():
            raise AtlasUnavailable(f"Atlas verisi bulunamadı: {TF_DIR / name}")
        return path

    def inputs(self) -> list[str]:
        return ["data/paper01/a01_fur_mahalle.parquet (+ a09 tahsis, a09c 2SFCA; manifest.json)",
                str(TF_DIR / "tf_facilities_existing.parquet"), str(TF_DIR / "tf_candidates.parquet"),
                ".local/published/final_runs (selection_frequency, salt-okunur)"]

    # ---------------------------------------------------------------- base tables
    def base(self) -> dict[str, Any]:
        if self._base is not None:
            return self._base
        with self._lock:
            if self._base is not None:
                return self._base
            t0 = time.perf_counter()
            import geopandas as gpd
            import pandas as pd

            try:
                mah = self.pi._mahalle()
            except Exception as exc:  # noqa: BLE001
                raise AtlasUnavailable(f"Mahalle tablosu okunamadı: {exc}") from exc
            mah = mah.to_crs(epsg=5253).reset_index(drop=True).copy()
            parks = gpd.read_parquet(self._tf("tf_facilities_existing.parquet"),
                                     columns=["facility_id", "name_src", "type_key", "unit_id", "net_area_m2", "geometry"]).to_crs(epsg=5253)
            cands = gpd.read_parquet(self._tf("tf_candidates.parquet"),
                                     columns=["candidate_id", "candidate_type", "unit_id", "area_m2", "audit_class", "geometry"]).to_crs(epsg=5253)
            cands = cands.drop_duplicates("candidate_id").reset_index(drop=True)
            # population: missing stays missing
            pop = mah["pop_total"].astype(float)
            if "pop_is_missing" in mah:
                pop = pop.where(~mah["pop_is_missing"].fillna(False).astype(bool))
            mah["pop_clean"] = pop
            park_area = parks.groupby("unit_id")["net_area_m2"].sum()
            pa = mah["unit_id"].map(park_area).fillna(0.0).astype(float)
            mah["park_m2_per_person"] = np.where(pop > 0, pa / pop, np.nan)
            mah["area_m2_5253"] = mah.geometry.area
            for key, field, *_ in INDICATORS:
                col = mah[field].astype(float) if field in mah else pd.Series(np.nan, index=mah.index)
                mah[f"v_{key}"] = col
                mah[f"p_{key}"] = col.rank(pct=True, method="average", na_option="keep")
            mah["display_mahalle"] = mah["mahalle_src"].map(tr_title) if "mahalle_src" in mah else mah["mahalle_key"].map(tr_title)
            mah["display_ilce"] = mah["ilce_key"].map(district_name)
            idx = {u: i for i, u in enumerate(mah["unit_id"].astype(str))}
            cand_pts = cands.geometry.representative_point()
            self._base = {"mah": mah, "parks": parks, "cands": cands, "cand_xy": np.c_[cand_pts.x.values, cand_pts.y.values],
                          "idx": idx, "mah4326": mah[["unit_id", "geometry"]].to_crs(epsg=4326)}
            self.timings["base_s"] = round(time.perf_counter() - t0, 2)
            return self._base

    def ilces(self) -> list[dict[str, Any]]:
        mah = self.base()["mah"]
        out = []
        for key, grp in mah.groupby("ilce_key"):
            out.append({"ilce_key": key, "name": district_name(key), "ilce_ad": district_name(key), "mahalle_count": int(len(grp))})
        return sorted(out, key=lambda r: r["name"])

    def index(self, ilce: str | None = None) -> list[dict[str, Any]]:
        mah = self.base()["mah"]
        if ilce:
            sel = mah[mah["ilce_key"].str.upper() == ilce.upper()]
            if not len(sel):
                raise AtlasNotFound(f"Böyle bir FUR ilçesi yok: {ilce}")
        else:
            sel = mah
        sel = sel.sort_values(["display_ilce", "display_mahalle"], key=lambda s: s.map(_sort_key))
        return [{"unit_id": r.unit_id, "ilce_key": r.ilce_key, "ilce": r.display_ilce, "mahalle": r.display_mahalle,
                 "ilce_ad": r.display_ilce, "mahalle_ad": r.display_mahalle,
                 "pop": _f(r.pop_clean), "p_vulnerability": _f(getattr(r, "p_vulnerability")), "p_sfca": _f(getattr(r, "p_sfca"))}
                for r in sel.itertuples()]

    def row(self, unit_id: str) -> Any:
        base = self.base()
        i = base["idx"].get(str(unit_id))
        if i is None:
            raise AtlasNotFound(f"Böyle bir FUR mahallesi yok: {unit_id}")
        return base["mah"].iloc[i]

    def locate(self, lon: float, lat: float) -> str | None:
        from shapely.geometry import Point

        m = self.base()["mah4326"]
        hits = m[m.geometry.contains(Point(lon, lat))]
        return str(hits.iloc[0]["unit_id"]) if len(hits) else None

    # ---------------------------------------------------------------- runs
    def runs(self) -> dict[str, dict[str, Any] | None]:
        rows = [r for r in self.store.summaries() if not r.get("load_error")]

        def pick(pattern: str) -> dict[str, Any] | None:
            cands = [r for r in rows if pattern in str(r.get("title") or r.get("run_id"))]
            cands.sort(key=lambda r: (bool(r.get("superseded")), str(r.get("run_id"))), reverse=False)
            fresh = [r for r in cands if not r.get("superseded")]
            best = sorted(fresh or cands, key=lambda r: str(r["run_id"]), reverse=True)
            if not best:
                return None
            r = best[0]
            return {"run_id": r["run_id"], "title": r.get("title"), "superseded": bool(r.get("superseded")),
                    "research_result_ready": bool((r.get("readiness") or {}).get("research_result_ready")),
                    "contract_sha256": r.get("contract_sha256")}

        return {"gundelik": pick("assembled_gundelik"), "afet": pick("assembled_afet")}

    def frequency(self, run: dict[str, Any] | None) -> dict[str, float | None]:
        if not run:
            return {}
        key = (run["run_id"], str(run.get("contract_sha256")))
        if key not in self._freq:
            contract = self.store.get(run["run_id"]).contract
            self._freq[key] = {str(r.get("candidate_id")): _f(r.get("frequency")) for r in contract.get("selection_frequency") or []}
        return self._freq[key]

    # ---------------------------------------------------------------- equity
    def equity_row(self, unit_id: str, run_id: str | None, solution_id: str | None) -> dict[str, Any]:
        if not run_id or not solution_id:
            return {"status": "not_requested"}
        eq = self.equity_provider()
        if eq is None:
            return {"status": "veri_yok", "reason": "equity engine unavailable"}
        key = (run_id, solution_id)
        try:
            if key not in self._eq_cache:
                rows = eq.mahalle_rows(run_id, solution_id)
                self._eq_cache[key] = {str(r.get("unit_id")): r for r in rows}
                while len(self._eq_cache) > 6:
                    self._eq_cache.pop(next(iter(self._eq_cache)))
        except Exception as exc:  # noqa: BLE001 - equity is optional; the card still renders
            return {"status": "veri_yok", "reason": str(exc)[:200]}
        r = self._eq_cache[key].get(str(unit_id))
        if r is None:
            return {"status": "veri_yok", "reason": "no demand node in this mahalle"}
        keep = ("pop", "share_before", "share_after", "d_share_pp", "time_before_s", "time_after_s", "d_time_s",
                "newly_served", "lost_served", "net_served", "class")
        return {"status": "ok", "run_id": run_id, "solution_id": solution_id, **{k: r.get(k) for k in keep}}

    # ---------------------------------------------------------------- card
    def card(self, unit_id: str, run_id: str | None = None, solution_id: str | None = None,
             runs: dict[str, Any] | None = None) -> dict[str, Any]:
        base = self.base()
        r = self.row(unit_id)
        geom = r.geometry
        runs = runs if runs is not None else self.runs()
        fd, fa = self.frequency(runs.get("gundelik")), self.frequency(runs.get("afet"))
        # parks within 800 m (Euclidean from the mahalle boundary; 0 = touches/inside)
        parks = base["parks"]
        hit = parks.sindex.query(geom.buffer(PARK_RADIUS_M), predicate="intersects")
        prow = []
        if len(hit):
            sub = parks.iloc[hit]
            dist = sub.geometry.distance(geom).values
            for (_, p), d in zip(sub.iterrows(), dist):
                if d <= PARK_RADIUS_M:
                    prow.append({"facility_id": p["facility_id"], "name": tr_title(p["name_src"]) if p["name_src"] else None,
                                 "type": tr_title(p["type_key"]) if p["type_key"] else None, "area_m2": _f(p["net_area_m2"]),
                                 "distance_m": round(float(d), 1), "inside_unit": str(p["unit_id"]) == str(unit_id)})
        prow.sort(key=lambda x: (x["distance_m"], -(x["area_m2"] or 0)))
        # candidates in (unit_id) or near (≤ 300 m) the mahalle
        cands = base["cands"]
        hit = cands.sindex.query(geom.buffer(NEAR_CANDIDATE_M), predicate="intersects")
        crow = []
        if len(hit):
            sub = cands.iloc[hit]
            dist = sub.geometry.distance(geom).values
            for (_, c), d in zip(sub.iterrows(), dist):
                inside = str(c["unit_id"]) == str(unit_id)
                if not inside and d > NEAR_CANDIDATE_M:
                    continue
                cid = str(c["candidate_id"])
                crow.append({"candidate_id": cid, "kind": c["candidate_type"], "area_m2": _f(c["area_m2"]),
                             "audit_class": c["audit_class"], "inside": inside, "distance_m": round(float(d), 1),
                             "freq_gundelik": fd.get(cid), "freq_afet": fa.get(cid),
                             "in_gundelik_pool": cid in fd, "in_afet_pool": cid in fa})
        crow.sort(key=lambda x: (-max(x["freq_gundelik"] or -1, x["freq_afet"] or -1), not x["inside"], x["candidate_id"]))
        ind = []
        for key, field, lab_tr, lab_en, u_tr, u_en, kind, higher in INDICATORS:
            ind.append({"key": key, "field": field, "label_tr": lab_tr, "label_en": lab_en, "unit_tr": u_tr, "unit_en": u_en,
                        "kind": kind, "higher_is": higher, "value": _f(r[f"v_{key}"]), "percentile": _f(r[f"p_{key}"])})
        pop = _f(r["pop_clean"])
        area_km2 = _f(r["area_m2_5253"]) / 1e6 if _f(r["area_m2_5253"]) else None
        return {
            "unit_id": str(unit_id),
            "identity": {"ilce_key": r["ilce_key"], "ilce": r["display_ilce"], "mahalle_key": r["mahalle_key"], "mahalle": r["display_mahalle"],
                         "area_km2": area_km2, "pop": pop, "density_per_km2": (pop / area_km2) if (pop is not None and area_km2) else None},
            "indicators": ind,
            "parks": prow, "parks_count_800": len(prow),
            "candidates": crow, "candidates_count": len(crow),
            "candidates_inside": sum(1 for c in crow if c["inside"]),
            "runs": runs,
            "equity": self.equity_row(unit_id, run_id, solution_id),
            "params": {"park_radius_m": PARK_RADIUS_M, "near_candidate_m": NEAR_CANDIDATE_M, "crs": "EPSG:5253"},
        }

    def geometry_4326(self, unit_id: str) -> dict[str, Any]:
        import json

        self.row(unit_id)
        m = self.base()["mah4326"]
        g = m[m["unit_id"].astype(str) == str(unit_id)].geometry.iloc[0].simplify(0.00005, preserve_topology=True)
        from shapely.geometry import mapping

        return json.loads(json.dumps(mapping(g)))


def _sort_key(s: str) -> str:
    table = str.maketrans({"Ç": "C~", "ç": "c~", "Ğ": "G~", "ğ": "g~", "İ": "I~", "ı": "h~", "Ö": "O~", "ö": "o~", "Ş": "S~", "ş": "s~", "Ü": "U~", "ü": "u~"})
    return str(s).translate(table).lower()


# ====================================================================== rendering
_FONT: tuple[str, str] | None = None


def fonts() -> tuple[str, str]:
    """Register DejaVu Sans (bundled with matplotlib, so always present) for Turkish glyphs; it is embedded in the PDF."""
    global _FONT
    if _FONT is not None:
        return _FONT
    import matplotlib
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    pdfmetrics.registerFont(TTFont("DejaVuSans", str(ttf / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(ttf / "DejaVuSans-Bold.ttf")))
    _FONT = ("DejaVuSans", "DejaVuSans-Bold")
    return _FONT


def _freq_color(v: float | None) -> str:
    if v is None or v <= 0:
        return "#b7b0a6"
    for edge, col in ((0.1, "#fdb36b"), (0.25, "#f07b2f"), (0.5, "#c4410c"), (0.75, "#8c2d04")):
        if v < edge:
            return col
    return "#5a1c02"


def _geom_paths(geom: Any) -> list[Any]:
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


def map_png(data: AtlasData, card: dict[str, Any], lang: str = "tr", size_in: float = 3.3, dpi: int = 150) -> bytes:
    """Mahalle, its 800 m ring, neighbours, existing parks and candidates, EPSG:5253, scale bar + north arrow."""
    from matplotlib.collections import PatchCollection
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import PathPatch

    base = data.base()
    r = data.row(card["unit_id"])
    geom = r.geometry
    ring = geom.buffer(PARK_RADIUS_M, quad_segs=12)
    minx, miny, maxx, maxy = ring.bounds
    w, h = maxx - minx, maxy - miny
    side = max(w, h) * 1.04
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    x0, x1, y0, y1 = cx - side / 2, cx + side / 2, cy - side / 2, cy + side / 2
    from shapely.geometry import box

    view = box(x0, y0, x1, y1)
    fig = Figure(figsize=(size_in, size_in), dpi=dpi)
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_facecolor("#f7f3ec")
    mah = base["mah"]
    near = mah.iloc[mah.sindex.query(view, predicate="intersects")]
    patches = [PathPatch(p) for g in near.geometry for p in _geom_paths(g)]
    ax.add_collection(PatchCollection(patches, facecolor="#efe8dd", edgecolor="#c9bba6", linewidth=0.4, zorder=1))
    ax.add_collection(PatchCollection([PathPatch(p) for p in _geom_paths(geom)], facecolor="#d7ece8", edgecolor="#14756a", linewidth=1.3, zorder=3))
    ax.add_collection(PatchCollection([PathPatch(p) for p in _geom_paths(ring)], facecolor="none", edgecolor="#14756a",
                                      linewidth=0.8, linestyle=(0, (4, 3)), zorder=4))
    parks = base["parks"]
    psub = parks.iloc[parks.sindex.query(view, predicate="intersects")]
    if len(psub):
        ax.add_collection(PatchCollection([PathPatch(p) for g in psub.geometry for p in _geom_paths(g.intersection(view))],
                                          facecolor="#7fbf7a", edgecolor="#3f7f3a", linewidth=0.3, alpha=0.85, zorder=5))
    cands = card["candidates"]
    if cands:
        xy = base["cand_xy"]
        ids = base["cands"]["candidate_id"].astype(str).values
        pos = {cid: i for i, cid in enumerate(ids)}
        pts = np.array([xy[pos[c["candidate_id"]]] for c in cands if c["candidate_id"] in pos])
        cols = [_freq_color(c["freq_gundelik"]) for c in cands if c["candidate_id"] in pos]
        sizes = [10 + 34 * (c["freq_gundelik"] or 0) for c in cands if c["candidate_id"] in pos]
        order = np.argsort(sizes)
        ax.scatter(pts[order, 0], pts[order, 1], s=np.array(sizes)[order], c=np.array(cols)[order], edgecolors="#2d2925", linewidths=0.4, zorder=6)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    nice = next(v for v in (100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000) if v >= side / 5)
    bx, by = x0 + side * 0.05, y0 + side * 0.05
    ax.plot([bx, bx + nice], [by, by], color="#2d2925", linewidth=2.4, solid_capstyle="butt", zorder=8)
    label = f"{nice:,} m" if nice < 1000 else f"{nice // 1000:g} km" if nice % 1000 == 0 else f"{nice / 1000:g} km"
    ax.text(bx + nice / 2, by + side * 0.018, label.replace(",", "." if _lang(lang) == "tr" else ","), ha="center", va="bottom", fontsize=6.5, color="#2d2925", zorder=8)
    ax.annotate(tx(lang, "north"), xy=(0.93, 0.95), xytext=(0.93, 0.82), xycoords="axes fraction", ha="center", fontsize=7.5, fontweight="bold",
                arrowprops={"arrowstyle": "-|>", "color": "#2d2925", "lw": 1.1}, zorder=8)
    ax.text(0.02, 0.98, tx(lang, "map_title"), transform=ax.transAxes, fontsize=5.5, color="#6f665c", va="top", zorder=8)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi)
    return buf.getvalue()


def _styles(lang: str) -> dict[str, Any]:
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle

    body, bold = fonts()
    ink, muted = colors.HexColor("#2d2925"), colors.HexColor("#6f665c")
    return {
        "body": body, "bold": bold,
        "h1": ParagraphStyle("h1", fontName=bold, fontSize=16, leading=19, textColor=ink),
        "h2": ParagraphStyle("h2", fontName=bold, fontSize=9.5, leading=12, textColor=colors.HexColor("#14756a"), spaceBefore=4, spaceAfter=2),
        "p": ParagraphStyle("p", fontName=body, fontSize=7.6, leading=9.6, textColor=ink),
        "small": ParagraphStyle("small", fontName=body, fontSize=6.4, leading=8, textColor=muted),
        "badge": ParagraphStyle("badge", fontName=bold, fontSize=7, leading=9, textColor=colors.HexColor("#8a5a12")),
        "cell": ParagraphStyle("cell", fontName=body, fontSize=6.9, leading=8.2, textColor=ink),
    }


def _table(rows: list[list[Any]], widths: list[float], st: dict[str, Any], header: bool = True, size: float = 6.9) -> Any:
    from reportlab.lib import colors
    from reportlab.platypus import Table, TableStyle

    from reportlab.lib.units import mm

    total = sum(widths)
    if total > CONTENT_W_MM * mm:  # keep every table inside the frame (A4 minus margins and frame padding)
        widths = [w * CONTENT_W_MM * mm / total for w in widths]
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    cmds = [("FONTNAME", (0, 0), (-1, -1), st["body"]), ("FONTSIZE", (0, 0), (-1, -1), size),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#2d2925")), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#e3d7c6")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 1.4), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.4),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
    if header:
        cmds += [("FONTNAME", (0, 0), (-1, 0), st["bold"]), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f7f3ec"))]
    else:
        cmds += [("FONTNAME", (0, 0), (0, -1), st["bold"])]
    t.setStyle(TableStyle(cmds))
    return t


def _pct_bar(p: float | None, width: float = 46, height: float = 6) -> Any:
    from reportlab.graphics.shapes import Drawing, Line, Rect
    from reportlab.lib import colors

    d = Drawing(width, height + 2)
    d.add(Rect(0, 1, width, height, fillColor=colors.HexColor("#efe8dd"), strokeColor=None))
    if p is not None:
        d.add(Rect(0, 1, width * max(0.0, min(1.0, p)), height, fillColor=colors.HexColor("#1f9b8e"), strokeColor=None))
        d.add(Line(width / 2, 0, width / 2, height + 2, strokeColor=colors.HexColor("#6f665c"), strokeWidth=0.4))
    return d


def card_flowables(data: AtlasData, card: dict[str, Any], lang: str, generated: str) -> list[Any]:
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, Image, Paragraph, Spacer, Table, TableStyle

    lang = _lang(lang)
    st = _styles(lang)
    E = xml_escape
    idt = card["identity"]
    nd = tx(lang, "no_data")
    out: list[Any] = []
    head = Table([[Paragraph(f"{E(tx(lang, 'card'))} · {E(idt['mahalle'])}", st["h1"]),
                   Paragraph(E(tx(lang, "exploratory")), st["badge"])]], colWidths=[118 * mm, 58 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    out += [head, Paragraph(E(f"{idt['ilce']} · {card['unit_id']}"), st["small"]),
            HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#e3d7c6"), spaceBefore=3, spaceAfter=4)]
    # identity + map side by side
    img = Image(io.BytesIO(map_png(data, card, lang)), width=82 * mm, height=82 * mm)
    ident = [[tx(lang, "ilce"), idt["ilce"]], [tx(lang, "mahalle"), idt["mahalle"]], [tx(lang, "unit"), card["unit_id"]],
             [tx(lang, "area"), f"{fmt(idt['area_km2'], 3, lang)} km²" if idt["area_km2"] is not None else nd],
             [tx(lang, "pop"), fmt(idt["pop"], 0, lang)],
             [tx(lang, "density"), f"{fmt(idt['density_per_km2'], 0, lang)} {'kişi/km²' if lang == 'tr' else 'persons/km²'}" if idt["density_per_km2"] is not None else nd]]
    legend = [[_swatch("#d7ece8", "#14756a"), tx(lang, "lg_mahalle")], [_swatch(None, "#14756a", dashed=True), tx(lang, "lg_ring")],
              [_swatch("#7fbf7a", "#3f7f3a"), tx(lang, "lg_park")], [_dot("#c4410c"), tx(lang, "lg_cand")], [_dot("#b7b0a6"), tx(lang, "lg_cand0")]]
    leg = Table(legend, colWidths=[6 * mm, 80 * mm])
    leg.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), st["body"]), ("FONTSIZE", (0, 0), (-1, -1), 6.5), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                             ("TOPPADDING", (0, 0), (-1, -1), 0.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 0.6), ("LEFTPADDING", (0, 0), (-1, -1), 1)]))
    right = [Paragraph(E(tx(lang, "identity")), st["h2"]), _table(ident, [28 * mm, 60 * mm], st, header=False), Spacer(1, 4), leg]
    side = Table([[img, right]], colWidths=[86 * mm, 90 * mm], hAlign="LEFT")
    side.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    out.append(side)
    # indicators
    out.append(Paragraph(E(tx(lang, "indicators")), st["h2"]))
    rows = [[tx(lang, "ind"), tx(lang, "value"), tx(lang, "pct"), "", tx(lang, "reading")]]
    for i in card["indicators"]:
        unit = i["unit_tr"] if lang == "tr" else i["unit_en"]
        unit = "" if unit == "0–1" else unit
        val = pct(i["value"], lang, 1) if i["kind"] == "ratio" else (f"{fmt(i['value'], 2, lang)} {unit}".strip() if i["value"] is not None else nd)
        rows.append([i["label_tr"] if lang == "tr" else i["label_en"], val, pct(i["percentile"], lang), _pct_bar(i["percentile"]), tx(lang, i["higher_is"])])
    out.append(_table(rows, [62 * mm, 34 * mm, 22 * mm, 20 * mm, 44 * mm], st))
    # parks
    out.append(Paragraph(E(tx(lang, "parks")), st["h2"]))
    parks = card["parks"]
    if parks:
        out.append(Paragraph(E(tx(lang, "parks_n", n=len(parks), k=min(len(parks), MAX_CARD_PARKS))), st["small"]))
        rows = [[tx(lang, "name"), tx(lang, "type"), tx(lang, "area"), tx(lang, "dist")]]
        for p in parks[:MAX_CARD_PARKS]:
            rows.append([Paragraph(E(p["name"] or nd), st["cell"]), Paragraph(E(p["type"] or nd), st["cell"]),
                         f"{fmt(p['area_m2'], 0, lang)} m²" if p["area_m2"] is not None else nd, f"{fmt(p['distance_m'], 0, lang)} m"])
        out.append(_table(rows, [82 * mm, 50 * mm, 26 * mm, 24 * mm], st))
    else:
        out.append(Paragraph(E(tx(lang, "parks_none")), st["p"]))
    # candidates
    out.append(Paragraph(E(tx(lang, "cands")), st["h2"]))
    cands = card["candidates"]
    if cands:
        out.append(Paragraph(E(tx(lang, "cands_n", n=len(cands), k=min(len(cands), MAX_CARD_CANDIDATES))), st["small"]))
        kinds = KIND_TR if lang == "tr" else KIND_EN
        rows = [[tx(lang, "cand"), tx(lang, "type"), tx(lang, "area"), tx(lang, "where"), tx(lang, "f_daily"), tx(lang, "f_afet")]]
        for c in cands[:MAX_CARD_CANDIDATES]:
            where = tx(lang, "inside") if c["inside"] else f"{tx(lang, 'near')} · {fmt(c['distance_m'], 0, lang)} m"
            rows.append([c["candidate_id"], kinds.get(c["kind"], c["kind"]), f"{fmt(c['area_m2'], 0, lang)} m²" if c["area_m2"] is not None else nd,
                         where, pct(c["freq_gundelik"], lang, 1), pct(c["freq_afet"], lang, 1)])
        out.append(_table(rows, [26 * mm, 26 * mm, 28 * mm, 34 * mm, 34 * mm, 34 * mm], st))
    else:
        out.append(Paragraph(E(tx(lang, "cands_none")), st["p"]))
    # equity
    out.append(Paragraph(E(tx(lang, "equity")), st["h2"]))
    eq = card["equity"]
    if eq.get("status") == "ok":
        rows = [["", tx(lang, "before"), tx(lang, "after", sol=eq["solution_id"]), tx(lang, "change")],
                [tx(lang, "served_share"), pct(eq["share_before"], lang, 1), pct(eq["share_after"], lang, 1),
                 f"{fmt(eq['d_share_pp'], 2, lang)} {'yp' if lang == 'tr' else 'pp'}" if eq["d_share_pp"] is not None else nd],
                [tx(lang, "access_time"), f"{fmt(eq['time_before_s'], 0, lang)} s" if eq["time_before_s"] is not None else nd,
                 f"{fmt(eq['time_after_s'], 0, lang)} s" if eq["time_after_s"] is not None else nd,
                 f"{fmt(eq['d_time_s'], 0, lang)} s" if eq["d_time_s"] is not None else nd]]
        out.append(_table(rows, [62 * mm, 40 * mm, 40 * mm, 40 * mm], st))
    elif eq.get("status") == "not_requested":
        out.append(Paragraph(E(tx(lang, "eq_none")), st["p"]))
    else:
        out.append(Paragraph(E(tx(lang, "eq_unavailable", reason=eq.get("reason") or "")), st["p"]))
    # notes
    runs = card["runs"]
    rd = (runs.get("gundelik") or {}).get("run_id") or tx(lang, "run_missing")
    ra = (runs.get("afet") or {}).get("run_id") or tx(lang, "run_missing")
    out += [Spacer(1, 4), HRFlowable(width="100%", thickness=0.4, color=colors.HexColor("#e3d7c6"), spaceAfter=2),
            Paragraph(E(tx(lang, "notes")), st["badge"])]
    for k in ("note1", "note2", "note3"):
        out.append(Paragraph(E(tx(lang, k)), st["small"]))
    out.append(Paragraph(E(f"{tx(lang, 'runs', d=rd, a=ra)} · {tx(lang, 'generated', t=generated)}"), st["small"]))
    return out


def _swatch(fill: str | None, stroke: str, dashed: bool = False) -> Any:
    from reportlab.graphics.shapes import Drawing, Rect
    from reportlab.lib import colors

    d = Drawing(12, 8)
    d.add(Rect(1, 1, 10, 6, fillColor=colors.HexColor(fill) if fill else None, strokeColor=colors.HexColor(stroke),
               strokeWidth=0.8, strokeDashArray=[2, 1.5] if dashed else None))
    return d


def _dot(fill: str) -> Any:
    from reportlab.graphics.shapes import Circle, Drawing
    from reportlab.lib import colors

    d = Drawing(12, 8)
    d.add(Circle(6, 4, 3, fillColor=colors.HexColor(fill), strokeColor=colors.HexColor("#2d2925"), strokeWidth=0.4))
    return d


def _doc(buffer: io.BytesIO, title: str) -> Any:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate

    return SimpleDocTemplate(buffer, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=13 * mm,
                             title=title, author="PARETİZ", subject=title)


def _page_footer(lang: str, label: str) -> Callable[[Any, Any], None]:
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    def draw(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont(fonts()[0], 6.5)
        canvas.setFillColor(colors.HexColor("#6f665c"))
        canvas.drawString(14 * mm, 7 * mm, f"PARETİZ · {label} · {tx(lang, 'exploratory')}")
        canvas.drawRightString(196 * mm, 7 * mm, tx(lang, "page", n=doc.page))
        canvas.restoreState()
    return draw


def _fit(flowables: list[Any]) -> Any:
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepInFrame

    # A4 frame minus margins: one page guaranteed (content shrinks if it would overflow)
    return KeepInFrame(CONTENT_W_MM * mm, CONTENT_H_MM * mm, flowables, mode="shrink")


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")


def card_pdf(data: AtlasData, unit_id: str, lang: str = "tr", run_id: str | None = None, solution_id: str | None = None) -> bytes:
    lang = _lang(lang)
    card = data.card(unit_id, run_id, solution_id)
    buf = io.BytesIO()
    label = f"{tx(lang, 'card')} · {card['identity']['mahalle']}"
    doc = _doc(buf, label)
    footer = _page_footer(lang, label)
    doc.build([_fit(card_flowables(data, card, lang, _now()))], onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def atlas_pdf(data: AtlasData, ilce: str, lang: str = "tr", run_id: str | None = None, solution_id: str | None = None,
              progress: Callable[[int, int], None] | None = None) -> bytes:
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, Spacer

    lang = _lang(lang)
    rows = data.index(ilce)
    total = len(rows)
    st = _styles(lang)
    E = xml_escape
    name = district_name(ilce)
    runs = data.runs()
    generated = _now()
    story: list[Any] = []
    # cover
    rd = (runs.get("gundelik") or {}).get("run_id") or tx(lang, "run_missing")
    ra = (runs.get("afet") or {}).get("run_id") or tx(lang, "run_missing")
    story.append(_fit([Spacer(1, 60 * mm), Paragraph(E(f"{tx(lang, 'atlas')} · {name}"), st["h1"]), Spacer(1, 4),
                       Paragraph(E(tx(lang, "cover_sub", ilce=name, n=total)), st["p"]), Spacer(1, 3),
                       Paragraph(E(tx(lang, "exploratory")), st["badge"]), Spacer(1, 10),
                       Paragraph(E(tx(lang, "cover_note")), st["p"]), Spacer(1, 6),
                       *[Paragraph(E(tx(lang, k)), st["small"]) for k in ("note1", "note2", "note3")],
                       Spacer(1, 4), Paragraph(E(f"{tx(lang, 'runs', d=rd, a=ra)} · {tx(lang, 'generated', t=generated)}"), st["small"])]))
    story.append(PageBreak())
    # index: one page; two columns when the ilçe is large
    head = [tx(lang, "mahalle"), tx(lang, "pop"), tx(lang, "idx_page")]
    entries = [[r["mahalle"], fmt(r["pop"], 0, lang), str(i + 3)] for i, r in enumerate(rows)]
    size = 7.0 if total <= 45 else 6.0 if total <= 90 else 5.4
    if total > 45:
        half = (total + 1) // 2
        left, right = entries[:half], entries[half:]
        right += [["", "", ""]] * (len(left) - len(right))
        tbl = _table([head + head] + [a + b for a, b in zip(left, right)], [48 * mm, 22 * mm, 14 * mm] * 2, st, size=size)
    else:
        head = [tx(lang, "mahalle"), tx(lang, "pop"), f"{tx(lang, 'pct')} · {INDICATORS[0][2] if lang == 'tr' else INDICATORS[0][3]}",
                f"{tx(lang, 'pct')} · {INDICATORS[1][2] if lang == 'tr' else INDICATORS[1][3]}", tx(lang, "idx_page")]
        entries = [[r["mahalle"], fmt(r["pop"], 0, lang), pct(r["p_vulnerability"], lang), pct(r["p_sfca"], lang), str(i + 3)] for i, r in enumerate(rows)]
        tbl = _table([head] + entries, [58 * mm, 26 * mm, 40 * mm, 38 * mm, 14 * mm], st, size=size)
    story.append(_fit([Paragraph(E(f"{tx(lang, 'index')} · {name}"), st["h1"]), Spacer(1, 4), tbl]))
    # pages
    for i, r in enumerate(rows):
        story.append(PageBreak())
        card = data.card(r["unit_id"], run_id, solution_id, runs=runs)
        story.append(_fit(card_flowables(data, card, lang, generated)))
        if progress:
            progress(i + 1, total)
    buf = io.BytesIO()
    label = f"{tx(lang, 'atlas')} · {name}"
    doc = _doc(buf, label)
    footer = _page_footer(lang, label)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


# ====================================================================== jobs
class AtlasJobs:
    """In-process atlas builds polled by job id (one worker; finished jobs are kept briefly)."""

    def __init__(self, data: AtlasData, keep: int = 6):
        self.data = data
        self.keep = keep
        self.jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._sem = threading.Semaphore(1)

    def active(self) -> int:
        with self._lock:
            return self._active_locked()

    def _active_locked(self) -> int:
        return sum(1 for j in self.jobs.values() if j["status"] in ("queued", "running"))

    def start(self, ilce: str, lang: str, run_id: str | None, solution_id: str | None) -> dict[str, Any]:
        total = len(self.data.index(ilce))  # 404 before a job exists
        job_id = uuid.uuid4().hex[:12]
        job = {"job_id": job_id, "ilce": ilce.upper(), "lang": _lang(lang), "status": "queued", "done": 0, "total": total,
               "error": None, "started": time.time(), "seconds": None, "pdf": None}
        with self._lock:
            if self._active_locked() >= MAX_ACTIVE_JOBS:
                raise AtlasBusy(f"Aynı anda en çok {MAX_ACTIVE_JOBS} atlas işi kuyrukta ya da çalışıyor olabilir; biri bitince yeniden deneyin.")
            self.jobs[job_id] = job
            finished = [k for k, j in self.jobs.items() if j["status"] in ("done", "error")]
            for k in finished[:-self.keep]:
                self.jobs.pop(k, None)

        def run() -> None:
            with self._sem:
                job["status"] = "running"
                t0 = time.perf_counter()
                try:
                    def prog(done: int, tot: int) -> None:
                        job["done"], job["total"] = done, tot
                    job["pdf"] = atlas_pdf(self.data, ilce, lang, run_id, solution_id, progress=prog)
                    job["status"] = "done"
                except Exception as exc:  # noqa: BLE001 - reported to the poller
                    job["status"], job["error"] = "error", str(exc)[:300]
                job["seconds"] = round(time.perf_counter() - t0, 1)

        threading.Thread(target=run, name=f"atlas-{job_id}", daemon=True).start()
        return self.public(job)

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self.jobs.get(job_id)
        if job is None:
            raise AtlasNotFound("Böyle bir atlas işi yok.")
        return job

    @staticmethod
    def public(job: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in job.items() if k != "pdf"} | {"ready": job["pdf"] is not None}
