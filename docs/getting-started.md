# Getting started

## Install

Python 3.11 or newer is required. From a checkout of the repository:

```bash
python -m venv .venv
. .venv/bin/activate                      # Windows: .venv\Scripts\activate
python -m pip install -e .                # model core only
python -m pip install -e ".[geo]"         # + geopandas/shapely for the spatial input adapters
python -m pip install -e ".[platform]"    # + FastAPI, MapLibre platform dependencies
python -m pip install -e ".[test]"        # everything above + pytest
python -m pip install -e ".[docs]"        # MkDocs for these pages
```

The core depends on numpy, scipy, pandas, pyarrow, HiGHS (`highspy`), OR-Tools, pymoo and psutil.

## Run the tests

```bash
python -m pytest
```

The suite runs without the study data. Tests that read the private İzmir inputs are listed in
`platform/tests/conftest.py`; they are skipped with the reason "needs the private study data" when
those inputs are missing.

## A synthetic instance

`examples/synthetic_portfolio.py` builds a random instance (40 demand points, 3 existing parks,
6 candidate park sites, 3 upgrades), evaluates the status quo, enumerates the exact four-objective
front and runs a short NSGA-II search:

```bash
python examples/synthetic_portfolio.py
```

The core calls, in short:

```python
import numpy as np
from paretiz_core.contract import build_instance
from paretiz_core.evaluator import Evaluator
from paretiz_core.exact import enumerate_reference
from paretiz_core.metrics import payoff_box
from paretiz_core.nsga2 import NSGA2Settings, run_nsga2, merge_seeds

inst = build_instance(...)                     # demand, parks, candidates, network OD costs, budget
ev = Evaluator(inst)                           # the common evaluation policy
e = ev.evaluate(np.zeros(inst.n_candidate, dtype=np.int8))
print(e.U, e.C, e.R, e.Q)                      # status quo objectives

ref = enumerate_reference(inst, evaluator=ev)  # exact front (reduced instances, <= 22 candidates)
norm = payoff_box(inst, ev, ref["F"])          # fixed normalisation for hypervolume
seeds = run_nsga2(inst, seeds=range(1, 11), settings=NSGA2Settings(), normalisation=norm, evaluator=ev)
front = merge_seeds(seeds)                     # merged, dominance-cleaned front
```

For a complete run with manifest, exact reference, baselines, quality metrics and gates, use
`paretiz_core.runner.run`, which writes a run directory with the result contract (see
[Gates and result contract](model/contract.md)).

## Start the platform

```bash
python -m uvicorn api.main:app --app-dir platform --host 127.0.0.1 --port 8765
```

Open <http://127.0.0.1:8765/>. The interactive API documentation is at `/docs` and the OpenAPI
contract at `/openapi.json`. Without study data and published runs the interface opens and its tools
report which inputs or published runs are missing. On Windows, `platform\start_local.ps1` starts the same server at below-normal
priority; `platform\deploy\windows\kur_hizmet.ps1` registers it as a scheduled task (administrator
PowerShell; read the script first).

Run outputs are made visible to the platform by an explicit publish step:

```bash
cd platform
python -m etl publish <run directory>
```

See [Configuration and deployment](platform/configuration.md) for locations and access control.
