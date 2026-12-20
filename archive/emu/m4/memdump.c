/* memdump: print words of another process's address space (emulator debugging aid, read-only).
 * usage: memdump <pid> <addr> <nbytes>   prints "MEM <addr>: w w w w" (little-endian 32-bit words, 4 per line) */
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
int main(int argc, char **argv) {
    char path[64]; unsigned a, n, i; int fd; unsigned char buf[4096];
    if (argc < 4) return 2;
    snprintf(path, sizeof path, "/proc/%s/as", argv[1]);
    fd = open(path, O_RDONLY); if (fd < 0) { perror(path); return 1; }
    a = strtoul(argv[2], 0, 0); n = strtoul(argv[3], 0, 0);
    while (n) {
        unsigned c = n > sizeof buf ? sizeof buf : n; int r;
        if (lseek(fd, a, SEEK_SET) != (off_t)a) { printf("MEM %08x: lseek failed\n", a); return 1; }
        r = read(fd, buf, c); if (r <= 0) { printf("MEM %08x: read failed (%d)\n", a, r); return 1; }
        for (i = 0; i + 4 <= (unsigned)r; i += 4) {
            if (!(i & 15)) printf("%sMEM %08x:", i ? "\n" : "", a + i);
            printf(" %08x", *(unsigned *)(buf + i));
        }
        printf("\n"); a += r; n -= r;
    }
    printf("MEMDUMP-END\n"); return 0;
}
