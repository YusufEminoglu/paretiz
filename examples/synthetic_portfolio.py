"""A synthetic instance end to end: evaluate a portfolio, enumerate the exact front, run NSGA-II.

Everything here is made up (random demand points, parks and walking costs); it needs no data.

    python examples/synthetic_portfolio.py
"""

from __future__ import annotations

import os

import numpy as np

os.environ.setdefault("PARETIZ_RAM_GUARD", "0")

from paretiz_core.contract import build_instance  # noqa: E402
from paretiz_core.evaluator import Evaluator  # noqa: E402
from paretiz_core.exact import enumerate_reference  # noqa: E402
from paretiz_core.metrics import payoff_box  # noqa: E402
from paretiz_core.nsga2 import NSGA2Settings, merge_seeds, run_nsga2  # noqa: E402


def synthetic_instance(seed: int = 7, n_demand: int = 40, n_existing: int = 3, n_create: int = 6, n_upgrade: int = 3):
    rng = np.random.default_rng(seed)
    demand_xy = rng.uniform(0, 2000, size=(n_demand, 2))          # metres
    site_xy = rng.uniform(0, 2000, size=(n_existing + n_create, 2))
    demand_ids = [f"D{i:03d}" for i in range(n_demand)]
    facility_ids = [f"F{j:02d}" for j in range(n_existing + n_create)]
    facility_kind = ["existing"] * n_existing + ["create_site"] * n_create
    base_cap = [float(rng.integers(150, 400)) for _ in range(n_existing)] + [0.0] * n_create
    # candidates: one "create" per new site, one "upgrade" for some existing parks
    cand_ids, cand_kind, cand_fac, cand_dk, cand_q = [], [], [], [], []
    for j in range(n_existing, n_existing + n_create):
        cand_ids.append(f"CRE{j:03d}"); cand_kind.append("create"); cand_fac.append(facility_ids[j])
        cand_dk.append(float(rng.integers(100, 300))); cand_q.append(float(rng.uniform(1.0, 3.0)))
    for j in range(n_upgrade):
        cand_ids.append(f"UPG{j:03d}"); cand_kind.append("upgrade"); cand_fac.append(facility_ids[j])
        cand_dk.append(float(rng.integers(50, 150))); cand_q.append(float(rng.uniform(0.3, 1.0)))
    # walking cost in seconds: 1.2 x straight-line distance at 1.3 m/s (a stand-in for a network OD matrix)
    od_d, od_f, od_c = [], [], []
    for i, p in enumerate(demand_xy):
        for j, s in enumerate(site_xy):
            od_d.append(demand_ids[i]); od_f.append(facility_ids[j])
            od_c.append(1.2 * float(np.hypot(*(p - s))) / 1.3)
    return build_instance(
        name="synthetic", demand_ids=demand_ids, d=rng.integers(20, 120, n_demand).astype(float),
        w=rng.uniform(1.0, 2.0, n_demand), facility_ids=facility_ids, facility_kind=facility_kind, base_cap=base_cap,
        cand_ids=cand_ids, cand_kind=cand_kind, cand_facility_ids=cand_fac, cand_dk=cand_dk, cand_q=cand_q,
        cand_audit=["model_eligible"] * len(cand_ids), od_demand_ids=od_d, od_facility_ids=od_f, od_cost=od_c,
        budget=0.5 * float(sum(cand_q)), access_threshold=900.0, profile="adult_generic_v1", scenario="synthetic",
        cost_source="network",   # the contract refuses anything else; here the costs are synthetic by construction
    )


def main() -> None:
    inst = synthetic_instance()
    ev = Evaluator(inst)
    status_quo = ev.evaluate(np.zeros(inst.n_candidate, dtype=np.int8))
    print(f"status quo: U={status_quo.U:.1f} C={status_quo.C:.1f} s R={status_quo.R:.1f} s Q={status_quo.Q:.2f}")

    ref = enumerate_reference(inst, evaluator=ev)
    print(f"exact reference: {int(ref['pareto_mask'].sum())} non-dominated portfolios")

    norm = payoff_box(inst, ev, ref["F"])
    seeds = run_nsga2(inst, seeds=(1, 2, 3), settings=NSGA2Settings(pop_size=24, n_gen=15), normalisation=norm, evaluator=ev)
    merged = merge_seeds(seeds)
    print(f"NSGA-II (3 seeds): {len(merged['F'])} non-dominated portfolios")


if __name__ == "__main__":
    main()
