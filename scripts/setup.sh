#!/usr/bin/env bash
# One command from clean checkout to a seeded, running stack.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  cp .env.example .env
  secret=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')
  sed -i '' "s|^JWT_SECRET=.*|JWT_SECRET=${secret}|" .env
fi
docker compose --profile setup run --rm -T ollama-pull
docker compose --profile tools build hashcat
docker compose up -d --build
until curl -skf https://localhost:8443/health | grep -q '"status":"ok"'; do sleep 1; done
docker compose exec -T gateway python seed.py
echo "Ready: https://localhost:8443"
