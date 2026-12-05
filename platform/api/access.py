"""Who may reach PARETİZ (pattern from DİRİ ``app/access.py``).

Two modes, chosen by the environment:

* ``PARETIZ_AUTH_FILE`` unset (default): only this machine is served. A request
  from any other address gets 403, so an accidental ``--host 0.0.0.0`` start
  fails closed instead of publishing thesis data on the network.
* ``PARETIZ_AUTH_FILE`` set: every request needs HTTP Basic credentials listed
  in that file (one ``user:pbkdf2_sha256$iterations$salt$hash`` per line).
  Basic auth sends the password in clear text unless the connection is HTTPS,
  so put the app behind a TLS reverse proxy when you use it on a network.

``/api/health`` stays open in both modes (monitoring; it carries no data).

Manage users (from ``platform/``)::

    $env:PARETIZ_AUTH_FILE = "C:\\guvenli\\paretiz-kullanicilar.txt"
    py -3.13 -m api.access add-user AD
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import os
import secrets
import sys
import time
from pathlib import Path
from typing import Any

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 310_000  # OWASP 2023 guidance for PBKDF2-HMAC-SHA256
LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}  # testclient: Starlette's TestClient
OPEN_PATHS = {"/api/health"}
AUTH_ENV = "PARETIZ_AUTH_FILE"

_users_cache: tuple[str, float, dict[str, str]] | None = None
# PBKDF2 at full strength costs ~0.3 s; a map session makes many requests.
# A verified Authorization header is remembered by its SHA-256 (never the password).
_VERIFIED_TTL_S = 600
_verified: dict[str, tuple[str, float, str]] = {}
_dummy_hash: str | None = None


def hash_password(password: str, iterations: int = ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{ALGORITHM}${iterations}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(stored: str, password: str) -> bool:
    try:
        algorithm, iterations, salt_b64, hash_b64 = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
    except (ValueError, binascii.Error):
        return False
    return hmac.compare_digest(digest, expected)


def load_users(path: Path) -> dict[str, str]:
    """``user -> stored hash``; re-read when the file changes."""
    global _users_cache
    mtime = path.stat().st_mtime
    if _users_cache and _users_cache[0] == str(path) and _users_cache[1] == mtime:
        return _users_cache[2]
    users: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        name, stored = line.split(":", 1)
        users[name.strip()] = stored.strip()
    _users_cache = (str(path), mtime, users)
    return users


def _deny(status: int, code: str, message: str, headers: dict[str, str] | None = None) -> tuple[int, dict[str, Any], dict[str, str]]:
    return status, {"code": code, "message": message}, headers or {}


def check(path: str, client_host: str, authorization: str) -> tuple[int, dict[str, Any], dict[str, str]] | None:
    """None when the request may proceed, else ``(status, body, headers)`` to send."""
    if path in OPEN_PATHS:
        return None
    auth_file = os.environ.get(AUTH_ENV)
    if not auth_file:
        if client_host in LOOPBACK:
            return None
        return _deny(403, "LOCAL_ONLY", (
            "PARETİZ yalnızca bu makineye hizmet verir. Ağdan erişim için PARETIZ_AUTH_FILE ile "
            "kullanıcı dosyası tanımlayın ya da kimlik doğrulayan bir ters vekil kullanın."
        ))
    users_path = Path(auth_file)
    if not users_path.exists():
        # A misconfiguration must not open the door.
        return _deny(503, "AUTH_MISCONFIGURED", "PARETIZ_AUTH_FILE tanımlı ama dosya bulunamadı.")
    unauthorized = _deny(401, "AUTH_REQUIRED", "Kullanıcı adı ve parola gerekli.",
                         {"WWW-Authenticate": 'Basic realm="PARETIZ", charset="UTF-8"'})
    if not authorization.lower().startswith("basic "):
        return unauthorized
    try:
        name, _, password = base64.b64decode(authorization[6:].strip()).decode("utf-8").partition(":")
    except (ValueError, binascii.Error, UnicodeDecodeError):
        return unauthorized
    users = load_users(users_path)
    file_key = f"{users_path}:{users_path.stat().st_mtime}"
    digest = hashlib.sha256(authorization.encode("utf-8")).hexdigest()
    now = time.monotonic()
    cached = _verified.get(digest)
    if cached and cached[1] > now and cached[2] == file_key and cached[0] in users:
        return None
    stored = users.get(name)
    global _dummy_hash
    if stored is None:
        # Same cost for unknown names, so timing does not reveal which exist.
        _dummy_hash = _dummy_hash or hash_password(secrets.token_hex(8))
        verify_password(_dummy_hash, password)
        return unauthorized
    if not verify_password(stored, password):
        return unauthorized
    if len(_verified) > 1000:
        _verified.clear()
    _verified[digest] = (name, now + _VERIFIED_TTL_S, file_key)
    return None


def _cli(argv: list[str]) -> int:
    import getpass

    if len(argv) != 2 or argv[0] not in ("add-user", "remove-user"):
        print("kullanım: py -3.13 -m api.access add-user AD | remove-user AD  (PARETIZ_AUTH_FILE dosyasına yazar)")
        return 2
    target = os.environ.get(AUTH_ENV)
    if not target:
        print("PARETIZ_AUTH_FILE ortam değişkenini kullanıcı dosyasının yoluna ayarlayın.")
        return 2
    path = Path(target)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [line for line in lines if not line.startswith(f"{argv[1]}:")]
    if argv[0] == "add-user":
        password = getpass.getpass("Parola: ")
        if len(password) < 12 or password != getpass.getpass("Parola (tekrar): "):
            print("Parola en az 12 karakter olmalı ve iki giriş aynı olmalı.")
            return 1
        lines.append(f"{argv[1]}:{hash_password(password)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{path}: {len(lines)} kullanıcı")
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
