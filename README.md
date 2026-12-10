# DevOps Technical Test: Notes App

Aplikasi catatan sederhana (FastAPI + PostgreSQL) yang dipaketkan dengan praktik DevOps: container, backup terjadwal dengan restore terbukti, monitoring, logging terpusat, CI/CD, dan provisioning server dengan Ansible. Fokus repo ini adalah keputusan teknis, trade-off, dan buktinya, bukan kompleksitas aplikasi.

## 1. Status dan konteks

**Kendala utama: tidak ada server cloud.** Akun AWS, GCP, DigitalOcean, Alibaba Cloud, dan Akamai tidak dapat dipakai karena kendala pembayaran, dan akun AWS sempat kena suspend. Kendala ini sudah dikomunikasikan lebih awal ke reviewer, dan pendekatan pengganti berikut disetujui tim: provisioning dengan Ansible untuk server Ubuntu, dengan akses publik sementara lewat Cloudflare Tunnel.

Yang sebenarnya dikerjakan:

- Seluruh stack (12 container) berjalan di Docker Desktop (macOS). Akses publik sementara lewat Cloudflare Tunnel. URL dan jam aktifnya dicantumkan di email pengiriman, karena URL berubah setiap tunnel dijalankan ulang.
- Playbook Ansible ada di `ansible/site.yml`. Provisioning diuji di VM Multipass (Ubuntu 24.04): selesai tanpa error, dan run ulang menunjukkan changed=0 (idempotent). Belum diuji di server cloud, dan stack belum dijalankan di VM tersebut.

| Task | Status | Bukti |
|---|---|---|
| 1. Provisioning | Playbook Ansible tersedia. Provisioning diuji di VM Multipass (Ubuntu 24.04), idempotent, belum di server cloud | `ansible/site.yml` |
| 2. Container dan deploy | Berjalan: 12 container, `/healthz` dan `/readyz` 200, unit test 4 passed | tangkapan layar terminal dan aplikasi (lampiran email) |
| 3. Backup dan restore | Terbukti: restore end-to-end, retensi, jadwal otomatis | bagian 5 di bawah |
| 4. Monitoring dan logging | Dashboard Node dan PostgreSQL terisi, log Loki berjalan. Dashboard container tidak terisi di Docker Desktop | bagian 6 di bawah |
| 5. CI/CD | Job `test` dan `build` hijau, `deploy` sengaja nonaktif | run #1 di tab Actions |

## 2. Arsitektur

Diagram alur sebenarnya (termasuk Cloudflare Tunnel, exporter Prometheus, dan GHCR):

```mermaid
flowchart TD
  U(("User")) -->|HTTPS| CF["Cloudflare Tunnel"]
  CF --> N["Nginx :80"]
  N --> A["FastAPI app"]
  N -->|"/grafana"| G["Grafana"]
  A --> DB[("PostgreSQL")]
  A --> V[("Volume uploads")]

  subgraph Monitoring
    P["Prometheus"]
    G --> P
    G --> L["Loki"]
    PT["Promtail"] -->|"log container"| L
    P -->|scrape| A
    P -->|scrape| NE["node-exporter"]
    P -->|scrape| CA["cAdvisor"]
    P -->|scrape| PE["postgres-exporter"]
    P -->|scrape| NX["nginx-exporter"]
  end

  subgraph Backup
    B["backup: cron + restic"] -->|pg_dump| DB
    B -->|file| V
    B --> R[("Repo restic")]
  end

  GH["GitHub Actions"] -->|"build dan push"| GHCR[("GHCR")]
  GH -.->|"deploy SSH, nonaktif"| S["Server Ubuntu"]
  AN["Ansible"] -.->|provision| S
```

Peta komponen per file (dihasilkan otomatis dengan gitdiagram dari isi repo). Gambar ini tidak menampilkan Cloudflare Tunnel, exporter Prometheus, dan GHCR, yang ada di diagram di atas:

![Peta komponen](docs/architecture.png)

## 3. Keputusan teknis dan alasan

| Area | Pilihan | Alasan | Trade-off |
|---|---|---|---|
| Server | Docker Desktop lokal + Cloudflare Tunnel | Semua provider cloud terkendala pembayaran. Tunnel gratis, tanpa kartu | Bukan server permanen, URL berubah, mati saat laptop mati |
| Provisioning | Ansible | Idempotent, tidak bergantung API provider, jalan di Ubuntu mana pun | Terraform lebih tepat untuk membuat VM lewat API cloud. Dipilih Ansible karena tidak ada provider cloud |
| Container | Multi-stage, user non-root (uid 10001), rootfs read-only, healthcheck | Image kecil, permukaan serangan kecil | |
| Reverse proxy | Nginx, `/metrics` ditolak (404) di sisi publik, `/nginx_status` dibatasi ke jaringan Docker | Metrik tidak boleh terbuka ke internet | Prometheus scrape langsung ke container, tidak lewat Nginx |
| Backup | restic: kompresi + enkripsi + snapshot | Snapshot terversi, retensi dengan `forget --prune` | Repo masih satu host dengan aplikasi. Production wajib offsite (S3/OSS) |
| Retensi | 7 harian, 4 mingguan, 3 bulanan | Storage tidak tumbuh tanpa batas | |
| Monitoring | Prometheus + Grafana + exporter | Standar industri, pull-based | Tanpa Alertmanager di versi ini |
| Logging | Loki + Promtail | Ringan, satu UI dengan metrik | Query log kurang kaya dibanding Elasticsearch |
| CI/CD | GitHub Actions + GHCR | Setup minim | Tanpa rollback otomatis |

## 4. Menjalankan

Lokal (Docker Desktop, atau Docker di Linux):

```bash
cp .env.example .env     # ganti semua password change-me-*
make test                # 4 passed
make up                  # build dan start, 2-5 menit saat pertama
curl -i localhost/healthz && curl -i localhost/readyz
```

Aplikasi: `http://localhost/`. Grafana: `http://localhost/grafana/` (login dari `.env`).

Dashboard Grafana diimpor manual (Dashboards > New > Import): ID 1860 (Node Exporter Full) dan 9628 (PostgreSQL Database), datasource Prometheus. Log: Explore > Loki, query `{service="app"}`.

Akses publik sementara tanpa cloud:

```bash
cloudflared tunnel --url http://localhost:80
caffeinate -d      # terminal lain, supaya Mac tidak sleep
```

Server Ubuntu (22.04/24.04):

```bash
cp ansible/inventory.ini.example ansible/inventory.ini    # isi IP dan user
ansible-playbook -i ansible/inventory.ini ansible/site.yml \
  -e repo_url=https://github.com/MrGinkaku/devops-techtest.git
# di server: cd /opt/techtest && cp .env.example .env && make up
```

Playbook memasang Docker, mengaktifkan firewall (hanya 22, 80, 443), fail2ban, SSH hanya dengan key tanpa login root, lalu meng-clone repo.

## 5. Backup dan restore

- Otomatis lewat cron di container `backup` (`BACKUP_CRON`, default tiap 6 jam). Manual: `make backup`. Daftar snapshot: `make snapshots`.
- Setiap snapshot berisi dump PostgreSQL (`pg_dump -Fc`) dan volume upload, terenkripsi di repo restic.
- RPO maksimal 6 jam (interval cron). RTO: restore satu perintah. Pada demo dengan data kecil selesai dalam hitungan detik. RTO production bergantung ukuran data dan belum diukur.

**Bukti restore end-to-end** (`make demo-restore`): catatan ditambah, backup dijalankan, tabel di-`TRUNCATE` (API mengembalikan `[]`), restore dari snapshot terbaru, lalu data kembali:

```
== 3. SIMULASI BENCANA: truncate tabel notes
jumlah catatan sekarang:
[]
== 4. restore snapshot terbaru
Summary: Restored 4 files/dirs (2.840 KiB) in 0:00
restore finished
== 5. verifikasi
[{"id":2,"text":"data-sebelum-backup",...},{"id":1,"text":"data-sebelum-backup",...}]
```

**Bukti retensi:** `restic forget --keep-last 3 --prune` menghapus 4 snapshot dan ukuran repo turun dari 12,193 KiB menjadi 5,290 KiB. Kebijakan produksi (7 harian, 4 mingguan, 3 bulanan) berjalan otomatis di setiap eksekusi `backup.sh`.

**Bukti jadwal otomatis:** dengan `BACKUP_CRON=*/2 * * * *`, log menunjukkan `backup scheduler started`, lalu backup berjalan sendiri pukul 04:26:01 UTC dan menghasilkan snapshot baru bertag `scheduled`. Setelah itu jadwal dikembalikan ke normal.

## 6. Monitoring dan logging

- Prometheus men-scrape 6 target (app, node-exporter, cAdvisor, postgres-exporter, nginx-exporter, dan dirinya sendiri), semuanya `up`.
- Grafana: dashboard Node Exporter Full (ID 1860) dan PostgreSQL Database (ID 9628) terisi. Datasource Prometheus dan Loki di-provision otomatis.
- Aturan alert di `monitoring/alerts.yml`: `TargetDown`, `HighCPU`, `DiskAlmostFull`, `App5xx`. Belum ada Alertmanager, jadi alert hanya terlihat di Prometheus.
- Logging: Promtail membaca log semua container lewat Docker socket dan mengirim ke Loki dengan label `service` dan `container`.

**Contoh troubleshooting dengan log.** Saat `db` dihentikan, `/readyz` mengembalikan `503 {"detail":"db unavailable"}`. Query Loki `{service="app"} |= "readyz failed"` menunjukkan dua tahap kegagalan:

1. `Name or service not known`: container db berhenti, DNS Docker tidak lagi meresolve nama `db`.
2. `connection to server at "172.18.0.4", port 5432 failed: Connection refused`: container db sudah menyala, tetapi Postgres belum siap menerima koneksi.

Setelah Postgres siap, `/readyz` kembali `200 {"status":"ready"}` tanpa restart aplikasi, jadi koneksi dibuka ulang dengan benar.

## 7. CI/CD

`.github/workflows/ci-cd.yml`: `test` (pytest + validasi `docker compose config`), lalu `build` (image ke GHCR), lalu `deploy` lewat SSH. Job `deploy` nonaktif sampai variabel repo `DEPLOY_ENABLED=true` karena tidak ada server. Run #1: `test` (14 detik) dan `build` (26 detik) hijau, `deploy` dilewati. Secrets yang dibutuhkan saat aktif: `SSH_HOST`, `SSH_USER`, `SSH_KEY`. Dua warning "Node.js 20 is deprecated" dari GitHub tidak memengaruhi hasil dan dapat diselesaikan dengan menaikkan versi action. Push image ke GHCR belum terverifikasi dari tab Packages.

## 8. Masalah yang ditemui dan perbaikannya

1. **Nginx crash-loop** saat `make up` pertama: `duplicate "log_format" name "main"`. Image nginx sudah punya format `main`. Diagnosis: `docker compose ps` (Restarting) dan `docker compose logs nginx`. Perbaikan: format diganti nama menjadi `techtest`.
2. **node-exporter gagal start di macOS**: mount `/` dengan opsi `rslave` ditolak Docker Desktop. Opsi `rslave` dihapus.
3. **Target Makefile `backup` tidak berjalan**: `make` menganggap target sudah up to date karena ada folder `backup/` (`make: 'backup' is up to date`). Perbaikan: deklarasi `.PHONY`.
4. **Retensi backup tidak pernah menghapus apa pun**: nama dump ber-timestamp membuat tiap snapshot punya path unik, sedangkan restic mengelompokkan snapshot per host dan path, sehingga output `forget` menampilkan tujuh grup "keep 1 snapshots". Perbaikan: nama dump tetap (`/tmp/db.dump`) dan `forget --group-by host,tags`. Terbukti dengan prune yang menurunkan ukuran repo dari 12,193 KiB ke 5,290 KiB.
5. **Deduplikasi tidak efektif untuk dump database**: ukuran repo tumbuh dari 1,944 KiB (1 snapshot) menjadi 12,193 KiB (7 snapshot), sekitar 1,7 KiB per snapshot, kemungkinan karena format `pg_dump -Fc` membuat byte dump berbeda tiap kali. Kontrol storage di sini datang dari retensi, bukan dedup. Peningkatan yang disarankan: `pg_dump --format=plain`, atau pgBackRest dengan WAL archiving (sekaligus memberi point-in-time recovery).
6. **Dashboard container kosong di Docker Desktop**: target cAdvisor `up`, tetapi query `container_cpu_usage_seconds_total` hanya punya label `id` (tanpa `name`) dan `count(...{name!=""})` mengembalikan kosong. Diagnosis berlapis dari log cAdvisor. Pertama, factory Docker gagal terdaftar (`Cannot connect to the Docker daemon`), diperbaiki dengan mount `/var/run/docker.sock` eksplisit. Kedua, setelah factory terdaftar, muncul `failed to identify the read-write layer ID ... layerdb/mounts/.../mount-id: no such file or directory`: layout storage Docker Desktop (image store containerd) tidak kompatibel dengan cAdvisor v0.49.1. Perbaikan yang mungkin (mematikan image store containerd) mengubah seluruh image lokal, jadi tidak diambil. Dashboard container diharapkan terisi di host Linux dengan Docker klasik, tetapi itu belum diuji.
7. **Nama image GHCR harus huruf kecil**: `github.repository` mengandung huruf besar (`MrGinkaku`). Nama image di workflow ditulis eksplisit huruf kecil (`ghcr.io/mrginkaku/devops-techtest/app`) sebelum push pertama.
8. **Salah tafsir saat debugging dashboard**: dugaan awal bahwa dashboard Docker (ID 193, terakhir diperbarui 2017) usang ternyata bukan akar masalah. Pengecekan label metrik langsung di Prometheus yang membuktikan penyebab sebenarnya (poin 6). Pelajaran: verifikasi data di sumbernya sebelum mengganti dashboard.
9. **Playbook Ansible gagal di `git clone` saat diuji di VM Multipass**: `/opt/techtest` belum ada dan `/opt` milik root, sedangkan clone berjalan sebagai user deploy (`Permission denied`). Delapan task sebelumnya sudah berhasil. Perbaikan: task membuat folder dengan pemilik user deploy sebelum clone. Run kedua selesai dengan `failed=0` dan task lama berstatus `ok`. Catatan: karena play berhenti sebelum handler berjalan, restart layanan SSH tertunda pada run yang gagal. Untuk production tambahkan `meta: flush_handlers` setelah task konfigurasi SSH.

## 9. Keterbatasan yang diketahui

| Keterbatasan | Dampak | Bukti | Rencana production |
|---|---|---|---|
| Tidak ada server permanen. Akses publik lewat Cloudflare Tunnel | URL berubah tiap dijalankan ulang, mati saat laptop mati atau sleep. Log tunnel juga mencatat reconnect otomatis (`no recent network activity`) yang pulih dalam 1 sampai 2 detik | log cloudflared dan tangkapan layar dari HP (lampiran email) | VM atau server dengan IP tetap, domain, dan TLS |
| Metrik host = metrik VM Docker Desktop | Dashboard Node menampilkan 14 core, 8 GiB RAM, uptime menit, `Root FS Used` N/A | tangkapan layar Grafana Node (lampiran email) | Node exporter di host Linux |
| Dashboard container (cAdvisor) kosong | Tidak ada visibilitas CPU dan memori per container di Grafana | bagian 8, poin 6 | Host Linux dengan Docker klasik, atau versi cAdvisor yang mendukung image store containerd |
| Tanpa TLS di origin | HTTPS hanya di sisi tunnel. Grafana ikut terbuka lewat tunnel, dilindungi login dengan password acak | `nginx/default.conf` | Caddy atau certbot, serta pembatasan akses Grafana |
| Repo backup restic satu host dengan aplikasi | Disk atau host hilang berarti backup ikut hilang | `docker-compose.yml` | Arahkan `RESTIC_REPOSITORY` ke S3/OSS di region berbeda |
| Dedup tidak efektif untuk dump `-Fc` | Ukuran repo tumbuh linear terhadap jumlah snapshot sampai retensi menghapusnya | bagian 8, poin 5 | `pg_dump --format=plain` atau pgBackRest |
| Pipeline deploy SSH belum pernah dijalankan | Job `deploy` nonaktif, tidak teruji | tab Actions | Aktifkan setelah ada server, tambah rollback |
| Satu instance, tanpa HA dan tanpa Alertmanager | Alert hanya terlihat di Prometheus | `monitoring/alerts.yml` | Alertmanager ke Slack atau WhatsApp, replika Postgres |
| Playbook Ansible hanya diuji di VM Multipass (provisioning), belum di server cloud dan belum menjalankan stack | | `ansible/site.yml` | Uji di server Ubuntu sungguhan |

## 10. Jika dipakai di production

- Alert jika backup terakhir lebih tua dari 12 jam, dan Alertmanager ke kanal tim.
- Backup offsite (S3/OSS), uji restore berkala, dan ukur RTO sebenarnya.
- TLS di origin, secret manager, Postgres terkelola atau replika, staging, dan rollback otomatis.
- Alur troubleshooting: alert, lalu dashboard Node/PostgreSQL (resource), lalu Loki (`{service="app"} |= "level=ERROR"`), lalu `docker compose logs`.
