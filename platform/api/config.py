"""Application identity and the served-source fingerprint (pattern from DİRİ ``app/config.py``)."""

from __future__ import annotations

import hashlib
from pathlib import Path

APP_TITLE = "PARETİZ · İzmir Kamusal Park Portföyü Karar Destek Sistemi"
APP_VERSION = "3.0.0"

PLATFORM_ROOT = Path(__file__).resolve().parents[1]
_FINGERPRINT_DIRS = ("api", "engine")
_STATIC_SUFFIXES = {".js", ".css", ".html"}


def source_fingerprint(platform_root: Path = PLATFORM_ROOT) -> str:
    """Short content hash of the application source a process would serve.

    A long-running dev server keeps answering with the code it was started
    from. ``/api/health`` publishes this so the browser-test runner can refuse
    to test a stale server against an edited working tree. Vendored libraries
    are excluded: they are pinned by version and checked by their own test.
    """
    digest = hashlib.blake2b(digest_size=8)
    files: list[Path] = []
    for folder in _FINGERPRINT_DIRS:
        files += sorted((platform_root / folder).glob("*.py"))
    files += sorted(
        path for path in (platform_root / "static").glob("*")
        if path.is_file() and path.suffix in _STATIC_SUFFIXES
    )
    for path in files:
        digest.update(path.relative_to(platform_root).as_posix().encode("utf-8"))
        try:
            digest.update(path.read_bytes())
        except OSError:  # a file removed mid-scan must not break the health check
            digest.update(b"<unreadable>")
    return digest.hexdigest()
