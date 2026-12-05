"""Scientific contracts for network service areas, audited 2SFCA and H3."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine.accessibility import (
    aggregate_diri_to_h3,
    calculate_diri_network_2sfca,
    calculate_network_service_area,
    prepare_network_e2sfca_surface,
)


def test_diri_2sfca_uses_diri_park_supply_and_network_distance() -> None:
    roads = [{
        "type": "Feature",
        "properties": {},
        "geometry": {"type": "LineString", "coordinates": [[27.140, 38.420], [27.143, 38.420]]},
    }]
    demand = {"type": "FeatureCollection", "features": [{
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [[[27.1424, 38.4199], [27.1426, 38.4199], [27.1426, 38.4201], [27.1424, 38.4201], [27.1424, 38.4199]]]},
        "properties": {"grid_id": "d1", "population_2024_dasymetric": 100},
    }]}
    parks = {"type": "FeatureCollection", "features": [{
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [[[27.1404, 38.4199], [27.1406, 38.4199], [27.1406, 38.4201], [27.1404, 38.4201], [27.1404, 38.4199]]]},
        "properties": {"area_m2": 1000},
    }]}
    result = calculate_diri_network_2sfca(demand, parks, roads, 400)
    assert result["properties"]["analysis_type"] == "diri_measured_network_2sfca"
    assert "DİRİ" in result["properties"]["source"]
    assert result["features"][0]["properties"]["access_m2_per_person"] == 10.0


def test_service_area_uses_connected_network_and_segment_snap() -> None:
    roads = [
        {
            "type": "Feature",
            "properties": {"slope_pct_mean_abs": 1.0},
            "geometry": {
                "type": "LineString",
                "coordinates": [[27.130, 38.420], [27.140, 38.420], [27.150, 38.420]],
            },
        },
        {
            "type": "Feature",
            "properties": {"slope_pct_mean_abs": 1.0},
            "geometry": {
                "type": "LineString",
                "coordinates": [[27.140, 38.415], [27.140, 38.420], [27.140, 38.425]],
            },
        },
    ]
    result = calculate_network_service_area(
        [27.138, 38.420], roads, profile_id="adult", intervals_min=[5, 10]
    )
    assert result["properties"]["is_network_service_area"] is True
    assert result["properties"]["snap_distance_m"] < 0.2
    assert result["properties"]["reachable_nodes"] > 1
    assert any(feature["properties"]["analysis_role"] == "reachable_network" for feature in result["features"])
    assert result["properties"]["is_fixed_road_buffer"] is False
    assert "alpha-shape" in result["properties"]["method"]
    assert result["properties"]["polygon_method"] == "network_time_alpha_shape"
    service_features = [feature for feature in result["features"] if feature["properties"]["analysis_role"] == "service_area"]
    assert service_features
    assert all(feature["properties"]["geometry_method"] == "network_time_alpha_shape" for feature in service_features)


def test_audited_2sfca_normalization_has_no_euclidean_claim() -> None:
    collection = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [[[27.1, 38.4], [27.11, 38.4], [27.11, 38.41], [27.1, 38.4]]]},
            "properties": {
                "grid_id": "g1",
                "population_2024_dasymetric": 100.0,
                "green_2sfca_network_available_flag": 1,
                "green_2sfca_network_snap_distance_m": 4.0,
                "green_2sfca_800m_access_m2_per_person": 7.5,
                "green_2sfca_800m_accessible_supply_count": 2,
            },
        }],
    }
    result = prepare_network_e2sfca_surface(collection, 800)
    assert result["properties"]["is_network_2sfca"] is True
    assert result["properties"]["population_weighted_mean_m2_per_person"] == 7.5
    assert result["features"][0]["properties"]["access_m2_per_person"] == 7.5


def test_diri_values_are_indexed_to_real_h3_cells() -> None:
    collection = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [[[27.14, 38.42], [27.141, 38.42], [27.141, 38.421], [27.14, 38.421], [27.14, 38.42]]]},
            "properties": {"cvi": 0.65},
        }],
    }
    result = aggregate_diri_to_h3(collection, metric="cvi", resolution=9)
    assert result["properties"]["index_system"] == "H3"
    assert result["properties"]["h3_cell_count"] == 1
    assert result["features"][0]["properties"]["h3_index"].startswith("89")


class AccessibilityContractTests(unittest.TestCase):
    """unittest wrapper: these contracts were pytest-only and silently skipped by discover."""


for _name, _func in list(globals().items()):
    if _name.startswith("test_") and callable(_func):
        setattr(AccessibilityContractTests, _name, (lambda f: lambda self: f())(_func))
