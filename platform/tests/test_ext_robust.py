"""HTTP and unit tests for the Robustness Atlas extension (/api/v1/ext/robust/*)."""

from __future__ import annotations

import csv
import io
from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.ext_robust import (
    build_dual_role_candidates,
    build_robust_matrix,
    classify_candidate,
    compact_cross_eval_arrays,
    compute_front_selection_shares,
    matrix_to_csv,
    validate_threshold,
)

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


class RobustEngineUnitTests(unittest.TestCase):
    """Pure engine unit tests on tiny synthetic fixtures (no thesis data needed)."""

    def test_front_shares_and_pool_zeros_vs_missing(self):
        contract = {
            "pareto_solutions": [
                {"solution_id": "S1", "selected_candidate_ids": ["C1", "C2"]},
                {"solution_id": "S2", "selected_candidate_ids": ["C1"]},
            ],
            "stability": {
                "selection_frequency": {"C1": 1.0, "C2": 0.5, "C3": 0.0},
            },
        }
        shares, n_sol = compute_front_selection_shares(contract)
        self.assertEqual(n_sol, 2)
        self.assertAlmostEqual(shares["C1"], 1.0)
        self.assertAlmostEqual(shares["C2"], 0.5)
        self.assertAlmostEqual(shares["C3"], 0.0)
        self.assertNotIn("C_MISSING", shares)

    def test_matrix_shape_class_rules_and_null_never_zero(self):
        # C1: 0.75, 0.60 -> kararli at 0.5
        # C2: 0.60, 0.25 -> kosullu at 0.5
        # C3: 0.25, 0.00 -> nadir at 0.5
        # C4: 0.80, None (absent from s1 pool) -> kosullu at 0.5, NOT kararli, and shares["s1"] stays None!
        scen_base = {
            "key": "base", "factor": "base", "label_tr": "Temel", "label_en": "Base",
            "run_id": "R0", "merged_front": 4, "core_size": 1, "jaccard_core_vs_base": 1.0, "available": True,
            "shares": {"C1": 0.75, "C2": 0.60, "C3": 0.25, "C4": 0.80},
        }
        scen_s1 = {
            "key": "budget_05", "factor": "budget", "label_tr": "Bütçe %5", "label_en": "Budget 5%",
            "run_id": "R1", "merged_front": 4, "core_size": 1, "jaccard_core_vs_base": 0.5, "available": True,
            "shares": {"C1": 0.60, "C2": 0.25, "C3": 0.0},  # C4 absent -> None
        }
        meta = {
            "C1": {"kind": "create", "district": "BUCA", "unit_id": "U1", "lon": 27.15, "lat": 38.39},
            "C4": {"kind": "upgrade", "district": "KONAK", "unit_id": "U2", "lon": 27.13, "lat": 38.42},
        }
        mat = build_robust_matrix(
            [scen_base, scen_s1],
            threshold=0.5,
            seed_shares={"C1": 1.0, "C2": 0.8},
            base_core=["C1"],
            metadata=meta,
        )
        self.assertEqual(len(mat["scenarios"]), 2)
        self.assertEqual(len(mat["candidates"]), 4)
        self.assertEqual(mat["counts"], {"total": 4, "kararli": 1, "kosullu": 2, "nadir": 1, "base_core": 1})

        by_id = {r["candidate_id"]: r for r in mat["candidates"]}
        self.assertEqual(by_id["C1"]["class"], "kararli")
        self.assertEqual(by_id["C2"]["class"], "kosullu")
        self.assertEqual(by_id["C3"]["class"], "nadir")
        self.assertEqual(by_id["C4"]["class"], "kosullu")
        self.assertIsNone(by_id["C4"]["shares"]["budget_05"], "missing scenario share must stay None, never 0")
        self.assertIsNone(by_id["C4"]["seed_share"], "missing seed_share must stay None, never 0")

        # CSV keeps missing cells empty rather than "0"
        csv_text = matrix_to_csv(mat).lstrip("\ufeff")
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        csv_by_id = {r["candidate_id"]: r for r in rows}
        self.assertEqual(csv_by_id["C4"]["budget_05"], "")
        self.assertEqual(csv_by_id["C4"]["seed_share"], "")
        self.assertEqual(csv_by_id["C3"]["budget_05"], "0.0")

    def test_unavailable_scenario_excluded_from_classes(self):
        base = {"key": "base", "factor": "base", "label_tr": "Temel", "label_en": "Base", "run_id": "R0",
                "available": True, "shares": {"C1": 0.9, "C2": 0.2}}
        ok = {"key": "tau_420", "factor": "tau", "label_tr": "t", "label_en": "t", "run_id": "R1",
              "available": True, "shares": {"C1": 0.7, "C2": 0.6}}
        gone = {"key": "beta_0", "factor": "beta", "label_tr": "b", "label_en": "b", "run_id": "R2",
                "available": False, "shares": {}}
        mat = build_robust_matrix([base, ok, gone], threshold=0.5)
        by_id = {r["candidate_id"]: r for r in mat["candidates"]}
        self.assertEqual(by_id["C1"]["class"], "kararli")   # the unreadable scenario does not block it
        self.assertEqual(by_id["C2"]["class"], "kosullu")
        self.assertIsNone(by_id["C1"]["shares"]["beta_0"])   # still shown as Veri yok, never 0
        self.assertEqual(mat["classification_scenarios"], ["base", "tau_420"])
        self.assertEqual([e["key"] for e in mat["excluded_scenarios"]], ["beta_0"])
        self.assertEqual(mat["excluded_scenarios"][0]["run_id"], "R2")

    def test_contract_summary_cache_follows_mtime(self):
        import json
        import os
        import tempfile
        import time

        from engine import ext_robust

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "result_contract.json"
            def write(ids):
                path.write_text(json.dumps({"run_id": "RX", "pareto_solutions": [{"selected_candidate_ids": ids}]}), encoding="utf-8")
            write(["C1"])
            first = ext_robust._load_contract_summary("RX", str(path))
            write(["C2", "C3"])
            st = path.stat()
            os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
            second = ext_robust._load_contract_summary("RX", str(path))
            self.assertNotEqual(first["shares"], second["shares"])
            self.assertIs(second, ext_robust._load_contract_summary("RX", str(path)))

    def test_classify_candidate_edge_cases(self):
        self.assertEqual(classify_candidate({"a": 0.5, "b": 0.5}, ["a", "b"], 0.5), "kararli")
        self.assertEqual(classify_candidate({"a": 0.5, "b": None}, ["a", "b"], 0.5), "kosullu")
        self.assertEqual(classify_candidate({"a": None, "b": None}, ["a", "b"], 0.5), "nadir")
        self.assertEqual(classify_candidate({}, [], 0.5), "nadir")

    def test_validate_threshold_bounds(self):
        self.assertAlmostEqual(validate_threshold(0.05), 0.05)
        self.assertAlmostEqual(validate_threshold(0.95), 0.95)
        for bad in (0.04, 0.96, -0.1, float("nan"), "abc", True):
            with self.assertRaises(ValueError):
                validate_threshold(bad)

    def test_dual_role_compact_arrays_and_shared_candidates(self):
        arrays = compact_cross_eval_arrays([
            {
                "solution_id": "S0",
                "own": {"U": 100.0, "C": 320.0, "R": 580.0, "Q": 10.0},
                "other_role": {"U": 200.0, "C": 480.0, "R": 870.0, "Q": 8.0},
                "within_other_budget": True,
                "other_ids_not_in_other_pool": 1,
                "upgrades_without_effect_in_other_role": 0,
            }
        ])
        self.assertEqual(arrays["n"], 1)
        self.assertEqual(arrays["own"]["U"], [100.0])
        self.assertEqual(arrays["other"]["C"], [480.0])
        self.assertEqual(arrays["within_other_budget"], [True])

        dual, counts = build_dual_role_candidates(
            {"C1": 0.6, "C2": 0.4, "C3": 0.0},
            {"C1": 0.7, "C2": 0.2, "C3": 0.5},
        )
        self.assertEqual(counts["both_selected"], 2)
        self.assertEqual(counts["both_ge_50"], 1)
        self.assertEqual([r["candidate_id"] for r in dual], ["C1", "C2"])


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class RobustApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        resp = client.get("/api/v1/ext/robust/status")
        cls.status_resp = resp
        cls.status_body = resp.json() if resp.status_code == 200 else {}

    def _require_data(self):
        if not self.status_body.get("available"):
            raise unittest.SkipTest("Yayımlanmış birleşik sağlamlık verisi yok; test atlandı.")

    def test_status_200(self):
        self.assertEqual(self.status_resp.status_code, 200)
        self.assertIn("provenance", self.status_body)
        self.assertEqual(self.status_body["provenance"]["status"], "exploratory")

    def test_matrix_gundelik_and_afet(self):
        self._require_data()
        for mode, expected_scens in (("gundelik", 8), ("afet", 7)):
            resp = client.get("/api/v1/ext/robust/matrix", params={"mode": mode, "threshold": 0.5})
            self.assertEqual(resp.status_code, 200)
            body = resp.json()
            self.assertEqual(body["mode"], mode)
            self.assertEqual(len(body["scenarios"]), expected_scens)
            self.assertEqual(body["provenance"]["status"], "exploratory")
            self.assertTrue(body["provenance"]["source_run_ids"])
            counts = body["counts"]
            self.assertEqual(counts["kararli"] + counts["kosullu"] + counts["nadir"], counts["total"])
            self.assertEqual(len(body["candidates"]), counts["total"])

            # Verify conditional candidates keep None (not 0) in base scenario
            cond_only = [c for c in body["candidates"] if c["shares"].get("base") is None]
            self.assertTrue(cond_only, f"{mode}: pool_conditional adaylarının base payı null kalmalı")
            # Verify coordinates & district are present
            with_geo = [c for c in body["candidates"] if c["lon"] is not None and c["lat"] is not None]
            self.assertGreater(len(with_geo), 100)

    def test_threshold_and_mode_validation_422(self):
        for params in (
            {"mode": "gundelik", "threshold": 0.01},
            {"mode": "gundelik", "threshold": 0.99},
            {"mode": "gundelik", "threshold": "abc"},
            {"mode": "bilinmeyen", "threshold": 0.5},
        ):
            self.assertEqual(client.get("/api/v1/ext/robust/matrix", params=params).status_code, 422)
            self.assertEqual(client.get("/api/v1/ext/robust/matrix.csv", params=params).status_code, 422)

    def test_candidate_profile_and_404(self):
        self._require_data()
        self.assertEqual(client.get("/api/v1/ext/robust/candidate/NO_SUCH_SITE_XYZ", params={"mode": "gundelik"}).status_code, 404)
        mat = client.get("/api/v1/ext/robust/matrix", params={"mode": "gundelik", "threshold": 0.5}).json()
        # Pick a candidate that is only in pool_conditional so base share is null
        cond_cand = next(c["candidate_id"] for c in mat["candidates"] if c["shares"].get("base") is None)
        prof = client.get(f"/api/v1/ext/robust/candidate/{cond_cand}", params={"mode": "gundelik"}).json()
        self.assertEqual(prof["candidate_id"], cond_cand)
        self.assertIsNone(prof["base_share"], "null never becomes 0")
        base_scen = next(s for s in prof["scenarios"] if s["key"] == "base")
        self.assertIsNone(base_scen["share"])
        self.assertEqual(prof["provenance"]["status"], "exploratory")

    def test_dual_role_endpoint(self):
        self._require_data()
        resp = client.get("/api/v1/ext/robust/dual-role")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["provenance"]["status"], "exploratory")
        self.assertGreater(body["gundelik_base"]["n"], 0)
        self.assertGreater(body["afet_base"]["n"], 0)
        self.assertEqual(set(body["gundelik_base"]["own"].keys()), {"U", "C", "R", "Q"})
        self.assertGreater(body["candidate_counts"]["both_selected"], 0)
        self.assertTrue(all(r["gundelik_share"] > 0 and r["afet_share"] > 0 for r in body["dual_candidates"]))

    def test_matrix_csv_header_and_nulls(self):
        self._require_data()
        resp = client.get("/api/v1/ext/robust/matrix.csv", params={"mode": "gundelik", "threshold": 0.5})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.headers["content-type"].startswith("text/csv"))
        lines = resp.text.lstrip("\ufeff").splitlines()
        self.assertGreater(len(lines), 10)
        header = next(csv.reader([lines[0]]))
        self.assertEqual(
            header[:12],
            ["candidate_id", "kind", "district", "unit_id", "lon", "lat", "class",
             "base_share", "seed_share", "mean_share", "n_present", "n_above_threshold"],
        )
        self.assertIn("base", header)
        self.assertIn("budget_05", header)
        # Ensure pool_conditional candidate has empty string (not "0") for base_share
        rows = list(csv.DictReader(io.StringIO("\n".join(lines))))
        blank_base = [r for r in rows if r["base_share"] == ""]
        self.assertTrue(blank_base)
        self.assertEqual(blank_base[0]["base"], "")


if __name__ == "__main__":
    unittest.main()
