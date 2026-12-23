# Developing FaceGallery on Windows

[Back to FaceGallery](../README.md)

## Run the desktop shell

From the repository root in Windows PowerShell, create the development environment on the checkout drive. Python 3.11 must include Tk for the native storage picker. When disk space is tight, use the session cache settings below before installing dependencies.

```powershell
py -3.11 -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.lock
backend/.venv/Scripts/python.exe scripts/verify_models.py --download
Set-Location apps/desktop
npm.cmd ci
npm.cmd run tauri -- dev
```

The first-run dialog recommends the writable checkout’s Git-ignored `local-data` directory and shows the data and cache paths and free space. Browse to separate parent locations if desired, then confirm. The app creates its WebView2 profile and scratch directories beside the image cache. The tiny bootstrap pointer lives in the application's per-user config directory. Reconnect an unavailable drive and choose Retry. Cancel exits setup. For an isolated test, set `$env:FPM_DEV_HOME = Join-Path (Get-Location) '.cache/m2-demo'` **from the repository root** before launch.

The Vite development server uses `127.0.0.1:1420`. Python binds a separate OS-assigned loopback port. The sidebar should report **Local service ready · v0.2.3**. Close and relaunch to check that the same storage is reused. The development executable requires the checkout and its Python environment, including when built in release mode.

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
