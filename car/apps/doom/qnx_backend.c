/* Private CIC SH4 declarations, not the later QNX/ARM surface layout.
 * Offsets verified in local libgf.so.1 gf_surface_get_info @0x12d40.
 *
 * Presentation (measured on the unit, archive/notes/DOOM-PERF-HANDOFF.md):
 *   canvas = gf_surface_create(w, h, BGRA, flags=8): host memory the driver
 *            moves to VRAM at ~38 MB/s (full 1280x480 frame ~64 ms), with
 *            correct pixels on readback. The previous staging (uncached
 *            MAP_PHYS memory wrapped by gf_surface_attach) forced a software
 *            copy at ~4.4 MB/s and was paid once per VFB -- the old 1.1 s.
 *   blit   = gf_draw_blit2 canvas -> the one VFB the server hands out.
 *   update = lmgrUpdateVfb (13-17 ms).
 */
#include "qnx_backend.h"
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <unistd.h>
#include "caplook.h"

#define CF_GF_FMT_BGRA8888 0x1420u
#define CF_GF_FMT_ARGB1555 0x1510u      /* what the server hands out for LMGR_16BIT */
#define LMGR_16BIT 0x40                 /* lmgrRegisterDisplayable flag (layermanager 0x8054f18; docs/research/LEDGER.md 2026-12-23) */
#define CF_GF_SURFACE_FLAGS_CANVAS 8u   /* host, DMA-able: proven fast on the unit */

#pragma pack(1)
typedef struct {
    unsigned ndisplays, flags;
    const char *description;
    unsigned vendor, device;
    int index;
    long reserved[3];
} CfGfDeviceInfo;
typedef struct {
    unsigned nlayers, main_layer;
    unsigned short width, height;
    unsigned format;
    int refresh;
    long reserved[6];
} CfGfDisplayInfo;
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
} CfGfSurfaceInfo;
#pragma pack()
#ifndef CICFW_GFX_HOST_TEST
typedef char cf_gf_sh4_pointer[(sizeof(void *) == 4) ? 1 : -1];
typedef char cf_gf_vaddr_offset[(offsetof(CfGfSurfaceInfo, vaddr) == 20) ? 1 : -1];
typedef char cf_gf_flags_offset[(offsetof(CfGfSurfaceInfo, flags) == 40) ? 1 : -1];
#endif

extern int gf_dev_attach(void **, const char *, CfGfDeviceInfo *);
extern void gf_dev_detach(void *);
extern int gf_display_attach(void **, void *, unsigned, CfGfDisplayInfo *);
extern void gf_display_detach(void *);
extern int gf_surface_attach_by_sid(void **, void *, unsigned);
extern CfGfSurfaceInfo *gf_surface_get_info(void *, CfGfSurfaceInfo *);
extern void gf_surface_free(void *);
extern int gf_context_create(void **);
extern void gf_context_free(void *);
extern int gf_context_set_surface(void *, void *);
extern int gf_draw_begin(void *);
extern void gf_draw_end(void *);
extern int gf_draw_finish(void *);
extern int gf_surface_create(void **, void *, int, int, unsigned, const void *, unsigned);
extern int gf_draw_flush(void *);
extern int gf_draw_blit2(void *, void *, void *, int, int, int, int, int, int);
#include <time.h>
extern int lmgrComponentConnect(void);
extern int lmgrComponentDisconnect(void);
extern int lmgrRegisterDisplayable(int, int, int, int);
extern int lmgrUnregisterDisplayable(int);
extern int lmgrGetVfb(int, int[3]);
extern int lmgrUpdateVfb(int);
extern int lmgrShowDisplayables(int *, int, int);
extern int lmgrSetDestinationViewport(int, int, int, int, int, int);

static int connect_(void *u) { (void)u; return lmgrComponentConnect(); }
static void disconnect_(void *u) { (void)u; lmgrComponentDisconnect(); }
/* The layermanager keeps a displayable whose program was killed (PROVEN-EMU: after a kill -9 no app got a screen until the next boot).
 * So its owner's pid is recorded in RAM, and the next program that wants it first removes what a dead owner left; a living owner (Doom
 * paused) keeps it. */
#define OWNER "/dev/shmem/cicapps-screen.pid"
static void drop_stale(int c)
{
    FILE *f = fopen(OWNER, "r");
    int pid = 0;
    if (!f) return;
    if (fscanf(f, "%d", &pid) == 1 && pid > 1 && kill((pid_t)pid, 0) != 0 && errno == ESRCH) {
        fprintf(stderr, "SCREEN displayable %d of the dead pid %d removed: %d\n", c, pid, lmgrUnregisterDisplayable(c));
        unlink(OWNER);
    }
    fclose(f);
}
static int register_(void *u, int c, int w, int h)
{
    FILE *f;
    int rc;
    drop_stale(c);
    rc = lmgrRegisterDisplayable(c, w, h, ((CfQnxGfx *)u)->window16 ? LMGR_16BIT : 0);
    if (rc != 0) return rc;
    if (((CfQnxGfx *)u)->window_x && (rc = lmgrSetDestinationViewport(c, ((CfQnxGfx *)u)->window_x, 0, w, h, 0)) != 0) {
        fprintf(stderr, "SCREEN window not placed at %d: %d\n", ((CfQnxGfx *)u)->window_x, rc);
        lmgrUnregisterDisplayable(c); return rc;
    }
    if (!(f = fopen(OWNER, "w"))) fprintf(stderr, "SCREEN %s not written\n", OWNER);
    else { fprintf(f, "%d\n", (int)getpid()); fclose(f); }
    return 0;
}
static void unregister_(void *u, int c)
{
    int rc = lmgrUnregisterDisplayable(c);
    (void)u;
    if (rc != 0) fprintf(stderr, "unregister %d failed: %d\n", c, rc);
    else unlink(OWNER);
}
/* Public: the real VFB address for a sid, for diagnostics and readback
   verification (p_bench). Presentation never writes through it. */
int cf_qnx_gfx_vfb_direct(CfQnxGfx *q, int sid, unsigned char **vaddr,
                          unsigned *stride, int *w, int *h)
{
    void *handle = 0;
    CfGfSurfaceInfo info;
    int rc;
    if (!q || sid < 0) return -1;
    rc = gf_surface_attach_by_sid(&handle, q->dev, (unsigned)sid);
    if (rc != 0) return -1;
    memset(&info, 0, sizeof info);
    if (!gf_surface_get_info(handle, &info) || !info.vaddr) { gf_surface_free(handle); return -1; }
    if (vaddr)  *vaddr  = (unsigned char *)info.vaddr;
    if (stride) *stride = info.stride;
    if (w)      *w      = info.width;
    if (h)      *h      = info.height;
    gf_surface_free(handle);
    return 0;
}

static int get_(void *u, int c, int v[3])
{
    (void)u;
    return lmgrGetVfb(c, v);
}
static int idx_of(CfQnxGfx *q, int sid)
{
    int i;
    for (i = 0; i <= CF_GFX_MAX_BUFFERS; ++i) if (q->handles[i] && q->sid[i] == sid) return i;
    return -1;
}
static int blit_(void *u, int c, int sid, int x, int y, int w, int h)
{
    CfQnxGfx *q = u;
    int i = idx_of(q, sid), rc;
    if (i < 0 || c < 0 || c >= CF_LMGR_MAX_CANVAS || !q->canvas[c]) return -1;
    if (gf_draw_begin(q->contexts[i]) != 0) return -1;
    rc = gf_draw_blit2(q->contexts[i], q->canvas[c], 0, x, y, x + w - 1, y + h - 1, x, y);
    if (rc == 0) rc = gf_draw_flush(q->contexts[i]);
    if (rc == 0) rc = gf_draw_finish(q->contexts[i]);   /* complete before the flip */
    gf_draw_end(q->contexts[i]);
    if (rc != 0) fprintf(stderr, "GF blit canvas=%d sid=%d failed: %d\n", c, sid, rc);
    return rc == 0 ? 0 : -1;
}
static int update_(void *u, int c)
{
    (void)u;
    return lmgrUpdateVfb(c);
}
static int canvas_(void *u, int c, int w, int h, CfGfxSurface *s)
{
    CfQnxGfx *q = u;
    CfGfSurfaceInfo info;
    int rc;
    if (c < 0 || c >= CF_LMGR_MAX_CANVAS || q->canvas[c]) return -1;
    rc = gf_surface_create(&q->canvas[c], q->dev, w, h, CF_GF_FMT_BGRA8888, 0,
                           CF_GF_SURFACE_FLAGS_CANVAS);
    if (rc != 0 || !q->canvas[c]) {
        fprintf(stderr, "canvas %d gf_surface_create rc=%d\n", c, rc);
        q->canvas[c] = 0; return -1;
    }
    memset(&info, 0, sizeof info);
    if (!gf_surface_get_info(q->canvas[c], &info) || !info.vaddr ||
        info.width != w || info.height != h || info.stride < (unsigned)w * 4u) {
        fprintf(stderr, "canvas %d unusable (vaddr=%p %dx%d stride=%u)\n",
                c, (void *)info.vaddr, info.width, info.height, info.stride);
        gf_surface_free(q->canvas[c]); q->canvas[c] = 0; return -1;
    }
    fprintf(stderr, "canvas %d %dx%d stride=%u vaddr=%p flags=%x\n",
            c, info.width, info.height, info.stride, (void *)info.vaddr, info.flags);
    s->pixels = info.vaddr; s->width = w; s->height = h;
    s->stride = info.stride; s->format = CF_GFX_BGRA8888;
    s->capacity = (size_t)info.stride * (unsigned)h;
    return 0;
}
/* The rear-view camera (displayable 28, shown by the HMI) always wins: every call that changes what is visible is made right after a
 * look at the video capture (car/platform/caplook.h).  The app may keep drawing into its own buffers meanwhile.
 *   ours:  only while the capture is unused; after anything else only once it has been unused for CAP_FREE_MS (the HMI is still
 *          changing its own set).  State unreadable: not shown, a camera could be covered.  0 = left out, asked again by the next reassert.
 *   HMI's: not while the camera is on (cap_hmi_may_show). */
#define CAP_FREE_MS 1000
static int may_show_ours(void)
{
    static int held, last = CAP_FREE; static long since;     /* held: not shown since; since: first look that found it unused, 0 = none */
    const char *why; int st = cap_look(&why); struct timespec ts; long t;
    clock_gettime(CLOCK_MONOTONIC, &ts); t = ts.tv_sec * 1000L + ts.tv_nsec / 1000000L;
    if (st != last && st == CAP_HMI) fprintf(stderr, "SCREEN rear-view camera on: ours is not shown\n");
    if (st != last && st == CAP_ERR) fprintf(stderr, "SCREEN video capture state unknown (%s): ours is not shown\n", why);
    last = st;
    if (st != CAP_FREE) { held = 1; since = 0; return 0; }
    if (!held) return 1;
    if (!since) since = t;
    if (t - since < CAP_FREE_MS) return 0;
    held = 0;
    fprintf(stderr, "SCREEN video capture free again: ours is shown\n");
    return 1;
}
static int show_(void *u, int c)
{
    int both[2] = { CF_GFX_CID, 256 };                      /* topmost first */
    if (c == CF_GFX_CID ? !may_show_ours() : !cap_hmi_may_show()) return 0;
    if (c == CF_GFX_CID && ((CfQnxGfx *)u)->beside_hmi) return lmgrShowDisplayables(both, 2, 0);
    return lmgrShowDisplayables(&c, 1, 0);
}

static int map_(void *user, int sid, int *w, int *h)
{
    CfQnxGfx *q = user;
    CfGfSurfaceInfo info;
    void *handle = 0, *context = 0;
    int i;
    if (gf_surface_attach_by_sid(&handle, q->dev, (unsigned)sid) != 0) return 1;
    memset(&info, 0, sizeof info);
    if (!gf_surface_get_info(handle, &info)) { gf_surface_free(handle); return -1; }
    fprintf(stderr, "VFB sid=%d %dx%d format=%x stride=%u vaddr=%p\n",
            sid, info.width, info.height, info.format, info.stride, (void *)info.vaddr);
    if (info.format != (q->window16 ? CF_GF_FMT_ARGB1555 : CF_GF_FMT_BGRA8888) || info.sid != (unsigned)sid ||
        info.width < 1 || info.width > CF_GFX_MAX_WIDTH ||
        info.height < 1 || info.height > CF_GFX_MAX_HEIGHT) {
        gf_surface_free(handle); return 1;
    }
    for (i = 0; i <= CF_GFX_MAX_BUFFERS; ++i) if (!q->handles[i]) break;
    if (i > CF_GFX_MAX_BUFFERS) { gf_surface_free(handle); return -1; }
    if (gf_context_create(&context) != 0 || gf_context_set_surface(context, handle) != 0) {
        if (context) gf_context_free(context);
        gf_surface_free(handle); return -1;
    }
    q->handles[i] = handle; q->contexts[i] = context; q->sid[i] = sid;
    q->dvaddr[i] = info.vaddr; q->dstride[i] = info.stride;
    q->widths[i] = info.width; q->heights[i] = info.height;
    *w = info.width; *h = info.height;
    return 0;
}
static void unmap_(void *user, int sid)
{
    CfQnxGfx *q = user;
    int i = idx_of(q, sid);
    if (i < 0) return;
    gf_context_free(q->contexts[i]); q->contexts[i] = 0;
    gf_surface_free(q->handles[i]); q->handles[i] = 0;
}
const CfLmgrOps cf_qnx_lmgr_ops = {
    connect_, disconnect_, register_, unregister_, get_, map_, unmap_,
    canvas_, blit_, update_, show_
};
int cf_qnx_gfx_init(CfQnxGfx *q, int *w, int *h)
{
    CfGfDeviceInfo dev;
    CfGfDisplayInfo disp;
    const char *why;
    memset(q, 0, sizeof *q); memset(&dev, 0, sizeof dev); memset(&disp, 0, sizeof disp);
    if (cap_look(&why) == CAP_ERR) {     /* it would never be shown (may_show_ours): the app is told at once */
        fprintf(stderr, "SCREEN video capture state unknown (%s): no screen, a rear-view camera could be covered\n", why);
        return -1;
    }
    if (gf_dev_attach(&q->dev, (const char *)0, &dev) != 0) return -1;
    if (gf_display_attach(&q->display, q->dev, 0, &disp) != 0) {
        cf_qnx_gfx_finish(q); return -1;
    }
    *w = disp.width; *h = disp.height;
    fprintf(stderr, "CIC display %dx%d format=%x; cid=%d\n", *w, *h, disp.format, CF_GFX_CID);
    if (*w < 1 || *h < 1 || *w > CF_GFX_MAX_WIDTH || *h > CF_GFX_MAX_HEIGHT) {
        cf_qnx_gfx_finish(q); return -1;
    }
    return 0;
}
void cf_qnx_gfx_finish(CfQnxGfx *q)
{
    int i;
    for (i = 0; i <= CF_GFX_MAX_BUFFERS; ++i) if (q->handles[i]) {
        unmap_(q, q->sid[i]);
    }
    for (i = 0; i < CF_LMGR_MAX_CANVAS; ++i)
        if (q->canvas[i]) { gf_surface_free(q->canvas[i]); q->canvas[i] = 0; }
    if (q->display) { gf_display_detach(q->display); q->display = 0; }
    if (q->dev) { gf_dev_detach(q->dev); q->dev = 0; }
}
