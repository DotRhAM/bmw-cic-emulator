/* emulator/guest/tools/mirror-rx/mirror-rx.c -- EMULATOR ONLY (QNX 6.3.2 SH4 guest): the guest end of the shadow-mode mirror (car/tools/mirror/notes/mirror.md).
 *
 * Reads newline-terminated lines from a QEMU cic-hostpipe device (emulator/qemu/patches/0024; host end = emulator/cic/features/mirror_bridge.py) and appends them
 * to the inject files of the emulator's fakes:
 *   M <fake-mtp inject command>   -> MTPFILE  (fake-mtp -i; e.g. 'mst 05 00 220 C 0000010100000100', 'rot 1', 'hex ...')
 *   C <hex>                       -> CH4FILE  as 'raw <hex>' (fake-ch4 -I; one car ch4 read() per line)
 *   S                             -> prints 'MIRROR-RX lines=.. m=.. c=.. bad=..' on stdout
 * It never transmits: the TX side of the pipe is not touched (nothing goes back toward the host, let alone the car).
 * Each line is appended with ONE write() on an O_APPEND descriptor, so the readers never see half a line.
 *
 * usage: mirror-rx [-a phys_hex] [-m MTPFILE] [-c CH4FILE]     defaults 0x06400000 /dev/shmem/inj /dev/shmem/ch4inj
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <sys/mman.h>

#define HP_SIZE 0x30000
#define HP_WIN  0x10000
#define R(o) (*(volatile uint32_t *)(hp + (o)))
enum { MAGIC = 0x00, STATUS = 0x08, RX_AVAIL = 0x0c, RX_REQ = 0x14, RX_GOT = 0x18, GEN = 0x20 };

static volatile unsigned char *hp;
static unsigned long n_lines, n_m, n_c, n_bad;

static void nap_ms(int ms) { struct timespec ts; ts.tv_sec = 0; ts.tv_nsec = ms * 1000000L; nanosleep(&ts, 0); }

static void put(const char *path, const char *pre, const char *s, size_t n)
{
    static char out[16384];
    size_t k = strlen(pre);
    int fd;
    if (k + n + 1 > sizeof out) { n_bad++; return; }
    memcpy(out, pre, k); memcpy(out + k, s, n); out[k + n] = '\n';
    fd = open(path, O_WRONLY | O_CREAT | O_APPEND, 0666);
    if (fd < 0) { n_bad++; return; }
    if (write(fd, out, k + n + 1) != (ssize_t)(k + n + 1)) n_bad++;
    close(fd);
}

int main(int argc, char **argv)
{
    unsigned long phys = 0x06400000ul;
    const char *mtp = "/dev/shmem/inj", *ch4 = "/dev/shmem/ch4inj";
    static char line[16384];
    size_t ln = 0;
    int c;
    void *m;
    while ((c = getopt(argc, argv, "a:m:c:")) != -1) switch (c) {
        case 'a': phys = strtoul(optarg, 0, 16); break;
        case 'm': mtp = optarg; break;
        case 'c': ch4 = optarg; break;
        default: fprintf(stderr, "usage: mirror-rx [-a phys_hex] [-m MTPFILE] [-c CH4FILE]\n"); return 2;
    }
    m = mmap_device_memory(0, HP_SIZE, PROT_READ | PROT_WRITE | PROT_NOCACHE, 0, phys);
    if (m == MAP_FAILED) { printf("MIRROR-RX mmap 0x%lx failed\n", phys); return 1; }
    hp = m;
    if (R(MAGIC) != 0x50495048) { printf("MIRROR-RX no cic-hostpipe at 0x%lx (magic 0x%08x)\n", phys, (unsigned)R(MAGIC)); return 1; }
    printf("MIRROR-RX up phys=0x%lx status=0x%x gen=%u mtp=%s ch4=%s\n", phys, (unsigned)R(STATUS), (unsigned)R(GEN), mtp, ch4);
    fflush(stdout);
    for (;;) {
        uint32_t got, i;
        const unsigned char *w;
        if (!R(RX_AVAIL)) { nap_ms(2); continue; }
        R(RX_REQ) = HP_WIN;
        got = R(RX_GOT);
        w = (const unsigned char *)(hp + 2 * HP_WIN);
        for (i = 0; i < got; i++) {
            char ch = (char)w[i];
            if (ch == '\r') continue;
            if (ch != '\n') { if (ln < sizeof line - 1) line[ln++] = ch; else n_bad++; continue; }
            line[ln] = 0; n_lines++;
            if (ln > 2 && line[0] == 'M' && line[1] == ' ') { put(mtp, "", line + 2, ln - 2); n_m++; }
            else if (ln > 2 && line[0] == 'C' && line[1] == ' ') { put(ch4, "raw ", line + 2, ln - 2); n_c++; }
            else if (ln >= 1 && line[0] == 'S') { printf("MIRROR-RX lines=%lu m=%lu c=%lu bad=%lu\n", n_lines, n_m, n_c, n_bad); fflush(stdout); }
            else n_bad++;
            ln = 0;
        }
    }
}
