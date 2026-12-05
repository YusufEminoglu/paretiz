"""Spatial-tool extensions.

Every module in this package that defines ``register(app, ctx)`` is loaded by
``create_app`` before the ``/api/*`` 404 catch-all. Extensions own their routes
under ``/api/v1/ext/<name>/...``; ``ctx`` carries the shared read-only data
adapters (``spatial``, ``paper_intelligence``, ``final_runs``), the ETag cache
and the provenance helpers. Extension results are never thesis results: every
computed payload carries a provenance block with ``status="exploratory"``.
"""
from __future__ import annotations

import importlib
import logging
import pkgutil
from typing import Any

log = logging.getLogger("paretiz.extensions")


def register_all(app: Any, ctx: Any) -> list[str]:
    loaded: list[str] = []
    failed: list[str] = []
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda item: item.name):
        if info.name.startswith("_"):
            continue
        try:
            module = importlib.import_module(f"{__name__}.{info.name}")
            register = getattr(module, "register", None)
            if callable(register):
                register(app, ctx)
                loaded.append(info.name)
        except Exception:  # noqa: BLE001 - one broken extension must not take down create_app
            log.exception("PARETİZ extension %s failed to load; skipped", info.name)
            failed.append(info.name)
    app.state.paretiz_extensions = loaded
    app.state.paretiz_extensions_failed = failed
    log.info("PARETİZ extensions: %s", ", ".join(loaded) or "none")
    return loaded
