"""Read-only views of a published paretiz_core run for the Pareto explorer and the scorecard.

Everything here is derived from files paretiz_core wrote: the result contract,
its sibling evidence files and the allocation parquet of each portfolio. The
candidate/facility geometries come from the data-contract-v2 tables named in
the run manifest (``03_data_repository/02_interim/thesis_final``); their SHA-256
is compared with the manifest so a geometry from a different input version is
flagged, never silently used as if it matched. Nothing is recomputed: no
allocation, objective or ranking is produced by the platform, and there is no
automatic "best" portfolio.
"""

from __future__ import annotations

import csv
import json
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any

from . import i18n
from .final_runs import PublishedRun, normalize_contract, readiness, sha256_of

OBJECTIVE_ORDER = ("U", "C", "R", "Q")
# Display strings come from the shared TR/EN table (static/i18n.json); these TR views keep the API stable.
OBJECTIVE_LABELS_TR = {key: i18n.t("tr", f"obj.{key}") for key in ("U", "C", "C_mean", "R", "Q")}
TF_DIR = Path("03_data_repository") / "02_interim" / "thesis_final"
UNIT_KEYS = {"weighted persons": "unit.weighted_persons", "person-seconds": "unit.person_seconds", "seconds": "unit.seconds",
             "relative_proxy_only": "unit.relative_proxy_only"}
UNIT_TR = {raw: i18n.t("tr", key) for raw, key in UNIT_KEYS.items()}
AUDIT_TR = i18n.table("tr", "audit")
OWNERSHIP_TR = i18n.table("tr", "own")
INSTRUMENT_TR = i18n.table("tr", "instr")
# (column in tf_candidates, string-table key) for the scenario switches shown next to each intervention
SCENARIO_FLAGS = (("scen_soft_soil_ZE", "flag.soft_soil_ze"), ("scen_fault_within_100m", "flag.fault_100m"),
                  ("scen_liquefaction_ge_0_5", "flag.liquefaction"))


def _float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


class RunExplorer:
    """Explorer payloads for runs in a :class:`~engine.final_runs.FinalRunStore`."""

    def __init__(self, store: Any, thesis_root: Path):
        self.store = store
        self.root = Path(thesis_root).resolve()
        self._lock = Lock()
        self._geo_cache: dict[str, Any] = {}

    # ------------------------------------------------------------- raw files
    def _run_dir(self, run: PublishedRun) -> Path:
        return (self.store.published_dir / run.entry["contract_path"]).parent

    def _raw(self, run: PublishedRun) -> dict[str, Any]:
        path = self.store.published_dir / run.entry["contract_path"]
        return json.loads(path.read_text(encoding="utf-8"))

    def _sibling_rows(self, run: PublishedRun, name: str) -> list[dict[str, str]]:
        path = self._run_dir(run) / name
        if not path.is_file():
            return []
        with path.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    def cost_definition(self, run: PublishedRun) -> str:
        c = next((o for o in run.contract["objectives"] if o["key"] == "C"), None)
        return "mean_per_served" if c and c.get("name") == "mean_network_cost_per_served_person" else "total"

    def objective_meta(self, run: PublishedRun) -> list[dict[str, Any]]:
        mean = self.cost_definition(run) == "mean_per_served"
        out = []
        for objective in run.contract["objectives"]:
            key = objective["key"]
            out.append({
                "key": key,
                "symbol": "C̄" if key == "C" and mean else key,
                "label": OBJECTIVE_LABELS_TR["C_mean" if key == "C" and mean else key],
                "label_key": "obj.C_mean" if key == "C" and mean else f"obj.{key}",
                "unit": UNIT_TR.get(objective.get("unit", ""), objective.get("unit", "")),
                "unit_source": objective.get("unit", ""),
                "unit_key": UNIT_KEYS.get(objective.get("unit", "")),
                "alpha": objective.get("alpha"),
            })
        return out

    # ------------------------------------------------------------- front
    def front(self, run: PublishedRun) -> dict[str, Any]:
        contract = run.contract
        raw = self._raw(run) if contract.get("native_schema") else {}
        keys = [o["key"] for o in contract["objectives"]]
        solutions = []
        for solution in contract["pareto_front"]["solutions"]:
            kinds = [i.get("kind") for i in solution["selected_interventions"]]
            solutions.append({
                "id": solution["solution_id"],
                "seed": solution.get("seed"),
                "feasible": solution["feasible"],
                "v": [_float(solution["objective_values"].get(k)) for k in keys],
                "nc": kinds.count("create"),
                "nu": kinds.count("upgrade"),
                "ids": [i["candidate_id"] for i in solution["selected_interventions"]],
            })
        seeds = []
        for seed in (raw.get("nsga2") or {}).get("seeds") or []:
            seeds.append({
                "seed": seed.get("seed"), "status": seed.get("status"),
                "hv_final": _float(seed.get("hv_final")), "feasibility_rate": _float(seed.get("feasibility_rate")),
                "n_evaluations": seed.get("n_evaluations"), "seconds": _float(seed.get("seconds")),
                "archive_size": seed.get("archive_size"),
                "hv_curve": [_float(v) for v in seed.get("hv_curve") or []],
            })
        per_seed_quality = {int(r["seed"]): {k: _float(v) for k, v in r.items() if k != "seed"}
                            for r in self._sibling_rows(run, "quality_per_seed.csv") if r.get("seed")}
        for seed in seeds:
            seed["quality_vs_exact"] = per_seed_quality.get(seed["seed"])
        exact = (raw.get("exact_reference") or {})
        exact_front = None
        if isinstance(exact.get("pareto_front"), list):
            exact_front = {
                "objectives_searched": exact.get("objectives_searched"),
                "all_proven_optimal": exact.get("all_proven_optimal"),
                "points": [[_float((p.get("objectives") or {}).get(k)) for k in keys] for p in exact["pareto_front"]],
            }
        return {
            "run_id": run.run_id,
            "title": contract.get("title"),
            "cost_definition": self.cost_definition(run),
            "objectives": self.objective_meta(run),
            "solutions": solutions,
            "seeds": seeds,
            "exact_front": exact_front,
            "quality": contract.get("quality"),
            "selection_frequency": contract.get("selection_frequency") or [],
            "readiness": readiness(contract, contract_verified=run.contract_verified),
            "labels": contract.get("labels") or {},
            "interpretation": i18n.t("tr", "px.interpretation"),
            "interpretation_key": "px.interpretation",
        }

    # ------------------------------------------------------------- geometry
    def _tf_path(self, name: str) -> Path:
        return self.root / TF_DIR / name

    @lru_cache(maxsize=1)
    def _candidates(self) -> Any:
        import geopandas as gpd

        path = self._tf_path("tf_candidates.parquet")
        if not path.is_file():
            return None
        frame = gpd.read_parquet(path)
        return frame.to_crs(epsg=4326).set_index("candidate_id", drop=False)

    @lru_cache(maxsize=1)
    def _facilities(self) -> Any:
        import geopandas as gpd

        path = self._tf_path("tf_facilities_existing.parquet")
        if not path.is_file():
            return None
        frame = gpd.read_parquet(path, columns=["facility_id", "name_src", "facility_kind", "ilce_key", "geometry"])
        frame = frame.to_crs(epsg=4326)
        frame["geometry"] = frame.geometry.representative_point()
        return frame.set_index("facility_id", drop=False)

    @lru_cache(maxsize=4)
    def _file_hash(self, name: str) -> str | None:
        path = self._tf_path(name)
        return sha256_of(path) if path.is_file() else None

    def input_check(self, run: PublishedRun) -> dict[str, Any]:
        manifest = self._raw(run).get("manifest", {}) if run.contract.get("native_schema") else {}
        expected = ((manifest.get("inputs") or {}).get("input_sha256") or {})
        rows = {}
        for name in ("tf_candidates.parquet", "tf_facilities_existing.parquet"):
            actual = self._file_hash(name)
            rows[name] = {"expected": expected.get(name), "actual": actual,
                          "match": bool(actual and expected.get(name) and actual == expected.get(name))}
        return {"files": rows, "all_match": all(r["match"] for r in rows.values())}

    def _scenario_column(self, run: PublishedRun) -> str | None:
        scenario = str(run.contract["provenance"].get("scenario") or "")
        prefix = scenario.split("_", 1)[0].upper()
        if prefix in {"S0", "S1", "S2", "S3"}:
            return f"dK_{prefix}"
        return "dK_DAILY" if "daily" in scenario.lower() else None

    def candidate_rows(self, run: PublishedRun, candidate_ids: list[str],
                       instruments: dict[str, str | None] | None = None) -> list[dict[str, Any]]:
        """Evidence rows for candidates; ``instruments`` are the run's own values (result contract)."""
        frame = self._candidates()
        instruments = instruments or {}
        dk_column = self._scenario_column(run)
        frequency = {row["candidate_id"]: row.get("frequency") for row in run.contract.get("selection_frequency") or []}
        rows = []
        for cid in candidate_ids:
            if frame is None or cid not in frame.index:
                rows.append({"candidate_id": cid, "data_status": "veri_yok", "frequency": frequency.get(cid),
                             **self._instrument(instruments.get(cid), None, None)})
                continue
            r = frame.loc[cid]
            flag_items = [{"key": key, "params": {}} for column, key in SCENARIO_FLAGS if bool(r.get(column))]
            if int(r.get("scen_coastal_band") or 0) > 0:
                flag_items.append({"key": "flag.coastal_band", "params": {"band": int(r.get("scen_coastal_band"))}})
            flags = [i18n.t("tr", item["key"], **item["params"]) for item in flag_items]
            rows.append({
                "candidate_id": cid,
                "kind": r.get("candidate_type"),
                "ilce": r.get("ilce_key"),
                "unit_id": r.get("unit_id"),
                "area_m2": _float(r.get("area_m2")),
                "delta_capacity": _float(r.get(dk_column)) if dk_column else None,
                "delta_capacity_field": dk_column,
                "cost_proxy": _float(r.get("q_j")),
                "audit_class": r.get("audit_class"),
                "audit_class_tr": AUDIT_TR.get(r.get("audit_class"), r.get("audit_class")),
                "ownership_class_tr": OWNERSHIP_TR.get(r.get("ownership_class"), r.get("ownership_class")),
                "audit_reasons": r.get("audit_reasons") or "",
                "ownership_class": r.get("ownership_class"),
                "own_public_share": _float(r.get("own_ibb_property_share")),
                "own_acquisition_share": _float(r.get("own_acquisition_likely_share")),
                "plan_class": r.get("uip_dominant_class") or r.get("nip_dominant_class"),
                "scenario_flags": flags,
                "scenario_flag_items": flag_items,
                **self._instrument(instruments.get(cid), r.get("implementation_instrument"), r.get("implementation_instrument_rule")),
                "frequency": frequency.get(cid),
                "data_status": "ok",
            })
        return rows

    @staticmethod
    def _instrument(from_contract: Any, from_table: Any, rule: Any) -> dict[str, Any]:
        """Implementation instrument (data contract v2.1 §2.4, rules R1–R5).

        Evidence-based classification of the likely realisation route, not a legal
        determination. The run's own value (result contract) wins; the candidate table
        fills in only when the contract does not report it. Absent → None ("Veri yok").
        """
        def clean(value: Any) -> str | None:
            return value if isinstance(value, str) and value in INSTRUMENT_TR else None

        value, source = clean(from_contract), "result_contract"
        if value is None:
            value, source = clean(from_table), "tf_candidates"
        rule_text = rule if isinstance(rule, str) and rule.strip() else None
        code = rule_text.split(" ", 1)[0] if rule_text and rule_text[:1] == "R" else None
        if value is not None and clean(from_table) is not None and clean(from_table) != value:
            rule_text, code = None, None  # the table rule explains a different class; do not attach it
        return {
            "implementation_instrument": value,
            "implementation_instrument_tr": INSTRUMENT_TR.get(value) if value else None,
            "implementation_instrument_rule": rule_text if value else None,
            "implementation_instrument_rule_code": code if value else None,
            "implementation_instrument_source": source if value else None,
            "implementation_instrument_note_key": "instr.note",
        }

    def _geojson(self, frame: Any, rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
        from shapely.geometry import mapping

        features = []
        for row in rows:
            if frame is None or row[key] not in frame.index:
                continue
            geometry = frame.loc[row[key]].geometry
            if geometry is None or geometry.is_empty:
                continue
            geometry = geometry.simplify(0.00001, preserve_topology=True)
            props = {k: v for k, v in row.items() if isinstance(v, (str, int, float, bool)) or v is None}
            features.append({"type": "Feature", "geometry": mapping(geometry), "properties": props})
        return {"type": "FeatureCollection", "features": features}

    # ------------------------------------------------------------- portfolio
    def _allocation_path(self, run: PublishedRun, solution: dict[str, Any]) -> Path | None:
        rel = (solution.get("assignment_summary") or {}).get("assignment_file")
        if not rel:
            return None
        direct = self.root / rel
        if direct.is_file():
            return direct
        # paretiz_core moves superseded runs; follow them read-only.
        parts = Path(rel).parts
        if len(parts) >= 3:
            moved = self.root / "06_analysis_outputs" / "final_runs" / "_superseded" / Path(*parts[2:])
            if moved.is_file():
                return moved
        return None

    def allocation_summary(self, run: PublishedRun, solution: dict[str, Any]) -> dict[str, Any]:
        info = solution.get("assignment_summary") or {}
        path = self._allocation_path(run, solution)
        if path is None:
            return {"status": "veri_yok", "reason": "tahsis dosyası bulunamadı", "unserved_demand": info.get("unserved_demand")}
        if info.get("sha256") and sha256_of(path) != info["sha256"]:
            return {"status": "hash_uyusmuyor", "reason": "tahsis dosyası özeti sözleşmeyle eşleşmiyor"}
        import pandas as pd

        frame = pd.read_parquet(path, columns=["demand_id", "facility_id", "flow", "cost"])
        served = float(frame["flow"].sum())
        by_facility = (frame.assign(fc=frame["flow"] * frame["cost"]).groupby("facility_id")
                       .agg(flow=("flow", "sum"), fc=("fc", "sum"), demand_nodes=("demand_id", "nunique")).reset_index())
        by_facility["mean_cost_s"] = by_facility["fc"] / by_facility["flow"].where(by_facility["flow"] > 0)
        by_facility = by_facility.sort_values("flow", ascending=False)
        return {
            "status": "dogrulandi",
            "rows": int(len(frame)),
            "served_demand": served,
            "unserved_demand": _float(info.get("unserved_demand")),
            "mean_cost_served_s": float((frame["flow"] * frame["cost"]).sum() / served) if served > 0 else None,
            "facilities": [
                {"facility_id": r.facility_id, "flow": float(r.flow), "demand_nodes": int(r.demand_nodes),
                 "mean_cost_s": _float(r.mean_cost_s),
                 "kind": "create" if str(r.facility_id).upper().startswith(("CRE", "CRN")) else "upgrade" if str(r.facility_id).upper().startswith("UPG") else "existing"}
                for r in by_facility.itertuples(index=False)
            ],
        }

    def _solution(self, run: PublishedRun, solution_id: str) -> dict[str, Any]:
        for solution in run.contract["pareto_front"]["solutions"]:
            if solution["solution_id"] == solution_id:
                return solution
        raise KeyError(solution_id)

    def front_position(self, run: PublishedRun, values: dict[str, Any]) -> list[dict[str, Any]]:
        keys = [o["key"] for o in run.contract["objectives"]]
        meta = {m["key"]: m for m in self.objective_meta(run)}
        columns = {k: [v for v in (_float(s["objective_values"].get(k)) for s in run.contract["pareto_front"]["solutions"]) if v is not None] for k in keys}
        out = []
        for k in keys:
            value = _float(values.get(k))
            col = sorted(columns[k])
            share = (sum(1 for v in col if v <= value) / len(col)) if value is not None and col else None
            out.append({"key": k, "symbol": meta[k]["symbol"], "label": meta[k]["label"], "label_key": meta[k]["label_key"],
                        "unit": meta[k]["unit"], "unit_key": meta[k]["unit_key"], "value": value,
                        "front_min": col[0] if col else None, "front_max": col[-1] if col else None,
                        "share_at_or_below": share})
        return out

    def portfolio(self, run: PublishedRun, solution_id: str) -> dict[str, Any]:
        solution = self._solution(run, solution_id)
        ids = [i["candidate_id"] for i in solution["selected_interventions"]]
        instruments = {i["candidate_id"]: i.get("implementation_instrument") for i in solution["selected_interventions"]}
        candidates = self.candidate_rows(run, ids, instruments)
        allocation = self.allocation_summary(run, solution)
        facilities_geo = None
        if allocation.get("status") == "dogrulandi":
            frame = self._facilities()
            cand = self._candidates()
            features = []
            from shapely.geometry import mapping

            for row in allocation["facilities"]:
                fid = row["facility_id"]
                geom = None
                if frame is not None and fid in frame.index:
                    geom = frame.loc[fid].geometry
                elif cand is not None and fid in cand.index:
                    geom = cand.loc[fid].geometry.representative_point()
                if geom is not None:
                    features.append({"type": "Feature", "geometry": mapping(geom), "properties": row})
            facilities_geo = {"type": "FeatureCollection", "features": features}
        return {
            "run_id": run.run_id,
            "solution_id": solution_id,
            "seed": solution.get("seed"),
            "feasible": solution["feasible"],
            "objectives": self.front_position(run, solution["objective_values"]),
            "constraint_audit": solution.get("constraint_audit") or {},
            "interventions": candidates,
            "sites": self._geojson(self._candidates(), candidates, "candidate_id"),
            "allocation": allocation,
            "facilities": facilities_geo,
            "input_check": self.input_check(run),
            "readiness": readiness(run.contract, contract_verified=run.contract_verified),
            "instrument_note": i18n.t("tr", "instr.note"),
            "instrument_note_key": "instr.note",
        }

    def frequency_map(self, run: PublishedRun) -> dict[str, Any]:
        rows = self._sibling_rows(run, "candidate_stability.csv")
        ids = [r["candidate_id"] for r in rows] or [r["candidate_id"] for r in run.contract.get("selection_frequency") or []]
        candidates = self.candidate_rows(run, ids)
        share = {r["candidate_id"]: _float(r.get("share_of_seeds_selecting")) for r in rows}
        for row in candidates:
            row["share_of_seeds"] = share.get(row["candidate_id"])
        return {"run_id": run.run_id, "sites": self._geojson(self._candidates(), candidates, "candidate_id"),
                "input_check": self.input_check(run),
                "note": i18n.t("tr", "px.freq_note"), "note_key": "px.freq_note"}
