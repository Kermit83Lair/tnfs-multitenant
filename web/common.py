from __future__ import annotations

import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from werkzeug.security import check_password_hash, generate_password_hash

DB_PATH = Path(os.environ.get("TNFS_DB_PATH", "/var/lib/tnfs-panel/tnfs.db"))
TENANT_ROOT = Path(os.environ.get("TNFS_TENANT_ROOT", "/srv/tnfs/tenants"))
DEFAULT_QUOTA = int(os.environ.get("TNFS_DEFAULT_QUOTA", str(1024**3)))

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    tnfs_token_hash TEXT NOT NULL,
    tenant_uuid TEXT NOT NULL UNIQUE,
    quota_bytes INTEGER NOT NULL DEFAULT 1073741824,
    read_only INTEGER NOT NULL DEFAULT 1,
    active INTEGER NOT NULL DEFAULT 1,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
INSERT OR IGNORE INTO settings(key, value) VALUES ('registration_open', '1');
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = connect_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    TENANT_ROOT.mkdir(parents=True, exist_ok=True)
    with connect_db() as conn:
        conn.executescript(SCHEMA)


def registration_open(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT value FROM settings WHERE key='registration_open'"
    ).fetchone()
    return row is None or row["value"] == "1"


def make_token() -> str:
    # About 192 bits of entropy, short enough to enter in FujiNet tooling.
    return secrets.token_urlsafe(24)


def hash_secret(value: str) -> str:
    return generate_password_hash(value, method="scrypt")


def verify_secret(stored_hash: str, value: str) -> bool:
    return check_password_hash(stored_hash, value)


def tenant_dir(tenant_uuid: str) -> Path:
    if not tenant_uuid or any(ch not in "0123456789abcdef-" for ch in tenant_uuid):
        raise ValueError("Invalid tenant UUID")
    root = TENANT_ROOT.resolve()
    path = (root / tenant_uuid).resolve(strict=False)
    if path.parent != root:
        raise ValueError("Invalid tenant path")
    return path


def safe_tenant_path(tenant_uuid: str, relative: str, *, must_exist: bool = False) -> Path:
    root = tenant_dir(tenant_uuid)
    root.mkdir(mode=0o770, parents=True, exist_ok=True)
    relative = relative.strip().lstrip("/")
    candidate = (root / relative).resolve(strict=must_exist)
    root_resolved = root.resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        raise ValueError("Path escapes tenant root")
    return candidate


def directory_size(root: Path) -> int:
    total = 0
    if not root.exists():
        return 0
    for base, dirs, files in os.walk(root, followlinks=False):
        base_path = Path(base)
        dirs[:] = [d for d in dirs if not (base_path / d).is_symlink()]
        for name in files:
            path = base_path / name
            try:
                if not path.is_symlink():
                    total += path.stat().st_size
            except FileNotFoundError:
                pass
    return total
