"""OGC API – Features (Part 1, core + GeoJSON) catalogue over PARETİZ read-only layers.

The catalogue never computes new analysis. It exposes frames that the
platform's adapters already load (``PaperIntelligenceData``, ``SpatialData``,
published ``paretiz_core`` runs) as OGC collections so QGIS, ArcGIS Pro and
GDAL (``OAPIF:`` driver) can read them directly.

* Analytic copies stay in EPSG:5253; every web response is a detached
  CRS84 (EPSG:4326, lon/lat) copy, as OGC API – Features Part 1 requires.
* Missing values are ``null``; nothing is imputed.
* Provenance: ``exploratory`` for diagnostic layers; a published final run
  reuses that run's own provenance block (``engine.final_runs.detail``).
"""

from __future__ import annotations

import csv
import io
import math
import os
import re
import tempfile
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
CONFORMANCE = [
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core",
    "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/geojson",
]
DEFAULT_LIMIT = 1000
MAX_LIMIT = 10000
ANALYTIC_EPSG = 5253
COORD_DECIMALS = 7  # ~1 cm in lon/lat; keeps payloads compact without changing topology materially
FINAL_LIST_TTL_S = 60.0


FINAL_PREFIX = "final-frequency-"


class CollectionNotFound(LookupError):
    pass


class FeatureNotFound(LookupError):
    pass


@dataclass
class CollectionDef:
    id: str
    title: str
    title_en: str
    description: str
    description_en: str
    id_field: str | None
    fields: list[str]
    loader: Callable[[], Any]  # returns a GeoDataFrame (any CRS)
    provenance: Callable[[], dict[str, Any]]
    keywords: list[str] = field(default_factory=list)
    run_id: str | None = None
    version: Callable[[], str] | None = None       # source digest; a change rebuilds the prepared copy
    extent_hint: Callable[[], Any] | None = None   # cheap GeoDataFrame whose bounds stand in for the extent


@dataclass
class _Prepared:
    features: list[dict[str, Any]]
    index: dict[str, int]
    bounds: Any  # numpy (n, 4) array in CRS84
    extent: list[float] | None
    columns: list[str]
    native: Any  # analytic GeoDataFrame (EPSG:5253)
    built_at: float
    version: str | None = None


def _clean(value: Any) -> Any:
    """JSON-safe scalar; NaN/NaT/inf → None (never fabricated)."""
    if value is None:
        return None
    try:
        import numpy as np

        if isinstance(value, np.generic):
            value = value.item()
    except ImportError:  # pragma: no cover
        pass
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    try:
        import pandas as pd

        if value is pd.NaT:
            return None
        if isinstance(value, pd.Timestamp):
            return value.isoformat()
        if pd.isna(value):
            return None
    except (ImportError, TypeError, ValueError):
        pass
    return str(value)


def parse_bbox(bbox: str | None) -> tuple[float, float, float, float] | None:
    if bbox is None or bbox == "":
        return None
    try:
        values = [float(part) for part in bbox.split(",")]
    except ValueError as exc:
        raise ValueError("bbox must be comma-separated numbers: minLon,minLat,maxLon,maxLat (CRS84).") from exc
    if len(values) == 6:  # 3D bbox: drop the heights
        values = [values[0], values[1], values[3], values[4]]
    if len(values) != 4 or not all(math.isfinite(v) for v in values):
        raise ValueError("bbox must have 4 (or 6) finite numbers.")
    min_x, min_y, max_x, max_y = values
    if min_y > max_y or not (-180 <= min_x <= 180 and -180 <= max_x <= 180 and -90 <= min_y <= 90 and -90 <= max_y <= 90):
        raise ValueError("bbox is outside CRS84 lon/lat ranges or has minLat > maxLat.")
    return min_x, min_y, max_x, max_y


def _csv_cell(value: Any) -> Any:
    """Missing → empty cell; text that a spreadsheet would run as a formula (notes are user text) gets a ' prefix."""
    if value is None:
        return ""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


class OgcCatalog:
    """Builds OGC collections lazily from the shared read-only adapters in ``ctx``."""

    def __init__(self, ctx: Any):
        self.ctx = ctx
        self._prepared: dict[str, _Prepared] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._lock = threading.Lock()
        self._final_cache: tuple[float, list[CollectionDef]] | None = None
        self._explorer = None
        self._extents: dict[str, list[float] | None] = {}
        self._warm_started = False
        self.app_state: Any = getattr(ctx, "app_state", None)  # set by api.extensions.webgis; engines are read at request time

    # ------------------------------------------------------------ provenance
    def _exploratory(self, method: str, engine: str, inputs: list[str], assumptions: list[str] | None = None) -> dict[str, Any]:
        builder = getattr(self.ctx, "provenance", None)
        base_assumptions = ["OGC sunumu salt-okunur web kopyasıdır (CRS84); analitik CRS EPSG:5253.", *(assumptions or [])]
        if callable(builder):
            return builder(method=method, engine=engine, inputs=inputs, status="exploratory", assumptions=base_assumptions)
        return {"method": method, "engine": engine, "inputs": inputs, "assumptions": base_assumptions, "pending_data": [],
                "status": "exploratory", "thesis_result": False}

    # ------------------------------------------------------------ registry
    def _static_defs(self) -> list[CollectionDef]:
        pi = getattr(self.ctx, "paper_intelligence", None)
        spatial = getattr(self.ctx, "spatial", None)
        defs: list[CollectionDef] = []
        if pi is not None:
            from engine.paper_intelligence import METRIKLER, MUDHALE_TURLERI

            mahalle_fields = ["unit_id", "ilce_key", "mahalle_key", "area_km2", "pop_total", "pop_is_missing"]
            mahalle_fields += [spec["alan"] for spec in METRIKLER["mahalle"].values() if spec["alan"] not in mahalle_fields]
            mahalle_fields += ["insufficiency_tier", "critical_hotspot", "aday_protect", "aday_upgrade", "aday_connect", "aday_create", "aday_plan_check"]
            defs.append(CollectionDef(
                id="mahalle", title="Mahalle karar zekâsı", title_en="Neighbourhood decision intelligence",
                description="İzmir FUR mahalleleri: nüfus, ağ 2SFCA, acil durum yetersizliği, kırılganlık ve aday sayıları (Makale 01).",
                description_en="İzmir FUR neighbourhoods: population, network 2SFCA, emergency insufficiency, vulnerability and candidate counts (Paper 01).",
                id_field="unit_id", fields=mahalle_fields, loader=pi._mahalle,
                provenance=lambda: self._exploratory("Makale 01 göstergeleri (ağ 2SFCA, kapasite/tahsis, kırılganlık)", "engine.paper_intelligence", ["data/paper01/a01_fur_mahalle.parquet", "a09_table4_assignment_adequacy_by_mahalle.csv", "a09c_everyday_2sfca_main.csv", "a13_intervention_typology_full_roster.csv"], ["Teşhis katmanıdır; optimizasyon sonucu değildir."]),
                keywords=["mahalle", "neighbourhood", "2SFCA", "vulnerability"],
            ))
            h3_fields = ["unit_id", "h3_index", "h3_resolution", "index_system", "fur_overlap_share", "source_250m_cell_count", "population_2024_dasymetric",
                         "green_2sfca_network_available_flag", "green_2sfca_network_snap_distance_m", "green_2sfca_400m_access_m2_per_person",
                         "green_2sfca_800m_access_m2_per_person", "green_2sfca_1200m_access_m2_per_person", "green_2sfca_800m_accessible_supply_count",
                         "green_2sfca_800m_accessible_supply_area_m2"]
            defs.append(CollectionDef(
                id="h3", title="H3 r9 grid (2SFCA)", title_en="H3 r9 grid (2SFCA)",
                description="11 FUR ilçesini eksiksiz örten gerçek H3 r9 hücreleri; 250 m kaynak gridden centroid ile aktarılmış ağ 2SFCA. Desteksiz hücre null kalır.",
                description_en="True H3 r9 cells covering the 11 FUR districts; network 2SFCA transferred from the audited 250 m grid by centroid. Unsupported cells stay null.",
                id_field="h3_index", fields=h3_fields, loader=pi._h3,
                provenance=lambda: self._exploratory("Gerçek H3 r9 kapsama + Gaussian ağ 2SFCA aktarımı", "engine.paper_intelligence", ["data/paper01/grid_green_space_2sfca.gpkg"], ["H3 hücreleri kırpılmaz; NULL metrik sıfıra çevrilmez."]),
                keywords=["h3", "grid", "2SFCA"],
            ))
            cand_fields = ["candidate_id", "candidate_type", "final_class", "trigger", "priority_rank", "unit_id", "ilce_key", "area_m2", "length_m",
                           "served_pop", "vulnerable_served_pop", "insufficiency_rate", "vulnerability_index", "vulnerability_tier", "insufficiency_tier",
                           "plan_verified", "hazard_soft_share", "evidence_tier", "in_compromise_portfolio", "seeds_selected_in", "solutions_selected_in"]
            en_kind = {"protect": "Protect", "upgrade": "Upgrade", "connect": "Connect", "create": "Create"}
            for kind in ("protect", "upgrade", "connect", "create"):
                note = ("Bağla adayları tanısaldır; ağ maliyeti yeniden hesaplanmadan ana optimizasyona alınmaz."
                        if kind == "connect" else "Aday geometrileri girdi kanıtıdır; seçilmiş müdahale değildir.")
                defs.append(CollectionDef(
                    id=f"candidates-{kind}", title=f"Aday müdahaleler · {MUDHALE_TURLERI[kind]}", title_en=f"Candidate interventions · {en_kind[kind]}",
                    description=f"Makale 01 müdahale tipolojisi ({kind}). {note}",
                    description_en=f"Paper 01 intervention typology ({kind}). " + ("Connect candidates are diagnostic only; not in the main optimisation without recomputing network cost." if kind == "connect" else "Candidate geometries are input evidence, not selected interventions."),
                    id_field="candidate_id", fields=cand_fields, loader=(lambda k=kind: pi._intervention(k)),
                    provenance=(lambda k=kind, n=note: self._exploratory("Makale 01 müdahale tipolojisi", "engine.paper_intelligence", [f"data/paper01/a10_candidates_{k}.parquet", "a13_intervention_typology_full_roster.csv"], [n])),
                    keywords=["candidate", kind],
                ))
        if spatial is not None:
            defs.append(CollectionDef(
                id="parks", title="Kamusal açık alan envanteri", title_en="Public open-space inventory",
                description="Makale 01 kamusal park/açık alan envanteri: brüt/net alan, tehlike payları, gündelik ve acil durum uygunluğu.",
                description_en="Paper 01 public park/open-space inventory: gross/net area, hazard shares, everyday and emergency eligibility.",
                id_field="os_id", fields=[], loader=lambda: spatial._load_vector("park_envanteri"),
                provenance=lambda: self._exploratory("Açık alan envanteri (salt-okunur kopya)", "engine.spatial", ["03_data_repository/02_interim/paper01/a02_open_space_inventory.parquet"]),
                keywords=["park", "green space", "open space"],
            ))
            defs.append(CollectionDef(
                id="diri-parks", title="DİRİ park ve bahçeler", title_en="DİRİ parks and gardens",
                description="DİRİ yeşil alan katmanı (ham kaynak, salt-okunur).",
                description_en="DİRİ green-space layer (raw source, read-only).",
                id_field=None, fields=[], loader=lambda: spatial._load_vector("diri_park_bahceler"),
                provenance=lambda: self._exploratory("DİRİ yeşil alan katmanı (salt-okunur kopya)", "engine.spatial", ["03_data_repository/01_raw/diri/green_spaces.geojson"]),
                keywords=["park", "green space", "DİRİ"],
            ))
        return defs

    def _explorer_instance(self) -> Any:
        if self._explorer is None:
            from engine.run_explorer import RunExplorer

            self._explorer = RunExplorer(self.ctx.final_runs, Path(self.ctx.thesis_root))
        return self._explorer

    def _final_defs(self) -> list[CollectionDef]:
        store = getattr(self.ctx, "final_runs", None)
        if store is None:
            return []
        now = time.monotonic()
        if self._final_cache and now - self._final_cache[0] < FINAL_LIST_TTL_S:
            return self._final_cache[1]
        defs: list[CollectionDef] = []
        try:
            rows = store.summaries()
        except (OSError, ValueError):
            rows = []
        for row in rows:
            ready = bool((row.get("readiness") or {}).get("research_result_ready"))
            if not ready or row.get("superseded") or row.get("load_error"):
                continue
            run_id = row["run_id"]
            title = row.get("title") or run_id
            defs.append(CollectionDef(
                id=f"{FINAL_PREFIX}{run_id}", title=f"Nihai koşu · seçim sıklığı · {title}", title_en=f"Final run · selection frequency · {title}",
                description=f"Yayımlanmış paretiz_core koşusu {run_id}: Pareto portföylerinde aday seçilme sıklığı.",
                description_en=f"Published paretiz_core run {run_id}: candidate selection frequency across Pareto portfolios.",
                id_field="candidate_id", fields=[], loader=(lambda rid=run_id: self._final_frame(rid)),
                provenance=(lambda rid=run_id: self._final_provenance(rid)), keywords=["final run", "pareto", "frequency"], run_id=run_id,
            ))
        self._final_cache = (now, defs)
        self._prune_final({d.id for d in defs})
        return defs

    def _prune_final(self, live_ids: set[str]) -> None:
        """Drop prepared final-frequency collections whose run is no longer in the published listing."""
        with self._lock:
            for store in (self._prepared, self._locks, self._extents):
                for key in [k for k in list(store) if k.startswith(FINAL_PREFIX) and k not in live_ids]:
                    store.pop(key, None)

    def _final_frame(self, run_id: str) -> Any:
        import geopandas as gpd

        run = self.ctx.final_runs.get(run_id)
        payload = self._explorer_instance().frequency_map(run)
        features = (payload.get("sites") or {}).get("features") or []
        frame = gpd.GeoDataFrame.from_features(features, crs=4326) if features else gpd.GeoDataFrame({"candidate_id": []}, geometry=[], crs=4326)
        frame.attrs["input_check"] = payload.get("input_check")
        return frame

    def _final_provenance(self, run_id: str) -> dict[str, Any]:
        from engine.final_runs import detail

        return detail(self.ctx.final_runs.get(run_id))["provenance"]

    def definitions(self) -> list[CollectionDef]:
        return self._static_defs() + self._final_defs() + self._analytic_defs()

    def _analytic_defs(self) -> list[CollectionDef]:
        return _analytic_defs_impl(self)

    def definition(self, collection_id: str) -> CollectionDef:
        for item in self.definitions():
            if item.id == collection_id:
                return item
        raise CollectionNotFound(collection_id)

    # ------------------------------------------------------------ data
    def prepared(self, collection_id: str) -> _Prepared:
        cached = self._prepared.get(collection_id)
        if cached is not None and cached.version is None:
            return cached
        definition = self.definition(collection_id)
        version = definition.version() if definition.version is not None else None
        if cached is not None and cached.version == version:
            return cached
        with self._lock:
            lock = self._locks.setdefault(collection_id, threading.Lock())
        with lock:
            cached = self._prepared.get(collection_id)
            if cached is not None and cached.version == version:
                return cached
            prepared = self._prepare(definition)
            prepared.version = version
            self._prepared[collection_id] = prepared
            self._extents.pop(collection_id, None)
            return prepared

    def _prepare(self, definition: CollectionDef) -> _Prepared:
        import numpy as np
        import shapely
        from shapely.geometry import mapping

        frame = definition.loader()
        if frame.crs is None:
            raise RuntimeError(f"{definition.id}: kaynak CRS tanımsız.")
        geometry_name = frame.geometry.name
        columns = definition.fields or [c for c in frame.columns if c != geometry_name]
        columns = [c for c in dict.fromkeys(columns) if c in frame.columns and c != geometry_name]
        native = frame[columns + [geometry_name]].copy()
        native = native.set_geometry(geometry_name)
        if native.geometry.name != "geometry":
            native = native.rename_geometry("geometry")
        native = native.to_crs(epsg=ANALYTIC_EPSG)
        web = native.to_crs(epsg=4326)
        geoms = shapely.transform(web.geometry.values, lambda xy: np.round(xy, COORD_DECIMALS))
        bounds = shapely.bounds(geoms)
        id_values = (web[definition.id_field].astype(str).tolist() if definition.id_field and definition.id_field in web.columns
                     else [str(i + 1) for i in range(len(web))])
        records = web[columns].astype(object).to_dict(orient="records")
        features: list[dict[str, Any]] = []
        index: dict[str, int] = {}
        for i, (fid, props, geom) in enumerate(zip(id_values, records, geoms)):
            if fid in index:  # duplicate ids: keep them addressable
                fid = f"{fid}~{i + 1}"
            index[fid] = i
            features.append({
                "type": "Feature",
                "id": fid,
                "geometry": None if geom is None or geom.is_empty else mapping(geom),
                "properties": {k: _clean(v) for k, v in props.items()},
            })
        valid = ~np.isnan(bounds).any(axis=1) if len(bounds) else np.array([], dtype=bool)
        extent = None
        if valid.any():
            b = bounds[valid]
            extent = [round(float(b[:, 0].min()), 6), round(float(b[:, 1].min()), 6), round(float(b[:, 2].max()), 6), round(float(b[:, 3].max()), 6)]
        return _Prepared(features, index, bounds, extent, columns, native, time.time())

    def extent(self, definition: CollectionDef) -> list[float] | None:
        """CRS84 bbox without forcing the expensive H3 build when it is not cached yet."""
        prepared = self._prepared.get(definition.id)
        if prepared is not None:
            return prepared.extent
        if definition.id in self._extents:
            return self._extents[definition.id]
        try:
            pi = getattr(self.ctx, "paper_intelligence", None)
            if definition.extent_hint is not None:
                frame, pad = definition.extent_hint(), 0.0
            elif definition.id == "h3" and pi is not None and "h3" not in getattr(pi, "_cache", {}):
                frame, pad = pi._mahalle(), 0.006  # FUR envelope + about one r9 cell edge; refined once H3 is built
            else:
                frame, pad = definition.loader(), 0.0
            import geopandas as gpd
            from shapely.geometry import box

            env = gpd.GeoSeries([box(*frame.total_bounds)], crs=frame.crs).to_crs(epsg=4326).total_bounds
            value = [round(float(env[0]) - pad, 6), round(float(env[1]) - pad, 6), round(float(env[2]) + pad, 6), round(float(env[3]) + pad, 6)]
        except Exception:  # noqa: BLE001 - extent is informative; a missing source yields null, not an error
            value = None
        if definition.id != "h3":
            self._extents[definition.id] = value
        return value

    def warm_async(self) -> None:
        """Prepare every collection once in a low-key daemon thread after the first OGC request.

        GIS clients (QGIS, GDAL) probe each collection's first page right after reading
        /collections; warming keeps that probe from paying the H3 build (~15 s) serially.
        """
        if os.environ.get("PARETIZ_OGC_WARM", "1") == "0":
            return
        with self._lock:
            if self._warm_started:
                return
            self._warm_started = True

        def run() -> None:
            for definition in self.definitions():
                try:
                    self.prepared(definition.id)
                except Exception:  # noqa: BLE001 - a missing source stays unavailable; requests report it
                    continue

        threading.Thread(target=run, name="paretiz-ogc-warm", daemon=True).start()

    def is_prepared(self, collection_id: str) -> bool:
        return collection_id in self._prepared

    def query(self, collection_id: str, bbox: tuple[float, float, float, float] | None, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
        import numpy as np

        prepared = self.prepared(collection_id)
        n = len(prepared.features)
        if bbox is None:
            return prepared.features[offset:offset + limit], n
        min_x, min_y, max_x, max_y = bbox
        b = prepared.bounds
        if not n:
            return [], 0
        if min_x <= max_x:
            x_ok = (b[:, 2] >= min_x) & (b[:, 0] <= max_x)
        else:  # antimeridian-crossing bbox
            x_ok = (b[:, 2] >= min_x) | (b[:, 0] <= max_x)
        mask = x_ok & (b[:, 3] >= min_y) & (b[:, 1] <= max_y)
        mask &= ~np.isnan(b).any(axis=1)
        hits = np.flatnonzero(mask)
        return [prepared.features[i] for i in hits[offset:offset + limit]], int(len(hits))

    def feature(self, collection_id: str, fid: str) -> dict[str, Any]:
        prepared = self.prepared(collection_id)
        position = prepared.index.get(fid)
        if position is None:
            raise FeatureNotFound(fid)
        return prepared.features[position]

    # ------------------------------------------------------------ exports
    @staticmethod
    def to_csv(features: list[dict[str, Any]], columns: list[str]) -> str:
        from shapely.geometry import shape

        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(["fid", *columns, "lon", "lat", "wkt"])
        for feature in features:
            props = feature.get("properties") or {}
            lon = lat = wkt = None
            if feature.get("geometry"):
                geom = shape(feature["geometry"])
                point = geom.representative_point()
                lon, lat, wkt = round(point.x, COORD_DECIMALS), round(point.y, COORD_DECIMALS), geom.wkt
            writer.writerow([feature.get("id"), *[_csv_cell(props.get(c)) for c in columns],
                             "" if lon is None else lon, "" if lat is None else lat, wkt or ""])
        return "﻿" + buffer.getvalue()

    def to_gpkg(self, collection_id: str, bbox: tuple[float, float, float, float] | None, provenance_json: str) -> bytes:
        """Two single-geometry layers: ``<id>_epsg5253`` (analytic) and ``<id>_epsg4326`` (web)."""
        import numpy as np

        prepared = self.prepared(collection_id)
        positions = np.arange(len(prepared.features))
        if bbox is not None:
            b = prepared.bounds
            mask = (b[:, 2] >= bbox[0]) & (b[:, 0] <= bbox[2]) & (b[:, 3] >= bbox[1]) & (b[:, 1] <= bbox[3])
            positions = np.flatnonzero(mask & ~np.isnan(b).any(axis=1))
        native = prepared.native.iloc[positions].copy()
        definition = self.definition(collection_id)
        native.insert(0, "fid_ogc", [prepared.features[i]["id"] for i in positions])
        # Object columns of mixed scalars confuse OGR; normalise to strings where needed.
        for column in native.columns:
            if column == "geometry":
                continue
            if native[column].dtype == object:
                native[column] = native[column].map(_clean)
        base = re.sub(r"[^A-Za-z0-9_]+", "_", collection_id).strip("_").lower()[:48] or "layer"
        metadata = {"PARETIZ_COLLECTION": definition.id, "PARETIZ_TITLE": definition.title, "PARETIZ_PROVENANCE": provenance_json,
                    "PARETIZ_NOTE": "Analitik katman EPSG:5253; web kopyası EPSG:4326. Eksik değerler NULL bırakılmıştır."}
        with tempfile.TemporaryDirectory(prefix="paretiz_gpkg_") as tmp:
            path = Path(tmp) / f"{base}.gpkg"
            native.to_file(path, layer=f"{base}_epsg5253", driver="GPKG", engine="pyogrio", layer_metadata=metadata)
            native.to_crs(epsg=4326).to_file(path, layer=f"{base}_epsg4326", driver="GPKG", engine="pyogrio", append=False, layer_metadata=metadata)
            return path.read_bytes()


# --------------------------------------------------------------------------- analytic layers (N19 "OGC yayını")
CLAIM_TR = "Keşifsel · tez sonucu değil."
CLAIM_EN = "Exploratory · not a thesis result."
STANDARDS_FIELDS = {  # status-quo columns of engine.ext_standards mahalle rows -> published names
    "unit_id": "unit_id", "ilce_key": "ilce_key", "mahalle_key": "mahalle_key", "pop": "pop",
    "park_count_before": "park_count", "park_area_m2_before": "park_area_m2", "m2_per_person_before": "m2_per_person",
    "compliant_mpyy_10_before": "meets_mpyy_10", "compliant_who_9_before": "meets_who_9",
    "walk_5m_share_before": "walk_5m_share", "walk_10m_share_before": "walk_10m_share",
    "euclid_300m_share_before": "euclid_300m_share", "compliant_walk_5m_before": "meets_walk_5m",
    "compliant_walk_10m_before": "meets_walk_10m", "compliant_euclid_300m_before": "meets_euclid_300m",
    "compliant_all_before": "meets_all", "rules_met_before": "rules_met", "rules_evaluated": "rules_evaluated",
}
EQUITY_FIELDS = ["unit_id", "ilce_key", "mahalle_key", "pop", "wpop", "served", "served_share", "mean_time_s", "rule_300s_share"]
ROBUST_FIXED = ["candidate_id", "kind", "district", "unit_id", "class", "base_share", "seed_share", "mean_share",
                "min_share", "max_share", "n_present", "n_above_threshold", "in_base_core"]
NOTE_FIELDS = ["id", "category", "text", "status", "votes", "created_at"]
ROBUST_THRESHOLD = 0.5
EN_MODE = {"gundelik": "daily", "afet": "emergency"}


def _bool_or_none(value: Any) -> Any:
    return None if value is None else bool(value)


def _mahalle_frame_from_rows(sites: Any, rows: dict[str, dict[str, Any]], columns: list[str]) -> Any:
    """Mahalle polygons (presentation copy of a01_fur_mahalle, EPSG:4326) joined to per-unit rows; absent rows stay null."""
    import geopandas as gpd
    from shapely.geometry import shape

    records, geoms = [], []
    for feat in sites.mahalle_fc()["features"]:
        props = feat["properties"]
        unit = str(props.get("unit_id"))
        row = rows.get(unit) or {}
        base = {"unit_id": unit, "ilce_key": props.get("ilce_key"), "mahalle_key": props.get("mahalle_key")}
        records.append({c: (base[c] if c in base else row.get(c)) for c in columns})
        geoms.append(shape(feat["geometry"]) if feat.get("geometry") else None)
    return gpd.GeoDataFrame(records, columns=columns, geometry=geoms, crs=4326)


def _analytic_defs_impl(self: "OgcCatalog") -> list[CollectionDef]:
    """The analytic extension layers, reached through ``app.state`` at request time; absent engines are skipped."""
    state = self.app_state
    if state is None:
        return []
    defs: list[CollectionDef] = []
    robust = getattr(state, "ext_robust", None)
    equity = getattr(state, "ext_equity", None)
    standards = getattr(state, "ext_standards", None)
    sites = getattr(state, "ext_sites", None)
    store = getattr(self.ctx, "final_runs", None)
    try:
        runs = (store.manifest().get("runs") or {}) if store is not None else {}
    except (OSError, ValueError):
        runs = {}

    def mahalle_hint() -> Any:
        return _mahalle_frame_from_rows(sites, {}, ["unit_id"])

    def run_digest(run_id: str | None) -> str:
        if not run_id or store is None:
            return "none"
        try:
            entry = (store.manifest().get("runs") or {}).get(run_id) or {}
        except (OSError, ValueError):
            return "unreadable"
        return str(entry.get("contract_sha256") or "none")

    def assembled_run(mode: str) -> str | None:
        from engine.ext_robust import DEFAULT_ASSEMBLED_RUNS

        preferred = DEFAULT_ASSEMBLED_RUNS.get(mode)
        if preferred in runs:
            return preferred
        matches = sorted(((e.get("published_at", ""), rid) for rid, e in runs.items() if f"assembled_{mode}" in rid.lower()), reverse=True)
        return matches[0][1] if matches else None

    if robust is not None:
        for mode in ("gundelik", "afet"):
            def robust_loader(m: str = mode) -> Any:
                import geopandas as gpd
                from shapely.geometry import Point

                mat = robust.matrix(mode=m, threshold=ROBUST_THRESHOLD)
                keys = [sc["key"] for sc in mat["scenarios"]]
                cols = ROBUST_FIXED + [f"share_{k}" for k in keys]
                records, geoms = [], []
                for row in mat["candidates"]:
                    rec = {c: row.get(c) for c in ROBUST_FIXED}
                    rec["in_base_core"] = _bool_or_none(rec["in_base_core"])
                    rec.update({f"share_{k}": (row.get("shares") or {}).get(k) for k in keys})
                    records.append(rec)
                    lon, lat = row.get("lon"), row.get("lat")
                    geoms.append(Point(lon, lat) if lon is not None and lat is not None else None)
                return gpd.GeoDataFrame(records, columns=cols, geometry=geoms, crs=4326)

            rid = assembled_run(mode)
            defs.append(CollectionDef(
                id=f"robust_{mode}", title=f"Sağlamlık atlası · {mode} · aday seçim payları",
                title_en=f"Robustness atlas · {EN_MODE[mode]} · candidate selection shares",
                description=(f"Birleşik {mode} koşusunun taban ve duyarlılık senaryolarında adayların Pareto cephesinde seçilme payı; "
                             f"sınıf eşiği {ROBUST_THRESHOLD:g} (kararli / kosullu / nadir). Okunamayan senaryo sınıflamaya katılmaz. {CLAIM_TR}"),
                description_en=(f"Share of Pareto-front portfolios selecting each candidate in the assembled {EN_MODE[mode]} run and its sensitivity "
                                f"scenarios; class threshold {ROBUST_THRESHOLD:g}. Unreadable scenarios are left out of the classes. {CLAIM_EN}"),
                id_field="candidate_id", fields=[], loader=robust_loader,
                provenance=(lambda m=mode, r=rid: self._exploratory(
                    f"Sağlamlık atlası OGC kopyası ({m}, eşik {ROBUST_THRESHOLD:g})", "engine.ext_robust",
                    [f"published_run:{r}"] if r else ["published_final_runs"],
                    [CLAIM_TR, "Seçim payları yayımlanmış cephelerden okunur; yeniden optimizasyon yok."])),
                keywords=["robustness", "sağlamlık", mode], run_id=rid,
                version=(lambda r=rid: run_digest(r)), extent_hint=mahalle_hint if sites is not None else None,
            ))

    if equity is not None and sites is not None:
        for mode in ("gundelik", "afet"):
            rid = assembled_run(mode)
            if rid is None:
                continue

            def equity_loader(r: str = rid) -> Any:
                from engine.ext_equity import STATUS_QUO_ID

                rows = {}
                for row in equity.mahalle_rows(r, STATUS_QUO_ID):
                    rows[str(row["unit_id"])] = {
                        "pop": row.get("pop"), "wpop": row.get("wpop"), "served": row.get("served_before"),
                        "served_share": row.get("share_before"), "mean_time_s": row.get("time_before_s"),
                        "rule_300s_share": row.get("rule_before"),
                    }
                return _mahalle_frame_from_rows(sites, rows, EQUITY_FIELDS)

            defs.append(CollectionDef(
                id=f"equity_{mode}_status_quo", title=f"Hakkaniyet · {mode} · mevcut durum (S0000)",
                title_en=f"Equity · {EN_MODE[mode]} · status quo (S0000)",
                description=("Mahalle başına mevcut durum tahsisi (S0000, kapasite kısıtlı): hizmet payı, hizmet alanların ortalama ağ erişim süresi (s) "
                             f"ve tahsis edilen tesise ≤ 300 s yürüme payı (5 dk kuralı vekili). Talep düğümü olmayan mahalle null. {CLAIM_TR}"),
                description_en=("Status-quo allocation per neighbourhood (S0000, capacity constrained): served share, mean network access time of served "
                                f"persons (s) and share within 300 s of the allocated facility (5-minute rule proxy). Units without demand nodes are null. {CLAIM_EN}"),
                id_field="unit_id", fields=EQUITY_FIELDS, loader=equity_loader,
                provenance=(lambda r=rid: self._exploratory(
                    "Hakkaniyet mevcut durum mahalle özeti", "engine.ext_equity",
                    [f"published_run:{r}", "tf_demand_nodes.parquet", "allocations/S0000.parquet (SHA-256 doğrulandı)"], [CLAIM_TR])),
                keywords=["equity", "hakkaniyet", mode, "status quo"], run_id=rid,
                version=(lambda r=rid: run_digest(r)), extent_hint=mahalle_hint,
            ))

    if standards is not None and sites is not None:
        def standards_loader() -> Any:
            res = standards.evaluate(scale="mahalle", include_geometry=False)
            rows = {}
            for row in res["rows"]:
                out = {new: row.get(old) for old, new in STANDARDS_FIELDS.items()}
                for key in [k for k in out if k.startswith("meets_")]:
                    out[key] = _bool_or_none(out[key])
                rows[str(row["unit_id"])] = out
            return _mahalle_frame_from_rows(sites, rows, list(STANDARDS_FIELDS.values()))

        defs.append(CollectionDef(
            id="standards_mahalle", title="Yeşil alan standartları · mahalle · mevcut durum",
            title_en="Green-space standards · neighbourhood · status quo",
            description=("Mevcut gündelik park arzıyla mahalle başına m²/kişi, MPYY 10 m²/kişi ve sık atıf yapılan 9 m²/kişi eşik uyumu, "
                         f"5/10 dk yaya ağı ve Öklid 300 m yakınlık payları. Ağaç verisi gerektiren 3-30-300 bileşenleri yayımlanmaz. {CLAIM_TR}"),
            description_en=("Per-neighbourhood m²/person of the existing daily park supply, compliance with the 10 m²/person spatial-plan threshold and the "
                            f"often-cited 9 m²/person value, 5/10-minute network and Euclidean 300 m proximity shares. {CLAIM_EN}"),
            id_field="unit_id", fields=list(STANDARDS_FIELDS.values()), loader=standards_loader,
            provenance=lambda: self._exploratory("Yeşil alan standartları mevcut durum", "engine.ext_standards", standards.inputs(), [CLAIM_TR]),
            keywords=["standards", "standart", "m2 per person", "proximity"],
            version=lambda: "status_quo", extent_hint=mahalle_hint,
        ))

    if getattr(state, "ext_notes_spatial", None) is not None:
        from engine.ext_notes import NotesStore, default_notes_path

        def notes_path() -> Path:
            override = getattr(state, "ext_notes_path", None)
            return Path(override or default_notes_path(Path(self.ctx.platform_root)))

        def notes_version() -> str:
            try:
                stat = notes_path().stat()
            except OSError:
                return "absent"
            return f"{stat.st_mtime_ns}:{stat.st_size}"

        def notes_loader() -> Any:
            import geopandas as gpd
            from shapely.geometry import shape

            notes, _, _ = NotesStore(notes_path()).state()
            records = [{k: n.get(k) for k in NOTE_FIELDS} for n in notes]  # public fields only: no author, voters, replies
            geoms = [shape(n["geometry"]) if n.get("geometry") else None for n in notes]
            return gpd.GeoDataFrame(records, columns=NOTE_FIELDS, geometry=geoms, crs=4326)

        defs.append(CollectionDef(
            id="notes", title="Plan notları (katılımcı, salt-okunur)", title_en="Plan notes (participatory, read-only)",
            description=f"Haritaya bırakılan plan notlarının güncel hâli; yalnız kamuya açık alanlar (kategori, metin, durum, oy, tarih). {CLAIM_TR}",
            description_en=f"Current state of plan notes left on the map; public fields only (category, text, status, votes, date). {CLAIM_EN}",
            id_field="id", fields=NOTE_FIELDS, loader=notes_loader,
            provenance=lambda: self._exploratory("Plan notları (SHA-256 zincirli olay günlüğünün güncel hâli)", "engine.ext_notes",
                                                 [".local/notes (olay günlüğü)"], [CLAIM_TR, "Yazar ve oy veren kimlikleri yayımlanmaz."]),
            keywords=["notes", "not", "participation"],
            version=notes_version,
        ))
    return defs

