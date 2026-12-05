"""Process hygiene for long runs on shared machines.

``configure_runtime()`` is called at the start of every long-running entry point and in every
worker: it caps BLAS/OpenMP threads, applies the machine's compute policy
(a JSON file named by ``PARETIZ_COMPUTE_POLICY``: priority class, CPU affinity, cache budget;
built-in conservative defaults when unset) and exports the
RAM-guard thresholds that NSGA-II workers check between generations (``ram_guard``).
"""

from __future__ import annotations

import json
import os
import platform
import time
from pathlib import Path

THREAD_CAP = 4
_THREAD_VARS = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")
POLICY_ENV = "PARETIZ_COMPUTE_POLICY"
POLICY_FILE = Path(os.environ.get(POLICY_ENV) or Path(__file__).resolve().parent / "compute_policy.json")


def machine_policy() -> dict:
    try:
        cfg = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"priority": "below_normal", "affinity": None, "workers": 2, "max_workers": 4,
                "pause_below_free_gb": 2.0, "resume_above_free_gb": 3.0, "max_chain_rss_gb": 1e9,
                "cache_mb_per_process": 512, "remote_steps": [], "host": platform.node()}
    pol = dict(cfg["machines"].get(platform.node()) or (cfg.get("by_system") or {}).get(platform.system()) or cfg["default"])
    pol["host"] = platform.node()
    mode = os.environ.get("PARETIZ_MODE")   # Ek O: a standalone job (seedrun, baselines) can be launched in a fixed mode
    if mode and (pol.get("modes") or {}).get(mode):
        pol = dict(pol) | dict(pol["modes"][mode])
        pol["mode"] = mode
    return pol


def configure_runtime(threads: int = THREAD_CAP, low_priority: bool = True) -> dict:
    threads = max(1, min(int(threads), THREAD_CAP))
    for var in _THREAD_VARS:
        os.environ[var] = str(threads)
    pol = machine_policy()
    os.environ.setdefault("PARETIZ_CACHE_MB", str(pol.get("cache_mb_per_process", 512)))
    os.environ["PARETIZ_PAUSE_BELOW_GB"] = str(pol.get("pause_below_free_gb", 0))
    os.environ["PARETIZ_RESUME_ABOVE_GB"] = str(pol.get("resume_above_free_gb", 0))
    os.environ["PARETIZ_MAX_CHAIN_RSS_GB"] = str(pol.get("max_chain_rss_gb", 1e9))
    priority, affinity = "unchanged", "unchanged"
    if low_priority:
        try:
            import psutil

            proc = psutil.Process()
            if hasattr(psutil, "IDLE_PRIORITY_CLASS"):
                cls = {"idle": getattr(psutil, "IDLE_PRIORITY_CLASS", None),
                       "below_normal": psutil.BELOW_NORMAL_PRIORITY_CLASS}[pol.get("priority", "below_normal")]
                proc.nice(cls)
                priority = pol.get("priority", "below_normal")
            else:  # POSIX
                proc.nice(19 if pol.get("priority") == "idle" else int(pol.get("nice", 10)))
                priority = "nice"
            if pol.get("affinity") is not None and hasattr(proc, "cpu_affinity"):   # macOS has no affinity API
                aff = resolve_affinity(pol.get("affinity"))
                proc.cpu_affinity(aff)
                affinity = aff
        except Exception as exc:  # pragma: no cover - platform specific
            priority = f"failed:{exc!r}"
    return {"threads": threads, "priority": priority, "affinity": affinity, "host": pol.get("host")}


def _chain_rss_gb() -> float:
    """RSS of this process' parent tree (the chain main process and all its workers)."""
    try:
        import psutil
        me = psutil.Process()
        root = me.parent() or me
        procs = [root] + root.children(recursive=True)
        return sum(p.memory_info().rss for p in procs if p.is_running()) / 1024 ** 3
    except Exception:
        return 0.0


def resolve_affinity(aff):
    n = os.cpu_count() or 1
    if aff in (None, "all"):
        return list(range(n))
    if aff == "all_but_one":
        return list(range(1, n)) if n > 1 else [0]
    return [c for c in aff if c < n] or list(range(n))


def mode_policy(pol: dict, mode: str) -> dict:
    """Effective settings for a dynamic mode (free/game); machines without modes use the static fields."""
    return dict(pol) | dict((pol.get("modes") or {}).get(mode, {}))


def game_running(pol: dict) -> bool:
    name = (pol.get("game_process") or "").lower()
    if not name:
        return False
    import psutil
    for p in psutil.process_iter(["name"]):
        if (p.info.get("name") or "").lower() == name:
            return True
    return False


def apply_to_tree(eff: dict):
    """Set priority class and CPU affinity of this process and all its children."""
    import psutil
    if hasattr(psutil, "IDLE_PRIORITY_CLASS"):
        cls = {"idle": psutil.IDLE_PRIORITY_CLASS, "below_normal": psutil.BELOW_NORMAL_PRIORITY_CLASS}.get(eff.get("priority"))
    else:   # POSIX (macOS): nice value
        cls = 19 if eff.get("priority") == "idle" else int(eff.get("nice", 10))
    aff = resolve_affinity(eff.get("affinity")) if eff.get("affinity") is not None else None
    me = psutil.Process()
    for p in [me] + me.children(recursive=True):
        try:
            if cls is not None:
                p.nice(cls)
            if aff is not None and hasattr(p, "cpu_affinity"):
                p.cpu_affinity(aff)
        except Exception:
            pass


def read_state() -> dict:
    f = os.environ.get("PARETIZ_POLICY_STATE")
    if not f:
        return {}
    try:
        return json.loads(Path(f).read_text(encoding="utf-8"))
    except Exception:
        return {}


def ram_guard(log=None) -> tuple[float, bool]:
    """Block while free RAM is below the pause threshold; resume once above the resume threshold.
    Returns (seconds waited, chain RSS above its cap).  The caller frees its caches when over the cap
    (waiting would not release memory).  Thresholds come from the machine policy (Ek F)."""
    if os.environ.get("PARETIZ_RAM_GUARD") == "0":   # tests: never block on the host's live policy
        return 0.0, False
    try:
        import psutil
    except Exception:
        return 0.0, False
    def thresholds():
        st = read_state()        # dynamic mode written by the chain parent every poll (Ek F)
        return (float(st.get("pause_below_free_gb", os.environ.get("PARETIZ_PAUSE_BELOW_GB", "0")) or 0),
                float(st.get("resume_above_free_gb", os.environ.get("PARETIZ_RESUME_ABOVE_GB", "0")) or 0),
                float(st.get("max_chain_rss_gb", os.environ.get("PARETIZ_MAX_CHAIN_RSS_GB", "1e9")) or 1e9),
                False)   # no CPU-% throttling (Ek F final policy): RAM guards + OS priority only
    free = lambda: psutil.virtual_memory().available / 1024 ** 3
    t0 = time.time()
    pause, resume, cap, cpu_pause = thresholds()
    if free() < pause or cpu_pause:
        while True:
            pause, resume, cap, cpu_pause = thresholds()
            if free() >= max(resume, pause) and not cpu_pause:
                break
            if log:
                log(f"ram_guard: paused (free RAM {free():.1f} GB, cpu_pause={cpu_pause})")
            time.sleep(15)
    return time.time() - t0, _chain_rss_gb() > cap
