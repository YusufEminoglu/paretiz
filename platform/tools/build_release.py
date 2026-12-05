"""Build a PARETİZ release archive from committed code only.

    py -3.13 tools/build_release.py            # writes .local/release/paretiz-<version>-<sha>.zip (+ .sha256, manifest)
    py -3.13 tools/build_release.py --dry-run  # checks only

The archive is produced by ``git archive HEAD`` for the platform folder, so
uncommitted edits can never reach a release; the builder also refuses to run
while the platform folder has uncommitted or untracked changes. ``_archive/``,
``tests/`` and local state are excluded from the runtime package.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
REPO = PLATFORM.parent
PREFIX = PLATFORM.relative_to(REPO).as_posix()
EXCLUDE = ("_archive/", "tests/", ".local/", "test-results/", "pytest-cache-files-")


class ReleaseError(RuntimeError):
    pass


def _git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, encoding="utf-8")
    if result.returncode:
        raise ReleaseError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def build_release(dry_run: bool = False) -> dict:
    dirty = _git("status", "--porcelain", "--", PREFIX).strip()
    if dirty:
        raise ReleaseError("platform klasöründe commit edilmemiş değişiklik var; sürüm yalnız commit edilmiş koddan üretilir:\n" + dirty)
    sha = _git("rev-parse", "--short=10", "HEAD").strip()
    sys.path.insert(0, str(PLATFORM))
    from api.config import APP_VERSION

    name = f"paretiz-{APP_VERSION}-{sha}"
    if dry_run:
        return {"name": name, "commit": sha, "dry_run": True}
    raw = subprocess.run(["git", "archive", "--format=zip", "HEAD", PREFIX], cwd=REPO, capture_output=True, check=True).stdout
    out_dir = PLATFORM / ".local" / "release"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{name}.zip"
    files = []
    with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as dest:
        for info in source.infolist():
            rel = info.filename[len(PREFIX) + 1:] if info.filename.startswith(PREFIX + "/") else None
            if not rel or info.is_dir() or rel.startswith(EXCLUDE) or "/__pycache__/" in f"/{rel}":
                continue
            data = source.read(info)
            dest.writestr(f"{name}/{rel}", data)
            files.append({"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)})
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (out_dir / f"{name}.zip.sha256").write_text(f"{digest}  {target.name}\n", encoding="utf-8")
    manifest = {"name": name, "version": APP_VERSION, "commit": sha, "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "zip_sha256": digest, "files": files}
    (out_dir / f"{name}.manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {k: v for k, v in manifest.items() if k != "files"} | {"file_count": len(files), "zip": str(target)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(build_release(args.dry_run), ensure_ascii=False, indent=2))
    except ReleaseError as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
