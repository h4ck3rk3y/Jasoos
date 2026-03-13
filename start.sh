#!/usr/bin/env bash
set -euo pipefail

NUM_WORKERS=${NUM_WORKERS:-8}
PORT=${PORT:-8000}

echo "Starting $NUM_WORKERS RQ workers..."
for i in $(seq 1 "$NUM_WORKERS"); do
  rq worker "$i" &
done

echo "Starting Gunicorn on port $PORT..."
exec gunicorn app:app \
  --bind "0.0.0.0:$PORT" \
  --workers 4 \
  --timeout 120 \
  --access-logfile -
