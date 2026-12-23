/* hudnav.c -- arrows of a few convex polygons, inside 31..95 of the 126 x 126 canvas like BMW's own (docs/hud.md) */
#include <stdio.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include <sys/stat.h>
#include "hudnav.h"
#define ALIVE_MS 5000                   /* libcicaa renews alive_ms about once a second */
#define RAD (3.14159265 / 180.0)

static void put(HudPoly *p, double x, double y)
{
    p->xy[2 * p->n] = (unsigned char)(x + 0.5); p->xy[2 * p->n + 1] = (unsigned char)(y + 0.5); p->n++;
}
static HudPoly *add(HudScene *s)
{
    HudPoly *p = &s->poly[s->npoly < HUD_POLYS ? s->npoly++ : HUD_POLYS - 1];
    p->n = 0; return p;
}
static void bar(HudScene *s, double x0, double y0, double x1, double y1, double w)
{
    double dx = x1 - x0, dy = y1 - y0, l = sqrt(dx * dx + dy * dy); HudPoly *p = add(s);
    dx *= w / 2 / l; dy *= w / 2 / l;
    put(p, x0 - dy, y0 + dx); put(p, x0 + dy, y0 - dx); put(p, x1 + dy, y1 - dx); put(p, x1 - dy, y1 + dx);
}
/* deg: 0 up, 90 right */
static void head(HudScene *s, double x, double y, double deg)
{
    double c = sin(deg * RAD), d = -cos(deg * RAD); HudPoly *p = add(s);
    put(p, x + 18 * c, y + 18 * d); put(p, x - 15 * d, y + 15 * c); put(p, x + 15 * d, y - 15 * c);
}
static void joint(HudScene *s, double x, double y, double r)
{
    int i; HudPoly *p = add(s);
    for (i = 0; i < 8; i++) put(p, x + r * cos((45 * i + 22.5) * RAD), y + r * sin((45 * i + 22.5) * RAD));
}
static void turn(HudScene *s, double deg)
{
    double c = sin(deg * RAD), d = -cos(deg * RAD), sharp = deg > 100 || deg < -100, y = sharp ? 46 : 66, l = sharp ? 27 : 17;
    if (deg == 0) { bar(s, 63, 95, 63, 48, 12); head(s, 63, 50, 0); return; }
    bar(s, 63, 95, 63, y, 12); joint(s, 63, y, 6.5);
    bar(s, 63, y, 63 + l * c, y + l * d, 12); head(s, 63 + (l - 3) * c, y + (l - 3) * d, deg);
}
static void uturn(HudScene *s, int side)                 /* side: -1 left, 1 right */
{
    double a = 63 - 15 * side, b = 63 + 15 * side;
    bar(s, a, 95, a, 42, 12); joint(s, a, 42, 6.5); bar(s, a, 42, b, 42, 12); joint(s, b, 42, 6.5);
    bar(s, b, 42, b, 72, 12); head(s, b, 70, 180);
}
/* two ways, the one to take with the head */
static void fork_(HudScene *s, int side) { turn(s, 40 * side); bar(s, 63, 66, 63 - 20 * side, 42, 5); }
/* in from below, `go` degrees round the circle (cw: clockwise, left-hand traffic), out.  go 0: exit not known, the whole circle */
static void roundabout(HudScene *s, int cw, int go)
{
    double r = 15, x = 63, y = 62, a, out; int i, n, all = go <= 0, k = cw ? 1 : -1;
    if (all) go = 360; else if (go < 30) go = 30; else if (go > 330) go = 330;      /* the way out beside the way in, not on it */
    n = go / 45; if (n < 1) n = 1; if (n > 8) n = 8;
    bar(s, x, 95, x, y + r, 10);
    for (i = 0; i < n; i++) {                            /* 180 = where we come in, on the lower side */
        double a0 = (180 + k * (double)go * i / n) * RAD, a1 = (180 + k * (double)go * (i + 1) / n) * RAD;
        HudPoly *p = add(s);
        put(p, x + 11 * sin(a0), y - 11 * cos(a0)); put(p, x + 19 * sin(a0), y - 19 * cos(a0));
        put(p, x + 19 * sin(a1), y - 19 * cos(a1)); put(p, x + 11 * sin(a1), y - 11 * cos(a1));
    }
    if (all) return;
    out = 180 + k * go; a = out * RAD;
    bar(s, x + r * sin(a), y - r * cos(a), x + (r + 8) * sin(a), y - (r + 8) * cos(a), 10);
    { double c = sin(a), d = -cos(a); HudPoly *p = add(s);
      put(p, x + 33 * c, y + 33 * d); put(p, x + 20 * c - 11 * d, y + 20 * d + 11 * c); put(p, x + 20 * c + 11 * d, y + 20 * d - 11 * c); }
}
static void flag(HudScene *s)
{
    HudPoly *p; bar(s, 50, 95, 50, 34, 7);
    p = add(s); put(p, 54, 34); put(p, 88, 48); put(p, 54, 62);
}

/* type: androidx.car.app.navigation.model.Maneuver.  0: no drawing for it */
static int arrow(HudScene *s, int type, int has_angle, int angle)
{
    switch (type) {
    case 1: case 2: case 36: case 40: turn(s, 0); break;
    case 3: case 25: case 27: fork_(s, -1); break;
    case 4: case 26: case 28: fork_(s, 1); break;
    case 5: case 13: case 21: turn(s, -45); break;
    case 6: case 14: case 22: turn(s, 45); break;
    case 7: case 15: case 23: case 41: turn(s, -90); break;
    case 8: case 16: case 24: case 42: turn(s, 90); break;
    case 9: case 17: turn(s, -135); break;
    case 10: case 18: turn(s, 135); break;
    case 11: case 19: uturn(s, -1); break;
    case 12: case 20: uturn(s, 1); break;
    case 29: turn(s, 0); break;
    case 30: case 31: case 34: case 35: case 45: case 46: roundabout(s, 0, has_angle ? angle : 0); break;
    case 32: case 33: case 43: case 44: roundabout(s, 1, has_angle ? angle : 0); break;
    case 39: flag(s); break;
    default: return 0;
    }
    return 1;
}

static const char *const UNITS[8] = { "", "m", "km", "km", "mi", "mi", "ft", "yd" };
int scene_nav(HudScene *s, const struct aa_nav_shm *g, unsigned now_ms)
{
    char d[24], road[sizeof g->road + 16];
    memset(s, 0, sizeof *s);
    if (!g->alive_ms || (int)(now_ms - g->alive_ms) > ALIVE_MS /* signed: it may be renewed just after now_ms was read */ || (g->status != 1 && g->status != 3)) return 0;
    if (!arrow(s, g->type, g->has_angle, g->angle) && !g->road[0]) return 0;
    if (g->exit_number > 0) snprintf(road, sizeof road, "%d: %s", g->exit_number, g->road);
    else snprintf(road, sizeof road, "%s", g->road);
    hud_text(s->street, 22, road);                       /* one line of about 21 letters on an F model (Pedro98XX; not measured here) */
    if (g->distance[0] && g->unit >= 1 && g->unit <= 7) { hud_text(s->dist, 12, g->distance); hud_text(s->unit, 6, UNITS[g->unit]); }
    else if (g->meters >= 0) {
        if (g->meters < 1000) snprintf(d, sizeof d, "%d", g->meters); else snprintf(d, sizeof d, "%d.%d", g->meters / 1000, g->meters % 1000 / 100);
        hud_text(s->dist, 12, d); hud_text(s->unit, 6, g->meters < 1000 ? "m" : "km");
    }
    s->visible = 1;
    return 1;
}

void hudnav_tick(void)
{
    static volatile struct aa_nav_shm *n; static HudFeed *f; static unsigned last; struct aa_nav_shm g; HudScene s; struct timespec t; struct stat st; unsigned now, q; int i, fd;
    clock_gettime(CLOCK_MONOTONIC, &t); now = (unsigned)(t.tv_sec * 1000ULL + t.tv_nsec / 1000000);
    if (last && (int)(now - last) < 200) return;
    last = now ? now : 1;
    if (!n) {
        void *m;
        if ((fd = shm_open(AA_NAV_NAME, O_RDONLY, 0)) < 0) return;
        /* libcicaa makes it in another thread, first the name, then the size: touched in between, it is a SIGBUS */
        m = fstat(fd, &st) || st.st_size < (long)sizeof g ? MAP_FAILED : mmap(0, sizeof g, PROT_READ, MAP_SHARED, fd, 0); close(fd);
        if (m == MAP_FAILED) return;
        n = (volatile struct aa_nav_shm *)m;
    }
    if (!f && !(f = hudfeed_open("aa", "Android Auto"))) return;
    memset(&s, 0, sizeof s);
    for (i = 0; i < 5; i++) {
        q = n->seq; __asm__ __volatile__("" ::: "memory");
        memcpy(&g, (const void *)n, sizeof g);
        __asm__ __volatile__("" ::: "memory");
        if (!(q & 1) && q == n->seq) { if (g.magic == AA_NAV_MAGIC && g.size == sizeof g) scene_nav(&s, &g, now); break; }
    }
    if (i < 5) hudfeed_put(f, &s);
}
