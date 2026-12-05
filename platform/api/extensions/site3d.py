"""3B Alan Görünümü — /api/v1/ext/site3d/* routes.

A compact local-metre scene (buildings with b_height, target polygon, parks,
roads) around one candidate or park, plus the sun path of a date, for the
three.js viewer in ``static/ext/site3d.js``. Computation: :mod:`engine.ext_site3d`.
"""
from __future__ import annotations

from typing import Any

from engine import ext_shade as es
from engine import ext_site3d as e3

ASSUMPTIONS_TR = [
    "Bina = düz çatılı prizma, yükseklik b_height (İBB bina katmanı); zemin düz kabul edilir, arazi, ağaç ve çatı biçimi gösterilmez.",
    "Koordinatlar EPSG:5253 (TM27) metre cinsinden, hedefin ağırlık merkezine göre yereldir (x doğu, y kuzey).",
    f"Yüksekliği eksik binalar işaretlenir; kullanıcı açarsa {e3.ASSUMED_HEIGHT_M:.0f} m varsayımıyla gri çizilir, aksi halde yalnız taban izi gösterilir.",
    "Güneş konumu: NOAA güneş hesaplayıcısı denklemleri (Meeus 1998), yerel saat UTC+3; görünümdeki gölgeler gölge haritası ile çizilen görseldir, ölçüm değildir.",
    f"Taban izleri {e3.FOOTPRINT_SIMPLIFY_M} m, yollar {e3.ROAD_SIMPLIFY_M:.0f} m sadeleştirilir; en çok {e3.MAX_BUILDINGS} bina parçası, yakından uzağa.",
]


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException

    def state(name: str, factory: Any) -> Any:
        inst = getattr(app.state, name, None)
        if inst is None:
            inst = factory()
            setattr(app.state, name, inst)
        return inst

    def shade() -> Any:
        return state("ext_shade", lambda: es.ShadeData(getattr(ctx, "spatial", None), ctx.thesis_root, ctx.platform_root))

    own_roads: dict[str, Any] = {}

    def roads() -> Any:
        sheets = getattr(app.state, "ext_sheets", None)
        if sheets is not None and hasattr(sheets, "roads"):
            return sheets.roads()  # shared, already projected to EPSG:5253 with a spatial index
        if "frame" not in own_roads:
            frame = shade().spatial._load_vector("yollar_ibb")
            keep = [c for c in ("hierarchy_rank",) if c in frame.columns]
            frame = frame[keep + [frame.geometry.name]].to_crs(epsg=es.ANALYSIS_CRS)
            frame = frame.loc[~frame.geometry.isna() & ~frame.geometry.is_empty].reset_index(drop=True)
            _ = frame.sindex
            own_roads["frame"] = frame
        return own_roads["frame"]

    data = e3.Site3DData(shade, roads)
    app.state.ext_site3d = data

    def prov(method: str) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_site3d", status="exploratory",
                              inputs=[es.BUILDINGS_SOURCE, es.PARKS_SOURCE, es.CANDIDATES_SOURCE, "spatial:yollar_ibb"],
                              assumptions=ASSUMPTIONS_TR)

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except (e3.SceneTooLarge, es.TargetTooLarge) as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except es.ShadeUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Veri okunamadı: {exc}") from exc

    @app.get("/api/v1/ext/site3d/status")
    def site3d_status() -> dict[str, Any]:
        return {"limits": {"min_radius_m": e3.MIN_RADIUS_M, "max_radius_m": e3.MAX_RADIUS_M, "default_radius_m": e3.DEFAULT_RADIUS_M,
                           "max_buildings": e3.MAX_BUILDINGS, "sun_step_min": e3.SUN_STEP_MIN},
                "presets": [{"key": k, "month": m, "day": d} for k, (m, d) in es.PRESETS.items()],
                "scenes_cached": data.cached(), "provenance": prov("3B alan görünümü durum özeti")}

    @app.get("/api/v1/ext/site3d/scene")
    def site3d_scene(target: str = "candidate", id: str = "", radius: float = e3.DEFAULT_RADIUS_M,
                     date: str = "summer_solstice", truncate: bool = False) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            tg = e3.parse_target(target, id)
            r = e3.parse_radius(radius)
            day = es.parse_date(date)
            scene = data.scene(tg, r, truncate=truncate)
            sun = e3.sun_path(day, scene["target"]["lat"], scene["target"]["lon"])
            return {**scene, "sun": sun, "provenance": prov("3B alan sahnesi (bina prizmaları, park, yol, güneş yolu)")}
        return guard(build)

    @app.get("/api/v1/ext/site3d/sun")
    def site3d_sun(date: str = "summer_solstice", lat: float = es.IZMIR_LAT, lon: float = es.IZMIR_LON) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("lat/lon WGS84 aralığında olmalıdır.")
            return {**e3.sun_path(es.parse_date(date), lat, lon), "provenance": prov("Güneş yolu (NOAA/Meeus, 30 dk adım)")}
        return guard(build)
