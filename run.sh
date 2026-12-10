#!/usr/bin/env bash
# Build the UI once and serve everything from FastAPI on http://localhost:8000
set -e
cd "$(dirname "$0")"
[ -d backend/.venv ] || python3 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -q -r backend/requirements.txt
[ -d frontend/node_modules ] || (cd frontend && npm install --no-audit --no-fund)
[ -d frontend/dist ] || (cd frontend && npm run build)
cd backend && exec uvicorn app.main:app --port 8000
