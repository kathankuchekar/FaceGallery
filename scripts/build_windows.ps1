param([switch]$ReuseBackend)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
try {
    $work = Join-Path $root '.cache/m10'
    foreach ($folder in @('temp','pip','npm','m10')) {
        New-Item -ItemType Directory -Force -Path (Join-Path $root ".cache/$folder") | Out-Null
    }
    $env:TEMP = $env:TMP = Join-Path $root '.cache/temp'
    $env:PIP_CACHE_DIR = Join-Path $root '.cache/pip'
    $env:npm_config_cache = Join-Path $root '.cache/npm'
    $env:CARGO_BUILD_JOBS = '2'
    $python = Join-Path $root 'backend/.venv/Scripts/python.exe'
    if (!$ReuseBackend) {
        & $python -B scripts/build_backend.py
        if ($LASTEXITCODE) { throw 'Backend build failed' }
    }
    & $python -B scripts/prepare_release.py
    if ($LASTEXITCODE) { throw 'Resource verification failed' }
    npm.cmd --prefix apps/desktop run tauri -- build --features packaged --bundles nsis --config (Join-Path $work 'release.json')
    if ($LASTEXITCODE) { throw 'Windows installer build failed' }
    & $python -B scripts/finalize_installer.py
    if ($LASTEXITCODE) { throw 'Installer verification failed' }
    $installer = Get-Item 'apps/desktop/src-tauri/target/release/bundle/nsis/FaceGallery_0.2.3_x64-setup.exe'
    $hash = Get-FileHash -LiteralPath $installer.FullName -Algorithm SHA256
    "$($hash.Hash)  $($installer.Name)" | Set-Content -LiteralPath ($installer.FullName+'.sha256') -Encoding ASCII
    $hash | Format-List
} finally {
    Pop-Location
}
