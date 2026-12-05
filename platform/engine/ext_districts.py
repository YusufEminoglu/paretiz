"""District comparison ("İlçe Karşılaştırma") across the 11 FUR districts.

Read-only and exploratory. Nothing is computed from scratch here: every number
is read from the engines that already own it, through the instances the API
registered on ``app.state`` (looked up lazily at request time):

* ``ext_standards`` – daily park m² per person (MPYY 10 m²), 5 / 10 minute walking
  shares, and the emergency usable assembly m² per person (AFAD 1.5 m²);
* ``ext_equity``    – served share under the model's capacity-constrained
  assignment, status quo ``S0000`` and the chosen portfolio (allocation needed);
* ``ext_crowding``  – share of residents the model assigned to full parks;
* ``ext_feasible``  – interventions per district, cost proxy share, evidence classes;
* ``ext_robust``    – robustness classes of the candidates located in the district.

Districts are listed alphabetically; the table is never ranked. Values that a
source cannot provide stay ``None`` ("Veri yok"); nothing is zero-filled. A
portfolio count of 0 in a district is a real zero (the portfolio selects nothing
there), reported only when a portfolio is chosen.
"""

from __future__ import annotations

import csv
import io
import math
import threading
from collections import OrderedDict
from typing import Any, Callable

from engine.ext_catalog import scrub_text
from engine.placenames import district_name as _ilce_ad

STATUS_QUO_ID = "S0000"
MODES = ("both", "before", "after")
CACHE_SIZE = 16
SIMPLIFY_M = 8.0  # EPSG:5253 metres; display simplification of dissolved district outlines

# id, group, unit, reference value, before/after kind:
#   "ba"  – before (status quo) and after (portfolio) values
#   "pf"  – portfolio only (after); before is None by definition
#   "static" – does not depend on the portfolio (same value in both views)
INDICATORS: list[dict[str, Any]] = [
    {"id": "pop", "group": "base", "unit": "persons", "ref": None, "kind": "static", "fmt": "int",
     "tr": "Nüfus (model talep düğümleri)", "en": "Population (model demand nodes)", "source": "ext_standards"},
    {"id": "park_m2_pc", "group": "daily", "unit": "m2_per_person", "ref": 10.0, "kind": "ba", "fmt": "1",
     "tr": "Park alanı m²/kişi (MPYY 10)", "en": "Park area m²/person (spatial plan 10)", "source": "ext_standards"},
    {"id": "walk5", "group": "daily", "unit": "share", "ref": None, "kind": "ba", "fmt": "pct",
     "tr": "5 dk yürüyüşte parka erişen pay", "en": "Share within a 5-min walk of a park", "source": "ext_standards"},
    {"id": "walk10", "group": "daily", "unit": "share", "ref": None, "kind": "ba", "fmt": "pct",
     "tr": "10 dk yürüyüşte parka erişen pay", "en": "Share within a 10-min walk of a park", "source": "ext_standards"},
    {"id": "assembly_m2_pc", "group": "emergency", "unit": "m2_per_person", "ref": 1.5, "kind": "ba", "fmt": "2",
     "tr": "Kullanılabilir toplanma alanı m²/kişi (AFAD 1,5)", "en": "Usable assembly area m²/person (AFAD 1.5)",
     "source": "ext_standards (emergency)"},
    {"id": "served_share", "group": "model", "unit": "share", "ref": None, "kind": "ba", "fmt": "pct",
     "tr": "Model atamasında hizmet alan pay", "en": "Served share under the model assignment", "source": "ext_equity"},
    {"id": "full_share", "group": "model", "unit": "share", "ref": None, "kind": "ba", "fmt": "pct",
     "tr": "Dolu parklara atanan sakin payı", "en": "Share of residents assigned to full parks", "source": "ext_crowding"},
    {"id": "n_interventions", "group": "portfolio", "unit": "count", "ref": None, "kind": "pf", "fmt": "int",
     "tr": "Portföy müdahale sayısı", "en": "Portfolio interventions", "source": "ext_feasible"},
    {"id": "cost_share", "group": "portfolio", "unit": "share", "ref": None, "kind": "pf", "fmt": "pct",
     "tr": "Maliyet vekili payı (portföy içinde)", "en": "Cost proxy share (within the portfolio)", "source": "ext_feasible"},
    {"id": "robust_kararli", "group": "robust", "unit": "count", "ref": None, "kind": "static", "fmt": "int",
     "tr": "Aday: her senaryoda seçilen", "en": "Candidates: selected in every scenario", "source": "ext_robust"},
    {"id": "robust_kosullu", "group": "robust", "unit": "count", "ref": None, "kind": "static", "fmt": "int",
     "tr": "Aday: koşullu", "en": "Candidates: conditional", "source": "ext_robust"},
    {"id": "robust_nadir", "group": "robust", "unit": "count", "ref": None, "kind": "static", "fmt": "int",
     "tr": "Aday: nadir", "en": "Candidates: rare", "source": "ext_robust"},
    {"id": "impl_review", "group": "feasible", "unit": "count", "ref": None, "kind": "pf", "fmt": "int",
     "tr": "Uygulanabilirlik: inceleme gerektirir", "en": "Implementability: needs review", "source": "ext_feasible"},
    {"id": "impl_process", "group": "feasible", "unit": "count", "ref": None, "kind": "pf", "fmt": "int",
     "tr": "Uygulanabilirlik: edinim / plan süreci", "en": "Implementability: acquisition / plan process", "source": "ext_feasible"},
    {"id": "impl_verify", "group": "feasible", "unit": "count", "ref": None, "kind": "pf", "fmt": "int",
     "tr": "Uygulanabilirlik: tescil doğrulanmalı", "en": "Implementability: registry to verify", "source": "ext_feasible"},
    {"id": "impl_public", "group": "feasible", "unit": "count", "ref": None, "kind": "pf", "fmt": "int",
     "tr": "Uygulanabilirlik: kamu mülkiyeti kanıtı", "en": "Implementability: public-ownership evidence", "source": "ext_feasible"},
]
INDICATOR_IDS = tuple(i["id"] for i in INDICATORS)
# the standards group that follows the run's role; the other group keeps "after" = None for a portfolio
ROLE_GROUP = {"gundelik": "daily", "afet": "emergency"}
GROUP_INDICATORS = {"daily": ("park_m2_pc", "walk5", "walk10"), "emergency": ("assembly_m2_pc",)}


def note(source: str, tr: str, en: str, transient: bool = False) -> dict[str, Any]:
    """A table note; texts are scrubbed (no absolute paths / forbidden names). ``transient`` notes block caching."""
    out: dict[str, Any] = {"source": source, "tr": scrub_text(tr), "en": scrub_text(en)}
    if transient:
        out["transient"] = True
    return out


def is_permanent_failure(exc: BaseException) -> bool:
    """A data condition of the solution (no / mismatching allocation file): stable, safe to cache."""
    name = type(exc).__name__
    return name.endswith("Conflict") or name.endswith("NotFound")


class DistrictsNotFound(LookupError):
    """Unknown run or solution (HTTP 404)."""


class DistrictsUnavailable(RuntimeError):
    """A source engine is not registered or its tables are missing (HTTP 503)."""


# --------------------------------------------------------------------------- pure helpers
def _f(value: Any) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _ratio(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den <= 0:
        return None
    return float(num / den)


def _delta(before: float | None, after: float | None) -> float | None:
    return after - before if before is not None and after is not None else None


def validate_mode(mode: str | None) -> str:
    value = (mode or "both").strip().lower()
    if value not in MODES:
        raise ValueError("mode 'both', 'before' veya 'after' olmalıdır.")
    return value


def percentile_ranks(values: list[float | None]) -> list[float | None]:
    """Mid-rank percentile (0–100) of each value among the non-missing ones; ``None`` stays ``None``.

    With n valid values the lowest gets 0 and the highest 100; ties share their mean rank.
    One valid value gets 50. This is a scale for the radar view, not a ranking of districts.
    """
    valid = sorted((v, i) for i, v in enumerate(values) if v is not None)
    n = len(valid)
    out: list[float | None] = [None] * len(values)
    if n == 0:
        return out
    if n == 1:
        out[valid[0][1]] = 50.0
        return out
    j = 0
    while j < n:
        k = j
        while k + 1 < n and valid[k + 1][0] == valid[j][0]:
            k += 1
        rank = (j + k) / 2.0
        for m in range(j, k + 1):
            out[valid[m][1]] = 100.0 * rank / (n - 1)
        j = k + 1
    return out


def cell(before: float | None, after: float | None, kind: str) -> dict[str, Any]:
    if kind == "static":
        return {"before": before, "after": before, "delta": None}
    if kind == "pf":
        return {"before": None, "after": after, "delta": None}
    return {"before": before, "after": after, "delta": _delta(before, after)}


def group_sum(rows: list[dict[str, Any]], key_field: str, fields: tuple[str, ...]) -> dict[str, dict[str, float]]:
    """Sum numeric ``fields`` per ``key_field`` (rows with an unknown key are skipped and counted under ``None``)."""
    out: dict[str, dict[str, float]] = {}
    for row in rows:
        key = row.get(key_field)
        acc = out.setdefault(str(key) if key is not None else "", {f: 0.0 for f in fields})
        for f in fields:
            v = _f(row.get(f))
            if v is not None:
                acc[f] += v
    return out


# --------------------------------------------------------------------------- data access
class DistrictsData:
    """Composes district rows from the registered engines; cached per (run digest, solution)."""

    def __init__(self, lookup: Callable[[str], Any], final_runs: Any):
        self._lookup = lookup        # name -> app.state instance (or None)
        self.final_runs = final_runs
        self._lock = threading.RLock()
        self._cache: OrderedDict[tuple[str, str, str], dict[str, Any]] = OrderedDict()
        self._geo: dict[str, Any] | None = None

    def engine(self, name: str, required: bool = True) -> Any:
        inst = self._lookup(name)
        if inst is None and required:
            raise DistrictsUnavailable(f"Kaynak modül yüklenmemiş: {name}")
        return inst

    @staticmethod
    def inputs() -> list[str]:
        tf = "03_data_repository/02_interim/thesis_final"
        return [
            f"{tf}/tf_demand_nodes.parquet (d_n)",
            f"{tf}/tf_facilities_existing_daily.parquet, tf_facilities_existing.parquet (usable_m2_S2)",
            f"{tf}/tf_od_node_facility.parquet",
            f"{tf}/tf_candidates.parquet",
            "data/paper01/a01_fur_mahalle.parquet (EPSG:5253'te ilçeye birleştirildi)",
            "<final_run>/result_contract.json + allocations/<solution>.parquet (SHA-256 doğrulandı)",
        ]

    def status(self) -> dict[str, Any]:
        names = ("ext_standards", "ext_equity", "ext_crowding", "ext_feasible", "ext_robust")
        return {"sources": {n: self._lookup(n) is not None for n in names}, "district_count": 11,
                "indicators": [{k: v for k, v in i.items()} for i in INDICATORS], "modes": list(MODES),
                "status_quo_id": STATUS_QUO_ID}

    # ------------------------------------------------------------------ runs
    def runs(self) -> list[dict[str, Any]]:
        """Runs whose allocations are joinable to demand nodes (same list as the equity tool)."""
        eq = self.engine("ext_equity")
        return [r for r in eq.runs() if r.get("supported")]

    def solutions(self, run_id: str) -> dict[str, Any]:
        eq = self.engine("ext_equity")
        from engine.ext_equity import EquityNotFound

        try:
            res = eq.solutions(run_id)
        except EquityNotFound as exc:
            raise DistrictsNotFound(str(exc)) from exc
        return {"run": res["run"], "solutions": [s for s in res["solutions"] if not s.get("status_quo")],
                "without_allocation": res["without_allocation"], "status_quo_id": STATUS_QUO_ID}

    def _run(self, run_id: str) -> Any:
        from engine.final_runs import FinalRunNotFound

        try:
            return self.final_runs.get(run_id)
        except FinalRunNotFound as exc:
            raise DistrictsNotFound(f"Yayımlanmış koşu yok: {run_id}") from exc

    @staticmethod
    def _solution(run: Any, solution_id: str) -> dict[str, Any]:
        for sol in run.contract["pareto_front"]["solutions"]:
            if sol["solution_id"] == solution_id:
                return sol
        raise DistrictsNotFound(f"Koşuda böyle bir çözüm yok: {solution_id}")

    # ------------------------------------------------------------------ table
    def table(self, run_id: str | None = None, solution_id: str | None = None) -> dict[str, Any]:
        if solution_id and not run_id:
            raise ValueError("solution_id için run_id gereklidir.")
        run = self._run(run_id) if run_id else None
        if run is not None and solution_id:
            self._solution(run, solution_id)
        sid = solution_id if solution_id and solution_id != STATUS_QUO_ID else None
        key = (run_id or "", str(run.entry.get("contract_sha256") or "") if run is not None else "", sid or "")
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return hit
        out = self._build(run, sid)
        if any(n.get("transient") for n in out.get("notes") or []):
            return out  # a transient failure (module not loaded, I/O error) must not stick in the cache
        with self._lock:
            self._cache[key] = out
            while len(self._cache) > CACHE_SIZE:
                self._cache.popitem(last=False)
        return out

    def _build(self, run: Any, sid: str | None) -> dict[str, Any]:
        notes: list[dict[str, str]] = []
        sources: dict[str, Any] = {}
        rid = run.run_id if run is not None else None

        # --- model role (robustness mode, and which standards group the portfolio belongs to) from the run
        role = "gundelik"
        if run is not None:
            try:
                from engine.ext_crowding import CrowdingData

                role = CrowdingData.model_of(run)["role"]
            except Exception:  # noqa: BLE001 - role unreadable: fall back to the run id
                role = "afet" if "afet" in run.run_id.lower() else "gundelik"

        # --- standards (always): daily + emergency district rows. A portfolio only enters the summary of
        # its own mode: an afet portfolio never changes daily park m²/person or walk shares, a gündelik
        # portfolio never changes the AFAD assembly area. The other mode keeps "after" = None.
        std = self.engine("ext_standards")
        run_group = ROLE_GROUP.get(role, "daily")
        kw = {"run_id": rid, "solution_id": sid} if sid else {}
        daily = std.summary(mode="daily", **(kw if run_group == "daily" else {}))
        emerg = std.summary(mode="emergency", **(kw if run_group == "emergency" else {}))
        off_group = ("emergency" if run_group == "daily" else "daily") if sid else None
        if off_group:
            notes.append(note("standards",
                              f"{'Afet toplanma alanı' if off_group == 'emergency' else 'Gündelik park m²/kişi ve yürüyüş payları'}: "
                              f"portföy sonrası değer yok, bu koşunun kipi değil ({'gündelik' if run_group == 'daily' else 'afet'} koşusu).",
                              f"{'Emergency assembly area' if off_group == 'emergency' else 'Everyday park m²/person and walking shares'}: "
                              f"no after-portfolio value, not this run's mode ({'everyday' if run_group == 'daily' else 'emergency'} run)."))
        d_rows = {r["ilce_key"]: r for r in daily["districts"]}
        e_rows = {r["ilce_key"]: r for r in emerg["districts"]}
        keys = sorted(d_rows)  # alphabetical by ASCII key: a fixed listing order, not a ranking
        fur_d, fur_e = daily["fur_totals"], emerg["fur_totals"]
        sources["standards"] = {"available": True, "fur_pop": fur_d.get("pop"),
                                "fur_park_area_m2_before": fur_d.get("park_area_m2_before"),
                                "fur_park_area_m2_after": None if off_group == "daily" else fur_d.get("park_area_m2_after"),
                                "fur_assembly_m2_before": fur_e.get("assembly_m2_before"),
                                "fur_assembly_m2_after": None if off_group == "emergency" else fur_e.get("assembly_m2_after"),
                                "portfolio": (daily if run_group == "daily" else emerg).get("portfolio"),
                                "portfolio_mode": run_group if sid else None, "not_this_run_mode": off_group}

        # --- equity: served share (S0000 before, portfolio after)
        eq_rows: dict[str, dict[str, Any]] = {}
        eq_after_ok = True  # False: the solution has no usable allocation, "after" stays Veri yok
        sources["equity"] = {"available": False}
        if run is not None:
            eq = self.engine("ext_equity", required=False)
            if eq is None:
                notes.append(note("equity", "Hakkaniyet modülü yüklenmemiş.", "Equity module not loaded.", transient=True))
            else:
                try:
                    res = eq.summary(rid, sid or STATUS_QUO_ID)
                    eq_rows = {r["ilce_key"]: r for r in res["districts"]}
                    sources["equity"] = {"available": True, "totals_before": res["totals"]["before"],
                                         "totals_after": res["totals"]["after"], "files": res.get("files"),
                                         "join": {"before": res["join"]["before"]["match_rate_rows"],
                                                  "after": res["join"]["after"]["match_rate_rows"]}}
                except Exception as exc:  # noqa: BLE001 - missing allocation: "after" stays "Veri yok"
                    permanent = is_permanent_failure(exc)
                    notes.append(note("equity", f"Hizmet payı (sonra) okunamadı: {exc}",
                                      "Served share after the portfolio unavailable for this solution (no verified allocation file)."
                                      if permanent else "Served share could not be read (temporary error).", transient=not permanent))
                    if sid:  # the status quo S0000 still gives the "before" column
                        try:
                            res = eq.summary(rid, STATUS_QUO_ID)
                            eq_rows = {r["ilce_key"]: r for r in res["districts"]}
                            eq_after_ok = False
                            sources["equity"] = {"available": True, "after_available": False, "totals_before": res["totals"]["before"],
                                                 "totals_after": None, "files": {"before": (res.get("files") or {}).get("before"), "after": None},
                                                 "join": {"before": res["join"]["before"]["match_rate_rows"], "after": None}}
                        except Exception as exc2:  # noqa: BLE001
                            permanent2 = is_permanent_failure(exc2)
                            notes.append(note("equity", f"S0000 hizmet payı da okunamadı: {exc2}", "The S0000 served share could not be read either.",
                                              transient=not permanent2))
        else:
            notes.append(note("equity", "Hizmet payı ve dolu park payı için bir koşu seçin (S0000 tahsis dosyası gerekir).",
                              "Choose a run for the served share and the full-park share (needs the S0000 allocation)."))

        # --- crowding: share of residents assigned to full parks
        cr_sum: dict[str, dict[str, float]] = {}
        cr_after_ok = True
        sources["crowding"] = {"available": False}
        if run is not None:
            cr = self.engine("ext_crowding", required=False)
            if cr is None:
                notes.append(note("crowding", "Park kapasite baskısı modülü yüklenmemiş.", "Crowding module not loaded.", transient=True))
            else:
                try:
                    res = cr.evaluate(rid, sid)
                    cr_sum = group_sum(res["mahalle"], "ilce", ("pop", "in_full_before", "in_full_after"))
                    sources["crowding"] = {"available": True, "model": {k: res["model"].get(k) for k in ("role", "S", "existing_col", "candidate_col")},
                                           "in_full_before": sum(_f(m.get("in_full_before")) or 0.0 for m in res["mahalle"]),
                                           "in_full_after": sum(_f(m.get("in_full_after")) or 0.0 for m in res["mahalle"]),
                                           "assigned_in_full_parks_before": res["totals_before"]["assigned_in_full_parks"],
                                           "assigned_in_full_parks_after": res["totals_after"]["assigned_in_full_parks"]}
                except Exception as exc:  # noqa: BLE001
                    permanent = is_permanent_failure(exc)
                    notes.append(note("crowding", f"Dolu park payı (sonra) okunamadı: {exc}",
                                      "Full-park share after the portfolio unavailable for this solution (no verified allocation file)."
                                      if permanent else "Full-park share could not be read (temporary error).", transient=not permanent))
                    if sid:  # before from the status quo S0000
                        try:
                            res = cr.evaluate(rid, None)
                            cr_sum = group_sum(res["mahalle"], "ilce", ("pop", "in_full_before", "in_full_after"))
                            cr_after_ok = False
                            sources["crowding"] = {"available": True, "after_available": False,
                                                   "model": {k: res["model"].get(k) for k in ("role", "S", "existing_col", "candidate_col")},
                                                   "in_full_before": sum(_f(m.get("in_full_before")) or 0.0 for m in res["mahalle"]),
                                                   "in_full_after": None,
                                                   "assigned_in_full_parks_before": res["totals_before"]["assigned_in_full_parks"],
                                                   "assigned_in_full_parks_after": None}
                        except Exception as exc2:  # noqa: BLE001
                            notes.append(note("crowding", f"S0000 dolu park payı da okunamadı: {exc2}", "The S0000 full-park share could not be read either.",
                                              transient=not is_permanent_failure(exc2)))

        # --- feasible: interventions, cost proxy share, evidence classes (portfolio only)
        fe_rows: dict[str, dict[str, Any]] = {}
        sources["feasible"] = {"available": False}
        if run is not None and sid:
            fe = self.engine("ext_feasible", required=False)
            if fe is None:
                notes.append(note("feasible", "Uygulanabilirlik modülü yüklenmemiş.", "Implementability module not loaded.", transient=True))
            else:
                try:
                    res = fe.portfolio(rid, sid)
                    fe_rows = {str(r["ilce_key"]): r for r in res["districts"] if r.get("ilce_key")}
                    sources["feasible"] = {"available": True, "n_candidates": res["totals"]["n_candidates"],
                                           "cost_total": res["totals"]["cost_total"],
                                           "candidate_ids_missing": len(res["totals"]["candidate_ids_missing"]),
                                           "outside_districts": sum(r["n"] for r in res["districts"] if not r.get("ilce_key")),
                                           "cost_model": res.get("cost_model"),
                                           "constraint_audit_passed": res["constraint_audit"]["passed"]}
                except Exception as exc:  # noqa: BLE001
                    notes.append(note("feasible", f"Uygulanabilirlik kanıtı okunamadı: {exc}", "Implementability evidence could not be read for this solution.",
                                      transient=not is_permanent_failure(exc)))

        # --- robust: classes of candidates located in the district
        rb_counts: dict[str, dict[str, int]] = {}
        sources["robust"] = {"available": False, "mode": role}
        rb = self.engine("ext_robust", required=False)
        if rb is None:
            notes.append(note("robust", "Sağlamlık modülü yüklenmemiş.", "Robustness module not loaded.", transient=True))
        else:
            try:
                mat = rb.matrix(mode=role, threshold=0.5)
                for c in mat["candidates"]:
                    k = c.get("district")
                    if not k:
                        continue
                    acc = rb_counts.setdefault(str(k), {"kararli": 0, "kosullu": 0, "nadir": 0})
                    acc[c["class"]] = acc.get(c["class"], 0) + 1
                sources["robust"] = {"available": True, "mode": role, "threshold": mat["threshold"],
                                     "assembled_run_id": mat["assembled_run_id"], "counts": mat["counts"],
                                     "classification_scenarios": mat["classification_scenarios"]}
            except Exception as exc:  # noqa: BLE001
                notes.append(note("robust", f"Sağlamlık sınıfları okunamadı: {exc}", "Robustness classes could not be read.",
                                  transient=not is_permanent_failure(exc)))

        has_eq, has_cr = sources["equity"]["available"], sources["crowding"]["available"]
        has_fe, has_rb = sources["feasible"]["available"], sources["robust"]["available"]
        rows: list[dict[str, Any]] = []
        for k in keys:
            d, e = d_rows[k], e_rows.get(k, {})
            q = eq_rows.get(k) or {}
            c = cr_sum.get(k)
            f = fe_rows.get(k)
            r = rb_counts.get(k, {"kararli": 0, "kosullu": 0, "nadir": 0}) if has_rb else None
            pop_c = c["pop"] if c else None
            d_on = off_group != "daily"       # daily "after" belongs to this run
            e_on = off_group != "emergency"   # emergency "after" belongs to this run
            vals = {
                "pop": cell(_f(d.get("pop")), None, "static"),
                "park_m2_pc": cell(_f(d.get("m2_per_person_before")), _f(d.get("m2_per_person_after")) if d_on else None, "ba"),
                "walk5": cell(_f(d.get("walk_5m_share_before")), _f(d.get("walk_5m_share_after")) if d_on else None, "ba"),
                "walk10": cell(_f(d.get("walk_10m_share_before")), _f(d.get("walk_10m_share_after")) if d_on else None, "ba"),
                "assembly_m2_pc": cell(_f(e.get("assembly_m2_per_person_before")), _f(e.get("assembly_m2_per_person_after")) if e_on else None, "ba"),
                "served_share": cell(_f(q.get("share_before")) if has_eq else None,
                                     (_f(q.get("share_after")) if sid else _f(q.get("share_before"))) if has_eq and eq_after_ok else None, "ba"),
                "full_share": cell(_ratio(c["in_full_before"], pop_c) if c else None,
                                   (_ratio(c["in_full_after"], pop_c) if sid else _ratio(c["in_full_before"], pop_c)) if c and cr_after_ok else None, "ba"),
                # a district the portfolio does not touch has a real 0 here (only when a portfolio is read)
                "n_interventions": cell(None, (float(f["n"]) if f else 0.0) if has_fe else None, "pf"),
                "cost_share": cell(None, (_f(f.get("share_cost_of_portfolio")) if f else 0.0) if has_fe and (sources["feasible"].get("cost_total") or 0) > 0 else None, "pf"),
                "robust_kararli": cell(float(r["kararli"]) if r is not None else None, None, "static"),
                "robust_kosullu": cell(float(r["kosullu"]) if r is not None else None, None, "static"),
                "robust_nadir": cell(float(r["nadir"]) if r is not None else None, None, "static"),
            }
            for cls in ("review", "process", "verify", "public"):
                vals[f"impl_{cls}"] = cell(None, (float(f.get(f"n_{cls}", 0)) if f else 0.0) if has_fe else None, "pf")
            if not has_cr:
                vals["full_share"] = cell(None, None, "ba")
            rows.append({
                "ilce_key": k, "ilce_ad": _ilce_ad(k) or d.get("ilce_ad") or k,
                "mahalle_count": d.get("mahalle_count"), "populated_mahalle_count": d.get("populated_mahalle_count"),
                "sums": {  # extensive quantities, so the 11 rows can be checked against FUR totals
                    "pop": _f(d.get("pop")),
                    "park_area_m2_before": _f(d.get("park_area_m2_before")), "park_area_m2_after": _f(d.get("park_area_m2_after")) if d_on else None,
                    "assembly_m2_before": _f(e.get("assembly_m2_before")), "assembly_m2_after": _f(e.get("assembly_m2_after")) if e_on else None,
                    "walk5_pop_before": _mul(d.get("walk_5m_share_before"), d.get("pop")),
                    "walk10_pop_before": _mul(d.get("walk_10m_share_before"), d.get("pop")),
                    "model_pop": _f(q.get("pop")) if has_eq else None,
                    "served_before": _f(q.get("served_before")) if has_eq else None,
                    "served_after": (_f(q.get("served_after")) if sid else _f(q.get("served_before"))) if has_eq and eq_after_ok else None,
                    "in_full_before": c["in_full_before"] if c else None,
                    "in_full_after": (c["in_full_after"] if sid else c["in_full_before"]) if c and cr_after_ok else None,
                    "cost": _f(f.get("cost")) if f else (0.0 if has_fe else None),
                },
                "values": vals,
            })

        # percentile scale for the radar (per indicator, per view) across the 11 districts
        for ind in INDICATOR_IDS:
            for view in ("before", "after"):
                pr = percentile_ranks([row["values"][ind][view] for row in rows])
                for row, p in zip(rows, pr):
                    row["values"][ind][f"pct_{view}"] = p

        fur = self._fur(sources, sid)
        return {
            "run_id": rid, "solution_id": sid, "status_quo_id": STATUS_QUO_ID, "is_status_quo": sid is None,
            "role": role, "portfolio_mode": run_group if sid else None, "not_this_run_mode": off_group,
            "not_this_run_mode_indicators": list(GROUP_INDICATORS[off_group]) if off_group else [],
            "indicators": INDICATORS, "districts": rows, "fur": fur,
            "sources": sources, "notes": notes,
            "order_note_tr": "İlçeler alfabetik listelenir; sıralama kullanıcının seçimidir, ilçeler derecelendirilmez.",
            "order_note_en": "Districts are listed alphabetically; sorting is the user's choice, districts are not ranked.",
            "analytic_crs": "EPSG:5253", "display_crs": "EPSG:4326",
        }

    @staticmethod
    def _fur(sources: dict[str, Any], sid: str | None) -> dict[str, Any]:
        st = sources["standards"]
        out: dict[str, Any] = {"pop": st.get("fur_pop"), "park_area_m2_before": st.get("fur_park_area_m2_before"),
                               "park_area_m2_after": st.get("fur_park_area_m2_after"),
                               "assembly_m2_before": st.get("fur_assembly_m2_before"),
                               "assembly_m2_after": st.get("fur_assembly_m2_after")}
        out["park_m2_pc_before"] = _ratio(out["park_area_m2_before"], out["pop"])
        out["park_m2_pc_after"] = _ratio(out["park_area_m2_after"], out["pop"])
        out["assembly_m2_pc_before"] = _ratio(out["assembly_m2_before"], out["pop"])
        out["assembly_m2_pc_after"] = _ratio(out["assembly_m2_after"], out["pop"])
        eq = sources.get("equity") or {}
        if eq.get("available"):
            after_tot = eq.get("totals_after") if sid else eq["totals_before"]
            out["served_share_before"] = eq["totals_before"].get("served_share")
            out["served_share_after"] = after_tot.get("served_share") if after_tot else None
            out["model_pop"] = eq["totals_before"].get("persons")
            out["served_before"] = eq["totals_before"].get("served")
            out["served_after"] = after_tot.get("served") if after_tot else None
        fe = sources.get("feasible") or {}
        if fe.get("available"):
            out["n_interventions"] = fe.get("n_candidates")
            out["cost_total"] = fe.get("cost_total")
        return out

    # ------------------------------------------------------------------ geometry
    def geojson(self) -> dict[str, Any]:
        """District outlines: 391 mahalle dissolved by ``ilce_key`` in EPSG:5253, shown in EPSG:4326."""
        if self._geo is not None:
            return self._geo
        with self._lock:
            if self._geo is not None:
                return self._geo
            import geopandas as gpd

            sites = self.engine("ext_sites")
            fc = sites.mahalle_fc()
            gdf = gpd.GeoDataFrame.from_features(fc["features"], crs="EPSG:4326")[["ilce_key", "geometry"]]
            gdf = gdf.to_crs(epsg=5253)
            gdf["geometry"] = gdf.geometry.buffer(0)
            diss = gdf.dissolve(by="ilce_key", as_index=False)
            diss["area_km2"] = diss.geometry.area / 1e6
            diss["geometry"] = diss.geometry.simplify(SIMPLIFY_M, preserve_topology=True)
            label = diss.geometry.representative_point().to_crs(epsg=4326)
            diss = diss.to_crs(epsg=4326)
            feats = []
            import shapely

            for row, pt in zip(diss.itertuples(index=False), label):
                geom = shapely.set_precision(row.geometry, 1e-6)
                feats.append({"type": "Feature", "geometry": shapely.geometry.mapping(geom),
                              "properties": {"ilce_key": str(row.ilce_key), "ilce_ad": _ilce_ad(row.ilce_key) or str(row.ilce_key),
                                             "area_km2": round(float(row.area_km2), 3),
                                             "label_lon": round(float(pt.x), 6), "label_lat": round(float(pt.y), 6)}})
            feats.sort(key=lambda f: f["properties"]["ilce_key"])
            self._geo = {"type": "FeatureCollection", "crs": "EPSG:4326", "features": feats,
                         "dissolve": {"source": "a01_fur_mahalle (391 mahalle)", "crs": "EPSG:5253", "simplify_m": SIMPLIFY_M}}
            return self._geo


def _mul(a: Any, b: Any) -> float | None:
    x, y = _f(a), _f(b)
    return x * y if x is not None and y is not None else None


# --------------------------------------------------------------------------- export
def export_columns(mode: str) -> list[tuple[str, str, str]]:
    """(column, indicator id, view) triples for CSV/XLSX in the requested mode."""
    cols: list[tuple[str, str, str]] = []
    for ind in INDICATORS:
        iid, kind = ind["id"], ind["kind"]
        if kind == "static":
            cols.append((iid, iid, "before"))
            continue
        if kind == "pf":
            if mode in ("after", "both"):
                cols.append((f"{iid}_after", iid, "after"))
            continue
        if mode in ("before", "both"):
            cols.append((f"{iid}_before", iid, "before"))
        if mode in ("after", "both"):
            cols.append((f"{iid}_after", iid, "after"))
        if mode == "both":
            cols.append((f"{iid}_delta", iid, "delta"))
    return cols


def export_rows(result: dict[str, Any], mode: str) -> tuple[list[str], list[list[Any]]]:
    cols = export_columns(mode)
    header = ["ilce_key", "ilce_ad"] + [c[0] for c in cols]
    body = []
    for row in result["districts"]:
        body.append([row["ilce_key"], row["ilce_ad"]] + [row["values"][iid][view] for _, iid, view in cols])
    return header, body


def table_csv(result: dict[str, Any], mode: str, meta: list[tuple[str, Any]]) -> str:
    """UTF-8 BOM CSV; an empty cell is "Veri yok", never 0."""
    header, body = export_rows(result, mode)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["#"] + [f"{k}={v}" for k, v in meta])
    w.writerow(header)
    for r in body:
        w.writerow(["" if v is None else (round(v, 6) if isinstance(v, float) else v) for v in r])
    return "﻿" + buf.getvalue()


def table_xlsx(result: dict[str, Any], mode: str, meta: list[tuple[str, Any]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    header, body = export_rows(result, mode)
    wb = Workbook()
    ws = wb.active
    ws.title = "ilceler"
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in body:
        ws.append([None if v is None else v for v in r])
    ws.freeze_panes = "C2"
    lab = wb.create_sheet("gostergeler")
    lab.append(["id", "tr", "en", "unit", "ref", "kind", "source"])
    for ind in INDICATORS:
        lab.append([ind["id"], ind["tr"], ind["en"], ind["unit"], ind["ref"], ind["kind"], ind["source"]])
    info = wb.create_sheet("koken")
    for k, v in meta:
        info.append([k, "" if v is None else str(v)])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
