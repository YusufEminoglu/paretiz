"""Canonical, self-verifying evidence manifests for PARETİZ experiments."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
import hashlib
import json
from pathlib import Path
import platform as runtime_platform
import sys
from typing import Any, Mapping, Sequence


EXECUTION_MANIFEST_SCHEMA_VERSION = 1
_CODE_FILES = ("experiment.py", "nsga2_runner.py", "portfolio.py", "network_od.py", "research_gates.py")


def canonical_json(value: Any) -> str:
    """Encode JSON deterministically, rejecting non-finite/non-JSON values."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def _instance_summary(instance: Any) -> dict[str, Any]:
    """Capture the mathematical instance, never arbitrary geometry or paths."""
    sparse_od = instance.sparse_od
    if isinstance(sparse_od, Mapping):
        pairs = [
            {"demand_id": str(demand_id), "facility_id": str(facility_id), "cost": cost}
            for (demand_id, facility_id), cost in sparse_od.items()
        ]
    else:
        pairs = [asdict(pair) if is_dataclass(pair) else pair for pair in sparse_od]
    return {
        "demands": [asdict(item) for item in instance.demands],
        "existing_facilities": [asdict(item) for item in instance.existing_facilities],
        "candidates": [asdict(item) for item in instance.candidates],
        "sparse_od": sorted(pairs, key=canonical_json),
        "access_threshold": instance.access_threshold,
    }


def build_execution_manifest(
    instance: Any,
    *,
    budget_proxy: float,
    planning_mode: str,
    profile_id: str,
    scenario: str,
    candidate_ids: Sequence[str] | None,
    seeds: Sequence[int],
    nsga2_config: Any,
    input_manifest_hashes: Mapping[str, str] | None,
    metadata: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Create a deterministic pre-execution evidence manifest."""
    engine_root = Path(__file__).resolve().parent
    code_hashes = {name: _file_sha256(engine_root / name) for name in _CODE_FILES}
    snapshot = _instance_summary(instance)
    return {
        "schema_version": EXECUTION_MANIFEST_SCHEMA_VERSION,
        "kind": "paretiz_execution_evidence",
        "analysis_crs": (metadata or {}).get("analysis_crs", "EPSG:5253"),
        "input_manifest_hashes": dict(sorted((input_manifest_hashes or {}).items())),
        "instance_sha256": sha256_json(snapshot),
        "instance_counts": {
            "demands": len(instance.demands),
            "existing_facilities": len(instance.existing_facilities),
            "candidates": len(instance.candidates),
            "sparse_od_pairs": len(snapshot["sparse_od"]),
        },
        "run_contract": {
            "planning_mode": planning_mode,
            "profile_id": profile_id,
            "scenario": scenario,
            "budget_proxy": budget_proxy,
            "candidate_ids": sorted(candidate_ids) if candidate_ids is not None else None,
            "seeds": list(seeds),
            "nsga2_config": asdict(nsga2_config),
        },
        "code_sha256": code_hashes,
        "environment": {
            "python": sys.version.split()[0],
            "implementation": runtime_platform.python_implementation(),
            "platform": runtime_platform.platform(),
        },
    }


def seal_execution_manifest(manifest: Mapping[str, Any], outcome: Mapping[str, Any]) -> dict[str, Any]:
    """Bind a completed outcome to an immutable pre-execution manifest."""
    body = dict(manifest)
    body["outcome_sha256"] = sha256_json(outcome)
    body["manifest_sha256"] = sha256_json(body)
    return body


def verify_execution_manifest(manifest: Any) -> bool:
    """Return ``True`` only when a complete manifest's seal is intact."""
    if not isinstance(manifest, dict):
        return False
    seal = manifest.get("manifest_sha256")
    if not isinstance(seal, str) or len(seal) != 64 or not isinstance(manifest.get("outcome_sha256"), str):
        return False
    unsigned = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    try:
        return sha256_json(unsigned) == seal
    except (TypeError, ValueError):
        return False
