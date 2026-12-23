"""Resolve live source memberships and maintain a bounded, disposable JPEG cache."""

import base64
import io
import json
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps

from .catalogue import identity, linked
from .storage import MIB, MIN_FREE, check_volume, free_bytes, write_json


def original(cat, photo_id):
    with cat.db() as db:
        rows = db.execute("""
            SELECT p.path,p.identity,p.size,p.mtime_ns,s.path AS root,s.identity AS folder,s.recursive
            FROM photos p JOIN photo_sources m ON p.id=m.photo_id
            JOIN source_folders s ON s.id=m.source_id
            WHERE p.id=? AND s.enabled AND m.available AND p.status='indexed'
        """, (photo_id,)).fetchall()
        for row in rows:
            path, root = Path(row["path"]), Path(row["root"])
            if path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
                continue
            if not path.is_relative_to(root) or (not row["recursive"] and path.parent != root):
                continue
            try:
                if path.resolve(strict=True) != path or root.resolve(strict=True) != root:
                    continue
                if any(path.is_relative_to(p) for p in cat.excluded()):
                    continue
                info = path.stat()
                if not path.is_file() or linked(path.lstat()) or identity(root.stat()) != row["folder"]:
                    continue
                if (identity(info), info.st_size, info.st_mtime_ns) != (row["identity"], row["size"], row["mtime_ns"]):
                    continue
                return {"path": str(path), "root": str(root), "recursive": bool(row["recursive"]),
                        "revision": f"{photo_id}:{info.st_mtime_ns}:{info.st_size}:384:v1"}
            except (OSError, RuntimeError):
                continue
    raise ValueError("Original unavailable. Reconnect the drive or rescan the folder.")


def settings(cat):
    return json.loads((cat.layout.data / "settings.json").read_text("utf-8"))


def limit(cat):
    return settings(cat).get("cache_mib", 512)


@contextmanager
def cache_db(cat):
    root = cat.layout.cache
    path = root / f"previews-{cat.catalogue_id}.sqlite"
    if root.resolve(strict=True) != root or linked(root.lstat()) or path.is_symlink():
        raise ValueError("Cache directory changed. Choose a new location.")
    if path.exists() and (linked(path.lstat()) or path.stat().st_nlink != 1):
        raise ValueError("Unsafe preview database.")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA auto_vacuum=FULL")
        db.execute("CREATE TABLE IF NOT EXISTS previews (key TEXT PRIMARY KEY, jpeg BLOB NOT NULL, used INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS totals (id INTEGER PRIMARY KEY, bytes INTEGER NOT NULL)")
        db.execute("INSERT OR IGNORE INTO totals VALUES (1,0)")
        if db.execute("SELECT changes()").fetchone()[0]:
            db.execute("UPDATE totals SET bytes=(SELECT coalesce(sum(length(jpeg)),0) FROM previews)")
        db.execute("CREATE TRIGGER IF NOT EXISTS added AFTER INSERT ON previews BEGIN UPDATE totals SET bytes=bytes+length(new.jpeg); END")
        db.execute("CREATE TRIGGER IF NOT EXISTS removed AFTER DELETE ON previews BEGIN UPDATE totals SET bytes=bytes-length(old.jpeg); END")
        db.execute("CREATE INDEX IF NOT EXISTS eviction ON previews(used)")
        yield db


def trim(db, budget):
    used = db.execute("SELECT bytes FROM totals WHERE id=1").fetchone()[0]
    if used > budget:
        while used > budget:
            entries = db.execute("SELECT key,length(jpeg) FROM previews ORDER BY used,rowid LIMIT 64").fetchall()
            if not entries:
                break
            for key, size in entries:
                db.execute("DELETE FROM previews WHERE key=?", (key,))
                used -= size
                if used <= budget:
                    break


def render(path, edge=384):
    try:
        with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as image:
            image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
            preview = ImageOps.exif_transpose(image).convert("RGB")
            output = io.BytesIO()
            preview.save(output, "JPEG", quality=84)
            return output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError("Unable to decode this image.") from exc


def thumbnail(cat, photo_id):
    return cached_preview(cat, photo_id, "", render)


def cached_preview(cat, photo_id, suffix, renderer, validate=None):
    # Striped locks coalesce duplicate requests without an unbounded lock map.
    with cat.preview_keys[hash((photo_id, suffix)) % len(cat.preview_keys)], cat.preview_slots:
        return _preview(cat, photo_id, suffix, renderer, validate)


def _preview(cat, photo_id, suffix, renderer, validate):
    with cat.lock:
        generation = cat.preview_generation
        layout = cat.layout
        if validate:
            validate()
        file = original(cat, photo_id)
        key = file["revision"] + suffix
        with cache_db(cat) as db:
            hit = db.execute("SELECT jpeg,used FROM previews WHERE key=?", (key,)).fetchone()
            if hit and (hit[1] or 0) < time.time_ns() - 60_000_000_000:
                db.execute("UPDATE previews SET used=? WHERE key=?", (time.time_ns(), key))
    if hit:
        jpeg = hit[0]
    else:
        jpeg = renderer(file["path"])
        with cat.lock:
            if cat.layout != layout or original(cat, photo_id) != file:
                raise ValueError("Photo or storage changed. Refresh the gallery.")
            if validate:
                validate()
            if generation == cat.preview_generation:
                if free_bytes(layout.cache) < MIN_FREE + len(jpeg):
                    raise ValueError("Insufficient cache space. Free space and retry.")
                with cache_db(cat) as db:
                    db.execute("INSERT INTO previews VALUES(?,?,?)", (key, jpeg, time.time_ns()))
                    trim(db, limit(cat) * MIB)
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")


def clear(cat):
    with cat.lock, cache_db(cat) as db:
        cat.preview_generation += 1
        db.execute("DELETE FROM previews")
    return {"message": "Preview cache cleared."}


def set_limit(cat, mib):
    with cat.lock:
        with cache_db(cat) as db:
            trim(db, mib * MIB)
        write_json(cat.layout.data / "settings.json", {**settings(cat), "cache_mib": mib})
    return {"message": "Cache limit saved."}


def change_cache(cat, parent):
    with cat.lock:
        parent = parent.resolve(strict=True)
        if not parent.is_dir() or any(parent.is_relative_to(p) for p in cat.excluded()):
            raise ValueError("Choose a folder outside application storage.")
        if any(parent.is_relative_to(Path(row["path"])) for row in cat.sources()):
            raise ValueError("Choose a folder outside registered photo sources.")
        check_volume(parent)
        new = parent / f"Face Photo Manager Cache-{uuid4().hex[:12]}"
        layout = replace(cat.layout, cache=new)
        layout.validate(cat.install, cat.config)
        new.mkdir()
        previous = cat.previous_caches | {cat.layout.cache}
        updated = {**settings(cat), "cache": str(new), "scratch": str(layout.scratch),
                   "profile": str(layout.profile), "previous_caches": sorted(map(str, previous))}
        write_json(layout.data / "settings.json", updated)
        cat.previous_caches = previous
        cat.layout = layout
    return {"message": "Cache location changed. Previews will rebuild as you browse."}
