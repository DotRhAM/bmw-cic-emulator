/* hudsend DEVICE PID HMIPID  -- plays drawing scripts on the head-up display, docs/research/HUD.md
 *   DEVICE: the terminal's address (hudread), PID: CicHighEceUsaSecond, HMIPID: HmiMain
 *
 * Sends MOST telegrams to block 0x82 through the navigation app's gateway channel "mtp00-in", the one HmiMain uses.
 * Owner present for every script.  The rules that keep the CIC up (car tests of 2026-12-22):
 *   - no name_open: its connect message is the likely cause of a restart.  The channel comes from HmiMain's own connection.
 *   - it never disconnects (the gateway closes its channel then): it runs, mostly idle, until the unit goes to sleep.
 *   - it never opens "mtp00-out": that would take telegrams away from HmiMain.
 *
 * A script is SCRIPT (uploaded whole; it is played once its last line is "end", then removed).  Lines, numbers in hex:
 *   s FKT AREA BYTE...    one command     w MS(decimal)    wait     # comment
 * Only the functions and areas in allowed() are sent.  A line that does not parse stops the script before anything is sent.
 * After a script everything used is emptied and the frame hidden.  After a failed send it never sends again. */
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
#define LOG "/mnt/hbuser/tmp/hudsend.log"
#define SCRIPT "/tmp/hudcmd"
#define PACE_MS 120
#define MAXLINES 600

static FILE *lg; static int coid = -1; static unsigned dev; static pid_t srv, hmi;
static char text[32768]; static char *line[MAXLINES];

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

/* areas of the frame with the street (HUD.md): 1 frame, 2 street, 3 distance, 4 unit, 5 and 6 arrow */
static int allowed(unsigned fkt, unsigned area)
{
    if (area < 1 || area > 6) return 0;
    switch (fkt) {
    case 0x204: return 1;                                   /* show, hide */
    case 0x20e: case 0x21b: case 0x21d: case 0x220: return area >= 5;   /* switch, colour, polygon, empty */
    case 0x210: return area >= 2 && area <= 4;              /* text */
    }
    return 0;
}

static int cmd(unsigned fkt, unsigned area, const unsigned char *d, int n)
{
    unsigned char b[96]; int len = 14 + n, back = 0, rc; _Uint64t lim = 3000000000ULL;
    b[0] = 0; b[1] = len; b[2] = 2; b[3] = 1;               /* subtype 1: the gateway keeps the area number */
    b[4] = dev >> 8; b[5] = dev; b[6] = 0x82; b[7] = 0;
    b[8] = fkt >> 8; b[9] = fkt; b[10] = 6; b[11] = 1; b[12] = 0; b[13] = area;
    memcpy(b + 14, d, n);
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, NULL, &lim, NULL);
    rc = MsgSend_r(coid, b, len, &back, sizeof back);
    if (rc < 0 || back != len) { say("failed: fkt", fkt); say("  rc", rc); say("  back", back); return 0; }
    delay(PACE_MS);
    return 1;
}

/* one line; send 0: only check it */
static int play(const char *l, int send)
{
    unsigned fkt, area, v; int n = 0, k; unsigned char d[64]; char *e; long ms;
    if (l[0] == '#' || !l[0]) return 1;
    if (l[0] == 'w') { ms = strtol(l + 1, &e, 10); if (*e || ms < 0 || ms > 20000) return 0; if (send) delay(ms); return 1; }
    if (l[0] != 's' || sscanf(l + 1, " %x %x%n", &fkt, &area, &k) < 2 || !allowed(fkt, area)) return 0;
    for (l += 1 + k; *l; ) {
        while (*l == ' ') l++;
        if (!*l) break;
        v = strtoul(l, &e, 16);
        if (e == l || v > 255 || n >= (int)sizeof d) return 0;
        d[n++] = v; l = e;
    }
    if (fkt == 0x20e && (n != 2 || d[0] || d[1] < 5 || d[1] > 6)) return 0;
    if ((fkt == 0x204 || fkt == 0x21b) && n != 1) return 0;
    if (fkt == 0x220 && n) return 0;
    if (fkt == 0x21d && (n < 16 || d[2] != 3 || n != 4 + 4 * d[3])) return 0;
    if (fkt == 0x210 && (n < 3 || d[0] || !(n & 1) || d[n - 1] || d[n - 2])) return 0;
    return send ? cmd(fkt, area, d, n) : 1;
}

static int clean(void)
{
    static const unsigned char off[1] = { 0 }, none[3] = { 0, 0, 0 };
    return cmd(0x204, 1, off, 1) && cmd(0x220, 5, none, 0) && cmd(0x220, 6, none, 0) &&
           cmd(0x210, 2, none, 3) && cmd(0x210, 3, none, 3) && cmd(0x210, 4, none, 3);
}

/* 1: a whole script is in text/line, *n lines */
static int load(int *n)
{
    int fd = open(SCRIPT, O_RDONLY), got; char *p;
    if (fd == -1) return 0;
    got = read(fd, text, sizeof text - 1); close(fd);
    if (got < 4 || memcmp(text + got - 4, "end\n", 4)) return 0;
    text[got - 4] = 0; *n = 0;
    for (p = strtok(text, "\n"); p && *n < MAXLINES; p = strtok(NULL, "\n")) line[(*n)++] = p;
    return 1;
}

int main(int argc, char **argv)
{
    struct sched_param sp; int i, n, ok; char *e;
    if (argc != 4 || (srv = atoi(argv[2])) < 2 || (hmi = atoi(argv[3])) < 2) { printf("usage: hudsend DEVICE PID HMIPID\n"); return 2; }
    dev = strtoul(argv[1], &e, 0);
    if (*e || !dev || dev >= 0x7fff) { printf("bad device\n"); return 2; }
    if ((i = open(LOG, O_CREAT | O_TRUNC | O_WRONLY, 0644)) < 0) { printf("log: %s\n", strerror(errno)); return 3; }
    lg = fdopen(i, "w");
    switch (fork()) { case -1: printf("fork: %s\n", strerror(errno)); return 1; case 0: break; default: printf("started\n"); return 0; }
    setsid();
    for (i = 1; i < 32; i++) signal(i, SIG_IGN);
    for (i = 0; i < 3; i++) { close(i); open("/dev/null", O_RDWR); }
    sp.sched_priority = 8; sched_setscheduler(0, SCHED_RR, &sp);
    coid = attach();
    say("attached", coid);
    if (coid == -1) return 1;
    unlink(SCRIPT);                                         /* never play one that was there before */
    say("ready", 0);
    for (;;) {
        while (!load(&n)) sleep(1);
        unlink(SCRIPT);
        say("script, lines", n);
        for (i = 0; i < n && play(line[i], 0); i++) ;
        if (i < n) { say("refused, line", i + 1); continue; }
        for (i = 0, ok = 1; i < n && ok; i++) {
            if (line[i][0] == '#') { fprintf(lg, "%s ", line[i]); say("", i + 1); }
            ok = play(line[i], 1);
        }
        if (ok) ok = clean();
        say(ok ? "done" : "stopped for good, line", i);
        while (!ok) sleep(3600);                            /* a send failed: never send again, stay connected */
    }
}
