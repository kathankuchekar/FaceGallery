# FaceGallery · local Windows x64 candidates

## 0.2.3 · Windows x64 prerelease, 2026-12-23

- [x] Checked Python dependencies and pinned model files. Passed 149 backend tests, the delayed-save Edge test and the production frontend build.
- [x] Reopened the packaged service with 16 sample photos and verified 16 faces, 16 vectors and four groups on both starts. Exercised the packaged API on an isolated 84-photo catalogue, including corrections, Undo, backup, relocation and restart.
- [x] Checked the six light-mode README captures in an isolated demo using the packaged desktop. Verified the two confirmed review suggestions persisted across restart.
- [x] Verified the Microsoft signature on the offline WebView2 installer. After a Windows sharing violation during bundling, recompiled the generated NSIS script with the catalogue-preserving changes and verified 1,422 inputs. The NSIS language warning and optional PyInstaller import warnings persist.
- [x] Built `FaceGallery_0.2.3_x64-setup.exe` (433,365,299 bytes, SHA-256 `CB27CDC37A98601A5226ADE5E22101ADB6965EEB23B1EC1E5705656FEB9A3600`).
- [ ] Test setup, upgrade and uninstall on a clean offline Windows machine. FaceGallery remains unsigned.

## 0.2.2 · People saves, 2026-12-19

- [x] Passed 149 backend tests, TypeScript, Vite, Rust formatting and the headless Edge test with slow saves and a delayed merge preview. The test renamed one person while the preview loaded, saved two more names during a merge, retried a failed rename and checked the Undo guard.
- [x] Exercised a 20-group merge and 30 renames on a 10,000-photo synthetic catalogue. Undo restored the original directory. With the packaged service on an isolated 84-photo library, repeated each of 14 submissions, reopened the library and reversed all 14 edits. Compared photos, faces, people, recognition and assignment records.
- [x] Verified 1,421 inputs for `FaceGallery_0.2.2_x64-setup.exe` (433,297,385 bytes, SHA-256 `BD26ECA9A97DBA2CD4EA8D1B6168D8C10142726E7A490F244549E98C1ABCE683`). Verified the Microsoft signature of the embedded WebView2 installer. The optional PyInstaller imports and NSIS fallback language warning described below persist.
- [x] Updated the existing 0.2.1 per-user installation after a verified database snapshot. Checked registration, installed executable and backend, then compared catalogue, backup, settings and bootstrap hashes.
- [ ] Confirm native responsiveness during a long session on a large library. Clean-machine and public release checks remain open. The local application is unsigned.

## 0.2.1 · Review update, 2026-12-18

- [x] Passed 146 backend tests, three Rust tests, formatting, TypeScript and Vite. The headless Edge test ran the production UI with simulated delays and validated consecutive confirmations, preserved selection, retry, navigation and portrait reuse.
- [x] Verified 1,421 installer inputs for `FaceGallery_0.2.1_x64-setup.exe` (433,565,162 bytes, SHA-256 `BA13201FF8BE2081E0EFE0B05D836E2C50992424E82EF8F121CA2604E8EF3C50`). The NSIS fallback translation warning below persists.
- [x] Tested the packaged service on a disposable 84-photo library, including queued review, undo, storage relocation and restart. Verified the same fixture using the installed backend.
- [x] Applied a silent per-user upgrade from 0.2.0 after verifying a backup. Confirmed registration, installed executable and 1,419 resources. The catalogue, settings, bootstrap and backup hashes remained unchanged.
- [ ] Check native Review responsiveness on a large library. Interactive installer, clean-machine and distribution checks remain open. This update is local and unsigned.

## 0.2.0 · original candidate

**Decision** — The local Windows x64 installation passed the catalogue tests below. Public release remains on hold. This host has a developer toolchain and WebView2 already installed. Testing with a restricted PATH cannot establish offline compatibility on a clean computer.

## Run record

- [x] Pushed Milestone 9.3 as `7cfd458`. Milestone 10 changes and the unsigned installer are local.
- [x] Passed 141 Python tests, dependency checks, model hash and CPU compatibility tests, public recognition replays, TypeScript/Vite, Rust formatting and three Rust release tests. See [performance](performance.md).
- [x] Verified a filtered PyInstaller build, including CPU inference and native clustering. PyInstaller warned about optional `tzdata` and `scipy.special._cdflib` imports. The exercised paths worked.
- [x] Exercised packaged setup with an existing isolated bootstrap in a Unicode path, session authentication, indexing, previews, restart and SQLite checks with developer directories removed from PATH. The two launches preserved all detection, embedding and person records for 84 public photos, 84 embeddings and 21 groups.
- [x] Opened the packaged desktop in an isolated configuration. A duplicate launch exited. The user confirmed Library, People, zoom, album navigation and cancelling the folder picker. The sample database had zero processing errors, passed integrity checks and had no foreign key violations.
- [x] Found a picker still running after desktop exit. Added a parent-process watcher and tested the rebuilt picker with its parent exiting while the dialog was open. Checked the updated packaged service twice again. No change to the personal catalogue.
- [x] Built the unsigned x64 NSIS installer with an offline WebView2 installer. Windows verified Microsoft's signature on the embedded runtime input. Checked the generated resource map, backend, notices and install directory page. Matched SHA-256 digests for all 1,421 inputs inside the compressed installer. This checks contents independently of the installer execution tests below.

| Artifact | Reference build |
| --- | --- |
| Installer | `FaceGallery_0.2.0_x64-setup.exe` · 433,563,502 bytes (413.48 MiB) |
| Installer SHA-256 | `C4AAD99BCF6055A5267842867E30EC1DCA58374036D44F11779169F3AC7C5EEE` |
| Installed files | 291,883,170 bytes (278.36 MiB) before filesystem overhead, shared WebView2 and user storage |

Builds can differ. Check each build's own companion checksum. The generated license inventory lists 755 entries and 375 distinct texts. It includes build-only entries and components marked for review.

## Installed Windows checks

- [x] Per-user silent setup in a non-system folder with spaces and accented characters. Verified both shortcuts and installation registration, first-run dismissal without a bootstrap, the selected D-drive storage and empty Library. Setup used the existing WebView2 runtime.
- [x] Found that OpenCV's filename loader failed on the accented installation path. Switched both engines to verified ONNX buffers. Installed the fix in the same location. The previously paused job resumed at zero and completed all 84 public photos without processing errors. A separate fresh run verified review, split, merge, undo, rename, search, cache regeneration, backup and storage relocation.
- [x] Upgraded a disposable copy of a v6 public test backup to v7. Compared photo IDs, detections, embeddings, people, assignments, corrections, source registrations, memberships, jobs, match candidates and earlier metadata to the automatic backup. Verified integrity and foreign keys. Reopened the moved catalogue after uninstall and reinstall and compared the saved recognition and correction rows.
- [x] Removed the standard deletion checkbox, recursive AppData cleanup and unconditional Run-value deletion from the final NSIS script. The remaining startup hook matches the exact executable command and skips update mode. NSIS warned about the fallback key `choowHowToInstall`. The English file defines the current spelling `chooseHowToInstall`. Interactive upgrade still needs checking.
- [x] The user verified Open Original Photo, Show in File Explorer and Copy Image File in the installed desktop. The pasted 37,464-byte PNG matched its source SHA-256. The final uninstall exited successfully and left no test installation directory, shortcut, app registration or running app. All 101 checked sample, configuration, catalogue and backup files had unchanged hashes.

## Required before public distribution

Use a clean disposable Windows 11 x64 account or VM with snapshots. Copy only the installer, its checksum and public fixtures. Do not migrate a personal catalogue.

- [ ] Disconnect before setup. Test both with and without an existing WebView2 runtime and without developer tools. Verify a non-system install path with spaces and Unicode, shortcuts, first-run cancellation, custom storage, an unavailable drive and a first-run library.
- [ ] Exercise overlapping, disconnected and reconnected sources, review decisions, shared albums, infrequent groups, undo, backup, restore, cache clearing and moving storage. Verify installed-app open, reveal and copy using byte comparisons. Check original hashes after testing.
- [ ] Test low space on each volume, corrupt caches, interrupted indexing and upgrades, damaged models, backend crash, battery pause, tray and explicit Quit. Verify no extra process or lock remains. Check optional Windows startup before and after upgrade and uninstall, including collisions with a different installation.
- [ ] Test interactive in-place upgrade from an older installed application and verify full rollback using the backup on a clean system.
- [ ] Measure time to usable Library, frame rates, high DPI and keyboard behavior, peak temporary and system-drive writes, network isolation, full-process idle CPU and memory, peak indexing memory, pause timing and search and Review latency at scale against [the targets](../milestone%2010.md). Repeat under controlled power and cache conditions.
- [ ] Review component notices, third-party redistribution, icons, native dependencies, project license and code signing with the owner. The project adopted MIT for its own code in 0.2.3. Clean-machine testing and signing remain open.

See [build and recovery instructions](packaging.md) and [release notes](../CHANGELOG.md).
