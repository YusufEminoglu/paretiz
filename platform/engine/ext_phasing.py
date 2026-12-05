"""Portfolio implementation phasing ("Etaplama" / "Phasing").

Read-only exploratory scheduling of an already selected published Pareto
portfolio (``run_id`` + ``solution_id``) across 2..6 budget phases. No new
portfolio is optimised, and no ordering or solution is ever labelled
"best / optimal / recommended".

Reuses :class:`engine.ext_sites.SitesData` for the candidate pool, published
walking OD matrix (``tf_od_node_facility``), and exploratory cumulative access
evaluation (5/10/15 min newly served persons and weighted persons). Access gains
reported here are the exploratory OD measure, not the ``U`` objective of the
capacitated MILP/NSGA-II model.

Cost is always the contract's relative cost proxy (``q_j``, unit
``"relative_proxy_only"``, never TRY/TL). Missing values stay ``None``
("Veri yok") and are never zero-filled.
"""

from __future__ import annotations

from engine.placenames import district_name as _ilce_ad, mahalle_name as _mahalle_ad

import csv
import io
import math
from collections import Counter, defaultdict
from typing import Any, Callable, Mapping, Sequence

import numpy as np

from engine.ext_sites import MAX_PORTFOLIO, MODES, THRESHOLDS_S, SitesData, SitesUnavailable

RULES = ("saglamlik", "erisim_maliyet", "ilce_dengesi", "kullanici")
RULE_META: dict[str, dict[str, str]] = {
    "saglamlik": {
        "tr": "Sağlamlık (seçim sıklığı)",
        "en": "Robustness (selection frequency)",
    },
    "erisim_maliyet": {
        "tr": "Erişim kazancı / bağıl maliyet",
        "en": "Access gain / relative cost",
    },
    "ilce_dengesi": {
        "tr": "İlçe dengesi (açık talebe göre döngü)",
        "en": "District balance (round-robin by unmet need)",
    },
    "kullanici": {
        "tr": "Kullanıcı sırası",
        "en": "User-defined order",
    },
}

MIN_PHASES = 2
MAX_PHASES = 6
DEFAULT_PHASES = 3
SHARES_TOL = 1e-4

# Sequential teal-to-indigo ramp for phases 1..6; extra overflow phases stay terracotta-toned.
PHASE_COLORS = (
    "#5ec4b6",
    "#1f9b8e",
    "#197387",
    "#2e5984",
    "#4c4b8f",
    "#6a3d82",
    "#c96e52",
    "#9a4a33",
)


class PhasingUnavailable(RuntimeError):
    """Required source data for phasing are missing or unreadable."""


class SolutionNotFound(LookupError):
    """Requested solution_id does not exist in the published run."""


def _f(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _s(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    text = str(value).strip()
    return text if text and text.lower() not in {"nan", "none", "<na>"} else None


def phase_color(phase_index: int, *, overrun: bool = False) -> str:
    """Return a deterministic hex colour for 1-based ``phase_index``."""
    if phase_index > MAX_PHASES and overrun:
        return PHASE_COLORS[min(len(PHASE_COLORS) - 1, 6 + (phase_index - MAX_PHASES - 1))]
    idx = max(0, min(phase_index - 1, len(PHASE_COLORS) - 1))
    return PHASE_COLORS[idx]


def validate_rule(rule: Any) -> str:
    key = str(rule or "").strip().lower()
    if key not in RULES:
        raise ValueError(f"Geçersiz etaplama kuralı: {rule!r}. Beklenen: {', '.join(RULES)}")
    return key


def validate_mode(mode: Any) -> str:
    key = str(mode or "").strip().lower()
    if key not in MODES:
        raise ValueError(f"Geçersiz erişim kipi: {mode!r}. Beklenen: daily veya emergency")
    return key


def validate_threshold(threshold_s: Any) -> int:
    if isinstance(threshold_s, bool):
        raise ValueError("Eşik tam sayı olmalıdır (300, 600 veya 900 sn).")
    try:
        val = int(threshold_s)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Geçersiz eşik: {threshold_s!r}") from exc
    if val not in THRESHOLDS_S:
        raise ValueError(f"Eşik 300, 600 veya 900 sn olmalıdır; gelen: {val}")
    return val


def resolve_budget_shares(n_phases: Any = None, budget_shares: Any = None) -> list[float]:
    """Validate and normalise ``n_phases`` (2..6) or ``budget_shares`` (sum == 1)."""
    if budget_shares is not None:
        if not isinstance(budget_shares, (list, tuple)) or isinstance(budget_shares, (str, bytes)):
            raise ValueError("budget_shares bir sayı listesi olmalıdır.")
        if not (MIN_PHASES <= len(budget_shares) <= MAX_PHASES):
            raise ValueError(f"Etap sayısı {MIN_PHASES} ile {MAX_PHASES} arasında olmalıdır.")
        parsed: list[float] = []
        for idx, item in enumerate(budget_shares):
            if isinstance(item, bool):
                raise ValueError(f"budget_shares[{idx}] sayı olmalıdır.")
            val = _f(item)
            if val is None or val <= 0.0:
                raise ValueError(f"budget_shares[{idx}] pozitif sonlu bir sayı olmalıdır.")
            parsed.append(val)
        total = sum(parsed)
        if abs(total - 1.0) > SHARES_TOL:
            raise ValueError(f"Dönem bütçe paylarının toplamı 1 olmalıdır (toplam={total:.6f}).")
        if n_phases is not None:
            if isinstance(n_phases, bool):
                raise ValueError("n_phases tam sayı olmalıdır.")
            try:
                k = int(n_phases)
            except (TypeError, ValueError) as exc:
                raise ValueError("n_phases tam sayı olmalıdır.") from exc
            if k != len(parsed):
                raise ValueError(f"n_phases ({k}) ile budget_shares uzunluğu ({len(parsed)}) eşleşmelidir.")
        return [v / total for v in parsed]

    if n_phases is None:
        k = DEFAULT_PHASES
    else:
        if isinstance(n_phases, bool):
            raise ValueError("n_phases tam sayı olmalıdır.")
        try:
            k = int(n_phases)
        except (TypeError, ValueError) as exc:
            raise ValueError("n_phases tam sayı olmalıdır.") from exc
        if not (MIN_PHASES <= k <= MAX_PHASES):
            raise ValueError(f"Etap sayısı {MIN_PHASES} ile {MAX_PHASES} arasında olmalıdır.")
    return [1.0 / k] * k


def infer_mode_from_run(run_id: str, contract: Mapping[str, Any] | None = None) -> str:
    """Infer 'daily' vs 'emergency' from run provenance or run_id."""
    prov = (contract or {}).get("provenance") or {}
    scenario = str(prov.get("scenario") or "").upper()
    if scenario.startswith(("S0", "S1", "S2", "S3")) or "EMERGENCY" in scenario or "AFET" in scenario:
        return "emergency"
    if "DAILY" in scenario or "GUNDELIK" in scenario:
        return "daily"
    low = str(run_id or "").lower()
    if "afet" in low or "emergency" in low:
        return "emergency"
    return "daily"


def infer_threshold_from_run(contract: Mapping[str, Any] | None = None, mode: str = "daily") -> int:
    prov = (contract or {}).get("provenance") or {}
    raw = _f(prov.get("access_threshold"))
    if raw is not None and int(round(raw)) in THRESHOLDS_S:
        return int(round(raw))
    return 900 if mode == "emergency" else 600


# ------------------------------------------------------------------ pure ordering helpers
def order_by_robustness(items: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Rule (a) ``saglamlik``: selection frequency descending, missing last, tie-break by id."""
    def key(item: Mapping[str, Any]) -> tuple[int, float, str]:
        freq = _f(item.get("selection_frequency"))
        return (0 if freq is not None else 1, -(freq if freq is not None else 0.0), str(item.get("candidate_id", "")))

    return [dict(x) for x in sorted(items, key=key)]


def greedy_order_by_gain_per_cost(
    candidate_ids: Sequence[str],
    costs: Mapping[str, float | None],
    marginal_gain_fn: Callable[[str, set[str]], float | None],
) -> list[dict[str, Any]]:
    """Rule (b) ``erisim_maliyet``: pure greedy ordering by marginal gain / cost.

    ``marginal_gain_fn(candidate_id, placed_set)`` returns the marginal gain of
    adding ``candidate_id`` given ``placed_set``, or ``None`` if unrouted.
    Candidates with missing/non-positive cost or missing gain are never dropped;
    they are placed after candidates with a valid gain/cost ratio.
    """
    remaining = list(dict.fromkeys(str(cid) for cid in candidate_ids))
    placed: set[str] = set()
    ordered: list[dict[str, Any]] = []

    while remaining:
        best_cid: str | None = None
        best_sort_key: tuple[Any, ...] | None = None
        best_gain: float | None = None
        best_ratio: float | None = None

        for cid in remaining:
            gain = _f(marginal_gain_fn(cid, placed))
            cost = _f(costs.get(cid))
            ratio = (gain / cost) if (gain is not None and cost is not None and cost > 0.0) else None
            if ratio is not None:
                # Prefer highest ratio, then highest gain, then deterministic id
                sort_key = (0, -ratio, -(gain or 0.0), cid)
            elif gain is not None:
                sort_key = (1, 0.0, -gain, cid)
            else:
                sort_key = (2, 0.0, 0.0, cid)

            if best_sort_key is None or sort_key < best_sort_key:
                best_sort_key = sort_key
                best_cid = cid
                best_gain = gain
                best_ratio = ratio

        assert best_cid is not None
        placed.add(best_cid)
        remaining.remove(best_cid)
        ordered.append({
            "candidate_id": best_cid,
            "marginal_wpop_gain": best_gain,
            "marginal_gain_per_cost": best_ratio,
        })
    return ordered


def round_robin_by_district(
    items: Sequence[Mapping[str, Any]],
    district_order: Sequence[str],
) -> list[dict[str, Any]]:
    """Rule (c) ``ilce_dengesi``: round-robin over districts ordered by unmet need, within district by (a)."""
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        ilce = _s(item.get("ilce")) or "__UNKNOWN__"
        buckets[ilce].append(dict(item))

    queues: list[list[dict[str, Any]]] = []
    seen: set[str] = set()
    for ilce in district_order:
        key = _s(ilce)
        if key and key in buckets and key not in seen:
            queues.append(order_by_robustness(buckets[key]))
            seen.add(key)
    for key in sorted(k for k in buckets if k not in seen and k != "__UNKNOWN__"):
        queues.append(order_by_robustness(buckets[key]))
        seen.add(key)
    if "__UNKNOWN__" in buckets and "__UNKNOWN__" not in seen:
        queues.append(order_by_robustness(buckets["__UNKNOWN__"]))

    result: list[dict[str, Any]] = []
    idx = 0
    while any(idx < len(q) for q in queues):
        for q in queues:
            if idx < len(q):
                result.append(q[idx])
        idx += 1
    return result


# ------------------------------------------------------------------ pure packing helper
def pack_candidates_into_phases(
    ordered_candidates: Sequence[Mapping[str, Any]],
    budget_shares: Sequence[float],
    cost_key: str = "cost_proxy",
) -> dict[str, Any]:
    """Pack ordered candidates into budget-constrained phases.

    * Each candidate goes to the first planned phase whose remaining budget fits
      its cost proxy.
    * If a single candidate exceeds every planned phase budget (or cannot fit in
      any remaining planned phase budget due to fragmentation), it gets its own
      dedicated phase with ``overrun=True`` and is never silently dropped.
    * Candidates with missing cost proxy (``None``) are never zero-filled and
      never dropped; they are placed in the first non-locked phase and counted
      via ``cost_missing_count``.
    """
    if not ordered_candidates:
        raise ValueError("Etaplanacak aday listesi boş.")

    shares = [float(s) for s in budget_shares]
    n_planned = len(shares)
    known_costs = [
        val
        for c in ordered_candidates
        if (val := _f(c.get(cost_key))) is not None and val >= 0.0
    ]
    total_cost: float | None = float(sum(known_costs)) if known_costs else None
    eps = 1e-9 * max(1.0, total_cost if total_cost is not None else 1.0)

    phases: list[dict[str, Any]] = []
    for i, share in enumerate(shares):
        budget = (total_cost * share) if total_cost is not None else None
        phases.append({
            "phase": i + 1,
            "budget_share": share,
            "target_budget": budget,
            "remaining": budget,
            "candidates": [],
            "cost": 0.0,
            "has_known_cost": False,
            "cost_missing_count": 0,
            "overrun": False,
            "overrun_reason": None,
            "locked": False,
        })

    for cand in ordered_candidates:
        item = dict(cand)
        c_val = _f(item.get(cost_key))
        if c_val is not None and c_val < 0.0:
            c_val = None

        if c_val is None:
            # Never zero-fill missing cost proxy; place into first open phase.
            target = next((ph for ph in phases[:n_planned] if not ph["locked"]), None)
            if target is None:
                target = phases[0]
            item["cost_missing"] = True
            target["candidates"].append(item)
            target["cost_missing_count"] += 1
            continue

        item["cost_missing"] = False
        placed = False
        for ph in phases[:n_planned]:
            if ph["locked"] or ph["remaining"] is None:
                continue
            if ph["remaining"] + eps >= c_val:
                ph["candidates"].append(item)
                ph["cost"] += c_val
                ph["has_known_cost"] = True
                ph["remaining"] -= c_val
                placed = True
                break

        if not placed:
            exceeds_all_targets = all(
                ph["target_budget"] is not None and c_val > ph["target_budget"] + eps
                for ph in phases[:n_planned]
            )
            reason = "exceeds_phase_budget" if exceeds_all_targets else "residual_overflow"
            if not exceeds_all_targets:
                # Fragmentation residue: the candidate fits a phase budget on its own but no
                # phase has enough left. It joins the open phase with the most budget left
                # (overrun flagged) instead of opening a new, nearly empty phase.
                open_phases = [ph for ph in phases[:n_planned] if not ph["locked"] and ph["remaining"] is not None]
                if open_phases:
                    host = max(open_phases, key=lambda ph: (ph["remaining"], ph["phase"]))
                    host["candidates"].append(item)
                    host["cost"] += c_val
                    host["has_known_cost"] = True
                    host["remaining"] -= c_val
                    host["overrun"] = True
                    host["overrun_reason"] = reason
                    continue
            empty_slot = next(
                (ph for ph in phases[:n_planned] if not ph["locked"] and not ph["candidates"]),
                None,
            )
            if empty_slot is not None:
                empty_slot["candidates"].append(item)
                empty_slot["cost"] = c_val
                empty_slot["has_known_cost"] = True
                empty_slot["remaining"] = (
                    (empty_slot["target_budget"] - c_val) if empty_slot["target_budget"] is not None else 0.0
                )
                empty_slot["overrun"] = True
                empty_slot["overrun_reason"] = reason
                empty_slot["locked"] = True
            else:
                phases.append({
                    "phase": len(phases) + 1,
                    "budget_share": 0.0,
                    "target_budget": 0.0,
                    "remaining": -c_val,
                    "candidates": [item],
                    "cost": c_val,
                    "has_known_cost": True,
                    "cost_missing_count": 0,
                    "overrun": True,
                    "overrun_reason": reason,
                    "locked": True,
                })

    cum_cost = 0.0
    any_cost_seen = False
    out_phases: list[dict[str, Any]] = []
    total_missing = 0

    for idx, ph in enumerate(phases, start=1):
        p_cost = ph["cost"] if ph["has_known_cost"] else None
        if p_cost is not None:
            cum_cost += p_cost
            any_cost_seen = True
        total_missing += ph["cost_missing_count"]

        target_b = ph["target_budget"]
        overrun_amount: float | None = None
        if ph["overrun"] and p_cost is not None:
            overrun_amount = max(0.0, p_cost - (target_b if target_b is not None else 0.0))

        out_phases.append({
            "phase": idx,
            "label_tr": f"{idx}. etap",
            "label_en": f"Phase {idx}",
            "color": phase_color(idx, overrun=bool(ph["overrun"])),
            "budget_share": ph["budget_share"],
            "target_budget": target_b,
            "overrun": bool(ph["overrun"]),
            "overrun_reason": ph["overrun_reason"],
            "overrun_amount": overrun_amount,
            "candidates": ph["candidates"],
            "candidate_ids": [str(c["candidate_id"]) for c in ph["candidates"]],
            "n_candidates": len(ph["candidates"]),
            "phase_cost": p_cost,
            "cumulative_cost": cum_cost if any_cost_seen else None,
            "cost_missing_count": ph["cost_missing_count"],
        })

    return {
        "total_cost_proxy": total_cost,
        "cost_unit": "relative_proxy_only",
        "cost_missing_count": total_missing,
        "n_phases": len(out_phases),
        "n_overrun_phases": sum(1 for p in out_phases if p["overrun"]),
        "phases": out_phases,
    }


# ------------------------------------------------------------------ engine over published runs + ext_sites
class PhasingEngine:
    """Computes exploratory implementation phasing plans on published portfolios."""

    def __init__(self, store: Any, sites: SitesData):
        self.store = store
        self.sites = sites

    def _get_run_and_solution(self, run_id: str, solution_id: str) -> tuple[Any, dict[str, Any]]:
        run = self.store.get(str(run_id))  # raises FinalRunNotFound (LookupError) if missing
        solutions = run.contract.get("pareto_front", {}).get("solutions") or []
        for sol in solutions:
            if sol.get("solution_id") == solution_id:
                return run, sol
        raise SolutionNotFound(f"Koşuda çözüm bulunamadı: {solution_id}")

    def _district_unmet_need(self, mode: str, threshold_s: int) -> list[dict[str, Any]]:
        net = self.sites.network()
        base = net["baseline"][mode]
        d = net["d"]
        w = net["w"]
        unmet_mask = base > float(threshold_s)
        unit_codes = net["unit_codes"]
        units = net["units"]

        pop_by_ilce: Counter[str] = Counter()
        wpop_by_ilce: Counter[str] = Counter()
        unit_ilce = [u.split("|", 1)[0] if "|" in u else u for u in units]
        n_units = len(units)
        unmet_pop_u = np.bincount(unit_codes, weights=np.where(unmet_mask, d, 0.0), minlength=n_units)
        unmet_wpop_u = np.bincount(unit_codes, weights=np.where(unmet_mask, d * w, 0.0), minlength=n_units)
        for u_idx, ilce in enumerate(unit_ilce):
            pop_by_ilce[ilce] += float(unmet_pop_u[u_idx])
            wpop_by_ilce[ilce] += float(unmet_wpop_u[u_idx])

        rows = [
            {"ilce": ilce, "unmet_wpop": wpop_by_ilce[ilce], "unmet_pop": pop_by_ilce[ilce]}
            for ilce in pop_by_ilce
        ]
        rows.sort(key=lambda r: (-r["unmet_wpop"], r["ilce"]))
        return rows

    def _candidate_records(
        self,
        run: Any,
        solution: Mapping[str, Any],
    ) -> list[dict[str, Any]]:
        interventions = solution.get("selected_interventions") or []
        if not interventions:
            raise ValueError("Seçili portföyde müdahale adayı yok (boş portföy).")

        pool = self.sites.pool()
        net = self.sites.network()
        freq_map = {
            str(r.get("candidate_id")): _f(r.get("frequency"))
            for r in (run.contract.get("selection_frequency") or [])
        }
        fac_index = net["fac_index"]

        records: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in interventions:
            cid = str(item.get("candidate_id"))
            if cid in seen:
                continue
            seen.add(cid)
            kind = str(item.get("kind") or "unknown")
            if cid in pool.index:
                r = pool.loc[cid]
                records.append({
                    "candidate_id": cid,
                    "kind": str(r.get("candidate_type") or kind),
                    "ilce": _s(r.get("ilce_key")),
                    "mahalle": _s(r.get("mahalle")),
                    "unit_id": _s(r.get("unit_id")),
                    "area_m2": _f(r.get("area_m2")),
                    "cost_proxy": _f(r.get("q_j")),
                    "selection_frequency": freq_map.get(cid),
                    "audit_class": _s(r.get("audit_class")),
                    "implementation_instrument": _s(item.get("implementation_instrument")) or _s(r.get("implementation_instrument")),
                    "lon": _f(r.get("lon")),
                    "lat": _f(r.get("lat")),
                    "routed": cid in fac_index,
                    "marginal_wpop_gain": None,
                    "marginal_gain_per_cost": None,
                })
            else:
                records.append({
                    "candidate_id": cid,
                    "kind": kind,
                    "ilce": None,
                    "mahalle": None,
                    "unit_id": None,
                    "area_m2": None,
                    "cost_proxy": None,
                    "selection_frequency": freq_map.get(cid),
                    "audit_class": None,
                    "implementation_instrument": _s(item.get("implementation_instrument")),
                    "lon": None,
                    "lat": None,
                    "routed": False,
                    "marginal_wpop_gain": None,
                    "marginal_gain_per_cost": None,
                })
        return records

    def _order_greedy_sites(
        self,
        records: list[dict[str, Any]],
        mode: str,
        threshold_s: int,
    ) -> list[dict[str, Any]]:
        """Greedy ordering on published walking OD using ``ext_sites`` network arrays."""
        net = self.sites.network()
        col, _ = MODES[mode]
        dw = net["d"] * net["w"]
        cur_covered = (net["baseline"][mode] <= float(threshold_s)).copy()
        by_id = {r["candidate_id"]: r for r in records}

        within_nodes: dict[str, np.ndarray | None] = {}
        for cid in by_id:
            rows = self.sites._rows_of(cid, col)
            if rows is None:
                within_nodes[cid] = None
            else:
                nodes, cost = rows
                hit = nodes[cost <= float(threshold_s)]
                within_nodes[cid] = np.unique(hit) if len(hit) else np.empty(0, dtype=np.int32)

        remaining = [r["candidate_id"] for r in records]
        ordered: list[dict[str, Any]] = []

        while remaining:
            dw_uncov = np.where(cur_covered, 0.0, dw)
            best_cid: str | None = None
            best_key: tuple[Any, ...] | None = None
            best_gain: float | None = None
            best_ratio: float | None = None

            for cid in remaining:
                hit = within_nodes[cid]
                gain = float(dw_uncov[hit].sum()) if hit is not None else None
                cost = _f(by_id[cid].get("cost_proxy"))
                ratio = (gain / cost) if (gain is not None and cost is not None and cost > 0.0) else None
                if ratio is not None:
                    sort_key = (0, -ratio, -(gain or 0.0), cid)
                elif gain is not None:
                    sort_key = (1, 0.0, -gain, cid)
                else:
                    sort_key = (2, 0.0, 0.0, cid)

                if best_key is None or sort_key < best_key:
                    best_key = sort_key
                    best_cid = cid
                    best_gain = gain
                    best_ratio = ratio

            assert best_cid is not None
            hit = within_nodes[best_cid]
            if hit is not None and len(hit):
                cur_covered[hit] = True
            remaining.remove(best_cid)
            rec = dict(by_id[best_cid])
            rec["marginal_wpop_gain"] = best_gain
            rec["marginal_gain_per_cost"] = best_ratio
            ordered.append(rec)

        return ordered

    def _order_records(
        self,
        records: list[dict[str, Any]],
        rule: str,
        *,
        mode: str,
        threshold_s: int,
        district_unmet: list[dict[str, Any]],
        custom_order: Any = None,
    ) -> list[dict[str, Any]]:
        if rule == "saglamlik":
            return order_by_robustness(records)
        if rule == "erisim_maliyet":
            return self._order_greedy_sites(records, mode=mode, threshold_s=threshold_s)
        if rule == "ilce_dengesi":
            return round_robin_by_district(records, [d["ilce"] for d in district_unmet])
        if rule == "kullanici":
            if not isinstance(custom_order, list) or not all(isinstance(x, str) for x in custom_order):
                raise ValueError("kullanici kuralı için custom_order (aday kimlik listesi) gereklidir.")
            by_id = {r["candidate_id"]: r for r in records}
            cleaned = [str(x).strip() for x in custom_order]
            if len(set(cleaned)) != len(cleaned):
                raise ValueError("custom_order yinelenen aday kimliği içeremez.")
            unknown = [x for x in cleaned if x not in by_id]
            if unknown:
                raise ValueError(f"custom_order portföyde olmayan aday içeriyor: {', '.join(unknown[:5])}")
            missing = [cid for cid in by_id if cid not in set(cleaned)]
            if missing:
                raise ValueError(f"custom_order portföydeki tüm adayları içermelidir ({len(missing)} aday eksik).")
            return [dict(by_id[cid]) for cid in cleaned]
        raise ValueError(f"Desteklenmeyen kural: {rule!r}")

    def _evaluate_cumulative_phases(
        self,
        packed_phases: list[dict[str, Any]],
        *,
        mode: str,
        threshold_s: int,
        total_portfolio_len: int,
    ) -> None:
        cum_ids: list[str] = []
        last_eval: dict[str, Any] | None = None
        max_picks = max(MAX_PORTFOLIO, total_portfolio_len)

        for ph in packed_phases:
            if ph["candidate_ids"]:
                cum_ids.extend(ph["candidate_ids"])
                try:
                    last_eval = self.sites.evaluate(
                        cum_ids,
                        mode=mode,
                        map_threshold=threshold_s,
                        max_picks=max_picks,
                    )
                    ph["evaluation_failed"] = False
                except ValueError:
                    # e.g. all candidates so far unrouted/non-sketchable: this phase's cumulative
                    # figures are unknown, never the previous phase's numbers carried forward.
                    last_eval = None
                    ph["evaluation_failed"] = True

            if last_eval is not None:
                ph["cumulative_totals"] = last_eval["totals"]
                ph["cumulative_improved_pop"] = last_eval["improved_pop"]
                ph["cumulative_mahalle_changed"] = last_eval["mahalle_changed"]
                ph["cumulative_unrouted"] = last_eval["unrouted"]
            else:
                ph["cumulative_totals"] = [
                    {"threshold_s": t, "minutes": t // 60, "pop_before": None, "pop_after": None, "pop_new": None, "wpop_new": None}
                    for t in THRESHOLDS_S
                ]
                ph["cumulative_improved_pop"] = None
                ph["cumulative_mahalle_changed"] = None
                ph["cumulative_unrouted"] = []

            dist_counts = Counter(c["ilce"] or "Veri yok" for c in ph["candidates"])
            ph["district_counts"] = dict(sorted(dist_counts.items()))
            ph["district_names"] = {k: (_ilce_ad(k) if k != "Veri yok" else k) for k in ph["district_counts"]}
            ph["n_create"] = sum(1 for c in ph["candidates"] if c.get("kind") == "create")
            ph["n_upgrade"] = sum(1 for c in ph["candidates"] if c.get("kind") == "upgrade")

    def _geojson(self, packed_phases: list[dict[str, Any]]) -> dict[str, Any]:
        import geopandas as gpd
        from shapely.geometry import Point, mapping

        pool = self.sites.pool()
        all_ids = [c["candidate_id"] for ph in packed_phases for c in ph["candidates"] if c["candidate_id"] in pool.index]
        geom_map: dict[str, Any] = {}
        if all_ids:
            sub = gpd.GeoSeries(pool.loc[all_ids, "geometry"], crs=5253).to_crs(4326)
            sub = sub.simplify(0.00001, preserve_topology=True)
            for cid, geom in zip(all_ids, sub):
                if geom is not None and not geom.is_empty:
                    geom_map[cid] = mapping(geom)

        features: list[dict[str, Any]] = []
        for ph in packed_phases:
            for order_in_phase, c in enumerate(ph["candidates"], start=1):
                cid = c["candidate_id"]
                geom = geom_map.get(cid)
                if geom is None and c.get("lon") is not None and c.get("lat") is not None:
                    geom = mapping(Point(c["lon"], c["lat"]))
                if geom is None:
                    continue
                features.append({
                    "type": "Feature",
                    "geometry": geom,
                    "properties": {
                        "candidate_id": cid,
                        "kind": c.get("kind"),
                        "ilce": c.get("ilce"),
                        "mahalle": c.get("mahalle"),
                        "cost_proxy": c.get("cost_proxy"),
                        "selection_frequency": c.get("selection_frequency"),
                        "phase": ph["phase"],
                        "phase_label_tr": ph["label_tr"],
                        "phase_label_en": ph["label_en"],
                        "phase_color": ph["color"],
                        "overrun": ph["overrun"],
                        "order_in_phase": order_in_phase,
                        "lon": c.get("lon"),
                        "lat": c.get("lat"),
                    },
                })
        return {"type": "FeatureCollection", "features": features}

    def plan(
        self,
        *,
        run_id: str,
        solution_id: str,
        rule: str = "saglamlik",
        n_phases: int | None = None,
        budget_shares: Sequence[float] | None = None,
        custom_order: Sequence[str] | None = None,
        mode: str | None = None,
        threshold_s: int | None = None,
        include_geojson: bool = True,
    ) -> dict[str, Any]:
        clean_rule = validate_rule(rule)
        shares = resolve_budget_shares(n_phases=n_phases, budget_shares=budget_shares)
        run, solution = self._get_run_and_solution(run_id, solution_id)
        use_mode = validate_mode(mode) if mode is not None else infer_mode_from_run(run_id, run.contract)
        use_thr = validate_threshold(threshold_s) if threshold_s is not None else infer_threshold_from_run(run.contract, use_mode)

        records = self._candidate_records(run, solution)
        district_unmet = self._district_unmet_need(use_mode, use_thr)
        ordered = self._order_records(
            records,
            clean_rule,
            mode=use_mode,
            threshold_s=use_thr,
            district_unmet=district_unmet,
            custom_order=custom_order,
        )
        packed = pack_candidates_into_phases(ordered, shares, cost_key="cost_proxy")
        self._evaluate_cumulative_phases(
            packed["phases"],
            mode=use_mode,
            threshold_s=use_thr,
            total_portfolio_len=len(records),
        )

        out: dict[str, Any] = {
            "run_id": run.run_id,
            "run_title": run.contract.get("title"),
            "solution_id": solution_id,
            "mode": use_mode,
            "access_threshold_s": use_thr,
            "rule": clean_rule,
            "rule_label_tr": RULE_META[clean_rule]["tr"],
            "rule_label_en": RULE_META[clean_rule]["en"],
            "n_phases_requested": len(shares),
            "budget_shares": shares,
            "n_candidates": len(records),
            "ordered_candidate_ids": [r["candidate_id"] for r in ordered],
            "total_cost_proxy": packed["total_cost_proxy"],
            "cost_unit": packed["cost_unit"],
            "cost_missing_count": packed["cost_missing_count"],
            "n_phases": packed["n_phases"],
            "n_overrun_phases": packed["n_overrun_phases"],
            "phases": packed["phases"],
            "district_unmet_need": district_unmet,
        }
        if include_geojson:
            out["geojson"] = self._geojson(packed["phases"])
        return out

    def compare_rules(
        self,
        *,
        run_id: str,
        solution_id: str,
        n_phases: int | None = None,
        budget_shares: Sequence[float] | None = None,
        custom_order: Sequence[str] | None = None,
        mode: str | None = None,
        threshold_s: int | None = None,
    ) -> dict[str, Any]:
        shares = resolve_budget_shares(n_phases=n_phases, budget_shares=budget_shares)
        run, solution = self._get_run_and_solution(run_id, solution_id)
        use_mode = validate_mode(mode) if mode is not None else infer_mode_from_run(run_id, run.contract)
        use_thr = validate_threshold(threshold_s) if threshold_s is not None else infer_threshold_from_run(run.contract, use_mode)

        records = self._candidate_records(run, solution)
        district_unmet = self._district_unmet_need(use_mode, use_thr)

        custom_provided = custom_order is not None
        effective_custom = custom_order if custom_provided else [r["candidate_id"] for r in records]

        curves: dict[str, Any] = {}
        for rkey in RULES:
            ordered = self._order_records(
                records,
                rkey,
                mode=use_mode,
                threshold_s=use_thr,
                district_unmet=district_unmet,
                custom_order=effective_custom,
            )
            packed = pack_candidates_into_phases(ordered, shares, cost_key="cost_proxy")
            self._evaluate_cumulative_phases(
                packed["phases"],
                mode=use_mode,
                threshold_s=use_thr,
                total_portfolio_len=len(records),
            )
            cum_cand = 0
            points = []
            for ph in packed["phases"]:
                cum_cand += ph["n_candidates"]
                by_thr = {t["threshold_s"]: t for t in ph["cumulative_totals"]}
                points.append({
                    "phase": ph["phase"],
                    "label_tr": ph["label_tr"],
                    "label_en": ph["label_en"],
                    "n_candidates": ph["n_candidates"],
                    "cumulative_candidates": cum_cand,
                    "phase_cost": ph["phase_cost"],
                    "cumulative_cost": ph["cumulative_cost"],
                    "overrun": ph["overrun"],
                    "totals": ph["cumulative_totals"],
                    "pop_new_300": by_thr.get(300, {}).get("pop_new"),
                    "pop_new_600": by_thr.get(600, {}).get("pop_new"),
                    "pop_new_900": by_thr.get(900, {}).get("pop_new"),
                    "wpop_new_300": by_thr.get(300, {}).get("wpop_new"),
                    "wpop_new_600": by_thr.get(600, {}).get("wpop_new"),
                    "wpop_new_900": by_thr.get(900, {}).get("wpop_new"),
                })
            curves[rkey] = {
                "rule": rkey,
                "label_tr": RULE_META[rkey]["tr"],
                "label_en": RULE_META[rkey]["en"],
                "custom_order_provided": custom_provided if rkey == "kullanici" else None,
                "n_phases": packed["n_phases"],
                "n_overrun_phases": packed["n_overrun_phases"],
                "points": points,
            }

        return {
            "run_id": run.run_id,
            "run_title": run.contract.get("title"),
            "solution_id": solution_id,
            "mode": use_mode,
            "access_threshold_s": use_thr,
            "n_phases_requested": len(shares),
            "budget_shares": shares,
            "n_candidates": len(records),
            "cost_unit": "relative_proxy_only",
            "custom_order_provided": custom_provided,
            "rule_order": list(RULES),
            "curves": curves,
        }


def plan_to_csv(plan_payload: Mapping[str, Any]) -> str:
    """Serialize a phasing plan payload as UTF-8 BOM CSV (missing values stay blank)."""
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow([
        "run_id",
        "solution_id",
        "rule",
        "mode",
        "phase",
        "phase_label",
        "order_in_phase",
        "order_overall",
        "candidate_id",
        "kind",
        "ilce",
        "mahalle",
        "cost_proxy_relative",
        "selection_frequency",
        "marginal_gain_per_cost",
        "phase_budget_relative",
        "phase_cost_relative",
        "cumulative_cost_relative",
        "overrun",
        "cum_pop_new_5m",
        "cum_pop_new_10m",
        "cum_pop_new_15m",
        "cum_wpop_new_10m",
        "status",
    ])
    overall = 0
    for ph in plan_payload.get("phases") or []:
        by_thr = {t["threshold_s"]: t for t in (ph.get("cumulative_totals") or [])}
        for pos, c in enumerate(ph.get("candidates") or [], start=1):
            overall += 1
            writer.writerow([
                plan_payload.get("run_id", ""),
                plan_payload.get("solution_id", ""),
                plan_payload.get("rule", ""),
                plan_payload.get("mode", ""),
                ph.get("phase"),
                ph.get("label_tr", ""),
                pos,
                overall,
                c.get("candidate_id", ""),
                c.get("kind", ""),
                "" if c.get("ilce") is None else c.get("ilce"),
                "" if c.get("mahalle") is None else c.get("mahalle"),
                "" if c.get("cost_proxy") is None else c.get("cost_proxy"),
                "" if c.get("selection_frequency") is None else c.get("selection_frequency"),
                "" if c.get("marginal_gain_per_cost") is None else c.get("marginal_gain_per_cost"),
                "" if ph.get("target_budget") is None else ph.get("target_budget"),
                "" if ph.get("phase_cost") is None else ph.get("phase_cost"),
                "" if ph.get("cumulative_cost") is None else ph.get("cumulative_cost"),
                "1" if ph.get("overrun") else "0",
                "" if by_thr.get(300, {}).get("pop_new") is None else by_thr[300]["pop_new"],
                "" if by_thr.get(600, {}).get("pop_new") is None else by_thr[600]["pop_new"],
                "" if by_thr.get(900, {}).get("pop_new") is None else by_thr[900]["pop_new"],
                "" if by_thr.get(600, {}).get("wpop_new") is None else by_thr[600]["wpop_new"],
                "exploratory",
            ])
    return buf.getvalue()
