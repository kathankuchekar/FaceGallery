"""Capture only edited metadata on this transaction's private SQLite connection."""
import json
import sqlite3
from contextlib import contextmanager

# The first column is always the primary key. No image or embedding fields.
FIELDS = {
    "separate_people": ("id","first_id","second_id"),
    "persons": ("id","name","is_user_named"),
    "person_options": ("person_id","cover","merged_into"),
    "faces": ("id","person_id","confirmed"),
    "face_rules": ("face_id","state","previous_person"),
    "match_candidates": ("id","person_id","decision","updated_at"),
    "match_results": ("embedding_id","outcome"),
}


@contextmanager
def change(db, label):
    db.execute("BEGIN IMMEDIATE")
    edit = db.execute("INSERT INTO correction_history(label) VALUES(?)",(label,)).lastrowid
    modern = db.execute("PRAGMA user_version").fetchone()[0]>=7
    for table, columns in FIELDS.items():
        if table=="separate_people" and not modern:
            continue
        before = "json_array("+",".join("OLD."+c for c in columns)+")"
        after = "json_array("+",".join("NEW."+c for c in columns)+")"
        guard = "NULL"
        if table in ("faces","face_rules"):
            guard = f"""(SELECT d.id FROM faces f JOIN detection_runs d ON d.id=f.run_id
                         WHERE d.active AND f.id=NEW.{columns[0]})"""
        if table == "match_candidates":
            guard = """(SELECT d.id FROM face_embeddings e JOIN faces f ON f.id=e.face_id
                        JOIN detection_runs d ON d.id=f.run_id
                        WHERE d.active AND e.id=NEW.embedding_id)"""
        for op,left,right in (("UPDATE",before,after),("INSERT","NULL",after),("DELETE",before,"NULL")):
            db.execute(f"""CREATE TEMP TRIGGER track_{table}_{op} AFTER {op} ON main.{table}
                WHEN {left} IS NOT {right} BEGIN
                INSERT INTO correction_changes(edit,entity,guard_run,before_json,after_json)
                VALUES({edit},'{table}',{guard.replace("NEW.", "OLD.") if op=="DELETE" else guard},{left},{right}); END""")
    yield
    if not db.execute("SELECT 1 FROM correction_changes WHERE edit=?",(edit,)).fetchone():
        raise ValueError("Nothing changed.")


def history(db):
    return [dict(r) for r in db.execute("""SELECT id,label,created_at FROM correction_history
        WHERE undone=0 ORDER BY id DESC LIMIT 50""")]


def undo(db, expected):
    db.execute("BEGIN IMMEDIATE")
    latest = db.execute("SELECT max(id) FROM correction_history WHERE undone=0").fetchone()[0]
    if not latest or latest != expected:
        raise ValueError("Only the latest change can be undone. Refresh history.")
    conflict = "These records have changed since the edit. Undo stopped to protect later work."
    for table,guard,old,new in db.execute("""SELECT entity,guard_run,before_json,after_json FROM correction_changes
                                      WHERE edit=? ORDER BY id DESC""",(latest,)):
        fields = FIELDS[table]
        before = json.loads(old) if old else None
        after = json.loads(new) if new else None
        key = (after or before)[0]
        columns = ",".join(fields)
        where = f"WHERE {fields[0]}=?"
        row = db.execute(f"SELECT {columns} FROM {table} {where}",(key,)).fetchone()
        if (list(row) if row else None) != after:
            raise ValueError(conflict)
        if guard and not db.execute("SELECT 1 FROM detection_runs WHERE id=? AND active",(guard,)).fetchone():
            raise ValueError(conflict)
        try:
            if before is None:
                db.execute(f"DELETE FROM {table} {where}",(key,))
            elif after is None:
                params = ",".join("?" for _ in fields)
                db.execute(f"INSERT INTO {table}({columns}) VALUES({params})",before)
            else:
                changes = ",".join(f"{c}=?" for c in fields[1:])
                db.execute(f"UPDATE {table} SET {changes} {where}",(*before[1:],key))
        except sqlite3.IntegrityError as exc:
            raise ValueError(conflict) from exc
    db.execute("UPDATE correction_history SET undone=1 WHERE id=?",(latest,))
