"""Budget–Benefit Curve ("Bütçe–Kazanç Eğrisi") — descriptive reading of a published front.

Read-only. Nothing here generates, optimises or re-evaluates a solution: every
number is a selection among the nondominated solutions a published
``paretiz_core`` run already contains.

* Attainment curve: for budget levels ``B`` over the observed range of the cost
  objective (``Q``, a relative implementation-cost proxy, not TL), the value of
  every other objective that the front reaches among its solutions with
  ``Q <= B`` (a step function), together with the solution id that reaches it.
  Objective senses are read from the run contract; ``served`` (persons served,
  contract field ``served``) is read as "more is more".
* Marginal returns: improvement per unit of budget between consecutive levels.
  A segment is in the "getiri azalma bölgesi" (diminishing-returns zone) when the
  trailing mean rate over a window of 10 % of the budget range falls below 10 %
  of the initial rate (mean rate over the first 10 % of the range). Descriptive
  only; it is not a recommendation of a budget.
* Budget question: solutions within a typed budget (relative units or a share of
  the front's maximum Q), the attainable values with their solution ids, and what
  a 10 % larger budget would add.

Missing values stay ``None`` ("Veri yok"); nothing is zero-filled.
"""

from __future__ import annotations

import csv
import io
import math
import threading
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from engine.ext_decide import DecideError, front_from_contract

COST_KEY = "Q"
SERVED_KEY = "served"
DEFAULT_STEPS = 60
MIN_STEPS = 2
MAX_STEPS = 400
WINDOW_SHARE = 0.10       # initial-rate and smoothing window, share of the budget range
FLAT_RATIO = 0.10         # flat when trailing rate < 10 % of the initial rate
PLUS_SHARE = 0.10         # "+10 % budget"
MAX_LIST = 200
MAX_NEW = 50


class BudgetError(ValueError):
    """Bad user input or an unusable front (HTTP 422)."""


def _f(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _prefix_best(col: np.ndarray, sense: float) -> np.ndarray:
    """Index (into ``col``) of the best finite value among col[:k+1]; -1 while none. Ties keep the earlier one."""
    out = np.full(col.shape[0], -1, dtype=int)
    best_i, best_v = -1, math.inf
    for k, v in enumerate(col):
        if math.isfinite(v):
            score = sense * v
            if best_i < 0 or score < best_v:
                best_i, best_v = k, score
        out[k] = best_i
    return out


@dataclass
class BudgetFront:
    """One published front ordered by the cost objective, with prefix-best indices per series."""

    run_id: str
    keys: list[str]                # contract objective keys (incl. Q)
    units: list[str]
    senses: np.ndarray             # +1 min, -1 max (contract)
    values: np.ndarray             # (n, m)
    ids: list[str]
    served: np.ndarray             # (n,), NaN = Veri yok
    n_create: np.ndarray
    n_upgrade: np.ndarray
    candidate_ids: list[list[str]]
    budget_cap: float | None = None
    total_candidate_cost: float | None = None
    excluded: list[str] = field(default_factory=list)
    cost_j: int = field(init=False)
    order: np.ndarray = field(init=False)
    q_sorted: np.ndarray = field(init=False)
    series: list[str] = field(init=False)          # benefit series: objectives except Q, then served
    series_sense: dict[str, float] = field(init=False)
    prefix: dict[str, np.ndarray] = field(init=False)
    index: dict[str, int] = field(init=False)

    def __post_init__(self) -> None:
        if COST_KEY not in self.keys:
            raise BudgetError(f"front has no cost objective {COST_KEY!r}")
        self.cost_j = self.keys.index(COST_KEY)
        if self.senses[self.cost_j] <= 0:
            raise BudgetError(f"cost objective {COST_KEY!r} is not minimised in the contract")
        q = self.values[:, self.cost_j]
        self.order = np.array(sorted(range(len(self.ids)), key=lambda i: (q[i], self.ids[i])), dtype=int)
        self.q_sorted = q[self.order]
        self.series, self.series_sense, self.prefix = [], {}, {}
        for j, key in enumerate(self.keys):
            if j == self.cost_j:
                continue
            self.series.append(key)
            self.series_sense[key] = float(self.senses[j])
            self.prefix[key] = _prefix_best(self.values[self.order, j], float(self.senses[j]))
        if np.isfinite(self.served).any():
            self.series.append(SERVED_KEY)
            self.series_sense[SERVED_KEY] = -1.0
            self.prefix[SERVED_KEY] = _prefix_best(self.served[self.order], -1.0)
        self.index = {sid: i for i, sid in enumerate(self.ids)}

    # ----------------------------------------------------------------- basics
    @property
    def n(self) -> int:
        return len(self.ids)

    @property
    def q_min(self) -> float:
        return float(self.q_sorted[0])

    @property
    def q_max(self) -> float:
        return float(self.q_sorted[-1])

    def column(self, key: str) -> np.ndarray:
        return self.served if key == SERVED_KEY else self.values[:, self.keys.index(key)]

    def count_within(self, budget: float) -> int:
        tol = 1e-9 * max(1.0, abs(budget))
        return int(np.searchsorted(self.q_sorted, budget + tol, side="right"))

    def attain(self, key: str, budget: float) -> tuple[float | None, str | None]:
        k = self.count_within(budget) - 1
        if k < 0:
            return None, None
        pos = int(self.prefix[key][k])
        if pos < 0:
            return None, None
        i = int(self.order[pos])
        return _f(self.column(key)[i]), self.ids[i]

    def record(self, sid: str) -> dict[str, Any]:
        i = self.index[sid]
        q = float(self.values[i, self.cost_j])
        return {
            "solution_id": sid,
            "objectives": {k: _f(self.values[i, j]) for j, k in enumerate(self.keys)},
            "served": _f(self.served[i]),
            "n_create": int(self.n_create[i]),
            "n_upgrade": int(self.n_upgrade[i]),
            "n_interventions": len(self.candidate_ids[i]),
            "q_share_of_max": _f(q / self.q_max) if self.q_max > 0 else None,
        }

    def meta(self) -> dict[str, Any]:
        objs = []
        for j, key in enumerate(self.keys):
            col = self.values[:, j]
            objs.append({"id": key, "unit": self.units[j], "sense": "min" if self.senses[j] > 0 else "max",
                         "min": _f(col.min()), "max": _f(col.max()), "role": "cost" if j == self.cost_j else "benefit"})
        served_ok = np.isfinite(self.served)
        cap_share = (self.budget_cap / self.total_candidate_cost
                     if self.budget_cap is not None and self.total_candidate_cost else None)
        return {
            "run_id": self.run_id, "n_solutions": self.n, "excluded_missing_ids": self.excluded,
            "cost_key": COST_KEY, "q_min": self.q_min, "q_max": self.q_max,
            "objectives": objs, "series": self.series,
            "series_sense": {k: ("min" if s > 0 else "max") for k, s in self.series_sense.items()},
            "served": {"available": bool(served_ok.any()), "n_missing": int((~served_ok).sum()),
                       "min": _f(np.nanmin(self.served)) if served_ok.any() else None,
                       "max": _f(np.nanmax(self.served)) if served_ok.any() else None},
            "budget_cap": self.budget_cap, "total_candidate_cost": self.total_candidate_cost,
            "budget_cap_share_of_total": _f(cap_share) if cap_share is not None else None,
        }


def budget_front(contract: dict[str, Any], raw: dict[str, Any] | None, run_id: str) -> BudgetFront:
    """Numeric front from the normalised contract; ``served`` and the budget cap from the native contract when present."""
    try:
        base = front_from_contract(contract, run_id)
    except DecideError as exc:
        raise BudgetError(str(exc)) from exc
    served_map: dict[str, float] = {}
    cap = total = None
    if isinstance(raw, dict):
        for sol in raw.get("pareto_solutions") or []:
            v = _f(sol.get(SERVED_KEY))
            if v is not None:
                served_map[str(sol.get("solution_id"))] = v
        inst = (raw.get("manifest") or {}).get("instance") or {}
        cap, total = _f(inst.get("budget")), _f(inst.get("total_candidate_cost"))
    served = np.array([served_map.get(sid, math.nan) for sid in base.ids], dtype=float)
    return BudgetFront(run_id=run_id, keys=list(base.keys), units=list(base.units), senses=base.senses.copy(),
                       values=base.values, ids=list(base.ids), served=served, n_create=base.n_create,
                       n_upgrade=base.n_upgrade, candidate_ids=base.candidate_ids, budget_cap=cap,
                       total_candidate_cost=total, excluded=list(base.excluded))


def budget_sensitivity_items(raw: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Budget sensitivity runs listed in the native contract (``stability.sensitivity.budget``)."""
    if not isinstance(raw, dict):
        return []
    sens = (raw.get("stability") or {}).get("sensitivity")
    items = sens.get("budget") if isinstance(sens, dict) else None
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        out.append({"scenario": str(item.get("scenario") or ""), "run_id": str(item.get("run_id") or "") or None,
                    "budget_share": _f((item.get("kwargs") or {}).get("budget_share"))})
    return out


# --------------------------------------------------------------------- input parsing
def parse_steps(steps: Any) -> int:
    if isinstance(steps, bool) or not isinstance(steps, int):
        raise BudgetError("steps must be an integer")
    if not MIN_STEPS <= steps <= MAX_STEPS:
        raise BudgetError(f"steps must be between {MIN_STEPS} and {MAX_STEPS}")
    return steps


def resolve_budget(front: BudgetFront, budget: Any = None, share: Any = None) -> tuple[float, float | None]:
    """(budget in relative units, share of the front's max Q). Exactly one of budget / share (0..1)."""
    if (budget is None) == (share is None):
        raise BudgetError("give exactly one of budget (relative units) or share (0–1 of the front's max Q)")
    if budget is not None:
        b = _f(budget)
        if b is None or b < 0:
            raise BudgetError("budget must be a finite number >= 0")
        return b, (b / front.q_max if front.q_max > 0 else None)
    s = _f(share)
    if s is None or not 0.0 <= s <= 1.0:
        raise BudgetError("share must be a finite number between 0 and 1")
    return s * front.q_max, s


# --------------------------------------------------------------------- curve
def budget_levels(lo: float, hi: float, steps: int) -> np.ndarray:
    if hi <= lo:
        return np.array([lo], dtype=float)
    return np.linspace(lo, hi, steps)


def attainment(front: BudgetFront, levels: np.ndarray) -> dict[str, Any]:
    series: dict[str, Any] = {}
    for key in front.series:
        vals, ids = [], []
        for b in levels:
            v, sid = front.attain(key, float(b))
            vals.append(v)
            ids.append(sid)
        series[key] = {"values": vals, "ids": ids, "sense": "min" if front.series_sense[key] > 0 else "max"}
    return {"levels": [float(b) for b in levels],
            "n_within": [front.count_within(float(b)) for b in levels],
            "series": series}


def marginal(levels: list[float], values: list[float | None], sense: float) -> dict[str, Any]:
    """Per-segment improvement rate (sense-aware, positive = improvement) and the diminishing-returns zones."""
    L = len(levels)
    gains: list[float | None] = []
    rates: list[float | None] = []
    for k in range(1, L):
        a, b = values[k - 1], values[k]
        db = levels[k] - levels[k - 1]
        if a is None or b is None or db <= 0:
            gains.append(None)
            rates.append(None)
            continue
        g = sense * (a - b)
        gains.append(g)
        rates.append(g / db)
    nseg = L - 1
    out: dict[str, Any] = {"rates": rates, "gains": gains, "window_segments": None, "initial_rate": None,
                           "threshold_rate": None, "smoothed_rates": [None] * nseg, "flat": [None] * nseg,
                           "zones": [], "onset_budget": None, "onset_index": None, "share_of_gain_at_onset": None,
                           "total_gain": None}
    if nseg < 1:
        return out
    w = max(1, math.ceil(WINDOW_SHARE * nseg))
    out["window_segments"] = w

    def window_rate(lo: int, hi: int) -> float | None:
        g = [gains[i] for i in range(lo, hi) if gains[i] is not None]
        d = sum(levels[i + 1] - levels[i] for i in range(lo, hi) if gains[i] is not None)
        return (sum(g) / d) if g and d > 0 else None

    initial = window_rate(0, min(w, nseg))
    out["initial_rate"] = initial
    finite = [v for v in values if v is not None]
    if finite and values[0] is not None and values[-1] is not None:
        out["total_gain"] = sense * (values[0] - values[-1])
    if initial is None or initial <= 0:
        return out
    thr = FLAT_RATIO * initial
    out["threshold_rate"] = thr
    smoothed: list[float | None] = []
    flat: list[bool | None] = []
    for k in range(nseg):
        r = window_rate(max(0, k - w + 1), k + 1)
        smoothed.append(r)
        flat.append(None if r is None else bool(r < thr))
    out["smoothed_rates"], out["flat"] = smoothed, flat
    zones, start = [], None
    for k, f in enumerate(flat + [False]):
        if f and start is None:
            start = k
        elif not f and start is not None:
            zones.append({"from_budget": levels[start], "to_budget": levels[k], "from_index": start, "to_index": k})
            start = None
    out["zones"] = zones
    if zones and zones[-1]["to_index"] == nseg:
        k0 = zones[-1]["from_index"]
        out["onset_index"] = k0
        out["onset_budget"] = levels[k0]
        total = out["total_gain"]
        if total and total > 0 and values[k0] is not None and values[0] is not None:
            out["share_of_gain_at_onset"] = sense * (values[0] - values[k0]) / total
    return out


def curve(front: BudgetFront, steps: int = DEFAULT_STEPS) -> dict[str, Any]:
    steps = parse_steps(steps)
    levels = budget_levels(front.q_min, front.q_max, steps)
    att = attainment(front, levels)
    lv = att["levels"]
    att["share_of_max"] = [(b / front.q_max if front.q_max > 0 else None) for b in lv]
    att["marginal"] = {key: marginal(lv, att["series"][key]["values"], front.series_sense[key]) for key in front.series}
    ids = sorted({sid for s in att["series"].values() for sid in s["ids"] if sid})
    att["records"] = {sid: front.record(sid) for sid in ids}
    att["steps"] = len(lv)
    att["front"] = front.meta()
    return att


def overlay(entries: list[dict[str, Any]], steps: int = DEFAULT_STEPS) -> dict[str, Any]:
    """Attainment of several fronts on one common budget grid (union of their Q ranges).

    ``entries``: dicts with key/label/run_id/budget_share and ``front`` (BudgetFront or None when not published).
    Above a front's own maximum Q every solution is within budget, so its curve stays at its front-wide extreme.
    """
    steps = parse_steps(steps)
    fronts = [e["front"] for e in entries if e.get("front") is not None]
    if not fronts:
        return {"levels": [], "scenarios": [{k: v for k, v in e.items() if k != "front"} | {"available": False} for e in entries]}
    lo = min(f.q_min for f in fronts)
    hi = max(f.q_max for f in fronts)
    levels = budget_levels(lo, hi, steps)
    out = []
    for e in entries:
        f = e.get("front")
        row = {k: v for k, v in e.items() if k != "front"}
        if f is None:
            row["available"] = False
            out.append(row)
            continue
        att = attainment(f, levels)
        row.update({"available": True, "q_max": f.q_max, "n_solutions": f.n, "budget_cap": f.budget_cap,
                    "series": {k: v["values"] for k, v in att["series"].items()},
                    "ids": {k: v["ids"] for k, v in att["series"].items()}})
        out.append(row)
    return {"levels": [float(b) for b in levels], "scenarios": out}


# --------------------------------------------------------------------- budget question
def query(front: BudgetFront, budget: Any = None, share: Any = None) -> dict[str, Any]:
    b, s = resolve_budget(front, budget, share)
    n_in = front.count_within(b)
    within = [front.ids[int(i)] for i in front.order[:n_in]]
    attain_now = {}
    for key in front.series:
        v, sid = front.attain(key, b)
        attain_now[key] = {"value": v, "solution_id": sid}
    b2 = b * (1.0 + PLUS_SHARE) if b > 0 else PLUS_SHARE * front.q_max
    n2 = front.count_within(b2)
    plus = {}
    for key in front.series:
        v2, sid2 = front.attain(key, b2)
        v1 = attain_now[key]["value"]
        delta = None
        if v1 is not None and v2 is not None:
            delta = front.series_sense[key] * (v1 - v2)
        plus[key] = {"value": v2, "solution_id": sid2, "improvement": delta,
                     "changed": bool(sid2 is not None and sid2 != attain_now[key]["solution_id"])}
    new_ids = [front.ids[int(i)] for i in front.order[n_in:n2]]
    ids = set(within[:MAX_LIST]) | {a["solution_id"] for a in attain_now.values() if a["solution_id"]} \
        | {a["solution_id"] for a in plus.values() if a["solution_id"]} | set(new_ids[:MAX_NEW])
    return {
        "budget": b, "share_of_max": s if s is not None else None,
        "below_front": n_in == 0, "covers_front": n_in == front.n,
        "n_within": n_in, "within_ids": within[:MAX_LIST], "within_truncated": n_in > MAX_LIST,
        "attainable": attain_now,
        "plus": {"share": PLUS_SHARE, "budget": b2, "share_of_max": (b2 / front.q_max) if front.q_max > 0 else None,
                 "n_within": n2, "n_new": n2 - n_in, "new_ids": new_ids[:MAX_NEW], "new_truncated": n2 - n_in > MAX_NEW,
                 "attainable": plus},
        "records": {sid: front.record(sid) for sid in sorted(ids)},
        "front": front.meta(),
    }


# --------------------------------------------------------------------- CSV
def curve_csv(payload: dict[str, Any]) -> str:
    keys = list(payload["series"].keys())
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    head = ["budget_relative", "share_of_max_q", "n_solutions_within"]
    for k in keys:
        head += [f"{k}_attainable", f"{k}_solution_id", f"{k}_marginal_rate", f"{k}_diminishing_returns"]
    w.writerow(head)

    def cell(v: Any) -> Any:
        if v is None:
            return "Veri yok"
        if isinstance(v, bool):
            return "1" if v else "0"
        return v

    for i, b in enumerate(payload["levels"]):
        row = [b, cell(payload["share_of_max"][i]), payload["n_within"][i]]
        for k in keys:
            s = payload["series"][k]
            m = payload["marginal"][k]
            rate = m["rates"][i - 1] if i > 0 else None
            flat = m["flat"][i - 1] if i > 0 else None
            row += [cell(s["values"][i]), cell(s["ids"][i]), cell(rate) if i > 0 else "", cell(flat) if i > 0 else ""]
        w.writerow(row)
    return "﻿" + buf.getvalue()


class LRU:
    """Tiny thread-safe cache keyed by tuples that start with (run_id, digest)."""

    def __init__(self, max_entries: int = 16):
        self._lock = threading.Lock()
        self._d: dict[tuple, Any] = {}
        self._max = max_entries

    def get(self, key: tuple, build: Any) -> Any:
        with self._lock:
            if key in self._d:
                return self._d[key]
        value = build()
        with self._lock:
            for old in [k for k in self._d if k[0] == key[0] and k[1] != key[1]]:
                del self._d[old]
            while len(self._d) >= self._max:
                del self._d[next(iter(self._d))]
            self._d[key] = value
        return value

    def keys(self) -> list[tuple]:
        with self._lock:
            return list(self._d)
