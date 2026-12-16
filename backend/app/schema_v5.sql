CREATE TABLE person_options(
 person_id INTEGER PRIMARY KEY REFERENCES persons,
 cover INTEGER REFERENCES faces, merged_into INTEGER REFERENCES persons,
 CHECK(person_id IS NOT merged_into));
CREATE TABLE face_rules(
 face_id INTEGER PRIMARY KEY REFERENCES faces,
 state TEXT NOT NULL CHECK(state IN ('removed','ignored','uncertain')),
 previous_person INTEGER REFERENCES persons);
CREATE TABLE correction_history(
 id INTEGER PRIMARY KEY, label TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, undone INTEGER NOT NULL DEFAULT 0);
CREATE TABLE correction_changes(
 id INTEGER PRIMARY KEY, edit INTEGER NOT NULL REFERENCES correction_history,
 entity TEXT NOT NULL, guard_run INTEGER, before_json TEXT, after_json TEXT);
CREATE INDEX changes_by_edit ON correction_changes(edit,id);
CREATE INDEX face_by_assignment ON faces(person_id,photo_id);
PRAGMA user_version=5;
