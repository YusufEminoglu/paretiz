"""Ağ Kesintisi — exploratory access loss when streets or areas of the walking network close.

Routes under ``/api/v1/ext/disrupt``. The user draws closure lines/polygons (or
switches on a read-only hazard preset); edges touching them are removed or slowed,
and nearest-park times from one multi-source Dijkstra on the intact and on the
disrupted network are compared. An optional published portfolio is added as extra
sources to show how much it softens the disruption. Nothing is optimised, ranked or
recommended. Computation lives in :mod:`engine.ext_disrupt` and reuses the graph core
of :mod:`engine.ext_whatif`.
"""
from __future__ import annotations

from typing import Any

from engine.ext_disrupt import (
    BUFFER_DEFAULT_M, BUFFER_RANGE_M, FACTOR_DEFAULT, FACTOR_RANGE, MAX_CLOSURES, PRESETS, DisruptData,
)
from engine.ext_whatif import MODES, THRESHOLDS_DEFAULT, WhatIfData, WhatIfInvalid, WhatIfUnavailable

ASSUMPTIONS_TR = [
    "Kullanıcı çizimi ya da salt okunur hazır katman; optimizasyon, NSGA-II veya otomatik öneri yok.",
    "Ağ: Makale 01 A06 yaya ağı, yönsüz, paralel kenarlarda en ucuz kenar (D04 kuralı). Gündelik kip N0 = uzunluk / 4,5 km/sa; afet kipi N1 = cost_s_N1_degraded.",
    "Alan kapatması değdiği her kenarı, çizgi kapatması (varsayılan 10 m tampon) yalnız sokak boyunca tamponun içinde kalan kenarları kaldırır ya da katsayıyla yavaşlatır; kavşakta dokunan yan sokaklar ve paralel kenarlar açık kalır.",
    "Mevcut arzın tüm yayımlanmış erişim noktalarından tek çok kaynaklı Dijkstra (tesis başına bir sanal kaynak, bağlantı 4,5 km/sa, 1800 s kesim); bozulmamış ağdaki sonuç yayımlanmış tabanı yeniden üretir (denetim her yanıtta).",
    "Erişilemez = 1800 s içinde hiçbir parka ulaşamayan; bu kişilerin Δt'si bilinmez (Veri yok), sıfırla doldurulmaz. Kapalı alanın içindeki düğümler dışarıdan kopabilir.",
    "Park etki alanı = en büyük eşik içinde en yakın parkı o park olan nüfus; kapasite ve atama yeniden hesaplanmaz.",
    "Portföy: yayımlanmış çözümün oluştur adayları, yayımlanmış erişim noktalarıyla aynı bozulmuş ağa kaynak olarak eklenir; U/C/R/Q yeniden hesaplanmaz.",
    "Nüfus = ağ düğümüne aktarılmış bina nüfusu (tf_demand_nodes.d_n); ağırlıklı nüfus d_n × w_n. Mesafe, tampon ve alan EPSG:5253'te.",
]


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException
    from fastapi.responses import Response

    holder: dict[str, Any] = {}

    def whatif() -> Any:
        # extensions load alphabetically (disrupt before whatif): resolve the shared graph core lazily
        wi = getattr(app.state, "ext_whatif", None)
        if wi is None:
            wi = holder.get("wi")
            if wi is None:
                wi = holder["wi"] = WhatIfData(ctx.thesis_root, ctx.platform_root, sites=getattr(app.state, "ext_sites", None))
        return wi

    data = DisruptData(ctx.thesis_root, whatif)
    app.state.ext_disrupt = data

    def prov(method: str, presets: list[str] | None = None, extra: list[str] | None = None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_disrupt", inputs=data.inputs(presets), status="exploratory",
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
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Veri okunamadı: {exc}") from exc

    def portfolio_ids(payload: dict[str, Any]) -> tuple[list[str] | None, str | None, str | None]:
        port = payload.get("portfolio")
        if port is None:
            return None, None, None
        if not isinstance(port, dict):
            raise WhatIfInvalid("portfolio {run_id, solution_id, candidate_ids} olmalı.")
        run_id = port.get("run_id")
        sol = port.get("solution_id")
        ids = port.get("candidate_ids")
        if ids is not None:
            if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                raise WhatIfInvalid("portfolio.candidate_ids bir metin listesi olmalı.")
            return ids, run_id, sol
        if not run_id or not sol:
            raise WhatIfInvalid("portfolio için candidate_ids ya da run_id + solution_id gerekli.")
        try:
            contract = ctx.final_runs.get(str(run_id)).contract
        except Exception as exc:  # noqa: BLE001 - unknown run
            raise WhatIfInvalid(f"Yayımlanmış koşu bulunamadı: {run_id}") from exc
        for s in contract["pareto_front"]["solutions"]:
            if str(s.get("solution_id")) == str(sol):
                return [str(i.get("candidate_id")) for i in s.get("selected_interventions") or []], str(run_id), str(sol)
        raise WhatIfInvalid(f"Koşuda böyle bir çözüm yok: {sol}")

    def parse(payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise WhatIfInvalid("Gövde bir JSON nesnesi olmalı.")
        presets = payload.get("presets") or []
        if not isinstance(presets, list) or not all(isinstance(p, str) for p in presets):
            raise WhatIfInvalid("presets bir metin listesi olmalı.")
        ids, run_id, sol = portfolio_ids(payload)
        return {"closures": payload.get("closures"), "mode": str(payload.get("mode", "daily")), "effect": str(payload.get("effect", "remove")),
                "factor": payload.get("factor"), "buffer_m": payload.get("buffer_m"), "presets": presets,
                "thresholds": payload.get("thresholds"), "candidate_ids": ids, "run_id": run_id, "solution_id": sol}

    def method(result: dict[str, Any]) -> str:
        base = "Ağ kesintisi: kapatılan kenarlarla bozulmamış ve bozulmuş ağda en yakın park süresi"
        return base + (" + portföyün yumuşatma etkisi" if result.get("portfolio") else "")

    @app.get("/api/v1/ext/disrupt/status")
    def disrupt_status(warm: bool = False) -> dict[str, Any]:
        if warm:
            whatif().warm()
            data.warm()
        return {**data.status(), "presets": data.presets(), "modes": list(MODES), "thresholds_default_s": list(THRESHOLDS_DEFAULT),
                "buffer_default_m": BUFFER_DEFAULT_M, "buffer_range_m": list(BUFFER_RANGE_M), "factor_default": FACTOR_DEFAULT,
                "factor_range": list(FACTOR_RANGE), "max_closures": MAX_CLOSURES, "provenance": prov("Ağ kesintisi aracının veri durumu")}

    @app.get("/api/v1/ext/disrupt/preset/{preset_id}")
    def disrupt_preset(preset_id: str) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            if preset_id not in PRESETS:
                raise HTTPException(status_code=404, detail="Böyle bir hazır katman yok.")
            mask = data.preset_mask(preset_id)
            return {"id": preset_id, **PRESETS[preset_id], "edges": int(mask.sum()),
                    "edges_km": round(float(data.edges()["length"][mask].sum()) / 1000, 3), "geometry": data.preset_fc(preset_id),
                    "provenance": prov("Hazır afet katmanı (salt okunur)", [preset_id])}
        return guard(build)

    @app.post("/api/v1/ext/disrupt/evaluate")
    def disrupt_evaluate(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            spec = parse(payload)
            result = data.evaluate(**spec)
            result["provenance"] = prov(method(result), spec["presets"])
            return result
        return guard(build)

    @app.post("/api/v1/ext/disrupt/report.pdf", response_model=None)
    def disrupt_report(payload: dict[str, Any] = Body(...), lang: str = "tr") -> Response:
        def build() -> Response:
            from engine.ext_disrupt import build_report

            spec = parse(payload)
            result = data.evaluate(**spec)
            pdf = build_report(result, data.inputs(spec["presets"]), lang=str(payload.get("lang") or lang), mahalle=whatif().study()["mahalle"])
            return Response(pdf, media_type="application/pdf",
                            headers={"Content-Disposition": 'attachment; filename="paretiz_ag_kesintisi.pdf"', "Cache-Control": "no-store",
                                     "X-Paretiz-Status": "exploratory"})
        return guard(build)
