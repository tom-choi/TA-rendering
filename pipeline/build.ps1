param(
    [string]$Projects = 'D:\github\charakuru-1.0.3-2026-10-08T04-28-42-404Z\projects',
    [string]$Blender = 'D:\Blenders\blender-5.2.3-windows-x64\blender.exe',
    [int[]]$Character = @(1,2,3),
    [switch]$Baseline,
    [switch]$NoBake,
    [switch]$SkipTextures
)
$ErrorActionPreference = 'Stop'
$flags = @()
if ($Baseline) { $flags += '--baseline' }
if ($NoBake) { $flags += '--no-bake' }
if ($SkipTextures) { $flags += '--skip-textures' }
foreach ($id in $Character) {
    & $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python "$PSScriptRoot\build.py" -- $Projects $id @flags
    if ($LASTEXITCODE -ne 0) { throw "Blender failed for character $id" }
}
