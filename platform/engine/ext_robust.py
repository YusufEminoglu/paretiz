"""Sağlamlık Atlası / Robustness Atlas engine (``engine.ext_robust``).

Read-only analysis over published ``paretiz_core`` assembled contracts and their
sensitivity runs:

* Candidate × scenario selection-share matrix (base front + each sensitivity
  run's Pareto front via ``pareto_solutions[*].selected_candidate_ids``).
* Threshold-based robustness classes: ``"kararli"`` (share >= threshold in all
  scenarios), ``"kosullu"`` (>= threshold in at least one scenario), ``"nadir"``
  (never >= threshold).
* Cross-regime dual-role evaluation (``gundelik_in_afet`` / ``afet_in_gundelik``
  scatter arrays and candidates selected on both modes' fronts).

Missing values stay ``None`` ("Veri yok"); nothing is ever zero-filled, and no
new optimisation is performed.
"""

from __future__ import annotations

import csv
import io
import json
import math
from collections import Counter
from functools import lru_cache
from pathlib import Path
from threading import RLock
from typing import Any, Sequence

from engine.placenames import district_name as _ilce_ad, mahalle_name as _mahalle_ad
from engine.run_explorer import RunExplorer

MODES = ("gundelik", "afet")
THRESHOLD_MIN = 0.05
THRESHOLD_MAX = 0.95
OBJECTIVE_KEYS = ("U", "C", "R", "Q")

DEFAULT_ASSEMBLED_RUNS = {
    "gundelik": "20261118T185401Z_full_fur_assembled_gundelik_1bbf2e3d",
    "afet": "20261118T185400Z_full_fur_assembled_afet_4d6135eb",
}

SCENARIO_LABELS: dict[str, tuple[str, str]] = {
    "base": ("Temel koşu", "Base run"),
    "tau_420": ("Erişim eşiği 420 sn", "Access threshold 420 s"),
    "tau_900": ("Erişim eşiği 900 sn", "Access threshold 900 s"),
    "budget_05": ("Bütçe %5", "Budget 5%"),
    "budget_20": ("Bütçe %20", "Budget 20%"),
    "cacq_2": ("Edinim çarpanı ×2", "Acquisition cost ×2"),
    "pool_conditional": ("Koşullu aday havuzu", "Conditional candidate pool"),
    "pool_noflags": ("İşaretsiz aday havuzu", "Unflagged candidate pool"),
    "beta_0": ("Kırılganlık β=0", "Vulnerability β=0"),
    "beta_2": ("Kırılganlık β=2", "Vulnerability β=2"),
}


class RobustUnavailable(RuntimeError):
    """Required published final-run data are missing or unreadable."""


def _finite(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    s = str(value).strip()
    return s if s and s.lower() not in {"nan", "none", "<na>"} else None


def validate_mode(mode: str) -> str:
    m = str(mode or "").strip().lower()
    if m not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")
    return m


def validate_threshold(threshold: float | int | str) -> float:
    if isinstance(threshold, bool):
        raise ValueError("threshold must be a number between 0.05 and 0.95")
    try:
        val = float(threshold)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"threshold must be a number between 0.05 and 0.95: {threshold!r}") from exc
    if not math.isfinite(val) or val < THRESHOLD_MIN - 1e-12 or val > THRESHOLD_MAX + 1e-12:
        raise ValueError(f"threshold must be within [{THRESHOLD_MIN}, {THRESHOLD_MAX}], got {val}")
    return round(min(THRESHOLD_MAX, max(THRESHOLD_MIN, val)), 4)


def scenario_labels(key: str) -> tuple[str, str]:
    if key in SCENARIO_LABELS:
        return SCENARIO_LABELS[key]
    pretty = key.replace("_", " ").strip()
    return pretty, pretty


def compute_front_selection_shares(contract: dict[str, Any]) -> tuple[dict[str, float], int]:
    """Compute each candidate's selection share from ``pareto_solutions[*].selected_candidate_ids``.

    Candidates present in ``stability.selection_frequency`` that were never
    selected on the front receive ``0.0`` because they were eligible in that
    scenario's candidate pool; candidates outside the scenario pool are omitted
    so callers keep them as ``None`` ("Veri yok").
    """
    solutions = contract.get("pareto_solutions") or []
    stability = contract.get("stability") or {}
    raw_sf = stability.get("selection_frequency")
    pool_keys = set(str(k) for k in raw_sf.keys()) if isinstance(raw_sf, dict) else set()

    if solutions:
        counts: Counter[str] = Counter()
        for sol in solutions:
            ids = sol.get("selected_candidate_ids") or []
            for cid in {str(c) for c in ids if c is not None}:
                counts[cid] += 1
        n_sol = len(solutions)
        all_keys = pool_keys | set(counts.keys())
        return {cid: counts.get(cid, 0) / n_sol for cid in all_keys}, n_sol

    if isinstance(raw_sf, dict):
        shares = {str(cid): v for cid, raw in raw_sf.items() if (v := _finite(raw)) is not None}
        merged_n = int((contract.get("merged_front") or {}).get("n_solutions") or 0)
        return shares, merged_n

    return {}, 0


def classify_candidate(
    shares_by_scenario: dict[str, float | None],
    scenario_keys: Sequence[str],
    threshold: float,
) -> str:
    """Classify a candidate across scenarios at ``threshold``.

    * ``"kararli"``: ``share >= threshold`` in ALL scenarios (missing ``None`` fails).
    * ``"kosullu"``: ``share >= threshold`` in at least one scenario.
    * ``"nadir"``: never ``>= threshold`` (or all missing).
    """
    if not scenario_keys:
        return "nadir"
    vals = [shares_by_scenario.get(k) for k in scenario_keys]
    if all(v is not None and v >= threshold for v in vals):
        return "kararli"
    if any(v is not None and v >= threshold for v in vals):
        return "kosullu"
    return "nadir"


def build_robust_matrix(
    scenarios: list[dict[str, Any]],
    *,
    threshold: float = 0.5,
    seed_shares: dict[str, float | None] | None = None,
    base_core: Sequence[str] | None = None,
    metadata: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assemble the candidates × scenarios robustness matrix from scenario share maps."""
    scen_keys, excluded = classification_keys(scenarios)
    core_set = set(str(c) for c in (base_core or ()))
    meta = metadata or {}
    seeds = seed_shares or {}

    all_cids: set[str] = set()
    for scen in scenarios:
        all_cids.update(str(k) for k in (scen.get("shares") or {}).keys())
    all_cids.update(core_set)

    rows: list[dict[str, Any]] = []
    counts = {"total": 0, "kararli": 0, "kosullu": 0, "nadir": 0, "base_core": 0}
    for cid in sorted(all_cids):
        shares: dict[str, float | None] = {}
        for scen in scenarios:
            raw = (scen.get("shares") or {}).get(cid)  # None when absent from pool
            shares[scen["key"]] = _finite(raw)

        non_null = [v for v in shares.values() if v is not None]
        mean_share = (sum(non_null) / len(non_null)) if non_null else None
        min_share = min(non_null) if non_null else None
        max_share = max(non_null) if non_null else None
        n_present = len(non_null)
        n_above = sum(1 for v in non_null if v >= threshold)
        cls = classify_candidate(shares, scen_keys, threshold)
        base_share = shares.get("base")
        seed_share = _finite(seeds.get(cid))
        in_core = cid in core_set
        info = meta.get(cid) or {}

        counts["total"] += 1
        counts[cls] += 1
        if in_core:
            counts["base_core"] += 1

        rows.append({
            "candidate_id": cid,
            "kind": info.get("kind") or _kind_from_id(cid),
            "district": info.get("district"),
            "unit_id": info.get("unit_id"),
            "ilce_ad": info.get("ilce_ad"),
            "mahalle_ad": info.get("mahalle_ad"),
            "lon": info.get("lon"),
            "lat": info.get("lat"),
            "class": cls,
            "base_share": base_share,
            "seed_share": seed_share,
            "mean_share": mean_share,
            "min_share": min_share,
            "max_share": max_share,
            "n_present": n_present,
            "n_above_threshold": n_above,
            "in_base_core": in_core,
            "shares": shares,
        })

    rows.sort(
        key=lambda r: (
            -(r["mean_share"] if r["mean_share"] is not None else -1.0),
            -(r["base_share"] if r["base_share"] is not None else -1.0),
            r["candidate_id"],
        )
    )
    scen_meta = [{k: v for k, v in s.items() if k != "shares"} for s in scenarios]
    return {
        "threshold": threshold,
        "scenarios": scen_meta,
        "classification_scenarios": scen_keys,
        "excluded_scenarios": excluded,
        "counts": counts,
        "base_core": sorted(core_set),
        "candidates": rows,
    }


def matrix_to_csv(matrix_payload: dict[str, Any]) -> str:
    """Serialize a matrix payload to UTF-8 BOM CSV with empty cells for missing values."""
    scenarios = matrix_payload.get("scenarios") or []
    scen_keys = [s["key"] for s in scenarios]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([
        "candidate_id", "kind", "district", "unit_id", "lon", "lat",
        "class", "base_share", "seed_share", "mean_share", "n_present", "n_above_threshold",
        *scen_keys,
    ])
    for row in matrix_payload.get("candidates") or []:
        shares = row.get("shares") or {}
        writer.writerow([
            row.get("candidate_id"),
            "" if row.get("kind") is None else row.get("kind"),
            "" if row.get("district") is None else row.get("district"),
            "" if row.get("unit_id") is None else row.get("unit_id"),
            "" if row.get("lon") is None else row.get("lon"),
            "" if row.get("lat") is None else row.get("lat"),
            row.get("class"),
            "" if row.get("base_share") is None else round(row["base_share"], 6),
            "" if row.get("seed_share") is None else round(row["seed_share"], 6),
            "" if row.get("mean_share") is None else round(row["mean_share"], 6),
            row.get("n_present"),
            row.get("n_above_threshold"),
            *["" if shares.get(k) is None else round(shares[k], 6) for k in scen_keys],
        ])
    return "\ufeff" + buffer.getvalue()


def compact_cross_eval_arrays(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Pack cross-evaluation solution rows into compact columnar arrays for scatter plots."""
    sol_ids: list[str] = []
    own: dict[str, list[float | None]] = {k: [] for k in OBJECTIVE_KEYS}
    other: dict[str, list[float | None]] = {k: [] for k in OBJECTIVE_KEYS}
    within_budget: list[bool | None] = []
    dropped: list[int | None] = []
    upgrades_no_eff: list[int | None] = []

    for row in rows:
        sol_ids.append(str(row.get("solution_id", "")))
        own_obj = row.get("own") or {}
        other_obj = row.get("other_role") or {}
        for k in OBJECTIVE_KEYS:
            own[k].append(_finite(own_obj.get(k)))
            other[k].append(_finite(other_obj.get(k)))
        wb = row.get("within_other_budget")
        within_budget.append(bool(wb) if isinstance(wb, bool) else None)
        d = row.get("other_ids_not_in_other_pool")
        dropped.append(int(d) if isinstance(d, (int, float)) and not isinstance(d, bool) else None)
        u = row.get("upgrades_without_effect_in_other_role")
        upgrades_no_eff.append(int(u) if isinstance(u, (int, float)) and not isinstance(u, bool) else None)

    return {
        "n": len(sol_ids),
        "solution_id": sol_ids,
        "own": own,
        "other": other,
        "within_other_budget": within_budget,
        "dropped_candidates": dropped,
        "upgrades_without_effect": upgrades_no_eff,
    }


def build_dual_role_candidates(
    gundelik_shares: dict[str, float | None],
    afet_shares: dict[str, float | None],
    *,
    gundelik_seeds: dict[str, float | None] | None = None,
    afet_seeds: dict[str, float | None] | None = None,
    metadata: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Find candidates selected on both ``gundelik`` and ``afet`` fronts (share > 0)."""
    meta = metadata or {}
    g_seeds = gundelik_seeds or {}
    a_seeds = afet_seeds or {}
    g_sel = {k for k, v in gundelik_shares.items() if v is not None and v > 0}
    a_sel = {k for k, v in afet_shares.items() if v is not None and v > 0}
    both = sorted(g_sel & a_sel)

    dual_rows: list[dict[str, Any]] = []
    both_ge_50 = 0
    for cid in both:
        gs = float(gundelik_shares[cid])  # type: ignore[arg-type]
        afs = float(afet_shares[cid])  # type: ignore[arg-type]
        if gs >= 0.5 and afs >= 0.5:
            both_ge_50 += 1
        info = meta.get(cid) or {}
        dual_rows.append({
            "candidate_id": cid,
            "kind": info.get("kind") or _kind_from_id(cid),
            "district": info.get("district"),
            "unit_id": info.get("unit_id"),
            "ilce_ad": info.get("ilce_ad"),
            "mahalle_ad": info.get("mahalle_ad"),
            "lon": info.get("lon"),
            "lat": info.get("lat"),
            "gundelik_share": gs,
            "afet_share": afs,
            "gundelik_seed_share": _finite(g_seeds.get(cid)),
            "afet_seed_share": _finite(a_seeds.get(cid)),
            "min_share": min(gs, afs),
            "mean_share": (gs + afs) / 2.0,
        })

    dual_rows.sort(key=lambda r: (-r["min_share"], -r["mean_share"], r["candidate_id"]))
    counts = {
        "gundelik_selected": len(g_sel),
        "afet_selected": len(a_sel),
        "both_selected": len(both),
        "both_ge_50": both_ge_50,
    }
    return dual_rows, counts


def _kind_from_id(candidate_id: str) -> str:
    up = str(candidate_id).upper()
    if up.startswith(("CRE", "CRN")):
        return "create"
    if up.startswith("UPG"):
        return "upgrade"
    return "unknown"


def classification_keys(scenarios: Sequence[dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    """Scenario keys used for the robustness classes and the scenarios left out of them.

    A sensitivity scenario whose run is not readable (``available: False``) has no
    shares at all; it is excluded from the class rule instead of turning every
    candidate's "kararli" into "kosullu". Excluded scenarios are reported.
    """
    used = [str(s["key"]) for s in scenarios if s.get("available", True)]
    excluded = [{"key": s.get("key"), "factor": s.get("factor"), "run_id": s.get("run_id"),
                 "label_tr": s.get("label_tr"), "label_en": s.get("label_en")}
                for s in scenarios if not s.get("available", True)]
    return used, excluded


def _load_contract_summary(run_id: str, contract_path_str: str) -> dict[str, Any]:
    """Cached summary keyed by (run_id, path, mtime, size): a republished contract is re-read."""
    path = Path(contract_path_str)
    stat = path.stat()
    return _load_contract_summary_cached(run_id, str(path), int(stat.st_mtime_ns), int(stat.st_size))


@lru_cache(maxsize=32)
def _load_contract_summary_cached(run_id: str, contract_path_str: str, mtime_ns: int, size: int) -> dict[str, Any]:
    """Lazily read a published/original result contract and extract compact stability info.

    Keyed by ``run_id`` (and resolved path) so the ~18 MB JSON is parsed at most
    once per process and immediately released after extracting compact shares.
    """
    path = Path(contract_path_str)
    raw = json.loads(path.read_text(encoding="utf-8"))
    front_shares, n_solutions = compute_front_selection_shares(raw)
    stability = raw.get("stability") or {}
    seed_raw = stability.get("share_of_seeds_selecting")
    seed_shares = (
        {str(k): v for k, raw_v in seed_raw.items() if (v := _finite(raw_v)) is not None}
        if isinstance(seed_raw, dict)
        else {}
    )
    noise = stability.get("seed_noise_floor") or None
    noise_summary = None
    if isinstance(noise, dict):
        jacc = dict(noise.get("jaccard_vs_full_core") or {})
        jacc.pop("values", None)
        noise_summary = {
            "k": noise.get("k"),
            "n_subsets": noise.get("n_subsets"),
            "jaccard_vs_full_core": jacc,
        }
    return {
        "run_id": str(raw.get("run_id") or run_id),
        "run_kind": raw.get("run_kind"),
        "research_result_ready": bool(raw.get("research_result_ready")),
        "front_size": n_solutions,
        "shares": front_shares,
        "seed_shares": seed_shares,
        "base_core": [str(c) for c in (stability.get("base_core") or [])],
        "robust_core_80pct": [str(c) for c in (stability.get("robust_core_80pct") or [])],
        "core_scenario_persistence": stability.get("core_scenario_persistence"),
        "seed_noise_floor": noise_summary,
        "sensitivity": stability.get("sensitivity") if isinstance(stability.get("sensitivity"), dict) else {},
        "cross_evaluation": raw.get("cross_evaluation") if isinstance(raw.get("cross_evaluation"), dict) else {},
        "assembled_from": raw.get("assembled_from") if isinstance(raw.get("assembled_from"), dict) else {},
    }


def _load_json_list(path_str: str) -> list[dict[str, Any]]:
    stat = Path(path_str).stat()
    return _load_json_list_cached(path_str, int(stat.st_mtime_ns), int(stat.st_size))


@lru_cache(maxsize=8)
def _load_json_list_cached(path_str: str, mtime_ns: int, size: int) -> list[dict[str, Any]]:
    data = json.loads(Path(path_str).read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


class RobustData:
    """Lazy, thread-safe read-only loader for Robustness Atlas payloads."""

    def __init__(self, store: Any, thesis_root: Path):
        self.store = store
        self.thesis_root = Path(thesis_root).resolve()
        self._explorer = RunExplorer(store, self.thesis_root)
        self._lock = RLock()
        self._cand_meta: dict[str, dict[str, Any]] | None = None

    # ------------------------------------------------------------ run resolution
    def _find_assembled_run_id(self, mode: str) -> str | None:
        preferred = DEFAULT_ASSEMBLED_RUNS[mode]
        runs = self.store.manifest().get("runs") or {}
        if preferred in runs:
            return preferred
        token = f"assembled_{mode}"
        matches = [
            (entry.get("published_at", ""), rid)
            for rid, entry in runs.items()
            if token in rid.lower()
        ]
        if matches:
            matches.sort(reverse=True)
            return matches[0][1]
        orig = self.thesis_root / "06_analysis_outputs" / "final_runs" / preferred / "result_contract.json"
        if orig.is_file():
            return preferred
        return None

    def _resolve_contract_path(self, run_id: str) -> Path | None:
        runs = self.store.manifest().get("runs") or {}
        entry = runs.get(run_id)
        if entry and entry.get("contract_path"):
            p = self.store.published_dir / entry["contract_path"]
            if p.is_file():
                return p
        for fname in ("result_contract.json", "output_contract.json"):
            p = self.thesis_root / "06_analysis_outputs" / "final_runs" / run_id / fname
            if p.is_file():
                return p
            p_sup = self.thesis_root / "06_analysis_outputs" / "final_runs" / "_superseded" / run_id / fname
            if p_sup.is_file():
                return p_sup
        return None

    def _get_summary(self, run_id: str) -> dict[str, Any]:
        # Validate against store when present so FinalRunStore manifest rules apply.
        runs = self.store.manifest().get("runs") or {}
        if run_id in runs:
            try:
                self.store.get(run_id)
            except Exception:
                pass
        path = self._resolve_contract_path(run_id)
        if path is None:
            raise RobustUnavailable(f"Koşu sözleşmesi bulunamadı: {run_id}")
        return _load_contract_summary(run_id, str(path))

    def _resolve_repo_path(self, raw_path: str | None, fallback_run_id: str | None = None, filename: str | None = None) -> Path | None:
        """Resolve an absolute Windows path from another host relative to ``thesis_root``."""
        if raw_path:
            direct = Path(raw_path)
            if direct.is_file():
                return direct
            parts = [p for p in raw_path.replace("\\", "/").split("/") if p]
            for anchor in ("06_analysis_outputs", "03_data_repository", "07_sdss_diri_bridge"):
                if anchor in parts:
                    rel = Path(*parts[parts.index(anchor):])
                    cand = self.thesis_root / rel
                    if cand.is_file():
                        return cand
        if fallback_run_id and filename:
            for base in (
                self.store.published_dir / "final_runs" / fallback_run_id / filename,
                self.thesis_root / "06_analysis_outputs" / "final_runs" / fallback_run_id / filename,
                self.thesis_root / "06_analysis_outputs" / "final_runs" / "_superseded" / fallback_run_id / filename,
            ):
                if base.is_file():
                    return base
        return None

    # ------------------------------------------------------------ candidate geometry
    def _candidate_metadata(self) -> dict[str, dict[str, Any]]:
        if self._cand_meta is not None:
            return self._cand_meta
        with self._lock:
            if self._cand_meta is not None:
                return self._cand_meta
            meta: dict[str, dict[str, Any]] = {}
            try:
                frame = self._explorer._candidates()
            except Exception:
                frame = None
            if frame is not None and len(frame):
                pts = frame.geometry.representative_point()
                lons = pts.x.round(6).to_list()
                lats = pts.y.round(6).to_list()
                cids = frame["candidate_id"].astype(str).to_list()
                kinds = frame["candidate_type"].tolist() if "candidate_type" in frame.columns else [None] * len(cids)
                ilces = frame["ilce_key"].tolist() if "ilce_key" in frame.columns else [None] * len(cids)
                units = frame["unit_id"].tolist() if "unit_id" in frame.columns else [None] * len(cids)
                areas = frame["area_m2"].tolist() if "area_m2" in frame.columns else [None] * len(cids)
                qjs = frame["q_j"].tolist() if "q_j" in frame.columns else [None] * len(cids)
                for cid, kind, ilce, unit, lon, lat, area, qj in zip(cids, kinds, ilces, units, lons, lats, areas, qjs):
                    meta[cid] = {
                        "kind": _text(kind) or _kind_from_id(cid),
                        "district": _text(ilce),
                        "unit_id": _text(unit),
                        "ilce_ad": _ilce_ad(_text(ilce)),
                        "mahalle_ad": _mahalle_ad(_text(unit)),
                        "lon": _finite(lon),
                        "lat": _finite(lat),
                        "area_m2": _finite(area),
                        "q_j": _finite(qj),
                    }
            self._cand_meta = meta
            return meta

    # ------------------------------------------------------------ scenario collection
    def _mode_scenarios(self, mode: str) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
        assembled_id = self._find_assembled_run_id(mode)
        if not assembled_id:
            raise RobustUnavailable(f"'{mode}' kipi için yayımlanmış birleşik koşu bulunamadı.")
        assembled = self._get_summary(assembled_id)
        base_run_id = (assembled.get("assembled_from") or {}).get("base_run_id")
        base_lbl_tr, base_lbl_en = scenario_labels("base")

        scenarios: list[dict[str, Any]] = [{
            "key": "base",
            "factor": "base",
            "label_tr": base_lbl_tr,
            "label_en": base_lbl_en,
            "run_id": assembled_id,
            "base_run_id": base_run_id,
            "merged_front": assembled.get("front_size"),
            "core_size": len(assembled.get("base_core") or []),
            "jaccard_core_vs_base": 1.0,
            "available": True,
            "shares": assembled.get("shares") or {},
        }]
        source_run_ids = [assembled_id]
        if base_run_id:
            source_run_ids.append(str(base_run_id))

        for factor, items in (assembled.get("sensitivity") or {}).items():
            if not isinstance(items, list):
                continue
            for item in items:
                s_key = str(item.get("scenario") or "")
                s_rid = str(item.get("run_id") or "")
                lbl_tr, lbl_en = scenario_labels(s_key)
                s_shares: dict[str, float | None] = {}
                s_front = item.get("merged_front")
                available = False
                if s_rid:
                    source_run_ids.append(s_rid)
                    try:
                        s_sum = self._get_summary(s_rid)
                        s_shares = s_sum.get("shares") or {}
                        if s_sum.get("front_size"):
                            s_front = s_sum["front_size"]
                        available = True
                    except RobustUnavailable:
                        available = False
                scenarios.append({
                    "key": s_key,
                    "factor": str(factor),
                    "label_tr": lbl_tr,
                    "label_en": lbl_en,
                    "run_id": s_rid or None,
                    "merged_front": s_front,
                    "core_size": item.get("core_size"),
                    "jaccard_core_vs_base": _finite(item.get("jaccard_core_vs_base")),
                    "available": available,
                    "shares": s_shares,
                })
        return assembled, scenarios, list(dict.fromkeys(source_run_ids))

    # ------------------------------------------------------------ public payloads
    def status(self) -> dict[str, Any]:
        modes_out: dict[str, Any] = {}
        source_ids: list[str] = []
        any_available = False
        for mode in MODES:
            try:
                assembled, scenarios, run_ids = self._mode_scenarios(mode)
                any_available = True
                source_ids.extend(run_ids)
                modes_out[mode] = {
                    "available": True,
                    "assembled_run_id": assembled["run_id"],
                    "base_run_id": (assembled.get("assembled_from") or {}).get("base_run_id"),
                    "research_result_ready": assembled.get("research_result_ready"),
                    "front_size": assembled.get("front_size"),
                    "base_core_count": len(assembled.get("base_core") or []),
                    "robust_core_80pct": assembled.get("robust_core_80pct") or [],
                    "seed_noise_floor": assembled.get("seed_noise_floor"),
                    "scenarios": [{k: v for k, v in s.items() if k != "shares"} for s in scenarios],
                }
            except RobustUnavailable as exc:
                modes_out[mode] = {"available": False, "detail": str(exc), "scenarios": []}
        return {
            "available": any_available,
            "default_mode": "gundelik",
            "default_threshold": 0.5,
            "threshold_range": [THRESHOLD_MIN, THRESHOLD_MAX],
            "modes": modes_out,
            "source_run_ids": list(dict.fromkeys(source_ids)),
        }

    def matrix(self, *, mode: str = "gundelik", threshold: float = 0.5) -> dict[str, Any]:
        mode = validate_mode(mode)
        thr = validate_threshold(threshold)
        assembled, scenarios, source_ids = self._mode_scenarios(mode)
        meta = self._candidate_metadata()
        built = build_robust_matrix(
            scenarios,
            threshold=thr,
            seed_shares=assembled.get("seed_shares"),
            base_core=assembled.get("base_core"),
            metadata=meta,
        )
        return {
            "mode": mode,
            "assembled_run_id": assembled["run_id"],
            "base_run_id": (assembled.get("assembled_from") or {}).get("base_run_id"),
            "source_run_ids": source_ids,
            "core_scenario_persistence": assembled.get("core_scenario_persistence"),
            "seed_noise_floor": assembled.get("seed_noise_floor"),
            **built,
        }

    def candidate(self, candidate_id: str, *, mode: str = "gundelik", threshold: float = 0.5) -> dict[str, Any] | None:
        mode = validate_mode(mode)
        thr = validate_threshold(threshold)
        cid = str(candidate_id).strip()
        assembled, scenarios, source_ids = self._mode_scenarios(mode)
        scen_keys, excluded = classification_keys(scenarios)

        shares: dict[str, float | None] = {}
        in_any = False
        scen_rows: list[dict[str, Any]] = []
        for s in scenarios:
            raw = (s.get("shares") or {}).get(cid)
            val = _finite(raw)
            if val is not None:
                in_any = True
            shares[s["key"]] = val
            scen_rows.append({
                "key": s["key"],
                "factor": s["factor"],
                "label_tr": s["label_tr"],
                "label_en": s["label_en"],
                "run_id": s["run_id"],
                "share": val,
                "merged_front": s["merged_front"],
                "jaccard_core_vs_base": s["jaccard_core_vs_base"],
                "available": s["available"],
            })

        if not in_any:
            return None

        meta = self._candidate_metadata().get(cid) or {}
        non_null = [v for v in shares.values() if v is not None]
        other_mode = "afet" if mode == "gundelik" else "gundelik"
        other_share: float | None = None
        try:
            other_id = self._find_assembled_run_id(other_mode)
            if other_id:
                other_sum = self._get_summary(other_id)
                other_share = _finite((other_sum.get("shares") or {}).get(cid))
                if other_id not in source_ids:
                    source_ids.append(other_id)
        except RobustUnavailable:
            other_share = None

        base_share = shares.get("base")
        return {
            "candidate_id": cid,
            "mode": mode,
            "threshold": thr,
            "class": classify_candidate(shares, scen_keys, thr),
            "classification_scenarios": scen_keys,
            "excluded_scenarios": excluded,
            "kind": meta.get("kind") or _kind_from_id(cid),
            "district": meta.get("district"),
            "unit_id": meta.get("unit_id"),
            "ilce_ad": meta.get("ilce_ad"),
            "mahalle_ad": meta.get("mahalle_ad"),
            "lon": meta.get("lon"),
            "lat": meta.get("lat"),
            "area_m2": meta.get("area_m2"),
            "q_j": meta.get("q_j"),
            "base_share": base_share,
            "seed_share": _finite((assembled.get("seed_shares") or {}).get(cid)),
            "mean_share": (sum(non_null) / len(non_null)) if non_null else None,
            "min_share": min(non_null) if non_null else None,
            "max_share": max(non_null) if non_null else None,
            "in_base_core": cid in set(assembled.get("base_core") or []),
            "other_mode": other_mode,
            "other_mode_base_share": other_share,
            "dual_role": bool(base_share is not None and base_share > 0 and other_share is not None and other_share > 0),
            "scenarios": scen_rows,
            "source_run_ids": source_ids,
        }

    def dual_role(self) -> dict[str, Any]:
        g_id = self._find_assembled_run_id("gundelik")
        a_id = self._find_assembled_run_id("afet")
        if not g_id or not a_id:
            raise RobustUnavailable("İkili rol çapraz değerlendirmesi için hem gündelik hem afet birleşik koşusu gereklidir.")
        g_sum = self._get_summary(g_id)
        a_sum = self._get_summary(a_id)

        g_base_id = (g_sum.get("assembled_from") or {}).get("base_run_id")
        a_base_id = (a_sum.get("assembled_from") or {}).get("base_run_id")

        g_cross_meta = (g_sum.get("cross_evaluation") or {}).get("gundelik_in_afet") or {}
        a_cross_meta = (a_sum.get("cross_evaluation") or {}).get("afet_in_gundelik") or {}

        g_path = self._resolve_repo_path(g_cross_meta.get("file"), g_base_id, "cross_eval_in_afet.json")
        a_path = self._resolve_repo_path(a_cross_meta.get("file"), a_base_id, "cross_eval_in_gundelik.json")
        if g_path is None or a_path is None:
            raise RobustUnavailable("Çapraz değerlendirme JSON dosyaları bulunamadı (cross_eval_in_afet.json / cross_eval_in_gundelik.json).")

        g_rows = _load_json_list(str(g_path))
        a_rows = _load_json_list(str(a_path))
        meta = self._candidate_metadata()
        dual_cands, cand_counts = build_dual_role_candidates(
            g_sum.get("shares") or {},
            a_sum.get("shares") or {},
            gundelik_seeds=g_sum.get("seed_shares"),
            afet_seeds=a_sum.get("seed_shares"),
            metadata=meta,
        )

        source_ids = [x for x in (g_id, g_base_id, a_id, a_base_id) if x]
        return {
            "gundelik_assembled_run_id": g_id,
            "afet_assembled_run_id": a_id,
            "gundelik_base_run_id": g_base_id,
            "afet_base_run_id": a_base_id,
            "source_run_ids": list(dict.fromkeys(source_ids)),
            "summary": {
                "gundelik_in_afet": {k: v for k, v in g_cross_meta.items() if k != "file"},
                "afet_in_gundelik": {k: v for k, v in a_cross_meta.items() if k != "file"},
            },
            "gundelik_base": compact_cross_eval_arrays(g_rows),
            "afet_base": compact_cross_eval_arrays(a_rows),
            "candidate_counts": cand_counts,
            "dual_candidates": dual_cands,
        }
