"""Decision Room ("Karar Odası") — post-hoc navigation over a published Pareto front.

Read-only and interpretable. Nothing here generates, optimises or re-evaluates a
solution: every function selects among the nondominated solutions that a
published ``paretiz_core`` run already contains, and every result is a
selection aid that leaves the choice to the user.

* Normalisation: each objective is scaled to [0, 1] over the front itself
  (ideal = best value on the front, nadir = worst value on the front),
  sense-aware, so 0 is always the ideal end.
* Reference-point navigation: Wierzbicki's augmented achievement scalarising
  function (ASF) with unit weights in the normalised space, rho = 1e-6.
  The returned solution is "the solution closest to the aspiration levels",
  never a "best" solution.
* Bounds filter (Pareto-race style), k-NN trade-offs in real units, stakeholder
  profiles with a consensus set, Monte Carlo weight robustness (Dirichlet) and a
  local append-only decision log with a SHA-256 hash chain.

Missing objective values stay ``None`` ("Veri yok"); such solutions are excluded
from the navigation arrays and counted, never zero-filled. Pure numpy,
deterministic for a fixed seed.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from uuid import uuid4

import numpy as np

RHO = 1e-6
MC_DRAWS = 2000
MC_SEED = 20261205
MC_ALPHAS = (1.0, 5.0, 20.0)
MC_TOPK = 10
MC_LIST = 20
MC_MAX_TRIES = 200_000
MAX_PROFILES = 5
MAX_NOTE = 2000
MAX_AUTHOR = 80
MAX_NAME = 60
LOG_SCHEMA = "paretiz.decision_log/1"
LOG_ENV = "PARETIZ_DECISION_LOG"
REPLACE_RETRIES = 8
SEED_MAX = 2 ** 63


class DecideError(ValueError):
    """Bad user input (mapped to HTTP 422)."""


class SolutionNotFound(LookupError):
    """Unknown solution id on this front (mapped to HTTP 404)."""


class LogIntegrityError(RuntimeError):
    """The decision log file cannot be read or its chain is broken on load."""


# --------------------------------------------------------------------------- front
def _sense(direction: Any) -> int:
    """+1 for minimisation, -1 for maximisation (read from the contract, never assumed)."""
    text = str(direction or "").strip().lower()
    if text in {"min", "minimize", "minimise", "minimization", "minimisation"}:
        return 1
    if text in {"max", "maximize", "maximise", "maximization", "maximisation"}:
        return -1
    raise DecideError(f"unknown objective sense {direction!r}")


def _finite(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _clean(value: float) -> float | None:
    return float(value) if math.isfinite(float(value)) else None


@dataclass
class Front:
    """Numeric view of one published front (only complete solutions)."""

    run_id: str
    keys: list[str]
    names: list[str]
    units: list[str]
    definitions: list[str]
    senses: np.ndarray            # (m,) +1 min / -1 max
    values: np.ndarray            # (n, m) real units
    ids: list[str]
    candidate_ids: list[list[str]]
    n_create: np.ndarray
    n_upgrade: np.ndarray
    feasible: np.ndarray
    excluded: list[str] = field(default_factory=list)
    ideal: np.ndarray = field(init=False)
    nadir: np.ndarray = field(init=False)
    span: np.ndarray = field(init=False)
    norm: np.ndarray = field(init=False)
    index: dict[str, int] = field(init=False)

    def __post_init__(self) -> None:
        if self.values.ndim != 2 or self.values.shape[0] == 0:
            raise DecideError("front is empty")
        best = np.where(self.senses > 0, self.values.min(axis=0), self.values.max(axis=0))
        worst = np.where(self.senses > 0, self.values.max(axis=0), self.values.min(axis=0))
        self.ideal, self.nadir = best, worst
        self.span = worst - best  # signed: positive for min, negative for max
        self.norm = self.normalise(self.values)
        self.index = {sid: i for i, sid in enumerate(self.ids)}

    @property
    def n(self) -> int:
        return int(self.values.shape[0])

    @property
    def m(self) -> int:
        return len(self.keys)

    def normalise(self, values: np.ndarray) -> np.ndarray:
        """0 = ideal, 1 = nadir; degenerate objectives (zero span) map to 0."""
        values = np.asarray(values, dtype=float)
        safe = np.where(self.span == 0, 1.0, self.span)
        out = (values - self.ideal) / safe
        return np.where(self.span == 0, 0.0, out)

    def meets(self, j: int, values: Any, target: float) -> np.ndarray:
        """Sense-aware f <= a (min) or f >= a (max) for objective j, with a tiny relative tolerance."""
        values = np.asarray(values, dtype=float)
        return (values - target) * self.senses[j] <= 1e-12 * max(1.0, abs(target))

    def key_index(self, key: str) -> int:
        try:
            return self.keys.index(key)
        except ValueError as exc:
            raise DecideError(f"unknown objective id {key!r}; expected one of {', '.join(self.keys)}") from exc

    def position(self, sid: str) -> int:
        if sid not in self.index:
            raise SolutionNotFound(sid)
        return self.index[sid]

    def record(self, i: int) -> dict[str, Any]:
        return {
            "solution_id": self.ids[i],
            "objectives": {k: _clean(self.values[i, j]) for j, k in enumerate(self.keys)},
            "normalised": {k: _clean(self.norm[i, j]) for j, k in enumerate(self.keys)},
            "n_create": int(self.n_create[i]),
            "n_upgrade": int(self.n_upgrade[i]),
            "n_interventions": len(self.candidate_ids[i]),
            "feasible": bool(self.feasible[i]),
        }

    def objectives_meta(self) -> list[dict[str, Any]]:
        out = []
        for j, key in enumerate(self.keys):
            col = self.values[:, j]
            out.append({
                "id": key, "name": self.names[j], "unit": self.units[j], "definition": self.definitions[j],
                "sense": "min" if self.senses[j] > 0 else "max",
                "ideal": _clean(self.ideal[j]), "nadir": _clean(self.nadir[j]),
                "min": _clean(col.min()), "max": _clean(col.max()),
                "quantiles": {q: _clean(np.quantile(col, float(q) / 100.0)) for q in ("10", "25", "50", "75", "90")},
            })
        return out


def front_from_contract(contract: dict[str, Any], run_id: str) -> Front:
    """Build the numeric front from a normalised ``paretiz.final_run/1`` contract."""
    objectives = contract.get("objectives") or []
    if not objectives:
        raise DecideError("contract has no objectives")
    keys, names, units, defs, senses = [], [], [], [], []
    for obj in objectives:
        key = obj.get("key", obj.get("id"))
        keys.append(str(key))
        names.append(str(obj.get("name", key)))
        units.append(str(obj.get("unit", "")))
        defs.append(str(obj.get("definition", obj.get("name", ""))))
        senses.append(_sense(obj.get("direction", obj.get("sense"))))
    rows, ids, cands, ncre, nupg, feas, excluded = [], [], [], [], [], [], []
    for sol in (contract.get("pareto_front") or {}).get("solutions") or []:
        vals = sol.get("objective_values") or sol.get("objectives") or {}
        row = [_finite(vals.get(k)) for k in keys]
        sid = str(sol.get("solution_id"))
        if any(v is None for v in row):
            excluded.append(sid)
            continue
        inter = sol.get("selected_interventions")
        if inter is None:
            inter = [{"candidate_id": c, "kind": None} for c in sol.get("selected_candidate_ids") or []]
        ids.append(sid)
        rows.append(row)
        cands.append([str(i.get("candidate_id")) for i in inter])
        kinds = [str(i.get("kind") or "") for i in inter]
        ncre.append(sum(1 for k in kinds if k == "create"))
        nupg.append(sum(1 for k in kinds if k == "upgrade"))
        feas.append(bool(sol.get("feasible", True)))
    if not rows:
        raise DecideError("front has no solution with complete objective values")
    return Front(run_id=run_id, keys=keys, names=names, units=units, definitions=defs,
                 senses=np.array(senses, dtype=float), values=np.array(rows, dtype=float), ids=ids,
                 candidate_ids=cands, n_create=np.array(ncre, dtype=int), n_upgrade=np.array(nupg, dtype=int),
                 feasible=np.array(feas, dtype=bool), excluded=excluded)


class FrontCache:
    """Per-run cache keyed by (run_id, contract hash); fronts are ~3k × 4 so a few entries suffice."""

    def __init__(self, max_entries: int = 8):
        self._lock = threading.Lock()
        self._entries: dict[tuple[str, str], Front] = {}
        self._max = max_entries

    def get(self, run_id: str, digest: str, build: Any) -> Front:
        key = (run_id, digest)
        with self._lock:
            hit = self._entries.get(key)
        if hit is not None:
            return hit
        front = build()
        with self._lock:
            for old in [k for k in self._entries if k[0] == run_id]:
                del self._entries[old]
            while len(self._entries) >= self._max:
                del self._entries[next(iter(self._entries))]
            self._entries[key] = front
        return front

    def cached_runs(self) -> list[str]:
        with self._lock:
            return [k[0] for k in self._entries]


# --------------------------------------------------------------------------- input parsing
def _number(value: Any, what: str) -> float:
    if isinstance(value, bool) or value is None:
        raise DecideError(f"{what} must be a finite number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise DecideError(f"{what} must be a finite number") from exc
    if not math.isfinite(number):
        raise DecideError(f"{what} must be a finite number (NaN/inf refused)")
    return number


def parse_levels(front: Front, levels: Any, *, what: str = "aspirations", allow_empty: bool = False) -> dict[int, float]:
    if levels is None:
        levels = {}
    if not isinstance(levels, dict):
        raise DecideError(f"{what} must be an object {{objective id: value}}")
    out: dict[int, float] = {}
    for key, value in levels.items():
        if value is None:
            continue
        out[front.key_index(str(key))] = _number(value, f"{what}.{key}")
    if not out and not allow_empty:
        raise DecideError(f"{what} is empty")
    return out


def parse_bounds(front: Front, bounds: Any, *, allow_empty: bool = False) -> dict[int, tuple[float | None, float | None]]:
    if bounds is None:
        bounds = {}
    if not isinstance(bounds, dict):
        raise DecideError("bounds must be an object {objective id: {min, max}}")
    out: dict[int, tuple[float | None, float | None]] = {}
    for key, rng in bounds.items():
        j = front.key_index(str(key))
        if rng is None:
            continue
        if isinstance(rng, (list, tuple)) and len(rng) == 2:
            lo_raw, hi_raw = rng
        elif isinstance(rng, dict):
            unknown = set(rng) - {"min", "max"}
            if unknown:
                raise DecideError(f"bounds.{key}: unknown fields {sorted(unknown)}")
            lo_raw, hi_raw = rng.get("min"), rng.get("max")
        else:
            raise DecideError(f"bounds.{key} must be {{min, max}}")
        lo = None if lo_raw is None else _number(lo_raw, f"bounds.{key}.min")
        hi = None if hi_raw is None else _number(hi_raw, f"bounds.{key}.max")
        if lo is not None and hi is not None and lo > hi:
            raise DecideError(f"bounds.{key}: min > max")
        if lo is None and hi is None:
            continue
        out[j] = (lo, hi)
    if not out and not allow_empty:
        raise DecideError("bounds is empty")
    return out


def _bounds_mask(front: Front, bounds: dict[int, tuple[float | None, float | None]]) -> np.ndarray:
    mask = np.ones(front.n, dtype=bool)
    for j, (lo, hi) in bounds.items():
        col = front.values[:, j]
        tol = 1e-9 * max(1.0, float(np.abs(col).max()))
        if lo is not None:
            mask &= col >= lo - tol
        if hi is not None:
            mask &= col <= hi + tol
    return mask


def _aspiration_mask(front: Front, aspirations: dict[int, float]) -> np.ndarray:
    mask = np.ones(front.n, dtype=bool)
    for j, a in aspirations.items():
        mask &= front.meets(j, front.values[:, j], a)
    return mask


# --------------------------------------------------------------------------- 2. ASF navigation
def asf_values(front: Front, aspirations: dict[int, float], rho: float = RHO) -> tuple[np.ndarray, np.ndarray]:
    """Augmented ASF in the normalised space. Unspecified objectives take the nadir as aspiration."""
    za = np.ones(front.m)  # nadir in normalised space
    for j, a in aspirations.items():
        za[j] = 0.0 if front.span[j] == 0 else (a - front.ideal[j]) / front.span[j]
    diff = front.norm - za
    return diff.max(axis=1) + rho * diff.sum(axis=1), za


def navigate(front: Front, aspirations: dict[int, float], k: int = 5) -> dict[str, Any]:
    k = int(max(0, min(k, 25)))
    scores, za = asf_values(front, aspirations)
    order = np.lexsort((np.arange(front.n), scores))  # stable: ASF, then front order
    pick = int(order[0])
    asp_real = {front.keys[j]: a for j, a in aspirations.items()}

    def card(i: int) -> dict[str, Any]:
        rec = front.record(i)
        rec["asf"] = _clean(scores[i])
        rec["distance_to_aspiration"] = _clean(float(np.linalg.norm(front.norm[i] - za)))
        rec["aspirations_met"] = {front.keys[j]: bool(front.meets(j, front.values[i, j], a))
                                  for j, a in aspirations.items()}
        rec["gap"] = {front.keys[j]: _clean(front.values[i, j] - a) for j, a in aspirations.items()}
        return rec

    chosen = card(pick)
    chosen["candidate_ids"] = list(front.candidate_ids[pick])
    all_met = _aspiration_mask(front, aspirations)
    return {
        "run_id": front.run_id,
        "label_key": "decide.nav.closest",
        "solution": chosen,
        "alternatives": [card(int(i)) for i in order[1:1 + k]],
        "aspirations": asp_real,
        "aspirations_normalised": {front.keys[j]: _clean(za[j]) for j in aspirations},
        "unspecified_objectives": [front.keys[j] for j in range(front.m) if j not in aspirations],
        "all_met": bool(all(chosen["aspirations_met"].values())),
        "n_meeting_all": int(all_met.sum()),
        "rho": RHO,
    }


# --------------------------------------------------------------------------- 3. bounds
def bounds_filter(front: Front, bounds: dict[int, tuple[float | None, float | None]]) -> dict[str, Any]:
    mask = _bounds_mask(front, bounds)
    ids = [front.ids[i] for i in np.flatnonzero(mask)]
    return {
        "run_id": front.run_id,
        "n_total": front.n,
        "n_survivors": len(ids),
        "survivor_ids": ids,
        "bounds": {front.keys[j]: {"min": lo, "max": hi} for j, (lo, hi) in bounds.items()},
    }


# --------------------------------------------------------------------------- 4. trade-offs
def tradeoffs(front: Front, sid: str, k: int = 8) -> dict[str, Any]:
    i = front.position(sid)
    k = int(max(1, min(k, 30)))
    dist = np.linalg.norm(front.norm - front.norm[i], axis=1)
    dist[i] = np.inf
    order = np.lexsort((np.arange(front.n), dist))[:min(k, front.n - 1)]
    rows = []
    for nb in order:
        nb = int(nb)
        delta = front.values[nb] - front.values[i]
        improvement = -delta * front.senses  # >0: neighbour is better on that objective
        rates = []
        exchanges = []
        for a in range(front.m):
            for b in range(front.m):
                if a == b:
                    continue
                rate = _clean(delta[a] / delta[b]) if delta[b] != 0 else None
                rates.append({"num": front.keys[a], "den": front.keys[b], "value": rate})
                if improvement[a] > 0 and improvement[b] < 0:
                    exchanges.append({
                        "gain": front.keys[a], "give": front.keys[b],
                        "gain_amount": _clean(improvement[a]), "give_amount": _clean(-improvement[b]),
                        "rate": _clean(improvement[a] / -improvement[b]),
                        "gain_unit": front.units[a], "give_unit": front.units[b],
                    })
        rec = front.record(nb)
        rec.update({
            "distance": _clean(dist[nb]),
            "delta": {front.keys[j]: _clean(delta[j]) for j in range(front.m)},
            "improvement": {front.keys[j]: _clean(improvement[j]) for j in range(front.m)},
            "rates": rates,
            "exchanges": exchanges,
        })
        rows.append(rec)
    base = front.record(i)
    base["candidate_ids"] = list(front.candidate_ids[i])
    return {"run_id": front.run_id, "solution": base, "neighbours": rows, "k": len(rows),
            "units": dict(zip(front.keys, front.units))}


# --------------------------------------------------------------------------- 5. stakeholders
def group(front: Front, profiles: Any, list_cap: int = 200) -> dict[str, Any]:
    if not isinstance(profiles, list) or not profiles:
        raise DecideError("profiles must be a non-empty list")
    if len(profiles) > MAX_PROFILES:
        raise DecideError(f"at most {MAX_PROFILES} profiles")
    names: list[str] = []
    masks = []
    parsed = []
    for p_index, prof in enumerate(profiles):
        if not isinstance(prof, dict):
            raise DecideError(f"profiles[{p_index}] must be an object")
        name = str(prof.get("name") or f"P{p_index + 1}").strip()[:MAX_NAME] or f"P{p_index + 1}"
        if name in names:
            raise DecideError(f"duplicate profile name {name!r}")
        asp = parse_levels(front, prof.get("aspirations"), what=f"profiles[{p_index}].aspirations", allow_empty=True)
        bnd = parse_bounds(front, prof.get("bounds"), allow_empty=True)
        if not asp and not bnd:
            raise DecideError(f"profile {name!r} has neither aspirations nor bounds")
        mask = _bounds_mask(front, bnd) & _aspiration_mask(front, asp)
        names.append(name)
        masks.append(mask)
        parsed.append((asp, bnd))
    stack = np.vstack(masks)
    counts = stack.sum(axis=0)
    consensus = np.flatnonzero(counts == len(masks))
    max_count = int(counts.max())
    out_profiles = []
    for name, mask, (asp, bnd) in zip(names, masks, parsed):
        idx = np.flatnonzero(mask)
        out_profiles.append({
            "name": name, "n_acceptable": int(idx.size), "acceptable_ids": [front.ids[i] for i in idx[:list_cap]],
            "truncated": bool(idx.size > list_cap),
            "aspirations": {front.keys[j]: a for j, a in asp.items()},
            "bounds": {front.keys[j]: {"min": lo, "max": hi} for j, (lo, hi) in bnd.items()},
        })
    if consensus.size:
        top_idx = consensus
    else:
        top_idx = np.flatnonzero(counts == max_count) if max_count > 0 else np.array([], dtype=int)

    def short(i: int) -> dict[str, Any]:
        rec = front.record(int(i))
        rec["accepted_by"] = [names[p] for p in range(len(names)) if stack[p, i]]
        rec["n_accepting"] = int(counts[i])
        return rec

    return {
        "run_id": front.run_id,
        "profiles": out_profiles,
        "n_profiles": len(names),
        "consensus_empty": not bool(consensus.size),
        "consensus_ids": [front.ids[i] for i in consensus],
        "n_consensus": int(consensus.size),
        "max_acceptance": max_count,
        "most_accepted": [short(i) for i in top_idx[:list_cap]],
        "most_accepted_truncated": bool(top_idx.size > list_cap),
        "acceptance_histogram": [{"n_profiles": c, "n_solutions": int((counts == c).sum())} for c in range(len(names) + 1)],
        "acceptance_counts": {"ids": list(front.ids), "counts": counts.astype(int).tolist()},
    }


# --------------------------------------------------------------------------- 6. weight robustness
def _sample_weights(m: int, alpha: float, n: int, seed: int, wb: dict[int, tuple[float | None, float | None]]) -> tuple[np.ndarray, int]:
    rng = np.random.default_rng(seed)
    if not wb:
        return rng.dirichlet(np.full(m, alpha), size=n), n
    lo = np.zeros(m)
    hi = np.ones(m)
    for j, (a, b) in wb.items():
        if a is not None:
            lo[j] = a
        if b is not None:
            hi[j] = b
    if np.any(lo < 0) or np.any(hi > 1) or np.any(lo > hi):
        raise DecideError("weight bounds must satisfy 0 <= min <= max <= 1")
    if lo.sum() > 1 + 1e-12 or hi.sum() < 1 - 1e-12:
        raise DecideError("weight bounds are infeasible (no weight vector sums to 1 inside them)")
    accepted: list[np.ndarray] = []
    tried = 0
    batch = max(n, 2000)
    while sum(len(a) for a in accepted) < n and tried < MC_MAX_TRIES:
        draw = rng.dirichlet(np.full(m, alpha), size=batch)
        tried += batch
        ok = np.all((draw >= lo - 1e-12) & (draw <= hi + 1e-12), axis=1)
        accepted.append(draw[ok])
    w = np.vstack(accepted)[:n] if accepted else np.zeros((0, m))
    return w, tried


def weight_robustness(front: Front, alpha: float, weight_bounds: dict[int, tuple[float | None, float | None]] | None = None,
                      n: int = MC_DRAWS, seed: int = MC_SEED, k: int = MC_TOPK, top: int = MC_LIST) -> dict[str, Any]:
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or not 0 <= int(seed) < SEED_MAX:
        raise DecideError("seed must be an integer with 0 <= seed < 2**63")
    if alpha not in MC_ALPHAS:
        raise DecideError(f"alpha must be one of {', '.join(str(int(a)) for a in MC_ALPHAS)}")
    wb = weight_bounds or {}
    w, tried = _sample_weights(front.m, float(alpha), int(n), int(seed), wb)
    if w.shape[0] == 0:
        raise DecideError("no weight draw satisfied the weight bounds within the sampling cap; widen the bounds")
    scores = front.norm @ w.T  # (n_sol, draws), lower is closer to the ideal
    draws = scores.shape[1]
    k_eff = int(min(k, front.n))
    top1 = np.argmin(scores, axis=0)  # first index on ties (deterministic)
    p1 = np.bincount(top1, minlength=front.n) / draws
    if k_eff >= front.n:
        pk = np.ones(front.n)
    else:
        part = np.argpartition(scores, k_eff - 1, axis=0)[:k_eff]
        pk = np.bincount(part.ravel(), minlength=front.n) / draws
    order = np.lexsort((np.arange(front.n), -p1, -pk))[:top]
    rows = []
    for i in order:
        rec = front.record(int(i))
        rec["p_top1"] = float(p1[i])
        rec[f"p_top{k_eff}"] = float(pk[i])
        rec["p_topk"] = float(pk[i])
        rows.append(rec)
    return {
        "run_id": front.run_id,
        "label_key": "decide.mc.label",
        "alpha": float(alpha),
        "n_draws": int(draws),
        "n_requested": int(n),
        "n_tried": int(tried),
        "seed": int(seed),
        "k": k_eff,
        "weight_bounds": {front.keys[j]: {"min": lo, "max": hi} for j, (lo, hi) in wb.items()},
        "weights_mean": {front.keys[j]: float(w[:, j].mean()) for j in range(front.m)},
        "n_ever_top1": int((p1 > 0).sum()),
        "n_ever_topk": int((pk > 0).sum()),
        "p_top1_sum": float(p1.sum()),
        "rows": rows,
    }


# --------------------------------------------------------------------------- 8. similar front portfolios
MAX_SKETCH = 500
MAX_SIMILAR = 25


def _front_index(front: Front) -> dict[str, Any]:
    """Per-front candidate sets, selection frequency and sorted objective columns (built once per cached front)."""
    cached = getattr(front, "_sim_index", None)
    if cached is not None:
        return cached
    sets = [frozenset(ids) for ids in front.candidate_ids]
    counts: dict[str, int] = {}
    for s in sets:
        for cid in s:
            counts[cid] = counts.get(cid, 0) + 1
    index = {
        "sets": sets,
        "freq": {cid: c / front.n for cid, c in counts.items()},
        "sorted": [np.sort(front.values[:, j]) for j in range(front.m)],
        "q_sums": None,
        "q_key": None,
    }
    front._sim_index = index  # type: ignore[attr-defined]
    return index


def parse_candidate_ids(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        raise DecideError("candidate_ids must be a list of strings")
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, str):
            raise DecideError("candidate_ids must be a list of strings")
        cid = item.strip()
        if cid and cid not in seen:
            seen.add(cid)
            out.append(cid)
    if not out:
        raise DecideError("candidate_ids is empty")
    if len(out) > MAX_SKETCH:
        raise DecideError(f"at most {MAX_SKETCH} candidate ids")
    return out


def percentile_rank(front: Front, j: int, value: float) -> float:
    """Share of front solutions whose value on objective j is at or below ``value`` (0–1)."""
    col = _front_index(front)["sorted"][j]
    return float(np.searchsorted(col, value, side="right") / col.size)


def similar(front: Front, sketch_ids: list[str], q: dict[str, float] | None = None,
            known: set[str] | None = None, k: int = 10) -> dict[str, Any]:
    """Front solutions whose candidate sets overlap most with a sketch (Jaccard, then q-weighted overlap).

    Unknown ids (neither in the candidate pool nor ever on this front) are reported and left out.
    Weighted overlap = Σq(A∩B) / Σq(A∪B) over candidates with a known cost proxy; None when no q is known.
    """
    k = int(max(1, min(k, MAX_SIMILAR)))
    idx = _front_index(front)
    freq = idx["freq"]
    unknown = [c for c in sketch_ids if c not in freq and (known is None or c not in known)]
    sketch = [c for c in sketch_ids if c not in unknown]
    if not sketch:
        raise DecideError("none of the candidate ids is known: " + ", ".join(sketch_ids[:20]))
    a = frozenset(sketch)
    q = q or {}
    qa = sum(q[c] for c in a if c in q)
    # per-solution q sums are cached for the q table they were computed with
    if idx["q_key"] is not id(q):
        idx["q_sums"] = np.array([sum(q[c] for c in s if c in q) for s in idx["sets"]], dtype=float)
        idx["q_key"] = id(q)
    q_sums = idx["q_sums"]
    jac = np.zeros(front.n)
    wov = np.full(front.n, np.nan)
    shared = np.zeros(front.n, dtype=int)
    for i, s in enumerate(idx["sets"]):
        inter = [c for c in a if c in s]
        n_int = len(inter)
        shared[i] = n_int
        union = len(a) + len(s) - n_int
        jac[i] = n_int / union if union else 0.0
        q_int = sum(q[c] for c in inter if c in q)
        q_union = qa + q_sums[i] - q_int
        if q_union > 0:
            wov[i] = q_int / q_union
    w_sort = np.where(np.isnan(wov), -1.0, wov)
    order = [int(i) for i in np.lexsort((np.arange(front.n), -w_sort, -jac)) if jac[i] > 0][:k]
    matches = []
    for i in order:
        rec = front.record(i)
        s = idx["sets"][i]
        rec.update({
            "jaccard": float(jac[i]),
            "weighted_overlap": None if np.isnan(wov[i]) else float(wov[i]),
            "n_shared": int(shared[i]),
            "only_in_sketch": [c for c in sketch if c not in s],
            "only_in_solution": [c for c in front.candidate_ids[i] if c not in a],
            "candidate_ids": list(front.candidate_ids[i]),
            "percentiles": {front.keys[j]: percentile_rank(front, j, float(front.values[i, j])) for j in range(front.m)},
        })
        matches.append(rec)
    freqs = [freq.get(c, 0.0) for c in sketch]
    on_front = [f for f in freqs if f > 0]
    return {
        "run_id": front.run_id,
        "label_key": "decide.sim.label",
        "n_sketch": len(sketch),
        "unknown_ids": unknown,
        "q_missing_ids": [c for c in sketch if c not in q],
        "coverage": {
            "n_on_front": len(on_front),
            "share_on_front": len(on_front) / len(sketch),
            "median_frequency": float(np.median(freqs)),
            "median_frequency_on_front": float(np.median(on_front)) if on_front else None,
            "per_candidate": [{"candidate_id": c, "frequency": f} for c, f in zip(sketch, freqs)],
        },
        "n_overlapping_solutions": int((jac > 0).sum()),
        "matches": matches,
        "k": k,
    }


# --------------------------------------------------------------------------- 9. baselines + exact reference (read-only)
PROVEN_STATUSES = {"optimal", "proven_optimal"}
MODEL_FAMILY = {"mclp": "mclp", "p-median": "p_median", "p_median": "p_median", "p-center": "p_center", "p_center": "p_center"}


def resolve_repo_path(raw_path: Any, repo_root: Path) -> tuple[Path | None, str | None]:
    """Map a path written on another host onto this repository (from its ``06_analysis_outputs`` segment on).

    Returns (path or None, display name). Paths that would leave the repository are refused.
    """
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None, None
    parts = [p for p in raw_path.replace("\\", "/").split("/") if p]
    name = parts[-1] if parts else None
    anchors = [i for i, p in enumerate(parts) if p == "06_analysis_outputs"]
    if not anchors:
        return None, name
    rel = parts[anchors[-1]:]
    if any(p in ("..", ".") for p in rel):
        return None, name
    root = Path(repo_root).resolve()
    candidate = root.joinpath(*rel).resolve()
    if root not in candidate.parents or not candidate.is_file():
        return None, name
    return candidate, "/".join(rel)


def _dominance(front: Front, values: np.ndarray) -> tuple[int, int]:
    """(# front solutions dominating the point, # front solutions the point dominates), sense-aware."""
    s = front.senses
    f = front.values * s
    v = values * s
    le = np.all(f <= v, axis=1)
    lt = np.any(f < v, axis=1)
    ge = np.all(f >= v, axis=1)
    gt = np.any(f > v, axis=1)
    return int((le & lt).sum()), int((ge & gt).sum())


def baseline_record(front: Front, raw: dict[str, Any], source: str, index: int) -> dict[str, Any]:
    """One baseline as written in the file, placed against the front; nothing is re-evaluated."""
    model = str(raw.get("model") or raw.get("family") or "")
    base = model[:-2] if model.endswith("_B") else model
    status = raw.get("status")
    records = [{"stage": r.get("stage"), "status": r.get("status"), "mip_gap": _finite(r.get("mip_gap")),
                "seconds": _finite(r.get("seconds"))} for r in raw.get("records") or [] if isinstance(r, dict)]
    pol = raw.get("policy_objectives") if isinstance(raw.get("policy_objectives"), dict) else (raw.get("objective_values") or {})
    objectives = {k: _finite(pol.get(k)) for k in front.keys}
    selected = raw.get("selected")
    if selected is None:
        selected = [i.get("candidate_id") if isinstance(i, dict) else i for i in raw.get("selected_interventions") or []]
    selected = [str(c) for c in selected or [] if c is not None]
    out: dict[str, Any] = {
        "id": f"{source}:{index}",
        "source": source,
        "model": model,
        "family": MODEL_FAMILY.get(base.lower()),
        "budgeted": model.endswith("_B") or raw.get("budget") is not None,
        "p": raw.get("p"),
        "budget": _finite(raw.get("budget")),
        "status": status,
        "proven_optimal": status in PROVEN_STATUSES and all(r["status"] in PROVEN_STATUSES for r in records if r["status"] is not None),
        "records": records,
        "max_mip_gap": _finite(raw.get("max_mip_gap")),
        "seconds": _finite(raw.get("seconds")),
        "within_budget": raw.get("within_budget"),
        "objectives": objectives,
        "has_objectives": all(v is not None for v in objectives.values()),
        "candidate_ids": selected,
        "n_candidates": len(selected),
        "n_create": sum(1 for c in selected if c.upper().startswith(("CRE", "CRN"))),
        "n_upgrade": sum(1 for c in selected if c.upper().startswith("UPG")),
        "position": None,
        "nearest_jaccard": None,
        "nearest_objective": None,
    }
    if out["has_objectives"]:
        vals = np.array([objectives[k] for k in front.keys], dtype=float)
        dominated_by, dominates = _dominance(front, vals)
        z = front.normalise(vals[None, :])[0]
        dist = np.linalg.norm(front.norm - z, axis=1)
        j = int(np.argmin(dist))
        out["position"] = {"dominated_by": dominated_by, "dominates": dominates,
                           "nondominated_wrt_front": dominated_by == 0,
                           "normalised": {k: _clean(z[i]) for i, k in enumerate(front.keys)},
                           "percentiles": {k: percentile_rank(front, i, float(vals[i])) for i, k in enumerate(front.keys)}}
        out["nearest_objective"] = {"solution_id": front.ids[j], "distance": _clean(dist[j])}
    if selected:
        a = frozenset(selected)
        best, best_i = -1.0, -1
        for i, s in enumerate(_front_index(front)["sets"]):
            inter = len(a & s)
            union = len(a) + len(s) - inter
            jac = inter / union if union else 0.0
            if jac > best:
                best, best_i = jac, i
        if best_i >= 0:
            out["nearest_jaccard"] = {"solution_id": front.ids[best_i], "jaccard": best,
                                      "n_shared": len(a & _front_index(front)["sets"][best_i])}
    return out


def _metric_row(src: dict[str, Any]) -> dict[str, Any]:
    keys = ("hv_ratio", "igd_plus", "additive_epsilon", "reference_points_recovered", "feasibility_rate", "n_approx", "n_reference")
    return {k: (src.get(k) if k.startswith("n_") else _finite(src.get(k))) for k in keys}


def exact_reference_view(quality: Any, exact: Any) -> dict[str, Any]:
    """Compact, verbatim view of quality_vs_exact / exact_reference (reduced-instance validation)."""
    quality = quality if isinstance(quality, dict) else {}
    exact = exact if isinstance(exact, dict) else {}
    rows = []
    for run in quality.get("validation_runs") or []:
        if not isinstance(run, dict):
            continue
        r4 = run.get("r4") or {}
        rows.append({"run_id": run.get("run_id"), "K": run.get("K"), "objectives": run.get("objectives"),
                     "district": r4.get("district"), **_metric_row(run.get("merged") or r4)})
    if not rows and isinstance(quality.get("merged"), dict):
        objs = quality.get("objectives")
        rows.append({"run_id": None, "K": exact.get("n_candidates"), "objectives": "".join(objs) if isinstance(objs, list) else objs,
                     "district": None, **_metric_row(quality["merged"])})
    ladder = []
    for step in quality.get("ladder") or []:
        if not isinstance(step, dict):
            continue
        med = lambda key: _finite((step.get(key) or {}).get("median")) if isinstance(step.get(key), dict) else None  # noqa: E731
        lo = lambda key: _finite((step.get(key) or {}).get("min")) if isinstance(step.get(key), dict) else None  # noqa: E731
        ladder.append({"K": step.get("K"), "objectives": step.get("objectives"), "districts": step.get("districts"),
                       "hv_ratio_median": med("hv_ratio"), "hv_ratio_min": lo("hv_ratio"), "igd_plus_median": med("igd_plus"),
                       "additive_epsilon_median": med("additive_epsilon"),
                       "reference_points_recovered_median": med("reference_points_recovered")})

    def span(key: str) -> dict[str, Any] | None:
        vals = [r[key] for r in rows if r.get(key) is not None]
        return {"min": min(vals), "median": float(np.median(vals)), "max": max(vals), "n": len(vals)} if vals else None

    eps = exact.get("epsilon_constraint_UQ") if isinstance(exact.get("epsilon_constraint_UQ"), dict) else {}
    return {
        "available": bool(rows or ladder),
        "all_proven_optimal": (exact.get("all_proven_optimal") if exact.get("all_proven_optimal") is not None
                               else eps.get("all_proven_optimal")),
        "source": exact.get("source") or exact.get("method_4obj"),
        "summary_file": Path(str(exact.get("validation_summary"))).name if exact.get("validation_summary") else None,
        "network_vs_milp_medium_all_ok": quality.get("network_vs_milp_medium_all_ok"),
        "skipped": quality.get("skipped") or [],
        "runs": rows,
        "ladder": ladder,
        "summary": {k: span(k) for k in ("hv_ratio", "igd_plus", "additive_epsilon", "reference_points_recovered")},
    }


# --------------------------------------------------------------------------- 7. decision log
def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _sha(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


_PAYLOAD_FIELDS = ("run_id", "solution_id", "aspirations", "bounds", "note", "author", "context")
_RECORD_FIELDS = ("id", "seq", "created_at") + _PAYLOAD_FIELDS + ("payload_sha256", "previous_record_sha256", "record_sha256")


def _record_fields(payload_fields: tuple[str, ...]) -> tuple[str, ...]:
    return ("id", "seq", "created_at") + payload_fields + ("payload_sha256", "previous_record_sha256", "record_sha256")


def _material(rec: dict[str, Any]) -> dict[str, Any]:
    return {"id": rec["id"], "seq": rec["seq"], "created_at": rec["created_at"],
            "payload_sha256": rec["payload_sha256"], "previous_record_sha256": rec["previous_record_sha256"]}


LOG_MAX_RECORDS = 20_000  # records per log / session store file; more -> LogTooLarge (HTTP 413)
LOG_MAX_BYTES = 50 * 1024 * 1024  # serialised file size; more -> LogTooLarge (HTTP 413)

try:  # Carries its own HTTP status so the existing route guards (which re-raise HTTPException) answer 413.
    from starlette.exceptions import HTTPException as _HTTPStatusError
except ImportError:  # pragma: no cover - engine used without the web stack
    class _HTTPStatusError(Exception):  # type: ignore[no-redef]
        def __init__(self, status_code: int, detail: str | None = None, headers: dict[str, str] | None = None) -> None:
            super().__init__(detail)
            self.status_code, self.detail, self.headers = status_code, detail, headers


class LogTooLarge(_HTTPStatusError):
    """Record-count or byte cap of a decision log / session store reached (HTTP 413)."""

    def __init__(self, detail: str) -> None:
        super().__init__(status_code=413, detail=detail)

    def __str__(self) -> str:
        return str(self.detail)


def default_log_path(platform_root: Path) -> Path:
    env = os.environ.get(LOG_ENV)
    return Path(env) if env else Path(platform_root) / ".local" / "decisions.json"


class DecisionLog:
    """Append-only local decision notes with a SHA-256 chain; atomic writes (temp file + os.replace)."""

    SCHEMA = LOG_SCHEMA
    PAYLOAD_FIELDS = _PAYLOAD_FIELDS
    LABEL = "decision log"

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _read(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise LogIntegrityError(f"{self.LABEL} unreadable: {exc}") from exc
        if not isinstance(doc, dict) or doc.get("schema") != self.SCHEMA or not isinstance(doc.get("records"), list):
            raise LogIntegrityError(f"{self.LABEL} has an unexpected schema")
        return doc["records"]

    def _serialise(self, records: list[dict[str, Any]]) -> str:
        return json.dumps({"schema": self.SCHEMA, "records": records}, ensure_ascii=False, indent=1, allow_nan=False)

    def _write(self, records: list[dict[str, Any]], text: str | None = None) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        if text is None:
            text = self._serialise(records)
        try:
            with tmp.open("x", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            for attempt in range(REPLACE_RETRIES):
                try:
                    os.replace(tmp, self.path)
                    break
                except PermissionError:
                    # Windows: the target may be held open briefly by a reader in another process.
                    if attempt == REPLACE_RETRIES - 1:
                        raise
                    time.sleep(0.02 * (attempt + 1))
        finally:
            if tmp.exists():
                tmp.unlink()

    def append(self, payload: dict[str, Any]) -> dict[str, Any]:
        body = {key: payload.get(key) for key in self.PAYLOAD_FIELDS}
        with self._lock:
            records = self._read()
            check = verify_records(records, self.PAYLOAD_FIELDS)
            if not check["verified"]:
                raise LogIntegrityError(f"{self.LABEL} chain is broken at record {check['broken_at']}; append refused")
            if len(records) >= LOG_MAX_RECORDS:
                raise LogTooLarge(f"{self.LABEL}: {LOG_MAX_RECORDS} kayıt sınırına ulaşıldı; yeni kayıt eklenemez.")
            previous = records[-1]["record_sha256"] if records else None
            rec = {"id": str(uuid4()), "seq": len(records) + 1,
                   "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **body}
            rec["payload_sha256"] = _sha(body)
            rec["previous_record_sha256"] = previous
            rec["record_sha256"] = _sha(_material(rec))
            records.append(rec)
            text = self._serialise(records)
            if len(text.encode("utf-8")) > LOG_MAX_BYTES:
                records.pop()
                raise LogTooLarge(f"{self.LABEL}: {LOG_MAX_BYTES / (1024 * 1024):g} MB boyut sınırına ulaşıldı; yeni kayıt eklenemez.")
            self._write(records, text)
        return rec

    def records(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read()

    def verify(self) -> dict[str, Any]:
        try:
            return verify_records(self.records(), self.PAYLOAD_FIELDS)
        except LogIntegrityError as exc:
            return {"verified": False, "n_records": None, "broken_at": None, "reason": str(exc), "head_record_sha256": None}


_LOGS: dict[str, DecisionLog] = {}
_LOGS_LOCK = threading.Lock()


def _store_for(cls: type, path: Path) -> Any:
    norm = os.path.normcase(str(Path(path).expanduser().resolve()))
    key = f"{cls.__name__}|{norm}"
    with _LOGS_LOCK:
        log = _LOGS.get(key)
        if log is None:
            log = _LOGS[key] = cls(Path(norm))
        return log


def decision_log_for(path: Path) -> DecisionLog:
    """One shared DecisionLog (and lock) per resolved path, so concurrent requests serialise their appends."""
    return _store_for(DecisionLog, path)


def verify_records(records: list[dict[str, Any]], payload_fields: tuple[str, ...] = _PAYLOAD_FIELDS) -> dict[str, Any]:
    previous: str | None = None
    expected = set(_record_fields(payload_fields))
    for pos, rec in enumerate(records):
        seq = pos + 1
        reason = None
        if not isinstance(rec, dict) or set(rec) != expected:
            reason = "fields"
        elif rec.get("seq") != seq:
            reason = "sequence"
        elif rec.get("previous_record_sha256") != previous:
            reason = "previous_hash"
        else:
            try:
                if rec["payload_sha256"] != _sha({key: rec.get(key) for key in payload_fields}):
                    reason = "payload_hash"
                elif rec["record_sha256"] != _sha(_material(rec)):
                    reason = "record_hash"
            except (TypeError, ValueError):
                reason = "payload_hash"
        if reason:
            return {"verified": False, "n_records": len(records), "broken_at": seq, "reason": reason, "head_record_sha256": previous}
        previous = rec["record_sha256"]
    return {"verified": True, "n_records": len(records), "broken_at": None, "reason": None, "head_record_sha256": previous}


CSV_COLUMNS = ("seq", "created_at", "run_id", "solution_id", "author", "note", "aspirations", "bounds", "record_sha256", "previous_record_sha256")


_FORMULA_LEAD = ("=", "+", "-", "@", "\t", "\r", "\uff1d", "\uff0b", "\uff0d", "\uff20")


def csv_safe(value: Any) -> Any:
    """Spreadsheet formula-injection guard for one CSV cell (also full-width =+-@ and leading blanks)."""
    if isinstance(value, (dict, list)):
        value = _canonical(value)
    if value is None:
        return ""
    if isinstance(value, str) and value.lstrip(" ")[:1] in _FORMULA_LEAD:
        return "'" + value
    return value


def rows_csv(columns: tuple[str, ...], rows: Iterable[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(columns)
    for rec in rows:
        writer.writerow([csv_safe(rec.get(col)) for col in columns])
    return "\ufeff" + buf.getvalue()


def log_csv(records: Iterable[dict[str, Any]]) -> str:
    return rows_csv(CSV_COLUMNS, records)


# --------------------------------------------------------------------------- 10. decision sessions
SESSION_SCHEMA = "paretiz.decide_sessions/1"
SESSION_EXPORT_SCHEMA = "paretiz.decide_session/1"
SESSION_ENV = "PARETIZ_DECIDE_SESSIONS"
SESSION_MAX_BYTES = 64 * 1024
SESSION_TABS = ("asp", "bounds", "trade", "group", "weights", "log", "similar", "baselines")
_SESSION_TOP = {"v", "run_id", "tab", "asp", "use", "bounds", "axes", "profiles", "alpha", "wb", "cur", "sim"}
_OBJ_KEY_MAX = 16


def default_session_path(platform_root: Path) -> Path:
    env = os.environ.get(SESSION_ENV)
    return Path(env) if env else Path(platform_root) / ".local" / "decide_sessions.json"


class SessionStore(DecisionLog):
    """Named Karar Odası sessions in the same append-only SHA-256 chain; delete = tombstone record."""

    SCHEMA = SESSION_SCHEMA
    PAYLOAD_FIELDS = ("op", "name", "session")
    LABEL = "session store"

    def current(self) -> dict[str, dict[str, Any]]:
        """Latest saved version of every name that has not been deleted afterwards."""
        live: dict[str, dict[str, Any]] = {}
        for rec in self.records():
            if rec.get("op") == "delete":
                live.pop(rec.get("name"), None)
            elif rec.get("op") == "save":
                live[rec.get("name")] = rec
        return live


def session_store_for(path: Path) -> SessionStore:
    return _store_for(SessionStore, path)


def _obj_key(key: Any, what: str) -> str:
    if not isinstance(key, str) or not key or len(key) > _OBJ_KEY_MAX or not all(ch.isalnum() or ch == "_" for ch in key):
        raise DecideError(f"{what}: invalid objective id {key!r}")
    return key


def _num_map(value: Any, what: str, allow_blank: bool = False) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict) or len(value) > 12:
        raise DecideError(f"{what} must be an object with at most 12 entries")
    out: dict[str, Any] = {}
    for key, val in value.items():
        k = _obj_key(key, what)
        if allow_blank and (val is None or val == ""):
            continue
        out[k] = _number(val, f"{what}.{k}")
    return out


def _range_map(value: Any, what: str) -> dict[str, dict[str, float | None]]:
    if value is None:
        return {}
    if not isinstance(value, dict) or len(value) > 12:
        raise DecideError(f"{what} must be an object with at most 12 entries")
    out: dict[str, dict[str, float | None]] = {}
    for key, rng in value.items():
        k = _obj_key(key, what)
        if not isinstance(rng, dict) or set(rng) - {"min", "max"}:
            raise DecideError(f"{what}.{k} must be {{min, max}}")
        lo = None if rng.get("min") in (None, "") else _number(rng.get("min"), f"{what}.{k}.min")
        hi = None if rng.get("max") in (None, "") else _number(rng.get("max"), f"{what}.{k}.max")
        if lo is not None and hi is not None and lo > hi:
            raise DecideError(f"{what}.{k}: min > max")
        out[k] = {"min": lo, "max": hi}
    return out


def _short_str(value: Any, what: str, max_len: int, allow_none: bool = True) -> str | None:
    if value is None and allow_none:
        return None
    if not isinstance(value, str) or len(value) > max_len:
        raise DecideError(f"{what} must be a string of at most {max_len} characters")
    return value


def validate_session(raw: Any) -> dict[str, Any]:
    """Strict, size-capped validation of a Karar Odası session; returns a normalised copy (unknown keys refused)."""
    if not isinstance(raw, dict):
        raise DecideError("session must be an object")
    unknown = set(raw) - _SESSION_TOP
    if unknown:
        raise DecideError(f"session has unknown fields: {sorted(unknown)}")
    if raw.get("v", 1) != 1:
        raise DecideError("unsupported session version")
    try:
        size = len(_canonical(raw).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise DecideError("session must be plain JSON without NaN") from exc
    if size > SESSION_MAX_BYTES:
        raise DecideError(f"session is larger than {SESSION_MAX_BYTES // 1024} KB")
    run_id = _short_str(raw.get("run_id"), "run_id", 128)
    tab = raw.get("tab")
    if tab is not None and tab not in SESSION_TABS:
        raise DecideError("tab is not a Karar Odası tab")
    use = raw.get("use") or {}
    if not isinstance(use, dict) or not all(isinstance(v, bool) for v in use.values()):
        raise DecideError("use must map objective ids to true/false")
    axes = raw.get("axes") or {}
    if not isinstance(axes, dict) or set(axes) - {"x", "y"}:
        raise DecideError("axes must be {x, y}")
    profiles_raw = raw.get("profiles") or []
    if not isinstance(profiles_raw, list) or len(profiles_raw) > MAX_PROFILES:
        raise DecideError(f"profiles must be a list of at most {MAX_PROFILES}")
    profiles = []
    for i, prof in enumerate(profiles_raw):
        if not isinstance(prof, dict) or set(prof) - {"name", "kind", "thr", "lo", "hi"}:
            raise DecideError(f"profiles[{i}] has unknown fields")
        kind = prof.get("kind", "asp")
        if kind not in ("asp", "bounds"):
            raise DecideError(f"profiles[{i}].kind must be asp or bounds")
        profiles.append({"name": _short_str(prof.get("name") or f"P{i + 1}", f"profiles[{i}].name", MAX_NAME, False),
                         "kind": kind,
                         "thr": _num_map(prof.get("thr"), f"profiles[{i}].thr", allow_blank=True),
                         "lo": _num_map(prof.get("lo"), f"profiles[{i}].lo", allow_blank=True),
                         "hi": _num_map(prof.get("hi"), f"profiles[{i}].hi", allow_blank=True)})
    alpha = raw.get("alpha")
    if alpha is not None and (isinstance(alpha, bool) or alpha not in MC_ALPHAS):
        raise DecideError("alpha must be 1, 5 or 20")
    wb = _range_map(raw.get("wb"), "wb")
    for k, rng in wb.items():
        for v in rng.values():
            if v is not None and not 0 <= v <= 1:
                raise DecideError(f"wb.{k} must lie in [0, 1]")
    sim = raw.get("sim") or {}
    if not isinstance(sim, dict) or set(sim) - {"ids", "scope"}:
        raise DecideError("sim must be {ids, scope}")
    sim_ids = sim.get("ids") or []
    if not isinstance(sim_ids, list) or len(sim_ids) > MAX_SKETCH or not all(isinstance(c, str) and 0 < len(c) <= 40 for c in sim_ids):
        raise DecideError(f"sim.ids must be at most {MAX_SKETCH} short strings")
    scope = sim.get("scope", "both")
    if scope not in ("both", "run"):
        raise DecideError("sim.scope must be both or run")
    return {
        "v": 1, "run_id": run_id, "tab": tab,
        "asp": _num_map(raw.get("asp"), "asp"),
        "use": {_obj_key(k, "use"): v for k, v in use.items()},
        "bounds": _range_map(raw.get("bounds"), "bounds"),
        "axes": {k: _obj_key(v, "axes") for k, v in axes.items()},
        "profiles": profiles,
        "alpha": float(alpha) if alpha is not None else None,
        "wb": wb,
        "cur": _short_str(raw.get("cur"), "cur", 64),
        "sim": {"ids": list(sim_ids), "scope": scope},
    }


MAX_SESSIONS = 100
SESSION_NAME_PUNCT = " -_.(),"
RESERVED_SESSION_NAMES = {"verify", "validate", "by-name", "sessions.csv"}


def session_name_problem(name: Any) -> str | None:
    """Why a session name is not allowed (None when it is). Letters (incl. Turkish), digits, space and - _ . ( ) ,"""
    if not isinstance(name, str):
        return "name must be a string"
    text = name.strip()
    if not text or len(text) > MAX_NAME:
        return f"name must be 1–{MAX_NAME} characters"
    if not all(ch.isalnum() or ch in SESSION_NAME_PUNCT for ch in text):
        return "name may only contain letters, digits, space and - _ . ( ) ,"
    if not any(ch.isalnum() for ch in text):
        return "name must contain a letter or digit"
    if text.lower() in RESERVED_SESSION_NAMES or text.strip(".") == "":
        return f"name {text!r} is reserved"
    return None


def validate_session_name(name: Any) -> str:
    problem = session_name_problem(name)
    if problem:
        raise DecideError(problem)
    return name.strip()


SESSIONS_CSV_COLUMNS = ("name", "updated_at", "run_id", "cur", "profile_names")
