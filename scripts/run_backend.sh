#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../backend"
if [ ! -f ".venv/bin/uvicorn" ]; then
  echo "Backend virtualenv missing. Run ./scripts/setup.sh first."
  exit 1
fi
.venv/bin/alembic upgrade head || echo "Note: Alembic skipped (ensure DATABASE_URL is reachable)."
exec .venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
