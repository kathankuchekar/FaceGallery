BEGIN IMMEDIATE;
CREATE TABLE app_metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE source_folders(
 id INTEGER PRIMARY KEY, path TEXT NOT NULL, path_key TEXT NOT NULL UNIQUE,
 display_name TEXT NOT NULL, identity TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
 recursive INTEGER NOT NULL DEFAULT 1, added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 last_scanned_at TEXT, scan_status TEXT NOT NULL DEFAULT 'queued', available INTEGER NOT NULL DEFAULT 1);
CREATE TABLE indexing_jobs(
 id INTEGER PRIMARY KEY, source_id INTEGER REFERENCES source_folders ON DELETE SET NULL,
 status TEXT NOT NULL, started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, finished_at TEXT,
 processed INTEGER NOT NULL DEFAULT 0, changed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE photos(
 id INTEGER PRIMARY KEY, path TEXT NOT NULL, path_key TEXT UNIQUE, identity TEXT NOT NULL,
 name TEXT NOT NULL, size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL,
 width INTEGER, height INTEGER, format TEXT, status TEXT NOT NULL);
CREATE TABLE photo_sources(
 source_id INTEGER NOT NULL REFERENCES source_folders ON DELETE CASCADE,
 photo_id INTEGER NOT NULL REFERENCES photos, last_seen_scan_id INTEGER REFERENCES indexing_jobs,
 available INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(source_id, photo_id));
CREATE INDEX memberships_by_photo ON photo_sources(photo_id);
CREATE INDEX photos_by_identity ON photos(identity);
CREATE INDEX jobs_by_source ON indexing_jobs(source_id,id);
CREATE TABLE persons(id INTEGER PRIMARY KEY, name TEXT, is_user_named INTEGER NOT NULL DEFAULT 0);
CREATE TABLE faces(id INTEGER PRIMARY KEY, photo_id INTEGER NOT NULL REFERENCES photos,
 person_id INTEGER REFERENCES persons, x REAL NOT NULL, y REAL NOT NULL, width REAL NOT NULL,
 height REAL NOT NULL, confidence REAL NOT NULL, detector_id TEXT NOT NULL,
 embedding BLOB, model_id TEXT, preprocess_version TEXT);
CREATE INDEX faces_by_photo ON faces(photo_id);
CREATE INDEX faces_by_person ON faces(person_id);
CREATE INDEX faces_by_model ON faces(model_id);
PRAGMA user_version=1;
