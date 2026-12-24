/* built and run by tests/test_hud.py on the Mac: libcicaa's guidance parser (aa_nav.h), Android Auto's arrows
 * (hudnav.c) and the hud app's list of sources (sources.c), unmodified */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdarg.h>
#define CICAA_HOST_TEST
#define AAP_HUD_ON  "/dev/null"
#define AAP_HUD_OFF "/nonexistent"
typedef struct { void (*lg)(const char *, ...); } aa_t;
typedef struct { unsigned char b[2048]; size_t n; } pb_t;
static void pb_var(pb_t *p, unsigned long v) { do { unsigned char c = v & 0x7f; v >>= 7; p->b[p->n++] = c | (v ? 0x80 : 0); } while (v); }
static void pb_u(pb_t *p, int f, unsigned long v) { pb_var(p, (unsigned long)f << 3); pb_var(p, v); }
static void pb_msg(pb_t *p, int f, const pb_t *m) { pb_var(p, ((unsigned long)f << 3) | 2); pb_var(p, m->n); memcpy(p->b + p->n, m->b, m->n); p->n += m->n; }
static unsigned long long clock_us = 5000000ULL;
static unsigned long long mono_us(void) { return clock_us; }
#include "aa_nav.h"
#include "hudnav.h"
#include "sources.h"
#include "grow.h"
static char logs[65536];
static void lg(const char *f, ...) { va_list a; size_t n = strlen(logs); va_start(a, f); vsnprintf(logs + n, sizeof logs - n, f, a); va_end(a); }

static void out(const HudScene *s)
{
    unsigned i, k; const unsigned short *t[3]; t[0] = s->street; t[1] = s->dist; t[2] = s->unit;
    printf("{\"visible\":%u,\"polys\":[", s->visible);
    for (i = 0; i < s->npoly; i++) { printf("%s[", i ? "," : ""); for (k = 0; k < s->poly[i].n; k++) printf("%s[%d,%d]", k ? "," : "", s->poly[i].xy[2 * k], s->poly[i].xy[2 * k + 1]); printf("]"); }
    printf("],\"text\":[");
    for (i = 0; i < 3; i++) { printf("%s\"", i ? "," : ""); for (; *t[i]; t[i]++) printf("\\u%04x", *t[i]); printf("\""); }
    printf("]}\n");
}
/* stdin: "m ID HEX" a message, "t MS" time passes, "a" the session's loop, "e" the session ends, "p" print the picture, "b" the same with a clock read 1 ms before the session was renewed,
 * "P" print what is announced, "k TYPE ANGLE" one arrow.
 * Sources: "D SHMDIR APPSDIR CONF", "l" load, "s" scan + save when changed, "r MS" read, "c" print the choice and the list, "v FROM TO" move, "o N" on/off,
 * "w" print the chosen picture */
int main(void)
{
    static Sources L; static char D[3][1024]; char l[4096], h[4000]; aa_t a = { lg }; pb_t sd; unsigned id, v; int ang; HudScene s; struct aa_nav_shm g;
    setvbuf(stdout, 0, _IOLBF, 0);
    memset(&sd, 0, sizeof sd); nav_discovery(&a, &sd);
    while (fgets(l, sizeof l, stdin)) {
        if (sscanf(l, "m %x %3999s", &id, h) >= 1 && l[0] == 'm') {
            unsigned char *b; size_t n = 0; const char *p = strchr(l + 2, ' ');
            b = malloc(2048);
            for (p = p ? p + 1 : ""; sscanf(p, "%2x", &v) == 1; p += 2) b[n++] = v;
            b = realloc(b, n ? n : 1);                      /* the exact size: the address sanitizer sees every byte too far */
            nav_dispatch(&a, id, b, n); free(b);
        } else if (l[0] == 't') clock_us += 1000ULL * strtoul(l + 2, 0, 10);
        else if (l[0] == 'a') nav_alive();
        else if (l[0] == 'b') { memcpy(&g, &g_nav_test_shm, sizeof g); scene_nav(&s, &g, nav_ms() - 1); out(&s); }
        else if (l[0] == 'e') nav_end();
        else if (l[0] == 'p') { memcpy(&g, &g_nav_test_shm, sizeof g); scene_nav(&s, &g, nav_ms()); out(&s); }
        else if (l[0] == 'P') { for (v = 0; v < sd.n; v++) printf("%02x", sd.b[v]); printf("\n"); }
        else if (l[0] == 'L') printf("%s", strstr(logs, "Secret") ? "LEAK\n" : "clean\n");
        else if (l[0] == 'D') sscanf(l, "D %1023s %1023s %1023s", D[0], D[1], D[2]);
        else if (l[0] == 'l') src_load(&L, D[2]);
        else if (l[0] == 's') { if (src_scan(&L, D[0], D[1])) src_save(&L, D[2]); }
        else if (l[0] == 'r') src_read(&L, (unsigned)strtoul(l + 2, 0, 10));
        else if (l[0] == 'v') { int x, y; sscanf(l, "v %d %d", &x, &y); src_move(&L, x, y); src_save(&L, D[2]); }
        else if (l[0] == 'o') { v = atoi(l + 2); L.s[v].on = !L.s[v].on; src_save(&L, D[2]); }
        else if (l[0] == 'c') { int c = src_choose(&L); printf("%s:", c < 0 ? "-" : L.s[c].name); for (c = 0; c < L.n; c++) printf(" %s%s", L.s[c].on ? "" : "!", L.s[c].name); printf("\n"); }
        else if (l[0] == 'T') { tune_colours(&s, "Red", 7); printf("%d ", hud_scene_ok(&s)); out(&s); for (v = 0; v < 20000; v += 7) { tune_speed(&s, v, 40); if (!hud_scene_ok(&s)) printf("BAD %u\n", v); } }
        else if (l[0] == 'q') printf("%d %d %d %d\n", L.pace, L.number[1], L.number[2], L.number[3]);
        else if (l[0] == 'G') {                              /* "G x,y,.. x,y,..": is the second painted over the first? */
            HudScene o; const char *p = l + 1; int k, n, todo[HUD_POLYS]; HudScene *w[2]; w[0] = &o; w[1] = &s; memset(&o, 0, sizeof o); memset(&s, 0, sizeof s);
            for (k = 0; k < 2; k++) for (; *p == ' '; ) { HudPoly *q = &w[k]->poly[w[k]->npoly++]; int x, y; p++; if (*p == '|') { p++; w[k]->npoly--; break; } while (*p != ' ' && sscanf(p, "%d,%d%n", &x, &y, &n) == 2) { q->xy[2 * q->n] = x; q->xy[2 * q->n + 1] = y; q->n++; p += n; if (*p == ',') p++; } }
            printf("%d\n", hud_grown(&s, &o, todo)); }
        else if (l[0] == 'w') { int c = src_choose(&L); if (c >= 0) out(&L.s[c].scene); }
        else if (sscanf(l, "k %u %d", &v, &ang) == 2) { memset(&g, 0, sizeof g); g.alive_ms = nav_ms(); g.status = 1; g.type = v; g.angle = ang; g.has_angle = ang != 0; g.meters = -1; scene_nav(&s, &g, nav_ms()); out(&s); }
    }
    return 0;
}
