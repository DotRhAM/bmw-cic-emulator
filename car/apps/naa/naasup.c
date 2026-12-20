/* naasup.c -- SUPERVISOR of the native AA daemon: `naasup /path/naad`.  Started by the NAA shim (fds 0-2 only, own session).
 * Derived from the proven emu/app/appd.c.  Spawns the daemon, waits for it, kills it when its heartbeat (NaaShm.app_beat) stops
 * for NAASUP_HANG_MS, and after any death other than exit(0) puts the HMI's picture back:
 *   - runs the route module's `naaroute restore` (car/apps/naa/notes/route-module.md): the HMI's video capture state comes back
 *     even when naad died with the AA route set (or in the middle of setting it)
 *   - emulator: switches the SM501 host overlay off (the car equivalent: stop the DSP output / hide the video layer)
 *   - detaches the dead reader from libcicaa's ring (reader_pid = 0)
 *   - if the daemon had replaced the visible layermanager set (Full screen), shows the HMI displayable (cid 256) again
 * The shim then leaves the AA page at the next key (it checks app_state / the pids).  HmiMain is never touched. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <signal.h>
#include <fcntl.h>
#include <spawn.h>
#include <sched.h>
#include <sys/wait.h>
#include <sys/mman.h>
#include "naashm.h"
#include "aa_ring.h"
extern int lmgrComponentConnect(void);
extern int lmgrComponentDisconnect(void);
extern int lmgrShowDisplayables(int *, int, int);
extern char **environ;
#define QL_PHYS 0x13ef0000ul
#ifndef NAA_ROUTE
#define NAA_ROUTE "/mnt/hbuser/naa/naaroute"
#endif
int main(int argc, char **argv)
{
    NaaShm *s = 0; int f, st = 0, cid = 256, r1 = -2; pid_t p;
    if (argc < 2) return 2;
    setvbuf(stdout, 0, _IOLBF, 0);
    setprio(0, 10);
    signal(SIGHUP, SIG_IGN);
    f = shm_open(NAASHM_NAME, O_RDWR | O_CREAT, 0666);
    if (f >= 0) { ftruncate(f, sizeof(NaaShm)); s = mmap(0, sizeof(NaaShm), PROT_READ | PROT_WRITE, MAP_SHARED, f, 0); close(f); if (s == MAP_FAILED) s = 0; }
    p = spawn(argv[1], 0, 0, 0, argv + 1, environ);
    if (p <= 0) { printf("NAASUP spawn failed\n"); if (s) s->app_state = 3; return 1; }
    if (s) { s->app_pid = p; s->app_state = 1; }
    printf("NAASUP pid=%d daemon pid=%d\n", getpid(), p);
    {   unsigned last = s ? s->app_beat : 0, started = 0; long stale = 0, hang_ms = getenv("NAASUP_HANG_MS") ? atol(getenv("NAASUP_HANG_MS")) : 3000;
        while (waitpid(p, &st, WNOHANG) != p) {
            usleep(200000);
            if (!s) continue;
            if (s->app_beat != last) { last = s->app_beat; started = 1; stale = 0; }
            else if (started && (stale += 200) >= hang_ms) { printf("NAASUP daemon HUNG (no heartbeat for %ld ms) -> SIGKILL\n", stale); kill(p, SIGKILL); started = 0; }
        }
    }
    if (WIFEXITED(st) && WEXITSTATUS(st) == 0) { if (s) { s->app_state = 2; s->app_pid = 0; } printf("NAASUP daemon exited clean\n"); return 0; }
    {   char *av[3] = { "naaroute", "restore", 0 }; int rs = -1; pid_t q = spawn(NAA_ROUTE, 0, 0, 0, av, environ);
        if (q > 0) while (waitpid(q, &rs, 0) < 0) ;
        printf("NAASUP route restore -> %d\n", q > 0 && WIFEXITED(rs) ? WEXITSTATUS(rs) : -1);
    }
    {   /* emulator: the overlay (QEMU would also hide it 3 s after the last kick) */
        void *m = mmap_device_memory(0, 0x1000, PROT_READ | PROT_WRITE | PROT_NOCACHE, 0, QL_PHYS);
        if (m != MAP_FAILED && *(volatile uint32_t *)m == 0x514c4159u) *(volatile uint32_t *)((volatile unsigned char *)m + 0x40) &= ~1u;   /* DSP output bit; capture bits are videoctrl's */
    }
    {   int fd = shm_open(RING_NAME, O_RDWR, 0); ring_hdr *r;
        if (fd >= 0) { r = mmap(0, sizeof *r, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); close(fd);
            if (r != MAP_FAILED && r->magic == RING_MAGIC && r->reader_pid == (uint32_t)p) r->reader_pid = 0; }
    }
    if (s && s->lm_owned && lmgrComponentConnect() == 0) { r1 = lmgrShowDisplayables(&cid, 1, 0); lmgrComponentDisconnect(); s->lm_owned = 0; }
    if (s) { s->app_state = 3; s->app_pid = 0; s->sess = NAA_SESS_IDLE; }
    printf("NAASUP daemon DIED status=0x%x -> HMI restored (overlay off, ring reader cleared, show(256) rc=%d)\n", st, r1);
    return 0;
}
