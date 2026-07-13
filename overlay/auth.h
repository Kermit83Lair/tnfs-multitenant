#ifndef _TNFS_AUTH_H
#define _TNFS_AUTH_H

#include <stdbool.h>
#include <stdint.h>
#include "tnfs.h"

void auth_init(bool read_only);
bool is_cmd_allowed(const Session *session, uint8_t cmd);
bool is_open_allowed(const Session *session, const char *filename, int flags);

#endif
