/* m3gf.c -- M3a: our own libgf client for the emulated display (io-display + devg-smi5xx on QEMU's SM501).
 *
 *   m3gf probe          device/display/layer inventory (what gf_* report), no drawing
 *   m3gf draw [secs]    colour bars + pattern on the main layer, then hold <secs> (default 3600)
 *
 * Declarations are the ones the project already recovered from the car's libgf.so.1
 * (docs/GF-API-PROTOTYPES.md, out/gfx/qnx_backend.c).  Linked against a link-only stub
 * with SONAME libgf.so.1; at runtime the car's real libgf.so.1 binds (emu/carfs/ifs/libgf.so.1).
 * Everything printed is prefixed "M3GF " so the host runner can grep it.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>
#include <unistd.h>

#define FMT_PAL8     0x0808u
#define FMT_RGB565   0x1310u
#define FMT_RGB888   0x1018u
#define FMT_ARGB8888 0x1420u
#define FMT_ARGB1555 0x1710u

#pragma pack(1)
typedef struct {
    unsigned ndisplays, flags;
    const char *description;
    unsigned vendor, device;
    int index;
    long reserved[3];
} DevInfo;
typedef struct {
    unsigned nlayers, main_layer;
    unsigned short width, height;
    unsigned format;
    int refresh;
    long reserved[6];
} DispInfo;
typedef struct {
    unsigned sid;
    int width, height;
    unsigned format, stride;
    unsigned char *vaddr;
    unsigned long long paddr;
    int ncolors;
    void *colors;
    unsigned flags;
    long reserved[6];
} SurfInfo;
#pragma pack()
typedef char chk_vaddr[(offsetof(SurfInfo, vaddr) == 20) ? 1 : -1];
typedef char chk_flags[(offsetof(SurfInfo, flags) == 40) ? 1 : -1];

extern int  gf_dev_attach(void **, const char *, DevInfo *);
extern void gf_dev_detach(void *);
extern int  gf_display_attach(void **, void *, unsigned, DispInfo *);
extern void gf_display_detach(void *);
extern int  gf_display_get_layer_order(void *, unsigned, void *);
extern int  gf_layer_attach(void **, void *, unsigned, unsigned);
extern void gf_layer_detach(void *);
extern int  gf_layer_query(void *, unsigned, void *);
extern int  gf_layer_query_state(void *, unsigned char *);
extern void gf_layer_enable(void *);
extern void gf_layer_disable(void *);
extern void gf_layer_set_surfaces(void *, void **, unsigned);
extern void gf_layer_set_src_viewport(void *, int, int, int, int);
extern void gf_layer_set_dst_viewport(void *, int, int, int, int);
extern int  gf_layer_update(void *, unsigned);
extern int  gf_surface_create(void **, void *, int, int, unsigned, const void *, unsigned);
extern SurfInfo *gf_surface_get_info(void *, SurfInfo *);
extern void gf_surface_free(void *);

static unsigned rd32(const unsigned char *p)
{
    return p[0] | (p[1] << 8) | (p[2] << 16) | ((unsigned)p[3] << 24);
}

static void say(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
#include <stdarg.h>
static void say(const char *fmt, ...)
{
    va_list ap;
    printf("M3GF ");
    va_start(ap, fmt); vprintf(fmt, ap); va_end(ap);
    printf("\n"); fflush(stdout);
}

/* ---- the test pattern (all values are 0xAARRGGBB, opaque) ---------------------------------
 * Frame layout, W x H:
 *   rows [0, 8)            : 2-px white border all round (top/bottom/left/right 2 px)
 *   8 vertical colour bars, each W/8 wide, rows [16, H-96): white, yellow, cyan, green,
 *                           magenta, red, blue, black
 *   rows [H-96, H-48)      : horizontal gradient: x -> grey level (x*255/(W-1))
 *   rows [H-48, H-16)      : 4 solid blocks of W/4: 0x102030, 0x405060, 0x8090a0, 0xf0e0d0
 *   everything else        : 0x202020 (dark grey)
 * m3-run.py checks the same table at sample points; keep both in sync. */
static const unsigned bars[8] = {
    0xFFFFFFFFu, 0xFFFFFF00u, 0xFF00FFFFu, 0xFF00FF00u,
    0xFFFF00FFu, 0xFFFF0000u, 0xFF0000FFu, 0xFF000000u
};
static const unsigned blocks[4] = { 0xFF102030u, 0xFF405060u, 0xFF8090A0u, 0xFFF0E0D0u };

static unsigned pixel_at(int x, int y, int W, int H)
{
    if (x < 2 || y < 2 || x >= W - 2 || y >= H - 2) return 0xFFFFFFFFu;
    if (y >= 16 && y < H - 96) return bars[x * 8 / W];
    if (y >= H - 96 && y < H - 48) { unsigned g = x * 255 / (W - 1); return 0xFF000000u | (g << 16) | (g << 8) | g; }
    if (y >= H - 48 && y < H - 16) return blocks[x * 4 / W];
    return 0xFF202020u;
}

static unsigned conv(unsigned argb, unsigned fmt)
{
    unsigned r = (argb >> 16) & 255, g = (argb >> 8) & 255, b = argb & 255;
    if (fmt == FMT_RGB565) return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3);
    return argb;
}

static void fill(unsigned char *base, unsigned stride, int W, int H, unsigned fmt)
{
    int x, y;
    for (y = 0; y < H; y++) {
        unsigned char *row = base + (unsigned)y * stride;
        for (x = 0; x < W; x++) {
            unsigned v = conv(pixel_at(x, y, W, H), fmt);
            if (fmt == FMT_RGB565) ((unsigned short *)row)[x] = (unsigned short)v;
            else ((unsigned *)row)[x] = v;
        }
    }
}

static const char *fmtname(unsigned f)
{
    switch (f) {
    case FMT_PAL8: return "pal8"; case FMT_RGB565: return "rgb565"; case FMT_RGB888: return "rgb888";
    case FMT_ARGB8888: return "argb8888"; case FMT_ARGB1555: return "argb1555"; default: return "?";
    }
}

int main(int argc, char **argv)
{
    int probe = (argc < 2 || !strcmp(argv[1], "probe"));
    int hold = (argc > 2) ? atoi(argv[2]) : 3600;
    void *dev = 0, *disp = 0, *layer = 0, *surf = 0;
    DevInfo di; DispInfo si; SurfInfo info;
    unsigned i, sel, nl;
    int rc, W, H;
    unsigned fmt = 0;

    memset(&di, 0, sizeof di); memset(&si, 0, sizeof si); memset(&info, 0, sizeof info);
    rc = gf_dev_attach(&dev, (const char *)0, &di);
    say("dev_attach rc=%d ndisplays=%u flags=0x%x vendor=0x%04x device=0x%04x index=%d", rc, di.ndisplays, di.flags, di.vendor, di.device, di.index);
    if (rc) return 1;
    rc = gf_display_attach(&disp, dev, 0, &si);
    say("display_attach rc=%d nlayers=%u main_layer=%u size=%ux%u format=0x%x(%s) refresh=%d", rc, si.nlayers, si.main_layer, si.width, si.height, si.format, fmtname(si.format), si.refresh);
    if (rc) return 2;
    W = si.width; H = si.height; nl = si.nlayers;
    {
        unsigned order[32]; memset(order, 0, sizeof order);
        rc = gf_display_get_layer_order(disp, nl > 32 ? 32 : nl, order);
        say("layer_order rc=%d: %u %u %u %u %u %u %u %u", rc, order[0], order[1], order[2], order[3], order[4], order[5], order[6], order[7]);
    }
    for (i = 0; i < nl && i < 16; i++) {
        unsigned char st[96]; void *l = 0; unsigned fl[16]; int n = 0;
        rc = gf_layer_attach(&l, disp, i, 0);
        if (rc) { say("layer %u attach rc=%d", i, rc); continue; }
        for (sel = 0; sel < 16; sel++) {
            unsigned f[64]; int k;
            memset(f, 0xAA, sizeof f);
            rc = gf_layer_query(l, sel, f);       /* writes a struct larger than the 4 bytes docs/GF-API-PROTOTYPES.md assumed */
            say("layer %u query[%u] rc=%d fmt=0x%x(%s)", i, sel, rc, f[0], fmtname(f[0]));
            for (k = 0; k < 64 && f[k] != 0xAAAAAAAAu; k += 8) say("  q[%d..] %08x %08x %08x %08x %08x %08x %08x %08x", k, f[k], f[k+1], f[k+2], f[k+3], f[k+4], f[k+5], f[k+6], f[k+7]);
            if (rc) break;
            fl[n++] = f[0];
        }
        say("layer %u: %d formats", i, n);
        memset(st, 0, sizeof st);
        rc = gf_layer_query_state(l, st);
        say("layer %u state rc=%d fmt=0x%x en=%u src=%d,%d,%d,%d dst=%d,%d,%d,%d", i, rc, rd32(st), rd32(st + 4),
            (int)rd32(st + 32), (int)rd32(st + 36), (int)rd32(st + 40), (int)rd32(st + 44),
            (int)rd32(st + 48), (int)rd32(st + 52), (int)rd32(st + 56), (int)rd32(st + 60));
        gf_layer_detach(l);
    }
    if (probe) { gf_display_detach(disp); gf_dev_detach(dev); say("probe done"); return 0; }

    /* ---- draw on the main layer ---- */
    rc = gf_layer_attach(&layer, disp, si.main_layer, 0);
    say("main layer %u attach rc=%d", si.main_layer, rc);
    if (rc) return 3;
    {
        unsigned q[64]; unsigned f0;
        memset(q, 0, sizeof q);
        gf_layer_query(layer, 0, q);          /* struct larger than 4 bytes: see probe output */
        f0 = q[0];
        fmt = (f0 == FMT_RGB565 || f0 == FMT_ARGB8888) ? f0 : si.format;
        if (getenv("M3_FMT")) fmt = strtoul(getenv("M3_FMT"), 0, 0);
    }
    rc = gf_surface_create(&surf, dev, W, H, fmt, 0, 0);
    say("surface_create %dx%d fmt=0x%x(%s) rc=%d", W, H, fmt, fmtname(fmt), rc);
    if (rc) return 4;
    if (!gf_surface_get_info(surf, &info) || !info.vaddr) { say("surface_get_info failed"); return 5; }
    { unsigned *w = (unsigned *)&info; int k; for (k = 0; k < 16; k += 8) say("surfinfo[%d..] %08x %08x %08x %08x %08x %08x %08x %08x", k, w[k], w[k+1], w[k+2], w[k+3], w[k+4], w[k+5], w[k+6], w[k+7]); }
    say("surface sid=%u %dx%d fmt=0x%x stride=%u vaddr=%p paddr=0x%llx flags=0x%x", info.sid, info.width, info.height, info.format, info.stride, (void *)info.vaddr, info.paddr, info.flags);
    fill(info.vaddr, info.stride, W, H, fmt);
    say("filled");
    gf_layer_set_surfaces(layer, &surf, 1);
    gf_layer_set_src_viewport(layer, 0, 0, W - 1, H - 1);
    gf_layer_set_dst_viewport(layer, 0, 0, W - 1, H - 1);
    gf_layer_enable(layer);
    rc = gf_layer_update(layer, 0);
    say("layer_update rc=%d", rc);
    say("DRAWN %dx%d fmt=0x%x", W, H, fmt);
    while (hold-- > 0) sleep(1);
    gf_layer_disable(layer);
    gf_layer_update(layer, 0);
    gf_layer_detach(layer);
    gf_surface_free(surf);
    gf_display_detach(disp);
    gf_dev_detach(dev);
    return 0;
}
