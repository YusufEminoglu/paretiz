"""Mekânsal Analiz Araç Kutusu — /api/v1/ext/spatial/* routes.

Zonal summary, Gi*/LISA hot spots, nearest-park gaps and service-area band
coverage over the real local layers. Computation lives in
``engine.ext_spatial_stats``; every payload carries an exploratory provenance
block and keeps missing values as ``null``.
"""
from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict
from typing import Any

import numpy as np

from engine import ext_spatial_stats as ess
from engine.paper_intelligence import METRIKLER

LISA_CODES = {0: "ns", 1: "HH", 2: "LH", 3: "LL", 4: "HL"}
HOTSPOT_SCALES = ("mahalle", "h3")
HOT_CACHE_MAX = 12
HOT_CACHE_MAX_H3 = 4  # each h3 result is ~30k features


def parse_band_minutes(band: Any) -> float:
    """Validate one service-area band's ``interval_min``; malformed input raises ValueError (-> 422)."""
    if not isinstance(band, dict):
        raise ValueError("Her servis alanı bandı bir JSON nesnesi olmalıdır.")
    raw = band.get("interval_min")
    if raw is None or isinstance(raw, bool):
        raise ValueError("interval_min 0–30 dakika olmalıdır.")
    try:
        minutes = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("interval_min 0–30 dakika olmalıdır.") from exc
    if not math.isfinite(minutes) or not 0 < minutes <= 30:
        raise ValueError("interval_min 0–30 dakika olmalıdır.")
    return minutes


def _label(frame: Any, scale: str, i: int) -> str:
    row = frame.iloc[i]
    if scale == "mahalle":
        return f"{row.get('ilce_src')} · {row.get('mahalle_src')}"
    return str(row.get("h3_index"))


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException, Query

    from engine.spatial import SpatialDataUnavailable

    data = ess.SpatialStatsData(ctx.spatial, ctx.paper_intelligence)
    app.state.ext_spatial_stats = data
    geom_cache: dict[str, list[dict[str, Any]]] = {}
    geom_lock = threading.Lock()
    hot_cache: "OrderedDict[tuple, dict[str, Any]]" = OrderedDict()
    hot_lock = threading.Lock()

    def prov(method: str, inputs: list[str], assumptions: list[str], pending: list[str] | None = None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_spatial_stats", inputs=inputs, status="exploratory",
                              assumptions=assumptions, pending_data=pending or [])

    def unit_geoms(scale: str) -> list[dict[str, Any]]:
        with geom_lock:
            if scale not in geom_cache:
                frame = data.mahalle()["frame"] if scale == "mahalle" else data.h3()
                geom_cache[scale] = ess._frame_to_wgs84_geoms(frame, simplify_m=6.0 if scale == "mahalle" else 0.0)
            return geom_cache[scale]

    def fail(exc: Exception) -> None:
        if isinstance(exc, ValueError):
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if isinstance(exc, (RuntimeError, SpatialDataUnavailable, ImportError)):
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        raise exc

    # ------------------------------------------------------------------
    @app.get("/api/v1/ext/spatial/catalog")
    def ext_spatial_catalog() -> dict[str, Any]:
        data.warm()
        metrics = {
            scale: [{"key": key, "field": spec["alan"], "label_tr": spec["etiket"], "unit": spec["birim"]}
                    for key, spec in METRIKLER[scale].items()]
            for scale in HOTSPOT_SCALES
        }
        return {
            "scales": list(HOTSPOT_SCALES),
            "metrics": metrics,
            "permutations": list(ess.PERMUTATION_CHOICES),
            "gap_thresholds_m": list(ess.GAP_THRESHOLDS_M),
            "warm_state": dict(data.warm_state),
            "analysis_crs": "EPSG:5253",
            "display_crs": "EPSG:4326",
            "provenance": prov("Araç kutusu kataloğu", [ess.MAHALLE_SOURCE, ess.GRID_SOURCE], ["Katalog yalnız kullanılabilir metrikleri listeler."]),
        }

    # ------------------------------------------------------------------
    @app.post("/api/v1/ext/spatial/zonal")
    def ext_spatial_zonal(payload: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            if not isinstance(payload, dict):
                raise ValueError("JSON nesnesi gerekli.")
            geometry = payload.get("geometry")
            radius = payload.get("radius_m")
            zone_geom = ess.geojson_to_5253(geometry)
            mode = "polygon"
            if zone_geom.geom_type == "Point":
                radius = float(radius if radius is not None else 500)
                if not 25 <= radius <= 5000:
                    raise ValueError("Tampon yarıçapı 25–5000 m aralığında olmalıdır.")
                zone_geom = zone_geom.buffer(radius, quad_segs=32)
                mode = "buffer"
            elif zone_geom.geom_type not in {"Polygon", "MultiPolygon"}:
                raise ValueError("Çokgen veya nokta geometrisi gerekli.")
            if zone_geom.area / 1e6 > ess.MAX_ZONE_AREA_KM2:
                raise ValueError(f"Bölge {ess.MAX_ZONE_AREA_KM2:.0f} km² sınırını aşıyor; daha küçük bir alan çizin.")
            if zone_geom.area <= 1.0:
                raise ValueError("Bölge alanı çok küçük.")
            metrics = data.zone_metrics(zone_geom)
            reference = data.reference_metrics()
        except Exception as exc:  # noqa: BLE001
            fail(exc)
        out = {k: (ess.clean(v, 6) if not isinstance(v, (list, dict)) else v) for k, v in metrics.items() if k != "metrics"}
        out["metrics"] = {k: ess.clean(v, 6) for k, v in metrics["metrics"].items()}
        out["reference"] = {k: ess.clean(v, 6) for k, v in reference.items()}
        return {
            "mode": mode,
            "radius_m": ess.clean(radius) if mode == "buffer" else None,
            "zone": {"type": "Feature", "properties": {"mode": mode}, "geometry": ess.to_wgs84_mapping(zone_geom)},
            "summary": out,
            "timing_ms": round((time.perf_counter() - started) * 1000, 1),
            "provenance": prov(
                "Alan-ağırlıklı bölgesel özet (EPSG:5253 kesişim)",
                [ess.GRID_SOURCE, ess.MAHALLE_SOURCE, ess.PARK_SOURCE, ess.BUILDING_SOURCE, ess.CANDIDATE_SOURCE],
                [
                    "Nüfus: 250 m dasimetrik grid hücreleri bölgeyle kesişim alanı payıyla bölüştürülür (hücre içi homojen yoğunluk varsayımı); mahalle nüfusu aynı yöntemle çapraz kontrol olarak verilir.",
                    "Park alanı: kamusal açık alan envanterinde gündelik arz (is_everyday_supply) poligonlarının bölge içinde kalan kırpılmış alanı.",
                    "Bina sayısı ve taban alanı: ağırlık merkezi bölge içinde kalan İBB binaları (b_area).",
                    "Adaylar: yüzey noktası bölge içinde kalan Oluştur/İyileştir adayları.",
                    "Erişim/ihtiyaç ortalamaları bölüştürülmüş nüfusla ağırlıklıdır; değeri olmayan birimler dışarıda kalır.",
                    "Tampon EPSG:5253'te metrik olarak üretilir.",
                ],
            ),
        }

    # ------------------------------------------------------------------
    @app.get("/api/v1/ext/spatial/hotspot")
    def ext_spatial_hotspot(
        scale: str = Query("mahalle"),
        metric: str = Query("ag_2sfca"),
        weights: str = Query("queen"),
        k: int = Query(8, ge=2, le=24),
        permutations: int = Query(199),
        seed: int = Query(42, ge=0, le=2**31 - 1),
    ) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            if scale not in HOTSPOT_SCALES:
                raise ValueError("Ölçek 'mahalle' veya 'h3' olmalıdır.")
            if metric not in METRIKLER[scale]:
                raise ValueError(f"'{metric}' metriği {scale} ölçeğinde tanımlı değil.")
            if permutations not in ess.PERMUTATION_CHOICES:
                raise ValueError("Permütasyon sayısı 99, 199 veya 499 olmalıdır.")
            if weights not in {"queen", "knn"}:
                raise ValueError("Ağırlık 'queen' veya 'knn' olmalıdır.")
            key = (scale, metric, weights, k if weights == "knn" else 0, permutations, seed)
            with hot_lock:
                hit = hot_cache.get(key)
                if hit is not None:
                    hot_cache.move_to_end(key)
            if hit is not None:
                cached = dict(hit)
                cached["timing_ms"] = round((time.perf_counter() - started) * 1000, 1)
                cached["cached"] = True
                return cached
            spec = METRIKLER[scale][metric]
            res = data.hotspot(scale, metric, weights=weights, k=k, permutations=permutations, seed=seed, metric_field=spec["alan"])
            geoms = unit_geoms(scale)
            full_frame = data.mahalle()["frame"] if scale == "mahalle" else data.h3()
        except Exception as exc:  # noqa: BLE001
            fail(exc)
        st, frame, positions = res["stats"], res["frame"], res["positions"]
        features, scatter = [], []
        for i in range(len(frame)):
            q = int(st["lisa_q"][i])
            props = {
                "unit_id": str(frame.iloc[i].get("unit_id")),
                "label": _label(frame, scale, i),
                "value": ess.clean(res["y"][i], 6),
                "z": ess.clean(st["z_std"][i], 4),
                "lag": ess.clean(st["lag_z"][i], 4),
                "lisa_I": ess.clean(st["lisa_I"][i], 5),
                "lisa_p": ess.clean(st["lisa_p"][i], 4),
                "lisa": LISA_CODES[q] if not st["island"][i] else "island",
                "gi_z": ess.clean(st["gi_z"][i], 4),
                "gi_p": ess.clean(st["gi_p"][i], 4),
                "gi_class": int(st["gi_class"][i]),
                "neighbors": int(st["cards"][i]),
            }
            features.append({"type": "Feature", "geometry": geoms[int(positions[i])], "properties": props})
            if props["z"] is not None and props["lag"] is not None:
                scatter.append([props["z"], props["lag"], props["lisa"], props["label"]])
        # units whose metric is null stay on the map as "Veri yok" (not analysed, never zero-filled)
        null_positions = np.setdiff1d(np.arange(len(full_frame)), np.asarray(positions, dtype=np.int64))
        for pos in null_positions:
            pos = int(pos)
            features.append({"type": "Feature", "geometry": geoms[pos], "properties": {
                "unit_id": str(full_frame.iloc[pos].get("unit_id")),
                "label": _label(full_frame, scale, pos),
                "value": None, "z": None, "lag": None, "lisa_I": None, "lisa_p": None,
                "lisa": "no_data", "gi_z": None, "gi_p": None, "gi_class": None, "neighbors": None,
            }})
        lisa_counts = {code: int(np.sum([f["properties"]["lisa"] == code for f in features])) for code in ("HH", "LL", "HL", "LH", "ns", "island", "no_data")}
        gi_counts = {str(level): int(np.sum(st["gi_class"] == level)) for level in (-3, -2, -1, 0, 1, 2, 3)}
        glob = {k_: ess.clean(v, 6) for k_, v in res["global"].items()}
        spec = METRIKLER[scale][metric]
        result = {
            "type": "FeatureCollection",
            "features": features,
            "properties": {
                "scale": scale, "metric": metric, "field": spec["alan"], "label_tr": spec["etiket"], "unit": spec["birim"],
                "weights": res["weights"], "permutations": permutations, "seed": seed, "significance": 0.05,
                "n_total": res["n_total"], "n_valid": res["n_valid"], "n_null": res["n_null"],
                "islands": int(np.sum(st["island"])),
                "global_moran": glob, "lisa_counts": lisa_counts, "gi_counts": gi_counts,
                "mean_neighbors": ess.clean(float(np.mean(st["cards"])), 2),
            },
            "scatter": scatter,
            "provenance": prov(
                "Getis-Ord Gi* ve Yerel Moran's I (LISA), koşullu permütasyon",
                [ess.MAHALLE_SOURCE if scale == "mahalle" else "H3 r9 (engine.paper_intelligence, 250 m gridden aktarım)"],
                [
                    "Komşuluk: " + ("H3 birinci halka (tam queen)" if scale == "h3" and weights == "queen" else
                                    "queen bitişikliği (1 m tolerans ile ortak kenar/köşe, EPSG:5253)" if weights == "queen" else
                                    f"k={k} en yakın komşu (EPSG:5253 ağırlık merkezleri)"),
                    "LISA satır-standart ağırlık; Gi* ikili ağırlık ve birimin kendisi dahil (Ord & Getis 1995).",
                    f"Sözde p: {permutations} koşullu permütasyon, sabit tohum {seed}, katlanmış iki yönlü; LISA α=0,05, Gi* güven sınıfları %90/%95/%99.",
                    "Çoklu karşılaştırma düzeltmesi (FDR/Bonferroni) uygulanmamıştır.",
                    "Metriği null olan birimler analize alınmaz ve ağırlıklar kalan birimlerle kurulur; haritada 'Veri yok' (lisa='no_data', gi_class=null) olarak gösterilir; komşusuz birimler 'ada' olarak raporlanır.",
                ],
            ),
        }
        with hot_lock:
            hot_cache[key] = result
            hot_cache.move_to_end(key)
            h3_keys = [k_ for k_ in hot_cache if k_[0] == "h3"]
            for k_ in h3_keys[:max(0, len(h3_keys) - HOT_CACHE_MAX_H3)]:
                hot_cache.pop(k_, None)
            while len(hot_cache) > HOT_CACHE_MAX:
                hot_cache.popitem(last=False)
        out = dict(result)
        out["timing_ms"] = round((time.perf_counter() - started) * 1000, 1)
        out["cached"] = False
        return out

    # ------------------------------------------------------------------
    @app.get("/api/v1/ext/spatial/gaps")
    def ext_spatial_gaps(scale: str = Query("mahalle")) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            if scale not in HOTSPOT_SCALES:
                raise ValueError("Ölçek 'mahalle' veya 'h3' olmalıdır.")
            gaps = data.gap_distances(scale)
            curve = data.coverage_curve(scale)
            graph = data.graph()
            geoms = unit_geoms(scale)
        except Exception as exc:  # noqa: BLE001
            fail(exc)
        frame = gaps["frame"]
        features = []
        for i in range(len(frame)):
            features.append({"type": "Feature", "geometry": geoms[i], "properties": {
                "unit_id": str(frame.iloc[i].get("unit_id")),
                "label": gaps["labels"][i],
                "pop": ess.clean(gaps["pop"][i], 1),
                "d_network": ess.clean(gaps["network"][i], 1),
                "d_euclid": ess.clean(gaps["euclid"][i], 1),
                "snap_m": ess.clean(gaps["snap_m"][i], 1),
                "reason": str(gaps["reason"][i]) or None,
            }})
        return {
            "type": "FeatureCollection",
            "features": features,
            "properties": {
                "scale": scale,
                "units": len(features),
                "network_null": int(np.sum(~np.isfinite(gaps["network"]))),
                "curve": [{k: ess.clean(v, 4) for k, v in row.items()} for row in curve],
                "graph": {k: graph[k] for k in ("n_nodes", "n_edges", "components", "largest_component_share", "parks_connected", "parks_total", "source_nodes")},
                "network_limit_m": ess.NETWORK_LIMIT_M,
                "snap_limit_m": ess.DEMAND_SNAP_LIMIT_M,
            },
            "timing_ms": round((time.perf_counter() - started) * 1000, 1),
            "provenance": prov(
                "En yakın parka ağ (çok kaynaklı Dijkstra) ve kuş uçuşu mesafe",
                [ess.ROAD_SOURCE, ess.PARK_SOURCE, ess.MAHALLE_SOURCE if scale == "mahalle" else "H3 r9 (engine.paper_intelligence)"],
                [
                    "Ağ: İBB yol segmentlerinin köşe zinciri, 0,5 m düğüm birleştirme, iki yönlü ve tümü yürünebilir kabul edilir (otoyol/merdiven ayrımı yok).",
                    f"Park erişimi: parka {ess.PARK_ACCESS_TOLERANCE_M:.0f} m içindeki ağ düğümleri giriş kabul edilir (doğrulanmış park girişleri yok); düğüm-park mesafesi başlangıç maliyetine eklenir.",
                    f"Birim noktası ({'mahalle yüzey noktası' if scale == 'mahalle' else 'H3 merkez'}) en yakın ana-bileşen düğümüne bağlanır; {ess.DEMAND_SNAP_LIMIT_M:.0f} m'den uzak bağlantı ve {ess.NETWORK_LIMIT_M:.0f} m üstü ağ mesafesi null ('Veri yok').",
                    "Kuş uçuşu mesafe park poligon sınırına düz çizgi uzaklığıdır ve açıkça ayrı etiketlenir.",
                    "Eşik eğrisi iki mesafenin ve nüfusun birlikte bulunduğu ortak birim kümesinde hesaplanır.",
                    "engine.network_od 250×250 sınırlı a06 OD hazırlayıcısıdır; FUR ölçeği için bu hafif metrik graf kullanılmıştır.",
                ],
                ["Doğrulanmış park giriş noktaları", "Yaya ağı geçilebilirlik öznitelikleri"],
            ),
        }

    # ------------------------------------------------------------------
    @app.post("/api/v1/ext/spatial/band-coverage")
    def ext_spatial_band_coverage(payload: dict[str, Any]) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            bands = payload.get("bands") if isinstance(payload, dict) else None
            if not isinstance(bands, list) or not 1 <= len(bands) <= 6:
                raise ValueError("1–6 servis alanı bandı gerekli.")
            parsed = []
            for band in bands:
                minutes = parse_band_minutes(band)
                geom = ess.geojson_to_5253(band.get("geometry"))
                if geom.geom_type not in {"Polygon", "MultiPolygon"}:
                    raise ValueError("Servis alanı bandı çokgen olmalıdır.")
                if geom.area / 1e6 > ess.MAX_ZONE_AREA_KM2:
                    raise ValueError("Servis alanı çok büyük.")
                parsed.append((minutes, geom))
            parsed.sort(key=lambda item: item[0])
            rows = []
            previous = None
            for minutes, geom in parsed:
                cumulative = geom if previous is None else geom.union(previous)
                ring = cumulative if previous is None else cumulative.difference(previous)
                cm = data.zone_metrics(cumulative)
                rm = data.zone_metrics(ring) if ring.area > 1.0 else None
                pick = ("area_km2", "population_grid", "park_area_m2", "park_count", "park_m2_per_person",
                        "building_count", "candidates_create", "candidates_upgrade")
                rows.append({
                    "interval_min": minutes,
                    "cumulative": {k: ess.clean(cm.get(k), 4) for k in pick},
                    "band": {k: ess.clean(rm.get(k), 4) for k in pick} if rm else None,
                    "ring_geometry": ess.to_wgs84_mapping(ring, simplify_m=2.0) if ring.area > 1.0 else None,
                })
                previous = cumulative
        except Exception as exc:  # noqa: BLE001
            fail(exc)
        return {
            "bands": rows,
            "timing_ms": round((time.perf_counter() - started) * 1000, 1),
            "provenance": prov(
                "Ölçülmüş ağ servis alanı bantlarında nüfus ve park kapsaması",
                ["POST /api/v1/accessibility/service-area (yollar_ibb, profil ağırlıklı Dijkstra + alfa-şekil)", ess.GRID_SOURCE, ess.PARK_SOURCE],
                [
                    "Bantlar iç içe kümülatif servis alanlarından halka farkı olarak türetilir (EPSG:5253).",
                    "Nüfus 250 m dasimetrik gridden alan-ağırlıklı bölüştürülür; park alanı kırpılmış gündelik arz poligonlarıdır.",
                    "Servis alanı poligonu erişilebilir ağ parçalarının alfa-şeklidir; ağdan uzak bina adaları dahil olabilir.",
                ],
            ),
        }
