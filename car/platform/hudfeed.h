/* hudfeed.h -- how ANY app puts something on the head-up display.  The hud app (car/apps/hud) finds the app by itself; the user orders the
 * sources and switches them on and off on its dashboard.  Nothing in the hud app knows what a source is about.
 *
 *     HudFeed *f = hudfeed_open("oil", "Oil temperature");       name: a-z 0-9 _ -, the app's name; the title is shown on the dashboard
 *     HudScene s; memset(&s, 0, sizeof s);
 *     s.visible = 1; hud_text(s.street, 24, "Oil"); hud_text(s.dist, 12, "92"); hud_text(s.unit, 6, "C");
 *     hudfeed_put(f, &s);                                        at least once a second, changed or not
 *
 * visible 0 = nothing to say now: the next source gets the display.  An app that stops calling is dropped after 3 s.
 * RAM only (/dev/shmem/hud-NAME), one writer.  Without the hud app nothing reads it and nothing else happens. */
#ifndef HUDFEED_H
#define HUDFEED_H
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/mman.h>
#define HUDFEED_DIR     "/dev/shmem"
#define HUDFEED_PREFIX  "hud-"
#define HUDFEED_MAGIC   0x46445548u     /* "HUDF" */
#define HUDFEED_VERSION 1
#define HUD_POLYS   20
#define HUD_POINTS  8
#define HUD_STALE_MS 3000
enum { HUD_PLAIN, HUD_WARN, HUD_RED, HUD_GREEN, HUD_COLOURS };             /* what a shape means; the user says on the hud app's screen which of the display's colours that is */
#define HUD_NUMBER 16                    /* 16 + n: the display's own colour n (0..15), for the hud app's colour chart */
typedef struct { unsigned char n, colour, xy[2 * HUD_POINTS]; } HudPoly;          /* 3 to 8 points, convex, 0..125, y down.  Each costs 0.12 s to draw */
typedef struct {
    unsigned visible;
    unsigned short street[24], dist[12], unit[6];                         /* the three texts: top line, value, its unit (UTF-16, 0 at the end) */
    unsigned npoly;
    HudPoly poly[HUD_POLYS];                                              /* the drawing, 126 x 126; BMW's own arrows stay within 31..95 */
} HudScene;
typedef struct {
    unsigned magic, version, size;
    volatile unsigned seq, beat;        /* seq odd while scene is written */
    char title[24];
    HudScene scene;
} HudFeed;
#define HUDFEED_VALID(f) ((f)->magic == HUDFEED_MAGIC && (f)->version == HUDFEED_VERSION && (f)->size == sizeof(HudFeed))

static __inline__ HudFeed *hudfeed_open(const char *name, const char *title)
{
    char p[40]; HudFeed *f; int fd;
    snprintf(p, sizeof p, "/" HUDFEED_PREFIX "%.15s", name);
    if ((fd = shm_open(p, O_RDWR | O_CREAT, 0644)) < 0) return 0;
    ftruncate(fd, sizeof *f);
    f = (HudFeed *)mmap(0, sizeof *f, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); close(fd);
    if (f == (HudFeed *)MAP_FAILED) return 0;
    f->magic = 0; memset((void *)&f->scene, 0, sizeof f->scene); f->seq = 0;
    snprintf(f->title, sizeof f->title, "%s", title);
    f->version = HUDFEED_VERSION; f->size = sizeof *f;
    __asm__ __volatile__("" ::: "memory"); f->magic = HUDFEED_MAGIC;
    return f;
}
static __inline__ void hudfeed_put(HudFeed *f, const HudScene *s)
{
    if (!f) return;
    if (memcmp((const void *)&f->scene, s, sizeof *s)) {
        f->seq |= 1; __asm__ __volatile__("" ::: "memory");
        memcpy((void *)&f->scene, s, sizeof *s);
        __asm__ __volatile__("" ::: "memory"); f->seq++;
    }
    f->beat++;
}
/* 1: nothing in it is out of range */
static __inline__ int hud_scene_ok(const HudScene *s)
{
    unsigned i, k;
    if (s->npoly > HUD_POLYS || s->street[23] || s->dist[11] || s->unit[5]) return 0;
    for (i = 0; i < s->npoly; i++) {
        if (s->poly[i].n < 3 || s->poly[i].n > HUD_POINTS || (s->poly[i].colour >= HUD_COLOURS && s->poly[i].colour < HUD_NUMBER) || s->poly[i].colour >= HUD_NUMBER + 16) return 0;
        for (k = 0; k < 2u * s->poly[i].n; k++) if (s->poly[i].xy[k] > 125) return 0;
    }
    return 1;
}
/* a consistent copy: 1, or 0 (a writer that died halfway, or values out of range) */
static __inline__ int hud_scene_copy(HudScene *to, const HudScene *from, const volatile unsigned *seq)
{
    int t; unsigned q;
    for (t = 0; t < 20; t++) {
        q = *seq; __asm__ __volatile__("" ::: "memory");
        memcpy(to, (const void *)from, sizeof *to);
        __asm__ __volatile__("" ::: "memory");
        if (!(q & 1) && q == *seq) return hud_scene_ok(to);
        usleep(1000);
    }
    return 0;
}
/* UTF-8 -> UTF-16, at most max - 1 characters; a text that is cut ends in ".." */
static __inline__ void hud_text(unsigned short *to, int max, const char *from)
{
    const unsigned char *p = (const unsigned char *)from; int n = 0;
    while (*p) {
        unsigned v = *p++; int more = v >= 0xf0 ? 3 : v >= 0xe0 ? 2 : v >= 0xc0 ? 1 : 0;
        if (v >= 0x80 && !more) continue;                /* a stray byte */
        if (more) v &= 0x3f >> more;
        while (more && (*p & 0xc0) == 0x80) { v = v << 6 | (*p++ & 0x3f); more--; }
        if (more || v < 32) continue;
        if (v > 0xffff) v = '?';
        if (n == max - 1) { to[n - 1] = to[n - 2] = '.'; break; }
        to[n++] = (unsigned short)v;
    }
    to[n] = 0;
}
#endif
