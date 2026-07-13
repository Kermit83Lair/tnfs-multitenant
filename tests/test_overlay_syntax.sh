#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp "$ROOT"/overlay/*.[ch] "$TMP/"
cat > "$TMP/tnfs.h" <<'H'
#ifndef TNFS_H
#define TNFS_H
#include <stdbool.h>
#include <stdint.h>
#include <time.h>
#include <netinet/in.h>
#define MAX_TNFSPATH 1024
#define MAX_FILEPATH 2048
typedef struct _session {
    char *root;
    bool tenant_read_only;
    uint64_t quota_bytes;
    uint64_t quota_used_bytes;
    time_t quota_last_scan;
    char tenant_username[65];
} Session;
#define TNFS_MKDIR 0x10
#define TNFS_RMDIR 0x11
#define TNFS_WRITEBLOCK 0x22
#define TNFS_UNLINKFILE 0x26
#define TNFS_CHMODFILE 0x27
#define TNFS_RENAMEFILE 0x28
#endif
H
cat > "$TMP/tnfs_file.h" <<'H'
#ifndef TNFS_FILE_H
#define TNFS_FILE_H
#define TNFS_O_RDONLY 0x0000
#define TNFS_O_WRONLY 0x0001
#define TNFS_O_RDWR   0x0002
#define TNFS_O_APPEND 0x0008
#define TNFS_O_CREAT  0x0100
#define TNFS_O_TRUNC  0x0200
#define TNFS_O_EXCL   0x0400
#endif
H
cat > "$TMP/directory.h" <<'H'
#ifndef DIRECTORY_H
#define DIRECTORY_H
#include <stddef.h>
#include "tnfs.h"
static inline void get_root(Session *s, char *buf, int n) {
    (void)s;
    if (n > 1) { buf[0] = '/'; buf[1] = '\0'; }
}
#endif
H
cat > "$TMP/log.h" <<'H'
#ifndef LOG_H
#define LOG_H
#define LOG(...) do { } while (0)
#endif
H
gcc -std=c11 -Wall -Wextra -Werror -I"$TMP" -fsyntax-only "$TMP/auth.c" "$TMP/tenant_auth.c"
echo "overlay syntax: OK"
