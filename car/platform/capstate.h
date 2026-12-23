/* capstate.h -- who uses the CIC's video capture (VP1 of the car's dev-videoctrl)?  Shared by Android Auto (car/apps/aa/caprec.h) and,
 * through caplook.h, by the supervisor and the apps' screen code.
 * Read only: /proc/<pid>/as of dev-videoctrl is opened O_RDONLY; nothing is written or signalled.
 * The running dev-videoctrl must be the analysed build (code hashes) before its state is read (car/apps/aa/notes/route-module.md sections 1 and 2). */
#ifndef CICAPPS_CAPSTATE_H
#define CICAPPS_CAPSTATE_H
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <fcntl.h>
#include <dirent.h>
#include <devctl.h>
#include <sys/procfs.h>

#define VP_VCAP 1                                   /* videoctrl-L6.cfg: VP #1 = VCAP; input 1 = DSP642 */
#define SRC_DSP 1

enum { V_STD, V_MODE, V_SRC, V_BRI, V_SAT, V_HUE, V_CON, V_VX, V_VY, V_VW, V_VH, V_IW, V_IH, V_CAP, V_DIRTY, V_N };
typedef struct { uint32_t va, len; uint64_t fnv; } Win;
typedef struct { const char *proc, *what; Win w[3]; uint32_t state_va; } Sig;
static const Sig SIGS[] = {
    /* the car: usr/bin/dev-videoctrl from fs0p2 (archive/analysis/inputown/dev-videoctrl.elf, sha256 9a881b93...7431,
       PLABEL PL_qnx_dev-videoctrl_09494A, built 2009/12/03): devctl handler, VCAP apply, VCAP setters; state 0x804a0e4 */
    { "dev-videoctrl", "car dev-videoctrl PL_qnx_dev-videoctrl_09494A",
      { { 0x08042560, 0x400, 0x45869ea928c887bdULL }, { 0x08042f60, 0x294, 0x51bf5c4199a99655ULL }, { 0x08043b20, 0x250, 0xacee85ae57ad160dULL } },
      0x0804a0e4 },
};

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
/* The rear-view camera (any video of the HMI) is VP1 with another source than the DSP and the capture on. */
static int cap_camera(const int32_t *v) { return v[V_CAP] && v[V_SRC] != SRC_DSP; }

/* Whose is the capture now? */
enum { CAP_ERR = -1, CAP_FREE, CAP_BUSY, CAP_HMI };     /* unreadable; ours or unused; an update is under way; the HMI's */
#endif
