# paretiz_core.experimental — documented negative results

Nothing in this package is imported by the evaluator, NSGA-II, the runner or the chain.

## `pricing.py` — exact two-stage arc pricing (Ek D, 2026-11-12)

Lexicographic allocation (max w-weighted service, then min total cost) solved by column generation on the integer
network: each stage on a restricted arc set (k nearest open facilities per demand node + a pool learned from earlier
portfolios), node potentials by Bellman–Ford on the residual graph, every excluded arc priced (rc < 0 → added) until
the restricted optimum is certified on the full arc set. Stage 2 runs on the U-optimal face fixed by complementary
slackness with the certified stage-1 dual, so no big-M is needed.

Result: U, ΣC and F are integer-identical to the production evaluator (test `tests/paretiz_core/test_experimental_pricing.py`;
12/12 full-scale GÜNDELİK portfolios in the Ek D trial), but it is **not faster** at full scale (4–13 s vs 6–8 s per
evaluation, τ = 900 s): stage-1 service arcs cost zero, so the certified restricted set stays ~40 % of all arcs
(~0.67 M of 1.68 M) and the min-cost-flow solve still dominates. A sub-second evaluator would need an incremental,
warm-started network simplex in compiled code. Kept for the Paper-02 discussion.
