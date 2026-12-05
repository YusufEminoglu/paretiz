# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/).

## [1.0.0] - 2026-12-05

First public release: the model core (`paretiz_core` 1.0.0) and the planning-support platform
(PARETİZ 3.0.0). No data are included.

### Model core (`paretiz_core`)

- Canonical problem instance with validation: network OD costs only (no Euclidean fallback),
  unreachable and above-threshold pairs dropped and counted, audit classes for candidates,
  `connect` interventions kept outside the decision space.
- Common evaluation policy: lexicographic, capacity-constrained allocation (U, then total cost,
  then minimum CVaR on the optimal face), reporting U, C̄ (mean cost per served person),
  R = CVaR<sub>α</sub> (α = 0.90 by default) and Q; exact speed-ups (block decomposition,
  memoisation, closed-form blocks, optional min-cost-flow engine).
- Exact references on HiGHS: literal fixed-portfolio MILP, lexicographic MILP, ε-constraint (U, Q)
  front with AUGMECON2, complete enumeration of reduced instances and the payoff matrix.
- MCLP, p-median and p-center baselines re-scored with the common evaluator.
- NSGA-II portfolio search (pymoo) with density sampling, budget repair with seeded tie-breaking,
  Deb's feasibility rules, an external archive, checkpoints and merged multi-seed fronts.
- Quality and stability metrics: hypervolume, IGD+, additive ε, coverage, reference recovery,
  selection frequency, Jaccard similarity.
- Sealed run manifests, the result contract (schema 1.2; 1.0 and 1.1 still readable) and ten
  acceptance gates that decide `research_result_ready`.

### Planning-support platform (PARETİZ 3.0.0)

- FastAPI service with a MapLibre web client, Turkish and English interface, loopback-only by
  default and optional HTTP Basic access with PBKDF2-hashed users.
- Read-only adapter for published runs with contract validation and hash checks; an explicit,
  atomic publish step (`python -m etl publish`).
- Decision and portfolio tools: decision room (aspiration levels, bounds, trade-offs, stakeholder
  profiles, weight robustness, similar portfolios, baselines, hash-chained decision log), decision
  dashboard, robustness atlas, equity impact, green-space standards, phasing, budget–gain curve,
  allocation flows, park capacity pressure, feasibility, 3D Pareto front, implementation monitoring
  and an evidence explorer for gates and provenance.
- Scenario and impact tools: combined scenario, quick impact of a new or closed park, network
  disruption, shade and sun, cool walking routes, 3D site view and a story map.
- Spatial analysis tools: zonal summaries, hot spots (Getis-Ord Gi*, local Moran's I), park gaps,
  service bands, radial analytics, district comparison and neighbourhood cards with an atlas.
- GIS tools: attribute table, query builder, thematic maps, swipe comparison, bookmarks and print
  layout, measurement, data import, plan notes, multi-map view, map sheets at true scale, data
  catalogue and an OGC API – Features service with GeoPackage, GeoJSON and CSV exports.
- Outputs: portfolio scorecards and dossiers (PDF, DOCX, HTML), slide decks (PPTX), workbooks
  (XLSX), intervention sheets, delivery bundles (ZIP) and a self-contained offline dashboard.
- Every computed response carries a provenance block; missing values stay `null` ("no data") and
  are never filled with zeros.
