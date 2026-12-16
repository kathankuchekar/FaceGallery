"""Per-face commits on the catalogue's single vision worker."""
import base64
from pathlib import Path

from . import previews, embedder, detector


def states(db, run):
    rows = db.execute("""SELECT f.id,
        CASE WHEN e.embedding IS NOT NULL THEN 'ready'
             WHEN e.failure IS NOT NULL THEN 'failed'
             WHEN EXISTS(SELECT 1 FROM face_embeddings old WHERE old.face_id=f.id)
                THEN 'outdated' ELSE 'pending' END AS state
        FROM faces f LEFT JOIN face_embeddings e ON e.face_id=f.id
        AND e.model_id=? AND e.model_version=? AND e.preprocess_version=?
        WHERE f.run_id=?""", (*embedder.VERSION, run))
    return {row["id"]: row["state"] for row in rows}


class Embeddings:
    def __init__(self, cat):
        self.cat = cat
        self.engine = None
        self.processing = None

    def recognizer(self):
        if self.engine is None:
            self.engine = embedder.Embedder()
        return self.engine

    def validate(self, db, photo_id, file, run):
        if self.cat.stopping.is_set() or previews.original(self.cat,photo_id) != file:
            raise ValueError("Photo changed during alignment. Rescan the folder.")
        current = db.execute("""SELECT d.width,d.height FROM detection_runs d
            JOIN photos p ON p.id=d.photo_id WHERE d.id=? AND d.active=1 AND p.id=?
            AND d.version=? AND p.size=d.size AND p.mtime_ns=d.mtime_ns""",
            (run,photo_id,detector.VERSION)).fetchone()
        if not current:
            raise ValueError("Face detection changed. Reopen the photo.")
        return tuple(current)

    def generate(self, photo_id, file, run, image=None, job=None):
        with self.cat.db() as db:
            size = self.validate(db,photo_id,file,run)
            measure = db.execute("PRAGMA user_version").fetchone()[0]>=7
            status = states(db,run)
            missing = [f for f in db.execute("SELECT * FROM faces WHERE run_id=? ORDER BY id",(run,))
                       if status[f["id"]] != "ready"]
        if not missing:
            return
        engine = self.recognizer()
        if image is None:
            image, _, _ = detector.prepare(Path(file["path"]), None)
        if image.shape[1::-1] != size:
            raise ValueError("Image dimensions changed. Detect faces again.")
        import cv2
        try:
            for face in missing:
                if self.cat.stopping.is_set():
                    return
                self.processing = face["id"]
                try:
                    data = engine.extract(image, face)
                    failure = None
                except (ValueError, TypeError, cv2.error):
                    data, failure = None, "invalid_alignment_or_feature"
                if measure:
                    from .person_profiles import image_quality
                    quality=image_quality(image,face)
                with self.cat.db() as db:
                    if job and not self.cat.indexer.active(db,*job):
                        return
                    self.validate(db,photo_id,file,run)
                    if measure:
                        db.execute("INSERT OR REPLACE INTO face_quality VALUES(?,?)",(face["id"],quality))
                    db.execute("""INSERT INTO face_embeddings
                        (face_id,model_id,model_version,preprocess_version,dimensions,dtype,embedding,failure)
                        VALUES(?,?,?,?,128,'<f4',?,?)
                        ON CONFLICT(face_id,model_id,model_version,preprocess_version)
                        DO UPDATE SET embedding=excluded.embedding,failure=excluded.failure,
                                      created_at=CURRENT_TIMESTAMP WHERE embedding IS NULL""",
                        (face["id"], *embedder.VERSION, data, failure))
        finally:
            self.processing = None

    def preview(self, photo_id, face_id):
        import cv2
        with self.cat.db() as db:
            if db.execute("PRAGMA user_version").fetchone()[0] < 3:
                raise ValueError("Enable face embeddings first.")
            file = previews.original(self.cat, photo_id)
            face = db.execute("SELECT * FROM faces WHERE id=? AND photo_id=?",(face_id,photo_id)).fetchone()
            if not face:
                raise ValueError("Face unavailable.")
            size = self.validate(db,photo_id,file,face["run_id"])
        image, w, h = detector.prepare(Path(file["path"]), None)
        if (w,h) != size:
            raise ValueError("Photo changed. Detect faces again.")
        try:
            aligned = self.recognizer().align(image,face)
            ok, png = cv2.imencode(".png",aligned)
        except (TypeError, cv2.error) as exc:
            raise ValueError("Cannot align this face.") from exc
        if not ok:
            raise ValueError("Cannot prepare alignment preview.")
        with self.cat.db() as db:
            self.validate(db,photo_id,file,face["run_id"])
        return "data:image/png;base64," + base64.b64encode(png).decode("ascii")
