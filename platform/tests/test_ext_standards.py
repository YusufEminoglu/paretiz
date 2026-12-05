"""Unit and HTTP contract tests for Green-Space Standards (/api/v1/ext/standards/*)."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import numpy as np

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from engine.ext_standards import (  # noqa: E402
    StandardsData,
    compute_emergency_unit_metrics,
    compute_unit_metrics,
    default_rules,
    evaluation_to_csv,
    parse_rules,
)

try:
    from fastapi.testclient import TestClient
    from api.main import create_app

    client = TestClient(create_app())
    TEST_CLIENT_AVAILABLE = True
except (ImportError, RuntimeError):
    client = None
    TEST_CLIENT_AVAILABLE = False


class StandardsUnitTests(unittest.TestCase):
    """Pure unit tests on a synthetic tiny dataset."""

    def test_per_capita_deficit_flags_and_tiers(self):
        rules_by_id = {r["id"]: r for r in default_rules()}
        res = compute_unit_metrics(
            pop=1000.0,
            area_before_m2=6000.0,       # 6.0 m²/person -> fails 10 and 9
            area_after_m2=12000.0,       # 12.0 m²/person -> passes 10 and 9
            count_before=1,
            count_after=2,
            tier_counts_before=[0, 1, 0, 0],
            tier_counts_after=[1, 1, 0, 0],
            tier_area_m2_before=[0.0, 6000.0, 0.0, 0.0],
            tier_area_m2_after=[6000.0, 6000.0, 0.0, 0.0],
            walk_5m_pop_before=700.0,    # 0.70 < 0.80 -> fails
            walk_5m_pop_after=900.0,     # 0.90 >= 0.80 -> passes
            walk_10m_pop_before=850.0,
            walk_10m_pop_after=950.0,
            euclid_300m_pop_before=800.0,
            euclid_300m_pop_after=920.0,
            rules_by_id=rules_by_id,
        )
        self.assertAlmostEqual(res["m2_per_person_before"], 6.0)
        self.assertAlmostEqual(res["m2_per_person_after"], 12.0)
        self.assertAlmostEqual(res["m2_per_person_delta"], 6.0)
        self.assertAlmostEqual(res["deficit_m2_mpyy_10_before"], 4000.0)
        self.assertAlmostEqual(res["deficit_m2_mpyy_10_after"], 0.0)
        self.assertAlmostEqual(res["deficit_m2_who_9_before"], 3000.0)
        self.assertAlmostEqual(res["deficit_m2_who_9_after"], 0.0)
        self.assertFalse(res["compliant_mpyy_10_before"])
        self.assertTrue(res["compliant_mpyy_10_after"])
        self.assertFalse(res["compliant_walk_5m_before"])
        self.assertTrue(res["compliant_walk_5m_after"])
        self.assertFalse(res["compliant_all_before"])
        self.assertTrue(res["compliant_all_after"])
        # Tier counts & pop/ha
        self.assertEqual(res["tier_lt_0_5_count_before"], 0)
        self.assertEqual(res["tier_lt_0_5_count_after"], 1)
        self.assertIsNone(res["tier_lt_0_5_pop_per_ha_before"])  # 0 ha -> Veri yok
        self.assertAlmostEqual(res["tier_0_5_to_2_pop_per_ha_before"], 1000.0 / 0.6)
        # 3-30-300 missing tree rules stay None
        self.assertIsNone(res["rule_3_trees_before"])
        self.assertIsNone(res["rule_30_canopy_before"])

    def test_zero_or_missing_population_is_null_never_zero(self):
        rules_by_id = {r["id"]: r for r in default_rules()}
        for pop_val in (0.0, None):
            res = compute_unit_metrics(
                pop=pop_val,
                area_before_m2=5000.0,
                area_after_m2=5000.0,
                count_before=1,
                count_after=1,
                tier_counts_before=[0, 1, 0, 0],
                tier_counts_after=[0, 1, 0, 0],
                tier_area_m2_before=[0.0, 5000.0, 0.0, 0.0],
                tier_area_m2_after=[0.0, 5000.0, 0.0, 0.0],
                walk_5m_pop_before=None,
                walk_5m_pop_after=None,
                walk_10m_pop_before=None,
                walk_10m_pop_after=None,
                euclid_300m_pop_before=None,
                euclid_300m_pop_after=None,
                rules_by_id=rules_by_id,
            )
            self.assertIsNone(res["pop"])
            self.assertIsNone(res["m2_per_person_before"])
            self.assertIsNone(res["m2_per_person_after"])
            self.assertIsNone(res["deficit_m2_mpyy_10_before"])
            self.assertIsNone(res["compliant_mpyy_10_before"])
            self.assertIsNone(res["walk_5m_share_before"])
            self.assertIsNone(res["euclid_300m_share_before"])
            self.assertIsNone(res["compliant_all_before"])
            self.assertIsNone(res["tier_0_5_to_2_pop_per_ha_before"])

    def test_threshold_edits_and_validation(self):
        edited = parse_rules({"mpyy_10": {"threshold": 20.0, "enabled": True}, "walk_5m": {"enabled": False}})
        by_id = {r["id"]: r for r in edited}
        self.assertEqual(by_id["mpyy_10"]["threshold"], 20.0)
        self.assertFalse(by_id["walk_5m"]["enabled"])

        res = compute_unit_metrics(
            pop=1000.0,
            area_before_m2=15000.0,  # 15 m²/p passes default 10, fails edited 20
            area_after_m2=15000.0,
            count_before=1,
            count_after=1,
            tier_counts_before=[0, 1, 0, 0],
            tier_counts_after=[0, 1, 0, 0],
            tier_area_m2_before=[0.0, 15000.0, 0.0, 0.0],
            tier_area_m2_after=[0.0, 15000.0, 0.0, 0.0],
            walk_5m_pop_before=100.0,   # disabled -> shouldn't block compliant_all
            walk_5m_pop_after=100.0,
            walk_10m_pop_before=900.0,
            walk_10m_pop_after=900.0,
            euclid_300m_pop_before=900.0,
            euclid_300m_pop_after=900.0,
            rules_by_id=by_id,
        )
        self.assertFalse(res["compliant_mpyy_10_before"])
        self.assertAlmostEqual(res["deficit_m2_mpyy_10_before"], 5000.0)
        self.assertEqual(res["rules_evaluated"], 4)

        for bad in ("not-json", {"unknown_rule": 5}, {"mpyy_10": -3}, {"mpyy_10": 0}, {"walk_5m": {"target_share": 1.5}}):
            with self.assertRaises(ValueError):
                parse_rules(bad)

    def test_synthetic_portfolio_create_vs_upgrade(self):
        import pandas as pd
        import shapely

        p0 = shapely.box(500000, 4250000, 500100, 4250100)
        p1 = shapely.box(501000, 4250000, 501200, 4250200)
        m_geoms = [shapely.box(499900, 4249900, 500500, 4250500), shapely.box(500900, 4249900, 501500, 4250500)]
        mah_fc = {
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [0, 1], [1, 1], [0, 0]]]},
                 "properties": {"unit_id": "U0", "ilce_key": "D0", "mahalle_key": "M0", "pop_total": 100.0}},
                {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [0, 1], [1, 1], [0, 0]]]},
                 "properties": {"unit_id": "U1", "ilce_key": "D0", "mahalle_key": "M1", "pop_total": None}},
            ],
        }
        node_pts = shapely.points([[500050, 4250050], [501050, 4250050]])
        net = {
            "d": np.array([100.0, 0.0]),
            "baseline": {"daily": np.array([400.0, 1000.0])},
            "units": ["U0", "U1"],
            "unit_codes": np.array([0, 1]),
        }
        pool = pd.DataFrame(
            {
                "candidate_type": ["create", "upgrade"],
                "unit_id": ["U0", "U0"],
                "geometry": [p1, p0],
            },
            index=["CRE_1", "UPG_1"],
        )
        od_map = {
            "CRE_1": (np.array([0], dtype=np.int32), np.array([200.0], dtype=np.float32)),
            "UPG_1": (np.array([0], dtype=np.int32), np.array([500.0], dtype=np.float32)),  # slower than baseline 400
        }
        fake_sites = SimpleNamespace(
            network=lambda: net,
            pool=lambda: pool,
            mahalle_fc=lambda: mah_fc,
            _rows_of=lambda cid, col: od_map.get(cid),
        )
        fake_runs = SimpleNamespace(
            get=lambda rid: SimpleNamespace(
                contract={
                    "title": "Synth",
                    "pareto_front": {
                        "solutions": [
                            {
                                "solution_id": "S1",
                                "selected_interventions": [{"candidate_id": "UPG_1"}, {"candidate_id": "CRE_1"}],
                            },
                            {
                                "solution_id": "S_UPG_ONLY",
                                "selected_interventions": [{"candidate_id": "UPG_1"}],
                            },
                        ]
                    },
                }
            )
        )
        eng = StandardsData(PLATFORM, fake_sites, fake_runs)
        eng._base = {
            "units": ["U0", "U1"],
            "unit_to_ix": {"U0": 0, "U1": 1},
            "mah_meta": [
                {"unit_id": "U0", "ilce_key": "D0", "mahalle_key": "M0", "pop_total_census": 100.0},
                {"unit_id": "U1", "ilce_key": "D0", "mahalle_key": "M1", "pop_total_census": None},
            ],
            "ilces": ["D0"],
            "ilce_to_ix": {"D0": 0},
            "unit_ilce_ix": np.array([0, 0], dtype=np.int32),
            "node_unit_ix": np.array([0, 1], dtype=np.int32),
            "valid_nodes": np.array([True, True]),
            "node_pts": node_pts,
            "pop_unit": np.array([100.0, 0.0]),
            "area_unit": np.array([float(p0.area), 0.0]),
            "count_unit": np.array([1, 0], dtype=np.int64),
            "tier_count_unit": np.array([[0, 1, 0, 0], [0, 0, 0, 0]], dtype=np.int64),
            "tier_area_unit": np.array([[0.0, float(p0.area), 0.0, 0.0], [0.0, 0.0, 0.0, 0.0]], dtype=np.float64),
            "euclid_base_m": np.array([0.0, 500.0]),
            "existing_parks_count": 1,
        }
        void = m_geoms

        # Upgrade only: 0 added area, 0 added park count, unchanged proximity (500 > 400)
        res_upg = eng.evaluate(scale="mahalle", run_id="R1", solution_id="S_UPG_ONLY")
        u0_upg = res_upg["features"][0]["properties"]
        self.assertEqual(u0_upg["park_area_m2_after"], u0_upg["park_area_m2_before"])
        self.assertEqual(u0_upg["park_count_after"], u0_upg["park_count_before"])
        self.assertEqual(u0_upg["walk_5m_share_after"], u0_upg["walk_5m_share_before"])

        # Create + upgrade: area increases by p1.area (40,000 m²), count +1, walk_5m 0 -> 1
        res_both = eng.evaluate(scale="mahalle", run_id="R1", solution_id="S1")
        u0_both = res_both["features"][0]["properties"]
        self.assertAlmostEqual(u0_both["park_area_m2_delta"], float(p1.area))
        self.assertEqual(u0_both["park_count_after"], 2)
        self.assertEqual(u0_both["walk_5m_share_before"], 0.0)
        self.assertEqual(u0_both["walk_5m_share_after"], 1.0)
        # U1 with 0 pop stays None (Veri yok)
        u1 = res_both["features"][1]["properties"]
        self.assertIsNone(u1["m2_per_person_before"])
        csv_out = evaluation_to_csv(res_both)
        self.assertIn("U0", csv_out)
        self.assertIn("U1", csv_out)
        del void


class StandardsEmergencyUnitTests(unittest.TestCase):
    """Synthetic tests for the emergency (afet) mode."""

    def _metrics(self, **kw):
        rb = {r["id"]: r for r in default_rules("emergency")}
        args = dict(
            pop=1000.0, assembly_m2_before=1200.0, assembly_m2_after=2000.0, capacity_before=1200.0 / 3.5,
            capacity_after=2000.0 / 3.5, sites_before=2, sites_after=3, zero_capacity_sites=1,
            ewalk_5m_pop_before=500.0, ewalk_5m_pop_after=850.0, ewalk_10m_pop_before=900.0, ewalk_10m_pop_after=950.0,
            rules_by_id=rb,
        )
        args.update(kw)
        return compute_emergency_unit_metrics(**args)

    def test_m2_per_person_deficit_and_flags(self):
        res = self._metrics()
        self.assertAlmostEqual(res["assembly_m2_per_person_before"], 1.2)
        self.assertAlmostEqual(res["assembly_m2_per_person_after"], 2.0)
        self.assertFalse(res["compliant_afad_1_5_before"])      # 1.2 < 1.5
        self.assertTrue(res["compliant_afad_1_5_after"])        # 2.0 >= 1.5
        self.assertTrue(res["compliant_afad_1_0_before"])
        self.assertFalse(res["compliant_afad_2_5_after"])
        self.assertAlmostEqual(res["deficit_m2_afad_1_5_before"], 300.0)
        self.assertAlmostEqual(res["deficit_m2_afad_1_5_after"], 0.0)
        self.assertAlmostEqual(res["deficit_m2_afad_2_5_after"], 500.0)
        self.assertAlmostEqual(res["ewalk_5m_share_before"], 0.5)
        self.assertTrue(res["compliant_ewalk_5m_after"])        # 0.85 >= 0.80
        # combined = afad_1_5 + ewalk_5m + ewalk_10m (variants excluded)
        self.assertEqual(res["rules_evaluated"], 3)
        self.assertFalse(res["compliant_all_before"])
        self.assertTrue(res["compliant_all_after"])
        self.assertEqual(res["zero_capacity_sites"], 1)

    def test_null_handling_and_zero_capacity(self):
        for pop in (None, 0.0):
            res = self._metrics(pop=pop, ewalk_5m_pop_before=None, ewalk_5m_pop_after=None,
                                ewalk_10m_pop_before=None, ewalk_10m_pop_after=None)
            self.assertIsNone(res["assembly_m2_per_person_before"])
            self.assertIsNone(res["deficit_m2_afad_1_5_before"])
            self.assertIsNone(res["compliant_afad_1_5_before"])
            self.assertIsNone(res["ewalk_10m_share_before"])
            self.assertIsNone(res["compliant_all_before"])
        # unknown usable area -> Veri yok, never 0
        res = self._metrics(assembly_m2_before=None, assembly_m2_after=None)
        self.assertIsNone(res["assembly_m2_per_person_before"])
        self.assertIsNone(res["compliant_afad_1_5_before"])
        self.assertIsNone(res["compliant_all_before"])
        # a populated unit whose only site has zero capacity: real 0 m², fails, full deficit
        res = self._metrics(assembly_m2_before=0.0, assembly_m2_after=0.0, sites_before=0, sites_after=0)
        self.assertEqual(res["assembly_m2_per_person_before"], 0.0)
        self.assertFalse(res["compliant_afad_1_5_before"])
        self.assertAlmostEqual(res["deficit_m2_afad_1_5_before"], 1500.0)

    def test_rules_by_mode_and_validation(self):
        ids = [r["id"] for r in default_rules("emergency")]
        self.assertEqual(ids, ["afad_1_5", "afad_1_0", "afad_2_5", "ewalk_5m", "ewalk_10m"])
        self.assertIn("planlama referansı", default_rules("emergency")[0]["source_tr"].lower())
        self.assertEqual([r["id"] for r in default_rules()], [r["id"] for r in default_rules("daily")])
        edited = parse_rules({"afad_1_5": 2.0}, "emergency")
        self.assertEqual({r["id"]: r for r in edited}["afad_1_5"]["threshold"], 2.0)
        with self.assertRaises(ValueError):
            parse_rules({"mpyy_10": 10}, "emergency")       # daily rule in emergency mode
        with self.assertRaises(ValueError):
            default_rules("night")

    def test_synthetic_emergency_portfolio_connector_added(self):
        import pandas as pd

        net = {
            "d": np.array([100.0, 50.0, 0.0]),
            "baseline": {"daily": np.array([100.0, 100.0, 100.0]), "emergency": np.array([250.0, 700.0, 900.0])},
            "units": ["U0", "U1"],
            "unit_codes": np.array([0, 0, 1]),
        }
        od_map = {
            "CRE_1": (np.array([1], dtype=np.int32), np.array([200.0], dtype=np.float32)),
            "UPG_1": (np.array([0], dtype=np.int32), np.array([100.0], dtype=np.float32)),
        }
        fake_sites = SimpleNamespace(network=lambda: net, pool=lambda: pd.DataFrame(),
                                     mahalle_fc=lambda: {"type": "FeatureCollection", "features": []},
                                     _rows_of=lambda cid, col: od_map.get(cid) if col == "cost_s_N1" else None)
        contract = {"title": "Synth afet", "provenance": {"scenario": "S2_short_term_shelter", "access_threshold": 900.0},
                    "pareto_front": {"solutions": [{"solution_id": "S1", "selected_interventions": [
                        {"candidate_id": "CRE_1"}, {"candidate_id": "UPG_1"}]}]}}
        fake_runs = SimpleNamespace(get=lambda rid: SimpleNamespace(contract=contract))
        eng = StandardsData(PLATFORM, fake_sites, fake_runs)
        eng._base = {
            "units": ["U0", "U1"], "unit_to_ix": {"U0": 0, "U1": 1},
            "mah_meta": [{"unit_id": "U0", "ilce_key": "D0", "mahalle_key": "M0", "pop_total_census": 150.0},
                         {"unit_id": "U1", "ilce_key": "D0", "mahalle_key": "M1", "pop_total_census": None}],
            "ilces": ["D0"], "ilce_to_ix": {"D0": 0}, "unit_ilce_ix": np.array([0, 0], dtype=np.int32),
            "node_unit_ix": np.array([0, 0, 1], dtype=np.int32), "valid_nodes": np.array([True, True, True]),
            "pop_unit": np.array([150.0, 0.0]),
        }
        eng._ebase = {
            "assembly_unit": np.array([150.0, 0.0]), "capacity_unit": np.array([150.0 / 3.5, 0.0]),
            "sites_unit": np.array([1, 0]), "zero_unit": np.array([1, 0]), "missing_unit": np.array([0, 0]),
            "cand": {"CRE_1": ("create", "U0", 70.0, 20.0), "UPG_1": ("upgrade", "U0", 35.0, 10.0)},
            "connector": np.array([60.0, 30.0, 10.0]),
            "od_before": net["baseline"]["emergency"].astype(np.float64),
            "od_cap_before": net["baseline"]["emergency"].astype(np.float64),
            "meta": {"m2_per_person_model": 3.5},
        }
        before = eng.evaluate(scale="mahalle", mode="emergency", include_geometry=False)
        u0 = before["rows"][0]
        # node 0: OD 250 + connector 60 = 310 s > 300 s -> outside 5 min (would be inside without the connector)
        self.assertEqual(u0["ewalk_5m_share_before"], 0.0)
        self.assertAlmostEqual(u0["ewalk_10m_share_before"], 100.0 / 150.0)
        self.assertAlmostEqual(u0["assembly_m2_per_person_before"], 1.0)
        self.assertIsNone(before["rows"][1]["assembly_m2_per_person_before"])   # no population -> Veri yok

        after = eng.evaluate(scale="mahalle", mode="emergency", run_id="R1", solution_id="S1", include_geometry=False)
        a0 = after["rows"][0]
        # create AND upgrade both add usable area / capacity
        self.assertAlmostEqual(a0["assembly_m2_after"], 150.0 + 70.0 + 35.0)
        self.assertAlmostEqual(a0["capacity_persons_delta"], 30.0)
        self.assertEqual(a0["site_count_after"], 3)
        # node 0: 100 + 60 = 160 <= 300; node 1: 200 + 30 = 230 <= 300 -> all within 5 min
        self.assertAlmostEqual(a0["ewalk_5m_share_after"], 1.0)
        self.assertEqual(after["portfolio"]["n_create"], 1)
        self.assertEqual(after["portfolio"]["n_upgrade"], 1)
        self.assertEqual(after["portfolio"]["run_role"], "afet")
        self.assertTrue(after["portfolio"]["scenario_matches"])
        self.assertEqual(after["fur_totals"]["run_access_threshold"]["threshold_s"], 900.0)
        csv_out = evaluation_to_csv({**after, "scale": "mahalle"})
        self.assertIn("assembly_m2_per_person_before", csv_out.splitlines()[0])


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class StandardsApiTests(unittest.TestCase):
    """HTTP contract tests on real FUR data (skipped if data tables are absent)."""

    @classmethod
    def setUpClass(cls):
        st = client.get("/api/v1/ext/standards/status")
        if st.status_code == 503:
            raise unittest.SkipTest("standart verisi yok")
        ev = client.get("/api/v1/ext/standards/evaluate", params={"scale": "mahalle"})
        if ev.status_code == 503:
            raise unittest.SkipTest(f"veri tablosu yok: {ev.json().get('detail')}")
        cls.mah_eval = ev.json()

    def test_status_and_rules_metadata(self):
        st = client.get("/api/v1/ext/standards/status").json()
        self.assertEqual(st["analytic_crs"], "EPSG:5253")
        self.assertEqual(st["provenance"]["status"], "exploratory")

        rules_body = client.get("/api/v1/ext/standards/rules").json()
        self.assertEqual(rules_body["provenance"]["status"], "exploratory")
        by_id = {r["id"]: r for r in rules_body["rules"]}
        self.assertIn("planlama standardı, mevcut alan ölçüsüdür", by_id["mpyy_10"]["source_tr"].lower())
        self.assertIn("sıkça atıf yapılan who değeri", by_id["who_9"]["source_tr"].lower())
        self.assertFalse(by_id["rule_3_trees"]["data_available"])
        self.assertFalse(by_id["rule_30_canopy"]["data_available"])

    def test_evaluate_mahalle_returns_391_features(self):
        self.assertEqual(self.mah_eval["type"], "FeatureCollection")
        self.assertEqual(len(self.mah_eval["features"]), 391)
        self.assertEqual(self.mah_eval["provenance"]["status"], "exploratory")
        sample = self.mah_eval["features"][0]["properties"]
        self.assertIn("m2_per_person_before", sample)
        self.assertIn("m2_per_person_after", sample)
        self.assertIn("walk_5m_share_before", sample)
        self.assertIn("euclid_300m_share_before", sample)

    def test_district_totals_add_up_to_fur_totals(self):
        res = client.get("/api/v1/ext/standards/evaluate", params={"scale": "ilce"}).json()
        self.assertEqual(len(res["districts"]), 11)
        fur = res["fur_totals"]
        pop_sum = sum(d["pop"] for d in res["districts"] if d["pop"] is not None)
        area_sum = sum(d["park_area_m2_before"] for d in res["districts"])
        cnt_sum = sum(d["park_count_before"] for d in res["districts"])
        self.assertAlmostEqual(pop_sum, fur["pop"], delta=fur["pop"] * 0.001)
        self.assertAlmostEqual(area_sum, fur["park_area_m2_before"], delta=fur["park_area_m2_before"] * 0.001)
        self.assertEqual(cnt_sum, fur["park_count_before"])

        summary = client.get("/api/v1/ext/standards/summary").json()
        self.assertEqual(summary["provenance"]["status"], "exploratory")
        self.assertAlmostEqual(summary["fur_totals"]["pop"], fur["pop"], places=2)

    def test_portfolio_after_geq_before_area_and_csv(self):
        runs_res = client.get("/api/v1/final-runs").json()
        runs = [r for r in runs_res.get("runs") or [] if not r.get("load_error")]
        if not runs:
            self.skipTest("yayımlanmış koşu yok")
        rid = runs[0]["run_id"]
        front = client.get(f"/api/v1/final-runs/{rid}/front").json()
        non_empty = next((s for s in front["solutions"] if (s.get("nc") or 0) > 0), None)
        if non_empty is None:
            self.skipTest("create adayı içeren portföy yok")
        sid = non_empty["id"]
        res = client.get("/api/v1/ext/standards/evaluate", params={"scale": "ilce", "run_id": rid, "solution_id": sid}).json()
        fur = res["fur_totals"]
        self.assertGreaterEqual(fur["park_area_m2_after"], fur["park_area_m2_before"])
        self.assertGreaterEqual(fur["walk_5m_share_after"], fur["walk_5m_share_before"] - 1e-9)

        csv_res = client.get("/api/v1/ext/standards/evaluate.csv", params={"scale": "ilce", "run_id": rid, "solution_id": sid})
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("X-Paretiz-Provenance", csv_res.headers)
        self.assertGreaterEqual(len(csv_res.text.splitlines()), 12)

    def test_error_codes_404_and_422(self):
        # 422 bad scale / bad rules / mismatched run+solution
        self.assertEqual(client.get("/api/v1/ext/standards/evaluate", params={"scale": "h3"}).status_code, 422)
        self.assertEqual(client.get("/api/v1/ext/standards/evaluate", params={"rules": "{bad"}).status_code, 422)
        self.assertEqual(
            client.get("/api/v1/ext/standards/evaluate", params={"rules": json.dumps({"mpyy_10": -5})}).status_code,
            422,
        )
        self.assertEqual(
            client.get("/api/v1/ext/standards/evaluate", params={"rules": json.dumps({"no_such_rule": 5})}).status_code,
            422,
        )
        self.assertEqual(client.get("/api/v1/ext/standards/evaluate", params={"run_id": "ONLY_RUN"}).status_code, 422)
        # 404 unknown run / solution
        self.assertEqual(
            client.get("/api/v1/ext/standards/evaluate", params={"run_id": "NO_SUCH_RUN", "solution_id": "S0001"}).status_code,
            404,
        )
        runs_res = client.get("/api/v1/final-runs").json()
        runs = [r for r in runs_res.get("runs") or [] if not r.get("load_error")]
        if runs:
            self.assertEqual(
                client.get("/api/v1/ext/standards/evaluate", params={"run_id": runs[0]["run_id"], "solution_id": "S999999"}).status_code,
                404,
            )


AFET_RUN = "20261118T185400Z_full_fur_assembled_afet_4d6135eb"


@unittest.skipUnless(TEST_CLIENT_AVAILABLE, "FastAPI / TestClient kullanılamıyor")
class StandardsEmergencyApiTests(unittest.TestCase):
    """HTTP tests for mode=emergency on real FUR data (skipped if tables are absent)."""

    @classmethod
    def setUpClass(cls):
        ev = client.get("/api/v1/ext/standards/evaluate", params={"scale": "mahalle", "mode": "emergency"})
        if ev.status_code == 503:
            raise unittest.SkipTest(f"veri tablosu yok: {ev.json().get('detail')}")
        cls.mah = ev.json()

    def test_emergency_mahalle_features_and_provenance(self):
        self.assertEqual(self.mah["mode"], "emergency")
        self.assertEqual(len(self.mah["features"]), 391)
        prov = self.mah["provenance"]
        self.assertEqual(prov["status"], "exploratory")
        self.assertTrue(any("connector_s_mean" in a for a in prov["assumptions"]))
        em = self.mah["emergency"]
        self.assertEqual(em["usable_area_column"], "usable_m2_S2")
        self.assertAlmostEqual(em["m2_per_person_model"], 3.5, places=3)
        self.assertEqual(em["existing_sites_zero_capacity"], 427)
        props = [f["properties"] for f in self.mah["features"]]
        populated = [p for p in props if p["pop"] is not None]
        # every populated mahalle has a numeric area (0 when no capacity), never null
        self.assertTrue(all(p["assembly_m2_before"] is not None for p in populated))
        self.assertTrue(all(p["assembly_m2_per_person_before"] is None for p in props if p["pop"] is None))

    def test_emergency_districts_sum_to_fur(self):
        res = client.get("/api/v1/ext/standards/evaluate", params={"scale": "ilce", "mode": "emergency"}).json()
        self.assertEqual(len(res["districts"]), 11)
        fur = res["fur_totals"]
        for key in ("pop", "assembly_m2_before", "capacity_persons_before", "mahalle_deficit_sum_afad_1_5_before"):
            total = sum(d[key] or 0.0 for d in res["districts"])
            self.assertAlmostEqual(total, fur[key], delta=abs(fur[key]) * 0.001, msg=key)
        self.assertEqual(sum(d["site_count_before"] for d in res["districts"]), fur["site_count_before"])
        summ = client.get("/api/v1/ext/standards/summary", params={"mode": "emergency"}).json()
        self.assertEqual(summ["mode"], "emergency")
        self.assertAlmostEqual(summ["fur_totals"]["pop"], fur["pop"], places=2)

    def test_connector_matches_allocation_cost(self):
        import pandas as pd

        st = client.app.state.ext_standards
        try:
            run = st.final_runs.get(AFET_RUN)
        except Exception:  # noqa: BLE001
            self.skipTest("afet koşusu yayımlanmamış")
        sol = next(s for s in run.contract["pareto_front"]["solutions"] if s["solution_id"] == "S0091")
        rel = (sol.get("assignment_summary") or {}).get("assignment_file")
        path = st.thesis_root / rel if rel else None
        if not path or not path.is_file():
            self.skipTest("S0091 tahsis dosyası yok")
        alloc = pd.read_parquet(path, columns=["demand_id", "facility_id", "cost"]).head(3000)
        eb = st.emergency_base()
        net = st.sites.network()
        node_pos = {int(n): i for i, n in enumerate(net["node_ids"])}
        worst = 0.0
        for dem, fac, cost in zip(alloc["demand_id"], alloc["facility_id"], alloc["cost"]):
            rows = st.sites._rows_of(str(fac), "cost_s_N1")
            self.assertIsNotNone(rows)
            i = node_pos[int(dem)]
            od = float(rows[1][rows[0] == i][0])
            worst = max(worst, abs(od + eb["connector"][i] - float(cost)))
        self.assertLessEqual(worst, 0.05 + 1e-6)

    def test_afet_portfolio_after_geq_before(self):
        res = client.get("/api/v1/ext/standards/evaluate",
                         params={"scale": "ilce", "mode": "emergency", "run_id": AFET_RUN, "solution_id": "S0091"})
        if res.status_code == 404:
            self.skipTest("afet koşusu yayımlanmamış")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        pm, fur = body["portfolio"], body["fur_totals"]
        self.assertEqual(pm["run_role"], "afet")
        self.assertGreater(pm["n_create"], 0)
        self.assertGreater(pm["n_upgrade"], 0)
        self.assertGreater(fur["assembly_m2_after"], fur["assembly_m2_before"])
        self.assertGreaterEqual(fur["ewalk_10m_share_after"], fur["ewalk_10m_share_before"] - 1e-12)
        self.assertGreaterEqual(fur["compliance_counts"]["afad_1_5"]["meets_after"], fur["compliance_counts"]["afad_1_5"]["meets_before"])
        self.assertAlmostEqual(fur["assembly_m2_after"] - fur["assembly_m2_before"], pm["added_assembly_m2"], delta=1.0)
        for d in body["districts"]:
            self.assertGreaterEqual(d["assembly_m2_after"], d["assembly_m2_before"])
        csv_res = client.get("/api/v1/ext/standards/evaluate.csv",
                             params={"scale": "mahalle", "mode": "emergency", "run_id": AFET_RUN, "solution_id": "S0091"})
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("standartlar_afet_", csv_res.headers["content-disposition"])
        self.assertEqual(len(csv_res.text.strip().splitlines()), 392)

    def test_bad_mode_422_and_daily_unchanged(self):
        for route in ("evaluate", "summary", "rules", "evaluate.csv"):
            self.assertEqual(client.get(f"/api/v1/ext/standards/{route}", params={"mode": "night"}).status_code, 422, route)
        rules_em = client.get("/api/v1/ext/standards/rules", params={"mode": "emergency"}).json()
        self.assertEqual([r["id"] for r in rules_em["rules"]], ["afad_1_5", "afad_1_0", "afad_2_5", "ewalk_5m", "ewalk_10m"])
        # daily default and explicit mode=daily are identical and carry no emergency fields
        a = client.get("/api/v1/ext/standards/evaluate", params={"scale": "ilce"}).json()
        b = client.get("/api/v1/ext/standards/evaluate", params={"scale": "ilce", "mode": "daily"}).json()
        a.pop("provenance"), b.pop("provenance")
        self.assertEqual(a, b)
        self.assertNotIn("emergency", a)
        self.assertNotIn("assembly_m2_before", a["fur_totals"])
        self.assertEqual([r["id"] for r in a["rules"]],
                         ["mpyy_10", "who_9", "walk_5m", "walk_10m", "euclid_300m", "rule_3_trees", "rule_30_canopy", "size_tiers"])
        self.assertEqual(len(a["tiers"]), 4)
        rules_daily = client.get("/api/v1/ext/standards/rules").json()
        self.assertNotIn("mode", rules_daily)
        # emergency rules in daily mode are rejected
        self.assertEqual(client.get("/api/v1/ext/standards/evaluate",
                                    params={"rules": json.dumps({"afad_1_5": 2})}).status_code, 422)

    def test_edited_threshold_labels_disabled_rules_and_no_rules(self):
        """Regression: an edited afad_1_5 kept the "1,5 m²/kişi" label; disabled rules were still counted;
        with no combined rule active "all" reported no_data=391 instead of "no active rule"."""
        res = client.get("/api/v1/ext/standards/evaluate",
                         params={"scale": "ilce", "mode": "emergency", "rules": json.dumps({"afad_1_5": 2.0})}).json()
        r15 = next(r for r in res["rules"] if r["id"] == "afad_1_5")
        self.assertIn("2 m²/kişi", r15["title_tr"])
        self.assertNotIn("1,5 m²/kişi", r15["title_tr"])
        self.assertIn("2 m²/person", r15["title_en"])
        self.assertTrue(r15["threshold_edited"])
        ld = res["largest_deficits"]
        self.assertIn("2 m²/kişi", ld["note_tr"])
        self.assertNotIn("1,5", ld["note_tr"])
        self.assertEqual(ld["threshold"], 2.0)

        off = client.get("/api/v1/ext/standards/evaluate",
                         params={"scale": "ilce", "mode": "emergency", "rules": json.dumps({"afad_1_5": {"enabled": False}})}).json()
        cc = off["fur_totals"]["compliance_counts"]
        self.assertEqual(cc["afad_1_5"]["status"], "disabled")
        self.assertIsNone(cc["afad_1_5"]["meets_before"])
        self.assertEqual(off["largest_deficits"]["status"], "rule_disabled")
        self.assertEqual(off["largest_deficits"]["mahalle"], [])
        self.assertEqual(cc["all"]["n_rules"], 2)

        all_off = {rid: {"enabled": False} for rid in ("afad_1_5", "ewalk_5m", "ewalk_10m")}
        none = client.get("/api/v1/ext/standards/evaluate",
                          params={"scale": "ilce", "mode": "emergency", "rules": json.dumps(all_off)}).json()
        a = none["fur_totals"]["compliance_counts"]["all"]
        self.assertEqual(a["n_rules"], 0)
        self.assertEqual(a["status"], "no_rules")
        self.assertIsNone(a["no_data"])


class StandardsMissingDeficitTests(unittest.TestCase):
    """Regression: deficit sums zero-filled unknown mahalle values (or 0.0)."""

    def test_deficit_sum_null_when_any_populated_unknown(self):
        from engine.ext_standards import _compliance_counts, _deficit_sums

        rows = [
            {"pop": 100.0, "deficit_m2_afad_1_5_before": 10.0, "deficit_m2_afad_1_5_after": 5.0},
            {"pop": 50.0, "deficit_m2_afad_1_5_before": None, "deficit_m2_afad_1_5_after": None},
            {"pop": None, "deficit_m2_afad_1_5_before": None, "deficit_m2_afad_1_5_after": None},
        ]
        out = _deficit_sums(rows, ("afad_1_5",))
        self.assertIsNone(out["mahalle_deficit_sum_afad_1_5_before"])
        self.assertIsNone(out["mahalle_deficit_sum_afad_1_5_after"])
        self.assertEqual(out["mahalle_deficit_sum_afad_1_5_n_missing"], 1)
        ok = _deficit_sums([rows[0], rows[2]], ("afad_1_5",))
        self.assertEqual(ok["mahalle_deficit_sum_afad_1_5_before"], 10.0)
        self.assertEqual(ok["mahalle_deficit_sum_afad_1_5_n_missing"], 0)
        # disabled rule not counted; no combined rule -> no_rules
        crow = [{"compliant_x_before": True, "compliant_x_after": True, "compliant_all_before": None, "compliant_all_after": None}]
        cc = _compliance_counts(crow, ("x",), {"x": {"enabled": False}}, 0)
        self.assertEqual(cc["x"]["status"], "disabled")
        self.assertEqual(cc["all"]["status"], "no_rules")

    def test_parse_rules_retitles_every_edited_threshold(self):
        rules = {r["id"]: r for r in parse_rules({"afad_1_0": 0.75, "ewalk_5m": 420}, "emergency")}
        self.assertIn("0,75 m²/kişi", rules["afad_1_0"]["title_tr"])
        self.assertIn("7 dk", rules["ewalk_5m"]["title_tr"])
        self.assertIn("7 min", rules["ewalk_5m"]["title_en"])
        daily = {r["id"]: r for r in parse_rules({"mpyy_10": 12}, "daily")}
        self.assertIn("12 m²/kişi", daily["mpyy_10"]["title_tr"])
        self.assertNotIn("threshold_edited", {r["id"]: r for r in parse_rules(None, "emergency")}["afad_1_5"])


if __name__ == "__main__":
    unittest.main()


class StandardsJsStaticTests(unittest.TestCase):
    """Regression: KPI titles hard-coded "1,5 m²/kişi" and deficit KPIs zero-filled unknown sums (|| 0)."""

    JS = PLATFORM / "static" / "ext" / "standards.js"

    def test_node_check(self):
        import subprocess

        try:
            res = subprocess.run(["node", "--check", str(self.JS)], capture_output=True, text=True, timeout=60)
        except FileNotFoundError:  # pragma: no cover
            self.skipTest("node unavailable")
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_kpi_titles_from_threshold_and_no_zero_fill(self):
        src = self.JS.read_text(encoding="utf-8")
        self.assertNotIn('"1,5 m²/kişi mahalle', src)
        self.assertNotIn("at 1.5 m²/person", src)
        self.assertIn('"std.e.k.deficit": "{thr} m²/kişi', src)
        self.assertIn('t("std.e.k.deficit", { thr: thr15 })', src)
        start, end = src.index("function kpisEmergency("), src.index("function pane(")
        kpi = src[start:end]
        self.assertNotIn("deficit_sum_afad_1_5_${suf}`] || 0", kpi)
        self.assertNotIn("(defA || 0)", kpi)
        self.assertNotIn("mahalle_deficit_sum_mpyy_10_after || 0", kpi)
        self.assertIn("std.k.no_rules", kpi + src[src.index("const compOf"):src.index("const compOf") + 400])
        tr = src[src.index("tr: {"):src.index("en: {")]
        en = src[src.index("en: {"):]
        for key in ("std.k.no_rules", "std.k.rule_off", "std.k.def_missing"):
            self.assertIn(f'"{key}"', tr)
            self.assertIn(f'"{key}"', en)
