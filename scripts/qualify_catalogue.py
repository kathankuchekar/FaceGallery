"""Exercise an installed backend with isolated storage and a disposable test catalogue."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.storage import Layout, initialize, restore, write_json


def snapshot(path, tables):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("pragma integrity_check").fetchone() == ("ok",)
        assert not db.execute("pragma foreign_key_check").fetchall()
        return {name: sha256(repr(db.execute("SELECT * FROM " + name +
                " ORDER BY rowid").fetchall()).encode()).hexdigest() for name in tables}


@contextmanager
def session(install, home):
    exe = install / "Backend" / "FaceGallery-Backend.exe"
    config = home / "config/bootstrap"
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("PYTHON", "FPM_", "VIRTUAL_ENV"))}
    env.update(PATH=os.environ["SystemRoot"] + r"\System32", FPM_INSTALL_DIR=str(install),
               FPM_CONFIG_DIR=str(config), FPM_DEV_HOME=str(home), OPENBLAS_NUM_THREADS="1")
    setup = subprocess.run([exe, "app.setup", install, config, home / "storage"],
                           env=env, cwd=home, stdout=subprocess.PIPE, check=True, timeout=45)
    layout = restore(install, config)
    assert json.loads(setup.stdout) == layout.wire()
    env.update(TEMP=str(layout.scratch), TMP=str(layout.scratch), TMPDIR=str(layout.scratch))
    token = secrets.token_hex(32)
    with subprocess.Popen([exe, "app.service"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          env=env, cwd=home) as child:
        try:
            child.stdin.write((json.dumps({"token": token}) + "\n").encode())
            child.stdin.flush()
            with ThreadPoolExecutor(1) as reader:
                try:
                    port = int(reader.submit(child.stdout.readline).result(timeout=45))
                except Exception:
                    child.kill()
                    raise
            client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

            def call(path, body=None, method=None):
                request = urllib.request.Request(f"http://127.0.0.1:{port}" + path,
                    data=json.dumps(body).encode() if body is not None else None, method=method,
                    headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
                with client.open(request, timeout=45) as response:
                    return json.load(response)

            assert call("/health")["status"] == "ready"
            yield call, layout
        finally:
            child.stdin.close()
            try:
                child.wait(15)
            except subprocess.TimeoutExpired:
                child.kill()
                raise
        assert child.returncode == 0


def wait_idle(call):
    for _ in range(600):
        state = call("/indexing/status")
        for job in state["jobs"]:
            if job["status"] == "paused":
                raise RuntimeError(job["reason"] or "Unexpected pause")
        if state["jobs"] and all(job["phase"] == "finished" for job in state["jobs"]):
            assert not state["failed"]
            return
        time.sleep(.2)
    raise TimeoutError("Indexing did not complete")


CORE = ("photos", "faces", "face_embeddings", "persons", "detection_runs",
        "match_results", "correction_history", "correction_changes", "face_rules")


def prepare(install, home, samples, legacy):
    config = home / "config/bootstrap"
    layout = initialize(Layout.proposed(home / "data", home / "cache"), install, config)
    target = layout.data / "catalogue.sqlite"
    if legacy:
        with closing(sqlite3.connect(legacy.as_uri() + "?mode=ro", uri=True)) as source:
            assert source.execute("pragma user_version").fetchone() == (6,)
            assert source.execute("select path from source_folders").fetchall() == [(str(samples),)]
            with closing(sqlite3.connect(target)) as db:
                source.backup(db)
                ident = json.loads((config / "bootstrap.json").read_text("utf8"))["id"]
                db.execute("UPDATE app_metadata SET value=? WHERE key='catalogue_id'", (ident,))
                db.commit()
        original = snapshot(target, CORE)
    with session(install, home) as (call, layout):
        if legacy:
            wait_idle(call)
            call("/detection/enable", {})
            backup, = (layout.data / "backups").glob("*.sqlite")
            assert original == snapshot(backup, CORE) == snapshot(target, CORE)
            state = ("source_folders", "indexing_jobs", "photo_sources", "match_candidates")
            assert snapshot(backup, state) == snapshot(target, state)
            with closing(sqlite3.connect(backup.as_uri() + "?mode=ro", uri=True)) as old, \
                    closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as new:
                assert old.execute("PRAGMA user_version").fetchone() == (6,)
                assert new.execute("PRAGMA user_version").fetchone() == (7,)
                metadata = dict(new.execute("SELECT key,value FROM app_metadata"))
                assert all(metadata[key] == value for key, value in old.execute(
                    "SELECT key,value FROM app_metadata"))
            print("Schema 6 upgrade and automatic backup verified", flush=True)
        else:
            ticket = call("/selections", {"purpose": "source", "path": str(samples)})
            call("/sources", ticket)
            for _ in range(300):
                job = call("/indexing/status")["jobs"][0]
                if job["status"] == "paused":
                    raise RuntimeError(job["reason"])
                if job["phase"] == "process" and job["done"] > 0:
                    break
                time.sleep(.05)
            assert job["phase"] == "process" and job["done"] > 0
            start = time.perf_counter()
            assert call("/indexing/control", {"job": job["job"], "action": "pause"})["status"] == "paused"
            print("Pause acknowledged in ms", round((time.perf_counter() - start)*1000), flush=True)
            call("/indexing/control", {"job": job["job"], "action": "resume"})
        wait_idle(call)
        manage = "/people/manage"
        def queued(**edit):
            assert call(manage, {"op": "submit", "token": secrets.token_hex(16),
                                 "edit": edit})["accepted"]
            for _ in range(100):
                state = call(manage, {"op": "save_status"})
                assert not state["failed"] and not state["blocked"]
                if not state["pending"]:
                    return
                time.sleep(.1)
            raise TimeoutError("Person edit did not finish")

        groups = call(manage, {"op": "browse"})["groups"]
        assert groups and call("/photos")["total"] == len(list(samples.glob("*.png")))
        pid = groups[0]["id"]
        if not legacy:
            def undo():
                latest = call(manage, {"op": "overview"})["history"][0]["id"]
                call(manage, {"op": "undo", "target": latest})

            queue = call(manage, {"op": "queue", "all": True})
            if queue["cards"]:
                card = queue["cards"][0]
                assert call(manage, {"op": "submit", "token": secrets.token_hex(16),
                             "target": card["pid"], "skipped": card["skipped"],
                             "ids": [card["items"][0]["id"]], "decision": "different"})["accepted"]
                for _ in range(100):
                    status = call(manage, {"op": "save_status"})
                    assert not status["failed"] and not status["blocked"]
                    if not status["pending"]:
                        break
                    time.sleep(.1)
                else:
                    raise TimeoutError("Review save did not finish")
                assert call(manage, {"op": "queue", "all": True})["total"] == queue["total"] - 1
                undo()
                assert call(manage, {"op": "queue", "all": True})["total"] == queue["total"]
                print("Review and undo verified", flush=True)
            count = len(call(manage, {"op": "overview"})["groups"])
            call(manage, {"op": "split", "people": [pid], "faces": [groups[0]["cover"]]})
            assert len(call(manage, {"op": "overview"})["groups"]) == count + 1
            undo()
            queued(op="merge", people=[pid, groups[1]["id"]], target=pid)
            assert len(call(manage, {"op": "overview"})["groups"]) == count - 1
            undo()
            assert len(call(manage, {"op": "overview"})["groups"]) == count
            print("Split, merge and undo verified", flush=True)
        queued(op="rename", target=pid, name="QA sample")
        assert call(manage, {"op": "browse", "search": "QA sample"})["total"] == 1
        photo = call(f"/photos?person={pid}")["items"][0]["id"]
        before = snapshot(target, CORE)
        thumbnail = f"/photos/{photo}/thumbnail"
        first = call(thumbnail)
        call("/cache", method="DELETE")
        assert first.startswith("data:image/jpeg") and first == call(thumbnail)
        assert before == snapshot(target, CORE)
        backup = call("/storage/backup", {})["name"]
        assert before == snapshot(layout.data / "backups" / backup, CORE)
        dest = home / "new storage"
        dest.mkdir()
        ticket = call("/selections", {"purpose": "storage", "path": str(dest)})
        call("/storage/change", {"op": "schedule", "ticket": ticket["ticket"]})
    write_json(home / "expected.json", before)
    print("Rename, search, thumbnail regeneration and manual backup verified", flush=True)


def reopen(install, home):
    saved = json.loads((home / "expected.json").read_text("utf8"))
    with session(install, home) as (call, layout):
        assert layout.data == home / "new storage/Data"
        wait_idle(call)
        result = call("/people/manage", {"op": "browse", "search": "QA sample"})
        assert result["total"] == 1
        print("Photos after restart", call("/photos")["total"], flush=True)
    assert saved == snapshot(layout.data / "catalogue.sqlite", CORE)
    print("Moved storage, saved identities, corrections and recognition rows verified", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("install", type=Path)
    parser.add_argument("run", help="A unique name for the disposable catalogue")
    parser.add_argument("--samples", type=Path, help="Flat public PNG portrait fixture folder")
    parser.add_argument("--legacy", type=Path, help="Disposable v6 backup of the same fixtures")
    parser.add_argument("--reopen", action="store_true")
    args = parser.parse_args()
    if not args.run.isalnum() or not __debug__:
        parser.error("Use an alphanumeric name and enable assertions")
    home = ROOT / ".cache/m10" / ("catalogue-" + args.run)
    install = args.install.resolve(strict=True)
    if not args.reopen:
        if not args.samples:
            parser.error("Provide public fixtures")
        home.mkdir()
        prepare(install, home, args.samples.resolve(strict=True),
                args.legacy.resolve(strict=True) if args.legacy else None)
    reopen(install, home)
