import httpx
import pytest

from app import catalogue, detection_service
from app.corrections import prior_faces, reconcile
from app.person_management import ManagementRequest, manage
from app.service import create_app
from app.storage import initialize, Layout
from test_catalogue import cat, reopened, scanned
from test_matching import seed, match, vector


def call(cat, op="overview", **args):
    return manage(cat, ManagementRequest(op=op, **args))


def undo(cat):
    call(cat, "undo", target=call(cat)["history"][0]["id"])


def pair(cat, tmp_path):
    a, b = vector(0), vector(1)
    seed(cat, tmp_path/"one", {"shared.png":[a,b], "a.png":[a]})
    seed(cat, tmp_path/"two", {"b.png":[b]})
    match(cat)
    return [g["id"] for g in call(cat)["groups"]]


def test_shared_merge_restart(cat, tmp_path):
    ids = pair(cat, tmp_path)
    assert call(cat, "summary", people=ids) == dict(photos=3, shared=1, faces=4, sources=2)
    assert call(cat, "album", people=ids, mode="any")["total"] == 3
    assert [p["name"] for p in call(cat, "album", people=ids)["items"]] == ["shared.png"]
    for pid in ids:
        call(cat, "rename", target=pid, name="  Ren\u0065\u0301  ")
    before = call(cat)
    assert [g["name"] for g in before["groups"]] == ["René"]*2
    call(cat, "merge", people=ids, target=ids[1], name="One")
    assert call(cat, "album", people=[ids[1]])["total"] == 3
    cat.close()
    with reopened(cat) as again:
        group, = call(again)["groups"]
        assert group["id"] == ids[1] and group["name"] == "One"
        with pytest.raises(ValueError):
            call(again, "undo", target=before["history"][0]["id"])
        undo(again)
        assert call(again) == before
        assert not again.matching.start()["running"]
        with again.db() as db:
            assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_face_edits(cat, tmp_path):
    a,b = pair(cat, tmp_path)
    before = call(cat)
    faces = call(cat,"faces",mode="group",target=a)["items"]
    face = [faces[-1]["id"]]
    call(cat,"cover",target=a,faces=face)
    assert call(cat)["groups"][0]["cover"] == face[0]
    new = call(cat,"split",people=[a],faces=face)["person"]
    assert len(call(cat)["groups"]) == 3
    call(cat,"move",people=[new],faces=face,target=b)
    call(cat,"remove",people=[b],faces=face)
    assert call(cat,"faces",mode="unassigned")["total"] == 1
    call(cat,"ignore",faces=face)
    assert call(cat,"faces",mode="ignored")["total"] == 1
    assert call(cat,"faces",mode="unassigned")["total"] == 0
    assert cat.matching.preview(face[0]).startswith("data:image")
    call(cat,"restore",faces=face)
    assert call(cat,"faces",mode="unassigned")["total"] == 1
    assert not cat.matching.start()["running"]
    for _ in range(6):
        undo(cat)
    assert call(cat) == before


def test_detach_merge_reconnect(cat, tmp_path):
    a,b = pair(cat, tmp_path)
    with cat.db() as db:
        src = db.execute("SELECT id FROM source_folders WHERE path=?", (str(tmp_path/"two"),)).fetchone()[0]
    cat.remove(src)
    assert call(cat, "summary", people=[a,b])["photos"] == 2
    call(cat, "merge", people=[a,b], target=a)
    scanned(cat, tmp_path/"two")
    assert call(cat, "album", people=[a])["total"] == 3
    assert not cat.matching.start()["running"]
    undo(cat)
    assert [g["count"] for g in call(cat)["groups"]] == [2,2]


def test_stale_rollback(cat,tmp_path):
    a,b = pair(cat,tmp_path)
    before = call(cat)
    with pytest.raises(ValueError):
        call(cat,"split",people=[a],faces=[before["groups"][1]["cover"]])
    assert call(cat) == before
    call(cat,"merge",people=[a,b],target=b)
    with cat.db() as db:
        db.execute("UPDATE faces SET confirmed=0 WHERE id=(SELECT min(id) FROM faces)")
    with pytest.raises(ValueError,match="protect"):
        undo(cat)
    assert len(call(cat)["groups"]) == 1
    with cat.db() as db:
        assert db.execute("SELECT count(*) FROM faces WHERE person_id=?",(b,)).fetchone()[0] == 4


@pytest.mark.parametrize("decision",["same","different","skip"])
def test_review_undo(cat,tmp_path,decision):
    seed(cat,tmp_path/"one",{f"{i}.png":[vector(0)] for i in range(3)})
    match(cat)
    seed(cat,tmp_path/"two",{"new.png":[vector(0,.46)]})
    match(cat)
    row, = cat.matching.page(1,False,True)["items"]
    cat.matching.decide(row["id"],decision)
    undo(cat)
    assert cat.matching.page(1,False,True)["items"] == [row]


@pytest.mark.parametrize("shift",[0,20])
@pytest.mark.parametrize("op",["rename","cover"])
def test_redetection(cat,tmp_path,shift,op):
    seed(cat,tmp_path/"one",{"a.png":[vector(0)]})
    match(cat)
    group, = call(cat)["groups"]
    if op == "cover":
        call(cat,"cover",faces=[group["cover"]],target=group["id"])
    else:
        call(cat,"rename",target=group["id"],name="Named")
    with cat.db() as db:
        photo = db.execute("SELECT photo_id FROM faces").fetchone()[0]
        prior = prior_faces(db,photo)
        db.execute("UPDATE detection_runs SET active=0")
        run = db.execute("""INSERT INTO detection_runs(photo_id,size,mtime_ns,version,manifest,
            width,height,face_count,duration_ms) SELECT photo_id,size,mtime_ns,version,manifest,
            width,height,face_count,duration_ms FROM detection_runs""").lastrowid
        fid = db.execute("""INSERT INTO faces(photo_id,x,y,width,height,confidence,detector_id,run_id,landmarks)
            VALUES(?,?,0,45,60,.95,'test',?,'[]')""",(photo,shift,run)).lastrowid
        reconcile(db,prior,run)
        if shift:
            assert db.execute("SELECT state FROM face_rules WHERE face_id=?",(fid,)).fetchone()[0]=="uncertain"
        else:
            if op == "cover":
                assert db.execute("SELECT cover FROM person_options").fetchone()[0]==fid
            assert db.execute("SELECT person_id FROM faces WHERE id=?",(fid,)).fetchone()[0]==group["id"]


def test_upgrade_v4(tmp_path,monkeypatch):
    install,config=tmp_path/"install",tmp_path/"config"
    install.mkdir()
    initialize(Layout.proposed(tmp_path/"data",tmp_path/"cache"),install,config)
    with monkeypatch.context() as legacy:
        legacy.setattr(catalogue,"V5","")
        legacy.setattr(catalogue,"V6","")
        legacy.setattr(catalogue,"V7","")
        old=catalogue.Catalogue(install,config)
        seed(old,tmp_path/"source",{"a.png":[vector(0)]})
        with old.db() as db:
            db.execute("INSERT INTO persons VALUES(77,'Confirmed',1)")
            db.execute("UPDATE faces SET person_id=77, confirmed=1")
        old.close()
    with reopened(old) as current:
        assert current.photos(1,10)["schema"]==4
        assert "Backup saved" in detection_service.upgrade(current)["message"]
        assert call(current)["groups"][0]["id"]==77
        assert not current.matching.start()["running"]


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend",["asyncio"])
async def test_manage_http(cat,tmp_path,anyio_backend):
    a,b=pair(cat,tmp_path)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app("xyz",cat)),base_url="http://localhost") as api:
        url="/people/manage"
        assert (await api.post(url,json={"op":"overview"})).status_code==401
        api.headers["Authorization"]="Bearer xyz"
        assert (await api.post(url,json={"op":"overview","path":"x"})).status_code==422
        assert (await api.post(url,json={"op":"rename","target":a,"name":"Test"})).status_code==200
        assert (await api.post(url,json={"op":"overview"})).json()["groups"][0]["name"]=="Test"
