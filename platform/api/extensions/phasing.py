"""Portföy Etaplama / Portfolio Phasing API routes (``/api/v1/ext/phasing/*``).

Exploratory implementation scheduling of an already selected published Pareto
portfolio (``run_id`` + ``solution_id``) across 2..6 budget phases. No new
portfolio is optimised and no ordering or solution is labelled "best / optimal /
recommended". Reuses :class:`engine.ext_sites.SitesData` lazily via
``app.state.ext_sites`` so network and pool tables are loaded only once.
"""

from __future__ import annotations

import re
from typing import Any

from engine.ext_phasing import (
    MAX_PHASES,
    MIN_PHASES,
    RULE_META,
    RULES,
    THRESHOLDS_S,
    PhasingEngine,
    PhasingUnavailable,
    SolutionNotFound,
    plan_to_csv,
)
from engine.ext_sites import SitesData, SitesUnavailable
from engine.final_runs import ContractInvalid, FinalRunNotFound

ASSUMPTIONS_TR = [
    "Keşifsel zamanlama: yayımlanmış bir Pareto portföyünün seçili adaylarını dönem bütçelerine böler; yeni optimizasyon veya portföy üretimi yapılmaz.",
    "Hiçbir etaplama kuralı veya portföy 'en iyi / optimal / önerilen' olarak etiketlenmez; seçim kullanıcıya aittir.",
    "Maliyet: sözleşmedeki bağıl maliyet vekili q_j (birim: relative_proxy_only — asla TL değildir). Eksik değer 'Veri yok' kalır.",
    "Erişim kazancı / maliyet (erisim_maliyet) kuralı ve etap sonu kümülatif erişim eğrileri, yayımlanmış yaya OD'si üzerinde ext_sites keşifsel ölçüsüyle hesaplanır; kapasiteli modelin U amacı değildir.",
]


def _safe_filename_part(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value or "")).strip("_")
    return cleaned[:64] or "plan"


def _parse_plan_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("İstek gövdesi JSON nesnesi olmalıdır.")
    run_id = payload.get("run_id")
    solution_id = payload.get("solution_id")
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("run_id zorunludur.")
    if not isinstance(solution_id, str) or not solution_id.strip():
        raise ValueError("solution_id zorunludur.")

    out: dict[str, Any] = {
        "run_id": run_id.strip(),
        "solution_id": solution_id.strip(),
        "n_phases": payload.get("n_phases"),
        "budget_shares": payload.get("budget_shares"),
        "custom_order": payload.get("custom_order"),
        "mode": payload.get("mode"),
        "threshold_s": payload.get("threshold_s"),
    }
    if "rule" in payload and payload["rule"] is not None:
        out["rule"] = payload["rule"]
    return out


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException, Response

    def get_sites() -> SitesData:
        existing = getattr(app.state, "ext_sites", None)
        if existing is not None:
            return existing
        created = SitesData(ctx.thesis_root, ctx.platform_root)
        app.state.ext_sites = created
        return created

    def get_engine() -> PhasingEngine:
        return PhasingEngine(ctx.final_runs, get_sites())

    def prov(method: str, *, run_id: str | None = None, extra: list[str] | None = None) -> dict[str, Any]:
        return ctx.provenance(
            method=method,
            engine="engine.ext_phasing",
            inputs=get_sites().inputs() + ([f"published_run:{run_id}"] if run_id else []),
            status="exploratory",
            assumptions=ASSUMPTIONS_TR + (extra or []),
            run_id=run_id,
        )

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except (FinalRunNotFound, SolutionNotFound) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ValueError, ContractInvalid) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (SitesUnavailable, PhasingUnavailable, ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/ext/phasing/status")
    def phasing_status(warm: bool = False) -> dict[str, Any]:
        sites = get_sites()
        if warm:
            sites.warm()
        return {
            **sites.status(),
            "min_phases": MIN_PHASES,
            "max_phases": MAX_PHASES,
            "thresholds_s": list(THRESHOLDS_S),
            "cost_unit": "relative_proxy_only",
            "rules": [
                {"key": k, "label_tr": RULE_META[k]["tr"], "label_en": RULE_META[k]["en"]}
                for k in RULES
            ],
            "provenance": prov("Etaplama modülü durumu ve kural kataloğu"),
        }

    @app.post("/api/v1/ext/phasing/plan")
    def phasing_plan(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            args = _parse_plan_payload(payload)
            result = get_engine().plan(
                run_id=args["run_id"],
                solution_id=args["solution_id"],
                rule=args.get("rule", "saglamlik"),
                n_phases=args["n_phases"],
                budget_shares=args["budget_shares"],
                custom_order=args["custom_order"],
                mode=args["mode"],
                threshold_s=args["threshold_s"],
                include_geojson=True,
            )
            result["provenance"] = prov(
                f"Portföy etaplama ({result['rule']}, {result['n_phases']} etap, {result['mode']})",
                run_id=result["run_id"],
            )
            return result

        return guard(build)

    @app.post("/api/v1/ext/phasing/compare-rules")
    def phasing_compare_rules(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            args = _parse_plan_payload(payload)
            result = get_engine().compare_rules(
                run_id=args["run_id"],
                solution_id=args["solution_id"],
                n_phases=args["n_phases"],
                budget_shares=args["budget_shares"],
                custom_order=args["custom_order"],
                mode=args["mode"],
                threshold_s=args["threshold_s"],
            )
            result["provenance"] = prov(
                f"Dört etaplama kuralının kümülatif erişim eğrisi karşılaştırması ({result['mode']})",
                run_id=result["run_id"],
            )
            return result

        return guard(build)

    @app.post("/api/v1/ext/phasing/plan.csv")
    def phasing_plan_csv(payload: dict[str, Any] = Body(...)) -> Any:
        def build() -> Any:
            args = _parse_plan_payload(payload)
            result = get_engine().plan(
                run_id=args["run_id"],
                solution_id=args["solution_id"],
                rule=args.get("rule", "saglamlik"),
                n_phases=args["n_phases"],
                budget_shares=args["budget_shares"],
                custom_order=args["custom_order"],
                mode=args["mode"],
                threshold_s=args["threshold_s"],
                include_geojson=False,
            )
            csv_text = plan_to_csv(result)
            fname = (
                f"paretiz_etaplama_{_safe_filename_part(result['run_id'])}"
                f"_{_safe_filename_part(result['solution_id'])}_{_safe_filename_part(result['rule'])}.csv"
            )
            return Response(
                content=csv_text,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{fname}"'},
            )

        return guard(build)
