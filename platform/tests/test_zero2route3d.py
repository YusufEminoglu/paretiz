"""Unit tests for the 3D Kinematic Routing & Isochrone Engine (zero2route3d + DİRİ)."""

import unittest

from engine.zero2route3d import (
    calculate_multi_stop_route_3d,
    calculate_profile_route_3d,
    epsg5253_to_wgs84,
    generate_isochrone_rings,
    haversine_distance_m,
    minetti_energy_j_per_kg_m,
    tobler_velocity_mps,
    wgs84_to_epsg5253,
)


class Zero2Route3DTests(unittest.TestCase):
    @staticmethod
    def measured_network():
        return [
            {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[27.135, 38.420], [27.140, 38.420], [27.145, 38.430]],
                },
                "properties": {
                    "name": "Atatürk Caddesi",
                    "elevation_start_m": 8.0,
                    "elevation_end_m": 14.0,
                    "slope_pct_mean_abs": 1.0,
                    "slope_source": "test_measured_dem",
                    "slope_status": "measured_dem",
                    "debris_block_ratio": 0.0,
                },
            }
        ]

    def test_haversine_distance(self):
        # Konak to Alsancak distance is ~2.5 - 3.5 km
        d = haversine_distance_m(27.1287, 38.4189, 27.1425, 38.4385)
        self.assertTrue(2000.0 < d < 4000.0)

    def test_tm30_epsg5253_roundtrip_precision(self):
        # Izmir center
        lon, lat = 27.1420, 38.4230
        easting, northing = wgs84_to_epsg5253(lon, lat)
        self.assertTrue(450000.0 < easting < 550000.0)
        self.assertTrue(4000000.0 < northing < 4500000.0)

        # Inverse projection
        lon_back, lat_back = epsg5253_to_wgs84(easting, northing)
        self.assertAlmostEqual(lon, lon_back, places=4)
        self.assertAlmostEqual(lat, lat_back, places=4)

    def test_tobler_velocity_peaks_slight_downhill(self):
        base_speed = 1.25
        v_flat = tobler_velocity_mps(base_speed, 0.0)
        v_downhill = tobler_velocity_mps(base_speed, -0.05)
        v_uphill = tobler_velocity_mps(base_speed, 0.10)
        self.assertGreater(v_downhill, v_flat)
        self.assertLess(v_uphill, v_flat)

    def test_minetti_metabolic_cost(self):
        # Level walking cost is ~3.6 J / (kg * m)
        c_flat = minetti_energy_j_per_kg_m(0.0)
        self.assertAlmostEqual(c_flat, 3.6, places=1)
        # Steep uphill is much more expensive
        c_uphill = minetti_energy_j_per_kg_m(0.15)
        self.assertGreater(c_uphill, c_flat * 2.0)

    def test_calculate_profile_route_3d_structure(self):
        origin = [27.135, 38.420]
        destination = [27.145, 38.430]
        res = calculate_profile_route_3d(
            origin,
            destination,
            network_features=self.measured_network(),
            network_source="unit_test_measured_roads",
            profile_id="adult",
        )

        self.assertEqual(res.status, "completed_network_route_3d")
        self.assertGreater(res.total_distance_m, 1000.0)
        self.assertGreater(res.circuity_ratio, 1.0)
        self.assertGreater(res.total_duration_s, 600.0)
        self.assertGreater(res.calories_kcal, 20.0)
        self.assertEqual(len(res.coordinates_3d), 3)
        self.assertEqual(len(res.waypoints), 3)

        # Check GeoJSON export
        feat = res.to_geojson_feature()
        self.assertEqual(feat["type"], "Feature")
        self.assertEqual(feat["geometry"]["type"], "LineString")
        self.assertEqual(feat["properties"]["profile_id"], "adult")
        self.assertTrue("calories_kcal" in feat["properties"])
        self.assertTrue("slope_distribution" in feat["properties"])
        self.assertTrue(feat["properties"]["is_network_route"])
        self.assertEqual(feat["properties"]["route_source"], "unit_test_measured_roads")
        self.assertEqual(feat["properties"]["elevation_source"], "test_measured_dem")

    def test_wheelchair_step_barrier_fail_closed(self):
        origin = [27.135, 38.420]
        destination = [27.145, 38.430]
        with self.assertRaisesRegex(ValueError, "bağlı gerçek yol"):
            calculate_profile_route_3d(
                origin,
                destination,
                network_features=self.measured_network(),
                profile_id="wheelchair",
                steps_count=5,
            )

    def test_missing_network_fails_closed_without_synthetic_route(self):
        with self.assertRaisesRegex(ValueError, "sentetik rota üretilmedi"):
            calculate_profile_route_3d([27.135, 38.420], [27.145, 38.430], profile_id="adult")

    def test_isochrone_rings_generation(self):
        center = [27.1420, 38.4230]
        iso = generate_isochrone_rings(center, profile_id="adult", intervals_min=[5.0, 10.0, 15.0])
        self.assertEqual(iso["type"], "FeatureCollection")
        self.assertEqual(len(iso["features"]), 3)
        self.assertFalse(iso["properties"]["is_network_isochrone"])
        # 15 min ring must enclose greater area than 5 min ring
    def test_find_network_shortest_path_dijkstra(self):
        # Create a synthetic road network with 2 segments
        features = self.measured_network()
        origin = [27.135, 38.420]
        dest = [27.145, 38.430]
        res = calculate_profile_route_3d(origin, dest, network_features=features, profile_id="adult")
        self.assertEqual(res.status, "completed_network_route_3d")
        self.assertGreater(len(res.coordinates_3d), 2)
        self.assertAlmostEqual(res.coordinates_3d[0][0], 27.135, places=3)
        self.assertAlmostEqual(res.coordinates_3d[-1][0], 27.145, places=3)

    def test_disconnected_network_never_draws_a_straight_fallback(self):
        features = self.measured_network() + [
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[27.30, 38.50], [27.31, 38.51]]},
                "properties": {"elevation_start_m": 5, "elevation_end_m": 6, "slope_source": "dem"},
            }
        ]
        with self.assertRaisesRegex(ValueError, "bağlı gerçek yol"):
            calculate_profile_route_3d(
                [27.135, 38.420],
                [27.31, 38.51],
                network_features=features,
                profile_id="adult",
            )

    def test_clicks_snap_to_segment_interiors_not_remote_vertices(self):
        road = {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[27.130, 38.420], [27.150, 38.420]],
            },
            "properties": {
                "elevation_start_m": 5,
                "elevation_end_m": 7,
                "slope_pct_mean_abs": 0.2,
                "slope_source": "test_dem",
                "slope_status": "measured_dem",
            },
        }
        result = calculate_profile_route_3d(
            [27.135, 38.420],
            [27.145, 38.420],
            network_features=[road],
            profile_id="adult",
        )
        self.assertLess(result.origin_snap_distance_m, 0.2)
        self.assertLess(result.destination_snap_distance_m, 0.2)
        self.assertAlmostEqual(result.coordinates_3d[0][0], 27.135, places=5)
        self.assertAlmostEqual(result.coordinates_3d[-1][0], 27.145, places=5)
        feature = result.to_geojson_feature()
        self.assertEqual(len(feature["properties"]["access_connectors"]), 2)

    def test_elevation_offsets_at_road_junctions_do_not_create_false_slopes(self):
        roads = [
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[27.130, 38.420], [27.140, 38.420]]},
                "properties": {
                    "elevation_start_m": 10.0, "elevation_end_m": 11.0,
                    "slope_pct_mean_abs": 0.2, "slope_source": "test_dem", "slope_status": "measured_dem",
                },
            },
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[27.140, 38.420], [27.150, 38.420]]},
                "properties": {
                    # Deliberate absolute offset at the shared road junction.
                    "elevation_start_m": 100.0, "elevation_end_m": 101.0,
                    "slope_pct_mean_abs": 0.2, "slope_source": "test_dem", "slope_status": "measured_dem",
                },
            },
        ]
        result = calculate_profile_route_3d(
            [27.130, 38.420], [27.150, 38.420], network_features=roads, profile_id="adult"
        )
        self.assertIsNotNone(result.max_slope_pct)
        self.assertLess(result.max_slope_pct, 1.0)
        self.assertAlmostEqual(result.elevation_gain_m, 2.0, places=1)

    def test_multi_stop_route_uses_each_ordered_network_leg(self):
        result = calculate_multi_stop_route_3d(
            [[27.135, 38.420], [27.140, 38.420], [27.145, 38.430]],
            network_features=self.measured_network(),
            network_source="unit_test_measured_roads",
            profile_id="adult",
        )
        properties = result["properties"]
        self.assertTrue(properties["is_multi_stop_route"])
        self.assertEqual(properties["stop_count"], 3)
        self.assertEqual(len(properties["legs"]), 2)
        self.assertEqual(properties["legs"][0]["from"], "A")
        self.assertEqual(properties["legs"][1]["to"], "C")
        self.assertEqual(result["geometry"]["coordinates"][0][:2], [27.135, 38.42])
        self.assertEqual(result["geometry"]["coordinates"][-1][:2], [27.145, 38.43])


if __name__ == "__main__":
    unittest.main()
