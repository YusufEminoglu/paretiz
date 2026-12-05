"""Implementability extension (/api/v1/ext/feasible/*): rules on synthetic rows + HTTP contracts on real runs."""

from pathlib import Path
import io
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine import ext_feasible as fz  # noqa: E402

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    app = create_app()
    client = TestClient(app)
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False

RUN = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"
BANNED = ("infeasible", "uygulanamaz", "optimal", "en iyi", "önerilen", "recommended")


def item(**kw):
    base = {"candidate_id": "C", "audit_class": "model_eligible", "ownership_class": "public_evidence", "flags": [],
            "implementation_instrument": "kamu_tasinmazi_tahsis", "area_m2": 100.0, "acquisition_area_share": 0.0,
            "cost_total": 10.0, "cost_acq": 0.0, "kind": "create"}
    base.update(kw)
    return base


class RuleTests(unittest.TestCase):
    def test_class_order(self):
        self.assertEqual(fz.classify("model_eligible", "public_evidence", "kamu_tasinmazi_tahsis", [])[0], "public")
        self.assertEqual(fz.classify("model_eligible", "unregistered_or_public_likely", "kamu_tasinmazi_tahsis", [])[0], "verify")
        self.assertEqual(fz.classify("model_eligible", "acquisition_likely", "imar_programi_kamulastirma_md10", [])[0], "process")
        self.assertEqual(fz.classify("model_eligible", "public_evidence", "duzenleme_ortakligi_md18", [])[0], "process")
        # review wins over process; reasons keep every piece of evidence
        cls, reasons = fz.classify("conditional_review", "acquisition_likely", "plan_degisikligi_gerekli", ["fault_100m"])
        self.assertEqual(cls, "review")
        self.assertEqual(set(reasons), {"audit:conditional_review", "flag:fault_100m", "own:acquisition_likely",
                                        "instr:plan_degisikligi_gerekli"})
        self.assertEqual(fz.classify(None, None, None, []), (None, ["no_data"]))

    def test_flags(self):
        self.assertEqual(fz.candidate_flags({"scen_soft_soil_ZE": True, "scen_coastal_band": 2}), ["soft_soil_ze", "coastal_band_2"])
        self.assertEqual(fz.candidate_flags({"scen_coastal_band": None}), [])

    def test_breakdown_shares_and_missing_group(self):
        items = [item(ownership_class="public_evidence", cost_total=30.0), item(ownership_class="acquisition_likely", cost_total=70.0),
                 item(ownership_class=None, cost_total=None)]
        rows = {r["value"]: r for r in fz.breakdown(items, "ownership_class", 100.0)}
        self.assertAlmostEqual(rows["acquisition_likely"]["share_cost"], 0.7)
        self.assertAlmostEqual(rows["public_evidence"]["share_n"], 1 / 3)
        self.assertIn("veri_yok", rows)              # missing values are a group, never dropped
        self.assertIsNone(rows["veri_yok"]["cost"])  # and never a zero cost

    def test_portfolio_metrics(self):
        items = [item(ownership_class="acquisition_likely", cost_total=60.0, cost_acq=30.0, area_m2=200.0, acquisition_area_share=0.5),
                 item(cost_total=40.0, cost_acq=0.0, area_m2=200.0, acquisition_area_share=0.0, audit_class="conditional_review",
                      flags=["liquefaction"])]
        m = fz.portfolio_metrics(items)
        self.assertAlmostEqual(m["share_cost_acquisition"], 0.3)
        self.assertAlmostEqual(m["share_area_acquisition"], 0.25)
        self.assertAlmostEqual(m["share_n_process_ownership"], 0.5)
        self.assertAlmostEqual(m["share_n_review"], 0.5)
        self.assertAlmostEqual(m["share_n_flagged"], 0.5)
        empty = fz.portfolio_metrics([])
        self.assertIsNone(empty["share_cost_acquisition"])
        self.assertIsNone(empty["cost_total"])

    def test_compare_to_front(self):
        c = fz.compare_to_front(0.4, [0.1, 0.2, 0.25, 0.3, None])
        self.assertAlmostEqual(c["front_median"], 0.225)
        self.assertEqual(c["share_at_or_below"], 1.0)
        self.assertEqual(c["front_n"], 4)
        none = fz.compare_to_front(None, [])
        self.assertIsNone(none["front_median"])

    def test_risk_exports(self):
        rows = [item(candidate_id="X1", impl_class="process", reasons=["own:acquisition_likely"], ilce_key="BUCA", cost_total=None)]
        text = fz.risk_csv(rows).lstrip("﻿").splitlines()
        self.assertEqual(text[0].split(",")[0], "candidate_id")
        self.assertIn("own:acquisition_likely", text[1])
        self.assertIn(",,", text[1])  # missing cost stays empty, not 0
        body = fz.risk_xlsx(rows, [("run_id", "R")])
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(body))
        self.assertEqual(wb.sheetnames, ["inceleme_listesi", "koken"])
        self.assertEqual(wb["inceleme_listesi"]["A2"].value, "X1")


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class FeasibleApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        st = client.get("/api/v1/ext/feasible/status")
        if st.status_code != 200 or RUN not in {r["run_id"] for r in st.json()["runs"]}:
            raise unittest.SkipTest("birleştirilmiş gündelik koşu yok")
        cls.status = st.json()
        sols = client.get("/api/v1/ext/feasible/solutions", params={"run_id": RUN}).json()["solutions"]
        cls.sid = next(s["solution_id"] for s in sols if s["n_selected"] > 20)

    def test_status_and_provenance(self):
        self.assertEqual(self.status["provenance"]["status"], "exploratory")
        self.assertEqual(self.status["classes"], ["review", "process", "verify", "public"])

    def test_portfolio_payload(self):
        res = client.get("/api/v1/ext/feasible/portfolio", params={"run_id": RUN, "solution_id": self.sid})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["provenance"]["status"], "exploratory")
        self.assertEqual(body["totals"]["candidate_ids_missing"], [])
        n = body["totals"]["n_candidates"]
        self.assertGreater(n, 20)
        self.assertEqual(sum(r["n"] for r in body["by_class"]), n)
        self.assertAlmostEqual(sum(r["share_cost"] for r in body["by_ownership"]), 1.0, places=6)
        self.assertTrue(body["cost_model"]["from_contract"])
        self.assertIn("passed", body["constraint_audit"])
        self.assertEqual(len(body["map"]["features"]), n)
        self.assertTrue(all(i["impl_class"] != "public" for i in body["risk_list"]))
        fc = body["front_comparison"]["share_n_process_ownership"]
        self.assertGreater(fc["front_n"], 1000)
        self.assertIsNotNone(fc["front_median"])
        self.assertEqual(sum(d["n"] for d in body["districts"]), n)
        low = res.text.lower()
        for word in BANNED:
            self.assertNotIn(word, low)

    def test_front_endpoint(self):
        res = client.get("/api/v1/ext/feasible/front", params={"run_id": RUN})
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertNotIn("values", body)
        self.assertGreater(body["solutions_with_candidates"], 1000)

    def test_risk_downloads(self):
        params = {"run_id": RUN, "solution_id": self.sid}
        csv = client.get("/api/v1/ext/feasible/risk.csv", params=params)
        self.assertEqual(csv.status_code, 200)
        self.assertTrue(csv.text.lstrip("﻿").startswith("candidate_id,kind"))
        xlsx = client.get("/api/v1/ext/feasible/risk.xlsx", params=params)
        self.assertEqual(xlsx.status_code, 200)
        self.assertEqual(xlsx.content[:2], b"PK")

    def test_errors(self):
        self.assertEqual(client.get("/api/v1/ext/feasible/portfolio", params={"run_id": "nope", "solution_id": "S0000"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/feasible/portfolio", params={"run_id": RUN, "solution_id": "S99999"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/feasible/portfolio", params={"run_id": RUN}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
