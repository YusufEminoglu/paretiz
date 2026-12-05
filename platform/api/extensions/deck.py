"""Sunum Destesi / Slide Deck API routes (``/api/v1/ext/deck/*``).

One editable 16:9 PowerPoint file for 1–3 published Pareto portfolios of the same
run, for meetings. The dossier, cockpit and implementability engines are reused
through the ``app.state`` instances their own extensions create (resolved at
request time, because some of them register after this module); nothing is
optimised, re-allocated or ranked. Computation lives in :mod:`engine.ext_deck`.
"""

from __future__ import annotations

import re
from typing import Any

from engine.ext_deck import (MAX_SOLUTIONS, SECTIONS, STRINGS, DeckEngine, DeckInvalid, DeckNotFound, DeckUnavailable,
                             normalize_lang, parse_request)

ASSUMPTIONS_TR = [
    "Yalnız yayımlanmış paretiz_core koşu sözleşmeleri ve öteki araçların motorları okunur; yeni optimizasyon, tahsis ya da sıralama yapılmaz.",
    "Destedeki portföyler aynı koşudan gelir (en çok 3); hiçbiri en iyi ya da önerilen olarak işaretlenmez, seçim kullanıcınındır.",
    "Cephe NSGA-II ile bulunmuş bir Pareto yaklaşımıdır; Q göreli maliyet göstergesidir, TL değildir.",
    "Her slaytın konuşmacı notu sayıların kaynağını yazar. Eksik değerler 'Veri yok' yazılır, asla 0 ile doldurulmaz.",
    "Bir slayt kurulamazsa deste yine üretilir ve o slaytta nedeni yazılır.",
]
MEDIA = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_")[:80] or "deste"


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException
    from fastapi.responses import Response

    def need(name: str) -> Any:
        inst = getattr(app.state, name, None)
        if inst is None:
            raise DeckUnavailable(f"{name} yüklenmemiş")
        return inst

    engine = DeckEngine(ctx.final_runs, dossier=lambda: need("ext_dossier"), cockpit=lambda: need("ext_cockpit"),
                        feasible=lambda: need("ext_feasible"))
    app.state.ext_deck = engine

    def prov(method: str, run_id: str | None = None) -> dict[str, Any]:
        inputs = ([f"published_run:{run_id}"] if run_id else ["published_final_runs"]) + [
            "engine.ext_dossier", "engine.ext_cockpit", "engine.ext_budget", "engine.ext_robust", "engine.ext_equity",
            "engine.ext_phasing", "engine.ext_feasible"]
        return ctx.provenance(method=method, engine="engine.ext_deck", inputs=inputs, status="exploratory",
                              assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except DeckNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except DeckInvalid as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (DeckUnavailable, ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Sunum destesi kurulamadı: {exc}") from exc

    @app.get("/api/v1/ext/deck/status")
    def deck_status() -> dict[str, Any]:
        return {
            "ready": engine.available(),
            "max_solutions": MAX_SOLUTIONS,
            "sections": list(SECTIONS),
            "langs": list(STRINGS),
            "last_build": engine.last_timings or None,
            "provenance": prov("Sunum destesi aracı durumu"),
        }

    @app.get("/api/v1/ext/deck/deck.pptx")
    def deck_pptx(run_id: str | None = None, solutions: str | None = None, lang: str | None = "tr") -> Any:
        def build() -> Any:
            rid, sids = parse_request(run_id, solutions)
            lg = normalize_lang(lang)
            body, meta = engine.build(rid, sids, lg)
            name = f"paretiz_sunum_{_safe(rid)[:40]}_{'-'.join(_safe(s) for s in sids)}_{lg}.pptx"
            failed = ",".join(f["section"] for f in meta["failed_sections"])
            return Response(body, media_type=MEDIA, headers={
                "Content-Disposition": f'attachment; filename="{name}"', "Content-Language": lg,
                "X-Deck-Slides": str(meta["slides"]), "X-Deck-Build-Seconds": str(meta["total_s"]),
                "X-Deck-Failed-Sections": failed, "Cache-Control": "no-store"})
        return guard(build)
