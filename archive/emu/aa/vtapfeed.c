/* emu/aa/vtapfeed.c -- EMULATOR ONLY test producer for the AA video tap (no phone needed).
 *
 * Linked with upstream libcicaa's aa_video.c + aa_video_native.c, compiled unchanged: reads an Annex-B H.264 file,
 * splits it into access units and hands each one to av_push(AV_MEDIA_TS=0, 8-byte pts + AU) exactly as aa_core.c
 * on_video() does for the phone's video messages. The upstream ring thread then fills /cicaa_live, which
 * cicaalive-tap consumes. usage: vtapfeed FILE [fps=30] [seconds=60]
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <time.h>
#include "aa_video.h"

static void lg(const char *f, ...) { va_list a; va_start(a, f); printf("VFEED "); vprintf(f, a); printf("\n"); va_end(a); fflush(stdout); }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }

/* next start code at or after i (4- or 3-byte); returns n if none */
static size_t sc(const unsigned char *p, size_t n, size_t i)
{
    for (; i + 3 < n; i++) if (!p[i] && !p[i + 1] && (p[i + 2] == 1 || (!p[i + 2] && p[i + 3] == 1))) return i;
    return n;
}
static size_t payload(const unsigned char *p, size_t i) { return i + (p[i + 2] == 1 ? 3 : 4); }

int main(int argc, char **argv)
{
    FILE *f; unsigned char *d, *msg; size_t n, pos, au0; double fps, secs, t0, next;
    unsigned long sent = 0, rej = 0; int loops = 0;
    if (argc < 2 || !(f = fopen(argv[1], "rb"))) { lg("cannot open input"); return 1; }
    fps = argc > 2 ? atof(argv[2]) : 30; secs = argc > 3 ? atof(argv[3]) : 60;
    fseek(f, 0, SEEK_END); n = (size_t)ftell(f); fseek(f, 0, SEEK_SET);
    d = malloc(n); msg = malloc(n + 8);
    if (!d || !msg || fread(d, 1, n, f) != n) { lg("read failed"); return 1; }
    fclose(f);
    if (av_open(lg, 800, 480)) { lg("av_open failed"); return 1; }
    t0 = next = now();
    while (now() - t0 < secs) {
        int vcl = 0;
        pos = sc(d, n, 0); au0 = pos;
        if (pos == n) break;
        while (pos < n) {               /* one AU: [SPS PPS SEI...] + VCL NALs of one picture */
            size_t b = payload(d, pos), e = sc(d, n, b); unsigned t = d[b] & 31;
            int starts = (t == 7 || t == 9 || ((t == 1 || t == 5) && (d[b + 1] & 0x80)));
            if (vcl && starts) {
                uint64_t pts = (uint64_t)((now() - t0) * 1e6); int k;
                for (k = 0; k < 8; k++) msg[k] = (unsigned char)(pts >> (56 - 8 * k));
                memcpy(msg + 8, d + au0, pos - au0);
                while (now() < next) { struct timespec s = { 0, 2000000 }; nanosleep(&s, 0); }
                next += 1.0 / fps;
                if (av_push(0, msg, pos - au0 + 8)) rej++; else sent++;
                if (sent % 150 == 1) lg("sent=%lu rejected=%lu loop=%d", sent, rej, loops);
                au0 = pos; vcl = 0;
                if (now() - t0 >= secs) break;
            }
            if (t == 1 || t == 5) vcl = 1;
            pos = e;
        }
        loops++;
    }
    lg("done sent=%lu rejected=%lu loops=%d", sent, rej, loops);
    av_close();
    return 0;
}
