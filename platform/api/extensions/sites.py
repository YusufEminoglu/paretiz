"""Aday Alan Gezgini & Senaryo Eskizi — candidate explorer + manual what-if sketch.

Routes under ``/api/v1/ext/sites``. Every computed payload is exploratory: the
user hand-picks candidates, nothing is optimised or ranked, and no U/C/R/Q
objective is recomputed. Computation lives in :mod:`engine.ext_sites`.
"""
from __future__ import annotations

from typing import Any

try:  # annotations are resolved from module globals (postponed evaluation)
    from fastapi import Request
except ImportError:  # pragma: no cover
    Request = Any  # type: ignore[assignment,misc]

from engine.ext_sites import MAX_PICKS, MAX_PORTFOLIO, THRESHOLDS_S, SitesData, SitesUnavailable

ASSUMPTIONS_TR = [
    "Kullanıcı seçimi; optimizasyon, NSGA-II veya otomatik öneri yok.",
    "Erişim: yayımlanmış düğüm→tesis yaya OD'si (tf_od_node_facility, 1800 s kesim); gündelik kip N0 (bozulmamış ağ, 4,5 km/sa), afet kipi N1 (eğim + enkaz yavaşlaması).",
    "Önce = her talep düğümünün mevcut arza en kısa süresi; sonra = seçilen adaylar eklenmiş hâli. Kapasite kısıtlı atama ve U/C/R/Q amaçları yeniden hesaplanmaz.",
    "Nüfus = bina nüfusunun ağ düğümlerine aktarılmış hâli (tf_demand_nodes.d_n); ağırlıklı nüfus d_n × w_n.",
    "400/800 m çevre nüfusu ve en yakın park uzaklığı Öklid, EPSG:5253, aday kenarından.",
    "Kesin dışlama adaylarının OD'si yoktur; erişim etkisine katılmaz (Veri yok).",
]


def _csv(value: str | None) -> list[str] | None:
    if not value:
        return None
    items = [v.strip() for v in value.split(",") if v.strip()]
    return items or None


def _num(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except ValueError as exc:
        raise ValueError(f"not a number: {value!r}") from exc
    return number


def _mode_from_run(run_id: str) -> str | None:
    low = run_id.lower()
    if "afet" in low:
        return "emergency"
    if "gundelik" in low or "daily" in low:
        return "daily"
    return None


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException

    # One shared instance per app: extensions that register earlier (alphabetical order) may already have
    # created it, and a second copy would hold the 8 M-row OD matrix twice.
    data = getattr(app.state, "ext_sites", None) or SitesData(ctx.thesis_root, ctx.platform_root)
    app.state.ext_sites = data

    def prov(method: str, extra: list[str] | None = None) -> dict[str, Any]:
        return ctx.provenance(method=method, engine="engine.ext_sites", inputs=data.inputs(), status="exploratory",
                              assumptions=ASSUMPTIONS_TR + (extra or []))

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except SitesUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=f"Aday verisi okunamadı: {exc}") from exc

    @app.get("/api/v1/ext/sites/status")
    def sites_status(warm: bool = False) -> dict[str, Any]:
        if warm:
            data.warm()
        return {**data.status(), "max_picks": MAX_PICKS, "thresholds_s": list(THRESHOLDS_S)}

    @app.get("/api/v1/ext/sites/facets")
    def sites_facets() -> dict[str, Any]:
        return guard(lambda: {**data.facets(), "provenance": prov("Aday havuzu özeti")})

    @app.get("/api/v1/ext/sites/pool")
    def sites_pool(types: str | None = "create,upgrade", ilce: str | None = None, audit: str | None = None,
                   own: str | None = None, area_min: str | None = None, area_max: str | None = None,
                   need_min: str | None = None, vuln_min: str | None = None, q: str | None = None,
                   sort: str = "priority_rank", desc: bool = False, limit: int = 1500) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            result = data.query(types=_csv(types), ilce=_csv(ilce), audit=_csv(audit), own=_csv(own),
                                area_min=_num(area_min), area_max=_num(area_max), need_min=_num(need_min),
                                vuln_min=_num(vuln_min), search=q, sort=sort, desc=desc, limit=limit)
            return {**result, "provenance": prov("Aday havuzu süzgeci (salt okunur)")}
        return guard(build)

    @app.get("/api/v1/ext/sites/candidates/{candidate_id}")
    def sites_candidate(candidate_id: str, run_id: str | None = None, mode: str = "daily") -> dict[str, Any]:
        def build() -> dict[str, Any]:
            row = data.candidate(candidate_id, mode=mode)
            if row is None:
                raise HTTPException(status_code=404, detail="Aday havuzunda böyle bir aday yok.")
            frequency = None
            if run_id:
                try:
                    frequency = data.run_frequency(ctx.final_runs, run_id, candidate_id)
                except LookupError:
                    frequency = {"run_id": run_id, "error": "not_found"}
                except (OSError, ValueError) as exc:
                    frequency = {"run_id": run_id, "error": str(exc)}
            return {**row, "frequency": frequency, "provenance": prov("Aday kartı: öznitelik, havuz yüzdeliği, çevre bağlamı")}
        return guard(build)

    @app.get("/api/v1/ext/sites/mahalle")
    def sites_mahalle(request: Request) -> Any:
        try:
            return ctx.etag_cache.respond(request, "ext-sites-mahalle", lambda: {**data.mahalle_fc(), "provenance": prov("Mahalle sınırları (sunum kopyası)")})
        except (SitesUnavailable, ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/v1/ext/sites/sketch/evaluate")
    def sites_evaluate(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        ids = payload.get("candidate_ids")
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise HTTPException(status_code=422, detail="candidate_ids must be a list of strings")
        source = payload.get("source", "sketch")
        if source not in ("sketch", "final_run"):
            raise HTTPException(status_code=422, detail="source must be sketch or final_run")
        mode = str(payload.get("mode", "daily"))
        threshold = payload.get("map_threshold", 600)
        if not isinstance(threshold, int) or isinstance(threshold, bool):
            raise HTTPException(status_code=422, detail="map_threshold must be an integer")
        cap = MAX_PICKS if source == "sketch" else MAX_PORTFOLIO
        extra = []
        if source == "final_run":
            run_id = str(payload.get("run_id") or "")
            extra.append(f"Karşılaştırma: yayımlanmış koşu {run_id} portföyü {payload.get('solution_id')}; betimleyici, sıralama yok. "
                         "Koşunun kendi U/C/R/Q değerleri değil, aynı keşifsel erişim ölçüsü.")
        result = guard(lambda: data.evaluate(ids, mode=mode, map_threshold=threshold, max_picks=cap))
        if source == "final_run":
            result["run_id"] = payload.get("run_id")
            result["solution_id"] = payload.get("solution_id")
            result["run_mode_hint"] = _mode_from_run(str(payload.get("run_id") or ""))
        result["source"] = source
        result["provenance"] = prov("Senaryo eskizi: el ile seçilen adaylarla önce/sonra yaya erişimi", extra)
        return result
