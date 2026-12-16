"""Reconcile manual choices only for an unambiguous, unchanged detection."""
from collections import Counter


def prior_faces(db, photo):
    return db.execute("""SELECT f.id,f.x,f.y,f.width,f.height,f.person_id,f.confirmed,pers.is_user_named AS named,
        r.state,r.previous_person,o.person_id AS cover_for,
        d.size=p.size AND d.mtime_ns=p.mtime_ns AS unchanged,
        EXISTS(SELECT 1 FROM match_candidates c JOIN face_embeddings e ON e.id=c.embedding_id
               WHERE e.face_id=f.id AND c.decision='different') AS rejected
        FROM faces f JOIN photos p ON p.id=f.photo_id JOIN detection_runs d ON d.id=f.run_id
        LEFT JOIN persons pers ON pers.id=f.person_id
        LEFT JOIN face_rules r ON r.face_id=f.id LEFT JOIN person_options o ON o.cover=f.id
        WHERE p.id=? AND d.id=(SELECT max(id) FROM detection_runs WHERE photo_id=p.id AND face_count>0)""",(photo,)).fetchall()


def overlap(a,b):
    def length(axis,extent):
        return max(0,min(a[axis]+a[extent],b[axis]+b[extent])-max(a[axis],b[axis]))
    intersection = length("x","width")*length("y","height")
    return intersection/max(1,a["width"]*a["height"]+b["width"]*b["height"]-intersection)


def reconcile(db, prior, run):
    current = db.execute("SELECT * FROM faces WHERE run_id=?",(run,)).fetchall()
    candidates = {f["id"]:[old for old in prior if overlap(f,old)>=.35] for f in current}
    counts = Counter(old["id"] for options in candidates.values() for old in options)
    protected = [r for r in prior if r["confirmed"] or r["named"] or r["state"] or r["rejected"] or r["cover_for"]]
    if not protected:
        return
    for face in current:
        options = candidates[face["id"]]
        old = options[0] if len(options)==1 else None
        certain = (old and old["unchanged"] and counts[old["id"]]==1 and overlap(old,face)>=.80)
        if certain and old not in protected:
            continue
        if not certain:
            # Never infer a manual identity from a changed original or ambiguous geometry.
            db.execute("INSERT INTO face_rules VALUES(?,'uncertain',NULL)",(face["id"],))
            continue
        if old["confirmed"] or old["named"] or old["cover_for"]:
            db.execute("UPDATE faces SET person_id=?,confirmed=1 WHERE id=?",(old["person_id"],face["id"]))
        if old["cover_for"]:
            db.execute("UPDATE person_options SET cover=? WHERE person_id=?",(face["id"],old["cover_for"]))
        if old["state"] or (old["rejected"] and not old["confirmed"]):
            db.execute("INSERT INTO face_rules VALUES(?,?,?)",
                       (face["id"],old["state"] or "removed",old["previous_person"]))
