import base64
import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import httpx
import numpy as np
import pytest
from PIL import Image

from app import catalogue, detection_service, embedder, previews
from app.catalogue_storage import relocate
from app.detector import prepare
from app.service import create_app
from app.storage import Layout, initialize
from test_catalogue import cat, image, scanned, reopened
from test_detection import FACE, finish


def vector():
    return embedder.normalized(np.arange(128))


def seed(cat, tmp_path, faces):
    scanned(cat, image(tmp_path/"photos"/"sample.png").parent)
    cat.detection.detector = Mock()
    cat.detection.detector.detect.return_value = (17,13,faces)
    cat.detection.result(1,start=True)
    return finish(cat)


@pytest.mark.parametrize("bad", [np.zeros(128),np.ones(127),np.full(128,np.nan),np.full(128,np.inf)])
def test_invalid_feature(bad):
    with pytest.raises(ValueError):
        embedder.normalized(bad)


@pytest.mark.parametrize("points", [[[2,3]]*5, [[1,1],[2,2],[3,3],[4,4],[5,5]], [[1,1]], [[-1,3]]*5])
def test_invalid_points(points):
    with pytest.raises(ValueError):
        embedder.detection_row({"landmarks":json.dumps(points)},(13,17,3))


def test_partial_retry_and_model_upgrade(cat,tmp_path,monkeypatch):
    engine = cat.detection.embeddings.engine = Mock()
    engine.extract.side_effect = [vector(),ValueError("bad points"),vector()]
    first = seed(cat,tmp_path,[FACE,FACE])
    assert [f["state"] for f in first["faces"]] == ["ready","failed"]
    assert engine.extract.call_args_list[0].args[0] is engine.extract.call_args_list[1].args[0]
    run = first["run"]["id"]
    cat.detection.result(1,embed_run=run)
    assert [f["state"] for f in finish(cat)["faces"]] == ["ready","ready"]
    assert not cat.detection.result(1,embed_run=run)["pending"]
    assert engine.extract.call_count == 3
    cat.detection.detector.detect.assert_called_once()
    monkeypatch.setattr(embedder,"VERSION",("SFace","new-model","new-preprocess"))
    assert all(f["state"]=="outdated" for f in cat.detection.result(1)["faces"])
    engine.extract.side_effect = [vector(),vector()]
    cat.detection.result(1,embed_run=run)
    assert all(f["state"]=="ready" for f in finish(cat)["faces"])
    cat.detection.detector.detect.assert_called_once()
    with cat.db() as db:
        assert db.execute("SELECT count(*) FROM face_embeddings").fetchone()[0] == 4


def test_stale_face_cannot_commit(cat,tmp_path):
    engine = cat.detection.embeddings.engine = Mock()
    def remove(image,face):
        cat.remove(1)
        return vector()
    engine.extract.side_effect = remove
    with pytest.raises(ValueError):
        seed(cat,tmp_path,[FACE])
    with cat.db() as db:
        assert not db.execute("SELECT 1 FROM face_embeddings").fetchone()


def test_interrupted_photo_resume_after_restart(cat,tmp_path):
    engine = cat.detection.embeddings.engine = Mock()
    engine.extract.side_effect = [vector(), RuntimeError("interrupted")]
    partial = seed(cat,tmp_path,[FACE,FACE,FACE])
    assert partial["error"]
    assert [f["state"] for f in partial["faces"]] == ["ready","pending","pending"]
    cat.close()
    with reopened(cat) as again:
        new = again.detection.embeddings.engine = Mock()
        new.extract.return_value = vector()
        again.detection.result(1,embed_run=partial["run"]["id"])
        assert all(f["state"]=="ready" for f in finish(again)["faces"])
        assert new.extract.call_count == 2
        assert again.detection.detector is None


def test_no_model_for_zero_faces_and_bad_weights(cat,tmp_path,monkeypatch):
    damaged = tmp_path/"invalid.onnx"
    damaged.write_bytes(b"bad")
    monkeypatch.setattr(embedder,"MODEL",damaged)
    with pytest.raises(ValueError, match="SFace"):
        embedder.Embedder()
    result = seed(cat,tmp_path,[])
    assert result["run"] and not result["error"]
    assert cat.detection.embeddings.engine is None


def test_missing_weights_preserve_detection(cat,tmp_path,monkeypatch):
    monkeypatch.setattr(embedder,"MODEL",tmp_path/"absent.onnx")
    result = seed(cat,tmp_path,[FACE])
    assert "SFace" in result["error"] and len(result["faces"])==1
    assert result["faces"][0]["state"] == "pending"
    cat.detection.embeddings.engine = Mock()
    cat.detection.embeddings.engine.extract.return_value = vector()
    cat.detection.result(1,embed_run=result["run"]["id"])
    assert finish(cat)["faces"][0]["state"] == "ready"
    cat.detection.detector.detect.assert_called_once()


def test_v2_upgrade_preserves_detection_and_rollback(tmp_path,monkeypatch):
    install, config = tmp_path/"install", tmp_path/"config"
    install.mkdir()
    initialize(Layout.proposed(tmp_path/"data",tmp_path/"cache"),install,config)
    with monkeypatch.context() as legacy:
        legacy.setattr(catalogue,"V3","")
        legacy.setattr(catalogue,"V4","")
        legacy.setattr(catalogue,"V5","")
        legacy.setattr(catalogue,"V6","")
        legacy.setattr(catalogue,"V7","")
        old = catalogue.Catalogue(install,config)
        first = seed(old,tmp_path,[FACE])
        assert not first["embedding_enabled"]
        old.close()
    with reopened(old) as current:
        assert current.photos(1,1)["schema"]==2
        with monkeypatch.context() as broken:
            broken.setattr(detection_service,"verify",Mock(side_effect=ValueError("failed")))
            with pytest.raises(ValueError,match="failed"):
                detection_service.upgrade(current)
        assert current.photos(1,1)["schema"]==2
        detection_service.upgrade(current)
        assert current.photos(1,1)["schema"]==7
        assert current.detection.result(1)["run"]==first["run"]
        current.detection.embeddings.engine = Mock()
        current.detection.embeddings.engine.extract.return_value = vector()
        current.detection.result(1,embed_run=first["run"]["id"])
        result = finish(current)
        assert result["faces"][0]["state"]=="ready"
        assert current.detection.detector is None
        assert result["faces"][0]["id"] == first["faces"][0]["id"]
        saved = next((current.layout.data/"backups").glob("*.sqlite"))
        with closing(sqlite3.connect(saved)) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0]==2
            assert db.execute("SELECT count(*) FROM faces").fetchone()[0]==1


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_private_api(cat,tmp_path,anyio_backend):
    engine = cat.detection.embeddings.engine = Mock()
    engine.extract.return_value = vector()
    engine.align.return_value = np.zeros((112,112,3),dtype=np.uint8)
    result = seed(cat,tmp_path,[FACE])
    transport = httpx.ASGITransport(app=create_app("abc",cat))
    async with httpx.AsyncClient(transport=transport,base_url="http://localhost") as api:
        crop = "/photos/1/faces/1/alignment"
        retry = "/photos/1/runs/1/embeddings"
        assert (await api.get(crop)).status_code==401
        assert (await api.post(retry)).status_code==401
        api.headers["Authorization"]="Bearer abc"
        assert (await api.post(retry)).json()==result
        assert set(result["faces"][0])=={"id","x","y","width","height","landmarks","confidence","state"}
        assert (await api.post("/photos/1/runs/2/embeddings")).status_code==409
        assert (await api.get("/photos/1/faces/2/alignment")).status_code==409
        png = (await api.get(crop)).json()
        assert Image.open(io.BytesIO(base64.b64decode(png.split(",")[1]))).size==(112,112)
        engine.extract.assert_called_once()


@pytest.mark.skipif(not embedder.MODEL.exists(), reason="Download the verified SFace artifact first")
def test_real_repeatability_and_persistence(cat,tmp_path,monkeypatch):
    source = Path(__file__).resolve().parents[2]/".cache"/"m5-fixtures"/"Astronaut.png"
    if not source.exists():
        pytest.skip("Optional public astronaut image unavailable")
    folder = tmp_path/"portrait"
    folder.mkdir()
    photo = folder/"rotated.png"
    with Image.open(source) as im:
        exif = Image.Exif()
        exif[274] = 6
        im.transpose(Image.Transpose.ROTATE_90).save(photo,exif=exif)
    scanned(cat,folder)
    cat.detection.result(1,start=True)
    saved = finish(cat)
    assert len(saved["faces"])==1 and saved["faces"][0]["state"]=="ready"
    with cat.db() as db:
        face = db.execute("SELECT * FROM faces").fetchone()
        blob = db.execute("SELECT embedding FROM face_embeddings").fetchone()[0]
    v = np.frombuffer(blob,dtype="<f4")
    assert v.shape==(128,) and np.isfinite(v).all()
    assert np.linalg.norm(v)==pytest.approx(1,abs=1e-6)
    engine = embedder.Embedder()
    image = prepare(source,None)[0]
    assert engine.align(image,face).shape==(112,112,3)
    repeated = np.frombuffer(engine.extract(image,face),dtype="<f4")
    np.testing.assert_allclose(v,repeated,rtol=0,atol=1e-5)
    previews.clear(cat)
    dest=tmp_path/"moved"
    dest.mkdir()
    relocate(cat,dest)
    cat.close()
    monkeypatch.setattr(embedder,"MODEL",tmp_path/"missing")
    with reopened(cat) as again:
        assert again.detection.result(1,embed_run=saved["run"]["id"])==saved
        assert again.detection.embeddings.engine is None
        assert again.detection.detector is None
        with again.db() as db:
            assert db.execute("SELECT embedding FROM face_embeddings").fetchone()[0]==blob
