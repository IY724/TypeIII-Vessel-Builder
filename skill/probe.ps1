# One-shot environment probe for the type3-vessel-cad skill. Prints one JSON line.
$ErrorActionPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

$iii = [string][char]0x2162
$devDir = 'F:\abaqus_temp\Type-' + $iii + '-Vessel-Builder'

$ab = Get-Command abaqus -ErrorAction SilentlyContinue

# Entry candidates, first existing wins.
$entry = $null
$cands = @()
if ($env:TYPE3_ENTRY) { $cands += $env:TYPE3_ENTRY }
if ($ab) {
    $root = Split-Path -Parent (Split-Path -Parent $ab.Source)
    $cands += (Join-Path $root 'plugins\type3_vessel_builder')
}
$cands += (Join-Path $env:USERPROFILE 'abaqus_plugins\type3_vessel_builder')
$cands += (Join-Path (Get-Location).Path 'type3_vessel_builder')
$cands += $devDir
foreach ($c in $cands) {
    if (-not $c) { continue }
    $script = if (Test-Path -LiteralPath $c -PathType Leaf) { $c } else { Join-Path $c 'type3_delivery.py' }
    if (Test-Path -LiteralPath $script -PathType Leaf) { $entry = Split-Path -Parent $script; break }
}

# Abaqus command: PATH first, else install root derived from the entry location.
$abaqus = $null
if ($ab) {
    $abaqus = $ab.Source
} elseif ($entry) {
    $root = Split-Path -Parent (Split-Path -Parent $entry)
    $bat = Join-Path $root 'Commands\abaqus.bat'
    if (Test-Path -LiteralPath $bat -PathType Leaf) { $abaqus = $bat }
}

$autocad = [bool](Test-Path 'Registry::HKEY_CLASSES_ROOT\AutoCAD.Application')
$pywin32 = $false
if (Get-Command python -ErrorAction SilentlyContinue) {
    & python -c "import win32com.client" 2> $null
    if ($LASTEXITCODE -eq 0) { $pywin32 = $true }
}

# Edge app window: the only reliable way to let the form close itself on submit.
$edge = [bool](Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe') -or
        [bool](Test-Path 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe')

[ordered]@{ entry = $entry; abaqus = $abaqus; autocad = $autocad; pywin32 = $pywin32;
            edge = $edge } |
    ConvertTo-Json -Compress
