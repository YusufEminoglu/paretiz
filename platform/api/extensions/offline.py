"""Çevrimdışı Pano — /api/v1/ext/offline/* routes.

One self-contained HTML file (MapLibre + ECharts inlined, no tiles, no network) for
1–3 published portfolios of one run. Computation: :mod:`engine.ext_offline`.
"""
from __future__ import annotations

from typing import Any

from engine import ext_offline as eo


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

    def shade() -> Any:
        from engine.ext_shade import ShadeData

        return state("ext_shade", lambda: ShadeData(getattr(ctx, "spatial", None), ctx.thesis_root, ctx.platform_root))

    def robust() -> Any:
        from engine.ext_robust import RobustData

        return state("ext_robust", lambda: RobustData(ctx.final_runs, ctx.thesis_root))

    def equity() -> Any:
        inst = getattr(app.state, "ext_equity", None)
        if inst is None:
            raise RuntimeError("Hakkaniyet motoru yüklenmemiş.")
        return inst

    data = eo.OfflineData(ctx.final_runs, ctx.platform_root, sites=sites, shade=shade, robust=robust, equity=equity)
    app.state.ext_offline = data

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except eo.OfflineTooLarge as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Veri okunamadı: {exc}") from exc

    @app.get("/api/v1/ext/offline/status")
    def offline_status() -> dict[str, Any]:
        return {"max_portfolios": eo.MAX_PORTFOLIOS, "max_bytes": eo.MAX_BYTES, "vendor": list(eo.VENDOR.values()),
                "provenance": ctx.provenance(method="Çevrimdışı pano durum özeti", engine="engine.ext_offline", status="exploratory",
                                             inputs=["published_final_runs"], assumptions=[eo.CLAIM_TR])}

    @app.get("/api/v1/ext/offline/dashboard.html")
    def offline_dashboard(run_id: str = "", solutions: str = "", lang: str = "tr") -> Any:
        def build() -> Any:
            sids = eo.parse_solutions(solutions)
            lg = eo.parse_lang(lang)
            html, fname, meta = data.build(run_id, sids, lg)
            return Response(content=html.encode("utf-8"), media_type="text/html; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="{fname}"',
                                     "X-Paretiz-Bytes": str(meta["bytes"]), "X-Paretiz-Build-Ms": str(meta["ms"]),
                                     "Cache-Control": "no-store"})
        return guard(build)
