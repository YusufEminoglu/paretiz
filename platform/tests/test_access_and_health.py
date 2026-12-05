"""Access guard (loopback default, HTTP Basic option), health fingerprint, caching and provenance."""

from pathlib import Path
import base64
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))
sys.path.insert(0, str(PLATFORM / "tests"))

from api import access
from api.config import source_fingerprint
from engine.provenance import provenance

try:
    from fastapi.testclient import TestClient
    from api.main import create_app
    CLIENT = TestClient(create_app())
except (ImportError, RuntimeError):
    CLIENT = None


def basic(user: str, password: str) -> str:
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


class AccessGuardTests(unittest.TestCase):
    def setUp(self):
        access._verified.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.users = Path(self.tmp.name) / "users.txt"
        self.users.write_text("ayse:" + access.hash_password("dogru-parola-123", iterations=1000) + "\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_loopback_only_by_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(access.AUTH_ENV, None)
            self.assertIsNone(access.check("/api/v1/study", "127.0.0.1", ""))
            self.assertIsNone(access.check("/api/v1/study", "::1", ""))
            denied = access.check("/api/v1/study", "192.168.1.20", "")
            self.assertEqual(denied[0], 403)
            self.assertEqual(denied[1]["code"], "LOCAL_ONLY")
            self.assertIsNone(access.check("/api/health", "192.168.1.20", ""))

    def test_basic_auth_mode(self):
        with mock.patch.dict(os.environ, {access.AUTH_ENV: str(self.users)}):
            self.assertEqual(access.check("/api/v1/study", "127.0.0.1", "")[0], 401)
            self.assertIn("WWW-Authenticate", access.check("/api/v1/study", "10.0.0.5", "")[2])
            self.assertEqual(access.check("/api/v1/study", "10.0.0.5", basic("ayse", "yanlis"))[0], 401)
            self.assertEqual(access.check("/api/v1/study", "10.0.0.5", basic("kimse", "x"))[0], 401)
            self.assertIsNone(access.check("/api/v1/study", "10.0.0.5", basic("ayse", "dogru-parola-123")))
            self.assertIsNone(access.check("/api/health", "10.0.0.5", ""))

    def test_missing_users_file_fails_closed(self):
        with mock.patch.dict(os.environ, {access.AUTH_ENV: str(self.users.with_name("yok.txt"))}):
            self.assertEqual(access.check("/api/v1/study", "127.0.0.1", "")[0], 503)

    @unittest.skipUnless(CLIENT, "FastAPI / TestClient unavailable")
    def test_middleware_enforces_basic_auth(self):
        with mock.patch.dict(os.environ, {access.AUTH_ENV: str(self.users)}):
            self.assertEqual(CLIENT.get("/api/v1/study").status_code, 401)
            self.assertEqual(CLIENT.get("/api/v1/study", headers={"Authorization": basic("ayse", "dogru-parola-123")}).status_code, 200)
            self.assertEqual(CLIENT.get("/api/health").status_code, 200)
            self.assertEqual(CLIENT.get("/api/health").json()["auth_mode"], "http_basic")


class HealthFingerprintTests(unittest.TestCase):
    def test_fingerprint_tracks_served_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("api", "engine", "static"):
                (root / folder).mkdir()
            (root / "api" / "main.py").write_text("a = 1\n", encoding="utf-8")
            (root / "static" / "app.js").write_text("x\n", encoding="utf-8")
            first = source_fingerprint(root)
            (root / "static" / "app.js").write_text("y\n", encoding="utf-8")
            self.assertNotEqual(first, source_fingerprint(root))
            (root / "static" / "notes.txt").write_text("ignored", encoding="utf-8")
            self.assertEqual(len(first), 16)

    @unittest.skipUnless(CLIENT, "FastAPI / TestClient unavailable")
    def test_health_publishes_fingerprint_and_is_frozen_at_start(self):
        payload = CLIENT.get("/api/health").json()
        self.assertEqual(payload["source_fingerprint"], source_fingerprint())
        self.assertEqual(payload["status"], "ok")
        self.assertIn(payload["final_runs"]["state"], {"empty", "published", "error"})
        with mock.patch("api.main.source_fingerprint", lambda: "changed-on-disk"):
            self.assertEqual(CLIENT.get("/api/v1/health").json()["source_fingerprint"], payload["source_fingerprint"])

    def test_stale_server_guard(self):
        import browser_guard

        class FakeResponse:
            def __init__(self, body): self.body = body
            def read(self): return self.body
            def __enter__(self): return self
            def __exit__(self, *exc): return False

        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(b'{"source_fingerprint": "0000000000000000"}')):
            ok, served, expected = browser_guard.check_server("http://127.0.0.1:1")
            self.assertFalse(ok)
            self.assertEqual(served, "0000000000000000")
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(('{"source_fingerprint": "%s"}' % source_fingerprint()).encode())):
            self.assertTrue(browser_guard.check_server("http://127.0.0.1:1")[0])


@unittest.skipUnless(CLIENT, "FastAPI / TestClient unavailable")
class CachingAndHeadersTests(unittest.TestCase):
    def test_large_layers_have_etag_304_and_precompressed_gzip(self):
        first = CLIENT.get("/api/v1/map/candidates?kind=upgrade", headers={"Accept-Encoding": "gzip"})
        if first.status_code == 503:
            self.skipTest("candidate layer unavailable on this machine")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.headers.get("content-encoding"), "gzip")
        etag = first.headers["etag"]
        again = CLIENT.get("/api/v1/map/candidates?kind=upgrade", headers={"If-None-Match": etag})
        self.assertEqual(again.status_code, 304)
        self.assertEqual(again.headers["cache-control"], "no-cache")

    def test_static_shell_revalidates(self):
        first = CLIENT.get("/app.js")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(CLIENT.get("/app.js", headers={"If-None-Match": first.headers["etag"]}).status_code, 304)

    def test_security_headers_and_path_traversal(self):
        response = CLIENT.get("/api/v1/study")
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertEqual(response.headers["x-frame-options"], "DENY")
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(CLIENT.get("/%2e%2e/api/main.py").status_code, 404)
        self.assertEqual(CLIENT.get("/api/v1/does-not-exist").status_code, 404)


class ProvenanceTests(unittest.TestCase):
    def test_provenance_requires_inputs_and_known_status(self):
        with self.assertRaises(ValueError):
            provenance("m", "e", [], status="exploratory")
        with self.assertRaises(ValueError):
            provenance("m", "e", ["x"], status="final")
        block = provenance("m", "e", ["x"], status="pilot_not_final")
        self.assertFalse(block["thesis_result"])
        self.assertEqual(block["status_label"], "Pilot · nihai değil")

    @unittest.skipUnless(CLIENT, "FastAPI / TestClient unavailable")
    def test_results_computed_here_are_never_thesis_results(self):
        overview = CLIENT.get("/api/v1/dashboard/overview").json()
        self.assertEqual(overview["provenance"]["status"], "prototype_not_final")
        catalog = CLIENT.get("/api/v1/intelligence/catalog")
        if catalog.status_code == 200:
            self.assertEqual(catalog.json()["provenance"]["status"], "exploratory")
        topsis = CLIENT.post("/api/v1/mcda/compromise", json={"solutions": [
            {"solution_id": "a", "unmet_demand": 1, "network_access_cost": 2, "cvar_risk_p90": 3, "proxy_cost": 4},
            {"solution_id": "b", "unmet_demand": 2, "network_access_cost": 1, "cvar_risk_p90": 4, "proxy_cost": 3}]}).json()
        self.assertFalse(topsis["provenance"]["thesis_result"])


class DeploymentScriptTests(unittest.TestCase):
    def test_release_builder_refuses_uncommitted_platform_code(self):
        sys.path.insert(0, str(PLATFORM / "tools"))
        import build_release

        with mock.patch.object(build_release, "_git", side_effect=lambda *a: " M platform/static/app.js\n" if a[0] == "status" else ""):
            with self.assertRaises(build_release.ReleaseError):
                build_release.build_release(dry_run=True)

    def test_launchers_bind_to_loopback(self):
        for script in ("start_local.ps1", "deploy/windows/kur_hizmet.ps1"):
            text = (PLATFORM / script).read_text(encoding="utf-8")
            self.assertIn("127.0.0.1", text, script)
            self.assertNotIn("0.0.0.0", text, script)


if __name__ == "__main__":
    unittest.main()
