"""Karar Odası (Decision Room) — post-hoc navigation over published Pareto fronts.

Routes under ``/api/v1/ext/decide``. The tool only selects among the
nondominated solutions of a published ``paretiz_core`` run; it never generates,
re-optimises or re-evaluates a solution, and no result is labelled best or
optimal. Computation lives in :mod:`engine.ext_decide`.

The local decision log lives in ``platform/.local/decisions.json`` (git-ignored);
set ``PARETIZ_DECISION_LOG`` to another ``.json`` path (tests use a temp dir).
"""
from __future__ import annotations

import math
import threading
from pathlib import Path
from typing import Any

from engine.ext_decide import (
    MAX_AUTHOR, MAX_NOTE, MAX_PROFILES, MC_ALPHAS, MC_DRAWS, MC_LIST, MC_SEED, MC_TOPK, RHO,
    MAX_SESSIONS, SESSIONS_CSV_COLUMNS, rows_csv, session_name_problem, SEED_MAX, SESSION_EXPORT_SCHEMA, DecideError, SessionStore, default_session_path, session_store_for, validate_session,
    validate_session_name, DecisionLog, FrontCache, decision_log_for, LogIntegrityError, SolutionNotFound, bounds_filter, default_log_path,
    baseline_record, exact_reference_view, front_from_contract, group, resolve_repo_path, log_csv, navigate, parse_bounds, parse_candidate_ids, parse_levels, similar, tradeoffs,
    weight_robustness,
)

METHOD = "post-hoc navigation"
ASSUMPTIONS_TR = [
    "Yalnız yayımlanmış koşunun baskın olmayan çözümleri arasında seçim yapılır; yeni çözüm üretilmez, optimizasyon yeniden çalıştırılmaz.",
    "Normalleştirme cephenin kendisinden: her amaç için ideal = cephedeki en iyi, nadir = cephedeki en kötü değer; 0 ideal uçtur.",
    "Amaç yönleri (en küçükle/en büyükle) koşu sözleşmesinden okunur.",
    "Seçim kullanıcınındır; hiçbir çözüm en iyi, optimal ya da önerilen olarak etiketlenmez.",
]
PREFERRED = ("20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d", "20261118T185400Z_full_fur_assembled_afet_4d6135eb")


def _mode(run_id: str) -> str | None:
    low = run_id.lower()
    if "afet" in low:
        return "afet"
    if "gundelik" in low or "daily" in low:
        return "gundelik"
    return None


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException
    from fastapi.responses import Response

    from engine.final_runs import ContractInvalid, FinalRunNotFound, readiness

    cache = FrontCache()
    app.state.ext_decide_cache = cache

    def log_store() -> DecisionLog:
        override = getattr(app.state, "ext_decide_log_path", None)
        return decision_log_for(override or default_log_path(ctx.platform_root))

    def load(run_id: Any):
        if not isinstance(run_id, str) or not run_id:
            raise HTTPException(status_code=422, detail="run_id gerekli.")
        try:
            run = ctx.final_runs.get(run_id)
        except FinalRunNotFound as exc:
            raise HTTPException(status_code=404, detail="Yayımlanmış böyle bir nihai koşu yok.") from exc
        except ContractInvalid as exc:
            raise HTTPException(status_code=502, detail=f"Koşu sözleşmesi geçersiz: {exc}") from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=503, detail=f"Koşu okunamadı: {exc}") from exc
        digest = str(run.entry.get("contract_sha256") or "")
        try:
            front = cache.get(run_id, digest, lambda: front_from_contract(run.contract, run_id))
        except DecideError as exc:
            raise HTTPException(status_code=422, detail=f"Cephe kullanılamıyor: {exc}") from exc
        return run, front

    def prov(run: Any, front: Any, operation: str, extra: list[str] | None = None) -> dict[str, Any]:
        gating = readiness(run.contract, contract_verified=run.contract_verified)
        block = ctx.provenance(
            method=METHOD, engine="engine.ext_decide",
            inputs=[f"published/final_runs/{run.entry.get('contract_path', run.run_id)}",
                    f"contract_sha256={run.entry.get('contract_sha256')}"],
            status="final_run", run_id=run.run_id,
            code_revision=(run.contract.get("provenance") or {}).get("code_revision"),
            assumptions=ASSUMPTIONS_TR + (extra or []),
            pending_data=[] if gating["research_result_ready"] else list(gating["reasons"]),
        )
        block.update({
            "operation": operation,
            "run_status": run.contract.get("status"),
            "research_result_ready": gating["research_result_ready"],
            "status_label_source": gating["label"],
            "selection_only": True,
            "n_solutions": front.n,
            "n_excluded_missing": len(front.excluded),
        })
        return block

    def guard(fn: Any) -> Any:
        try:
            return fn()
        except SolutionNotFound as exc:
            raise HTTPException(status_code=404, detail=f"Bu cephede böyle bir çözüm yok: {exc}") from exc
        except DecideError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    def body_dict(payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="JSON nesnesi bekleniyor.")
        return payload

    def int_arg(value: Any, name: str, default: int) -> int:
        if value is None:
            return default
        if isinstance(value, bool) or not isinstance(value, int):
            raise HTTPException(status_code=422, detail=f"{name} tam sayı olmalı.")
        return value

    # ------------------------------------------------------------------ meta
    @app.get("/api/v1/ext/decide/status")
    def decide_status() -> dict[str, Any]:
        log = log_store()
        check = log.verify()
        return {
            "tool": "decide", "method": METHOD, "cached_runs": cache.cached_runs(),
            "preferred_runs": list(PREFERRED), "max_profiles": MAX_PROFILES,
            "mc": {"draws": MC_DRAWS, "seed": MC_SEED, "alphas": list(MC_ALPHAS), "k": MC_TOPK, "listed": MC_LIST},
            "asf_rho": RHO, "log": {"file": log.path.name, "n_records": check.get("n_records"), "verified": check.get("verified")},
            "provenance": ctx.provenance(method=METHOD, engine="engine.ext_decide", inputs=["published/final_runs/manifest.json"],
                                         status="exploratory", assumptions=ASSUMPTIONS_TR),
        }

    @app.get("/api/v1/ext/decide/runs")
    def decide_runs() -> dict[str, Any]:
        try:
            rows = ctx.final_runs.summaries()
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=503, detail=f"Yayımlanmış koşular okunamadı: {exc}") from exc
        runs = []
        for row in rows:
            if row.get("load_error"):
                continue
            rid = row["run_id"]
            runs.append({
                "run_id": rid, "title": row.get("title"), "status": row.get("status"),
                "solution_count": row.get("solution_count"), "objectives": row.get("objectives"),
                "published_at": row.get("published_at"), "superseded": bool(row.get("superseded")),
                "assembled": "assembled" in rid, "mode": _mode(rid), "preferred": rid in PREFERRED,
                "research_result_ready": (row.get("readiness") or {}).get("research_result_ready"),
                "readiness_label_key": (row.get("readiness") or {}).get("label_key"),
            })
        runs.sort(key=lambda r: (0 if r["preferred"] else 1 if r["assembled"] and not r["superseded"] else 2 if not r["superseded"] else 3,
                                 PREFERRED.index(r["run_id"]) if r["preferred"] else 0, r["run_id"]))
        return {"runs": runs, "default_run_id": next((r["run_id"] for r in runs if r["preferred"]), runs[0]["run_id"] if runs else None),
                "provenance": ctx.provenance(method=METHOD, engine="engine.ext_decide", inputs=["published/final_runs/manifest.json"],
                                             status="exploratory", assumptions=["Koşu listesi; hesaplama yok."])}

    @app.get("/api/v1/ext/decide/front-summary")
    def decide_front_summary(run_id: str, points: bool = False) -> dict[str, Any]:
        run, front = load(run_id)
        out: dict[str, Any] = {
            "run_id": run_id, "title": run.contract.get("title"), "mode": _mode(run_id),
            "objectives": front.objectives_meta(), "n_solutions": front.n, "excluded_missing_ids": front.excluded,
            "labels": run.contract.get("labels") or {},
        }
        if points:
            out["points"] = {
                "ids": front.ids, "keys": front.keys,
                "values": [[float(v) for v in row] for row in front.values],
                "n_create": front.n_create.tolist(), "n_upgrade": front.n_upgrade.tolist(),
            }
        out["provenance"] = prov(run, front, "front summary")
        return out

    # ------------------------------------------------------------------ navigation
    @app.post("/api/v1/ext/decide/navigate")
    def decide_navigate(payload: Any = Body(...)) -> dict[str, Any]:
        payload = body_dict(payload)
        run, front = load(payload.get("run_id"))
        k = int_arg(payload.get("k"), "k", 5)

        def build() -> dict[str, Any]:
            asp = parse_levels(front, payload.get("aspirations"))
            result = navigate(front, asp, k=k)
            result["provenance"] = prov(run, front, "reference-point (augmented ASF)", [
                f"Artırılmış başarı ölçekleme işlevi (Wierzbicki), birim ağırlık, rho = {RHO:g}; belirtilmeyen amaç için istek düzeyi nadir kabul edilir.",
                "Sonuç istek düzeyine en yakın çözümdür; en iyi çözüm değildir.",
            ])
            return result
        return guard(build)

    @app.post("/api/v1/ext/decide/bounds")
    def decide_bounds(payload: Any = Body(...)) -> dict[str, Any]:
        payload = body_dict(payload)
        run, front = load(payload.get("run_id"))

        def build() -> dict[str, Any]:
            result = bounds_filter(front, parse_bounds(front, payload.get("bounds"), allow_empty=True))
            result["provenance"] = prov(run, front, "bounds filter", ["Sınırlar amaçların gerçek birimlerindedir; uçlar dahildir."])
            return result
        return guard(build)

    @app.get("/api/v1/ext/decide/tradeoffs")
    def decide_tradeoffs(run_id: str, solution_id: str, k: int = 8) -> dict[str, Any]:
        run, front = load(run_id)

        def build() -> dict[str, Any]:
            result = tradeoffs(front, solution_id, k=k)
            result["provenance"] = prov(run, front, "k-NN trade-offs", [
                "Komşuluk normalleştirilmiş cephede Öklid uzaklığıyla; oranlar gerçek birimlerde (Δa/Δb).",
                "Ödünleşim oranı iki somut çözüm arasındaki farktır; türev ya da marjinal fiyat değildir.",
            ])
            return result
        return guard(build)

    @app.post("/api/v1/ext/decide/group")
    def decide_group(payload: Any = Body(...)) -> dict[str, Any]:
        payload = body_dict(payload)
        run, front = load(payload.get("run_id"))

        def build() -> dict[str, Any]:
            result = group(front, payload.get("profiles"))
            result["provenance"] = prov(run, front, "stakeholder acceptance sets", [
                "Bir profil bir çözümü, çözüm o profilin tüm sınırları içinde ve tüm istek düzeylerini karşılıyorsa kabul eder.",
                "Uzlaşı kümesi = tüm profillerin kabul ettiği çözümler; boşsa en çok profilin kabul ettikleri listelenir.",
            ])
            return result
        return guard(build)

    @app.post("/api/v1/ext/decide/weight-robustness")
    def decide_weights(payload: Any = Body(...)) -> dict[str, Any]:
        payload = body_dict(payload)
        run, front = load(payload.get("run_id"))
        alpha = payload.get("alpha", 1)
        if isinstance(alpha, bool) or not isinstance(alpha, (int, float)):
            raise HTTPException(status_code=422, detail="alpha 1, 5 ya da 20 olmalı.")
        seed = int_arg(payload.get("seed"), "seed", MC_SEED)
        if not 0 <= seed < SEED_MAX:
            raise HTTPException(status_code=422, detail="seed 0 ile 2**63 arasında olmalı (0 <= seed < 2**63).")

        def build() -> dict[str, Any]:
            wb = parse_bounds(front, payload.get("weight_bounds"), allow_empty=True)
            result = weight_robustness(front, float(alpha), wb, n=MC_DRAWS, seed=seed)
            result["provenance"] = prov(run, front, "Monte Carlo weight robustness (Dirichlet)", [
                "Ağırlık belirsizliği altında post-hoc sıralama sıklığı; Pareto kümesinin yerine geçmez.",
                f"Dirichlet(alpha·1) ağırlıkları, N = {MC_DRAWS}, sabit tohum; puan = normalleştirilmiş amaçların ağırlıklı toplamı (küçük = ideale yakın).",
                "Doğrusal ağırlıklı toplam yalnız cephenin dışbükey zarfındaki çözümleri ilk sıraya taşıyabilir; içbükey bölgedeki çözümler sıfır sıklık alabilir.",
            ])
            return result
        return guard(build)

    # ------------------------------------------------------------------ similar front portfolios
    pool_state: dict[str, Any] = {"q": None, "known": None, "error": None, "loaded": False}
    pool_lock = threading.Lock()
    pool_rel = "03_data_repository/02_interim/thesis_final/tf_candidates.parquet"

    def candidate_pool() -> tuple[dict[str, float] | None, set[str] | None, str | None]:
        """q_j cost proxy and the id set of the create+upgrade pool (read once; None when unavailable)."""
        with pool_lock:
            if not pool_state["loaded"]:
                try:
                    import pyarrow.parquet as pq

                    table = pq.read_table(Path(ctx.thesis_root) / pool_rel, columns=["candidate_id", "q_j"]).to_pydict()
                    q = {}
                    for cid, val in zip(table["candidate_id"], table["q_j"]):
                        if val is not None and math.isfinite(float(val)):
                            q[str(cid)] = float(val)
                    pool_state.update(q=q, known={str(c) for c in table["candidate_id"]}, error=None)
                except Exception as exc:  # noqa: BLE001 - pool is optional context; similarity still works
                    pool_state.update(q=None, known=None, error=str(exc))
                pool_state["loaded"] = True
            return pool_state["q"], pool_state["known"], pool_state["error"]

    @app.post("/api/v1/ext/decide/similar")
    def decide_similar(payload: Any = Body(...)) -> dict[str, Any]:
        payload = body_dict(payload)
        k = int_arg(payload.get("k"), "k", 10)
        try:
            ids = parse_candidate_ids(payload.get("candidate_ids"))
        except DecideError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        run_id = payload.get("run_id")
        if run_id is not None and (not isinstance(run_id, str) or not run_id):
            raise HTTPException(status_code=422, detail="run_id metin olmalı.")
        if run_id:
            run_ids = [run_id]
        else:
            available = {r.get("run_id") for r in ctx.final_runs.summaries() if not r.get("load_error")}
            run_ids = [r for r in PREFERRED if r in available]
            if not run_ids:
                raise HTTPException(status_code=404, detail="Birleştirilmiş yayımlanmış koşu yok.")
        q, known, pool_error = candidate_pool()
        extra = [
            "Benzerlik = Jaccard (ortak aday / birleşim); eşitlikte q_j ağırlıklı örtüşme (Σq ortak / Σq birleşim). Sıralama yalnız benzerliktir, değerlendirme değildir.",
            "Cephe kapsamı: eskiz adaylarından cephedeki en az bir çözümde yer alanların payı; seçim sıklığı = adayı içeren çözüm payı.",
            "Yüzdelik: cephedeki çözümlerin bu değere eşit ya da altında kalan payı (amaç yönünden bağımsız).",
        ]
        if pool_error:
            extra.append(f"Aday havuzu okunamadı ({pool_error}); bilinmeyen kimlik yalnız cephede hiç görünmeyen kimliktir, ağırlıklı örtüşme Veri yok.")
        out_runs = []
        unknown_all: set[str] | None = None
        for rid in run_ids:
            run, front = load(rid)
            try:
                res = similar(front, ids, q=q, known=known, k=k)
            except DecideError as exc:
                if run_id:
                    raise HTTPException(status_code=422, detail=str(exc)) from exc
                res = {"run_id": rid, "error": str(exc), "unknown_ids": list(ids), "matches": []}
            res.update({"mode": _mode(rid), "title": run.contract.get("title"), "provenance": prov(run, front, "similar front portfolios", extra)})
            unknown_all = set(res["unknown_ids"]) if unknown_all is None else unknown_all & set(res["unknown_ids"])
            out_runs.append(res)
        if all(r.get("error") for r in out_runs):
            raise HTTPException(status_code=422, detail=out_runs[0]["error"])
        return {
            "candidate_ids": ids,
            "unknown_ids": [c for c in ids if c in (unknown_all or set())],
            "pool_available": pool_error is None,
            "runs": out_runs,
            "provenance": ctx.provenance(method=METHOD, engine="engine.ext_decide", inputs=[pool_rel, "published/final_runs/manifest.json"],
                                         status="exploratory", assumptions=ASSUMPTIONS_TR + extra),
        }

    # ------------------------------------------------------------------ baselines + exact reference
    raw_cache: dict[tuple[str, str], dict[str, Any]] = {}
    file_cache: dict[str, tuple[float, Any]] = {}
    geo_state: dict[str, Any] = {"frame": None, "error": None}
    raw_lock = threading.Lock()

    def raw_fields(run: Any) -> dict[str, Any]:
        """Small read-only subset of the native contract (baselines, full-scale baselines, exact reference)."""
        key = (run.run_id, str(run.entry.get("contract_sha256")))
        with raw_lock:
            hit = raw_cache.get(key)
        if hit is not None:
            return hit
        import json

        path = Path(ctx.final_runs.published_dir) / run.entry["contract_path"]
        raw = json.loads(path.read_text(encoding="utf-8"))
        exact = raw.get("exact_reference") if isinstance(raw.get("exact_reference"), dict) else {}
        eps = exact.get("epsilon_constraint_UQ") if isinstance(exact.get("epsilon_constraint_UQ"), dict) else {}
        out = {
            "baselines": [b for b in raw.get("baselines") or [] if isinstance(b, dict)],
            "full_scale_baselines": raw.get("full_scale_baselines") if isinstance(raw.get("full_scale_baselines"), dict) else None,
            "quality_vs_exact": raw.get("quality_vs_exact") if isinstance(raw.get("quality_vs_exact"), dict) else None,
            "exact_reference": {k: exact.get(k) for k in ("all_proven_optimal", "source", "method_4obj", "validation_summary", "n_candidates")}
            | ({"epsilon_constraint_UQ": {"all_proven_optimal": eps.get("all_proven_optimal")}} if eps else {}),
        }
        for b in out["baselines"]:
            b.pop("y", None)
        with raw_lock:
            if len(raw_cache) > 16:
                raw_cache.clear()
            raw_cache[key] = out
        return out

    def full_scale_file(info: dict[str, Any] | None) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        if not info:
            return [], None
        path, shown = resolve_repo_path(info.get("file"), Path(ctx.thesis_root))
        meta = {"file": shown, "found": path is not None, "finished_utc": info.get("finished_utc"),
                "statuses": info.get("statuses") or []}
        if path is None:
            return [], meta
        import json

        mtime = path.stat().st_mtime
        with raw_lock:
            hit = file_cache.get(str(path))
        if hit and hit[0] == mtime:
            data = hit[1]
        else:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                for b in data:
                    if isinstance(b, dict):
                        b.pop("y", None)
            with raw_lock:
                file_cache[str(path)] = (mtime, data)
        return [b for b in data if isinstance(b, dict)] if isinstance(data, list) else [], meta

    def baselines_for(run: Any, front: Any) -> tuple[list[dict[str, Any]], dict[str, Any] | None, dict[str, Any]]:
        fields = raw_fields(run)
        rows = [baseline_record(front, b, "contract", i) for i, b in enumerate(fields["baselines"])]
        full, meta = full_scale_file(fields["full_scale_baselines"])
        rows += [baseline_record(front, b, "full_scale", i) for i, b in enumerate(full)]
        return rows, meta, fields

    @app.get("/api/v1/ext/decide/baselines")
    def decide_baselines(run_id: str) -> dict[str, Any]:
        run, front = load(run_id)
        try:
            rows, meta, fields = baselines_for(run, front)
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=503, detail=f"Taban model kaydı okunamadı: {exc}") from exc
        exact = exact_reference_view(fields["quality_vs_exact"], fields["exact_reference"])
        extra = [
            "Taban modeller (MCLP, p-medyan, p-merkez; _B = bütçe kısıtlı) yayımlanmış dosyadan okunur; yeniden çözülmez.",
            "Durum dosyada yazdığı gibidir; 'kanıtlanmış optimum' yalnız dosya optimal dediğinde kullanılır.",
            "Amaç değerleri dosyadaki ortak değerlendirici çıktısıdır (policy_objectives); cephe ile aynı amaç uzayında karşılaştırılır.",
            "Kesin referans ölçüleri azaltılmış örneklerde (Ek B5) hesaplanmıştır; tam ölçekli cephe için değil.",
        ]
        if meta and not meta["found"]:
            extra.append(f"Tam ölçekli taban dosyası bu depoda bulunamadı: {meta['file']}")
        return {"run_id": run_id, "baselines": rows, "full_scale": meta, "exact": exact,
                "objectives": [{"id": k, "unit": u} for k, u in zip(front.keys, front.units)],
                "provenance": prov(run, front, "published baselines + exact reference (read-only)", extra)}

    @app.get("/api/v1/ext/decide/baselines/sites")
    def decide_baseline_sites(run_id: str, baseline_id: str) -> dict[str, Any]:
        run, front = load(run_id)
        rows, _, _ = baselines_for(run, front)
        row = next((r for r in rows if r["id"] == baseline_id), None)
        if row is None:
            raise HTTPException(status_code=404, detail="Bu koşuda böyle bir taban model yok.")
        with raw_lock:
            frame = geo_state["frame"]
        if frame is None:
            try:
                import geopandas as gpd

                frame = gpd.read_parquet(Path(ctx.thesis_root) / pool_rel, columns=["candidate_id", "candidate_type", "geometry"])
                frame = frame.to_crs(epsg=4326).set_index("candidate_id", drop=False)
            except Exception as exc:  # noqa: BLE001
                raise HTTPException(status_code=503, detail=f"Aday geometrisi okunamadı: {exc}") from exc
            with raw_lock:
                geo_state["frame"] = frame
        from shapely.geometry import mapping

        features, missing = [], []
        for cid in row["candidate_ids"]:
            if cid not in frame.index:
                missing.append(cid)
                continue
            rec = frame.loc[cid]
            geom = rec.geometry.simplify(0.00001, preserve_topology=True)
            kind = "upgrade" if cid.upper().startswith("UPG") else "create" if cid.upper().startswith(("CRE", "CRN")) else None
            features.append({"type": "Feature", "geometry": mapping(geom), "properties": {"candidate_id": cid, "kind": kind}})
        return {"type": "FeatureCollection", "features": features, "candidate_ids": row["candidate_ids"], "missing_ids": missing,
                "baseline_id": baseline_id, "model": row["model"],
                "provenance": prov(run, front, "baseline portfolio geometry", ["Geometri: tf_candidates (EPSG:5253 → EPSG:4326 sunum)."])}

    # ------------------------------------------------------------------ decision sessions
    def session_store() -> SessionStore:
        override = getattr(app.state, "ext_decide_sessions_path", None)
        return session_store_for(override or default_session_path(ctx.platform_root))

    def session_prov(extra: list[str] | None = None) -> dict[str, Any]:
        return ctx.provenance(method=METHOD, engine="engine.ext_decide", inputs=[".local/decide_sessions.json"], status="exploratory",
                              assumptions=["Karar oturumu: Karar Odası ayarlarının (koşu, istek düzeyleri, sınırlar, paydaşlar, ağırlıklar, seçili çözüm, benzer portföy kimlikleri) yerel kaydı.",
                                           "Kayıtlar eklemeli SHA-256 zincirindedir; silme bir silme kaydı ekler, geçmiş kayıt değişmez.",
                                           "Oturum bir sonuç değil, gezinme durumudur; tez sonucu değildir."] + (extra or []))

    def live_sessions() -> dict[str, dict[str, Any]]:
        try:
            return session_store().current()
        except LogIntegrityError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    def split_live() -> tuple[dict[str, dict[str, Any]], list[str]]:
        """Valid sessions, and names saved before the name rules existed (hidden; tombstoned on the next write)."""
        live = live_sessions()
        valid = {n: r for n, r in live.items() if session_name_problem(n) is None}
        return valid, [n for n in live if n not in valid]

    def tombstone_invalid() -> int:
        _, invalid = split_live()
        store = session_store()
        for name in invalid:
            store.append({"op": "delete", "name": name, "session": None})
        return len(invalid)

    def summary_row(rec: dict[str, Any]) -> dict[str, Any]:
        sess = rec.get("session") or {}
        return {"name": rec.get("name"), "updated_at": rec.get("created_at"), "run_id": sess.get("run_id")}

    def write_guard(fn: Any) -> Any:
        try:
            return fn()
        except LogIntegrityError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except OSError as exc:
            raise HTTPException(status_code=503, detail=f"Karar oturumu yazılamadı: {exc}") from exc

    @app.get("/api/v1/ext/decide/sessions")
    def decide_sessions(offset: int = 0, limit: int = 50) -> dict[str, Any]:
        if offset < 0 or not 1 <= limit <= MAX_SESSIONS:
            raise HTTPException(status_code=422, detail=f"offset >= 0 ve 1 <= limit <= {MAX_SESSIONS} olmalı.")
        valid, invalid = split_live()
        recs = sorted(valid.values(), key=lambda r: r.get("seq") or 0, reverse=True)
        extra = [f"{len(invalid)} eski oturum adı artık geçerli değil; listede gösterilmiyor ve bir sonraki kayıtta silme kaydıyla kapatılacak."] if invalid else []
        return {"sessions": [summary_row(r) for r in recs[offset:offset + limit]], "n_sessions": len(recs), "offset": offset, "limit": limit,
                "max_sessions": MAX_SESSIONS, "n_hidden_invalid": len(invalid), "verify": session_store().verify(), "provenance": session_prov(extra)}

    @app.get("/api/v1/ext/decide/sessions/verify")
    def decide_sessions_verify() -> dict[str, Any]:
        return {**session_store().verify(), "provenance": session_prov()}

    @app.get("/api/v1/ext/decide/sessions.csv")
    def decide_sessions_csv() -> Any:
        valid, _ = split_live()
        rows = []
        for rec in sorted(valid.values(), key=lambda r: r.get("seq") or 0, reverse=True):
            sess = rec.get("session") or {}
            rows.append({"name": rec.get("name"), "updated_at": rec.get("created_at"), "run_id": sess.get("run_id"), "cur": sess.get("cur"),
                         "profile_names": "; ".join(str(pr.get("name")) for pr in sess.get("profiles") or [])})
        return Response(content=rows_csv(SESSIONS_CSV_COLUMNS, rows).encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="paretiz_karar_oturumlari.csv"'})

    @app.post("/api/v1/ext/decide/sessions/validate")
    def decide_session_validate(payload: Any = Body(...)) -> dict[str, Any]:
        payload = body_dict(payload)
        raw = payload.get("session", payload)
        if isinstance(raw, dict) and raw.get("schema") == SESSION_EXPORT_SCHEMA:
            raw = raw.get("session")
        try:
            session = validate_session(raw)
        except DecideError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"session": session, "provenance": session_prov()}

    def get_session(name: str) -> dict[str, Any]:
        valid, _ = split_live()
        rec = valid.get(name)
        if rec is None:
            raise HTTPException(status_code=404, detail="Böyle bir karar oturumu yok.")
        return {"schema": SESSION_EXPORT_SCHEMA, "name": name, "saved_at": rec.get("created_at"), "session": rec.get("session"),
                "record_sha256": rec.get("record_sha256"), "provenance": session_prov()}

    def delete_session(name: str) -> dict[str, Any]:
        # exact match on any live name, so names saved before the rules existed can still be removed
        if name not in live_sessions():
            raise HTTPException(status_code=404, detail="Böyle bir karar oturumu yok.")
        rec = write_guard(lambda: session_store().append({"op": "delete", "name": name, "session": None}))
        return {"deleted": name, "seq": rec["seq"], "verify": session_store().verify(), "provenance": session_prov()}

    # query-parameter forms (any name); declared before the path forms so "by-name" is never read as a name
    @app.get("/api/v1/ext/decide/sessions/by-name")
    def decide_session_get_q(name: str) -> dict[str, Any]:
        return get_session(name)

    @app.delete("/api/v1/ext/decide/sessions/by-name")
    def decide_session_delete_q(name: str) -> dict[str, Any]:
        return delete_session(name)

    @app.get("/api/v1/ext/decide/sessions/{name}")
    def decide_session_get(name: str) -> dict[str, Any]:
        return get_session(name)

    @app.delete("/api/v1/ext/decide/sessions/{name}")
    def decide_session_delete(name: str) -> dict[str, Any]:
        return delete_session(name)

    @app.post("/api/v1/ext/decide/sessions")
    def decide_session_save(payload: Any = Body(...)) -> dict[str, Any]:
        payload = body_dict(payload)
        try:
            name = validate_session_name(payload.get("name"))
            raw = payload.get("session")
            if isinstance(raw, dict) and raw.get("schema") == SESSION_EXPORT_SCHEMA:
                raw = raw.get("session")
            session = validate_session(raw)
        except DecideError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        cleaned = write_guard(tombstone_invalid)
        valid, _ = split_live()
        if name not in valid and len(valid) >= MAX_SESSIONS:
            raise HTTPException(status_code=409, detail=f"Kayıtlı oturum sınırına ulaşıldı ({MAX_SESSIONS}); eski oturumları silin.")
        rec = write_guard(lambda: session_store().append({"op": "save", "name": name, "session": session}))
        return {"saved": summary_row(rec), "n_sessions": len(valid) + (0 if name in valid else 1), "cleaned_invalid": cleaned,
                "verify": session_store().verify(), "provenance": session_prov()}

    # ------------------------------------------------------------------ decision log
    def log_prov(extra: list[str] | None = None) -> dict[str, Any]:
        return ctx.provenance(method=METHOD, engine="engine.ext_decide", inputs=[".local/decisions.json"], status="exploratory",
                              assumptions=["Yerel karar günlüğü; her kayıt bir öncekinin SHA-256 özetine bağlanır (eklemeli zincir).",
                                           "Notlar kullanıcı görüşüdür; tez sonucu değildir."] + (extra or []))

    def records_or_503(run_id: str | None = None) -> list[dict[str, Any]]:
        try:
            records = log_store().records()
        except LogIntegrityError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if run_id:
            records = [r for r in records if r.get("run_id") == run_id]
        return records

    @app.get("/api/v1/ext/decide/log")
    def decide_log(run_id: str | None = None) -> dict[str, Any]:
        records = records_or_503(run_id)
        return {"records": list(reversed(records)), "n_records": len(records), "verify": log_store().verify(), "provenance": log_prov()}

    @app.post("/api/v1/ext/decide/log")
    def decide_log_add(payload: Any = Body(...)) -> dict[str, Any]:
        payload = body_dict(payload)
        run, front = load(payload.get("run_id"))
        sid = payload.get("solution_id")
        if not isinstance(sid, str) or not sid:
            raise HTTPException(status_code=422, detail="solution_id gerekli.")
        note = payload.get("note", "")
        author = payload.get("author", "")
        if not isinstance(note, str) or not note.strip() or len(note) > MAX_NOTE:
            raise HTTPException(status_code=422, detail=f"note boş olmayan, en çok {MAX_NOTE} karakterlik metin olmalı.")
        if not isinstance(author, str) or len(author) > MAX_AUTHOR:
            raise HTTPException(status_code=422, detail=f"author en çok {MAX_AUTHOR} karakter olmalı.")
        context = payload.get("context")
        if context is not None and (not isinstance(context, str) or len(context) > 40):
            raise HTTPException(status_code=422, detail="context kısa bir metin olmalı.")

        def build() -> dict[str, Any]:
            front.position(sid)
            asp = parse_levels(front, payload.get("aspirations"), allow_empty=True)
            bnd = parse_bounds(front, payload.get("bounds"), allow_empty=True)
            entry = {
                "run_id": run.run_id, "solution_id": sid,
                "aspirations": {front.keys[j]: a for j, a in asp.items()},
                "bounds": {front.keys[j]: {"min": lo, "max": hi} for j, (lo, hi) in bnd.items()},
                "note": note.strip(), "author": author.strip() or None, "context": context,
            }
            try:
                rec = log_store().append(entry)
            except LogIntegrityError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except OSError as exc:
                raise HTTPException(status_code=503, detail=f"Karar günlüğü yazılamadı: {exc}") from exc
            return {"record": rec, "verify": log_store().verify(), "provenance": log_prov()}
        return guard(build)

    @app.get("/api/v1/ext/decide/log/verify")
    def decide_log_verify() -> dict[str, Any]:
        return {**log_store().verify(), "provenance": log_prov()}

    @app.get("/api/v1/ext/decide/log.csv")
    def decide_log_csv(run_id: str | None = None) -> Any:
        text = log_csv(records_or_503(run_id))
        return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="paretiz_karar_gunlugu.csv"'})

    @app.get("/api/v1/ext/decide/log.json")
    def decide_log_json(run_id: str | None = None) -> Any:
        import json

        records = records_or_503(run_id)
        doc = {"schema": "paretiz.decision_log/1", "records": records, "verify": log_store().verify(), "provenance": log_prov()}
        return Response(content=json.dumps(doc, ensure_ascii=False, indent=1).encode("utf-8"), media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="paretiz_karar_gunlugu.json"'})
