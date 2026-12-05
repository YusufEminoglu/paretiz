"""Tamper-evident local registration for reproducibility records only."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import UUID, uuid4


class RunRegistryStorageError(RuntimeError):
    """A local run registry file cannot be safely read or written."""


RUN_REGISTRY_SCHEMA_VERSION = 2
LEGACY_RUN_REGISTRY_SCHEMA_VERSION = 1
REGISTERED_NOT_EXECUTED = "registered_not_executed"
EXECUTION_NOTE = "No runner is connected. This record is a reproducibility registration, not an optimisation result."
_LEGACY_RECORD_FIELDS = {"id", "created_at", "scenario", "status", "execution_note"}
_RECORD_FIELDS = _LEGACY_RECORD_FIELDS | {"scenario_sha256", "previous_record_sha256", "record_sha256"}


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RunRecord:
    id: str
    created_at: str
    scenario: dict[str, Any]
    status: str
    execution_note: str
    scenario_sha256: str
    previous_record_sha256: str | None
    record_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _record_digest_material(
    *,
    record_id: str,
    created_at: str,
    scenario_sha256: str,
    status: str,
    execution_note: str,
    previous_record_sha256: str | None,
) -> dict[str, Any]:
    return {
        "id": record_id,
        "created_at": created_at,
        "scenario_sha256": scenario_sha256,
        "status": status,
        "execution_note": execution_note,
        "previous_record_sha256": previous_record_sha256,
    }


def _new_record(scenario: dict[str, Any], previous_record_sha256: str | None, *, record_id: str | None = None, created_at: str | None = None) -> RunRecord:
    identifier = record_id or str(uuid4())
    timestamp = created_at or datetime.now(timezone.utc).isoformat()
    scenario_sha256 = _sha256(scenario)
    material = _record_digest_material(
        record_id=identifier,
        created_at=timestamp,
        scenario_sha256=scenario_sha256,
        status=REGISTERED_NOT_EXECUTED,
        execution_note=EXECUTION_NOTE,
        previous_record_sha256=previous_record_sha256,
    )
    return RunRecord(
        id=identifier,
        created_at=timestamp,
        scenario=scenario,
        status=REGISTERED_NOT_EXECUTED,
        execution_note=EXECUTION_NOTE,
        scenario_sha256=scenario_sha256,
        previous_record_sha256=previous_record_sha256,
        record_sha256=_sha256(material),
    )


def _copy_record(record: RunRecord) -> RunRecord:
    """Prevent callers from mutating the scenario held by the registry."""
    return RunRecord(**{**record.to_dict(), "scenario": json.loads(_canonical_json(record.scenario))})


class InMemoryRunRegistry:
    """Stores registrations only. It must not imply that optimisation was run."""

    def __init__(self) -> None:
        self._runs: dict[str, RunRecord] = {}
        self._lock = Lock()

    def register(self, scenario: dict[str, Any]) -> RunRecord:
        if not isinstance(scenario, dict):
            raise RunRegistryStorageError("Scenario must be a JSON object.")
        with self._lock:
            previous = self._last_record_hash()
            record = _new_record(scenario, previous)
            self._runs[record.id] = record
        return record

    def _last_record_hash(self) -> str | None:
        return self._runs[next(reversed(self._runs))].record_sha256 if self._runs else None

    def list(self) -> list[RunRecord]:
        with self._lock:
            return [_copy_record(record) for record in reversed(list(self._runs.values()))]

    def get(self, run_id: str) -> RunRecord | None:
        with self._lock:
            record = self._runs.get(run_id)
            return _copy_record(record) if record is not None else None

    def integrity_summary(self) -> dict[str, Any]:
        """Recompute the local append-only chain before exposing its evidence."""
        with self._lock:
            previous: str | None = None
            for record in self._runs.values():
                if record.previous_record_sha256 != previous or record.scenario_sha256 != _sha256(record.scenario):
                    raise RunRegistryStorageError("Registry record integrity chain does not match its scenario.")
                material = _record_digest_material(
                    record_id=record.id,
                    created_at=record.created_at,
                    scenario_sha256=record.scenario_sha256,
                    status=record.status,
                    execution_note=record.execution_note,
                    previous_record_sha256=previous,
                )
                if record.record_sha256 != _sha256(material):
                    raise RunRegistryStorageError("Registry record integrity hash is invalid.")
                previous = record.record_sha256
            return {
                "schema_version": RUN_REGISTRY_SCHEMA_VERSION,
                "record_count": len(self._runs),
                "head_record_sha256": previous,
                "verified": True,
            }


class JsonRunRegistry(InMemoryRunRegistry):
    """Local append-only registration chain with atomic persistence.

    Schema v2 validates every scenario digest and links each record to its
    predecessor. Schema v1 files are read safely and upgraded in memory; the
    upgraded chain is atomically persisted on the next successful registration.
    """

    def __init__(self, storage_path: Path, *, storage_root: Path | None = None) -> None:
        self._path = self._safe_path(storage_path, storage_root)
        self._lock = Lock()
        self._runs = self._load()

    @staticmethod
    def _safe_path(storage_path: Path, storage_root: Path | None) -> Path:
        if not isinstance(storage_path, Path):
            raise TypeError("storage_path must be a pathlib.Path.")
        path = storage_path.expanduser().resolve()
        root = (storage_root if storage_root is not None else path.parent).expanduser().resolve()
        if path == root or root not in path.parents:
            raise RunRegistryStorageError("Registry storage path escapes its configured storage root.")
        if path.suffix.lower() != ".json":
            raise RunRegistryStorageError("Registry storage path must use a .json extension.")
        return path

    def _load(self) -> dict[str, RunRecord]:
        if not self._path.exists():
            return {}
        try:
            with self._path.open("r", encoding="utf-8") as handle:
                document = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise RunRegistryStorageError(f"Cannot read registry file {self._path}: {exc}") from exc
        if not isinstance(document, dict) or not isinstance(document.get("runs"), list):
            raise RunRegistryStorageError("Registry file has an invalid runs collection.")
        schema_version = document.get("schema_version")
        if schema_version == LEGACY_RUN_REGISTRY_SCHEMA_VERSION:
            return self._upgrade_legacy_runs(document["runs"])
        if schema_version != RUN_REGISTRY_SCHEMA_VERSION:
            raise RunRegistryStorageError("Registry file has an unsupported or missing schema_version.")
        return self._load_verified_runs(document["runs"])

    @staticmethod
    def _validate_base_record(raw: Any, expected_fields: set[str]) -> None:
        if not isinstance(raw, dict) or set(raw) != expected_fields:
            raise RunRegistryStorageError("Registry file contains an invalid run record.")
        try:
            UUID(raw["id"])
            datetime.fromisoformat(raw["created_at"])
        except (TypeError, ValueError, AttributeError) as exc:
            raise RunRegistryStorageError("Registry file contains invalid run metadata.") from exc
        if not isinstance(raw["scenario"], dict) or raw["status"] != REGISTERED_NOT_EXECUTED or not isinstance(raw["execution_note"], str):
            raise RunRegistryStorageError("Registry file contains an unsupported run state.")

    def _upgrade_legacy_runs(self, raw_runs: list[Any]) -> dict[str, RunRecord]:
        runs: dict[str, RunRecord] = {}
        previous: str | None = None
        for raw in raw_runs:
            self._validate_base_record(raw, _LEGACY_RECORD_FIELDS)
            record = _new_record(raw["scenario"], previous, record_id=raw["id"], created_at=raw["created_at"])
            if record.id in runs:
                raise RunRegistryStorageError("Registry file contains duplicate run identifiers.")
            runs[record.id] = record
            previous = record.record_sha256
        return runs

    def _load_verified_runs(self, raw_runs: list[Any]) -> dict[str, RunRecord]:
        runs: dict[str, RunRecord] = {}
        previous: str | None = None
        for raw in raw_runs:
            self._validate_base_record(raw, _RECORD_FIELDS)
            if not all(isinstance(raw[field], str) and len(raw[field]) == 64 for field in ("scenario_sha256", "record_sha256")):
                raise RunRegistryStorageError("Registry file contains invalid record hashes.")
            if raw["previous_record_sha256"] is not None and (not isinstance(raw["previous_record_sha256"], str) or len(raw["previous_record_sha256"]) != 64):
                raise RunRegistryStorageError("Registry file contains an invalid predecessor hash.")
            if raw["previous_record_sha256"] != previous or raw["scenario_sha256"] != _sha256(raw["scenario"]):
                raise RunRegistryStorageError("Registry record integrity chain does not match its scenario.")
            material = _record_digest_material(
                record_id=raw["id"], created_at=raw["created_at"], scenario_sha256=raw["scenario_sha256"],
                status=raw["status"], execution_note=raw["execution_note"], previous_record_sha256=previous,
            )
            if raw["record_sha256"] != _sha256(material):
                raise RunRegistryStorageError("Registry record integrity hash is invalid.")
            record = RunRecord(**raw)
            if record.id in runs:
                raise RunRegistryStorageError("Registry file contains duplicate run identifiers.")
            runs[record.id] = record
            previous = record.record_sha256
        return runs

    def _persist(self) -> None:
        document = {"schema_version": RUN_REGISTRY_SCHEMA_VERSION, "runs": [record.to_dict() for record in self._runs.values()]}
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = self._path.with_name(f".{self._path.name}.{uuid4().hex}.tmp")
            try:
                with temp_path.open("x", encoding="utf-8") as handle:
                    handle.write(_canonical_json(document))
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temp_path, self._path)
            finally:
                if temp_path.exists():
                    temp_path.unlink()
        except (OSError, TypeError, ValueError) as exc:
            raise RunRegistryStorageError(f"Cannot persist registry file {self._path}: {exc}") from exc

    def register(self, scenario: dict[str, Any]) -> RunRecord:
        try:
            stored_scenario = json.loads(_canonical_json(scenario))
        except (TypeError, ValueError) as exc:
            raise RunRegistryStorageError("Scenario must be JSON serializable for persistent registration.") from exc
        if not isinstance(stored_scenario, dict):
            raise RunRegistryStorageError("Scenario must be a JSON object.")
        with self._lock:
            record = _new_record(stored_scenario, self._last_record_hash())
            self._runs[record.id] = record
            try:
                self._persist()
            except RunRegistryStorageError:
                del self._runs[record.id]
                raise
        return record
