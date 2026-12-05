"""mapux extension: field typing, EPSG:4326 <-> EPSG:5253 transform and the read-only routes."""
from pathlib import Path
import re
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from api.extensions.mapux import field_metadata, transform_point  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
except (ImportError, RuntimeError):  # pragma: no cover
    client = None


class MapuxHelperTests(unittest.TestCase):
    def test_field_metadata_types_ranges_and_missing(self):
        features = [
            {"properties": {"a": 1, "b": "x", "c": True, "d": None, "e": 2.5}},
            {"properties": {"a": 3.5, "b": None, "c": False, "d": None, "e": "7"}},
        ]
        meta = {f["name"]: f for f in field_metadata(features, {"a": {"label": "Alan A", "unit": "m²", "other": "ignored"}})}
        self.assertEqual(meta["a"]["type"], "number")
        self.assertEqual((meta["a"]["min"], meta["a"]["max"]), (1, 3.5))
        self.assertEqual(meta["a"]["label"], "Alan A")
        self.assertEqual(meta["a"]["unit"], "m²")
        self.assertNotIn("other", meta["a"])
        self.assertEqual(meta["b"]["type"], "text")
        self.assertEqual(meta["b"]["missing"], 1)
        self.assertEqual(meta["c"]["type"], "boolean")  # bools are never numeric
        self.assertEqual(meta["d"]["type"], "text")
        self.assertEqual(meta["d"]["missing"], 2)
        self.assertEqual(meta["e"]["type"], "text")  # mixed number/string stays text

    def test_transform_round_trip_matches_tm27(self):
        forward = transform_point(27.142, 38.423, "4326")
        self.assertAlmostEqual(forward["easting"], 512400.232, places=2)
        self.assertAlmostEqual(forward["northing"], 4254460.773, places=2)
        back = transform_point(forward["easting"], forward["northing"], "5253")
        self.assertAlmostEqual(back["lon"], 27.142, places=7)
        self.assertAlmostEqual(back["lat"], 38.423, places=7)

    def test_transform_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            transform_point(200, 10, "4326")
        with self.assertRaises(ValueError):
            transform_point(1, 1, "3857")
        with self.assertRaises(ValueError):
            transform_point(float("nan"), 1, "4326")


class MapuxFrontendStaticTests(unittest.TestCase):
    def test_strings_tr_en_have_same_keys_and_placeholders(self):
        text = (PLATFORM / "static" / "ext" / "mapux.js").read_text(encoding="utf-8")
        block = text[text.index("X.strings({"):text.index("/* ------------------------------------------------------------------ shared state")]
        tr = block[block.index("tr: {"):block.index("en: {")]
        en = block[block.index("en: {"):]
        pair = re.compile(r'"(mapux\.[\w.]+)":\s*"((?:[^"\\]|\\.)*)"')
        tr_map, en_map = dict(pair.findall(tr)), dict(pair.findall(en))
        self.assertGreater(len(tr_map), 150)
        self.assertEqual(set(tr_map), set(en_map))
        for key in tr_map:
            self.assertEqual(set(re.findall(r"\{(\w+)\}", tr_map[key])), set(re.findall(r"\{(\w+)\}", en_map[key])), key)
        used = set(re.findall(r'"(mapux\.[a-z_]+\.[\w]+)"', text[text.index("/* ------------------------------------------------------------------ shared state"):]))
        missing = {key for key in used if key not in tr_map and not key.endswith(".")}
        self.assertFalse(missing, missing)

    def test_no_external_urls_eval_or_dialogs(self):
        for name in ("mapux.js", "mapux.css"):
            text = (PLATFORM / "static" / "ext" / name).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"https?://", name)
            self.assertNotRegex(text, r"\beval\(|new Function\(|\balert\(|\bconfirm\(|\bprompt\(", name)
        js = (PLATFORM / "static" / "ext" / "mapux.js").read_text(encoding="utf-8")
        for match in re.finditer(r"localStorage\.\w+\(", js):
            window = js[max(0, match.start() - 120):match.start()]
            self.assertIn("try", window, "localStorage access outside try/catch")
        ids = re.findall(r'id: `\$\{PFX\}([\w-]+)`', js)
        self.assertTrue(ids)
        self.assertIn('const PFX = "ext-mapux-"', js)


class ExtensionLoaderIsolationTests(unittest.TestCase):
    def test_broken_extension_does_not_stop_others(self):
        import types
        from unittest import mock

        import api.extensions as ext

        calls = []
        good = types.SimpleNamespace(register=lambda app, ctx: calls.append("good"))

        def fake_import(name):
            if name.endswith(".broken"):
                raise ImportError("boom")
            return good

        infos = [types.SimpleNamespace(name="broken"), types.SimpleNamespace(name="good"), types.SimpleNamespace(name="_private")]
        app = types.SimpleNamespace(state=types.SimpleNamespace())
        with mock.patch.object(ext.pkgutil, "iter_modules", return_value=infos), \
                mock.patch.object(ext.importlib, "import_module", side_effect=fake_import), \
                self.assertLogs("paretiz.extensions", level="ERROR"):
            loaded = ext.register_all(app, object())
        self.assertEqual(loaded, ["good"])
        self.assertEqual(calls, ["good"])
        self.assertEqual(app.state.paretiz_extensions_failed, ["broken"])


@unittest.skipIf(client is None, "FastAPI test client unavailable")
class MapuxRouteTests(unittest.TestCase):
    def test_transform_route(self):
        res = client.get("/api/v1/ext/mapux/transform", params={"x": 27.142, "y": 38.423, "src": "4326"})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertAlmostEqual(body["easting"], 512400.232, places=2)
        self.assertEqual(body["provenance"]["status"], "exploratory")
        self.assertFalse(body["provenance"]["thesis_result"])
        self.assertEqual(client.get("/api/v1/ext/mapux/transform", params={"x": 1, "y": 1, "src": "9999"}).status_code, 422)

    def test_datasets_catalog(self):
        res = client.get("/api/v1/ext/mapux/datasets")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        ids = {item["id"] for item in body["datasets"]}
        self.assertIn("cand:create", ids)
        self.assertTrue(all(not i.startswith("layer:source_") for i in ids))
        self.assertEqual(body["provenance"]["status"], "exploratory")

    def test_unknown_dataset_and_bad_bbox(self):
        self.assertEqual(client.get("/api/v1/ext/mapux/dataset", params={"id": "layer:../etc"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/mapux/dataset", params={"id": "nope"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/mapux/dataset", params={"id": "layer:mahalle", "bbox": "1,2,0,0"}).status_code, 422)

    def test_small_dataset_payload(self):
        res = client.get("/api/v1/ext/mapux/dataset", params={"id": "layer:ilce"})
        if res.status_code == 503:
            self.skipTest("local spatial data not available")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["type"], "FeatureCollection")
        self.assertEqual(body["returned"], len(body["features"]))
        self.assertTrue(body["fields"])
        self.assertTrue(all(field["type"] in {"number", "text", "boolean"} for field in body["fields"]))
        self.assertEqual(body["provenance"]["status"], "exploratory")


if __name__ == "__main__":
    unittest.main()
