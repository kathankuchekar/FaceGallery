"""Restartable background indexing. SQLite owns the queue and completed stages."""
from pathlib import Path
import sqlite3
import threading
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from . import storage
from .catalogue import identity
from .folder_monitor import Monitor, on_battery
from .people import PARAMS, ACTIVE, GROUPS, minimum


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    automatic: bool = True
    startup: bool = True
    monitor: bool = True
    resume: bool = True
    battery: bool = False
    tray: bool = False
    mode: Literal["Eco","Balanced","Performance"] = "Balanced"


class Control(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    action: Literal["pause","resume","cancel","retry","check","settings"]
    job: int | None = Field(None,ge=1,le=2**53-1)
    settings: Preferences | None = None


LATEST = """SELECT s.id,s.path,s.identity,s.recursive,s.display_name,j.id AS job,
    j.status,j.phase,j.processed,j.changed,j.total,j.done,j.reason,j.manual
    FROM source_folders s LEFT JOIN indexing_jobs j ON j.id=(
    SELECT max(id) FROM indexing_jobs WHERE source_id=s.id) WHERE s.enabled ORDER BY s.id"""

# A completed zero-face run is a hit. Embeddings are independently versioned.
QUEUE = """INSERT OR IGNORE INTO pending_photos(job,photo)
    SELECT :job,p.id FROM photo_sources m JOIN photos p ON p.id=m.photo_id
    LEFT JOIN detection_runs d ON d.photo_id=p.id AND d.active AND d.version=:detector
      AND d.size=p.size AND d.mtime_ns=p.mtime_ns
    LEFT JOIN processing_errors err ON err.photo=p.id AND err.size=p.size AND err.stamp=p.mtime_ns
    WHERE m.source_id=:source AND m.available AND err.photo IS NULL AND
    (d.id IS NULL OR EXISTS(SELECT 1 FROM faces f WHERE f.run_id=d.id AND NOT EXISTS(
      SELECT 1 FROM face_embeddings e WHERE e.face_id=f.id AND e.model_id=:model AND
      e.model_version=:weights AND e.preprocess_version=:pipeline AND e.embedding IS NOT NULL)))"""

ERRORS = """ FROM processing_errors e JOIN photos p ON p.id=e.photo
    WHERE e.size=p.size AND e.stamp=p.mtime_ns AND EXISTS(
    SELECT 1 FROM photo_sources m WHERE m.photo_id=p.id AND m.available)"""


def preferences(db):
    value = db.execute("SELECT value FROM app_metadata WHERE key='indexing'").fetchone()[0]
    return Preferences.model_validate_json(value)


def available(db):
    return db.execute("PRAGMA user_version").fetchone()[0]>=6


def space_issue(layout):
    for label,path in (("data",layout.data),("temporary",layout.scratch),("cache",layout.cache)):
        try:
            if storage.free_bytes(path) >= storage.MIN_FREE:
                continue
        except OSError:
            pass
        return f"Check the {label} drive and free space. Processing will resume when available."
    return ""


class Indexer:
    def __init__(self,cat):
        self.cat = cat
        self.thread = None
        self.monitor = Monitor()
        self.boot = True
        self.next_poll = 0
        self.warning = ""
        self.sequence = 0
        self.selected = None
        self.last = 0
        self.started = {}
        self.match_due = set()
        self.cpu_mode = None
        self.stats_until = 0
        self.idle_since = time.monotonic()

    def start(self):
        self.thread = threading.Thread(target=self.run,name="indexing",daemon=True)
        self.thread.start()

    def close(self):
        if self.thread:
            self.thread.join()
        self.monitor.close()

    def active(self,db,source,job):
        return self.cat.last_job(db,source)==job and db.execute(
            "SELECT 1 FROM indexing_jobs WHERE id=? AND source_id=? AND status='complete' AND phase IN ('process','group')",
            (job,source)).fetchone() is not None

    def status(self):
        with self.cat.db() as db:
            if not available(db):
                return {"upgrade":True}
            jobs=[]
            for row in db.execute(LATEST):
                j=dict(row)
                j.pop("path")
                j.pop("identity")
                j["eta"]=None
                timer=self.started.get(row["job"])
                if timer:
                    start,count=timer
                    elapsed=time.monotonic()-start
                    delta=row["done"]-count
                    if delta>=10 and elapsed>=5 and row["phase"]=="process" and row["status"]=="complete":
                        j["eta"]=round(elapsed*(row["total"]-row["done"])/delta)
                jobs.append(j)
            errors=[dict(r) for r in db.execute("SELECT p.name,e.reason"+ERRORS+" ORDER BY p.id DESC LIMIT 50")]
            if time.monotonic()>=self.stats_until:
                sql="WITH active AS ("+ACTIVE+"), groups AS ("+GROUPS+""")
                    SELECT (SELECT count(DISTINCT photo_id) FROM photo_sources) AS photos,
                    (SELECT count(*) FROM active) AS faces,
                    (SELECT count(*) FROM groups WHERE visible) AS people,
                    (SELECT count(*) FROM match_candidates c JOIN active a ON c.embedding_id=a.eid
                      JOIN groups g ON c.person_id=g.id WHERE g.visible AND a.person_id IS NULL
                      AND a.state IS NULL AND c.decision IN ('pending','skip')) AS review"""
                self.stats=dict(db.execute(sql,dict(PARAMS,minimum=minimum(db))).fetchone())
                self.stats_until=time.monotonic()+5
            return dict(upgrade=False,jobs=jobs,settings=preferences(db).model_dump(),stats=self.stats,
                        errors=errors,failed=db.execute("SELECT count(*)"+ERRORS).fetchone()[0],
                        warning=self.warning,sequence=self.sequence,current=self.selected)

    def control(self,cmd):
        with self.cat.lock:
            with self.cat.db() as db:
                if not available(db):
                    raise ValueError("Upgrade the catalogue in Library first.")
                jobs=list(db.execute(LATEST))
                if cmd.action=="settings":
                    if cmd.settings is None:
                        raise ValueError("Missing indexing settings.")
                    db.execute("UPDATE app_metadata SET value=? WHERE key='indexing'",(cmd.settings.model_dump_json(),))
                    return {"saved":True}
                if cmd.action in ("check","retry"):
                    sources=[r["id"] for r in jobs if r["status"]!="paused"]
                    if cmd.action=="retry":
                        sources=[r["id"] for r in jobs if r["status"]!="paused" and db.execute(
                            """SELECT 1 FROM processing_errors e JOIN photo_sources m ON m.photo_id=e.photo
                            WHERE m.source_id=?""",(r["id"],)).fetchone()]
                        for source in sources:
                            db.execute("DELETE FROM processing_errors WHERE photo IN (SELECT photo_id FROM photo_sources WHERE source_id=?)",(source,))
                else:
                    row=next((r for r in jobs if r["job"]==cmd.job and cmd.job),None)
                    if not row:
                        raise ValueError("The job has changed. Refresh Indexing.")
                    job,source=row["job"],row["id"]
                    self.started.pop(job,None)
                    if row["status"]=="complete" and row["phase"]=="finished":
                        raise ValueError("Job already finished.")
                    if cmd.action=="resume":
                        if row["status"] not in ("paused","interrupted","offline","incomplete","cancelled"):
                            raise ValueError("This job is not paused.")
                        if row["status"]=="paused" and row["phase"] in ("process","group"):
                            db.execute("UPDATE indexing_jobs SET status='complete',manual=1,reason='' WHERE id=?",(job,))
                            db.execute("UPDATE source_folders SET scan_status='complete' WHERE id=?",(source,))
                            return {"resumed":True}
                        sources=[source]
                    else:
                        state="paused" if cmd.action=="pause" else "cancelled"
                        db.execute("UPDATE indexing_jobs SET status=?,reason='' WHERE id=?",(state,job))
                        db.execute("UPDATE source_folders SET scan_status=? WHERE id=?",(state,source))
                        if state=="cancelled":
                            db.execute("DELETE FROM pending_photos WHERE job=?",(job,))
                        return {"status":state}
            for source in sources:
                self.cat.rescan(source)
            return {"checked":len(sources)}

    def reconcile(self,rows,prefs):
        now=time.monotonic()
        due=set()
        if prefs.monitor:
            due=self.monitor.poll(rows,self.cat.excluded())
        else:
            self.monitor.close()
        for r in rows:
            source,job=r["id"],r["job"]
            if r["status"] in ("paused","cancelled","queued","scanning"):
                continue
            if self.boot and r["status"]=="complete" and r["phase"] in ("process","group"):
                if not prefs.resume:
                    self.control(Control(action="pause",job=job))
                elif prefs.startup:
                    self.monitor.due[source]=now
                continue
            if self.boot and r["status"]=="interrupted" and not prefs.resume:
                self.control(Control(action="pause",job=job))
                continue
            if r["status"]=="complete" and r["phase"]!="finished" and (prefs.automatic or r["manual"]):
                continue
            if source in due or (self.boot and (prefs.startup or r["status"]=="interrupted")):
                with self.cat.lock:
                    with self.cat.db() as db:
                        if self.cat.last_job(db,source)!=job:
                            continue
                        if job and db.execute("SELECT status FROM indexing_jobs WHERE id=?",(job,)).fetchone()[0]!=r["status"]:
                            continue
                    self.cat.rescan(source,manual=False)
                    self.monitor.due.pop(source,None)
        self.boot=False
        self.next_poll=now+2

    def run(self):
        while not self.cat.stopping.is_set():
            try:
                delay=self.step()
            except (OSError,sqlite3.Error,ValueError,KeyError,RuntimeError):
                self.warning="Indexing interrupted. Check drive availability and free space. Retrying."
                delay=5
            self.cat.stopping.wait(delay)

    def step(self):
        with self.cat.db() as db:
            if not available(db):
                return 1
            prefs=preferences(db)
            jobs=list(db.execute(LATEST))
        self.warning=space_issue(self.cat.layout)
        if prefs.battery and on_battery():
            self.warning="Paused on battery power."
        if self.warning:
            with self.cat.lock:
                self.started.clear()
            return 3
        if time.monotonic()>=self.next_poll:
            self.reconcile(jobs,prefs)
        live={r["job"] for r in jobs}
        self.match_due.intersection_update(live)
        for job in list(self.started):
            if job not in live:
                del self.started[job]
        ready=[r for r in jobs if r["status"]=="complete" and r["phase"]!="finished"
               and (prefs.automatic or r["manual"])]
        if not ready:
            if self.cat.matching.recheck and not self.cat.matching.running and not self.cat.detection.pending:
                from .recognition import automatic_pass
                automatic_pass(self.cat)
                self.sequence+=1
                self.stats_until=0
            if time.monotonic()-self.idle_since>300:
                vision=self.cat.detection
                with self.cat.lock:
                    if not vision.pending and not self.cat.matching.running:
                        vision.worker.submit(vision.release_idle)
                        self.idle_since=time.monotonic()
            self.selected=None
            return .8
        self.idle_since=time.monotonic()
        r=next((r for r in ready if r["id"]>self.last),ready[0])
        self.last=r["id"]
        self.selected=r["job"]
        if prefs.mode != self.cpu_mode:
            # Configure OpenCV on the serial vision worker between inference jobs.
            def threads():
                import cv2
                cv2.setNumThreads({"Eco":1,"Balanced":3,"Performance":6}[prefs.mode])
            self.cat.detection.worker.submit(threads).result()
            self.cpu_mode = prefs.mode
        self.process(r)
        return {"Eco":.6,"Balanced":.07,"Performance":.001}[prefs.mode]

    def process(self,row):
        source,job=row["id"],row["job"]
        cat=self.cat
        try:
            root=Path(row["path"])
            online=root.resolve(strict=True)==root and identity(root.stat())==row["identity"]
        except (OSError,RuntimeError):
            online=False
        with cat.db() as db:
            if cat.last_job(db,source)!=job or db.execute(
                "SELECT status FROM indexing_jobs WHERE id=?",(job,)).fetchone()[0]!="complete":
                return
            if not online:
                db.execute("UPDATE indexing_jobs SET status='offline' WHERE id=?",(job,))
                db.execute("UPDATE source_folders SET scan_status='offline',available=0 WHERE id=?",(source,))
                return
            if row["phase"]=="discover":
                db.execute(QUEUE,dict(PARAMS,source=source,job=job))
                db.execute("""UPDATE indexing_jobs SET phase='process',total=(
                    SELECT count(*) FROM pending_photos WHERE job=?) WHERE id=?""",(job,job))
                return
            self.started.setdefault(job,(time.monotonic(),row["done"]))
            item=db.execute("""SELECT p.id,p.status,p.size,p.mtime_ns FROM pending_photos q
                JOIN photos p ON p.id=q.photo WHERE q.job=? ORDER BY q.photo LIMIT 1""",(job,)).fetchone()
            if not item:
                db.execute("UPDATE indexing_jobs SET phase='group' WHERE id=?",(job,))
        if not item or job in self.match_due:
            if cat.matching.running or cat.detection.pending:
                return
            try:
                count=cat.detection.worker.submit(cat.matching.batch,source,job).result()
            except ValueError as exc:
                if "Catalogue changed" in str(exc):
                    return
                with cat.db() as db:
                    if self.active(db,source,job):
                        db.execute("UPDATE indexing_jobs SET status='paused',reason=? WHERE id=?",
                                   ("Matching failed. Check the catalogue and resume.",job))
                return
            self.match_due.discard(job)
            self.sequence+=1
            self.stats_until=0
            if not count and not item:
                with cat.db() as db:
                    if self.active(db,source,job):
                        db.execute("UPDATE indexing_jobs SET phase='finished',finished_at=CURRENT_TIMESTAMP WHERE id=?",(job,))
                        self.started.pop(job,None)
            return
        if cat.detection.pending or cat.matching.running:
            return
        reason=""
        try:
            if item["status"]!="indexed":
                raise ValueError("Unreadable image")
            with cat.lock:
                with cat.db() as db:
                    if not self.active(db,source,job):
                        return
                result=cat.detection.result(item["id"],start=True,job=(source,job))
                if result["run"] and any(f["state"]!="ready" for f in result["faces"]):
                    result=cat.detection.result(item["id"],embed_run=result["run"]["id"],job=(source,job))
            if result["pending"]:
                cat.detection.worker.submit(lambda:None).result()
                result=cat.detection.result(item["id"])
            if result["error"] or not result["run"]:
                reason=result["error"] or "Detection incomplete"
            elif any(f["state"]!="ready" for f in result["faces"]):
                reason="Could not align one or more faces."
        except ValueError:
            reason="Image unavailable or unreadable. Check the original and retry."
        if cat.stopping.is_set():
            return
        with cat.db() as db:
            if not self.active(db,source,job):
                return
            if reason:
                if any(word in reason.lower() for word in ("disk","model missing","installation")) or space_issue(cat.layout):
                    db.execute("UPDATE indexing_jobs SET status='paused',reason=? WHERE id=?",
                               ("Check disk space and model installation, then resume.",job))
                    return
                if reason.startswith("Image unavailable") and item["status"]=="indexed":
                    # A disconnected root must not mark every queued image as corrupt.
                    try:
                        if identity(root.stat())!=row["identity"]:
                            return
                    except OSError:
                        return
                db.execute("INSERT OR REPLACE INTO processing_errors VALUES(?,?,?,?)",
                           (item["id"],item["size"],item["mtime_ns"],reason))
            else:
                db.execute("DELETE FROM processing_errors WHERE photo=?",(item["id"],))
            db.execute("DELETE FROM pending_photos WHERE job=? AND photo=?",(job,item["id"]))
            db.execute("UPDATE indexing_jobs SET done=done+1 WHERE id=?",(job,))
        if (row["done"]+1)%24==0:
            self.match_due.add(job)
