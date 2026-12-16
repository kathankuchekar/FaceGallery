INSERT INTO app_metadata VALUES ('minimum_photos','3');
CREATE TABLE clustering_runs(
 id INTEGER PRIMARY KEY, algorithm TEXT NOT NULL, config TEXT NOT NULL,
 started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, duration_ms INTEGER NOT NULL,
 processed INTEGER NOT NULL, created INTEGER NOT NULL, suggested INTEGER NOT NULL);
-- faces.person_id remains the sole current assignment. Existing assignments are protected.
ALTER TABLE faces ADD COLUMN confirmed INTEGER NOT NULL DEFAULT 0;
UPDATE faces SET confirmed=1 WHERE person_id IS NOT NULL;
CREATE TABLE match_results(
 embedding_id INTEGER PRIMARY KEY REFERENCES face_embeddings,
 run_id INTEGER NOT NULL REFERENCES clustering_runs,
 outcome TEXT NOT NULL, score REAL);
CREATE TABLE match_candidates(
 id INTEGER PRIMARY KEY, embedding_id INTEGER NOT NULL REFERENCES face_embeddings,
 person_id INTEGER NOT NULL REFERENCES persons, score REAL NOT NULL,
 decision TEXT NOT NULL DEFAULT 'pending' CHECK(decision IN ('pending','same','different','skip')),
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(embedding_id,person_id));
CREATE INDEX match_queue ON match_candidates(decision,person_id);
CREATE VIEW current_faces AS
 SELECT f.id,f.person_id,f.confirmed,f.photo_id,f.confidence,f.width,f.height,
        d.version AS detector_version,d.width AS original_width,d.height AS original_height
 FROM faces f JOIN detection_runs d ON f.run_id=d.id AND d.photo_id=f.photo_id
 JOIN photos p ON p.id=f.photo_id
 WHERE d.active=1 AND p.status='indexed' AND p.size=d.size AND p.mtime_ns=d.mtime_ns
 AND EXISTS(SELECT 1 FROM photo_sources m JOIN source_folders s ON s.id=m.source_id
            WHERE m.photo_id=f.photo_id AND s.enabled);
PRAGMA user_version=4;
