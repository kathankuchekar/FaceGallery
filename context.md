# Face Photo Management Application --- Project Context & Build Guide

**Document purpose:** A single source of truth for the product goal,
architecture, technology choices, face-processing pipeline,
implementation sequence, and engineering rules.

**Status:** Architecture decisions are recorded below. This is an
implementation guide, not a claim that the application has already been
built or benchmarked.

------------------------------------------------------------------------

## 1. Project overview

Build a **local-first desktop application for organizing a personal
photo collection by the people appearing in the photos**.

The application scans folders selected by the user, finds faces,
computes a numerical representation (an embedding) for each detected
face, groups likely matches, and provides a user interface for reviewing
and correcting those groups.

The app should be able to handle large collections without freezing the
interface. Indexing must run in the background, results should be cached
in a local database, and users must be able to correct automatic
grouping decisions.

### Product goals

1.  Maintain one reference-based catalogue across any number of user-selected source folders. Adding a source at any time scans that source and extends the existing catalogue.
2.  Detect zero or more faces in each image.
3.  Align each detected face using facial landmarks.
4.  Generate an embedding for each aligned face.
5.  Compare embeddings and group likely instances of the same person.
6.  Show people and their associated photos in a responsive desktop
    interface.
7.  Let users rename people and manually merge, split, or reassign
    groups.
8.  Persist indexing progress and results so the application does not
    need to reprocess the entire library on every launch.
9.  Keep photo processing local. The proposed backend binds only to the
    local machine and is not intended to expose a network service to
    other devices.

### Non-goals for the first release

-   Cloud synchronization or cloud-based face processing.
-   Training a face-recognition neural network from scratch.
-   Automatic identity claims without user review.
-   A multi-user server.
-   GPU-only processing.
-   Editing the original photos.

The app should treat automatic face grouping as a suggestion. Users
remain in control of names and corrections.

------------------------------------------------------------------------

## 2. Decisions already made

These are the decisions to follow unless the project owner explicitly
changes them.

  -----------------------------------------------------------------------
  Area                                Decision
  ----------------------------------- -----------------------------------
  Product                             Local-first desktop photo/face
                                      organizer

  Distribution intent                 Open-source

  Hardware target                     CPU-only baseline

  Desktop shell                       Tauri 2

  Frontend                            React + TypeScript

  Frontend styling                    Tailwind CSS + shadcn/ui

  Large-list rendering                TanStack Virtual

  Frontend state/data                 Zustand and TanStack Query

  Backend                             Python + FastAPI

  Computer vision                     OpenCV

  Face detector                       YuNet

  Face embedder                       SFace

  Model execution for first version   OpenCV DNN on CPU (Option 1)

  Database                            SQLite

  Packaging direction                 Tauri desktop bundle plus packaged
                                      Python backend

  Indexing                            Background, incremental, resumable
  -----------------------------------------------------------------------

### Important inference-runtime decision

**Option 1 is locked in:** use OpenCV's own DNN-backed APIs for both
models:

-   `cv2.FaceDetectorYN` for YuNet.
-   `cv2.FaceRecognizerSF` for SFace.

Use the CPU backend/target. Do **not** add ONNX Runtime just for these
two models in the first version. The model files are ONNX, but OpenCV
loads and runs them. This keeps the initial inference stack simpler.

The architecture should still isolate model execution behind a small
interface so another runtime can be evaluated later if measured
performance or a new model justifies it. Do not maintain two inference
engines without a demonstrated need.

------------------------------------------------------------------------

## 3. Technology stack

### 3.1 Desktop shell

**Tauri 2.x**

Responsibilities:

-   Package the desktop application for supported operating systems.
-   Host the React frontend in a native desktop window.
-   Provide the application lifecycle and desktop integration.
-   Launch and supervise the local Python backend, or coordinate with a
    sidecar executable.
-   Keep the app local-first.

Use Tauri's current v2 configuration and plugin APIs. Do not copy Tauri
v1 examples into a v2 project without checking compatibility.

### 3.2 Frontend

  Technology         Purpose
  ------------------ ----------------------------------------------------
  React 19.x         Component-based UI
  TypeScript 5.x     Type safety
  Vite               Frontend development/build tooling
  Tailwind CSS       Utility-first styling
  shadcn/ui          Accessible UI primitives and components
  TanStack Virtual   Virtualized photo/person grids
  TanStack Query     API requests, caching, loading/error states
  Zustand            Small global UI state, selection, dialogs, filters
  Tauri 2 API        Desktop integration

Use compatible stable patch releases when creating the project. Commit
the package-manager lockfile. Major/minor versions above are the
intended technology baseline, not a claim that a specific patch release
has already been tested with this application.

### 3.3 Backend

  Technology      Purpose
  --------------- ----------------------------------------
  Python 3.11.x   Backend runtime baseline
  FastAPI         Local HTTP API
  Uvicorn         ASGI server
  Pydantic        Request/response validation
  SQLite          Persistent metadata and face index
  OpenCV 4.x      Image processing, YuNet, SFace
  NumPy           Embedding arrays and vector operations
  scikit-learn    Initial clustering algorithms
  Pillow          Optional image metadata/format support
  PyInstaller     Bundle Python backend as an executable

Use a virtual environment for development. Pin exact tested Python
package versions in a lockfile or fully pinned requirements file before
releases. Do not install both `opencv-python` and
`opencv-contrib-python` variants into the same environment; they share
the `cv2` namespace. For a headless backend, choose one compatible
headless distribution and verify that it exposes `FaceDetectorYN` and
`FaceRecognizerSF`.

### 3.4 Model files

  -----------------------------------------------------------------------
  Role                    Model                   Output
  ----------------------- ----------------------- -----------------------
  Face detection          YuNet                   Face bounding box,
                                                  confidence, five
                                                  landmarks

  Face recognition        SFace                   128-dimensional face
                                                  embedding
  -----------------------------------------------------------------------

Model artifacts are separate from application code. Store them in a
predictable application model directory and record:

-   Model name.
-   Model file name.
-   Upstream repository.
-   Upstream commit or release/tag used.
-   Model file SHA-256 checksum.
-   License and attribution text.
-   Expected input dimensions and preprocessing.
-   Application-side model version identifier.

**Do not silently download an unpinned "latest" model during every
build.** Select a known OpenCV Zoo revision, commit it in project
documentation, verify the files, and retain the relevant license
notices. The exact upstream model artifact revision and SHA-256 values
must be filled in when the model files are selected and downloaded; they
have not been established in the discussion and must not be fabricated.

### 3.5 Licensing

The intended distribution is open-source. The YuNet model directory
identifies its model license as MIT; the SFace model directory
identifies Apache 2.0. Preserve the license and attribution files
corresponding to the exact model artifacts included in the release.

Also audit licenses for:

-   OpenCV and its selected Python wheel.
-   Python and all Python dependencies.
-   React, Tauri, and frontend dependencies.
-   Any icons, fonts, UI assets, and sample images.
-   Any optional codecs or platform-specific libraries.

A repository's code license does not automatically establish the license
of every model weight or downloaded asset. Before publishing binaries,
verify the exact model artifact and dependency licenses. Include a
`THIRD_PARTY_NOTICES.md` file.

------------------------------------------------------------------------

## 4. High-level architecture

The application has three main layers:

1.  **Desktop/frontend layer:** Tauri + React + TypeScript.
2.  **Local API/backend layer:** Python + FastAPI.
3.  **Storage and processing layer:** SQLite, image files, model files,
    OpenCV, NumPy, and scikit-learn.

The frontend communicates with FastAPI over loopback HTTP. The Python
service performs scanning, image processing, detection, alignment,
embedding generation, similarity calculations, and database operations.

### Data flow

``` text
User selects photo folders
          |
          v
React UI (Tauri desktop window)
          |
          | Local HTTP request
          v
FastAPI backend
          |
          v
Indexing job / background worker
          |
          v
Discover photos and inspect file metadata
          |
          v
OpenCV image loading and preprocessing
          |
          v
YuNet face detection
          |
          v
Face landmark-based alignment
          |
          v
SFace embedding generation (128D)
          |
          v
Normalize/store embedding + face metadata
          |
          v
Similarity search and clustering
          |
          v
SQLite persons/faces/photos records
          |
          v
React people grid, photo grid, review and correction UI
```

### Reference-based catalogue

All registered sources share one logical photo catalogue, one embedding index partitioned by compatible model/preprocessing versions, and one person database. Source membership controls discovery, availability and file access. It never partitions identity. A person's album returns distinct matching photos across every registered directory, including when several faces or overlapping roots reference one photo. Adding a root matches new faces against existing global people and preserves person IDs, names and confirmed merges, splits and reassignments.

SQLite records the locations of original photos. Indexing must never import, move, edit, or duplicate originals into a managed library. Only generated thumbnails and, if needed, reduced face crops belong in the application cache. Exclude internal data and cache directories from discovery even when a registered root contains them.

### Storage locations and ownership

Resolve storage once in native startup configuration. Pass a typed layout to desktop services and the Python sidecar before they open databases, log files or temporary files. React displays locations and requests picker-mediated changes. Each service receives the directories it needs. Keep machine-specific paths out of source, package manifests and the database schema.

| Location | Contents and selection |
| --- | --- |
| Installation | Windows installer offers a destination picker, including another drive. Install executable, sidecar and bundled resources here. Upgrades and uninstall must preserve user data. |
| Persistent data | First launch asks for a writable local directory. It owns the global SQLite catalogue and side files, embeddings, person groups, corrections, registrations, jobs, settings and database backups. Keep bounded, redacted diagnostic logs in a dedicated subdirectory. |
| Regenerable cache | First launch separately selects this directory. It owns generated photo thumbnails, face previews and other rebuildable images. No authoritative records belong here. |
| Temporary processing | Use a distinct app-owned scratch directory on a selected volume, e.g. a sibling of the cache. Direct backend workers, decoder spill files and sidecar temp settings here. Clean only owned, abandoned job files. |
| Photo sources | User-selected read-only originals. Scanning and browsing must never make a second full-resolution library. |

Offer distinct app-owned Data and Cache directories under a writable per-user location by default. Show the resolved paths and available bytes before confirmation and allow independent choices on other drives. When the default volume is low, offer a suitable writable alternate volume before creating bulk files. Validate volume availability, writability and space. Keep managed directories disjoint after resolving links and junctions. Prevent cache clear or migration from reaching install, source, data or scratch files; exclude internal roots from scans even if the user selects their parent.

Keep only a small, atomically written per-user bootstrap record at a predictable OS configuration location. It identifies the active data directory and records any pending migration; the selected data directory owns full application settings. If the data drive is missing, offer reconnect or explicit recovery and keep its identity intact. Never silently initialize an empty catalogue on C:.

Plan WebView2 profile placement before creating the main webview. Use a dedicated app-owned runtime profile on the selected volume, outside the image-cache clearing scope. Use a lightweight native first-run picker if needed to choose storage before webview creation. Check the actual Tauri/WebView2 combination and the installed sidecar, including extraction if the chosen packaging mode needs it. The small bootstrap, installer registration, shared WebView2 runtime/updates, OS installer staging, and OS-managed diagnostics can use the Windows profile or system drive. Measure and document actual system-drive writes for the release, including first launch, update and uninstall. A custom install directory alone cannot establish where those writes land. [WebView2 user data folders](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/user-data-folder)

### Unified storage (Milestone 9.1)

Recommend the writable installation volume on first launch, using the checkout's Git-ignored local-data directory for development builds. Existing users can choose the recommended parent or a custom local folder for Data, ImageCache, Scratch and WebView2 together. Advanced settings allow each location to change independently. Apply a confirmed move only on a full restart under the catalogue lock before creating the WebView or starting indexing. Retain old copies for explicit verified cleanup. Keep only startup configuration and a short-lived pending move record in the OS configuration directory. See [storage migration](docs/storage.md).

### Settings > Storage

Show installation, data, cache, temporary and source locations, per-category usage, and free space per distinct volume. Offer Change Data Directory, Change Cache Directory, a maximum image-cache size, and Clear Cache. Serialize cache changes with generators and readers. Rebuild entries lazily after switching or clearing the cache. Enforce the size limit by evicting regenerable entries. Before expensive writes, check capacity on the actual target volume; on a disk-full write, roll back partial work, pause the affected job with a recoverable status, and offer retry after space is available.

For a data move, acquire an exclusive migration lock, pause workers and drain writers. Preflight the destination, including room for staging and backups. Snapshot SQLite consistently using its backup API, include other durable files and existing backups, and copy to a fresh app-owned staging directory. Verify the destination with SQLite integrity and foreign-key checks, schema version, counts and stable IDs, plus a manifest/checksums for copied files. Reopen and validate the staged catalogue before switching the bootstrap pointer atomically. Retain the old directory for rollback. Journal the migration phases so interruption before cutover uses the old catalogue, and a failure after cutover can recover without discarding subsequent writes. Resume writers only after successful activation. Never overwrite an unrelated destination or delete the old copy as part of cutover. [SQLite online backup](https://sqlite.org/backup.html)

### Windows actions on an original

- **Open Original Photo** and double-clicking a thumbnail invoke the same Tauri command with a photo ID. Rust asks the authenticated catalogue service for the current path and eligible source memberships. Immediately before the action, verify the resolved target is an existing regular file of a supported image type under an enabled, registered root. Check resolved path components, including junctions and symlinks, and the source's recursion policy. Reject stale membership, a different mounted volume, or an unavailable file.
- Delegate the validated file to its default Windows association through the Unicode Shell API, such as `ShellExecuteExW` with the default verb. Pass the file as a path argument. The initial release uses the associated application for full-size viewing. **Show in File Explorer** is a recommended sibling action using the same validation and native item selection.
- **Copy Image File** uses a separate ID-only Rust command. Publish the original path as a Unicode Windows Shell file list (`CF_HDROP` with `DROPFILES`) and specify the preferred drop effect `DROPEFFECT_COPY`. Explorer performs the copy when the user pastes. The app offers no cut operation. Pixel and text clipboard formats cannot satisfy this action. Report clipboard contention, missing associations, or unavailable files with an actionable message.
- Scope native actions to the trusted desktop window. Do not expose a generic open-path, clipboard-path, or shell-command interface to React. Python owns catalogue lookup and never launches a frontend-supplied path.

Windows API references: [default file associations](https://learn.microsoft.com/en-us/windows/win32/shell/launch) and [Shell clipboard formats](https://learn.microsoft.com/en-us/windows/win32/shell/clipboard).

### Local API access controls

-   Bind the API to `127.0.0.1`, not `0.0.0.0`.
-   Use a random per-run local API token or equivalent local
    authentication.
-   Require the token for API requests that read or mutate the photo
    index.
-   Do not expose the service to the LAN.
-   Restrict CORS to the app's expected local frontend origin(s).
-   Validate paths and reject requests that attempt to access arbitrary
    files outside user-selected roots, except for explicitly supported
    file-selection workflows.
-   Do not log authentication tokens or unnecessary personal photo
    paths.
-   Treat filenames, image metadata, and API input as untrusted data.

The exact Tauri-to-sidecar startup and token handoff should be
implemented using supported Tauri 2 APIs. Never hardcode a reusable
secret into the frontend bundle.

------------------------------------------------------------------------

## 5. Repository layout

Use a monorepo so frontend, backend, model documentation, and packaging
instructions stay together.

``` text
face-photo-manager/
├── README.md
├── CONTEXT.md
├── THIRD_PARTY_NOTICES.md
├── LICENSE
├── .gitignore
├── .editorconfig
│
├── apps/
│   └── desktop/
│       ├── package.json
│       ├── package-lock.json
│       ├── vite.config.ts
│       ├── tsconfig.json
│       ├── index.html
│       ├── src/
│       │   ├── app/
│       │   ├── components/
│       │   │   ├── layout/
│       │   │   ├── photos/
│       │   │   ├── people/
│       │   │   ├── indexing/
│       │   │   └── common/
│       │   ├── pages/
│       │   ├── hooks/
│       │   ├── lib/
│       │   │   ├── api.ts
│       │   │   └── query-client.ts
│       │   ├── stores/
│       │   ├── types/
│       │   └── main.tsx
│       └── src-tauri/
│           ├── Cargo.toml
│           ├── tauri.conf.json
│           ├── capabilities/
│           └── src/
│
├── backend/
│   ├── pyproject.toml
│   ├── requirements.lock
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── api/
│   │   │   ├── photos.py
│   │   │   ├── persons.py
│   │   │   ├── indexing.py
│   │   │   └── health.py
│   │   ├── core/
│   │   │   ├── security.py
│   │   │   ├── paths.py
│   │   │   └── logging.py
│   │   ├── db/
│   │   │   ├── connection.py
│   │   │   ├── schema.sql
│   │   │   └── repositories/
│   │   ├── services/
│   │   │   ├── scanner.py
│   │   │   ├── image_loader.py
│   │   │   ├── detector.py
│   │   │   ├── aligner.py
│   │   │   ├── embedder.py
│   │   │   ├── matcher.py
│   │   │   ├── clustering.py
│   │   │   ├── thumbnails.py
│   │   │   └── indexing_service.py
│   │   ├── workers/
│   │   │   └── indexing_worker.py
│   │   └── schemas/
│   ├── models/
│   │   ├── face_detection_yunet/
│   │   └── face_recognition_sface/
│   └── tests/
│       ├── test_detector.py
│       ├── test_aligner.py
│       ├── test_embedder.py
│       ├── test_matcher.py
│       ├── test_clustering.py
│       ├── test_api.py
│       └── fixtures/
│
├── scripts/
│   ├── download_models.py
│   ├── verify_models.py
│   └── build_backend.py
│
└── docs/
    ├── architecture.md
    ├── database.md
    ├── model-evaluation.md
    └── packaging.md
```

Do not commit user photo libraries, generated thumbnails, SQLite
databases, embeddings, API tokens, or temporary indexing files.

------------------------------------------------------------------------

## 6. Face-processing pipeline

This section is the central technical workflow. Keep each stage in a
separate Python service so it can be tested independently.

### Stage 1 --- Discover images

-   Accept one or more user-selected root folders.
-   Recursively discover supported image formats.
-   Start with JPEG, PNG, and WebP; add HEIC/RAW only after choosing and
    testing appropriate decoders and their licenses.
-   Record absolute or canonical file path, file size, modification
    time, and a stable file identity/hash strategy.
-   Skip files that have not changed since the last successful index.
-   Handle unreadable, corrupt, or partially written files without
    terminating the entire scan.

Do not load every full-resolution image into RAM. Use a bounded work
queue and process a limited number of images concurrently.

### Stage 2 --- Load and prepare image

-   Read the image with OpenCV.
-   Handle EXIF orientation correctly.
-   Convert channel order correctly when moving between OpenCV BGR and
    any RGB-based code.
-   Keep original dimensions for UI coordinate mapping.
-   Create a detection-sized working image when appropriate.
-   Preserve a mapping between resized detection coordinates and
    original image coordinates.

### Stage 3 --- Detect faces with YuNet

Use OpenCV's `cv2.FaceDetectorYN`.

Conceptual initialization:

``` python
detector = cv2.FaceDetectorYN.create(
    model_path,
    "",
    (input_width, input_height),
    score_threshold,
    nms_threshold,
    top_k,
    cv2.dnn.DNN_BACKEND_OPENCV,
    cv2.dnn.DNN_TARGET_CPU,
)
```

Set the detector input size to match the image supplied to it. The exact
thresholds must be configurable and tuned using the evaluation set
rather than treated as universal constants.

YuNet returns face detections containing a bounding box, confidence, and
five landmarks. Save the coordinates in original-photo coordinate space
after reversing any resize scale.

Potential issue: tiny faces in group photos may be missed. Evaluate
higher-resolution and tiled detection before deciding to increase
thresholds or replace the detector.

### Stage 4 --- Align each face

Use the five landmarks from YuNet to align the face to the reference
geometry expected by SFace.

-   Use the SFace/OpenCV alignment API where possible
    (`FaceRecognizerSF.alignCrop`).
-   Do not simply crop a rectangular box and assume that is equivalent
    to alignment.
-   Keep the original bounding box for drawing overlays and locating the
    face in the source photo.
-   Reject degenerate detections with invalid or unusable landmarks.

### Stage 5 --- Generate embeddings with SFace

Use OpenCV's `cv2.FaceRecognizerSF`.

Conceptual usage:

``` python
recognizer = cv2.FaceRecognizerSF.create(
    model_path,
    "",
    cv2.dnn.DNN_BACKEND_OPENCV,
    cv2.dnn.DNN_TARGET_CPU,
)

aligned_face = recognizer.alignCrop(image, face_detection)
embedding = recognizer.feature(aligned_face)
```

Verify the exact Python signatures against the installed OpenCV version.
The example illustrates the intended API flow; adapt to the actual
installed binding.

SFace produces a 128-dimensional feature vector. Store the vector as a
compact binary float array or another explicitly versioned
representation. Record the model identifier and preprocessing version
with it.

Do not compare embeddings generated by different models or incompatible
preprocessing pipelines.

### Stage 6 --- Compare faces

For the first version, use cosine similarity or the matching metric
recommended by the selected SFace/OpenCV implementation. Be consistent
about normalization and metric direction.

For normalized vectors:

``` text
cosine_similarity(a, b) = dot(a, b)
```

If using cosine distance:

``` text
cosine_distance(a, b) = 1 - cosine_similarity(a, b)
```

Higher cosine similarity means more similar; lower cosine distance means
more similar.

Important:

-   Do not copy a universal threshold from a tutorial.
-   Build a labeled validation set from representative photos.
-   Measure false matches and missed matches.
-   Choose conservative defaults because merging two different people is
    costly to correct.
-   Expose manual review and correction in the UI.

### Stage 7 --- Cluster faces into people

Start with agglomerative clustering because it is a reasonable initial
fit for an offline collection and is consistent with the clustering
approach discussed in the FaceNet paper.

The FaceNet paper provides the embedding-space concept: faces of the
same identity should be close in Euclidean space, while different
identities should be separated. It discusses verification,
nearest-neighbor recognition, and clustering, including an
agglomerative-clustering example for personal photos.

Use the paper as an algorithmic foundation, not as evidence that a
current commercial photo product uses the same model or complete
architecture.

Clustering design rules:

-   Cluster only embeddings from the same model/preprocessing version.
-   Use a calibrated distance threshold or carefully selected clustering
    parameters.
-   Do not assume k-means is ideal when the number of people is unknown.
-   Keep uncertain or isolated faces in an "unassigned"/review state.
-   Make clustering repeatable and versioned.
-   Do not overwrite manual user corrections without an explicit policy.

For large collections, avoid recomputing every pairwise distance on
every launch. Add an incremental matching strategy and measure memory
use before scaling to the full library.

------------------------------------------------------------------------

## 7. Database design

Use SQLite as the durable local index. Enable foreign keys. Use
transactions for multi-record operations. Add indexes for common
queries.

A practical initial schema:

### `source_folders` and `photo_sources`

`source_folders` stores `id`, canonical `path`, a unique path comparison key, `display_name`, `enabled`, `recursive`, `added_at`, `last_scanned_at` (last complete successful pass), and `scan_status`. Track volume/directory identity where supported. Keep availability separate from whether the user has enabled the source. Registering the same directory through an equivalent path returns its existing registration. Adding a distinct nested root is valid.

`photo_sources(source_id, photo_id, last_seen_scan_id, availability)` has foreign keys and a composite primary key on the two IDs. Index the reverse lookup by photo ID. A parent and child source can both reference one photo, one set of detections, and one set of corrections. Use a membership query that returns each photo once when paginating the catalogue.

Removing a source revokes its authorization immediately. In one transaction retire its registration, invalidate its jobs, and detach its memberships. A worker must check the registration and scan generation before committing results. Keep a photo visible through its remaining memberships. Hide last-source photos from the active catalogue while retaining identity and corrections for possible reconnection. Removal never performs filesystem deletion. An offline drive retains its registration and memberships.

### `photos`

Use one photo ID per canonical file location in the unified catalogue. Store an OS-appropriate path comparison key and, where available, volume and file identity to recognize unambiguous renames. Distinct copies may have identical bytes. A content hash alone cannot establish that an original moved.

  Column            Type                   Notes
  ----------------- ---------------------- -------------------------------
  `id`              INTEGER PRIMARY KEY    Internal ID
  `path`            TEXT UNIQUE NOT NULL   Canonical path
  `file_size`       INTEGER                Change detection
  `modified_at`     REAL                   Filesystem timestamp
  `content_hash`    TEXT                   Optional stronger identity
  `width`           INTEGER                Original width
  `height`          INTEGER                Original height
  `format`          TEXT                   File type
  `indexed_at`      REAL                   Last successful indexing time
  `status`          TEXT                   pending/processing/done/error
  `error_message`   TEXT                   Optional failure reason

### `persons`

Person IDs span all registered sources. Links to faces and user-confirmed corrections must survive a scan of another source.

  Column            Type                  Notes
  ----------------- --------------------- ----------------------------
  `id`              INTEGER PRIMARY KEY   Person/group ID
  `name`            TEXT                  Nullable until named
  `created_at`      REAL                  Creation time
  `updated_at`      REAL                  Last update
  `is_user_named`   INTEGER               Preserve manual naming
  `is_hidden`       INTEGER               Optional hide/archive flag

### `faces`

  -------------------------------------------------------------------------
  Column                  Type                    Notes
  ----------------------- ----------------------- -------------------------
  `id`                    INTEGER PRIMARY KEY     Face ID

  `photo_id`              INTEGER NOT NULL        FK to photos

  `person_id`             INTEGER                 Nullable for unassigned

  `x`                     REAL                    Bounding-box x in
                                                  original coordinates

  `y`                     REAL                    Bounding-box y

  `width`                 REAL                    Bounding-box width

  `height`                REAL                    Bounding-box height

  `confidence`            REAL                    Detector confidence

  `embedding`             BLOB NOT NULL           128D float vector

  `model_id`              TEXT NOT NULL           E.g. SFace
                                                  artifact/version

  `preprocess_version`    TEXT NOT NULL           Alignment/normalization
                                                  version

  `created_at`            REAL                    Index time
  -------------------------------------------------------------------------

### `indexing_jobs`

  Column              Type                  Notes
  ------------------- --------------------- ----------------------------------------
  `id`                INTEGER PRIMARY KEY   Job ID
  `source_id`         INTEGER               FK to the registered source
  `status`            TEXT                  queued/running/paused/completed/failed
  `total_files`       INTEGER               Known count
  `processed_files`   INTEGER               Progress
  `failed_files`      INTEGER               Failures
  `started_at`        REAL                  Start time
  `updated_at`        REAL                  Progress update

### `app_metadata`

Store schema version, active detector ID, active embedder ID,
preprocessing version, and clustering configuration version.

### Required indexes and constraints

-   Unique index on `photos.path`.
-   Index on `faces.photo_id`.
-   Index on `faces.person_id`.
-   Index on `faces.model_id`.
-   Foreign key from `faces.photo_id` to `photos.id`.
-   Foreign key from `faces.person_id` to `persons.id`, with an
    intentional deletion policy.

For a merge, reassign all faces from one person to the surviving person
in a single transaction. For a split, create a new person and reassign
the selected faces transactionally. Preserve an audit trail or undo
mechanism if feasible.

Do not store the full original photo in SQLite. Store its path and
metadata. Store thumbnails in a cache directory with deterministic keys.

------------------------------------------------------------------------

## 8. Backend API

Use FastAPI routers grouped by feature. Validate every request with
Pydantic. Return consistent error objects.

Initial endpoints:

  -------------------------------------------------------------------------------
  Method                  Endpoint                        Purpose
  ----------------------- ------------------------------- -----------------------
  `GET`                   `/health`                       Backend health and
                                                          version

  `GET`                   `/photos`                       Paginated photo listing

  `GET`                   `/photos/{photo_id}`            Photo details

  `GET`                   `/persons`                      List people/groups

  `GET`                   `/persons/{person_id}`          Person details

  `GET`                   `/persons/{person_id}/photos`   Photos containing that
                                                          person

  `POST`                  `/persons/rename`               Rename a person

  `POST`                  `/persons/merge`                Merge one or more
                                                          groups

  `POST`                  `/persons/split`                Move selected faces
                                                          into a new group

  `GET`                   `/indexing/status`              Current and recent
                                                          indexing status

  `GET`                   `/sources`                      Registered sources and scan/availability status
  `POST`                  `/sources`                      Register a trusted picker selection and queue its initial scan
  `POST`                  `/sources/{id}/rescan`          Queue or return this source's active scan
  `DELETE`                `/sources/{id}`                 Remove registration from the catalogue

  `POST`                  `/indexing/pause`               Pause a running job

  `POST`                  `/indexing/resume`              Resume a paused job

  `POST`                  `/indexing/cancel`              Cancel a job safely
  -------------------------------------------------------------------------------

Use pagination for photo and person lists. Do not return all records for
a large library in one response.

### Example response shape

``` json
{
  "items": [],
  "page": 1,
  "page_size": 100,
  "total": 0
}
```

### API design notes

-   Keep long-running indexing out of the request/response lifecycle.
-   Registration consumes a short-lived, single-use picker selection issued through the trusted native layer. Bind it to the session. Folder management and rescans use source IDs. Scope status and job controls to job IDs so pausing one source cannot pause another by accident.
-   Registration and rescan return a source ID and job ID promptly. A repeated registration returns the existing source without starting a duplicate scan.
-   The frontend polls `/indexing/status` initially; Server-Sent Events
    or WebSockets can be considered later if polling is inadequate.
-   Use stable IDs, not array positions.
-   Serve cached thumbnails by photo ID. Native commands resolve originals privately for open, copy, and reveal.
-   Do not return raw embeddings to the frontend unless there is a
    concrete reason.
-   Make merge/split operations transactional and validate all IDs.

------------------------------------------------------------------------

## 9. Frontend application structure and UX

The interface should make it easy to browse photos, inspect people, and
correct mistakes.

### Main views

1.  **Library / All Photos**
    -   Grid of thumbnails.
    -   Pagination or virtual scrolling.
    -   Folder/library status.
    -   Double-click and **Open Original Photo** use the Windows default application. Offer **Copy Image File** on every photo and, where supported, **Show in File Explorer**. Explain unavailability on affected items.
    -   Filters and sorting.
2.  **People**
    -   Grid of person cards.
    -   Representative face thumbnail.
    -   Person name or "Unknown person".
    -   Number of associated photos/faces.
    -   Open a person to view their photos.
3.  **Person detail**
    -   Photos containing the selected person.
    -   Face instances and photo context.
    -   Rename action.
    -   Merge with another person.
    -   Split selected faces into another person/group.
    -   Remove incorrect face assignments.
4.  **Indexing**
    -   Selected folders.
    -   Current job state.
    -   Progress and processed/failed counts.
    -   Pause/resume/cancel actions.
    -   Error details that help users recover.
5.  **Review / Unassigned faces**
    -   Faces not confidently assigned.
    -   Possible matching people.
    -   Confirm or reject suggested matches.

### Performance requirements

**Source Folders** belongs in settings or the sidebar. List every registration with its display name, location, last successful scan, and current status. Offer Add Folder, Rescan Folder, and Remove Folder from Catalogue. Distinguish an unavailable or disconnected source from an empty scan. Explain that removing a source only changes catalogue membership.

-   Use TanStack Virtual for long photo and face grids.
-   Render thumbnails, not full-resolution images, in the grid.
-   Load thumbnails lazily.
-   Cache thumbnails on disk.
-   Avoid one API call per visible card; use paginated/batched data.
-   Keep expensive image processing out of React render functions.
-   Keep selection, dialogs, and transient UI state in Zustand.
-   Use TanStack Query for server state, caching, retries, and
    invalidation.
-   Show loading, empty, and error states explicitly.
-   Keep indexing status responsive even while the backend is busy.

The original project goal includes smooth browsing of 10,000+ images and
60+ FPS as a target. Treat this as a performance goal to measure, not a
guarantee. Profile on actual target hardware and tune virtualization,
thumbnail sizes, and concurrency.

------------------------------------------------------------------------

## 10. Indexing worker and incremental processing

The indexer must be resumable and must not hold the entire collection in
memory.

Recommended worker flow:

1.  User selects folder(s).
2.  Backend validates paths and creates an indexing job.
3.  Scanner enumerates candidate image files.
4.  Compare path, size, modification time, and optionally content hash
    with existing records.
5.  Queue only new or changed images.
6.  Worker loads one image.
7.  Run YuNet detection.
8.  Align each face.
9.  Run SFace embedding.
10. Store photo metadata and face records in a transaction.
11. Generate/cache thumbnails.
12. Update job progress.
13. Continue until complete, paused, or cancelled.

### Recovery behavior

Each job scans precisely one registered source. Upsert newly discovered memberships and classify files as new, changed, unchanged, or missing. Reuse current results for unchanged images, including files already indexed through an overlapping root. Only mark unseen entries missing after a complete successful enumeration of their scope. A disconnect, unreadable subtree, cancellation, or partial pass cannot establish deletion. Preserve prior records and retry when access returns.

On an unambiguous move or rename within registered scope, update the path and memberships while preserving the photo ID. Otherwise retain the missing record and index the new location independently. Never attach old corrections to a different file merely because it appeared at a familiar path. A missing or deleted original disables native actions and retains its history. Match newly indexed faces to existing people using compatible embeddings and calibrated rules. Send uncertain matches to review and preserve confirmed assignments.

-   If one image fails, record the failure and continue.
-   If the process exits, mark interrupted work as resumable.
-   Avoid duplicate face rows when retrying a photo.
-   Reconcile changed detections transactionally. Preserve confirmed corrections when face identity is clear and retain unresolved corrections for review.
-   If a model/preprocessing version changes, mark affected embeddings
    as requiring re-indexing.
-   Do not delete a person's manual name merely because a clustering run
    changes group membership.
-   Record missing files after a successful scan and keep their history. Source unavailability alone must never trigger record removal.

Use bounded queues and a configurable worker count. CPU-only machines
can become slower if too many inference jobs run simultaneously. Begin
conservatively and benchmark.

------------------------------------------------------------------------

## 11. Thumbnails and caching

Store thumbnails in an application cache directory, not alongside the
user's originals by default.

Suggested cache key:

``` text
thumbnail_key = hash(photo_id + photo_modified_time + thumbnail_size + thumbnail_version)
```

Maintain different thumbnail sizes if needed, such as small grid
thumbnails and larger person-detail previews.

Requirements:

-   Generate thumbnails asynchronously.
-   Reuse existing thumbnails when the source has not changed.
-   Regenerate after the source image changes.
-   Limit cache growth or provide cache cleanup.
-   Never overwrite original photos.
-   Avoid decoding the same original repeatedly when several views
    request it.

------------------------------------------------------------------------

## 12. Build sequence --- implement in this order

Do not attempt the whole application at once. Make each milestone
runnable and testable before moving on.

### Milestone 1 --- Create the repository and desktop shell

1.  Create the monorepo structure.
2.  Create a Tauri 2 + React + TypeScript + Vite desktop app.
3.  Add Tailwind CSS and shadcn/ui.
4.  Add a basic app layout and navigation.
5.  Confirm the desktop app starts and builds.
6.  Commit the frontend package lockfile.

**Done when:** the desktop window opens and shows a basic placeholder
interface.

### Milestone 2 --- Build the Python backend

Introduce the central storage layout, first-launch data/cache selection and bootstrap recovery before opening durable files. Pass temp and log locations into the sidecar. Verify startup with data and cache on another drive and a missing data drive.

1.  Create a Python 3.11 virtual environment.
2.  Add FastAPI and Uvicorn.
3.  Add `/health`.
4.  Add local-only host configuration.
5.  Add a development script to start the backend.
6.  Make the frontend call `/health`.
7.  Add local authentication/token handling before exposing
    photo/indexing operations.

**Done when:** the desktop app can reliably communicate with the local
Python service.

### Milestone 3 --- SQLite and photo scanner

Create the single global catalogue under the selected data root. Add Settings > Storage location/usage reporting, consistent backups and verified data migration. Test interrupted copies, failed integrity checks and rollback with disposable catalogues.

1.  Create database initialization and migrations/schema versioning.
2.  Implement `photos`, `persons`, `faces`, `indexing_jobs`, and
    `app_metadata`.
3.  Implement folder scanning.
4.  Store photo metadata.
5.  Add paginated `/photos`.
6.  Display scanned photos in the frontend.

Add source registration, membership, source-scoped incremental scans, and the Source Folders controls described above. Test duplicate registration, nested roots, removal during a scan, and reconnecting an external drive.

**Done when:** adding a second root extends the catalogue, rescanning skips unchanged photos, overlapping files appear once, and removing either root preserves originals and remaining memberships.

### Milestone 4 --- Gallery and Windows file actions

Add cache relocation, size limits, free-space reporting and safe clearing. Verify clearing while thumbnails are in use preserves sources, embeddings, people and corrections.

Build the virtualized thumbnail grid and derived cache. Implement the ID-only open and copy commands, with native reveal recommended. Test rejected IDs, out-of-scope targets, missing files, and Unicode paths. On Windows, double-click and open via the menu, then copy a disposable fixture and paste it in Explorer. Verify that the pasted filename and bytes match and the original remains in place. Exercise missing-file and disconnected-drive states without a full-screen viewer.

### Milestone 5 --- Integrate YuNet

Persist successful detections including zero faces in SQLite. Opening the app,
viewing results, clearing the cache and rescanning unchanged files must never
rerun detection. Reuse by global photo identity, file revision and compatible
detector settings. Keep View Faces separate from explicit Detect Faces Again.
Future person albums query saved associations. Incremental indexing processes
new or changed inputs and preserves compatible work and manual corrections.

1.  Select and pin a YuNet ONNX artifact from OpenCV Zoo.
2.  Record its source revision, checksum, and license.
3.  Verify OpenCV exposes `cv2.FaceDetectorYN`.
4.  Implement detector initialization and inference.
5.  Test on portraits, group photos, profiles, low-light photos, and
    tiny faces.
6.  Save face bounding boxes and landmarks.

**Done when:** detections can be inspected visually and stored against
their source photos.

### Milestone 6 --- Integrate SFace

1.  Select and pin an SFace ONNX artifact from OpenCV Zoo.
2.  Record its source revision, checksum, and license.
3.  Verify OpenCV exposes `cv2.FaceRecognizerSF`.
4.  Align faces using the detector landmarks and SFace alignment API.
5.  Generate 128D embeddings.
6.  Store embeddings with model and preprocessing version identifiers.
7.  Add tests for dimensions, normalization, and repeatability.

**Done when:** the same face processed repeatedly produces consistent
embeddings within expected numerical tolerance.

### Milestone 7 --- Similarity and clustering

The default person visibility minimum is three distinct photographs. Retain
infrequent candidates locally, hide them from normal People and Review lists,
and promote eligible groups when new photos qualify. Make the minimum
configurable, allow temporarily revealing infrequent groups, and preserve
named or explicitly confirmed people below the minimum. Changing visibility
must not trigger inference or clustering. Count a photo once per person
across overlapping registrations. A photo with several people belongs in
each person's album. Correcting one membership must preserve the others.

1.  Implement embedding loading and vector normalization.
2.  Implement cosine similarity/distance.
3.  Create a small labeled evaluation set.
4.  Measure same-person and different-person score distributions.
5.  Select conservative matching parameters.
6.  Implement initial agglomerative clustering.
7.  Keep uncertain faces unassigned for review.
8.  Persist cluster membership without destroying manual edits.
9.  Test adding a source with both familiar and unfamiliar faces. Existing person IDs and confirmed assignments must survive.

**Done when:** the app can produce reviewable groups and users can
identify incorrect groupings.

### Milestone 8 --- People management

Plan multi-person filtering with all-selected and any-selected modes.

1.  Build People grid.
2.  Build Person detail view.
3.  Implement rename.
4.  Implement merge.
5.  Implement split/reassignment.
6.  Add unassigned-face review.
7.  Add transactional database operations and undo where feasible.

**Done when:** a user can correct the automatic grouping and the changes
persist after restart.

### Milestone 9 --- Background indexing and scale

Exercise low space on data, cache and temporary volumes independently, including write-time failure after preflight and safe resume without duplicate records.

1.  Move indexing into a background worker.
2.  Add progress, pause, resume, and cancel.
3.  Add incremental file change detection.
4.  Exercise thumbnail reuse and interruption recovery across overlapping, removed, and disconnected sources.
5.  Add bounded concurrency.
6.  Add failure recovery.
7.  Test with progressively larger photo libraries, including 10,000+
    images.

**Done when:** the interface remains usable while indexing, and
interrupted jobs can resume safely.

### Milestone 9.2 --- Smarter recognition and review

Use compatible saved embeddings and a diverse sample of confirmed and clear appearances to reduce repeated reviews. Group similar pending suggestions by person with individual selection, bulk corrections and undo. Offer duplicate comparisons with explicit merges and remembered separations. Preview existing suggestions before applying changes, back up before manual application and keep automatic second-pass resolution opt-in. Evaluate both workload and erroneous assignments on labeled examples across different arrival orders. See [recognition](docs/recognition.md) and [evaluation](docs/evaluation.md).

### Milestone 10 --- Packaging and release

1.  Package the backend with PyInstaller.
2.  Integrate it as a Tauri 2 sidecar or supported child process.
3.  Bundle or provision model files according to the licensing and
    distribution plan.
4.  Verify model checksums at startup or during installation.
5.  Verify a user-selectable Windows install directory and independent data/cache choices. Measure WebView2, sidecar, logs and installer staging on each volume, including system-drive use during update and uninstall.
6.  Test clean installation on each supported OS.
7.  Include licenses and third-party notices.
8.  Test offline operation.
9.  Document supported platforms and minimum hardware.
10. Verify the installed Windows build opens originals through file associations and copies files into Explorer, including removable-volume and Unicode-path cases.

**Done when:** a user can install and run the app without manually
setting up Python or Node.

------------------------------------------------------------------------

## 13. Testing and evaluation plan

### Face detector evaluation

Create a representative test set containing:

-   Close-up portraits.
-   Different lighting conditions.
-   Side profiles and tilted heads.
-   Group photos.
-   Small/distant faces.
-   Occluded faces (glasses, masks, hair, hands).
-   Blurry and low-resolution photos.
-   Similar-looking people.

Measure:

-   Face detection recall.
-   False detections per image.
-   Performance by face size.
-   Detection latency per image.
-   Failure rate on corrupted or unsupported files.

### Embedding and matching evaluation

Use labeled pairs:

-   Same person, same day.
-   Same person, different days/years.
-   Same person, different lighting and pose.
-   Different people with similar appearance.
-   Family members or lookalikes.

Measure:

-   False match rate.
-   False non-match rate.
-   Precision/recall at the chosen threshold.
-   Per-image embedding latency.
-   Stability across repeat runs.

Prioritize avoiding false merges. A missed match can be manually
corrected; an incorrect merge can contaminate a person's whole album.

### Application performance

Measure:

-   Time to scan a folder.
-   Images processed per minute.
-   Faces processed per minute.
-   Average and peak RAM.
-   CPU utilization.
-   Thumbnail generation time.
-   Time to open People and Person detail views.
-   Scrolling responsiveness with 10,000+ images.
-   Database query latency.

Do not publish performance claims until measurements are taken on named
hardware with the test collection described.

------------------------------------------------------------------------

## 14. Versioning and reproducibility policy

The discussion selected technology families and major versions, but did
not establish exact tested patch versions or exact OpenCV Zoo model
commit hashes. Those values must be pinned during implementation, not
invented in documentation.

Use this policy:

1.  Choose compatible stable releases for Tauri 2, React 19, TypeScript
    5, Python 3.11, FastAPI, OpenCV 4.x, NumPy, and scikit-learn.
2.  Run the full test suite on the selected combination.
3.  Commit frontend lockfile and backend dependency lockfile.
4.  Pin model files to a specific upstream commit/release.
5.  Store model SHA-256 checksums in a manifest.
6.  Record the OpenCV version and model IDs in app metadata.
7.  Do not automatically upgrade model weights in a patch release.
8.  Treat model or preprocessing changes as an embedding-index
    migration.

Example model manifest (fill values only after downloading and verifying
the exact artifacts):

``` json
{
  "detector": {
    "name": "YuNet",
    "artifact": "face_detection_yunet_YYYYMMDD.onnx",
    "upstream": "opencv/opencv_zoo",
    "upstream_revision": "FILL_WITH_PINNED_COMMIT",
    "sha256": "FILL_WITH_VERIFIED_SHA256",
    "license": "MIT"
  },
  "embedder": {
    "name": "SFace",
    "artifact": "face_recognition_sface_YYYYMMDD.onnx",
    "upstream": "opencv/opencv_zoo",
    "upstream_revision": "FILL_WITH_PINNED_COMMIT",
    "sha256": "FILL_WITH_VERIFIED_SHA256",
    "license": "Apache-2.0",
    "embedding_dimensions": 128
  }
}
```

The date-like filename above is illustrative only. Use the actual
upstream filenames.

------------------------------------------------------------------------

## 15. Engineering rules

-   Keep detector, aligner, embedder, matcher, clustering, database, and
    API logic separate.
-   Keep model paths and thresholds in configuration, not scattered
    through code.
-   Never run full indexing inside an HTTP request handler.
-   Never load an entire photo archive into memory.
-   Never block the UI thread with image processing.
-   Never compare embeddings from different model versions.
-   Never silently replace user-confirmed names or corrections.
-   Use database transactions for merge, split, and re-index operations.
-   Keep original images read-only.
-   Cache regenerable previews; store versioned embeddings and confirmed results in the persistent global catalogue.
-   Add tests for every processing stage before connecting all stages.
-   Record errors per image and continue processing the rest of the
    library.
-   Keep the local API bound to loopback and authenticated.
-   Preserve all third-party licenses and model attribution.
-   Benchmark before optimizing or adding more dependencies.

------------------------------------------------------------------------

## 16. Reference material and technical basis

### FaceNet paper

The project discussion reviewed:

**"FaceNet: A Unified Embedding for Face Recognition and Clustering"**
--- Florian Schroff, Dmitry Kalenichenko, James Philbin, 2015.

Concepts relevant to this project:

-   Represent a face as a point in a compact Euclidean embedding space.
-   Train embeddings so same-identity faces are close and
    different-identity faces are separated.
-   Use anchor, positive, and negative examples in triplet-loss
    training.
-   Once embeddings exist, use distance-based verification,
    nearest-neighbor recognition, or clustering.
-   The paper's original FaceNet representation is 128-dimensional.
-   The paper discusses agglomerative clustering in a personal-photo
    setting.

We are **not** implementing or training the original FaceNet model. We
selected YuNet + SFace for the first implementation. FaceNet is a
conceptual foundation for understanding embeddings and clustering, not a
claim about the internals of current Google Photos.

### Official implementation references

-   YuNet model:
    https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
-   SFace model:
    https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface
-   OpenCV Zoo: https://github.com/opencv/opencv_zoo
-   OpenCV face recognition API tutorial:
    https://docs.opencv.org/4.x/d0/dd4/tutorial_dnn_face.html
-   Tauri documentation: https://v2.tauri.app/
-   React documentation: https://react.dev/
-   FastAPI documentation: https://fastapi.tiangolo.com/
-   TanStack Virtual: https://tanstack.com/virtual/latest
-   TanStack Query: https://tanstack.com/query/latest

------------------------------------------------------------------------

## 17. Immediate next steps

Start with a small vertical slice rather than generating the entire
application at once:

1.  Create the Tauri 2 + React + TypeScript shell.
2.  Create the Python 3.11 + FastAPI backend.
3.  Connect the frontend to `/health`.
4.  Add SQLite and scan one user-selected folder.
5.  Display the scanned photos.
6.  Add YuNet detection and visually inspect boxes.
7.  Add SFace alignment and embedding generation.
8.  Only then implement clustering and person-management UI.

**First milestone to aim for:** select a folder, scan its images,
display thumbnails, and show detected face boxes. Once that works
reliably, add embeddings.

This sequence minimizes debugging complexity: each layer can be verified
before the next one is introduced.
