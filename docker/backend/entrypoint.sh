#!/bin/sh
set -eu

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  echo "[kinly] Applying Alembic database migrations..."
  cd /app
  alembic -c /app/alembic.ini upgrade head
fi

echo "[kinly] Ensuring private S3/MinIO verification bucket exists..."
python - <<'PY'
import time
from app.core.storage import get_storage_service

svc = get_storage_service()
for attempt in range(1, 21):
    try:
        svc._ensure_bucket_sync()
        print(f"[kinly] Private verification bucket '{svc.bucket}' verified.")
        break
    except Exception as exc:
        if attempt == 20:
            raise
        print(f"[kinly] Waiting for S3/MinIO ({attempt}/20): {exc}")
        time.sleep(1)
PY

if [ "${AUTO_SEED_SHOWCASE:-true}" = "true" ] && [ "${APP_ENV:-development}" != "production" ]; then
  echo "[kinly] Ensuring default showcase accounts (5 families, 5 caregivers, 5 admins) are seeded..."
  python /app/database/seeds/seed_showcase.py
fi

echo "[kinly] Starting FastAPI server (${WORKERS:-2} workers on ${BACKEND_HOST:-0.0.0.0}:${BACKEND_PORT:-8000})..."
cd /app/backend
exec gunicorn app.main:app \
  --worker-class uvicorn.workers.UvicornWorker \
  --workers "${WORKERS:-2}" \
  --bind "${BACKEND_HOST:-0.0.0.0}:${BACKEND_PORT:-8000}" \
  --timeout 60 \
  --graceful-timeout 30 \
  --keep-alive 5 \
  --access-logfile - \
  --error-logfile -
