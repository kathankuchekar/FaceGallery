"""Aggregate timings only. Optional read-only source, isolated temporary catalogue."""
from pathlib import Path
import argparse
import sys
import tempfile
import time
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"backend"))
from app.catalogue import Catalogue
from app.indexing import Control, Preferences
from app.storage import Layout, initialize
from app.previews import thumbnail
from app.person_management import directory


def timings(operation, count):
    elapsed = []
    for i in range(count):
        start = time.perf_counter()
        operation(i)
        elapsed.append((time.perf_counter()-start)*1000)
    return [round(median(elapsed),2), round(sorted(elapsed)[int(.95*(count-1))],2)]


def synthetic(cat):
    with cat.db() as db:
        db.execute("INSERT INTO source_folders(path,path_key,display_name,identity) VALUES('sample','sample','sample','0')")
        db.executemany("""INSERT INTO photos(path,path_key,identity,name,size,mtime_ns,status)
            VALUES(?,?,'0',?,100,1,'indexed')""",
            ((str(i),str(i),f"{50000-i:06}.jpg") for i in range(50000)))
        db.execute("INSERT INTO photo_sources(source_id,photo_id) SELECT 1,id FROM photos")
    for page in (1,500,1000):
        print("50k rows, page",page,"median/p95 ms",timings(lambda _: cat.photos(page,50),20),flush=True)


def real(cat, source, mode):
    print("Worker mode", mode, flush=True)
    cat.indexer.control(Control(action="settings", settings=Preferences(mode=mode)))
    start = time.perf_counter()
    cat.indexer.boot = False
    cat.register(source)
    cat.workers.submit(lambda:None).result()
    print("scan seconds",round(time.perf_counter()-start,3),flush=True)
    ids = [item["id"] for item in cat.photos(1,50)["items"] if item["status"]=="indexed"]
    if not ids:
        raise ValueError("No readable images")
    for kind in ("cold","warm"):
        print(kind,"thumbnail median/p95 ms",timings(lambda i: thumbnail(cat,ids[i]),len(ids)),flush=True)
    start = time.perf_counter()
    cpu = time.process_time()
    for _ in range(100000):
        cat.indexer.step()
        with cat.db() as db:
            job = db.execute("SELECT status,phase,done FROM indexing_jobs ORDER BY id DESC LIMIT 1").fetchone()
        if job["status"]!="complete" or cat.indexer.warning:
            raise RuntimeError("Benchmark interrupted")
        if job["phase"]=="finished":
            break
    else:
        raise RuntimeError("Benchmark did not finish")
    elapsed = time.perf_counter()-start
    with cat.db() as db:
        counts = [db.execute("SELECT count(*) FROM "+table).fetchone()[0] for table in
                  ("photos","detection_runs","face_embeddings","persons","match_candidates","processing_errors")]
        print("failure categories", [tuple(row) for row in db.execute(
            "SELECT reason,count(*) FROM processing_errors GROUP BY reason")])
        print("photos/runs/vectors/groups/reviews/errors",counts,"seconds",round(elapsed,2),
              "CPU s",round(time.process_time()-cpu,2),"photos/min",round(counts[1]*60/elapsed),
              "faces/min",round(counts[2]*60/elapsed))
        print("directory median/p95 ms",timings(lambda _:directory(db),20))
        groups = directory(db)
    if groups:
        print("album median/p95 ms",timings(lambda _:cat.photos(1,50,groups[0]["id"]),20))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source",type=Path)
    parser.add_argument("--mode", choices=["Eco", "Balanced", "Performance"], default="Balanced")
    args = parser.parse_args()
    scratch = ROOT/".cache"/"temp"
    scratch.mkdir(exist_ok=True,parents=True)
    if args.source and scratch.resolve().is_relative_to(args.source.resolve()):
        parser.error("Choose a source outside benchmark storage")
    with tempfile.TemporaryDirectory(dir=scratch) as temp:
        root = Path(temp)
        install = root/"install"
        install.mkdir()
        initialize(Layout.proposed(root/"state",root/"cache"),install,root/"config")
        cat = Catalogue(install,root/"config")
        try:
            real(cat,args.source.resolve(strict=True),args.mode) if args.source else synthetic(cat)
        finally:
            cat.close()
