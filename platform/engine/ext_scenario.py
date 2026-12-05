"""Composite scenario ("Bileşik Senaryo"): several access interventions in ONE network evaluation.

Read-only and exploratory. Four building blocks that exist separately in the
platform are combined on the same pedestrian network and evaluated together:

a. a published portfolio's ``create`` candidates as new sources (published access
   points, :mod:`engine.ext_disrupt`),
b. up to five user-drawn new parks (perimeter sampling, snapping and validation
   of :mod:`engine.ext_whatif`),
c. up to five closed existing parks (their access points leave the source set),
d. network closures / slowdowns and the read-only hazard presets of
   :mod:`engine.ext_disrupt` (A06 N2, İBB debris flow / rockfall).

Before = the existing supply of the chosen mode on the intact graph (one
multi-source Dijkstra; it reproduces the published baseline, the check travels
with every result). After = all active blocks at once. Times beyond the 1800 s OD
cutoff are unknown ("Veri yok"), never zero.

Sequential contribution: the blocks are added one by one in the fixed order
a → b → c → d and each step's change is reported. The steps add up exactly to the
total, but a step's size depends on the order (labelled "sıralı katkı, sıraya
bağlıdır"). Nothing is optimised, ranked or recommended.

All distance, buffer and area computation is in EPSG:5253.
"""

from __future__ import annotations

import io
import math
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .ext_disrupt import (
    BUFFER_DEFAULT_M, BUFFER_RANGE_M, FACTOR_DEFAULT, FACTOR_RANGE, MAX_CLOSURE_AREA_M2, MAX_CLOSURE_PERIMETER_M, PRESETS,
    closures_fc, parse_closures,
)
from .ext_whatif import (
    BASE_SPEED_MPS, MAX_AREA_M2, MIN_AREA_M2, MODES, OD_CUTOFF_S, WhatIfInvalid, WhatIfUnavailable, _f, _num, _s, _transformer,
    check_site, geodesic_area_m2, parse_polygon, parse_thresholds, to_4326, to_5253,
)

MAX_NEW_PARKS = 5
MAX_CLOSED_PARKS = 5
MAX_PORTFOLIO_IDS = 2000
MAX_NODE_FEATURES = 6000
MAX_PORTFOLIO_SITES = 300
TOP_MAHALLE = 15
BLOCK_ORDER = ("portfolio", "new_parks", "closed_parks", "network")
EPS_S = 1e-6
USER_LIST_LABEL = {"tr": "kullanıcı listesi", "en": "user list"}
MODE_LABEL = {"daily": {"tr": "gündelik", "en": "everyday"}, "emergency": {"tr": "afet", "en": "emergency"}}
# Source connectors (portfolio access points and drawn parks) follow the published facility rule of
# ext_whatif / ext_disrupt in BOTH modes: connector length at the base walking speed (4.5 km/h). No N1
# (slope + debris) connector cost is published, so the emergency mode keeps the base-speed connector and
# says so in every result, the provenance and the PDF.
CONNECTOR_RULE = {
    "tr": "Kaynak bağlantısı (portföy erişim noktası, çizilen park) her iki kipte yayımlanmış tesis kuralıyla 4,5 km/sa taban hızındadır; "
          "afet kipinde yalnız ağ kenarları N1 maliyetini taşır, bağlantı için yayımlanmış bir N1 kuralı yoktur.",
    "en": "Source connectors (portfolio access points, drawn parks) use the published facility rule at the 4.5 km/h base speed in both modes; "
          "in the emergency mode only the network edges carry the N1 cost, as no published N1 connector rule exists.",
}


class ScenarioInvalid(WhatIfInvalid):
    """Invalid composite scenario (HTTP 422)."""


def _mode_word(mode: str, lang: str) -> str:
    return MODE_LABEL.get(mode, {}).get(lang, mode)


def cross_mode_message(run_mode: str, mode: str) -> dict[str, str]:
    """TR/EN 422 text for a portfolio whose run mode differs from the evaluated access mode."""
    return {"tr": f"Portföy {_mode_word(run_mode, 'tr')} kipindeki bir koşudan, değerlendirme ise {_mode_word(mode, 'tr')} kipinde. "
                  f"Kipler farklı: portföy bu kip için üretilmedi. Yine de görmek için allow_cross_mode=true gönderin.",
            "en": f"The portfolio comes from a {_mode_word(run_mode, 'en')} run but the evaluation is in the {_mode_word(mode, 'en')} mode. "
                  f"The modes differ: the portfolio was not produced for this mode. Send allow_cross_mode=true to view it anyway."}


def check_portfolio_mode(port: dict[str, Any] | None, mode: str, allow_cross_mode: bool) -> dict[str, Any] | None:
    """422 when a portfolio's run mode differs from ``mode`` (unless allowed); returns the visible warning when allowed."""
    if not port:
        return None
    rm = port.get("run_mode") or _run_mode(port.get("run_id"))
    if rm is None or rm == mode:
        return None
    if not allow_cross_mode:
        msg = cross_mode_message(rm, mode)
        raise ScenarioInvalid(f"{msg['tr']} / {msg['en']}")
    return {"code": "cross_mode", "run_mode": rm, "mode": mode,
            "tr": f"Uyarı: portföy {_mode_word(rm, 'tr')} koşusundan, değerlendirme {_mode_word(mode, 'tr')} kipinde (kullanıcı izin verdi). "
                  f"Sonuç kipler arası bir karşılaştırmadır.",
            "en": f"Warning: the portfolio comes from a {_mode_word(rm, 'en')} run, the evaluation is in the {_mode_word(mode, 'en')} mode "
                  f"(allowed by the user). The result is a cross-mode comparison."}


# ---------------------------------------------------------------- pure helpers

def summarize(before: np.ndarray, after: np.ndarray, d: np.ndarray, w: np.ndarray, thresholds: list[int]) -> dict[str, Any]:
    """Before/after comparison of node times (``inf`` = beyond the cutoff / unreachable).

    Per threshold: persons within reach before and after, newly reached and lost.
    Unreachable = no source within the cutoff. Mean Δt (signed, after − before,
    population weighted) uses only nodes whose two times are both known.
    """
    before = np.asarray(before, dtype=np.float64)
    after = np.asarray(after, dtype=np.float64)
    d = np.asarray(d, dtype=np.float64)
    wd = d * np.asarray(w, dtype=np.float64)
    fb, fa = np.isfinite(before), np.isfinite(after)
    both = fb & fa
    with np.errstate(invalid="ignore"):
        dt = np.where(both, after - before, 0.0)
    totals = []
    for thr in thresholds:
        b, a = before <= thr, after <= thr
        new, lost = a & ~b, b & ~a
        totals.append({
            "threshold_s": int(thr), "minutes": round(thr / 60, 2),
            "pop_before": float(d[b].sum()), "pop_after": float(d[a].sum()), "pop_delta": float(d[a].sum() - d[b].sum()),
            "pop_new": float(d[new].sum()), "wpop_new": float(wd[new].sum()),
            "pop_lost": float(d[lost].sum()), "wpop_lost": float(wd[lost].sum()),
        })
    improved = after < before - EPS_S
    worsened = after > before + EPS_S
    changed = improved | worsened
    pk = float(d[both].sum())
    ck = float(d[both & changed].sum())
    return {
        "totals": totals,
        "unreachable_before": float(d[~fb].sum()), "unreachable_after": float(d[~fa].sum()),
        "unreachable_delta": float(d[~fa].sum() - d[~fb].sum()),
        "newly_unreachable": float(d[fb & ~fa].sum()), "newly_reachable": float(d[~fb & fa].sum()),
        "improved_pop": float(d[improved].sum()), "worsened_pop": float(d[worsened].sum()),
        "improved_nodes": int(improved.sum()), "worsened_nodes": int(worsened.sum()),
        "mean_dt_all_s": float((dt * d).sum() / pk) if pk > 0 else None,
        "mean_dt_changed_s": float((dt * d)[both & changed].sum() / ck) if ck > 0 else None,
        "dt_known_pop": pk,
    }


def decompose(before: np.ndarray, steps: list[tuple[str, np.ndarray]], d: np.ndarray, thresholds: list[int]) -> dict[str, Any]:
    """Sequential contribution: each step's change against the previous cumulative state.

    ``steps`` are (block key, cumulative node times after that block). The step
    changes telescope, so they add up exactly to the total (last state − before).
    The size of a step depends on the order of the blocks.
    """
    d = np.asarray(d, dtype=np.float64)

    def state(times: np.ndarray) -> dict[str, float]:
        out = {str(t): float(d[times <= t].sum()) for t in thresholds}
        out["unreachable"] = float(d[~np.isfinite(times)].sum())
        return out

    prev = state(np.asarray(before, dtype=np.float64))
    first = dict(prev)
    rows = []
    for key, times in steps:
        cur = state(np.asarray(times, dtype=np.float64))
        rows.append({"block": key,
                     "within_delta": {str(t): cur[str(t)] - prev[str(t)] for t in thresholds},
                     "unreachable_delta": cur["unreachable"] - prev["unreachable"],
                     "within_after": {str(t): cur[str(t)] for t in thresholds}})
        prev = cur
    total = {"within_delta": {str(t): prev[str(t)] - first[str(t)] for t in thresholds},
             "unreachable_delta": prev["unreachable"] - first["unreachable"]}
    return {"order": [k for k, _ in steps], "steps": rows, "total": total, "order_dependent": True}


def _num_list(value: Any) -> bool:
    return isinstance(value, (list, tuple)) and len(value) == 2 and all(
        isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in value)


def parse_new_park(item: Any, study: Any | None) -> tuple[Any, str, dict[str, Any]]:
    """One new park → (geometry EPSG:5253, source, checks); same rules as :mod:`engine.ext_whatif`."""
    from shapely.geometry import Point

    if not isinstance(item, dict):
        raise ScenarioInvalid("Her yeni park {geometry} ya da {point, area_m2} nesnesi olmalı.")
    if item.get("geometry") is not None:
        g = to_5253(parse_polygon(item["geometry"]))
        source = "drawn"
    elif item.get("point") is not None:
        if not _num_list(item["point"]):
            raise ScenarioInvalid("point [boylam, enlem] olmalı.")
        lon, lat = float(item["point"][0]), float(item["point"][1])
        if not (-180 <= lon <= 180 and -90 <= lat <= 90):
            raise ScenarioInvalid("Koordinatlar EPSG:4326 boylam/enlem aralığında değil.")
        a = _f(item.get("area_m2"))
        if a is None or a <= 0:
            raise ScenarioInvalid("Nokta ile birlikte pozitif bir alan (m²) girin.")
        if a > MAX_AREA_M2 or a < MIN_AREA_M2:
            raise ScenarioInvalid(f"Alan {MIN_AREA_M2:.0f} m² ile {MAX_AREA_M2 / 1e6:.0f} km² arasında olmalı ({a:.0f} m²).")
        g = to_5253(Point(lon, lat)).buffer(math.sqrt(a / math.pi), quad_segs=16)
        source = "point_area"
    else:
        raise ScenarioInvalid("Yeni park için geometry ya da point + area_m2 gerekli.")
    return g, source, check_site(g, study)


def parse_network(spec: Any) -> dict[str, Any] | None:
    """Network block → validated parameters (closure geometries parsed), or None when absent/empty."""
    if spec is None:
        return None
    if not isinstance(spec, dict):
        raise ScenarioInvalid("network {closures, effect, factor, buffer_m, presets} nesnesi olmalı.")
    effect = str(spec.get("effect", "remove"))
    if effect not in ("remove", "slow"):
        raise ScenarioInvalid("network.effect remove ya da slow olmalı.")
    fac = FACTOR_DEFAULT if spec.get("factor") is None else _f(spec.get("factor"))
    if effect == "slow" and (fac is None or not FACTOR_RANGE[0] <= fac <= FACTOR_RANGE[1]):
        raise ScenarioInvalid(f"Yavaşlatma katsayısı {FACTOR_RANGE[0]}–{FACTOR_RANGE[1]} arasında olmalı.")
    buf = BUFFER_DEFAULT_M if spec.get("buffer_m") is None else _f(spec.get("buffer_m"))
    if buf is None or not BUFFER_RANGE_M[0] <= buf <= BUFFER_RANGE_M[1]:
        raise ScenarioInvalid(f"Çizgi tamponu {BUFFER_RANGE_M[0]:.0f}–{BUFFER_RANGE_M[1]:.0f} m arasında olmalı.")
    presets = spec.get("presets") or []
    if not isinstance(presets, list) or not all(isinstance(p, str) for p in presets):
        raise ScenarioInvalid("network.presets bir metin listesi olmalı.")
    presets = list(dict.fromkeys(presets))
    for p in presets:
        if p not in PRESETS:
            raise ScenarioInvalid(f"Bilinmeyen hazır katman: {p}")
    geoms, kinds = parse_closures(spec.get("closures"), buf, return_kinds=True)
    perim = float(sum(g.length for g in geoms))
    if perim > MAX_CLOSURE_PERIMETER_M:
        raise ScenarioInvalid(f"Kapatmaların toplam çevresi çok uzun: {perim / 1000:.1f} km (üst sınır {MAX_CLOSURE_PERIMETER_M / 1000:.0f} km).")
    if geoms:
        import shapely

        area = float(shapely.union_all(geoms).area)
        if area > MAX_CLOSURE_AREA_M2:
            raise ScenarioInvalid(f"Çizilen kapatmaların toplam alanı çok büyük: {area / 1e6:.2f} km² (üst sınır {MAX_CLOSURE_AREA_M2 / 1e6:.0f} km²).")
    if not geoms and not presets:
        return None
    return {"effect": effect, "factor": float(fac) if effect == "slow" else None, "buffer_m": float(buf), "presets": presets,
            "geoms": geoms, "kinds": kinds}


# ---------------------------------------------------------------- data adapter

class ScenarioData:
    """Composite evaluation over the shared graph core (ext_whatif) and sources/closures (ext_disrupt)."""

    def __init__(self, disrupt: Callable[[], Any]):
        self._disrupt = disrupt
        self._lock = threading.RLock()

    def dr(self) -> Any:
        return self._disrupt()

    def wi(self) -> Any:
        return self.dr().wi()

    def inputs(self, presets: list[str] | None = None) -> list[str]:
        return self.dr().inputs(presets)

    def status(self) -> dict[str, Any]:
        st = self.dr().status()
        return {"ready": bool(st["whatif"]["graph_ready"] and st["whatif"]["baseline_ready"] and st["sources_ready"]
                              and len(st["intact_ready"]) == len(MODES)),
                "intact_ready": st["intact_ready"], "warming": st["whatif"]["warming"], "error": st["whatif"]["error"]}

    def warm(self) -> None:
        wi = self.wi()
        wi.warm()

        def run() -> None:
            try:
                for mode in MODES:
                    self.dr().intact(mode)
                self.wi().context()
            except Exception:  # noqa: BLE001 - surfaced on the next request
                pass

        threading.Thread(target=run, name="ext-scenario-warm", daemon=True).start()

    # ------------------------------------------------------------ sources
    def _sources(self, fac_ids: list[str]) -> tuple[np.ndarray, np.ndarray]:
        ap = self.dr().access_points()
        codes = [ap["index"][f] for f in fac_ids if f in ap["index"]]
        if not codes:
            return np.array([], dtype=np.int64), np.array([], dtype=np.float64)
        sel = np.isin(ap["code"], np.asarray(codes, dtype=np.int64))
        return ap["node"][sel], ap["conn_s"][sel]

    def _times(self, graph: Any, nodes: list[np.ndarray], conns: list[np.ndarray], gix: np.ndarray) -> np.ndarray:
        nn = np.concatenate(nodes) if nodes else np.array([], dtype=np.int64)
        cc = np.concatenate(conns) if conns else np.array([], dtype=np.float64)
        dist = graph.times_from(nn, cc, OD_CUTOFF_S)
        return np.where(gix >= 0, dist[np.maximum(gix, 0)], np.inf)

    # ------------------------------------------------------------ evaluate
    def evaluate(self, *, mode: str = "daily", thresholds: Any = None, portfolio: dict[str, Any] | None = None,
                 new_parks: Any = None, closed_parks: Any = None, network: Any = None, with_features: bool = True,
                 allow_cross_mode: bool = False) -> dict[str, Any]:
        t0 = time.perf_counter()
        if mode not in MODES:
            raise ScenarioInvalid("mode daily ya da emergency olmalı.")
        warnings: list[dict[str, Any]] = []
        cross = check_portfolio_mode(portfolio, mode, bool(allow_cross_mode))  # 422 before any heavy load
        if cross:
            warnings.append(cross)
        thr = parse_thresholds(thresholds)
        # ---- cheap validation first (422 before any heavy load)
        if new_parks is None:
            new_parks = []
        if not isinstance(new_parks, list):
            raise ScenarioInvalid("new_parks bir liste olmalı.")
        if len(new_parks) > MAX_NEW_PARKS:
            raise ScenarioInvalid(f"En çok {MAX_NEW_PARKS} yeni park çizilebilir.")
        if closed_parks is None:
            closed_parks = []
        if not isinstance(closed_parks, list) or not all(isinstance(x, str) and x.strip() for x in closed_parks):
            raise ScenarioInvalid("closed_parks bir park kimliği listesi olmalı.")
        closed_parks = list(dict.fromkeys(x.strip() for x in closed_parks))
        if len(closed_parks) > MAX_CLOSED_PARKS:
            raise ScenarioInvalid(f"En çok {MAX_CLOSED_PARKS} park kapatılabilir.")
        port = portfolio or None
        cand_ids: list[str] = []
        if port is not None:
            ids = port.get("candidate_ids")
            if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                raise ScenarioInvalid("portfolio.candidate_ids bir metin listesi olmalı.")
            if len(ids) > MAX_PORTFOLIO_IDS:
                raise ScenarioInvalid(f"Portföy en çok {MAX_PORTFOLIO_IDS} aday içerebilir.")
            cand_ids = list(dict.fromkeys(i.strip().upper() for i in ids if i.strip()))
        net_spec = parse_network(network)
        wi = self.wi()
        study = wi.study()["area"]
        parks_in: list[tuple[Any, str, dict[str, Any]]] = [parse_new_park(p, study) for p in new_parks]
        if net_spec and net_spec["geoms"]:
            import shapely

            if not shapely.union_all(net_spec["geoms"]).intersects(study):
                raise ScenarioInvalid("Kapatmalar çalışma alanının (FUR mahalleleri) dışında.")

        # ---- data
        dr = self.dr()
        net = wi.base()
        graphs = wi.graphs()
        ctx = wi.context()
        intact = dr.intact(mode)
        gix = net["_whatif_gix"]
        d, w = net["d"], net["w"]
        before = intact["t"]
        timings = {"load_ms": round((time.perf_counter() - t0) * 1000, 1)}
        t1 = time.perf_counter()

        supply = list(intact["fac_ids"])
        blocks: dict[str, dict[str, Any]] = {}
        extra_nodes: list[np.ndarray] = []
        extra_conn: list[np.ndarray] = []

        # a. portfolio create candidates
        port_info = None
        port_sites: list[str] = []
        if port is not None:
            cand = ctx["cand"]
            types = dict(zip(cand["candidate_id"].astype(str), cand["candidate_type"].astype(str)))
            ap = dr.access_points()
            create = [c for c in cand_ids if types.get(c) == "create"]
            routed = [c for c in create if c in ap["index"]]
            port_sites = routed
            user_list = port.get("source") == "user_list" or not port.get("run_id")
            port_info = {"run_id": None if user_list else port.get("run_id"), "solution_id": None if user_list else port.get("solution_id"),
                         "source": "user_list" if user_list else "published",
                         "label_tr": USER_LIST_LABEL["tr"] if user_list else None, "label_en": USER_LIST_LABEL["en"] if user_list else None,
                         "candidates": len(cand_ids),
                         "create": len(create), "create_routed": len(routed), "create_unrouted": len(create) - len(routed),
                         "not_create": sum(1 for c in cand_ids if types.get(c) not in (None, "create")),
                         "unknown": sum(1 for c in cand_ids if c not in types),
                         "run_mode": None if user_list else (port.get("run_mode") or _run_mode(port.get("run_id"))),
                         "cross_mode": bool(cross)}
            if routed:
                n_, c_ = self._sources(routed)
                blocks["portfolio"] = {"nodes": n_, "conn": c_}

        # b. drawn new parks
        new_info = []
        new_geoms = []
        if parks_in:
            nodes_b, conn_b = [], []
            for i, (g, source, chk) in enumerate(parks_in):
                acc = wi.access(g, mode)
                if acc["flag"] == "no_network_within_500m":
                    raise ScenarioInvalid(f"Yeni park {i + 1}: 500 m yakınında yaya ağı düğümü yok; erişim hesaplanamaz.")
                nodes_b.append(acc["nodes"])
                conn_b.append(acc["connector_m"] / BASE_SPEED_MPS)
                g4326 = to_4326(g)
                c = to_4326(g.centroid)
                new_geoms.append(g4326)
                new_info.append({"i": i + 1, "source": source, "area_m2": float(g.area), "area_geodesic_m2": geodesic_area_m2(g4326),
                                 "inside_share": chk.get("inside_share"), "access_points": acc["points"],
                                 "distinct_nodes": acc["distinct_nodes"], "min_connector_m": acc["min_connector_m"],
                                 "flag": acc["flag"], "centroid": [round(c.x, 6), round(c.y, 6)]})
            blocks["new_parks"] = {"nodes": np.concatenate(nodes_b), "conn": np.concatenate(conn_b)}

        # c. closed existing parks
        closed_info = []
        closed_routed: set[str] = set()
        closed_geoms = []
        if closed_parks:
            ap_index = dr.access_points()["index"]
            for pid in closed_parks:
                row = wi._park_by_id(pid, mode)
                routed_id = _s(row["routed_id"])
                if routed_id is None or routed_id not in ap_index or routed_id not in supply:
                    raise ScenarioInvalid(f"{pid}: seçili kipin arzında yayımlanmış erişim noktası yok; kapatma hesaplanamaz.")
                closed_routed.add(routed_id)
                closed_geoms.append(to_4326(row.geometry.simplify(1.0)))
                closed_info.append({"park_id": str(row["facility_id"]), "routed_id": routed_id, "name": _s(row.get("name_src")),
                                    "type": _s(row.get("type_key")), "area_m2": _f(row.geometry.area)})
            blocks["closed_parks"] = {"routed": closed_routed}

        # d. network closures / presets
        net_info = None
        affected = None
        graph_d = None
        if net_spec:
            e = dr.edges()
            drawn = np.zeros(len(e["length"]), dtype=bool)
            if net_spec["geoms"]:
                drawn[dr.closure_edges(net_spec["geoms"], net_spec["kinds"], net_spec["buffer_m"])] = True
            pmask = np.zeros(len(e["length"]), dtype=bool)
            preset_counts = {}
            for p in net_spec["presets"]:
                m = dr.preset_mask(p)
                preset_counts[p] = int(m.sum())
                pmask |= m
            affected = drawn | pmask
            if not affected.any():
                raise ScenarioInvalid("Ağ kapatması hiçbir yaya ağı kenarına değmiyor; sokak üzerinde çizin.")
            remove = affected if net_spec["effect"] == "remove" else np.zeros_like(affected)
            slow = affected if net_spec["effect"] == "slow" else np.zeros_like(affected)
            graph_d = dr.disrupted_graph(mode, remove, slow, float(net_spec["factor"] or 1.0))
            net_info = {"effect": net_spec["effect"], "factor": net_spec["factor"], "buffer_m": net_spec["buffer_m"],
                        "presets": net_spec["presets"], "preset_edges": preset_counts, "closures_drawn": len(net_spec["geoms"]),
                        "edges_affected": int(affected.sum()), "edges_affected_km": round(float(e["length"][affected].sum()) / 1000, 3)}
            blocks["network"] = {}
        timings["prepare_ms"] = round((time.perf_counter() - t1) * 1000, 1)

        # ---- cumulative steps in the fixed order a → b → c → d
        t2 = time.perf_counter()
        steps: list[tuple[str, np.ndarray]] = []
        graph = graphs[mode]
        state_extra_n: list[np.ndarray] = []
        state_extra_c: list[np.ndarray] = []
        removed: set[str] = set()
        for key in BLOCK_ORDER:
            if key not in blocks:
                continue
            if key in ("portfolio", "new_parks"):
                state_extra_n.append(blocks[key]["nodes"])
                state_extra_c.append(blocks[key]["conn"])
            elif key == "closed_parks":
                removed = set(blocks[key]["routed"])
            elif key == "network":
                graph = graph_d
            sn, sc = self._sources([f for f in supply if f not in removed])
            steps.append((key, self._times(graph, [sn, *state_extra_n], [sc, *state_extra_c], gix)))
        after = steps[-1][1] if steps else before
        timings["dijkstra_ms"] = round((time.perf_counter() - t2) * 1000, 1)

        t3 = time.perf_counter()
        res = summarize(before, after, d, w, thr)
        dec = decompose(before, steps, d, thr)
        changed = (after < before - EPS_S) | (after > before + EPS_S) | (np.isfinite(after) != np.isfinite(before))
        mahalle = self._mahalle(before, after, changed, net, thr)
        out: dict[str, Any] = {
            "mode": mode, "network": MODES[mode][1], "thresholds_s": thr, "cutoff_s": OD_CUTOFF_S,
            "blocks_active": [k for k in BLOCK_ORDER if k in blocks], "block_order": list(BLOCK_ORDER),
            "portfolio": port_info, "new_parks": new_info, "closed_parks": closed_info, "network_block": net_info,
            **res, "decomposition": dec,
            "mahalle_affected": len(mahalle), "mahalle_top": mahalle[:TOP_MAHALLE],
            "intact_check": intact["check"], "baseline_identical": bool(not steps),
            "pop_total": float(d.sum()), "changed_nodes": int(changed.sum()),
            "warnings": warnings, "connector_rule": dict(CONNECTOR_RULE),
        }
        if with_features:
            out["nodes"], out["nodes_truncated"] = self._nodes_fc(before, after, changed, net)
            out["new_parks_fc"] = _fc([(g, {"i": i + 1}) for i, g in enumerate(new_geoms)])
            out["closed_parks_fc"] = _fc([(g, {"id": c["park_id"], "name": c["name"]}) for g, c in zip(closed_geoms, closed_info)])
            out["portfolio_fc"], out["portfolio_fc_truncated"] = self._portfolio_fc(port_sites)
            if net_spec:
                out["closures"] = closures_fc(net_spec["geoms"])
                out["edges_fc"], out["edges_truncated"] = dr._edges_fc(affected)
                out["preset_fc"] = [fc for fc in (dr.preset_fc(p) for p in net_spec["presets"]) if fc]
            else:
                out["closures"] = {"type": "FeatureCollection", "features": []}
                out["edges_fc"], out["edges_truncated"], out["preset_fc"] = {"type": "FeatureCollection", "features": []}, False, []
            out["bbox"] = self._bbox(out, changed, net)
        timings["aggregate_ms"] = round((time.perf_counter() - t3) * 1000, 1)
        timings["total_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        out["timings"] = timings
        out["elapsed_ms"] = timings["total_ms"]
        return out

    # ------------------------------------------------------------ outputs
    def _mahalle(self, before: np.ndarray, after: np.ndarray, changed: np.ndarray, net: dict[str, Any], thr: list[int]) -> list[dict[str, Any]]:
        from . import placenames

        uc = net["unit_codes"]
        nunits = len(net["units"])
        d = net["d"]
        pop_u = np.bincount(uc, weights=d, minlength=nunits)
        ch_u = np.bincount(uc, weights=d * changed, minlength=nunits)
        imp_u = np.bincount(uc, weights=d * (after < before - EPS_S), minlength=nunits)
        wor_u = np.bincount(uc, weights=d * (after > before + EPS_S), minlength=nunits)
        both = changed & np.isfinite(before) & np.isfinite(after)
        with np.errstate(invalid="ignore"):
            dt = np.where(both, after - before, 0.0)
        dk_u = np.bincount(uc, weights=d * both, minlength=nunits)
        dt_u = np.bincount(uc, weights=d * dt, minlength=nunits)
        un_u = np.bincount(uc, weights=d * (np.isfinite(before) & ~np.isfinite(after)), minlength=nunits)
        per_thr = [np.bincount(uc, weights=d * (after <= t), minlength=nunits) - np.bincount(uc, weights=d * (before <= t), minlength=nunits)
                   for t in thr]
        units = self.wi().study()["units"]
        rows = []
        for i in np.nonzero(ch_u > 0)[0]:
            uid = net["units"][i]
            info = units.get(uid, {})
            rows.append({
                "unit_id": uid, "ilce": placenames.district_name(info.get("ilce")) or info.get("ilce"),
                "mahalle": placenames.mahalle_name(uid, info.get("mahalle"), info.get("ilce")) or info.get("mahalle"),
                "lon": info.get("lon"), "lat": info.get("lat"),
                "pop": float(pop_u[i]), "affected_pop": float(ch_u[i]), "improved_pop": float(imp_u[i]), "worsened_pop": float(wor_u[i]),
                "newly_unreachable": float(un_u[i]),
                "mean_dt_s": float(dt_u[i] / dk_u[i]) if dk_u[i] > 0 else None,
                "delta_within": {str(t): float(per_thr[k][i]) for k, t in enumerate(thr)},
                "share_affected": float(ch_u[i] / pop_u[i]) if pop_u[i] > 0 else None,
            })
        rows.sort(key=lambda r: (-r["affected_pop"], r["unit_id"]))
        return rows

    def _nodes_fc(self, before: np.ndarray, after: np.ndarray, changed: np.ndarray, net: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        idx = np.nonzero(changed)[0]
        with np.errstate(invalid="ignore"):
            key = np.where(np.isfinite(after[idx]) & np.isfinite(before[idx]), np.abs(after[idx] - before[idx]), 1e9)
        trunc = len(idx) > MAX_NODE_FEATURES
        if trunc:
            idx = idx[np.argsort(-key, kind="stable")[:MAX_NODE_FEATURES]]
        feats = []
        if len(idx):
            xs, ys = _transformer(5253, 4326).transform(net["xy"][idx, 0], net["xy"][idx, 1])
            for k, i in enumerate(idx):
                b, a = before[i], after[i]
                fb, fa = math.isfinite(b), math.isfinite(a)
                feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(float(xs[k]), 6), round(float(ys[k]), 6)]},
                              "properties": {"d": round(float(net["d"][i]), 2), "base_s": round(float(b), 1) if fb else None,
                                             "after_s": round(float(a), 1) if fa else None,
                                             "dt_s": round(float(a - b), 1) if (fa and fb) else None,
                                             "state": "lost" if (fb and not fa) else "gained" if (fa and not fb) else "changed"}})
        return {"type": "FeatureCollection", "features": feats}, bool(trunc)

    def _portfolio_fc(self, ids: list[str]) -> tuple[dict[str, Any], bool]:
        if not ids:
            return {"type": "FeatureCollection", "features": []}, False
        cand = self.wi().context()["cand"]
        sub = cand[cand["candidate_id"].astype(str).isin(ids)]
        trunc = len(sub) > MAX_PORTFOLIO_SITES
        sub = sub.iloc[:MAX_PORTFOLIO_SITES]
        return _fc([(to_4326(g.simplify(2.0)), {"id": str(cid), "area_m2": _f(a)})
                    for g, cid, a in zip(sub.geometry, sub["candidate_id"], sub["area_m2"])]), bool(trunc)

    def _bbox(self, out: dict[str, Any], changed: np.ndarray, net: dict[str, Any]) -> list[float] | None:
        xs: list[float] = []
        ys: list[float] = []
        for key in ("new_parks_fc", "closed_parks_fc", "closures"):
            for f in (out.get(key) or {}).get("features") or []:
                _collect(f["geometry"]["coordinates"], xs, ys)
        if changed.any():
            xy = net["xy"][changed]
            lo = _transformer(5253, 4326).transform(float(xy[:, 0].min()), float(xy[:, 1].min()))
            hi = _transformer(5253, 4326).transform(float(xy[:, 0].max()), float(xy[:, 1].max()))
            xs += [lo[0], hi[0]]
            ys += [lo[1], hi[1]]
        if not xs:
            return None
        return [round(min(xs), 6), round(min(ys), 6), round(max(xs), 6), round(max(ys), 6)]


def _collect(coords: Any, xs: list[float], ys: list[float]) -> None:
    if isinstance(coords, (list, tuple)) and coords and isinstance(coords[0], (int, float)):
        xs.append(float(coords[0]))
        ys.append(float(coords[1]))
        return
    for c in coords or []:
        _collect(c, xs, ys)


def _fc(items: list[tuple[Any, dict[str, Any]]]) -> dict[str, Any]:
    from shapely.geometry import mapping

    return {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": mapping(g), "properties": p} for g, p in items]}


def _run_mode(run_id: Any) -> str | None:
    low = str(run_id or "").lower()
    return "emergency" if "afet" in low else "daily" if ("gundelik" in low or "daily" in low) else None


# ---------------------------------------------------------------- PDF

PDF = {
    "tr": {
        "title": "Bileşik Senaryo: Erişim Etkisi", "badge": "Keşifsel · tez sonucu değil",
        "mode.daily": "Gündelik park erişimi (N0, 4,5 km/sa)", "mode.emergency": "Afet toplanma (N1, eğim + enkaz yavaşlaması)",
        "mode": "Kip", "date": "Tarih",
        "block.portfolio": "a · Portföy (oluştur adayları)", "block.new_parks": "b · Çizilen yeni parklar",
        "block.closed_parks": "c · Kapatılan parklar", "block.network": "d · Ağ kapatma / yavaşlatma",
        "blocks": "Etkin bloklar: {b}", "none": "yok",
        "port": "Portföy: koşu {run} ({rm}) · çözüm {sol} · {n} oluştur adayı kaynak olarak eklendi",
        "port.user": "Portföy: kullanıcı listesi · {n} oluştur adayı kaynak olarak eklendi",
        "rm.daily": "gündelik", "rm.emergency": "afet", "rm.none": "kip bilinmiyor",
        "new": "Yeni park: {n} (toplam {a} m²)", "closed": "Kapatılan park: {n}",
        "net": "Ağ: {k} kenar ({km} km) {e}", "effect.remove": "kaldırıldı", "effect.slow": "×{f} yavaşlatıldı",
        "check": "Bozulmamış ağ denetimi: yayımlanmış tabanla en büyük fark {v} sn ({n} düğüm)",
        "unreach": "30 dk içinde hiçbir kaynağa ulaşamayan: önce {b} · sonra {a} kişi",
        "dt": "Ortalama Δt (bilinen süreler): {v} sn",
        "h.kpi": "Eşik bazında erişim", "h.dec": "Sıralı katkı (a → b → c → d; sıraya bağlıdır)", "h.mahalle": "En çok etkilenen mahalleler",
        "h.assume": "Varsayımlar ve köken",
        "col.thr": "Eşik", "col.before": "Erişen (önce)", "col.after": "Erişen (sonra)", "col.new": "Yeni erişen", "col.lost": "Erişimi kaybeden",
        "col.block": "Blok", "col.unr": "Erişilemez Δ", "col.total": "Toplam",
        "col.mah": "İlçe · mahalle", "col.aff": "Etkilenen kişi", "col.dt": "Ort. Δt (sn)", "col.dw": "Eşik içi Δ ({m} dk)",
        "min": "{m} dk", "no_mahalle": "Etkilenen mahalle yok.",
        "map.title": "EPSG:5253 · TUREF/TM27", "map.north": "K", "map.nodes": "Süresi değişen talep düğümü (Δt, sn; − kısalma)",
        "map.new": "Çizilen yeni park", "map.closed": "Kapatılan park", "map.port": "Portföy oluştur adayı", "map.edges": "Kapatılan / yavaşlatılan kenar",
        "map.lost": "Erişilemez hâle gelen",
        "a1": "Ağ: A06 yaya ağı, yönsüz, paralel kenarlarda en ucuz kenar (D04 kuralı); N0 = uzunluk / 4,5 km/sa, N1 = cost_s_N1_degraded.",
        "a2": "Önce = seçili kipin mevcut arzı, bozulmamış ağda tek çok kaynaklı Dijkstra (1800 s kesim); sonuç yayımlanmış tabanı yeniden üretir. Sonra = tüm etkin bloklar birlikte, tek değerlendirmede.",
        "a3": "Bloklar: portföyün oluştur adayları yayımlanmış erişim noktalarıyla, çizilen parklar 50 m çevre örneklemesiyle kaynak olur; kapatılan parkların erişim noktaları çıkarılır; ağ kapatmaları Ağ Kesintisi aracının kuralıyla uygulanır.",
        "a4": "Sıralı katkı: bloklar a → b → c → d sırasıyla tek tek eklenir; adımlar toplamı tam verir ama bir adımın büyüklüğü sıraya bağlıdır.",
        "a5": "Nüfus = ağ düğümüne aktarılmış bina nüfusu (d_n). Kesim ötesi süreler bilinmez (Veri yok), sıfırla doldurulmaz. Kapasite, atama ve U/C/R/Q yeniden hesaplanmaz.",
        "a6": CONNECTOR_RULE["tr"],
        "prov": "Kaynaklar: {inputs}", "gen": "Üretildi: {ts} · PARETİZ · salt okunur", "nd": "Veri yok",
    },
    "en": {
        "title": "Composite Scenario: Access Impact", "badge": "Exploratory · not a thesis result",
        "mode.daily": "Everyday park access (N0, 4.5 km/h)", "mode.emergency": "Emergency assembly (N1, slope + debris slowdown)",
        "mode": "Mode", "date": "Date",
        "block.portfolio": "a · Portfolio (create candidates)", "block.new_parks": "b · Drawn new parks",
        "block.closed_parks": "c · Closed parks", "block.network": "d · Network closure / slowdown",
        "blocks": "Active blocks: {b}", "none": "none",
        "port": "Portfolio: run {run} ({rm}) · solution {sol} · {n} create candidates added as sources",
        "port.user": "Portfolio: user list · {n} create candidates added as sources",
        "rm.daily": "everyday", "rm.emergency": "emergency", "rm.none": "mode unknown",
        "new": "New parks: {n} (total {a} m²)", "closed": "Closed parks: {n}",
        "net": "Network: {k} edges ({km} km) {e}", "effect.remove": "removed", "effect.slow": "slowed ×{f}",
        "check": "Intact-network check: largest difference to the published baseline {v} s ({n} nodes)",
        "unreach": "Persons with no source within 30 min: before {b} · after {a}",
        "dt": "Mean Δt (known times): {v} s",
        "h.kpi": "Access by threshold", "h.dec": "Sequential contribution (a → b → c → d; order dependent)", "h.mahalle": "Most affected neighbourhoods",
        "h.assume": "Assumptions and provenance",
        "col.thr": "Threshold", "col.before": "Within (before)", "col.after": "Within (after)", "col.new": "Newly reached", "col.lost": "Losing access",
        "col.block": "Block", "col.unr": "Unreachable Δ", "col.total": "Total",
        "col.mah": "District · neighbourhood", "col.aff": "Affected persons", "col.dt": "Mean Δt (s)", "col.dw": "Δ within ({m} min)",
        "min": "{m} min", "no_mahalle": "No neighbourhood affected.",
        "map.title": "EPSG:5253 · TUREF/TM27", "map.north": "N", "map.nodes": "Demand node with a changed time (Δt, s; − shorter)",
        "map.new": "Drawn new park", "map.closed": "Closed park", "map.port": "Portfolio create candidate", "map.edges": "Closed / slowed edge",
        "map.lost": "Now unreachable",
        "a1": "Network: A06 pedestrian network, undirected, cheapest of parallel edges (D04 rule); N0 = length / 4.5 km/h, N1 = cost_s_N1_degraded.",
        "a2": "Before = the mode's existing supply, one multi-source Dijkstra on the intact network (1800 s cutoff); it reproduces the published baseline. After = all active blocks together, in one evaluation.",
        "a3": "Blocks: the portfolio's create candidates join as sources with their published access points, drawn parks with 50 m perimeter sampling; closed parks lose their access points; network closures follow the Network Disruption rule.",
        "a4": "Sequential contribution: blocks are added one at a time in the order a → b → c → d; the steps add up to the total, but a step's size depends on the order.",
        "a5": "Population = building population snapped to network nodes (d_n). Times beyond the cutoff are unknown (No data), never zero-filled. Capacity, allocation and U/C/R/Q are not recomputed.",
        "a6": CONNECTOR_RULE["en"],
        "prov": "Sources: {inputs}", "gen": "Generated: {ts} · PARETİZ · read-only", "nd": "No data",
    },
}


def _map_png(result: dict[str, Any], mahalle: Any, lang: str) -> io.BytesIO:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import TwoSlopeNorm
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from shapely.geometry import box, shape

    L = PDF[lang]
    tr = _transformer(4326, 5253)
    fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=160)
    ax.set_facecolor("#f7f3ec")
    bb = result.get("bbox")
    if bb:
        x0, y0 = tr.transform(bb[0], bb[1])
        x1, y1 = tr.transform(bb[2], bb[3])
    else:
        x0, y0, x1, y1 = 500000, 4250000, 510000, 4260000
    pad = max(x1 - x0, y1 - y0) * 0.06 + 150
    x0, x1, y0, y1 = x0 - pad, x1 + pad, y0 - pad, y1 + pad
    ratio = 1.6
    w_, h_ = x1 - x0, y1 - y0
    if w_ / h_ < ratio:
        ex = (h_ * ratio - w_) / 2
        x0, x1 = x0 - ex, x1 + ex
    else:
        ex = (w_ / ratio - h_) / 2
        y0, y1 = y0 - ex, y1 + ex
    if mahalle is not None:
        sub = mahalle[mahalle.intersects(box(x0, y0, x1, y1))]
        if len(sub):
            sub.plot(ax=ax, facecolor="none", edgecolor="#cbbfae", linewidth=0.35, zorder=1)

    def polys(fc: dict[str, Any] | None, face: str, edge: str, alpha: float, z: int, dashed: bool = False) -> None:
        for f in (fc or {}).get("features") or []:
            g = to_5253(shape(f["geometry"]))
            for part in (g.geoms if hasattr(g, "geoms") else [g]):
                if part.geom_type == "Polygon":
                    xx, yy = part.exterior.xy
                    ax.fill(xx, yy, facecolor=face, alpha=alpha, zorder=z)
                    ax.plot(xx, yy, color=edge, linewidth=0.8, linestyle="--" if dashed else "-", zorder=z + 1)

    polys(result.get("closures"), "#c96e52", "#8c2d04", 0.18, 2)
    for f in (result.get("edges_fc") or {}).get("features") or []:
        c = np.asarray(f["geometry"]["coordinates"])
        xx, yy = tr.transform(c[:, 0], c[:, 1])
        ax.plot(xx, yy, color="#b2182b", linewidth=0.9, zorder=3)
    polys(result.get("portfolio_fc"), "#7a4fb0", "#5b3a86", 0.25, 4, dashed=True)
    feats = (result.get("nodes") or {}).get("features") or []
    if feats:
        lon = np.array([f["geometry"]["coordinates"][0] for f in feats])
        lat = np.array([f["geometry"]["coordinates"][1] for f in feats])
        xs, ys = tr.transform(lon, lat)
        dt = np.array([f["properties"]["dt_s"] if f["properties"]["dt_s"] is not None else np.nan for f in feats], dtype=float)
        size = np.clip(np.array([f["properties"]["d"] for f in feats], dtype=float), 1, 400) ** 0.5 * 1.2 + 2
        lost = np.array([f["properties"]["state"] == "lost" for f in feats])
        if lost.any():
            ax.scatter(xs[lost], ys[lost], s=size[lost], marker="x", color="#2d2925", linewidth=0.7, zorder=6)
        ok = np.isfinite(dt)
        if ok.any():
            lim = max(30.0, float(np.nanpercentile(np.abs(dt[ok]), 95)))
            sc = ax.scatter(xs[ok], ys[ok], c=dt[ok], s=size[ok], cmap="RdBu_r", norm=TwoSlopeNorm(vcenter=0.0, vmin=-lim, vmax=lim),
                            edgecolor="#2d2925", linewidth=0.2, zorder=5)
            cb = fig.colorbar(sc, ax=ax, fraction=0.03, pad=0.01)
            cb.ax.tick_params(labelsize=6)
            cb.set_label(L["map.nodes"], fontsize=6.2)
    polys(result.get("new_parks_fc"), "#14756a", "#0b4f47", 0.4, 7)
    polys(result.get("closed_parks_fc"), "#6f665c", "#2d2925", 0.4, 7)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_color("#e3d7c6")
    span = x1 - x0
    nice = next((v for v in (50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000) if v >= span / 6), 20000)
    sx, sy = x0 + span * 0.04, y0 + (y1 - y0) * 0.05
    ax.plot([sx, sx + nice], [sy, sy], color="#2d2925", linewidth=2.2, solid_capstyle="butt", zorder=8)
    ax.text(sx + nice / 2, sy + (y1 - y0) * 0.015, _num(nice, 0, lang) + " m", ha="center", va="bottom", fontsize=7, color="#2d2925", zorder=8)
    ax.annotate(L["map.north"], xy=(0.96, 0.95), xytext=(0.96, 0.81), xycoords="axes fraction", ha="center", fontsize=8, fontweight="bold",
                arrowprops={"arrowstyle": "-|>", "color": "#2d2925", "lw": 1.2})
    handles = []
    if (result.get("new_parks_fc") or {}).get("features"):
        handles.append(Patch(facecolor="#14756a", alpha=0.5, edgecolor="#0b4f47", label=L["map.new"]))
    if (result.get("closed_parks_fc") or {}).get("features"):
        handles.append(Patch(facecolor="#6f665c", alpha=0.5, edgecolor="#2d2925", label=L["map.closed"]))
    if (result.get("portfolio_fc") or {}).get("features"):
        handles.append(Patch(facecolor="#7a4fb0", alpha=0.35, edgecolor="#5b3a86", label=L["map.port"]))
    if (result.get("edges_fc") or {}).get("features"):
        handles.append(Line2D([], [], color="#b2182b", label=L["map.edges"]))
    handles.append(Line2D([], [], marker="x", linestyle="", color="#2d2925", label=L["map.lost"]))
    ax.legend(handles=handles, loc="lower right", fontsize=6.2, frameon=True, facecolor="white", edgecolor="#e3d7c6")
    ax.set_title(L["map.title"], fontsize=7, color="#6f665c", loc="left")
    buf = io.BytesIO()
    fig.tight_layout(pad=0.3)
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def build_report(result: dict[str, Any], inputs: list[str], lang: str = "tr", mahalle: Any = None) -> bytes:
    """One-page A4 PDF (ReportLab, DejaVu font as in :mod:`engine.scorecard`)."""
    from xml.sax.saxutils import escape as xe

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Image, KeepInFrame, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from .scorecard import INK, MUTED, TEAL, TERRA, _fonts, _table_style

    lang = "en" if str(lang).lower().startswith("en") else "tr"
    L = PDF[lang]
    body, bold = _fonts()
    st = {
        "title": ParagraphStyle("t", fontName=bold, fontSize=15, leading=18, textColor=INK),
        "sub": ParagraphStyle("s", fontName=body, fontSize=8, leading=10.5, textColor=MUTED),
        "h": ParagraphStyle("h", fontName=bold, fontSize=9.5, leading=12, textColor=TEAL, spaceBefore=4, spaceAfter=2),
        "p": ParagraphStyle("p", fontName=body, fontSize=7.4, leading=9.6, textColor=INK),
        "small": ParagraphStyle("sm", fontName=body, fontSize=6.3, leading=8.1, textColor=INK),
        "badge": ParagraphStyle("b", fontName=bold, fontSize=8.5, leading=11, textColor=colors.white),
        "head": ParagraphStyle("hc", fontName=bold, fontSize=6.7, leading=8, textColor=INK),
    }
    hd = lambda cells: [Paragraph(xe(c), st["head"]) for c in cells]  # noqa: E731
    n = lambda v, dg=0: _num(v, dg, lang)  # noqa: E731
    now = datetime.now(timezone.utc).astimezone()
    story: list[Any] = [Paragraph(xe(L["title"]), st["title"]),
                        Paragraph(xe(f"{L['mode']}: {L['mode.' + result['mode']]} · {L['date']}: "
                                     f"{now.strftime('%d.%m.%Y %H:%M' if lang == 'tr' else '%Y-%m-%d %H:%M')}"), st["sub"])]
    badge = Table([[Paragraph(xe(L["badge"]), st["badge"])]], colWidths=[182 * mm])
    badge.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TERRA), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    story += [Spacer(1, 3), badge, Spacer(1, 3), Image(_map_png(result, mahalle, lang), width=182 * mm, height=100 * mm)]
    active = result.get("blocks_active") or []
    facts = [L["blocks"].format(b=", ".join(L["block." + b] for b in active) if active else L["none"])]
    port = result.get("portfolio")
    if port:
        if port.get("source") == "user_list" or not port.get("run_id"):
            facts.append(L["port.user"].format(n=port["create_routed"]))
        else:
            facts.append(L["port"].format(run=port.get("run_id") or "—", rm=L.get("rm." + str(port.get("run_mode")), L["rm.none"]),
                                          sol=port.get("solution_id") or "—", n=port["create_routed"]))
    if result.get("new_parks"):
        facts.append(L["new"].format(n=len(result["new_parks"]), a=n(sum(p["area_m2"] for p in result["new_parks"]))))
    if result.get("closed_parks"):
        facts.append(L["closed"].format(n=len(result["closed_parks"])))
    nb = result.get("network_block")
    if nb:
        eff = L["effect." + nb["effect"]].format(f=n(nb.get("factor"), 1))
        facts.append(L["net"].format(k=n(nb["edges_affected"]), km=n(nb["edges_affected_km"], 2), e=eff))
    facts.append(L["unreach"].format(b=n(result["unreachable_before"]), a=n(result["unreachable_after"])))
    facts.append(L["dt"].format(v=n(result.get("mean_dt_all_s"), 1)))
    chk = result.get("intact_check") or {}
    facts.append(L["check"].format(v=n(chk.get("max_abs_diff_s"), 4), n=n(chk.get("nodes_compared"))))
    story.append(Paragraph(xe(" · ".join(facts)), st["p"]))
    for wmsg in result.get("warnings") or []:
        story.append(Paragraph("<b>" + xe(str(wmsg.get(lang) or wmsg.get("tr") or "")) + "</b>", st["p"]))
    story.append(Paragraph(xe(L["h.kpi"]), st["h"]))
    rows = [hd([L["col.thr"], L["col.before"], L["col.after"], L["col.new"], L["col.lost"]])]
    for t in result["totals"]:
        rows.append([L["min"].format(m=n(t["minutes"])), n(t["pop_before"]), n(t["pop_after"]), n(t["pop_new"]), n(t["pop_lost"])])
    kt = Table(rows, colWidths=[26 * mm, 39 * mm, 39 * mm, 39 * mm, 39 * mm])
    kt.setStyle(_table_style(body, bold, size=7, pad=1.4))
    story.append(kt)
    dec = result.get("decomposition") or {}
    if dec.get("steps"):
        thrs = [str(t) for t in result["thresholds_s"]]
        story.append(Paragraph(xe(L["h.dec"]), st["h"]))
        drows = [hd([L["col.block"]] + [L["min"].format(m=n(int(t) / 60)) for t in thrs] + [L["col.unr"]])]
        for s in dec["steps"]:
            drows.append([L["block." + s["block"]]] + [n(s["within_delta"][t]) for t in thrs] + [n(s["unreachable_delta"])])
        drows.append([L["col.total"]] + [n(dec["total"]["within_delta"][t]) for t in thrs] + [n(dec["total"]["unreachable_delta"])])
        wcol = 120 * mm / (len(thrs) + 1)
        dt_ = Table(drows, colWidths=[62 * mm] + [wcol] * (len(thrs) + 1))
        dt_.setStyle(_table_style(body, bold, size=6.8, pad=1.2))
        story.append(dt_)
    story.append(Paragraph(xe(L["h.mahalle"]), st["h"]))
    top = (result.get("mahalle_top") or [])[:8]
    if top:
        thr_mid = result["thresholds_s"][min(1, len(result["thresholds_s"]) - 1)]
        mrows = [hd([L["col.mah"], L["col.aff"], L["col.dt"], L["col.dw"].format(m=n(thr_mid / 60))])]
        for m in top:
            place = " · ".join(x for x in (m.get("ilce"), m.get("mahalle")) if x) or m["unit_id"]
            mrows.append([Paragraph(xe(place), st["small"]), n(m["affected_pop"]), n(m.get("mean_dt_s"), 1), n(m["delta_within"].get(str(thr_mid)))])
        mt = Table(mrows, colWidths=[80 * mm, 34 * mm, 30 * mm, 38 * mm])
        mt.setStyle(_table_style(body, bold, size=6.6, pad=1.1))
        story.append(mt)
    else:
        story.append(Paragraph(xe(L["no_mahalle"]), st["p"]))
    story.append(Paragraph(xe(L["h.assume"]), st["h"]))
    for key in ("a1", "a2", "a3", "a4", "a5", "a6"):
        story.append(Paragraph("• " + xe(L[key]), st["small"]))
    story.append(Paragraph(xe(L["prov"].format(inputs=", ".join(Path(i.split(" · ")[0]).name for i in inputs))), st["small"]))
    story.append(Paragraph(xe(L["gen"].format(ts=datetime.now(timezone.utc).isoformat(timespec="seconds")) + " · " + L["badge"]), st["small"]))
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=L["title"], author="PARETİZ", lang="en-GB" if lang == "en" else "tr-TR")
    doc.build([KeepInFrame(doc.width - 6, doc.height - 6, story, mode="shrink")])
    return buffer.getvalue()


__all__ = ["ScenarioData", "ScenarioInvalid", "WhatIfUnavailable", "summarize", "decompose", "parse_network", "parse_new_park",
           "build_report", "check_portfolio_mode", "cross_mode_message", "BLOCK_ORDER", "MAX_NEW_PARKS", "MAX_CLOSED_PARKS",
           "CONNECTOR_RULE", "USER_LIST_LABEL"]
