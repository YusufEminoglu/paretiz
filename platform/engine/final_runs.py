"""Read-only adapter for published ``paretiz_core`` final runs ("one engine, two faces").

The platform never computes a final result. ``src/paretiz_core``
writes ``06_analysis_outputs/final_runs/<run_id>/output_contract.json``; an
explicit publish step (``py -3.13 -m etl publish``) validates that contract,
checks every listed file hash and copies it into the platform's published
store with a manifest. This module only reads that published store.

Contract: ``platform/contracts/final_run_v1.schema.json`` (``paretiz.final_run/1``).
The checks below mirror the schema so the platform needs no ``jsonschema``
dependency; ``tests/test_final_runs.py`` keeps the two aligned.

Gating: a run is shown as a thesis result only when *all* of these hold —
``status == "completed"``, ``research_result_ready`` is true, every §7 gate in
the contract passed, and the contract bytes still match the manifest hash.
Anything else is labelled "nihai sonuç değil" in the API and the UI.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any

from . import i18n

CONTRACT_SCHEMA = "paretiz.final_run/1"
NATIVE_SCHEMA = "paretiz.final_run_result/1.0"  # written by src/paretiz_core/runner.py
# 1.1: C becomes mean network cost per served person (C̄ = Σ c_ij a_ij / Σ a_ij), DECISIONS 2026-11-12.
# 1.2: 1.1 + optional assembly fields (sensitivity, cross-evaluation, building re-evaluation, Ek K); chain.assemble only.
NATIVE_SCHEMAS = ("paretiz.final_run_result/1.0", "paretiz.final_run_result/1.1", "paretiz.final_run_result/1.2")
PUBLISHED_SCHEMA = "paretiz.published/1"
CONTRACT_FILENAMES = ("result_contract.json", "output_contract.json", "platform_output_contract.json")
# Small sibling evidence files paretiz_core writes next to result_contract.json; published with hashes.
NATIVE_SIBLINGS = (
    "manifest.json", "manifest_pre_run.json", "hv_by_generation.csv", "candidate_stability.csv",
    "quality_per_seed.csv", "baselines.csv", "mip_equivalence.csv", "exact_pareto_front.csv",
)
NATIVE_GATE_MAP = {
    "input_contract": "input",
    "network_od_provenance": "od",
    "feasibility_conservation": "feasibility",
    "evaluator_determinism": "evaluator",
    "exact_reference_provenance": "exact_reference",
    "multi_seed_evidence": "seeds",
    "pareto_dominance_clean": "pareto",
    "candidate_stability": "stability",
    "traceable_output_contract": "output",
    "honest_scientific_labeling": "interpretation",
}
NATIVE_BASELINE_MAP = {"mclp": "mclp", "p-median": "p_median", "p_median": "p_median", "p-center": "p_center", "p_center": "p_center"}
REQUIRED_GATES = (
    "input", "od", "feasibility", "evaluator", "exact_reference",
    "seeds", "pareto", "stability", "output", "interpretation",
)
# Display names live in the shared TR/EN string table (static/i18n.json, keys gate.<name>).
GATE_LABELS_TR = {name: i18n.t("tr", f"gate.{name}") for name in REQUIRED_GATES}
OBJECTIVE_KEYS = ("U", "C", "R", "Q")
OBJECTIVE_NAMES = {
    "U": "vulnerability_weighted_unserved_demand",
    "C": ("total_profile_network_cost", "mean_network_cost_per_served_person"),
    "R": "tail_access_risk",
    "Q": "implementation_cost_proxy",
}
METHOD_FAMILIES = {"nsga_ii", "epsilon_constraint_mip", "capacitated_location_allocation_mip", "mclp", "p_median", "p_center"}
SOLUTION_LABELS = {"pareto_approximation_heuristic", "proven_optimal", "exact_reference_reduced_instance", "baseline"}
RUN_STATUSES = {"completed", "partial", "failed", "not_evaluated"}
RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,127}$")
SHA256_RE = re.compile(r"^[A-Fa-f0-9]{64}$")


class ContractInvalid(ValueError):
    """The output contract violates final_run_v1; carries every problem found."""

    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


class FinalRunNotFound(LookupError):
    pass


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_number_or_null(value: Any) -> bool:
    if value is None:
        return True
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _kind_from_id(candidate_id: str) -> str:
    """paretiz_core candidate ids carry their kind as prefix (CRE…/UPG…); anything else is left unknown."""
    upper = str(candidate_id).upper()
    if upper.startswith(("CRE", "CRN")):
        return "create"
    if upper.startswith("UPG"):
        return "upgrade"
    return "unknown"


def _finite_or_none(value: Any) -> float | None:
    return float(value) if _is_number_or_null(value) and value is not None else None


IMPLEMENTATION_INSTRUMENTS = (
    "plan_degisikligi_gerekli", "kamu_tasinmazi_tahsis", "imar_programi_kamulastirma_md10", "duzenleme_ortakligi_md18",
)


def _interventions(solution: dict[str, Any]) -> list[dict[str, Any]]:
    """Selected candidates with the run's implementation instrument (data contract v2.1), when reported.

    ``selected_instruments`` is parallel to ``selected_candidate_ids``; an unknown or
    absent value stays ``None`` ("Veri yok"), it is never guessed.
    """
    ids = solution.get("selected_candidate_ids") or []
    instruments = solution.get("selected_instruments")
    aligned = isinstance(instruments, list) and len(instruments) == len(ids)
    out = []
    for index, cid in enumerate(ids):
        item: dict[str, Any] = {"candidate_id": str(cid), "kind": _kind_from_id(cid)}
        value = instruments[index] if aligned else None
        item["implementation_instrument"] = value if value in IMPLEMENTATION_INSTRUMENTS else None
        out.append(item)
    return out


def normalize_contract(raw: Any) -> Any:
    """Map paretiz_core's native ``paretiz.final_run_result/1.0`` onto the platform view (final_run_v1).

    Nothing is invented: absent values stay ``None`` ("Veri yok"); the native gates,
    blocking reasons and research_result_ready claim are carried over unchanged.
    Any other schema is returned untouched and validated as final_run_v1.
    """
    if not isinstance(raw, dict) or raw.get("schema") not in NATIVE_SCHEMAS:
        return raw
    native_schema = raw["schema"]
    manifest = raw.get("manifest") or {}
    engine = raw.get("engine") or {}
    code = manifest.get("code_revision") or {}
    instance = manifest.get("instance") or {}
    inputs = (manifest.get("inputs") or {}).get("input_sha256") or {}
    labels = raw.get("labels") or {}
    seeds_info = (raw.get("nsga2") or {}).get("seeds") or []
    statuses = {str(seed.get("status")) for seed in seeds_info}
    merged = raw.get("merged_front") or {}
    if seeds_info and statuses == {"completed"} and merged.get("n_completed_seeds") == len(seeds_info):
        status = "completed"
    elif seeds_info and "completed" in statuses:
        status = "partial"
    else:
        status = "not_evaluated" if not seeds_info else "failed"

    native_gates = (raw.get("gates") or {}).get("gates") or []
    gates = []
    for gate in native_gates:
        name = NATIVE_GATE_MAP.get(str(gate.get("gate_id")))
        if name is None:
            continue
        reasons = gate.get("failure_reasons") or []
        gates.append({"gate": name, "passed": bool(gate.get("passed")), "detail": "; ".join(map(str, reasons)) or str(gate.get("title", ""))})

    head = str(code.get("head") or "")
    revision = (head[:12] + ("+dirty" if code.get("dirty_paretiz_core") else "")) if head else ""
    input_set = inputs.get("input_set")
    cost_unit = labels.get("cost_unit")
    names = {
        "U": "vulnerability_weighted_unserved_demand", "C": "total_profile_network_cost",
        "R": "tail_access_risk", "Q": "implementation_cost_proxy",
    }
    objectives = []
    for objective in raw.get("objectives") or []:
        key = objective.get("id")
        name = names.get(key, str(objective.get("name")))
        if key == "C" and (native_schema.endswith("/1.1") or "mean" in str(objective.get("name", "")).lower() or "per served" in str(objective.get("name", "")).lower()):
            name = "mean_network_cost_per_served_person"
        objectives.append({
            "key": key, "name": name,
            "direction": "minimize" if objective.get("sense") == "min" else str(objective.get("sense")),
            "unit": str(objective.get("unit", "")), "definition": str(objective.get("name", "")),
            "alpha": raw.get("cvar_alpha") if key == "R" else None,
        })
    labels_in_front = {str(s.get("label")) for s in raw.get("pareto_solutions") or []}
    solution_label = "exact_reference_reduced_instance" if labels_in_front == {"exact_pareto_optimal"} else "pareto_approximation_heuristic"
    solutions = []
    for solution in raw.get("pareto_solutions") or []:
        allocation = solution.get("allocation_file") or {}
        solutions.append({
            "solution_id": str(solution.get("solution_id")),
            "seed": solution.get("source_seed"),
            "feasible": bool((solution.get("audit") or {}).get("passed")),
            "objective_values": {k: _finite_or_none(v) for k, v in (solution.get("objectives") or {}).items()},
            "selected_interventions": _interventions(solution),
            "assignment_summary": {"assignment_file": allocation.get("path"), "sha256": allocation.get("sha256"),
                                   "rows": allocation.get("rows"), "unserved_demand": allocation.get("unmet_total")},
            "constraint_audit": (solution.get("audit") or {}).get("checks") or {},
            "label": solution.get("label"),
        })
    quality_merged = ((raw.get("quality_vs_exact") or {}).get("merged")) or {}
    feas = [seed.get("feasibility_rate") for seed in seeds_info if _is_number_or_null(seed.get("feasibility_rate")) and seed.get("feasibility_rate") is not None]
    baselines = []
    for row in raw.get("baselines") or []:
        family = NATIVE_BASELINE_MAP.get(str(row.get("model", "")).lower())
        if family:
            baselines.append({"family": family, "p": row.get("p"), "status": row.get("status"),
                              "objective_values": row.get("policy_objectives") or {}, "within_budget": row.get("within_budget"),
                              "selected_interventions": row.get("selected") or []})
    stability = raw.get("stability") or {}
    return {
        "schema": CONTRACT_SCHEMA,
        "native_schema": native_schema,
        "run_id": raw.get("run_id"),
        "title": raw.get("run_kind"),
        "status": status,
        "research_result_ready": bool(raw.get("research_result_ready")),
        "blocking_reasons": list((raw.get("gates") or {}).get("blocking_reasons") or []),
        "gates": gates,
        "provenance": {
            "engine": engine.get("name"),
            "engine_version": engine.get("version"),
            "evaluation_policy": engine.get("evaluation_policy"),
            "code_revision": revision,
            "input_contract_sha256": input_set,
            "instance_hash": instance.get("instance_hash"),
            "started_at": raw.get("created_utc"),
            "completed_at": None,
            "crs": manifest.get("crs"),
            "profile": manifest.get("profile"),
            "scenario": manifest.get("scenario"),
            "candidate_filter": manifest.get("candidate_filter") or [],
            "cost_model": "relative_proxy_only" if cost_unit == "relative_proxy_only" else cost_unit,
            "budget": instance.get("budget"),
            "access_threshold": manifest.get("access_threshold"),
            "inputs": [{"name": name, "sha256": digest} for name, digest in inputs.items() if name != "input_set"],
            "manifest_sha256": manifest.get("manifest_sha256"),
        },
        "method": {"family": "nsga_ii", "solution_label": solution_label, "parameters": (raw.get("nsga2") or {}).get("settings") or {}},
        "seeds": [seed.get("seed") for seed in seeds_info],
        "objectives": objectives,
        "pareto_front": {"dominance_cleaned": bool(merged.get("dominance_clean")), "solutions": solutions},
        "quality": {
            "feasible_solution_rate": _finite_or_none(quality_merged.get("feasibility_rate")) if quality_merged else (_finite_or_none(sum(feas) / len(feas)) if feas else None),
            "hypervolume": _finite_or_none(quality_merged.get("hv")),
            "hv_ratio_vs_exact": _finite_or_none(quality_merged.get("hv_ratio")),
            "igd_plus": _finite_or_none(quality_merged.get("igd_plus")),
            "epsilon_indicator": _finite_or_none(quality_merged.get("additive_epsilon")),
            "hv_reference_point": (manifest.get("normalisation") or {}).get("ref_point"),
            "normalization": manifest.get("normalisation"),
        },
        "baselines": baselines,
        "exact_reference": raw.get("exact_reference"),
        "selection_frequency": [
            {"candidate_id": cid, "kind": _kind_from_id(cid), "frequency": freq}
            for cid, freq in sorted((stability.get("selection_frequency") or {}).items(), key=lambda item: -float(item[1] or 0))
            if _is_number_or_null(freq) and freq is not None
        ],
        "sensitivity": stability.get("sensitivity") if isinstance(stability.get("sensitivity"), list) else [],
        "labels": labels,
        "files": [],
    }


def validate_contract(contract: Any) -> list[str]:
    """Return every contract problem (empty list = valid). Mirrors final_run_v1.schema.json."""
    problems: list[str] = []
    if not isinstance(contract, dict):
        return ["contract must be a JSON object"]
    for key in ("schema", "run_id", "status", "research_result_ready", "gates", "provenance", "method", "objectives", "pareto_front", "quality"):
        if key not in contract:
            problems.append(f"missing required field '{key}'")
    if problems:
        return problems
    if contract["schema"] != CONTRACT_SCHEMA:
        problems.append(f"schema must be '{CONTRACT_SCHEMA}'")
    if not isinstance(contract["run_id"], str) or not RUN_ID_RE.match(contract["run_id"]):
        problems.append("run_id must match ^[A-Za-z0-9][A-Za-z0-9_.-]{2,127}$")
    if contract["status"] not in RUN_STATUSES:
        problems.append(f"status must be one of {sorted(RUN_STATUSES)}")
    if not isinstance(contract["research_result_ready"], bool):
        problems.append("research_result_ready must be boolean")

    gates = contract["gates"]
    if not isinstance(gates, list) or not gates:
        problems.append("gates must be a non-empty array")
    else:
        for index, gate in enumerate(gates):
            if not isinstance(gate, dict) or gate.get("gate") not in REQUIRED_GATES or not isinstance(gate.get("passed"), bool):
                problems.append(f"gates[{index}] needs gate in §7 list and boolean passed")

    prov = contract["provenance"]
    if not isinstance(prov, dict):
        problems.append("provenance must be an object")
    else:
        for key in ("engine", "engine_version", "code_revision", "input_contract_sha256", "started_at", "crs", "cost_model"):
            if key not in prov:
                problems.append(f"provenance.{key} is required")
        if prov.get("engine") not in (None, "paretiz_core"):
            problems.append("provenance.engine must be 'paretiz_core'")
        if "input_contract_sha256" in prov and not (isinstance(prov["input_contract_sha256"], str) and SHA256_RE.match(prov["input_contract_sha256"])):
            problems.append("provenance.input_contract_sha256 must be a SHA-256 hex digest")
        if prov.get("crs") not in (None, "EPSG:5253"):
            problems.append("provenance.crs must be EPSG:5253")
        if prov.get("cost_model") not in (None, "relative_proxy_only"):
            problems.append("provenance.cost_model must be 'relative_proxy_only'")

    method = contract["method"]
    if not isinstance(method, dict) or method.get("family") not in METHOD_FAMILIES or method.get("solution_label") not in SOLUTION_LABELS:
        problems.append("method needs a known family and solution_label")
    elif method["family"] == "nsga_ii" and method["solution_label"] == "proven_optimal":
        problems.append("an NSGA-II run cannot be labelled proven_optimal")

    objectives = contract["objectives"]
    if not isinstance(objectives, list) or not objectives:
        problems.append("objectives must be a non-empty array")
    else:
        for index, objective in enumerate(objectives):
            if not isinstance(objective, dict) or objective.get("key") not in OBJECTIVE_KEYS:
                problems.append(f"objectives[{index}].key must be one of U,C,R,Q")
                continue
            allowed = OBJECTIVE_NAMES[objective["key"]]
            allowed = allowed if isinstance(allowed, tuple) else (allowed,)
            if objective.get("name") not in allowed:
                problems.append(f"objectives[{index}].name must be one of {allowed}")
            if objective.get("direction") != "minimize":
                problems.append(f"objectives[{index}].direction must be minimize")
            if not isinstance(objective.get("unit"), str):
                problems.append(f"objectives[{index}].unit is required")

    front = contract["pareto_front"]
    if not isinstance(front, dict) or not isinstance(front.get("solutions"), list):
        problems.append("pareto_front.solutions must be an array")
    else:
        seen: set[str] = set()
        for index, solution in enumerate(front["solutions"]):
            where = f"pareto_front.solutions[{index}]"
            if not isinstance(solution, dict):
                problems.append(f"{where} must be an object")
                continue
            sid = solution.get("solution_id")
            if not isinstance(sid, str) or not sid:
                problems.append(f"{where}.solution_id is required")
            elif sid in seen:
                problems.append(f"{where}.solution_id '{sid}' is duplicated")
            else:
                seen.add(sid)
            if not isinstance(solution.get("feasible"), bool):
                problems.append(f"{where}.feasible must be boolean")
            values = solution.get("objective_values")
            if not isinstance(values, dict) or not all(_is_number_or_null(v) for v in values.values()):
                problems.append(f"{where}.objective_values must map keys to finite numbers or null")
            interventions = solution.get("selected_interventions")
            if not isinstance(interventions, list):
                problems.append(f"{where}.selected_interventions must be an array")
            else:
                for item in interventions:
                    if not isinstance(item, dict) or not isinstance(item.get("candidate_id"), str) or item.get("kind") not in ("create", "upgrade"):
                        problems.append(f"{where}.selected_interventions: kind must be create|upgrade (connect is outside the decision space)")
                        break

    quality = contract["quality"]
    if not isinstance(quality, dict):
        problems.append("quality must be an object")
    else:
        for key in ("feasible_solution_rate", "hypervolume", "igd_plus", "epsilon_indicator"):
            if key in quality and not _is_number_or_null(quality[key]):
                problems.append(f"quality.{key} must be a finite number or null")
        rate = quality.get("feasible_solution_rate")
        if isinstance(rate, (int, float)) and not 0 <= rate <= 1:
            problems.append("quality.feasible_solution_rate must be within [0, 1]")

    for index, item in enumerate(contract.get("files", []) or []):
        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not SHA256_RE.match(str(item.get("sha256", ""))):
            problems.append(f"files[{index}] needs path and sha256")
        elif Path(item["path"]).is_absolute() or ".." in Path(item["path"]).parts:
            problems.append(f"files[{index}].path must be relative inside the run directory")
    return problems


def readiness(contract: dict[str, Any], *, contract_verified: bool) -> dict[str, Any]:
    """Effective thesis-result gating for a valid contract."""
    gates = {gate["gate"]: bool(gate["passed"]) for gate in contract["gates"]}
    missing = [name for name in REQUIRED_GATES if name not in gates]
    failed = [name for name, passed in gates.items() if not passed]
    claimed = bool(contract["research_result_ready"])
    effective = (
        claimed and contract["status"] == "completed" and not missing and not failed and contract_verified
    )
    # reason_items carry string-table keys so the UI can show them in TR or EN;
    # reasons keeps the Turkish text for existing clients.
    items: list[dict[str, Any]] = []
    if contract["status"] != "completed":
        items.append({"key": "reason.status", "params": {"status": contract["status"]}})
    if missing:
        items.append({"key": "reason.missing_gates", "params": {"gates": ", ".join(missing)}})
    if failed:
        items.append({"key": "reason.failed_gates", "params": {"gates": ", ".join(failed)}})
    if not contract_verified:
        items.append({"key": "reason.not_verified", "params": {}})
    if not claimed:
        items.append({"key": "reason.not_claimed", "params": {}})
    reasons: list[str] = [i18n.t("tr", item["key"], **item["params"]) for item in items]
    for reason in contract.get("blocking_reasons") or []:
        if str(reason) not in reasons:
            reasons.append(str(reason))
            items.append({"key": None, "text": str(reason)})
    return {
        "research_result_ready": effective,
        "claimed_research_result_ready": claimed,
        "inconsistent_claim": claimed and not effective,
        "label": i18n.t("tr", "ready.final" if effective else "ready.not_final"),
        "label_key": "ready.final" if effective else "ready.not_final",
        "reasons": reasons,
        "reason_items": items,
        "gates": [
            {"gate": name, "label": GATE_LABELS_TR[name], "passed": gates.get(name), "detail": next((g.get("detail") for g in contract["gates"] if g["gate"] == name), None)}
            for name in REQUIRED_GATES
        ],
    }


def find_contract(run_dir: Path) -> Path:
    for name in CONTRACT_FILENAMES:
        candidate = run_dir / name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"{run_dir}: output contract not found ({', '.join(CONTRACT_FILENAMES)})")


@dataclass(frozen=True)
class PublishedRun:
    run_id: str
    contract: dict[str, Any]
    entry: dict[str, Any]
    contract_verified: bool


class FinalRunStore:
    """Read-only view of ``<published>/manifest.json`` and its final runs."""

    def __init__(self, published_dir: Path, staging_dir: Path | None = None):
        self.published_dir = Path(published_dir)
        # paretiz_core moves replaced runs to <staging>/_superseded; published copies stay immutable but are flagged.
        self.staging_dir = Path(staging_dir) if staging_dir else None
        self._lock = Lock()
        self._cache: dict[str, tuple[float, PublishedRun]] = {}

    @property
    def manifest_path(self) -> Path:
        return self.published_dir / "manifest.json"

    def manifest(self) -> dict[str, Any]:
        if not self.manifest_path.is_file():
            return {"schema": PUBLISHED_SCHEMA, "generated_at": None, "runs": {}}
        manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if manifest.get("schema") != PUBLISHED_SCHEMA:
            raise ContractInvalid([f"unexpected published manifest schema {manifest.get('schema')!r}"])
        return manifest

    def status(self) -> dict[str, Any]:
        try:
            manifest = self.manifest()
        except (OSError, ValueError) as exc:
            return {"state": "error", "detail": str(exc), "run_count": 0}
        return {
            "state": "published" if manifest["runs"] else "empty",
            "generated_at": manifest.get("generated_at"),
            "run_count": len(manifest["runs"]),
            "published_dir": self.published_dir.name,
        }

    def _load(self, run_id: str, entry: dict[str, Any]) -> PublishedRun:
        path = self.published_dir / entry["contract_path"]
        mtime = path.stat().st_mtime
        with self._lock:
            cached = self._cache.get(run_id)
            if cached and cached[0] == mtime:
                return cached[1]
        verified = sha256_of(path) == entry["contract_sha256"]
        contract = normalize_contract(json.loads(path.read_text(encoding="utf-8")))
        problems = validate_contract(contract)
        if problems:
            raise ContractInvalid(problems)
        run = PublishedRun(run_id, contract, entry, verified)
        with self._lock:
            self._cache[run_id] = (mtime, run)
        return run

    def get(self, run_id: str) -> PublishedRun:
        entry = self.manifest()["runs"].get(run_id)
        if entry is None:
            raise FinalRunNotFound(run_id)
        return self._load(run_id, entry)

    def summaries(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for run_id, entry in sorted(self.manifest()["runs"].items(), key=lambda item: item[1].get("published_at", ""), reverse=True):
            try:
                run = self._load(run_id, entry)
            except (OSError, ValueError) as exc:
                rows.append({"run_id": run_id, "load_error": str(exc), "readiness": {"research_result_ready": False, "label": i18n.t("tr", "ready.not_final"), "label_key": "ready.not_final", "reasons": [i18n.t("tr", "reason.unreadable")], "reason_items": [{"key": "reason.unreadable", "params": {}}]}})
                continue
            row = summary(run)
            row["superseded"] = bool(self.staging_dir and (self.staging_dir / "_superseded" / run_id).is_dir())
            rows.append(row)
        return rows


def summary(run: PublishedRun) -> dict[str, Any]:
    contract = run.contract
    solutions = contract["pareto_front"]["solutions"]
    return {
        "run_id": run.run_id,
        "title": contract.get("title"),
        "native_schema": contract.get("native_schema"),
        "status": contract["status"],
        "method": contract["method"],
        "seeds": contract.get("seeds", []),
        "solution_count": len(solutions),
        "feasible_solution_count": sum(1 for s in solutions if s.get("feasible")),
        "objectives": [o["key"] for o in contract["objectives"]],
        "published_at": run.entry.get("published_at"),
        "contract_sha256": run.entry.get("contract_sha256"),
        "readiness": readiness(contract, contract_verified=run.contract_verified),
    }


def detail(run: PublishedRun) -> dict[str, Any]:
    """Full contract plus gating and a provenance block for the UI."""
    contract = run.contract
    gating = readiness(contract, contract_verified=run.contract_verified)
    prov = contract["provenance"]
    return {
        "run_id": run.run_id,
        "readiness": gating,
        "contract": contract,
        "published": {key: run.entry.get(key) for key in ("published_at", "contract_sha256", "source_dir", "files")},
        "provenance": {
            "method": f"paretiz_core · {contract['method']['family']} · {contract['method']['solution_label']}",
            "engine": f"paretiz_core {prov.get('engine_version')}",
            "inputs": [item.get("name", "") for item in prov.get("inputs", [])] or [f"input_contract_sha256={prov.get('input_contract_sha256')}"],
            "assumptions": [i18n.t("tr", "prov.assumption.cost_proxy")],
            "assumption_keys": ["prov.assumption.cost_proxy"],
            "pending_data": [] if gating["research_result_ready"] else gating["reasons"],
            "pending_items": [] if gating["research_result_ready"] else gating["reason_items"],
            "status": "final_run",
            "status_label": gating["label"],
            "thesis_result": gating["research_result_ready"],
            "run_id": run.run_id,
            "code_revision": prov.get("code_revision"),
            "computed_at": prov.get("completed_at") or prov.get("started_at"),
        },
    }
