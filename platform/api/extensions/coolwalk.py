"""Serin Yürüyüş — /api/v1/ext/coolwalk/* routes.

Shortest vs. shade-seeking walking route from a clicked origin to a park, and a
park-level summary of how shaded the shortest access routes are. Computation in
:mod:`engine.ext_coolwalk` (shade from :mod:`engine.ext_shade`, network from
:mod:`engine.ext_whatif`). Every payload is exploratory and carries provenance.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from engine import ext_coolwalk as cw
from engine import ext_shade as es

ASSUMPTIONS_TR = [
    "Ağ: Makale 01 A06 yaya ağı, yönsüz, paralel kenarlarda en kısa kenar; süre = uzunluk / 4,5 km/sa (N0, ext_whatif ile aynı).",
    "Başlangıç en yakın ağ düğümüne bağlanır; hedef parkın çevresi 50 m aralıkla örneklenir ve her nokta en yakın düğüme bağlanır (D04 erişim kuralı). Bağlantılar 4,5 km/sa ile ücretlendirilir, gölge ağırlığı almaz.",
    f"Gölge: yalnız bina gölgesi (Gölge ve Güneş aracıyla aynı prizma modeli ve güneş konumu); kenarlar ~{cw.SAMPLE_M:.0f} m aralıkla örneklenir. Ağaç, saçak ve tente modellenmez.",
    "Rota 1 en kısa süredir; serin rota süre × (1 + λ · güneşte kalan pay) toplamını en aza indirir. λ kullanıcı seçimidir; hiçbir rota önerilmez.",
    f"Rotalar başlangıç–hedef doğrusunun çevresindeki koridorda aranır (tampon {cw.CORRIDOR_MIN_M:.0f}–{cw.CORRIDOR_MAX_M:.0f} m). Güneş {es.MIN_ELEVATION_DEG:.0f}° altındaysa doğrudan güneş yoktur; gölge payı null olur, 0 sayılmaz.",
]
REFERENCES = [
    {"label": "NOAA GML Solar Calculator, calculation details", "url": "https://gml.noaa.gov/grad/solcalc/calcdetails.html"},
    {"label": "Meeus, J. (1998) Astronomical Algorithms, 2nd ed., Willmann-Bell"},
]


def _minutes(value: Any) -> int:
    return int(round(es.parse_time(value) * 60))


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException

    data = cw.CoolWalkData(ctx.thesis_root, ctx.platform_root, spatial=getattr(ctx, "spatial", None))
    app.state.ext_coolwalk = data

    def shared() -> cw.CoolWalkData:
        # shade and whatif register after this module (alphabetical); share their caches once they exist
        data.attach(getattr(app.state, "ext_shade", None), getattr(app.state, "ext_whatif", None))
        return data

    def prov(method: str, extra: list[str] | None = None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_coolwalk", inputs=data.inputs(), status="exploratory",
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
        except (es.ShadeUnavailable, RuntimeError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Veri okunamadı: {exc}") from exc

    @app.get("/api/v1/ext/coolwalk/status")
    def coolwalk_status() -> dict[str, Any]:
        return {**shared().status(), "lambdas": list(cw.LAMBDAS), "default_lambda": cw.DEFAULT_LAMBDA,
                "limits": {"max_od_m": cw.MAX_OD_M, "max_origin_snap_m": cw.MAX_ORIGIN_SNAP_M,
                           "corridor_m": [cw.CORRIDOR_MIN_M, cw.CORRIDOR_MAX_M], "sample_m": cw.SAMPLE_M},
                "access_default": {"date_month_day": list(cw.ACCESS_DATE), "time": es.hhmm(cw.ACCESS_HOUR),
                                   "limit_min": cw.ACCESS_LIMIT_S / 60.0, "sample": cw.ACCESS_SAMPLE},
                "provenance": prov("Serin Yürüyüş aracının durum özeti")}

    @app.post("/api/v1/ext/coolwalk/route")
    def coolwalk_route(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            origin = cw.parse_point(payload.get("origin"), "origin")
            day = es.parse_date(payload.get("date", "hot_day"))
            minutes = _minutes(payload.get("time", "15:00"))
            lam = cw.parse_lambda(payload.get("lambda"))
            res = shared().route_pair(origin, payload.get("destination"), day, minutes, lam)
            return {**res, "provenance": prov("En kısa ve serin yaya rotası (bina gölgesi, anlık)")}
        return guard(build)

    @app.post("/api/v1/ext/coolwalk/park_access")
    def coolwalk_park_access(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            target = payload.get("target")
            if not isinstance(target, dict) or target.get("type") not in ("park", "candidate"):
                raise ValueError("target.type park veya candidate olmalıdır.")
            default_day = date(date.today().year, *cw.ACCESS_DATE)
            day = es.parse_date(payload["date"]) if payload.get("date") else default_day
            minutes = _minutes(payload.get("time", es.hhmm(cw.ACCESS_HOUR)))
            sample = payload.get("sample", cw.ACCESS_SAMPLE)
            if isinstance(sample, bool) or not isinstance(sample, int) or not 10 <= sample <= cw.ACCESS_SAMPLE:
                raise ValueError(f"sample 10–{cw.ACCESS_SAMPLE} arası tam sayı olmalıdır.")
            d = shared()
            tg = d.shade().resolve_target(target)
            res = d.park_access(tg, day, minutes, sample=sample)
            return {"target": {"type": tg["type"], "id": tg["id"], "label": tg["label"], "area_m2": tg["area_m2"],
                               "geometry": es.mapping_4326(tg["geom"], simplify_m=0.5)}, **res,
                    "provenance": prov("Park erişim serinliği: 10 dk içindeki talep düğümlerinden en kısa rotaların gölge payı",
                                       ["Örnek: erişilebilir talep düğümlerinden en çok 200'ü (sabit tohum 42). Yalnız güneş/bina gölgesi; ağaçlar modellenmez."])}
        return guard(build)
