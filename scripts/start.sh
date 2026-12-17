#!/bin/sh
# Container entrypoint: migrate, optionally seed demo accounts, serve on $PORT.
set -e
cd /app/backend
alembic upgrade head
if [ "${SEED_DEMO_ON_START:-false}" = "true" ]; then
  python /app/scripts/seed_demo.py
fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips="*"
