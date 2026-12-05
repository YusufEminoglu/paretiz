"""Çevrimdışı Pano / Offline Dashboard (``engine.ext_offline``).

Builds one self-contained HTML file for 1–3 published portfolios of one run. The
file needs no network: the vendored MapLibre GL JS 4.7.1 (JS + CSS) and ECharts
5.4.3 are inlined, and the map style has no tiles, glyphs or sprites. It draws a
background, FUR mahalle polygons, district outlines, existing parks and the
portfolios' candidates from inline GeoJSON (simplified in EPSG:5253, shown in
EPSG:4326). Candidate popups carry id, type, Turkish ilçe/mahalle names
(:mod:`engine.placenames`), area, the front selection share and the robustness
class (:mod:`engine.ext_robust`). A table and an ECharts scatter compare the
portfolios with the front; the equity before/after summary comes from
:mod:`engine.ext_equity` when the portfolio's allocation is published. Missing
values stay "Veri yok". Nothing is ranked or recommended.
"""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

KEYS = ("U", "C", "R", "Q")
MAX_PORTFOLIOS = 3
MAX_BYTES = 15 * 1024 * 1024
SIMPLIFY_M = {"mahalle": 12.0, "district": 25.0, "park": 4.0, "candidate": 1.0}
DIGITS = 5
SOLUTION_RE = re.compile(r"^S\d{1,6}$")
VENDOR = {
    "maplibre_js": "static/vendor/maplibre-gl-4.7.1/maplibre-gl.js",
    "maplibre_css": "static/vendor/maplibre-gl-4.7.1/maplibre-gl.css",
    "echarts_js": "static/vendor/echarts-5.4.3/echarts.min.js",
}
MAHALLE_SOURCE = "data/paper01/a01_fur_mahalle.parquet"
CLAIM_TR = ("Bu pano yayımlanmış koşu dosyalarından derlenmiş keşifsel bir görünümdür; portföyler sıralanmaz, hiçbiri öncelikli "
            "ya da önerilen değildir ve seçim karar vericiye aittir. Maliyet bağıl bir vekildir; hakkaniyet özeti yalnız tahsisi "
            "yayımlanmış çözümler için verilir.")
CLAIM_EN = ("This dashboard is an exploratory view compiled from published run files; portfolios are not ranked, none is "
            "prioritised or recommended, and the choice rests with the decision-maker. Cost is a relative proxy; the equity "
            "summary is given only for solutions whose allocation is published.")


class OfflineNotFound(LookupError):
    """Unknown run or solution (HTTP 404)."""


class OfflineInvalid(ValueError):
    """Bad request (HTTP 422)."""


class OfflineTooLarge(ValueError):
    """The file would exceed the size cap (HTTP 413)."""


def parse_solutions(raw: Any) -> list[str]:
    if raw is None or not str(raw).strip():
        raise OfflineInvalid("solutions gerekli (S0001,S0002 biçiminde 1–3 çözüm).")
    out: list[str] = []
    for part in str(raw).split(","):
        sid = part.strip().upper()
        if not sid:
            continue
        if not SOLUTION_RE.match(sid):
            raise OfflineInvalid(f"Geçersiz çözüm kimliği: {sid[:20]}")
        if sid not in out:
            out.append(sid)
    if not 1 <= len(out) <= MAX_PORTFOLIOS:
        raise OfflineInvalid(f"1–{MAX_PORTFOLIOS} çözüm seçilmelidir.")
    return out


def parse_lang(raw: Any) -> str:
    lang = str(raw or "tr").strip().lower()
    if lang not in ("tr", "en"):
        raise OfflineInvalid("lang tr ya da en olmalıdır.")
    return lang


def _mode(run_id: str) -> str | None:
    low = run_id.lower()
    return "afet" if "afet" in low else "gundelik" if ("gundelik" in low or "daily" in low) else None


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and f not in (float("inf"), float("-inf")) else None


def _fc(frame: Any, props: Callable[[Any], dict[str, Any]], simplify_m: float) -> dict[str, Any]:
    """GeoDataFrame (EPSG:5253) → compact FeatureCollection in EPSG:4326 (simplified, 5 decimals)."""
    import shapely
    from shapely.geometry import mapping

    if frame is None or len(frame) == 0:
        return {"type": "FeatureCollection", "features": []}
    geoms = shapely.simplify(frame.geometry.to_numpy(), simplify_m, preserve_topology=True)
    import geopandas as gpd

    g = gpd.GeoSeries(geoms, crs=frame.crs).to_crs(4326).to_numpy()
    g = shapely.set_precision(g, 10 ** -DIGITS)
    feats = []
    for (_, row), geom in zip(frame.iterrows(), g):
        if geom is None or geom.is_empty:
            continue
        feats.append({"type": "Feature", "properties": props(row), "geometry": mapping(geom)})
    return {"type": "FeatureCollection", "features": feats}


def _safe_json(obj: Any) -> str:
    """JSON for an inline <script type="application/json"> block.

    Every "<" is written as the JSON escape \\u003c (not only "</"), so data such as
    "<!--<script" can neither close the block nor switch the HTML tokenizer into the
    script-data-escaped state. JSON.parse restores the original text.
    """
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def _inline_js(text: str) -> str:
    text = re.sub(r"//# sourceMappingURL=\S+", "", text)
    return text.replace("</script", "<\\/script")


def _inline_css(text: str) -> str:
    text = re.sub(r"/\*# sourceMappingURL=\S+\s*\*/", "", text)
    return text.replace("</style", "<\\/style")


class OfflineData:
    def __init__(self, final_runs: Any, platform_root: Path, *, sites: Callable[[], Any], shade: Callable[[], Any],
                 robust: Callable[[], Any], equity: Callable[[], Any]):
        self.final_runs = final_runs
        self.platform_root = Path(platform_root)
        self.sites, self.shade, self.robust, self.equity = sites, shade, robust, equity
        self._base: dict[str, Any] | None = None
        self._vendor: dict[str, str] | None = None
        self._robust: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()

    # ------------------------------------------------------------ shared pieces
    def vendor(self) -> dict[str, str]:
        with self._lock:
            if self._vendor is None:
                out = {}
                for key, rel in VENDOR.items():
                    text = (self.platform_root / rel).read_text(encoding="utf-8")
                    out[key] = _inline_css(text) if key.endswith("css") else _inline_js(text)
                self._vendor = out
            return self._vendor

    def base_layers(self) -> dict[str, Any]:
        with self._lock:
            if self._base is not None:
                return self._base
        import geopandas as gpd

        from engine import placenames

        mah = gpd.read_parquet(self.platform_root / MAHALLE_SOURCE, columns=["unit_id", "ilce_key", "mahalle_key", "pop_total", "geometry"])
        mah = mah.to_crs(5253) if mah.crs.to_epsg() != 5253 else mah
        mahalle = _fc(mah, lambda r: {"u": str(r["unit_id"]), "i": placenames.district_name(r["ilce_key"]),
                                      "m": placenames.mahalle_name(r["unit_id"], r["mahalle_key"], r["ilce_key"]),
                                      "pop": _num(r["pop_total"])}, SIMPLIFY_M["mahalle"])
        dist = mah[["ilce_key", "geometry"]].dissolve(by="ilce_key").reset_index()
        dist["geometry"] = dist.geometry.buffer(0)
        districts = _fc(dist, lambda r: {"i": placenames.district_name(r["ilce_key"])}, SIMPLIFY_M["district"])
        parks_fc = {"type": "FeatureCollection", "features": []}
        try:
            parks = self.shade().parks()
            parks = parks.to_crs(5253) if parks.crs.to_epsg() != 5253 else parks
            parks_fc = _fc(parks, lambda r: {"id": str(r.get("os_id")),
                                             "n": r.get("name_src") if isinstance(r.get("name_src"), str) else None},
                           SIMPLIFY_M["park"])
        except Exception:  # noqa: BLE001 - parks are context; their absence is stated in the file
            parks_fc = None
        bounds = [round(v, 5) for v in mah.to_crs(4326).total_bounds.tolist()]
        base = {"mahalle": mahalle, "districts": districts, "parks": parks_fc, "bounds": bounds}
        if parks_fc is not None:  # a failed parks read is retried on the next build, never cached
            with self._lock:
                self._base = base
        return base

    def robust_rows(self, mode: str | None) -> dict[str, Any]:
        if mode not in ("gundelik", "afet"):
            return {}
        with self._lock:
            if mode in self._robust:
                return self._robust[mode]
        try:
            m = self.robust().matrix(mode=mode, threshold=0.5)
            rows = {r["candidate_id"]: {"cls": r.get("class"), "base": _num(r.get("base_share"))} for r in m.get("candidates", [])}
            rows["__run__"] = m.get("assembled_run_id")
        except Exception:  # noqa: BLE001 - classes print Veri yok; the failure is not cached (retried next time)
            return {}
        with self._lock:
            self._robust[mode] = rows
        return rows

    def equity_summary(self, run_id: str, sid: str) -> dict[str, Any]:
        try:
            s = self.equity().summary(run_id, sid)
        except Exception as exc:  # noqa: BLE001 - no published allocation or engine unavailable
            return {"available": False, "reason": str(exc)[:200]}
        tb, ta = s["totals"]["before"], s["totals"]["after"]
        keep = ("served", "served_share", "mean_time_s", "rule_share")
        return {"available": True, "status_quo_id": s.get("status_quo_id"),
                "before": {k: _num(tb.get(k)) for k in keep}, "after": {k: _num(ta.get(k)) for k in keep},
                "persons": _num(tb.get("persons")), "newly_served": _num(s["totals"].get("newly_served")),
                "lost_served": _num(s["totals"].get("lost_served")), "net_served": _num(s["totals"].get("net_served")),
                "concentration_index": _num(s.get("concentration_index")), "mahalle_classes": s.get("mahalle_classes"),
                "rule_s": (s.get("params") or {}).get("rule_s")}

    # ------------------------------------------------------------ one file
    def payload(self, run_id: str, sids: list[str], lang: str) -> dict[str, Any]:
        from engine import placenames

        if not isinstance(run_id, str) or not run_id.strip():
            raise OfflineInvalid("run_id gerekli.")
        try:
            run = self.final_runs.get(run_id)
        except Exception as exc:  # noqa: BLE001
            if exc.__class__.__name__ == "FinalRunNotFound":
                raise OfflineNotFound("Yayımlanmış böyle bir nihai koşu yok.") from exc
            raise
        sols = (run.contract.get("pareto_front") or {}).get("solutions") or []
        by_id = {str(s.get("solution_id")): s for s in sols}
        missing = [s for s in sids if s not in by_id]
        if missing:
            raise OfflineNotFound(f"Bu cephede böyle bir çözüm yok: {', '.join(missing)}")
        n = len(sols)
        counts: dict[str, int] = {}
        for s in sols:
            for c in {str(i.get("candidate_id")) for i in s.get("selected_interventions") or []}:
                counts[c] = counts.get(c, 0) + 1
        front = {k: [_num((s.get("objective_values") or {}).get(k)) for s in sols] for k in KEYS}
        front = {k: [None if v is None else round(v, 4) for v in vals] for k, vals in front.items()}
        objs = [{"key": o.get("key"), "name": o.get("name"), "unit": o.get("unit"),
                 "sense": "min" if str(o.get("direction", "minimize")).startswith("min") else "max"}
                for o in run.contract.get("objectives") or [] if o.get("key") in KEYS]
        mode = _mode(run_id)
        rob = self.robust_rows(mode)
        pool = self.sites().pool()
        portfolios, cand_ids = [], []
        for sid in sids:
            s = by_id[sid]
            sel = s.get("selected_interventions") or []
            ids = [str(i.get("candidate_id")) for i in sel]
            cand_ids.extend(c for c in ids if c not in cand_ids)
            portfolios.append({"id": sid, "values": {k: _num((s.get("objective_values") or {}).get(k)) for k in KEYS},
                               "n_create": sum(1 for i in sel if i.get("kind") == "create"),
                               "n_upgrade": sum(1 for i in sel if i.get("kind") == "upgrade"),
                               "n": len(ids), "ids": ids, "label": s.get("label"),
                               "equity": self.equity_summary(run_id, sid)})
        sub = pool.loc[[c for c in cand_ids if c in pool.index]]
        member = {c: [i for i, p in enumerate(portfolios) if c in p["ids"]] for c in cand_ids}

        def cprops(r: Any) -> dict[str, Any]:
            cid = str(r["candidate_id"])
            rr = rob.get(cid) or {}
            props = {"id": cid, "k": r.get("candidate_type"), "i": placenames.district_name(r.get("ilce_key")),
                     "m": placenames.mahalle_name(r.get("unit_id"), None, r.get("ilce_key")),
                     "a": None if _num(r.get("area_m2")) is None else round(_num(r.get("area_m2")), 1),
                     "sh": round(counts.get(cid, 0) / n, 4) if n else None,
                     "rc": rr.get("cls"), "rb": None if rr.get("base") is None else round(rr["base"], 4)}
            for i in range(MAX_PORTFOLIOS):
                props[f"p{i}"] = i in member.get(cid, [])
            return props

        cands = _fc(sub.reset_index(drop=True) if "candidate_id" in sub.columns else sub.reset_index(), cprops, SIMPLIFY_M["candidate"])
        points = []
        for f in cands["features"]:
            from shapely.geometry import shape

            c = shape(f["geometry"]).representative_point()
            points.append({"type": "Feature", "properties": f["properties"], "geometry": {"type": "Point", "coordinates": [round(c.x, 5), round(c.y, 5)]}})
        absent = [c for c in cand_ids if c not in pool.index]
        base = self.base_layers()
        return {
            "lang": lang, "run": {"run_id": run_id, "title": run.contract.get("title"), "mode": mode, "n_solutions": n,
                                  "contract_sha256": run.entry.get("contract_sha256"),
                                  "published_at": run.entry.get("published_at") or run.contract.get("published_at")},
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "objectives": objs, "front": front, "front_ids": [str(s.get("solution_id")) for s in sols],
            "portfolios": portfolios, "candidates": cands, "candidate_points": {"type": "FeatureCollection", "features": points},
            "candidates_without_geometry": absent, "robust_run_id": rob.get("__run__"),
            "layers": base, "claim": {"tr": CLAIM_TR, "en": CLAIM_EN},
            "sources": ["paretiz_core yayımlanmış koşu sözleşmesi", MAHALLE_SOURCE, "03_data_repository/02_interim/paper01/a02_open_space_inventory.parquet",
                        "03_data_repository/02_interim/thesis_final/tf_candidates.parquet", "engine.ext_robust", "engine.ext_equity"],
        }

    def build(self, run_id: str, sids: list[str], lang: str) -> tuple[str, str, dict[str, Any]]:
        t0 = time.perf_counter()
        data = self.payload(run_id, sids, lang)
        v = self.vendor()
        page = (TEMPLATE.replace("__LANG__", lang)
                .replace("__TITLE__", "PARETİZ · Çevrimdışı Pano" if lang == "tr" else "PARETİZ · Offline Dashboard"))
        # fill each slot once, in document order, so vendored text is never searched for placeholders
        parts = []
        for marker, value in (("/*__MAPLIBRE_CSS__*/", v["maplibre_css"]), ("/*__DATA__*/", _safe_json(data)),
                              ("/*__MAPLIBRE_JS__*/", v["maplibre_js"]), ("/*__ECHARTS_JS__*/", v["echarts_js"])):
            head, page = page.split(marker, 1)
            parts.extend([head, value])
        parts.append(page)
        html = "".join(parts)
        size = len(html.encode("utf-8"))
        if size > MAX_BYTES:
            raise OfflineTooLarge(f"Dosya {size / 1e6:.1f} MB olurdu; sınır {MAX_BYTES / 1e6:.0f} MB.")
        stamp = data["generated_at"].replace(":", "").replace("-", "")[:13]
        fname = f"paretiz_pano_{run_id}_{'-'.join(sids)}_{stamp}.html"
        return html, fname, {"bytes": size, "ms": round((time.perf_counter() - t0) * 1000.0, 1)}


TEMPLATE = r"""<!doctype html>
<html lang="__LANG__">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' blob:; worker-src blob:; child-src blob:; style-src 'unsafe-inline'; img-src data: blob:; connect-src data: blob:; font-src data:">
<title>__TITLE__</title>
<style>/*__MAPLIBRE_CSS__*/</style>
<style>
:root{--bg:#f7f3ec;--panel:#fff;--panel2:#faf6ef;--ink:#2d2925;--muted:#6f665c;--line:#e3d7c6;--teal:#14756a;--accent:#c96e52;--map-bg:#efeae0;--mah:#e7e0d2;--mah-line:#c9bda9;--dist:#6f665c;--park:#a9d39e;--park-line:#5f9a55;--na-bg:#f2ece2}
:root[data-theme="dark"]{--bg:#171513;--panel:#23201c;--panel2:#2a2621;--ink:#f1ebe2;--muted:#b1a696;--line:#3d3730;--teal:#6fd3c5;--accent:#ef9d80;--map-bg:#1e1b18;--mah:#2a2621;--mah-line:#4a433a;--dist:#b1a696;--park:#3f6b38;--park-line:#6fa865;--na-bg:#2a2621}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 "DM Sans",system-ui,-apple-system,"Segoe UI",sans-serif}
header{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;padding:12px 16px;background:var(--panel);border-bottom:1px solid var(--line)}
header h1{margin:0;font-size:18px;font-weight:700}
header .run{font:12px ui-monospace,Consolas,monospace;color:var(--muted);overflow-wrap:anywhere}
header .sp{flex:1 1 auto}
button,select{font:inherit;font-size:13px;min-height:32px;border:1px solid var(--line);border-radius:8px;background:var(--panel2);color:var(--ink);padding:4px 10px;cursor:pointer}
button[aria-pressed="true"]{background:var(--teal);border-color:var(--teal);color:var(--panel)}
button:focus-visible,select:focus-visible{outline:2px solid var(--teal);outline-offset:1px}
.tabs{display:flex;flex-wrap:wrap;gap:6px;padding:10px 16px 0}
.tabs button{display:inline-flex;align-items:center;gap:6px;font-weight:700}
.tabs i{width:12px;height:12px;border-radius:3px;display:inline-block}
main{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:12px;padding:12px 16px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px;min-width:0}
.card h2{margin:0 0 8px;font-size:14px}
#map{height:min(68vh,640px);min-height:320px;border-radius:10px;overflow:hidden;border:1px solid var(--line)}
.legend{display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:8px;font-size:12px;color:var(--muted)}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:4px;vertical-align:-2px;border:1px solid var(--muted)}
.side{display:flex;flex-direction:column;gap:12px;min-width:0}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th,td{padding:5px 6px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th:first-child,td:first-child{text-align:left;white-space:normal}
td.na{color:var(--muted);background:var(--na-bg)}
.tablewrap{overflow-x:auto}
#chart{height:300px}
.axes{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px;font-size:12px;color:var(--muted)}
.kv{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:3px 12px;font-size:13px}
.kv span{color:var(--muted)}
.kv b{text-align:right}
.note{font-size:12px;color:var(--muted);margin:6px 0 0}
footer{padding:12px 16px 20px;font-size:12px;color:var(--muted);border-top:1px solid var(--line);background:var(--panel)}
footer p{margin:4px 0;overflow-wrap:anywhere}
footer .claim{color:var(--ink);font-weight:600}
footer code{font:11.5px ui-monospace,Consolas,monospace;overflow-wrap:anywhere}
.maplibregl-popup-content{background:var(--panel);color:var(--ink);border-radius:10px;font-size:12.5px;min-width:190px}
.maplibregl-popup-tip{border-top-color:var(--panel)!important;border-bottom-color:var(--panel)!important}
.pp strong{display:block;font:700 13px ui-monospace,Consolas,monospace;margin-bottom:4px}
.pp div{display:flex;justify-content:space-between;gap:10px}
.pp span{color:var(--muted)}
@media (max-width:860px){main{grid-template-columns:minmax(0,1fr)}#map{height:56vh}}
@media (max-width:520px){main{padding:10px}.kv{grid-template-columns:minmax(0,1fr)}.kv b{text-align:left;margin-bottom:4px}header .run{flex-basis:100%}}
</style>
</head>
<body>
<header>
  <h1 id="t-title"></h1>
  <span class="run" id="t-run"></span>
  <span class="sp"></span>
  <button type="button" id="btn-lang" aria-label="TR / EN">EN</button>
  <button type="button" id="btn-theme"></button>
</header>
<nav class="tabs" id="tabs" role="tablist"></nav>
<main>
  <section class="card">
    <h2 id="t-map"></h2>
    <div id="map" role="region"></div>
    <div class="legend" id="legend"></div>
    <p class="note" id="t-mapnote"></p>
  </section>
  <div class="side">
    <section class="card"><h2 id="t-table"></h2><div class="tablewrap" id="table"></div></section>
    <section class="card"><h2 id="t-chart"></h2><div class="axes" id="axes"></div><div id="chart"></div></section>
    <section class="card"><h2 id="t-equity"></h2><div id="equity"></div></section>
  </div>
</main>
<footer id="footer"></footer>
<script type="application/json" id="paretiz-data">/*__DATA__*/</script>
<script>/*__MAPLIBRE_JS__*/</script>
<script>/*__ECHARTS_JS__*/</script>
<script>
(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("paretiz-data").textContent);
  var COLORS = ["#d1495b", "#2f6fb3", "#e0a100"];
  var S = { lang: D.lang || "tr", theme: "light", active: 0, ax: "U", ay: "Q" };
  try { if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) S.theme = "dark"; } catch (e) {}
  var STR = {
    tr: { title: "Çevrimdışı Pano", run: "Koşu", map: "Harita", table: "Amaç karşılaştırması", chart: "Cephe ve seçilen portföyler",
      equity: "Hakkaniyet: önce ve sonra", theme_dark: "Koyu", theme_light: "Açık", front: "Cephe", min: "Cephe en küçük", max: "Cephe en büyük",
      n_create: "Yeni park", n_upgrade: "İyileştirme", n: "Müdahale", portfolio: "Portföy", x: "x", y: "y", no_data: "Veri yok",
      mahalle: "Mahalle", district: "İlçe sınırı", park: "Mevcut park", cand: "Portföy adayı", other: "Diğer portföylerin adayı",
      mapnote: "Altlık yok; harita dosyanın içindeki sadeleştirilmiş katmanlardan çizilir (EPSG:4326). Adaya ya da parka tıklayın.",
      id: "Kimlik", kind: "Tür", ilce: "İlçe", mah: "Mahalle", area: "Alan", share: "Cephede seçilme payı", robust: "Sağlamlık sınıfı",
      robust_base: "Taban senaryo payı", k_create: "Yeni park", k_upgrade: "İyileştirme", k_protect: "Koruma", k_connect: "Bağlantı",
      rc_kararli: "Kararlı", rc_kosullu: "Koşullu", rc_nadir: "Nadir", park_name: "Ad",
      eq_na: "Bu portföyün tahsis dosyası yayımlanmamış; hakkaniyet özeti yok (Veri yok).", eq_before: "Önce (mevcut durum)", eq_after: "Sonra",
      served: "Hizmet alan kişi", served_share: "Hizmet alan nüfus payı", mean_time: "Ortalama erişim süresi (sn)", rule_share: "{s} sn içinde erişen pay",
      newly: "Yeni hizmet alan", lost: "Hizmetini yitiren", net: "Net değişim", ci: "Yoğunlaşma endeksi (kırılganlık)", classes: "Mahalle sınıfları",
      gain: "kazanan", none: "değişmeyen", loss: "kaybeden", nd: "veri yok",
      prov: "Köken", contract: "Sözleşme SHA-256", generated: "Üretim zamanı (UTC)", published: "Yayım", sources: "Kaynaklar",
      robust_src: "Sağlamlık sınıfları: {run} (eşik 0,5)", absent: "{n} adayın geometrisi aday tablosunda yok.",
      unit_U: "ağırlıklı kişi", unit_C: "sn", unit_R: "sn", unit_Q: "bağıl",
      obj_U: "U · karşılanmayan talep", obj_C: "C · ortalama erişim maliyeti", obj_R: "R · kuyruk erişim riski", obj_Q: "Q · uygulama maliyeti vekili",
      exploratory: "Keşifsel · tez sonucu değil" },
    en: { title: "Offline Dashboard", run: "Run", map: "Map", table: "Objective comparison", chart: "Front and selected portfolios",
      equity: "Equity: before and after", theme_dark: "Dark", theme_light: "Light", front: "Front", min: "Front minimum", max: "Front maximum",
      n_create: "New parks", n_upgrade: "Upgrades", n: "Interventions", portfolio: "Portfolio", x: "x", y: "y", no_data: "No data",
      mahalle: "Neighbourhood", district: "District boundary", park: "Existing park", cand: "Portfolio candidate", other: "Candidate of other portfolios",
      mapnote: "No basemap; the map is drawn from simplified layers stored in this file (EPSG:4326). Click a candidate or a park.",
      id: "Id", kind: "Type", ilce: "District", mah: "Neighbourhood", area: "Area", share: "Selection share on the front", robust: "Robustness class",
      robust_base: "Base-scenario share", k_create: "New park", k_upgrade: "Upgrade", k_protect: "Protection", k_connect: "Connection",
      rc_kararli: "Stable", rc_kosullu: "Conditional", rc_nadir: "Rare", park_name: "Name",
      eq_na: "This portfolio's allocation file is not published; no equity summary (No data).", eq_before: "Before (status quo)", eq_after: "After",
      served: "Served persons", served_share: "Served population share", mean_time: "Mean access time (s)", rule_share: "Share reaching within {s} s",
      newly: "Newly served", lost: "Losing service", net: "Net change", ci: "Concentration index (vulnerability)", classes: "Neighbourhood classes",
      gain: "gain", none: "no change", loss: "loss", nd: "no data",
      prov: "Provenance", contract: "Contract SHA-256", generated: "Generated (UTC)", published: "Published", sources: "Sources",
      robust_src: "Robustness classes: {run} (threshold 0.5)", absent: "{n} candidates have no geometry in the candidate table.",
      unit_U: "weighted persons", unit_C: "s", unit_R: "s", unit_Q: "relative",
      obj_U: "U · unserved demand", obj_C: "C · mean access cost", obj_R: "R · tail access risk", obj_Q: "Q · implementation cost proxy",
      exploratory: "Exploratory · not a thesis result" }
  };
  function t(k, p) { var s = (STR[S.lang] && STR[S.lang][k]) || STR.tr[k] || k; if (p) Object.keys(p).forEach(function (n) { s = s.replace("{" + n + "}", p[n]); }); return s; }
  function esc(v) { return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function loc() { return S.lang === "tr" ? "tr-TR" : "en-GB"; }
  function num(v, d) { if (v === null || v === undefined || !isFinite(v)) return null; return Number(v).toLocaleString(loc(), { maximumFractionDigits: d, minimumFractionDigits: d }); }
  function fmt(v, d) { var s = num(v, d); return s === null ? t("no_data") : s; }
  function pct(v, d) { if (v === null || v === undefined || !isFinite(v)) return t("no_data"); var s = num(v * 100, d === undefined ? 1 : d); return S.lang === "tr" ? "%" + s : s + "%"; }
  function digits(k) { return k === "C" ? 2 : k === "R" ? 3 : 0; }
  function css(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
  var P = D.portfolios;

  /* ---------- map ---------- */
  var map = null, popup = null;
  function style() {
    return { version: 8, sources: {
        mahalle: { type: "geojson", data: D.layers.mahalle },
        districts: { type: "geojson", data: D.layers.districts },
        parks: { type: "geojson", data: D.layers.parks || { type: "FeatureCollection", features: [] } },
        cands: { type: "geojson", data: D.candidates },
        cpts: { type: "geojson", data: D.candidate_points } },
      layers: [
        { id: "bg", type: "background", paint: { "background-color": css("--map-bg") } },
        { id: "mah-fill", type: "fill", source: "mahalle", paint: { "fill-color": css("--mah"), "fill-opacity": 0.9 } },
        { id: "mah-line", type: "line", source: "mahalle", paint: { "line-color": css("--mah-line"), "line-width": 0.6 } },
        { id: "park-fill", type: "fill", source: "parks", paint: { "fill-color": css("--park"), "fill-opacity": 0.85 } },
        { id: "park-line", type: "line", source: "parks", minzoom: 13, paint: { "line-color": css("--park-line"), "line-width": 0.6 } },
        { id: "dist-line", type: "line", source: "districts", paint: { "line-color": css("--dist"), "line-width": 1.6 } },
        { id: "cand-other", type: "fill", source: "cands", paint: { "fill-color": "#8a8278", "fill-opacity": 0.45 } },
        { id: "cand-fill", type: "fill", source: "cands", paint: { "fill-color": COLORS[0], "fill-opacity": 0.75 } },
        { id: "cand-line", type: "line", source: "cands", paint: { "line-color": COLORS[0], "line-width": 1.4 } },
        { id: "cand-pt", type: "circle", source: "cpts", maxzoom: 14.5, paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 2.6, 14, 5], "circle-color": COLORS[0], "circle-stroke-color": css("--panel"), "circle-stroke-width": 1 } }
      ] };
  }
  function applyActive() {
    if (!map || !map.getLayer("cand-fill")) return;
    var key = "p" + S.active, col = COLORS[S.active % COLORS.length];
    map.setFilter("cand-fill", ["==", ["get", key], true]);
    map.setFilter("cand-line", ["==", ["get", key], true]);
    map.setFilter("cand-pt", ["==", ["get", key], true]);
    map.setFilter("cand-other", ["!=", ["get", key], true]);
    map.setPaintProperty("cand-fill", "fill-color", col); map.setPaintProperty("cand-line", "line-color", col); map.setPaintProperty("cand-pt", "circle-color", col);
  }
  function candPopup(p) {
    var kind = p.k ? t("k_" + p.k) : t("no_data"), rc = p.rc ? t("rc_" + p.rc) : t("no_data");
    return '<div class="pp"><strong>' + esc(p.id) + "</strong>" +
      "<div><span>" + esc(t("kind")) + "</span><b>" + esc(kind) + "</b></div>" +
      "<div><span>" + esc(t("ilce")) + "</span><b>" + esc(p.i || t("no_data")) + "</b></div>" +
      "<div><span>" + esc(t("mah")) + "</span><b>" + esc(p.m || t("no_data")) + "</b></div>" +
      "<div><span>" + esc(t("area")) + "</span><b>" + esc(p.a == null ? t("no_data") : fmt(p.a, 0) + " m²") + "</b></div>" +
      "<div><span>" + esc(t("share")) + "</span><b>" + esc(pct(p.sh)) + "</b></div>" +
      "<div><span>" + esc(t("robust")) + "</span><b>" + esc(rc) + "</b></div>" +
      "<div><span>" + esc(t("robust_base")) + "</span><b>" + esc(pct(p.rb)) + "</b></div></div>";
  }
  function initMap() {
    if (!window.maplibregl) { document.getElementById("map").textContent = t("no_data"); return; }
    var b = D.layers.bounds;
    map = new maplibregl.Map({ container: "map", style: style(), bounds: [[b[0], b[1]], [b[2], b[3]]], fitBoundsOptions: { padding: 20 },
      attributionControl: false, maplibreLogo: false, preserveDrawingBuffer: true, dragRotate: false, pitchWithRotate: false });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
    map.on("load", applyActive);
    try { new ResizeObserver(function () { map.resize(); }).observe(document.getElementById("map")); } catch (e) {}
    map.on("styledata", function () { if (map.isStyleLoaded()) applyActive(); });
    ["cand-fill", "cand-pt", "cand-other"].forEach(function (id) {
      map.on("click", id, function (e) { var f = e.features && e.features[0]; if (!f) return; e.originalEvent.cancelBubble = true; showPopup(e.lngLat, candPopup(f.properties)); });
      map.on("mouseenter", id, function () { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", id, function () { map.getCanvas().style.cursor = ""; });
    });
    map.on("click", "park-fill", function (e) {
      var hits = map.queryRenderedFeatures(e.point, { layers: ["cand-fill", "cand-pt", "cand-other"] }); if (hits.length) return;
      var p = e.features[0].properties;
      showPopup(e.lngLat, '<div class="pp"><strong>' + esc(p.id) + "</strong><div><span>" + esc(t("park")) + "</span><b>" + esc(p.n || t("no_data")) + "</b></div></div>");
    });
  }
  function showPopup(ll, html) { if (popup) popup.remove(); popup = new maplibregl.Popup({ maxWidth: "280px" }).setLngLat(ll).setHTML(html).addTo(map); }

  /* ---------- chart ---------- */
  var chart = null;
  function drawChart() {
    if (!window.echarts) return;
    var el = document.getElementById("chart");
    if (!chart) chart = echarts.init(el, null, { renderer: "canvas" });
    var fx = D.front[S.ax], fy = D.front[S.ay], pts = [];
    for (var i = 0; i < fx.length; i++) if (fx[i] != null && fy[i] != null) pts.push([fx[i], fy[i], D.front_ids[i]]);
    var ink = css("--ink"), muted = css("--muted"), grid = css("--line");
    var series = [{ type: "scatter", name: t("front"), data: pts, symbolSize: 3.5, itemStyle: { color: muted, opacity: 0.45 }, large: true }];
    P.forEach(function (p, i) {
      series.push({ type: "scatter", name: p.id, data: [[p.values[S.ax], p.values[S.ay], p.id]], symbolSize: i === S.active ? 15 : 11,
        itemStyle: { color: COLORS[i], borderColor: css("--panel"), borderWidth: 1.5 }, z: 5,
        label: { show: true, formatter: p.id, position: "right", color: ink, fontWeight: 700 } });
    });
    var ax = function (k, gap) { return { type: "value", scale: true, name: k + " (" + t("unit_" + k) + ")", nameLocation: "middle", nameGap: gap,
      nameTextStyle: { color: ink }, axisLabel: { color: muted, hideOverlap: true, formatter: function (v) { return compact(v, k); } },
      splitLine: { lineStyle: { color: grid } }, axisLine: { lineStyle: { color: muted } } }; };
    chart.setOption({ backgroundColor: "transparent", animation: false, grid: { left: 66, right: 24, top: 14, bottom: 44 },
      tooltip: { trigger: "item", formatter: function (q) { var d = q.data; return esc(d[2]) + "<br>" + S.ax + ": " + esc(fmt(d[0], digits(S.ax))) + "<br>" + S.ay + ": " + esc(fmt(d[1], digits(S.ay))); } },
      xAxis: ax(S.ax, 30), yAxis: ax(S.ay, 50), series: series }, true);
  }

  /* ---------- table + equity + text ---------- */
  /** Axis tick text: thousands as "658 b" / "658k" so the y-axis title never collides with long labels. */
  function compact(v, k) {
    if (Math.abs(v) >= 10000) return (num(v / 1000, 0) || "") + (S.lang === "tr" ? " b" : "k");
    return num(v, k === "R" ? 1 : k === "C" ? 0 : 0) || "";
  }
  function minmax(k) { var v = D.front[k].filter(function (x) { return x != null; }); return v.length ? [Math.min.apply(null, v), Math.max.apply(null, v)] : [null, null]; }
  function drawTable() {
    var h = "<table><thead><tr><th></th>" + P.map(function (p, i) { return '<th style="color:' + COLORS[i] + '">' + esc(p.id) + "</th>"; }).join("") +
      "<th>" + esc(t("min")) + "</th><th>" + esc(t("max")) + "</th></tr></thead><tbody>";
    ["U", "C", "R", "Q"].forEach(function (k) {
      var mm = minmax(k);
      h += "<tr><td>" + esc(t("obj_" + k)) + " <small>(" + esc(t("unit_" + k)) + ")</small></td>" +
        P.map(function (p) { var v = p.values[k]; return v == null ? '<td class="na">' + esc(t("no_data")) + "</td>" : "<td>" + esc(fmt(v, digits(k))) + "</td>"; }).join("") +
        "<td>" + esc(fmt(mm[0], digits(k))) + "</td><td>" + esc(fmt(mm[1], digits(k))) + "</td></tr>";
    });
    [["n_create", "n_create"], ["n_upgrade", "n_upgrade"], ["n", "n"]].forEach(function (r) {
      h += "<tr><td>" + esc(t(r[1])) + "</td>" + P.map(function (p) { return "<td>" + esc(fmt(p[r[0]], 0)) + "</td>"; }).join("") + "<td></td><td></td></tr>";
    });
    document.getElementById("table").innerHTML = h + "</tbody></table>";
  }
  function drawEquity() {
    var p = P[S.active], e = p.equity, el = document.getElementById("equity");
    if (!e || !e.available) { el.innerHTML = '<p class="note">' + esc(t("eq_na")) + "</p>"; return; }
    var row = function (label, a, b) { return "<span>" + esc(label) + "</span><b>" + esc(a) + " → " + esc(b) + "</b>"; };
    var c = e.mahalle_classes || {};
    el.innerHTML = '<div class="kv">' +
      row(t("served"), fmt(e.before.served, 0), fmt(e.after.served, 0)) +
      row(t("served_share"), pct(e.before.served_share, 2), pct(e.after.served_share, 2)) +
      row(t("mean_time"), fmt(e.before.mean_time_s, 1), fmt(e.after.mean_time_s, 1)) +
      row(t("rule_share", { s: e.rule_s == null ? "?" : e.rule_s }), pct(e.before.rule_share, 2), pct(e.after.rule_share, 2)) +
      "<span>" + esc(t("newly")) + "</span><b>" + esc(fmt(e.newly_served, 0)) + "</b>" +
      "<span>" + esc(t("lost")) + "</span><b>" + esc(fmt(e.lost_served, 0)) + "</b>" +
      "<span>" + esc(t("net")) + "</span><b>" + esc(fmt(e.net_served, 0)) + "</b>" +
      "<span>" + esc(t("ci")) + "</span><b>" + esc(fmt(e.concentration_index, 3)) + "</b>" +
      "<span>" + esc(t("classes")) + "</span><b>" + esc([fmt(c.gain, 0) + " " + t("gain"), fmt(c.none, 0) + " " + t("none"), fmt(c.loss, 0) + " " + t("loss"), fmt(c.no_data, 0) + " " + t("nd")].join(" · ")) + "</b>" +
      '</div><p class="note">' + esc(t("eq_before")) + ": " + esc(e.status_quo_id || "") + " · " + esc(t("eq_after")) + ": " + esc(p.id) + "</p>";
  }
  function drawText() {
    document.documentElement.lang = S.lang;
    document.title = "PARETİZ · " + t("title");
    document.getElementById("t-title").textContent = "PARETİZ · " + t("title");
    document.getElementById("t-run").textContent = t("run") + ": " + D.run.run_id + " · " + t("exploratory");
    ["map", "table", "chart", "equity"].forEach(function (k) { document.getElementById("t-" + k).textContent = t(k); });
    document.getElementById("t-mapnote").textContent = t("mapnote") + (D.candidates_without_geometry.length ? " " + t("absent", { n: D.candidates_without_geometry.length }) : "");
    document.getElementById("map").setAttribute("aria-label", t("map"));
    document.getElementById("btn-lang").textContent = S.lang === "tr" ? "EN" : "TR";
    document.getElementById("btn-theme").textContent = S.theme === "dark" ? t("theme_light") : t("theme_dark");
    document.getElementById("tabs").innerHTML = P.map(function (p, i) {
      return '<button type="button" role="tab" data-i="' + i + '" aria-pressed="' + (i === S.active) + '" aria-selected="' + (i === S.active) + '"><i style="background:' + COLORS[i] + '"></i>' +
        esc(t("portfolio")) + " " + esc(p.id) + " · " + esc(fmt(p.n, 0)) + "</button>"; }).join("");
    document.getElementById("legend").innerHTML =
      '<span><i style="background:' + COLORS[S.active] + '"></i>' + esc(t("cand")) + " (" + esc(P[S.active].id) + ")</span>" +
      (P.length > 1 ? '<span><i style="background:#8a8278"></i>' + esc(t("other")) + "</span>" : "") +
      '<span><i style="background:' + css("--park") + '"></i>' + esc(t("park")) + "</span>" +
      '<span><i style="background:' + css("--mah") + '"></i>' + esc(t("mahalle")) + "</span>" +
      '<span><i style="background:transparent;border:2px solid ' + css("--dist") + '"></i>' + esc(t("district")) + "</span>";
    var opts = function (sel) { return ["U", "C", "R", "Q"].map(function (k) { return '<option value="' + k + '"' + (k === sel ? " selected" : "") + ">" + esc(t("obj_" + k)) + "</option>"; }).join(""); };
    document.getElementById("axes").innerHTML = '<label>' + esc(t("x")) + ' <select id="ax">' + opts(S.ax) + '</select></label><label>' + esc(t("y")) + ' <select id="ay">' + opts(S.ay) + "</select></label>";
    var r = D.run;
    document.getElementById("footer").innerHTML = '<p class="claim">' + esc(D.claim[S.lang] || D.claim.tr) + "</p>" +
      "<p>" + esc(t("prov")) + ": " + esc(t("run")) + " <code>" + esc(r.run_id) + "</code> · " + esc(r.n_solutions) + " · " + esc(t("contract")) + " <code>" + esc(r.contract_sha256 || t("no_data")) + "</code></p>" +
      "<p>" + esc(t("generated")) + ": <code>" + esc(D.generated_at) + "</code>" + (r.published_at ? " · " + esc(t("published")) + ": <code>" + esc(r.published_at) + "</code>" : "") + "</p>" +
      "<p>" + esc(t("robust_src", { run: D.robust_run_id || t("no_data") })) + "</p>" +
      "<p>" + esc(t("sources")) + ": " + D.sources.map(esc).join(" · ") + " · MapLibre GL JS 4.7.1 (BSD-3-Clause) · Apache ECharts 5.4.3 (Apache-2.0)</p>";
  }
  function renderAll() { drawText(); drawTable(); drawEquity(); drawChart(); }

  document.addEventListener("click", function (ev) {
    var b = ev.target.closest && ev.target.closest("button"); if (!b) return;
    if (b.id === "btn-lang") { S.lang = S.lang === "tr" ? "en" : "tr"; if (popup) popup.remove(); renderAll(); }
    else if (b.id === "btn-theme") { S.theme = S.theme === "dark" ? "light" : "dark"; document.documentElement.dataset.theme = S.theme; renderAll(); if (map) { map.setStyle(style()); map.once("idle", applyActive); } }
    else if (b.dataset.i !== undefined) { S.active = +b.dataset.i; if (popup) popup.remove(); applyActive(); renderAll(); }
  });
  document.addEventListener("change", function (ev) {
    if (ev.target.id === "ax") { S.ax = ev.target.value; drawChart(); } else if (ev.target.id === "ay") { S.ay = ev.target.value; drawChart(); }
  });
  window.addEventListener("resize", function () { if (chart) chart.resize(); });
  document.documentElement.dataset.theme = S.theme;
  renderAll();
  initMap();
  window.PARETIZ_OFFLINE = { map: function () { return map; }, state: S };
})();
</script>
</body>
</html>
"""
