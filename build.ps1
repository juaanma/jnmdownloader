# Builds the Windows installer: engine (PyInstaller) + ffmpeg + deno, then Tauri's NSIS installer.
# Usage (PowerShell, from this folder):   .\build.ps1
# Output: app\src-tauri\target\release\bundle\nsis\BEATDECK_<version>_x64-setup.exe
$ErrorActionPreference = "Continue"  # native tools log to stderr; failures are checked with $LASTEXITCODE
$root = $PSScriptRoot
$engine = "$root\engine"
$dist = "$engine\dist\djdl-engine"
$cache = "$root\.build-cache"
$env:Path = "$env:USERPROFILE\.cargo\bin;$env:Path"
New-Item -ItemType Directory -Force $cache | Out-Null

Write-Host "1/4  Empaquetando el motor Python (PyInstaller)…" -ForegroundColor Cyan
& "$engine\.venv\Scripts\python" -m PyInstaller --noconfirm --clean --console --name djdl-engine `
    --distpath "$engine\dist" --workpath "$engine\build" --specpath "$engine\build" `
    --paths $engine --collect-submodules djdl --add-data "$engine\djdl\config.yaml;djdl" `
    --collect-all librosa --collect-all yt_dlp --collect-all yt_dlp_ejs --collect-data ytmusicapi `
    "$engine\run_engine.py"
if ($LASTEXITCODE) { throw "PyInstaller falló" }

Write-Host "2/4  ffmpeg (build LGPL compartido) y deno (intérprete JS que YouTube necesita)…" -ForegroundColor Cyan
$tools = @{
    "ffmpeg.zip" = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-lgpl-shared.zip"
    "deno.zip"   = "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip"
}
foreach ($name in $tools.Keys) {
    $zip = "$cache\$name"
    if (-not (Test-Path $zip)) { Invoke-WebRequest $tools[$name] -OutFile $zip -UseBasicParsing -ErrorAction Stop }
    $out = "$cache\$($name -replace '\.zip$','')"
    if (-not (Test-Path $out)) { Expand-Archive $zip $out -ErrorAction Stop }
}
Copy-Item "$cache\ffmpeg\*\bin\*.exe", "$cache\ffmpeg\*\bin\*.dll" $dist -Exclude ffplay.exe -ErrorAction Stop
Copy-Item "$cache\deno\deno.exe" $dist -ErrorAction Stop

Write-Host "3/4  Probando el motor empaquetado…" -ForegroundColor Cyan
$ping = '{"id":1,"method":"ping"}' | & "$dist\djdl-engine.exe"
Write-Host $ping
if ($ping -notmatch '"ffmpeg": true' -or $ping -notmatch '"js_runtime": "deno"') { throw "El motor empaquetado no encuentra ffmpeg o deno" }

Write-Host "4/4  Armando el instalador (Tauri + NSIS)…" -ForegroundColor Cyan
$key = "$env:USERPROFILE\.tauri\deckr.key"  # updater signing key: never inside the project
if (Test-Path $key) {
    $env:TAURI_SIGNING_PRIVATE_KEY = Get-Content $key -Raw
    $env:TAURI_SIGNING_PRIVATE_KEY_PASSWORD = ""
}
Push-Location "$root\app"
try { npm run tauri build -- --bundles nsis; if ($LASTEXITCODE) { throw "tauri build falló" } } finally { Pop-Location }
Get-ChildItem "$root\app\src-tauri\target\release\bundle\nsis\*.exe" | ForEach-Object { Write-Host "Listo: $($_.FullName)" -ForegroundColor Green }
