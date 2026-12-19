/* m3cl.c -- direct libgf multi-layer compositor test (no layermanager).  8 layers on the main display:
 *   L0 full panel 0xFF204060                    L1 red   400x200 at (100,50)
 *   L2 green 400x200 at (300,100)               L3 blue  300x150 at (600,200), 50% constant-alpha blend
 *   L4 200x100 at (50,350), left half magenta = chroma key (NO_DRAW), right half yellow
 *   L5 RGB565 300x100 (left blue, right white), src viewport x 150..299 -> dst at (1000,30)
 *   L6 unused (disabled)   L7 red full panel but DISABLED (must not show)
 * z order (bottom to top) set with gf_display_set_layer_order: 0,2,1,3,4,5,6,7  (so L1 is above L2).
 * Prints M3CL-DRAWN when committed; the host runner checks the screendump (emu/run/m3c-run.py MODE layers). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#pragma pack(1)
typedef struct { unsigned ndisplays, flags; const char *description; unsigned vendor, device; int index; long reserved[3]; } DevInfo;
typedef struct { unsigned nlayers, main_layer; unsigned short width, height; unsigned format; int refresh; long reserved[6]; } DispInfo;
typedef struct { unsigned sid; int width, height; unsigned format, stride; unsigned char *vaddr; unsigned long long paddr; int ncolors; void *colors; unsigned flags; long reserved[6]; } SI;
#pragma pack()
extern int gf_dev_attach(void **, const char *, DevInfo *);
extern int gf_display_attach(void **, void *, unsigned, DispInfo *);
extern int gf_display_set_layer_order(void *, const void *, unsigned);
extern int gf_display_get_layer_order(void *, unsigned, void *);
extern int gf_layer_attach(void **, void *, unsigned, unsigned);
extern void gf_layer_enable(void *); extern void gf_layer_disable(void *);
extern void gf_layer_set_surfaces(void *, void **, unsigned);
extern void gf_layer_set_src_viewport(void *, int, int, int, int);
extern void gf_layer_set_dst_viewport(void *, int, int, int, int);
extern void gf_layer_set_blending(void *, const unsigned char *);
extern void gf_layer_set_chroma(void *, const unsigned char *);
extern int gf_layer_update(void *, unsigned);
extern int gf_layer_query(void *, unsigned, void *);
extern int gf_surface_create(void **, void *, int, int, unsigned, const void *, unsigned);
extern SI *gf_surface_get_info(void *, SI *);

static void *dev, *disp; static int nl;
static void *L[8];
static void *mk(int w, int h, unsigned fmt, SI *si)
{
    void *s = 0; int rc = gf_surface_create(&s, dev, w, h, fmt, 0, 0);
    memset(si, 0, sizeof *si);
    if (rc || !gf_surface_get_info(s, si) || !si->vaddr) { printf("M3CL-FAIL surface %dx%d fmt=%x rc=%d\n", w, h, fmt, rc); exit(2); }
    return s;
}
static void fill32(SI *si, int x0, int x1, unsigned c)
{ int x, y; for (y = 0; y < si->height; y++) for (x = x0; x < x1; x++) *(unsigned *)(si->vaddr + (size_t)y * si->stride + x * 4) = c; }
static void layer(int idx, int w, int h, unsigned fmt, int dx, int dy, int sx, int en, unsigned color, void (*custom)(SI *))
{
    SI si; void *s = mk(w, h, fmt, &si);
    if (custom) custom(&si); else fill32(&si, 0, w, color);
    if (gf_layer_attach(&L[idx], disp, idx, 0)) { printf("M3CL-FAIL layer_attach %d\n", idx); exit(3); }
    { unsigned q[64]; unsigned sel; for (sel = 0; sel < 16; sel++) { memset(q, 0, sizeof q); if (gf_layer_query(L[idx], sel, q)) break; } }   /* libgf wants the format list queried before an update */
    gf_layer_set_surfaces(L[idx], &s, 1);
    gf_layer_set_src_viewport(L[idx], sx, 0, w - 1, h - 1);
    gf_layer_set_dst_viewport(L[idx], dx, dy, dx + (w - sx) - 1, dy + h - 1);
    if (en) gf_layer_enable(L[idx]); else gf_layer_disable(L[idx]);
}
static void chroma_img(SI *si) { fill32(si, 0, 100, 0xFFFF00FFu); fill32(si, 100, 200, 0xFFFFFF00u); }
static void rgb565_img(SI *si)
{ int x, y; for (y = 0; y < si->height; y++) for (x = 0; x < si->width; x++) *(unsigned short *)(si->vaddr + (size_t)y * si->stride + x * 2) = x < 150 ? 0x001F : 0xFFFF; }
int main(int argc, char **argv)
{
    unsigned lmask = argc > 2 ? strtoul(argv[2], 0, 16) : 0xFF, skip = argc > 3 ? strtoul(argv[3], 0, 16) : 0;   /* debugging: layers to use, skip bits 1=order 2=blend 4=chroma */
    DevInfo di; DispInfo si; int i, rc, hold = argc > 1 ? atoi(argv[1]) : 60;
    unsigned order[8] = { 0, 2, 1, 3, 4, 5, 6, 7 };
    if (argc > 4) { int k; for (k = 0; k < 8; k++) order[k] = k; }   /* debugging: identity order */
    unsigned char blend[20], chroma[16];
    memset(&di, 0, sizeof di); memset(&si, 0, sizeof si);
    if (gf_dev_attach(&dev, 0, &di) || gf_display_attach(&disp, dev, 0, &si)) { printf("M3CL-FAIL attach\n"); return 1; }
    nl = si.nlayers; printf("M3CL nlayers=%d main=%u %ux%u\n", nl, si.main_layer, si.width, si.height);
    if (nl < 8) { lmask &= (1u << nl) - 1; { int k; for (k = 0; k < 8; k++) order[k] = k; } printf("M3CL only %d layers: mask %x\n", nl, lmask); }
    rc = (skip & 1) ? 0 : gf_display_set_layer_order(disp, order, 1); printf("M3CL set_layer_order rc=%d\n", rc);
    if (lmask & 1) layer(0, 1280, 480, 0x1420, 0, 0, 0, 1, 0xFF204060u, 0);
    if (lmask & 2) layer(1, 400, 200, 0x1420, 100, 50, 0, 1, 0xFFFF0000u, 0);
    if (lmask & 4) layer(2, 400, 200, 0x1420, 300, 100, 0, 1, 0xFF00FF00u, 0);
    if (lmask & 8) layer(3, 300, 150, 0x1420, 600, 200, 0, 1, 0xFF0000FFu, 0);
    if (lmask & 16) layer(4, 200, 100, 0x1420, 50, 350, 0, 1, 0, chroma_img);
    if (lmask & 32) layer(5, 300, 100, 0x1310, 1000, 30, 150, 1, 0, rgb565_img);
    if (lmask & 64) layer(6, 100, 100, 0x1420, 0, 0, 0, 0, 0xFFFFFFFFu, 0);
    if (lmask & 128) layer(7, 1280, 480, 0x1420, 0, 0, 0, 0, 0xFFFF0000u, 0);
    memset(blend, 0, sizeof blend); *(unsigned *)blend = 0x0100 | 0x02; blend[16] = 128; blend[17] = 0;    /* SRC_M1 | DST_1mM1, M1 = 128 */
    if (!(skip & 2) && L[3]) gf_layer_set_blending(L[3], blend);
    memset(chroma, 0, sizeof chroma); *(unsigned *)chroma = 1 | 8; *(unsigned *)(chroma + 4) = 0x00FF00FFu; *(unsigned *)(chroma + 8) = 0x00FF00FFu; *(unsigned *)(chroma + 12) = 0x00FFFFFFu;
    if (!(skip & 4) && L[4]) gf_layer_set_chroma(L[4], chroma);
    { unsigned o2[8] = { 9, 9, 9, 9, 9, 9, 9, 9 }; rc = gf_display_get_layer_order(disp, 8, o2); printf("M3CL get_layer_order rc=%d: %u %u %u %u %u %u %u %u\n", rc, o2[0], o2[1], o2[2], o2[3], o2[4], o2[5], o2[6], o2[7]); }
    for (i = 0; i < 8; i++) { if (!L[i]) continue; rc = gf_layer_update(L[i], 0); if (rc) printf("M3CL layer_update %d rc=%d\n", i, rc); }
    printf("M3CL-DRAWN\n"); fflush(stdout);
    while (hold-- > 0) sleep(1);
    return 0;
}
