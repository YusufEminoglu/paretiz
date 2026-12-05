"""Plan Notları ve Katılım (Plan Notes & Participation) — REST API under /api/v1/ext/notes.

Participatory GIS layer for workshops: georeferenced notes (Point, LineString,
Polygon), categories, status workflow, one-level replies, idempotent votes,
GeoJSON/CSV export, SHA-256 event chain verification, and mahalle/H3 heat.

Notes are participant opinions, never thesis or optimisation results. Every
payload carries an exploratory provenance block.
"""

from __future__ import annotations

import base64
import binascii
import json
import os
from typing import Any

try:  # Routes need Request resolvable at module level when annotations are postponed.
    from fastapi import Request
except ImportError:  # pragma: no cover
    Request = Any  # type: ignore[assignment,misc]

from api import access
from engine.ext_notes import (
    DEFAULT_CATEGORIES,
    MAX_AUTHOR,
    MAX_CATEGORIES,
    MAX_BYTES,
    MAX_CATEGORY,
    MAX_RECORDS,
    MAX_TEXT,
    NOTES_SCHEMA,
    STATUSES,
    NoteNotFound,
    NotesError,
    NotesForbidden,
    NotesIntegrityError,
    NotesSpatial,
    NotesStore,
    NotesTooLarge,
    clean_opt_str,
    default_notes_path,
    filter_notes,
    notes_csv,
    notes_geojson,
)

METHOD = "participatory GIS notes"
ASSUMPTIONS_TR = [
    "Plan notları katılımcı ve paydaş görüşleridir; bilimsel analiz ya da optimizasyon sonucu değildir.",
    "Her ekleme, güncelleme, durum değişikliği, yanıt ve oy SHA-256 zincirli eklemeli olay günlüğüne yazılır; güncel durum günlükten türetilir.",
    "Analitik CRS EPSG:5253, gösterim ve girdi CRS EPSG:4326 (WGS84).",
]


def _current_user(request: Any) -> tuple[str, bool]:
    """Return (user, auth_enabled). Uses HTTP Basic username when auth is on, else 'yerel'."""
    if not os.environ.get(access.AUTH_ENV):
        return "yerel", False
    auth = request.headers.get("authorization", "") if request is not None else ""
    if auth.lower().startswith("basic "):
        try:
            name, _, _ = base64.b64decode(auth[6:].strip()).decode("utf-8").partition(":")
            name = name.strip()
            if name:
                return name[:MAX_AUTHOR], True
        except (ValueError, binascii.Error, UnicodeDecodeError):
            pass
    return "yerel", True


def register(app: Any, ctx: Any) -> None:
    from fastapi import Body, HTTPException
    from fastapi.responses import Response

    spatial_notes = NotesSpatial(ctx.platform_root)
    app.state.ext_notes_spatial = spatial_notes

    def store() -> NotesStore:
        override = getattr(app.state, "ext_notes_path", None)
        return NotesStore(override or default_notes_path(ctx.platform_root))

    def prov(operation: str, extra: list[str] | None = None) -> dict[str, Any]:
        block = ctx.provenance(
            method=METHOD,
            engine="engine.ext_notes",
            inputs=[".local/notes.json", "data/paper01/a01_fur_mahalle.parquet"],
            status="exploratory",
            assumptions=ASSUMPTIONS_TR + (extra or []),
        )
        block["operation"] = operation
        block["participant_opinions_only"] = True
        block["note"] = "Plan notları katılımcı görüşleridir; analiz sonucu değildir."
        return block

    def body_dict(payload: Any) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise HTTPException(status_code=422, detail="JSON nesnesi bekleniyor.")
        return payload

    def guard(fn: Any, *, write: bool = False) -> Any:
        try:
            return fn()
        except NoteNotFound as exc:
            raise HTTPException(status_code=404, detail=f"Plan notu bulunamadı: {exc}") from exc
        except NotesForbidden as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except NotesTooLarge as exc:
            raise HTTPException(status_code=413, detail=str(exc)) from exc
        except NotesError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except NotesIntegrityError as exc:
            raise HTTPException(status_code=409 if write else 503, detail=str(exc)) from exc
        except OSError as exc:
            raise HTTPException(status_code=503, detail=f"Not deposuna erişilemedi: {exc}") from exc

    # ------------------------------------------------------------------ status & categories
    @app.get("/api/v1/ext/notes/status")
    def notes_status(request: Request) -> dict[str, Any]:
        user, auth_enabled = _current_user(request)
        st = store()
        check = st.verify()
        categories = list(DEFAULT_CATEGORIES)
        n_notes = 0
        try:
            all_notes, categories, _ = st.state()
            n_notes = len(all_notes)
        except NotesIntegrityError:
            pass
        return {
            "tool": "notes",
            "method": METHOD,
            "schema": NOTES_SCHEMA,
            "user": user,
            "auth_enabled": auth_enabled,
            "categories": categories,
            "default_categories": list(DEFAULT_CATEGORIES),
            "statuses": list(STATUSES),
            "limits": {
                "max_text": MAX_TEXT,
                "max_author": MAX_AUTHOR,
                "max_category": MAX_CATEGORY,
                "max_categories": MAX_CATEGORIES,
                "max_records": MAX_RECORDS,
                "max_bytes": MAX_BYTES,
            },
            "store": {
                "file": st.path.name,
                "n_events": check.get("n_events"),
                "n_notes": n_notes,
                "verified": check.get("verified"),
            },
            "provenance": prov("status"),
        }

    @app.get("/api/v1/ext/notes/categories")
    def notes_get_categories() -> dict[str, Any]:
        def run() -> dict[str, Any]:
            _, categories, _ = store().state()
            return {"categories": categories, "default_categories": list(DEFAULT_CATEGORIES), "provenance": prov("categories list")}
        return guard(run)

    @app.put("/api/v1/ext/notes/categories")
    def notes_put_categories(request: Request, payload: Any = Body(...)) -> dict[str, Any]:
        data = body_dict(payload)
        user, _ = _current_user(request)

        def run() -> dict[str, Any]:
            # Same control / bidi character rules as every other free-text field (422 on violation).
            actor = user if user != "yerel" else (clean_opt_str(data.get("author"), "author", max_len=MAX_AUTHOR) or "yerel")
            cats = store().set_categories(data.get("categories"), actor=actor)
            return {"categories": cats, "verify": store().verify(), "provenance": prov("categories update")}
        return guard(run, write=True)

    # ------------------------------------------------------------------ CRUD + thread + vote
    @app.get("/api/v1/ext/notes/notes")
    def notes_list(
        category: str | None = None,
        status: str | None = None,
        bbox: str | None = None,
        mahalle: str | None = None,
        candidate: str | None = None,
        run_id: str | None = None,
        solution_id: str | None = None,
        q: str | None = None,
    ) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            all_notes, categories, check = store().state()
            filtered = filter_notes(
                all_notes,
                category=category,
                status=status,
                bbox=bbox,
                mahalle=mahalle,
                candidate=candidate,
                run_id=run_id,
                solution_id=solution_id,
                q=q,
            )
            return {
                "notes": filtered,
                "total": len(all_notes),
                "filtered": len(filtered),
                "categories": categories,
                "statuses": list(STATUSES),
                "verify": check,
                "provenance": prov("notes list"),
            }
        return guard(run)

    @app.post("/api/v1/ext/notes/notes", status_code=201)
    def notes_create(request: Request, payload: Any = Body(...)) -> dict[str, Any]:
        data = body_dict(payload)
        user, _ = _current_user(request)
        portfolio = data.get("portfolio")
        if portfolio is None and (data.get("run_id") or data.get("solution_id")):
            portfolio = {"run_id": data.get("run_id"), "solution_id": data.get("solution_id")}

        def run() -> dict[str, Any]:
            note, check = store().create_note(
                geometry=data.get("geometry"),
                text=data.get("text"),
                category=data.get("category"),
                author=data.get("author"),
                auth_user=user,
                candidate_id=data.get("candidate_id"),
                mahalle=data.get("mahalle"),
                portfolio=portfolio,
                status=data.get("status"),
            )
            return {"note": note, "verify": check, "provenance": prov("note create")}
        return guard(run, write=True)

    @app.get("/api/v1/ext/notes/notes/{note_id}")
    def notes_get(note_id: str) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            note = store().get_note(note_id)
            return {"note": note, "provenance": prov("note get")}
        return guard(run)

    @app.patch("/api/v1/ext/notes/notes/{note_id}")
    def notes_patch(note_id: str, request: Request, payload: Any = Body(...)) -> dict[str, Any]:
        data = body_dict(payload)
        user, _ = _current_user(request)

        def run() -> dict[str, Any]:
            note, check = store().patch_note(
                note_id,
                data,
                auth_user=user,
                actor_label=data.get("author"),
            )
            return {"note": note, "verify": check, "provenance": prov("note patch")}
        return guard(run, write=True)

    @app.post("/api/v1/ext/notes/notes/{note_id}/reply", status_code=201)
    def notes_reply(note_id: str, request: Request, payload: Any = Body(...)) -> dict[str, Any]:
        data = body_dict(payload)
        user, _ = _current_user(request)

        def run() -> dict[str, Any]:
            note, reply, check = store().add_reply(
                note_id,
                text=data.get("text"),
                author=data.get("author"),
                auth_user=user,
            )
            return {"note": note, "reply": reply, "verify": check, "provenance": prov("note reply")}
        return guard(run, write=True)

    @app.post("/api/v1/ext/notes/notes/{note_id}/vote")
    def notes_vote(note_id: str, request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        data = {} if payload is None else body_dict(payload)
        user, _ = _current_user(request)

        def run() -> dict[str, Any]:
            note, already_voted, check = store().add_vote(
                note_id,
                author=data.get("author"),
                auth_user=user,
            )
            return {
                "note": note,
                "voted": True,
                "already_voted": already_voted,
                "votes": note["votes"],
                "verify": check,
                "provenance": prov("note vote"),
            }
        return guard(run, write=True)

    # ------------------------------------------------------------------ exports, verify & spatial heat
    @app.get("/api/v1/ext/notes/export.geojson")
    def notes_export_geojson(
        category: str | None = None,
        status: str | None = None,
        bbox: str | None = None,
        mahalle: str | None = None,
        candidate: str | None = None,
        q: str | None = None,
    ) -> Any:
        def run() -> Response:
            all_notes, _, _ = store().state()
            filtered = filter_notes(
                all_notes,
                category=category,
                status=status,
                bbox=bbox,
                mahalle=mahalle,
                candidate=candidate,
                q=q,
            )
            fc = notes_geojson(filtered, provenance=prov("export geojson"))
            return Response(
                content=json.dumps(fc, ensure_ascii=False, indent=1).encode("utf-8"),
                media_type="application/geo+json; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="paretiz_plan_notlari.geojson"'},
            )
        return guard(run)

    @app.get("/api/v1/ext/notes/export.csv")
    def notes_export_csv(
        category: str | None = None,
        status: str | None = None,
        bbox: str | None = None,
        mahalle: str | None = None,
        candidate: str | None = None,
        q: str | None = None,
    ) -> Any:
        def run() -> Response:
            all_notes, _, _ = store().state()
            filtered = filter_notes(
                all_notes,
                category=category,
                status=status,
                bbox=bbox,
                mahalle=mahalle,
                candidate=candidate,
                q=q,
            )
            text = notes_csv(filtered)
            return Response(
                content=text.encode("utf-8"),
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": 'attachment; filename="paretiz_plan_notlari.csv"'},
            )
        return guard(run)

    @app.get("/api/v1/ext/notes/verify")
    def notes_verify() -> dict[str, Any]:
        return {**store().verify(), "provenance": prov("chain verify")}

    @app.get("/api/v1/ext/notes/heat")
    def notes_heat(
        mode: str = "mahalle",
        category: str | None = None,
        status: str | None = None,
        resolution: int = 9,
    ) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            all_notes, _, _ = store().state()
            filtered = filter_notes(all_notes, category=category, status=status)
            result = spatial_notes.heat(filtered, mode=mode, resolution=resolution)
            result["category"] = category
            result["status"] = status
            result["provenance"] = prov(f"spatial heat ({result['mode']})")
            return result
        return guard(run)
