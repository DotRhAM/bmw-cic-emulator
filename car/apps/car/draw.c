/* draw.c -- see draw.h */
#include <math.h>
#include <string.h>
#include "draw.h"
#include "font.h"
static const Font *const F[] = { &F_SMALL, &F_MID, &F_BIG, &F_HUGE };

static uint32_t mix(uint32_t a, uint32_t b, unsigned k)                    /* k 0..16 of b */
{
    uint32_t r = 0xff; int s;
    for (s = 8; s < 32; s += 8) r |= ((((a >> s) & 255) * (16 - k) + ((b >> s) & 255) * k) >> 4) << s;
    return r;
}
static void dot(Canvas *c, int x, int y, uint32_t col, unsigned k)
{
    uint32_t *p;
    if (!k || x < 0 || y < 0 || x >= c->w || y >= c->h) return;
    p = c->px + (size_t)y * c->pitch + x; *p = k >= 16 ? col : mix(*p, col, k);
}
void box(Canvas *c, int x, int y, int w, int h, uint32_t col)
{
    int i, j;
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > c->w) w = c->w - x;
    if (y + h > c->h) h = c->h - y;
    for (j = 0; j < h; j++) { uint32_t *p = c->px + (size_t)(y + j) * c->pitch + x; for (i = 0; i < w; i++) p[i] = col; }
}
static unsigned cover(double d) { return d <= -0.5 ? 16 : d >= 0.5 ? 0 : (unsigned)((0.5 - d) * 16 + 0.5); }      /* d: distance outside the edge */
static void round_(Canvas *c, int x, int y, int w, int h, int r, uint32_t col)
{
    int i, j;
    box(c, x + r, y, w - 2 * r, h, col); box(c, x, y + r, r, h - 2 * r, col); box(c, x + w - r, y + r, r, h - 2 * r, col);
    for (j = 0; j < r; j++) for (i = 0; i < r; i++) {
        unsigned k = cover(sqrt((r - i - 0.5) * (r - i - 0.5) + (r - j - 0.5) * (r - j - 0.5)) - r);
        dot(c, x + i, y + j, col, k); dot(c, x + w - 1 - i, y + j, col, k); dot(c, x + i, y + h - 1 - j, col, k); dot(c, x + w - 1 - i, y + h - 1 - j, col, k);
    }
}
void panel(Canvas *c, int x, int y, int w, int h, uint32_t fill, uint32_t edge, int t)
{
    round_(c, x, y, w, h, 7, edge); round_(c, x + t, y + t, w - 2 * t, h - 2 * t, 6, fill);
}
static const Glyph *glyph(const Font *f, unsigned char ch)
{
    int i = f->n > 90 ? (ch >= 32 && ch <= 127 ? ch - 32 : '?' - 32) : 0;
    if (f->n > 90) return &f->g[i];
    for (; i < f->n; i++) if (f->g[i].ch == ch) return &f->g[i];
    return 0;
}
int text_h(int font) { return F[font]->h; }
int text_w(int font, const char *s) { int w = 0; const Glyph *g; for (; *s; s++) if ((g = glyph(F[font], (unsigned char)*s))) w += g->w; return w; }
int text(Canvas *c, int font, int x, int y, const char *s, uint32_t col, int max)
{
    const Font *f = F[font]; const Glyph *g; int end = max ? x + max : 1 << 20, i, j;
    for (; *s; s++) {
        const unsigned char *p; int row;
        if (!(g = glyph(f, (unsigned char)*s))) continue;
        if (x + g->w > end) break;
        row = (g->w + 1) / 2; p = f->px + g->at;
        for (j = 0; j < f->h; j++, p += row) for (i = 0; i < g->w; i++) { unsigned k = i & 1 ? p[i / 2] & 15 : p[i / 2] >> 4; if (k) dot(c, x + i, y + j, col, k == 15 ? 16 : k); }
        x += g->w;
    }
    return x;
}
void text_r(Canvas *c, int font, int right, int y, const char *s, uint32_t col) { text(c, font, right - text_w(font, s), y, s, col, 0); }
void text_c(Canvas *c, int font, int mid, int y, const char *s, uint32_t col) { text(c, font, mid - text_w(font, s) / 2, y, s, col, 0); }
void disc(Canvas *c, int cx, int cy, int r, uint32_t col)
{
    int i, j;
    for (j = -r - 1; j <= r + 1; j++) for (i = -r - 1; i <= r + 1; i++) dot(c, cx + i, cy + j, col, cover(sqrt((double)i * i + j * j) - r));
}
/* 220 degrees, open at the bottom */
void gauge(Canvas *c, int cx, int cy, int r, int thick, double v, double warn)
{
    int i, j; double in = r - thick;
    v = v < 0 ? 0 : v > 1 ? 1 : v;
    for (j = -r - 1; j <= r / 2; j++) for (i = -r - 1; i <= r + 1; i++) {
        double d2 = (double)i * i + (double)j * j, d, a; unsigned k, q;
        if (d2 < (in - 1) * (in - 1) || d2 > (r + 1.0) * (r + 1)) continue;
        a = (atan2(j, i) * 57.29578 + 360 - 160); while (a >= 360) a -= 360;
        if (a > 220) continue;
        d = sqrt(d2); k = cover(d - r); q = cover(in - d); if (q < k) k = q;
        a /= 220;
        dot(c, cx + i, cy + j, a > v ? (a >= warn ? 0x7A2A10FFu : C_LINE) : a >= warn ? C_FOCUS : C_CREAM, k);
    }
}
void arc(Canvas *c, int cx, int cy, int r, int thick, double from, double to, uint32_t col)
{
    int i, j; double in = r - thick;
    for (j = -r - 1; j <= r + 1; j++) for (i = -r - 1; i <= r + 1; i++) {
        double d2 = (double)i * i + (double)j * j, d, a; unsigned k, q;
        if (d2 < (in - 1) * (in - 1) || d2 > (r + 1.0) * (r + 1)) continue;
        a = atan2(j, i) * 57.29578; while (a < from) a += 360;
        if (a > to) continue;
        d = sqrt(d2); k = cover(d - r); q = cover(in - d); dot(c, cx + i, cy + j, col, q < k ? q : k);
    }
}
void spoke(Canvas *c, double x0, double y0, double x1, double y1, double w0, double w1, uint32_t col)
{
    double dx = x1 - x0, dy = y1 - y0, l = sqrt(dx * dx + dy * dy), m = (w0 > w1 ? w0 : w1) + 1; int x, y;
    if (l < 1) return;
    dx /= l; dy /= l;
    for (y = (int)((y0 < y1 ? y0 : y1) - m); y <= (y0 > y1 ? y0 : y1) + m; y++) for (x = (int)((x0 < x1 ? x0 : x1) - m); x <= (x0 > x1 ? x0 : x1) + m; x++) {
        double a = (x - x0) * dx + (y - y0) * dy, b = fabs((y - y0) * dx - (x - x0) * dy);
        if (a >= 0 && a <= l) dot(c, x, y, col, cover(b - (w0 + (w1 - w0) * a / l) / 2));
    }
}
void graph(Canvas *c, int x, int y, int w, int h, const float *v, int n, int full, double lo, double hi, uint32_t col)
{
    int i, k, last = -1;
    for (i = 0; i <= 4; i++) box(c, x, y + (h - 1) * i / 4, w, 1, C_LINE);
    for (i = 0; i < w; i++) {
        double at = (double)i * (full - 1) / (w - 1) - (full - n), a, b, t; int m = (int)floor(at), yy;
        if (at < 0 || m >= n || v[m] < -1e8f) { last = -1; continue; }
        a = v[m]; b = m + 1 < n && v[m + 1] > -1e8f ? v[m + 1] : a; t = a + (b - a) * (at - m); t = (t - lo) / (hi - lo); t = t < 0 ? 0 : t > 1 ? 1 : t;
        yy = y + (int)((1 - t) * (h - 3)) ;
        if (last < 0) last = yy;
        for (k = yy < last ? yy : last; k <= (yy < last ? last : yy); k++) box(c, x + i, k, 1, 3, col);
        last = yy;
    }
}
