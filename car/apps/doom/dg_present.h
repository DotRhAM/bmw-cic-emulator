#ifndef DG_PRESENT_H
#define DG_PRESENT_H
/* dg_present -- two-canvas render/present pipeline with ONE present thread.
 *
 * The render thread (Doom's main thread) scales frame N+1 into one canvas
 * while the present thread transfers frame N from the other one. The present
 * thread is the ONLY thread that runs the ops below: the layermanager client
 * keeps its connection per thread (lmgr.h), so setup (connect, register,
 * canvases), every commit, re-assert, and teardown (show 256 + unregister)
 * all happen there. The render thread only writes canvas memory between
 * dg_present_acquire() and dg_present_submit().
 *
 * Canvas life cycle: FREE -> (acquire) RENDER -> (submit) READY -> BUSY
 * (present thread commits it) -> FREE. The render thread waits only when no
 * canvas is FREE, i.e. both are in flight.
 *
 * Shutdown: dg_present_stop() asks the thread to stop and joins it; the thread
 * runs teardown before it exits, so once stop returns the display is back.
 * The thread also tears down on its own after max_fails consecutive present
 * failures, and when *ext_stop (set by a signal handler) stays raised for
 * grace_ms without the render thread calling stop: then it calls
 * ops->abandon(), which in production must terminate the process.
 */
#include <stdint.h>
#include <signal.h>
#include <pthread.h>

#define DG_PRESENT_NCANVAS 2

typedef struct {
    /* present thread: take the display, create DG_PRESENT_NCANVAS canvases.
     * 0 = ready. On failure the thread still calls teardown. */
    int (*setup)(void *user);
    /* present thread: commit canvas idx (frame number, snapshot request). */
    int (*present)(void *user, int idx, unsigned long frame, int snap);
    /* present thread: show our displayable again. Returns its rc. */
    int (*reassert)(void *user);
    /* present thread: give the display back. Must be safe after a partial
     * setup and must not exit the process. Called exactly once. */
    void (*teardown)(void *user);
    /* present thread, after teardown, when the render thread ignored ext_stop
     * for grace_ms. Production: log and _exit(). May return (tests). */
    void (*abandon)(void *user);
    uint32_t (*clock)(void);     /* monotonic-ish milliseconds */
} DgPresentOps;

typedef struct {
    const DgPresentOps *ops;
    void *user;
    unsigned reassert_ms;        /* 0 = never re-assert */
    unsigned grace_ms;           /* ext_stop -> abandon delay; 0 = never */
    unsigned max_fails;          /* consecutive present failures before teardown */
    int prio_delta;              /* present thread priority vs. the creator (0 = inherit) */
    volatile sig_atomic_t *ext_stop;   /* may be NULL */

    /* ---- private ---- */
    pthread_t th;
    pthread_mutex_t mu;
    pthread_cond_t cv;
    int inited, started, joined;
    int phase;                   /* 0 starting, 1 running, 2 closing, 3 done */
    int setup_rc;
    int stop_req, failed, abandoned, torn;
    int state[DG_PRESENT_NCANVAS];
    unsigned long frame[DG_PRESENT_NCANVAS];
    int snap[DG_PRESENT_NCANVAS];

    /* ---- statistics (read after stop, or racy-but-harmless while running) */
    unsigned long presented, present_fails;
    unsigned long present_sum; unsigned present_max, present_last;  /* ms */
    unsigned long waits, wait_sum; unsigned wait_max;               /* render thread */
    unsigned long reasserts, reassert_fails;
    int reassert_rc;
} DgPresent;

/* Start the present thread and wait until setup finished. 0 = running;
 * -1 = setup failed (thread already tore down and was joined). */
int dg_present_start(DgPresent *p);

/* Render thread: a FREE canvas index, waiting while both are in flight.
 * -1 when the present thread is no longer running (failed / stopped), or
 * when *ext_stop is raised while waiting. *waited_ms gets the wait. */
int dg_present_acquire(DgPresent *p, unsigned *waited_ms);

/* Render thread: canvas idx is completely written; queue it. */
void dg_present_submit(DgPresent *p, int idx, unsigned long frame, int snap);

/* Stop, wait for teardown, join. Idempotent; safe before start and after a
 * failed start. Called on the present thread itself (exit() from inside an
 * op), it runs teardown there instead of joining. */
void dg_present_stop(DgPresent *p);

/* 1 while the present thread runs its loop. */
int dg_present_alive(DgPresent *p);

#endif
