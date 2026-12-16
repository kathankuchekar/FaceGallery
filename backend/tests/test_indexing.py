from pathlib import Path
import shutil
import threading
import os
import time

import httpx
import pytest

from app import catalogue, detection_service, indexing
from app.indexing import Preferences, Control
from app.service import create_app
from app.storage import initialize, Layout
from test_catalogue import cat, scanned, reopened, image, idle
from test_matching import seed, vector

FIXTURE = Path(__file__).resolve().parents[2]/".cache"/"m5-fixtures"/"Astronaut.png"


def setup(cat, **opts):
    cat.indexer.control(Control(action="settings",settings=Preferences(**opts)))


def finish(cat,limit=32):
    for _ in range(limit):
        cat.indexer.step()
        idle(cat)
        status=cat.indexer.status()
        if all(j["phase"]=="finished" or j["status"] in ("paused","cancelled") for j in status["jobs"]):
            return status
    pytest.fail(str(status))


def test_empty_overlap_restart(cat,tmp_path):
    root=tmp_path/"root"
    image(root/"nested"/"empty.png")
    scanned(cat,root)
    scanned(cat,root/"nested")
    result=finish(cat)
    assert result["failed"]==0 and result["stats"]["photos"]==1
    with cat.db() as db:
        assert [r[0] for r in db.execute("SELECT face_count FROM detection_runs")]==[0]
    cat.close()
    with reopened(cat) as again:
        assert finish(again)["failed"]==0
        assert again.detection.detector is None


@pytest.mark.skipif(not FIXTURE.exists(),reason="Public fixture unavailable")
def test_auto_portrait_resume(cat,tmp_path):
    source=tmp_path/"images"
    source.mkdir()
    for i in range(3):
        shutil.copyfile(FIXTURE,source/f"{i}.png")
    scanned(cat,source)
    cat.indexer.step()
    cat.indexer.step()
    row=cat.indexer.status()["jobs"][0]
    assert row["done"]==1
    cat.indexer.control(Control(action="pause",job=row["job"]))
    cat.close()
    with reopened(cat) as again:
        again.indexer.step()
        assert again.indexer.status()["jobs"][0]["status"]=="paused"
        again.indexer.control(Control(action="resume",job=row["job"]))
        status=finish(again)
        assert status["stats"]==dict(photos=3,people=1,faces=3,review=0)
        with again.db() as db:
            assert db.execute("SELECT count(*) FROM detection_runs").fetchone()[0]==3
            db.execute("DELETE FROM match_results")
            db.execute("UPDATE faces SET person_id=NULL")
            db.execute("DELETE FROM face_embeddings WHERE face_id=1")
        again.indexer.control(Control(action="check"))
        idle(again)
        assert finish(again)["stats"]["people"]==1
        with again.db() as db:
            assert db.execute("SELECT count(*) FROM detection_runs").fetchone()[0]==3
            assert db.execute("SELECT count(*) FROM face_embeddings").fetchone()[0]==3


def test_matching_only_and_hidden_promotion(cat,tmp_path):
    seed(cat,tmp_path/"one",{"a.png":[vector(0)],"b.png":[vector(0)]})
    assert finish(cat)["stats"]["people"]==0
    seed(cat,tmp_path/"two",{"c.png":[vector(0)]})
    assert finish(cat)["stats"]["people"]==1
    assert cat.detection.detector is None


def test_cancel_retry_and_corrupt(cat,tmp_path):
    root=tmp_path/"images"
    bad=image(root/"bad.jpg")
    bad.write_bytes(b"corrupt")
    image(root/"good.jpg")
    scanned(cat,root)
    cat.indexer.step()
    job=cat.indexer.status()["jobs"][0]["job"]
    cat.indexer.control(Control(action="cancel",job=job))
    cat.indexer.step()
    assert cat.detection.detector is None
    cat.indexer.control(Control(action="resume",job=job))
    idle(cat)
    result=finish(cat)
    assert result["failed"]==1 and result["errors"][0]["name"]=="bad.jpg"
    with pytest.raises(ValueError):
        cat.indexer.control(Control(action="pause",job=job))
    image(bad)
    cat.indexer.control(Control(action="retry"))
    idle(cat)
    assert finish(cat)["failed"]==0


@pytest.mark.parametrize("drive",["data","scratch","cache"])
def test_low_space(cat,tmp_path,drive,monkeypatch):
    scanned(cat,image(tmp_path/"src"/"a.png").parent)
    with monkeypatch.context() as m:
        m.setattr(indexing.storage,"free_bytes",lambda path: 0 if path==getattr(cat.layout,drive) else 2**30)
        cat.indexer.step()
        assert "space" in cat.indexer.warning
        assert cat.detection.detector is None
    assert finish(cat)["failed"]==0


def test_settings_and_battery(cat,tmp_path,monkeypatch):
    setup(cat,automatic=False,battery=True)
    scanned(cat,image(tmp_path/"src"/"a.png").parent)
    monkeypatch.setattr(indexing,"on_battery",lambda:True)
    cat.indexer.step()
    assert "battery" in cat.indexer.warning
    monkeypatch.setattr(indexing,"on_battery",lambda:False)
    cat.indexer.step()
    assert cat.detection.detector is None
    cat.indexer.control(Control(action="check"))
    idle(cat)
    assert finish(cat)["failed"]==0


def test_interrupted(cat,tmp_path):
    root=tmp_path/"images"
    for i in range(3):
        image(root/f"{i}.png")
    scanned(cat,root)
    cat.indexer.step()
    cat.indexer.step()
    cat.close()
    with reopened(cat) as again:
        finish(again)
        with again.db() as db:
            assert db.execute("SELECT count(*) FROM detection_runs").fetchone()[0]==3
            assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_v5_upgrade(tmp_path,monkeypatch):
    install,config=tmp_path/"install",tmp_path/"config"
    install.mkdir()
    initialize(Layout.proposed(tmp_path/"data",tmp_path/"cache"),install,config)
    with monkeypatch.context() as m:
        m.setattr(catalogue,"V6","")
        m.setattr(catalogue,"V7","")
        old=catalogue.Catalogue(install,config)
        seed(old,tmp_path/"photos",{"a.png":[vector(0)]})
        assert old.indexer.status()["upgrade"]
        old.close()
    with reopened(old) as again:
        detection_service.upgrade(again)
        assert finish(again)["stats"]["faces"]==1
        assert again.detection.detector is None


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend",["asyncio"])
async def test_controls(cat,anyio_backend):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app("abc",cat)),base_url="http://localhost") as api:
        assert (await api.get("/indexing/status")).status_code==401
        api.headers["Authorization"]="Bearer abc"
        assert (await api.get("/indexing/status")).json()["settings"]["monitor"]
        assert (await api.post("/indexing/control",json={"action":"check","path":"x"})).status_code==422
        assert (await api.post("/indexing/control",json={"action":"pause","job":123})).status_code==409

@pytest.mark.skipif(os.name!="nt",reason="Windows native change notifications")
def test_native_live_monitor(cat,tmp_path):
    root=tmp_path/"observed"
    root.mkdir()
    scanned(cat,root)
    finish(cat)
    cat.indexer.start()
    image(root/"added.png")
    deadline=time.monotonic()+20
    while time.monotonic()<deadline:
        with cat.db() as db:
            if db.execute("SELECT count(*) FROM detection_runs").fetchone()[0]==1:
                return
        time.sleep(.25)
    pytest.fail(str(cat.indexer.status()))


def test_write_failure_after_preflight(cat,tmp_path):
    scanned(cat,image(tmp_path/"one"/"a.png").parent)
    with cat.db() as db:
        db.execute("""CREATE TRIGGER fail_write BEFORE INSERT ON detection_runs
            BEGIN SELECT RAISE(ABORT,'simulated write failure'); END""")
    row=finish(cat)["jobs"][0]
    assert row["status"]=="paused"
    with cat.db() as db:
        assert db.execute("SELECT count(*) FROM detection_runs").fetchone()[0]==0
        db.execute("DROP TRIGGER fail_write")
    cat.indexer.control(Control(action="resume",job=row["job"]))
    assert finish(cat)["failed"]==0
    with cat.db() as db:
        assert db.execute("SELECT count(*) FROM detection_runs").fetchone()[0]==1


def test_cancel_during_inference(cat,tmp_path):
    started,release=threading.Event(),threading.Event()
    class BlockingDetector:
        def detect(self,img):
            started.set()
            assert release.wait(10)
            return 17,13,[]
    scanned(cat,image(tmp_path/"one"/"a.png").parent)
    cat.detection.detector=BlockingDetector()
    cat.indexer.step()
    thread=threading.Thread(target=cat.indexer.step)
    thread.start()
    try:
        assert started.wait(5)
        job=cat.indexer.status()["jobs"][0]["job"]
        cat.indexer.control(Control(action="cancel",job=job))
    finally:
        release.set()
        thread.join()
    with cat.db() as db:
        assert db.execute("SELECT count(*) FROM detection_runs").fetchone()[0]==0


def test_offline_reconnect(cat,tmp_path):
    root=tmp_path/"photos"
    scanned(cat,image(root/"one.png").parent)
    cat.indexer.step()
    root.rename(tmp_path/"disconnected")
    cat.indexer.step()
    state=cat.indexer.status()
    assert state["failed"]==0 and state["jobs"][0]["status"]=="offline"
    (tmp_path/"disconnected").rename(root)
    cat.indexer.next_poll=0
    result=finish(cat)
    assert result["failed"]==0
    with cat.db() as db:
        assert db.execute("SELECT count(*) FROM detection_runs").fetchone()[0]==1


def test_resume_disabled(cat,tmp_path):
    setup(cat,resume=False)
    scanned(cat,image(tmp_path/"photos"/"one.png").parent)
    cat.indexer.step()
    cat.close()
    with reopened(cat) as again:
        again.indexer.step()
        assert again.indexer.status()["jobs"][0]["status"]=="paused"
        assert again.detection.detector is None


def test_remove_during_queue(cat,tmp_path):
    source=scanned(cat,image(tmp_path/"photos"/"one.png").parent)
    cat.indexer.step()
    cat.remove(source)
    assert not finish(cat)["jobs"]
    assert cat.detection.detector is None
    with cat.db() as db:
        assert not db.execute("SELECT 1 FROM pending_photos").fetchone()
