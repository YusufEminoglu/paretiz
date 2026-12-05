"""Implementability reading of published portfolios ("Uygulanabilirlik").

Read-only and exploratory. For a published final-run portfolio, and for every
portfolio of the same Pareto front, this module summarises the implementation
evidence the platform already carries for each selected candidate
(data contract v2 ``tf_candidates``):

* audit class (``audit_class``: model_eligible / conditional_review /
  data_insufficient / hard_exclusion) and its reasons;
* ownership evidence class (``ownership_class``) and the area share where
  acquisition is likely (``own_acquisition_likely_share``);
* implementation instrument (rules R1–R5; the run's own value from the result
  contract wins over the table value);
* scenario flags (soft soil ZE, fault < 100 m, liquefaction ≥ 0.5, coastal band);
* cost proxy components ``q_dev``, ``q_acq``, ``q_clear`` re-weighted with the
  run's own cost model (``c_acq``, ``c_clear`` from the contract manifest).

Each candidate gets one evidence class (first matching rule):

1. ``review``  – "İnceleme gerektirir": audit class other than model_eligible, or a scenario flag;
2. ``process`` – "Arazi edinimi veya plan süreci gerektirir": acquisition-likely or mixed ownership,
   or an instrument that is a land/plan process (md.10 expropriation, md.18 DOP, plan amendment);
3. ``verify``  – "Tescil doğrulanmalı": unregistered / likely public land;
4. ``public``  – "Kamu mülkiyeti kanıtı": public-ownership evidence with provision from public land.

The class is an evidence summary, never a feasibility verdict: nothing is called
infeasible unless the contract's own constraint audit says so, and that audit is
reported verbatim. Missing values stay ``None`` ("Veri yok").
"""

from __future__ import annotations

from engine.placenames import district_name as _ilce_ad, mahalle_name as _mahalle_ad

import csv
import io
import json
import math
import threading
from pathlib import Path
from typing import Any

import numpy as np

TF_DIR = Path("03_data_repository") / "02_interim" / "thesis_final"
CLASSES = ("review", "process", "verify", "public")
REVIEW_AUDIT = {"conditional_review", "data_insufficient", "hard_exclusion"}
PROCESS_OWNERSHIP = {"acquisition_likely", "mixed"}
PROCESS_INSTRUMENTS = {"imar_programi_kamulastirma_md10", "duzenleme_ortakligi_md18", "plan_degisikligi_gerekli"}
FLAG_COLUMNS = (("scen_soft_soil_ZE", "soft_soil_ze"), ("scen_fault_within_100m", "fault_100m"),
                ("scen_liquefaction_ge_0_5", "liquefaction"))
FRONT_METRICS = ("n_candidates", "cost_total", "share_n_process_ownership", "share_cost_acquisition",
                 "share_n_review", "share_n_flagged", "share_n_public_evidence", "share_n_plan_amendment",
                 "share_area_acquisition")
RISK_COLUMNS = ["candidate_id", "kind", "ilce_key", "unit_id", "ilce_ad", "mahalle_ad", "impl_class", "reasons", "audit_class", "audit_reasons",
                "ownership_class", "acquisition_area_share", "implementation_instrument", "instrument_source",
                "flags", "area_m2", "cost_total", "cost_dev", "cost_acq", "cost_clear", "lon", "lat"]


class FeasibleNotFound(LookupError):
    """Unknown run or solution (HTTP 404)."""


class FeasibleUnavailable(RuntimeError):
    """A required source table is missing (HTTP 503)."""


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


def _ratio(num: float, den: float) -> float | None:
    return float(num / den) if den > 0 else None


def candidate_flags(row: dict[str, Any]) -> list[str]:
    flags = [key for column, key in FLAG_COLUMNS if bool(row.get(column))]
    band = row.get("scen_coastal_band")
    try:
        if band is not None and int(band) > 0:
            flags.append(f"coastal_band_{int(band)}")
    except (TypeError, ValueError):
        pass
    return flags


def classify(audit: str | None, ownership: str | None, instrument: str | None, flags: list[str]) -> tuple[str | None, list[str]]:
    """Evidence class and reason keys. ``None`` when no evidence is available at all."""
    reasons: list[str] = []
    if audit in REVIEW_AUDIT:
        reasons.append(f"audit:{audit}")
    reasons += [f"flag:{f}" for f in flags]
    if ownership in PROCESS_OWNERSHIP:
        reasons.append(f"own:{ownership}")
    if instrument in PROCESS_INSTRUMENTS:
        reasons.append(f"instr:{instrument}")
    if ownership == "unregistered_or_public_likely":
        reasons.append("own:unregistered_or_public_likely")
    if audit is None and ownership is None and instrument is None:
        return None, ["no_data"]
    if audit in REVIEW_AUDIT or flags:
        return "review", reasons
    if ownership in PROCESS_OWNERSHIP or instrument in PROCESS_INSTRUMENTS:
        return "process", reasons
    if ownership == "unregistered_or_public_likely" or ownership is None:
        return "verify", reasons or ["own:missing"]
    return "public", reasons


def breakdown(items: list[dict[str, Any]], key: str, total_cost: float) -> list[dict[str, Any]]:
    """Count and cost-proxy shares per value of ``key`` (missing value → "veri_yok" group, never dropped)."""
    groups: dict[str, dict[str, float]] = {}
    for item in items:
        values = item.get(key)
        values = values if isinstance(values, list) else [values]
        for value in values or [None]:
            g = groups.setdefault(value if value is not None else "veri_yok", {"n": 0, "cost": 0.0, "cost_known": 0})
            g["n"] += 1
            if item.get("cost_total") is not None:
                g["cost"] += item["cost_total"]
                g["cost_known"] += 1
    n = len(items)
    return sorted(({"value": k, "n": int(v["n"]), "share_n": _ratio(v["n"], n),
                    "cost": v["cost"] if v["cost_known"] else None,
                    "share_cost": _ratio(v["cost"], total_cost) if v["cost_known"] else None}
                   for k, v in groups.items()), key=lambda r: (-r["n"], str(r["value"])))


def portfolio_metrics(items: list[dict[str, Any]]) -> dict[str, float | None]:
    n = len(items)
    cost = sum(i["cost_total"] for i in items if i.get("cost_total") is not None)
    acq = sum(i["cost_acq"] for i in items if i.get("cost_acq") is not None)
    area = sum(i["area_m2"] for i in items if i.get("area_m2") is not None and i.get("acquisition_area_share") is not None)
    area_acq = sum(i["area_m2"] * i["acquisition_area_share"] for i in items
                   if i.get("area_m2") is not None and i.get("acquisition_area_share") is not None)
    return {
        "n_candidates": float(n),
        "cost_total": cost if n else None,
        "share_n_process_ownership": _ratio(sum(1 for i in items if i.get("ownership_class") in PROCESS_OWNERSHIP), n),
        "share_cost_acquisition": _ratio(acq, cost),
        "share_n_review": _ratio(sum(1 for i in items if i.get("audit_class") in REVIEW_AUDIT), n),
        "share_n_flagged": _ratio(sum(1 for i in items if i.get("flags")), n),
        "share_n_public_evidence": _ratio(sum(1 for i in items if i.get("ownership_class") == "public_evidence"), n),
        "share_n_plan_amendment": _ratio(sum(1 for i in items if i.get("implementation_instrument") == "plan_degisikligi_gerekli"), n),
        "share_area_acquisition": _ratio(area_acq, area),
    }


def compare_to_front(value: float | None, front_values: list[float | None]) -> dict[str, Any]:
    vals = np.asarray([v for v in front_values if v is not None], dtype=np.float64)
    if not len(vals):
        return {"value": value, "front_median": None, "front_p10": None, "front_p90": None, "share_at_or_below": None, "front_n": 0}
    return {
        "value": value,
        "front_median": float(np.median(vals)), "front_p10": float(np.percentile(vals, 10)), "front_p90": float(np.percentile(vals, 90)),
        "share_at_or_below": float((vals <= value + 1e-12).mean()) if value is not None else None,
        "front_n": int(len(vals)),
    }


class FeasibleData:
    """Lazily loaded candidate evidence + per-run cost model and front distribution (cached per contract digest)."""

    def __init__(self, thesis_root: Path, store: Any):
        self.root = Path(thesis_root).resolve()
        self.store = store
        self._lock = threading.RLock()
        self._cand: dict[str, dict[str, Any]] | None = None
        self._cost_models: dict[tuple[str, str], dict[str, Any]] = {}
        self._fronts: dict[tuple[str, str, str], dict[str, Any]] = {}

    def inputs(self) -> list[str]:
        return [f"{TF_DIR.as_posix()}/tf_candidates.parquet", "<published_run>/result_contract.json (manifest.cost_model, pareto_solutions)"]

    # ---------------------------------------------------------------- candidates
    def candidates(self) -> dict[str, dict[str, Any]]:
        if self._cand is not None:
            return self._cand
        with self._lock:
            if self._cand is not None:
                return self._cand
            path = self.root / TF_DIR / "tf_candidates.parquet"
            if not path.is_file():
                raise FeasibleUnavailable(f"Kaynak tablo yok: {TF_DIR.as_posix()}/tf_candidates.parquet")
            import geopandas as gpd

            cols = ["candidate_id", "candidate_type", "unit_id", "ilce_key", "area_m2", "audit_class", "audit_reasons",
                    "ownership_class", "own_acquisition_likely_share", "implementation_instrument", "implementation_instrument_rule",
                    "q_dev", "q_acq", "q_clear", "q_j", "scen_coastal_band", "scen_soft_soil_ZE", "scen_fault_within_100m",
                    "scen_liquefaction_ge_0_5", "geometry"]
            frame = gpd.read_parquet(path, columns=cols)
            pts = frame.geometry.representative_point().to_crs(epsg=4326)
            frame = frame.drop(columns="geometry")
            frame["lon"], frame["lat"] = pts.x.round(6).to_numpy(), pts.y.round(6).to_numpy()
            out: dict[str, dict[str, Any]] = {}
            for rec in frame.to_dict(orient="records"):
                out[str(rec["candidate_id"])] = rec
            self._cand = out
            return out

    # ---------------------------------------------------------------- runs
    def run(self, run_id: str) -> Any:
        from engine.final_runs import FinalRunNotFound

        try:
            return self.store.get(run_id)
        except FinalRunNotFound as exc:
            raise FeasibleNotFound(f"Yayımlanmış koşu yok: {run_id}") from exc

    @staticmethod
    def digest(run: Any) -> str:
        return str(run.entry.get("contract_sha256") or "")

    def cost_model(self, run: Any) -> dict[str, Any]:
        key = (run.run_id, self.digest(run))
        if key in self._cost_models:
            return self._cost_models[key]
        model: dict[str, Any] = {}
        try:
            raw = json.loads((self.store.published_dir / run.entry["contract_path"]).read_text(encoding="utf-8"))
            model = ((raw.get("manifest") or {}).get("cost_model")) or {}
        except (OSError, ValueError, KeyError):
            model = {}
        c_acq, c_clear = _f(model.get("c_acq")), _f(model.get("c_clear"))
        info = {"c_acq": c_acq if c_acq is not None else 1.0, "c_clear": c_clear if c_clear is not None else 1.0,
                "from_contract": bool(model), "unit": model.get("unit"), "formula": model.get("formula"),
                "calibration_status": model.get("calibration_status")}
        self._cost_models[key] = info
        return info

    def _solution(self, run: Any, solution_id: str) -> dict[str, Any]:
        for sol in run.contract["pareto_front"]["solutions"]:
            if sol["solution_id"] == solution_id:
                return sol
        raise FeasibleNotFound(f"Koşuda böyle bir çözüm yok: {solution_id}")

    def items(self, run: Any, sol: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
        """Evidence rows for the selected candidates; ids absent from the table are returned separately."""
        cand = self.candidates()
        cm = self.cost_model(run)
        out, missing = [], []
        for inter in sol.get("selected_interventions") or []:
            cid = str(inter["candidate_id"])
            row = cand.get(cid)
            if row is None:
                missing.append(cid)
                continue
            table_instr = _s(row.get("implementation_instrument"))
            run_instr = _s(inter.get("implementation_instrument"))
            instrument = run_instr or table_instr
            flags = candidate_flags(row)
            audit, ownership = _s(row.get("audit_class")), _s(row.get("ownership_class"))
            cls, reasons = classify(audit, ownership, instrument, flags)
            dev, acq, clear = _f(row.get("q_dev")), _f(row.get("q_acq")), _f(row.get("q_clear"))
            acq_w = acq * cm["c_acq"] if acq is not None else None
            clear_w = clear * cm["c_clear"] if clear is not None else None
            total = dev + acq_w + clear_w if None not in (dev, acq_w, clear_w) else None
            out.append({
                "candidate_id": cid, "kind": _s(row.get("candidate_type")), "ilce_key": _s(row.get("ilce_key")),
                "unit_id": _s(row.get("unit_id")), "ilce_ad": _ilce_ad(_s(row.get("ilce_key"))), "mahalle_ad": _mahalle_ad(_s(row.get("unit_id"))),
                "area_m2": _f(row.get("area_m2")),
                "audit_class": audit, "audit_reasons": _s(row.get("audit_reasons")), "ownership_class": ownership,
                "acquisition_area_share": _f(row.get("own_acquisition_likely_share")),
                "implementation_instrument": instrument,
                "instrument_source": "result_contract" if run_instr else ("tf_candidates" if table_instr else None),
                "instrument_rule": _s(row.get("implementation_instrument_rule")) if instrument == table_instr else None,
                "flags": flags, "impl_class": cls, "reasons": reasons,
                "cost_dev": dev, "cost_acq": acq_w, "cost_clear": clear_w, "cost_total": total,
                "lon": _f(row.get("lon")), "lat": _f(row.get("lat")),
            })
        return out, missing

    def front(self, run_id: str) -> dict[str, Any]:
        run = self.run(run_id)
        key = (run.run_id, self.digest(run), "front")
        if key in self._fronts:
            return self._fronts[key]
        values: dict[str, list[float | None]] = {m: [] for m in FRONT_METRICS}
        class_counts = {c: 0 for c in CLASSES}
        n_solutions, n_missing = 0, 0
        for sol in run.contract["pareto_front"]["solutions"]:
            items, missing = self.items(run, sol)
            n_missing += len(missing)
            if not items:
                continue
            n_solutions += 1
            met = portfolio_metrics(items)
            for m in FRONT_METRICS:
                values[m].append(met[m])
            for it in items:
                if it["impl_class"] in class_counts:
                    class_counts[it["impl_class"]] += 1
        summary = {m: compare_to_front(None, values[m]) for m in FRONT_METRICS}
        res = {"run_id": run.run_id, "solutions_with_candidates": n_solutions,
               "solutions_total": len(run.contract["pareto_front"]["solutions"]),
               "candidate_ids_missing": n_missing, "metrics": summary, "values": values,
               "class_selections": class_counts}
        with self._lock:
            self._fronts[key] = res
        return res

    # ---------------------------------------------------------------- payloads
    def status(self) -> dict[str, Any]:
        runs = []
        for row in self.store.summaries():
            if row.get("load_error"):
                continue
            runs.append({"run_id": row["run_id"], "title": row.get("title"), "solutions": row.get("solution_count"),
                         "research_result_ready": bool((row.get("readiness") or {}).get("research_result_ready")),
                         "superseded": bool(row.get("superseded"))})
        runs.sort(key=lambda r: r["run_id"], reverse=True)
        runs.sort(key=lambda r: ("assembled" not in r["run_id"], not r["research_result_ready"], r["superseded"]))
        return {"runs": runs, "classes": list(CLASSES)}

    def solutions(self, run_id: str) -> dict[str, Any]:
        run = self.run(run_id)
        rows = [{"solution_id": s["solution_id"], "n_selected": len(s.get("selected_interventions") or []),
                 "objectives": s.get("objective_values") or {}, "feasible": bool(s.get("feasible"))}
                for s in run.contract["pareto_front"]["solutions"]]
        return {"run_id": run.run_id, "solutions": rows}

    def portfolio(self, run_id: str, solution_id: str) -> dict[str, Any]:
        run = self.run(run_id)
        sol = self._solution(run, solution_id)
        items, missing = self.items(run, sol)
        met = portfolio_metrics(items)
        total_cost = met["cost_total"] or 0.0
        front = self.front(run_id)
        comparison = {m: compare_to_front(met[m], front["values"][m]) for m in FRONT_METRICS}
        dev = sum(i["cost_dev"] for i in items if i.get("cost_dev") is not None)
        acq = sum(i["cost_acq"] for i in items if i.get("cost_acq") is not None)
        clear = sum(i["cost_clear"] for i in items if i.get("cost_clear") is not None)
        districts: dict[str, dict[str, Any]] = {}
        for it in items:
            d = districts.setdefault(it["ilce_key"] or "veri_yok", {"ilce_key": it["ilce_key"], "ilce_ad": _ilce_ad(it["ilce_key"]),
                                                                     "n": 0, "cost": 0.0, "cost_acq": 0.0,
                                                                     **{f"n_{c}": 0 for c in CLASSES}})
            d["n"] += 1
            # unknown costs are counted, never added as 0
            if it["cost_total"] is None:
                d["cost_missing"] = d.get("cost_missing", 0) + 1
            else:
                d["cost"] += it["cost_total"]
            if it["cost_acq"] is not None:
                d["cost_acq"] += it["cost_acq"]
            if it["impl_class"] in CLASSES:
                d[f"n_{it['impl_class']}"] += 1
        district_rows = []
        for d in districts.values():
            d["share_cost_acquisition"] = _ratio(d["cost_acq"], d["cost"])
            d["share_cost_of_portfolio"] = _ratio(d["cost"], total_cost)
            district_rows.append(d)
        district_rows.sort(key=lambda r: (-r["n"], str(r["ilce_key"])))
        order = {c: i for i, c in enumerate(CLASSES)}
        risk = sorted((i for i in items if i["impl_class"] in ("review", "process", "verify") or i["impl_class"] is None),
                      key=lambda i: (order.get(i["impl_class"], 9), -(i["cost_total"] or 0.0), i["candidate_id"]))
        return {
            "run_id": run.run_id, "solution_id": solution_id,
            "constraint_audit": {"passed": bool(sol.get("feasible")), "checks": sol.get("constraint_audit") or {}},
            "cost_model": self.cost_model(run),
            "totals": {"n_candidates": len(items), "candidate_ids_missing": missing, "cost_total": met["cost_total"],
                       "cost_dev": dev if items else None, "cost_acq": acq if items else None, "cost_clear": clear if items else None,
                       "share_cost_acquisition": met["share_cost_acquisition"], "share_cost_clearance": _ratio(clear, total_cost),
                       "share_cost_development": _ratio(dev, total_cost), "share_area_acquisition": met["share_area_acquisition"]},
            "by_class": breakdown(items, "impl_class", total_cost),
            "by_ownership": breakdown(items, "ownership_class", total_cost),
            "by_audit": breakdown(items, "audit_class", total_cost),
            "by_instrument": breakdown(items, "implementation_instrument", total_cost),
            "by_flag": breakdown(items, "flags", total_cost),
            "by_kind": breakdown(items, "kind", total_cost),
            "districts": district_rows,
            "risk_list": risk,
            "front_comparison": comparison,
            "front_solutions": front["solutions_with_candidates"],
            "items": items,
        }

    @staticmethod
    def items_geojson(items: list[dict[str, Any]]) -> dict[str, Any]:
        feats = []
        for it in items:
            if it.get("lon") is None or it.get("lat") is None:
                continue
            props = {k: it.get(k) for k in ("candidate_id", "kind", "ilce_key", "impl_class", "ownership_class", "audit_class",
                                              "implementation_instrument", "cost_total", "area_m2")}
            props["reasons"] = ";".join(it.get("reasons") or [])
            props["flags"] = ";".join(it.get("flags") or [])
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [it["lon"], it["lat"]]}, "properties": props})
        return {"type": "FeatureCollection", "features": feats}


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, list):
        return ";".join(str(v) for v in value)
    return value


def _named(row: dict[str, Any]) -> dict[str, Any]:
    """Adds Turkish display names (engine.placenames) next to the ASCII keys."""
    from engine.placenames import district_name, mahalle_name

    return {**row, "ilce_ad": district_name(row.get("ilce_key")), "mahalle_ad": mahalle_name(row.get("unit_id"))}


def risk_csv(rows: list[dict[str, Any]]) -> str:
    rows = [_named(r) for r in rows]
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(RISK_COLUMNS)
    for row in rows:  # empty cell = Veri yok
        writer.writerow([_cell(row.get(c)) for c in RISK_COLUMNS])
    return "﻿" + buf.getvalue()


def risk_xlsx(rows: list[dict[str, Any]], meta: list[tuple[str, str]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "inceleme_listesi"
    rows = [_named(r) for r in rows]
    ws.append(RISK_COLUMNS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append([None if row.get(c) is None else _cell(row.get(c)) for c in RISK_COLUMNS])
    ws.freeze_panes = "A2"
    info = wb.create_sheet("koken")
    for key, value in meta:
        info.append([key, value])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
