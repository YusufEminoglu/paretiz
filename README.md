# PARETİZ

Documentation: <https://geophilo1.gitlab.io/paretiz/> · Code: <https://github.com/YusufEminoglu/paretiz> (mirror: <https://gitlab.com/geophilo1/paretiz>)

PARETİZ is a model and a planning-support platform for choosing **portfolios of park interventions**
(new parks and upgrades of existing ones) when park capacity is limited and access is measured on the
pedestrian network.

The repository has two parts:

- **`paretiz_core`** (`src/paretiz_core/`), a Python package with the optimisation model. Every portfolio
  is evaluated by one lexicographic, capacity-constrained allocation of demand to parks over a network
  origin–destination (OD) matrix, which gives four objectives to minimise:
  vulnerability-weighted unmet demand (U), mean network access cost per served person (C̄), the
  conditional value-at-risk of access cost (R = CVaR<sub>0.90</sub>) and a relative implementation cost (Q).
  The search uses NSGA-II with a budget repair; exact references (HiGHS MILP, ε-constraint with
  AUGMECON2, complete enumeration on reduced instances) and classical baselines (MCLP, p-median,
  p-center) run on the same evaluator. Each run writes a sealed manifest and a JSON result contract
  that is checked against ten acceptance gates.
- **The platform** (`platform/`), a FastAPI service with a MapLibre web client that reads published
  runs and lets planners explore them. It never computes a final result and never picks a single
  winning portfolio. Its tools fall into four groups: decision and portfolio (decision room,
  robustness atlas, equity, budget curve, phasing, feasibility, dossier and slide deck), scenario and
  impact (combined scenario, quick impact of a new or closed park, network disruption, shade and cool
  walking routes, 3D site view), spatial analysis (hot spots, park gaps, zonal summaries, district
  comparison, neighbourhood cards) and GIS tools (attribute table, query builder, thematic maps,
  OGC API – Features, data import, plan notes, map sheets, data catalogue).

## What is not included

**No data.** The study inputs used to develop PARETİZ (İzmir Functional Urban Region: buildings,
population, parks, the pedestrian network and the published runs) belong to their owners, mainly
İzmir Metropolitan Municipality (İBB), and are not distributed. Results for İzmir can be reproduced
only with access to those inputs. The code, the tests and the documentation run without them;
tests that read the study data are skipped automatically when it is absent.

To use PARETİZ elsewhere, build a problem instance from your own demand points, parks, candidate sites
and network OD costs (see *Data and reproducibility* in the documentation).

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate                      # Windows: .venv\Scripts\activate
python -m pip install -e ".[test]"        # core + platform + test dependencies
python -m pytest                          # data-independent suite; study-data tests are skipped
python examples/synthetic_portfolio.py    # evaluate, enumerate and search a synthetic instance
```

Start the platform (it listens on the loopback interface only):

```bash
python -m pip install -e ".[platform]"
python -m uvicorn api.main:app --app-dir platform --host 127.0.0.1 --port 8765
```

Then open <http://127.0.0.1:8765/>. Without study data and published runs the interface starts, and
its tools report which data or published runs are missing instead of showing numbers. On Windows, `platform/start_local.ps1` starts the same
server at below-normal priority.

Python 3.11 or newer is required.

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `PARETIZ_DATA_ROOT` | Root that holds `03_data_repository/` (inputs) and `06_analysis_outputs/` (runs) | the repository checkout |
| `PARETIZ_PUBLISHED_DIR` | Published final runs read by the platform | `platform/.local/published` |
| `PARETIZ_COMPUTE_POLICY` | JSON file with per-machine priority, affinity and RAM guards for long runs | built-in conservative defaults |
| `PARETIZ_AUTH_FILE` | HTTP Basic user file; when set, the platform accepts non-local clients with credentials | unset (loopback only) |
| `PARETIZ_REPOSITORY_URL` | Written into run manifests as `engine.repository_url` | unset |
| `PARETIZ_WARMUP` | `0` disables the platform's background warm-up | `1` |

The platform's own local stores (notes, decision log, sessions, uploads, run registry) have further
variables, listed in the documentation. Leaving every variable unset keeps the default behaviour.

## Documentation

The documentation site is built with MkDocs (`python -m pip install -e ".[docs]"`, then
`mkdocs serve`). It covers the model, the platform tools (English and Turkish), the HTTP API, the
data contract and how to cite.

## Citation

If you use PARETİZ, please cite the software (see `CITATION.cff`):

> Eminoğlu, Y. (2026). *PARETİZ: capacity-constrained, network-based multi-objective park intervention
> portfolios and planning-support platform* (Version 1.0.0) [Computer software].

## Licence

BSD-3-Clause, © 2026 Yusuf Eminoğlu. Bundled third-party libraries and fonts keep their own licences;
see `NOTICE`.

---

## Türkçe özet

PARETİZ, park kapasitesinin sınırlı olduğu ve erişimin yaya ağı üzerinde ölçüldüğü durumda park
müdahalesi portföyleri (yeni park ve mevcut parkın iyileştirilmesi) seçmek için geliştirilmiş bir model
ve planlama destek platformudur. `paretiz_core` paketi her portföyü tek bir sözlüksel, kapasite kısıtlı
atamayla değerlendirir ve dört amacı (karşılanmayan ağırlıklı talep U, kişi başı ortalama ağ maliyeti
C̄, erişim maliyetinin CVaR değeri R, göreli uygulama maliyeti Q) NSGA-II ile, küçük örneklerde kesin
MIP referanslarıyla birlikte arar. Platform (FastAPI + MapLibre) yayımlanmış koşuları okur; karar ve
portföy, senaryo ve etki, mekânsal analiz ve CBS araçları sunar, tek bir "en iyi" çözüm seçmez.

Depoda veri yoktur. İzmir girdileri sahiplerine, başta İzmir Büyükşehir Belediyesi'ne aittir; İzmir
sonuçları ancak bu girdilere erişimle yeniden üretilebilir. Kod, testler ve belgeler veri olmadan
çalışır.
