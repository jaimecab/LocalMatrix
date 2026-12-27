#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT/backend"
FRONTEND_DIST="$ROOT/frontend/dist"
VENV_PY="$BACKEND_DIR/.venv/bin/python"
PORT="${LOCALMATRIX_PORT:-8420}"
URL="http://127.0.0.1:$PORT"

echo "=== LocalMatrix — Air-Gapped Document Intelligence ==="

if [ ! -x "$VENV_PY" ]; then
  echo "[1/3] Creating Python virtual environment..."
  python3 -m venv "$BACKEND_DIR/.venv"
  "$VENV_PY" -m pip install -r "$BACKEND_DIR/requirements.txt"
fi

if [ ! -f "$FRONTEND_DIST/index.html" ]; then
  echo "[2/3] Building frontend bundle (offline PDF.js worker included)..."
  (cd "$ROOT/frontend" && npm install && npm run build)
fi

if [ ! -d "$ROOT/demo_docs/contracts" ]; then
  "$VENV_PY" "$BACKEND_DIR/scripts/generate_demo_pdfs.py"
fi

echo "[3/3] Starting LocalMatrix at $URL (Air-Gap ON by default)"
(command -v open >/dev/null 2>&1 && open "$URL") || (command -v xdg-open >/dev/null 2>&1 && xdg-open "$URL") || true
cd "$BACKEND_DIR"
exec "$VENV_PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
