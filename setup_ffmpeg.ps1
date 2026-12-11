$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$dest = Join-Path $here 'ffmpeg'
if ((Test-Path (Join-Path $dest 'ffmpeg.exe')) -and (Test-Path (Join-Path $dest 'ffprobe.exe')) -and (Test-Path (Join-Path $dest 'ffplay.exe'))) {
    Write-Host 'FFmpeg files already present.'; exit 0
}
$zip = Join-Path ([System.IO.Path]::GetTempPath()) ('psm-ffmpeg-' + [guid]::NewGuid().ToString() + '.zip')
$extract = $zip + '.dir'
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $url = 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip'
    Write-Host 'Downloading FFmpeg essentials from gyan.dev (large ZIP)...'
    Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
    $expected = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
    if (!$expected -or ((Get-FileHash -Algorithm SHA256 $zip).Hash -ne $expected)) { throw 'SHA-256 verification failed. Please download manually from gyan.dev.' }
    Expand-Archive -LiteralPath $zip -DestinationPath $extract -Force
    $ff = Get-ChildItem $extract -Recurse -Filter ffmpeg.exe | Select-Object -First 1
    if (!$ff) { throw 'FFmpeg archive structure not recognized.' }
    New-Item -ItemType Directory -Path $dest -Force | Out-Null
    foreach ($name in @('ffmpeg.exe','ffprobe.exe','ffplay.exe')) { Copy-Item -LiteralPath (Join-Path $ff.DirectoryName $name) -Destination $dest -Force }
    $top = Split-Path -Parent $ff.DirectoryName
    Get-ChildItem $top -File | Where-Object { $_.Name -match '(?i)license|copying|readme' } | Copy-Item -Destination $dest -Force
    @("Download: $url", "Archive SHA-256: $expected", "Archive folder: $(Split-Path $top -Leaf)") | Set-Content -Encoding UTF8 (Join-Path $dest 'build-origin.txt')
    Write-Host 'FFmpeg installed.' 
} finally {
    if (Test-Path $zip) { Remove-Item -LiteralPath $zip -Force }
    if (Test-Path $extract) { Remove-Item -LiteralPath $extract -Recurse -Force }
}
