# Gates and result contract

## A run directory

`paretiz_core.runner.run` performs one run: manifest → (exact reference) → NSGA-II seeds → merge →
constraint audit → quality metrics → output contract → gates. It writes a directory
`<out_root>/<run_id>/`, by default under `06_analysis_outputs/final_runs/` of the data root
(`PARETIZ_DATA_ROOT`, or the repository checkout):

| File | Content |
|---|---|
| `result_contract.json` | the result contract (below) |
| `manifest.json` | sealed run manifest: input hashes, code revision, environment, instance QA, CRS, profile |
| `manifest_pre_run.json` | the manifest as fixed before the search (normalisation, settings) |
| `allocations/<solution_id>.parquet` | the allocation of each reported solution |
| `hv_by_generation.csv`, `quality_per_seed.csv`, `archive_by_seed.csv` | convergence and per-seed fronts |
| `candidate_stability.csv` | selection frequencies |
| `baselines.csv`, `mip_equivalence.csv`, `exact_pareto_front.csv` | baseline rows, evaluator-vs-MILP checks, exact front (reduced instances) |

`run_id` is `<UTC stamp>_<run_kind>_<config hash8>` and is never reused. Runs are immutable: a
corrected run gets a new id.

## The result contract

The JSON schema ships with the package (`src/paretiz_core/result_contract.schema.json`, version 1.2;
the 1.0 and 1.1 schemas are kept beside it, and readers accept all three). Required fields:

| Field | Meaning |
|---|---|
| `schema`, `run_id`, `run_kind`, `created_utc` | identity |
| `engine` | engine name, version, evaluation policy, optional repository URL (`PARETIZ_REPOSITORY_URL`) |
| `manifest` | the sealed manifest summary: `inputs.input_sha256`, `code_revision`, environment, instance, QA, CRS, profile |
| `objectives`, `cvar_alpha` | \(U, C, R, Q\), all minimised; \(\alpha\) |
| `labels` | cost unit (`relative_proxy_only`), definitions of \(C\) and \(R\), the \(R\) symbol (\(R^*\) or \(\bar R\)) |
| `nsga2` | settings and per-seed records (status, hypervolume curve, time, feasibility rate) |
| `merged_front` | the merged front and its dominance check |
| `pareto_solutions` | one record per solution: `solution_id`, objectives, served, selected candidates, audit, allocation file hash, label |
| `stability` | selection frequency, Jaccard similarity, sensitivity summaries |
| `determinism` | re-evaluation of a sample gives identical results |
| `mip_equivalence` | evaluator vs. literal MILP on sampled portfolios |
| `gates`, `research_result_ready` | the gate results and the overall verdict |

Optional fields carry the exact reference, quality against it, baselines and, for assembled runs,
cross-evaluation between scenarios and building-level re-evaluation. In contract 1.0 runs \(C\) is the
total cost; from 1.1 it is \(\bar C\), and the platform states on every screen which definition a run
uses.

## The ten gates

`paretiz_core.gates.evaluate_gates` computes the gates from the contract payload. A run is
`research_result_ready` only when all ten pass. Failed runs are kept and labelled, never filtered out;
the platform shows them with a "not a final result" badge.

| Gate | Passes when |
|---|---|
| `input_contract` | input hashes recorded, analysis CRS is the declared one (EPSG:5253 in the shipped configuration), no `connect` candidates, candidate filter and code revision recorded |
| `network_od_provenance` | `cost_source` is `network`, profile and access threshold recorded |
| `feasibility_conservation` | every audited solution passes the capacity and conservation audit |
| `evaluator_determinism` | re-evaluation is identical and the evaluator equals the literal MILP |
| `exact_reference_provenance` | an exact reference exists and is proven optimal, and quality against it is computed (full-size runs cite passing reduced-instance validation runs) |
| `multi_seed_evidence` | at least 10 completed seeds, each with hypervolume curve, time and feasibility rate; failed seeds stay visible |
| `pareto_dominance_clean` | the merged front is dominance clean and the normalisation was fixed before the run |
| `candidate_stability` | selection frequency, portfolio similarity and sensitivity to budget, capacity, network, candidate pool and vulnerability are reported |
| `traceable_output_contract` | every solution has an allocation file with its hash |
| `honest_scientific_labeling` | cost labelled as a relative proxy; solutions labelled as heuristic or exact; conditional candidates labelled; \(R\) labelled \(\bar R\) unless exact for every solution |

!!! note "Analysis CRS"
    The `input_contract` gate checks for EPSG:5253 (TUREF / TM27), the metric CRS of the original
    study area. A study elsewhere needs its own metric CRS and the matching value in
    `paretiz_core/gates.py`.
