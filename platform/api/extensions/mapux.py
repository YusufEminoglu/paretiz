"""mapux — desktop-GIS map tools (attribute table, query, choropleth, coordinates).

Routes (all GET, read-only, under ``/api/v1/ext/mapux``):

* ``/datasets`` — tables the attribute-table / query / thematic tools can open.
* ``/dataset?id=...&bbox=...`` — one table as EPSG:4326 GeoJSON plus typed field
  metadata (label, unit, numeric range, missing count) and a provenance block.
* ``/transform?x=..&y=..&src=4326|5253`` — EPSG:4326 <-> EPSG:5253 (TUREF/TM27)
  point transform with pyproj, used by the go-to-coordinate tool.

Nothing here computes a thesis result: the payloads only re-shape existing local
layers for display, so every response carries ``status="exploratory"``.
"""
from __future__ import annotations

import json
import math
from typing import Any

try:  # route signatures are resolved from module globals (postponed annotations)
    from fastapi import Request
except ImportError:  # pragma: no cover
    Request = Any  # type: ignore[assignment,misc]

#: Main catalog layers offered as tables (``source_*`` manifests are excluded on purpose).
CATALOG_LAYERS = (
    "mahalle", "ilce", "diri_park_bahceler", "park_envanteri", "toplanma_alanlari", "tehlike_indeksi",
    "network_2sfca_250m", "grid_150m", "adalar", "binalar_ibb", "yollar_ibb", "space_syntax_roads",
)
INTERVENTION_KINDS = ("protect", "upgrade", "create", "connect")
CANDIDATE_KINDS = ("create", "upgrade")
INTEL_ID_FIELDS = {
    "mahalle": ["unit_id", "ilce_key", "mahalle_key"],
    "h3": ["unit_id", "h3_index", "fur_overlap_share", "source_250m_cell_count", "green_2sfca_network_available_flag"],
}
INTEL_EXTRA = {"mahalle": ["aday_protect", "aday_upgrade", "aday_connect", "aday_create", "aday_plan_check"], "h3": []}
LAYER_LIMIT = 10000


def _clean(value: Any) -> Any:
    if value is None:
        return None
    try:
        import numpy as np
        if isinstance(value, np.bool_):
            return bool(value)
        if isinstance(value, np.integer):
            return int(value)
        if isinstance(value, np.floating):
            value = float(value)
    except ImportError:  # pragma: no cover
        pass
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return str(value)


def field_metadata(features: list[dict[str, Any]], labels: dict[str, dict[str, str]] | None = None) -> list[dict[str, Any]]:
    """Typed field list: numeric when every non-null value is a real number (bool excluded)."""
    labels = labels or {}
    order: list[str] = []
    seen: set[str] = set()
    for feature in features:
        for key in (feature.get("properties") or {}):
            if key not in seen:
                seen.add(key)
                order.append(key)
    fields = []
    for name in order:
        values = [(feature.get("properties") or {}).get(name) for feature in features]
        present = [value for value in values if value is not None and value != ""]
        numeric = bool(present) and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in present)
        boolean = bool(present) and all(isinstance(value, bool) for value in present)
        meta: dict[str, Any] = {
            "name": name,
            "type": "number" if numeric else "boolean" if boolean else "text",
            "missing": len(values) - len(present),
        }
        if numeric:
            meta["min"] = min(present)
            meta["max"] = max(present)
        else:
            meta["distinct"] = len({str(value) for value in present[:20000]})
        if name in labels:
            meta.update({key: value for key, value in labels[name].items() if key in ("label", "unit")})
        fields.append(meta)
    return fields


def _bbox(text: str | None) -> list[float] | None:
    if not text:
        return None
    try:
        values = [float(part) for part in text.split(",")]
    except ValueError as exc:
        raise ValueError("bbox must be min_lon,min_lat,max_lon,max_lat in EPSG:4326.") from exc
    if len(values) != 4 or values[0] >= values[2] or values[1] >= values[3]:
        raise ValueError("bbox must be min_lon,min_lat,max_lon,max_lat in EPSG:4326.")
    return values


def transform_point(x: float, y: float, src: str) -> dict[str, Any]:
    """EPSG:4326 (lon, lat) <-> EPSG:5253 (E, N) with pyproj, always_xy."""
    if not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError("x and y must be finite numbers.")
    from pyproj import Transformer

    if src == "4326":
        if not (-180 <= x <= 180 and -90 <= y <= 90):
            raise ValueError("EPSG:4326 expects lon in [-180, 180] and lat in [-90, 90].")
        easting, northing = Transformer.from_crs("EPSG:4326", "EPSG:5253", always_xy=True).transform(x, y)
        lon, lat = x, y
    elif src == "5253":
        lon, lat = Transformer.from_crs("EPSG:5253", "EPSG:4326", always_xy=True).transform(x, y)
        easting, northing = x, y
        if not (math.isfinite(lon) and math.isfinite(lat)):
            raise ValueError("Coordinate is outside the EPSG:5253 domain.")
    else:
        raise ValueError("src must be 4326 or 5253.")
    return {"lon": lon, "lat": lat, "easting": easting, "northing": northing}


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException
    from fastapi.responses import Response

    spatial = ctx.spatial
    intel = ctx.paper_intelligence

    def prov(inputs: list[str], method: str) -> dict[str, Any]:
        return ctx.provenance(
            method=method,
            engine="api.extensions.mapux",
            inputs=inputs,
            status="exploratory",
            assumptions=["Görüntüleme amaçlı yeniden biçimlendirme; yeni hesap yoktur.",
                         "Web çıktısı EPSG:4326; mesafe/alan EPSG:5253 kaynak alanlarından okunur."],
        )

    def intel_labels(scale: str) -> dict[str, dict[str, str]]:
        from engine.paper_intelligence import METRIKLER

        return {spec["alan"]: {"label": spec["etiket"], "unit": spec["birim"]} for spec in METRIKLER.get(scale, {}).values()}

    def build_intel(scale: str) -> dict[str, Any]:
        from engine.paper_intelligence import METRIKLER
        from shapely.geometry import mapping

        frame = intel._frame(scale)
        web = frame.to_crs(4326)
        metric_fields = [spec["alan"] for spec in METRIKLER[scale].values()]
        columns = [name for name in INTEL_ID_FIELDS[scale] + metric_fields + INTEL_EXTRA[scale] if name in web.columns]
        columns = list(dict.fromkeys(columns))
        geometry = web.geometry.simplify(0.00001, preserve_topology=True)
        features = []
        for (_, row), geom in zip(web.iterrows(), geometry):
            if geom is None or geom.is_empty:
                continue
            features.append({"type": "Feature", "geometry": mapping(geom),
                             "properties": {name: _clean(row.get(name)) for name in columns}})
        return {
            "type": "FeatureCollection", "features": features,
            "id": f"intel:{scale}", "id_field": "unit_id", "total": len(features), "returned": len(features), "truncated": False,
            "fields": field_metadata(features, intel_labels(scale)),
            "provenance": prov(["data/paper01/manifest.json (SHA-256 izli Makale 01 türevleri)"],
                               f"Makale 01 {scale} göstergelerinin geniş tablo görünümü"),
        }

    def build_intervention(kind: str) -> dict[str, Any]:
        result = intel.interventions(kind, limit=10000)
        features = result.get("features", [])
        total = (result.get("properties") or {}).get("toplam_kayit", len(features))
        return {
            "type": "FeatureCollection", "features": features, "id": f"iv:{kind}", "id_field": "candidate_id",
            "total": total, "returned": len(features), "truncated": len(features) < total,
            "fields": field_metadata(features, {"area_m2": {"label": "Alan", "unit": "m²"}, "length_m": {"label": "Uzunluk", "unit": "m"}}),
            "provenance": prov(["data/paper01/manifest.json (Makale 01 müdahale tipolojisi)"], f"Makale 01 {kind} müdahale adayları tablosu"),
        }

    def build_candidates(kind: str) -> dict[str, Any]:
        result = spatial.candidates(kind, 2000)
        features = (result.get("candidates") or {}).get("features", [])
        return {
            "type": "FeatureCollection", "features": features, "id": f"cand:{kind}", "id_field": "candidate_id",
            "total": len(features), "returned": len(features), "truncated": len(features) >= 2000,
            "fields": field_metadata(features, {"area_m2": {"label": "Alan", "unit": "m²"}}),
            "provenance": prov([f"engine.spatial aday kaynağı ({kind})"], f"{kind} aday geometrileri tablosu"),
        }

    def build_layer(layer_id: str, bbox: str | None) -> dict[str, Any]:
        result = spatial.layer(layer_id, LAYER_LIMIT, bbox, 0)
        features = (result.get("features") or {}).get("features", [])
        id_field = next((name for name in ("unit_id", "candidate_id", "OBJECTID", "id", "fid") if features and name in (features[0].get("properties") or {})), None)
        return {
            "type": "FeatureCollection", "features": features, "id": f"layer:{layer_id}", "id_field": id_field,
            "total": result.get("total", len(features)), "returned": len(features), "truncated": bool(result.get("truncated")),
            "fields": field_metadata(features), "bbox": bbox,
            "provenance": prov([str(result.get("source") or layer_id)], f"Yerel katman tablosu ({layer_id})"),
        }

    @app.get("/api/v1/ext/mapux/datasets")
    def mapux_datasets() -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        try:
            catalog = intel.catalog()
            items.append({"id": "intel:mahalle", "group": "intel", "kind": "polygon", "feature_count": catalog.get("mahalle_sayisi")})
            items.append({"id": "intel:h3", "group": "intel", "kind": "polygon", "feature_count": catalog.get("h3_grid_sayisi")})
            counts = {row.get("kod"): row.get("adet") for row in catalog.get("mudahale_turleri", [])}
            items.extend({"id": f"iv:{kind}", "group": "interventions", "kind": "polygon", "feature_count": counts.get(kind)} for kind in INTERVENTION_KINDS)
        except Exception:  # Paper 01 copy missing: the other tables stay usable.
            pass
        items.extend({"id": f"cand:{kind}", "group": "candidates", "kind": "polygon", "feature_count": None} for kind in CANDIDATE_KINDS)
        try:
            layers = {layer["id"]: layer for layer in spatial.layer_catalog().get("layers", [])}
        except Exception:
            layers = {}
        for layer_id in CATALOG_LAYERS:
            if layer_id in layers:
                layer = layers[layer_id]
                items.append({"id": f"layer:{layer_id}", "group": "layers", "kind": layer.get("kind"), "title": layer.get("title"),
                              "feature_count": layer.get("feature_count"),
                              "viewport": bool((layer.get("feature_count") or 0) > LAYER_LIMIT)})
        return {"datasets": items, "layer_limit": LAYER_LIMIT, "display_crs": "EPSG:4326", "analytical_crs": "EPSG:5253",
                "provenance": prov(["/api/v1/map/layers", "/api/v1/intelligence/catalog"], "mapux tablo kataloğu")}

    @app.get("/api/v1/ext/mapux/dataset")
    def mapux_dataset(request: Request, id: str, bbox: str | None = None) -> Any:
        group, _, key = id.partition(":")
        try:
            if group == "intel" and key in INTEL_ID_FIELDS:
                return ctx.etag_cache.respond(request, f"mapux|intel|{key}", lambda: build_intel(key))
            if group == "iv" and key in INTERVENTION_KINDS:
                return ctx.etag_cache.respond(request, f"mapux|iv|{key}", lambda: build_intervention(key))
            if group == "cand" and key in CANDIDATE_KINDS:
                return ctx.etag_cache.respond(request, f"mapux|cand|{key}", lambda: build_candidates(key))
            if group == "layer" and key in CATALOG_LAYERS:
                box = _bbox(bbox)
                if box is None:
                    return ctx.etag_cache.respond(request, f"mapux|layer|{key}|None", lambda: build_layer(key, None))
                # bbox views are pan-specific: bypass the shared ETag cache so they cannot evict the whole-layer entries
                from api.main import json_safe  # lazy: api.main loads this package inside create_app

                body = json.dumps(json_safe(build_layer(key, ",".join(f"{value:.5f}" for value in box))),
                                  ensure_ascii=False, separators=(",", ":"))  # same serialisation as the ETag path
                return Response(body.encode("utf-8"), media_type="application/json", headers={"Cache-Control": "no-store"})
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:  # SpatialDataUnavailable and friends
            if exc.__class__.__name__ == "SpatialDataUnavailable":
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            raise
        raise HTTPException(status_code=404, detail=f"Bilinmeyen mapux tablosu: {id}")

    @app.get("/api/v1/ext/mapux/transform")
    def mapux_transform(x: float, y: float, src: str = "4326") -> dict[str, Any]:
        try:
            result = transform_point(x, y, src)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ImportError as exc:
            raise HTTPException(status_code=503, detail="pyproj yok") from exc
        return {**result, "src": f"EPSG:{src}", "provenance": prov(["pyproj (PROJ) EPSG:4326/EPSG:5253"], "Nokta koordinat dönüşümü")}
