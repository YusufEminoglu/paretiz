"""Atomic, immutable publishing of ``paretiz_core`` final runs into the platform store.

Staging is a run directory written by ``src/paretiz_core``, normally
``06_analysis_outputs/final_runs/<run_id>/``. ``publish_run`` validates its
output contract (``contracts/final_run_v1.schema.json``), verifies the SHA-256 of
every file the contract lists, copies contract + files to
``<published>/final_runs/<run_id>/`` and only then swaps ``manifest.json``
(write temp + ``os.replace``) under a lock file. The manifest swap is the single
commit point: a failure before it leaves the previous publication untouched.

Runs are immutable (final_runner_spec §6): publishing an existing ``run_id``
with different contract bytes is refused; a corrected run needs a new run_id.
The source directory is only read.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine.final_runs import NATIVE_SIBLINGS, PUBLISHED_SCHEMA, find_contract, normalize_contract, sha256_of, validate_contract

PLATFORM_ROOT = Path(__file__).resolve().parents[1]
THESIS_ROOT = Path(os.environ.get("PARETIZ_DATA_ROOT", "").strip() or PLATFORM_ROOT.parent).expanduser()
DEFAULT_STAGING = THESIS_ROOT / "06_analysis_outputs" / "final_runs"


class PublishError(RuntimeError):
    pass


def published_dir() -> Path:
    configured = os.environ.get("PARETIZ_PUBLISHED_DIR")
    path = Path(configured).expanduser() if configured else PLATFORM_ROOT / ".local" / "published"
    return path.resolve()


def read_manifest(published: Path) -> dict[str, Any]:
    path = published / "manifest.json"
    if not path.exists():
        return {"schema": PUBLISHED_SCHEMA, "generated_at": None, "runs": {}}
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("schema") != PUBLISHED_SCHEMA:
        raise PublishError(f"beklenmeyen manifest şeması: {manifest.get('schema')!r}")
    return manifest


@contextmanager
def manifest_lock(published: Path, timeout_s: float = 120, stale_s: float = 900):
    """Exclusive lock file next to the manifest (O_EXCL works on NTFS)."""
    published.mkdir(parents=True, exist_ok=True)
    lock = published / "manifest.lock"
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()} {datetime.now(timezone.utc).isoformat()}".encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > stale_s:
                    lock.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > deadline:
                raise PublishError(f"yayın kilidi alınamadı: {lock}")
            time.sleep(0.25)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def _copy_verified(src: Path, dest: Path, expected_sha: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    shutil.copy2(src, tmp)
    if sha256_of(tmp) != expected_sha:
        tmp.unlink(missing_ok=True)
        raise PublishError(f"kopya sonrası sha256 uyuşmuyor: {dest}")
    os.replace(tmp, dest)


def plan_run(run_dir: Path) -> dict[str, Any]:
    """Validate a staging run directory and return the publication plan (no writes)."""
    run_dir = Path(run_dir).resolve()
    try:
        contract_path = find_contract(run_dir)
    except FileNotFoundError as exc:
        raise PublishError(str(exc)) from exc
    try:
        raw = json.loads(contract_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PublishError(f"sözleşme okunamadı: {exc}") from exc
    contract = normalize_contract(raw)
    problems = validate_contract(contract)
    if problems:
        raise PublishError("sözleşme geçersiz: " + "; ".join(problems))
    files = []
    listed = list(contract.get("files", []) or [])
    if contract.get("native_schema"):
        # paretiz_core does not list sibling hashes in the contract; hash the small evidence files
        # now. Allocation parquets stay in place and are referenced by path + sha256 in the contract.
        listed = [{"path": name, "sha256": sha256_of(run_dir / name), "role": "paretiz_core_evidence"}
                  for name in NATIVE_SIBLINGS if (run_dir / name).is_file()]
    for item in listed:
        src = (run_dir / item["path"]).resolve()
        if run_dir not in src.parents or not src.is_file():
            raise PublishError(f"listelenen dosya yok veya koşu klasörü dışında: {item['path']}")
        actual = sha256_of(src)
        if actual.lower() != item["sha256"].lower():
            raise PublishError(f"sha256 uyuşmuyor: {item['path']}")
        files.append({"path": item["path"], "sha256": actual, "bytes": src.stat().st_size, "role": item.get("role"), "_src": src})
    return {
        "run_id": contract["run_id"],
        "contract_src": contract_path,
        "contract_sha256": sha256_of(contract_path),
        "status": contract["status"],
        "research_result_ready_claimed": contract["research_result_ready"],
        "files": files,
        "source_dir": run_dir.relative_to(THESIS_ROOT).as_posix() if THESIS_ROOT in run_dir.parents else run_dir.name,
    }


def publish_run(run_dir: Path, published: Path | None = None, dry_run: bool = False) -> dict[str, Any]:
    published = (published or published_dir()).resolve()
    plan = plan_run(run_dir)
    run_id = plan["run_id"]
    public = {k: v for k, v in plan.items() if k != "contract_src"}
    public["files"] = [{k: v for k, v in f.items() if k != "_src"} for f in plan["files"]]
    existing = read_manifest(published)["runs"].get(run_id)
    if existing:
        if existing["contract_sha256"] == plan["contract_sha256"]:
            return {**public, "action": "unchanged"}
        raise PublishError(f"{run_id} zaten farklı içerikle yayımlanmış; nihai koşular değiştirilemez, yeni run_id kullanın")
    if dry_run:
        return {**public, "action": "dry_run"}

    target = published / "final_runs" / run_id
    contract_rel = (Path("final_runs") / run_id / plan["contract_src"].name).as_posix()
    _copy_verified(plan["contract_src"], published / contract_rel, plan["contract_sha256"])
    for item in plan["files"]:
        _copy_verified(item["_src"], target / item["path"], item["sha256"])

    with manifest_lock(published):
        manifest = read_manifest(published)
        manifest["runs"][run_id] = {
            "contract_path": contract_rel,
            "contract_sha256": plan["contract_sha256"],
            "files": public["files"],
            "source_dir": plan["source_dir"],
            "status": plan["status"],
            "research_result_ready_claimed": plan["research_result_ready_claimed"],
            "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        manifest["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        tmp = published / f"manifest.json.{os.getpid()}.part"
        tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, published / "manifest.json")  # commit point
    return {**public, "action": "published"}


def verify(published: Path | None = None) -> list[dict[str, Any]]:
    """Re-hash every published contract and file against the manifest."""
    published = (published or published_dir()).resolve()
    rows = []
    for run_id, entry in read_manifest(published)["runs"].items():
        checks = [(entry["contract_path"], entry["contract_sha256"])]
        checks += [((Path("final_runs") / run_id / f["path"]).as_posix(), f["sha256"]) for f in entry.get("files", [])]
        for rel, expected in checks:
            path = published / rel
            rows.append({"run_id": run_id, "path": rel, "ok": path.is_file() and sha256_of(path) == expected})
    return rows


def verify_paper01(platform_root: Path = PLATFORM_ROOT) -> list[dict[str, Any]]:
    """Re-hash the copied Paper-01 sources against ``data/paper01/manifest.json``."""
    base = platform_root / "data" / "paper01"
    manifest_path = base / "manifest.json"
    if not manifest_path.is_file():
        return []
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rows = []
    for item in manifest.get("files", []):
        target, expected = item.get("target_path"), item.get("sha256")
        if not target or not expected:
            continue
        path = base / Path(target).name
        rows.append({"path": path.name, "ok": path.is_file() and sha256_of(path) == expected})
    return rows
