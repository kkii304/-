#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -f .env ]]; then
  cp .env.production.example .env
  echo "Created .env. Fill in DOMAIN, POSTGRES_PASSWORD, COLLAB_SECRET and deployment secrets, then run again."
  exit 1
fi

DOMAIN_VALUE="$(sed -n 's/^DOMAIN=//p' .env | head -n 1)"
if [[ -z "$DOMAIN_VALUE" || "$DOMAIN_VALUE" == "zhihui.example.com" ]]; then
  echo "Set a real DOMAIN in .env before deploying."
  exit 1
fi
if ! grep -q '^POSTGRES_PASSWORD=.\+' .env || grep -q '^POSTGRES_PASSWORD=replace-' .env; then
  echo "Set a strong POSTGRES_PASSWORD in .env."
  exit 1
fi
if ! grep -q '^COLLAB_SECRET=.\{32,\}' .env || grep -q '^COLLAB_SECRET=replace-' .env; then
  echo "Set a COLLAB_SECRET of at least 32 characters in .env."
  exit 1
fi
if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required."
  exit 1
fi

docker compose config --quiet
docker compose up -d --build

echo "Waiting for https://$DOMAIN_VALUE/api/health ..."
for _ in $(seq 1 40); do
  if curl -fsS --max-time 8 "https://$DOMAIN_VALUE/api/health"; then
    echo
    echo "KnowledgeHub health check passed."
    exit 0
  fi
  sleep 3
done

echo "Health check did not pass. Recent logs:"
docker compose ps
docker compose logs --tail=160 app caddy db
exit 1
