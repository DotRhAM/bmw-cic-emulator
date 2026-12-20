/* mtp-client.c -- test client that behaves like HmiMain's MTP transport (CGMTPQNXChannelClient),
 * per docs/research/emulator/m4-notes/mtp-protocol.md.  It is NOT HmiMain: everything validated with it is validated
 * against our reading of the protocol only.
 *
 * usage: mtp-client [-t seconds] [-n port] [-s hexfile]
 *   -t s   run time of the poll loop (default 15)
 *   -n p   port number in the names (default 0)
 *   -s f   extra upstream telegrams to send after connect, one hex line each
 * Output lines:  CLI <what> ...   and a final  CLI summary ... result=PASS|FAIL
 * Exit code 0 = no transport error.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <time.h>
#include <stdint.h>
#include <pthread.h>
#include <sys/neutrino.h>
#include <sys/dispatch.h>

static int coid_in = -1, coid_out = -1;
static pthread_mutex_t sendmx = PTHREAD_MUTEX_INITIALIZER;
static volatile int stop;
static unsigned long tx, tx_ok, tx_bad, rx, rx_hb, rx_to, rx_err, hb_rsp_tx;
static struct timespec t0;

static long ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (t.tv_sec - t0.tv_sec) * 1000L + (t.tv_nsec - t0.tv_nsec) / 1000000L; }

static void hexs(const unsigned char *b, unsigned n, char *o)
{
    static const char *h = "0123456789abcdef"; unsigned i;
    for (i = 0; i < n; i++) { o[2 * i] = h[b[i] >> 4]; o[2 * i + 1] = h[b[i] & 15]; }
    o[2 * n] = 0;
}

/* like CGMTPQNXChannelClient::sendMsg: reply int must equal length */
static int send_up(const unsigned char *d, unsigned n, const char *what)
{
    int32_t rl = -1; int r; char hx[200];
    pthread_mutex_lock(&sendmx);
    r = MsgSend(coid_in, d, n, &rl, 4);
    pthread_mutex_unlock(&sendmx);
    hexs(d, n > 90 ? 90 : n, hx);
    tx++;
    if (r < 0) { tx_bad++; printf("CLI tx %s len=%u hex=%s FAIL MsgSend: %s\n", what, n, hx, strerror(errno)); }
    else if (rl != (int32_t)n || r != 0) { tx_bad++; printf("CLI tx %s len=%u hex=%s FAIL status=%d reply=%d\n", what, n, hx, r, (int)rl); }
    else { tx_ok++; printf("CLI tx %s len=%u hex=%s status=%d reply_len=%d OK t=%ld\n", what, n, hx, r, (int)rl, ms()); }
    fflush(stdout);
    return r == 0 && rl == (int32_t)n ? 0 : -1;
}

static void *poll_thread(void *a)
{
    static unsigned char buf[0x10000]; int32_t maxlen = 0x10000; (void)a;
    while (!stop) {
        uint64_t to = 5000000000ULL; int r; unsigned len; char hx[200];
        TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_REPLY, NULL, &to, NULL);
        r = MsgSend(coid_out, &maxlen, 4, buf, sizeof buf);
        if (r < 0) {
            if (errno == ETIMEDOUT) { rx_to++; printf("CLI rx timeout (5 s)\n"); fflush(stdout); continue; }
            rx_err++; printf("CLI rx ERROR MsgSend: %s\n", strerror(errno)); fflush(stdout); usleep(10000); continue;
        }
        len = (buf[0] << 8) | buf[1];             /* HmiMain uses BE16, not the reply byte count */
        hexs(buf, len > 90 ? 90 : len, hx);
        rx++;
        printf("CLI rx len=%u type=%u sub=%u hex=%s t=%ld\n", len, buf[2], buf[3], hx, ms()); fflush(stdout);
        if (buf[2] == 5 && buf[3] == 0) {
            static const unsigned char rsp[4] = { 0x00, 0x04, 0x05, 0x01 };
            rx_hb++;
            if (send_up(rsp, 4, "heartbeat-rsp") == 0) hb_rsp_tx++;
        }
    }
    return NULL;
}

static int hexv(int c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }

int main(int argc, char **argv)
{
    int secs = 15, port = 0, c, i; const char *sf = NULL; char nin[32], nout[32]; pthread_t th;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    while ((c = getopt(argc, argv, "t:n:s:")) != -1) {
        if (c == 't') secs = atoi(optarg); else if (c == 'n') port = atoi(optarg); else if (c == 's') sf = optarg;
        else { fprintf(stderr, "usage: mtp-client [-t s] [-n port] [-s hexfile]\n"); return 2; }
    }
    sprintf(nin, "mtp%02X-in", port); sprintf(nout, "mtp%02X-out", port);
    for (i = 0; i < 100; i++) {                    /* HmiMain: up to 100 tries, 100 ms apart */
        coid_out = name_open(nout, 0); coid_in = name_open(nin, 0);
        if (coid_out >= 0 && coid_in >= 0) break;
        printf("CLI Retrying connect (%d) out=%d in=%d: %s\n", i, coid_out, coid_in, strerror(errno)); fflush(stdout);
        if (coid_out >= 0) { name_close(coid_out); coid_out = -1; }
        if (coid_in >= 0) { name_close(coid_in); coid_in = -1; }
        usleep(100000);
    }
    if (coid_out < 0 || coid_in < 0) { printf("CLI connect FAILED result=FAIL\n"); return 1; }
    printf("CLI connected %s coid=%d %s coid=%d t=%ld\n", nout, coid_out, nin, coid_in, ms()); fflush(stdout);
    pthread_create(&th, NULL, poll_thread, NULL);
    {
        static const unsigned char reg[8] = { 0x00, 0x08, 0x01, 0x00, 0x05, 0xFB, 0x00, 0xDB };
        static const unsigned char most[14] = { 0x00, 0x0E, 0x02, 0x00, 0x01, 0x00, 0x22, 0x00, 0x00, 0x01, 0x02, 0x00, 0x01, 0x02 };
        send_up(reg, sizeof reg, "REG_PROXY");
        send_up(most, sizeof most, "MOST");
    }
    if (sf) {
        FILE *f = fopen(sf, "r"); char line[1024];
        while (f && fgets(line, sizeof line, f)) {
            unsigned char b[4096]; unsigned n = 0; char *p = line;
            while (*p) { int hi, lo; while (*p == ' ') p++; hi = hexv(p[0]); lo = p[0] ? hexv(p[1]) : -1; if (hi < 0 || lo < 0) break; b[n++] = (unsigned char)(hi << 4 | lo); p += 2; }
            if (n) send_up(b, n, "extra");
        }
        if (f) fclose(f);
    }
    sleep(secs);
    stop = 1;
    printf("CLI summary tx=%lu tx_ok=%lu tx_bad=%lu rx=%lu rx_hb=%lu hb_rsp_tx=%lu rx_timeout=%lu rx_err=%lu result=%s\n",
           tx, tx_ok, tx_bad, rx, rx_hb, hb_rsp_tx, rx_to, rx_err, (!tx_bad && !rx_err && rx >= 4) ? "PASS" : "FAIL");
    fflush(stdout);
    _exit(tx_bad || rx_err ? 1 : 0);              /* poll thread may be blocked in MsgSend */
}
