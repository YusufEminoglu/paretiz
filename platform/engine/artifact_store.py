"""Append-only evidence storage for completed, explicitly non-final experiments.

The store persists only locally generated execution evidence.  It never writes
to thesis inputs, never promotes a pilot to a research result, and validates
both the experiment's sealed manifest and its own append-only hash chain on
every load.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from threading import Lock
from typing import Any, Mapping
from uuid import UUID, uuid4

from .run_manifest import sha256_json, verify_execution_manifest


EXPERIMENT_ARTIFACT_SCHEMA_VERSION = 1
_ARTIFACT_FIELDS = {
    "id", "created_at", "status", "scientific_status", "research_result_ready",
    "planning_mode", "profile_id", "scenario", "execution_manifest",
    "execution_manifest_sha256", "outcome_sha256", "summary",
    "previous_record_sha256", "record_sha256",
}
_MAX_PAGE_SIZE = 100


class ExperimentArtifactStorageError(RuntimeError):
    """An experiment evidence file cannot be safely read or written."""


@dataclass(frozen=True)
class ExperimentArtifact:
    id: str
    created_at: str
    status: str
    scientific_status: str
    research_result_ready: bool
    planning_mode: str
    profile_id: str
    scenario: str
    execution_manifest: dict[str, Any]
    execution_manifest_sha256: str
    outcome_sha256: str
    summary: dict[str, Any]
    previous_record_sha256: str | None
    record_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _copy(artifact: ExperimentArtifact) -> ExperimentArtifact:
    return ExperimentArtifact(**json.loads(json.dumps(artifact.to_dict(), ensure_ascii=False, sort_keys=True)))


def _record_material(artifact: ExperimentArtifact) -> dict[str, Any]:
    return {
        "id": artifact.id,
        "created_at": artifact.created_at,
        "status": artifact.status,
        "scientific_status": artifact.scientific_status,
        "research_result_ready": artifact.research_result_ready,
        "planning_mode": artifact.planning_mode,
        "profile_id": artifact.profile_id,
        "scenario": artifact.scenario,
        "execution_manifest_sha256": artifact.execution_manifest_sha256,
        "outcome_sha256": artifact.outcome_sha256,
        "summary_sha256": sha256_json(artifact.summary),
        "previous_record_sha256": artifact.previous_record_sha256,
    }


def _validate_sha256(value: Any, field: str) -> str:
    if not isinstance(value, str) or len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ExperimentArtifactStorageError(f"Artifact field {field} must be a lowercase SHA-256 digest.")
    return value


def _summary(result: Mapping[str, Any]) -> dict[str, Any]:
    """Store the auditable result without duplicating its sealed manifest."""
    allowed = (
        "experiment_id", "created_at", "status", "research_result_ready", "planning_mode",
        "profile_id", "scenario", "budget_proxy", "seeds", "pareto_front_size",
        "solutions", "candidate_selection_frequency", "diagnostics", "quality_metrics",
        "audit_report", "metadata",
    )
    return {key: result.get(key) for key in allowed if key in result}


class JsonExperimentArtifactStore:
    """Atomic local append-only store for sealed experiment outputs."""

    def __init__(self, storage_path: Path, *, storage_root: Path | None = None) -> None:
        self._path = self._safe_path(storage_path, storage_root)
        self._lock = Lock()
        self._artifacts = self._load()

    @staticmethod
    def _safe_path(storage_path: Path, storage_root: Path | None) -> Path:
        if not isinstance(storage_path, Path):
            raise TypeError("storage_path must be a pathlib.Path.")
        path = storage_path.expanduser().resolve()
        root = (storage_root if storage_root is not None else path.parent).expanduser().resolve()
        if path == root or root not in path.parents:
            raise ExperimentArtifactStorageError("Artifact storage path escapes its configured storage root.")
        if path.suffix.lower() != ".json":
            raise ExperimentArtifactStorageError("Artifact storage path must use a .json extension.")
        return path

    def append(self, experiment_result: Mapping[str, Any]) -> ExperimentArtifact:
        if not isinstance(experiment_result, Mapping):
            raise ExperimentArtifactStorageError("Experiment artifact must be a JSON object.")
        try:
            result = json.loads(json.dumps(dict(experiment_result), ensure_ascii=False, sort_keys=True, allow_nan=False))
        except (TypeError, ValueError) as exc:
            raise ExperimentArtifactStorageError("Experiment artifact must be JSON serializable.") from exc
        manifest = result.get("execution_manifest")
        if not verify_execution_manifest(manifest):
            raise ExperimentArtifactStorageError("Experiment execution manifest is missing or its SHA-256 seal is invalid.")
        if result.get("status") not in {"completed_pilot", "completed_experiment", "completed"}:
            raise ExperimentArtifactStorageError("Only completed experiment outputs can be persisted as evidence artifacts.")
        if result.get("research_result_ready") is not False:
            raise ExperimentArtifactStorageError("This bounded pilot artifact store only accepts explicitly non-final outputs.")

        with self._lock:
            previous = self._last_hash()
            artifact = self._new_artifact(result, manifest, previous)
            self._artifacts[artifact.id] = artifact
            try:
                self._persist()
            except ExperimentArtifactStorageError:
                del self._artifacts[artifact.id]
                raise
            return _copy(artifact)

    def list(
        self, *, offset: int = 0, limit: int = 25, status: str | None = None,
        planning_mode: str | None = None, profile_id: str | None = None,
    ) -> tuple[list[ExperimentArtifact], int]:
        self._validate_page(offset, limit)
        filters = {"status": status, "planning_mode": planning_mode, "profile_id": profile_id}
        if any(value is not None and (not isinstance(value, str) or not value) for value in filters.values()):
            raise ExperimentArtifactStorageError("Artifact filters must be non-empty strings.")
        with self._lock:
            rows = list(reversed(self._artifacts.values()))
            for field, value in filters.items():
                if value is not None:
                    rows = [artifact for artifact in rows if getattr(artifact, field) == value]
            return [_copy(artifact) for artifact in rows[offset:offset + limit]], len(rows)

    def get(self, artifact_id: str) -> ExperimentArtifact | None:
        with self._lock:
            record = self._artifacts.get(artifact_id)
            return _copy(record) if record else None

    def verify(self, artifact_id: str) -> dict[str, Any] | None:
        with self._lock:
            artifact = self._artifacts.get(artifact_id)
            if artifact is None:
                return None
            self._verify_chain()
            return {
                "artifact_id": artifact.id,
                "verified": True,
                "execution_manifest_verified": verify_execution_manifest(artifact.execution_manifest),
                "record_sha256": artifact.record_sha256,
                "outcome_sha256": artifact.outcome_sha256,
            }

    def integrity_summary(self) -> dict[str, Any]:
        with self._lock:
            self._verify_chain()
            return {
                "schema_version": EXPERIMENT_ARTIFACT_SCHEMA_VERSION,
                "artifact_count": len(self._artifacts),
                "head_record_sha256": self._last_hash(),
                "verified": True,
            }

    def _new_artifact(self, result: dict[str, Any], manifest: dict[str, Any], previous: str | None) -> ExperimentArtifact:
        artifact = ExperimentArtifact(
            id=str(uuid4()),
            created_at=datetime.now(timezone.utc).isoformat(),
            status=result["status"],
            scientific_status="pilot_not_final",
            research_result_ready=False,
            planning_mode=str(result.get("planning_mode", "")),
            profile_id=str(result.get("profile_id", "")),
            scenario=str(result.get("scenario", "")),
            execution_manifest=manifest,
            execution_manifest_sha256=manifest["manifest_sha256"],
            outcome_sha256=manifest["outcome_sha256"],
            summary=_summary(result),
            previous_record_sha256=previous,
            record_sha256="",
        )
        return ExperimentArtifact(**{**artifact.to_dict(), "record_sha256": sha256_json(_record_material(artifact))})

    def _load(self) -> dict[str, ExperimentArtifact]:
        if not self._path.exists():
            return {}
        try:
            document = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ExperimentArtifactStorageError(f"Cannot read artifact file {self._path}: {exc}") from exc
        if not isinstance(document, dict) or document.get("schema_version") != EXPERIMENT_ARTIFACT_SCHEMA_VERSION or not isinstance(document.get("artifacts"), list):
            raise ExperimentArtifactStorageError("Artifact file has an unsupported schema or invalid collection.")
        loaded: dict[str, ExperimentArtifact] = {}
        for raw in document["artifacts"]:
            artifact = self._parse_artifact(raw)
            if artifact.id in loaded:
                raise ExperimentArtifactStorageError("Artifact file contains duplicate identifiers.")
            loaded[artifact.id] = artifact
        self._artifacts = loaded
        self._verify_chain()
        return loaded

    def _parse_artifact(self, raw: Any) -> ExperimentArtifact:
        if not isinstance(raw, dict) or set(raw) != _ARTIFACT_FIELDS:
            raise ExperimentArtifactStorageError("Artifact file contains an invalid record.")
        try:
            UUID(raw["id"])
            datetime.fromisoformat(raw["created_at"])
        except (TypeError, ValueError, AttributeError) as exc:
            raise ExperimentArtifactStorageError("Artifact file contains invalid metadata.") from exc
        if raw["scientific_status"] != "pilot_not_final" or raw["research_result_ready"] is not False:
            raise ExperimentArtifactStorageError("Artifact record attempts to claim a final research result.")
        if not all(isinstance(raw[key], str) and raw[key] for key in ("status", "planning_mode", "profile_id", "scenario")):
            raise ExperimentArtifactStorageError("Artifact record contains invalid run labels.")
        if not isinstance(raw["summary"], dict) or not isinstance(raw["execution_manifest"], dict):
            raise ExperimentArtifactStorageError("Artifact record contains invalid structured evidence.")
        for field in ("execution_manifest_sha256", "outcome_sha256", "record_sha256"):
            _validate_sha256(raw[field], field)
        if raw["previous_record_sha256"] is not None:
            _validate_sha256(raw["previous_record_sha256"], "previous_record_sha256")
        artifact = ExperimentArtifact(**raw)
        if artifact.execution_manifest.get("manifest_sha256") != artifact.execution_manifest_sha256 or artifact.execution_manifest.get("outcome_sha256") != artifact.outcome_sha256:
            raise ExperimentArtifactStorageError("Artifact record does not bind the manifest's declared hashes.")
        if not verify_execution_manifest(artifact.execution_manifest):
            raise ExperimentArtifactStorageError("Artifact record has an invalid execution manifest seal.")
        return artifact

    def _verify_chain(self) -> None:
        previous: str | None = None
        for artifact in self._artifacts.values():
            if artifact.previous_record_sha256 != previous or artifact.record_sha256 != sha256_json(_record_material(artifact)):
                raise ExperimentArtifactStorageError("Artifact integrity chain is invalid.")
            previous = artifact.record_sha256

    def _last_hash(self) -> str | None:
        return self._artifacts[next(reversed(self._artifacts))].record_sha256 if self._artifacts else None

    @staticmethod
    def _validate_page(offset: int, limit: int) -> None:
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ExperimentArtifactStorageError("offset must be a non-negative integer.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= _MAX_PAGE_SIZE:
            raise ExperimentArtifactStorageError(f"limit must be an integer in 1..{_MAX_PAGE_SIZE}.")

    def _persist(self) -> None:
        document = {"schema_version": EXPERIMENT_ARTIFACT_SCHEMA_VERSION, "artifacts": [item.to_dict() for item in self._artifacts.values()]}
        temporary = self._path.with_name(f".{self._path.name}.{uuid4().hex}.tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with temporary.open("x", encoding="utf-8") as handle:
                handle.write(json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self._path)
        except (OSError, TypeError, ValueError) as exc:
            raise ExperimentArtifactStorageError(f"Cannot persist artifact file {self._path}: {exc}") from exc
        finally:
            if temporary.exists():
                temporary.unlink()
