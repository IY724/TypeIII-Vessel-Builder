# One-shot environment probe for the type3-vessel-cad skill. Prints one JSON line.
# Portable: bundled plugin package, env overrides, PATH, and common install locations.
$ErrorActionPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

$skillDir = $PSScriptRoot
$delivery = 'type3_delivery.py'
$pluginDir = 'type3_vessel_builder'

function Find-Abaqus([string]$entry) {
    foreach ($key in @('VESSEL_ABAQUS', 'ABAQUS_BAT', 'TYPE3_ABAQUS')) {
        $v = [Environment]::GetEnvironmentVariable($key)
        if ($v) {
            if (Test-Path -LiteralPath $v -PathType Leaf) { return $v }
            $cand = Join-Path $v 'Commands\abaqus.bat'
            if (Test-Path -LiteralPath $cand -PathType Leaf) { return $cand }
        }
    }
    foreach ($name in @('abaqus.bat', 'abaqus')) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -and (Test-Path -LiteralPath $cmd.Source -PathType Leaf)) { return $cmd.Source }
    }
    $roots = New-Object System.Collections.Generic.List[string]
    foreach ($r in @('C:\SIMULIA', 'C:\Program Files\SIMULIA', 'C:\Program Files\Dassault Systemes\SIMULIA', 'C:\Program Files (x86)\SIMULIA')) { $roots.Add($r) }
    foreach ($drive in @('C:', 'D:', 'E:', 'F:', 'G:', 'H:')) {
        $base = $drive + '\'
        if (-not (Test-Path -LiteralPath $base -PathType Container)) { continue }
        foreach ($d in (Get-ChildItem -LiteralPath $base -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending)) {
            if ($d.Name -match '^(?i)(abaqus|simulia)') { $roots.Add($d.FullName) }
        }
    }
    if ($entry -and ($entry -match '\\plugins\\[^\\]+$')) {
        $roots.Add((Split-Path -Parent (Split-Path -Parent $entry)))
    }
    foreach ($root in $roots) {
        foreach ($rel in @('Commands\abaqus.bat', 'commands\abaqus.bat')) {
            $cand = Join-Path $root $rel
            if (Test-Path -LiteralPath $cand -PathType Leaf) { return $cand }
        }
    }
    return $null
}

function Test-Python([string]$cand) {
    if (-not $cand) { return $null }
    if (-not (Test-Path -LiteralPath $cand -PathType Leaf)) { return $null }
    if ($cand -match 'WindowsApps') { return $null }
    $ver = & $cand -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $ver) { return $null }
    if ($ver.Trim() -match '^3\.(\d+)$' -and [int]$Matches[1] -ge 8) { return $cand }
    return $null
}

# ---- entry directory (bundled plugin first; env override for a repo/installed copy)
$entry = $null
$cands = @()
if ($env:TYPE3_ENTRY) { $cands += $env:TYPE3_ENTRY }
$cands += (Join-Path $skillDir 'plugin')
if ($env:VESSEL_ENGINE) { $cands += $env:VESSEL_ENGINE }
foreach ($c in $cands) {
    if ($c -and (Test-Path -LiteralPath (Join-Path $c $delivery) -PathType Leaf)) { $entry = (Resolve-Path -LiteralPath $c).Path; break }
}

$abaqus = Find-Abaqus $entry
if (-not $entry -and $abaqus) {
    $root = Split-Path -Parent (Split-Path -Parent $abaqus)
    $cand = Join-Path $root ('plugins\' + $pluginDir)
    if (Test-Path -LiteralPath (Join-Path $cand $delivery) -PathType Leaf) { $entry = $cand }
}
if (-not $entry) {
    foreach ($c in @((Join-Path (Get-Location).Path $pluginDir), (Join-Path (Get-Location).Path 'plugin'), (Join-Path (Get-Location).Path 'skill\plugin'))) {
        if ($c -and (Test-Path -LiteralPath (Join-Path $c $delivery) -PathType Leaf)) { $entry = (Resolve-Path -LiteralPath $c).Path; break }
    }
}

# ---- installed Abaqus plugin status (bundled plugin vs <Abaqus>\plugins\<name>)
$pluginPath = $null; $pluginInstalled = $false; $pluginInSync = $false
if ($abaqus) {
    $root = Split-Path -Parent (Split-Path -Parent $abaqus)
    $inst = Join-Path $root ('plugins\' + $pluginDir)
    if (Test-Path -LiteralPath $inst -PathType Container) {
        $pluginPath = $inst; $pluginInstalled = $true
        $src = Join-Path $skillDir 'plugin'
        if (Test-Path -LiteralPath $src -PathType Container) {
            $same = $true
            foreach ($f in (Get-ChildItem -LiteralPath $src -File -ErrorAction SilentlyContinue)) {
                if ($f.Name -eq 'README.txt') { continue }
                $b = Join-Path $inst $f.Name
                if (-not (Test-Path -LiteralPath $b -PathType Leaf)) { $same = $false; break }
                if ((Get-FileHash -LiteralPath $f.FullName).Hash -ne (Get-FileHash -LiteralPath $b).Hash) { $same = $false; break }
            }
            $pluginInSync = $same
        }
    }
}

# ---- system Python 3.8+
$python = $null
$pyCands = New-Object System.Collections.Generic.List[string]
foreach ($key in @('VESSEL_PYTHON', 'TYPE3_PYTHON')) {
    $v = [Environment]::GetEnvironmentVariable($key)
    if ($v) { $pyCands.Add($v) }
}
foreach ($name in @('python', 'python3')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) { $pyCands.Add($cmd.Source) }
}
$pyLauncher = Get-Command py -ErrorAction SilentlyContinue
if ($pyLauncher -and $pyLauncher.Source) {
    $exe = & $pyLauncher.Source -3 -c "import sys; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $exe) { $pyCands.Add($exe.Trim()) }
}
foreach ($base in @($env:LOCALAPPDATA + '\Programs\Python', 'C:\', 'D:\', 'E:\', 'F:\')) {
    if ($base -and (Test-Path -LiteralPath $base -PathType Container)) {
        foreach ($d in (Get-ChildItem -LiteralPath $base -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(?i)(Python|python)' })) {
            $cand = Join-Path $d.FullName 'python.exe'
            if (Test-Path -LiteralPath $cand -PathType Leaf) { $pyCands.Add($cand) }
        }
    }
}
foreach ($c in $pyCands) {
    $ok = Test-Python $c
    if ($ok) { $python = $ok; break }
}

$pillow = $false
$pywin32 = $false
if ($python) {
    & $python -c "import PIL" 2>$null
    if ($LASTEXITCODE -eq 0) { $pillow = $true }
    & $python -c "import win32com.client" 2>$null
    if ($LASTEXITCODE -eq 0) { $pywin32 = $true }
}
$autocad = [bool](Test-Path 'Registry::HKEY_CLASSES_ROOT\AutoCAD.Application')
$edge = [bool](Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe') -or
        [bool](Test-Path 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe')

[ordered]@{ entry = $entry; abaqus = $abaqus; python = $python; pillow = $pillow;
            autocad = $autocad; pywin32 = $pywin32; edge = $edge;
            pluginInstalled = $pluginInstalled; pluginInSync = $pluginInSync; pluginPath = $pluginPath } | ConvertTo-Json -Compress
