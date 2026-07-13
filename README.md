# TNFS Multitenant 0.2.1

A multi-user TNFS server based on `FujiNetWIFI/tnfsd`, with a web panel,
account registration and a separate directory for every user.

## Main features

- user registration and login,
- a separate UUID directory for every account,
- uploading, downloading, deleting and renaming files,
- creating subdirectories,
- a separate TNFS token independent of the web-panel password,
- a storage quota per account,
- read-only or read/write TNFS access,
- an administrator panel,
- Polish and English user interface,
- UDP and TCP support on port 16384,
- per-user session isolation in the modified `tnfsd`.

## Architecture

```text
Browser --> Flask/Gunicorn 0.0.0.0:8088
               ├── SQLite: /var/lib/tnfs-panel/tnfs.db
               └── files:  /srv/tnfs/tenants/<UUID>

FujiNet/TNFS --> UDP/TCP 16384
                    └── modified tnfsd in chroot /srv/tnfs/tenants
                            └── authorization through a local Unix socket
```

By default, the panel listens on all interfaces on port `8088`, so it can be
opened directly from the LAN. The address can be changed with:

```text
TNFS_PANEL_BIND=0.0.0.0:8088
```

in `/etc/tnfs-panel.env`.

The installer **does not install or modify NGINX** and **does not make any
changes to UFW or another host firewall**.

## New installation

```bash
tar -xzf tnfs-multitenant-0.2.1.tar.gz
cd tnfs-multitenant-0.2.1
sudo ADMIN_USER=admin ADMIN_EMAIL=admin@example.org bash install.sh
```

Initial administrator credentials:

```bash
sudo cat /root/tnfs-initial-admin.txt
```

Panel:

```text
http://SERVER_ADDRESS:8088/
```

TNFS:

```text
UDP 16384
TCP 16384
```

## Updating an existing 0.1.x or 0.2.0 installation

The database and user files do not need to be removed:

```bash
tar -xzf tnfs-multitenant-0.2.1.tar.gz
cd tnfs-multitenant-0.2.1
sudo bash update.sh
```

The update preserves:

```text
/var/lib/tnfs-panel/tnfs.db
/srv/tnfs/tenants
/etc/tnfs-panel.env
```

Application code in `/opt/tnfs-multitenant` is synchronized with the new
package. Old `_backup_ui_*` directories created by earlier manual patches are
not part of the release and may be removed during synchronization.

## Signing in to the panel

Open:

```text
http://SERVER_ADDRESS:8088/login
```

The initial administrator credentials are stored in:

```bash
sudo cat /root/tnfs-initial-admin.txt
```

The web-panel password and the TNFS token are two different values.

## Connecting to TNFS

For a client that supports separate login and password fields:

```text
host:       server address
port:       16384
login:      panel username
password:   generated TNFS token
mountpoint: /
```

For a client without separate login/password fields:

```text
/@LOGIN/TNFS_TOKEN
```

The token is displayed only after account creation or token regeneration. Only
its hash is stored in the database.

## Accounts and data

Account database:

```text
/var/lib/tnfs-panel/tnfs.db
```

User files:

```text
/srv/tnfs/tenants/<tenant_uuid>/
```

List accounts:

```bash
sqlite3 -header -column /var/lib/tnfs-panel/tnfs.db \
'SELECT id,username,email,tenant_uuid,quota_bytes/1024/1024 AS quota_mib,read_only,active,is_admin FROM users;'
```

Map accounts to directories:

```bash
sqlite3 -header -column /var/lib/tnfs-panel/tnfs.db \
"SELECT username, '/srv/tnfs/tenants/' || tenant_uuid AS directory FROM users;"
```

## Services and diagnostics

```bash
sudo systemctl status tnfs-authd tnfs-panel tnfsd-multitenant --no-pager
sudo journalctl -u tnfs-authd -f
sudo journalctl -u tnfs-panel -f
sudo journalctl -u tnfsd-multitenant -f
sudo ss -lntup | grep -E ':8088|:16384'
```

Panel test:

```bash
curl -I http://127.0.0.1:8088/login
```

A `HEAD` request may return `401`; a normal `GET` request should return the
page:

```bash
curl -sS -o /dev/null -w 'HTTP %{http_code}\n' http://127.0.0.1:8088/login
```

## NGINX and HTTPS

The installer leaves the existing NGINX configuration unchanged. An example
configuration is available at:

```text
nginx/tnfs-panel.example.conf
```

After publishing the panel over HTTPS, set:

```bash
sudo sed -i 's/^TNFS_COOKIE_SECURE=.*/TNFS_COOKIE_SECURE=1/' /etc/tnfs-panel.env
sudo systemctl restart tnfs-panel
```

## Backup

```bash
sudo systemctl stop tnfs-panel tnfs-authd tnfsd-multitenant
sudo tar -C / -czf /root/tnfs-backup-$(date +%F-%H%M).tar.gz \
  var/lib/tnfs-panel srv/tnfs/tenants etc/tnfs-panel.env
sudo systemctl start tnfs-authd tnfs-panel tnfsd-multitenant
```

## Security

TNFS does not encrypt traffic. A TNFS token must not be reused as a password
elsewhere. Use HTTPS before publishing the web panel outside a trusted network.

Isolation is provided by a UUID directory per account, assigning that directory
to a TNFS session, path validation and chroot. This is an MVP release without
an external security audit, e-mail verification, 2FA, password recovery,
payments or distributed storage.

## Upstream code

The default tested revision is:

```text
dd565c860e4ccd066e422ba98129d2b83c8c7b1b
```

To deliberately use another revision:

```bash
sudo TNFSD_REF=master bash install.sh
```

## Tests

```bash
./tests/run_tests.sh
```

## Uninstallation

```bash
sudo bash uninstall.sh
```

The application and services are removed, while the database, configuration and
user files remain on disk.

## HTML documentation

Open:

```text
docs/index.html
```

It contains the complete documentation in Polish and English.
