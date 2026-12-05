"""Evidence Explorer ("Kanıt Gezgini") — how every published run was produced and checked.

Read-only. Everything shown comes from the published run contracts and the publish
manifest (``.local/published``): the ten §7 gates with their own titles and failure
messages (quoted verbatim, never reinterpreted), the platform's effective readiness
(:func:`engine.final_runs.readiness`), code revision, environment, NSGA-II settings
and seeds, runtime and evaluator statistics, determinism / MIP-equivalence /
D3 / Ek K / building-level re-evaluation blocks, quality against the exact
reference, the lineage input files → runs → assembled runs → platform tools, and
an integrity re-hash of the published files (same rule as ``etl.publish.verify``).

A gate that is absent from a contract is "not applicable / not reported" (``na``);
it is never counted as passed. Local absolute paths in contracts are shown relative
to the thesis repository (or by file name only).
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
import threading
from pathlib import Path
from typing import Any

from engine.final_runs import sha256_of

GATES: tuple[tuple[str, str, str, str], ...] = (
    # native gate_id, platform key, TR label, EN label
    ("input_contract", "input", "Girdi sözleşmesi ve manifest", "Input contract and manifest"),
    ("network_od_provenance", "od", "Profil-duyarlı ağ OD kanıtı", "Profile-sensitive network OD evidence"),
    ("feasibility_conservation", "feasibility", "Fizibilite, kapasite ve talep korunumu", "Feasibility, capacity and demand conservation"),
    ("evaluator_determinism", "evaluator", "Değerlendirici belirlenimciliği ve MIP eşdeğerliği", "Evaluator determinism and MIP equivalence"),
    ("exact_reference_provenance", "exact_reference", "Küçük örnek kesin referans", "Small-instance exact reference"),
    ("multi_seed_evidence", "seeds", "En az 10 bağımsız tohum", "At least 10 independent seeds"),
    ("pareto_dominance_clean", "pareto", "Birleşik Pareto kümesi dominans temizliği", "Dominance-clean merged Pareto set"),
    ("candidate_stability", "stability", "Aday seçim sıklığı, benzerlik ve duyarlılık", "Candidate selection frequency, similarity and sensitivity"),
    ("traceable_output_contract", "output", "İzlenebilir çıktı sözleşmesi", "Traceable output contract"),
    ("honest_scientific_labeling", "interpretation", "Dürüst bilimsel etiketleme", "Honest scientific labelling"),
)
KINDS = ("assembled", "base", "sensitivity", "validation", "pilot", "other")
ANCHORS = ("06_analysis_outputs", "03_data_repository", "07_sdss_diri_bridge", "04_methods", "05_models", "src")
_ABS_RE = re.compile(r"^(?:[A-Za-z]:[\\/]|/|\\\\)")

# Which platform tools read which run kind: tokens searched in the tool sources (engine/ext_*.py, api/extensions/*.py).
CONSUMER_TOKENS = {
    "assembled": ("assembled",),
    "sensitivity": ("sensitivity",),
    "base": ("base_run_id",),
    "validation": ("validation_ekK", "quality_vs_exact", "exact_reference"),
}
SKIP_TOOLS = {"evidence", "zz_warmup", "__init__"}


class EvidenceNotFound(LookupError):
    """Unknown run id (HTTP 404)."""


class EvidenceInvalid(ValueError):
    """Bad request (HTTP 422)."""


# ------------------------------------------------------------------ helpers
def _f(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def rel_path(value: Any) -> Any:
    """Absolute local path → path relative to the thesis repository anchor, else the file name."""
    if not isinstance(value, str) or not _ABS_RE.match(value):
        return value
    parts = [p for p in re.split(r"[\\/]+", value) if p]
    for anchor in ANCHORS:
        if anchor in parts:
            return "/".join(parts[parts.index(anchor):])
    return parts[-1] if parts else value


def scrub(obj: Any, depth: int = 0) -> Any:
    """Recursively relativise absolute paths (strings) in a JSON-like block."""
    if depth > 12:
        return None
    if isinstance(obj, dict):
        return {str(k): scrub(v, depth + 1) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub(v, depth + 1) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return rel_path(obj)


def kind_of(run_kind: str, run_id: str) -> str:
    text = f"{run_kind} {run_id}".lower()
    if "validation" in text:
        return "validation"
    if "assembled" in text:
        return "assembled"
    if "pilot" in text:
        return "pilot"
    if "_sens_" in text or "sensitivity" in text:
        return "sensitivity"
    if "_base_" in text or text.startswith("full_fur_base"):
        return "base"
    return "other"


def mode_of(run_kind: str, run_id: str) -> str | None:
    text = f"{run_kind} {run_id}".lower()
    if "afet" in text:
        return "afet"
    if "gundelik" in text or "daily" in text:
        return "gundelik"
    return None


def validation_group(run_kind: str, run_id: str) -> str:
    m = re.search(r"validation_(v\d+)", f"{run_kind} {run_id}".lower())
    return m.group(1) if m else "v?"


def gate_rows(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Ten §7 gates in fixed order; absent gate → status 'na'. Messages are the contract's own text."""
    native = {str(g.get("gate_id")): g for g in ((raw.get("gates") or {}).get("gates") or []) if isinstance(g, dict)}
    rows = []
    for gid, key, tr, en in GATES:
        g = native.get(gid)
        if g is None:
            rows.append({"gate_id": gid, "key": key, "label_tr": tr, "label_en": en, "status": "na", "title": None,
                         "messages": [], "extra": {}})
            continue
        passed = g.get("passed")
        status = "pass" if passed is True else "fail" if passed is False else "na"
        extra = {k: v for k, v in g.items() if k not in ("gate_id", "title", "passed", "failure_reasons")}
        rows.append({"gate_id": gid, "key": key, "label_tr": tr, "label_en": en, "status": status, "title": g.get("title"),
                     "messages": [str(m) for m in (g.get("failure_reasons") or [])], "extra": scrub(extra)})
    return rows


def _short(h: Any, n: int = 12) -> str | None:
    return str(h)[:n] if h else None


def summarise(raw: dict[str, Any], run_id: str, entry: dict[str, Any]) -> dict[str, Any]:
    """Compact, path-scrubbed evidence summary of one native contract (the large arrays are dropped)."""
    run_kind = str(raw.get("run_kind") or "")
    manifest = raw.get("manifest") or {}
    code = manifest.get("code_revision") or raw.get("code_revision") or {}
    env = manifest.get("environment") or {}
    nsga2 = raw.get("nsga2") or {}
    seeds = []
    curves = []
    for s in nsga2.get("seeds") or []:
        if not isinstance(s, dict):
            continue
        seeds.append({k: (_f(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v)
                      for k, v in s.items() if k not in ("hv_curve",) and not isinstance(v, (list, dict))})
        hv = s.get("hv_curve")
        if isinstance(hv, list) and hv:
            curves.append({"seed": s.get("seed"), "hv": [_f(v) for v in hv]})
    inputs = ((manifest.get("inputs") or {}).get("input_sha256")) or {}
    stability = raw.get("stability") or {}
    sens = stability.get("sensitivity")
    sens_ids: list[dict[str, Any]] = []
    if isinstance(sens, dict):
        for factor, items in sens.items():
            for item in items or []:
                if isinstance(item, dict) and item.get("run_id"):
                    sens_ids.append({"factor": str(factor), "scenario": item.get("scenario"), "run_id": str(item["run_id"])})
    vek = raw.get("validation_ekK") or {}
    val_ids = [str(r.get("run_id")) for r in (vek.get("runs") or []) if isinstance(r, dict) and r.get("run_id")]
    qve = raw.get("quality_vs_exact") or {}
    qrows = []
    for r in qve.get("validation_runs") or []:
        if isinstance(r, dict):
            merged = r.get("merged") or {}
            qrows.append({"run_id": r.get("run_id"), "K": r.get("K"), "objectives": r.get("objectives"),
                          "hv_ratio": _f(merged.get("hv_ratio")), "igd_plus": _f(merged.get("igd_plus")),
                          "additive_epsilon": _f(merged.get("additive_epsilon"))})
            if r.get("run_id") and str(r["run_id"]) not in val_ids:
                val_ids.append(str(r["run_id"]))
    qmerged = qve.get("merged") if isinstance(qve.get("merged"), dict) else None
    blr = raw.get("building_level_reevaluation")
    if isinstance(blr, dict):
        blr = {k: v for k, v in blr.items() if k != "detail"}
    pkgs = env.get("packages") if isinstance(env.get("packages"), dict) else {}
    gates = raw.get("gates") or {}
    assembled_from = raw.get("assembled_from") or {}
    return {
        "run_id": run_id,
        "run_kind": run_kind,
        "kind": kind_of(run_kind, run_id),
        "mode": mode_of(run_kind, run_id),
        "validation_group": validation_group(run_kind, run_id) if kind_of(run_kind, run_id) == "validation" else None,
        "schema": raw.get("schema"),
        "created_utc": raw.get("created_utc"),
        "published_at": entry.get("published_at"),
        "contract_sha256": entry.get("contract_sha256"),
        "engine": scrub(raw.get("engine") or {}),
        "gates": gate_rows(raw),
        "gates_research_result_ready": gates.get("research_result_ready"),
        "gates_passed_count": gates.get("passed_count"),
        "gates_total_count": gates.get("total_count"),
        "blocking_reasons": [str(r) for r in gates.get("blocking_reasons") or []],
        "research_result_ready_claimed": bool(raw.get("research_result_ready")),
        "code_revision": {"head": code.get("head"), "head_short": _short(code.get("head"), 10), "branch": code.get("branch"),
                          "dirty_paretiz_core": code.get("dirty_paretiz_core"), "dirty_repo": code.get("dirty_repo"),
                          "n_hashed_files": len(code.get("paretiz_core_sha256") or {}) if isinstance(code.get("paretiz_core_sha256"), dict) else None},
        "environment": {"python": env.get("python"), "platform": env.get("platform"), "processor": env.get("processor"),
                        "hostname": env.get("hostname"), "cpu_count": env.get("cpu_count"),
                        "compute_role": (env.get("compute_policy") or {}).get("role") if isinstance(env.get("compute_policy"), dict) else None,
                        "packages": {str(k): str(v) for k, v in pkgs.items()}},
        "settings": scrub(nsga2.get("settings") or manifest.get("settings") or {}),
        "seeds": seeds,
        "seed_list": manifest.get("seeds") or [s.get("seed") for s in seeds],
        "hv_curves": curves,
        "wall_seconds": _f(raw.get("wall_seconds")),
        "evaluator_stats": scrub(raw.get("evaluator_stats")),
        "determinism": scrub(raw.get("determinism")),
        "mip_equivalence": scrub(raw.get("mip_equivalence")),
        "d3_reevaluation": scrub(raw.get("d3_reevaluation")),
        "ekK_reevaluation": scrub(raw.get("ekK_reevaluation")),
        "validation_ekK": scrub({k: v for k, v in vek.items() if k != "runs"} | {"n_runs": len(vek.get("runs") or [])}) if vek else None,
        "building_level_reevaluation": scrub(blr),
        "quality_vs_exact": {"merged": scrub(qmerged), "validation_runs": qrows} if (qmerged or qrows) else None,
        "exact_reference": scrub({k: v for k, v in (raw.get("exact_reference") or {}).items() if not isinstance(v, (list, dict))}) or None,
        "merged_front": scrub(raw.get("merged_front")),
        "inputs": {"adapter": (manifest.get("inputs") or {}).get("adapter"), "input_set": inputs.get("input_set"),
                   "files": {str(k): str(v) for k, v in inputs.items() if k != "input_set"}},
        "base_run_id": assembled_from.get("base_run_id"),
        "regated_from": assembled_from.get("regated_from"),
        "regated_by": assembled_from.get("regated_by"),
        "sensitivity_runs": sens_ids,
        "validation_runs": val_ids,
        "published_files": [{"path": f.get("path"), "sha256": f.get("sha256"), "bytes": f.get("bytes"), "role": f.get("role")}
                            for f in entry.get("files") or []],
        "source_dir": entry.get("source_dir"),
    }


def verify_entry(published: Path, run_id: str, entry: dict[str, Any]) -> list[dict[str, Any]]:
    """Same rule as ``etl.publish.verify`` for one run: re-hash the contract and every listed file."""
    checks: list[tuple[str | None, Any]] = [(entry.get("contract_path"), entry.get("contract_sha256"))]
    for f in entry.get("files") or []:
        f = f if isinstance(f, dict) else {}
        rel_f = f.get("path")
        checks.append(((Path("final_runs") / run_id / str(rel_f)).as_posix() if rel_f else None, f.get("sha256")))
    rows = []
    for rel, expected in checks:
        if not rel or not expected:
            # a manifest entry without a path or an expected digest cannot be verified: reported, never a KeyError/500
            path = Path(published) / rel if rel else None
            exists = bool(path is not None and path.is_file())
            rows.append({"run_id": run_id, "path": rel, "expected_sha256": expected or None,
                         "actual_sha256": sha256_of(path) if exists else None,
                         "bytes": path.stat().st_size if exists else None, "exists": exists, "ok": False,
                         "verifiable": False,
                         "reason": "manifest kaydında sha256 yok" if rel else "manifest kaydında dosya yolu yok"})
            continue
        path = Path(published) / rel
        exists = path.is_file()
        actual = sha256_of(path) if exists else None
        rows.append({"run_id": run_id, "path": rel, "expected_sha256": expected, "actual_sha256": actual,
                     "bytes": path.stat().st_size if exists else None, "exists": exists,
                     "ok": bool(exists and actual is not None and actual.lower() == str(expected).lower()),
                     "verifiable": True})
    return rows


def read_hv_csv(path: Path) -> list[dict[str, Any]]:
    """hv_by_generation.csv → [{seed, generation[], hv[]}] (rows with a non-numeric hv are skipped, never zero-filled)."""
    series: dict[str, dict[str, list[Any]]] = {}
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            seed = str(row.get("seed") or "")
            g, h = _f(row.get("generation")), _f(row.get("hv"))
            if g is None or h is None:
                continue
            s = series.setdefault(seed, {"generation": [], "hv": []})
            s["generation"].append(int(g))
            s["hv"].append(h)
    return [{"seed": k, **v} for k, v in series.items()]


def scan_consumers(roots: list[Path]) -> dict[str, list[str]]:
    """Tool ids whose sources mention each run-kind token (descriptive, from the source code)."""
    out: dict[str, set[str]] = {k: set() for k in CONSUMER_TOKENS}
    for root in roots:
        if not root.is_dir():
            continue
        pattern = "ext_*.py" if root.name == "engine" else "*.py"
        for p in sorted(root.glob(pattern)):
            tool = p.stem[4:] if p.stem.startswith("ext_") else p.stem
            if tool in SKIP_TOOLS or tool.startswith("_"):
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for kind, tokens in CONSUMER_TOKENS.items():
                if any(t in text for t in tokens):
                    out[kind].add(tool)
    return {k: sorted(v) for k, v in out.items()}


# ------------------------------------------------------------------ data
class EvidenceData:
    """Lazy, cached (per contract sha256) evidence summaries of every published run."""

    def __init__(self, store: Any, platform_root: Path, readiness_fn: Any = None):
        self.store = store
        self.platform_root = Path(platform_root)
        self.readiness_fn = readiness_fn
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[str, dict[str, Any]]] = {}
        self._ready_cache: dict[str, tuple[tuple[str, int | None], dict[str, Any] | None]] = {}
        self._consumers: dict[str, list[str]] | None = None

    # -------------------------------------------------- loading
    def manifest_runs(self) -> dict[str, dict[str, Any]]:
        return dict((self.store.manifest().get("runs") or {}))

    def superseded(self, run_id: str) -> bool:
        staging = getattr(self.store, "staging_dir", None)
        return bool(staging and (Path(staging) / "_superseded" / run_id).is_dir())

    def summary(self, run_id: str) -> dict[str, Any]:
        runs = self.manifest_runs()
        entry = runs.get(run_id)
        if entry is None:
            raise EvidenceNotFound(run_id)
        digest = str(entry.get("contract_sha256") or "")
        # The contract summary is frozen under its digest; superseded (staging folder) and readiness
        # (manifest / file state) are not: superseded is read on every call and readiness is keyed on
        # the manifest's mtime as well.
        with self._lock:
            hit = self._cache.get(run_id)
        if hit and hit[0] == digest and digest:
            base = hit[1]
        else:
            base = self._load_summary(run_id, entry, digest)
            if digest and "load_error" not in base:  # a failed read is retried, never frozen
                with self._lock:
                    self._cache[run_id] = (digest, base)
        state = (digest, self._manifest_mtime())
        with self._lock:
            r_hit = self._ready_cache.get(run_id)
        if r_hit and r_hit[0] == state:
            ready = r_hit[1]
        else:
            ready = self._readiness(run_id)
            with self._lock:
                self._ready_cache[run_id] = (state, ready)
        return {**base, "superseded": self.superseded(run_id), "readiness": ready}

    def _manifest_mtime(self) -> int | None:
        path = getattr(self.store, "manifest_path", None) or Path(self.store.published_dir) / "manifest.json"
        try:
            return Path(path).stat().st_mtime_ns
        except OSError:
            return None

    def _load_summary(self, run_id: str, entry: dict[str, Any], digest: str) -> dict[str, Any]:
        rel = entry.get("contract_path")
        try:
            if not rel:
                raise OSError("contract_path missing in manifest entry")
            raw = json.loads((Path(self.store.published_dir) / rel).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            out = {"run_id": run_id, "kind": kind_of("", run_id), "mode": mode_of("", run_id), "load_error": exc.__class__.__name__,
                   "gates": gate_rows({}), "research_result_ready_claimed": None, "published_at": entry.get("published_at"),
                   "contract_sha256": digest}
        else:
            out = summarise(raw if isinstance(raw, dict) else {}, run_id, entry)
            del raw
        return out

    def _readiness(self, run_id: str) -> dict[str, Any] | None:
        if self.readiness_fn is None:
            return None
        try:
            run = self.store.get(run_id)
            r = self.readiness_fn(run.contract, contract_verified=run.contract_verified)
        except Exception as exc:  # noqa: BLE001 - shown as "Veri yok" with the class name
            return {"research_result_ready": None, "error": exc.__class__.__name__}
        return {"research_result_ready": bool(r.get("research_result_ready")),
                "claimed_research_result_ready": r.get("claimed_research_result_ready"),
                "inconsistent_claim": r.get("inconsistent_claim"), "contract_verified": bool(run.contract_verified),
                "label_key": r.get("label_key"), "reasons": list(r.get("reasons") or []),
                "reason_items": list(r.get("reason_items") or [])}

    def all(self) -> list[dict[str, Any]]:
        return [self.summary(rid) for rid in sorted(self.manifest_runs())]

    def consumers(self) -> dict[str, list[str]]:
        if self._consumers is None:
            self._consumers = scan_consumers([self.platform_root / "engine", self.platform_root / "api" / "extensions"])
        return self._consumers

    # -------------------------------------------------- views
    def matrix(self, kind: str | None = None, include_superseded: bool = True) -> dict[str, Any]:
        if kind is not None and kind not in KINDS:
            raise EvidenceInvalid(f"kind şunlardan biri olmalı: {', '.join(KINDS)}")
        rows = []
        counts = {k: 0 for k in KINDS}
        summaries = self.all()
        reg = {s["regated_from"]: s["run_id"] for s in summaries if s.get("regated_from")}
        for s in summaries:
            counts[s["kind"]] = counts.get(s["kind"], 0) + 1
            if kind and s["kind"] != kind:
                continue
            if not include_superseded and s.get("superseded"):
                continue
            rows.append({k: s.get(k) for k in ("run_id", "run_kind", "kind", "mode", "validation_group", "schema", "published_at",
                                               "superseded", "regated_from", "research_result_ready_claimed", "gates_passed_count",
                                               "gates_total_count", "blocking_reasons", "load_error")}
                        | {"gates": [{k: g[k] for k in ("gate_id", "status", "title", "messages", "extra")} for g in s["gates"]],
                           "readiness": s.get("readiness"),
                           "regated_by_run": reg.get(s["run_id"])})
        rows.sort(key=lambda r: (KINDS.index(r["kind"]), r["run_id"]))
        tally = {g[0]: {"pass": 0, "fail": 0, "na": 0} for g in GATES}
        for r in rows:
            for g in r["gates"]:
                tally[g["gate_id"]][g["status"]] += 1
        return {"gates": [{"gate_id": gid, "key": key, "label_tr": tr, "label_en": en} for gid, key, tr, en in GATES],
                "rows": rows, "kind_counts": counts, "tally": tally, "kinds": list(KINDS)}

    def _regated_by(self, run_id: str) -> str | None:
        return next((s["run_id"] for s in self.all() if s.get("regated_from") == run_id), None)

    def card(self, run_id: str) -> dict[str, Any]:
        s = dict(self.summary(run_id))
        s.pop("hv_curves", None)
        s["regated_by_run"] = self._regated_by(run_id)
        s["hv_available"] = self.hv_source(run_id) is not None
        return s

    def hv_source(self, run_id: str) -> tuple[str, Any] | None:
        runs = self.manifest_runs()
        pub = Path(self.store.published_dir)
        s = self.summary(run_id)
        own = pub / "final_runs" / run_id / "hv_by_generation.csv"
        if own.is_file() and any(f.get("path") == "hv_by_generation.csv" for f in s.get("published_files") or []):
            return ("published_csv", own)
        if s.get("hv_curves"):
            return ("contract_hv_curve", s["hv_curves"])
        base = s.get("base_run_id")
        if base and base in runs:
            bpath = pub / "final_runs" / base / "hv_by_generation.csv"
            if bpath.is_file():
                return ("base_run_published_csv", bpath)
        return None

    def hv(self, run_id: str) -> dict[str, Any]:
        src = self.hv_source(run_id)
        if src is None:
            return {"run_id": run_id, "source": None, "series": []}
        kind, obj = src
        if kind == "contract_hv_curve":
            series = [{"seed": str(c["seed"]), "generation": list(range(1, len(c["hv"]) + 1)), "hv": c["hv"]} for c in obj]
            path = None
        else:
            series = read_hv_csv(obj)
            path = Path(obj).relative_to(Path(self.store.published_dir)).as_posix()
        return {"run_id": run_id, "source": kind, "path": path, "series": series,
                "base_run_id": self.summary(run_id).get("base_run_id") if kind == "base_run_published_csv" else None}

    def verify(self, run_id: str) -> dict[str, Any]:
        entry = self.manifest_runs().get(run_id)
        if entry is None:
            raise EvidenceNotFound(run_id)
        rows = verify_entry(Path(self.store.published_dir), run_id, entry)
        n_unverifiable = sum(1 for r in rows if not r.get("verifiable", True))
        return {"run_id": run_id, "rows": rows, "ok": all(r["ok"] for r in rows), "n_files": len(rows),
                "n_mismatch": sum(1 for r in rows if not r["ok"]),  # unverifiable rows included; also counted below
                "n_unverifiable": n_unverifiable, "verifiable": n_unverifiable == 0}

    def lineage(self, include_superseded: bool = False) -> dict[str, Any]:
        """Nodes in five columns (input files → input sets → runs → assembled → tools) and their edges."""
        everything = self.all()
        regated_away = {s["regated_from"] for s in everything if s.get("regated_from")}
        # Default view: current runs only (superseded in staging, or re-gated into a newer assembled run, are hidden).
        summaries = [s for s in everything if include_superseded or not (s.get("superseded") or s["run_id"] in regated_away)]
        nodes: dict[str, dict[str, Any]] = {}
        edges: list[dict[str, Any]] = []

        def node(nid: str, col: int, **attrs: Any) -> str:
            if nid not in nodes:
                nodes[nid] = {"id": nid, "col": col, **attrs}
            return nid

        def edge(a: str, b: str, kind: str = "data") -> None:
            if a in nodes and b in nodes and not any(e["from"] == a and e["to"] == b for e in edges):
                edges.append({"from": a, "to": b, "kind": kind})

        run_node: dict[str, str] = {}
        for s in summaries:
            k = s["kind"]
            if k == "assembled":
                nid = node(f"run:{s['run_id']}", 3, label=s["run_kind"] or s["run_id"], kind=k, run_id=s["run_id"], mode=s.get("mode"),
                           ready=(s.get("readiness") or {}).get("research_result_ready"), superseded=s.get("superseded"),
                           regated_from=s.get("regated_from"))
            elif k == "validation":
                grp = s.get("validation_group") or "v?"
                nid = node(f"val:{grp}", 2, label=f"validation {grp}", kind="validation", group=grp, run_ids=[], superseded=True)
                nodes[nid]["run_ids"].append(s["run_id"])
                nodes[nid]["superseded"] = nodes[nid]["superseded"] and bool(s.get("superseded"))
            else:
                nid = node(f"run:{s['run_id']}", 2, label=s["run_kind"] or s["run_id"], kind=k, run_id=s["run_id"], mode=s.get("mode"),
                           ready=(s.get("readiness") or {}).get("research_result_ready"), superseded=s.get("superseded"))
            run_node[s["run_id"]] = nid
        # inputs (only for non-assembled runs: assembled runs inherit them from their base run)
        for s in summaries:
            if s["kind"] == "assembled":
                continue
            inp = s.get("inputs") or {}
            iset = inp.get("input_set")
            if not iset:
                continue
            sid = node(f"set:{iset}", 1, label=f"input_set {iset[:8]}", kind="input_set", sha256=iset, files=inp.get("files") or {})
            for name, sha in (inp.get("files") or {}).items():
                fid = node(f"file:{name}:{sha}", 0, label=f"{name} · {sha[:8]}", kind="input_file", name=name, sha256=sha)
                edge(fid, sid)
            edge(sid, run_node[s["run_id"]])
        # runs → assembled
        for s in summaries:
            if s["kind"] != "assembled":
                continue
            target = run_node[s["run_id"]]
            for rid in [s.get("base_run_id")] + [x["run_id"] for x in s.get("sensitivity_runs") or []] + list(s.get("validation_runs") or []):
                if rid and rid in run_node:
                    edge(run_node[rid], target)
            if s.get("regated_from") and s["regated_from"] in run_node:
                edge(run_node[s["regated_from"]], target, "regated")
        # run kinds → tools
        cons = self.consumers()
        for kind, tools in cons.items():
            for tool in tools:
                tid = node(f"tool:{tool}", 4, label=tool, kind="tool")
                for nid, n in list(nodes.items()):
                    if n["col"] in (2, 3) and n.get("kind") == kind and not n.get("superseded"):
                        edge(nid, tid, "reads")
        return {"nodes": list(nodes.values()), "edges": edges, "consumers": cons,
                "columns": ["input_files", "input_sets", "runs", "assembled", "tools"]}


def matrix_csv(payload: dict[str, Any], lang: str = "tr") -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    gates = payload["gates"]
    head = ["run_id", "run_kind", "kind", "mode", "superseded", "research_result_ready_claimed", "research_result_ready_effective"]
    for g in gates:
        head += [f"{g['gate_id']}_status", f"{g['gate_id']}_message"]
    w.writerow(head)
    for r in payload["rows"]:
        eff = (r.get("readiness") or {}).get("research_result_ready")
        row = [r["run_id"], r.get("run_kind"), r["kind"], r.get("mode") or "", "1" if r.get("superseded") else "0",
               "Veri yok" if r.get("research_result_ready_claimed") is None else ("1" if r["research_result_ready_claimed"] else "0"),
               "Veri yok" if eff is None else ("1" if eff else "0")]
        for g in r["gates"]:
            row += [g["status"], " | ".join(g["messages"])]
        w.writerow(row)
    return "﻿" + buf.getvalue()
