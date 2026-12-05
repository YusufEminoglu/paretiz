from pathlib import Path
import json
import sys
import unittest
from uuid import uuid4

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.registry import JsonRunRegistry, RunRegistryStorageError, RUN_REGISTRY_SCHEMA_VERSION


class JsonRegistryTests(unittest.TestCase):
    def setUp(self):
        # Use a unique file in the application's already-writable local-data
        # directory. On managed Windows sandboxes, freshly created temporary
        # directories can inherit a deny ACL even though ordinary workspace
        # files remain writable.
        self.root = PLATFORM / ".local"
        self.root.mkdir(exist_ok=True)
        self.path = self.root / f"test-runs-{uuid4().hex}.json"

    def tearDown(self):
        if self.path.exists():
            self.path.unlink()

    def test_record_survives_restart_with_only_registration_status(self):
        first = JsonRunRegistry(self.path, storage_root=self.root)
        record = first.register({"name": "test", "profile_id": "adult"})
        second = JsonRunRegistry(self.path, storage_root=self.root)
        loaded = second.get(record.id)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.status, "registered_not_executed")
        self.assertIn("not an optimisation result", loaded.execution_note)
        document = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(document["schema_version"], RUN_REGISTRY_SCHEMA_VERSION)
        self.assertEqual(document["runs"][0]["scenario_sha256"], loaded.scenario_sha256)
        self.assertIsNone(document["runs"][0]["previous_record_sha256"])
        self.assertEqual(document["runs"][0]["record_sha256"], loaded.record_sha256)

    def test_tampered_scenario_or_chain_fails_closed(self):
        registry = JsonRunRegistry(self.path, storage_root=self.root)
        first = registry.register({"name": "first", "profile_id": "adult"})
        registry.register({"name": "second", "profile_id": "older_adult"})
        document = json.loads(self.path.read_text(encoding="utf-8"))
        document["runs"][0]["scenario"]["name"] = "changed after registration"
        self.path.write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaises(RunRegistryStorageError):
            JsonRunRegistry(self.path, storage_root=self.root)
        self.assertEqual(first.previous_record_sha256, None)

    def test_legacy_v1_document_upgrades_on_next_registration(self):
        legacy = {
            "schema_version": 1,
            "runs": [{
                "id": str(uuid4()),
                "created_at": "2026-01-01T00:00:00+00:00",
                "scenario": {"name": "legacy", "profile_id": "adult"},
                "status": "registered_not_executed",
                "execution_note": "No runner is connected. This record is a reproducibility registration, not an optimisation result.",
            }],
        }
        self.path.write_text(json.dumps(legacy), encoding="utf-8")
        registry = JsonRunRegistry(self.path, storage_root=self.root)
        legacy_record = registry.list()[0]
        new_record = registry.register({"name": "new", "profile_id": "older_adult"})
        document = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(document["schema_version"], RUN_REGISTRY_SCHEMA_VERSION)
        self.assertEqual(document["runs"][1]["previous_record_sha256"], legacy_record.record_sha256)
        self.assertEqual(new_record.previous_record_sha256, legacy_record.record_sha256)

    def test_corrupt_or_incompatible_document_fails_closed(self):
        self.path.write_text("not json", encoding="utf-8")
        with self.assertRaises(RunRegistryStorageError):
            JsonRunRegistry(self.path, storage_root=self.root)
        self.path.write_text(json.dumps({"schema_version": 99, "runs": []}), encoding="utf-8")
        with self.assertRaises(RunRegistryStorageError):
            JsonRunRegistry(self.path, storage_root=self.root)

    def test_storage_path_cannot_escape_injected_root(self):
        with self.assertRaises(RunRegistryStorageError):
            JsonRunRegistry(self.root.parent / "outside.json", storage_root=self.root)

    def test_failed_serialisation_does_not_register_partial_record(self):
        registry = JsonRunRegistry(self.path, storage_root=self.root)
        with self.assertRaises(RunRegistryStorageError):
            registry.register({"invalid": {1, 2}})
        self.assertEqual(registry.list(), [])


if __name__ == "__main__":
    unittest.main()
