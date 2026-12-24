/* grow.h -- can a new picture be painted over the one on show?  Tested on the Mac: tests/test_hud.py */
#ifndef HUD_GROW_H
#define HUD_GROW_H
#include "hudfeed.h"
static int hud_covers(const HudPoly *p, const HudPoly *q)                  /* convex p holds every point of q, but for one point of rounding */
{
    int i, k, area = 0;
    for (i = 0; i < p->n; i++) { const unsigned char *a = p->xy + 2 * i, *b = p->xy + 2 * ((i + 1) % p->n); area += a[0] * b[1] - b[0] * a[1]; }
    for (i = 0; area && i < p->n; i++) for (k = 0; k < q->n; k++) {
        const unsigned char *a = p->xy + 2 * i, *b = p->xy + 2 * ((i + 1) % p->n), *c = q->xy + 2 * k; int dx = b[0] - a[0], dy = b[1] - a[1];
        long out = (dx * (c[1] - a[1]) - dy * (c[0] - a[0])) * (area > 0 ? -1 : 1);
        if (out > 0 && out * out > dx * dx + dy * dy) return 0;
    }
    return area != 0;
}
static int hud_apart(const HudPoly *p, const HudPoly *q)                   /* their boxes do not touch */
{
    int i, k, lo[2][2], hi[2][2]; const HudPoly *r[2]; r[0] = p; r[1] = q;
    for (k = 0; k < 2; k++) for (lo[k][0] = lo[k][1] = 255, hi[k][0] = hi[k][1] = 0, i = 0; i < 2 * r[k]->n; i++) {
        int v = r[k]->xy[i]; if (v < lo[k][i & 1]) lo[k][i & 1] = v; if (v > hi[k][i & 1]) hi[k][i & 1] = v;
    }
    return hi[0][0] < lo[1][0] || hi[1][0] < lo[0][0] || hi[0][1] < lo[1][1] || hi[1][1] < lo[0][1];
}
/* the shapes of S to paint over OLD so that the display shows S: how many, their numbers in todo; -1: something got smaller, moved, or lies under
 * another shape */
static int hud_grown(const HudScene *s, const HudScene *old, int *todo)
{
    unsigned i, k; int n = 0;
    if (s->npoly < old->npoly || !old->npoly) return -1;
    for (i = 0; i < s->npoly; i++) {
        if (i < old->npoly && !memcmp(&s->poly[i], &old->poly[i], sizeof s->poly[i])) continue;
        if (i < old->npoly && !hud_covers(&s->poly[i], &old->poly[i])) return -1;
        for (k = i + 1; k < s->npoly; k++) if (k < old->npoly && !memcmp(&s->poly[k], &old->poly[k], sizeof s->poly[k]) && !hud_apart(&s->poly[i], &s->poly[k])) return -1;
        todo[n++] = i;
    }
    return n;
}
#endif
