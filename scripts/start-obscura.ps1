# Start Obscura for Agent 1 on Windows host.
# 1) CDP server :9222  (ws:// — for optional Playwright attach)
# 2) Fetch bridge :9333 (Docker Agent 1 uses this — preferred)

$ErrorActionPreference = "Stop"
$exe = "D:\Market\Obscura\dist\bin\obscura.exe"
$worker = "D:\Market\Obscura\dist\bin\obscura-worker.exe"
$profile = "D:\Market\dashboard\data\obscura-profile"
$bridge = "D:\Market\dashboard\scripts\obscura_fetch_bridge.py"

if (-not (Test-Path $exe)) {
  Write-Error "Missing $exe"
}
if (-not (Test-Path $worker)) {
  Write-Error "Missing $worker — must sit next to obscura.exe"
}
if (-not (Test-Path $bridge)) {
  Write-Error "Missing $bridge"
}

New-Item -ItemType Directory -Force -Path $profile | Out-Null

Write-Host "Starting Obscura fetch bridge on http://127.0.0.1:9333 ..."
Start-Process -FilePath "python" -ArgumentList "`"$bridge`"" -WindowStyle Normal

Start-Sleep -Seconds 1
Write-Host "Starting Obscura CDP on ws://127.0.0.1:9222 ..."
Write-Host "Profile: $profile"
Write-Host "Keep this window open. Docker Agent 1 uses host.docker.internal:9333"
& $exe serve --port 9222 --storage-dir $profile
