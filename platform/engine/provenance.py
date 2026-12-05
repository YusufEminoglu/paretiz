"""Provenance block attached to every PARETİZ analysis result.

Pattern adopted from R-Yersis (``engines/provenance.py``): each result carries
its method, the engine module that computed it, the input datasets, the stated
assumptions and the data that is still pending. PARETİZ adds a ``status`` so
the UI can never present exploratory or pilot output as a thesis result:

* ``final_run``            – read from a published ``paretiz_core`` run; still
                             a thesis finding only if ``research_result_ready``
                             is true in that run's contract.
* ``pilot_not_final``      – bounded single-neighbourhood pilot of this platform.
* ``prototype_not_final``  – A11/A12 TİK1 prototype catalogue.
* ``exploratory``          – interactive what-if/diagnostic tools of this
                             platform's own engine. Never a thesis result.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

PROVENANCE_STATUSES = ("final_run", "pilot_not_final", "prototype_not_final", "exploratory")

STATUS_LABELS_TR = {
    "final_run": "Nihai koşu (paretiz_core)",
    "pilot_not_final": "Pilot · nihai değil",
    "prototype_not_final": "Prototip · nihai değil",
    "exploratory": "Keşifsel · tez sonucu değil",
}


def provenance(
    method: str,
    engine: str,
    inputs: list[str],
    *,
    status: str,
    references: list[dict[str, str]] | None = None,
    assumptions: list[str] | None = None,
    pending_data: list[str] | None = None,
    run_id: str | None = None,
    code_revision: str | None = None,
) -> dict[str, Any]:
    """Return a provenance block; refuses blocks without inputs or with an unknown status."""
    if not inputs:
        raise ValueError("provenance needs at least one input dataset or source")
    if status not in PROVENANCE_STATUSES:
        raise ValueError(f"unknown provenance status {status!r}")
    block: dict[str, Any] = {
        "method": method,
        "engine": engine,
        "inputs": list(inputs),
        "references": references or [],
        "assumptions": assumptions or [],
        "pending_data": pending_data or [],
        "status": status,
        "status_label": STATUS_LABELS_TR[status],
        "thesis_result": False,
        "computed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if run_id:
        block["run_id"] = run_id
    if code_revision:
        block["code_revision"] = code_revision
    return block
