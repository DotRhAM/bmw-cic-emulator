/* hdshot: a copy of the picture Android Auto shows in HD mode (1280x480 ARGB1555), written to the file given.  It only reads: the addresses
 * from /dev/shmem/aap.l1, the current buffer from /cicaa_hd, the picture from graphics memory (mapped read-only). */
#include <stdio.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/mman.h>
#define N (1280 * 480 * 2)
static unsigned char row[2560];
int main(int c, char **v)
{
    unsigned n, stride, a[3]; int fd, i; volatile unsigned *st, *p; FILE *f = fopen("/dev/shmem/aap.l1", "r");
    if (c < 2 || !f || fscanf(f, "AAL1 %u %x %x %x %x", &n, &stride, a, a + 1, a + 2) != 5 || stride != 2560) { printf("no HD buffers\n"); return 1; }
    fclose(f);
    if ((fd = shm_open("/cicaa_hd", O_RDONLY, 0)) < 0) { printf("no HD status\n"); return 1; }
    st = mmap(0, 4096, PROT_READ, MAP_SHARED, fd, 0); close(fd);
    if (st == MAP_FAILED || st[3] > 2) { printf("bad HD status\n"); return 1; }
    printf("seq %u buffer %u at %08x\n", st[2], st[3], a[st[3]]);
    p = mmap_device_memory(0, N, PROT_READ | PROT_NOCACHE, 0, a[st[3]]);
    if (p == MAP_FAILED) { perror("map"); return 1; }
    if ((fd = open(v[1], O_WRONLY | O_CREAT | O_TRUNC, 0600)) < 0) { perror(v[1]); return 1; }
    for (i = 0; i < 480; i++) {
        int k; for (k = 0; k < 640; k++) ((unsigned *)row)[k] = p[i * 640 + k];
        if (write(fd, row, sizeof row) != sizeof row) { perror("write"); return 1; }
    }
    close(fd); printf("seq now %u, done\n", st[2]); return 0;
}
