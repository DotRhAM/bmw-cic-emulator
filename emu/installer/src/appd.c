/* appd.c -- app SUPERVISOR: `appd /path/app [args]`.  Started by the shim (or by hand).  Spawns the app, waits for it, and if it
 * died any other way than exit(0) puts the HMI back on the screen: connect to the layermanager, show cid 256, unregister the
 * app's displayable (the proven restore sequence of out/gfx/p_guard_main.c).  Owns nothing else; never draws. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <signal.h>
#include <fcntl.h>
#include <spawn.h>
#include <sys/wait.h>
#include <sys/mman.h>
#include "appshm.h"
extern int lmgrComponentConnect(void);
extern int lmgrComponentDisconnect(void);
extern int lmgrUnregisterDisplayable(int);
extern int lmgrShowDisplayables(int *, int, int);
extern char **environ;
int main(int argc, char **argv)
{
    AppShm *s = 0; int f, st = 0, cid = 256, r1 = -1, r2 = -1; pid_t p;
    if (argc < 2) return 2;
    setvbuf(stdout, 0, _IOLBF, 0);
    signal(SIGHUP, SIG_IGN);
    f = shm_open(APPSHM_NAME, O_RDWR | O_CREAT, 0666);
    if (f >= 0) { ftruncate(f, sizeof(AppShm)); s = mmap(0, sizeof(AppShm), PROT_READ | PROT_WRITE, MAP_SHARED, f, 0); close(f); if (s == MAP_FAILED) s = 0; }
    p = spawn(argv[1], 0, 0, 0, argv + 1, environ);
    if (p <= 0) { printf("APPD spawn failed\n"); if (s) s->app_state = 3; return 1; }
    if (s) { s->app_pid = p; s->app_state = 1; }
    printf("APPD pid=%d app pid=%d\n", getpid(), p);
    {   /* wait for the app; a HUNG app (heartbeat AppShm.app_beat frozen for APPD_HANG_MS once it has started beating) is killed,
           so a frozen picture can never keep the screen: the restore below then runs as for any other death */
        unsigned last = s ? s->app_beat : 0, started = 0; long stale = 0, hang_ms = getenv("APPD_HANG_MS") ? atol(getenv("APPD_HANG_MS")) : 3000;
        while (waitpid(p, &st, WNOHANG) != p) {
            usleep(200000);
            if (!s) continue;
            if (s->app_beat != last) { last = s->app_beat; started = 1; stale = 0; }
            else if (started && (stale += 200) >= hang_ms) { printf("APPD app HUNG (no heartbeat for %ld ms) -> SIGKILL\n", stale); kill(p, SIGKILL); started = 0; }
        }
    }
    if (WIFEXITED(st) && WEXITSTATUS(st) == 0) { if (s) { s->app_state = 2; s->app_pid = 0; } printf("APPD app exited clean\n"); return 0; }
    if (lmgrComponentConnect() == 0) { r1 = lmgrShowDisplayables(&cid, 1, 0); r2 = lmgrUnregisterDisplayable(301); lmgrComponentDisconnect(); }
    if (s) { s->app_state = 3; s->app_pid = 0; }
    printf("APPD app DIED status=0x%x -> HMI restored: show(256) rc=%d unregister(301) rc=%d\n", st, r1, r2);
    return 0;
}
