"""Karar Panosu / Decision Cockpit (``engine.ext_cockpit``).

One aggregation payload for an executive dashboard over a published run:

* status quo of the FUR (population, served share and 5-minute rule share from the
  status-quo allocation S0000, network proximity and m²/person from the standards engine),
* front summary (number of solutions, objective ranges; no knee, no "best"),
* robustness headline (class counts at threshold 0.5, ten most persistent candidates),
* dual-role headline (gündelik vs afet),
* and, for an optional portfolio, its percentile position on the front, equity before/after
  (when an allocation file exists), standards before/after and phase count.

Every tile is computed in isolation: a tile that cannot be built carries
``status="no_data"`` and its reason, never a zero. Nothing is optimised or ranked.
The same payload is exported as a multi-sheet XLSX workbook (openpyxl when
installed, otherwise a minimal SpreadsheetML writer below).
"""

from __future__ import annotations

import io
import math
import re
import threading
import zipfile
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from datetime import datetime, timezone
from typing import Any, Callable
from xml.sax.saxutils import escape

MODES = ("gundelik", "afet")
ROBUST_THRESHOLD = 0.5
TOP_PERSISTENT = 10
PLAN_STANDARD_M2 = 10.0
PHASES = 3
CACHE_SIZE = 16
STATUS_QUO_ID = "S0000"
SHEETS = ("Özet", "Amaçlar", "Sağlamlık", "Hakkaniyet", "Standartlar", "Etaplar", "Adaylar")
TOOLS = {"sq_standards": "standards", "sq_service": "equity", "front": "decide", "robustness": "robust",
         "dual_role": "robust", "districts": "standards", "p_position": "decide", "p_equity": "equity",
         "p_standards": "standards", "p_phasing": "phasing"}


class CockpitNotFound(LookupError):
    """Unknown run or solution."""


class CockpitInvalid(ValueError):
    """Bad mode / parameters."""


def _f(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _diff(a: Any, b: Any) -> float | None:
    a, b = _f(a), _f(b)
    return None if a is None or b is None else b - a


def run_mode(run: Any) -> str:
    from engine.ext_phasing import infer_mode_from_run

    return "afet" if infer_mode_from_run(run.run_id, run.contract) == "emergency" else "gundelik"


class CockpitEngine:
    """Builds and caches cockpit payloads from the engines other extensions already hold."""

    def __init__(self, store: Any, *, explorer: Callable[[], Any], robust: Callable[[], Any], equity: Callable[[], Any],
                 standards: Callable[[], Any], phasing: Callable[[], Any], sites: Callable[[], Any]):
        self.store = store
        self.explorer, self.robust, self.equity = explorer, robust, equity
        self.standards, self.phasing, self.sites = standards, phasing, sites
        self._cache: OrderedDict[tuple, dict[str, Any]] = OrderedDict()
        self._lock = threading.RLock()
        self._outline: dict[str, Any] | None = None

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def sensitivity(self, mode: str | None) -> dict[str, Any]:
        """Duyarlılık tab: published fronts across the mode's sensitivity runs (contract digests are cached)."""
        return sensitivity_payload(self.robust(), (mode or "gundelik").strip().lower())

    # ------------------------------------------------------------ resolution
    def resolve(self, mode: str | None, run_id: str | None, solution_id: str | None) -> tuple[Any, str, str | None]:
        from engine.final_runs import ContractInvalid, FinalRunNotFound

        if mode is not None and str(mode).strip() and str(mode).strip().lower() not in MODES:
            raise CockpitInvalid("mode: gundelik | afet")
        rid = (run_id or "").strip()
        if not rid:
            use_mode = (mode or "gundelik").strip().lower()
            rid = self.robust()._find_assembled_run_id(use_mode) or ""
            if not rid:
                raise CockpitNotFound(f"'{use_mode}' kipi için yayımlanmış birleşik koşu yok.")
        try:
            run = self.store.get(rid)
        except FinalRunNotFound as exc:
            raise CockpitNotFound(f"Yayımlanmış böyle bir koşu yok: {rid}") from exc
        except ContractInvalid as exc:
            raise CockpitNotFound(f"Koşu sözleşmesi geçersiz: {exc}") from exc
        sid = (solution_id or "").strip() or None
        if sid and not any(s["solution_id"] == sid for s in run.contract["pareto_front"]["solutions"]):
            raise CockpitNotFound(f"Koşuda böyle bir çözüm yok: {sid}")
        return run, run_mode(run), sid

    # ------------------------------------------------------------ payload
    def summary(self, mode: str | None = None, run_id: str | None = None, solution_id: str | None = None) -> dict[str, Any]:
        run, use_mode, sid = self.resolve(mode, run_id, solution_id)
        key = (run.run_id, run.entry.get("contract_sha256"), sid)
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return {**hit, "cached": True}
        jobs: dict[str, Callable[[], Any]] = {
            "sq_standards": lambda: self._sq_standards(use_mode),
            "sq_service": lambda: self._sq_service(run),
            "front": lambda: self._front(run),
            "robustness": lambda: self._robustness(use_mode),
            "dual_role": self._dual_role,
            "districts": lambda: self._districts(run, use_mode, sid),
        }
        if sid:
            jobs.update({
                "p_position": lambda: self._p_position(run, sid),
                "p_equity": lambda: self._p_equity(run, sid),
                "p_standards": lambda: self._p_standards(run, use_mode, sid),
                "p_phasing": lambda: self._p_phasing(run, sid),
                "p_candidates": lambda: self._p_candidates(run, use_mode, sid),
            })
        tiles: dict[str, Any] = {}

        def run_tile(name: str) -> tuple[str, dict[str, Any]]:
            try:
                data = jobs[name]()
                return name, {"status": "ok", "reason": None, "tool": TOOLS.get(name), "data": data}
            except Exception as exc:  # noqa: BLE001 - one tile must not hide the others
                return name, {"status": "no_data", "reason": (str(exc) or type(exc).__name__)[:400], "tool": TOOLS.get(name), "data": None}

        with ThreadPoolExecutor(max_workers=4, thread_name_prefix="cockpit") as pool:
            for name, tile in pool.map(run_tile, list(jobs)):
                tiles[name] = tile
        try:
            outline = self.outline()
        except Exception:  # noqa: BLE001
            outline = None
        payload = {
            "run_id": run.run_id, "run_title": run.contract.get("title"), "mode": use_mode, "solution_id": sid,
            "contract_sha256": run.entry.get("contract_sha256"),
            "research_result_ready": bool(run.contract.get("research_result_ready")),
            "computed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "tiles": tiles, "outline": outline, "cached": False,
        }
        with self._lock:
            self._cache[key] = payload
            while len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
        return payload

    # ------------------------------------------------------------ tiles
    def _sq_standards(self, mode: str) -> dict[str, Any]:
        s = self.standards().summary(mode="emergency" if mode == "afet" else "daily")
        fur = s["fur_totals"]
        cc = (fur.get("compliance_counts") or {}).get("mpyy_10") or {}
        return {"pop": _f(fur.get("pop")), "park_count": fur.get("park_count_before"), "park_area_m2": _f(fur.get("park_area_m2_before")),
                "m2_per_person": _f(fur.get("m2_per_person_before")), "standard_m2": PLAN_STANDARD_M2,
                "mahalle_meeting": cc.get("meets_before"), "mahalle_failing": cc.get("fails_before"),
                "mahalle_no_data": cc.get("no_data"), "mahalle_count": fur.get("mahalle_count"),
                "walk_5m_share": _f(fur.get("walk_5m_share_before")), "walk_10m_share": _f(fur.get("walk_10m_share_before")),
                "euclid_300m_share": _f(fur.get("euclid_300m_share_before")), "standards_mode": s.get("mode")}

    def _sq_service(self, run: Any) -> dict[str, Any]:
        eq = self.equity()
        s = eq.summary(run.run_id, STATUS_QUO_ID)
        tb = s["totals"]["before"]
        dist = s["distribution"]["before"]
        return {"solution_id": STATUS_QUO_ID, "persons": _f(tb.get("persons")), "served": _f(tb.get("served")),
                "served_share": _f(tb.get("served_share")), "rule_share": _f(tb.get("rule_share")),
                "mean_time_s": _f(tb.get("mean_time_s")), "gini_share": _f(dist["served_share"].get("gini")),
                "gini_time": _f(dist["access_time"].get("gini")), "rule_s": s["params"].get("rule_s")}

    def _front(self, run: Any) -> dict[str, Any]:
        explorer = self.explorer()
        meta = explorer.objective_meta(run)
        sols = run.contract["pareto_front"]["solutions"]
        direction = {o["key"]: o.get("direction") for o in run.contract["objectives"]}
        objectives = []
        for m in meta:
            vals = [v for v in (_f(s["objective_values"].get(m["key"])) for s in sols) if v is not None]
            objectives.append({"key": m["key"], "symbol": m["symbol"], "label_key": m.get("label_key"), "label": m["label"],
                               "unit_key": m.get("unit_key"), "unit": m["unit"], "direction": direction.get(m["key"]),
                               "min": min(vals) if vals else None, "max": max(vals) if vals else None, "n": len(vals)})
        sizes = [len(s.get("selected_interventions") or []) for s in sols]
        return {"n_solutions": len(sols), "n_feasible": sum(1 for s in sols if s.get("feasible")),
                "seeds": len({s.get("seed") for s in sols if s.get("seed") is not None}),
                "size_min": min(sizes) if sizes else None, "size_max": max(sizes) if sizes else None,
                "objectives": objectives, "cost_definition": explorer.cost_definition(run),
                "solution_status": (run.contract.get("labels") or {}).get("solution_status")}

    def _matrix(self, mode: str) -> dict[str, Any]:
        return self.robust().matrix(mode=mode, threshold=ROBUST_THRESHOLD)

    def _robustness(self, mode: str) -> dict[str, Any]:
        m = self._matrix(mode)
        top = []
        for r in m["candidates"][:TOP_PERSISTENT]:
            top.append({k: r.get(k) for k in ("candidate_id", "kind", "district", "unit_id", "lon", "lat", "class",
                                              "mean_share", "min_share", "base_share", "n_above_threshold", "n_present")})
        return {"threshold": m["threshold"], "assembled_run_id": m.get("assembled_run_id"), "counts": m["counts"],
                "n_scenarios": len(m["scenarios"]), "scenarios": [s.get("key") for s in m["scenarios"]], "top": top}

    def _dual_role(self) -> dict[str, Any]:
        d = self.robust().dual_role()
        top = [{k: c.get(k) for k in ("candidate_id", "kind", "district", "gundelik_share", "afet_share", "min_share")}
               for c in (d.get("dual_candidates") or [])[:5]]
        return {"counts": d.get("candidate_counts"), "gundelik_run_id": d.get("gundelik_assembled_run_id"),
                "afet_run_id": d.get("afet_assembled_run_id"), "summary": d.get("summary"), "top": top}

    def _districts(self, run: Any, mode: str, sid: str | None) -> dict[str, Any]:
        std = self.standards()
        smode = "emergency" if mode == "afet" else "daily"
        s = std.summary(run_id=run.run_id, solution_id=sid, mode=smode) if sid else std.summary(mode=smode)
        rows = []
        for d in s["districts"]:
            rows.append({"ilce_key": d.get("ilce_key"), "pop": _f(d.get("pop")),
                         "m2_per_person_before": _f(d.get("m2_per_person_before")),
                         "m2_per_person_after": _f(d.get("m2_per_person_after")) if sid else None,
                         "walk_10m_share_before": _f(d.get("walk_10m_share_before")),
                         "walk_10m_share_after": _f(d.get("walk_10m_share_after")) if sid else None,
                         "mahalle_count": d.get("mahalle_count")})
        rows.sort(key=lambda r: (r["m2_per_person_before"] if r["m2_per_person_before"] is not None else math.inf))
        return {"standard_m2": PLAN_STANDARD_M2, "rows": rows, "portfolio_applied": bool(sid)}

    def _p_position(self, run: Any, sid: str) -> dict[str, Any]:
        explorer = self.explorer()
        sol = next(s for s in run.contract["pareto_front"]["solutions"] if s["solution_id"] == sid)
        kinds = [i.get("kind") for i in sol.get("selected_interventions") or []]
        pos = explorer.front_position(run, sol["objective_values"])
        return {"solution_id": sid, "feasible": bool(sol.get("feasible")), "n_create": kinds.count("create"),
                "n_upgrade": kinds.count("upgrade"), "n_total": len(kinds),
                "objectives": [{k: p.get(k) for k in ("key", "symbol", "label_key", "label", "unit_key", "unit", "value",
                                                      "front_min", "front_max", "share_at_or_below")} for p in pos]}

    def _p_equity(self, run: Any, sid: str) -> dict[str, Any]:
        eq = self.equity()
        sol = next(s for s in run.contract["pareto_front"]["solutions"] if s["solution_id"] == sid)
        if eq.allocation_path(run, sol) is None:
            raise LookupError("Bu çözüm için tahsis dosyası yok.")
        s = eq.summary(run.run_id, sid)
        tb, ta = s["totals"]["before"], s["totals"]["after"]
        db, da = s["distribution"]["before"], s["distribution"]["after"]
        metrics = []
        for key, b, a in (("served", tb.get("served"), ta.get("served")), ("served_share", tb.get("served_share"), ta.get("served_share")),
                          ("rule_share", tb.get("rule_share"), ta.get("rule_share")), ("mean_time_s", tb.get("mean_time_s"), ta.get("mean_time_s")),
                          ("gini_share", db["served_share"].get("gini"), da["served_share"].get("gini")),
                          ("gini_time", db["access_time"].get("gini"), da["access_time"].get("gini"))):
            metrics.append({"key": key, "before": _f(b), "after": _f(a), "diff": _diff(b, a)})
        quint = [{"quintile": q.get("quintile"), "pop_share": _f(q.get("pop_share")),
                  "share_of_newly_served": _f(q.get("share_of_newly_served")), "newly_served": _f(q.get("newly_served"))}
                 for q in s.get("quintiles") or []]
        return {"status_quo_id": STATUS_QUO_ID, "metrics": metrics, "newly_served": _f(s["totals"].get("newly_served")),
                "lost_served": _f(s["totals"].get("lost_served")), "net_served": _f(s["totals"].get("net_served")),
                "concentration_index": _f(s.get("concentration_index")), "quintiles": quint,
                "mahalle_classes": s.get("mahalle_classes")}

    def _p_standards(self, run: Any, mode: str, sid: str) -> dict[str, Any]:
        s = self.standards().summary(run_id=run.run_id, solution_id=sid, mode="emergency" if mode == "afet" else "daily")
        fur = s["fur_totals"]
        cc = (fur.get("compliance_counts") or {}).get("mpyy_10") or {}
        rows = []
        for key in ("m2_per_person", "walk_5m_share", "walk_10m_share", "euclid_300m_share", "park_area_m2", "park_count"):
            b, a = fur.get(f"{key}_before"), fur.get(f"{key}_after")
            rows.append({"key": key, "before": _f(b), "after": _f(a), "diff": _diff(b, a)})
        rows.append({"key": "mahalle_meeting_mpyy10", "before": _f(cc.get("meets_before")), "after": _f(cc.get("meets_after")),
                     "diff": _diff(cc.get("meets_before"), cc.get("meets_after"))})
        return {"rows": rows, "added_area_m2": _f((s.get("portfolio") or {}).get("added_area_m2")),
                "mahalle_no_data": cc.get("no_data")}

    def _p_phasing(self, run: Any, sid: str) -> dict[str, Any]:
        plan = self.phasing().plan(run_id=run.run_id, solution_id=sid, rule="saglamlik", n_phases=PHASES, include_geojson=False)
        phases = []
        for ph in plan["phases"]:
            by_thr = {t["threshold_s"]: t for t in ph.get("cumulative_totals") or []}
            phases.append({"phase": ph.get("phase"), "label_tr": ph.get("label_tr"), "label_en": ph.get("label_en"),
                           "n_candidates": ph.get("n_candidates"), "phase_cost": _f(ph.get("phase_cost")),
                           "cumulative_cost": _f(ph.get("cumulative_cost")), "overrun": bool(ph.get("overrun")),
                           "pop_new_600": _f((by_thr.get(600) or {}).get("pop_new"))})
        return {"rule": plan["rule"], "n_phases": plan["n_phases"], "n_overrun_phases": plan["n_overrun_phases"],
                "total_cost_proxy": _f(plan.get("total_cost_proxy")), "phases": phases}

    def _p_candidates(self, run: Any, mode: str, sid: str) -> dict[str, Any]:
        explorer = self.explorer()
        sol = next(s for s in run.contract["pareto_front"]["solutions"] if s["solution_id"] == sid)
        ids = [i["candidate_id"] for i in sol.get("selected_interventions") or []]
        rows = explorer.candidate_rows(run, ids)
        try:
            by_id = {r["candidate_id"]: r for r in self._matrix(mode)["candidates"]}
        except Exception:  # noqa: BLE001
            by_id = {}
        out = []
        for r in rows:
            rb = by_id.get(r["candidate_id"]) or {}
            out.append({"candidate_id": r["candidate_id"], "kind": r.get("kind"), "ilce": r.get("ilce"), "unit_id": r.get("unit_id"),
                        "area_m2": _f(r.get("area_m2")), "cost_proxy": _f(r.get("cost_proxy")), "frequency": _f(r.get("frequency")),
                        "robust_class": rb.get("class"), "mean_share": _f(rb.get("mean_share"))})
        return {"rows": out}

    # ------------------------------------------------------------ mini-map outline
    def outline(self) -> dict[str, Any]:
        """Study-area district outlines (EPSG:4326, simplified) for the inline mini map."""
        if self._outline is not None:
            return self._outline
        with self._lock:
            if self._outline is None:
                import geopandas as gpd
                from shapely.geometry import mapping

                m = gpd.read_parquet(self.sites()._p01("a01_fur_mahalle.parquet"), columns=["ilce_key", "geometry"]).to_crs(epsg=5253)
                d = m.dissolve(by="ilce_key").reset_index()
                d["geometry"] = d.geometry.buffer(60).buffer(-60).simplify(120, preserve_topology=True)
                d = d.to_crs(epsg=4326)

                def rnd(obj: Any) -> Any:
                    if isinstance(obj, (list, tuple)):
                        if obj and isinstance(obj[0], (int, float)):
                            return [round(obj[0], 4), round(obj[1], 4)]
                        return [rnd(x) for x in obj]
                    return obj
                feats = [{"type": "Feature", "properties": {"ilce_key": r.ilce_key},
                          "geometry": {"type": g["type"], "coordinates": rnd(g["coordinates"])}}
                         for r in d.itertuples() for g in [mapping(r.geometry)]]
                self._outline = {"type": "FeatureCollection", "features": feats}
        return self._outline


# --------------------------------------------------------------------------- XLSX
L = {
    "tr": {"tile": "Pano", "measure": "Ölçü", "value": "Değer", "before": "Önce", "after": "Sonra", "diff": "Fark",
           "status": "Durum", "reason": "Neden", "no_data": "Veri yok", "ok": "hazır", "objective": "Amaç", "unit": "Birim",
           "min": "Cephe en düşük", "max": "Cephe en yüksek", "pct": "Yüzdelik konum", "group": "Grup", "candidate": "Aday",
           "kind": "Tür", "district": "İlçe", "class": "Sağlamlık sınıfı", "mean_share": "Ortalama pay", "min_share": "En düşük pay",
           "count": "Sayı", "quintile": "Kırılganlık beşlisi", "pop_share": "Nüfus payı", "new_share": "Yeni hizmet alanların payı",
           "phase": "Etap", "cost": "Etap maliyeti", "cum_cost": "Kümülatif maliyet", "served10": "10 dk içinde yeni erişen (kümülatif)",
           "overrun": "Bütçe aşımı", "area": "Alan (m²)", "freq": "Seçim sıklığı", "mahalle": "Mahalle",
           "m2pp_b": "m²/kişi önce", "m2pp_a": "m²/kişi sonra", "std": "Plan standardı (m²/kişi)", "pop": "Nüfus",
           "note": "Keşifsel derleme; tez sonucu yalnız paretiz_core koşusudur. Hiçbir çözüm en iyi diye işaretlenmez. Eksik değer = Veri yok.",
           "gundelik": "Gündelik", "afet": "Afet", "both": "İkisinde de seçilen", "both50": "İkisinde de pay ≥ 0,5",
           "gshare": "Gündelik payı", "ashare": "Afet payı", "portfolio": "Portföy", "run": "Koşu", "mode": "Kip",
           "computed": "Derleme zamanı"},
    "en": {"tile": "Tile", "measure": "Measure", "value": "Value", "before": "Before", "after": "After", "diff": "Change",
           "status": "Status", "reason": "Reason", "no_data": "No data", "ok": "ready", "objective": "Objective", "unit": "Unit",
           "min": "Front lowest", "max": "Front highest", "pct": "Percentile position", "group": "Group", "candidate": "Candidate",
           "kind": "Type", "district": "District", "class": "Robustness class", "mean_share": "Mean share", "min_share": "Lowest share",
           "count": "Count", "quintile": "Vulnerability quintile", "pop_share": "Population share", "new_share": "Share of newly served",
           "phase": "Phase", "cost": "Phase cost", "cum_cost": "Cumulative cost", "served10": "Newly within 10 min (cumulative)",
           "overrun": "Budget overrun", "area": "Area (m²)", "freq": "Selection frequency", "mahalle": "Neighbourhood",
           "m2pp_b": "m²/person before", "m2pp_a": "m²/person after", "std": "Plan standard (m²/person)", "pop": "Population",
           "note": "Exploratory compilation; the thesis result is the paretiz_core run only. No solution is marked best. Missing value = No data.",
           "gundelik": "Daily", "afet": "Disaster", "both": "Selected in both", "both50": "Share ≥ 0.5 in both",
           "gshare": "Daily share", "ashare": "Disaster share", "portfolio": "Portfolio", "run": "Run", "mode": "Mode",
           "computed": "Compiled at"},
}
MEASURES = {
    "tr": {"pop": "Nüfus (talep düğümleri)", "park_count": "Mevcut gündelik park sayısı", "park_area_m2": "Park alanı (m²)",
           "m2_per_person": "Kişi başı park alanı (m²/kişi)", "mahalle_meeting": "10 m²/kişi standardını karşılayan mahalle",
           "walk_5m_share": "5 dk yaya yakınlığındaki nüfus payı", "walk_10m_share": "10 dk yaya yakınlığındaki nüfus payı",
           "euclid_300m_share": "300 m Öklid yakınlığındaki nüfus payı", "served": "Hizmet alan kişi (S0000 tahsisi)",
           "served_share": "Hizmet alan nüfus payı", "rule_share": "5 dk kuralı vekilini karşılayan pay",
           "mean_time_s": "Ortalama erişim süresi (sn)", "gini_share": "Gini · hizmet payı", "gini_time": "Gini · erişim süresi",
           "mahalle_meeting_mpyy10": "10 m²/kişi standardını karşılayan mahalle", "n_solutions": "Cephedeki çözüm",
           "n_feasible": "Kısıtlara uygun çözüm", "newly_served": "Yeni hizmet alan kişi", "net_served": "Net değişim (kişi)",
           "concentration_index": "Yoğunlaşma endeksi", "n_phases": "Etap sayısı", "n_overrun_phases": "Bütçe aşımlı etap"},
    "en": {"pop": "Population (demand nodes)", "park_count": "Existing daily parks", "park_area_m2": "Park area (m²)",
           "m2_per_person": "Park area per person (m²/person)", "mahalle_meeting": "Neighbourhoods meeting 10 m²/person",
           "walk_5m_share": "Population share within a 5-min walk", "walk_10m_share": "Population share within a 10-min walk",
           "euclid_300m_share": "Population share within 300 m (Euclidean)", "served": "Persons served (S0000 allocation)",
           "served_share": "Share of population served", "rule_share": "Share meeting the 5-min rule proxy",
           "mean_time_s": "Mean access time (s)", "gini_share": "Gini · served share", "gini_time": "Gini · access time",
           "mahalle_meeting_mpyy10": "Neighbourhoods meeting 10 m²/person", "n_solutions": "Solutions on the front",
           "n_feasible": "Feasible solutions", "newly_served": "Newly served persons", "net_served": "Net change (persons)",
           "concentration_index": "Concentration index", "n_phases": "Phases", "n_overrun_phases": "Phases with budget overrun"},
}
CLASS_LABEL = {"tr": {"kararli": "Her senaryoda", "kosullu": "Koşullu", "nadir": "Nadir", None: "Veri yok"},
               "en": {"kararli": "Every scenario", "kosullu": "Conditional", "nadir": "Rare", None: "No data"}}


def workbook_sheets(payload: dict[str, Any], lang: str = "tr") -> list[tuple[str, list[list[Any]]]]:
    """Payload → [(sheet name, rows)], first row is the header. Missing values become 'Veri yok' / 'No data'."""
    from engine.placenames import district_name, mahalle_name

    lx, mx = L[lang], MEASURES[lang]
    na = lx["no_data"]
    v = lambda x: na if x is None else x  # noqa: E731
    tiles = payload["tiles"]

    def data(name: str) -> dict[str, Any] | None:
        t = tiles.get(name)
        return t["data"] if t and t["status"] == "ok" else None

    def reason(name: str) -> str:
        t = tiles.get(name)
        return (t or {}).get("reason") or na

    ozet: list[list[Any]] = [[lx["tile"], lx["measure"], lx["value"], lx["status"]]]
    ozet.append([lx["run"], payload["run_id"], payload.get("run_title") or na, ""])
    ozet.append([lx["mode"], lx[payload["mode"]], "", ""])
    ozet.append([lx["portfolio"], payload.get("solution_id") or na, "", ""])
    ozet.append([lx["computed"], payload.get("computed_at"), "", ""])
    for name, keys in (("sq_standards", ("pop", "park_count", "park_area_m2", "m2_per_person", "mahalle_meeting", "walk_5m_share",
                                         "walk_10m_share", "euclid_300m_share")),
                       ("sq_service", ("served", "served_share", "rule_share", "mean_time_s", "gini_share", "gini_time")),
                       ("front", ("n_solutions", "n_feasible"))):
        d = data(name)
        if d is None:
            ozet.append([name, na, na, reason(name)])
            continue
        for k in keys:
            ozet.append([name, mx.get(k, k), v(d.get(k)), lx["ok"]])
    for name in ("robustness", "dual_role", "districts", "p_position", "p_equity", "p_standards", "p_phasing"):
        if name in tiles:
            ozet.append([name, lx["status"], lx["ok"] if tiles[name]["status"] == "ok" else na, reason(name) if tiles[name]["status"] != "ok" else ""])
    ozet.append([lx["note"], "", "", ""])

    amac: list[list[Any]] = [[lx["objective"], lx["unit"], lx["min"], lx["max"], lx["portfolio"], lx["value"], lx["pct"]]]
    f = data("front")
    pos = {o["key"]: o for o in ((data("p_position") or {}).get("objectives") or [])}
    if f:
        for o in f["objectives"]:
            p = pos.get(o["key"]) or {}
            amac.append([f"{o['symbol']} · {o['label']}", o.get("unit"), v(o.get("min")), v(o.get("max")),
                         payload.get("solution_id") or na, v(p.get("value")), v(p.get("share_at_or_below"))])
    else:
        amac.append([na, reason("front"), "", "", "", "", ""])

    sag: list[list[Any]] = [[lx["group"], lx["candidate"], lx["kind"], lx["district"], lx["class"], lx["mean_share"], lx["min_share"]]]
    r = data("robustness")
    if r:
        for cls in ("kararli", "kosullu", "nadir"):
            sag.append([lx["count"], CLASS_LABEL[lang][cls], "", "", "", v(r["counts"].get(cls)), ""])
        for c in r["top"]:
            sag.append(["top10", c["candidate_id"], v(c.get("kind")), v(c.get("district")), CLASS_LABEL[lang].get(c.get("class"), na),
                        v(c.get("mean_share")), v(c.get("min_share"))])
    else:
        sag.append([na, reason("robustness"), "", "", "", "", ""])
    dr = data("dual_role")
    if dr:
        counts = dr.get("counts") or {}
        for k, lab in (("gundelik_selected", lx["gundelik"]), ("afet_selected", lx["afet"]), ("both_selected", lx["both"]),
                       ("both_ge_50", lx["both50"])):
            sag.append([lx["count"], lab, "", "", "", v(counts.get(k)), ""])
        for c in dr["top"]:
            sag.append([f"{lx['gshare']} / {lx['ashare']}", c["candidate_id"], v(c.get("kind")), v(c.get("district")), "",
                        v(c.get("gundelik_share")), v(c.get("afet_share"))])

    hak: list[list[Any]] = [[lx["measure"], lx["before"], lx["after"], lx["diff"]]]
    sq = data("sq_service")
    if sq:
        for k in ("served", "served_share", "rule_share", "mean_time_s", "gini_share", "gini_time"):
            hak.append([f"{STATUS_QUO_ID} · {mx[k]}", v(sq.get(k)), "", ""])
    pe = data("p_equity")
    if pe:
        for m in pe["metrics"]:
            hak.append([mx.get(m["key"], m["key"]), v(m["before"]), v(m["after"]), v(m["diff"])])
        for k in ("newly_served", "net_served", "concentration_index"):
            hak.append([mx[k], "", v(pe.get(k)), ""])
        hak.append([lx["quintile"], lx["pop_share"], lx["new_share"], ""])
        for q in pe["quintiles"]:
            hak.append([f"{'Q' if lang == 'en' else 'B'}{q['quintile']}", v(q.get("pop_share")), v(q.get("share_of_newly_served")), ""])
    elif "p_equity" in tiles:
        hak.append([lx["portfolio"], na, na, reason("p_equity")])

    std: list[list[Any]] = [[lx["district"], lx["pop"], lx["m2pp_b"], lx["m2pp_a"], lx["std"]]]
    ds = data("districts")
    if ds:
        for row in ds["rows"]:
            std.append([v(district_name(row.get("ilce_key"))), v(row.get("pop")), v(row.get("m2_per_person_before")),
                        v(row.get("m2_per_person_after")) if ds.get("portfolio_applied") else na, ds["standard_m2"]])
    else:
        std.append([na, reason("districts"), "", "", ""])
    ps = data("p_standards")
    if ps:
        std.append([lx["measure"], lx["before"], lx["after"], lx["diff"], ""])
        for row in ps["rows"]:
            std.append([mx.get(row["key"], row["key"]), v(row["before"]), v(row["after"]), v(row["diff"]), ""])

    eta: list[list[Any]] = [[lx["phase"], lx["count"], lx["cost"], lx["cum_cost"], lx["served10"], lx["overrun"]]]
    pp = data("p_phasing")
    if pp:
        for ph in pp["phases"]:
            eta.append([ph.get("label_en" if lang == "en" else "label_tr") or ph.get("phase"), v(ph.get("n_candidates")),
                        v(ph.get("phase_cost")), v(ph.get("cumulative_cost")), v(ph.get("pop_new_600")), bool(ph.get("overrun"))])
    else:
        eta.append([na, reason("p_phasing") if "p_phasing" in tiles else na, "", "", "", ""])

    ada: list[list[Any]] = [[lx["candidate"], lx["kind"], lx["district"], lx["mahalle"], lx["area"], lx["freq"], lx["class"], lx["mean_share"]]]
    pc = data("p_candidates")
    if pc:
        for c in pc["rows"]:
            ada.append([c["candidate_id"], v(c.get("kind")), v(district_name(c.get("ilce"))), v(mahalle_name(c.get("unit_id"))), v(c.get("area_m2")),
                        v(c.get("frequency")), CLASS_LABEL[lang].get(c.get("robust_class"), na), v(c.get("mean_share"))])
    elif r:
        for c in r["top"]:
            ada.append([c["candidate_id"], v(c.get("kind")), v(district_name(c.get("district"))), v(mahalle_name(c.get("unit_id"))), na, na,
                        CLASS_LABEL[lang].get(c.get("class"), na), v(c.get("mean_share"))])
    return list(zip(SHEETS, [ozet, amac, sag, hak, std, eta, ada]))


def build_xlsx(sheets: list[tuple[str, list[list[Any]]]], prefer_openpyxl: bool = True) -> bytes:
    if prefer_openpyxl:
        try:
            return _xlsx_openpyxl(sheets)
        except ImportError:
            pass
    return _xlsx_minimal(sheets)


def _xlsx_openpyxl(sheets: list[tuple[str, list[list[Any]]]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    wb.remove(wb.active)
    bold, fill = Font(bold=True), PatternFill("solid", fgColor="F7F3EC")
    for name, rows in sheets:
        ws = wb.create_sheet(_sheet_name(name))
        widths: dict[int, int] = {}
        for r in rows:
            ws.append([_cell_value(x) for x in r])
            for c, x in enumerate(r):
                widths[c] = min(60, max(widths.get(c, 8), len(str(x)) + 2 if x is not None else 0))
        for cell in ws[1]:
            cell.font, cell.fill = bold, fill
        for c, w in widths.items():
            ws.column_dimensions[_col(c)].width = w
        ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _cell_value(x: Any) -> Any:
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, str):
        return _BAD.sub("", x)
    return x


def _sheet_name(name: str) -> str:
    return re.sub(r"[\[\]:*?/\\]", " ", str(name))[:31] or "Sayfa"


def _col(n: int) -> str:
    name, n = "", n + 1
    while n:
        n, r = divmod(n - 1, 26)
        name = chr(65 + r) + name
    return name


def _xlsx_minimal(sheets: list[tuple[str, list[list[Any]]]]) -> bytes:
    """Dependency-free SpreadsheetML: inline strings, numeric cells, bold header row, frozen first row."""
    def cell(r: int, c: int, x: Any) -> str:
        ref, style = f"{_col(c)}{r + 1}", ' s="1"' if r == 0 else ""
        x = _cell_value(x)
        if x is None or x == "":
            return f'<c r="{ref}"{style}/>'
        if isinstance(x, bool):
            return f'<c r="{ref}" t="b"{style}><v>{int(x)}</v></c>'
        if isinstance(x, (int, float)):
            return f'<c r="{ref}"{style}><v>{x}</v></c>'
        return f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">{escape(str(x))}</t></is></c>'

    def sheet(rows: list[list[Any]]) -> str:
        body = "".join(f'<row r="{r + 1}">' + "".join(cell(r, c, x) for c, x in enumerate(row)) + "</row>" for r, row in enumerate(rows))
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
                f"<sheetData>{body}</sheetData></worksheet>")

    n = len(sheets)
    ns_rel = "http://schemas.openxmlformats.org/package/2006/relationships"
    ns_doc = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(n)) + "</Types>")
        z.writestr("_rels/.rels", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{ns_rel}">'
                   f'<Relationship Id="rId1" Type="{ns_doc}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   f'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="{ns_doc}"><sheets>'
                   + "".join(f'<sheet name="{escape(_sheet_name(name))}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, (name, _) in enumerate(sheets))
                   + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="{ns_rel}">'
                   + "".join(f'<Relationship Id="rId{i + 1}" Type="{ns_doc}/worksheet" Target="worksheets/sheet{i + 1}.xml"/>' for i in range(n))
                   + f'<Relationship Id="rId{n + 1}" Type="{ns_doc}/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                   '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
                   '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                   '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                   '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
                   '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
                   '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        for i, (_, rows) in enumerate(sheets):
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml", sheet(rows))
    return buf.getvalue()


# --------------------------------------------------------------------------- sensitivity ("Duyarlılık")
TOP_CHANGES = 10


def _quantiles(values: list[float]) -> dict[str, float | None]:
    import numpy as np

    if not values:
        return {"min": None, "q1": None, "median": None, "q3": None, "max": None, "n": 0}
    arr = np.asarray(values, dtype=float)
    q = np.quantile(arr, [0.0, 0.25, 0.5, 0.75, 1.0])
    return {"min": float(q[0]), "q1": float(q[1]), "median": float(q[2]), "q3": float(q[3]), "max": float(q[4]), "n": int(arr.size)}


def front_digest(path: Any) -> dict[str, Any]:
    """Compact digest of one published contract's front, cached by (path, mtime, size)."""
    from pathlib import Path

    p = Path(path)
    st = p.stat()
    return _front_digest_cached(str(p), int(st.st_mtime_ns), int(st.st_size))


@lru_cache(maxsize=32)
def _front_digest_cached(path: str, mtime_ns: int, size: int) -> dict[str, Any]:
    import json
    from pathlib import Path

    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    objs = raw.get("objectives") or []
    keys = [str(o.get("id") or o.get("key")) for o in objs if isinstance(o, dict)] or ["U", "C", "R", "Q"]
    sols = raw.get("pareto_solutions")
    if sols is None:  # normalised platform contract
        sols = [{"objectives": s.get("objective_values") or {},
                 "selected_candidate_ids": [i.get("candidate_id") for i in s.get("selected_interventions") or []]}
                for s in (raw.get("pareto_front") or {}).get("solutions") or []]
    values: dict[str, list[float]] = {k: [] for k in keys}
    ids: set[str] = set()
    for s in sols:
        ov = s.get("objectives") or s.get("objective_values") or {}
        for k in keys:
            v = _f(ov.get(k))
            if v is not None:
                values[k].append(v)
        ids.update(str(c) for c in s.get("selected_candidate_ids") or [] if c is not None)
    return {"n_solutions": len(sols), "objective_keys": keys, "objectives": {k: _quantiles(values[k]) for k in keys},
            "front_ids": frozenset(ids), "digest": f"{Path(path).name}:{mtime_ns}:{size}"}


def sensitivity_payload(robust: Any, mode: str) -> dict[str, Any]:
    """How the published fronts move across the sensitivity runs of ``mode`` (gundelik/afet)."""
    if mode not in MODES:
        raise CockpitInvalid("mode: gundelik | afet")
    try:
        assembled, scenarios, source_ids = robust._mode_scenarios(mode)
    except Exception as exc:  # noqa: BLE001 - RobustUnavailable and friends
        raise CockpitNotFound(str(exc)) from exc
    matrix = robust.matrix(mode=mode, threshold=ROBUST_THRESHOLD)
    rows = matrix["candidates"]
    base_ids: frozenset[str] = frozenset()
    out: list[dict[str, Any]] = []
    digests: list[str] = []
    for scen in scenarios:
        item: dict[str, Any] = {k: scen.get(k) for k in ("key", "factor", "label_tr", "label_en", "run_id", "core_size",
                                                          "jaccard_core_vs_base", "available")}
        item["merged_front"] = scen.get("merged_front")
        item["is_base"] = scen["key"] == "base"
        try:
            path = robust._resolve_contract_path(scen["run_id"]) if scen.get("run_id") else None
            if path is None:
                raise LookupError(f"Koşu sözleşmesi bulunamadı: {scen.get('run_id')}")
            dg = front_digest(path)
            digests.append(dg["digest"])
            if item["is_base"]:
                base_ids = dg["front_ids"]
            item.update({"status": "ok", "reason": None, "n_solutions": dg["n_solutions"], "objectives": dg["objectives"],
                         "n_front_candidates": len(dg["front_ids"]), "_ids": dg["front_ids"]})
        except Exception as exc:  # noqa: BLE001 - one scenario must not hide the others
            item.update({"status": "no_data", "reason": (str(exc) or type(exc).__name__)[:300], "n_solutions": None,
                         "objectives": None, "n_front_candidates": None, "_ids": None})
        out.append(item)
    for item in out:
        ids = item.pop("_ids")
        item["base_overlap_share"] = (len(base_ids & ids) / len(base_ids)) if ids is not None and base_ids else None
        if item["is_base"]:
            item["top_changes"] = []
            continue
        changes = []
        for r in rows:
            b, s = _f((r.get("shares") or {}).get("base")), _f((r.get("shares") or {}).get(item["key"]))
            if b is None or s is None or s == b:
                continue  # outside either pool = Veri yok, never a change from 0
            changes.append({"candidate_id": r["candidate_id"], "kind": r.get("kind"), "district": r.get("district"),
                            "base_share": b, "scenario_share": s, "delta": s - b})
        changes.sort(key=lambda c: (-abs(c["delta"]), c["candidate_id"]))
        item["top_changes"] = changes[:TOP_CHANGES]
    keys = next((list(i["objectives"]) for i in out if i.get("objectives")), ["U", "C", "R", "Q"])
    return {"mode": mode, "assembled_run_id": assembled.get("run_id"), "threshold": ROBUST_THRESHOLD,
            "objective_keys": keys, "scenarios": out, "source_run_ids": source_ids, "digest": "|".join(digests)}
