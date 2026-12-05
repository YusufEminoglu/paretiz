"""İlçe Karşılaştırma / District Comparison API routes (``/api/v1/ext/districts/*``).

The 11 FUR districts side by side, status quo and (optionally) after a published
portfolio. Every value is read from the engine that owns it (standards, equity,
crowding, feasible, robust) through the instances registered on ``app.state``,
looked up at request time. Districts are listed alphabetically and never ranked;
sorting is the user's. Computation lives in :mod:`engine.ext_districts`.
"""
from __future__ import annotations

import json
import re
from typing import Any

from engine.ext_catalog import scrub_text
from engine.ext_districts import (INDICATORS, MODES, DistrictsData, DistrictsNotFound, DistrictsUnavailable, table_csv,
                                  table_xlsx, validate_mode)

ASSUMPTIONS_TR = [
    "Keşifsel ilçe karşılaştırması: yeni optimizasyon yapılmaz; ilçeler derecelendirilmez, hiçbir ilçe ya da çözüm 'en iyi / optimal / önerilen' diye işaretlenmez. Sıralama kullanıcının seçimidir.",
    "Değerler kaynak modüllerden okunur: park m²/kişi, 5/10 dk yürüyüş payı ve afet toplanma alanı m²/kişi (Yeşil Alan Standartları), hizmet alan pay (Hakkaniyet Etkisi), dolu parklara atanan sakin payı (Park Kapasite Baskısı), müdahale sayısı, maliyet vekili payı ve kanıt sınıfları (Uygulanabilirlik), aday sağlamlık sınıfları (Sağlamlık Atlası).",
    "MPYY 10 m²/kişi ve AFAD 1,5 m²/kişi planlama referanslarıdır; yasal uyum denetimi değildir.",
    "Hizmet alan pay ve dolu park payı modelin kapasite kısıtlı atamasıdır (yayımlanmış, SHA-256 doğrulanmış tahsis dosyası; önce = aynı koşunun S0000 çözümü); gözlenen kullanım değildir. Tahsis dosyası olmayan çözümde bu sütunlar 'Veri yok' kalır.",
    "Portföy yalnız koşusunun kipindeki standart göstergelerini değiştirir: gündelik koşu park m²/kişi ve yürüyüş paylarını, afet koşusu AFAD toplanma alanını. Öteki kipin 'sonra' değeri 'Veri yok' kalır (bu koşunun kipi değil). Tahsis dosyası olmayan çözümde 'önce' S0000'dan okunur, 'sonra' Veri yok kalır.",
    "Portföy sütunları yalnız bir portföy seçildiğinde doldurulur; portföyün dokunmadığı ilçede 0 gerçek sıfırdır. Eksik değer 'Veri yok' kalır, 0 ile doldurulmaz.",
    "Radar ölçeği 11 ilçe içindeki yüzdelik konumdur (en düşük 0, en yüksek 100); yön ya da iyilik yargısı taşımaz.",
    "İlçe sınırları 391 mahallenin EPSG:5253'te birleştirilmesiyle üretilir, EPSG:4326'da gösterilir.",
]


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value or "")).strip("_")[:40] or "x"


def register(app: Any, ctx: Any) -> None:
    from fastapi import HTTPException
    from fastapi.responses import Response

    def lookup(name: str) -> Any:
        return getattr(app.state, name, None)

    data = DistrictsData(lookup, ctx.final_runs)
    app.state.ext_districts = data

    def prov(method: str, run_id: str | None = None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_districts", inputs=data.inputs() + ([f"published_run:{run_id}"] if run_id else []),
                              status="exploratory", assumptions=ASSUMPTIONS_TR, run_id=run_id)

    def guard(fn: Any) -> Any:
        from engine.ext_crowding import CrowdingNotFound
        from engine.ext_equity import EquityNotFound
        from engine.ext_feasible import FeasibleNotFound
        from engine.ext_standards import StandardsNotFound

        try:
            return fn()
        except HTTPException:
            raise
        except (DistrictsNotFound, StandardsNotFound, EquityNotFound, FeasibleNotFound, CrowdingNotFound) as exc:
            raise HTTPException(status_code=404, detail=scrub_text(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=scrub_text(exc)) from exc
        except (DistrictsUnavailable, ImportError, OSError, RuntimeError) as exc:
            raise HTTPException(status_code=503, detail=scrub_text(f"İlçe karşılaştırması kurulamadı: {exc}")) from exc

    def args(run_id: str | None, solution_id: str | None, mode: str | None) -> tuple[str | None, str | None, str]:
        rid = (run_id or "").strip() or None
        sid = (solution_id or "").strip() or None
        try:
            m = validate_mode(mode)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if sid and not rid:
            raise HTTPException(status_code=422, detail="solution_id için run_id gereklidir.")
        return rid, sid, m

    @app.get("/api/v1/ext/districts/status")
    def districts_status() -> dict[str, Any]:
        def build() -> dict[str, Any]:
            out = data.status()
            try:
                out["runs"] = data.runs()
            except Exception as exc:  # noqa: BLE001 - the status stays readable without runs
                out["runs"], out["runs_error"] = [], scrub_text(exc)
            out["provenance"] = prov("İlçe karşılaştırma aracı durumu")
            return out
        return guard(build)

    @app.get("/api/v1/ext/districts/solutions")
    def districts_solutions(run_id: str | None = None) -> dict[str, Any]:
        rid = (run_id or "").strip()
        if not rid:
            raise HTTPException(status_code=422, detail="run_id gerekli")
        return guard(lambda: {**data.solutions(rid), "provenance": prov("Tahsis dosyası yayımlanmış çözümler", rid)})

    @app.get("/api/v1/ext/districts/table")
    def districts_table(run_id: str | None = None, solution_id: str | None = None, mode: str = "both") -> dict[str, Any]:
        rid, sid, m = args(run_id, solution_id, mode)

        def build() -> dict[str, Any]:
            res = dict(data.table(rid, sid))
            res["mode"] = m
            label = f"{rid}/{sid}" if sid else (f"{rid}/S0000" if rid else "mevcut durum")
            res["provenance"] = prov(f"İlçe karşılaştırması ({label})", rid)
            return res
        return guard(build)

    @app.get("/api/v1/ext/districts/geojson")
    def districts_geojson() -> dict[str, Any]:
        return guard(lambda: {**data.geojson(), "provenance": prov("İlçe sınırları (391 mahalle EPSG:5253'te birleştirildi)")})

    def export(rid: str | None, sid: str | None, m: str) -> tuple[dict[str, Any], list[tuple[str, Any]], str]:
        res = data.table(rid, sid)
        block = prov("İlçe karşılaştırması dışa aktarımı", rid)
        meta = [("run_id", rid), ("solution_id", sid or ("S0000" if rid else None)), ("mode", m),
                ("status", block.get("status")), ("computed_at", block.get("computed_at")), ("engine", "engine.ext_districts"),
                ("empty_cell", "Veri yok")]
        meta += [(f"assumption_{i + 1}", a) for i, a in enumerate(ASSUMPTIONS_TR)]
        tag = f"{_safe(rid[-24:])}_{_safe(sid)}" if rid and sid else (f"{_safe(rid[-24:])}_S0000" if rid else "mevcut")
        return res, meta, f"ilce_karsilastirma_{tag}_{m}"

    @app.get("/api/v1/ext/districts/table.csv")
    def districts_table_csv(run_id: str | None = None, solution_id: str | None = None, mode: str = "both") -> Any:
        rid, sid, m = args(run_id, solution_id, mode)
        res, meta, name = guard(lambda: export(rid, sid, m))
        header = json.dumps({k: v for k, v in meta[:6]}, ensure_ascii=True)
        return Response(content=table_csv(res, m, meta[:7]), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}.csv"', "X-Paretiz-Provenance": header})

    @app.get("/api/v1/ext/districts/table.xlsx")
    def districts_table_xlsx(run_id: str | None = None, solution_id: str | None = None, mode: str = "both") -> Any:
        rid, sid, m = args(run_id, solution_id, mode)
        res, meta, name = guard(lambda: export(rid, sid, m))
        try:
            body = table_xlsx(res, m, meta)
        except ImportError as exc:
            raise HTTPException(status_code=503, detail="XLSX için openpyxl kurulu değil; CSV kullanın.") from exc
        return Response(content=body, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


__all__ = ["register", "INDICATORS", "MODES"]
