#!/usr/bin/env sh
# Nightly database backup for the production Compose stack.
#
#   deploy/backup.sh                 # writes backups/crm-YYYYmmdd-HHMMSS.dump
#   BACKUP_DIR=/srv/backups KEEP_DAYS=30 deploy/backup.sh
#
# Cron example (02:30 every night):
#   30 2 * * * cd /opt/ai-powered-crm && deploy/backup.sh >> backups/backup.log 2>&1
#
# Restore (stops writes first; see docs/deployment.md):
#   docker compose -f docker-compose.prod.yml exec -T db \
#     pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists < backups/<file>.dump
#
# A backup on the same disk as the database is not a backup: copy the files off the server
# (object storage, another machine) as well.
set -eu

cd "$(dirname "$0")/.."
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
BACKUP_DIR="${BACKUP_DIR:-backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"

mkdir -p "$BACKUP_DIR"
target="$BACKUP_DIR/crm-$(date -u +%Y%m%d-%H%M%S).dump"
tmp="$target.partial"

# Custom format (-Fc) is compressed and lets pg_restore restore selectively.
# The variables are expanded inside the container, so no password passes through this shell.
docker compose -f "$COMPOSE_FILE" exec -T db \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner' > "$tmp"

# An empty or truncated dump must not replace a good one.
if [ ! -s "$tmp" ]; then
  rm -f "$tmp"
  echo "backup failed: empty dump" >&2
  exit 1
fi
mv "$tmp" "$target"
echo "backup written: $target ($(du -h "$target" | cut -f1))"

find "$BACKUP_DIR" -name 'crm-*.dump' -type f -mtime +"$KEEP_DAYS" -print -delete
