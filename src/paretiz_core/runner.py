"""One run = manifest -> (exact reference) -> NSGA-II seeds -> merge -> audit ->
quality -> output contract -> gates.  Used by the validation experiment now and
by the full-FUR production run later (same code path, same contract)."""

from __future__ import annotations

from datetime import datetime, timezone
import time
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd

from .contract import ProblemInstance
from .evaluator import Evaluator, DEFAULT_ALPHA, POLICY_NAME
from .exact import enumerate_reference, epsilon_constraint_UQ, payoff_matrix, fixed_portfolio_milp
from .baselines import run_baselines
from .gates import evaluate_gates
from .manifest import (RESULT_SCHEMA, OBJECTIVE_SPEC, build_manifest, seal, write_json, write_allocation,
                       new_run_id, sha256_json)
from .metrics import Normalisation, nondominated_mask, is_dominance_clean, quality_report, box_violations, payoff_box
from .nsga2 import NSGA2Settings, run_nsga2, merge_seeds, sub_norm

OBJ = ("U", "C", "R", "Q")


def run(inst: ProblemInstance, *, run_kind: str, seeds: Sequence[int], settings: NSGA2Settings,
        normalisation: Normalisation | None = None, with_exact: bool = False, baseline_p: Sequence[int] = (),
        alpha: float = DEFAULT_ALPHA, out_root: Path | None = None, evaluator: Evaluator | None = None,
        equivalence_samples: int = 25, extra_manifest: dict | None = None, precomputed: dict | None = None,
        workers: int = 1, checkpoint_dir=None, determinism_sample: int | None = None,
        run_id: str | None = None, audit_sample: int | None = None, max_allocation_files: int | None = None,
        log=print) -> dict:
    cols = [OBJ.index(o) for o in settings.objectives]
    if out_root is None:   # PARETIZ_DATA_ROOT if set, else the repository checkout (REPO_ROOT)
        from .adapters.paper01 import data_root

        out_root = data_root() / "06_analysis_outputs" / "final_runs"
    ev = evaluator or Evaluator(inst, alpha=alpha)
    run_id = run_id or new_run_id(run_kind, {"inst": inst.content_hash(), "seeds": list(seeds), "s": settings.to_dict()})
    rdir = out_root / run_id
    rdir.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()
    payload: dict[str, Any] = {"schema": RESULT_SCHEMA, "run_id": run_id, "run_kind": run_kind,
                               "created_utc": datetime.now(timezone.utc).isoformat()}

    # ---- exact reference first: it fixes the normalisation before any NSGA-II run
    exact = None
    if with_exact:
        log("exact: enumeration ...")
        precomputed = precomputed if precomputed is not None else {}
        enum = precomputed.get("enum") or enumerate_reference(inst, evaluator=ev)
        precomputed["enum"] = enum
        log(f"exact: {enum['n_feasible_portfolios']} portfolios, {int(enum['pareto_mask'].sum())} Pareto, {enum['seconds']:.1f}s")
        if "ec" not in precomputed:
            log("exact: epsilon-constraint (U, Q) MILP sweep ...")
            precomputed["ec"] = epsilon_constraint_UQ(inst, evaluator=ev)
            precomputed["pm"] = payoff_matrix(inst, enum, evaluator=ev)
        ec, pm = precomputed["ec"], precomputed["pm"]
        sel = nondominated_mask(enum["F"][:, cols])
        P = enum["F"][sel]
        F_uq = enum["F"][:, [0, 3]]
        ref_uq = {tuple(np.round(r, 6)) for r in F_uq[nondominated_mask(F_uq)]}
        ec_uq = {(round(p.U, 6), round(p.Q, 6)) for p in ec["points"]}
        exact = {
            "method_4obj": enum["method"], "n_candidates": enum["n_candidates"],
            "n_feasible_portfolios": enum["n_feasible_portfolios"], "n_pareto_4obj": int(enum["pareto_mask"].sum()),
            "objectives_searched": list(settings.objectives), "n_pareto_searched_objectives": int(len(P)),
            "enumeration_seconds": enum["seconds"], "all_evaluations_optimal": enum["all_evaluations_optimal_and_feasible"],
            "epsilon_constraint_UQ": {"method": ec["method"], "n_points": ec["n_points"], "seconds": ec["seconds"],
                                      "all_proven_optimal": ec["all_proven_optimal"],
                                      "equals_enumeration_UQ_front": ec_uq == ref_uq,
                                      "points": [p.to_dict() for p in ec["points"]]},
            "payoff": pm,
            "all_proven_optimal": bool(enum["all_evaluations_optimal_and_feasible"] and ec["all_proven_optimal"]
                                       and pm["milp_U_check"]["proven_optimal"]),
            "pareto_front": [{"objectives": dict(zip(OBJ, map(float, f))), "selected": inst.cand_ids[y.astype(bool)].tolist()}
                             for f, y in zip(P, enum["Y"][sel])],
        }
        if normalisation is None:
            normalisation = payoff_box(inst, ev, F_enum=enum["F"])
        pd.DataFrame(P, columns=list(OBJ)).assign(
            selected=[";".join(inst.cand_ids[y.astype(bool)]) for y in enum["Y"][sel]]
        ).to_csv(rdir / "exact_pareto_front.csv", index=False)
    if normalisation is None:
        raise ValueError("normalisation must be fixed before the run (no exact reference given)")

    manifest = build_manifest(inst, run_id=run_id, run_kind=run_kind, settings=settings.to_dict(), seeds=seeds,
                              normalisation=normalisation, alpha=alpha,
                              extra=(extra_manifest or {}) | {"evaluator_engine": ev.engine, "blocks": ev.block_summary()})
    write_json(rdir / "manifest_pre_run.json", manifest)

    # ---- baselines
    baselines = run_baselines(inst, baseline_p, evaluator=ev) if baseline_p else []

    # ---- NSGA-II
    log(f"nsga2: {len(seeds)} seeds, pop {settings.pop_size}, gen {settings.n_gen}")
    res = run_nsga2(inst, seeds=seeds, settings=settings, normalisation=normalisation, evaluator=ev,
                    fresh_evaluator_per_seed=True, workers=workers, checkpoint_dir=checkpoint_dir, log=log)
    if any(r.status == "paused" for r in res):   # Ek N: controlled stop -- never merge a partial run
        raise SystemExit(f"paused (PAUSE_REQUESTED): {[r.seed for r in res if r.status == 'paused']}")
    merged = merge_seeds(res, settings.objectives)
    Ym, Fm = merged["Y"], merged["F"]

    # ---- audits, determinism, MIP equivalence
    solutions = []
    alloc_dir = rdir / "allocations"
    fresh = Evaluator(inst, alpha=alpha, engine=ev.engine, network_min_arcs=ev.network_min_arcs, r_stage3=ev.r_stage3)
    det_idx = set(range(len(Ym))) if determinism_sample is None else set(
        np.random.default_rng(0).choice(len(Ym), size=min(determinism_sample, len(Ym)), replace=False).tolist())
    det_ok = True
    # every solution is audited unless audit_sample is set (sensitivity runs); allocation files are written
    # for all solutions or, with max_allocation_files, for a crowding-spread subset (extremes kept); the rest
    # carry a reproducible-allocation record (deterministic evaluator + portfolio hash).
    audit_idx = set(range(len(Ym))) if audit_sample is None else set(
        np.random.default_rng(1).choice(len(Ym), size=min(audit_sample, len(Ym)), replace=False).tolist())
    if max_allocation_files is None or len(Ym) <= max_allocation_files:
        alloc_idx = set(range(len(Ym)))
    else:
        from .nsga2 import crowding_truncate
        alloc_idx = set(crowding_truncate(normalisation.apply(Fm), max_allocation_files).tolist()) if max_allocation_files else set()
    import hashlib
    for k, (y, f) in enumerate(zip(Ym, Fm)):
        sid = f"S{k:04d}"
        audit = ev.audit(y) if k in audit_idx else {"passed": None, "sampled": False}
        e_y = ev.evaluate(y)
        if k in det_idx:
            f2 = fresh.evaluate(y).objectives()
            det_ok &= bool(np.array_equal(f2, f))
        solutions.append({
            "solution_id": sid, "label": "nondominated_heuristic_solution",
            "objectives": dict(zip(OBJ, map(float, f))),
            "served": e_y.served, "C_total": e_y.C_total, "R_exact": e_y.R_exact, "R_stage2_upper": e_y.R_stage2,
            "selected_candidate_ids": inst.cand_ids[y.astype(bool)].tolist(),
            "selected_instruments": [inst.meta.get("implementation_instrument", {}).get(c) for c in inst.cand_ids[y.astype(bool)].tolist()],
            "n_create": int(((inst.cand_kind == "create") & y.astype(bool)).sum()),
            "n_upgrade": int(((inst.cand_kind == "upgrade") & y.astype(bool)).sum()),
            "source_seed": int(merged["source_seed"][k]),
            "contributing_seeds": merged["contributing_seeds"][k], "audit": audit,
            "allocation_file": (write_allocation(alloc_dir / f"{sid}.parquet", inst, ev, y) if k in alloc_idx else
                                {"reproducible": True, "portfolio_sha256": hashlib.sha256(np.asarray(y, np.int8).tobytes()).hexdigest(),
                                 "how": "Evaluator(instance of this manifest).allocation(y) is deterministic"}),
        })
    rng = np.random.default_rng(0)
    eq_rows, eq_ok = [], True
    if inst.n_arc <= 50_000:  # literal MILP check only where it is cheap; full-FUR runs cite validation runs
        pick = list(range(min(len(Ym), equivalence_samples)))
        extra_y = [(rng.random(inst.n_candidate) < 0.4).astype(np.int8) for _ in range(5)]
        for y in [Ym[i] for i in pick] + extra_y:
            from .nsga2 import budget_repair
            y = budget_repair(inst, y[None, :].astype(bool))[0].astype(np.int8)
            e = ev.evaluate(y)
            ref = fixed_portfolio_milp(inst, y, alpha=alpha, stage3=ev.r_stage3)   # Ek L3: like with like
            ok = ref["status"] == "optimal" and abs(e.U - ref["U"]) <= 1e-6 * max(1, abs(ref["U"])) + 1e-6 \
                and abs(e.C - ref["C"]) <= 1e-5 * max(1, abs(ref["C"])) + 1e-6  # MILP row tolerance 1e-6 on the U hold
            if ev.r_stage3 and ok:   # Ek L3: R* is unique, so it must match too
                ok = abs(e.R - ref["R"]) <= 1e-5 * max(1, abs(ref["R"])) + 1e-6
            eq_ok &= ok
            eq_rows.append({"U_eval": e.U, "U_milp": ref.get("U"), "C_eval": e.C, "C_milp": ref.get("C"),
                            "R_eval": e.R, "R_milp_alloc": ref.get("R"), "ok": ok})
        pd.DataFrame(eq_rows).to_csv(rdir / "mip_equivalence.csv", index=False)
        mip_eq = {"passed": bool(eq_ok and eq_rows), "n_portfolios": len(eq_rows),
                  "R_equal_share": float(np.mean([abs(r["R_eval"] - (r["R_milp_alloc"] or 0)) <= 1e-5 * max(1.0, abs(r["R_milp_alloc"] or 0))
                                                  for r in eq_rows])) if eq_rows else None,
                  "R_compared": ("R* (both sides exact min-CVaR stage 3)" if ev.r_stage3 else
                                 "not comparable: R-bar depends on the allocation chosen among (U, C)-optimal ones; "
                                 "R is compared like with like only with stage 3 on (Ek L3)"),
                  "tolerance": {"U_rel": 1e-6, "C_rel": 1e-5, "R_rel": 1e-5},
                  "note": "U and C are unique optimal values; R* is unique; R-bar is allocation-dependent"}
    else:
        mip_eq = {"passed": False, "note": "instance too large for literal MILP check; cite validation runs"}

    # ---- quality vs exact
    quality = None
    feas_rate = float(np.mean([r.feasibility_rate for r in res])) if res else 0.0
    if exact is not None:
        P = np.array([[p["objectives"][o] for o in OBJ] for p in exact["pareto_front"]])
        nsub = sub_norm(normalisation, cols)
        quality = {"objectives": list(settings.objectives),
                   "merged": quality_report(Fm[:, cols], P[:, cols], nsub, feasibility_rate=feas_rate),
                   "per_seed": [{"seed": r.seed, **quality_report(r.F[:, cols], P[:, cols], nsub, feasibility_rate=r.feasibility_rate)}
                                for r in res if r.status == "completed"]}
        pd.DataFrame(quality["per_seed"]).to_csv(rdir / "quality_per_seed.csv", index=False)

    # ---- stability
    freq = merged.get("selection_frequency_merged", np.zeros(inst.n_candidate))
    share = merged.get("share_of_seeds_selecting", np.zeros(inst.n_candidate))
    stab = pd.DataFrame({"candidate_id": inst.cand_ids, "kind": inst.cand_kind, "q": inst.cand_q, "dK": inst.cand_dk,
                         "selection_frequency_merged_front": freq, "share_of_seeds_selecting": share})
    stab.to_csv(rdir / "candidate_stability.csv", index=False)
    from .nsga2 import archive_table
    pd.DataFrame(archive_table(res, inst.cand_ids)).to_csv(rdir / "archive_by_seed.csv", index=False)
    hv_rows = [{"seed": r.seed, "generation": g + 1, "hv": h, "evaluations": n, "feasibility_rate_cum": fr}
               for r in res for g, (h, n, fr) in enumerate(zip(r.hv_curve, r.evals_curve, r.feasibility_curve))]
    pd.DataFrame(hv_rows).to_csv(rdir / "hv_by_generation.csv", index=False)
    if baselines:
        pd.DataFrame([{k: v for k, v in b.items() if k not in ("records", "y")} for b in baselines]).to_csv(
            rdir / "baselines.csv", index=False)

    payload.update({
        "engine": manifest["engine"], "manifest": manifest, "objectives": OBJECTIVE_SPEC, "cvar_alpha": alpha,
        "labels": {"cost_unit": "relative_proxy_only", "solution_status": "Pareto approximation (nondominated heuristic solutions)",
                   "conditional": bool(manifest.get("conditional_review_included")),
                   "scenario": inst.scenario, "profile": inst.profile, "no_single_winner": True,
                   "C_definition": "mean network cost per served person (C-bar = sum c a / sum a)",
                   "R_symbol": ("R_star" if solutions and all(x["R_exact"] for x in solutions) else "R_bar"),
                   "R_definition": ("R*: exact min-CVaR third stage" if solutions and all(x["R_exact"] for x in solutions)
                                    else "R-bar (Ek L3): CVaR of the canonical deterministic (U, C)-optimal allocation; "
                                         "upper bound R-bar >= R*; R_exact false")},
        "exact_reference": exact, "quality_vs_exact": quality, "baselines": baselines,
        "nsga2": {"settings": settings.to_dict(), "seeds": [
            {"seed": r.seed, "status": r.status, "n_evaluations": r.n_evaluations, "seconds": r.seconds,
             "feasibility_rate": r.feasibility_rate, "archive_size": int(len(r.Y)), "hv_curve": r.hv_curve,
             "repair_rate": r.evaluator_stats.get("repair_rate"), "stopped_at": r.evaluator_stats.get("stopped_at_generation"), "resumed_at": r.evaluator_stats.get("resumed_at_generations"),
             "hv_final": r.hv_curve[-1] if r.hv_curve else None} for r in res]},
        "merged_front": {"n": int(len(Fm)), "objectives": list(settings.objectives),
                         "box_violations": box_violations(Fm, normalisation),
                         "dominance_clean": bool(is_dominance_clean(Fm[:, cols])),
                         "n_completed_seeds": merged.get("n_completed_seeds", 0)},
        "stability": {"selection_frequency": dict(zip(inst.cand_ids.tolist(), map(float, freq))),
                      "share_of_seeds_selecting": dict(zip(inst.cand_ids.tolist(), map(float, share))),
                      "mean_pairwise_jaccard_merged_front": merged.get("mean_pairwise_jaccard_merged_front"),
                      "mean_pairwise_jaccard_seed_cores": merged.get("mean_pairwise_jaccard_seed_cores"),
                      "sensitivity": {}},
        "determinism": {"identical": bool(det_ok), "n_rechecked": len(det_idx)},
        "mip_equivalence": mip_eq,
        "pareto_solutions": solutions,
        "evaluator_stats": dict(ev.stats), "wall_seconds": time.perf_counter() - t_start,
    })
    payload["audit_sampled"] = audit_sample is not None
    payload["gates"] = evaluate_gates(payload)
    payload["research_result_ready"] = payload["gates"]["research_result_ready"]
    sealed = seal(manifest, {k: v for k, v in payload.items() if k != "manifest"})
    payload["manifest"] = sealed
    write_json(rdir / "manifest.json", sealed)
    write_json(rdir / "result_contract.json", payload)
    log(f"run {run_id}: research_result_ready={payload['research_result_ready']} "
        f"({payload['gates']['passed_count']}/{payload['gates']['total_count']} gates)")
    payload["_run_dir"] = str(rdir)
    return payload
