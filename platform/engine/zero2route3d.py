"""3D Profile-Aware Routing and Isochrone Engine for PARETİZ (zero2route3d + DİRİ Integration).

Integrates the 3D kinematic routing logic from the zero2route3d QGIS plugin:
- Tobler's Hiking Velocity Function for slope-aware pedestrian movement
- Minetti (2002) metabolic energy expenditure equation
- 6 Mobility Profiles (adult, older_adult, child, stroller, wheelchair, thermal_sensitive)
- Strict fail-closed accessibility rules (wheelchair ADA slope thresholds, step barriers)
- 3D Linestring coordinate densification and elevation profile
- Multi-temporal isochrone / catchment service area generation (5, 10, 15, 20 min)
- Animation timeline generation for 3D avatar playback
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from typing import Any, Sequence

from .mobility import PROFILES, edge_cost


# Standard weight assumptions for metabolic calorie calculation (kg)
PROFILE_BODY_WEIGHT_KG: dict[str, float] = {
    "adult": 75.0,
    "older_adult": 70.0,
    "child": 35.0,
    "stroller": 85.0,  # adult + stroller
    "wheelchair": 80.0,
    "thermal_sensitive": 75.0,
}


def haversine_distance_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Geodesic distance in meters between two WGS84 coordinates."""
    r = 6371008.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def wgs84_to_epsg5253(lon: float, lat: float) -> tuple[float, float]:
    """Exact Transverse Mercator forward projection for TUREF / TM27 (EPSG:5253)."""
    a = 6378137.0
    f = 1.0 / 298.257222101
    b = a * (1.0 - f)
    e2 = (a * a - b * b) / (a * a)
    ep2 = (a * a - b * b) / (b * b)
    k0 = 1.0
    lon0 = math.radians(27.0)

    phi = math.radians(lat)
    lam = math.radians(lon)
    dlam = lam - lon0

    sin_phi = math.sin(phi)
    cos_phi = math.cos(phi)
    tan_phi = math.tan(phi)

    n_val = a / math.sqrt(1.0 - e2 * sin_phi * sin_phi)
    t = tan_phi * tan_phi
    c = ep2 * cos_phi * cos_phi
    big_a = cos_phi * dlam

    e4 = e2 * e2
    e6 = e4 * e2
    m = a * (
        (1.0 - e2 / 4.0 - 3.0 * e4 / 64.0 - 5.0 * e6 / 256.0) * phi
        - (3.0 * e2 / 8.0 + 3.0 * e4 / 32.0 + 45.0 * e6 / 1024.0) * math.sin(2.0 * phi)
        + (15.0 * e4 / 256.0 + 45.0 * e6 / 1024.0) * math.sin(4.0 * phi)
        - (35.0 * e6 / 3072.0) * math.sin(6.0 * phi)
    )

    easting = 500000.0 + k0 * n_val * (
        big_a
        + (1.0 - t + c) * (big_a**3) / 6.0
        + (5.0 - 18.0 * t + t * t + 72.0 * c - 58.0 * ep2) * (big_a**5) / 120.0
    )
    northing = k0 * (
        m
        + n_val
        * tan_phi
        * (
            (big_a**2) / 2.0
            + (5.0 - t + 9.0 * c + 4.0 * c * c) * (big_a**4) / 24.0
            + (61.0 - 58.0 * t + t * t + 600.0 * c - 330.0 * ep2) * (big_a**6) / 720.0
        )
    )
    return easting, northing


def epsg5253_to_wgs84(easting: float, northing: float) -> tuple[float, float]:
    """Inverse Transverse Mercator projection from EPSG:5253 to WGS84 (lon, lat)."""
    a = 6378137.0
    f = 1.0 / 298.257222101
    b = a * (1.0 - f)
    e2 = (a * a - b * b) / (a * a)
    ep2 = (a * a - b * b) / (b * b)
    e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))
    lon0 = math.radians(27.0)

    x = easting - 500000.0
    y = northing

    m = y / 1.0
    mu = m / (a * (1.0 - e2 / 4.0 - 3.0 * (e2**2) / 64.0 - 5.0 * (e2**3) / 256.0))

    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * (e1**3) / 32.0) * math.sin(2.0 * mu)
        + (21.0 * (e1**2) / 16.0 - 55.0 * (e1**4) / 32.0) * math.sin(4.0 * mu)
        + (151.0 * (e1**3) / 96.0) * math.sin(6.0 * mu)
        + (1097.0 * (e1**4) / 512.0) * math.sin(8.0 * mu)
    )

    sin_phi1 = math.sin(phi1)
    cos_phi1 = math.cos(phi1)
    tan_phi1 = math.tan(phi1)

    n1 = a / math.sqrt(1.0 - e2 * sin_phi1 * sin_phi1)
    t1 = tan_phi1 * tan_phi1
    c1 = ep2 * cos_phi1 * cos_phi1
    r1 = a * (1.0 - e2) / math.pow(1.0 - e2 * sin_phi1 * sin_phi1, 1.5)
    d = x / (n1 * 1.0)

    lat_rad = phi1 - (n1 * tan_phi1 / r1) * (
        (d**2) / 2.0
        - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1 * c1 - 9.0 * ep2) * (d**4) / 24.0
        + (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1 * t1 - 252.0 * ep2 - 3.0 * c1 * c1) * (d**6) / 720.0
    )
    lon_rad = lon0 + (
        d
        - (1.0 + 2.0 * t1 + c1) * (d**3) / 6.0
        + (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1 * c1 + 8.0 * ep2 + 24.0 * t1 * t1) * (d**5) / 120.0
    ) / cos_phi1

    return math.degrees(lon_rad), math.degrees(lat_rad)


def tobler_velocity_mps(base_speed_mps: float, slope_gradient: float) -> float:
    """Tobler's Hiking Function adapted to pedestrian base velocity.

    slope_gradient: dy / dx (e.g. 0.05 for 5% slope).
    """
    # Tobler standard curve centered around -0.05 (slight downhill gives peak speed)
    factor = math.exp(-3.5 * abs(slope_gradient + 0.05))
    factor_flat = math.exp(-3.5 * 0.05)
    relative = factor / factor_flat
    return max(0.1, base_speed_mps * relative)


def minetti_energy_j_per_kg_m(gradient: float) -> float:
    """Minetti (2002) metabolic energy expenditure polynomial (J / (kg * m))."""
    i = max(-0.5, min(0.5, gradient))
    return (
        280.5 * (i**5)
        - 58.7 * (i**4)
        - 289.8 * (i**3)
        + 33.3 * (i**2)
        + 40.4 * i
        + 3.6
    )


def metric_distance_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Distance in the project's analytical CRS (TUREF / TM27, EPSG:5253)."""
    x1, y1 = wgs84_to_epsg5253(lon1, lat1)
    x2, y2 = wgs84_to_epsg5253(lon2, lat2)
    return math.hypot(x2 - x1, y2 - y1)


def calculate_bearing_deg(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Calculates forward compass bearing in degrees (0..360) from point 1 to point 2."""
    dlon = math.radians(lon2 - lon1)
    lat1_r, lat2_r = math.radians(lat1), math.radians(lat2)
    y = math.sin(dlon) * math.cos(lat2_r)
    x = math.cos(lat1_r) * math.sin(lat2_r) - math.sin(lat1_r) * math.cos(lat2_r) * math.cos(dlon)
    bearing = (math.degrees(math.atan2(y, x)) + 360.0) % 360.0
    return round(bearing, 1)


@dataclass
class RoutePoint3D:
    lon: float
    lat: float
    elevation_m: float | None
    cumulative_distance_m: float = 0.0
    timestamp_s: float = 0.0
    slope_pct: float = 0.0
    speed_mps: float = 1.25
    bearing_deg: float = 0.0
    calories_burned_kcal: float = 0.0


@dataclass
class Route3DResult:
    coordinates_3d: list[list[float]]  # [[lon, lat, ele], ...]
    waypoints: list[dict[str, Any]]
    total_distance_m: float
    total_duration_s: float
    crow_distance_m: float
    circuity_ratio: float
    elevation_gain_m: float
    elevation_loss_m: float
    min_elevation_m: float | None
    max_elevation_m: float | None
    max_slope_pct: float | None
    avg_slope_pct: float | None
    calories_kcal: float
    thermal_comfort_score: float
    ada_compliant: bool | None
    slope_distribution: dict[str, float]
    profile_id: str
    scenario: str
    status: str
    network_source: str
    network_feature_count: int
    requested_origin: list[float]
    requested_destination: list[float]
    snapped_origin: list[float]
    snapped_destination: list[float]
    origin_snap_distance_m: float
    destination_snap_distance_m: float
    elevation_source: str | None
    warnings: list[str] = field(default_factory=list)

    def to_geojson_feature(self) -> dict[str, Any]:
        """Convert route to standard GeoJSON Feature."""
        coordinates = [
            coordinate[:2] if len(coordinate) < 3 or coordinate[2] is None else coordinate
            for coordinate in self.coordinates_3d
        ]
        return {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": coordinates,
            },
            "properties": {
                "profile_id": self.profile_id,
                "scenario": self.scenario,
                "distance_m": round(self.total_distance_m, 1),
                "distance_km": round(self.total_distance_m / 1000.0, 3),
                "crow_distance_m": round(self.crow_distance_m, 1),
                "circuity_ratio": round(self.circuity_ratio, 2),
                "is_network_route": self.status == "completed_network_route_3d",
                "route_source": self.network_source,
                "network_feature_count": self.network_feature_count,
                "requested_origin": self.requested_origin,
                "requested_destination": self.requested_destination,
                "snapped_origin": self.snapped_origin,
                "snapped_destination": self.snapped_destination,
                "origin_snap_distance_m": round(self.origin_snap_distance_m, 1),
                "destination_snap_distance_m": round(self.destination_snap_distance_m, 1),
                "access_connector_distance_m": round(
                    self.origin_snap_distance_m + self.destination_snap_distance_m, 1
                ),
                "total_access_distance_m": round(
                    self.total_distance_m + self.origin_snap_distance_m + self.destination_snap_distance_m,
                    1,
                ),
                "access_connectors": [
                    {
                        "type": "LineString",
                        "coordinates": [self.requested_origin, self.snapped_origin],
                        "role": "origin_to_network",
                    },
                    {
                        "type": "LineString",
                        "coordinates": [self.snapped_destination, self.requested_destination],
                        "role": "network_to_destination",
                    },
                ],
                "duration_s": round(self.total_duration_s, 1),
                "duration_min": round(self.total_duration_s / 60.0, 2),
                "elevation_gain_m": round(self.elevation_gain_m, 1),
                "elevation_loss_m": round(self.elevation_loss_m, 1),
                "min_elevation_m": None if self.min_elevation_m is None else round(self.min_elevation_m, 1),
                "max_elevation_m": None if self.max_elevation_m is None else round(self.max_elevation_m, 1),
                "max_slope_pct": None if self.max_slope_pct is None else round(self.max_slope_pct, 2),
                "avg_slope_pct": None if self.avg_slope_pct is None else round(self.avg_slope_pct, 2),
                "elevation_available": self.elevation_source is not None,
                "elevation_source": self.elevation_source,
                "calories_kcal": round(self.calories_kcal, 1),
                "thermal_comfort_score": round(self.thermal_comfort_score, 1),
                "ada_compliant": self.ada_compliant,
                "slope_distribution": self.slope_distribution,
                "status": self.status,
                "warnings": self.warnings,
                "waypoints": self.waypoints,
                "crs": "EPSG:4326_view_EPSG:5253_analytical",
            },
        }


@dataclass(frozen=True)
class _NetworkEdge:
    node: tuple[float, float]
    weight_s: float
    elevation_delta_m: float | None = None


@dataclass(frozen=True)
class _NetworkSegment:
    first: tuple[float, float]
    second: tuple[float, float]
    weight_s: float
    first_elevation: float | None
    second_elevation: float | None


@dataclass(frozen=True)
class _NetworkPath:
    coordinates: list[tuple[float, float]]
    elevations: list[float | None]
    origin_snap_distance_m: float
    destination_snap_distance_m: float
    elevation_source: str | None


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _line_parts(geometry: dict[str, Any]) -> list[list[list[float]]]:
    coordinates = geometry.get("coordinates") or []
    if geometry.get("type") == "LineString":
        return [coordinates]
    if geometry.get("type") == "MultiLineString":
        return coordinates
    return []


def _project_to_segment(
    point: tuple[float, float], segment: _NetworkSegment
) -> tuple[float, tuple[float, float], float, float | None]:
    """Project one WGS84 point onto a road edge in EPSG:5253 metric space."""
    px, py = wgs84_to_epsg5253(*point)
    ax, ay = wgs84_to_epsg5253(*segment.first)
    bx, by = wgs84_to_epsg5253(*segment.second)
    dx, dy = bx - ax, by - ay
    denominator = dx * dx + dy * dy
    fraction = 0.0 if denominator <= 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denominator))
    projected_x, projected_y = ax + fraction * dx, ay + fraction * dy
    projected = epsg5253_to_wgs84(projected_x, projected_y)
    elevation = None
    if segment.first_elevation is not None and segment.second_elevation is not None:
        elevation = segment.first_elevation + fraction * (
            segment.second_elevation - segment.first_elevation
        )
    return math.hypot(px - projected_x, py - projected_y), projected, fraction, elevation


def _measured_vertex_elevations(
    coordinates: Sequence[Sequence[float]], properties: dict[str, Any]
) -> tuple[list[float | None], str | None]:
    if coordinates and all(len(coordinate) >= 3 and _number(coordinate[2]) is not None for coordinate in coordinates):
        return [_number(coordinate[2]) for coordinate in coordinates], "geometry_z"
    start = _number(properties.get("elevation_start_m"))
    end = _number(properties.get("elevation_end_m"))
    source = str(properties.get("slope_source") or "").strip()
    status = str(properties.get("slope_status") or "").lower()
    if start is None or end is None or ("measured" not in status and not source):
        return [None] * len(coordinates), None
    lengths = [0.0]
    for first, second in zip(coordinates, coordinates[1:]):
        lengths.append(lengths[-1] + metric_distance_m(first[0], first[1], second[0], second[1]))
    total = lengths[-1]
    if total <= 0:
        return [start] * len(coordinates), source or "measured_elevation"
    return [start + (end - start) * distance / total for distance in lengths], source or "measured_elevation"


def _network_path(
    features: Sequence[dict[str, Any]],
    origin: tuple[float, float],
    destination: tuple[float, float],
    *,
    profile_id: str,
    scenario: str,
    steps_count: int,
    surface_quality: str,
    shade_index: float,
    thermal_index: float,
    max_snap_distance_m: float,
) -> _NetworkPath | None:
    adjacency: dict[tuple[float, float], list[_NetworkEdge]] = {}
    segments: list[_NetworkSegment] = []
    elevation_samples: dict[tuple[float, float], list[float]] = {}
    elevation_sources: set[str] = set()

    for feature in features:
        properties = feature.get("properties") or {}
        debris_ratio = max(0.0, min(1.0, _number(properties.get("debris_block_ratio")) or 0.0))
        for coordinates in _line_parts(feature.get("geometry") or {}):
            if len(coordinates) < 2:
                continue
            elevations, source = _measured_vertex_elevations(coordinates, properties)
            if source:
                elevation_sources.add(source)
            for index, (first, second) in enumerate(zip(coordinates, coordinates[1:])):
                p1 = (round(float(first[0]), 6), round(float(first[1]), 6))
                p2 = (round(float(second[0]), 6), round(float(second[1]), 6))
                distance = metric_distance_m(p1[0], p1[1], p2[0], p2[1])
                if distance < 0.5:
                    continue
                e1, e2 = elevations[index], elevations[index + 1]
                if e1 is not None:
                    elevation_samples.setdefault(p1, []).append(e1)
                if e2 is not None:
                    elevation_samples.setdefault(p2, []).append(e2)
                slope = _number(properties.get("slope_pct_mean_abs"))
                if slope is None and e1 is not None and e2 is not None:
                    slope = abs(e2 - e1) / distance * 100.0
                # Preserve road topology for ordinary pedestrian profiles:
                # slopes above the comfort threshold remain traversable and
                # are reported as warnings later. Wheelchair/stroller routing
                # keeps the strict fail-closed barrier semantics.
                cost_slope = slope
                if profile_id not in {"wheelchair", "stroller"} and slope is not None:
                    cost_slope = min(slope, PROFILES[profile_id].max_slope_pct)
                cost = edge_cost(
                    profile_id,
                    length_m=distance,
                    slope_pct=cost_slope,
                    steps=steps_count,
                    surface_quality=surface_quality,
                    thermal_index=thermal_index,
                    shade_index=shade_index,
                )
                if not cost.traversable or cost.weighted_cost_s is None:
                    continue
                scenario_factor = 1.0
                if scenario == "N1_degraded":
                    scenario_factor += debris_ratio
                elif scenario == "N2_closure":
                    if debris_ratio >= 0.5:
                        continue
                    scenario_factor += 2.0 * debris_ratio
                weight = cost.weighted_cost_s * scenario_factor
                elevation_delta = e2 - e1 if e1 is not None and e2 is not None else None
                adjacency.setdefault(p1, []).append(_NetworkEdge(p2, weight, elevation_delta))
                adjacency.setdefault(p2, []).append(
                    _NetworkEdge(p1, weight, None if elevation_delta is None else -elevation_delta)
                )
                segments.append(_NetworkSegment(p1, p2, weight, e1, e2))

    if len(adjacency) < 2:
        return None

    def add_snap_candidates(
        point: tuple[float, float]
    ) -> dict[tuple[float, float], tuple[float, int, float]]:
        projected = [(*_project_to_segment(point, segment), index) for index, segment in enumerate(segments)]
        candidates: dict[tuple[float, float], tuple[float, int, float]] = {}
        for snap_distance, coordinate, fraction, elevation, segment_index in heapq.nsmallest(
            64, projected, key=lambda item: item[0]
        ):
            if snap_distance > max_snap_distance_m:
                continue
            segment = segments[segment_index]
            node = (round(coordinate[0], 8), round(coordinate[1], 8))
            if node == segment.first or fraction <= 1e-8:
                node = segment.first
            elif node == segment.second or fraction >= 1.0 - 1e-8:
                node = segment.second
            else:
                adjacency.setdefault(node, []).extend(
                    (
                        _NetworkEdge(
                            segment.first,
                            segment.weight_s * fraction,
                            None if elevation is None or segment.first_elevation is None else segment.first_elevation - elevation,
                        ),
                        _NetworkEdge(
                            segment.second,
                            segment.weight_s * (1.0 - fraction),
                            None if elevation is None or segment.second_elevation is None else segment.second_elevation - elevation,
                        ),
                    )
                )
                adjacency[segment.first].append(
                    _NetworkEdge(
                        node,
                        segment.weight_s * fraction,
                        None if elevation is None or segment.first_elevation is None else elevation - segment.first_elevation,
                    )
                )
                adjacency[segment.second].append(
                    _NetworkEdge(
                        node,
                        segment.weight_s * (1.0 - fraction),
                        None if elevation is None or segment.second_elevation is None else elevation - segment.second_elevation,
                    )
                )
            if elevation is not None:
                elevation_samples.setdefault(node, []).append(elevation)
            previous_candidate = candidates.get(node)
            if previous_candidate is None or snap_distance < previous_candidate[0]:
                candidates[node] = (snap_distance, segment_index, fraction)
        return candidates

    starts = add_snap_candidates(origin)
    ends = add_snap_candidates(destination)
    if not starts or not ends:
        return None

    # If both projected points lie on the same original road segment, connect
    # the virtual split points directly instead of detouring via an endpoint.
    for start_node, (_, start_segment, start_fraction) in starts.items():
        for end_node, (_, end_segment, end_fraction) in ends.items():
            if start_segment != end_segment or start_node == end_node:
                continue
            segment = segments[start_segment]
            direct_weight = segment.weight_s * abs(end_fraction - start_fraction)
            segment_delta = None
            if segment.first_elevation is not None and segment.second_elevation is not None:
                segment_delta = (segment.second_elevation - segment.first_elevation) * (end_fraction - start_fraction)
            adjacency[start_node].append(_NetworkEdge(end_node, direct_weight, segment_delta))
            adjacency[end_node].append(
                _NetworkEdge(start_node, direct_weight, None if segment_delta is None else -segment_delta)
            )

    # Select the closest start/end projections that belong to one connected
    # road component. Network travel time must not tempt snapping to a farther
    # road merely because that shortens the route.
    component_by_node: dict[tuple[float, float], int] = {}
    component_id = 0
    for seed in adjacency:
        if seed in component_by_node:
            continue
        stack = [seed]
        component_by_node[seed] = component_id
        while stack:
            current = stack.pop()
            for edge in adjacency.get(current, ()):
                if edge.node not in component_by_node:
                    component_by_node[edge.node] = component_id
                    stack.append(edge.node)
        component_id += 1
    common_components = set(component_by_node[node] for node in starts) & set(
        component_by_node[node] for node in ends
    )
    if not common_components:
        return None
    selected_component = min(
        common_components,
        key=lambda component: min(value[0] for node, value in starts.items() if component_by_node[node] == component)
        + min(value[0] for node, value in ends.items() if component_by_node[node] == component),
    )
    start = min(
        (node for node in starts if component_by_node[node] == selected_component),
        key=lambda node: starts[node][0],
    )
    end = min(
        (node for node in ends if component_by_node[node] == selected_component),
        key=lambda node: ends[node][0],
    )

    queue: list[tuple[float, tuple[float, float]]] = [(0.0, start)]
    distances: dict[tuple[float, float], float] = {start: 0.0}
    previous: dict[
        tuple[float, float], tuple[tuple[float, float], float | None]
    ] = {}
    while queue:
        distance, current = heapq.heappop(queue)
        if distance != distances.get(current):
            continue
        if current == end:
            break
        for edge in adjacency.get(current, ()):
            candidate = distance + edge.weight_s
            if candidate < distances.get(edge.node, math.inf):
                distances[edge.node] = candidate
                previous[edge.node] = (current, edge.elevation_delta_m)
                heapq.heappush(queue, (candidate, edge.node))
    if end not in distances:
        return None

    path = [end]
    reverse_elevation_deltas: list[float | None] = []
    while path[-1] != start:
        previous_node, elevation_delta = previous[path[-1]]
        reverse_elevation_deltas.append(elevation_delta)
        path.append(previous_node)
    path.reverse()
    elevation_deltas = list(reversed(reverse_elevation_deltas))
    origin_snap = starts[start][0]
    destination_snap = ends[end][0]
    starting_samples = elevation_samples.get(start) or []
    starting_elevation = sum(starting_samples) / len(starting_samples) if starting_samples else None
    if starting_elevation is not None and all(delta is not None for delta in elevation_deltas):
        elevations: list[float | None] = [starting_elevation]
        for delta in elevation_deltas:
            elevations.append(float(elevations[-1]) + float(delta))
        elevation_source = ", ".join(sorted(elevation_sources))
    else:
        elevations = [
            sum(elevation_samples[node]) / len(elevation_samples[node]) if elevation_samples.get(node) else None
            for node in path
        ]
        elevation_source = None
    return _NetworkPath(path, elevations, origin_snap, destination_snap, elevation_source)


def find_network_shortest_path(
    features: Sequence[dict[str, Any]],
    origin: tuple[float, float],
    destination: tuple[float, float],
) -> list[tuple[float, float]] | None:
    """Return only a connected path over supplied road geometries; never synthesize a fallback."""
    result = _network_path(
        features,
        origin,
        destination,
        profile_id="adult",
        scenario="N0_undisrupted",
        steps_count=0,
        surface_quality="good",
        shade_index=0.5,
        thermal_index=0.4,
        max_snap_distance_m=350.0,
    )
    return result.coordinates if result else None


def calculate_profile_route_3d(
    origin: Sequence[float],
    destination: Sequence[float],
    *,
    network_features: Sequence[dict[str, Any]] | None = None,
    network_source: str = "provided_road_features",
    profile_id: str = "adult",
    scenario: str = "N0_undisrupted",
    steps_count: int = 0,
    surface_quality: str = "good",
    shade_index: float = 0.5,
    thermal_index: float = 0.4,
    densification_step_m: float = 20.0,
) -> Route3DResult:
    """Route strictly over supplied roads and measured elevation attributes.

    There is intentionally no straight-line, wiggled-grid or synthetic
    elevation fallback. Missing or disconnected road data fails closed.
    """
    del densification_step_m  # Public API compatibility.
    if profile_id not in PROFILES:
        raise ValueError(f"Unknown mobility profile: {profile_id}")
    if scenario not in {"N0_undisrupted", "N1_degraded", "N2_closure"}:
        raise ValueError(f"Unknown network scenario: {scenario}")
    if not network_features:
        raise ValueError("Gerçek yol ağı verisi bulunamadı; sentetik rota üretilmedi.")

    profile = PROFILES[profile_id]
    body_weight = PROFILE_BODY_WEIGHT_KG.get(profile_id, 75.0)
    lon1, lat1 = float(origin[0]), float(origin[1])
    lon2, lat2 = float(destination[0]), float(destination[1])
    crow_distance = metric_distance_m(lon1, lat1, lon2, lat2)
    if crow_distance < 1.0:
        raise ValueError("Başlangıç ve hedef farklı noktalar olmalıdır.")

    network_path = _network_path(
        network_features,
        (lon1, lat1),
        (lon2, lat2),
        profile_id=profile_id,
        scenario=scenario,
        steps_count=steps_count,
        surface_quality=surface_quality,
        shade_index=shade_index,
        thermal_index=thermal_index,
        max_snap_distance_m=350.0,
    )
    if network_path is None or len(network_path.coordinates) < 2:
        raise ValueError(
            "Seçilen noktalar arasında bağlı gerçek yol güzergâhı bulunamadı "
            "(yola en fazla 350 m yakınlık gerekir); sentetik rota üretilmedi."
        )

    warnings: list[str] = []
    if network_path.origin_snap_distance_m > 25.0:
        warnings.append(f"Başlangıç en yakın yol segmentine {network_path.origin_snap_distance_m:.1f} m uzakta.")
    if network_path.destination_snap_distance_m > 25.0:
        warnings.append(f"Hedef en yakın yol segmentine {network_path.destination_snap_distance_m:.1f} m uzakta.")
    if scenario != "N0_undisrupted":
        warnings.append(f"{scenario}: debris_block_ratio ağ maliyetine uygulandı.")
    elevation_available = network_path.elevation_source is not None
    if not elevation_available:
        warnings.append(
            "Ölçülmüş DEM/rakım özniteliği eksik: rakım ve eğim raporlanmadı; "
            "kalori hesabında düz-zemin bileşeni kullanıldı."
        )

    points: list[RoutePoint3D] = []
    cumulative_distance = 0.0
    cumulative_time = 0.0
    total_gain = 0.0
    total_loss = 0.0
    total_calories = 0.0
    slopes: list[float] = []
    thermal_multiplier = 1.0 + profile.thermal_sensitivity * thermal_index * (1.0 - shade_index)

    first_lon, first_lat = network_path.coordinates[0]
    points.append(
        RoutePoint3D(
            first_lon,
            first_lat,
            network_path.elevations[0],
            speed_mps=profile.walk_speed_mps,
            bearing_deg=calculate_bearing_deg(
                first_lon,
                first_lat,
                network_path.coordinates[1][0],
                network_path.coordinates[1][1],
            ),
        )
    )

    for (longitude, latitude), elevation in zip(
        network_path.coordinates[1:], network_path.elevations[1:]
    ):
        previous = points[-1]
        segment_distance = metric_distance_m(previous.lon, previous.lat, longitude, latitude)
        if segment_distance < 0.1:
            continue
        elevation_delta = (
            elevation - previous.elevation_m
            if elevation is not None and previous.elevation_m is not None
            else 0.0
        )
        gradient = elevation_delta / segment_distance if elevation_available else 0.0
        slope_pct = abs(gradient) * 100.0 if elevation_available else 0.0
        if elevation_available:
            slopes.append(slope_pct)
            if elevation_delta > 0:
                total_gain += elevation_delta
            else:
                total_loss += abs(elevation_delta)
            if slope_pct > profile.max_slope_pct:
                warnings.append(
                    f"Eğim limiti aşıldı: {slope_pct:.1f}% > "
                    f"{profile.max_slope_pct:.1f}% ({profile.label})"
                )

        speed_mps = tobler_velocity_mps(profile.walk_speed_mps, gradient)
        cumulative_distance += segment_distance
        cumulative_time += segment_distance / speed_mps * thermal_multiplier
        total_calories += (
            minetti_energy_j_per_kg_m(gradient) * segment_distance * body_weight / 4184.0
        )
        points.append(
            RoutePoint3D(
                longitude,
                latitude,
                elevation,
                cumulative_distance,
                cumulative_time,
                slope_pct,
                speed_mps,
                calculate_bearing_deg(previous.lon, previous.lat, longitude, latitude),
                total_calories,
            )
        )

    if len(points) < 2:
        raise ValueError("Gerçek yol güzergâhı ölçülebilir segment içermiyor.")

    max_slope = max(slopes) if slopes else None
    avg_slope = sum(slopes) / len(slopes) if slopes else None
    elevations = [point.elevation_m for point in points if point.elevation_m is not None]
    slope_count = max(1, len(slopes))
    slope_distribution = {
        "flat_lt_3": round(sum(value < 3.0 for value in slopes) / slope_count * 100.0, 1),
        "moderate_3_6": round(sum(3.0 <= value < 6.0 for value in slopes) / slope_count * 100.0, 1),
        "steep_6_8": round(sum(6.0 <= value < 8.0 for value in slopes) / slope_count * 100.0, 1),
        "severe_gt_8": round(sum(value >= 8.0 for value in slopes) / slope_count * 100.0, 1),
    }
    ada_compliant = None if max_slope is None else max_slope <= 8.33 and steps_count == 0
    if ada_compliant is False and profile_id == "wheelchair":
        warnings.append("Güzergâh tekerlekli sandalye eğim/basamak eşiğini karşılamıyor.")

    coordinates_3d = [
        [round(point.lon, 6), round(point.lat, 6)]
        + ([] if point.elevation_m is None else [round(point.elevation_m, 2)])
        for point in points
    ]
    waypoints = [
        {
            "lon": round(point.lon, 6),
            "lat": round(point.lat, 6),
            "ele": None if point.elevation_m is None else round(point.elevation_m, 2),
            "dist_m": round(point.cumulative_distance_m, 1),
            "time_s": round(point.timestamp_s, 1),
            "slope_pct": None if not elevation_available else round(point.slope_pct, 1),
            "speed_mps": round(point.speed_mps, 2),
            "bearing_deg": round(point.bearing_deg, 1),
            "calories_kcal": round(point.calories_burned_kcal, 1),
        }
        for point in points
    ]

    return Route3DResult(
        coordinates_3d=coordinates_3d,
        waypoints=waypoints,
        total_distance_m=round(cumulative_distance, 1),
        total_duration_s=round(cumulative_time, 1),
        crow_distance_m=round(crow_distance, 1),
        circuity_ratio=round(cumulative_distance / crow_distance, 2),
        elevation_gain_m=round(total_gain, 1),
        elevation_loss_m=round(total_loss, 1),
        min_elevation_m=round(min(elevations), 1) if elevations else None,
        max_elevation_m=round(max(elevations), 1) if elevations else None,
        max_slope_pct=round(max_slope, 2) if max_slope is not None else None,
        avg_slope_pct=round(avg_slope, 2) if avg_slope is not None else None,
        calories_kcal=round(total_calories, 1),
        thermal_comfort_score=round(
            max(10.0, min(100.0, 100.0 - thermal_index * 60.0 + shade_index * 30.0)),
            1,
        ),
        ada_compliant=ada_compliant,
        slope_distribution=slope_distribution,
        profile_id=profile_id,
        scenario=scenario,
        status="completed_network_route_3d",
        network_source=network_source,
        network_feature_count=len(network_features),
        requested_origin=[round(lon1, 6), round(lat1, 6)],
        requested_destination=[round(lon2, 6), round(lat2, 6)],
        snapped_origin=[round(value, 6) for value in network_path.coordinates[0]],
        snapped_destination=[round(value, 6) for value in network_path.coordinates[-1]],
        origin_snap_distance_m=round(network_path.origin_snap_distance_m, 1),
        destination_snap_distance_m=round(network_path.destination_snap_distance_m, 1),
        elevation_source=network_path.elevation_source,
        warnings=sorted(set(warnings)),
    )


def calculate_multi_stop_route_3d(
    stops: Sequence[Sequence[float]],
    *,
    network_features: Sequence[dict[str, Any]],
    network_source: str = "provided_road_features",
    profile_id: str = "adult",
    scenario: str = "N0_undisrupted",
    steps_count: int = 0,
    surface_quality: str = "good",
    shade_index: float = 0.5,
    thermal_index: float = 0.4,
) -> dict[str, Any]:
    """Route an ordered A..Z stop sequence over one measured road corridor."""
    if not isinstance(stops, Sequence) or isinstance(stops, (str, bytes)):
        raise ValueError("stops must be an ordered coordinate sequence.")
    if not 2 <= len(stops) <= 26:
        raise ValueError("A multi-stop route requires 2 to 26 ordered stops.")
    normalized = []
    for index, stop in enumerate(stops):
        if not isinstance(stop, Sequence) or len(stop) < 2:
            raise ValueError(f"Stop {index + 1} must be a WGS84 [lon, lat] coordinate.")
        longitude, latitude = float(stop[0]), float(stop[1])
        if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
            raise ValueError(f"Stop {index + 1} is not a valid WGS84 coordinate.")
        normalized.append([longitude, latitude])

    legs: list[dict[str, Any]] = []
    leg_results: list[Route3DResult] = []
    route_coordinates: list[list[float]] = []
    animation_waypoints: list[dict[str, Any]] = []
    access_connectors: list[dict[str, Any]] = []
    warnings: list[str] = []
    distance_offset = 0.0
    time_offset = 0.0
    calorie_offset = 0.0
    for index, (origin, destination) in enumerate(zip(normalized, normalized[1:])):
        result = calculate_profile_route_3d(
            origin,
            destination,
            network_features=network_features,
            network_source=network_source,
            profile_id=profile_id,
            scenario=scenario,
            steps_count=steps_count,
            surface_quality=surface_quality,
            shade_index=shade_index,
            thermal_index=thermal_index,
        )
        leg_results.append(result)
        feature = result.to_geojson_feature()
        properties = feature["properties"]
        coordinates = feature["geometry"]["coordinates"]
        route_coordinates.extend(coordinates if not route_coordinates else coordinates[1:])
        for waypoint_index, waypoint in enumerate(properties["waypoints"]):
            if index and waypoint_index == 0:
                continue
            shifted = dict(waypoint)
            shifted["dist_m"] = round(float(waypoint["dist_m"]) + distance_offset, 1)
            shifted["time_s"] = round(float(waypoint["time_s"]) + time_offset, 1)
            shifted["calories_kcal"] = round(
                float(waypoint["calories_kcal"]) + calorie_offset, 1
            )
            animation_waypoints.append(shifted)
        access_connectors.extend(properties["access_connectors"])
        warnings.extend(
            f"{chr(65 + index)}–{chr(66 + index)}: {warning}"
            for warning in properties["warnings"]
        )
        legs.append(
            {
                "from": chr(65 + index),
                "to": chr(66 + index),
                "distance_m": properties["distance_m"],
                "duration_s": properties["duration_s"],
                "origin_snap_distance_m": properties["origin_snap_distance_m"],
                "destination_snap_distance_m": properties["destination_snap_distance_m"],
            }
        )
        distance_offset += result.total_distance_m
        time_offset += result.total_duration_s
        calorie_offset += result.calories_kcal

    total_network_distance = sum(float(leg["distance_m"]) for leg in legs)
    total_duration = sum(float(leg["duration_s"]) for leg in legs)
    total_connector = sum(
        float(leg["origin_snap_distance_m"]) + float(leg["destination_snap_distance_m"])
        for leg in legs
    )
    crow_distance = sum(
        metric_distance_m(first[0], first[1], second[0], second[1])
        for first, second in zip(normalized, normalized[1:])
    )
    slope_values = [leg.max_slope_pct for leg in leg_results if leg.max_slope_pct is not None]
    avg_slope_values = [
        (leg.avg_slope_pct, leg.total_distance_m)
        for leg in leg_results
        if leg.avg_slope_pct is not None
    ]
    elevation_values = [
        value
        for leg in leg_results
        for value in (leg.min_elevation_m, leg.max_elevation_m)
        if value is not None
    ]
    return {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": route_coordinates},
        "properties": {
            "profile_id": profile_id,
            "scenario": scenario,
            "status": "completed_network_route_3d",
            "is_network_route": True,
            "is_multi_stop_route": True,
            "stop_count": len(normalized),
            "requested_stops": normalized,
            "requested_origin": normalized[0],
            "requested_destination": normalized[-1],
            "snapped_origin": leg_results[0].snapped_origin,
            "snapped_destination": leg_results[-1].snapped_destination,
            "legs": legs,
            "distance_m": round(total_network_distance, 1),
            "distance_km": round(total_network_distance / 1000.0, 3),
            "duration_s": round(total_duration, 1),
            "duration_min": round(total_duration / 60.0, 2),
            "crow_distance_m": round(crow_distance, 1),
            "circuity_ratio": round(total_network_distance / max(1.0, crow_distance), 2),
            "access_connector_distance_m": round(total_connector, 1),
            "total_access_distance_m": round(total_network_distance + total_connector, 1),
            "origin_snap_distance_m": legs[0]["origin_snap_distance_m"],
            "destination_snap_distance_m": legs[-1]["destination_snap_distance_m"],
            "access_connectors": access_connectors,
            "max_slope_pct": round(max(slope_values), 2) if slope_values else None,
            "avg_slope_pct": round(
                sum(value * distance for value, distance in avg_slope_values)
                / max(1.0, sum(distance for _, distance in avg_slope_values)),
                2,
            ) if avg_slope_values else None,
            "elevation_gain_m": round(sum(leg.elevation_gain_m for leg in leg_results), 1),
            "elevation_loss_m": round(sum(leg.elevation_loss_m for leg in leg_results), 1),
            "min_elevation_m": min(elevation_values) if elevation_values else None,
            "max_elevation_m": max(elevation_values) if elevation_values else None,
            "elevation_available": all(leg.elevation_source for leg in leg_results),
            "elevation_source": ", ".join(sorted({leg.elevation_source for leg in leg_results if leg.elevation_source})) or None,
            "calories_kcal": round(sum(leg.calories_kcal for leg in leg_results), 1),
            "thermal_comfort_score": round(
                sum(leg.thermal_comfort_score for leg in leg_results) / len(leg_results), 1
            ),
            "ada_compliant": None if any(leg.ada_compliant is None for leg in leg_results) else all(leg.ada_compliant for leg in leg_results),
            "route_source": network_source,
            "network_feature_count": len(network_features),
            "warnings": sorted(set(warnings)),
            "waypoints": animation_waypoints,
            "crs": "EPSG:4326_view_EPSG:5253_analytical",
        },
    }


def generate_isochrone_rings(
    center: Sequence[float],
    *,
    profile_id: str = "adult",
    intervals_min: Sequence[float] = (5.0, 10.0, 15.0),
    num_radial_points: int = 36,
) -> dict[str, Any]:
    """Generate clearly labelled radial walking-reach estimates.

    center: [lon, lat]
    intervals_min: walking time intervals in minutes.

    These polygons are not network isochrones. They are retained as an explicit
    Euclidean preview until a connected road-network service-area polygonizer is
    available, and the response contract states that limitation.
    """
    profile = PROFILES.get(profile_id, PROFILES["adult"])
    lon_c, lat_c = float(center[0]), float(center[1])
    speed_mps = profile.walk_speed_mps

    features: list[dict[str, Any]] = []
    colors = {5: "#1f9b8e", 10: "#cf9836", 15: "#ef9d80", 20: "#d95e49"}

    for t_min in sorted(intervals_min, reverse=True):
        t_s = t_min * 60.0
        reach_radius_m = t_s * speed_mps
        ring_coords: list[list[float]] = []

        for deg_idx in range(num_radial_points + 1):
            bearing_deg = (deg_idx / num_radial_points) * 360.0
            bearing_rad = math.radians(bearing_deg)

            # Convert meters delta to degrees
            d_lat = (reach_radius_m * math.cos(bearing_rad)) / 111320.0
            d_lon = (reach_radius_m * math.sin(bearing_rad)) / (111320.0 * math.cos(math.radians(lat_c)))

            ring_coords.append([round(lon_c + d_lon, 6), round(lat_c + d_lat, 6)])

        area_km2 = math.pi * ((reach_radius_m / 1000.0) ** 2)
        features.append({
            "type": "Feature",
            "geometry": {
                "type": "Polygon",
                "coordinates": [ring_coords],
            },
            "properties": {
                "interval_min": t_min,
                "interval_seconds": t_s,
                "reach_radius_m": round(reach_radius_m, 1),
                "estimated_area_km2": round(area_km2, 2),
                "profile_id": profile_id,
                "profile_label": profile.label,
                "analysis_type": "euclidean_walking_reach_preview",
                "is_network_isochrone": False,
                "fill_color": colors.get(int(t_min), "#1f9b8e"),
                "stroke_color": colors.get(int(t_min), "#14756a"),
            },
        })

    return {
        "type": "FeatureCollection",
        "features": features,
        "properties": {
            "center": [lon_c, lat_c],
            "profile_id": profile_id,
            "crs": "EPSG:4326_view_EPSG:5253_analytical",
            "engine": "radial_walking_reach_preview",
            "is_network_isochrone": False,
            "warning": "Bu çıktı gerçek yol-ağı izokronu değildir; radyal erişim önizlemesidir.",
        },
    }
