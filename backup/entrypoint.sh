#!/bin/bash
set -euo pipefail
# cron tidak mewarisi env, simpan ke file yang di-source oleh script
printenv | grep -E '^(PG|RESTIC|AWS|BACKUP|TZ)' | sed 's/^/export /; s/=/="/; s/$/"/' > /etc/backup.env
echo "${BACKUP_CRON:-0 */6 * * *} /usr/local/bin/backup.sh >> /proc/1/fd/1 2>&1" > /etc/crontabs/root
echo "backup scheduler started, cron='${BACKUP_CRON:-0 */6 * * *}'"
exec crond -f -l 8
