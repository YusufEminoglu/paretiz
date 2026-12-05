"""Karar Panosu / Decision Cockpit API routes (``/api/v1/ext/cockpit/*``).

One aggregation route over the engines other extensions already hold on
``app.state`` (robustness, equity, standards, sites; resolved lazily at request
time because this module registers before them), plus the same payload as a
multi-sheet XLSX workbook. Each tile is isolated: a tile that cannot be built
reports "Veri yok" and its reason. Computation lives in :mod:`engine.ext_cockpit`.
"""

from __future__ import annotations

import json
import re
from typing import Any

from engine.ext_cockpit import (MODES, PLAN_STANDARD_M2, ROBUST_THRESHOLD, SHEETS, CockpitEngine, CockpitInvalid,
                                CockpitNotFound, build_xlsx, workbook_sheets)

ASSUMPTIONS_TR = [
    "Yalnız yayımlanmış paretiz_core koşuları ve mevcut araç motorları okunur; yeni optimizasyon, tahsis ya da sıralama yapılmaz.",
    "Cephe özeti çözüm sayısı ve amaç aralıklarıdır; diz noktası ya da en iyi çözüm seçilmez.",
    "Mevcut durum: S0000 tahsisinden hizmet payı ve 5 dk kuralı vekili (engine.ext_equity); yaya yakınlığı ve m²/kişi engine.ext_standards'tan.",
    f"Plan standardı 10 m²/kişi (MPYY 2014, Ek-2) mevcut gündelik park envanterine göre okunur ({PLAN_STANDARD_M2:g} m²/kişi).",
    f"Sağlamlık sınıfları eşik {ROBUST_THRESHOLD:g} ile kipin birleşik koşusu ve duyarlılık senaryolarından okunur (engine.ext_robust).",
    "Portföy etapları 'saglamlik' kuralı ve 3 eşit bütçeli etapla kurulur (engine.ext_phasing); maliyet bağıl vekildir.",
    "Bir pano kurulamazsa 'Veri yok' ve nedeni yazılır; eksik değer asla 0 ile doldurulmaz.",
]


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_")[:60] or "pano"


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

    def robust() -> Any:
        from engine.ext_robust import RobustData

        return state("ext_robust", lambda: RobustData(ctx.final_runs, ctx.thesis_root))

    def explorer() -> Any:
        inst = getattr(robust(), "_explorer", None)
        if inst is not None:
            return inst
        from engine.run_explorer import RunExplorer

        return state("ext_cockpit_explorer", lambda: RunExplorer(ctx.final_runs, ctx.thesis_root))

    def equity() -> Any:
        from engine.ext_equity import EquityData

        return state("ext_equity", lambda: EquityData(ctx.thesis_root, sites(), ctx.final_runs, explorer()))

    def standards() -> Any:
        from engine.ext_standards import StandardsData

        return state("ext_standards", lambda: StandardsData(ctx.thesis_root, sites(), ctx.final_runs))

    def phasing() -> Any:
        from engine.ext_phasing import PhasingEngine

        inst = getattr(app.state, "ext_cockpit_phasing", None)
        if inst is None or inst.sites is not sites():
            inst = PhasingEngine(ctx.final_runs, sites())
            app.state.ext_cockpit_phasing = inst
        return inst

    engine = CockpitEngine(ctx.final_runs, explorer=explorer, robust=robust, equity=equity, standards=standards,
                           phasing=phasing, sites=sites)
    app.state.ext_cockpit = engine

    def prov(method: str, run_id: str | None = None) -> dict[str, Any]:
        inputs = ([f"published_run:{run_id}"] if run_id else ["published_final_runs"]) + [
            "engine.ext_robust", "engine.ext_equity", "engine.ext_standards", "engine.ext_phasing", "data/paper01/a01_fur_mahalle.parquet"]
        return ctx.provenance(method=method, engine="engine.ext_cockpit", inputs=inputs, status="exploratory",
                              assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except CockpitNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except CockpitInvalid as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Karar panosu kurulamadı: {exc}") from exc

    def lang_of(lang: str | None) -> str:
        value = (lang or "tr").strip().lower()
        if value not in ("tr", "en"):
            raise CockpitInvalid("lang: tr | en")
        return value

    @app.get("/api/v1/ext/cockpit/status")
    def cockpit_status() -> dict[str, Any]:
        def build() -> dict[str, Any]:
            runs = {}
            for mode in MODES:
                try:
                    runs[mode] = robust()._find_assembled_run_id(mode)
                except Exception:  # noqa: BLE001
                    runs[mode] = None
            return {"ready": True, "modes": list(MODES), "assembled_runs": runs, "sheets": list(SHEETS),
                    "threshold": ROBUST_THRESHOLD, "plan_standard_m2": PLAN_STANDARD_M2,
                    "provenance": prov("Karar panosu durumu")}
        return guard(build)

    @app.get("/api/v1/ext/cockpit/summary")
    def cockpit_summary(mode: str | None = None, run_id: str | None = None, solution_id: str | None = None) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            res = engine.summary(mode, run_id, solution_id)
            return {**res, "provenance": prov(f"Karar panosu özeti ({res['mode']}{', ' + res['solution_id'] if res['solution_id'] else ''})",
                                              res["run_id"])}
        return guard(build)

    @app.get("/api/v1/ext/cockpit/sensitivity")
    def cockpit_sensitivity(mode: str | None = "gundelik") -> dict[str, Any]:
        def build() -> dict[str, Any]:
            res = engine.sensitivity(mode)
            block = prov(f"Duyarlılık: {res['mode']} kipi yayımlanmış cepheleri", res.get("assembled_run_id"))
            block["source_run_ids"] = res.get("source_run_ids") or []
            return {**res, "provenance": block}
        return guard(build)

    @app.get("/api/v1/ext/cockpit/summary.xlsx")
    def cockpit_xlsx(mode: str | None = None, run_id: str | None = None, solution_id: str | None = None, lang: str | None = "tr") -> Any:
        def build() -> Any:
            lg = lang_of(lang)
            res = engine.summary(mode, run_id, solution_id)
            body = build_xlsx(workbook_sheets(res, lg))
            block = prov("Karar panosu çalışma kitabı", res["run_id"])
            header = json.dumps({k: block[k] for k in ("method", "engine", "status", "computed_at", "run_id") if k in block}, ensure_ascii=True)
            stem = "decision-cockpit" if lg == "en" else "karar-panosu"
            name = f"paretiz-{stem}-{_safe(res['run_id'][:40])}{'-' + _safe(res['solution_id']) if res['solution_id'] else ''}.xlsx"
            return Response(body, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Paretiz-Provenance": header,
                                     "Cache-Control": "no-store"})
        return guard(build)
