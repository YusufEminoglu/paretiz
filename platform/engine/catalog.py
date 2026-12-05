"""Read-only catalogue of thesis analysis outputs."""

from __future__ import annotations

from pathlib import Path


PROTOTYPE_PREFIXES = {
    "a11_": "TİK1 baseline / greedy prototype; not a final capacity-constrained thesis model.",
    "a12_": "TİK1 NSGA-II prototype; not final: uses provisional evaluation and limited seeds.",
    "a12c_": "Planning-screen audit of prototype outputs; not a final legal determination.",
}


class OutputCatalog:
    def __init__(self, thesis_root: Path):
        self.thesis_root = thesis_root.resolve()
        self.outputs_root = (self.thesis_root / "06_analysis_outputs").resolve()

    def list(self) -> list[dict[str, object]]:
        if not self.outputs_root.is_dir():
            return []
        records: list[dict[str, object]] = []
        for path in sorted(self.outputs_root.rglob("*")):
            if not path.is_file() or path.name == ".gitkeep":
                continue
            resolved = path.resolve()
            if self.outputs_root not in resolved.parents:
                continue
            status, note = self._status_for(path.name)
            records.append({
                "id": path.relative_to(self.outputs_root).as_posix(),
                "kind": path.suffix.removeprefix(".") or "file",
                "bytes": path.stat().st_size,
                "status": status,
                "scientific_note": note,
            })
        return records

    def summary(self) -> dict[str, object]:
        records = self.list()
        statuses: dict[str, int] = {}
        for record in records:
            status = str(record["status"])
            statuses[status] = statuses.get(status, 0) + 1
        return {"output_count": len(records), "by_status": statuses, "read_only": True}

    @staticmethod
    def _status_for(filename: str) -> tuple[str, str]:
        for prefix, note in PROTOTYPE_PREFIXES.items():
            if filename.lower().startswith(prefix):
                return "prototype_not_final", note
        return "existing_analysis_output", "Existing thesis output; verify method and data version before using as evidence."
