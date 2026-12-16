import httpx
import pytest

from app import recognition as rec, catalogue, detection_service
from app.clustering import Sample, assign
from app.person_management import manage, ManagementRequest
from app.person_profiles import Preferences, select
from app.service import create_app
from app.storage import initialize, Layout
from test_catalogue import cat, reopened
from test_matching import seed, vector, match


def call(cat,op,**opts):
    return rec.review_action(cat,rec.ReviewRequest(op=op,**opts))


def undo(cat):
    edit=manage(cat,ManagementRequest(op="overview"))["history"][0]["id"]
    manage(cat,ManagementRequest(op="undo",target=edit))


def pending(cat,tmp_path):
    # Two independent, strongly supporting references plus one weak example.
    seed(cat,tmp_path/"group",{"one.png":[vector(0)],"two.png":[vector(0,.80)],"three.png":[vector(0,.42)]})
    seed(cat,tmp_path/"other",{"new.png":[vector(0)],"again.png":[vector(0)]})
    with cat.db() as db:
        db.execute("INSERT INTO persons VALUES (1,'Test',1)")
        db.execute("UPDATE faces SET person_id=1,confirmed=1 WHERE id<=3")
    call(cat,"configure",settings=Preferences(mode="conservative"))
    match(cat)
    call(cat,"configure",settings=Preferences())
    card,=call(cat,"queue")["cards"]
    assert len(card["items"])==2
    return [r["id"] for r in card["items"]]


def test_consensus_safety():
    x=Sample(4,4,vector(0))
    refs=[Sample(i,i,vector(0,s)) for i,s in enumerate([1,.8,.42])]
    def mode(samples,groups,seen):
        return assign(samples,groups,seen,"balanced")[4][0]
    assert assign([x],{1:refs},{1:set()})[4][0]=="review"
    assert mode([x],{1:refs},{1:set()})=="automatic"
    assert mode([x],{1:refs,2:[Sample(8,8,vector(0,.97))]},{1:set(),2:set()})=="review"
    assert mode([x,Sample(5,4,vector(0))],{1:refs},{1:set()})=="review"
    assert mode([x],{1:refs},{1:{4}})!="automatic"
    x.reliable=False
    assert mode([x],{1:refs},{1:set()})=="review"


def test_profiles_discount_bursts():
    examples=[Sample(i,i,vector(0)) for i in range(20)]
    examples.append(Sample(25,25,vector(1),True,True))
    examples.append(Sample(26,25,vector(2)))
    assert [s.face for s in select(examples,Preferences())]==[25,0]


@pytest.mark.parametrize("decision",["same","different","skip"])
def test_bulk_and_undo(cat,tmp_path,decision):
    ids=pending(cat,tmp_path)
    with pytest.raises(ValueError):
        call(cat,"bulk",target=1,ids=[ids[0],999],decision=decision)
    assert call(cat,"queue")["total"]==2
    call(cat,"bulk",target=1,ids=ids,decision=decision)
    assert call(cat,"analyze")["eligible"]==0
    assert call(cat,"queue")["total"]==(2 if decision=="skip" else 0)
    cat.close()
    with reopened(cat) as new:
        undo(new)
        assert call(new,"queue")["total"]==2


def test_preview_apply_guard_undo(cat,tmp_path):
    ids=pending(cat,tmp_path)
    report=call(cat,"analyze")
    assert report["eligible"]==2
    assert cat.photos(1,50,1)["total"]==3
    call(cat,"bulk",target=1,ids=ids[:1],decision="different")
    with pytest.raises(ValueError):
        call(cat,"apply",token=report["token"])
    report=call(cat,"analyze")
    assert report["eligible"]==1
    call(cat,"apply",token=report["token"])
    assert list((cat.layout.data/"backups").glob("*.sqlite"))
    assert cat.photos(1,50,1)["total"]==4
    assert not call(cat,"queue")["total"]
    assert cat.detection.detector is None
    undo(cat)
    assert call(cat,"queue")["total"]==1
    assert cat.photos(1,50,1)["total"]==3


def test_automatic_opt_in(cat,tmp_path):
    ids=pending(cat,tmp_path)
    rec.automatic_pass(cat)
    assert call(cat,"queue")["total"]==2
    call(cat,"configure",settings=Preferences(auto=True,grouped=False))
    assert len(call(cat,"queue")["cards"])==2
    call(cat,"bulk",target=1,ids=ids[:1],decision="same")
    rec.automatic_pass(cat)
    assert call(cat,"queue")["total"]==0
    undo(cat)
    rec.automatic_pass(cat)
    assert call(cat,"queue")["total"]==1


def test_duplicate_separation(cat,tmp_path):
    seed(cat,tmp_path/"faces",{f"{i}.png":[vector(0)] for i in range(6)})
    with cat.db() as db:
        db.executemany("INSERT INTO persons(id) VALUES(?)",[(1,),(2,)])
        db.execute("UPDATE faces SET person_id=1+(id>3),confirmed=1")
    assert call(cat,"duplicates")["total"]==1
    call(cat,"separate",ids=[2,1])
    assert not call(cat,"duplicates")["total"]
    cat.close()
    with reopened(cat) as new:
        assert not call(new,"duplicates")["total"]
        undo(new)
        assert call(new,"duplicates")["total"]==1


def test_large_group_uses_full_membership_for_limit(cat,tmp_path):
    seed(cat,tmp_path/"large",{f"{i}.png":[vector(i)] for i in range(101)})
    with cat.db() as db:
        db.execute("INSERT INTO persons(id) VALUES(1)")
        db.execute("UPDATE faces SET person_id=1,confirmed=1")
        prefs=Preferences()
        rows=list(rec.representatives(db,rec.ACTIVE,rec.PARAMS,[],prefs))
        assert len(rows)==48
        assert len(rec.profiles(rows,prefs)[1])==16


def test_separation_survives_merge_and_undo(cat,tmp_path):
    seed(cat,tmp_path/"groups",{f"{i}.png":[vector(0)] for i in range(3)})
    with cat.db() as db:
        db.executemany("INSERT INTO persons(id) VALUES(?)",[(1,),(2,),(3,)])
        db.execute("UPDATE faces SET person_id=id,confirmed=1")
    call(cat,"separate",ids=[1,2])
    assert call(cat,"duplicates")["total"]==2
    manage(cat,ManagementRequest(op="merge",people=[1,3],target=3))
    assert not call(cat,"duplicates")["total"]
    undo(cat)
    assert call(cat,"duplicates")["total"]==2


def test_second_pass_protects_existing_assignment(cat,tmp_path):
    pending(cat,tmp_path)
    with cat.db() as db:
        db.execute("UPDATE faces SET person_id=1 WHERE id=4")
    assert call(cat,"queue")["total"]==1
    assert call(cat,"analyze")["eligible"]==1


def test_suggestion_move(cat,tmp_path):
    ids=pending(cat,tmp_path)
    items=call(cat,"queue")["cards"][0]["items"]
    seed(cat,tmp_path/"people",{"person.png":[vector(2)]})
    match(cat)
    target=next(g["id"] for g in manage(cat,ManagementRequest(op="overview"))["groups"] if g["id"]!=1)
    req=ManagementRequest(op="move",target=target,people=[1],fromPerson=1,
                          candidates=ids,faces=[r["face"] for r in items])
    manage(cat,req)
    assert not call(cat,"queue")["total"]
    assert cat.photos(1,50,target)["total"]==3
    with pytest.raises(ValueError):
        manage(cat,req)
    undo(cat)
    assert call(cat,"queue")["total"]==2


def test_upgrade_v6(tmp_path,monkeypatch):
    install,config=tmp_path/"install",tmp_path/"config"
    install.mkdir()
    initialize(Layout.proposed(tmp_path/"data",tmp_path/"cache"),install,config)
    with monkeypatch.context() as m:
        m.setattr(catalogue,"V7","")
        old=catalogue.Catalogue(install,config)
        seed(old,tmp_path/"photos",{"a.png":[vector(0)]})
        match(old)
        assert call(old,"preferences")["upgrade"]
        old.close()
    with reopened(old) as new:
        detection_service.upgrade(new)
        assert not call(new,"preferences")["upgrade"]
        assert new.photos(1,50)["schema"]==7
        assert not new.matching.start()["running"]


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend",["asyncio"])
async def test_recognition_http(cat,tmp_path,anyio_backend):
    ids=pending(cat,tmp_path)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app("abc",cat)),base_url="http://localhost") as api:
        url="/people/manage"
        assert (await api.post(url,json={"op":"queue"})).status_code==401
        api.headers["Authorization"]="Bearer abc"
        assert (await api.post(url,json={"op":"queue","file":"test"})).status_code==422
        assert (await api.post(url,json={"op":"queue"})).json()["total"]==2
        assert (await api.post(url,json={"op":"bulk","target":1,"ids":ids,"decision":"same"})).status_code==200
