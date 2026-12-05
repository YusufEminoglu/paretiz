"""Kanıt Gezgini (Evidence Explorer) — how every published run was produced and checked.

Routes under ``/api/v1/ext/evidence``. Read-only: the published run contracts and the
publish manifest are the only sources; nothing is re-run, re-gated or re-labelled.
Gate titles and failure messages are quoted verbatim from each contract; a gate the
contract does not report is "na", never passed. Computation lives in
:mod:`engine.ext_evidence`.
"""
from __future__ import annotations

import logging
from typing import Any

from engine.ext_evidence import GATES, KINDS, EvidenceData, EvidenceInvalid, EvidenceNotFound, matrix_csv

log = logging.getLogger("paretiz.ext.evidence")
METHOD = "read-only evidence view of published run contracts"
ASSUMPTIONS_TR = [
    "Yalnız yayımlanmış koşu sözleşmeleri ve yayın manifesti okunur; koşu, kapı ya da etiket yeniden hesaplanmaz.",
    "Kapı başlıkları ve başarısızlık iletileri sözleşmeden olduğu gibi aktarılır; sözleşmede olmayan kapı 'uygulanmaz / raporlanmamış' gösterilir, geçti sayılmaz.",
    "research_result_ready iki biçimde gösterilir: sözleşmenin beyanı ve platformun etkin kararı (engine.final_runs.readiness).",
    "Bütünlük denetimi yayımlanmış sözleşmeyi ve kardeş dosyaları manifestteki SHA-256 değerleriyle karşılaştırır (etl.publish.verify kuralı).",
    "Sözleşmelerdeki yerel mutlak yollar depo köküne göre göreli gösterilir.",
]


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException
    from fastapi.responses import Response

    from engine.final_runs import readiness

    data = EvidenceData(ctx.final_runs, ctx.platform_root, readiness_fn=readiness)
    app.state.ext_evidence = data

    def prov(method: str, run_id: str | None = None, status: str = "exploratory") -> dict[str, Any]:
        inputs = ["published/final_runs/manifest.json"] + ([f"published/final_runs/{run_id}"] if run_id else ["published/final_runs/*/result_contract.json"])
        return ctx.provenance(method=method, engine="engine.ext_evidence", inputs=inputs, status=status,
                              assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except EvidenceNotFound as exc:
            raise HTTPException(status_code=404, detail=f"Yayımlanmış böyle bir koşu yok: {exc}") from exc
        except EvidenceInvalid as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (OSError, ValueError) as exc:
            log.exception("evidence read failed")
            raise HTTPException(status_code=503, detail=f"Yayımlanmış koşular okunamadı ({exc.__class__.__name__}).") from exc

    def kind_arg(kind: str | None) -> str | None:
        if kind in (None, "", "all"):
            return None
        if kind not in KINDS:
            raise HTTPException(status_code=422, detail=f"kind şunlardan biri olmalı: all, {', '.join(KINDS)}")
        return kind

    @app.get("/api/v1/ext/evidence/status")
    def evidence_status() -> dict[str, Any]:
        try:
            n = len(data.manifest_runs())
        except (OSError, ValueError):
            n = None
        return {"tool": "evidence", "method": METHOD, "n_runs": n, "kinds": list(KINDS),
                "gates": [{"gate_id": g[0], "key": g[1], "label_tr": g[2], "label_en": g[3]} for g in GATES],
                "provenance": prov("Kanıt Gezgini durumu")}

    @app.get("/api/v1/ext/evidence/matrix")
    def evidence_matrix(kind: str | None = None, include_superseded: bool = True) -> dict[str, Any]:
        k = kind_arg(kind)
        out = guard(lambda: data.matrix(k, include_superseded))
        out["provenance"] = prov("Kapı matrisi")
        return out

    @app.get("/api/v1/ext/evidence/matrix.csv")
    def evidence_matrix_csv(kind: str | None = None, include_superseded: bool = True) -> Any:
        k = kind_arg(kind)
        text = guard(lambda: matrix_csv(data.matrix(k, include_superseded)))
        name = f"paretiz_kapi_matrisi_{k or 'tum'}.csv"
        return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Paretiz-Status": "exploratory"})

    @app.get("/api/v1/ext/evidence/lineage")
    def evidence_lineage(include_superseded: bool = False) -> dict[str, Any]:
        out = guard(lambda: data.lineage(include_superseded))
        out["provenance"] = prov("Köken grafiği", None)
        out["provenance"]["assumptions"] = out["provenance"]["assumptions"] + [
            "Araç sütunu, hangi platform aracının hangi koşu türünü okuduğunu araçların kaynak kodundaki alan adlarından çıkarır (betimleyici)."]
        return out

    @app.get("/api/v1/ext/evidence/run")
    def evidence_run(run_id: str) -> dict[str, Any]:
        out = guard(lambda: data.card(run_id))
        out = dict(out)
        out["provenance"] = prov("Koşu kartı", run_id)
        return out

    @app.get("/api/v1/ext/evidence/hv")
    def evidence_hv(run_id: str) -> dict[str, Any]:
        out = guard(lambda: data.hv(run_id))
        out["provenance"] = prov("Kuşaklara göre hiperhacim", run_id)
        return out

    @app.get("/api/v1/ext/evidence/verify")
    def evidence_verify(run_id: str) -> dict[str, Any]:
        out = guard(lambda: data.verify(run_id))
        out["provenance"] = prov("Bütünlük denetimi (SHA-256)", run_id)
        return out
