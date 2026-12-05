"""Cached, read-only GeoJSON projections for PARETİZ map views."""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from functools import lru_cache
from pathlib import Path
from typing import Any


class SpatialDataUnavailable(RuntimeError):
    """Raised when optional spatial dependencies or source data are unavailable."""


class SpatialData:
    """Read-only spatial adapter for the analytical and exploration layers.

    The API always returns a detached EPSG:4326 display copy. Source files are
    never rewritten, and the catalogue deliberately distinguishes local raw
    vectors from optional external basemaps.
    """

    _FILES = {
        "boundary": "a01_fur_boundary.parquet",
        "mahalle": "a01_fur_mahalle.parquet",
        "create": "a10_candidates_create.parquet",
        "upgrade": "a10_candidates_upgrade.parquet",
    }

    _VECTOR_LAYERS = {
        "mahalle": {"title": "Mahalle sınırları", "path": "03_processed/diri/master_mahalle.parquet", "kind": "polygon", "group": "İdari"},
        "ilce": {"title": "İlçe sınırları", "path": "03_processed/diri/master_ilce.parquet", "kind": "polygon", "group": "İdari"},
        "binalar_ibb": {"title": "İBB binaları · ham", "path": "03_processed/diri/building_metrics/b1_building_metrics_final__buildings.parquet", "kind": "polygon", "group": "Yapı ve ulaşım", "height_field": "b_height"},
        "yollar_ibb": {"title": "İBB yolları · ham", "path": "03_processed/diri/roads_ibb_enriched.geojson.gz", "kind": "line", "group": "Yapı ve ulaşım"},
        "space_syntax_roads": {"title": "Space Syntax Yol Segmentleri (PlanX)", "path": "03_processed/diri/road_metrics/b2_road_metrics__road_segments.parquet", "kind": "line", "group": "Analiz"},
        "adalar": {"title": "Ada/parsel blokları", "path": "03_processed/diri/master_ada.parquet", "kind": "polygon", "group": "Mülkiyet"},
        "grid_150m": {"title": "150 m analiz grid'i", "path": "03_processed/diri/hex_grid_150m.geojson", "kind": "polygon", "group": "Analiz"},
        "network_2sfca_250m": {"title": "Denetlenmiş ağ 2SFCA · 250 m grid", "path": "03_processed/climorfa/grid_green_space_2sfca.gpkg", "kind": "polygon", "group": "Park ve erişim"},
        "diri_park_bahceler": {"title": "DİRİ park ve bahçeler", "path": "01_raw/diri/green_spaces.geojson", "kind": "polygon", "group": "Park ve erişim"},
        "park_envanteri": {"title": "Kamusal açık alan envanteri", "path": "02_interim/paper01/a02_open_space_inventory.parquet", "kind": "polygon", "group": "Park ve erişim"},
        "tehlike_indeksi": {"title": "Birleşik kırılganlık indeksi", "path": "03_processed/diri/hex_indices/hex_birlesik_indeks__birlesik_indeks.parquet", "kind": "polygon", "group": "Risk"},
        "toplanma_alanlari": {"title": "Acil durum toplanma alanları · nokta", "path": "03_processed/diri/emergency_access/ip5_emergency_readiness__assembly_areas.parquet", "kind": "point", "group": "Risk"},
    }
    _EXTERNAL_LAYERS: dict[str, dict[str, Any]] = {}

    _VECTOR_SUFFIXES = {".parquet", ".geojson", ".json", ".gpkg", ".shp", ".kml"}
    _FEATURE_COUNTS = {"mahalle": 491, "ilce": 11, "binalar_ibb": 357012, "yollar_ibb": 85635, "space_syntax_roads": 85635, "adalar": 31544, "grid_150m": 51909, "network_2sfca_250m": 16506, "diri_park_bahceler": 7530, "park_envanteri": 3983, "tehlike_indeksi": 15433, "toplanma_alanlari": 662}
    _OVERPASS_SERVERS = ("https://overpass-api.de/api/interpreter", "https://lz4.overpass-api.de/api/interpreter")
    _osm_cache: dict[tuple[str, str, str], tuple[float, dict[str, Any]]] = {}
    _osm_cache_lock = threading.Lock()
    _context_cache: dict[str, dict[str, Any]] = {}
    _context_cache_lock = threading.Lock()

    def __init__(self, thesis_root: Path):
        self.root = thesis_root.resolve()
        self.source_root = (self.root / "03_data_repository" / "02_interim" / "paper01").resolve()
        self._osm_disk_cache_dir = (Path(__file__).resolve().parents[1] / ".local" / "osm_cache").resolve()

    def status(self) -> dict[str, str]:
        try:
            self._geopandas()
            for filename in self._FILES.values():
                self._source(filename)
        except SpatialDataUnavailable as exc:
            return {"status": "unavailable", "detail": str(exc)}
        return {"status": "available", "detail": "Read-only EPSG:5253 source data will be served as EPSG:4326 GeoJSON."}

    def data_health(self) -> dict[str, Any]:
        sources = []
        for layer_id, spec in self._vector_specs().items():
            path = self._data_source(spec["path"])
            sources.append({"layer_id": layer_id, "title": spec["title"], "available": path.is_file(), "bytes": path.stat().st_size if path.is_file() else 0, "source": spec["path"]})
        available = sum(1 for item in sources if item["available"])
        return {"status": "ok" if available == len(sources) else "partial", "available": available, "total": len(sources), "sources": sources, "analytical_crs": "EPSG:5253", "display_crs": "EPSG:4326", "note": "Dosya varlığı denetimidir; geometrik ve bilimsel QA sonuçlarının yerine geçmez."}

    @staticmethod
    def validate_osm_request(kind: str, bbox: str, limit: int = 5000) -> tuple[str, tuple[float, float, float, float], int]:
        if kind not in {"buildings", "roads"}:
            raise ValueError("OSM kind must be buildings or roads.")
        try:
            values = tuple(float(value.strip()) for value in bbox.split(","))
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("bbox must be min_lon,min_lat,max_lon,max_lat.") from exc
        if len(values) != 4 or not all(-180 <= value <= 180 for value in values) or values[0] >= values[2] or values[1] >= values[3]:
            raise ValueError("bbox must be a valid WGS84 extent.")
        if values[2] - values[0] > 0.08 or values[3] - values[1] > 0.08 or (values[2] - values[0]) * (values[3] - values[1]) > 0.0035:
            raise ValueError("OSM live query bbox is limited to 0.08° per side; zoom in before querying.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 20000:
            raise ValueError("limit must be an integer between 1 and 20000.")
        return kind, values, limit

    def bbox_to_epsg5253(self, min_lon: float, min_lat: float, max_lon: float, max_lat: float) -> list[float] | None:
        try:
            geopandas = self._geopandas()
            from shapely.geometry import box
            series = geopandas.GeoSeries([box(min_lon, min_lat, max_lon, max_lat)], crs="EPSG:4326")
            projected = series.to_crs(epsg=5253)
            return [round(float(coord), 2) for coord in projected.total_bounds.tolist()]
        except Exception:
            return None

    def osm_cache_metadata(self) -> dict[str, Any]:
        with self._osm_cache_lock:
            memory_entries = len(self._osm_cache)
        disk_entries = []
        total_bytes = 0
        if self._osm_disk_cache_dir.is_dir():
            for file in self._osm_disk_cache_dir.glob("*.json"):
                if file.is_file():
                    size = file.stat().st_size
                    mtime = file.stat().st_mtime
                    total_bytes += size
                    stem = file.stem
                    parts = stem.split("_", 1)
                    kind = parts[0] if len(parts) > 1 else "unknown"
                    q_hash = parts[1] if len(parts) > 1 else parts[0]
                    disk_entries.append({
                        "hash": q_hash,
                        "kind": kind,
                        "filename": file.name,
                        "size_bytes": size,
                        "cached_at_timestamp": mtime,
                    })
        return {
            "memory_entries": memory_entries,
            "disk_entries_count": len(disk_entries),
            "total_disk_bytes": total_bytes,
            "disk_cache_dir": str(self._osm_disk_cache_dir.relative_to(self.root)) if self._osm_disk_cache_dir.is_relative_to(self.root) else str(self._osm_disk_cache_dir),
            "entries": sorted(disk_entries, key=lambda item: item["cached_at_timestamp"], reverse=True),
        }

    def osm_layer(self, kind: str, bbox: str, limit: int = 5000) -> dict[str, Any]:
        kind, values, limit = self.validate_osm_request(kind, bbox, limit)
        south, west, north, east = values[1], values[0], values[3], values[2]
        if kind == "buildings":
            selector = f'(way["building"]({south},{west},{north},{east});relation["building"]["type"="multipolygon"]({south},{west},{north},{east}););'
        else:
            selector = f'way["highway"]({south},{west},{north},{east});'
        query = f'[out:json][timeout:25];{selector}out tags geom;'
        bbox_str = ",".join(f"{value:.5f}" for value in values)
        cache_key = (kind, bbox_str, str(limit))
        query_hash = hashlib.sha256(f"{kind}:{bbox_str}:{limit}".encode("utf-8")).hexdigest()[:16]
        now = time.time()
        with self._osm_cache_lock:
            cached = self._osm_cache.get(cache_key)
            if cached and now - cached[0] < 600:
                result = dict(cached[1])
                result["cache"] = "hit_memory"
                return result

        disk_file = self._osm_disk_cache_dir / f"{kind}_{query_hash}.json"
        if disk_file.is_file():
            try:
                raw_cached = json.loads(disk_file.read_text(encoding="utf-8"))
                if isinstance(raw_cached, dict) and raw_cached.get("data_status") == "available":
                    with self._osm_cache_lock:
                        self._osm_cache[cache_key] = (now, raw_cached)
                    result = dict(raw_cached)
                    result["cache"] = "hit_disk"
                    return result
            except Exception:
                pass

        raw = None
        last_error = ""
        for endpoint in self._OVERPASS_SERVERS:
            try:
                request = Request(endpoint, data=urlencode({"data": query}).encode("utf-8"), headers={"User-Agent": "PARETİZ/0.2 local research map; contact via project owner", "Accept": "application/json"}, method="POST")
                with urlopen(request, timeout=35) as response:
                    raw = json.loads(response.read().decode("utf-8"))
                break
            except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = str(exc)
        if raw is None:
            raise SpatialDataUnavailable(f"Overpass API erişilemedi: {last_error}")
        elements = raw.get("elements", [])[:limit]
        features = []
        for element in elements:
            element_type = element.get("type", "way")
            shape = None
            if element_type == "way":
                geometry = [[point.get("lon"), point.get("lat")] for point in element.get("geometry", []) if point.get("lon") is not None and point.get("lat") is not None]
                if kind == "buildings" and len(geometry) >= 3:
                    if geometry[0] != geometry[-1]:
                        geometry.append(geometry[0])
                    shape = {"type": "Polygon", "coordinates": [geometry]}
                elif kind == "roads" and len(geometry) >= 2:
                    shape = {"type": "LineString", "coordinates": geometry}
            elif element_type == "relation" and kind == "buildings":
                members = element.get("members", [])
                outers = []
                inners = []
                for member in members:
                    role = member.get("role", "outer")
                    mem_geom = [[point.get("lon"), point.get("lat")] for point in member.get("geometry", []) if point.get("lon") is not None and point.get("lat") is not None]
                    if len(mem_geom) >= 3:
                        if mem_geom[0] != mem_geom[-1]:
                            mem_geom.append(mem_geom[0])
                        if role == "inner":
                            inners.append(mem_geom)
                        else:
                            outers.append(mem_geom)
                if len(outers) == 1:
                    shape = {"type": "Polygon", "coordinates": [outers[0], *inners]}
                elif len(outers) > 1:
                    shape = {"type": "MultiPolygon", "coordinates": [[[outer]] for outer in outers]}
            if shape is None:
                continue
            properties = {"osm_id": element.get("id"), "osm_type": element_type, "osm_version": element.get("version"), "osm_timestamp": element.get("timestamp"), "source": "Overpass API"}
            properties.update(element.get("tags", {}))
            features.append({"type": "Feature", "id": f"{element_type}/{element.get('id')}", "properties": properties, "geometry": shape})

        analytical_bbox = self.bbox_to_epsg5253(*values)
        result = {
            "data_status": "available",
            "kind": kind,
            "source": "Overpass API",
            "attribution": "© OpenStreetMap contributors",
            "bbox": list(values),
            "analytical_bbox_5253": analytical_bbox,
            "query": query,
            "query_hash": query_hash,
            "returned": len(features),
            "total": len(raw.get("elements", [])),
            "truncated": len(raw.get("elements", [])) > limit,
            "cache": "miss",
            "features": {"type": "FeatureCollection", "features": features},
            "note": "Canlı OSM verisi harita bbox'ı için çekildi; analitik EPSG:5253 kaynaklarının yerine geçmez.",
        }
        with self._osm_cache_lock:
            self._osm_cache[cache_key] = (now, result)
        try:
            self._osm_disk_cache_dir.mkdir(parents=True, exist_ok=True)
            disk_file.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
        return result

    @lru_cache(maxsize=1)
    def layer_catalog(self) -> dict[str, Any]:
        """Return the layer switcher contract without loading large vectors."""
        layers = []
        for layer_id, spec in self._vector_specs().items():
            path = self._data_source(spec["path"])
            item = {"id": layer_id, **spec, "available": path.is_file(), "source": str(path.relative_to(self.root)) if path.is_file() else "Kaynak dosya yok", "crs": "EPSG:5253 analytical / EPSG:4326 web"}
            if path.is_file() and layer_id in self._FEATURE_COUNTS:
                item["feature_count"] = self._FEATURE_COUNTS[layer_id]
            layers.append(item)
        return {"layers": layers, "analytical_crs": "EPSG:5253", "display_crs": "EPSG:4326", "note": "Yerel vektörler yalnız okuma amaçlı, ayrı katmanlar halinde sunulur; ham kaynaklar değişmez."}

    def validate_layer_request(self, layer_id: str, limit: int | None) -> int:
        if layer_id not in self._vector_specs():
            raise ValueError("layer_id must identify a local vector layer.")
        if limit is None:
            return 1500
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10000:
            raise ValueError("limit must be an integer between 1 and 10000.")
        return limit

    def layer(self, layer_id: str, limit: int | None = None, bbox: str | None = None, offset: int = 0) -> dict[str, Any]:
        bounded = self.validate_layer_request(layer_id, limit)
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0 or offset > 1_000_000:
            raise ValueError("offset must be an integer between 0 and 1000000.")
        # Keep the cached source in its native CRS and spatially subset it
        # before reprojection. Reprojecting all 357k buildings on every map
        # move made viewport refreshes progressively unusable.
        data = self._load_vector(layer_id)
        values = None
        analytical_bbox = None
        if bbox:
            try:
                values = [float(value.strip()) for value in bbox.split(",")]
                if len(values) != 4 or values[0] >= values[2] or values[1] >= values[3]:
                    raise ValueError
                geopandas = self._geopandas()
                from shapely.geometry import box
                query = geopandas.GeoSeries([box(*values)], crs="EPSG:4326").to_crs(data.crs)
                min_x, min_y, max_x, max_y = query.total_bounds.tolist()
                data = data.cx[min_x:max_x, min_y:max_y]
                analytical_bbox = self.bbox_to_epsg5253(*values)
            except (TypeError, ValueError, IndexError) as exc:
                raise ValueError("bbox must be min_lon,min_lat,max_lon,max_lat in EPSG:4326.") from exc
        total = len(data)
        selection_strategy = "source_order"
        if bbox and total > bounded:
            # A viewport query is not ordinary file pagination. Native source
            # order can cluster the first N records on one side of a dense
            # bbox, leaving the map centre (and especially a newly panned 3D
            # view) empty. Keep pagination deterministic, but prioritise the
            # geometries nearest the requested bbox centre whenever the result
            # must be truncated.
            center_x = (min_x + max_x) / 2.0
            center_y = (min_y + max_y) / 2.0
            geometry_bounds = data.geometry.bounds
            feature_x = (geometry_bounds.minx + geometry_bounds.maxx) / 2.0
            feature_y = (geometry_bounds.miny + geometry_bounds.maxy) / 2.0
            distance_sq = (feature_x - center_x) ** 2 + (feature_y - center_y) ** 2
            data = data.assign(__viewport_distance=distance_sq).sort_values(
                "__viewport_distance", kind="stable"
            ).drop(columns="__viewport_distance")
            selection_strategy = "bbox_center_priority"
        display = data.iloc[offset:offset + bounded]
        fields = [field for field in display.columns if field != display.geometry.name]
        spec = self._vector_specs()[layer_id]
        collection = self._feature_collection(display, fields, 0.000003 if spec["kind"] == "polygon" else 0.00001, all_fields=True)
        res = {
            "data_status": "available",
            "layer_id": layer_id,
            "title": spec["title"],
            "returned": len(collection["features"]),
            "total": total,
            "offset": offset,
            "next_offset": offset + len(collection["features"]) if offset + len(collection["features"]) < total else None,
            "truncated": offset + len(collection["features"]) < total,
            "selection_strategy": selection_strategy,
            "crs": "EPSG:4326",
            "source": spec["path"],
            "fields": fields,
            "features": collection,
            "note": "Bu GeoJSON, ham kaynağın değiştirilmeyen web gösterim kopyasıdır.",
        }
        if bbox and values:
            res["display_bbox_4326"] = values
            res["analytical_bbox_5253"] = analytical_bbox
        return res

    # ------------------------------------------------------------------ MVT
    # Large layers are served as Mapbox Vector Tiles (engine/mvt.py, DİRİ
    # encoder). A detached EPSG:4326 copy with a spatial index is built once
    # per process; tiles are cut on demand and kept in a small LRU.
    TILE_LAYERS = {
        # Buildings: only identity and the extrusion inputs travel in tiles; full
        # attributes stay available through the bbox GeoJSON API on selection.
        "binalar_ibb": {"minzoom": 15, "maxzoom": 16, "fields": ("ID", "b_height", "n_kat")},
        # Roads: lane/width drive the DİRİ lane cartography; below z13 only the
        # arterial hierarchy (rank 1–3) is drawn.
        "yollar_ibb": {"minzoom": 10, "maxzoom": 16, "fields": ("name", "lanes", "road_width_m", "hierarchy_rank", "pavement", "risk_category", "slope_pct_mean_abs", "length_m"),
                       "low_zoom": 13, "low_zoom_filter": ("hierarchy_rank", 3)},
    }
    _tile_cache: "dict[tuple[str, int, int, int], bytes]" = {}
    _tile_order: list = []
    _tile_lock = threading.Lock()

    def tile_catalog(self) -> dict[str, Any]:
        return {"layers": [
            {"id": layer_id, "minzoom": spec["minzoom"], "maxzoom": spec["maxzoom"], "url": f"/api/v1/map/tiles/{layer_id}/{{z}}/{{x}}/{{y}}.pbf",
             "source_layer": layer_id, "feature_count": self._FEATURE_COUNTS.get(layer_id)}
            for layer_id, spec in self.TILE_LAYERS.items()
        ]}

    @lru_cache(maxsize=2)
    def _tile_frame(self, layer_id: str) -> Any:
        spec = self.TILE_LAYERS[layer_id]
        data = self._load_vector(layer_id)
        if spec["fields"] is not None:
            keep = [field for field in spec["fields"] if field in data.columns]
            data = data[keep + [data.geometry.name]]
        if data.crs is not None and data.crs.to_epsg() != 4326:
            data = data.to_crs(epsg=4326)
        data = data[data.geometry.notna() & ~data.geometry.is_empty].reset_index(drop=True)
        data.sindex  # build once
        return data

    def vector_tile(self, layer_id: str, z: int, x: int, y: int) -> bytes:
        from . import mvt

        spec = self.TILE_LAYERS.get(layer_id)
        if spec is None:
            raise ValueError("Unsupported tile layer.")
        if not (0 <= z <= 22) or not (0 <= x < (1 << z)) or not (0 <= y < (1 << z)):
            raise ValueError("Tile coordinates fall outside the XYZ grid.")
        if z < spec["minzoom"]:
            return b""
        if z > spec["maxzoom"]:
            # Overzoomed requests are served by MapLibre from maxzoom tiles; answer empty.
            return b""
        key = (layer_id, z, x, y)
        with self._tile_lock:
            cached = self._tile_cache.get(key)
        if cached is not None:
            return cached
        import shapely

        frame = self._tile_frame(layer_id)
        envelope = mvt.tile_envelope(z, x, y)
        indices = frame.sindex.query(envelope, predicate="intersects")
        if spec.get("low_zoom_filter") and z < spec["low_zoom"] and len(indices):
            column, max_rank = spec["low_zoom_filter"]
            ranks = frame[column].to_numpy()[indices]
            indices = indices[(ranks == ranks) & (ranks <= max_rank)]
        west, south, east, north = mvt.tile_bounds(z, x, y)
        tolerance = (east - west) / mvt.EXTENT * 0.75
        geometries = shapely.intersection(frame.geometry.values[indices], envelope)
        if z < spec["maxzoom"]:
            geometries = shapely.simplify(geometries, tolerance, preserve_topology=True)
        records = frame.drop(columns=frame.geometry.name).iloc[indices].to_dict("records")
        features = []
        for index, geometry, record in zip(indices, geometries, records):
            if geometry is None or geometry.is_empty:
                continue
            properties = {}
            for column, value in record.items():
                if value is None or (isinstance(value, float) and value != value):
                    continue
                if hasattr(value, "item"):
                    value = value.item()
                if isinstance(value, float):
                    value = round(value, 2)
                if isinstance(value, (bool, int, float, str)):
                    properties[column] = value
            features.append((geometry, properties, int(index) + 1))
        body = mvt.encode_tile([mvt.encode_layer(layer_id, features, z, x, y)])
        with self._tile_lock:
            self._tile_cache[key] = body
            self._tile_order.append(key)
            while len(self._tile_order) > 512:
                self._tile_cache.pop(self._tile_order.pop(0), None)
        return body

    def layer_schema(self, layer_id: str) -> dict[str, Any]:
        if layer_id not in self._vector_specs():
            raise ValueError("layer_id must identify a local vector layer.")
        data = self._load_vector(layer_id)
        geometry_name = data.geometry.name
        fields = []
        for field in data.columns:
            if field == geometry_name:
                continue
            fields.append({"name": field, "dtype": str(data[field].dtype), "nulls": int(data[field].isna().sum())})
        return {"layer_id": layer_id, "title": self._vector_specs()[layer_id]["title"], "feature_count": len(data), "geometry_column": geometry_name, "geometry_types": sorted(str(value) for value in data.geometry.geom_type.dropna().unique()), "crs": str(data.crs), "fields": fields, "source": self._vector_specs()[layer_id]["path"]}

    def mahalle_profile(self, unit_id: str) -> dict[str, Any]:
        if not isinstance(unit_id, str) or not unit_id.strip() or len(unit_id) > 180:
            raise ValueError("unit_id must be a non-empty string.")
        data = self._load("mahalle")
        candidates = data[data.get("unit_id", "").astype(str) == unit_id]
        if candidates.empty and "mahalle_key" in data.columns:
            candidates = data[data["mahalle_key"].astype(str).str.casefold() == unit_id.casefold()]
        if candidates.empty:
            raise ValueError("Mahalle bulunamadı.")
        row = candidates.iloc[[0]]
        feature = json.loads(row.to_crs(epsg=4326).to_json())["features"][0]
        return {"data_status": "available", "unit_id": unit_id, "properties": feature.get("properties", {}), "geometry": feature.get("geometry"), "source": "03_data_repository/02_interim/paper01/a01_fur_mahalle.parquet", "analysis_crs": "EPSG:5253", "display_crs": "EPSG:4326", "note": "Mahalle profili gerçek A01 ara ürünündeki alanlardan üretilmiştir; eksik değerler null olarak korunur."}

    def mahalle_context(self, unit_id: str) -> dict[str, Any]:
        """Calculate real local feature counts and measurements inside one mahalle."""
        if not isinstance(unit_id, str) or not unit_id.strip():
            raise ValueError("unit_id must be a non-empty string.")
        with self._context_cache_lock:
            cached = self._context_cache.get(unit_id)
            if cached:
                result = dict(cached)
                result["cache"] = "hit"
                return result

        profile = self.mahalle_profile(unit_id)
        geometry = profile.get("geometry")
        if not geometry:
            raise SpatialDataUnavailable("Mahalle geometrisi bulunamadı.")
        try:
            from shapely.geometry import shape
            boundary = shape(geometry)
            self._geopandas()
        except Exception as exc:
            raise SpatialDataUnavailable(f"Mahalle bağlamı için geometri hazırlanamadı: {exc}") from exc

        counts: dict[str, int | None] = {}
        measurements: dict[str, float | None] = {}
        source_status: dict[str, str] = {}
        for layer_id in ("binalar_ibb", "yollar_ibb", "park_envanteri", "toplanma_alanlari"):
            try:
                data = self._load_vector(layer_id)
                display = data.to_crs(epsg=4326)
                try:
                    indices = display.sindex.query(boundary, predicate="intersects")
                    selected = display.iloc[list(indices)]
                except Exception:
                    selected = display[display.geometry.intersects(boundary)]
                counts[layer_id] = int(len(selected))
                source_status[layer_id] = "available"
                projected = selected.to_crs(epsg=5253)
                if layer_id == "yollar_ibb":
                    measurements["road_length_km"] = float(projected.geometry.length.sum() / 1000) if len(projected) else 0.0
                elif layer_id == "park_envanteri":
                    measurements["open_space_area_m2"] = float(projected.geometry.area.sum()) if len(projected) else 0.0
                elif layer_id == "binalar_ibb" and "b_height" in selected.columns:
                    heights = selected["b_height"].dropna()
                    measurements["building_mean_height_m"] = float(heights.mean()) if len(heights) else None
            except SpatialDataUnavailable as exc:
                counts[layer_id] = None
                source_status[layer_id] = str(exc)
        result = {
            "data_status": "available",
            "unit_id": unit_id,
            "counts": counts,
            "measurements": measurements,
            "source_status": source_status,
            "source": "Yerel vektör katmanları · mahalle geometrisi ile kesişim",
            "analysis_crs": "EPSG:5253",
            "display_crs": "EPSG:4326",
            "cache": "computed",
            "note": "Bağlam ölçümleri ham kaynakları değiştirmeden mahalle sınırı içinde kesişen gerçek vektörlerden hesaplanır.",
        }
        with self._context_cache_lock:
            self._context_cache[unit_id] = result
        return result

    def mahalle_rankings(self, metric: str = "pop_total", limit: int = 10, descending: bool = True) -> dict[str, Any]:
        allowed = {"pop_total", "pop_density_per_km2", "elderly_65_plus_share", "dependent_share", "building_density_per_km2", "building_coverage", "road_slope_pct_mean", "src_assembly_walk_dist_m", "social_aid_per_1000"}
        if metric not in allowed:
            raise ValueError("Unsupported mahalle metric.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer between 1 and 100.")
        data = self._load("mahalle")
        if metric not in data.columns:
            raise SpatialDataUnavailable(f"Metric is missing from mahalle source: {metric}")
        rows = data[[column for column in ("unit_id", "ilce_key", "mahalle_key", metric) if column in data.columns]].dropna(subset=[metric]).sort_values(metric, ascending=not descending).head(limit)
        records = [{"rank": index + 1, "unit_id": str(row.get("unit_id", "")), "ilce": str(row.get("ilce_key", "")), "mahalle": str(row.get("mahalle_key", "")), "metric": metric, "value": float(row[metric])} for index, (_, row) in enumerate(rows.iterrows())]
        return {"data_status": "available", "metric": metric, "descending": descending, "returned": len(records), "rows": records, "source": "03_data_repository/02_interim/paper01/a01_fur_mahalle.parquet", "note": "Sıralama gerçek mahalle alanından üretilmiştir; eksik değerler sıralamaya alınmamıştır."}

    @staticmethod
    def validate_candidate_request(kind: str, limit: int | None) -> int:
        if kind not in {"create", "upgrade"}:
            raise ValueError("kind must be create or upgrade.")
        if limit is None:
            return 500
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 2000:
            raise ValueError("limit must be an integer between 1 and 2000.")
        return limit

    def study_area(self) -> dict[str, Any]:
        fur = self._feature_collection(self._load("boundary"), ["region", "n_ilce", "n_mahalle", "area_km2", "pop_total_2024"], 0.00005)
        mahalle = self._feature_collection(self._load("mahalle"), ["unit_id", "ilce_key", "mahalle_key", "pop_total", "pop_density_per_km2", "pop_is_missing"], 0.00002)
        return {
            "data_status": "available",
            "crs": "EPSG:4326",
            "fur": fur,
            "mahalle": mahalle,
            "mahalle_count": len(mahalle["features"]),
            "note": "Geometry is simplified only in this web presentation copy; analytical source data remain unchanged.",
        }

    def candidates(self, kind: str, limit: int | None) -> dict[str, Any]:
        bounded = self.validate_candidate_request(kind, limit)
        fields = ["candidate_id", "candidate_type", "trigger", "priority_rank", "unit_id", "ilce_key", "area_m2", "insufficiency_rate", "vulnerability_index", "vulnerability_tier", "insufficiency_tier", "plan_verified"]
        collection = self._feature_collection(self._load(kind).head(bounded), fields, 0.00001)
        return {
            "data_status": "available",
            "kind": kind,
            "limit": bounded,
            "returned": len(collection["features"]),
            "crs": "EPSG:4326",
            "candidates": collection,
            "note": "Candidate geometries are preliminary input evidence, not final selected interventions.",
        }

    @lru_cache(maxsize=4)
    def _load(self, key: str) -> Any:
        if key not in self._FILES:
            raise SpatialDataUnavailable("Unsupported spatial source requested.")
        geopandas = self._geopandas()
        path = self._source(self._FILES[key])
        try:
            data = geopandas.read_parquet(path)
        except Exception as exc:
            raise SpatialDataUnavailable(f"Could not read spatial source '{path.name}': {exc}") from exc
        if data.empty or data.crs is None:
            raise SpatialDataUnavailable(f"Spatial source '{path.name}' is empty or has no CRS.")
        return data

    @lru_cache(maxsize=16)
    def _load_vector(self, layer_id: str) -> Any:
        spec = self._vector_specs().get(layer_id)
        if spec is None:
            raise SpatialDataUnavailable("Unsupported vector layer requested.")
        path = self._data_source(spec["path"])
        if not path.is_file():
            raise SpatialDataUnavailable(f"Required spatial source is unavailable: {path.name}")
        try:
            geopandas = self._geopandas()
            if path.name.endswith(".geojson.gz"):
                with gzip.open(path, "rt", encoding="utf-8") as stream:
                    raw = json.load(stream)
                data = geopandas.GeoDataFrame.from_features(raw["features"], crs="EPSG:4326")
            elif path.suffix.lower() in {".geojson", ".json", ".gpkg", ".shp", ".kml"}:
                data = geopandas.read_file(path)
            else:
                data = geopandas.read_parquet(path)
        except Exception as exc:
            raise SpatialDataUnavailable(f"Could not read spatial source '{path.name}': {exc}") from exc
        if data.empty:
            raise SpatialDataUnavailable(f"Spatial source '{path.name}' is empty.")
        if data.crs is None:
            bounds = data.total_bounds
            if len(bounds) == 4 and (bounds[0] > 180 or bounds[1] > 90):
                data = data.set_crs(epsg=5253)
            else:
                data = data.set_crs(epsg=4326)
        return data

    @lru_cache(maxsize=1)
    def _vector_specs(self) -> dict[str, dict[str, Any]]:
        """Include every local vector source while keeping IDs path-safe."""
        specs = dict(self._VECTOR_LAYERS)
        data_root = self.root / "03_data_repository"
        if not data_root.is_dir():
            return specs
        for path in data_root.rglob("*"):
            if not path.is_file() or not (path.suffix.lower() in self._VECTOR_SUFFIXES or path.name.endswith(".geojson.gz")):
                continue
            relative = path.relative_to(data_root).as_posix()
            if any(item["path"] == relative for item in specs.values()):
                continue
            stem = re.sub(r"[^a-z0-9]+", "_", relative.lower()).strip("_")
            layer_id = f"source_{stem}"
            specs[layer_id] = {"title": f"Kaynak · {path.name}", "path": relative, "kind": "line" if any(token in path.name.lower() for token in ("road", "road", "route", "contour", "fay")) else "polygon", "group": "Kaynak arşivi", "discovered": True}
        return specs

    def _feature_collection(self, data: Any, fields: list[str], tolerance_degrees: float, all_fields: bool = False) -> dict[str, Any]:
        available = [field for field in fields if field in data.columns]
        try:
            # This is a detached display copy: reprojection/simplification never writes the parquet source.
            display = data[available + [data.geometry.name]].copy().to_crs(epsg=4326)
            display.geometry = display.geometry.simplify(tolerance_degrees, preserve_topology=True)
            return __import__("json").loads(display.to_json(na="null", drop_id=True))
        except Exception as exc:
            raise SpatialDataUnavailable(f"Could not prepare EPSG:4326 map data: {exc}") from exc

    def _data_source(self, relative_path: str) -> Path:
        path = (self.root / "03_data_repository" / relative_path).resolve()
        data_root = (self.root / "03_data_repository").resolve()
        if data_root not in path.parents:
            raise SpatialDataUnavailable("Unsafe spatial source path.")
        return path

    def _source(self, filename: str) -> Path:
        if Path(filename).name != filename or not filename.endswith(".parquet"):
            raise SpatialDataUnavailable("Unsafe spatial source name.")
        path = (self.source_root / filename).resolve()
        if self.source_root not in path.parents or not path.is_file():
            raise SpatialDataUnavailable(f"Required spatial source is unavailable: {filename}")
        return path

    @staticmethod
    def _geopandas() -> Any:
        try:
            import geopandas
            import pyarrow  # noqa: F401 - GeoParquet requires a parquet engine
        except ImportError as exc:
            raise SpatialDataUnavailable("GeoPandas and pyarrow are required to serve spatial data.") from exc
        return geopandas
