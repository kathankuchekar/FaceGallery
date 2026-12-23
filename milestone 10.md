# Milestone 10 — FaceGallery Windows release candidate

**Status — Approved and implemented as a local release candidate.** Started from Milestone 9.3 (`7cfd458`). [Results](docs/performance.md) and [remaining release gates](docs/release-checklist.md) cover qualification. Keep publishing, signing and project license selection separate.

**Goal** — Install FaceGallery on a clean Windows 11 x64 PC, disconnect from the internet and organize a large photo collection without installing Python, Node.js, Rust or development tools. Verify the installer itself also works offline.

**Candidate** — Windows displays **FaceGallery 0.2.0**. The identifier remains `org.facephotomanager.desktop` so existing installations can find their storage configuration. The installer was tested on the development PC with an isolated profile and the test installation was removed. A clean offline machine, project license and signing decision remain outstanding.

## Original implementation sequence

1. Read [AGENTS.md](AGENTS.md), [context.md](context.md) and the latest [progress log](docs/progress.md). Record the post-UI commit and any uncommitted work. Preserve the new layout and interactions.
2. Recheck the observations below against the updated screens. Agree on the remaining scope, then obtain Milestone 10 implementation approval.
3. Start with 10.1. Measure the updated UI before tuning it. Use the same inputs and hardware for before-and-after comparisons.
4. Record completed work, commands, results, outstanding risks and the next step in the progress log after each phase. Keep personal paths, photo samples and biometric data out of Git.

## Constraints and existing evidence

- Keep Tauri 2, React, TypeScript, Python 3.11, FastAPI, SQLite and CPU-based OpenCV DNN with the pinned YuNet and SFace models. Preserve model and preprocessing compatibility.
- Keep one catalogue across all source folders. Originals are read-only. No full-resolution library copies. Preserve person IDs, names, confirmed decisions, separations, album membership and undo history.
- Reuse saved detection results, including zero faces, and compatible embeddings. Browsing, restarting, rescanning unchanged files and clearing previews must trigger zero repeat inference for completed photos.
- Use disposable catalogues for development and migration tests. Never upgrade the personal catalogue as part of release testing. Keep Windows login launch and automatic resolution of pending matches opt-in.
- The previous 10,000-file benchmark took 20.73 seconds on an Intel Core Ultra 5 125H for metadata scanning and queue creation with tiny generated PNGs. It did not measure real recognition throughput or rendered frame rates.
- The [recognition replay](docs/evaluation.md) produced 37 pending suggestions with the original rule, 30 with Balanced and 21 including a second pass across five orders of the same 200 public portraits. No mixed groups were observed. Use these as regression checks, with separate testing for difficult personal photos.

## 10.1 — Establish a performance baseline

| Workload | What to measure |
| --- | --- |
| 100 photos, then 500–1,000 representative real photos | Cold and warm startup, time to first thumbnails, detection, embedding, matching, photos and faces per minute |
| 5,000 and 10,000 photos | Scanning, album queries, cached and uncached scrolling, UI response while indexing, pause and resume |
| 50,000 synthetic catalogue entries | Pagination, search, sorting, review and database query latency |
| 100,000 synthetic face vectors | Matching time and memory with realistic numbers of representatives per group |

Use public samples and an authorized read-only photo source with isolated storage. Label synthetic workloads separately. Record hardware, build, image dimensions, face counts, cache state and power mode. Repeat runs and report median and 95th-percentile latency where sample counts permit. Measure the whole process tree, including WebView2 and Python, plus disk activity on each volume.

### Proposed targets on the reference PC

| Metric | Target |
| --- | --- |
| Cold / warm launch to usable Library | Under 5 s / 3 s, excluding first-run choices |
| Cached Library / People | Under 1 s each |
| Cached person album | Under 500 ms |
| Cached scrolling | Aim for 60 FPS and report slow frames |
| Idle CPU / combined memory | Below 2% average / aim for under 500 MB |
| Combined memory during indexing | Aim for under 1.5 GB |
| Pause acknowledgment | Under 1 s, report time to finish in-flight work separately |

These are targets pending measurement. Document misses, causes and tradeoffs. Data loss, repeated inference on completed unchanged inputs and unauthorized source changes are release blockers.

## 10.2 — Database and recognition

- Profile SQLite queries for distinct photos, multi-person albums, People, Review, duplicate groups and progress. Inspect query plans before changing indexes. Evaluate WAL only with evidence of benefit and verified backup, move and recovery behavior.
- Benchmark a bounded in-memory index of compatible representatives. Refresh affected groups after matching, edits, undo, source changes and redetection. Reject stale comparisons before committing. Fall back to bounded database reads when memory is tight.
- Measure reuse of duplicate comparisons after an edit. Preserve **Keep separate** and require explicit approval for merging established groups.
- Test batched cache timestamps, progress writes and small embedding transactions. Preserve resumable checkpoints and reject stale file revisions.
- Replay labeled inputs before and after each optimization. Investigate changed assignments, false merges, missed genuine matches and review counts. Keep recognition thresholds and model weights stable during performance work.

## 10.3 — Gallery and UI performance

At the planning checkpoint, missing thumbnails render under the shared catalogue lock, individual previews cross the native bridge separately, and the bridge holds a shared service lock during requests. People retrieves the entire directory before slicing it in React.

- Profile these paths again after the UI changes. Move expensive decoding outside the shared lock. Recheck source authorization, file revision and cache location before saving. Protect cache clears and moves from stale writes.
- Prioritize visible thumbnails, preload a bounded number of nearby rows, combine duplicate requests and cancel obsolete work. Benchmark batching and binary delivery while keeping access restricted to validated IDs.
- Measure bounded parallel reads through the native bridge. Ensure a long operation cannot unnecessarily block progress, pause or navigation. Preserve orderly shutdown and safe edits.
- Page, search and sort large People lists in the backend. Keep scroll position and valid selections across navigation. Reduce idle polling and refresh affected views when catalogue state changes.
- Verify the revised UI with keyboard navigation, small windows, high DPI, empty catalogues, unavailable drives, loading states and recoverable errors. Include application and model versions in About.

## 10.4 — Background processing and recovery

- Benchmark Eco, Balanced and Performance modes. Keep Balanced as the default. Compare OpenCV and numerical-library thread limits, then test a second inference worker only if useful. Require bounded memory, consistent results and responsive browsing.
- Prioritize interactive work over background processing. Reduce idle and minimized activity. Verify monitoring, reconciliation, battery pause, tray close, reopen, explicit Quit and optional delayed Windows login launch.
- Test duplicate launches, backend crashes, interrupted jobs, unplugged drives, temporary read errors, corrupt previews and low space on each managed volume. Retry safely without duplicate records or lost corrections.
- Verify that upgrades and uninstall handle only startup entries owned by the installation. Test login changes on an isolated Windows profile.

## 10.5 — Standalone backend and installer

The current release executable locates the checkout's Python virtual environment for **storage setup**, **folder selection** and **the main service**. Package and test all three paths.

1. Pin a compatible PyInstaller build dependency separately from runtime requirements. Build a Windows x64 one-folder distribution to avoid extracting a Python runtime at every launch. Include Tcl/Tk for the existing dialogs, native libraries, SQLite schemas, migrations, model manifests and required package data.
2. Bundle the runtime directory using Tauri resources and launch the packaged child from Rust. Keep development startup explicit. Production must work without the checkout, a virtual environment or developer PATH entries.
3. Preserve loopback-only service binding, per-session authentication, private token handoff, startup readiness checks and parent-exit cleanup. Give actionable errors for missing or damaged components.
4. Verify model hashes against pinned manifests at build and startup. Check redistribution terms for the exact artifacts. Resolve any outstanding permission before distributing weights. A release claiming fully offline setup must include all required assets or a verified offline provisioning kit.
5. Produce one NSIS installer with a destination picker, Start Menu shortcut, optional desktop shortcut, offline WebView2 installation support, space checks, upgrade and uninstall. Measure installer size, installed size and peak temporary space.

References include [PyInstaller operating modes](https://pyinstaller.org/en/stable/operating-mode.html), [Tauri resources](https://v2.tauri.app/develop/resources/) and [Windows installers](https://v2.tauri.app/distribute/windows-installer/).

## 10.6 — Storage, privacy and release documentation

- Recommend a writable storage folder beside the installation on the selected drive. Keep persistent Data, ImageCache, Scratch and WebView2 separate from installed files. Respect existing selections. Never initialize a replacement catalogue silently when a drive is missing.
- Measure system-drive writes during installation, first launch, indexing, update and uninstall. Document bootstrap, registration, installer staging, shared WebView2 and OS-managed writes. Keep bulk files and build scratch space on the selected non-system drive where possible. Leave existing toolchains and machine-wide environment settings unchanged.
- Test cache limits, verified migration, interruption recovery, safe cleanup, low-space warnings and bounded redacted logs. Preserve manual and migration backups. A proposed policy of five rotating routine backups requires explicit approval before enabling automatic removal.
- Check that photos, embeddings, session secrets and private paths stay out of logs, network traffic, Git and installer contents. Document local database sensitivity and reliance on Windows file permissions.
- Audit Python, native libraries, codecs, fonts, icons, Tauri, frontend dependencies, WebView2 and model weights. Prepare third-party notices and attribution. Confirm the project license with the owner before adding it.
- Prepare `docs/packaging.md`, `docs/performance.md`, `docs/release-checklist.md`, `THIRD_PARTY_NOTICES.md`, `CHANGELOG.md` and updated README instructions. Document supported Windows versions, measured hardware needs, recovery and any unsigned-build warnings.

## 10.7 — Release checks

- [ ] Install with networking disabled on a clean Windows x64 machine or VM without development tools. Exercise the offline WebView2 path and a machine with the runtime already installed.
- [x] Test non-system installation, spaces and Unicode paths, independent storage locations and first-run cancellation.
- [x] Upgrade a disposable copy of an older catalogue. Compare IDs, assignments, embeddings, corrections, registrations, settings and job state. Verify restoring a test backup, SQLite integrity and foreign keys.
- [ ] Index multiple overlapping and removable sources. Verify shared photos appear once in each applicable album and infrequent groups follow the visibility setting.
- [x] Verify installed-app detection, embeddings, grouping, review, merge, split, undo, cache clearing and restart. Confirm unchanged photos reuse saved results.
- [x] Test Windows default-app opening, Explorer reveal and clipboard copy with disposable fixtures. Compare pasted bytes and confirm originals are unchanged.
- [ ] Exercise pause, resume, cancellation, reconnect, crash recovery, storage moves, missing models, tray exit and login launch. Verify no orphaned backend or locked catalogue remains.
- [x] Upgrade the catalogue, uninstall and reinstall. Confirm originals and persistent data survive and the existing catalogue can be reopened.
- [ ] Verify interactive in-place upgrade and rollback from a previous installer on a disposable Windows machine.
- [x] Record measured performance, failed or skipped checks and remaining limitations. Obtain user confirmation for the device-dependent checks performed.
- [x] Produce a versioned installer, SHA-256 checksum, notices and release notes. Keep public GitHub publication and signing separate until authorized.

## Implementation map

| Area | Main files to inspect or change |
| --- | --- |
| Python backend | `backend/app/` catalogue, storage, indexing, previews, recognition, profiles, people, detection, embeddings, setup, picker and service modules |
| Desktop UI | `apps/desktop/src/` Library, People, Review, Indexing, Recognition, Catalogue and navigation components, adjusted to the revised UI |
| Native integration | `apps/desktop/src-tauri/src/` service, catalogue, startup and background modules, `Cargo.toml` and `tauri.conf.json` |
| Tooling | Proposed `scripts/build_backend.py`, `scripts/build_windows.ps1`, application and recognition benchmarks, package verification and release smoke tests |
| Regression coverage | `backend/tests/`, Rust tests, disposable native fixtures and the release checklist |

## Verification commands

Run from the repository root during implementation. The installer command requires the packaged backend and release configuration from 10.5. Record actual outcomes alongside the post-UI baseline.

```powershell
backend/.venv/Scripts/python.exe -m pytest backend/tests -q
backend/.venv/Scripts/python.exe -m pip check
backend/.venv/Scripts/python.exe scripts/verify_models.py
backend/.venv/Scripts/python.exe scripts/evaluate_matching.py
backend/.venv/Scripts/python.exe scripts/evaluate_incremental.py
backend/.venv/Scripts/python.exe scripts/benchmark_indexing.py
backend/.venv/Scripts/python.exe scripts/benchmark_matching.py
npm.cmd --prefix apps/desktop run build
cargo fmt --check --manifest-path apps/desktop/src-tauri/Cargo.toml
cargo test --locked --release --manifest-path apps/desktop/src-tauri/Cargo.toml
./scripts/build_windows.ps1
```

## Deferred work

GPU inference, model replacement, HEIC/RAW and video support, duplicate photo detection, timeline and event grouping, natural-language search, automatic updates, catalogue encryption and cloud features stay outside this release plan. The approved appearance work shipped in Milestone 9.3.
