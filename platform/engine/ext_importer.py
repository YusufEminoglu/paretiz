"""Temporary user-layer importer and spatial join engine for PARETİZ.

Supports GeoJSON, CSV (lon/lat or x/y), zipped Shapefile (.zip), and GeoPackage
(.gpkg). Every uploaded layer is validated, projected to EPSG:5253 (TUREF / TM27)
for analysis (stored as GeoParquet) and EPSG:4326 for browser display (stored as
GeoJSON) inside a per-session upload directory (``.local/uploads/<uuid>/``), and
auto-expired after 24 hours. Source files in ``03_data_repository`` are never
touched.
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import shutil
import tempfile
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np

ANALYSIS_CRS = 5253
DISPLAY_CRS = 4326
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_ZIP_UNCOMPRESSED_BYTES = 125 * 1024 * 1024
MAX_FEATURES = 50_000
TTL_SECONDS = 24 * 3600
PREVIEW_ROW_LIMIT = 200
MAX_ZIP_ENTRIES = 500                     # archive members (files + folders); more -> 422
MAX_STORED_LAYERS = 30                    # active layers in the upload root; more -> 413
MAX_STORE_BYTES = 500 * 1024 * 1024       # total bytes in the upload root; more -> 413
UPLOAD_DIR_ENV = "PARETIZ_IMPORTER_UPLOAD_DIR"

ALLOWED_EXTENSIONS = {".geojson", ".json", ".csv", ".zip", ".gpkg"}
NESTED_ARCHIVE_EXTS = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar"}

CSV_LON_GEO = ("lon", "lng", "long", "longitude", "boylam", "x_wgs84", "lon_wgs84")
CSV_LAT_GEO = ("lat", "latitude", "enlem", "y_wgs84", "lat_wgs84")
CSV_X_GENERIC = ("x", "coord_x", "x_coord", "easting", "east", "dogu", "e")
CSV_Y_GENERIC = ("y", "coord_y", "y_coord", "northing", "north", "kuzey", "n")

_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class ImporterError(Exception):
    """Domain error mapped to an explicit HTTP status code by the API layer."""

    def __init__(self, detail: str, status_code: int = 422, extra: dict[str, Any] | None = None):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.extra = extra or {}


def resolve_upload_root(platform_root: Path | None = None) -> Path:
    """Resolve upload storage directory; honours ``PARETIZ_IMPORTER_UPLOAD_DIR`` for isolation."""
    override = os.environ.get(UPLOAD_DIR_ENV, "").strip()
    if override:
        return Path(override).expanduser().resolve()
    base = Path(platform_root) if platform_root is not None else Path(__file__).resolve().parents[1]
    return (base / ".local" / "uploads").resolve()


def sanitize_layer_id(layer_id: str) -> str:
    """Validate UUID format to block path traversal on layer routes."""
    candidate = str(layer_id or "").strip().lower()
    if not _UUID_RE.match(candidate):
        raise ImporterError("Geçersiz katman kimliği.", status_code=404)
    return candidate


def _clean_scalar(value: Any) -> Any:
    """JSON-safe scalar; NaN/inf/NaT stay None (never zero-filled)."""
    if value is None:
        return None
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        num = float(value)
        return num if math.isfinite(num) else None
    try:
        import pandas as pd

        if value is pd.NA or pd.isna(value):
            return None
        if isinstance(value, pd.Timestamp):
            return value.isoformat()
    except Exception:  # noqa: BLE001
        pass
    if isinstance(value, (datetime,)):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _safe_filename(filename: str) -> str:
    name = Path(str(filename or "upload")).name.strip()
    return name or "upload"


def _safe_display_name(raw_name: str | None, filename: str) -> str:
    candidate = str(raw_name).strip() if raw_name else Path(filename).stem.strip()
    candidate = re.sub(r"[\x00-\x1f\x7f]+", " ", candidate).strip()
    return (candidate or "Katman")[:120]


def _parse_crs(crs_text: str | None):
    if not crs_text or not str(crs_text).strip():
        return None
    from pyproj import CRS

    text = str(crs_text).strip()
    if text.isdigit():
        text = f"EPSG:{text}"
    try:
        return CRS.from_user_input(text)
    except Exception as exc:  # noqa: BLE001
        raise ImporterError(f"Geçersiz CRS tanımı: {text}", status_code=422) from exc


def _crs_label(crs: Any) -> str:
    if crs is None:
        return ""
    try:
        auth = crs.to_authority()
        if auth:
            return f"{auth[0]}:{auth[1]}"
    except Exception:  # noqa: BLE001
        pass
    return str(getattr(crs, "name", "") or str(crs))


def _canonical_geom_kind(geom_types: set[str]) -> str:
    cleaned = {t.replace("Multi", "").replace("Z", "").replace("M", "").strip() for t in geom_types if t}
    if not cleaned:
        return "Unknown"
    if cleaned <= {"Point"}:
        return "Point"
    if cleaned <= {"LineString"}:
        return "LineString"
    if cleaned <= {"Polygon"}:
        return "Polygon"
    return "Mixed"


def _field_schema(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order: list[str] = []
    seen: set[str] = set()
    for props in rows:
        for key in props:
            if key not in seen:
                seen.add(key)
                order.append(key)
    fields: list[dict[str, Any]] = []
    for name in order:
        values = [props.get(name) for props in rows]
        present = [v for v in values if v is not None and v != ""]
        numeric = bool(present) and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in present)
        boolean = bool(present) and all(isinstance(v, bool) for v in present)
        meta: dict[str, Any] = {
            "name": name,
            "type": "number" if numeric else "boolean" if boolean else "text",
            "missing": len(values) - len(present),
        }
        if numeric:
            meta["min"] = min(present)
            meta["max"] = max(present)
        else:
            meta["distinct"] = len({str(v) for v in present[:20000]})
        fields.append(meta)
    return fields


# ---------------------------------------------------------------------------
# Expiry & session storage management
# ---------------------------------------------------------------------------

def _dir_bytes(path: Path) -> int:
    total = 0
    for item in path.rglob("*"):
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:  # removed concurrently
            continue
    return total


def check_store_quota(upload_root: Path, incoming_bytes: int = 0) -> dict[str, int]:
    """Refuse a new layer (413) when the upload root already holds too many layers or bytes."""
    if not upload_root.is_dir():
        return {"layers": 0, "bytes": 0}
    layers, used = 0, 0
    for child in list(upload_root.iterdir()):
        try:
            if not child.is_dir():
                continue
        except OSError:
            continue
        if _UUID_RE.match(child.name):
            layers += 1
        used += _dir_bytes(child)
    if layers >= MAX_STORED_LAYERS:
        raise ImporterError(f"Geçici depoda en çok {MAX_STORED_LAYERS} katman tutulabilir; yeni yüklemeden önce bir katmanı silin.",
                            status_code=413, extra={"layers": layers, "max_layers": MAX_STORED_LAYERS})
    if used + max(0, int(incoming_bytes)) > MAX_STORE_BYTES:
        raise ImporterError(f"Geçici depo boyut sınırı ({MAX_STORE_BYTES // (1024 * 1024)} MB) aşılıyor; yeni yüklemeden önce katman silin.",
                            status_code=413, extra={"bytes": used, "max_bytes": MAX_STORE_BYTES})
    return {"layers": layers, "bytes": used}


def _layer_read(fn: Any) -> Any:
    """Run a read of a layer file; a layer purged or deleted meanwhile answers 404."""
    try:
        return fn()
    except OSError as exc:
        raise ImporterError("Yüklenen katman bulunamadı veya süresi doldu.", status_code=404) from exc


def _read_meta(layer_dir: Path) -> dict[str, Any] | None:
    meta_path = layer_dir / "meta.json"
    if not meta_path.is_file():
        return None
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def purge_expired(upload_root: Path, *, now: float | None = None, ttl_seconds: float | None = None) -> int:
    """Remove session upload folders older than ``TTL_SECONDS`` (default 24 h)."""
    if not upload_root.is_dir():
        return 0
    ttl = TTL_SECONDS if ttl_seconds is None else float(ttl_seconds)
    now_ts = time.time() if now is None else float(now)
    removed = 0
    for child in list(upload_root.iterdir()):
        if not child.is_dir():
            continue
        meta = _read_meta(child)
        created_at: float | None = None
        if meta is not None:
            raw_created = meta.get("created_at")
            if isinstance(raw_created, (int, float)) and math.isfinite(float(raw_created)):
                created_at = float(raw_created)
        if created_at is None:
            try:
                created_at = child.stat().st_mtime
            except OSError:
                created_at = 0.0
        if now_ts - created_at >= ttl:
            shutil.rmtree(child, ignore_errors=True)
            removed += 1
    return removed


def list_layers(upload_root: Path) -> list[dict[str, Any]]:
    """Purge expired uploads and return active layer metadata sorted newest-first."""
    purge_expired(upload_root)
    if not upload_root.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for child in upload_root.iterdir():
        if not child.is_dir() or not _UUID_RE.match(child.name):
            continue
        meta = _read_meta(child)
        if meta and (child / "analysis.parquet").is_file() and (child / "web.geojson").is_file():
            items.append(meta)
    items.sort(key=lambda item: float(item.get("created_at") or 0.0), reverse=True)
    return items


def _require_layer_dir(upload_root: Path, layer_id: str) -> tuple[Path, dict[str, Any]]:
    purge_expired(upload_root)
    clean_id = sanitize_layer_id(layer_id)
    layer_dir = (upload_root / clean_id).resolve()
    if not layer_dir.is_relative_to(upload_root.resolve()) or not layer_dir.is_dir():
        raise ImporterError("Yüklenen katman bulunamadı veya süresi doldu.", status_code=404)
    meta = _read_meta(layer_dir)
    if meta is None or not (layer_dir / "analysis.parquet").is_file() or not (layer_dir / "web.geojson").is_file():
        raise ImporterError("Katman dosyaları eksik.", status_code=404)
    return layer_dir, meta


def delete_layer(upload_root: Path, layer_id: str) -> dict[str, Any]:
    layer_dir, _ = _require_layer_dir(upload_root, layer_id)
    shutil.rmtree(layer_dir)
    return {"deleted": True, "id": layer_dir.name}


def get_geojson(upload_root: Path, layer_id: str, bbox: str | None = None) -> dict[str, Any]:
    layer_dir, meta = _require_layer_dir(upload_root, layer_id)
    fc = _layer_read(lambda: json.loads((layer_dir / "web.geojson").read_text(encoding="utf-8")))
    features = fc.get("features") or []
    total = len(features)
    if bbox:
        try:
            minx, miny, maxx, maxy = (float(part.strip()) for part in bbox.split(","))
        except ValueError as exc:
            raise ImporterError("bbox biçimi min_lon,min_lat,max_lon,max_lat olmalıdır.", status_code=422) from exc
        if minx >= maxx or miny >= maxy:
            raise ImporterError("bbox sınırları geçersiz.", status_code=422)
        filtered = []
        for feat in features:
            fb = feat.get("_bbox")
            if fb and (fb[2] < minx or fb[0] > maxx or fb[3] < miny or fb[1] > maxy):
                continue
            filtered.append({k: v for k, v in feat.items() if k != "_bbox"})
        features = filtered
    else:
        features = [{k: v for k, v in feat.items() if k != "_bbox"} for feat in features]
    return {
        "type": "FeatureCollection",
        "features": features,
        "properties": {
            "id": meta["id"],
            "name": meta["name"],
            "geometry_type": meta["geometry_type"],
            "detected_crs": meta["detected_crs"],
            "bbox": meta["bbox_4326"],
            "total": total,
            "returned": len(features),
        },
    }


def get_schema(upload_root: Path, layer_id: str, preview_limit: int = PREVIEW_ROW_LIMIT) -> dict[str, Any]:
    layer_dir, meta = _require_layer_dir(upload_root, layer_id)
    fc = _layer_read(lambda: json.loads((layer_dir / "web.geojson").read_text(encoding="utf-8")))
    features = fc.get("features") or []
    preview_rows = [feat.get("properties") or {} for feat in features[: max(0, int(preview_limit))]]
    return {
        "layer": meta,
        "fields": meta.get("fields") or [],
        "preview_rows": preview_rows,
        "preview_limit": preview_limit,
        "total": meta.get("feature_count", len(features)),
    }


# ---------------------------------------------------------------------------
# Format readers & security validation
# ---------------------------------------------------------------------------

def _safe_extract_zip(raw_bytes: bytes, dest_dir: Path) -> Path:
    """Validate against zip-slip, symlinks, nested archives, and zip-bombs before extraction."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
    except zipfile.BadZipFile as exc:
        raise ImporterError("Geçersiz veya bozuk ZIP arşivi.", status_code=422) from exc

    dest_resolved = dest_dir.resolve()
    total_uncompressed = 0
    with zf:
        infos = zf.infolist()
        if not infos:
            raise ImporterError("ZIP arşivi boş.", status_code=422)
        if len(infos) > MAX_ZIP_ENTRIES:
            raise ImporterError(f"ZIP arşivinde en çok {MAX_ZIP_ENTRIES} öğe olabilir ({len(infos)} bulundu).", status_code=422)
        for info in infos:
            raw_name = info.filename
            norm = raw_name.replace("\\", "/")
            if norm.startswith("/") or (len(norm) >= 2 and norm[1] == ":") or os.path.isabs(raw_name):
                raise ImporterError("Güvenlik ihlali: arşivde mutlak yol tespit edildi.", status_code=422)
            parts = PurePosixPath(norm).parts
            if ".." in parts:
                raise ImporterError("Güvenlik ihlali: arşivde üst dizin yolu (..) tespit edildi.", status_code=422)
            if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                raise ImporterError("Güvenlik ihlali: arşivde sembolik bağlantı izin verilmez.", status_code=422)
            if not info.is_dir():
                suffix = PurePosixPath(norm.lower()).suffix
                if suffix in NESTED_ARCHIVE_EXTS:
                    raise ImporterError(f"İç içe arşiv dosyalarına izin verilmez ({suffix}).", status_code=422)
                total_uncompressed += max(0, int(info.file_size))
                if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise ImporterError("Arşiv açıldığında boyut sınırını aşıyor.", status_code=413)
            target = (dest_resolved / norm).resolve()
            if target != dest_resolved and not target.is_relative_to(dest_resolved):
                raise ImporterError("Güvenlik ihlali: arşiv hedef dizin dışına çıkıyor.", status_code=422)

        for info in infos:
            norm = info.filename.replace("\\", "/")
            target = (dest_resolved / norm).resolve()
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)

    shp_files = [p for p in dest_resolved.rglob("*.shp") if "__MACOSX" not in p.parts]
    if not shp_files:
        raise ImporterError("ZIP arşivinde .shp dosyası bulunamadı.", status_code=422)
    return shp_files[0]


def _read_geojson(raw_bytes: bytes, tmp_dir: Path, crs_override: Any) -> tuple[Any, str]:
    import geopandas as gpd

    try:
        parsed = json.loads(raw_bytes.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ImporterError("Geçersiz GeoJSON dosyası.", status_code=422) from exc
    if not isinstance(parsed, dict) or parsed.get("type") not in {"FeatureCollection", "Feature"}:
        raise ImporterError("GeoJSON kökü FeatureCollection veya Feature olmalıdır.", status_code=422)

    has_explicit_crs = "crs" in parsed and parsed["crs"] is not None
    explicit_null_crs = "crs" in parsed and parsed["crs"] is None
    src_path = tmp_dir / "input.geojson"
    src_path.write_bytes(raw_bytes)
    try:
        gdf = gpd.read_file(src_path, engine="pyogrio")
    except Exception as exc:  # noqa: BLE001
        raise ImporterError(f"GeoJSON okunamadı: {exc}", status_code=422) from exc

    if explicit_null_crs and crs_override is None:
        raise ImporterError("CRS tanımsız (crs: null); lütfen bir CRS belirtin.", status_code=422)

    if crs_override is not None:
        gdf = gdf.set_crs(crs_override, allow_override=True)
    elif gdf.crs is None:
        raise ImporterError("CRS tespit edilemedi; lütfen bir CRS belirtin.", status_code=422)
    elif not has_explicit_crs:
        # RFC 7946 assumes EPSG:4326, so projected coordinates without a CRS key would be silently misread.
        non_empty = gdf.loc[~gdf.geometry.isna() & ~gdf.geometry.is_empty]
        if len(non_empty):
            minx, miny, maxx, maxy = non_empty.total_bounds
            if not (-180 <= minx <= 180 and -90 <= miny <= 90 and -180 <= maxx <= 180 and -90 <= maxy <= 90):
                raise ImporterError(
                    "Koordinatlar WGS84 [-180..180, -90..90] aralığı dışında ve CRS belirtilmemiş; lütfen CRS seçin.",
                    status_code=422,
                )
    return gdf, _crs_label(gdf.crs)


def _decode_csv_text(raw_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "cp1254", "latin-1"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ImporterError("CSV dosya kodlaması okunamadı.", status_code=422)


def _sniff_delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:10])
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        first_line = sample.splitlines()[0] if sample else ""
        if first_line.count(";") > first_line.count(","):
            return ";"
        return ","


def _to_numeric_series(series: Any) -> Any:
    import pandas as pd

    num = pd.to_numeric(series, errors="coerce")
    if num.notna().any():
        return num
    # Support Turkish decimal commas when values are stored as strings like "27,142"
    cleaned = series.astype(str).str.strip().str.replace(",", ".", regex=False)
    return pd.to_numeric(cleaned, errors="coerce")


def _match_column(columns: list[str], candidates: tuple[str, ...]) -> str | None:
    lower_map = {str(col).strip().lower(): str(col) for col in columns}
    for cand in candidates:
        if cand in lower_map:
            return lower_map[cand]
    return None


def _resolve_requested_column(columns: list[str], requested: str) -> str:
    if requested in columns:
        return requested
    lower_map = {str(col).strip().lower(): str(col) for col in columns}
    hit = lower_map.get(requested.strip().lower())
    if hit is None:
        raise ImporterError(
            f"Belirtilen sütun bulunamadı: {requested}. Mevcut sütunlar: {', '.join(columns[:20])}",
            status_code=422,
            extra={"columns": columns},
        )
    return hit


def _read_csv(
    raw_bytes: bytes,
    lon_col: str | None,
    lat_col: str | None,
    crs_override: Any,
) -> tuple[Any, str, dict[str, Any]]:
    import geopandas as gpd
    import pandas as pd

    text = _decode_csv_text(raw_bytes)
    if not text.strip():
        raise ImporterError("CSV dosyası boş.", status_code=422)
    sep = _sniff_delimiter(text)
    try:
        df = pd.read_csv(io.StringIO(text), sep=sep)
    except Exception as exc:  # noqa: BLE001
        raise ImporterError(f"CSV ayrıştırılamadı: {exc}", status_code=422) from exc

    df.columns = [str(c).strip() for c in df.columns]
    columns = list(df.columns)
    if df.empty:
        raise ImporterError("CSV dosyasında veri satırı yok.", status_code=422)
    if len(df) > MAX_FEATURES:
        raise ImporterError(f"Özellik sayısı sınırı ({MAX_FEATURES}) aşıldı: {len(df)}.", status_code=422)

    is_geo_named = False
    if lon_col and lat_col:
        x_name = _resolve_requested_column(columns, lon_col)
        y_name = _resolve_requested_column(columns, lat_col)
        is_geo_named = x_name.strip().lower() in CSV_LON_GEO and y_name.strip().lower() in CSV_LAT_GEO
    elif lon_col or lat_col:
        raise ImporterError("Hem X/boylam hem Y/enlem sütunu birlikte belirtilmelidir.", status_code=422, extra={"columns": columns})
    else:
        gx = _match_column(columns, CSV_LON_GEO)
        gy = _match_column(columns, CSV_LAT_GEO)
        if gx and gy:
            x_name, y_name = gx, gy
            is_geo_named = True
        else:
            px = _match_column(columns, CSV_X_GENERIC)
            py = _match_column(columns, CSV_Y_GENERIC)
            if px and py:
                x_name, y_name = px, py
            else:
                raise ImporterError(
                    "Koordinat sütunları otomatik algılanamadı; lütfen X/boylam ve Y/enlem sütunlarını seçin.",
                    status_code=422,
                    extra={"columns": columns},
                )

    xs = _to_numeric_series(df[x_name])
    ys = _to_numeric_series(df[y_name])
    valid = xs.notna() & ys.notna() & np.isfinite(xs.to_numpy(dtype=float)) & np.isfinite(ys.to_numpy(dtype=float))
    if not bool(valid.any()):
        raise ImporterError(f"'{x_name}' ve '{y_name}' sütunlarında geçerli sayısal koordinat yok.", status_code=422, extra={"columns": columns})

    df_valid = df.loc[valid].copy().reset_index(drop=True)
    x_vals = xs.loc[valid].to_numpy(dtype=float)
    y_vals = ys.loc[valid].to_numpy(dtype=float)

    if crs_override is not None:
        crs = crs_override
    elif is_geo_named and np.all((x_vals >= -180) & (x_vals <= 180) & (y_vals >= -90) & (y_vals <= 90)):
        crs = "EPSG:4326"
    else:
        raise ImporterError(
            "CSV koordinatlarının CRS bilgisi belirsiz; lütfen bir CRS belirtin (ör. EPSG:4326 veya EPSG:5253).",
            status_code=422,
            extra={"columns": columns, "detected_x": x_name, "detected_y": y_name},
        )

    gdf = gpd.GeoDataFrame(df_valid, geometry=gpd.points_from_xy(x_vals, y_vals), crs=crs)
    return gdf, _crs_label(gdf.crs), {"lon_col": x_name, "lat_col": y_name, "skipped_invalid_coords": int((~valid).sum())}


def _read_shapefile_zip(raw_bytes: bytes, tmp_dir: Path, crs_override: Any) -> tuple[Any, str]:
    import geopandas as gpd

    shp_path = _safe_extract_zip(raw_bytes, tmp_dir)
    try:
        gdf = gpd.read_file(shp_path, engine="pyogrio")
    except Exception as exc:  # noqa: BLE001
        raise ImporterError(f"Shapefile okunamadı: {exc}", status_code=422) from exc
    if crs_override is not None:
        gdf = gdf.set_crs(crs_override, allow_override=True)
    elif gdf.crs is None:
        raise ImporterError("CRS tespit edilemedi (.prj eksik); lütfen bir CRS belirtin.", status_code=422)
    return gdf, _crs_label(gdf.crs)


def _read_gpkg(raw_bytes: bytes, tmp_dir: Path, layer_name: str | None, crs_override: Any) -> tuple[Any, str, str]:
    import geopandas as gpd
    import pyogrio

    gpkg_path = tmp_dir / "input.gpkg"
    gpkg_path.write_bytes(raw_bytes)
    try:
        layers = pyogrio.list_layers(gpkg_path)
    except Exception as exc:  # noqa: BLE001
        raise ImporterError(f"GeoPackage katmanları okunamadı: {exc}", status_code=422) from exc

    spatial_layers = [str(name) for name, gtype in layers if gtype is not None and str(gtype).lower() != "none"]
    if not spatial_layers:
        raise ImporterError("GeoPackage içinde mekânsal katman bulunamadı.", status_code=422)
    chosen = layer_name.strip() if layer_name and layer_name.strip() else spatial_layers[0]
    if chosen not in spatial_layers:
        raise ImporterError(
            f"GeoPackage katmanı bulunamadı: {chosen}. Mevcut katmanlar: {', '.join(spatial_layers)}",
            status_code=422,
            extra={"layers": spatial_layers},
        )
    try:
        gdf = gpd.read_file(gpkg_path, layer=chosen, engine="pyogrio")
    except Exception as exc:  # noqa: BLE001
        raise ImporterError(f"GeoPackage okunamadı: {exc}", status_code=422) from exc
    if crs_override is not None:
        gdf = gdf.set_crs(crs_override, allow_override=True)
    elif gdf.crs is None:
        raise ImporterError("GeoPackage CRS tanımsız; lütfen bir CRS belirtin.", status_code=422)
    return gdf, _crs_label(gdf.crs), chosen


# ---------------------------------------------------------------------------
# Ingest & persistence
# ---------------------------------------------------------------------------

def ingest_upload(
    *,
    filename: str,
    raw_bytes: bytes,
    upload_root: Path,
    name: str | None = None,
    crs: str | None = None,
    lon_col: str | None = None,
    lat_col: str | None = None,
    layer: str | None = None,
) -> dict[str, Any]:
    """Validate, reproject to EPSG:5253 + EPSG:4326, and store an uploaded spatial dataset."""
    import geopandas as gpd
    from shapely.geometry import mapping

    purge_expired(upload_root)
    safe_file = _safe_filename(filename)
    ext = Path(safe_file).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ImporterError(
            f"Desteklenmeyen dosya uzantısı: {ext or '(yok)'}. Desteklenenler: .geojson, .json, .csv, .zip (Shapefile), .gpkg",
            status_code=415,
        )
    if len(raw_bytes) == 0:
        raise ImporterError("Yüklenen dosya boş.", status_code=422)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ImporterError(f"Dosya boyutu sınırı ({MAX_UPLOAD_BYTES // (1024 * 1024)} MB) aşıldı.", status_code=413)
    check_store_quota(upload_root, len(raw_bytes))

    crs_override = _parse_crs(crs)
    extra_meta: dict[str, Any] = {}
    fmt_label = {".geojson": "geojson", ".json": "geojson", ".csv": "csv", ".zip": "shapefile_zip", ".gpkg": "gpkg"}[ext]

    with tempfile.TemporaryDirectory(prefix="paretiz_imp_") as tmp:
        tmp_dir = Path(tmp)
        if ext in {".geojson", ".json"}:
            gdf, detected_crs = _read_geojson(raw_bytes, tmp_dir, crs_override)
        elif ext == ".csv":
            gdf, detected_crs, extra_meta = _read_csv(raw_bytes, lon_col, lat_col, crs_override)
        elif ext == ".zip":
            gdf, detected_crs = _read_shapefile_zip(raw_bytes, tmp_dir, crs_override)
        else:
            gdf, detected_crs, chosen_layer = _read_gpkg(raw_bytes, tmp_dir, layer, crs_override)
            extra_meta["source_layer"] = chosen_layer

    if len(gdf) == 0:
        raise ImporterError("Katmanda hiç kayıt yok.", status_code=422)
    if len(gdf) > MAX_FEATURES:
        raise ImporterError(f"Özellik sayısı sınırı ({MAX_FEATURES}) aşıldı: {len(gdf)}.", status_code=422)

    # Single active geometry column only
    active_geom_col = gdf.geometry.name
    drop_cols = [col for col in gdf.columns if col != active_geom_col and isinstance(gdf[col], gpd.GeoSeries)]
    if drop_cols:
        gdf = gdf.drop(columns=drop_cols)
    if active_geom_col != "geometry":
        gdf = gdf.rename_geometry("geometry")

    non_empty = ~gdf.geometry.isna() & ~gdf.geometry.is_empty
    skipped_empty = int((~non_empty).sum())
    gdf = gdf.loc[non_empty].copy().reset_index(drop=True)
    if len(gdf) == 0:
        raise ImporterError("Katmanda geçerli geometri içeren kayıt yok.", status_code=422)

    invalid_mask = ~gdf.geometry.is_valid
    if bool(invalid_mask.any()):
        gdf.loc[invalid_mask, "geometry"] = gdf.loc[invalid_mask, "geometry"].make_valid()

    try:
        gdf_5253 = gdf.to_crs(ANALYSIS_CRS)
        gdf_4326 = gdf_5253.to_crs(DISPLAY_CRS)
    except Exception as exc:  # noqa: BLE001
        raise ImporterError(f"Koordinat dönüşümü başarısız ({detected_crs} → EPSG:5253): {exc}", status_code=422) from exc

    ok_5253 = ~gdf_5253.geometry.isna() & ~gdf_5253.geometry.is_empty
    ok_4326 = ~gdf_4326.geometry.isna() & ~gdf_4326.geometry.is_empty
    keep = ok_5253 & ok_4326
    if not bool(keep.any()):
        raise ImporterError("Dönüşüm sonrası geçerli geometri kalmadı.", status_code=422)
    if not bool(keep.all()):
        skipped_empty += int((~keep).sum())
        gdf_5253 = gdf_5253.loc[keep].copy().reset_index(drop=True)
        gdf_4326 = gdf_4326.loc[keep].copy().reset_index(drop=True)

    # Normalise attribute column names cleanly as strings
    attr_cols = [str(c) for c in gdf_5253.columns if c != "geometry"]
    gdf_5253.columns = [str(c) for c in gdf_5253.columns]
    gdf_4326.columns = [str(c) for c in gdf_4326.columns]

    geom_types = {str(gt) for gt in gdf_5253.geometry.geom_type.dropna().unique()}
    geom_kind = _canonical_geom_kind(geom_types)

    features: list[dict[str, Any]] = []
    prop_rows: list[dict[str, Any]] = []
    for idx in range(len(gdf_4326)):
        row = gdf_4326.iloc[idx]
        geom = row.geometry
        props = {col: _clean_scalar(row[col]) for col in attr_cols}
        prop_rows.append(props)
        b = geom.bounds
        features.append({
            "type": "Feature",
            "id": idx,
            "geometry": mapping(geom),
            "properties": props,
            "_bbox": [round(float(x), 6) for x in b] if len(b) == 4 and all(math.isfinite(x) for x in b) else None,
        })

    bounds_4326 = [round(float(v), 6) for v in gdf_4326.total_bounds.tolist()]
    bounds_5253 = [round(float(v), 2) for v in gdf_5253.total_bounds.tolist()]
    now_ts = time.time()
    layer_id = str(uuid.uuid4())
    meta: dict[str, Any] = {
        "id": layer_id,
        "name": _safe_display_name(name, safe_file),
        "filename": safe_file,
        "format": fmt_label,
        "created_at": now_ts,
        "created_iso": datetime.fromtimestamp(now_ts, tz=timezone.utc).isoformat(),
        "expires_at": now_ts + TTL_SECONDS,
        "feature_count": len(gdf_5253),
        "geometry_type": geom_kind,
        "geometry_types": sorted(geom_types),
        "detected_crs": detected_crs,
        "analysis_crs": f"EPSG:{ANALYSIS_CRS}",
        "display_crs": f"EPSG:{DISPLAY_CRS}",
        "bbox_4326": bounds_4326,
        "bbox_5253": bounds_5253,
        "fields": _field_schema(prop_rows),
        "skipped_empty_geometries": skipped_empty,
        **extra_meta,
    }

    upload_root.mkdir(parents=True, exist_ok=True)
    layer_dir = (upload_root / layer_id).resolve()
    staging_dir = (upload_root / f".tmp_{layer_id}").resolve()
    staging_dir.mkdir(parents=True, exist_ok=True)
    try:
        gdf_5253.to_parquet(staging_dir / "analysis.parquet", index=False)
        (staging_dir / "web.geojson").write_text(
            json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        (staging_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        staging_dir.rename(layer_dir)
    except Exception:
        shutil.rmtree(staging_dir, ignore_errors=True)
        shutil.rmtree(layer_dir, ignore_errors=True)
        raise

    return meta


# ---------------------------------------------------------------------------
# Spatial analysis on uploaded layers (EPSG:5253)
# ---------------------------------------------------------------------------

def _numeric_field_array(gdf: Any, meta: dict[str, Any], field: str | None) -> tuple[np.ndarray | None, str | None]:
    if not field or not str(field).strip():
        return None, None
    col = str(field).strip()
    if col not in gdf.columns or col == "geometry":
        raise ImporterError(f"Alan bulunamadı: {col}", status_code=422)
    f_meta = next((item for item in meta.get("fields", []) if item.get("name") == col), None)
    if f_meta and f_meta.get("type") != "number":
        raise ImporterError(f"'{col}' sayısal bir alan değil.", status_code=422)
    import pandas as pd

    arr = pd.to_numeric(gdf[col], errors="coerce").to_numpy(dtype=float)
    return arr, col


def zonal_summary(
    upload_root: Path,
    layer_id: str,
    spatial_stats: Any,
    *,
    scale: str = "mahalle",
    field: str | None = None,
    stat: str = "count",
    zone_geoms_wgs84: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Spatial join / overlay of uploaded EPSG:5253 layer against mahalle or H3 polygons."""
    import geopandas as gpd
    import shapely
    from engine import ext_spatial_stats as ess

    if scale not in {"mahalle", "h3"}:
        raise ImporterError("Ölçek 'mahalle' veya 'h3' olmalıdır.", status_code=422)
    if stat not in {"count", "sum", "mean", "density"}:
        raise ImporterError("İstatistik 'count', 'sum', 'mean' veya 'density' olmalıdır.", status_code=422)

    layer_dir, meta = _require_layer_dir(upload_root, layer_id)
    src = _layer_read(lambda: gpd.read_parquet(layer_dir / "analysis.parquet"))
    if src.crs is None or src.crs.to_epsg() != ANALYSIS_CRS:
        src = src.to_crs(ANALYSIS_CRS)

    geom_kind = meta.get("geometry_type") or _canonical_geom_kind(set(src.geometry.geom_type.dropna().unique()))
    vals, field_name = _numeric_field_array(src, meta, field)
    if stat in {"sum", "mean"} and field_name is None and geom_kind == "Point":
        raise ImporterError("Nokta katmanında toplam veya ortalama için sayısal bir alan seçin.", status_code=422)

    if scale == "mahalle":
        mah = spatial_stats.mahalle()
        z_frame = mah["frame"]
        z_geoms = mah["geoms"]
        z_tree = mah["tree"]
        z_areas_m2 = mah["area"]
    else:
        z_frame = spatial_stats.h3()
        z_geoms = z_frame.geometry.to_numpy()
        z_tree = shapely.STRtree(z_geoms)
        z_areas_m2 = shapely.area(z_geoms)

    n_zones = len(z_frame)
    wgs84_geoms = zone_geoms_wgs84 or ess._frame_to_wgs84_geoms(z_frame, simplify_m=6.0 if scale == "mahalle" else 0.0)

    src_geoms = src.geometry.to_numpy()
    feat_idx, zone_idx = z_tree.query(src_geoms, predicate="intersects")
    feat_idx = np.asarray(feat_idx, dtype=np.int64)
    zone_idx = np.asarray(zone_idx, dtype=np.int64)

    gtypes = src.geometry.geom_type.to_numpy()
    is_point = np.isin(gtypes, ["Point", "MultiPoint"])
    is_line = np.isin(gtypes, ["LineString", "MultiLineString"])
    is_poly = np.isin(gtypes, ["Polygon", "MultiPolygon"])

    counts = np.zeros(n_zones, dtype=np.int64)
    seen_feats: list[set[int]] = [set() for _ in range(n_zones)]
    line_len_m = np.zeros(n_zones, dtype=float)
    poly_area_buckets: list[list[Any]] = [[] for _ in range(n_zones)]
    val_sum = np.zeros(n_zones, dtype=float)
    val_weight = np.zeros(n_zones, dtype=float)   # Σ weight (1 per point, clipped m per line, clipped m² per polygon)
    val_wsum = np.zeros(n_zones, dtype=float)     # Σ v × weight -> weighted mean = val_wsum / val_weight
    val_obs = np.zeros(n_zones, dtype=np.int64)

    # Points: deduplicate boundary ties so each point is counted once
    pt_mask = is_point[feat_idx]
    if pt_mask.any():
        pt_f = feat_idx[pt_mask]
        pt_z = zone_idx[pt_mask]
        _, first_pos = np.unique(pt_f, return_index=True)
        for fi, zi in zip(pt_f[first_pos].tolist(), pt_z[first_pos].tolist()):
            if fi not in seen_feats[zi]:
                seen_feats[zi].add(fi)
                counts[zi] += 1
            if vals is not None and math.isfinite(vals[fi]):
                val_sum[zi] += float(vals[fi])
                val_wsum[zi] += float(vals[fi])
                val_weight[zi] += 1.0
                val_obs[zi] += 1

    # Lines: clip in EPSG:5253 and accumulate metric length
    ln_mask = is_line[feat_idx]
    if ln_mask.any():
        ln_f = feat_idx[ln_mask]
        ln_z = zone_idx[ln_mask]
        inter_geoms = shapely.intersection(src_geoms[ln_f], z_geoms[ln_z])
        inter_lens = shapely.length(inter_geoms)
        orig_lens = shapely.length(src_geoms[ln_f]) if vals is not None else None
        for idx_pair, (fi, zi, ilen) in enumerate(zip(ln_f.tolist(), ln_z.tolist(), inter_lens.tolist())):
            if ilen <= 0:
                continue
            if fi not in seen_feats[zi]:
                seen_feats[zi].add(fi)
                counts[zi] += 1
            line_len_m[zi] += ilen
            if vals is not None and math.isfinite(vals[fi]):
                olen = orig_lens[idx_pair]
                share = (ilen / olen) if olen > 0 else 0.0
                val_sum[zi] += float(vals[fi]) * share
                val_wsum[zi] += float(vals[fi]) * ilen
                val_weight[zi] += ilen
                val_obs[zi] += 1

    # Polygons: clip in EPSG:5253 and accumulate area share + area-weighted metrics
    pg_mask = is_poly[feat_idx]
    if pg_mask.any():
        pg_f = feat_idx[pg_mask]
        pg_z = zone_idx[pg_mask]
        inter_geoms = shapely.intersection(src_geoms[pg_f], z_geoms[pg_z])
        inter_areas = shapely.area(inter_geoms)
        orig_areas = shapely.area(src_geoms[pg_f]) if vals is not None else None
        for idx_pair, (fi, zi, igeom, iarea) in enumerate(zip(pg_f.tolist(), pg_z.tolist(), inter_geoms.tolist(), inter_areas.tolist())):
            if iarea <= 0:
                continue
            if fi not in seen_feats[zi]:
                seen_feats[zi].add(fi)
                counts[zi] += 1
            poly_area_buckets[zi].append((igeom, iarea))
            if vals is not None and math.isfinite(vals[fi]):
                oarea = orig_areas[idx_pair]
                share = (iarea / oarea) if oarea > 0 else 0.0
                val_sum[zi] += float(vals[fi]) * share
                val_wsum[zi] += float(vals[fi]) * iarea
                val_weight[zi] += iarea
                val_obs[zi] += 1

    clipped_area_m2 = np.zeros(n_zones, dtype=float)
    area_share = np.zeros(n_zones, dtype=float)
    for zi, bucket in enumerate(poly_area_buckets):
        if not bucket:
            continue
        if len(bucket) == 1:
            c_area = bucket[0][1]
        else:
            c_area = float(shapely.union_all([item[0] for item in bucket]).area)
        clipped_area_m2[zi] = c_area
        z_area = float(z_areas_m2[zi])
        area_share[zi] = min(1.0, c_area / z_area) if z_area > 0 else 0.0

    unit_label = "adet"
    if stat == "count":
        values_out = [int(c) for c in counts]
        unit_label = "adet"
    elif stat == "density":
        if geom_kind == "Polygon":
            values_out = [float(area_share[i]) for i in range(n_zones)]
            unit_label = "alan payı (0–1)"
        elif geom_kind == "LineString":
            values_out = [float(line_len_m[i] / (z_areas_m2[i] / 1e6)) if z_areas_m2[i] > 0 else None for i in range(n_zones)]
            unit_label = "m/km²"
        else:
            values_out = [float(counts[i] / (z_areas_m2[i] / 1e6)) if z_areas_m2[i] > 0 else None for i in range(n_zones)]
            unit_label = "adet/km²"
    elif stat == "sum":
        if field_name is not None:
            values_out = [float(val_sum[i]) if val_obs[i] > 0 else None for i in range(n_zones)]
            unit_label = field_name
        elif geom_kind == "LineString":
            values_out = [float(line_len_m[i]) for i in range(n_zones)]
            unit_label = "m"
        else:
            values_out = [float(clipped_area_m2[i]) for i in range(n_zones)]
            unit_label = "m²"
    else:  # stat == "mean"
        if field_name is not None:
            values_out = [float(val_wsum[i] / val_weight[i]) if (val_obs[i] > 0 and val_weight[i] > 0) else None for i in range(n_zones)]
            unit_label = field_name
        elif geom_kind == "LineString":
            values_out = [float(line_len_m[i] / counts[i]) if counts[i] > 0 else None for i in range(n_zones)]
            unit_label = "m"
        else:
            values_out = [float(area_share[i]) if counts[i] > 0 else None for i in range(n_zones)]
            unit_label = "alan payı (0–1)"

    features: list[dict[str, Any]] = []
    valid_nums: list[float] = []
    for i in range(n_zones):
        row = z_frame.iloc[i]
        label = f"{row.get('ilce_src')} · {row.get('mahalle_src')}" if scale == "mahalle" else str(row.get("h3_index"))
        val = ess.clean(values_out[i], 4)
        if val is not None:
            valid_nums.append(float(val))
        props: dict[str, Any] = {
            "unit_id": str(row.get("unit_id")),
            "label": label,
            "zone_area_km2": ess.clean(float(z_areas_m2[i]) / 1e6, 4),
            "feature_count": int(counts[i]),
            "value": val,
        }
        if is_line.any():
            props["line_length_m"] = ess.clean(float(line_len_m[i]), 2)
        if is_poly.any():
            props["clipped_area_m2"] = ess.clean(float(clipped_area_m2[i]), 2)
            props["area_share"] = ess.clean(float(area_share[i]), 4)
        features.append({"type": "Feature", "geometry": wgs84_geoms[i], "properties": props})

    matched_feats = len({fi for bucket in seen_feats for fi in bucket})
    return {
        "type": "FeatureCollection",
        "features": features,
        "properties": {
            "layer_id": meta["id"],
            "layer_name": meta["name"],
            "scale": scale,
            "stat": stat,
            "field": field_name,
            "geometry_type": geom_kind,
            "unit": unit_label,
            "units_total": n_zones,
            "units_with_hits": int(np.sum(counts > 0)),
            "units_with_value": len(valid_nums),
            "matched_features": matched_feats,
            "min": ess.clean(min(valid_nums), 4) if valid_nums else None,
            "max": ess.clean(max(valid_nums), 4) if valid_nums else None,
            "mean": ess.clean(float(np.mean(valid_nums)), 4) if valid_nums else None,
        },
    }


def near_parks_euclid(
    upload_root: Path,
    layer_id: str,
    spatial_stats: Any,
) -> dict[str, Any]:
    """Compute Euclidean EPSG:5253 distance from uploaded point features to nearest park polygon."""
    import geopandas as gpd
    from engine import ext_spatial_stats as ess

    layer_dir, meta = _require_layer_dir(upload_root, layer_id)
    if meta.get("geometry_type") != "Point":
        raise ImporterError("En yakın park mesafesi yalnızca nokta katmanları için hesaplanır.", status_code=422)

    src_5253 = _layer_read(lambda: gpd.read_parquet(layer_dir / "analysis.parquet"))
    if src_5253.crs is None or src_5253.crs.to_epsg() != ANALYSIS_CRS:
        src_5253 = src_5253.to_crs(ANALYSIS_CRS)
    web_fc = _layer_read(lambda: json.loads((layer_dir / "web.geojson").read_text(encoding="utf-8")))

    parks = spatial_stats.parks()
    park_frame = parks["frame"]
    pts = src_5253.geometry.to_numpy()
    idx, dist = parks["tree"].query_nearest(pts, return_distance=True, all_matches=False)

    n = len(pts)
    nearest_dist = np.full(n, np.nan)
    nearest_park_idx = np.full(n, -1, dtype=np.int64)
    nearest_dist[np.asarray(idx[0], dtype=np.int64)] = np.asarray(dist, dtype=float)
    nearest_park_idx[np.asarray(idx[0], dtype=np.int64)] = np.asarray(idx[1], dtype=np.int64)

    features: list[dict[str, Any]] = []
    valid_d: list[float] = []
    for i, feat in enumerate(web_fc.get("features") or []):
        d_val = ess.clean(nearest_dist[i], 1)
        p_idx = int(nearest_park_idx[i])
        p_row = park_frame.iloc[p_idx] if p_idx >= 0 else None
        if d_val is not None:
            valid_d.append(float(d_val))
        props = dict(feat.get("properties") or {})
        props.update({
            "near_park_euclid_m": d_val,
            "nearest_park_id": _clean_scalar(p_row.get("os_id")) if p_row is not None else None,
            "nearest_park_name": _clean_scalar(p_row.get("name_src")) if p_row is not None else None,
            "nearest_park_area_m2": ess.clean(p_row.get("net_area_m2"), 1) if p_row is not None else None,
            "distance_type": "Öklid (EPSG:5253)",
        })
        features.append({"type": "Feature", "id": feat.get("id", i), "geometry": feat.get("geometry"), "properties": props})

    arr = np.asarray(valid_d, dtype=float)
    return {
        "type": "FeatureCollection",
        "features": features,
        "properties": {
            "layer_id": meta["id"],
            "layer_name": meta["name"],
            "distance_label": "Öklid (kuş uçuşu, EPSG:5253)",
            "analysis_crs": "EPSG:5253",
            "count": len(features),
            "valid_count": len(valid_d),
            "min_m": ess.clean(float(np.min(arr)), 1) if len(arr) else None,
            "median_m": ess.clean(float(np.median(arr)), 1) if len(arr) else None,
            "mean_m": ess.clean(float(np.mean(arr)), 1) if len(arr) else None,
            "max_m": ess.clean(float(np.max(arr)), 1) if len(arr) else None,
            "within_300m": int(np.sum(arr <= 300.0)) if len(arr) else 0,
            "within_500m": int(np.sum(arr <= 500.0)) if len(arr) else 0,
            "within_800m": int(np.sum(arr <= 800.0)) if len(arr) else 0,
        },
    }
