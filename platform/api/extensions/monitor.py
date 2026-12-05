"""Uygulama İzleme / Implementation Monitoring — REST API under /api/v1/ext/monitor.

After a portfolio is adopted, planners track each intervention's implementation:
status, planned and actual dates, responsible unit, realised cost (entered;
never mixed with the model's relative cost proxy), notes and attachment links.
Plans are built from a published Pareto portfolio, optionally with the phases of
the Etaplama engine. Storage is an append-only SHA-256 chained event log
(``.local/monitor.json`` or ``PARETIZ_MONITOR_PATH``); plan deletion is a tombstone.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
import re
from datetime import date
from typing import Any

try:  # Routes need Request resolvable at module level when annotations are postponed.
    from fastapi import Request
except ImportError:  # pragma: no cover
    Request = Any  # type: ignore[assignment,misc]

from api import access
from engine.ext_monitor import (
    EDITABLE_FIELDS,
    MAX_ACTOR,
    MAX_ATTACHMENTS,
    MAX_ITEMS,
    MAX_LINK_LABEL,
    MAX_LOG_BYTES,
    MAX_NAME,
    MAX_NOTES,
    MAX_PHASE_MONTHS,
    MAX_PLAN_CREATIONS,
    MAX_PLANS,
    MAX_RESPONSIBLE,
    MAX_URL,
    MIN_PHASE_MONTHS,
    MONITOR_SCHEMA,
    STATUS_META,
    STATUSES,
    MonitorConflict,
    MonitorError,
    MonitorIntegrityError,
    MonitorTooLarge,
    PlanNotFound,
    build_items,
    clean_date,
    default_monitor_path,
    expected_access,
    plan_csv,
    plan_geojson,
    plan_summary,
    plan_view,
    plan_xlsx,
    progress,
    safe_id,
    store_for,
)

METHOD = "implementation monitoring of an adopted portfolio"
AUTO_RULES = ("saglamlik", "erisim_maliyet", "ilce_dengesi")
MAX_BODY_BYTES = 64 * 1024
ASSUMPTIONS_TR = [
    "İzleme planı yayımlanmış bir Pareto portföyünden kurulur; yeni portföy üretilmez, hiçbir çözüm 'en iyi / optimal / önerilen' diye etiketlenmez.",
    "Durum, tarih, sorumlu birim, gerçekleşen maliyet, not ve bağlantılar kullanıcı girdisidir; her değişiklik SHA-256 zincirli eklemeli olay günlüğüne yazılır ve güncel durum günlükten türetilir.",
    "Gerçekleşen maliyet girilen tutardır; modelin bağıl maliyet vekili q_j (relative_proxy_only) ile toplanmaz, oranlanmaz ve karşılaştırılmaz.",
    "Gecikme: planlanan bitiş tarihi bugünden önce olan ve durumu tamamlandı ya da iptal olmayan müdahale.",
    "Plan ile gerçekleşen karşılaştırmasındaki kişi sayıları yayımlanmış yaya OD'si üzerinde ext_sites keşifsel ölçüsüdür; ölçülmüş kullanım değildir.",
    "Eksik değer 'Veri yok' olarak kalır, sıfırla doldurulmaz. Analitik CRS EPSG:5253, gösterim EPSG:4326.",
]


def _current_user(request: Any) -> str:
    """HTTP Basic username when auth is on, else 'yerel'."""
    if not os.environ.get(access.AUTH_ENV):
        return "yerel"
    auth = request.headers.get("authorization", "") if request is not None else ""
    if auth.lower().startswith("basic "):
        try:
            name = base64.b64decode(auth[6:].strip()).decode("utf-8").partition(":")[0].strip()
            if name:
                return name[:MAX_ACTOR]
        except (ValueError, binascii.Error, UnicodeDecodeError):
            pass
    return "yerel"


def _actor(request: Any, data: dict[str, Any]) -> str:
    user = _current_user(request)
    if user != "yerel":
        return user
    label = data.get("actor") if isinstance(data.get("actor"), str) else data.get("author")
    if isinstance(label, str) and label.strip() and all(ord(ch) >= 32 for ch in label):
        return label.strip()[:MAX_ACTOR]
    return "yerel"


def _safe_filename(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value or "")).strip("_")[:48] or "plan"


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException
    from fastapi.responses import Response

    def store():
        override = getattr(app.state, "ext_monitor_path", None)
        return store_for(override or default_monitor_path(ctx.platform_root))

    def get_sites() -> Any:
        existing = getattr(app.state, "ext_sites", None)
        if existing is not None:
            return existing
        from engine.ext_sites import SitesData

        created = SitesData(ctx.thesis_root, ctx.platform_root)
        app.state.ext_sites = created
        return created

    def prov(operation: str, run_id: str | None = None, *, with_od: bool = False) -> dict[str, Any]:
        inputs = [".local/monitor.json"]
        if run_id:
            inputs.append(f"published_run:{run_id}")
        if with_od:
            inputs += get_sites().inputs()
        block = ctx.provenance(method=METHOD, engine="engine.ext_monitor", inputs=inputs, status="exploratory",
                               assumptions=ASSUMPTIONS_TR, run_id=run_id)
        block["operation"] = operation
        block["user_entered_tracking"] = True
        return block

    def guard(fn: Any, *, write: bool = False) -> Any:
        from engine.final_runs import ContractInvalid, FinalRunNotFound

        try:
            return fn()
        except HTTPException:
            raise
        except (PlanNotFound, FinalRunNotFound) as exc:
            raise HTTPException(status_code=404, detail=str(exc) or "Bulunamadı.") from exc
        except MonitorConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except MonitorTooLarge as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except MonitorIntegrityError as exc:
            raise HTTPException(status_code=409 if write else 503, detail=str(exc)) from exc
        except (MonitorError, ContractInvalid) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except LookupError as exc:  # SolutionNotFound of the phasing engine
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (ImportError, OSError, RuntimeError) as exc:
            raise HTTPException(status_code=503, detail=f"İzleme verisine erişilemedi: {exc}") from exc

    def body_dict(request: Any, payload: Any) -> dict[str, Any]:
        length = request.headers.get("content-length") if request is not None else None
        if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
            raise HTTPException(status_code=413, detail=f"İstek gövdesi {MAX_BODY_BYTES // 1024} KB sınırını aşıyor.")
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="JSON nesnesi bekleniyor.")
        return payload

    def path_id(value: str, what: str) -> str:
        try:
            return safe_id(value, what)
        except MonitorError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    def parse_today(today: str | None) -> date | None:
        if today is None or not today.strip():
            return None
        try:
            return date.fromisoformat(clean_date(today, "today") or "")
        except (MonitorError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    def runs_list() -> list[dict[str, Any]]:
        runs = []
        for row in ctx.final_runs.summaries():
            if row.get("load_error"):
                continue
            runs.append({"run_id": row["run_id"], "title": row.get("title"), "solutions": row.get("solution_count"),
                         "research_result_ready": bool((row.get("readiness") or {}).get("research_result_ready")),
                         "superseded": bool(row.get("superseded"))})
        runs.sort(key=lambda r: r["run_id"], reverse=True)
        runs.sort(key=lambda r: ("assembled" not in r["run_id"], not r["research_result_ready"], r["superseded"]))
        return runs

    # ------------------------------------------------------------------ status
    @app.get("/api/v1/ext/monitor/status")
    def monitor_status(request: Request, run_id: str | None = None) -> dict[str, Any]:
        st = store()
        check = st.verify()
        n_plans = None
        try:
            n_plans = len(st.live_plans())
        except MonitorIntegrityError:
            pass
        out: dict[str, Any] = {
            "tool": "monitor",
            "method": METHOD,
            "schema": MONITOR_SCHEMA,
            "user": _current_user(request),
            "statuses": [{"key": s, "label_tr": STATUS_META[s]["tr"], "label_en": STATUS_META[s]["en"],
                          "color": STATUS_META[s]["color"]} for s in STATUSES],
            "editable_fields": list(EDITABLE_FIELDS),
            "phasing_rules": list(AUTO_RULES),
            "limits": {"max_plans": MAX_PLANS, "max_items": MAX_ITEMS, "max_name": MAX_NAME, "max_notes": MAX_NOTES,
                       "max_responsible": MAX_RESPONSIBLE, "max_attachments": MAX_ATTACHMENTS, "max_url": MAX_URL,
                       "max_link_label": MAX_LINK_LABEL, "phase_months": [MIN_PHASE_MONTHS, MAX_PHASE_MONTHS],
                       "max_body_bytes": MAX_BODY_BYTES, "max_log_bytes": MAX_LOG_BYTES,
                       "max_plan_creations": MAX_PLAN_CREATIONS},
            "store": {"file": st.path.name, "n_events": check.get("n_events"), "n_plans": n_plans,
                      "verified": check.get("verified")},
        }
        try:
            out["runs"] = runs_list()
        except (OSError, ValueError) as exc:
            out["runs"] = []
            out["runs_error"] = str(exc)
        if run_id:
            try:
                rid = safe_id(run_id, "run_id", run=True)
            except MonitorError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

            def sols() -> list[dict[str, Any]]:
                run = ctx.final_runs.get(rid)
                return [{"solution_id": s["solution_id"], "n_selected": len(s.get("selected_interventions") or []),
                         "feasible": bool(s.get("feasible")), "objectives": s.get("objective_values") or {}}
                        for s in run.contract["pareto_front"]["solutions"]]
            out["run_id"] = rid
            out["solutions"] = guard(sols)
        out["provenance"] = prov("status", run_id)
        return out

    # ------------------------------------------------------------------ plans
    @app.get("/api/v1/ext/monitor/plans")
    def monitor_plans() -> dict[str, Any]:
        def run() -> dict[str, Any]:
            st = store()
            plans = sorted(st.live_plans().values(), key=lambda p: p["created_at"] or "", reverse=True)
            return {"plans": [plan_summary(p) for p in plans], "max_plans": MAX_PLANS, "verify": st.verify(),
                    "provenance": prov("plans list")}
        return guard(run)

    @app.post("/api/v1/ext/monitor/plans", status_code=201)
    def monitor_create(request: Request, payload: Any = Body(...)) -> dict[str, Any]:
        data = body_dict(request, payload)
        actor = _actor(request, data)

        def run() -> dict[str, Any]:
            from engine.ext_phasing import PhasingEngine, infer_mode_from_run, infer_threshold_from_run

            run_id = safe_id(data.get("run_id"), "run_id", run=True)
            sol_id = safe_id(data.get("solution_id"), "solution_id")
            start = clean_date(data.get("start_date"), "start_date")
            months = data.get("phase_months")
            if months is not None:
                if isinstance(months, bool) or not isinstance(months, int) or not (MIN_PHASE_MONTHS <= months <= MAX_PHASE_MONTHS):
                    raise MonitorError(f"phase_months {MIN_PHASE_MONTHS}–{MAX_PHASE_MONTHS} arasında bir tam sayı olmalı.")
            if start and not months:
                months = 12
            if months and not start:
                raise MonitorError("phase_months için start_date gerekli.")
            phasing_req = data.get("phasing")
            engine = PhasingEngine(ctx.final_runs, get_sites())
            run_obj, solution = engine._get_run_and_solution(run_id, sol_id)
            n_sel = len({str(i.get("candidate_id")) for i in solution.get("selected_interventions") or []})
            if n_sel > MAX_ITEMS:
                raise MonitorTooLarge(f"Bir izleme planı en fazla {MAX_ITEMS} müdahale içerebilir ({n_sel} seçili).")
            mode = infer_mode_from_run(run_id, run_obj.contract)
            thr = infer_threshold_from_run(run_obj.contract, mode)
            phasing_meta = None
            if phasing_req:
                if not isinstance(phasing_req, dict):
                    raise MonitorError("phasing {rule, n_phases} nesnesi olmalı.")
                rule = phasing_req.get("rule") or "saglamlik"
                if rule not in AUTO_RULES:
                    raise MonitorError(f"phasing.rule şu değerlerden biri olmalı: {', '.join(AUTO_RULES)}.")
                plan_res = engine.plan(run_id=run_id, solution_id=sol_id, rule=rule,
                                       n_phases=phasing_req.get("n_phases"), budget_shares=phasing_req.get("budget_shares"),
                                       mode=mode, threshold_s=thr, include_geojson=False)
                records = []
                for ph in plan_res["phases"]:
                    for c in ph["candidates"]:
                        records.append({**c, "phase": ph["phase"]})
                phasing_meta = {"rule": plan_res["rule"], "rule_label_tr": plan_res["rule_label_tr"],
                                "rule_label_en": plan_res["rule_label_en"], "n_phases": plan_res["n_phases"],
                                "budget_shares": plan_res["budget_shares"], "n_overrun_phases": plan_res["n_overrun_phases"],
                                "cost_unit": plan_res["cost_unit"]}
                n_phases = plan_res["n_phases"]
            else:
                records = engine._candidate_records(run_obj, solution)
                n_phases = 1
            items = build_items(records, start_date=start, phase_months=months, n_phases=n_phases)
            meta = {"name": data.get("name"), "run_id": run_obj.run_id, "run_title": run_obj.contract.get("title"),
                    "solution_id": sol_id, "mode": mode, "access_threshold_s": thr, "phasing": phasing_meta,
                    "start_date": start, "phase_months": months}
            plan = store().create_plan(meta=meta, items=items, actor=actor)
            return {"plan": plan_view(plan), "verify": store().verify(), "provenance": prov("plan create", run_obj.run_id)}
        return guard(run, write=True)

    @app.get("/api/v1/ext/monitor/plans/{plan_id}")
    def monitor_plan(plan_id: str) -> dict[str, Any]:
        pid = path_id(plan_id, "plan_id")

        def run() -> dict[str, Any]:
            plan = store().plan(pid)
            return {"plan": plan_view(plan), "statuses": list(STATUSES), "provenance": prov("plan get", plan["run_id"])}
        return guard(run)

    @app.delete("/api/v1/ext/monitor/plans/{plan_id}")
    def monitor_delete(plan_id: str, request: Request) -> dict[str, Any]:
        pid = path_id(plan_id, "plan_id")
        actor = _actor(request, {})

        def run() -> dict[str, Any]:
            res = store().delete_plan(pid, actor=actor)
            return {**res, "verify": store().verify(), "provenance": prov("plan delete (tombstone)")}
        return guard(run, write=True)

    @app.patch("/api/v1/ext/monitor/plans/{plan_id}/items/{candidate_id}")
    def monitor_patch(plan_id: str, candidate_id: str, request: Request, payload: Any = Body(...)) -> dict[str, Any]:
        pid, cid = path_id(plan_id, "plan_id"), path_id(candidate_id, "candidate_id")
        data = body_dict(request, payload)
        actor = _actor(request, data)
        if_match = data.get("if_match") if isinstance(data.get("if_match"), str) else None

        def run() -> dict[str, Any]:
            item, changed = store().patch_item(pid, cid, data, actor=actor, if_match=if_match)
            return {"item": item, "changed": changed, "provenance": prov("item patch")}
        return guard(run, write=True)

    @app.get("/api/v1/ext/monitor/plans/{plan_id}/history")
    def monitor_history(plan_id: str, candidate_id: str | None = None) -> dict[str, Any]:
        pid = path_id(plan_id, "plan_id")
        cid = path_id(candidate_id, "candidate_id") if candidate_id else None

        def run() -> dict[str, Any]:
            rows = store().history(pid, cid)
            return {"plan_id": pid, "candidate_id": cid, "history": rows, "n": len(rows), "provenance": prov("history")}
        return guard(run)

    @app.get("/api/v1/ext/monitor/plans/{plan_id}/progress")
    def monitor_progress(plan_id: str, today: str | None = None, expected: bool = True) -> dict[str, Any]:
        pid = path_id(plan_id, "plan_id")
        day = parse_today(today)

        def run() -> dict[str, Any]:
            plan = store().plan(pid)
            res = progress(plan, day)
            res["plan_id"] = pid
            res["phasing"] = plan.get("phasing")
            if expected:
                try:
                    res["plan_vs_actual"] = expected_access(get_sites(), plan, max_picks=MAX_ITEMS)
                except (ImportError, OSError, RuntimeError) as exc:
                    res["plan_vs_actual"] = None
                    res["plan_vs_actual_error"] = str(exc)
            res["provenance"] = prov("progress", plan["run_id"], with_od=expected)
            return res
        return guard(run)

    def export_meta(plan: dict[str, Any]) -> list[tuple[str, Any]]:
        block = prov("export", plan["run_id"])
        return [("plan_id", plan["plan_id"]), ("name", plan["name"]), ("run_id", plan["run_id"]),
                ("solution_id", plan["solution_id"]), ("phasing", plan.get("phasing")),
                ("created_at", plan["created_at"]), ("updated_at", plan["updated_at"]),
                ("chain_head_sha256", store().verify().get("head_event_sha256")),
                ("realised_cost_entered", "Kullanıcının girdiği tutar; model maliyet vekiliyle karıştırılmaz."),
                ("model_cost_proxy_relative", "q_j, relative_proxy_only (birimsiz)."),
                ("status", block.get("status")), ("computed_at", block.get("computed_at"))]

    @app.get("/api/v1/ext/monitor/plans/{plan_id}/export.csv")
    def monitor_csv(plan_id: str) -> Any:
        pid = path_id(plan_id, "plan_id")

        def run() -> Any:
            plan = store().plan(pid)
            return Response(content=plan_csv(plan).encode("utf-8"), media_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="izleme_{_safe_filename(plan["solution_id"])}_{pid}.csv"'})
        return guard(run)

    @app.get("/api/v1/ext/monitor/plans/{plan_id}/export.xlsx")
    def monitor_xlsx(plan_id: str) -> Any:
        pid = path_id(plan_id, "plan_id")

        def run() -> Any:
            plan = store().plan(pid)
            body = plan_xlsx(plan, export_meta(plan))
            return Response(content=body, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            headers={"Content-Disposition": f'attachment; filename="izleme_{_safe_filename(plan["solution_id"])}_{pid}.xlsx"'})
        return guard(run)

    @app.get("/api/v1/ext/monitor/plans/{plan_id}/export.geojson")
    def monitor_geojson(plan_id: str) -> Any:
        pid = path_id(plan_id, "plan_id")

        def run() -> Any:
            import geopandas as gpd
            from shapely.geometry import mapping

            plan = store().plan(pid)
            pool = get_sites().pool()
            ids = [c for c in plan["items"] if c in pool.index]
            geoms: dict[str, Any] = {}
            if ids:
                sub = gpd.GeoSeries(pool.loc[ids, "geometry"].values, crs=5253).to_crs(4326).simplify(0.00001, preserve_topology=True)
                for cid, geom in zip(ids, sub):
                    if geom is not None and not geom.is_empty:
                        geoms[cid] = mapping(geom)
            fc = plan_geojson(plan, geoms, provenance=prov("export geojson", plan["run_id"]))
            return Response(content=json.dumps(fc, ensure_ascii=False).encode("utf-8"),
                            media_type="application/geo+json; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="izleme_{_safe_filename(plan["solution_id"])}_{pid}.geojson"'})
        return guard(run)

    @app.get("/api/v1/ext/monitor/verify")
    def monitor_verify() -> dict[str, Any]:
        return {**store().verify(), "provenance": prov("chain verify")}
