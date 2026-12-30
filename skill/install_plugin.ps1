# Install the bundled Abaqus/CAE GUI plugin (type3_vessel_builder) into an Abaqus installation.
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File install_plugin.ps1
#   ... -AbaqusRoot "D:\ABAQUS2025"   choose a specific Abaqus installation
#   ... -AbaqusBat "D:\ABAQUS2025\Commands\abaqus.bat"
#   ... -WhatIf                     only print what would happen
#   ... -Force                      overwrite a different existing install
#   ... -Link                       junction <Abaqus>\plugins\type3_vessel_builder -> <skill>\plugin
param(
    [string]$AbaqusRoot = '',
    [string]$AbaqusBat = '',
    [switch]$Force,
    [switch]$Link,
    [switch]$WhatIf
)
$ErrorActionPreference = 'Stop'
$pluginName = 'type3_vessel_builder'
$delivery = 'type3_delivery.py'
$menu = 'Type-III Vessel Builder'
$logName = 'type3_load.log'
$runtime = @(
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
$src = Join-Path $PSScriptRoot 'plugin'
if (-not (Test-Path -LiteralPath (Join-Path $src $delivery) -PathType Leaf)) { Write-Output ('ERROR: bundled plugin package is incomplete: ' + $src); exit 2 }
if (-not $AbaqusRoot -and $AbaqusBat) { $AbaqusRoot = Split-Path -Parent (Split-Path -Parent $AbaqusBat) }
if (-not $AbaqusRoot) {
    foreach ($key in @('VESSEL_ABAQUS', 'ABAQUS_BAT', 'TYPE3_ABAQUS')) {
        $v = [Environment]::GetEnvironmentVariable($key)
        if ($v -and (Test-Path -LiteralPath $v -PathType Leaf)) { $AbaqusRoot = Split-Path -Parent (Split-Path -Parent $v); break }
    }
}
if (-not $AbaqusRoot) {
    foreach ($name in @('abaqus.bat', 'abaqus')) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -and (Test-Path -LiteralPath $cmd.Source -PathType Leaf)) { $AbaqusRoot = Split-Path -Parent (Split-Path -Parent $cmd.Source); break }
    }
}
if (-not $AbaqusRoot) {
    $roots = @('C:\SIMULIA', 'C:\Program Files\SIMULIA', 'C:\Program Files\Dassault Systemes\SIMULIA', 'C:\Program Files (x86)\SIMULIA')
    foreach ($drive in @('C:', 'D:', 'E:', 'F:', 'G:', 'H:')) {
        $base = $drive + '\'
        if (-not (Test-Path -LiteralPath $base -PathType Container)) { continue }
        foreach ($d in (Get-ChildItem -LiteralPath $base -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending)) {
            if ($d.Name -match '^(?i)(abaqus|simulia)') { $roots += $d.FullName }
        }
    }
    foreach ($r in $roots) { if (Test-Path -LiteralPath (Join-Path $r 'Commands\abaqus.bat') -PathType Leaf) { $AbaqusRoot = $r; break } }
}
if (-not $AbaqusRoot -or -not (Test-Path -LiteralPath $AbaqusRoot -PathType Container)) { Write-Output 'ABQ_NOT_FOUND: cannot locate Abaqus; pass -AbaqusRoot <dir> or -AbaqusBat <abaqus.bat>'; exit 2 }
$plugins = Join-Path $AbaqusRoot 'plugins'
$dst = Join-Path $plugins $pluginName
$state = 'NEW'
if (Test-Path -LiteralPath $dst -PathType Container) {
    $same = $true
    foreach ($f in $runtime) {
        $b = Join-Path $dst $f
        if (-not (Test-Path -LiteralPath $b -PathType Leaf)) { $same = $false; break }
        if ((Get-FileHash -LiteralPath (Join-Path $src $f)).Hash -ne (Get-FileHash -LiteralPath $b).Hash) { $same = $false; break }
    }
    if ($same) { Write-Output ('ALREADY_INSTALLED: ' + $dst); Write-Output ('plugin is up to date; menu: ' + $menu); exit 0 }
    if (-not $Force) { Write-Output ('EXISTS_DIFFERENT: ' + $dst); Write-Output 'The installed plugin differs from the bundled copy. Re-run with -Force to overwrite (copy) or -Force -Link to back up the old folder and link the skill copy.'; exit 2 }
    $state = 'UPDATED'
}
if ($WhatIf) { Write-Output ('WOULD_INSTALL: ' + $dst + ' (' + $runtime.Count + ' files)'); exit 0 }
if ($Link) {
    if (Test-Path -LiteralPath $dst) {
        $bak = $dst + '.old_' + (Get-Date -Format 'yyyyMMdd_HHmmss')
        Move-Item -LiteralPath $dst -Destination $bak
        Write-Output ('BACKUP: ' + $bak)
    }
    New-Item -ItemType Directory -Force -Path $plugins | Out-Null
    New-Item -ItemType Junction -Path $dst -Target $src | Out-Null
} else {
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    foreach ($f in $runtime) { Copy-Item -LiteralPath (Join-Path $src $f) -Destination (Join-Path $dst $f) -Force }
}
$diff = 0
foreach ($f in $runtime) {
    if (-not (Test-Path -LiteralPath (Join-Path $dst $f) -PathType Leaf)) { $diff++; continue }
    if ((Get-FileHash -LiteralPath (Join-Path $src $f)).Hash -ne (Get-FileHash -LiteralPath (Join-Path $dst $f)).Hash) { $diff++ }
}
Write-Output ('INSTALLED: ' + $dst + ' (state=' + $state + ', files=' + $runtime.Count + ', diffs=' + $diff + ')')
if ($diff -ne 0) { Write-Output 'VERIFY_FAILED: installed files differ from the skill package'; exit 1 }
Write-Output ('NEXT: restart Abaqus/CAE and look for the menu "' + $menu + '"; plugin log: ' + (Join-Path $dst $logName))
