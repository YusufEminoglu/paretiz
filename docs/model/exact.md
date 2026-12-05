# Exact reference and baselines

The exact references serve two purposes: they prove that the evaluator's speed-ups are exact, and they
give a true Pareto front on reduced instances against which NSGA-II is measured. All are solved with
HiGHS (`scipy.optimize.milp` and `highspy`). A point is written as *optimal* only when HiGHS returns
status 0; the gap, the dual bound and the time are always stored.

## Fixed-portfolio MILP

`exact.fixed_portfolio_milp` is the literal transcription of the constraints (explicit \(u\), linking
rows \(a_{ij}\le d_i y_j\), \(y\) fixed by bounds), solved in the same three lexicographic stages. Tests
compare it with the evaluator on sampled portfolios; the comparison is also written into every run
(`mip_equivalence`).

## Lexicographic MILP and ε-constraint

`exact.lex_milp` optimises over \(y\): minimise \(U\), then \(Q\) at that \(U\), then \(C\) at
\((U, Q)\). `exact.epsilon_constraint_UQ` traces the exact bi-objective \((U, Q)\) front:

$$
\min\ U(y)\quad\text{s.t.}\quad Q(y)\le\varepsilon_t,\qquad
\varepsilon_t\in\{\varepsilon_1 < \dots < \varepsilon_T\},
$$

with lexicographic optimisation at each step and the AUGMECON2 bypass, which jumps directly below the
attained \(Q\) (Mavrotas and Florios 2013).

## Complete enumeration and payoff matrix

On reduced instances (up to 22 candidates) `exact.enumerate_reference` evaluates every budget-feasible
portfolio with the common evaluator, in Gray-code order so consecutive portfolios differ in one bit,
and returns the exact four-objective Pareto set. `exact.enumerate_feasible` does the same in parallel
chunks for larger reduced instances. `exact.payoff_matrix` records the per-objective minima and the
objective vectors at those minimisers; the ideal and nadir points of the normalisation come from this
reference.

A free-allocation MILP over \(y\) is not the policy, because it could leave demand unmet to lower
cost. The policy can be written as a single-level MILP through strong duality and McCormick
linearisation; it is not implemented because complete enumeration is exact, simpler and better
conditioned at the reduced scale.

## Baselines

`baselines.run_baselines` solves three classical location models on the same OD and capacity data:

$$
\text{MCLP: }\max \sum_i d_i z_i\ \ \text{s.t. }\ z_i\le\sum_{j\in N_i}x_j,\ \sum_j x_j=p;\qquad
\text{p-median: }\min\sum_{i,j} d_i c_{ij} x_{ij};\qquad
\text{p-center: }\min\ \max_{i,j} c_{ij}x_{ij}.
$$

The facilities they select are re-scored with the common evaluator, so their \((U,\bar C,R,Q)\) can be
placed against the Pareto front. They do not replace the multi-objective result.
