#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP_DIR="${1:-backups/$STAMP}"
mkdir -p "$BACKUP_DIR"

docker compose exec -T db \
  pg_dump -U zhihui -d zhihui --format=custom > "$BACKUP_DIR/database.dump"
docker compose exec -T app \
  tar -C /data -czf - . > "$BACKUP_DIR/persistent-data.tar.gz"

(
  cd "$BACKUP_DIR"
  sha256sum database.dump persistent-data.tar.gz > checksums.sha256
)

echo "Backup created: $BACKUP_DIR"
echo "Store .env and provider secrets separately in a secure secret manager."
