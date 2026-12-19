/* walklist: follow a singly linked list in another process (read-only emulator debugging aid).
 * usage: walklist <pid> <headaddr> <nextoff> <nbytes> [max]   head = *(u32*)headaddr; prints each node's first nbytes as words */
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
int main(int argc, char **argv) {
    char path[64]; unsigned a, nx, nb, max = 400, cnt = 0, i; int fd; unsigned w[64];
    if (argc < 5) return 2;
    snprintf(path, sizeof path, "/proc/%s/as", argv[1]);
    fd = open(path, O_RDONLY); if (fd < 0) { perror(path); return 1; }
    nx = strtoul(argv[3], 0, 0); nb = strtoul(argv[4], 0, 0); if (nb > 256) nb = 256; if (argc > 5) max = strtoul(argv[5], 0, 0);
    a = strtoul(argv[2], 0, 0);
    if (lseek(fd, a, SEEK_SET) != (off_t)a || read(fd, &a, 4) != 4) { printf("WL head read failed\n"); return 1; }
    while (a && cnt < max) {
        if (lseek(fd, a, SEEK_SET) != (off_t)a || read(fd, w, nb) != (int)nb) { printf("WL %08x: read failed\n", a); break; }
        printf("WL %08x:", a); for (i = 0; i < nb / 4; i++) printf(" %08x", w[i]); printf("\n");
        a = *(unsigned *)((char *)w + nx); cnt++;
    }
    printf("WALKLIST-END %u nodes\n", cnt); return 0;
}
