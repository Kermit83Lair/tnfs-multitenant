#!/usr/bin/env bash
set -Eeuo pipefail
[[ $EUID -eq 0 ]] || { echo "Run as root"; exit 1; }
systemctl disable --now tnfsd-multitenant.service tnfs-panel.service tnfs-authd.service 2>/dev/null || true
rm -f /etc/systemd/system/tnfsd-multitenant.service /etc/systemd/system/tnfs-panel.service /etc/systemd/system/tnfs-authd.service
rm -f /usr/local/bin/tnfsd-multitenant
rm -rf /opt/tnfs-multitenant /usr/local/src/tnfsd-multitenant
systemctl daemon-reload
echo "Application removed. NGINX was not modified. User data remains in /srv/tnfs/tenants and /var/lib/tnfs-panel."
