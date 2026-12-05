"""Scenario contracts and pure validation for reproducible future runs."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .mobility import PROFILE_MODEL_VERSION, PROFILES, edge_cost


def _profile_status(profile: Any) -> str:
    if profile.requires_complete_accessibility_data:
        return "requires_complete_accessibility_data"
    if profile.requires_thermal_data:
        return "requires_thermal_data"
    return "baseline" if profile.profile_id == "adult" else "parameterised"


# Projected directly from the mobility model: a second coefficient catalogue
# cannot drift from the cost engine.
PROFILE_CATALOG: tuple[dict[str, Any], ...] = tuple(
    {
        "id": profile.profile_id,
        "label": profile.label,
        "status": _profile_status(profile),
        "model_version": PROFILE_MODEL_VERSION,
    }
    for profile in PROFILES.values()
)
PROFILE_IDS = frozenset(profile["id"] for profile in PROFILE_CATALOG)
ALLOWED_INTERVENTIONS = frozenset({"create", "upgrade"})
PLANNING_MODES = frozenset({"everyday_accessibility", "emergency_assembly"})
PLANNING_MODE_CATALOG = (
    {
        "id": "everyday_accessibility",
        "label": "Günlük kamusal park erişilebilirliği",
        "default_scenario": "N0_undisrupted",
        "default_max_access_cost_s": 900.0,
        "supply_filter": "is_everyday_supply",
        "capacity_model": "everyday_area_norm",
    },
    {
        "id": "emergency_assembly",
        "label": "Afet sonrası acil toplanma hazırbulunuşluğu",
        "default_scenario": "N1_degraded",
        "default_max_access_cost_s": 600.0,
        "supply_filter": "emergency_assembly_supply",
        "capacity_model": "capacity_S1_immediate_assembly",
    },
)
_EDGE_FIELDS = frozenset({"profile_id", "length_m", "slope_pct", "steps", "surface_quality", "thermal_index", "shade_index"})


def preview_edge_cost(payload: dict[str, Any]) -> dict[str, Any]:
    """Return one transparent edge QA preview, never a route result."""
    if not isinstance(payload, dict):
        raise ValueError("JSON object required.")
    unknown = set(payload) - _EDGE_FIELDS
    if unknown:
        raise ValueError("Unsupported edge preview field(s): " + ", ".join(sorted(unknown)))
    if "profile_id" not in payload or "length_m" not in payload:
        raise ValueError("profile_id and length_m are required.")
    try:
        result = edge_cost(**payload)
    except (TypeError, ValueError) as exc:
        raise ValueError(str(exc)) from exc
    response = asdict(result)
    response["warnings"] = list(result.warnings)
    response["profile_id"] = payload["profile_id"]
    response["model_version"] = PROFILE_MODEL_VERSION
    response["note"] = "Single-edge mobility preview for QA only; it is not a route, assignment, or optimisation result."
    return response


def validate_scenario(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate only the v1 decision space; never silently coerce inputs."""
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if not isinstance(payload, dict):
        return {"valid": False, "errors": [{"field": "body", "message": "JSON object required."}], "warnings": []}

    name = payload.get("name", "")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
        errors.append({"field": "name", "message": "A scenario name of 1-120 characters is required."})

    profile_id = payload.get("profile_id")
    if profile_id not in PROFILE_IDS:
        errors.append({"field": "profile_id", "message": "Choose an available user profile."})
    elif profile_id in {"wheelchair", "thermal_sensitive"}:
        warnings.append({"field": "profile_id", "message": "This profile needs network attributes not yet validated in the v1 runner."})

    budget = payload.get("budget_proxy")
    if not isinstance(budget, (int, float)) or isinstance(budget, bool) or budget <= 0:
        errors.append({"field": "budget_proxy", "message": "budget_proxy must be a positive number."})

    interventions = payload.get("intervention_types", ["create", "upgrade"])
    if not isinstance(interventions, list) or not interventions:
        errors.append({"field": "intervention_types", "message": "At least one intervention type is required."})
    elif any(item not in ALLOWED_INTERVENTIONS for item in interventions):
        errors.append({"field": "intervention_types", "message": "Only create and upgrade are in the v1 decision space."})

    seeds = payload.get("seeds", [101, 202, 303])
    if not isinstance(seeds, list) or not seeds or any(not isinstance(seed, int) or isinstance(seed, bool) for seed in seeds):
        errors.append({"field": "seeds", "message": "seeds must be a non-empty list of integers."})
    elif len(seeds) < 10:
        warnings.append({"field": "seeds", "message": "Final NSGA-II evidence requires at least 10 independent seeds; this is not yet a final run."})

    planning_mode = payload.get("planning_mode", "everyday_accessibility")
    if planning_mode not in PLANNING_MODES:
        errors.append({"field": "planning_mode", "message": f"Choose an available planning mode: {', '.join(sorted(PLANNING_MODES))}."})

    if payload.get("include_connect") is True:
        errors.append({"field": "include_connect", "message": "connect is excluded until it recomputes network costs."})

    return {"valid": not errors, "errors": errors, "warnings": warnings}
