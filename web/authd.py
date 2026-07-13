from __future__ import annotations

import os
import socketserver
from pathlib import Path

from common import db, hash_secret, init_db, tenant_dir, verify_secret

DUMMY_TOKEN_HASH = hash_secret("invalid-token-for-constant-work")

SOCKET_PATH = Path(os.environ.get(
    "TNFS_AUTH_SOCKET_HOST", "/srv/tnfs/tenants/.control/auth.sock"
))


class AuthHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        try:
            raw = self.rfile.readline(2048)
            line = raw.decode("utf-8", "strict").rstrip("\r\n")
        except UnicodeDecodeError:
            self.wfile.write(b"ERR\tBAD_REQUEST\n")
            return
        parts = line.split("\t")
        if len(parts) != 4 or parts[0] != "AUTH":
            self.wfile.write(b"ERR\tBAD_REQUEST\n")
            return
        _, username, token, source_ip = parts
        if not username or not token or len(username) > 64 or len(token) > 256:
            self.wfile.write(b"ERR\tDENIED\n")
            return

        with db() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE username=? AND active=1", (username,)
            ).fetchone()

        stored_hash = user["tnfs_token_hash"] if user is not None else DUMMY_TOKEN_HASH
        if not verify_secret(stored_hash, token) or user is None:
            self.wfile.write(b"ERR\tDENIED\n")
            return

        directory = tenant_dir(user["tenant_uuid"])
        directory.mkdir(mode=0o770, parents=True, exist_ok=True)
        root_inside_chroot = f"/{user['tenant_uuid']}"
        response = (
            f"OK\t{root_inside_chroot}\t{1 if user['read_only'] else 0}"
            f"\t{int(user['quota_bytes'])}\n"
        )
        self.wfile.write(response.encode("utf-8"))


class AuthServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    init_db()
    SOCKET_PATH.parent.mkdir(mode=0o770, parents=True, exist_ok=True)
    SOCKET_PATH.unlink(missing_ok=True)
    with AuthServer(str(SOCKET_PATH), AuthHandler) as server:
        os.chmod(SOCKET_PATH, 0o660)
        server.serve_forever(poll_interval=0.5)


if __name__ == "__main__":
    main()
