/* revband.c -- see revband.h.  126 x 126 points, y down: up from the lower left, a bend, then level to the right */
#include <math.h>
#include "revband.h"
#define X0 5.0
#define Y0 78.0
#define XB 36.0                                  /* the bend */
#define YB 42.0
#define X1 121.0
#define FILLS 24                                 /* steps of the band: every new drawing takes the display a second or so */
static double len1, k_bend, ux, uy;              /* the slope: its length, its share of the way, its direction */

static void at(double k, double off, int slope, double *x, double *y)        /* k 0..1 along the edge, off below it */
{
    double nx = -uy, ny = ux, s;
    if (fabs(k - k_bend) < 1e-6) {               /* the bend: where both offset lines meet */
        double mx = nx, my = ny + 1, f = 1 / my;
        *x = XB + mx * off * f; *y = YB + off; return;
    }
    s = k * (len1 + X1 - XB);
    if (slope) { *x = X0 + ux * s + nx * off; *y = Y0 + uy * s + ny * off; } else { *x = XB + s - len1; *y = YB + off; }
}
static unsigned char pt(double v) { return (unsigned char)(v < 0 ? 0 : v > 125 ? 125 : v + 0.5); }
static void piece(HudScene *s, double a, double b, double off, double w, int colour, int slope)
{
    static const int C[4][2] = { { 0, 0 }, { 1, 0 }, { 1, 1 }, { 0, 1 } }; HudPoly *p; int i; double x, y;
    if (b - a < 0.004 || s->npoly == HUD_POLYS) return;
    p = &s->poly[s->npoly++]; p->n = 4; p->colour = (unsigned char)colour;
    for (i = 0; i < 4; i++) { at(C[i][0] ? b : a, off + C[i][1] * w, slope, &x, &y);
        if (!slope && i == 2) { double in, no; at(a, off + w, 0, &in, &no); if (x < in) x = in; }     /* just behind the bend: never past the inner corner, or it is not convex */
        p->xy[2 * i] = pt(x); p->xy[2 * i + 1] = pt(y); }
}
static void strip(HudScene *s, double a, double b, double off, double w, int colour)
{
    if (a < k_bend) piece(s, a, b < k_bend ? b : k_bend, off, w, colour, 1);
    if (b > k_bend) piece(s, a > k_bend ? a : k_bend, b, off, w, colour, 0);
}
void revband(HudScene *s, double rpm, double max, double top)
{
    double dx = XB - X0, dy = YB - Y0, k, soon = max * 0.9; int m;
    len1 = sqrt(dx * dx + dy * dy); ux = dx / len1; uy = dy / len1; k_bend = len1 / (len1 + X1 - XB);
    strip(s, 0, 1, 0, 3, HUD_PLAIN);
    strip(s, soon / top, max / top, 4, 4, HUD_WARN); strip(s, max / top, 1, 4, 4, HUD_RED);
    k = floor((rpm < 0 ? 0 : rpm > top ? top : rpm) / top * FILLS + 0.5) / FILLS;
    strip(s, 0, k, 10, 16, rpm >= max ? HUD_RED : rpm >= soon ? HUD_WARN : HUD_PLAIN);
    for (m = 2000; m < top; m += 2000) {         /* marks below the level part; inside the bend there is no room */
        double q = m / top;
        if (q > k_bend + 0.02) piece(s, q - 0.008, q + 0.008, 29, 6, HUD_PLAIN, 0);
    }
}
