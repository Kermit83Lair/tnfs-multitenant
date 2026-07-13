#ifndef _TENANT_AUTH_H
#define _TENANT_AUTH_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "tnfs.h"

#define TENANT_USERNAME_MAX 64

typedef struct tenant_auth_result {
    char root[MAX_TNFSPATH];
    char username[TENANT_USERNAME_MAX + 1];
    bool read_only;
    uint64_t quota_bytes;
} tenant_auth_result;

int tenant_authenticate(const char *username,
                        const char *token,
                        in_addr_t ipaddr,
                        tenant_auth_result *result);

bool tenant_quota_allows(Session *session, uint64_t requested_bytes);
uint64_t tenant_used_bytes(Session *session);
bool tenant_path_is_safe(Session *session, const char *path, bool allow_missing_leaf);

#endif
