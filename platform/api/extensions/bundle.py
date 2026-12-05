"""Teslim Paketi / Delivery Package API routes (``/api/v1/ext/bundle/*``).

One ZIP for one published Pareto portfolio (run_id + solution_id): README with the
claim boundary and identifiers, the Karar Dosyası (PDF + HTML), the Karar Panosu
workbook, a GeoPackage, the phasing CSV, optional ilçe atlases, and a MANIFEST.json
with the SHA-256 of every file. Built as a background job (progress, cancel); the
engines of the other extensions are resolved from ``app.state`` at request time
because this module registers before most of them. Computation lives in
:mod:`engine.ext_bundle`.
"""
from __future__ import annotations

from typing import Any

from engine.ext_bundle import (GPKG_LAYERS, ITEMS, KEEP_JOBS, MAX_ACTIVE_JOBS, MAX_BYTES, BundleBusy, BundleEngine, BundleInvalid,
                               BundleNotFound, _reason, log, sweep_stale)

ASSUMPTIONS_TR = [
    "Yalnız yayımlanmış paretiz_core koşu sözleşmeleri ve mevcut araç motorları okunur; yeni optimizasyon, tahsis ya da sıralama yapılmaz.",
    "Portföy Pareto kümesinin bir üyesidir; en iyi ya da önerilen olarak işaretlenmez.",
    "Her parça ayrı kurulur; kurulamayan parça README'de 'oluşturulamadı: neden' olarak yazılır, paket yine üretilir.",
    "GeoPackage katmanları EPSG:5253 (analitik) ve EPSG:4326 (web) kopyalarıyla yazılır; eksik değerler NULL kalır.",
    "MANIFEST.json her dosyanın SHA-256 özetini ve boyutunu listeler.",
]


def register(app: Any, ctx: Any) -> None:
    from contextlib import asynccontextmanager

    from fastapi import Body, HTTPException
    from fastapi.responses import FileResponse
    from starlette.background import BackgroundTask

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

        return state("ext_bundle_explorer", lambda: RunExplorer(ctx.final_runs, ctx.thesis_root))

    def equity() -> Any:
        from engine.ext_equity import EquityData

        return state("ext_equity", lambda: EquityData(ctx.thesis_root, sites(), ctx.final_runs, explorer()))

    def standards() -> Any:
        from engine.ext_standards import StandardsData

        return state("ext_standards", lambda: StandardsData(ctx.thesis_root, sites(), ctx.final_runs))

    def phasing() -> Any:
        inst = getattr(app.state, "ext_cockpit_phasing", None) or getattr(app.state, "ext_dossier_phasing", None)
        if inst is not None and inst.sites is sites():
            return inst
        from engine.ext_phasing import PhasingEngine

        inst = getattr(app.state, "ext_bundle_phasing", None)
        if inst is None or inst.sites is not sites():
            inst = PhasingEngine(ctx.final_runs, sites())
            app.state.ext_bundle_phasing = inst
        return inst

    providers = {
        "dossier": lambda: getattr(app.state, "ext_dossier", None),
        "cockpit": lambda: getattr(app.state, "ext_cockpit", None),
        "atlas": lambda: getattr(app.state, "ext_atlas", None),
        "sites": sites, "robust": robust, "equity": equity, "standards": standards, "phasing": phasing,
    }
    engine = BundleEngine(ctx.final_runs, providers, platform_root=ctx.platform_root)
    app.state.ext_bundle = engine
    # Work dir is created lazily on the first job. Stale package dirs of earlier processes (> 24 h) are swept once here.
    try:
        app.state.ext_bundle_sweep = sweep_stale()
    except Exception:  # noqa: BLE001 - housekeeping must never block start-up
        log.exception("bundle temp sweep failed")
        app.state.ext_bundle_sweep = {"removed": 0, "bytes": 0}

    # Remove this process's work dir at shutdown (atexit is also registered when the dir is created).
    # Recent FastAPI versions have no add_event_handler; wrap the router's lifespan instead (see zz_warmup).
    inner = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(a: Any):  # type: ignore[no-untyped-def]
        try:
            async with inner(a) as maybe_state:
                yield maybe_state
        finally:
            engine.close()

    app.router.lifespan_context = lifespan

    def prov(method: str, run_id: str | None = None) -> dict[str, Any]:
        inputs = ([f"published_run:{run_id}"] if run_id else ["published_final_runs"]) + [
            "engine.ext_dossier", "engine.ext_cockpit", "engine.ext_equity", "engine.ext_standards", "engine.ext_robust",
            "engine.ext_phasing", "engine.ext_atlas", "03_data_repository/02_interim/thesis_final/tf_candidates.parquet",
            "data/paper01/a01_fur_mahalle.parquet"]
        return ctx.provenance(method=method, engine="engine.ext_bundle", inputs=inputs, status="exploratory",
                              assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except BundleNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except BundleInvalid as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except BundleBusy as exc:
            raise HTTPException(status_code=429, detail=str(exc), headers={"Retry-After": "15"}) from exc
        except (ImportError, OSError) as exc:
            log.exception("bundle request failed")
            raise HTTPException(status_code=503, detail=f"Teslim paketi kurulamadı: {_reason(exc)}") from exc

    def public(job: dict[str, Any]) -> dict[str, Any]:
        return {**engine.public(job), "provenance": prov("Teslim paketi işi", job.get("run_id"))}

    @app.get("/api/v1/ext/bundle/status")
    def bundle_status() -> dict[str, Any]:
        return {"ready": True, "items": list(ITEMS), "gpkg_layers": list(GPKG_LAYERS), "keep_jobs": KEEP_JOBS,
                "max_bytes": MAX_BYTES, "max_active_jobs": MAX_ACTIVE_JOBS, "active_jobs": engine.active(), "jobs": engine.listing(), "provenance": prov("Teslim paketi aracı durumu")}

    @app.post("/api/v1/ext/bundle/jobs")
    def bundle_start(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            job = engine.start(payload.get("run_id"), payload.get("solution_id"), payload.get("lang", "tr"),
                               payload.get("include_atlas", False), payload.get("readme_en", False))
            return {**job, "provenance": prov("Teslim paketi işi başlatıldı", job["run_id"])}
        return guard(build)

    @app.get("/api/v1/ext/bundle/jobs/{job_id}")
    def bundle_job(job_id: str) -> dict[str, Any]:
        return guard(lambda: public(engine.get(job_id)))

    @app.post("/api/v1/ext/bundle/jobs/{job_id}/cancel")
    def bundle_cancel(job_id: str) -> dict[str, Any]:
        return guard(lambda: {**engine.cancel(job_id), "provenance": prov("Teslim paketi işi iptal")})

    @app.get("/api/v1/ext/bundle/jobs/{job_id}/download")
    def bundle_download(job_id: str) -> Any:
        def build() -> Any:
            job = engine.download_begin(job_id)  # pinned: purge skips it until the stream ends
            try:
                if job["status"] != "done" or not engine.public(job)["ready"]:
                    raise HTTPException(status_code=409, detail=f"Paket hazır değil (durum: {job['status']}).")
                return FileResponse(job["zip"], media_type="application/zip", filename=job["zip_name"],
                                    headers={"Cache-Control": "no-store", "X-Paretiz-Status": "exploratory",
                                             "X-Bundle-Contract-Sha256": str(job.get("contract_sha256") or "")},
                                    background=BackgroundTask(engine.download_end, job_id))
            except BaseException:
                engine.download_end(job_id)
                raise
        return guard(build)
