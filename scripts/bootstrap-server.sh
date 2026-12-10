#!/bin/bash
# Alternatif manual (tanpa Ansible) untuk menyiapkan server Ubuntu
set -euo pipefail
curl -fsSL https://get.docker.com | sh
usermod -aG docker "${SUDO_USER:-ubuntu}"
apt-get install -y git ufw fail2ban
ufw allow 22/tcp && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable
