#!/usr/bin/env bash
# Starts the stack if needed, then opens the security demo console.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose up -d >/dev/null
if curl -s -o /dev/null http://localhost:8501/; then
  echo "Security console is already running: http://localhost:8501"
  open http://localhost:8501
  exit 0
fi
(sleep 1; open http://localhost:8501) &
exec python3 demo_ui/server.py
