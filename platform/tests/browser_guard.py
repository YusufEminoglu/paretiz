"""Stale-server guard for the browser suite (pattern from DİRİ ``app/conftest.py``).

A dev server left running from an earlier session keeps serving the code it was
started with. Running Playwright against it would "pass" code that was never
loaded. ``check_server`` compares the ``source_fingerprint`` the server reports at
``/api/health`` with the fingerprint of the working tree.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
if str(PLATFORM) not in sys.path:
    sys.path.insert(0, str(PLATFORM))

from api.config import source_fingerprint  # noqa: E402


def check_server(base_url: str) -> tuple[bool, str | None, str]:
    """``(serves_working_tree, served_fingerprint, expected_fingerprint)``."""
    expected = source_fingerprint()
    try:
        with urllib.request.urlopen(f"{base_url.rstrip('/')}/api/health", timeout=5) as response:
            served = json.loads(response.read()).get("source_fingerprint")
    except (urllib.error.URLError, OSError, ValueError):
        return False, None, expected
    return bool(served) and served == expected, served, expected
