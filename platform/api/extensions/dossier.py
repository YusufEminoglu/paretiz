"""Karar Dosyası / Decision Dossier API routes (``/api/v1/ext/dossier/*``).

One A4 PDF or one offline HTML file for 1–3 published Pareto portfolios of the
same run: cover and provenance, comparison against the front, maps, robustness,
equity, phasing and a candidate appendix. The robustness, equity and phasing
engines are reused through the ``app.state`` instances their own extensions
create (resolved at request time, because this module registers first); nothing
is optimised, re-allocated or ranked. Computation lives in :mod:`engine.ext_dossier`.
"""

from __future__ import annotations

import json
import re
from typing import Any

from engine.ext_dossier import (MAX_SOLUTIONS, PHASING_PHASES, PHASING_RULE, ROBUST_THRESHOLD, SECTIONS, STRINGS,
                                DossierEngine, DossierInvalid, DossierNotFound, DossierUnavailable, normalize_lang,
                                parse_request)

ASSUMPTIONS_TR = [
    "Yalnız yayımlanmış paretiz_core koşu sözleşmeleri ve onların yanındaki dosyalar okunur; yeni optimizasyon, tahsis ya da sıralama yapılmaz.",
    "Dosyadaki portföyler aynı koşudan gelir (en çok 3); hiçbiri en iyi ya da önerilen olarak işaretlenmez, seçim kullanıcınındır.",
    f"Sağlamlık: koşunun kipine ait birleşik koşu ve duyarlılık senaryolarındaki seçim payları, eşik {ROBUST_THRESHOLD:g} (engine.ext_robust).",
    "Hakkaniyet: SHA-256 ile doğrulanmış tahsis dosyası olan çözümler için S0000 mevcut durumuna göre önce/sonra (engine.ext_equity).",
    f"Etaplama: '{PHASING_RULE}' kuralı, {PHASING_PHASES} eşit bütçeli etap; kümülatif erişim keşifsel ağ ölçüsüdür (engine.ext_phasing).",
    "Maliyet bağıl vekildir (relative_proxy_only), TL değildir. Eksik değerler 'Veri yok' yazılır, asla 0 ile doldurulmaz.",
    "Bir bölüm kurulamazsa dosya yine üretilir ve o bölümde nedeni yazılır.",
]


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_")[:80] or "dosya"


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
        rob = robust()
        inst = getattr(rob, "_explorer", None)
        if inst is not None:
            return inst
        from engine.run_explorer import RunExplorer

        return state("ext_dossier_explorer", lambda: RunExplorer(ctx.final_runs, ctx.thesis_root))

    def equity() -> Any:
        from engine.ext_equity import EquityData

        return state("ext_equity", lambda: EquityData(ctx.thesis_root, sites(), ctx.final_runs, explorer()))

    def phasing() -> Any:
        from engine.ext_phasing import PhasingEngine

        inst = getattr(app.state, "ext_dossier_phasing", None)
        if inst is None or inst.sites is not sites():
            inst = PhasingEngine(ctx.final_runs, sites())
            app.state.ext_dossier_phasing = inst
        return inst

    engine = DossierEngine(ctx.final_runs, ctx.thesis_root, ctx.platform_root, explorer=explorer, robust=robust,
                           equity=equity, phasing=phasing, sites=sites)
    app.state.ext_dossier = engine

    def prov(method: str, run_id: str | None = None) -> dict[str, Any]:
        inputs = [f"published_run:{run_id}"] if run_id else ["published_final_runs"]
        inputs += ["engine.ext_robust", "engine.ext_equity", "engine.ext_phasing",
                   "03_data_repository/02_interim/thesis_final/tf_candidates.parquet", "data/paper01/a01_fur_mahalle.parquet"]
        return ctx.provenance(method=method, engine="engine.ext_dossier", inputs=inputs, status="exploratory",
                              assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except DossierNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except DossierInvalid as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (DossierUnavailable, ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Karar dosyası kurulamadı: {exc}") from exc

    def args(run_id: str | None, solutions: str | None, sections: str | None, lang: str | None) -> tuple[str, list[str], list[str], str]:
        rid, sids, secs = parse_request(run_id, solutions, sections)
        return rid, sids, secs, normalize_lang(lang)

    @app.get("/api/v1/ext/dossier/status")
    def dossier_status() -> dict[str, Any]:
        return {
            "ready": True,
            "max_solutions": MAX_SOLUTIONS,
            "sections": [{"key": k, "label_tr": STRINGS["tr"][f"sec.{k}"], "label_en": STRINGS["en"][f"sec.{k}"],
                          "required": k == "cover"} for k in SECTIONS],
            "defaults": {"robust_threshold": ROBUST_THRESHOLD, "phasing_rule": PHASING_RULE, "phasing_phases": PHASING_PHASES,
                         "lang": "tr"},
            "formats": ["pdf", "html", "docx"],
            "last_build": engine.last_timings or None,
            "provenance": prov("Karar dosyası aracı durumu ve bölüm kataloğu"),
        }

    @app.get("/api/v1/ext/dossier/preview")
    def dossier_preview(run_id: str | None = None, solutions: str | None = None, sections: str | None = None,
                        lang: str | None = "tr") -> dict[str, Any]:
        def build() -> dict[str, Any]:
            rid, sids, secs, lg = args(run_id, solutions, sections, lang)
            res = engine.preview(rid, sids, secs, lg)
            return {**res, "provenance": prov(f"Karar dosyası ön izlemesi ({', '.join(sids)})", rid)}
        return guard(build)

    def download(fmt_: str, run_id: str | None, solutions: str | None, sections: str | None, lang: str | None) -> Any:
        def build() -> Any:
            rid, sids, secs, lg = args(run_id, solutions, sections, lang)
            body, meta = engine.build(rid, sids, secs, lg, fmt_)
            block = prov(f"Karar dosyası ({fmt_.upper()}, {', '.join(sids)})", rid)
            header = json.dumps({k: block[k] for k in ("method", "engine", "status", "computed_at", "run_id") if k in block},
                                ensure_ascii=True)
            stem = "decision-dossier" if lg == "en" else "karar-dosyasi"
            name = f"paretiz-{stem}-{_safe(rid[:40])}-{_safe('_'.join(sids))}.{fmt_}"
            media = {"pdf": "application/pdf", "html": "text/html; charset=utf-8",
                     "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}[fmt_]
            return Response(body, media_type=media, headers={
                "Content-Disposition": f'attachment; filename="{name}"', "Content-Language": lg,
                "X-Paretiz-Provenance": header, "X-Dossier-Build-Seconds": str(meta.get("total_s")),
                "X-Dossier-Cached": "1" if meta.get("cached") else "0",
                "X-Dossier-Failed-Sections": ",".join(f["section"] for f in meta.get("failed_sections") or []),
                "Cache-Control": "no-store"})
        return guard(build)

    @app.get("/api/v1/ext/dossier/dossier.pdf")
    def dossier_pdf(run_id: str | None = None, solutions: str | None = None, sections: str | None = None,
                    lang: str | None = "tr") -> Any:
        return download("pdf", run_id, solutions, sections, lang)

    @app.get("/api/v1/ext/dossier/dossier.html")
    def dossier_html(run_id: str | None = None, solutions: str | None = None, sections: str | None = None,
                     lang: str | None = "tr") -> Any:
        return download("html", run_id, solutions, sections, lang)

    @app.get("/api/v1/ext/dossier/dossier.docx")
    def dossier_docx(run_id: str | None = None, solutions: str | None = None, sections: str | None = None,
                     lang: str | None = "tr") -> Any:
        return download("docx", run_id, solutions, sections, lang)
