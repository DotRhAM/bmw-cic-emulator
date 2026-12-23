#ifndef CF_GFX_QNX_BACKEND_H
#define CF_GFX_QNX_BACKEND_H
#include "lmgr.h"
/* Every function here and every cf_qnx_lmgr_ops entry makes gf_* / lmgr*
 * calls: call them from ONE thread (the one that ran cf_qnx_gfx_init and
 * cf_lmgr_open). See lmgr.h. */
typedef struct {
    void *dev, *display;
    void *handles[CF_GFX_MAX_BUFFERS + 1];      /* VFB surfaces (attach_by_sid) */
    void *contexts[CF_GFX_MAX_BUFFERS + 1];     /* one draw context per VFB */
    int widths[CF_GFX_MAX_BUFFERS + 1], heights[CF_GFX_MAX_BUFFERS + 1];
    int sid[CF_GFX_MAX_BUFFERS + 1];
    unsigned char *dvaddr[CF_GFX_MAX_BUFFERS + 1];
    unsigned dstride[CF_GFX_MAX_BUFFERS + 1];
    int window16;                               /* set after init: a 16-bit window, not a 32-bit one */
    struct { int from, to, w; } part[3]; int nparts;    /* set after init: columns of the canvas -> columns of the window (0 parts = as they are) */
    void *canvas[CF_LMGR_MAX_CANVAS];           /* gf_surface_create(flags=8) each */
} CfQnxGfx;
extern const CfLmgrOps cf_qnx_lmgr_ops;
int cf_qnx_gfx_init(CfQnxGfx *, int *, int *);
void cf_qnx_gfx_finish(CfQnxGfx *);
/* Resolve the REAL framebuffer memory for a VFB sid (diagnostics/readback).
   Fills vaddr/stride/w/h and frees the temporary surface handle; the memory
   stays owned by the display. Returns 0 on success. */
int cf_qnx_gfx_vfb_direct(CfQnxGfx *, int sid, unsigned char **vaddr,
                          unsigned *stride, int *w, int *h);
#endif
