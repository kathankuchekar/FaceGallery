CREATE TABLE face_embeddings(
 id INTEGER PRIMARY KEY, face_id INTEGER NOT NULL REFERENCES faces,
 model_id TEXT NOT NULL, model_version TEXT NOT NULL, preprocess_version TEXT NOT NULL,
 dimensions INTEGER NOT NULL CHECK(dimensions=128), dtype TEXT NOT NULL CHECK(dtype='<f4'),
 embedding BLOB, failure TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CHECK((typeof(embedding)='blob' AND length(embedding)=512 AND failure IS NULL)
       OR (embedding IS NULL AND failure IS NOT NULL)),
 UNIQUE(face_id,model_id,model_version,preprocess_version));
CREATE INDEX embeddings_by_version ON face_embeddings(model_id,model_version,preprocess_version);
PRAGMA user_version=3;
