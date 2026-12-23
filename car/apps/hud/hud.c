/* hud.c -- the head-up display app (docs/hud.md): chooses which app has the display, hudlink shows it.
 * It knows no app: whoever publishes a picture (car/platform/hudfeed.h) is a source and appears in the list.  The first source of the
 * user's order that is on and has something to show gets the display.  Open shows the dashboard (dash.c): what is sent, and the list, which
 * is ordered and switched there and saved in hud.conf.  Its last row disconnects.  On, Off and "Starts at boot" are the status app's.
 * It can be stopped and killed at any time: hudlink then takes the picture away and stays connected, because leaving restarts the CIC. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <spawn.h>
#include <time.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include "cicapps.h"
#include "hudshm.h"
#include "sources.h"
#include "dash.h"
#define CONF "hud.conf"
#define APPSDIR "/mnt/hbuser/cicapps/apps"
extern char **environ;

static Sources L;
static volatile int g_stop;
static CicApp *S; static HudShm *H;
static void on_term(int s) { (void)s; g_stop = 1; }
static unsigned ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (unsigned)(t.tv_sec * 1000ULL + t.tv_nsec / 1000000); }

static int hud_map(void)
{
    int fd = shm_open(HUD_SHM, O_RDWR | O_CREAT, 0644); 
    if (fd < 0 || (ftruncate(fd, sizeof *H) && errno != EINVAL)) return 0;
    H = mmap(0, sizeof *H, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); close(fd);
    if (H == MAP_FAILED) return 0;
    if (HUD_VALID(H)) return 1;
    if (H->magic == HUD_MAGIC) return -1;                 /* hudlink of another version still runs: it ends with the CIC */
    memset(H, 0, sizeof *H); H->version = HUD_VERSION; H->size = sizeof *H; H->magic = HUD_MAGIC;
    return 1;
}
static int link_runs(void) { return H->link_pid && kill(H->link_pid, 0) == 0; }
static void link_start(void)
{
    char *av[2] = { "hudlink", 0 }; int fds[3], i; struct inheritance inh; pid_t p;
    memset(&inh, 0, sizeof inh); inh.flags = SPAWN_SETGROUP; inh.pgroup = SPAWN_NEWPGROUP;
    for (i = 0; i < 3; i++) fds[i] = open("/dev/null", O_RDWR);
    p = spawn("./hudlink", 3, fds, &inh, av, environ);
    for (i = 0; i < 3; i++) close(fds[i]);
    printf("HUD hudlink started: pid %d%s%s\n", (int)p, p < 0 ? " " : "", p < 0 ? strerror(errno) : "");
}
static void status(const char *t) { if (strncmp(t, (const char *)S->status, sizeof S->status)) { snprintf((char *)S->status, sizeof S->status, "%s", t); S->status_seq++; printf("HUD STATUS %s\n", t); } }

static void save(const char *why)
{
    char b[200]; int i, n = 0, e = src_save(&L, CONF);
    for (i = 0; i < L.n && n < (int)sizeof b - 20; i++) n += snprintf(b + n, sizeof b - n, " %s%s", L.s[i].on ? "" : "-", L.s[i].name);
    printf("HUD SOURCES%s (%s%s%s)\n", b, why, e ? ", NOT SAVED: " : "", e ? strerror(e) : "");
}

int main(void)
{
    static const char *const LINK[] = { "starting", "waiting for BMW", "nothing to show", "drawing", "BMW is guiding", "not this display", "failed: restart the CIC" };
    static const char *const TITLE[] = { "Connecting", "BMW is not ready", "HUD: nothing to show", "On the HUD now", "BMW is guiding: hidden", "Unknown HUD: not used", "Failed: restart the CIC" };
    const char *e = getenv("CICAPP_SLOT"); CicAppsShm *P; HudScene s, last; int fd, slot = e ? atoi(e) : -1, ver, now, shown = -2, sel = 0, held = 0, noscreen = 0;
    unsigned link_t = 0, was = 0, ask = 0, drawn = 0, kept = 0, dirty = 0, state = 0, scanned = 0, sig = 0; const int DISC = 1;
    setvbuf(stdout, 0, _IOLBF, 0);
    signal(SIGTERM, on_term); signal(SIGHUP, SIG_IGN); signal(SIGCHLD, SIG_IGN);
    if (slot < 0 || slot >= CICAPPS_MAX || (fd = shm_open(CICAPPS_SHM, O_RDWR, 0)) < 0) { printf("HUD no slot: started by the supervisor only\n"); return 2; }
    P = mmap(0, sizeof *P, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); close(fd);
    if (P == MAP_FAILED || !CICAPPS_VALID(P)) { printf("HUD another platform version\n"); return 2; }
    S = &P->app[slot]; S->ridx = S->widx; S->app_want = 0; S->set.version = 0;
    ver = hud_map();
    if (ver != 1) { while (!g_stop) { S->app_beat++; status("updated: restart the CIC"); S->app_want = S->focus ? WANT_LEAVE : 0; usleep(200000); } return 0; }
    memset(&last, 0, sizeof last);
    printf("HUD UP pid=%d\n", getpid());
    src_load(&L, CONF);
    while (!g_stop) {
        unsigned t = ms(), k; int i;
        S->app_beat++;
        if (!held && (!scanned || (int)(t - scanned) >= 1000)) { scanned = t | 1; if (src_scan(&L, HUDFEED_DIR, APPSDIR)) { save("apps changed"); dirty = 1; if (sel > L.n) sel = L.n; } }
        src_read(&L, t);
        now = src_choose(&L);
        if (now >= 0) s = L.s[now].scene; else memset(&s, 0, sizeof s);
        if (memcmp(&s, &last, sizeof s)) {
            H->seq |= 1; __asm__ __volatile__("" ::: "memory");
            memcpy((void *)&H->scene, &s, sizeof s);
            __asm__ __volatile__("" ::: "memory"); H->seq++;
            last = s; dirty = 1;
        }
        if (now != shown) { shown = now; printf("HUD SHOWS %s\n", now < 0 ? "nothing" : L.s[now].name); dirty = 1; }
        H->beat++;
        /* hudlink only once there is something to show: a CIC that never needs the display is never connected */
        if (s.visible && !link_runs() && (!link_t || t - link_t > 10000)) { link_start(); link_t = t; }
        k = link_runs() && H->link_state <= LINK_FAILED ? H->link_state : 0;
        for (i = 0; i < L.n; i++) k = k * 5 + L.s[i].live + 2 * !!L.s[i].scene.visible;       /* what the list says about them */
        if (k != sig) { sig = k; dirty = 1; }
        state = link_runs() && H->link_state <= LINK_FAILED ? H->link_state : 0;
        status(link_runs() ? LINK[state] : "nothing to show");
        /* ---- the dashboard ---- */
        if (S->focus != was) { was = S->focus; if (held) save("moved"); ask = 0; held = 0; noscreen = 0; dirty = 1; printf("HUD focus %u\n", was); }
        if (!S->focus) { dash_close(S); S->app_want = 0; S->ridx = S->widx; usleep(100000); continue; }
        while (S->ridx != S->widx) {
            CicEv v = S->ev[S->ridx % CICAPPS_NEV]; int step = 0, end = L.n - 1 + (held ? 0 : DISC), to; S->ridx++;
            dirty = 1;
            if (v.code == 13 || v.code == 14) step = (int)(v.steps ? v.steps : 1) * (v.code == 13 ? 1 : -1);
            else if (v.down) continue;                                         /* presses count when released */
            else if (v.code == 9 || v.code == 10) step = v.code == 10 ? 1 : -1;
            if (step) {
                ask = 0; to = sel + step; to = to < 0 ? 0 : to > end ? end : to;
                if (held) src_move(&L, sel, to);
                sel = to;
            } else if (v.code == 8 && sel < L.n) { held = !held; if (!held) save("moved"); }
            else if (v.code == 8 && link_runs()) {
                if (ask) { printf("HUD disconnect confirmed: the CIC restarts\n"); H->quit = 1; ask = 0; } else { ask = t | 1; printf("HUD disconnect: confirm?\n"); }
            } else if ((v.code == 11 || v.code == 12) && sel < L.n) { L.s[sel].on = !L.s[sel].on; save(L.s[sel].on ? "on" : "off"); }
        }
        if (ask && (int)(t - ask) > 10000) { ask = 0; dirty = 1; }
        if (!noscreen && dash_open(S)) { noscreen = 1; S->app_want = WANT_LEAVE; }
        if (!noscreen && t - kept >= 500) { kept = t; dash_keep(); }
        if (!noscreen && dirty && t - drawn >= 200) {
            DashRow r[SRC_MAX + 1]; char log[400]; int n = 0;
            for (i = 0; i < L.n; i++) {
                const Source *x = &L.s[i];
                const char *w = !x->on ? "off" : i == now ? "shown" : !x->live ? "closed" : x->scene.visible ? "waiting" : "nothing";
                snprintf(r[i].text, sizeof r[i].text, "%-19.19s %s", x->title, w); r[i].dim = !x->on || !x->live;
                n += snprintf(log + n, sizeof log - n, "%s%s:%s", n ? "," : "", x->name, w); if (n >= (int)sizeof log) n = sizeof log - 1;
            }
            snprintf(r[L.n].text, sizeof r[L.n].text, "Disconnect"); r[L.n].dim = !link_runs();
            dash_draw(S, &s, now < 0 && !link_runs() ? TITLE[2] : TITLE[state], r, L.n + DISC, sel, held,
                      ask ? "This RESTARTS THE CIC. Press again to do it" : held ? "Turn: move up or down   Press: done" :
                      sel < L.n ? "Press: move   Left/right: on or off" : link_runs() ? "Press: disconnect" : "Not connected", ask != 0);
            printf("HUD SCREEN %s | %s | row %d%s%s\n", now < 0 && !link_runs() ? TITLE[2] : TITLE[state], log, sel, held ? " held" : "", ask ? " confirm?" : "");
            dirty = 0; drawn = t;
        }
        usleep(50000);
    }
    dash_close(S);
    printf("HUD EXIT clean\n");
    return 0;
}
