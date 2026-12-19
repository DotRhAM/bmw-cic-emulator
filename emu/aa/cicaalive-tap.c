/* emu/aa/cicaalive-tap.c -- EMULATOR ONLY stand-in for upstream cicaalive's video side.
 *
 * Consumes the libcicaa LIVE1 ring (/cicaa_live, third_party/bmw-cic-androidauto/src/libcicaa/aa_ring.h) exactly as
 * cicaalive's live_once() does (reader_pid, want_idr, cfg_gen/avcC, REC_FRAME/REC_WRAP records, rpos advance),
 * converts avcC + length4 frames to an H.264 Annex-B elementary stream and writes it to a cic-hostpipe device
 * (emu/patches/0024) whose QEMU chardev goes to emu/aa/vidsink.py on the host, which decodes it into the SM501 host video
 * overlay (emu/patches/0025).  This program places that overlay where the car's DM642/Carmine video layer would show the picture:
 * the plugin's geometry (same screen-mode files and geom.txt as AAPlugin.cpp geom_load), at the depth of Carmine gf layer 6 (the
 * video layer, below the HMI layer whose transparent video area lets it through), enabled from the first IDR until exit.
 * No DSP, no audio ring, no flash, no car device. Not built for the car.  (emu/aa-notes/aa-inwindow.md)
 *
 * usage: cicaalive-tap [pipe_phys_hex=06200000]       standalone (aa.sh AA_VTAP=1, started before HmiMain)
 *        cicaalive live [logfile]                   as AAPlugin spawns /mnt/hbdebug/aap/cicaalive at "show layer26"
 *                                                   (AAPlugin.cpp live_spawn): pipe 0x06200000; like upstream cicaalive it
 *                                                   exits when /dev/shmem/aap.stop exists or its parent (HmiMain) is gone.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <signal.h>
#include <sys/mman.h>
#include "aa_ring.h"
#include "aap_paths.h"

#define HP_SIZE 0x30000
#define HP_WIN  0x10000
#define R(o)    (*(volatile uint32_t *)(hp + (o)))
enum { MAGIC = 0x00, STATUS = 0x08, TX_LEN = 0x10, GEN = 0x20, TX_TOTAL = 0x24 };

static volatile unsigned char *hp;
/* SM501 host video overlay registers (QEMU emu/patches/0025, in the QL window at SM501 MMIO 0x13e00000 + 0xF0000) */
#define QL_PHYS  0x13ef0000ul
#define QO(o)    (*(volatile uint32_t *)(ql + (o)))
enum { QO_CTRL = 0x40, QO_SRC = 0x44, QO_SSIZE = 0x48, QO_DST = 0x4c, QO_DSIZE = 0x50, QO_DEPTH = 0x54, QO_STAT = 0x58, QO_KICK = 0x60 };
#define VIDEO_LAYER 6                       /* Carmine gf video layer (layermanager isVideoLayer, emu/m3-notes/layermanager.md) */
static volatile unsigned char *ql;
static short geo[8];

/* AAPlugin.cpp screen_mode() + geom_load(): the rectangles the plugin gives the video sink */
static int has(const char *p) { return access(p, F_OK) == 0; }
static void geom_load(short *g)
{
    static const short def[6][8] = { AAP_GEOM_NORMAL, AAP_GEOM_CENTRED, AAP_GEOM_LEFT, AAP_GEOM_RIGHT, AAP_GEOM_STRETCHED, AAP_GEOM_FULL };
    int m = has(AAP_FULL_ON) ? 5 : has(AAP_WIDE_ON) ? 4 : has(AAP_RIGHT_ON) ? 3 : has(AAP_ZOOM_ON) ? 2 : has(AAP_CENTER_ON) ? 1 : 0;
    char b[80]; int f, n, i, k = 0, v = 0, neg = 0, in = 0; short t[8];
    for (i = 0; i < 8; i++) g[i] = def[m][i];
    f = open(m == 5 ? AAP_FULL_GEOM : AAP_GEOM_TXT, O_RDONLY);
    if (f < 0) return;
    n = read(f, b, sizeof b - 1); close(f);
    if (n <= 0) return;
    b[n] = 0;
    for (i = 0; i <= n && k < 8; ++i) {
        char c = b[i];
        if (c >= '0' && c <= '9') { v = v * 10 + (c - '0'); in = 1; }
        else if (c == '-' && !in) neg = 1;
        else if (in) { t[k++] = (short)(neg ? -v : v); v = 0; neg = 0; in = 0; }
    }
    if (k == 8) for (i = 0; i < 8; ++i) g[i] = t[i];
}
static void ovl_place(void)
{
    short g[8]; int i, ch = 0;
    if (!ql) return;
    geom_load(g);
    for (i = 0; i < 8; i++) if (g[i] != geo[i]) ch = 1;
    if (!ch) return;
    memcpy(geo, g, sizeof geo);
    QO(QO_SRC) = (uint16_t)g[0] | (uint32_t)(uint16_t)g[1] << 16; QO(QO_SSIZE) = (uint16_t)g[2] | (uint32_t)(uint16_t)g[3] << 16;
    QO(QO_DST) = (uint16_t)g[4] | (uint32_t)(uint16_t)g[5] << 16; QO(QO_DSIZE) = (uint16_t)g[6] | (uint32_t)(uint16_t)g[7] << 16;
    QO(QO_DEPTH) = VIDEO_LAYER;
    printf("VTAP: overlay geometry %d,%d %dx%d -> %d,%d %dx%d\n", g[0], g[1], g[2], g[3], g[4], g[5], g[6], g[7]); fflush(stdout);
}
static void ovl_off(void) { if (ql) QO(QO_CTRL) = 0; }
static void on_sig(int sig) { ovl_off(); _exit(0); }
static unsigned char *obuf;
static unsigned long tx_bytes, tx_fail;

static uint64_t now_us(void)
{
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000u + (uint64_t)t.tv_nsec / 1000u;
}
static void nap_ms(int ms) { struct timespec t; t.tv_sec = 0; t.tv_nsec = ms * 1000000L; nanosleep(&t, 0); }
static int connected(void) { return R(STATUS) & 1; }

static int pipe_send(const unsigned char *b, size_t n)
{
    while (n) {
        uint32_t k = n > HP_WIN ? HP_WIN : (uint32_t)n, before = R(TX_TOTAL);
        if (!connected()) { tx_fail++; return -1; }
        memcpy((void *)(hp + HP_WIN), b, k);
        R(TX_LEN) = k;
        if (R(TX_TOTAL) - before != k) { tx_fail++; return -1; }
        b += k; n -= k; tx_bytes += k;
    }
    return 0;
}

static const unsigned char SC[4] = { 0, 0, 0, 1 };

/* avcC (as built by aa_video.c av_push: 1 SPS, 1 PPS) -> Annex-B SPS+PPS. Returns bytes in obuf or 0. */
static size_t avcc_to_annexb(const unsigned char *c, uint32_t n)
{
    size_t o = 0, p = 6; unsigned i, ns, np;
    if (n < 7 || c[0] != 1) return 0;
    ns = c[5] & 31;
    for (i = 0; i < ns; i++) {
        unsigned l; if (p + 2 > n) return 0;
        l = (c[p] << 8) | c[p + 1]; p += 2; if (p + l > n) return 0;
        memcpy(obuf + o, SC, 4); memcpy(obuf + o + 4, c + p, l); o += 4 + l; p += l;
    }
    if (p >= n) return o;
    np = c[p++];
    for (i = 0; i < np; i++) {
        unsigned l; if (p + 2 > n) return 0;
        l = (c[p] << 8) | c[p + 1]; p += 2; if (p + l > n) return 0;
        memcpy(obuf + o, SC, 4); memcpy(obuf + o + 4, c + p, l); o += 4 + l; p += l;
    }
    return o;
}

/* length4 NAL units -> Annex-B (same byte count: each 4-byte length becomes a 4-byte start code) */
static size_t len4_to_annexb(const unsigned char *d, uint32_t n)
{
    size_t o = 0;
    while (o + 4 <= n) {
        uint32_t l = ((uint32_t)d[o] << 24) | ((uint32_t)d[o + 1] << 16) | ((uint32_t)d[o + 2] << 8) | d[o + 3];
        if (!l || o + 4 + l > n) break;
        memcpy(obuf + o, SC, 4); memcpy(obuf + o + 4, d + o + 4, l); o += 4 + l;
    }
    /* access unit delimiter: the host decoder's parser then emits this picture at once instead of at the next one (one frame
       of latency less, emu/aa-notes/aa-inwindow.md) */
    if (o) { static const unsigned char aud[6] = { 0, 0, 0, 1, 9, 0xf0 }; memcpy(obuf + o, aud, 6); o += 6; }
    return o;
}

#define AAP_STOP "/dev/shmem/aap.stop"
int main(int argc, char **argv)
{
    int live = argc > 1 && !strcmp(argv[1], "live");
    unsigned long phys = argc > 1 && !live ? strtoul(argv[1], 0, 16) : 0x06200000ul;
    pid_t parent = getppid();
    int fd; void *m; ring_hdr *r; unsigned char *rbuf;
    uint32_t cfg_gen = 0, gen = 0; int have_hdr = 0, waiting_idr = 1;
    uint64_t last_idr_req = 0, last_stat = 0, last_chk = 0, last_kick = 0, last_geo = 0, t0;
    unsigned long frames = 0, bytes = 0, skipped = 0;

    obuf = malloc(RING_DATA / 2 + 64);
    m = mmap_device_memory(0, 0x1000, PROT_READ | PROT_WRITE | PROT_NOCACHE, 0, QL_PHYS);
    if (m != MAP_FAILED && *(volatile uint32_t *)m == 0x514c4159u) { ql = m; QO(QO_CTRL) = 0; ovl_place(); }
    else printf("VTAP: no SM501 host overlay (QEMU without emu/patches/0025): video only reaches the host\n");
    signal(SIGTERM, on_sig); signal(SIGINT, on_sig); signal(SIGHUP, on_sig);
    m = mmap_device_memory(0, HP_SIZE, PROT_READ | PROT_WRITE | PROT_NOCACHE, 0, phys);
    if (!obuf || m == MAP_FAILED) { printf("VTAP: mmap pipe 0x%lx failed\n", phys); return 1; }
    hp = m;
    if (R(MAGIC) != 0x50495048) { printf("VTAP: no cic-hostpipe at 0x%lx\n", phys); return 1; }
    /* ring_open() of cicaalive/live.inc */
    fd = shm_open(RING_NAME, O_RDWR | O_CREAT, 0666);
    if (fd < 0) { printf("VTAP: shm_open failed\n"); return 1; }
    if (ftruncate(fd, (off_t)RING_BYTES)) { printf("VTAP: ftruncate failed\n"); close(fd); return 1; }
    m = mmap(0, RING_BYTES, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); close(fd);
    if (m == MAP_FAILED) { printf("VTAP: ring mmap failed\n"); return 1; }
    r = m; rbuf = (unsigned char *)(r + 1);
    if (r->magic != RING_MAGIC) { memset(r, 0, sizeof *r); r->size = RING_DATA; r->magic = RING_MAGIC; }
    r->reader_pid = (uint32_t)getpid();
    r->rpos = r->wpos; r->want_idr = 1;
    gen = R(GEN);
    t0 = now_us();
    if (live && argc > 2 && argv[2][0]) { FILE *l = fopen(argv[2], "a"); if (l) { fprintf(l, "cicaalive-tap (emulator) live: pipe 0x%lx\n", phys); fclose(l); } }
    printf("VTAP: %s attached ring size=%u cfg_len=%u frames_in=%u pipe=0x%lx connected=%d\n", live ? "live" : "standalone",
           (unsigned)r->size, (unsigned)r->cfg_len, (unsigned)r->frames_in, phys, connected());
    fflush(stdout);
    for (;;) {
        uint32_t rp, wp; ring_rec h; uint64_t now = now_us();
        /* host side (re)connected: resend SPS/PPS, wait for a fresh IDR */
        if (R(GEN) != gen) { gen = R(GEN); cfg_gen = 0; have_hdr = 0; waiting_idr = 1; last_idr_req = now - 3000000u; }
        if (r->cfg_len && r->cfg_gen != cfg_gen) {
            uint8_t cfg[RING_CFGMAX]; uint32_t n = r->cfg_len, g = r->cfg_gen;
            if (n <= RING_CFGMAX) {
                size_t k; memcpy(cfg, r->cfg, n); cfg_gen = g;
                k = avcc_to_annexb(cfg, n);
                if (k && !pipe_send(obuf, k)) { have_hdr = 1; waiting_idr = 1; printf("VTAP: SPS/PPS sent (%u B avcC, %ux%u)\n", (unsigned)n, (unsigned)r->width, (unsigned)r->height); }
                else printf("VTAP: SPS/PPS not sent (avcC %u B, conv %u, connected %d)\n", (unsigned)n, (unsigned)k, connected());
                fflush(stdout);
            }
        }
        if (live && now - last_chk > 500000u) {
            last_chk = now;
            if (access(AAP_STOP, F_OK) == 0 || getppid() != parent) {
                printf("VTAP: live exit (%s) frames=%lu\n", getppid() != parent ? "parent gone" : "aap.stop", frames); fflush(stdout);
                ovl_off();
                if (r->reader_pid == (uint32_t)getpid()) r->reader_pid = 0;
                return 0;
            }
        }
        if (ql && now - last_kick > 250000u) { last_kick = now; QO(QO_KICK) = 1; if (now - last_geo > 1000000u) { last_geo = now; ovl_place(); } }
        if (now - last_stat > 5000000u) {
            last_stat = now;
            printf("VTAP STAT t=%lu frames=%lu bytes=%lu skipped=%lu ring_in=%u ring_drop=%u tx=%lu txfail=%lu conn=%d\n",
                   (unsigned long)((now - t0) / 1000000u), frames, bytes, skipped, (unsigned)r->frames_in, (unsigned)r->frames_drop,
                   tx_bytes, tx_fail, connected()); if (ql) printf("VTAP OVL stat=%u\n", (unsigned)QO(QO_STAT));
            fflush(stdout);
        }
        rp = r->rpos; wp = r->wpos;
        if (rp == wp) {
            if ((waiting_idr || !have_hdr) && now - last_idr_req > 3000000u) { r->want_idr = 1; last_idr_req = now; }
            nap_ms(4); continue;
        }
        if (r->size - rp < sizeof h) { r->rpos = 0; continue; }
        memcpy(&h, rbuf + rp, sizeof h);
        if (h.kind == REC_WRAP) { r->rpos = 0; continue; }
        if (h.kind != REC_FRAME || h.len > r->size / 2) {
            printf("VTAP: ring corrupt kind=%u len=%u; resync\n", (unsigned)h.kind, (unsigned)h.len); fflush(stdout);
            r->rpos = r->wpos; waiting_idr = 1; continue;
        }
        if (!have_hdr || (waiting_idr && !h.idr)) skipped++;
        else {
            size_t k = len4_to_annexb(rbuf + rp + sizeof h, h.len);
            if (k && !pipe_send(obuf, k)) {
                if (waiting_idr) {
                    printf("VTAP: FIRST IDR sent len=%u\n", (unsigned)h.len); fflush(stdout);
                    if (ql && !(QO(QO_CTRL) & 1)) { QO(QO_KICK) = 1; QO(QO_CTRL) = 1; printf("VTAP: overlay on\n"); fflush(stdout); }
                }
                waiting_idr = 0; frames++; bytes += h.len;
            } else { waiting_idr = 1; skipped++; }
        }
        __asm__ __volatile__("" ::: "memory");
        r->rpos = (rp + (uint32_t)((sizeof h + h.len + 3) & ~3u)) % r->size;
    }
    return 0;
}
