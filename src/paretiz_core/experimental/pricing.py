"""Exact two-stage arc pricing for the lexicographic allocation (Ek D negative result; see README.md).

Not used by any run path.  Requires a quantized instance (integer network data).
"""

from __future__ import annotations

import numpy as np


def _mcf(tails, heads, caps, costs, sup):
    from ortools.graph.python import min_cost_flow

    m = min_cost_flow.SimpleMinCostFlow()
    m.add_arcs_with_capacity_and_unit_cost(tails.astype(np.int32), heads.astype(np.int32), caps, costs)
    m.set_nodes_supplies(np.arange(len(sup), dtype=np.int32), sup)
    st = m.solve()
    if st != m.OPTIMAL:
        raise RuntimeError(f"min-cost flow status {st}")
    return np.asarray(m.flows(np.arange(len(tails), dtype=np.int32)), np.int64)


def _potentials(tails, heads, caps, costs, f, n):
    """Shortest distances from a virtual root (0 to every node) in the residual graph: rc >= 0 on residual arcs."""
    fw, bw = f < caps, f > 0
    u = np.concatenate([tails[fw], heads[bw]])
    v = np.concatenate([heads[fw], tails[bw]])
    w = np.concatenate([costs[fw], -costs[bw]])
    dist = np.zeros(n, np.int64)
    for _ in range(n + 1):
        cand = dist[u] + w
        better = cand < dist[v]
        if not better.any():
            return dist
        nxt = dist.copy()
        np.minimum.at(nxt, v[better], cand[better])
        dist = nxt
    raise RuntimeError("negative cycle: flow not optimal")


def _knearest(li, C, k):
    if len(C) == 0:
        return np.zeros(0, bool)
    order = np.lexsort((C, li))
    first = np.r_[0, np.flatnonzero(np.diff(li[order])) + 1]
    rank = np.arange(len(order)) - np.repeat(first, np.diff(np.r_[first, len(order)]))
    sel = np.zeros(len(C), bool)
    sel[order[rank < k]] = True
    return sel


def lex_pricing(inst, y, k: int = 4, pool: dict | None = None) -> dict:
    """Integer U (W*D units), total cost (C*D units) and served F (D units) of the lexicographic optimum."""
    q = inst.meta["quantization"]
    nd, nf = inst.n_demand, inst.n_facility
    T = nd + nf
    D = np.round(inst.d / q["demand_res"]).astype(np.int64)
    W = np.round(inst.w / q["weight_res"]).astype(np.int64)
    cap = inst.capacities(np.asarray(y, bool))
    act = cap[inst.arc_j] > 0
    gid = np.flatnonzero(act)
    li, lj = inst.arc_i[act], inst.arc_j[act]
    C = np.round(inst.arc_c[act] / q["cost_res"]).astype(np.int64)
    K = np.round(cap / q["demand_res"]).astype(np.int64)
    na = len(C)
    tails = np.concatenate([li, np.arange(nd), nd + np.arange(nf)])
    heads = np.concatenate([nd + lj, np.full(nd, T), np.full(nf, T)])
    caps = np.concatenate([D[li], D, K])
    sup = np.zeros(T + 1, np.int64)
    sup[:nd] = D
    sup[T] = -D.sum()
    pool = pool if pool is not None else {}
    rounds = [0, 0]
    # stage 1: max weighted service == min sum W u
    cost1 = np.concatenate([np.zeros(na, np.int64), W, np.zeros(nf, np.int64)])
    sel = np.concatenate([_knearest(li, C, k), np.ones(nd + nf, bool)])
    if "p1" in pool:
        sel[:na] |= pool["p1"][gid]
    while True:
        rounds[0] += 1
        idx = np.flatnonzero(sel)
        f = _mcf(tails[idx], heads[idx], caps[idx], cost1[idx], sup)
        pi = _potentials(tails[idx], heads[idx], caps[idx], cost1[idx], f, T + 1)
        rc = cost1 + pi[tails] - pi[heads]
        neg = (~sel) & (rc < 0)
        if not neg.any():
            break
        sel |= neg
    flow1 = np.zeros(len(tails), np.int64)
    flow1[idx] = f
    p1 = pool.get("p1", np.zeros(inst.n_arc, bool))
    p1[gid[sel[:na]]] = True
    pool["p1"] = p1
    # stage 2 on the U-optimal face (complementary slackness with the certified stage-1 dual)
    full, zero = rc < 0, rc > 0
    free = ~(full | zero)
    sup2 = sup.copy()
    np.subtract.at(sup2, tails[full], caps[full])
    np.add.at(sup2, heads[full], caps[full])
    cost2 = np.concatenate([C, np.zeros(nd + nf, np.int64)])
    sel2 = free & (np.concatenate([_knearest(li, C, k), np.ones(nd + nf, bool)]) | (flow1 > 0))
    if "p2" in pool:
        sel2[:na] |= free[:na] & pool["p2"][gid]
    while True:
        rounds[1] += 1
        idx2 = np.flatnonzero(sel2)
        f2 = _mcf(tails[idx2], heads[idx2], caps[idx2], cost2[idx2], sup2)
        pi2 = _potentials(tails[idx2], heads[idx2], caps[idx2], cost2[idx2], f2, T + 1)
        rc2 = cost2 + pi2[tails] - pi2[heads]
        neg2 = free & (~sel2) & (rc2 < 0)
        if not neg2.any():
            break
        sel2 |= neg2
    p2 = pool.get("p2", np.zeros(inst.n_arc, bool))
    p2[gid[sel2[:na]]] = True
    pool["p2"] = p2
    flow = np.zeros(len(tails), np.int64)
    flow[idx2] = f2
    flow[full] += caps[full]
    return {"U_int": int(np.dot(W, flow[na:na + nd])), "C_int": int(np.dot(C, flow[:na])), "F_int": int(flow[:na].sum()),
            "rounds": rounds, "restricted_arcs": [int(sel[:na].sum()), int(sel2[:na].sum())], "arcs": na}
