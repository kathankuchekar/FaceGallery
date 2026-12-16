from unittest.mock import Mock

import httpx
import numpy as np
import pytest

from app import catalogue, detection_service, embedder, detector, previews
from app.clustering import Sample, assign, normalized
from app.service import create_app
from app.storage import initialize, Layout
from test_catalogue import cat, image, scanned, reopened


def vector(index, similarity=1.0):
    v = np.zeros(128, dtype="<f4")
    v[index] = similarity
    v[index+10] = np.sqrt(1-similarity**2)
    return v


def seed(cat,folder,files):
    for name in files:
        image(folder/name,(200,200))
    src = scanned(cat,folder)
    with cat.db() as db:
        for name,faces in files.items():
            photo = db.execute("SELECT * FROM photos WHERE path=?",(str(folder/name),)).fetchone()
            run = db.execute("""INSERT INTO detection_runs(photo_id,size,mtime_ns,version,manifest,
                width,height,face_count,duration_ms) VALUES (?,?,?,?,'{}',200,200,?,1)""",
                (photo["id"],photo["size"],photo["mtime_ns"],detector.VERSION,len(faces))).lastrowid
            for i,v in enumerate(faces):
                face = db.execute("""INSERT INTO faces(photo_id,x,y,width,height,confidence,detector_id,run_id,landmarks)
                    VALUES(?,?,0,45,60,.95,'test',?,'[]')""",(photo["id"],i*60,run)).lastrowid
                db.execute("""INSERT INTO face_embeddings(face_id,model_id,model_version,preprocess_version,
                    dimensions,dtype,embedding) VALUES(?,?,?,?,128,'<f4',?)""",(face,*embedder.VERSION,v.tobytes()))
    return src


def match(cat):
    assert cat.matching.start()["running"]
    cat.detection.worker.submit(lambda:None).result(timeout=30)
    assert "Checked" in cat.matching.message, cat.matching.message
    return cat.matching.page(1,False,False)["items"]


def test_incremental_hidden_promotion_shared_album(cat,tmp_path):
    a,b,c = vector(0),vector(1),vector(2)
    src = seed(cat,tmp_path/"family"/"nested",{"shared.png":[a,b],"a.png":[a],"b.png":[b]})
    scanned(cat,tmp_path/"family")
    assert match(cat)==[]
    hidden = cat.matching.page(1,True,False)["items"]
    assert [g["count"] for g in hidden]==[2,2]
    assert cat.matching.page(1,False,True)["total"]==0
    assert not cat.matching.start()["running"]
    cat.remove(src)
    seed(cat,tmp_path/"vacation",{"both.png":[a,b],"stranger.png":[c]})
    groups = match(cat)
    assert {g["id"] for g in groups}=={g["id"] for g in hidden}
    for g in groups:
        assert g["count"]==3
        items = cat.photos(1,50,g["id"])["items"]
        assert len(items)==3
        assert {p["name"] for p in items} >= {"both.png","shared.png"}
        assert cat.matching.preview(g["samples"][0]).startswith("data:image/jpeg")
    cat.matching.minimum(4)
    assert cat.matching.page(1,False,False)["total"]==0
    cat.matching.minimum(1)
    assert cat.matching.page(1,False,False)["total"]==3
    with previews.cache_db(cat) as db:
        assert db.execute("SELECT count(*) FROM previews WHERE key LIKE '%:face:%'").fetchone()[0]==2
    previews.clear(cat)
    with previews.cache_db(cat) as db:
        assert db.execute("SELECT count(*) FROM previews").fetchone()[0]==0
    cat.close()
    with reopened(cat) as again:
        assert again.matching.page(1,False,False)["total"]==3
        assert not again.matching.start()["running"]
        assert again.detection.detector is None
        with again.db() as db:
            assert db.execute("SELECT count(*) FROM clustering_runs").fetchone()[0]==2


@pytest.mark.parametrize("decision",["same","different","skip"])
def test_review(cat,tmp_path,decision):
    a = vector(0)
    seed(cat,tmp_path/"first",{f"{i}.png":[a] for i in range(3)})
    pid=match(cat)[0]["id"]
    seed(cat,tmp_path/"later",{"candidate.png":[vector(0,.46)]})
    assert match(cat)[0]["count"]==3
    row=cat.matching.page(1,False,True)["items"][0]
    assert row["pid"]==pid
    cat.matching.decide(row["id"],decision)
    cat.matching.minimum(5)
    cat.close()
    with reopened(cat) as again:
        assert not again.matching.start()["running"]
        assert again.matching.page(1,False,False)["total"]==int(decision=="same")
        assert again.matching.page(1,True,True)["total"]==int(decision=="skip")
        assert again.photos(1,20,pid)["total"]==(4 if decision=="same" else 3)
        if decision!="skip":
            with pytest.raises(ValueError):
                again.matching.decide(row["id"],"same")


def test_version_archival_and_detach(cat,tmp_path):
    src=seed(cat,tmp_path/"first",{"x.png":[vector(0)],"y.png":[vector(0)]})
    with cat.db() as db:
        db.execute("UPDATE face_embeddings SET model_version='other' WHERE id=1")
    assert cat.matching.page(1,True,False)["pending"]==1
    match(cat)
    with cat.db() as db:
        db.execute("UPDATE persons SET name='Named',is_user_named=1")
    group=cat.matching.page(1,False,False)["items"][0]
    assert group["name"]=="Named"
    cat.remove(src)
    assert cat.photos(1,20,group["id"])["total"]==0
    assert not cat.matching.page(1,True,False)["items"]
    with pytest.raises(ValueError):
        cat.matching.preview(group["samples"][0])


def test_rejected_pair_stays_rejected_with_new_embedding(cat,tmp_path):
    seed(cat,tmp_path/"first",{f"{i}.png":[vector(0)] for i in range(3)})
    pid=match(cat)[0]["id"]
    seed(cat,tmp_path/"later",{"candidate.png":[vector(0,.46)]})
    match(cat)
    row=cat.matching.page(1,False,True)["items"][0]
    cat.matching.decide(row["id"],"different")
    with cat.db() as db:
        db.execute("UPDATE face_embeddings SET model_version='older' WHERE face_id=?",(row["face"],))
        db.execute("""INSERT INTO face_embeddings(face_id,model_id,model_version,preprocess_version,
                    dimensions,dtype,embedding) VALUES(?,?,?,?,128,'<f4',?)""",
                   (row["face"],*embedder.VERSION,vector(0).tobytes()))
    match(cat)
    assert cat.photos(1,10,pid)["total"]==3
    assert not cat.matching.page(1,True,True)["items"]


def test_reliable_geometry_vectors_and_ambiguity():
    for blob in (b"a",bytes(512),np.full(128,np.nan,dtype="f").tobytes()):
        with pytest.raises(ValueError):
            normalized(blob)
    a=vector(0)
    f=Sample(1,1,a)
    result=assign([f,Sample(2,1,a)],{}, {})
    assert result[1][1]!=result[2][1]
    assert assign([f],{4:[Sample(3,3,a)],5:[Sample(4,4,vector(0,.98))]},
                  {4:{3},5:{4}})[1][0]=="review"
    assert assign([Sample(1,1,a,False)],{4:[Sample(3,3,a)]},{4:{3}})[1][0]=="review"


def test_multiple_confirmed_faces_same_photo_count_once(cat,tmp_path):
    seed(cat,tmp_path/"source",{"mirror.png":[vector(0),vector(0)],"other.png":[vector(0)]})
    with cat.db() as db:
        db.execute("INSERT INTO persons VALUES(7,'Named',1)")
        db.execute("UPDATE faces SET person_id=7,confirmed=1")
    assert cat.matching.page(1,False,False)["items"][0]["count"]==2
    assert cat.photos(1,10,7)["total"]==2
    assert not cat.matching.start()["running"]


def test_hidden_suggestion_and_archived_photo(cat,tmp_path):
    seed(cat,tmp_path/"pair",{"a.png":[vector(1)],"b.png":[vector(1)]})
    assert not match(cat)
    seed(cat,tmp_path/"new",{"maybe.png":[vector(1,.45)]})
    assert not match(cat)
    assert cat.matching.page(1,False,True)["total"]==0
    suggestion=cat.matching.page(1,True,True)["items"][0]
    with cat.db() as db:
        db.execute("UPDATE detection_runs SET active=0 WHERE id=3")
    assert cat.matching.page(1,True,True)["total"]==0
    with pytest.raises(ValueError):
        cat.matching.decide(suggestion["id"],"same")


def test_stale_commit(cat,tmp_path,monkeypatch):
    from app import people
    src=seed(cat,tmp_path/"first",{"x.png":[vector(0)]})
    def changed(*args):
        cat.remove(src)
        return {1:("candidate",-1,None)}
    monkeypatch.setattr(people,"assign",changed)
    cat.matching.start()
    cat.detection.worker.submit(lambda:None).result(timeout=10)
    with cat.db() as db:
        assert not db.execute("SELECT * FROM clustering_runs").fetchall()


def test_v3_rollback_and_upgrade(tmp_path,monkeypatch):
    install,config=tmp_path/"install",tmp_path/"config"
    install.mkdir()
    initialize(Layout.proposed(tmp_path/"data",tmp_path/"cache"),install,config)
    with monkeypatch.context() as legacy:
        legacy.setattr(catalogue,"V4","")
        legacy.setattr(catalogue,"V5","")
        legacy.setattr(catalogue,"V6","")
        legacy.setattr(catalogue,"V7","")
        old=catalogue.Catalogue(install,config)
        seed(old,tmp_path/"source",{"one.png":[vector(0)]})
        with old.db() as db:
            db.execute("INSERT INTO persons VALUES(77,'Confirmed',1)")
            db.execute("UPDATE faces SET person_id=77")
        old.close()
    with reopened(old) as current:
        with monkeypatch.context() as broken:
            broken.setattr(detection_service,"verify",Mock(side_effect=ValueError("failed")))
            with pytest.raises(ValueError):
                detection_service.upgrade(current)
        assert current.photos(1,10)["schema"]==3
        detection_service.upgrade(current)
        assert current.matching.page(1,False,False)["items"][0]["id"]==77
        assert not current.matching.start()["running"]


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend",["asyncio"])
async def test_review_http_restart(cat,tmp_path,anyio_backend):
    a=vector(0)
    seed(cat,tmp_path/"group",{f"{i}.png":[a] for i in range(3)})
    pid=match(cat)[0]["id"]
    seed(cat,tmp_path/"later",{"test.png":[vector(0,.47)]})
    match(cat)
    async def check(current,confirm):
        transport=httpx.ASGITransport(app=create_app("xyz",current))
        async with httpx.AsyncClient(transport=transport,base_url="http://localhost",
                                     headers={"Authorization":"Bearer xyz"}) as api:
            url="/people?page=1&show_all=false&review=true"
            if confirm:
                row=(await api.get(url)).json()["items"][0]
                decision=await api.post(f"/people/review/{row['id']}/same")
                assert decision.json()=={"decision":"same"}
            assert (await api.get(url)).json()["total"]==0
            assert (await api.get(f"/photos?person={pid}")).json()["total"]==4
    await check(cat,True)
    cat.close()
    with reopened(cat) as again:
        await check(again,False)


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend",["asyncio"])
async def test_api(cat,tmp_path,anyio_backend):
    seed(cat,tmp_path/"photos",{"a.png":[vector(0)]})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app("xyz",cat)),base_url="http://localhost") as api:
        assert (await api.get("/people")).status_code==401
        assert (await api.post("/people/match")).status_code==401
        assert (await api.get("/people/faces/1")).status_code==401
        api.headers["Authorization"]="Bearer xyz"
        assert (await api.post("/people/minimum/0")).status_code==409
        assert (await api.post("/people/match")).json()["running"]
        cat.detection.worker.submit(lambda:None).result(timeout=10)
        assert (await api.get("/people")).json()["total"]==0
        assert (await api.get("/people?show_all=true")).json()["total"]==1
        assert (await api.get("/photos?person=1")).json()["total"]==1
