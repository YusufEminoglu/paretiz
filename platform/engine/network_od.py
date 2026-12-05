"""Bounded, sparse candidate-to-demand network OD preparation.

This is deliberately a preparation core, not a FUR runner.  It derives nodes
from the read-only EPSG:5253 edge geometry, snaps representative points from
building/candidate polygons deterministically, and emits only pairs inside a
declared network-cost threshold.  It never fills missing critical accessibility
attributes with invented values for profiles that require them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import Any

from .mobility import PROFILE_MODEL_VERSION, PROFILES, edge_cost


class NetworkODValidationError(ValueError):
    """Input/schema/bound violations detected before routing."""


@dataclass(frozen=True)
class ODConfig:
    profile_id: str
    scenario: str = "N0_undisrupted"
    max_access_cost_s: float = 900.0
    snap_threshold_m: float = 75.0
    max_demand_rows: int = 250
    max_candidate_rows: int = 250
    max_pairs: int = 25_000
    dijkstra_batch_size: int = 25


@dataclass(frozen=True)
class SnapRecord:
    record_id: str
    node_id: str | None
    distance_m: float | None
    accepted: bool
    reason: str | None = None
    access_point_x: float | None = None
    access_point_y: float | None = None
    provenance: str = "representative_point_on_surface"


@dataclass(frozen=True)
class ODPair:
    building_id: str
    facility_id: str
    profile_id: str
    profile_model_version: str
    scenario: str
    origin_node_id: str
    destination_node_id: str
    origin_snap_distance_m: float
    destination_snap_distance_m: float
    network_core_cost_s: float
    origin_connector_cost_s: float
    destination_connector_cost_s: float
    network_cost_s: float
    origin_provenance: str = "representative_point_on_surface"
    destination_provenance: str = "representative_point_on_surface"

    @property
    def candidate_id(self) -> str:
        """Deprecated compatibility alias; JSON output uses facility_id."""
        return self.facility_id

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass(frozen=True)
class SparseODResult:
    status: str
    pairs: tuple[ODPair, ...]
    demand_snaps: tuple[SnapRecord, ...]
    candidate_snaps: tuple[SnapRecord, ...]
    metadata: dict[str, Any] = field(default_factory=dict)

    def records(self) -> list[dict[str, Any]]:
        return [pair.to_dict() for pair in self.pairs]


_SCENARIO_FIELDS = {
    "N0_undisrupted": "passable_N0_undisrupted",
    "N1_degraded": "passable_N1_degraded",
    "N2_closure": "passable_N2_closure",
}
_SCENARIO_GENERIC_COST_FIELDS = {
    "N0_undisrupted": "cost_s_N0_undisrupted",
    "N1_degraded": "cost_s_N1_degraded",
    "N2_closure": "cost_s_N2_closure",
}
_CRITICAL_FIELDS = {
    "accessibility": {"steps", "surface_quality"},
    "thermal": {"thermal_index", "shade_index"},
}


def prepare_sparse_candidate_od(
    network: Any,
    demands: Any,
    candidates: Any,
    config: ODConfig,
) -> SparseODResult:
    """Prepare a bounded sparse OD set using reverse multi-source Dijkstra.

    `demands` needs `building_id` and geometry; `candidates` needs
    `candidate_id` and geometry.  Each candidate is routed as a destination by
    running Dijkstra from its node on the reversed directed graph.  This gives
    the cost from each original demand node to that candidate.
    """
    _validate_config(config)
    _require_epsg_5253(network, "network")
    _require_epsg_5253(demands, "demands")
    _require_epsg_5253(candidates, "candidates")
    _require_columns(network, {
        "edge_id", "u", "v", "length_m", "slope_pct", "geometry", _scenario_field(config.scenario),
        "cost_s_N0_undisrupted", _scenario_generic_cost_field(config.scenario),
    }, "network")
    _require_columns(demands, {"building_id", "geometry"}, "demands")
    _require_columns(candidates, {"candidate_id", "geometry"}, "candidates")
    _validate_rows(demands, candidates, config)
    _validate_identifiers(demands, "building_id", "demands")
    _validate_identifiers(candidates, "candidate_id", "candidates")

    profile = PROFILES[config.profile_id]
    missing_critical = _missing_critical_fields(network, profile)
    if missing_critical:
        return SparseODResult(
            status="blocked_missing_critical_edge_attributes",
            pairs=(), demand_snaps=(), candidate_snaps=(),
            metadata=_base_metadata(config) | {
                "blocked_reason": "missing_critical_edge_attributes:" + ",".join(sorted(missing_critical)),
                "source_data_limitations": ["No costs were fabricated for this fail-closed mobility profile."],
            },
        )

    scipy = _scipy()
    node_ids, coordinates, graph, edge_audit = _build_reversed_graph(network, config, scipy)
    demand_snaps = _snap_records(demands, "building_id", node_ids, coordinates, config.snap_threshold_m, scipy)
    candidate_snaps = _snap_records(candidates, "candidate_id", node_ids, coordinates, config.snap_threshold_m, scipy)
    accepted_demands = [snap for snap in demand_snaps if snap.accepted]
    accepted_candidates = [snap for snap in candidate_snaps if snap.accepted]
    pairs = _route_pairs(accepted_demands, accepted_candidates, node_ids, graph, config, scipy)
    status = "prepared" if pairs else "prepared_no_reachable_pairs"
    return SparseODResult(
        status=status,
        pairs=tuple(pairs),
        demand_snaps=tuple(demand_snaps),
        candidate_snaps=tuple(candidate_snaps),
        metadata=_base_metadata(config) | {
            "network_nodes": len(node_ids),
            "network_edges_used": int(graph.nnz),
            "accepted_demand_snaps": len(accepted_demands),
            "rejected_demand_snaps": len(demand_snaps) - len(accepted_demands),
            "accepted_candidate_snaps": len(accepted_candidates),
            "rejected_candidate_snaps": len(candidate_snaps) - len(accepted_candidates),
            "source_data_limitations": _noncritical_limitations(network, profile),
            "edge_exclusion_audit": edge_audit,
        },
    )


def _validate_config(config: ODConfig) -> None:
    if config.profile_id not in PROFILES:
        raise NetworkODValidationError(f"Unknown mobility profile: {config.profile_id}")
    if config.scenario not in _SCENARIO_FIELDS:
        raise NetworkODValidationError("scenario must be N0_undisrupted, N1_degraded, or N2_closure")
    positive = {"max_access_cost_s": config.max_access_cost_s, "snap_threshold_m": config.snap_threshold_m}
    for name, value in positive.items():
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(value) or value <= 0:
            raise NetworkODValidationError(f"{name} must be a finite positive number")
    for name, value in {
        "max_demand_rows": config.max_demand_rows, "max_candidate_rows": config.max_candidate_rows,
        "max_pairs": config.max_pairs, "dijkstra_batch_size": config.dijkstra_batch_size,
    }.items():
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise NetworkODValidationError(f"{name} must be a positive integer")


def _require_epsg_5253(frame: Any, label: str) -> None:
    crs = getattr(frame, "crs", None)
    if crs is None or crs.to_epsg() != 5253:
        raise NetworkODValidationError(f"{label} must use EPSG:5253")


def _require_columns(frame: Any, required: set[str], label: str) -> None:
    missing = required - set(frame.columns)
    if missing:
        raise NetworkODValidationError(f"{label} is missing required column(s): {', '.join(sorted(missing))}")


def _validate_rows(demands: Any, candidates: Any, config: ODConfig) -> None:
    if len(demands) > config.max_demand_rows:
        raise NetworkODValidationError(f"demands exceed max_demand_rows={config.max_demand_rows}; pre-screen explicitly")
    if len(candidates) > config.max_candidate_rows:
        raise NetworkODValidationError(f"candidates exceed max_candidate_rows={config.max_candidate_rows}; pre-screen explicitly")
    if len(demands) * len(candidates) > config.max_pairs:
        raise NetworkODValidationError(f"demand/candidate cross-product exceeds max_pairs={config.max_pairs}; pre-screen explicitly")


def _validate_identifiers(frame: Any, column: str, label: str) -> None:
    values = frame[column]
    if values.isna().any() or values.astype(str).str.strip().eq("").any() or values.duplicated().any():
        raise NetworkODValidationError(f"{label}.{column} must be non-empty and unique")


def _missing_critical_fields(network: Any, profile: Any) -> set[str]:
    required: set[str] = set()
    if profile.requires_complete_accessibility_data:
        required |= _CRITICAL_FIELDS["accessibility"]
    if profile.requires_thermal_data:
        required |= _CRITICAL_FIELDS["thermal"]
    missing = required - set(network.columns)
    for field_name in required & set(network.columns):
        values = network[field_name]
        if values.isna().any():
            missing.add(field_name)
        elif field_name != "surface_quality" and not all(_finite_number(value) for value in values):
            missing.add(field_name)
        elif field_name == "surface_quality" and not all(isinstance(value, str) and value.strip() for value in values):
            missing.add(field_name)
    return missing


def _scenario_field(scenario: str) -> str:
    return _SCENARIO_FIELDS[scenario]


def _scenario_generic_cost_field(scenario: str) -> str:
    return _SCENARIO_GENERIC_COST_FIELDS[scenario]


def _scipy() -> Any:
    try:
        import numpy as np
        from scipy.sparse import csr_matrix
        from scipy.sparse.csgraph import dijkstra
        from scipy.spatial import cKDTree
    except ImportError as exc:
        raise RuntimeError("SciPy and NumPy are required for sparse network OD preparation.") from exc
    return {"np": np, "csr_matrix": csr_matrix, "dijkstra": dijkstra, "cKDTree": cKDTree}


def _build_reversed_graph(network: Any, config: ODConfig, scipy: Any) -> tuple[list[Any], Any, Any, dict[str, int]]:
    # Endpoint geometry is the only node-coordinate source available in a06.
    endpoints: dict[Any, tuple[float, float, str]] = {}
    weights: dict[tuple[Any, Any], float] = {}
    audit = {"input_edges": len(network), "excluded_non_boolean_passability": 0, "excluded_invalid_profile_or_ratio_cost": 0, "excluded_invalid_geometry": 0, "passable_edges_used": 0}
    passable_col = _scenario_field(config.scenario)
    profile = PROFILES[config.profile_id]
    for row in network.sort_values("edge_id", kind="stable").itertuples(index=False):
        geometry = getattr(row, "geometry")
        if geometry is None or geometry.is_empty or len(geometry.coords) < 2:
            audit["excluded_invalid_geometry"] += 1
            continue
        edge_id = str(getattr(row, "edge_id"))
        u, v = getattr(row, "u"), getattr(row, "v")
        start, end = geometry.coords[0], geometry.coords[-1]
        _record_endpoint(endpoints, u, start, edge_id)
        _record_endpoint(endpoints, v, end, edge_id)
        passable = getattr(row, passable_col)
        if type(passable) is not bool:
            audit["excluded_non_boolean_passability"] += 1
            continue
        if not passable:
            continue
        cost = _profile_edge_cost(row, profile, config.scenario)
        if cost is None:
            audit["excluded_invalid_profile_or_ratio_cost"] += 1
            continue
        # Reverse orientation: destination-source dijkstra yields source→destination costs.
        key = (v, u)
        weights[key] = min(weights.get(key, float("inf")), cost)
        audit["passable_edges_used"] += 1
    if not endpoints or not weights:
        raise NetworkODValidationError("network produced no valid nodes or passable weighted edges")
    node_ids = sorted(endpoints, key=lambda value: str(value))
    index = {node: position for position, node in enumerate(node_ids)}
    np = scipy["np"]
    coords = np.array([(endpoints[node][0], endpoints[node][1]) for node in node_ids], dtype=float)
    rows = [index[source] for source, _ in weights]
    cols = [index[target] for _, target in weights]
    data = list(weights.values())
    graph = scipy["csr_matrix"]((data, (rows, cols)), shape=(len(node_ids), len(node_ids)))
    return node_ids, coords, graph, audit


def _record_endpoint(endpoints: dict[Any, tuple[float, float, str]], node: Any, coordinate: Any, edge_id: str) -> None:
    candidate = (float(coordinate[0]), float(coordinate[1]), edge_id)
    current = endpoints.get(node)
    # If a source contains slight endpoint inconsistencies, preserve a stable,
    # documented choice instead of averaging or altering source geometry.
    if current is None or candidate[2] < current[2]:
        endpoints[node] = candidate


def _profile_edge_cost(row: Any, profile: Any, scenario: str) -> float | None:
    try:
        length, slope = float(getattr(row, "length_m")), float(getattr(row, "slope_pct"))
        if not _finite_number(length) or not _finite_number(slope) or length < 0 or slope < 0:
            return None
        result = edge_cost(
            profile.profile_id,
            length_m=length, slope_pct=slope,
            steps=getattr(row, "steps", None),
            surface_quality=getattr(row, "surface_quality", None),
            thermal_index=getattr(row, "thermal_index", None),
            shade_index=getattr(row, "shade_index", None),
        )
    except (TypeError, ValueError):
        return None
    if not result.traversable or result.weighted_cost_s is None:
        return None
    if scenario == "N0_undisrupted":
        return result.weighted_cost_s if _finite_number(result.weighted_cost_s) and result.weighted_cost_s > 0 else None
    try:
        baseline_generic = float(getattr(row, "cost_s_N0_undisrupted"))
        scenario_generic = float(getattr(row, _scenario_generic_cost_field(scenario)))
    except (TypeError, ValueError):
        return None
    if not (isfinite(baseline_generic) and isfinite(scenario_generic) and baseline_generic > 0 and scenario_generic > 0):
        return None
    final = result.weighted_cost_s * (scenario_generic / baseline_generic)
    return final if _finite_number(final) and final > 0 else None


def _snap_records(frame: Any, id_column: str, node_ids: list[Any], coordinates: Any, threshold_m: float, scipy: Any) -> list[SnapRecord]:
    tree = scipy["cKDTree"](coordinates)
    records: list[SnapRecord] = []
    for row in frame.sort_values(id_column, kind="stable").itertuples(index=False):
        record_id = str(getattr(row, id_column))
        geometry = getattr(row, "geometry")
        if geometry is None or geometry.is_empty:
            records.append(SnapRecord(record_id, None, None, False, "empty_geometry", None, None, "unresolved"))
            continue
        point = geometry.representative_point()
        px, py = float(point.x), float(point.y)
        distance, _ = tree.query((px, py), k=1)
        if not isfinite(float(distance)) or float(distance) > threshold_m:
            records.append(SnapRecord(record_id, None, float(distance) if isfinite(float(distance)) else None, False, "snap_distance_exceeds_threshold", px, py, "representative_point_on_surface"))
            continue
        # Resolve equal-distance nearest nodes deterministically by node id.
        nearby = tree.query_ball_point((px, py), r=float(distance) + 1e-9)
        node_index = min(nearby, key=lambda i: (((coordinates[i][0] - px) ** 2 + (coordinates[i][1] - py) ** 2), str(node_ids[i])))
        exact = float(((coordinates[node_index][0] - px) ** 2 + (coordinates[node_index][1] - py) ** 2) ** .5)
        records.append(SnapRecord(record_id, str(node_ids[node_index]), exact, True, None, px, py, "representative_point_on_surface"))
    return records


def _route_pairs(demands: list[SnapRecord], candidates: list[SnapRecord], node_ids: list[Any], graph: Any, config: ODConfig, scipy: Any) -> list[ODPair]:
    if not demands or not candidates:
        return []
    index = {str(node): position for position, node in enumerate(node_ids)}
    speed = PROFILES[config.profile_id].walk_speed_mps
    demand_indices = [index[snap.node_id] for snap in demands if snap.node_id is not None]
    pairs: list[ODPair] = []
    for start in range(0, len(candidates), config.dijkstra_batch_size):
        batch = candidates[start:start + config.dijkstra_batch_size]
        destination_indices = [index[snap.node_id] for snap in batch if snap.node_id is not None]
        distances = scipy["dijkstra"](graph, directed=True, indices=destination_indices, limit=config.max_access_cost_s)
        for candidate, distance_row in zip(batch, distances):
            for demand, demand_index in zip(demands, demand_indices):
                cost = float(distance_row[demand_index])
                origin_connector = (demand.distance_m or 0.0) / speed
                destination_connector = (candidate.distance_m or 0.0) / speed
                total = cost + origin_connector + destination_connector
                if not isfinite(cost) or total > config.max_access_cost_s:
                    continue
                if len(pairs) >= config.max_pairs:
                    raise NetworkODValidationError("routing produced more than max_pairs; tighten pre-screening or threshold")
                pairs.append(ODPair(
                    building_id=demand.record_id, facility_id=candidate.record_id,
                    profile_id=config.profile_id, profile_model_version=PROFILE_MODEL_VERSION,
                    scenario=config.scenario, origin_node_id=demand.node_id or "", destination_node_id=candidate.node_id or "",
                    origin_snap_distance_m=demand.distance_m or 0.0, destination_snap_distance_m=candidate.distance_m or 0.0,
                    network_core_cost_s=cost, origin_connector_cost_s=origin_connector,
                    destination_connector_cost_s=destination_connector, network_cost_s=total,
                    origin_provenance=demand.provenance,
                    destination_provenance=candidate.provenance,
                ))
    return pairs


def _base_metadata(config: ODConfig) -> dict[str, Any]:
    return {
        "analysis_crs": "EPSG:5253",
        "profile_id": config.profile_id,
        "profile_model_version": PROFILE_MODEL_VERSION,
        "scenario": config.scenario,
        "max_access_cost_s": config.max_access_cost_s,
        "snap_threshold_m": config.snap_threshold_m,
        "cost_model": "mobility.edge_cost uses a06 length_m/slope_pct. N0 has multiplier 1; N1/N2 multiply each valid profile edge cost by a06 scenario_generic_cost / a06 N0_generic_cost. Non-finite or non-positive ratios exclude the edge; a06 scenario passability is also applied.",
        "connector_cost_model": "Origin and destination snap distances are converted to seconds using the selected profile walk_speed_mps and included in network_cost_s and threshold checks.",
        "not_a_full_fur_result": True,
    }


def _noncritical_limitations(network: Any, profile: Any) -> list[str]:
    missing = {"steps", "surface_quality", "thermal_index", "shade_index"} - set(network.columns)
    limitations = [
        "a06 u→v direction is treated as the supplied source topology; one-way/directional semantics require source-level validation.",
        "Candidate/building representative points are deterministic geometry proxies, not verified entrances or source snap records.",
    ]
    if missing:
        limitations.insert(0, "a06 lacks " + ", ".join(sorted(missing)) + "; this profile uses explicit mobility-engine neutral assumptions for non-critical missing attributes.")
    return limitations


def _finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(float(value))


def export_sparse_od_manifest(routing: SparseODResult, *, source_hashes: dict[str, str] | None = None) -> dict[str, Any]:
    """Generate a versioned and verifiable sparse OD manifest compliant with candidate_od_data_audit.md."""
    accepted_demands = sum(1 for s in routing.demand_snaps if s.accepted)
    accepted_candidates = sum(1 for s in routing.candidate_snaps if s.accepted)
    min_cost = min((p.network_cost_s for p in routing.pairs), default=None)
    max_cost = max((p.network_cost_s for p in routing.pairs), default=None)
    mean_cost = sum(p.network_cost_s for p in routing.pairs) / len(routing.pairs) if routing.pairs else None
    return {
        "manifest_version": "1.0.0",
        "status": routing.status,
        "pair_count": len(routing.pairs),
        "demands_total": len(routing.demand_snaps),
        "demands_snapped": accepted_demands,
        "candidates_total": len(routing.candidate_snaps),
        "candidates_snapped": accepted_candidates,
        "profile_id": routing.metadata.get("profile_id"),
        "profile_model_version": routing.metadata.get("profile_model_version", PROFILE_MODEL_VERSION),
        "scenario": routing.metadata.get("scenario"),
        "analysis_crs": routing.metadata.get("analysis_crs", "EPSG:5253"),
        "max_access_cost_s": routing.metadata.get("max_access_cost_s"),
        "snap_threshold_m": routing.metadata.get("snap_threshold_m"),
        "source_hashes": source_hashes or {},
        "pairs_summary": {
            "min_cost_s": round(min_cost, 3) if min_cost is not None else None,
            "max_cost_s": round(max_cost, 3) if max_cost is not None else None,
            "mean_cost_s": round(mean_cost, 3) if mean_cost is not None else None,
        },
        "records": routing.records(),
    }


def export_sparse_od_parquet(routing: SparseODResult, target_path: Any) -> Any:
    """Export the sparse OD result as an audited Parquet table."""
    try:
        import pandas as pd
    except ImportError as exc:
        raise RuntimeError("pandas is required to export sparse OD Parquet.") from exc
    records = routing.records()
    df = pd.DataFrame.from_records(records)
    target = target_path if hasattr(target_path, "write_bytes") else __import__("pathlib").Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(target, index=False)
    return target
