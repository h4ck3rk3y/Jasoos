#!/usr/bin/env bash
set -euo pipefail

echo "Stopping Gunicorn..."
pkill -f "gunicorn app:app" || true

echo "Stopping RQ workers..."
pkill -f "rq worker" || true

echo "Emptying RQ queues..."
rq empty --all || true

echo "Done."
