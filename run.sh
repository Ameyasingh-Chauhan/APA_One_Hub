#!/usr/bin/env bash
# Start the APA One Hub backend (:8000) and frontend (:5173) together. Ctrl+C stops both.
# Works on Linux/macOS and in Git Bash on Windows. First run installs dependencies.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"

# --- backend -------------------------------------------------------------
cd "$ROOT/backend"
if [ ! -d .venv ]; then
  echo "› creating backend virtualenv"
  python3 -m venv .venv 2>/dev/null || python -m venv .venv
fi
if [ -x .venv/Scripts/python.exe ]; then PY=.venv/Scripts/python.exe; else PY=.venv/bin/python; fi
if ! "$PY" -c "import fastapi, google.genai" 2>/dev/null; then
  echo "› installing backend requirements"
  "$PY" -m pip install -q -r requirements.txt
fi
[ -f .env ] || { cp .env.example .env; echo "› created backend/.env from .env.example"; }
[ -f "$ROOT/vertex-key.json" ] || echo "⚠ vertex-key.json not found in project root — extraction will run in fallback mode"

"$PY" -m uvicorn app.main:app --reload --port 8000 &
BACK_PID=$!

# --- frontend ------------------------------------------------------------
cd "$ROOT/frontend"
[ -d node_modules ] || { echo "› installing frontend packages"; npm install --no-audit --no-fund; }
[ -f public/automationedge-logo.png ] || cp "$ROOT/automation-edge-logo.png" public/automationedge-logo.png 2>/dev/null || true
npm run dev &
FRONT_PID=$!

trap 'echo; echo "› stopping"; kill $BACK_PID $FRONT_PID 2>/dev/null || true' INT TERM EXIT
echo "› backend  http://localhost:8000/api/health"
echo "› frontend http://localhost:5173"
wait
