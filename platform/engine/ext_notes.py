"""Plan Notları ve Katılım (Plan Notes & Participation) — participatory GIS store & spatial heat.

Append-only event log with a SHA-256 hash chain stored locally in
``platform/.local/notes.json`` (overridable via
``PARETIZ_NOTES_PATH``). Current note state and editable category list are
derived by replaying the event log.

User-submitted text is stored raw (validated for type and length, never
HTML-escaped server-side) and must be escaped on render by clients.
Notes represent participant opinions, never thesis or optimisation results.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from uuid import uuid4

NOTES_SCHEMA = "paretiz.notes_log/1"
NOTES_ENV = "PARETIZ_NOTES_PATH"

DEFAULT_CATEGORIES: tuple[str, ...] = (
    "Öneri",
    "Sorun",
    "Soru",
    "Saha gözlemi",
    "Karar notu",
)
STATUSES: tuple[str, ...] = ("açık", "ele alındı", "kapandı")
_STATUS_ALIASES: dict[str, str] = {
    "açık": "açık",
    "acik": "açık",
    "açik": "açık",
    "ele alındı": "ele alındı",
    "ele alindi": "ele alındı",
    "kapandı": "kapandı",
    "kapandi": "kapandı",
}
EVENT_TYPES = frozenset({"create", "update", "reply", "vote", "status", "categories"})
_EVENT_FIELDS = (
    "id",
    "seq",
    "type",
    "note_id",
    "actor",
    "created_at",
    "payload",
    "payload_sha256",
    "previous_event_sha256",
    "event_sha256",
)

MAX_TEXT = 2000
MAX_AUTHOR = 80
MAX_CATEGORY = 60
MAX_CATEGORIES = 20
MAX_ID_LEN = 120
MAX_VERTICES = 2000
MAX_RECORDS = 20_000  # events in the log; more -> NotesTooLarge (HTTP 413)
MAX_BYTES = 50 * 1024 * 1024  # serialised log size; more -> NotesTooLarge (HTTP 413)
# Bidirectional embedding / override / isolate controls (Trojan-Source style display spoofing).
BIDI_CONTROLS = frozenset(chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A)))


class NotesError(ValueError):
    """Bad user input (mapped to HTTP 422)."""


class NotesTooLarge(ValueError):
    """Event-count or byte cap of the notes log reached (HTTP 413)."""


class NoteNotFound(LookupError):
    """Unknown note id (mapped to HTTP 404)."""


class NotesForbidden(PermissionError):
    """Caller is not allowed to modify this note (mapped to HTTP 403)."""


class NotesIntegrityError(RuntimeError):
    """The notes log cannot be read or its SHA-256 chain is broken."""


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _sha(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _event_material(ev: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": ev["id"],
        "seq": ev["seq"],
        "type": ev["type"],
        "note_id": ev["note_id"],
        "actor": ev["actor"],
        "created_at": ev["created_at"],
        "payload_sha256": ev["payload_sha256"],
        "previous_event_sha256": ev["previous_event_sha256"],
    }


def default_notes_path(platform_root: Path) -> Path:
    env = os.environ.get(NOTES_ENV)
    return Path(env) if env else Path(platform_root) / ".local" / "notes.json"


# --------------------------------------------------------------------------- validation
def _coord_pair(pt: Any, where: str) -> list[float]:
    if not isinstance(pt, (list, tuple)) or len(pt) < 2:
        raise NotesError(f"{where}: [lon, lat] koordinatı gerekli.")
    lon_raw, lat_raw = pt[0], pt[1]
    if isinstance(lon_raw, bool) or isinstance(lat_raw, bool):
        raise NotesError(f"{where}: koordinatlar sayı olmalı.")
    try:
        lon, lat = float(lon_raw), float(lat_raw)
    except (TypeError, ValueError) as exc:
        raise NotesError(f"{where}: koordinatlar sayı olmalı.") from exc
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise NotesError(f"{where}: koordinatlar sonlu olmalı.")
    if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
        raise NotesError(f"{where}: WGS84 koordinat aralığı dışında.")
    return [lon, lat]


def validate_geometry(geom: Any) -> dict[str, Any]:
    """Validate and normalise a GeoJSON Point, LineString or Polygon in WGS84."""
    if not isinstance(geom, dict):
        raise NotesError("geometry bir GeoJSON nesnesi olmalı.")
    gtype = geom.get("type")
    coords = geom.get("coordinates")
    if gtype == "Point":
        return {"type": "Point", "coordinates": _coord_pair(coords, "Point")}
    if gtype == "LineString":
        if not isinstance(coords, list) or len(coords) < 2:
            raise NotesError("LineString en az 2 nokta içermeli.")
        if len(coords) > MAX_VERTICES:
            raise NotesError(f"Geometri en fazla {MAX_VERTICES} köşe içerebilir.")
        return {"type": "LineString", "coordinates": [_coord_pair(pt, f"LineString[{i}]") for i, pt in enumerate(coords)]}
    if gtype == "Polygon":
        if not isinstance(coords, list) or not coords:
            raise NotesError("Polygon en az bir halka içermeli.")
        total = 0
        rings: list[list[list[float]]] = []
        for r_idx, ring in enumerate(coords):
            if not isinstance(ring, list) or len(ring) < 3:
                raise NotesError(f"Polygon halkası {r_idx} en az 3 köşe içermeli.")
            total += len(ring)
            if total > MAX_VERTICES:
                raise NotesError(f"Geometri en fazla {MAX_VERTICES} köşe içerebilir.")
            pts = [_coord_pair(pt, f"Polygon[{r_idx}][{i}]") for i, pt in enumerate(ring)]
            if pts[0] != pts[-1]:
                pts.append(list(pts[0]))
            if len(pts) < 4:
                raise NotesError("Polygon halkası kapatıldığında en az 4 koordinat olmalı.")
            distinct = {(p[0], p[1]) for p in pts[:-1]}
            if len(distinct) < 3:
                raise NotesError("Polygon en az 3 farklı köşe içermeli.")
            rings.append(pts)
        return {"type": "Polygon", "coordinates": rings}
    raise NotesError("Desteklenmeyen geometri türü; Point, LineString veya Polygon gerekli.")


def _ring_centroid(ring: list[list[float]]) -> tuple[float, float]:
    area = 0.0
    cx = 0.0
    cy = 0.0
    n = len(ring)
    for i in range(n):
        x0, y0 = ring[i - 1]
        x1, y1 = ring[i]
        f = x0 * y1 - x1 * y0
        area += f
        cx += (x0 + x1) * f
        cy += (y0 + y1) * f
    if abs(area) < 1e-14:
        pts = ring[:-1] if n > 1 and ring[0] == ring[-1] else ring
        return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    return cx / (3.0 * area), cy / (3.0 * area)


def geometry_repr_point(geom: dict[str, Any]) -> tuple[float, float]:
    gtype = geom["type"]
    coords = geom["coordinates"]
    if gtype == "Point":
        return float(coords[0]), float(coords[1])
    if gtype == "LineString":
        mid = coords[len(coords) // 2]
        if len(coords) == 2:
            return (coords[0][0] + coords[1][0]) / 2.0, (coords[0][1] + coords[1][1]) / 2.0
        return float(mid[0]), float(mid[1])
    return _ring_centroid(coords[0])


def geometry_bbox(geom: dict[str, Any]) -> tuple[float, float, float, float]:
    gtype = geom["type"]
    coords = geom["coordinates"]
    pts: Iterable[list[float]]
    if gtype == "Point":
        pts = [coords]
    elif gtype == "LineString":
        pts = coords
    else:
        pts = [p for ring in coords for p in ring]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _check_controls(value: str, field: str, *, allow_breaks: bool) -> None:
    """Reject C0 control characters (newline / tab only where ``allow_breaks``) and bidi controls."""
    if "\x00" in value:
        raise NotesError(f"{field} geçersiz boş karakter içeriyor.")
    allowed = "\n\t\r" if allow_breaks else ""
    if any(ord(ch) < 32 and ch not in allowed for ch in value):
        raise NotesError(f"{field} denetim karakteri içeremez.")
    if any(ch in BIDI_CONTROLS for ch in value):
        raise NotesError(f"{field} yön denetim karakteri (U+202A–U+202E, U+2066–U+2069) içeremez.")


def clean_text(value: Any, field: str = "text", *, required: bool = True, max_len: int = MAX_TEXT) -> str:
    if not isinstance(value, str):
        raise NotesError(f"{field} metin olmalı.")
    _check_controls(value, field, allow_breaks=True)
    if len(value) > max_len:
        raise NotesError(f"{field} en fazla {max_len} karakter olabilir.")
    stripped = value.strip()
    if required and not stripped:
        raise NotesError(f"{field} boş olamaz.")
    if len(stripped) > max_len:
        raise NotesError(f"{field} en fazla {max_len} karakter olabilir.")
    return stripped


def clean_opt_str(value: Any, field: str, max_len: int = MAX_ID_LEN) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise NotesError(f"{field} metin olmalı.")
    _check_controls(value, field, allow_breaks=False)
    stripped = value.strip()
    if not stripped:
        return None
    if len(stripped) > max_len:
        raise NotesError(f"{field} en fazla {max_len} karakter olabilir.")
    return stripped


def clean_status(value: Any, *, default: str | None = "açık") -> str:
    if value is None:
        if default is None:
            raise NotesError("status gerekli.")
        return default
    if not isinstance(value, str):
        raise NotesError("status metin olmalı.")
    norm = _STATUS_ALIASES.get(value.strip().lower())
    if not norm:
        raise NotesError(f"status şu değerlerden biri olmalı: {', '.join(STATUSES)}.")
    return norm


def clean_category(value: Any, *, default: str = DEFAULT_CATEGORIES[0]) -> str:
    if value is None:
        return default
    return clean_text(value, "category", required=True, max_len=MAX_CATEGORY)


def clean_categories_list(value: Any) -> list[str]:
    if not isinstance(value, list) or not value:
        raise NotesError("categories boş olmayan bir liste olmalı.")
    if len(value) > MAX_CATEGORIES:
        raise NotesError(f"En fazla {MAX_CATEGORIES} kategori tanımlanabilir.")
    out: list[str] = []
    seen: set[str] = set()
    for item in value:
        cat = clean_text(item, "category", required=True, max_len=MAX_CATEGORY)
        key = cat.casefold()
        if key not in seen:
            seen.add(key)
            out.append(cat)
    return out


def clean_portfolio(value: Any) -> dict[str, str] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise NotesError("portfolio bir nesne olmalı.")
    run_id = clean_opt_str(value.get("run_id"), "portfolio.run_id", max_len=MAX_ID_LEN)
    sol_id = clean_opt_str(value.get("solution_id"), "portfolio.solution_id", max_len=64)
    if not run_id and not sol_id:
        return None
    out: dict[str, str] = {}
    if run_id:
        out["run_id"] = run_id
    if sol_id:
        out["solution_id"] = sol_id
    return out


def parse_bbox(raw: str | None) -> tuple[float, float, float, float] | None:
    if raw is None or not str(raw).strip():
        return None
    parts = [p.strip() for p in str(raw).split(",")]
    if len(parts) != 4:
        raise NotesError("bbox min_lon,min_lat,max_lon,max_lat biçiminde 4 sayı olmalı.")
    try:
        vals = tuple(float(p) for p in parts)
    except ValueError as exc:
        raise NotesError("bbox sayısal değerler içermeli.") from exc
    if not all(math.isfinite(v) for v in vals):
        raise NotesError("bbox sonlu sayılar içermeli.")
    min_lon, min_lat, max_lon, max_lat = vals
    if min_lon > max_lon or min_lat > max_lat:
        raise NotesError("bbox min değerleri max değerlerinden büyük olamaz.")
    return min_lon, min_lat, max_lon, max_lat


# --------------------------------------------------------------------------- event chain & state projection
def verify_events(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Recompute and verify every event's SHA-256 link in sequence."""
    previous: str | None = None
    expected_fields = set(_EVENT_FIELDS)
    for pos, ev in enumerate(events):
        seq = pos + 1
        reason = None
        if not isinstance(ev, dict) or set(ev) != expected_fields:
            reason = "fields"
        elif ev.get("seq") != seq:
            reason = "sequence"
        elif ev.get("type") not in EVENT_TYPES:
            reason = "event_type"
        elif ev.get("previous_event_sha256") != previous:
            reason = "previous_hash"
        else:
            try:
                if ev["payload_sha256"] != _sha(ev.get("payload")):
                    reason = "payload_hash"
                elif ev["event_sha256"] != _sha(_event_material(ev)):
                    reason = "event_hash"
            except (TypeError, ValueError):
                reason = "payload_hash"
        if reason:
            return {
                "verified": False,
                "n_events": len(events),
                "broken_at": seq,
                "reason": reason,
                "head_event_sha256": previous,
            }
        previous = ev["event_sha256"]
    return {
        "verified": True,
        "n_events": len(events),
        "broken_at": None,
        "reason": None,
        "head_event_sha256": previous,
    }


def _note_view(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": raw["id"],
        "geometry": raw["geometry"],
        "lon": raw["lon"],
        "lat": raw["lat"],
        "category": raw["category"],
        "text": raw["text"],
        "candidate_id": raw.get("candidate_id"),
        "mahalle": raw.get("mahalle"),
        "portfolio": raw.get("portfolio"),
        "author": raw["author"],
        "auth_user": raw.get("auth_user", "yerel"),
        "status": raw["status"],
        "replies": [dict(r) for r in raw["replies"]],
        "reply_count": len(raw["replies"]),
        "voters": list(raw["voters"]),
        "votes": len(raw["voters"]),
        "created_at": raw["created_at"],
        "updated_at": raw["updated_at"],
        "event_count": raw["event_count"],
        "last_event_sha256": raw["last_event_sha256"],
    }


def project_state(events: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Derive current note states and editable category list from the append-only event log."""
    notes: dict[str, dict[str, Any]] = {}
    categories = list(DEFAULT_CATEGORIES)
    for ev in events:
        etype = ev.get("type")
        nid = ev.get("note_id")
        p = ev.get("payload") or {}
        ts = ev.get("created_at")
        sha = ev.get("event_sha256")
        if etype == "categories":
            cats = p.get("categories")
            if isinstance(cats, list) and cats:
                categories = [str(c) for c in cats]
        elif etype == "create" and isinstance(nid, str):
            geom = p["geometry"]
            lon, lat = geometry_repr_point(geom)
            notes[nid] = {
                "id": nid,
                "geometry": geom,
                "lon": round(lon, 6),
                "lat": round(lat, 6),
                "category": p["category"],
                "text": p["text"],
                "candidate_id": p.get("candidate_id"),
                "mahalle": p.get("mahalle"),
                "portfolio": p.get("portfolio"),
                "author": p["author"],
                "auth_user": p.get("auth_user", "yerel"),
                "status": p.get("status", "açık"),
                "replies": [],
                "voters": [],
                "created_at": ts,
                "updated_at": ts,
                "event_count": 1,
                "last_event_sha256": sha,
            }
        elif etype == "update" and nid in notes:
            note = notes[nid]
            for key in ("text", "category", "candidate_id", "mahalle", "portfolio"):
                if key in p:
                    note[key] = p[key]
            note["updated_at"] = ts
            note["event_count"] += 1
            note["last_event_sha256"] = sha
        elif etype == "status" and nid in notes:
            note = notes[nid]
            note["status"] = p["status"]
            note["updated_at"] = ts
            note["event_count"] += 1
            note["last_event_sha256"] = sha
        elif etype == "reply" and nid in notes:
            note = notes[nid]
            note["replies"].append({
                "id": p["reply_id"],
                "author": p["author"],
                "auth_user": p.get("auth_user", "yerel"),
                "text": p["text"],
                "created_at": ts,
            })
            note["updated_at"] = ts
            note["event_count"] += 1
            note["last_event_sha256"] = sha
        elif etype == "vote" and nid in notes:
            note = notes[nid]
            voter = p.get("voter")
            if isinstance(voter, str) and voter and voter not in note["voters"]:
                note["voters"].append(voter)
            note["event_count"] += 1
            note["last_event_sha256"] = sha
    return {nid: _note_view(raw) for nid, raw in notes.items()}, categories


class NotesStore:
    """Append-only event log for participatory plan notes with SHA-256 chain and atomic writes."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _read_events(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise NotesIntegrityError(f"Not günlüğü okunamadı: {exc}") from exc
        if not isinstance(doc, dict) or doc.get("schema") != NOTES_SCHEMA or not isinstance(doc.get("events"), list):
            raise NotesIntegrityError("Not günlüğü beklenmeyen bir şema içeriyor.")
        return doc["events"]

    @staticmethod
    def _serialise(events: list[dict[str, Any]]) -> str:
        return json.dumps({"schema": NOTES_SCHEMA, "events": events}, ensure_ascii=False, indent=1, allow_nan=False)

    def _write_events(self, events: list[dict[str, Any]], text: str | None = None) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        if text is None:
            text = self._serialise(events)
        try:
            with tmp.open("x", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)
        finally:
            if tmp.exists():
                tmp.unlink()

    def _append_locked(self, events: list[dict[str, Any]], *, event_type: str, note_id: str | None, actor: str, payload: dict[str, Any]) -> dict[str, Any]:
        check = verify_events(events)
        if not check["verified"]:
            raise NotesIntegrityError(f"Not zinciri {check['broken_at']}. olayda bozuk; ekleme reddedildi.")
        if len(events) >= MAX_RECORDS:
            raise NotesTooLarge(f"Not günlüğü {MAX_RECORDS} olay sınırına ulaştı; yeni kayıt eklenemez.")
        previous = events[-1]["event_sha256"] if events else None
        ev: dict[str, Any] = {
            "id": str(uuid4()),
            "seq": len(events) + 1,
            "type": event_type,
            "note_id": note_id,
            "actor": actor,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "payload": payload,
            "payload_sha256": _sha(payload),
            "previous_event_sha256": previous,
        }
        ev["event_sha256"] = _sha(_event_material(ev))
        events.append(ev)
        text = self._serialise(events)
        if len(text.encode("utf-8")) > MAX_BYTES:
            events.pop()
            raise NotesTooLarge(f"Not günlüğü {MAX_BYTES / (1024 * 1024):g} MB boyut sınırına ulaştı; yeni kayıt eklenemez.")
        self._write_events(events, text)
        return ev

    def verify(self) -> dict[str, Any]:
        with self._lock:
            try:
                events = self._read_events()
            except NotesIntegrityError as exc:
                return {"verified": False, "n_events": None, "broken_at": None, "reason": str(exc), "head_event_sha256": None}
            return verify_events(events)

    def state(self) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
        with self._lock:
            events = self._read_events()
            notes_map, categories = project_state(events)
            ordered = list(reversed(list(notes_map.values())))
            return ordered, categories, verify_events(events)

    def get_note(self, note_id: str) -> dict[str, Any]:
        with self._lock:
            events = self._read_events()
            notes_map, _ = project_state(events)
            note = notes_map.get(note_id)
            if note is None:
                raise NoteNotFound(note_id)
            return note

    def set_categories(self, categories: list[str], *, actor: str) -> list[str]:
        cleaned = clean_categories_list(categories)
        with self._lock:
            events = self._read_events()
            self._append_locked(events, event_type="categories", note_id=None, actor=actor, payload={"categories": cleaned})
            return cleaned

    def create_note(
        self,
        *,
        geometry: Any,
        text: Any,
        category: Any = None,
        author: Any = None,
        auth_user: str = "yerel",
        candidate_id: Any = None,
        mahalle: Any = None,
        portfolio: Any = None,
        status: Any = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        geom = validate_geometry(geometry)
        body_text = clean_text(text, "text", required=True, max_len=MAX_TEXT)
        cat = clean_category(category)
        st = clean_status(status, default="açık")
        cand = clean_opt_str(candidate_id, "candidate_id", max_len=64)
        mah = clean_opt_str(mahalle, "mahalle", max_len=MAX_ID_LEN)
        port = clean_portfolio(portfolio)
        if auth_user != "yerel":
            display_author = clean_opt_str(author, "author", max_len=MAX_AUTHOR) or auth_user
        else:
            display_author = clean_opt_str(author, "author", max_len=MAX_AUTHOR) or "yerel"
        note_id = str(uuid4())
        payload = {
            "geometry": geom,
            "category": cat,
            "text": body_text,
            "candidate_id": cand,
            "mahalle": mah,
            "portfolio": port,
            "author": display_author,
            "auth_user": auth_user,
            "status": st,
        }
        with self._lock:
            events = self._read_events()
            self._append_locked(events, event_type="create", note_id=note_id, actor=display_author, payload=payload)
            notes_map, _ = project_state(events)
            return notes_map[note_id], verify_events(events)

    def patch_note(
        self,
        note_id: str,
        updates: dict[str, Any],
        *,
        auth_user: str = "yerel",
        actor_label: Any = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if not isinstance(updates, dict):
            raise NotesError("JSON nesnesi bekleniyor.")
        with self._lock:
            events = self._read_events()
            notes_map, _ = project_state(events)
            note = notes_map.get(note_id)
            if note is None:
                raise NoteNotFound(note_id)
            # Author check: authenticated user must match owner; local mode checks author label.
            if auth_user != "yerel":
                if note.get("auth_user") != auth_user and note.get("author") != auth_user:
                    raise NotesForbidden("Yalnızca notun yazarı güncelleyebilir.")
                actor = auth_user
            else:
                caller = clean_opt_str(actor_label, "author", max_len=MAX_AUTHOR) or "yerel"
                if caller != note["author"]:
                    raise NotesForbidden("Yalnızca notun yazarı güncelleyebilir.")
                actor = caller

            has_status = "status" in updates and updates["status"] is not None
            patch_payload: dict[str, Any] = {}
            if "text" in updates and updates["text"] is not None:
                patch_payload["text"] = clean_text(updates["text"], "text", required=True, max_len=MAX_TEXT)
            if "category" in updates and updates["category"] is not None:
                patch_payload["category"] = clean_category(updates["category"])
            if "candidate_id" in updates:
                patch_payload["candidate_id"] = clean_opt_str(updates["candidate_id"], "candidate_id", max_len=64)
            if "mahalle" in updates:
                patch_payload["mahalle"] = clean_opt_str(updates["mahalle"], "mahalle", max_len=MAX_ID_LEN)
            if "portfolio" in updates:
                patch_payload["portfolio"] = clean_portfolio(updates["portfolio"])

            new_status = clean_status(updates["status"], default=None) if has_status else None
            if not has_status and not patch_payload:
                raise NotesError("Güncellenecek bir alan (status, text, category, candidate_id, mahalle, portfolio) gerekli.")

            if patch_payload:
                self._append_locked(events, event_type="update", note_id=note_id, actor=actor, payload=patch_payload)
            if new_status is not None:
                self._append_locked(events, event_type="status", note_id=note_id, actor=actor, payload={"status": new_status})
            notes_map, _ = project_state(events)
            return notes_map[note_id], verify_events(events)

    def add_reply(
        self,
        note_id: str,
        *,
        text: Any,
        author: Any = None,
        auth_user: str = "yerel",
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        body_text = clean_text(text, "text", required=True, max_len=MAX_TEXT)
        display_author = clean_opt_str(author, "author", max_len=MAX_AUTHOR) or auth_user
        reply_id = str(uuid4())
        payload = {"reply_id": reply_id, "text": body_text, "author": display_author, "auth_user": auth_user}
        with self._lock:
            events = self._read_events()
            notes_map, _ = project_state(events)
            if note_id not in notes_map:
                raise NoteNotFound(note_id)
            self._append_locked(events, event_type="reply", note_id=note_id, actor=display_author, payload=payload)
            notes_map, _ = project_state(events)
            note = notes_map[note_id]
            return note, note["replies"][-1], verify_events(events)

    def add_vote(
        self,
        note_id: str,
        *,
        author: Any = None,
        auth_user: str = "yerel",
    ) -> tuple[dict[str, Any], bool, dict[str, Any]]:
        """Idempotent +1 vote per author per note. Returns (note, already_voted, verify)."""
        voter = auth_user if auth_user != "yerel" else (clean_opt_str(author, "author", max_len=MAX_AUTHOR) or "yerel")
        with self._lock:
            events = self._read_events()
            notes_map, _ = project_state(events)
            note = notes_map.get(note_id)
            if note is None:
                raise NoteNotFound(note_id)
            if voter in note["voters"]:
                return note, True, verify_events(events)
            self._append_locked(events, event_type="vote", note_id=note_id, actor=voter, payload={"voter": voter})
            notes_map, _ = project_state(events)
            return notes_map[note_id], False, verify_events(events)


# --------------------------------------------------------------------------- filtering & export
def _geom_intersects_bbox(geom: dict[str, Any], bbox: tuple[float, float, float, float]) -> bool:
    minx, miny, maxx, maxy = geometry_bbox(geom)
    bx0, by0, bx1, by1 = bbox
    if maxx < bx0 or minx > bx1 or maxy < by0 or miny > by1:
        return False
    try:
        from shapely.geometry import box, shape

        return bool(shape(geom).intersects(box(bx0, by0, bx1, by1)))
    except Exception:
        return True


def filter_notes(
    notes: list[dict[str, Any]],
    *,
    category: str | None = None,
    status: str | None = None,
    bbox: str | None = None,
    mahalle: str | None = None,
    candidate: str | None = None,
    run_id: str | None = None,
    solution_id: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    cat_f = category.strip().casefold() if category and category.strip() else None
    st_f = clean_status(status, default=None) if status and status.strip() else None
    box_f = parse_bbox(bbox)
    mah_f = mahalle.strip().casefold() if mahalle and mahalle.strip() else None
    cand_f = candidate.strip().casefold() if candidate and candidate.strip() else None
    run_f = run_id.strip() if run_id and run_id.strip() else None
    sol_f = solution_id.strip() if solution_id and solution_id.strip() else None
    q_f = q.strip().casefold() if q and q.strip() else None

    out: list[dict[str, Any]] = []
    for note in notes:
        if cat_f and str(note.get("category") or "").casefold() != cat_f:
            continue
        if st_f and note.get("status") != st_f:
            continue
        if box_f and not _geom_intersects_bbox(note["geometry"], box_f):
            continue
        if mah_f:
            mval = str(note.get("mahalle") or "").casefold()
            if mah_f not in mval:
                continue
        if cand_f and str(note.get("candidate_id") or "").casefold() != cand_f:
            continue
        if run_f or sol_f:
            port = note.get("portfolio") or {}
            if run_f and port.get("run_id") != run_f:
                continue
            if sol_f and port.get("solution_id") != sol_f:
                continue
        if q_f:
            haystack = [
                str(note.get("text") or ""),
                str(note.get("author") or ""),
                str(note.get("category") or ""),
                str(note.get("mahalle") or ""),
                str(note.get("candidate_id") or ""),
                *(str(r.get("text") or "") for r in note.get("replies") or ()),
                *(str(r.get("author") or "") for r in note.get("replies") or ()),
            ]
            if not any(q_f in part.casefold() for part in haystack):
                continue
        out.append(note)
    return out


def notes_geojson(notes: Iterable[dict[str, Any]], *, provenance: dict[str, Any] | None = None) -> dict[str, Any]:
    features = []
    for n in notes:
        port = n.get("portfolio") or {}
        features.append({
            "type": "Feature",
            "id": n["id"],
            "geometry": n["geometry"],
            "properties": {
                "id": n["id"],
                "category": n["category"],
                "status": n["status"],
                "text": n["text"],
                "author": n["author"],
                "candidate_id": n.get("candidate_id"),
                "mahalle": n.get("mahalle"),
                "portfolio_run_id": port.get("run_id"),
                "portfolio_solution_id": port.get("solution_id"),
                "votes": n["votes"],
                "reply_count": n["reply_count"],
                "created_at": n["created_at"],
                "updated_at": n["updated_at"],
                "last_event_sha256": n.get("last_event_sha256"),
            },
        })
    fc: dict[str, Any] = {"type": "FeatureCollection", "features": features}
    if provenance is not None:
        fc["provenance"] = provenance
    return fc


CSV_COLUMNS = (
    "id",
    "created_at",
    "updated_at",
    "category",
    "status",
    "author",
    "text",
    "geom_type",
    "lon",
    "lat",
    "mahalle",
    "candidate_id",
    "portfolio_run_id",
    "portfolio_solution_id",
    "votes",
    "reply_count",
    "last_event_sha256",
)


def notes_csv(notes: Iterable[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for n in notes:
        port = n.get("portfolio") or {}
        row_map = {
            **n,
            "geom_type": n["geometry"]["type"],
            "portfolio_run_id": port.get("run_id"),
            "portfolio_solution_id": port.get("solution_id"),
        }
        row = []
        for col in CSV_COLUMNS:
            val = row_map.get(col)
            if isinstance(val, str) and val[:1] in ("=", "+", "-", "@", "\t", "\r"):
                val = "'" + val  # spreadsheet formula injection guard
            row.append("" if val is None else val)
        writer.writerow(row)
    return "\ufeff" + buf.getvalue()


# --------------------------------------------------------------------------- spatial heat (mahalle / H3)
class NotesSpatial:
    """Lazy, read-only mahalle boundary cache in EPSG:5253 + simplified EPSG:4326 for heat maps."""

    def __init__(self, platform_root: Path):
        self.mahalle_path = Path(platform_root) / "data" / "paper01" / "a01_fur_mahalle.parquet"
        self._lock = threading.Lock()
        self._mahalle_cache: dict[str, Any] | None = None

    def _load_mahalle(self) -> dict[str, Any] | None:
        with self._lock:
            if self._mahalle_cache is not None:
                return self._mahalle_cache
            if not self.mahalle_path.is_file():
                return None
            import geopandas as gpd
            from pyproj import Transformer
            from shapely.strtree import STRtree

            gdf = gpd.read_parquet(
                self.mahalle_path,
                columns=["unit_id", "ilce_key", "mahalle_key", "area_km2", "geometry"],
            )
            geoms_5253 = list(gdf.geometry)
            gdf_wgs = gdf.to_crs(epsg=4326)
            gdf_wgs["geometry"] = gdf_wgs.geometry.simplify(0.00008, preserve_topology=True)
            fc = json.loads(gdf_wgs.to_json(na="null", drop_id=True))
            features = fc["features"]
            unit_ids = list(gdf["unit_id"].astype(str))
            mahalle_keys = list(gdf["mahalle_key"].astype(str))
            ilce_keys = list(gdf["ilce_key"].astype(str))
            areas_km2 = [float(a) if a is not None and math.isfinite(float(a)) else None for a in gdf["area_km2"]]
            tree = STRtree(geoms_5253)
            transformer = Transformer.from_crs("EPSG:4326", "EPSG:5253", always_xy=True)
            self._mahalle_cache = {
                "features": features,
                "geoms_5253": geoms_5253,
                "tree": tree,
                "transformer": transformer,
                "unit_ids": unit_ids,
                "mahalle_keys": mahalle_keys,
                "ilce_keys": ilce_keys,
                "areas_km2": areas_km2,
                "by_unit": {u.casefold(): i for i, u in enumerate(unit_ids)},
                "by_name": {m.casefold(): i for i, m in enumerate(mahalle_keys)},
            }
            return self._mahalle_cache

    def heat(
        self,
        notes: list[dict[str, Any]],
        *,
        mode: str = "mahalle",
        resolution: int = 9,
    ) -> dict[str, Any]:
        m = (mode or "mahalle").strip().lower()
        if m not in {"mahalle", "h3"}:
            raise NotesError("heat mode 'mahalle' veya 'h3' olmalı.")
        if m == "h3":
            return self._heat_h3(notes, resolution=resolution)
        return self._heat_mahalle(notes)

    def _heat_mahalle(self, notes: list[dict[str, Any]]) -> dict[str, Any]:
        cache = self._load_mahalle()
        if cache is None:
            # Fallback if parquet is absent: aggregate by note["mahalle"] attribute only.
            counts_by_name: dict[str, int] = {}
            for n in notes:
                key = str(n.get("mahalle") or "Belirtilmemiş")
                counts_by_name[key] = counts_by_name.get(key, 0) + 1
            rows = [{"unit_id": k, "mahalle": k, "ilce": None, "count": v, "density_per_km2": None}
                    for k, v in sorted(counts_by_name.items(), key=lambda kv: -kv[1])]
            return {
                "mode": "mahalle",
                "geometry_available": False,
                "features": {"type": "FeatureCollection", "features": []},
                "rows": rows,
                "total_notes": len(notes),
                "matched_notes": sum(1 for n in notes if n.get("mahalle")),
                "max_count": max((r["count"] for r in rows), default=0),
            }

        from shapely.geometry import shape
        from shapely.ops import transform as shp_transform

        n_mah = len(cache["unit_ids"])
        counts = [0] * n_mah
        cat_counts: list[dict[str, int]] = [{} for _ in range(n_mah)]
        matched = 0
        transformer = cache["transformer"]
        tree = cache["tree"]
        geoms_5253 = cache["geoms_5253"]

        for n in notes:
            hit_indices: list[int] = []
            try:
                shp_4326 = shape(n["geometry"])
                shp_5253 = shp_transform(transformer.transform, shp_4326)
                for idx in tree.query(shp_5253):
                    if geoms_5253[int(idx)].intersects(shp_5253):
                        hit_indices.append(int(idx))
            except Exception:
                hit_indices = []
            if not hit_indices and n.get("mahalle"):
                mk = str(n["mahalle"]).strip().casefold()
                idx_attr = cache["by_unit"].get(mk)
                if idx_attr is None:
                    idx_attr = cache["by_name"].get(mk)
                if idx_attr is not None:
                    hit_indices.append(idx_attr)
            if hit_indices:
                matched += 1
                cat = str(n.get("category") or "")
                for idx in hit_indices:
                    counts[idx] += 1
                    cat_counts[idx][cat] = cat_counts[idx].get(cat, 0) + 1

        out_features = []
        rows = []
        for idx, base_feat in enumerate(cache["features"]):
            cnt = counts[idx]
            area_km2 = cache["areas_km2"][idx]
            dens = round(cnt / area_km2, 3) if area_km2 and area_km2 > 0 else None
            props = dict(base_feat.get("properties") or {})
            props.update({
                "count": cnt,
                "density_per_km2": dens,
                "categories": cat_counts[idx],
            })
            out_features.append({
                "type": "Feature",
                "geometry": base_feat["geometry"],
                "properties": props,
            })
            if cnt > 0:
                rows.append({
                    "unit_id": cache["unit_ids"][idx],
                    "ilce": cache["ilce_keys"][idx],
                    "mahalle": cache["mahalle_keys"][idx],
                    "area_km2": area_km2,
                    "count": cnt,
                    "density_per_km2": dens,
                    "categories": cat_counts[idx],
                })
        rows.sort(key=lambda r: (-r["count"], r["unit_id"]))
        return {
            "mode": "mahalle",
            "geometry_available": True,
            "features": {"type": "FeatureCollection", "features": out_features},
            "rows": rows,
            "total_notes": len(notes),
            "matched_notes": matched,
            "max_count": max(counts, default=0),
        }

    def _heat_h3(self, notes: list[dict[str, Any]], *, resolution: int = 9) -> dict[str, Any]:
        if isinstance(resolution, bool) or resolution not in (8, 9, 10):
            raise NotesError("H3 resolution 8, 9 veya 10 olmalı.")
        import h3

        cells: dict[str, dict[str, Any]] = {}
        for n in notes:
            lon, lat = n["lon"], n["lat"]
            cell = h3.latlng_to_cell(lat, lon, resolution)
            bucket = cells.setdefault(cell, {"count": 0, "categories": {}})
            bucket["count"] += 1
            cat = str(n.get("category") or "")
            bucket["categories"][cat] = bucket["categories"].get(cat, 0) + 1

        features = []
        rows = []
        for cell, info in sorted(cells.items(), key=lambda kv: (-kv[1]["count"], kv[0])):
            boundary = [[lng, lat] for lat, lng in h3.cell_to_boundary(cell)]
            if boundary and boundary[0] != boundary[-1]:
                boundary.append(list(boundary[0]))
            features.append({
                "type": "Feature",
                "id": cell,
                "geometry": {"type": "Polygon", "coordinates": [boundary]},
                "properties": {"h3_index": cell, "count": info["count"], "categories": info["categories"]},
            })
            rows.append({"h3_index": cell, "count": info["count"], "categories": info["categories"]})
        return {
            "mode": "h3",
            "resolution": resolution,
            "geometry_available": True,
            "features": {"type": "FeatureCollection", "features": features},
            "rows": rows,
            "total_notes": len(notes),
            "matched_notes": len(notes),
            "max_count": max((r["count"] for r in rows), default=0),
        }
