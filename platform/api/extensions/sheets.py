"""Müdahale Föyleri / Intervention Sheets API routes (``/api/v1/ext/sheets/*``).

One A4 project sheet per intervention of a published portfolio (or a typed list
of at most 60 candidates), after a cover and an index page. Large sets run as a
polled job. Every figure is read from the sites, robustness, shade and run
explorer engines already held on ``app.state`` (resolved at request time);
nothing is optimised or ranked. Computation lives in :mod:`engine.ext_sheets`.
"""

from __future__ import annotations

import json
import re
from typing import Any

from engine.placenames import district_name, mahalle_name
from engine.ext_sheets import (MAX_ACTIVE_JOBS, MAX_PORTFOLIO, MAX_TYPED, SheetsBusy, SheetsData, SheetsInvalid, SheetsJobs, SheetsNotFound,
                               log, normalize_lang, preview_png, safe_reason, sheets_pdf)

ASSUMPTIONS_TR = [
    "Yalnız yayımlanmış koşu sözleşmeleri ve veri katmanları okunur; yeni optimizasyon ya da sıralama yapılmaz.",
    "Nüfus 400/800 m: talep düğümleri, aday alanının tamponu içinde (EPSG:5253, Öklid); en yakın park uzaklığı düz mesafedir.",
    "Tek başına ekleme etkisi: yayımlanmış yaya OD'si üzerinde 5/10/15 dk içine yeni giren nüfus (engine.ext_sites); kapasiteli modelin U amacı değildir.",
    "Seçim payları kiplerin birleşik koşularının temel cephesinden, sağlamlık sınıfı eşik 0,5 ile okunur (engine.ext_robust).",
    "Gölge özeti 25 Temmuz için düz çatılı prizma varsayımıyla hesaplanır (engine.ext_shade); 2 saniyede bitmezse Veri yok yazılır.",
    "Maliyet bağıl vekildir (relative_proxy_only). Eksik değer 'Veri yok' olarak yazılır, asla 0 ile doldurulmaz.",
]


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value or "")).strip("_")[:60] or "foy"


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException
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

    def shade() -> Any:
        from engine.ext_shade import ShadeData

        return state("ext_shade", lambda: ShadeData(ctx.spatial, ctx.thesis_root, ctx.platform_root))

    def explorer() -> Any:
        inst = getattr(robust(), "_explorer", None)
        if inst is not None:
            return inst
        from engine.run_explorer import RunExplorer

        return state("ext_sheets_explorer", lambda: RunExplorer(ctx.final_runs, ctx.thesis_root))

    data = SheetsData(ctx.final_runs, sites=sites, robust=robust, shade=shade, explorer=explorer)
    jobs = SheetsJobs(data)
    app.state.ext_sheets = data
    app.state.ext_sheets_jobs = jobs

    def prov(method: str, run_id: str | None = None) -> dict[str, Any]:
        inputs = ([f"published_run:{run_id}"] if run_id else ["published_final_runs"]) + [
            "engine.ext_sites", "engine.ext_robust", "engine.ext_shade", "spatial:binalar_ibb", "spatial:yollar_ibb", "spatial:park_envanteri"]
        return ctx.provenance(method=method, engine="engine.ext_sheets", inputs=inputs, status="exploratory",
                              assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except SheetsNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except SheetsInvalid as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SheetsBusy as exc:
            raise HTTPException(status_code=429, detail=str(exc), headers={"Retry-After": "10"}) from exc
        except (ImportError, OSError) as exc:
            log.exception("sheets data unavailable")
            raise HTTPException(status_code=503, detail=f"Föy verisi okunamadı: {safe_reason(exc)}") from exc

    def header(run: Any) -> str:
        block = prov("Müdahale föyleri", run.run_id if run is not None else None)
        return json.dumps({k: block[k] for k in ("method", "engine", "status", "computed_at", "run_id") if k in block}, ensure_ascii=True)

    def filename(req: dict[str, Any], lang: str) -> str:
        stem = "intervention-sheets" if lang == "en" else "mudahale-foyleri"
        tag = req.get("solution_id") or f"{len(req['ids'])}-aday"
        return f"paretiz-{stem}-{_safe(tag)}.pdf"

    @app.get("/api/v1/ext/sheets/status")
    def sheets_status(warm: bool = False) -> dict[str, Any]:
        if warm:
            try:
                data.warm()
            except Exception:  # noqa: BLE001 - status still answers
                pass
        return {"ready": True, "max_typed": MAX_TYPED, "max_portfolio": MAX_PORTFOLIO, "shade_day": "07-25",
                "jobs": len(jobs.jobs), "active_jobs": jobs.active(), "max_active_jobs": MAX_ACTIVE_JOBS, "provenance": prov("Müdahale föyleri aracı durumu")}

    @app.get("/api/v1/ext/sheets/resolve")
    def sheets_resolve(run_id: str | None = None, solution_id: str | None = None, candidates: str | None = None) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            req = data.resolve(run_id, solution_id, candidates)
            pool = data.sites().pool()
            rows = []
            for cid in req["ids"]:
                r = pool.loc[cid] if cid in pool.index else None
                rows.append({"candidate_id": cid, "kind": r.get("candidate_type") if r is not None else None,
                             "ilce": r.get("ilce_key") if r is not None else None, "mahalle": r.get("mahalle") if r is not None else None,
                             "ilce_ad": district_name(r.get("ilce_key")) if r is not None else None,
                             "mahalle_ad": mahalle_name(unit_id=r.get("unit_id")) if r is not None else None})
            run = req.get("run")
            return {"n": len(req["ids"]), "source": req["source"], "run_id": run.run_id if run is not None else None,
                    "solution_id": req.get("solution_id"), "candidates": rows, "provenance": prov("Föy listesi", run.run_id if run else None)}
        return guard(build)

    @app.get("/api/v1/ext/sheets/sheets.pdf")
    def sheets_sync(run_id: str | None = None, solution_id: str | None = None, candidates: str | None = None,
                    lang: str | None = "tr") -> Any:
        """Synchronous build for short lists (≤ 12); the panel uses the job routes."""
        def build() -> Any:
            lg = normalize_lang(lang)
            req = data.resolve(run_id, solution_id, candidates)
            if len(req["ids"]) > 12:
                raise SheetsInvalid("12'den çok föy için iş (POST /api/v1/ext/sheets/jobs) kullanın.")
            pdf, meta = sheets_pdf(data, req, lg)
            return Response(pdf, media_type="application/pdf", headers={
                "Content-Disposition": f'attachment; filename="{filename(req, lg)}"', "Content-Language": lg,
                "X-Paretiz-Provenance": header(req.get("run")), "X-Sheets-Seconds": str(meta["seconds"]),
                "X-Sheets-Per-Sheet-Seconds": str(meta["per_sheet_s"]), "X-Sheets-Failed": ",".join(meta["failed"]),
                "Cache-Control": "no-store"})
        return guard(build)

    @app.post("/api/v1/ext/sheets/jobs")
    def sheets_job_start(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            if not isinstance(payload, dict):
                raise SheetsInvalid("İstek gövdesi JSON nesnesi olmalıdır.")
            lg = normalize_lang(payload.get("lang"))
            req = data.resolve(payload.get("run_id"), payload.get("solution_id"), payload.get("candidates"))
            return {**jobs.start(req, lg), "provenance": prov("Müdahale föyleri işi", req["run"].run_id if req.get("run") else None)}
        return guard(build)

    @app.get("/api/v1/ext/sheets/jobs/{job_id}")
    def sheets_job(job_id: str) -> dict[str, Any]:
        return guard(lambda: jobs.public(jobs.get(job_id)))

    @app.get("/api/v1/ext/sheets/jobs/{job_id}/pdf")
    def sheets_job_pdf(job_id: str) -> Any:
        job = guard(lambda: jobs.get(job_id))
        if job["pdf"] is None:
            raise HTTPException(status_code=409, detail="Föyler henüz hazır değil." if job["status"] != "error" else f"Föyler üretilemedi: {job['error']}")
        stem = "intervention-sheets" if job["lang"] == "en" else "mudahale-foyleri"
        tag = job.get("solution_id") or f"{job['total']}-aday"
        return Response(job["pdf"], media_type="application/pdf", headers={
            "Content-Disposition": f'attachment; filename="paretiz-{stem}-{_safe(tag)}.pdf"', "Content-Language": job["lang"],
            "X-Sheets-Failed": ",".join(job.get("failed") or [])})

    @app.get("/api/v1/ext/sheets/preview.png")
    def sheets_preview(candidate_id: str | None = None, run_id: str | None = None, lang: str | None = "tr") -> Any:
        def build() -> Any:
            lg = normalize_lang(lang)
            req = data.resolve(run_id, None, candidate_id)
            if len(req["ids"]) != 1:
                raise SheetsInvalid("Ön izleme için tek bir candidate_id verin.")
            png = preview_png(data, req["ids"][0], req.get("run"), lg)
            return Response(png, media_type="image/png", headers={"Cache-Control": "no-store", "X-Paretiz-Provenance": header(req.get("run"))})
        return guard(build)
