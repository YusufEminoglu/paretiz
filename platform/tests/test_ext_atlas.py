"""Mahalle Karnesi ve Atlas (/api/v1/ext/atlas/*): card JSON, one-page PDF card, ilçe atlas PDF, static front end."""

from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))
JS = PLATFORM / "static" / "ext" / "atlas.js"
CSS = PLATFORM / "static" / "ext" / "atlas.css"

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    APP = create_app()
    client = TestClient(APP)
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


def pdf_pages(body: bytes) -> int:
    try:
        import pymupdf

        return pymupdf.open(stream=body, filetype="pdf").page_count
    except ImportError:
        return len(re.findall(rb"/Type\s*/Page[^s]", body))


def pdf_text(body: bytes) -> str:
    try:
        import pymupdf
    except ImportError:
        return ""
    return "".join(page.get_text() for page in pymupdf.open(stream=body, filetype="pdf"))


class TitleCaseTests(unittest.TestCase):
    def test_turkish_title_case(self):
        from engine.ext_atlas import district_name, tr_title

        self.assertEqual(tr_title("YÜZBAŞI ŞERAFETTİN"), "Yüzbaşı Şerafettin")
        self.assertEqual(tr_title("1.KADRİYE"), "1. Kadriye")
        self.assertEqual(tr_title("İSMET PAŞA"), "İsmet Paşa")
        self.assertEqual(district_name("GUZELBAHCE"), "Güzelbahçe")

    def test_missing_is_no_data(self):
        from engine.ext_atlas import fmt, pct

        self.assertEqual(fmt(None, 1, "tr"), "Veri yok")
        self.assertEqual(pct(None, "en"), "No data")
        self.assertEqual(pct(0.5, "tr"), "%50")


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class AtlasApiTests(unittest.TestCase):
    UNIT = "GUZELBAHCE|YAKA"

    @classmethod
    def setUpClass(cls):
        if "atlas" not in APP.state.paretiz_extensions:
            raise unittest.SkipTest("atlas eklentisi yüklenmedi")
        res = client.get("/api/v1/ext/atlas/status")
        if res.status_code == 503:
            raise unittest.SkipTest(f"atlas verisi yok: {res.json().get('detail')}")
        cls.status = res.json()

    def test_status(self):
        self.assertTrue(self.status["ready"])
        self.assertEqual(sum(i["mahalle_count"] for i in self.status["ilces"]), 391)
        self.assertEqual(len(self.status["ilces"]), 11)
        self.assertEqual(self.status["provenance"]["status"], "exploratory")

    def test_card_fields_not_zero_filled(self):
        res = client.get("/api/v1/ext/atlas/card", params={"unit_id": self.UNIT})
        self.assertEqual(res.status_code, 200)
        card = res.json()
        self.assertEqual(card["identity"]["ilce"], "Güzelbahçe")
        self.assertGreaterEqual(len(card["indicators"]), 6)
        for item in card["indicators"]:
            self.assertIn("value", item)
            self.assertIn("percentile", item)
            if item["value"] is None:
                self.assertIsNone(item["percentile"], item["key"])
            if item["percentile"] is not None:
                self.assertGreater(item["percentile"], 0)
                self.assertLessEqual(item["percentile"], 1)
        for park in card["parks"]:
            self.assertLessEqual(park["distance_m"], 800)
        for cand in card["candidates"]:
            # a candidate outside a run's pool reads "Veri yok" (None), never 0
            if not cand["in_gundelik_pool"]:
                self.assertIsNone(cand["freq_gundelik"])
            if not cand["in_afet_pool"]:
                self.assertIsNone(cand["freq_afet"])
        self.assertEqual(card["equity"]["status"], "not_requested")
        self.assertEqual(card["provenance"]["status"], "exploratory")

    def test_missing_population_stays_missing(self):
        units = client.get("/api/v1/ext/atlas/index", params={"ilce": "KONAK"}).json()["mahalle"]
        missing = [u for u in units if u["pop"] is None]
        self.assertTrue(missing, "Konak has mahalle without population in the source")
        card = client.get("/api/v1/ext/atlas/card", params={"unit_id": missing[0]["unit_id"]}).json()
        self.assertIsNone(card["identity"]["pop"])
        self.assertIsNone(card["identity"]["density_per_km2"])

    def test_unknown_404(self):
        self.assertEqual(client.get("/api/v1/ext/atlas/card", params={"unit_id": "NOWHERE|X"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/atlas/card.pdf", params={"unit_id": "NOWHERE|X"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/atlas/atlas.pdf", params={"ilce": "NOWHERE"}).status_code, 404)
        self.assertEqual(client.post("/api/v1/ext/atlas/jobs", json={"ilce": "NOWHERE"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/atlas/jobs/doesnotexist").status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/atlas/card.pdf", params={"unit_id": self.UNIT, "lang": "de"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/atlas/card", params={"unit_id": self.UNIT, "run_id": "x"}).status_code, 422)

    def test_card_pdf_one_page_turkish(self):
        res = client.get("/api/v1/ext/atlas/card.pdf", params={"unit_id": "KARABAGLAR|YUZBASI SERAFETTIN"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers["content-type"], "application/pdf")
        self.assertEqual(pdf_pages(res.content), 1)
        self.assertIn(b"DejaVuSans", res.content)  # embedded Turkish-capable font
        text = pdf_text(res.content)
        if text:
            for word in ("Yüzbaşı Şerafettin", "Karabağlar", "Göstergeler", "yüzdeliği"):
                self.assertIn(word, text)

    def test_card_pdf_english(self):
        res = client.get("/api/v1/ext/atlas/card.pdf", params={"unit_id": self.UNIT, "lang": "en"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(pdf_pages(res.content), 1)
        text = pdf_text(res.content)
        if text:
            self.assertIn("Neighbourhood Card", text)

    def test_atlas_small_ilce_pages(self):
        for ilce in ("GUZELBAHCE", "NARLIDERE"):
            n = sum(1 for u in client.get("/api/v1/ext/atlas/index", params={"ilce": ilce}).json()["mahalle"])
            res = client.get("/api/v1/ext/atlas/atlas.pdf", params={"ilce": ilce})
            self.assertEqual(res.status_code, 200)
            self.assertEqual(pdf_pages(res.content), 1 + 1 + n, ilce)

    def test_atlas_job(self):
        job = client.post("/api/v1/ext/atlas/jobs", json={"ilce": "BALCOVA", "lang": "en"}).json()
        deadline = time.time() + 120
        state = job
        while time.time() < deadline:
            state = client.get(f"/api/v1/ext/atlas/jobs/{job['job_id']}").json()
            if state["status"] in ("done", "error"):
                break
            time.sleep(0.3)
        self.assertEqual(state["status"], "done", state)
        self.assertEqual(state["done"], state["total"])
        res = client.get(f"/api/v1/ext/atlas/jobs/{job['job_id']}/pdf")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(pdf_pages(res.content), 2 + state["total"])

    def test_locate(self):
        res = client.get("/api/v1/ext/atlas/locate", params={"lon": 0.0, "lat": 0.0})
        self.assertEqual(res.status_code, 404)


class AtlasStaticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = JS.read_text(encoding="utf-8")
        cls.css = CSS.read_text(encoding="utf-8")
        cls.index = (PLATFORM / "static" / "index.html").read_text(encoding="utf-8")

    def test_index_once(self):
        self.assertEqual(len(re.findall(r'href="ext/atlas\.css\?v=[^"]+"', self.index)), 1)
        self.assertEqual(len(re.findall(r'src="ext/atlas\.js\?v=[^"]+"', self.index)), 1)

    def test_no_external_urls(self):
        for text in (self.js, self.css):
            self.assertIsNone(re.search(r"https?://", text))

    def test_strings_complete(self):
        start = self.js.index("ext.strings(")
        block = self.js[start:self.js.index("\n  });", start)]
        en_at = block.index("\n    en: {")
        keys = re.compile(r'"(atlas\.[^"]+)"\s*:')
        tr, en = set(keys.findall(block[:en_at])), set(keys.findall(block[en_at:]))
        self.assertEqual(tr, en)
        used = set(re.findall(r'\bt\("(atlas\.[^"]+)"', self.js))
        self.assertEqual(sorted(used - tr), [])

    def test_node_check(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node yok")
        res = subprocess.run([node, "--check", str(JS)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_no_preference_wording(self):
        low = self.js.lower()
        for word in ("optimal", "en iyi", "önerilen", "recommended", "yapay zek", "agent"):
            self.assertNotIn(word, low)


class AtlasJobCapTests(unittest.TestCase):
    """Regression: the atlas job queue is bounded like bundle / sheets (≤ MAX_ACTIVE_JOBS queued + running)."""

    def test_engine_rejects_third_active_job(self):
        import threading

        from engine import ext_atlas as A

        release = threading.Event()

        class FakeData:
            def index(self, ilce):
                return [{"unit_id": "X|1"}]

        def slow_pdf(data, ilce, lang, run_id, solution_id, progress=None):
            release.wait(10)
            return b"%PDF-fake"

        old = A.atlas_pdf
        A.atlas_pdf = slow_pdf
        try:
            jobs = A.AtlasJobs(FakeData())
            started = [jobs.start("BUCA", "tr", None, None) for _ in range(A.MAX_ACTIVE_JOBS)]
            self.assertEqual(jobs.active(), A.MAX_ACTIVE_JOBS)
            with self.assertRaises(A.AtlasBusy):
                jobs.start("BUCA", "tr", None, None)
            self.assertEqual(len(jobs.jobs), A.MAX_ACTIVE_JOBS)  # the rejected job was never stored
            release.set()
            deadline = time.time() + 10
            while jobs.active() and time.time() < deadline:
                time.sleep(0.02)
            self.assertEqual(jobs.active(), 0)
            self.assertTrue(all(jobs.get(j["job_id"])["status"] == "done" for j in started))
            jobs.start("BUCA", "tr", None, None)  # a slot is free again
        finally:
            release.set()
            A.atlas_pdf = old

    @unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
    def test_http_429_with_retry_after_and_status_counts(self):
        from engine.ext_atlas import MAX_ACTIVE_JOBS

        jobs = getattr(APP.state, "ext_atlas_jobs", None)
        if jobs is None:
            self.skipTest("atlas eklentisi yüklenmedi")
        fake = {f"fake{i}": {"job_id": f"fake{i}", "status": "running", "pdf": None} for i in range(MAX_ACTIVE_JOBS)}
        with jobs._lock:
            jobs.jobs.update(fake)
        try:
            res = client.post("/api/v1/ext/atlas/jobs", json={"ilce": "BALCOVA", "lang": "tr"})
            self.assertEqual(res.status_code, 429, res.text)
            self.assertIn("Retry-After", res.headers)
            self.assertIn(str(MAX_ACTIVE_JOBS), res.json()["detail"])
            st = client.get("/api/v1/ext/atlas/status")
            if st.status_code == 200:
                self.assertEqual(st.json()["max_active_jobs"], MAX_ACTIVE_JOBS)
                self.assertGreaterEqual(st.json()["active_jobs"], MAX_ACTIVE_JOBS)
        finally:
            with jobs._lock:
                for k in fake:
                    jobs.jobs.pop(k, None)


if __name__ == "__main__":
    unittest.main()
