"""District comparison (/api/v1/ext/districts/*): pure helpers + HTTP contracts on the published runs."""

from pathlib import Path
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.ext_districts import (INDICATOR_IDS, INDICATORS, cell, export_columns, group_sum, percentile_ranks,  # noqa: E402
                                  validate_mode)

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False

API = "/api/v1/ext/districts"
RUN = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"
TOL = 1e-3  # 0.1 %


def close(a, b, tol=TOL):
    return abs(a - b) <= tol * max(abs(b), 1.0)


class HelperTests(unittest.TestCase):
    def test_percentile_ranks(self):
        self.assertEqual(percentile_ranks([3.0, 1.0, 2.0]), [100.0, 0.0, 50.0])
        self.assertEqual(percentile_ranks([None, 5.0, None]), [None, 50.0, None])
        self.assertEqual(percentile_ranks([None, None]), [None, None])
        self.assertEqual(percentile_ranks([1.0, 1.0, 2.0]), [25.0, 25.0, 100.0])   # ties share the mean rank

    def test_cell_kinds(self):
        self.assertEqual(cell(1.0, 2.0, "ba"), {"before": 1.0, "after": 2.0, "delta": 1.0})
        self.assertEqual(cell(None, 2.0, "ba")["delta"], None)                   # never 0-filled
        self.assertEqual(cell(4.0, 9.0, "static"), {"before": 4.0, "after": 4.0, "delta": None})
        self.assertEqual(cell(4.0, 3.0, "pf"), {"before": None, "after": 3.0, "delta": None})

    def test_group_sum_and_modes(self):
        rows = [{"k": "A", "x": 1.0}, {"k": "A", "x": None}, {"k": "B", "x": 2.5}]
        self.assertEqual(group_sum(rows, "k", ("x",)), {"A": {"x": 1.0}, "B": {"x": 2.5}})
        self.assertEqual(validate_mode(None), "both")
        with self.assertRaises(ValueError):
            validate_mode("best")
        both = [c[0] for c in export_columns("both")]
        self.assertIn("park_m2_pc_delta", both)
        self.assertNotIn("n_interventions_before", both)
        self.assertNotIn("park_m2_pc_after", [c[0] for c in export_columns("before")])

    def test_indicator_wording(self):
        self.assertEqual(len(INDICATOR_IDS), len(set(INDICATOR_IDS)))
        for ind in INDICATORS:
            for lang in ("tr", "en"):
                text = ind[lang].lower()
                for word in ("en iyi", "optimal", "önerilen", "best", "recommended"):
                    self.assertNotIn(word, text)


# --------------------------------------------------------------------------- synthetic engines (no data files)
class EquityConflict(RuntimeError):
    """Same class name suffix as engine.ext_equity.EquityConflict: a permanent data condition."""


class _Run:
    def __init__(self, run_id):
        self.run_id = run_id
        self.entry = {"contract_sha256": "abc"}
        self.contract = {"pareto_front": {"solutions": [{"solution_id": "S0000"}, {"solution_id": "S0005"}]}}


class _Runs:
    def get(self, run_id):
        return _Run(run_id)


class _Standards:
    def __init__(self):
        self.calls = []

    def summary(self, mode, run_id=None, solution_id=None):
        self.calls.append((mode, run_id, solution_id))
        bump = 1.0 if run_id else 0.0
        rows = []
        for k in ("A", "B"):
            if mode == "daily":
                rows.append({"ilce_key": k, "pop": 100.0, "m2_per_person_before": 5.0, "m2_per_person_after": 5.0 + bump,
                             "walk_5m_share_before": 0.4, "walk_5m_share_after": 0.4 + bump / 10,
                             "walk_10m_share_before": 0.6, "walk_10m_share_after": 0.6 + bump / 10,
                             "park_area_m2_before": 500.0, "park_area_m2_after": 500.0 + 100 * bump})
            else:
                rows.append({"ilce_key": k, "pop": 100.0, "assembly_m2_per_person_before": 1.0, "assembly_m2_per_person_after": 1.0 + bump,
                             "assembly_m2_before": 100.0, "assembly_m2_after": 100.0 + 100 * bump})
        tot = {"pop": 200.0, "park_area_m2_before": 1000.0, "park_area_m2_after": 1000.0 + 200 * bump,
               "assembly_m2_before": 200.0, "assembly_m2_after": 200.0 + 200 * bump}
        return {"districts": rows, "fur_totals": tot, "portfolio": {"run_id": run_id} if run_id else None}


class _Equity:
    def summary(self, rid, sid):
        if sid != "S0000":
            raise EquityConflict(r"S0005 için tahsis dosyası yok: C:\Users\someone\runs\alloc\S0005.parquet")
        rows = [{"ilce_key": k, "share_before": 0.5, "share_after": 0.5, "pop": 100.0, "served_before": 50.0, "served_after": 50.0} for k in ("A", "B")]
        tot = {"served_share": 0.5, "persons": 200.0, "served": 100.0}
        return {"districts": rows, "totals": {"before": tot, "after": tot}, "files": {"before": "S0000", "after": "S0000"},
                "join": {"before": {"match_rate_rows": 1.0}, "after": {"match_rate_rows": 1.0}}}


class CrowdingConflict(RuntimeError):
    pass


class _Crowding:
    def evaluate(self, rid, sid):
        if sid:
            raise CrowdingConflict(r"tahsis yok D:\data\x.parquet")
        return {"mahalle": [{"ilce": k, "pop": 100.0, "in_full_before": 20.0, "in_full_after": 20.0} for k in ("A", "B")],
                "model": {"role": "afet"}, "totals_before": {"assigned_in_full_parks": 40.0}, "totals_after": {"assigned_in_full_parks": 40.0}}


class _Feasible:
    def portfolio(self, rid, sid):
        return {"districts": [{"ilce_key": "A", "n": 2, "share_cost_of_portfolio": 1.0, "cost": 3.0}],
                "totals": {"n_candidates": 2, "cost_total": 3.0, "candidate_ids_missing": []}, "cost_model": None,
                "constraint_audit": {"passed": True}}


class _Robust:
    def matrix(self, mode, threshold):
        return {"candidates": [{"district": "A", "class": "kararli"}], "threshold": threshold, "assembled_run_id": "x",
                "counts": {"total": 1}, "classification_scenarios": []}


def _data(engines):
    from engine.ext_districts import DistrictsData

    return DistrictsData(lambda name: engines.get(name), _Runs())


class SyntheticBuildTests(unittest.TestCase):
    RUN_AFET = "20990101T000000Z_full_fur_assembled_afet_deadbeef"
    RUN_GUN = "20990101T000000Z_full_fur_assembled_gundelik_deadbeef"

    def engines(self, **drop):
        out = {"ext_standards": _Standards(), "ext_equity": _Equity(), "ext_crowding": _Crowding(),
               "ext_feasible": _Feasible(), "ext_robust": _Robust()}
        for k in drop:
            out.pop(k)
        return out

    def test_portfolio_only_changes_its_own_mode(self):
        # afet portfolio: emergency summary gets the run, daily does not; daily "after" stays None with a note
        eng = self.engines()
        res = _data(eng).table(self.RUN_AFET, "S0005")
        calls = eng["ext_standards"].calls
        self.assertIn(("daily", None, None), calls)
        self.assertIn(("emergency", self.RUN_AFET, "S0005"), calls)
        self.assertNotIn(("daily", self.RUN_AFET, "S0005"), calls)
        row = res["districts"][0]["values"]
        for k in ("park_m2_pc", "walk5", "walk10"):
            self.assertIsNotNone(row[k]["before"], k)
            self.assertIsNone(row[k]["after"], k)
            self.assertIsNone(row[k]["delta"], k)
        self.assertEqual(row["assembly_m2_pc"]["after"], 2.0)
        self.assertEqual(res["not_this_run_mode"], "daily")
        self.assertIsNone(res["fur"]["park_m2_pc_after"])
        note = [n for n in res["notes"] if n["source"] == "standards"]
        self.assertTrue(note and "bu koşunun kipi değil" in note[0]["tr"] and "not this run's mode" in note[0]["en"])
        # gündelik portfolio: the AFAD assembly area keeps "after" = None
        eng = self.engines()
        res = _data(eng).table(self.RUN_GUN, "S0005")
        self.assertIn(("emergency", None, None), eng["ext_standards"].calls)
        row = res["districts"][0]["values"]
        self.assertIsNone(row["assembly_m2_pc"]["after"])
        self.assertEqual(row["park_m2_pc"]["after"], 6.0)
        self.assertIsNone(res["districts"][0]["sums"]["assembly_m2_after"])
        # status quo (no solution): both modes read without a run, after = before, no mode note
        eng = self.engines()
        res = _data(eng).table(self.RUN_AFET, None)
        self.assertEqual(res["districts"][0]["values"]["park_m2_pc"]["after"], 5.0)
        self.assertFalse([n for n in res["notes"] if n["source"] == "standards"])

    def test_no_allocation_keeps_status_quo_before(self):
        res = _data(self.engines()).table(self.RUN_AFET, "S0005")
        row = res["districts"][0]["values"]
        self.assertEqual(row["served_share"]["before"], 0.5)     # from S0000
        self.assertIsNone(row["served_share"]["after"])          # Veri yok, never 0
        self.assertEqual(row["full_share"]["before"], 0.2)
        self.assertIsNone(row["full_share"]["after"])
        self.assertFalse(res["sources"]["equity"]["after_available"])
        self.assertEqual(res["fur"]["served_share_before"], 0.5)
        self.assertIsNone(res["fur"]["served_share_after"])
        self.assertIsNone(res["districts"][0]["sums"]["served_after"])

    def test_notes_are_scrubbed(self):
        res = _data(self.engines()).table(self.RUN_AFET, "S0005")
        text = repr(res["notes"])
        self.assertNotRegex(text, r"[A-Za-z]:[\\/]")
        self.assertIn("[yerel yol]", text)

    def test_transient_failures_are_not_cached(self):
        eng = self.engines(ext_robust=True)          # module not loaded: transient
        data = _data(eng)
        first = data.table(self.RUN_AFET, "S0005")
        self.assertTrue(any(n.get("transient") for n in first["notes"]))
        self.assertFalse(data._cache)
        eng["ext_robust"] = _Robust()                # module arrives: the next call rebuilds
        second = data.table(self.RUN_AFET, "S0005")
        self.assertTrue(second["sources"]["robust"]["available"])
        self.assertFalse(any(n.get("transient") for n in second["notes"]))
        self.assertEqual(len(data._cache), 1)        # permanent "no allocation" notes are cacheable
        self.assertIs(data.table(self.RUN_AFET, "S0005"), second)


class StaticJsTests(unittest.TestCase):
    def test_fur_cell_renders_no_data(self):
        src = (PLATFORM / "static" / "ext" / "districts.js").read_text(encoding="utf-8")
        body = src[src.index("const furCell"):src.index("const foot")]
        self.assertIn("nd()", body)
        self.assertNotIn('? "" :', body)


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "fastapi TestClient not available")
class RouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        status = client.get(f"{API}/status")
        assert status.status_code == 200, status.text
        cls.status = status.json()
        sols = client.get(f"{API}/solutions", params={"run_id": RUN})
        assert sols.status_code == 200, sols.text
        cls.sid = next(s["solution_id"] for s in sols.json()["solutions"] if s["n_selected"] >= 20)
        cls.sq = client.get(f"{API}/table").json()
        cls.run_sq = client.get(f"{API}/table", params={"run_id": RUN}).json()
        res = client.get(f"{API}/table", params={"run_id": RUN, "solution_id": cls.sid})
        assert res.status_code == 200, res.text
        cls.pf = res.json()

    def test_status(self):
        self.assertTrue(all(self.status["sources"].values()), self.status["sources"])
        self.assertIn(RUN, [r["run_id"] for r in self.status["runs"]])
        self.assertEqual(self.status["provenance"]["status"], "exploratory")

    def test_eleven_rows_alphabetical(self):
        for res in (self.sq, self.run_sq, self.pf):
            keys = [r["ilce_key"] for r in res["districts"]]
            self.assertEqual(len(keys), 11)
            self.assertEqual(keys, sorted(keys))
            self.assertEqual(set(res["districts"][0]["values"]), set(INDICATOR_IDS))
        names = {r["ilce_key"]: r["ilce_ad"] for r in self.pf["districts"]}
        self.assertEqual(names["CIGLI"], "Çiğli")
        self.assertEqual(names["KARSIYAKA"], "Karşıyaka")

    def test_sums_match_fur_totals(self):
        rows, fur, src = self.pf["districts"], self.pf["fur"], self.pf["sources"]
        s = lambda k: sum(r["sums"][k] for r in rows)  # noqa: E731
        self.assertTrue(close(s("pop"), fur["pop"]))
        self.assertTrue(close(s("park_area_m2_before"), fur["park_area_m2_before"]))
        self.assertTrue(close(s("park_area_m2_after"), fur["park_area_m2_after"]))
        self.assertTrue(close(s("assembly_m2_before"), fur["assembly_m2_before"]))
        # gündelik run: the AFAD assembly area is not this run's mode, its "after" stays None everywhere
        self.assertTrue(all(r["sums"]["assembly_m2_after"] is None for r in rows))
        self.assertIsNone(fur["assembly_m2_after"])
        self.assertTrue(all(r["values"]["assembly_m2_pc"]["after"] is None for r in rows))
        self.assertEqual(self.pf["not_this_run_mode"], "emergency")
        self.assertTrue(close(s("model_pop"), src["equity"]["totals_before"]["persons"]))
        self.assertTrue(close(s("served_before"), src["equity"]["totals_before"]["served"]))
        self.assertTrue(close(s("served_after"), src["equity"]["totals_after"]["served"]))
        self.assertTrue(close(s("in_full_before"), src["crowding"]["in_full_before"]))
        self.assertTrue(close(s("in_full_after"), src["crowding"]["in_full_after"]))
        self.assertTrue(close(s("cost"), src["feasible"]["cost_total"]))
        n = sum(r["values"]["n_interventions"]["after"] for r in rows)
        self.assertEqual(n + src["feasible"]["outside_districts"], src["feasible"]["n_candidates"])
        self.assertTrue(close(sum(r["values"]["cost_share"]["after"] for r in rows), 1.0))
        impl = sum(r["values"][f"impl_{c}"]["after"] for r in rows for c in ("review", "process", "verify", "public"))
        self.assertLessEqual(impl, n)
        robust = sum(r["values"][f"robust_{c}"]["before"] for r in rows for c in ("kararli", "kosullu", "nadir"))
        self.assertLessEqual(robust, src["robust"]["counts"]["total"])
        self.assertGreater(robust, 0.99 * src["robust"]["counts"]["total"])
        # per-capita values are the district ratios of the summed quantities
        for r in rows:
            v = r["values"]["park_m2_pc"]
            self.assertTrue(close(v["after"], r["sums"]["park_area_m2_after"] / r["sums"]["pop"]))

    def test_status_quo_nulls(self):
        row = self.sq["districts"][0]["values"]
        self.assertIsNotNone(row["park_m2_pc"]["before"])
        for k in ("served_share", "full_share"):          # no run: model columns are Veri yok, not 0
            self.assertIsNone(row[k]["before"])
            self.assertIsNone(row[k]["after"])
        for k in ("n_interventions", "cost_share", "impl_review"):
            self.assertIsNone(row[k]["after"])
        self.assertTrue(self.sq["notes"])
        r2 = self.run_sq["districts"][0]["values"]
        self.assertIsNotNone(r2["served_share"]["before"])
        self.assertEqual(r2["served_share"]["before"], r2["served_share"]["after"])
        self.assertIsNone(r2["n_interventions"]["after"])

    def test_portfolio_delta_and_percentiles(self):
        rows = self.pf["districts"]
        self.assertTrue(any((r["values"]["served_share"]["delta"] or 0) != 0 for r in rows))
        pct = [r["values"]["park_m2_pc"]["pct_after"] for r in rows]
        self.assertEqual((min(pct), max(pct)), (0.0, 100.0))
        self.assertEqual(self.pf["provenance"]["status"], "exploratory")

    def test_solution_without_allocation(self):
        sols = client.get(f"/api/v1/ext/feasible/solutions", params={"run_id": RUN}).json()["solutions"]
        alloc = {s["solution_id"] for s in client.get(f"{API}/solutions", params={"run_id": RUN}).json()["solutions"]}
        sid = next(s["solution_id"] for s in sols if s["solution_id"] not in alloc and s["n_selected"] > 0)
        res = client.get(f"{API}/table", params={"run_id": RUN, "solution_id": sid})
        self.assertEqual(res.status_code, 200)
        row = res.json()["districts"][0]["values"]
        self.assertIsNone(row["served_share"]["after"])
        self.assertIsNotNone(row["served_share"]["before"])   # S0000 fallback keeps the status quo
        self.assertIsNotNone(row["full_share"]["before"])
        self.assertIsNone(row["full_share"]["after"])
        self.assertIsNotNone(row["n_interventions"]["after"])

    def test_errors(self):
        self.assertEqual(client.get(f"{API}/table", params={"run_id": "nope"}).status_code, 404)
        self.assertEqual(client.get(f"{API}/table", params={"run_id": RUN, "solution_id": "S9999999"}).status_code, 404)
        self.assertEqual(client.get(f"{API}/table", params={"solution_id": "S0001"}).status_code, 422)
        self.assertEqual(client.get(f"{API}/table", params={"mode": "best"}).status_code, 422)
        self.assertEqual(client.get(f"{API}/solutions").status_code, 422)
        self.assertEqual(client.get(f"{API}/solutions", params={"run_id": "nope"}).status_code, 404)
        self.assertEqual(client.get(f"{API}/table.csv", params={"run_id": "nope"}).status_code, 404)

    def test_geojson(self):
        res = client.get(f"{API}/geojson")
        self.assertEqual(res.status_code, 200)
        fc = res.json()
        self.assertEqual(len(fc["features"]), 11)
        self.assertEqual(fc["dissolve"]["crs"], "EPSG:5253")
        f = fc["features"][0]
        self.assertIn(f["geometry"]["type"], ("Polygon", "MultiPolygon"))
        lon, lat = f["properties"]["label_lon"], f["properties"]["label_lat"]
        self.assertTrue(26.5 < lon < 27.5 and 38.2 < lat < 38.7)
        self.assertGreater(sum(x["properties"]["area_km2"] for x in fc["features"]), 100)

    def test_exports(self):
        res = client.get(f"{API}/table.csv", params={"run_id": RUN, "solution_id": self.sid, "mode": "after"})
        self.assertEqual(res.status_code, 200)
        lines = res.text.lstrip("﻿").splitlines()
        self.assertTrue(lines[0].startswith("#"))
        header = lines[1].split(",")
        self.assertIn("served_share_after", header)
        self.assertNotIn("served_share_before", header)
        self.assertEqual(len(lines), 13)
        sq = client.get(f"{API}/table.csv").text.lstrip("﻿").splitlines()
        h = sq[1].split(",")
        cells = sq[2].split(",")
        self.assertEqual(cells[h.index("served_share_before")], "")   # Veri yok = empty, never 0
        try:
            import openpyxl  # noqa: F401
        except ImportError:
            return
        x = client.get(f"{API}/table.xlsx", params={"run_id": RUN, "solution_id": self.sid})
        self.assertEqual(x.status_code, 200)
        self.assertEqual(x.content[:2], b"PK")


if __name__ == "__main__":
    unittest.main()
