$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = "$PSScriptRoot\.venv\Scripts\python.exe"
if (!(Test-Path $python)) { throw "Follow README to install Python dependencies first." }
if (!(Test-Path frontend/dist/index.html)) {
  npm.cmd --prefix frontend run build
  if ($LASTEXITCODE) { throw "Build failed" }
}
Set-Location backend
& $python -m alembic upgrade head
if ($LASTEXITCODE) { throw "Migration failed" }
& $python -m uvicorn main:app --host 127.0.0.1 --port 8018 --no-access-log --no-proxy-headers
