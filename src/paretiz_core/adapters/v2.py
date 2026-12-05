"""Data contract v2 adapter (A2 inputs, ``05_methodology/data_contract_v2.md``).

Tables under ``03_data_repository/02_interim/thesis_final/``:
tf_demand_nodes / tf_demand_buildings, tf_facilities_existing, tf_candidates,
tf_od_node_facility (node -> facility network cost, facility-side connector
included, demand-side connector excluded; NaN = not a pair, never filled).

Levels
------
* ``node`` (default, contract section 2.2 "explicitly recorded aggregated
  node"): demand node n, cost ``c_nj = cost_s_X(n, j) + connector_s_mean(n)``.
* ``building`` (exact): demand building i, cost ``c_ij = cost_s_X(n(i), j) +
  connector_s_i`` -- used to re-evaluate reported portfolios.

Pair rule: a pair is in ``A^(p,s)`` iff its cost is finite and <= the access
threshold; NaN pairs are counted as not-a-pair records, never zero cost.
Facilities: existing parks carry ``K_<S>``; every candidate (create or
upgrade) is its own site with zero current capacity (contract invariant 6:
upgrade os_ids are not existing facilities) and opens ``dK_<S>`` when selected.
Input-set identity = SHA-256 of ``manifests/thesis_final_inputs.json``.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..contract import build_instance
from .paper01 import data_root, repo_root, file_sha256

NET = {"N0_undisrupted": "cost_s_N0", "N1_degraded": "cost_s_N1", "N2_closure": "cost_s_N2",
       "N0": "cost_s_N0", "N1": "cost_s_N1", "N2": "cost_s_N2"}
CAP = {"DAILY": "DAILY", "K_DAILY": "DAILY", "S0_source_convention": "S0", "S1_immediate_assembly": "S1", "S2_short_term_shelter": "S2",
       "S3_extended_shelter": "S3", "S0": "S0", "S1": "S1", "S2": "S2", "S3": "S3"}
FILES = ("tf_demand_nodes.parquet", "tf_demand_buildings.parquet", "tf_facilities_existing.parquet",
         "tf_candidates.parquet", "tf_od_node_facility.parquet")


DAILY_FILES = ("tf_facilities_existing_daily.parquet", "tf_od_node_facility_daily_extra.parquet")


class V2NotAvailable(RuntimeError):
    pass


@dataclass(frozen=True)
class V2Config:
    profile: str = "adult_generic_v1"
    network_scenario: str = "N1_degraded"
    capacity_scenario: str = "S2_short_term_shelter"
    access_threshold_s: float = 900.0
    level: str = "node"                      # node | building
    role: str = "afet"                       # afet: J^E = emergency-eligible parks, create+upgrade decisions
                                             # gundelik: J^E = all everyday parks incl. <1,000 m2 and upgrade
                                             # sites (tf_facilities_existing_daily, K_DAILY); decisions = creates
    include_conditional_review: bool = False
    budget_share: float = 0.10               # of the admissible pool's total q_j
    budget_absolute: float | None = None
    c_acq: float = 1.0                       # acquisition coefficient: q = q_dev + c_acq * q_acq + q_clear
    w_beta: float = 1.0                      # vulnerability emphasis: w' = w ** beta (0 -> unweighted)
    exclude_flags: tuple = ()                # e.g. ("scen_liquefaction_ge_0_5", "scen_coastal_band")

    def to_dict(self) -> dict:
        return asdict(self)


def v2_dir(root: Path | None = None) -> Path:
    return data_root(root) / "03_data_repository" / "02_interim" / "thesis_final"


def input_set_id(root: Path | None = None) -> dict:
    root = data_root(root)
    man = root / "03_data_repository" / "manifests" / "thesis_final_inputs.json"
    if not man.is_file():
        raise V2NotAvailable(f"missing {man}")
    return {"thesis_final_inputs_json_sha256": file_sha256(man), "manifest_path": str(man.relative_to(root)).replace("\\", "/")}


def build_v2_instance(cfg: V2Config = V2Config(), root: Path | None = None, log=print):
    if cfg.profile != "adult_generic_v1":
        raise V2NotAvailable(f"profile {cfg.profile!r} is not_evaluated in data contract v2 (no edge attributes)")
    if cfg.access_threshold_s > 1800.0:
        raise V2NotAvailable("access threshold must be <= the OD cutoff (1,800 s)")
    base = v2_dir(root)
    missing = [f for f in FILES if not (base / f).is_file()]
    if missing:
        raise V2NotAvailable(f"data contract v2 inputs missing: {missing}")
    col = NET[cfg.network_scenario]
    S = CAP[cfg.capacity_scenario]
    ident = input_set_id(root)
    if cfg.role not in ("afet", "gundelik"):
        raise ValueError("role must be afet or gundelik")
    if cfg.role == "gundelik":
        if S != "DAILY":
            raise V2NotAvailable("the gundelik role uses K_DAILY capacity")
        daily = base / "tf_facilities_existing_daily.parquet"
        if not daily.is_file():
            raise V2NotAvailable("tf_facilities_existing_daily.parquet (daily-role supply, A2) not delivered yet")
        fac = pd.read_parquet(daily, columns=["facility_id", "K_DAILY", "in_daily_supply"])
        fac = fac[fac["in_daily_supply"].astype(bool)][["facility_id", "K_DAILY"]].reset_index(drop=True)  # contract 2.8
    else:
        fac = pd.read_parquet(base / "tf_facilities_existing.parquet", columns=["facility_id", f"K_{S}"])
    if cfg.w_beta < 0:
        raise ValueError("w_beta must be >= 0")
    flag_cols = ["scen_coastal_band", "scen_soft_soil_ZE", "scen_fault_within_100m", "scen_liquefaction_ge_0_5"]
    cand = pd.read_parquet(base / "tf_candidates.parquet",
                           columns=["candidate_id", "candidate_type", "os_id", "area_m2", "q_j", "q_dev", "q_acq", "q_clear",
                                    "audit_class", "ownership_class", "unit_id", "ilce_key", "implementation_instrument"] + flag_cols
                           + ([f"dK_{S}"] if S != "DAILY" else []))
    if S == "DAILY":
        if "dK_DAILY" in pd.read_parquet(base / "tf_candidates.parquet", columns=None).columns:
            cand["dK_DAILY"] = pd.read_parquet(base / "tf_candidates.parquet", columns=["dK_DAILY"])["dK_DAILY"].to_numpy()
        else:
            # K_DAILY of existing parks = net area / 10 m2 per person (contract 2.3); same rule for candidates
            cand["dK_DAILY"] = cand["area_m2"] / 10.0
    if cfg.role == "gundelik":
        # upgrade sites are fixed everyday supply in the daily role (thesis Ch.3/4): not decisions here
        cand = cand[cand["candidate_type"] == "create"].reset_index(drop=True)
    # re-price with the scenario acquisition coefficient (components are carried by contract v2)
    q_base = cand["q_dev"] + cand["q_acq"] + cand["q_clear"]
    if not np.allclose(q_base.to_numpy(), cand["q_j"].to_numpy(), rtol=1e-9, atol=1e-6):
        raise V2NotAvailable("q_j != q_dev + q_acq + q_clear: cost components inconsistent")
    cand["q_j"] = cand["q_dev"] + cfg.c_acq * cand["q_acq"] + cand["q_clear"]
    flagged = np.zeros(len(cand), dtype=bool)
    for fcol in cfg.exclude_flags:
        flagged |= cand[fcol].fillna(0).to_numpy() > 0
    n_flag_excluded = int(flagged.sum())
    od = pd.read_parquet(base / "tf_od_node_facility.parquet", columns=["node_id", "facility_id", col])
    if cfg.role == "gundelik":
        extra_p = base / "tf_od_node_facility_daily_extra.parquet"
        if not extra_p.is_file():
            raise V2NotAvailable("tf_od_node_facility_daily_extra.parquet missing")
        extra = pd.read_parquet(extra_p, columns=["node_id", "facility_id", col])
        if set(extra["facility_id"].unique()) & set(od["facility_id"].unique()):
            raise V2NotAvailable("daily extra OD overlaps the main OD (contract invariant 8)")
        od = pd.concat([od, extra], ignore_index=True)
    n_od = len(od)
    nan_pairs = int(od[col].isna().sum())
    od = od[od[col].notna()]
    if cfg.level == "node":
        dem = pd.read_parquet(base / "tf_demand_nodes.parquet", columns=["node_id", "d_n", "w_n", "connector_s_mean"])
        conn = dem.set_index("node_id")["connector_s_mean"]
        od = od[od[col] <= cfg.access_threshold_s]  # c_nj >= cost_s; prune early, exact
        od_cost = od[col].to_numpy() + conn.reindex(od["node_id"]).to_numpy()
        od_dem = od["node_id"].astype(str).to_numpy()
        demand_ids, d, w = dem["node_id"].astype(str).to_numpy(), dem["d_n"].to_numpy(), dem["w_n"].to_numpy() ** cfg.w_beta
        level_note = "aggregated network snap node (contract 2.2); c = cost_s(n,j) + connector_s_mean(n)"
    elif cfg.level == "building":
        b = pd.read_parquet(base / "tf_demand_buildings.parquet", columns=["building_id", "d_i", "w_i", "snap_node_id", "connector_s"])
        b = b[b["d_i"] > 0]
        od = od[od[col] <= cfg.access_threshold_s]
        m = od.merge(b[["building_id", "snap_node_id", "connector_s"]], left_on="node_id", right_on="snap_node_id")
        od_cost = m[col].to_numpy() + m["connector_s"].to_numpy()
        od_dem = m["building_id"].astype(str).to_numpy()
        od = m
        demand_ids, d, w = b["building_id"].astype(str).to_numpy(), b["d_i"].to_numpy(), b["w_i"].to_numpy() ** cfg.w_beta
        level_note = "building (exact): c = cost_s(n(i),j) + connector_s_i"
    else:
        raise ValueError("level must be node or building")
    facility_ids = fac["facility_id"].astype(str).tolist() + cand["candidate_id"].astype(str).tolist()
    facility_kind = ["existing"] * len(fac) + [("create_site" if t == "create" else "upgrade_site") for t in cand["candidate_type"]]
    base_cap = fac[f"K_{S}"].fillna(0).tolist() + [0.0] * len(cand)
    allowed = ["model_eligible"] + (["conditional_review"] if cfg.include_conditional_review else [])
    audit = cand["audit_class"].to_numpy().astype(object)
    audit[flagged] = "hard_exclusion"   # scenario flag turns the candidate off in this scenario only
    cand["audit_used"] = audit
    pool = cand["audit_used"].isin(allowed) & (cand[f"dK_{S}"] > 0)
    budget = cfg.budget_absolute if cfg.budget_absolute is not None else cfg.budget_share * float(cand.loc[pool, "q_j"].sum())
    man = json.loads(data_root(root).joinpath(ident["manifest_path"]).read_text(encoding="utf-8"))
    meta = {
        "adapter": "v2", "adapter_config": cfg.to_dict(), "crs": man.get("metric_crs", "EPSG:5253"),
        "input_sha256": {"input_set": ident["thesis_final_inputs_json_sha256"],
                         **{f: file_sha256(base / f) for f in FILES + (DAILY_FILES if cfg.role == "gundelik" else ())}},
        "input_set_manifest": ident["manifest_path"], "data_code_revision": man.get("code_revision"),
        "od_method": "A2 tf_od_node_facility (contract v2 section 2.7)", "demand_level": level_note,
        "capacity_model": {"scenario": cfg.capacity_scenario, "existing": f"K_{S}", "candidates": f"dK_{S}",
                           "status": "data_contract_v2"},
        "cost_model": man.get("cost_model", {}) | {"unit": "relative_proxy_only (RCU)", "budget_share_of_pool": cfg.budget_share,
                                                   "budget_absolute": cfg.budget_absolute},
        "conditional_review_included": cfg.include_conditional_review,
        "role": cfg.role, "w_beta": cfg.w_beta, "c_acq": cfg.c_acq,
        "implementation_instrument": dict(zip(cand["candidate_id"].astype(str), cand["implementation_instrument"].astype(str))), "exclude_flags": list(cfg.exclude_flags), "n_excluded_by_scenario_flags": n_flag_excluded,
        "od_pairs_in_file": n_od, "od_nan_not_a_pair": nan_pairs, "network_scenario": cfg.network_scenario,
    }
    inst = build_instance(
        name=f"v2_{cfg.level}_{cfg.network_scenario}_{S}_T{int(cfg.access_threshold_s)}"
             + (f"_b{cfg.w_beta:g}" if cfg.w_beta != 1.0 else "") + (f"_cacq{cfg.c_acq:g}" if cfg.c_acq != 1.0 else "") + ("_cond" if cfg.include_conditional_review else "")
             + ("_x" + "-".join(f.replace("scen_", "") for f in cfg.exclude_flags) if cfg.exclude_flags else ""),
        demand_ids=demand_ids, d=d, w=w, facility_ids=facility_ids, facility_kind=facility_kind, base_cap=base_cap,
        cand_ids=cand["candidate_id"].astype(str).to_numpy(), cand_kind=cand["candidate_type"].to_numpy(),
        cand_facility_ids=cand["candidate_id"].astype(str).to_numpy(), cand_dk=cand[f"dK_{S}"].fillna(0).to_numpy(),
        cand_q=cand["q_j"].to_numpy(), cand_audit=cand["audit_used"].to_numpy(),
        od_demand_ids=od_dem, od_facility_ids=od["facility_id"].astype(str).to_numpy(), od_cost=od_cost,
        budget=budget, access_threshold=cfg.access_threshold_s, profile=f"{cfg.profile}/{cfg.network_scenario}",
        scenario=cfg.capacity_scenario, cost_source="network", allowed_audit=allowed, meta=meta,
    )
    log(f"v2 instance {inst.name}: {inst.summary()['n_demand']} demand, {inst.n_candidate} candidates, {inst.n_arc} pairs")
    return inst
