/* caprec.h -- naaroute's RAM record of the video capture's previous state, and whose the capture is.  Shared by naaroute (the route
 * module) and naad.  The capture state itself is read by the platform's capstate.h (car/platform).  Read only. */
#ifndef NAA_CAPREC_H
#define NAA_CAPREC_H
#include "capstate.h"

#define STATE "/dev/shmem/naaroute.state"
/* field groups we may change (bits of Rec.mask) */
enum { G_SRC = 1, G_DIM = 2, G_VP = 4, G_MODE = 8, G_CAP = 16, G_BCS = 32 };

typedef struct {
    uint32_t magic, version, phase, pid;            /* phase 1: applying (prior recorded), 2: set */
    uint32_t mask;
    int32_t prior[V_N], ours[V_N];
} Rec;
#define REC_MAGIC 0x5452414eu                       /* "NART" */

static int rec_load(Rec *r) { int fd = ro_open(STATE), n; if (fd < 0) return -1; n = read(fd, r, sizeof *r); close(fd); return n == (int)sizeof *r && r->magic == REC_MAGIC ? 0 : -1; }
static int grp_eq(unsigned g, const int32_t *a, const int32_t *b)
{
    switch (g) {
    case G_SRC: return a[V_SRC] == b[V_SRC];
    case G_DIM: return a[V_IW] == b[V_IW] && a[V_IH] == b[V_IH];
    case G_VP: return !memcmp(a + V_VX, b + V_VX, 4 * sizeof *a);
    case G_MODE: return a[V_MODE] == b[V_MODE];
    case G_CAP: return a[V_CAP] == b[V_CAP];
    case G_BCS: return a[V_BRI] == b[V_BRI] && a[V_CON] == b[V_CON] && a[V_SAT] == b[V_SAT];
    }
    return 0;
}

/* Whose is the capture now? */
enum { CAP_ERR = -1, CAP_FREE, CAP_BUSY, CAP_HMI };     /* unreadable; ours or unused; an update is under way; the HMI's */
static int cap_owner(int asfd, const Sig *sg)
{
    int32_t cur[V_N]; Rec r; unsigned g;
    if (read_state(asfd, sg, cur)) return CAP_ERR;
    if (cap_camera(cur)) return CAP_HMI;
    if (!rec_load(&r) && r.phase == 2)                              /* our route is set: any of its fields changed by somebody else */
        for (g = 1; g <= G_BCS; g <<= 1) if ((r.mask & g) && !grp_eq(g, cur, r.ours)) return CAP_HMI;
    return cur[V_DIRTY] ? CAP_BUSY : CAP_FREE;
}
#endif
