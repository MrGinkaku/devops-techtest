.PHONY: up down logs test backup snapshots demo-restore
.PHONY: up down logs test backup snapshots demo-restore
up:        ; docker compose up -d --build
down:      ; docker compose down
logs:      ; docker compose logs -f --tail=100
test:      ; cd app && pip install -q -r requirements-dev.txt && python -m pytest -q
backup:    ; docker compose exec backup /usr/local/bin/backup.sh
snapshots: ; docker compose exec backup restic snapshots
demo-restore: ; bash scripts/demo-restore.sh
