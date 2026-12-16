# AGENTS.md — Face Photo Manager

## Mission and project context
Build a privacy-conscious, open-source, CPU-first desktop application that indexes photos, detects faces, generates facial embeddings, groups likely appearances of the same person, and supports manual review/rename/merge/split. **Read `context.md` fully before planning or making changes.** It contains the detailed project brief and build sequence. This file sets operational rules; do not replace the brief with guesses.

## Locked architecture
- Desktop shell: **Tauri 2** with **React + TypeScript + Vite**.
- UI: **Tailwind CSS, shadcn/ui**, **TanStack Virtual**, **TanStack Query**, **Zustand**.
- Local backend: **Python 3.11 + FastAPI + Uvicorn**.
- Storage: **SQLite** for metadata, face records, embeddings, jobs and manual corrections; thumbnails in an app cache directory.
- Vision: **OpenCV DNN CPU**, **YuNet** detector (`cv2.FaceDetectorYN`) and **SFace** 128-dimensional embedder (`cv2.FaceRecognizerSF`, including proper landmark alignment).
- Math/clustering: **NumPy + scikit-learn**, initially conservative cosine matching and agglomerative clustering, calibrated against labeled examples.
- Distribution: local-first, offline-capable, open source; package backend as a supported Tauri sidecar (PyInstaller is a candidate, subject to verification).
- **Option 1 is locked:** do not add ONNX Runtime for these models, switch to GPU inference, replace model families, introduce cloud APIs, or use Unity/C# without explicit user approval. ONNX is the *model file format*; OpenCV DNN performs inference.

## Repository layout
Target monorepo shape:
- `apps/desktop/` — Tauri/React/Vite app created by official Tauri 2 scaffolding.
- `backend/` — isolated Python FastAPI service and tests.
- `scripts/` — repeatable setup/model verification/packaging utilities.
- `docs/` — architecture, database, evaluation, packaging notes.
- root `context.md`, `AGENTS.md`, `README.md`, `.gitignore`, optional progress records.
Start with the official scaffold in `apps/desktop` and create only directories needed for the current milestone. Avoid moving a working scaffold needlessly.

## Project safety and privacy
- Never modify, move, or delete original photographs; treat them as read-only.
- Maintain one reference-based catalogue across any number of registered source folders. Keep only derived thumbnails and optional reduced face crops in cache. Source removal detaches catalogue membership; temporary disconnection preserves metadata and corrections.
- Share a global embedding index and person IDs across all sources. Person albums span folders and incremental matching preserves names and corrections.
- Centralize installation, persistent data, image cache, scratch and read-only source paths. Offer first-launch data/cache choices and a Windows installer destination. Keep SQLite, embeddings, corrections, settings and backups in persistent data. Verify migrations before switching the bootstrap pointer; clear only owned regenerable assets.
- Windows open, copy-file, and optional Explorer reveal actions accept photo IDs. Validate current source membership and the resolved original in the trusted native path. Explorer paste requires a native file list with copy semantics.
- Do not commit photographs, face embeddings, cache files, SQLite DBs, local API tokens, user paths, or private test data.
- Bind local API to `127.0.0.1`; authenticate API calls with a per-session secret or a similarly appropriate mechanism; strictly validate local file access and permitted roots.
- Do not expose arbitrary filesystem read endpoints, allow permissive CORS, or leak tokens in logs. Respect Tauri 2 permissions and keep capabilities minimal.
- Do not fetch/upload user photos or biometric data to third-party services.
- If the user authorizes fetching open-source dependencies/models, use only upstream trusted sources and preserve license notices.
- Do not run destructive shell commands, bulk edits/deletions, database migrations on real user data, installations requiring elevation, or unreviewed external scripts without asking first.

## Model accuracy, reproducibility, and licensing
- Verify actual Python/OpenCV APIs and preprocessing against the installed versions and official model examples.
- Store the actual YuNet/SFace ONNX artifact filenames, exact source revision, SHA-256 checksums, license/attribution, expected preprocessing and runtime compatibility in a model manifest. **Never invent these values.**
- Verify the license for *model weights* separately from repository source code before distributing binaries.
- Track detector, embedder, preprocessing, embedding and clustering versions. Never compare embeddings produced by incompatible versions.
- No universal cosine threshold. Evaluate on representative labeled photos; prioritize avoiding false merges and expose human review.
- Do not silently overwrite user-named people or user-confirmed merge/split corrections during reclustering or reindexing.

## Working method — strict milestone gate
1. Inspect current files, repository status and actual available tool versions. Read `context.md`.
2. Before substantial changes, propose exactly **one** milestone (goal, boundaries, files to change, dependencies, risks, verification commands, measurable acceptance criteria). **Stop for user approval at each milestone boundary.**
3. Once authorized, implement that milestone in focused increments. Do not generate the entire app or work ahead into future milestones.
4. Use tests for backend units and API behavior, and check TypeScript/build/lint as applicable. Actually execute commands when tool permissions allow. Never claim a test/build passed unless it ran.
5. On completion, report: files created/edited, commands executed, pass/fail results, manual verification steps, tradeoffs and outstanding problems. Update appropriate docs and a concise progress log.
6. Ask user to run or approve UI/device-dependent checks. Do not claim a Tauri window rendered correctly unless verified.
7. After the user confirms the milestone, recommend a Git commit with a descriptive message; do not silently rewrite git history or discard changes.
8. If blocked, provide the precise error, likely cause and smallest safe next step. Do not hide failures or silently replace the stack.

## Milestones (sequence, not permission to start all)
0. Environment audit and repository scaffold plan.
1. Official Tauri 2 + React + TS desktop shell; basic layout and runnable window.
2. Python/FastAPI local service, health endpoint, local auth, desktop communication, first-run storage layout and bootstrap.
3. Global SQLite catalogue, Source Folders, overlap-safe discovery, unified listing, storage usage, backups and verified data relocation.
4. Relocatable size-limited thumbnail cache and safe clearing, virtualized grid, unavailable states, Windows default-app opening and Explorer-compatible file copy, optional Explorer reveal.
5. YuNet model verification/integration, detection visualization and tests.
6. SFace alignment and embeddings, manifest/versioning, reproducibility tests.
7. Calibrated matching, clustering, unassigned/review workflow; evaluate false merges.
8. Person views, rename/merge/split/manual corrections with DB transactions and persistence.
9. Incremental/resumable/background indexing with progress, pause, recovery and errors.
10. Performance benchmarks, packaging/sidecar, licenses, offline install and release QA.

## Agent communication
- Explain unfamiliar decisions briefly in beginner-friendly language and define technical terms where needed.
- Prefer small diffs, simple readable modules and explicit boundaries over overengineering.
- Use exact existing file locations and commands; adapt if generated scaffolding differs from `context.md`.
- Treat the entire roadmap as context, **not** as a command to implement it in one go.
- When the user asks for planning only, **do not write code or mutate files**.
