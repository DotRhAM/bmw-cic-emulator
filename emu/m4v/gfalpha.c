/* gfalpha.c -- what do libgf/libffb + our driver do for the context state HmiMain uses (alpha mode, planemask) on ARGB8888?
 * Prints "GFA <case> px=<dst pixel after> [expect ...]". */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#pragma pack(1)
typedef struct { unsigned ndisplays, flags; const char *description; unsigned vendor, device; int index; long reserved[3]; } DevInfo;
typedef struct { unsigned nlayers, main_layer; unsigned short width, height; unsigned format; int refresh; long reserved[6]; } DispInfo;
typedef struct { unsigned sid; int width, height; unsigned format, stride; unsigned char *vaddr; unsigned long long paddr; int ncolors; void *colors; unsigned flags; long reserved[6]; } SI;
#pragma pack()
extern int gf_dev_attach(void **, const char *, DevInfo *);
extern int gf_display_attach(void **, void *, unsigned, DispInfo *);
extern int gf_surface_create(void **, void *, int, int, unsigned, const void *, unsigned);
extern SI *gf_surface_get_info(void *, SI *);
extern int gf_context_create(void **);
extern int gf_context_set_surface(void *, void *);
extern int gf_draw_begin(void *); extern void gf_draw_end(void *); extern int gf_draw_flush(void *); extern int gf_draw_finish(void *);
extern int gf_draw_blit2(void *, void *, void *, int, int, int, int, int, int);
extern int gf_draw_rect(void *, int, int, int, int);
extern unsigned gf_context_set_fgcolor_native(void *, unsigned);
extern unsigned gf_context_set_fgcolor(void *, unsigned);
extern unsigned gf_context_set_bgcolor(void *, unsigned);
extern int gf_context_set_alpha(void *, void *);
extern int gf_context_set_clipping(void *, int, int, int, int);
extern int gf_context_set_surface(void *, void *);
extern int gf_context_disable_alpha(void *);
extern int gf_context_set_planemask(void *, unsigned);
extern int gf_context_disable_planemask(void *);
static void *dev, *ctx, *dst, *src; static SI dsi, ssi;
static unsigned *dp(int x, int y) { return (unsigned *)(dsi.vaddr + (size_t)y * dsi.stride + x * 4); }
static void fill(int x0, int y0, unsigned c) { int x, y; for (y = 0; y < 16; y++) for (x = 0; x < 16; x++) *dp(x0 + x, y0 + y) = c; }
static void alpha(unsigned mode, int m1, int m2) { unsigned char a[36]; memset(a, 0, 36); *(unsigned *)a = mode; a[16] = m1; a[17] = m2; gf_context_set_alpha(ctx, a); }
static int slot;
static void rect(const char *name, unsigned bg, unsigned fg, unsigned amode, int m1, int pmask_on, unsigned pmask)
{
    int x0 = (slot % 8) * 20, y0 = (slot / 8) * 20; slot++;
    fill(x0, y0, bg);
    gf_draw_begin(ctx);
    gf_context_set_fgcolor_native(ctx, fg);
    if (pmask_on) gf_context_set_planemask(ctx, pmask);
    if (amode) alpha(amode, m1, 0);
    gf_draw_rect(ctx, x0 + 2, y0 + 2, x0 + 13, y0 + 13);
    if (amode) gf_context_disable_alpha(ctx);
    if (pmask_on) gf_context_disable_planemask(ctx);
    gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
    printf("GFA rect %-28s bg=%08x fg=%08x mode=%08x m1=%d pm=%d/%08x -> px=%08x\n", name, bg, fg, amode, m1, pmask_on, pmask, *dp(x0 + 6, y0 + 6));
}
static void blit(const char *name, unsigned bg, unsigned sp, unsigned amode, int m1, int pmask_on, unsigned pmask)
{
    int x0 = (slot % 8) * 20, y0 = (slot / 8) * 20, x, y; slot++;
    fill(x0, y0, bg);
    for (y = 0; y < 16; y++) for (x = 0; x < 16; x++) *(unsigned *)(ssi.vaddr + y * ssi.stride + x * 4) = sp;
    gf_draw_begin(ctx);
    if (pmask_on) gf_context_set_planemask(ctx, pmask);
    if (amode) alpha(amode, m1, 0);
    gf_draw_blit2(ctx, src, 0, 0, 0, 15, 15, x0, y0);
    if (amode) gf_context_disable_alpha(ctx);
    if (pmask_on) gf_context_disable_planemask(ctx);
    gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
    printf("GFA blit %-28s bg=%08x src=%08x mode=%08x m1=%d pm=%d/%08x -> px=%08x\n", name, bg, sp, amode, m1, pmask_on, pmask, *dp(x0 + 6, y0 + 6));
}
int main(void)
{
    DevInfo di; DispInfo si; void *disp = 0;
    memset(&di, 0, sizeof di); memset(&si, 0, sizeof si);
    if (gf_dev_attach(&dev, 0, &di) || gf_display_attach(&disp, dev, 0, &si)) { printf("GFA-FAIL attach\n"); return 1; }
    if (gf_surface_create(&dst, dev, 256, 64, 0x1420, 0, 0) || gf_surface_create(&src, dev, 16, 16, 0x1420, 0, 0)) { printf("GFA-FAIL surf\n"); return 1; }
    memset(&dsi, 0, sizeof dsi); memset(&ssi, 0, sizeof ssi); gf_surface_get_info(dst, &dsi); gf_surface_get_info(src, &ssi);
    gf_context_create(&ctx); gf_context_set_surface(ctx, dst);
    { unsigned snap[160]; int i; unsigned *c = (unsigned *)ctx; memcpy(snap, c, sizeof snap);
      gf_context_set_planemask(ctx, 0xA5A5A5A5u);
      for (i = 0; i < 160; i++) if (c[i] != snap[i]) printf("GFA ctxdiff planemask: ctx[%d] (+0x%x) %08x -> %08x\n", i, i * 4, snap[i], c[i]);
      memcpy(snap, c, sizeof snap); gf_context_disable_planemask(ctx);
      for (i = 0; i < 160; i++) if (c[i] != snap[i]) printf("GFA ctxdiff disable_pm: ctx[%d] (+0x%x) %08x -> %08x\n", i, i * 4, snap[i], c[i]);
      memcpy(snap, c, sizeof snap); alpha(0x00040102, 77, 0);
      for (i = 0; i < 160; i++) if (c[i] != snap[i]) printf("GFA ctxdiff alpha: ctx[%d] (+0x%x) %08x -> %08x\n", i, i * 4, snap[i], c[i]);
      gf_context_disable_alpha(ctx); printf("GFA ctx=%p\n", ctx); }
    rect("plain", 0xFF102030, 0xFF3D0000, 0, 0, 0, 0);
    rect("alpha M1 mix 0x40102 m1=128", 0xFF0000FF, 0xFFFF0000, 0x00040102, 128, 0, 0);
    rect("alpha M1 0x40602 m1=128", 0xFF0000FF, 0xFFFF0000, 0x00040602, 128, 0, 0);
    rect("pm ff000000 a=80", 0xFF102030, 0x80FFFFFF, 0, 0, 1, 0xFF000000);
    rect("pm 00ffffff a=80", 0xFF102030, 0x80FFFFFF, 0, 0, 1, 0x00FFFFFF);
    rect("hmi: pm ff000000 mode40602 m1=128", 0x00000000, 0xFF000000, 0x00040602, 128, 1, 0xFF000000);
    rect("hmi: pm ff000000 mode40102 m1=128", 0x40102030, 0xFF000000, 0x00040102, 128, 1, 0xFF000000);
    rect("fg alpha 80, no mode", 0xFF102030, 0x80FF0000, 0, 0, 0, 0);
    blit("plain src alpha 80", 0xFF0000FF, 0x80FF0000, 0, 0, 0, 0);
    blit("srcpixel alpha 0x10102", 0xFF0000FF, 0x80FF0000, 0x00010102, 0, 0, 0);
    blit("global m1=128 0x40102", 0xFF0000FF, 0xFFFF0000, 0x00040102, 128, 0, 0);
    blit("global m1=128 0x40602", 0xFF0000FF, 0xFFFF0000, 0x00040602, 128, 0, 0);
    blit("pm ff000000 copy", 0xFF102030, 0x80FF0000, 0, 0, 1, 0xFF000000);
    blit("pm 00ffffff copy", 0xFF102030, 0x80FF0000, 0, 0, 1, 0x00FFFFFF);
    blit("srcpix 0x10102 dst a=00", 0x00000000, 0x80FF0000, 0x00010102, 0, 0, 0);
    { void *b8 = 0; SI bi; int rc, x, y, k;
      rc = gf_surface_create(&b8, dev, 16, 16, 0x0800, 0, 0); printf("GFA byte-surface create rc=%d\n", rc);
      if (!rc) { memset(&bi, 0, sizeof bi); gf_surface_get_info(b8, &bi); printf("GFA byte-surface fmt=%x stride=%u\n", bi.format, bi.stride);
        for (y = 0; y < 16; y++) for (x = 0; x < 16; x++) bi.vaddr[y * bi.stride + x] = 0x40;
        for (k = 0; k < 6; k++) { int x0 = (slot % 8) * 20, y0 = (slot / 8) * 20; unsigned pm = (k == 1 || k == 4) ? 0xFF000000u : 0x00FFFFFFu; slot++;
          fill(x0, y0, 0xFF102030);
          gf_draw_begin(ctx); gf_context_set_fgcolor_native(ctx, 0xFFFFFF00u);
          if (k >= 1 && k <= 2) gf_context_set_planemask(ctx, pm);
          if (k >= 3) { gf_context_set_planemask(ctx, pm); alpha(0x00040102, 255, 0); }
          gf_draw_blit2(ctx, b8, 0, 0, 0, 15, 15, x0, y0);
          if (k >= 3) gf_context_disable_alpha(ctx);
          if (k >= 1) gf_context_disable_planemask(ctx);
          gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
          printf("GFA byteblit case=%d pm=%08x fg=ffffff00 bg=ff102030 -> px=%08x\n", k, pm, *dp(x0 + 6, y0 + 6)); } } }

    { static const int m1s[] = { 0, 1, 64, 128, 200, 254, 255 }; static const unsigned dsts[] = { 0x00102030, 0x80102030, 0xFF102030 };
      static const unsigned fgs[] = { 0xFFFF8040, 0x80FF8040 }; int a, b, c;
      for (a = 0; a < 3; a++) for (b = 0; b < 2; b++) for (c = 0; c < 7; c++) {
        slot = 0; fill(0, 0, dsts[a]);
        gf_draw_begin(ctx); gf_context_set_fgcolor_native(ctx, fgs[b]); gf_context_set_planemask(ctx, 0xFF000000u); alpha(0x00040602, m1s[c], 0);
        gf_draw_rect(ctx, 2, 2, 13, 13); gf_context_disable_alpha(ctx); gf_context_disable_planemask(ctx); gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
        { unsigned pA = *dp(6, 6); fill(0, 0, dsts[a]); (void)pA; }
        /* pass A result then pass B */
        slot = 0; fill(0, 0, dsts[a]);
        gf_draw_begin(ctx); gf_context_set_fgcolor_native(ctx, fgs[b]); gf_context_set_planemask(ctx, 0xFF000000u); alpha(0x00040602, m1s[c], 0);
        gf_draw_rect(ctx, 2, 2, 13, 13); gf_context_disable_alpha(ctx); gf_context_disable_planemask(ctx); gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
        { unsigned pA = *dp(6, 6), pB;
          gf_draw_begin(ctx); gf_context_set_fgcolor_native(ctx, fgs[b]); gf_context_set_planemask(ctx, 0x00FFFFFFu); alpha(0x00040102, m1s[c], 0);
          gf_draw_rect(ctx, 2, 2, 13, 13); gf_context_disable_alpha(ctx); gf_context_disable_planemask(ctx); gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
          pB = *dp(6, 6);
          printf("GFM dst=%08x fg=%08x m1=%d passA(pm ff000000,40602)=%08x passB(pm 00ffffff,40102)=%08x\n", dsts[a], fgs[b], m1s[c], pA, pB); } } }

    { static const unsigned dsts[] = { 0x00102030, 0xFF102030 }; static const unsigned srcs[] = { 0xFFFF8040, 0x80FF8040, 0x40FF8040, 0x00FF8040 }; int a, b;
      for (a = 0; a < 2; a++) for (b = 0; b < 4; b++) { int x, y;
        slot = 0; fill(0, 0, dsts[a]);
        for (y = 0; y < 16; y++) for (x = 0; x < 16; x++) *(unsigned *)(ssi.vaddr + y * ssi.stride + x * 4) = srcs[b];
        gf_draw_begin(ctx); gf_context_set_planemask(ctx, 0xFF000000u); alpha(0x00010602, 0, 0);
        gf_draw_blit2(ctx, src, 0, 0, 0, 15, 15, 0, 0); gf_context_disable_alpha(ctx); gf_context_disable_planemask(ctx); gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
        { unsigned pA = *dp(6, 6), pB;
          gf_draw_begin(ctx); gf_context_set_planemask(ctx, 0x00FFFFFFu); alpha(0x00010102, 0, 0);
          gf_draw_blit2(ctx, src, 0, 0, 0, 15, 15, 0, 0); gf_context_disable_alpha(ctx); gf_context_disable_planemask(ctx); gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
          pB = *dp(6, 6);
          printf("GFB dst=%08x src=%08x passA(pm ff000000,10602)=%08x passB(pm 00ffffff,10102)=%08x\n", dsts[a], srcs[b], pA, pB); } } }

    { unsigned r1;
      fill(0, 0, 0x11223344); gf_draw_begin(ctx); r1 = gf_context_set_fgcolor(ctx, 0xFFFF3C00u); gf_draw_rect(ctx, 2, 2, 13, 13); gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
      printf("GFC fgcolor(0xFFFF3C00) ret=%08x px=%08x\n", r1, *dp(6, 6));
      fill(0, 0, 0x11223344); gf_draw_begin(ctx); r1 = gf_context_set_fgcolor(ctx, 0x80FF3C00u); gf_draw_rect(ctx, 2, 2, 13, 13); gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
      printf("GFC fgcolor(0x80FF3C00) ret=%08x px=%08x\n", r1, *dp(6, 6));
      fill(0, 0, 0x11223344); gf_draw_begin(ctx); r1 = gf_context_set_fgcolor(ctx, 0x00FF3C00u); gf_draw_rect(ctx, 2, 2, 13, 13); gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
      printf("GFC fgcolor(0x00FF3C00) ret=%08x px=%08x\n", r1, *dp(6, 6)); }

    { static const unsigned fm[] = { 0x1420, 0x1421, 0x1422, 0x1424, 0x1425, 0x1426, 0x1428, 0x1430, 0x1520, 0x1620, 0x2420, 0x1220, 0x1010, 0x1018, 0x1310, 0x1410, 0x1810, 0x1710 }; int k;
      for (k = 0; k < (int)(sizeof fm / sizeof fm[0]); k++) { void *sf = 0; SI si; int rc = gf_surface_create(&sf, dev, 16, 8, fm[k], 0, 0);
        memset(&si, 0, sizeof si); if (!rc) gf_surface_get_info(sf, &si);
        printf("GFF create gf=%04x rc=%d info.format=%04x stride=%u\n", fm[k], rc, si.format, si.stride); } }

    { unsigned *c = (unsigned *)ctx; int i; for (i = 0; i < 200; i++) if (c[i] == 0x20000005u) printf("GFS ctx[%d] (+0x%x) = 20000005, next: %08x %08x %08x %08x %08x %08x %08x %08x\n", i, i * 4, c[i+1], c[i+2], c[i+3], c[i+4], c[i+5], c[i+6], c[i+7], c[i+8]); }

    { unsigned snap[160]; int i; unsigned *c = (unsigned *)ctx;
      memcpy(snap, c, sizeof snap); gf_context_set_clipping(ctx, 11, 22, 33, 44);
      for (i = 0; i < 160; i++) if (c[i] != snap[i]) printf("GFD clip(11,22,33,44): ctx[%d] (+0x%x) %08x -> %08x\n", i, i * 4, snap[i], c[i]);
      memcpy(snap, c, sizeof snap); gf_context_set_fgcolor_native(ctx, 0xAABBCCDDu);
      for (i = 0; i < 160; i++) if (c[i] != snap[i]) printf("GFD fgnative: ctx[%d] (+0x%x) %08x -> %08x\n", i, i * 4, snap[i], c[i]);
      memcpy(snap, c, sizeof snap); gf_context_set_bgcolor(ctx, 0x11223344u);
      for (i = 0; i < 160; i++) if (c[i] != snap[i]) printf("GFD bgcolor: ctx[%d] (+0x%x) %08x -> %08x\n", i, i * 4, snap[i], c[i]);
      memcpy(snap, c, sizeof snap); gf_context_set_surface(ctx, src);
      for (i = 0; i < 160; i++) if (c[i] != snap[i]) printf("GFD surface->src: ctx[%d] (+0x%x) %08x -> %08x\n", i, i * 4, snap[i], c[i]);
      gf_context_set_surface(ctx, dst); gf_context_set_clipping(ctx, 0, 0, 255, 63); }

    { unsigned *c = (unsigned *)ctx; unsigned *p = (unsigned *)c[22]; int i; printf("GFE dst vaddr=%p stride=%u\n", dsi.vaddr, dsi.stride); for (i = 0; i < 32; i++) printf("%s%08x", (i & 7) ? " " : "\nGFE ", p[i]); printf("\n"); }
    printf("GFA-DONE\n");
    return 0;
}
