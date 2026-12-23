"""Profile disposable review batches against 10,000 synthetic photos, without inference."""
import sys
import tempfile
import time
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"backend"))
from app.catalogue import Catalogue
from app.people import PARAMS
from app.recognition import ReviewRequest, review_action
from app.storage import Layout, initialize


def populate(cat):
    with cat.db() as db:
        db.execute("INSERT INTO source_folders(path,path_key,display_name,identity) VALUES('test','test','test','0')")
        db.execute("""WITH RECURSIVE seq(n) AS (VALUES(1) UNION ALL SELECT n+1 FROM seq WHERE n<10000)
            INSERT INTO photos(id,path,path_key,identity,name,size,mtime_ns,status)
            SELECT n,n,n,n,n,1,1,'indexed' FROM seq""")
        db.execute("INSERT INTO photo_sources(source_id,photo_id) SELECT 1,id FROM photos")
        db.execute("INSERT INTO persons(id) SELECT id FROM photos WHERE id<=500")
        db.execute("""INSERT INTO detection_runs(id,photo_id,size,mtime_ns,version,manifest,width,height,face_count,duration_ms)
            SELECT id,id,1,1,:detector,'{}',240,240,1,0 FROM photos""",PARAMS)
        db.execute("""INSERT INTO faces(id,photo_id,person_id,x,y,width,height,confidence,detector_id,run_id,landmarks)
            SELECT id,id,CASE WHEN id<=9000 THEN (id-1)%500+1 END,0,0,100,100,.99,'test',id,'[]' FROM photos""")
        db.execute("""INSERT INTO face_embeddings(id,face_id,model_id,model_version,preprocess_version,dimensions,dtype,embedding)
            SELECT id,id,:model,:weights,:pipeline,128,'<f4',:vector FROM photos""",
            dict(PARAMS,vector=b"\x00\x00\x80\x3f"+bytes(508)))
        db.execute("""INSERT INTO clustering_runs(algorithm,config,duration_ms,processed,created,suggested)
            VALUES('test','{}',1,10000,500,1000)""")
        db.execute("""INSERT INTO match_results(embedding_id,run_id,outcome)
            SELECT id,1,CASE WHEN id<=9000 THEN 'automatic' ELSE 'candidate' END FROM photos""")
        db.execute("""INSERT INTO match_candidates(embedding_id,person_id,score)
            SELECT id,(id-1)%500+1,.6 FROM photos WHERE id>9000""")


def run(cat, count=8):
    populate(cat)
    reads, writes = [], []
    for _ in range(count):
        start = time.perf_counter()
        page = review_action(cat, ReviewRequest(op="queue"))
        reads.append((time.perf_counter()-start)*1000)
        card = page["cards"][0]
        start = time.perf_counter()
        review_action(cat, ReviewRequest(op="bulk", target=card["pid"], decision="same",
                                         ids=[item["id"] for item in card["items"]]))
        writes.append((time.perf_counter()-start)*1000)
    assert page["total"] == 1000 - 2*(count-1)
    for title, times in [("queue read", reads), ("two decisions", writes)]:
        print(title, "median/max ms", round(median(times),2), round(max(times),2))


if __name__ == "__main__":
    temp = ROOT/".cache/temp"
    temp.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=temp) as folder:
        home = Path(folder)
        install = home/"install"
        install.mkdir()
        initialize(Layout.proposed(home/"data", home/"cache"), install, home/"config")
        catalogue = Catalogue(install, home/"config")
        try:
            run(catalogue)
        finally:
            catalogue.close()
