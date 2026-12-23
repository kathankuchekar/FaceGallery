# Milestone progress

## 2026-12-11 — Milestone 0, Windows and repository readiness

- Found an initialized Git repository on `master` with four untracked planning documents, no commits, and no configured remote.
- Verified the Node, npm, Rust, Git, and Python executables. Located the Windows C++ toolchain, SDK x64 import library, and registered WebView2 runtime. The [README](../README.md) records versions and PowerShell checks.
- Queried public npm registry metadata for the desktop candidates. The default TypeScript release was 7.0.2, so the candidate list uses the upstream 5.9.3 release to preserve the project baseline.
- The Python launcher found no registered installations, although `python` runs 3.11.9. The npm global package listing reported a missing global prefix directory. The desktop plan uses project-local npm tooling.
- Added Git exclusions for local data, secrets, dependency directories, and build outputs. Milestone 1 will provide the first dependency installation, native link, and observed window check.

## Milestone 1 — Desktop shell and catalogue decision

- The official desktop scaffold builds. Clean npm install, TypeScript and Vite build, Rust formatting, and the Windows release build passed. Native checks observed Library, People, Indexing, and visible keyboard focus. Review, narrow-window layout, and close/relaunch verification remain open after the user stopped Computer Use.
- Inspected the four-view React shell, Rust entry point, Cargo manifest, and empty window permissions against the multi-folder decision. The shell assumes neither a single root nor a managed library. The update required documentation changes only.
- Recorded source membership and scan semantics in the [project brief](../context.md). Milestone 3 owns source management, Milestone 4 owns native file actions, and the later matching, recovery, and release gates cover cross-source behavior.
- Recorded the global person catalogue, configurable bulk storage, migration and cache ownership decisions. The current shell creates its main window automatically; first-run path selection and WebView2 profile configuration must precede that step in Milestone 2. The current development override is session-local. The [README](../README.md) records measured build/cache usage and recommended session settings.
- Resumed native release verification: Review rendered, narrowing the window moved all four navigation buttons above the content, People opened from that layout, and closing the app returned exit code 0. Relaunch was issued; the user stopped Computer Use before the reopened view could be inspected.

## Milestone 2 — First launch and authenticated local service

- First launch runs a native Tk storage picker from the Python 3.11 development environment before Tauri creates its main webview. A compact bootstrap pointer identifies the persistent settings. Cache, scratch and the WebView2 profile have separate directories.
- Rust supervises Uvicorn on an OS-assigned loopback port. Rust sends a fresh bearer token through a private pipe and checks FastAPI health for the sidebar. The backend stops on pipe closure. The developer launcher and reproducible setup are in the [README](../README.md).
- Windows verification passed for seven Python tests, the Rust supervision integration test, Rust formatting, Python package consistency, TypeScript/Vite compilation, and the native release build. Tests included denied credentials, interrupted setup writes, missing storage and identity checks, low space, retry, cancellation, and shutdown.
- A disposable D: run created a WebView2 profile in the selected location. Relaunch produced the Face Photo Manager window, reused the identical bootstrap file, opened a loopback listener and closed it on exit (code 0). The user confirmed the ready status on both launches and closed both windows.
- One manual check remains open. Both native first-run exercises saved a selection, including the one intended to test Cancel. The Windows observation helper was unavailable. The isolated button callback test verifies that Cancel returns without creating files. For the end-to-end check, launch with a fresh disposable FPM_DEV_HOME, select Cancel, and verify clean exit with no config/bootstrap/bootstrap.json.
- The executable currently needs the checkout, its virtual environment and Tk. Backend packaging belongs to Milestone 10. The next gated milestone is the global SQLite catalogue and source registration.

## 2026-12-12 — Milestone 3, global catalogue and source management

- Added version 1 of the SQLite schema, authenticated catalogue routes, a single background scanner and source memberships. Separate memberships let nested roots share a photo ID. Registration, removal and rescan are scoped to sources, and incomplete scans preserve earlier memberships. Pillow reads image metadata for supported files.
- Added file-picker-backed Tauri commands, TanStack Query views for the paginated Library, Source Folders and Settings · Storage, and latest scan status in Indexing. Originals stay in place; Library renders metadata in this milestone.
- Implemented database snapshots and verified persistent-data relocation with serialized writes, destination staging, checksums, database identity/integrity checks, atomic bootstrap cutover and recovery from an interrupted cutover. Prior data remains on disk.
- Verification: 18 Python tests and two Rust tests passed, including real authenticated loopback access from Rust. Ran pytest against disposable roots, Cargo release tests and formatting checks, pip dependency checks and the Tauri release build (TypeScript and Vite included). Tested overlap, missing/changed/renamed files, read-only originals, offline sources, removal during scanning, failed verification, interrupted copies, low space, and restart on both sides of cutover.
- Launched the release on Windows with a disposable D: catalogue. The user confirmed that Library showed the two generated images once each, Source Folders showed both registrations, and Settings · Storage displayed the selected data location. Thumbnails are scheduled for Milestone 4. Reproduction steps are in the [README](../README.md).

## 2026-12-13 — Milestone 4, thumbnail gallery and Windows file actions

- Replaced the paginated table with a responsive TanStack Virtual grid that requests visible catalogue pages and previews. Pillow applies EXIF orientation and generates JPEG previews up to 384 pixels on the longest edge. The image cache uses its own disposable SQLite file with a 512 MiB default payload budget and least-recently-used eviction.
- Added cache relocation, limits and clearing under Settings · Storage. Existing settings remain compatible. Switching locations keeps the old directory and preserves the scratch and WebView2 paths. The [README](../README.md) explains cache ownership and usage.
- Added authenticated original resolution and narrow ID-based Windows open, reveal and native file-list clipboard commands. Source membership, recursion, identity, file type, availability and revision are checked before access.
- Passed 22 Python tests, three Rust tests, Rust formatting, pip consistency, TypeScript/Vite compilation and the native release build. The Windows observation helper could not connect. The release launched with 64 generated test images on D: and generated 15 previews on the initial view.
- The user verified scrolling, double-click and menu opening, Explorer reveal and file paste. All 64 previews appeared in the cache after browsing. The pasted Frame 64.png matched the original byte for byte and the original remained in place.

## 2026-12-14 — Milestone 5, on-demand YuNet face detection

- Verified the pinned OpenCV Zoo weight against its Git LFS SHA-256, retained the MIT notice and installed the locked headless OpenCV and NumPy wheels on D:. Added an offline verifier with an explicit download option.
- Added the CPU worker, authenticated photo-ID operations, persistent detection runs, landmark geometry, gallery counts and the SVG inspector. Existing v1 catalogues require an explicit backup and upgrade action. Tested migration and rollback only on disposable data.
- Passed 42 backend tests, including a real two-face result retrieved after restart without the model, unchanged zero-face reuse, cache clearing, relocation, all eight EXIF orientations, concurrent requests and stale source rejection. Passed pip consistency, Rust formatting and the Tauri release build including TypeScript and Vite.
- See [evaluation notes](face-detection.md) for timings and the small-face miss. Launched the Windows release with a separate nine-image sample catalogue for visual verification.
- The first native test stalled while loading NumPy in the detection worker. Reproduced the hang using the desktop service launch flags and open parent pipe. Windows now imports OpenCV on the main thread before starting the service. Model loading and inference remain on demand.
- All 43 backend tests and three Rust release tests passed after the fix, including first detection in a separate desktop-style service process. The user verified two aligned boxes, five landmarks per face and View Faces (2) on Group.png. The disposable database recorded one run, two faces and 108 ms. Integrity check passed.

## 2026-12-14 — Milestone 6, SFace alignment and embeddings

- Verified the OpenCV Zoo SFace checksum, pinned the artifact independently of YuNet and retained its Apache 2.0 license. Implemented local 112 × 112 alignment previews and normalized 128D embeddings on the existing CPU worker.
- Added schema 3, opt-in verified migration, per-face commits, version-aware reuse, authenticated missing-work and preview commands, inspector progress and retries. See [embedding notes](face-embeddings.md).
- Passed 59 Python tests and three Rust release tests, pip consistency, offline model verification, Rust formatting, TypeScript/Vite and the Tauri release build. Upgraded a disposable v2 database and generated two embeddings for its existing Group.png run without loading YuNet. Both survived cache clearing and restart. Tests also cover rollback, interrupted work, invalid landmarks, model changes and authenticated Windows service startup.
- The user verified the Windows inspector in a disposable catalogue on D:. Group.png reached 2 of 2 ready after upgrade, the aligned preview matched the selected face and Astronaut.png automatically reached 1 of 1 ready. SQLite integrity passed.

## 2026-12-15 — Milestone 7, matching and review

- Added version-aware cosine matching, bounded complete-linkage clustering, incremental matching to existing people, transactionally saved decisions and verified migration to schema 4. See [matching and review](facial-matching.md).
- The People view defaults to three distinct photos. A configurable minimum and Show infrequent people use stored assignments. Person-filtered Library views show a shared photo once per person. Face previews share the existing disposable cache budget.
- Installed and pinned scikit-learn, SciPy and their dependencies in the project environment. Passed pip check, 72 Python tests, three Rust tests, formatting, TypeScript/Vite and Windows release build. Tested migration rollback, source overlap, hidden candidate promotion, shared photos, stale runs, review persistence and cache clearing.
- Ran scripts/evaluate_matching.py and scripts/benchmark_matching.py. Held-out complete linkage produced 23 groups for 20 people with no mixed groups in that limited set. [Evaluation notes](evaluation.md) include the split, observed errors and memory test scope.
- In the isolated Windows catalogue the user confirmed three visible groups, additional infrequent groups and Group.png once in each relevant album. After the first close the review suggestion remained pending. The authenticated API restart test passed.
- On retry the user confirmed the card disappeared. SQLite recorded the confirmed membership and passed integrity checks. The second test app still held its catalogue lock after a close request, so verification used a fresh isolated snapshot. It showed nine photos in the confirmed group, zero suggestions and no new matching work.

## 2026-12-15 — Empty-result detection fix

- Added smaller-scale and quarter-turn retries for empty YuNet results, inverse coordinate mapping and retry policy metadata. Left the original confidence cutoff and existing saved results intact.
- Read-only detector comparison on the three reported photos recovered one face in each, previously zero. All 77 backend tests passed, including rotation and enlarged public portrait tests. The development executable loads the Python backend at startup.

## 2026-12-15 - Milestone 8, People and manual corrections

- Added [People management](people-management.md), shared photo filters, face selection, rename, covers, merge, split, move, unassign, ignore, restore and persistent undo. Added Zustand for scoped selection. SQLite v5 upgrades require an explicit verified backup. Forced redetection reconciles protected faces conservatively.
- Passed 90 backend tests, pip check, Rust formatting and release tests, TypeScript/Vite and the Tauri release build without an installer. The public matching evaluation returned zero mixed groups on both splits. This does not establish accuracy on personal libraries.
- The user verified the Windows upgrade, rename, shared Group.png result, cover selection and undo on a disposable 27-photo catalogue. Read-only verification found one backup, a retained rename, an undone cover edit, two people assigned to the shared photo, SQLite integrity OK and no foreign key violations.
- A separate local service test restored the original directory after rename, cover change, merge, restart and three undos. No personal catalogue was migrated. Background indexing remains outside this milestone.

## 2026-12-15 - Milestone 9, automatic photo indexing

- Added [background processing and recovery](indexing.md), schema 6 with an opt-in verified upgrade, live folder monitoring, source job controls, processing preferences, battery pause, tray mode and optional current-user Windows sign-in launch. The scheduler reuses saved detections, missing-stage checkpoints and compatible global person representatives. Rechecked matching after concurrent edits.
- Passed 107 backend tests including Windows notifications, cancellation during inference, simulated failed writes, low space on each volume, overlapping folders, removal, reconnection and restart. Fixed a manual check request racing an automatic scan. Passed pip check, Rust formatting, three Rust release tests, npm build and Tauri release build without installer. Both public evaluation splits had zero mixed groups.
- The user verified upgrade, automatic People results, pause/resume, tray close, reopen and quit. The disposable test contained 72 repeats of two public images. SQLite showed 72 detection runs, 96 faces, two people, zero errors, a backup and clean integrity and foreign-key checks. A restarted service on a copy checked all 72 files and queued zero. All face, embedding, person, detection and clustering records were unchanged. Windows sign-in registration was left off and is untested at login.
- On an Intel Core Ultra 5 125H, the disposable 10,000-file stage of scripts/benchmark_indexing.py took 20.73 s for scan and queue creation with 1,000 previously registered and 9,000 new 32 x 32 PNGs. Process CPU time was 12.94 s and the slowest sampled backend gallery read was 130 ms. A separate pass reused all 10,000 synthetic zero-face results. This is a metadata and recovery exercise. Full-scale real-image inference, native memory and UI frame rates remain unmeasured.
- The test process was still running while the tray icon was present. After the user selected Quit from that icon, Windows showed both test processes had exited, the catalogue lock was released and integrity checks still passed.

## 2026-12-15 - Milestone 9.1, unified storage

- Added [unified and individual moves](storage.md) in Settings, installation-volume recommendations, restart-time migration before WebView2, checksummed recovery copies and explicit verified cleanup. Updated storage/setup/catalogue/routes, native picker integration, React controls, tests, README and the project brief.
- Passed 121 Python tests including 14 new storage checks, pip check, cargo fmt --check, three locked Rust release tests and the Tauri release build with TypeScript and Vite. Verified old-copy cleanup against a separate disposable WebView2 profile.
- The user scheduled a move in the disposable Windows app. After restart all four selected directories changed, WebView2 used the new profile and SQLite integrity and foreign keys passed. All 72 photo and detection records, 96 faces and embeddings, two people, matching and correction records compared equal. The migrated backup was present. Closed the test app. Both test locations were on D:. No personal catalogue or startup configuration was migrated.

## 2026-12-15 - Milestone 9.2, smarter recognition and review

- Added [adaptive matching and grouped review](recognition.md), duplicate suggestions, persistent separations, undoable selections, recognition preferences and a preview with verified backup before manual application. Background resolution of pending matches is opt-in. Updated the catalogue and upgrade path, Python matching, indexing, embedding, management, history and routes, React navigation and review screens, tests, README and project brief.
- Passed 135 backend tests, pip check, Rust formatting, three locked release tests and the Tauri release build without bundling, including TypeScript and Vite. Ran the matching evaluation, synthetic comparison benchmark and new incremental replay. Across five orders of the same public test set, individual suggestions fell from 37 to 30 with Balanced or 21 including a second pass. No mixed groups were observed. See [scope and limitations](evaluation.md).
- The user verified the upgrade, bulk confirmation, undo, duplicate separation and analysis in a disposable Windows copy. SQLite integrity and foreign keys passed. Confirmed the saved separation and reversal of an eight-face edit. Subsequent backend tests covered stale memberships, separation after merging and the reference limit for groups over 100 faces. No personal catalogue was upgraded. Packaging remains a separate milestone.

## 2026-12-16 - Milestone 9.3, appearance and navigation

- Increased People card portrait area, tightened spacing, removed redundant IDs for unnamed groups and raised the page size to 48. Added anchor handling on zoom and return from albums. Updated the preview cache key and edge crop for portraits up to 384 px. Existing saved face detections and embeddings remain valid.
- Added Settings · Appearance with Light, Dark and System, independent 50–200% sizes for photos and people, grid shortcuts and reset controls. Added authenticated appearance reads and writes through the native bridge using the existing catalogue metadata table. No migration is needed for these preferences.
- Older catalogues get the Update library dialog once per session with a Later option. Updated the user guides. Fresh and current catalogues skip it.
- Passed 137 backend tests, including appearance authentication, validation, persistence and preview behavior. Rechecked both new tests after adding a 384-pixel assertion. Passed TypeScript/Vite, Rust formatting and three locked Rust release tests. An isolated Edge test with a mock bridge checked keyboard and wheel zoom, 21 People cards, dark styling, photo sizing and scroll restoration. Packaging remains paused.
- The no-bundle Windows release build succeeded. The user verified the upgrade, zoom, portrait layout and album navigation in an isolated Windows window. The v6 to v7 upgrade created one backup. Photos, faces, detection runs, embeddings, people, match results and correction history matched that backup. SQLite integrity and foreign keys passed. A second launch retained both zoom levels and saved the Dark preference. No personal catalogue was migrated.

## 2026-12-17 - Milestone 10, local Windows candidate

- Pushed the approved 9.3 source to GitHub main as 7cfd458. Kept 0.2.0 local. Preserved the existing app identifier, original paths and catalogue format. Added server-side People paging, a gallery index, bounded preview rendering, recognition cache reuse, per-mode thread limits, concurrent native reads and a single-instance guard.
- Added the frozen backend, verified models and notices, offline WebView2 packaging, uninstall safeguards, the FaceGallery Windows build and a checksum. The first desktop test left a picker open. Added a parent-exit watcher and verified automatic shutdown in the replacement package.
- Passed 140 Python tests, pip check, model verification, both recognition evaluations, application, indexing and matching benchmarks, TypeScript/Vite, Rust formatting and three locked Rust release tests. Built the packaged shell and NSIS installer, rebundled with the picker fix and verified the installer contents. Rebuilt the developer executable separately with --no-bundle.
- The user confirmed the disposable packaged desktop, album, zoom and picker flow. The final service restart check compared saved rows in a public sample catalogue. No personal catalogue was upgraded. [Performance results](performance.md), [packaging](packaging.md) and [qualification status](release-checklist.md) include the slower Balanced indexing tradeoff and open clean-machine, licensing and distribution gates.

### 2026-12-17 - Installed release checks

- Added a checked NSIS finalization step and an installed catalogue test script. Removed the generic AppData deletion option and unconditional startup entry removal. Verified first-launch dismissal and two per-user installations in a Unicode directory. The first build opened saved faces but failed to load models during fresh indexing. Switched YuNet and SFace to OpenCV's buffer APIs with hash verification before inference. Model versions and saved embedding compatibility are unchanged.
- Passed 141 backend tests, model checks, dependency checks, PyInstaller verification, Tauri rebundling, NSIS finalization and all 1,421 installer input hashes. Reinstalled the corrected package and resumed the previously blocked job through all 84 public photos. Verified fresh indexing, schema 6 upgrade, automatic and manual backups, storage move, cache clearing, review and corrections with undo. The user verified installed photo actions. The pasted sample matched its original.
- Removed the disposable installation after verification. Both uninstall checks passed. The final check found no remaining registration, shortcuts or running app and compared 101 unchanged files. See the [release checklist](release-checklist.md) for the checksum, warnings and remaining clean-system and distribution checks. Milestone 10 remains local and unsigned.

## 2026-12-18 - Milestone 10.1, background Review saves

- Added ordered background saves for confirming, rejecting and skipping sets. The UI leaves other sets available, preserves selections, shows failures and defers normal exit during saves. The service commits the edit, history and completion receipt together. Schema 7 and the recognition models are unchanged.
- Batched reference queries and limited candidate lookups and UI refreshes. Added backend recovery tests, a synthetic benchmark and a production UI test with simulated slow saves. Updated the packaged catalogue test to check queued saves and Undo.
- Passed 146 Python tests, three Rust tests, formatting, TypeScript/Vite, the Edge test and packaged sample checks. Verified a SQLite snapshot and applied the unsigned 0.2.1 update in place. Verified installation files and unchanged catalogue and configuration hashes. See [measurements](performance.md) and [release checks](release-checklist.md). A native check on a large library remains open.

## 2026-12-19 - Milestone 10.2, background People saves

- Created local checkpoint `8009a47` before changing the 0.2.1 source. Extended the existing Review queue to ordered renames and merges on schema 7. Kept confirmation, failure recovery, Undo and the existing storage identifier.
- Added nonblocking merge previews, pending name updates, per-person conflict checks and shared save status. Kept users on the current screen after confirmation.
- Passed 149 tests with `python -B -m pytest backend/tests -q`, `npm.cmd --prefix apps/desktop run build`, Rust formatting, the extended headless Edge test and packaged catalogue checks. See [release checks](release-checklist.md) for the burst, restart and Undo tests.
- Backed up and verified the catalogue before the local 0.2.2 update. Checked the installed binaries, 1,419 resources, a disposable service restart and unchanged catalogue and settings hashes. Native responsiveness on a personal library still needs user feedback.

## 2026-12-23 - Milestone 10.3, Windows x64 prerelease

- Prepared FaceGallery 0.2.3, its MIT license, third-party notices, installer checksum and [release notes](releases/v0.2.3.md). Updated the packaged restart check to read the desktop version. Kept schema 7 and storage paths unchanged.
- Documented installation, upgrades, recognition, review and performance. Captured six light-mode screenshots from the running WebView2 app with an isolated catalogue of 16 fictional portraits. Confirmed both suggestions for Kai in Review and reopened the demo to verify four matching photos.
- Passed the backend, delayed-save UI, packaged service and installer payload checks. See [release checks](release-checklist.md) for details and remaining clean-machine testing.
