from concurrent.futures import ThreadPoolExecutor
from threading import Event
import pytest

from app import detector, embedder, previews
from app.person_management import ManagementRequest, manage
from test_catalogue import cat, image, scanned
from test_matching import seed, vector


@pytest.mark.skipif(not (detector.MODEL.exists() and embedder.MODEL.exists()),
                    reason="Needs verified CPU models")
def test_unicode_installation_loads_both_models(tmp_path, monkeypatch):
    import numpy as np

    folder = tmp_path / "Galerie Été 写真"
    folder.mkdir()
    for module in (detector, embedder):
        path = folder / module.MODEL.name
        path.write_bytes(module.MODEL.read_bytes())
        monkeypatch.setattr(module, "MODEL", path)
    detector.Detector().engine.detect(np.zeros((320, 320, 3), dtype=np.uint8))
    output = embedder.Embedder().engine.feature(np.zeros((112, 112, 3), dtype=np.uint8))
    assert output.size == 128
    with detector.MODEL.open("r+b") as stream:
        byte = stream.read(1)[0]
        stream.seek(0)
        stream.write(bytes([byte ^ 1]))
    with pytest.raises(ValueError, match="damaged"):
        detector.Detector()


@pytest.mark.parametrize("action", ["clear","detach"])
def test_preview_unlock_and_revalidate(cat,tmp_path,monkeypatch,action):
    image(tmp_path/"root"/"a.jpg")
    source=scanned(cat,tmp_path/"root")
    started, resume = Event(), Event()
    def slow_render(path):
        started.set()
        assert resume.wait(10)
        return b"discard"
    monkeypatch.setattr(previews,"render",slow_render)
    with ThreadPoolExecutor(2) as workers:
        preview=workers.submit(previews.thumbnail,cat,1)
        try:
            assert started.wait(5)
            assert workers.submit(cat.photos,1,50).result(3)["total"]==1
            if action=="clear":
                previews.clear(cat)
            else:
                cat.remove(source)
        finally:
            resume.set()
        if action=="detach":
            with pytest.raises(ValueError):
                preview.result()
        else:
            preview.result()
    with previews.cache_db(cat) as db:
        assert db.execute("SELECT count(*) FROM previews").fetchone()[0]==0


def test_paged_directory_changes_and_counts(cat,tmp_path):
    seed(cat,tmp_path/"people",{f"{n}.png":[vector(1)] for n in range(51)})
    with cat.db() as db:
        db.execute("INSERT INTO persons(id) SELECT id FROM faces")
        db.execute("UPDATE faces SET person_id=id,confirmed=1")
    def browse(**kwargs):
        return manage(cat, ManagementRequest(op="browse",**kwargs))
    assert browse()["total"]==51
    assert len(browse()["groups"])==48
    assert [g["id"] for g in browse(page=2,sort="new")["groups"]]==[3,2,1]
    manage(cat,ManagementRequest(op="rename",people=[2],target=2,name="River"))
    assert browse(search="riv",filter="named")["groups"][0]["id"]==2
    assert browse(filter="unnamed")["total"]==50
    assert cat.photos(1,50)["total"]==51
    cat.remove(cat.sources()[0]["id"])
    assert browse()["total"]==cat.photos(1,50)["total"]==0
