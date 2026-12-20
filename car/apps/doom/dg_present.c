/* dg_present.c -- see dg_present.h. Pure pthreads + the caller's ops: no
 * device access of its own, so the same file runs in the host tests with
 * fake ops and on the unit with the layermanager ops from dg_qnx.c.
 */
#include "dg_present.h"
#include <stddef.h>
#include <sys/time.h>
#include <time.h>

#define ST_FREE   0
#define ST_RENDER 1
#define ST_READY  2
#define ST_BUSY   3

#define PH_START   0
#define PH_RUN     1
#define PH_CLOSING 2
#define PH_DONE    3

#define POLL_MS     100u          /* longest sleep before flags are re-read */
#define STACK_BYTES (256u * 1024u) /* QNX 6.3 default thread stacks are small */

static void wait_ms(DgPresent *p, unsigned ms)
{
    struct timeval tv;
    struct timespec ts;
    gettimeofday(&tv, NULL);
    ts.tv_sec = tv.tv_sec + (time_t)(ms / 1000u);
    ts.tv_nsec = (long)tv.tv_usec * 1000L + (long)(ms % 1000u) * 1000000L;
    if (ts.tv_nsec >= 1000000000L) { ts.tv_sec++; ts.tv_nsec -= 1000000000L; }
    pthread_cond_timedwait(&p->cv, &p->mu, &ts);
}

/* Oldest READY canvas (frames are submitted in order), or -1. */
static int pick(const DgPresent *p)
{
    int i, best = -1;
    for (i = 0; i < DG_PRESENT_NCANVAS; i++)
        if (p->state[i] == ST_READY && (best < 0 || p->frame[i] < p->frame[best])) best = i;
    return best;
}

/* Present thread only. */
static void teardown_once(DgPresent *p)
{
    int run;
    pthread_mutex_lock(&p->mu);
    run = !p->torn;
    p->torn = 1;
    pthread_mutex_unlock(&p->mu);
    if (run) p->ops->teardown(p->user);
}

static void *present_main(void *arg)
{
    DgPresent *p = (DgPresent *)arg;
    const DgPresentOps *o = p->ops;
    unsigned consec = 0;
    uint32_t last_re, ext_t = 0;
    int ext_seen = 0, rc;

    rc = o->setup(p->user);
    pthread_mutex_lock(&p->mu);
    p->setup_rc = rc;
    if (rc != 0) {
        p->failed = 1;
    } else {
        p->phase = PH_RUN;
        pthread_cond_broadcast(&p->cv);
        last_re = o->clock();
        for (;;) {
            int i;
            uint32_t now;
            if (p->stop_req) break;
            i = pick(p);
            if (i >= 0) {
                unsigned long f = p->frame[i];
                int sn = p->snap[i];
                uint32_t t0, dt;
                p->state[i] = ST_BUSY;
                pthread_mutex_unlock(&p->mu);
                t0 = o->clock();
                rc = o->present(p->user, i, f, sn);
                dt = o->clock() - t0;
                pthread_mutex_lock(&p->mu);
                p->state[i] = ST_FREE;
                pthread_cond_broadcast(&p->cv);
                if (rc == 0) {
                    consec = 0;
                    p->presented++;
                    p->present_sum += dt;
                    p->present_last = dt;
                    if (dt > p->present_max) p->present_max = dt;
                } else {
                    p->present_fails++;
                    if (++consec >= p->max_fails) { p->failed = 1; break; }
                }
            }
            now = o->clock();
            if (p->reassert_ms && (uint32_t)(now - last_re) >= p->reassert_ms) {
                pthread_mutex_unlock(&p->mu);
                rc = o->reassert(p->user);
                pthread_mutex_lock(&p->mu);
                p->reasserts++;
                if (rc != 0) { p->reassert_fails++; p->reassert_rc = rc; }
                last_re = now = o->clock();    /* interval counts from the end */
            }
            if (p->ext_stop && *p->ext_stop && !p->stop_req) {
                if (!ext_seen) { ext_seen = 1; ext_t = now; }
                else if (p->grace_ms && (uint32_t)(now - ext_t) >= p->grace_ms) {
                    p->abandoned = 1;
                    break;
                }
            }
            if (i < 0 && !p->stop_req) {
                unsigned ms = POLL_MS;
                if (p->reassert_ms) {
                    uint32_t due = p->reassert_ms - (uint32_t)(now - last_re);
                    if ((int32_t)due < 1) due = 1;
                    if (due < ms) ms = due;
                }
                wait_ms(p, ms);
            }
        }
    }
    p->phase = PH_CLOSING;
    pthread_cond_broadcast(&p->cv);
    pthread_mutex_unlock(&p->mu);

    teardown_once(p);                 /* the display goes back to the HMI here */

    pthread_mutex_lock(&p->mu);
    p->phase = PH_DONE;
    pthread_cond_broadcast(&p->cv);
    pthread_mutex_unlock(&p->mu);
    if (p->abandoned && o->abandon) o->abandon(p->user);
    return NULL;
}

int dg_present_start(DgPresent *p)
{
    pthread_attr_t a;
    sigset_t block, old;
    int i, rc, ok;

    if (!p->ops || !p->ops->setup || !p->ops->present || !p->ops->reassert ||
        !p->ops->teardown || !p->ops->clock || p->inited) return -1;
    if (p->max_fails < 1) p->max_fails = 1;
    if (pthread_mutex_init(&p->mu, NULL) != 0) return -1;
    if (pthread_cond_init(&p->cv, NULL) != 0) { pthread_mutex_destroy(&p->mu); return -1; }
    p->inited = 1;
    p->phase = PH_START;
    for (i = 0; i < DG_PRESENT_NCANVAS; i++) p->state[i] = ST_FREE;

    pthread_attr_init(&a);
    pthread_attr_setstacksize(&a, STACK_BYTES);
    if (p->prio_delta) {
        struct sched_param sp;
        int pol;
        if (pthread_getschedparam(pthread_self(), &pol, &sp) == 0) {
            sp.sched_priority += p->prio_delta;
            pthread_attr_setinheritsched(&a, PTHREAD_EXPLICIT_SCHED);
            pthread_attr_setschedpolicy(&a, pol);
            pthread_attr_setschedparam(&a, &sp);
        }
    }
    /* Asynchronous signals go to the render thread: its handlers only set
     * flags, and the present thread polls them. The new thread inherits the
     * blocked mask; the creator's mask is restored right after. */
    sigemptyset(&block);
    sigaddset(&block, SIGINT);  sigaddset(&block, SIGTERM);
    sigaddset(&block, SIGALRM); sigaddset(&block, SIGHUP);
    sigaddset(&block, SIGQUIT); sigaddset(&block, SIGPIPE);
    sigaddset(&block, SIGUSR1); sigaddset(&block, SIGUSR2);
    pthread_sigmask(SIG_BLOCK, &block, &old);
    rc = pthread_create(&p->th, &a, present_main, p);
    if (rc != 0 && p->prio_delta) {            /* not allowed to raise it: inherit */
        pthread_attr_setinheritsched(&a, PTHREAD_INHERIT_SCHED);
        rc = pthread_create(&p->th, &a, present_main, p);
    }
    pthread_sigmask(SIG_SETMASK, &old, NULL);
    pthread_attr_destroy(&a);
    if (rc != 0) return -1;                    /* nothing was taken */
    p->started = 1;

    pthread_mutex_lock(&p->mu);
    while (p->phase == PH_START) pthread_cond_wait(&p->cv, &p->mu);
    ok = p->phase == PH_RUN;
    pthread_mutex_unlock(&p->mu);
    if (!ok) {
        pthread_join(p->th, NULL);             /* teardown already ran */
        p->joined = 1;
        return -1;
    }
    return 0;
}

int dg_present_acquire(DgPresent *p, unsigned *waited_ms)
{
    int i, idx = -1, waited = 0;
    uint32_t t0;
    if (waited_ms) *waited_ms = 0;
    if (!p->started) return -1;
    pthread_mutex_lock(&p->mu);
    t0 = p->ops->clock();
    for (;;) {
        if (p->phase != PH_RUN || p->stop_req) break;
        for (i = 0; i < DG_PRESENT_NCANVAS; i++)
            if (p->state[i] == ST_FREE) { idx = i; break; }
        if (idx >= 0) break;
        if (p->ext_stop && *p->ext_stop) break;
        waited = 1;
        wait_ms(p, POLL_MS);
    }
    if (idx >= 0) {
        p->state[idx] = ST_RENDER;
        if (waited) {
            unsigned dt = (unsigned)(p->ops->clock() - t0);
            p->waits++;
            p->wait_sum += dt;
            if (dt > p->wait_max) p->wait_max = dt;
            if (waited_ms) *waited_ms = dt;
        }
    }
    pthread_mutex_unlock(&p->mu);
    return idx;
}

void dg_present_submit(DgPresent *p, int idx, unsigned long frame, int snap)
{
    if (!p->started || idx < 0 || idx >= DG_PRESENT_NCANVAS) return;
    pthread_mutex_lock(&p->mu);
    if (p->state[idx] == ST_RENDER) {
        p->frame[idx] = frame;
        p->snap[idx] = snap;
        p->state[idx] = ST_READY;
        pthread_cond_broadcast(&p->cv);
    }
    pthread_mutex_unlock(&p->mu);
}

void dg_present_stop(DgPresent *p)
{
    if (!p->inited || !p->started || p->joined) return;
    if (pthread_equal(pthread_self(), p->th)) {
        /* exit() reached from inside a present-thread op (atexit -> here):
         * cannot join ourselves, but this IS the thread allowed to give the
         * display back, so do it now; the loop ends after the current op. */
        pthread_mutex_lock(&p->mu);
        p->stop_req = 1;
        pthread_mutex_unlock(&p->mu);
        teardown_once(p);
        return;
    }
    pthread_mutex_lock(&p->mu);
    p->stop_req = 1;
    pthread_cond_broadcast(&p->cv);
    pthread_mutex_unlock(&p->mu);
    pthread_join(p->th, NULL);
    p->joined = 1;
}

int dg_present_alive(DgPresent *p)
{
    int r;
    if (!p->started) return 0;
    pthread_mutex_lock(&p->mu);
    r = p->phase == PH_RUN;
    pthread_mutex_unlock(&p->mu);
    return r;
}
