"""Plan Notları ve Katılım (notes) — engine + HTTP contract tests.

Uses a temporary directory via PARETIZ_NOTES_PATH so the real
platform/.local/notes.json is never touched.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from api import access  # noqa: E402
from engine import ext_notes as N  # noqa: E402

_TMP = tempfile.TemporaryDirectory(prefix="paretiz_notes_test_")
_OLD_ENV = os.environ.get(N.NOTES_ENV)
_TEST_STORE_PATH = Path(_TMP.name) / "notes_http.json"
os.environ[N.NOTES_ENV] = str(_TEST_STORE_PATH)

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    _app = create_app()
    client = TestClient(_app)
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False


def tearDownModule() -> None:
    if _OLD_ENV is None:
        os.environ.pop(N.NOTES_ENV, None)
    else:
        os.environ[N.NOTES_ENV] = _OLD_ENV
    _TMP.cleanup()


def _reset_http_store() -> None:
    if _TEST_STORE_PATH.exists():
        _TEST_STORE_PATH.unlink()
    _app.state.ext_notes_path = _TEST_STORE_PATH


class NotesEngineTests(unittest.TestCase):
    def test_temp_path_isolation_and_atomic_chain(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "sub" / "notes.json"
            st = N.NotesStore(p)
            note, ver = st.create_note(
                geometry={"type": "Point", "coordinates": [27.142, 38.423]},
                text="Yeni park bankları gerekli.",
                category="Öneri",
                author="Ayşe",
            )
            self.assertTrue(p.is_file())
            self.assertTrue(ver["verified"])
            self.assertEqual(ver["n_events"], 1)
            self.assertEqual(note["status"], "açık")
            self.assertEqual(note["author"], "Ayşe")

            # Tamper the stored event text directly on disk and check verify detects it.
            doc = json.loads(p.read_text(encoding="utf-8"))
            doc["events"][0]["payload"]["text"] = "Değiştirilmiş metin"
            p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

            bad = st.verify()
            self.assertFalse(bad["verified"])
            self.assertEqual(bad["broken_at"], 1)
            self.assertEqual(bad["reason"], "payload_hash")

            with self.assertRaises(N.NotesIntegrityError):
                st.add_vote(note["id"], author="Mehmet")

    def test_geometry_validation_and_limits(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            st = N.NotesStore(Path(td) / "notes.json")
            # Auto-closes unclosed polygon ring with >= 3 distinct vertices
            poly, _ = st.create_note(
                geometry={"type": "Polygon", "coordinates": [[[27.10, 38.40], [27.11, 38.40], [27.11, 38.41], [27.10, 38.41]]]},
                text="Çokgen alanı",
            )
            self.assertEqual(poly["geometry"]["coordinates"][0][0], poly["geometry"]["coordinates"][0][-1])

            with self.assertRaises(N.NotesError):
                st.create_note(geometry={"type": "Point", "coordinates": [27.1]}, text="kısa")
            with self.assertRaises(N.NotesError):
                st.create_note(geometry={"type": "Point", "coordinates": [27.1, 38.4]}, text="x" * (N.MAX_TEXT + 1))


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI TestClient not available")
class NotesHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        _reset_http_store()

    def test_real_local_file_never_touched(self) -> None:
        real_path = PLATFORM / ".local" / "notes.json"
        existed = real_path.exists()
        mtime_before = real_path.stat().st_mtime if existed else None

        res = client.post(
            "/api/v1/ext/notes/notes",
            json={"geometry": {"type": "Point", "coordinates": [27.142, 38.423]}, "text": "İzolasyon testi"},
        )
        self.assertEqual(res.status_code, 201)
        self.assertTrue(_TEST_STORE_PATH.is_file())
        if existed:
            self.assertEqual(real_path.stat().st_mtime, mtime_before)
        else:
            self.assertFalse(real_path.exists())

    def test_status_and_provenance(self) -> None:
        res = client.get("/api/v1/ext/notes/status")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["tool"], "notes")
        self.assertEqual(data["user"], "yerel")
        self.assertEqual(data["provenance"]["status"], "exploratory")
        self.assertTrue(data["provenance"]["participant_opinions_only"])

    def test_create_list_filter_reply_vote_status_and_xss_raw(self) -> None:
        xss = '<script>alert("xss")</script><img src=x onerror=alert(1)>'
        r1 = client.post(
            "/api/v1/ext/notes/notes",
            json={
                "geometry": {"type": "Point", "coordinates": [27.1425, 38.4235]},
                "category": "Sorun",
                "text": xss,
                "author": "Katılımcı A",
                "candidate_id": "CRE00297",
                "mahalle": "KONAK|ALSANCAK",
                "portfolio": {"run_id": "R1", "solution_id": "S0007"},
            },
        )
        self.assertEqual(r1.status_code, 201)
        n1 = r1.json()["note"]
        # XSS stored raw as JSON data, no server-side HTML escaping or rendering
        self.assertEqual(n1["text"], xss)
        self.assertEqual(n1["status"], "açık")
        self.assertEqual(r1.json()["provenance"]["status"], "exploratory")

        r2 = client.post(
            "/api/v1/ext/notes/notes",
            json={
                "geometry": {"type": "LineString", "coordinates": [[27.20, 38.39], [27.21, 38.40]]},
                "category": "Öneri",
                "text": "Buca yaya koridoru gölgelendirme",
                "author": "Katılımcı B",
                "mahalle": "BUCA|INONU",
            },
        )
        self.assertEqual(r2.status_code, 201)
        n2 = r2.json()["note"]

        # Filters: category, mahalle, candidate, bbox, q
        self.assertEqual(client.get("/api/v1/ext/notes/notes", params={"category": "Sorun"}).json()["filtered"], 1)
        self.assertEqual(client.get("/api/v1/ext/notes/notes", params={"mahalle": "alsancak"}).json()["filtered"], 1)
        self.assertEqual(client.get("/api/v1/ext/notes/notes", params={"candidate": "CRE00297"}).json()["filtered"], 1)
        self.assertEqual(
            client.get("/api/v1/ext/notes/notes", params={"bbox": "27.19,38.38,27.22,38.41"}).json()["filtered"],
            1,
        )
        self.assertEqual(client.get("/api/v1/ext/notes/notes", params={"q": "gölgelendirme"}).json()["filtered"], 1)

        # Reply (one level)
        rep = client.post(
            f"/api/v1/ext/notes/notes/{n1['id']}/reply",
            json={"text": "Katılıyorum, gölge önemli.", "author": "Katılımcı B"},
        )
        self.assertEqual(rep.status_code, 201)
        self.assertEqual(rep.json()["note"]["reply_count"], 1)

        # Vote idempotent per author
        v1 = client.post(f"/api/v1/ext/notes/notes/{n1['id']}/vote", json={"author": "Katılımcı B"})
        self.assertEqual(v1.status_code, 200)
        self.assertEqual(v1.json()["votes"], 1)
        self.assertFalse(v1.json()["already_voted"])

        v2 = client.post(f"/api/v1/ext/notes/notes/{n1['id']}/vote", json={"author": "Katılımcı B"})
        self.assertEqual(v2.status_code, 200)
        self.assertEqual(v2.json()["votes"], 1)
        self.assertTrue(v2.json()["already_voted"])

        v3 = client.post(f"/api/v1/ext/notes/notes/{n1['id']}/vote", json={"author": "Katılımcı C"})
        self.assertEqual(v3.status_code, 200)
        self.assertEqual(v3.json()["votes"], 2)

        # Status & text PATCH: wrong author -> 403, right author -> 200
        bad_patch = client.patch(
            f"/api/v1/ext/notes/notes/{n1['id']}",
            json={"status": "ele alındı", "author": "Başkası"},
        )
        self.assertEqual(bad_patch.status_code, 403)

        ok_patch = client.patch(
            f"/api/v1/ext/notes/notes/{n1['id']}",
            json={"status": "ele alındı", "text": "Güncellenmiş sorun metni", "author": "Katılımcı A"},
        )
        self.assertEqual(ok_patch.status_code, 200)
        self.assertEqual(ok_patch.json()["note"]["status"], "ele alındı")
        self.assertEqual(ok_patch.json()["note"]["text"], "Güncellenmiş sorun metni")

        # Filter by updated status
        self.assertEqual(client.get("/api/v1/ext/notes/notes", params={"status": "ele alındı"}).json()["filtered"], 1)
        self.assertEqual(client.get("/api/v1/ext/notes/notes", params={"status": "açık"}).json()["filtered"], 1)

        # Missing note -> 404
        self.assertEqual(client.get("/api/v1/ext/notes/notes/nonexistent").status_code, 404)
        # Keep n2 referenced cleanly
        self.assertEqual(client.get(f"/api/v1/ext/notes/notes/{n2['id']}").status_code, 200)

    def test_text_limit_422_and_bad_status_422(self) -> None:
        too_long = "a" * (N.MAX_TEXT + 1)
        r = client.post(
            "/api/v1/ext/notes/notes",
            json={"geometry": {"type": "Point", "coordinates": [27.14, 38.42]}, "text": too_long},
        )
        self.assertEqual(r.status_code, 422)

        ok = client.post(
            "/api/v1/ext/notes/notes",
            json={"geometry": {"type": "Point", "coordinates": [27.14, 38.42]}, "text": "Geçerli"},
        )
        nid = ok.json()["note"]["id"]
        self.assertEqual(
            client.post(f"/api/v1/ext/notes/notes/{nid}/reply", json={"text": too_long}).status_code,
            422,
        )
        self.assertEqual(
            client.patch(f"/api/v1/ext/notes/notes/{nid}", json={"status": "gecersiz"}).status_code,
            422,
        )

    def test_chain_verify_detects_tampering_over_http(self) -> None:
        r = client.post(
            "/api/v1/ext/notes/notes",
            json={"geometry": {"type": "Point", "coordinates": [27.14, 38.42]}, "text": "İlk kayıt"},
        )
        self.assertEqual(r.status_code, 201)
        self.assertTrue(client.get("/api/v1/ext/notes/verify").json()["verified"])

        # Tamper stored event
        doc = json.loads(_TEST_STORE_PATH.read_text(encoding="utf-8"))
        doc["events"][0]["payload"]["text"] = "Kurcalandı"
        _TEST_STORE_PATH.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

        v = client.get("/api/v1/ext/notes/verify")
        self.assertEqual(v.status_code, 200)
        self.assertFalse(v.json()["verified"])
        self.assertEqual(v.json()["broken_at"], 1)

        # Subsequent write refuses with 409
        r2 = client.post(
            "/api/v1/ext/notes/notes",
            json={"geometry": {"type": "Point", "coordinates": [27.15, 38.43]}, "text": "İkinci"},
        )
        self.assertEqual(r2.status_code, 409)

    def test_exports_and_heat_and_categories(self) -> None:
        client.post(
            "/api/v1/ext/notes/notes",
            json={
                "geometry": {"type": "Point", "coordinates": [27.142, 38.423]},
                "category": "Soru",
                "text": "=SUM(1,2) formül koruması testi",
                "author": "Planlamacı",
            },
        )
        gj = client.get("/api/v1/ext/notes/export.geojson")
        self.assertEqual(gj.status_code, 200)
        fc = gj.json()
        self.assertEqual(fc["type"], "FeatureCollection")
        self.assertEqual(len(fc["features"]), 1)
        self.assertEqual(fc["features"][0]["geometry"]["type"], "Point")
        self.assertEqual(fc["provenance"]["status"], "exploratory")

        csv_res = client.get("/api/v1/ext/notes/export.csv")
        self.assertEqual(csv_res.status_code, 200)
        text = csv_res.content.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
        self.assertEqual(rows[0][0], "id")
        self.assertTrue(rows[1][rows[0].index("text")].startswith("'=SUM(1,2)"))

        # Editable categories
        put_cat = client.put("/api/v1/ext/notes/categories", json={"categories": ["Öneri", "Atölye Notu"]})
        self.assertEqual(put_cat.status_code, 200)
        self.assertEqual(put_cat.json()["categories"], ["Öneri", "Atölye Notu"])

        # Heat (mahalle & h3)
        hm = client.get("/api/v1/ext/notes/heat", params={"mode": "mahalle"})
        self.assertEqual(hm.status_code, 200)
        self.assertEqual(hm.json()["mode"], "mahalle")
        self.assertEqual(hm.json()["provenance"]["status"], "exploratory")
        self.assertGreaterEqual(hm.json()["matched_notes"], 1)

        hh = client.get("/api/v1/ext/notes/heat", params={"mode": "h3", "resolution": 9})
        self.assertEqual(hh.status_code, 200)
        self.assertEqual(hh.json()["mode"], "h3")
        self.assertEqual(len(hh.json()["features"]["features"]), 1)

    def test_http_basic_auth_user_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            auth_file = Path(td) / "users.txt"
            auth_file.write_text(f"planci:{access.hash_password('uzun-bir-parola-123')}\n", encoding="utf-8")
            old_auth = os.environ.get(access.AUTH_ENV)
            os.environ[access.AUTH_ENV] = str(auth_file)
            try:
                tok = base64.b64encode(b"planci:uzun-bir-parola-123").decode("ascii")
                headers = {"Authorization": f"Basic {tok}"}
                st = client.get("/api/v1/ext/notes/status", headers=headers)
                self.assertEqual(st.status_code, 200)
                self.assertEqual(st.json()["user"], "planci")
                self.assertTrue(st.json()["auth_enabled"])

                c = client.post(
                    "/api/v1/ext/notes/notes",
                    headers=headers,
                    json={"geometry": {"type": "Point", "coordinates": [27.14, 38.42]}, "text": "Yetkili notu"},
                )
                self.assertEqual(c.status_code, 201)
                self.assertEqual(c.json()["note"]["author"], "planci")
                self.assertEqual(c.json()["note"]["auth_user"], "planci")
            finally:
                if old_auth is None:
                    os.environ.pop(access.AUTH_ENV, None)
                else:
                    os.environ[access.AUTH_ENV] = old_auth

    def test_caps_413_and_author_control_chars_422(self) -> None:
        point = {"type": "Point", "coordinates": [27.142, 38.423]}
        self.assertEqual(client.post("/api/v1/ext/notes/notes", json={"geometry": point, "text": "ilk"}).status_code, 201)
        old_r, old_b = N.MAX_RECORDS, N.MAX_BYTES
        try:
            N.MAX_RECORDS = 1
            res = client.post("/api/v1/ext/notes/notes", json={"geometry": point, "text": "ikinci"})
            self.assertEqual(res.status_code, 413, res.text)
            N.MAX_RECORDS = old_r
            N.MAX_BYTES = _TEST_STORE_PATH.stat().st_size + 100
            res = client.post("/api/v1/ext/notes/notes", json={"geometry": point, "text": "x" * 1500})
            self.assertEqual(res.status_code, 413, res.text)
        finally:
            N.MAX_RECORDS, N.MAX_BYTES = old_r, old_b
        limits = client.get("/api/v1/ext/notes/status").json()["limits"]
        self.assertEqual((limits["max_records"], limits["max_bytes"]), (N.MAX_RECORDS, N.MAX_BYTES))
        # categories author: same control / bidi rules as every other text field
        for bad in ("Ayşe\x07", "Ayşe\nKöse", "Ay‮şe"):
            res = client.put("/api/v1/ext/notes/categories", json={"categories": ["Öneri"], "author": bad})
            self.assertEqual(res.status_code, 422, repr(bad))
        self.assertEqual(client.put("/api/v1/ext/notes/categories", json={"categories": ["Öneri"], "author": " Ayşe "}).status_code, 200)


class NotesCapAndCleaningTests(unittest.TestCase):
    def test_record_and_byte_caps(self) -> None:
        point = {"type": "Point", "coordinates": [27.142, 38.423]}
        old_r, old_b = N.MAX_RECORDS, N.MAX_BYTES
        with tempfile.TemporaryDirectory() as td:
            st = N.NotesStore(Path(td) / "notes.json")
            try:
                st.create_note(geometry=point, text="bir")
                N.MAX_RECORDS = 1
                with self.assertRaises(N.NotesTooLarge):
                    st.create_note(geometry=point, text="iki")
                N.MAX_RECORDS = old_r
                size = st.path.stat().st_size
                N.MAX_BYTES = size + 100
                with self.assertRaises(N.NotesTooLarge):
                    st.create_note(geometry=point, text="y" * 1500)
                self.assertEqual(st.path.stat().st_size, size)  # rejected append wrote nothing
                self.assertEqual(st.verify()["n_events"], 1)
            finally:
                N.MAX_RECORDS, N.MAX_BYTES = old_r, old_b

    def test_control_and_bidi_characters(self) -> None:
        for ch in ("‪", "‫", "‬", "‭", "‮", "⁦", "⁧", "⁨", "⁩"):
            with self.assertRaises(N.NotesError, msg=repr(ch)):
                N.clean_text(f"metin{ch}x")
            with self.assertRaises(N.NotesError, msg=repr(ch)):
                N.clean_opt_str(f"Ayşe{ch}", "author")
        with self.assertRaises(N.NotesError):
            N.clean_text("zil\x07")
        with self.assertRaises(N.NotesError):
            N.clean_opt_str("Ayşe\nKöse", "author")
        self.assertEqual(N.clean_text("satır 1\nsatır 2\tsekme"), "satır 1\nsatır 2\tsekme")
        self.assertEqual(N.clean_opt_str("  Ayşe  ", "author"), "Ayşe")


if __name__ == "__main__":
    unittest.main()
