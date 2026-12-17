# Prepara una versión nueva de Deckr para publicar en GitHub (github.com/juaanma/jnmdownloader).
# Uso:   .\release.ps1 -Version 0.2.0 -Notes "Qué cambió"
# Deja en .\release\v<versión>\ los 3 archivos que hay que subir al release de GitHub.
param(
    [Parameter(Mandatory)][string]$Version,
    [string]$Notes = "",
    [switch]$SkipBuild  # usar el instalador ya armado (solo si no cambiaste nada desde el último build)
)
$ErrorActionPreference = "Continue"
$root = $PSScriptRoot
$repo = "juaanma/jnmdownloader"
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "La versión tiene que ser tipo 1.2.3" }

# 1. Número de versión (la app instalada compara este número para saber si hay una nueva)
$conf = "$root\app\src-tauri\tauri.conf.json"
$text = [IO.File]::ReadAllText($conf) -replace '"version":\s*"[^"]*"', "`"version`": `"$Version`""
[IO.File]::WriteAllText($conf, $text)

# 2. Instalador firmado
if (-not $SkipBuild) {
    & "$root\build.ps1"
    if ($LASTEXITCODE) { throw "El build falló" }
}
$nsis = "$root\app\src-tauri\target\release\bundle\nsis"
$exe = Get-Item "$nsis\BEATDECK_${Version}_x64-setup.exe" -ErrorAction Stop
$sig = Get-Content "$($exe.FullName).sig" -Raw -ErrorAction Stop

# 3. latest.json: lo que la app consulta para enterarse de la actualización
$out = "$root\release\v$Version"
New-Item -ItemType Directory -Force $out | Out-Null
Copy-Item $exe.FullName, "$($exe.FullName).sig" $out
$latest = [ordered]@{
    version   = $Version
    notes     = $Notes
    pub_date  = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    platforms = [ordered]@{
        "windows-x86_64" = [ordered]@{
            signature = $sig.Trim()
            url       = "https://github.com/$repo/releases/download/v$Version/$($exe.Name)"
        }
    }
}
[IO.File]::WriteAllText("$out\latest.json", ($latest | ConvertTo-Json -Depth 5))

Write-Host ""
Write-Host "Listo. Ahora en GitHub:" -ForegroundColor Green
Write-Host "  1. Abrí https://github.com/$repo/releases/new"
Write-Host "  2. En 'Choose a tag' escribí exactamente: v$Version  (y 'Create new tag')"
Write-Host "  3. Título: BEATDECK $Version"
Write-Host "  4. Arrastrá estos 3 archivos de $out :"
Get-ChildItem $out | ForEach-Object { Write-Host "       - $($_.Name)" }
Write-Host "  5. Publish release"
Start-Process explorer.exe $out
