"""Uygulama İzleme (Implementation Monitoring) — tracking an adopted portfolio's interventions.

A monitoring plan ("izleme planı") is created from a published Pareto portfolio
(``run_id`` + ``solution_id``), optionally with the phases of
:mod:`engine.ext_phasing`. Each intervention then carries a status, planned and
actual dates, a responsible unit, the realised cost entered by the planner,
notes and attachment links (URL text only; never fetched).

Storage is an append-only event log with a SHA-256 hash chain in
``platform/.local/monitor.json`` (overridable via
``PARETIZ_MONITOR_PATH``). Current state is derived by replaying the log; a plan
deletion is a tombstone event, so history stays verifiable.

The realised cost is a planner-entered monetary figure. It is kept strictly
apart from the model's relative cost proxy ``q_j`` (unit ``relative_proxy_only``)
and the two are never added, divided or compared. Missing values stay ``None``
("Veri yok") and are never zero-filled.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit
from uuid import uuid4

MONITOR_SCHEMA = "paretiz.monitor_log/1"
MONITOR_ENV = "PARETIZ_MONITOR_PATH"

STATUSES: tuple[str, ...] = ("planlandi", "proje", "ihale", "yapimda", "tamamlandi", "askida", "iptal")
STATUS_META: dict[str, dict[str, str]] = {
    "planlandi": {"tr": "Planlandı", "en": "Planned", "color": "#7a8b99"},
    "proje": {"tr": "Proje", "en": "Design", "color": "#5b7fb8"},
    "ihale": {"tr": "İhale", "en": "Tender", "color": "#9a6fb0"},
    "yapimda": {"tr": "Yapımda", "en": "Under construction", "color": "#cf9836"},
    "tamamlandi": {"tr": "Tamamlandı", "en": "Completed", "color": "#1f9b8e"},
    "askida": {"tr": "Askıya alındı", "en": "Suspended", "color": "#c96e52"},
    "iptal": {"tr": "İptal", "en": "Cancelled", "color": "#5c544c"},
}
_STATUS_ALIASES: dict[str, str] = {}
for _k, _m in STATUS_META.items():
    for _alias in (_k, _m["tr"], _m["en"]):
        _STATUS_ALIASES[_alias.casefold()] = _k
_STATUS_ALIASES.update({
    "planlandı": "planlandi", "yapımda": "yapimda", "tamamlandı": "tamamlandi",
    "askıya alındı": "askida", "askiya alindi": "askida", "askıda": "askida",
})
DONE = "tamamlandi"
CLOSED = frozenset({"tamamlandi", "iptal"})

EVENT_TYPES = frozenset({"plan_create", "item_update", "plan_delete"})
_EVENT_FIELDS = (
    "id", "seq", "type", "plan_id", "candidate_id", "actor", "created_at",
    "payload", "payload_sha256", "previous_event_sha256", "event_sha256",
)
EDITABLE_FIELDS = (
    "status", "planned_start", "planned_end", "actual_start", "actual_end",
    "responsible", "realised_cost", "notes", "attachments",
)
DATE_FIELDS = ("planned_start", "planned_end", "actual_start", "actual_end")

MAX_PLANS = 20
MAX_ITEMS = 500
MAX_EVENTS = 50_000
MAX_LOG_BYTES = 50 * 1024 * 1024  # serialised log size cap (HTTP 413)
MAX_PLAN_CREATIONS = 200  # plan_create events ever, tombstoned plans included (HTTP 409)
MAX_NAME = 120
MAX_ACTOR = 80
MAX_RESPONSIBLE = 120
MAX_NOTES = 2000
MAX_ATTACHMENTS = 10
MAX_URL = 500
MAX_LINK_LABEL = 120
MAX_COST = 1e13
MIN_PHASE_MONTHS = 1
MAX_PHASE_MONTHS = 60
REPLACE_RETRIES = 8

_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,63}$")
_SAFE_RUN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,159}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FORMULA_LEAD = ("=", "+", "-", "@", "\t", "\r", "＝", "＋", "－", "＠")
# Bidirectional embedding / override / isolate controls (Trojan-Source style display spoofing).
BIDI_CONTROLS = frozenset(chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A)))


class MonitorError(ValueError):
    """Bad user input (HTTP 422)."""


class PlanNotFound(LookupError):
    """Unknown or deleted plan / intervention (HTTP 404)."""


class MonitorConflict(RuntimeError):
    """Cap reached or stale ``if_match`` (HTTP 409)."""


class MonitorTooLarge(ValueError):
    """Item or event caps exceeded (HTTP 413)."""


class MonitorIntegrityError(RuntimeError):
    """The log cannot be read or its SHA-256 chain is broken."""


# --------------------------------------------------------------------------- hashing
def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _sha(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _event_material(ev: Mapping[str, Any]) -> dict[str, Any]:
    return {k: ev[k] for k in _EVENT_FIELDS if k not in ("payload", "event_sha256")}


def default_monitor_path(platform_root: Path) -> Path:
    env = os.environ.get(MONITOR_ENV)
    return Path(env) if env else Path(platform_root) / ".local" / "monitor.json"


# --------------------------------------------------------------------------- validation
def safe_id(value: Any, what: str = "id", *, run: bool = False) -> str:
    pattern = _SAFE_RUN if run else _SAFE_ID
    if not isinstance(value, str) or not pattern.match(value.strip()):
        raise MonitorError(f"{what} geçersiz: yalnız harf, rakam ve _ . - kullanılabilir.")
    return value.strip()


def is_safe_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_SAFE_ID.match(value))


def clean_text(value: Any, field: str, max_len: int, *, required: bool = False) -> str | None:
    if value is None:
        if required:
            raise MonitorError(f"{field} gerekli.")
        return None
    if not isinstance(value, str):
        raise MonitorError(f"{field} metin olmalı.")
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in value):
        raise MonitorError(f"{field} denetim karakteri içeremez.")
    if has_bidi_control(value):
        raise MonitorError(f"{field} yön denetim karakteri (U+202A–U+202E, U+2066–U+2069) içeremez.")
    text = value.strip()
    if len(text) > max_len:
        raise MonitorError(f"{field} en fazla {max_len} karakter olabilir.")
    if not text:
        if required:
            raise MonitorError(f"{field} boş olamaz.")
        return None
    return text


def has_bidi_control(value: str) -> bool:
    return any(ch in BIDI_CONTROLS for ch in value)


def clean_status(value: Any) -> str:
    if not isinstance(value, str):
        raise MonitorError("status metin olmalı.")
    key = _STATUS_ALIASES.get(value.strip().casefold())
    if key is None:
        raise MonitorError(f"status şu değerlerden biri olmalı: {', '.join(STATUSES)}.")
    return key


def clean_date(value: Any, field: str) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str) or not _DATE.match(value.strip()):
        raise MonitorError(f"{field} YYYY-AA-GG biçiminde bir tarih olmalı.")
    try:
        day = date.fromisoformat(value.strip())
    except ValueError as exc:
        raise MonitorError(f"{field} geçerli bir takvim tarihi değil.") from exc
    if not (1990 <= day.year <= 2100):
        raise MonitorError(f"{field} 1990–2100 aralığında olmalı.")
    return day.isoformat()


def clean_cost(value: Any) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        raise MonitorError("realised_cost sayı olmalı.")
    if isinstance(value, str):
        try:
            value = float(value.strip().replace(" ", "").replace(",", "."))
        except ValueError as exc:
            raise MonitorError("realised_cost sayı olmalı.") from exc
    if not isinstance(value, (int, float)):
        raise MonitorError("realised_cost sayı olmalı.")
    num = float(value)
    if not math.isfinite(num) or num < 0 or num > MAX_COST:
        raise MonitorError("realised_cost 0 ile 10^13 arasında sonlu bir sayı olmalı.")
    return round(num, 2)


def clean_url(value: Any) -> str:
    if not isinstance(value, str):
        raise MonitorError("Ek bağlantısı metin olmalı.")
    url = value.strip()
    if not url or len(url) > MAX_URL:
        raise MonitorError(f"Ek bağlantısı 1–{MAX_URL} karakter olmalı.")
    if any(ch.isspace() or ord(ch) < 32 or ch in '<>"\\`' or ch in BIDI_CONTROLS for ch in url):
        raise MonitorError("Ek bağlantısı boşluk ya da izin verilmeyen karakter içeremez.")
    try:
        parts = urlsplit(url)
    except ValueError as exc:
        raise MonitorError("Ek bağlantısı geçerli bir URL değil.") from exc
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc or parts.username or parts.password:
        raise MonitorError("Ek bağlantısı kullanıcı bilgisi içermeyen bir http(s) adresi olmalı.")
    host = parts.hostname or ""
    if not host or not re.match(r"^[A-Za-z0-9.\-\[\]:]+$", host):
        raise MonitorError("Ek bağlantısının sunucu adı geçersiz.")
    return url


def clean_attachments(value: Any) -> list[dict[str, str | None]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise MonitorError("attachments bir liste olmalı.")
    if len(value) > MAX_ATTACHMENTS:
        raise MonitorError(f"Bir müdahaleye en fazla {MAX_ATTACHMENTS} bağlantı eklenebilir.")
    out: list[dict[str, str | None]] = []
    seen: set[str] = set()
    for item in value:
        if isinstance(item, str):
            item = {"url": item}
        if not isinstance(item, dict):
            raise MonitorError("Her ek {url, label} nesnesi olmalı.")
        url = clean_url(item.get("url"))
        if url in seen:
            continue
        seen.add(url)
        out.append({"url": url, "label": clean_text(item.get("label"), "label", MAX_LINK_LABEL)})
    return out


def _cleaners() -> dict[str, Any]:
    return {
        "status": clean_status,
        "planned_start": lambda v: clean_date(v, "planned_start"),
        "planned_end": lambda v: clean_date(v, "planned_end"),
        "actual_start": lambda v: clean_date(v, "actual_start"),
        "actual_end": lambda v: clean_date(v, "actual_end"),
        "responsible": lambda v: clean_text(v, "responsible", MAX_RESPONSIBLE),
        "realised_cost": clean_cost,
        "notes": lambda v: clean_text(v, "notes", MAX_NOTES),
        "attachments": clean_attachments,
    }


def _check_date_order(item: Mapping[str, Any]) -> None:
    for a, b, label in (("planned_start", "planned_end", "Planlanan"), ("actual_start", "actual_end", "Gerçekleşen")):
        if item.get(a) and item.get(b) and item[b] < item[a]:
            raise MonitorError(f"{label} bitiş tarihi başlangıçtan önce olamaz.")


def add_months(day: date, months: int) -> date:
    y, m = divmod(day.month - 1 + months, 12)
    year, month = day.year + y, m + 1
    for d in (day.day, 30, 29, 28):
        try:
            return date(year, month, d)
        except ValueError:
            continue
    return date(year, month, 28)


def phase_window(start: date, phase: int | None, months: int, n_phases: int) -> tuple[str, str]:
    """Planned window of a phase: consecutive blocks of ``months``; no phase = the whole span."""
    if phase is None:
        return start.isoformat(), (add_months(start, months * max(1, n_phases)) - timedelta(days=1)).isoformat()
    s = add_months(start, months * (phase - 1))
    e = add_months(start, months * phase) - timedelta(days=1)
    return s.isoformat(), e.isoformat()


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def build_items(records: Iterable[Mapping[str, Any]], *, start_date: str | None, phase_months: int | None,
                n_phases: int) -> list[dict[str, Any]]:
    """Initial item rows (status ``planlandi``) from candidate records carrying an optional ``phase``."""
    from engine.placenames import district_name, mahalle_name

    start = date.fromisoformat(start_date) if start_date else None
    items: list[dict[str, Any]] = []
    for order, rec in enumerate(records, start=1):
        cid = str(rec.get("candidate_id"))
        if not is_safe_id(cid):
            raise MonitorError(f"Portföyde geçersiz aday kimliği: {cid[:40]!r}")
        phase = rec.get("phase")
        phase = int(phase) if isinstance(phase, int) and not isinstance(phase, bool) else None
        ps = pe = None
        if start is not None and phase_months:
            ps, pe = phase_window(start, phase, phase_months, n_phases)
        ilce = rec.get("ilce")
        items.append({
            "candidate_id": cid,
            "order": order,
            "kind": rec.get("kind"),
            "ilce": ilce,
            "ilce_ad": district_name(ilce) if ilce else None,
            "mahalle": rec.get("mahalle"),
            "mahalle_ad": mahalle_name(unit_id=rec.get("unit_id"), mahalle_key=rec.get("mahalle"), ilce_key=ilce)
            if (rec.get("unit_id") or rec.get("mahalle")) else None,
            "area_m2": _num(rec.get("area_m2")),
            "cost_proxy": _num(rec.get("cost_proxy")),
            "implementation_instrument": rec.get("implementation_instrument"),
            "phase": phase,
            "status": "planlandi",
            "planned_start": ps,
            "planned_end": pe,
            "actual_start": None,
            "actual_end": None,
            "responsible": None,
            "realised_cost": None,
            "notes": None,
            "attachments": [],
        })
    return items


# --------------------------------------------------------------------------- chain & projection
def verify_events(events: list[Any]) -> dict[str, Any]:
    previous: str | None = None
    expected = set(_EVENT_FIELDS)
    for pos, ev in enumerate(events):
        seq = pos + 1
        reason = None
        if not isinstance(ev, dict) or set(ev) != expected:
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
            return {"verified": False, "n_events": len(events), "broken_at": seq, "reason": reason,
                    "head_event_sha256": previous}
        previous = ev["event_sha256"]
    return {"verified": True, "n_events": len(events), "broken_at": None, "reason": None, "head_event_sha256": previous}


def project(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Replay the log into plan states (deleted plans keep a ``deleted`` flag)."""
    plans: dict[str, dict[str, Any]] = {}
    for ev in events:
        etype, pid, p = ev.get("type"), ev.get("plan_id"), ev.get("payload") or {}
        ts, sha = ev.get("created_at"), ev.get("event_sha256")
        if etype == "plan_create" and isinstance(pid, str):
            items = {}
            for it in p.get("items") or []:
                row = dict(it)
                row.update({"updated_at": ts, "event_count": 1, "last_event_sha256": sha, "last_actor": ev.get("actor")})
                items[row["candidate_id"]] = row
            plans[pid] = {
                "plan_id": pid,
                "name": p.get("name"),
                "run_id": p.get("run_id"),
                "run_title": p.get("run_title"),
                "solution_id": p.get("solution_id"),
                "mode": p.get("mode"),
                "access_threshold_s": p.get("access_threshold_s"),
                "phasing": p.get("phasing"),
                "start_date": p.get("start_date"),
                "phase_months": p.get("phase_months"),
                "created_at": ts,
                "created_by": ev.get("actor"),
                "updated_at": ts,
                "n_events": 1,
                "deleted": False,
                "deleted_at": None,
                "items": items,
            }
        elif etype == "item_update" and pid in plans:
            plan = plans[pid]
            item = plan["items"].get(ev.get("candidate_id"))
            if item is None:
                continue
            for key, value in (p.get("changes") or {}).items():
                if key in EDITABLE_FIELDS:
                    item[key] = value
            item["updated_at"] = ts
            item["event_count"] += 1
            item["last_event_sha256"] = sha
            item["last_actor"] = ev.get("actor")
            plan["updated_at"] = ts
            plan["n_events"] += 1
        elif etype == "plan_delete" and pid in plans:
            plans[pid]["deleted"] = True
            plans[pid]["deleted_at"] = ts
            plans[pid]["n_events"] += 1
    return plans


def item_list(plan: Mapping[str, Any]) -> list[dict[str, Any]]:
    return sorted(plan["items"].values(), key=lambda r: (r.get("phase") is None, r.get("phase") or 0, r.get("order") or 0))


def plan_summary(plan: Mapping[str, Any], today: date | None = None) -> dict[str, Any]:
    items = list(plan["items"].values())
    counts = {s: 0 for s in STATUSES}
    for it in items:
        counts[it["status"]] = counts.get(it["status"], 0) + 1
    today_s = (today or date.today()).isoformat()
    return {
        "plan_id": plan["plan_id"], "name": plan["name"], "run_id": plan["run_id"], "run_title": plan.get("run_title"),
        "solution_id": plan["solution_id"], "phasing": plan.get("phasing"), "n_items": len(items),
        "status_counts": counts, "overdue": sum(1 for it in items if _is_overdue(it, today_s)),
        "created_at": plan["created_at"], "updated_at": plan["updated_at"], "n_events": plan["n_events"],
    }


def plan_view(plan: Mapping[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in plan.items() if k != "items"}
    out["items"] = item_list(plan)
    out["n_items"] = len(out["items"])
    return out


# --------------------------------------------------------------------------- store
class MonitorStore:
    """Append-only SHA-256 chained monitoring log; atomic writes; one shared lock per path."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()

    # ---- io
    def _read(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise MonitorIntegrityError(f"İzleme günlüğü okunamadı: {exc}") from exc
        if not isinstance(doc, dict) or doc.get("schema") != MONITOR_SCHEMA or not isinstance(doc.get("events"), list):
            raise MonitorIntegrityError("İzleme günlüğü beklenmeyen bir şema içeriyor.")
        return doc["events"]

    @staticmethod
    def _serialise(events: list[dict[str, Any]]) -> str:
        return json.dumps({"schema": MONITOR_SCHEMA, "events": events}, ensure_ascii=False, indent=1, allow_nan=False)

    def _write(self, events: list[dict[str, Any]], text: str | None = None) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        if text is None:
            text = self._serialise(events)
        try:
            with tmp.open("x", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            for attempt in range(REPLACE_RETRIES):
                try:
                    os.replace(tmp, self.path)
                    break
                except PermissionError:
                    # Windows: the target may be held open briefly by a reader in another process.
                    if attempt == REPLACE_RETRIES - 1:
                        raise
                    time.sleep(0.02 * (attempt + 1))
        finally:
            if tmp.exists():
                tmp.unlink()

    def _append(self, events: list[dict[str, Any]], *, etype: str, plan_id: str, candidate_id: str | None,
                actor: str, payload: dict[str, Any]) -> dict[str, Any]:
        check = verify_events(events)
        if not check["verified"]:
            raise MonitorIntegrityError(f"İzleme zinciri {check['broken_at']}. olayda bozuk; ekleme reddedildi.")
        if len(events) >= MAX_EVENTS:
            raise MonitorTooLarge(f"İzleme günlüğü {MAX_EVENTS} olay sınırına ulaştı.")
        ev: dict[str, Any] = {
            "id": str(uuid4()),
            "seq": len(events) + 1,
            "type": etype,
            "plan_id": plan_id,
            "candidate_id": candidate_id,
            "actor": actor,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "payload": payload,
            "payload_sha256": _sha(payload),
            "previous_event_sha256": events[-1]["event_sha256"] if events else None,
        }
        ev["event_sha256"] = _sha(_event_material(ev))
        events.append(ev)
        text = self._serialise(events)
        if len(text.encode("utf-8")) > MAX_LOG_BYTES:
            events.pop()
            raise MonitorTooLarge(f"İzleme günlüğü {MAX_LOG_BYTES / (1024 * 1024):g} MB boyut sınırına ulaştı; yeni olay eklenemez.")
        self._write(events, text)
        return ev

    # ---- reads
    def events(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._read()

    def verify(self) -> dict[str, Any]:
        try:
            return verify_events(self.events())
        except MonitorIntegrityError as exc:
            return {"verified": False, "n_events": None, "broken_at": None, "reason": str(exc), "head_event_sha256": None}

    def live_plans(self) -> dict[str, dict[str, Any]]:
        return {pid: p for pid, p in project(self.events()).items() if not p["deleted"]}

    def plan(self, plan_id: str) -> dict[str, Any]:
        plan = self.live_plans().get(plan_id)
        if plan is None:
            raise PlanNotFound(f"İzleme planı bulunamadı: {plan_id}")
        return plan

    # ---- writes
    def create_plan(self, *, meta: dict[str, Any], items: list[dict[str, Any]], actor: str) -> dict[str, Any]:
        if not items:
            raise MonitorError("Portföyde izlenecek müdahale yok.")
        if len(items) > MAX_ITEMS:
            raise MonitorTooLarge(f"Bir izleme planı en fazla {MAX_ITEMS} müdahale içerebilir ({len(items)} verildi).")
        name = clean_text(meta.get("name"), "name", MAX_NAME) or f"İzleme planı · {meta.get('solution_id')}"
        payload = {**meta, "name": name, "items": items}
        with self._lock:
            events = self._read()
            live = [p for p in project(events).values() if not p["deleted"]]
            if len(live) >= MAX_PLANS:
                raise MonitorConflict(f"En fazla {MAX_PLANS} etkin izleme planı tutulabilir; önce birini silin.")
            created = sum(1 for ev in events if ev.get("type") == "plan_create")
            if created >= MAX_PLAN_CREATIONS:
                raise MonitorConflict(
                    f"Bu izleme günlüğünde toplam {MAX_PLAN_CREATIONS} plan oluşturma sınırına ulaşıldı (silinen planlar dahil; "
                    "silme yalnız mezar taşı ekler). Yeni plan için günlüğü arşivleyip yeni bir günlük dosyası başlatın.")
            plan_id = f"mp{uuid4().hex[:12]}"
            self._append(events, etype="plan_create", plan_id=plan_id, candidate_id=None, actor=actor, payload=payload)
            return project(events)[plan_id]

    def patch_item(self, plan_id: str, candidate_id: str, updates: Any, *, actor: str,
                   if_match: str | None = None) -> tuple[dict[str, Any], bool]:
        if not isinstance(updates, dict):
            raise MonitorError("JSON nesnesi bekleniyor.")
        unknown = [k for k in updates if k not in EDITABLE_FIELDS and k not in ("if_match", "actor", "author")]
        if unknown:
            raise MonitorError(f"Düzenlenemeyen alan: {', '.join(sorted(unknown)[:5])}.")
        cleaners = _cleaners()
        cleaned = {k: cleaners[k](updates[k]) for k in EDITABLE_FIELDS if k in updates}
        if not cleaned:
            raise MonitorError(f"Güncellenecek bir alan gerekli: {', '.join(EDITABLE_FIELDS)}.")
        with self._lock:
            events = self._read()
            plans = project(events)
            plan = plans.get(plan_id)
            if plan is None or plan["deleted"]:
                raise PlanNotFound(f"İzleme planı bulunamadı: {plan_id}")
            item = plan["items"].get(candidate_id)
            if item is None:
                raise PlanNotFound(f"Bu planda böyle bir müdahale yok: {candidate_id}")
            if if_match and if_match != item["last_event_sha256"]:
                raise MonitorConflict("Müdahale bu arada başka biri tarafından güncellendi; görünümü yenileyin.")
            changes = {k: v for k, v in cleaned.items() if item.get(k) != v}
            if not changes:
                return item, False
            _check_date_order({**item, **changes})
            self._append(events, etype="item_update", plan_id=plan_id, candidate_id=candidate_id, actor=actor,
                         payload={"changes": changes})
            return project(events)[plan_id]["items"][candidate_id], True

    def delete_plan(self, plan_id: str, *, actor: str) -> dict[str, Any]:
        with self._lock:
            events = self._read()
            plan = project(events).get(plan_id)
            if plan is None or plan["deleted"]:
                raise PlanNotFound(f"İzleme planı bulunamadı: {plan_id}")
            ev = self._append(events, etype="plan_delete", plan_id=plan_id, candidate_id=None, actor=actor, payload={})
            return {"plan_id": plan_id, "deleted": True, "deleted_at": ev["created_at"], "event_sha256": ev["event_sha256"]}

    def history(self, plan_id: str, candidate_id: str | None = None) -> list[dict[str, Any]]:
        """Change records (oldest first) with from/to values replayed from the chain."""
        events = self.events()
        plans = project(events)
        if plan_id not in plans or plans[plan_id]["deleted"]:
            raise PlanNotFound(f"İzleme planı bulunamadı: {plan_id}")
        if candidate_id is not None and candidate_id not in plans[plan_id]["items"]:
            raise PlanNotFound(f"Bu planda böyle bir müdahale yok: {candidate_id}")
        state: dict[str, dict[str, Any]] = {}
        out: list[dict[str, Any]] = []
        for ev in events:
            if ev.get("plan_id") != plan_id:
                continue
            if ev["type"] == "plan_create":
                state = {it["candidate_id"]: dict(it) for it in (ev["payload"].get("items") or [])}
                if candidate_id is None or candidate_id in state:
                    out.append({"seq": ev["seq"], "type": "plan_create", "candidate_id": candidate_id, "actor": ev["actor"],
                                "created_at": ev["created_at"], "changes": [], "event_sha256": ev["event_sha256"]})
            elif ev["type"] == "item_update":
                cid = ev.get("candidate_id")
                before = state.setdefault(cid, {})
                rows = []
                for key, value in (ev["payload"].get("changes") or {}).items():
                    rows.append({"field": key, "from": before.get(key), "to": value})
                    before[key] = value
                if candidate_id is None or cid == candidate_id:
                    out.append({"seq": ev["seq"], "type": "item_update", "candidate_id": cid, "actor": ev["actor"],
                                "created_at": ev["created_at"], "changes": rows, "event_sha256": ev["event_sha256"]})
        return out


_STORES: dict[str, MonitorStore] = {}
_STORES_LOCK = threading.Lock()


def store_for(path: Path) -> MonitorStore:
    """One shared store (and lock) per resolved path so concurrent requests serialise their appends."""
    norm = os.path.normcase(str(Path(path).expanduser().resolve()))
    with _STORES_LOCK:
        st = _STORES.get(norm)
        if st is None:
            st = _STORES[norm] = MonitorStore(Path(norm))
        return st


# --------------------------------------------------------------------------- progress
def _is_overdue(item: Mapping[str, Any], today_iso: str) -> bool:
    return bool(item.get("planned_end")) and item["planned_end"] < today_iso and item.get("status") not in CLOSED


def _share(part: float | None, whole: float | None) -> float | None:
    if part is None or whole is None or whole <= 0:
        return None
    return part / whole


def progress(plan: Mapping[str, Any], today: date | None = None) -> dict[str, Any]:
    """Counts, area shares, phase progress, overdue list and the two separate cost ledgers."""
    today_s = (today or date.today()).isoformat()
    items = item_list(plan)
    n = len(items)
    area_known = [it for it in items if it.get("area_m2") is not None]
    area_total = sum(it["area_m2"] for it in area_known) if area_known else None
    # Area shares use the same base as count shares: cancelled (iptal) items stay out of the denominator.
    area_active_known = [it["area_m2"] for it in area_known if it["status"] != "iptal"]
    area_active = sum(area_active_known) if area_active_known else None
    by_status = []
    for s in STATUSES:
        rows = [it for it in items if it["status"] == s]
        known = [it["area_m2"] for it in rows if it.get("area_m2") is not None]
        area = sum(known) if known else (0.0 if not rows else None)
        by_status.append({
            "status": s, "label_tr": STATUS_META[s]["tr"], "label_en": STATUS_META[s]["en"], "color": STATUS_META[s]["color"],
            "n": len(rows), "share_n": _share(len(rows), n), "area_m2": area,
            "share_area": _share(area, area_active) if (area is not None and s != "iptal") else None,
            "area_missing": sum(1 for it in rows if it.get("area_m2") is None),
        })
    phases: dict[Any, list[dict[str, Any]]] = {}
    for it in items:
        phases.setdefault(it.get("phase"), []).append(it)
    phase_rows = []
    for ph in sorted(phases, key=lambda p: (p is None, p or 0)):
        rows = phases[ph]
        done = [it for it in rows if it["status"] == DONE]
        known = [it["area_m2"] for it in rows if it.get("area_m2") is not None and it["status"] != "iptal"]
        done_area = [it["area_m2"] for it in done if it.get("area_m2") is not None]
        starts = [it["planned_start"] for it in rows if it.get("planned_start")]
        ends = [it["planned_end"] for it in rows if it.get("planned_end")]
        a_starts = [it["actual_start"] for it in rows if it.get("actual_start")]
        a_ends = [it["actual_end"] for it in done if it.get("actual_end")]
        active = [it for it in rows if it["status"] != "iptal"]
        phase_rows.append({
            "phase": ph, "n": len(rows), "n_done": len(done), "n_cancelled": len(rows) - len(active),
            "share_done": _share(len(done), len(active)),
            "share_done_area": _share(sum(done_area), sum(known)) if known else None,
            "overdue": sum(1 for it in rows if _is_overdue(it, today_s)),
            "counts": {s: sum(1 for it in rows if it["status"] == s) for s in STATUSES},
            "planned_start": min(starts) if starts else None, "planned_end": max(ends) if ends else None,
            "actual_start": min(a_starts) if a_starts else None,
            "actual_end": max(a_ends) if a_ends and len(done) == len(active) else None,
        })
    overdue = [{"candidate_id": it["candidate_id"], "phase": it.get("phase"), "status": it["status"],
                "planned_end": it["planned_end"], "days_late": (date.fromisoformat(today_s) - date.fromisoformat(it["planned_end"])).days}
               for it in items if _is_overdue(it, today_s)]
    overdue.sort(key=lambda r: (-r["days_late"], r["candidate_id"]))
    realised = [it["realised_cost"] for it in items if it.get("realised_cost") is not None]
    proxies = [it["cost_proxy"] for it in items if it.get("cost_proxy") is not None]
    done_items = [it for it in items if it["status"] == DONE]
    done_proxies = [it["cost_proxy"] for it in done_items if it.get("cost_proxy") is not None]
    finished_late = [it for it in done_items if it.get("actual_end") and it.get("planned_end") and it["actual_end"] > it["planned_end"]]
    return {
        "today": today_s,
        "n_items": n,
        "n_done": len(done_items),
        "n_active": sum(1 for it in items if it["status"] != "iptal"),
        "share_done": _share(len(done_items), sum(1 for it in items if it["status"] != "iptal")),
        "area_total_m2": area_total,
        "area_active_m2": area_active,
        "area_missing": n - len(area_known),
        "share_basis": {
            "count": "share_done = n_done / (n_items - iptal)",
            "area": "by_status[].share_area and phases[].share_done_area divide by the known area of non-cancelled "
                    "items (area_active_m2); the iptal row has share_area = null; area_total_m2 still includes iptal",
            "label_tr": "Sayı ve alan payları iptal edilen müdahaleleri paydaya katmaz; alanı bilinmeyen müdahaleler alan payının dışındadır.",
            "label_en": "Count and area shares leave cancelled interventions out of the denominator; interventions with unknown area are outside the area share.",
        },
        "by_status": by_status,
        "phases": phase_rows,
        "overdue_count": len(overdue),
        "overdue": overdue[:200],
        "overdue_rule": "planned_end < today and status not in (tamamlandi, iptal)",
        "done_without_actual_end": sum(1 for it in done_items if not it.get("actual_end")),
        "done_finished_late": len(finished_late),
        "no_planned_dates": sum(1 for it in items if not it.get("planned_end")),
        "realised_cost": {
            "unit": "entered_currency_amount",
            "label_tr": "Gerçekleşen maliyet (girilen tutar)",
            "label_en": "Realised cost (entered amount)",
            "sum": sum(realised) if realised else None,
            "n_entered": len(realised),
            "n_missing": n - len(realised),
        },
        "model_cost_proxy": {
            "unit": "relative_proxy_only",
            "label_tr": "Model bağıl maliyet vekili (q_j, birimsiz)",
            "label_en": "Model relative cost proxy (q_j, unitless)",
            "sum_plan": sum(proxies) if proxies else None,
            "sum_completed": sum(done_proxies) if done_proxies else None,
            "n_missing": n - len(proxies),
        },
        "cost_note": "Gerçekleşen maliyet ile model maliyet vekili farklı büyüklüklerdir; toplanmaz ve oranlanmaz.",
    }


def expected_access(sites: Any, plan: Mapping[str, Any], *, max_picks: int) -> dict[str, Any]:
    """Exploratory newly reached persons from the published walking OD for completed vs all planned items."""
    mode = plan.get("mode") or "daily"
    thr = plan.get("access_threshold_s") or (900 if mode == "emergency" else 600)
    items = item_list(plan)
    done_ids = [it["candidate_id"] for it in items if it["status"] == DONE]
    plan_ids = [it["candidate_id"] for it in items if it["status"] != "iptal"]

    def run(ids: list[str]) -> dict[str, Any] | None:
        if not ids:
            return None
        try:
            ev = sites.evaluate(ids, mode=mode, map_threshold=int(thr), max_picks=max(max_picks, len(ids)))
        except ValueError:
            return None
        return {"totals": ev["totals"], "improved_pop": ev["improved_pop"], "mahalle_changed": ev["mahalle_changed"],
                "n_used": len(ev["used"]), "unrouted": ev["unrouted"], "not_sketchable": ev["not_sketchable"]}

    done_eval = run(done_ids)
    plan_eval = run(plan_ids)
    rows = []
    for idx, t in enumerate((plan_eval or {}).get("totals") or [{"threshold_s": s} for s in (300, 600, 900)]):
        thr_s = t["threshold_s"]
        d = done_eval["totals"][idx] if done_eval else None
        rows.append({
            "threshold_s": thr_s, "minutes": thr_s // 60,
            "planned_pop_new": t.get("pop_new") if plan_eval else None,
            "completed_pop_new": d["pop_new"] if d else (0.0 if not done_ids else None),
            "share_reached": _share(d["pop_new"], t.get("pop_new")) if (d and plan_eval) else (0.0 if not done_ids and plan_eval else None),
        })
    return {
        "mode": mode, "threshold_s": thr, "n_completed": len(done_ids), "n_planned": len(plan_ids),
        "rows": rows,
        "completed": done_eval, "planned": plan_eval,
        "label_tr": "Keşifsel beklenti: yayımlanmış yaya OD'sine göre tamamlanan müdahalelerle yeni erişmesi beklenen kişi; ölçülmüş kullanım değildir.",
        "label_en": "Exploratory expectation: persons expected to newly reach a park through completed interventions on the published walking OD; not measured use.",
    }


# --------------------------------------------------------------------------- exports
EXPORT_COLUMNS = (
    "candidate_id", "phase", "order", "kind", "ilce", "ilce_ad", "mahalle", "mahalle_ad", "area_m2",
    "status", "status_tr", "planned_start", "planned_end", "actual_start", "actual_end", "overdue",
    "responsible", "realised_cost_entered", "model_cost_proxy_relative", "notes", "attachments",
    "updated_at", "event_count", "last_event_sha256",
)


def _formula_lead(value: str) -> bool:
    """True when the first character, or the first after any Unicode whitespace (incl. U+3000), may start a formula."""
    return value[:1] in ("\t", "\r") or value.lstrip()[:1] in _FORMULA_LEAD


def csv_safe(value: Any) -> Any:
    """Spreadsheet formula-injection guard for one CSV cell (also full-width =+-@ and leading Unicode blanks)."""
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        value = _canonical(value)
    if isinstance(value, str) and _formula_lead(value):
        return "'" + value
    return value


def _put(ws: Any, row: int, col: int, value: Any) -> None:
    """Write one XLSX cell. Strings are stored with the explicit string type, so a leading = is text, never a
    formula; therefore no "'" prefix is added (it would become part of the stored value)."""
    if isinstance(value, (dict, list)):
        value = _canonical(value)
    cell = ws.cell(row=row, column=col)
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"


def export_rows(plan: Mapping[str, Any], today: date | None = None) -> list[dict[str, Any]]:
    today_s = (today or date.today()).isoformat()
    rows = []
    for it in item_list(plan):
        rows.append({
            **{k: it.get(k) for k in ("candidate_id", "phase", "order", "kind", "ilce", "ilce_ad", "mahalle", "mahalle_ad",
                                      "area_m2", "status", "planned_start", "planned_end", "actual_start", "actual_end",
                                      "responsible", "notes", "updated_at", "event_count", "last_event_sha256")},
            "status_tr": STATUS_META[it["status"]]["tr"],
            "overdue": _is_overdue(it, today_s),
            "realised_cost_entered": it.get("realised_cost"),
            "model_cost_proxy_relative": it.get("cost_proxy"),
            "attachments": " ".join(a["url"] for a in it.get("attachments") or []),
        })
    return rows


def plan_csv(plan: Mapping[str, Any], today: date | None = None) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(EXPORT_COLUMNS)
    for row in export_rows(plan, today):
        writer.writerow([csv_safe(row.get(c)) for c in EXPORT_COLUMNS])
    return "﻿" + buf.getvalue()


def plan_xlsx(plan: Mapping[str, Any], meta: list[tuple[str, Any]], today: date | None = None) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "izleme"
    ws.append(list(EXPORT_COLUMNS))
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for r_idx, row in enumerate(export_rows(plan, today), start=2):
        for c_idx, col in enumerate(EXPORT_COLUMNS, start=1):
            _put(ws, r_idx, c_idx, row.get(col))
    ws.freeze_panes = "A2"
    info = wb.create_sheet("koken")
    for r_idx, (key, value) in enumerate(meta, start=1):
        _put(info, r_idx, 1, key)
        _put(info, r_idx, 2, value)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def plan_geojson(plan: Mapping[str, Any], geometries: Mapping[str, Any], *, provenance: dict[str, Any] | None = None,
                 today: date | None = None) -> dict[str, Any]:
    features = []
    missing = []
    for row in export_rows(plan, today):
        geom = geometries.get(row["candidate_id"])
        if geom is None:
            missing.append(row["candidate_id"])
            continue
        props = {k: v for k, v in row.items()}
        props["status_color"] = STATUS_META[row["status"]]["color"]
        features.append({"type": "Feature", "geometry": geom, "properties": props})
    fc: dict[str, Any] = {"type": "FeatureCollection", "features": features, "missing_geometry": missing}
    if provenance is not None:
        fc["provenance"] = provenance
    return fc
