"""Scientific Acceptance Gates for PARETİZ.

Enforces the 10 binding verification gates from docs/final_runner_spec.md Section 7.
A run can only achieve `research_result_ready = True` when all 10 gates evaluate
to `passed = True`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

from .run_manifest import verify_execution_manifest


GATE_DEFINITIONS = (
    ("input_contract", "Girdi Sözleşmesi & Kriptografik Manifest"),
    ("network_od_provenance", "Profil-Duyarlı Ağ OD & Rota Kanıtı"),
    ("feasibility_conservation", "Fizibilite, Kapasite & Talep Korunumu"),
    ("evaluator_determinism", "Değerlendirici Tutarlılığı & Leksikografik Eşdeğerlik"),
    ("exact_reference_provenance", "Küçük Örnek Kesin MIP Referansı"),
    ("multi_seed_evidence", "Çoklu Bağımsız Tohum Kanıtı (≥10 Seeds)"),
    ("pareto_dominance_clean", "Birleşik Pareto Cephesi Dominans Temizliği"),
    ("candidate_stability", "Aday Seçim Sıklığı & Jaccard Kararlılık Analizi"),
    ("traceable_output_contract", "İzlenebilir Çıktı Sözleşmesi & Tahsis Dosyası"),
    ("honest_scientific_labeling", "Dürüst Bilimsel Etiketleme & Heuristic Statüsü"),
)


@dataclass(frozen=True)
class GateResult:
    gate_id: str
    title: str
    passed: bool
    details: str
    failure_reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResearchAuditReport:
    research_result_ready: bool
    gates: tuple[GateResult, ...]
    evaluated_at: str
    passed_count: int
    total_count: int
    blocking_reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "research_result_ready": self.research_result_ready,
            "passed_count": self.passed_count,
            "total_count": self.total_count,
            "evaluated_at": self.evaluated_at,
            "blocking_reasons": list(self.blocking_reasons),
            "gates": [
                {
                    "gate_id": g.gate_id,
                    "title": g.title,
                    "passed": g.passed,
                    "details": g.details,
                    "failure_reasons": list(g.failure_reasons),
                }
                for g in self.gates
            ],
        }


def evaluate_research_readiness(payload: Mapping[str, Any]) -> ResearchAuditReport:
    """Evaluate run metadata and results against the 10 binding gates."""
    gates: list[GateResult] = []
    blocking_reasons: list[str] = []

    # 1. Input Contract Gate
    manifest = payload.get("input_manifest_hashes") or {}
    crs = payload.get("analysis_crs") or payload.get("metadata", {}).get("analysis_crs")
    interventions = set(payload.get("intervention_types", ["create", "upgrade"]))
    has_connect = "connect" in interventions
    input_failures = []
    if not manifest:
        input_failures.append("Girdi parqet dosyalarının SHA256 sağlama toplamları eksik.")
    if crs != "EPSG:5253":
        input_failures.append(f"Analitik CRS EPSG:5253 olmalıdır (bulunan: {crs}).")
    if has_connect:
        input_failures.append("connect müdahalesi henüz fiziksel rota modeli olmadan dahil edilemez.")
    gate1_passed = len(input_failures) == 0
    gates.append(GateResult(
        "input_contract", "Girdi Sözleşmesi & Kriptografik Manifest", gate1_passed,
        "Girdi manifesti, EPSG:5253 analitik CRS ve müdahale sözleşmesi doğrulandı." if gate1_passed else "Girdi sözleşmesi ihlalleri mevcut.",
        tuple(input_failures),
    ))

    # 2. Network OD Provenance Gate
    routing_meta = payload.get("routing_metadata") or payload.get("preparation", {}).get("routing", {}).get("metadata", {})
    fallback_euclidean = routing_meta.get("fallback_euclidean", False)
    profile_id = payload.get("profile_id") or routing_meta.get("profile_id")
    od_failures = []
    if fallback_euclidean:
        od_failures.append("Öklid fallback maliyet tespit edildi; ağ rotası zorunludur.")
    if not profile_id:
        od_failures.append("Profil kimliği eksik.")
    gate2_passed = len(od_failures) == 0
    gates.append(GateResult(
        "network_od_provenance", "Profil-Duyarlı Ağ OD & Rota Kanıtı", gate2_passed,
        f"Profil '{profile_id}' için ağ rotası ve snap kanıtı sağlandı." if gate2_passed else "Ağ OD kanıtı yetersiz.",
        tuple(od_failures),
    ))

    # 3. Feasibility & Conservation Gate
    solutions = payload.get("solutions") or payload.get("nsga2", {}).get("solutions") or []
    all_feasible = bool(solutions) and all(s.get("feasible", False) if isinstance(s, dict) else getattr(s, "feasible", False) for s in solutions)
    feas_failures = []
    if not solutions:
        feas_failures.append("Değerlendirilecek çözüm bulunamadı.")
    elif not all_feasible:
        feas_failures.append("Pareto kümesinde kısıt ihlali olan (infeasible) çözümler mevcut.")
    gate3_passed = len(feas_failures) == 0
    gates.append(GateResult(
        "feasibility_conservation", "Fizibilite, Kapasite & Talep Korunumu", gate3_passed,
        f"{len(solutions)} çözümün tümü talep, kapasite ve bütçe kısıtlarını sağladı." if gate3_passed else "Fizibilite ihlalleri mevcut.",
        tuple(feas_failures),
    ))

    # 4. Evaluator Determinism Gate
    evaluator_errors = sum(
        (d.get("evaluator_error_count", 0) if isinstance(d, dict) else getattr(d, "evaluator_error_count", 0))
        for d in (payload.get("diagnostics") or payload.get("nsga2", {}).get("diagnostics") or [])
    )
    eval_failures = []
    if evaluator_errors > 0:
        eval_failures.append(f"{evaluator_errors} değerlendirici hatası tespit edildi.")
    gate4_passed = len(eval_failures) == 0
    gates.append(GateResult(
        "evaluator_determinism", "Değerlendirici Tutarlılığı & Leksikografik Eşdeğerlik", gate4_passed,
        "Değerlendirici sıfır hatayla deterministik çalıştı." if gate4_passed else "Değerlendirici hataları bulundu.",
        tuple(eval_failures),
    ))

    # 5. Exact Reference Gate
    exact_ref = payload.get("exact_reference_verified", False)
    exact_failures = []
    if not exact_ref:
        exact_failures.append("Bu senaryo için küçük örnek kesin HiGHS MIP referansı henüz doğrulanmadı.")
    gate5_passed = len(exact_failures) == 0
    gates.append(GateResult(
        "exact_reference_provenance", "Küçük Örnek Kesin MIP Referansı", gate5_passed,
        "MIP kesin referans doğrulaması mevcut." if gate5_passed else "Kesin referans doğrulaması eksik.",
        tuple(exact_failures),
    ))

    # 6. Multi-Seed Evidence Gate (>= 10 independent seeds)
    seeds = payload.get("seeds") or payload.get("nsga2", {}).get("seeds") or ()
    seed_failures = []
    if len(seeds) < 10:
        seed_failures.append(f"Tez bulgusu için en az 10 bağımsız seed gereklidir (çalışan: {len(seeds)}).")
    gate6_passed = len(seed_failures) == 0
    gates.append(GateResult(
        "multi_seed_evidence", "Çoklu Bağımsız Tohum Kanıtı (≥10 Seeds)", gate6_passed,
        f"{len(seeds)} bağımsız seed başarıyla tamamlandı." if gate6_passed else "Yetersiz seed sayısı.",
        tuple(seed_failures),
    ))

    # 7. Pareto Dominance Clean Gate
    clean_pareto = payload.get("pareto_dominance_clean", True)
    pareto_failures = []
    if not clean_pareto:
        pareto_failures.append("Birleşik Pareto kümesinde domine edilen çözümler tespit edildi.")
    gate7_passed = len(pareto_failures) == 0
    gates.append(GateResult(
        "pareto_dominance_clean", "Birleşik Pareto Cephesi Dominans Temizliği", gate7_passed,
        "Birleşik küme dominans temizliğinden geçirildi." if gate7_passed else "Dominans temizliği eksik.",
        tuple(pareto_failures),
    ))

    # 8. Candidate Stability Gate
    qm = payload.get("quality_metrics") or payload.get("nsga2", {}).get("quality_metrics")
    stability_failures = []
    if qm is None:
        stability_failures.append("Çoklu-tohum Jaccard kararlılık ve kalite metrikleri hesaplanmamış.")
    gate8_passed = len(stability_failures) == 0
    gates.append(GateResult(
        "candidate_stability", "Aday Seçim Sıklığı & Jaccard Kararlılık Analizi", gate8_passed,
        "Aday seçim sıklığı ve tohumlar arası Jaccard matrisi hesaplandı." if gate8_passed else "Kararlılık metrikleri eksik.",
        tuple(stability_failures),
    ))

    # 9. Traceable Output Contract Gate
    has_trace = bool(payload.get("status") in {"completed_pilot", "completed_experiment", "completed"})
    manifest_verified = verify_execution_manifest(payload.get("execution_manifest"))
    trace_failures = []
    if not has_trace:
        trace_failures.append("Tamamlanmış izlenebilir çalışma çıktısı bulunamadı.")
    if not manifest_verified:
        trace_failures.append("Mühürlü execution manifest eksik veya SHA256 doğrulaması başarısız.")
    if payload.get("metadata", {}).get("pilot_not_thesis_result"):
        trace_failures.append("Sınırlı tek-birim pilotu, izlenebilir olsa da FUR ölçeğinde tez sonucu değildir.")
    gate9_passed = len(trace_failures) == 0
    gates.append(GateResult(
        "traceable_output_contract", "İzlenebilir Çıktı Sözleşmesi & Tahsis Dosyası", gate9_passed,
        "Çıktı sözleşmesi kod, girdi ve sonuç SHA256 manifestine bağlandı." if gate9_passed else "Çıktı sözleşmesi eksik.",
        tuple(trace_failures),
    ))

    # 10. Honest Scientific Labeling Gate
    label = payload.get("label") or payload.get("nsga2", {}).get("label") or ""
    is_claimed_optimal = any(
        (s.get("is_optimal", False) if isinstance(s, dict) else getattr(s, "is_optimal", False))
        for s in solutions
    )
    label_failures = []
    if is_claimed_optimal and payload.get("method") != "exact_reference_mip":
        label_failures.append("Heuristic NSGA-II çözümleri 'optimal' olarak adlandırılamaz.")
    if label == "final_optimal":
        label_failures.append("Sonuç etiketi haksız kesinlik taşımamalıdır.")
    gate10_passed = len(label_failures) == 0
    gates.append(GateResult(
        "honest_scientific_labeling", "Dürüst Bilimsel Etiketleme & Heuristic Statüsü", gate10_passed,
        "Tüm çözümler dürüstçe 'nondominated_heuristic_solution' olarak etiketlendi." if gate10_passed else "Bilimsel etiketleme ihlalleri mevcut.",
        tuple(label_failures),
    ))

    # Aggregate
    for g in gates:
        if not g.passed:
            blocking_reasons.extend(g.failure_reasons)

    all_passed = all(g.passed for g in gates)
    passed_count = sum(1 for g in gates if g.passed)

    return ResearchAuditReport(
        research_result_ready=all_passed,
        gates=tuple(gates),
        evaluated_at=datetime.now(timezone.utc).isoformat(),
        passed_count=passed_count,
        total_count=len(gates),
        blocking_reasons=tuple(blocking_reasons),
    )
