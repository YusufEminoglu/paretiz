"""Gölge ve Güneş — /api/v1/ext/shade/* routes.

Building shadows (b_height prisms) on an existing park, a model candidate or a
drawn polygon: hourly shaded share, a shadow map for one instant, a sun-hours
grid and the 12–16 h "serin saat" summary. Computation lives in
:mod:`engine.ext_shade`; every payload is exploratory and carries provenance.
"""
from __future__ import annotations

from typing import Any

from engine import ext_shade as es

ASSUMPTIONS_TR = [
    "Güneş konumu: NOAA güneş hesaplayıcısı denklemleri (Meeus 1998, düşük doğruluk; NOAA kırılma modeli). Yerel saat Europe/Istanbul, sabit UTC+3.",
    "Bina = düz çatılı prizma, yükseklik b_height (İBB bina katmanı); zemin düz kabul edilir, arazi, ağaç ve çatı biçimi modellenmez.",
    f"Gölge = taban ∪ ötelenmiş çatı ∪ kenar süpürme paralelkenarları (Minkowski toplamı); gölge boyu en çok {es.MAX_SHADOW_M:.0f} m.",
    f"Güneş yüksekliği {es.MIN_ELEVATION_DEG:.0f}° altındaysa o adım hesaplanmaz ve 'güneş alçak' olarak işaretlenir (0 sayılmaz).",
    "Gölge payı hedefin açık zeminine (içindeki bina tabanları çıkarılmış alan) göre verilir. Hesap EPSG:5253, gösterim EPSG:4326.",
    "Yüksekliği eksik binalar sayılır ve modele girmez; kat varsayımı (n_kat × 3 m) yalnız kullanıcı açarsa uygulanır ve etiketlenir.",
]
REFERENCES = [
    {"label": "NOAA GML Solar Calculator, calculation details", "url": "https://gml.noaa.gov/grad/solcalc/calcdetails.html"},
    {"label": "Meeus, J. (1998) Astronomical Algorithms, 2nd ed., Willmann-Bell (ch. 7, 22, 25, 28)"},
    {"label": "BRE 209 (2022) Site layout planning for daylight and sunlight — 2 saat güneş ölçütü yalnız betimleyici başvuru"},
]


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    raise ValueError("assume_storey true/false olmalıdır.")


def _days(payload: dict[str, Any]) -> list:
    raw = payload.get("dates")
    if raw is None:
        raw = [payload.get("date", "summer_solstice")]
    if not isinstance(raw, list) or not 1 <= len(raw) <= 4:
        raise ValueError("dates 1–4 tarihlik bir liste olmalıdır.")
    return [es.parse_date(v) for v in raw]


def _target_payload(target: dict[str, Any]) -> dict[str, Any]:
    return {"type": target["type"], "id": target["id"], "label": target["label"], "area_m2": target["area_m2"],
            "lon": round(target["lon"], 6), "lat": round(target["lat"], 6),
            "geometry": es.mapping_4326(target["geom"], simplify_m=0.5)}


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException

    data = es.ShadeData(getattr(ctx, "spatial", None), ctx.thesis_root, ctx.platform_root)
    app.state.ext_shade = data

    def prov(method: str, extra: list[str] | None = None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_shade", inputs=data.inputs(), status="exploratory",
                              references=REFERENCES, assumptions=ASSUMPTIONS_TR + (extra or []))

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except es.TargetTooLarge as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except es.ShadeUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Veri okunamadı: {exc}") from exc

    def storey_note(flag: bool) -> list[str]:
        return [f"Kat varsayımı açık: yüksekliği eksik binalara n_kat × {es.STOREY_M:.0f} m atandı (varsayım)."] if flag else []

    @app.get("/api/v1/ext/shade/status")
    def shade_status() -> dict[str, Any]:
        presets = [{"key": k, "month": m, "day": d} for k, (m, d) in es.PRESETS.items()]
        return {**data.status(), "presets": presets, "default_hours": list(es.DEFAULT_HOURS),
                "limits": {"min_elevation_deg": es.MIN_ELEVATION_DEG, "max_shadow_m": es.MAX_SHADOW_M,
                           "max_drawn_m2": es.MAX_DRAWN_M2, "max_target_m2": es.MAX_TARGET_M2,
                           "max_shadow_bbox_m2": es.MAX_SHADOW_BBOX_M2, "cell_m": es.CELL_M, "max_dates": 4},
                "timezone": "Europe/Istanbul (UTC+3)",
                "provenance": prov("Gölge ve Güneş aracının durum özeti")}

    @app.get("/api/v1/ext/shade/sun")
    def shade_sun(date: str = "summer_solstice", time: str = "12:00", lat: float | None = None,
                  lon: float | None = None) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            day = es.parse_date(date)
            hour = es.parse_time(time)
            la = es.IZMIR_LAT if lat is None else float(lat)
            lo = es.IZMIR_LON if lon is None else float(lon)
            if not (-90 <= la <= 90 and -180 <= lo <= 180):
                raise ValueError("lat/lon WGS84 aralığında olmalıdır.")
            pos = es.solar_position(es.local_dt(day, hour), la, lo)
            curve = []
            for h in range(0, 24 * 4 + 1):
                p = es.solar_position(es.local_dt(day, h / 4.0), la, lo)
                curve.append({"time": es.hhmm(h / 4.0), "azimuth": round(p["azimuth"], 2), "elevation": round(p["elevation"], 2)})
            return {"date": day.isoformat(), "time": es.hhmm(hour), "lat": la, "lon": lo,
                    "azimuth": round(pos["azimuth"], 3), "elevation": round(pos["elevation"], 3),
                    "declination": round(pos["declination"], 4), "equation_of_time_min": round(pos["equation_of_time_min"], 3),
                    "sun_low": pos["elevation"] < es.MIN_ELEVATION_DEG, "sun_times": es.sun_times(day, la, lo), "curve": curve,
                    "provenance": prov("Güneş konumu (NOAA/Meeus)")}
        return guard(build)

    @app.post("/api/v1/ext/shade/analyze")
    def shade_analyze(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            days = _days(payload)
            hours = es.parse_hours(payload.get("hours"))
            storey = _bool(payload.get("assume_storey"))
            target = data.resolve_target(payload.get("target"))
            result = data.analyze(target, days, hours, assume_storey=storey)
            return {"target": _target_payload(target), "hours": hours, **result,
                    "provenance": prov("Saatlik gölge payı ve serin saat özeti (bina prizma gölgeleri)", storey_note(storey))}
        return guard(build)

    @app.post("/api/v1/ext/shade/sunhours")
    def shade_sunhours(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            day = es.parse_date(payload.get("date", "summer_solstice"))
            step = payload.get("step_min", 20)
            if isinstance(step, bool) or not isinstance(step, int) or step not in (10, 15, 20, 30, 60):
                raise ValueError("step_min 10, 15, 20, 30 veya 60 olmalıdır.")
            storey = _bool(payload.get("assume_storey"))
            geojson = _bool(payload.get("geojson"))
            target = data.resolve_target(payload.get("target"))
            grid = data.sunhours(target, day, step_min=step, assume_storey=storey, with_geojson=geojson)
            return {"target": _target_payload(target), **grid,
                    "provenance": prov(f"Güneşlenme saatleri ızgarası ({es.CELL_M:.0f} m hücre, {step} dk adım, orta nokta kuralı)",
                                       storey_note(storey))}
        return guard(build)

    @app.get("/api/v1/ext/shade/shadows")
    def shade_shadows(bbox: str, date: str = "summer_solstice", time: str = "12:00", assume_storey: bool = False) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            box = es.parse_bbox(bbox)
            day = es.parse_date(date)
            hour = es.parse_time(time)
            fc = data.shadows(box, day, hour, assume_storey=assume_storey)
            return {**fc, "provenance": prov("Anlık bina gölgesi haritası (görünüme kırpılmış)", storey_note(assume_storey) + [
                "Harita gösterimi için tabanlar 0,3 m sadeleştirilir; dışbükeye yakın (alan farkı ≤ %2) tabanlarda taban ∪ çatı dışbükey zarfı kullanılır. Gölge payı ve güneşlenme saati hesapları tam geometriyle yapılır."])}
        return guard(build)
