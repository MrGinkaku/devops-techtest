# DevOps Technical Test: Notes App

Stack: FastAPI + PostgreSQL di Docker Compose, Nginx reverse proxy, backup restic terjadwal, monitoring Prometheus/Grafana, logging Loki/Promtail, CI/CD GitHub Actions, provisioning Ansible.

## Arsitektur
```
Internet -> Nginx :80 -> app (FastAPI) -> db (PostgreSQL)
                     \-> /grafana -> Grafana -> Prometheus (node, cadvisor, postgres, nginx, app)
                                             \-> Loki <- Promtail (log semua container)
backup (cron + restic) -> dump DB + volume upload -> repo restic (volume lokal / S3 kompatibel)
```

## Keputusan teknis dan alasan
| Area | Pilihan | Alasan | Trade-off |
|---|---|---|---|
| Server | TODO: isi provider yang dipakai | TODO: alasan (metode bayar, lokasi, harga) | |
| Provisioning | Ansible (provider-agnostic) | Idempotent, jalan di Ubuntu mana pun | Terraform lebih baik untuk membuat VM di cloud API; dipilih Ansible karena provider tidak menyediakan API standar |
| Container | Multi-stage, user non-root (uid 10001), read-only rootfs, healthcheck | Image kecil, permukaan serangan kecil | |
| Backup | restic: dedup + kompresi + enkripsi | Snapshot inkremental, retensi `forget --prune` | Repo lokal satu disk dengan server; production wajib offsite (S3/OSS) |
| Retensi | 7 harian, 4 mingguan, 3 bulanan | Storage tidak tumbuh tanpa batas | |
| Monitoring | Prometheus + Grafana + exporter | Standar industri, pull-based | Tanpa Alertmanager di versi ini |
| Logging | Loki + Promtail | Ringan dibanding ELK, satu UI dengan metrik | Query log kurang kaya dari Elasticsearch |
| CI/CD | GitHub Actions + GHCR + SSH deploy | Setup minim | Tanpa rollback otomatis |

## Setup
1. Server Ubuntu 22.04/24.04 dengan IP publik. Provision: `cp ansible/inventory.ini.example ansible/inventory.ini`, isi IP, lalu
   `ansible-playbook -i ansible/inventory.ini ansible/site.yml -e repo_url=<URL_REPO>`.
2. Di server: `cd /opt/techtest && cp .env.example .env`, isi semua password (jangan commit `.env`), lalu `make up`.
3. App: `http://<IP>/`  Grafana: `http://<IP>/grafana/` (login dari `.env`).
4. Grafana: Explore > Loki untuk log; import dashboard ID 1860 (Node Exporter), 193 (cAdvisor), 9628 (PostgreSQL).

## Backup dan restore
- Otomatis tiap 6 jam (`BACKUP_CRON` di `.env`). Manual: `make backup`, daftar snapshot: `make snapshots`.
- Demo restore end-to-end: `make demo-restore` (tambah data, backup, hapus data, restore, verifikasi).
- RPO maksimal 6 jam. RTO sekitar 5 menit (restore satu perintah). TODO: isi hasil demo + screenshot.
- Production: arahkan `RESTIC_REPOSITORY` ke S3/OSS di region berbeda, tambah alert bila backup terakhir lebih tua dari 12 jam.

## CI/CD
`ci-cd.yml`: test (pytest + validasi compose) -> build image ke GHCR -> deploy SSH + cek `/healthz`.
Secrets: `SSH_HOST`, `SSH_USER`, `SSH_KEY`. Environment `production` bisa diberi approval manual.

## Penggunaan di production (jawaban untuk sesi review)
- Alert `TargetDown`, `HighCPU`, `DiskAlmostFull`, `App5xx` sudah ada di `monitoring/alerts.yml`; tambahkan Alertmanager ke Slack/WA.
- Alur troubleshooting: alert -> dashboard Node/cAdvisor (resource) -> Loki (`{service="app"} |= "level=ERROR"`) -> `docker compose logs`.
- Langkah berikutnya: TLS (Caddy/certbot), secret manager, Postgres managed/replika, remote state dan staging.

## Keterbatasan yang diketahui
TODO: tulis jujur di sini (misal tanpa TLS, backup repo masih satu server).

## Mode tanpa cloud (fallback)
Server cloud tidak tersedia (kendala pembayaran). Stack dijalankan di VM Ubuntu lokal (Multipass) atau langsung di host, akses publik sementara:
`cloudflared tunnel --url http://localhost:80` (URL trycloudflare.com berubah tiap dijalankan).
Job `deploy` di CI non-aktif sampai `DEPLOY_ENABLED=true`.

## Masalah yang ditemui dan perbaikannya
- nginx crash-loop saat pertama kali `make up`: `duplicate "log_format" name "main"`. Image nginx sudah mendefinisikan format `main`; diganti nama menjadi `techtest`. Diagnosis: `docker compose ps` (status Restarting), `docker compose logs nginx`.
- node-exporter: mount `/` dengan `rslave` ditolak Docker Desktop di macOS; opsi `rslave` dihapus.
