[CmdletBinding()]
param([string]$Unity = 'D:\UnityGame\6000.2.7f2\Editor\Unity.exe')
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$work = Join-Path $repo '.local-ref\work'
$sandboxName = "isolated-" + (Get-Date -Format yyyyMMdd-HHmmss)
$out = Join-Path $work $sandboxName
if (Test-Path -LiteralPath $out) { throw "Verification directory already exists at $out" }
$project = Join-Path $out 'Unity'
$local = Join-Path $project 'Assets\Local'
New-Item -ItemType Directory -Path $local,"$out\pipeline" | Out-Null
Copy-Item -LiteralPath "$repo\Unity\ProjectSettings","$repo\Unity\Packages" -Destination $project -Recurse
Get-ChildItem -LiteralPath "$repo\Unity\Assets" | Where-Object { $_.Name -notin 'Local','Local.meta' } |
    Copy-Item -Destination "$project\Assets" -Recurse
foreach ($folder in Get-ChildItem -LiteralPath "$repo\Unity\Assets\Local" -Directory) {
    $target = New-Item -ItemType Directory -Path (Join-Path $local $folder.Name)
    Get-ChildItem -LiteralPath $folder.FullName -File | Where-Object Extension -ne '.meta' |
        Copy-Item -Destination $target.FullName
}
Copy-Item -LiteralPath "$PSScriptRoot\identities.py","$PSScriptRoot\local-guids.json" -Destination "$out\pipeline"
Copy-Item -LiteralPath "$PSScriptRoot\importers" -Destination "$out\pipeline" -Recurse
python "$out\pipeline\identities.py"
if ($LASTEXITCODE) { throw 'Local GUID restoration failed' }
$log = Join-Path $out 'import.log'
$params = "-batchmode -quit -force-d3d11 -projectPath `"$project`" -executeMethod Meridian.Editor.Reopen.Check -logFile `"$log`""
$editor = Start-Process -FilePath $Unity -ArgumentList $params -WindowStyle Hidden -PassThru
$editor.WaitForExit()
if ($editor.ExitCode -ne 0) { throw "Reload failed. See $log" }
$results = @("Character,Editor to cold import SSIM")
foreach ($name in @('Vesper','Aurelia','Rowan')) {
    $stats = & ffmpeg -v error -i "$work\$name\parity.png" -i "$out\.local-ref\work\reloaded\$name.png" -filter_complex 'ssim=stats_file=-' -f null NUL
    if ($LASTEXITCODE -or $stats -notmatch 'All:([0-9.]+)' -or [double]$Matches[1] -lt 0.98) { throw "Inspect $name in $out" }
    $results += "$name,$($Matches[1])"
    Write-Output "$name $stats"
}
$results | Set-Content -LiteralPath "$repo\docs\verification\reload.csv" -Encoding ASCII
$evidence = Join-Path $work 'reload'
New-Item -ItemType Directory -Path $evidence -Force | Out-Null
Copy-Item -LiteralPath $log,"$out\.local-ref\work\unity.csv" -Destination $evidence
Get-ChildItem -LiteralPath "$out\.local-ref\work\reloaded" -Filter '*.png' -File |
    Copy-Item -Destination $evidence
# Keep unsuccessful imports intact for diagnosis. Only remove the exact new
# workspace after resolving its parent and checking the tree for junctions.
$resolved = (Resolve-Path -LiteralPath $out).ProviderPath
$parent = (Resolve-Path -LiteralPath $work).ProviderPath
if ($sandboxName -notmatch '^isolated-\d{8}-\d{6}$' -or $resolved -ne (Join-Path $parent $sandboxName) -or
    $parent -ne (Join-Path $repo '.local-ref\work') -or
    (Get-Item -LiteralPath $work -Force).Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -or
    (Get-Item -LiteralPath $out -Force).Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -or
    (Get-ChildItem -LiteralPath $resolved -Recurse -Force -Attributes ReparsePoint | Select-Object -First 1)) {
    throw "Cannot verify disposable directory $resolved"
}
Remove-Item -LiteralPath $resolved -Recurse -ErrorAction Stop
Write-Output "Verified and removed $resolved. Evidence at $evidence"
