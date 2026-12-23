#ifndef CF_GFX_LMGR_H
#define CF_GFX_LMGR_H
#include "pixels.h"
#define CF_GFX_CID 301
#define CF_GFX_MAX_BUFFERS 4
#define CF_LMGR_MAX_CANVAS 4   /* source surfaces: CPU-written (A/B for a present thread), or Android Auto's three in graphics memory */
/* Private process-local interface; never crosses the public module ABI.
 *
 * Presentation model (measured on the unit, archive/notes/DOOM-PERF-HANDOFF.md):
 * one CANVAS the CPU writes (a GF surface the driver can DMA from), and per
 * commit ONE blit of the changed rectangle into the VFB the server currently
 * hands out, then one lmgrUpdateVfb. The server double-buffers (the VFB sid
 * alternates per update), so a buffer that never received a full frame gets
 * the whole canvas on its first commit.
 *
 * Up to CF_LMGR_MAX_CANVAS canvases may exist (cf_lmgr_add_canvas); every
 * commit names the canvas it sends from. A VFB that has never received a whole
 * canvas gets the whole of THAT canvas, so all canvases must agree outside the
 * rectangles callers commit (Doom: the same opaque-black border in each).
 *
 * THREADS: the layermanager client keeps its connection in a PER-THREAD
 * control block (SCREENSHOT-FEASIBILITY.md: another thread gets rc 4), so
 * every cf_lmgr_* call for one CfLmgr must come from the thread that opened
 * it. Other threads may only write canvas memory. */
typedef struct {
    int (*connect)(void *);
    void (*disconnect)(void *);
    int (*register_view)(void *, int cid, int w, int h);
    void (*unregister_view)(void *, int cid);
    int (*get_vfb)(void *, int cid, int out[3]);
    /* Map a VFB sid as a blit target. 0 ok, 1 unsupported surface, -1 fatal. */
    int (*map)(void *, int sid, int *w, int *h);
    void (*unmap)(void *, int sid);
    /* Allocate canvas number idx (w x h BGRA8888); fills pixels/stride/size. */
    int (*canvas)(void *, int idx, int w, int h, CfGfxSurface *out);
    /* Rectangle of canvas idx -> same rectangle of VFB sid; returns when complete. */
    int (*blit)(void *, int idx, int sid, int x, int y, int w, int h);
    int (*update)(void *, int cid);
    /* Show CID alone; 0 without doing it while the rear-view camera has priority (qnx_backend.c show_). */
    int (*show)(void *, int cid);
} CfLmgrOps;
typedef struct {
    const CfLmgrOps *ops;
    void *user;
    int connected, registered, show_attempted, width, height, count;
    int sid[CF_GFX_MAX_BUFFERS];
    int full[CF_GFX_MAX_BUFFERS];   /* buffer has received a whole canvas */
    int cur;                        /* sid the server hands out next, -1 unknown */
    int ncanvas;
    CfGfxSurface canvas[CF_LMGR_MAX_CANVAS];
    unsigned long reasserts, reassert_fails;   /* cf_lmgr_reassert calls / rc != 0 */
    int reassert_rc;                           /* last non-zero rc */
} CfLmgr;
/* Connect, register, create canvas 0 (zero-filled), learn the first VFB. */
int cf_lmgr_open(CfLmgr *, const CfLmgrOps *, void *, int, int);
/* Create the next canvas (zero-filled). Returns its index, or -1. */
int cf_lmgr_add_canvas(CfLmgr *);
/* Canvas idx: write pixels there, then commit the rectangle you changed. */
unsigned char *cf_lmgr_canvas_at(CfLmgr *, int idx, unsigned *stride);
int cf_lmgr_commit_from(CfLmgr *, int idx, int x, int y, int w, int h);
/* Canvas 0 forms of the two calls above. */
unsigned char *cf_lmgr_canvas(CfLmgr *, unsigned *stride);
int cf_lmgr_commit(CfLmgr *, int x, int y, int w, int h);
/* Ask the server to show our displayable again (the HMI takes the screen when
 * it handles a hard key). No-op returning 0 before the first commit showed it.
 * Left out while the rear-view camera is on, so calling it regularly is also what brings our screen back afterwards.
 * Counts calls and failures in reasserts / reassert_fails; returns show's rc.
 * The caller decides how often (lmgrShowDisplayables costs 5-17 ms). */
int cf_lmgr_reassert(CfLmgr *);
/* Convenience: copy a tightly packed full frame into the canvas, commit all. */
int cf_lmgr_present(CfLmgr *, const unsigned char *, size_t);
/* Convenience: copy a rectangle (src = its top-left, rows stride apart), commit it. */
int cf_lmgr_present_rect(CfLmgr *, const unsigned char *, unsigned, int, int, int, int);
int cf_lmgr_close(CfLmgr *);
#endif
