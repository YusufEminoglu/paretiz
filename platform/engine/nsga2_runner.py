"""Bounded, dependency-light NSGA-II pilot for PARETİZ.

The runner searches binary create/upgrade portfolios only.  Every chromosome
is evaluated through :func:`engine.portfolio.evaluate_portfolio`, so capacity
and allocation are never replaced by additive candidate contributions.  It is
explicitly a pilot: it neither proves global optimality nor marks a run ready
for thesis findings.
"""

from __future__ import annotations

from dataclasses import dataclass
import platform as runtime_platform
import sys
from time import perf_counter
from typing import Mapping, Sequence

import numpy as np

from .portfolio import PortfolioEvaluationResult, PortfolioInstance, evaluate_portfolio
from .metrics import MultiSeedQualityMetrics, evaluate_multi_seed_quality


RUNNER_VERSION = "0.1.0"
MAX_POPULATION = 100
MAX_GENERATIONS = 200
MAX_CANDIDATES = 60
MAX_EVALUATIONS = 20_000


@dataclass(frozen=True)
class NSGA2Config:
    population_size: int = 40
    generations: int = 40
    max_evaluations: int = 2_000
    crossover_probability: float = 0.9
    mutation_probability: float | None = None


@dataclass(frozen=True)
class NSGA2Solution:
    seed: int
    selected_candidate_ids: tuple[str, ...]
    objectives: tuple[float, float, float] | None  # U, C, Q; all minimised
    feasible: bool
    constraint_violation: float
    evaluator_status: str
    cvar_access_cost_p90: float | None = None  # R: upper-tail risk
    p90_access_cost: float | None = None
    is_optimal: bool = False
    label: str = "nondominated_heuristic_solution"


@dataclass(frozen=True)
class NSGA2SeedDiagnostic:
    seed: int
    status: str
    runtime_seconds: float
    evaluations: int
    feasible_solution_ratio: float
    evaluator_error_count: int
    final_population_size: int
    pareto_front_size: int


@dataclass(frozen=True)
class NSGA2PilotResult:
    status: str
    label: str
    research_result_ready: bool
    method: str
    objective_set: str
    final_eligibility_failures: tuple[str, ...]
    candidate_ids: tuple[str, ...]
    budget_proxy: float
    config: NSGA2Config
    seeds: tuple[int, ...]
    solutions: tuple[NSGA2Solution, ...]
    diagnostics: tuple[NSGA2SeedDiagnostic, ...]
    candidate_selection_frequency: Mapping[str, int]
    dependency_versions: Mapping[str, str]
    quality_metrics: MultiSeedQualityMetrics | None = None


@dataclass
class _Individual:
    bits: np.ndarray
    solution: NSGA2Solution
    rank: int = 0
    crowding: float = 0.0


def validate_final_experiment_seeds(seeds: Sequence[int]) -> tuple[int, ...]:
    """Validate the final-experiment evidence threshold separately from pilots."""
    normalised = _validate_seeds(seeds)
    if len(normalised) < 10:
        raise ValueError("final NSGA-II experiments require at least 10 independent seeds")
    return normalised


def run_nsga2_pilot(
    instance: PortfolioInstance,
    *,
    budget_proxy: float,
    candidate_ids: Sequence[str] | None = None,
    seeds: Sequence[int] = (101,),
    config: NSGA2Config = NSGA2Config(),
) -> NSGA2PilotResult:
    """Run a bounded binary NSGA-II pilot over selected create/upgrade IDs.

    Budget violation is a constraint; it is never folded into ``Q``.  Solver
    failures and invalid evaluations become explicitly infeasible individuals.
    A one-seed smoke run is allowed here, while
    :func:`validate_final_experiment_seeds` guards final studies.
    """
    _validate_config(config)
    if not isinstance(budget_proxy, (int, float)) or isinstance(budget_proxy, bool) or not np.isfinite(budget_proxy) or budget_proxy < 0:
        raise ValueError("budget_proxy must be a finite non-negative number")
    seed_values = _validate_seeds(seeds)
    available = {candidate.candidate_id: candidate for candidate in instance.candidates}
    ids = tuple(candidate_ids) if candidate_ids is not None else tuple(candidate.candidate_id for candidate in instance.candidates)
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("candidate_ids must be a non-empty duplicate-free sequence")
    if len(ids) > MAX_CANDIDATES:
        raise ValueError(f"candidate_ids may contain at most {MAX_CANDIDATES} entries")
    unknown = set(ids) - set(available)
    if unknown:
        raise ValueError(f"unknown candidate ids: {sorted(unknown)}")
    if any(available[candidate_id].kind not in {"create", "upgrade"} for candidate_id in ids):
        raise ValueError("only create and upgrade candidates are allowed")

    per_seed_solutions: list[NSGA2Solution] = []
    diagnostics: list[NSGA2SeedDiagnostic] = []
    for seed in seed_values:
        front, diagnostic = _run_seed(instance, ids, float(budget_proxy), seed, config)
        per_seed_solutions.extend(front)
        diagnostics.append(diagnostic)
    # A chromosome can recur across seeds; keep one record for the portfolio
    # front while frequency remains seed-based, not solution-count based.
    merged = _nondominated_solutions(per_seed_solutions)
    frequency = {
        candidate_id: sum(any(
            solution.seed == seed and candidate_id in solution.selected_candidate_ids
            for solution in per_seed_solutions
        ) for seed in seed_values)
        for candidate_id in ids
    }
    overall_status = "completed_pilot_all_infeasible" if all(item.status == "all_infeasible" for item in diagnostics) else "completed_pilot"
    quality = evaluate_multi_seed_quality(diagnostics, per_seed_solutions, merged)
    return NSGA2PilotResult(
        status=overall_status, label="pilot_not_final", research_result_ready=False,
        method="nsga_ii_pilot", objective_set="U,C,R,Q",
        final_eligibility_failures=_final_eligibility_failures(seed_values),
        candidate_ids=ids, budget_proxy=float(budget_proxy), config=config, seeds=seed_values,
        solutions=tuple(merged), diagnostics=tuple(diagnostics),
        candidate_selection_frequency=frequency, dependency_versions=_dependency_versions(),
        quality_metrics=quality,
    )


def _run_seed(instance, candidate_ids, budget, seed, config):
    started = perf_counter()
    rng = np.random.default_rng(seed)
    population_bits = _initial_population(config.population_size, len(candidate_ids), rng)
    evaluations = 0
    feasible_evaluations = 0
    evaluator_errors = 0

    def evaluate(bits):
        nonlocal evaluations, feasible_evaluations, evaluator_errors
        evaluations += 1
        selected = tuple(candidate_id for candidate_id, bit in zip(candidate_ids, bits) if bit)
        try:
            result = evaluate_portfolio(instance, selected)
            solution = _solution_from_evaluation(seed, selected, result, budget)
        except (RuntimeError, ValueError) as exc:
            evaluator_errors += 1
            solution = NSGA2Solution(
                seed=seed, selected_candidate_ids=selected, objectives=None, feasible=False,
                constraint_violation=float("inf"), evaluator_status=f"evaluation_error:{type(exc).__name__}",
            )
        if solution.feasible:
            feasible_evaluations += 1
        return _Individual(bits=bits.copy(), solution=solution)

    population = [evaluate(bits) for bits in population_bits]
    _assign_rank_and_crowding(population)
    for _ in range(config.generations):
        remaining = config.max_evaluations - evaluations
        if remaining <= 0:
            break
        offspring_count = min(config.population_size, remaining)
        offspring = []
        while len(offspring) < offspring_count:
            first = _tournament(population, rng)
            second = _tournament(population, rng)
            child_a, child_b = _crossover(first.bits, second.bits, config.crossover_probability, rng)
            mutation_rate = config.mutation_probability if config.mutation_probability is not None else 1.0 / len(candidate_ids)
            _mutate(child_a, mutation_rate, rng)
            _mutate(child_b, mutation_rate, rng)
            offspring.append(evaluate(child_a))
            if len(offspring) < offspring_count:
                offspring.append(evaluate(child_b))
        population = _select_survivors(population + offspring, config.population_size)
    _assign_rank_and_crowding(population)
    front = [individual.solution for individual in population if individual.rank == 0 and individual.solution.feasible]
    return front, NSGA2SeedDiagnostic(
        seed=seed, status="completed" if front else "all_infeasible", runtime_seconds=perf_counter() - started, evaluations=evaluations,
        feasible_solution_ratio=feasible_evaluations / evaluations if evaluations else 0.0,
        evaluator_error_count=evaluator_errors,
        final_population_size=len(population), pareto_front_size=len(front),
    )


def _solution_from_evaluation(seed, selected, result: PortfolioEvaluationResult, budget):
    audit_ok = bool(result.constraint_audit) and all(item.satisfied for item in result.constraint_audit.values())
    q = result.relative_proxy_cost
    budget_violation = max(0.0, q - budget)
    feasible = bool(result.is_optimal and audit_ok and budget_violation <= 1e-8
                    and result.vulnerability_weighted_unmet is not None
                    and result.total_profile_network_cost is not None)
    objectives = (
        float(result.vulnerability_weighted_unmet), float(result.total_profile_network_cost), float(q)
    ) if result.vulnerability_weighted_unmet is not None and result.total_profile_network_cost is not None else None
    audit_violation = 0.0 if audit_ok else 1.0
    violation = budget_violation + audit_violation
    if not result.is_optimal:
        violation = float("inf")
    return NSGA2Solution(
        seed=seed, selected_candidate_ids=selected, objectives=objectives, feasible=feasible,
        constraint_violation=violation, evaluator_status=result.status,
        cvar_access_cost_p90=result.cvar_access_cost_p90,
        p90_access_cost=result.p90_access_cost,
    )


def _initial_population(size, n_bits, rng):
    rows: list[np.ndarray] = [np.zeros(n_bits, dtype=bool), np.ones(n_bits, dtype=bool)]
    rows.extend(np.eye(n_bits, dtype=bool))
    unique: list[np.ndarray] = []
    seen: set[bytes] = set()
    for row in rows:
        key = row.tobytes()
        if key not in seen:
            seen.add(key)
            unique.append(row)
        if len(unique) == size:
            return unique
    while len(unique) < size:
        row = rng.integers(0, 2, size=n_bits, dtype=np.int8).astype(bool)
        # If the full search space is smaller than the population, duplicates
        # are unavoidable and harmless; retain them deterministically.
        unique.append(row)
    return unique


def _crossover(first, second, probability, rng):
    if len(first) < 2 or rng.random() >= probability:
        return first.copy(), second.copy()
    point = int(rng.integers(1, len(first)))
    return np.concatenate((first[:point], second[point:])), np.concatenate((second[:point], first[point:]))


def _mutate(bits, probability, rng):
    bits ^= rng.random(len(bits)) < probability


def _select_survivors(combined, size):
    fronts = _assign_rank_and_crowding(combined)
    survivors: list[_Individual] = []
    for front in fronts:
        if len(survivors) + len(front) <= size:
            survivors.extend(front)
        else:
            survivors.extend(sorted(front, key=lambda item: item.crowding, reverse=True)[:size - len(survivors)])
            break
    return survivors


def _assign_rank_and_crowding(population):
    pending = list(range(len(population)))
    fronts: list[list[_Individual]] = []
    rank = 0
    while pending:
        front_indices = [index for index in pending if not any(
            _dominates(population[other].solution, population[index].solution)
            for other in pending if other != index
        )]
        front = [population[index] for index in front_indices]
        for individual in front:
            individual.rank = rank
            individual.crowding = 0.0
        _assign_crowding(front)
        fronts.append(front)
        pending = [index for index in pending if index not in set(front_indices)]
        rank += 1
    return fronts


def _assign_crowding(front):
    if len(front) <= 2:
        for individual in front:
            individual.crowding = float("inf")
        return
    for objective_index in range(3):
        ordered = sorted(front, key=lambda individual: _objective_at(individual.solution, objective_index))
        ordered[0].crowding = ordered[-1].crowding = float("inf")
        low = _objective_at(ordered[0].solution, objective_index)
        high = _objective_at(ordered[-1].solution, objective_index)
        if high <= low:
            continue
        for index in range(1, len(ordered) - 1):
            if not np.isinf(ordered[index].crowding):
                ordered[index].crowding += (_objective_at(ordered[index + 1].solution, objective_index)
                                             - _objective_at(ordered[index - 1].solution, objective_index)) / (high - low)


def _tournament(population, rng):
    first = population[int(rng.integers(len(population)))]
    second = population[int(rng.integers(len(population)))]
    if first.rank != second.rank:
        return first if first.rank < second.rank else second
    if first.crowding != second.crowding:
        return first if first.crowding > second.crowding else second
    return first


def _dominates(first, second):
    if first.feasible != second.feasible:
        return first.feasible
    if not first.feasible:
        return first.constraint_violation < second.constraint_violation
    if first.objectives is None or second.objectives is None:
        return False
    return all(a <= b for a, b in zip(first.objectives, second.objectives)) and any(a < b for a, b in zip(first.objectives, second.objectives))


def _objective_at(solution, index):
    if solution.objectives is None:
        return float("inf")
    return solution.objectives[index]


def _nondominated_solutions(solutions):
    unique: dict[tuple[str, ...], NSGA2Solution] = {}
    for solution in solutions:
        key = solution.selected_candidate_ids
        unique.setdefault(key, solution)
    return [solution for solution in unique.values() if not any(
        _dominates(other, solution) for other in unique.values() if other is not solution
    )]


def _validate_config(config):
    if not 2 <= config.population_size <= MAX_POPULATION:
        raise ValueError(f"population_size must be in 2..{MAX_POPULATION}")
    if not 0 <= config.generations <= MAX_GENERATIONS:
        raise ValueError(f"generations must be in 0..{MAX_GENERATIONS}")
    if not config.population_size <= config.max_evaluations <= MAX_EVALUATIONS:
        raise ValueError(f"max_evaluations must be in population_size..{MAX_EVALUATIONS}")
    if not 0 <= config.crossover_probability <= 1:
        raise ValueError("crossover_probability must be in 0..1")
    if config.mutation_probability is not None and not 0 <= config.mutation_probability <= 1:
        raise ValueError("mutation_probability must be in 0..1")


def _validate_seeds(seeds):
    values = tuple(seeds)
    if not values or any(not isinstance(seed, int) or isinstance(seed, bool) for seed in values):
        raise ValueError("seeds must be a non-empty sequence of integers")
    if len(set(values)) != len(values):
        raise ValueError("seeds must be independent (duplicate-free)")
    return values


def _dependency_versions():
    scipy_version = "unavailable"
    try:
        import scipy
        scipy_version = scipy.__version__
    except ImportError:  # portfolio evaluator will expose this as infeasible.
        pass
    return {
        "nsga2_runner": RUNNER_VERSION,
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "scipy": scipy_version,
        "platform": runtime_platform.platform(),
    }


def _final_eligibility_failures(seeds):
    seed_requirement = "final_experiment_requires_at_least_10_independent_seeds"
    if len(seeds) >= 10:
        seed_requirement = "pilot_seed_count_is_not_a_substitute_for_final_experiment_protocol"
    return (
        "tail_access_risk_cvar_not_implemented_in_objective_set",
        "network_directionality_audit_not_yet_bound_to_an_immutable_final_input_manifest",
        seed_requirement,
        "exact_reference_not_yet_verified_for_lexicographic_u_then_c_allocation_policy",
        "immutable_final_run_manifest_not_implemented",
    )
