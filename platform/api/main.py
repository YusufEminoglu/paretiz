"""PARETİZ FastAPI surface (local by default; HTTP Basic when PARETIZ_AUTH_FILE is set).

Scope (2026-11 scope cut, see docs/AUDIT_2026-11.md): create+upgrade portfolios,
capacity-constrained network allocation, U/C/R/Q objectives, exact reference,
NSGA-II pilot and post-hoc TOPSIS. Final thesis results are never computed here:
they are read from published ``paretiz_core`` runs (``/api/v1/final-runs``).
Everything this process computes itself carries a provenance block whose
status is ``pilot_not_final``, ``prototype_not_final`` or ``exploratory``.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
from collections import OrderedDict
from threading import Lock
from numbers import Real
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np

try:  # FastAPI stays optional for the domain modules; routes need Request resolvable at module level.
    from fastapi import Request
except ImportError:  # pragma: no cover
    Request = Any  # type: ignore[assignment,misc]

from engine import DashboardData, OutputCatalog, PROFILE_CATALOG, validate_scenario
from engine.registry import JsonRunRegistry, RunRegistryStorageError
from engine.artifact_store import JsonExperimentArtifactStore, ExperimentArtifactStorageError
from engine.scenarios import PLANNING_MODE_CATALOG, PLANNING_MODES, preview_edge_cost
from engine.spatial import SpatialData, SpatialDataUnavailable
from engine.exact_reference import (
    SCIPY_MILP_AVAILABLE,
    DemandPoint,
    ExactReferenceInstance,
    Facility,
    solve_exact_reference,
    solve_lexicographic_exact_reference,
)
from engine.pilot import PilotConfig, list_pilot_units, prepare_pilot_instance, run_nsga2_pilot_real
from engine.nsga2_runner import NSGA2Config
from engine.portfolio import SCIPY_LINPROG_AVAILABLE
from engine.research_gates import evaluate_research_readiness
from engine.allocation_geo import build_allocation_flowlines_geojson
from engine.mcda import MCDACandidateSolution, run_topsis_compromise_ranking
from engine.experiment import STANDARD_10_SEEDS, run_batch_experiment
from engine.equity import evaluate_spatial_equity
from engine.scenario_delta import compare_portfolio_scenarios
from engine.zero2route3d import (
    calculate_multi_stop_route_3d,
    calculate_profile_route_3d,
    generate_isochrone_rings,
)
from engine.accessibility import (
    aggregate_diri_to_h3,
    calculate_diri_network_2sfca,
    calculate_network_service_area,
)
from engine.paper_intelligence import PaperIntelligenceData
from engine.provenance import provenance
from engine.final_runs import CONTRACT_SCHEMA, ContractInvalid, FinalRunNotFound, FinalRunStore, detail as final_run_detail
from api import access
from api.config import APP_TITLE, APP_VERSION, source_fingerprint
from etl.publish import published_dir
from engine.run_explorer import RunExplorer
from engine import methodology
from engine.portfolio import ExistingFacility, PortfolioCandidate, PortfolioDemand, PortfolioInstance
from dataclasses import asdict, is_dataclass


# Root holding 03_data_repository/ and 06_analysis_outputs/ (PARETIZ_DATA_ROOT; default: the repository checkout).
THESIS_ROOT = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or Path(__file__).resolve().parents[2]).expanduser()
STUDY_METADATA = {
    "application": "PARETİZ",
    "access": "local_private_single_user",
    "study_area": "Izmir Functional Urban Region (11 central districts)",
    "analysis_crs": "EPSG:5253",
    "decision_space_v1": ["create", "upgrade"],
    "excluded_until_modelled": ["connect"],
    "scientific_boundary": "Existing A11/A12 outputs are catalogued as prototypes, never as final optimisation results.",
}


def registry_storage_paths(platform_root: Path) -> tuple[Path, Path]:
    """Resolve explicitly configured local run storage without broad defaults."""
    configured_root = os.environ.get("PARKOPT_RUN_STORAGE_ROOT")
    root = Path(configured_root).expanduser() if configured_root else platform_root / ".local"
    root = root.resolve()
    configured_path = os.environ.get("PARKOPT_RUN_STORAGE_PATH")
    path = Path(configured_path).expanduser() if configured_path else root / "runs.json"
    if not path.is_absolute():
        path = root / path
    return path, root


def artifact_storage_paths(platform_root: Path) -> tuple[Path, Path]:
    """Resolve a separate, local-only append-only execution-evidence store."""
    configured_root = os.environ.get("PARKOPT_ARTIFACT_STORAGE_ROOT")
    root = Path(configured_root).expanduser() if configured_root else platform_root / ".local"
    root = root.resolve()
    configured_path = os.environ.get("PARKOPT_ARTIFACT_STORAGE_PATH")
    path = Path(configured_path).expanduser() if configured_path else root / "experiment-artifacts.json"
    if not path.is_absolute():
        path = root / path
    return path, root


class ExactReferenceUnavailable(RuntimeError):
    """The optional reduced-instance exact solver is not available locally."""


def solve_exact_reference_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Adapt a bounded JSON QA instance to the exact-reference core.

    The endpoint intentionally accepts no FUR files, paths, runner settings, or
    unbounded matrices. It is a small-instance validation aid only.
    """
    if not isinstance(payload, dict):
        raise ValueError("JSON object required.")
    required = {"demands", "facilities", "access_costs", "budget"}
    missing = required - set(payload)
    unknown = set(payload) - {"demands", "facilities", "access_costs", "budget", "max_access_cost", "equity_epsilon", "unmet_weight", "access_weight", "policy"}
    if missing:
        raise ValueError("Missing required field(s): " + ", ".join(sorted(missing)))
    if unknown:
        raise ValueError("Unsupported field(s): " + ", ".join(sorted(unknown)))

    raw_demands = payload["demands"]
    raw_facilities = payload["facilities"]
    raw_costs = payload["access_costs"]
    if not isinstance(raw_demands, list) or not 1 <= len(raw_demands) <= 25:
        raise ValueError("demands must contain 1 to 25 objects.")
    if not isinstance(raw_facilities, list) or not 1 <= len(raw_facilities) <= 25:
        raise ValueError("facilities must contain 1 to 25 objects.")
    if not isinstance(raw_costs, list) or len(raw_costs) > 625:
        raise ValueError("access_costs must be a list containing at most 625 pairs.")

    demands = tuple(_demand_from_json(item) for item in raw_demands)
    facilities = tuple(_facility_from_json(item) for item in raw_facilities)
    access_costs = _access_costs_from_json(raw_costs)
    budget = _number(payload["budget"], "budget")
    maximum = _optional_number(payload.get("max_access_cost"), "max_access_cost")
    equity = _optional_number(payload.get("equity_epsilon"), "equity_epsilon")
    unmet_weight = _number(payload.get("unmet_weight", 1.0), "unmet_weight")
    access_weight = _number(payload.get("access_weight", 1.0), "access_weight")
    policy = payload.get("policy", "weighted_scalar")
    if policy not in {"weighted_scalar", "lexicographic"}:
        raise ValueError("policy must be weighted_scalar or lexicographic.")
    if not SCIPY_MILP_AVAILABLE:
        raise ExactReferenceUnavailable("SciPy optimize.milp is unavailable; reduced exact QA cannot run.")
    instance = ExactReferenceInstance(
        demands=demands, facilities=facilities, access_costs=access_costs,
        budget=budget, max_access_cost=maximum, equity_epsilon=equity,
        unmet_weight=unmet_weight, access_weight=access_weight,
    )
    try:
        if policy == "lexicographic":
            result = solve_lexicographic_exact_reference(instance)
        else:
            result = solve_exact_reference(instance)
    except (TypeError, ValueError) as exc:
        raise ValueError(str(exc)) from exc
    return {
        "success": result.success,
        "is_optimal": result.is_optimal,
        "policy": result.policy,
        "status": result.status,
        "status_code": result.status_code,
        "message": result.message,
        "objective_value": result.objective_value,
        "mip_gap": result.mip_gap,
        "mip_dual_bound": result.mip_dual_bound,
        "mip_node_count": result.mip_node_count,
        "selected_facilities": list(result.selected_facilities),
        "assignments": [
            {"demand_id": demand_id, "facility_id": facility_id, "amount": amount}
            for (demand_id, facility_id), amount in result.assignments.items()
        ],
        "unmet": dict(result.unmet),
        "total_access_cost": result.total_access_cost,
        "vulnerability_weighted_unmet": result.vulnerability_weighted_unmet,
        "total_selection_cost": result.total_selection_cost,
        "cvar_access_cost_p90": result.cvar_access_cost_p90,
        "p90_access_cost": result.p90_access_cost,
        "objective_weights": {"unmet_weight": unmet_weight, "access_weight": access_weight},
        "note": "Reduced exact QA only, not a FUR result or a final thesis optimisation output.",
    }


def _demand_from_json(item: Any) -> DemandPoint:
    if not isinstance(item, dict) or set(item) - {"id", "demand", "vulnerability"}:
        raise ValueError("Each demand must contain only id, demand, and optional vulnerability.")
    if "id" not in item or "demand" not in item:
        raise ValueError("Each demand requires id and demand.")
    return DemandPoint(str(item["id"]), _number(item["demand"], "demand"), _number(item.get("vulnerability", 1.0), "vulnerability"))


def _facility_from_json(item: Any) -> Facility:
    if not isinstance(item, dict) or set(item) - {"id", "capacity", "kind", "selection_cost"}:
        raise ValueError("Each facility must contain only id, capacity, optional kind, and optional selection_cost.")
    if "id" not in item or "capacity" not in item:
        raise ValueError("Each facility requires id and capacity.")
    kind = item.get("kind", "fixed")
    if kind not in {"fixed", "create", "upgrade"}:
        raise ValueError("facility kind must be fixed, create, or upgrade.")
    return Facility(str(item["id"]), _number(item["capacity"], "capacity"), kind, _number(item.get("selection_cost", 0.0), "selection_cost"))


def _access_costs_from_json(items: list[Any]) -> dict[tuple[str, str], float]:
    costs: dict[tuple[str, str], float] = {}
    for item in items:
        if not isinstance(item, dict) or set(item) != {"demand_id", "facility_id", "cost"}:
            raise ValueError("Each access_cost must contain exactly demand_id, facility_id, and cost.")
        key = (str(item["demand_id"]), str(item["facility_id"]))
        if key in costs:
            raise ValueError("access_costs must not contain duplicate demand/facility pairs.")
        costs[key] = _number(item["cost"], "access cost")
    return costs


def _number(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{field} must be numeric.")
    return float(value)


def _optional_number(value: Any, field: str) -> float | None:
    return None if value is None else _number(value, field)


def pilot_config_from_payload(payload: dict[str, Any], *, api_mode: bool = True) -> PilotConfig:
    allowed = {"unit_id", "profile_id", "scenario", "selected_candidate_ids", "max_demands", "max_existing_parks", "max_create_candidates", "max_upgrade_candidates", "max_access_cost_s", "snap_threshold_m"}
    if not isinstance(payload, dict) or set(payload) - allowed:
        raise ValueError("Unsupported pilot payload field(s).")
    if not isinstance(payload.get("unit_id"), str):
        raise ValueError("unit_id is required.")
    selected = payload.get("selected_candidate_ids", [])
    if not isinstance(selected, list) or any(not isinstance(item, str) for item in selected):
        raise ValueError("selected_candidate_ids must be a list of strings.")
    limits = {"max_demands": 20, "max_existing_parks": 20, "max_create_candidates": 20, "max_upgrade_candidates": 20}
    planning_mode = payload.get("planning_mode", "everyday_accessibility")
    if planning_mode not in PLANNING_MODES:
        raise ValueError("planning_mode must be one of: " + ", ".join(sorted(PLANNING_MODES)))
    values: dict[str, Any] = {
        "unit_id": payload["unit_id"],
        "profile_id": payload.get("profile_id", "adult"),
        "scenario": payload.get("scenario", "N0_undisrupted"),
        "planning_mode": planning_mode,
        "selected_candidate_ids": tuple(selected),
    }
    for field, cap in limits.items():
        value = payload.get(field, min(10, cap))
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= cap:
            raise ValueError(f"{field} must be an integer in 1..{cap}.")
        values[field] = value
    if values["max_create_candidates"] + values["max_upgrade_candidates"] > 20:
        raise ValueError("API pilot candidate cap is 20 across create and upgrade.")
    for field, default in {"max_access_cost_s": 900.0, "snap_threshold_m": 75.0}.items():
        value = payload.get(field, default)
        if not isinstance(value, Real) or isinstance(value, bool) or value <= 0:
            raise ValueError(f"{field} must be positive numeric.")
        values[field] = float(value)
    return PilotConfig(**values)


def json_safe(value: Any) -> Any:
    if is_dataclass(value):
        return json_safe(asdict(value))
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    return value


PAPER01_INPUTS = ["data/paper01/manifest.json (SHA-256 izli Makale 01 türevleri)"]
PROVENANCE_PRESETS: dict[str, dict[str, Any]] = {
    "pilot": dict(
        method="Sınırlı tek-mahalle NSGA-II pilotu; her kromozom kapasite-kısıtlı leksikografik U→C LP ile değerlendirilir",
        engine="engine.pilot + engine.nsga2_runner + engine.portfolio",
        inputs=["03_data_repository (pilot girdi manifesti yanıtta)"],
        status="pilot_not_final",
        assumptions=["Maliyet bağıl vekildir (TL değil).", "Park girişleri temsil noktası + ağ snap'i ile yaklaşıktır."],
        pending_data=["Doğrulanmış park girişleri", "Kalibre kapasite ve maliyet", "paretiz_core nihai koşusu"],
    ),
    "exact": dict(
        method="Küçük örnek SciPy/HiGHS MIP kesin referansı",
        engine="engine.exact_reference",
        inputs=["istekte verilen azaltılmış örnek"],
        status="exploratory",
        assumptions=["'optimal' yalnız çözücü kanıtlı optimum bildirdiğinde kullanılır."],
    ),
    "experiment": dict(
        method="Pilot NSGA-II çoklu-seed deney orkestrasyonu",
        engine="engine.experiment",
        inputs=["istekte verilen pilot yapılandırması"],
        status="pilot_not_final",
    ),
    "equity": dict(
        method="Nüfus-ağırlıklı Gini, Atkinson ve kümülatif erişim",
        engine="engine.equity",
        inputs=["istekte verilen talep ve tahsis kayıtları"],
        status="exploratory",
    ),
    "delta": dict(
        method="Önce/sonra portföy farkı (ortak LP değerlendiricisi)",
        engine="engine.scenario_delta",
        inputs=["istekte verilen portföy örneği"],
        status="exploratory",
    ),
    "intelligence": dict(
        method="Makale 01 göstergeleri (ağ 2SFCA, kapasite/tahsis, kırılganlık) ve mekânsal Gini",
        engine="engine.paper_intelligence",
        inputs=PAPER01_INPUTS,
        status="exploratory",
        assumptions=["Teşhis katmanıdır; optimizasyon sonucu değildir."],
    ),
    "accessibility": dict(
        method="Profil-ağırlıklı Dijkstra servis alanı / denetlenmiş ağ 2SFCA / H3 aktarımı",
        engine="engine.accessibility",
        inputs=["DİRİ park arzı ve İBB yol ağı (salt-okunur yerel kopya)"],
        status="exploratory",
    ),
    "routing": dict(
        method="Profil-duyarlı çok duraklı ağ rotası (zero2route3d mantığı)",
        engine="engine.zero2route3d",
        inputs=["İBB yol ağı yerel kopyası", "DEM"],
        status="exploratory",
    ),
    "prototype": dict(
        method="A11/A12 TİK1 prototip çıktıları kataloğu",
        engine="engine.dashboard",
        inputs=["06_analysis_outputs (A11/A12 CSV)"],
        status="prototype_not_final",
        assumptions=["Öklid maliyet, kapasitesiz atama ve 3 seed: nihai kanıt standardını karşılamaz."],
    ),
}


def with_provenance(result: Any, preset: str) -> Any:
    """Attach the preset provenance block to a dict result that does not carry one yet."""
    if isinstance(result, dict) and "provenance" not in result:
        result = {**result, "provenance": provenance(**PROVENANCE_PRESETS[preset])}
    return result


class _EtagJsonCache:
    """Serialised-bytes cache for deterministic GET payloads with strong ETags (pattern from DİRİ).

    Large layers (study area 1.4 MB, mahalle intelligence 2.9 MB) are built once
    per process; a revalidating browser gets 304 and a gzip client gets the
    pre-compressed body, so GZipMiddleware does not recompress megabytes.
    """

    def __init__(self, max_entries: int = 48):
        self._entries: OrderedDict[str, tuple[str, bytes, bytes]] = OrderedDict()
        self._lock = Lock()
        self._max = max_entries

    def respond(self, request: Any, key: str, build: Any) -> Any:
        from fastapi.responses import Response

        with self._lock:
            entry = self._entries.get(key)
            if entry is not None:
                self._entries.move_to_end(key)
        if entry is None:
            body = json.dumps(json_safe(build()), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            etag = '"' + hashlib.blake2b(body, digest_size=16).hexdigest() + '"'
            entry = (etag, body, gzip.compress(body, compresslevel=6))
            with self._lock:
                self._entries[key] = entry
                while len(self._entries) > self._max:
                    self._entries.popitem(last=False)
        etag, body, compressed = entry
        headers = {"ETag": etag, "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        if "gzip" in request.headers.get("accept-encoding", "").lower():
            headers["Content-Encoding"] = "gzip"
            return Response(compressed, media_type="application/json", headers=headers)
        return Response(body, media_type="application/json", headers=headers)


def create_app() -> Any:
    try:
        from fastapi import FastAPI, HTTPException, Response
        from fastapi.middleware.gzip import GZipMiddleware
        from fastapi.responses import JSONResponse
    except ImportError as exc:  # pragma: no cover - depends on local optional package
        raise RuntimeError("FastAPI is optional and not installed. Install 'fastapi' and an ASGI server to serve this adapter.") from exc

    app = FastAPI(title=APP_TITLE, version=APP_VERSION, docs_url="/docs")
    served_fingerprint = source_fingerprint()
    final_runs = FinalRunStore(published_dir(), THESIS_ROOT / "06_analysis_outputs" / "final_runs")
    etag_cache = _EtagJsonCache()
    explorer = RunExplorer(final_runs, THESIS_ROOT)
    scorecard_cache: OrderedDict[str, bytes] = OrderedDict()
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    tile_hosts = "https://server.arcgisonline.com https://tile.openstreetmap.org https://s3.amazonaws.com"
    content_security_policy = "; ".join([
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "font-src 'self' data:",
        f"img-src 'self' data: blob: {tile_hosts}",
        f"connect-src 'self' {tile_hosts}",
        "worker-src 'self' blob:",
        "child-src 'self' blob:",
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "form-action 'self'",
    ])

    @app.middleware("http")
    async def cache_and_security_headers(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        if "cache-control" not in response.headers:
            # Validator-carrying responses (static files, ETag'd layers) revalidate; the rest is never cached.
            response.headers["Cache-Control"] = "no-cache" if "etag" in response.headers else "no-store"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if not request.url.path.startswith(("/docs", "/redoc", "/openapi")):
            response.headers.setdefault("Content-Security-Policy", content_security_policy)
        return response

    @app.middleware("http")
    async def access_guard(request: Request, call_next: Any) -> Any:
        """Loopback-only by default, HTTP Basic when PARETIZ_AUTH_FILE is set (api/access.py).

        Registered last, so it runs first: a refused request never reaches a handler.
        PBKDF2 runs in the thread pool, not on the event loop.
        """
        from starlette.concurrency import run_in_threadpool

        denied = await run_in_threadpool(
            access.check,
            request.url.path,
            request.client.host if request.client else "",
            request.headers.get("authorization", ""),
        )
        if denied is not None:
            status, body, headers = denied
            return JSONResponse(status_code=status, content=body, headers=headers)
        return await call_next(request)
    catalog = OutputCatalog(THESIS_ROOT)
    dashboard = DashboardData(THESIS_ROOT)
    spatial = SpatialData(THESIS_ROOT)
    platform_root = Path(__file__).resolve().parents[1]
    paper_intelligence = PaperIntelligenceData(platform_root / "data" / "paper01")
    storage_path, storage_root = registry_storage_paths(platform_root)
    try:
        registry = JsonRunRegistry(storage_path, storage_root=storage_root)
    except RunRegistryStorageError as exc:
        raise RuntimeError(f"Local run registry configuration failed: {exc}") from exc
    artifact_path, artifact_root = artifact_storage_paths(platform_root)
    try:
        artifact_store = JsonExperimentArtifactStore(artifact_path, storage_root=artifact_root)
    except ExperimentArtifactStorageError as exc:
        raise RuntimeError(f"Local experiment artifact configuration failed: {exc}") from exc

    def health_payload() -> dict[str, object]:
        return {
            "status": "ok",
            "service": "paretiz",
            "version": APP_VERSION,
            "source_fingerprint": served_fingerprint,
            "execution": "pilot_runner_available_final_results_from_paretiz_core_only",
            "final_runs": final_runs.status(),
            "auth_mode": "http_basic" if os.environ.get(access.AUTH_ENV) else "loopback_only",
        }

    @app.get("/api/health")
    def open_health() -> dict[str, object]:
        """Unauthenticated monitoring probe; carries no thesis data."""
        return health_payload()

    @app.get("/api/v1/health")
    def health() -> dict[str, object]:
        return health_payload()

    @app.get("/api/v1/final-runs")
    def list_final_runs() -> dict[str, object]:
        """Published paretiz_core runs (read-only). Empty until A1 publishes a run."""
        try:
            runs = final_runs.summaries()
            status = final_runs.status()
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=503, detail=f"Yayımlanmış koşu deposu okunamadı: {exc}") from exc
        return {
            "contract_schema": CONTRACT_SCHEMA,
            "published": status,
            "runs": runs,
            "notice": "Nihai sonuçlar yalnız paretiz_core koşularından okunur; research_result_ready=false olan koşu 'nihai sonuç değil' olarak gösterilir.",
        }

    @app.get("/api/v1/final-runs/schema")
    def final_run_schema() -> Any:
        return json.loads((platform_root / "contracts" / "final_run_v1.schema.json").read_text(encoding="utf-8"))

    def _published_run(run_id: str) -> Any:
        try:
            return final_runs.get(run_id)
        except FinalRunNotFound as exc:
            raise HTTPException(status_code=404, detail="Yayımlanmış böyle bir nihai koşu yok.") from exc
        except ContractInvalid as exc:
            raise HTTPException(status_code=502, detail=f"Koşu sözleşmesi geçersiz: {exc}") from exc

    @app.get("/api/v1/final-runs/{run_id}/front")
    def final_run_front(run_id: str, request: Request) -> Any:
        """Compact front for the Pareto explorer (objectives, seeds, exact reference, selection frequency)."""
        run = _published_run(run_id)
        return etag_cache.respond(request, f"front|{run_id}|{run.entry['contract_sha256']}", lambda: explorer.front(run))

    @app.get("/api/v1/final-runs/{run_id}/frequency-map")
    def final_run_frequency_map(run_id: str, request: Request) -> Any:
        run = _published_run(run_id)
        try:
            return etag_cache.respond(request, f"freq|{run_id}|{run.entry['contract_sha256']}", lambda: explorer.frequency_map(run))
        except (OSError, ImportError) as exc:
            raise HTTPException(status_code=503, detail=f"Aday geometrisi okunamadı: {exc}") from exc

    @app.get("/api/v1/final-runs/{run_id}/portfolios/{solution_id}")
    def final_run_portfolio(run_id: str, solution_id: str) -> dict[str, object]:
        run = _published_run(run_id)
        try:
            return json_safe(explorer.portfolio(run, solution_id))
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Bu koşuda böyle bir Pareto portföyü yok.") from exc

    @app.get("/api/v1/final-runs/{run_id}/portfolios/{solution_id}/scorecard.pdf")
    def final_run_scorecard(run_id: str, solution_id: str, lang: str = "tr") -> Any:
        """Two-page A4 portfolio scorecard (ReportLab), Turkish by default, ``?lang=en`` for English; read-only."""
        from engine.i18n import LANGS
        from engine.scorecard import build_portfolio_scorecard

        if lang not in LANGS:
            raise HTTPException(status_code=422, detail="lang: tr | en")
        run = _published_run(run_id)
        key = f"{run_id}|{solution_id}|{run.entry['contract_sha256']}|{lang}"
        body = scorecard_cache.get(key)
        if body is None:
            try:
                portfolio = json_safe(explorer.portfolio(run, solution_id))
            except KeyError as exc:
                raise HTTPException(status_code=404, detail="Bu koşuda böyle bir Pareto portföyü yok.") from exc
            body = build_portfolio_scorecard(portfolio, json_safe(explorer.front(run)), json_safe(explorer.frequency_map(run)),
                                             run.contract["provenance"], lang=lang)
            scorecard_cache[key] = body
            while len(scorecard_cache) > 16:
                scorecard_cache.popitem(last=False)
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in f"{run_id}_{solution_id}")
        return Response(body, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="paretiz-{"scorecard" if lang == "en" else "karne"}-{safe}.pdf"', "Content-Language": lang})

    @app.get("/api/v1/methodology/references")
    def methodology_references() -> dict[str, object]:
        """Verified references for the methodology manual (thesis bib, read-only)."""
        return methodology.references(THESIS_ROOT)

    @app.get("/api/v1/map/tiles")
    def map_tile_catalog() -> dict[str, object]:
        return spatial.tile_catalog()

    @app.get("/api/v1/map/tiles/{layer_id}/{z}/{x}/{y}.pbf")
    def map_vector_tile(layer_id: str, z: int, x: int, y: int) -> Any:
        """Mapbox Vector Tile of a large local layer (DİRİ mvt encoder). 204 when empty or out of zoom range."""
        try:
            body = spatial.vector_tile(layer_id, z, x, y)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if not body:
            return Response(status_code=204, headers={"Cache-Control": "public, max-age=3600"})
        # Cut from read-only sources; a restart with new data changes nothing on disk, so an hour is safe.
        return Response(body, media_type="application/vnd.mapbox-vector-tile", headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/api/v1/final-runs/{run_id}")
    def get_final_run(run_id: str) -> dict[str, object]:
        try:
            return final_run_detail(final_runs.get(run_id))
        except FinalRunNotFound as exc:
            raise HTTPException(status_code=404, detail="Yayımlanmış böyle bir nihai koşu yok.") from exc
        except ContractInvalid as exc:
            raise HTTPException(status_code=502, detail=f"Koşu sözleşmesi geçersiz: {exc}") from exc

    @app.get("/api/v1/study")
    def study() -> dict[str, object]:
        return STUDY_METADATA

    @app.get("/api/v1/profiles")
    def profiles() -> dict[str, object]:
        return {"profiles": PROFILE_CATALOG}

    @app.get("/api/v1/planning-modes")
    def planning_modes() -> dict[str, object]:
        return {"planning_modes": list(PLANNING_MODE_CATALOG)}

    @app.get("/api/v1/intelligence/catalog")
    def intelligence_catalog(request: Request) -> Any:
        """List copied Paper 01 layers, Turkish metrics and intervention classes."""
        try:
            return etag_cache.respond(request, "intelligence-catalog", lambda: with_provenance(paper_intelligence.catalog(), "intelligence"))
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/intelligence/units")
    def intelligence_units(
        request: Request,
        scale: str = "mahalle",
        metric: str = "acil_yetersizlik",
        bbox: str | None = None,
        limit: int = 20000,
    ) -> dict[str, object]:
        """Return mahalle or complete true-H3 intelligence as EPSG:4326 GeoJSON."""
        try:
            bbox_values = [float(value) for value in bbox.split(",")] if bbox else None
            return etag_cache.respond(
                request,
                f"units|{scale}|{metric}|{bbox_values}|{limit}",
                lambda: with_provenance(paper_intelligence.units(scale, metric, bbox=bbox_values, limit=limit), "intelligence"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/intelligence/inequality")
    def intelligence_inequality(
        scale: str = "mahalle",
        metric: str = "acil_yetersizlik",
        k_neighbors: int = 8,
        permutations: int = 99,
        seed: int = 42,
    ) -> dict[str, object]:
        """Run classic and spatial Gini at mahalle or populated-grid scale."""
        try:
            return with_provenance(paper_intelligence.inequality(
                scale,
                metric,
                k_neighbors=k_neighbors,
                permutations=permutations,
                seed=seed,
            ), "intelligence")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/intelligence/interventions")
    def intelligence_interventions(
        request: Request,
        kind: str = "create",
        bbox: str | None = None,
        limit: int = 3000,
    ) -> dict[str, object]:
        """Return Paper 01 protect/upgrade/connect/create candidate geometries."""
        try:
            bbox_values = [float(value) for value in bbox.split(",")] if bbox else None
            return etag_cache.respond(
                request,
                f"interventions|{kind}|{bbox_values}|{limit}",
                lambda: with_provenance(paper_intelligence.interventions(kind, bbox=bbox_values, limit=limit), "intelligence"),
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/v1/mobility/edge-cost")
    def mobility_edge_cost(payload: dict[str, Any]) -> dict[str, object]:
        try:
            return preview_edge_cost(payload)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/v1/exact-reference/solve")
    def exact_reference_solve(payload: dict[str, Any]) -> dict[str, object]:
        try:
            return with_provenance(solve_exact_reference_payload(payload), "exact")
        except ExactReferenceUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/v1/pilot/units")
    def pilot_units(limit: int = 100) -> dict[str, object]:
        try:
            return {"units": list_pilot_units(THESIS_ROOT, limit), "pilot_not_thesis_result": True}
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(status_code=422 if isinstance(exc, ValueError) else 503, detail=str(exc)) from exc

    @app.post("/api/v1/pilot/evaluate")
    def pilot_evaluate(payload: dict[str, Any]) -> dict[str, object]:
        try:
            if not SCIPY_LINPROG_AVAILABLE:
                raise RuntimeError("SciPy optimize.linprog is unavailable for pilot evaluation.")
            prepared = prepare_pilot_instance(THESIS_ROOT, pilot_config_from_payload(payload))
            if prepared.instance is None:
                return json_safe({"status": prepared.status, "research_result_ready": False, "preparation": prepared})
            from engine.portfolio import evaluate_portfolio
            result = evaluate_portfolio(prepared.instance, prepared.metadata.get("selected_candidate_ids", payload.get("selected_candidate_ids", [])))
            return with_provenance(json_safe({"status": "completed_pilot" if result.success else "pilot_evaluation_unsolved", "research_result_ready": False, "preparation": prepared, "evaluation": result}), "pilot")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/v1/pilot/optimize")
    def pilot_optimize(payload: dict[str, Any]) -> dict[str, object]:
        allowed = {"unit_id", "profile_id", "scenario", "max_demands", "max_existing_parks", "max_create_candidates", "max_upgrade_candidates", "max_access_cost_s", "snap_threshold_m", "budget_proxy", "seed", "population_size", "generations", "max_evaluations"}
        if not isinstance(payload, dict) or set(payload) - allowed:
            raise HTTPException(status_code=422, detail="Unsupported pilot optimisation payload field(s).")
        try:
            if not SCIPY_LINPROG_AVAILABLE:
                raise RuntimeError("SciPy optimize.linprog is unavailable for pilot optimisation.")
            config = pilot_config_from_payload({key: value for key, value in payload.items() if key in {"unit_id", "profile_id", "scenario", "max_demands", "max_existing_parks", "max_create_candidates", "max_upgrade_candidates", "max_access_cost_s", "snap_threshold_m"}})
            budget = _number(payload.get("budget_proxy"), "budget_proxy")
            seed = payload.get("seed", 101)
            if not isinstance(seed, int) or isinstance(seed, bool):
                raise ValueError("seed must be an integer.")
            pop, gen, evaluations = payload.get("population_size", 20), payload.get("generations", 10), payload.get("max_evaluations", 400)
            if not all(isinstance(x, int) and not isinstance(x, bool) for x in (pop, gen, evaluations)) or not 2 <= pop <= 30 or not 0 <= gen <= 30 or not pop <= evaluations <= 900:
                raise ValueError("API pilot caps: population 2..30, generations 0..30, evaluations population..900.")
            result = run_nsga2_pilot_real(THESIS_ROOT, config, budget_proxy=budget, seeds=(seed,), nsga_config=NSGA2Config(population_size=pop, generations=gen, max_evaluations=evaluations))
            return with_provenance(json_safe(result), "pilot")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/v1/mcda/compromise")
    def mcda_compromise(payload: dict[str, Any]) -> dict[str, object]:
        """Post-hoc TOPSIS ranking of already-computed Pareto solutions.

        Kapsam: tez Pareto kümesini tek puana indirgemez; bu uç yalnız kullanıcının
        açıkça verdiği ağırlıklarla ayrı, açıklanabilir bir post-hoc katman üretir.
        Eksik amaç değeri sıfırla doldurulmaz; istek 422 ile reddedilir.
        """
        try:
            method = str(payload.get("method", "topsis")).lower()
            if method != "topsis":
                raise ValueError("Yalnız 'topsis' desteklenir; VIKOR/PROMETHEE tez kapsamı dışında arşivlendi.")
            raw_solutions = payload.get("solutions", [])
            if not isinstance(raw_solutions, list) or not raw_solutions:
                raise ValueError("solutions list is required and cannot be empty.")

            def objective(item: dict[str, Any], keys: tuple[str, ...], index: int, label: str) -> float:
                for key in keys:
                    if item.get(key) is not None:
                        return _number(item[key], label)
                objectives = item.get("objectives")
                if isinstance(objectives, list) and len(objectives) > index and objectives[index] is not None:
                    return _number(objectives[index], label)
                raise ValueError(f"{label} eksik; sıfırla doldurulmaz (veri yok).")

            candidates: list[MCDACandidateSolution] = []
            for item in raw_solutions:
                if not isinstance(item, dict):
                    raise ValueError("each solution must be an object.")
                candidates.append(MCDACandidateSolution(
                    solution_id=str(item.get("solution_id") or item.get("id") or f"sol_{len(candidates) + 1}"),
                    selected_candidate_ids=tuple(str(x) for x in (item.get("selected_candidate_ids") or item.get("selected_candidates") or [])),
                    unmet_demand=objective(item, ("unmet_demand",), 0, "unmet_demand"),
                    network_access_cost=objective(item, ("network_access_cost", "total_travel_time"), 1, "network_access_cost"),
                    cvar_risk_p90=objective(item, ("cvar_risk_p90", "cvar_risk"), 2, "cvar_risk_p90"),
                    proxy_cost=objective(item, ("proxy_cost", "budget_cost"), 3, "proxy_cost"),
                ))
            w_in = payload.get("weights") or {}
            weights = {
                "U": _number(w_in.get("w_u", w_in.get("U", 0.25)), "w_u"),
                "C": _number(w_in.get("w_c", w_in.get("C", 0.25)), "w_c"),
                "R": _number(w_in.get("w_r", w_in.get("R", 0.25)), "w_r"),
                "Q": _number(w_in.get("w_q", w_in.get("Q", 0.25)), "w_q"),
            }
            topsis_res = run_topsis_compromise_ranking(candidates, weights)
            ranked = [
                {
                    "solution_id": item.solution_id,
                    "selected_candidate_ids": list(item.selected_candidate_ids),
                    "rank": item.rank,
                    "closeness": item.closeness_score,
                    "closeness_score": item.closeness_score,
                    "dist_to_ideal": item.dist_to_ideal,
                    "dist_to_anti_ideal": item.dist_to_anti_ideal,
                    "unmet_demand": item.objectives[0],
                    "network_access_cost": item.objectives[1],
                    "cvar_risk_p90": item.objectives[2],
                    "proxy_cost": item.objectives[3],
                }
                for item in topsis_res.rankings
            ]
            return json_safe({
                "method": "topsis",
                "weights": weights,
                "rankings": ranked,
                "top_solution_id": ranked[0]["solution_id"] if ranked else None,
                "interpretation": "post_hoc_preference_layer_not_thesis_result",
                "provenance": provenance(
                    method="TOPSIS post-hoc tercih sıralaması (Hwang & Yoon 1981)",
                    engine="engine.mcda",
                    inputs=["istekte verilen Pareto çözümleri"],
                    assumptions=["Ağırlıklar kullanıcı tercihidir; Pareto kümesinin yerine geçmez."],
                    status="exploratory",
                ),
            })
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/v1/scenarios/validate")
    def scenario_validation(payload: dict[str, Any]) -> dict[str, object]:
        return validate_scenario(payload)

    @app.get("/api/v1/analysis-outputs")
    def analysis_outputs() -> dict[str, object]:
        return {"outputs": catalog.list(), "summary": catalog.summary()}

    @app.get("/api/v1/analysis-outputs/summary")
    def analysis_output_summary() -> dict[str, object]:
        return catalog.summary()

    def dashboard_limit(limit: int | None) -> int:
        try:
            return dashboard.validate_limit(limit)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/v1/dashboard/overview")
    def dashboard_overview() -> dict[str, object]:
        return with_provenance(dashboard.overview(), "prototype")

    @app.get("/api/v1/dashboard/baseline")
    def dashboard_baseline(limit: int | None = None) -> dict[str, object]:
        return with_provenance(dashboard.baseline_rows(dashboard_limit(limit)), "prototype")

    @app.get("/api/v1/dashboard/pareto")
    def dashboard_pareto(limit: int | None = None) -> dict[str, object]:
        return with_provenance(dashboard.pareto_rows(dashboard_limit(limit)), "prototype")

    @app.get("/api/v1/dashboard/seed-diagnostics")
    def dashboard_seeds(limit: int | None = None) -> dict[str, object]:
        return with_provenance(dashboard.seed_diagnostics(dashboard_limit(limit)), "prototype")

    @app.get("/api/v1/dashboard/candidate-stability")
    def dashboard_stability(limit: int | None = None) -> dict[str, object]:
        return with_provenance(dashboard.candidate_stability(dashboard_limit(limit)), "prototype")

    @app.get("/api/v1/dashboard/planning-screen")
    def dashboard_planning(limit: int | None = None) -> dict[str, object]:
        return with_provenance(dashboard.planning_screen(dashboard_limit(limit)), "prototype")

    @app.get("/api/v1/dashboard/reproducibility")
    def dashboard_reproducibility(limit: int | None = None) -> dict[str, object]:
        return with_provenance(dashboard.reproducibility(dashboard_limit(limit)), "prototype")

    @app.get("/api/v1/map/status")
    def map_status() -> dict[str, str]:
        return spatial.status()

    @app.get("/api/v1/map/layers")
    def map_layers() -> dict[str, object]:
        try:
            return spatial.layer_catalog()
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/map/data-health")
    def map_data_health() -> dict[str, object]:
        try:
            return spatial.data_health()
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/map/osm/cache-metadata")
    @app.get("/api/v1/map/osm/cache/stats")
    def map_osm_cache_metadata() -> dict[str, object]:
        return spatial.osm_cache_metadata()

    @app.get("/api/v1/map/osm/{kind}")
    def map_osm(kind: str, bbox: str, limit: int = 5000) -> dict[str, object]:
        try:
            return spatial.osm_layer(kind, bbox, limit)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/map/layer/{layer_id}/download")
    def map_layer_download(layer_id: str, limit: int = 10000, bbox: str | None = None, offset: int = 0) -> Any:
        try:
            result = spatial.layer(layer_id, limit, bbox, offset)
            safe_name = "".join(character if character.isalnum() or character in {"-", "_"} else "_" for character in layer_id)
            headers = {
                "Content-Disposition": f'attachment; filename="paretiz-{safe_name}.geojson"',
                "X-Total-Count": str(result.get("total", 0)),
                "X-Returned-Count": str(result.get("returned", 0)),
                "X-Truncated": "true" if result.get("truncated") else "false",
            }
            features_dict = result["features"]
            if result.get("truncated"):
                features_dict["note"] = f"Bu indirme 10.000 kayıt sınırı ile sınırlandırılmıştır ({result.get('total', 0)} kayıttan {result.get('returned', 0)} kayıt döndürüldü); daha büyük alanlar için bbox filtreleme kullanın."
            return Response(content=json.dumps(features_dict, ensure_ascii=False), media_type="application/geo+json", headers=headers)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/map/layer/{layer_id}")
    def map_layer(layer_id: str, limit: int | None = None, bbox: str | None = None, offset: int = 0) -> dict[str, object]:
        try:
            return spatial.layer(layer_id, limit, bbox, offset)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/map/layer/{layer_id}/schema")
    def map_layer_schema(layer_id: str) -> dict[str, object]:
        try:
            return spatial.layer_schema(layer_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/mahalle-rankings")
    def mahalle_rankings(metric: str = "pop_total", limit: int = 10, descending: bool = True) -> dict[str, object]:
        try:
            return spatial.mahalle_rankings(metric, limit, descending)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/mahalle/{unit_id}/context")
    def mahalle_context(unit_id: str) -> dict[str, object]:
        try:
            return spatial.mahalle_context(unit_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/mahalle/{unit_id:path}")
    def mahalle_profile(unit_id: str) -> dict[str, object]:
        try:
            return spatial.mahalle_profile(unit_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/map/study-area")
    def map_study_area(request: Request) -> Any:
        try:
            return etag_cache.respond(request, "study-area", spatial.study_area)
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/map/candidates")
    def map_candidates(request: Request, kind: str, limit: int | None = None) -> Any:
        try:
            return etag_cache.respond(request, f"candidates|{kind}|{limit}", lambda: spatial.candidates(kind, limit))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/runs")
    def runs() -> dict[str, object]:
        try:
            return {"runs": [record.to_dict() for record in registry.list()], "integrity": registry.integrity_summary()}
        except RunRegistryStorageError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/runs/integrity")
    def runs_integrity() -> dict[str, object]:
        try:
            return registry.integrity_summary()
        except RunRegistryStorageError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/v1/runs", status_code=201)
    def register_run(payload: dict[str, Any]) -> dict[str, object]:
        validation = validate_scenario(payload)
        if not validation["valid"]:
            raise HTTPException(status_code=422, detail=validation)
        return registry.register(payload).to_dict()

    @app.get("/api/v1/runs/{run_id}")
    def run(run_id: str) -> dict[str, object]:
        record = registry.get(run_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Run registration not found.")
        return record.to_dict()

    @app.get("/api/v1/experiment-artifacts")
    def experiment_artifacts(
        offset: int = 0, limit: int = 25, status: str | None = None,
        planning_mode: str | None = None, profile_id: str | None = None,
    ) -> dict[str, object]:
        try:
            rows, total = artifact_store.list(
                offset=offset, limit=limit, status=status,
                planning_mode=planning_mode, profile_id=profile_id,
            )
            return {
                "artifacts": [row.to_dict() for row in rows], "offset": offset,
                "limit": limit, "total": total, "integrity": artifact_store.integrity_summary(),
            }
        except ExperimentArtifactStorageError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/v1/experiment-artifacts/integrity")
    def experiment_artifacts_integrity() -> dict[str, object]:
        try:
            return artifact_store.integrity_summary()
        except ExperimentArtifactStorageError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/v1/experiment-artifacts/{artifact_id}/verify")
    def verify_experiment_artifact(artifact_id: str) -> dict[str, object]:
        try:
            result = artifact_store.verify(artifact_id)
        except ExperimentArtifactStorageError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        if result is None:
            raise HTTPException(status_code=404, detail="Experiment evidence artifact not found.")
        return result

    @app.get("/api/v1/experiment-artifacts/{artifact_id}")
    def experiment_artifact(artifact_id: str) -> dict[str, object]:
        record = artifact_store.get(artifact_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Experiment evidence artifact not found.")
        return record.to_dict()

    @app.post("/api/v1/gates/audit")
    def gates_audit(payload: dict[str, Any]) -> dict[str, object]:
        try:
            report = evaluate_research_readiness(payload)
            return report.to_dict()
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/v1/mcda/topsis")
    def mcda_topsis(payload: dict[str, Any]) -> dict[str, object]:
        try:
            raw_solutions = payload.get("solutions", [])
            weights = payload.get("weights")
            sol_objects = []
            for s in raw_solutions:
                objs = s.get("objectives", {})
                sol_objects.append(MCDACandidateSolution(
                    solution_id=str(s.get("solution_id", s.get("seed", "sol"))),
                    selected_candidate_ids=tuple(s.get("selected_candidate_ids", [])),
                    unmet_demand=float(objs.get("U", s.get("unmet_demand", 0.0))),
                    network_access_cost=float(objs.get("C", s.get("network_access_cost", 0.0))),
                    cvar_risk_p90=float(objs.get("R", s.get("cvar_risk_p90", 0.0))),
                    proxy_cost=float(objs.get("Q", s.get("proxy_cost", 0.0))),
                ))
            report = run_topsis_compromise_ranking(sol_objects, weights)
            return report.to_dict()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/v1/allocation-flowlines")
    def allocation_flowlines(payload: dict[str, Any]) -> dict[str, object]:
        try:
            demands = {k: (float(v[0]), float(v[1])) for k, v in payload.get("demand_coords", {}).items()}
            facilities = {k: (float(v[0]), float(v[1])) for k, v in payload.get("facility_coords", {}).items()}
            allocs = [
                (str(item[0]), str(item[1]), float(item[2]), float(item[3]))
                for item in payload.get("allocations", [])
            ]
            profile_id = str(payload.get("profile_id", "adult"))
            return build_allocation_flowlines_geojson(demands, facilities, allocs, profile_id=profile_id)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/v1/experiment/run")
    def run_experiment_endpoint(payload: dict[str, Any]) -> dict[str, object]:
        if not SCIPY_LINPROG_AVAILABLE:
            raise HTTPException(status_code=503, detail="SciPy optimize.linprog is required for experiment execution.")
        try:
            if not isinstance(payload, dict) or not payload.get("unit_id"):
                raise ValueError("unit_id is required.")
            budget_proxy = float(payload.get("budget_proxy", 5000.0))
            config = PilotConfig(
                unit_id=str(payload["unit_id"]),
                profile_id=str(payload.get("profile_id", "adult")),
                scenario=str(payload.get("scenario", "N0_undisrupted")),
                planning_mode=str(payload.get("planning_mode", "everyday_accessibility")),
                max_demands=int(payload.get("max_demands", 25)),
                max_existing_parks=int(payload.get("max_existing_parks", 8)),
                max_create_candidates=int(payload.get("max_create_candidates", 6)),
                max_upgrade_candidates=int(payload.get("max_upgrade_candidates", 6)),
            )
            seeds = tuple(int(s) for s in payload.get("seeds", STANDARD_10_SEEDS))
            prepared = prepare_pilot_instance(THESIS_ROOT, config)
            if prepared.status != "prepared" or prepared.instance is None:
                raise ValueError(f"Pilot instance preparation failed: {prepared.status}")
            exact_verified = bool(payload.get("exact_reference_verified", False))
            exp_result = run_batch_experiment(
                prepared.instance,
                budget_proxy=budget_proxy,
                planning_mode=config.planning_mode,
                profile_id=config.profile_id,
                scenario=config.scenario,
                candidate_ids=payload.get("candidate_ids"),
                seeds=seeds,
                config=NSGA2Config(
                    population_size=int(payload.get("population_size", 40)),
                    generations=int(payload.get("generations", 40)),
                    max_evaluations=int(payload.get("max_evaluations", 2000)),
                ),
                input_manifest_hashes=prepared.metadata.get("input_manifest_hashes"),
                exact_reference_verified=exact_verified,
                metadata=prepared.metadata,
            )
            result = exp_result.to_dict()
            artifact = artifact_store.append(result)
            return with_provenance({**result, "evidence_artifact": artifact.to_dict()}, "experiment")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ExperimentArtifactStorageError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/v1/equity/evaluate")
    def equity_evaluate(payload: dict[str, Any]) -> dict[str, object]:
        try:
            raw_demands = payload.get("demands", [])
            raw_allocations = payload.get("allocations", [])
            penalty = float(payload.get("unreachable_cost_penalty_s", 1800.0))
            demands = [
                (str(d["id"]), float(d["pop"]), float(d.get("vulnerability", 1.0)))
                for d in raw_demands
            ]
            allocs = [
                (str(a[0]), str(a[1]), float(a[2]), float(a[3]))
                for a in raw_allocations
            ]
            report = evaluate_spatial_equity(demands, allocs, unreachable_cost_penalty_s=penalty)
            return with_provenance(report.to_dict(), "equity")
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/v1/scenarios/compare-delta")
    def scenarios_compare_delta(payload: dict[str, Any]) -> dict[str, object]:
        if not SCIPY_LINPROG_AVAILABLE:
            raise HTTPException(status_code=503, detail="SciPy optimize.linprog is required for scenario evaluation.")
        try:
            if not isinstance(payload, dict) or not payload.get("unit_id"):
                raise ValueError("unit_id is required.")
            config = PilotConfig(
                unit_id=str(payload["unit_id"]),
                profile_id=str(payload.get("profile_id", "adult")),
                scenario=str(payload.get("scenario", "N0_undisrupted")),
                planning_mode=str(payload.get("planning_mode", "everyday_accessibility")),
                max_demands=int(payload.get("max_demands", 25)),
                max_existing_parks=int(payload.get("max_existing_parks", 8)),
                max_create_candidates=int(payload.get("max_create_candidates", 6)),
                max_upgrade_candidates=int(payload.get("max_upgrade_candidates", 6)),
            )
            prepared = prepare_pilot_instance(config, data_root=spatial.repository_path)
            if prepared.status != "prepared" or prepared.instance is None:
                raise ValueError(f"Pilot instance preparation failed: {prepared.status}")
            interventions = tuple(payload.get("selected_candidate_ids", []))
            delta_report = compare_portfolio_scenarios(prepared.instance, interventions)
            return with_provenance(delta_report.to_dict(), "delta")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/v1/routing/calculate")
    def routing_calculate(payload: dict[str, Any]) -> dict[str, object]:
        try:
            if not isinstance(payload, dict):
                raise ValueError("JSON object body required.")
            waypoints = payload.get("waypoints")
            if waypoints is not None:
                if not isinstance(waypoints, list) or not 2 <= len(waypoints) <= 26:
                    raise ValueError("waypoints must contain 2 to 26 ordered [lon, lat] stops.")
                if any(not isinstance(point, (list, tuple)) or len(point) < 2 for point in waypoints):
                    raise ValueError("Every waypoint must be a [lon, lat] coordinate.")
                stops = [[float(point[0]), float(point[1])] for point in waypoints]
                if any(not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90) for point in stops):
                    raise ValueError("Every waypoint must be a valid WGS84 [lon, lat] coordinate.")
                origin, destination = stops[0], stops[-1]
            else:
                origin = payload.get("origin")
                destination = payload.get("destination")
                stops = None
            if not origin or not destination or len(origin) < 2 or len(destination) < 2:
                raise ValueError("origin and destination [lon, lat] coordinates are required.")
            origin = [float(origin[0]), float(origin[1])]
            destination = [float(destination[0]), float(destination[1])]
            if not (-180 <= origin[0] <= 180 and -90 <= origin[1] <= 90):
                raise ValueError("origin must be a valid WGS84 [lon, lat] coordinate.")
            if not (-180 <= destination[0] <= 180 and -90 <= destination[1] <= 90):
                raise ValueError("destination must be a valid WGS84 [lon, lat] coordinate.")
            profile_id = str(payload.get("profile_id", "adult"))
            scenario = str(payload.get("scenario", "N0_undisrupted"))
            steps_count = int(payload.get("steps_count", 0))
            surface_quality = str(payload.get("surface_quality", "good"))
            shade_index = float(payload.get("shade_index", 0.5))
            thermal_index = float(payload.get("thermal_index", 0.4))
            raw_features = payload.get("features", [])
            network_source = "request_features"
            if not raw_features:
                # Query the real road data around the requested corridor instead
                # of taking the first arbitrary catalogue rows.
                corridor_stops = stops or [origin, destination]
                longitudes = [point[0] for point in corridor_stops]
                latitudes = [point[1] for point in corridor_stops]
                span = max(max(longitudes) - min(longitudes), max(latitudes) - min(latitudes))
                padding = max(0.008, min(0.03, span * 0.35))
                bbox = ",".join(
                    str(value)
                    for value in (
                        min(longitudes) - padding,
                        min(latitudes) - padding,
                        max(longitudes) + padding,
                        max(latitudes) + padding,
                    )
                )
                raw_features = []
                offset = 0
                while True:
                    roads_data = spatial.layer("yollar_ibb", limit=10000, bbox=bbox, offset=offset)
                    raw_features.extend(roads_data.get("features", {}).get("features", []))
                    next_offset = roads_data.get("next_offset")
                    if next_offset is None:
                        break
                    if len(raw_features) >= 50000:
                        raise ValueError("Routing corridor exceeds the 50000-feature safety limit.")
                    offset = int(next_offset)
                network_source = "yollar_ibb · measured IBB road network"

            route_options = {
                "network_features": raw_features,
                "network_source": network_source,
                "profile_id": profile_id,
                "scenario": scenario,
                "steps_count": steps_count,
                "surface_quality": surface_quality,
                "shade_index": shade_index,
                "thermal_index": thermal_index,
            }
            if stops is not None:
                return calculate_multi_stop_route_3d(stops, **route_options)
            route_res = calculate_profile_route_3d(origin, destination, **route_options)
            return with_provenance(route_res.to_geojson_feature(), "routing")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/v1/routing/isochrone")
    def routing_isochrone(payload: dict[str, Any]) -> dict[str, object]:
        try:
            if not isinstance(payload, dict):
                raise ValueError("JSON object body required.")
            center = payload.get("center")
            if not center or len(center) < 2:
                raise ValueError("center [lon, lat] coordinate is required.")
            profile_id = str(payload.get("profile_id", "adult"))
            intervals_min = payload.get("intervals_min", [5.0, 10.0, 15.0])
            if not isinstance(intervals_min, list) or not intervals_min:
                intervals_min = [5.0, 10.0, 15.0]
            iso_res = generate_isochrone_rings(
                center,
                profile_id=profile_id,
                intervals_min=[float(t) for t in intervals_min],
            )
            return iso_res
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/v1/accessibility/service-area")
    def accessibility_service_area(payload: dict[str, Any]) -> dict[str, object]:
        """Build a profile-weighted service area over measured municipal roads."""
        try:
            center = payload.get("center")
            if not center or len(center) < 2:
                raise ValueError("center [lon, lat] coordinate is required.")
            center = [float(center[0]), float(center[1])]
            intervals = [float(value) for value in payload.get("intervals_min", [5, 10, 15])]
            profile_id = str(payload.get("profile_id", "adult"))
            maximum_minutes = max(intervals)
            # BBox only limits I/O; all network costs remain EPSG:5253 metric.
            reach_m = maximum_minutes * 60.0 * 1.6 + 500.0
            latitude_padding = min(0.055, reach_m / 111_320.0)
            longitude_padding = min(
                0.075,
                reach_m / (111_320.0 * max(0.2, np.cos(np.radians(center[1])))),
            )
            bbox = ",".join(
                str(value)
                for value in (
                    center[0] - longitude_padding,
                    center[1] - latitude_padding,
                    center[0] + longitude_padding,
                    center[1] + latitude_padding,
                )
            )
            roads: list[dict[str, Any]] = []
            offset = 0
            while True:
                page = spatial.layer("yollar_ibb", limit=10000, bbox=bbox, offset=offset)
                roads.extend(page.get("features", {}).get("features", []))
                if page.get("next_offset") is None:
                    break
                if len(roads) >= 50000:
                    raise ValueError("Service-area corridor exceeds the 50000-road safety limit.")
                offset = int(page["next_offset"])
            result = calculate_network_service_area(
                center,
                roads,
                profile_id=profile_id,
                intervals_min=intervals,
            )
            result["properties"]["road_source"] = "yollar_ibb · measured IBB road network"
            return with_provenance(result, "accessibility")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (RuntimeError, SpatialDataUnavailable) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/v1/accessibility/e2sfca")
    def accessibility_e2sfca(payload: dict[str, Any]) -> dict[str, object]:
        """Calculate viewport 2SFCA from DİRİ parks over measured IBB roads."""
        try:
            bbox_value = payload.get("bbox")
            if not isinstance(bbox_value, list) or len(bbox_value) != 4:
                raise ValueError("bbox [min_lon, min_lat, max_lon, max_lat] is required.")
            values = [float(value) for value in bbox_value]
            bbox = ",".join(str(value) for value in values)
            threshold_m = int(payload.get("threshold_m", 800))
            demand_page = spatial.layer("network_2sfca_250m", limit=10000, bbox=bbox)
            if demand_page.get("truncated"):
                raise ValueError("Görünümde 10000'den fazla hücre var; analiz için haritayı yakınlaştırın.")
            center_latitude = (values[1] + values[3]) / 2.0
            latitude_padding = (threshold_m + 500.0) / 111320.0
            longitude_padding = latitude_padding / max(0.2, math.cos(math.radians(center_latitude)))
            padded_bbox = ",".join(str(value) for value in (
                values[0] - longitude_padding,
                values[1] - latitude_padding,
                values[2] + longitude_padding,
                values[3] + latitude_padding,
            ))

            def collect(layer_id: str, safety_limit: int) -> list[dict[str, Any]]:
                features: list[dict[str, Any]] = []
                offset = 0
                while True:
                    page = spatial.layer(layer_id, limit=min(10000, safety_limit), bbox=padded_bbox, offset=offset)
                    features.extend(page.get("features", {}).get("features", []))
                    if page.get("next_offset") is None:
                        return features
                    if len(features) >= safety_limit:
                        raise ValueError(f"{layer_id} görünüm güvenlik sınırını aşıyor; haritayı yakınlaştırın.")
                    offset = int(page["next_offset"])

            roads = collect("yollar_ibb", 50000)
            parks = collect("diri_park_bahceler", 10000)
            result = calculate_diri_network_2sfca(
                demand_page.get("features", {}),
                {"type": "FeatureCollection", "features": parks},
                roads,
                threshold_m,
            )
            result["properties"]["viewport_bbox"] = values
            return with_provenance(result, "accessibility")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except SpatialDataUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/v1/accessibility/h3")
    def accessibility_h3(payload: dict[str, Any]) -> dict[str, object]:
        """Aggregate measured DİRİ indicators into genuine H3 cells."""
        try:
            bbox_value = payload.get("bbox")
            if not isinstance(bbox_value, list) or len(bbox_value) != 4:
                raise ValueError("bbox [min_lon, min_lat, max_lon, max_lat] is required.")
            bbox = ",".join(str(float(value)) for value in bbox_value)
            page = spatial.layer("tehlike_indeksi", limit=10000, bbox=bbox)
            if page.get("truncated"):
                raise ValueError("Görünümde 10000'den fazla kaynak hücre var; haritayı yakınlaştırın.")
            return aggregate_diri_to_h3(
                page.get("features", {}),
                metric=str(payload.get("metric", "cvi")),
                resolution=int(payload.get("resolution", 9)),
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (RuntimeError, SpatialDataUnavailable) as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    # Spatial-tool extensions (api/extensions/*.py) register their own /api/v1/ext/* routes before the 404 catch-all.
    from api.extensions import register_all as _register_extensions

    _register_extensions(app, SimpleNamespace(
        thesis_root=THESIS_ROOT, platform_root=platform_root, spatial=spatial, paper_intelligence=paper_intelligence,
        final_runs=final_runs, etag_cache=etag_cache, with_provenance=with_provenance, provenance=provenance,
    ))

    @app.api_route("/api/{unknown_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def unknown_api(unknown_path: str) -> Any:
        """Unknown or archived API routes answer 404 JSON instead of falling through to static files."""
        raise HTTPException(status_code=404, detail=f"API ucu yok veya tez kapsamı dışında arşivlendi: /api/{unknown_path}")

    static_root = (platform_root / "static").resolve()
    if (static_root / "index.html").is_file():
        from fastapi.staticfiles import StaticFiles

        # StaticFiles answers If-None-Match / If-Modified-Since with 304 and refuses path traversal.
        app.mount("/", StaticFiles(directory=static_root, html=True), name="static")

    return app


try:  # allows `uvicorn api.main:app` when FastAPI is present
    app = create_app()
except RuntimeError:
    app = None
