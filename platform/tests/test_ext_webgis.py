"""webgis extension: OGC API – Features shape, paging, CSV/GPKG export, PWA manifest, static hygiene.

Fast: uses only small collections (mahalle, candidates-create); H3 is never built here.
"""

from pathlib import Path
import os
import re
import sqlite3
import sys
import tempfile
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))
os.environ.setdefault("PARETIZ_OGC_WARM", "0")  # no background H3 build during unit tests

from engine.ext_ogc import CONFORMANCE, CRS84, parse_bbox  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    CLIENT = True
except (ImportError, RuntimeError):  # pragma: no cover - optional server deps
    CLIENT = False

BASE = "/api/v1/ext/ogc"
IZMIR_BBOX = "27.10,38.40,27.20,38.47"


class ParseBboxTests(unittest.TestCase):
    def test_valid_and_3d(self):
        self.assertEqual(parse_bbox("27,38,28,39"), (27.0, 38.0, 28.0, 39.0))
        self.assertEqual(parse_bbox("27,38,0,28,39,10"), (27.0, 38.0, 28.0, 39.0))
        self.assertIsNone(parse_bbox(None))

    def test_invalid(self):
        for bad in ("1,2", "a,b,c,d", "27,39,28,38", "200,0,201,1"):
            with self.assertRaises(ValueError):
                parse_bbox(bad)


class FinalPreparedPruneTests(unittest.TestCase):
    def test_stale_final_frequency_entries_are_dropped(self):
        import types

        from engine.ext_ogc import FINAL_PREFIX, OgcCatalog

        store = types.SimpleNamespace(summaries=lambda: [
            {"run_id": "keep", "readiness": {"research_result_ready": True}},
        ])
        catalog = OgcCatalog(types.SimpleNamespace(final_runs=store))
        for key in (f"{FINAL_PREFIX}keep", f"{FINAL_PREFIX}gone", "mahalle"):
            catalog._prepared[key] = object()
        ids = [d.id for d in catalog._final_defs()]
        self.assertEqual(ids, [f"{FINAL_PREFIX}keep"])
        self.assertEqual(set(catalog._prepared), {f"{FINAL_PREFIX}keep", "mahalle"})


@unittest.skipUnless(CLIENT, "FastAPI TestClient unavailable")
class OgcApiTests(unittest.TestCase):
    def test_landing_and_conformance(self):
        landing = client.get(f"{BASE}/").json()
        rels = {link["rel"] for link in landing["links"]}
        self.assertTrue({"self", "conformance", "data", "service-desc"} <= rels)
        self.assertEqual(landing["provenance"]["status"], "exploratory")
        self.assertEqual(client.get(BASE).status_code, 200)
        conf = client.get(f"{BASE}/conformance").json()
        self.assertEqual(conf["conformsTo"], CONFORMANCE)

    def test_collections_list_and_metadata(self):
        data = client.get(f"{BASE}/collections").json()
        ids = {c["id"] for c in data["collections"]}
        self.assertTrue({"mahalle", "h3", "candidates-create", "candidates-upgrade", "parks"} <= ids)
        mahalle = next(c for c in data["collections"] if c["id"] == "mahalle")
        self.assertEqual(mahalle["crs"], [CRS84])
        self.assertEqual(mahalle["itemType"], "feature")
        self.assertEqual(len(mahalle["extent"]["spatial"]["bbox"][0]), 4)
        self.assertIn("items", {link["rel"] for link in mahalle["links"]})
        one = client.get(f"{BASE}/collections/mahalle").json()
        self.assertEqual(one["id"], "mahalle")
        self.assertEqual(one["provenance"]["status"], "exploratory")
        self.assertEqual(client.get(f"{BASE}/collections/nope").status_code, 404)
        english = client.get(f"{BASE}/collections/mahalle", headers={"Accept-Language": "en-GB"}).json()
        self.assertEqual(english["title"], "Neighbourhood decision intelligence")

    def test_final_run_collections_reuse_run_provenance(self):
        data = client.get(f"{BASE}/collections").json()
        finals = [c for c in data["collections"] if c["id"].startswith("final-frequency-")]
        for item in finals[:1]:
            meta = client.get(f"{BASE}/collections/{item['id']}").json()
            self.assertEqual(meta["provenance"]["status"], "final_run")
            self.assertEqual(meta["provenance"]["run_id"], item["run_id"])

    def test_items_paging_bbox_and_links(self):
        response = client.get(f"{BASE}/collections/mahalle/items", params={"limit": 5, "offset": 0, "bbox": IZMIR_BBOX})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("application/geo+json"))
        page = response.json()
        self.assertEqual(page["type"], "FeatureCollection")
        self.assertEqual(page["numberReturned"], len(page["features"]))
        self.assertLessEqual(page["numberReturned"], 5)
        self.assertGreater(page["numberMatched"], 5)
        rels = {link["rel"]: link for link in page["links"]}
        self.assertIn("next", rels)
        self.assertIn("offset=5", rels["next"]["href"])
        self.assertIn("bbox=", rels["next"]["href"])
        lon_min, lat_min, lon_max, lat_max = map(float, IZMIR_BBOX.split(","))
        for feature in page["features"]:
            self.assertIn("id", feature)
            coords = re.findall(r"-?\d+\.\d+", str(feature["geometry"]["coordinates"]))
            xs, ys = [float(v) for v in coords[0::2]], [float(v) for v in coords[1::2]]
            self.assertTrue(26 < min(xs) < 28 and 38 < min(ys) < 39, "CRS84 lon/lat order")
            self.assertTrue(max(xs) >= lon_min and min(xs) <= lon_max and max(ys) >= lat_min and min(ys) <= lat_max)
        second = client.get(rels["next"]["href"].replace("http://testserver", "")).json()
        self.assertNotEqual(page["features"][0]["id"], second["features"][0]["id"])
        self.assertIn("prev", {link["rel"] for link in second["links"]})

    def test_missing_values_are_null_not_fabricated(self):
        page = client.get(f"{BASE}/collections/mahalle/items", params={"limit": 10000}).json()
        self.assertEqual(page["numberMatched"], page["numberReturned"])
        values = [f["properties"].get("gaussian_2sfca_m2_per_person") for f in page["features"]]
        self.assertTrue(all(v is None or isinstance(v, (int, float)) for v in values))
        self.assertNotIn("NaN", client.get(f"{BASE}/collections/mahalle/items", params={"limit": 50}).text)

    def test_single_item_and_errors(self):
        page = client.get(f"{BASE}/collections/candidates-create/items", params={"limit": 1}).json()
        fid = page["features"][0]["id"]
        item = client.get(f"{BASE}/collections/candidates-create/items/{fid}")
        self.assertEqual(item.status_code, 200)
        self.assertEqual(item.json()["id"], fid)
        self.assertEqual(client.get(f"{BASE}/collections/candidates-create/items/__none__").status_code, 404)
        self.assertEqual(client.get(f"{BASE}/collections/mahalle/items", params={"bbox": "1,2"}).status_code, 400)
        self.assertEqual(client.get(f"{BASE}/collections/mahalle/items", params={"f": "xml"}).status_code, 400)
        clamped = client.get(f"{BASE}/collections/candidates-create/items", params={"limit": 99999}).json()
        self.assertLessEqual(clamped["numberReturned"], 10000)

    def test_csv_and_geojson_exports(self):
        csv_response = client.get(f"{BASE}/collections/mahalle/items", params={"f": "csv", "limit": 3})
        self.assertTrue(csv_response.headers["content-type"].startswith("text/csv"))
        lines = csv_response.text.lstrip("﻿").splitlines()
        self.assertTrue(lines[0].startswith("fid,unit_id"))
        self.assertTrue(lines[0].endswith("lon,lat,wkt"))
        self.assertEqual(len(lines), 4)
        geo = client.get(f"{BASE}/export/candidates-create.geojson", params={"bbox": IZMIR_BBOX})
        self.assertEqual(geo.status_code, 200)
        self.assertIn("attachment", geo.headers["content-disposition"])
        self.assertEqual(geo.json()["provenance"]["status"], "exploratory")

    def test_exports_map_vanished_run_to_404(self):
        from unittest import mock
        from engine.final_runs import FinalRunNotFound

        catalog = client.app.state.paretiz_ogc_catalog
        with mock.patch.object(catalog, "query", side_effect=FinalRunNotFound("run vanished")):
            for ext_ in ("geojson", "csv"):
                res = client.get(f"{BASE}/export/mahalle.{ext_}")
                self.assertEqual(res.status_code, 404, (ext_, res.text))
        self.assertEqual(client.get(f"{BASE}/export/no-such-collection.csv").status_code, 404)

    def test_geopackage_has_analytic_and_web_layers(self):
        response = client.get(f"{BASE}/export/mahalle.gpkg")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content[:15], b"SQLite format 3")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.gpkg"
            path.write_bytes(response.content)
            con = sqlite3.connect(path)
            try:
                rows = dict(con.execute("SELECT table_name, srs_id FROM gpkg_geometry_columns").fetchall())
                geom_cols = con.execute("SELECT table_name, COUNT(*) FROM gpkg_geometry_columns GROUP BY table_name").fetchall()
                count = con.execute("SELECT COUNT(*) FROM mahalle_epsg5253").fetchone()[0]
            finally:
                con.close()
        self.assertEqual(rows, {"mahalle_epsg5253": 5253, "mahalle_epsg4326": 4326})
        self.assertTrue(all(n == 1 for _, n in geom_cols), "single geometry column per layer")
        self.assertGreater(count, 300)

    def test_manifest_icon_and_search_index(self):
        manifest = client.get("/api/v1/ext/webgis/manifest.webmanifest")
        self.assertTrue(manifest.headers["content-type"].startswith("application/manifest+json"))
        self.assertEqual(manifest.json()["start_url"], "/")
        self.assertTrue(client.get("/api/v1/ext/webgis/icon.svg").text.startswith("<svg"))
        index = client.get("/api/v1/ext/webgis/search-index").json()
        self.assertGreater(len(index["mahalle"]), 300)
        self.assertTrue(any(row["kind"] == "create" for row in index["candidates"]))

    def test_access_guard_still_applies(self):
        """The OGC endpoint is not an open path: a non-loopback client is refused like every data route."""
        from api import access

        self.assertNotIn(f"{BASE}/collections", access.OPEN_PATHS)
        denied = access.check(f"{BASE}/collections", "192.0.2.10", "")
        self.assertIsNotNone(denied)
        self.assertEqual(denied[0], 403)


class StaticHygieneTests(unittest.TestCase):
    def test_webgis_js_has_no_external_urls_eval_or_dialogs(self):
        text = (PLATFORM / "static" / "ext" / "webgis.js").read_text(encoding="utf-8")
        for url in re.findall(r"https?://[^\s\"'`)<>]+", text):
            self.assertTrue(url.startswith("http://www.w3.org/2000/svg"), url)
        self.assertNotRegex(text, r"\beval\(|new Function\(|createElement\(\s*[\"']script")
        self.assertNotRegex(text, r"\b(alert|confirm|prompt)\(")
        keys_tr = set(re.findall(r'"(webgis\.[\w.]+)":', text.split("en: {", 1)[0]))
        keys_en = set(re.findall(r'"(webgis\.[\w.]+)":', text.split("en: {", 1)[1].split("const OGC_PATH", 1)[0]))
        self.assertEqual(keys_tr, keys_en)
        css = (PLATFORM / "static" / "ext" / "webgis.css").read_text(encoding="utf-8")
        self.assertNotRegex(css, r"url\(\s*[\"']?https?:")


ANALYTIC = ("robust_gundelik", "robust_afet", "equity_gundelik_status_quo", "equity_afet_status_quo", "standards_mahalle")


@unittest.skipUnless(CLIENT, "FastAPI TestClient unavailable")
class OgcAnalyticCollectionTests(unittest.TestCase):
    """N19: robust / equity / standards / notes published as read-only OGC collections."""

    @classmethod
    def setUpClass(cls):
        data = client.get(f"{BASE}/collections").json()
        cls.ids = {c["id"]: c for c in data["collections"]}
        missing = [cid for cid in ANALYTIC if cid not in cls.ids]
        if missing:
            raise unittest.SkipTest(f"analitik koleksiyonlar yok (veri eksik?): {missing}")

    def test_listed_with_claim_boundary_crs_and_provenance_link(self):
        for cid in ANALYTIC:
            doc = self.ids[cid]
            self.assertEqual(doc["crs"], [CRS84])
            self.assertIn("tez sonucu değil", doc["description"])
            self.assertIn("EPSG:5253", doc["crs_note"])
            self.assertIn("describedby", {link["rel"] for link in doc["links"]})
            self.assertEqual(len(doc["extent"]["spatial"]["bbox"][0]), 4)
        meta = client.get(f"{BASE}/collections/equity_gundelik_status_quo").json()
        self.assertEqual(meta["provenance"]["status"], "exploratory")
        self.assertTrue(meta["run_id"])
        en = client.get(f"{BASE}/collections/robust_afet", params={"lang": "en"}).json()
        self.assertTrue(en["title"].startswith("Robustness atlas"))
        self.assertIn("not a thesis result", en["description"])

    def test_robust_items_paging_and_fields(self):
        first = client.get(f"{BASE}/collections/robust_gundelik/items", params={"limit": 5, "offset": 0}).json()
        self.assertEqual(first["numberReturned"], 5)
        self.assertGreater(first["numberMatched"], 1000)
        props = first["features"][0]["properties"]
        for key in ("class", "base_share", "mean_share", "share_base"):
            self.assertIn(key, props)
        self.assertIn(props["class"], ("kararli", "kosullu", "nadir"))
        second = client.get(f"{BASE}/collections/robust_gundelik/items", params={"limit": 5, "offset": 5}).json()
        self.assertNotEqual(first["features"][0]["id"], second["features"][0]["id"])
        self.assertEqual(first["features"][0]["geometry"]["type"], "Point")

    def test_equity_bbox_filter_and_nulls(self):
        whole = client.get(f"{BASE}/collections/equity_gundelik_status_quo/items", params={"limit": 1000}).json()
        self.assertEqual(whole["numberMatched"], 391)
        no_nodes = [f for f in whole["features"] if f["properties"]["pop"] is None]
        self.assertTrue(no_nodes, "mahalle without demand nodes must exist and stay null")
        self.assertTrue(all(f["properties"]["served_share"] is None for f in no_nodes))
        part = client.get(f"{BASE}/collections/equity_gundelik_status_quo/items", params={"bbox": IZMIR_BBOX, "limit": 1000}).json()
        self.assertGreater(part["numberMatched"], 0)
        self.assertLess(part["numberMatched"], 391)

    def test_standards_csv(self):
        res = client.get(f"{BASE}/collections/standards_mahalle/items", params={"f": "csv", "limit": 3})
        self.assertEqual(res.status_code, 200)
        header = res.text.lstrip("\ufeff").splitlines()[0]
        self.assertTrue(header.startswith("fid,unit_id"))
        for col in ("m2_per_person", "meets_mpyy_10", "walk_5m_share", "euclid_300m_share"):
            self.assertIn(col, header)
        self.assertEqual(len(res.text.strip().splitlines()), 4)

    def test_geopackage_opens_with_expected_columns(self):
        import geopandas as gpd
        import pyogrio

        res = client.get(f"{BASE}/export/equity_gundelik_status_quo.gpkg")
        self.assertEqual(res.status_code, 200)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "e.gpkg"
            path.write_bytes(res.content)
            layers = {row[0] for row in pyogrio.list_layers(path)}
            self.assertEqual(layers, {"equity_gundelik_status_quo_epsg5253", "equity_gundelik_status_quo_epsg4326"})
            frame = gpd.read_file(path, layer="equity_gundelik_status_quo_epsg5253", engine="pyogrio")
        self.assertEqual(frame.crs.to_epsg(), 5253)
        self.assertEqual(len(frame), 391)
        for col in ("fid_ogc", "unit_id", "served_share", "mean_time_s", "rule_300s_share"):
            self.assertIn(col, frame.columns)

    def test_notes_public_fields_only_and_rebuild_on_change(self):
        from engine.ext_notes import NotesStore

        state = client.app.state
        if getattr(state, "ext_notes_spatial", None) is None:
            self.skipTest("notes extension not registered")
        previous = getattr(state, "ext_notes_path", None)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.json"
            state.ext_notes_path = path
            try:
                store = NotesStore(path)
                store.create_note(geometry={"type": "Point", "coordinates": [27.14, 38.42]}, text="Gölge az", author="Gizli Kişi")
                page = client.get(f"{BASE}/collections/notes/items").json()
                self.assertEqual(page["numberMatched"], 1)
                props = page["features"][0]["properties"]
                self.assertEqual(set(props), {"id", "category", "text", "status", "votes", "created_at"})
                self.assertNotIn("Gizli", str(page))
                store.create_note(geometry={"type": "Point", "coordinates": [27.15, 38.43]}, text="İkinci not")
                self.assertEqual(client.get(f"{BASE}/collections/notes/items").json()["numberMatched"], 2)
            finally:
                state.ext_notes_path = previous

    def test_conformance_unchanged_and_unknown_404(self):
        self.assertEqual(client.get(f"{BASE}/conformance").json()["conformsTo"], CONFORMANCE)
        self.assertEqual(client.get(f"{BASE}/collections/robust_nowhere").status_code, 404)
        self.assertEqual(client.get(f"{BASE}/collections/robust_nowhere/items").status_code, 404)
        self.assertEqual(client.get(f"{BASE}/export/robust_nowhere.gpkg").status_code, 404)


if __name__ == "__main__":
    unittest.main()


class CsvFormulaGuardTests(unittest.TestCase):
    """OGC CSV exports carry participatory note text: formula-like cells are neutralised, missing → empty."""

    def test_formula_cells_get_quote_prefix(self):
        from engine.ext_ogc import _csv_cell

        self.assertEqual(_csv_cell('=HYPERLINK("http://e","x")'), '\'=HYPERLINK("http://e","x")')
        for lead in "+-@":
            self.assertTrue(_csv_cell(lead + "1").startswith("'"))
        self.assertEqual(_csv_cell(None), "")
        self.assertEqual(_csv_cell(12.5), 12.5)
        self.assertEqual(_csv_cell("Buca"), "Buca")
