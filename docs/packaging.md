# Building and testing FaceGallery for Windows

The candidate targets **Windows 11 x64**, CPU inference and a per-user installation. Version 0.2.3 is an unsigned prerelease. Use a disposable Windows account or VM for installation tests. The app and installer are unsigned. Windows may warn about an unknown publisher. Verify provenance and the SHA-256 file before running it. A checksum from the same folder detects corruption but cannot authenticate the publisher.

## Build from source

Use the [desktop and backend setup](development.md) and install the pinned models. The build machine needs the Rust MSVC toolchain, Windows SDK, npm dependencies, Python 3.11 x64 project environment and the corresponding lockfiles. Allow several GB of free space for compiler output, staging directories and installer downloads. Run these commands in a project PowerShell session from the repository root.

```powershell
backend/.venv/Scripts/python.exe -m pip check
backend/.venv/Scripts/python.exe scripts/verify_models.py
backend/.venv/Scripts/python.exe -m pip install --only-binary=:all: --target .cache/m10/tools --index-url https://pypi.org/simple -r backend/build-requirements.lock
./scripts/build_windows.ps1
```

Install the build prerequisites once into an empty tools directory. If script execution is restricted, run the individual commands in the reviewed script in the same shell. The script sets temporary and package cache paths for this session. The initial build can require internet access for Tauri tools and Microsoft's offline WebView2 redistributable.

1. `scripts/build_backend.py` checks tool versions and model hashes, freezes a one-folder Python application and runs a CPU inference self-test. The entry point accepts setup, picker, service and verification modes. Every fresh build has its own ignored working directory.
2. `scripts/prepare_release.py` stages the frozen runtime, strips unused sample datasets and video codecs, verifies the staged binary and prepares notices and the Tauri configuration. Keep the generated files under `.cache/m10` private. They include local paths.
3. Tauri builds the `packaged` feature with the generated configuration and bundles the resource tree. A source-only build with `--no-bundle` still needs the checkout and development environment. The packaged program always resolves its backend beside its own executable.
4. `scripts/finalize_installer.py` checks the generated Tauri template and recompiles it with NSIS 3.13 to remove the generic startup deletion and app-data deletion option. `scripts/verify_installer.py` compares the compressed payload to the staged file hashes. Use only the final installer after the complete build succeeds and writes a matching checksum under `apps/desktop/src-tauri/target/release/bundle/nsis/`. Use `-ReuseBackend` only if Python code, models, schemas and dependencies are unchanged.

For backend verification run the following with a public sample directory of supported face images. The script uses temporary storage and a restricted PATH. It checks authentication, indexing, restart, counts and SQLite integrity. With `--picker` it opens a test folder dialog for five seconds and checks that it closes when its parent exits.

```powershell
backend/.venv/Scripts/python.exe scripts/smoke_test_release.py apps/desktop/src-tauri/target/release/Backend/FaceGallery-Backend.exe <sample-folder> --picker
```

## Testing an installed backend

From the repository root, run the following with an installed test copy and a flat public fixture folder containing at least two recurring subjects in PNG portraits. Each run name must be new and alphanumeric. The test stores generated face data in the ignored `.cache/m10` directory. Use only disposable fixtures.

```powershell
backend/.venv/Scripts/python.exe -B scripts/qualify_catalogue.py "<install-directory>" fresh01 --samples "<fixture-folder>"
backend/.venv/Scripts/python.exe -B scripts/qualify_catalogue.py "<install-directory>" upgrade01 --samples "<fixture-folder>" --legacy "<v6-test-backup>"
backend/.venv/Scripts/python.exe -B scripts/qualify_catalogue.py "<install-directory>" upgrade01 --reopen
```

Run the last command again after uninstall and reinstall. The legacy test copies a v6 fixture database registered to that same sample folder into an independent profile and compares the upgraded records to the automatic backup. The fresh test pauses and resumes processing and exercises edits. Use a fixture with review suggestions to test queued decisions and Undo. After the desktop build, run `backend/.venv/Scripts/python.exe -B scripts/test_review_ui.py "<path-to-msedge.exe>"` for an isolated browser test with simulated slow saves, a delayed merge preview, overlapping renames and failed edits. Both verify that moving storage, clearing previews and restarting preserve recognition and manual corrections.

## Installing and recovering

1. Allow pending saves to finish. Make a verified catalogue backup through Settings · Storage, then quit all copies, including the tray icon. Keep storage outside the installation tree. For protection against drive failure, copy the verified backup to another private drive.
2. Run `FaceGallery_0.2.3_x64-setup.exe`. Choose a writable installation folder on a drive with free space. Launch **FaceGallery** through its shortcut or `FaceGallery.exe` inside that folder. Keep the adjacent Backend and Notices directories intact.
3. For new storage pick a writable sibling folder outside the install and photo trees. For an existing setup the identifier stays `org.facephotomanager.desktop`. Reconnect missing drives before continuing. See [storage](storage.md) for moving data, cache, scratch and WebView2 together.
4. Use **Update library** only after reviewing the backup prompt for older catalogues. For rollback, quit all copies and preserve the current data and backups. Restore a verified matching backup using a separate recovery location before opening an older version. Never point an older build at a newer live schema.
5. If model or backend files are missing, quit and repair the installation from a trusted build. Leave originals, the bootstrap and application storage intact. Removing the app should leave those directories available for a reinstall.

The bootstrap pointer and instance lock remain in per-user app configuration. Shortcuts, registration, installer temporary files, shared WebView2 runtime, crash reports, antivirus and Windows-managed data may still use the system drive. Backend service temporary files use Scratch. The per-user WebView2 profile uses the chosen location. Catalogue data includes biometric information and relies on Windows account and disk protections. Keep the data, logs and backups private.

See [third-party notices](../THIRD_PARTY_NOTICES.md) and [remaining qualification work](release-checklist.md) before sharing a build.
