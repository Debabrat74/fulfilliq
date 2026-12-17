#!/bin/sh
# Proves the newest backup restores (NFR-4): loads it into a scratch database and counts complaints.
# The live database is not touched. Run from this folder after at least one backup exists.
set -eu
cd "$(dirname "$0")"
LATEST=$(ls -1t backups/fulfilliq-*.sql.gz | head -n 1)
echo "restoring $LATEST into a scratch database"
docker compose exec -T postgres psql -U fulfilliq -d postgres -q -c "DROP DATABASE IF EXISTS restore_test;" -c "CREATE DATABASE restore_test;"
gunzip -c "$LATEST" | docker compose exec -T postgres psql -U fulfilliq -d restore_test -q
docker compose exec -T postgres psql -U fulfilliq -d restore_test -t -c "SELECT 'complaints restored: ' || count(*) FROM complaints;"
docker compose exec -T postgres psql -U fulfilliq -d postgres -q -c "DROP DATABASE restore_test;"
echo "restore test finished"
