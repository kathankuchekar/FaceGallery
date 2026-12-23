"""ID-only review operations. Matching never opens source images."""
from collections import Counter
import hashlib
import json
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from .catalogue_storage import backup
from .clustering import CONFIG, closest, consensus
from .correction_history import change
from .people import ACTIVE, GROUPS, PARAMS, minimum
from .person_management import ID, PersonEdit, directory
from .person_profiles import Preferences, profiles, representatives, sample, settings


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    op: Literal["queue","duplicates","preferences","configure","separate","bulk","analyze","apply",
                "submit","save_status","dismiss_save","resume_saves"]
    page: int = Field(1,ge=1,le=1000000)
    all: bool = False
    ids: list[ID] = Field(default_factory=list,max_length=24)
    target: ID | None = None
    decision: Literal["same","different","skip"] | None = None
    settings: Preferences | None = None
    token: str = Field("",max_length=64)
    edit: PersonEdit | None = None
    skipped: bool | None = None


PENDING = "WITH active AS ("+ACTIVE+"), groups AS ("+GROUPS+""")
    SELECT a.*,c.id AS cid,c.person_id AS pid,c.decision,c.score,g.name,g.visible,
           e.embedding AS vector
    FROM match_candidates c JOIN active a ON a.eid=c.embedding_id
    JOIN faces f ON f.id=a.id AND f.person_id IS NULL AND f.confirmed=0
    JOIN groups g ON g.id=c.person_id JOIN face_embeddings e ON e.id=a.eid
    WHERE c.decision IN ('pending','skip') AND a.person_id IS NULL AND a.state IS NULL
    AND (g.visible OR :all)"""


def parameters(db,show=False):
    return dict(PARAMS,minimum=minimum(db),all=int(show))


def checked(db,ids,target):
    # Revalidate just the requested candidates and one active target member.
    # Avoid grouping every person or fetching biometric vectors for an edit.
    args=dict(PARAMS,pid=target,ids=json.dumps(ids))
    target_exists=db.execute("SELECT 1 FROM ("+ACTIVE+""" AND f.person_id=:pid)
        WHERE person_id=:pid LIMIT 1""",args).fetchone()
    rows=db.execute("""SELECT c.id AS cid,c.decision,a.eid,a.id
        FROM match_candidates c CROSS JOIN ("""+ACTIVE+""") a ON a.eid=c.embedding_id
        JOIN faces f ON f.id=a.id
        WHERE c.id IN (SELECT value FROM json_each(:ids)) AND c.person_id=:pid
        AND c.decision IN ('pending','skip') AND f.person_id IS NULL AND f.confirmed=0
        AND a.person_id IS NULL AND a.state IS NULL""",args).fetchall() if target_exists else []
    if not ids or len(rows)!=len(ids):
        raise ValueError("These suggestions changed. Refresh Review and select again.")
    return rows


def bulk(db,req):
    if not req.decision:
        raise ValueError("Choose a review action.")
    label={"same":"Confirm","different":"Reject","skip":"Skip"}[req.decision]
    with change(db,f"{label} {len(req.ids)} suggestions"):
        rows=checked(db,req.ids,req.target)
        if req.skipped is not None and any((r["decision"]=="skip") != req.skipped for r in rows):
            raise ValueError("These suggestions changed. Review them again.")
        for r in rows:
            db.execute("UPDATE match_candidates SET decision=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                       (req.decision,r["cid"]))
            if req.decision=="same":
                db.execute("UPDATE faces SET person_id=?,confirmed=1 WHERE id=?",(req.target,r["id"]))
            if req.decision!="skip":
                db.execute("UPDATE match_results SET outcome=? WHERE embedding_id=?",(req.decision,r["eid"]))
    return {"message":f"Saved {len(rows)} decisions."}


def queue(db,req,prefs):
    size=24
    args=parameters(db,req.all)
    total=db.execute("SELECT count(*) FROM ("+PENDING+")",args).fetchone()[0]
    order="c.decision,c.person_id,"+("c.score DESC," if prefs.strongest else "")+"c.id"
    rows=db.execute(PENDING+" ORDER BY "+order+" LIMIT :size OFFSET :offset",
                    dict(args,size=size,offset=(req.page-1)*size)).fetchall()
    sets=[]
    for r in rows:
        face=sample(r)
        # Only group mutually similar candidates from different photographs.
        for part in sets:
            leader=part[0][0]
            if (prefs.grouped and r["pid"]==leader["pid"] and r["decision"]==leader["decision"]
                and all(face.photo!=s.photo and face.vector@s.vector>=.56 for _,s in part)):
                part.append((r,face))
                break
        else:
            sets.append([(r,face)])
    cards=[]
    # Fetch reference portraits for the whole page in one query.
    targets=sorted({part[0][0]["pid"] for part in sets})
    subset=ACTIVE+" AND f.person_id IN (SELECT value FROM json_each(:targets))"
    pool=representatives(db,subset,dict(PARAMS,targets=json.dumps(targets)),[],prefs)
    known=profiles(pool,prefs)
    for part in sets:
        first,face=part[0]
        pid=first["pid"]
        refs=sorted(known.get(pid,[]),key=lambda s:float(s.vector@face.vector),reverse=True)
        if not refs:
            refs=[sample(r) for r in db.execute("SELECT a.*,e.embedding AS vector FROM ("+ACTIVE+""" AND f.person_id=:pid) a
                JOIN face_embeddings e ON a.eid=e.id WHERE a.person_id=:pid LIMIT 3""",dict(PARAMS,pid=pid))]
        cards.append(dict(pid=pid,name=first["name"],refs=[s.face for s in refs[:3]],
            skipped=first["decision"]=="skip",
            items=[dict(id=r["cid"],face=s.face,photo=s.photo) for r,s in part]))
    return dict(cards=cards,pairs=[],enabled=True,size=size,total=total)


def separate(db,ids):
    if len(set(ids))!=2 or len(ids)!=2 or not set(ids)<={g["id"] for g in directory(db)}:
        raise ValueError("Select two current groups.")
    with change(db,"Keep people separate"):
        db.execute("INSERT OR IGNORE INTO separate_people(first_id,second_id) VALUES(?,?)",sorted(ids))
    return {"message":"These two groups will stay separate."}


def duplicates(db,req,prefs):
    size=8
    result=dict(cards=[],pairs=[],enabled=prefs.duplicates,size=size,total=0)
    if not prefs.duplicates:
        return result
    threshold=minimum(db)
    listed={g["id"]:g for g in directory(db) if req.all or g["named"] or g["confirmed"] or g["count"]>=threshold}
    refs=profiles(representatives(db,ACTIVE,PARAMS,[],prefs),prefs)
    ids=sorted(set(refs)&listed.keys())
    if len(ids)<2:
        return result
    excluded={tuple(r) for r in db.execute("SELECT first_id,second_id FROM separate_people")}
    centers=np.stack([np.mean([s.vector for s in refs[pid]],axis=0) for pid in ids])
    centers/=np.maximum(np.linalg.norm(centers,axis=1,keepdims=True),1e-8)
    pairs={}
    for start in range(0,len(ids),64):
        scores=centers[start:start+64]@centers.T
        for i,row in enumerate(scores,start):
            row[i]=-1
            for j in np.argpartition(-row,min(3,len(row)-1))[:3]:
                a,b=sorted((ids[i],ids[j]))
                if row[j]<.56 or (a,b) in excluded or a==b:
                    continue
                pairs[a,b]=float(row[j])
    def card(pid):
        return dict(id=pid,name=listed[pid]["name"],count=listed[pid]["count"],
                    refs=[s.face for s in refs[pid][:3]])
    ranked=sorted(pairs,key=lambda p:(-pairs[p],p))
    result.update(total=len(pairs),pairs=[[card(a),card(b)] for a,b in ranked[(req.page-1)*size:req.page*size]])
    return result


def analyze(db,prefs):
    args=parameters(db)
    pending=db.execute(PENDING+" ORDER BY c.id",args)
    counts=Counter()
    eligible=[]
    signatures=[]
    refs=None
    while rows:=pending.fetchmany(CONFIG["batch"]):
        if refs is None:
            refs=profiles(representatives(db,ACTIVE,PARAMS,[],prefs),prefs)
        faces=[sample(r) for r in rows]
        photos=json.dumps([f.photo for f in faces])
        occupied={tuple(r) for r in db.execute("SELECT person_id,photo_id FROM ("+ACTIVE+""")
            WHERE person_id IS NOT NULL AND photo_id IN (SELECT value FROM json_each(:photos))""",dict(args,photos=photos))}
        conflicts={tuple(r) for r in db.execute("SELECT pid,photo_id FROM ("+PENDING+""")
            WHERE photo_id IN (SELECT value FROM json_each(:photos)) GROUP BY pid,photo_id HAVING count(*)>1""",
            dict(args,photos=photos))}
        for row,face,(best,top,low,runner) in zip(rows,faces,closest(faces,refs)):
            pid=row["pid"]
            if row["decision"]=="skip":
                reason="Skipped"
            elif (pid,face.photo) in occupied or (pid,face.photo) in conflicts:
                reason="Same-photo conflict"
            elif not face.reliable:
                reason="Low detection quality"
            elif best!=pid or top-runner<.09:
                reason="Competing identity"
            elif (not consensus(face,refs[pid],runner)
                  or (prefs.mode=="conservative" and low<CONFIG["accept"])):
                reason="Limited agreement"
            elif db.execute("""SELECT 1 FROM match_candidates c JOIN face_embeddings e ON c.embedding_id=e.id
                    WHERE e.face_id=? AND c.person_id=? AND c.decision='different'""",(face.face,pid)).fetchone():
                reason="Prior rejection"
            else:
                reason="Strong support"
                nearest=max(refs[pid],key=lambda s:float(s.vector@face.vector))
                eligible.append((row["cid"],face.face,pid,row["eid"],row["name"],nearest.face))
            counts[reason]+=1
            signatures.append((row["cid"],pid,reason))
    token=hashlib.sha256(json.dumps([prefs.model_dump(),signatures,eligible]).encode()).hexdigest()
    report=dict(total=sum(counts.values()),reasons=dict(counts),eligible=len(eligible),token=token,
        examples=[dict(id=c,face=f,name=name,reference=ref) for c,f,_,_,name,ref in eligible[:24]])
    return report,eligible


def apply(db,eligible):
    with change(db,f"Improve {len(eligible)} matches"):
        for _,fid,pid,eid,_,_ in eligible:
            updated=db.execute("UPDATE faces SET person_id=? WHERE id=? AND person_id IS NULL AND confirmed=0",(pid,fid))
            if updated.rowcount!=1:
                raise ValueError("Face assignments changed. Analyze again before applying.")
            db.execute("UPDATE match_results SET outcome='automatic' WHERE embedding_id=?",(eid,))


def automatic_pass(cat):
    with cat.db() as db:
        prefs=settings(db)
        if not cat.matching.recheck:
            return
        if prefs and prefs.auto and not cat.stopping.is_set():
            _,eligible=analyze(db,prefs)
            if eligible:
                apply(db,eligible)
        cat.matching.recheck=False


def review_action(cat,req):
    with cat.db() as db:
        prefs=settings(db)
        if req.op=="preferences":
            return dict(upgrade=prefs is None,settings=prefs)
        if not prefs and req.op=="save_status":
            return dict(pending=[],failed=[],blocked=False,history=[])
        if not prefs:
            raise ValueError("Back up and upgrade in Library first.")
        if req.op in ("submit","save_status","dismiss_save","resume_saves"):
            return cat.review_saves.request(db,req)
        if req.op=="configure":
            if not req.settings:
                raise ValueError("Missing preferences.")
            db.execute("UPDATE app_metadata SET value=? WHERE key='recognition'",(req.settings.model_dump_json(),))
            return {"message":"Settings saved."}
        if req.op=="queue":
            return queue(db,req,prefs)
        if req.op=="duplicates":
            key = ("duplicates", req.all, req.page)
            if key not in cat.read_cache:
                if len(cat.read_cache) >= 16:
                    cat.read_cache.clear()
                cat.read_cache[key] = duplicates(db,req,prefs)
            return cat.read_cache[key]
        if req.op=="separate":
            return separate(db,req.ids)
        if req.op=="bulk":
            result=bulk(db,req)
            if req.decision=="same":
                cat.matching.recheck=True
            return result
        report,eligible=analyze(db,prefs)
        if req.op=="analyze":
            return report
        if not eligible or req.token!=report["token"]:
            raise ValueError("Results changed. Analyze again before applying.")
        backup(cat)
        apply(db,eligible)
        return {"message":f"Applied {len(eligible)} matches. Undo is available in People."}
