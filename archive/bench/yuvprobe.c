/* yuvprobe: can the CIC's graphics chip turn a YCbCr picture in graphics memory into our app window fast enough?  Runs about 10 s from RAM,
 * writes nothing but the screen; the window is shown through car/apps/doom/qnx_backend.c, so the rear-view camera has priority. */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <time.h>
#include "qnx_backend.h"
#define W 1280
#define H 480
#define F_RGB 0x1420u
#pragma pack(1)
typedef struct { unsigned sid; int width, height; unsigned format, stride; unsigned char *vaddr; unsigned long long paddr; int ncolors; void *colors; unsigned flags; long reserved[6]; } Info;
#pragma pack()
extern int gf_surface_create(void **, void *, int, int, unsigned, const void *, unsigned);
extern Info *gf_surface_get_info(void *, Info *);
extern void gf_surface_free(void *);
static CfQnxGfx G; static CfLmgr L;
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000.0 + t.tv_nsec / 1e6; }
/* eight colour bars: white yellow cyan green magenta red blue black */
static const unsigned RGB[8] = {0xffffffff,0xffffff00,0xff00ffff,0xff00ff00,0xffff00ff,0xffff0000,0xff0000ff,0xff000000};
extern int gf_dev_select_zone(void *, int);
static void *make(const char *name, unsigned fmt, int zone)
{
    void *s = 0; Info i; int rc = gf_dev_select_zone(G.dev, zone), x, y; double t;
    if (rc) { printf("%s: zone %d refused: %d\n", name, zone, rc); return 0; }
    rc = gf_surface_create(&s, G.dev, W, H, fmt, 0, 0); gf_dev_select_zone(G.dev, 0);
    if (rc || !s) { printf("%s: zone %d format 0x%x refused: %d\n", name, zone, fmt, rc); return 0; }
    memset(&i, 0, sizeof i); gf_surface_get_info(s, &i);
    printf("%s: zone %d format 0x%x stride %u vaddr %p bus 0x%llx flags 0x%x\n", name, zone, i.format, i.stride, (void *)i.vaddr, i.paddr, i.flags);
    if (!i.vaddr) { gf_surface_free(s); return 0; }
    t = ms();
    for (y = 0; y < H; y++) {
        unsigned *p = (unsigned *)(i.vaddr + y * i.stride);
        if (fmt == F_RGB) for (x = 0; x < W; x++) p[x] = RGB[x * 8 / W];
        else for (x = 0; x < W / 2; x++) { unsigned c = RGB[x * 16 / W], r = c >> 16 & 255, g = c >> 8 & 255, b = c & 255;
            c = fmt == 0x1310 ? (r >> 3) << 11 | (g >> 2) << 5 | b >> 3 : 0x8000u | (r >> 3) << 10 | (g >> 3) << 5 | b >> 3; p[x] = c | c << 16; }
    }
    printf("%s: filled by the CPU in %.0f ms\n", name, ms() - t);
    return s;
}
static void run(const char *name, int c, int max)
{
    double t0 = ms(), t, worst = 0; int n = 0;
    while (n < max && ms() - t0 < 2500) { t = ms(); if (cf_lmgr_commit_from(&L, c, 0, 0, W, H)) { printf("%s: failed\n", name); return; } t = ms() - t; if (t > worst) worst = t; n++; }
    t = ms() - t0; printf("RESULT %s: %d pictures, %.1f ms each (worst %.1f), %.1f per second\n", name, n, t / n, worst, n * 1000 / t); fflush(stdout);
}
int main(void)
{
    int w, h; void *a; double t; int k, v[3];
    setvbuf(stdout, 0, _IOLBF, 0);
    if (cf_qnx_gfx_init(&G, &w, &h)) { printf("no display\n"); return 1; }
    printf("display %dx%d\n", w, h);
    if (w < W || h < H || cf_lmgr_open(&L, &cf_qnx_lmgr_ops, &G, W, H)) { printf("no window (another app has it?)\n"); cf_qnx_gfx_finish(&G); return 1; }
    run("RGB from main memory (as Doom)", 0, 20);
    {   static const struct { const char *n; unsigned f; } T[3] = { {"32-bit RGB", F_RGB}, {"16-bit 565", 0x1310}, {"16-bit 1555", 0x1710} };
        static const int Z[3] = { 2, 1, 0 }; int f, z;
        for (f = 0; f < 3; f++) for (a = 0, z = 0; z < 3 && !a; z++) if ((a = make(T[f].n, T[f].f, Z[z]))) {
            G.canvas[1] = a; L.ncanvas = 2; run(T[f].n, 1, 60); gf_surface_free(a); G.canvas[1] = 0; L.ncanvas = 1; break; }
    }
    t = ms(); for (k = 0; k < 10; k++) { cf_qnx_lmgr_ops.update(&G, CF_GFX_CID); cf_qnx_lmgr_ops.get_vfb(&G, CF_GFX_CID, v); } printf("RESULT flip alone: %.1f ms\n", (ms() - t) / 10);
    cf_qnx_lmgr_ops.show(&G, CF_GFX_CID); sleep(2);
    printf("closing: %d\n", cf_lmgr_close(&L)); cf_qnx_gfx_finish(&G);
    return 0;
}
