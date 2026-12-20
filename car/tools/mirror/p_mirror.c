/* p_mirror.c -- CAR-SIDE, READ-ONLY tap for the shadow-mode mirror (car/tools/mirror/notes/mirror.md, review: car/tools/mirror/notes/live-runbook.md s.R).
 *
 * Reads the CIC's dev-ipc channels /dev/ipc/ioc/ch4 (iDrive raw) and /dev/ipc/ioc/ch2 (CicHighEceUsaRoot's channel) as ONE MORE
 * READER (dev-ipc copies every frame to every open client, docs/research/INPUT-OWNERSHIP.md s.2), and optionally the MOST trace port
 * 127.0.0.1:7331 (receive only), and prints every read() as one timestamped text record on stdout:
 *
 *   PMIR R <ch> <sec>.<usec> <n> <hex>        one read() of /dev/ipc/ioc/ch<ch>, n bytes, hex without spaces
 *   PMIR T <sec>.<usec> <text>                one line of the :7331 trace (only with -t)
 *   PMIR I <text>                             banner / open results / 5 s keep-alive / end summary
 *
 * WHAT IT DOES TO THE UNIT (the whole list; checked by car/tools/mirror/audit_p_mirror.py on the built binary):
 *   - open(path, O_RDONLY | O_NONBLOCK) on at most 7 paths built as "/dev/ipc/ioc/ch%d" with d in 2..8 -- ro_open() is the ONLY call
 *     site of open(), and its flags are a compile-time constant.  If the non-blocking open is refused it retries O_RDONLY (exactly
 *     what the car-proven out/gfx/p_ch4 does).
 *   - select() + read() on those descriptors; close() at exit.
 *   - with -t: socket()+connect() to 127.0.0.1:7331, then recv() only.  send()/write() on the socket are never called.
 *   - write() only to its own stdout (fd 1) through stdio.
 *   - NO devctl(), ioctl(), mmap, no file creation, no write to any device or file, no /dev/fs0 device, nothing under /mnt, no starter flags,
 *     no slay/kill, no priority/blocking-mode change for anyone (not even itself: dev-ipc's own default mode is kept).
 * Lifecycle: bounded by -s seconds (default 300, max 3600); SIGINT/SIGTERM end the loop and close everything; the ssh session
 * dropping ends it too (SIGHUP default action, or SIGPIPE at the next stdout write).  Run it from /tmp (EPHEMERAL, CLAUDE.md s.2).
 *
 * usage: p_mirror [-s seconds] [-c 4,2] [-t]
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <signal.h>
#include <time.h>
#include <sys/select.h>
#include <sys/time.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#define MAX_S     3600
#define CHUNK     4096
#define NCH       7
#define TRACE_PORT 7331

static volatile sig_atomic_t g_stop;
static void on_stop(int s) { (void)s; g_stop = 1; }

static double now_rt(void) { struct timespec t; clock_gettime(CLOCK_REALTIME, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static long long now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (long long)t.tv_sec * 1000 + t.tv_nsec / 1000000; }

/* The only open() in this program.  Flags are fixed: read-only, non-blocking. */
static int ro_open(int ch, int *nonblock)
{
    char path[32];
    int fd;
    if (ch < 2 || ch > 8) return -1;
    snprintf(path, sizeof path, "/dev/ipc/ioc/ch%d", ch);
    fd = open(path, O_RDONLY | O_NONBLOCK);
    *nonblock = fd >= 0;
    if (fd < 0) fd = open(path, O_RDONLY);
    return fd;
}

static void stamp(char *o, size_t n)
{
    struct timespec t; clock_gettime(CLOCK_REALTIME, &t);
    snprintf(o, n, "%ld.%06ld", (long)t.tv_sec, t.tv_nsec / 1000);
}

static void put_read(int ch, const unsigned char *b, int n)
{
    static const char hx[] = "0123456789abcdef";
    static char line[64 + 2 * CHUNK];
    char ts[32]; int k, i;
    stamp(ts, sizeof ts);
    k = snprintf(line, 64, "PMIR R %d %s %d ", ch, ts, n);
    for (i = 0; i < n; i++) { line[k++] = hx[b[i] >> 4]; line[k++] = hx[b[i] & 15]; }
    line[k++] = '\n';
    fwrite(line, 1, (size_t)k, stdout);
    fflush(stdout);
}

static int trace_connect(void)
{
    struct sockaddr_in a;
    int s = socket(AF_INET, SOCK_STREAM, 0);
    if (s < 0) return -1;
    memset(&a, 0, sizeof a);
    a.sin_family = AF_INET; a.sin_port = htons(TRACE_PORT); a.sin_addr.s_addr = htonl(0x7f000001);
    if (connect(s, (struct sockaddr *)&a, sizeof a) != 0) { close(s); return -1; }
    return s;
}

int main(int argc, char **argv)
{
    int seconds = 300, trace = 0, chs[NCH], nch = 0, fds[NCH], i, c;
    unsigned long reads[NCH], bytes[NCH], errs[NCH], tlines = 0;
    const char *chlist = "4,2", *reason = "deadline";
    long long deadline, next_alive;
    int ts = -1; static char tbuf[8192]; size_t tlen = 0;
    char *p;

    while ((c = getopt(argc, argv, "s:c:t")) != -1) switch (c) {
        case 's': seconds = atoi(optarg); break;
        case 'c': chlist = optarg; break;
        case 't': trace = 1; break;
        default: fprintf(stderr, "usage: p_mirror [-s seconds] [-c 4,2] [-t]\n"); return 2;
    }
    if (seconds < 1 || seconds > MAX_S) { fprintf(stderr, "p_mirror: -s 1..%d\n", MAX_S); return 2; }
    for (p = (char *)chlist; *p && nch < NCH; ) {
        int ch = (int)strtol(p, &p, 10);
        if (ch < 2 || ch > 8) { fprintf(stderr, "p_mirror: channel %d not in 2..8\n", ch); return 2; }
        chs[nch++] = ch;
        if (*p == ',') p++; else if (*p) { fprintf(stderr, "p_mirror: bad -c\n"); return 2; }
    }
    signal(SIGINT, on_stop); signal(SIGTERM, on_stop);

    printf("PMIR I start pid=%ld seconds=%d channels=%s trace=%d t0=%.6f note=READ-ONLY\n", (long)getpid(), seconds, chlist, trace, now_rt());
    for (i = 0; i < nch; i++) {
        int nb = 0;
        reads[i] = bytes[i] = errs[i] = 0;
        fds[i] = ro_open(chs[i], &nb);
        printf("PMIR I open ch=%d rc=%d flags=%s errno=%d\n", chs[i], fds[i] < 0 ? -1 : 0,
               fds[i] < 0 ? "-" : nb ? "O_RDONLY|O_NONBLOCK" : "O_RDONLY", fds[i] < 0 ? errno : 0);
    }
    if (trace) { ts = trace_connect(); printf("PMIR I trace 127.0.0.1:%d rc=%d errno=%d (receive only)\n", TRACE_PORT, ts < 0 ? -1 : 0, ts < 0 ? errno : 0); }
    fflush(stdout);

    deadline = now_ms() + (long long)seconds * 1000;
    next_alive = now_ms() + 5000;
    while (!g_stop) {
        fd_set rf; struct timeval tv; int mx = -1, r;
        long long left = deadline - now_ms();
        if (left <= 0) break;
        FD_ZERO(&rf);
        for (i = 0; i < nch; i++) if (fds[i] >= 0) { FD_SET(fds[i], &rf); if (fds[i] > mx) mx = fds[i]; }
        if (ts >= 0) { FD_SET(ts, &rf); if (ts > mx) mx = ts; }
        if (mx < 0) { reason = "nothing open"; break; }
        tv.tv_sec = 0; tv.tv_usec = 500000;
        r = select(mx + 1, &rf, NULL, NULL, &tv);
        if (now_ms() >= next_alive) {
            printf("PMIR I alive t=%.6f", now_rt());
            for (i = 0; i < nch; i++) printf(" ch%d=%lu", chs[i], reads[i]);
            printf(" trace=%lu\n", tlines); fflush(stdout);
            next_alive += 5000;
        }
        if (r < 0) { if (errno == EINTR) continue; reason = "select failed"; break; }
        if (r == 0) continue;
        for (i = 0; i < nch; i++) {
            unsigned char b[CHUNK]; ssize_t n;
            if (fds[i] < 0 || !FD_ISSET(fds[i], &rf)) continue;
            n = read(fds[i], b, sizeof b);                 /* one read() = one dev-ipc message (docs/research/CH4-WIRE-FORMAT.md) */
            if (n > 0) { reads[i]++; bytes[i] += (unsigned long)n; put_read(chs[i], b, (int)n); }
            else if (n < 0 && errno != EAGAIN && errno != EINTR) {
                if (++errs[i] >= 20) { printf("PMIR I ch=%d read errno=%d, closing it\n", chs[i], errno); close(fds[i]); fds[i] = -1; }
            }
        }
        if (ts >= 0 && FD_ISSET(ts, &rf)) {
            ssize_t n = recv(ts, tbuf + tlen, sizeof tbuf - 1 - tlen, 0);
            if (n <= 0) { printf("PMIR I trace closed rc=%d errno=%d\n", (int)n, n < 0 ? errno : 0); close(ts); ts = -1; }
            else {
                char *s, *e; char st[32];
                tlen += (size_t)n; tbuf[tlen] = 0; s = tbuf;
                while ((e = strchr(s, '\n')) != NULL) {
                    *e = 0; if (e > s && e[-1] == '\r') e[-1] = 0;
                    stamp(st, sizeof st); printf("PMIR T %s %s\n", st, s); tlines++;
                    s = e + 1;
                }
                tlen = strlen(s); memmove(tbuf, s, tlen);
                if (tlen >= sizeof tbuf - 1) tlen = 0;    /* overlong line: drop */
                fflush(stdout);
            }
        }
    }
    if (g_stop) reason = "signal";
    for (i = 0; i < nch; i++) if (fds[i] >= 0) close(fds[i]);
    if (ts >= 0) close(ts);
    printf("PMIR I end reason=%s", reason);
    for (i = 0; i < nch; i++) printf(" ch%d_reads=%lu ch%d_bytes=%lu", chs[i], reads[i], chs[i], bytes[i]);
    printf(" trace_lines=%lu\n", tlines);
    fflush(stdout);
    return 0;
}
