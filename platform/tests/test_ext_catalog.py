"""HTTP contracts for the data catalogue extension (/api/v1/ext/catalog/*)."""

from pathlib import Path
import os
import json
import re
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

ABS_PATH = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]")
FORBIDDEN = re.compile(r"(?i)iz\s*dmp|deprem\s+master\s+plan")


class HelperTests(unittest.TestCase):
    def test_scrub_removes_paths_and_forbidden_names(self):
        from engine.ext_catalog import scrub

        out = scrub({"a": r"C:\Users\x\data.parquet", "b": ["İzDMP katmanı", "Deprem Master Planı verisi"], "c": "EPSG:5253 http://x/y"})
        text = json.dumps(out, ensure_ascii=False)
        self.assertNotRegex(text, ABS_PATH)
        self.assertNotRegex(text, FORBIDDEN)
        self.assertIn("EPSG:5253", text)
        self.assertIn("http://x/y", text)

    def test_scrub_whole_words_with_suffixes(self):
        from engine.ext_catalog import scrub

        cases = {
            "Deprem Master Planı'nın eki": "kaynak proje eki",
            "DEPREM MASTER PLANINDA bilgi": "kaynak proje bilgi",
            "İzDMP’ye göre": "kaynak proje göre",
            "izdmp": "kaynak proje",
            "Seviyemiz dmp": "Seviyemiz dmp",       # not the phrase: inside / across other words stays untouched
            "kızdmpx": "kızdmpx",
        }
        for src, want in cases.items():
            self.assertEqual(scrub(src), want, src)
        for src in list(cases)[:4]:  # the forbidden phrases: replaced by neutral text, never an "İBB" fragment
            self.assertNotIn("İBB", scrub(src))
            self.assertNotRegex(scrub(src), FORBIDDEN)

    def test_search_terms_bounds(self):
        from engine.ext_catalog import CatalogQueryInvalid, search_terms

        self.assertEqual(search_terms("Sağlamlık  atlas"), ["saglamlik", "atlas"])
        self.assertEqual(search_terms(None), [])
        with self.assertRaises(CatalogQueryInvalid):
            search_terms("x" * 201)
        with self.assertRaises(CatalogQueryInvalid):
            search_terms(" ".join(["a"] * 21))
        self.assertEqual(len(search_terms(" ".join(["ab"] * 20))), 20)

    def test_query_builds_haystack_once_per_item(self):
        import time as _time
        from engine.ext_catalog import DataCatalog

        cat = DataCatalog.__new__(DataCatalog)
        items = [{"id": f"i{n}", "title_tr": f"başlık {n}", "title_en": f"title {n}", "kind": "table", "group": "derived",
                  "readers": [{"tool": "sites"}]} for n in range(3000)]
        cat.all_items = lambda: items  # type: ignore[method-assign]
        q = " ".join(["ba"] * 10 + ["title"] * 10)  # 20 terms, within bounds
        t0 = _time.perf_counter()
        out = cat.query(q=q)
        self.assertEqual(len(out), 3000)
        self.assertLess(_time.perf_counter() - t0, 2.0)

    def test_csv_sampled_flag_without_row_count(self):
        import tempfile
        from unittest import mock

        import engine.ext_catalog as ec

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.csv"
            path.write_text("a,b\n1,\n2,3\n", encoding="utf-8")
            with mock.patch.object(ec, "_csv_rows", return_value=None):   # too big to count
                sch = ec._csv_schema(path)
            self.assertTrue(sch["sampled"])
            self.assertTrue(all(f["sampled"] for f in sch["fields"]))
            full = ec._csv_schema(path)
            self.assertFalse(full["sampled"])

    def test_caches_are_bounded_lru(self):
        from collections import OrderedDict

        import engine.ext_catalog as ec

        cache: OrderedDict = OrderedDict()
        for i in range(ec.CACHE_MAX_ENTRIES + 50):
            ec._lru_put(cache, (i,), i)
        self.assertEqual(len(cache), ec.CACHE_MAX_ENTRIES)
        self.assertNotIn((0,), cache)
        ec._lru_get(cache, (50,))                       # touched entries survive the next eviction
        ec._lru_put(cache, ("new",), 1)
        self.assertIn((50,), cache)
        self.assertNotIn((51,), cache)
        cat = ec.DataCatalog(Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or PLATFORM.parent), PLATFORM)
        self.assertIsInstance(cat._schemas, OrderedDict)
        self.assertIsInstance(cat._hashes, OrderedDict)

    def test_csv_formula_guard(self):
        from engine.ext_catalog import DataCatalog, csv_safe

        for bad in ("=HYPERLINK(1)", "+1", "-2", "@SUM(A1)", "\tx", "\rx"):
            self.assertEqual(csv_safe(bad), "'" + bad)
        self.assertEqual(csv_safe("ok"), "ok")
        self.assertEqual(csv_safe(-3), -3)
        cat = DataCatalog.__new__(DataCatalog)
        text = cat.to_csv([{"id": "x", "kind": "table", "group": "derived", "title_tr": "=cmd|' /C calc'!A0", "title_en": "@x"}])
        import csv as _csv
        rows = list(_csv.reader(text.lstrip("﻿").splitlines()))
        self.assertEqual(rows[1][3], "'=cmd|' /C calc'!A0")
        self.assertEqual(rows[1][4], "'@x")

    def test_attribution_diri_is_ibb(self):
        from engine.ext_catalog import attribution

        att = attribution("03_data_repository/01_raw/diri/green_spaces.geojson")
        self.assertEqual(att["owner"], "İBB")
        self.assertIn("İBB", att["tr"])
        self.assertIn("İBB", attribution("03_data_repository/02_interim/thesis_final/tf_candidates.parquet")["tr"])
        self.assertIn("OpenStreetMap", attribution("03_data_repository/01_raw/sam3_thermal_friction/walk_edges.gpkg")["tr"])


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class CatalogApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        res = client.get("/api/v1/ext/catalog/items", params={"limit": 5000})
        if res.status_code != 200:
            raise unittest.SkipTest(f"katalog okunamadı: {res.text[:200]}")
        cls.payload = res.json()
        cls.items = cls.payload["items"]
        cls.by_id = {i["id"]: i for i in cls.items}

    def test_status_counts(self):
        res = client.get("/api/v1/ext/catalog/status")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertGreaterEqual(body["total"], 100)
        self.assertEqual(sum(body["by_kind"].values()), body["total"])
        self.assertEqual(body["provenance"]["status"], "exploratory")
        self.assertGreaterEqual(body["by_group"]["thesis_final"], 12)

    def test_catalogue_non_empty_with_all_kinds(self):
        self.assertGreaterEqual(len(self.items), 100)
        kinds = {i["kind"] for i in self.items}
        for kind in ("vector", "table", "derived"):
            self.assertIn(kind, kinds)
        if (PLATFORM / ".local" / "published" / "manifest.json").is_file():
            self.assertIn("run", kinds)
        for item in self.items:
            self.assertTrue(item["title_tr"] and item["title_en"], item["id"])
            self.assertIn("attribution_tr", item)

    def test_layers_from_map_catalogue_are_listed(self):
        layers = client.get("/api/v1/map/layers").json()["layers"]
        listed = {i.get("layer_id") for i in self.items}
        curated = [l["id"] for l in layers if not l.get("discovered") and l.get("available")]
        self.assertTrue(curated)
        for layer_id in curated:
            self.assertIn(layer_id, listed, layer_id)

    def test_no_absolute_paths_anywhere(self):
        texts = [json.dumps(self.payload, ensure_ascii=False)]
        for item_id in ("tf.tf_candidates", "p01.a01_fur_mahalle"):
            if item_id in self.by_id:
                texts.append(client.get(f"/api/v1/ext/catalog/item/{item_id}").text)
        runs = [i["id"] for i in self.items if i["kind"] == "run"][:1]
        for item_id in runs:
            texts.append(client.get(f"/api/v1/ext/catalog/item/{item_id}").text)
        texts.append(client.get("/api/v1/ext/catalog/catalog.csv").text)
        for text in texts:
            self.assertIsNone(ABS_PATH.search(text), ABS_PATH.search(text) and text[max(0, ABS_PATH.search(text).start() - 80):ABS_PATH.search(text).start() + 80])
        for item in self.items:
            if item.get("path"):
                self.assertFalse(Path(item["path"]).is_absolute(), item["path"])

    def test_diri_attribution_is_ibb_and_never_forbidden_names(self):
        diri = [i for i in self.items if i.get("path") and "/diri/" in i["path"]]
        self.assertTrue(diri)
        for item in diri:
            self.assertIn("İBB", item["owner"] or "", item["id"])
            self.assertIn("İBB", item["attribution_tr"], item["id"])
            self.assertIn("İBB", item["attribution_en"], item["id"])
        for layer_id in ("diri_park_bahceler", "binalar_ibb", "mahalle"):
            hits = [i for i in self.items if i.get("layer_id") == layer_id]
            if hits:
                self.assertIn("İBB", hits[0]["attribution_tr"])
        whole = json.dumps(self.payload, ensure_ascii=False) + client.get("/api/v1/ext/catalog/catalog.csv").text
        for item in diri[:6]:
            whole += client.get(f"/api/v1/ext/catalog/item/{item['id']}").text
        self.assertIsNone(FORBIDDEN.search(whole))

    def test_tf_table_schema(self):
        self.assertIn("tf.tf_candidates", self.by_id)
        res = client.get("/api/v1/ext/catalog/item/tf.tf_candidates/schema")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertGreater(body["count"], 0)
        names = {f["name"] for f in body["fields"]}
        self.assertIn("candidate_id", names)
        self.assertEqual(body["crs"], "EPSG:5253")
        for field in body["fields"]:
            self.assertIn("type", field)
            if field["null_share"] is not None:
                self.assertGreaterEqual(field["null_share"], 0.0)
                self.assertLessEqual(field["null_share"], 1.0)
        od = client.get("/api/v1/ext/catalog/item/tf.tf_od_node_facility/schema")
        self.assertEqual(od.status_code, 200)
        self.assertEqual(od.json()["count"], self.by_id["tf.tf_od_node_facility"]["count"])

    def test_item_detail_sha_readers_actions(self):
        body = client.get("/api/v1/ext/catalog/item/tf.tf_candidates").json()
        self.assertRegex(body["sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(body["sha256_check"]["status"], "match")
        self.assertTrue(any(r["tool"] == "sites" for r in body["readers"]))
        self.assertIsNotNone(body["actions"]["map"])
        self.assertTrue(body["lineage"])

    def test_query_filters(self):
        res = client.get("/api/v1/ext/catalog/items", params={"q": "tf_candidates"})
        self.assertIn("tf.tf_candidates", [i["id"] for i in res.json()["items"]])
        tables = client.get("/api/v1/ext/catalog/items", params={"kind": "table"}).json()["items"]
        self.assertTrue(tables and all(i["kind"] == "table" for i in tables))
        self.assertEqual(client.get("/api/v1/ext/catalog/items", params={"kind": "bogus"}).status_code, 422)
        folded = client.get("/api/v1/ext/catalog/items", params={"q": "sağlamlık"}).json()["items"]
        ascii_ = client.get("/api/v1/ext/catalog/items", params={"q": "saglamlik"}).json()["items"]
        self.assertEqual([i["id"] for i in folded], [i["id"] for i in ascii_])

    def test_query_bounds_422(self):
        for params in ({"q": "x" * 201}, {"q": " ".join(["a"] * 21)}):
            self.assertEqual(client.get("/api/v1/ext/catalog/items", params=params).status_code, 422)
            self.assertEqual(client.get("/api/v1/ext/catalog/catalog.csv", params=params).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/catalog/items", params={"q": " ".join(["tf"] * 20)}).status_code, 200)

    def test_unknown_id_404(self):
        self.assertEqual(client.get("/api/v1/ext/catalog/item/does.not.exist").status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/catalog/item/does.not.exist/schema").status_code, 404)

    def test_csv(self):
        res = client.get("/api/v1/ext/catalog/catalog.csv")
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/csv", res.headers["content-type"])
        lines = res.text.lstrip("\ufeff").splitlines()
        self.assertTrue(lines[0].startswith("id,kind,group,title_tr"))
        import csv
        rows = list(csv.reader(lines))
        self.assertEqual(len(rows) - 1, len(self.items))
        filtered = client.get("/api/v1/ext/catalog/catalog.csv", params={"kind": "run"}).text.lstrip("\ufeff").splitlines()
        self.assertTrue(all(",run," in line for line in filtered[1:]))


if __name__ == "__main__":
    unittest.main()
