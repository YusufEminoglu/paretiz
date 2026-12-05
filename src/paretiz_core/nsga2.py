"""NSGA-II portfolio search over binary create+upgrade vectors (pymoo 0.6).

Why pymoo rather than an own implementation: pymoo's NSGA-II (Deb et al. 2002;
Blank & Deb 2020) is a published, widely cited reference implementation, so the
thesis can cite and the jury can audit the operators instead of reviewing a
bespoke GA.  Everything problem-specific -- the evaluation policy, the budget
repair, the archive, the fixed normalisation and the per-generation
diagnostics -- lives here and in :mod:`evaluator`.

Operators (recorded in every manifest)
--------------------------------------
* chromosome: ``y in {0,1}^K`` over the eligible create+upgrade pool only;
* sampling: per individual a density ``rho ~ U(0, rho_max)`` then Bernoulli(rho)
  bits (covers sparse and dense portfolios), followed by repair; the empty
  portfolio is always included;
* crossover: uniform crossover, probability 0.9;
* mutation: bit-flip, per-gene probability 1/K;
* repair: budget repair -- while ``Q(y) > B`` drop the selected candidate with
  the lowest keep-priority (``repair_kind``; the pilot chose dk_per_q).  Scores are
  compared at TIE_SIG_DIGITS significant digits and ties are broken by a seeded random
  permutation drawn once per seed (Ek L, D7; before Ek L ties were broken by candidate
  index, identically in every seed); deterministic per seed;
* constraint handling: Deb's feasibility rules (pymoo default) with
  ``g1 = Q - B`` and ``g2 = 1`` for any evaluation whose LP was not proven optimal;
* duplicates eliminated; external archive of every evaluated feasible solution,
  re-cleaned for dominance each generation (the reported per-seed set).

Randomness derives only from the explicit seed list.  No automatic single
winner is ever selected.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict, field
import time
from typing import Sequence

import numpy as np

from .contract import ProblemInstance
from .evaluator import Evaluator
from .metrics import Normalisation, hypervolume, nondominated_mask, mean_pairwise_jaccard, selection_frequency

OBJ_NAMES = ("U", "C", "R", "Q")
DEFAULT_SEEDS = tuple(20261112 + k for k in range(10))


@dataclass(frozen=True)
class NSGA2Settings:
    pop_size: int = 100
    n_gen: int = 200
    crossover: str = "uniform"
    crossover_prob: float = 0.9
    mutation: str = "bitflip"
    mutation_prob_per_gene: float | None = None   # None -> 1/K
    sampling: str = "density_bernoulli+empty"
    repair_kind: str = "dk_per_q"  # the pre-registered pilot comparison (Ek B3) chose dk_per_q; chain reads pilot.done.json
    repair_tie_break: str = "seeded_permutation"   # Ek L / D7: per-seed random order among equal keep-priorities
    sampling_rho_max: float = 0.5
    repair: str = "budget_drop_lowest_keep_priority (see repair_kind)"
    constraint_handling: str = "deb_feasibility_rules(g1=Q-B, g2=lp_not_optimal)"
    eliminate_duplicates: bool = True
    objectives: tuple[str, ...] = OBJ_NAMES
    parallelism: str = "independent seeds in <= 4 single-threaded worker processes"
    archive_max: int | None = None
    stop_window: int | None = None   # convergence stop: HV gain over the last window < stop_tol (relative)
    stop_tol: float = 1e-3
    stop_min_gen: int = 50   # None: unbounded archive (validation); int: crowding-truncated (production)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SeedResult:
    seed: int
    Y: np.ndarray
    F: np.ndarray
    hv_curve: list[float]
    feasibility_curve: list[float]
    evals_curve: list[int]
    n_evaluations: int
    feasibility_rate: float
    seconds: float
    status: str
    evaluator_stats: dict = field(default_factory=dict)


REPAIRS = ("dk_per_q", "demand_aware", "random")
TIE_SIG_DIGITS = 6   # Ek L: keep-priorities equal at 6 significant digits are ties (float noise and the 0.01-person
                     # rounding of dK must not decide the drop order)


def tie_key(scores: np.ndarray, digits: int = TIE_SIG_DIGITS) -> np.ndarray:
    """Scores rounded to `digits` significant digits (inf and 0 unchanged)."""
    s = np.asarray(scores, dtype=float)
    out = s.copy()
    f = np.isfinite(s) & (s != 0)
    e = np.floor(np.log10(np.abs(s[f])))
    out[f] = np.round(s[f] / 10.0 ** e, digits - 1) * 10.0 ** e
    return out


def tie_permutation(seed: int, K: int) -> np.ndarray:
    """Ek L / D7: rank of each candidate in a random permutation drawn once per seed from the seed's repair stream
    (np.random.default_rng(seed + 7919)), so the order among tied candidates differs between seeds but is
    reproducible for a seed (also after a resume)."""
    return np.random.default_rng(int(seed) + 7919).permutation(K)


def repair_scores(inst: ProblemInstance, kind: str) -> np.ndarray:
    """Keep-priority per candidate (higher = dropped later).

    dk_per_q      capacity gain per unit cost (Phase 1-2 rule; blind to demand)
    demand_aware  usable vulnerability-weighted capacity per unit cost:
                  min(dK_k, D_k) * (W_k / D_k) / q_k, with D_k, W_k the demand and
                  w-weighted demand that can reach site k within tau (zero if none)
    """
    q, dk = inst.cand_q, inst.cand_dk
    if kind == "dk_per_q":
        return np.where(q > 0, dk / np.maximum(q, 1e-300), np.inf)
    if kind == "demand_aware":
        D = np.bincount(inst.arc_j, weights=inst.d[inst.arc_i], minlength=inst.n_facility)[inst.cand_fac]
        W = np.bincount(inst.arc_j, weights=(inst.w * inst.d)[inst.arc_i], minlength=inst.n_facility)[inst.cand_fac]
        usable = np.where(D > 0, np.minimum(dk, D) * W / np.maximum(D, 1e-300), 0.0)
        return np.where(q > 0, usable / np.maximum(q, 1e-300), np.inf)
    raise ValueError(kind)


def budget_repair(inst: ProblemInstance, X: np.ndarray, kind: str = "dk_per_q", rng=None,
                  scores: np.ndarray | None = None, tie_rank: np.ndarray | None = None) -> np.ndarray:
    """Drop selected candidates until Q <= B (lowest keep-priority first; 'random': random order).

    Ties (equal keep-priority at TIE_SIG_DIGITS significant digits) are broken by `tie_rank` (NSGA-II passes the
    per-seed permutation of Ek L); without it by candidate index (reference / baseline uses outside the search)."""
    X = np.asarray(X, dtype=bool).copy()
    q = inst.cand_q
    if kind == "random":
        rng = rng or np.random.default_rng(0)
    else:
        s = repair_scores(inst, kind) if scores is None else scores
        secondary = np.arange(len(q)) if tie_rank is None else np.asarray(tie_rank)
        drop_order = np.lexsort((secondary, tie_key(s)))
    for r in range(len(X)):
        if kind == "random" and float(q @ X[r]) - inst.budget > 1e-9:
            drop_order = rng.permutation(len(q))
        excess = float(q @ X[r]) - inst.budget
        if excess <= 1e-9:
            continue
        for k in drop_order:
            if X[r, k]:
                X[r, k] = False
                excess -= q[k]
                if excess <= 1e-9:
                    break
    return X


def run_nsga2(inst: ProblemInstance, *, seeds: Sequence[int] = DEFAULT_SEEDS,
              settings: NSGA2Settings = NSGA2Settings(), normalisation: Normalisation,
              evaluator: Evaluator | None = None, fresh_evaluator_per_seed: bool = False,
              workers: int = 1, checkpoint_dir=None, checkpoint_every: int = 1, log=None) -> list[SeedResult]:
    """Run independent seeds (sequentially or in <= 4 worker processes).

    With ``checkpoint_dir`` every seed writes ``seed_<s>.ckpt.pkl`` every
    ``checkpoint_every`` generations (population, archive, curves, counters) and
    ``seed_<s>.status.json`` every generation; a finished seed writes
    ``seed_<s>.done.pkl``.  On restart finished seeds are loaded and unfinished
    seeds resume from their last checkpointed population (RNG re-seeded
    deterministically with seed + generation; documented in the result).
    """
    if len(set(seeds)) != len(seeds):
        raise ValueError("seeds must be distinct")
    ev0 = evaluator or Evaluator(inst)
    if workers > 1:
        from concurrent.futures import ProcessPoolExecutor
        from .runtime import configure_runtime, THREAD_CAP

        jobs = [(inst, int(sd), settings, normalisation, ev0.engine, ev0.alpha, ev0.network_min_arcs, ev0.r_stage3,
                 None if checkpoint_dir is None else str(checkpoint_dir), checkpoint_every) for sd in seeds]
        from .runtime import machine_policy
        cap = int(machine_policy().get("max_workers", THREAD_CAP))   # process count is a policy, not a thread cap
        with ProcessPoolExecutor(max_workers=min(workers, cap), initializer=configure_runtime,
                                 initargs=(1,)) as ex:
            out = list(ex.map(_one_seed, jobs))
        if log:
            for r in out:
                log(f"seed {r.seed}: {r.status}, |archive|={len(r.Y)}, evals={r.n_evaluations}, {r.seconds:.1f}s")
        return out
    results = []
    for seed in seeds:
        ev = ev0
        if fresh_evaluator_per_seed:  # honest per-seed timing: no cache carried across seeds
            ev = Evaluator(inst, alpha=ev0.alpha, engine=ev0.engine, network_min_arcs=ev0.network_min_arcs,
                           r_stage3=ev0.r_stage3)
        r = run_one_seed(inst, int(seed), settings, normalisation, ev, checkpoint_dir, checkpoint_every)
        results.append(r)
        if log:
            log(f"seed {seed}: {r.status}, |archive|={len(r.Y)}, evals={r.n_evaluations}, "
                f"hv={r.hv_curve[-1] if r.hv_curve else 0:.6f}, {r.seconds:.1f}s")
    return results


def _stable_randomized_argsort(A, method="numpy", order="ascending", random_state=None):
    """pymoo's randomized_argsort with a STABLE sort after the random permutation (D6, Ek K): numpy's quicksort is
    SIMD-specialised and orders ties differently on x86 and arm64, which made NSGA-II trajectories host-dependent.
    Tie-breaking stays random (seeded permutation); only its platform dependence is removed."""
    import numpy as _np
    P = random_state.permutation(len(A))   # random_state supplied by pymoo's default_random_state wrapper
    I = _np.argsort(A[P], kind="stable")
    I = P[I]
    if order == "descending":
        I = _np.flip(I, axis=0)
    return I


def _patch_pymoo_sorting():
    import pymoo.operators.survival.rank_and_crowding.classes as _rc
    import pymoo.util.randomized_argsort as _ra
    from pymoo.util import default_random_state
    f = default_random_state(_stable_randomized_argsort)
    _rc.randomized_argsort = f
    _ra.randomized_argsort = f


_POOL_EV = None


def atomic_write(path, data: bytes, keep_prev: bool = False):
    """Ek N: write to a temp file, fsync, then os.replace (power-cut safe). With keep_prev the current file is first
    kept as <name>.prev (the last two checkpoints survive)."""
    import os
    from pathlib import Path as _P
    path = _P(path)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    if keep_prev and path.exists():
        os.replace(path, path.with_name(path.name + ".prev"))
    os.replace(tmp, path)


def pause_requested(ck) -> bool:
    """Ek N: a controlled stop is requested by _chain/PAUSE_REQUESTED (the seed flushes its checkpoint and exits)."""
    from pathlib import Path as _P
    if ck is None:
        return False
    for d in (_P(ck), *_P(ck).parents):
        if d.name == "_chain":
            return (d / "PAUSE_REQUESTED").exists()
    return False


def load_checkpoint(ck, seed):
    """Ek N: newest checkpoint, else the previous one (a torn newest file never stops a resume)."""
    import pickle
    for name in (f"seed_{seed}.ckpt.pkl", f"seed_{seed}.ckpt.pkl.prev"):
        f = ck / name
        if f.exists():
            try:
                return pickle.loads(f.read_bytes()), name
            except Exception:
                continue
    return None, None


def _pool_init(inst, engine, alpha, nma, r3):
    global _POOL_EV
    from .runtime import configure_runtime
    configure_runtime(1)
    _POOL_EV = Evaluator(inst, alpha=alpha, engine=engine, network_min_arcs=nma, r_stage3=r3)


def _pool_eval(ys):
    out = []
    for y in ys:
        e = _POOL_EV.evaluate(np.asarray(y, np.int8))
        out.append((e.objectives(), e.Q, e.status, bool(e.feasible)))
    return out


def eval_workers_default() -> int:
    """Ek L: evaluation processes per seed (env PARETIZ_EVAL_WORKERS, else machine policy 'eval_workers', else 1)."""
    import os
    v = os.environ.get("PARETIZ_EVAL_WORKERS")
    if v:
        return max(1, int(v))
    try:
        from .runtime import machine_policy
        return max(1, int(machine_policy().get("eval_workers", 1)))
    except Exception:
        return 1


def run_one_seed(inst, seed, settings, normalisation, ev, checkpoint_dir=None, checkpoint_every=1,
                 eval_workers: int | None = None) -> SeedResult:
    import json
    import pickle
    from pathlib import Path

    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.core.problem import Problem
    from pymoo.core.repair import Repair
    from pymoo.core.sampling import Sampling
    from pymoo.operators.crossover.ux import UniformCrossover
    from pymoo.operators.mutation.bitflip import BitflipMutation

    _patch_pymoo_sorting()
    obj_idx = [OBJ_NAMES.index(o) for o in settings.objectives]
    K = inst.n_candidate
    pm = settings.mutation_prob_per_gene or (1.0 / max(K, 1))
    nsub = sub_norm(normalisation, obj_idx)
    ck = Path(checkpoint_dir) if checkpoint_dir else None
    if ck is not None:
        ck.mkdir(parents=True, exist_ok=True)
        done = ck / f"seed_{seed}.done.pkl"
        if done.exists():
            return pickle.loads(done.read_bytes())
    state = {"gen": 0, "archive_Y": np.zeros((0, K), dtype=bool), "archive_F": np.zeros((0, len(obj_idx))),
             "n_eval": 0, "n_feasible": 0, "hv": [], "evals": [], "feas": [], "elapsed": 0.0, "pop_X": None,
             "resumed_at": []}
    from .manifest import code_hashes as _ch
    code_now = _ch().get("evaluator.py")
    state["code_sha_start"] = code_now
    state["code_changes"] = []
    loaded, src_ = load_checkpoint(ck, seed) if ck is not None else (None, None)
    if loaded is not None:
        state = loaded
        state["resumed_at"].append(state["gen"])
        import hashlib as _hl
        state.setdefault("resume_log", []).append({"generation": state["gen"], "from": src_, "archive_sha256": _hl.sha256(
            np.asarray(state["archive_Y"], np.int8).tobytes() + np.asarray(state["archive_F"], float).tobytes()).hexdigest()[:16]})
        state.setdefault("code_changes", [])
        prev = state.get("code_sha_now") or state.get("code_sha_start")
        if prev != code_now:   # Ek K5: record where the evaluator code changed (prev None = unrecorded, pre-Ek K)
            state["code_changes"].append({"generation": state["gen"], "from": prev, "to": code_now})
    state["code_sha_now"] = code_now

    class _Problem(Problem):
        def __init__(self):
            super().__init__(n_var=K, n_obj=len(obj_idx), n_ieq_constr=2, xl=0, xu=1, vtype=bool)

        def _evaluate(self, X, out, *args, **kwargs):
            X = np.asarray(X, dtype=bool)
            F = np.zeros((len(X), len(obj_idx)))
            G = np.zeros((len(X), 2))
            feas = np.zeros(len(X), dtype=bool)
            if pool is not None and len(X) > 1:
                # Ek L: the population is evaluated by a per-seed spawn pool; evaluation is deterministic and
                # history-independent (D5), and rows keep their order, so the run is bit-identical to the serial one
                w_ = pool_workers
                chunks = [X[k::w_].astype(np.int8) for k in range(w_)]
                res_ = list(pool.map(_pool_eval, chunks))
                rows_ = [None] * len(X)
                for k in range(w_):
                    for j, r_ in zip(range(k, len(X), w_), res_[k]):
                        rows_[j] = r_
            else:
                rows_ = []
                for x in X:
                    e = ev.evaluate(x.astype(np.int8))
                    rows_.append((e.objectives(), e.Q, e.status, bool(e.feasible)))
            for r, (obj, Q_, st_, fe_) in enumerate(rows_):
                F[r] = obj[obj_idx]
                G[r, 0] = Q_ - inst.budget
                G[r, 1] = 0.0 if (st_ == "optimal" and fe_) else 1.0
                feas[r] = fe_
            state["n_eval"] += len(X)
            state["n_feasible"] += int(feas.sum())
            if feas.any():
                AY = np.vstack([state["archive_Y"], X[feas]])
                AF = np.vstack([state["archive_F"], F[feas]])
                m = nondominated_mask(AF)
                AY, AF = AY[m], AF[m]
                if settings.archive_max and len(AF) > settings.archive_max:
                    keep = crowding_truncate(nsub.apply(AF), settings.archive_max)
                    AY, AF = AY[keep], AF[keep]
                state["archive_Y"], state["archive_F"] = AY, AF
            out["F"] = F
            out["G"] = G

    rscores = repair_scores(inst, settings.repair_kind) if settings.repair_kind != "random" else None
    tie_rank = tie_permutation(seed, K)                 # Ek L / D7: drawn once per seed
    rrng = np.random.default_rng(seed + 7919)
    rrng.permutation(K)                                 # keep the stream aligned with tie_permutation's draw

    class _Repair(Repair):
        def _do(self, problem, X, **kwargs):
            Xb = np.asarray(X, dtype=bool)
            out = budget_repair(inst, Xb, settings.repair_kind, rng=rrng, scores=rscores, tie_rank=tie_rank)
            state["n_repair_calls"] = state.get("n_repair_calls", 0) + len(Xb)
            state["n_repaired"] = state.get("n_repaired", 0) + int((out != Xb).any(axis=1).sum())
            return out

    class _Sampling(Sampling):
        def _do(self, problem, n_samples, **kwargs):
            rng = np.random.default_rng(seed)
            rho = rng.uniform(0.0, settings.sampling_rho_max, size=(n_samples, 1))
            X = rng.random((n_samples, K)) < rho
            X[0] = False
            return X

    pool_workers = int(eval_workers if eval_workers is not None else eval_workers_default())
    pool = None
    if pool_workers > 1:
        import multiprocessing as _mp
        from concurrent.futures import ProcessPoolExecutor
        pool = ProcessPoolExecutor(max_workers=pool_workers, mp_context=_mp.get_context("spawn"), initializer=_pool_init,
                                   initargs=(inst, ev.engine, ev.alpha, ev.network_min_arcs, ev.r_stage3))
    remaining = 0 if state.get("stopped_at") else settings.n_gen - state["gen"]
    status = "completed"
    t0 = time.perf_counter()
    if remaining > 0:
        sampling = _Sampling() if state["pop_X"] is None else np.asarray(state["pop_X"], dtype=bool)
        algo = NSGA2(pop_size=settings.pop_size, sampling=sampling,
                     crossover=UniformCrossover(prob=settings.crossover_prob),
                     mutation=BitflipMutation(prob=1.0, prob_var=pm),
                     repair=_Repair(), eliminate_duplicates=settings.eliminate_duplicates)
        try:
            algo.setup(_Problem(), termination=("n_gen", remaining), seed=int(seed) + state["gen"], verbose=False)
            from .runtime import ram_guard
            while algo.has_next():
                waited, over = ram_guard()          # Ek F: pause on low free RAM; shed caches over the RSS cap
                state["ram_paused_s"] = state.get("ram_paused_s", 0.0) + waited
                if over:
                    ev.clear_caches()
                    import gc
                    gc.collect()
                algo.next()
                state["gen"] += 1
                aF = state["archive_F"]
                state["hv"].append(hypervolume(aF, nsub) if len(aF) else 0.0)
                state["evals"].append(state["n_eval"])
                state["feas"].append(state["n_feasible"] / max(state["n_eval"], 1))
                hvc = state["hv"]
                converged = bool(settings.stop_window and state["gen"] >= settings.stop_min_gen
                                 and len(hvc) > settings.stop_window
                                 and hvc[-1] - hvc[-1 - settings.stop_window] <= settings.stop_tol * max(hvc[-1], 1e-12))
                if converged:
                    state["stopped_at"] = state["gen"]
                if ck is not None:
                    el = state["elapsed"] + time.perf_counter() - t0
                    per_gen = el / max(state["gen"], 1)
                    atomic_write(ck / f"seed_{seed}.status.json", json.dumps({
                        "seed": seed, "generation": state["gen"], "n_gen": settings.n_gen,
                        "evaluations": state["n_eval"], "archive": int(len(aF)), "hv": state["hv"][-1],
                        "elapsed_s": round(el, 1), "eta_s": round(per_gen * (settings.n_gen - state["gen"]), 1),
                        "rss_gb": round(getattr(__import__("psutil").Process().memory_info(), "private",
                                                __import__("psutil").Process().memory_info().rss) / 1024 ** 3, 2),
                        "cache_mb": round(ev.cache_report()["bytes"] / 1024 ** 2, 1),
                        "resumed_at": state["resumed_at"], "code_changes": state.get("code_changes", []),
                        "resume_log": state.get("resume_log", [])}).encode("utf-8"))
                    paused = pause_requested(ck)
                    if state["gen"] % checkpoint_every == 0 or state["gen"] == settings.n_gen or converged or paused:
                        state["pop_X"] = np.asarray(algo.pop.get("X"), dtype=bool)
                        snap = dict(state)
                        snap["elapsed"] = el
                        atomic_write(ck / f"seed_{seed}.ckpt.pkl", pickle.dumps(snap), keep_prev=True)
                    if paused and not converged and state["gen"] < settings.n_gen:
                        status = "paused"   # Ek N: checkpoint flushed; no done.pkl, the next start resumes here
                        break
                if converged:
                    break
        except Exception as exc:  # visible failure state, never silently filtered
            status = f"failed:{type(exc).__name__}:{exc}"
    dt = state["elapsed"] + time.perf_counter() - t0
    Ya = state["archive_Y"].astype(np.int8)
    if status == "paused":   # Ek N: no final re-evaluation on a controlled stop
        if pool is not None:
            pool.shutdown(wait=True)
        return SeedResult(int(seed), Ya, np.zeros((len(Ya), 4)), state["hv"], state["feas"], state["evals"],
                          state["n_eval"], state["n_feasible"] / max(state["n_eval"], 1), dt, status, dict(ev.stats))
    if pool is not None and len(Ya) > 1:   # Ek L: the final archive re-evaluation also uses the seed's pool
        res_ = list(pool.map(_pool_eval, [Ya[k::pool_workers] for k in range(pool_workers)]))
        Fa = np.zeros((len(Ya), 4))
        for k in range(pool_workers):
            Fa[k::pool_workers] = np.array([r_[0] for r_ in res_[k]]).reshape(-1, 4)
    else:
        Fa = np.array([ev.evaluate(y).objectives() for y in Ya]) if len(Ya) else np.zeros((0, 4))
    if pool is not None:
        pool.shutdown(wait=True)
    res = SeedResult(int(seed), Ya, Fa, state["hv"], state["feas"], state["evals"], state["n_eval"],
                     state["n_feasible"] / max(state["n_eval"], 1), dt, status, dict(ev.stats))
    res.evaluator_stats["resumed_at_generations"] = state["resumed_at"]
    res.evaluator_stats["stopped_at_generation"] = state.get("stopped_at")
    res.evaluator_stats["code_changes"] = state.get("code_changes", [])
    import platform as _pf
    res.evaluator_stats["host"] = _pf.node()
    res.evaluator_stats["ram_paused_s"] = state.get("ram_paused_s", 0.0)
    try:
        import psutil
        res.evaluator_stats["worker_rss_gb_end"] = psutil.Process().memory_info().rss / 1024 ** 3
    except Exception:
        pass
    res.evaluator_stats["cache"] = ev.cache_report()
    res.evaluator_stats["repair_rate"] = state.get("n_repaired", 0) / max(state.get("n_repair_calls", 0), 1)
    if ck is not None and status == "completed":
        atomic_write(ck / f"seed_{seed}.done.pkl", pickle.dumps(res))
    return res


def crowding_truncate(Fn: np.ndarray, k: int) -> np.ndarray:
    """Indices of the k points with the largest crowding distance (extremes kept)."""
    n, m = Fn.shape
    cd = np.zeros(n)
    for j in range(m):
        o = np.argsort(Fn[:, j], kind="stable")
        span = Fn[o[-1], j] - Fn[o[0], j]
        cd[o[0]] = cd[o[-1]] = np.inf
        if span > 0 and n > 2:
            cd[o[1:-1]] += (Fn[o[2:], j] - Fn[o[:-2], j]) / span
    return np.sort(np.argsort(-cd, kind="stable")[:k])


def _one_seed(job) -> "SeedResult":
    inst, seed, settings, normalisation, engine, alpha, nma, r3, ck, every = job
    ev = Evaluator(inst, alpha=alpha, engine=engine, network_min_arcs=nma, r_stage3=r3)
    return run_one_seed(inst, seed, settings, normalisation, ev, ck, every)


def sub_norm(norm: Normalisation, idx: list[int]) -> Normalisation:
    return Normalisation(tuple(norm.ideal[i] for i in idx), tuple(norm.nadir[i] for i in idx),
                         tuple(norm.ref_point[i] for i in idx), norm.source)


def contributing_seeds(Ym: np.ndarray, results) -> list[list[int]]:
    """For every merged-front portfolio, every seed whose final archive contains it."""
    index: dict[bytes, list[int]] = {}
    for r in results:
        for y in np.asarray(r.Y, dtype=np.int8):
            lst = index.setdefault(y.tobytes(), [])
            if r.seed not in lst:
                lst.append(int(r.seed))
    return [sorted(index.get(np.asarray(y, dtype=np.int8).tobytes(), [])) for y in Ym]


def archive_table(results, cand_ids) -> "list[dict]":
    """Per-seed final fronts (rows: seed, local id, U, C, R, Q, selected candidates)."""
    rows = []
    for r in results:
        for k, (y, f) in enumerate(zip(r.Y, r.F)):
            rows.append({"seed": int(r.seed), "seed_solution": f"{r.seed}_{k:04d}", "U": float(f[0]), "C": float(f[1]),
                         "R": float(f[2]), "Q": float(f[3]), "n_selected": int(np.sum(y)),
                         "selected": ";".join(np.asarray(cand_ids)[np.asarray(y, bool)].tolist())})
    return rows


def merge_seeds(results: list[SeedResult], objectives: Sequence[str] = OBJ_NAMES) -> dict:
    """Merged front re-cleaned for dominance (on the searched objectives) + stability diagnostics."""
    cols = [OBJ_NAMES.index(o) for o in objectives]
    ok = [r for r in results if r.status == "completed" and len(r.Y)]
    if not ok:
        return {"Y": np.zeros((0, 0)), "F": np.zeros((0, 4)), "n_completed_seeds": 0}
    Y = np.vstack([r.Y for r in ok])
    F = np.vstack([r.F for r in ok])
    src = np.concatenate([[r.seed] * len(r.Y) for r in ok])
    # drop duplicate portfolios first, then dominance
    _, uniq = np.unique(Y, axis=0, return_index=True)
    uniq = np.sort(uniq)
    Y, F, src = Y[uniq], F[uniq], src[uniq]
    m = nondominated_mask(F[:, cols])
    seed_fronts = [r.Y.astype(bool) for r in ok]
    per_seed_freq = np.array([selection_frequency(s) for s in seed_fronts])
    # seed-level Jaccard: candidate core (selected in >=1 front portfolio) per seed
    cores = per_seed_freq >= 0.5   # seed core = selected in >= 50 % of that seed's front (same as text)
    return {"Y": Y[m], "F": F[m], "source_seed": src[m], "n_completed_seeds": len(ok),
            "contributing_seeds": contributing_seeds(Y[m], ok),
            "selection_frequency_merged": selection_frequency(Y[m]),
            "selection_frequency_by_seed": per_seed_freq,
            "share_of_seeds_selecting": (per_seed_freq > 0).mean(axis=0),
            "mean_pairwise_jaccard_merged_front": mean_pairwise_jaccard(Y[m]),
            "mean_pairwise_jaccard_seed_cores": mean_pairwise_jaccard(cores)}
