"""Background warm-up of the shared analysis inputs after the server starts.

The first request of several tools (cockpit, dossier, phasing, whatif, disrupt, standards) otherwise
pays for loading the walking OD matrix, the pedestrian graph and the published contracts (≈15–20 s).
This module is named ``zz_`` so it registers after every other extension and finds their shared
``app.state`` instances. It only reads data; nothing is optimised or written. Set
``PARETIZ_WARMUP=0`` to switch it off. Test clients that do not run startup events never trigger it.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

log = logging.getLogger("paretiz.warmup")

# (label, app.state attribute, callable on the instance)
STEPS: tuple[tuple[str, str, Any], ...] = (
    ("sites", "ext_sites", lambda d: d.warm()),
    ("whatif", "ext_whatif", lambda d: d.warm()),
    ("disrupt", "ext_disrupt", lambda d: d.warm()),
    ("standards", "ext_standards", lambda d: d.warm()),
    ("robust_gundelik", "ext_robust", lambda d: d.matrix(mode="gundelik", threshold=0.5)),
    ("robust_afet", "ext_robust", lambda d: d.matrix(mode="afet", threshold=0.5)),
    # 3B Alan Görünümü, Gölge ve Güneş, Serin Yürüyüş and Müdahale Föyleri share these layers (site3d first call ≈3.3 s cold)
    ("shade_layers", "ext_shade", lambda d: (d._buildings(), d.parks(), d.candidates())),
    ("roads", "ext_sheets", lambda d: d.roads()),
    # Kanıt Gezgini reads and checks all published contracts once (≈5 s cold); Uygulanabilirlik loads tf_candidates (≈1.9 s)
    ("evidence", "ext_evidence", lambda d: d.matrix()),
    ("feasible", "ext_feasible", lambda d: d.candidates()),
)

# Extensions whose warm() returns at once and loads in its own thread; the warm-up waits for them so that
# "finished" means the shared inputs are in memory.
THREADED: tuple[str, ...] = ("ext_sites", "ext_whatif", "ext_disrupt", "ext_standards")
JOIN_TIMEOUT_S = 600.0


def register(app: Any, ctx: Any) -> None:
    state: dict[str, Any] = {"enabled": os.environ.get("PARETIZ_WARMUP", "1") != "0", "started": None,
                             "finished": None, "steps": {}}
    app.state.ext_warmup = state

    def run() -> None:
        time.sleep(3.0)  # let the first page load finish before the heavy reads
        state["started"] = time.time()
        for label, attr, call in STEPS:
            inst = getattr(app.state, attr, None)
            if inst is None:
                state["steps"][label] = "absent"
                continue
            t0 = time.perf_counter()
            try:
                call(inst)
                state["steps"][label] = f"ok {time.perf_counter() - t0:.1f}s"
            except Exception as exc:  # noqa: BLE001 - a failed warm-up only means a slower first request
                state["steps"][label] = f"failed: {exc}"
                log.warning("warm-up step %s failed: %s", label, exc)
        t0 = time.perf_counter()
        try:
            for attr in THREADED:
                worker = getattr(getattr(app.state, attr, None), "_warm_thread", None)
                if isinstance(worker, threading.Thread) and worker.is_alive():
                    worker.join(JOIN_TIMEOUT_S)
            state["steps"]["background_loads"] = f"ok {time.perf_counter() - t0:.1f}s"
        except Exception as exc:  # noqa: BLE001 - waiting is best effort
            state["steps"]["background_loads"] = f"failed: {exc}"
        state["finished"] = time.time()
        log.info("PARETİZ warm-up done: %s", state["steps"])

    def start() -> None:
        if state["enabled"]:
            threading.Thread(target=run, name="paretiz-warmup", daemon=True).start()

    # Recent FastAPI versions have no add_event_handler; wrap the router's lifespan instead.
    from contextlib import asynccontextmanager

    inner = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(a: Any):  # type: ignore[no-untyped-def]
        start()
        async with inner(a) as maybe_state:
            yield maybe_state

    app.router.lifespan_context = lifespan

    @app.get("/api/v1/ext/warmup/status")
    def warmup_status() -> dict[str, Any]:
        return {**state, "provenance": ctx.provenance(method="background warm-up of shared inputs",
                                                       engine="api.extensions.zz_warmup", inputs=["shared extension inputs"],
                                                       status="exploratory", assumptions=[])}
