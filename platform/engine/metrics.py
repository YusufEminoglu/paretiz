"""Multi-objective optimization quality and convergence metrics for PARETİZ.

Provides proven benchmark metrics for Pareto approximations according to the
scientific specification in docs/final_runner_spec.md:
- Hypervolume (Lebesgue measure w.r.t reference point for minimization)
- Generational Distance (GD) & Inverted Generational Distance (IGD / IGD+)
- Schott's Spacing (S) & Spread (Delta)
- Jaccard similarity and candidate stability across independent seeds
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping, Sequence
import numpy as np


@dataclass(frozen=True)
class MultiSeedQualityMetrics:
    """Quality and convergence assessment across multiple independent NSGA-II seeds."""

    seed_count: int
    total_evaluations: int
    mean_feasible_ratio: float
    combined_front_size: int
    hypervolume_2d_uc: float | None
    spacing: float | None
    jaccard_stability_matrix: Mapping[str, float]
    mean_pairwise_jaccard: float
    igd_plus_against_combined: Mapping[int, float]


def calculate_hypervolume_2d(
    points: Sequence[tuple[float, float]],
    reference_point: tuple[float, float],
) -> float:
    """Compute exact 2D hypervolume for minimization problems.

    Points must be non-dominated and strictly dominate the reference point
    (i.e. x < ref_x and y < ref_y for all points).
    """
    if len(points) == 0:
        return 0.0
    ref_x, ref_y = float(reference_point[0]), float(reference_point[1])
    valid = [(float(p[0]), float(p[1])) for p in points if float(p[0]) < ref_x and float(p[1]) < ref_y]
    if not valid:
        return 0.0

    # Sort ascending by first objective (x)
    valid.sort(key=lambda p: (p[0], p[1]))
    # Filter to non-dominated in 2D
    non_dominated: list[tuple[float, float]] = []
    min_y = float("inf")
    for x, y in valid:
        if y < min_y:
            non_dominated.append((x, y))
            min_y = y

    if not non_dominated:
        return 0.0

    hv = 0.0
    current_y = ref_y
    for x, y in non_dominated:
        width = ref_x - x
        height = current_y - y
        if width > 0 and height > 0:
            hv += width * height
            current_y = y
    return float(hv)


def calculate_hypervolume_nd(
    normalized_front: Sequence[Sequence[float]],
    reference_point: Sequence[float] | None = None,
) -> float:
    """Computes exact N-dimensional hypervolume for normalized minimization fronts in [0, 1]^M.

    Uses recursive slicing (HSO algorithm) for dimensions M >= 2.
    """
    pts = np.asarray(normalized_front, dtype=float)
    if pts.size == 0:
        return 0.0
    dim = pts.shape[1]
    if reference_point is None:
        ref = np.ones(dim, dtype=float) * 1.1
    else:
        ref = np.asarray(reference_point, dtype=float)

    # Filter dominated points
    valid = pts[np.all(pts < ref, axis=1)]
    if valid.shape[0] == 0:
        return 0.0

    if dim == 2:
        return calculate_hypervolume_2d(valid, (float(ref[0]), float(ref[1])))

    # Recursive slicing for M >= 3
    valid = valid[valid[:, 0].argsort()]
    hv = 0.0
    for i, pt in enumerate(valid):
        w = ref[0] - pt[0] if i == len(valid) - 1 else valid[i + 1, 0] - pt[0]
        if w > 0:
            sub_ref = ref[1:]
            sub_pts = valid[: i + 1, 1:]
            sub_hv = calculate_hypervolume_nd(sub_pts, sub_ref)
            hv += w * sub_hv
    return float(hv)


def calculate_set_coverage(
    front_a: Sequence[Sequence[float]],
    front_b: Sequence[Sequence[float]],
) -> float:
    """Calculates Zitzler Set Coverage C(A, B): fraction of points in B weakly dominated by at least one in A."""
    arr_a = np.asarray(front_a, dtype=float)
    arr_b = np.asarray(front_b, dtype=float)
    if len(arr_b) == 0:
        return 0.0
    if len(arr_a) == 0:
        return 0.0

    dominated_count = 0
    for b in arr_b:
        for a in arr_a:
            if np.all(a <= b) and np.any(a < b):
                dominated_count += 1
                break
    return float(dominated_count / len(arr_b))


def calculate_deb_spread(
    front: Sequence[Sequence[float]],
    extreme_points: Sequence[Sequence[float]] | None = None,
) -> float | None:
    """Calculates Deb's Spread (Delta) measuring Pareto front coverage and boundary representation."""
    if len(front) < 2:
        return 0.0 if len(front) == 1 else None
    arr = np.asarray(front, dtype=float)
    n = len(arr)

    # Pairwise consecutive distances
    d_i = []
    for i in range(n):
        other = [j for j in range(n) if j != i]
        min_d = np.min(np.sum(np.abs(arr[other] - arr[i]), axis=1))
        d_i.append(min_d)

    d_mean = sum(d_i) / n
    dev_sum = sum(abs(d - d_mean) for d in d_i)

    # Extreme distance penalty
    ext_dist = 0.0
    if extreme_points:
        ext_arr = np.asarray(extreme_points, dtype=float)
        for ep in ext_arr:
            ext_dist += np.min(np.linalg.norm(arr - ep, axis=1))

    denom = ext_dist + n * d_mean
    if denom <= 1e-9:
        return 1.0
    return float((ext_dist + dev_sum) / denom)


def calculate_generational_distance(
    obtained_front: Sequence[Sequence[float]],
    reference_front: Sequence[Sequence[float]],
    p: float = 2.0,
) -> float | None:
    """Compute Generational Distance (GD) from obtained front to reference front."""
    if not obtained_front or not reference_front:
        return None
    ref_arr = np.array(reference_front, dtype=float)
    obt_arr = np.array(obtained_front, dtype=float)
    if obt_arr.ndim != 2 or ref_arr.ndim != 2 or obt_arr.shape[1] != ref_arr.shape[1]:
        raise ValueError("Obtained and reference fronts must have matching non-zero dimensions.")

    distances = []
    for point in obt_arr:
        dist = np.min(np.linalg.norm(ref_arr - point, axis=1))
        distances.append(dist ** p)
    return float((sum(distances) / len(distances)) ** (1.0 / p))


def calculate_inverted_generational_distance(
    obtained_front: Sequence[Sequence[float]],
    reference_front: Sequence[Sequence[float]],
    p: float = 2.0,
) -> float | None:
    """Compute standard Inverted Generational Distance (IGD)."""
    if not obtained_front or not reference_front:
        return None
    ref_arr = np.array(reference_front, dtype=float)
    obt_arr = np.array(obtained_front, dtype=float)
    if obt_arr.ndim != 2 or ref_arr.ndim != 2 or obt_arr.shape[1] != ref_arr.shape[1]:
        raise ValueError("Obtained and reference fronts must have matching non-zero dimensions.")

    distances = []
    for ref_point in ref_arr:
        dist = np.min(np.linalg.norm(obt_arr - ref_point, axis=1))
        distances.append(dist ** p)
    return float((sum(distances) / len(distances)) ** (1.0 / p))


def calculate_igd_plus(
    obtained_front: Sequence[Sequence[float]],
    reference_front: Sequence[Sequence[float]],
) -> float | None:
    """Compute modified Inverted Generational Distance (IGD+) for minimization.

    d+(z, a) = sqrt(sum(max(a_i - z_i, 0)^2))
    """
    if not obtained_front or not reference_front:
        return None
    ref_arr = np.array(reference_front, dtype=float)
    obt_arr = np.array(obtained_front, dtype=float)
    if obt_arr.ndim != 2 or ref_arr.ndim != 2 or obt_arr.shape[1] != ref_arr.shape[1]:
        raise ValueError("Obtained and reference fronts must have matching non-zero dimensions.")

    distances = []
    for z in ref_arr:
        diff = np.maximum(obt_arr - z, 0.0)
        d_plus = np.min(np.linalg.norm(diff, axis=1))
        distances.append(d_plus)
    return float(sum(distances) / len(distances))


def calculate_spacing_metric(front: Sequence[Sequence[float]]) -> float | None:
    """Compute Schott's Spacing (S) measuring distribution uniformity along Pareto front."""
    if len(front) < 2:
        return 0.0 if len(front) == 1 else None
    arr = np.array(front, dtype=float)
    n_points = len(arr)
    d_i = []
    for i in range(n_points):
        other_indices = [j for j in range(n_points) if j != i]
        min_dist = np.min(np.sum(np.abs(arr[other_indices] - arr[i]), axis=1))
        d_i.append(min_dist)

    d_mean = sum(d_i) / n_points
    variance = sum((d - d_mean) ** 2 for d in d_i) / (n_points - 1)
    return float(math.sqrt(variance))


def calculate_jaccard_similarity(
    set_a: Sequence[str] | set[str],
    set_b: Sequence[str] | set[str],
) -> float:
    """Compute Jaccard similarity between two candidate selection sets: |A ∩ B| / |A ∪ B|."""
    a, b = set(set_a), set(set_b)
    union = a | b
    if not union:
        return 1.0  # Both empty -> identical portfolio choice
    return float(len(a & b) / len(union))


def calculate_front_jaccard_similarity(
    front_a_portfolios: Sequence[Sequence[str]],
    front_b_portfolios: Sequence[Sequence[str]],
) -> float:
    """Compute mean best-match Jaccard similarity between two Pareto fronts."""
    if not front_a_portfolios and not front_b_portfolios:
        return 1.0
    if not front_a_portfolios or not front_b_portfolios:
        return 0.0

    scores_a_to_b = []
    for pa in front_a_portfolios:
        best = max(calculate_jaccard_similarity(pa, pb) for pb in front_b_portfolios)
        scores_a_to_b.append(best)

    scores_b_to_a = []
    for pb in front_b_portfolios:
        best = max(calculate_jaccard_similarity(pb, pa) for pa in front_a_portfolios)
        scores_b_to_a.append(best)

    return float((sum(scores_a_to_b) / len(scores_a_to_b) + sum(scores_b_to_a) / len(scores_b_to_a)) / 2.0)


def evaluate_multi_seed_quality(
    diagnostics: Sequence[Any],
    per_seed_solutions: Sequence[Any],
    merged_solutions: Sequence[Any],
) -> MultiSeedQualityMetrics:
    """Compute comprehensive multi-seed quality, stability, and convergence metrics."""
    seeds = sorted({d.seed for d in diagnostics})
    total_evals = sum(d.evaluations for d in diagnostics)
    mean_feasible = sum(d.feasible_solution_ratio for d in diagnostics) / len(diagnostics) if diagnostics else 0.0

    # Build per-seed portfolios and objectives
    seed_portfolios: dict[int, list[tuple[str, ...]]] = {seed: [] for seed in seeds}
    seed_objectives: dict[int, list[tuple[float, ...]]] = {seed: [] for seed in seeds}
    for sol in per_seed_solutions:
        if sol.feasible and sol.objectives is not None:
            seed_portfolios[sol.seed].append(tuple(sol.selected_candidate_ids))
            seed_objectives[sol.seed].append(sol.objectives)

    # Combined front objectives
    combined_objs = [sol.objectives for sol in merged_solutions if sol.feasible and sol.objectives is not None]

    # Hypervolume in (U, C) space with nadir reference
    hv = None
    if combined_objs:
        u_vals = [obj[0] for obj in combined_objs]
        c_vals = [obj[1] for obj in combined_objs]
        nadir = (max(u_vals) * 1.1 + 1.0, max(c_vals) * 1.1 + 1.0)
        hv = calculate_hypervolume_2d([(obj[0], obj[1]) for obj in combined_objs], nadir)

    # Spacing on combined front
    spacing = calculate_spacing_metric(combined_objs) if len(combined_objs) >= 2 else None

    # Pairwise Jaccard stability matrix
    jaccard_matrix: dict[str, float] = {}
    pairwise_scores: list[float] = []
    for i, s1 in enumerate(seeds):
        for s2 in seeds[i + 1:]:
            sim = calculate_front_jaccard_similarity(seed_portfolios[s1], seed_portfolios[s2])
            jaccard_matrix[f"{s1}-{s2}"] = round(sim, 4)
            pairwise_scores.append(sim)

    mean_jaccard = sum(pairwise_scores) / len(pairwise_scores) if pairwise_scores else 1.0

    # IGD+ of each seed front against the merged front
    igd_plus_map: dict[int, float] = {}
    if combined_objs:
        for seed in seeds:
            s_objs = seed_objectives[seed]
            if s_objs:
                val = calculate_igd_plus(s_objs, combined_objs)
                if val is not None:
                    igd_plus_map[seed] = round(val, 4)

    return MultiSeedQualityMetrics(
        seed_count=len(seeds),
        total_evaluations=total_evals,
        mean_feasible_ratio=round(mean_feasible, 4),
        combined_front_size=len(merged_solutions),
        hypervolume_2d_uc=round(hv, 4) if hv is not None else None,
        spacing=round(spacing, 4) if spacing is not None else None,
        jaccard_stability_matrix=jaccard_matrix,
        mean_pairwise_jaccard=round(mean_jaccard, 4),
        igd_plus_against_combined=igd_plus_map,
    )
