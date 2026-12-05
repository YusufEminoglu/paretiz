"""Bütçe–Kazanç Eğrisi (Budget–Benefit Curve) — descriptive reading of published fronts.

Routes under ``/api/v1/ext/budget``. For budget levels over the observed range of
the relative implementation-cost proxy ``Q`` the tool reports what the published
front reaches among its solutions within that budget. It never generates,
re-optimises or re-evaluates a solution and no budget or solution is labelled
best or recommended. Computation lives in :mod:`engine.ext_budget`.
"""
from __future__ import annotations

import json
from typing import Any

from engine.ext_budget import (
    DEFAULT_STEPS, FLAT_RATIO, MAX_STEPS, MIN_STEPS, PLUS_SHARE, WINDOW_SHARE, LRU, BudgetError,
    budget_front, budget_sensitivity_items, curve, curve_csv, overlay, query,
)

METHOD = "descriptive budget attainment over a published front"
ASSUMPTIONS_TR = [
    "Yalnız yayımlanmış koşunun baskın olmayan çözümleri okunur; yeni çözüm üretilmez, optimizasyon yeniden çalıştırılmaz.",
    "Bütçe ekseni Q, göreli uygulama maliyeti göstergesidir (relative_proxy_only); TL değildir.",
    "Bir bütçe düzeyinde gösterilen değer, Q ≤ B olan cephe çözümleri arasında ulaşılabilen değerdir (basamak işlevi); amaç yönleri koşu sözleşmesinden okunur.",
    "Hizmet alan kişi sayısı sözleşmedeki served alanıdır; eksikse Veri yok gösterilir.",
    "Hiçbir bütçe ya da çözüm en iyi, optimal ya da önerilen olarak etiketlenmez; seçim kullanıcınındır.",
]
MARGINAL_TR = (
    f"Marjinal getiri = ardışık bütçe düzeyleri arasında ulaşılabilen değerdeki iyileşme / bütçe farkı. "
    f"Başlangıç getirisi bütçe aralığının ilk %{WINDOW_SHARE * 100:.0f}'undaki ortalama; bir dilim, son %{WINDOW_SHARE * 100:.0f}'luk "
    f"aralıktaki ortalama getiri başlangıcın %{FLAT_RATIO * 100:.0f}'unun altına düştüğünde getiri azalma bölgesinde sayılır (betimleyici)."
)
PREFERRED = ("20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d", "20261118T185400Z_full_fur_assembled_afet_4d6135eb")
SCENARIO_LABELS = {
    "base": ("Temel koşu", "Base run"),
    "budget_05": ("Bütçe %5", "Budget 5%"),
    "budget_20": ("Bütçe %20", "Budget 20%"),
}


def _mode(run_id: str) -> str | None:
    low = run_id.lower()
    if "afet" in low:
        return "afet"
    if "gundelik" in low or "daily" in low:
        return "gundelik"
    return None


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException
    from fastapi.responses import Response

    from engine.final_runs import ContractInvalid, FinalRunNotFound, readiness

    fronts = LRU(10)
    curves = LRU(32)
    app.state.ext_budget_cache = fronts
    app.state.ext_budget_curves = curves

    def get_run(run_id: Any) -> Any:
        if not isinstance(run_id, str) or not run_id:
            raise HTTPException(status_code=422, detail="run_id gerekli.")
        try:
            return ctx.final_runs.get(run_id)
        except FinalRunNotFound as exc:
            raise HTTPException(status_code=404, detail="Yayımlanmış böyle bir nihai koşu yok.") from exc
        except ContractInvalid as exc:
            raise HTTPException(status_code=502, detail=f"Koşu sözleşmesi geçersiz: {exc}") from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=503, detail=f"Koşu okunamadı: {exc}") from exc

    def raw_contract(run: Any) -> dict[str, Any] | None:
        try:
            path = ctx.final_runs.published_dir / run.entry["contract_path"]
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError):
            return None
        return raw if isinstance(raw, dict) else None

    def load(run_id: Any) -> tuple[Any, Any, list[dict[str, Any]]]:
        run = get_run(run_id)
        digest = str(run.entry.get("contract_sha256") or "")

        def build() -> tuple[Any, list[dict[str, Any]]]:
            raw = raw_contract(run)
            return budget_front(run.contract, raw, run_id), budget_sensitivity_items(raw)
        try:
            front, sens = fronts.get((run_id, digest), build)
        except BudgetError as exc:
            raise HTTPException(status_code=422, detail=f"Cephe kullanılamıyor: {exc}") from exc
        return run, front, sens

    def sens_digest(run_id: Any) -> str | None:
        """contract_sha256 of a sensitivity run; None when it is not published or unreadable."""
        if not run_id:
            return None
        try:
            return str(ctx.final_runs.get(run_id).entry.get("contract_sha256") or "")
        except Exception:  # noqa: BLE001 - missing run: the overlay reports it unavailable
            return None

    def prov(run: Any, front: Any, operation: str, extra: list[str] | None = None, more_runs: list[str] | None = None) -> dict[str, Any]:
        gating = readiness(run.contract, contract_verified=run.contract_verified)
        inputs = [f"published/{run.entry.get('contract_path', run.run_id)}", f"contract_sha256={run.entry.get('contract_sha256')}"]
        inputs += [f"published/final_runs/{rid}" for rid in more_runs or []]
        block = ctx.provenance(
            method=METHOD, engine="engine.ext_budget", inputs=inputs, status="final_run", run_id=run.run_id,
            code_revision=(run.contract.get("provenance") or {}).get("code_revision"),
            assumptions=ASSUMPTIONS_TR + (extra or []),
            pending_data=[] if gating["research_result_ready"] else list(gating["reasons"]),
        )
        block.update({"operation": operation, "run_status": run.contract.get("status"),
                      "research_result_ready": gating["research_result_ready"], "status_label_source": gating["label"],
                      "selection_only": True, "n_solutions": front.n, "n_excluded_missing": len(front.excluded)})
        return block

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except BudgetError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    def check_steps(steps: int) -> int:
        if not MIN_STEPS <= steps <= MAX_STEPS:
            raise HTTPException(status_code=422, detail=f"steps {MIN_STEPS} ile {MAX_STEPS} arasında olmalı.")
        return steps

    def build_curve(run_id: str, steps: int) -> tuple[Any, Any, dict[str, Any]]:
        run, front, sens = load(run_id)
        digest = str(run.entry.get("contract_sha256") or "")
        payload = guard(lambda: curves.get((run_id, digest, "curve", steps), lambda: curve(front, steps)))
        return run, front, payload

    # ------------------------------------------------------------------ meta
    @app.get("/api/v1/ext/budget/status")
    def budget_status() -> dict[str, Any]:
        runs: list[dict[str, Any]] = []
        error = None
        try:
            rows = ctx.final_runs.summaries()
        except (OSError, ValueError) as exc:
            rows, error = [], str(exc)
        for row in rows:
            if row.get("load_error"):
                continue
            rid = row["run_id"]
            runs.append({
                "run_id": rid, "title": row.get("title"), "status": row.get("status"),
                "solution_count": row.get("solution_count"), "superseded": bool(row.get("superseded")),
                "assembled": "assembled" in rid, "mode": _mode(rid), "preferred": rid in PREFERRED,
                "objectives": row.get("objectives"),
                "research_result_ready": (row.get("readiness") or {}).get("research_result_ready"),
            })
        runs.sort(key=lambda r: (0 if r["preferred"] else 1 if r["assembled"] and not r["superseded"] else 2 if not r["superseded"] else 3,
                                 PREFERRED.index(r["run_id"]) if r["preferred"] else 0, r["run_id"]))
        return {
            "tool": "budget", "method": METHOD, "runs": runs,
            "default_run_id": next((r["run_id"] for r in runs if r["preferred"]), runs[0]["run_id"] if runs else None),
            "defaults": {"steps": DEFAULT_STEPS, "min_steps": MIN_STEPS, "max_steps": MAX_STEPS,
                         "flat_ratio": FLAT_RATIO, "window_share": WINDOW_SHARE, "plus_share": PLUS_SHARE},
            "cached": sorted({k[0] for k in fronts.keys()}), "error": error,
            "provenance": ctx.provenance(method=METHOD, engine="engine.ext_budget", inputs=["published/final_runs/manifest.json"],
                                         status="exploratory", assumptions=ASSUMPTIONS_TR),
        }

    # ------------------------------------------------------------------ curve
    @app.get("/api/v1/ext/budget/curve")
    def budget_curve(run_id: str, steps: int = DEFAULT_STEPS, overlay_sensitivity: bool = False) -> dict[str, Any]:
        check_steps(steps)
        run, front, payload = build_curve(run_id, steps)
        out = dict(payload)
        out.update({"run_id": run_id, "title": run.contract.get("title"), "mode": _mode(run_id), "labels": run.contract.get("labels") or {}})
        _, _, sens = load(run_id)
        out["sensitivity_available"] = [
            {"key": s["scenario"], "run_id": s["run_id"], "budget_share": s["budget_share"]} for s in sens
        ]
        more: list[str] = []
        if overlay_sensitivity:
            digest = str(run.entry.get("contract_sha256") or "")

            def build_overlay() -> dict[str, Any]:
                base_share = front.budget_cap / front.total_candidate_cost if front.budget_cap and front.total_candidate_cost else None
                entries = [{"key": "base", "label_tr": SCENARIO_LABELS["base"][0], "label_en": SCENARIO_LABELS["base"][1],
                            "run_id": run_id, "budget_share": base_share, "front": front}]
                for s in sens:
                    lbl = SCENARIO_LABELS.get(s["scenario"], (s["scenario"], s["scenario"]))
                    f = None
                    detail = None
                    if s["run_id"]:
                        try:
                            _, f, _ = load(s["run_id"])
                        except HTTPException as exc:
                            detail = str(exc.detail)
                    entries.append({"key": s["scenario"], "label_tr": lbl[0], "label_en": lbl[1], "run_id": s["run_id"],
                                    "budget_share": s["budget_share"], "front": f, "detail": detail})
                res = overlay(entries, steps)
                res["scenarios"].sort(key=lambda e: (e.get("budget_share") is None, e.get("budget_share") or 0))
                return res
            # the overlay embeds the sensitivity runs' fronts: their digests belong in the key, so a
            # republished budget_05 / budget_20 run is never served from a stale overlay
            sens_digests = tuple((s["scenario"], s["run_id"], sens_digest(s["run_id"])) for s in sens)
            out["overlay"] = guard(lambda: curves.get((run_id, digest, "overlay", steps, sens_digests), build_overlay))
            more = [s["run_id"] for s in out["overlay"]["scenarios"] if s.get("available") and s.get("run_id") != run_id]
        out["provenance"] = prov(run, front, "budget attainment curve", [MARGINAL_TR,
                                 "Duyarlılık eğrileri yayımlanmış budget_05 ve budget_20 koşularının cepheleridir; ortak bütçe ızgarasında okunur."],
                                 more_runs=more)
        return out

    @app.get("/api/v1/ext/budget/curve.csv")
    def budget_curve_csv(run_id: str, steps: int = DEFAULT_STEPS) -> Any:
        check_steps(steps)
        run, front, payload = build_curve(run_id, steps)
        text = curve_csv(payload)
        name = f"butce_kazanc_{run_id[:40]}_{steps}.csv"
        return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"',
                                 "X-Paretiz-Provenance": f"final_run;{run_id};sha256={run.entry.get('contract_sha256')}"})

    # ------------------------------------------------------------------ budget question
    @app.get("/api/v1/ext/budget/query")
    def budget_query(run_id: str, budget: float | None = None, share: float | None = None) -> dict[str, Any]:
        run, front, _ = load(run_id)
        result = guard(lambda: query(front, budget=budget, share=share))
        result["run_id"] = run_id
        result["provenance"] = prov(run, front, "budget question", [
            "Bütçe göreli birimde (Q) ya da cephedeki en yüksek Q'nun payı (0–1) olarak verilir.",
            f"+%{PLUS_SHARE * 100:.0f} bütçe satırı, aynı cephede bütçe %{PLUS_SHARE * 100:.0f} artırıldığında ulaşılabilen değerleri gösterir; yeni çözüm üretilmez.",
        ])
        return result
