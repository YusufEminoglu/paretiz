"""Pareto-set quality and stability metrics (all objectives minimised).

Normalisation and the hypervolume reference point are fixed *before* a run
(:class:`Normalisation`) and stored in the manifest; metrics refuse to run
without one.  Indicators: hypervolume (exact, pymoo HV), IGD+ (Ishibuchi et
al. 2015), additive epsilon (Zitzler et al. 2003), set coverage C(A,B)
(Zitzler & Thiele 1999), Jaccard portfolio similarity, selection frequency.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np


def snap(F: np.ndarray, rel: float = 1e-9) -> np.ndarray:
    """Round objectives to a relative grid (rel x column scale) so that
    floating-point noise (e.g. 41.32219999999995 vs 41.3222) is not mistaken
    for strict dominance.  1e-9 is far below every solver tolerance used."""
    F = np.asarray(F, dtype=float)
    if F.size == 0:
        return F
    scale = np.maximum(np.abs(F).max(axis=0), 1.0) * rel
    return np.round(F / scale) * scale


def nondominated_mask(F: np.ndarray) -> np.ndarray:
    """Boolean mask of non-dominated rows (noise-snapped); duplicates keep the first."""
    F = snap(F)
    n = len(F)
    if n == 0:
        return np.zeros(0, dtype=bool)
    order = np.lexsort(F.T[::-1])
    keep = np.zeros(n, dtype=bool)
    front = np.empty((0, F.shape[1]))
    for i in order:
        f = F[i]
        # only lexicographically earlier rows can weakly dominate f (or duplicate it)
        if len(front) and np.any(np.all(front <= f, axis=1)):
            continue
        front = np.vstack([front, f])
        keep[i] = True
    return keep


def is_dominance_clean(F: np.ndarray) -> bool:
    F = snap(F)
    for i in range(len(F)):
        others = np.delete(F, i, axis=0)
        if len(others) and np.any(np.all(others <= F[i], axis=1) & np.any(others < F[i], axis=1)):
            return False
    return True


@dataclass(frozen=True)
class Normalisation:
    ideal: tuple[float, ...]
    nadir: tuple[float, ...]
    ref_point: tuple[float, ...]   # in normalised space, e.g. 1.1 for every objective
    source: str

    def apply(self, F: np.ndarray) -> np.ndarray:
        lo = np.asarray(self.ideal)
        span = np.asarray(self.nadir) - lo
        span = np.where(span > 0, span, 1.0)
        return (np.asarray(F, dtype=float) - lo) / span

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_bounds(ideal, nadir, *, ref: float = 1.1, source: str) -> "Normalisation":
        return Normalisation(tuple(map(float, ideal)), tuple(map(float, nadir)),
                             tuple([float(ref)] * len(ideal)), source)


def payoff_box(inst, evaluator, F_enum: np.ndarray | None = None) -> "Normalisation":
    """Fixed pre-run normalisation from valid objective bounds (decision A2).

    Reduced instances (``F_enum`` = all feasible portfolios): exact payoff --
    ideal/worst value of every objective over the feasible set.
    Full scale: monotonicity bounds valid for every budget-feasible portfolio:
    U in [U(all candidates, budget ignored), U(empty)] (adding capacity never
    raises U); Q in [0, B]; C-bar and R in [c_min, tau] when the empty portfolio
    already serves demand (served demand is non-decreasing in y), else [0, tau].
    Every feasible objective vector lies in the box, so the normalised HV cannot
    exceed prod(ref) -- tested."""
    if F_enum is not None and len(F_enum):
        return Normalisation.from_bounds(F_enum.min(axis=0), F_enum.max(axis=0), ref=1.1,
                                         source="exact payoff box: min/max of every objective over all feasible portfolios")
    e0 = evaluator.evaluate(np.zeros(inst.n_candidate, np.int8))
    e1 = evaluator.evaluate(np.ones(inst.n_candidate, np.int8))
    cmin = float(inst.arc_c.min()) if inst.n_arc and e0.served > 0 else 0.0
    lo = [e1.U, cmin, cmin, 0.0]
    hi = [e0.U, float(inst.access_threshold), float(inst.access_threshold), float(inst.budget)]
    return Normalisation.from_bounds(lo, hi, ref=1.1, source="payoff-bound box (monotonicity bounds), fixed pre-run")


def box_violations(F: np.ndarray, norm: "Normalisation", tol: float = 1e-9) -> int:
    Fn = norm.apply(F)
    return int(np.sum(np.any((Fn < -tol) | (Fn > 1 + tol), axis=1))) if len(Fn) else 0


def hypervolume(F: np.ndarray, norm: Normalisation) -> float:
    from pymoo.indicators.hv import HV

    Fn = norm.apply(F)
    if len(Fn) == 0:
        return 0.0
    ref = np.asarray(norm.ref_point)
    Fn = Fn[np.all(Fn < ref, axis=1)]
    if len(Fn) == 0:
        return 0.0
    return float(HV(ref_point=ref)(Fn))


def igd_plus(F: np.ndarray, ref_front: np.ndarray, norm: Normalisation) -> float:
    A = norm.apply(F)
    Z = norm.apply(ref_front)
    if len(A) == 0:
        return float("inf")
    d = np.maximum(A[None, :, :] - Z[:, None, :], 0.0)       # (|Z|, |A|, m)
    return float(np.mean(np.min(np.sqrt((d ** 2).sum(axis=2)), axis=1)))


def additive_epsilon(F: np.ndarray, ref_front: np.ndarray, norm: Normalisation) -> float:
    """Smallest eps such that every reference point is weakly dominated by some a - eps."""
    A = norm.apply(F)
    Z = norm.apply(ref_front)
    if len(A) == 0:
        return float("inf")
    diff = A[None, :, :] - Z[:, None, :]                    # (|Z|, |A|, m)
    return float(np.max(np.min(np.max(diff, axis=2), axis=1)))


def coverage(A: np.ndarray, B: np.ndarray, tol: float = 1e-9) -> float:
    """C(A, B): share of B weakly dominated by at least one member of A."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    if len(B) == 0:
        return float("nan")
    if len(A) == 0:
        return 0.0
    scale = np.maximum(np.abs(B).max(axis=0), 1.0) * tol
    dom = np.all(A[None, :, :] <= B[:, None, :] + scale, axis=2)
    return float(np.mean(dom.any(axis=1)))


def reference_recovery(A: np.ndarray, ref_front: np.ndarray, rel_tol: float = 1e-6) -> float:
    """Share of reference points matched (within rel_tol per objective) by A."""
    A, Z = np.asarray(A, float), np.asarray(ref_front, float)
    if len(Z) == 0:
        return float("nan")
    if len(A) == 0:
        return 0.0
    scale = np.maximum(np.abs(Z), 1.0) * rel_tol
    hit = np.all(np.abs(A[None, :, :] - Z[:, None, :]) <= scale[:, None, :], axis=2).any(axis=1)
    return float(hit.mean())


def jaccard(a: np.ndarray, b: np.ndarray) -> float:
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    union = np.logical_or(a, b).sum()
    return 1.0 if union == 0 else float(np.logical_and(a, b).sum() / union)


def mean_pairwise_jaccard(Y: np.ndarray) -> float:
    Y = np.asarray(Y, bool)
    n = len(Y)
    if n < 2:
        return float("nan")
    inter = Y.astype(np.int32) @ Y.T.astype(np.int32)
    sizes = Y.sum(axis=1)
    union = sizes[:, None] + sizes[None, :] - inter
    J = np.where(union > 0, inter / np.maximum(union, 1), 1.0)
    iu = np.triu_indices(n, 1)
    return float(J[iu].mean())


def selection_frequency(Y: np.ndarray) -> np.ndarray:
    Y = np.asarray(Y, float)
    return Y.mean(axis=0) if len(Y) else np.zeros(Y.shape[1] if Y.ndim == 2 else 0)


def quality_report(F: np.ndarray, ref_front: np.ndarray, norm: Normalisation, *, feasibility_rate: float) -> dict:
    return {
        "hv": hypervolume(F, norm),
        "hv_reference": hypervolume(ref_front, norm),
        "hv_ratio": (hypervolume(F, norm) / hypervolume(ref_front, norm)) if hypervolume(ref_front, norm) > 0 else float("nan"),
        "igd_plus": igd_plus(F, ref_front, norm),
        "additive_epsilon": additive_epsilon(F, ref_front, norm),
        "coverage_ref_over_approx": coverage(ref_front, F),
        "coverage_approx_over_ref": coverage(F, ref_front),
        "reference_points_recovered": reference_recovery(F, ref_front),
        "feasibility_rate": float(feasibility_rate),
        "n_approx": int(len(F)),
        "n_reference": int(len(ref_front)),
    }
