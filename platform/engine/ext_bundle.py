"""Teslim Paketi / Delivery Package: one ZIP for one published Pareto portfolio.

Read-only. The package collects what the other tools already produce for a
published ``run_id`` + ``solution_id`` and adds a README (claim boundary, run id,
contract SHA-256, code revision, generation time) and a MANIFEST.json (SHA-256 and
size of every file). Nothing is optimised, re-allocated or ranked; the portfolio is
one member of a Pareto set and the choice stays with the user.

Contents (each item is built in isolation; an item that cannot be built is listed
in the README as "oluşturulamadı: neden" and the package is still produced):

* ``dossier.pdf`` / ``dossier.html``  — Karar Dosyası engine (``app.state.ext_dossier``)
* ``cockpit.xlsx``                   — Karar Panosu engine (``app.state.ext_cockpit``)
* ``portfolio.gpkg``                 — layers ``candidates``, ``mahalle_equity`` (only with a
  verified allocation), ``mahalle_standards`` (before/after), ``robustness``; each in
  EPSG:5253 (analytic) and EPSG:4326 (web) copies, as the OGC/WebGIS exports do
* ``phases.csv``                     — Etaplama engine (saglamlik rule, 3 equal phases)
* ``atlas/atlas_<ILCE>.pdf``         — optional, only the ilçe the portfolio touches

Builds run as background jobs (one at a time; progress, cancel); the last
``KEEP_JOBS`` finished packages stay in a temp directory and are streamed on download.
"""

from __future__ import annotations

import atexit
import hashlib
import json
import logging
import math
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

KEEP_JOBS = 3
MAX_ACTIVE_JOBS = 2               # queued + running package jobs; more -> BundleBusy (HTTP 429)
WORK_PREFIX = "paretiz_bundle_"
STALE_SWEEP_S = 24 * 3600         # startup sweep removes paretiz_bundle_* temp dirs older than this

log = logging.getLogger("paretiz.ext.bundle")
MAX_BYTES = 300 * 1024 * 1024
PHASING_RULE = "saglamlik"
PHASING_PHASES = 3
ROBUST_THRESHOLD = 0.5
ITEMS = ("dossier", "cockpit", "gpkg", "phases", "atlas")
GPKG_LAYERS = ("candidates", "mahalle_equity", "mahalle_standards", "robustness")


class BundleInvalid(ValueError):
    """Bad request (HTTP 422)."""


class BundleNotFound(LookupError):
    """Unknown run, solution or job (HTTP 404)."""


class BundleCancelled(RuntimeError):
    """Raised inside a build when the user cancels the job."""


class BundleBusy(RuntimeError):
    """Too many queued or running package jobs (HTTP 429)."""


class BundleTooLarge(RuntimeError):
    """An item would push the package over ``MAX_BYTES``."""


def _f(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _safe(value: str, limit: int = 60) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("_")[:limit] or "x"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- texts

T = {
    "tr": {
        "title": "PARETİZ Teslim Paketi",
        "intro": "Bu paket yayımlanmış bir paretiz_core koşusundaki tek bir Pareto portföyünün okunabilir çıktılarını bir araya getirir. Hiçbir çözüm en iyi ya da önerilen olarak işaretlenmez; seçim kullanıcınındır.",
        "meta": "Kimlik bilgileri",
        "run": "Koşu", "solution": "Çözüm", "title_run": "Koşu başlığı", "contract": "Sözleşme SHA-256", "code": "Kod sürümü",
        "ready": "research_result_ready", "generated": "Üretim zamanı (UTC)", "n_cand": "Portföydeki aday sayısı", "lang": "Dil",
        "contents": "İçerik", "file": "Dosya", "desc": "Açıklama", "size": "Boyut (bayt)",
        "failed": "Oluşturulamayan parçalar", "failed_none": "Tüm parçalar oluşturuldu.", "failed_line": "{item}: oluşturulamadı: {reason}",
        "claims": "İddia sınırı",
        "claim_extra": [
            "Paket keşifsel bir teslimdir; tez sonucu değildir. Yalnız yayımlanmış koşu sözleşmeleri ve onların yanındaki dosyalar okunur.",
            "Portföy Pareto kümesinin bir üyesidir; en iyi, optimal ya da önerilen değildir.",
            "Eksik değerler boş (NULL / 'Veri yok') bırakılır, asla 0 ile doldurulmaz.",
            "Analitik CRS EPSG:5253; EPSG:4326 kopyaları yalnız web gösterimi içindir.",
        ],
        "verify": "Doğrulama: MANIFEST.json her dosyanın SHA-256 özetini ve boyutunu listeler (`sha256sum` ile karşılaştırılabilir).",
        "d.dossier_pdf": "Karar Dosyası (A4 PDF): kapak ve köken, cephe karşılaştırması, haritalar, sağlamlık, hakkaniyet, etaplama, aday eki",
        "d.dossier_html": "Karar Dosyası, çevrimdışı HTML sürümü",
        "d.cockpit": "Karar Panosu çalışma kitabı (çok sayfalı XLSX)",
        "d.gpkg": "GeoPackage: {layers} (her biri EPSG:5253 ve EPSG:4326 kopyası)",
        "d.phases": "Etaplama planı ({rule} kuralı, {n} eşit bütçeli etap), CSV",
        "d.atlas": "Mahalle atlası, {ilce} (portföyün dokunduğu ilçe)",
        "d.readme": "Bu dosya",
        "d.readme_en": "README, English",
        "atlas_off": "Atlas PDF'leri istenmedi.",
    },
    "en": {
        "title": "PARETİZ Delivery Package",
        "intro": "This package collects the readable outputs of one Pareto portfolio of a published paretiz_core run. No solution is labelled best or recommended; the choice stays with the user.",
        "meta": "Identification",
        "run": "Run", "solution": "Solution", "title_run": "Run title", "contract": "Contract SHA-256", "code": "Code revision",
        "ready": "research_result_ready", "generated": "Generated (UTC)", "n_cand": "Candidates in the portfolio", "lang": "Language",
        "contents": "Contents", "file": "File", "desc": "Description", "size": "Size (bytes)",
        "failed": "Parts that could not be built", "failed_none": "All parts were built.", "failed_line": "{item}: could not be built: {reason}",
        "claims": "Claim boundary",
        "claim_extra": [
            "The package is an exploratory delivery, not a thesis result. Only published run contracts and the files next to them are read.",
            "The portfolio is one member of a Pareto set; it is not best, optimal or recommended.",
            "Missing values stay empty (NULL / 'No data'); they are never filled with 0.",
            "Analytic CRS EPSG:5253; the EPSG:4326 copies are for web display only.",
        ],
        "verify": "Verification: MANIFEST.json lists the SHA-256 digest and size of every file (compare with `sha256sum`).",
        "d.dossier_pdf": "Decision Dossier (A4 PDF): cover and provenance, front comparison, maps, robustness, equity, phasing, candidate appendix",
        "d.dossier_html": "Decision Dossier, offline HTML version",
        "d.cockpit": "Decision Cockpit workbook (multi-sheet XLSX)",
        "d.gpkg": "GeoPackage: {layers} (each in an EPSG:5253 and an EPSG:4326 copy)",
        "d.phases": "Phasing plan ({rule} rule, {n} equal-budget phases), CSV",
        "d.atlas": "Neighbourhood atlas, {ilce} (district touched by the portfolio)",
        "d.readme": "This file",
        "d.readme_en": "README, English",
        "atlas_off": "Atlas PDFs were not requested.",
    },
}


def claim_lines(lang: str) -> list[str]:
    lines = list(T[lang]["claim_extra"])
    try:
        from .scorecard import claim_boundary

        lines += [re.sub(r"<[^>]+>", "", line) for line in claim_boundary(lang)]  # scorecard strings carry ReportLab <b> tags
    except Exception:  # noqa: BLE001 - the extra lines above already state the boundary
        pass
    return lines


# ---------------------------------------------------------------- engine

class BundleEngine:
    """Builds delivery packages from the engines the other extensions hold (resolved lazily)."""

    def __init__(self, final_runs: Any, providers: dict[str, Callable[[], Any]], platform_root: Path | None = None,
                 work_dir: Path | None = None):
        self.final_runs = final_runs
        self.providers = providers
        self.platform_root = Path(platform_root) if platform_root else None
        self._work_dir: Path | None = Path(work_dir) if work_dir else None
        self._owns_work_dir = work_dir is None
        self.jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._sem = threading.Semaphore(1)
        self._closed = False

    @property
    def work_dir(self) -> Path:
        """Created on the first job only; removed by close() (app shutdown / interpreter exit)."""
        with self._lock:
            if self._work_dir is None:
                self._work_dir = Path(tempfile.mkdtemp(prefix=WORK_PREFIX))
                atexit.register(self.close)
            return self._work_dir

    def close(self) -> None:
        """Remove the temp work dir this engine created (not a caller-supplied one)."""
        with self._lock:
            wd, owned = self._work_dir, self._owns_work_dir
            self._closed = True
        if wd is not None and owned:
            shutil.rmtree(wd, ignore_errors=True)

    def provider(self, name: str) -> Any:
        fn = self.providers.get(name)
        if fn is None:
            raise RuntimeError(f"{name} motoru yok")
        inst = fn()
        if inst is None:
            raise RuntimeError(f"{name} motoru yüklenmemiş")
        return inst

    # ------------------------------------------------------------ request
    def resolve(self, run_id: Any, solution_id: Any) -> tuple[Any, dict[str, Any]]:
        rid, sid = str(run_id or "").strip(), str(solution_id or "").strip()
        if not rid or not sid:
            raise BundleInvalid("run_id ve solution_id gerekli.")
        try:
            run = self.final_runs.get(rid)
        except LookupError as exc:
            raise BundleNotFound(f"Yayımlanmış koşu yok: {rid}") from exc
        for sol in (run.contract.get("pareto_front") or {}).get("solutions") or []:
            if str(sol.get("solution_id")) == sid:
                return run, sol
        raise BundleNotFound(f"Koşuda böyle bir çözüm yok: {sid}")

    @staticmethod
    def candidate_ids(sol: dict[str, Any]) -> list[str]:
        return [str(i.get("candidate_id")) for i in sol.get("selected_interventions") or [] if i.get("candidate_id")]

    @staticmethod
    def mode_of(run: Any) -> str:
        try:
            from .ext_phasing import infer_mode_from_run

            return infer_mode_from_run(run.run_id, run.contract)
        except Exception:  # noqa: BLE001
            return "emergency" if "afet" in run.run_id.lower() else "daily"

    def touched_ilce(self, ids: list[str]) -> list[str]:
        if not ids:
            return []
        pool = self.provider("sites").pool()
        sub = pool[pool["candidate_id"].isin(ids)]
        return sorted({str(x).upper() for x in sub["ilce_key"].dropna()})

    # ------------------------------------------------------------ items
    def item_dossier(self, run: Any, sid: str, lang: str, out: Path, ctx: dict[str, Any]) -> list[tuple[str, Path, str]]:
        from .ext_dossier import SECTIONS

        eng = self.provider("dossier")
        files = []
        for fmt_, key in (("pdf", "d.dossier_pdf"), ("html", "d.dossier_html")):
            ctx["check"]()
            body, _meta = eng.build(run.run_id, [sid], list(SECTIONS), lang, fmt_)
            path = out / f"dossier.{fmt_}"
            path.write_bytes(body if isinstance(body, (bytes, bytearray)) else str(body).encode("utf-8"))
            files.append((path.name, path, key))
        return files

    def item_cockpit(self, run: Any, sid: str, lang: str, out: Path, ctx: dict[str, Any]) -> list[tuple[str, Path, str]]:
        from .ext_cockpit import build_xlsx, workbook_sheets

        res = self.provider("cockpit").summary(None, run.run_id, sid)
        path = out / "cockpit.xlsx"
        path.write_bytes(build_xlsx(workbook_sheets(res, lang)))
        return [(path.name, path, "d.cockpit")]

    def item_phases(self, run: Any, sid: str, lang: str, out: Path, ctx: dict[str, Any]) -> list[tuple[str, Path, str]]:
        from .ext_phasing import plan_to_csv

        plan = self.provider("phasing").plan(run_id=run.run_id, solution_id=sid, rule=PHASING_RULE, n_phases=PHASING_PHASES,
                                             include_geojson=False)
        path = out / "phases.csv"
        path.write_text(plan_to_csv(plan), encoding="utf-8")
        return [(path.name, path, "d.phases")]

    def item_atlas(self, run: Any, sid: str, lang: str, out: Path, ctx: dict[str, Any]) -> list[tuple[str, Path, str]]:
        from .ext_atlas import atlas_pdf

        data = self.provider("atlas")
        ilces = ctx["ilce"]
        if not ilces:
            raise RuntimeError("portföy hiçbir ilçeye dokunmuyor (aday yok)")
        (out / "atlas").mkdir(exist_ok=True)
        files = []
        totals = {i: len(data.index(i)) for i in ilces}
        grand = max(1, sum(totals.values()))
        done_before = 0
        for ilce in ilces:
            def prog(done: int, total: int, base: int = done_before) -> None:
                ctx["check"]()
                ctx["sub"]((base + done) / grand, f"atlas {ilce} {done}/{total}")
            body = atlas_pdf(data, ilce, lang, run.run_id, sid, progress=prog)
            path = out / "atlas" / f"atlas_{_safe(ilce)}.pdf"
            path.write_bytes(body)
            from engine.placenames import district_name

            files.append((f"atlas/{path.name}", path, ("d.atlas", {"ilce": district_name(ilce) or ilce})))
            done_before += totals[ilce]
        return files

    def item_gpkg(self, run: Any, sid: str, lang: str, out: Path, ctx: dict[str, Any]) -> list[tuple[str, Path, str]]:
        """Each layer is isolated; failed layers are reported, the file exists if at least one layer was written."""
        import geopandas as gpd

        ids = ctx["ids"]
        mode = self.mode_of(run)
        path = out / "portfolio.gpkg"
        written: list[str] = []
        meta_base = {"PARETIZ_RUN_ID": run.run_id, "PARETIZ_SOLUTION_ID": sid,
                     "PARETIZ_CONTRACT_SHA256": str(run.entry.get("contract_sha256") or ""),
                     "PARETIZ_STATUS": "exploratory",
                     "PARETIZ_NOTE": "Analitik katman EPSG:5253; web kopyası EPSG:4326. Eksik değerler NULL bırakılmıştır."}

        def write(name: str, frame: Any) -> None:
            if frame is None or not len(frame):
                raise RuntimeError("katmanda kayıt yok")
            frame = _clean_frame(frame)
            if frame.crs is None or frame.crs.to_epsg() != 5253:
                frame = frame.to_crs(epsg=5253)
            meta = {**meta_base, "PARETIZ_LAYER": name}
            frame.to_file(path, layer=f"{name}_epsg5253", driver="GPKG", engine="pyogrio", layer_metadata=meta)
            frame.to_crs(epsg=4326).to_file(path, layer=f"{name}_epsg4326", driver="GPKG", engine="pyogrio", layer_metadata=meta)
            written.append(name)

        def mahalle() -> Any:
            if "mahalle" not in ctx:
                src = (self.platform_root / "data" / "paper01" / "a01_fur_mahalle.parquet") if self.platform_root else None
                if src is None or not src.is_file():
                    raise RuntimeError("mahalle sınırları (data/paper01/a01_fur_mahalle.parquet) yok")
                from engine.placenames import district_name, mahalle_name

                frame = gpd.read_parquet(src, columns=["unit_id", "geometry"]).to_crs(epsg=5253)
                frame.insert(1, "ilce_ad", frame["unit_id"].map(lambda u: district_name(str(u).split("|", 1)[0])))
                frame.insert(2, "mahalle_ad", frame["unit_id"].map(lambda u: mahalle_name(u)))
                ctx["mahalle"] = frame
            return ctx["mahalle"]

        def candidates() -> Any:
            if not ids:
                raise RuntimeError("portföyde aday yok")
            pool = self.provider("sites").pool()
            keep = [c for c in ("candidate_id", "candidate_type", "ilce_key", "mahalle", "unit_id", "area_m2", "audit_class",
                                "ownership_class", "implementation_instrument", "q_j", "dK_DAILY", "dK_S2", "insufficiency_rate",
                                "vulnerability_index", "final_class", "geometry") if c in pool.columns]
            sub = pool[pool["candidate_id"].isin(ids)][keep].reset_index(drop=True)
            missing = sorted(set(ids) - set(sub["candidate_id"]))
            if missing:
                ctx["notes"].append(f"candidates: {len(missing)} aday havuzda bulunamadı ({', '.join(missing[:5])}{'…' if len(missing) > 5 else ''})")
            order = {c: i for i, c in enumerate(ids)}
            sub["portfolio_order"] = sub["candidate_id"].map(order)
            from engine.placenames import district_name, mahalle_name

            if "ilce_key" in sub.columns:
                sub["ilce_ad"] = sub["ilce_key"].map(district_name)
            if "unit_id" in sub.columns:
                sub["mahalle_ad"] = sub["unit_id"].map(lambda u: mahalle_name(u))
            return gpd.GeoDataFrame(sub, geometry="geometry", crs=pool.crs)

        def equity() -> Any:
            rows = self.provider("equity").mahalle_rows(run.run_id, sid)
            import pandas as pd

            df = pd.DataFrame(rows)
            m = mahalle().merge(df, on="unit_id", how="right")
            return gpd.GeoDataFrame(m, geometry="geometry", crs=5253)

        def standards() -> Any:
            res = self.provider("standards").evaluate(scale="mahalle", run_id=run.run_id, solution_id=sid, mode=mode,
                                                      include_geometry=False)
            import pandas as pd

            df = pd.DataFrame(res.get("rows") or [])
            if df.empty:
                raise RuntimeError("standart değerlendirmesi boş döndü")
            m = mahalle().merge(df, on="unit_id", how="right")
            return gpd.GeoDataFrame(m, geometry="geometry", crs=5253)

        def robustness() -> Any:
            mat = self.provider("robust").matrix(mode="afet" if mode == "emergency" else "gundelik", threshold=ROBUST_THRESHOLD)
            import pandas as pd

            rows = [{k: v for k, v in r.items() if k not in ("shares", "lon", "lat")} for r in mat.get("candidates") or []]
            df = pd.DataFrame(rows)
            if df.empty:
                raise RuntimeError("sağlamlık matrisi boş")
            df["in_portfolio"] = df["candidate_id"].isin(ids)
            df["assembled_run_id"] = mat.get("assembled_run_id")
            pool = self.provider("sites").pool()
            geo = pool[["candidate_id", "geometry"]].reset_index(drop=True)
            m = geo.merge(df, on="candidate_id", how="inner")
            return gpd.GeoDataFrame(m, geometry="geometry", crs=pool.crs)

        builders = {"candidates": candidates, "mahalle_equity": equity, "mahalle_standards": standards, "robustness": robustness}
        for name in GPKG_LAYERS:
            ctx["check"]()
            try:
                write(name, builders[name]())
            except BundleCancelled:
                raise
            except Exception as exc:  # noqa: BLE001 - one layer must not sink the package
                ctx["failed"].append({"item": f"portfolio.gpkg/{name}", "reason": _reason(exc)})
        if not written:
            raise RuntimeError("hiçbir katman yazılamadı")
        ctx["gpkg_layers"] = written
        return [(path.name, path, ("d.gpkg", {"layers": ", ".join(written)}))]

    # ------------------------------------------------------------ build
    def build(self, job: dict[str, Any]) -> None:
        run, sol = self.resolve(job["run_id"], job["solution_id"])
        sid = job["solution_id"]
        lang = job["lang"]
        out = Path(job["dir"]) / "content"
        out.mkdir(parents=True, exist_ok=True)
        ids = self.candidate_ids(sol)
        ctx: dict[str, Any] = {"ids": ids, "failed": [], "notes": []}

        def check() -> None:
            if job.get("cancel"):
                raise BundleCancelled("iptal edildi")

        steps = ["dossier", "cockpit", "gpkg", "phases"] + (["atlas"] if job["include_atlas"] else [])
        job["steps"] = [{"item": s, "status": "pending"} for s in steps]

        def sub(frac: float, label: str) -> None:
            i = job["_step"]
            job["progress"] = round((i + max(0.0, min(1.0, frac))) / (len(steps) + 1), 4)
            job["label"] = label

        ctx["check"], ctx["sub"] = check, sub
        if job["include_atlas"]:
            try:
                ctx["ilce"] = self.touched_ilce(ids)
            except Exception as exc:  # noqa: BLE001
                ctx["ilce"] = []
                ctx["notes"].append(f"ilçe listesi kurulamadı: {_reason(exc)}")
        files: list[tuple[str, Path, Any]] = []
        total = 0
        for i, step in enumerate(steps):
            check()
            job["_step"] = i
            sub(0.0, step)
            job["steps"][i]["status"] = "running"
            t0 = time.perf_counter()
            try:
                made = getattr(self, f"item_{step}")(run, sid, lang, out, ctx)
                size = sum(p.stat().st_size for _, p, _ in made)
                if total + size > MAX_BYTES:
                    for _, p, _ in made:
                        p.unlink(missing_ok=True)
                    raise BundleTooLarge(f"paket {MAX_BYTES // (1024 * 1024)} MB sınırını aşardı ({size / 1e6:.1f} MB)")
                total += size
                files += made
                job["steps"][i]["status"] = "done"
            except BundleCancelled:
                job["steps"][i]["status"] = "cancelled"
                raise
            except Exception as exc:  # noqa: BLE001 - per-item failure isolation
                job["steps"][i]["status"] = "failed"
                ctx["failed"].append({"item": step, "reason": _reason(exc)})
            job["steps"][i]["seconds"] = round(time.perf_counter() - t0, 2)
        check()
        job["_step"] = len(steps)
        sub(0.0, "zip")
        generated = datetime.now(timezone.utc).isoformat(timespec="seconds")
        info = {"run_id": run.run_id, "solution_id": sid, "title": run.contract.get("title"),
                "contract_sha256": run.entry.get("contract_sha256"),
                "code_revision": (run.contract.get("provenance") or {}).get("code_revision") or run.contract.get("code_revision"),
                "research_result_ready": bool(run.contract.get("research_result_ready")), "generated": generated,
                "n_candidates": len(ids), "lang": lang, "include_atlas": job["include_atlas"]}
        listing = [(arc, p, desc) for arc, p, desc in files]
        readmes = [("README.md", "tr")] + ([("README.en.md", "en")] if job["readme_en"] or lang == "en" else [])
        for name, rl in readmes:
            path = out / name
            path.write_text(readme(info, listing, ctx["failed"], ctx["notes"], rl, readmes), encoding="utf-8")
            files.append((name, path, "d.readme" if rl == "tr" else "d.readme_en"))
        manifest = {"package": "paretiz_delivery_package", "schema": "1.0", "status": "exploratory", **info,
                    "failed": ctx["failed"], "notes": ctx["notes"],
                    "files": [{"path": arc, "sha256": sha256_file(p), "bytes": p.stat().st_size} for arc, p, _ in sorted(files)]}
        mpath = out / "MANIFEST.json"
        mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        files.append(("MANIFEST.json", mpath, None))
        zpath = Path(job["dir"]) / f"paretiz_teslim_{_safe(run.run_id, 40)}_{_safe(sid, 20)}.zip"
        with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for arc, p, _ in files:
                check()
                zf.write(p, arcname=arc)
        shutil.rmtree(out, ignore_errors=True)
        job.update({"zip": str(zpath), "zip_name": zpath.name, "bytes": zpath.stat().st_size, "failed": ctx["failed"],
                    "notes": ctx["notes"], "files": [m["path"] for m in manifest["files"]] + ["MANIFEST.json"],
                    "contract_sha256": info["contract_sha256"]})

    # ------------------------------------------------------------ jobs
    def start(self, run_id: Any, solution_id: Any, lang: Any = "tr", include_atlas: Any = False, readme_en: Any = False) -> dict[str, Any]:
        lang = str(lang or "tr").lower()
        if lang not in ("tr", "en"):
            raise BundleInvalid("lang: tr | en")
        for name, v in (("include_atlas", include_atlas), ("readme_en", readme_en)):
            if not isinstance(v, bool):
                raise BundleInvalid(f"{name} true/false olmalı.")
        run, _ = self.resolve(run_id, solution_id)  # 404/422 before a job exists
        self._check_capacity()
        job_id = uuid.uuid4().hex[:12]
        jdir = self.work_dir / job_id
        jdir.mkdir(parents=True, exist_ok=True)
        job = {"job_id": job_id, "run_id": run.run_id, "solution_id": str(solution_id).strip(), "lang": lang,
               "include_atlas": include_atlas, "readme_en": readme_en, "status": "queued", "progress": 0.0, "label": "",
               "steps": [], "failed": [], "notes": [], "error": None, "created": time.time(), "seconds": None,
               "zip": None, "bytes": None, "cancel": False, "dir": str(jdir), "_step": 0, "_downloads": 0}
        with self._lock:
            if self._active_locked() >= MAX_ACTIVE_JOBS:
                shutil.rmtree(jdir, ignore_errors=True)
                raise BundleBusy(self._busy_text())
            self.jobs[job_id] = job
            self._purge()

        def work() -> None:
            with self._sem:
                with self._lock:
                    if job["cancel"]:
                        job["status"] = "cancelled"
                        shutil.rmtree(jdir, ignore_errors=True)
                        return
                    job["status"] = "running"
                t0 = time.perf_counter()
                try:
                    self.build(job)
                    with self._lock:
                        # A cancel that arrives after the last cancellation check is too late: the package exists.
                        job["status"], job["progress"], job["label"], job["cancel"] = "done", 1.0, "", False
                except BundleCancelled:
                    with self._lock:
                        job["status"] = "cancelled"
                    shutil.rmtree(jdir, ignore_errors=True)
                except Exception as exc:  # noqa: BLE001 - reported to the poller
                    log.exception("bundle job %s failed", job_id)
                    with self._lock:
                        job["status"], job["error"], job["cancel"] = "error", _reason(exc), False
                job["seconds"] = round(time.perf_counter() - t0, 1)
                with self._lock:
                    self._purge()

        threading.Thread(target=work, name=f"bundle-{job_id}", daemon=True).start()
        return self.public(job)

    def _active_locked(self) -> int:
        return sum(1 for j in self.jobs.values() if j["status"] in ("queued", "running"))

    def _busy_text(self) -> str:
        return f"Aynı anda en çok {MAX_ACTIVE_JOBS} paket işi kuyrukta ya da çalışıyor olabilir; biri bitince yeniden deneyin."

    def _check_capacity(self) -> None:
        with self._lock:
            if self._active_locked() >= MAX_ACTIVE_JOBS:
                raise BundleBusy(self._busy_text())

    def active(self) -> int:
        with self._lock:
            return self._active_locked()

    def _purge(self) -> None:
        """Call with the lock held. Keeps the last KEEP_JOBS finished jobs; never removes a zip being downloaded."""
        finished = sorted((j for j in self.jobs.values() if j["status"] in ("done", "error", "cancelled")), key=lambda j: j["created"])
        for j in finished[:-KEEP_JOBS] if len(finished) > KEEP_JOBS else []:
            if j.get("_downloads", 0) > 0:
                continue
            shutil.rmtree(j["dir"], ignore_errors=True)
            self.jobs.pop(j["job_id"], None)

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self.jobs.get(job_id)
        if job is None:
            raise BundleNotFound("Böyle bir paket işi yok (ya da süresi doldu).")
        return job

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self.jobs.get(job_id)
            if job is None:
                raise BundleNotFound("Böyle bir paket işi yok (ya da süresi doldu).")
            if job["status"] in ("queued", "running"):
                job["cancel"] = True
            out = self.public(job)
        return out

    def download_begin(self, job_id: str) -> dict[str, Any]:
        """Pins a finished job while its zip streams (purge skips it); pair with download_end()."""
        with self._lock:
            job = self.jobs.get(job_id)
            if job is None:
                raise BundleNotFound("Böyle bir paket işi yok (ya da süresi doldu).")
            job["_downloads"] = job.get("_downloads", 0) + 1
            return job

    def download_end(self, job_id: str) -> None:
        with self._lock:
            job = self.jobs.get(job_id)
            if job is not None:
                job["_downloads"] = max(0, job.get("_downloads", 0) - 1)
                self._purge()

    def listing(self) -> list[dict[str, Any]]:
        with self._lock:
            jobs = sorted(self.jobs.values(), key=lambda j: -j["created"])
            return [self.public(j) for j in jobs]

    @staticmethod
    def public(job: dict[str, Any]) -> dict[str, Any]:
        out = {k: v for k, v in dict(job).items() if k not in ("zip", "dir", "cancel", "_step", "_downloads")}
        out["ready"] = job["status"] == "done" and bool(job.get("zip")) and Path(job["zip"]).is_file()
        out["cancel_requested"] = bool(job.get("cancel"))
        return out


_PATH_RE = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/(?:Users|home|tmp|var|mnt|private|opt|srv)/)[^\s'\",;)]*")


def _reason(exc: BaseException, limit: int = 160) -> str:
    """Short client-facing failure text: message with local paths removed + exception class (full text is logged)."""
    log.warning("bundle item failure: %s: %s", exc.__class__.__name__, exc)
    text = " ".join(_PATH_RE.sub("<yol>", str(exc).strip()).split())[:limit]
    name = exc.__class__.__name__
    return f"{text} ({name})" if text else name


def sweep_stale(max_age_s: float = STALE_SWEEP_S, root: Path | None = None) -> dict[str, int]:
    """Remove ``paretiz_bundle_*`` directories in the temp dir older than ``max_age_s`` (by mtime). Returns counts."""
    base = Path(root) if root else Path(tempfile.gettempdir())
    now = time.time()
    removed, freed = 0, 0
    try:
        entries = list(os.scandir(base))
    except OSError:
        return {"removed": 0, "bytes": 0}
    for entry in entries:
        if not entry.name.startswith(WORK_PREFIX):
            continue
        try:
            if not entry.is_dir(follow_symlinks=False) or now - entry.stat(follow_symlinks=False).st_mtime < max_age_s:
                continue
            size = sum(f.stat().st_size for f in Path(entry.path).rglob("*") if f.is_file())
        except OSError:
            continue
        shutil.rmtree(entry.path, ignore_errors=True)
        if not Path(entry.path).exists():
            removed += 1
            freed += size
    return {"removed": removed, "bytes": freed}


def _clean_frame(frame: Any) -> Any:
    """Object columns of mixed scalars confuse OGR: dicts/lists become JSON, other objects strings; NaN stays NULL."""
    frame = frame.copy()
    for col in frame.columns:
        if col == frame.geometry.name:
            continue
        if frame[col].dtype == object:
            def conv(v: Any) -> Any:
                if v is None or (isinstance(v, float) and not math.isfinite(v)):
                    return None
                if isinstance(v, (dict, list, tuple)):
                    return json.dumps(v, ensure_ascii=False, default=str)
                if isinstance(v, (str, int, float, bool)):
                    return v if not isinstance(v, (int, float)) or isinstance(v, bool) else str(v)
                return str(v)
            frame[col] = frame[col].map(conv)
    return frame


def readme(info: dict[str, Any], files: list[tuple[str, Path, Any]], failed: list[dict[str, str]], notes: list[str], lang: str,
           readmes: list[tuple[str, str]]) -> str:
    L = T[lang]

    def desc(d: Any) -> str:
        if isinstance(d, tuple):
            key, params = d
            text = L[key]
            params = {**params, "rule": PHASING_RULE, "n": PHASING_PHASES}
            return text.format(**params)
        if d == "d.phases":
            return L[d].format(rule=PHASING_RULE, n=PHASING_PHASES)
        return L.get(d, str(d)) if d else ""

    lines = [f"# {L['title']}", "", L["intro"], "", f"## {L['meta']}", ""]
    meta = [(L["run"], info["run_id"]), (L["solution"], info["solution_id"]), (L["title_run"], info.get("title") or "—"),
            (L["contract"], info.get("contract_sha256") or "—"), (L["code"], info.get("code_revision") or "—"),
            (L["ready"], "true" if info["research_result_ready"] else "false"), (L["n_cand"], str(info["n_candidates"])),
            (L["lang"], info["lang"]), (L["generated"], info["generated"])]
    lines += [f"- **{k}:** `{v}`" for k, v in meta]
    lines += ["", f"## {L['contents']}", "", f"| {L['file']} | {L['desc']} | {L['size']} |", "|---|---|---|"]
    for arc, p, d in sorted(files, key=lambda x: x[0]):
        lines.append(f"| `{arc}` | {desc(d)} | {p.stat().st_size} |")
    for name, rl in readmes:
        lines.append(f"| `{name}` | {L['d.readme'] if rl == lang else L['d.readme_en'] if rl == 'en' else 'README'} | — |")
    lines.append("| `MANIFEST.json` | SHA-256 + bytes | — |")
    if not info.get("include_atlas"):
        lines += ["", L["atlas_off"]]
    lines += ["", f"## {L['failed']}", ""]
    if failed:
        lines += [f"- {L['failed_line'].format(item=f['item'], reason=f['reason'])}" for f in failed]
    else:
        lines.append(L["failed_none"])
    if notes:
        lines += [""] + [f"- {n}" for n in notes]
    lines += ["", f"## {L['claims']}", ""] + [f"- {c}" for c in claim_lines(lang)]
    lines += ["", L["verify"], ""]
    return "\n".join(lines)
