"""One CPU worker. Only completed runs enter the persistent catalogue."""
import base64
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import previews
from .catalogue import V2, V3, V4, V5, V6, V7
from .embedding_service import Embeddings, states
from .catalogue_storage import backup, verify
from .detector import Detector, MANIFEST, RETRY, VERSION, prepare


def upgrade(cat):
    with cat.lock, cat.db() as db:
        schema = db.execute("PRAGMA user_version").fetchone()[0]
        if schema == 7:
            return {"message": "Already enabled."}
        if schema not in (1,2,3,4,5,6) or cat.detection.pending or cat.matching.running:
            raise ValueError("Finish pending work before upgrading.")
        saved = backup(cat)
        # executescript commits any prior transaction. Begin inside the script
        # so a verification exception rolls back every schema change.
        db.executescript("BEGIN IMMEDIATE;\n" + "\n".join((V2,V3,V4,V5,V6,V7)[schema-1:]))
        verify(db, cat.catalogue_id)
        return {"message": "Smart review enabled. Backup saved as " + saved["name"]}


def inspection(cat, photo_id):
    file = previews.original(cat, photo_id)
    jpeg = previews.render(file["path"], 1600)
    if previews.original(cat, photo_id) != file:
        raise ValueError("Photo changed. Reopen the inspector.")
    return {"revision": file["revision"], "image": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")}


class DetectionService:
    def __init__(self, cat):
        self.cat = cat
        self.worker = ThreadPoolExecutor(1, thread_name_prefix="yunet")
        self.detector = None
        self.pending = {}
        self.embeddings = Embeddings(cat)
        self.errors = {}

    def release_idle(self):
        # Serialized with inference and alignment previews by the same worker.
        self.detector=None
        self.embeddings.engine=None

    def result(self, photo_id, force=False, start=False, embed_run=None, job=None):
        with self.cat.lock, self.cat.db() as db:
            file = previews.original(self.cat, photo_id)
            schema = db.execute("PRAGMA user_version").fetchone()[0]
            if schema == 1:
                raise ValueError("Enable face detection in Library first.")
            run = db.execute("""SELECT d.id,d.width,d.height,d.duration_ms FROM detection_runs d
                JOIN photos p ON d.photo_id=p.id WHERE p.id=? AND d.active=1 AND d.version=?
                AND d.size=p.size AND d.mtime_ns=p.mtime_ns""", (photo_id, VERSION)).fetchone()
            key = file["revision"]
            status = states(db,run["id"]) if schema >= 3 and run else {}
            if embed_run is not None and (schema < 3 or not run or run["id"] != embed_run):
                raise ValueError("Upgrade or reopen the current detection before generating embeddings.")
            retry = embed_run is not None and any(v != "ready" for v in status.values())
            if key not in self.pending and ((start and (force or not run)) or retry):
                if len(self.pending) >= 8:
                    raise ValueError("Detection queue full. Retry when a photo finishes.")
                self.pending[key] = "embed" if retry else "detect"
                self.errors.pop(key, None)
                self.worker.submit(self._process, photo_id, file, schema, embed_run, job)
            faces = []
            if run:
                for row in db.execute("""SELECT id,x,y,width,height,confidence,landmarks FROM faces
                                      WHERE run_id=? ORDER BY id""", (run["id"],)):
                    state = status.get(row["id"], "detected")
                    if self.embeddings.processing == row["id"] and state != "ready":
                        state = "processing"
                    faces.append({**row, "landmarks": json.loads(row["landmarks"]), "state": state})
            return {"revision": key, "pending": key in self.pending, "error": self.errors.get(key),
                    "stage": self.pending.get(key), "embedding_enabled": schema >= 3,
                    "run": dict(run) if run else None, "faces": faces}

    def _process(self, photo_id, file, schema, embed_run, job=None):
        error = None
        try:
            if embed_run is not None:
                self.embeddings.generate(photo_id,file,embed_run,job=job)
                return
            if previews.original(self.cat, photo_id) != file:
                raise ValueError("Photo changed. Rescan the folder.")
            if self.detector is None:
                self.detector = Detector()
            started = time.perf_counter()
            image, _, _ = prepare(Path(file["path"]), None)
            width, height, faces = self.detector.detect(image)
            elapsed = round((time.perf_counter() - started) * 1000)
            with self.cat.db() as db:
                if self.cat.stopping.is_set() or previews.original(self.cat, photo_id) != file:
                    raise ValueError("Photo changed during detection. Rescan the folder.")
                if job and not self.cat.indexer.active(db,*job):
                    return
                if schema >= 5:
                    from .corrections import prior_faces, reconcile
                    prior = prior_faces(db, photo_id)
                # Archive previous runs, including any linked manual assignments.
                db.execute("UPDATE detection_runs SET active=0 WHERE photo_id=? AND active=1", (photo_id,))
                run = db.execute("""INSERT INTO detection_runs(
                    photo_id,size,mtime_ns,version,manifest,width,height,face_count,duration_ms)
                    SELECT id,size,mtime_ns,?,?,?,?,?,? FROM photos WHERE id=?""",
                    (VERSION, json.dumps({**MANIFEST, "empty_result_retry": RETRY}),
                     width, height, len(faces), elapsed, photo_id)).lastrowid
                db.executemany("""INSERT INTO faces(photo_id,x,y,width,height,confidence,detector_id,
                    preprocess_version,run_id,landmarks) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    [(photo_id, x, y, w, h, score, MANIFEST["sha256"], VERSION, run, json.dumps(points))
                     for x, y, w, h, score, points in faces])
                if schema >= 5 and prior:
                    reconcile(db, prior, run)
            if schema >= 3 and faces:
                with self.cat.lock:
                    self.pending[file["revision"]] = "embed"
                self.embeddings.generate(photo_id,file,run,image,job=job)
        except ValueError as exc:
            error = str(exc)
        except (ImportError, AttributeError):
            error = "Check the OpenCV and NumPy installation."
        except Exception:
            error = "Face processing failed. Check the image, model installation and available disk space."
        finally:
            with self.cat.lock:
                self.pending.pop(file["revision"], None)
                if error:
                    if len(self.errors) >= 128:
                        self.errors.pop(next(iter(self.errors)))
                    self.errors[file["revision"]] = error
