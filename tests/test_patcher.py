from __future__ import annotations

import tempfile
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from patch_upstream import patch_repo


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        src = repo / "src"
        write(src / "Makefile", "CHROOTFLAGS = -DENABLE_CHROOT\nCFLAGS=-Wall -DUNIX -DNEED_ERRTABLE\nOBJS=a.o auth.o traverse.o b.o\n")
        write(src / "tnfs.h", "typedef struct _session {\n\tchar *root;\t\t/* requested root dir */\n\tint cli_fd;\n} Session;\n")
        write(src / "session.c", '#include "tnfs.h"\nint tnfs_mount(Header *h,unsigned char*b,int z){return 0;}\n/* Unmount a filesystem */\nvoid x(void){}\n')
        write(
            src / "datagram.c",
            "if (!is_cmd_allowed(hdr.cmd))\n"
            "{\n"
            "    x();\n"
            "}\n"
            "void tnfs_decode(struct sockaddr_in *a, int cli_fd, int n, unsigned char *b)\n"
            "{\n"
            "    sess->last_contact = time(NULL);\n"
            "    sess->cli_fd = cli_fd;\n"
            "}\n"
            "else\n"
            "{\n"
            "    mount();\n"
            "}\n"
            "void tnfs_invalidsession(Header *hdr) {}\n",
        )
        write(src / "tnfs_file.c", '#include "auth.h"\nvoid a(){\n\tmode = *(buf + 2) + (*(buf + 3) * 256);\nif (!is_open_allowed(fnbuf, flags)){} }\nvoid tnfs_write(){\n\twritesz = tnfs16uint(buf + 1);\n\twritesz = write(fd, buf + 3, (size_t)writesz);\n}\nvoid tnfs_lseek(){}\nint tnfs_valid_filename(){\n\tnormalize_path(fullpath, fullpath, MAX_FILEPATH);\n\treturn 0;\n}\nint tnfs_make_mode(){}\n')
        write(
            src / "directory.c",
            '#include "match.h"\n'
            'int validate_path(Session *s, const char *path) { return 1; }\n'
            '/* normalize paths, remove multiple delimiters */\n'
            'void d(){\n'
            '\tif (!validate_path(s, normalized_path))\n'
            '\t\tstrcpy(normalized_path, root);\n'
            '\tif (!validate_path(s, normalized_path))\n'
            '\t\tstrcpy(normalized_path, root);\n'
            '\tif (!validate_path(s, s->dhandles[i].path))\n'
            '\t\tstrcpy(s->dhandles[i].path, root);\n'
            '\tif (!validate_path(s, s->dhandles[i].path))\n'
            '\t\tstrcpy(s->dhandles[i].path, root);\n'
            '\tmkdir(dirbuf, 0755);\n'
            '}\n',
        )
        patch_repo(repo, ROOT / "overlay")
        # The patcher is intentionally idempotent; rerunning install/update must
        # not duplicate fields, includes or policy checks.
        patch_repo(repo, ROOT / "overlay")
        makefile_text = (src / "Makefile").read_text()
        assert "tenant_auth.o" in makefile_text
        assert "CFLAGS=-Wall -DUNIX -DNEED_ERRTABLE $(CHROOTFLAGS)" in makefile_text
        assert makefile_text.count("$(CHROOTFLAGS)") == 1
        assert "tenant_read_only" in (src / "tnfs.h").read_text()
        assert "tenant_authenticate" in (src / "session.c").read_text()
        datagram_text = (src / "datagram.c").read_text()
        assert "Tenant command is read-only" in datagram_text
        assert "is_cmd_allowed(NULL, hdr.cmd)" in datagram_text
        assert "void tnfs_invalidsession" in datagram_text
        assert "tenant_quota_allows" in (src / "tnfs_file.c").read_text()
        assert "Shared-group creation mask" in (src / "tnfs_file.c").read_text()
        assert "tenant_path_is_safe" in (src / "directory.c").read_text()
        directory_text = (src / "directory.c").read_text()
        assert "mkdir(dirbuf, 0770)" in directory_text
        assert "strcpy(normalized_path, root)" not in directory_text
        assert "strcpy(s->dhandles[i].path, root)" not in directory_text
        assert directory_text.count("hdr->status = TNFS_EACCES") == 4
        print("patcher test: OK")


if __name__ == "__main__":
    main()
