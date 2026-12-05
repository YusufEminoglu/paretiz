"""Tests for the 'importer' extension (engine.ext_importer + /api/v1/ext/importer/*)."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import geopandas as gpd
from shapely.geometry import Point, Polygon

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine import ext_importer as ei  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import app as _app, create_app

    CLIENT = TestClient(_app if _app is not None else create_app())
except (ImportError, RuntimeError):
    CLIENT = None


def _make_shapefile_zip_bytes(include_prj: bool = True) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        gdf = gpd.GeoDataFrame(
            {"name": ["Park A", "Park B"], "score": [10, 25]},
            geometry=[Point(27.141, 38.423), Point(27.145, 38.425)],
            crs="EPSG:4326",
        )
        shp_path = tmp_dir / "sample_pts.shp"
        gdf.to_file(shp_path)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in tmp_dir.iterdir():
                if not include_prj and item.suffix.lower() == ".prj":
                    continue
                zf.write(item, arcname=item.name)
        return buf.getvalue()


def _make_gpkg_bytes() -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        gpkg_path = tmp_dir / "sample.gpkg"
        gdf1 = gpd.GeoDataFrame(
            {"label": ["Poly 1"], "val": [42.5]},
            geometry=[Polygon([(27.135, 38.420), (27.140, 38.420), (27.140, 38.425), (27.135, 38.425)])],
            crs="EPSG:4326",
        )
        gdf1.to_file(gpkg_path, layer="parks_layer", driver="GPKG")
        return gpkg_path.read_bytes()


@unittest.skipUnless(CLIENT is not None, "FastAPI TestClient unavailable")
class ImporterExtensionAPITests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="paretiz_imp_test_")
        self.upload_dir = Path(self._tmp.name)
        self._prev_env = os.environ.get(ei.UPLOAD_DIR_ENV)
        os.environ[ei.UPLOAD_DIR_ENV] = str(self.upload_dir)

    def tearDown(self) -> None:
        if self._prev_env is None:
            os.environ.pop(ei.UPLOAD_DIR_ENV, None)
        else:
            os.environ[ei.UPLOAD_DIR_ENV] = self._prev_env
        self._tmp.cleanup()

    def assert_exploratory(self, payload: dict) -> None:
        prov = payload["provenance"]
        self.assertEqual(prov["status"], "exploratory")
        self.assertFalse(prov["thesis_result"])
        self.assertTrue(prov["assumptions"])

    def test_geojson_upload_roundtrip_and_isolation(self) -> None:
        fc = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"title": "Konak Noktası", "weight": 12.5},
                    "geometry": {"type": "Point", "coordinates": [27.142, 38.423]},
                },
                {
                    "type": "Feature",
                    "properties": {"title": "Alsancak", "weight": None},
                    "geometry": {"type": "Point", "coordinates": [27.144, 38.436]},
                },
            ],
        }
        up = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("pts.geojson", json.dumps(fc).encode("utf-8"), "application/geo+json")},
            data={"name": "Deneme GeoJSON"},
        )
        self.assertEqual(up.status_code, 200, up.text)
        body = up.json()
        self.assert_exploratory(body)
        layer = body["layer"]
        lid = layer["id"]
        self.assertEqual(layer["name"], "Deneme GeoJSON")
        self.assertEqual(layer["feature_count"], 2)
        self.assertEqual(layer["geometry_type"], "Point")
        self.assertEqual(layer["analysis_crs"], "EPSG:5253")
        self.assertEqual(layer["display_crs"], "EPSG:4326")

        # Stored strictly inside isolated temp folder, with EPSG:5253 parquet + EPSG:4326 geojson
        layer_dir = self.upload_dir / lid
        self.assertTrue((layer_dir / "analysis.parquet").is_file())
        self.assertTrue((layer_dir / "web.geojson").is_file())
        pq = gpd.read_parquet(layer_dir / "analysis.parquet")
        self.assertEqual(pq.crs.to_epsg(), 5253)

        # List layers
        lst = CLIENT.get("/api/v1/ext/importer/layers")
        self.assertEqual(lst.status_code, 200)
        self.assertIn(lid, [item["id"] for item in lst.json()["layers"]])

        # Get geojson + bbox filter
        gj = CLIENT.get(f"/api/v1/ext/importer/layer/{lid}.geojson")
        self.assertEqual(gj.status_code, 200)
        self.assert_exploratory(gj.json())
        self.assertEqual(len(gj.json()["features"]), 2)

        gj_bbox = CLIENT.get(f"/api/v1/ext/importer/layer/{lid}.geojson", params={"bbox": "27.140,38.420,27.143,38.425"})
        self.assertEqual(gj_bbox.status_code, 200)
        self.assertEqual(len(gj_bbox.json()["features"]), 1)

        # Schema & preview rows
        sch = CLIENT.get(f"/api/v1/ext/importer/layer/{lid}/schema")
        self.assertEqual(sch.status_code, 200)
        self.assertEqual(len(sch.json()["preview_rows"]), 2)
        self.assertIsNone(sch.json()["preview_rows"][1]["weight"])

    def test_csv_lon_lat_upload_and_override(self) -> None:
        csv_bytes = "id,lon,lat,visitors\n1,27.142,38.423,120\n2,27.148,38.428,80\n".encode("utf-8")
        res = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("spots.csv", csv_bytes, "text/csv")},
        )
        self.assertEqual(res.status_code, 200, res.text)
        layer = res.json()["layer"]
        self.assertEqual(layer["feature_count"], 2)
        self.assertEqual(layer["geometry_type"], "Point")
        self.assertEqual(layer["detected_crs"], "EPSG:4326")

        # Generic x/y CSV without CRS is refused, then succeeds with CRS override
        xy_csv = "id,x,y\n1,512390,4252850\n".encode("utf-8")
        refused = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("tm27.csv", xy_csv, "text/csv")},
        )
        self.assertEqual(refused.status_code, 422)

        ok = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("tm27.csv", xy_csv, "text/csv")},
            data={"crs": "EPSG:5253", "lon_col": "x", "lat_col": "y"},
        )
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.json()["layer"]["detected_crs"], "EPSG:5253")

    def test_zipped_shapefile_and_gpkg_upload(self) -> None:
        shp_zip = _make_shapefile_zip_bytes(include_prj=True)
        res = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("parks.zip", shp_zip, "application/zip")},
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["layer"]["feature_count"], 2)
        self.assertEqual(res.json()["layer"]["format"], "shapefile_zip")

        gpkg = _make_gpkg_bytes()
        gres = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("polys.gpkg", gpkg, "application/geopackage+sqlite3")},
            data={"layer": "parks_layer"},
        )
        self.assertEqual(gres.status_code, 200, gres.text)
        self.assertEqual(gres.json()["layer"]["geometry_type"], "Polygon")
        self.assertEqual(gres.json()["layer"]["source_layer"], "parks_layer")

    def test_zip_slip_and_nested_archive_rejected(self) -> None:
        buf_slip = io.BytesIO()
        with zipfile.ZipFile(buf_slip, "w") as zf:
            zf.writestr("../../evil.txt", "nope")
        res = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("slip.zip", buf_slip.getvalue(), "application/zip")},
        )
        self.assertEqual(res.status_code, 422)

        buf_nested = io.BytesIO()
        with zipfile.ZipFile(buf_nested, "w") as zf:
            zf.writestr("inner.zip", b"PK\x03\x04")
        res_nested = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("nested.zip", buf_nested.getvalue(), "application/zip")},
        )
        self.assertEqual(res_nested.status_code, 422)

    def test_unknown_extension_and_oversize_rejected(self) -> None:
        res_ext = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        )
        self.assertEqual(res_ext.status_code, 415)

        with mock.patch.object(ei, "MAX_UPLOAD_BYTES", 128):
            big_fc = {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"pad": "x" * 300},
                        "geometry": {"type": "Point", "coordinates": [27.14, 38.42]},
                    }
                ],
            }
            res_big = CLIENT.post(
                "/api/v1/ext/importer/upload",
                files={"file": ("big.geojson", json.dumps(big_fc).encode("utf-8"), "application/geo+json")},
            )
            self.assertEqual(res_big.status_code, 413)

    def test_unknown_crs_refused(self) -> None:
        shp_no_prj = _make_shapefile_zip_bytes(include_prj=False)
        res = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("noprj.zip", shp_no_prj, "application/zip")},
        )
        self.assertEqual(res.status_code, 422)

        # Providing CRS override lets it succeed
        res_ok = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("noprj.zip", shp_no_prj, "application/zip")},
            data={"crs": "EPSG:4326"},
        )
        self.assertEqual(res_ok.status_code, 200, res_ok.text)

    def test_zonal_count_inside_konak_and_near_parks(self) -> None:
        # Three synthetic points inside Konak (Basmane / Alsancak / Konak square area)
        fc = {
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature", "properties": {"val": 10}, "geometry": {"type": "Point", "coordinates": [27.1415, 38.4225]}},
                {"type": "Feature", "properties": {"val": 20}, "geometry": {"type": "Point", "coordinates": [27.1422, 38.4232]}},
                {"type": "Feature", "properties": {"val": 30}, "geometry": {"type": "Point", "coordinates": [27.1310, 38.4190]}},
            ],
        }
        up = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("konak_pts.geojson", json.dumps(fc).encode("utf-8"), "application/geo+json")},
        )
        self.assertEqual(up.status_code, 200, up.text)
        lid = up.json()["layer"]["id"]

        zonal = CLIENT.get(f"/api/v1/ext/importer/layer/{lid}/zonal", params={"scale": "mahalle", "stat": "count"})
        self.assertEqual(zonal.status_code, 200, zonal.text)
        zdata = zonal.json()
        self.assert_exploratory(zdata)
        self.assertEqual(zdata["properties"]["matched_features"], 3)
        total_counted = sum(int(f["properties"]["value"]) for f in zdata["features"])
        self.assertEqual(total_counted, 3)
        konak_hits = [f for f in zdata["features"] if f["properties"]["value"] > 0 and "konak" in f["properties"]["label"].lower()]
        self.assertTrue(len(konak_hits) >= 1)

        # H3 zonal count on the same points
        zonal_h3 = CLIENT.get(f"/api/v1/ext/importer/layer/{lid}/zonal", params={"scale": "h3", "stat": "count"})
        self.assertEqual(zonal_h3.status_code, 200, zonal_h3.text)
        self.assertEqual(zonal_h3.json()["properties"]["matched_features"], 3)
        self.assertEqual(sum(int(f["properties"]["value"]) for f in zonal_h3.json()["features"]), 3)

        # Mean on empty mahalle must stay None ("Veri yok"), never 0
        zmean = CLIENT.get(f"/api/v1/ext/importer/layer/{lid}/zonal", params={"scale": "mahalle", "stat": "mean", "field": "val"})
        self.assertEqual(zmean.status_code, 200, zmean.text)
        zero_hit_vals = [f["properties"]["value"] for f in zmean.json()["features"] if f["properties"]["feature_count"] == 0]
        self.assertTrue(all(v is None for v in zero_hit_vals))

        # Near-parks Euclidean (Öklid)
        np_res = CLIENT.get(f"/api/v1/ext/importer/layer/{lid}/near-parks")
        self.assertEqual(np_res.status_code, 200, np_res.text)
        np_data = np_res.json()
        self.assert_exploratory(np_data)
        self.assertIn("Öklid", np_data["properties"]["distance_label"])
        self.assertEqual(np_data["properties"]["valid_count"], 3)
        self.assertTrue(all(f["properties"]["near_park_euclid_m"] >= 0 for f in np_data["features"]))

    def test_delete_and_expiry(self) -> None:
        fc = {
            "type": "FeatureCollection",
            "features": [{"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [27.14, 38.42]}}],
        }
        up = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("del.geojson", json.dumps(fc).encode("utf-8"), "application/geo+json")},
        )
        self.assertEqual(up.status_code, 200)
        lid = up.json()["layer"]["id"]
        self.assertTrue((self.upload_dir / lid).is_dir())

        dele = CLIENT.delete(f"/api/v1/ext/importer/layer/{lid}")
        self.assertEqual(dele.status_code, 200)
        self.assertTrue(dele.json()["deleted"])
        self.assertFalse((self.upload_dir / lid).exists())
        self.assertEqual(CLIENT.get(f"/api/v1/ext/importer/layer/{lid}.geojson").status_code, 404)

        # Auto-expire after 24 h on list
        up2 = CLIENT.post(
            "/api/v1/ext/importer/upload",
            files={"file": ("old.geojson", json.dumps(fc).encode("utf-8"), "application/geo+json")},
        )
        lid2 = up2.json()["layer"]["id"]
        meta_path = self.upload_dir / lid2 / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["created_at"] = time.time() - (25 * 3600)
        meta_path.write_text(json.dumps(meta), encoding="utf-8")

        lst = CLIENT.get("/api/v1/ext/importer/layers")
        self.assertEqual(lst.status_code, 200)
        self.assertNotIn(lid2, [item["id"] for item in lst.json()["layers"]])
        self.assertFalse((self.upload_dir / lid2).exists())


class _FakeStats:
    """Single 1 km × 1 km EPSG:5253 zone standing in for the mahalle layer."""

    def __init__(self, zone):
        import shapely

        self.frame = gpd.GeoDataFrame({"unit_id": ["Z1"], "ilce_src": ["TEST"], "mahalle_src": ["ZONE"]},
                                      geometry=[zone], crs="EPSG:5253")
        geoms = self.frame.geometry.to_numpy()
        self._m = {"frame": self.frame, "geoms": geoms, "tree": shapely.STRtree(geoms), "area": shapely.area(geoms)}

    def mahalle(self):
        return self._m


class ImporterEngineFixTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="paretiz_imp_eng_")
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _ingest_polygons(self, polys_5253, values):
        frame = gpd.GeoDataFrame({"v": values}, geometry=polys_5253, crs="EPSG:5253").to_crs(4326)
        meta = ei.ingest_upload(filename="polys.geojson", raw_bytes=frame.to_json().encode("utf-8"), upload_root=self.root)
        return meta["id"]

    def test_polygon_mean_is_area_weighted_value(self) -> None:
        from shapely.geometry import box

        x0, y0 = 500000.0, 4250000.0
        zone = box(x0, y0, x0 + 1000, y0 + 1000)
        inside = box(x0 + 100, y0 + 100, x0 + 170, y0 + 170)            # 70 × 70 m, fully inside
        lid = self._ingest_polygons([inside], [100.0])
        stats = _FakeStats(zone)
        geo = [{"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}]
        mean = ei.zonal_summary(self.root, lid, stats, stat="mean", field="v", zone_geoms_wgs84=geo)
        self.assertAlmostEqual(mean["features"][0]["properties"]["value"], 100.0, places=2)
        total = ei.zonal_summary(self.root, lid, stats, stat="sum", field="v", zone_geoms_wgs84=geo)
        self.assertAlmostEqual(total["features"][0]["properties"]["value"], 100.0, places=2)

    def test_polygon_mean_weights_by_clipped_area_and_sum_by_share(self) -> None:
        from shapely.geometry import box

        x0, y0 = 500000.0, 4250000.0
        zone = box(x0, y0, x0 + 1000, y0 + 1000)
        a = box(x0 + 100, y0 + 100, x0 + 200, y0 + 200)                 # 10 000 m², v=100, inside
        b = box(x0 + 950, y0 + 100, x0 + 1050, y0 + 200)                # 10 000 m², half inside, v=400
        lid = self._ingest_polygons([a, b], [100.0, 400.0])
        stats = _FakeStats(zone)
        geo = [{"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}]
        mean = ei.zonal_summary(self.root, lid, stats, stat="mean", field="v", zone_geoms_wgs84=geo)["features"][0]["properties"]["value"]
        self.assertAlmostEqual(mean, (100 * 10000 + 400 * 5000) / 15000, delta=0.5)
        total = ei.zonal_summary(self.root, lid, stats, stat="sum", field="v", zone_geoms_wgs84=geo)["features"][0]["properties"]["value"]
        self.assertAlmostEqual(total, 100 + 400 * 0.5, delta=0.5)

    def test_zip_entry_cap(self) -> None:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for i in range(ei.MAX_ZIP_ENTRIES + 1):
                zf.writestr(f"f{i}.txt", "x")
        with self.assertRaises(ei.ImporterError) as ctx:
            ei._safe_extract_zip(buf.getvalue(), self.root / "x")
        self.assertEqual(ctx.exception.status_code, 422)

    def test_store_layer_and_byte_quota(self) -> None:
        import uuid

        for _ in range(3):
            (self.root / str(uuid.uuid4())).mkdir()
        with mock.patch.object(ei, "MAX_STORED_LAYERS", 3):
            with self.assertRaises(ei.ImporterError) as ctx:
                ei.check_store_quota(self.root, 10)
            self.assertEqual(ctx.exception.status_code, 413)
        (self.root / str(uuid.uuid4())).mkdir()
        big = self.root / next(p.name for p in self.root.iterdir()) / "blob.bin"
        big.write_bytes(b"0" * 2048)
        with mock.patch.object(ei, "MAX_STORE_BYTES", 3000):
            ei.check_store_quota(self.root, 500)
            with self.assertRaises(ei.ImporterError) as ctx:
                ei.check_store_quota(self.root, 1500)
            self.assertEqual(ctx.exception.status_code, 413)

    def test_purged_layer_read_is_404(self) -> None:
        from shapely.geometry import box

        lid = self._ingest_polygons([box(500000, 4250000, 500050, 4250050)], [1.0])
        real_read = Path.read_text

        def flaky(self_path, *a, **k):
            if self_path.name == "web.geojson":
                raise FileNotFoundError("purged concurrently")
            return real_read(self_path, *a, **k)

        with mock.patch.object(Path, "read_text", flaky):
            with self.assertRaises(ei.ImporterError) as ctx:
                ei.get_geojson(self.root, lid)
        self.assertEqual(ctx.exception.status_code, 404)

    @unittest.skipIf(CLIENT is None, "FastAPI TestClient unavailable")
    def test_upload_quota_http_413(self) -> None:
        prev = os.environ.get(ei.UPLOAD_DIR_ENV)
        os.environ[ei.UPLOAD_DIR_ENV] = str(self.root)
        try:
            fc = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [27.14, 38.42]}}]}
            with mock.patch.object(ei, "MAX_STORED_LAYERS", 1):
                first = CLIENT.post("/api/v1/ext/importer/upload", files={"file": ("a.geojson", json.dumps(fc).encode(), "application/geo+json")})
                self.assertEqual(first.status_code, 200, first.text)
                second = CLIENT.post("/api/v1/ext/importer/upload", files={"file": ("b.geojson", json.dumps(fc).encode(), "application/geo+json")})
                self.assertEqual(second.status_code, 413, second.text)
        finally:
            if prev is None:
                os.environ.pop(ei.UPLOAD_DIR_ENV, None)
            else:
                os.environ[ei.UPLOAD_DIR_ENV] = prev


if __name__ == "__main__":
    unittest.main()
