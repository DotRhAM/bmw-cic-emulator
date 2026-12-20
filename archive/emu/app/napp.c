/* napp.c -- trivial NATIVE app for the handoff prototype (emu/app-notes/native-app-architecture.md).
 * Own process, own layermanager displayable (cid 301, out/gfx client code as Doom / m3bc), no HmiMain code.
 * Screen + iDrive ownership follows ONE word: AppShm.focus, written by the shim when the HMI's focus enters / leaves the app's
 * terminalUI page.  focus 1 -> draw + show our displayable; focus 0 -> show the HMI's (cid 256) and stay idle.
 * Input: the shim's event ring (what the HMI itself routed to the page).  Test picture: colour bars + a white box the knob moves
 * (x, 40 px / detent), the pad moves (x / y), push toggles the box colour.  Prints NAPP lines on stdout.
 * While it holds the focus it re-shows its displayable every NAPP_REASSERT_MS (default 500, as Doom on the car): HmiMain shows its
 * own displayables again while it opens the page (run X3: a single show at focus time lost the screen). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <signal.h>
#include <fcntl.h>
#include <time.h>
#include <sys/mman.h>
#include "lmgr.h"
#include "qnx_backend.h"
#include "appshm.h"
extern int lmgrShowDisplayables(int *, int, int);

static volatile int g_stop;
static void on_sig(int s) { (void)s; g_stop = 1; }
static long ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000L + t.tv_nsec / 1000000L; }
static const unsigned bars[8] = { 0xFFFFFFFFu, 0xFFFFFF00u, 0xFF00FFFFu, 0xFF00FF00u, 0xFFFF00FFu, 0xFFFF0000u, 0xFF0000FFu, 0xFF202020u };
static CfLmgr lm; static CfQnxGfx gfx; static int W, H;
static void px(unsigned char *c, unsigned stride, int x, int y, unsigned argb) { *(unsigned *)(c + (size_t)y * stride + (size_t)x * 4) = argb << 8 | argb >> 24; }
static void rect(int x0, int y0, int w, int h, int bg, unsigned argb)
{
    unsigned stride; unsigned char *c = cf_lmgr_canvas(&lm, &stride); int x, y;
    for (y = y0; y < y0 + h; y++) for (x = x0; x < x0 + w; x++) px(c, stride, x, y, bg ? bars[x * 8 / W] : argb);
}
#define BW 80
#define BH 80
int main(void)
{
    AppShm *s; int f, i, bx = 600, by = 200, col = 0, shown = 0, was = 0; long t_re = 0, re_ms = 500; unsigned nev = 0, lost = 0;
    for (i = 3; i < 256; i++) close(i);              /* belt and braces: the shim already passes fds 0-2 only */
    setvbuf(stdout, 0, _IOLBF, 0);
    if (getenv("NAPP_REASSERT_MS")) re_ms = atol(getenv("NAPP_REASSERT_MS"));
    f = shm_open(APPSHM_NAME, O_RDWR | O_CREAT, 0666);
    if (f < 0) { printf("NAPP-FAIL shm\n"); return 2; }
    ftruncate(f, sizeof(AppShm));
    s = mmap(0, sizeof(AppShm), PROT_READ | PROT_WRITE, MAP_SHARED, f, 0); close(f);
    if (s == MAP_FAILED) { printf("NAPP-FAIL mmap\n"); return 2; }
    if (s->magic != APPSHM_MAGIC) { s->magic = APPSHM_MAGIC; s->version = 1; }
    signal(SIGTERM, on_sig); signal(SIGINT, on_sig); signal(SIGHUP, SIG_IGN);
    memset(&gfx, 0, sizeof gfx); memset(&lm, 0, sizeof lm);
    if (cf_qnx_gfx_init(&gfx, &W, &H) != 0) { printf("NAPP-FAIL gfx_init\n"); return 1; }
    if (cf_lmgr_open(&lm, &cf_qnx_lmgr_ops, &gfx, W, H) != 0) { printf("NAPP-FAIL lmgr_open\n"); cf_qnx_gfx_finish(&gfx); return 1; }
    s->ridx = s->widx; s->app_want = 0; s->app_pid = getpid();
    printf("NAPP-UP pid=%d %dx%d registered cid %d (not shown yet)\n", getpid(), W, H, CF_GFX_CID);
    while (!g_stop) {
        unsigned foc = s->focus; long now = ms();
        s->app_beat++;
        if (foc && !was) {                           /* the HMI gave us its focus: take the screen */
            rect(0, 0, W, H, 1, 0); rect(bx, by, BW, BH, 0, col ? 0xFFFF8000u : 0xFFFFFFFFu);
            if (!shown) { i = cf_lmgr_commit(&lm, 0, 0, W, H); shown = 1; }
            else { cf_lmgr_commit(&lm, 0, 0, W, H); i = cf_lmgr_reassert(&lm); }
            s->ridx = s->widx; t_re = now;
            printf("NAPP-SHOW rc=%d box=%d,%d\n", i, bx, by);
        } else if (!foc && was) {                    /* focus gone (BACK, MENU, a hard key, a popup): the screen is the HMI's again */
            int cid = 256; i = lmgrShowDisplayables(&cid, 1, 0); lost++;
            printf("NAPP-HIDE rc=%d events=%u\n", i, nev);
        }
        was = foc;
        if (foc) {
            int moved = 0, ox = bx, oy = by;
            while (s->ridx != s->widx) {
                AppEv e = s->ev[s->ridx % APPSHM_NEV]; s->ridx++; nev++;
                if (e.code == 13) bx += 40 * (int)e.steps; else if (e.code == 14) bx -= 40 * (int)e.steps;
                else if (!e.down) continue;
                else if (e.code == 12) bx += 40; else if (e.code == 11) bx -= 40;
                else if (e.code == 9) by -= 40; else if (e.code == 10) by += 40;
                else if (e.code == 8) col ^= 1;
                if (bx < 0) bx = 0; if (bx > W - BW) bx = W - BW; if (by < 0) by = 0; if (by > H - BH) by = H - BH;
                moved = 1;
                printf("NAPP-EV code=%u steps=%u down=%u -> box=%d,%d col=%d\n", e.code, e.steps, e.down, bx, by, col);
            }
            if (moved) {
                rect(ox, oy, BW, BH, 1, 0); rect(bx, by, BW, BH, 0, col ? 0xFFFF8000u : 0xFFFFFFFFu);
                cf_lmgr_commit(&lm, 0, 0, W, H);     /* whole frame: the server alternates two VFBs, a rectangle would reach only one */
            }
            if (re_ms > 0 && now - t_re >= re_ms) { cf_lmgr_reassert(&lm); t_re = now; }
        }
        usleep(foc ? 5000 : 20000);
    }
    cf_lmgr_close(&lm); cf_qnx_gfx_finish(&gfx);     /* show 256, unregister, disconnect */
    printf("NAPP-EXIT clean events=%u hides=%u\n", nev, lost);
    return 0;
}
