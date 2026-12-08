#!/usr/bin/env bash
# Runs FastAPI (:8000), Next.js (:3000) and Caddy (:$PORT) in one container.
# If any process dies the container exits so the platform restarts it.
set -uo pipefail

export PORT="${PORT:-7860}"
DATA_DIR="${DATA_DIR:-/app/data}"
mkdir -p "$DATA_DIR"

# SQLite lives in $DATA_DIR; it is created and seeded by the backend on first boot.
export DATABASE_URL="sqlite:///${DATA_DIR}/neuronforce.db"
export AGENT_CHECKPOINT_PATH="${DATA_DIR}/agent_checkpoints.db"

(cd /app/backend && exec uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers) &
(cd /app/frontend && PORT=3000 HOSTNAME=127.0.0.1 exec node server.js) &
caddy run --config /app/Caddyfile --adapter caddyfile &

wait -n
echo "A child process exited; shutting down." >&2
kill 0
exit 1
