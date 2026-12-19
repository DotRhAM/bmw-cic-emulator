/* emu/aa/hpbench.c -- EMULATOR ONLY: raw throughput of a cic-hostpipe device (emu/patches/0024) whose chardev is an
 * echo server on the host (emu/aa/hpecho.py).   usage: hpbench [phys_hex] [MiB]
 * 1) tx-only: MiB (<= 3) sent, the echo accumulates in the 4 MiB host FIFO, then drained (rx-only)
 * 2) round trip: 64 KiB out, 64 KiB back, MiB times 16 rounds, data verified. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <sys/mman.h>

#define WIN 0x10000
#define R(o) (*(volatile uint32_t *)(hp + (o)))
static volatile unsigned char *hp;
static double now(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec / 1e9; }
static void nap(void) { struct timespec ts = { 0, 1000000L }; nanosleep(&ts, 0); }
static unsigned char pat[WIN], got[WIN];

static int tx(int n) { uint32_t b = R(0x24); memcpy((void *)(hp + WIN), pat, n); R(0x10) = n; return (int)(R(0x24) - b); }
static int rx(unsigned char *d, int n, double tmo)
{
    double end = now() + tmo; int have = 0;
    while (have < n) {
        if (R(0x0c)) { uint32_t k; R(0x14) = n - have; k = R(0x18); memcpy(d + have, (const void *)(hp + 2 * WIN), k); have += k; }
        else if (now() > end) break; else nap();
    }
    return have;
}

int main(int argc, char **argv)
{
    unsigned long phys = argc > 1 ? strtoul(argv[1], 0, 16) : 0x06100000;
    int mib = argc > 2 ? atoi(argv[2]) : 2, i, n, bad = 0;
    double t0, t1;
    void *m = mmap_device_memory(0, 0x30000, PROT_READ | PROT_WRITE | PROT_NOCACHE, 0, phys);
    if (m == MAP_FAILED) { printf("HPBENCH mmap failed\n"); return 1; }
    hp = m;
    printf("HPBENCH magic=0x%08x status=0x%x gen=%u\n", (unsigned)R(0), (unsigned)R(8), (unsigned)R(0x20));
    if (R(0) != 0x50495048 || !(R(8) & 1)) { printf("HPBENCH no device or not connected\n"); return 1; }
    for (i = 0; i < WIN; ++i) pat[i] = (unsigned char)(i * 7 + 3);
    R(0x1c) = 2;
    if (mib > 3) mib = 3;
    n = mib * 16;
    t0 = now();
    for (i = 0; i < n; ++i) if (tx(WIN) != WIN) { printf("HPBENCH tx fail\n"); return 1; }
    t1 = now();
    printf("HPBENCH tx-only %d KiB %.3f s = %.2f MB/s\n", n * 64, t1 - t0, n * 65536.0 / (t1 - t0) / 1e6);
    t0 = now();
    for (i = 0; i < n; ++i) if (rx(got, WIN, 5.0) != WIN) { printf("HPBENCH rx short\n"); return 1; }
    t1 = now();
    printf("HPBENCH rx-only %d KiB %.3f s = %.2f MB/s\n", n * 64, t1 - t0, n * 65536.0 / (t1 - t0) / 1e6);
    n = mib * 16;
    t0 = now();
    for (i = 0; i < n; ++i) {
        if (tx(WIN) != WIN) { printf("HPBENCH tx fail\n"); return 1; }
        if (rx(got, WIN, 5.0) != WIN) { printf("HPBENCH rt short\n"); return 1; }
        if (memcmp(got, pat, WIN)) ++bad;
    }
    t1 = now();
    printf("HPBENCH roundtrip %d x 64 KiB %.3f s = %.2f MB/s each way, %d bad\n", n, t1 - t0, n * 65536.0 / (t1 - t0) / 1e6, bad);
    t0 = now();
    for (i = 0; i < 200; ++i) { tx(16); rx(got, 16, 5.0); }
    t1 = now();
    printf("HPBENCH latency 16 B round trip %.2f ms\n", (t1 - t0) / 200 * 1000);
    return 0;
}
