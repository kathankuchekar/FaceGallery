"""Ordered Review and People saves in the catalogue's existing metadata store."""
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3

from .correction_history import history

KEY = "review_saves_v1"
LIMIT = 128


def read(db):
    row = db.execute("SELECT value FROM app_metadata WHERE key=?", (KEY,)).fetchone()
    return json.loads(row[0]) if row else {"pending": [], "failed": [], "done": []}


def write(db, state):
    db.execute("INSERT OR REPLACE INTO app_metadata(key,value) VALUES(?,?)",
               (KEY, json.dumps(state, separators=(",", ":"))))


class ReviewSaves:
    def __init__(self, cat):
        self.cat = cat
        self.worker = ThreadPoolExecutor(1, thread_name_prefix="review")
        self.blocked = False
        with cat.db() as db:
            if read(db)["pending"]:
                self.worker.submit(self.drain)

    def close(self):
        self.worker.shutdown(wait=True)

    def request(self, db, req):
        state = read(db)
        if req.op == "save_status":
            return dict(pending=state["pending"], failed=state["failed"],
                        blocked=self.blocked, history=history(db))
        if self.cat.stopping.is_set():
            raise ValueError("The app is closing. Reopen FaceGallery.")
        if req.op == "resume_saves":
            self.worker.submit(self.drain)
            return {"resumed": True}
        if not req.token or len(req.token) > 64:
            raise ValueError("Invalid save request.")
        if req.op == "dismiss_save":
            state["failed"] = [j for j in state["failed"] if j["token"] != req.token]
            write(db, state)
            return {"dismissed": True}
        if req.edit:
            if req.ids or req.decision or req.target:
                raise ValueError("Submit one edit at a time.")
            if req.edit.op == "merge" and (len(set(req.edit.people)) < 2 or req.edit.target not in req.edit.people):
                raise ValueError("Choose at least two people and a surviving ID.")
            if req.edit.op == "rename" and req.edit.people:
                raise ValueError("Rename one person at a time.")
            job = dict(token=req.token, edit=req.edit.model_dump())
        elif not req.ids or len(set(req.ids)) != len(req.ids) or not req.target or not req.decision:
            raise ValueError("Select current suggestions and a review action.")
        else:
            job = dict(token=req.token, ids=req.ids, decision=req.decision,
                       target=req.target, skipped=req.skipped)
        if req.token in state["done"] or any(j["token"] == req.token for j in state["pending"]):
            return {"accepted": True}
        if any(set(req.ids).intersection(j.get("ids", [])) for j in state["pending"]):
            raise ValueError("These suggestions are already saving.")
        failed = [j for j in state["failed"] if j["token"] != req.token]
        if len(state["pending"]) + len(failed) >= LIMIT:
            raise ValueError("Finish the pending saves before adding more.")
        state["failed"] = failed
        state["pending"].append(job)
        write(db, state)
        # cat.db holds the catalogue lock through commit. The worker only sees
        # committed entries, including after a restart during a save.
        if len(state["pending"]) == 1 or self.blocked:
            self.worker.submit(self.drain)
        return {"accepted": True}

    def drain(self):
        from .recognition import ReviewRequest, bulk
        from .person_management import PersonEdit, apply_person_edit

        try:
            while True:
                with self.cat.db() as db:
                    state = read(db)
                    if not state["pending"]:
                        self.blocked = False
                        return
                    job = state["pending"].pop(0)
                    try:
                        if "edit" in job:
                            apply_person_edit(db, PersonEdit.model_validate(job["edit"]))
                        else:
                            bulk(db, ReviewRequest(op="bulk", **job))
                    except ValueError as error:
                        # Drop the entire edit, including its undo triggers.
                        db.rollback()
                        state["failed"].append(dict(job, error=str(error)))
                    else:
                        state["done"] = (state["done"] + [job["token"]])[-LIMIT:]
                        if job.get("decision") == "same" or job.get("edit", {}).get("op") == "merge":
                            self.cat.matching.recheck = True
                    # A successful edit, undo history and receipt commit together.
                    write(db, state)
        except (OSError, sqlite3.Error):
            # The pending intent survives disk errors. Retry only on request.
            self.blocked = True
