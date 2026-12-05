"""Evidence Explorer (Kanıt Gezgini) — engine tests on a synthetic published store + HTTP contracts (/api/v1/ext/evidence/*).

Real-data HTTP tests are skipped when the published assembled runs are absent. No network requests; nothing is written
outside a temporary directory.
"""

from pathlib import Path
import hashlib
import json
import sys
import tempfile
import unittest
from types import SimpleNamespace

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine import ext_evidence as E  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False

GUNDELIK = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"
AFET = "20261118T185400Z_full_fur_assembled_afet_4d6135eb"
OLD_GUNDELIK = "20261117T222714Z_full_fur_assembled_gundelik_4e82989f"


def gates(fail=None, drop=None):
    out = []
    for gid, *_ in E.GATES:
        if drop and gid in drop:
            continue
        g = {"gate_id": gid, "title": f"T {gid}", "passed": True, "failure_reasons": []}
        if fail and gid in fail:
            g.update(passed=False, failure_reasons=list(fail[gid]))
        out.append(g)
    return {"research_result_ready": not fail and not drop, "gates": out, "blocking_reasons": []}


def contract(run_id, run_kind, g, **extra):
    raw = {
        "schema": "paretiz.final_run_result/1.2", "run_id": run_id, "run_kind": run_kind, "created_utc": "2026-11-15T00:00:00+00:00",
        "engine": {"name": "paretiz_core", "version": "1.0.0"},
        "manifest": {"code_revision": {"head": "abcdef1234567890", "branch": "HEAD", "dirty_paretiz_core": True, "dirty_repo": False,
                                       "paretiz_core_sha256": {"a.py": "0" * 64}},
                     "environment": {"python": "3.13.1", "platform": "test", "hostname": "h", "cpu_count": 4, "packages": {"numpy": "2.3"}},
                     "inputs": {"adapter": "v2", "input_sha256": {"input_set": "f" * 64, "tf_candidates.parquet": "a" * 64, "tf_demand_nodes.parquet": "b" * 64}},
                     "seeds": [1, 2]},
        "nsga2": {"settings": {"pop_size": 10, "n_gen": 3}, "seeds": [{"seed": 1, "status": "completed", "n_evaluations": 30, "hv_curve": [0.1, 0.2, 0.25]},
                                                                      {"seed": 2, "status": "completed", "n_evaluations": 30, "hv_curve": [0.12, 0.21, 0.24]}]},
        "gates": g, "research_result_ready": g["research_result_ready"], "wall_seconds": 12.5,
        "evaluator_stats": {"evaluations": 60}, "determinism": {"identical": True},
        "mip_equivalence": {"passed": True, "mipeq_supplement": "C:\\Users\\someone\\projects\\study\\06_analysis_outputs\\final_runs\\x_mipeq.json"},
    }
    raw.update(extra)
    return raw


class Store:
    """Minimal FinalRunStore stand-in over a temporary published directory."""

    def __init__(self, root: Path):
        self.published_dir = root / "published"
        self.staging_dir = root / "staging"
        (self.published_dir / "final_runs").mkdir(parents=True)
        (self.staging_dir / "_superseded").mkdir(parents=True)
        self.runs = {}

    def add(self, raw, files=None, superseded=False):
        rid = raw["run_id"]
        d = self.published_dir / "final_runs" / rid
        d.mkdir(parents=True)
        body = json.dumps(raw).encode("utf-8")
        (d / "result_contract.json").write_bytes(body)
        listed = []
        for name, data in (files or {}).items():
            (d / name).write_bytes(data)
            listed.append({"path": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data), "role": "paretiz_core_evidence"})
        self.runs[rid] = {"contract_path": f"final_runs/{rid}/result_contract.json", "contract_sha256": hashlib.sha256(body).hexdigest(),
                          "files": listed, "source_dir": f"06_analysis_outputs/final_runs/{rid}", "status": "completed",
                          "research_result_ready_claimed": raw["research_result_ready"], "published_at": "2026-11-18T00:00:00+00:00"}
        if superseded:
            (self.staging_dir / "_superseded" / rid).mkdir()
        (self.published_dir / "manifest.json").write_text(json.dumps({"schema": "paretiz.published/1", "generated_at": None, "runs": self.runs}), encoding="utf-8")

    def manifest(self):
        return json.loads((self.published_dir / "manifest.json").read_text(encoding="utf-8"))

    def get(self, run_id):
        return SimpleNamespace(contract={"x": run_id}, contract_verified=True)


def fake_readiness(contract, contract_verified):
    return {"research_result_ready": contract["x"].endswith("asm"), "claimed_research_result_ready": True, "inconsistent_claim": False,
            "label_key": "ready.final", "reasons": []}


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.store = Store(root)
        hv_csv = b"seed,generation,hv,evaluations,feasibility_rate_cum\n1,1,0.1,10,1.0\n1,2,0.2,20,1.0\n2,1,nan,10,1.0\n2,2,0.3,20,1.0\n"
        cls.store.add(contract("R_base", "full_fur_base_gundelik", gates(fail={"evaluator_determinism": ["determinism re-evaluation not identical / not run"]},
                                                                         drop={"candidate_stability"})),
                      files={"manifest.json": b"{}", "hv_by_generation.csv": hv_csv})
        cls.store.add(contract("R_sens", "full_fur_sens_gundelik_budget_05", gates()))
        cls.store.add(contract("R_val", "validation_v4_gundelik_K26_X_UCQ", gates()), superseded=False)
        cls.store.add(contract("R_old", "validation_v2_X_UQ", gates()), superseded=True)
        cls.store.add(contract("R_asm", "full_fur_assembled_gundelik", gates(),
                               assembled_from={"base_run_id": "R_base", "regated_from": None},
                               stability={"sensitivity": {"budget": [{"scenario": "budget_05", "run_id": "R_sens"}]}},
                               validation_ekK={"version": "v4", "runs": [{"run_id": "R_val"}]},
                               quality_vs_exact={"validation_runs": [{"run_id": "R_val", "K": 26, "objectives": "UCQ", "merged": {"hv_ratio": 0.99}}]}),
                      files={"manifest.json": b"{\"m\": 1}"})
        cls.data = E.EvidenceData(cls.store, PLATFORM, readiness_fn=fake_readiness)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_gate_rows_verbatim_and_na(self):
        s = self.data.summary("R_base")
        by = {g["gate_id"]: g for g in s["gates"]}
        self.assertEqual(len(s["gates"]), 10)
        self.assertEqual(by["evaluator_determinism"]["status"], "fail")
        self.assertEqual(by["evaluator_determinism"]["messages"], ["determinism re-evaluation not identical / not run"])
        self.assertEqual(by["evaluator_determinism"]["title"], "T evaluator_determinism")
        self.assertEqual(by["candidate_stability"]["status"], "na")  # absent → not reported, never passed
        self.assertEqual(by["input_contract"]["status"], "pass")
        odd = E.gate_rows({"gates": {"gates": [{"gate_id": "input_contract", "passed": None}]}})
        self.assertEqual(odd[0]["status"], "na")

    def test_kinds_and_paths(self):
        self.assertEqual(E.kind_of("full_fur_assembled_afet", "x"), "assembled")
        self.assertEqual(E.kind_of("full_fur_base_afet", "x"), "base")
        self.assertEqual(E.kind_of("full_fur_sens_afet_tau_420", "x"), "sensitivity")
        self.assertEqual(E.kind_of("validation_v4_afet_K22", "x"), "validation")
        self.assertEqual(E.kind_of("pilot_konak", "x"), "pilot")
        self.assertEqual(E.rel_path("C:\\Users\\someone\\repo\\06_analysis_outputs\\final_runs\\a.json"), "06_analysis_outputs/final_runs/a.json")
        self.assertEqual(E.rel_path("/home/u/elsewhere/file.csv"), "file.csv")
        self.assertEqual(E.rel_path("plain text"), "plain text")
        card = self.data.card("R_asm")
        self.assertNotIn("Users", json.dumps(card))
        self.assertEqual(card["mip_equivalence"]["mipeq_supplement"], "06_analysis_outputs/final_runs/x_mipeq.json")

    def test_matrix_filter_tally_and_readiness(self):
        m = self.data.matrix()
        self.assertEqual(m["kind_counts"]["validation"], 2)
        self.assertEqual(m["rows"][0]["kind"], "assembled")
        self.assertEqual(m["tally"]["evaluator_determinism"], {"pass": 4, "fail": 1, "na": 0})
        self.assertEqual(m["tally"]["candidate_stability"], {"pass": 4, "fail": 0, "na": 1})
        asm = next(r for r in m["rows"] if r["run_id"] == "R_asm")
        self.assertTrue(asm["readiness"]["research_result_ready"])
        self.assertFalse(next(r for r in m["rows"] if r["run_id"] == "R_base")["readiness"]["research_result_ready"])
        only = self.data.matrix("validation", include_superseded=False)
        self.assertEqual([r["run_id"] for r in only["rows"]], ["R_val"])
        with self.assertRaises(E.EvidenceInvalid):
            self.data.matrix("nope")
        text = E.matrix_csv(m)
        self.assertTrue(text.startswith("\ufeffrun_id,run_kind,kind"))
        self.assertIn("determinism re-evaluation not identical / not run", text)
        self.assertEqual(len(text.strip().splitlines()), 1 + 5)

    def test_verify_matches_etl_rule_and_detects_tamper(self):
        from etl.publish import verify as etl_verify
        ours = self.data.verify("R_base")
        self.assertTrue(ours["ok"])
        ref = [r for r in etl_verify(self.store.published_dir) if r["run_id"] == "R_base"]
        self.assertEqual([(r["path"], r["ok"]) for r in ours["rows"]], [(r["path"], r["ok"]) for r in ref])
        target = self.store.published_dir / "final_runs" / "R_base" / "manifest.json"
        original = target.read_bytes()
        try:
            target.write_bytes(b"{\"tampered\": true}")
            bad = self.data.verify("R_base")
            self.assertFalse(bad["ok"])
            self.assertEqual(bad["n_mismatch"], 1)
        finally:
            target.write_bytes(original)
        with self.assertRaises(E.EvidenceNotFound):
            self.data.verify("nope")

    def test_superseded_and_readiness_not_frozen_and_missing_sha(self):
        """Regression: superseded/readiness were frozen under the contract digest; a manifest entry without
        contract_sha256 raised KeyError (500) in verify."""
        import os

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp))
            store.add(contract("R_x", "validation_v4_gundelik_K26_X_UCQ", gates()))
            state = {"ready": False}
            data = E.EvidenceData(store, PLATFORM, readiness_fn=lambda c, contract_verified: {
                "research_result_ready": state["ready"], "reasons": []})
            first = data.summary("R_x")
            self.assertFalse(first["superseded"])
            self.assertFalse(first["readiness"]["research_result_ready"])
            (store.staging_dir / "_superseded" / "R_x").mkdir()
            self.assertTrue(data.summary("R_x")["superseded"])
            state["ready"] = True
            mpath = store.published_dir / "manifest.json"
            st = mpath.stat()
            os.utime(mpath, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
            self.assertTrue(data.summary("R_x")["readiness"]["research_result_ready"])
            # manifest entry without contract_sha256 -> not verifiable, never KeyError
            del store.runs["R_x"]["contract_sha256"]
            mpath.write_text(json.dumps({"runs": store.runs}), encoding="utf-8")
            v = data.verify("R_x")
            self.assertFalse(v["ok"])
            self.assertFalse(v["verifiable"])
            self.assertEqual(v["n_unverifiable"], 1)
            self.assertFalse(v["rows"][0]["verifiable"])

    def test_hv_sources(self):
        own = self.data.hv("R_base")
        self.assertEqual(own["source"], "published_csv")
        s2 = next(s for s in own["series"] if s["seed"] == "2")
        self.assertEqual(s2["generation"], [2])  # nan row skipped, not zero-filled
        asm = self.data.hv("R_asm")
        self.assertEqual(asm["source"], "contract_hv_curve")
        self.assertEqual(asm["series"][0]["hv"], [0.1, 0.2, 0.25])

    def test_lineage(self):
        L = self.data.lineage()
        ids = {n["id"] for n in L["nodes"]}
        self.assertIn("run:R_asm", ids)
        self.assertIn("val:v4", ids)
        self.assertNotIn("val:v2", ids)  # superseded hidden by default
        self.assertIn(f"set:{'f' * 64}", ids)
        edges = {(e["from"], e["to"]) for e in L["edges"]}
        self.assertIn(("run:R_base", "run:R_asm"), edges)
        self.assertIn(("run:R_sens", "run:R_asm"), edges)
        self.assertIn(("val:v4", "run:R_asm"), edges)
        self.assertIn((f"file:tf_candidates.parquet:{'a' * 64}", f"set:{'f' * 64}"), edges)
        self.assertTrue(any(n["col"] == 4 for n in L["nodes"]))
        self.assertIn("v2", {n.get("group") for n in self.data.lineage(include_superseded=True)["nodes"]})


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = client.get("/api/v1/ext/evidence/matrix")
        cls.m = r.json() if r.status_code == 200 else {"rows": []}
        cls.rows = {row["run_id"]: row for row in cls.m["rows"]}

    def need(self, rid):
        if rid not in self.rows:
            self.skipTest(f"yayımlanmış koşu yok: {rid}")

    def test_status(self):
        r = client.get("/api/v1/ext/evidence/status").json()
        self.assertEqual(r["tool"], "evidence")
        self.assertEqual(len(r["gates"]), 10)

    def test_assembled_rows(self):
        for rid in (GUNDELIK, AFET):
            with self.subTest(rid=rid):
                self.need(rid)
                row = self.rows[rid]
                self.assertEqual(row["kind"], "assembled")
                self.assertEqual([g["status"] for g in row["gates"]], ["pass"] * 10)
                self.assertTrue(row["readiness"]["research_result_ready"])

    def test_failed_gates_verbatim_against_contract(self):
        self.need(OLD_GUNDELIK)
        store = client.app.state.ext_evidence.store
        entry = store.manifest()["runs"][OLD_GUNDELIK]
        raw = json.loads((Path(store.published_dir) / entry["contract_path"]).read_text(encoding="utf-8"))
        native = {g["gate_id"]: g for g in raw["gates"]["gates"]}
        for g in self.rows[OLD_GUNDELIK]["gates"]:
            self.assertEqual(g["status"] == "pass", native[g["gate_id"]]["passed"] is True)
            self.assertEqual(g["messages"], [str(m) for m in native[g["gate_id"]]["failure_reasons"]])
        self.assertIn("fail", {g["status"] for g in self.rows[OLD_GUNDELIK]["gates"]})
        self.assertFalse(self.rows[OLD_GUNDELIK]["readiness"]["research_result_ready"])

    def test_card_hv_verify_lineage(self):
        self.need(GUNDELIK)
        card = client.get("/api/v1/ext/evidence/run", params={"run_id": GUNDELIK}).json()
        self.assertNotIn("C:\\\\Users", json.dumps(card))
        self.assertTrue(card["code_revision"]["head"])
        hv = client.get("/api/v1/ext/evidence/hv", params={"run_id": GUNDELIK}).json()
        self.assertTrue(hv["series"])
        v = client.get("/api/v1/ext/evidence/verify", params={"run_id": GUNDELIK}).json()
        self.assertTrue(v["ok"], v)
        L = client.get("/api/v1/ext/evidence/lineage").json()
        self.assertIn(f"run:{GUNDELIK}", {n["id"] for n in L["nodes"]})
        self.assertIn("budget", L["consumers"]["assembled"])
        csv_text = client.get("/api/v1/ext/evidence/matrix.csv", params={"kind": "assembled"}).text
        self.assertIn(GUNDELIK, csv_text)

    def test_errors(self):
        self.assertEqual(client.get("/api/v1/ext/evidence/run", params={"run_id": "yok_boyle"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/evidence/verify", params={"run_id": "yok_boyle"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/evidence/hv", params={"run_id": "yok_boyle"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/evidence/matrix", params={"kind": "x"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/evidence/run").status_code, 422)


if __name__ == "__main__":
    unittest.main()
