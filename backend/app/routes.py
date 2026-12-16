import secrets
import time
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from . import previews
from .indexing import Control
from . import storage_move
from .recognition import ReviewRequest, review_action
from .person_management import ManagementRequest, manage
from .detection_service import inspection, upgrade

from .catalogue_storage import backup, relocate, usage


class Appearance(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    theme: Literal["light", "dark", "system"] = "light"
    photos: int = Field(100, ge=50, le=200, multiple_of=10)
    people: int = Field(100, ge=50, le=200, multiple_of=10)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str
    purpose: Literal["source", "relocate", "cache", "storage"]


class CacheLimit(BaseModel):
    mib: int = Field(ge=1, le=1048576)


class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str


def catalogue_router(cat):
    router = APIRouter()
    selections = {}

    @router.post("/selections")
    def issue(request: Selection):
        with cat.lock:
            now = time.monotonic()
            for expired in [t for t, (_, _, ttl) in selections.items() if ttl <= now]:
                del selections[expired]
            token = secrets.token_urlsafe(32)
            selections[token] = (Path(request.path), request.purpose, now + 60)
            return {"ticket": token}

    def consume(request, purpose):
        with cat.lock:
            entry = selections.pop(request.ticket, None)
        if not entry or entry[1] != purpose or entry[2] <= time.monotonic():
            raise HTTPException(400, "Select a folder again.")
        return entry[0]

    @router.get("/appearance")
    def appearance():
        with cat.db() as db:
            row = db.execute("SELECT value FROM app_metadata WHERE key='appearance'").fetchone()
            return Appearance.model_validate_json(row[0]) if row else Appearance()

    @router.put("/appearance")
    def set_appearance(settings: Appearance):
        with cat.db() as db:
            db.execute("""INSERT INTO app_metadata(key,value) VALUES('appearance',?)
                          ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                       (settings.model_dump_json(),))
        return settings

    @router.get("/sources")
    def sources():
        return cat.sources()

    @router.post("/sources")
    def register(request: Ticket):
        return cat.register(consume(request, "source"))

    @router.post("/sources/{source_id}/rescan")
    def rescan(source_id: int):
        return cat.rescan(source_id)

    @router.delete("/sources/{source_id}")
    def remove(source_id: int):
        cat.remove(source_id)
        return {"removed": True}

    @router.get("/indexing/status")
    def indexing_status():
        return cat.indexer.status()

    @router.post("/indexing/control")
    def indexing_control(command: Control):
        return cat.indexer.control(command)

    @router.get("/photos")
    def photos(person: int | None = Query(None,ge=1), page: int = Query(1, ge=1, le=100000000), limit: int = Query(50, ge=1, le=200)):
        return cat.photos(page, limit, person)

    @router.post("/detection/enable")
    def enable():
        return upgrade(cat)

    @router.get("/photos/{photo_id}/faces")
    def faces(photo_id: int):
        return cat.detection.result(photo_id)

    @router.post("/photos/{photo_id}/detect")
    def detect(photo_id: int, force: bool = False):
        return cat.detection.result(photo_id, force=force, start=True)

    @router.post("/photos/{photo_id}/runs/{run_id}/embeddings")
    def embeddings(photo_id: int, run_id: int):
        return cat.detection.result(photo_id, embed_run=run_id)

    @router.get("/photos/{photo_id}/faces/{face_id}/alignment")
    def alignment(photo_id: int, face_id: int):
        with cat.lock:
            if cat.detection.pending:
                raise ValueError("Finish processing before previewing alignment.")
            task = cat.detection.worker.submit(cat.detection.embeddings.preview, photo_id, face_id)
        return task.result()

    @router.get("/photos/{photo_id}/inspection-preview")
    def inspect(photo_id: int):
        return inspection(cat, photo_id)

    @router.get("/storage")
    def storage():
        with cat.lock:
            return {"locations": usage(cat), "limit": previews.limit(cat), "move": storage_move.info(cat)}

    @router.post("/storage/change")
    def storage_change(command: storage_move.Change):
        with cat.lock:
            if command.op=="cancel":
                return storage_move.cancel(cat)
            if command.op=="cleanup":
                return storage_move.cleanup(cat,command.id)
            parent = consume(Ticket(ticket=command.ticket),"storage") if command.ticket is not None else None
            return storage_move.schedule(cat,command.scope,parent)

    @router.get("/photos/{photo_id}/thumbnail")
    def thumbnail(photo_id: int):
        return previews.thumbnail(cat, photo_id)

    @router.get("/photos/{photo_id}/original")
    def original(photo_id: int):
        return previews.original(cat, photo_id)

    @router.delete("/cache")
    def clear_cache():
        return previews.clear(cat)

    @router.post("/cache/limit")
    def set_limit(request: CacheLimit):
        return previews.set_limit(cat, request.mib)

    @router.post("/cache/location")
    def change_cache(request: Ticket):
        return previews.change_cache(cat, consume(request, "cache"))

    @router.post("/storage/backup")
    def create_backup():
        return backup(cat)

    @router.post("/storage/relocate")
    def move(request: Ticket):
        return relocate(cat, consume(request, "relocate"))

    @router.post("/people/manage")
    def people_management(request: ManagementRequest | ReviewRequest):
        if isinstance(request,ReviewRequest):
            return review_action(cat,request)
        return manage(cat,request)

    @router.get("/people")
    def groups(page: int = Query(1,ge=1), show_all: bool = False, review: bool = False):
        return cat.matching.page(page,show_all,review)

    @router.post("/people/match")
    def match():
        return cat.matching.start()

    @router.post("/people/minimum/{minimum}")
    def minimum_photos(minimum: int):
        return cat.matching.minimum(minimum)

    @router.get("/people/faces/{face_id}")
    def portrait(face_id: int):
        return cat.matching.preview(face_id)

    @router.post("/people/review/{candidate_id}/{decision}")
    def decide(candidate_id: int, decision: Literal["same","different","skip"]):
        return cat.matching.decide(candidate_id,decision)

    return router
