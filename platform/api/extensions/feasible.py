"""Uygulanabilirlik / Implementability — evidence reading of published portfolios.

Routes under ``/api/v1/ext/feasible``. Summarises the audit, ownership,
implementation-instrument, scenario-flag and cost-proxy evidence of the
candidates a published portfolio selects, against the whole Pareto front of the
same run. Nothing is optimised, ranked or declared infeasible; the contract's own
constraint audit is reported verbatim. Computation lives in :mod:`engine.ext_feasible`.
"""
from __future__ import annotations

import re
from typing import Any

from engine.ext_feasible import CLASSES, FeasibleData, FeasibleNotFound, FeasibleUnavailable, risk_csv, risk_xlsx

ASSUMPTIONS_TR = [
    "Kanıt özetidir, aday hakkında hüküm vermez; neyin incelenmesi gerektiğini gösterir. Koşunun kendi kısıt denetimi olduğu gibi aktarılır.",
    "Sınıf (ilk eşleşen kural): 1) İnceleme gerektirir: denetim sınıfı model-uygun değil ya da senaryo bayrağı var (yumuşak zemin ZE, faya <100 m, sıvılaşma ≥0,5, kıyı bandı); "
    "2) Arazi edinimi veya plan/imar süreci gerektirir: edinim olası ya da karma mülkiyet, veya uygulama aracı 3194 md.10 kamulaştırma, md.18 DOP ya da plan değişikliği; "
    "3) Tescil doğrulanmalı: tescilsiz / kamu olası arazi; 4) Kamu mülkiyeti kanıtı.",
    "Uygulama aracı: koşunun sözleşmedeki değeri önceliklidir; yoksa tf_candidates değeri (R1–R5 kuralları). Hukuki tespit değildir.",
    "Maliyet vekili göreli birimdir (RCU, kalibre edilmemiş): q = q_dev + c_acq·q_acq + c_clear·q_clear; c_acq ve c_clear koşunun maliyet modelinden okunur.",
    "Cephe karşılaştırması aynı koşunun tüm Pareto çözümleri üzerinden betimleyicidir; sıralama ya da öneri değildir.",
]


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value or "")).strip("_")[:48] or "x"


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException
    from fastapi.responses import Response

    data = FeasibleData(ctx.thesis_root, ctx.final_runs)
    app.state.ext_feasible = data

    def prov(method: str, run_id: str | None = None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_feasible", inputs=data.inputs(), status="exploratory",
                              assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except FeasibleNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except FeasibleUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Uygulanabilirlik verisi okunamadı: {exc}") from exc

    def need(value: str | None, name: str) -> str:
        if not value:
            raise HTTPException(status_code=422, detail=f"{name} gerekli")
        return value

    @app.get("/api/v1/ext/feasible/status")
    def feasible_status() -> dict[str, Any]:
        return guard(lambda: {**data.status(), "provenance": prov("Uygulanabilirlik aracı: yayımlanmış koşular")})

    @app.get("/api/v1/ext/feasible/solutions")
    def feasible_solutions(run_id: str | None = None) -> dict[str, Any]:
        rid = need(run_id, "run_id")
        return guard(lambda: {**data.solutions(rid), "provenance": prov("Koşunun çözüm listesi", rid)})

    @app.get("/api/v1/ext/feasible/front")
    def feasible_front(run_id: str | None = None) -> dict[str, Any]:
        rid = need(run_id, "run_id")

        def build() -> dict[str, Any]:
            res = data.front(rid)
            return {k: v for k, v in res.items() if k != "values"} | {"provenance": prov("Cephe boyunca uygulanabilirlik dağılımı", rid)}
        return guard(build)

    @app.get("/api/v1/ext/feasible/portfolio")
    def feasible_portfolio(run_id: str | None = None, solution_id: str | None = None) -> dict[str, Any]:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")

        def build() -> dict[str, Any]:
            res = data.portfolio(rid, sid)
            res["map"] = data.items_geojson(res["items"])
            res["classes"] = list(CLASSES)
            res["provenance"] = prov(f"Portföy uygulanabilirlik kanıtı: {sid}", rid)
            return res
        return guard(build)

    def risk_rows(rid: str, sid: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        res = data.portfolio(rid, sid)
        return res["risk_list"], res

    @app.get("/api/v1/ext/feasible/risk.csv")
    def feasible_risk_csv(run_id: str | None = None, solution_id: str | None = None) -> Any:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")
        rows, _ = guard(lambda: risk_rows(rid, sid))
        name = f"inceleme_listesi_{_safe(rid[-24:])}_{_safe(sid)}.csv"
        return Response(content=risk_csv(rows), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"',
                                 "X-Paretiz-Provenance-Status": "exploratory"})

    @app.get("/api/v1/ext/feasible/risk.xlsx")
    def feasible_risk_xlsx(run_id: str | None = None, solution_id: str | None = None) -> Any:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")
        rows, res = guard(lambda: risk_rows(rid, sid))
        block = prov(f"Portföy inceleme listesi: {sid}", rid)
        meta = [("run_id", rid), ("solution_id", sid), ("status", block["status_label"]), ("computed_at", block["computed_at"]),
                ("constraint_audit_passed", str(res["constraint_audit"]["passed"])),
                ("cost_model", f"c_acq={res['cost_model']['c_acq']}, c_clear={res['cost_model']['c_clear']} ({res['cost_model'].get('calibration_status')})")]
        meta += [(f"assumption_{i + 1}", text) for i, text in enumerate(ASSUMPTIONS_TR)]
        body = guard(lambda: risk_xlsx(rows, meta))
        name = f"inceleme_listesi_{_safe(rid[-24:])}_{_safe(sid)}.xlsx"
        return Response(content=body, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})
