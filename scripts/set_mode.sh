#!/usr/bin/env bash
# Usage: scripts/set_mode.sh vulnerable | secure
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-}" in
  vulnerable) value=true ;;
  secure) value=false ;;
  *) echo "usage: $0 vulnerable|secure" >&2; exit 2 ;;
esac
sed -i '' "s/^VULNERABLE_MODE=.*/VULNERABLE_MODE=${value}/" .env
sed -i '' -E "s/^GUARD_(INPUT|OUTPUT|DOCUMENT|PROMPT)=.*/GUARD_\1=true/" .env
docker compose up -d --force-recreate gateway >/dev/null 2>&1
until curl -skf https://localhost:8443/health | grep -q "\"vulnerable_mode\":${value}"; do sleep 1; done
echo "Mode: $1 (VULNERABLE_MODE=${value})"
