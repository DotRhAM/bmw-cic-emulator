/* hudread.c -- READ-ONLY: finds BMW navigation's HUD renderer object (CPRgsHUDRenderer) in the memory of CicHighEceUsaSecond
 * and prints it as hex words on stdout.
 *   hudread PID
 * /proc/PID/as is opened O_RDONLY and that is the only file opened; nothing is written but stdout, no message goes to any other
 * process.  The program is recognised by its own code bytes first (a wrong PID prints "not the navigation program").
 * Only private anonymous RAM is searched (DCMD_PROC_MAPINFO; MAP_PHYS is skipped: reading device registers can have effects), at
 * priority 5 (the HMI has 11), 16 KB at a time with a pause after each 128 KB, at most MAX_MS and MAX_KB.
 * Object and offsets: 3684 bytes, the size its factory allocates (0x0805a478); field meanings as in m-zeb's hud_arrow.h
 * (wdijahah/bmw-cic-mmi PR 36); the vtable addresses were checked in this car's CicHighEceUsaSecond (B1107-501-1123S). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
#include <sched.h>
#include <devctl.h>
#include <sys/mman.h>
#include <sys/procfs.h>

enum { OBJ = 3684, BLOCK = 16384, MAX_MAPS = 4096, MAX_MS = 90000, MAX_KB = 131072 };
#define CODE_AT 0x089cda2cUL
static const unsigned char code[8] = {0x86, 0x2f, 0x53, 0x68, 0x96, 0x2f, 0x63, 0x69};
#define VPTR0  0x09ad6238UL     /* at +0 */
#define VPTR24 0x09ad63ecUL     /* at +24 */
#define VPTR76 0x09ad6418UL     /* at +76 */
#define DRAWER 0x09feb9a8UL     /* CPHUDRGSDrawer, a static object: +556 the middle, +616 the drawing size */

static int fd;
static int peek(unsigned long at, void *to, int n) { return lseek(fd, (off_t)at, SEEK_SET) == (off_t)at ? read(fd, to, n) : -1; }
static unsigned long word(const unsigned char *p) { return p[0] | p[1] << 8 | (unsigned long)p[2] << 16 | (unsigned long)p[3] << 24; }
static long ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000L + t.tv_nsec / 1000000L; }
static void dump(const char *name, unsigned long at, int n) {
    static unsigned char b[OBJ]; int i, got = peek(at, b, n);
    printf("%s at=%08lx len=%d got=%d\n", name, at, n, got);
    if (got != n) return;
    for (i = 0; i + 4 <= n; i += 4) printf("%s%08lx%s", i % 32 ? " " : "", word(b + i), i % 32 == 28 || i + 8 > n ? "\n" : "");
}
int main(int argc, char **argv) {
    static procfs_mapinfo map[MAX_MAPS]; static unsigned char b[BLOCK], o[OBJ];
    struct sched_param sp; char path[32]; unsigned char c[8], *e = (unsigned char *)argv[1];
    int n = 0, i, rc, found = 0; long kb = 0, t0 = ms(), since = 0; unsigned long dev;
    if (argc != 2 || !*e || strlen(argv[1]) > 9 || strspn(argv[1], "0123456789") != strlen(argv[1])) { fprintf(stderr, "usage: hudread PID\n"); return 2; }
    sp.sched_priority = 5;
    if (sched_setparam(0, &sp) == -1) { printf("priority not lowered errno=%d\n", errno); return 1; }
    snprintf(path, sizeof path, "/proc/%s/as", argv[1]);
    if ((fd = open(path, O_RDONLY)) == -1) { printf("open failed errno=%d\n", errno); return 1; }
    if (peek(CODE_AT, c, 8) != 8 || memcmp(c, code, 8)) { puts("not the navigation program"); return 1; }
    if ((rc = devctl(fd, DCMD_PROC_MAPINFO, map, sizeof map, &n)) != 0) { printf("mapinfo failed rc=%d\n", rc); return 1; }
    printf("maps=%d\n", n);
    if (n > MAX_MAPS) { puts("map list cut"); n = MAX_MAPS; }
    for (i = 0; i < n && !found; i++) {
        unsigned long at = (unsigned long)map[i].vaddr, end = at + (unsigned long)map[i].size;
        if (map[i].flags & MAP_PHYS || !(map[i].flags & MAP_ANON) || (map[i].flags & MAP_TYPE) != MAP_PRIVATE) continue;
        while (at < end && !found) {
            int want = end - at < BLOCK ? (int)(end - at) : BLOCK, got = peek(at, b, want), k;
            if (got < 4) { at += 4096; continue; }
            for (k = 0; k + 4 <= got; k += 4)
                if (word(b + k) == VPTR0 && peek(at + k, o, OBJ) == OBJ && word(o) == VPTR0 && word(o + 24) == VPTR24 && word(o + 76) == VPTR76) {
                    found = 1; printf("found ms=%ld kb=%ld\n", ms() - t0, kb); dump("renderer", at + k, OBJ); break;
                }
            at += got & ~3; kb += got >> 10; since += got >> 10;
            if (since >= 128) { struct timespec ts = {0, 5000000}; since = 0; nanosleep(&ts, 0); }
            if (ms() - t0 > MAX_MS || kb > MAX_KB) { printf("stopped at the limit ms=%ld kb=%ld\n", ms() - t0, kb); return 1; }
        }
    }
    if (!found) printf("renderer not found ms=%ld kb=%ld\n", ms() - t0, kb);
    dump("drawer", DRAWER + 556, 72);
    if (found && (dev = word(o + 2824)) != 0) {               /* the terminal's SetVisibility function and its connection */
        dump("visible", dev + 1932, 176);
        if (peek(dev + 1932 + 172, c, 4) == 4 && word(c)) dump("connection", word(c), 88);
    }
    puts("end"); close(fd); return found ? 0 : 1;
}
