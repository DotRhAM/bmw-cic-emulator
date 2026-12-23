/* win16copy: does a 1280x480 ARGB1555 picture reach the 16-bit window unchanged?  FILE (raw pixels) is put into a graphics memory buffer of
 * format 0x1710 and one of 0x1510, copied into the window the way naad does (hdview.c), and the window's memory is read back and compared.
 * Each is shown for 5 s.  Runs from RAM, writes nothing but the screen and OUT.1710 / OUT.1510 (the read back pixels); the camera has priority
 * (qnx_backend.c). */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
#include "qnx_backend.h"
#define W 1280
#define H 480
#pragma pack(1)
typedef struct { unsigned sid; int width, height; unsigned format, stride; unsigned char *vaddr; unsigned long long paddr; int ncolors; void *colors; unsigned flags; long reserved[6]; } Info;
#pragma pack()
extern int gf_dev_select_zone(void *, int);
extern int gf_surface_create(void **, void *, int, int, unsigned, const void *, unsigned);
extern Info *gf_surface_get_info(void *, Info *);
extern void gf_surface_free(void *);
static CfQnxGfx G; static CfLmgr L;
static unsigned short pic[W * H], back[W * H];
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000.0 + t.tv_nsec / 1e6; }
int main(int argc, char **v)
{
    static const unsigned F[2] = { 0x1710, 0x1510 };
    int fd, w, h, k, i, n, sid; char p[128];
    setvbuf(stdout, 0, _IOLBF, 0);
    if (argc < 3 || (fd = open(v[1], O_RDONLY)) < 0) { printf("win16copy FILE OUT\n"); return 1; }
    for (n = 0; n < (int)sizeof pic && (i = read(fd, (char *)pic + n, sizeof pic - n)) > 0; n += i) ;
    close(fd); if (n != sizeof pic) { printf("short file\n"); return 1; }
    if (cf_qnx_gfx_init(&G, &w, &h)) { printf("no display\n"); return 1; }
    G.window16 = 1;
    if (cf_lmgr_open(&L, &cf_qnx_lmgr_ops, &G, W, H)) { printf("no window\n"); cf_qnx_gfx_finish(&G); return 1; }
    for (k = 0; k < 2; k++) {
        void *s = 0; Info in; double t; unsigned char *va; unsigned st, bad = 0; int rc, a, b;
        gf_dev_select_zone(G.dev, 1); rc = gf_surface_create(&s, G.dev, W, H, F[k], 0, 0); gf_dev_select_zone(G.dev, 0);
        memset(&in, 0, sizeof in);
        if (rc || !s || !gf_surface_get_info(s, &in) || !in.vaddr || in.stride != W * 2) { printf("format %x refused (%d)\n", F[k], rc); if (s) gf_surface_free(s); continue; }
        for (i = 0; i < W * H / 2; i++) ((volatile unsigned *)in.vaddr)[i] = ((unsigned *)pic)[i];
        G.canvas[1] = s; L.ncanvas = 2;
        for (i = 0; i < 4; i++) { sid = L.cur; t = ms(); rc = cf_lmgr_commit_from(&L, 1, 0, 0, W, H); t = ms() - t; }
        printf("format asked %x got %x flags %x paddr %llx: commit %d, %.1f ms, window sid %d\n", F[k], in.format, in.flags, in.paddr, rc, t, sid);
        if (!cf_qnx_gfx_vfb_direct(&G, sid, &va, &st, &a, &b) && st == W * 2) {
            for (i = 0; i < W * H / 2; i++) ((unsigned *)back)[i] = ((volatile unsigned *)va)[i];
            for (i = 0; i < W * H; i++) if (pic[i] != back[i] && bad++ < 6) printf("  pixel %d,%d: %04x arrives as %04x\n", i % W, i / W, pic[i], back[i]);
            printf("RESULT %x: %u of %d pixels differ\n", F[k], bad, W * H);
            sprintf(p, "%s.%x", v[2], F[k]); if ((fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0600)) >= 0) { write(fd, back, sizeof back); close(fd); }
        } else printf("window memory not readable\n");
        sleep(5);
        G.canvas[1] = 0; L.ncanvas = 1; gf_surface_free(s);
    }
    cf_lmgr_close(&L); cf_qnx_gfx_finish(&G); return 0;
}
