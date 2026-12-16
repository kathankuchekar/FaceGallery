import hashlib
import base64
import io
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
import threading
from contextlib import closing, contextmanager
from pathlib import Path

import httpx
import pytest
from PIL import Image

from app import catalogue as scanner
from app import previews
from app import catalogue_storage as storage
from app.catalogue import Catalogue
from app.service import create_app
from app.storage import Layout, initialize


@pytest.fixture
def cat(tmp_path):
    install, config = tmp_path / "install", tmp_path / "config"
    install.mkdir()
    initialize(Layout.proposed(tmp_path/"state", tmp_path/"assets"), install, config)
    catalogue = Catalogue(install, config)
    yield catalogue
    catalogue.close()


def image(path, size=(17, 13)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "seagreen").save(path)
    return path


def scanned(cat, path):
    source = cat.register(path)["source_id"]
    idle(cat)
    return source


def idle(cat):
    cat.workers.submit(lambda: None).result(timeout=10)


def test_unified_catalogue_and_read_only_removal(cat, tmp_path):
    parent = tmp_path / "family"
    child = parent / "events"
    originals = [image(parent / "portrait.png"), image(child / "Été.jpg"), image(tmp_path / "college" / "group.webp")]
    before = {p: (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest()) for p in originals}
    first = scanned(cat, parent)
    second = scanned(cat, child)
    scanned(cat, originals[2].parent)
    assert cat.register(parent)["source_id"] == first
    assert len(cat.sources()) == 3
    assert cat.photos(1, 2)["total"] == 3
    assert len(cat.photos(2, 2)["items"]) == 1
    assert cat.sources()[1]["changed"] == 0
    cat.rescan(first)
    idle(cat)
    assert cat.sources()[0]["changed"] == 0
    cat.remove(first)
    assert cat.photos(1, 50)["total"] == 2
    cat.remove(second)
    assert [p["name"] for p in cat.photos(1, 50)["items"]] == ["group.webp"]
    assert all(p.exists() and (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest()) == stamp
               for p, stamp in before.items())


def test_rescan_changed_missing_and_disconnected(cat, tmp_path):
    source = tmp_path / "drive"
    photo = image(source / "a.png")
    source_id = scanned(cat, source)
    original_id = cat.photos(1,10)["items"][0]["id"]
    with cat.db() as db:
        db.execute("INSERT INTO persons(id,name,is_user_named) VALUES(7,'Confirmed',1)")
        db.execute("INSERT INTO faces(photo_id,person_id,x,y,width,height,confidence,detector_id) VALUES(?,7,0,0,1,1,1,'fixture')",(original_id,))
    photo = photo.rename(source / "renamed.png")
    cat.rescan(source_id)
    idle(cat)
    assert cat.photos(1,10)["items"][0]["id"] == original_id
    image(photo, (31,23))
    cat.rescan(source_id)
    idle(cat)
    assert cat.photos(1,10)["items"][0]["width"] == 31
    unplugged = source.rename(tmp_path / "offline")
    cat.rescan(source_id)
    idle(cat)
    assert cat.sources()[0]["scan_status"] == "offline"
    assert not cat.photos(1,10)["items"][0]["available"]
    unplugged.rename(source)
    cat.rescan(source_id)
    idle(cat)
    assert cat.photos(1,10)["items"][0]["available"]
    photo.unlink()
    cat.rescan(source_id)
    idle(cat)
    assert not cat.photos(1,10)["items"][0]["available"]
    with cat.db() as db:
        assert db.execute("SELECT person_id FROM faces WHERE photo_id=?", (original_id,)).fetchone()[0] == 7


def test_partial_scan_and_removal_in_flight(cat, tmp_path, monkeypatch):
    root = tmp_path/"originals"
    image(root/"a.png")
    image(root/"b.png")
    source = scanned(cat, root)
    def partial(*_):
        yield root/"a.png"
        raise PermissionError()
    monkeypatch.setattr(scanner, "files", partial)
    cat.rescan(source)
    idle(cat)
    assert cat.sources()[0]["scan_status"] == "incomplete"
    assert all(p["available"] for p in cat.photos(1,10)["items"])
    started, resume = threading.Event(), threading.Event()
    def delayed(*_):
        started.set()
        assert resume.wait(5)
        yield root/"a.png"
    monkeypatch.setattr(scanner, "files", delayed)
    cat.rescan(source)
    assert started.wait(5)
    cat.remove(source)
    resume.set()
    idle(cat)
    assert cat.sources() == [] and cat.photos(1,10)["total"] == 0


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_api_auth_picker_ticket_and_pagination(cat, tmp_path, anyio_backend):
    root = image(tmp_path/"test"/"one.jpg").parent
    transport = httpx.ASGITransport(app=create_app("test-session", cat))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as api:
        for route in ("/photos","/sources","/storage"):
            assert (await api.get(route)).status_code == 401
        api.headers["Authorization"] = "Bearer test-session"
        assert (await api.post("/sources",json={"path":str(root)})).status_code == 422
        ticket = (await api.post("/selections",json={"path":str(root),"purpose":"source"})).json()
        assert (await api.post("/sources",json=ticket)).status_code == 200
        assert (await api.post("/sources",json=ticket)).status_code == 400
        idle(cat)
        assert (await api.get("/photos?limit=0")).status_code == 422
        assert (await api.get("/photos")).json()["items"][0]["name"] == "one.jpg"
        assert (await api.post("/sources/999/rescan")).status_code == 404


def test_managed_directories_excluded_and_interrupted_job_recoverable(cat, tmp_path):
    image(cat.layout.cache/"private-preview.png")
    image(tmp_path/"originals"/"original.png")
    source = scanned(cat, tmp_path)
    assert [p["name"] for p in cat.photos(1,10)["items"]] == ["original.png"]
    with pytest.raises(ValueError, match="outside application storage"):
        cat.register(cat.layout.cache)
    with cat.db() as db:
        db.execute("UPDATE source_folders SET scan_status='scanning' WHERE id=?", (source,))
        db.execute("INSERT INTO indexing_jobs(source_id,status) VALUES(?,'scanning')", (source,))
    cat.close()
    with reopened(cat) as again:
        assert again.sources()[0]["scan_status"] == "interrupted"
        again.rescan(source)
        idle(again)
        assert again.sources()[0]["scan_status"] == "complete"


def test_missing_database_never_silently_replaced(cat):
    database = cat.layout.data / "catalogue.sqlite"
    cat.close()
    database.rename(database.with_suffix(".hidden"))
    with pytest.raises(sqlite3.OperationalError):
        Catalogue(cat.install,cat.config)
    assert not database.exists()


def test_move_low_space_never_touches_source(cat, tmp_path, monkeypatch):
    destination = tmp_path/"destination"
    destination.mkdir()
    old = cat.layout.data
    monkeypatch.setattr(storage, "free_bytes", lambda p: 1)
    with pytest.raises(ValueError, match="space"):
        storage.relocate(cat,destination)
    assert cat.layout.data == old
    assert list(destination.iterdir()) == []


def test_verified_backup_move_and_restart(cat, tmp_path):
    src = image(tmp_path/"originals"/"a.png").parent
    scanned(cat, src)
    old = cat.layout.data
    backup = old / "backups" / storage.backup(cat)["name"]
    with closing(sqlite3.connect(backup)) as db:
        assert db.execute("SELECT count(*) FROM photos").fetchone()[0] == 1
    dest = tmp_path/"destination"
    dest.mkdir()
    new = Path(storage.relocate(cat, dest)["data"])
    assert old.is_dir() and (new/"backups"/backup.name).read_bytes() == backup.read_bytes()
    assert json.loads((cat.config/"bootstrap.json").read_text())["data"] == str(new)
    assert cat.photos(1,10)["total"] == 1
    cat.close()
    with reopened(cat) as again:
        assert again.layout.data == new
        assert again.photos(1,10)["total"] == 1
        assert old in again.excluded()
        assert any(row["path"] == str(new) for row in storage.usage(again))


@contextmanager
def reopened(previous):
    current = Catalogue(previous.install, previous.config)
    try:
        yield current
    finally:
        current.close()


@pytest.mark.parametrize("failure",["copy","integrity"])
def test_move_failure_preserves_original_and_recovers(cat, tmp_path, monkeypatch, failure):
    old = cat.layout.data
    destination = tmp_path/"destination"
    destination.mkdir()
    def fail(*_):
        raise OSError("simulated interruption")
    with monkeypatch.context() as patch:
        if failure == "copy":
            patch.setattr(storage.shutil,"copy2",fail)
        else:
            patch.setattr(storage,"verify",fail)
        with pytest.raises(OSError):
            storage.relocate(cat,destination)
    assert cat.layout.data == old
    assert json.loads((cat.config/"bootstrap.json").read_text())["data"] == str(old)
    cat.close()
    with reopened(cat) as again:
        assert again.layout.data == old
        assert not (cat.config/"migration.json").exists()
        storage.relocate(again,destination)
        assert again.layout.data != old


def test_restart_after_pointer_cutover_keeps_new_writes(cat, tmp_path):
    old = cat.layout.data
    destination = tmp_path / "destination"
    destination.mkdir()
    new = Path(storage.relocate(cat, destination)["data"])
    scanned(cat, image(tmp_path/"photos"/"after-cutover.png").parent)
    # Recreate the journal state seen after cutover but before journal cleanup.
    storage.write_json(cat.config/"migration.json", {"id": cat.catalogue_id, "old":str(old), "new":str(new)})
    cat.close()
    with reopened(cat) as again:
        assert again.layout.data == new
        assert again.photos(1,10)["items"][0]["name"] == "after-cutover.png"
        assert not (again.config/"migration.json").exists()


def test_thumbnail_orientation_hit_change_and_clear(cat, tmp_path, monkeypatch):
    path = tmp_path / "Été" / "旅行.jpg"
    path.parent.mkdir()
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (800, 400), "red").save(path, exif=exif)
    source = scanned(cat, path.parent)
    photo = cat.photos(1, 10)["items"][0]["id"]
    assert previews.original(cat, photo)["path"] == str(path)
    url = previews.thumbnail(cat, photo)
    with Image.open(io.BytesIO(base64.b64decode(url.split(",")[1]))) as jpeg:
        assert jpeg.size == (192, 384)
    with monkeypatch.context() as patch:
        patch.setattr(previews, "render", lambda _: pytest.fail("preview was decoded twice"))
        assert previews.thumbnail(cat, photo) == url
    image(path, (540, 540))
    with pytest.raises(ValueError):
        previews.thumbnail(cat, photo)
    cat.rescan(source)
    idle(cat)
    assert previews.thumbnail(cat, photo) != url
    with cat.db() as db:
        db.execute("INSERT INTO persons(id,name,is_user_named) VALUES(5,'Saved',1)")
        db.execute("""INSERT INTO faces(photo_id,person_id,x,y,width,height,confidence,detector_id,embedding)
                    VALUES(?,5,0,0,1,1,1,'test',?)""", (photo,b"fixture"))
    before = path.read_bytes()
    extra = cat.layout.cache/"keep.txt"
    extra.write_text("unrelated")
    with ThreadPoolExecutor(3) as pool:
        tasks = [pool.submit(previews.thumbnail,cat,photo), pool.submit(previews.clear,cat)]
        for task in tasks:
            task.result(timeout=10)
    previews.clear(cat)
    with previews.cache_db(cat) as db:
        assert db.execute("SELECT count(*) FROM previews").fetchone()[0] == 0
    assert extra.read_text() == "unrelated" and before == path.read_bytes()
    assert cat.sources()[0]["id"] == source
    with cat.db() as db:
        assert tuple(db.execute("SELECT name,embedding FROM persons JOIN faces ON persons.id=faces.person_id").fetchone()) == ("Saved", b"fixture")


def test_original_access_revoked_and_outside_root(cat, tmp_path):
    file = image(tmp_path/"photos"/"a.png")
    outside = image(tmp_path/"private"/"b.png")
    source = scanned(cat, file.parent)
    photo = cat.photos(1,10)["items"][0]["id"]
    previews.thumbnail(cat, photo)
    with pytest.raises(ValueError):
        previews.original(cat, 999)
    with cat.db() as db:
        db.execute("UPDATE photos SET path=?,identity=? WHERE id=?", (str(outside),scanner.identity(outside.stat()),photo))
    with pytest.raises(ValueError):
        previews.original(cat,photo)
    with cat.db() as db:
        db.execute("UPDATE photos SET path=?,identity=? WHERE id=?", (str(file),scanner.identity(file.stat()),photo))
    offline = file.parent.rename(tmp_path/"offline")
    with pytest.raises(ValueError):
        previews.thumbnail(cat,photo)
    offline.rename(file.parent)
    cat.remove(source)
    with pytest.raises(ValueError):
        previews.original(cat,photo)


def test_cache_switch_limit_and_restart(cat, tmp_path):
    old = cat.layout
    dest = tmp_path/"chosen"
    dest.mkdir()
    root = image(tmp_path/"source"/"photo.png").parent
    scanned(cat,root)
    with pytest.raises(ValueError):
        previews.change_cache(cat, root)
    with pytest.raises(ValueError):
        previews.change_cache(cat, old.data)
    previews.change_cache(cat, dest)
    with previews.cache_db(cat) as db:
        db.executemany("INSERT INTO previews VALUES(?,?,?)", [(str(i), bytes(600000), i) for i in range(3)])
    previews.set_limit(cat, 1)
    with previews.cache_db(cat) as db:
        assert db.execute("SELECT key FROM previews").fetchall() == [("2",)]
    cat.close()
    with reopened(cat) as again:
        assert again.layout.cache.parent == dest
        assert again.layout.profile == old.profile and again.layout.scratch == old.scratch
        assert previews.limit(again) == 1 and old.cache in again.excluded()
        assert previews.thumbnail(again,1).startswith("data:image/jpeg;base64,")


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_preview_api(cat,tmp_path,anyio_backend):
    scanned(cat,image(tmp_path/"source"/"image.png").parent)
    transport = httpx.ASGITransport(app=create_app("test-session",cat))
    async with httpx.AsyncClient(transport=transport,base_url="http://localhost") as api:
        assert (await api.get("/photos/1/original")).status_code == 401
        assert (await api.delete("/cache")).status_code == 401
        api.headers["Authorization"]="Bearer test-session"
        assert (await api.get("/photos/1/thumbnail")).json().startswith("data:image/jpeg;base64,")
        assert (await api.post("/cache/limit",json={"mib":0})).status_code == 422
        assert (await api.post("/cache/limit",json={"mib":32})).status_code == 200
        assert (await api.get("/storage")).json()["limit"] == 32
        assert (await api.delete("/cache")).status_code == 200
