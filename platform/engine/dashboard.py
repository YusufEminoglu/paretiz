"""Bounded, read-only projections of existing thesis evidence for the UI.

This module deliberately exposes a small allow-list rather than a generic file API.
It prevents both path traversal and accidental release of large building-level data.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any


MAX_LIMIT = 250
DEFAULT_LIMIT = 50
MAX_CSV_BYTES = 5_000_000


class DashboardData:
    def __init__(self, thesis_root: Path):
        self.root = thesis_root.resolve()
        self.tables = (self.root / "06_analysis_outputs" / "tables").resolve()
        self.logs = (self.root / "11_reproducibility" / "logs").resolve()

    @staticmethod
    def validate_limit(limit: int | None) -> int:
        if limit is None:
            return DEFAULT_LIMIT
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
            raise ValueError(f"limit must be an integer between 1 and {MAX_LIMIT}.")
        return limit

    def overview(self) -> dict[str, Any]:
        inventory = self._read_csv("a00_tik1_data_inventory.csv", 25)
        a12_log = self._read_log("paper01_a12.json")
        metrics = a12_log.get("metrics", {}) if a12_log else {}
        return {
            "evidence_status": "prototype_evidence_not_final",
            "inventory": inventory,
            "kpis": {
                "candidate_shortlist": metrics.get("total_shortlisted_candidates"),
                "prototype_pareto_seeds": len([key for key in metrics if key.endswith("_pareto_front_size")]),
                "stable_candidates_all_prototype_seeds": metrics.get("candidates_stable_across_all_seeds"),
                "prototype_budget_proxy": metrics.get("budget"),
            },
            "note": "Dashboard values are read from existing reproducibility records and prototype outputs; they are not final thesis results.",
        }

    def baseline_rows(self, limit: int | None) -> dict[str, Any]:
        return self._table("a11_baseline_optimization_comparison.csv", limit, "A11 baseline comparison is prototype evidence, not a final model.")

    def pareto_rows(self, limit: int | None) -> dict[str, Any]:
        return self._table("a12_pareto_solutions.csv", limit, "A12 Pareto rows are TİK1 prototype evidence, not final optimisation results.")

    def seed_diagnostics(self, limit: int | None) -> dict[str, Any]:
        return self._table("a12_hypervolume_by_seed.csv", limit, "Three prototype seeds are catalogued; final evidence requires broader validation.")

    def candidate_stability(self, limit: int | None) -> dict[str, Any]:
        rows = self._read_csv("a12_candidate_stability.csv", self.validate_limit(limit))
        return {
            "rows": rows,
            "returned": len(rows),
            "note": "Stability is calculated from prototype seeds only and is not a final recommendation.",
        }

    def planning_screen(self, limit: int | None) -> dict[str, Any]:
        rows = self._read_csv("a12c_planning_screen_audit.csv", self.validate_limit(limit))
        counts = Counter(row.get("screen_class", "unknown") for row in rows)
        return {
            "rows": rows,
            "returned": len(rows),
            "screen_class_counts_in_returned_rows": dict(sorted(counts.items())),
            "note": "This is a preliminary planning screen, not a legal or parcel-level approval.",
        }

    def reproducibility(self, limit: int | None) -> dict[str, Any]:
        bounded = self.validate_limit(limit)
        if not self.logs.is_dir():
            return {"logs": [], "returned": 0}
        records: list[dict[str, Any]] = []
        for path in sorted(self.logs.glob("paper01_*.json"))[:bounded]:
            payload = self._read_log(path.name)
            if payload is None:
                continue
            summary = payload.get("summary", {})
            records.append({
                "id": path.stem,
                "step": payload.get("step"),
                "title": payload.get("title"),
                "started_utc": payload.get("started_utc"),
                "finished_utc": payload.get("finished_utc"),
                "checks": {key: summary.get(key) for key in ("n_checks", "n_pass", "n_warn", "n_fail")},
            })
        return {"logs": records, "returned": len(records), "note": "Reproducibility logs record previous pipeline executions; they do not certify final thesis results."}

    def _table(self, filename: str, limit: int | None, note: str) -> dict[str, Any]:
        rows = self._read_csv(filename, self.validate_limit(limit))
        return {"rows": rows, "returned": len(rows), "note": note}

    def _read_csv(self, filename: str, limit: int) -> list[dict[str, str]]:
        path = self._safe_child(self.tables, filename, ".csv")
        if not path.is_file() or path.stat().st_size > MAX_CSV_BYTES:
            return []
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return [row for _, row in zip(range(limit), csv.DictReader(handle))]

    def _read_log(self, filename: str) -> dict[str, Any] | None:
        path = self._safe_child(self.logs, filename, ".json")
        if not path.is_file() or path.stat().st_size > MAX_CSV_BYTES:
            return None
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None

    @staticmethod
    def _safe_child(root: Path, filename: str, suffix: str) -> Path:
        # Calls are fixed allow-list names, but keep this guard for future extensions.
        if Path(filename).name != filename or not filename.endswith(suffix):
            raise ValueError("Unsafe dashboard file name.")
        path = (root / filename).resolve()
        if root not in path.parents:
            raise ValueError("Unsafe dashboard path.")
        return path
