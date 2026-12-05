"""HTTP contracts for PARETİZ territorial intelligence endpoints."""

from pathlib import Path
import sys
import unittest


PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class IntelligenceAPITests(unittest.TestCase):
    def test_catalog(self):
        response = client.get("/api/v1/intelligence/catalog")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["mahalle_sayisi"], 391)
        self.assertEqual(response.json()["h3_grid_sayisi"], 8713)
        self.assertEqual(response.json()["h3_cozunurluk"], 9)

    def test_units(self):
        response = client.get(
            "/api/v1/intelligence/units",
            params={"scale": "h3", "metric": "ag_2sfca_800", "limit": 2},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload["features"]), 2)
        self.assertEqual(payload["properties"]["toplam_kayit"], 8713)
        self.assertEqual(payload["features"][0]["properties"]["index_system"], "H3")

    def test_spatial_gini(self):
        response = client.get(
            "/api/v1/intelligence/inequality",
            params={"scale": "mahalle", "metric": "acil_yetersizlik", "k_neighbors": 4, "permutations": 9},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("mekansal_gini_payi", response.json())

    def test_connect_guardrail(self):
        response = client.get(
            "/api/v1/intelligence/interventions",
            params={"kind": "connect", "limit": 1},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["features"][0]["properties"]["ana_optimizasyona_uygun"])


if __name__ == "__main__":
    unittest.main()
