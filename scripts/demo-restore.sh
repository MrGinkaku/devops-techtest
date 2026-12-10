#!/bin/bash
# Demo: tambah data -> backup -> hapus data -> restore -> data kembali
set -euo pipefail
cd "$(dirname "$0")/.."
URL=${URL:-http://localhost}
echo "== 1. tambah catatan"
curl -fsS -X POST $URL/api/notes -H 'Content-Type: application/json' -d '{"text":"data-sebelum-backup"}'; echo
echo "== 2. backup"
docker compose exec -T backup /usr/local/bin/backup.sh
echo "== 3. SIMULASI BENCANA: truncate tabel notes"
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "TRUNCATE notes RESTART IDENTITY;"'
echo "jumlah catatan sekarang:"; curl -fsS $URL/api/notes; echo
echo "== 4. restore snapshot terbaru"
docker compose exec -T backup /usr/local/bin/restore.sh latest
echo "== 5. verifikasi"
curl -fsS $URL/api/notes; echo
