"""Mahalle Karnesi ve Atlas / Neighbourhood Card and Atlas.

Routes under ``/api/v1/ext/atlas``: per-mahalle card (JSON and one-page A4 PDF) and an
ilçe atlas PDF (cover + index + one page per mahalle) built as a polled job.
Read-only: indicators, parks, candidates and published selection frequencies are
read, never recomputed. Computation lives in :mod:`engine.ext_atlas`.
"""
from __future__ import annotations

from typing import Any

from engine.ext_atlas import (MAX_ACTIVE_JOBS, AtlasBusy, AtlasData, AtlasJobs, AtlasNotFound, AtlasUnavailable, atlas_pdf,
                              card_pdf)

ASSUMPTIONS_TR = [
    "Göstergeler Makale 01 mahalle tablosundan okunur; FUR yüzdeliği 391 mahalle içinde, eksik değerler hariç hesaplanır.",
    "Eksik nüfus ve gösterge değerleri 'Veri yok' olarak kalır; 0 ile doldurulmaz.",
    "Mevcut parklar 800 m, model adayları 300 m içinde aranır (Öklid, EPSG:5253, mahalle sınırından).",
    "Seçim sıklığı yayımlanmış gündelik ve afet birleşik koşularının selection_frequency tablosundan okunur; tercih ya da öneri değildir.",
    "Önce/sonra hizmet payı, Hakkaniyet aracının okuduğu yayımlanmış tahsis dosyalarından gelir; tahsis yeniden hesaplanmaz.",
    "Hiçbir çözüm en iyi ya da önerilen olarak işaretlenmez; seçim kullanıcınındır.",
]


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException
    from fastapi.responses import Response

    # The equity extension registers after this one (alphabetical order); look it up at request time.
    data = AtlasData(ctx.thesis_root, ctx.platform_root, ctx.paper_intelligence, ctx.final_runs,
                     equity_provider=lambda: getattr(app.state, "ext_equity", None))
    jobs = AtlasJobs(data)
    app.state.ext_atlas = data
    app.state.ext_atlas_jobs = jobs

    def prov(run_id: str | None = None) -> dict[str, Any]:
        return ctx.provenance(method="Mahalle karnesi: okunan göstergeler, yakın park/aday listesi ve yayımlanmış seçim sıklıkları",
                              engine="engine.ext_atlas", inputs=data.inputs(), status="exploratory",
                              assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except AtlasNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except AtlasBusy as exc:
            raise HTTPException(status_code=429, detail=str(exc), headers={"Retry-After": "15"}) from exc
        except AtlasUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Atlas verisi okunamadı: {exc}") from exc

    def lang_of(lang: str) -> str:
        if lang not in ("tr", "en"):
            raise HTTPException(status_code=422, detail="lang: tr | en")
        return lang

    def pair(run_id: str | None, solution_id: str | None) -> tuple[str | None, str | None]:
        if bool(run_id) != bool(solution_id):
            raise HTTPException(status_code=422, detail="run_id ve solution_id birlikte verilmelidir")
        return run_id or None, solution_id or None

    def safe(text: str) -> str:
        return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in text)

    @app.get("/api/v1/ext/atlas/status")
    def atlas_status() -> dict[str, Any]:
        return guard(lambda: {"ready": True, "ilces": data.ilces(), "runs": data.runs(), "active_jobs": jobs.active(),
                              "max_active_jobs": MAX_ACTIVE_JOBS, "provenance": prov()})

    @app.get("/api/v1/ext/atlas/index")
    def atlas_index(ilce: str | None = None) -> dict[str, Any]:
        return guard(lambda: {"ilce": ilce, "mahalle": data.index(ilce), "provenance": prov()})

    @app.get("/api/v1/ext/atlas/locate")
    def atlas_locate(lon: float, lat: float) -> dict[str, Any]:
        unit = guard(lambda: data.locate(lon, lat))
        if unit is None:
            raise HTTPException(status_code=404, detail="Bu nokta bir FUR mahallesinde değil.")
        return {"unit_id": unit}

    @app.get("/api/v1/ext/atlas/card")
    def atlas_card(unit_id: str, run_id: str | None = None, solution_id: str | None = None, geometry: bool = False) -> dict[str, Any]:
        run_id, solution_id = pair(run_id, solution_id)

        def build() -> dict[str, Any]:
            card = data.card(unit_id, run_id, solution_id)
            if geometry:
                card["geometry"] = data.geometry_4326(unit_id)
            card["provenance"] = prov(run_id)
            return card
        return guard(build)

    @app.get("/api/v1/ext/atlas/card.pdf")
    def atlas_card_pdf(unit_id: str, lang: str = "tr", run_id: str | None = None, solution_id: str | None = None) -> Any:
        lang = lang_of(lang)
        run_id, solution_id = pair(run_id, solution_id)
        body = guard(lambda: card_pdf(data, unit_id, lang, run_id, solution_id))
        name = f"paretiz-{'card' if lang == 'en' else 'karne'}-{safe(unit_id)}.pdf"
        return Response(body, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{name}"', "Content-Language": lang})

    @app.get("/api/v1/ext/atlas/atlas.pdf")
    def atlas_atlas_pdf(ilce: str, lang: str = "tr", run_id: str | None = None, solution_id: str | None = None) -> Any:
        """Synchronous atlas (small ilçe or scripted use); the UI uses the job routes for progress."""
        lang = lang_of(lang)
        run_id, solution_id = pair(run_id, solution_id)
        body = guard(lambda: atlas_pdf(data, ilce, lang, run_id, solution_id))
        return Response(body, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="paretiz-atlas-{safe(ilce)}.pdf"', "Content-Language": lang})

    @app.post("/api/v1/ext/atlas/jobs")
    def atlas_job_start(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        ilce = str(payload.get("ilce") or "")
        if not ilce:
            raise HTTPException(status_code=422, detail="ilce gerekli")
        lang = lang_of(str(payload.get("lang") or "tr"))
        run_id, solution_id = pair(payload.get("run_id"), payload.get("solution_id"))
        return guard(lambda: jobs.start(ilce, lang, run_id, solution_id))

    @app.get("/api/v1/ext/atlas/jobs/{job_id}")
    def atlas_job(job_id: str) -> dict[str, Any]:
        return guard(lambda: jobs.public(jobs.get(job_id)))

    @app.get("/api/v1/ext/atlas/jobs/{job_id}/pdf")
    def atlas_job_pdf(job_id: str) -> Any:
        job = guard(lambda: jobs.get(job_id))
        if job["pdf"] is None:
            raise HTTPException(status_code=409, detail="Atlas henüz hazır değil." if job["status"] != "error" else f"Atlas üretilemedi: {job['error']}")
        return Response(job["pdf"], media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="paretiz-atlas-{safe(job["ilce"])}.pdf"', "Content-Language": job["lang"]})
