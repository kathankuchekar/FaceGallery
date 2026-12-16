from pathlib import Path

import httpx
import pytest

from app import storage_move as move, previews
from app.catalogue_storage import backup, verify
from app.service import create_app
from app.storage import recommended_parent
from test_catalogue import cat, scanned, image, reopened
from test_matching import seed, vector, match


def populate(cat,tmp_path):
    seed(cat,tmp_path/"originals",{f"{i}.png":[vector(0)] for i in range(3)})
    person=match(cat)[0]["id"]
    with cat.db() as db:
        db.execute("UPDATE persons SET name='Saved',is_user_named=1 WHERE id=?",(person,))
    previews.thumbnail(cat,1)
    backup(cat)
    (cat.layout.profile/"EBWebView").mkdir()
    (cat.layout.profile/"EBWebView"/"Preferences").write_bytes(b"local profile")
    parent=tmp_path/"dest"
    parent.mkdir()
    return parent


def restart(cat):
    cat.close()
    move.apply_pending(cat.install,cat.config)


def test_all_and_cleanup(cat,tmp_path):
    dest=populate(cat,tmp_path)
    before=cat.layout
    move.schedule(cat,"all",dest)
    assert cat.layout==before
    assert move.info(cat)["pending"]["scope"]=="all"
    restart(cat)
    with reopened(cat) as new:
        assert new.layout==move.Layout.proposed(dest,dest)
        assert (new.layout.profile/"EBWebView"/"Preferences").read_bytes()==b"local profile"
        assert list(new.layout.data.glob("backups/*.sqlite"))
        assert list(new.layout.cache.glob("*.sqlite"))
        assert new.matching.page(1,False,False)["items"][0]["name"]=="Saved"
        assert not new.matching.start()["running"]
        previous=move.info(new)["retired"]
        assert len(previous)==4
        for item in previous:
            assert Path(item["path"]) in new.excluded()
            move.cleanup(new,item["id"])
            assert not Path(item["path"]).exists()
        assert move.info(new)["retired"]==[]
        assert new.photos(1,50)["total"]==3
        with new.db() as db:
            verify(db,new.catalogue_id)
            assert db.execute("SELECT count(*) FROM face_embeddings").fetchone()[0]==3
        assert (tmp_path/"originals"/"1.png").exists()


@pytest.mark.parametrize("scope",list(move.NAMES))
def test_individual(cat,tmp_path,scope):
    dest=populate(cat,tmp_path)
    old=cat.layout
    move.schedule(cat,scope,dest)
    restart(cat)
    with reopened(cat) as new:
        for key,name in move.NAMES.items():
            assert getattr(new.layout,key)==(dest/name if key==scope else getattr(old,key))
        assert len(move.info(new)["retired"])==1


@pytest.mark.parametrize("failure",["low_space","snapshot","pointer","source","occupied"])
def test_failure_preserves_current(cat,tmp_path,monkeypatch,failure):
    dest=populate(cat,tmp_path)
    old=cat.layout
    move.schedule(cat,"all",dest)
    if failure=="low_space":
        monkeypatch.setattr(move,"free_bytes",lambda path: 0)
    if failure=="snapshot":
        def fail(*_):
            raise ValueError("Verification failed")
        monkeypatch.setattr(move,"snapshot",fail)
    if failure=="pointer":
        original=move.write_json
        def fail_pointer(path,value):
            if path.name=="bootstrap.json":
                raise OSError("disk full")
            original(path,value)
        monkeypatch.setattr(move,"write_json",fail_pointer)
    if failure=="source":
        scanned(cat,dest)
    if failure=="occupied":
        (dest/"Data").mkdir()
        (dest/"Data"/"unowned").write_bytes(b"keep")
    restart(cat)
    with reopened(cat) as new:
        assert new.layout==old
        assert move.info(new)["notice"].startswith("Move stopped")
        assert not move.info(new)["retired"]
        assert new.photos(1,50)["total"]==3
        if failure=="occupied":
            assert (dest/"Data"/"unowned").read_bytes()==b"keep"


def test_changed_copy_protected(cat,tmp_path):
    dest=populate(cat,tmp_path)
    old=cat.layout
    move.schedule(cat,"all",dest)
    restart(cat)
    with reopened(cat) as new:
        item=next(r for r in move.info(new)["retired"] if r["scope"]=="data")
        keep=image(old.data/"new.png")
        with pytest.raises(ValueError,match="changed"):
            move.cleanup(new,item["id"])
        assert keep.exists() and (old.data/"catalogue.sqlite").exists()
        with pytest.raises(ValueError):
            move.cleanup(new,"untrusted")


def test_destination_safety_cancel_and_lock(cat,tmp_path):
    parent=populate(cat,tmp_path)
    for p in (tmp_path/"originals",cat.layout.data,cat.install):
        with pytest.raises(ValueError):
            move.schedule(cat,"all",p)
    move.schedule(cat,"all",parent)
    with pytest.raises(TimeoutError):
        move.apply_pending(cat.install,cat.config)
    move.cancel(cat)
    assert not move.info(cat)["pending"] and not list(parent.iterdir())


def test_interruption_after_pointer(cat,tmp_path):
    dest=populate(cat,tmp_path)
    move.schedule(cat,"all",dest)
    move.migrate(cat,move.read(cat.config/move.PENDING))
    restart(cat)
    with reopened(cat) as new:
        assert new.layout.data==dest/"Data"
        assert len(move.info(new)["retired"])==4


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend",["asyncio"])
async def test_storage_api(cat,tmp_path,anyio_backend,monkeypatch):
    monkeypatch.setenv("FPM_DEV_HOME",str(tmp_path))
    assert recommended_parent(cat.install,cat.config)==tmp_path/"local-data"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app("abc",cat)),base_url="http://localhost") as api:
        url="/storage/change"
        assert (await api.post(url,json={"op":"schedule"})).status_code==401
        api.headers["Authorization"]="Bearer abc"
        assert (await api.post(url,json={"op":"schedule","path":"C:/x"})).status_code==422
        ticket=(await api.post("/selections",json={"path":str(tmp_path),"purpose":"source"})).json()
        assert (await api.post(url,json={"op":"schedule",**ticket})).status_code==400
        assert (await api.post(url,json={"op":"schedule"})).status_code==200
        assert (await api.get("/storage")).json()["move"]["pending"]["scope"]=="all"
        assert (await api.post(url,json={"op":"cancel"})).status_code==200
