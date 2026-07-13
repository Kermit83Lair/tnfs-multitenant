#define _XOPEN_SOURCE 700
#define _POSIX_C_SOURCE 200809L

#include "tenant_auth.h"

#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <limits.h>
#include <netinet/in.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <time.h>
#include <sys/un.h>
#include <unistd.h>

#include "directory.h"
#include "log.h"

#define AUTH_SOCKET_DEFAULT "/.control/auth.sock"
#define AUTH_RESPONSE_MAX 768

static bool contains_protocol_delimiter(const char *value)
{
    return value == NULL || strchr(value, '\t') != NULL ||
           strchr(value, '\r') != NULL || strchr(value, '\n') != NULL;
}

static int connect_auth_socket(void)
{
    const char *socket_path = getenv("TNFS_AUTH_SOCKET");
    struct sockaddr_un addr;
    struct timeval timeout;
    int fd;

    if (socket_path == NULL || socket_path[0] == '\0') {
        socket_path = AUTH_SOCKET_DEFAULT;
    }
    if (strlen(socket_path) >= sizeof(addr.sun_path)) {
        errno = ENAMETOOLONG;
        return -1;
    }

    fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) {
        return -1;
    }

    timeout.tv_sec = 2;
    timeout.tv_usec = 0;
    (void)setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
    (void)setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout));

    memset(&addr, 0, sizeof(addr));
    addr.sun_family = AF_UNIX;
    strncpy(addr.sun_path, socket_path, sizeof(addr.sun_path) - 1);

    if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static ssize_t write_all(int fd, const char *buf, size_t len)
{
    size_t written = 0;
    while (written < len) {
        ssize_t n = write(fd, buf + written, len - written);
        if (n < 0) {
            if (errno == EINTR) {
                continue;
            }
            return -1;
        }
        if (n == 0) {
            errno = EPIPE;
            return -1;
        }
        written += (size_t)n;
    }
    return (ssize_t)written;
}

static ssize_t read_line(int fd, char *buf, size_t bufsz)
{
    size_t used = 0;
    if (bufsz == 0) {
        errno = EINVAL;
        return -1;
    }

    while (used + 1 < bufsz) {
        char ch;
        ssize_t n = read(fd, &ch, 1);
        if (n < 0) {
            if (errno == EINTR) {
                continue;
            }
            return -1;
        }
        if (n == 0 || ch == '\n') {
            break;
        }
        if (ch != '\r') {
            buf[used++] = ch;
        }
    }
    buf[used] = '\0';
    return (ssize_t)used;
}

static bool valid_tenant_root(const char *root)
{
    size_t len;
    if (root == NULL || root[0] != '/') {
        return false;
    }
    len = strlen(root);
    if (len < 2 || len >= MAX_TNFSPATH) {
        return false;
    }
    if (strstr(root, "..") != NULL || strchr(root, '\\') != NULL ||
        strchr(root, '\t') != NULL || strchr(root, '\r') != NULL ||
        strchr(root, '\n') != NULL) {
        return false;
    }
    return true;
}

int tenant_authenticate(const char *username,
                        const char *token,
                        in_addr_t ipaddr,
                        tenant_auth_result *result)
{
    char ip[INET_ADDRSTRLEN] = "unknown";
    char request[1024];
    char response[AUTH_RESPONSE_MAX];
    char *saveptr = NULL;
    char *status;
    char *root;
    char *read_only;
    char *quota;
    int fd;
    int request_len;

    if (result == NULL || username == NULL || token == NULL ||
        username[0] == '\0' || token[0] == '\0' ||
        strlen(username) > TENANT_USERNAME_MAX || strlen(token) > 256 ||
        contains_protocol_delimiter(username) || contains_protocol_delimiter(token)) {
        errno = EINVAL;
        return -1;
    }

    memset(result, 0, sizeof(*result));
    (void)inet_ntop(AF_INET, &ipaddr, ip, sizeof(ip));

    request_len = snprintf(request, sizeof(request), "AUTH\t%s\t%s\t%s\n",
                           username, token, ip);
    if (request_len < 0 || (size_t)request_len >= sizeof(request)) {
        errno = E2BIG;
        return -1;
    }

    fd = connect_auth_socket();
    if (fd < 0) {
        LOG("Tenant authentication socket unavailable: %s\n", strerror(errno));
        return -1;
    }

    if (write_all(fd, request, (size_t)request_len) < 0 ||
        read_line(fd, response, sizeof(response)) < 0) {
        LOG("Tenant authentication exchange failed: %s\n", strerror(errno));
        close(fd);
        return -1;
    }
    close(fd);

    status = strtok_r(response, "\t", &saveptr);
    if (status == NULL || strcmp(status, "OK") != 0) {
        errno = EACCES;
        return -1;
    }

    root = strtok_r(NULL, "\t", &saveptr);
    read_only = strtok_r(NULL, "\t", &saveptr);
    quota = strtok_r(NULL, "\t", &saveptr);
    if (!valid_tenant_root(root) || read_only == NULL || quota == NULL) {
        errno = EPROTO;
        return -1;
    }

    strncpy(result->root, root, sizeof(result->root) - 1);
    strncpy(result->username, username, sizeof(result->username) - 1);
    result->read_only = strcmp(read_only, "1") == 0;

    errno = 0;
    result->quota_bytes = strtoull(quota, NULL, 10);
    if (errno != 0) {
        return -1;
    }
    return 0;
}

static uint64_t directory_size_recursive(const char *path, unsigned depth)
{
    DIR *dir;
    struct dirent *entry;
    uint64_t total = 0;

    if (depth > 64) {
        return 0;
    }

    dir = opendir(path);
    if (dir == NULL) {
        return 0;
    }

    while ((entry = readdir(dir)) != NULL) {
        char child[MAX_FILEPATH];
        struct stat st;

        if (strcmp(entry->d_name, ".") == 0 || strcmp(entry->d_name, "..") == 0) {
            continue;
        }
        if (snprintf(child, sizeof(child), "%s/%s", path, entry->d_name) >=
            (int)sizeof(child)) {
            continue;
        }
        if (lstat(child, &st) != 0) {
            continue;
        }
        if (S_ISREG(st.st_mode)) {
            total += (uint64_t)st.st_size;
        } else if (S_ISDIR(st.st_mode)) {
            total += directory_size_recursive(child, depth + 1);
        }
    }

    closedir(dir);
    return total;
}

uint64_t tenant_used_bytes(Session *session)
{
    char root_path[MAX_FILEPATH];
    if (session == NULL) {
        return 0;
    }
    get_root(session, root_path, sizeof(root_path));
    return directory_size_recursive(root_path, 0);
}

bool tenant_quota_allows(Session *session, uint64_t requested_bytes)
{
    time_t now;
    if (session == NULL || session->quota_bytes == 0) {
        return true;
    }

    /* A full tree walk for every small TNFS write packet is prohibitively
     * expensive. Refresh at most once per second and reserve each accepted
     * write in the cache. The next refresh corrects overwrites, truncation,
     * failed writes and deletions. */
    now = time(NULL);
    if (session->quota_last_scan == 0 || now != session->quota_last_scan) {
        session->quota_used_bytes = tenant_used_bytes(session);
        session->quota_last_scan = now;
    }
    if (session->quota_used_bytes >= session->quota_bytes ||
        requested_bytes > session->quota_bytes - session->quota_used_bytes) {
        return false;
    }
    session->quota_used_bytes += requested_bytes;
    return true;
}

static bool path_has_root_prefix(const char *root, const char *candidate)
{
    size_t root_len = strlen(root);
    if (strncmp(root, candidate, root_len) != 0) {
        return false;
    }
    return candidate[root_len] == '\0' || candidate[root_len] == '/';
}

bool tenant_path_is_safe(Session *session, const char *path, bool allow_missing_leaf)
{
    char tenant_root[MAX_FILEPATH];
    char resolved_root[PATH_MAX];
    char resolved_path[PATH_MAX];
    struct stat st;

    if (session == NULL || path == NULL) {
        return false;
    }

    get_root(session, tenant_root, sizeof(tenant_root));
    if (realpath(tenant_root, resolved_root) == NULL) {
        return false;
    }

    if (lstat(path, &st) == 0) {
        if (S_ISLNK(st.st_mode)) {
            return false;
        }
        if (realpath(path, resolved_path) == NULL) {
            return false;
        }
        return path_has_root_prefix(resolved_root, resolved_path);
    }

    if (!allow_missing_leaf || errno != ENOENT) {
        return false;
    }

    char parent[PATH_MAX];
    char *slash;
    if (strlen(path) >= sizeof(parent)) {
        return false;
    }
    strcpy(parent, path);
    slash = strrchr(parent, '/');
    if (slash == NULL) {
        return false;
    }
    if (slash == parent) {
        slash[1] = '\0';
    } else {
        *slash = '\0';
    }

    if (realpath(parent, resolved_path) == NULL) {
        return false;
    }
    return path_has_root_prefix(resolved_root, resolved_path);
}
