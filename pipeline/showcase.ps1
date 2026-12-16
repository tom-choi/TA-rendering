[CmdletBinding()]
param(
    [string]$Projects = 'D:\github\charakuru-1.0.3-2026-10-08T04-28-42-404Z\projects',
    [string]$Blender = 'D:\Blenders\blender-5.2.3-windows-x64\blender.exe',
    [string]$Unity = 'D:\UnityGame\6000.2.7f2\Editor\Unity.exe',
    [string]$PlayerDir = "$env:LOCALAPPDATA\TA-rendering\Player",
    [switch]$SkipBlender,
    [switch]$ResumeGallery,
    [switch]$SkipPlayer
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$work = Join-Path $root '.local-ref\work'
$project = Join-Path $root 'Unity'
New-Item -ItemType Directory -Force -Path $work | Out-Null
function Invoke-MeridianProcess([string]$File,[string]$Arguments,[string]$Log) {
    $process = Start-Process -FilePath $File -ArgumentList $Arguments -WindowStyle Hidden -PassThru
    $process.WaitForExit()
    if ($process.ExitCode -ne 0) { throw "Exit $($process.ExitCode) from $File. See $Log" }
}
function Invoke-MeridianEditor([string]$Action) {
    $log = Join-Path $work "$Action.log"
    $params = "-batchmode -quit -force-d3d11 -projectPath `"$project`" -executeMethod Meridian.Editor.$Action -logFile `"$log`""
    Invoke-MeridianProcess $Unity $params $log
    if (Select-String -LiteralPath $log -Pattern 'Shader error|error CS\d+|Unhandled Exception') { throw "Review $log" }
}
if (-not $SkipBlender -and -not $ResumeGallery) {
    & "$PSScriptRoot\build.ps1" -Projects $Projects -Blender $Blender -Baseline
    & "$PSScriptRoot\build.ps1" -Projects $Projects -Blender $Blender
}
if (-not $ResumeGallery) {
    & $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python "$PSScriptRoot\verify.py"
    if ($LASTEXITCODE) { throw 'Blender verification failed' }
    & $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python "$PSScriptRoot\touch.py"
    if ($LASTEXITCODE) { throw 'Contact capture failed' }
    & $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python "$PSScriptRoot\check_sides.py"
    if ($LASTEXITCODE) { throw 'Weight verification failed' }
}
python "$PSScriptRoot\identities.py"
if ($LASTEXITCODE) { throw 'Missing local dependencies' }
if (-not $ResumeGallery) { Invoke-MeridianEditor 'Proof.Baseline' }
Invoke-MeridianEditor 'Gallery.Final'
if ($SkipPlayer) { Invoke-MeridianEditor 'Publish.Scenes' }
else {
    $env:MERIDIAN_PLAYER=$PlayerDir
    Invoke-MeridianEditor 'Publish.Player'
    $probe=Join-Path $work 'playback'
    New-Item -ItemType Directory -Path $probe -Force | Out-Null
    $log=Join-Path $probe 'player.log'
    $params="-batchmode -force-d3d11 -screen-fullscreen 0 -logFile `"$log`" -meridianProbe `"$probe`""
    Invoke-MeridianProcess "$PlayerDir\Meridian.exe" $params $log
    if ((Import-Csv -LiteralPath "$probe\player.csv").Count -ne 3) { throw "Incomplete probe: $log" }
    & $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python "$PSScriptRoot\player_surfaces.py"
    if ($LASTEXITCODE) { throw 'Player surface verification failed' }
}
python "$PSScriptRoot\previews.py"
if ($LASTEXITCODE) { throw 'Preview encoding failed' }
if (-not $SkipPlayer) {
    python "$PSScriptRoot\report.py"
    if ($LASTEXITCODE) { throw 'Report verification failed' }
}
