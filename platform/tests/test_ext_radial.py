"""HTTP contracts for the radial/polar analytics extension (/api/v1/ext/radial/*)."""

from pathlib import Path
import sys
import unittest
from urllib.parse import quote

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from api.extensions.radial import percentile_rank, quantile_breaks, tier_of  # noqa: E402

import numpy as np  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


class RadialHelperTests(unittest.TestCase):
    def test_percentile_rank_mid_rank_and_missing(self):
        values = np.asarray([1.0, 2.0, 3.0, 4.0])
        self.assertEqual(percentile_rank(values, 1.0), 12.5)
        self.assertEqual(percentile_rank(values, 4.0), 87.5)
        self.assertIsNone(percentile_rank(values, None))

    def test_tier_missing_is_not_lowest(self):
        breaks = quantile_breaks(np.arange(10, dtype=float), 5)
        self.assertEqual(len(breaks), 4)
        self.assertEqual(tier_of(0.0, breaks), 1)
        self.assertEqual(tier_of(9.0, breaks), 5)
        self.assertIsNone(tier_of(None, breaks))


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class RadialAPITests(unittest.TestCase):
    def test_meta(self):
        r = client.get("/api/v1/ext/radial/meta")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["mahalle_count"], 391)
        self.assertEqual(len(body["districts"]), 11)
        self.assertGreaterEqual(len(body["profile_indicators"]), 6)
        self.assertEqual(body["provenance"]["status"], "exploratory")

    def test_hierarchy_covers_all_mahalle_and_keeps_nulls(self):
        r = client.get("/api/v1/ext/radial/hierarchy", params={"metric": "kapasite_baskisi", "k": 5})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(len(body["tree"]), 11)
        leaves = [m for d in body["tree"] for t in d["children"] for m in t["children"]]
        self.assertEqual(len(leaves), 391)
        missing = [m for m in leaves if m["value"] is None]
        self.assertTrue(missing, "capacity_pressure has known gaps in the source")
        self.assertTrue(all(m["tier"] is None and m["percentile"] is None for m in missing))
        self.assertEqual(len(body["value_missing"]), len(missing))
        self.assertTrue(all(0 <= m["percentile"] <= 100 for m in leaves if m["percentile"] is not None))
        self.assertEqual(body["fur"]["valid_count"], 391 - len(missing))

    def test_hierarchy_etag_revalidates(self):
        r = client.get("/api/v1/ext/radial/hierarchy", params={"metric": "ag_2sfca"})
        etag = r.headers["etag"]
        again = client.get("/api/v1/ext/radial/hierarchy", params={"metric": "ag_2sfca"}, headers={"If-None-Match": etag})
        self.assertEqual(again.status_code, 304)

    def test_unknown_metric_and_unit(self):
        self.assertEqual(client.get("/api/v1/ext/radial/hierarchy", params={"metric": "nope"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/radial/profile/" + quote("KONAK|YOK BOYLE")).status_code, 404)

    def test_districts(self):
        body = client.get("/api/v1/ext/radial/districts", params={"metric": "acil_yetersizlik"}).json()
        self.assertEqual(len(body["districts"]), 11)
        self.assertEqual(sum(d["mahalle_count"] for d in body["districts"]), 391)

    def test_profile_and_profiles(self):
        unit = client.get("/api/v1/ext/radial/hierarchy").json()["tree"][0]["children"][0]["children"][0]["unit_id"]
        prof = client.get("/api/v1/ext/radial/profile/" + quote(unit, safe="")).json()
        self.assertEqual(prof["unit_id"], unit)
        self.assertEqual(len(prof["indicators"]), 8)
        for ind in prof["indicators"]:
            if ind["value"] is None:
                self.assertIsNone(ind["percentile"])
            self.assertIn(ind["polarity"], {"high", "low", "neutral"})
        many = client.get("/api/v1/ext/radial/profiles", params={"ids": unit}).json()
        self.assertEqual(len(many["profiles"]), 1)
        too_many = client.get("/api/v1/ext/radial/profiles", params={"ids": ",".join([unit] * 5)})
        self.assertEqual(too_many.status_code, 422)


if __name__ == "__main__":
    unittest.main()
