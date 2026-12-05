"""Spatial Allocation Vector & Flowline Generation for PARETİZ SDSS.

Constructs GeoJSON LineString flowlines and Point geometries for visualising
building-to-park assignments and unsatisfied demand clusters.
Coordinates are projected from EPSG:5253 to EPSG:4326 for web viewing.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence


def _get_transformer_5253_to_4326():
    try:
        from pyproj import Transformer
        return Transformer.from_crs("EPSG:5253", "EPSG:4326", always_xy=True)
    except ImportError:
        return None


def transform_point_5253_to_4326(x: float, y: float) -> tuple[float, float]:
    """Transform metric EPSG:5253 (TUREF / TM27) coordinates to WGS84 EPSG:4326 (lon, lat)."""
    transformer = _get_transformer_5253_to_4326()
    if transformer is not None:
        lon, lat = transformer.transform(x, y)
        return float(lon), float(lat)
    # Approximate linear fallback for Izmir central grid if pyproj is absent
    # Valid only as a lightweight fallback for tests; TM27 uses a 500,000 m false easting.
    lon = 27.0 + (x - 500000.0) / 88000.0
    lat = 38.4 + (y - 4250000.0) / 111000.0
    return round(lon, 6), round(lat, 6)


def build_allocation_flowlines_geojson(
    demand_coords: Mapping[str, tuple[float, float]],
    facility_coords: Mapping[str, tuple[float, float]],
    allocations: Sequence[tuple[str, str, float, float]],  # (demand_id, facility_id, flow_pop, cost_s)
    *,
    profile_id: str = "adult",
) -> dict[str, Any]:
    """Generate GeoJSON FeatureCollection of LineStrings representing allocation flows."""
    features = []
    for demand_id, facility_id, flow_pop, cost_s in allocations:
        if flow_pop <= 1e-6:
            continue
        d_pt = demand_coords.get(demand_id)
        f_pt = facility_coords.get(facility_id)
        if not d_pt or not f_pt:
            continue

        d_lon, d_lat = transform_point_5253_to_4326(d_pt[0], d_pt[1])
        f_lon, f_lat = transform_point_5253_to_4326(f_pt[0], f_pt[1])

        features.append({
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[d_lon, d_lat], [f_lon, f_lat]],
            },
            "properties": {
                "demand_id": demand_id,
                "facility_id": facility_id,
                "flow_pop": round(float(flow_pop), 2),
                "cost_s": round(float(cost_s), 1),
                "profile_id": profile_id,
            },
        })

    return {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
        "features": features,
    }


def build_unmet_demand_geojson(
    demand_coords: Mapping[str, tuple[float, float]],
    unmet_demands: Sequence[tuple[str, float, float]],  # (demand_id, unmet_pop, vulnerability_weight)
) -> dict[str, Any]:
    """Generate GeoJSON FeatureCollection of Points representing unmet demand locations."""
    features = []
    for demand_id, unmet_pop, vuln_weight in unmet_demands:
        if unmet_pop <= 1e-6:
            continue
        pt = demand_coords.get(demand_id)
        if not pt:
            continue

        lon, lat = transform_point_5253_to_4326(pt[0], pt[1])
        weighted_unmet = unmet_pop * vuln_weight
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [lon, lat],
            },
            "properties": {
                "demand_id": demand_id,
                "unmet_pop": round(float(unmet_pop), 2),
                "vulnerability_weight": round(float(vuln_weight), 2),
                "weighted_unmet": round(float(weighted_unmet), 2),
            },
        })

    return {
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
        "features": features,
    }
