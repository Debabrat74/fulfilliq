#!/bin/sh
# Nightly backup of the FulfillIQ database. Keeps the last 7 days (NFR-4).
# Cron entry (added with: crontab -e):
#   0 3 * * * /docker/fulfilliq/infra/backup.sh >> /var/log/fulfilliq-backup.log 2>&1
set -eu
cd "$(dirname "$0")"
mkdir -p backups
STAMP=$(date -u +%Y%m%d-%H%M%S)
docker compose exec -T postgres pg_dump -U fulfilliq -d fulfilliq | gzip > "backups/fulfilliq-$STAMP.sql.gz"
find backups -name 'fulfilliq-*.sql.gz' -mtime +7 -delete
echo "backup written: backups/fulfilliq-$STAMP.sql.gz"
