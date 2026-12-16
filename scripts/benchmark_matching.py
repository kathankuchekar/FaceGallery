"""Bounded comparison stress test. Synthetic normalized vectors only."""
from pathlib import Path
import sys
import time
import tracemalloc

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.clustering import CONFIG, Sample, closest, clusters


def benchmark(n):
    rng = np.random.default_rng(7)
    vectors = rng.standard_normal((n+CONFIG["batch"],128),dtype=np.float32)
    vectors /= np.linalg.norm(vectors,axis=1,keepdims=True)
    queries = [Sample(i,i,x) for i,x in enumerate(vectors[n:])]
    groups = {i:[Sample(i,i,x)] for i,x in enumerate(vectors[:n])}
    start = time.perf_counter()
    tracemalloc.start()
    results = closest(queries,groups)
    _,peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert len(results)==len(queries)
    print(n,"representatives,",len(queries),"new faces,",round(time.perf_counter()-start,3),
          "seconds, temporary traced peak MiB",round(peak/2**20,2))
    assert peak < 32*2**20
    assert sum(map(len,clusters(queries)))==len(queries)


if __name__=="__main__":
    for size in (1000,10000,100000):
        benchmark(size)
