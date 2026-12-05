"""webgis extension: OGC API – Features (read-only), bundle exports and PWA manifest.

Routes (all behind the global ``access_guard`` middleware, so loopback-only or
HTTP Basic exactly like the rest of PARETİZ):

* ``/api/v1/ext/ogc/``                                   landing page
* ``/api/v1/ext/ogc/conformance``                        conformance classes
* ``/api/v1/ext/ogc/collections``                        collection list
* ``/api/v1/ext/ogc/collections/{id}``                   collection metadata
* ``/api/v1/ext/ogc/collections/{id}/items``             GeoJSON (``f=csv`` → CSV); bbox, limit, offset
* ``/api/v1/ext/ogc/collections/{id}/items/{fid}``       one feature
* ``/api/v1/ext/ogc/export/{id}.gpkg|.geojson|.csv``     whole-collection downloads
* ``/api/v1/ext/webgis/manifest.webmanifest`` + ``icon.svg``   PWA manifest (linked by webgis.js)

QGIS: *Layer ▸ Add Layer ▸ Add WFS / OGC API – Features Layer*, URL
``http://127.0.0.1:8765/api/v1/ext/ogc``. GDAL: ``ogrinfo OAPIF:http://…/api/v1/ext/ogc``.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlencode

try:  # FastAPI resolves string annotations against module globals
    from fastapi import Request
except ImportError:  # pragma: no cover
    Request = Any  # type: ignore[misc,assignment]

from engine.final_runs import FinalRunNotFound
from engine.ext_ogc import CONFORMANCE, CRS84, DEFAULT_LIMIT, MAX_LIMIT, CollectionNotFound, FeatureNotFound, OgcCatalog, parse_bbox

BASE = "/api/v1/ext/ogc"
GEOJSON = "application/geo+json"
JSON_MT = "application/json"
GPKG_MT = "application/geopackage+sqlite3"
CSV_MT = "text/csv; charset=utf-8"

ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
<rect width="512" height="512" rx="104" fill="#14756a"/>
<path d="M96 356 L196 236 L268 300 L348 184 L416 356 Z" fill="#e2f2ef" opacity=".92"/>
<circle cx="348" cy="150" r="34" fill="#ef9d80"/>
<path d="M96 388 H416" stroke="#e2f2ef" stroke-width="18" stroke-linecap="round"/>
</svg>"""


def _english(request: Any) -> bool:
    if request.query_params.get("lang") in ("en", "tr"):
        return request.query_params.get("lang") == "en"
    return request.headers.get("accept-language", "").lower().startswith("en")


def _base_url(request: Any) -> str:
    return str(request.base_url).rstrip("/") + BASE


def _error(status: int, code: str, description: str) -> Any:
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=status, content={"code": code, "description": description})


def _json(payload: Any, media_type: str = JSON_MT, headers: dict[str, str] | None = None) -> Any:
    from fastapi.responses import Response

    return Response(json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False), media_type=media_type, headers=headers)


def register(app: Any, ctx: Any) -> None:
    from fastapi.responses import Response

    catalog = OgcCatalog(ctx)
    catalog.app_state = app.state  # analytic engines (robust, equity, standards, notes) are looked up at request time
    app.state.paretiz_ogc_catalog = catalog

    def landing_links(base: str) -> list[dict[str, str]]:
        root = base.rsplit(BASE, 1)[0]
        return [
            {"href": f"{base}/", "rel": "self", "type": JSON_MT, "title": "Landing page"},
            {"href": f"{base}/conformance", "rel": "conformance", "type": JSON_MT, "title": "Conformance"},
            {"href": f"{base}/collections", "rel": "data", "type": JSON_MT, "title": "Collections"},
            {"href": f"{root}/openapi.json", "rel": "service-desc", "type": "application/vnd.oai.openapi+json;version=3.0", "title": "OpenAPI (FastAPI)"},
            {"href": f"{root}/docs", "rel": "service-doc", "type": "text/html", "title": "API docs"},
        ]

    def collection_doc(definition: Any, base: str, english: bool) -> dict[str, Any]:
        cid = definition.id
        doc: dict[str, Any] = {
            "id": cid,
            "title": definition.title_en if english else definition.title,
            "description": definition.description_en if english else definition.description,
            "keywords": definition.keywords,
            "itemType": "feature",
            "crs": [CRS84],
            "storageCrs": CRS84,
            "links": [
                {"href": f"{base}/collections/{cid}", "rel": "self", "type": JSON_MT, "title": "Collection"},
                {"href": f"{base}/collections/{cid}/items", "rel": "items", "type": GEOJSON, "title": "Features (GeoJSON)"},
                {"href": f"{base}/collections/{cid}/items?f=csv", "rel": "items", "type": "text/csv", "title": "Features (CSV)"},
                {"href": f"{base}/export/{cid}.gpkg", "rel": "enclosure", "type": GPKG_MT, "title": "GeoPackage (EPSG:5253 + EPSG:4326)"},
                {"href": f"{base}/collections/{cid}", "rel": "describedby", "type": JSON_MT, "title": "Provenance (collection document)"},
            ],
            "crs_note": "CRS84 web copy; analytic copy EPSG:5253 (TUREF / TM27) in the GeoPackage export.",
            "analytic_crs": "EPSG:5253",
            "run_id": definition.run_id,
        }
        extent = catalog.extent(definition)
        if extent is not None:
            doc["extent"] = {"spatial": {"bbox": [extent], "crs": CRS84}}
        return doc

    def provenance_of(definition: Any) -> dict[str, Any] | None:
        try:
            return definition.provenance()
        except Exception as exc:  # noqa: BLE001 - provenance failure must be visible, not fabricated
            return {"status": "unavailable", "detail": str(exc)}

    def resolve(cid: str) -> Any:
        return catalog.definition(cid)

    @app.get(BASE, include_in_schema=False)
    @app.get(f"{BASE}/")
    def ogc_landing(request: Request) -> Any:
        english = _english(request)
        base = _base_url(request)
        return _json({
            "title": "PARETİZ · OGC API – Features" if not english else "PARETİZ · OGC API – Features",
            "description": ("İzmir FUR park portföyü karar destek katmanları (salt-okunur). Analitik CRS EPSG:5253; yanıtlar CRS84."
                            if not english else "İzmir FUR park-portfolio decision-support layers (read-only). Analytic CRS EPSG:5253; responses in CRS84."),
            "links": landing_links(base),
            "provenance": catalog._exploratory("OGC API – Features sunumu", "engine.ext_ogc", ["PARETİZ salt-okunur adaptörleri"]),
        })

    @app.get(f"{BASE}/conformance")
    def ogc_conformance() -> Any:
        return _json({"conformsTo": CONFORMANCE})

    @app.get(f"{BASE}/collections")
    def ogc_collections(request: Request) -> Any:
        english = _english(request)
        base = _base_url(request)
        catalog.warm_async()
        try:
            collections = [collection_doc(definition, base, english) for definition in catalog.definitions()]
        except RuntimeError as exc:
            return _error(503, "Unavailable", str(exc))
        return _json({
            "links": [{"href": f"{base}/collections", "rel": "self", "type": JSON_MT, "title": "Collections"}],
            "collections": collections,
        })

    @app.get(f"{BASE}/collections/{{cid}}")
    def ogc_collection(cid: str, request: Request) -> Any:
        try:
            definition = resolve(cid)
        except CollectionNotFound:
            return _error(404, "NotFound", f"Koleksiyon yok: {cid}")
        doc = collection_doc(definition, _base_url(request), _english(request))
        doc["provenance"] = provenance_of(definition)
        return _json(doc)

    @app.get(f"{BASE}/collections/{{cid}}/items")
    def ogc_items(cid: str, request: Request, limit: int = DEFAULT_LIMIT, offset: int = 0, bbox: str | None = None,
                  f: str = "json") -> Any:
        params = request.query_params
        try:
            definition = resolve(cid)
        except CollectionNotFound:
            return _error(404, "NotFound", f"Koleksiyon yok: {cid}")
        bbox_crs = params.get("bbox-crs")
        if bbox_crs and bbox_crs not in (CRS84, "CRS84", "EPSG:4326", "http://www.opengis.net/def/crs/EPSG/0/4326"):
            return _error(400, "InvalidParameterValue", "Yalnız CRS84 bbox desteklenir (bbox-crs).")
        if not 1 <= limit <= MAX_LIMIT:
            limit = max(1, min(limit, MAX_LIMIT))  # OGC: out-of-range limit is clamped, not rejected
        if offset < 0:
            return _error(400, "InvalidParameterValue", "offset ≥ 0 olmalıdır.")
        fmt = (f or "json").lower()
        if fmt not in ("json", "geojson", "csv"):
            return _error(400, "InvalidParameterValue", "f yalnız json, geojson veya csv olabilir.")
        try:
            box = parse_bbox(bbox)
        except ValueError as exc:
            return _error(400, "InvalidParameterValue", str(exc))
        try:
            features, matched = catalog.query(cid, box, limit, offset)
        except (RuntimeError, OSError, ValueError, LookupError) as exc:
            return _error(503, "Unavailable", f"Kaynak okunamadı: {exc}")
        prov = provenance_of(definition)
        if fmt == "csv":
            columns = catalog.prepared(cid).columns
            headers = {"Content-Disposition": f'attachment; filename="paretiz-{cid}.csv"', "OGC-NumberMatched": str(matched),
                       "OGC-NumberReturned": str(len(features)), "X-Paretiz-Provenance-Status": str((prov or {}).get("status"))}
            return Response(catalog.to_csv(features, columns), media_type=CSV_MT, headers=headers)
        base = _base_url(request)
        def page_href(new_offset: int, fmt_value: str | None = None) -> str:
            query = {k: v for k, v in params.items() if k not in ("offset", "f")}
            query["limit"] = str(limit)
            query["offset"] = str(new_offset)
            if fmt_value:
                query["f"] = fmt_value
            return f"{base}/collections/{cid}/items?{urlencode(query)}"
        links = [
            {"href": page_href(offset), "rel": "self", "type": GEOJSON, "title": "This page"},
            {"href": page_href(offset, "csv"), "rel": "alternate", "type": "text/csv", "title": "CSV"},
            {"href": f"{base}/collections/{cid}", "rel": "collection", "type": JSON_MT, "title": "Collection"},
        ]
        if offset + len(features) < matched:
            links.append({"href": page_href(offset + len(features)), "rel": "next", "type": GEOJSON, "title": "Next page"})
        if offset > 0:
            links.append({"href": page_href(max(0, offset - limit)), "rel": "prev", "type": GEOJSON, "title": "Previous page"})
        from datetime import datetime, timezone

        return _json({
            "type": "FeatureCollection",
            "timeStamp": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "numberMatched": matched,
            "numberReturned": len(features),
            "features": features,
            "links": links,
            "provenance": prov,
        }, GEOJSON)

    @app.get(f"{BASE}/collections/{{cid}}/items/{{fid:path}}")
    def ogc_item(cid: str, fid: str, request: Request) -> Any:
        try:
            definition = resolve(cid)
            feature = catalog.feature(cid, fid)
        except CollectionNotFound:
            return _error(404, "NotFound", f"Koleksiyon yok: {cid}")
        except FeatureNotFound:
            return _error(404, "NotFound", f"Nesne yok: {fid}")
        except (RuntimeError, OSError, ValueError) as exc:
            return _error(503, "Unavailable", f"Kaynak okunamadı: {exc}")
        base = _base_url(request)
        from urllib.parse import quote

        return _json({
            **feature,
            "links": [
                {"href": f"{base}/collections/{cid}/items/{quote(str(feature['id']), safe='')}", "rel": "self", "type": GEOJSON, "title": "This feature"},
                {"href": f"{base}/collections/{cid}", "rel": "collection", "type": JSON_MT, "title": "Collection"},
            ],
            "provenance": provenance_of(definition),
        }, GEOJSON)

    @app.get(f"{BASE}/export/{{cid}}.gpkg")
    def ogc_export_gpkg(cid: str, bbox: str | None = None) -> Any:
        try:
            definition = resolve(cid)
            box = parse_bbox(bbox)
        except CollectionNotFound:
            return _error(404, "NotFound", f"Koleksiyon yok: {cid}")
        except ValueError as exc:
            return _error(400, "InvalidParameterValue", str(exc))
        prov = provenance_of(definition)
        try:
            data = catalog.to_gpkg(cid, box, json.dumps(prov, ensure_ascii=False, default=str))
        except ImportError as exc:
            return _error(503, "Unavailable", f"GeoPackage yazıcısı yok: {exc}")
        except (RuntimeError, OSError, ValueError) as exc:
            return _error(503, "Unavailable", f"GeoPackage üretilemedi: {exc}")
        return Response(data, media_type=GPKG_MT, headers={"Content-Disposition": f'attachment; filename="paretiz-{cid}.gpkg"',
                                                           "X-Paretiz-Provenance-Status": str((prov or {}).get("status"))})

    @app.get(f"{BASE}/export/{{cid}}.geojson")
    def ogc_export_geojson(cid: str, bbox: str | None = None) -> Any:
        try:
            definition = resolve(cid)
            box = parse_bbox(bbox)
            features, matched = catalog.query(cid, box, 10**9, 0)
        except (CollectionNotFound, FinalRunNotFound):  # unknown collection, or a final run that vanished from the store
            return _error(404, "NotFound", f"Koleksiyon yok: {cid}")
        except ValueError as exc:
            return _error(400, "InvalidParameterValue", str(exc))
        except (RuntimeError, OSError) as exc:
            return _error(503, "Unavailable", f"Kaynak okunamadı: {exc}")
        return _json({"type": "FeatureCollection", "name": cid, "crs_note": "CRS84 (EPSG:4326 lon/lat); analytic copy: EPSG:5253 GeoPackage",
                      "numberMatched": matched, "features": features, "provenance": provenance_of(definition)}, GEOJSON,
                     {"Content-Disposition": f'attachment; filename="paretiz-{cid}.geojson"'})

    @app.get(f"{BASE}/export/{{cid}}.csv")
    def ogc_export_csv(cid: str, bbox: str | None = None) -> Any:
        try:
            resolve(cid)
            box = parse_bbox(bbox)
            features, _ = catalog.query(cid, box, 10**9, 0)
            columns = catalog.prepared(cid).columns
        except (CollectionNotFound, FinalRunNotFound):  # unknown collection, or a final run that vanished from the store
            return _error(404, "NotFound", f"Koleksiyon yok: {cid}")
        except ValueError as exc:
            return _error(400, "InvalidParameterValue", str(exc))
        except (RuntimeError, OSError) as exc:
            return _error(503, "Unavailable", f"Kaynak okunamadı: {exc}")
        return Response(catalog.to_csv(features, columns), media_type=CSV_MT,
                        headers={"Content-Disposition": f'attachment; filename="paretiz-{cid}.csv"'})

    # ---------------------------------------------------------------- PWA
    @app.get("/api/v1/ext/webgis/manifest.webmanifest")
    def webgis_manifest(request: Request) -> Any:
        english = _english(request)
        return _json({
            "name": "PARETİZ · İzmir FUR park portföyü" if not english else "PARETİZ · İzmir FUR park portfolio",
            "short_name": "PARETİZ",
            "description": "Kapasite kısıtlı, ağ tabanlı park portföyü karar destek arayüzü." if not english
            else "Capacity-constrained, network-based park-portfolio decision support.",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#f7f3ec",
            "theme_color": "#14756a",
            "lang": "en" if english else "tr",
            "icons": [
                {"src": "/api/v1/ext/webgis/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"},
                {"src": "/api/v1/ext/webgis/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "maskable"},
            ],
        }, "application/manifest+json")

    @app.get("/api/v1/ext/webgis/icon.svg")
    def webgis_icon() -> Any:
        return Response(ICON_SVG, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/api/v1/ext/webgis/search-index")
    def webgis_search_index() -> Any:
        """Light index for the command palette: ids, names and CRS84 bboxes (no geometry)."""
        def rows(cid: str, keys: list[str]) -> list[dict[str, Any]]:
            try:
                prepared = catalog.prepared(cid)
            except (CollectionNotFound, RuntimeError, OSError, ValueError, LookupError):
                return []
            out = []
            for feature, bounds in zip(prepared.features, prepared.bounds):
                props = feature["properties"]
                box = None if any(v != v for v in bounds) else [round(float(v), 5) for v in bounds]
                out.append({"id": feature["id"], **{k: props.get(k) for k in keys}, "bbox": box})
            return out

        candidates = []
        for kind in ("create", "upgrade", "protect", "connect"):
            for row in rows(f"candidates-{kind}", ["unit_id", "ilce_key"]):
                row["kind"] = kind
                candidates.append(row)
        return _json({"mahalle": rows("mahalle", ["ilce_key", "mahalle_key", "pop_total"]), "candidates": candidates,
                      "provenance": catalog._exploratory("Komut paleti arama dizini", "engine.ext_ogc", ["data/paper01 (mahalle + aday kimlikleri)"])})

    @app.get("/api/v1/ext/webgis/status")
    def webgis_status() -> Any:
        return _json({"collections": [d.id for d in catalog.definitions()], "prepared": [d.id for d in catalog.definitions() if catalog.is_prepared(d.id)],
                      "provenance": catalog._exploratory("OGC katalog durumu", "engine.ext_ogc", ["PARETİZ salt-okunur adaptörleri"])})
