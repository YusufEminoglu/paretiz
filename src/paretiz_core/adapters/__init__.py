"""Input adapters.  Every adapter returns a validated ProblemInstance via
:func:`paretiz_core.contract.build_instance`; nothing downstream knows which
adapter produced the instance.

* ``paper01`` -- current Paper-01 interim inputs (network OD re-routed, see module).
* ``v2``      -- data contract v2 (A2, 2026-11-12): node level (default) or exact building level.
"""

from __future__ import annotations

from pathlib import Path


def load_instance(source: str, **kwargs):
    if source == "paper01":
        from .paper01 import Paper01Config, build_paper01_instance

        cfg = kwargs.pop("config", None) or Paper01Config(**kwargs)
        return build_paper01_instance(cfg)
    if source == "v2":
        from .v2 import V2Config, build_v2_instance

        cfg = kwargs.pop("config", None) or V2Config(**kwargs)
        return build_v2_instance(cfg)
    raise ValueError(f"unknown input source {source!r}")


def available_sources(root: Path | None = None) -> dict:
    from .paper01 import data_dir, data_root

    root = data_root(root)
    return {
        "paper01": data_dir(root).is_dir(),
        "v2": (root / "03_data_repository" / "02_interim" / "thesis_final" / "tf_od_node_facility.parquet").is_file()
        and (root / "03_data_repository" / "manifests" / "thesis_final_inputs.json").is_file(),
    }
