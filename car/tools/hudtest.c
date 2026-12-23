/* hudtest MODE DEVICE PID HMIPID  -- one restart test per run, docs/hud.md "Restart tests".  MAY RESTART THE CIC: owner's go per run.
 *   new-exit       attach as hudsend does, send nothing, leave after HOLD_S
 *   new-draw-exit  attach as hudsend does, show HELLO, clear it, leave
 *   old-idle       connect with name_open, send nothing, stay
 *   old-draw       connect with name_open, show HELLO at the 16:36 test's pace, clear it, stay
 * PID: CicHighEceUsaSecond, HMIPID: HmiMain.  Every step is appended to LOG and synced before and after it happens. */
#include <stdio.h>
#include <stddef.h>
#include <time.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <sched.h>
#include <sys/stat.h>
#include <sys/neutrino.h>
#include <devctl.h>
#include <sys/procfs.h>
#include <sys/states.h>
#include <sys/dispatch.h>
#define LOG "/mnt/hbuser/tmp/hudtest.log"
#define HOLD_S 20

static FILE *lg; static int coid = -1; static unsigned dev; static pid_t srv, hmi;

static void say(const char *what, int v)
{
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    fprintf(lg, "%ld.%03ld %s %d\n", (long)t.tv_sec, t.tv_nsec / 1000000, what, v); fflush(lg); fsync(fileno(lg));
}

/* The gateway's "in" channel, taken from HmiMain's own two connections to it (side channels 1 and 2, kernel query only).  The
 * one HmiMain's poll thread waits on is "out"; the other is "in".  Anything unexpected: -1, nothing is sent. */
static int attach(void)
{
    struct _server_info si[2]; procfs_status st; char as[32]; int i, fd, out = 0;
    for (i = 0; i < 2; i++) {
        if (ConnectServerInfo(hmi, _NTO_SIDE_CHANNEL + 1 + i, &si[i]) == -1) { say("no connection info", errno); return -1; }
        say("HmiMain's server pid", si[i].pid); say("  chid", si[i].chid);
        if (si[i].pid != srv) return -1;
    }
    if (si[0].chid == si[1].chid) return -1;
    sprintf(as, "/proc/%d/as", (int)hmi);
    if ((fd = open(as, O_RDONLY)) == -1) return -1;
    for (i = 1; i < 200 && !out; i++) {
        memset(&st, 0, sizeof st); st.tid = i;
        if (devctl(fd, DCMD_PROC_TIDSTATUS, &st, sizeof st, 0) != EOK) break;
        i = st.tid;                                         /* the next existing thread */
        if ((st.state == STATE_REPLY || st.state == STATE_SEND) && st.blocked.connect.pid == srv) out = st.blocked.connect.chid;
    }
    close(fd);
    say("polled (out) chid", out);
    if (out != si[0].chid && out != si[1].chid) return -1;
    i = out == si[0].chid ? si[1].chid : si[0].chid;
    say("in chid", i);
    return ConnectAttach(0, srv, i, _NTO_SIDE_CHANNEL, 0);
}

static int cmd(unsigned fkt, unsigned area, const unsigned char *d, int n)
{
    unsigned char b[64]; int len = 14 + n, back = 0, rc; _Uint64t lim = 3000000000ULL;
    b[0] = 0; b[1] = len; b[2] = 2; b[3] = 1; b[4] = dev >> 8; b[5] = dev; b[6] = 0x82; b[7] = 0;
    b[8] = fkt >> 8; b[9] = fkt; b[10] = 6; b[11] = 1; b[12] = 0; b[13] = area;
    memcpy(b + 14, d, n);
    say("send fkt", fkt);
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &lim, NULL);
    rc = MsgSend_r(coid, b, len, &back, sizeof back);
    say("  rc", rc);
    delay(150);
    return rc >= 0 && back == len;
}

int main(int argc, char **argv)
{
    static const unsigned char on[1] = { 1 }, off[1] = { 0 }, none[3] = { 0, 0, 0 };
    static const unsigned char hello[13] = { 0, 0,'H', 0,'E', 0,'L', 0,'L', 0,'O', 0,0 };
    struct sched_param sp; int i, old, draw, ok = 1; char *e;
    if (argc != 5 || (srv = atoi(argv[3])) < 2 || (hmi = atoi(argv[4])) < 2) { printf("usage: hudtest MODE DEVICE PID HMIPID\n"); return 2; }
    old = !strncmp(argv[1], "old-", 4); draw = strstr(argv[1], "draw") != NULL;
    if (strcmp(argv[1], "new-exit") && strcmp(argv[1], "new-draw-exit") && strcmp(argv[1], "old-idle") && strcmp(argv[1], "old-draw")) { printf("bad mode\n"); return 2; }
    dev = strtoul(argv[2], &e, 0);
    if (*e || !dev || dev >= 0x7fff) { printf("bad device\n"); return 2; }
    if ((i = open(LOG, O_CREAT | O_APPEND | O_WRONLY, 0644)) < 0) { printf("log: %s\n", strerror(errno)); return 3; }
    lg = fdopen(i, "a");
    switch (fork()) { case -1: printf("fork: %s\n", strerror(errno)); return 1; case 0: break; default: printf("started\n"); return 0; }
    setsid();
    for (i = 1; i < 32; i++) signal(i, SIG_IGN);
    for (i = 0; i < 3; i++) { close(i); open("/dev/null", O_RDWR); }
    sp.sched_priority = 8; sched_setscheduler(0, SCHED_RR, &sp);
    fprintf(lg, "== %s\n", argv[1]); say("connecting", 0);
    coid = old ? name_open("mtp00-in", 0) : attach();
    say("connected", coid);
    if (coid == -1) return 1;
    if (draw) ok = cmd(0x210, 2, hello, 13) && cmd(0x204, 2, on, 1) && cmd(0x204, 1, on, 1);
    sleep(HOLD_S);
    if (draw && ok) ok = cmd(0x210, 2, none, 3) && cmd(0x204, 1, off, 1);
    if (old || !ok) { say("staying connected, ok", ok); for (;;) sleep(3600); }
    say("leaving now", 0);
    ConnectDetach(coid);
    say("left", 0);
    return 0;
}
