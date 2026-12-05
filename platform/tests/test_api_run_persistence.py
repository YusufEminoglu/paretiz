"""Optional HTTP regression test for local run registration persistence."""

from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from api.main import registry_storage_paths

try:
    from fastapi.testclient import TestClient
    from api.main import create_app
except (ImportError, RuntimeError):
    TestClient = None


class RunStorageAdapterTests(unittest.TestCase):
    def test_environment_path_is_resolved_inside_environment_root(self):
        root = PLATFORM / ".local"
        relative = f"adapter-{uuid4().hex}/runs.json"
        with patch.dict(os.environ, {"PARKOPT_RUN_STORAGE_ROOT": str(root), "PARKOPT_RUN_STORAGE_PATH": relative}, clear=False):
            path, configured_root = registry_storage_paths(PLATFORM)
        self.assertEqual(configured_root, root.resolve())
        self.assertEqual(path, (root / relative).resolve())


@unittest.skipIf(TestClient is None, "Optional FastAPI TestClient dependency is unavailable")
class RunPersistenceHttpTests(unittest.TestCase):
    def test_registration_survives_adapter_restart(self):
        root = PLATFORM / ".local"
        path = root / f"http-test-runs-{uuid4().hex}.json"
        try:
            environment = {"PARKOPT_RUN_STORAGE_ROOT": str(root), "PARKOPT_RUN_STORAGE_PATH": path.name}
            with patch.dict(os.environ, environment, clear=False):
                first = TestClient(create_app())
                response = first.post("/api/v1/runs", json={"name": "persist", "profile_id": "adult", "budget_proxy": 10, "intervention_types": ["create"]})
                self.assertEqual(response.status_code, 201)
                record = response.json()
                self.assertEqual(record["status"], "registered_not_executed")
                integrity = first.get("/api/v1/runs/integrity")
                self.assertEqual(integrity.status_code, 200)
                self.assertTrue(integrity.json()["verified"])
                self.assertEqual(integrity.json()["record_count"], 1)
                self.assertEqual(integrity.json()["head_record_sha256"], record["record_sha256"])
                self.assertEqual(
                    first.get("/api/v1/health").json()["execution"],
                    "pilot_runner_available_final_results_from_paretiz_core_only",
                )
                second = TestClient(create_app())
                restored = second.get(f"/api/v1/runs/{record['id']}")
                self.assertEqual(restored.status_code, 200)
                self.assertEqual(restored.json()["id"], record["id"])
        finally:
            if path.exists():
                path.unlink()


if __name__ == "__main__":
    unittest.main()
