"""Replay labeled public faces in shuffled 24-photo batches, with no catalogue writes."""
from collections import Counter, defaultdict
from time import perf_counter
import numpy as np

from evaluate_matching import samples
from app.clustering import Sample, assign, closest, consensus
from app.person_profiles import Preferences, select


def replay(data,seed,variant):
    prefs=Preferences()
    groups=defaultdict(list)
    seen=defaultdict(set)
    pending=[]
    counts=Counter()
    order=np.random.default_rng(seed).permutation(len(data))

    def examples():
        return {pid:select(pool,prefs) if variant!="baseline" else pool[:3]
                for pid,pool in groups.items()}

    for start in range(0,len(data),24):
        batch=[Sample(int(i),int(i),data[i][1]) for i in order[start:start+24]]
        decisions=assign(batch,examples(),seen,"balanced" if variant in ("balanced","combined") else "conservative")
        def resolve(pid):
            return pid if pid>0 else start*1000-pid
        for sample in batch:
            mode,pid,_=decisions[sample.face]
            pid=resolve(pid)
            if mode=="review":
                pending.append((sample,pid))
            else:
                groups[pid].append(sample)
                seen[pid].add(sample.photo)
    refs=examples()
    if variant=="combined":
        ranks=closest([s for s,_ in pending],refs)
        for (s,pid),(best,_,_,runner) in zip(pending,ranks):
            if best==pid and consensus(s,refs[pid],runner):
                groups[pid].append(s)
                counts["resolved"]+=1
    counts["review"]=len(pending)-counts["resolved"]
    counts["groups"]=len(groups)
    for members in groups.values():
        labels=Counter(data[s.face][0] for s in members)
        counts["mixed"]+=int(len(labels)>1)
        counts["wrong"]+=len(members)-max(labels.values())
    return counts


if __name__=="__main__":
    held=[(p,v) for p,v in samples() if p>20]
    assert len(held)==200
    for variant in ("baseline","adaptive","balanced","combined"):
        results=[]
        start=perf_counter()
        for seed in range(5):
            results.append(replay(held,seed,variant))
        print(variant,dict(sum(results,Counter())),"reviews by order",[c["review"] for c in results],
              "mixed",sum(c["mixed"] for c in results),"seconds",round(perf_counter()-start,3))
