#!/usr/bin/env sh
set -eu

# Run database migrations explicitly before starting Uvicorn if requested.
if [ "${RUN_MIGRATIONS:-false}" = "true" ]; then
  alembic upgrade head
fi

exec uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}"
