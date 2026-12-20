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

#define CF_GF_FMT_BGRA8888 0x1420u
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

static int connect_(void *u) { (void)u; return lmgrComponentConnect(); }
static void disconnect_(void *u) { (void)u; lmgrComponentDisconnect(); }
static int owner_write(CfQnxGfx *q, int registered, int create)
{
    FILE *f;
    int fd, rc;
    if (!q->owner_path) return 0;
    fd = open(q->owner_path, O_WRONLY | (create ? O_CREAT | O_EXCL : O_TRUNC), 0600);
    if (fd < 0) return -1;
    f = fdopen(fd, "w");
    if (!f) { close(fd); return -1; }
    rc = fprintf(f, "CFW_GFX_OWNER_V1 %ld %d\n", (long)getpid(), registered) < 0 ? -1 : 0;
    if (fclose(f) != 0) rc = -1;
    return rc;
}
static int register_(void *u, int c, int w, int h)
{
    CfQnxGfx *q = u;
    int rc = lmgrRegisterDisplayable(c, w, h, 0);
    if (rc != 0) return rc;
    if (owner_write(q, 1, 1) != 0) {
        lmgrUnregisterDisplayable(c);
        fprintf(stderr, "could not record displayable ownership\n");
        return -1;
    }
    return 0;
}
static void unregister_(void *u, int c)
{
    CfQnxGfx *q = u;
    int rc = lmgrUnregisterDisplayable(c);
    if (rc != 0) fprintf(stderr, "unregister %d failed: %d; ownership retained for rescue\n", c, rc);
    else if (q->owner_path) {
        if (q->restore_failed) owner_write(q, 0, 0);
        else unlink(q->owner_path);
    }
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
static int show_(void *u, int c)
{
    CfQnxGfx *q = u;
    int rc = lmgrShowDisplayables(&c, 1, 0);
    if (c == 256) q->restore_failed = rc != 0;
    return rc;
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
    if (info.format != CF_GF_FMT_BGRA8888 || info.sid != (unsigned)sid ||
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
    memset(q, 0, sizeof *q); memset(&dev, 0, sizeof dev); memset(&disp, 0, sizeof disp);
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
int cf_qnx_gfx_restore(const char *owner_path)
{
    int cid = 256, rc, registered;
    long pid;
    char magic[32];
    FILE *f;
    if (!owner_path || !(f = fopen(owner_path, "r"))) return -1;
    rc = fscanf(f, "%31s %ld %d", magic, &pid, &registered);
    fclose(f);
    if (rc != 3 || strcmp(magic, "CFW_GFX_OWNER_V1") || pid <= 1 ||
        (registered != 0 && registered != 1)) return -1;
    /* Never revoke a living renderer's displayable or a different invocation. */
    if (kill((pid_t)pid, 0) == 0 || errno != ESRCH) return -1;
    if (lmgrComponentConnect() != 0) return -1;
    rc = lmgrShowDisplayables(&cid, 1, 0);
    if (rc == 0 && registered) rc = lmgrUnregisterDisplayable(CF_GFX_CID);
    lmgrComponentDisconnect();
    if (rc == 0) unlink(owner_path);
    return rc;
}
