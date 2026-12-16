CREATE TABLE separate_people(
 id INTEGER PRIMARY KEY, first_id INTEGER NOT NULL REFERENCES persons,
 second_id INTEGER NOT NULL REFERENCES persons,
 CHECK(first_id<second_id), UNIQUE(first_id,second_id));
CREATE TABLE face_quality(
 face_id INTEGER PRIMARY KEY REFERENCES faces,
 quality REAL NOT NULL CHECK(quality BETWEEN 0 AND 1));
INSERT INTO app_metadata VALUES('recognition','{}');
PRAGMA user_version=7;
