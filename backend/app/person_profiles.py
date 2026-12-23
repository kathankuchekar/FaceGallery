"""Versioned local appearance selection. Do not persist extra biometric vectors."""
import json
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict

from .clustering import CONFIG, Sample, normalized


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    mode: Literal["balanced","conservative"] = "balanced"
    grouped: bool = True
    learn: bool = True
    quality: bool = True
    strongest: bool = True
    duplicates: bool = True
    auto: bool = False


def settings(db):
    row=db.execute("SELECT value FROM app_metadata WHERE key='recognition'").fetchone()
    return Preferences.model_validate_json(row[0]) if row else None


def image_quality(image,face):
    """Ranking only, computed while the original is already decoded."""
    import cv2
    x,y,w,h=[int(face[k]) for k in ("x","y","width","height")]
    crop=image[max(0,y):y+h,max(0,x):x+w]
    if not crop.size or min(w,h)<1:
        return 0.
    gray=cv2.cvtColor(cv2.resize(crop,(80,80)),cv2.COLOR_BGR2GRAY)
    sharp=min(1.,cv2.Laplacian(gray,cv2.CV_32F).var()/180.)
    exposure=1-abs(float(gray.mean())-127.5)/127.5
    inside=min(1.,crop.shape[0]*crop.shape[1]/(w*h))
    angle=.5
    try:
        points=np.array(json.loads(face["landmarks"])).reshape(5,2)
        eyes=points[1]-points[0]
        center=(points[0]+points[1])/2
        offset=abs(float((points[2]-center)@eyes))/max(1.,float(eyes@eyes))
        angle=max(0.,1-2*offset)
    except (TypeError,ValueError):
        pass
    return float(np.clip((sharp+exposure+inside+angle)/4,0,1))


def sample(row):
    edge=min(row["width"],row["height"])
    valid=edge>=CONFIG["minimum_edge"] and row["confidence"]>=CONFIG["confidence"]
    pixel=row["visual"] if "visual" in row.keys() else None
    quality=(row["confidence"]+min(edge/112,1)+(pixel if pixel is not None else .5))/3
    return Sample(row["id"],row["photo_id"],normalized(row["vector"]),valid,bool(row["confirmed"]),quality)


def select(pool,prefs,available=None):
    # A single photo cannot vote twice. Penalize nearly identical burst frames.
    count=len(pool) if available is None else available
    limit=3 if count<=3 else 5 if count<=10 else 8 if count<=30 else 12 if count<=100 else 16
    ranked=sorted(pool,key=lambda s:(-int(prefs.learn and s.confirmed),
                  -s.quality if prefs.quality else 0,s.face))
    chosen=[]
    for s in ranked:
        if any(s.photo==r.photo or float(s.vector@r.vector)>.975 for r in chosen):
            continue
        chosen.append(s)
        if len(chosen)>=limit:
            break
    return chosen


def representatives(db,active,params,photos,prefs,person=None):
    # Keep a bounded shortlist for each ID plus same-photo exclusions for this batch.
    args=dict(params,**CONFIG,photos=json.dumps(photos),learn=prefs.learn,
              quality=prefs.quality,person=person)
    return db.execute("WITH assigned AS (SELECT a.*,q.quality AS visual, "
        "count(*) OVER (PARTITION BY a.person_id) AS available FROM ("+active+""") a
        LEFT JOIN face_quality q ON q.face_id=a.id
        WHERE a.person_id IS NOT NULL AND (:person IS NULL OR a.person_id=:person)),
        examples AS (SELECT id,row_number() OVER (PARTITION BY person_id ORDER BY
          (:learn * confirmed) DESC,(:quality*(confidence+min(1.,min(width,height)/112.)+coalesce(visual,.5))) DESC,
          id) AS n FROM assigned WHERE confirmed OR (min(width,height)>=:minimum_edge AND confidence>=:confidence))
        SELECT a.*,e.embedding AS vector FROM assigned a JOIN face_embeddings e ON e.id=a.eid
        WHERE a.id IN (SELECT id FROM examples WHERE n<=48)
        OR a.photo_id IN (SELECT value FROM json_each(:photos)) ORDER BY a.person_id,a.id""",args)


def build_profile(entries, learn, quality):
    pool = [sample(row) for row in entries]
    return select([s for s in pool if s.reliable or s.confirmed],
                  Preferences(learn=learn, quality=quality), entries[0]["available"])


def profiles(rows,prefs,build=build_profile):
    from itertools import groupby
    groups={}
    for pid,entries in groupby(rows,key=lambda r:r["person_id"]):
        # Immutable rows include IDs, quality, confirmations, active vectors and group size.
        # A changed shortlist automatically misses the cache.
        key = tuple(entries)
        chosen = (build if len(key) <= 48 else build_profile)(key,prefs.learn,prefs.quality)
        if chosen:
            groups[pid]=chosen
    return groups
