"""The common evaluation policy (one code path for NSGA-II, exact references,
baselines and the platform).

Policy (resolves final_runner_spec section 5 inconsistency)
-----------------------------------------------------------
For a portfolio ``y`` the allocation is the **lexicographic** optimum

    stage 1:  U*(y) = min  sum_i w_i u_i
    stage 2:  C*(y) = min  sum_(i,j) c_ij a_ij   s.t.  sum_i w_i u_i <= U*(y) (+ tol)

subject to the spec section 3 constraints (conservation, existing capacity,
activated candidate capacity, linking, accessibility).  Then

    R(y) = CVaR_alpha of the access cost of *assigned* demand (flow weighted,
           alpha pre-declared, default 0.90), computed from the stage-2 allocation
    Q(y) = sum_k q_k y_k                              (relative proxy cost)

The weighted ``U + C`` scalar of the old exact reference is retired: it is not
equivalent to the lexicographic policy (a weighted scalar can leave
vulnerability-weighted demand unmet whenever serving it costs more than its
weight), and fixing a "large enough" weight is numerically unsafe when
vulnerability weights differ by small amounts.  Every exact reference in
:mod:`paretiz_core.exact` therefore calls *this* policy (or its literal MILP
transcription, which tests prove equal).

Stage 2 minimises total cost; C-bar is then exactly minimised too.  Let x, x'
be two U-optimal allocations.  A conformal decomposition of x' - x into
paths/cycles in x's residual network has, besides cycles and demand-to-demand
swap paths (both leave served demand F unchanged), only augmenting or
de-augmenting paths, which change U by -w_i*delta or +w_i*delta.  Each component
is feasible from x, so U-optimality forbids negative ones; the components sum to
U(x') - U(x) = 0, so all are zero -- impossible for (de)augmenting paths when
w_i > 0.  Hence F is invariant on the U-optimal face and min sum c a = F * min C-bar
(no Charnes--Cooper program needed).  Stage 3 then holds U, sum c a and F.

Exact speed-ups (all equivalence-preserving, proofs inline)
-----------------------------------------------------------
1. Elimination of ``u``: ``u_i = d_i - sum_j a_ij`` so conservation becomes a
   ``<= d_i`` row; ``0 <= u_i <= d_i`` is preserved exactly.
2. Linking ``a_ij <= d_i y_j`` for create sites is implied: a create site has
   zero base capacity, so with ``y_j = 0`` its capacity row forces all its flows
   to zero; with ``y_j = 1`` the bound is implied by the conservation row.
   Upgrades add capacity to the same physical park (spec section 3), so the
   capacity row is the complete description.
3. Block decomposition: the transportation LP is block-diagonal over connected
   components of the bipartite demand--facility access graph.  Stage 1 is a sum
   of independent minima.  In stage 2, ``sum_k U_k <= sum_k U_k*`` with
   ``U_k >= U_k*`` forces ``U_k = U_k*`` for every block, so stage 2 also
   separates.  Hence the lexicographic optimum is the union of per-block
   lexicographic optima.
4. Memoisation: a block's result depends only on the candidates inside it, so
   it is cached under (block, selected-candidate subset).  NSGA-II offspring
   differ from parents in few bits, so most blocks are cache hits.
5. Closed-form blocks: one-facility and one-demand blocks are solved exactly by
   sorting (fractional-knapsack argument: with a single capacity row, serving in
   descending ``w`` then ascending ``c`` is optimal for both stages).
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
import math
import time
from typing import Any

import numpy as np
from scipy.sparse import csr_matrix, csc_matrix
from scipy.sparse.csgraph import connected_components

from .contract import ProblemInstance

DEFAULT_ALPHA = 0.90
FLOW_EPS = 1e-9
TOL = 1e-6
POLICY_NAME = "lexicographic_U_then_Ctotal_then_minCVaR__Cbar_reported__v2"


@dataclass(frozen=True)
class Evaluation:
    U: float
    C: float          # C-bar: mean network cost per served person (decision 2026-11-12)
    R: float          # CVaR_alpha after the min-CVaR third stage (exact iff R_exact)
    Q: float
    served: float
    total_demand: float
    budget_ok: bool
    feasible: bool
    status: str
    max_conservation_violation: float
    max_capacity_violation: float
    var_alpha: float
    seconds: float
    blocks_solved: int
    blocks_cached: int
    C_total: float = 0.0          # sum c a (the stage-2 linear objective)
    R_exact: bool = True          # False when a network-engine block's face was not searched
    R_stage2: float = 0.0         # CVaR of the stage-2 allocation (upper bound on R)
    stage3_lps: int = 0

    def objectives(self) -> np.ndarray:
        return np.array([self.U, self.C, self.R, self.Q], dtype=float)


@dataclass
class _Block:
    demand: np.ndarray        # global demand indices
    facility: np.ndarray      # global facility indices
    arcs: np.ndarray          # global arc indices
    cands: np.ndarray         # global candidate indices touching this block
    # local structures
    arc_li: np.ndarray = field(default=None)  # local demand index per arc
    arc_lj: np.ndarray = field(default=None)  # local facility index per arc


@dataclass
class _BlockResult:
    U: float
    C: float
    served: float
    flows: np.ndarray       # flow per block arc (len = len(block.arcs)), float32-compressible
    status: str
    cons_viol: float
    cap_viol: float
    engine: str = "lp"      # lp | greedy | network | empty
    S1: float = 0.0         # sum w a (held in stage 2/3)


class Evaluator:
    """Deterministic evaluator for :class:`ProblemInstance` portfolios."""

    def __init__(self, inst: ProblemInstance, *, alpha: float = DEFAULT_ALPHA,
                 cache_size: int = 200_000, keep_flows: bool = True, engine: str = "auto",
                 cache_bytes: int | None = None,
                 network_min_arcs: int = 5_000, r_stage3: bool = True):
        if not 0.0 < alpha < 1.0:
            raise ValueError("alpha must be in (0, 1)")
        if engine not in ("auto", "highs", "network"):
            raise ValueError("engine must be auto, highs or network")
        q = (inst.meta or {}).get("quantization")
        if engine == "network" and not q:
            raise ValueError("network engine requires a quantized instance (contract.quantize_instance)")
        self.engine = engine
        self.quant = q
        self.network_min_arcs = int(network_min_arcs)
        # Served demand F is invariant over U-optimal allocations iff every
        # reachable demand has w > 0 (conformal-decomposition argument, see
        # stage-2 note); then min sum c a == min C-bar on that face, so stage 2
        # needs no linear-fractional program.  Enforce the premise.
        reach = np.zeros(inst.n_demand, dtype=bool)
        reach[inst.arc_i] = True
        if np.any(inst.w[reach] <= 0):
            raise ValueError("evaluation policy requires w > 0 for every reachable demand node")
        self.inst = inst
        self.r_stage3 = bool(r_stage3)
        self._eval_cache: OrderedDict[bytes, tuple] = OrderedDict()
        self._M_hint: dict = {}
        self.alpha = float(alpha)
        self.keep_flows = keep_flows
        self.cache_size = int(cache_size)
        # Byte budget shared by both caches (Ek F): the giant component's flow vector is MBs, so an
        # entry-count limit alone let workers grow without bound.  Default 512 MB or PARETIZ_CACHE_MB.
        import os as _os
        self.cache_bytes = int(cache_bytes if cache_bytes is not None
                               else float(_os.environ.get("PARETIZ_CACHE_MB", "512")) * 1024 ** 2)
        self._bytes = 0
        self._cache: OrderedDict[tuple, _BlockResult] = OrderedDict()
        self.stats = {"evaluations": 0, "blocks_solved": 0, "blocks_cached": 0, "lp_solves": 0,
                      "network_solves": 0, "network_M_escalations": 0, "stage3_lps": 0, "seconds": 0.0}
        self._build_blocks()

    # ------------------------------------------------------------------ setup
    def _build_blocks(self) -> None:
        inst = self.inst
        nd, nf = inst.n_demand, inst.n_facility
        n = nd + nf
        if inst.n_arc:
            g = csr_matrix((np.ones(inst.n_arc), (inst.arc_i, nd + inst.arc_j)), shape=(n, n))
            _, labels = connected_components(g, directed=False)
        else:
            labels = np.arange(n)
        dem_lab, fac_lab = labels[:nd], labels[nd:]
        has_arc_d = np.zeros(nd, dtype=bool)
        has_arc_d[inst.arc_i] = True
        # isolated demand: always fully unmet
        self.isolated_U = _fdot(inst.w[~has_arc_d], inst.d[~has_arc_d])
        self.isolated_demand = math.fsum(inst.d[~has_arc_d].tolist())
        arc_lab = dem_lab[inst.arc_i] if inst.n_arc else np.zeros(0, dtype=np.int64)
        uniq = np.unique(arc_lab)
        remap = {lab: b for b, lab in enumerate(uniq.tolist())}
        n_blocks = len(uniq)
        # group indices by block (stable)
        def group(lab_array: np.ndarray, mask: np.ndarray | None = None) -> list[np.ndarray]:
            idx = np.arange(len(lab_array)) if mask is None else np.flatnonzero(mask)
            labs = lab_array[idx]
            ok = np.isin(labs, uniq)
            idx, labs = idx[ok], labs[ok]
            bids = np.fromiter((remap[x] for x in labs.tolist()), dtype=np.int64, count=len(labs))
            order = np.argsort(bids, kind="stable")
            idx, bids = idx[order], bids[order]
            cuts = np.searchsorted(bids, np.arange(n_blocks + 1))
            return [idx[cuts[b]:cuts[b + 1]] for b in range(n_blocks)]

        dem_groups = group(dem_lab, has_arc_d)
        fac_groups = group(fac_lab)
        arc_groups = group(arc_lab)
        cand_lab = fac_lab[inst.cand_fac] if inst.n_candidate else np.zeros(0, dtype=np.int64)
        cand_groups = group(cand_lab)
        self.blocks: list[_Block] = []
        for b in range(n_blocks):
            blk = _Block(dem_groups[b], fac_groups[b], arc_groups[b], cand_groups[b])
            dpos = {g: l for l, g in enumerate(blk.demand.tolist())}
            fpos = {g: l for l, g in enumerate(blk.facility.tolist())}
            blk.arc_li = np.fromiter((dpos[x] for x in inst.arc_i[blk.arcs].tolist()), dtype=np.int64, count=len(blk.arcs))
            blk.arc_lj = np.fromiter((fpos[x] for x in inst.arc_j[blk.arcs].tolist()), dtype=np.int64, count=len(blk.arcs))
            self.blocks.append(blk)
        # candidate -> block map (candidates whose site has no arcs are inert: no block)
        self.cand_block = -np.ones(inst.n_candidate, dtype=np.int64)
        for b, blk in enumerate(self.blocks):
            self.cand_block[blk.cands] = b
        self.inert_candidates = np.flatnonzero(self.cand_block < 0)

    def block_summary(self) -> dict:
        sizes = np.array([len(b.arcs) for b in self.blocks]) if self.blocks else np.zeros(1)
        cands = np.array([len(b.cands) for b in self.blocks]) if self.blocks else np.zeros(1)
        return {
            "n_blocks": len(self.blocks),
            "largest_block_arcs": int(sizes.max()),
            "largest_block_demand": int(max((len(b.demand) for b in self.blocks), default=0)),
            "blocks_with_candidates": int((cands > 0).sum()),
            "median_block_arcs": float(np.median(sizes)),
            "isolated_demand": self.isolated_demand,
            "inert_candidates": int(len(self.inert_candidates)),
        }

    # -------------------------------------------------------------- evaluate
    def evaluate(self, y: np.ndarray) -> Evaluation:
        t0 = time.perf_counter()
        inst = self.inst
        y = np.asarray(y)
        if y.shape != (inst.n_candidate,):
            raise ValueError(f"portfolio must have shape ({inst.n_candidate},)")
        if not np.all((y == 0) | (y == 1)):
            raise ValueError("portfolio must be binary (spec: binary activation)")
        y = y.astype(bool)
        ykey = self._ykey(y)
        hit = self._eval_cache.get(ykey)
        if hit is not None:
            self._eval_cache.move_to_end(ykey)
            self.stats["evaluations"] += 1
            return hit[0]
        cap = inst.capacities(y)
        U = self.isolated_U
        served = 0.0
        cons_v = cap_v = 0.0
        solved = cached = 0
        status = "optimal"
        results = []
        for b, blk in enumerate(self.blocks):
            key = (b, y[blk.cands].tobytes()) if len(blk.cands) else (b, b"")
            res = self._cache.get(key)
            if res is None:
                res = self._solve_block(blk, cap[blk.facility])
                solved += 1
                self._cache[key] = res
                self._bytes += _nbytes_block(res)
                self._trim()
            else:
                cached += 1
                self._cache.move_to_end(key)
            results.append(res)
            U += res.U
            served += res.served
            cons_v = max(cons_v, res.cons_viol)
            cap_v = max(cap_v, res.cap_viol)
            if res.status != "optimal":
                status = res.status
        flows2 = [r.flows for r in results]
        R2, var2 = self._cvar_of(flows2)
        has_net = any(r.engine == "network" and r.served > FLOW_EPS for r in results)
        if self.r_stage3 and served > FLOW_EPS and status == "optimal":
            flows3, R, var, exact, nlp = self._stage3(results, cap, R2, var2)
        else:
            flows3, R, var, nlp = flows2, R2, var2, 0
            exact = (served <= FLOW_EPS) or (self.r_stage3 is False and False)
        C_total = math.fsum(_fdot(inst.arc_c[blk.arcs], f) for blk, f in zip(self.blocks, flows3))
        C_bar = C_total / served if served > FLOW_EPS else 0.0
        Q = inst.portfolio_cost(y)
        budget_ok = Q <= inst.budget * (1 + 1e-12) + 1e-9
        feas = budget_ok and status == "optimal" and cons_v <= TOL * max(1.0, inst.d.max(initial=1.0)) and cap_v <= TOL * max(1.0, cap.max(initial=1.0))
        dt = time.perf_counter() - t0
        self.stats["evaluations"] += 1
        self.stats["blocks_solved"] += solved
        self.stats["blocks_cached"] += cached
        self.stats["stage3_lps"] += nlp
        self.stats["seconds"] += dt
        ev = Evaluation(U=float(U), C=float(C_bar), R=float(R), Q=float(Q), served=float(served),
                        total_demand=math.fsum(inst.d.tolist()), budget_ok=bool(budget_ok), feasible=bool(feas),
                        status=status, max_conservation_violation=float(cons_v), max_capacity_violation=float(cap_v),
                        var_alpha=float(var), seconds=dt, blocks_solved=solved, blocks_cached=cached,
                        C_total=C_total, R_exact=bool(exact and not (has_net and not self.r_stage3)),
                        R_stage2=float(R2), stage3_lps=int(nlp))
        if self.keep_flows:
            entry = (ev, [np.asarray(f, dtype=np.float64) for f in flows3])
            self._eval_cache[ykey] = entry
            self._bytes += _nbytes_eval(entry)
        else:
            self._eval_cache[ykey] = (ev, None)
            self._bytes += 256
        self._last_flows = (ykey, flows3)
        self._trim()
        return ev

    def _trim(self):
        """Evict least-recently-used entries until both caches fit the byte budget and count limit."""
        while self._bytes > self.cache_bytes and (self._eval_cache or self._cache):
            if self._eval_cache:                      # full-portfolio flow copies go first
                _, ent = self._eval_cache.popitem(last=False)
                self._bytes -= _nbytes_eval(ent)
            else:
                _, res = self._cache.popitem(last=False)
                self._bytes -= _nbytes_block(res)
        while len(self._cache) > self.cache_size:
            _, res = self._cache.popitem(last=False)
            self._bytes -= _nbytes_block(res)

    def clear_caches(self):
        self._cache.clear()
        self._eval_cache.clear()
        self._bytes = 0
        self._last_flows = (None, None)

    def cache_report(self) -> dict:
        return {"bytes": int(self._bytes), "budget": int(self.cache_bytes), "block_entries": len(self._cache),
                "eval_entries": len(self._eval_cache)}

    @staticmethod
    def _ykey(y: np.ndarray) -> bytes:
        return np.packbits(np.asarray(y, dtype=bool)).tobytes() + len(y).to_bytes(4, "little")

    # ------------------------------------------------------ R: third stage
    def _cvar_of(self, flows_by_block):
        cs, fs = [], []
        for blk, f in zip(self.blocks, flows_by_block):
            pos = f > FLOW_EPS
            if np.any(pos):
                cs.append(self.inst.arc_c[blk.arcs[pos]])
                fs.append(f[pos])
        if not cs:
            return 0.0, 0.0
        return cvar(np.concatenate(cs), np.concatenate(fs), self.alpha)

    def _stage3(self, results, cap, R2, var2):
        """min CVaR_alpha over the (U, C_total, F)-optimal face: exact global optimum.

        CVaR(a) = min_eta [eta + sum a (c - eta)^+ / K] with K = (1 - alpha) F
        (F = served demand, held), so min_a CVaR(a) = min_eta phi(eta),
        phi(eta) = eta + h(eta)/K, h(eta) = min_{a in face} sum a (c - eta)^+
        (one LP per eta, separable over blocks).  CVaR is concave in the flow
        masses, so this is not a single LP; but the minimising eta is a VaR,
        i.e. one of the arc costs, and h is non-increasing, hence
        phi >= B[lo] + h(B[hi])/K on [B[lo], B[hi]] -- an exact branch-and-bound
        over the sorted distinct arc costs B.  phi >= eta prunes every
        eta >= incumbent.  Network-engine blocks keep their stage-2 allocation
        (h_b evaluated on it); R is then flagged as an upper bound (R_exact=False).
        """
        inst = self.inst
        F = sum(r.served for r in results)
        K = (1.0 - self.alpha) * F
        faces = []
        exact = True
        for blk, r in zip(self.blocks, results):
            if r.served <= FLOW_EPS:
                faces.append(None)
            elif r.engine == "network":
                exact = False
                faces.append(("fixed", r.flows))
            else:
                faces.append(("lp", self._face_lp(blk, cap[blk.facility], r)))
        bps = []
        for blk, fc, r in zip(self.blocks, faces, results):
            if fc is None:
                continue
            bps.append(inst.arc_c[blk.arcs[r.flows > FLOW_EPS]] if fc[0] == "fixed" else fc[1]["c"])
        B = np.unique(np.concatenate(bps)) if bps else np.zeros(0)
        nlp = [0]
        hcache: dict = {}

        def h(k):
            if k in hcache:
                return hcache[k][0]
            eta = float(B[k])
            tot, sols = 0.0, []
            for blk, fc in zip(self.blocks, faces):
                if fc is None:
                    sols.append(None)
                elif fc[0] == "fixed":
                    tot += float(np.dot(fc[1], np.maximum(inst.arc_c[blk.arcs] - eta, 0.0)))
                    sols.append(fc[1])
                else:
                    val, x = self._face_solve(fc[1], eta)
                    nlp[0] += 1
                    tot += val
                    sols.append(x)
            hcache[k] = (tot, sols)
            return tot

        rel = lambda v: 1e-9 * max(1.0, abs(v))
        best_v, best_k = R2, None
        k0 = int(np.searchsorted(B, var2))
        if 0 <= k0 < len(B):
            v = B[k0] + h(k0) / K
            if v < best_v - rel(best_v):
                best_v, best_k = v, k0
        hi0 = min(int(np.searchsorted(B, best_v, side="left")) - 1, len(B) - 1)
        stack = [(0, hi0)]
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
        if best_k is None:
            return [r.flows for r in results], R2, var2, exact, nlp[0]
        flows3 = []
        for blk, r, fc, x in zip(self.blocks, results, faces, hcache[best_k][1]):
            if fc is None or fc[0] == "fixed":
                flows3.append(r.flows)
            else:
                f = np.zeros(len(blk.arcs))
                f[fc[1]["active"]] = x
                flows3.append(f)
        R3, var3 = self._cvar_of(flows3)
        if R3 > R2:  # numerical guard: never worse than the stage-2 allocation
            return [r.flows for r in results], R2, var2, exact, nlp[0]
        return flows3, R3, var3, exact, nlp[0]

    def _face_lp(self, blk, cap_local, r):
        """HiGHS model of a block's (U, C_total, F)-optimal face; objective set per eta."""
        import highspy

        inst = self.inst
        d = inst.d[blk.demand]
        w = inst.w[blk.demand]
        active = np.flatnonzero(cap_local[blk.arc_lj] > 0)
        li, lj = blk.arc_li[active], blk.arc_lj[active]
        c = inst.arc_c[blk.arcs[active]]
        na, nd, nf = len(active), len(d), len(cap_local)
        wa = w[li]
        f2 = r.flows[active]
        S1, C2, F2 = float(np.dot(wa, f2)), float(np.dot(c, f2)), float(f2.sum())
        rows = np.concatenate([li, nd + lj, np.full(na, nd + nf), np.full(na, nd + nf + 1), np.full(na, nd + nf + 2)])
        cols = np.tile(np.arange(na), 5)
        vals = np.concatenate([np.ones(2 * na), wa, c, np.ones(na)])
        A = csc_matrix((vals, (rows, cols)), shape=(nd + nf + 3, na))
        t = lambda v: max(1e-9, 1e-10 * abs(v))  # face holds; HiGHS primal tolerance (1e-7) is the effective slack
        h = highspy.Highs()
        h.setOptionValue("output_flag", False)
        h.setOptionValue("threads", 1)
        h.setOptionValue("random_seed", 0)
        h.setOptionValue("solver", "simplex")
        inf = highspy.kHighsInf
        lp = highspy.HighsLp()
        lp.num_col_, lp.num_row_ = na, nd + nf + 3
        lp.col_cost_ = np.zeros(na)
        lp.col_lower_ = np.zeros(na)
        lp.col_upper_ = np.full(na, inf)
        lp.row_lower_ = np.concatenate([np.full(nd + nf, -inf), [S1 - t(S1), -inf, F2 - t(F2)]])
        lp.row_upper_ = np.concatenate([d, cap_local, [inf, C2 + t(C2), F2 + t(F2)]])
        lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
        lp.a_matrix_.start_ = A.indptr.astype(np.int32)
        lp.a_matrix_.index_ = A.indices.astype(np.int32)
        lp.a_matrix_.value_ = A.data
        lp.a_matrix_.num_col_, lp.a_matrix_.num_row_ = na, nd + nf + 3
        h.passModel(lp)
        return {"h": h, "c": c, "active": active, "na": na, "f2": f2}

    def _face_solve(self, face, eta):
        import highspy

        h, c, na = face["h"], face["c"], face["na"]
        h.changeColsCost(na, np.arange(na, dtype=np.int32), np.maximum(c - eta, 0.0))
        h.run()
        self.stats["lp_solves"] += 1
        if h.getModelStatus() != highspy.HighsModelStatus.kOptimal:
            f = face["f2"]  # stage-2 point is feasible: a valid (upper) value, never a false bound
            return float(np.dot(f, np.maximum(c - eta, 0.0))), f
        x = np.maximum(np.asarray(h.getSolution().col_value), 0.0)
        x[x < FLOW_EPS] = 0.0
        return float(np.dot(x, np.maximum(c - eta, 0.0))), x

    def allocation(self, y: np.ndarray) -> dict[str, np.ndarray]:
        """Arc flows (after stage 3) and unmet demand of the policy allocation for ``y``."""
        inst = self.inst
        y = np.asarray(y).astype(bool)
        cap = inst.capacities(y)
        self.evaluate(y.astype(np.int8))
        k = self._ykey(y)
        hit = self._eval_cache.get(k)
        if hit is not None and hit[1] is not None:
            fl = hit[1]
        elif getattr(self, "_last_flows", (None,))[0] == k:
            fl = self._last_flows[1]
        else:  # evicted by the byte budget: recompute without the evaluation cache
            self._eval_cache.pop(k, None)
            self.evaluate(y.astype(np.int8))
            fl = self._last_flows[1]
        flows = np.zeros(inst.n_arc)
        for blk, f in zip(self.blocks, fl):
            flows[blk.arcs] = f
        assigned = np.bincount(inst.arc_i, weights=flows, minlength=inst.n_demand)
        load = np.bincount(inst.arc_j, weights=flows, minlength=inst.n_facility)
        return {"flow": flows, "unmet": np.maximum(inst.d - assigned, 0.0), "assigned": assigned,
                "facility_load": load, "capacity": cap}

    def audit(self, y: np.ndarray) -> dict[str, Any]:
        """Independent full constraint audit of the allocation (spec section 6/7)."""
        inst = self.inst
        y = np.asarray(y)
        alloc = self.allocation(y)
        flow = alloc["flow"]
        cons = np.abs(alloc["assigned"] + alloc["unmet"] - inst.d)
        over_assign = np.maximum(alloc["assigned"] - inst.d, 0)
        over_cap = np.maximum(alloc["facility_load"] - alloc["capacity"], 0)
        inactive_flow = float(flow[alloc["capacity"][inst.arc_j] <= 0].sum())
        q = inst.portfolio_cost(y)
        tol_d = TOL * max(1.0, float(inst.d.max(initial=1.0)))
        tol_c = TOL * max(1.0, float(alloc["capacity"].max(initial=1.0)))
        checks = {
            "binary_activation": bool(np.all((y == 0) | (y == 1))),
            "demand_conservation": bool(cons.max(initial=0) <= tol_d and over_assign.max(initial=0) <= tol_d),
            "facility_capacity": bool(over_cap.max(initial=0) <= tol_c),
            "no_flow_to_inactive_facility": inactive_flow <= tol_c,
            "budget": bool(q <= inst.budget * (1 + 1e-12) + 1e-9),
            "access_threshold": bool(np.all(inst.arc_c[flow > FLOW_EPS] <= inst.access_threshold)),
            "nonnegative_flow": bool(flow.min(initial=0) >= -FLOW_EPS),
        }
        return {"passed": all(checks.values()), "checks": checks,
                "max_conservation_violation": float(cons.max(initial=0)),
                "max_capacity_violation": float(over_cap.max(initial=0)),
                "flow_to_inactive_facility": inactive_flow, "Q": q, "budget": inst.budget}

    # ---------------------------------------------------------- block solver
    def _solve_block(self, blk: _Block, cap_local: np.ndarray) -> _BlockResult:
        inst = self.inst
        d = inst.d[blk.demand]
        w = inst.w[blk.demand]
        c = inst.arc_c[blk.arcs]
        li, lj = blk.arc_li, blk.arc_lj
        flows = np.zeros(len(blk.arcs))
        active = cap_local[lj] > 0
        if not np.any(active):
            return _BlockResult(_fdot(w, d), 0.0, 0.0, flows, "optimal", 0.0, 0.0, "empty", 0.0)
        engine = "greedy"
        if len(blk.facility) == 1 or len(blk.demand) == 1:
            flows = _greedy_single(li, lj, c, d, w, cap_local, active, single_facility=len(blk.facility) == 1)
            status = "optimal"
        else:
            use_net = self.quant is not None and (self.engine == "network" or
                                                  (self.engine == "auto" and int(active.sum()) >= self.network_min_arcs))
            if use_net:
                flows, status, engine = self._lex_network(li[active], lj[active], c[active], d, w, cap_local, flows, active)
            else:
                flows, status = self._lex_lp(li[active], lj[active], c[active], d, w, cap_local, flows, active)
                engine = "lp"
        if self.quant is not None and engine in ("lp", "greedy"):
            # integral data (on the demand grid) + a vertex solution -> flows lie on the grid; snapping removes
            # solver/platform float noise so objectives are bit-identical across machines (Ek F)
            r_ = self.quant["demand_res"]
            snapped = np.round(flows / r_) * r_
            a_s = np.bincount(li, weights=snapped, minlength=len(d))
            l_s = np.bincount(lj, weights=snapped, minlength=len(cap_local))
            tol = 1e-9 * max(1.0, float(d.max(initial=1.0)))
            same = (abs(_fdot(c, snapped) - _fdot(c, flows)) <= 1e-7 * (1.0 + abs(_fdot(c, flows)))
                    and abs(_fdot(w[li], snapped) - _fdot(w[li], flows)) <= 1e-7 * (1.0 + abs(_fdot(w[li], flows))))
            if same and np.all(a_s <= d + tol) and np.all(l_s <= cap_local + tol) and snapped.min(initial=0) >= 0:
                flows = snapped   # only when the snapped vertex is feasible and objective-equal
        assigned = np.bincount(li, weights=flows, minlength=len(d))
        load = np.bincount(lj, weights=flows, minlength=len(cap_local))
        unmet = np.maximum(d - assigned, 0.0)
        cons_viol = float(np.maximum(assigned - d, 0).max(initial=0))
        cap_viol = float(np.maximum(load - cap_local, 0).max(initial=0))
        return _BlockResult(_fdot(w, unmet), _fdot(c, flows), math.fsum(assigned.tolist()),
                            flows, status, cons_viol, cap_viol, engine, _fdot(w[li], flows))

    def _lex_lp(self, li, lj, c, d, w, cap, flows_out, active):
        import highspy

        self.stats["lp_solves"] += 1
        na = len(c)
        nd, nf = len(d), len(cap)
        # rows: demand rows (nd) then facility rows (nf); columns: active arcs
        rows = np.concatenate([li, nd + lj])
        cols = np.concatenate([np.arange(na), np.arange(na)])
        A = csc_matrix((np.ones(2 * na), (rows, cols)), shape=(nd + nf, na))
        h = highspy.Highs()
        h.setOptionValue("output_flag", False)
        h.setOptionValue("threads", 1)
        h.setOptionValue("random_seed", 0)
        h.setOptionValue("solver", "simplex")
        lp = highspy.HighsLp()
        lp.num_col_ = na
        lp.num_row_ = nd + nf
        wa = w[li]
        lp.col_cost_ = -wa                      # stage 1: max sum w a  ==  min U
        lp.col_lower_ = np.zeros(na)
        lp.col_upper_ = np.full(na, highspy.kHighsInf)
        lp.row_lower_ = np.full(nd + nf, -highspy.kHighsInf)
        lp.row_upper_ = np.concatenate([d, cap])
        lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
        lp.a_matrix_.start_ = A.indptr.astype(np.int32)
        lp.a_matrix_.index_ = A.indices.astype(np.int32)
        lp.a_matrix_.value_ = A.data
        lp.a_matrix_.num_col_ = na
        lp.a_matrix_.num_row_ = nd + nf
        h.passModel(lp)
        h.run()
        if h.getModelStatus() != highspy.HighsModelStatus.kOptimal:
            return flows_out, f"stage1_{h.modelStatusToString(h.getModelStatus())}"
        x1 = np.maximum(np.asarray(h.getSolution().col_value), 0.0)
        s1 = float(np.dot(wa, x1))
        # stage 2: hold weighted service >= s1 - tol, minimise cost (warm start)
        tol = 0.0  # exact hold; HiGHS feasibility tolerance (1e-7) is the only slack
        h.addRow(s1 - tol, highspy.kHighsInf, na, np.arange(na, dtype=np.int32), wa)
        h.changeColsCost(na, np.arange(na, dtype=np.int32), c.astype(float))
        h.run()
        if h.getModelStatus() != highspy.HighsModelStatus.kOptimal:
            # Ek L (monotonicity incident): an exact hold can leave HiGHS at "Unknown" on large unquantized blocks.
            # Retry once with a 1e-9 relative hold; if stage 2 still fails, return the stage-1 optimum (U exact,
            # C not minimised) under a non-optimal status -- never a zero flow, which would report a wrong U.
            h.changeRowBounds(nd + nf, s1 - 1e-9 * max(1.0, abs(s1)), highspy.kHighsInf)
            h.run()
            if h.getModelStatus() != highspy.HighsModelStatus.kOptimal:
                st = f"stage2_{h.modelStatusToString(h.getModelStatus())}"
                x1[x1 < FLOW_EPS] = 0.0
                flows_out = flows_out.copy()
                flows_out[np.flatnonzero(active)] = x1
                return flows_out, st
        x = np.maximum(np.asarray(h.getSolution().col_value), 0.0)
        x[x < FLOW_EPS] = 0.0
        flows_out = flows_out.copy()
        flows_out[np.flatnonzero(active)] = x
        return flows_out, "optimal"


    def _lex_network(self, li, lj, c, d, w, cap, flows_out, active):
        """Exact lexicographic allocation by integer min-cost flow (OR-Tools).

        Run 1 (stage 1): unmet arcs cost W_i, service arcs cost 0 -> U* (integer).
        Run 2: service arcs cost c_ij, unmet arcs cost M*W_i.  The flow x_M
        minimises M*U + C; if U(x_M) == U* (exact integer comparison) then for
        every allocation y with U(y) = U*, C(x_M) <= C(y), i.e. x_M is the
        lexicographic optimum -- a certificate, not an assumption.  Otherwise M
        is multiplied by 16 and run 2 repeated (overflow-guarded; on overflow
        the block falls back to the HiGHS LP).
        """
        from ortools.graph.python import min_cost_flow

        q = self.quant
        D = np.round(d / q["demand_res"]).astype(np.int64)
        K = np.round(cap / q["demand_res"]).astype(np.int64)
        W = np.round(w / q["weight_res"]).astype(np.int64)
        Cc = np.round(c / q["cost_res"]).astype(np.int64)
        nd, nf, na = len(d), len(cap), len(c)
        T = nd + nf
        tails = np.concatenate([li, np.arange(nd), nd + np.arange(nf)]).astype(np.int32)
        heads = np.concatenate([nd + lj, np.full(nd, T), np.full(nf, T)]).astype(np.int32)
        caps = np.concatenate([D[li], D, K])
        sup = np.zeros(T + 1, dtype=np.int64)
        sup[:nd] = D
        sup[T] = -int(D.sum())
        nodes = np.arange(T + 1, dtype=np.int32)
        arcs = np.arange(len(tails), dtype=np.int32)

        def run(svc_cost, unmet_cost):
            self.stats["network_solves"] += 1
            m = min_cost_flow.SimpleMinCostFlow()
            m.add_arcs_with_capacity_and_unit_cost(tails, heads, caps,
                                                   np.concatenate([svc_cost, unmet_cost, np.zeros(nf, np.int64)]))
            m.set_nodes_supplies(nodes, sup)
            st = m.solve()
            if st != m.OPTIMAL:
                return None, str(st)
            return np.asarray(m.flows(arcs), dtype=np.int64), "optimal"

        f1, st = run(np.zeros(na, np.int64), W)
        if f1 is None:
            return (*self._lex_lp(li, lj, c, d, w, cap, flows_out, active), "lp")
        u_star = int(np.dot(W, f1[na:na + nd]))
        hint_key = (nd, nf)
        # No history-dependent warm start (Ek J fix): the M sequence depends only on this block's data, so the
        # weighted problem, hence OR-Tools' returned optimal allocation (and R computed from it), is a pure
        # function of the portfolio.  A hint carried over from earlier portfolios changed tie-breaking among
        # (U, C)-optimal allocations and made R evaluation-history dependent.
        M = int(Cc.max(initial=0)) + 1
        limit = 2 ** 62
        while True:
            if (M * int(W.max(initial=0)) + int(Cc.max(initial=0))) * max(int(D.sum()), 1) >= limit or                M * int(W.max(initial=0)) * (T + 2) >= limit:
                return (*self._lex_lp(li, lj, c, d, w, cap, flows_out, active), "lp")
            f2, st = run(Cc, M * W)
            if f2 is None:
                return (*self._lex_lp(li, lj, c, d, w, cap, flows_out, active), "lp")
            if int(np.dot(W, f2[na:na + nd])) == u_star:
                pass
                break
            self.stats["network_M_escalations"] += 1
            M *= 16
        flows_out = flows_out.copy()
        flows_out[np.flatnonzero(active)] = f2[:na] * q["demand_res"]
        return flows_out, "optimal", "network"


def _nbytes_block(res) -> int:
    return int(getattr(res.flows, "nbytes", 0)) + 256


def _nbytes_eval(entry) -> int:
    fl = entry[1]
    return 256 + (sum(int(f.nbytes) for f in fl) if fl is not None else 0)


def _fdot(a, b) -> float:
    """Correctly rounded dot product (math.fsum of IEEE elementwise products): the result does not depend
    on BLAS/SIMD summation order, so objectives are bit-identical across x86 and arm64 (Ek F)."""
    return math.fsum((np.asarray(a, float) * np.asarray(b, float)).tolist())


def _greedy_single(li, lj, c, d, w, cap, active, *, single_facility: bool) -> np.ndarray:
    """Exact lexicographic allocation for blocks with one capacity-coupling row.

    One facility: demands compete for one capacity; serve in descending ``w``,
    ties by ascending ``c`` (stage 2), then by index (determinism).
    One demand: one conservation row; serve from cheapest active facility first
    (stage 1 is indifferent: any service reduces U by ``w`` per unit).
    """
    flows = np.zeros(len(c))
    idx = np.flatnonzero(active)
    if single_facility:
        order = idx[np.lexsort((idx, c[idx], -w[li[idx]]))]
        remaining = float(cap[lj[idx[0]]]) if len(idx) else 0.0
        left = d.astype(float).copy()
        for a in order:
            if remaining <= 0:
                break
            take = min(left[li[a]], remaining)
            if w[li[a]] <= 0:
                take = 0.0  # zero-weight demand: U indifferent, C prefers not serving
            flows[a] = take
            left[li[a]] -= take
            remaining -= take
    else:
        order = idx[np.lexsort((idx, c[idx]))]
        remaining = float(d[0])
        if w[0] <= 0:
            return flows
        capleft = cap.astype(float).copy()
        for a in order:
            if remaining <= 0:
                break
            take = min(remaining, capleft[lj[a]])
            flows[a] = take
            capleft[lj[a]] -= take
            remaining -= take
    return flows


def cvar(costs: np.ndarray, flows: np.ndarray, alpha: float) -> tuple[float, float]:
    """Flow-weighted CVaR_alpha and VaR_alpha (Rockafellar--Uryasev, discrete).

    CVaR = VaR + E[(c - VaR)^+] / (1 - alpha), with the expectation over the
    assigned-flow distribution.  Returns (0, 0) when no demand is assigned; the
    unmet demand is reported through U, never as a zero-cost access.
    """
    total = math.fsum(np.asarray(flows, float).tolist())
    if total <= FLOW_EPS:
        return 0.0, 0.0
    order = np.argsort(costs, kind="stable")
    cs, fs = costs[order], flows[order]
    cum = np.cumsum(fs)
    k = int(np.searchsorted(cum, alpha * total - 1e-12 * total, side="left"))
    k = min(k, len(cs) - 1)
    var = float(cs[k])
    excess = _fdot(fs, np.maximum(cs - var, 0.0))
    return var + excess / ((1.0 - alpha) * total), var
