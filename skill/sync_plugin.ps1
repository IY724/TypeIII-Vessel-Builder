# Sync the bundled plugin package from the source repository (maintainers only).
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File sync_plugin.ps1 [-RepoDir <path>]
param([string]$RepoDir = (Join-Path (Split-Path -Parent $PSScriptRoot) 'type3_vessel_builder'))
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $RepoDir -PathType Container)) { throw ('repo dir not found: ' + $RepoDir) }
$plugin = Join-Path $PSScriptRoot 'plugin'
if (-not (Test-Path -LiteralPath $plugin -PathType Container)) { New-Item -ItemType Directory -Path $plugin | Out-Null }
$files = @(
    'LICENSE',
    'type3_plugin.py',
    'type3_builder_db.py',
    'type3_preview.py',
    'type3_builder_kernel.py',
    'type3_inputs.py',
    'type3_delivery.py',
    'type3_cad.py',
    'type3_drafting.py',
    'type3_export_dwg.py',
    'type3_schematic_hemispherical.png',
    'type3_schematic_semiellipsoidal.png',
    'type3_schematic_isotensoid.png'
)
foreach ($f in $files) {
    $src = Join-Path $RepoDir $f
    if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { throw ('missing source file: ' + $src) }
    Copy-Item -LiteralPath $src -Destination (Join-Path $plugin $f) -Force
}
$diff = 0
foreach ($f in $files) {
    if ((Get-FileHash -LiteralPath (Join-Path $RepoDir $f)).Hash -ne (Get-FileHash -LiteralPath (Join-Path $plugin $f)).Hash) { $diff++; Write-Output ('DIFF ' + $f) }
}
Write-Output ('synced ' + $files.Count + ' files; diffs=' + $diff + ' -> ' + $plugin)
if ($diff -ne 0) { exit 1 }
