"""Radial / polar analytics extension (DİRİ-style sunburst, radars, nightingale rose).

Routes (all GET, all exploratory, all ETag-cached):

* ``/api/v1/ext/radial/meta``                  metric + indicator catalogue, ilçe list
* ``/api/v1/ext/radial/hierarchy``             FUR → ilçe → need tier (quantile class) → mahalle
* ``/api/v1/ext/radial/districts``             11 ilçe aggregates of one metric
* ``/api/v1/ext/radial/profile/{unit_id}``     FUR percentiles of one mahalle vs ilçe mean vs FUR median
* ``/api/v1/ext/radial/profiles?ids=a,b,c,d``  same for up to four pinned mahalles

Data come read-only from ``ctx.paper_intelligence`` (Makale 01 copied derivatives,
analysis CRS EPSG:5253). Geometry is only reprojected to EPSG:4326 for the web
bounding boxes; no distance or area is computed here. Missing values stay
``None`` (rendered as "Veri yok"): a mahalle without population is not sized in
the population-weighted sunburst and is listed instead; a mahalle without the
metric value is put in its own "no data" tier, never in the lowest class.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np
from fastapi import HTTPException, Query, Request

from engine.paper_intelligence import METRIKLER

ILCE_ADLARI = {
    "BALCOVA": "Balçova", "BAYRAKLI": "Bayraklı", "BORNOVA": "Bornova", "BUCA": "Buca",
    "CIGLI": "Çiğli", "GAZIEMIR": "Gaziemir", "GUZELBAHCE": "Güzelbahçe", "KARABAGLAR": "Karabağlar",
    "KARSIYAKA": "Karşıyaka", "KONAK": "Konak", "NARLIDERE": "Narlıdere",
}

# Need polarity of each mahalle metric: "high" = a higher value means more need / pressure,
# "low" = a lower value means more need (e.g. less green-space supply per person),
# "neutral" = descriptive only (population).
POLARITE = {
    "nufus": "neutral",
    "nufus_yogunlugu": "high",
    "yasli_orani": "high",
    "bagimlilik_orani": "high",
    "bina_yogunlugu": "high",
    "ortalama_yol_egimi": "high",
    "ag_2sfca": "low",
    "acil_yetersizlik": "high",
    "kirilganlik": "high",
    "kirilgan_karsilanmayan": "high",
    "kapasite_baskisi": "high",
    "ortalama_erisim_suresi": "high",
}

# Eight profile-radar indicators (keys of METRIKLER["mahalle"]).
PROFIL_GOSTERGELERI = [
    "ag_2sfca", "acil_yetersizlik", "kirilganlik", "kapasite_baskisi",
    "ortalama_erisim_suresi", "yasli_orani", "nufus_yogunlugu", "ortalama_yol_egimi",
]

POP_FIELD = "pop_total"


def _pop_sum(rows: Any) -> float | None:
    """Sum of known populations; None ("Veri yok") when every population is missing (never zero-filled)."""
    pops = [r["pop"] for r in rows if r["pop"] is not None]
    return float(sum(pops)) if pops else None
MAX_PINS = 4


def _num(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _round(value: float | None, digits: int = 6) -> float | None:
    return None if value is None else round(float(value), digits)


def percentile_rank(sorted_values: np.ndarray, value: float | None) -> float | None:
    """Mid-rank percentile (0–100) of ``value`` within ``sorted_values``; None stays None."""
    if value is None or not len(sorted_values):
        return None
    below = np.searchsorted(sorted_values, value, side="left")
    at_or_below = np.searchsorted(sorted_values, value, side="right")
    return round(100.0 * (below + 0.5 * (at_or_below - below)) / len(sorted_values), 2)


def quantile_breaks(values: np.ndarray, k: int) -> list[float]:
    if not len(values):
        return []
    qs = np.quantile(values, [i / k for i in range(1, k)])
    return [float(q) for q in qs]


def tier_of(value: float | None, breaks: list[float]) -> int | None:
    """1-based quantile class of value (1 = lowest values); None when value is missing."""
    if value is None:
        return None
    return int(np.searchsorted(np.asarray(breaks), value, side="right")) + 1


class RadialData:
    """Per-process view of the 391 FUR mahalle used by every radial route."""

    def __init__(self, paper_intelligence: Any):
        self._pi = paper_intelligence
        self._rows: list[dict[str, Any]] | None = None

    def metric_meta(self, key: str) -> dict[str, Any]:
        spec = METRIKLER["mahalle"].get(key)
        if spec is None:
            raise KeyError(key)
        return {"key": key, "field": spec["alan"], "label_tr": spec["etiket"], "unit": spec["birim"], "polarity": POLARITE.get(key, "high")}

    def rows(self) -> list[dict[str, Any]]:
        if self._rows is not None:
            return self._rows
        frame = self._pi._mahalle()  # read-only adapter frame, EPSG:5253
        bounds = frame.geometry.to_crs(4326).bounds  # web output only
        fields = {spec["alan"] for spec in METRIKLER["mahalle"].values()}
        rows = []
        for index, row in frame.iterrows():
            b = bounds.loc[index]
            record = {
                "unit_id": str(row["unit_id"]),
                "ilce": str(row["ilce_key"]),
                "ilce_ad": ILCE_ADLARI.get(str(row["ilce_key"]), str(row["ilce_key"])),
                "mahalle": str(row.get("mahalle_src") or row.get("mahalle_key") or row["unit_id"]),
                "pop": _num(row.get(POP_FIELD)),
                "bbox": [round(float(b.minx), 5), round(float(b.miny), 5), round(float(b.maxx), 5), round(float(b.maxy), 5)],
                "values": {field: _num(row.get(field)) for field in fields},
            }
            rows.append(record)
        rows.sort(key=lambda r: (r["ilce"], r["mahalle"]))
        self._rows = rows
        return rows

    def _sorted(self, field: str) -> np.ndarray:
        return np.sort(np.asarray([r["values"][field] for r in self.rows() if r["values"][field] is not None], dtype=float))

    # ------------------------------------------------------------------ meta
    def meta(self) -> dict[str, Any]:
        rows = self.rows()
        return {
            "analysis": "paretiz_ext_radial",
            "mahalle_count": len(rows),
            "pop_missing_count": sum(1 for r in rows if r["pop"] is None),
            "metrics": [
                {**self.metric_meta(key), "valid_count": int(len(self._sorted(spec["alan"])))}
                for key, spec in METRIKLER["mahalle"].items()
            ],
            "profile_indicators": PROFIL_GOSTERGELERI,
            "districts": [{"key": k, "name": ILCE_ADLARI.get(k, k)} for k in sorted({r["ilce"] for r in rows})],
            "analysis_crs": "EPSG:5253",
            "web_crs": "EPSG:4326",
        }

    # --------------------------------------------------------------- districts
    def districts(self, metric: str) -> list[dict[str, Any]]:
        meta = self.metric_meta(metric)
        field = meta["field"]
        out = []
        for key in sorted({r["ilce"] for r in self.rows()}):
            members = [r for r in self.rows() if r["ilce"] == key]
            vals = np.asarray([r["values"][field] for r in members if r["values"][field] is not None], dtype=float)
            weighted = [(r["values"][field], r["pop"]) for r in members if r["values"][field] is not None and r["pop"] is not None and r["pop"] > 0]
            wsum = sum(p for _, p in weighted)
            pops = [r["pop"] for r in members if r["pop"] is not None]
            out.append({
                "key": key, "name": ILCE_ADLARI.get(key, key),
                "mahalle_count": len(members), "valid_count": int(len(vals)),
                "pop": float(sum(pops)) if pops else None, "pop_missing_count": sum(1 for r in members if r["pop"] is None),
                "median": _round(float(np.median(vals))) if len(vals) else None,
                "mean": _round(float(vals.mean())) if len(vals) else None,
                "pop_weighted_mean": _round(sum(v * p for v, p in weighted) / wsum) if wsum > 0 else None,
                "min": _round(float(vals.min())) if len(vals) else None,
                "max": _round(float(vals.max())) if len(vals) else None,
            })
        return out

    # --------------------------------------------------------------- hierarchy
    def hierarchy(self, metric: str, k: int = 5) -> dict[str, Any]:
        meta = self.metric_meta(metric)
        field = meta["field"]
        k = max(3, min(int(k), 7))
        sorted_vals = self._sorted(field)
        breaks = quantile_breaks(sorted_vals, k)
        districts = {d["key"]: d for d in self.districts(metric)}
        tree = []
        mahalle_flat = []
        for key, dist in districts.items():
            tiers: dict[int | None, list[dict[str, Any]]] = {}
            for r in (r for r in self.rows() if r["ilce"] == key):
                value = r["values"][field]
                tier = tier_of(value, breaks)
                item = {
                    "unit_id": r["unit_id"], "mahalle": r["mahalle"], "ilce": key, "pop": r["pop"], "value": value,
                    "tier": tier, "percentile": percentile_rank(sorted_vals, value), "bbox": r["bbox"],
                }
                tiers.setdefault(tier, []).append(item)
                mahalle_flat.append(item)
            tier_nodes = []
            for tier in sorted(tiers, key=lambda t: (t is None, -(t or 0))):
                members = sorted(tiers[tier], key=lambda m: (m["value"] is None, -(m["value"] or 0)))
                pops = [m["pop"] for m in members if m["pop"] is not None]
                tier_nodes.append({"tier": tier, "mahalle_count": len(members), "pop": float(sum(pops)) if pops else None, "children": members})
            tree.append({**dist, "children": tier_nodes})
        tier_ranges = []
        edges = [float(sorted_vals[0])] + breaks + [float(sorted_vals[-1])] if len(sorted_vals) else []
        for i in range(1, k + 1):
            if edges:
                tier_ranges.append({"tier": i, "lo": _round(edges[i - 1]), "hi": _round(edges[i])})
        return {
            "analysis": "paretiz_ext_radial_hierarchy",
            "metric": meta,
            "k": k,
            "breaks": [_round(b) for b in breaks],
            "tiers": tier_ranges,
            "fur": {
                "mahalle_count": len(self.rows()), "valid_count": int(len(sorted_vals)),
                "median": _round(float(np.median(sorted_vals))) if len(sorted_vals) else None,
                "min": _round(float(sorted_vals[0])) if len(sorted_vals) else None,
                "max": _round(float(sorted_vals[-1])) if len(sorted_vals) else None,
                "pop": _pop_sum(self.rows()),
                "pop_missing_count": sum(1 for r in self.rows() if r["pop"] is None),
            },
            "value_missing": [m["unit_id"] for m in mahalle_flat if m["value"] is None],
            "pop_missing": [m["unit_id"] for m in mahalle_flat if m["pop"] is None],
            "tree": tree,
            "tier_rule": "quantile classes of the metric over FUR mahalle with a value; tier 1 = lowest values; missing value = own tier (null)",
        }

    # ----------------------------------------------------------------- profile
    def profile(self, unit_id: str) -> dict[str, Any]:
        rows = {r["unit_id"]: r for r in self.rows()}
        if unit_id not in rows:
            raise KeyError(unit_id)
        row = rows[unit_id]
        peers = [r for r in self.rows() if r["ilce"] == row["ilce"]]
        indicators = []
        for key in PROFIL_GOSTERGELERI:
            meta = self.metric_meta(key)
            field = meta["field"]
            sorted_vals = self._sorted(field)
            value = row["values"][field]
            peer_vals = [r["values"][field] for r in peers if r["values"][field] is not None]
            ilce_mean = float(np.mean(peer_vals)) if peer_vals else None
            fur_median = float(np.median(sorted_vals)) if len(sorted_vals) else None
            indicators.append({
                **meta,
                "value": _round(value),
                "percentile": percentile_rank(sorted_vals, value),
                "ilce_mean": _round(ilce_mean),
                "ilce_mean_percentile": percentile_rank(sorted_vals, ilce_mean),
                "ilce_valid_count": len(peer_vals),
                "fur_median": _round(fur_median),
                "fur_median_percentile": percentile_rank(sorted_vals, fur_median),
                "fur_valid_count": int(len(sorted_vals)),
            })
        return {
            "unit_id": unit_id, "mahalle": row["mahalle"], "ilce": row["ilce"], "ilce_ad": row["ilce_ad"],
            "pop": row["pop"], "bbox": row["bbox"], "indicators": indicators,
            "percentile_rule": "mid-rank percentile within the FUR mahalle that have a value (0–100); missing stays null",
        }


def register(app: Any, ctx: Any) -> None:
    data = RadialData(ctx.paper_intelligence)

    def wrap(result: dict[str, Any]) -> dict[str, Any]:
        return {**result, "provenance": ctx.provenance(
            method="Makale 01 mahalle göstergelerinin FUR içi yüzdelik sırası, kantil kademeleri ve ilçe özetleri (radyal görünüm)",
            engine="api.extensions.radial",
            inputs=["data/paper01/a01_fur_mahalle.parquet", "data/paper01/a09_table4_assignment_adequacy_by_mahalle.csv",
                    "data/paper01/a09c_everyday_2sfca_main.csv"],
            status="exploratory",
            assumptions=["Keşifsel teşhis görünümüdür; optimizasyon veya tez sonucu değildir.",
                         "Eksik değerler boş bırakılır (Veri yok); sıfırla doldurulmaz."],
        )}

    def guard(fn):
        try:
            return fn()
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Bilinmeyen anahtar: {exc.args[0]}") from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    def check_metric(metric: str) -> None:
        if metric not in METRIKLER["mahalle"]:
            raise HTTPException(status_code=422, detail=f"'{metric}' mahalle metriği tanımlı değil.")

    @app.get("/api/v1/ext/radial/meta")
    def radial_meta(request: Request) -> Any:
        return guard(lambda: ctx.etag_cache.respond(request, "ext-radial-meta", lambda: wrap(data.meta())))

    @app.get("/api/v1/ext/radial/hierarchy")
    def radial_hierarchy(request: Request, metric: str = Query("acil_yetersizlik"), k: int = Query(5, ge=3, le=7)) -> Any:
        check_metric(metric)
        return guard(lambda: ctx.etag_cache.respond(request, f"ext-radial-hier|{metric}|{k}", lambda: wrap(data.hierarchy(metric, k))))

    @app.get("/api/v1/ext/radial/districts")
    def radial_districts(request: Request, metric: str = Query("acil_yetersizlik")) -> Any:
        check_metric(metric)
        return guard(lambda: ctx.etag_cache.respond(
            request, f"ext-radial-dist|{metric}",
            lambda: wrap({"analysis": "paretiz_ext_radial_districts", "metric": data.metric_meta(metric), "districts": data.districts(metric)})))

    @app.get("/api/v1/ext/radial/profile/{unit_id:path}")
    def radial_profile(request: Request, unit_id: str) -> Any:
        return guard(lambda: ctx.etag_cache.respond(request, f"ext-radial-prof|{unit_id}", lambda: wrap(data.profile(unit_id))))

    @app.get("/api/v1/ext/radial/profiles")
    def radial_profiles(request: Request, ids: str = Query(..., min_length=1)) -> Any:
        wanted = [part.strip() for part in ids.split(",") if part.strip()]
        if not wanted or len(wanted) > MAX_PINS:
            raise HTTPException(status_code=422, detail=f"1–{MAX_PINS} mahalle kimliği gerekir.")
        return guard(lambda: ctx.etag_cache.respond(
            request, "ext-radial-profs|" + ",".join(wanted),
            lambda: wrap({"analysis": "paretiz_ext_radial_profiles", "profiles": [data.profile(u) for u in wanted]})))
