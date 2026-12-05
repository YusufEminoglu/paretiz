"""2026-11 scope cut guards: out-of-scope modules stay archived, synthetic demo inputs stay out of the UI."""

from pathlib import Path
import importlib
import re
import sys
import unittest

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

ARCHIVED_MODULES = (
    "space_syntax analytics_advanced mcda_advanced mcda_sensitivity scenarios_advanced network_analytics "
    "spatial_bivariate spatial_point_pattern evacuation_abm spatial_regression augmecon2 robust_portfolio ml "
    "multi_hazard spatial_econometrics ecological_connectivity multimodal_mobility natural_capital xai_participatory "
    "hydrology_sponge health_epidemiology digital_twin_telemetry urban_morphology_lcz wef_circular_nexus "
    "nsga3_spatial_equity nsga3_spea2 acoustic_ecology geomorphology_slope urban_ca_sprawl"
).split()
ARCHIVED_ROUTES = [
    ("post", "/api/v1/network/space-syntax"), ("post", "/api/v1/simulation/evacuation-abm"),
    ("post", "/api/v1/equity-opt/5objective-nsga3"), ("post", "/api/v1/morphology/lcz-classify"),
    ("post", "/api/v1/exact-reference/augmecon2"), ("post", "/api/v1/robust/minimax-regret"),
    ("get", "/api/v1/mcda/personas"), ("post", "/api/v1/hydrology/dynamic-hydrograph"),
    ("post", "/api/v1/ca-sprawl/simulate"), ("post", "/api/v1/ml/street-embeddings"),
]


class ScopeCutTests(unittest.TestCase):
    def test_archived_modules_are_not_importable_from_engine(self):
        for name in ARCHIVED_MODULES:
            self.assertFalse((PLATFORM / "engine" / f"{name}.py").exists(), name)
            if (PLATFORM / "_archive").is_dir():   # the public release ships without the _archive/ folder
                self.assertTrue((PLATFORM / "_archive" / "engine" / (name if name == "ml" else f"{name}.py")).exists(), name)
            with self.assertRaises(ModuleNotFoundError):
                importlib.import_module(f"engine.{name}")

    def test_kept_code_does_not_reference_archived_modules(self):
        pattern = re.compile(r"\b(?:from|import)\s+(?:engine\.|\.)(%s)\b" % "|".join(ARCHIVED_MODULES))
        for folder in ("engine", "api", "etl"):
            for path in (PLATFORM / folder).glob("*.py"):
                self.assertIsNone(pattern.search(path.read_text(encoding="utf-8")), f"{path.name} imports archived code")

    @unittest.skipUnless((PLATFORM / "_archive").is_dir(), "_archive/ is not part of the public release")
    def test_archived_tests_are_outside_the_default_suite(self):
        default = {p.name for p in (PLATFORM / "tests").glob("test_*.py")}
        archived = {p.name for p in (PLATFORM / "_archive" / "tests").glob("test_*.py")}
        self.assertTrue(archived)
        self.assertFalse(default & (archived - {"test_mcda_api.py"}))

    def test_archived_routes_answer_404(self):
        try:
            from fastapi.testclient import TestClient
            from api.main import create_app
        except (ImportError, RuntimeError):
            self.skipTest("FastAPI / TestClient unavailable")
        client = TestClient(create_app())
        for method, route in ARCHIVED_ROUTES:
            response = getattr(client, method)(route, **({"json": {}} if method == "post" else {}))
            self.assertEqual(response.status_code, 404, route)
            self.assertIn("arşiv", response.json()["detail"])

    def test_ui_has_no_archived_entry_points(self):
        html = (PLATFORM / "static" / "index.html").read_text(encoding="utf-8")
        config = (PLATFORM / "static" / "config.js").read_text(encoding="utf-8")
        for marker in ("cardLisa", "cardAbm", "cardMhvci", "cardPci", "cardSpaceSyntax", "spaceSyntaxDrawer", "btnRunAugmecon2",
                       "btnRunRobustMinimax", "btnRunMonteCarlo", "mcdaPersonaSelect", "data-tool=\"allanalytics\"", "btnExactCompare"):
            self.assertNotIn(marker, html, marker)
        for endpoint in ("space-syntax", "evacuation-abm", "augmecon2", "minimax-regret", "lcz-classify", "ca-sprawl", "mcda/personas", "mcda/vikor"):
            self.assertNotIn(endpoint, config, endpoint)

    def test_ui_carries_no_hard_coded_demo_inputs_or_results(self):
        app = (PLATFORM / "static" / "app.js").read_text(encoding="utf-8")
        html = (PLATFORM / "static" / "index.html").read_text(encoding="utf-8")
        for forbidden in ("sampleDemands", "sampleAllocs", "demand_coords: {", '{ id: "d1", demand:', "KARABAGLAR|ESENYALI",
                          "10/10 Denetlendi", "Karabağlar (Örnek)"):
            self.assertNotIn(forbidden, app, forbidden)
        for fabricated in ("CR = 0.042", "%92.4", "[0.18, 0.62]", "Yüksek (%84 Güven)"):
            self.assertNotIn(fabricated, html, fabricated)
        # Objectives are never zero-filled when missing.
        self.assertNotRegex(app, r"objectives\?\.\[\d\]\s*\?\?\s*0\b")
        self.assertNotRegex(app, r"cvar_access_cost_p90\s*\?\?\s*0\b")

    def test_terrain_toggle_no_longer_references_undefined_variable(self):
        app = (PLATFORM / "static" / "app.js").read_text(encoding="utf-8")
        block = app[app.index('$("#tool3dTerrain")'):app.index("let extrusionActive")]
        self.assertNotIn("tool ===", block)
        self.assertIn("mapLibre.setTerrain(null)", block)


if __name__ == "__main__":
    unittest.main()
