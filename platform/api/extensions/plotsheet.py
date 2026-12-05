"""Harita Paftası / Map Sheet API routes (``/api/v1/ext/plotsheet/*``).

Server-side vector PDF map sheets in EPSG:5253 at a true standard scale, for a
framed map view, a district, a mahalle, a published portfolio or the whole FUR.
One sheet is built synchronously; an extent that needs several sheets becomes an
index page plus N sheets built as a polled job (at most 30 sheets, at most two
jobs queued or running). Layers are read from the engines already held on
``app.state`` (sites, shade, sheets/roads, robustness, equity, standards);
nothing is optimised or ranked. Computation lives in :mod:`engine.ext_plotsheet`.
"""

from __future__ import annotations

import json
import re
from typing import Any

try:  # module level: route annotations are resolved from the module globals (postponed annotations)
    from fastapi import Request
except ImportError:  # pragma: no cover - create_app reports the missing dependency
    Request = Any  # type: ignore[assignment,misc]

from engine.ext_plotsheet import (BUILDINGS_MAX_SCALE, LAYERS, MAX_ACTIVE_JOBS, MAX_SHEETS, PAPERS, SCALES, THEMATIC, PlotBusy, PlotData,
                                  PlotInvalid, PlotJobs, PlotNotFound, PlotTooLarge, PlotUnavailable, layout, log, parse_request,
                                  plan_public, preview_png, render_pdf, safe_reason)

ASSUMPTIONS_TR = [
    "Pafta EPSG:5253 (TUREF / TM27) grid koordinatlarında gerçek ölçekle çizilir: 100 m zemin = 100/ölçek m kâğıt; %100 boyutta yazdırılmalıdır.",
    "Sınırlar, park envanteri, bina ve yol katmanları İBB verisidir; yeni hesap yapılmaz, katmanlar okunur ve çizilir.",
    "Binalar yalnız 1:5.000 ve daha büyük ölçekte, hiyerarşi 4–5 yolları 1:25.000 ve daha büyük ölçekte çizilir.",
    "Tematik katmanlar Standartlar, Hakkaniyet ve Sağlamlık araçlarının okuduğu yayımlanmış dosyalardan gelir; keşifseldir, tez sonucu değildir.",
    "Eksik değer 'Veri yok' olarak taranır, asla 0 ile doldurulmaz. Hiçbir çözüm en iyi ya da önerilen olarak işaretlenmez.",
]
ASSUMPTIONS_EN = [
    "The sheet is drawn at true scale in EPSG:5253 (TUREF / TM27) grid coordinates: 100 m on the ground = 100/scale m on paper; print at 100%.",
    "Boundaries, park inventory, building and road layers are İBB data; nothing is recomputed, layers are read and drawn.",
    "Buildings are drawn only at 1:5,000 and larger scales, hierarchy 4–5 roads at 1:25,000 and larger scales.",
    "Thematic layers come from the published files read by the Standards, Equity and Robustness tools; they are exploratory, not a thesis result.",
    "A missing value is hatched as 'No data', never filled with 0. No solution is marked as best or recommended.",
]


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value or "")).strip("_")[:60] or "pafta"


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

    def shade() -> Any:
        from engine.ext_shade import ShadeData

        return state("ext_shade", lambda: ShadeData(ctx.spatial, ctx.thesis_root, ctx.platform_root))

    def robust() -> Any:
        from engine.ext_robust import RobustData

        return state("ext_robust", lambda: RobustData(ctx.final_runs, ctx.thesis_root))

    def roads() -> Any:
        sheets = getattr(app.state, "ext_sheets", None)
        if sheets is not None:
            return sheets.roads()
        cached = getattr(app.state, "ext_plotsheet_roads", None)
        if cached is None:
            frame = shade().spatial._load_vector("yollar_ibb")
            keep = [c for c in ("hierarchy_rank",) if c in frame.columns]
            frame = frame[keep + [frame.geometry.name]].to_crs(epsg=5253)
            frame = frame.loc[~frame.geometry.isna() & ~frame.geometry.is_empty].reset_index(drop=True)
            _ = frame.sindex
            app.state.ext_plotsheet_roads = cached = frame
        return cached

    data = PlotData(ctx.final_runs, ctx.platform_root, sites=sites, shade=shade, roads=roads, robust=robust,
                    equity=lambda: getattr(app.state, "ext_equity", None), standards=lambda: getattr(app.state, "ext_standards", None))
    jobs = PlotJobs(data)
    app.state.ext_plotsheet = data
    app.state.ext_plotsheet_jobs = jobs

    def prov(method: str, run_id: str | None = None) -> dict[str, Any]:
        inputs = ["data/paper01/a01_fur_mahalle.parquet", "spatial:park_envanteri", "spatial:binalar_ibb", "spatial:yollar_ibb",
                  "engine.ext_sites (aday havuzu)"]
        if run_id:
            inputs.insert(0, f"published_run:{run_id}")
        block = ctx.provenance(method=method, engine="engine.ext_plotsheet", inputs=inputs, status="exploratory",
                               assumptions=ASSUMPTIONS_TR, run_id=run_id)
        block.setdefault("assumptions_en", ASSUMPTIONS_EN)
        return block

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except PlotNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PlotTooLarge as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except PlotInvalid as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except PlotBusy as exc:
            raise HTTPException(status_code=429, detail=str(exc), headers={"Retry-After": "10"}) from exc
        except (PlotUnavailable, ImportError, OSError) as exc:
            log.exception("plotsheet data unavailable")
            raise HTTPException(status_code=503, detail=f"Pafta verisi okunamadı: {safe_reason(exc)}") from exc

    def header(plan: dict[str, Any]) -> str:
        block = prov("Harita paftası", plan["spec"].get("run_id"))
        keep = {k: block[k] for k in ("method", "engine", "status", "computed_at", "run_id") if k in block}
        return json.dumps({**keep, "scale": plan["scale"], "sheets": len(plan["tiles"])}, ensure_ascii=True)

    def filename(plan: dict[str, Any]) -> str:
        spec = plan["spec"]
        stem = "map-sheet" if spec["lang"] == "en" else "harita-paftasi"
        ext = spec["extent"]
        tag = ext.get("unit_id") or ext.get("ilce") or spec.get("solution_id") or ext["type"]
        return f"paretiz-{stem}-{_safe(tag)}-1_{plan['scale']}-{spec['paper']}.pdf"

    def query(request: Request) -> dict[str, Any]:
        q = dict(request.query_params)
        return q

    @app.get("/api/v1/ext/plotsheet/status")
    def plotsheet_status(warm: bool = False) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            if warm:
                try:
                    data.warm()
                except Exception:  # noqa: BLE001 - status still answers
                    pass
            frames = {f"{p}-{o}": {"page_mm": list(layout(p, o)["page"]), "frame_mm": [round(v, 2) for v in layout(p, o)["frame"]]}
                      for p in PAPERS for o in ("portrait", "landscape")}
            lists = data.lists()
            return {"ready": True, "papers": list(PAPERS), "orientations": ["portrait", "landscape"], "scales": list(SCALES),
                    "layers": list(LAYERS), "thematic": list(THEMATIC), "buildings_max_scale": BUILDINGS_MAX_SCALE,
                    "max_sheets": MAX_SHEETS, "max_active_jobs": MAX_ACTIVE_JOBS, "active_jobs": jobs.active(), "frames": frames,
                    "crs": "EPSG:5253", **lists, "provenance": prov("Harita paftası aracı durumu")}
        return guard(build)

    @app.get("/api/v1/ext/plotsheet/plan")
    def plotsheet_plan(request: Request) -> dict[str, Any]:
        """Sheet plan without drawing: scale, ground size of one sheet and the tiles (EPSG:4326) for the map footprint."""
        def build() -> dict[str, Any]:
            plan = data.resolve(parse_request(query(request)))
            return {**plan_public(plan), "provenance": prov("Harita paftası planı", plan["spec"].get("run_id"))}
        return guard(build)

    @app.get("/api/v1/ext/plotsheet/sheet.pdf")
    def plotsheet_sheet(request: Request) -> Any:
        """Synchronous single sheet; an extent that needs more than one sheet uses POST /jobs."""
        def build() -> Any:
            plan = data.resolve(parse_request(query(request)))
            if len(plan["tiles"]) > 1:
                raise PlotInvalid(f"Bu kapsam {len(plan['tiles'])} pafta gerektirir; çok paftalı çıktı için POST /api/v1/ext/plotsheet/jobs kullanın.")
            pdf, meta = render_pdf(data, plan)
            return Response(pdf, media_type="application/pdf", headers={
                "Content-Disposition": f'attachment; filename="{filename(plan)}"', "Content-Language": plan["spec"]["lang"],
                "X-Paretiz-Provenance": header(plan), "X-Plotsheet-Scale": str(plan["scale"]), "X-Plotsheet-Sheets": "1",
                "X-Plotsheet-Seconds": str(meta["seconds"]), "Cache-Control": "no-store"})
        return guard(build)

    @app.get("/api/v1/ext/plotsheet/preview.png")
    def plotsheet_preview(request: Request) -> Any:
        """Low-resolution PNG of the first page (the index page when the extent is tiled)."""
        def build() -> Any:
            q = query(request)
            try:
                dpi = int(q.pop("dpi", 40))
            except ValueError as exc:
                raise PlotInvalid("dpi sayı olmalıdır.") from exc
            plan = data.resolve(parse_request(q))
            png = preview_png(data, plan, dpi=dpi)
            return Response(png, media_type="image/png", headers={"Cache-Control": "no-store", "X-Paretiz-Provenance": header(plan),
                                                                  "X-Plotsheet-Sheets": str(len(plan["tiles"]))})
        return guard(build)

    @app.post("/api/v1/ext/plotsheet/jobs")
    def plotsheet_job_start(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            plan = data.resolve(parse_request(payload))
            data.thematic(plan)   # thematic errors (e.g. no allocation) answer 422 before the job is queued
            return {**jobs.start(plan), "plan": {k: v for k, v in plan_public(plan).items() if k != "tiles"},
                    "provenance": prov("Harita paftası işi", plan["spec"].get("run_id"))}
        return guard(build)

    @app.get("/api/v1/ext/plotsheet/jobs/{job_id}")
    def plotsheet_job(job_id: str) -> dict[str, Any]:
        return guard(lambda: jobs.public(jobs.get(job_id)))

    @app.get("/api/v1/ext/plotsheet/jobs/{job_id}/pdf")
    def plotsheet_job_pdf(job_id: str) -> Any:
        job = guard(lambda: jobs.get(job_id))
        if job["pdf"] is None:
            raise HTTPException(status_code=409, detail="Paftalar henüz hazır değil." if job["status"] != "error" else f"Paftalar üretilemedi: {job['error']}")
        stem = "map-sheets" if job["lang"] == "en" else "harita-paftalari"
        return Response(job["pdf"], media_type="application/pdf", headers={
            "Content-Disposition": f'attachment; filename="paretiz-{stem}-{job["sheets"]}-1_{job["scale"]}-{job["paper"]}.pdf"',
            "Content-Language": job["lang"], "X-Plotsheet-Scale": str(job["scale"]), "X-Plotsheet-Sheets": str(job["sheets"]),
            "Cache-Control": "no-store"})
