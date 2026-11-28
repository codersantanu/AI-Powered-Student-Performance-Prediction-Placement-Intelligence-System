#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

fail() { echo "ERROR: $*" >&2; exit 1; }
command -v node >/dev/null || fail "Install Node.js 20.19+ or 22.12+ first."
command -v npm >/dev/null || fail "npm is required."

node - <<'JS' || fail "Vite 7 needs Node.js 20.19+ or 22.12+."
const [major, minor] = process.versions.node.split(".").map(Number);
const supported = major > 22 || (major === 22 && minor >= 12) ||
  (major === 20 && minor >= 19);
if (!supported) process.exit(1);
JS

PYTHON_BIN="${PYTHON_BIN:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  for candidate in python3.12 python3.11 python3.13 python3.14 python3; do
    if command -v "$candidate" >/dev/null; then
      version="$("$candidate" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
      if [[ "$version" =~ ^3\.(11|12|13|14)$ ]]; then
        PYTHON_BIN="$candidate"
        break
      fi
    fi
  done
fi
[[ -n "$PYTHON_BIN" ]] || fail "Install Python 3.11–3.14 (3.12 recommended) or set PYTHON_BIN."

if [[ -x .venv/bin/python ]]; then
  .venv/bin/python - <<'PY' || fail "The existing .venv is not Python 3.11–3.14. Preserve it and create a compatible environment before continuing."
import sys
if sys.version_info[:2] not in {(3, 11), (3, 12), (3, 13), (3, 14)}:
    raise SystemExit(1)
PY
else
  "$PYTHON_BIN" -m venv .venv || fail "Python venv support is missing; install the matching python3-venv package."
fi

if [[ ! -f backend/.env ]]; then
  JWT_SECRET="$("$PYTHON_BIN" -c 'import secrets; print(secrets.token_hex(48))')"
  cat > backend/.env <<ENV
JWT_SECRET_KEY=$JWT_SECRET
DATABASE_URL=sqlite:///studentiq_local.db
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173
MODEL_PATH=backend/artifacts/studentiq_model.pkl
JWT_AUTH_MODE=cookie
JWT_COOKIE_SECURE=false
ENV
  chmod 600 backend/.env
  echo "Created private backend/.env with a generated local key."
else
  echo "Keeping existing private backend/.env unchanged."
fi

if [[ ! -f .env.local ]]; then
  cat > .env.local <<'ENV'
VITE_API_URL=http://127.0.0.1:5000/api
VITE_AUTH_MODE=cookie
ENV
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r backend/requirements.txt
npm install

export DATABASE_URL=sqlite:///studentiq_local.db
export JWT_AUTH_MODE=cookie
export JWT_COOKIE_SECURE=false
if [[ -f instance/studentiq_local.db ]]; then
  .venv/bin/python - <<'PY'
import sqlite3
from pathlib import Path

path = Path("instance/studentiq_local.db")
with sqlite3.connect(path) as connection:
    tables = {
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
application_tables = {
    "users", "student_profiles", "academic_records", "study_sessions",
    "skill_entries", "study_goals", "assessments", "questions",
    "assessment_attempts", "predictions", "reports", "revoked_tokens",
}
has_studentiq_schema = bool(tables & application_tables) or any(
    name.startswith(("tech_", "beh_", "psy_")) for name in tables
)
if has_studentiq_schema and "alembic_version" not in tables:
    raise SystemExit(
        "The existing SQLite database has StudentIQ tables without migration "
        "history. It was not changed; back it up and review its schema before "
        "continuing."
    )
PY
fi
.venv/bin/flask --app backend.app db upgrade
.venv/bin/flask --app backend.app import-assessment-banks

echo
echo "StudentIQ local setup is ready."
echo "Database: SQLite in the Flask instance directory (ignored by Git)."
echo "The existing private environment file was not overwritten."
echo "The existing private environment file and any configured local model path were preserved."
echo "Start both services with: bash scripts/start_dev.sh"
