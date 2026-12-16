"""Deterministic CPU grouping. No all-library distance matrix."""
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

ALGORITHM = "sface-complete-v1"
CONFIG = dict(accept=.51, review=.40, margin=.06, representatives=3, batch=256, block=512,
              minimum_edge=24, confidence=.85)


@dataclass
class Sample:
    face: int
    photo: int
    vector: np.ndarray
    reliable: bool = True
    confirmed: bool = False
    quality: float = .5


def normalized(blob):
    if len(blob) != 512:
        raise ValueError("Unexpected embedding size.")
    v = np.frombuffer(blob, dtype="<f4")
    n = np.linalg.norm(v)
    if not np.isfinite(n) or n <= 1e-10:
        raise ValueError("Invalid embedding. Check the catalogue.")
    return v / n


def clusters(samples, linkage="complete"):
    if len(samples) < 2:
        return [[s] for s in samples]
    if len(samples) > CONFIG["batch"]:
        raise ValueError("Matching batch too large.")
    from sklearn.cluster import AgglomerativeClustering
    x = np.stack([s.vector for s in samples])
    distances = np.clip(1 - x @ x.T, 0, 2)
    photos = np.array([s.photo for s in samples])
    distances[photos[:,None] == photos] = 2
    np.fill_diagonal(distances, 0)
    labels = AgglomerativeClustering(n_clusters=None, metric="precomputed", linkage=linkage,
        distance_threshold=1-CONFIG["accept"]).fit_predict(distances)
    groups = defaultdict(list)
    for sample,label in zip(samples,labels):
        groups[int(label)].append(sample)
    return list(groups.values())


def closest(samples, groups):
    """Rank by best representative. Keep the lowest supporting score and the runner-up."""
    if not samples:
        return []
    x = np.stack([s.vector for s in samples])
    best = [(None,-2.,-2.,-2.) for _ in samples]
    ids = sorted(groups)
    for offset in range(0,len(ids),CONFIG["block"]):
        part = ids[offset:offset+CONFIG["block"]]
        vectors = [groups[pid] for pid in part]
        starts = np.cumsum([0]+[len(v) for v in vectors[:-1]])
        scores = x @ np.stack([s.vector for group in vectors for s in group]).T
        high = np.maximum.reduceat(scores,starts,axis=1)
        low = np.minimum.reduceat(scores,starts,axis=1)
        for i,row in enumerate(high):
            j = int(row.argmax())
            candidate = float(row[j])
            row[j] = -2
            pid,top,worst,second = best[i]
            if candidate > top:
                best[i] = part[j],candidate,float(low[i,j]),max(top,float(row.max()))
            else:
                best[i] = pid,top,worst,max(second,candidate)
    return best


CONSENSUS = dict(best=.66,support=.59,margin=.09,average=.50)
PROFILE_VERSION = "sface-consensus-v2"


def consensus(s,refs,runner):
    if not s.reliable or len(refs)<2:
        return False
    scores=sorted((float(s.vector@r.vector) for r in refs),reverse=True)
    return (scores[0]>=CONSENSUS["best"] and scores[1]>=CONSENSUS["support"]
            and scores[0]-runner>=CONSENSUS["margin"]
            and sum(scores)/len(scores)>=CONSENSUS["average"])


def assign(samples, groups, seen, mode="conservative"):
    """Negative IDs denote provisional groups for the caller to allocate transactionally."""
    decisions, novel = {}, []
    matches = closest(samples,groups)
    contenders = defaultdict(int)
    for s,(pid,score,_,_) in zip(samples,matches):
        if score >= CONFIG["accept"]:
            contenders[pid,s.photo] += 1
    for s,(pid,score,low,second) in zip(samples,matches):
        if pid is None or score < CONFIG["review"] or s.photo in seen[pid]:
            novel.append(s)
        elif (s.reliable and contenders[pid,s.photo] == 1 and
              ((low>=CONFIG["accept"] and score-second>=CONFIG["margin"]) or
               (mode=="balanced" and consensus(s,groups[pid],second)))):
            decisions[s.face] = ("automatic",pid,score)
        else:
            decisions[s.face] = ("review",pid,score)

    batches = clusters([s for s in novel if s.reliable])
    single = [g[0] for g in batches if len(g)==1] + [s for s in novel if not s.reliable]
    created = {}
    for group in sorted((g for g in batches if len(g)>1),key=lambda g:g[0].face):
        pid = -len(created)-1
        created[pid] = group[:CONFIG["representatives"]]
        seen[pid] = {s.photo for s in group}
        for s in group:
            decisions[s.face] = ("automatic",pid,float(min(s.vector @ a.vector for a in group)))
    # Isolated faces stay hidden. A borderline match is a suggestion only.
    for s,(pid,score,_,_) in zip(single,closest(single,created)):
        if pid and score >= CONFIG["review"] and s.photo not in seen[pid]:
            decisions[s.face] = ("review",pid,score)
        else:
            decisions[s.face] = ("candidate",-len(created)-1,None)
            created[-len(created)-1] = [s]
    return decisions
