import json
import os
import secrets
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from PIL import Image

from app.catalogue import Catalogue
from app.detector import MODEL
from app import embedder
from app.storage import Layout, initialize


def test_authenticated_service_and_parent_exit():
    token = secrets.token_hex(32)
    with subprocess.Popen([sys.executable, "-B", "-m", "app.service"],
                          cwd=Path(__file__).resolve().parents[1], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            child.stdin.write(json.dumps({"token": token}) + "\n")
            child.stdin.flush()
            with ThreadPoolExecutor(1) as pool:
                startup = pool.submit(child.stdout.readline)
                try:
                    port = int(startup.result(timeout=15))
                except BaseException:
                    child.kill()
                    raise
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
                assert client.get("/health").status_code == 401
                assert client.get("/health", headers={"Authorization": "Bearer wrong"}).status_code == 401
                response = client.get("/health", headers={"Authorization": f"Bearer {token}"})
                assert response.status_code == 200
                assert response.json() == {"status": "ready", "version": "0.2.3"}
                assert client.get("/docs").status_code == 404
                assert "access-control-allow-origin" not in response.headers
            child.stdin.close()
            assert child.wait(timeout=10) == 0
            with socket.socket() as probe:
                assert probe.connect_ex(("127.0.0.1", port)) != 0
            assert token not in child.stderr.read()
        finally:
            if child.poll() is None:
                child.kill()


@pytest.mark.skipif(not MODEL.is_file(), reason="Run scripts/verify_models.py --download")
def test_first_detection_in_desktop_process(tmp_path):
    # Exercise native imports with the parent pipe open and Uvicorn running.
    # In-process API tests already have NumPy loaded and miss Windows hangs.
    install, config = tmp_path/"install", tmp_path/"config"
    install.mkdir()
    layout = initialize(Layout.proposed(tmp_path/"data",tmp_path/"cache"), install, config)
    source = tmp_path/"source"
    source.mkdir()
    portrait = Path(__file__).resolve().parents[2]/".cache"/"m5-fixtures"/"Astronaut.png"
    real_face = portrait.exists() and embedder.MODEL.exists()
    if real_face:
        with Image.open(portrait) as im:
            im.save(source/"portrait.png")
    else:
        Image.new("RGB", (512, 320), "teal").save(source/"blank.png")
    cat = Catalogue(install, config)
    try:
        cat.register(source)
        cat.workers.submit(lambda: None).result(timeout=10)
        photo = cat.photos(1,1)["items"][0]["id"]
    finally:
        cat.close()
    token = secrets.token_hex(32)
    env = dict(os.environ, FPM_CONFIG_DIR=str(config), FPM_INSTALL_DIR=str(install),
               TEMP=str(layout.scratch), TMP=str(layout.scratch))
    with subprocess.Popen([sys.executable, "-E", "-s", "-B", "-m", "app.service"],
                          cwd=Path(__file__).resolve().parents[1], env=env, text=True,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as child:
        try:
            child.stdin.write(json.dumps({"token": token}) + "\n")
            child.stdin.flush()
            with ThreadPoolExecutor(1) as pool:
                try:
                    port = int(pool.submit(child.stdout.readline).result(timeout=15))
                except BaseException:
                    child.kill()
                    raise
            with httpx.Client(base_url=f"http://127.0.0.1:{port}/photos/{photo}/", trust_env=False,
                              headers={"Authorization": f"Bearer {token}"}) as client:
                client.get("inspection-preview").raise_for_status()
                result = client.post("detect?force=false").raise_for_status().json()
                deadline = time.monotonic() + 15
                while result["pending"]:
                    assert time.monotonic() < deadline, "First detection stalled in desktop service"
                    time.sleep(.1)
                    result = client.get("faces").raise_for_status().json()
                assert result["error"] is None
                assert result["run"]
                if real_face:
                    assert [f["state"] for f in result["faces"]] == ["ready"]
                    face_id = result["faces"][0]["id"]
                    assert client.get(f"faces/{face_id}/alignment").json().startswith("data:image/png;base64,")
                else:
                    assert result["faces"] == []
                assert client.post("detect?force=false").json() == result
            child.stdin.close()
            assert child.wait(timeout=10) == 0
        finally:
            if child.poll() is None:
                child.kill()
