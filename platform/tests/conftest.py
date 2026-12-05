"""Skip guards for tests that need the private study data.

The public release ships code only. Tests listed in ``STUDY_DATA_TESTS`` read the İzmir study inputs
(the platform's ``data/paper01`` copies, the thesis data repository and the published final runs),
which belong to their owners and are not distributed. They are skipped, with the reason, when any of
these inputs is missing; set ``PARETIZ_REQUIRE_STUDY_DATA=1`` to make a missing input an error instead.

Locations (same resolution as the application):

* ``PARETIZ_DATA_ROOT``      root holding ``03_data_repository/`` and ``06_analysis_outputs/``
                             (default: the repository checkout);
* ``platform/data/paper01``  the platform's read-only copies of the Paper 01 derivatives;
* ``PARETIZ_PUBLISHED_DIR``  published final runs (default ``platform/.local/published``).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

PLATFORM = Path(__file__).resolve().parents[1]
DATA_ROOT = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or PLATFORM.parent).expanduser()
PUBLISHED = Path(os.environ.get("PARETIZ_PUBLISHED_DIR", "").strip() or PLATFORM / ".local" / "published").expanduser()

STUDY_INPUTS = {
    "platform/data/paper01": PLATFORM / "data" / "paper01" / "a01_fur_mahalle.parquet",
    "03_data_repository": DATA_ROOT / "03_data_repository" / "02_interim" / "paper01",
    "06_analysis_outputs": DATA_ROOT / "06_analysis_outputs" / "tables",
    "published final runs": PUBLISHED / "manifest.json",
}

#: Tests that read the private study inputs (node ids relative to platform/tests).
STUDY_DATA_TESTS = frozenset({
    "test_api_intelligence.py::IntelligenceAPITests::test_catalog",
    "test_api_intelligence.py::IntelligenceAPITests::test_connect_guardrail",
    "test_api_intelligence.py::IntelligenceAPITests::test_spatial_gini",
    "test_api_intelligence.py::IntelligenceAPITests::test_units",
    "test_api_pilot_adapter.py::PilotApiAdapterTests::test_units_projection_is_bounded_and_has_no_geometry",
    "test_engine.py::DashboardTests::test_pareto_rows_have_honest_note_and_bound",
    "test_engine.py::DashboardTests::test_reproducibility_projection_excludes_raw_sources",
    "test_engine.py::SpatialTests::test_candidate_response_respects_limit",
    "test_engine.py::SpatialTests::test_layer_bbox_and_data_health_are_explicit",
    "test_engine.py::SpatialTests::test_layer_catalog_exposes_local_vectors_without_live_osm_dependencies",
    "test_engine.py::SpatialTests::test_layer_pagination_and_schema_are_bounded",
    "test_engine.py::SpatialTests::test_layer_with_bbox_includes_epsg5253_analytical_bbox",
    "test_engine.py::SpatialTests::test_mahalle_context_cache_hit",
    "test_engine.py::SpatialTests::test_mahalle_context_uses_real_intersections",
    "test_engine.py::SpatialTests::test_real_mahalle_profile_and_ranking",
    "test_engine.py::SpatialTests::test_study_area_is_4326_and_has_all_mahalle",
    "test_engine.py::SpatialTests::test_truncated_building_bbox_prioritizes_viewport_center",
    "test_ext_atlas.py::AtlasJobCapTests::test_http_429_with_retry_after_and_status_counts",
    "test_ext_catalog.py::CatalogApiTests::test_catalogue_non_empty_with_all_kinds",
    "test_ext_catalog.py::CatalogApiTests::test_diri_attribution_is_ibb_and_never_forbidden_names",
    "test_ext_catalog.py::CatalogApiTests::test_item_detail_sha_readers_actions",
    "test_ext_catalog.py::CatalogApiTests::test_layers_from_map_catalogue_are_listed",
    "test_ext_catalog.py::CatalogApiTests::test_query_filters",
    "test_ext_catalog.py::CatalogApiTests::test_status_counts",
    "test_ext_catalog.py::CatalogApiTests::test_tf_table_schema",
    "test_ext_coolwalk.py::CoolWalkValidationTests::test_422",
    "test_ext_districts.py::RouteTests::test_eleven_rows_alphabetical",
    "test_ext_districts.py::RouteTests::test_errors",
    "test_ext_districts.py::RouteTests::test_exports",
    "test_ext_districts.py::RouteTests::test_geojson",
    "test_ext_districts.py::RouteTests::test_portfolio_delta_and_percentiles",
    "test_ext_districts.py::RouteTests::test_solution_without_allocation",
    "test_ext_districts.py::RouteTests::test_status",
    "test_ext_districts.py::RouteTests::test_status_quo_nulls",
    "test_ext_districts.py::RouteTests::test_sums_match_fur_totals",
    "test_ext_importer.py::ImporterExtensionAPITests::test_zonal_count_inside_konak_and_near_parks",
    "test_ext_notes.py::NotesHttpTests::test_exports_and_heat_and_categories",
    "test_ext_radial.py::RadialAPITests::test_districts",
    "test_ext_radial.py::RadialAPITests::test_hierarchy_covers_all_mahalle_and_keeps_nulls",
    "test_ext_radial.py::RadialAPITests::test_hierarchy_etag_revalidates",
    "test_ext_radial.py::RadialAPITests::test_meta",
    "test_ext_radial.py::RadialAPITests::test_profile_and_profiles",
    "test_ext_radial.py::RadialAPITests::test_unknown_metric_and_unit",
    "test_ext_scenario.py::ValidationTests::test_422",
    "test_ext_sheets.py::PureTests::test_text_with_missing_values",
    "test_ext_spatial.py::SpatialExtensionAPITests::test_band_coverage_nested",
    "test_ext_spatial.py::SpatialExtensionAPITests::test_gaps_mahalle",
    "test_ext_spatial.py::SpatialExtensionAPITests::test_hotspot_mahalle",
    "test_ext_spatial.py::SpatialExtensionAPITests::test_zonal_buffer_and_polygon",
    "test_ext_spatial.py::SpatialExtensionAPITests::test_zonal_outside_study_area_keeps_nulls",
    "test_ext_webgis.py::OgcApiTests::test_collections_list_and_metadata",
    "test_ext_webgis.py::OgcApiTests::test_csv_and_geojson_exports",
    "test_ext_webgis.py::OgcApiTests::test_geopackage_has_analytic_and_web_layers",
    "test_ext_webgis.py::OgcApiTests::test_items_paging_bbox_and_links",
    "test_ext_webgis.py::OgcApiTests::test_manifest_icon_and_search_index",
    "test_ext_webgis.py::OgcApiTests::test_missing_values_are_null_not_fabricated",
    "test_ext_webgis.py::OgcApiTests::test_single_item_and_errors",
    "test_ext_whatif.py::WhatIfApiTests::test_comb_polygon_is_fast_422",
    "test_ext_whatif.py::WhatIfApiTests::test_outside_study_area_is_422",
    "test_ext_whatif.py::WhatIfApiTests::test_too_large_is_422",
    "test_final_runs.py::PublishVerifyTests::test_paper01_manifest_verifies",
    "test_network_od.py::RealDataSmokeTests::test_small_real_a06_a03_a10_smoke",
    "test_paper_intelligence.py::test_catalog_exposes_real_paper_units_and_turkish_interventions",
    "test_paper_intelligence.py::test_connect_candidates_remain_diagnostic_until_network_recalculation",
    "test_paper_intelligence.py::test_grid_inequality_uses_only_populated_cells",
    "test_paper_intelligence.py::test_grid_map_universe_is_populated_and_uses_robust_colour_breaks",
    "test_paper_intelligence.py::test_h3_inequality_excludes_only_null_metric_cells",
    "test_paper_intelligence.py::test_true_h3_cover_retains_null_cells_and_covers_entire_fur",
    "test_paper_intelligence.py::test_units_return_real_epsg_4326_geojson_with_5253_analysis_contract",
    "test_pilot.py::PilotRealSmokeTests::test_kultur_small_real_pilot_is_explicitly_not_thesis_result",
    "test_pilot.py::PilotRealSmokeTests::test_planning_mode_and_manifest_hashes_in_pilot",
    "test_pilot.py::PilotRealSmokeTests::test_wheelchair_block_is_carried_without_fabricated_routing",
})


def missing_study_inputs() -> list[str]:
    return [name for name, path in STUDY_INPUTS.items() if not path.exists()]


def pytest_collection_modifyitems(config, items):
    missing = missing_study_inputs()
    if not missing:
        return
    if os.environ.get("PARETIZ_REQUIRE_STUDY_DATA") == "1":
        raise pytest.UsageError("PARETIZ_REQUIRE_STUDY_DATA=1 but study inputs are missing: " + ", ".join(missing))
    marker = pytest.mark.skip(reason="needs the private study data (missing: " + ", ".join(missing) + ")")
    for item in items:
        rel = item.nodeid.replace("\\", "/").split("platform/tests/", 1)[-1]
        if rel in STUDY_DATA_TESTS:
            item.add_marker(marker)
