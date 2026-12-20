/* aa_pipe_qnx.c -- EMULATOR ONLY: aa_transport_t over the QEMU "cic-hostpipe" device (emulator/qemu/patches/0024).
 *
 * Linked into the emulator variant of libcicaa.so in place of the upstream entry points: upstream aa_usb_qnx.c is
 * compiled unchanged with -Daa_usb_open=aa_usbreal_open -Daa_usb_close=aa_usbreal_close, and this file provides
 * aa_usb_open/aa_usb_close. If AAP_DIR/transport.pipe exists the session goes through the host pipe
 * (whose QEMU side is a chardev, e.g. a TCP socket to the phone's Android Auto head unit server, port 5277);
 * otherwise the upstream USB path runs as before.
 *
 * Device (physical HP_PHYS, 0x30000 bytes): regs at 0, TX window at 0x10000, RX window at 0x20000 (64 KiB each).
 * The guest polls (no IRQ). Nothing here touches flash or any car device; it is not built for the car. */
#include "aap_paths.h"   /* AAP_DIR: the app directory (car/apps/aa/include/aap_paths.h) */
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
#include <stdint.h>
#include <sys/mman.h>
#include "aa_core.h"
#include "aa_usb.h"

int aa_usbreal_open(aa_log_fn lg, aa_status_fn st, int wait_s, aa_transport_t *t);
void aa_usbreal_close(void);

#define HP_PHYS   0x04A00000    /* area 1 below the NV windows (0x05000000/0x06000000 = the unit's flash, QEMU 0034) */
#define HP_SIZE   0x30000
#define HP_WIN    0x10000
#define R(o)      (*(volatile uint32_t *)(g_hp + (o)))
enum { MAGIC = 0x00, STATUS = 0x08, RX_AVAIL = 0x0c, TX_LEN = 0x10, RX_REQ = 0x14, RX_GOT = 0x18, CTRL = 0x1c, GEN = 0x20,
       TX_TOTAL = 0x24, RX_TOTAL = 0x28 };

static volatile unsigned char *g_hp;
static int g_pipe;                      /* 1 = this session uses the pipe */
static aa_log_fn LG;
static double g_t_open;
static unsigned long g_tx, g_rx, g_txcalls, g_rxcalls;

static double now(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + ts.tv_nsec / 1e9; }
static void nap_ms(int ms) { struct timespec ts; ts.tv_sec = 0; ts.tv_nsec = ms * 1000000L; nanosleep(&ts, 0); }

static int p_send(void *ctx, const unsigned char *b, int n)
{
    int done = 0;
    (void)ctx;
    while (done < n) {
        int k = n - done > HP_WIN ? HP_WIN : n - done;
        uint32_t before = R(TX_TOTAL);
        if (!(R(STATUS) & 1)) { if (LG) LG("PIPE send: disconnected"); return -1; }
        memcpy((void *)(g_hp + HP_WIN), b + done, (size_t)k);
        R(TX_LEN) = (uint32_t)k;
        if (R(TX_TOTAL) - before != (uint32_t)k) { if (LG) LG("PIPE send: host write failed"); return -1; }
        done += k;
    }
    g_tx += (unsigned long)n; ++g_txcalls;
    return n;
}

static int p_recv(void *ctx, unsigned char *b, int n, int timeout_ms)
{
    double end = now() + timeout_ms / 1000.0;
    (void)ctx;
    for (;;) {
        if (R(RX_AVAIL)) {
            uint32_t got;
            R(RX_REQ) = (uint32_t)(n > HP_WIN ? HP_WIN : n);
            got = R(RX_GOT);
            memcpy(b, (const void *)(g_hp + 2 * HP_WIN), got);
            g_rx += got; ++g_rxcalls;
            return (int)got;
        }
        if (!(R(STATUS) & 1)) { if (LG) LG("PIPE recv: disconnected"); return -1; }
        if (now() >= end) return 0;
        nap_ms(1);
    }
}

int aa_usb_open(aa_log_fn lg, aa_status_fn st, int wait_s, aa_transport_t *t)
{
    uint32_t gen0;
    double end;
    void *m;
    if (access(AAP_DIR "/transport.pipe", F_OK) != 0) { g_pipe = 0; return aa_usbreal_open(lg, st, wait_s, t); }
    g_pipe = 1; LG = lg;
    if (!g_hp) {
        m = mmap_device_memory(0, HP_SIZE, PROT_READ | PROT_WRITE | PROT_NOCACHE, 0, HP_PHYS);
        if (m == MAP_FAILED) { lg("PIPE mmap_device_memory 0x%x failed", HP_PHYS); return -1; }
        g_hp = m;
    }
    if (R(MAGIC) != 0x50495048) { lg("PIPE no cic-hostpipe device at 0x%x (magic 0x%08x)", HP_PHYS, (unsigned)R(MAGIC)); return -1; }
    st("Waiting for phone on host pipe...");
    /* fresh connection for this session: drop whatever QEMU connected at start-up, wait for the reconnect */
    gen0 = R(GEN);
    lg("PIPE device ok, status=0x%x gen=%u: reconnecting", (unsigned)R(STATUS), (unsigned)gen0);
    R(CTRL) = 1 | 2;
    end = now() + wait_s;
    while (!(R(GEN) != gen0 && (R(STATUS) & 1))) {
        if (now() >= end) { lg("PIPE no host connection after %d s (head unit server running? adb forward?)", wait_s); return -1; }
        nap_ms(20);
    }
    lg("PIPE connected gen=%u", (unsigned)R(GEN));
    g_tx = g_rx = g_txcalls = g_rxcalls = 0;
    g_t_open = now();
    t->ctx = 0; t->send = p_send; t->recv = p_recv;
    return 0;
}

void aa_usb_close(void)
{
    if (!g_pipe) { aa_usbreal_close(); return; }
    if (g_hp) {
        double dt = now() - g_t_open;
        if (LG) LG("PIPE close after %.1f s: tx %lu B in %lu sends, rx %lu B in %lu reads (%.1f kB/s rx avg)",
                   dt, g_tx, g_txcalls, g_rx, g_rxcalls, dt > 0 ? g_rx / dt / 1000.0 : 0.0);
        R(CTRL) = 1;
    }
    g_pipe = 0;
}
