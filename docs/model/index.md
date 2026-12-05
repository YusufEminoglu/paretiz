# The model

`paretiz_core` is the single optimisation engine behind PARETİZ: every result the platform shows comes
from a versioned run of this package, and the package never imports platform code.

## The decision problem

A study area is described by

- **demand nodes** \(i \in I\) with population \(d_i\) and a vulnerability weight \(w_i\);
- **parks** \(j \in J\): existing parks \(J^E\) with base capacity \(K_j\), and candidate sites;
- **candidate interventions** \(k \in J^C \cup J^U\): a *create* intervention opens a new park on a
  candidate site, an *upgrade* adds capacity \(\Delta K_k\) to an existing park (the same physical park,
  never a twin). Each has a relative cost \(q_k\) and an audit class;
- a **network OD matrix** of walking costs \(c_{ij}\) for a mobility profile \(p\) and a scenario \(s\)
  (for example everyday use and disaster use), with an access threshold \(\tau\);
- a **budget** \(B\) on the relative cost.

A portfolio is a binary vector \(y \in \{0,1\}^K\) over the eligible create and upgrade candidates.
Its quality is measured by allocating demand to the parks that the portfolio leaves open, under
capacity, on the network.

## Pipeline

```text
input tables ─► build_instance (contract checks, QA log)
             ─► Evaluator (lexicographic capacity-constrained allocation ─► U, C̄, R, Q)
             ─► exact reference on reduced instances (MILP, ε-constraint, enumeration)
             ─► NSGA-II over many seeds ─► merged, dominance-cleaned front
             ─► baselines (MCLP, p-median, p-center) re-scored by the same evaluator
             ─► quality and stability metrics ─► result contract + sealed manifest ─► 10 gates
```

## Modules

| Module | Purpose |
|---|---|
| `contract` | Canonical problem instance and its validation (network costs only, no NaN/inf, no negative costs) |
| `adapters` | Input loaders behind one interface; each ends in `build_instance` |
| `evaluator` | The common evaluation policy and the objectives \(U, \bar C, R, Q\) |
| `exact` | HiGHS MILP references: fixed-portfolio MILP, lexicographic MILP, ε-constraint (AUGMECON2), complete enumeration, payoff matrix |
| `baselines` | Capacitated MCLP, p-median and p-center on the same OD and capacity data |
| `nsga2` | NSGA-II portfolio search (pymoo) with budget repair, archive and checkpoints |
| `metrics` | Hypervolume, IGD+, additive ε, coverage, reference recovery, selection frequency, Jaccard |
| `manifest` | Run manifest and output contract writing |
| `gates` | The ten acceptance gates |
| `runner` | One run: manifest → exact reference → NSGA-II seeds → merge → audit → quality → contract → gates |
| `runtime` | Low-priority process set-up, thread caps and RAM guards for long runs |

## Pages

- [Evaluation policy and objectives](evaluation.md): constraints, the three lexicographic stages, the
  four objectives and the exact speed-ups.
- [Exact reference and baselines](exact.md): what is solved exactly and how it is used.
- [NSGA-II search](nsga2.md): operators, repair, archive, seeds.
- [Quality metrics](metrics.md): how a heuristic front is compared with the exact one.
- [Gates and result contract](contract.md): what a run must show before it is called a research result.
