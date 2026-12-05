"""final_runner_spec section 7 gates, computed from a run payload.

Gate ids match the platform's ``research_gates.GATE_DEFINITIONS`` so PARETİZ
can display them unchanged.  A run is ``research_result_ready`` only when all
ten pass; failed runs are kept and labelled, never filtered.
"""

from __future__ import annotations

from typing import Any, Mapping

GATES = (
    ("input_contract", "Girdi sözleşmesi ve manifest"),
    ("network_od_provenance", "Profil-duyarlı ağ OD kanıtı"),
    ("feasibility_conservation", "Fizibilite, kapasite ve talep korunumu"),
    ("evaluator_determinism", "Değerlendirici belirlenimciliği ve MIP eşdeğerliği"),
    ("exact_reference_provenance", "Küçük örnek kesin referans"),
    ("multi_seed_evidence", "En az 10 bağımsız tohum"),
    ("pareto_dominance_clean", "Birleşik Pareto kümesi dominans temizliği"),
    ("candidate_stability", "Aday seçim sıklığı, benzerlik ve duyarlılık"),
    ("traceable_output_contract", "İzlenebilir çıktı sözleşmesi"),
    ("honest_scientific_labeling", "Dürüst bilimsel etiketleme"),
)
MIN_SEEDS = 10


def evaluate_gates(p: Mapping[str, Any]) -> dict:
    res = {}

    def gate(gid, ok, reasons):
        res[gid] = {"passed": bool(ok and not reasons), "failure_reasons": list(reasons)}

    m = p.get("manifest", {})
    r = []
    if not (m.get("inputs") or {}).get("input_sha256"):
        r.append("input hashes missing")
    if m.get("crs") != "EPSG:5253":
        r.append(f"CRS must be EPSG:5253 (got {m.get('crs')})")
    if "connect" in set((m.get("instance") or {}).get("candidate_kinds", [])):
        r.append("connect present")
    if not m.get("candidate_filter"):
        r.append("candidate filter not recorded")
    if (m.get("code_revision") or {}).get("head") in (None, "", "unknown"):
        r.append("code revision unknown")
    gate("input_contract", True, r)

    r = []
    if m.get("cost_source") != "network":
        r.append("cost_source is not network (Euclidean fallback forbidden)")
    if not m.get("profile"):
        r.append("profile missing")
    if not m.get("access_threshold"):
        r.append("access threshold missing")
    gate("network_od_provenance", True, r)

    sols = p.get("pareto_solutions", [])
    r = []
    if not sols:
        r.append("no solutions")
    sampled = p.get("audit_sampled")
    if sampled is None:   # contracts written before the flag existed: infer from the per-solution markers
        sampled = any((s.get("audit") or {}).get("sampled") is False for s in sols)
    bad = [s["solution_id"] for s in sols if (s.get("audit") or {}).get("passed") is False
           or ((s.get("audit") or {}).get("passed") is None and not sampled)]
    n_not_audited = sum(1 for s in sols if (s.get("audit") or {}).get("passed") is None)
    if bad:
        r.append(f"{len(bad)} solutions fail the constraint audit")
    if sampled and not any((s.get("audit") or {}).get("passed") for s in sols):
        r.append("audit sample is empty")
    res["_n_not_audited"] = n_not_audited
    gate("feasibility_conservation", True, r)

    det = p.get("determinism", {})
    eq = p.get("mip_equivalence", {})
    r = []
    if not det.get("identical"):
        r.append("determinism re-evaluation not identical / not run")
    if not eq.get("passed"):
        r.append("MIP-vs-evaluator equivalence evidence missing or failed")
    gate("evaluator_determinism", True, r)

    ex = p.get("exact_reference")
    r = []
    if not ex:
        r.append("no exact reference (full-FUR runs must cite passing reduced-instance validation runs)")
    else:
        if not ex.get("all_proven_optimal"):
            r.append("exact reference not proven optimal everywhere")
        if not p.get("quality_vs_exact"):
            r.append("quality metrics vs exact reference not computed")
    gate("exact_reference_provenance", True, r)

    seeds = p.get("nsga2", {}).get("seeds", [])
    done = [s for s in seeds if s.get("status") == "completed"]
    r = []
    if len(done) < MIN_SEEDS:
        r.append(f"only {len(done)} completed seeds (< {MIN_SEEDS})")
    failed = [s["seed"] for s in seeds if s.get("status") != "completed"]
    if failed:
        r.append(f"failed seeds kept visible: {failed}")
    if any(not s.get("hv_curve") or s.get("seconds") is None or s.get("feasibility_rate") is None for s in done):
        r.append("per-seed hv curve / time / feasibility rate missing")
    gate("multi_seed_evidence", True, r)

    r = []
    if not p.get("merged_front", {}).get("dominance_clean"):
        r.append("merged front not dominance clean")
    if not m.get("normalisation"):
        r.append("normalisation / reference point not recorded before run")
    gate("pareto_dominance_clean", True, r)

    st = p.get("stability", {})
    r = []
    if not st.get("selection_frequency"):
        r.append("selection frequency missing")
    if st.get("mean_pairwise_jaccard_merged_front") is None:
        r.append("portfolio similarity missing")
    required = st.get("required_factors") or ["budget", "capacity", "network", "candidate_pool", "vulnerability"]
    missing_sens = [k for k in required if k not in (st.get("sensitivity") or {})]
    if missing_sens:
        r.append(f"sensitivity not reported for: {missing_sens}")
    gate("candidate_stability", True, r)

    r = []
    if any(not ((s.get("allocation_file") or {}).get("sha256") or (s.get("allocation_file") or {}).get("portfolio_sha256"))
           for s in sols):
        r.append("allocation file/hash missing for some solutions")
    gate("traceable_output_contract", True, r)

    lab = p.get("labels", {})
    r = []
    if lab.get("cost_unit") != "relative_proxy_only":
        r.append("cost not labelled relative_proxy_only")
    if any(s.get("label") not in ("nondominated_heuristic_solution", "exact_pareto_optimal") for s in sols):
        r.append("solution labels missing")
    if m.get("conditional_review_included") and not lab.get("conditional"):
        r.append("conditional_review candidates included but result not labelled conditional")
    # Ek L3: an R that is not exact for every solution must be labelled R-bar (upper bound), never R*
    if sols and "R_exact" in sols[0]:
        all_exact = all(s.get("R_exact") for s in sols)
        sym = lab.get("R_symbol")
        if sym is not None and sym != ("R_star" if all_exact else "R_bar"):
            r.append(f"R labelled {sym} but R_exact is {'true' if all_exact else 'false'} (Ek L3: R-bar unless exact)")
    gate("honest_scientific_labeling", True, r)

    n_na = res.pop("_n_not_audited", 0)
    gates = [{"gate_id": gid, "title": title, **res[gid]} for gid, title in GATES]
    gates[[g["gate_id"] for g in gates].index("feasibility_conservation")]["n_not_audited"] = n_na
    ready = all(g["passed"] for g in gates)
    return {"research_result_ready": ready, "passed_count": sum(g["passed"] for g in gates),
            "total_count": len(gates), "gates": gates,
            "blocking_reasons": [f"{g['gate_id']}: {x}" for g in gates for x in g["failure_reasons"]]}
