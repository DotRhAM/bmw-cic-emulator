/* revband.c -- see revband.h.  y down: up from the lower left, a bend, then level to the right.  All within 113: the display shows about 115 of the
 * 126 points (docs/hud.md) */
#include <math.h>
#include "revband.h"
#define X0 5.0
#define Y0 65.0                                  /* 45 degrees: each step a whole point, so nothing of a shorter band shows under a longer one */
#define XB 36.0                                  /* the bend */
#define YB 34.0
#define X1 113.0
#define FILLS 48                                 /* steps of the band */
static double len1, k_bend, ux, uy;              /* the slope: its length, its share of the way, its direction */

static void at(double k, double off, int slope, double *x, double *y)        /* k 0..1 along the edge, off below it */
{
    double nx = -uy, ny = ux, s = k * (len1 + X1 - XB), mx = XB + nx * off / (ny + 1);        /* mx: where both offset lines meet */
    if (slope) { double q = floor(ux * s + 0.5); *x = X0 + q + nx * off; *y = Y0 - q + ny * off; } else { *x = XB + s - len1; *y = YB + off; }
    if (fabs(k - k_bend) < 1e-6 || (slope ? *x > mx : *x < mx)) { *x = mx; *y = YB + off; }   /* never past the bend: a longer band covers a shorter one */
}
static unsigned char pt(double v) { return (unsigned char)(v < 0 ? 0 : v > 125 ? 125 : v + 0.5); }
static void piece(HudScene *s, double a, double b, double off, double w, int colour, int slope)
{
    static const int C[4][2] = { { 0, 0 }, { 1, 0 }, { 1, 1 }, { 0, 1 } }; HudPoly *p; int i; double x, y;
    if (b - a < 0.004 || s->npoly == HUD_POLYS) return;
    p = &s->poly[s->npoly++]; p->n = 4; p->colour = (unsigned char)colour;
    for (i = 0; i < 4; i++) { at(C[i][0] ? b : a, off + C[i][1] * w, slope, &x, &y);
        p->xy[2 * i] = pt(x); p->xy[2 * i + 1] = pt(y); }
}
static void strip(HudScene *s, double a, double b, double off, double w, int colour)
{
    if (a < k_bend) piece(s, a, b < k_bend ? b : k_bend, off, w, colour, 1);
    if (b > k_bend) piece(s, a > k_bend ? a : k_bend, b, off, w, colour, 0);
}
/* a big letter below the band: strokes L and R (whole height), l and r (upper half), m and n (lower half), T M B across, / and \\ */
static void stroke(HudScene *s, int x0, int y0, int x1, int y1, int x2, int y2, int x3, int y3)
{
    HudPoly *p; unsigned char v[8]; v[0] = x0; v[1] = y0; v[2] = x1; v[3] = y1; v[4] = x2; v[5] = y2; v[6] = x3; v[7] = y3;
    if (s->npoly == HUD_POLYS) return;
    p = &s->poly[s->npoly++]; p->n = 4; p->colour = HUD_PLAIN; memcpy(p->xy, v, 8);
}
static void letter(HudScene *s, int gear)
{
    static const char *const G[11] = { "LR\\", "R", "TrMmB", "TMBR", "lMR", "TlMnB", "LTMBn", "TR", "LRTMB", "lTMBR", "LTrM\\" }; const char *c;
    enum { LX = 60, RX = 90, TY = 76, BY = 113, W = 6, MY = (TY + BY) / 2 };
    if (gear < 0 || gear > 10) return;
    for (c = G[gear]; *c; c++) {
        int x = strchr("Llm", *c) ? LX : RX - W, y0 = strchr("mn", *c) ? MY : TY, y1 = strchr("lr", *c) ? MY : BY;
        if (*c == '\\') { int y = gear == 10 ? MY : TY; stroke(s, LX + W, y, LX + 2 * W + 1, y, RX - (gear == 10 ? 0 : W), BY, RX - (gear == 10 ? 0 : W) - W - 1, BY); }
        else if (strchr("TMB", *c)) { int y = *c == 'T' ? TY : *c == 'M' ? MY - W / 2 : BY - W; stroke(s, LX, y, RX, y, RX, y + W, LX, y + W); }
        else stroke(s, x, y0, x + W, y0, x + W, y1, x, y1);
    }
}
void revband(HudScene *s, double rpm, double max, double top, int gear)
{
    double dx = XB - X0, dy = YB - Y0, k, soon = max * 0.9; int m;
    len1 = sqrt(dx * dx + dy * dy); ux = dx / len1; uy = dy / len1; k_bend = len1 / (len1 + X1 - XB);
    /* few changes of colour, and the band itself last: then it can be painted on while the speed rises (hud app, grow.h) */
    strip(s, soon / top, max / top, 4, 4, HUD_WARN); strip(s, max / top, 1, 4, 4, HUD_RED);
    strip(s, 0, 1, 0, 3, HUD_PLAIN);
    for (m = 2000; m < top; m += 2000) {         /* marks below the level part; inside the bend there is no room */
        double q = m / top;
        if (q > k_bend + 0.02) piece(s, q - 0.008, q + 0.008, 29, 6, HUD_PLAIN, 0);
    }
    letter(s, gear);
    k = floor((rpm < 0 ? 0 : rpm > top ? top : rpm) / top * FILLS + 0.5) / FILLS;
    strip(s, 0, k, 10, 16, rpm >= max ? HUD_RED : rpm >= soon ? HUD_WARN : HUD_PLAIN);
}
