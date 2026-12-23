/* cicprobe.c -- READ-ONLY helper for the installer and platform scripts (the unit has no stat/od/hexdump/date tools).
 * Every subcommand only reads: it opens files O_RDONLY, calls stat/statvfs/clock_gettime.  It never opens a device for
 * writing and never names /dev/fs*, /dev/eeprom, /dev/nvram, /dev/sysregs (CLAUDE.md H7): the coding is read from the COPY the
 * installer made in /tmp with the car's own cp.
 *   cicprobe size FILE          bytes (or -1)
 *   cicprobe free PATH          free bytes of the filesystem holding PATH
 *   cicprobe ro PATH            1 if that filesystem is mounted read-only, 0 if writable
 *   cicprobe byte FILE OFFSET   the byte at OFFSET (decimal)
 *   cicprobe remote_hmi FILE    REMOTE_HMI from a copy of Cod_Master/HMI: (byte 19 & 0x38) >> 3 (docs/research/emulator/plugin-notes/plugin-loop.md)
 *   cicprobe fnv FILE LEN       FNV-1a 64 (hex) of the first LEN bytes of FILE, or "short" if FILE has fewer bytes
 *   cicprobe asfnv PID VADDR LEN  FNV-1a 64 of LEN bytes at VADDR of process PID, read through /proc/PID/as opened O_RDONLY
 *                               (as out/p_mem did for CicHighEceUsaRoot, docs/research/CICROOT-LIVE.md): P1, running image vs carve
 *   cicprobe ms                 milliseconds since boot (CLOCK_MONOTONIC)
 *   cicprobe stamp              seconds since the epoch (the unit's clock, for names only)
 *   cicprobe apps               the platform's shared memory (/dev/shmem/cicapps, read with read() from an O_RDONLY open):
 *                               boot hook, supervisor, and one line per app slot (verify.sh, app.sh, the rehearsal) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include "cicapps.h"
static int byte_at(const char *f, long off) {
    unsigned char c; int fd = open(f, O_RDONLY);
    if (fd < 0) return -1;
    if (lseek(fd, off, SEEK_SET) != off || read(fd, &c, 1) != 1) { close(fd); return -1; }
    close(fd); return c;
}
static int fnv_of(const char *f, long long len, unsigned long off) {
    static unsigned char b[65536]; unsigned long long h = 0xcbf29ce484222325ULL; long long left = len; int fd = open(f, O_RDONLY);
    if (fd < 0) { puts("-1"); return 1; }
    if (off && lseek(fd, (off_t)off, SEEK_SET) != (off_t)off) { close(fd); puts("seek"); return 1; }
    while (left > 0) {
        ssize_t n = read(fd, b, left < (long long)sizeof b ? (size_t)left : sizeof b), i;
        if (n <= 0) { close(fd); puts("short"); return 1; }
        for (i = 0; i < n; i++) { h ^= b[i]; h *= 0x100000001b3ULL; }
        left -= n;
    }
    close(fd); printf("%016llx\n", h); return 0;
}
static void str(const char *k, const char *v, int max) {   /* k="v" with a bounded copy (the shm is written by others) */
    char b[64]; int i;
    for (i = 0; i < max && i < (int)sizeof b - 1 && v[i]; i++) b[i] = v[i] >= 32 && v[i] < 127 && v[i] != '"' ? v[i] : '?';
    b[i] = 0; printf(" %s=\"%s\"", k, b);
}
static int apps(void) {
    static CicAppsShm s; int fd = open("/dev/shmem" CICAPPS_SHM, O_RDONLY), n, i, k;
    if (fd < 0) { puts("platform none (no shared memory: the shim has not run this boot)"); return 1; }
    n = read(fd, &s, sizeof s); close(fd);
    if (n != (int)sizeof s || !CICAPPS_VALID(&s)) { printf("platform invalid (%d bytes, magic 0x%x version %u)\n", n, s.magic, s.version); return 1; }
    printf("platform boot=%u launcher=%u sup=%u sup_beat=%u apps_gen=%u active=%d\n", s.n_boot, s.boot_pid, s.sup_pid, s.sup_beat, s.apps_gen,
           s.active == CICAPPS_NONE ? -1 : (int)s.active);
    for (i = 0; i < CICAPPS_MAX; i++) {
        CicApp *a = &s.app[i];
        if (!a->present) { printf("slot %d free\n", i); continue; }
        printf("slot %d", i); str("name", a->name, CICAPPS_NAME); str("title", a->title, CICAPPS_TITLE);
        printf(" state=%u pid=%u opens=%u/%u focus=%u keys=%u leaves=%u beat=%u want=%u screen_owned=%u", a->app_state, a->app_pid,
               a->opens_seen, a->n_opens, a->focus, a->n_keys, a->n_leaves, a->app_beat, a->app_want, a->screen_owned);
        str("status", a->status, CICAPPS_STATUS); printf(" hmi=%u voice=%u calls=%u conn=%x/%x", a->hmi_want, a->voice_n, a->calls_n, a->conn_want, a->conn_have);
        if (a->set.version == APPSET_VERSION) {
            printf(" settings=%u", a->set.n);
            for (k = 0; k < (int)a->set.n && k < APPSET_MAX; k++) { printf("%s", k ? "," : " cur="); printf("%u", a->set.s[k].cur); }
            printf(" err=%u", a->set.err);
        } else printf(" settings=none");
        putchar('\n');
    }
    return 0;
}
int main(int argc, char **argv) {
    struct stat st; struct statvfs vf; struct timespec t;
    if (argc >= 3 && !strcmp(argv[1], "size")) { printf("%lld\n", stat(argv[2], &st) ? -1LL : (long long)st.st_size); return 0; }
    if (argc >= 3 && !strcmp(argv[1], "free")) { if (statvfs(argv[2], &vf)) { puts("-1"); return 1; } printf("%llu\n", (unsigned long long)vf.f_bavail * vf.f_frsize); return 0; }
    if (argc >= 3 && !strcmp(argv[1], "ro")) { if (statvfs(argv[2], &vf)) { puts("-1"); return 1; } printf("%d\n", (vf.f_flag & ST_RDONLY) ? 1 : 0); return 0; }
    if (argc >= 4 && !strcmp(argv[1], "byte")) { printf("%d\n", byte_at(argv[2], atol(argv[3]))); return 0; }
    if (argc >= 3 && !strcmp(argv[1], "remote_hmi")) {
        int b = byte_at(argv[2], 19);
        if (b < 0) { puts("-1 unreadable"); return 1; }
        b = (b & 0x38) >> 3;
        printf("%d %s\n", b, b == 0 ? "nicht_aktiv" : b == 1 ? "aktiv" : b == 2 ? "restricted" : "other");
        return 0;
    }
    if (argc >= 4 && !strcmp(argv[1], "fnv")) return fnv_of(argv[2], atoll(argv[3]), 0);
    if (argc >= 5 && !strcmp(argv[1], "asfnv")) {
        char path[64]; snprintf(path, sizeof path, "/proc/%d/as", atoi(argv[2]));
        return fnv_of(path, atoll(argv[4]), strtoul(argv[3], 0, 0));
    }
    if (argc >= 2 && !strcmp(argv[1], "ms")) { clock_gettime(CLOCK_MONOTONIC, &t); printf("%ld\n", (long)(t.tv_sec * 1000L + t.tv_nsec / 1000000L)); return 0; }
    if (argc >= 2 && !strcmp(argv[1], "stamp")) { printf("%ld\n", (long)time(0)); return 0; }
    if (argc >= 2 && !strcmp(argv[1], "apps")) return apps();
    fprintf(stderr, "usage: cicprobe size|free|ro|byte|remote_hmi|fnv|asfnv|ms|stamp|apps ...\n");
    return 2;
}
