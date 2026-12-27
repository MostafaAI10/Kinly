#!/usr/bin/env bash
set -euo pipefail

# One-command launcher for the Kinly full-stack platform (macOS / Linux).
# Usage:
#   ./run.sh                  # Build & start all 7 core services
#   ./run.sh --no-build       # Start existing images without rebuilding
#   ./run.sh --seed-datasets  # Also seed extra rows from canonical datasets/
#   ./run.sh --with-handoff   # Also start optional LLM handoff-summary service
#   ./run.sh --stop           # Stop all services
#   ./run.sh --clean          # Stop all services and wipe volumes
#   ./run.sh --logs           # Follow container logs

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

NO_BUILD=0
WITH_HANDOFF=0
SEED_DATASETS=0
ACTION="start"

for arg in "$@"; do
  case "$arg" in
    --no-build) NO_BUILD=1 ;;
    --with-handoff) WITH_HANDOFF=1 ;;
    --seed-datasets) SEED_DATASETS=1 ;;
    --stop) ACTION="stop" ;;
    --clean) ACTION="clean" ;;
    --logs) ACTION="logs" ;;
    -h|--help)
      sed -n '4,12p' "$0" | sed 's/^# //'
      exit 0
      ;;
    *)
      echo "Unknown option: $arg (use --help for usage)" >&2
      exit 1
      ;;
  esac
done

if ! command -v docker >/dev/null 2>&1; then
  echo "[kinly] Error: Docker is not installed or not on PATH." >&2
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "[kinly] Error: Docker daemon is not running." >&2
  exit 1
fi

case "$ACTION" in
  stop)
    echo "[kinly] Stopping Kinly services..."
    docker compose --profile handoff-llm down
    exit 0
    ;;
  clean)
    echo "[kinly] Stopping Kinly services and removing persistent volumes..."
    docker compose --profile handoff-llm down -v
    exit 0
    ;;
  logs)
    docker compose --profile handoff-llm logs -f
    exit 0
    ;;
esac

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "[kinly] Created .env from .env.example."
fi

read_env_val() {
  local key="$1"
  local def="$2"
  local cur="${!key:-}"
  if [ -n "$cur" ]; then
    echo "$cur"
    return
  fi
  local line
  line="$(grep -E "^[[:space:]]*${key}=" .env 2>/dev/null | tail -n 1 || true)"
  if [ -n "$line" ]; then
    local val="${line#*=}"
    val="${val%\"}"
    val="${val#\"}"
    val="${val%\'}"
    val="${val#\'}"
    if [ -n "$val" ]; then
      echo "$val"
      return
    fi
  fi
  echo "$def"
}

FRONTEND_PORT="$(read_env_val FRONTEND_PORT 3000)"
BACKEND_PORT="$(read_env_val BACKEND_PORT 8000)"
MATCHING_PORT="$(read_env_val MATCHING_PORT 8001)"
HANDOFF_PORT="$(read_env_val HANDOFF_PORT 8002)"
FEE_PORT="$(read_env_val FEE_PORT 8003)"
MINIO_CONSOLE_PORT="$(read_env_val MINIO_CONSOLE_PORT 9001)"

COMPOSE_ARGS=()
if [ "$WITH_HANDOFF" -eq 1 ]; then
  COMPOSE_ARGS+=(--profile handoff-llm)
fi
COMPOSE_ARGS+=(up -d)
if [ "$NO_BUILD" -eq 0 ]; then
  COMPOSE_ARGS+=(--build)
fi

echo "[kinly] Starting Kinly stack (docker compose ${COMPOSE_ARGS[*]})..."
docker compose "${COMPOSE_ARGS[@]}"

echo "[kinly] Waiting for backend readiness at http://localhost:${BACKEND_PORT}/ready ..."
READY=0
for _ in $(seq 1 45); do
  if curl -fsS "http://localhost:${BACKEND_PORT}/ready" >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 2
done
if [ "$READY" -ne 1 ]; then
  echo "[kinly] Warning: Backend did not report ready within 90s. Check: docker compose logs backend" >&2
fi

if [ "$SEED_DATASETS" -eq 1 ]; then
  echo "[kinly] Seeding additional canonical dataset rows from /app/datasets..."
  docker compose exec backend python /app/database/seeds/seed_from_datasets.py --limit-caregivers 60 --limit-care-files 30 --limit-requests 30
fi

cat <<EOF

============================================================
  Kinly is running!
============================================================
  Web App          : http://localhost:${FRONTEND_PORT}
  API Swagger Docs : http://localhost:${BACKEND_PORT}/docs
  Matching Docs    : http://localhost:${MATCHING_PORT}/docs
  Fee Docs         : http://localhost:${FEE_PORT}/docs
$(if [ "$WITH_HANDOFF" -eq 1 ]; then echo "  Handoff LLM Docs : http://localhost:${HANDOFF_PORT}/docs"; fi)
  MinIO Console    : http://localhost:${MINIO_CONSOLE_PORT}

  Showcase Logins (Password: KinlyDemo2026!)
    Families   : family1@kinly.demo .. family5@kinly.demo
    Caregivers : caregiver1@kinly.demo .. caregiver5@kinly.demo
    Admins     : admin1@kinly.demo .. admin5@kinly.demo
  Demo Script  : docs/demo-showcase.md
  Stop Stack   : ./run.sh --stop
============================================================
EOF
