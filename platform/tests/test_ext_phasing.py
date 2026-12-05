"""Unit and HTTP contract tests for portfolio phasing (/api/v1/ext/phasing/*)."""

from __future__ import annotations

import csv
import io
from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.ext_phasing import (  # noqa: E402
    greedy_order_by_gain_per_cost,
    order_by_robustness,
    pack_candidates_into_phases,
    resolve_budget_shares,
    round_robin_by_district,
)

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    client = None
    TEST_CLIENT_AVAILABLE = False


class BudgetSharesValidationTests(unittest.TestCase):
    def test_valid_n_phases_equal_shares(self):
        for k in range(2, 7):
            shares = resolve_budget_shares(n_phases=k)
            self.assertEqual(len(shares), k)
            self.assertAlmostEqual(sum(shares), 1.0, places=9)

    def test_invalid_n_phases_raises(self):
        for bad in (1, 0, -2, 7, True, "abc"):
            with self.assertRaises(ValueError):
                resolve_budget_shares(n_phases=bad)

    def test_custom_shares_must_sum_to_one(self):
        shares = resolve_budget_shares(budget_shares=[0.5, 0.3, 0.2])
        self.assertEqual(len(shares), 3)
        self.assertAlmostEqual(sum(shares), 1.0, places=9)

        for bad in ([0.5, 0.4], [0.6, 0.6], [1.0], [0.2] * 7, [0.5, 0.5, 0.0], [0.5, -0.1, 0.6]):
            with self.assertRaises(ValueError):
                resolve_budget_shares(budget_shares=bad)

    def test_n_phases_and_shares_length_mismatch_raises(self):
        with self.assertRaises(ValueError):
            resolve_budget_shares(n_phases=2, budget_shares=[0.4, 0.3, 0.3])


class PackingUnitTests(unittest.TestCase):
    @staticmethod
    def _cands(costs):
        return [{"candidate_id": f"CRE{i:05d}", "cost_proxy": c} for i, c in enumerate(costs, start=1)]

    @staticmethod
    def _flat_ids(packed):
        return [c["candidate_id"] for ph in packed["phases"] for c in ph["candidates"]]

    def test_first_fit_in_order(self):
        # Total = 100, phase budgets = [50, 50]
        # CRE00001 (20) -> P1 (rem 30)
        # CRE00002 (40) -> doesn't fit P1 (rem 30), goes to P2 (rem 10)
        # CRE00003 (30) -> fits P1 (rem 0)
        # CRE00004 (10) -> fits P2 (rem 0)
        cands = self._cands([20, 40, 30, 10])
        packed = pack_candidates_into_phases(cands, [0.5, 0.5])
        self.assertEqual(packed["n_overrun_phases"], 0)
        self.assertEqual(packed["phases"][0]["candidate_ids"], ["CRE00001", "CRE00003"])
        self.assertEqual(packed["phases"][1]["candidate_ids"], ["CRE00002", "CRE00004"])
        self.assertEqual(sorted(self._flat_ids(packed)), [c["candidate_id"] for c in cands])

    def test_single_candidate_exceeding_budget_gets_own_overrun_phase(self):
        # Total = 100, phase budgets = [50, 50]; CRE00001=60 exceeds 50
        cands = self._cands([60, 20, 20])
        packed = pack_candidates_into_phases(cands, [0.5, 0.5])
        self.assertEqual(packed["n_overrun_phases"], 1)
        p1, p2 = packed["phases"]
        self.assertTrue(p1["overrun"])
        self.assertEqual(p1["overrun_reason"], "exceeds_phase_budget")
        self.assertEqual(p1["candidate_ids"], ["CRE00001"])
        self.assertAlmostEqual(p1["overrun_amount"], 10.0)
        self.assertFalse(p2["overrun"])
        self.assertEqual(p2["candidate_ids"], ["CRE00002", "CRE00003"])
        self.assertEqual(sorted(self._flat_ids(packed)), [c["candidate_id"] for c in cands])

    def test_residual_overflow_never_drops_candidate(self):
        # Total = 100, phase budgets = [50, 50]; 30->P1(rem 20), 30->P2(rem 20); 40 fits a phase
        # budget alone but no phase has room (fragmentation): it joins an open phase with an
        # overrun flag instead of opening a third, nearly empty phase.
        cands = self._cands([30, 30, 40])
        packed = pack_candidates_into_phases(cands, [0.5, 0.5])
        self.assertEqual(packed["n_phases"], 2)
        host = [p for p in packed["phases"] if "CRE00003" in p["candidate_ids"]]
        self.assertEqual(len(host), 1)
        self.assertTrue(host[0]["overrun"])
        self.assertEqual(host[0]["overrun_reason"], "residual_overflow")
        self.assertEqual(sorted(self._flat_ids(packed)), [c["candidate_id"] for c in cands])

    def test_missing_cost_never_dropped_or_zero_filled(self):
        cands = self._cands([None, None])
        packed = pack_candidates_into_phases(cands, [0.5, 0.5])
        self.assertEqual(packed["cost_missing_count"], 2)
        self.assertIsNone(packed["total_cost_proxy"])
        self.assertIsNone(packed["phases"][0]["phase_cost"])
        self.assertEqual(sorted(self._flat_ids(packed)), ["CRE00001", "CRE00002"])


class OrderingUnitTests(unittest.TestCase):
    def test_greedy_ordering_on_fake_gain_function(self):
        # Three demand units U1(100), U2(80), U3(50).
        # A covers {U1, U2} (gain 180), cost 10 => ratio 18.0
        # B covers {U1} (gain 100), cost 4 => ratio 25.0 (picked 1st!)
        # After B is placed, U1 is covered:
        # A marginal covers {U2} (gain 80), cost 10 => ratio 8.0
        # C covers {U3} (gain 50), cost 5 => ratio 10.0 (picked 2nd!)
        # D has missing cost => placed last, never dropped.
        coverage = {
            "A": {"U1": 100.0, "U2": 80.0},
            "B": {"U1": 100.0},
            "C": {"U3": 50.0},
            "D": {"U2": 80.0},
        }
        costs = {"A": 10.0, "B": 4.0, "C": 5.0, "D": None}

        def marginal_gain(cid: str, placed: set[str]) -> float:
            already = set().union(*(coverage[p].keys() for p in placed)) if placed else set()
            return sum(val for u, val in coverage[cid].items() if u not in already)

        ordered = greedy_order_by_gain_per_cost(["A", "B", "C", "D"], costs, marginal_gain)
        self.assertEqual([r["candidate_id"] for r in ordered], ["B", "C", "A", "D"])
        self.assertAlmostEqual(ordered[0]["marginal_gain_per_cost"], 25.0)
        self.assertAlmostEqual(ordered[1]["marginal_gain_per_cost"], 10.0)
        self.assertAlmostEqual(ordered[2]["marginal_gain_per_cost"], 8.0)
        self.assertIsNone(ordered[3]["marginal_gain_per_cost"])

    def test_robustness_and_district_round_robin(self):
        items = [
            {"candidate_id": "C1", "ilce": "KONAK", "selection_frequency": 0.2},
            {"candidate_id": "C2", "ilce": "KONAK", "selection_frequency": 0.9},
            {"candidate_id": "C3", "ilce": "BUCA", "selection_frequency": 0.5},
            {"candidate_id": "C4", "ilce": "BUCA", "selection_frequency": None},
        ]
        rob = order_by_robustness(items)
        self.assertEqual([x["candidate_id"] for x in rob], ["C2", "C3", "C1", "C4"])

        rr = round_robin_by_district(items, ["BUCA", "KONAK"])
        self.assertEqual([x["candidate_id"] for x in rr], ["C3", "C2", "C4", "C1"])


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class PhasingApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.status = client.get("/api/v1/ext/phasing/status").json()
        cls.run_id = None
        cls.solution_id = None
        cls.candidate_ids = []

        runs_resp = client.get("/api/v1/final-runs")
        if runs_resp.status_code != 200:
            return
        runs = [r for r in (runs_resp.json().get("runs") or []) if not r.get("load_error")]
        if not runs:
            return
        preferred = next((r for r in runs if not r.get("superseded")), runs[0])
        cls.run_id = preferred["run_id"]
        front_resp = client.get(f"/api/v1/final-runs/{cls.run_id}/front")
        if front_resp.status_code != 200:
            return
        sols = front_resp.json().get("solutions") or []
        picked = next((s for s in sols if 4 <= len(s.get("ids") or []) <= 60), None)
        if picked is None:
            picked = next((s for s in sols if len(s.get("ids") or []) > 0), None)
        if picked:
            cls.solution_id = picked["id"]
            cls.candidate_ids = list(picked["ids"])

    def test_status_endpoint(self):
        self.assertEqual(self.status["min_phases"], 2)
        self.assertEqual(self.status["max_phases"], 6)
        self.assertEqual(self.status["cost_unit"], "relative_proxy_only")
        self.assertEqual(len(self.status["rules"]), 4)
        self.assertEqual(self.status["provenance"]["status"], "exploratory")

    def test_unknown_run_and_solution_return_404(self):
        r = client.post("/api/v1/ext/phasing/plan", json={"run_id": "NO_SUCH_RUN_123", "solution_id": "S0001"})
        self.assertEqual(r.status_code, 404)
        if self.run_id:
            r2 = client.post("/api/v1/ext/phasing/plan", json={"run_id": self.run_id, "solution_id": "S_MISSING_999"})
            self.assertEqual(r2.status_code, 404)

    def test_validation_422(self):
        rid = self.run_id or "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"
        sid = self.solution_id or "S0001"
        url = "/api/v1/ext/phasing/plan"
        self.assertEqual(client.post(url, json={"run_id": rid, "solution_id": sid, "n_phases": 1}).status_code, 422)
        self.assertEqual(client.post(url, json={"run_id": rid, "solution_id": sid, "n_phases": 7}).status_code, 422)
        self.assertEqual(client.post(url, json={"run_id": rid, "solution_id": sid, "budget_shares": [0.5, 0.4]}).status_code, 422)
        self.assertEqual(client.post(url, json={"run_id": rid, "solution_id": sid, "rule": "optimal"}).status_code, 422)
        if self.solution_id:
            self.assertEqual(client.post(url, json={"run_id": rid, "solution_id": sid, "rule": "kullanici"}).status_code, 422)

    def test_real_portfolio_plan_and_compare_and_csv(self):
        if not (self.run_id and self.solution_id and self.candidate_ids):
            raise unittest.SkipTest("Yayımlanmış boş olmayan portföy bulunamadı")

        probe = client.post(
            "/api/v1/ext/phasing/plan",
            json={"run_id": self.run_id, "solution_id": self.solution_id, "rule": "saglamlik", "n_phases": 3},
        )
        if probe.status_code == 503:
            raise unittest.SkipTest(f"aday/OD verisi yok: {probe.json().get('detail')}")
        self.assertEqual(probe.status_code, 200, probe.text)

        expected_set = set(self.candidate_ids)
        for rule in ("saglamlik", "erisim_maliyet", "ilce_dengesi", "kullanici"):
            body = {"run_id": self.run_id, "solution_id": self.solution_id, "rule": rule, "n_phases": 3}
            if rule == "kullanici":
                body["custom_order"] = list(reversed(self.candidate_ids))
            resp = client.post("/api/v1/ext/phasing/plan", json=body)
            self.assertEqual(resp.status_code, 200, resp.text)
            data = resp.json()
            self.assertEqual(data["cost_unit"], "relative_proxy_only")
            self.assertEqual(data["provenance"]["status"], "exploratory")

            placed_ids = [cid for ph in data["phases"] for cid in ph["candidate_ids"]]
            self.assertEqual(len(placed_ids), len(self.candidate_ids), f"rule={rule} lost/duplicated candidates")
            self.assertEqual(set(placed_ids), expected_set)

            # Cumulative newly served persons must be non-decreasing across phases
            prev_new = -1.0
            for ph in data["phases"]:
                self.assertEqual(sum(ph["district_counts"].values()), ph["n_candidates"])
                band600 = next(x for x in ph["cumulative_totals"] if x["threshold_s"] == 600)
                if band600["pop_new"] is not None:
                    self.assertGreaterEqual(band600["pop_new"] + 1e-6, prev_new)
                    prev_new = band600["pop_new"]

        cmp_resp = client.post(
            "/api/v1/ext/phasing/compare-rules",
            json={"run_id": self.run_id, "solution_id": self.solution_id, "n_phases": 3},
        )
        self.assertEqual(cmp_resp.status_code, 200, cmp_resp.text)
        cmp_data = cmp_resp.json()
        self.assertEqual(set(cmp_data["curves"].keys()), {"saglamlik", "erisim_maliyet", "ilce_dengesi", "kullanici"})

        csv_resp = client.post(
            "/api/v1/ext/phasing/plan.csv",
            json={"run_id": self.run_id, "solution_id": self.solution_id, "rule": "saglamlik", "n_phases": 3},
        )
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("text/csv", csv_resp.headers.get("content-type", ""))
        rows = list(csv.DictReader(io.StringIO(csv_resp.text.lstrip("\ufeff"))))
        self.assertEqual(len(rows), len(self.candidate_ids))
        self.assertEqual({r["candidate_id"] for r in rows}, expected_set)


if __name__ == "__main__":
    unittest.main()
