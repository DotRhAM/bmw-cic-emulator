/* memscan: find 32-bit values in another process's address space (read-only emulator debugging aid).
 * usage: memscan <pid> <start> <len> <val> [val...]   prints "SCAN <val> @ <addr>" */
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
int main(int argc, char **argv) {
    char path[64]; unsigned a, n, i, vals[16], nv = 0, k; int fd; static unsigned char buf[65536];
    if (argc < 5) return 2;
    snprintf(path, sizeof path, "/proc/%s/as", argv[1]);
    fd = open(path, O_RDONLY); if (fd < 0) { perror(path); return 1; }
    a = strtoul(argv[2], 0, 0); n = strtoul(argv[3], 0, 0);
    for (k = 4; k < (unsigned)argc && nv < 16; k++) vals[nv++] = strtoul(argv[k], 0, 0);
    while (n) {
        unsigned c = n > sizeof buf ? sizeof buf : n; int r;
        if (lseek(fd, a, SEEK_SET) != (off_t)a) break;
        r = read(fd, buf, c); if (r <= 0) break;
        for (i = 0; i + 4 <= (unsigned)r; i += 4) for (k = 0; k < nv; k++) if (*(unsigned *)(buf + i) == vals[k]) printf("SCAN %08x @ %08x\n", vals[k], a + i);
        a += r; n -= r;
    }
    printf("SCAN-END\n"); return 0;
}
