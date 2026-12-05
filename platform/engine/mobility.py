"""Deterministic, profile-sensitive pedestrian edge costs for PARETİZ.

This is a transparent scenario model, not a clinical accessibility assessment or
a calibrated prediction of individual travel behaviour.  Its coefficients are
therefore versioned in code and every result retains the profile id/version.
They must be calibrated or sensitivity-tested before thesis-level causal or
real-world performance claims are made.

Critical attributes fail closed for profiles for which their absence could make
an edge appear accessible when it is not: wheelchair needs slope, steps and
surface data; thermal_sensitive needs thermal and shade data.  Other missing
optional attributes receive a neutral assumption and an explicit warning.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


SurfaceQuality = Literal["excellent", "good", "fair", "poor", "unpaved"]
PROFILE_MODEL_VERSION = "0.1.0"


@dataclass(frozen=True)
class MobilityProfile:
    """Versioned assumptions for one pedestrian scenario profile."""

    profile_id: str
    label: str
    walk_speed_mps: float
    max_slope_pct: float
    slope_sensitivity: float
    steps_penalty_seconds: float
    surface_sensitivity: float
    thermal_sensitivity: float
    steps_allowed: bool = True
    requires_complete_accessibility_data: bool = False
    requires_thermal_data: bool = False


PROFILES: dict[str, MobilityProfile] = {
    "adult": MobilityProfile("adult", "Standart yetişkin", 1.25, 12.0, 0.025, 2.0, 0.10, 0.10),
    "older_adult": MobilityProfile("older_adult", "Yaşlı yaya", 0.95, 9.0, 0.045, 3.5, 0.18, 0.18),
    "child": MobilityProfile("child", "Çocuk", 0.90, 8.0, 0.050, 3.0, 0.16, 0.14),
    "stroller": MobilityProfile("stroller", "Bebek arabalı kullanıcı", 0.85, 7.0, 0.055, 0.0, 0.24, 0.16, steps_allowed=False),
    "wheelchair": MobilityProfile(
        "wheelchair", "Tekerlekli sandalye kullanıcısı", 0.75, 5.0, 0.070, 0.0, 0.35, 0.18,
        steps_allowed=False, requires_complete_accessibility_data=True,
    ),
    "thermal_sensitive": MobilityProfile(
        "thermal_sensitive", "Termal duyarlı yaya", 0.90, 9.0, 0.040, 3.0, 0.18, 0.70,
        requires_thermal_data=True,
    ),
}


@dataclass(frozen=True)
class EdgeCost:
    """Result suitable for aggregation; all time/cost components are seconds."""

    traversable: bool
    travel_time_s: float | None
    weighted_cost_s: float | None
    components_s: dict[str, float]
    warnings: tuple[str, ...] = ()
    blocked_reason: str | None = None


_SURFACE_QUALITY: dict[str, float] = {
    "excellent": 1.0, "good": 0.9, "fair": 0.75, "poor": 0.55, "unpaved": 0.35,
}


def edge_cost(
    profile_id: str,
    *,
    length_m: float,
    slope_pct: float | None = None,
    steps: int | float | bool | None = None,
    surface_quality: SurfaceQuality | float | None = None,
    thermal_index: float | None = None,
    shade_index: float | None = None,
) -> EdgeCost:
    """Evaluate one directed network edge under a named mobility profile.

    ``slope_pct`` is absolute slope percentage. ``steps`` is step count (a
    boolean is accepted as zero/one for imported networks). Numeric
    ``surface_quality``, ``thermal_index`` and ``shade_index`` are bounded
    0..1; named surfaces use the mapping in :data:`_SURFACE_QUALITY`.
    """
    if profile_id not in PROFILES:
        raise ValueError(f"Unknown mobility profile: {profile_id}")
    if length_m < 0:
        raise ValueError("length_m must be non-negative")
    _validate_optional_nonnegative("slope_pct", slope_pct)
    step_count = _normalise_steps(steps)
    surface = _normalise_surface(surface_quality)
    thermal = _normalise_unit("thermal_index", thermal_index)
    shade = _normalise_unit("shade_index", shade_index)
    profile = PROFILES[profile_id]
    warnings: list[str] = []

    missing_accessibility = [name for name, value in (("slope_pct", slope_pct), ("steps", steps), ("surface_quality", surface_quality)) if value is None]
    if profile.requires_complete_accessibility_data and missing_accessibility:
        return _blocked("missing_required_accessibility_data:" + ",".join(missing_accessibility))
    if profile.requires_thermal_data and (thermal is None or shade is None):
        missing = [name for name, value in (("thermal_index", thermal), ("shade_index", shade)) if value is None]
        return _blocked("missing_required_thermal_data:" + ",".join(missing))

    if slope_pct is None:
        slope_pct = 0.0
        warnings.append("missing_slope_assumed_flat")
    if steps is None:
        step_count = 0.0
        warnings.append("missing_steps_assumed_zero")
    if surface is None:
        surface = 1.0
        warnings.append("missing_surface_assumed_excellent")
    if thermal is None:
        thermal = 0.0
        warnings.append("missing_thermal_assumed_neutral")
    if shade is None:
        shade = 0.0
        warnings.append("missing_shade_assumed_none")

    if slope_pct > profile.max_slope_pct:
        return _blocked("slope_exceeds_profile_limit", warnings)
    if step_count > 0 and not profile.steps_allowed:
        return _blocked("steps_not_allowed_for_profile", warnings)

    base_time = length_m / profile.walk_speed_mps
    slope_penalty = base_time * profile.slope_sensitivity * slope_pct
    surface_penalty = base_time * profile.surface_sensitivity * (1.0 - surface)
    step_penalty = step_count * profile.steps_penalty_seconds
    thermal_penalty = base_time * profile.thermal_sensitivity * thermal * (1.0 - shade)
    components = {
        "base_time": base_time,
        "slope_penalty": slope_penalty,
        "surface_penalty": surface_penalty,
        "steps_penalty": step_penalty,
        "thermal_penalty": thermal_penalty,
    }
    travel_time = base_time + slope_penalty + surface_penalty + step_penalty
    weighted_cost = travel_time + thermal_penalty
    return EdgeCost(True, travel_time, weighted_cost, components, tuple(warnings))


def _blocked(reason: str, warnings: list[str] | None = None) -> EdgeCost:
    return EdgeCost(False, None, None, {}, tuple(warnings or ()), reason)


def _validate_optional_nonnegative(name: str, value: float | None) -> None:
    if value is not None and value < 0:
        raise ValueError(f"{name} must be non-negative")


def _normalise_steps(value: int | float | bool | None) -> float | None:
    if value is None:
        return None
    number = float(value)
    if number < 0:
        raise ValueError("steps must be non-negative")
    return number


def _normalise_unit(name: str, value: float | None) -> float | None:
    if value is None:
        return None
    if not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be in the inclusive range 0..1")
    return float(value)


def _normalise_surface(value: SurfaceQuality | float | None) -> float | None:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return _SURFACE_QUALITY[value]
        except KeyError as exc:
            raise ValueError(f"Unknown surface_quality: {value}") from exc
    return _normalise_unit("surface_quality", float(value))
