#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected exactly one match, found {count}")
    return text.replace(old, new, 1)


def replace_regex_once(
    text: str, pattern: str, replacement: str | callable, label: str,
    *, flags: int = 0,
) -> str:
    compiled = re.compile(pattern, flags)
    matches = list(compiled.finditer(text))
    if len(matches) != 1:
        raise RuntimeError(
            f"{label}: expected exactly one regex match, found {len(matches)}"
        )
    return compiled.sub(replacement, text, count=1)




def replace_regex_all(
    text: str, pattern: str, replacement: str | callable, label: str,
    *, min_matches: int = 1, flags: int = 0,
) -> str:
    compiled = re.compile(pattern, flags)
    matches = list(compiled.finditer(text))
    if len(matches) < min_matches:
        raise RuntimeError(
            f"{label}: expected at least {min_matches} regex match(es), "
            f"found {len(matches)}"
        )
    return compiled.sub(replacement, text)

def replace_regex_in_region_once(
    text: str, start: str, end: str, pattern: str, replacement: str | callable,
    label: str, *, flags: int = 0,
) -> str:
    i = text.find(start)
    if i < 0:
        raise RuntimeError(f"{label}: region start marker not found")
    j = text.find(end, i)
    if j < 0:
        raise RuntimeError(f"{label}: region end marker not found")
    region = text[i:j]
    region = replace_regex_once(region, pattern, replacement, label, flags=flags)
    return text[:i] + region + text[j:]


def replace_between(text: str, start: str, end: str, replacement: str, label: str) -> str:
    i = text.find(start)
    if i < 0:
        raise RuntimeError(f"{label}: start marker not found")
    j = text.find(end, i)
    if j < 0:
        raise RuntimeError(f"{label}: end marker not found")
    return text[:i] + replacement.rstrip() + "\n\n" + text[j:]


MOUNT_FUNCTION = r'''int tnfs_mount(Header *hdr, unsigned char *buf, int bufsz)
{
    int sindex;
    Session *s;
    unsigned char repbuf[4];
    uint16_t recycledSid = 0;
    unsigned char *end;
    char *mountpoint;
    char *username;
    char *password;
    char *nul;
    char compat_user[TENANT_USERNAME_MAX + 1];
    char compat_token[257];
    tenant_auth_result auth_result;

#ifdef DEBUG
    TNFSMSGLOG(hdr, "TNFS_MOUNT");
#endif

    repbuf[0] = PROTOVERSION_LSB;
    repbuf[1] = PROTOVERSION_MSB;
    repbuf[2] = TIMEOUT_LSB;
    repbuf[3] = TIMEOUT_MSB;

    /* Version (2 bytes), mountpoint, user and password must all be present
     * and NUL-terminated inside this datagram. */
    if (buf == NULL || bufsz < 5 || buf[bufsz - 1] != 0) {
        hdr->status = TNFS_EINVAL;
        hdr->sid = 0;
        tnfs_send(NULL, hdr, repbuf, 2);
        return -1;
    }

    end = buf + bufsz;
    mountpoint = (char *)buf + 2;
    nul = memchr(mountpoint, 0, (size_t)(end - (unsigned char *)mountpoint));
    if (nul == NULL || (unsigned char *)(nul + 1) >= end) {
        hdr->status = TNFS_EINVAL;
        hdr->sid = 0;
        tnfs_send(NULL, hdr, repbuf, 2);
        return -1;
    }

    username = nul + 1;
    nul = memchr(username, 0, (size_t)(end - (unsigned char *)username));
    if (nul == NULL || (unsigned char *)(nul + 1) >= end) {
        hdr->status = TNFS_EINVAL;
        hdr->sid = 0;
        tnfs_send(NULL, hdr, repbuf, 2);
        return -1;
    }

    password = nul + 1;
    nul = memchr(password, 0, (size_t)(end - (unsigned char *)password));
    if (nul == NULL) {
        hdr->status = TNFS_EINVAL;
        hdr->sid = 0;
        tnfs_send(NULL, hdr, repbuf, 2);
        return -1;
    }

    /* Compatibility mode for clients that do not expose TNFS user/password:
     * mountpoint /@USERNAME/TOKEN. TNFS is unencrypted, so this is not less
     * confidential than the native password field, but native fields are
     * preferred. */
    if (username[0] == 0 && strncmp(mountpoint, "/@", 2) == 0) {
        const char *separator = strchr(mountpoint + 2, '/');
        size_t user_len;
        if (separator == NULL) {
            hdr->status = TNFS_EACCES;
            hdr->sid = 0;
            tnfs_send(NULL, hdr, repbuf, 2);
            return 0;
        }
        user_len = (size_t)(separator - (mountpoint + 2));
        if (user_len == 0 || user_len > TENANT_USERNAME_MAX ||
            strlen(separator + 1) == 0 || strlen(separator + 1) > 256) {
            hdr->status = TNFS_EACCES;
            hdr->sid = 0;
            tnfs_send(NULL, hdr, repbuf, 2);
            return 0;
        }
        memcpy(compat_user, mountpoint + 2, user_len);
        compat_user[user_len] = 0;
        strlcpy(compat_token, separator + 1, sizeof(compat_token));
        username = compat_user;
        password = compat_token;
    }

    if (tenant_authenticate(username, password, hdr->ipaddr, &auth_result) != 0) {
        TNFSMSGLOG(hdr, "Tenant authentication failed for user '%s'", username);
        hdr->status = TNFS_EACCES;
        hdr->sid = 0;
        tnfs_send(NULL, hdr, repbuf, 2);
        return 0;
    }

    /* Only replace an existing session after successful authentication. */
    if ((s = tnfs_findsession_ipaddr(hdr->ipaddr, &sindex)) != NULL) {
        recycledSid = s->sid;
        TNFSMSGLOG(hdr, "Freeing existing session");
        tnfs_freesession(s, sindex);
    }

    s = tnfs_allocsession(&sindex, recycledSid);
    if (s == NULL) {
        hdr->status = TNFS_EUSERS;
        hdr->sid = 0;
        tnfs_send(NULL, hdr, repbuf, 2);
        return -1;
    }

    s->root = strdup(auth_result.root);
    if (s->root == NULL) {
        tnfs_freesession(s, sindex);
        hdr->status = TNFS_ENOMEM;
        hdr->sid = 0;
        tnfs_send(NULL, hdr, repbuf, 2);
        return -1;
    }

    s->tenant_read_only = auth_result.read_only;
    s->quota_bytes = auth_result.quota_bytes;
    strlcpy(s->tenant_username, auth_result.username,
            sizeof(s->tenant_username));
    s->last_contact = time(NULL);
    s->ipaddr = hdr->ipaddr;
    s->cli_fd = hdr->cli_fd;

    if (validate_dir(s, "") == 0) {
        hdr->status = TNFS_SUCCESS;
        hdr->sid = s->sid;
        tnfs_send(s, hdr, repbuf, 4);
        TNFSMSGLOG(hdr, "Tenant '%s' mounted root '%s', SID=%x, read_only=%d",
                   s->tenant_username, s->root, s->sid,
                   s->tenant_read_only ? 1 : 0);
#ifdef USAGELOG
        USGLOG(hdr, "Tenant session started: %s", s->tenant_username);
        s->lastpath[0] = 0;
#endif
    } else {
        hdr->status = TNFS_ENOENT;
        hdr->sid = 0;
        tnfs_send(s, hdr, repbuf, 2);
        tnfs_freesession(s, sindex);
    }
    return 0;
}'''

DECODE_FUNCTION = r'''void tnfs_decode(struct sockaddr_in *cliaddr, int cli_fd, int rxbytes,
                 unsigned char *rxbuf)
{
    Header hdr;
    Session *sess;
    int sindex;
    int datasz = rxbytes - TNFS_HEADERSZ;
    int cmdclass, cmdidx;
    unsigned char *databuf = rxbuf + TNFS_HEADERSZ;

    memset(&hdr, 0, sizeof(hdr));

    /* note: don't forget about byte alignment issues on some architectures */
    hdr.sid = tnfs16uint(rxbuf);
    hdr.seqno = *(rxbuf + 2);
    hdr.cmd = *(rxbuf + 3);
    hdr.ipaddr = cliaddr->sin_addr.s_addr;
    hdr.port = ntohs(cliaddr->sin_port);
    hdr.cli_fd = cli_fd;

#ifdef DEBUG
    TNFSMSGLOG(&hdr, "REQUEST cmd=0x%02x %s", hdr.cmd, get_cmd_name(hdr.cmd));
#endif

    /* Apply the process-wide read-only switch before a session exists. */
    if (!is_cmd_allowed(NULL, hdr.cmd)) {
        tnfs_notpermitted(&hdr);
        return;
    }

    /* MOUNT is the only command that does not require an established session. */
    if (hdr.cmd != TNFS_MOUNT) {
        sess = tnfs_findsession_sid(hdr.sid, &sindex);
        if (sess == NULL) {
            tnfs_invalidsession(&hdr);
            return;
        }
        if (sess->ipaddr != hdr.ipaddr) {
            TNFSMSGLOG(&hdr, "Session and IP do not match");
            return;
        }
        if (sess->cli_fd != 0 && sess->cli_fd != cli_fd) {
            TNFSMSGLOG(&hdr,
                       "Migrating session from fd %d to new TCP connection fd %d",
                       sess->cli_fd, cli_fd);
        }

        sess->last_contact = time(NULL);
        sess->cli_fd = cli_fd;

        /* Apply the authenticated tenant's read-only policy. */
        if (!is_cmd_allowed(sess, hdr.cmd)) {
            TNFSMSGLOG(&hdr, "Tenant command is read-only");
            hdr.status = TNFS_EROFS;
            tnfs_send(sess, &hdr, NULL, 0);
            return;
        }
    } else {
        tnfs_mount(&hdr, databuf, datasz);
        return;
    }

    if (hdr.seqno == sess->lastseqno) {
        tnfs_resend(sess, cliaddr, cli_fd);
        return;
    }

    cmdclass = hdr.cmd & 0xF0;
    cmdidx = hdr.cmd & 0x0F;
    switch (cmdclass) {
    case CLASS_SESSION:
        switch (cmdidx) {
        case TNFS_UMOUNT:
            tnfs_umount(&hdr, sess, sindex);
            break;
        default:
            tnfs_badcommand(&hdr, sess);
        }
        break;
    case CLASS_DIRECTORY:
        if (cmdidx < NUM_DIRCMDS)
            (*dircmd[cmdidx])(&hdr, sess, databuf, datasz);
        else
            tnfs_badcommand(&hdr, sess);
        break;
    case CLASS_FILE:
        if (cmdidx < NUM_FILECMDS)
            (*filecmd[cmdidx])(&hdr, sess, databuf, datasz);
        else
            tnfs_badcommand(&hdr, sess);
        break;
    case CLASS_DEVICE:
        if (cmdidx < NUM_DEVCMDS)
            (*devcmd[cmdidx])(&hdr, sess, databuf, datasz);
        else
            tnfs_badcommand(&hdr, sess);
        break;
    default:
        tnfs_badcommand(&hdr, sess);
    }
}'''


VALIDATE_PATH_FUNCTION = r'''int validate_path(Session *s, const char *path)
{
    return tenant_path_is_safe(s, path, false) ? 1 : 0;
}'''


def patch_repo(repo: Path, overlay: Path) -> None:
    src = repo / "src"
    required = [src / "session.c", src / "tnfs.h", src / "datagram.c",
                src / "tnfs_file.c", src / "directory.c", src / "Makefile"]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise RuntimeError("Missing upstream files: " + ", ".join(missing))

    for name in ("auth.c", "auth.h", "tenant_auth.c", "tenant_auth.h"):
        shutil.copy2(overlay / name, src / name)

    p = src / "Makefile"
    text = p.read_text()
    if "tenant_auth.o" not in text:
        text = replace_regex_once(
            text, r"auth\.o(?P<ws>[ \t]+)traverse\.o",
            lambda m: f"auth.o{m.group('ws')}tenant_auth.o{m.group('ws')}traverse.o",
            "Makefile object list",
        )

    # Upstream dd565c8 calculates CHROOTFLAGS=-DENABLE_CHROOT but does not
    # include CHROOTFLAGS in CFLAGS. Without this, the resulting binary is
    # compiled without -u/-g support and systemd exits immediately with an
    # unknown-option error. Make this patch idempotent.
    cflags_lines = re.findall(r"(?m)^CFLAGS=.*$", text)
    if len(cflags_lines) != 1:
        raise RuntimeError(
            f"Makefile CFLAGS: expected exactly one line, found {len(cflags_lines)}"
        )
    if "$(CHROOTFLAGS)" not in cflags_lines[0]:
        text = replace_regex_once(
            text,
            r"(?m)^(CFLAGS=.*)$",
            r"\1 $(CHROOTFLAGS)",
            "Makefile CHROOTFLAGS activation",
        )
    p.write_text(text)

    p = src / "tnfs.h"
    text = p.read_text()
    if "tenant_read_only" not in text:
        def add_session_fields(match: re.Match[str]) -> str:
            indent = match.group("indent")
            original = match.group(0).rstrip("\r\n")
            return (
                f"{original}\n"
                f"{indent}bool tenant_read_only; /* per-tenant write policy */\n"
                f"{indent}uint64_t quota_bytes; /* 0 means unlimited */\n"
                f"{indent}uint64_t quota_used_bytes; /* short-lived quota cache */\n"
                f"{indent}time_t quota_last_scan;\n"
                f"{indent}char tenant_username[65];"
            )

        text = replace_regex_once(
            text,
            r"(?m)^(?P<indent>[ \t]*)char[ \t]+\*root;[ \t]*/\*[ \t]*requested[ \t]+root[ \t]+dir[ \t]*\*/[ \t]*$",
            add_session_fields,
            "Session tenant fields",
        )
    p.write_text(text)

    p = src / "session.c"
    text = p.read_text()
    if '#include "tenant_auth.h"' not in text:
        text = replace_once(text, '#include "tnfs.h"',
                            '#include "tnfs.h"\n#include "tenant_auth.h"',
                            "session include")
    text = replace_between(text, "int tnfs_mount(", "/* Unmount a filesystem */",
                           MOUNT_FUNCTION, "tnfs_mount")
    p.write_text(text)

    p = src / "datagram.c"
    text = p.read_text()
    text = replace_between(
        text, "void tnfs_decode(", "void tnfs_invalidsession",
        DECODE_FUNCTION, "tnfs_decode",
    )
    p.write_text(text)

    p = src / "tnfs_file.c"
    text = p.read_text()
    if '#include "tenant_auth.h"' not in text:
        text = replace_once(text, '#include "auth.h"',
                            '#include "auth.h"\n#include "tenant_auth.h"',
                            "tnfs_file include")
    text = text.replace("is_open_allowed(fnbuf, flags)",
                        "is_open_allowed(s, fnbuf, flags)")
    # Web panel and tnfsd share the tnfs group. Files created through TNFS
    # therefore need group read/write while preserving executable bits only
    # when explicitly requested by the client.
    if "Shared-group creation mask" not in text:
        def add_shared_mode(match: re.Match[str]) -> str:
            indent = match.group("indent")
            return (
                f"{match.group(0).rstrip()}\n"
                f"{indent}/* Shared-group creation mask for web/TNFS interoperability. */\n"
                f"{indent}if ((flags & TNFS_O_ACCMODE) != TNFS_O_RDONLY) "
                f"mode = (mode & 0770) | 0660;"
            )

        text = replace_regex_once(
            text,
            r"(?m)^(?P<indent>[ \t]*)mode[ \t]*=[ \t]*\*\(buf[ \t]*\+[ \t]*2\)[ \t]*\+[ \t]*\(\*\(buf[ \t]*\+[ \t]*3\)[ \t]*\*[ \t]*256\);[ \t]*$",
            add_shared_mode,
            "shared group file mode",
        )
    write_region = text[text.find("void tnfs_write"):text.find("void tnfs_lseek")]
    if "tenant_quota_allows" not in write_region:
        def add_quota_check(match: re.Match[str]) -> str:
            indent = match.group("indent")
            return (
                f"{indent}writesz = tnfs16uint(buf + 1);\n"
                f"{indent}if (!tenant_quota_allows(s, (uint64_t)writesz)) {{\n"
                f"{indent}    hdr->status = TNFS_ENOSPC;\n"
                f"{indent}    tnfs_send(s, hdr, NULL, 0);\n"
                f"{indent}    return;\n"
                f"{indent}}}\n"
                f"{indent}writesz = write(fd, buf + 3, (size_t)writesz);"
            )

        text = replace_regex_in_region_once(
            text, "void tnfs_write(", "void tnfs_lseek(",
            r"(?m)^(?P<indent>[ \t]*)writesz[ \t]*=[ \t]*tnfs16uint\(buf[ \t]*\+[ \t]*1\);[ \t]*\r?\n(?P=indent)writesz[ \t]*=[ \t]*write\(fd,[ \t]*buf[ \t]*\+[ \t]*3,[ \t]*\(size_t\)writesz\);[ \t]*$",
            add_quota_check,
            "quota check",
        )

    if "tenant_path_is_safe(s, fullpath" not in text:
        def add_filename_boundary(match: re.Match[str]) -> str:
            indent = match.group("indent")
            return (
                f"{indent}normalize_path(fullpath, fullpath, MAX_FILEPATH);\n"
                f"{indent}if (!tenant_path_is_safe(s, fullpath, true)) {{\n"
                f"{indent}    return -1;\n"
                f"{indent}}}\n"
                f"{indent}return 0;"
            )

        text = replace_regex_in_region_once(
            text, "int tnfs_valid_filename(", "int tnfs_make_mode(",
            r"(?m)^(?P<indent>[ \t]*)normalize_path\(fullpath,[ \t]*fullpath,[ \t]*MAX_FILEPATH\);[ \t]*\r?\n(?P=indent)return[ \t]+0;[ \t]*$",
            add_filename_boundary,
            "filename tenant boundary",
        )
    p.write_text(text)

    p = src / "directory.c"
    text = p.read_text()
    if '#include "tenant_auth.h"' not in text:
        text = replace_once(text, '#include "match.h"',
                            '#include "match.h"\n#include "tenant_auth.h"',
                            "directory include")
    text = replace_between(text, "int validate_path(Session *s, const char *path)",
                           "/* normalize paths", VALIDATE_PATH_FUNCTION,
                           "validate_path")
    # Upstream historically fell back to the global TNFS root when a path
    # failed validation. In a multitenant server that would expose the list
    # of all tenant directories, so reject the request instead.
    if "strcpy(normalized_path, root)" in text:
        text = replace_regex_all(
            text,
            r"(?m)^(?P<if_indent>[ \t]*)if[ \t]*\([ \t]*!validate_path\(s,[ \t]*normalized_path\)[ \t]*\)[ \t]*\r?\n(?P<body_indent>[ \t]*)strcpy\(normalized_path,[ \t]*root\);[ \t]*$",
            lambda m: (
                f"{m.group('if_indent')}if (!validate_path(s, normalized_path)) {{\n"
                f"{m.group('body_indent')}hdr->status = TNFS_EACCES;\n"
                f"{m.group('body_indent')}tnfs_send(s, hdr, NULL, 0);\n"
                f"{m.group('body_indent')}return;\n"
                f"{m.group('if_indent')}}}"
            ),
            "directory normalized-path rejection",
        )
    if "strcpy(s->dhandles[i].path, root)" in text:
        text = replace_regex_all(
            text,
            r"(?m)^(?P<if_indent>[ \t]*)if[ \t]*\([ \t]*!validate_path\(s,[ \t]*s->dhandles\[i\]\.path\)[ \t]*\)[ \t]*\r?\n(?P<body_indent>[ \t]*)strcpy\(s->dhandles\[i\]\.path,[ \t]*root\);[ \t]*$",
            lambda m: (
                f"{m.group('if_indent')}if (!validate_path(s, s->dhandles[i].path)) {{\n"
                f"{m.group('body_indent')}hdr->status = TNFS_EACCES;\n"
                f"{m.group('body_indent')}tnfs_send(s, hdr, NULL, 0);\n"
                f"{m.group('body_indent')}return;\n"
                f"{m.group('if_indent')}}}"
            ),
            "directory handle-path rejection",
        )
    if "strcpy(normalized_path, root)" in text or "strcpy(s->dhandles[i].path, root)" in text:
        raise RuntimeError("directory tenant fallback was not fully removed")
    if not re.search(r"mkdir\(dirbuf,[ \t]*0770\)", text):
        text = replace_regex_all(
            text, r"mkdir\(dirbuf,[ \t]*0755\)",
            "mkdir(dirbuf, 0770)", "shared group directory mode",
        )
    p.write_text(text)

    print(f"Patched TNFS source in {repo}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("--overlay", type=Path,
                        default=Path(__file__).resolve().parent / "overlay")
    args = parser.parse_args()
    patch_repo(args.repo.resolve(), args.overlay.resolve())


if __name__ == "__main__":
    main()
