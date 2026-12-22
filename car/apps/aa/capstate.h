/* capstate.h -- who uses the CIC's video capture (VP1 of the car's dev-videoctrl)?  Shared by naaroute (the route module) and naad.
 * Read only: /proc/<pid>/as of dev-videoctrl and naaroute's RAM record are opened O_RDONLY; nothing is written or signalled.
 * The running dev-videoctrl must be the analysed build (code hashes) before its state is read (route-module.md sections 1 and 2). */
#ifndef NAA_CAPSTATE_H
#define NAA_CAPSTATE_H
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <fcntl.h>
#include <dirent.h>
#include <devctl.h>
#include <sys/procfs.h>

#define STATE "/dev/shmem/naaroute.state"
#define VP_VCAP 1                                   /* videoctrl-L6.cfg: VP #1 = VCAP; input 1 = DSP642 */
#define SRC_DSP 1

enum { V_STD, V_MODE, V_SRC, V_BRI, V_SAT, V_HUE, V_CON, V_VX, V_VY, V_VW, V_VH, V_IW, V_IH, V_CAP, V_DIRTY, V_N };
/* field groups we may change (bits of Rec.mask) */
enum { G_SRC = 1, G_DIM = 2, G_VP = 4, G_MODE = 8, G_CAP = 16, G_BCS = 32 };

typedef struct { uint32_t va, len; uint64_t fnv; } Win;
typedef struct { const char *proc, *what; Win w[3]; uint32_t state_va; } Sig;
static const Sig SIGS[] = {
    /* the car: usr/bin/dev-videoctrl from fs0p2 (archive/analysis/inputown/dev-videoctrl.elf, sha256 9a881b93...7431,
       PLABEL PL_qnx_dev-videoctrl_09494A, built 2009/12/03): devctl handler, VCAP apply, VCAP setters; state 0x804a0e4 */
    { "dev-videoctrl", "car dev-videoctrl PL_qnx_dev-videoctrl_09494A",
      { { 0x08042560, 0x400, 0x45869ea928c887bdULL }, { 0x08042f60, 0x294, 0x51bf5c4199a99655ULL }, { 0x08043b20, 0x250, 0xacee85ae57ad160dULL } },
      0x0804a0e4 },
};

typedef struct {
    uint32_t magic, version, phase, pid;            /* phase 1: applying (prior recorded), 2: set */
    uint32_t mask;
    int32_t prior[V_N], ours[V_N];
} Rec;
#define REC_MAGIC 0x5452414eu                       /* "NART" */

static int ro_open(const char *p) { return open(p, O_RDONLY); }
static int fnv_as(int fd, uint32_t va, uint32_t len, uint64_t *h)
{
    unsigned char b[512]; uint64_t x = 0xcbf29ce484222325ULL;
    if (lseek(fd, (off_t)va, SEEK_SET) != (off_t)va) return -1;
    while (len) { int n = read(fd, b, len < sizeof b ? len : sizeof b), i; if (n <= 0) return -1; for (i = 0; i < n; i++) { x ^= b[i]; x *= 0x100000001b3ULL; } len -= n; }
    *h = x; return 0;
}
static int proc_name(int fd, char *out, int n)
{
    struct { procfs_debuginfo i; char path[256]; } d; const char *b;
    memset(&d, 0, sizeof d);
    if (devctl(fd, DCMD_PROC_MAPDEBUG_BASE, &d, sizeof d, 0) != 0) return -1;
    b = strrchr(d.i.path, '/'); b = b ? b + 1 : d.i.path;
    strncpy(out, b, n - 1); out[n - 1] = 0; return 0;
}
/* find the dev-videoctrl process and check it; returns the open (read-only) /proc/<pid>/as fd and the matching signature */
static int find_checked(const Sig **sig, int *pidp, char *why, int wn)
{
    DIR *dir = opendir("/proc"); struct dirent *e; int found = 0;
    snprintf(why, wn, "no dev-videoctrl process");
    if (!dir) { snprintf(why, wn, "cannot read /proc"); return -1; }
    while ((e = readdir(dir))) {
        char p[48], nm[64]; int fd, pid = atoi(e->d_name); unsigned s, k;
        if (pid <= 1) continue;
        snprintf(p, sizeof p, "/proc/%d/as", pid);
        if ((fd = ro_open(p)) < 0) continue;
        if (proc_name(fd, nm, sizeof nm) || strcmp(nm, "dev-videoctrl")) { close(fd); continue; }
        found = 1;
        for (s = 0; s < sizeof SIGS / sizeof SIGS[0]; s++) {
            for (k = 0; k < 3 && SIGS[s].w[k].len; k++) { uint64_t h; if (fnv_as(fd, SIGS[s].w[k].va, SIGS[s].w[k].len, &h) || h != SIGS[s].w[k].fnv) break; }
            if (k == 3 || !SIGS[s].w[k].len) { closedir(dir); *sig = &SIGS[s]; *pidp = pid; return fd; }
        }
        snprintf(why, wn, "dev-videoctrl pid %d is not a known build (code hash mismatch)", pid);
        close(fd);
    }
    closedir(dir); (void)found;
    return -1;
}
static int read_state(int asfd, const Sig *sg, int32_t *v)
{
    uint32_t va = sg->state_va + 60u * VP_VCAP;
    if (lseek(asfd, (off_t)va, SEEK_SET) != (off_t)va || read(asfd, v, 60) != 60) return -1;
    return 0;
}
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

/* Whose is the capture now?  The rear-view camera is VP1 with another source than the DSP and the capture on. */
enum { CAP_ERR = -1, CAP_FREE, CAP_BUSY, CAP_HMI };     /* unreadable; ours or unused; an update is under way; the HMI's */
static int cap_owner(int asfd, const Sig *sg)
{
    int32_t cur[V_N]; Rec r; unsigned g;
    if (read_state(asfd, sg, cur)) return CAP_ERR;
    if (cur[V_CAP] && cur[V_SRC] != SRC_DSP) return CAP_HMI;
    if (!rec_load(&r) && r.phase == 2)                              /* our route is set: any of its fields changed by somebody else */
        for (g = 1; g <= G_BCS; g <<= 1) if ((r.mask & g) && !grp_eq(g, cur, r.ours)) return CAP_HMI;
    return cur[V_DIRTY] ? CAP_BUSY : CAP_FREE;
}
#endif
