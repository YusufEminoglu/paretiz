# PARETİZ

PARETİZ selects **portfolios of park interventions** (new parks and upgrades of existing parks) when
park capacity is limited and access is measured on the pedestrian network. It has two parts that share
one evaluation policy.

<div class="grid cards" markdown>

- **Model core: `paretiz_core`**

    ---

    A Python package. Every portfolio is evaluated by one lexicographic, capacity-constrained
    allocation of demand to parks over a network OD matrix. Four objectives are minimised: weighted
    unmet demand \(U\), mean access cost per served person \(\bar C\), the CVaR of access cost \(R\)
    and a relative implementation cost \(Q\). NSGA-II searches the portfolio space; exact MILP
    references and classical location models run on the same evaluator.

    [The model](model/index.md)

- **Planning-support platform**

    ---

    A FastAPI service with a MapLibre web client that reads published runs. It offers decision,
    scenario, spatial-analysis and GIS tools, in Turkish and English. It never computes a final result
    and never picks a single winning portfolio.

    [The platform](platform/index.md) · [HTTP API](api/index.md)

</div>

## Design rules

- **Network costs only.** The problem contract refuses any OD cost that is not a network cost; there is
  no Euclidean fallback.
- **One evaluator.** NSGA-II, the exact references, the baselines and the platform use the same
  allocation policy, so their numbers are comparable.
- **Missing is not zero.** A value that cannot be computed is reported as missing ("no data"), never
  filled with zero or an average.
- **Honest labels.** A point is called optimal only when the solver proves it; NSGA-II fronts are
  heuristic approximations; a run is *research-result ready* only when all ten acceptance gates pass.
- **No single winner.** The platform describes, compares and filters non-dominated portfolios. The
  choice stays with the planner.

## No data in this repository

The İzmir study inputs used during development belong to their owners, mainly İzmir Metropolitan
Municipality (İBB), and are not distributed. The code, the tests and these pages work without them.
See [Data and reproducibility](data.md) for the input contract and for running PARETİZ on another
study area.

## Türkçe

PARETİZ, sınırlı park kapasitesi altında ve yaya ağı üzerinden ölçülen erişimle park müdahalesi
portföyleri seçmek için bir model (`paretiz_core`) ve bir planlama destek platformudur. Platform
araçlarının Türkçe anlatımı [Araçlar](platform/araclar.md), HTTP arayüzünün Türkçe kılavuzu
[HTTP arayüzü kılavuzu](api/kilavuz.md) sayfasındadır. Depoda veri yoktur; İzmir girdileri
sahiplerine, başta İzmir Büyükşehir Belediyesi'ne aittir.
