"""Veri Kataloğu / Data Catalogue — searchable inventory of every dataset PARETİZ uses.

Routes under ``/api/v1/ext/catalog``:

* ``status``                 counts per kind and source group, scan timing
* ``items?q=&kind=&group=&sort=&desc=``   searchable list (kind/group accept comma lists)
* ``item/{id}``              detail card: attribution, SHA-256 check, readers, lineage, actions
* ``item/{id}/schema``       fields, types, null shares (sampled for large files, labelled)
* ``catalog.csv``            the (filtered) list as CSV

Read-only; only repository-relative paths are returned. Scan logic lives in :mod:`engine.ext_catalog`.
"""
from __future__ import annotations

from typing import Any

from engine.ext_catalog import KINDS, GROUPS, CatalogItemNotFound, CatalogQueryInvalid, DataCatalog, scrub, scrub_text, search_terms

ASSUMPTIONS_TR = [
    "Katalog salt-okunurdur; kaynak dosyalar değiştirilmez, yalnız depo-göreli yollar gösterilir.",
    "Kayıt sayıları dosya üst verisinden (GeoParquet/GPKG/SHP başlığı, manifestler) okunur; büyük metin dosyalarında şema örneklenir ve örneklem olarak etiketlenir.",
    "DİRİ üzerinden aktarılan katmanlar İBB'ye atfedilir; OSM katmanları © OpenStreetMap katkıcıları (ODbL).",
    "\"Okuyan araçlar\" kaynak kodun durağan taramasıdır (dosya/tablo adı geçişi); çalışma zamanı izlemesi değildir.",
    "Analitik CRS EPSG:5253 (TUREF/TM27), web gösterimi EPSG:4326.",
]
ASSUMPTIONS_EN = [
    "The catalogue is read-only; source files are never modified and only repository-relative paths are shown.",
    "Record counts come from file metadata (GeoParquet/GPKG/SHP headers, manifests); large text files are sampled and labelled as samples.",
    "Layers transferred through DİRİ are credited to İBB; OSM layers © OpenStreetMap contributors (ODbL).",
    "\"Read by\" is a static scan of the source code (file/table name occurrence), not runtime tracing.",
    "Analytic CRS EPSG:5253 (TUREF/TM27), web display EPSG:4326.",
]


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException
    from fastapi.responses import Response

    def routes() -> set[str]:
        return {getattr(r, "path", "") for r in app.router.routes}

    catalog = DataCatalog(
        ctx.thesis_root, ctx.platform_root, spatial=getattr(ctx, "spatial", None), final_runs=getattr(ctx, "final_runs", None),
        ogc_provider=lambda: getattr(app.state, "paretiz_ogc_catalog", None), routes_provider=routes,
    )
    app.state.ext_catalog = catalog

    def prov(method: str) -> dict[str, Any]:
        block = ctx.provenance(method=method, engine="engine.ext_catalog",
                               inputs=["03_data_repository/00_manifests", "03_data_repository/manifests/thesis_final_inputs.json",
                                       "data/paper01/manifest.json", "published/manifest.json", "/api/v1/map/layers", "/api/v1/ext/ogc/collections"],
                               status="exploratory", assumptions=ASSUMPTIONS_TR)
        block["assumptions_en"] = ASSUMPTIONS_EN
        return block

    def guard(fn: Any) -> Any:
        try:
            return scrub(fn())
        except CatalogItemNotFound as exc:
            raise HTTPException(status_code=404, detail=scrub_text(f"Katalogda böyle bir veri seti yok: {exc}")) from exc
        except CatalogQueryInvalid as exc:
            raise HTTPException(status_code=422, detail=scrub_text(exc)) from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=503, detail=scrub_text(f"Katalog okunamadı: {exc}")) from exc

    def check_q(q: str | None) -> None:
        try:
            search_terms(q)
        except CatalogQueryInvalid as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    def check_filters(kind: str | None, group: str | None) -> None:
        bad = [k for k in (kind or "").split(",") if k and k not in KINDS] + [g for g in (group or "").split(",") if g and g not in GROUPS]
        if bad:
            raise HTTPException(status_code=422, detail=f"Bilinmeyen süzgeç: {', '.join(bad)}")

    @app.get("/api/v1/ext/catalog/status")
    def catalog_status() -> dict[str, Any]:
        def build() -> dict[str, Any]:
            items = catalog.all_items()
            return {"status": "available" if items else "empty", **catalog.counts(items), "kinds": list(KINDS), "groups": list(GROUPS),
                    "scan_seconds": catalog.last_scan_s, "analytical_crs": "EPSG:5253", "display_crs": "EPSG:4326",
                    "provenance": prov("Veri kataloğu durumu")}
        return guard(build)

    @app.get("/api/v1/ext/catalog/items")
    def catalog_items(q: str | None = None, kind: str | None = None, group: str | None = None, sort: str = "title", desc: bool = False,
                      limit: int = 1000, offset: int = 0) -> dict[str, Any]:
        check_filters(kind, group)
        check_q(q)
        if not 1 <= limit <= 5000 or offset < 0:
            raise HTTPException(status_code=422, detail="limit 1–5000, offset ≥ 0 olmalı.")

        def build() -> dict[str, Any]:
            rows = catalog.query(q=q, kind=kind, group=group, sort=sort, desc=desc)
            page = rows[offset:offset + limit]
            slim = [{k: v for k, v in row.items() if k not in ("files", "fields_static")} for row in page]
            return {"items": slim, "total": len(rows), "offset": offset, "returned": len(slim), "counts": catalog.counts(rows),
                    "provenance": prov("Veri kataloğu araması")}
        return guard(build)

    @app.get("/api/v1/ext/catalog/item/{item_id}/schema")
    def catalog_item_schema(item_id: str) -> dict[str, Any]:
        return guard(lambda: {**catalog.schema(item_id), "provenance": prov("Veri seti şeması (alanlar, türler, boş payları)")})

    @app.get("/api/v1/ext/catalog/item/{item_id}")
    def catalog_item(item_id: str) -> dict[str, Any]:
        return guard(lambda: {**catalog.detail(item_id), "provenance": prov("Veri seti kartı")})

    @app.get("/api/v1/ext/catalog/catalog.csv")
    def catalog_csv(q: str | None = None, kind: str | None = None, group: str | None = None) -> Any:
        check_filters(kind, group)
        check_q(q)
        try:
            text = catalog.to_csv(catalog.query(q=q, kind=kind, group=group))
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=503, detail=scrub_text(f"Katalog okunamadı: {exc}")) from exc
        return Response(text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="paretiz_veri_katalogu.csv"'})
