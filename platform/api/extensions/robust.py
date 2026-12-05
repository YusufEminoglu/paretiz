"""Sağlamlık Atlası / Robustness Atlas API routes (``/api/v1/ext/robust/*``).

Read-only views over published ``paretiz_core`` assembled contracts, their
sensitivity scenarios, and cross-regime (gündelik ↔ afet) evaluations. No new
optimisation or reallocation is performed here.
"""

from __future__ import annotations

from typing import Any

from engine.ext_robust import RobustData, RobustUnavailable, matrix_to_csv

ASSUMPTIONS_TR = [
    "Yalnız yayımlanmış paretiz_core koşu sözleşmelerinden okunur; yeni optimizasyon veya yeniden değerlendirme yapılmaz.",
    "Seçim payı her senaryonun birleştirilmiş Pareto cephesinde adayın yer aldığı çözüm oranıdır (pareto_solutions).",
    "Senaryo havuzunda bulunmayan adayların payı boş (Veri yok / null) kalır; asla 0 ile doldurulmaz.",
    "Kararlı = tüm senaryolarda pay ≥ eşik; Koşullu = en az bir senaryoda ≥ eşik; Nadir = hiçbir senaryoda eşiğe ulaşmaz.",
    "Hiçbir aday veya portföy 'en iyi' ya da 'önerilen' olarak etiketlenmez.",
]


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException, Response

    data = RobustData(ctx.final_runs, ctx.thesis_root)
    app.state.ext_robust = data

    def prov(method: str, source_run_ids: list[str], *, primary_run_id: str | None = None,
             excluded: list[Any] | None = None) -> dict[str, Any]:
        run_list = list(dict.fromkeys(str(r) for r in source_run_ids if r))
        block = ctx.provenance(
            method=method,
            engine="engine.ext_robust",
            inputs=run_list or ["published_final_runs"],
            status="exploratory",
            assumptions=ASSUMPTIONS_TR,
            run_id=primary_run_id or (run_list[0] if run_list else None),
        )
        block["source_run_ids"] = run_list
        if excluded:
            block["excluded_scenarios"] = excluded  # unavailable scenarios left out of the class rule
        return block

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except RobustUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except OSError as exc:
            raise HTTPException(status_code=503, detail=f"Koşu verisi okunamadı: {exc}") from exc

    @app.get("/api/v1/ext/robust/status")
    def robust_status() -> dict[str, Any]:
        def build() -> dict[str, Any]:
            res = data.status()
            return {
                **res,
                "provenance": prov(
                    "Yayımlanmış birleşik koşu ve duyarlılık senaryosu durumu",
                    res.get("source_run_ids") or [],
                ),
            }
        return guard(build)

    @app.get("/api/v1/ext/robust/matrix")
    def robust_matrix(mode: str = "gundelik", threshold: float = 0.5) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            res = data.matrix(mode=mode, threshold=threshold)
            return {
                **res,
                "provenance": prov(
                    f"Aday × senaryo seçim payı matrisi ({res['mode']}, eşik={res['threshold']})",
                    res.get("source_run_ids") or [],
                    primary_run_id=res.get("assembled_run_id"),
                    excluded=res.get("excluded_scenarios"),
                ),
            }
        return guard(build)

    @app.get("/api/v1/ext/robust/candidate/{candidate_id}")
    def robust_candidate(candidate_id: str, mode: str = "gundelik", threshold: float = 0.5) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            res = data.candidate(candidate_id, mode=mode, threshold=threshold)
            if res is None:
                raise HTTPException(status_code=404, detail=f"Aday bu kipte bulunamadı: {candidate_id}")
            return {
                **res,
                "provenance": prov(
                    f"Aday senaryo profili ({res['candidate_id']}, {res['mode']})",
                    res.get("source_run_ids") or [],
                ),
            }
        return guard(build)

    @app.get("/api/v1/ext/robust/dual-role")
    def robust_dual_role() -> dict[str, Any]:
        def build() -> dict[str, Any]:
            res = data.dual_role()
            return {
                **res,
                "provenance": prov(
                    "Gündelik ↔ Afet çapraz değerlendirme ve ikili rol adayları",
                    res.get("source_run_ids") or [],
                ),
            }
        return guard(build)

    @app.get("/api/v1/ext/robust/matrix.csv")
    def robust_matrix_csv(mode: str = "gundelik", threshold: float = 0.5) -> Any:
        def build() -> Response:
            res = data.matrix(mode=mode, threshold=threshold)
            csv_body = matrix_to_csv(res)
            fname = f"paretiz_robust_{res['mode']}_t{int(round(res['threshold'] * 100))}.csv"
            return Response(
                content=csv_body,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="{fname}"'},
            )
        return guard(build)
