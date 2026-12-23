"""Global person groups. The matching worker never opens an original photo."""
import io
from functools import lru_cache
import json
import time
from collections import defaultdict

from PIL import Image, ImageOps

from . import detector, embedder, previews, person_profiles as profiles
from .clustering import PROFILE_VERSION, CONSENSUS
from .correction_history import change
from .clustering import ALGORITHM, CONFIG, Sample, assign, normalized

PARAMS = dict(detector=detector.VERSION, model=embedder.VERSION[0],
              weights=embedder.VERSION[1], pipeline=embedder.VERSION[2])
ALL_FACES = """SELECT f.id, f.photo_id, f.confirmed, f.confidence, f.width, f.height,
    CASE WHEN f.confirmed OR r.outcome IN ('automatic','candidate') THEN f.person_id END AS person_id,
    e.id AS eid, coalesce(rule.state,r.outcome) AS outcome, rule.state, f.original_width, f.original_height
    FROM current_faces f JOIN face_embeddings e ON e.face_id=f.id
    LEFT JOIN face_rules rule ON rule.face_id=f.id
    LEFT JOIN match_results r ON r.embedding_id=e.id
    WHERE f.detector_version=:detector AND e.model_id=:model AND e.model_version=:weights
    AND e.preprocess_version=:pipeline AND e.embedding IS NOT NULL"""
ACTIVE = ALL_FACES + " AND coalesce(rule.state, '') != 'ignored'"
GROUPS = """SELECT p.id,coalesce(p.name,'Person '||p.id) AS name,
    count(DISTINCT a.photo_id) AS n,
    (p.is_user_named OR coalesce(p.name,'')<>'' OR max(a.confirmed)
     OR count(DISTINCT a.photo_id)>=:minimum) AS visible
    FROM active a JOIN persons p ON p.id=a.person_id GROUP BY p.id"""


def require_schema(db):
    if db.execute("PRAGMA user_version").fetchone()[0] < 5:
        raise ValueError("Enable People in Library first.")


def minimum(db):
    return int(db.execute("SELECT value FROM app_metadata WHERE key='minimum_photos'").fetchone()[0])


def snapshot(db, source=None):
    # Load a bounded set of examples per identity plus same-photo exclusions for this batch.
    params = dict(PARAMS,source=source,**CONFIG)
    fresh = db.execute("SELECT * FROM ("+ACTIVE+""") a WHERE person_id IS NULL
        AND outcome IS NULL AND (:source IS NULL OR EXISTS(SELECT 1 FROM photo_sources m
        WHERE m.photo_id=a.photo_id AND m.source_id=:source AND m.available))
        ORDER BY id LIMIT :batch""",params).fetchall()
    if not fresh:
        return []
    prefs=profiles.settings(db)
    if prefs:
        return fresh+list(profiles.representatives(db,ACTIVE,PARAMS,[r["photo_id"] for r in fresh],prefs))
    params["photos"] = json.dumps([r["photo_id"] for r in fresh])
    members = db.execute("WITH assigned AS (SELECT * FROM ("+ACTIVE+""") WHERE person_id IS NOT NULL),
        examples AS (SELECT id,row_number() OVER (PARTITION BY person_id ORDER BY id) AS n
        FROM assigned WHERE confirmed OR (min(width,height)>=:minimum_edge AND confidence>=:confidence))
        SELECT * FROM assigned WHERE id IN (SELECT id FROM examples WHERE n<=:representatives)
        OR photo_id IN (SELECT value FROM json_each(:photos)) ORDER BY id""",params)
    return fresh + list(members)


def load(db, row):
    blob = db.execute("SELECT embedding FROM face_embeddings WHERE id=?",(row["eid"],)).fetchone()[0]
    good = min(row["width"],row["height"]) >= CONFIG["minimum_edge"] and row["confidence"] >= CONFIG["confidence"]
    return Sample(row["id"],row["photo_id"],normalized(blob),good)


def compute(db, rows, build=profiles.build_profile):
    fresh = []
    groups,seen = defaultdict(list),defaultdict(set)
    prefs=profiles.settings(db)
    if prefs:
        for r in rows:
            if r["person_id"]:
                seen[r["person_id"]].add(r["photo_id"])
            else:
                fresh.append(load(db,r))
        members=profiles.profiles((r for r in rows if r["person_id"]),prefs,build)
        return fresh,members,seen
    for r in rows:
        pid = r["person_id"]
        if pid:
            seen[pid].add(r["photo_id"])
            if len(groups[pid]) < CONFIG["representatives"]:
                sample = load(db,r)
                if sample.reliable or r["confirmed"]:
                    groups[pid].append(sample)
        elif not r["outcome"] and len(fresh)<CONFIG["batch"]:
            fresh.append(load(db,r))
    return fresh, {k:v for k,v in groups.items() if v}, seen


def commit(db, rows, decisions, duration, source=None, prefs=None):
    if profiles.settings(db)!=prefs or snapshot(db,source) != rows:
        raise ValueError("Catalogue changed. Run Find People again.")
    eids = {r["id"]:r["eid"] for r in rows}
    new = sorted({pid for _,pid,_ in decisions.values() if pid<0},reverse=True)
    reviews = 0
    config={**CONFIG,**PARAMS}
    if prefs:
        config.update(preferences=prefs.model_dump(),consensus=CONSENSUS,representatives='adaptive-16')
    run = db.execute("""INSERT INTO clustering_runs(algorithm,config,duration_ms,processed,created,suggested)
        VALUES(?,?,?,?,?,?)""",(PROFILE_VERSION if prefs else ALGORITHM,json.dumps(config),duration,len(decisions),len(new),reviews)).lastrowid
    allocated = {pid:db.execute("INSERT INTO persons DEFAULT VALUES").lastrowid for pid in new}
    for face,(mode,pid,score) in decisions.items():
        pid = allocated.get(pid,pid)
        # A replacement embedding for the same face must honor earlier rejections.
        rejected = db.execute("""SELECT 1 FROM face_embeddings e JOIN match_candidates c
            ON c.embedding_id=e.id WHERE e.face_id=? AND c.person_id=? AND c.decision='different'""",
            (face,pid)).fetchone()
        if rejected:
            db.execute("INSERT INTO match_results VALUES(?,?,'different',?)",(eids[face],run,score))
            db.execute("UPDATE faces SET person_id=NULL WHERE id=? AND confirmed=0",(face,))
            continue
        db.execute("INSERT INTO match_results VALUES(?,?,?,?)",(eids[face],run,mode,score))
        if mode=="review":
            reviews += 1
            db.execute("UPDATE faces SET person_id=NULL WHERE id=? AND confirmed=0",(face,))
            db.execute("INSERT INTO match_candidates(embedding_id,person_id,score) VALUES(?,?,?)",
                       (eids[face],pid,score))
        else:
            db.execute("UPDATE faces SET person_id=? WHERE id=? AND confirmed=0",(pid,face))
    db.execute("UPDATE clustering_runs SET suggested=? WHERE id=?",(reviews,run))


class Matching:
    def __init__(self, cat):
        self.cat = cat
        self.profile = lru_cache(maxsize=512)(profiles.build_profile)
        self.running = False
        self.recheck = False
        self.message = ""

    def minimum(self,value):
        if not 1<=value<=1000000:
            raise ValueError("Choose a minimum between 1 and 1,000,000.")
        with self.cat.db() as db:
            require_schema(db)
            db.execute("UPDATE app_metadata SET value=? WHERE key='minimum_photos'",(str(value),))
        return {"minimum":value}

    def start(self):
        with self.cat.db() as db:
            require_schema(db)
            if self.running:
                return {"running":True}
            if self.cat.detection.pending:
                raise ValueError("Finish processing faces first.")
            if not db.execute("SELECT 1 FROM ("+ACTIVE+") WHERE person_id IS NULL AND outcome IS NULL LIMIT 1",PARAMS).fetchone():
                self.message = "All available embeddings have been checked."
                return {"running":False}
            self.running = True
            self.message = "Comparing saved faces…"
            self.cat.detection.worker.submit(self._work)
            return {"running":True}

    def batch(self,source,job):
        started = time.monotonic()
        with self.cat.db() as db:
            prefs=profiles.settings(db)
            rows = snapshot(db,source)
            fresh,groups,seen = compute(db,rows,self.profile)
        if not fresh:
            return 0
        decisions = assign(fresh,groups,seen,prefs.mode if prefs else 'conservative')
        with self.cat.db() as db:
            if self.cat.stopping.is_set() or not self.cat.indexer.active(db,source,job):
                return 0
            commit(db,rows,decisions,round(1000*(time.monotonic()-started)),source,prefs)
            self.recheck=True
        return len(fresh)

    def _work(self):
        total = 0
        try:
            while not self.cat.stopping.is_set():
                started = time.monotonic()
                with self.cat.db() as db:
                    prefs=profiles.settings(db)
                    rows = snapshot(db)
                    fresh,groups,seen = compute(db,rows,self.profile)
                if not fresh:
                    break
                decisions = assign(fresh,groups,seen,prefs.mode if prefs else 'conservative')
                with self.cat.db() as db:
                    if self.cat.stopping.is_set():
                        return
                    commit(db,rows,decisions,round(1000*(time.monotonic()-started)),prefs=prefs)
                    self.recheck=True
                total += len(fresh)
                self.message = f"Checked {total} new faces."
                if len(fresh)<CONFIG["batch"]:
                    break
        except Exception:
            self.message = "Matching stopped. Check the catalogue, dependencies and free space, then retry."
        finally:
            with self.cat.lock:
                self.running = False

    def page(self,page,show_all,review):
        with self.cat.db() as db:
            if db.execute("PRAGMA user_version").fetchone()[0]<5:
                return {"upgrade": True}
            params = dict(PARAMS,minimum=minimum(db),all=int(show_all),offset=(page-1)*12)
            counts = db.execute("""SELECT count(*), count(*) FILTER(WHERE person_id IS NULL AND outcome IS NULL)
                                 FROM ("""+ACTIVE+")",params).fetchone()
            unprocessed = db.execute("""SELECT count(*) FROM photos p WHERE EXISTS(
                SELECT 1 FROM photo_sources m WHERE m.photo_id=p.id)
                AND NOT EXISTS(SELECT 1 FROM detection_runs d WHERE d.photo_id=p.id AND d.active
                AND d.version=:detector AND d.size=p.size AND d.mtime_ns=p.mtime_ns)""",params).fetchone()[0]
            cte = "WITH active AS ("+ACTIVE+"), groups AS ("+GROUPS+"), listed AS ("
            if review:
                cte += """SELECT c.id,c.person_id AS pid,g.name,g.n,g.visible,a.id AS face,
                    c.decision='skip' AS skipped,c.updated_at FROM match_candidates c
                    JOIN active a ON a.eid=c.embedding_id JOIN groups g ON g.id=c.person_id
                    WHERE c.decision IN ('pending','skip') AND a.person_id IS NULL AND a.state IS NULL"""
                order = "skipped,updated_at,id"
            else:
                cte += "SELECT id,id AS pid,name,n,visible FROM groups"
                order = "n DESC,id"
            cte += ") "
            total,hidden = db.execute(cte+"""SELECT count(*) FILTER(WHERE visible OR :all),
                   count(*) FILTER(WHERE NOT visible) FROM listed""",params).fetchone()
            items = []
            for row in db.execute(cte+"SELECT * FROM listed WHERE visible OR :all ORDER BY "+order+
                                  " LIMIT 12 OFFSET :offset",params):
                samples = db.execute("SELECT id FROM ("+ACTIVE+""") WHERE person_id=:pid
                      ORDER BY confirmed DESC,confidence DESC,id LIMIT 3""",dict(params,pid=row["pid"]))
                items.append(dict(row,count=row["n"],samples=[s[0] for s in samples]))
            return dict(items=items,total=total,hidden=hidden,minimum=params["minimum"],ready=counts[0],
                        pending=counts[1],unprocessed=unprocessed,running=self.running,message=self.message,upgrade=False,modern=profiles.settings(db) is not None)

    def decide(self,cid,decision):
        with self.cat.db() as db:
            require_schema(db)
            row = db.execute("WITH active AS ("+ACTIVE+""") SELECT a.id,c.person_id,c.embedding_id
                FROM match_candidates c JOIN active a ON a.eid=c.embedding_id
                WHERE c.id=:cid AND c.decision IN ('pending','skip') AND a.person_id IS NULL AND a.state IS NULL
                AND EXISTS(SELECT 1 FROM active WHERE person_id=c.person_id)""",dict(PARAMS,cid=cid)).fetchone()
            if not row or decision not in ("same","different","skip"):
                raise ValueError("This suggestion is no longer available.")
            with change(db,{"same":"Confirm match","different":"Reject match","skip":"Skip suggestion"}[decision]):
                db.execute("UPDATE match_candidates SET decision=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(decision,cid))
                if decision=="same":
                    db.execute("UPDATE faces SET person_id=?,confirmed=1 WHERE id=?",(row["person_id"],row["id"]))
                if decision!="skip":
                    db.execute("UPDATE match_results SET outcome=? WHERE embedding_id=?",(decision,row["embedding_id"]))
            if decision=="same":
                self.recheck=True
            return {"decision":decision}

    def preview(self,face):
        def resolve():
            with self.cat.db() as db:
                require_schema(db)
                row = db.execute("WITH active AS ("+ALL_FACES+""") SELECT f.x,f.y,f.width,f.height,a.photo_id
                    FROM active a JOIN faces f ON f.id=a.id WHERE a.id=:face""",dict(PARAMS,face=face)).fetchone()
                if not row:
                    raise ValueError("Face unavailable.")
                return tuple(row)
        def render(path):
            with Image.open(path,formats=("JPEG","PNG","WEBP")) as original:
                image = ImageOps.exif_transpose(original)
                side = 1.35*max(w,h)
                if side<1 or side>2*max(image.size):
                    raise ValueError("Invalid preview dimensions.")
                # Shift edge portraits into the photo instead of padding with black.
                side = min(round(side), image.width, image.height)
                left = min(max(0, round(x+(w-side)/2)), image.width-side)
                top = min(max(0, round(y+(h-side)/2)), image.height-side)
                crop = image.crop((left,top,left+side,top+side)).convert("RGB")
                crop.thumbnail((384,384), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                crop.save(output,"JPEG",quality=85)
                return output.getvalue()

        x,y,w,h,photo = resolve()
        def validate():
            if resolve() != (x,y,w,h,photo):
                raise ValueError("Face changed. Refresh the album.")
        return previews.cached_preview(self.cat,photo,f":face:{face}:384:v2",render,validate)
