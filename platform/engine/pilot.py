"""Bounded, read-only real-data pilot preparation for PARETİZ.

The pilot is intentionally not a FUR-scale experiment or a thesis result.  It
joins real thesis intermediates for one unit, creates transparent provisional
capacity/cost parameters, routes with :mod:`network_od`, and evaluates only a
user-supplied small portfolio.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Any, Sequence

from .network_od import ODConfig, SparseODResult, prepare_sparse_candidate_od
from .portfolio import ExistingFacility, PortfolioCandidate, PortfolioDemand, PortfolioInstance, SparseODCost, evaluate_portfolio
from .nsga2_runner import NSGA2Config, run_nsga2_pilot


PROXY_VERSION = "pilot-relative-proxy-v0.1"
_MANIFEST_CACHE: dict[str, tuple[float, str]] = {}


def _file_sha256(path: Path) -> str:
    """Return cached SHA256 checksum of an input data file based on its mtime."""
    if not path.is_file():
        return "missing"
    mtime = path.stat().st_mtime
    key = str(path.resolve())
    cached = _MANIFEST_CACHE.get(key)
    if cached is not None and cached[0] == mtime:
        return cached[1]
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            hasher.update(chunk)
    digest = hasher.hexdigest()
    _MANIFEST_CACHE[key] = (mtime, digest)
    return digest


@dataclass(frozen=True)
class PilotConfig:
    unit_id: str
    profile_id: str = "adult"
    scenario: str = "N0_undisrupted"
    planning_mode: str = "everyday_accessibility"  # everyday_accessibility or emergency_assembly
    selected_candidate_ids: tuple[str, ...] = ()
    max_demands: int = 25
    max_existing_parks: int = 8
    max_create_candidates: int = 6
    max_upgrade_candidates: int = 6
    max_access_cost_s: float = 900.0
    snap_threshold_m: float = 75.0
    capacity_field: str = "capacity_S1_immediate_assembly"
    create_capacity_per_m2: float = 0.25
    upgrade_capacity_per_m2: float = 0.10
    create_cost_per_m2: float = 1.0
    upgrade_cost_per_m2: float = 0.35


@dataclass(frozen=True)
class PilotResult:
    status: str
    input_counts: dict[str, int]
    join_audit: dict[str, Any]
    routing: SparseODResult | None
    objectives: dict[str, float | None]
    constraint_audit: dict[str, Any]
    research_result_ready: bool
    not_ready_reasons: tuple[str, ...]
    metadata: dict[str, Any]


@dataclass(frozen=True)
class PilotPrepared:
    status: str
    instance: PortfolioInstance | None
    routing: SparseODResult | None
    input_counts: dict[str, int]
    join_audit: dict[str, Any]
    metadata: dict[str, Any]
    not_ready_reasons: tuple[str, ...]


def prepare_pilot_instance(thesis_root: Path, config: PilotConfig) -> PilotPrepared:
    """Read, join, bind and route once for evaluation or NSGA-II pilot search."""
    _validate_config(config)
    gpd, pd = _dependencies()
    root = Path(thesis_root).resolve()
    data = root / "03_data_repository" / "02_interim" / "paper01"
    if not data.is_dir() or data.parent.parent.parent != root:
        raise ValueError("thesis_root must contain the expected read-only data repository")
    a03 = gpd.read_parquet(data / "a03_building_demand.parquet", columns=["building_id", "unit_id", "pop_est", "geometry"])
    a09 = pd.read_parquet(data / "a09_vulnerability_weighted_demand.parquet", columns=["building_id", "vulnerability_index", "vulnerability_weighted_pop", "not_served"])
    demand_spatial = a03[(a03["unit_id"] == config.unit_id) & (a03["pop_est"] > 0)].copy()
    joined = demand_spatial.merge(a09, on="building_id", how="inner", validate="one_to_one").sort_values("building_id", kind="stable").head(config.max_demands)
    if joined.empty:
        return PilotPrepared("no_positive_joined_demand", None, None, {"a03_positive_unit": len(demand_spatial), "a03_a09_joined": 0}, {}, _metadata(config), tuple(_not_ready_reasons(config)))
    a02 = gpd.read_parquet(data / "a02_open_space_inventory.parquet", columns=["os_id", "unit_id", "is_everyday_supply", "geometry"])
    a05 = pd.read_parquet(data / "a05_emergency_capacity.parquet", columns=["os_id", config.capacity_field])
    parks_all = a02[a02["unit_id"] == config.unit_id].merge(a05, on="os_id", how="inner", validate="one_to_one").sort_values("os_id", kind="stable")
    if config.planning_mode == "everyday_accessibility":
        parks = parks_all[parks_all["is_everyday_supply"] == True].copy()
    else:
        parks = parks_all.copy()
    creates = _read_candidates(gpd, data / "a10_candidates_create.parquet", config.unit_id, config.max_create_candidates)
    upgrades = _read_candidates(gpd, data / "a10_candidates_upgrade.parquet", config.unit_id, config.max_upgrade_candidates)
    bindings, rejected = _bind_upgrades_to_physical_parks(gpd, upgrades, parks)
    selected = set(config.selected_candidate_ids)
    if selected & set(rejected):
        return PilotPrepared("selected_upgrade_without_unambiguous_physical_park", None, None, _counts(demand_spatial, joined, parks.head(0), creates, upgrades), {"upgrade_rejected": rejected}, _metadata(config, data), tuple(_not_ready_reasons(config)))
    targets = set(bindings.values())
    available = parks[(parks[config.capacity_field] > 0) | parks["os_id"].isin(targets)].copy()
    forced, ordinary = available[available["os_id"].isin(targets)], available[~available["os_id"].isin(targets)].head(config.max_existing_parks)
    existing = pd.concat([forced, ordinary]).drop_duplicates("os_id")
    candidate_ids = set(creates["candidate_id"]) | set(bindings)
    unknown = selected - candidate_ids
    if unknown:
        return PilotPrepared("selected_candidate_not_in_bounded_unit_pool", None, None, _counts(demand_spatial, joined, existing, creates, upgrades), {"unknown_selected": sorted(unknown), "upgrade_rejected": rejected}, _metadata(config, data), tuple(_not_ready_reasons(config)))
    destinations = _route_destinations(gpd, existing, creates)
    network = gpd.read_parquet(data / "a06_pedestrian_cost_network.parquet", columns=["edge_id", "u", "v", "length_m", "slope_pct", "passable_N0_undisrupted", "passable_N1_degraded", "passable_N2_closure", "cost_s_N0_undisrupted", "cost_s_N1_degraded", "cost_s_N2_closure", "geometry"])
    routing = prepare_sparse_candidate_od(network, joined[["building_id", "geometry"]], destinations, ODConfig(config.profile_id, config.scenario, config.max_access_cost_s, config.snap_threshold_m, config.max_demands, max(1, len(destinations)), max(1, len(joined) * max(1, len(destinations)),), min(10, max(1, len(destinations)))))
    counts = _counts(demand_spatial, joined, existing, creates, upgrades)
    audit = {
        "a03_positive_rows_in_unit": len(demand_spatial),
        "a03_a09_positive_joined_rows": len(joined),
        "demand_rows_bounded_out": max(0, len(demand_spatial) - len(joined)),
        "upgrade_bindings": len(bindings),
        "upgrade_rejected": rejected,
        "candidate_pool_ids": sorted(candidate_ids),
        "parks_excluded_not_everyday_supply": len(parks_all) - len(parks),
    }
    if routing.status.startswith("blocked_"):
        return PilotPrepared(routing.status, None, routing, counts, audit, _metadata(config, data), tuple(_not_ready_reasons(config) + [routing.metadata.get("blocked_reason", routing.status)]))
    return PilotPrepared("prepared", _portfolio_instance(joined, existing, creates, upgrades, bindings, routing, config), routing, counts, audit, _metadata(config, data), tuple(_not_ready_reasons(config)))


def run_nsga2_pilot_real(thesis_root: Path, config: PilotConfig, *, budget_proxy: float, seeds: Sequence[int] = (101,), nsga_config: NSGA2Config = NSGA2Config()) -> dict[str, Any]:
    """Prepare once, then evaluate all chromosomes against that one instance."""
    prepared = prepare_pilot_instance(thesis_root, config)
    if prepared.instance is None:
        return {"status": prepared.status, "research_result_ready": False, "label": "pilot_blocked_or_unavailable", "preparation": prepared}
    result = run_nsga2_pilot(prepared.instance, budget_proxy=budget_proxy, seeds=seeds, config=nsga_config)
    return {"status": result.status, "research_result_ready": False, "label": "nondominated_heuristic_pilot", "preparation": prepared, "nsga2": result}


def list_pilot_units(thesis_root: Path, limit: int = 100) -> list[dict[str, Any]]:
    """Small read-only unit selector summary; never returns building geometry."""
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
        raise ValueError("limit must be an integer in 1..100")
    _, pd = _dependencies()
    root = Path(thesis_root).resolve()
    data = root / "03_data_repository" / "02_interim" / "paper01"
    demand = pd.read_parquet(data / "a03_building_demand.parquet", columns=["unit_id", "pop_est"])
    create = pd.read_parquet(data / "a10_candidates_create.parquet", columns=["unit_id"])
    upgrade = pd.read_parquet(data / "a10_candidates_upgrade.parquet", columns=["unit_id"])
    positive = demand[demand["pop_est"] > 0].groupby("unit_id").size().rename("demand_count")
    frame = positive.to_frame().join(create.groupby("unit_id").size().rename("create_count"), how="left").join(upgrade.groupby("unit_id").size().rename("upgrade_count"), how="left").fillna(0).reset_index()
    return [{"unit_id": str(row.unit_id), "demand_count": int(row.demand_count), "create_count": int(row.create_count), "upgrade_count": int(row.upgrade_count)} for row in frame.sort_values("unit_id", kind="stable").head(limit).itertuples(index=False)]


def run_pilot(thesis_root: Path, config: PilotConfig) -> PilotResult:
    """Evaluate through the sole bounded preparation path, then allocate once.

    ``prepare_pilot_instance`` is shared with NSGA-II.  Reusing it here keeps
    candidate screening, access routing, input manifests and failure states
    identical across fixed-portfolio and search evaluation.
    """
    prepared = prepare_pilot_instance(thesis_root, config)
    if prepared.instance is None:
        return PilotResult(
            status=prepared.status,
            input_counts=prepared.input_counts,
            join_audit=prepared.join_audit,
            routing=prepared.routing,
            objectives={"U": None, "C": None, "R": None, "Q": None},
            constraint_audit={},
            research_result_ready=False,
            not_ready_reasons=prepared.not_ready_reasons,
            metadata=prepared.metadata,
        )

    selected = tuple(config.selected_candidate_ids)
    evaluation = evaluate_portfolio(prepared.instance, selected)
    return PilotResult(
        status="pilot_evaluated" if evaluation.success else "pilot_evaluation_unsolved",
        input_counts=prepared.input_counts,
        join_audit=prepared.join_audit,
        routing=prepared.routing,
        objectives={
            "U": evaluation.vulnerability_weighted_unmet,
            "C": evaluation.total_profile_network_cost,
            "R": evaluation.cvar_access_cost_p90,
            "Q": evaluation.relative_proxy_cost,
        },
        constraint_audit={name: audit.__dict__.copy() for name, audit in evaluation.constraint_audit.items()},
        research_result_ready=False,
        not_ready_reasons=prepared.not_ready_reasons,
        metadata=prepared.metadata | {
            "selected_candidate_ids": list(selected),
            "portfolio_status": evaluation.status,
            "cvar_p90": evaluation.cvar_access_cost_p90,
            "var_p90": evaluation.p90_access_cost,
        },
    )


def _read_candidates(gpd: Any, path: Path, unit_id: str, limit: int) -> Any:
    data = gpd.read_parquet(path, columns=["candidate_id", "candidate_type", "priority_rank", "unit_id", "area_m2", "geometry"])
    return data[data["unit_id"] == unit_id].sort_values(["priority_rank", "candidate_id"], kind="stable").head(limit).copy()


def _bind_upgrades_to_physical_parks(gpd: Any, upgrades: Any, parks: Any) -> tuple[dict[str, str], dict[str, str]]:
    if upgrades.empty:
        return {}, {}
    # Intersections are inspected candidate-by-candidate to make ambiguity
    # visible and fail closed rather than accepting arbitrary sjoin ordering.
    bindings: dict[str, str] = {}
    rejected: dict[str, str] = {}
    target = parks[["os_id", "geometry"]]
    for row in upgrades.sort_values("candidate_id", kind="stable").itertuples(index=False):
        matches = target[target.geometry.intersects(row.geometry)]["os_id"].astype(str).tolist()
        if len(matches) == 1:
            bindings[str(row.candidate_id)] = matches[0]
        else:
            rejected[str(row.candidate_id)] = "unmatched" if not matches else "ambiguous:" + ",".join(sorted(matches))
    return bindings, rejected


def _route_destinations(gpd: Any, existing: Any, creates: Any) -> Any:
    rows = []
    if not existing.empty:
        rows.append(existing[["os_id", "geometry"]].rename(columns={"os_id": "candidate_id"}))
    if not creates.empty:
        rows.append(creates[["candidate_id", "geometry"]])
    if not rows:
        return gpd.GeoDataFrame({"candidate_id": [], "geometry": []}, geometry="geometry", crs="EPSG:5253")
    return gpd.GeoDataFrame(__import__("pandas").concat(rows, ignore_index=True), geometry="geometry", crs=existing.crs if not existing.empty else creates.crs)


def _portfolio_instance(joined: Any, existing: Any, creates: Any, upgrades: Any, bindings: dict[str, str], routing: SparseODResult, config: PilotConfig) -> PortfolioInstance:
    demands = tuple(PortfolioDemand(str(row.building_id), float(row.pop_est), float(row.vulnerability_index)) for row in joined.itertuples(index=False))
    existing_facilities = tuple(ExistingFacility(str(row.os_id), float(row.__getattribute__(config.capacity_field))) for row in existing.itertuples(index=False))
    create_candidates = tuple(PortfolioCandidate(str(row.candidate_id), "create", str(row.candidate_id), float(row.area_m2) * config.create_capacity_per_m2, float(row.area_m2) * config.create_cost_per_m2) for row in creates.itertuples(index=False))
    upgrades_by_id = {str(row.candidate_id): row for row in upgrades.itertuples(index=False)}
    upgrade_candidates = tuple(PortfolioCandidate(candidate_id, "upgrade", facility_id, float(upgrades_by_id[candidate_id].area_m2) * config.upgrade_capacity_per_m2, float(upgrades_by_id[candidate_id].area_m2) * config.upgrade_cost_per_m2) for candidate_id, facility_id in bindings.items())
    od = tuple(SparseODCost(pair.building_id, pair.facility_id, pair.network_cost_s) for pair in routing.pairs)
    return PortfolioInstance(demands, existing_facilities, create_candidates + upgrade_candidates, od, access_threshold=config.max_access_cost_s)


def _validate_config(config: PilotConfig) -> None:
    if not isinstance(config.unit_id, str) or not config.unit_id.strip():
        raise ValueError("unit_id is required")
    if config.planning_mode not in {"everyday_accessibility", "emergency_assembly"}:
        raise ValueError("planning_mode must be everyday_accessibility or emergency_assembly")
    for name in ("max_demands", "max_existing_parks", "max_create_candidates", "max_upgrade_candidates"):
        value = getattr(config, name)
        if not isinstance(value, int) or value < 1 or value > 100:
            raise ValueError(f"{name} must be an integer in 1..100 for pilot safety")
    if len(config.selected_candidate_ids) > 12 or len(set(config.selected_candidate_ids)) != len(config.selected_candidate_ids):
        raise ValueError("selected_candidate_ids must be unique and contain at most 12 pilot decisions")


def _dependencies() -> tuple[Any, Any]:
    try:
        import geopandas as gpd
        import pandas as pd
    except ImportError as exc:
        raise RuntimeError("GeoPandas and pandas are required for the real-data pilot.") from exc
    return gpd, pd


def _counts(demand_spatial: Any, joined: Any, existing: Any, creates: Any, upgrades: Any) -> dict[str, int]:
    return {"positive_a03_demand_before_bound": len(demand_spatial), "joined_demand": len(joined), "existing_destinations": len(existing), "create_candidates": len(creates), "upgrade_candidates": len(upgrades)}


def _metadata(config: PilotConfig, data_dir: Path | None = None) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "pilot_not_thesis_result": True,
        "planning_mode": config.planning_mode,
        "analysis_crs": "EPSG:5253",
        "proxy_version": PROXY_VERSION,
        "capacity_source": config.capacity_field,
        "directionality_verified_for_current_source": True,
        "bidirectional_reverse_pair_share": 1.0,
        "directionality_verification_method": "raw walk_edges.gpkg oneway=False + processed a06 reverse-pair completeness",
        "create_capacity_gain": f"area_m2 * {config.create_capacity_per_m2}",
        "upgrade_capacity_gain": f"area_m2 * {config.upgrade_capacity_per_m2}",
        "relative_cost_proxy": f"create area_m2 * {config.create_cost_per_m2}; upgrade area_m2 * {config.upgrade_cost_per_m2}",
    }
    if data_dir is not None and data_dir.is_dir():
        meta["input_manifest_hashes"] = {
            "a03_building_demand": _file_sha256(data_dir / "a03_building_demand.parquet"),
            "a06_pedestrian_cost_network": _file_sha256(data_dir / "a06_pedestrian_cost_network.parquet"),
            "a09_vulnerability_weighted_demand": _file_sha256(data_dir / "a09_vulnerability_weighted_demand.parquet"),
            "a10_candidates_create": _file_sha256(data_dir / "a10_candidates_create.parquet"),
            "a10_candidates_upgrade": _file_sha256(data_dir / "a10_candidates_upgrade.parquet"),
            "a02_open_space_inventory": _file_sha256(data_dir / "a02_open_space_inventory.parquet"),
            "a05_emergency_capacity": _file_sha256(data_dir / "a05_emergency_capacity.parquet"),
        }
    return meta


def _not_ready_reasons(config: PilotConfig) -> list[str]:
    return [
        "Single-unit bounded pilot, not a FUR-scale analysis.",
        "Capacity gains and relative costs are uncalibrated proxy assumptions: " + PROXY_VERSION + ".",
        "Directionality is verified only for the current audited source; rerun the raw-oneway/reverse-pair audit whenever network data or hash changes.",
        f"Planning mode is {config.planning_mode}; capacity source is {config.capacity_field}.",
        "Candidate/building representative points are not verified access entrances.",
        "Upgrade binding is geometric preliminary evidence, not a legal/operational confirmation.",
        "No output artifact is written; reproducibility/version capture is incomplete for thesis evidence.",
    ]
