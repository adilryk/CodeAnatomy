#!/bin/sh
# api: run migrations then serve; worker: run the arq index worker.
set -e
case "$1" in
  api)
    alembic upgrade head
    exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers --forwarded-allow-ips='*'
    ;;
  worker)
    exec arq app.workers.arq_worker.WorkerSettings
    ;;
  *)
    exec "$@"
    ;;
esac
