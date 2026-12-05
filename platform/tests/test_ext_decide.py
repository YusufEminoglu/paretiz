"""Decision Room (Karar Odası) — engine unit tests on a synthetic front + HTTP contracts (/api/v1/ext/decide/*).

The decision log is always redirected to a temporary directory (PARETIZ_DECISION_LOG
and app.state.ext_decide_log_path); the real .local/decisions.json is never touched.
"""

from pathlib import Path
import json
import math
import os
import sys
import tempfile
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

import numpy as np  # noqa: E402

from engine import ext_decide as D  # noqa: E402

_TMP = tempfile.TemporaryDirectory(prefix="paretiz_decide_test_")
_OLD_ENV = os.environ.get(D.LOG_ENV)
_OLD_SESS_ENV = os.environ.get(D.SESSION_ENV)
os.environ[D.LOG_ENV] = str(Path(_TMP.name) / "decisions_http.json")
os.environ[D.SESSION_ENV] = str(Path(_TMP.name) / "sessions_http.json")

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    _app = create_app()
    _app.state.ext_decide_log_path = Path(_TMP.name) / "decisions_http.json"
    _app.state.ext_decide_sessions_path = Path(_TMP.name) / "sessions_http.json"
    client = TestClient(_app)
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    TEST_CLIENT_AVAILABLE = False

GUNDELIK = "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d"
AFET = "20261118T185400Z_full_fur_assembled_afet_4d6135eb"


def tearDownModule():
    for key, old in ((D.LOG_ENV, _OLD_ENV), (D.SESSION_ENV, _OLD_SESS_ENV)):
        if old is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = old
    _TMP.cleanup()


def synthetic_contract(senses=("max", "min", "min")):
    """Five nondominated points; U is maximised to check sense handling, C and Q minimised."""
    pts = {
        "S1": (10.0, 100.0, 1.0),
        "S2": (20.0, 120.0, 2.0),
        "S3": (30.0, 150.0, 4.0),
        "S4": (40.0, 200.0, 8.0),
        "S5": (50.0, 300.0, 16.0),
    }
    keys = ("U", "C", "Q")
    sols = []
    for sid, vals in pts.items():
        n = int(sid[1:])
        inter = [{"candidate_id": f"CRE{n:05d}", "kind": "create"}] + [{"candidate_id": f"UPG{n:05d}", "kind": "upgrade"}] * (n % 2)
        sols.append({"solution_id": sid, "feasible": True, "objective_values": dict(zip(keys, vals)), "selected_interventions": inter})
    sols.append({"solution_id": "SX", "feasible": True, "objective_values": {"U": None, "C": 1.0, "Q": 1.0}, "selected_interventions": []})
    return {
        "objectives": [{"key": k, "name": k, "unit": u, "direction": s} for k, u, s in zip(keys, ("persons", "seconds", "relative"), senses)],
        "pareto_front": {"solutions": sols},
    }


class FrontTests(unittest.TestCase):
    def setUp(self):
        self.f = D.front_from_contract(synthetic_contract(), "SYN")

    def test_missing_values_excluded_not_zero_filled(self):
        self.assertEqual(self.f.n, 5)
        self.assertEqual(self.f.excluded, ["SX"])

    def test_normalisation_sense_aware(self):
        u, c, q = 0, 1, 2
        self.assertEqual(self.f.ideal[u], 50.0)  # maximised: ideal is the largest
        self.assertEqual(self.f.nadir[u], 10.0)
        self.assertAlmostEqual(self.f.norm[self.f.index["S5"], u], 0.0)
        self.assertAlmostEqual(self.f.norm[self.f.index["S1"], u], 1.0)
        self.assertAlmostEqual(self.f.norm[self.f.index["S1"], c], 0.0)
        self.assertAlmostEqual(self.f.norm[self.f.index["S5"], q], 1.0)
        self.assertTrue(np.all((self.f.norm >= 0) & (self.f.norm <= 1)))

    def test_unknown_sense_refused(self):
        with self.assertRaises(D.DecideError):
            D.front_from_contract(synthetic_contract(senses=("up", "min", "min")), "SYN")

    def test_counts(self):
        rec = self.f.record(self.f.index["S3"])
        self.assertEqual((rec["n_create"], rec["n_upgrade"]), (1, 1))


class NavigateTests(unittest.TestCase):
    def setUp(self):
        self.f = D.front_from_contract(synthetic_contract(), "SYN")

    def test_asf_picks_expected_point(self):
        asp = D.parse_levels(self.f, {"U": 30, "C": 150, "Q": 4})
        res = D.navigate(self.f, asp, k=2)
        self.assertEqual(res["solution"]["solution_id"], "S3")
        self.assertTrue(res["all_met"])
        self.assertEqual(len(res["alternatives"]), 2)
        self.assertNotIn("S3", [a["solution_id"] for a in res["alternatives"]])
        self.assertEqual(res["label_key"], "decide.nav.closest")

    def test_asf_extreme_aspiration(self):
        res = D.navigate(self.f, D.parse_levels(self.f, {"U": 50}), k=0)
        self.assertEqual(res["solution"]["solution_id"], "S5")
        res = D.navigate(self.f, D.parse_levels(self.f, {"Q": 1}), k=0)
        self.assertEqual(res["solution"]["solution_id"], "S1")

    def test_aspirations_met_flags(self):
        res = D.navigate(self.f, D.parse_levels(self.f, {"U": 45, "Q": 3}), k=0)
        met = res["solution"]["aspirations_met"]
        self.assertFalse(met["U"] and met["Q"])  # unattainable jointly on this front
        self.assertEqual(res["n_meeting_all"], 0)

    def test_input_validation(self):
        with self.assertRaises(D.DecideError):
            D.parse_levels(self.f, {"Z": 1})
        with self.assertRaises(D.DecideError):
            D.parse_levels(self.f, {"U": float("nan")})
        with self.assertRaises(D.DecideError):
            D.parse_levels(self.f, {})
        with self.assertRaises(D.DecideError):
            D.parse_levels(self.f, {"U": "abc"})


class BoundsTradeoffTests(unittest.TestCase):
    def setUp(self):
        self.f = D.front_from_contract(synthetic_contract(), "SYN")

    def test_bounds(self):
        res = D.bounds_filter(self.f, D.parse_bounds(self.f, {"U": {"min": 20}, "Q": {"max": 8}}))
        self.assertEqual(res["survivor_ids"], ["S2", "S3", "S4"])
        self.assertEqual(res["n_survivors"], 3)
        with self.assertRaises(D.DecideError):
            D.parse_bounds(self.f, {"U": {"min": 5, "max": 1}})
        with self.assertRaises(D.DecideError):
            D.parse_bounds(self.f, {"U": {"lo": 5}})

    def test_tradeoff_sign_and_units(self):
        res = D.tradeoffs(self.f, "S3", k=2)
        ids = {n["solution_id"] for n in res["neighbours"]}
        self.assertEqual(ids, {"S2", "S4"})
        s4 = next(n for n in res["neighbours"] if n["solution_id"] == "S4")
        self.assertAlmostEqual(s4["delta"]["U"], 10.0)
        self.assertAlmostEqual(s4["delta"]["Q"], 4.0)
        self.assertGreater(s4["improvement"]["U"], 0)   # U maximised: +10 is a gain
        self.assertLess(s4["improvement"]["Q"], 0)      # Q minimised: +4 is a loss
        ex = next(e for e in s4["exchanges"] if e["gain"] == "U" and e["give"] == "Q")
        self.assertAlmostEqual(ex["rate"], 2.5)          # 2.5 persons per unit of cost proxy
        self.assertEqual((ex["gain_unit"], ex["give_unit"]), ("persons", "relative"))
        rate = next(r for r in s4["rates"] if r["num"] == "U" and r["den"] == "Q")
        self.assertAlmostEqual(rate["value"], 2.5)
        with self.assertRaises(D.SolutionNotFound):
            D.tradeoffs(self.f, "NOPE")


class GroupTests(unittest.TestCase):
    def setUp(self):
        self.f = D.front_from_contract(synthetic_contract(), "SYN")

    def test_consensus_nonempty(self):
        res = D.group(self.f, [{"name": "A", "bounds": {"Q": {"max": 8}}}, {"name": "B", "aspirations": {"U": 30}}])
        self.assertFalse(res["consensus_empty"])
        self.assertEqual(res["consensus_ids"], ["S3", "S4"])
        counts = dict(zip(res["acceptance_counts"]["ids"], res["acceptance_counts"]["counts"]))
        self.assertEqual(counts["S1"], 1)
        self.assertEqual(counts["S5"], 1)

    def test_consensus_empty_lists_most_accepted(self):
        res = D.group(self.f, [
            {"name": "Maliyet", "bounds": {"Q": {"max": 2}}},
            {"name": "Kapsama", "aspirations": {"U": 40}},
            {"name": "Erişim", "bounds": {"C": {"max": 150}}},
        ])
        self.assertTrue(res["consensus_empty"])
        self.assertEqual(res["consensus_ids"], [])
        self.assertEqual(res["max_acceptance"], 2)
        self.assertEqual({r["solution_id"] for r in res["most_accepted"]}, {"S1", "S2"})
        self.assertEqual(sum(h["n_solutions"] for h in res["acceptance_histogram"]), self.f.n)

    def test_group_validation(self):
        with self.assertRaises(D.DecideError):
            D.group(self.f, [])
        with self.assertRaises(D.DecideError):
            D.group(self.f, [{"name": f"P{i}", "bounds": {"Q": {"max": 9}}} for i in range(6)])
        with self.assertRaises(D.DecideError):
            D.group(self.f, [{"name": "A"}])
        with self.assertRaises(D.DecideError):
            D.group(self.f, [{"name": "A", "bounds": {"Q": {"max": 9}}}, {"name": "A", "bounds": {"Q": {"max": 9}}}])


class WeightRobustnessTests(unittest.TestCase):
    def setUp(self):
        self.f = D.front_from_contract(synthetic_contract(), "SYN")

    def test_deterministic_and_sums(self):
        a = D.weight_robustness(self.f, 5.0)
        b = D.weight_robustness(self.f, 5.0)
        self.assertEqual(a["rows"], b["rows"])
        self.assertAlmostEqual(a["p_top1_sum"], 1.0, places=12)
        self.assertEqual(a["n_draws"], D.MC_DRAWS)
        self.assertEqual(a["k"], 5)  # k capped at the front size
        self.assertTrue(all(abs(r["p_topk"] - 1.0) < 1e-12 for r in a["rows"]))
        c = D.weight_robustness(self.f, 5.0, seed=7)
        self.assertNotEqual([r["p_top1"] for r in a["rows"]], [r["p_top1"] for r in c["rows"]])

    def test_weight_bounds_shift_mass(self):
        wb = D.parse_bounds(self.f, {"U": {"min": 0.8}})
        res = D.weight_robustness(self.f, 1.0, wb)
        self.assertGreaterEqual(res["weights_mean"]["U"], 0.8)
        top = res["rows"][0]
        self.assertEqual(top["solution_id"], "S5")  # almost all weight on maximised U
        with self.assertRaises(D.DecideError):
            D.weight_robustness(self.f, 1.0, D.parse_bounds(self.f, {"U": {"min": 0.7}, "Q": {"min": 0.7}}))
        with self.assertRaises(D.DecideError):
            D.weight_robustness(self.f, 3.0)
        for bad in (-1, 2 ** 63, 1.5, True):
            with self.assertRaises(D.DecideError):
                D.weight_robustness(self.f, 1.0, seed=bad)

    def test_larger_front_topk(self):
        rng = np.random.default_rng(1)
        x = np.sort(rng.random(40))
        sols = [{"solution_id": f"S{i:03d}", "objective_values": {"A": float(v), "B": float(1 - v ** 0.5)}, "selected_interventions": []} for i, v in enumerate(x)]
        f = D.front_from_contract({"objectives": [{"key": "A", "direction": "min"}, {"key": "B", "direction": "min"}],
                                   "pareto_front": {"solutions": sols}}, "SYN2")
        res = D.weight_robustness(f, 1.0)
        self.assertEqual(res["k"], 10)
        self.assertEqual(len(res["rows"]), 20)
        p = [r["p_topk"] for r in res["rows"]]
        self.assertEqual(p, sorted(p, reverse=True))
        self.assertAlmostEqual(res["p_top1_sum"], 1.0, places=12)


class SimilarTests(unittest.TestCase):
    def setUp(self):
        sols = [
            {"solution_id": "A", "objective_values": {"U": 1.0, "Q": 3.0}, "selected_interventions": [{"candidate_id": c, "kind": "create"} for c in ("C1", "C2", "C3")]},
            {"solution_id": "B", "objective_values": {"U": 2.0, "Q": 2.0}, "selected_interventions": [{"candidate_id": c, "kind": "create"} for c in ("C1", "C4")]},
            {"solution_id": "D", "objective_values": {"U": 3.0, "Q": 1.0}, "selected_interventions": [{"candidate_id": "C5", "kind": "upgrade"}]},
        ]
        self.f = D.front_from_contract({"objectives": [{"key": "U", "direction": "min"}, {"key": "Q", "direction": "min"}],
                                        "pareto_front": {"solutions": sols}}, "SIM")
        self.q = {"C1": 1.0, "C2": 1.0, "C3": 10.0, "C4": 1.0, "C5": 1.0, "C9": 5.0}
        self.known = set(self.q)

    def test_jaccard_and_weighted_overlap(self):
        res = D.similar(self.f, ["C1", "C2", "C9"], q=self.q, known=self.known, k=5)
        ids = [m["solution_id"] for m in res["matches"]]
        self.assertEqual(ids, ["A", "B"])  # D shares nothing and is not listed
        a, b = res["matches"]
        self.assertAlmostEqual(a["jaccard"], 2 / 4)            # {C1,C2} / {C1,C2,C3,C9}
        self.assertAlmostEqual(a["weighted_overlap"], 2 / 17)  # (1+1) / (1+1+10+5)
        self.assertAlmostEqual(b["jaccard"], 1 / 4)            # {C1} / {C1,C2,C4,C9}
        self.assertEqual(a["only_in_sketch"], ["C9"])
        self.assertEqual(a["only_in_solution"], ["C3"])
        self.assertEqual(a["n_shared"], 2)
        self.assertAlmostEqual(a["percentiles"]["U"], 1 / 3)
        self.assertEqual(res["n_overlapping_solutions"], 2)

    def test_tie_broken_by_weighted_overlap(self):
        res = D.similar(self.f, ["C2", "C3", "C4"], q=self.q, known=self.known)  # A: 2/4, B: 1/4
        self.assertEqual([m["solution_id"] for m in res["matches"]], ["A", "B"])
        sols = [{"solution_id": "E1", "objective_values": {"U": 1.0}, "selected_interventions": [{"candidate_id": "X1"}, {"candidate_id": "X2"}]},
                {"solution_id": "E2", "objective_values": {"U": 2.0}, "selected_interventions": [{"candidate_id": "X1"}, {"candidate_id": "X3"}]}]
        f = D.front_from_contract({"objectives": [{"key": "U", "direction": "min"}], "pareto_front": {"solutions": sols}}, "TIE")
        tie = D.similar(f, ["X1"], q={"X1": 1.0, "X2": 10.0, "X3": 1.0})
        self.assertEqual([m["jaccard"] for m in tie["matches"]], [0.5, 0.5])
        self.assertEqual([m["solution_id"] for m in tie["matches"]], ["E2", "E1"])  # equal Jaccard: q-weighted 1/2 > 1/11
        res = D.similar(self.f, ["C2", "C4"], q=self.q, known=self.known)  # A: 1/4 (w 1/13), B: 1/3
        self.assertEqual([m["solution_id"] for m in res["matches"]], ["B", "A"])

    def test_coverage_and_unknown(self):
        res = D.similar(self.f, ["C1", "C9", "ZZZ"], q=self.q, known=self.known)
        self.assertEqual(res["unknown_ids"], ["ZZZ"])
        self.assertEqual(res["n_sketch"], 2)
        cov = res["coverage"]
        self.assertEqual(cov["n_on_front"], 1)
        self.assertAlmostEqual(cov["share_on_front"], 0.5)
        self.assertAlmostEqual(cov["median_frequency"], (2 / 3 + 0) / 2)
        self.assertAlmostEqual(cov["median_frequency_on_front"], 2 / 3)
        with self.assertRaises(D.DecideError):
            D.similar(self.f, ["ZZZ"], q=self.q, known=self.known)

    def test_missing_q_gives_null_weighted(self):
        res = D.similar(self.f, ["C1"], q={}, known=None)
        self.assertIsNone(res["matches"][0]["weighted_overlap"])
        self.assertEqual(res["q_missing_ids"], ["C1"])

    def test_parse_ids(self):
        self.assertEqual(D.parse_candidate_ids([" C1", "C1", "C2 "]), ["C1", "C2"])
        for bad in ([], ["  "], "C1", [1]):
            with self.assertRaises(D.DecideError):
                D.parse_candidate_ids(bad)


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.f = D.front_from_contract(synthetic_contract(), "SYN")  # U max, C min, Q min; S1..S5

    def test_position_and_status_verbatim(self):
        raw = {"model": "MCLP_B", "p": None, "budget": 9.0, "status": "not_proven", "within_budget": True,
               "records": [{"stage": "MCLP", "status": "time_or_iteration_limit", "mip_gap": 0.001, "seconds": 3600}],
               "policy_objectives": {"U": 15.0, "C": 130.0, "Q": 3.0}, "selected": ["CRE00001", "UPG00002", "CRE00099"]}
        rec = D.baseline_record(self.f, raw, "full_scale", 0)
        self.assertEqual(rec["status"], "not_proven")
        self.assertFalse(rec["proven_optimal"])
        self.assertEqual(rec["records"][0]["status"], "time_or_iteration_limit")
        # S2 (20, 120, 2) dominates (15, 130, 3); S3 (30, 150, 4) does not
        self.assertEqual(rec["position"]["dominated_by"], 1)
        self.assertEqual(rec["position"]["dominates"], 0)
        self.assertEqual((rec["n_create"], rec["n_upgrade"]), (2, 1))
        self.assertEqual(rec["nearest_jaccard"]["n_shared"], 1)  # CRE00001 is in S1 only

    def test_dominating_and_proven(self):
        raw = {"model": "p-median", "p": 2, "status": "optimal", "records": [{"status": "optimal"}],
               "policy_objectives": {"U": 60.0, "C": 90.0, "Q": 0.5}, "selected": []}
        rec = D.baseline_record(self.f, raw, "contract", 3)
        self.assertTrue(rec["proven_optimal"])
        self.assertEqual(rec["position"]["dominates"], 5)
        self.assertEqual(rec["position"]["dominated_by"], 0)
        self.assertIsNone(rec["nearest_jaccard"])
        self.assertEqual(rec["family"], "p_median")
        raw["records"].append({"status": "time_or_iteration_limit"})
        self.assertFalse(D.baseline_record(self.f, raw, "contract", 3)["proven_optimal"])

    def test_missing_objectives_stay_null(self):
        rec = D.baseline_record(self.f, {"model": "p-median_B", "status": "not_proven", "records": [{"status": "error: hard time limit"}]}, "full_scale", 1)
        self.assertFalse(rec["has_objectives"])
        self.assertIsNone(rec["position"])
        self.assertIsNone(rec["objectives"]["U"])
        self.assertEqual(rec["n_candidates"], 0)

    def test_resolve_repo_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "06_analysis_outputs" / "final_runs" / "_chain" / "b.json"
            target.parent.mkdir(parents=True)
            target.write_text("[]", encoding="utf-8")
            foreign = chr(92).join(["C:", "Users", "other", "repo", "06_analysis_outputs", "final_runs", "_chain", "b.json"])
            path, shown = D.resolve_repo_path(foreign, root)
            self.assertEqual(path, target.resolve())
            self.assertEqual(shown, "06_analysis_outputs/final_runs/_chain/b.json")
            self.assertIsNone(D.resolve_repo_path("/x/06_analysis_outputs/../../etc/passwd", root)[0])
            self.assertIsNone(D.resolve_repo_path("/x/06_analysis_outputs/missing.json", root)[0])

    def test_exact_reference_view(self):
        q = {"validation_runs": [{"run_id": "a", "K": 20, "objectives": "UQ", "r4": {"district": "BUCA"},
                                  "merged": {"hv_ratio": 0.99, "igd_plus": 0.002, "additive_epsilon": 0.01, "reference_points_recovered": 0.7}},
                                 {"run_id": "b", "K": 22, "objectives": "UCQ", "merged": {"hv_ratio": 0.97, "igd_plus": 0.004, "additive_epsilon": 0.03}}],
             "ladder": [{"K": 20, "objectives": "UQ", "hv_ratio": {"min": 0.99, "median": 0.99}}], "network_vs_milp_medium_all_ok": True}
        v = D.exact_reference_view(q, {"all_proven_optimal": True, "source": "Ek B5"})
        self.assertTrue(v["available"])
        self.assertEqual(len(v["runs"]), 2)
        self.assertEqual(v["runs"][0]["district"], "BUCA")
        self.assertAlmostEqual(v["summary"]["hv_ratio"]["min"], 0.97)
        self.assertEqual(v["summary"]["reference_points_recovered"]["n"], 1)
        self.assertEqual(v["ladder"][0]["hv_ratio_median"], 0.99)
        single = D.exact_reference_view({"objectives": ["U", "Q"], "merged": {"hv_ratio": 1.0}}, {"n_candidates": 22})
        self.assertEqual(single["runs"][0]["objectives"], "UQ")
        self.assertFalse(D.exact_reference_view(None, None)["available"])


GOOD_SESSION = {
    "v": 1, "run_id": "R1", "tab": "group", "asp": {"U": 10.5, "Q": 3}, "use": {"U": True, "Q": False},
    "bounds": {"Q": {"min": 1, "max": 9}}, "axes": {"x": "Q", "y": "U"},
    "profiles": [{"name": "Belediye", "kind": "asp", "thr": {"Q": 5, "U": ""}, "lo": {}, "hi": {}},
                 {"name": "Mahalle", "kind": "bounds", "thr": {}, "lo": {"U": 1}, "hi": {"U": 20}}],
    "alpha": 5, "wb": {"U": {"min": 0.2, "max": None}}, "cur": "S0007", "sim": {"ids": ["CRE00001"], "scope": "run"},
}


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "sessions.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_validate_normalises(self):
        out = D.validate_session(GOOD_SESSION)
        self.assertEqual(out["profiles"][0]["thr"], {"Q": 5.0})  # blank threshold dropped, not zero-filled
        self.assertEqual(out["alpha"], 5.0)
        self.assertEqual(out["sim"], {"ids": ["CRE00001"], "scope": "run"})
        self.assertEqual(D.validate_session(out), out)  # idempotent

    def test_validate_refuses(self):
        bad = [
            {**GOOD_SESSION, "extra": 1},
            {**GOOD_SESSION, "asp": {"U": float("nan")}},
            {**GOOD_SESSION, "asp": {"U<script>": 1}},
            {**GOOD_SESSION, "alpha": 3},
            {**GOOD_SESSION, "tab": "nope"},
            {**GOOD_SESSION, "bounds": {"Q": {"min": 9, "max": 1}}},
            {**GOOD_SESSION, "wb": {"U": {"min": 2}}},
            {**GOOD_SESSION, "profiles": [GOOD_SESSION["profiles"][0]] * 6},
            {**GOOD_SESSION, "sim": {"ids": ["x" * 41]}},
            {**GOOD_SESSION, "v": 2},
            {**GOOD_SESSION, "cur": "S" * 200},
            [1, 2],
        ]
        for raw in bad:
            with self.assertRaises(D.DecideError, msg=str(raw)[:80]):
                D.validate_session(raw)
        with self.assertRaises(D.DecideError):
            D.validate_session({**GOOD_SESSION, "sim": {"ids": [f"C{i:05d}" for i in range(500)] + ["x"]}})
        with self.assertRaisesRegex(D.DecideError, "larger than 64 KB"):
            D.validate_session({**GOOD_SESSION, "asp": {f"K{i}": 1.0 for i in range(10000)}})  # size cap checked first

    def test_store_save_delete_tamper(self):
        store = D.session_store_for(self.path)
        sess = D.validate_session(GOOD_SESSION)
        store.append({"op": "save", "name": "a", "session": sess})
        store.append({"op": "save", "name": "b", "session": sess})
        store.append({"op": "save", "name": "a", "session": {**sess, "cur": "S0001"}})
        store.append({"op": "delete", "name": "b", "session": None})
        live = store.current()
        self.assertEqual(set(live), {"a"})
        self.assertEqual(live["a"]["session"]["cur"], "S0001")
        self.assertTrue(store.verify()["verified"])
        self.assertIs(store, D.session_store_for(self.path))
        self.assertIsNot(store, D.decision_log_for(self.path))  # separate store type even on one path
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(doc["schema"], D.SESSION_SCHEMA)
        doc["records"][0]["session"]["cur"] = "S9999"
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        check = store.verify()
        self.assertFalse(check["verified"])
        self.assertEqual(check["broken_at"], 1)
        with self.assertRaises(D.LogIntegrityError):
            store.append({"op": "save", "name": "c", "session": sess})


class SessionNameAndCsvTests(unittest.TestCase):
    def test_session_names(self):
        for ok in ("Belediye (taslak) 1", "Çiğli-Şirinyer, v2", "oturum_3.b", "Ağustos 2027"):
            self.assertIsNone(D.session_name_problem(ok), ok)
            self.assertEqual(D.validate_session_name(f"  {ok} "), ok)
        for bad in ("a/b", "..", ".", "=HYPERLINK(1)", "verify", "VALIDATE", "by-name", "sessions.csv", "  ", "x" * 61,
                    "a\\b", "a?b", "a#b", "---", "<b>", None, 5):
            self.assertIsNotNone(D.session_name_problem(bad), repr(bad))
            with self.assertRaises(D.DecideError):
                D.validate_session_name(bad)

    def test_csv_safe(self):
        for raw in ("=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx", " =1", "＝1", "＋1"):
            self.assertTrue(D.csv_safe(raw).startswith("'"), repr(raw))
        self.assertEqual(D.csv_safe("Belediye"), "Belediye")
        self.assertEqual(D.csv_safe(None), "")
        self.assertEqual(D.csv_safe(3), 3)
        text = D.rows_csv(("name", "profile_names"), [{"name": "ok", "profile_names": "=cmd|' /C calc'!A0"}])
        self.assertIn("'=cmd", text)


class DecisionLogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "log.json"
        self.log = D.DecisionLog(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def entry(self, n):
        return {"run_id": "R", "solution_id": f"S{n}", "aspirations": {"U": 1.0}, "bounds": {}, "note": f"not {n}", "author": "YE", "context": None}

    def test_chain_and_tamper_detection(self):
        for n in range(3):
            self.log.append(self.entry(n))
        check = self.log.verify()
        self.assertTrue(check["verified"])
        self.assertEqual(check["n_records"], 3)
        recs = self.log.records()
        self.assertEqual(recs[1]["previous_record_sha256"], recs[0]["record_sha256"])
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        doc["records"][1]["note"] = "değiştirildi"
        self.path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        check = self.log.verify()
        self.assertFalse(check["verified"])
        self.assertEqual(check["broken_at"], 2)
        self.assertEqual(check["reason"], "payload_hash")
        with self.assertRaises(D.LogIntegrityError):
            self.log.append(self.entry(9))

    def test_deleted_record_breaks_chain(self):
        for n in range(3):
            self.log.append(self.entry(n))
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        del doc["records"][0]
        self.path.write_text(json.dumps(doc), encoding="utf-8")
        self.assertFalse(self.log.verify()["verified"])

    def test_concurrent_appends_keep_every_record(self):
        from concurrent.futures import ThreadPoolExecutor

        def add(n):
            return D.decision_log_for(self.path).append(self.entry(n))  # fresh lookup per call, as in the API

        with ThreadPoolExecutor(max_workers=20) as pool:
            recs = list(pool.map(add, range(20)))
        self.assertEqual(len(recs), 20)
        check = D.decision_log_for(self.path).verify()
        self.assertTrue(check["verified"])
        self.assertEqual(check["n_records"], 20)
        self.assertEqual(sorted(r["solution_id"] for r in D.decision_log_for(self.path).records()), sorted(f"S{n}" for n in range(20)))
        self.assertIs(D.decision_log_for(self.path), D.decision_log_for(Path(str(self.path))))

    def test_csv_export(self):
        self.log.append({**self.entry(1), "note": "=HYPERLINK(1)"})
        text = D.log_csv(self.log.records())
        self.assertIn("record_sha256", text.splitlines()[0])
        self.assertIn("'=HYPERLINK(1)", text)
        self.assertFalse(list(Path(self.tmp.name).glob("*.tmp")))

    def test_record_and_byte_caps_413(self):
        old_r, old_b = D.LOG_MAX_RECORDS, D.LOG_MAX_BYTES
        try:
            self.log.append(self.entry(1))
            D.LOG_MAX_RECORDS = 1
            with self.assertRaises(D.LogTooLarge) as ctx:
                self.log.append(self.entry(2))
            self.assertEqual(ctx.exception.status_code, 413)
            D.LOG_MAX_RECORDS = old_r
            size = self.path.stat().st_size
            D.LOG_MAX_BYTES = size + 50
            with self.assertRaises(D.LogTooLarge):
                self.log.append({**self.entry(3), "note": "z" * 1500})
            self.assertEqual(self.path.stat().st_size, size)  # rejected append wrote nothing
            self.assertEqual(self.log.verify()["n_records"], 1)
        finally:
            D.LOG_MAX_RECORDS, D.LOG_MAX_BYTES = old_r, old_b

    def test_session_store_shares_the_caps(self):
        store = D.SessionStore(Path(self.tmp.name) / "sess.json")
        sess = D.validate_session(GOOD_SESSION)
        old_r = D.LOG_MAX_RECORDS
        try:
            store.append({"op": "save", "name": "a", "session": sess})
            D.LOG_MAX_RECORDS = 1
            with self.assertRaises(D.LogTooLarge):
                store.append({"op": "save", "name": "b", "session": sess})
        finally:
            D.LOG_MAX_RECORDS = old_r


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class DecideApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runs = client.get("/api/v1/ext/decide/runs")
        if runs.status_code != 200 or GUNDELIK not in {r["run_id"] for r in runs.json()["runs"]}:
            raise unittest.SkipTest("yayımlanmış birleştirilmiş gündelik koşu yok")
        cls.runs = runs.json()
        cls.summary = client.get("/api/v1/ext/decide/front-summary", params={"run_id": GUNDELIK}).json()

    def test_status_and_runs(self):
        body = client.get("/api/v1/ext/decide/status").json()
        self.assertEqual(body["method"], "post-hoc navigation")
        self.assertEqual(body["log"]["file"], "decisions_http.json")
        self.assertEqual(self.runs["default_run_id"], GUNDELIK)
        self.assertIn("provenance", self.runs)

    def test_front_summary_reads_contract_senses(self):
        objs = {o["id"]: o for o in self.summary["objectives"]}
        self.assertEqual(set(objs), {"U", "C", "R", "Q"})
        for o in objs.values():
            self.assertIn(o["sense"], ("min", "max"))
            self.assertIsNotNone(o["ideal"])
        prov = self.summary["provenance"]
        self.assertEqual(prov["method"], "post-hoc navigation")
        self.assertEqual(prov["status"], "final_run")
        self.assertEqual(prov["run_id"], GUNDELIK)
        self.assertGreater(self.summary["n_solutions"], 100)

    def test_navigate_returns_existing_solution(self):
        objs = {o["id"]: o for o in self.summary["objectives"]}
        asp = {k: o["quantiles"]["50"] for k, o in objs.items()}
        res = client.post("/api/v1/ext/decide/navigate", json={"run_id": GUNDELIK, "aspirations": asp, "k": 3})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        sid = body["solution"]["solution_id"]
        pts = client.get("/api/v1/ext/decide/front-summary", params={"run_id": GUNDELIK, "points": "true"}).json()["points"]
        self.assertIn(sid, pts["ids"])
        self.assertEqual(len(body["alternatives"]), 3)
        self.assertEqual(body["provenance"]["method"], "post-hoc navigation")
        self.assertIsInstance(body["solution"]["candidate_ids"], list)

    def test_navigate_validation(self):
        url = "/api/v1/ext/decide/navigate"
        self.assertEqual(client.post(url, json={"run_id": GUNDELIK, "aspirations": {"Z": 1}}).status_code, 422)
        self.assertEqual(client.post(url, json={"run_id": GUNDELIK, "aspirations": {}}).status_code, 422)
        nan_body = '{"run_id": "%s", "aspirations": {"U": NaN}}' % GUNDELIK
        self.assertEqual(client.post(url, content=nan_body, headers={"Content-Type": "application/json"}).status_code, 422)
        self.assertEqual(client.post(url, json={"run_id": "NO_SUCH_RUN", "aspirations": {"U": 1}}).status_code, 404)
        self.assertEqual(client.post(url, json=[1, 2]).status_code, 422)

    def test_bounds_tradeoffs_group_weights(self):
        objs = {o["id"]: o for o in self.summary["objectives"]}
        q50 = objs["Q"]["quantiles"]["50"]
        b = client.post("/api/v1/ext/decide/bounds", json={"run_id": GUNDELIK, "bounds": {"Q": {"max": q50}}}).json()
        self.assertGreater(b["n_survivors"], 0)
        self.assertLess(b["n_survivors"], self.summary["n_solutions"])
        sid = b["survivor_ids"][0]
        t = client.get("/api/v1/ext/decide/tradeoffs", params={"run_id": GUNDELIK, "solution_id": sid, "k": 5})
        self.assertEqual(t.status_code, 200)
        self.assertEqual(len(t.json()["neighbours"]), 5)
        self.assertEqual(client.get("/api/v1/ext/decide/tradeoffs", params={"run_id": GUNDELIK, "solution_id": "NOPE"}).status_code, 404)
        g = client.post("/api/v1/ext/decide/group", json={"run_id": GUNDELIK, "profiles": [
            {"name": "A", "bounds": {"Q": {"max": objs["Q"]["min"]}}},
            {"name": "B", "bounds": {"Q": {"min": objs["Q"]["max"]}}}]}).json()
        self.assertTrue(g["consensus_empty"])
        w = client.post("/api/v1/ext/decide/weight-robustness", json={"run_id": GUNDELIK, "alpha": 5}).json()
        self.assertAlmostEqual(w["p_top1_sum"], 1.0, places=9)
        self.assertEqual(len(w["rows"]), 20)
        self.assertEqual(client.post("/api/v1/ext/decide/weight-robustness", json={"run_id": GUNDELIK, "alpha": 2}).status_code, 422)
        for bad in (-1, 2 ** 63, "7", 1.5):
            self.assertEqual(client.post("/api/v1/ext/decide/weight-robustness", json={"run_id": GUNDELIK, "alpha": 1, "seed": bad}).status_code, 422, bad)
        self.assertEqual(client.post("/api/v1/ext/decide/weight-robustness", json={"run_id": GUNDELIK, "alpha": 1, "seed": 0}).status_code, 200)

    def test_concurrent_http_appends(self):
        from concurrent.futures import ThreadPoolExecutor

        sid = client.post("/api/v1/ext/decide/navigate", json={"run_id": GUNDELIK, "aspirations": {"Q": 0}}).json()["solution"]["solution_id"]
        before = client.get("/api/v1/ext/decide/log").json()["n_records"]

        def add(n):
            return client.post("/api/v1/ext/decide/log", json={"run_id": GUNDELIK, "solution_id": sid, "note": f"eşzamanlı {n}"}).status_code

        with ThreadPoolExecutor(max_workers=20) as pool:
            codes = list(pool.map(add, range(20)))
        self.assertEqual(codes, [200] * 20)
        check = client.get("/api/v1/ext/decide/log/verify").json()
        self.assertTrue(check["verified"])
        self.assertEqual(check["n_records"], before + 20)

    def test_similar_portfolios(self):
        nav = client.post("/api/v1/ext/decide/navigate", json={"run_id": GUNDELIK, "aspirations": {"U": 0}}).json()["solution"]
        ids = nav["candidate_ids"]
        self.assertTrue(ids)
        res = client.post("/api/v1/ext/decide/similar", json={"candidate_ids": ids + ["NO_SUCH_ID"], "k": 3})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["unknown_ids"], ["NO_SUCH_ID"])
        runs = {r["run_id"]: r for r in body["runs"]}
        self.assertIn(GUNDELIK, runs)
        g = runs[GUNDELIK]
        self.assertEqual(g["matches"][0]["solution_id"], nav["solution_id"])  # the solution itself is the most similar
        self.assertAlmostEqual(g["matches"][0]["jaccard"], 1.0)
        self.assertEqual(g["coverage"]["share_on_front"], 1.0)
        self.assertLessEqual(len(g["matches"]), 3)
        self.assertEqual(g["provenance"]["method"], "post-hoc navigation")
        one = client.post("/api/v1/ext/decide/similar", json={"run_id": GUNDELIK, "candidate_ids": ids[:3]}).json()
        self.assertEqual([r["run_id"] for r in one["runs"]], [GUNDELIK])
        url = "/api/v1/ext/decide/similar"
        self.assertEqual(client.post(url, json={"candidate_ids": []}).status_code, 422)
        self.assertEqual(client.post(url, json={"candidate_ids": "CRE00001"}).status_code, 422)
        self.assertEqual(client.post(url, json={"candidate_ids": ["NO_SUCH_ID"]}).status_code, 422)
        self.assertEqual(client.post(url, json={"run_id": "NO_SUCH_RUN", "candidate_ids": ids[:2]}).status_code, 404)

    def test_baselines_read_only(self):
        res = client.get("/api/v1/ext/decide/baselines", params={"run_id": GUNDELIK})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["provenance"]["method"], "post-hoc navigation")
        self.assertTrue(body["exact"]["available"])
        if body["full_scale"] and body["full_scale"]["found"]:
            models = {b["model"]: b for b in body["baselines"]}
            self.assertIn("MCLP_B", models)
            mclp = models["MCLP_B"]
            self.assertEqual(mclp["status"], "not_proven")  # verbatim from the file
            self.assertFalse(mclp["proven_optimal"])
            self.assertTrue(mclp["has_objectives"])
            self.assertIsNotNone(mclp["position"])
            self.assertGreater(mclp["n_candidates"], 0)
            geo = client.get("/api/v1/ext/decide/baselines/sites", params={"run_id": GUNDELIK, "baseline_id": mclp["id"]}).json()
            self.assertEqual(len(geo["features"]) + len(geo["missing_ids"]), mclp["n_candidates"])
            pmed = models.get("p-median_B")
            if pmed:
                self.assertIsNone(pmed["position"])  # no objective values in the file -> Veri yok, not zero
        self.assertEqual(client.get("/api/v1/ext/decide/baselines/sites", params={"run_id": GUNDELIK, "baseline_id": "nope:9"}).status_code, 404)
        self.assertEqual(client.get("/api/v1/ext/decide/baselines", params={"run_id": "NO_SUCH_RUN"}).status_code, 404)

    def test_sessions_roundtrip(self):
        real = PLATFORM / ".local" / "decide_sessions.json"
        existed = real.exists()
        url = "/api/v1/ext/decide/sessions"
        sess = {**GOOD_SESSION, "run_id": GUNDELIK}
        r = client.post(url, json={"name": "Deneme oturumu", "session": sess})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["saved"]["name"], "Deneme oturumu")
        listing = client.get(url).json()
        self.assertIn("Deneme oturumu", [x["name"] for x in listing["sessions"]])
        self.assertTrue(listing["verify"]["verified"])
        got = client.get(f"{url}/Deneme oturumu").json()
        self.assertEqual(got["schema"], "paretiz.decide_session/1")
        self.assertEqual(got["session"]["cur"], "S0007")
        # exported JSON is accepted back by validate and by save
        v = client.post(f"{url}/validate", json=got)
        self.assertEqual(v.status_code, 200, v.text)
        self.assertEqual(v.json()["session"], got["session"])
        self.assertEqual(client.post(url, json={"name": "kopya", "session": got}).status_code, 200)
        self.assertEqual(client.delete(f"{url}/kopya").status_code, 200)
        self.assertEqual(client.delete(f"{url}/kopya").status_code, 404)
        self.assertEqual(client.get(f"{url}/kopya").status_code, 404)
        self.assertEqual(client.post(url, json={"name": "", "session": sess}).status_code, 422)
        self.assertEqual(client.post(url, json={"name": "x", "session": {**sess, "evil": 1}}).status_code, 422)
        self.assertEqual(client.post(f"{url}/validate", json={"session": {"asp": {"U": "abc"}}}).status_code, 422)
        self.assertTrue(client.get(f"{url}/verify").json()["verified"])
        self.assertTrue((Path(_TMP.name) / "sessions_http.json").is_file())
        self.assertEqual(real.exists(), existed, "gerçek oturum dosyasına yazılmamalı")

    def test_session_names_cap_and_cleanup(self):
        import api.extensions.decide as decide_api

        url = "/api/v1/ext/decide/sessions"
        sess = {**GOOD_SESSION, "run_id": GUNDELIK}
        for bad in ("a/b", "..", "=HYPERLINK(1)", "verify", "validate", "by-name"):
            self.assertEqual(client.post(url, json={"name": bad, "session": sess}).status_code, 422, bad)
        # names saved before the rules existed (written straight into the store) are hidden, not listed
        store = D.session_store_for(Path(_TMP.name) / "sessions_http.json")
        for legacy in ("x/y", "verify", "=EVIL()"):
            store.append({"op": "save", "name": legacy, "session": D.validate_session(sess)})
        listing = client.get(url).json()
        names = [r["name"] for r in listing["sessions"]]
        self.assertTrue(set(names).isdisjoint({"x/y", "=EVIL()"}))
        self.assertGreaterEqual(listing["n_hidden_invalid"], 3)
        self.assertEqual(set(listing["sessions"][0]) if listing["sessions"] else {"name", "updated_at", "run_id"}, {"name", "updated_at", "run_id"})
        self.assertEqual(client.get(f"{url}/by-name", params={"name": "x/y"}).status_code, 404)
        self.assertEqual(client.delete(f"{url}/by-name", params={"name": "x/y"}).status_code, 200)  # still removable by exact name
        # query form works for any safe name; path form still works for safe names
        self.assertEqual(client.post(url, json={"name": "Çiğli taslak (2)", "session": sess}).json()["cleaned_invalid"], 2)
        self.assertEqual(client.get(url).json()["n_hidden_invalid"], 0)
        self.assertEqual(client.get(f"{url}/by-name", params={"name": "Çiğli taslak (2)"}).status_code, 200)
        self.assertEqual(client.get(f"{url}/Çiğli taslak (2)").status_code, 200)
        self.assertTrue(client.get(f"{url}/verify").json()["verified"])
        # cap on live sessions
        n_now = client.get(url).json()["n_sessions"]
        old_cap = decide_api.MAX_SESSIONS
        decide_api.MAX_SESSIONS = n_now + 1
        try:
            self.assertEqual(client.post(url, json={"name": "sınır 1", "session": sess}).status_code, 200)
            full = client.post(url, json={"name": "sınır 2", "session": sess})
            self.assertEqual(full.status_code, 409)
            self.assertIn("eski oturumları silin", full.json()["detail"])
            self.assertEqual(client.post(url, json={"name": "sınır 1", "session": sess}).status_code, 200)  # overwrite still allowed
        finally:
            decide_api.MAX_SESSIONS = old_cap
        page = client.get(url, params={"offset": 0, "limit": 1}).json()
        self.assertEqual(len(page["sessions"]), 1)
        self.assertEqual(client.get(url, params={"limit": 0}).status_code, 422)
        # CSV export guards formula injection in session and profile names
        client.post(url, json={"name": "csv deneme", "session": {**sess, "profiles": [{"name": "=cmd()", "kind": "asp", "thr": {"Q": 1}}]}})
        csv_text = client.get("/api/v1/ext/decide/sessions.csv").text
        self.assertIn("'=cmd()", csv_text)
        self.assertNotIn(",=cmd()", csv_text)

    def test_log_roundtrip_uses_temp_file(self):
        real = PLATFORM / ".local" / "decisions.json"
        before = real.stat().st_mtime if real.exists() else None
        nav = client.post("/api/v1/ext/decide/navigate", json={"run_id": GUNDELIK, "aspirations": {"Q": 0}}).json()
        sid = nav["solution"]["solution_id"]
        r = client.post("/api/v1/ext/decide/log", json={"run_id": GUNDELIK, "solution_id": sid, "note": "deneme notu",
                                                        "author": "test", "aspirations": {"Q": 0}})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(client.post("/api/v1/ext/decide/log", json={"run_id": GUNDELIK, "solution_id": "NOPE", "note": "x"}).status_code, 404)
        self.assertEqual(client.post("/api/v1/ext/decide/log", json={"run_id": GUNDELIK, "solution_id": sid, "note": ""}).status_code, 422)
        listing = client.get("/api/v1/ext/decide/log").json()
        self.assertGreaterEqual(listing["n_records"], 1)
        self.assertTrue(client.get("/api/v1/ext/decide/log/verify").json()["verified"])
        csv_res = client.get("/api/v1/ext/decide/log.csv")
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("deneme notu", csv_res.text)
        self.assertTrue((Path(_TMP.name) / "decisions_http.json").is_file())
        after = real.stat().st_mtime if real.exists() else None
        self.assertEqual(before, after, "gerçek karar günlüğüne yazılmamalı")

    def test_log_and_session_caps_answer_413(self):
        nav = client.post("/api/v1/ext/decide/navigate", json={"run_id": GUNDELIK, "aspirations": {"Q": 0}}).json()
        sid = nav["solution"]["solution_id"]
        old_r = D.LOG_MAX_RECORDS
        try:
            D.LOG_MAX_RECORDS = 0
            r = client.post("/api/v1/ext/decide/log", json={"run_id": GUNDELIK, "solution_id": sid, "note": "sınır"})
            self.assertEqual(r.status_code, 413, r.text)
            self.assertIn("kayıt sınırına", r.json()["detail"])
            r = client.post("/api/v1/ext/decide/sessions", json={"name": "sınır testi", "session": {**GOOD_SESSION, "run_id": GUNDELIK}})
            self.assertEqual(r.status_code, 413, r.text)
        finally:
            D.LOG_MAX_RECORDS = old_r


if __name__ == "__main__":
    unittest.main()
