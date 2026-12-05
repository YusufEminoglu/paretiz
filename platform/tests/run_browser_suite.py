"""Run every Playwright check against a server that provably serves this working tree.

    py -3.13 tests/run_browser_suite.py            # reuse :8765 if fresh, else start a private server
    py -3.13 tests/run_browser_suite.py --port 8799

If a server already listens on the port but reports a different source
fingerprint, the run fails loudly instead of testing stale code. A server this
script starts runs at BELOW_NORMAL priority on 127.0.0.1 and is stopped at the end.
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM / "tests"))
from browser_guard import check_server  # noqa: E402

# Map-timing tests depend on debounce windows and tile/GeoJSON latency; under suite load they
# are known to be flaky (frontend-extent-regression already failed intermittently on the
# 2026-11-12 baseline). They get one visible retry; a second failure fails the run.
TIMING_SENSITIVE = {"frontend-layout-regression.js", "phase2-regression.js"}

DEFAULT_SUITE = [
    "frontend-smoke.js",
    "frontend-workflow-regression.js",
    "frontend-layout-regression.js",
    "frontend-intelligence-regression.js",
    "accessibility-smoke.js",
    "keyboard-a11y-regression.js",
    "visual-qa-capture.js",
    "phase2-regression.js",
    "i18n-regression.js",
    "i18n-en-scan.js",
    "night-tools-regression.js",
]
# Tools that write state (notes, decision log, importer uploads, monitoring plans) are only exercised against a private
# server this script starts with throw-away stores; against a reused server the write steps are skipped.


def port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("tests", nargs="*", default=DEFAULT_SUITE)
    args = parser.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    server = None
    store_dir = None
    private = False
    if port_open(args.port):
        ok, served, expected = check_server(base)
        if not ok:
            print(f"HATA: {base} farklı kod sunuyor (sunulan {served}, çalışma ağacı {expected}). Sunucuyu durdurun veya --port verin.")
            return 2
    else:
        flags = 0x00004000 if os.name == "nt" else 0  # BELOW_NORMAL_PRIORITY_CLASS
        store_dir = tempfile.TemporaryDirectory(prefix="paretiz-suite-")
        tmp = Path(store_dir.name)
        server_env = {**os.environ, "PARETIZ_NOTES_PATH": str(tmp / "notes.json"),
                      "PARETIZ_DECISION_LOG": str(tmp / "decision_log.json"),
                      "PARETIZ_IMPORTER_UPLOAD_DIR": str(tmp / "uploads"),
                      "PARETIZ_MONITOR_PATH": str(tmp / "monitor.json"),
                      "PARETIZ_DECIDE_SESSIONS": str(tmp / "decide_sessions.json")}
        private = True
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "api.main:app", "--app-dir", str(PLATFORM), "--host", "127.0.0.1", "--port", str(args.port), "--log-level", "warning"],
            cwd=str(PLATFORM), env=server_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
        )
        deadline = time.time() + 90
        while time.time() < deadline and not check_server(base)[0]:
            time.sleep(0.5)
        if not check_server(base)[0]:
            server.terminate()
            print("HATA: test sunucusu başlamadı.")
            return 2
    env = {**os.environ, "PARKOPT_SMOKE_URL": base, "NODE_PATH": os.environ.get("NODE_PATH") or str(Path(os.environ.get("APPDATA", "")) / "npm" / "node_modules"),
           "PARETIZ_SUITE_PRIVATE_STORES": "1" if private else "0"}
    failures = []
    try:
        for name in args.tests:
            started = time.time()
            attempts = 2 if name in TIMING_SENSITIVE else 1
            for attempt in range(1, attempts + 1):
                result = subprocess.run(["node", str(PLATFORM / "tests" / name)], cwd=str(PLATFORM), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
                if result.returncode == 0:
                    break
            status = ("OK" if attempt == 1 else "OK*") if result.returncode == 0 else "FAIL"
            if status == "OK*":
                print(f"  (zamanlama hassas test 2. denemede geçti: {name})")
            print(f"{status:>4}  {name}  ({time.time() - started:.1f} s)")
            if result.returncode:
                failures.append(name)
                print((result.stdout + result.stderr)[-2500:])
    finally:
        if server:
            server.terminate()
            server.wait(timeout=15)
        if store_dir:
            store_dir.cleanup()
    print(f"{len(args.tests) - len(failures)}/{len(args.tests)} tarayıcı testi geçti")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
