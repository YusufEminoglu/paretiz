from pathlib import Path
import sys
import unittest
from unittest.mock import patch

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.allocation_geo import (
    build_allocation_flowlines_geojson,
    build_unmet_demand_geojson,
    transform_point_5253_to_4326,
)


class AllocationGeoTests(unittest.TestCase):
    def test_coordinate_transformation(self):
        # Izmir center approx (EPSG:5253: Easting ~500000, Northing ~4250000)
        lon, lat = transform_point_5253_to_4326(500000.0, 4250000.0)
        self.assertAlmostEqual(lon, 27.0, delta=1.5)
        self.assertAlmostEqual(lat, 38.4, delta=1.0)

    def test_coordinate_fallback_uses_epsg5253_false_easting(self):
        with patch("engine.allocation_geo._get_transformer_5253_to_4326", return_value=None):
            lon, lat = transform_point_5253_to_4326(500000.0, 4250000.0)
        self.assertAlmostEqual(lon, 27.0, places=6)
        self.assertAlmostEqual(lat, 38.4, places=6)

    def test_flowlines_geojson_structure(self):
        demands = {"d1": (500000.0, 4250000.0), "d2": (500100.0, 4250100.0)}
        facilities = {"f1": (500200.0, 4250200.0)}
        allocations = [("d1", "f1", 10.5, 120.0), ("d2", "f1", 0.0, 180.0)]  # d2 has 0 flow -> excluded
        fc = build_allocation_flowlines_geojson(demands, facilities, allocations, profile_id="adult")
        self.assertEqual(fc["type"], "FeatureCollection")
        self.assertEqual(len(fc["features"]), 1)
        feat = fc["features"][0]
        self.assertEqual(feat["geometry"]["type"], "LineString")
        self.assertEqual(len(feat["geometry"]["coordinates"]), 2)
        self.assertEqual(feat["properties"]["demand_id"], "d1")
        self.assertEqual(feat["properties"]["facility_id"], "f1")
        self.assertEqual(feat["properties"]["flow_pop"], 10.5)

    def test_unmet_demand_geojson_structure(self):
        demands = {"d1": (500000.0, 4250000.0), "d2": (500100.0, 4250100.0)}
        unmet = [("d1", 5.0, 1.5), ("d2", 0.0, 1.0)]
        fc = build_unmet_demand_geojson(demands, unmet)
        self.assertEqual(fc["type"], "FeatureCollection")
        self.assertEqual(len(fc["features"]), 1)
        feat = fc["features"][0]
        self.assertEqual(feat["geometry"]["type"], "Point")
        self.assertEqual(feat["properties"]["demand_id"], "d1")
        self.assertEqual(feat["properties"]["unmet_pop"], 5.0)
        self.assertEqual(feat["properties"]["weighted_unmet"], 7.5)


if __name__ == "__main__":
    unittest.main()
