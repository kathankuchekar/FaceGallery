import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import httpx
import numpy as np
import pytest
from PIL import Image, ImageOps

from app import catalogue, detection_service, detector, previews
from app.catalogue_storage import relocate
from app.service import create_app
from test_catalogue import cat, idle, image, reopened, scanned

FACE = (1, 2, 10, 10, .94, [[3, 4], [8, 4], [5, 6], [4, 8], [7, 8]])


def finish(cat):
    cat.detection.worker.submit(lambda: None).result(timeout=10)
    return cat.detection.result(1)


@pytest.mark.parametrize("faces", [[], [FACE]])
def test_one_call_across_restart_and_cache_clear(cat, tmp_path, faces, monkeypatch):
    photo = image(tmp_path/"source"/"nested"/"one.png")
    scanned(cat, photo.parent)
    scanned(cat, photo.parent.parent)
    engine = Mock()
    engine.detect.return_value = (17, 13, faces)
    monkeypatch.setattr(detection_service, "Detector", lambda: engine)
    cat.detection.result(1, start=True)
    saved = finish(cat)
    assert saved["run"] and len(saved["faces"]) == len(faces)
    assert cat.photos(1, 10)["items"][0]["face_count"] == len(faces)
    previews.clear(cat)
    dest = tmp_path/"moved"
    dest.mkdir()
    relocate(cat, dest)
    cat.close()
    with reopened(cat) as again:
        assert again.detection.result(1) == saved
        assert again.detection.result(1, start=True) == saved
        assert finish(again) == saved
        engine.detect.assert_called_once()
        image(photo,(35,41))
        with pytest.raises(ValueError):
            again.detection.result(1)
        again.rescan(1)
        idle(again)
        assert again.detection.result(1)["run"] is None
        assert again.photos(1, 1)["items"][0]["face_count"] is None
        again.detection.result(1, start=True)
        finish(again)
        assert engine.detect.call_count == 2


def test_retry_preserves_previous_and_one_active_run(cat, tmp_path):
    scanned(cat, image(tmp_path/"source"/"one.png").parent)
    engine = cat.detection.detector = Mock()
    engine.detect.side_effect = [(17,13,[FACE]), ValueError("failed"), (17,13,[])]
    cat.detection.result(1, start=True)
    first = finish(cat)
    with cat.db() as db:
        db.execute("INSERT INTO persons VALUES(42,'Name',1)")
        db.execute("UPDATE faces SET person_id=42")
    cat.detection.result(1, start=True, force=True)
    failed = finish(cat)
    assert failed["error"] == "failed" and failed["faces"] == first["faces"]
    cat.detection.result(1, start=True, force=True)
    assert finish(cat)["faces"] == []
    with cat.db() as db:
        assert db.execute("SELECT count(*) FROM detection_runs WHERE active").fetchone()[0] == 1
        assert db.execute("SELECT person_id FROM faces").fetchone()[0] == 42


def test_detached_while_running_and_duplicate_click(cat, tmp_path):
    source = scanned(cat, image(tmp_path/"source"/"one.png").parent)
    entered, resume = threading.Event(), threading.Event()

    def detect(path):
        entered.set()
        assert resume.wait(5)
        return 17,13,[FACE]

    engine = cat.detection.detector = Mock()
    engine.detect.side_effect = detect
    cat.detection.result(1, start=True)
    assert entered.wait(5)
    assert cat.detection.result(1, start=True)["pending"]
    cat.remove(source)
    resume.set()
    with pytest.raises(ValueError):
        finish(cat)
    engine.detect.assert_called_once()
    with cat.db() as db:
        assert not db.execute("SELECT * FROM detection_runs").fetchall()


def test_upgrade_and_rollback(tmp_path, monkeypatch):
    install, config = tmp_path/"install", tmp_path/"config"
    install.mkdir()
    from app.storage import Layout, initialize
    initialize(Layout.proposed(tmp_path/"state",tmp_path/"assets"),install,config)
    with monkeypatch.context() as legacy:
        legacy.setattr(catalogue,"V2","")
        legacy.setattr(catalogue,"V3","")
        legacy.setattr(catalogue,"V4","")
        legacy.setattr(catalogue,"V5","")
        legacy.setattr(catalogue,"V6","")
        legacy.setattr(catalogue,"V7","")
        old = catalogue.Catalogue(install,config)
        scanned(old, image(tmp_path/"source"/"one.png").parent)
        old.close()
    with reopened(old) as current:
        assert current.photos(1,1)["needs_upgrade"]
        with monkeypatch.context() as broken:
            broken.setattr(detection_service,"verify",Mock(side_effect=ValueError("failed")))
            with pytest.raises(ValueError, match="failed"):
                detection_service.upgrade(current)
        assert current.photos(1,1)["needs_upgrade"]
        detection_service.upgrade(current)
        assert not current.photos(1,1)["needs_upgrade"]
        assert current.photos(1,1)["items"][0]["id"] == 1
        saved = next((current.layout.data/"backups").glob("*.sqlite"))
        with closing(sqlite3.connect(saved)) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == 1
            assert db.execute("SELECT name FROM photos").fetchone()[0] == "one.png"


@pytest.mark.parametrize("orientation", range(1,9))
def test_orientation_and_color(tmp_path, orientation):
    pixels = np.arange(11*7*3, dtype=np.uint8).reshape(11,7,3)
    path = tmp_path/"test.png"
    exif = Image.Exif()
    exif[274] = orientation
    Image.fromarray(pixels).save(path, exif=exif)
    bgr,w,h = detector.prepare(path, 1600)
    with Image.open(path) as im:
        expected = ImageOps.exif_transpose(im)
        assert expected.size == (w,h)
        assert np.array_equal(bgr[:,:,::-1], np.asarray(expected))


def test_geometry_and_invalid_rows():
    row = [1,2,3,4,2,3,3,3,2,4,2,5,3,5,.91]
    faces = detector.coordinates([row, [np.nan]*15, [0]*15], (10,10), (20,31))
    assert len(faces) == 1
    assert faces[0][:5] == pytest.approx((2,6.2,6,12.4,.91))
    assert faces[0][-1][0] == pytest.approx([4,9.3])


def test_bad_weights(tmp_path):
    path = tmp_path/"fake.onnx"
    path.write_bytes(bytes(detector.MANIFEST["bytes"]))
    with pytest.raises(ValueError,match="damaged"):
        detector.verify(path)


def test_corrupt_photo_and_missing_model(cat, tmp_path, monkeypatch):
    model = tmp_path/"missing.onnx"
    monkeypatch.setattr(detector,"MODEL",model)
    bad = tmp_path/"source"/"bad.jpg"
    image(bad.parent/"good.png")
    bad.write_bytes(b"not an image")
    scanned(cat,bad.parent)
    by_name = {item["name"]: item for item in cat.photos(1,10)["items"]}
    with pytest.raises(ValueError):
        cat.detection.result(by_name["bad.jpg"]["id"],start=True)
    photo = by_name["good.png"]["id"]
    cat.detection.result(photo,start=True)
    cat.detection.worker.submit(lambda: None).result(timeout=5)
    assert "missing" in cat.detection.result(photo)["error"]
    assert previews.thumbnail(cat,photo).startswith("data:image")
    assert cat.detection.result(photo)["run"] is None


def test_version_change_and_stale_completion(cat,tmp_path,monkeypatch):
    path = image(tmp_path/"original"/"one.png")
    scanned(cat,path.parent)
    engine = cat.detection.detector = Mock()
    engine.detect.return_value = (17,13,[FACE])
    cat.detection.result(1,start=True)
    assert finish(cat)["faces"]
    monkeypatch.setattr(detection_service,"VERSION","changed")
    monkeypatch.setattr(catalogue,"VERSION","changed")
    assert cat.photos(1,1)["items"][0]["face_count"] is None
    assert cat.detection.result(1)["run"] is None

    def replace_during_read(decoded):
        image(path,(30,42))
        return 17,13,[FACE]

    engine.detect.side_effect = replace_during_read
    cat.detection.result(1,start=True)
    with pytest.raises(ValueError):
        finish(cat)
    with cat.db() as db:
        assert db.execute("SELECT count(*) FROM detection_runs").fetchone()[0] == 1


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_api(cat, tmp_path, anyio_backend):
    scanned(cat, image(tmp_path/"source"/"one.png").parent)
    cat.detection.detector = Mock()
    cat.detection.detector.detect.return_value = (17,13,[FACE])
    transport = httpx.ASGITransport(app=create_app("abc",cat))
    async with httpx.AsyncClient(transport=transport,base_url="http://localhost") as api:
        assert (await api.post("/photos/1/detect")).status_code == 401
        assert (await api.get("/photos/1/faces")).status_code == 401
        assert (await api.get("/photos/1/inspection-preview")).status_code == 401
        api.headers["Authorization"] = "Bearer abc"
        assert (await api.post("/photos/1/detect")).json()["pending"]
        finish(cat)
        result = (await api.get("/photos/1/faces")).json()
        assert result["faces"][0]["landmarks"] == FACE[-1]
        preview = (await api.get("/photos/1/inspection-preview")).json()
        assert preview["revision"] == result["revision"]
        assert preview["image"].startswith("data:image/jpeg;base64,")
        assert (await api.post("/photos/99/detect")).status_code == 409


@pytest.mark.parametrize("turns, box, point", [
    (1, (86, 5, 10, 20), (94, 8)),
    (2, (75, 46, 20, 10), (91, 54)),
    (3, (4, 35, 10, 20), (5, 51)),
])
def test_inverse_quarter_turn(turns, box, point):
    row = (5,4,20,10,.91,[[8,5]]*5)
    face, = detector.unrotate([row], turns, 100, 60)
    assert face[:4] == box
    assert face[5] == [list(point)]*5


def test_normal_detection_skips_all_retries():
    engine = detector.Detector.__new__(detector.Detector)
    engine._pass = Mock(return_value=[FACE])
    assert engine.detect(np.zeros((500,800,3),dtype=np.uint8))[2] == [FACE]
    engine._pass.assert_called_once()


@pytest.mark.skipif(not detector.MODEL.is_file(), reason="Run scripts/verify_models.py --download")
def test_real_closeup_recovery_and_landmarks():
    import cv2
    portrait = Path(__file__).resolve().parents[2]/".cache"/"m5-fixtures"/"Astronaut.png"
    if not portrait.exists():
        pytest.skip("Optional public portrait unavailable")
    image = detector.prepare(portrait,None)[0]
    closeup = cv2.resize(image[40:185,155:297], (1200,1000))
    engine = detector.Detector()
    assert not engine._pass(closeup,(1200,1000))
    first, = engine.detect(closeup)[2]
    assert first[5][0][1] < first[5][3][1]
    for turns in (1,2,3):
        rotated = np.ascontiguousarray(np.rot90(closeup,turns))
        width,height,faces = engine.detect(rotated)
        assert len(faces)==1
        restored, = detector.unrotate(faces,turns,1200,1000)
        assert (width,height)==rotated.shape[1::-1]
        np.testing.assert_allclose(restored[:4],first[:4],atol=5)
        np.testing.assert_allclose(restored[5],first[5],atol=5)


@pytest.mark.skipif(not detector.MODEL.is_file(), reason="Run scripts/verify_models.py --download")
def test_real_cpu_detector(tmp_path):
    engine = detector.Detector()
    assert engine.detect(image(tmp_path/"empty.png",(320,320))) == (320,320,[])


@pytest.mark.skipif(not detector.MODEL.is_file(), reason="Run scripts/verify_models.py --download")
def test_real_portrait_and_restart(cat, tmp_path, monkeypatch):
    portrait = Path(__file__).resolve().parents[2]/".cache"/"m5-fixtures"/"Astronaut.png"
    if not portrait.exists():
        pytest.skip("Optional scikit-image astronaut fixture unavailable")
    source = tmp_path/"portrait"
    source.mkdir()
    with Image.open(portrait) as im:
        # A repeated, enlarged portrait exercises both scaling and multiple boxes.
        pair = Image.new("RGB", (1024,512))
        pair.paste(im,(0,0))
        pair.paste(im,(512,0))
        pair.resize((2048,1024)).save(source/"pair.png")
    scanned(cat, source)
    cat.detection.result(1,start=True)
    saved = finish(cat)
    assert len(saved["faces"]) == 2
    assert sorted(f["x"] for f in saved["faces"]) == pytest.approx([356,1380],abs=25)
    assert all(len(f["landmarks"]) == 5 for f in saved["faces"])
    cat.close()
    monkeypatch.setattr(detector,"MODEL",tmp_path/"offline.onnx")
    with reopened(cat) as again:
        assert again.detection.result(1,start=True) == saved
        assert again.detection.detector is None
