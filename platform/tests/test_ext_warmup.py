"""Background warm-up extension: registered last, off with PARETIZ_WARMUP=0, never run by plain TestClient."""

from pathlib import Path
import os
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI TestClient not available")
class WarmupTests(unittest.TestCase):
    def test_registered_after_other_extensions_and_idle_without_startup(self):
        app = create_app()
        loaded = app.state.paretiz_extensions
        self.assertEqual(loaded[-1], "zz_warmup")
        status = TestClient(app).get("/api/v1/ext/warmup/status").json()
        self.assertIsNone(status["started"])  # no lifespan → no background thread
        self.assertEqual(status["provenance"]["status"], "exploratory")

    def test_env_switch_disables(self):
        old = os.environ.get("PARETIZ_WARMUP")
        os.environ["PARETIZ_WARMUP"] = "0"
        try:
            app = create_app()
            with TestClient(app) as client:
                status = client.get("/api/v1/ext/warmup/status").json()
            self.assertFalse(status["enabled"])
            self.assertIsNone(status["started"])
        finally:
            if old is None:
                os.environ.pop("PARETIZ_WARMUP", None)
            else:
                os.environ["PARETIZ_WARMUP"] = old


if __name__ == "__main__":
    unittest.main()
