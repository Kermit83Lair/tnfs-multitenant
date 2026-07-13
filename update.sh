#!/usr/bin/env bash
set -Eeuo pipefail

[[ $EUID -eq 0 ]] || { echo "Run as root" >&2; exit 1; }

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR=/opt/tnfs-multitenant
SRC_DIR=/usr/local/src/tnfsd-multitenant
TNFSD_REF="${TNFSD_REF:-dd565c860e4ccd066e422ba98129d2b83c8c7b1b}"

for service in tnfsd-multitenant.service tnfs-panel.service tnfs-authd.service; do
  systemctl stop "$service" 2>/dev/null || true
done

# When update.sh is run from a newer release archive, refresh application code.
if [[ "$SCRIPT_DIR" != "$APP_DIR" ]]; then
  rsync -a --delete \
    --exclude '.git' --exclude '*.zip' --exclude '*.tar.gz' \
    --exclude '__pycache__' --exclude 'venv' \
    "$SCRIPT_DIR/" "$APP_DIR/"
fi
chown -R root:root "$APP_DIR"
chmod -R a-w "$APP_DIR"

# Recreate the virtual environment only if it is missing.
if [[ ! -x "$APP_DIR/venv/bin/python" ]]; then
  python3 -m venv "$APP_DIR/venv"
fi
"$APP_DIR/venv/bin/pip" install --upgrade pip wheel
"$APP_DIR/venv/bin/pip" install -r "$APP_DIR/web/requirements.txt"

if ! grep -q '^TNFS_PANEL_BIND=' /etc/tnfs-panel.env; then
  echo 'TNFS_PANEL_BIND=0.0.0.0:8088' >> /etc/tnfs-panel.env
fi

if [[ -d "$SRC_DIR/.git" ]]; then
  git -C "$SRC_DIR" fetch origin master --tags
  git -C "$SRC_DIR" reset --hard "$TNFSD_REF"
  git -C "$SRC_DIR" clean -fdx
else
  rm -rf "$SRC_DIR"
  git clone https://github.com/FujiNetWIFI/tnfsd.git "$SRC_DIR"
  git -C "$SRC_DIR" reset --hard "$TNFSD_REF"
fi
python3 "$APP_DIR/patch_upstream.py" "$SRC_DIR" --overlay "$APP_DIR/overlay"
make -C "$SRC_DIR/src" clean || true
make -C "$SRC_DIR/src" OS=LINUX ENABLE_CHROOT=yes
install -o root -g root -m 0755 "$SRC_DIR/bin/tnfsd" /usr/local/bin/tnfsd-multitenant

install -o root -g root -m 0644 "$APP_DIR/systemd/tnfs-authd.service" /etc/systemd/system/
install -o root -g root -m 0644 "$APP_DIR/systemd/tnfs-panel.service" /etc/systemd/system/
install -o root -g root -m 0644 "$APP_DIR/systemd/tnfsd-multitenant.service" /etc/systemd/system/

# Existing NGINX configuration is intentionally left untouched.

(cd "$APP_DIR/web" && runuser -u tnfsweb -- env \
  TNFS_DB_PATH=/var/lib/tnfs-panel/tnfs.db \
  TNFS_TENANT_ROOT=/srv/tnfs/tenants \
  "$APP_DIR/venv/bin/python" -c 'from common import init_db; init_db()')

systemctl daemon-reload
systemctl restart tnfs-authd.service tnfs-panel.service tnfsd-multitenant.service
systemctl --no-pager --full status tnfs-authd.service tnfs-panel.service tnfsd-multitenant.service

if [[ -e /etc/nginx/sites-enabled/tnfs-panel.conf || -e /etc/nginx/sites-available/tnfs-panel.conf ]]; then
  echo "WARNING: legacy TNFS NGINX configuration exists and was not modified."
fi
