/* m3bd.c -- diagnostic: which gf_draw_blit2 source kinds reach a layermanager VFB under the emulator driver. */
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "lmgr.h"
#include "qnx_backend.h"
extern int gf_surface_create(void **, void *, int, int, unsigned, const void *, unsigned);
extern int gf_surface_get_info(void *, void *);
extern int gf_draw_begin(void *); extern void gf_draw_end(void *); extern int gf_draw_flush(void *); extern int gf_draw_finish(void *);
extern int gf_draw_blit2(void *, void *, void *, int, int, int, int, int, int);
extern int gf_draw_rect(void *, int, int, int, int);
extern int gf_context_set_fgcolor_native(void *, unsigned);
typedef struct { unsigned sid; int width, height; unsigned format, stride; unsigned char *vaddr; unsigned long long paddr; int ncolors; void *colors; unsigned flags; long reserved[6]; } SI;
static unsigned rd(CfQnxGfx *g, int i) { return *(unsigned *)(g->dvaddr[i] + 10 * g->dstride[i] + 10 * 4); }
int main(void)
{
    CfQnxGfx gfx; CfLmgr lm; int dw, dh, i, rc; void *vs = 0, *hs = 0; SI si;
    memset(&gfx, 0, sizeof gfx);
    if (cf_qnx_gfx_init(&gfx, &dw, &dh)) { printf("D-FAIL init\n"); return 1; }
    if (cf_lmgr_open(&lm, &cf_qnx_lmgr_ops, &gfx, dw, dh)) { printf("D-FAIL open\n"); return 1; }
    for (i = 0; i < 2 && !gfx.handles[i]; i++) ;
    i = 0; while (i < 5 && !gfx.handles[i]) i++;
    printf("D-VFB idx=%d sid=%d va=%p stride=%u\n", i, gfx.sid[i], (void *)gfx.dvaddr[i], gfx.dstride[i]);
    /* 1. solid rect with the context */
    rc = gf_draw_begin(gfx.contexts[i]); printf("D-begin rc=%d\n", rc);
    rc = gf_context_set_fgcolor_native(gfx.contexts[i], 0xFF00FF00u); printf("D-fg rc=%d\n", rc);
    rc = gf_draw_rect(gfx.contexts[i], 0, 0, 99, 99); printf("D-rect rc=%d\n", rc);
    gf_draw_flush(gfx.contexts[i]); gf_draw_finish(gfx.contexts[i]); gf_draw_end(gfx.contexts[i]);
    printf("D-after-rect px(10,10)=%08x\n", rd(&gfx, i));
    /* 2. blit from a VRAM surface (flags 0) */
    rc = gf_surface_create(&vs, gfx.dev, 100, 100, 0x1420, 0, 0); printf("D-vsurf rc=%d s=%p\n", rc, vs);
    if (!rc) { memset(&si, 0, sizeof si); gf_surface_get_info(vs, &si); printf("D-vsurf va=%p stride=%u flags=%x\n", (void *)si.vaddr, si.stride, si.flags);
        for (rc = 0; rc < 100 * 100; rc++) ((unsigned *)si.vaddr)[rc] = 0xFF123456u;
        gf_draw_begin(gfx.contexts[i]); rc = gf_draw_blit2(gfx.contexts[i], vs, 0, 0, 0, 99, 99, 200, 0); printf("D-blit-vram rc=%d\n", rc);
        gf_draw_flush(gfx.contexts[i]); gf_draw_finish(gfx.contexts[i]); gf_draw_end(gfx.contexts[i]);
        printf("D-after-vblit px(210,10)=%08x\n", *(unsigned *)(gfx.dvaddr[i] + 10 * gfx.dstride[i] + 210 * 4)); }
    /* 3. blit from the host canvas (flags 8) */
    { unsigned st; unsigned char *c = cf_lmgr_canvas(&lm, &st); int k;
      for (k = 0; k < 100; k++) { int j; for (j = 0; j < 100; j++) *(unsigned *)(c + k * st + j * 4) = 0xFF654321u; }
      gf_draw_begin(gfx.contexts[i]); rc = gf_draw_blit2(gfx.contexts[i], gfx.canvas[0], 0, 0, 0, 99, 99, 400, 0); printf("D-blit-host rc=%d\n", rc);
      gf_draw_flush(gfx.contexts[i]); gf_draw_finish(gfx.contexts[i]); gf_draw_end(gfx.contexts[i]);
      printf("D-after-hblit px(410,10)=%08x canvas px=%08x\n", *(unsigned *)(gfx.dvaddr[i] + 10 * gfx.dstride[i] + 410 * 4), *(unsigned *)(c + 10 * st + 10 * 4)); }
    printf("D-DONE\n");
    cf_lmgr_close(&lm); cf_qnx_gfx_finish(&gfx);
    return 0;
}
