import json
import os
import sqlite3
import stat
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path

from filelock import FileLock
from PIL import Image

from .storage import restore, free_bytes, MIN_FREE
from .detector import VERSION

V7 = Path(__file__).with_name("schema_v7.sql").read_text("utf-8")
V6 = Path(__file__).with_name("schema_v6.sql").read_text("utf-8")
V2 = Path(__file__).with_name("schema_v2.sql").read_text("utf-8")
V5 = Path(__file__).with_name("schema_v5.sql").read_text("utf-8")
V4 = Path(__file__).with_name("schema_v4.sql").read_text("utf-8")
V3 = Path(__file__).with_name("schema_v3.sql").read_text("utf-8")


def identity(info):
    return f"{info.st_dev}:{info.st_ino}"


def key(path):
    return os.path.normcase(str(path))


def linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def files(root, excluded, recursive):
    pending = [root]
    while pending:
        directory = pending.pop()
        if directory.resolve(strict=True) != directory or linked(directory.lstat()):
            raise OSError("Directory changed during scan")
        with os.scandir(directory) as entries:
            for entry in entries:
                path = Path(entry.path)
                if path in excluded or linked(entry.stat(follow_symlinks=False)):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if recursive:
                        pending.append(path)
                elif path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} and entry.is_file(follow_symlinks=False):
                    yield path


def metadata(path):
    try:
        with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as image:
            return (*image.size, image.format, "indexed")
    except (ValueError, OSError, Image.DecompressionBombError):
        return None, None, None, "unreadable"


class Catalogue:
    def __init__(self, install, config):
        self.install, self.config = install, config
        self.lock = threading.RLock()
        self.preview_slots = threading.BoundedSemaphore(2)
        self.preview_keys = [threading.Lock() for _ in range(64)]
        self.preview_generation = 0
        self.read_cache = {}
        self.stopping = threading.Event()
        self.owner = FileLock(str(config / "catalogue.lock"), timeout=0)
        self.owner.acquire()
        try:
            self.layout = restore(install, config)
            self.catalogue_id = json.loads((config / "bootstrap.json").read_text("utf-8"))["id"]
            settings_file = self.layout.data / "settings.json"
            settings = json.loads(settings_file.read_text("utf-8"))
            self.retired = {Path(r['path']) for r in settings.get('retired_storage', [])}
            self.previous_caches = {Path(p) for p in settings.get("previous_caches", [])}
            with self.db(initialize=not settings.get("catalogue_initialized")) as db:
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    db.executescript(Path(__file__).with_name("schema.sql").read_text("utf-8") + "\n" + V2 + "\n" + V3 + "\n" + V4 + "\n" + V5 + "\n" + V6 + "\n" + V7)
                    db.execute("INSERT INTO app_metadata VALUES ('catalogue_id',?)", (self.catalogue_id,))
                elif version not in (1, 2, 3, 4, 5, 6, 7):
                    raise ValueError("Unsupported catalogue version")
                # Order the virtual grid directly from an index, including deep pages.
                db.execute("CREATE INDEX IF NOT EXISTS photos_gallery ON photos(name COLLATE NOCASE,id)")
                identity_row = db.execute("SELECT value FROM app_metadata WHERE key='catalogue_id'").fetchone()
                if not identity_row or identity_row[0] != self.catalogue_id:
                    raise ValueError("Unexpected catalogue identity")
                db.execute("UPDATE indexing_jobs SET status='interrupted' WHERE status IN ('queued','scanning')")
                db.execute("UPDATE source_folders SET scan_status='interrupted' WHERE scan_status IN ('queued','scanning')")
            if not settings.get("catalogue_initialized"):
                from .storage import write_json
                write_json(settings_file, {**settings, "catalogue_initialized": True})
            self.recover_migration()
            from .detection_service import DetectionService
            self.detection = DetectionService(self)
            from .people import Matching
            self.matching = Matching(self)
            from .indexing import Indexer
            self.indexer = Indexer(self)
            self.workers = ThreadPoolExecutor(1, thread_name_prefix="catalogue")
            from .review_saves import ReviewSaves
            self.review_saves = ReviewSaves(self)
        except BaseException:
            self.owner.release()
            raise

    def close(self):
        self.stopping.set()
        self.review_saves.close()
        self.indexer.close()
        self.detection.worker.shutdown(wait=True, cancel_futures=True)
        self.workers.shutdown(wait=True)
        self.owner.release()

    @contextmanager
    def db(self, initialize=False):
        with self.lock:
            uri = (self.layout.data / "catalogue.sqlite").as_uri()
            with closing(sqlite3.connect(uri + ("?mode=rwc" if initialize else "?mode=rw"), uri=True)) as db, db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys=ON")
                try:
                    yield db
                finally:
                    if db.total_changes:
                        self.read_cache.clear()

    def recover_migration(self):
        from .storage import write_json

        journal = self.config / "migration.json"
        pointer_file = self.config / "bootstrap.json"
        pointer = json.loads(pointer_file.read_text("utf-8"))
        inactive = set(pointer.get("inactive_data", []))
        if journal.exists():
            move = json.loads(journal.read_text("utf-8"))
            if move["id"] != self.catalogue_id or pointer["data"] not in (move["old"], move["new"]):
                raise ValueError("Migration journal does not match the active catalogue.")
            inactive.add(move["new"] if pointer["data"] == move["old"] else move["old"])
            write_json(pointer_file, {**pointer, "inactive_data": sorted(inactive)})
            journal.unlink()
        self.inactive = {Path(p) for p in inactive}

    def excluded(self):
        return self.inactive | self.retired | self.previous_caches | {p.resolve() for p in (self.install, self.config, self.layout.data, self.layout.cache,
                                      self.layout.scratch, self.layout.profile)}

    def register(self, path):
        root = path.resolve(strict=True)
        with self.lock:
            if not root.is_dir() or any(root.is_relative_to(p) for p in self.excluded()):
                raise ValueError("Select an original photo folder outside application storage.")
            folder_id = identity(root.stat())
            with self.db() as db:
                row = db.execute("SELECT id,path_key,identity FROM source_folders WHERE path_key=? OR identity=?",
                                 (key(root), folder_id)).fetchone()
                if row:
                    if row["identity"] != folder_id:
                        raise ValueError("A different directory now occupies this location.")
                    if row["path_key"] == key(root):
                        return {"source_id": row["id"], "job_id": self.last_job(db, row["id"])}
                    source = row["id"]
                    db.execute("UPDATE indexing_jobs SET status='cancelled' WHERE source_id=? AND status IN ('queued','scanning')",(source,))
                    db.execute("UPDATE source_folders SET path=?,path_key=?,display_name=? WHERE id=?",
                               (str(root),key(root),root.name or str(root),source))
                else:
                    source = db.execute("INSERT INTO source_folders(path,path_key,display_name,identity) VALUES(?,?,?,?)",
                                        (str(root), key(root), root.name or str(root), folder_id)).lastrowid
            return self.rescan(source, manual=False)

    @staticmethod
    def last_job(db, source):
        return db.execute("SELECT max(id) FROM indexing_jobs WHERE source_id=?", (source,)).fetchone()[0]

    def rescan(self, source, manual=True):
        with self.lock:
            with self.db() as db:
                if not db.execute("SELECT id FROM source_folders WHERE id=?", (source,)).fetchone():
                    raise KeyError(source)
                active = db.execute("SELECT id FROM indexing_jobs WHERE source_id=? AND status IN ('queued','scanning')",
                                    (source,)).fetchone()
                modern = db.execute("PRAGMA user_version").fetchone()[0]>=6
                if active:
                    if manual and modern:
                        db.execute("UPDATE indexing_jobs SET manual=1 WHERE id=?", (active[0],))
                    return {"source_id": source, "job_id": active[0]}
                if modern:
                    previous = self.last_job(db,source)
                    if previous:
                        db.execute("DELETE FROM pending_photos WHERE job=?", (previous,))
                job = db.execute("INSERT INTO indexing_jobs(source_id,status) VALUES(?,'queued')", (source,)).lastrowid
                if modern:
                    db.execute("UPDATE indexing_jobs SET manual=? WHERE id=?", (int(manual),job))
                db.execute("UPDATE source_folders SET scan_status='queued' WHERE id=?", (source,))
            self.workers.submit(self.scan, source, job)
        return {"source_id": source, "job_id": job}

    def remove(self, source):
        with self.db() as db:
            db.execute("UPDATE indexing_jobs SET status='cancelled' WHERE source_id=? AND status IN ('queued','scanning')", (source,))
            if db.execute("PRAGMA user_version").fetchone()[0]>=6:
                db.execute("DELETE FROM pending_photos WHERE job IN (SELECT id FROM indexing_jobs WHERE source_id=?)",(source,))
            if not db.execute("DELETE FROM source_folders WHERE id=?", (source,)).rowcount:
                raise KeyError(source)

    def scanning(self,db,source,job):
        return self.last_job(db,source)==job and db.execute(
            "SELECT 1 FROM indexing_jobs WHERE id=? AND status IN ('queued','scanning')",(job,)).fetchone()

    def scan(self, source, job):
        with self.db() as db:
            row = db.execute("SELECT * FROM source_folders WHERE id=?", (source,)).fetchone()
            if not row or not self.scanning(db,source,job):
                return
            db.execute("UPDATE indexing_jobs SET status='scanning' WHERE id=?", (job,))
            db.execute("UPDATE source_folders SET scan_status='scanning' WHERE id=?", (source,))
        root = Path(row["path"])
        status, available = "complete", True
        try:
            if identity(root.stat()) != row["identity"]:
                raise FileNotFoundError()
            from itertools import islice
            paths = iter(files(root, self.excluded(), row["recursive"]))
            while batch := list(islice(paths, 24)):
                if self.stopping.is_set():
                    status = "interrupted"
                    break
                with self.db() as db:
                    if not self.scanning(db,source,job):
                        return
                    if free_bytes(self.layout.data)<MIN_FREE:
                        status="paused"
                        break
                    for path in batch:
                        if path.resolve(strict=True) != path or linked(path.lstat()):
                            raise OSError("Path changed")
                        self.record(db, path, source, job)
            if identity(root.stat()) != row["identity"]:
                raise FileNotFoundError()
        except (OSError, ValueError, sqlite3.Error):
            try:
                available = identity(root.stat()) == row["identity"]
            except OSError:
                available = False
            status = "incomplete" if available else "offline"
        with self.db() as db:
            if not self.scanning(db,source,job):
                return
            if status == "complete":
                db.execute("UPDATE photo_sources SET available=0 WHERE source_id=? AND last_seen_scan_id<>?", (source, job))
                db.execute("UPDATE source_folders SET last_scanned_at=CURRENT_TIMESTAMP WHERE id=?", (source,))
            db.execute("UPDATE source_folders SET scan_status=?,available=? WHERE id=?", (status, available, source))
            db.execute("UPDATE indexing_jobs SET status=?,finished_at=CURRENT_TIMESTAMP WHERE id=?", (status, job))
            if status=="paused" and db.execute("PRAGMA user_version").fetchone()[0]>=6:
                db.execute("UPDATE indexing_jobs SET reason='Free space on the data drive and resume.' WHERE id=?",(job,))

    @staticmethod
    def record(db, path, source, job):
        info = path.stat()
        fid = identity(info)
        row = db.execute("SELECT * FROM photos WHERE path_key=?", (key(path),)).fetchone()
        if row and row["identity"] != fid:
            db.execute("UPDATE photos SET path_key=NULL WHERE id=?", (row["id"],))
            # The previous file keeps its ID and corrections as an inactive historical record.
            db.execute("DELETE FROM photo_sources WHERE photo_id=?", (row["id"],))
            row = None
        if not row:
            matches = db.execute("SELECT * FROM photos WHERE identity=? AND size=? AND mtime_ns=? AND path_key IS NOT NULL",
                                 (fid, info.st_size, info.st_mtime_ns)).fetchall()
            if len(matches) == 1 and info.st_nlink == 1:
                old = Path(matches[0]["path"])
                registered = db.execute("""SELECT s.path,s.recursive FROM source_folders s
                    JOIN photo_sources m ON s.id=m.source_id WHERE m.photo_id=?""", (matches[0]["id"],))
                authorized = any(old.parent == Path(s["path"]) or
                                 (s["recursive"] and old.is_relative_to(Path(s["path"]))) for s in registered)
                try:
                    if authorized and old.resolve() == old:
                        old.stat()
                except FileNotFoundError:
                    row = matches[0]
                    db.execute("UPDATE photos SET path=?,path_key=?,name=? WHERE id=?", (str(path), key(path), path.name, row["id"]))
                    for membership in db.execute("""SELECT s.id,s.path,s.recursive FROM photo_sources m
                            JOIN source_folders s ON s.id=m.source_id WHERE m.photo_id=?""", (row["id"],)).fetchall():
                        registered = Path(membership["path"])
                        if not path.is_relative_to(registered) or (not membership["recursive"] and path.parent != registered):
                            db.execute("DELETE FROM photo_sources WHERE source_id=? AND photo_id=?", (membership["id"],row["id"]))
        changed = not row or (row["size"], row["mtime_ns"]) != (info.st_size, info.st_mtime_ns)
        if changed or row["status"]=="unreadable":
            values = (info.st_size, info.st_mtime_ns, *metadata(path))
            if row:
                db.execute("UPDATE photos SET size=?,mtime_ns=?,width=?,height=?,format=?,status=? WHERE id=?", (*values, row["id"]))
            else:
                photo = db.execute("INSERT INTO photos(path,path_key,name,identity,size,mtime_ns,width,height,format,status) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                   (str(path),key(path),path.name,fid,*values)).lastrowid
        if row:
            photo = row["id"]
        db.execute("INSERT INTO photo_sources VALUES(?,?,?,1) ON CONFLICT(source_id,photo_id) DO UPDATE SET last_seen_scan_id=excluded.last_seen_scan_id,available=1",
                   (source, photo, job))
        db.execute("UPDATE indexing_jobs SET processed=processed+1,changed=changed+? WHERE id=?", (int(changed), job))

    def sources(self):
        with self.db() as db:
            rows = [dict(r) for r in db.execute("""SELECT s.*,j.processed,j.changed FROM source_folders s
                LEFT JOIN indexing_jobs j ON j.id=(SELECT max(id) FROM indexing_jobs WHERE source_id=s.id)
                ORDER BY s.id""")]
            for row in rows:
                try:
                    online = identity(Path(row["path"]).stat()) == row["identity"]
                except OSError:
                    online = False
                if bool(row["available"]) != online:
                    db.execute("UPDATE source_folders SET available=? WHERE id=?", (online,row["id"]))
                row["available"] = online
                if not online:
                    row["scan_status"] = "offline"
            return rows

    def photos(self, page, limit, person=None, *, people=None, match_all=True):
        with self.db() as db:
            schema = db.execute("PRAGMA user_version").fetchone()[0]
            count = "NULL" if schema == 1 else """(SELECT face_count FROM detection_runs d
                WHERE d.photo_id=p.id AND d.active=1 AND d.version=:version
                AND d.mtime_ns=p.mtime_ns AND d.size=p.size)"""
            visible = "FROM photos p WHERE EXISTS(SELECT 1 FROM photo_sources WHERE photo_id=p.id)"
            params = {"version": VERSION, "limit": limit, "offset": (page-1)*limit, "person": person}
            if person is not None or people:
                ids = sorted(set(people or [person]))
                from .people import ACTIVE, PARAMS, require_schema
                require_schema(db)
                params.update(PARAMS)
                params.update(ids=json.dumps(ids), needed=len(ids) if match_all else 1)
                visible += """ AND p.id IN (SELECT photo_id FROM (""" + ACTIVE + """)
                    WHERE person_id IN (SELECT value FROM json_each(:ids))
                    GROUP BY photo_id HAVING count(DISTINCT person_id)>=:needed)"""
            if person is None and not people:
                if "total" not in self.read_cache:
                    self.read_cache["total"] = db.execute("SELECT count(*) " + visible,params).fetchone()[0]
                total = self.read_cache["total"]
            else:
                total = db.execute("SELECT count(*) " + visible,params).fetchone()[0]
            rows = db.execute(f"""SELECT id,name,size,mtime_ns,CAST(mtime_ns AS TEXT) AS revision,width,height,format,status,
                {count} AS face_count,
                EXISTS(SELECT 1 FROM photo_sources m JOIN source_folders s ON s.id=m.source_id
                       WHERE m.photo_id=p.id AND m.available AND s.available) AS available """
                + visible + " ORDER BY name COLLATE NOCASE,id LIMIT :limit OFFSET :offset",
                params)
            return {"items": [dict(r) for r in rows], "total": total, "page": page,
                    "schema": schema, "needs_upgrade": schema < 7}
