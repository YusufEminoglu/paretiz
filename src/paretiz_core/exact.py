"""Exact references on the common formulation (HiGHS via scipy.optimize.milp).

Contents
--------
* :func:`fixed_portfolio_milp` -- the *literal* spec section 3 transcription
  (explicit ``u``, linking rows ``a_ij <= d_i y_j``, ``y`` fixed by bounds),
  solved lexicographically.  Used to prove the evaluator's speed-ups exact.
* :func:`lex_milp` -- lexicographic MILP over ``y``: min U, then min Q at that
  U, then min C at (U, Q).  Because U*(y) is itself a minimum over allocations,
  and stage C holds U at its minimum, the returned point is exactly F(y) of the
  common evaluation policy (C is the policy C because the allocation must remain
  U-optimal for the chosen y).
* :func:`epsilon_constraint_UQ` -- exact bi-objective (U, Q) Pareto front by the
  epsilon-constraint method with lexicographic optimisation and the AUGMECON2
  bypass (jump directly below the attained Q, Mavrotas & Florios 2013).
* :func:`enumerate_reference` -- complete enumeration of every budget-feasible
  portfolio of a reduced instance with the common evaluator: the exact
  four-objective (U, C-bar, R, Q) Pareto reference.  A free-allocation MILP is
  NOT the policy (it could leave demand unmet to lower cost).  The policy *is*
  expressible as a single-level MILP (decision A7, correcting the Phase-1/2
  wording): the inner allocation LP has y only in its right-hand side, so
  U-optimality can be imposed through strong duality, sum w u <= sum d pi +
  sum K_j(y) mu_j with dual-feasible (pi, mu) independent of y, and the products
  mu_j y_k linearised exactly by McCormick (y binary, 0 <= mu_j <= w_max);
  stage 2 the same way since F is fixed on the U-optimal face, C-bar by
  Dinkelbach, and stage 3 by the eta enumeration.  It is not implemented here
  because complete enumeration is exact, simpler and better conditioned at the
  reduced scale; the claim is "formulable, not needed", not "impossible".
* :func:`payoff_matrix` -- per-objective minima and the objective vectors at
  those minimisers (MILP for U and Q, enumeration for C and R).

"optimal" is only ever written when HiGHS returns status 0; gap, dual bound and
time are always stored.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
import itertools
import time
from typing import Any

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix, vstack, csr_matrix

from .contract import ProblemInstance
from .evaluator import Evaluator, cvar, DEFAULT_ALPHA

_STATUS = {0: "optimal", 1: "time_or_iteration_limit", 2: "infeasible", 3: "unbounded", 4: "solver_error"}


@dataclass
class SolveRecord:
    stage: str
    status: str
    status_code: int | None
    objective: float | None
    mip_gap: float | None
    dual_bound: float | None
    seconds: float

    @property
    def optimal(self) -> bool:
        return self.status_code == 0


@dataclass
class MilpPoint:
    y: np.ndarray | None
    U: float | None
    C: float | None
    Q: float | None
    R: float | None
    proven_optimal: bool
    records: list[SolveRecord]

    def to_dict(self) -> dict:
        return {"y": None if self.y is None else self.y.astype(int).tolist(), "U": self.U, "C": self.C,
                "Q": self.Q, "R": self.R, "proven_optimal": self.proven_optimal,
                "records": [asdict(r) for r in self.records]}


def _milp_child(conn, kw):
    """Child process of a memory-capped MILP (Ek L): run scipy milp and send the result back."""
    try:
        res = milp(**kw)
        conn.send({"x": res.x, "fun": res.fun, "status": res.status,
                   "mip_gap": getattr(res, "mip_gap", None), "mip_dual_bound": getattr(res, "mip_dual_bound", None)})
    except BaseException as exc:      # MemoryError (std::bad_alloc) included
        conn.send({"error": repr(exc)})
    finally:
        conn.close()


def milp_mem_cap_gb() -> float | None:
    """Memory cap for one MILP (GB): env PARETIZ_MILP_MEM_GB, else machine policy 'milp_mem_gb', else 60 % of the
    machine's RAM. A MILP that exceeds it is stopped and recorded as not proven (status 'memory_limit')."""
    import os
    v = os.environ.get("PARETIZ_MILP_MEM_GB")
    if v:
        return float(v) if float(v) > 0 else None
    try:
        from .runtime import machine_policy
        mp = machine_policy().get("milp_mem_gb")
        if mp:
            return float(mp)
    except Exception:
        pass
    import psutil
    return 0.6 * psutil.virtual_memory().total / 1024 ** 3


def _milp_capped(kw: dict, cap_gb: float, time_limit: float | None):
    """Run scipy milp in a child process; kill it when its RSS exceeds cap_gb (or the time limit + 10 min).
    Returns (result dict or None, reason)."""
    import multiprocessing as mp
    import psutil
    ctx = mp.get_context("spawn")
    a, b = ctx.Pipe(duplex=False)
    p = ctx.Process(target=_milp_child, args=(b, kw), daemon=True)
    p.start()
    b.close()
    ps = psutil.Process(p.pid)
    t0 = time.perf_counter()
    peak = 0.0
    while True:
        try:   # sample first, so the cap also binds a child that would finish within one poll interval
            peak = max(peak, ps.memory_info().rss / 1024 ** 3)
        except psutil.NoSuchProcess:
            pass
        if peak > cap_gb:
            p.kill()
            p.join(30)
            return None, f"memory_limit: RSS {peak:.1f} GB > cap {cap_gb:.1f} GB"
        if a.poll(1.0):
            try:
                out = a.recv()
            except EOFError:
                out = None
            p.join(30)
            if out is None or "error" in out:
                return None, (out or {}).get("error", "child exited without result")
            out["peak_rss_gb"] = peak
            return out, "ok"
        if not p.is_alive() and not a.poll(0):
            return None, "child died (no result)"
        if time_limit and time.perf_counter() - t0 > time_limit + 600:
            p.kill()
            p.join(30)
            return None, "hard time limit"


class _Model:
    """Column layout [a (n_arc) | u (n_demand) | y (n_candidate)] and rows."""

    def __init__(self, inst: ProblemInstance, *, include_linking: bool = True, mem_cap_gb: float | None = None):
        self.inst = inst
        self.mem_cap_gb = mem_cap_gb
        na, nd, nc, nf = inst.n_arc, inst.n_demand, inst.n_candidate, inst.n_facility
        self.na, self.nd, self.nc = na, nd, nc
        self.n = na + nd + nc
        self.oa, self.ou, self.oy = 0, na, na + nd
        blocks, lo, hi = [], [], []
        # conservation  sum_j a_ij + u_i = d_i
        r = np.concatenate([inst.arc_i, np.arange(nd)])
        c = np.concatenate([np.arange(na), self.ou + np.arange(nd)])
        blocks.append(coo_matrix((np.ones(len(r)), (r, c)), shape=(nd, self.n)))
        lo.append(inst.d)
        hi.append(inst.d)
        # capacity  sum_i a_ij - sum_k dK_k y_k <= K_j
        r = np.concatenate([inst.arc_j, inst.cand_fac])
        c = np.concatenate([np.arange(na), self.oy + np.arange(nc)])
        v = np.concatenate([np.ones(na), -inst.cand_dk])
        blocks.append(coo_matrix((v, (r, c)), shape=(nf, self.n)))
        lo.append(np.full(nf, -np.inf))
        hi.append(inst.base_cap.astype(float))
        # linking  a_ij - d_i y_k <= 0 for arcs into create sites (literal spec row)
        if include_linking and nc:
            create_of_site = -np.ones(nf, dtype=np.int64)
            ck = np.flatnonzero(inst.cand_kind == "create")
            create_of_site[inst.cand_fac[ck]] = ck
            arcs = np.flatnonzero(create_of_site[inst.arc_j] >= 0)
            m = len(arcs)
            if m:
                rr = np.concatenate([np.arange(m), np.arange(m)])
                cc = np.concatenate([arcs, self.oy + create_of_site[inst.arc_j[arcs]]])
                vv = np.concatenate([np.ones(m), -inst.d[inst.arc_i[arcs]]])
                blocks.append(coo_matrix((vv, (rr, cc)), shape=(m, self.n)))
                lo.append(np.full(m, -np.inf))
                hi.append(np.zeros(m))
        self.A = vstack(blocks).tocsr()
        self.lo = np.concatenate(lo)
        self.hi = np.concatenate(hi)
        self.integrality = np.zeros(self.n)
        self.integrality[self.oy:] = 1
        self.lb = np.zeros(self.n)
        self.ub = np.full(self.n, np.inf)
        self.ub[self.ou:self.oy] = inst.d
        self.ub[self.oy:] = 1.0

    # objective vectors
    def vec_U(self):
        v = np.zeros(self.n); v[self.ou:self.oy] = self.inst.w; return v

    def vec_C(self):
        v = np.zeros(self.n); v[:self.na] = self.inst.arc_c; return v

    def vec_Q(self):
        v = np.zeros(self.n); v[self.oy:] = self.inst.cand_q; return v

    def vec_card(self):
        v = np.zeros(self.n); v[self.oy:] = 1.0; return v

    def vec_served(self):
        v = np.zeros(self.n); v[:self.na] = 1.0; return v

    def solve(self, objective, extra: list[tuple[np.ndarray, float, float]], *, stage: str,
              lb=None, ub=None, time_limit: float | None = None, gap: float = 0.0):
        A, lo, hi = self.A, self.lo, self.hi
        if extra:
            A = vstack([A, csr_matrix(np.vstack([e[0] for e in extra]))]).tocsr()
            lo = np.concatenate([lo, [e[1] for e in extra]])
            hi = np.concatenate([hi, [e[2] for e in extra]])
        opts: dict[str, Any] = {"mip_rel_gap": gap, "presolve": True}
        if time_limit:
            opts["time_limit"] = float(time_limit)
        t0 = time.perf_counter()
        kw = dict(c=objective, integrality=self.integrality,
                  bounds=Bounds(self.lb if lb is None else lb, self.ub if ub is None else ub),
                  constraints=LinearConstraint(A, lo, hi), options=opts)
        cap = self.mem_cap_gb
        if cap:   # Ek L: memory-bounded solve in a child process (laptop bad_alloc in the P1 Euclidean MCLP_B)
            out, why = _milp_capped(kw, cap, time_limit)
            dt = time.perf_counter() - t0
            if out is None:
                return None, SolveRecord(stage, why if why.startswith("memory_limit") else f"error: {why}", None,
                                         None, None, None, dt)
            code = int(out["status"]) if out["status"] is not None else None
            return out["x"], SolveRecord(stage, _STATUS.get(code, "unknown"), code,
                                         None if out["x"] is None else float(out["fun"]),
                                         _f(out.get("mip_gap")), _f(out.get("mip_dual_bound")), dt)
        res = milp(**kw)
        dt = time.perf_counter() - t0
        code = int(res.status) if res.status is not None else None
        rec = SolveRecord(stage, _STATUS.get(code, "unknown"), code,
                          None if res.x is None else float(res.fun),
                          _f(getattr(res, "mip_gap", None)), _f(getattr(res, "mip_dual_bound", None)), dt)
        return res.x, rec

    def split(self, x):
        return x[:self.na], x[self.ou:self.oy], np.round(x[self.oy:]).astype(int)


def _f(v):
    try:
        v = float(v)
        return v if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _hold(value: float, rel: float = 1e-9, abs_: float = 1e-7) -> float:
    return value + max(abs_, rel * abs(value))


def fixed_portfolio_milp(inst: ProblemInstance, y: np.ndarray, *, alpha: float = DEFAULT_ALPHA,
                         stage3: bool = True) -> dict:
    """Literal spec transcription with y fixed: lexicographic U, then total cost
    sum c a, then (stage 3) minimum CVaR_alpha over the (U, C_total, F)-optimal
    face by the same exact eta branch-and-bound as the evaluator, but on the
    literal formulation (explicit u, linking rows).  Returns C as C-bar."""
    m = _Model(inst)
    # Ek L3: with y fixed by its bounds the literal model is an LP; solving it as an LP (no integrality) gives simplex
    # precision on the face holds.  As a MILP, HiGHS' MIP feasibility tolerance relaxed the (U, C, F) face enough to
    # lower CVaR by up to 8e-5 relative on degenerate faces (AFET Karabaglar K22), which made R* comparisons fail.
    m.integrality = np.zeros_like(m.integrality)
    y = np.asarray(y, dtype=float)
    lb, ub = m.lb.copy(), m.ub.copy()
    lb[m.oy:] = y
    ub[m.oy:] = y
    x1, r1 = m.solve(m.vec_U(), [], stage="fixed_U", lb=lb, ub=ub)
    if x1 is None:
        return {"status": r1.status, "records": [r1]}
    u_star = float(m.vec_U() @ x1)
    # Ek L3 (AFET Karabagal R* mismatch): a 1e-9 relative U hold (2.5e-5 weighted persons at U = 25,191) let the
    # literal model leave the U-optimal face just enough to lower CVaR by up to 8e-5 relative.  The U hold is now the
    # evaluator's (1e-12 relative, 1e-9 absolute); the looser 1e-9 hold is used only if HiGHS cannot hold it (recorded).
    x2, r2 = m.solve(m.vec_C(), [(m.vec_U(), -np.inf, _hold(u_star, 1e-12, 1e-9))], stage="fixed_C", lb=lb, ub=ub)
    if x2 is None:
        x2, r2 = m.solve(m.vec_C(), [(m.vec_U(), -np.inf, _hold(u_star))], stage="fixed_C_hold1e-9", lb=lb, ub=ub)
    if x2 is None:
        return {"status": r2.status, "records": [r1, r2]}
    a, u, _ = m.split(x2)
    records = [r1, r2]
    R2, var2 = cvar(inst.arc_c[a > 1e-9], a[a > 1e-9], alpha)
    R, a_fin = R2, a
    F = float(a.sum())
    hold_used = None
    if stage3 and F > 1e-9:
        C2 = float(inst.arc_c @ a)
        K = (1 - alpha) * F
        B = np.unique(inst.arc_c)
        # face holds: first the evaluator's own face tolerance (Ek L3: like with like); if HiGHS cannot hold the face
        # that tightly on some eta, the whole stage is repeated with the looser Phase-1 tolerance (recorded)
        for rel_t, abs_t in ((1e-10, 1e-9), (1e-7, 1e-6)):
            tol = lambda v, r_=rel_t, a_=abs_t: max(a_, r_ * abs(v))
            # U hold scaled like the evaluator's: the slack is relative to the weighted SERVED demand (the evaluator
            # holds sum w a >= S1 - t per block), not to U, which is larger and gave a ~15x looser face (Ek L3)
            S_w = float(inst.w[inst.arc_i] @ a)
            holds = [(m.vec_U(), -np.inf, float(inst.w @ u) + tol(S_w)), (m.vec_C(), -np.inf, C2 + tol(C2)),
                     (m.vec_served(), F - tol(F), F + tol(F))]
            cache, recs3 = {}, []

            def h(k):
                if k not in cache:
                    v = np.zeros(m.n)
                    v[:m.na] = np.maximum(inst.arc_c - B[k], 0.0)
                    x, rec = m.solve(v, holds, stage=f"fixed_R_eta{B[k]:.1f}", lb=lb, ub=ub)
                    recs3.append(rec)
                    cache[k] = (float(v @ x), x) if x is not None else (float(v[:m.na] @ a), x2)
                return cache[k][0]

            best_k = minimise_phi(B, K, h, R2, var2)
            if all(r.optimal for r in recs3):
                break
        records += recs3
        hold_used = rel_t
        if best_k is not None:
            a3, _, _ = m.split(cache[best_k][1])
            R3, _ = cvar(inst.arc_c[a3 > 1e-9], a3[a3 > 1e-9], alpha)
            if R3 <= R2:
                R, a_fin = R3, a3
    served = float(a_fin.sum())
    return {"status": "optimal" if all(r.optimal for r in records) else "not_proven",
            "U": float(inst.w @ u), "C": float(inst.arc_c @ a_fin) / served if served > 1e-9 else 0.0,
            "C_total": float(inst.arc_c @ a_fin), "R": R, "R_stage2": R2, "Q": float(inst.cand_q @ y),
            "flows": a_fin, "unmet": u, "records": records, "stage3_face_hold_rel": hold_used}


def minimise_phi(B, K, h, R_init, var_init):
    """Exact branch-and-bound for min_k phi(B[k]) = B[k] + h(k)/K with h non-increasing.
    Returns the arg-min index or None if the initial value R_init is not improved."""
    rel = lambda v: 1e-9 * max(1.0, abs(v))
    best_v, best_k = R_init, None
    k0 = int(np.searchsorted(B, var_init))
    if 0 <= k0 < len(B):
        v = B[k0] + h(k0) / K
        if v < best_v - rel(best_v):
            best_v, best_k = v, k0
    stack = [(0, min(int(np.searchsorted(B, best_v, side="left")) - 1, len(B) - 1))]
    while stack:
        lo, hi = stack.pop()
        if lo > hi or B[lo] >= best_v - rel(best_v):
            continue
        if B[lo] + h(hi) / K >= best_v - rel(best_v):
            continue
        mid = (lo + hi) // 2
        v = B[mid] + h(mid) / K
        if v < best_v - rel(best_v):
            best_v, best_k = v, mid
        stack.append((lo, mid - 1))
        stack.append((mid + 1, hi))
    return best_k


def lex_milp(inst: ProblemInstance, *, budget: float | None = None, time_limit: float | None = 600.0,
             gap: float = 0.0, order: tuple[str, ...] = ("U", "Q", "C"), evaluator: Evaluator | None = None) -> MilpPoint:
    """Lexicographic MILP over portfolios (default U, then Q, then C).

    Each later stage holds the earlier objectives at their attained values
    (with a 1e-9 relative numerical hold).  R is evaluated with the common
    evaluator for the returned y (never re-optimised here).
    """
    m = _Model(inst)
    vecs = {"U": m.vec_U(), "Q": m.vec_Q(), "C": m.vec_C()}
    extra = [(m.vec_Q(), -np.inf, inst.budget if budget is None else budget)]
    records: list[SolveRecord] = []
    x = None
    held = []
    for obj in order:
        x_new, rec = m.solve(vecs[obj], extra, stage=f"lex_{obj}", time_limit=time_limit, gap=gap)
        if x_new is None and rec.status == "infeasible" and held:
            # Ek L: a 1e-9 hold of the earlier optima can be numerically infeasible for HiGHS (AFET Karsiyaka K22,
            # lex_C); the stage is repeated once with 1e-7 relative holds and the retry is recorded
            records.append(rec)
            extra = extra[:1] + [(vecs[o], -np.inf, _hold(v, 1e-7)) for o, v in held]
            x_new, rec = m.solve(vecs[obj], extra, stage=f"lex_{obj}_hold1e-7", time_limit=time_limit, gap=gap)
        records.append(rec)
        if x_new is None:
            break
        x = x_new
        held.append((obj, float(vecs[obj] @ x)))
        extra = extra + [(vecs[obj], -np.inf, _hold(float(vecs[obj] @ x)))]
    if x is None:
        return MilpPoint(None, None, None, None, None, False, records)
    _, _, y = m.split(x)
    ev = evaluator or Evaluator(inst)
    e = ev.evaluate(y)
    final = {}
    for r in records:   # a stage that was retried counts by its retry
        final[r.stage.split("_hold")[0]] = r
    return MilpPoint(y, e.U, e.C, e.Q, e.R, all(r.optimal for r in final.values()), records)


def epsilon_constraint_UQ(inst: ProblemInstance, *, time_limit: float | None = 600.0,
                          max_points: int = 5000, evaluator: Evaluator | None = None,
                          order: tuple[str, ...] = ("U", "Q")) -> dict:
    """Exact (U, Q) Pareto front: lexicographic epsilon-constraint + AUGMECON2 bypass.

    Start with e = B.  Solve lex(U, Q, C) s.t. Q <= e; record; jump to
    e = Q* - delta (delta below any resolvable difference of portfolio costs,
    1e-6 * range); stop when infeasible or Q* = 0.
    """
    ev = evaluator or Evaluator(inst)
    qrange = float(inst.cand_q.sum()) or 1.0
    delta = max(1e-6 * qrange, 1e-6)
    e = float(inst.budget)
    points: list[MilpPoint] = []
    t0 = time.perf_counter()
    while len(points) < max_points:
        p = lex_milp(inst, budget=e, time_limit=time_limit, evaluator=ev, order=order)
        if p.y is None:
            break
        points.append(p)
        if p.Q <= delta:
            break
        e = p.Q - delta
    all_optimal = all(p.proven_optimal for p in points)
    return {"method": "epsilon_constraint_lexicographic_AUGMECON2_bypass", "objectives": ["U", "Q"],
            "lexicographic_order": list(order), "delta": delta,
            "points": points, "n_points": len(points), "all_proven_optimal": all_optimal,
            "seconds": time.perf_counter() - t0}


def _budget_ok(cost: float, budget: float) -> bool:
    return cost <= budget * (1 + 1e-12) + 1e-9


def count_feasible(q: np.ndarray, budget: float) -> int:
    """Exact number of budget-feasible portfolios (meet in the middle; no evaluation)."""
    q = np.asarray(q, float)
    n = len(q)
    h = n // 2

    def sums(v):
        out = np.zeros(1)
        for x in v:
            out = np.concatenate([out, out + x])
        return out
    a, b = sums(q[:h]), np.sort(sums(q[h:]))
    lim = budget * (1 + 1e-12) + 1e-9
    return int(np.searchsorted(b, lim - a, side="right").sum())


def _feasible_codes(q: np.ndarray, budget: float, prefix_bits: int, prefix: int) -> list[int]:
    """Integer codes (bit k = candidate k) of every feasible portfolio whose first `prefix_bits` bits equal `prefix`;
    depth-first with budget pruning (Q is monotone in y)."""
    n = len(q)
    base = sum(float(q[k]) for k in range(prefix_bits) if (prefix >> k) & 1)
    if not _budget_ok(base, budget):
        return []
    out: list[int] = []
    stack = [(prefix_bits, prefix, base)]
    while stack:
        k, code, cost = stack.pop()
        if k == n:
            out.append(code)
            continue
        stack.append((k + 1, code, cost))
        c2 = cost + float(q[k])
        if _budget_ok(c2, budget):
            stack.append((k + 1, code | (1 << k), c2))
    return out


def _enum_chunk(job, in_process: bool = False):
    if not in_process:   # worker process: apply the machine policy; never re-configure the calling process
        from .runtime import configure_runtime
        configure_runtime(1)
    inst, ev_kw, prefix_bits, prefixes = job
    ev = Evaluator(inst, **ev_kw)
    n = inst.n_candidate
    codes, F, ok = [], [], True
    for pf in prefixes:
        for code in _feasible_codes(inst.cand_q, inst.budget, prefix_bits, pf):
            y = np.array([(code >> k) & 1 for k in range(n)], dtype=np.int8)
            e = ev.evaluate(y)
            if not e.feasible:
                ok = False
                continue
            codes.append(code)
            F.append(e.objectives())
    return codes, F, ok


def enumerate_feasible(inst: ProblemInstance, *, evaluator: Evaluator | None = None, workers: int = 1,
                       max_feasible: int = 3_000_000, prefix_bits: int = 8) -> dict:
    """Ek L4: complete enumeration of the budget-feasible portfolios only (depth-first, budget pruning), split over
    `workers` processes by the first `prefix_bits` candidates; the evaluator settings of `evaluator` are reproduced in
    every worker.  Rows are returned in increasing integer code (bit k = candidate k), independent of `workers`."""
    n = inst.n_candidate
    nf = count_feasible(inst.cand_q, inst.budget)
    if nf > max_feasible:
        raise ValueError(f"{nf} feasible portfolios > max_feasible {max_feasible}")
    ev = evaluator or Evaluator(inst)
    ev_kw = {"alpha": ev.alpha, "engine": ev.engine, "network_min_arcs": ev.network_min_arcs, "r_stage3": ev.r_stage3}
    t0 = time.perf_counter()
    pb = min(prefix_bits, n)
    prefixes = list(range(1 << pb))
    workers = max(1, int(workers))
    jobs = [(inst, ev_kw, pb, prefixes[w::workers]) for w in range(workers)]
    if workers == 1:
        parts = [_enum_chunk(jobs[0], in_process=True)]
    else:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=workers) as ex:
            parts = list(ex.map(_enum_chunk, jobs))
    codes = np.array([c for p in parts for c in p[0]], dtype=np.int64)
    F = np.array([f for p in parts for f in p[1]], dtype=float).reshape(-1, 4)
    o = np.argsort(codes, kind="stable")
    codes, F = codes[o], F[o]
    Y = ((codes[:, None] >> np.arange(n)[None, :]) & 1).astype(np.int8)
    from .metrics import nondominated_mask
    return {"method": "complete_enumeration_common_evaluator", "n_candidates": n,
            "n_feasible_portfolios": int(len(Y)), "n_feasible_counted": nf, "Y": Y, "F": F,
            "pareto_mask": nondominated_mask(F), "pareto_mask_UQ": nondominated_mask(F[:, [0, 3]]),
            "all_evaluations_optimal_and_feasible": bool(all(p[2] for p in parts)) and len(Y) == nf,
            "seconds": time.perf_counter() - t0, "workers": workers, "order": "feasible-only DFS, rows by integer code"}


def enumerate_reference(inst: ProblemInstance, *, evaluator: Evaluator | None = None,
                        max_candidates: int = 22) -> dict:
    """Evaluate every budget-feasible portfolio; return all vectors + Pareto set."""
    n = inst.n_candidate
    if n > max_candidates:
        raise ValueError(f"enumeration limited to {max_candidates} candidates (got {n}); use enumerate_feasible")
    ev = evaluator or Evaluator(inst)
    t0 = time.perf_counter()
    q = inst.cand_q
    Y, F, audits_ok = [], [], True
    # Gray-code order: consecutive portfolios differ in one bit -> maximal block-cache reuse
    for g in range(1 << n):
        code = g ^ (g >> 1)
        y = np.array([(code >> k) & 1 for k in range(n)], dtype=np.int8)
        if float(q @ y) > inst.budget * (1 + 1e-12) + 1e-9:
            continue
        e = ev.evaluate(y)
        if not e.feasible:
            audits_ok = False
            continue
        Y.append(y)
        F.append(e.objectives())
    Y = np.array(Y)
    F = np.array(F)
    from .metrics import nondominated_mask
    nd = nondominated_mask(F)
    nd_uq = nondominated_mask(F[:, [0, 3]])
    return {"method": "complete_enumeration_common_evaluator", "n_candidates": n,
            "n_feasible_portfolios": int(len(Y)), "Y": Y, "F": F, "pareto_mask": nd,
            "pareto_mask_UQ": nd_uq, "all_evaluations_optimal_and_feasible": audits_ok,
            "seconds": time.perf_counter() - t0}


def payoff_matrix(inst: ProblemInstance, enum: dict, *, time_limit: float | None = 600.0,
                  evaluator: Evaluator | None = None) -> dict:
    """Payoff table: row = objective minimised (lexicographic tie-break on the
    remaining objectives in U, C, R, Q order); columns = all objective values."""
    names = ["U", "C", "R", "Q"]
    F, Y = enum["F"], enum["Y"]
    rows, sources = [], []
    for k, name in enumerate(names):
        order = [k] + [i for i in range(4) if i != k]
        idx = np.lexsort(tuple(F[:, i] for i in reversed(order)))[0]
        rows.append(F[idx].tolist())
        sources.append({"objective": name, "method": "enumeration", "y": Y[idx].astype(int).tolist()})
    milp_u = lex_milp(inst, time_limit=time_limit, order=("U", "Q", "C"), evaluator=evaluator)
    agree = milp_u.U is not None and abs(milp_u.U - rows[0][0]) <= 1e-6 * max(1.0, abs(rows[0][0]))
    return {"objectives": names, "matrix": rows, "sources": sources,
            "milp_U_check": milp_u.to_dict(), "milp_U_agrees_with_enumeration": bool(agree),
            "ideal": np.min(F, axis=0).tolist(), "nadir_pareto": np.max(F[enum["pareto_mask"]], axis=0).tolist()}
