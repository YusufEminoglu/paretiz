"""Park capacity pressure ("Park Kapasite Baskısı") from published allocations.

Read-only and exploratory. For a published final-run solution with a SHA-256
verified allocation parquet (``demand_id, facility_id, flow, cost``) this module
reports, per facility, the persons the model assigned to it against the capacity
the model used, before (status quo ``S0000`` of the same run) and after (the chosen
portfolio). The allocation is the model's capacity-constrained assignment, not an
observed visitor count.

Capacity model (paretiz_core data contract v2 adapter, ``adapters/v2.py``):

* daily role (``gundelik``, capacity scenario ``DAILY``): existing everyday parks of
  ``tf_facilities_existing_daily`` with ``in_daily_supply``; capacity ``K_DAILY`` =
  net area / 10 m² per person (MPYY park norm), persons. Decisions are create
  candidates with ``dK_DAILY`` = area / 10 m² per person.
* emergency role (``afet``, scenario ``S<k>``): ``tf_facilities_existing.K_S<k>`` =
  usable assembly area / m² per person of the scenario (persons); create and
  upgrade candidates open ``dK_S<k>`` when selected. An upgrade candidate is its own
  site with zero current capacity (contract invariant 6), so its whole capacity is
  the gain; its existing park keeps its own ``K``.

Missing or zero capacity → load ratio ``None`` ("Veri yok"); nothing is zero-filled.
"""

from __future__ import annotations

from engine.placenames import district_name as _ilce_ad, mahalle_name as _mahalle_ad

import math
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable

import numpy as np

TF_DIR = Path("03_data_repository") / "02_interim" / "thesis_final"
STATUS_QUO_ID = "S0000"
CAP = {"DAILY": "DAILY", "K_DAILY": "DAILY", "S0_source_convention": "S0", "S1_immediate_assembly": "S1",
       "S2_short_term_shelter": "S2", "S3_extended_shelter": "S3", "S0": "S0", "S1": "S1", "S2": "S2", "S3": "S3"}
FULL_TOL = 0.5          # persons: assigned >= capacity - FULL_TOL counts as full (flows are rounded to 0.01)
CLASSES = ("lt50", "50_90", "90_100", "full")
HIST_EDGES = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
CACHE_SIZE = 12


class CrowdingNotFound(LookupError):
    """Unknown run or solution (404)."""


class CrowdingConflict(RuntimeError):
    """No verified allocation / unsupported run (409)."""


class CrowdingUnavailable(RuntimeError):
    """Source table missing (503)."""


def _f(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _s(value: Any) -> str | None:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return None
    text = str(value)
    return text if text and text.lower() not in {"nan", "none", "<na>"} else None


def load_class(assigned: float, capacity: float | None, tol: float = FULL_TOL) -> tuple[float | None, str | None]:
    """Load ratio and class; ``None`` when the capacity is missing or zero (never divided by 0, never zero-filled)."""
    if capacity is None or not math.isfinite(capacity) or capacity <= 0:
        return None, None
    ratio = assigned / capacity
    if assigned >= capacity - tol:
        return ratio, "full"
    if ratio >= 0.9:
        return ratio, "90_100"
    if ratio >= 0.5:
        return ratio, "50_90"
    return ratio, "lt50"


def facility_loads(alloc: Any, capacity: dict[str, float | None]) -> dict[str, dict[str, Any]]:
    """Per facility: assigned persons Σflow, flow-weighted mean cost, demand nodes served, capacity, load, slack, class.

    ``capacity`` lists every facility the model offered (assigned or not); a facility in
    the allocation but not in ``capacity`` keeps ``capacity=None`` (Veri yok).
    """
    import pandas as pd

    frame = pd.DataFrame({"facility_id": alloc["facility_id"].astype(str).to_numpy(),
                          "demand_id": alloc["demand_id"].astype(str).to_numpy(),
                          "flow": pd.to_numeric(alloc["flow"], errors="coerce").to_numpy(dtype=np.float64),
                          "cost": pd.to_numeric(alloc["cost"], errors="coerce").to_numpy(dtype=np.float64)})
    frame = frame[np.isfinite(frame["flow"]) & (frame["flow"] > 0)]
    frame["fc"] = frame["flow"] * frame["cost"]
    g = frame.groupby("facility_id").agg(assigned=("flow", "sum"), fc=("fc", "sum"), nodes=("demand_id", "nunique"),
                                         cost_known=("cost", lambda s: bool(np.isfinite(s).all())))
    out: dict[str, dict[str, Any]] = {}
    for fid in set(capacity) | set(g.index):
        cap = capacity.get(fid)
        if fid in g.index:
            row = g.loc[fid]
            assigned, nodes = float(row["assigned"]), int(row["nodes"])
            mean_cost = float(row["fc"] / row["assigned"]) if row["cost_known"] and row["assigned"] > 0 else None
        else:
            assigned, nodes, mean_cost = 0.0, 0, None
        ratio, cls = load_class(assigned, cap)
        out[fid] = {"assigned": assigned, "capacity": cap, "load": ratio, "class": cls, "nodes": nodes, "mean_cost_s": mean_cost,
                    "slack": (cap - assigned) if cap is not None else None}
    return out


def histogram(loads: list[float | None], full: list[bool]) -> dict[str, Any]:
    """Counts of facilities per 10 % load bin (full parks counted separately); missing load → own count."""
    counts = [0] * (len(HIST_EDGES) - 1)
    n_full = n_missing = 0
    for ratio, is_full in zip(loads, full):
        if ratio is None:
            n_missing += 1
            continue
        if is_full:
            n_full += 1
            continue
        k = min(int(ratio * 10), len(counts) - 1)
        counts[k] += 1
    return {"edges": list(HIST_EDGES), "counts": counts, "full": n_full, "missing": n_missing}


class CrowdingData:
    """Capacity tables (per role and scenario) + per (run, solution) facility loads, cached."""

    def __init__(self, thesis_root: Path, equity: Callable[[], Any]):
        self.root = Path(thesis_root)
        self._equity = equity
        self._lock = threading.RLock()
        self._tables: dict[tuple[str, str], dict[str, Any]] = {}
        self._cache: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()

    def equity(self) -> Any:
        return self._equity()

    def _tf(self, name: str) -> Path:
        path = self.root / TF_DIR / name
        if not path.is_file():
            raise CrowdingUnavailable(f"Kaynak tablo yok: {(TF_DIR / name).as_posix()}")
        return path

    def inputs(self) -> list[str]:
        return [f"{TF_DIR.as_posix()}/tf_facilities_existing_daily.parquet (K_DAILY, in_daily_supply)",
                f"{TF_DIR.as_posix()}/tf_facilities_existing.parquet (K_S0..K_S3)",
                f"{TF_DIR.as_posix()}/tf_candidates.parquet (dK_DAILY, dK_S0..dK_S3)",
                f"{TF_DIR.as_posix()}/tf_demand_nodes.parquet",
                "data/paper01/a01_fur_mahalle.parquet",
                "<final_run>/allocations/<solution>.parquet (SHA-256 doğrulandı)"]

    # ------------------------------------------------------------ model
    @staticmethod
    def model_of(run: Any) -> dict[str, Any]:
        pv = run.contract.get("provenance") or {}
        scen = str(pv.get("scenario") or "")
        S = CAP.get(scen)
        if S is None:
            low = run.run_id.lower()
            S = "DAILY" if "gundelik" in low else None
        if S is None:
            raise CrowdingConflict(f"Koşunun kapasite senaryosu okunamadı ({scen or 'boş'}).")
        role = "gundelik" if S == "DAILY" else "afet"
        return {"role": role, "scenario": scen or S, "S": S, "existing_col": f"K_{S}", "candidate_col": f"dK_{S}",
                "existing_table": "tf_facilities_existing_daily (in_daily_supply)" if role == "gundelik" else "tf_facilities_existing",
                "decisions": "create" if role == "gundelik" else "create + upgrade",
                "unit": "kişi", "unit_en": "persons",
                "rule_tr": ("K_DAILY = net alan / 10 m² kişi başı (MPYY park normu)" if role == "gundelik"
                            else f"K_{S} = senaryo {S} kullanılabilir toplanma alanı / kişi başı m² (A05)"),
                "rule_en": ("K_DAILY = net area / 10 m² per person (MPYY park norm)" if role == "gundelik"
                            else f"K_{S} = usable assembly area of scenario {S} / m² per person (A05)"),
                "profile": pv.get("profile"), "access_threshold_s": _f(pv.get("access_threshold"))}

    def tables(self, role: str, S: str) -> dict[str, Any]:
        key = (role, S)
        if key in self._tables:
            return self._tables[key]
        with self._lock:
            if key in self._tables:
                return self._tables[key]
            import geopandas as gpd

            if role == "gundelik":
                ex = gpd.read_parquet(self._tf("tf_facilities_existing_daily.parquet"),
                                      columns=["facility_id", "name_src", "type_key", "unit_id", "ilce_key", "net_area_m2", "K_DAILY",
                                               "in_daily_supply", "geometry"])
                ex = ex[ex["in_daily_supply"].fillna(False).astype(bool)]
            else:
                ex = gpd.read_parquet(self._tf("tf_facilities_existing.parquet"),
                                      columns=["facility_id", "name_src", "type_key", "unit_id", "ilce_key", "net_area_m2", f"K_{S}", "geometry"])
            ex = ex.to_crs(epsg=5253).reset_index(drop=True)
            cand_cols = ["candidate_id", "candidate_type", "os_id", "unit_id", "ilce_key", "area_m2", "geometry"]
            cand = gpd.read_parquet(self._tf("tf_candidates.parquet"), columns=cand_cols + [f"dK_{S}"]).to_crs(epsg=5253)
            if role == "gundelik":
                cand = cand[cand["candidate_type"] == "create"]
            cand = cand.reset_index(drop=True)
            pts_e = ex.geometry.representative_point().to_crs(epsg=4326)
            pts_c = cand.geometry.representative_point().to_crs(epsg=4326)
            info: dict[str, dict[str, Any]] = {}
            for r, x, y in zip(ex.itertuples(index=False), pts_e.x, pts_e.y):
                info[str(r.facility_id)] = {"kind": "existing", "name": _s(r.name_src), "type": _s(r.type_key), "unit_id": _s(r.unit_id),
                                            "ilce": _s(r.ilce_key), "area_m2": _f(r.net_area_m2),
                                            "capacity": _f(getattr(r, f"K_{S}")), "lon": round(float(x), 6), "lat": round(float(y), 6),
                                            "os_id": None}
            for r, x, y in zip(cand.itertuples(index=False), pts_c.x, pts_c.y):
                info[str(r.candidate_id)] = {"kind": str(r.candidate_type), "name": None, "type": None, "unit_id": _s(r.unit_id),
                                             "ilce": _s(r.ilce_key), "area_m2": _f(r.area_m2),
                                             "capacity": _f(getattr(r, f"dK_{S}")), "lon": round(float(x), 6), "lat": round(float(y), 6),
                                             "os_id": _s(r.os_id)}
            self._tables[key] = {"info": info, "existing_ids": [str(x) for x in ex["facility_id"]]}
            return self._tables[key]

    # ------------------------------------------------------------ per solution
    def solution_loads(self, run: Any, solution_id: str, model: dict[str, Any]) -> dict[str, Any]:
        eq = self.equity()
        sol = eq.solution(run, solution_id)
        alloc, meta = eq.load_allocation(run, solution_id)
        tab = self.tables(model["role"], model["S"])
        info = tab["info"]
        selected = [str(i.get("candidate_id")) for i in sol.get("selected_interventions") or []]
        capacity: dict[str, float | None] = {fid: info[fid]["capacity"] for fid in tab["existing_ids"]}
        for cid in selected:
            capacity[cid] = info[cid]["capacity"] if cid in info else None
        loads = facility_loads(alloc, capacity)
        unknown = sorted(f for f in loads if f not in info)
        flows = alloc[["demand_id", "facility_id", "flow"]].copy()
        flows["demand_id"] = flows["demand_id"].astype(str)
        flows["facility_id"] = flows["facility_id"].astype(str)
        return {"loads": loads, "selected": selected, "file": meta, "flows": flows, "unknown_facilities": unknown,
                "unserved_contract": _f((sol.get("assignment_summary") or {}).get("unserved_demand"))}

    def evaluate(self, run_id: str, solution_id: str | None = None) -> dict[str, Any]:
        eq = self.equity()
        from engine.ext_equity import EquityConflict, EquityNotFound

        try:
            run = eq.run(run_id)
            sid = solution_id or STATUS_QUO_ID
            eq.solution(run, sid)
        except EquityNotFound as exc:
            raise CrowdingNotFound(str(exc)) from exc
        key = (run.run_id, str(run.entry.get("contract_sha256") or ""), sid)
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return hit
        model = self.model_of(run)
        try:
            after = self.solution_loads(run, sid, model)
            before = after if sid == STATUS_QUO_ID else self.solution_loads(run, STATUS_QUO_ID, model)
        except EquityNotFound as exc:
            raise CrowdingNotFound(str(exc)) from exc
        except EquityConflict as exc:
            raise CrowdingConflict(str(exc)) from exc
        out = self._compose(run, sid, model, before, after)
        with self._lock:
            self._cache[key] = out
            while len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
        return out

    def _compose(self, run: Any, sid: str, model: dict[str, Any], before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
        info = self.tables(model["role"], model["S"])["info"]
        nodes = self.equity().nodes()
        d = nodes["d"]
        selected = set(after["selected"])
        rows = []
        for fid in sorted(set(before["loads"]) | set(after["loads"])):
            b, a = before["loads"].get(fid), after["loads"].get(fid)
            meta = info.get(fid, {})
            kind = meta.get("kind") or ("existing" if fid.startswith("OS") else None)
            rows.append({
                "facility_id": fid, "kind": kind, "name": meta.get("name"), "ilce": meta.get("ilce"), "unit_id": meta.get("unit_id"),
                "ilce_ad": _ilce_ad(meta.get("ilce")), "mahalle_ad": _mahalle_ad(meta.get("unit_id")),
                "os_id": meta.get("os_id"), "lon": meta.get("lon"), "lat": meta.get("lat"), "in_portfolio": fid in selected,
                "new_site": b is None and a is not None,
                "assigned_before": b["assigned"] if b else None, "assigned_after": a["assigned"] if a else None,
                "capacity_before": b["capacity"] if b else None, "capacity_after": a["capacity"] if a else None,
                "capacity_gain": (a["capacity"] if a and a["capacity"] is not None else 0.0) - (b["capacity"] if b and b["capacity"] is not None else 0.0)
                if (a and a["capacity"] is not None) or (b and b["capacity"] is not None) else None,
                "load_before": b["load"] if b else None, "load_after": a["load"] if a else None,
                "class_before": b["class"] if b else None, "class_after": a["class"] if a else None,
                "slack_before": b["slack"] if b else None, "slack_after": a["slack"] if a else None,
                "nodes_before": b["nodes"] if b else None, "nodes_after": a["nodes"] if a else None,
                "mean_cost_before_s": b["mean_cost_s"] if b else None, "mean_cost_after_s": a["mean_cost_s"] if a else None,
            })

        def totals(state: dict[str, Any]) -> dict[str, Any]:
            loads = state["loads"]
            assigned = sum(v["assigned"] for v in loads.values())
            caps = [v["capacity"] for v in loads.values() if v["capacity"] is not None]
            by = {c: 0 for c in CLASSES}
            sat_assigned = 0.0
            for v in loads.values():
                if v["class"]:
                    by[v["class"]] += 1
                if v["class"] == "full":
                    sat_assigned += v["assigned"]
            served_contract = float(d.sum()) - state["unserved_contract"] if state["unserved_contract"] is not None else None
            return {"facilities": len(loads), "facilities_with_flow": sum(1 for v in loads.values() if v["assigned"] > 0),
                    "capacity_missing": sum(1 for v in loads.values() if v["capacity"] is None or v["capacity"] <= 0),
                    "assigned": assigned, "capacity_total": float(sum(caps)) if caps else None,
                    "by_class": by, "assigned_in_full_parks": sat_assigned,
                    "share_assigned_in_full_parks": sat_assigned / assigned if assigned > 0 else None,
                    "demand_total": float(d.sum()), "served_contract": served_contract,
                    "served_check_diff": (assigned - served_contract) if served_contract is not None else None,
                    "unknown_facilities": len(state["unknown_facilities"]),
                    "histogram": histogram([v["load"] for v in loads.values()], [v["class"] == "full" for v in loads.values()])}

        for r in rows:  # compact payload: persons to 0.01, ratios to 1e-4, seconds to 0.1 (flows are stored to 0.01)
            for k, v in list(r.items()):
                if isinstance(v, float) and k not in ("lon", "lat"):
                    r[k] = round(v, 4 if k.startswith("load") else 1 if k.startswith("mean_cost") else 2)
        tb, ta = totals(before), totals(after)
        mahalle = self._mahalle(before, after, nodes)
        sat = sorted((r for r in rows if r["class_after"] == "full"), key=lambda r: -(r["assigned_after"] or 0))
        return {"run_id": run.run_id, "solution_id": sid, "status_quo_id": STATUS_QUO_ID, "title": run.contract.get("title"),
                "contract_sha256": run.entry.get("contract_sha256"), "model": model,
                "files": {"before": before["file"], "after": after["file"]}, "is_status_quo": sid == STATUS_QUO_ID,
                "totals_before": tb, "totals_after": ta, "portfolio_size": len(selected),
                "facilities": rows, "saturated_after": sat[:200], "saturated_after_count": len(sat),
                "mahalle": mahalle, "full_tolerance_persons": FULL_TOL}

    def _mahalle(self, before: dict[str, Any], after: dict[str, Any], nodes: dict[str, Any]) -> list[dict[str, Any]]:
        """Share of residents assigned to full parks, per mahalle (Σ flow to full parks / Σ d_n of its nodes)."""
        import pandas as pd

        index = pd.Index(nodes["ids"])
        uc, n_units, d = nodes["unit_codes"], len(nodes["units"]), nodes["d"]
        pop = np.bincount(uc, weights=d, minlength=n_units)

        def per_unit(state: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
            fl = state["flows"]
            full = {f for f, v in state["loads"].items() if v["class"] == "full"}
            pos = index.get_indexer(fl["demand_id"])
            ok = pos >= 0
            flow = pd.to_numeric(fl["flow"], errors="coerce").to_numpy(np.float64)
            ok &= np.isfinite(flow)
            is_full = fl["facility_id"].isin(full).to_numpy()
            units = uc[pos[ok]]
            assigned = np.bincount(units, weights=flow[ok], minlength=n_units)
            in_full = np.bincount(units, weights=np.where(is_full[ok], flow[ok], 0.0), minlength=n_units)
            return assigned, in_full

        ab, fb = per_unit(before)
        aa, fa = per_unit(after)
        mah = {}
        try:
            fc = self.equity().sites.mahalle_fc()
            for f in fc["features"]:
                p = f["properties"]
                mah[str(p.get("unit_id"))] = (p.get("ilce_key"), p.get("mahalle_key"))
        except Exception:  # noqa: BLE001 - names are optional
            pass
        rows = []
        for i, unit in enumerate(nodes["units"]):
            if pop[i] <= 0:
                sb = sa = None
            else:
                sb, sa = fb[i] / pop[i], fa[i] / pop[i]
            ilce, mk = mah.get(unit, (None, None))
            rows.append({"unit_id": unit, "ilce": ilce, "mahalle": mk, "ilce_ad": _ilce_ad(ilce), "mahalle_ad": _mahalle_ad(unit, mk, ilce),
                         "pop": float(pop[i]),
                         "assigned_before": float(ab[i]), "assigned_after": float(aa[i]),
                         "in_full_before": float(fb[i]), "in_full_after": float(fa[i]),
                         "share_full_before": sb, "share_full_after": sa,
                         "delta_pp": (sa - sb) * 100 if sb is not None else None})
        return rows


def facilities_csv(result: dict[str, Any]) -> str:
    import csv
    import io

    cols = ["facility_id", "kind", "name", "ilce", "unit_id", "os_id", "in_portfolio", "new_site", "capacity_before", "capacity_after",
            "capacity_gain", "assigned_before", "assigned_after", "load_before", "load_after", "class_before", "class_after",
            "slack_before", "slack_after", "nodes_before", "nodes_after", "mean_cost_before_s", "mean_cost_after_s", "lon", "lat"]
    buf = io.StringIO()
    buf.write("﻿")
    w = csv.writer(buf)
    w.writerow(["# run_id", result["run_id"], "solution_id", result["solution_id"], "capacity", result["model"]["existing_col"],
                result["model"]["candidate_col"], "unit", "persons", "status", "exploratory (model assignment, not visitor counts)"])
    w.writerow(cols)
    for r in result["facilities"]:
        w.writerow(["" if r.get(c) is None else r.get(c) for c in cols])
    return buf.getvalue()
