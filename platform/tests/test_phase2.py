"""Phase 2: MVT tiles, Pareto explorer data, portfolio scorecard PDF, methodology references,
schema 1.0/1.1 support, fingerprint refresh and the innerHTML audit.

Explorer/scorecard tests use only real paretiz_core runs from 06_analysis_outputs/final_runs
(published into a temporary store); they skip when no run exists on the machine.
"""

from pathlib import Path
import json
import math
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

PLATFORM = Path(__file__).resolve().parents[1]
THESIS_ROOT = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or PLATFORM.parent)
STATIC = PLATFORM / "static"
sys.path.insert(0, str(PLATFORM))
sys.path.insert(0, str(PLATFORM / "tests"))

from engine import mvt
from engine.final_runs import FinalRunStore, normalize_contract, validate_contract
from engine.methodology import STEP_KEYS, parse_bib, references
from etl import publish

try:
    from fastapi.testclient import TestClient
    from api.main import create_app
    HAVE_CLIENT = True
except (ImportError, RuntimeError):
    HAVE_CLIENT = False


def tile_of(lon, lat, z):
    n = 1 << z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def real_run_dirs():
    roots = [publish.DEFAULT_STAGING, publish.DEFAULT_STAGING / "_superseded"]
    dirs = []
    for root in roots:
        if root.is_dir():
            dirs += sorted(p for p in root.glob("*") if (p / "result_contract.json").is_file())
    return dirs


class MvtEncoderTests(unittest.TestCase):
    def test_encoder_writes_a_decodable_layer_header(self):
        from shapely.geometry import box

        west, south, east, north = mvt.tile_bounds(15, 18853, 12586)
        body = mvt.encode_tile([mvt.encode_layer("t", [(box(west, south, (west + east) / 2, (south + north) / 2), {"h": 12.5, "id": 3}, 1)], 15, 18853, 12586)])
        self.assertEqual(body[0], 0x1A)  # field 3 (layers), wire type 2
        self.assertIn(b"t", body[:8])
        self.assertEqual(mvt.encode_tile([mvt.encode_layer("t", [], 1, 0, 0)]), b"")

    @unittest.skipUnless(HAVE_CLIENT, "FastAPI / TestClient unavailable")
    def test_tile_endpoint_serves_buildings_and_roads(self):
        client = TestClient(create_app())
        catalog = client.get("/api/v1/map/tiles").json()["layers"]
        self.assertEqual({l["id"] for l in catalog}, {"binalar_ibb", "yollar_ibb"})
        x, y = tile_of(27.1365, 38.4237, 15)
        response = client.get(f"/api/v1/map/tiles/binalar_ibb/15/{x}/{y}.pbf")
        if response.status_code == 503:
            self.skipTest("building source unavailable on this machine")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/vnd.mapbox-vector-tile")
        self.assertIn("max-age", response.headers["cache-control"])
        self.assertGreater(len(response.content), 1000)
        # below minzoom: empty 204, so MapLibre stops descending
        x14, y14 = tile_of(27.1365, 38.4237, 12)
        self.assertEqual(client.get(f"/api/v1/map/tiles/binalar_ibb/12/{x14}/{y14}.pbf").status_code, 204)
        self.assertEqual(client.get("/api/v1/map/tiles/binalar_ibb/15/999999/1.pbf").status_code, 422)
        self.assertEqual(client.get("/api/v1/map/tiles/mahalle/15/1/1.pbf").status_code, 422)
        xr, yr = tile_of(27.1365, 38.4237, 11)
        self.assertEqual(client.get(f"/api/v1/map/tiles/yollar_ibb/11/{xr}/{yr}.pbf").status_code, 200)


class SchemaVersionTests(unittest.TestCase):
    def test_schema_1_1_marks_c_as_mean_cost_per_served_person(self):
        from test_final_runs import native_fixture

        raw = native_fixture()
        raw["schema"] = "paretiz.final_run_result/1.1"
        raw["objectives"][1] = {"id": "C", "name": "mean network access cost per served person", "unit": "seconds", "sense": "min"}
        view = normalize_contract(raw)
        self.assertEqual(validate_contract(view), [])
        self.assertEqual(next(o for o in view["objectives"] if o["key"] == "C")["name"], "mean_network_cost_per_served_person")
        self.assertEqual(view["native_schema"], "paretiz.final_run_result/1.1")
        raw["schema"] = "paretiz.final_run_result/2.0"
        self.assertTrue(validate_contract(normalize_contract(raw)), "unknown native versions are not silently accepted")


@unittest.skipUnless(HAVE_CLIENT and real_run_dirs(), "no paretiz_core run or FastAPI on this machine")
class ExplorerAndScorecardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.published = Path(cls.tmp.name) / "published"
        run_dir = real_run_dirs()[0]
        publish.publish_run(run_dir, cls.published)
        cls.run_id = json.loads((run_dir / "result_contract.json").read_text(encoding="utf-8"))["run_id"]
        cls.env = mock.patch.dict(os.environ, {"PARETIZ_PUBLISHED_DIR": str(cls.published)})
        cls.env.start()
        cls.client = TestClient(create_app())

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.tmp.cleanup()

    def test_front_payload_is_complete_and_unranked(self):
        front = self.client.get(f"/api/v1/final-runs/{self.run_id}/front").json()
        self.assertEqual([o["key"] for o in front["objectives"]], ["U", "C", "R", "Q"])
        self.assertIn(front["cost_definition"], {"total", "mean_per_served"})
        self.assertTrue(front["solutions"])
        self.assertTrue(all(len(s["v"]) == 4 for s in front["solutions"]))
        self.assertGreaterEqual(len(front["seeds"]), 10)
        self.assertTrue(all(s["hv_curve"] for s in front["seeds"]))
        self.assertNotIn("best", json.dumps(front).lower())
        self.assertIn("otomatik", front["interpretation"])
        etag = self.client.get(f"/api/v1/final-runs/{self.run_id}/front").headers["etag"]
        self.assertEqual(self.client.get(f"/api/v1/final-runs/{self.run_id}/front", headers={"If-None-Match": etag}).status_code, 304)

    def test_portfolio_reads_verified_allocation_and_real_candidates(self):
        front = self.client.get(f"/api/v1/final-runs/{self.run_id}/front").json()
        with_sites = next((s for s in front["solutions"] if s["ids"]), front["solutions"][0])
        p = self.client.get(f"/api/v1/final-runs/{self.run_id}/portfolios/{with_sites['id']}").json()
        self.assertEqual([o["key"] for o in p["objectives"]], ["U", "C", "R", "Q"])
        for o in p["objectives"]:
            if o["value"] is not None:
                self.assertLessEqual(o["front_min"], o["value"])
                self.assertGreaterEqual(o["front_max"], o["value"])
        self.assertIn(p["allocation"]["status"], {"dogrulandi", "veri_yok", "hash_uyusmuyor"})
        if p["allocation"]["status"] == "dogrulandi":
            self.assertGreater(p["allocation"]["served_demand"], 0)
        for row in p["interventions"]:
            self.assertEqual(row["candidate_id"] in with_sites["ids"], True)
            if row["data_status"] == "ok":
                self.assertIn(row["audit_class"], {"model_eligible", "conditional_review"}, "only eligible/conditional candidates may be in a portfolio")
        self.assertIn("all_match", p["input_check"])
        self.assertEqual(self.client.get(f"/api/v1/final-runs/{self.run_id}/portfolios/NOPE").status_code, 404)

    def test_frequency_map_has_geometry_for_run_candidates(self):
        m = self.client.get(f"/api/v1/final-runs/{self.run_id}/frequency-map").json()
        self.assertTrue(m["sites"]["features"])
        freqs = [f["properties"].get("frequency") for f in m["sites"]["features"]]
        self.assertTrue(all(f is None or 0 <= f <= 1 for f in freqs))

    def test_scorecard_is_a_two_page_turkish_pdf_with_claim_boundary(self):
        front = self.client.get(f"/api/v1/final-runs/{self.run_id}/front").json()
        sid = front["solutions"][0]["id"]
        response = self.client.get(f"/api/v1/final-runs/{self.run_id}/portfolios/{sid}/scorecard.pdf")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/pdf")
        body = response.content
        self.assertTrue(body.startswith(b"%PDF"))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page[^s]", body)), 2)
        self.assertRegex(body, rb"/BaseFont\s*/[A-Z]{6}\+(DejaVuSans|Arial)")  # embedded Turkish-capable font

    def test_scorecard_text_content(self):
        from engine.scorecard import CLAIM_BOUNDARY, fmt

        self.assertTrue(any("TL değildir" in line for line in CLAIM_BOUNDARY))
        self.assertTrue(any("en iyi" in line for line in CLAIM_BOUNDARY))
        self.assertEqual(fmt(None), "Veri yok")
        self.assertEqual(fmt(1234.5), "1.234,5")
        self.assertTrue(fmt(4.29e-05).startswith("4,29"))

    def test_superseded_runs_are_flagged(self):
        store = FinalRunStore(self.published, THESIS_ROOT / "06_analysis_outputs" / "final_runs")
        row = store.summaries()[0]
        expected = (THESIS_ROOT / "06_analysis_outputs" / "final_runs" / "_superseded" / self.run_id).is_dir()
        self.assertEqual(row["superseded"], expected)


class MethodologyTests(unittest.TestCase):
    def test_parse_bib_braces_and_doi(self):
        entries = parse_bib("@article{k1,\n author = {Deb, K. and Pratap, A.},\n title = {A fast {NSGA-II}},\n year = {2002},\n doi = {10.1109/4235.996017}\n}\n")
        self.assertEqual(entries["k1"]["doi"], "10.1109/4235.996017")
        self.assertIn("NSGA-II", entries["k1"]["title"])

    def test_references_come_only_from_verified_thesis_entries(self):
        result = references(THESIS_ROOT)
        if result["status"] != "ok":
            self.skipTest("thesis bibliography not present")
        self.assertEqual(result["missing"], [])
        refs = [r for rows in result["steps"].values() for r in rows]
        self.assertEqual(len(refs), sum(len(v) for v in STEP_KEYS.values()))
        for ref in refs:
            self.assertTrue(ref["verification"].startswith("verified") or ref["verification"] == "classic_book_no_doi", ref)
            if ref["doi"]:
                self.assertRegex(ref["doi"], r"^10\.\d{4,9}/\S+$")
        keys = {r["key"] for r in refs}
        self.assertTrue({"deb2002", "rockafellaruryasev2000", "mavrotasflorios2013", "churchrevelle1974", "ishibuchi2015"} <= keys)

    def test_manual_maps_cards_to_existing_paretiz_core_functions(self):
        html = (STATIC / "yontem.html").read_text(encoding="utf-8")
        names = re.findall(r'<code class="fn">([^<]+)</code>', html)
        self.assertGreaterEqual(len(names), 12)
        core = THESIS_ROOT / "src" / "paretiz_core"
        if not core.is_dir():
            self.skipTest("paretiz_core not present")
        class_module = {"Evaluator": "evaluator", "ProblemInstance": "contract"}
        checked = 0
        for card in names:
            # "module.function" or "Class.method" references; a bare follow-on name ("p_median")
            # inherits the module of the previous dotted reference on the same card.
            module = None
            for part in re.split(r"\s*·\s*", card):
                match = re.match(r"^(?:paretiz_core\.)?([A-Za-z_]+)\.([A-Za-z_]+)", part)
                if match:
                    module, name = class_module.get(match.group(1), match.group(1)), match.group(2)
                elif module and re.match(r"^[a-z_]+$", part.strip()):
                    name = part.strip()
                else:
                    continue
                module_file = core / f"{module}.py"
                if not module_file.is_file():
                    continue
                self.assertRegex(module_file.read_text(encoding="utf-8"), rf"\b(def|class)\s+{re.escape(name)}\b", f"{card}: {module}.{name}")
                checked += 1
        self.assertGreaterEqual(checked, 15, "cards name real paretiz_core functions")


class RefreshAndInnerHtmlTests(unittest.TestCase):
    def test_no_five_second_data_polling(self):
        app = (STATIC / "app.js").read_text(encoding="utf-8")
        config = (STATIC / "config.js").read_text(encoding="utf-8")
        self.assertNotIn("setInterval(loadData", app)
        self.assertNotIn("pollingMs", config)
        self.assertIn("healthPollMs", config)
        self.assertIn("source_fingerprint", app)

    def test_data_derived_innerhtml_is_escaped(self):
        app = (STATIC / "app.js").read_text(encoding="utf-8")
        for raw in ("${message}</td>", "<code>${layer.id}</code>", "hatası: ${err.message}", "başarısız: ${err.message}",
                    '"route-warn-badge">${w}<', "<b>${item.solution_id}</b>", "<b>${f.name || f.field}</b>"):
            self.assertNotIn(raw, app, raw)
        self.assertNotIn("Öncelikli Tercih", app, "no implicit 'best' label on post-hoc ranks")
        for name in ("final-runs.js", "pareto-explorer.js", "yontem.js"):
            text = (STATIC / name).read_text(encoding="utf-8")
            for template in re.findall(r"innerHTML\s*=\s*`((?:[^`\\]|\\.)*)`", text, re.S):
                for expr in re.findall(r"\$\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}", template):
                    expr = expr.strip()
                    safe = re.match(r"^(esc|ui\.th\(|ui\.escapeHtml|ui\.valueHtml|ui\.missingHtml|ui\.formatNumber|fmt|seedColor|rows|objRows|intRows|candRows|kindRow|seedRow|head|alloc|inputWarn|pairs\.join|keys\.|state\.|sols\.|refs\.map|Object\.entries|ready|readinessBadge|gateList|qualityList|objectiveTable|baselineTable|frequencyList|data\.readiness|\(data\.readiness|METHOD_LABELS|SOLUTION_LABELS|o\.|run\.superseded|s\.v\.|\(contract\.seeds|contract\.|cells|Math\.|pdf|p\.|a\.|q\.)", expr)
                    self.assertTrue(safe, f"{name}: unescaped interpolation ${{{expr}}}")


if __name__ == "__main__":
    unittest.main()
