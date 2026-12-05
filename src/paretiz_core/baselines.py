"""Single-objective interpretable baselines on the *same* OD and capacity data.

All three are capacitated (spec section 3 rows, existing parks fixed open) and
choose exactly ``p`` interventions from the same create+upgrade pool:

* MCLP (capacitated maximal covering): max total assigned demand
  ``sum a_ij`` (= min unweighted unmet), tie-break min network cost.
* p-median (capacitated): min ``sum c_ij a_ij`` while assigning at least the
  MCLP-attainable demand at the same ``p`` (classical p-median requires full
  assignment, which capacity makes infeasible; holding MCLP coverage is the
  standard lexicographic remedy used in A11, without big-M).
* every model also runs budget-constrained (``sum q_j y_j <= B`` instead of
  ``sum y = p``; suffix ``_B``) so it is comparable with the Pareto portfolios;
* p-center (capacitated): min ``z`` such that the MCLP-attainable demand can be
  assigned using only arcs with ``c_ij <= z``; solved exactly by bisection over
  the sorted distinct arc costs, each step a MILP feasibility test.

Every MILP stores status, gap, dual bound and time; a non-proven result is
labelled ``not_proven`` and never reported as optimal.  Each baseline portfolio
is also passed through the common evaluator so it can be placed against the
Pareto approximation (objectives U, C, R, Q).
"""

from __future__ import annotations

from dataclasses import asdict
import time

import numpy as np

from .contract import ProblemInstance
from .evaluator import Evaluator
from .exact import _Model, _hold, SolveRecord


def _card_row(m: _Model, p):
    """Selection row: exactly p interventions (int p) or the budget sum q y <= B (p = ('budget', B))."""
    if isinstance(p, tuple):
        return (m.vec_Q(), -np.inf, float(p[1]))
    return (m.vec_card(), float(p), float(p))


def mclp(inst: ProblemInstance, p: int, *, time_limit: float = 600.0, m: _Model | None = None):
    m = m or _Model(inst)
    recs = []
    x, r = m.solve(-m.vec_served(), [_card_row(m, p)], stage=f"MCLP_{p}", time_limit=time_limit)
    recs.append(r)
    if x is None:
        return None, recs, None
    served = float(m.vec_served() @ x)
    x2, r2 = m.solve(m.vec_C(), [_card_row(m, p), (m.vec_served(), served - max(1e-7, 1e-9 * served), np.inf)],
                     stage=f"MCLP_{p}_tiebreak_C", time_limit=time_limit)
    recs.append(r2)
    return (x2 if x2 is not None else x), recs, served


def p_median(inst: ProblemInstance, p: int, served_target: float, *, time_limit: float = 600.0, m: _Model | None = None):
    m = m or _Model(inst)
    x, r = m.solve(m.vec_C(), [_card_row(m, p), (m.vec_served(), served_target - max(1e-7, 1e-9 * served_target), np.inf)],
                   stage=f"pmedian_{p}", time_limit=time_limit)
    return x, [r]


def p_center(inst: ProblemInstance, p: int, served_target: float, *, time_limit: float = 600.0, m: _Model | None = None):
    m = m or _Model(inst)
    levels = np.unique(inst.arc_c)
    recs: list[SolveRecord] = []
    lo, hi = 0, len(levels) - 1
    best_x = None
    proven = True
    target = served_target - max(1e-7, 1e-9 * served_target)
    while lo <= hi:
        mid = (lo + hi) // 2
        ub = m.ub.copy()
        ub[:m.na][inst.arc_c > levels[mid]] = 0.0
        x, r = m.solve(-m.vec_served(), [_card_row(m, p)], stage=f"pcenter_{p}_z{levels[mid]:.3f}",
                       ub=ub, time_limit=time_limit)
        recs.append(r)
        if not r.optimal:
            proven = False
        ok = x is not None and float(m.vec_served() @ x) >= target
        if ok:
            best_x, hi = x, mid - 1
        else:
            lo = mid + 1
    z = float(levels[lo]) if lo < len(levels) else None
    return best_x, recs, z, proven


def run_baselines(inst: ProblemInstance, p_values, *, evaluator: Evaluator | None = None,
                  time_limit: float = 600.0, budgets=None,
                  models=("MCLP", "p-median", "p-center")) -> list[dict]:
    """p-count variants for every p in p_values, plus budget-constrained variants
    (sum q y <= B) for every B in ``budgets`` (default: the instance budget)."""
    ev = evaluator or Evaluator(inst)
    from .exact import milp_mem_cap_gb
    # Ek L: full-scale baselines solve every MILP in a memory-capped child process (a breach is recorded as
    # 'memory_limit', not proven); small instances keep the in-process solve
    m = _Model(inst, mem_cap_gb=milp_mem_cap_gb() if inst.n_arc > 50_000 else None)
    out = []
    selections = [int(p) for p in p_values if int(p) <= inst.n_candidate]
    selections += [("budget", float(B)) for B in (budgets if budgets is not None else [inst.budget])]
    for p in selections:
        t0 = time.perf_counter()
        xm, rm, served = mclp(inst, p, time_limit=time_limit, m=m)
        rows = []
        if xm is not None:
            rows.append(("MCLP", xm, rm, None))
            if "p-median" in models:
                xp, rp = p_median(inst, p, served, time_limit=time_limit, m=m)
                rows.append(("p-median", xp, rp, None))
            if "p-center" in models:
                xc, rc, z, proven = p_center(inst, p, served, time_limit=time_limit, m=m)
                rows.append(("p-center", xc, rc, z))
        else:
            rows.append(("MCLP", None, rm, None))
        for model, x, recs, z in rows:
            rec = {"model": model + ("_B" if isinstance(p, tuple) else ""),
                   "p": p if not isinstance(p, tuple) else None,
                   "budget": p[1] if isinstance(p, tuple) else None, "status": "optimal" if recs and all(r.optimal for r in recs) else (
                       "memory_limit" if any(str(r.status).startswith("memory_limit") for r in recs) else "not_proven"),
                   "records": [asdict(r) for r in recs], "mclp_served_target": served,
                   "seconds": sum(r.seconds for r in recs)}
            if model == "p-center":
                rec["z_max_assigned_cost"] = z
            if x is not None:
                a, u, y = m.split(x)
                e = ev.evaluate(y)
                rec.update({"y": y.astype(int).tolist(), "selected": inst.cand_ids[y.astype(bool)].tolist(),
                            "model_served": float(a.sum()), "model_cost": float(inst.arc_c @ a),
                            "max_cost_used": float(inst.arc_c[a > 1e-9].max(initial=0)),
                            "policy_objectives": {"U": e.U, "C": e.C, "R": e.R, "Q": e.Q},
                            "within_budget": e.budget_ok})
                gaps = [r.mip_gap for r in recs if r.mip_gap is not None]
                bounds = [r.dual_bound for r in recs if r.dual_bound is not None]
                rec["max_mip_gap"] = max(gaps) if gaps else None
                rec["last_dual_bound"] = bounds[-1] if bounds else None
            out.append(rec)
        out[-1]["block_seconds"] = time.perf_counter() - t0
    return out
