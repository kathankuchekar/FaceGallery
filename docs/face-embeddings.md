# Local face embeddings

SFace converts an aligned face to 128 numbers for later matching. A ready embedding says that the feature extraction succeeded. It does not establish identity or predict a match. See [People](facial-matching.md) for the separate grouping step.

## Desktop workflow

Embeddings were introduced in schema 3. New catalogues use schema 6. **Library → Enable automatic indexing → Back up and upgrade** verifies a snapshot in the selected data directory and upgrades older versions in one transaction. If verification fails, SQLite rolls back. Older app versions require the pre-upgrade backup. Until upgrade, version 2 can still view and detect faces. After the upgrade commits, automatic processing starts for registered folders.

- Choose **Detect Faces** on an unprocessed photo. The CPU worker decodes the original once, saves the YuNet run, then automatically generates embeddings for its faces. A zero-face run requires no SFace initialization.
- Choose **View Faces (N)** for a saved run. This reads status and retrieves the upright inspection preview without running either model's inference. The original must still be available. For existing detections choose **Generate missing**. **Retry missing faces** processes only unfinished, failed or incompatible records.
- Select a face row or rectangle, then **Align preview**. This uses the original and the five saved landmarks to show a temporary 112 × 112 crop. No feature extraction or database write is needed for a preview.
- Use **Detect Faces Again** only to force a new detection run. This archives prior IDs and results and generates new embeddings for the new faces. Retry missing work instead if the boxes are already correct.

## Storage and compatibility

A global face ID belongs to a specific detection run. Embeddings are keyed by that ID, model name, weight SHA-256 and an independent hash of the runtime, alignment, encoding and normalization specification. The existing YuNet manifest is unchanged. Only the active run with a matching source revision and detector version is eligible. The backend checks current source membership and file identity before reading and before each commit. Historical rows remain intact and consume storage. Future matching must restrict comparisons to compatible versions.

SQLite stores one 512-byte blob per successful embedding as 128 little-endian float32 values. Rows also include metadata and a timestamp. Invalid geometry or features produce a failure row without a blob. Each face has its own transaction. A restart clears in-memory progress and leaves completed rows ready. An interruption requires a manual retry of missing work. A missing model leaves saved detections usable.

Treat catalogues and their backups as sensitive biometric data. This application does not add database encryption. Use appropriate filesystem access controls. Cache clearing leaves embeddings in the persistent data directory. Aligned previews are handled in memory. Authenticated responses expose status and, on request, the aligned image, never raw vectors.

## Model and reproducibility

The [manifest](../backend/models/sface-manifest.json) pins the full-precision [OpenCV Zoo artifact directory](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_recognition_sface). Its README covers all files there under [Apache 2.0](../backend/models/SFace-LICENSE.txt). Retain upstream notices with redistributed weights. From the checkout root run `backend/.venv/Scripts/python.exe scripts/verify_models.py --download` to fetch missing or damaged weights after dependency installation. Omit the flag for offline checks. The app makes no runtime downloads.

The CPU path follows OpenCV's [FaceRecognizerSF API](https://docs.opencv.org/4.x/da/d09/classcv_1_1FaceRecognizerSF.html). Decode full-resolution BGR, correct EXIF once, reconstruct YuNet's 15 values in the original detector order and validate geometry. Call alignCrop and feature. Check for 128 finite values and a usable norm before L2 normalization. The automated test accepts norm error up to 1e-6 and maximum absolute component error of 1e-5 across separate model instances for the same upright pixels. These are numerical tolerances, not recognition thresholds.

On December 14, 2026 the [nine local smoke images](face-detection.md) yielded 11 detected faces. Each was processed three more times. Maximum absolute component difference was zero. Median warm alignment, extraction and normalization took 15.5 ms over 33 calls on the development CPU. This excludes decoding, weight loading, UI and storage. This small set cannot establish matching accuracy.

For the optional real-photo tests, place the [public astronaut sample](https://github.com/scikit-image/scikit-image/blob/v0.22.0/skimage/data/astronaut.png) at `.cache/m5-fixtures/Astronaut.png`. Run `backend/.venv/Scripts/python.exe -m pytest backend/tests -q` from the repository root. The desktop-process test exercises a portrait when both weights and the fixture are installed and falls back to a blank image otherwise.
