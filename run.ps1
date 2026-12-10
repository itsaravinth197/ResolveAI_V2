# Windows (PowerShell): build the UI once and serve everything from FastAPI on http://localhost:8000
# Usage:  powershell -ExecutionPolicy Bypass -File .\run.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path "backend\.venv")) { python -m venv backend\.venv }
& backend\.venv\Scripts\python.exe -m pip install -q -r backend\requirements.txt
if (-not (Test-Path "frontend\node_modules")) { Push-Location frontend; npm install --no-audit --no-fund; Pop-Location }
if (-not (Test-Path "frontend\dist")) { Push-Location frontend; npm run build; Pop-Location }
Set-Location backend
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
