"""Delivery package (/api/v1/ext/bundle/*): job lifecycle on fake items + HTTP contracts on real data."""

from pathlib import Path
import hashlib
import io
import json
import sys
import tempfile
import time
import unittest
import zipfile
from types import SimpleNamespace
from unittest import mock

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

import engine.ext_bundle as eb  # noqa: E402
from engine.ext_bundle import BundleEngine, BundleInvalid, BundleNotFound  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


class FakeRuns:
    def __init__(self):
        sol = {"solution_id": "S0001", "selected_interventions": [{"candidate_id": "CRE00001"}, {"candidate_id": "UPG00002"}]}
        self.run = SimpleNamespace(run_id="R1", entry={"contract_sha256": "ab" * 32},
                                   contract={"title": "t", "research_result_ready": False, "provenance": {"code_revision": "abc123"},
                                             "pareto_front": {"solutions": [sol]}})

    def get(self, run_id):
        if run_id != "R1":
            raise LookupError(run_id)
        return self.run


class FakeEngine(BundleEngine):
    """Real job/zip/manifest/README machinery; items write small files (or fail / wait when told)."""

    fail: set = set()
    slow = False

    def _one(self, name, out, key, data=b"x"):
        if name.split(".")[0] in self.fail:
            raise RuntimeError(f"{name} test arızası")
        p = out / name
        p.write_bytes(data)
        return [(name, p, key)]

    def item_dossier(self, run, sid, lang, out, ctx):
        return self._one("dossier.pdf", out, "d.dossier_pdf", b"%PDF-1.4 fake") + self._one("dossier.html", out, "d.dossier_html", b"<html></html>")

    def item_cockpit(self, run, sid, lang, out, ctx):
        return self._one("cockpit.xlsx", out, "d.cockpit", b"PK fake")

    def item_gpkg(self, run, sid, lang, out, ctx):
        while self.slow:
            ctx["check"]()
            time.sleep(0.02)
        return self._one("portfolio.gpkg", out, ("d.gpkg", {"layers": "candidates"}), b"SQLite format 3\x00" + b"0" * 2000)

    def item_phases(self, run, sid, lang, out, ctx):
        return self._one("phases.csv", out, "d.phases", "﻿run_id,phase\nR1,1\n".encode("utf-8"))

    def item_atlas(self, run, sid, lang, out, ctx):
        (out / "atlas").mkdir(exist_ok=True)
        p = out / "atlas" / "atlas_BUCA.pdf"
        p.write_bytes(b"%PDF atlas")
        return [("atlas/atlas_BUCA.pdf", p, ("d.atlas", {"ilce": "BUCA"}))]


def wait(engine, job_id, timeout=20):
    t0 = time.time()
    while time.time() - t0 < timeout:
        job = engine.get(job_id)
        if job["status"] in ("done", "error", "cancelled"):
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


class BundleJobTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        FakeEngine.fail, FakeEngine.slow = set(), False
        self.engine = FakeEngine(FakeRuns(), {}, work_dir=Path(self.tmp.name))

    def tearDown(self):
        FakeEngine.slow = False
        time.sleep(0.1)
        self.tmp.cleanup()

    def zip_of(self, job):
        return zipfile.ZipFile(job["zip"])

    def test_lifecycle_manifest_and_readme(self):
        pub = self.engine.start("R1", "S0001", "tr", True, True)
        self.assertIn(pub["status"], ("queued", "running"))
        job = wait(self.engine, pub["job_id"])
        self.assertEqual(job["status"], "done", job.get("error"))
        self.assertTrue(self.engine.public(job)["ready"])
        with self.zip_of(job) as z:
            self.assertIsNone(z.testzip())
            man = json.loads(z.read("MANIFEST.json"))
            names = set(z.namelist())
            listed = {f["path"] for f in man["files"]}
            self.assertEqual(names - {"MANIFEST.json"}, listed)
            for f in man["files"]:
                data = z.read(f["path"])
                self.assertEqual(hashlib.sha256(data).hexdigest(), f["sha256"])
                self.assertEqual(len(data), f["bytes"])
            readme = z.read("README.md").decode("utf-8")
            self.assertIn("atlas/atlas_BUCA.pdf", names)
            self.assertIn("README.en.md", names)
        self.assertIn("İddia sınırı", readme)
        self.assertIn("en iyi, optimal ya da önerilen değildir", readme)
        self.assertIn("ab" * 32, readme)
        self.assertIn("abc123", readme)
        self.assertIn("Tüm parçalar oluşturuldu.", readme)
        self.assertEqual(man["contract_sha256"], "ab" * 32)
        self.assertEqual(man["status"], "exploratory")

    def test_item_failure_is_isolated(self):
        FakeEngine.fail = {"cockpit", "dossier"}
        job = wait(self.engine, self.engine.start("R1", "S0001")["job_id"])
        self.assertEqual(job["status"], "done")
        self.assertEqual({f["item"] for f in job["failed"]}, {"cockpit", "dossier"})
        with self.zip_of(job) as z:
            readme = z.read("README.md").decode("utf-8")
            self.assertNotIn("cockpit.xlsx", z.namelist())
            self.assertIn("portfolio.gpkg", z.namelist())
        self.assertIn("cockpit: oluşturulamadı: cockpit.xlsx test arızası", readme)
        self.assertEqual([s["status"] for s in job["steps"]], ["failed", "failed", "done", "done"])

    def test_size_cap(self):
        with mock.patch.object(eb, "MAX_BYTES", 1000):
            job = wait(self.engine, self.engine.start("R1", "S0001")["job_id"])
        self.assertIn("gpkg", {f["item"] for f in job["failed"]})
        self.assertTrue(any("MB" in f["reason"] for f in job["failed"]))

    def test_cancel(self):
        FakeEngine.slow = True
        pub = self.engine.start("R1", "S0001")
        time.sleep(0.2)
        self.engine.cancel(pub["job_id"])
        job = wait(self.engine, pub["job_id"])
        self.assertEqual(job["status"], "cancelled")
        self.assertFalse(self.engine.public(job)["ready"])

    def test_keeps_last_three(self):
        ids = [wait(self.engine, self.engine.start("R1", "S0001")["job_id"])["job_id"] for _ in range(5)]
        self.engine._purge()
        self.assertEqual(len(self.engine.jobs), 3)
        self.assertEqual(set(self.engine.jobs), set(ids[-3:]))
        with self.assertRaises(BundleNotFound):
            self.engine.get(ids[0])

    def test_validation(self):
        with self.assertRaises(BundleNotFound):
            self.engine.start("NOPE", "S0001")
        with self.assertRaises(BundleNotFound):
            self.engine.start("R1", "S9999")
        for args in (("", "S0001"), ("R1", "S0001", "de"), ("R1", "S0001", "tr", "yes")):
            with self.assertRaises(BundleInvalid):
                self.engine.start(*args)


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class BundleApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        st = client.get("/api/v1/ext/bundle/status")
        if st.status_code != 200:
            raise unittest.SkipTest("bundle eklentisi yüklenemedi")
        cls.status = st.json()
        runs = client.get("/api/v1/final-runs").json().get("runs") or []
        cls.pick = None
        store = client.app.state.ext_bundle.final_runs
        for r in runs:
            if "full_fur_base" not in r["run_id"]:
                continue
            try:
                sols = [s for s in store.get(r["run_id"]).contract["pareto_front"]["solutions"] if s.get("selected_interventions")]
            except Exception:  # noqa: BLE001
                continue
            if sols:
                cls.pick = (r["run_id"], sols[0]["solution_id"])
                break

    def test_429_when_queue_full(self):
        engine = client.app.state.ext_bundle
        fake = {"q": {"job_id": "q", "status": "queued", "created": 1.0}, "r": {"job_id": "r", "status": "running", "created": 2.0}}
        with mock.patch.dict(engine.jobs, fake), mock.patch.object(type(engine), "resolve", return_value=(SimpleNamespace(run_id="R1"), {})):
            r = client.post("/api/v1/ext/bundle/jobs", json={"run_id": "R1", "solution_id": "S0001"})
        self.assertEqual(r.status_code, 429, r.text[:200])

    def test_status_and_errors(self):
        self.assertEqual(self.status["provenance"]["status"], "exploratory")
        self.assertEqual(client.get("/api/v1/ext/bundle/jobs/nope").status_code, 404)
        self.assertEqual(client.post("/api/v1/ext/bundle/jobs/nope/cancel").status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/bundle/jobs/nope/download").status_code, 404)
        self.assertEqual(client.post("/api/v1/ext/bundle/jobs", json={"run_id": "nope", "solution_id": "S1"}).status_code, 404)
        self.assertEqual(client.post("/api/v1/ext/bundle/jobs", json={"run_id": ""}).status_code, 422)
        if self.pick:
            r = client.post("/api/v1/ext/bundle/jobs", json={"run_id": self.pick[0], "solution_id": self.pick[1], "lang": "xx"})
            self.assertEqual(r.status_code, 422)

    def test_real_bundle_with_isolated_failure(self):
        if not self.pick:
            self.skipTest("yayımlanmış full_fur_base koşusu yok")
        engine = client.app.state.ext_bundle

        def boom(*a, **k):
            raise RuntimeError("test: dosya motoru devre dışı")

        with mock.patch.object(engine, "item_dossier", boom):
            r = client.post("/api/v1/ext/bundle/jobs", json={"run_id": self.pick[0], "solution_id": self.pick[1]})
            self.assertEqual(r.status_code, 200, r.text)
            job_id = r.json()["job_id"]
            self.assertEqual(client.get(f"/api/v1/ext/bundle/jobs/{job_id}/download").status_code in (409, 200), True)
            t0 = time.time()
            while time.time() - t0 < 180:
                body = client.get(f"/api/v1/ext/bundle/jobs/{job_id}").json()
                if body["status"] in ("done", "error", "cancelled"):
                    break
                time.sleep(0.5)
        self.assertEqual(body["status"], "done", body.get("error"))
        self.assertEqual(body["provenance"]["status"], "exploratory")
        dl = client.get(f"/api/v1/ext/bundle/jobs/{job_id}/download")
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.headers["content-type"], "application/zip")
        z = zipfile.ZipFile(io.BytesIO(dl.content))
        names = set(z.namelist())
        self.assertTrue({"README.md", "MANIFEST.json", "cockpit.xlsx", "portfolio.gpkg", "phases.csv"} <= names, names)
        self.assertNotIn("dossier.pdf", names)
        man = json.loads(z.read("MANIFEST.json"))
        for f in man["files"]:
            self.assertEqual(hashlib.sha256(z.read(f["path"])).hexdigest(), f["sha256"])
        readme = z.read("README.md").decode("utf-8")
        self.assertIn("dossier: oluşturulamadı: test: dosya motoru devre dışı", readme)
        self.assertIn(man["contract_sha256"], readme)
        # GeoPackage: analytic + web copies of the candidate layer
        import pyogrio

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "p.gpkg"
            p.write_bytes(z.read("portfolio.gpkg"))
            layers = {name for name, _ in pyogrio.list_layers(p)}
            self.assertTrue({"candidates_epsg5253", "candidates_epsg4326"} <= layers, layers)
            info = pyogrio.read_info(p, layer="candidates_epsg5253")
            self.assertIn("5253", str(info["crs"]))


class BundleHousekeepingTests(unittest.TestCase):
    """Review-2: lazy work dir + cleanup, stale sweep, 429 queue cap, locked store, download pin, late cancel, safe reasons."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        FakeEngine.fail, FakeEngine.slow = set(), False
        self.engine = FakeEngine(FakeRuns(), {}, work_dir=Path(self.tmp.name))

    def tearDown(self):
        FakeEngine.slow = False
        time.sleep(0.15)
        self.tmp.cleanup()

    def test_work_dir_is_lazy_and_removed_on_close(self):
        own = FakeEngine(FakeRuns(), {})
        self.assertIsNone(own._work_dir)  # constructing an engine (every create_app) makes no temp dir
        job = wait(own, own.start("R1", "S0001")["job_id"])
        self.assertEqual(job["status"], "done")
        wd = own.work_dir
        self.assertTrue(wd.is_dir() and wd.name.startswith(eb.WORK_PREFIX))
        own.close()
        self.assertFalse(wd.exists())
        self.engine.close()  # a caller-supplied dir is never removed
        self.assertTrue(Path(self.tmp.name).is_dir())

    def test_sweep_stale_only_old_bundle_dirs(self):
        import os
        root = Path(self.tmp.name)
        old, new, other = root / "paretiz_bundle_old", root / "paretiz_bundle_new", root / "other_old"
        for d in (old, new, other):
            d.mkdir()
            (d / "f.bin").write_bytes(b"0" * 100)
        past = time.time() - 2 * 24 * 3600
        os.utime(old, (past, past))
        os.utime(other, (past, past))
        res = eb.sweep_stale(root=root)
        self.assertEqual(res, {"removed": 1, "bytes": 100})
        self.assertFalse(old.exists())
        self.assertTrue(new.exists() and other.exists())

    def test_429_when_two_active(self):
        FakeEngine.slow = True
        a = self.engine.start("R1", "S0001")
        b = self.engine.start("R1", "S0001")
        with self.assertRaises(eb.BundleBusy):
            self.engine.start("R1", "S0001")
        self.assertEqual(self.engine.active(), 2)
        self.engine.cancel(a["job_id"])
        self.engine.cancel(b["job_id"])
        self.assertEqual(wait(self.engine, a["job_id"])["status"], "cancelled")
        self.assertEqual(wait(self.engine, b["job_id"])["status"], "cancelled")
        FakeEngine.slow = False
        self.assertEqual(wait(self.engine, self.engine.start("R1", "S0001")["job_id"])["status"], "done")

    def test_purge_skips_job_being_downloaded(self):
        first = wait(self.engine, self.engine.start("R1", "S0001")["job_id"])
        self.engine.download_begin(first["job_id"])
        for _ in range(4):
            wait(self.engine, self.engine.start("R1", "S0001")["job_id"])
        with self.engine._lock:
            self.engine._purge()
        self.assertIn(first["job_id"], self.engine.jobs)
        self.assertTrue(Path(first["zip"]).is_file())
        self.engine.download_end(first["job_id"])
        self.assertNotIn(first["job_id"], self.engine.jobs)
        self.assertNotIn("_downloads", self.engine.listing()[0])

    def test_cancel_after_build_is_done(self):
        real = BundleEngine.build

        def build_then_cancel(engine, job):
            real(engine, job)
            job["cancel"] = True  # a cancel that lands after the last check
        with mock.patch.object(FakeEngine, "build", build_then_cancel):
            job = wait(self.engine, self.engine.start("R1", "S0001")["job_id"])
        pub = self.engine.public(job)
        self.assertEqual(job["status"], "done")
        self.assertTrue(pub["ready"])
        self.assertFalse(pub["cancel_requested"])
        self.assertEqual(self.engine.cancel(job["job_id"])["status"], "done")

    def test_reason_hides_local_paths(self):
        r = eb._reason(FileNotFoundError(2, "No such file", "C:\\Users\\someone\\secret\\x.parquet"))
        self.assertNotIn("Users", r)
        self.assertIn("FileNotFoundError", r)
        self.assertNotIn("/home/", eb._reason(OSError("/home/someone/data/a.gpkg okunamadı")))
        with mock.patch.object(FakeEngine, "item_gpkg", side_effect=OSError("C:\\Users\\someone\\gizli\\portfolio.gpkg kilitli")):
            job = wait(self.engine, self.engine.start("R1", "S0001")["job_id"])
        reason = next(f["reason"] for f in job["failed"] if f["item"] == "gpkg")
        self.assertNotIn("Users", reason)
        self.assertIn("(OSError)", reason)


if __name__ == "__main__":
    unittest.main()
