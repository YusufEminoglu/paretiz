"""Hızlı Etki: Yeni Park — rapid, exploratory access impact of a drawn (or closed) park.

Routes under ``/api/v1/ext/whatif``. The user draws a park polygon (or gives a
point and an area, or picks an existing park to close); the site is routed on
the published pedestrian network with the published facility-access rule and
compared with the published baseline. Nothing is optimised, ranked or
recommended. Computation lives in :mod:`engine.ext_whatif`.
"""
from __future__ import annotations

from typing import Any

from engine.ext_whatif import (
    MAX_AREA_M2, MIN_AREA_M2, MODES, NEARBY_M, THRESHOLDS_DEFAULT, WhatIfData, WhatIfInvalid, WhatIfUnavailable,
)

ASSUMPTIONS_TR = [
    "Kullanıcı çizimi; optimizasyon, NSGA-II veya otomatik öneri yok.",
    "Ağ: Makale 01 A06 yaya ağı, yönsüz, paralel kenarlarda en ucuz kenar (D04 kuralı). Gündelik kip N0 = uzunluk / 4,5 km/sa; afet kipi N1 = cost_s_N1_degraded (eğim + enkaz yavaşlaması).",
    "Erişim: alanın çevresi 50 m aralıkla örneklenir, her nokta en yakın ağ düğümüne bağlanır ve bağlantı 4,5 km/sa ile ücretlendirilir (yayımlanmış tesis erişim kuralı, D02/D04); çok kaynaklı Dijkstra en büyük eşikte kesilir.",
    "Önce = yayımlanmış düğüm→tesis OD'sinden (tf_od_node_facility, 1800 s kesim) mevcut arza en kısa süre; sonra = min(önce, yeni alana süre). Kapasite kısıtlı atama ve U/C/R/Q amaçları yeniden hesaplanmaz.",
    "Kapatmada yalnız seçilen tesisin OD satırları çıkarılır; etkilenen düğümlerin süresi kalan arzdan yeniden bulunur.",
    "Nüfus = ağ düğümüne aktarılmış bina nüfusu (tf_demand_nodes.d_n); ağırlıklı nüfus d_n × w_n. Süreler düğüm süresidir, bina bağlantısı dahil değildir (D04 kuralı).",
    "1800 s ötesindeki önce süreleri bilinmez; Δt bu kişiler için hesaplanmaz (Veri yok), sıfırla doldurulmaz.",
    f"Alan ve mesafeler EPSG:5253'te; alan {MIN_AREA_M2:.0f} m² – {MAX_AREA_M2 / 1e6:.0f} km², en az %90'ı FUR çalışma alanında olmalı. Yakın model adayları {NEARBY_M:.0f} m içinde, kenardan Öklid.",
]


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException
    from fastapi.responses import Response

    data = WhatIfData(ctx.thesis_root, ctx.platform_root, sites=getattr(app.state, "ext_sites", None))
    app.state.ext_whatif = data

    def prov(method: str, extra: list[str] | None = None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_whatif", inputs=data.inputs(), status="exploratory",
                              assumptions=ASSUMPTIONS_TR + (extra or []))

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except WhatIfInvalid as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except WhatIfUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except HTTPException:
            raise
        except RuntimeError as exc:  # SitesUnavailable (baseline OD) is a RuntimeError
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Veri okunamadı: {exc}") from exc

    def parse(payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise WhatIfInvalid("Gövde bir JSON nesnesi olmalı.")
        mode = str(payload.get("mode", "daily"))
        if mode not in MODES:
            raise WhatIfInvalid("mode daily ya da emergency olmalı.")
        close_id = payload.get("close_park_id")
        if close_id is not None and not isinstance(close_id, str):
            raise WhatIfInvalid("close_park_id bir metin olmalı.")
        return {"mode": mode, "thresholds": payload.get("thresholds"), "geometry": payload.get("geometry"),
                "point": payload.get("point"), "area_m2": payload.get("area_m2"), "close_park_id": close_id or None}

    @app.get("/api/v1/ext/whatif/status")
    def whatif_status(warm: bool = False) -> dict[str, Any]:
        if warm:
            data.warm()
        return {**data.status(), "thresholds_default_s": list(THRESHOLDS_DEFAULT), "max_area_m2": MAX_AREA_M2,
                "min_area_m2": MIN_AREA_M2, "nearby_m": NEARBY_M, "modes": list(MODES), "closing_supported": True,
                "provenance": prov("Hızlı etki aracının veri durumu")}

    @app.get("/api/v1/ext/whatif/park-at")
    def whatif_park_at(lon: float, lat: float, mode: str = "daily") -> dict[str, Any]:
        def build() -> dict[str, Any]:
            park = data.park_at(lon, lat, mode)
            return {"park": park, "mode": mode, "provenance": prov("Kapatma için mevcut park seçimi (30 m içinde)")}
        return guard(build)

    @app.post("/api/v1/ext/whatif/evaluate")
    def whatif_evaluate(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            spec = parse(payload)
            result = data.evaluate(**spec)
            method = ("Hızlı etki: mevcut parkın kapatılması, yaya ağı üzerinde önce/sonra" if result["kind"] == "close"
                      else "Hızlı etki: çizilen yeni park, yaya ağı üzerinde çok kaynaklı Dijkstra ile önce/sonra")
            result["provenance"] = prov(method)
            return result
        return guard(build)

    @app.post("/api/v1/ext/whatif/report.pdf", response_model=None)
    def whatif_report(payload: dict[str, Any] = Body(...), lang: str = "tr") -> Response:
        def build() -> Response:
            from engine.ext_whatif import build_report

            spec = parse(payload)
            result = data.evaluate(**spec)
            pdf = build_report(result, data.inputs(), lang=str(payload.get("lang") or lang), mahalle=data.context()["mahalle"])
            name = "paretiz_hizli_etki.pdf"
            return Response(pdf, media_type="application/pdf",
                            headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store",
                                     "X-Paretiz-Status": "exploratory"})
        return guard(build)
