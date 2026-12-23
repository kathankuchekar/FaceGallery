"""ID-only authenticated queries and transactional People corrections."""
import json
import unicodedata
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .people import ALL_FACES, ACTIVE, PARAMS, minimum, require_schema
from .correction_history import change, history, undo

ID = Annotated[int,Field(strict=True,ge=1,le=2**53-1)]


class ManagementRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["overview","browse","album","faces","rename","merge","move","split","remove",
                "ignore","restore","cover","undo","summary"]
    people: list[ID] = Field(default_factory=list,max_length=500)
    faces: list[ID] = Field(default_factory=list,max_length=10000)
    target: ID | None = None
    candidates: list[ID] = Field(default_factory=list,max_length=24)
    fromPerson: ID | None = None
    name: str = Field(default="",max_length=120)
    mode: Literal["all","any","unassigned","ignored","group"] = "all"
    search: str = Field("",max_length=256)
    sort: Literal["count","new","az","za"] = "count"
    filter: Literal["all","named","unnamed"] = "all"
    all: bool = False
    page: int = Field(1,ge=1,le=10000000)


def directory(db):
    return [dict(r) for r in db.execute("WITH active AS ("+ACTIVE+""")
        SELECT p.id,coalesce(p.name,'Person '||p.id) AS name,p.name IS NOT NULL AS named,
        count(DISTINCT a.photo_id) AS count, max(a.confirmed) AS confirmed,
        coalesce(max(CASE WHEN o.cover=a.id THEN a.id END),min(a.id)) AS cover,
        max(CASE WHEN o.cover=a.id THEN 1 ELSE 0 END) AS custom
        FROM persons p JOIN active a ON a.person_id=p.id
        LEFT JOIN person_options o ON o.person_id=p.id
        WHERE o.merged_into IS NULL GROUP BY p.id ORDER BY count DESC,p.id""",PARAMS)]


def summary(db, people):
    params = dict(PARAMS,ids=json.dumps(people))
    row = db.execute("WITH active AS ("+ACTIVE+"""), chosen AS (
        SELECT * FROM active WHERE person_id IN (SELECT value FROM json_each(:ids)))
        SELECT count(DISTINCT photo_id) AS photos,count(*) AS faces,
        (SELECT count(*) FROM (SELECT photo_id FROM chosen GROUP BY photo_id
         HAVING count(DISTINCT person_id)>1)) AS shared,
        (SELECT count(DISTINCT source_id) FROM photo_sources WHERE photo_id IN
         (SELECT photo_id FROM chosen)) AS sources FROM chosen""",params).fetchone()
    return dict(row)


def list_faces(db, req):
    condition = {"group":"a.person_id=:target","ignored":"a.state='ignored'",
        "unassigned":"a.person_id IS NULL AND coalesce(a.state,'')!='ignored'"}.get(req.mode)
    if not condition:
        raise ValueError("Select a face list.")
    params = dict(PARAMS,target=req.target,offset=(req.page-1)*48)
    source = " FROM ("+ALL_FACES+") a JOIN photos p ON p.id=a.photo_id WHERE "+condition
    total = db.execute("SELECT count(*)"+source,params).fetchone()[0]
    rows = db.execute("""SELECT a.id,a.photo_id,p.name,a.state,a.confirmed"""+source+
                      " ORDER BY a.id LIMIT 48 OFFSET :offset",params)
    return {"total":total,"items":[dict(row) for row in rows]}


def name_of(raw):
    name = unicodedata.normalize("NFC",raw.strip())
    if any(unicodedata.category(ch)=="Cc" for ch in name):
        raise ValueError("Use a single line for the name.")
    return name or None


def merge(db, req, people):
    if req.target not in people or len(people)<2:
        raise ValueError("Choose at least two people and a surviving ID.")
    others = json.dumps([p for p in people if p!=req.target])
    params = (req.target,others)
    if db.execute("PRAGMA user_version").fetchone()[0]>=7:
        # Keep prior separations in force when a group acquires a new surviving ID.
        for first,second in db.execute("SELECT first_id,second_id FROM separate_people").fetchall():
            if (first in people) != (second in people):
                other=second if first in people else first
                db.execute("INSERT OR IGNORE INTO separate_people(first_id,second_id) VALUES(?,?)",
                           sorted((req.target,other)))
    # Keep the retired names and IDs for history. Move even disconnected memberships.
    db.execute("""UPDATE faces SET person_id=?,confirmed=1 WHERE person_id IN
        (SELECT value FROM json_each(?))""",(req.target,json.dumps(people)))
    db.execute("""UPDATE face_rules SET previous_person=? WHERE previous_person IN
        (SELECT value FROM json_each(?))""",params)
    for pid in people:
        if pid==req.target:
            continue
        db.execute("""INSERT INTO person_options(person_id,merged_into) VALUES(?,?)
            ON CONFLICT(person_id) DO UPDATE SET cover=NULL,merged_into=excluded.merged_into""",
            (pid,req.target))
        for row in db.execute("SELECT * FROM match_candidates WHERE person_id=?",(pid,)).fetchall():
            duplicate = db.execute("""SELECT * FROM match_candidates WHERE person_id=? AND embedding_id=?""",
                                   (req.target,row["embedding_id"])).fetchone()
            if not duplicate:
                db.execute("UPDATE match_candidates SET person_id=? WHERE id=?",(req.target,row["id"]))
            elif row["decision"]=="different" and duplicate["decision"] in ("pending","skip"):
                db.execute("UPDATE match_candidates SET decision='different' WHERE id=?",(duplicate["id"],))


def correct_faces(db,req,name):
    ids = set(req.faces)
    if not ids:
        raise ValueError("Select at least one face.")
    rows = db.execute("SELECT * FROM ("+ALL_FACES+") WHERE id IN (SELECT value FROM json_each(:ids))",
                      dict(PARAMS,ids=json.dumps(sorted(ids)))).fetchall()
    if len(rows)!=len(ids) or any((r["state"]=="ignored") != (req.op=="restore") for r in rows):
        raise ValueError("Face selection changed. Refresh and select again.")
    if not req.people and req.op in ("move","split","ignore") and any(r["person_id"] for r in rows):
        raise ValueError("Face assignments changed. Select again.")
    if req.candidates:
        from .recognition import checked
        if req.op!="move" or req.people!=[req.fromPerson] or req.target==req.fromPerson:
            raise ValueError("Choose another group.")
        selected=checked(db,req.candidates,req.fromPerson)
        if {r["id"] for r in selected}!=ids:
            raise ValueError("Review selection changed.")
    elif req.people and any(r["person_id"] not in req.people for r in rows):
        raise ValueError("Face assignments changed. Select again.")
    if req.op=="cover":
        if len(rows)!=1 or rows[0]["person_id"]!=req.target or not req.target:
            raise ValueError("Select one face from this album.")
        db.execute("""INSERT INTO person_options(person_id,cover) VALUES(?,?)
            ON CONFLICT(person_id) DO UPDATE SET cover=excluded.cover""",(req.target,rows[0]["id"]))
        return req.target
    target = None
    if req.op=="split":
        target = db.execute("INSERT INTO persons(name,is_user_named) VALUES(?,?)",(name,int(bool(name)))).lastrowid
    if req.op=="move":
        if not req.target or any(r["person_id"]==req.target for r in rows):
            raise ValueError("Choose a different person.")
        target = req.target
    for row in rows:
        fid = row["id"]
        if req.op=="remove" and not row["person_id"]:
            raise ValueError("This face is already unassigned.")
        db.execute("UPDATE person_options SET cover=NULL WHERE cover=?",(fid,))
        db.execute("UPDATE faces SET person_id=?,confirmed=? WHERE id=?",(target,int(target is not None),fid))
        if target:
            db.execute("DELETE FROM face_rules WHERE face_id=?",(fid,))
        else:
            state = "ignored" if req.op=="ignore" else "removed"
            db.execute("""INSERT INTO face_rules VALUES(?,?,?) ON CONFLICT(face_id)
                DO UPDATE SET state=excluded.state,previous_person=coalesce(excluded.previous_person,previous_person)""",
                (fid,state,row["person_id"]))
    return target


class PersonEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    op: Literal["rename", "merge"]
    target: ID
    people: list[ID] = Field(default_factory=list, max_length=500)
    name: str = Field(default="", max_length=120)


def apply_person_edit(db, req):
    """One transaction shared by inline edits and the durable save worker."""
    people = sorted(set(req.people))
    if not req.target:
        raise ValueError("Select a person.")
    name = name_of(req.name)
    label = "Rename person" if req.op == "rename" else "Merge people"
    with change(db, label):
        # Validate only the requested IDs against the same active rows as directory().
        wanted = set(people) | {req.target}
        params = dict(PARAMS, ids=json.dumps(sorted(wanted)))
        available = db.execute("WITH active AS (" + ACTIVE + """
            AND f.person_id IN (SELECT value FROM json_each(:ids)))
            SELECT DISTINCT p.id FROM persons p JOIN active a ON a.person_id=p.id
            LEFT JOIN person_options o ON o.person_id=p.id
            WHERE o.merged_into IS NULL""", params)
        if wanted != {row[0] for row in available}:
            raise ValueError("Person is no longer available. Refresh People.")
        if req.op == "merge":
            merge(db, req, people)
        if name or req.op == "rename":
            db.execute("UPDATE persons SET name=?,is_user_named=? WHERE id=?",
                       (name, int(bool(name)), req.target))
    return {"message": "Saved · " + label, "person": req.target}


def manage(cat,req):
    people = sorted(set(req.people))
    with cat.db() as db:
        require_schema(db)
        if req.op=="browse":
            if "directory" not in cat.read_cache:
                cat.read_cache["directory"] = directory(db)
            groups = cat.read_cache["directory"]
            threshold = minimum(db)
            visible = [g for g in groups if req.all or g["named"] or g["confirmed"] or g["count"]>=threshold]
            text = req.search.casefold()
            result = [g for g in visible if
                      (req.filter=="all" or bool(g["named"])==(req.filter=="named"))
                      and text in (g["name"]+" #"+str(g["id"])).casefold()]
            if req.sort=="new":
                result.sort(key=lambda g:-g["id"])
            elif req.sort in ("az","za"):
                result.sort(key=lambda g:g["name"].casefold(),reverse=req.sort=="za")
            start=(req.page-1)*48
            return dict(groups=result[start:start+48],total=len(result),visible=len(visible),
                        hidden=len(groups)-len(visible),minimum=threshold,history=history(db))
        if req.op=="overview":
            return dict(groups=directory(db),minimum=minimum(db),history=history(db))
        if req.op=="album":
            if not people or req.mode not in ("all","any"):
                raise ValueError("Choose at least one person.")
            return cat.photos(req.page,50,people=people,match_all=req.mode=="all")
        if req.op=="summary":
            return summary(db,people)
        if req.op=="faces":
            return list_faces(db,req)
        if req.op=="undo":
            undo(db,req.target)
            cat.matching.recheck=False
            return {"message":"Last change undone."}
        if req.op in ("rename", "merge"):
            result = apply_person_edit(db, req)
            if req.op == "merge":
                cat.matching.recheck = True
            return result
        name = name_of(req.name)
        labels = {"split":"Create person",
                  "move":"Move faces","ignore":"Ignore faces","remove":"Unassign faces",
                  "restore":"Restore to unassigned","cover":"Change cover"}
        label = labels[req.op]
        if req.faces:
            label += f" ({len(set(req.faces))})"
        target = req.target
        with change(db,label):
            available = {r["id"] for r in directory(db)}
            if not set(people)<=available or (target and target not in available):
                raise ValueError("Person is no longer available. Refresh People.")
            target = correct_faces(db,req,name)
        if req.op in ("move","split"):
            cat.matching.recheck=True
        return {"message":"Saved · "+label,"person":target}
