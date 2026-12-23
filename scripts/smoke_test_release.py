"""Exercise the built sidecar without developer PATH entries or personal storage."""
from contextlib import closing
import argparse
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import tempfile
import time
import urllib.request
import urllib.error
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.storage import Layout, initialize


def check_picker(exe, home, env):
    """Keep the picker open while its disposable parent vanishes."""
    import _winapi

    driver = """
import subprocess, sys
child = subprocess.Popen([sys.argv[1], "app.picker", "Test picker - closes automatically"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
print(child.pid, flush=True)
sys.stdin.readline()
"""
    with subprocess.Popen([sys.executable, "-I", "-c", driver, exe], cwd=home, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as parent:
        handle = _winapi.OpenProcess(_winapi.SYNCHRONIZE, False, int(parent.stdout.readline()))
        try:
            assert _winapi.WaitForSingleObject(handle, 5000) == _winapi.WAIT_TIMEOUT
            parent.communicate(input=b"exit\\n", timeout=10)
            assert _winapi.WaitForSingleObject(handle, 5000) == _winapi.WAIT_OBJECT_0
        finally:
            _winapi.CloseHandle(handle)
    print("Picker exited with its parent", flush=True)


def check(exe, home, source, picker=False):
    config = home/"config"/"bootstrap"
    layout = initialize(Layout.proposed(home/"storage",home/"storage"),exe.parent,config)
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("PYTHON","FPM_","VIRTUAL_ENV"))}
    env.update(PATH=os.environ["SystemRoot"]+r"\System32",FPM_INSTALL_DIR=str(exe.parent),
               FPM_CONFIG_DIR=str(config),FPM_DEV_HOME=str(home),OPENBLAS_NUM_THREADS="1")
    for key in ("TEMP","TMP","TMPDIR"):
        env[key]=str(layout.scratch)
    if picker:
        check_picker(exe, home, env)
    result = subprocess.run([exe,"app.setup",exe.parent,config,home/"storage"],
                            env=env,cwd=home,stdout=subprocess.PIPE,check=True,timeout=60)
    assert json.loads(result.stdout)==layout.wire()
    for attempt in range(2):
        token = secrets.token_hex(32)
        start = time.perf_counter()
        proc = subprocess.Popen([exe,"app.service"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                env=env,cwd=home)
        try:
            proc.stdin.write((json.dumps({"token":token}) + "\n").encode())
            proc.stdin.flush()
            with ThreadPoolExecutor(1) as reader:
                try:
                    port = int(reader.submit(proc.stdout.readline).result(timeout=45))
                except Exception:
                    proc.kill()
                    raise
            client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            def call(path, payload=None, auth=True):
                req = urllib.request.Request(f"http://127.0.0.1:{port}"+path,
                    data=json.dumps(payload).encode() if payload is not None else None,
                    headers={"Content-Type":"application/json"})
                if auth:
                    req.add_header("Authorization","Bearer "+token)
                with client.open(req,timeout=20) as response:
                    return json.load(response)
            try:
                call("/health",auth=False)
                raise AssertionError("Missing authentication accepted")
            except urllib.error.HTTPError as exc:
                assert exc.code == 401
            expected = json.loads((ROOT/"apps/desktop/package.json").read_text("utf8"))["version"]
            assert call("/health")["version"] == expected
            print("Service ready in",round(time.perf_counter()-start,2),"s",flush=True)
            if not attempt:
                ticket=call("/selections",{"path":str(source),"purpose":"source"})
                call("/sources",{"ticket":ticket["ticket"]})
            for _ in range(240):
                state=call("/indexing/status")
                if state["jobs"] and all(j["phase"]=="finished" for j in state["jobs"]):
                    break
                time.sleep(.25)
            else:
                raise RuntimeError("Indexing timed out")
            assert not state["failed"]
            photos=call("/photos")["items"]
            assert photos and call(f"/photos/{photos[0]['id']}/thumbnail").startswith("data:image/jpeg")

        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
        assert proc.returncode==0
        with closing(sqlite3.connect((layout.data/"catalogue.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
            assert db.execute("pragma integrity_check").fetchone()[0]=="ok"
            assert not db.execute("pragma foreign_key_check").fetchall()
            counts=[db.execute("select count(*) from "+name).fetchone()[0] for name in
                    ("photos","detection_runs","face_embeddings","persons")]
            print("Photos, runs, embeddings, people",counts)
            assert counts[0]==counts[1] and counts[2]>0
            saved = [db.execute("SELECT * FROM " + table + " ORDER BY 1").fetchall()
                     for table in ("detection_runs", "face_embeddings", "persons")]
            if attempt:
                assert counts == before and saved == previous
            before, previous = counts, saved



if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("executable",type=Path)
    parser.add_argument("fixtures",type=Path,help="Disposable public face samples")
    parser.add_argument("--picker", action="store_true", help="Open a test picker for five seconds and check automatic shutdown")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/".cache"/"temp",prefix="Gallery Été ") as temp:
        check(args.executable.resolve(),Path(temp),args.fixtures.resolve(strict=True),args.picker)
