from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.research_gates import GATE_DEFINITIONS, evaluate_research_readiness
from engine.run_manifest import seal_execution_manifest


class ResearchGatesTests(unittest.TestCase):
    @staticmethod
    def _manifest():
        return seal_execution_manifest(
            {"schema_version": 1, "kind": "test", "input_manifest_hashes": {"a06": "sha256_mock"}},
            {"status": "completed_experiment"},
        )

    def test_all_10_gates_defined(self):
        self.assertEqual(len(GATE_DEFINITIONS), 10)

    def test_pilot_fails_gates_with_honest_reasons(self):
        # A 1-seed pilot without exact reference verification fails gates 5 and 6
        pilot_payload = {
            "status": "completed_pilot",
            "method": "nsga_ii_pilot",
            "label": "pilot_not_final",
            "seeds": (101,),
            "analysis_crs": "EPSG:5253",
            "profile_id": "adult",
            "input_manifest_hashes": {"a06": "sha256_mock"},
            "solutions": [{"feasible": True, "is_optimal": False}],
            "diagnostics": [{"evaluator_error_count": 0}],
            "exact_reference_verified": False,
        }
        report = evaluate_research_readiness(pilot_payload)
        self.assertFalse(report.research_result_ready)
        self.assertLess(report.passed_count, report.total_count)
        gate_map = {g.gate_id: g for g in report.gates}
        self.assertFalse(gate_map["multi_seed_evidence"].passed)
        self.assertFalse(gate_map["exact_reference_provenance"].passed)
        self.assertTrue(gate_map["input_contract"].passed)
        self.assertTrue(gate_map["network_od_provenance"].passed)

    def test_full_compliant_experiment_passes_all_gates(self):
        from engine.metrics import MultiSeedQualityMetrics
        compliant_payload = {
            "status": "completed_experiment",
            "method": "nsga_ii_batch_experiment",
            "label": "nondominated_heuristic_solution",
            "seeds": tuple(range(101, 111)),  # 10 seeds
            "analysis_crs": "EPSG:5253",
            "profile_id": "adult",
            "input_manifest_hashes": {"a06": "sha256_mock"},
            "solutions": [{"feasible": True, "is_optimal": False}],
            "diagnostics": [{"evaluator_error_count": 0}],
            "quality_metrics": MultiSeedQualityMetrics(10, 1000, 1.0, 5, 50.0, 0.1, {}, 0.8, {}),
            "exact_reference_verified": True,
            "pareto_dominance_clean": True,
            "execution_manifest": self._manifest(),
        }
        report = evaluate_research_readiness(compliant_payload)
        self.assertTrue(report.research_result_ready)
        self.assertEqual(report.passed_count, 10)
        self.assertEqual(len(report.blocking_reasons), 0)

    def test_tampered_execution_manifest_blocks_traceability_gate(self):
        report = evaluate_research_readiness({
            "status": "completed_experiment", "execution_manifest": {"manifest_sha256": "0" * 64},
        })
        traceability = next(gate for gate in report.gates if gate.gate_id == "traceable_output_contract")
        self.assertFalse(traceability.passed)


if __name__ == "__main__":
    unittest.main()
