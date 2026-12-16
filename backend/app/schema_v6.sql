ALTER TABLE indexing_jobs ADD COLUMN phase TEXT NOT NULL DEFAULT 'discover';
ALTER TABLE indexing_jobs ADD COLUMN total INTEGER NOT NULL DEFAULT 0;
ALTER TABLE indexing_jobs ADD COLUMN done INTEGER NOT NULL DEFAULT 0;
ALTER TABLE indexing_jobs ADD COLUMN reason TEXT NOT NULL DEFAULT '';
ALTER TABLE indexing_jobs ADD COLUMN manual INTEGER NOT NULL DEFAULT 0;
UPDATE indexing_jobs SET phase='finished' WHERE status='complete';
CREATE TABLE pending_photos(
 job INTEGER REFERENCES indexing_jobs ON DELETE CASCADE,
 photo INTEGER REFERENCES photos, PRIMARY KEY(job,photo));
CREATE TABLE processing_errors(
 photo INTEGER PRIMARY KEY REFERENCES photos, size INTEGER NOT NULL,
 stamp INTEGER NOT NULL, reason TEXT NOT NULL);
CREATE INDEX members_by_scan ON photo_sources(last_seen_scan_id,photo_id);
CREATE INDEX active_runs ON detection_runs(photo_id,active,version);
INSERT INTO app_metadata VALUES('indexing','{}');
PRAGMA user_version=6;
