"""3B Pareto Cephesi / 3D Pareto Front (``engine.ext_front3d``).

Compact, read-only views of a published front for the three.js viewer:

* the four objective columns (U, C, R, Q) with units and senses from the run contract,
  n_create / n_upgrade and served persons per solution,
* which solutions contain a given candidate (membership),
* the candidate list of one solution (for the ``portfolio`` event),
* the other mode's base front cross-evaluated in this mode's objective space, read
  from the robustness engine's dual-role arrays.

Served persons are read from the native run contract (``pareto_solutions[].served``),
the same field :mod:`engine.ext_budget` reads. Only for solutions without that field
they fall back to total demand − ``assignment_summary.unserved_demand``, where the total
is read from the first solution's published allocation (served + unserved); demand
conservation is a contract constraint. A failed total read is not cached, so a later
request retries it. If neither source is available, served persons stay ``None`` ("Veri yok").
Nothing is optimised, ranked or re-solved.
"""

from __future__ import annotations

import json
import math
import threading
from typing import Any, Callable

KEYS = ("U", "C", "R", "Q")
DIGITS = {"U": 1, "C": 3, "R": 4, "Q": 1}


class Front3DNotFound(LookupError):
    """Unknown run or solution (HTTP 404)."""


def _mode(run_id: str) -> str | None:
    low = run_id.lower()
    if "afet" in low:
        return "afet"
    if "gundelik" in low or "daily" in low:
        return "gundelik"
    return None


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _round(values: list[float | None], digits: int) -> list[float | None]:
    return [None if v is None else round(v, digits) for v in values]


class Front3DData:
    def __init__(self, final_runs: Any, explorer: Callable[[], Any], robust: Callable[[], Any]):
        self.final_runs = final_runs
        self.explorer = explorer
        self.robust = robust
        self._fronts: dict[tuple[str, str], dict[str, Any]] = {}
        self._lock = threading.RLock()

    def _run(self, run_id: str) -> Any:
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id gerekli.")
        try:
            return self.final_runs.get(run_id)
        except Exception as exc:  # noqa: BLE001 - FinalRunNotFound and friends
            if exc.__class__.__name__ == "FinalRunNotFound":
                raise Front3DNotFound("Yayımlanmış böyle bir nihai koşu yok.") from exc
            raise

    def _total_demand(self, run: Any, first_id: str) -> float | None:
        try:
            alloc = self.explorer().portfolio(run, first_id).get("allocation") or {}
            served, unserved = _num(alloc.get("served_demand")), _num(alloc.get("unserved_demand"))
            return None if served is None or unserved is None else served + unserved
        except Exception:  # noqa: BLE001 - served persons then print Veri yok
            return None

    def _native_served(self, run: Any) -> dict[str, float]:
        """``served`` per solution from the native contract (``pareto_solutions``); {} when unreadable."""
        try:
            path = self.final_runs.published_dir / run.entry["contract_path"]
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (AttributeError, KeyError, TypeError, OSError, ValueError):
            return {}
        out: dict[str, float] = {}
        if isinstance(raw, dict):
            for sol in raw.get("pareto_solutions") or []:
                if isinstance(sol, dict):
                    v = _num(sol.get("served"))
                    if v is not None:
                        out[str(sol.get("solution_id"))] = v
        return out

    def _front(self, run_id: str) -> dict[str, Any]:
        run = self._run(run_id)
        key = (run_id, str(run.entry.get("contract_sha256") or ""))
        with self._lock:
            if key in self._fronts:
                return self._fronts[key]
        sols = (run.contract.get("pareto_front") or {}).get("solutions") or []
        if not sols:
            raise ValueError("Koşunun cephesi boş.")
        objs = {o.get("key"): o for o in run.contract.get("objectives") or []}
        ids, cols = [], {k: [] for k in KEYS}
        nc, nu, unserved, feasible, members = [], [], [], [], []
        for s in sols:
            ids.append(str(s.get("solution_id")))
            ov = s.get("objective_values") or {}
            for k in KEYS:
                cols[k].append(_num(ov.get(k)))
            sel = s.get("selected_interventions") or []
            members.append([str(i.get("candidate_id")) for i in sel])
            nc.append(sum(1 for i in sel if i.get("kind") == "create"))
            nu.append(sum(1 for i in sel if i.get("kind") == "upgrade"))
            unserved.append(_num((s.get("assignment_summary") or {}).get("unserved_demand")))
            feasible.append(bool(s.get("feasible", True)))
        native = self._native_served(run)
        # total demand: served + unserved of a solution that has both in the contract
        total = next((native[sid] + u for sid, u in zip(ids, unserved) if sid in native and u is not None), None)
        if total is None and (not native or any(sid not in native for sid in ids)):
            total = self._total_demand(run, ids[0])
        served: list[float | None] = []
        for sid, u in zip(ids, unserved):
            if sid in native:
                served.append(round(native[sid], 1))
            elif total is not None and u is not None:
                served.append(round(total - u, 1))
            else:
                served.append(None)
        incomplete = any(v is None for v in served)
        index: dict[str, list[int]] = {}
        for i, m in enumerate(members):
            for cid in m:
                index.setdefault(cid, []).append(i)
        meta = []
        for k in KEYS:
            o = objs.get(k) or {}
            vals = [v for v in cols[k] if v is not None]
            meta.append({"key": k, "name": o.get("name"), "unit": o.get("unit"), "definition": o.get("definition"),
                         "sense": "min" if str(o.get("direction", "minimize")).startswith("min") else "max",
                         "alpha": o.get("alpha"),
                         "min": min(vals) if vals else None, "max": max(vals) if vals else None})
        out = {"run_id": run_id, "mode": _mode(run_id), "title": run.contract.get("title"), "n": len(ids),
               "objectives": meta, "ids": ids, "values": {k: _round(cols[k], DIGITS[k]) for k in KEYS},
               "n_create": nc, "n_upgrade": nu, "served": served, "feasible": feasible,
               "total_demand": None if total is None else round(total, 1),
               "served_source": "native_contract" if native else "total_minus_unserved",
               "_members": members, "_index": index}
        if incomplete and total is None:
            return out  # a failed total-demand read is retried on the next request, never cached
        with self._lock:
            self._fronts[key] = out
            while len(self._fronts) > 4:
                self._fronts.pop(next(iter(self._fronts)))
        return out

    def front(self, run_id: str) -> dict[str, Any]:
        f = self._front(run_id)
        return {k: v for k, v in f.items() if not k.startswith("_")}

    def membership(self, run_id: str, candidate_id: str) -> dict[str, Any]:
        f = self._front(run_id)
        cid = str(candidate_id or "").strip().upper()
        if not cid:
            raise ValueError("candidate_id gerekli.")
        idx = f["_index"].get(cid, [])
        return {"run_id": run_id, "candidate_id": cid, "indices": idx, "n": len(idx),
                "share": round(len(idx) / f["n"], 4) if f["n"] else None}

    def portfolio(self, run_id: str, solution_id: str) -> dict[str, Any]:
        f = self._front(run_id)
        sid = str(solution_id or "").strip()
        try:
            i = f["ids"].index(sid)
        except ValueError as exc:
            raise Front3DNotFound("Bu cephede böyle bir çözüm yok.") from exc
        return {"run_id": run_id, "solution_id": sid, "index": i, "candidate_ids": list(f["_members"][i]),
                "values": {k: f["values"][k][i] for k in KEYS}, "n_create": f["n_create"][i], "n_upgrade": f["n_upgrade"][i],
                "served": f["served"][i]}

    def cross(self, run_id: str) -> dict[str, Any]:
        """The other mode's base front evaluated in this run's objective space (dual-role arrays)."""
        mode = _mode(run_id)
        self._run(run_id)
        if mode not in ("gundelik", "afet"):
            return {"run_id": run_id, "available": False, "reason": "mode"}
        dual = self.robust().dual_role()
        other = "afet" if mode == "gundelik" else "gundelik"
        block = dual.get(f"{other}_base") or {}
        vals = block.get("other") or {}
        if not vals or not all(k in vals for k in KEYS):
            return {"run_id": run_id, "available": False, "reason": "missing"}
        n = len(vals["U"])
        return {"run_id": run_id, "available": True, "source_mode": other,
                "source_run_id": dual.get(f"{other}_base_run_id"), "evaluated_in": mode, "n": n,
                "ids": block.get("solution_id") or [],
                "values": {k: _round([_num(v) for v in vals[k]], DIGITS[k]) for k in KEYS},
                "within_budget": block.get("within_other_budget")}

