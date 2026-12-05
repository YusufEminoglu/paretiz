"""final_run_v1 contract adapter, publish/verify and research_result_ready gating.

The contract objects below are test fixtures written to a temporary directory; they are
never placed in the published store the UI reads.
"""

from pathlib import Path
import copy
import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.final_runs import (
    NATIVE_GATE_MAP, REQUIRED_GATES, FinalRunNotFound, FinalRunStore, normalize_contract, readiness, summary, validate_contract,
)
from etl import publish


def fixture_contract(run_id="fixture_run_001", ready=False, failing=("seeds",)):
    return {
        "schema": "paretiz.final_run/1",
        "run_id": run_id,
        "title": "test fixture",
        "status": "completed",
        "research_result_ready": ready,
        "gates": [{"gate": g, "passed": g not in failing, "detail": "fixture"} for g in REQUIRED_GATES],
        "provenance": {
            "engine": "paretiz_core", "engine_version": "1.0.0", "code_revision": "abc1234",
            "input_contract_sha256": "a" * 64, "started_at": "2026-11-12T10:00:00Z",
            "completed_at": "2026-11-12T11:00:00Z", "crs": "EPSG:5253", "cost_model": "relative_proxy_only",
        },
        "method": {"family": "nsga_ii", "solution_label": "pareto_approximation_heuristic", "parameters": {}},
        "seeds": list(range(1, 11)),
        "objectives": [
            {"key": "U", "name": "vulnerability_weighted_unserved_demand", "direction": "minimize", "unit": "kişi"},
            {"key": "C", "name": "total_profile_network_cost", "direction": "minimize", "unit": "kişi·s"},
            {"key": "R", "name": "tail_access_risk", "direction": "minimize", "unit": "s"},
            {"key": "Q", "name": "implementation_cost_proxy", "direction": "minimize", "unit": "bağıl"},
        ],
        "pareto_front": {"dominance_cleaned": True, "solutions": [
            {"solution_id": "s1", "seed": 1, "feasible": True, "objective_values": {"U": 1.0, "C": 2.0, "R": None, "Q": 3.0},
             "selected_interventions": [{"candidate_id": "c1", "kind": "create"}]},
        ]},
        "quality": {"feasible_solution_rate": 1.0, "hypervolume": None},
        "files": [],
    }


def write_run(root: Path, contract: dict, extra_files: dict[str, bytes] | None = None) -> Path:
    run_dir = root / contract["run_id"]
    run_dir.mkdir(parents=True)
    for rel, data in (extra_files or {}).items():
        (run_dir / rel).write_bytes(data)
        contract.setdefault("files", []).append({"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "role": "assignment"})
    (run_dir / "output_contract.json").write_text(json.dumps(contract, ensure_ascii=False), encoding="utf-8")
    return run_dir


def native_fixture(run_id="20261112T000000Z_fixture_native_deadbeef", failing=("candidate_stability",)):
    """Shape of paretiz_core's result_contract.json (paretiz.final_run_result/1.0); values are test-only."""
    return {
        "schema": "paretiz.final_run_result/1.0", "run_id": run_id, "run_kind": "fixture_native",
        "created_utc": "2026-11-12T15:00:00+00:00",
        "engine": {"name": "paretiz_core", "version": "1.0.0", "evaluation_policy": "lexicographic_U_then_C__R_cvar_expost__v1"},
        "manifest": {"crs": "EPSG:5253", "profile": "adult", "scenario": "S0", "access_threshold": 900.0,
                     "code_revision": {"head": "0123456789abcdef", "dirty_paretiz_core": True},
                     "inputs": {"input_sha256": {"input_set": "c" * 64, "tf_demand_nodes.parquet": "d" * 64}},
                     "instance": {"budget": 100.0, "instance_hash": "e" * 64},
                     "normalisation": {"ref_point": [1.1, 1.1, 1.1, 1.1]}},
        "objectives": [{"id": k, "name": k, "unit": "u", "sense": "min"} for k in "UCRQ"],
        "cvar_alpha": 0.9,
        "labels": {"cost_unit": "relative_proxy_only", "solution_status": "Pareto approximation", "conditional": False, "no_single_winner": True},
        "nsga2": {"settings": {"pop": 4}, "seeds": [{"seed": s, "status": "completed", "feasibility_rate": 1.0} for s in range(10)]},
        "merged_front": {"n": 2, "dominance_clean": True, "n_completed_seeds": 10},
        "pareto_solutions": [
            {"solution_id": "S0", "label": "nondominated_heuristic_solution", "objectives": {"U": 3.0, "C": 1.0, "R": 2.0, "Q": 0.0},
             "selected_candidate_ids": [], "n_create": 0, "n_upgrade": 0, "source_seed": 0, "audit": {"passed": True, "checks": {}},
             "allocation_file": {"path": "a.parquet", "sha256": "f" * 64, "rows": 1, "unmet_total": 3.0}},
            {"solution_id": "S1", "label": "nondominated_heuristic_solution", "objectives": {"U": 1.0, "C": 2.0, "R": 2.5, "Q": 9.0},
             "selected_candidate_ids": ["CRE001", "UPG002"], "n_create": 1, "n_upgrade": 1, "source_seed": 3, "audit": {"passed": True, "checks": {}},
             "allocation_file": {"path": "b.parquet", "sha256": "f" * 64, "rows": 2, "unmet_total": 1.0}},
        ],
        "quality_vs_exact": {"merged": {"hv": 0.6, "hv_ratio": 0.99, "igd_plus": 0.001, "additive_epsilon": 0.01, "feasibility_rate": 1.0}},
        "baselines": [{"model": "MCLP", "p": 1, "status": "optimal", "policy_objectives": {"U": 2, "C": 2, "R": 2, "Q": 5}, "within_budget": True}],
        "stability": {"selection_frequency": {"CRE001": 0.5, "UPG002": 0.7}, "share_of_seeds_selecting": {}, "mean_pairwise_jaccard_merged_front": 0.4, "sensitivity": {}},
        "determinism": {"identical": True}, "mip_equivalence": {"passed": True},
        "gates": {"research_result_ready": False, "blocking_reasons": [f"{g}: fixture" for g in failing],
                  "gates": [{"gate_id": g, "title": g, "passed": g not in failing, "failure_reasons": ["fixture"] if g in failing else []} for g in NATIVE_GATE_MAP]},
        "research_result_ready": False,
    }


class NativeContractTests(unittest.TestCase):
    def test_native_contract_normalises_without_inventing_values(self):
        view = normalize_contract(native_fixture())
        self.assertEqual(validate_contract(view), [])
        self.assertEqual(view["native_schema"], "paretiz.final_run_result/1.0")
        self.assertEqual(view["status"], "completed")
        self.assertEqual(view["provenance"]["code_revision"], "0123456789ab+dirty")
        self.assertEqual(view["quality"]["hv_ratio_vs_exact"], 0.99)
        self.assertEqual([i["kind"] for i in view["pareto_front"]["solutions"][1]["selected_interventions"]], ["create", "upgrade"])
        self.assertEqual(view["baselines"][0]["family"], "mclp")
        self.assertEqual(view["selection_frequency"][0]["candidate_id"], "UPG002")
        gating = readiness(view, contract_verified=True)
        self.assertFalse(gating["research_result_ready"])
        self.assertIn("candidate_stability: fixture", gating["reasons"])

    def test_native_unknown_candidate_kind_is_rejected(self):
        raw = native_fixture()
        raw["pareto_solutions"][1]["selected_candidate_ids"] = ["CONNECT_7"]
        self.assertTrue(validate_contract(normalize_contract(raw)))

    def test_native_failed_seed_is_partial(self):
        raw = native_fixture()
        raw["nsga2"]["seeds"][0]["status"] = "failed"
        raw["merged_front"]["n_completed_seeds"] = 9
        self.assertEqual(normalize_contract(raw)["status"], "partial")

    def test_native_publish_hashes_sibling_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "staging" / "native_run"
            run_dir.mkdir(parents=True)
            raw = native_fixture()
            (run_dir / "result_contract.json").write_text(json.dumps(raw), encoding="utf-8")
            (run_dir / "manifest.json").write_text("{}", encoding="utf-8")
            (run_dir / "hv_by_generation.csv").write_text("g,hv\n0,0.1\n", encoding="utf-8")
            result = publish.publish_run(run_dir, Path(tmp) / "published")
            self.assertEqual({f["path"] for f in result["files"]}, {"manifest.json", "hv_by_generation.csv"})
            self.assertTrue(all(row["ok"] for row in publish.verify(Path(tmp) / "published")))
            run = FinalRunStore(Path(tmp) / "published").get(raw["run_id"])
            self.assertEqual(summary(run)["native_schema"], "paretiz.final_run_result/1.0")

    def test_real_paretiz_core_runs_validate_when_present(self):
        staging = publish.DEFAULT_STAGING
        contracts = (sorted(staging.glob("*/result_contract.json")) + sorted(staging.glob("_superseded/*/result_contract.json"))) if staging.is_dir() else []
        if not contracts:
            self.skipTest("no paretiz_core run on this machine yet")
        for path in contracts:
            view = normalize_contract(json.loads(path.read_text(encoding="utf-8")))
            self.assertEqual(validate_contract(view), [], path.parent.name)
            claimed = view["research_result_ready"]
            effective = readiness(view, contract_verified=True)["research_result_ready"]
            self.assertTrue(effective <= claimed, "the platform may never upgrade a run to final")


class ContractValidationTests(unittest.TestCase):
    def test_fixture_is_valid(self):
        self.assertEqual(validate_contract(fixture_contract()), [])

    def test_schema_file_and_validator_agree_on_required_fields(self):
        schema = json.loads((PLATFORM / "contracts" / "final_run_v1.schema.json").read_text(encoding="utf-8"))
        for key in schema["required"]:
            broken = fixture_contract()
            del broken[key]
            self.assertTrue(validate_contract(broken), f"validator accepts a contract without {key}")
        self.assertEqual(schema["properties"]["schema"]["const"], "paretiz.final_run/1")
        self.assertEqual(sorted(schema["properties"]["gates"]["items"]["properties"]["gate"]["enum"]), sorted(REQUIRED_GATES))

    def test_rejects_scientifically_invalid_contracts(self):
        cases = {
            "connect is outside the decision space": lambda c: c["pareto_front"]["solutions"][0]["selected_interventions"].append({"candidate_id": "x", "kind": "connect"}),
            "NSGA-II cannot be proven optimal": lambda c: c["method"].update(solution_label="proven_optimal"),
            "analysis CRS is fixed": lambda c: c["provenance"].update(crs="EPSG:32635"),
            "cost is a relative proxy": lambda c: c["provenance"].update(cost_model="TL"),
            "objective values are finite or null": lambda c: c["pareto_front"]["solutions"][0]["objective_values"].update(U=float("nan")),
            "unknown gate": lambda c: c["gates"].append({"gate": "vibes", "passed": True}),
            "paths stay inside the run": lambda c: c["files"].append({"path": "../escape.csv", "sha256": "b" * 64}),
        }
        for label, mutate in cases.items():
            contract = fixture_contract()
            mutate(contract)
            self.assertTrue(validate_contract(contract), label)


class ReadinessGatingTests(unittest.TestCase):
    def test_failing_gate_overrides_a_true_claim(self):
        gating = readiness(fixture_contract(ready=True, failing=("exact_reference",)), contract_verified=True)
        self.assertFalse(gating["research_result_ready"])
        self.assertTrue(gating["inconsistent_claim"])
        self.assertEqual(gating["label"], "Nihai sonuç değil")

    def test_all_gates_and_claim_make_a_thesis_result(self):
        gating = readiness(fixture_contract(ready=True, failing=()), contract_verified=True)
        self.assertTrue(gating["research_result_ready"])
        self.assertEqual(gating["label"], "Nihai tez sonucu")

    def test_hash_mismatch_or_partial_run_is_never_final(self):
        self.assertFalse(readiness(fixture_contract(ready=True, failing=()), contract_verified=False)["research_result_ready"])
        partial = fixture_contract(ready=True, failing=())
        partial["status"] = "partial"
        self.assertFalse(readiness(partial, contract_verified=True)["research_result_ready"])

    def test_missing_gate_is_reported_not_assumed(self):
        contract = fixture_contract(ready=True, failing=())
        contract["gates"] = [g for g in contract["gates"] if g["gate"] != "seeds"]
        gating = readiness(contract, contract_verified=True)
        self.assertFalse(gating["research_result_ready"])
        self.assertIsNone(next(g for g in gating["gates"] if g["gate"] == "seeds")["passed"])


class PublishVerifyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.staging = root / "staging"
        self.published = root / "published"

    def tearDown(self):
        self.tmp.cleanup()

    def test_publish_copies_verified_files_and_reads_back(self):
        run_dir = write_run(self.staging, fixture_contract(), {"assignment.csv": b"i,j,a\n1,2,3\n"})
        result = publish.publish_run(run_dir, self.published)
        self.assertEqual(result["action"], "published")
        self.assertTrue(all(row["ok"] for row in publish.verify(self.published)))
        store = FinalRunStore(self.published)
        run = store.get("fixture_run_001")
        self.assertTrue(run.contract_verified)
        self.assertFalse(summary(run)["readiness"]["research_result_ready"])
        self.assertEqual(store.status()["run_count"], 1)
        with self.assertRaises(FinalRunNotFound):
            store.get("nope")

    def test_published_runs_are_immutable(self):
        contract = fixture_contract()
        run_dir = write_run(self.staging, contract)
        publish.publish_run(run_dir, self.published)
        self.assertEqual(publish.publish_run(run_dir, self.published)["action"], "unchanged")
        contract["title"] = "changed after publication"
        (run_dir / "output_contract.json").write_text(json.dumps(contract), encoding="utf-8")
        with self.assertRaises(publish.PublishError):
            publish.publish_run(run_dir, self.published)

    def test_hash_mismatch_in_staging_is_refused(self):
        run_dir = write_run(self.staging, fixture_contract(), {"assignment.csv": b"original"})
        (run_dir / "assignment.csv").write_bytes(b"tampered")
        with self.assertRaises(publish.PublishError):
            publish.publish_run(run_dir, self.published)
        self.assertFalse((self.published / "manifest.json").exists())

    def test_invalid_contract_is_refused_before_any_write(self):
        bad = fixture_contract()
        bad["method"]["solution_label"] = "proven_optimal"
        with self.assertRaises(publish.PublishError):
            publish.publish_run(write_run(self.staging, bad), self.published)
        self.assertFalse(self.published.exists())

    def test_tampering_after_publication_is_detected(self):
        run_dir = write_run(self.staging, fixture_contract(ready=True, failing=()))
        publish.publish_run(run_dir, self.published)
        contract_path = self.published / "final_runs" / "fixture_run_001" / "output_contract.json"
        tampered = json.loads(contract_path.read_text(encoding="utf-8"))
        tampered["title"] = "edited in place"
        contract_path.write_text(json.dumps(tampered), encoding="utf-8")
        self.assertFalse(all(row["ok"] for row in publish.verify(self.published)))
        run = FinalRunStore(self.published).get("fixture_run_001")
        self.assertFalse(run.contract_verified)
        self.assertFalse(summary(run)["readiness"]["research_result_ready"])

    def test_paper01_manifest_verifies(self):
        rows = publish.verify_paper01()
        self.assertTrue(rows)
        self.assertTrue(all(row["ok"] for row in rows), [r for r in rows if not r["ok"]])

    def test_api_serves_published_runs_read_only(self):
        try:
            from fastapi.testclient import TestClient
            from api.main import create_app
        except (ImportError, RuntimeError):
            self.skipTest("FastAPI / TestClient unavailable")
        publish.publish_run(write_run(self.staging, fixture_contract()), self.published)
        with mock.patch.dict(os.environ, {"PARETIZ_PUBLISHED_DIR": str(self.published)}):
            client = TestClient(create_app())
            listing = client.get("/api/v1/final-runs").json()
            self.assertEqual(listing["contract_schema"], "paretiz.final_run/1")
            self.assertEqual([r["run_id"] for r in listing["runs"]], ["fixture_run_001"])
            self.assertEqual(listing["runs"][0]["readiness"]["label"], "Nihai sonuç değil")
            detail = client.get("/api/v1/final-runs/fixture_run_001").json()
            self.assertEqual(detail["provenance"]["status"], "final_run")
            self.assertFalse(detail["provenance"]["thesis_result"])
            self.assertIsNone(detail["contract"]["pareto_front"]["solutions"][0]["objective_values"]["R"])
            self.assertEqual(client.get("/api/v1/final-runs/missing").status_code, 404)
            self.assertEqual(client.get("/api/v1/final-runs/schema").json()["$id"].rsplit("/", 1)[-1], "final_run_v1.schema.json")
            self.assertEqual(client.get("/api/health").json()["final_runs"]["run_count"], 1)
            # read-only: no write verbs on the run API
            self.assertIn(client.post("/api/v1/final-runs", json={}).status_code, (404, 405))

    def test_empty_store_is_an_explicit_state(self):
        store = FinalRunStore(self.published)
        self.assertEqual(store.status()["state"], "empty")
        self.assertEqual(store.summaries(), [])


if __name__ == "__main__":
    unittest.main()
