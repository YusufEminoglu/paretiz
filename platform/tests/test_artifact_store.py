from pathlib import Path
import json
import sys
import unittest
from uuid import uuid4

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.artifact_store import ExperimentArtifactStorageError, JsonExperimentArtifactStore
from engine.run_manifest import seal_execution_manifest


def experiment_result(*, profile_id: str = "adult", status: str = "completed_pilot", ready: bool = False):
    manifest = seal_execution_manifest(
        {"schema_version": 1, "kind": "test_execution", "input_manifest_hashes": {"a06": "a" * 64}},
        {"status": status, "solutions": []},
    )
    return {
        "experiment_id": "exp_test", "created_at": "2026-08-29T00:00:00+00:00",
        "status": status, "research_result_ready": ready, "planning_mode": "everyday_accessibility",
        "profile_id": profile_id, "scenario": "N0_undisrupted", "seeds": [101],
        "solutions": [], "diagnostics": [], "execution_manifest": manifest,
    }


class ArtifactStoreTests(unittest.TestCase):
    def setUp(self):
        self.root = PLATFORM / ".local"
        self.path = self.root / f"test-artifacts-{uuid4().hex}.json"

    def tearDown(self):
        if self.path.exists():
            self.path.unlink()

    def test_append_roundtrip_and_integrity(self):
        first = JsonExperimentArtifactStore(self.path, storage_root=self.root)
        saved = first.append(experiment_result())
        second = JsonExperimentArtifactStore(self.path, storage_root=self.root)
        loaded = second.get(saved.id)
        self.assertEqual(loaded.execution_manifest_sha256, saved.execution_manifest_sha256)
        self.assertEqual(second.integrity_summary()["artifact_count"], 1)
        self.assertTrue(second.verify(saved.id)["verified"])

    def test_list_filters_pagination_and_reverse_chronological_order(self):
        store = JsonExperimentArtifactStore(self.path, storage_root=self.root)
        adult_one = store.append(experiment_result(profile_id="adult"))
        older = store.append(experiment_result(profile_id="older_adult"))
        adult_two = store.append(experiment_result(profile_id="adult"))
        page, total = store.list(profile_id="adult", limit=1)
        self.assertEqual(total, 2)
        self.assertEqual(page[0].id, adult_two.id)
        page, total = store.list(profile_id="adult", offset=1, limit=1)
        self.assertEqual(total, 2)
        self.assertEqual(page[0].id, adult_one.id)
        self.assertIsNotNone(older)

    def test_returned_records_are_deep_copies(self):
        store = JsonExperimentArtifactStore(self.path, storage_root=self.root)
        artifact = store.append(experiment_result())
        copy = store.get(artifact.id)
        copy.summary["status"] = "forged"
        self.assertEqual(store.get(artifact.id).summary["status"], "completed_pilot")

    def test_rejects_unsealed_final_or_incomplete_outputs(self):
        store = JsonExperimentArtifactStore(self.path, storage_root=self.root)
        bad = experiment_result()
        bad["execution_manifest"]["outcome_sha256"] = "0" * 64
        with self.assertRaises(ExperimentArtifactStorageError):
            store.append(bad)
        with self.assertRaises(ExperimentArtifactStorageError):
            store.append(experiment_result(ready=True))
        with self.assertRaises(ExperimentArtifactStorageError):
            store.append(experiment_result(status="running"))

    def test_tampered_manifest_or_chain_fails_closed_on_restart(self):
        store = JsonExperimentArtifactStore(self.path, storage_root=self.root)
        store.append(experiment_result())
        store.append(experiment_result(profile_id="older_adult"))
        document = json.loads(self.path.read_text(encoding="utf-8"))
        document["artifacts"][0]["summary"]["profile_id"] = "forged"
        self.path.write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaises(ExperimentArtifactStorageError):
            JsonExperimentArtifactStore(self.path, storage_root=self.root)

    def test_path_page_and_filter_guards_fail_closed(self):
        with self.assertRaises(ExperimentArtifactStorageError):
            JsonExperimentArtifactStore(self.root.parent / "outside.json", storage_root=self.root)
        store = JsonExperimentArtifactStore(self.path, storage_root=self.root)
        for kwargs in ({"limit": 0}, {"limit": 101}, {"offset": -1}, {"profile_id": ""}):
            with self.assertRaises(ExperimentArtifactStorageError):
                store.list(**kwargs)


if __name__ == "__main__":
    unittest.main()
