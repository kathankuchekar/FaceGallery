"""Evaluate on the local AT&T Laboratories Cambridge / ORL archive, never user files."""
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.clustering import Sample, CONFIG, clusters, assign
from app.detector import Detector
from app.embedder import Embedder


def samples():
    archive = ROOT / ".cache/att_faces.zip"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != "509d763bd2276aa054d260d7f1000e8be212738134f2f83d8ff13bc2adf1c8ec":
        raise ValueError("Unexpected AT&T evaluation archive")
    detector, recognizer = Detector(), Embedder()
    with ZipFile(archive) as photos:
        for person in range(1,41):
            for i in range(1,11):
                data = photos.read(f"s{person}/{i}.pgm")
                image = cv2.imdecode(np.frombuffer(data,np.uint8), cv2.IMREAD_COLOR)
                faces = detector.detect(image)[2]
                if len(faces) == 1:
                    x,y,w,h,c,marks = faces[0]
                    face = dict(x=x,y=y,width=w,height=h,confidence=c,landmarks=json.dumps(marks))
                    yield person, np.frombuffer(recognizer.extract(image,face),dtype="<f4")


def metrics(y, x, cutoff):
    a,b = np.triu_indices(len(y),1)
    scores = (x @ x.T)[a,b]
    same = y[a]==y[b]
    pos, neg = scores[same],scores[~same]
    if cutoff is None:
        cutoff = float(np.ceil((neg.max()+0.05)*100)/100)
    tp,fp = int((pos>=cutoff).sum()),int((neg>=cutoff).sum())
    print("faces",len(y),"pair counts",len(pos),len(neg),"genuine min/median",pos.min(),np.median(pos),
          "impostor median/max",np.median(neg),neg.max())
    print("cutoff",cutoff,"TP",tp,"FP",fp,"FMR",fp/len(neg),"FNMR",1-tp/len(pos),
          "precision",tp/max(1,tp+fp),"recall",tp/len(pos))
    batch = [Sample(i,i,v) for i,v in enumerate(x)]
    for method in ("complete","average"):
        grouped = clusters(batch,method)
        sizes = [np.bincount(y[[s.face for s in group]]) for group in grouped]
        print(method, "groups",len(sizes), "mixed",sum(np.count_nonzero(row)>1 for row in sizes),
              "purity",sum(max(row) for row in sizes)/len(y))
    decisions=assign(batch,{}, {})
    print("review",sum(mode=="review" for mode,_,_ in decisions.values()))
    assert abs(cutoff-CONFIG["accept"])<1e-6
    return cutoff


if __name__ == "__main__":
    labels, features = zip(*samples())
    y, x = np.array(labels), np.stack(features)
    calibration = y <= 20
    threshold = metrics(y[calibration],x[calibration],None)
    metrics(y[~calibration],x[~calibration],threshold)
