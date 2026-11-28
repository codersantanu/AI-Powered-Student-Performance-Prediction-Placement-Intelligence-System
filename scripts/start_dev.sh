#!/usr/bin/env bash
set -Eeuo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

[[ -x .venv/bin/python ]] || { echo "Run bash scripts/setup_ubuntu.sh first." >&2; exit 1; }
[[ -f backend/.env ]] || { echo "backend/.env is missing. Run setup first." >&2; exit 1; }
command -v npm >/dev/null || { echo "npm is required." >&2; exit 1; }

export DATABASE_URL=sqlite:///studentiq_local.db
export JWT_AUTH_MODE=cookie
export JWT_COOKIE_SECURE=false
export VITE_API_URL=http://127.0.0.1:5000/api
export VITE_AUTH_MODE=cookie

.venv/bin/python -m backend.app &
BACKEND_PID=$!
cleanup() {
  kill "$BACKEND_PID" 2>/dev/null || true
  wait "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

for _ in $(seq 1 40); do
  if curl --silent --fail http://127.0.0.1:5000/api/health >/dev/null; then
    break
  fi
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    echo "Flask backend exited. Check backend/.env and the SQLite migration status." >&2
    exit 1
  fi
  sleep 1
done
curl --silent --fail http://127.0.0.1:5000/api/health >/dev/null || {
  echo "Flask API/database did not become ready on port 5000." >&2
  exit 1
}

echo "Flask API: http://127.0.0.1:5000/api"
echo "React app: http://127.0.0.1:5173"
echo "Press Ctrl+C to stop both development services."
npm run dev -- --host 127.0.0.1 --strictPort
