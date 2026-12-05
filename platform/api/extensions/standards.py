"""Yeşil Alan Standartları / Green-Space Standards API routes (``/api/v1/ext/standards/*``).

Read-only, exploratory comparison of existing daily parks and an optional
published Pareto portfolio against per-capita area, walking/Euclidean proximity
and park size-tier standards. Nothing is optimised or labelled best/optimal/
recommended. Computation lives in :mod:`engine.ext_standards`.
"""
from __future__ import annotations

import json
import re
from typing import Any

from engine.ext_sites import SitesData, SitesUnavailable
from engine.ext_standards import (
    AREA_DEFINITION_TR,
    EMERGENCY_SCENARIO,
    STANDARDS_MODES,
    SIZE_TIERS,
    UPGRADE_RULE_TR,
    StandardsData,
    StandardsNotFound,
    StandardsUnavailable,
    default_rules,
    evaluation_to_csv,
)
from engine.final_runs import ContractInvalid

ASSUMPTIONS_TR = [
    "Keşifsel standart okuması: yeni optimizasyon yapılmaz; hiçbir çözüm 'en iyi / optimal / önerilen' olarak işaretlenmez.",
    AREA_DEFINITION_TR,
    "Nüfus: bina nüfusunun ağ düğümlerine aktarılmış hâli (tf_demand_nodes.d_n); düğümü olmayan 4 mahalle 'Veri yok' (null) kalır, asla 0 yazılmaz.",
    "MPYY 10 m²/kişi ölçüsü: Mekânsal Planlar Yapım Yönetmeliği (2014, Ek-2) — planlama standardı, mevcut alan ölçüsüdür.",
    "9 m²/kişi eşiği: sıkça atıf yapılan WHO değeridir; resmî bir WHO standardı olduğu iddia edilmez.",
    "Yaya ağı yakınlığı: yayımlanmış OD tabanı (tf_od_node_facility, 1800 s kesim, N0 4,5 km/sa); sonra = min(taban, portföy adayları). Öklid 300 m ise EPSG:5253 düzlem mesafesidir.",
    "3-30-300 kuralının '3' (görünür ağaç) ve '30' (%30 ağaç taç örtüsü) bileşenleri ağaç verisi gerektirdiğinden 'Veri yok' olarak raporlanır.",
    UPGRADE_RULE_TR,
]


ASSUMPTIONS_EMERGENCY_TR = [
    "Keşifsel afet standardı okuması: yeni optimizasyon yapılmaz; hiçbir çözüm 'en iyi / optimal / önerilen' olarak işaretlenmez.",
    EMERGENCY_SCENARIO["usable_area_source_tr"],
    "Kapasitesi 0 olan mevcut açık alanlar (K_S2 = 0) kapasitesiz site olarak 0 m² sayılır; eksik veri değildir. Nüfusu olmayan mahalleler 'Veri yok' kalır.",
    "1,5 m²/kişi AFAD toplanma alanı planlama referansıdır (1,0 ve 2,5 m²/kişi duyarlılık değişkenleri); yasal uyum denetimi değildir.",
    "Afet yürüyüş erişimi: N1 bozulmuş ağ (eğim + enkaz yavaşlaması), düğüm süresi = OD cost_s_N1 + tf_demand_nodes.connector_s_mean (tahsis maliyeti kuralı). Taban arz tf_facilities_existing'in tamamıdır.",
    "Portföy: create ve upgrade adaylarının her ikisi de dK_S2 kapasitesi ve usable_m2_S2 alanı ekler; erişimde min(taban, aday) kuralı uygulanır.",
]


def _mode(mode: str | None) -> str:
    value = (mode or "daily").strip()
    if value not in STANDARDS_MODES:
        raise ValueError("mode 'daily' veya 'emergency' olmalıdır.")
    return value


def _safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value or "")).strip("_")
    return cleaned[:64] or "taban"


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException, Response

    sites = getattr(app.state, "ext_sites", None)
    if sites is None:
        sites = SitesData(ctx.thesis_root, ctx.platform_root)
        app.state.ext_sites = sites
    data = StandardsData(ctx.thesis_root, sites, ctx.final_runs)
    app.state.ext_standards = data

    def prov(method: str, *, run_id: str | None = None, extra: list[str] | None = None, mode: str = "daily") -> dict[str, Any]:
        emergency = mode == "emergency"
        inputs = (data.emergency_inputs() if emergency else data.inputs()) + ([f"published_run:{run_id}"] if run_id else [])
        return ctx.provenance(
            method=method,
            engine="engine.ext_standards",
            inputs=inputs,
            status="exploratory",
            assumptions=(ASSUMPTIONS_EMERGENCY_TR if emergency else ASSUMPTIONS_TR) + (extra or []),
            run_id=run_id,
        )

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except StandardsNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (ValueError, ContractInvalid) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (StandardsUnavailable, SitesUnavailable, ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/ext/standards/status")
    def standards_status(warm: bool = False) -> dict[str, Any]:
        if warm:
            data.warm()
        return {
            **data.status(),
            "rules_count": len(default_rules()),
            "tiers_count": len(SIZE_TIERS),
            "analytic_crs": "EPSG:5253",
            "display_crs": "EPSG:4326",
            "provenance": prov("Yeşil alan standartları modülü durumu"),
        }

    @app.get("/api/v1/ext/standards/rules")
    def standards_rules(mode: str = "daily") -> dict[str, Any]:
        def build() -> dict[str, Any]:
            m = _mode(mode)
            if m == "emergency":
                return {
                    "mode": m,
                    "rules": default_rules(m),
                    "tiers": [],
                    "area_definition": EMERGENCY_SCENARIO["usable_area_source_tr"],
                    "upgrade_rule": "Afet kipinde create ve upgrade adaylarının her ikisi de dK_S2 kapasitesi (usable_m2_S2 alanı) ekler.",
                    "scenario": EMERGENCY_SCENARIO["scenario"],
                    "crs": {"analytic": "EPSG:5253", "display": "EPSG:4326"},
                    "provenance": prov("Afet (toplanma alanı) standartları kural kümesi ve kaynakları", mode=m),
                }
            return {
                "rules": default_rules(),
                "tiers": list(SIZE_TIERS),
                "area_definition": AREA_DEFINITION_TR,
                "upgrade_rule": UPGRADE_RULE_TR,
                "crs": {"analytic": "EPSG:5253", "display": "EPSG:4326"},
                "provenance": prov("Varsayılan yeşil alan standartları kural kümesi ve kaynakları"),
            }

        return guard(build)

    @app.get("/api/v1/ext/standards/evaluate")
    def standards_evaluate(
        scale: str = "mahalle",
        run_id: str | None = None,
        solution_id: str | None = None,
        rules: str | None = None,
        mode: str = "daily",
    ) -> dict[str, Any]:
        rid = (run_id or "").strip() or None
        sid = (solution_id or "").strip() or None

        def build() -> dict[str, Any]:
            m = _mode(mode)
            res = data.evaluate(
                scale=scale,
                run_id=rid,
                solution_id=sid,
                rules=rules,
                mode=m,
                include_geometry=(scale == "mahalle"),
            )
            label = f"{rid}/{sid}" if rid and sid else "mevcut durum"
            title = "Afet toplanma alanı standartları değerlendirmesi" if m == "emergency" else "Yeşil alan standartları değerlendirmesi"
            res["provenance"] = prov(f"{title} ({scale}, {label})", run_id=rid, mode=m)
            return res

        return guard(build)

    @app.get("/api/v1/ext/standards/summary")
    def standards_summary(
        run_id: str | None = None,
        solution_id: str | None = None,
        rules: str | None = None,
        mode: str = "daily",
    ) -> dict[str, Any]:
        rid = (run_id or "").strip() or None
        sid = (solution_id or "").strip() or None

        def build() -> dict[str, Any]:
            m = _mode(mode)
            res = data.summary(run_id=rid, solution_id=sid, rules=rules, mode=m)
            label = f"{rid}/{sid}" if rid and sid else "mevcut durum"
            title = "FUR afet toplanma alanı standartları özeti" if m == "emergency" else "FUR yeşil alan standartları özeti"
            res["provenance"] = prov(f"{title} ({label})", run_id=rid, mode=m)
            return res

        return guard(build)

    @app.get("/api/v1/ext/standards/evaluate.csv")
    def standards_evaluate_csv(
        scale: str = "mahalle",
        run_id: str | None = None,
        solution_id: str | None = None,
        rules: str | None = None,
        mode: str = "daily",
    ) -> Any:
        rid = (run_id or "").strip() or None
        sid = (solution_id or "").strip() or None

        def build() -> Any:
            m = _mode(mode)
            res = data.evaluate(
                scale=scale,
                run_id=rid,
                solution_id=sid,
                rules=rules,
                mode=m,
                include_geometry=False,
            )
            csv_text = evaluation_to_csv(res)
            block = prov(
                f"Yeşil alan standartları CSV ({scale}, {rid}/{sid})" if rid and sid else f"Yeşil alan standartları CSV ({scale}, mevcut durum)",
                run_id=rid,
                mode=m,
            )
            header = json.dumps(
                {k: block[k] for k in ("method", "engine", "status", "computed_at", "run_id") if k in block},
                ensure_ascii=True,
            )
            tag = f"{_safe_filename(rid)}_{_safe_filename(sid)}" if rid and sid else "mevcut"
            fname = f"standartlar_{scale}_{tag}.csv" if m == "daily" else f"standartlar_afet_{scale}_{tag}.csv"
            return Response(
                content=csv_text,
                media_type="text/csv; charset=utf-8",
                headers={
                    "Content-Disposition": f'attachment; filename="{fname}"',
                    "X-Paretiz-Provenance": header,
                },
            )

        return guard(build)
