/* dash.c -- the dashboard (dash.h): left the picture as it is sent, right the facts */
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include "dash.h"
#include "lmgr.h"
#include "qnx_backend.h"
#include "font8x8.h"
#define BG    0x101010FFu
#define WHITE 0xFFFFFFFFu
#define AMBER 0xFFA000FFu
#define GREY  0x909090FFu
#define RED   0xFF5040FFu
#define ZOOM 3
#define PX 40                                     /* the drawing's place, 126 x 126 points */
#define PY 84
static CfQnxGfx G; static CfLmgr LM; static int open_, inited, W, H_; static uint32_t *C; static unsigned pitch;

void dash_close(CicApp *a)
{
    if (open_) { int rc = cf_lmgr_close(&LM); open_ = 0; printf("HUD screen given back (rc %d)\n", rc); }
    if (inited) { cf_qnx_gfx_finish(&G); inited = 0; }
    a->screen_owned = 0;
}
int dash_open(CicApp *a)
{
    if (open_) return 0;
    memset(&G, 0, sizeof G); memset(&LM, 0, sizeof LM);
    if (cf_qnx_gfx_init(&G, &W, &H_) != 0) { printf("HUD screen: gfx init failed\n"); return -1; }
    inited = 1;
    if (cf_lmgr_open(&LM, &cf_qnx_lmgr_ops, &G, W, H_) != 0) { printf("HUD screen: display not available\n"); dash_close(a); return -1; }
    open_ = 1;
    return 0;
}
void dash_keep(void) { if (open_) cf_lmgr_reassert(&LM); }

static void box(int x0, int y0, int x1, int y1, uint32_t c)
{
    int x, y;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    for (y = y0; y < y1 && y < H_; y++) for (x = x0; x < x1 && x < W; x++) C[(size_t)y * pitch + x] = c;
}
static void text(int x, int y, const char *s, uint32_t c, int z)
{
    for (; *s; s++, x += 8 * z) {
        const unsigned char *g = FONT8X8[(*s >= 32 && *s < 127 ? *s : '?') - 32]; int r, q;
        for (r = 0; r < 8; r++) for (q = 0; q < 8; q++) if (g[r] >> q & 1) box(x + q * z, y + r * z, x + (q + 1) * z, y + (r + 1) * z, c);
    }
}
static void polygon(const HudPoly *p, uint32_t c)              /* convex: one run of points per row */
{
    int y, i;
    for (y = 0; y < 126 * ZOOM; y++) {
        double at = (y + 0.5) / ZOOM, lo = 1e9, hi = -1e9;
        for (i = 0; i < p->n; i++) {
            int k = (i + 1) % p->n; double x0 = p->xy[2 * i], y0 = p->xy[2 * i + 1], x1 = p->xy[2 * k], y1 = p->xy[2 * k + 1], x;
            if ((y0 <= at) == (y1 <= at)) continue;
            x = x0 + (x1 - x0) * (at - y0) / (y1 - y0);
            if (x < lo) lo = x;
            if (x > hi) hi = x;
        }
        if (hi > lo) box(PX + (int)(lo * ZOOM + 0.5), PY + y, PX + (int)(hi * ZOOM + 0.5), PY + y + 1, c);
    }
}
/* the font has ASCII only: accents are dropped here, the head-up display gets them */
void dash_ascii(char *to, int size, const unsigned short *from)
{
    static const char L[] = "AAAAAAACEEEEIIIIDNOOOOOxOUUUUYPsaaaaaaaceeeeiiiidnooooo/ouuuuypy"; int n = 0;
    for (; *from && n < size - 1; from++) to[n++] = *from < 127 ? (char)*from : *from >= 0xc0 && *from <= 0xff ? L[*from - 0xc0] : '?';
    to[n] = 0;
}
#define ROWS 6                                    /* rows of the list on screen */
void dash_draw(CicApp *a, const HudScene *s, const char *title, const DashRow *r, int n, int sel, int held, const char *foot, int warn)
{
    unsigned i; int k, top = sel < ROWS ? 0 : sel - ROWS + 1; char t[32], u[8], d[44];
    if (!open_ || !(C = (uint32_t *)cf_lmgr_canvas(&LM, &pitch))) return;
    pitch /= 4;
    box(0, 0, W, H_, BG);
    box(560, 40, 562, 400, GREY);
    if (s->visible) {
        dash_ascii(t, sizeof t, s->street); text(PX, 40, t, AMBER, ZOOM);
        for (i = 0; i < s->npoly; i++) { static const uint32_t TINT[HUD_COLOURS] = { AMBER, 0xFF6000FFu, 0xFF2010FFu, 0x40D060FFu }; int n = s->poly[i].colour; polygon(&s->poly[i], n < HUD_COLOURS ? TINT[n] : 0x505050FFu);
            if (n >= HUD_NUMBER) { snprintf(d, sizeof d, "%d", n - HUD_NUMBER); text(PX + s->poly[i].xy[0] * ZOOM + 12, PY + s->poly[i].xy[1] * ZOOM + 26, d, WHITE, ZOOM); } }
        dash_ascii(t, sizeof t, s->dist); dash_ascii(u, sizeof u, s->unit);
        snprintf(d, sizeof d, "%s %s", t, u); text(PX + 100 * ZOOM, PY + 96 * ZOOM, d, AMBER, ZOOM);
    } else text(PX + 60, 220, "nothing is sent", GREY, ZOOM);
    text(596, 40, title, AMBER, ZOOM);
    for (k = top; k < n && k < top + ROWS; k++) {
        int y = 92 + 52 * (k - top);
        if (k == sel) { box(584, y - 12, 1276, y + 36, AMBER); if (!held) box(587, y - 9, 1273, y + 33, BG); }
        text(596, y, r[k].text, k == sel && held ? BG : r[k].dim ? GREY : WHITE, ZOOM);
    }
    text(596, 430, foot, warn ? RED : GREY, 2);
    if (cf_lmgr_commit(&LM, 0, 0, W, H_) == 0) a->screen_owned = 1; else printf("HUD screen: commit failed\n");
}
