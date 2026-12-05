"""Hakkaniyet Etkisi / Equity Impact — distributional reading of a published portfolio.

Routes under ``/api/v1/ext/equity``. The allocation parquet paretiz_core wrote
for a solution is compared with the status quo (S0000) of the same run, at
demand-node level, then aggregated to mahalle, district and vulnerability
quintile. Nothing is optimised, re-allocated or ranked; computation lives in
:mod:`engine.ext_equity`.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import threading
from collections import OrderedDict
from typing import Any

try:  # annotations are resolved from module globals (postponed evaluation)
    from fastapi import Request
except ImportError:  # pragma: no cover
    Request = Any  # type: ignore[assignment,misc]

from engine.placenames import district_name, mahalle_name
from engine.ext_equity import (RULE_S, STATUS_QUO_ID, TOL_PP, TOL_S, EquityConflict, EquityData, EquityNotFound,
                               EquityUnavailable)

ASSUMPTIONS_TR = [
    "Kaynak: paretiz_core'un çözüm için yazdığı kapasite kısıtlı tahsis (demand_id, facility_id, flow, cost); SHA-256 sözleşmeyle doğrulanır. Tahsis yeniden hesaplanmaz.",
    f"Önce = aynı koşunun mevcut durum çözümü {STATUS_QUO_ID} (boş portföy); sonra = seçilen çözüm.",
    "Talep birimi: tf_demand_nodes düğümü; nüfus d_n, kırılganlık ağırlığı w_n (U amacındaki ağırlık, β=1). Düğüm birincil unit_id mahallesine atanır.",
    "Hizmet payı = min(Σ akış, d_n) / d_n; akışlar 0,01 kişiye yuvarlanmış olduğundan d_n'yi aşan yuvarlama payı kırpılır ve raporlanır.",
    "Erişim süresi = hizmet alan akışın akışla ağırlıklı ortalama ağ maliyeti (saniye, bağlantı süresi dahil); hizmet almayan nüfus bu ortalamaya girmez.",
    f"Kazanan/kaybeden: hizmet payı değişimi ±{TOL_PP:g} yüzde puan; pay değişmediyse erişim süresi ±{TOL_S:g} s. Kapasite yeniden dağıldığından bazı mahalleler kaybedebilir.",
    f"5 dk kuralı vekili: tahsis edilen tesise ağ yürüme maliyeti ≤ {RULE_S:g} s olan nüfus payı (gündelik N0 4,5 km/sa'te ≈ 375 m). Öklid 300 m değildir.",
    "Dağılım ölçüleri kişi ağırlıklıdır; Atkinson ε ≥ 1 sıfır değer içeren dağılımda tanımsızdır (Veri yok).",
    "Kırılganlık beşlileri w_n'nin nüfus ağırlıklı beşlileridir (B5 en kırılgan). Yoğunlaşma endeksi > 0: hizmet payı artışı kırılgan kesimde yoğunlaşıyor.",
    "Hiçbir çözüm en iyi ya da önerilen olarak işaretlenmez; seçim kullanıcınındır.",
]

MAHALLE_CACHE_SIZE = 8

CSV_COLUMNS = ["unit_id", "ilce_key", "mahalle_key", "ilce_ad", "mahalle_ad", "pop", "wpop", "share_before", "share_after", "d_share_pp",
               "time_before_s", "time_after_s", "d_time_s", "newly_served", "lost_served", "net_served",
               "rule_before", "rule_after", "class", "pop_total_census"]


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException
    from fastapi.responses import Response

    from engine.ext_sites import SitesData, SitesUnavailable
    from engine.run_explorer import RunExplorer

    sites = getattr(app.state, "ext_sites", None) or SitesData(ctx.thesis_root, ctx.platform_root)
    app.state.ext_sites = sites  # shared with the extensions that register later
    data = EquityData(ctx.thesis_root, sites, ctx.final_runs, RunExplorer(ctx.final_runs, ctx.thesis_root))
    app.state.ext_equity = data

    def prov(method: str, run_id: str | None = None, extra: list[str] | None = None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_equity", inputs=data.inputs(), status="exploratory",
                              assumptions=ASSUMPTIONS_TR + (extra or []), run_id=run_id)

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except HTTPException:
            raise
        except EquityNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except EquityConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except (EquityUnavailable, SitesUnavailable) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Hakkaniyet verisi okunamadı: {exc}") from exc

    def need(value: str | None, name: str) -> str:
        if not value:
            raise HTTPException(status_code=422, detail=f"{name} gerekli")
        return value

    @app.get("/api/v1/ext/equity/status")
    def equity_status() -> dict[str, Any]:
        def build() -> dict[str, Any]:
            runs = data.runs()
            return {"ready": True, "runs": runs, "status_quo_id": STATUS_QUO_ID,
                    "params": {"rule_s": RULE_S, "tol_pp": TOL_PP, "tol_s": TOL_S},
                    "provenance": prov("Hakkaniyet aracı: tahsis dosyası olan yayımlanmış koşular")}
        return guard(build)

    @app.get("/api/v1/ext/equity/solutions")
    def equity_solutions(run_id: str | None = None) -> dict[str, Any]:
        rid = need(run_id, "run_id")
        return guard(lambda: {**data.solutions(rid), "provenance": prov("Tahsis dosyası olan çözümler", rid)})

    @app.get("/api/v1/ext/equity/summary")
    def equity_summary(run_id: str | None = None, solution_id: str | None = None) -> dict[str, Any]:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")
        return guard(lambda: {**data.summary(rid, sid),
                              "provenance": prov(f"Hakkaniyet özeti: {sid} ile {STATUS_QUO_ID} tahsis farkı", rid)})

    # Own small bounded cache for the ~0.9 MB mahalle payloads, so they never evict the shared core layers.
    mahalle_cache: OrderedDict[tuple[str, str, str], tuple[str, bytes]] = OrderedDict()
    mahalle_lock = threading.Lock()

    def mahalle_bytes(rid: str, sid: str) -> tuple[str, bytes]:
        key = (rid, guard(lambda: data.digest(rid)), sid)  # contract digest: a republish gets a new entry
        with mahalle_lock:
            hit = mahalle_cache.get(key)
            if hit is not None:
                mahalle_cache.move_to_end(key)
                return hit
        fc = guard(lambda: data.mahalle_geojson(rid, sid))  # built lazily, only on a cache miss
        payload = {**fc, "run_id": rid, "solution_id": sid, "status_quo_id": STATUS_QUO_ID, "crs": "EPSG:4326",
                   "contract_sha256": key[1] or None,
                   "provenance": prov(f"Mahalle önce/sonra: {sid} ile {STATUS_QUO_ID}", rid)}
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        entry = (f'"{hashlib.sha256(body).hexdigest()[:32]}"', body)
        with mahalle_lock:
            mahalle_cache[key] = entry
            while len(mahalle_cache) > MAHALLE_CACHE_SIZE:
                mahalle_cache.popitem(last=False)
        return entry

    @app.get("/api/v1/ext/equity/mahalle")
    def equity_mahalle(request: Request, run_id: str | None = None, solution_id: str | None = None) -> Any:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")
        etag, body = mahalle_bytes(rid, sid)
        headers = {"ETag": etag, "Cache-Control": "no-cache"}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        return Response(content=body, media_type="application/json", headers=headers)

    @app.get("/api/v1/ext/equity/compare")
    def equity_compare(run_id: str | None = None, a: str | None = None, b: str | None = None) -> dict[str, Any]:
        rid, sa, sb = need(run_id, "run_id"), need(a, "a"), need(b, "b")
        return guard(lambda: {**data.compare(rid, sa, sb),
                              "provenance": prov(f"İki çözüm yan yana: {sa} ve {sb} (her biri {STATUS_QUO_ID}'a göre)", rid,
                                                 ["Karşılaştırma betimleyicidir; sıralama yok."])})

    @app.get("/api/v1/ext/equity/mahalle.csv")
    def equity_mahalle_csv(run_id: str | None = None, solution_id: str | None = None) -> Any:
        rid, sid = need(run_id, "run_id"), need(solution_id, "solution_id")
        rows = guard(lambda: data.mahalle_rows(rid, sid))
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(CSV_COLUMNS)
        for row in rows:  # empty cell = Veri yok, never 0
            row = {**row, "ilce_ad": district_name(row.get("ilce_key")), "mahalle_ad": mahalle_name(row.get("unit_id"))}
            writer.writerow(["" if row.get(c) is None else row.get(c) for c in CSV_COLUMNS])
        block = prov(f"Mahalle önce/sonra CSV: {sid} ile {STATUS_QUO_ID}", rid)
        header = json.dumps({k: block[k] for k in ("method", "engine", "status", "computed_at", "run_id") if k in block},
                            ensure_ascii=True)
        name = f"hakkaniyet_{rid[:24]}_{sid}.csv".replace("/", "_")
        return Response(content="﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Paretiz-Provenance": header})
