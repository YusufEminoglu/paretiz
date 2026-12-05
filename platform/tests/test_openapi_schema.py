"""The OpenAPI document must build: GDAL/QGIS and /docs fetch it, and one bad route annotation breaks all of it."""

from pathlib import Path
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
class OpenApiTests(unittest.TestCase):
    def test_openapi_document_builds_with_all_extensions(self):
        app = create_app()
        self.assertEqual(app.state.paretiz_extensions_failed, [])
        res = TestClient(app).get("/openapi.json")
        self.assertEqual(res.status_code, 200, res.text[:300])
        paths = res.json()["paths"]
        for prefix in ("/api/v1/ext/decide/", "/api/v1/ext/whatif/", "/api/v1/ext/disrupt/", "/api/v1/ext/dossier/"):
            self.assertTrue(any(p.startswith(prefix) for p in paths), prefix)


if __name__ == "__main__":
    unittest.main()
