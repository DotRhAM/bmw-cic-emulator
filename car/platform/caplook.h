/* caplook.h -- the rear-view camera check before a call that changes what is visible, over capstate.h (read only).  Used by the supervisor
 * (an app may not open itself over the camera; its restore after a crash) and the apps' screen code (car/apps/doom/qnx_backend.c). */
#ifndef CICAPPS_CAPLOOK_H
#define CICAPPS_CAPLOOK_H
#include <time.h>
#include "capstate.h"

/* The state read now, for a process with one thread that asks: two small calls once dev-videoctrl is found and checked (looked for
 * again at most once a second).  WHY = the reason of CAP_ERR. */
static int cap_look(const char **why)
{
    static int fd = -1, pid; static const Sig *sg; static time_t tried; static char w[96] = "not looked at yet";
    int32_t v[V_N]; struct timespec t;
    *why = w;
    if (fd < 0) {
        clock_gettime(CLOCK_MONOTONIC, &t);
        if (tried == t.tv_sec + 1) return CAP_ERR;
        tried = t.tv_sec + 1;                           /* never 0 */
        if ((fd = find_checked(&sg, &pid, w, sizeof w)) < 0) return CAP_ERR;
    }
    if (read_state(fd, sg, v)) { snprintf(w, sizeof w, "the state of dev-videoctrl pid %d cannot be read", pid); close(fd); fd = -1; return CAP_ERR; }
    return cap_camera(v) ? CAP_HMI : v[V_DIRTY] ? CAP_BUSY : CAP_FREE;
}
/* May the HMI's displayable be shown alone (an app gives the screen back)?  Not while the camera is on: that would hide its picture,
 * and the HMI has shown its own set for it.  An update under way is waited for, 0.5 s at most.  State unreadable: yes, else the HMI
 * would stay hidden; the HMI shows its own set again when a camera comes on. */
static int cap_hmi_may_show(void)
{
    const char *why; int st, i;
    for (i = 0; (st = cap_look(&why)) == CAP_BUSY && i < 25; i++) usleep(20000);
    return st != CAP_HMI;
}
#endif
