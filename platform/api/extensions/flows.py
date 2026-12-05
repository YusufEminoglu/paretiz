"""Tahsis Akışları / Allocation Flows API routes (``/api/v1/ext/flows/*``).

Desire lines mahalle → park from the model's published, SHA-256 verified
capacity-constrained allocation, before (S0000 status quo) and after a published
portfolio; per-mahalle and per-park detail, walking-time summary and unserved
demand per mahalle. Straight lines, not network paths; model assignment, not
observed behaviour. Computation lives in :mod:`engine.ext_flows`.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import threading
from datetime import datetime, timezone
from collections import OrderedDict
from typing import Any

try:  # annotations are resolved from module globals (postponed evaluation)
    from fastapi import Request
except ImportError:  # pragma: no cover
    Request = Any  # type: ignore[assignment,misc]

from engine.ext_flows import (CHANGE_TOL, DEFAULT_TOP, MAX_TOP, MODES, STATUS_QUO_ID, TIME_EDGES_S, FlowsConflict, FlowsData,
                              FlowsNotFound, FlowsUnavailable, parse_bbox)

ASSUMPTIONS_TR = [
    "Kaynak: paretiz_core'un çözüm için yazdığı kapasite kısıtlı tahsis (demand_id, facility_id, flow, cost); SHA-256 sözleşmeyle doğrulanır. Tahsis yeniden hesaplanmaz.",
    "Akışlar modelin atamasıdır; gözlenen park kullanımı ya da ziyaretçi hareketi değildir.",
    "Çizgiler istek çizgisidir (düz doğru): mahallenin talep düğümlerinin nüfus ağırlıklı merkezinden (EPSG:5253'te hesaplanır) parkın temsil noktasına çizilir. Ağ üzerindeki yol yeniden kurulmaz.",
    "Mahalle → park akışı = mahalledeki düğümlerden o parka atanan akışların toplamı; süre = akışla ağırlıklı ortalama ağ maliyeti (bağlantı süresi dahil), dakika.",
    f"Önce = aynı koşunun mevcut durum çözümü {STATUS_QUO_ID}; sonra = seçilen çözüm. Değişim sınıfı: eklenen, kaldırılan, ±{CHANGE_TOL:g} kişiden fazla artan/azalan.",
    "Hizmet dışı talep = d_n − min(Σ akış, d_n), mahalleye toplanır. Ayrım: açık bir park koşunun erişim eşiği içinde olduğu hâlde kapasite kalmadı (kapasite) ya da eşik içinde açık park yok (eşik). Eşik içi = OD maliyeti + düğüm bağlantı süresi ≤ eşik; kural tahsisle tutarlı değilse ayrım Veri yok kalır.",
    "Çizgi sayısı görünüm kutusu, en az akış ve en çok çizgi süzgeçleriyle sınırlanır; süzgeç dışı toplamlar ayrıca raporlanır.",
    "Hiçbir çözüm en iyi ya da önerilen olarak işaretlenmez; seçim kullanıcınındır.",
]

LINES_CACHE_SIZE = 6
CSV_COLUMNS = ["unit_id", "ilce", "mahalle", "facility_id", "fname", "kind", "new", "flow", "cost_s", "cost_min", "flow_before",
               "flow_after", "delta", "cost_before_s", "cost_after_s", "change", "from_lon", "from_lat", "to_lon", "to_lat"]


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

    def explorer() -> Any:
        rob = getattr(app.state, "ext_robust", None)
        inst = getattr(rob, "_explorer", None) if rob is not None else None
        if inst is not None:
            return inst
        from engine.run_explorer import RunExplorer

        return state("ext_flows_explorer", lambda: RunExplorer(ctx.final_runs, ctx.thesis_root))

    def equity() -> Any:
        from engine.ext_equity import EquityData

        return state("ext_equity", lambda: EquityData(ctx.thesis_root, sites(), ctx.final_runs, explorer()))

    def crowding() -> Any:
        from engine.ext_crowding import CrowdingData

        return state("ext_crowding", lambda: CrowdingData(ctx.thesis_root, equity))

    data = FlowsData(equity, crowding)
    app.state.ext_flows = data

    def prov(method: str, run_id: str | None = None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_flows", inputs=data.inputs(), status="exploratory",
                              assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        from engine.ext_crowding import CrowdingConflict, CrowdingUnavailable
        from engine.ext_equity import EquityConflict, EquityNotFound, EquityUnavailable
        from engine.ext_sites import SitesUnavailable

        try:
            return fn()
        except HTTPException:
            raise
        except (FlowsNotFound, EquityNotFound) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (FlowsConflict, EquityConflict, CrowdingConflict) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (FlowsUnavailable, EquityUnavailable, CrowdingUnavailable, SitesUnavailable, ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Akış verisi okunamadı: {exc}") from exc

    def need(value: str | None, name: str) -> str:
        if not value:
            raise HTTPException(status_code=422, detail=f"{name} gerekli")
        return value

    def line_params(mode: str | None, view: str | None, min_flow: float | None, top: int | None, bbox: str | None) -> dict[str, Any]:
        mode_ = (mode or "all").lower()
        if mode_ not in MODES:
            raise HTTPException(status_code=422, detail=f"mode: {', '.join(MODES)}")
        view_ = (view or "after").lower()
        if view_ not in ("before", "after"):
            raise HTTPException(status_code=422, detail="view: before, after")
        mf = 0.0 if min_flow is None else float(min_flow)
        if not math.isfinite(mf) or not mf >= 0:  # inf / 1e999 / nan -> 422, never 500
            raise HTTPException(status_code=422, detail="min_flow sonlu ve ≥ 0 olmalı")
        tp = DEFAULT_TOP if top is None else int(top)
        if not 1 <= tp <= MAX_TOP:
            raise HTTPException(status_code=422, detail=f"top 1–{MAX_TOP} arasında olmalı")
        try:
            bb = parse_bbox(bbox)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"bbox geçersiz: {exc}") from exc
        return {"mode": mode_, "view": view_, "min_flow": mf, "top": tp, "bbox": bb}

    @app.get("/api/v1/ext/flows/status")
    def flows_status() -> dict[str, Any]:
        def build() -> dict[str, Any]:
            runs = [r for r in equity().runs() if r.get("supported")]
            return {"ready": True, "runs": runs, "status_quo_id": STATUS_QUO_ID, "modes": list(MODES),
                    "params": {"default_top": DEFAULT_TOP, "max_top": MAX_TOP, "change_tol_persons": CHANGE_TOL,
                               "time_edges_s": list(TIME_EDGES_S)},
                    "provenance": prov("Tahsis akışları aracı: düğüm düzeyi tahsis dosyası olan yayımlanmış koşular")}
        return guard(build)

    @app.get("/api/v1/ext/flows/solutions")
    def flows_solutions(run_id: str | None = None) -> dict[str, Any]:
        rid = need(run_id, "run_id")

        def build() -> dict[str, Any]:
            from engine.ext_equity import EquityNotFound

            try:
                res = equity().solutions(rid)
            except EquityNotFound as exc:
                raise FlowsNotFound(str(exc)) from exc
            return {**res, "provenance": prov("Tahsis dosyası olan çözümler", rid)}
        return guard(build)

    # small bounded cache of line payloads (the pair tables themselves are cached in the engine). The ETag is
    # the digest of the payload as first built; provenance.computed_at is stamped at response time and the
    # build time is reported as provenance.cached_at.
    lines_cache: OrderedDict[tuple[Any, ...], tuple[str, dict[str, Any]]] = OrderedDict()
    lock = threading.Lock()

    def dumps(payload: dict[str, Any]) -> bytes:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")

    def cached_json(key: tuple[Any, ...], build: Any) -> tuple[str, dict[str, Any]]:
        with lock:
            hit = lines_cache.get(key)
            if hit is not None:
                lines_cache.move_to_end(key)
                return hit
        payload = guard(build)
        entry = (f'"{hashlib.sha256(dumps(payload)).hexdigest()[:32]}"', payload)
        with lock:
            lines_cache[key] = entry
            while len(lines_cache) > LINES_CACHE_SIZE:
                lines_cache.popitem(last=False)
        return entry

    def respond(request: Any, entry: tuple[str, dict[str, Any]]) -> Any:
        etag, payload = entry
        headers = {"ETag": etag, "Cache-Control": "no-cache"}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        out = dict(payload)  # shallow copy: the cached dict is never mutated
        block = out.get("provenance")
        if isinstance(block, dict):
            out["provenance"] = {**block, "cached_at": block.get("computed_at"),
                                 "computed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        return Response(content=dumps(out), media_type="application/json", headers=headers)

    def digest(rid: str) -> str:
        return guard(lambda: data.run(rid).entry.get("contract_sha256") or "")

    @app.get("/api/v1/ext/flows/lines")
    def flows_lines(request: Request, run_id: str | None = None, solution_id: str | None = None, mode: str | None = None,
                    view: str | None = None, min_flow: float | None = None, top: int | None = None, bbox: str | None = None) -> Any:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")
        p = line_params(mode, view, min_flow, top, bbox)
        key = ("lines", rid, digest(rid), sid, p["mode"], p["view"], p["min_flow"], p["top"], p["bbox"])

        def build() -> dict[str, Any]:
            fc = data.lines(rid, sid, **p)
            return {**fc, "provenance": prov(f"İstek çizgileri ({p['mode']}): {sid} ile {STATUS_QUO_ID}", rid)}
        return respond(request, cached_json(key, build))

    @app.get("/api/v1/ext/flows/lines.csv")
    def flows_lines_csv(run_id: str | None = None, solution_id: str | None = None, mode: str | None = None, view: str | None = None,
                        min_flow: float | None = None, top: int | None = None, bbox: str | None = None) -> Any:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")
        p = line_params(mode, view, min_flow, top, bbox)
        rows = guard(lambda: data.lines_rows(rid, sid, **p))
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(["# run_id", rid, "solution_id", sid, "mode", p["mode"], "view", p["view"], "min_flow", p["min_flow"], "top", p["top"],
                         "status", "exploratory (model assignment, straight desire lines, not network paths)"])
        writer.writerow(CSV_COLUMNS)
        for row in rows:  # empty cell = Veri yok, never 0
            writer.writerow(["" if row.get(c) is None else row.get(c) for c in CSV_COLUMNS])
        block = prov(f"İstek çizgileri CSV ({p['mode']}): {sid} ile {STATUS_QUO_ID}", rid)
        header = json.dumps({k: block[k] for k in ("method", "engine", "status", "computed_at", "run_id") if k in block}, ensure_ascii=True)
        name = f"tahsis_akislari_{rid[:24]}_{sid}_{p['mode']}.csv".replace("/", "_")
        return Response(content="﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Paretiz-Provenance": header,
                                 "Cache-Control": "no-store"})

    @app.get("/api/v1/ext/flows/units")
    def flows_units(request: Request, run_id: str | None = None, solution_id: str | None = None) -> Any:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")
        key = ("units", rid, digest(rid), sid)

        def build() -> dict[str, Any]:
            fc = data.units_geojson(rid, sid)
            return {**fc, "run_id": rid, "solution_id": sid, "status_quo_id": STATUS_QUO_ID, "crs": "EPSG:4326",
                    "provenance": prov(f"Hizmet dışı talep (mahalle): {sid} ile {STATUS_QUO_ID}", rid)}
        return respond(request, cached_json(key, build))

    @app.get("/api/v1/ext/flows/summary")
    def flows_summary(run_id: str | None = None, solution_id: str | None = None) -> dict[str, Any]:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")
        return guard(lambda: {**data.summary(rid, sid), "provenance": prov(f"Tahsis akışları özeti: {sid} ile {STATUS_QUO_ID}", rid)})

    @app.get("/api/v1/ext/flows/mahalle/{unit_id}")
    def flows_mahalle(unit_id: str, run_id: str | None = None, solution_id: str | None = None) -> dict[str, Any]:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")
        return guard(lambda: {**data.mahalle(rid, sid, unit_id), "provenance": prov(f"Mahalle akışları: {unit_id}, {sid}", rid)})

    @app.get("/api/v1/ext/flows/facility/{facility_id}")
    def flows_facility(facility_id: str, run_id: str | None = None, solution_id: str | None = None) -> dict[str, Any]:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")
        return guard(lambda: {**data.facility(rid, sid, facility_id), "provenance": prov(f"Park hizmet alanı: {facility_id}, {sid}", rid)})
