"""3B Pareto Cephesi — /api/v1/ext/front3d/* routes.

Compact front columns, candidate membership, one portfolio's candidate list and the
other mode's cross-evaluated front for the three.js viewer in ``static/ext/front3d.js``.
Computation: :mod:`engine.ext_front3d`. Read-only; nothing is ranked.
"""
from __future__ import annotations

from typing import Any

from engine import ext_front3d as ef

ASSUMPTIONS_TR = [
    "Amaç değerleri, birimleri ve yönleri yayımlanmış koşu sözleşmesinden okunur; hepsi en küçüklenir. Hiçbir çözüm öne çıkarılmaz ya da önerilmez.",
    "Hizmet alan kişi, yayımlanmış koşu sözleşmesindeki served alanından okunur (Bütçe–Kazanç Eğrisi ile aynı alan). Bu alanı olmayan çözümlerde toplam talep − karşılanmayan talep (assignment_summary) kullanılır; ikisi de yoksa Veri yok gösterilir.",
    "Çapraz katman: öteki kipin taban cephesi bu kipin amaç uzayında değerlendirilmiş hâliyle (Sağlamlık Atlası ikili rol dizileri) gösterilir; yeniden çözülmez.",
]


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException

    def state(name: str, factory: Any) -> Any:
        inst = getattr(app.state, name, None)
        if inst is None:
            inst = factory()
            setattr(app.state, name, inst)
        return inst

    def robust() -> Any:
        from engine.ext_robust import RobustData

        return state("ext_robust", lambda: RobustData(ctx.final_runs, ctx.thesis_root))

    def explorer() -> Any:
        inst = getattr(robust(), "_explorer", None)
        if inst is not None:
            return inst
        from engine.run_explorer import RunExplorer

        return state("ext_front3d_explorer", lambda: RunExplorer(ctx.final_runs, ctx.thesis_root))

    data = ef.Front3DData(ctx.final_runs, explorer, robust)
    app.state.ext_front3d = data

    def prov(method: str, run_id: str | None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_front3d", status="exploratory",
                              inputs=[f"published_run:{run_id}"] if run_id else ["published_final_runs"],
                              assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Veri okunamadı: {exc}") from exc

    @app.get("/api/v1/ext/front3d/front")
    def front3d_front(run_id: str = "") -> dict[str, Any]:
        return guard(lambda: {**data.front(run_id), "provenance": prov("Yayımlanmış cephenin sütunları (U, C, R, Q, hizmet alan kişi)", run_id)})

    @app.get("/api/v1/ext/front3d/membership")
    def front3d_membership(run_id: str = "", candidate_id: str = "") -> dict[str, Any]:
        return guard(lambda: {**data.membership(run_id, candidate_id),
                              "provenance": prov("Adayı içeren cephe çözümleri (üyelik)", run_id)})

    @app.get("/api/v1/ext/front3d/portfolio")
    def front3d_portfolio(run_id: str = "", solution_id: str = "") -> dict[str, Any]:
        return guard(lambda: {**data.portfolio(run_id, solution_id),
                              "provenance": prov("Bir cephe çözümünün aday listesi", run_id)})

    @app.get("/api/v1/ext/front3d/cross")
    def front3d_cross(run_id: str = "") -> dict[str, Any]:
        def build() -> dict[str, Any]:
            res = data.cross(run_id)
            return {**res, "provenance": prov("Öteki kipin cephesinin bu kipte çapraz değerlendirmesi", run_id)}
        return guard(build)
