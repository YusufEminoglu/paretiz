"""paretiz_core on a synthetic instance: contract rules, evaluator vs. literal MILP, exact front, NSGA-II, gates.

No data is needed; every number is generated here.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("PARETIZ_RAM_GUARD", "0")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))

from synthetic_portfolio import synthetic_instance  # noqa: E402

from paretiz_core.contract import ContractError, build_instance  # noqa: E402
from paretiz_core.evaluator import Evaluator, cvar  # noqa: E402
from paretiz_core.exact import enumerate_reference, fixed_portfolio_milp  # noqa: E402
from paretiz_core.gates import GATES, evaluate_gates  # noqa: E402
from paretiz_core.metrics import nondominated_mask, payoff_box  # noqa: E402
from paretiz_core.nsga2 import NSGA2Settings, merge_seeds, run_nsga2  # noqa: E402


@pytest.fixture(scope="module")
def inst():
    return synthetic_instance(n_demand=25, n_create=5, n_upgrade=2)


def _kwargs(**over):
    base = dict(name="t", demand_ids=["a", "b"], d=[10.0, 5.0], w=[1.0, 1.0], facility_ids=["P", "N"],
                facility_kind=["existing", "create_site"], base_cap=[8.0, 0.0], cand_ids=["C1"], cand_kind=["create"],
                cand_facility_ids=["N"], cand_dk=[10.0], cand_q=[1.0], cand_audit=["model_eligible"],
                od_demand_ids=["a", "a", "b", "b"], od_facility_ids=["P", "N", "P", "N"], od_cost=[100.0, 50.0, 80.0, 200.0],
                budget=1.0, access_threshold=600.0, profile="p", scenario="s", cost_source="network")
    base.update(over)
    return base


def test_contract_refuses_euclidean_costs():
    with pytest.raises(ContractError):
        build_instance(**_kwargs(cost_source="euclidean"))


def test_contract_refuses_negative_costs():
    with pytest.raises(ContractError):
        build_instance(**_kwargs(od_cost=[100.0, -1.0, 80.0, 200.0]))


def test_tiny_instance_by_hand():
    inst = build_instance(**_kwargs())
    ev = Evaluator(inst)
    e0 = ev.evaluate(np.array([0], dtype=np.int8))
    # only park P (capacity 8) is open: 8 of 15 people served, 7 unmet
    assert e0.served == pytest.approx(8.0)
    assert e0.U == pytest.approx(7.0)
    e1 = ev.evaluate(np.array([1], dtype=np.int8))
    assert e1.U == pytest.approx(0.0)
    assert e1.Q == pytest.approx(1.0)


def test_cvar_matches_definition():
    costs = np.array([10.0, 20.0, 30.0, 40.0])
    flows = np.array([1.0, 1.0, 1.0, 1.0])
    r, var = cvar(costs, flows, 0.5)
    assert var == pytest.approx(20.0)
    assert r == pytest.approx(35.0)          # mean of the worst half


def test_evaluator_equals_literal_milp(inst):
    ev = Evaluator(inst)
    rng = np.random.default_rng(0)
    for _ in range(5):
        y = (rng.random(inst.n_candidate) < 0.4).astype(np.int8)
        e = ev.evaluate(y)
        m = fixed_portfolio_milp(inst, y)
        assert e.U == pytest.approx(m["U"], rel=1e-6, abs=1e-5)
        assert e.C == pytest.approx(m["C"], rel=1e-6, abs=1e-5)


def test_exact_front_and_nsga2(inst):
    ev = Evaluator(inst)
    ref = enumerate_reference(inst, evaluator=ev)
    front = ref["F"][ref["pareto_mask"]]
    assert len(front) > 0 and nondominated_mask(front).all()
    norm = payoff_box(inst, ev, ref["F"])
    res = run_nsga2(inst, seeds=(1, 2), settings=NSGA2Settings(pop_size=16, n_gen=8), normalisation=norm, evaluator=ev)
    merged = merge_seeds(res)
    assert merged["n_completed_seeds"] == 2
    assert nondominated_mask(merged["F"]).all()
    # every NSGA-II point is budget-feasible
    assert (merged["Y"] @ inst.cand_q <= inst.budget + 1e-9).all()


def test_gates_fail_closed_on_empty_payload():
    res = evaluate_gates({})
    assert [g["gate_id"] for g in res["gates"]] == [g for g, _ in GATES]
    assert res["research_result_ready"] is False
    assert res["passed_count"] < res["total_count"]
