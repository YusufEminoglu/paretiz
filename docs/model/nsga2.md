# NSGA-II search

`paretiz_core.nsga2` searches the portfolio space with NSGA-II (Deb et al. 2002) as implemented in
pymoo (Blank and Deb 2020). The published reference implementation is used so the operators can be
cited and audited; everything problem-specific (the evaluation policy, the budget repair, the archive,
the fixed normalisation and the per-generation diagnostics) lives in `nsga2` and `evaluator`.

$$
y\in\{0,1\}^{K},\qquad F(y)=\big(U(y),\bar C(y),R(y),Q(y)\big)\ \text{minimised},\qquad Q(y)\le B .
$$

## Operators

These settings are recorded in every manifest (`NSGA2Settings`):

| Setting | Default |
|---|---|
| Chromosome | binary over the eligible create and upgrade pool only |
| Sampling | per individual a density \(\rho \sim U(0, \rho_{\max})\), \(\rho_{\max}=0.5\), then Bernoulli(\(\rho\)) bits, then repair; the empty portfolio is always included |
| Crossover | uniform, probability 0.9 |
| Mutation | bit-flip, per-gene probability \(1/K\) |
| Repair | while \(Q(y) > B\), drop the selected candidate with the lowest keep-priority (default: capacity gain per unit cost); equal priorities at six significant digits are broken by a seeded random permutation |
| Constraint handling | Deb's feasibility rules with \(g_1 = Q - B\) and \(g_2 = 1\) for any evaluation whose LP was not proven optimal |
| Duplicates | eliminated |
| Archive | every evaluated feasible solution, re-cleaned for dominance each generation; optionally crowding-truncated |
| Population, generations | 100, 200 (optional convergence stop on the hypervolume gain over a window) |

Each chromosome is allocated by the common evaluator; candidate contributions are never added up.

## Seeds and merging

Randomness comes only from an explicit seed list. A final run uses at least ten independent seeds
(sequential, or in up to four single-threaded worker processes). `merge_seeds` merges the per-seed
archives into one front, re-cleans it for dominance and records which seeds contributed each solution,
the selection frequency of each candidate in the merged front and per seed, and the mean pairwise
Jaccard similarity of the portfolios.

The merged front is a **heuristic approximation** of the Pareto set. No single winner is selected.

## Checkpoints

With `checkpoint_dir`, each seed writes its population, archive, curves and counters every
`checkpoint_every` generations and a status file every generation. A restarted run loads finished
seeds and resumes the others from their last checkpoint, with the random generator re-seeded
deterministically (seed + generation); this is recorded in the result.
