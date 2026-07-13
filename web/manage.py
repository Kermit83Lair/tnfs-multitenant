#!/usr/bin/env python3
from __future__ import annotations

import argparse
import getpass
import shutil
import sqlite3
import uuid

from common import DEFAULT_QUOTA, db, hash_secret, init_db, make_token, tenant_dir, utcnow


def create_admin(username: str, email: str, password: str) -> None:
    token = make_token()
    tenant_uuid = str(uuid.uuid4())
    root = tenant_dir(tenant_uuid)
    root.mkdir(mode=0o770, parents=True, exist_ok=False)
    try:
        with db() as conn:
            conn.execute(
                """INSERT INTO users
                   (username,email,password_hash,tnfs_token_hash,tenant_uuid,
                    quota_bytes,read_only,active,is_admin,created_at)
                   VALUES (?,?,?,?,?,?,1,1,1,?)""",
                (username, email, hash_secret(password), hash_secret(token),
                 tenant_uuid, DEFAULT_QUOTA, utcnow()),
            )
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    print(f"Administrator created: {username}")
    print(f"Initial TNFS token: {token}")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-admin")
    create.add_argument("--username", default="admin")
    create.add_argument("--email", required=True)
    create.add_argument("--password")
    args = parser.parse_args()
    init_db()
    if args.command == "create-admin":
        password = args.password or getpass.getpass("Admin password: ")
        if len(password) < 10:
            raise SystemExit("Password must have at least 10 characters")
        try:
            create_admin(args.username, args.email, password)
        except sqlite3.IntegrityError as exc:
            raise SystemExit(f"Admin already exists or values are duplicated: {exc}")


if __name__ == "__main__":
    main()
