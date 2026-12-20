/* example.c -- the minimal platform app (car/platform/README.md): everything an app has to do, nothing else.
 *   1. find its slot: CICAPP_SLOT from the supervisor, the shared memory CICAPPS_SHM (cicapps.h)
 *   2. beat: app_beat++ at least every second (the supervisor kills an app whose heartbeat stops for hang_ms, then restores)
 *   3. status: a short text the shim shows as "Status: <text>" on the app's page
 *   4. settings (appset.h): declare them, keep cur/live current, take a choice (want_seq != ack_seq), store it in the app's own file
 *   5. screen + keys: while focus == 1 the app owns the screen and iDrive; keys arrive in the slot's ring (widx/ridx)
 *   6. SIGTERM: exit(0) (a clean exit: the app restored whatever it changed itself)
 *   7. settings without running (app.conf settings=example): `example --settings` declares and publishes them from example.conf and
 *      exits; `example --set greeting=VALUE` (a value name or its index) stores one choice and publishes; the supervisor runs both
 * This one draws nothing (the HMI's empty terminalUI page stays on the screen), counts keys and keeps one setting in example.conf.
 * Output lines "EXAMPLE ..." go to the supervisor's log/example.log.  Writes only its own directory (example.conf). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <time.h>
#include <sys/mman.h>
#include "cicapps.h"

#define CONF "example.conf"                     /* in the app directory (the supervisor starts the app there) */
static const char *const VAL[] = { "hello", "hi", "hey" }, *const TXT[] = { "Hello", "Hi", "Hey" };
static volatile int g_stop;
static void on_sig(int s) { (void)s; g_stop = 1; }
static CicApp *S;

static int conf_read(void)                      /* "greeting = hello|hi|hey"; anything else: hello */
{
    char b[128]; int fd = open(CONF, O_RDONLY), n, i;
    if (fd < 0) return 0;
    n = read(fd, b, sizeof b - 1); close(fd); b[n > 0 ? n : 0] = 0;
    for (i = 2; i >= 0; i--) { char k[32]; snprintf(k, sizeof k, "= %s", VAL[i]); if (strstr(b, k)) return i; }
    return 0;
}
static int conf_write(int v)                    /* temp + rename (atomic on the car's qnx6); in place where rename is missing */
{
    char b[64]; int n = snprintf(b, sizeof b, "greeting = %s\n", VAL[v]), fd = open(CONF ".tmp", O_WRONLY | O_CREAT | O_TRUNC, 0644), e = 0;
    if (fd < 0) return errno;
    if (write(fd, b, n) != n) e = EIO;
    close(fd);
    if (!e && rename(CONF ".tmp", CONF)) {
        e = errno;
        /* no rename (the emulator's RAM stand-in for the HDD): rewritten in place */
        if ((fd = open(CONF, O_WRONLY | O_CREAT | O_TRUNC, 0644)) >= 0) { e = write(fd, b, n) == n ? 0 : EIO; close(fd); }
    }
    unlink(CONF ".tmp");
    return e;
}
static void status(const char *t) { snprintf((char *)S->status, sizeof S->status, "%s", t); S->status_seq++; }

int main(int argc, char **argv)
{
    const char *e = getenv("CICAPP_SLOT"); CicAppsShm *P; AppSettings *st; AppSet *g; int fd, slot = e ? atoi(e) : -1, v;
    unsigned keys = 0, was = 0, err = 0; char t[CICAPPS_STATUS];
    int mode = argc > 1 ? (!strcmp(argv[1], "--settings") ? 1 : !strcmp(argv[1], "--set") ? 2 : 0) : 0;
    setvbuf(stdout, 0, _IOLBF, 0);
    signal(SIGTERM, on_sig); signal(SIGHUP, SIG_IGN);
    if (slot < 0 || slot >= CICAPPS_MAX || (fd = shm_open(CICAPPS_SHM, O_RDWR, 0)) < 0) { printf("EXAMPLE no slot / shared memory: started by the supervisor only\n"); return 2; }
    P = mmap(0, sizeof *P, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); close(fd);
    if (P == MAP_FAILED || !CICAPPS_VALID(P)) { printf("EXAMPLE shared memory layout is not platform version %d\n", CICAPPS_VERSION); return 2; }
    S = &P->app[slot]; st = &S->set; g = &st->s[0];
    if (mode == 2) {                            /* --set greeting=VALUE: store, then publish below */
        const char *a = argc > 2 ? argv[2] : "", *x = strchr(a, '=');
        v = -1;
        if (x && !strncmp(a, "greeting=", 9)) {
            for (v = 2; v >= 0 && strcmp(x + 1, VAL[v]); v--) ;
            if (v < 0 && x[1] >= '0' && x[1] <= '2' && !x[2]) v = x[1] - '0';
        }
        if (v < 0) { printf("EXAMPLE --set %s: expected greeting=hello|hi|hey\n", a); return 2; }
        err = (unsigned)conf_write(v);
        printf("EXAMPLE SET greeting = %s: %s (not running: from the next Open)\n", VAL[v], err ? strerror((int)err) : "example.conf written");
    }
    if (mode) S->set.version = 0;               /* re-declared below from the file */
    else { S->ridx = S->widx; S->app_want = 0; }
    /* declare the one setting: fields first, then n, then version (the shim reads nothing before version) */
    st->version = 0; st->n = 0;
    snprintf(g->key, sizeof g->key, "greeting"); snprintf(g->label, sizeof g->label, "Greeting");
    g->type = APPSET_CHOICE; g->nval = 3;
    for (v = 0; v < APPSET_NVAL; v++) snprintf(g->vtext[v], sizeof g->vtext[v], "%s", v < 3 ? TXT[v] : "");
    g->cur = g->live = (unsigned)conf_read(); g->now_mask = 7; g->ack_seq = g->want_seq; st->err = 0; st->note[0] = 0;
    st->n = 1; __asm__ __volatile__("" ::: "memory"); st->version = APPSET_VERSION;
    if (mode) { st->err = err; printf("EXAMPLE SETTINGS published: greeting=%s\n", VAL[g->cur]); return 0; }
    printf("EXAMPLE UP pid=%d slot=%d greeting=%s\n", getpid(), slot, VAL[g->cur]);
    status("ready");
    while (!g_stop) {
        S->app_beat++;
        if (g->want_seq != g->ack_seq) {        /* a choice on the page */
            unsigned seq = g->want_seq; v = (int)g->want;
            if (v >= 0 && v < 3) {
                int r = conf_write(v); st->err = (unsigned)r;
                if (!r) { g->cur = g->live = (unsigned)v; st->gen++; }
                printf("EXAMPLE SET greeting = %s: %s\n", VAL[v], r ? strerror(r) : "example.conf written");
            }
            g->ack_seq = seq;
        }
        if (S->focus != was) { was = S->focus; printf("EXAMPLE focus %u\n", was); }
        if (S->focus) {
            while (S->ridx != S->widx) {
                CicEv k = S->ev[S->ridx % CICAPPS_NEV]; S->ridx++;
                keys++; printf("EXAMPLE key %u down %u (%s)\n", k.code, k.down, VAL[g->cur]);
            }
        } else S->ridx = S->widx;               /* without the focus the keys are the HMI's */
        snprintf(t, sizeof t, "%s, %u keys", TXT[g->cur], keys);
        if (strncmp(t, (const char *)S->status, sizeof t)) status(t);
        usleep(50000);
    }
    printf("EXAMPLE EXIT clean\n");
    return 0;
}
