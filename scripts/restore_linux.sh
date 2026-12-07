#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

BACKUP_DIR="${1:-}"
if [[ -z "$BACKUP_DIR" ]]; then
  echo "Usage: bash scripts/restore_linux.sh backups/<timestamp>"
  exit 1
fi
if [[ ! -f "$BACKUP_DIR/database.dump" || ! -f "$BACKUP_DIR/persistent-data.tar.gz" ]]; then
  echo "Backup directory is incomplete."
  exit 1
fi
if [[ "${KNOWLEDGEHUB_RESTORE_CONFIRM:-}" != "RESTORE" ]]; then
  echo "Restore overwrites current data."
  echo "Run with: KNOWLEDGEHUB_RESTORE_CONFIRM=RESTORE bash scripts/restore_linux.sh $BACKUP_DIR"
  exit 1
fi

docker compose up -d db
docker compose stop app caddy
docker compose exec -T db \
  pg_restore -U zhihui -d zhihui --clean --if-exists < "$BACKUP_DIR/database.dump"
docker compose run --rm -T --entrypoint tar app \
  -C /data -xzf - < "$BACKUP_DIR/persistent-data.tar.gz"
docker compose up -d app caddy

echo "Restore complete. Verify /api/health and the application login flow."
