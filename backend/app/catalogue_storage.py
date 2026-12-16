import hashlib
import json
import os
import shutil
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from .catalogue import linked
from .storage import MIN_FREE, check_volume, free_bytes, write_json


def regular_files(root):
    def fail(error):
        raise error

    for directory, dirs, names in os.walk(root, onerror=fail):
        for name in [*dirs, *names]:
            path = Path(directory) / name
            if linked(path.lstat()):
                raise ValueError("Storage contains a linked path. Relocation stopped.")
        for name in names:
            path = Path(directory) / name
            if not path.is_file():
                raise ValueError("Unexpected item in persistent storage.")
            yield path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def db_digest(db):
    result = hashlib.sha256()
    for statement in db.iterdump():
        result.update(statement.encode("utf-8"))
        result.update(b"\n")
    return result.digest()


def verify(db, catalogue_id):
    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Database integrity verification failed.")
    if db.execute("PRAGMA user_version").fetchone()[0] not in (1, 2, 3, 4, 5, 6, 7) or db.execute(
            "SELECT value FROM app_metadata WHERE key='catalogue_id'").fetchone()[0] != catalogue_id:
        raise ValueError("Database identity or version mismatch.")


def snapshot(cat, target):
    with cat.db() as source, closing(sqlite3.connect(target)) as dest:
        source.backup(dest)
        verify(dest, cat.catalogue_id)
        if source.execute("PRAGMA user_version").fetchone()[0] != dest.execute("PRAGMA user_version").fetchone()[0]:
            raise ValueError("Copied schema version differs.")
        if db_digest(source) != db_digest(dest):
            raise ValueError("Copied catalogue records differ.")


def backup(cat):
    with cat.lock:
        directory = cat.layout.data / "backups"
        if directory.resolve() != directory or not directory.is_dir():
            raise ValueError("Backup location unavailable.")
        if free_bytes(directory) < (cat.layout.data / "catalogue.sqlite").stat().st_size + MIN_FREE:
            raise ValueError("Insufficient space for backup.")
        target = directory / f"catalogue-{uuid4().hex}.sqlite"
        partial = target.with_suffix(".partial")
        try:
            snapshot(cat, partial)
            partial.rename(target)
        finally:
            partial.unlink(missing_ok=True)
        return {"name": target.name}


def relocate(cat, parent):
    parent = parent.resolve(strict=True)
    with cat.lock:
        cat.recover_migration()
        if not parent.is_dir() or any(parent.is_relative_to(p) for p in cat.excluded()):
            raise ValueError("Choose a destination outside application storage.")
        if any(parent.is_relative_to(Path(s["path"])) for s in cat.sources()):
            raise ValueError("Choose a destination outside original photo folders.")
        check_volume(parent)
        target = parent / f"Face Photo Manager Data-{uuid4().hex[:12]}"
        proposed = replace(cat.layout, data=target)
        proposed.validate(cat.install, cat.config)
        old = cat.layout.data
        inventory = list(regular_files(old))
        if free_bytes(parent) < sum(p.stat().st_size for p in inventory) + MIN_FREE:
            raise ValueError("Insufficient space for data relocation.")
        pointer_file = cat.config / "bootstrap.json"
        pointer = json.loads(pointer_file.read_text("utf-8"))
        if pointer["id"] != cat.catalogue_id or Path(pointer["data"]) != old:
            raise ValueError("Storage selection changed. Restart before moving data.")
        journal = cat.config / "migration.json"
        write_json(journal, {"old": str(old), "new": str(target), "id": cat.catalogue_id})
        cat.inactive.add(target)
        target.mkdir()
        for directory, dirs, _ in os.walk(old):
            for name in dirs:
                (target / (Path(directory)/name).relative_to(old)).mkdir()
        for path in inventory:
            relative = path.relative_to(old)
            if relative.as_posix() in {"catalogue.sqlite", "catalogue.sqlite-wal", "catalogue.sqlite-shm", "catalogue.sqlite-journal"}:
                continue
            dest = target / relative
            shutil.copy2(path, dest)
            if digest(path) != digest(dest):
                raise ValueError("Persistent file checksum mismatch.")
        snapshot(cat, target / "catalogue.sqlite")
        with closing(sqlite3.connect(target / "catalogue.sqlite")) as reopened:
            verify(reopened, cat.catalogue_id)
        inactive = (cat.inactive - {target}) | {old}
        write_json(pointer_file, {**pointer, "data": str(target), "inactive_data": sorted(str(p) for p in inactive)})
        cat.layout = proposed
        cat.inactive = inactive
        journal.unlink(missing_ok=True)
        return {"data": str(target)}


def usage(cat):
    with cat.lock:
        rows = []
        locations = {"Installation": cat.install, "Persistent data": cat.layout.data,
                     "Image cache": cat.layout.cache, "Scratch": cat.layout.scratch,
                     "WebView2": cat.layout.profile}
        for label, root in locations.items():
            try:
                size = sum(p.stat().st_size for p in regular_files(root))
            except (OSError, ValueError):
                size = None
            rows.append({"name": label, "path": str(root), "bytes": size, "free": free_bytes(root)})
        with cat.db() as db:
            sources = db.execute("""SELECT s.path, COALESCE(SUM(p.size),0) AS indexed_bytes
                FROM source_folders s LEFT JOIN photo_sources m ON m.source_id=s.id
                LEFT JOIN photos p ON p.id=m.photo_id GROUP BY s.id""")
            for source in sources:
                path = Path(source["path"])
                try:
                    free = shutil.disk_usage(path).free
                except OSError:
                    free = None
                rows.append({"name": "Source (indexed files)", "path": str(path), "bytes": source["indexed_bytes"], "free": free})
        return rows
