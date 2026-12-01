#!/usr/bin/env bash
set -euo pipefail

alembic upgrade head
exec gunicorn app.main:app --bind "0.0.0.0:${PORT:-8000}" \
    --worker-class uvicorn.workers.UvicornWorker \
    --keep-alive "${GUNICORN_KEEP_ALIVE:-65}"
