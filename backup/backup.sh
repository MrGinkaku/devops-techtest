#!/bin/bash
set -euo pipefail
source /etc/backup.env
TS=$(date +%Y%m%dT%H%M%S)
DUMP=/tmp/db.dump
log(){ echo "$(date -Is) level=INFO backup: $*"; }

restic snapshots >/dev/null 2>&1 || { log "init repo"; restic init; }

log "pg_dump start"
pg_dump -h "$PGHOST" -U "$PGUSER" -d "$PGDATABASE" -Fc -f "$DUMP"
log "dump size=$(du -h "$DUMP" | cut -f1)"

# restic: dedup + kompresi + enkripsi. Dump dan volume app masuk satu snapshot.
restic backup "$DUMP" /data/uploads --tag scheduled --host techtest --quiet
rm -f "$DUMP"

# retensi: jaga disk tetap terkendali
restic forget --group-by host,tags --tag scheduled --keep-daily 7 --keep-weekly 4 --keep-monthly 3 --prune --quiet
restic check --read-data-subset=5% --quiet
log "done: $(restic stats --mode raw-data | tail -1)"
