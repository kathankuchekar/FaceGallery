"""Exercise real scanning, queue creation and result reuse on disposable small PNGs."""
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import time
import tracemalloc

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.catalogue import Catalogue
from app.detector import VERSION
from app.storage import initialize, Layout


def benchmark(root):
    install, config, photos = root/"install",root/"config",root/"photos"
    install.mkdir()
    photos.mkdir()
    initialize(Layout.proposed(root/"data",root/"cache"),install,config)
    cat=Catalogue(install,config)
    blob=BytesIO()
    Image.new("RGB",(32,32),"teal").save(blob,format="PNG")
    cat.indexer.boot=False
    count=0
    try:
        for n in (10,100,1000,5000,10000):
            for i in range(count,n):
                (photos/f"{i}.png").write_bytes(blob.getvalue())
            tracemalloc.start()
            start=time.perf_counter()
            cpu=time.process_time()
            if count==0:
                source=cat.register(photos)["source_id"]
            else:
                cat.rescan(source)
            finished=cat.workers.submit(lambda:None)
            latency=[]
            while not finished.done():
                tick=time.perf_counter()
                cat.photos(1,50)
                latency.append(time.perf_counter()-tick)
                time.sleep(.15)
            finished.result()
            cat.indexer.step()
            row=cat.indexer.status()["jobs"][0]
            assert row["total"]==n-count and row["processed"]==n,row
            print(n,"scan+queue seconds",round(time.perf_counter()-start,3),
                  "cpu seconds",round(time.process_time()-cpu,3),"Python peak KiB",tracemalloc.get_traced_memory()[1]//1024,
                  "max gallery read ms",round(1000*max(latency,default=0)),flush=True)
            tracemalloc.stop()
            # Synthetic completed detections isolate scan throughput from inference.
            with cat.db() as db:
                db.execute("""INSERT INTO detection_runs(photo_id,size,mtime_ns,version,manifest,width,height,face_count,duration_ms)
                    SELECT id,size,mtime_ns,?,'{}',32,32,0,0 FROM photos WHERE id>?""",(VERSION,count))
            count=n
        cat.rescan(source)
        cat.workers.submit(lambda:None).result()
        for _ in range(3):
            cat.indexer.step()
        assert cat.indexer.status()["jobs"][0]["total"]==0
        assert cat.photos(200,50)["total"]==10000 and cat.detection.detector is None
        print("10,000 unchanged results reused without inference.")
    finally:
        cat.close()


if __name__=="__main__":
    scratch=ROOT/".cache"/"temp"
    scratch.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=scratch) as folder:
        benchmark(Path(folder))
