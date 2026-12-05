# Evaluation policy and objectives

Every portfolio \(y\) is evaluated on one code path, `paretiz_core.evaluator.Evaluator.evaluate`.
NSGA-II, the exact references, the baselines and the platform all use it, so their objective values are
comparable.

## Accessible pairs

Only pairs reachable on the network within the access threshold enter the model
(`paretiz_core.contract.build_instance`):

$$
A^{(p,s)}=\{(i,j)\;:\;c_{ij}^{(p,s)}\le \tau\},\qquad
c_{ij}^{(p,s)}=\min_{P\in\mathcal{P}(i,j)}\sum_{e\in P} t_e^{(p,s)} .
$$

The edge time \(t_e^{(p,s)}\) depends on the mobility profile \(p\) (speed, slope, steps, surface) and
the scenario \(s\); access-point connector times are part of the cost. The contract enforces:

- `cost_source` must be `network`; a Euclidean fallback raises `ContractError`;
- NaN and infinite costs are unreachable records: counted in the QA log, never in the model;
- negative costs are a data error and raise;
- pairs above \(\tau\) are dropped and counted, never charged a fake cost;
- candidates with zero capacity gain are removed from the decision space (recorded);
- only `model_eligible` candidates enter by default; `conditional_review` only when a scenario adds it
  explicitly; `data_insufficient` and `hard_exclusion` never; `connect` interventions are outside the
  decision space.

## Constraints

For allocation flows \(a_{ij}\ge 0\) and unmet demand \(u_i \ge 0\):

$$
\sum_{j:(i,j)\in A} a_{ij}+u_i=d_i\quad \forall i,\qquad
\sum_{i:(i,j)\in A} a_{ij}\le K_j^{s}+\sum_{k\to j}\Delta K_k^{s}\,y_k\quad \forall j .
$$

An upgrade adds capacity to the same physical park. A create site has zero base capacity, so the
linking constraint \(a_{ij}\le d_i\,y_j\) is implied by its capacity row.

## Three lexicographic stages

**Stage 1, unmet demand.**

$$
U^*(y)=\min \sum_i w_i\,u_i
$$

**Stage 2, access cost.** Holding \(U\) at its minimum, minimise the total network cost; the reported
objective is the mean cost per served person:

$$
\min \sum_{(i,j)} c_{ij}\,a_{ij}\quad\text{s.t.}\quad \sum_i w_i u_i\le U^*(y),
\qquad
\bar C(y)=\frac{\sum_{(i,j)} c_{ij}\,a_{ij}}{\sum_{(i,j)} a_{ij}} .
$$

On the \(U\)-optimal face the served total \(F=\sum a_{ij}\) is invariant (a conformal-decomposition
argument, given in the `evaluator` docstring), so minimising the total cost also minimises \(\bar C\).
The total cost is not used as an objective because it rewards portfolios that serve fewer people.

**Stage 3, tail risk.** Among the \((U, C)\)-optimal allocations, choose the one with the lowest
conditional value-at-risk of access cost of the *assigned* demand, flow-weighted
(Rockafellar and Uryasev 2000), with \(\alpha = 0.90\) by default:

$$
R(y)=\min_{\eta}\ \eta+\frac{1}{(1-\alpha)\sum a_{ij}}\sum_{(i,j)} a_{ij}\,\big(c_{ij}-\eta\big)^+ .
$$

Unmet demand is reported through \(U\), never as a zero-cost access. When the third stage is not
proven exact for a solution, \(R\) is labelled as an upper bound (\(\bar R\)), not as \(R^*\).

## Relative implementation cost

$$
Q(y)=\sum_k q_k\,y_k\le B,\qquad
q_k=A_k\big(c_{\text{dev}}[\text{kind}]+c_{\text{acq}}\,s^{\text{acq}}_k+c_{\text{clear}}\,s^{\text{built}}_k\big)
$$

\(Q\) is a relative cost unit, not money. Its coefficients are not calibrated and are reported with
sensitivity runs.

## The objective vector

$$
F(y)=\big(U(y),\ \bar C(y),\ R(y),\ Q(y)\big)\quad\text{all minimised, subject to } Q(y)\le B .
$$

## Exact speed-ups

All are equivalence-preserving; the proofs are in the `evaluator` docstring and are checked by tests
that compare the evaluator with the literal MILP transcription (`exact.fixed_portfolio_milp`).

1. **Elimination of \(u\)**: conservation becomes a \(\le d_i\) row.
2. **Implied linking** for create sites (zero base capacity).
3. **Block decomposition**: the transportation LP is block-diagonal over the connected components of
   the demand–facility access graph, and the lexicographic optimum is the union of per-block optima.
4. **Memoisation**: a block's result depends only on the candidates inside it; NSGA-II offspring
   differ from their parents in few bits, so most blocks are cache hits.
5. **Closed-form blocks**: one-facility and one-demand blocks are solved by sorting.
6. **Network engine** (optional): on quantised instances a min-cost-flow solver (OR-Tools) replaces
   the LP for large blocks; otherwise HiGHS is used.

## Node-level search, building-level reporting

The search can run on aggregated demand nodes (`contract.aggregate_demand`, `contract.quantize_instance`);
reported portfolios can be re-evaluated at building level and the differences between the two levels
are reported, not hidden.
