from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.artifact_store import JsonExperimentArtifactStore
from tests.test_artifact_store import experiment_result

try:
    from fastapi.testclient import TestClient
    from api.main import create_app
except (ImportError, RuntimeError):
    TestClient = None


@unittest.skipIf(TestClient is None, "Optional FastAPI TestClient dependency is unavailable")
class ExperimentArtifactHttpTests(unittest.TestCase):
    def test_list_get_verify_integrity_and_unknown_artifact(self):
        root = PLATFORM / ".local"
        path = root / f"http-artifacts-{uuid4().hex}.json"
        environment = {
            "PARKOPT_ARTIFACT_STORAGE_ROOT": str(root),
            "PARKOPT_ARTIFACT_STORAGE_PATH": path.name,
        }
        try:
            with patch.dict(os.environ, environment, clear=False):
                stored = JsonExperimentArtifactStore(path, storage_root=root).append(experiment_result())
                client = TestClient(create_app())
                listing = client.get("/api/v1/experiment-artifacts?limit=1")
                self.assertEqual(listing.status_code, 200)
                self.assertEqual(listing.json()["total"], 1)
                self.assertTrue(listing.json()["integrity"]["verified"])
                self.assertEqual(client.get(f"/api/v1/experiment-artifacts/{stored.id}").json()["id"], stored.id)
                self.assertTrue(client.get(f"/api/v1/experiment-artifacts/{stored.id}/verify").json()["verified"])
                self.assertEqual(client.get("/api/v1/experiment-artifacts/not-a-real-id").status_code, 404)
                self.assertEqual(client.get("/api/v1/experiment-artifacts?limit=0").status_code, 422)
        finally:
            if path.exists():
                path.unlink()


if __name__ == "__main__":
    unittest.main()
