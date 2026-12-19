/* cicsup.c -- the HDD supervisor (emu/installer/README.md).  `cicsup /mnt/hbuser/cicapps`
 * Started once per boot by the handoff shim's boot hook (via /bin/ksh -> boot.sh), never by anything on the boot path.
 * Runs entirely outside HmiMain; nothing HmiMain does waits for it.  Its job:
 *   1. kill switch: BASE/DISABLE present -> do nothing (at start) / stop every child and exit (while running), checked each second.
 *   2. entropy: one-use pool files BASE/entropy/pool.* (written by the Mac, never reused): the lowest-named one is handed to
 *      the car-proven entropy-pool helper (which unlinks it at start); when that helper exits (pool exhausted) the next one is used.
 *   3. sshd: once entropy is served and the listen address exists (en0 comes up late on the car): `sshd -t` gate before the
 *      first start (a missing binary or a failing test is retried with the backoff), then `sshd -D -e -f CONFIG`, respawned with
 *      exponential backoff (2 s .. 300 s; reset after 60 s healthy).
 *   4. apps: when the shim counts an "Open" (shared memory n_opens) and no app runs, start `appd APP` (appd restores the HMI's
 *      screen if the app dies).  Extra daemons: svc=NAME:CMD lines, respawned like sshd.
 *   5. heartbeat in the shared memory (sup_beat, sup_pid) and a log with a size cap (BASE/log/cicsup.log, one rotation).
 * Single instance per boot: /dev/shmem/cicsup.pid.  No file outside BASE and /dev/shmem is written. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <time.h>
#include <dirent.h>
#include <spawn.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include "appshm.h"
extern char **environ;

#define MAXSVC 8
typedef struct {
    char name[24]; char cmd[384];
    pid_t pid; int fails; long started, next_try; int kind;   /* kind: 0 svc, 1 sshd, 2 egd, 3 appd */
} Svc;
static char BASE[200], LOGP[260], SSHD[200] = "/mnt/hbuser/openssh/sbin/sshd", SSHDCONF[200] = "/mnt/hbuser/openssh/etc/sshd_config";
static char EGD[200] = "/mnt/hbuser/openssh/bin/entropy-pool", POOLDIR[200], LISTEN[64] = "169.254.199.99";
static char APPD[200], APP[200];
static long LOG_MAX = 262144;
static Svc svc[MAXSVC]; static int nsvc;
static Svc *s_egd, *s_sshd, *s_appd;
static AppShm *shm;
static int sshd_ok = -1;        /* -1 not tested (or failed: tested again after the backoff), 1 ok */
static int egd_ready, pools_used;

static long now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000L + t.tv_nsec / 1000000L; }
static void logf_(const char *fmt, ...) {
    struct stat st; char b[600]; va_list ap; int n; long t = now_ms(); int fd;
    if (stat(LOGP, &st) == 0 && st.st_size > LOG_MAX) { char o[270]; snprintf(o, sizeof o, "%s.1", LOGP); rename(LOGP, o); }
    n = snprintf(b, sizeof b, "%ld.%03ld ", t / 1000, t % 1000);
    va_start(ap, fmt); n += vsnprintf(b + n, sizeof b - n - 2, fmt, ap); va_end(ap);
    if (n > (int)sizeof b - 2) n = sizeof b - 2;
    b[n++] = '\n';
    fd = open(LOGP, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd >= 0) { write(fd, b, n); close(fd); }
}
static int exists(const char *p) { struct stat st; return stat(p, &st) == 0; }
static int disabled(void) { char p[260]; snprintf(p, sizeof p, "%s/DISABLE", BASE); return exists(p); }

static void load_conf(void) {
    char p[260], l[512]; FILE *f;
    snprintf(POOLDIR, sizeof POOLDIR, "%s/entropy", BASE);
    snprintf(APPD, sizeof APPD, "%s/bin/appd", BASE);
    snprintf(p, sizeof p, "%s/etc/cicsup.conf", BASE);
    if (!(f = fopen(p, "r"))) { logf_("CONF missing %s: defaults", p); return; }
    while (fgets(l, sizeof l, f)) {
        char *v = strchr(l, '='), *e;
        if (l[0] == '#' || !v) continue;
        *v++ = 0; if ((e = strchr(v, '\n'))) *e = 0;
#define K(name, dst) if (!strcmp(l, name)) { snprintf(dst, sizeof dst, "%s", v); continue; }
        K("sshd", SSHD) K("sshd_config", SSHDCONF) K("egd", EGD) K("pool_dir", POOLDIR) K("listen", LISTEN)
        K("appd", APPD) K("app", APP)
        if (!strcmp(l, "log_max")) { LOG_MAX = atol(v); continue; }
        if (!strcmp(l, "svc") && nsvc < MAXSVC) {
            char *c = strchr(v, ':'); if (!c) continue; *c++ = 0;
            Svc *s = &svc[nsvc++]; memset(s, 0, sizeof *s);
            snprintf(s->name, sizeof s->name, "%s", v); snprintf(s->cmd, sizeof s->cmd, "%s", c); continue;
        }
    }
    fclose(f);
}
/* split cmd into argv (spaces; no quoting) */
static int split(char *cmd, char **av, int max) {
    int n = 0; char *t = strtok(cmd, " \t");
    while (t && n < max - 1) { av[n++] = t; t = strtok(0, " \t"); }
    av[n] = 0; return n;
}
static pid_t start(Svc *s, const char *logname, int trunc_cap) {
    char cmd[384], *av[24], lp[260]; int fds[3], i; struct stat st; struct inheritance inh; pid_t p;
    snprintf(cmd, sizeof cmd, "%s", s->cmd);
    if (split(cmd, av, 24) < 1) return -1;
    if (!exists(av[0])) { logf_("%s: %s missing", s->name, av[0]); return -1; }
    snprintf(lp, sizeof lp, "%s/log/%s", BASE, logname);
    if (trunc_cap && stat(lp, &st) == 0 && st.st_size > LOG_MAX) { char o[270]; snprintf(o, sizeof o, "%s.1", lp); rename(lp, o); }
    fds[0] = open("/dev/null", O_RDONLY);
    fds[1] = open(lp, O_WRONLY | O_CREAT | O_APPEND, 0644); fds[2] = fds[1];
    memset(&inh, 0, sizeof inh);
    p = spawn(av[0], 3, fds, &inh, av, environ);
    for (i = 0; i < 2; i++) if (fds[i] >= 0) close(fds[i]);
    if (p > 0) { s->pid = p; s->started = now_ms(); logf_("%s: started pid %d: %s", s->name, p, s->cmd); }
    else logf_("%s: spawn failed errno %d", s->name, errno);
    return p;
}
static void backoff(Svc *s) {
    long ran = now_ms() - s->started, d;
    if (s->started && ran > 60000) s->fails = 0;      /* healthy for a minute: start over (never started: keep counting) */
    s->fails++;
    d = 2000L << (s->fails > 8 ? 8 : s->fails - 1);
    if (d > 300000) d = 300000;
    s->next_try = now_ms() + d;
    logf_("%s: next try in %ld s (failure %d in a row)", s->name, d / 1000, s->fails);
}
static int tcp_probe(const char *ip, int port) {
    struct sockaddr_in a; int fd = socket(AF_INET, SOCK_STREAM, 0), r;
    if (fd < 0) return 0;
    memset(&a, 0, sizeof a); a.sin_family = AF_INET; a.sin_port = htons(port); a.sin_addr.s_addr = inet_addr(ip);
    r = connect(fd, (struct sockaddr *)&a, sizeof a) == 0; close(fd); return r;
}
static int addr_present(const char *ip) {
    struct sockaddr_in a; int fd = socket(AF_INET, SOCK_STREAM, 0), r;
    if (fd < 0) return 0;
    memset(&a, 0, sizeof a); a.sin_family = AF_INET; a.sin_port = 0; a.sin_addr.s_addr = inet_addr(ip);
    r = bind(fd, (struct sockaddr *)&a, sizeof a) == 0; close(fd); return r;
}
/* lowest-named one-use pool file; count of what is left */
static int next_pool(char *out, int n) {
    DIR *d = opendir(POOLDIR); struct dirent *e; char best[256] = ""; int cnt = 0;
    if (!d) return 0;
    while ((e = readdir(d))) {
        if (strncmp(e->d_name, "pool.", 5) || strstr(e->d_name, ".tmp")) continue;
        cnt++;
        if (!best[0] || strcmp(e->d_name, best) < 0) snprintf(best, sizeof best, "%s", e->d_name);
    }
    closedir(d);
    if (best[0]) snprintf(out, n, "%s/%s", POOLDIR, best);
    return cnt;
}
static void stop_all(const char *why) {
    int i, k;
    logf_("STOP all children: %s", why);
    for (i = 0; i < nsvc; i++) if (svc[i].pid > 0) kill(svc[i].pid, SIGTERM);
    for (k = 0; k < 30; k++) {
        int left = 0;
        for (i = 0; i < nsvc; i++) if (svc[i].pid > 0) { if (waitpid(svc[i].pid, 0, WNOHANG) == svc[i].pid) svc[i].pid = 0; else left++; }
        if (!left) break;
        usleep(100000);
    }
    for (i = 0; i < nsvc; i++) if (svc[i].pid > 0) { kill(svc[i].pid, SIGKILL); waitpid(svc[i].pid, 0, 0); svc[i].pid = 0; }
}
static void sshd_test(void) {
    char cmd[420]; Svc t; int st = 0; pid_t p;
    memset(&t, 0, sizeof t); snprintf(t.name, sizeof t.name, "sshd-t");
    snprintf(t.cmd, sizeof t.cmd, "%s -t -f %s", SSHD, SSHDCONF);
    (void)cmd;
    p = start(&t, "sshd.log", 1);
    if (p <= 0) { sshd_ok = 0; return; }
    waitpid(p, &st, 0);
    sshd_ok = WIFEXITED(st) && WEXITSTATUS(st) == 0;
    logf_("SSHD-TEST %s (status 0x%x)%s", sshd_ok ? "ok" : "FAILED", st, sshd_ok ? "" : ": sshd not started, the test is repeated after the backoff (see log/sshd.log)");
}
static AppShm *map_shm(void) {
    AppShm *s; int f = shm_open(APPSHM_NAME, O_RDWR | O_CREAT, 0666);
    if (f < 0) return 0;
    ftruncate(f, sizeof(AppShm));
    s = mmap(0, sizeof(AppShm), PROT_READ | PROT_WRITE, MAP_SHARED, f, 0); close(f);
    if (s == MAP_FAILED) return 0;
    if (s->magic != APPSHM_MAGIC) { s->magic = APPSHM_MAGIC; s->version = 2; }
    return s;
}
static int single_instance(void) {
    char b[32]; int fd = open("/dev/shmem/cicsup.pid", O_RDONLY), n;
    if (fd >= 0) {
        n = read(fd, b, sizeof b - 1); close(fd);
        if (n > 0) { b[n] = 0; pid_t o = atoi(b); if (o > 0 && o != getpid() && kill(o, 0) == 0) return 0; }
    }
    fd = open("/dev/shmem/cicsup.pid", O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd >= 0) { n = snprintf(b, sizeof b, "%d\n", getpid()); write(fd, b, n); close(fd); }
    return 1;
}
static volatile sig_atomic_t g_term;
static void on_term(int s) { (void)s; g_term = 1; }

int main(int argc, char **argv) {
    int i; long t; char pool[300];
    if (argc < 2) { fprintf(stderr, "usage: cicsup BASEDIR\n"); return 2; }
    snprintf(BASE, sizeof BASE, "%s", argv[1]);
    snprintf(LOGP, sizeof LOGP, "%s/log/cicsup.log", BASE);
    signal(SIGHUP, SIG_IGN); signal(SIGPIPE, SIG_IGN); signal(SIGTERM, on_term);
    if (disabled()) { logf_("DISABLE present: supervisor does nothing this boot"); return 0; }
    if (!single_instance()) { logf_("another cicsup runs: exit"); return 0; }
    logf_("START pid %d ppid %d uptime %ld ms base %s", getpid(), getppid(), now_ms(), BASE);
    load_conf();
    shm = map_shm();
    if (shm) { shm->sup_pid = getpid(); logf_("shm ok: shim boot hook ran=%u launcher pid %u", shm->n_boot, shm->boot_pid); }
    /* fixed services: egd, sshd, appd (on demand), then svc= lines (already in svc[0..nsvc)) */
    s_egd = &svc[nsvc++]; memset(s_egd, 0, sizeof *s_egd); strcpy(s_egd->name, "egd"); s_egd->kind = 2;
    s_sshd = &svc[nsvc++]; memset(s_sshd, 0, sizeof *s_sshd); strcpy(s_sshd->name, "sshd"); s_sshd->kind = 1;
    snprintf(s_sshd->cmd, sizeof s_sshd->cmd, "%s -D -e -f %s", SSHD, SSHDCONF);
    s_appd = &svc[nsvc++]; memset(s_appd, 0, sizeof *s_appd); strcpy(s_appd->name, "appd"); s_appd->kind = 3;
    snprintf(s_appd->cmd, sizeof s_appd->cmd, "%s %s", APPD, APP);
    {   int n = next_pool(pool, sizeof pool); logf_("ENTROPY %d one-use pool file(s) in %s%s", n, POOLDIR, n < 5 ? " POOL-LOW: refill from the Mac" : ""); }
    if (shm) shm->opens_seen = shm->n_opens;
    while (!g_term) {
        pid_t p; int st;
        if (shm) { shm->sup_beat++; shm->sup_pid = getpid(); }
        if (disabled()) { stop_all("DISABLE appeared"); logf_("EXIT (kill switch)"); break; }
        while ((p = waitpid(-1, &st, WNOHANG)) > 0) {
            for (i = 0; i < nsvc; i++) if (svc[i].pid == p) {
                Svc *s = &svc[i]; s->pid = 0;
                logf_("%s: pid %d ended status 0x%x after %ld s", s->name, p, st, (now_ms() - s->started) / 1000);
                if (s == s_egd) { egd_ready = 0; s->next_try = now_ms() + 1000; }   /* pool exhausted or refused: next pool */
                else if (s != s_appd) backoff(s);
            }
        }
        t = now_ms();
        /* entropy first */
        if (s_egd->pid <= 0 && t >= s_egd->next_try) {
            int n = next_pool(pool, sizeof pool);
            if (n > 0) {
                snprintf(s_egd->cmd, sizeof s_egd->cmd, "%s %s", EGD, pool);
                if (start(s_egd, "egd.log", 1) > 0) pools_used++; else s_egd->next_try = t + 30000;
                logf_("ENTROPY pool %s handed over (one-use, the helper unlinks it); %d left after it", pool, n - 1);
            } else { logf_("ENTROPY-EMPTY no pool file left: sshd cannot serve. Refill %s from the Mac (telnet/FTP still work)", POOLDIR); s_egd->next_try = t + 600000; }
        }
        if (s_egd->pid > 0 && !egd_ready && tcp_probe("127.0.0.1", 708)) { egd_ready = 1; logf_("EGD ready (127.0.0.1:708)"); }
        /* sshd: needs entropy and the listen address */
        if (s_sshd->pid <= 0 && sshd_ok != 0 && egd_ready && t >= s_sshd->next_try) {
            if (!addr_present(LISTEN)) {
                if (!(s_sshd->fails & 0x40)) { logf_("sshd: waiting for %s (network not up yet)", LISTEN); s_sshd->fails |= 0x40; }
                s_sshd->next_try = t + 3000;
            } else {
                s_sshd->fails &= ~0x40;
                if (sshd_ok < 0) {
                    sshd_test();
                    if (sshd_ok != 1) { backoff(s_sshd); sshd_ok = -1; }   /* missing binary / bad config: test again later */
                }
                if (sshd_ok == 1 && start(s_sshd, "sshd.log", 1) <= 0) backoff(s_sshd);
            }
        }
        /* app on demand (the shim counted an Open) */
        if (shm && shm->n_opens != shm->opens_seen) {
            shm->opens_seen = shm->n_opens;
            if (shm->app_state == 1 && shm->app_pid && kill(shm->app_pid, 0) == 0) logf_("open: app already runs (pid %u)", shm->app_pid);
            else if (s_appd->pid > 0) logf_("open: appd still running");
            else if (!APP[0] || !exists(APP) || !exists(APPD)) { shm->app_state = 4; logf_("open: no app configured/installed"); }
            else { shm->app_state = 0; if (start(s_appd, "app.log", 1) <= 0) shm->app_state = 4; }
        }
        /* extra daemons */
        for (i = 0; i < nsvc; i++) if (svc[i].kind == 0 && svc[i].pid <= 0 && t >= svc[i].next_try) { if (start(&svc[i], "svc.log", 1) <= 0) backoff(&svc[i]); }
        sleep(1);
    }
    if (g_term) { stop_all("SIGTERM"); logf_("EXIT (SIGTERM)"); }
    if (shm) shm->sup_pid = 0;
    unlink("/dev/shmem/cicsup.pid");
    return 0;
}
