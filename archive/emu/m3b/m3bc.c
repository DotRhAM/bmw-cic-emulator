/* m3bc.c -- M3b layermanager client for the emulator: connect to the car's layermanager, register displayable
 * cid 301 (1280x480), draw the M3a test pattern into the canvas, blit into the VFB, lmgrUpdateVfb + lmgrShowDisplayables.
 * Reuses out/gfx/{lmgr.c,qnx_backend.c,pixels.c} (the car-tested client path).  Prints M3BC-* progress lines. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "lmgr.h"
#include "qnx_backend.h"

extern int lmgrGetVfb(int, int[3]);
static int lmgrGetVfbDbg(int v[3]) { return lmgrGetVfb(CF_GFX_CID, v); }
static const unsigned bars[8] = { 0xFFFFFFFFu, 0xFFFFFF00u, 0xFF00FFFFu, 0xFF00FF00u, 0xFFFF00FFu, 0xFFFF0000u, 0xFF0000FFu, 0xFF000000u };
static const unsigned blocks[4] = { 0xFF102030u, 0xFF405060u, 0xFF8090A0u, 0xFFF0E0D0u };
static unsigned pixel_at(int x, int y, int W, int H)
{
    if (x < 2 || y < 2 || x >= W - 2 || y >= H - 2) return 0xFFFFFFFFu;
    if (y >= 16 && y < H - 96) return bars[x * 8 / W];
    if (y >= H - 96 && y < H - 48) { unsigned g = x * 255 / (W - 1); return 0xFF000000u | (g << 16) | (g << 8) | g; }
    if (y >= H - 48 && y < H - 16) return blocks[x * 4 / W];
    return 0xFF202020u;
}
int main(int argc, char **argv)
{
    CfQnxGfx gfx; CfLmgr lm; int dw = 0, dh = 0, x, y, rc, hold = argc > 1 ? atoi(argv[1]) : 30;
    unsigned stride; unsigned char *c;
    memset(&gfx, 0, sizeof gfx); memset(&lm, 0, sizeof lm);
    if (cf_qnx_gfx_init(&gfx, &dw, &dh) != 0) { printf("M3BC-FAIL gfx_init\n"); return 1; }
    printf("M3BC-GFX display %dx%d\n", dw, dh);
    if (cf_lmgr_open(&lm, &cf_qnx_lmgr_ops, &gfx, dw, dh) != 0) { printf("M3BC-FAIL lmgr_open\n"); cf_qnx_gfx_finish(&gfx); return 1; }
    printf("M3BC-OPEN registered %dx%d buffers=%d\n", dw, dh, lm.count);
    c = cf_lmgr_canvas(&lm, &stride);
    if (!c) { printf("M3BC-FAIL canvas\n"); return 1; }
    /* the canvas holds the car's layer word 0xRRGGBBAA (Doom's layout, PROVEN-HW; LEDGER B44): rotate the 0xAARRGGBB pattern left by 8 */
    for (y = 0; y < dh; y++) for (x = 0; x < dw; x++) { unsigned v = pixel_at(x, y, dw, dh); *(unsigned *)(c + (size_t)y * stride + (size_t)x * 4) = v << 8 | v >> 24; }
    { int i; for (i = 0; i < lm.count; i++) printf("M3BC-VFB%d sid=%d cur=%d\n", i, lm.sid[i], lm.cur); }
    rc = cf_lmgr_commit(&lm, 0, 0, dw, dh);
    { int v[3] = {-1,-1,-1}, i, r2 = lmgrGetVfbDbg(v);
      printf("M3BC-GETVFB-AFTER rc=%d sid=%d %d %d count=%d\n", r2, v[0], v[1], v[2], lm.count);
      for (i = 0; i < 4; i++) { unsigned char *va; unsigned st; int w, h; int sid = (i == 0) ? v[0] : lm.sid[i - 1];
        if (sid >= 0 && cf_qnx_gfx_vfb_direct(&gfx, sid, &va, &st, &w, &h) == 0)
            printf("M3BC-VFBPX sid=%d %dx%d stride=%u va=%p px(80,20)=%08x px(80,240)=%08x\n", sid, w, h, st, (void *)va, *(unsigned *)(va + 20 * st + 80 * 4), *(unsigned *)(va + 240 * st + 80 * 4)); } }
    printf("M3BC-COMMIT rc=%d\n", rc);
    if (rc == 0) { printf("M3BC-DRAWN %dx%d\n", dw, dh); fflush(stdout); sleep(hold); }
    cf_lmgr_close(&lm); cf_qnx_gfx_finish(&gfx);
    printf("M3BC-DONE\n");
    return rc ? 1 : 0;
}
