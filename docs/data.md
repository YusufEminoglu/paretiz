# Data and reproducibility

## Why there is no data here

PARETİZ was developed on the İzmir Functional Urban Region. Its inputs (building footprints and
population, the public open-space inventory, administrative boundaries, the pedestrian network and
the tables derived from them) belong to their owners, mainly İzmir Metropolitan Municipality (İBB),
and are shared for research under conditions that do not allow redistribution. The published runs
derived from them are not distributed either.

Consequently, **results for İzmir can be reproduced only with access to those inputs.** Everything
else runs without them: the model core, the synthetic example, the data-independent tests and the
platform's interface (whose tools then report which inputs are missing).

## What a run needs

The model sees only a `ProblemInstance`, built by `paretiz_core.contract.build_instance`. Any study
area can be used if it supplies these arrays:

| Argument | Meaning |
|---|---|
| `demand_ids`, `d`, `w` | demand nodes (buildings or aggregated nodes), population, vulnerability weight (\(w_i > 0\)) |
| `facility_ids`, `facility_kind`, `base_cap` | parks: `existing`, `create_site` (zero capacity) or `upgrade_site`; base capacity in persons |
| `cand_ids`, `cand_kind`, `cand_facility_ids`, `cand_dk`, `cand_q` | candidate interventions (`create` or `upgrade`), the park they act on, capacity gain, relative cost |
| `cand_audit` | audit class: `model_eligible`, `conditional_review`, `data_insufficient`, `hard_exclusion` |
| `od_demand_ids`, `od_facility_ids`, `od_cost` | network OD records in seconds (or another additive cost); NaN means "not a pair" |
| `budget`, `access_threshold` | budget on the relative cost; maximum access cost of an admissible pair |
| `profile`, `scenario` | labels of the mobility profile and the scenario, carried into the manifest |
| `cost_source` | must be `"network"` |
| `allowed_audit` | candidate filter (default `("model_eligible",)`) |
| `meta` | free metadata recorded with the instance |

The contract checks are listed under [Evaluation policy](model/evaluation.md#accessible-pairs). The
run manifest takes its input record from `meta`: put the input files' SHA-256 hashes in
`meta["input_sha256"]`, the analysis CRS in `meta["crs"]` and the candidate filter in
`meta["candidate_filter"]`, otherwise the `input_contract` gate reports them as missing.

`examples/synthetic_portfolio.py` builds a complete instance from random numbers and is the shortest
template for your own adapter.

## The İzmir input tables

The two adapters in `paretiz_core.adapters` document the tables used in the original study, as a
reference for building comparable inputs. Paths are relative to `PARETIZ_DATA_ROOT` (default: the
repository checkout).

**Data contract v2** (`adapters.v2`, `03_data_repository/02_interim/thesis_final/`):

| Table | Main columns |
|---|---|
| `tf_demand_nodes.parquet` | `node_id`, `d_n`, `w_n`, `connector_s_mean` |
| `tf_demand_buildings.parquet` | `building_id`, `d_i`, `w_i`, `snap_node_id`, `connector_s` |
| `tf_facilities_existing.parquet` | `facility_id`, `K_<S>` per capacity scenario |
| `tf_facilities_existing_daily.parquet` | `facility_id`, `K_DAILY`, `in_daily_supply` (everyday role) |
| `tf_candidates.parquet` | `candidate_id`, `candidate_type`, `os_id`, `area_m2`, `dK_<S>`, `q_j` = `q_dev` + `q_acq` + `q_clear`, `audit_class`, `ownership_class`, `unit_id`, `ilce_key`, `implementation_instrument`, scenario flags |
| `tf_od_node_facility.parquet` | `node_id`, `facility_id`, `cost_s_N0`, `cost_s_N1`, `cost_s_N2` (undisrupted, degraded, closure networks) |
| `manifests/thesis_final_inputs.json` | SHA-256 of the input set (one level up, under `03_data_repository/manifests/`) |

At node level the cost is \(c_{nj} = \text{cost}(n,j) + \text{connector}(n)\); at building level
\(c_{ij} = \text{cost}(n(i),j) + \text{connector}_i\), used to re-evaluate reported portfolios.

**Paper 01 interim inputs** (`adapters.paper01`, `03_data_repository/02_interim/paper01/`): building
demand and vulnerability, emergency capacity of existing sites, the pedestrian cost network, the
candidate screening classes and the create/upgrade candidates. This adapter re-routes the pedestrian
network with scipy's Dijkstra to all destinations within the access threshold, because the earlier OD
table did not contain costs to candidate sites.

`paretiz_core.adapters.available_sources()` reports which of the two input sets is present.

## Configuration of locations

| Variable | Used for |
|---|---|
| `PARETIZ_DATA_ROOT` | inputs (`03_data_repository/`) and run outputs (`06_analysis_outputs/final_runs/`) |
| `PARETIZ_PUBLISHED_DIR` | runs published to the platform |
| `PARETIZ_COMPUTE_POLICY` | per-machine compute policy for long runs |

The platform additionally reads its own copies of the neighbourhood table and candidate layers from
`platform/data/paper01/`, and the map layers listed in `platform/engine/spatial.py` under the data
root. With the variables unset the defaults are the repository checkout and `platform/.local/`, which
reproduces the original layout.

## Reproducing a run

1. Obtain the inputs from their owners and place them under `PARETIZ_DATA_ROOT`.
2. Install the version you want to reproduce (`git checkout v1.0.0`, `pip install -e ".[test]"`).
3. Run with the seeds, settings and normalisation recorded in the original run's
   `manifest_pre_run.json` and `result_contract.json`.
4. Compare the new contract with the original: input hashes, evaluator policy name and hash, the
   per-seed fronts and the gates. The evaluator is deterministic for a given instance and seed list;
   the contract records the environment (Python, platform, package versions, HiGHS version, thread
   caps) because floating-point results can differ across library versions.

With the study data present, `python -m pytest` also runs the tests listed in
`platform/tests/conftest.py`; `PARETIZ_REQUIRE_STUDY_DATA=1` turns missing inputs into an error
instead of a skip.

## Using another study area

- Build the instance from your own tables (see above). Network OD costs are mandatory.
- Use a metric projected CRS for all distances and areas. The shipped gate configuration expects
  EPSG:5253 (TUREF / TM27, the original study area's CRS); change the value in
  `paretiz_core/gates.py` and in the platform's spatial engines for another region.
- The platform's map layers, district and neighbourhood names, standards (for example the 10 m² per
  person planning standard) and the Turkish place-name handling are specific to the original study;
  adapting the platform to another city means replacing those layer definitions and labels.
