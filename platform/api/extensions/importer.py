"""Veri İçe Aktarma (Data Importer) — /api/v1/ext/importer/* routes.

Session-scoped temporary vector upload (GeoJSON, CSV, zipped Shapefile,
GeoPackage), reprojection to EPSG:5253 + EPSG:4326, mahalle/H3 zonal summaries,
and Euclidean EPSG:5253 nearest-park distances. All payloads are exploratory and
carry a provenance block; missing values stay ``null``.
"""
from __future__ import annotations

import re
import threading
import time
from typing import Any
from urllib.parse import unquote

try:  # route annotations resolved from module globals
    from fastapi import Request
except ImportError:  # pragma: no cover
    Request = Any  # type: ignore[assignment,misc]

from engine import ext_importer as ei
from engine import ext_spatial_stats as ess

_BOUNDARY_RE = re.compile(r'boundary=(?:"([^"]+)"|([^;\s]+))', re.IGNORECASE)
_NAME_RE = re.compile(r'\bname="([^"]*)"', re.IGNORECASE)
_FILENAME_RE = re.compile(r'\bfilename="([^"]*)"', re.IGNORECASE)
_FILENAME_STAR_RE = re.compile(r"\bfilename\*=([^';\s]+)'[^']*'([^;\r\n]+)", re.IGNORECASE)

ASSUMPTIONS_BASE = [
    "Yüklenen katmanlar geçici oturum deposunda (.local/uploads) tutulur ve 24 saat sonra otomatik silinir; tez veri deposuna yazılmaz.",
    "Analiz projeksiyonu EPSG:5253 (TUREF / TM27), web gösterim projeksiyonu EPSG:4326'dır.",
    "Keşifsel araçtır; tez optimizasyon sonucu değildir ve eksik değerler 'Veri yok' (null) olarak korunur.",
]


def parse_multipart_body(content_type: str, body: bytes) -> tuple[dict[str, str], dict[str, tuple[str, bytes]]]:
    """Parse RFC 7578 ``multipart/form-data`` bytes without requiring ``python-multipart``."""
    if not content_type or "multipart/form-data" not in content_type.lower():
        raise ei.ImporterError("İstek multipart/form-data biçiminde olmalıdır.", status_code=422)
    match = _BOUNDARY_RE.search(content_type)
    if not match:
        raise ei.ImporterError("multipart sınırı (boundary) bulunamadı.", status_code=422)
    boundary = (match.group(1) or match.group(2)).encode("latin-1")
    delimiter = b"--" + boundary
    chunks = body.split(delimiter)
    if len(chunks) < 2:
        raise ei.ImporterError("Geçersiz multipart gövdesi.", status_code=422)

    fields: dict[str, str] = {}
    files: dict[str, tuple[str, bytes]] = {}
    for raw_part in chunks[1:]:
        if raw_part.startswith(b"--"):
            break
        if raw_part.startswith(b"\r\n"):
            part = raw_part[2:]
        elif raw_part.startswith(b"\n"):
            part = raw_part[1:]
        else:
            part = raw_part

        if b"\r\n\r\n" in part:
            header_bytes, payload = part.split(b"\r\n\r\n", 1)
            if payload.endswith(b"\r\n"):
                payload = payload[:-2]
        elif b"\n\n" in part:
            header_bytes, payload = part.split(b"\n\n", 1)
            if payload.endswith(b"\n"):
                payload = payload[:-1]
        else:
            continue

        header_text = header_bytes.decode("latin-1", errors="replace")
        disp_line = ""
        for line in header_text.splitlines():
            if line.lower().startswith("content-disposition:"):
                disp_line = line
                break
        if not disp_line:
            continue
        name_m = _NAME_RE.search(disp_line)
        if not name_m:
            continue
        field_name = name_m.group(1)

        star_m = _FILENAME_STAR_RE.search(disp_line)
        fn_m = _FILENAME_RE.search(disp_line)
        if star_m:
            filename = unquote(star_m.group(2))
            files[field_name] = (filename, payload)
        elif fn_m:
            files[field_name] = (fn_m.group(1), payload)
        else:
            fields[field_name] = payload.decode("utf-8", errors="replace")
    return fields, files


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException, Query
    from starlette.concurrency import run_in_threadpool

    from engine.spatial import SpatialDataUnavailable

    geom_cache: dict[str, list[dict[str, Any]]] = {}
    geom_lock = threading.Lock()

    def upload_root():
        return ei.resolve_upload_root(ctx.platform_root)

    # Auto-expire stale session uploads on startup
    ei.purge_expired(upload_root())

    def get_spatial_stats():
        stats = getattr(app.state, "ext_spatial_stats", None)
        if stats is None:
            stats = ess.SpatialStatsData(ctx.spatial, ctx.paper_intelligence)
            app.state.ext_spatial_stats = stats
        return stats

    def unit_geoms(scale: str) -> list[dict[str, Any]]:
        with geom_lock:
            if scale not in geom_cache:
                stats = get_spatial_stats()
                frame = stats.mahalle()["frame"] if scale == "mahalle" else stats.h3()
                geom_cache[scale] = ess._frame_to_wgs84_geoms(frame, simplify_m=6.0 if scale == "mahalle" else 0.0)
            return geom_cache[scale]

    def prov(method: str, inputs: list[str], extra: list[str] | None = None) -> dict[str, Any]:
        return ctx.provenance(
            method=method,
            engine="engine.ext_importer",
            inputs=inputs,
            status="exploratory",
            assumptions=ASSUMPTIONS_BASE + (extra or []),
        )

    def handle_error(exc: Exception) -> None:
        if isinstance(exc, ei.ImporterError):
            detail: Any = exc.detail if not exc.extra else {"message": exc.detail, **exc.extra}
            raise HTTPException(status_code=exc.status_code, detail=detail) from exc
        if isinstance(exc, ValueError):
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if isinstance(exc, (RuntimeError, SpatialDataUnavailable, ImportError)):
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        raise exc

    # ------------------------------------------------------------------
    @app.post("/api/v1/ext/importer/upload")
    async def importer_upload(request: Request) -> dict[str, Any]:
        started = time.perf_counter()
        max_bytes = int(ei.MAX_UPLOAD_BYTES)
        # Allow multipart wrapper overhead while still rejecting huge streams before buffering
        stream_cap = max_bytes + 1024 * 1024
        cl_header = request.headers.get("content-length")
        if cl_header:
            try:
                if int(cl_header) > stream_cap:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Dosya boyutu sınırı ({max_bytes // (1024 * 1024) or 1} MB / {max_bytes} B) aşıldı.",
                    )
            except ValueError:
                pass

        buf = bytearray()
        async for chunk in request.stream():
            buf.extend(chunk)
            if len(buf) > stream_cap:
                raise HTTPException(
                    status_code=413,
                    detail=f"Dosya boyutu sınırı ({max_bytes} bayt) aşıldı.",
                )

        try:
            fields, files = await run_in_threadpool(parse_multipart_body, request.headers.get("content-type", ""), bytes(buf))
            if "file" not in files:
                raise ei.ImporterError("Yüklenecek 'file' alanı bulunamadı.", status_code=422)
            filename, file_bytes = files["file"]
            meta = await run_in_threadpool(
                ei.ingest_upload,
                filename=filename,
                raw_bytes=file_bytes,
                upload_root=upload_root(),
                name=fields.get("name"),
                crs=fields.get("crs"),
                lon_col=fields.get("lon_col") or fields.get("x_col"),
                lat_col=fields.get("lat_col") or fields.get("y_col"),
                layer=fields.get("layer"),
            )
        except Exception as exc:  # noqa: BLE001
            handle_error(exc)

        return {
            "layer": meta,
            "timing_ms": round((time.perf_counter() - started) * 1000, 1),
            "provenance": prov("Kullanıcı vektör katmanı yükleme ve EPSG:5253 dönüşümü", [meta["filename"]]),
        }

    # ------------------------------------------------------------------
    @app.get("/api/v1/ext/importer/layers")
    def importer_layers() -> dict[str, Any]:
        layers = ei.list_layers(upload_root())
        return {
            "layers": layers,
            "max_upload_bytes": ei.MAX_UPLOAD_BYTES,
            "max_features": ei.MAX_FEATURES,
            "ttl_hours": round(ei.TTL_SECONDS / 3600, 1),
            "analysis_crs": "EPSG:5253",
            "display_crs": "EPSG:4326",
            "provenance": prov("Oturum yükleme kataloğu", [".local/uploads"]),
        }

    # ------------------------------------------------------------------
    @app.get("/api/v1/ext/importer/layer/{layer_id}.geojson")
    def importer_layer_geojson(layer_id: str, bbox: str | None = Query(None)) -> dict[str, Any]:
        try:
            fc = ei.get_geojson(upload_root(), layer_id, bbox=bbox)
        except Exception as exc:  # noqa: BLE001
            handle_error(exc)
        return {
            **fc,
            "provenance": prov("Yüklenen katman EPSG:4326 GeoJSON görünümü", [f"upload:{layer_id}"]),
        }

    # ------------------------------------------------------------------
    @app.get("/api/v1/ext/importer/layer/{layer_id}/schema")
    def importer_layer_schema(layer_id: str) -> dict[str, Any]:
        try:
            schema = ei.get_schema(upload_root(), layer_id)
        except Exception as exc:  # noqa: BLE001
            handle_error(exc)
        return {
            **schema,
            "provenance": prov("Yüklenen katman şeması ve öznitelik önizlemesi", [f"upload:{layer_id}"]),
        }

    # ------------------------------------------------------------------
    @app.delete("/api/v1/ext/importer/layer/{layer_id}")
    def importer_layer_delete(layer_id: str) -> dict[str, Any]:
        try:
            res = ei.delete_layer(upload_root(), layer_id)
        except Exception as exc:  # noqa: BLE001
            handle_error(exc)
        return {
            **res,
            "provenance": prov("Yüklenen katman silindi", [f"upload:{layer_id}"]),
        }

    # ------------------------------------------------------------------
    @app.get("/api/v1/ext/importer/layer/{layer_id}/zonal")
    def importer_layer_zonal(
        layer_id: str,
        scale: str = Query("mahalle"),
        field: str | None = Query(None),
        stat: str = Query("count"),
    ) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            stats = get_spatial_stats()
            wgs84_geoms = unit_geoms(scale) if scale in {"mahalle", "h3"} else None
            fc = ei.zonal_summary(
                upload_root(),
                layer_id,
                stats,
                scale=scale,
                field=field,
                stat=stat,
                zone_geoms_wgs84=wgs84_geoms,
            )
        except Exception as exc:  # noqa: BLE001
            handle_error(exc)
        return {
            **fc,
            "timing_ms": round((time.perf_counter() - started) * 1000, 1),
            "provenance": prov(
                "Yüklenen katman için EPSG:5253 bölgesel özet (spatial join / kırpma)",
                [f"upload:{layer_id}", ess.MAHALLE_SOURCE if scale == "mahalle" else "H3 r9 (engine.paper_intelligence)"],
                [
                    "Noktalar bölge sınırları içinde sayılır (sınır üzerindeki noktalar çift sayılmaz).",
                    "Çizgiler bölge poligonlarıyla kırpılır ve metrik uzunluk (EPSG:5253) hesaplanır.",
                    "Çokgenler bölgeyle kesiştirilir ve gerçek kesişim alanı payı (0–1) hesaplanır.",
                ],
            ),
        }

    # ------------------------------------------------------------------
    @app.get("/api/v1/ext/importer/layer/{layer_id}/near-parks")
    def importer_layer_near_parks(layer_id: str) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            stats = get_spatial_stats()
            fc = ei.near_parks_euclid(upload_root(), layer_id, stats)
        except Exception as exc:  # noqa: BLE001
            handle_error(exc)
        return {
            **fc,
            "timing_ms": round((time.perf_counter() - started) * 1000, 1),
            "provenance": prov(
                "En yakın kamusal parka Öklid mesafesi (EPSG:5253)",
                [f"upload:{layer_id}", ess.PARK_SOURCE],
                [
                    "Öklid (kuş uçuşu) mesafesi park poligon sınırına düz çizgi uzaklığıdır (EPSG:5253); yol ağı engellerini ve eğimi dikkate almaz.",
                    "Yalnız kamusal açık alan envanterindeki gündelik arz (is_everyday_supply) parkları kullanılır.",
                ],
            ),
        }
