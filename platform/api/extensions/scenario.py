"""Bileşik Senaryo / Composite Scenario — several access interventions in one network evaluation.

Routes under ``/api/v1/ext/scenario``. A published portfolio's create candidates,
up to five drawn new parks, up to five closed existing parks and network closures /
hazard presets are combined and evaluated together on the published pedestrian
network; a sequential, order-dependent decomposition shows each block's step.
Nothing is optimised, ranked or recommended. Computation lives in
:mod:`engine.ext_scenario`, which reuses :mod:`engine.ext_whatif` and
:mod:`engine.ext_disrupt` unchanged.
"""
from __future__ import annotations

import threading
from typing import Any

from engine.ext_catalog import scrub_text
from engine.ext_scenario import BLOCK_ORDER, CONNECTOR_RULE, MAX_CLOSED_PARKS, MAX_NEW_PARKS, ScenarioData
from engine.ext_whatif import MODES, THRESHOLDS_DEFAULT, WhatIfInvalid, WhatIfUnavailable

ASSUMPTIONS_TR = [
    "Kullanıcı çizimi, yayımlanmış portföy ve salt okunur hazır katmanlar; optimizasyon, NSGA-II veya otomatik öneri yok.",
    "Ağ: Makale 01 A06 yaya ağı, yönsüz, paralel kenarlarda en ucuz kenar (D04 kuralı). Gündelik kip N0 = uzunluk / 4,5 km/sa; afet kipi N1 = cost_s_N1_degraded.",
    "Önce = seçili kipin mevcut arzının yayımlanmış erişim noktalarından bozulmamış ağda tek çok kaynaklı Dijkstra (bağlantı 4,5 km/sa, 1800 s kesim); yayımlanmış tabanı yeniden üretir (denetim her yanıtta). Sonra = tüm etkin bloklar birlikte, tek değerlendirmede.",
    "a) Portföy: yayımlanmış çözümün oluştur adayları yayımlanmış erişim noktalarıyla kaynak olur. b) Yeni park: çevre 50 m aralıkla örneklenir, en yakın ağ düğümüne bağlanır (Hızlı Etki kuralı). c) Kapatılan parkın erişim noktaları kaynak kümesinden çıkarılır. d) Ağ kapatması/yavaşlatması Ağ Kesintisi aracının kuralıyla uygulanır.",
    "Sıralı katkı, sıraya bağlıdır: bloklar a → b → c → d sırasıyla tek tek eklenir; adımlar toplamı tam verir, fakat bir bloğun adım büyüklüğü sıra değişirse değişebilir.",
    "Erişilemez = 1800 s içinde hiçbir kaynağa ulaşamayan; Δt bu kişiler için bilinmez (Veri yok), sıfırla doldurulmaz. Kapasite, atama ve U/C/R/Q yeniden hesaplanmaz.",
    "Nüfus = ağ düğümüne aktarılmış bina nüfusu (tf_demand_nodes.d_n); ağırlıklı nüfus d_n × w_n. Mesafe, tampon ve alan EPSG:5253'te. Mahalle adları placenames tablosundan.",
    CONNECTOR_RULE["tr"],
    "Portföyün koşu kipi değerlendirme kipinden farklıysa istek 422 ile reddedilir; allow_cross_mode=true ile görülürse sonuçta görünür bir uyarı ve köken notu yer alır.",
]
CROSS_MODE_NOTE_TR = "Köken notu: portföy farklı kipteki bir koşudan (allow_cross_mode=true); sonuç kipler arası karşılaştırmadır."
USER_LIST_NOTE_TR = "Köken notu: portföy kullanıcı listesidir (yayımlanmış bir çözüme bağlı değil); run_id kökene yazılmaz."

PREFERRED = ("20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d", "20261118T185400Z_full_fur_assembled_afet_4d6135eb")


def _run_mode(run_id: str) -> str | None:
    low = run_id.lower()
    return "emergency" if "afet" in low else "daily" if ("gundelik" in low or "daily" in low) else None


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException
    from fastapi.responses import Response

    def disrupt() -> Any:
        dr = getattr(app.state, "ext_disrupt", None)
        if dr is None:
            raise WhatIfUnavailable("Ağ Kesintisi çekirdeği yüklenmedi.")
        return dr

    data = ScenarioData(disrupt)
    app.state.ext_scenario = data
    runs_cache: dict[str, Any] = {}
    runs_lock = threading.Lock()

    def prov(method: str, presets: list[str] | None = None, run_id: str | None = None, result: dict[str, Any] | None = None) -> dict[str, Any]:
        inputs = list(data.inputs(presets))
        notes: list[str] = []
        port = (result or {}).get("portfolio") or None
        if port:
            if port.get("source") == "user_list":
                inputs.append(f"kullanıcı listesi ({port.get('candidates')} aday)")
                notes.append(USER_LIST_NOTE_TR)
                run_id = None  # a user list is not a published run: keep run_id out of the provenance
            elif run_id:
                inputs.append(f"published_run:{run_id}/{port.get('solution_id')}")
        if any(w.get("code") == "cross_mode" for w in (result or {}).get("warnings") or []):
            notes.append(CROSS_MODE_NOTE_TR)
        block = ctx.provenance(method=method, engine="engine.ext_scenario", inputs=inputs, status="exploratory",
                               assumptions=ASSUMPTIONS_TR + notes, run_id=run_id)
        if notes:
            block["notes"] = notes
        return block

    def guard(fn: Any) -> Any:
        # every error text is scrubbed: absolute local paths and forbidden names never reach the client
        try:
            return fn()
        except WhatIfInvalid as exc:
            raise HTTPException(status_code=422, detail=scrub_text(exc)) from exc
        except WhatIfUnavailable as exc:
            raise HTTPException(status_code=503, detail=scrub_text(exc)) from exc
        except HTTPException:
            raise
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=scrub_text(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=scrub_text(exc)) from exc
        except (ImportError, OSError) as exc:
            raise HTTPException(status_code=503, detail=scrub_text(f"Veri okunamadı: {exc}")) from exc

    def resolve_solution(run_id: str, sol: str) -> tuple[list[str], str | None]:
        """(candidate ids, run mode) of a published solution, resolved through ctx.final_runs."""
        try:
            run = ctx.final_runs.get(str(run_id))
            contract = run.contract
        except Exception as exc:  # noqa: BLE001 - unknown run
            raise WhatIfInvalid(f"Yayımlanmış koşu bulunamadı: {run_id}") from exc
        for s in (contract.get("pareto_front") or {}).get("solutions") or []:
            if str(s.get("solution_id")) == str(sol):
                return [str(i.get("candidate_id")) for i in s.get("selected_interventions") or []], _run_mode(str(run.run_id))
        raise WhatIfInvalid(f"Koşuda böyle bir çözüm yok: {sol}")

    def parse(payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise WhatIfInvalid("Gövde bir JSON nesnesi olmalı.")
        mode = str(payload.get("mode", "daily"))
        if mode not in MODES:
            raise WhatIfInvalid("mode daily ya da emergency olmalı.")
        port = payload.get("portfolio")
        if port is not None:
            if not isinstance(port, dict):
                raise WhatIfInvalid("portfolio {run_id, solution_id, candidate_ids} olmalı.")
            run_id, sol, ids = port.get("run_id"), port.get("solution_id"), port.get("candidate_ids")
            if run_id is not None and not isinstance(run_id, str) or sol is not None and not isinstance(sol, str):
                raise WhatIfInvalid("portfolio.run_id ve solution_id metin olmalı.")
            run_id, sol = (run_id or "").strip() or None, (sol or "").strip() or None
            if ids is None:
                if not run_id or not sol:
                    raise WhatIfInvalid("portfolio için candidate_ids ya da run_id + solution_id gerekli.")
                ids, run_mode = resolve_solution(run_id, sol)
                port = {"run_id": run_id, "solution_id": sol, "candidate_ids": ids, "source": "published", "run_mode": run_mode}
            elif run_id or sol:
                # ids that claim a published solution must belong to it
                if not run_id or not sol:
                    raise WhatIfInvalid("candidate_ids bir çözüme bağlanacaksa run_id ve solution_id birlikte gerekli / "
                                        "candidate_ids tied to a solution need both run_id and solution_id.")
                if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                    raise WhatIfInvalid("portfolio.candidate_ids bir metin listesi olmalı.")
                published, run_mode = resolve_solution(run_id, sol)
                known = {i.strip().upper() for i in published}
                extra = sorted({i.strip().upper() for i in ids if i.strip()} - known)
                if extra:
                    raise WhatIfInvalid(f"{len(extra)} aday {run_id[:16]}…/{sol} çözümünde yok ({', '.join(extra[:5])}{'…' if len(extra) > 5 else ''}) / "
                                        f"{len(extra)} candidate(s) are not in that solution.")
                port = {"run_id": run_id, "solution_id": sol, "candidate_ids": ids, "source": "published", "run_mode": run_mode}
            else:
                port = {"run_id": None, "solution_id": None, "candidate_ids": ids, "source": "user_list", "run_mode": None}
        allow = payload.get("allow_cross_mode", False)
        if not isinstance(allow, bool):
            raise WhatIfInvalid("allow_cross_mode true ya da false olmalı.")
        return {"mode": mode, "thresholds": payload.get("thresholds"), "portfolio": port, "new_parks": payload.get("new_parks"),
                "closed_parks": payload.get("closed_parks"), "network": payload.get("network"), "allow_cross_mode": allow}

    def method(result: dict[str, Any]) -> str:
        active = result.get("blocks_active") or []
        return ("Bileşik senaryo: " + (" + ".join(active) if active else "blok yok (bozulmamış taban)")
                + " · tek ağ değerlendirmesi, sıralı katkı (sıraya bağlı)")

    @app.get("/api/v1/ext/scenario/status")
    def scenario_status(warm: bool = False) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            if warm:
                data.warm()
            return {**data.status(), "modes": list(MODES), "thresholds_default_s": list(THRESHOLDS_DEFAULT), "block_order": list(BLOCK_ORDER),
                    "max_new_parks": MAX_NEW_PARKS, "max_closed_parks": MAX_CLOSED_PARKS, "presets": disrupt().presets(),
                    "provenance": prov("Bileşik senaryo aracının veri durumu")}
        return guard(build)

    @app.get("/api/v1/ext/scenario/runs")
    def scenario_runs() -> dict[str, Any]:
        """Assembled, not superseded runs with their solutions (portfolio picker)."""
        def build() -> dict[str, Any]:
            rows = ctx.final_runs.summaries()
            key = "|".join(sorted(f"{r.get('run_id')}:{r.get('contract_sha256')}" for r in rows))
            with runs_lock:
                if runs_cache.get("key") == key:
                    return runs_cache["value"]
            out = []
            for row in rows:
                rid = row.get("run_id")
                if row.get("load_error") or not rid or "assembled" not in rid or row.get("superseded"):
                    continue
                try:
                    sols = ctx.final_runs.get(rid).contract["pareto_front"]["solutions"]
                except Exception:  # noqa: BLE001 - unreadable run is skipped
                    continue
                out.append({"run_id": rid, "title": row.get("title"), "mode": _run_mode(rid), "preferred": rid in PREFERRED,
                            # compact [solution_id, n_create] pairs: thousands of solutions per run
                            "solutions": [[str(s.get("solution_id")),
                                           sum(1 for i in s.get("selected_interventions") or [] if i.get("kind") == "create")]
                                          for s in sols]})
            out.sort(key=lambda r: (not r["preferred"], r["run_id"]))
            value = {"runs": out, "provenance": prov("Portföy seçimi için yayımlanmış birleşik koşular")}
            with runs_lock:
                runs_cache.update({"key": key, "value": value})
            return value
        return guard(build)

    @app.post("/api/v1/ext/scenario/evaluate")
    def scenario_evaluate(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        def build() -> dict[str, Any]:
            spec = parse(payload)
            result = data.evaluate(**spec)
            presets = (result.get("network_block") or {}).get("presets") or []
            result["provenance"] = prov(method(result), presets, (spec["portfolio"] or {}).get("run_id"), result)
            return result
        return guard(build)

    @app.post("/api/v1/ext/scenario/report.pdf", response_model=None)
    def scenario_report(payload: dict[str, Any] = Body(...), lang: str = "tr") -> Response:
        def build() -> Response:
            from engine.ext_scenario import build_report

            spec = parse(payload)
            result = data.evaluate(**spec)
            presets = (result.get("network_block") or {}).get("presets") or []
            pdf = build_report(result, data.inputs(presets), lang=str(payload.get("lang") or lang), mahalle=data.wi().study()["mahalle"])
            return Response(pdf, media_type="application/pdf",
                            headers={"Content-Disposition": 'attachment; filename="paretiz_bilesik_senaryo.pdf"', "Cache-Control": "no-store",
                                     "X-Paretiz-Status": "exploratory"})
        return guard(build)
