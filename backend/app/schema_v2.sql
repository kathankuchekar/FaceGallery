CREATE TABLE detection_runs(
 id INTEGER PRIMARY KEY, photo_id INTEGER NOT NULL REFERENCES photos,
 size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL, version TEXT NOT NULL,
 manifest TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
 face_count INTEGER NOT NULL, duration_ms INTEGER NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, active INTEGER NOT NULL DEFAULT 1);
CREATE UNIQUE INDEX current_detection ON detection_runs(photo_id) WHERE active=1;
ALTER TABLE faces ADD COLUMN run_id INTEGER REFERENCES detection_runs;
ALTER TABLE faces ADD COLUMN landmarks TEXT;
CREATE INDEX faces_by_run ON faces(run_id);
PRAGMA user_version=2;
