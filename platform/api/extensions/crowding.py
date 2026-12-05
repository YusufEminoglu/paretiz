"""Park Kapasite Baskısı / Park Capacity Pressure API routes (``/api/v1/ext/crowding/*``).

Per facility: persons the model assigned (Σ flow of the published, SHA-256 verified
allocation) against the capacity the model used, before (S0000 status quo) and after
a published portfolio; load classes, saturated parks, load distribution and the
mahalle share of residents assigned to full parks. The allocation is the model's
capacity-constrained assignment, not observed visitor counts. Computation lives in
:mod:`engine.ext_crowding`; allocations are read through :mod:`engine.ext_equity`.
"""
from __future__ import annotations

from typing import Any

from engine.ext_crowding import (CLASSES, FULL_TOL, STATUS_QUO_ID, CrowdingConflict, CrowdingData, CrowdingNotFound,
                                 CrowdingUnavailable, facilities_csv)

ASSUMPTIONS_TR = [
    "Atanan kişi, modelin kapasite kısıtlı atamasıdır (yayımlanmış tahsis dosyası, SHA-256 doğrulandı); gözlenen ziyaretçi sayısı değildir.",
    "Kapasite modelin kullandığı sütundur: gündelik rolde K_DAILY = net alan / 10 m² kişi başı (MPYY), afet rolünde K_S<k> = senaryonun kullanılabilir toplanma alanı / kişi başı m²; adaylar dK sütunuyla açılır. Birim: kişi.",
    "İyileştir adayı model sözleşmesine göre sıfır mevcut kapasiteli ayrı bir alandır; kapasitesinin tamamı kazançtır, bağlı olduğu mevcut parkın K değeri ayrıca durur.",
    f"Doluluk sınıfları: <%50, %50–90, %90–100, dolu (atanan ≥ kapasite − {FULL_TOL:g} kişi; akışlar 0,01 yuvarlanmıştır).",
    "Önce = aynı koşunun S0000 mevcut durum çözümü; sonra = seçilen portföy. Yeni optimizasyon ya da yeniden atama yapılmaz.",
    "Kapasitesi eksik ya da sıfır olan tesisin doluluk oranı 'Veri yok' kalır; 0 ile doldurulmaz.",
]


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException
    from fastapi.responses import Response

    def state(name: str, factory: Any) -> Any:
        inst = getattr(app.state, name, None)
        if inst is None:
            inst = factory()
            setattr(app.state, name, inst)
        return inst

    def sites() -> Any:
        from engine.ext_sites import SitesData

        return state("ext_sites", lambda: SitesData(ctx.thesis_root, ctx.platform_root))

    def explorer() -> Any:
        rob = getattr(app.state, "ext_robust", None)
        inst = getattr(rob, "_explorer", None) if rob is not None else None
        if inst is not None:
            return inst
        from engine.run_explorer import RunExplorer

        return state("ext_crowding_explorer", lambda: RunExplorer(ctx.final_runs, ctx.thesis_root))

    def equity() -> Any:
        from engine.ext_equity import EquityData

        return state("ext_equity", lambda: EquityData(ctx.thesis_root, sites(), ctx.final_runs, explorer()))

    data = CrowdingData(ctx.thesis_root, equity)
    app.state.ext_crowding = data

    def prov(method: str, run_id: str | None = None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_crowding", inputs=data.inputs(), status="exploratory",
                              assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        from engine.ext_equity import EquityConflict, EquityNotFound, EquityUnavailable

        try:
            return fn()
        except HTTPException:
            raise
        except (CrowdingNotFound, EquityNotFound) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (CrowdingConflict, EquityConflict) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (CrowdingUnavailable, EquityUnavailable, ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Kapasite verisi okunamadı: {exc}") from exc

    @app.get("/api/v1/ext/crowding/status")
    def crowding_status() -> dict[str, Any]:
        return {"ready": True, "classes": list(CLASSES), "full_tolerance_persons": FULL_TOL, "status_quo_id": STATUS_QUO_ID,
                "provenance": prov("Park kapasite baskısı aracı durumu")}

    @app.get("/api/v1/ext/crowding/runs")
    def crowding_runs() -> dict[str, Any]:
        def build() -> dict[str, Any]:
            rows = [r for r in equity().runs() if r.get("supported")]
            return {"runs": rows, "provenance": prov("Tahsis dosyası yayımlanmış koşular")}
        return guard(build)

    @app.get("/api/v1/ext/crowding/solutions")
    def crowding_solutions(run_id: str) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            res = equity().solutions(run_id)
            run = equity().run(run_id)
            return {**res, "model": data.model_of(run), "provenance": prov("Tahsis dosyası olan çözümler", run_id)}
        return guard(build)

    @app.get("/api/v1/ext/crowding/evaluate")
    def crowding_evaluate(run_id: str, solution_id: str | None = None) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            res = data.evaluate(run_id, solution_id or None)
            return {**res, "provenance": prov(f"Park kapasite baskısı: {STATUS_QUO_ID} ile {res['solution_id']} tesis yükleri", res["run_id"])}
        return guard(build)

    @app.get("/api/v1/ext/crowding/facilities.csv")
    def crowding_csv(run_id: str, solution_id: str | None = None) -> Any:
        def build() -> Any:
            res = data.evaluate(run_id, solution_id or None)
            return Response(facilities_csv(res).encode("utf-8"), media_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="paretiz_kapasite_{res["solution_id"]}.csv"',
                                     "X-Paretiz-Status": "exploratory", "Cache-Control": "no-store"})
        return guard(build)
