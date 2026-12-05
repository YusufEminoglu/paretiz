"""Run manifest and the platform output contract.

Every run directory ``06_analysis_outputs/final_runs/<run_id>/`` contains

* ``manifest.json``          -- pre-run evidence (inputs, code, env, settings), sealed
                                with the outcome hash after the run;
* ``result_contract.json``   -- the PARETİZ-consumable result (schema
                                ``paretiz.final_run_result/1.0``, see RESULT_SCHEMA);
* ``allocations/<solution_id>.parquet`` -- demand->facility flows per Pareto
                                solution (gitignored; hash in the contract);
* ``*.csv`` diagnostic tables (hv curves, stability, quality metrics).

Runs are never overwritten: a new run id (UTC timestamp + config hash) is
created for every execution.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from . import __version__, ENGINE_NAME
from .evaluator import POLICY_NAME

RESULT_SCHEMA = "paretiz.final_run_result/1.1"  # 1.0 (C = total cost) remains readable
ASSEMBLED_RESULT_SCHEMA = "paretiz.final_run_result/1.2"  # 1.1 + optional R3/R4 fields; written by chain.assemble only
MANIFEST_SCHEMA = "paretiz.run_manifest/1.0"
PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parents[1]   # code checkout: git revision + run outputs; input data use adapters.paper01.data_root()
REPOSITORY_URL_ENV = "PARETIZ_REPOSITORY_URL"


def repository_url() -> str | None:
    """Public repository of this engine for ``engine.repository_url`` (R3); None unless configured."""
    import os

    url = os.environ.get(REPOSITORY_URL_ENV, "").strip()
    return url or None


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=_default)


def sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _default(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, Path):
        return str(o)
    raise TypeError(f"not JSON serialisable: {type(o)}")


def git_revision() -> dict:
    def run(*args):
        try:
            from .proc import run as _run
            return _run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
        except Exception:
            return ""
    head = run("rev-parse", "HEAD")
    status = run("status", "--porcelain", "--", "src/paretiz_core")
    return {"head": head or "unknown", "branch": run("rev-parse", "--abbrev-ref", "HEAD") or "unknown",
            "dirty_paretiz_core": bool(status), "dirty_repo": bool(run("status", "--porcelain")),
            "paretiz_core_sha256": code_hashes()}


def code_hashes() -> dict:
    out = {}
    for p in sorted(PACKAGE_DIR.rglob("*.py")):
        out[str(p.relative_to(PACKAGE_DIR)).replace("\\", "/")] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def environment() -> dict:
    vers = {}
    for mod in ("numpy", "scipy", "pandas", "geopandas", "shapely", "pyarrow", "highspy", "pymoo"):
        try:
            m = __import__(mod)
            vers[mod] = getattr(m, "__version__", "?")
        except Exception:
            vers[mod] = None
    try:
        import highspy
        vers["highs"] = highspy.Highs().version()
    except Exception:
        pass
    import os
    from .runtime import machine_policy
    return {"python": sys.version.split()[0], "platform": platform.platform(), "processor": platform.processor(),
            "hostname": platform.node(), "compute_policy": machine_policy(),
            "cpu_count": os.cpu_count(), "packages": vers,
            "thread_caps": {k: os.environ.get(k) for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")}}


def new_run_id(kind: str, config: Mapping[str, Any]) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}_{kind}_{sha256_json(config)[:8]}"


def build_manifest(inst, *, run_id: str, run_kind: str, settings: Mapping[str, Any], seeds, normalisation,
                   alpha: float, extra: Mapping[str, Any] | None = None) -> dict:
    meta = dict(inst.meta)
    return {
        "schema": MANIFEST_SCHEMA, "run_id": run_id, "run_kind": run_kind,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "engine": {"name": ENGINE_NAME, "version": __version__, "evaluation_policy": POLICY_NAME},
        "code_revision": git_revision(), "environment": environment(),
        "inputs": {"adapter": meta.get("adapter"), "input_sha256": meta.get("input_sha256"),
                   "od_cache": meta.get("od_cache"), "od_method": meta.get("od_method"),
                   "parent_instance_hash": meta.get("parent_instance_hash")},
        "instance": inst.summary(), "instance_qa": dict(inst.qa),
        "crs": meta.get("crs", "EPSG:5253"), "profile": inst.profile, "scenario": inst.scenario,
        "access_threshold": inst.access_threshold, "cost_source": inst.cost_source,
        "candidate_filter": meta.get("candidate_filter"), "conditional_review_included": meta.get("conditional_review_included"),
        "capacity_model": meta.get("capacity_model"), "cost_model": meta.get("cost_model"),
        "reduction": meta.get("reduction"),
        "cvar_alpha": alpha, "seeds": list(map(int, seeds or [])), "settings": dict(settings),
        "normalisation": normalisation.to_dict() if normalisation is not None else None,
        "extra": dict(extra or {}),
    }


def seal(manifest: dict, outcome: Any) -> dict:
    body = dict(manifest)
    body["outcome_sha256"] = sha256_json(outcome)
    body.pop("manifest_sha256", None)
    body["manifest_sha256"] = sha256_json(body)
    return body


def write_json(path: Path, obj: Any) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, indent=1, ensure_ascii=False, default=_default)
    path.write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_allocation(path: Path, inst, evaluator, y) -> dict:
    import pandas as pd

    alloc = evaluator.allocation(np.asarray(y))
    f = alloc["flow"]
    pos = f > 1e-9
    df = pd.DataFrame({"demand_id": inst.demand_ids[inst.arc_i[pos]].astype(str),
                       "facility_id": inst.facility_ids[inst.arc_j[pos]].astype(str),
                       "flow": f[pos], "cost": inst.arc_c[pos]})
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    try:
        rel = str(path.resolve().relative_to(REPO_ROOT)).replace("\\", "/")
    except ValueError:
        rel = str(path.resolve()).replace("\\", "/")
    return {"path": rel, "sha256": h, "rows": int(len(df)),
            "unmet_total": float(alloc["unmet"].sum())}


OBJECTIVE_SPEC = [
    {"id": "U", "name": "vulnerability-weighted unmet demand", "unit": "weighted persons", "sense": "min"},
    {"id": "C", "name": "mean profile-sensitive network access cost per served person (C-bar)", "unit": "seconds", "sense": "min"},
    {"id": "R", "symbol": "R_bar", "name": "upper-tail access risk R-bar: flow-weighted CVaR_alpha of the canonical "
     "(deterministic, D5-fixed) (U, C)-optimal allocation; an upper bound R-bar >= R* (R* = min CVaR over the (U, C)-optimal "
     "face, computed only where R_exact is true: reduced validation instances, Ek L3)", "unit": "seconds", "sense": "min"},
    {"id": "Q", "name": "relative implementation cost", "unit": "relative_proxy_only", "sense": "min"},
]
