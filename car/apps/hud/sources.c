/* sources.c -- see sources.h.  hud.conf (written by the app only): one line per source in the user's order, "on|off NAME TITLE" */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <dirent.h>
#include <sys/stat.h>
#include "sources.h"

static int find(const Sources *l, const char *name)
{
    int i;
    for (i = 0; i < l->n && strcmp(l->s[i].name, name); i++) ;
    return i < l->n ? i : -1;
}
static int valid(const char *n) { return *n && strlen(n) < 16 && strspn(n, "abcdefghijklmnopqrstuvwxyz0123456789_-") == strlen(n); }
static Source *add(Sources *l, const char *name, const char *title, int on)
{
    Source *s;
    if (l->n == SRC_MAX || !valid(name) || find(l, name) >= 0) return 0;
    s = &l->s[l->n++]; memset(s, 0, sizeof *s);
    snprintf(s->name, sizeof s->name, "%s", name); snprintf(s->title, sizeof s->title, "%s", *title ? title : name); s->on = on;
    return s;
}
void src_load(Sources *l, const char *conf)
{
    FILE *f = fopen(conf, "r"); char b[128], on[8], name[17], title[25];
    memset(l, 0, sizeof *l);
    while (f && fgets(b, sizeof b, f)) {
        title[0] = 0;
        if (b[0] != '#' && sscanf(b, "%7s %16s %24[^\n]", on, name, title) >= 2 && (!strcmp(on, "on") || !strcmp(on, "off"))) add(l, name, title, on[1] == 'n');
    }
    if (f) fclose(f);
    add(l, SRC_TEST, "Test picture", 0);
}
int src_save(const Sources *l, const char *conf)
{
    char tmp[256]; FILE *f; int i, pass, e = 0;
    snprintf(tmp, sizeof tmp, "%s.tmp", conf);
    for (pass = 0; pass < 2; pass++) {            /* a new file, then its name; in place where rename is missing (emulator) */
        if (!(f = fopen(pass ? conf : tmp, "w"))) return errno;
        fprintf(f, "# written by the head-up display app: its dashboard sets the order and on/off\n");
        for (i = 0; i < l->n; i++) fprintf(f, "%s %s %s\n", l->s[i].on ? "on" : "off", l->s[i].name, l->s[i].title);
        e = ferror(f) ? EIO : 0;
        if (fclose(f) && !e) e = errno;
        if (!pass && !e && !rename(tmp, conf)) return 0;
        if (!pass) remove(tmp);
    }
    return e;
}
void src_move(Sources *l, int from, int to)
{
    static Source t;
    if (from < 0 || to < 0 || from >= l->n || to >= l->n || from == to) return;
    t = l->s[from];
    if (from < to) memmove(&l->s[from], &l->s[from + 1], (to - from) * sizeof t);
    else memmove(&l->s[to + 1], &l->s[to], (from - to) * sizeof t);
    l->s[to] = t;
}
static volatile HudFeed *map(const char *dir, const char *file)
{
    char p[300]; struct stat st; void *m; int fd;
    snprintf(p, sizeof p, "%s/%s", dir, file);
    if ((fd = open(p, O_RDONLY)) < 0) return 0;
    m = fstat(fd, &st) || st.st_size < (long)sizeof(HudFeed) ? MAP_FAILED : mmap(0, sizeof(HudFeed), PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    return m == MAP_FAILED ? 0 : (volatile HudFeed *)m;
}
static int installed(const char *appsdir, const char *name)
{
    char p[300]; struct stat st;
    snprintf(p, sizeof p, "%s/%s", appsdir, name);
    return !stat(p, &st) || stat(appsdir, &st);
}
int src_scan(Sources *l, const char *shmdir, const char *appsdir)
{
    DIR *d = opendir(shmdir); struct dirent *e; int i, changed = 0; const int pre = sizeof HUDFEED_PREFIX - 1;
    while (d && (e = readdir(d))) {
        const char *name = e->d_name + pre; volatile HudFeed *f; Source *s; char title[24];
        if (strncmp(e->d_name, HUDFEED_PREFIX, pre) || !valid(name) || !strcmp(name, SRC_TEST) || !installed(appsdir, name)) continue;
        i = find(l, name);
        if ((i >= 0 && l->s[i].f) || !(f = map(shmdir, e->d_name))) continue;
        if (!HUDFEED_VALID(f)) { munmap((void *)f, sizeof *f); continue; }         /* being made, or made for another version */
        memcpy(title, (const void *)f->title, sizeof title); title[23] = 0; title[strcspn(title, "\n")] = 0;
        if (i < 0) {                                                               /* a new app: on, last, but before the test picture */
            if (!(s = add(l, name, title, 1))) { munmap((void *)f, sizeof *f); continue; }
            i = l->n - 1;
            if (i && !strcmp(l->s[i - 1].name, SRC_TEST)) { src_move(l, i, i - 1); i--; }
            changed = 1;
        } else if (*title && strcmp(title, l->s[i].title)) { snprintf(l->s[i].title, sizeof l->s[i].title, "%s", title); changed = 1; }
        l->s[i].f = f; l->s[i].beat = f->beat; l->s[i].live = 0;
    }
    if (d) closedir(d);
    for (i = 0; i < l->n; i++) {                                                   /* uninstalled */
        if (!strcmp(l->s[i].name, SRC_TEST) || installed(appsdir, l->s[i].name)) continue;
        if (l->s[i].f) munmap((void *)l->s[i].f, sizeof(HudFeed));
        memmove(&l->s[i], &l->s[i + 1], (l->n - i - 1) * sizeof l->s[0]); l->n--; i--; changed = 1;
    }
    return changed;
}
/* a frame, a bar that runs from left to right and its number: every kind of thing the display can show */
static void test_picture(HudScene *s, unsigned now)
{
    static const unsigned char F[4][8] = { {31, 31, 95, 31, 95, 34, 31, 34}, {31, 92, 95, 92, 95, 95, 31, 95}, {31, 34, 34, 34, 34, 92, 31, 92}, {92, 34, 95, 34, 95, 92, 92, 92} };
    unsigned v = now / 1500 % 11, i; char t[8];
    memset(s, 0, sizeof *s); s->visible = 1;
    hud_text(s->street, 24, "Test picture"); snprintf(t, sizeof t, "%u", v * 10); hud_text(s->dist, 12, t); hud_text(s->unit, 6, "%");
    for (i = 0; i < 4; i++) { s->poly[i].n = 4; memcpy(s->poly[i].xy, F[i], 8); }
    s->npoly = 4;
    if (v) {
        unsigned char x = 38 + 5 * v, b[8] = { 38, 55, 0, 55, 0, 71, 38, 71 };
        b[2] = b[4] = x; s->poly[4].n = 4; memcpy(s->poly[4].xy, b, 8); s->npoly = 5;
    }
}
void src_read(Sources *l, unsigned now)
{
    int i;
    for (i = 0; i < l->n; i++) {
        Source *s = &l->s[i];
        if (!strcmp(s->name, SRC_TEST)) { s->live = 1; test_picture(&s->scene, now); continue; }
        if (s->f && s->f->beat != s->beat) { s->beat = s->f->beat; s->beat_t = now; s->live = 1; }
        if (s->live && now - s->beat_t >= HUD_STALE_MS) s->live = 0;
        if (!s->live || !HUDFEED_VALID(s->f) || !hud_scene_copy(&s->scene, (const HudScene *)&s->f->scene, &s->f->seq)) memset(&s->scene, 0, sizeof s->scene);
    }
}
int src_choose(const Sources *l)
{
    int i;
    for (i = 0; i < l->n; i++) if (l->s[i].on && l->s[i].live && l->s[i].scene.visible) return i;
    return -1;
}
