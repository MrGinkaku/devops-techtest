#!/bin/bash
# Pakai: restore.sh [snapshot-id|latest]  (jalankan di dalam container backup)
set -euo pipefail
source /etc/backup.env
SNAP=${1:-latest}
WORK=/tmp/restore-$$
mkdir -p "$WORK"
restic restore "$SNAP" --target "$WORK"
DUMP=$(find "$WORK/tmp" -name 'db.dump' | head -1)
echo "restoring DB from $DUMP"
pg_restore -h "$PGHOST" -U "$PGUSER" -d "$PGDATABASE" --clean --if-exists --no-owner "$DUMP"
if [ -d "$WORK/data/uploads" ]; then
  cp -a "$WORK/data/uploads/." /data/uploads/
  echo "uploads restored"
fi
rm -rf "$WORK"
echo "restore finished"
