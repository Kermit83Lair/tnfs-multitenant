#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="/opt/tnfs-multitenant"
SRC_DIR="/usr/local/src/tnfsd-multitenant"
TNFSD_REF="${TNFSD_REF:-dd565c860e4ccd066e422ba98129d2b83c8c7b1b}"
TENANT_ROOT="/srv/tnfs/tenants"
DB_DIR="/var/lib/tnfs-panel"
ENV_FILE="/etc/tnfs-panel.env"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@localhost}"
ADMIN_USER="${ADMIN_USER:-admin}"

log() { printf '\n\033[1;32m[TNFS-MT]\033[0m %s\n' "$*"; }
die() { printf '\n\033[1;31m[ERROR]\033[0m %s\n' "$*" >&2; exit 1; }
trap 'rc=$?; die "Installation failed at line $LINENO (exit $rc): $BASH_COMMAND"' ERR

[[ $EUID -eq 0 ]] || die "Run as root: sudo bash install.sh"

log "Installing Ubuntu packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y \
  ca-certificates git build-essential xa65 xxd \
  python3 python3-venv python3-pip sqlite3 openssl rsync curl

log "Creating service accounts and directories"
getent group tnfs >/dev/null || groupadd --system tnfs
id tnfsd >/dev/null 2>&1 || useradd --system --gid tnfs --home-dir /nonexistent --shell /usr/sbin/nologin tnfsd
id tnfsweb >/dev/null 2>&1 || useradd --system --gid tnfs --home-dir "$APP_DIR" --shell /usr/sbin/nologin tnfsweb

install -d -o root -g tnfs -m 0770 "$TENANT_ROOT"
install -d -o tnfsweb -g tnfs -m 0770 "$TENANT_ROOT/.control"
install -d -o tnfsweb -g tnfs -m 0750 "$DB_DIR"
install -d -o root -g root -m 0755 "$APP_DIR"

log "Installing panel source"
rsync -a --delete \
  --exclude '.git' --exclude '*.zip' --exclude '*.tar.gz' \
  --exclude '__pycache__' --exclude 'venv' \
  "$SCRIPT_DIR/" "$APP_DIR/"
chown -R root:root "$APP_DIR"
chmod -R a-w "$APP_DIR"

log "Creating Python virtual environment"
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install --upgrade pip wheel
"$APP_DIR/venv/bin/pip" install -r "$APP_DIR/web/requirements.txt"

log "Preparing panel configuration"
if [[ ! -f "$ENV_FILE" ]]; then
  SECRET="$(openssl rand -hex 32)"
  cat > "$ENV_FILE" <<ENV
TNFS_SECRET_KEY=$SECRET
TNFS_DB_PATH=$DB_DIR/tnfs.db
TNFS_TENANT_ROOT=$TENANT_ROOT
TNFS_AUTH_SOCKET_HOST=$TENANT_ROOT/.control/auth.sock
TNFS_DEFAULT_QUOTA=1073741824
TNFS_MAX_UPLOAD=268435456
TNFS_COOKIE_SECURE=0
TNFS_PANEL_BIND=0.0.0.0:8088
ENV
  chmod 0640 "$ENV_FILE"
  chown root:tnfs "$ENV_FILE"
fi

if ! grep -q '^TNFS_PANEL_BIND=' "$ENV_FILE"; then
  echo 'TNFS_PANEL_BIND=0.0.0.0:8088' >> "$ENV_FILE"
fi

log "Downloading and patching the tested FujiNetWIFI/tnfsd revision $TNFSD_REF"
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

log "Compiling multitenant tnfsd"
make -C "$SRC_DIR/src" clean || true
make -C "$SRC_DIR/src" OS=LINUX ENABLE_CHROOT=yes
install -o root -g root -m 0755 "$SRC_DIR/bin/tnfsd" /usr/local/bin/tnfsd-multitenant

log "Installing systemd services (existing NGINX is not modified)"
install -o root -g root -m 0644 "$APP_DIR/systemd/tnfs-authd.service" /etc/systemd/system/
install -o root -g root -m 0644 "$APP_DIR/systemd/tnfs-panel.service" /etc/systemd/system/
install -o root -g root -m 0644 "$APP_DIR/systemd/tnfsd-multitenant.service" /etc/systemd/system/

# The panel bind address is controlled by TNFS_PANEL_BIND in /etc/tnfs-panel.env.
# The default is 0.0.0.0:8088 so the panel can be reached directly from the LAN.
# This installer intentionally does not modify NGINX or any host firewall.

log "Initializing database"
(cd "$APP_DIR/web" && runuser -u tnfsweb -- env \
  TNFS_DB_PATH="$DB_DIR/tnfs.db" \
  TNFS_TENANT_ROOT="$TENANT_ROOT" \
  "$APP_DIR/venv/bin/python" -c 'from common import init_db; init_db()')

USER_COUNT="$(sqlite3 "$DB_DIR/tnfs.db" 'SELECT count(*) FROM users;' 2>/dev/null || echo 0)"
if [[ "$USER_COUNT" == "0" ]]; then
  ADMIN_PASSWORD="$(openssl rand -base64 24 | tr -d '/+=' | head -c 22)"
  (cd "$APP_DIR/web" && runuser -u tnfsweb -- env \
    TNFS_DB_PATH="$DB_DIR/tnfs.db" TNFS_TENANT_ROOT="$TENANT_ROOT" \
    "$APP_DIR/venv/bin/python" manage.py create-admin \
    --username "$ADMIN_USER" --email "$ADMIN_EMAIL" --password "$ADMIN_PASSWORD") \
    | tee /root/tnfs-initial-admin.txt
  {
    echo "Panel admin login: $ADMIN_USER"
    echo "Panel admin password: $ADMIN_PASSWORD"
  } | tee -a /root/tnfs-initial-admin.txt
  chmod 0600 /root/tnfs-initial-admin.txt
fi

chown -R tnfsweb:tnfs "$DB_DIR"
chown root:tnfs "$TENANT_ROOT"
chown tnfsweb:tnfs "$TENANT_ROOT/.control"
chmod 0770 "$TENANT_ROOT" "$TENANT_ROOT/.control"

log "Starting services"
systemctl daemon-reload
systemctl enable --now tnfs-authd.service
systemctl enable --now tnfs-panel.service
systemctl enable --now tnfsd-multitenant.service


log "Verifying installation"
systemctl is-active --quiet tnfs-authd.service
systemctl is-active --quiet tnfs-panel.service
systemctl is-active --quiet tnfsd-multitenant.service
curl -fsS http://127.0.0.1:8088/login >/dev/null
ss -lun | grep -q ':16384 '

IP="$(hostname -I | awk '{print $1}')"
echo
echo "============================================================"
echo " TNFS multitenant MVP installed"
echo "============================================================"
echo "Panel:      http://${IP:-SERVER_IP}:8088/"
echo "TNFS:       ${IP:-SERVER_IP}:16384 UDP/TCP"
echo "Admin data:    /root/tnfs-initial-admin.txt (created only on first install)"
echo
echo "NGINX was not modified. Example vhost:"
echo "  $APP_DIR/nginx/tnfs-panel.example.conf"
echo "You may place the panel behind your existing NGINX and HTTPS, then set TNFS_COOKIE_SECURE=1"
echo "in $ENV_FILE and restart tnfs-panel.service."

if [[ -e /etc/nginx/sites-enabled/tnfs-panel.conf || -e /etc/nginx/sites-available/tnfs-panel.conf ]]; then
  echo
  echo "WARNING: a legacy TNFS NGINX file already exists in /etc/nginx."
  echo "This installer did not change or remove it. Review it manually before reloading NGINX."
fi
