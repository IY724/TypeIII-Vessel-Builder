# One-shot environment probe for the type3-vessel-cad skill. Prints one JSON line.
$ErrorActionPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

$devDir = 'F:\abaqus_temp\TypeIII-Vessel-Builder'
$ab = Get-Command abaqus -ErrorAction SilentlyContinue
$abaqus = $null
if ($ab) { $abaqus = $ab.Source }

$cands = @()
if ($env:TYPE3_ENTRY) { $cands += $env:TYPE3_ENTRY }
if ($abaqus) {
    $root = Split-Path -Parent (Split-Path -Parent $abaqus)
    $cands += (Join-Path $root 'plugins\type3_vessel_builder')
}
$cands += 'E:\ABAQUS2025\plugins\type3_vessel_builder'
$cands += $devDir
$cands += (Join-Path (Get-Location).Path 'type3_vessel_builder')
$entry = $null
foreach ($c in $cands) {
    if (-not $c) { continue }
    if (Test-Path -LiteralPath (Join-Path $c 'type3_delivery.py') -PathType Leaf) { $entry = $c; break }
}

if (-not $abaqus) {
    foreach ($bat in @('E:\ABAQUS2025\Commands\abaqus.bat', (Join-Path (Split-Path -Parent (Split-Path -Parent $entry)) 'Commands\abaqus.bat'))) {
        if ($bat -and (Test-Path -LiteralPath $bat -PathType Leaf)) { $abaqus = $bat; break }
    }
}

$python = $null
$pyCands = @($env:TYPE3_PYTHON, 'E:\python\python.exe')
$pc = Get-Command python -ErrorAction SilentlyContinue
if ($pc) { $pyCands += $pc.Source }
foreach ($p in $pyCands) {
    if ($p -and (Test-Path -LiteralPath $p -PathType Leaf)) { $python = $p; break }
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
            autocad = $autocad; pywin32 = $pywin32; edge = $edge } | ConvertTo-Json -Compress
