"""Veri Kataloğu / Data Catalogue — a searchable inventory of every dataset PARETİZ reads or serves.

Sources (all read-only):

* ``03_data_repository/**`` files: map layers (``SpatialData._vector_specs``), thesis-final ``tf_*`` tables,
  copied DİRİ / CLIMORFA / PlanX / SAM3 inputs, manifests; SHA-256 and roles from the repository manifests;
* ``platform/data/paper01`` copies (``manifest.json``);
* published ``paretiz_core`` final runs (``.local/published/manifest.json``);
* OGC API – Features collections (``engine.ext_ogc.OgcCatalog``, looked up at request time);
* the derived products of the analytic tools (robustness, equity, standards, flows …) with the endpoint that
  produces them; availability is the presence of the route in the running app;
* the live OpenStreetMap (Overpass) layers.

The file scan is cached and keyed on (path, mtime, size) of every catalogued file; schemas are cached per
file version. Only repository-relative paths are ever returned. Feature/row counts come from file metadata
(GeoParquet footer, GPKG/SHP header, manifests); a count that would need a full read of a large text file is
left as ``None`` ("Veri yok") until a schema request samples the file, and the sample is labelled as such.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import re
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

KINDS = ("vector", "table", "run", "derived", "other")
GROUPS = ("thesis_final", "paper01", "data_repository", "runs", "ogc", "derived", "osm")
ANALYTIC_CRS = "EPSG:5253"
DISPLAY_CRS = "EPSG:4326"

SKIP_SUFFIXES = {".cpg", ".dbf", ".prj", ".shx", ".qmd", ".qgz", ".md", ".sbn", ".sbx", ".lock", ".pyc"}
VECTOR_SUFFIXES = {".geojson", ".gpkg", ".shp", ".kml"}
TABLE_SUFFIXES = {".csv", ".xlsx", ".xls"}
SAMPLE_ROWS = 50_000           # parquet / csv sample when column statistics are missing
VECTOR_SAMPLE = 5_000          # GDAL formats: null shares from the first N features
TEXT_SAMPLE_BYTES = 8 << 20    # big GeoJSON: parse features from the first 8 MB only
GDAL_FULL_LIMIT = 40 << 20     # GeoJSON above this size is sampled by hand instead of opened with GDAL
HASH_VERIFY_LIMIT = 128 << 20  # SHA-256 re-check on the detail card only below this size
SIGNATURE_TTL_S = 2.0

# Whole words/phrases only (never inside another word); a Turkish suffix, with or without an apostrophe,
# is consumed with the phrase so no fragment such as "...nda" is left behind.
_FORBIDDEN = re.compile(r"(?i)(?<![^\W_])(?:[iİı]z[\s_-]*dmp|deprem[\s_-]+master[\s_-]+plan)[^\W_]*(?:['’][^\W_]+)?")
FORBIDDEN_REPLACEMENT = "kaynak proje"
SEARCH_MAX_CHARS = 200
SEARCH_MAX_TERMS = 20
CACHE_MAX_ENTRIES = 512  # bound for the per-file schema and SHA-256 caches (LRU)
_CSV_FORMULA_LEAD = ("=", "+", "-", "@", "\t", "\r")
_ABS_PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/][^\s\"'<>|,;]*")
_TOKEN = re.compile(r"[A-Za-z0-9_]+")
_TR_FOLD = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "Ş": "s", "ğ": "g", "Ğ": "g", "ç": "c", "Ç": "c", "ö": "o", "Ö": "o", "ü": "u", "Ü": "u", "â": "a", "î": "i", "û": "u"})
_GENERIC_STEMS = {"manifest", "index", "data", "config", "readme", "metadata", "summary", "dpark"}

EN_LAYER_TITLES = {
    "mahalle": "Neighbourhood boundaries", "ilce": "District boundaries", "binalar_ibb": "İBB buildings · raw",
    "yollar_ibb": "İBB roads · raw", "space_syntax_roads": "Space Syntax road segments (PlanX)", "adalar": "Urban blocks / parcels",
    "grid_150m": "150 m analysis grid", "network_2sfca_250m": "Audited network 2SFCA · 250 m grid",
    "diri_park_bahceler": "DİRİ parks and gardens", "park_envanteri": "Public open-space inventory",
    "tehlike_indeksi": "Composite vulnerability index", "toplanma_alanlari": "Emergency assembly areas · points",
}

TF_TITLES = {
    "tf_demand_buildings": ("Talep · bina düzeyi (d_i, w_i, ağ bağlantısı)", "Demand · building level (d_i, w_i, network snap)"),
    "tf_demand_nodes": ("Talep · ağ düğümü düzeyi (d_n, w_n)", "Demand · network-node level (d_n, w_n)"),
    "tf_vulnerability_units": ("Kırılganlık ağırlıkları · mahalle", "Vulnerability weights · neighbourhood"),
    "tf_facilities_existing": ("Mevcut tesisler J^E · afet kapasiteleri", "Existing facilities J^E · disaster capacities"),
    "tf_access_points_existing": ("Mevcut tesis erişim noktaları", "Access points of existing facilities"),
    "tf_candidates": ("Aday alanlar J^C ∪ J^U · ΔK, q_j, denetim sınıfı", "Candidate sites J^C ∪ J^U · ΔK, q_j, audit class"),
    "tf_access_points_candidates": ("Aday erişim noktaları", "Access points of candidates"),
    "tf_od_node_facility": ("Seyrek OD · düğüm → tesis (N0/N1/N2 s)", "Sparse OD · node → facility (N0/N1/N2 s)"),
    "tf_facilities_existing_daily": ("Gündelik rol · mevcut açık alanlar (K_DAILY)", "Everyday role · existing open spaces (K_DAILY)"),
    "tf_access_points_daily_extra": ("Gündelik ek tesis erişim noktaları", "Access points of extra everyday facilities"),
    "tf_od_node_facility_daily_extra": ("Seyrek OD · gündelik ek tesisler", "Sparse OD · extra everyday facilities"),
    "tf_od_facility_index": ("OD tesis dizini", "OD facility index"),
}

# OGC collections that serve the same data as a catalogued file (so the file card can offer the OGC export).
OGC_FOR_FILE = {
    "03_data_repository/02_interim/paper01/a02_open_space_inventory.parquet": "parks",
    "03_data_repository/01_raw/diri/green_spaces.geojson": "diri-parks",
    "platform/data/paper01/a01_fur_mahalle.parquet": "mahalle",
    "platform/data/paper01/grid_green_space_2sfca.gpkg": "h3",
    **{f"platform/data/paper01/a10_candidates_{k}.parquet": f"candidates-{k}" for k in ("protect", "upgrade", "connect", "create")},
}
# mapux attribute-table datasets for files that are not plain map layers
MAPUX_FOR_FILE = {
    "platform/data/paper01/a01_fur_mahalle.parquet": "intel:mahalle",
    "platform/data/paper01/grid_green_space_2sfca.gpkg": "intel:h3",
    **{f"platform/data/paper01/a10_candidates_{k}.parquet": f"iv:{k}" for k in ("protect", "upgrade", "connect", "create")},
}
MAPUX_FOR_OGC = {"mahalle": "intel:mahalle", "h3": "intel:h3", "parks": "layer:park_envanteri", "diri-parks": "layer:diri_park_bahceler",
                 **{f"candidates-{k}": f"iv:{k}" for k in ("protect", "upgrade", "connect", "create")}}

# Derived products of the analytic tools. ``downloads`` are GET endpoints that answer without parameters.
DERIVED: list[dict[str, Any]] = [
    {"tool": "robust", "tr": "Sağlamlık atlası · aday × senaryo seçim payları", "en": "Robustness atlas · candidate × scenario selection shares",
     "endpoint": "/api/v1/ext/robust/matrix", "downloads": ["/api/v1/ext/robust/matrix.csv"], "ogc": ["robust_gundelik", "robust_afet"], "geometry": "Point"},
    {"tool": "equity", "tr": "Hakkaniyet etkisi · mahalle önce/sonra", "en": "Equity impact · neighbourhood before/after",
     "endpoint": "/api/v1/ext/equity/mahalle", "downloads": [], "run_downloads": ["/api/v1/ext/equity/mahalle.csv"], "solution": "S0000", "ogc": ["equity_gundelik_status_quo", "equity_afet_status_quo"], "geometry": "MultiPolygon"},
    {"tool": "standards", "tr": "Yeşil alan standartları · m²/kişi ve yakınlık", "en": "Green-space standards · m²/person and proximity",
     "endpoint": "/api/v1/ext/standards/evaluate", "downloads": ["/api/v1/ext/standards/evaluate.csv"], "ogc": ["standards_mahalle"], "geometry": "MultiPolygon"},
    {"tool": "flows", "tr": "Talep → tesis akış çizgileri", "en": "Demand → facility flow lines",
     "endpoint": "/api/v1/ext/flows/lines", "downloads": [], "run_downloads": ["/api/v1/ext/flows/lines.csv"], "solution": "S0000", "geometry": "LineString"},
    {"tool": "crowding", "tr": "Tesis kalabalığı · kapasite baskısı", "en": "Facility crowding · capacity pressure",
     "endpoint": "/api/v1/ext/crowding/evaluate", "downloads": [], "run_downloads": ["/api/v1/ext/crowding/facilities.csv"], "geometry": "Point"},
    {"tool": "feasible", "tr": "Uygulanabilirlik riski · portföy", "en": "Implementation risk · portfolio",
     "endpoint": "/api/v1/ext/feasible/solutions", "downloads": [], "run_downloads": ["/api/v1/ext/feasible/risk.csv"], "solution": "S0000"},
    {"tool": "budget", "tr": "Bütçe–kazanım eğrisi", "en": "Budget–gain curve",
     "endpoint": "/api/v1/ext/budget/curve", "downloads": [], "run_downloads": ["/api/v1/ext/budget/curve.csv"]},
    {"tool": "decide", "tr": "Karar günlüğü ve oturumlar (SHA-256 zinciri)", "en": "Decision log and sessions (SHA-256 chain)",
     "endpoint": "/api/v1/ext/decide/log", "downloads": ["/api/v1/ext/decide/log.csv", "/api/v1/ext/decide/sessions.csv"]},
    {"tool": "cockpit", "tr": "Karar kokpiti özeti", "en": "Decision cockpit summary",
     "endpoint": "/api/v1/ext/cockpit/summary", "downloads": ["/api/v1/ext/cockpit/summary.xlsx"]},
    {"tool": "evidence", "tr": "Kanıt matrisi · koşu doğrulaması", "en": "Evidence matrix · run verification",
     "endpoint": "/api/v1/ext/evidence/matrix", "downloads": ["/api/v1/ext/evidence/matrix.csv"]},
    {"tool": "front3d", "tr": "Pareto cephesi · 3B", "en": "Pareto front · 3D", "endpoint": "/api/v1/ext/front3d/front", "downloads": []},
    {"tool": "notes", "tr": "Plan notları (katılımcı)", "en": "Plan notes (participatory)",
     "endpoint": "/api/v1/ext/notes/notes", "downloads": ["/api/v1/ext/notes/export.geojson", "/api/v1/ext/notes/export.csv"], "ogc": ["notes"], "geometry": "Point"},
    {"tool": "phasing", "tr": "Etaplama planı (dönem bütçeleri)", "en": "Phasing plan (period budgets)", "endpoint": "/api/v1/ext/phasing/plan", "method": "POST", "downloads": []},
    {"tool": "whatif", "tr": "Hızlı etki · çizilen park", "en": "Quick impact · drawn park", "endpoint": "/api/v1/ext/whatif/evaluate", "method": "POST", "downloads": []},
    {"tool": "disrupt", "tr": "Ağ kesintisi etkisi", "en": "Network disruption impact", "endpoint": "/api/v1/ext/disrupt/evaluate", "method": "POST", "downloads": []},
    {"tool": "shade", "tr": "Gölge ve güneşlenme", "en": "Shade and sun hours", "endpoint": "/api/v1/ext/shade/analyze", "method": "POST", "downloads": []},
    {"tool": "coolwalk", "tr": "Serin yürüyüş rotası", "en": "Cool-walk route", "endpoint": "/api/v1/ext/coolwalk/route", "method": "POST", "downloads": []},
    {"tool": "sites", "tr": "Aday havuzu süzgeci", "en": "Candidate pool filter", "endpoint": "/api/v1/ext/sites/pool", "downloads": []},
    {"tool": "spatial", "tr": "Sıcak nokta ve boşluk analizi", "en": "Hot-spot and gap analysis", "endpoint": "/api/v1/ext/spatial/hotspot", "downloads": []},
    {"tool": "radial", "tr": "Mahalle profilleri (radyal)", "en": "Neighbourhood profiles (radial)", "endpoint": "/api/v1/ext/radial/profiles", "downloads": []},
    {"tool": "site3d", "tr": "Aday çevresi 3B sahne", "en": "Candidate surroundings 3D scene", "endpoint": "/api/v1/ext/site3d/scene", "downloads": []},
    {"tool": "atlas", "tr": "Mahalle atlası (PDF)", "en": "Neighbourhood atlas (PDF)", "endpoint": "/api/v1/ext/atlas/index", "downloads": []},
    {"tool": "dossier", "tr": "Karar dosyası (PDF/DOCX/HTML)", "en": "Decision dossier (PDF/DOCX/HTML)", "endpoint": "/api/v1/ext/dossier/preview", "downloads": []},
    {"tool": "sheets", "tr": "Pafta seti (PDF)", "en": "Map sheet set (PDF)", "endpoint": "/api/v1/ext/sheets/sheets.pdf", "downloads": []},
    {"tool": "deck", "tr": "Sunum destesi (PPTX)", "en": "Slide deck (PPTX)", "endpoint": "/api/v1/ext/deck/deck.pptx", "downloads": []},
    {"tool": "offline", "tr": "Çevrimdışı pano (HTML)", "en": "Offline dashboard (HTML)", "endpoint": "/api/v1/ext/offline/dashboard.html", "downloads": []},
    {"tool": "bundle", "tr": "Veri paketi (zip)", "en": "Data bundle (zip)", "endpoint": "/api/v1/ext/bundle/jobs", "method": "POST", "downloads": []},
    {"tool": "importer", "tr": "İçe aktarılan katmanlar (oturum)", "en": "Imported layers (session)", "endpoint": "/api/v1/ext/importer/layers", "downloads": []},
]


OWNER_EN = {
    "Tez çalışması": "Thesis work", "Tez çalışması (Makale 01)": "Thesis work (Paper 01)", "Tez çalışması · İBB": "Thesis work · İBB",
    "OpenStreetMap katkıcıları": "OpenStreetMap contributors", "İBB (DASK poliçe tabloları)": "İBB (DASK policy tables)",
    "İBB (TÜİK sayımları)": "İBB (TÜİK counts)",
}


class CatalogItemNotFound(LookupError):
    pass


class CatalogQueryInvalid(ValueError):
    """Search text over the length / term bounds (HTTP 422)."""


# ------------------------------------------------------------------ helpers
def fold(text: Any) -> str:
    return str(text or "").translate(_TR_FOLD).casefold()


def scrub(value: Any) -> Any:
    """Remove absolute local paths and forbidden plan names from any payload string (safety net)."""
    if isinstance(value, str):
        out = _ABS_PATH.sub("[yerel yol]", value)
        return _FORBIDDEN.sub(FORBIDDEN_REPLACEMENT, out)
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v) for v in value]
    return value


def scrub_text(value: Any) -> str:
    """``scrub`` for one message (error text, note, failure reason): always returns a string."""
    return str(scrub(str(value if value is not None else "")))


def search_terms(q: str | None) -> list[str]:
    """Folded search terms; raises :class:`CatalogQueryInvalid` over 200 characters or 20 terms."""
    text = q or ""
    if len(text) > SEARCH_MAX_CHARS:
        raise CatalogQueryInvalid(f"Arama metni en çok {SEARCH_MAX_CHARS} karakter olabilir / search text is limited to {SEARCH_MAX_CHARS} characters.")
    terms = [fold(t) for t in text.split() if t.strip()]
    if len(terms) > SEARCH_MAX_TERMS:
        raise CatalogQueryInvalid(f"Arama en çok {SEARCH_MAX_TERMS} terim içerebilir / search is limited to {SEARCH_MAX_TERMS} terms.")
    return terms


def csv_safe(value: Any) -> Any:
    """Formula-injection guard for spreadsheet CSV: a text cell starting with = + - @ TAB CR gets a ' prefix."""
    if isinstance(value, str) and value.startswith(_CSV_FORMULA_LEAD):
        return "'" + value
    return value


def _lru_get(cache: "OrderedDict[tuple, Any]", key: tuple) -> Any:
    hit = cache.get(key)
    if hit is not None:
        cache.move_to_end(key)
    return hit


def _lru_put(cache: "OrderedDict[tuple, Any]", key: tuple, value: Any, limit: int = CACHE_MAX_ENTRIES) -> None:
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > limit:
        cache.popitem(last=False)


def fix_mojibake(text: str) -> str:
    if text and any(ch in text for ch in ("Ã", "Ä", "Å")):
        try:
            return text.encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            try:
                return text.encode("latin-1").decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                return text
    return text


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", fold(text)).strip("_")


def iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds")


def full_stem(name: str) -> str:
    low = name.lower()
    for suffix in (".geojson.gz", ".json.gz", ".csv.gz"):
        if low.endswith(suffix):
            return name[: -len(suffix)]
    return name.rsplit(".", 1)[0] if "." in name else name


def file_format(name: str) -> str:
    low = name.lower()
    if low.endswith(".geojson.gz"):
        return "geojson.gz"
    return low.rsplit(".", 1)[-1] if "." in low else ""


def crs_label(crs: Any) -> str | None:
    """GeoParquet / pyogrio CRS → 'EPSG:xxxx' (or a short name)."""
    if crs is None:
        return None
    if isinstance(crs, dict):
        ident = crs.get("id") or {}
        if ident.get("authority") and ident.get("code") is not None:
            return f"{ident['authority']}:{ident['code']}"
        name = str(crs.get("name") or "")
        if "TM27" in name.upper():
            return ANALYTIC_CRS
        return name or None
    text = str(crs)
    if text.upper().startswith("EPSG:"):
        return text.upper()
    if "TM27" in text.upper() or "TM 27" in text.upper():
        return ANALYTIC_CRS
    if "CRS84" in text.upper():
        return "OGC:CRS84"
    match = re.search(r'AUTHORITY\["EPSG","(\d+)"\]\]\s*$', text)
    if match:
        return f"EPSG:{match.group(1)}"
    return text[:60]


def attribution(rel: str, source_project: str | None = None) -> dict[str, str | None]:
    """Owner and attribution line. DİRİ-derived data is credited to İBB."""
    low = rel.lower()
    name = low.rsplit("/", 1)[-1]
    diri = source_project == "DM_DIRI" or "/diri/" in low or name.startswith("dm_")
    if diri:
        owner = "İBB"
        extra_tr = extra_en = ""
        if "/dask/" in low:
            owner, extra_tr, extra_en = "İBB (DASK poliçe tabloları)", " Poliçe tabloları DASK kaynaklıdır.", " Policy tables originate from DASK."
        elif name.startswith("tuik_"):
            owner, extra_tr, extra_en = "İBB (TÜİK sayımları)", " Sayımlar TÜİK kaynaklıdır.", " Counts originate from TÜİK."
        return {"owner": owner, "source_type": "ibb",
                "tr": f"Veri: İzmir Büyükşehir Belediyesi (İBB); DİRİ platformu üzerinden aktarıldı.{extra_tr}",
                "en": f"Data: İzmir Metropolitan Municipality (İBB); transferred through the DİRİ platform.{extra_en}"}
    if "/thesis_final/" in low:
        return {"owner": "Tez çalışması · İBB", "source_type": "thesis",
                "tr": "Tez çalışması; girdiler İBB verisinden (DİRİ) türetildi.", "en": "Thesis work; inputs derived from İBB data (DİRİ)."}
    if "izbb_parks" in name:
        return {"owner": "İBB", "source_type": "ibb", "tr": "Veri: İzmir Büyükşehir Belediyesi (İBB) park envanteri; CLIMORFA çalışmasında düzenlendi.",
                "en": "Data: İzmir Metropolitan Municipality (İBB) park inventory; edited in the CLIMORFA study."}
    if "sam3_thermal_friction" in low and (name.startswith("walk_") or name.endswith(".graphml")):
        return {"owner": "OpenStreetMap katkıcıları", "source_type": "osm", "tr": "© OpenStreetMap katkıcıları (ODbL); yaya ağı tez çalışmasında işlendi.",
                "en": "© OpenStreetMap contributors (ODbL); pedestrian network processed in the thesis work."}
    if "turkey_adm0" in name:
        return {"owner": "geoBoundaries", "source_type": "open", "tr": "geoBoundaries (CC BY 4.0) ülke sınırı.", "en": "geoBoundaries (CC BY 4.0) country boundary."}
    if "/paper01/" in low:
        return {"owner": "Tez çalışması (Makale 01)", "source_type": "thesis", "tr": "Tez çalışması (Makale 01); girdiler İBB verisinden türetildi.",
                "en": "Thesis work (Paper 01); inputs derived from İBB data."}
    if any(token in low for token in ("climorfa", "icus2026_planx", "sam3_thermal_friction")):
        return {"owner": "Tez çalışması", "source_type": "thesis", "tr": "Tez çalışması kapsamında türetildi.", "en": "Derived within the thesis work."}
    if "/00_manifests/" in low or "/manifests/" in low or "/logs/" in low or "/qa/" in low:
        return {"owner": "Tez çalışması", "source_type": "thesis", "tr": "Tez çalışması · veri envanteri ve denetim kaydı.", "en": "Thesis work · data inventory and audit record."}
    return {"owner": None, "source_type": "unknown", "tr": "Kaynak kaydı yok (Veri yok).", "en": "No source record (No data)."}


def _humanise(name: str) -> str:
    stem = full_stem(name)
    return re.sub(r"[_\-]+", " ", stem).strip()


# ------------------------------------------------------------------ schema readers
def _parquet_info(path: Path) -> dict[str, Any]:
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(path)
    md = pf.metadata
    geo = None
    raw = (md.metadata or {}).get(b"geo")
    if raw:
        try:
            geo = json.loads(raw)
        except ValueError:
            geo = None
    info: dict[str, Any] = {"count": md.num_rows, "count_exact": True, "geometry_type": None, "crs": None, "geometry_column": None}
    if geo:
        primary = geo.get("primary_column")
        col = (geo.get("columns") or {}).get(primary) or {}
        info["geometry_column"] = primary
        types = col.get("geometry_types") or []
        info["geometry_type"] = " / ".join(types) if types else None
        info["crs"] = crs_label(col["crs"]) if "crs" in col else "OGC:CRS84"
    return info


def _parquet_schema(path: Path) -> dict[str, Any]:
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(path)
    md = pf.metadata
    info = _parquet_info(path)
    rows = md.num_rows
    names = pf.schema_arrow.names
    nulls: dict[str, int | None] = {n: 0 for n in names}
    leaf_to_top = {}
    for i in range(md.num_columns):
        path_in_schema = md.schema.column(i).path
        leaf_to_top[i] = path_in_schema.split(".")[0]
    for rg in range(md.num_row_groups):
        group = md.row_group(rg)
        for i in range(group.num_columns):
            top = leaf_to_top.get(i)
            if top not in nulls or nulls[top] is None:
                continue
            chunk = group.column(i)
            stats = chunk.statistics
            if stats is None or not stats.has_null_count or chunk.path_in_schema != top:
                nulls[top] = None  # nested column or no statistics: sampled below
            else:
                nulls[top] = (nulls[top] or 0) + stats.null_count
    missing = [n for n, v in nulls.items() if v is None]
    sampled_rows = None
    if missing:
        batch = next(pf.iter_batches(batch_size=min(SAMPLE_ROWS, max(rows, 1)), columns=missing), None)
        if batch is not None:
            sampled_rows = batch.num_rows
            for name in missing:
                nulls[name] = batch.column(name).null_count
    geom_type = info["geometry_type"]
    if info["geometry_column"] and not geom_type:
        try:
            import shapely

            batch = next(pf.iter_batches(batch_size=2000, columns=[info["geometry_column"]]), None)
            if batch is not None:
                values = [v for v in batch.column(0).to_pylist() if v is not None]
                geom_type = " / ".join(sorted({g.geom_type for g in shapely.from_wkb(values)})) or None
        except Exception:  # noqa: BLE001 - geometry type stays "Veri yok"
            geom_type = None
    fields = []
    for field in pf.schema_arrow:
        n_null = nulls.get(field.name)
        denom = sampled_rows if (field.name in missing and sampled_rows) else rows
        is_geom = field.name == info["geometry_column"]
        fields.append({
            "name": field.name, "type": "geometry (WKB)" if is_geom else str(field.type),
            "nulls": n_null, "null_share": (n_null / denom) if (n_null is not None and denom) else None,
            "sampled": field.name in missing,
        })
    note_tr = note_en = None
    if missing:
        note_tr = f"{len(missing)} alanda sütun istatistiği yok; boş payları ilk {sampled_rows:,} kayıttan örneklendi.".replace(",", ".")
        note_en = f"{len(missing)} fields lack column statistics; null shares sampled from the first {sampled_rows:,} records."
    return {"format": "parquet", "count": rows, "count_exact": True, "rows_sampled": sampled_rows, "sampled": bool(missing),
            "geometry_type": geom_type, "geometry_column": info["geometry_column"], "crs": info["crs"], "fields": fields,
            "note_tr": note_tr or "Boş sayıları parquet sütun istatistiklerinden; tam dosya.",
            "note_en": note_en or "Null counts from parquet column statistics; whole file."}


def _gdal_info(path: Path) -> dict[str, Any]:
    import pyogrio

    layers = [str(row[0]) for row in pyogrio.list_layers(path)]
    info = pyogrio.read_info(path, layer=layers[0] if len(layers) else None)
    features = info.get("features")
    count = int(features) if features is not None and int(features) >= 0 else None
    fields = info.get("fields")
    dtypes = info.get("dtypes")
    return {"count": count, "count_exact": count is not None, "geometry_type": info.get("geometry_type"), "crs": crs_label(info.get("crs")),
            "layers": layers, "fields": [str(f) for f in (fields if fields is not None else [])],
            "dtypes": [str(d) for d in (dtypes if dtypes is not None else [])]}


def _gdal_schema(path: Path) -> dict[str, Any]:
    import pyogrio

    info = _gdal_info(path)
    layer = info["layers"][0] if info["layers"] else None
    frame = pyogrio.read_dataframe(path, layer=layer, max_features=VECTOR_SAMPLE, read_geometry=False)
    n = len(frame)
    total = info["count"]
    sampled = total is None or n < total
    fields = []
    for name, dtype in zip(info["fields"], info["dtypes"]):
        if name in frame.columns:
            k = int(frame[name].isna().sum())
            fields.append({"name": name, "type": dtype, "nulls": k, "null_share": (k / n) if n else None, "sampled": sampled})
        else:
            fields.append({"name": name, "type": dtype, "nulls": None, "null_share": None, "sampled": sampled})
    if info["geometry_type"]:
        fields.append({"name": "geometry", "type": f"geometry ({info['geometry_type']})", "nulls": None, "null_share": None, "sampled": sampled})
    return {"format": file_format(path.name), "count": total, "count_exact": total is not None, "rows_sampled": n if sampled else None, "sampled": sampled,
            "geometry_type": info["geometry_type"], "crs": info["crs"], "layers": info["layers"], "fields": fields,
            "note_tr": (f"Boş payları ilk {n:,} kayıttan örneklendi.".replace(",", ".") if sampled else "Boş payları tam dosyadan."),
            "note_en": (f"Null shares sampled from the first {n:,} records." if sampled else "Null shares from the whole file.")}


def _geojson_sample(path: Path) -> dict[str, Any]:
    """Parse features from the first TEXT_SAMPLE_BYTES of a (possibly gzipped) GeoJSON without reading the whole file."""
    opener = gzip.open if path.name.lower().endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as stream:
        text = stream.read(TEXT_SAMPLE_BYTES)
    head = text[:4000]
    crs = None
    match = re.search(r'"crs"\s*:\s*\{.*?"name"\s*:\s*"([^"]+)"', head, flags=re.S)
    if match:
        crs = crs_label(match.group(1)) or match.group(1)
    start = text.find('"features"')
    features: list[dict[str, Any]] = []
    if start >= 0:
        pos = text.find("[", start) + 1
        decoder = json.JSONDecoder()
        while len(features) < VECTOR_SAMPLE:
            while pos < len(text) and text[pos] in " \r\n\t,":
                pos += 1
            if pos >= len(text) or text[pos] != "{":
                break
            try:
                feature, pos = decoder.raw_decode(text, pos)
            except ValueError:
                break
            features.append(feature)
    names: list[str] = []
    types: dict[str, set[str]] = {}
    nulls: dict[str, int] = {}
    geom_types: set[str] = set()
    first_xy = None
    for feature in features:
        props = feature.get("properties") or {}
        for key in props:
            if key not in types:
                names.append(key)
                types[key] = set()
                nulls[key] = 0
        for key in names:
            value = props.get(key)
            if value is None:
                nulls[key] += 1
            else:
                types[key].add(type(value).__name__)
        geom = feature.get("geometry") or {}
        if geom.get("type"):
            geom_types.add(geom["type"])
            if first_xy is None:
                coords = geom.get("coordinates")
                while isinstance(coords, list) and coords and isinstance(coords[0], list):
                    coords = coords[0]
                if isinstance(coords, list) and len(coords) >= 2:
                    first_xy = coords[:2]
    if crs is None and first_xy is not None:
        crs = ANALYTIC_CRS if abs(first_xy[0]) > 180 or abs(first_xy[1]) > 90 else DISPLAY_CRS
    n = len(features)
    py_to = {"str": "string", "int": "int64", "float": "float64", "bool": "bool", "dict": "object", "list": "list"}
    fields = [{"name": k, "type": " | ".join(sorted(py_to.get(t, t) for t in types[k])) or "null", "nulls": nulls[k],
               "null_share": (nulls[k] / n) if n else None, "sampled": True} for k in names]
    if geom_types:
        fields.append({"name": "geometry", "type": f"geometry ({' / '.join(sorted(geom_types))})", "nulls": None, "null_share": None, "sampled": True})
    mb = TEXT_SAMPLE_BYTES >> 20
    return {"format": file_format(path.name), "count": None, "count_exact": False, "rows_sampled": n, "sampled": True,
            "geometry_type": " / ".join(sorted(geom_types)) or None, "crs": crs, "fields": fields,
            "note_tr": f"Büyük dosya: alanlar ve boş payları dosyanın ilk {mb} MB'ındaki {n:,} kayıttan örneklendi; toplam kayıt sayısı okunmadı.".replace(",", "."),
            "note_en": f"Large file: fields and null shares sampled from {n:,} records in the first {mb} MB; the total count was not read."}


def _csv_schema(path: Path) -> dict[str, Any]:
    import pandas as pd

    frame = None
    for encoding in ("utf-8-sig", "cp1254", "latin-1"):
        try:
            frame = pd.read_csv(path, nrows=SAMPLE_ROWS, encoding=encoding, low_memory=False)
            break
        except UnicodeDecodeError:
            continue
        except Exception:  # noqa: BLE001 - malformed CSV: schema stays empty
            frame = None
            break
    total = _csv_rows(path)
    if frame is None:
        return {"format": "csv", "count": total, "count_exact": total is not None, "fields": [], "sampled": False,
                "note_tr": "CSV okunamadı.", "note_en": "The CSV could not be read."}
    n = len(frame)
    # a big CSV has no row count (total None): its null shares come from the first rows only, so it is sampled
    sampled = total is None or n < total
    fields = [{"name": str(c), "type": str(frame[c].dtype), "nulls": int(frame[c].isna().sum()),
               "null_share": (float(frame[c].isna().sum()) / n) if n else None, "sampled": sampled} for c in frame.columns]
    return {"format": "csv", "count": total, "count_exact": total is not None, "rows_sampled": n if sampled else None, "sampled": sampled,
            "geometry_type": None, "crs": None, "fields": fields,
            "note_tr": (f"Boş payları ilk {n:,} satırdan örneklendi.".replace(",", ".") if sampled else "Boş payları tam dosyadan."),
            "note_en": (f"Null shares sampled from the first {n:,} rows." if sampled else "Null shares from the whole file.")}


def _csv_rows(path: Path) -> int | None:
    try:
        if path.stat().st_size > 200 << 20:
            return None
        with open(path, "rb") as stream:
            lines = sum(chunk.count(b"\n") for chunk in iter(lambda: stream.read(1 << 20), b""))
        with open(path, "rb") as stream:
            stream.seek(max(0, path.stat().st_size - 1))
            last = stream.read(1)
        return max(0, lines - 1 + (0 if last == b"\n" else 1))
    except OSError:
        return None


def _excel_schema(path: Path) -> dict[str, Any]:
    import pandas as pd

    sheets: list[str] = []
    total = None
    try:
        import openpyxl

        if path.suffix.lower() == ".xlsx":
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            sheets = list(wb.sheetnames)
            ws = wb[sheets[0]]
            total = max(0, (ws.max_row or 1) - 1)
            wb.close()
    except Exception:  # noqa: BLE001
        sheets = []
    frame = pd.read_excel(path, nrows=2000, sheet_name=0)
    n = len(frame)
    sampled = total is None or n < total
    fields = [{"name": str(c), "type": str(frame[c].dtype), "nulls": int(frame[c].isna().sum()),
               "null_share": (float(frame[c].isna().sum()) / n) if n else None, "sampled": sampled} for c in frame.columns]
    return {"format": file_format(path.name), "count": total, "count_exact": total is not None, "rows_sampled": n if sampled else None, "sampled": sampled,
            "geometry_type": None, "crs": None, "fields": fields, "layers": sheets,
            "note_tr": ("İlk sayfa; boş payları ilk 2.000 satırdan." if sampled else "İlk sayfa; tam tablo."),
            "note_en": ("First sheet; null shares from the first 2,000 rows." if sampled else "First sheet; whole table.")}


def _json_schema(path: Path) -> dict[str, Any]:
    if path.stat().st_size > 20 << 20:
        return {"format": "json", "fields": [], "count": None, "note_tr": "Büyük JSON; yapı okunmadı.", "note_en": "Large JSON; structure not read."}
    data = json.loads(path.read_text(encoding="utf-8-sig", errors="replace"))
    fields = []
    if isinstance(data, dict):
        for key, value in list(data.items())[:200]:
            size = len(value) if isinstance(value, (list, dict)) else None
            fields.append({"name": str(key), "type": type(value).__name__ + (f"[{size}]" if size is not None else ""), "nulls": 1 if value is None else 0,
                           "null_share": None, "sampled": False})
    count = len(data) if isinstance(data, (list, dict)) else None
    return {"format": "json", "fields": fields, "count": count, "count_exact": True, "sampled": False, "geometry_type": None, "crs": None,
            "note_tr": "JSON belgesi: üst düzey anahtarlar.", "note_en": "JSON document: top-level keys."}


def read_schema(path: Path) -> dict[str, Any]:
    fmt = file_format(path.name)
    if fmt == "parquet":
        return _parquet_schema(path)
    if fmt in ("geojson", "geojson.gz") and (fmt == "geojson.gz" or path.stat().st_size > GDAL_FULL_LIMIT):
        return _geojson_sample(path)
    if fmt in ("geojson", "gpkg", "shp", "kml"):
        return _gdal_schema(path)
    if fmt == "csv":
        return _csv_schema(path)
    if fmt in ("xlsx", "xls"):
        return _excel_schema(path)
    if fmt == "json":
        return _json_schema(path)
    return {"format": fmt, "fields": [], "count": None, "sampled": False,
            "note_tr": "Bu biçim için alan şeması çıkarılmaz.", "note_en": "No field schema is extracted for this format."}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ------------------------------------------------------------------ catalogue
class DataCatalog:
    """mtime-keyed scan of the platform's datasets plus request-time OGC, run and tool entries."""

    def __init__(self, thesis_root: Path, platform_root: Path, spatial: Any = None, final_runs: Any = None,
                 ogc_provider: Callable[[], Any] | None = None, routes_provider: Callable[[], set[str]] | None = None):
        self.root = Path(thesis_root).resolve()
        self.platform = Path(platform_root).resolve()
        self.data_root = self.root / "03_data_repository"
        self.paper01 = self.platform / "data" / "paper01"
        self.spatial = spatial
        self.final_runs = final_runs
        self.ogc_provider = ogc_provider or (lambda: None)
        self.routes_provider = routes_provider or (lambda: set())
        self._lock = threading.RLock()
        self._sig: tuple[float, tuple] | None = None
        self._files: tuple[tuple, dict[str, dict[str, Any]]] | None = None
        self._code: tuple[tuple, dict[str, tuple[str, set[str], str]]] | None = None
        self._runs: tuple[Any, list[dict[str, Any]]] | None = None
        self._schemas: OrderedDict[tuple, dict[str, Any]] = OrderedDict()  # LRU, CACHE_MAX_ENTRIES
        self._hashes: OrderedDict[tuple, str] = OrderedDict()              # LRU, CACHE_MAX_ENTRIES
        self.last_scan_s: float | None = None

    # -------------------------------------------------------------- paths
    def rel(self, path: Path) -> str | None:
        try:
            return Path(path).resolve().relative_to(self.root).as_posix()
        except ValueError:
            return None

    def _catalogued_files(self) -> list[Path]:
        out: list[Path] = []
        for base in (self.data_root, self.paper01):
            if not base.is_dir():
                continue
            for path in base.rglob("*"):
                if not path.is_file() or path.name.startswith((".", "~$")):
                    continue
                if path.suffix.lower() in SKIP_SUFFIXES or "__pycache__" in path.parts:
                    continue
                out.append(path)
        return sorted(out)

    def signature(self) -> tuple:
        now = time.monotonic()
        with self._lock:
            if self._sig and now - self._sig[0] < SIGNATURE_TTL_S:
                return self._sig[1]
        entries = []
        for path in self._catalogued_files():
            try:
                st = path.stat()
            except OSError:
                continue
            entries.append((path.as_posix(), st.st_mtime_ns, st.st_size))
        sig = tuple(entries)
        with self._lock:
            self._sig = (now, sig)
        return sig

    # -------------------------------------------------------------- manifests
    def _manifest_index(self) -> dict[str, dict[str, Any]]:
        """repo-relative path → {sha256, bytes, role, source_project, rows, produced_by, used_by, manifest}."""
        index: dict[str, dict[str, Any]] = {}
        mdir = self.data_root / "00_manifests"
        for path in sorted(mdir.glob("copied_data_manifest*.csv")) if mdir.is_dir() else []:
            try:
                text = path.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            for row in csv.DictReader(io.StringIO(text)):
                target = (row.get("target_path") or "").replace("\\", "/").strip()
                if not target:
                    continue
                index[target] = {"sha256": (row.get("sha256") or "").lower() or None, "bytes": _int(row.get("file_size_bytes")),
                                 "role": fix_mojibake(row.get("thesis_role") or ""), "source_project": row.get("source_project"),
                                 "manifest": self.rel(path), "copied_utc": row.get("copy_time_utc")}
        tf = self.data_root / "manifests" / "thesis_final_inputs.json"
        if tf.is_file():
            try:
                data = json.loads(tf.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
            for table in data.get("tables") or []:
                p = str(table.get("path") or "")
                index[p] = {**index.get(p, {}), "sha256": table.get("sha256"), "bytes": table.get("bytes"), "role": table.get("role"),
                            "rows": table.get("rows"), "produced_by": table.get("produced_by"), "manifest": self.rel(tf), "table": table.get("table")}
            for src in data.get("upstream_sources") or []:
                p = str(src.get("path") or "")
                entry = index.setdefault(p, {})
                entry.setdefault("sha256", src.get("sha256"))
                entry.setdefault("bytes", src.get("bytes"))
                entry["used_by"] = list(src.get("used_by") or [])
                entry.setdefault("manifest", self.rel(tf))
            for step, log in (data.get("run_logs") or {}).items():
                p = str((log or {}).get("path") or "")
                if p:
                    index.setdefault(p, {}).update({"role": f"thesis_final {step} denetim kaydı", "manifest": self.rel(tf)})
        p01 = self.paper01 / "manifest.json"
        if p01.is_file():
            try:
                data = json.loads(p01.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
            for row in data.get("files") or []:
                target = str(row.get("target_path") or "")
                index[target] = {"sha256": row.get("sha256"), "bytes": row.get("bytes"), "role_tr": row.get("role_tr"),
                                 "source_path": row.get("source_path"), "manifest": self.rel(p01), "source_project": row.get("source_project")}
        return index

    # -------------------------------------------------------------- code scan (which tools read a file)
    def _code_index(self) -> dict[str, tuple[str, set[str], str]]:
        files = sorted((self.platform / "engine").glob("*.py")) + sorted((self.platform / "api" / "extensions").glob("*.py"))
        files = [f for f in files if f.name not in ("ext_catalog.py", "catalog.py", "__init__.py") and not f.name.startswith("zz_")]
        sig = tuple((f.name, f.stat().st_mtime_ns) for f in files)
        with self._lock:
            if self._code and self._code[0] == sig:
                return self._code[1]
        index: dict[str, tuple[str, set[str], str]] = {}
        for f in files:
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if f.parent.name == "engine":
                tool = f.stem[4:] if f.stem.startswith("ext_") else f"core·{f.stem}"
                module = f"engine/{f.name}"
            else:
                tool = f.stem
                module = f"api/extensions/{f.name}"
            index[module] = (tool, set(_TOKEN.findall(text)), text)
        with self._lock:
            self._code = (sig, index)
        return index

    def readers(self, tokens: list[str]) -> list[dict[str, str]]:
        tokens = [t for t in tokens if t and len(t) >= 5 and t.lower() not in _GENERIC_STEMS]
        if not tokens:
            return []
        out: dict[str, dict[str, Any]] = {}
        for module, (tool, words, text) in self._code_index().items():
            hit = any((t in words) if _TOKEN.fullmatch(t) else (t in text) for t in tokens)
            if hit:
                entry = out.setdefault(tool, {"tool": tool, "modules": []})
                entry["modules"].append(module)
        return sorted(out.values(), key=lambda r: (r["tool"].startswith("core·"), r["tool"]))

    def tool_inputs(self, tool: str) -> list[str]:
        """Item ids of files that a tool's modules mention (reverse of ``readers``)."""
        items = self._file_items()
        out = []
        for item_id, item in items.items():
            if any(r["tool"] == tool for r in item.get("readers") or []):
                out.append(item_id)
        return out

    # -------------------------------------------------------------- file items
    def _layer_index(self) -> dict[str, dict[str, Any]]:
        """data-repository relative path → layer spec (+id) from SpatialData."""
        if self.spatial is None:
            return {}
        try:
            specs = self.spatial._vector_specs()
        except Exception:  # noqa: BLE001
            return {}
        out = {}
        for layer_id, spec in specs.items():
            out[str(spec.get("path"))] = {"id": layer_id, **spec}
        return out

    def _mapux_layers(self) -> set[str]:
        try:
            from api.extensions.mapux import CATALOG_LAYERS

            return set(CATALOG_LAYERS)
        except Exception:  # noqa: BLE001
            return set()

    def _file_items(self) -> dict[str, dict[str, Any]]:
        sig = self.signature()
        with self._lock:
            if self._files and self._files[0] == sig:
                return self._files[1]
        t0 = time.perf_counter()
        manifest = self._manifest_index()
        layers = self._layer_index()
        mapux_layers = self._mapux_layers()
        feature_counts = dict(getattr(self.spatial, "_FEATURE_COUNTS", {}) or {})
        items: dict[str, dict[str, Any]] = {}
        for path in self._catalogued_files():
            rel = self.rel(path)
            if rel is None:
                continue
            try:
                st = path.stat()
            except OSError:
                continue
            fmt = file_format(path.name)
            in_tf = "/thesis_final/" in rel and path.name.startswith("tf_")
            group = "thesis_final" if "/thesis_final/" in rel else "paper01" if rel.startswith("platform/data/paper01/") else "data_repository"
            stem = full_stem(path.name)
            item_id = f"tf.{stem}" if in_tf else (f"p01.{slug(stem)}" if group == "paper01" else f"dr.{slug(rel.split('03_data_repository/', 1)[-1])}")
            meta = manifest.get(rel, {})
            data_rel = rel.split("03_data_repository/", 1)[-1] if rel.startswith("03_data_repository/") else None
            layer = layers.get(data_rel) if data_rel else None
            # cheap metadata
            info: dict[str, Any] = {"count": None, "count_exact": False, "geometry_type": None, "crs": None}
            try:
                if fmt == "parquet":
                    info.update(_parquet_info(path))
                elif fmt in ("gpkg", "shp", "kml") or (fmt == "geojson" and st.st_size <= (6 << 20)):
                    gi = _gdal_info(path)
                    info.update({k: gi[k] for k in ("count", "count_exact", "geometry_type", "crs")})
                    if fmt == "gpkg":
                        info["layers"] = gi["layers"]
                elif fmt == "csv" and st.st_size <= (50 << 20):
                    info.update({"count": _csv_rows(path), "count_exact": True})
            except Exception as exc:  # noqa: BLE001 - unreadable file stays listed with "Veri yok"
                info["read_error"] = str(exc)[:200]
            if info.get("count") is None and meta.get("rows") is not None:
                info.update({"count": meta["rows"], "count_exact": True})
            if info.get("count") is None and layer and layer["id"] in feature_counts:
                info.update({"count": feature_counts[layer["id"]], "count_exact": True})
            is_spatial = fmt in VECTOR_SUFFIXES_ALL or bool(info.get("geometry_type")) or (fmt == "parquet" and info.get("geometry_column"))
            if fmt in VECTOR_SUFFIXES_ALL:
                kind = "vector"
            elif fmt == "parquet":
                kind = "vector" if info.get("geometry_column") else "table"
            elif fmt in ("csv", "xlsx", "xls"):
                kind = "table"
            else:
                kind = "other"
            if not info.get("geometry_type") and layer and kind == "vector":
                info["geometry_type_hint"] = {"polygon": "Polygon", "line": "LineString", "point": "Point"}.get(str(layer.get("kind")), None)
            att = attribution(rel, meta.get("source_project"))
            if in_tf:
                title_tr, title_en = TF_TITLES.get(stem, (stem, stem))
            elif layer and not layer.get("discovered"):
                title_tr, title_en = str(layer.get("title")), EN_LAYER_TITLES.get(layer["id"], str(layer.get("title")))
            elif meta.get("role_tr"):
                title_tr, title_en = f"{meta['role_tr']}", _humanise(path.name)
            else:
                title_tr = title_en = _humanise(path.name)
            role = meta.get("role") or meta.get("role_tr")
            layer_id = layer["id"] if (layer and kind == "vector") else None
            mapux_id = (f"layer:{layer_id}" if layer_id in mapux_layers else None) or MAPUX_FOR_FILE.get(rel)
            ogc_id = OGC_FOR_FILE.get(rel)
            tokens = [stem]
            if layer_id:
                tokens.append(layer_id)
            if meta.get("table"):
                tokens.append(str(meta["table"]))
            item = {
                "id": item_id, "kind": kind, "group": group, "format": fmt, "title_tr": title_tr, "title_en": title_en,
                "role": role, "path": rel, "bytes": st.st_size, "modified": iso(st.st_mtime),
                "sha256": (meta.get("sha256") or None), "sha256_source": meta.get("manifest") if meta.get("sha256") else None,
                "manifest_bytes": meta.get("bytes"), "source_path": meta.get("source_path") if meta.get("source_path") and not _ABS_PATH.search(str(meta.get("source_path"))) else None,
                "count": info.get("count"), "count_exact": bool(info.get("count_exact")), "geometry_type": info.get("geometry_type") or info.get("geometry_type_hint"),
                "crs": info.get("crs") if is_spatial else None, "display_crs": DISPLAY_CRS if layer_id else None,
                "layers": info.get("layers"), "read_error": info.get("read_error"),
                "owner": att["owner"], "source_type": att["source_type"], "attribution_tr": att["tr"], "attribution_en": att["en"],
                "layer_id": layer_id, "layer_group": layer.get("group") if layer else None, "ogc_id": ogc_id, "mapux_id": mapux_id,
                "produced_by": meta.get("produced_by"), "used_by": meta.get("used_by"),
                "readers": self.readers(tokens),
            }
            items[item_id] = item
        with self._lock:
            self._files = (sig, items)
            self.last_scan_s = round(time.perf_counter() - t0, 3)
        return items

    # -------------------------------------------------------------- runs
    def _run_items(self) -> list[dict[str, Any]]:
        store = self.final_runs
        if store is None:
            return []
        try:
            mpath = store.manifest_path
            key = (mpath.stat().st_mtime_ns, mpath.stat().st_size) if mpath.is_file() else None
        except OSError:
            key = None
        with self._lock:
            if self._runs and self._runs[0] == key:
                return self._runs[1]
        try:
            manifest = store.manifest()
        except Exception:  # noqa: BLE001
            manifest = {"runs": {}}
        summaries = {}
        try:
            summaries = {row["run_id"]: row for row in store.summaries()}
        except Exception:  # noqa: BLE001
            summaries = {}
        items = []
        for run_id, entry in (manifest.get("runs") or {}).items():
            files = entry.get("files") or []
            family = run_family(run_id)
            summary = summaries.get(run_id) or {}
            readiness = summary.get("readiness") or {}
            run_dir = store.published_dir / Path(str(entry.get("contract_path") or "")).parent
            rel = self.rel(run_dir)
            contract = store.published_dir / str(entry.get("contract_path") or "")
            try:
                mtime = contract.stat().st_mtime
            except OSError:
                mtime = None
            ready = bool(readiness.get("research_result_ready")) and not summary.get("superseded") and not summary.get("load_error")
            items.append({
                "id": f"run.{run_id}", "kind": "run", "group": "runs", "format": "paretiz_core",
                "title_tr": f"Yayımlanmış koşu · {family['tr']} · {run_id[:16]}", "title_en": f"Published run · {family['en']} · {run_id[:16]}",
                "role": summary.get("title") or family["en"], "path": rel or f"final_runs/{run_dir.name}",
                "bytes": sum(int(f.get("bytes") or 0) for f in files), "modified": entry.get("published_at") or iso(mtime),
                "sha256": entry.get("contract_sha256"), "sha256_source": "published/manifest.json (result_contract)",
                "count": summary.get("solution_count"), "count_exact": summary.get("solution_count") is not None, "count_unit": "solutions",
                "geometry_type": None, "crs": None, "display_crs": None,
                "owner": "Tez çalışması", "source_type": "thesis",
                "attribution_tr": "Tez çalışması; paretiz_core NSGA-II koşusu, girdiler İBB verisinden türetilmiş tf_* tabloları.",
                "attribution_en": "Thesis work; paretiz_core NSGA-II run on tf_* tables derived from İBB data.",
                "run_id": run_id, "run_family": family["key"], "run_mode": family["mode"], "status": entry.get("status"),
                "research_result_ready": bool(readiness.get("research_result_ready")), "superseded": bool(summary.get("superseded")),
                "readiness_label": readiness.get("label"), "files": [{"path": f.get("path"), "bytes": f.get("bytes"), "sha256": f.get("sha256"), "role": f.get("role")} for f in files],
                "objectives": summary.get("objectives"), "seeds": summary.get("seeds"), "method": summary.get("method"),
                "ogc_id": f"final-frequency-{run_id}" if ready else None, "layer_id": None, "mapux_id": None,
                "readers": [{"tool": t, "modules": []} for t in ("decide", "robust", "equity", "evidence", "front3d", "flows", "crowding", "feasible", "phasing", "webgis")],
            })
        with self._lock:
            self._runs = (key, items)
        return items

    # -------------------------------------------------------------- OGC + derived + OSM
    def _ogc_items(self) -> list[dict[str, Any]]:
        catalog = self.ogc_provider()
        if catalog is None:
            return []
        try:
            definitions = catalog.definitions()
        except Exception:  # noqa: BLE001
            return []
        file_for_ogc = {v: k for k, v in OGC_FOR_FILE.items()}
        items = []
        for d in definitions:
            cid = d.id
            if cid.startswith("final-frequency-"):
                kind, tool = "derived", "webgis"
                source_type, owner = "thesis", "Tez çalışması"
                att_tr, att_en = "Tez çalışması; yayımlanmış koşunun seçim sıklığı.", "Thesis work; selection frequency of a published run."
            elif cid in ("parks", "mahalle", "h3") or cid.startswith("candidates-"):
                kind, tool = "vector", "webgis"
                source_type, owner = "thesis", "Tez çalışması (Makale 01)"
                att_tr, att_en = "Tez çalışması (Makale 01); girdiler İBB verisinden türetildi.", "Thesis work (Paper 01); inputs derived from İBB data."
            elif cid == "diri-parks":
                kind, tool = "vector", "webgis"
                source_type, owner = "ibb", "İBB"
                att_tr, att_en = "Veri: İzmir Büyükşehir Belediyesi (İBB); DİRİ platformu üzerinden aktarıldı.", "Data: İzmir Metropolitan Municipality (İBB); transferred through the DİRİ platform."
            else:
                kind = "derived"
                tool = cid.split("_", 1)[0] if "_" in cid else cid
                source_type, owner = "thesis", "Tez çalışması"
                att_tr, att_en = f"Tez çalışması; PARETİZ {tool} aracı çıktısı.", f"Thesis work; output of the PARETİZ {tool} tool."
            count = None
            try:
                if catalog.is_prepared(cid):
                    count = len(catalog.prepared(cid).features)
            except Exception:  # noqa: BLE001
                count = None
            same_file = file_for_ogc.get(cid)
            items.append({
                "id": f"ogc.{cid}", "kind": kind, "group": "ogc", "format": "OGC API – Features",
                "title_tr": d.title, "title_en": d.title_en, "role": d.description_en, "description_tr": d.description,
                "path": None, "bytes": None, "modified": None, "sha256": None, "sha256_source": None,
                "count": count, "count_exact": count is not None, "geometry_type": None,
                "crs": ANALYTIC_CRS, "display_crs": "OGC:CRS84",
                "owner": owner, "source_type": source_type, "attribution_tr": att_tr, "attribution_en": att_en,
                "ogc_id": cid, "layer_id": None, "mapux_id": MAPUX_FOR_OGC.get(cid), "run_id": d.run_id,
                "endpoint": f"/api/v1/ext/ogc/collections/{cid}/items", "producing_tool": tool,
                "same_as_path": same_file, "keywords": list(d.keywords or []),
                "readers": [{"tool": tool, "modules": ["engine/ext_ogc.py"]}],
            })
        return items

    def _derived_items(self) -> list[dict[str, Any]]:
        routes = self.routes_provider()
        run_id = self._default_run()
        items = []
        for spec in DERIVED:
            tool = spec["tool"]
            module = self.platform / "api" / "extensions" / f"{tool}.py"
            available = spec["endpoint"] in routes if routes else module.is_file()
            if not module.is_file():
                continue
            items.append({
                "id": f"der.{tool}", "kind": "derived", "group": "derived", "format": "API",
                "title_tr": spec["tr"], "title_en": spec["en"], "role": None,
                "path": self.rel(self.platform / "engine" / f"ext_{tool}.py") if (self.platform / "engine" / f"ext_{tool}.py").is_file() else self.rel(module),
                "bytes": None, "modified": None, "sha256": None, "sha256_source": None,
                "count": None, "count_exact": False, "geometry_type": spec.get("geometry"),
                "crs": ANALYTIC_CRS if spec.get("geometry") else None, "display_crs": DISPLAY_CRS if spec.get("geometry") else None,
                "owner": "Tez çalışması", "source_type": "thesis",
                "attribution_tr": f"Tez çalışması; PARETİZ «{tool}» aracının keşifsel çıktısı, girdiler yayımlanmış koşular ve İBB kaynaklı tablolardır.",
                "attribution_en": f"Thesis work; exploratory output of the PARETİZ “{tool}” tool, from published runs and İBB-sourced tables.",
                "producing_tool": tool, "endpoint": spec["endpoint"], "method": spec.get("method", "GET"),
                "downloads": [u for u in spec.get("downloads", []) if (not routes or u in routes)]
                + ([f"{u}?run_id={run_id}" + (f"&solution_id={spec['solution']}" if spec.get("solution") else "") for u in spec.get("run_downloads", []) if (not routes or u in routes)] if run_id else []),
                "download_run_id": run_id if spec.get("run_downloads") else None, "download_solution_id": spec.get("solution"),
                "ogc_ids": list(spec.get("ogc") or []), "available": available,
                "layer_id": None, "ogc_id": None, "mapux_id": None,
                "readers": [{"tool": tool, "modules": [f"api/extensions/{tool}.py"]}],
            })
        return items

    def _default_run(self) -> str | None:
        """Assembled everyday run used for download links of tools that need a run_id (same default as the robust tool)."""
        runs = {i["run_id"]: i for i in self._run_items()}
        try:
            from engine.ext_robust import DEFAULT_ASSEMBLED_RUNS

            preferred = DEFAULT_ASSEMBLED_RUNS.get("gundelik")
        except Exception:  # noqa: BLE001
            preferred = None
        if preferred in runs:
            return preferred
        assembled = sorted((rid for rid, i in runs.items() if i.get("run_family") == "assembled" and i.get("run_mode") == "gundelik"), reverse=True)
        return assembled[0] if assembled else None

    def _osm_items(self) -> list[dict[str, Any]]:
        if self.spatial is None:
            return []
        out = []
        for kind, tr, en, geom in (("buildings", "OSM binaları (canlı Overpass)", "OSM buildings (live Overpass)", "Polygon"),
                                   ("roads", "OSM yolları (canlı Overpass)", "OSM roads (live Overpass)", "LineString")):
            out.append({
                "id": f"osm.{kind}", "kind": "vector", "group": "osm", "format": "Overpass JSON → GeoJSON",
                "title_tr": tr, "title_en": en, "role": "on-demand bbox query (≤ 0.08°), disk cache",
                "path": None, "bytes": None, "modified": None, "sha256": None, "sha256_source": None,
                "count": None, "count_exact": False, "geometry_type": geom, "crs": DISPLAY_CRS, "display_crs": DISPLAY_CRS,
                "owner": "OpenStreetMap katkıcıları", "source_type": "osm",
                "attribution_tr": "© OpenStreetMap katkıcıları (ODbL); Overpass API üzerinden canlı sorgu.",
                "attribution_en": "© OpenStreetMap contributors (ODbL); live query through the Overpass API.",
                "endpoint": f"/api/v1/map/osm/{kind}", "osm_kind": kind, "layer_id": None, "ogc_id": None, "mapux_id": None,
                "fields_static": ["osm_id", "osm_type", "osm_version", "osm_timestamp", "source", "(OSM etiketleri / tags)"],
                "readers": [{"tool": "core·spatial", "modules": ["engine/spatial.py"]}],
            })
        return out

    # -------------------------------------------------------------- public API
    def all_items(self) -> list[dict[str, Any]]:
        items = list(self._file_items().values()) + self._run_items() + self._ogc_items() + self._derived_items() + self._osm_items()
        # schema results (count, geometry, crs) learnt on demand feed back into the list
        for item in items:
            item["owner_en"] = OWNER_EN.get(item.get("owner") or "", item.get("owner"))
            path = item.get("path")
            if path and item["group"] in ("thesis_final", "paper01", "data_repository"):
                cached = self._cached_schema(item)
                if cached:
                    if item.get("count") is None and cached.get("count") is not None:
                        item["count"], item["count_exact"] = cached["count"], bool(cached.get("count_exact"))
                    if not item.get("geometry_type") and cached.get("geometry_type"):
                        item["geometry_type"] = cached["geometry_type"]
                    if not item.get("crs") and cached.get("crs") and item["kind"] == "vector":
                        item["crs"] = cached["crs"]
        return items

    def counts(self, items: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        items = items if items is not None else self.all_items()
        by_kind = {k: 0 for k in KINDS}
        by_group = {g: 0 for g in GROUPS}
        for item in items:
            by_kind[item["kind"]] = by_kind.get(item["kind"], 0) + 1
            by_group[item["group"]] = by_group.get(item["group"], 0) + 1
        runs = [i for i in items if i["kind"] == "run"]
        families: dict[str, int] = {}
        for run in runs:
            families[run.get("run_family") or "other"] = families.get(run.get("run_family") or "other", 0) + 1
        return {"total": len(items), "by_kind": by_kind, "by_group": by_group, "run_families": families,
                "map_layers": sum(1 for i in items if i.get("layer_id") or i.get("ogc_id") or i.get("osm_kind")),
                "with_sha256": sum(1 for i in items if i.get("sha256"))}

    def query(self, q: str | None = None, kind: str | None = None, group: str | None = None, sort: str = "title", desc: bool = False) -> list[dict[str, Any]]:
        items = self.all_items()
        kinds = {k for k in (kind or "").split(",") if k}
        groups = {g for g in (group or "").split(",") if g}
        if kinds:
            items = [i for i in items if i["kind"] in kinds]
        if groups:
            items = [i for i in items if i["group"] in groups]
        terms = search_terms(q)  # 422 over 200 characters / 20 terms
        if terms:
            def hay(i: dict[str, Any]) -> str:
                return fold(" ".join(str(i.get(k) or "") for k in ("id", "title_tr", "title_en", "path", "owner", "role", "format", "geometry_type", "layer_id", "ogc_id", "producing_tool", "endpoint"))
                            + " " + " ".join(r["tool"] for r in i.get("readers") or []))
            kept = []
            for i in items:
                text = hay(i)  # built once per item, not once per term
                if all(t in text for t in terms):
                    kept.append(i)
            items = kept
        keyf: dict[str, Callable[[dict[str, Any]], Any]] = {
            "title": lambda i: fold(i.get("title_tr")), "kind": lambda i: (KINDS.index(i["kind"]), fold(i.get("title_tr"))),
            "count": lambda i: (i.get("count") is None, i.get("count") or 0), "bytes": lambda i: (i.get("bytes") is None, i.get("bytes") or 0),
            "modified": lambda i: i.get("modified") or "", "group": lambda i: (GROUPS.index(i["group"]), fold(i.get("title_tr"))),
        }
        key = keyf.get(sort, keyf["title"])
        if sort in ("count", "bytes"):
            present = [i for i in items if i.get(sort) is not None]
            missing = [i for i in items if i.get(sort) is None]
            present.sort(key=lambda i: i.get(sort), reverse=desc)
            return present + missing  # missing values always last
        return sorted(items, key=key, reverse=desc)

    def get(self, item_id: str) -> dict[str, Any]:
        for item in self.all_items():
            if item["id"] == item_id:
                return item
        raise CatalogItemNotFound(item_id)

    def detail(self, item_id: str) -> dict[str, Any]:
        item = dict(self.get(item_id))
        item["actions"] = self.actions(item)
        item["lineage"] = self.lineage(item)
        if item.get("sha256") and item.get("path") and item["group"] in ("thesis_final", "paper01", "data_repository"):
            item["sha256_check"] = self._verify(item)
        return item

    def _verify(self, item: dict[str, Any]) -> dict[str, Any]:
        path = self.root / item["path"]
        try:
            st = path.stat()
        except OSError:
            return {"status": "missing"}
        if st.st_size > HASH_VERIFY_LIMIT:
            return {"status": "not_checked", "reason": "size"}
        key = (item["path"], st.st_mtime_ns, st.st_size)
        with self._lock:
            digest = _lru_get(self._hashes, key)
        if digest is None:
            digest = sha256_file(path)
            with self._lock:
                _lru_put(self._hashes, key, digest)
        return {"status": "match" if digest.lower() == str(item["sha256"]).lower() else "mismatch", "current": digest}

    def actions(self, item: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {"map": None, "table": None, "downloads": []}
        big = (item.get("count") or 0) > 20000 or (item.get("count") is None and (item.get("bytes") or 0) > (30 << 20))
        if item.get("layer_id"):
            out["map"] = {"type": "layer", "endpoint": f"/api/v1/map/layer/{item['layer_id']}", "bbox": True, "viewport_only": big}
            out["downloads"].append({"label": "GeoJSON (≤ 10.000)", "href": f"/api/v1/map/layer/{item['layer_id']}/download", "viewport": big})
        elif item.get("ogc_id") and item["kind"] in ("vector", "derived", "run"):
            out["map"] = {"type": "ogc", "endpoint": f"/api/v1/ext/ogc/collections/{item['ogc_id']}/items", "bbox": True, "viewport_only": False}
        elif item.get("osm_kind"):
            out["map"] = {"type": "osm", "endpoint": item["endpoint"], "bbox": True, "viewport_only": True, "max_span_deg": 0.08}
        elif item["kind"] == "derived" and item.get("ogc_ids"):
            out["map"] = {"type": "ogc", "endpoint": f"/api/v1/ext/ogc/collections/{item['ogc_ids'][0]}/items", "bbox": True, "viewport_only": False}
        ogc_ids = [item["ogc_id"]] if item.get("ogc_id") else list(item.get("ogc_ids") or [])
        for cid in ogc_ids:
            for ext_ in ("gpkg", "geojson", "csv"):
                out["downloads"].append({"label": f"OGC {cid} · {ext_.upper()}", "href": f"/api/v1/ext/ogc/export/{cid}.{ext_}"})
        for href in item.get("downloads") or []:
            out["downloads"].append({"label": href.rsplit("/", 1)[-1].split("?", 1)[0], "href": href, "run_id": item.get("download_run_id") if "run_id=" in href else None,
                                     "solution_id": item.get("download_solution_id") if "solution_id=" in href else None})
        if item.get("mapux_id"):
            out["table"] = {"type": "mapux", "dataset": item["mapux_id"]}
        if item["kind"] == "derived" and item.get("tool_open", True) and item.get("producing_tool"):
            out["open_tool"] = item["producing_tool"]
        return out

    def lineage(self, item: dict[str, Any]) -> list[dict[str, Any]]:
        files = self._file_items()
        by_path = {i["path"]: i for i in files.values()}
        chips: list[dict[str, Any]] = []

        def add(target_id: str, rel: str, label: str | None = None, label_en: str | None = None) -> None:
            if target_id == item["id"] or any(c["id"] == target_id and c["rel"] == rel for c in chips):
                return
            chips.append({"id": target_id, "rel": rel, "label": label or target_id, "label_en": label_en or label or target_id})

        if item["group"] == "thesis_final" and item.get("produced_by"):
            step = item["produced_by"]
            for other in files.values():
                if any(str(u).split(":")[0] == step for u in other.get("used_by") or []):
                    add(other["id"], "upstream", other["title_tr"], other["title_en"])
        if item.get("used_by"):
            steps = {str(u).split(":")[0] for u in item["used_by"]}
            for other in files.values():
                if other["group"] == "thesis_final" and other.get("produced_by") in steps:
                    add(other["id"], "downstream", other["title_tr"], other["title_en"])
        if item.get("source_path") and item["source_path"] in by_path:
            src = by_path[item["source_path"]]
            add(src["id"], "upstream", src["title_tr"], src["title_en"])
        if item["group"] == "data_repository":
            for other in files.values():
                if other["group"] == "paper01" and other.get("source_path") == item["path"]:
                    add(other["id"], "copy", other["title_tr"], other["title_en"])
        if item.get("ogc_id") and item["group"] != "ogc":
            add(f"ogc.{item['ogc_id']}", "ogc", item["ogc_id"])
        if item["group"] == "ogc" and item.get("same_as_path") and item["same_as_path"] in by_path:
            src = by_path[item["same_as_path"]]
            add(src["id"], "upstream", src["title_tr"], src["title_en"])
        if item["group"] == "ogc" and item.get("run_id"):
            add(f"run.{item['run_id']}", "upstream", item["run_id"][:16])
        if item["kind"] == "run" and item.get("ogc_id"):
            add(f"ogc.{item['ogc_id']}", "ogc", "OGC")
        if item["group"] == "ogc" and item["kind"] == "derived" and not str(item.get("ogc_id", "")).startswith("final-frequency-"):
            tool = item.get("producing_tool")
            if tool and any(d["tool"] == tool for d in DERIVED):
                add(f"der.{tool}", "producer", tool)
        if item["group"] == "derived":
            for fid in self.tool_inputs(item["producing_tool"]):
                add(fid, "upstream", files[fid]["title_tr"], files[fid]["title_en"])
            if self._tool_reads_runs(item["producing_tool"]):
                try:
                    from engine.ext_robust import DEFAULT_ASSEMBLED_RUNS
                except Exception:  # noqa: BLE001
                    DEFAULT_ASSEMBLED_RUNS = {}
                known = {i["run_id"] for i in self._run_items()}
                for rid in DEFAULT_ASSEMBLED_RUNS.values():
                    if rid in known:
                        add(f"run.{rid}", "upstream", rid[:16] + " · " + run_family(rid)["tr"], rid[:16] + " · " + run_family(rid)["en"])
            for cid in item.get("ogc_ids") or []:
                add(f"ogc.{cid}", "ogc", cid)
        return chips

    def _tool_reads_runs(self, tool: str) -> bool:
        for module, (name, words, _text) in self._code_index().items():
            if name == tool and ("final_runs" in words or "run_id" in words):
                return True
        return False

    # -------------------------------------------------------------- schema
    def _schema_key(self, item: dict[str, Any]) -> tuple | None:
        if not item.get("path") or item["group"] not in ("thesis_final", "paper01", "data_repository"):
            return None
        path = self.root / item["path"]
        try:
            st = path.stat()
        except OSError:
            return None
        return (item["path"], st.st_mtime_ns, st.st_size)

    def _cached_schema(self, item: dict[str, Any]) -> dict[str, Any] | None:
        key = self._schema_key(item)
        if key is None:
            return None
        with self._lock:
            return _lru_get(self._schemas, key)

    def schema(self, item_id: str) -> dict[str, Any]:
        item = self.get(item_id)
        base = {"id": item_id, "kind": item["kind"], "title_tr": item["title_tr"], "title_en": item["title_en"]}
        key = self._schema_key(item)
        if key is not None:
            with self._lock:
                cached = _lru_get(self._schemas, key)
            if cached is None:
                try:
                    cached = read_schema(self.root / item["path"])
                except Exception as exc:  # noqa: BLE001 - visible, not fabricated
                    cached = {"format": item.get("format"), "fields": [], "count": None, "error": str(exc)[:300],
                              "note_tr": "Şema okunamadı.", "note_en": "The schema could not be read."}
                with self._lock:
                    _lru_put(self._schemas, key, cached)
            return {**base, **cached, "count": cached.get("count") if cached.get("count") is not None else item.get("count"),
                    "count_exact": bool(cached.get("count_exact")) if cached.get("count") is not None else item.get("count_exact", False)}
        if item["kind"] == "run":
            return {**base, "format": "paretiz_core", "count": item.get("count"), "fields": [],
                    "files": item.get("files") or [], "objectives": item.get("objectives"), "seeds": item.get("seeds"),
                    "note_tr": "Koşu dosyaları ve SHA-256 değerleri yayımlama manifestinden.", "note_en": "Run files and SHA-256 values from the publication manifest."}
        if item["group"] == "ogc":
            return {**base, **self._ogc_schema(item["ogc_id"])}
        if item["group"] == "osm":
            return {**base, "format": item["format"], "count": None, "geometry_type": item["geometry_type"], "crs": DISPLAY_CRS,
                    "fields": [{"name": n, "type": "string" if n not in ("osm_id", "osm_version") else "int64", "nulls": None, "null_share": None, "sampled": False} for n in item["fields_static"]],
                    "note_tr": "Alanlar sorguya göre değişir: OSM etiketleri olduğu gibi aktarılır.", "note_en": "Fields vary by query: OSM tags are passed through as they are."}
        return {**base, "format": item.get("format"), "count": None, "fields": [], "endpoint": item.get("endpoint"), "method": item.get("method"),
                "note_tr": "Dinamik çıktı: alanlar araç parametrelerine bağlıdır; şema uç noktanın yanıtında.",
                "note_en": "Dynamic output: fields depend on the tool parameters; the schema is in the endpoint's response."}

    def _ogc_schema(self, cid: str) -> dict[str, Any]:
        catalog = self.ogc_provider()
        if catalog is None:
            return {"fields": [], "count": None, "note_tr": "OGC kataloğu yüklü değil.", "note_en": "The OGC catalogue is not loaded."}
        prepared = catalog.prepared(cid)
        feats = prepared.features
        n = len(feats)
        fields = []
        for col in prepared.columns:
            k = sum(1 for f in feats if (f.get("properties") or {}).get(col) is None)
            sample = next(((f.get("properties") or {}).get(col) for f in feats if (f.get("properties") or {}).get(col) is not None), None)
            fields.append({"name": col, "type": type(sample).__name__ if sample is not None else "null", "nulls": k,
                           "null_share": (k / n) if n else None, "sampled": False})
        geoms = sorted({(f.get("geometry") or {}).get("type") for f in feats if f.get("geometry")} - {None})
        return {"format": "OGC API – Features", "count": n, "count_exact": True, "geometry_type": " / ".join(geoms) or None,
                "crs": "OGC:CRS84", "fields": fields, "extent": prepared.extent,
                "note_tr": "Hazırlanmış CRS84 web kopyasından (analitik kopya EPSG:5253, GeoPackage dışa aktarımında); boş payları tüm kayıtlardan.",
                "note_en": "From the prepared CRS84 web copy (analytic copy EPSG:5253 in the GeoPackage export); null shares over all records."}

    # -------------------------------------------------------------- CSV
    CSV_COLUMNS = ["id", "kind", "group", "title_tr", "title_en", "format", "geometry_type", "count", "count_exact", "crs", "owner", "attribution_tr",
                   "path", "bytes", "sha256", "sha256_source", "modified", "layer_id", "ogc_id", "endpoint", "readers"]

    def to_csv(self, items: list[dict[str, Any]] | None = None) -> str:
        items = items if items is not None else self.query()
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(self.CSV_COLUMNS)
        for item in items:
            row = []
            for col in self.CSV_COLUMNS:
                value = item.get(col)
                if col == "readers":
                    value = ";".join(r["tool"] for r in item.get("readers") or [])
                row.append("" if value is None else csv_safe(scrub(value)) if isinstance(value, str) else value)
            writer.writerow(row)
        return "﻿" + buf.getvalue()


VECTOR_SUFFIXES_ALL = {"geojson", "geojson.gz", "gpkg", "shp", "kml"}


def run_family(run_id: str) -> dict[str, Any]:
    low = run_id.lower()
    mode = "afet" if "_afet" in low else "gundelik" if "_gundelik" in low else None
    if "assembled" in low:
        key, tr, en = "assembled", "birleşik FUR", "assembled FUR"
    elif "full_fur_base" in low:
        key, tr, en = "base", "FUR taban", "FUR base"
    elif "full_fur_sens" in low:
        key, tr, en = "sensitivity", "FUR duyarlılık", "FUR sensitivity"
    elif "validation" in low:
        key, tr, en = "validation", "doğrulama (ilçe)", "validation (district)"
    else:
        key, tr, en = "other", "diğer", "other"
    mode_tr = {"afet": "afet", "gundelik": "gündelik"}.get(mode or "", "")
    mode_en = {"afet": "disaster", "gundelik": "everyday"}.get(mode or "", "")
    return {"key": key, "mode": mode, "tr": f"{tr}{' · ' + mode_tr if mode_tr else ''}", "en": f"{en}{' · ' + mode_en if mode_en else ''}"}


def _int(value: Any) -> int | None:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None
