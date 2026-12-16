# FaceGallery · Face Photo Manager

This repository contains the Windows desktop app, its local recognition service and the development tools. The app appears as **Face Photo Manager** in Windows. Model weights are downloaded separately. Keep personal catalogues and photos outside the repository.

Face Photo Manager is a local-first desktop project for organizing photos by person. It indexes JPEG, PNG and WebP metadata from selected folders into a single SQLite catalogue. Library displays a scrolling thumbnail grid with filenames, dimensions, sizes and availability. People groups compatible saved faces across every registered source.

## Appearance and navigation

Open **Settings · Appearance** to choose Light (default), Dark or System. System follows changes to the Windows color scheme. Photo size applies to Library and albums. Portrait size applies to People and face management. Each setting is saved in the catalogue and follows a verified data move.

Hold **Ctrl** and scroll, or press **Ctrl +** or **Ctrl −** in a grid to adjust thumbnail size from 50% to 200%. Click the percentage or press **Ctrl 0** to reset the active grid. Ordinary scrolling leaves zoom unchanged. The People page displays up to 48 groups at a time. Larger face previews regenerate on demand from available originals without repeating face detection or matching.

A new or current catalogue opens without an upgrade prompt. For older catalogues, choose **Update library** to back up and update, or **Later** to defer. The button remains in Library and the dialog can appear again on the next launch until the upgrade succeeds.

## Automatic indexing

Automatic indexing is enabled on fresh catalogues. Adding a folder now discovers photos, detects faces and updates People automatically. Watch **Indexing** for progress and use **Settings · Indexing** to change startup, monitoring, performance and tray behavior. Windows sign-in launch and tray mode are off by default.

See [automatic processing and recovery](docs/indexing.md) for job controls, low-space behavior and testing.

## Smarter review

Open **Review** to confirm similar appearances together or check possible duplicates. In **Settings · Recognition**, analyze pending matches before deciding whether to apply them. Automatic resolution of pending suggestions is off by default. See [recognition settings and safeguards](docs/recognition.md).

## Use the catalogue

1. Open **Source Folders → Add Folder** and select a directory. The app queues a recursive scan of this source. **Indexing** shows the latest scan per source and the count of new or changed files.
2. Open **Library** and scroll to load more results. To check overlap, add a subdirectory of the first source. Shared photos appear once. **Rescan Folder** refreshes metadata. An incomplete scan preserves earlier entries, and a missing original can remain visible as unavailable.
3. **Remove from Catalogue** asks for confirmation and detaches the source. Files stay on disk. Photos with another registered source stay visible, and historical photo and face IDs are retained.
4. In **Settings · Storage**, select **Back up catalogue** to save a verified SQLite snapshot under the selected data directory's `backups` folder. Use **Move all application storage** for the recommended folder or **Choose another folder** to select a parent. Confirm, quit completely and reopen. See [storage migration and cleanup](docs/storage.md).

The current catalogue records metadata without copying originals. Scans skip linked directories, application storage, and unsupported formats. Interrupted work resumes by default. A paused job waits for you to resume it.

## Detect faces and save embeddings

Use **Library → … → Detect Faces** on one photo. For a v1 through v5 catalogue, review the **Update library** prompt. Older app versions require the previous database backup. Version 2 can still detect faces without upgrading.

New detections on version 3 or later automatically save SFace embeddings locally. For existing detections, open **View Faces → Generate missing**. Choose a face and **Align preview** to inspect the upright crop. See [embedding storage, privacy and tests](docs/face-embeddings.md). Manual controls remain available alongside automatic processing.

## Find people across folders

Open **People → Find People** after generating embeddings. The default **Minimum photos per person** is three distinct photographs. Press Enter after editing the minimum. **Show infrequent people** temporarily reveals smaller groups. Named and manually confirmed people remain visible below the minimum. Select a group to see its photos. A photo with two people appears once in each album. **Review** lets you confirm, reject or skip uncertain suggestions. See [matching behavior](docs/facial-matching.md) and [evaluation results](docs/evaluation.md).

Use **Manage Faces** inside an album to move, split, remove or ignore individual faces. Select multiple people to see photos of everyone together, any of them, or preview a merge. See [editing, undo and redetection](docs/people-management.md).

New sources are processed in the background by default. Find People remains available to match pending embeddings. Viewing saved groups does not rerun the models.

**View Faces (N)** reads the saved result, including zero, after restart or cache clearing. Toggle landmarks, boxes and confidence or select a face to highlight it. Only **Detect Faces Again** forces another run for an unchanged photo. The original must be available for the inspection preview. Detection runs on your CPU and does not identify people or scan the library for matches. See [detection and evaluation notes](docs/face-detection.md).

## Browse and copy photos on Windows

Double-click a thumbnail or use its **… → Open Original Photo** menu item to launch the default image app. **Show in File Explorer** selects the original. **Copy Image File** replaces the clipboard with a Windows file list. Navigate to a destination in Explorer and press Ctrl+V to create a copy. The source must remain available until paste completes.

In **Settings · Storage**, set the preview budget in MiB (default 512), clear generated previews, or choose another cache parent. The budget applies to JPEG payloads; SQLite metadata and filesystem overhead also use space. The app evicts least recently used previews first. The unified move copies the preview cache alongside data, scratch and WebView2. Advanced storage settings can move one category independently. Previews regenerate on demand with EXIF orientation applied and a maximum edge of 384 pixels.

Read [the project brief](context.md) for the architecture, [the repository instructions](AGENTS.md) for milestone boundaries, and [the progress log](docs/progress.md) for completed checks.

## Run the desktop shell

From the repository root in Windows PowerShell, create the development environment on the checkout drive. Python 3.11 must include Tk for the native storage picker. When disk space is tight, use the session cache settings below before installing dependencies.

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.lock
backend/.venv/Scripts/python.exe scripts/verify_models.py --download
Set-Location apps/desktop
npm.cmd ci
npm.cmd run tauri -- dev
```

The first-run dialog recommends the writable checkout’s Git-ignored `local-data` directory and shows the data and cache paths and free space. Browse to separate parent locations if desired, then confirm. The app creates its WebView2 profile and scratch directories beside the image cache. The tiny bootstrap pointer lives in the application's per-user config directory. Reconnect an unavailable drive and choose Retry. Cancel exits setup. For an isolated test, set `$env:FPM_DEV_HOME = Join-Path (Get-Location) '.cache/m2-demo'` **from the repository root** before launch.

The Vite development server uses `127.0.0.1:1420`. Python binds a separate OS-assigned loopback port. The sidebar should report **Local service ready · v0.1.0**. Close and relaunch to check that the same storage is reused. The development executable requires the checkout and its Python environment, including when built in release mode.

To build the Windows executable without creating an installer, run the following from `apps/desktop`:

```powershell
npm.cmd run tauri -- build --no-bundle
.\src-tauri\target\release\desktop.exe
```

If the system drive is short on space, place session caches under the checkout before running the commands above. Run this block from the repository root. Let the first-run picker control the WebView2 profile. If a previous development shell exported `WEBVIEW2_USER_DATA_FOLDER`, unset that session override before launch.

```powershell
$cacheDir = (New-Item -ItemType Directory -Force .cache).FullName
$env:TEMP = (New-Item -ItemType Directory -Force (Join-Path $cacheDir temp)).FullName
$env:TMP = $env:TEMP
$env:npm_config_cache = Join-Path $cacheDir npm
$env:PIP_CACHE_DIR = Join-Path $cacheDir pip
$env:CARGO_BUILD_JOBS = '1'
```

To run the backend and native supervision tests from the repository root, use:

```powershell
backend/.venv/Scripts/python.exe -m pytest backend/tests
cargo test --locked --release --manifest-path apps/desktop/src-tauri/Cargo.toml
```

To start just the health service and probe it with a private test session, run `backend/.venv/Scripts/python.exe scripts/dev-backend.py`. Press Enter to stop it. Desktop launches manage their own separate session.

**Development storage audit (December 11, 2026).** The checkout and Python 3.11 interpreter are on D:. Milestone 2 uses `backend/.venv` on the checkout drive. Both `CARGO_HOME` and `RUSTUP_HOME` already resolve to D:, so retain them. With `CARGO_TARGET_DIR` unset, the native build uses `apps/desktop/src-tauri/target` on D: (1,371 MiB observed). Leave this default to use the executable path above. For a future checkout on a cramped volume, set a project-specific `CARGO_TARGET_DIR` on a roomy drive for that shell and adjust the executable path accordingly.

The default npm and pip caches on C: measured 351.1 and 693.5 MiB respectively. The workspace npm cache measured 369 MiB, the test WebView2 profile 9 MiB, and desktop dependencies 199 MiB on D:. The shell's default TEMP and TMP also point to C:. Use the session block above **before** installing or building. It affects future writes, leaves existing caches and toolchains in place, and changes no machine-wide settings. At audit time C: had about 56 MiB free and D: about 87 GiB.

## Check the Windows development environment

Run these commands in PowerShell from the repository root.

```powershell
git status --short --branch
git --version
node --version
npm.cmd --version
rustup show active-toolchain
rustc -vV
cargo --version
python -B --version
```

| Component | Observed on December 11, 2026 |
| --- | --- |
| Operating system and shell | Windows x64, build 26300.9974, Windows PowerShell 5.1 |
| Git | 2.56.1.windows.2 |
| Node.js and npm | 26.15.0 and 11.21.3 |
| Rust | rustc and Cargo 1.100.1, rustup 1.29.3, stable x64 Windows MSVC toolchain |
| Native build tools | Visual Studio Build Tools and Community with x86/x64 C++ tools, Windows SDK 10.0.26100.0 |
| Desktop web runtime | Microsoft Edge WebView2 Runtime 158.0.4370.61 |
| Backend interpreter | Python 3.11.9 via `python`. The separate `py -0p` launcher reported no registered interpreters. |

To repeat the native prerequisite checks, look for a Visual Studio installation path, a matching SDK library, and a WebView2 version.

```powershell
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
& $vswhere -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
Get-Item "${env:ProgramFiles(x86)}\Windows Kits\10\Lib\*\um\x64\kernel32.lib"
'HKLM:\SOFTWARE\WOW6432Node','HKLM:\SOFTWARE','HKCU:\SOFTWARE' | ForEach-Object {
    Get-ItemProperty "$_\Microsoft\EdgeUpdate\Clients\*" -ErrorAction SilentlyContinue
} | Where-Object { $_.name -eq 'Microsoft Edge WebView2 Runtime' } | Select-Object name,pv
```

## Desktop shell dependencies

The shell uses the official React TypeScript template. Its npm and Cargo lockfiles live under `apps/desktop` and `apps/desktop/src-tauri`, respectively.

| Package | Version used | Compatibility check |
| --- | --- | --- |
| create-tauri-app | 4.7.5 | Official scaffold generator. Select its React TypeScript template and npm. |
| @tauri-apps/cli, @tauri-apps/api | 2.13.0 each | Tauri 2 desktop tooling and JavaScript API. Check generated Rust dependencies when scaffolding. |
| react, react-dom | 19.3.1 each | The renderer declares React ^19.3.1. |
| typescript | 5.9.3 | Preserves the TypeScript 5 baseline. [Upstream release](https://github.com/microsoft/TypeScript/releases/tag/v5.9.3) |
| vite, @vitejs/plugin-react | 8.4.2, 6.3.1 | The plugin accepts Vite 8. Both declare Node ^20.19.0 or >=22.12.0. |
| tailwindcss, @tailwindcss/vite | 4.3.5 each | The Tailwind plugin accepts Vite 8. |
| shadcn | 4.24.1 | The CLI requires Node >=20.18.1. |

To inspect the registry record for any candidate, substitute its package and exact version in this read-only query.

```powershell
npm.cmd view create-tauri-app@4.7.5 version engines repository.url
```

## Local development data

Keep original photos outside the checkout. Use `private-fixtures/` for local test images and `local-data/` for generated data or machine-specific configuration. Git ignores these directories at any depth. Keep session tokens out of source files and logs.

To verify ignore rules without creating private data, run:

```powershell
git check-ignore -v -- backend/.venv/example private-fixtures/example.jpg local-data/catalog.sqlite .env
```
