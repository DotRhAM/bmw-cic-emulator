/* m3cc.c -- layermanager client displayable for the compositor test (several instances, different cids).
 *   m3cc <cid> <w> <h> <dstx> <dsty> <host|direct> <argb colour> <hold secs> [show cid list, e.g. 301,302]
 * Registers displayable <cid> (w x h), sets its destination viewport to (dstx,dsty,w,h) on display 0, fills the
 * VFBs the server hands out (host = blit from a gf_surface_attach'ed client-memory surface, i.e. the HmiMain-style
 * host-surface blit; direct = CPU writes into the mapped VFB), lmgrUpdateVfb, lmgrShowDisplayables.
 * Prints M3CC-DRAWN cid=<cid> and creates /dev/shmem/cc<cid>.done. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#pragma pack(1)
typedef struct { unsigned ndisplays, flags; const char *description; unsigned vendor, device; int index; long reserved[3]; } DevInfo;
typedef struct { unsigned nlayers, main_layer; unsigned short width, height; unsigned format; int refresh; long reserved[6]; } DispInfo;
typedef struct { unsigned sid; int width, height; unsigned format, stride; unsigned char *vaddr; unsigned long long paddr; int ncolors; void *colors; unsigned flags; long reserved[6]; } SI;
#pragma pack()
extern int gf_dev_attach(void **, const char *, DevInfo *);
extern int gf_display_attach(void **, void *, unsigned, DispInfo *);
extern int gf_surface_attach(void **, void *, int, int, int, unsigned, const void *, unsigned char *, unsigned);
extern int gf_surface_attach_by_sid(void **, void *, unsigned);
extern SI *gf_surface_get_info(void *, SI *);
extern int gf_context_create(void **);
extern int gf_context_set_surface(void *, void *);
extern int gf_draw_begin(void *); extern void gf_draw_end(void *); extern int gf_draw_flush(void *); extern int gf_draw_finish(void *);
extern int gf_draw_blit2(void *, void *, void *, int, int, int, int, int, int);
extern int lmgrComponentConnect(void);
extern int lmgrRegisterDisplayable(int, int, int, int);
extern int lmgrGetVfb(int, int[3]);
extern int lmgrUpdateVfb(int);
extern int lmgrShowDisplayables(int *, int, int);
extern int lmgrSetDestinationViewport(int, int, int, int, int, int);
int main(int argc, char **argv)
{
    int cid, w, h, dx, dy, host, iter, rc, hold; unsigned color, *pix; void *dev = 0, *disp = 0, *hs = 0, *vs = 0, *ctx = 0;
    DevInfo di; DispInfo si; unsigned char *mem; int shown = 0;
    int showl[8], nshow = 0;
    if (argc < 9) { printf("M3CC-FAIL usage\n"); return 1; }
    if (argc > 9) { char *t = strtok(argv[9], ","); while (t && nshow < 8) { showl[nshow++] = atoi(t); t = strtok(0, ","); } }
    cid = atoi(argv[1]); w = atoi(argv[2]); h = atoi(argv[3]); dx = atoi(argv[4]); dy = atoi(argv[5]);
    host = !strcmp(argv[6], "host"); color = strtoul(argv[7], 0, 0); hold = atoi(argv[8]);
    memset(&di, 0, sizeof di); memset(&si, 0, sizeof si);
    if (gf_dev_attach(&dev, 0, &di) || gf_display_attach(&disp, dev, 0, &si)) { printf("M3CC-FAIL gf attach cid=%d\n", cid); return 1; }
    rc = lmgrComponentConnect(); if (rc) { printf("M3CC-FAIL connect rc=%d\n", rc); return 1; }
    rc = lmgrRegisterDisplayable(cid, w, h, 0); printf("M3CC cid=%d register rc=%d\n", cid, rc); if (rc) return 1;
    rc = lmgrSetDestinationViewport(cid, dx, dy, w, h, 0); printf("M3CC cid=%d dst viewport (%d,%d,%d,%d) rc=%d\n", cid, dx, dy, w, h, rc);
    mem = malloc((size_t)w * h * 4);
    if (host) { rc = gf_surface_attach(&hs, dev, w, h, w * 4, 0x1420, 0, mem, 0); printf("M3CC cid=%d host surface attach rc=%d\n", cid, rc); if (rc) return 1; }
    gf_context_create(&ctx);
    for (iter = 0; iter < 3; iter++) {     /* the server double-buffers: touch both VFBs */
        int v[3] = { -1, -1, -1 }; SI vi; int x, y; unsigned char *dst; unsigned stride;
        rc = lmgrGetVfb(cid, v); if (rc || v[0] < 0) { printf("M3CC-FAIL getvfb cid=%d rc=%d\n", cid, rc); return 1; }
        if (vs) ;                            /* previous handle leaks on purpose: tiny test */
        rc = gf_surface_attach_by_sid(&vs, dev, (unsigned)v[0]); memset(&vi, 0, sizeof vi);
        if (rc || !gf_surface_get_info(vs, &vi) || !vi.vaddr) { printf("M3CC-FAIL attach vfb sid=%d rc=%d\n", v[0], rc); return 1; }
        printf("M3CC cid=%d iter=%d vfb sid=%d %dx%d stride=%u\n", cid, iter, v[0], vi.width, vi.height, vi.stride);
        if (host) {
            for (y = 0; y < h; y++) { pix = (unsigned *)(mem + (size_t)y * w * 4); for (x = 0; x < w; x++) pix[x] = (x < w / 2) ? color : (color ^ 0x00202020u); }
            gf_context_set_surface(ctx, vs);
            gf_draw_begin(ctx); rc = gf_draw_blit2(ctx, hs, 0, 0, 0, w - 1, h - 1, 0, 0); gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
            if (rc) printf("M3CC cid=%d blit rc=%d\n", cid, rc);
        } else {
            dst = vi.vaddr; stride = vi.stride;
            for (y = 0; y < h; y++) { pix = (unsigned *)(dst + (size_t)y * stride); for (x = 0; x < w; x++) pix[x] = (x < w / 2) ? color : (color ^ 0x00202020u); }
        }
        rc = lmgrUpdateVfb(cid); if (rc) printf("M3CC cid=%d update rc=%d\n", cid, rc);
        if (!shown) { shown = 1; if (!nshow) { showl[0] = cid; nshow = 1; } rc = lmgrShowDisplayables(showl, nshow, 0); printf("M3CC cid=%d show(%d cids) rc=%d\n", cid, nshow, rc); }
    }
    { char p[64]; int fd; snprintf(p, sizeof p, "/dev/shmem/cc%d.done", cid); fd = open(p, O_WRONLY | O_CREAT, 0666); if (fd >= 0) close(fd); }
    printf("M3CC-DRAWN cid=%d\n", cid); fflush(stdout);
    sleep(hold);
    return 0;
}
