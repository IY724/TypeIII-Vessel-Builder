# Sync the bundled engine copy from the source repository (maintainers only).
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File sync_engine.ps1 [-RepoDir <path>]
param([string]$RepoDir = 'F:\abaqus_temp\TypeIII-Vessel-Builder')
$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $RepoDir -PathType Container)) { throw ('repo dir not found: ' + $RepoDir) }
$engine = Join-Path $PSScriptRoot 'engine'
if (-not (Test-Path -LiteralPath $engine -PathType Container)) { New-Item -ItemType Directory -Path $engine | Out-Null }
$files = @(
    'type3_delivery.py',
    'type3_cad.py',
    'type3_inputs.py',
    'type3_builder_kernel.py',
    'export_dwg.py',
    'type3_schematic_hemispherical.png',
    'type3_schematic_semiellipsoidal.png',
    'type3_schematic_isotensoid.png'
)
foreach ($f in $files) {
    $src = Join-Path $RepoDir $f
    if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { throw ('missing source file: ' + $src) }
    Copy-Item -LiteralPath $src -Destination (Join-Path $engine $f) -Force
}
$diff = 0
foreach ($f in $files) {
    $a = (Get-FileHash -LiteralPath (Join-Path $RepoDir $f)).Hash
    $b = (Get-FileHash -LiteralPath (Join-Path $engine $f)).Hash
    if ($a -ne $b) { $diff++; Write-Output ('DIFF ' + $f) }
}
Write-Output ('synced ' + $files.Count + ' files; diffs=' + $diff + ' -> ' + $engine)
if ($diff -ne 0) { exit 1 }
