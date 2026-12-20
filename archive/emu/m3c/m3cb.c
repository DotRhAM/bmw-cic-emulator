/* m3cb.c -- blit matrix: which source-surface kinds does gf_draw_blit2 copy under the emulator driver?
 * Prints "M3CB case=<name> create_rc=.. blit_rc=.. px=<dst pixel> expect=<value> OK|FAIL".  Final line M3CB-DONE fails=<n>. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/mman.h>
#pragma pack(1)
typedef struct { unsigned ndisplays, flags; const char *description; unsigned vendor, device; int index; long reserved[3]; } DevInfo;
typedef struct { unsigned nlayers, main_layer; unsigned short width, height; unsigned format; int refresh; long reserved[6]; } DispInfo;
typedef struct { unsigned sid; int width, height; unsigned format, stride; unsigned char *vaddr; unsigned long long paddr; int ncolors; void *colors; unsigned flags; long reserved[6]; } SI;
#pragma pack()
extern int gf_dev_attach(void **, const char *, DevInfo *);
extern int gf_display_attach(void **, void *, unsigned, DispInfo *);
extern int gf_surface_create(void **, void *, int, int, unsigned, const void *, unsigned);
extern int gf_surface_attach(void **, void *, int, int, int, unsigned, const void *, unsigned char *, unsigned);
extern SI *gf_surface_get_info(void *, SI *);
extern void gf_surface_free(void *);
extern int gf_context_create(void **);
extern int gf_context_set_surface(void *, void *);
extern int gf_draw_begin(void *); extern void gf_draw_end(void *); extern int gf_draw_flush(void *); extern int gf_draw_finish(void *);
extern int gf_draw_blit2(void *, void *, void *, int, int, int, int, int, int);
extern int gf_draw_blitscaled(void *, void *, void *, int, int, int, int, int, int, int, int);
extern int gf_draw_rect(void *, int, int, int, int);
extern unsigned gf_context_set_fgcolor_native(void *, unsigned);
static void *dev, *ctx, *dst; static SI dsi; static int fails, slot;
static unsigned dpx(int x, int y) { return *(unsigned *)(dsi.vaddr + (size_t)y * dsi.stride + x * 4); }
static void run(const char *name, int create_rc, void *src, unsigned char *data, int stride, unsigned color)
{
    int w = 64, h = 64, x, y, rc, dx = (slot % 3) * 80 + 4, dy = (slot / 3) * 70 + 4; unsigned got; SI si;
    slot++;
    if (create_rc || !src) { printf("M3CB case=%s create_rc=%d (skipped)\n", name, create_rc); return; }
    if (!data) { memset(&si, 0, sizeof si); gf_surface_get_info(src, &si); data = si.vaddr; stride = si.stride; printf("M3CB   src flags=%x stride=%u vaddr=%p\n", si.flags, si.stride, (void *)si.vaddr); }
    for (y = 0; y < h; y++) for (x = 0; x < w; x++) *(unsigned *)(data + (size_t)y * stride + x * 4) = color;
    gf_draw_begin(ctx);
    rc = gf_draw_blit2(ctx, src, 0, 0, 0, w - 1, h - 1, dx, dy);
    gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
    got = dpx(dx + 10, dy + 10);
    printf("M3CB case=%s create_rc=%d blit_rc=%d px=%08x expect=%08x %s\n", name, create_rc, rc, got, color, got == color ? "OK" : "FAIL");
    if (got != color) fails++;
}
static void create_case(const char *name, unsigned flags, unsigned color)
{
    void *s = 0; int rc = gf_surface_create(&s, dev, 64, 64, 0x1420, 0, flags);
    run(name, rc, s, 0, 0, color);
}
int main(void)
{
    DevInfo di; DispInfo si; void *disp = 0; int rc, i; void *s = 0; unsigned char *mem;
    memset(&di, 0, sizeof di); memset(&si, 0, sizeof si);
    if (gf_dev_attach(&dev, 0, &di)) { printf("M3CB-FAIL dev_attach\n"); return 1; }
    if (gf_display_attach(&disp, dev, 0, &si)) { printf("M3CB-FAIL display_attach\n"); return 1; }
    rc = gf_surface_create(&dst, dev, 320, 448, 0x1420, 0, 0); memset(&dsi, 0, sizeof dsi);
    if (rc || !gf_surface_get_info(dst, &dsi)) { printf("M3CB-FAIL dst\n"); return 1; }
    memset(dsi.vaddr, 0, (size_t)dsi.stride * 448);
    gf_context_create(&ctx); gf_context_set_surface(ctx, dst);
    printf("M3CB dst stride=%u vaddr=%p flags=%x\n", dsi.stride, (void *)dsi.vaddr, dsi.flags);
    create_case("create-flags0", 0, 0xFF111111u);
    create_case("create-flags8", 8, 0xFF222222u);
    create_case("create-flags2", 2, 0xFF333333u);
    create_case("create-flags64", 64, 0xFF444444u);
    create_case("create-flags4", 4, 0xFF4A4A4Au);
    mem = malloc(64 * 64 * 4);
    rc = gf_surface_attach(&s, dev, 64, 64, 256, 0x1420, 0, mem, 0); run("attach-malloc-f0", rc, s, mem, 256, 0xFF555555u);
    mem = malloc(64 * 64 * 4);
    rc = gf_surface_attach(&s, dev, 64, 64, 256, 0x1420, 0, mem, 1); run("attach-malloc-f1", rc, s, mem, 256, 0xFF666666u);
    { int fd = shm_open("/m3cb", O_RDWR | O_CREAT, 0600); ftruncate(fd, 65536); mem = mmap(0, 65536, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
      rc = gf_surface_attach(&s, dev, 64, 64, 256, 0x1420, 0, mem, 0); run("attach-shm", rc, s, mem, 256, 0xFF777777u); }
    /* VRAM exhaustion: allocate big surfaces until the driver runs out; libgf then falls back to HOST memory for the rest
     * (driver alloc_surface fails -> get_alloc_info -> client heap).  Blit from those fallback surfaces. */
    { void *big[16]; int n = 0, r2; SI bi;
      for (n = 0; n < 16; n++) { if (gf_surface_create(&big[n], dev, 1280, 480, 0x1420, 0, 0)) break; memset(&bi, 0, sizeof bi); gf_surface_get_info(big[n], &bi); if (n < 6 || n == 15) printf("M3CB   big[%d] vaddr=%p flags=%x\n", n, (void *)bi.vaddr, bi.flags); }
      printf("M3CB exhausted: %d big surfaces created\n", n);
      for (i = 3; i < n && i < 5; i++) { char nm[32]; snprintf(nm, sizeof nm, "host-fallback-big%d", i); run(nm, 0, big[i], 0, 0, 0xFF909090u + i); }
      r2 = gf_surface_create(&s, dev, 64, 64, 0x1420, 0, 8); run("host-fallback-small-f8", r2, s, 0, 0, 0xFFA0A0A0u);
      r2 = gf_surface_create(&s, dev, 64, 64, 0x1420, 0, 0); run("host-fallback-small-f0", r2, s, 0, 0, 0xFFB0B0B0u);
      /* scaled blit from a host-fallback source into the VRAM dst, and blits INTO a host-fallback destination */
      if (n > 6) {
        SI hi; void *c2 = 0; void *vs2 = 0; unsigned px; int dx = 4, dy = 370;
        memset(&hi, 0, sizeof hi); gf_surface_get_info(big[6], &hi);
        { int x, y; for (y = 0; y < 64; y++) for (x = 0; x < 64; x++) *(unsigned *)(hi.vaddr + (size_t)y * hi.stride + x * 4) = 0xFFC0C0C0u; }
        gf_draw_begin(ctx); rc = gf_draw_blitscaled(ctx, big[6], 0, 0, 0, 63, 63, dx, dy, dx + 31, dy + 31); gf_draw_flush(ctx); gf_draw_finish(ctx); gf_draw_end(ctx);
        px = dpx(dx + 16, dy + 16); printf("M3CB case=scaled-blit-from-host create_rc=0 blit_rc=%d px=%08x expect=ffc0c0c0 %s\n", rc, px, px == 0xFFC0C0C0u ? "OK" : "FAIL"); if (px != 0xFFC0C0C0u) fails++;
        /* host dst: blit a VRAM source into big[7] */
        if (!gf_surface_create(&vs2, dev, 64, 64, 0x1420, 0, 0)) {
          SI vi; SI di2; int x, y; memset(&vi, 0, sizeof vi); memset(&di2, 0, sizeof di2); gf_surface_get_info(vs2, &vi); gf_surface_get_info(big[7], &di2);
          for (y = 0; y < 64; y++) for (x = 0; x < 64; x++) *(unsigned *)(vi.vaddr + (size_t)y * vi.stride + x * 4) = 0xFFD0D0D0u;
          memset(di2.vaddr, 0, (size_t)di2.stride * 480);
          gf_context_create(&c2); gf_context_set_surface(c2, big[7]);
          gf_draw_begin(c2); rc = gf_draw_blit2(c2, vs2, 0, 0, 0, 63, 63, 8, 8); gf_draw_flush(c2); gf_draw_finish(c2); gf_draw_end(c2);
          px = *(unsigned *)(di2.vaddr + 20 * (size_t)di2.stride + 20 * 4);
          printf("M3CB case=blit-into-host-dst create_rc=0 blit_rc=%d px=%08x expect=ffd0d0d0 %s\n", rc, px, px == 0xFFD0D0D0u ? "OK" : "FAIL"); if (px != 0xFFD0D0D0u) fails++;
        }
      }
      for (i = 0; i < n; i++) gf_surface_free(big[i]); }
    printf("M3CB-DONE fails=%d\n", fails);
    return fails ? 1 : 0;
}
