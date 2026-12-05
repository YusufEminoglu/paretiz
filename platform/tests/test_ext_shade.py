"""Shade and sun extension (/api/v1/ext/shade/*): solar position, prism shadows, sun hours, HTTP contracts."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import os
import math
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine import ext_shade as es  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False

BUILDINGS = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or PLATFORM.parent) / es.BUILDINGS_SOURCE
PARKS = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or PLATFORM.parent) / es.PARKS_SOURCE


def _spencer_elevation(local: datetime, lat: float, lon: float) -> float:
    """Independent check: Spencer (1971) Fourier series for declination and equation of time."""
    utc = local.astimezone(timezone.utc)
    doy = utc.timetuple().tm_yday
    g = 2 * math.pi / 365.0 * (doy - 1 + (utc.hour - 12) / 24.0)
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    eot = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g)
                    - 0.040849 * math.sin(2 * g))
    tst = utc.hour * 60 + utc.minute + eot + 4 * lon
    ha = math.radians(tst / 4.0 - 180.0)
    la = math.radians(lat)
    return math.degrees(math.asin(math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)))


class SolarPositionTests(unittest.TestCase):
    def test_meeus_example_25a_declination(self):
        # Meeus (1998) Example 25.a: 1992 October 13.0 TD, apparent declination −7°47'06" = −7.785°.
        self.assertAlmostEqual(es.declination(2448908.5), -7.785, delta=0.01)

    def test_izmir_summer_solstice_noon_elevation(self):
        # 21 June: max elevation = 90 − φ + δ = 90 − 38.419 + 23.438 ≈ 75.0° at solar noon (≈13:13 UTC+3).
        times = es.sun_times(date(2026, 6, 21))
        self.assertAlmostEqual(times["noon_elevation"], 75.02, delta=0.5)
        self.assertEqual(times["solar_noon"][:2], "13")
        # Sunrise/sunset at İzmir on 21 June ≈ 05:47 / 20:38 local (NOAA calculator, 38.42 N 27.13 E).
        rise = datetime.strptime(times["sunrise"], "%H:%M")
        sset = datetime.strptime(times["sunset"], "%H:%M")
        self.assertLess(abs((rise - datetime(1900, 1, 1, 5, 47)).total_seconds()), 5 * 60)
        self.assertLess(abs((sset - datetime(1900, 1, 1, 20, 38)).total_seconds()), 5 * 60)

    def test_izmir_known_instants_within_half_degree(self):
        tz = timezone(timedelta(hours=3))
        for when in (datetime(2026, 6, 21, 12, 0, tzinfo=tz), datetime(2026, 12, 21, 12, 0, tzinfo=tz),
                     datetime(2026, 3, 21, 9, 0, tzinfo=tz), datetime(2026, 7, 25, 16, 0, tzinfo=tz)):
            got = es.solar_position(when, es.IZMIR_LAT, es.IZMIR_LON, refraction=False)["elevation"]
            self.assertAlmostEqual(got, _spencer_elevation(when, es.IZMIR_LAT, es.IZMIR_LON), delta=0.5, msg=str(when))
        # 21 June 12:00 local: the sun is still east of south (azimuth ≈ 128.5°, elevation ≈ 68.4°).
        pos = es.solar_position(datetime(2026, 6, 21, 12, 0))
        self.assertAlmostEqual(pos["elevation"], 68.4, delta=0.5)
        self.assertAlmostEqual(pos["azimuth"], 128.5, delta=0.5)

    def test_istanbul_equinox_matches_reference_value(self):
        # NOAA-calculator value for İstanbul (41.0082 N, 28.9784 E), 21 March 2026 12:00 UTC+3: az 153.76°, el 46.23°.
        pos = es.solar_position(datetime(2026, 3, 21, 12, 0), 41.0082, 28.9784)
        self.assertAlmostEqual(pos["azimuth"], 153.76, delta=0.5)
        self.assertAlmostEqual(pos["elevation"], 46.23, delta=0.5)

    def test_parsing(self):
        self.assertEqual(es.parse_date("2026-06-21"), date(2026, 6, 21))
        self.assertEqual(es.parse_date("hot_day", year=2026), date(2026, 7, 25))
        for bad in ("2026-13-01", "21/06/2026", 20260621, None, "2016-09-07", "2010-07-25", "2101-01-01"):
            with self.assertRaises(ValueError):
                es.parse_date(bad)
        self.assertAlmostEqual(es.parse_time("13:30"), 13.5)
        for bad in ("25:00", "12:60", "12", "ab:cd", None):
            with self.assertRaises(ValueError):
                es.parse_time(bad)


class ShadowGeometryTests(unittest.TestCase):
    def cube(self, size=10.0, x=0.0, y=0.0):
        import shapely

        return shapely.box(x, y, x + size, y + size)

    def test_cube_shadow_length_and_area(self):
        import numpy as np
        import shapely

        cube = self.cube()
        elev, az = 45.0, 180.0  # sun due south at 45°: shadow 10 m long, due north
        pieces, owner = es.shadow_pieces(np.array([cube]), np.array([10.0]), az, elev)
        shadow = es.union_shadow(pieces)
        self.assertTrue(set(owner.tolist()) == {0})
        minx, miny, maxx, maxy = shadow.bounds
        self.assertAlmostEqual(maxy - 10.0, 10.0, places=2)  # extends 10 m north of the roof edge
        self.assertAlmostEqual(miny, 0.0, places=2)
        self.assertAlmostEqual(shadow.area, 200.0, places=1)  # footprint 100 + strip 10×10
        # at 30° from the south-west: length = 10 / tan 30° ≈ 17.32 m towards the north-east
        pieces, _ = es.shadow_pieces(np.array([cube]), np.array([10.0]), 225.0, 30.0)
        shadow = es.union_shadow(pieces)
        L = 10.0 / math.tan(math.radians(30.0))
        d = L / math.sqrt(2)
        self.assertAlmostEqual(shadow.bounds[2], 10.0 + d, places=2)
        self.assertAlmostEqual(shadow.bounds[3], 10.0 + d, places=2)
        # Minkowski sum of a square with a diagonal segment: 100 + 2·10·d
        self.assertAlmostEqual(shadow.area, 100.0 + 2 * 10.0 * d, delta=0.1)  # 1 cm snapping grid
        self.assertTrue(shadow.covers(shapely.Point(10.0 + d - 0.01, 10.0 + d - 0.01)))
        # the faster map-display path is exact for convex footprints
        display = shapely.union_all(es.display_shadow_pieces(np.array([cube]), np.array([10.0]), 225.0, 30.0))
        self.assertAlmostEqual(display.area, 100.0 + 2 * 10.0 * d, delta=0.1)

    def test_concave_footprint_is_exact(self):
        import numpy as np
        import shapely

        # U-shaped footprint (500 m²) open to the north, 5 m tall, sun due south at 45°: the courtyard floor
        # (10×10) is shaded only 5 m deep (50 m²) and each arm adds a 10×5 strip (2×50 m²) → 650 m².
        # A convex-hull shortcut would wrongly fill the whole courtyard (750 m²).
        u = shapely.Polygon([(0, 0), (30, 0), (30, 20), (20, 20), (20, 10), (10, 10), (10, 20), (0, 20)])
        pieces, _ = es.shadow_pieces(np.array([u]), np.array([5.0]), 180.0, 45.0)
        shadow = es.union_shadow(pieces)
        self.assertAlmostEqual(shadow.area, 650.0, places=1)
        self.assertFalse(shadow.covers(shapely.Point(15, 18)))

    def test_low_sun_returns_no_shadow(self):
        import numpy as np

        pieces, owner = es.shadow_pieces(np.array([self.cube()]), np.array([10.0]), 90.0, 2.5)
        self.assertEqual(len(pieces), 0)
        scene = es.Scene(np.array([self.cube()]), np.array([10.0]))
        shade, idx = es.shade_on(scene, self.cube(x=20.0), 90.0, 2.0)
        self.assertIsNone(shade)

    def test_shade_share_on_neighbour(self):
        import numpy as np
        import shapely

        scene = es.Scene(np.array([self.cube()]), np.array([10.0]))
        target = shapely.box(0, 10, 10, 30)  # 10×20 m strip north of the cube
        shade, idx = es.shade_on(scene, target, 180.0, 45.0)
        self.assertAlmostEqual(shade.area / target.area, 0.5, places=3)
        self.assertEqual(idx.tolist(), [0])

    def test_missing_heights_are_counted_not_zero(self):
        import numpy as np
        import shapely

        geoms = np.array([self.cube(), self.cube(x=0.0, y=-30.0), self.cube(x=-30.0)])
        scene = es.Scene(geoms, np.array([10.0, np.nan, np.nan]))
        counts = scene.missing_in(shapely.box(-50, -50, 50, 50))
        self.assertEqual(counts["n_buildings"], 3)
        self.assertEqual(counts["n_missing_height"], 2)
        # missing buildings cast nothing (they are not treated as 0 m buildings that happen to cast nothing either)
        self.assertEqual(int(scene.valid.sum()), 1)
        self.assertTrue(np.isnan(scene.heights[1]))
        # with the labelled storey assumption heights come from n_kat × 3 m
        assumed = es.Scene(geoms, np.array([10.0, 6.0, np.nan]), np.array([False, True, False]))
        c2 = assumed.missing_in(shapely.box(-50, -50, 50, 50))
        self.assertEqual(c2["n_missing_height"], 1)
        self.assertEqual(c2["n_assumed_height"], 1)

    def test_scene_cache_bounded_by_building_count(self):
        import shapely
        from collections import OrderedDict

        data = es.ShadeData.__new__(es.ShadeData)
        data._scenes = OrderedDict()
        data._lock = __import__("threading").RLock()
        data.timings = {}
        import geopandas as gpd
        import numpy as np

        n = 60_000  # each of four clusters holds 60k building parts → at most two scenes fit under 150k
        i = np.arange(n)
        xs = np.concatenate([k * 5000.0 + (i % 300) * 0.3 for k in range(4)])
        ys = np.concatenate([(i // 300) * 0.3 for _ in range(4)])
        pts = gpd.GeoDataFrame({"b_height": np.full(len(xs), 10.0)}, geometry=shapely.box(xs, ys, xs + 0.2, ys + 0.2), crs=5253)
        data._buildings = lambda: pts
        for k in range(4):
            data.scene_for(shapely.box(k * 5000.0, 0, k * 5000.0 + 10, 10))
        total = sum(len(s) for s in data._scenes.values())
        self.assertLessEqual(total, es.SCENE_CACHE_MAX_BUILDINGS)
        self.assertEqual(len(data._scenes), 2)
        self.assertTrue(all(len(s) == n for s in data._scenes.values()))

    def test_sun_hours_grid_synthetic_scene(self):
        import numpy as np
        import shapely

        # A 20 m tall slab just south of a 40×40 m square: the southern cells lose sun, the northern ones keep it.
        slab = shapely.box(500000, 4250000 - 12, 500040, 4250000 - 2)
        scene = es.Scene(np.array([slab]), np.array([20.0]))
        target = shapely.box(500000, 4250000, 500040, 4250040)
        grid = es.sun_hours_grid(scene, target, date(2026, 12, 21), es.IZMIR_LAT, es.IZMIR_LON, step_min=20)
        self.assertEqual(grid["n_cells"], 64)
        vals = grid["values"].reshape(grid["ny"], grid["nx"])
        self.assertGreater(grid["possible_hours"], 7.0)
        self.assertLess(grid["possible_hours"], 10.0)
        # winter noon shadow of a 20 m slab ≈ 20 / tan 28.2° ≈ 37 m: the north row (37.5 m away) keeps most of the
        # day, the cells right behind the slab centre get no direct sun at all, and sun hours rise northwards.
        rows = vals.mean(axis=1)
        self.assertGreater(rows[0], grid["possible_hours"] - 2.0)
        self.assertEqual(float(vals[-1, 3]), 0.0)
        self.assertTrue(all(rows[i] >= rows[i + 1] for i in range(len(rows) - 1)))
        self.assertGreaterEqual(grid["min"], 0.0)
        self.assertLessEqual(grid["max"], grid["possible_hours"] + 1e-9)
        # an empty scene gives every cell the full possible sunshine
        empty = es.Scene(np.array([shapely.box(0, 0, 1, 1)]), np.array([np.nan]))
        g2 = es.sun_hours_grid(empty, target, date(2026, 12, 21), es.IZMIR_LAT, es.IZMIR_LON, step_min=20)
        self.assertAlmostEqual(g2["min"], g2["possible_hours"], places=6)
        self.assertEqual(len(es.grid_corners_4326(grid)), 4)


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI TestClient unavailable")
class ShadeHttpValidationTests(unittest.TestCase):
    def test_status_and_sun(self):
        r = client.get("/api/v1/ext/shade/status")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["provenance"]["status"], "exploratory")
        self.assertEqual({p["key"] for p in body["presets"]},
                         {"summer_solstice", "spring_equinox", "autumn_equinox", "winter_solstice", "hot_day"})
        r = client.get("/api/v1/ext/shade/sun", params={"date": "2026-06-21", "time": "12:00"})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertAlmostEqual(body["elevation"], 68.4, delta=0.5)
        self.assertEqual(body["provenance"]["status"], "exploratory")
        self.assertEqual(len(body["curve"]), 97)

    def test_scattered_or_heavy_geometry_is_422(self):
        # two 10 m squares at opposite ends of İzmir: tiny area, huge extent → rejected before any scene load
        far = {"type": "MultiPolygon", "coordinates": [
            [[[26.95, 38.30], [26.9501, 38.30], [26.9501, 38.3001], [26.95, 38.3001], [26.95, 38.30]]],
            [[[27.30, 38.50], [27.3001, 38.50], [27.3001, 38.5001], [27.30, 38.5001], [27.30, 38.50]]]]}
        r = client.post("/api/v1/ext/shade/analyze", json={"target": {"type": "polygon", "geometry": far}})
        self.assertEqual(r.status_code, 422)
        self.assertIn("köşegen", r.json()["detail"])
        import math as _m
        ring = [[27.14 + 0.001 * _m.cos(2 * _m.pi * k / 2500), 38.43 + 0.001 * _m.sin(2 * _m.pi * k / 2500)] for k in range(2500)]
        ring.append(ring[0])
        r = client.post("/api/v1/ext/shade/sunhours", json={"target": {"type": "polygon", "geometry": {"type": "Polygon", "coordinates": [ring]}}})
        self.assertEqual(r.status_code, 422)
        # a long thin view under the area cap is still refused by its diagonal
        r = client.get("/api/v1/ext/shade/shadows", params={"bbox": "27.00,38.430,27.30,38.4302"})
        self.assertEqual(r.status_code, 413)
        r = client.get("/api/v1/ext/shade/sun", params={"date": "2015-06-21"})
        self.assertEqual(r.status_code, 422)

    def test_bad_inputs_are_422(self):
        self.assertEqual(client.get("/api/v1/ext/shade/sun", params={"date": "2026-02-30"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/shade/sun", params={"time": "24:10"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/shade/shadows", params={"bbox": "27.1,38.4,27.0,38.5"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/shade/shadows", params={"bbox": "a,b,c,d"}).status_code, 422)
        r = client.post("/api/v1/ext/shade/analyze", json={"target": {"type": "polygon", "geometry": {"type": "Point", "coordinates": [27.1, 38.4]}}})
        self.assertEqual(r.status_code, 422)
        r = client.post("/api/v1/ext/shade/analyze", json={"target": {"type": "elsewhere"}})
        self.assertEqual(r.status_code, 422)
        big = {"type": "Polygon", "coordinates": [[[27.10, 38.40], [27.13, 38.40], [27.13, 38.43], [27.10, 38.43], [27.10, 38.40]]]}
        r = client.post("/api/v1/ext/shade/analyze", json={"target": {"type": "polygon", "geometry": big}})
        self.assertEqual(r.status_code, 422)
        r = client.post("/api/v1/ext/shade/analyze", json={"target": {"type": "polygon", "geometry": big}, "date": "2026/06/21"})
        self.assertEqual(r.status_code, 422)
        r = client.post("/api/v1/ext/shade/analyze", json={"target": {"type": "polygon", "geometry": big}, "hours": [25]})
        self.assertEqual(r.status_code, 422)


@unittest.skipUnless(TEST_CLIENT_AVAILABLE and BUILDINGS.is_file() and PARKS.is_file(), "real building/park layers absent")
class ShadeHttpRealDataTests(unittest.TestCase):
    PARK = "OS02083"  # Konak park among dense buildings

    def test_analyze_existing_park(self):
        r = client.post("/api/v1/ext/shade/analyze", json={"target": {"type": "park", "id": self.PARK}, "date": "2026-06-21"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["provenance"]["status"], "exploratory")
        hourly = body["results"][0]["hourly"]
        self.assertEqual(len(hourly), 15)
        self.assertEqual([h["hour"] for h in hourly], list(range(6, 21)))
        values = [h["shaded_share"] for h in hourly]
        self.assertGreaterEqual(sum(v is not None for v in values), 13)
        for h in hourly:
            if h["shaded_share"] is None:
                self.assertTrue(h["sun_low"])  # null only when the sun is too low, never zero-filled
            else:
                self.assertGreaterEqual(h["shaded_share"], 0.0)
                self.assertLessEqual(h["shaded_share"], 1.0)
        self.assertIn("n_missing_height", body["buildings"])
        self.assertIsNotNone(body["results"][0]["cool_hours"]["mean_shaded_share"])
        self.assertEqual(body["target"]["geometry"]["type"] in ("Polygon", "MultiPolygon"), True)

    def test_unknown_park_404_and_multi_date(self):
        self.assertEqual(client.post("/api/v1/ext/shade/analyze", json={"target": {"type": "park", "id": "OS99999"}}).status_code, 404)
        r = client.post("/api/v1/ext/shade/analyze", json={"target": {"type": "park", "id": self.PARK},
                                                           "dates": ["summer_solstice", "winter_solstice"], "hours": [9, 12, 15]})
        self.assertEqual(r.status_code, 200, r.text)
        res = r.json()["results"]
        self.assertEqual(len(res), 2)
        self.assertEqual(len(res[1]["hourly"]), 3)

    def test_sunhours_and_shadows(self):
        r = client.post("/api/v1/ext/shade/sunhours", json={"target": {"type": "park", "id": self.PARK}, "date": "2026-12-21", "geojson": True})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(len(body["values"]), body["nx"] * body["ny"])
        self.assertLessEqual(body["max"], body["possible_hours"] + 1e-6)
        self.assertEqual(len(body["cells"]["features"]), body["n_cells"])
        self.assertEqual(body["provenance"]["status"], "exploratory")
        r = client.get("/api/v1/ext/shade/shadows", params={"bbox": "27.135,38.425,27.145,38.432", "date": "2026-12-21", "time": "10:00"})
        self.assertEqual(r.status_code, 200, r.text)
        fc = r.json()
        self.assertEqual(fc["type"], "FeatureCollection")
        self.assertGreater(len(fc["features"]), 0)
        self.assertEqual(fc["provenance"]["status"], "exploratory")
        r = client.get("/api/v1/ext/shade/shadows", params={"bbox": "27.05,38.38,27.20,38.48", "date": "2026-12-21", "time": "10:00"})
        self.assertEqual(r.status_code, 413)
        r = client.get("/api/v1/ext/shade/shadows", params={"bbox": "27.135,38.425,27.145,38.432", "date": "2026-12-21", "time": "06:00"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["sun"]["sun_low"])
        self.assertEqual(r.json()["features"], [])


if __name__ == "__main__":
    unittest.main()
