#include <stddef.h>
#include "auth.h"
#include "tnfs_file.h"

static const int RW_CMDS[] = {
    TNFS_MKDIR,
    TNFS_RMDIR,
    TNFS_WRITEBLOCK,
    TNFS_UNLINKFILE,
    TNFS_CHMODFILE,
    TNFS_RENAMEFILE,
    -1,
};

static const int RW_FLAGS =
    TNFS_O_WRONLY | TNFS_O_APPEND |
    TNFS_O_CREAT | TNFS_O_TRUNC | TNFS_O_EXCL;

static bool global_read_only;

void auth_init(bool read_only)
{
    global_read_only = read_only;
}

bool is_cmd_allowed(const Session *session, uint8_t cmd)
{
    bool read_only = global_read_only ||
                     (session != NULL && session->tenant_read_only);
    int i;

    if (!read_only) {
        return true;
    }
    for (i = 0; RW_CMDS[i] != -1; i++) {
        if (RW_CMDS[i] == cmd) {
            return false;
        }
    }
    return true;
}

bool is_open_allowed(const Session *session, const char *filename, int flags)
{
    (void)filename;
    if (!global_read_only && (session == NULL || !session->tenant_read_only)) {
        return true;
    }
    return (flags & RW_FLAGS) == 0;
}
