"""Measured-network accessibility surfaces and genuine H3 aggregation.

All distance and polygon operations are performed in TUREF / TM27
(EPSG:5253). GeoJSON is converted to WGS84 only for browser display.
"""

from __future__ import annotations

import heapq
import math
from collections import defaultdict
from typing import Any, Sequence

from .mobility import PROFILES, edge_cost
from .zero2route3d import epsg5253_to_wgs84, metric_distance_m, wgs84_to_epsg5253


H3_METRICS = {
    "cvi": "Birleşik kırılganlık",
    "pvi_on": "Fiziksel kırılganlık",
    "svi_on": "Sosyal kırılganlık",
    "env_on": "Çevresel kırılganlık",
    "eci_on": "Ekonomik kırılganlık",
}


def _number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _line_parts(geometry: dict[str, Any]) -> list[list[list[float]]]:
    coordinates = geometry.get("coordinates") or []
    if geometry.get("type") == "LineString":
        return [coordinates]
    if geometry.get("type") == "MultiLineString":
        return coordinates
    return []


def _project_point_to_edge(
    point: tuple[float, float], first: tuple[float, float], second: tuple[float, float]
) -> tuple[float, tuple[float, float], float]:
    px, py = wgs84_to_epsg5253(*point)
    ax, ay = wgs84_to_epsg5253(*first)
    bx, by = wgs84_to_epsg5253(*second)
    dx, dy = bx - ax, by - ay
    denominator = dx * dx + dy * dy
    fraction = 0.0 if denominator <= 0 else max(
        0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denominator)
    )
    x, y = ax + fraction * dx, ay + fraction * dy
    return math.hypot(px - x, py - y), epsg5253_to_wgs84(x, y), fraction


def _network_isochrone_surface(line_geometries: Sequence[Any]) -> tuple[Any, str, int]:
    """Build an alpha-shape isochrone from reachable network support points.

    A fixed road buffer is not a service-area polygon. This helper samples the
    actually reachable portions of the network, triangulates those support
    points and retains only short urban-network triangles. The result is a
    continuous time-elevation surface while the source network remains a
    separate evidence layer. A sparse one-dimensional network uses an explicit
    fallback corridor and reports that fallback in metadata.
    """
    from shapely.geometry import MultiPoint
    from shapely.ops import triangulate, unary_union

    points = []
    for line in line_geometries:
        if line.is_empty:
            continue
        sample_count = max(1, int(math.ceil(line.length / 45.0)))
        points.extend(line.interpolate(index / sample_count, normalized=True) for index in range(sample_count + 1))
    if len(points) >= 3:
        triangles = triangulate(MultiPoint(points))
        accepted = []
        for triangle in triangles:
            coords = list(triangle.exterior.coords)[:3]
            longest = max(
                math.hypot(coords[i][0] - coords[j][0], coords[i][1] - coords[j][1])
                for i, j in ((0, 1), (1, 2), (2, 0))
            )
            if longest <= 240.0:
                accepted.append(triangle)
        if accepted:
            # A light morphological close removes triangulation pinholes without
            # reverting to a line-buffer cartography.
            surface = unary_union(accepted).buffer(14.0, cap_style="round").buffer(-6.0)
            surface = surface.buffer(0).simplify(8.0, preserve_topology=True)
            if not surface.is_empty:
                return surface, "network_time_alpha_shape", len(points)
    fallback = unary_union(line_geometries).buffer(35.0, cap_style="round")
    return fallback.buffer(0).simplify(8.0, preserve_topology=True), "sparse_network_corridor_fallback", len(points)


def calculate_network_service_area(
    center: Sequence[float],
    road_features: Sequence[dict[str, Any]],
    *,
    profile_id: str = "adult",
    intervals_min: Sequence[float] = (5.0, 10.0, 15.0),
    max_snap_distance_m: float = 350.0,
) -> dict[str, Any]:
    """Return Dijkstra-reachable road corridors for one clicked location."""
    if profile_id not in PROFILES:
        raise ValueError(f"Unknown mobility profile: {profile_id}")
    intervals = sorted({float(value) for value in intervals_min})
    if not intervals or intervals[0] <= 0 or intervals[-1] > 30:
        raise ValueError("intervals_min must contain values between 0 and 30 minutes.")
    if len(center) < 2:
        raise ValueError("center must be a WGS84 [lon, lat] coordinate.")
    origin = (float(center[0]), float(center[1]))

    adjacency: dict[tuple[float, float], list[tuple[tuple[float, float], float]]] = defaultdict(list)
    segments: list[tuple[tuple[float, float], tuple[float, float], float]] = []
    profile = PROFILES[profile_id]
    for feature in road_features:
        properties = feature.get("properties") or {}
        slope = _number(properties.get("slope_pct_mean_abs"))
        if profile_id not in {"wheelchair", "stroller"} and slope is not None:
            slope = min(slope, profile.max_slope_pct)
        for coordinates in _line_parts(feature.get("geometry") or {}):
            for raw_first, raw_second in zip(coordinates, coordinates[1:]):
                first = (round(float(raw_first[0]), 6), round(float(raw_first[1]), 6))
                second = (round(float(raw_second[0]), 6), round(float(raw_second[1]), 6))
                length_m = metric_distance_m(*first, *second)
                if length_m < 0.5:
                    continue
                cost = edge_cost(
                    profile_id,
                    length_m=length_m,
                    slope_pct=slope,
                    steps=0,
                    surface_quality="good",
                    thermal_index=0.4,
                    shade_index=0.5,
                )
                if not cost.traversable or cost.weighted_cost_s is None:
                    continue
                weight_s = float(cost.weighted_cost_s)
                adjacency[first].append((second, weight_s))
                adjacency[second].append((first, weight_s))
                segments.append((first, second, weight_s))
    if not segments:
        raise ValueError("Gerçek yol ağı servis alanı için kullanılabilir segment içermiyor.")

    snap_distance, snapped, fraction, segment_index = min(
        (*_project_point_to_edge(origin, first, second), index)
        for index, (first, second, _) in enumerate(segments)
    )
    if snap_distance > max_snap_distance_m:
        raise ValueError(
            f"Seçilen merkez gerçek yol ağına {snap_distance:.1f} m uzakta; "
            f"izin verilen üst sınır {max_snap_distance_m:.0f} m."
        )
    first, second, segment_weight = segments[segment_index]
    start = (round(snapped[0], 8), round(snapped[1], 8))
    adjacency[start].append((first, segment_weight * fraction))
    adjacency[start].append((second, segment_weight * (1.0 - fraction)))
    adjacency[first].append((start, segment_weight * fraction))
    adjacency[second].append((start, segment_weight * (1.0 - fraction)))

    max_seconds = intervals[-1] * 60.0
    distances: dict[tuple[float, float], float] = {start: 0.0}
    queue: list[tuple[float, tuple[float, float]]] = [(0.0, start)]
    while queue:
        cost_s, node = heapq.heappop(queue)
        if cost_s != distances.get(node) or cost_s > max_seconds:
            continue
        for neighbor, edge_seconds in adjacency.get(node, ()):
            candidate = cost_s + edge_seconds
            if candidate <= max_seconds and candidate < distances.get(neighbor, math.inf):
                distances[neighbor] = candidate
                heapq.heappush(queue, (candidate, neighbor))

    try:
        from pyproj import Transformer
        from shapely.geometry import LineString, mapping
        from shapely.ops import transform, unary_union
    except ImportError as exc:
        raise RuntimeError("Network service-area geometry requires shapely and pyproj.") from exc
    to_wgs84 = Transformer.from_crs(5253, 4326, always_xy=True)

    features: list[dict[str, Any]] = []
    maximum_lines: list[list[list[float]]] = []
    surface_methods: list[str] = []
    for interval in reversed(intervals):
        threshold = interval * 60.0
        line_geometries = []
        display_lines: list[list[list[float]]] = []
        for first, second, weight_s in segments:
            if weight_s <= 0:
                continue
            d_first = distances.get(first, math.inf)
            d_second = distances.get(second, math.inf)
            cover_from_first = max(0.0, min(1.0, (threshold - d_first) / weight_s))
            cover_from_second = max(0.0, min(1.0, (threshold - d_second) / weight_s))
            ranges: list[tuple[float, float]] = []
            if cover_from_first > 0:
                ranges.append((0.0, cover_from_first))
            if cover_from_second > 0:
                ranges.append((1.0 - cover_from_second, 1.0))
            if len(ranges) == 2 and ranges[0][1] >= ranges[1][0]:
                ranges = [(0.0, 1.0)]
            for low, high in ranges:
                if high - low <= 1e-6:
                    continue
                a = [first[0] + (second[0] - first[0]) * low, first[1] + (second[1] - first[1]) * low]
                b = [first[0] + (second[0] - first[0]) * high, first[1] + (second[1] - first[1]) * high]
                display_lines.append([a, b])
                line_geometries.append(LineString([wgs84_to_epsg5253(*a), wgs84_to_epsg5253(*b)]))
        if not line_geometries:
            continue
        isochrone, geometry_method, support_point_count = _network_isochrone_surface(line_geometries)
        surface_methods.append(geometry_method)
        isochrone_wgs84 = transform(to_wgs84.transform, isochrone)
        features.append(
            {
                "type": "Feature",
                "geometry": mapping(isochrone_wgs84),
                "properties": {
                    "analysis_role": "service_area",
                    "interval_min": interval,
                    "reachable_edge_parts": len(display_lines),
                    "profile_id": profile_id,
                    "geometry_method": geometry_method,
                    "support_point_count": support_point_count,
                },
            }
        )
        if interval == intervals[-1]:
            maximum_lines = display_lines

    features.append(
        {
            "type": "Feature",
            "geometry": {"type": "MultiLineString", "coordinates": maximum_lines},
            "properties": {
                "analysis_role": "reachable_network",
                "interval_min": intervals[-1],
                "profile_id": profile_id,
            },
        }
    )
    features.append(
        {
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [list(origin), list(snapped)]},
            "properties": {"analysis_role": "access_connector", "distance_m": round(snap_distance, 1)},
        }
    )
    return {
        "type": "FeatureCollection",
        "features": features,
        "properties": {
            "analysis_type": "measured_road_network_service_area",
            "is_network_service_area": True,
            "method": "profile-weighted Dijkstra plus reachable-network alpha-shape isochrone",
            "polygon_method": (
                surface_methods[0]
                if surface_methods and len(set(surface_methods)) == 1
                else "mixed_network_time_surface"
            ),
            "polygon_method_note": "Seyrek ağlarda koridor geri dönüşü her servis alanı özelliğinde açıkça bildirilir.",
            "is_fixed_road_buffer": False,
            "profile_id": profile_id,
            "intervals_min": intervals,
            "center": list(origin),
            "snapped_center": [round(snapped[0], 7), round(snapped[1], 7)],
            "snap_distance_m": round(snap_distance, 1),
            "road_feature_count": len(road_features),
            "graph_nodes": len(adjacency),
            "graph_edges": len(segments),
            "reachable_nodes": len(distances),
            "analytical_crs": "EPSG:5253",
            "display_crs": "EPSG:4326",
        },
    }


def prepare_network_e2sfca_surface(
    collection: dict[str, Any], threshold_m: int
) -> dict[str, Any]:
    """Normalize the audited Climorfa network 2SFCA layer for the web map."""
    if threshold_m not in {400, 800, 1200}:
        raise ValueError("threshold_m must be one of 400, 800 or 1200.")
    score_key = f"green_2sfca_{threshold_m}m_access_m2_per_person"
    supply_key = f"green_2sfca_{threshold_m}m_accessible_supply_count"
    features = collection.get("features") or []
    output = []
    weighted_total = 0.0
    population_total = 0.0
    underserved_population = 0.0
    positive = 0
    for feature in features:
        properties = feature.get("properties") or {}
        score = _number(properties.get(score_key)) or 0.0
        population = _number(properties.get("population_2024_dasymetric")) or 0.0
        network_available = bool(properties.get("green_2sfca_network_available_flag"))
        if score > 0:
            positive += 1
        if score < 5:
            underserved_population += population
        weighted_total += score * population
        population_total += population
        output.append(
            {
                "type": "Feature",
                "geometry": feature.get("geometry"),
                "properties": {
                    "grid_id": properties.get("grid_id"),
                    "population": round(population, 2),
                    "access_m2_per_person": round(score, 3),
                    "accessible_supply_count": _number(properties.get(supply_key)) or 0.0,
                    "network_available": network_available,
                    "snap_distance_m": _number(properties.get("green_2sfca_network_snap_distance_m")),
                    "threshold_m": threshold_m,
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "features": output,
        "properties": {
            "analysis_type": "audited_network_2sfca",
            "is_network_2sfca": True,
            "threshold_m": threshold_m,
            "formula": "R_j=S_j/sum(P_i); A_i=sum(R_j), using planarized municipal road-network cost",
            "source": "03_processed/climorfa/grid_green_space_2sfca.gpkg",
            "feature_count": len(output),
            "positive_access_cells": positive,
            "population": round(population_total, 1),
            "population_weighted_mean_m2_per_person": round(weighted_total / population_total, 3) if population_total else 0.0,
            "underserved_population_share_pct": round(underserved_population / population_total * 100.0, 1) if population_total else 0.0,
            "analytical_crs": "EPSG:5253",
            "guardrail": "Park arzı OSM park/bahçe poligonlarına, nüfus konut kat alanı vekiline dayanır.",
        },
    }


def calculate_diri_network_2sfca(
    demand_collection: dict[str, Any],
    park_collection: dict[str, Any],
    road_features: Sequence[dict[str, Any]],
    threshold_m: int,
    *,
    max_snap_distance_m: float = 500.0,
) -> dict[str, Any]:
    """Calculate classic 2SFCA with DİRİ parks and measured municipal roads."""
    if threshold_m not in {400, 800, 1200}:
        raise ValueError("threshold_m must be one of 400, 800 or 1200.")
    try:
        from pyproj import Transformer
        from scipy.spatial import cKDTree
        from shapely.geometry import shape
        from shapely.ops import transform
    except ImportError as exc:
        raise RuntimeError("DİRİ network 2SFCA requires scipy, shapely and pyproj.") from exc

    adjacency: dict[tuple[float, float], list[tuple[tuple[float, float], float]]] = defaultdict(list)
    for feature in road_features:
        for coordinates in _line_parts(feature.get("geometry") or {}):
            for raw_first, raw_second in zip(coordinates, coordinates[1:]):
                first = (round(float(raw_first[0]), 6), round(float(raw_first[1]), 6))
                second = (round(float(raw_second[0]), 6), round(float(raw_second[1]), 6))
                distance = metric_distance_m(*first, *second)
                if distance < 0.5:
                    continue
                adjacency[first].append((second, distance))
                adjacency[second].append((first, distance))
    if not adjacency:
        raise ValueError("DİRİ 2SFCA için görünümde bağlı İBB yol segmenti bulunamadı.")

    nodes = list(adjacency)
    node_lookup = {node: index for index, node in enumerate(nodes)}
    node_xy = [wgs84_to_epsg5253(*node) for node in nodes]
    tree = cKDTree(node_xy)
    to_metric = Transformer.from_crs(4326, 5253, always_xy=True)

    def representative(feature: dict[str, Any]) -> tuple[float, float] | None:
        geometry = feature.get("geometry")
        if not geometry:
            return None
        point = shape(geometry).representative_point()
        return float(point.x), float(point.y)

    def snap(points: list[tuple[float, float]]) -> list[tuple[int, float]]:
        if not points:
            return []
        projected = [wgs84_to_epsg5253(*point) for point in points]
        distances, indices = tree.query(projected, k=1)
        return [(int(index), float(distance)) for index, distance in zip(indices, distances)]

    demand_rows = []
    for feature in demand_collection.get("features") or []:
        point = representative(feature)
        if point is None:
            continue
        properties = feature.get("properties") or {}
        population = max(0.0, _number(properties.get("population_2024_dasymetric")) or 0.0)
        demand_rows.append({"feature": feature, "point": point, "population": population})
    demand_snaps = snap([row["point"] for row in demand_rows])
    demand_by_node: dict[int, list[int]] = defaultdict(list)
    for index, (node_index, distance) in enumerate(demand_snaps):
        demand_rows[index]["snap_distance_m"] = distance
        if distance <= max_snap_distance_m:
            demand_by_node[node_index].append(index)

    park_rows = []
    for feature in park_collection.get("features") or []:
        point = representative(feature)
        if point is None:
            continue
        properties = feature.get("properties") or {}
        area = _number(properties.get("area_m2"))
        if area is None or area <= 0:
            area = float(transform(to_metric.transform, shape(feature["geometry"])).area)
        if area > 0:
            park_rows.append({"point": point, "capacity_m2": area})
    park_snaps = snap([row["point"] for row in park_rows])

    contributions: list[list[tuple[float, float]]] = [[] for _ in demand_rows]
    valid_parks = 0
    for park, (park_node_index, park_snap_distance) in zip(park_rows, park_snaps):
        if park_snap_distance > max_snap_distance_m or park_snap_distance >= threshold_m:
            continue
        valid_parks += 1
        start = nodes[park_node_index]
        cutoff = threshold_m - park_snap_distance
        distances: dict[tuple[float, float], float] = {start: 0.0}
        queue: list[tuple[float, tuple[float, float]]] = [(0.0, start)]
        reachable_demands: list[tuple[int, float]] = []
        while queue:
            network_cost, node = heapq.heappop(queue)
            if network_cost != distances.get(node) or network_cost > cutoff:
                continue
            for demand_index in demand_by_node.get(node_lookup[node], ()):
                total_cost = park_snap_distance + network_cost + demand_rows[demand_index]["snap_distance_m"]
                if total_cost <= threshold_m:
                    reachable_demands.append((demand_index, total_cost))
            for neighbor, edge_distance in adjacency.get(node, ()):
                candidate = network_cost + edge_distance
                if candidate <= cutoff and candidate < distances.get(neighbor, math.inf):
                    distances[neighbor] = candidate
                    heapq.heappush(queue, (candidate, neighbor))
        catchment_population = sum(demand_rows[index]["population"] for index, _ in reachable_demands)
        if catchment_population <= 0:
            continue
        ratio = park["capacity_m2"] / catchment_population
        for demand_index, cost in reachable_demands:
            contributions[demand_index].append((ratio, cost))

    output = []
    population_total = weighted_total = underserved_population = 0.0
    positive = 0
    for index, row in enumerate(demand_rows):
        score = sum(ratio for ratio, _ in contributions[index])
        if score > 0:
            positive += 1
        if score < 5:
            underserved_population += row["population"]
        population_total += row["population"]
        weighted_total += score * row["population"]
        output.append({
            "type": "Feature",
            "geometry": row["feature"].get("geometry"),
            "properties": {
                "grid_id": (row["feature"].get("properties") or {}).get("grid_id"),
                "population": round(row["population"], 2),
                "access_m2_per_person": round(score, 3),
                "accessible_supply_count": len(contributions[index]),
                "network_available": row.get("snap_distance_m", math.inf) <= max_snap_distance_m,
                "snap_distance_m": round(row.get("snap_distance_m", math.inf), 1),
                "threshold_m": threshold_m,
            },
        })
    return {
        "type": "FeatureCollection",
        "features": output,
        "properties": {
            "analysis_type": "diri_measured_network_2sfca",
            "is_network_2sfca": True,
            "threshold_m": threshold_m,
            "formula": "R_j=S_j/sum(P_i); A_i=sum(R_j), measured IBB road-network distance",
            "source": "DİRİ green_spaces.geojson · İBB roads · dasymetric population grid",
            "park_supply_source": "03_data_repository/01_raw/diri/green_spaces.geojson",
            "park_count": valid_parks,
            "road_feature_count": len(road_features),
            "feature_count": len(output),
            "positive_access_cells": positive,
            "population": round(population_total, 1),
            "population_weighted_mean_m2_per_person": round(weighted_total / population_total, 3) if population_total else 0.0,
            "underserved_population_share_pct": round(underserved_population / population_total * 100.0, 1) if population_total else 0.0,
            "analytical_crs": "EPSG:5253",
            "guardrail": "Park arzı yalnızca DİRİ park/bahçe poligonlarıdır; kuş uçuşu seyahat ikamesi kullanılmaz.",
        },
    }


def aggregate_diri_to_h3(
    collection: dict[str, Any], *, metric: str = "cvi", resolution: int = 9
) -> dict[str, Any]:
    """Aggregate DİRİ 150 m cells into genuine hierarchical H3 cells."""
    if metric not in H3_METRICS:
        raise ValueError(f"metric must be one of: {', '.join(H3_METRICS)}")
    if resolution not in {8, 9, 10}:
        raise ValueError("resolution must be 8, 9 or 10.")
    try:
        import h3
        from shapely.geometry import shape
    except ImportError as exc:
        raise RuntimeError("Genuine H3 analysis requires the h3 and shapely packages.") from exc

    values: dict[str, list[float]] = defaultdict(list)
    for feature in collection.get("features") or []:
        value = _number((feature.get("properties") or {}).get(metric))
        geometry = feature.get("geometry")
        if value is None or not geometry:
            continue
        point = shape(geometry).representative_point()
        values[h3.latlng_to_cell(point.y, point.x, resolution)].append(value)

    features = []
    all_values = []
    for cell_id, samples in values.items():
        mean_value = sum(samples) / len(samples)
        all_values.append(mean_value)
        boundary = [[longitude, latitude] for latitude, longitude in h3.cell_to_boundary(cell_id)]
        boundary.append(boundary[0])
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [boundary]},
                "properties": {
                    "h3_index": cell_id,
                    "h3_resolution": resolution,
                    "metric": metric,
                    "metric_label": H3_METRICS[metric],
                    "value": round(mean_value, 5),
                    "source_hex_count": len(samples),
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "features": features,
        "properties": {
            "analysis_type": "genuine_h3_diri_aggregation",
            "index_system": "H3",
            "h3_resolution": resolution,
            "metric": metric,
            "metric_label": H3_METRICS[metric],
            "source": "DİRİ hex_birlesik_indeks__birlesik_indeks.parquet",
            "source_cell_count": sum(len(samples) for samples in values.values()),
            "h3_cell_count": len(features),
            "minimum": round(min(all_values), 5) if all_values else None,
            "maximum": round(max(all_values), 5) if all_values else None,
            "mean": round(sum(all_values) / len(all_values), 5) if all_values else None,
            "analytical_crs": "EPSG:5253 for source metrics; H3 indexing/display in WGS84",
        },
    }
