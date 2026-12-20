/* naad.c -- NATIVE ANDROID AUTO DAEMON (car/apps/aa/notes/native-aa-design.md).
 *
 * One process, outside HmiMain: an app of the platform (car/platform/README.md), started by the supervisor cicsup when the user
 * presses "Open" on its HMI page (manifest: app.conf).  HmiMain runs none of this code: the platform shim inside it only forwards
 * focus and iDrive keys through the app's slot of the shared memory (car/platform/cicapps.h).
 *
 *   transport + TLS + AA channels : libcicaa.so (third_party/bmw-cic-androidauto, PolyForm Noncommercial; loaded with dlopen from
 *                                   AAP_LIB, unmodified; emulator: the libcicaa-naa-pipe.so build = upstream + aa_pipe_qnx.c)
 *   video                          : a thread that consumes libcicaa's LIVE1 ring (/cicaa_live) for the whole session (no late
 *                                   attach, no lost first IDR).  Emulator backend (NAA_EMU): Annex-B to the video cic-hostpipe ->
 *                                   host decoder -> SM501 host overlay at the Carmine video layer's depth (QEMU 0025/0026), placed
 *                                   with the screen mode's geometry.  Car backend: DM642 load + feed (design doc section 5;
 *                                   not part of this prototype).
 *   video route                    : the route module naaroute (car/apps/aa/notes/route-module.md), run before the first picture
 *                                   after a focus gain (`set`: DSP642 -> video capture, crop, deinterlace via /dev/videoctrl) and
 *                                   on focus loss / exit (`restore`).  Refused (unknown firmware) = no picture, AA keeps running.
 *   input                          : shim ring -> cicaa_input (rotary REL, Android keycodes: AAPlugin's default keymap + naa.conf)
 *   audio                          : none (phone audio over Bluetooth; libcicaa's default "BT audio" mode; audio=usb in naa.conf
 *                                   is accepted, logged as not available yet, and falls back to Bluetooth)
 *   configuration                  : NAA_DIR/naa.conf, the ONE settings file (car/apps/aa/naa.conf documents every key), read at
 *                                   start (= the first Open) and again before a new phone session after an edit.  naad turns it into
 *                                   libcicaa's flag files (logs.on, full_video.txt, driver.txt, gps.txt; aaaudio.on/video.txt
 *                                   removed) and the route module's route.conf.  Invalid values: logged, default used.
 *   settings page                  : naad declares the user-facing keys in its slot (appset.h); the platform shim shows them
 *                                   on the app's HMI page; a choice there comes back through shared memory and naad rewrites that
 *                                   one value in naa.conf (temp + rename), applies it, publishes the state (design 3a.1).
 *   screen ownership               : the HMI's focus word.  focus 1 -> picture on; 0 -> picture off, frames dropped, a fresh
 *                                   IDR is asked for at the next focus.  Every screen mode that covers the CIC's left column
 *                                   (centred, left, right, stretched, full) also shows the video displayable (cid 28) alone and
 *                                   re-asserts it every 500 ms while focused (HmiMain re-shows its own set while it opens a
 *                                   page, emu/app-notes run X3/X4).
 *   status                         : a short text in its slot ("waiting for phone", "connected", ...): the page's "Status:" line.
 *   settings without a session     : `naad --settings` / `naad --set KEY=VALUE` (the supervisor, while naad does not run): the page's
 *                                    settings from naa.conf / one change stored; nothing else starts
 *   restore                        : `naad --restore` (an on_death hook of app.conf, run by the supervisor after a crash or hang):
 *                                   detaches the dead reader from libcicaa's ring and (emulator) switches the DSP output off.
 * Nothing here writes flash or opens a car device for writing.  Video backend: emulator only so far (-DNAA_EMU); the car build
 * (naad-car) runs sessions, input, settings and the route module, and drops the frames (design section 5: DSP feed not built).
 * Output lines: NAAD ... (the supervisor writes them to log/naa.log, or the console in the emulator image; the cic tests read them). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <signal.h>
#include <dlfcn.h>
#include <pthread.h>
#include <sched.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/neutrino.h>
#include <sys/wait.h>
#include <spawn.h>
#include <errno.h>
#include <stddef.h>
extern char **environ;
#include "cicapps.h"
#include "aa_ring.h"        /* upstream interface header (ring layout), PolyForm Noncommercial */
#include "aap_paths.h"      /* upstream paths / geometry / CICAA_IN_* (PolyForm Noncommercial) */

extern int lmgrComponentConnect(void);
extern int lmgrShowDisplayables(int *, int, int);

#ifndef NAA_DIR
#define NAA_DIR "/mnt/hbuser/cicapps/apps/aa" /* the app's directory: naa.conf; same dir as libcicaa's AAP_DIR (car/apps/aa/include) */
#endif
#ifndef NAA_PRIO
#define NAA_PRIO 10                             /* below HmiMain (11): the HMI thread always wins */
#endif
#ifndef NAA_ROUTE
#define NAA_ROUTE NAA_DIR "/naaroute"              /* route module, part of the app */
#endif
#define VIDEO_CID 28                            /* HmiMain's video displayable (Carmine layer 6), AAPlugin Full screen path */
#define HMI_CID   256

static CicAppsShm *P;
static CicApp *S;                               /* this app's slot (CICAPP_SLOT from the supervisor) */
enum { SESS_IDLE, SESS_STARTING, SESS_RUNNING, SESS_VIDEO, SESS_ENDED, SESS_NOLIB };
static unsigned g_sess = SESS_IDLE;             /* phone session state (this daemon's own) */
static volatile unsigned g_frames;              /* video frames handed to the decoder path this session */
static volatile int g_stop;
static long t0;
static FILE *g_logf;                            /* NAA_DIR/logs/naad.log while logging=on */
static long ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000L + t.tv_nsec / 1000000L; }
static void nap_ms(int n) { struct timespec t; t.tv_sec = n / 1000; t.tv_nsec = (n % 1000) * 1000000L; nanosleep(&t, 0); }
static void on_sig(int s) { (void)s; g_stop = 1; }
#define LOG(...) do { long t_ = ms() - t0; printf("NAAD +%ld ", t_); printf(__VA_ARGS__); printf("\n"); fflush(stdout); \
    if (g_logf) { fprintf(g_logf, "+%ld ", t_); fprintf(g_logf, __VA_ARGS__); fputc('\n', g_logf); fflush(g_logf); } } while (0)

/* ---------------- configuration: NAA_DIR/naa.conf ----------------
 * key = value lines, '#' starts a comment, the last value of a key wins, unknown keys / invalid values are logged and the
 * default is used.  car/apps/aa/naa.conf is the documented default (every key, its values and what it does). */
#define NAA_CONF NAA_DIR "/naa.conf"
#define ROUTE_CONF NAA_DIR "/route.conf"           /* the route module's input (naaroute.c): generated here, never by hand */
enum { SCR_NORMAL, SCR_CENTRED, SCR_LEFT, SCR_RIGHT, SCR_STRETCHED, SCR_FULL, SCR_NATIVE, SCR_N };
static const char *const SCR_NAME[SCR_N] = { "normal", "centred", "left", "right", "stretched", "full", "native" };
/* sx sy sw sh (crop of the 800x480 stream) dx dy dw dh (on the 1280x480 screen): AAPlugin's modes (aap_paths.h) + Native
   (720x480 crop shown 1:1, UI 718x480: no capture scaling, route-module.md section 3; factors exactly 0x800) */
static const short SCR_GEO[SCR_N][8] = { AAP_GEOM_NORMAL, AAP_GEOM_CENTRED, AAP_GEOM_LEFT, AAP_GEOM_RIGHT, AAP_GEOM_STRETCHED,
                                         AAP_GEOM_FULL, { 0, 0, 720, 480, 377, 0, 718, 480 } };
static const char *const ONOFF[] = { "off", "on" }, *const AUDIO[] = { "bt", "usb" }, *const DRIVER[] = { "left", "right" },
                         *const GPS[] = { "phone", "car" }, *const ROUTE[] = { "off", "di", "full" },
                         *const DEINT[] = { "bob", "weave", "odd" }, *const BCS[] = { "keep", "neutral" };
static const unsigned short KEYMAP_DEF[16] = { [2] = 4, [8] = 23, [9] = 19, [10] = 20, [11] = 21, [12] = 22 };   /* AAPlugin defaults */
typedef struct {
    int screen, full_m[3], logging, autoconnect, audio, driver, gps, vlead, route, deint, bcs, vp[4];   /* vp[2] 0 = auto */
    unsigned short keymap[16];
} Conf;
static Conf C;
static short g_geo[8];                          /* geometry of the current screen mode (overlay placement, capture crop) */
static int hides_hmi(void) { return C.screen != SCR_NORMAL && C.screen != SCR_NATIVE; }   /* picture covers the CIC's left column */

static void conf_defaults(Conf *c)
{
    static const int fm[3] = { AAP_FULL_MARGINS };
    memset(c, 0, sizeof *c);
    c->screen = SCR_NORMAL; memcpy(c->full_m, fm, sizeof fm); c->vlead = AAP_VLEAD_MS; c->route = 2; c->deint = 1;
    memcpy(c->keymap, KEYMAP_DEF, sizeof KEYMAP_DEF);
}
static char *trim(char *s)
{
    char *e;
    while (*s == ' ' || *s == '\t') s++;
    e = s + strlen(s);
    while (e > s && (e[-1] == ' ' || e[-1] == '\t' || e[-1] == '\r' || e[-1] == '\n')) *--e = 0;
    return s;
}
static int lc_eq(const char *a, const char *b) { while (*a && *b && (*a | 32) == (*b | 32)) a++, b++; return !*a && !*b; }
/* integers separated by ' ' or ',' : count read, -1 on anything else */
static int nums(const char *s, int *v, int max)
{
    int k = 0;
    while (*s) {
        char *e; long x;
        while (*s == ' ' || *s == ',' || *s == '\t') s++;
        if (!*s) break;
        if (k == max) return -1;
        x = strtol(s, &e, 10); if (e == s || x < -100000 || x > 100000) return -1;
        v[k++] = (int)x; s = e;
        if (*s && *s != ' ' && *s != ',' && *s != '\t') return -1;
    }
    return k;
}
static int g_quiet;                             /* conf_read: first pass (only to know logging=on/off) prints nothing */
#define CLOG(...) do { if (!g_quiet) LOG(__VA_ARGS__); } while (0)
#define BAD(dflt) CLOG("CONF line %d: %s = '%s' is not valid (%s) -> default %s", ln, k, v, why, dflt)
static int choice(int ln, const char *k, const char *v, const char *const *names, int n, int dflt)
{
    char why[96] = "one of:"; int i;
    for (i = 0; i < n; i++) if (lc_eq(v, names[i])) return i;
    for (i = 0; i < n; i++) { strncat(why, " ", sizeof why - strlen(why) - 1); strncat(why, names[i], sizeof why - strlen(why) - 1); }
    BAD(names[dflt]);
    return dflt;
}
static void conf_line(Conf *c, int ln, char *k, char *v)
{
    Conf d; const char *why; int x[4], n;
    conf_defaults(&d);
    if (lc_eq(k, "screen")) c->screen = choice(ln, k, v, SCR_NAME, SCR_N, d.screen);
    else if (lc_eq(k, "logging")) c->logging = choice(ln, k, v, ONOFF, 2, d.logging);
    else if (lc_eq(k, "autoconnect")) c->autoconnect = choice(ln, k, v, ONOFF, 2, d.autoconnect);
    else if (lc_eq(k, "audio")) c->audio = choice(ln, k, v, AUDIO, 2, d.audio);
    else if (lc_eq(k, "driver")) c->driver = choice(ln, k, v, DRIVER, 2, d.driver);
    else if (lc_eq(k, "gps")) c->gps = choice(ln, k, v, GPS, 2, d.gps);
    else if (lc_eq(k, "route")) c->route = choice(ln, k, v, ROUTE, 3, d.route);
    else if (lc_eq(k, "deinterlace")) c->deint = choice(ln, k, v, DEINT, 3, d.deint);
    else if (lc_eq(k, "bcs")) c->bcs = choice(ln, k, v, BCS, 2, d.bcs);
    else if (lc_eq(k, "full_margins")) {
        n = nums(v, x, 3); why = "margin_w 80..600, margin_h 0..320 [dpi 60..400]";
        if ((n == 2 || n == 3) && x[0] >= 80 && x[0] <= 600 && x[1] >= 0 && x[1] <= 320 && (n == 2 || (x[2] >= 60 && x[2] <= 400))) {
            c->full_m[0] = x[0]; c->full_m[1] = x[1]; c->full_m[2] = n == 3 ? x[2] : d.full_m[2];
        } else { memcpy(c->full_m, d.full_m, sizeof d.full_m); BAD("80 210 116"); }
    } else if (lc_eq(k, "video_lead_ms")) {
        n = nums(v, x, 1); why = "0..1000";
        if (n == 1 && x[0] >= 0 && x[0] <= 1000) c->vlead = x[0]; else { c->vlead = d.vlead; BAD("50"); }
    } else if (lc_eq(k, "route_viewport")) {
        why = "auto or x,y,w,h inside 720x576";
        if (lc_eq(v, "auto")) memset(c->vp, 0, sizeof c->vp);
        else if (nums(v, x, 4) == 4 && x[0] >= 0 && x[1] >= 0 && x[2] > 1 && x[3] > 1 && x[0] + x[2] <= 720 && x[1] + x[3] <= 576) memcpy(c->vp, x, sizeof x);
        else { memset(c->vp, 0, sizeof c->vp); BAD("auto"); }
    } else if (lc_eq(k, "keymap")) {          /* "cic:android ..." on top of the defaults; one bad pair is skipped, the rest kept */
        char *p = v, *t;
        memcpy(c->keymap, d.keymap, sizeof d.keymap);
        while ((t = strtok_r(p, " ,\t", &p))) {
            char *e; long ck = strtol(t, &e, 10), ak = -1;
            if (*e == ':') { char *e2; ak = strtol(e + 1, &e2, 10); if (e2 == e + 1 || *e2) ak = -1; }
            if (e == t || ck < 0 || ck > 15 || ck == 13 || ck == 14 || ak < 0 || ak > 1000)
                CLOG("CONF line %d: keymap pair '%s' is not valid (cic key 0..15 except 13/14 = rotary, android keycode 0..1000) -> skipped", ln, t);
            else c->keymap[ck] = (unsigned short)ak;
        }
    } else CLOG("CONF line %d: unknown key '%s' -> ignored", ln, k);
}
static void conf_read(Conf *c)
{
    char b[8192], *l, *nx; int fd = open(NAA_CONF, O_RDONLY), n, ln = 0;
    conf_defaults(c);
    if (fd < 0) { CLOG("CONF %s missing -> built-in defaults", NAA_CONF); return; }
    n = read(fd, b, sizeof b - 1); close(fd);
    if (n < 0) n = 0;
    b[n] = 0;
    if (n == (int)sizeof b - 1) CLOG("CONF %s longer than %d bytes: the rest is ignored", NAA_CONF, n);
    for (l = b; l; l = nx) {
        char *h, *eq, *k, *v;
        nx = strchr(l, '\n'); if (nx) *nx++ = 0;
        ln++;
        if ((h = strchr(l, '#'))) *h = 0;
        l = trim(l);
        if (!*l) continue;
        if (!(eq = strchr(l, '='))) { CLOG("CONF line %d: '%s' is not key = value -> ignored", ln, l); continue; }
        *eq = 0; k = trim(l); v = trim(eq + 1);
        conf_line(c, ln, k, v);
    }
}
static void put_txt(const char *path, const char *text)
{
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0 || write(fd, text, strlen(text)) != (int)strlen(text)) LOG("CONF cannot write %s", path);
    if (fd >= 0) close(fd);
}
/* 1 when naa.conf's size or mtime differs from the last conf_load (re-reads, and their log lines, only after an edit) */
static struct stat g_cst;
static int conf_changed(void)
{
    struct stat st; int r = stat(NAA_CONF, &st);
    if (r) st.st_size = -1, st.st_mtime = 0;
    return st.st_size != g_cst.st_size || st.st_mtime != g_cst.st_mtime;
}
/* pieces of the derived state, also used when a page setting is applied while a session runs (settings_apply) */
static void log_apply(void)                     /* naad.log now; libcicaa's logs.on is read at its next session start */
{
    if (C.logging) { mkdir(AAP_LOGDIR, 0755); if (!g_logf) g_logf = fopen(AAP_LOGDIR "/naad.log", "a"); }
    else if (g_logf) { fclose(g_logf); g_logf = 0; }
    /* logging: libcicaa's logs.on (cicaa.log) + naad.log (RAM stand-in /dev/shmem: no mkdir, the file names make the dir) */
    if (C.logging) { if (access(AAP_LOGS_ON, F_OK)) put_txt(AAP_LOGS_ON, ""); }
    else unlink(AAP_LOGS_ON);
}
static void geo_update(void)
{
    memcpy(g_geo, SCR_GEO[C.screen], sizeof g_geo);
    if (C.screen == SCR_FULL) { g_geo[2] = 800 - C.full_m[0]; g_geo[3] = 480 - C.full_m[1]; }   /* the phone's UI area, scaled to 1280x480 */
}
static void route_write(void)                   /* route module input; naaroute reads it at `set` (the next focus gain) */
{
    int vp[4] = { 0, 0, g_geo[2], g_geo[3] };
    char r[160];
    if (C.vp[2]) memcpy(vp, C.vp, sizeof vp);
    if (vp[2] > 720) vp[2] = 720;               /* the capture takes at most 720 columns */
    snprintf(r, sizeof r, "# generated by naad from naa.conf (at start and after an edit); edit naa.conf, not this file\n"
                          "route=%s\ndeinterlace=%s\nbcs=%s\nviewport=%d,%d,%d,%d\n", ROUTE[C.route], DEINT[C.deint], BCS[C.bcs], vp[0], vp[1], vp[2], vp[3]);
    put_txt(ROUTE_CONF, r);
}
static Conf F;                                  /* naa.conf as stored (C = in effect; they differ only while a change waits for the next session) */
static int g_dirty;                             /* F != C: conf_load when no session runs */
static int g_sess_logging;                      /* logging value libcicaa's running session started with */
/* naa.conf -> the files libcicaa and the route module read (all in NAA_DIR), and naad's own state */
static void conf_load(void)
{
    char t[96]; const short *g; int i, n;
    if (stat(NAA_CONF, &g_cst)) g_cst.st_size = -1, g_cst.st_mtime = 0;
    g_quiet = 1; conf_read(&C); g_quiet = 0;        /* logging first, so the file's own warnings also reach naad.log */
    log_apply();
    conf_read(&C); F = C; g_dirty = 0;
    geo_update();
    g = g_geo;
    /* phone video area: Full = full_margins (8:3 by default), Native 718x480 (margins 82x0, dpi 140 as Normal), both top-left;
       every other mode: libcicaa's built-in 720x360.  The user's video.txt of the plugin era would override it: removed. */
    if (C.screen == SCR_FULL) { snprintf(t, sizeof t, "%d %d %d topleft\n", C.full_m[0], C.full_m[1], C.full_m[2]); put_txt(AAP_FULL_VIDEO, t); }
    else if (C.screen == SCR_NATIVE) put_txt(AAP_FULL_VIDEO, "82 0 140 topleft\n");
    else unlink(AAP_FULL_VIDEO);
    unlink(AAP_VIDEO_TXT);
    /* audio: native AA has no CIC audio route (no DSP audio path yet) -> Bluetooth always */
    unlink(AAP_AAUDIO_ON);
    if (C.audio) LOG("CONF audio = usb: USB audio is not available in native AA yet (no CIC audio route) -> Bluetooth audio");
    if (C.driver) put_txt(AAP_DRIVER_TXT, "right\n"); else unlink(AAP_DRIVER_TXT);
    /* position: naad forwards no CIC position yet, so the LOCATION sensor is never announced and the phone uses its own GPS */
    put_txt(AAP_GPS_TXT, "off\n");
    if (C.gps) LOG("CONF gps = car: the CIC position is not forwarded in native AA yet -> the phone's own GPS");
    if (C.vlead != AAP_VLEAD_MS) LOG("CONF video_lead_ms = %d: kept for the car's DSP backend (not built yet); no effect in the emulator", C.vlead);
    route_write();                                  /* route module */
    n = 0; t[0] = 0;
    for (i = 0; i < 16; i++) if (C.keymap[i] && n < (int)sizeof t - 12) n += snprintf(t + n, sizeof t - n, "%s%d:%d", n ? "," : "", i, C.keymap[i]);
    LOG("CONF screen=%s geo=%d,%d,%d,%d->%d,%d,%d,%d logging=%s autoconnect=%s audio=bt%s driver=%s gps=phone keymap=%s video_lead_ms=%d "
        "route=%s deinterlace=%s bcs=%s viewport=%s", SCR_NAME[C.screen], g[0], g[1], g[2], g[3], g[4], g[5], g[6], g[7], ONOFF[C.logging],
        ONOFF[C.autoconnect], C.audio ? "(usb requested)" : "", DRIVER[C.driver], t, C.vlead, ROUTE[C.route], DEINT[C.deint], BCS[C.bcs],
        C.vp[2] ? "fixed" : "auto");
}

/* ---------------- settings page (appset.h, design 3a): declared here, rendered by the shim, stored in naa.conf ----------------
 * Only the user-facing keys; the rest stays file-only (route/deinterlace/bcs/route_viewport/full_margins/keymap: technical).
 * Not on the page: audio, gps (one working value each: usb / car are not available in native AA yet) and video_lead_ms (no
 * effect until the car's DSP backend exists) -- a control that cannot change anything is not shown. */
static const char *const SCR_TEXT[SCR_N] = { "Normal", "Centred", "Left", "Right", "Stretched", "Full", "Native" };
static const char *const ONOFF_TEXT[] = { "Off", "On" }, *const DRIVER_TEXT[] = { "Left", "Right" };
enum { W_NOW, W_SESSION, W_SCREEN, W_LOGGING };  /* when a change takes effect while a phone session runs (none running: at once) */
static const struct { const char *key, *label; unsigned type, n; const char *const *val, *const *txt; size_t off; int when; } SET[] = {
    { "screen", "Screen", APPSET_CHOICE, SCR_N, SCR_NAME, SCR_TEXT, offsetof(Conf, screen), W_SCREEN },
    { "logging", "Logging", APPSET_BOOL, 2, ONOFF, ONOFF_TEXT, offsetof(Conf, logging), W_LOGGING },
    { "autoconnect", "Autoconnect", APPSET_BOOL, 2, ONOFF, ONOFF_TEXT, offsetof(Conf, autoconnect), W_NOW },
    { "driver", "Driver side", APPSET_CHOICE, 2, DRIVER, DRIVER_TEXT, offsetof(Conf, driver), W_SESSION },
};
#define NSET ((unsigned)(sizeof SET / sizeof SET[0]))
#define FLD(c, i) (*(int *)((char *)(c) + SET[i].off))
typedef char nset_fits[NSET <= APPSET_MAX ? 1 : -1];
/* screen modes whose phone-side setup is libcicaa's built-in 720x360 (no full_video.txt): switching among them needs no new session */
static int scr_plain(int m) { return m != SCR_FULL && m != SCR_NATIVE; }

/* key = value in naa.conf, everything else byte for byte (comments, order, other keys): the LAST active line of the key gets the
 * new value (that is the line naad reads), or "key = value" is appended.  Atomic: NAA_CONF.tmp in the same directory, fsync,
 * rename.  Returns 0 or an errno. */
static int conf_set(const char *key, const char *val)
{
    static char b[16384], o[16384 + 64];
    int fd = open(NAA_CONF, O_RDONLY), n = 0, i = 0, vs = -1, ve = -1, on, w, e = 0;
    if (fd >= 0) { n = read(fd, b, sizeof b); close(fd); if (n < 0) return errno; }
    else if (errno != ENOENT) return errno;
    if (n >= (int)sizeof b) return EFBIG;
    while (i < n) {                             /* one line: [i, le) */
        int le = i, cs, eq = -1, ks, ke, a, z; char k[32];
        while (le < n && b[le] != '\n') le++;
        for (cs = i; cs < le && b[cs] != '#'; cs++) if (b[cs] == '=' && eq < 0) eq = cs;
        if (eq >= 0) {
            for (ks = i; ks < eq && (b[ks] == ' ' || b[ks] == '\t'); ks++) ;
            for (ke = eq; ke > ks && (b[ke - 1] == ' ' || b[ke - 1] == '\t'); ke--) ;
            if (ke - ks < (int)sizeof k) {
                memcpy(k, b + ks, ke - ks); k[ke - ks] = 0;
                if (lc_eq(k, key)) {
                    for (a = eq + 1; a < cs && (b[a] == ' ' || b[a] == '\t'); a++) ;
                    for (z = cs; z > a && (b[z - 1] == ' ' || b[z - 1] == '\t' || b[z - 1] == '\r'); z--) ;
                    vs = a; ve = z;
                }
            }
        }
        i = le + 1;
    }
    if (vs >= 0) on = snprintf(o, sizeof o, "%.*s%s%.*s", vs, b, val, n - ve, b + ve);
    else on = snprintf(o, sizeof o, "%.*s%s%s = %s\n", n, b, n && b[n - 1] != '\n' ? "\n" : "", key, val);
    if (on < 0 || on >= (int)sizeof o) return EFBIG;
    fd = open(NAA_CONF ".tmp", O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) return errno;
    w = write(fd, o, on);
    if (w != on) e = w < 0 ? errno : EIO;
    if (!e && fsync(fd) && errno != ENOSYS && errno != EINVAL && errno != ENOTSUP) e = errno;   /* (RAM stand-in: no fsync) */
    close(fd);
    if (!e && rename(NAA_CONF ".tmp", NAA_CONF)) {
        e = errno;
        if (e == ENOSYS) {                      /* a file system without rename: only the emulator's RAM stand-in (/dev/shmem);
                                                   the car's /mnt/hbuser (qnx6) renames.  Rewritten in place, logged. */
            fd = open(NAA_CONF, O_WRONLY | O_TRUNC);
            e = fd < 0 ? errno : write(fd, o, on) == on ? 0 : EIO;
            if (fd >= 0) close(fd);
            if (!e) LOG("CONF %s: no rename on this file system (RAM stand-in) -> rewritten in place", NAA_CONF);
        }
    }
    unlink(NAA_CONF ".tmp");
    return e;
}
static unsigned live_of(unsigned i, int busy)
{
    if (SET[i].when == W_LOGGING && busy) return (unsigned)g_sess_logging;     /* libcicaa's log follows at its next session */
    return (unsigned)FLD(&C, i);
}
static unsigned now_mask(unsigned i, int busy)
{
    unsigned all = (1u << SET[i].n) - 1, v;
    if (!busy || SET[i].when == W_NOW) return all;
    if (SET[i].when == W_SCREEN) {
        if (!scr_plain(C.screen)) return 1u << C.screen;
        for (v = 0; v < SET[i].n; v++) if (!scr_plain((int)v)) all &= ~(1u << v);
        return all;
    }
    return 1u << live_of(i, busy);
}
static void settings_publish(int busy)
{
    AppSettings *st = &S->set; unsigned i, ch = 0;
    for (i = 0; i < NSET; i++) {
        AppSet *e = &st->s[i]; unsigned cur = (unsigned)FLD(&F, i), live = live_of(i, busy), m = now_mask(i, busy);
        if (e->cur != cur || e->live != live || e->now_mask != m) { e->cur = cur; e->live = live; e->now_mask = m; ch = 1; }
    }
    if (ch) st->gen++;
}
/* at start (after conf_load): what the page shows, from the file -- also right after a boot */
static void settings_declare(void)
{
    AppSettings *st = &S->set; unsigned i, v;
    st->version = 0; st->n = 0; __asm__ __volatile__("" ::: "memory");
    for (i = 0; i < NSET; i++) {
        AppSet *e = &st->s[i];
        snprintf(e->key, sizeof e->key, "%s", SET[i].key); snprintf(e->label, sizeof e->label, "%s", SET[i].label);
        e->type = SET[i].type; e->nval = SET[i].n;
        for (v = 0; v < APPSET_NVAL; v++) snprintf(e->vtext[v], sizeof e->vtext[v], "%s", v < SET[i].n ? SET[i].txt[v] : "");
        e->ack_seq = e->want_seq;               /* a choice a previous naad never took: dropped (the page showed it as not running) */
    }
    snprintf(st->note, sizeof st->note, "* from the next connection");
    st->err = 0; settings_publish(0);
    st->n = NSET; __asm__ __volatile__("" ::: "memory"); st->version = APPSET_VERSION;
    LOG("SETTINGS declared %u on the page", NSET);
}
/* a choice on the page: store it, then apply what can apply now (no session: everything, via conf_load) */
static void settings_poll(int busy)
{
    AppSettings *st = &S->set; unsigned i; int any = 0;
    for (i = 0; i < NSET; i++) {
        AppSet *e = &st->s[i]; unsigned seq = e->want_seq, v = e->want;
        if (seq == e->ack_seq) continue;
        __asm__ __volatile__("" ::: "memory");
        if (v < SET[i].n) {
            int r = conf_set(SET[i].key, SET[i].val[v]);
            st->err = (unsigned)r;
            if (r) LOG("SET %s = %s: naa.conf not written (%s) -> unchanged", SET[i].key, SET[i].val[v], strerror(r));
            else { any = 1; LOG("SET %s = %s: naa.conf written (%s)", SET[i].key, SET[i].val[v], (now_mask(i, busy) >> v & 1) ? "now" : "next phone session"); }
        }
        e->ack_seq = seq;
    }
    if (any) {
        g_quiet = 1; conf_read(&F); g_quiet = 0;
        if (!busy) conf_load();
        else {                                  /* a session runs: what it does not depend on applies now, the rest at the next one */
            C.autoconnect = F.autoconnect;
            if (C.logging != F.logging) { C.logging = F.logging; log_apply(); }
            if (C.screen != F.screen && scr_plain(C.screen) && scr_plain(F.screen)) { C.screen = F.screen; geo_update(); route_write(); }
            g_dirty = 1;
        }
    }
    if (!busy && g_dirty) conf_load();          /* the session ended: the rest of the change now */
    settings_publish(busy);
}

/* ---------------- libcicaa ---------------- */
typedef int (*fn_int)(void); typedef const char *(*fn_str)(void); typedef int (*fn_in)(int, int, int); typedef void (*fn_void)(void);
static struct { fn_int start, busy, proj; fn_str status, result; fn_in input; fn_void project; } AA;
static int aa_load(void)
{
    void *h = dlopen(AAP_LIB, RTLD_NOW);
    if (!h) { LOG("libcicaa missing: %s", dlerror()); return -1; }
    AA.start = (fn_int)dlsym(h, "cicaa_start"); AA.busy = (fn_int)dlsym(h, "cicaa_busy");
    AA.status = (fn_str)dlsym(h, "cicaa_status"); AA.result = (fn_str)dlsym(h, "cicaa_result");
    AA.input = (fn_in)dlsym(h, "cicaa_input"); AA.proj = (fn_int)dlsym(h, "cicaa_projection"); AA.project = (fn_void)dlsym(h, "cicaa_project");
    if (!AA.start || !AA.busy || !AA.input || !AA.status) { LOG("libcicaa: symbols missing"); return -1; }
    return 0;
}

/* ---------------- video (emulator backend) ---------------- */
#ifdef NAA_EMU
#define HP_PHYS 0x04B00000ul                    /* video cic-hostpipe (QEMU 0024), host end emulator/aahost/vidsink.py */
#define HP_SIZE 0x30000
#define HP_WIN  0x10000
#define HR(o)   (*(volatile uint32_t *)(hp + (o)))
enum { HP_MAGIC = 0x00, HP_STATUS = 0x08, HP_TX_LEN = 0x10, HP_GEN = 0x20, HP_TX_TOTAL = 0x24 };
#define QL_PHYS 0x13ef0000ul                    /* SM501 host overlay registers (QEMU 0025) */
#define QO(o)   (*(volatile uint32_t *)(ql + (o)))
enum { QO_CTRL = 0x40, QO_SRC = 0x44, QO_SSIZE = 0x48, QO_DST = 0x4c, QO_DSIZE = 0x50, QO_DEPTH = 0x54, QO_STAT = 0x58, QO_KICK = 0x60 };
#define VIDEO_LAYER 6                           /* Carmine gf video layer: below the HMI layer, whose transparent video area lets it through */
static volatile unsigned char *hp, *ql;
static unsigned char *obuf;
static unsigned long tx_fail;
static int connected(void) { return HR(HP_STATUS) & 1; }
static int pipe_send(const unsigned char *b, size_t n)
{
    while (n) {
        uint32_t k = n > HP_WIN ? HP_WIN : (uint32_t)n, before = HR(HP_TX_TOTAL);
        if (!connected()) { tx_fail++; return -1; }
        memcpy((void *)(hp + HP_WIN), b, k);
        HR(HP_TX_LEN) = k;
        if (HR(HP_TX_TOTAL) - before != k) { tx_fail++; return -1; }
        b += k; n -= k;
    }
    return 0;
}
/* QO_CTRL bit 0 = the DSP's video output (ours); bits 3..1 (capture flags) and QO_SRC/QO_SSIZE (capture input viewport) belong
   to the video capture, i.e. dev-videoctrl (emulator: fake-videoctrl), set through the route module -- never written here */
static void ovl_off(void) { if (ql) QO(QO_CTRL) = QO(QO_CTRL) & ~1u; }
static void ovl_place(void)
{
    const short *g = g_geo;
    if (!ql) return;
    QO(QO_DST) = (uint16_t)g[4] | (uint32_t)(uint16_t)g[5] << 16; QO(QO_DSIZE) = (uint16_t)g[6] | (uint32_t)(uint16_t)g[7] << 16;
    QO(QO_DEPTH) = VIDEO_LAYER;
}
static const unsigned char SC[4] = { 0, 0, 0, 1 };
static size_t avcc_to_annexb(const unsigned char *c, uint32_t n)
{
    size_t o = 0, p = 6; unsigned i, ns, np;
    if (n < 7 || c[0] != 1) return 0;
    ns = c[5] & 31;
    for (i = 0; i < ns; i++) {
        unsigned l; if (p + 2 > n) return 0;
        l = (c[p] << 8) | c[p + 1]; p += 2; if (p + l > n) return 0;
        memcpy(obuf + o, SC, 4); memcpy(obuf + o + 4, c + p, l); o += 4 + l; p += l;
    }
    if (p >= n) return o;
    np = c[p++];
    for (i = 0; i < np; i++) {
        unsigned l; if (p + 2 > n) return 0;
        l = (c[p] << 8) | c[p + 1]; p += 2; if (p + l > n) return 0;
        memcpy(obuf + o, SC, 4); memcpy(obuf + o + 4, c + p, l); o += 4 + l; p += l;
    }
    return o;
}
static size_t len4_to_annexb(const unsigned char *d, uint32_t n)
{
    size_t o = 0;
    while (o + 4 <= n) {
        uint32_t l = ((uint32_t)d[o] << 24) | ((uint32_t)d[o + 1] << 16) | ((uint32_t)d[o + 2] << 8) | d[o + 3];
        if (!l || o + 4 + l > n) break;
        memcpy(obuf + o, SC, 4); memcpy(obuf + o + 4, d + o + 4, l); o += 4 + l;
    }
    if (o) { static const unsigned char aud[6] = { 0, 0, 0, 1, 9, 0xf0 }; memcpy(obuf + o, aud, 6); o += 6; }  /* AUD: decoder emits at once */
    return o;
}
static int vid_init(void)
{
    void *m;
    obuf = malloc(RING_DATA / 2 + 64);
    m = mmap_device_memory(0, 0x1000, PROT_READ | PROT_WRITE | PROT_NOCACHE, 0, QL_PHYS);
    if (m != MAP_FAILED && *(volatile uint32_t *)m == 0x514c4159u) { ql = m; ovl_off(); ovl_place(); }
    else LOG("no SM501 host overlay (QEMU without 0025)");
    m = mmap_device_memory(0, HP_SIZE, PROT_READ | PROT_WRITE | PROT_NOCACHE, 0, HP_PHYS);
    if (!obuf || m == MAP_FAILED) { LOG("video pipe mmap failed"); return -1; }
    hp = m;
    if (HR(HP_MAGIC) != 0x50495048) { LOG("no video cic-hostpipe at 0x%lx", HP_PHYS); return -1; }
    return 0;
}
#endif

/* ---------------- route module ---------------- */
static int routed;                              /* 1 while naaroute's `set` is in force (restored on focus loss / exit) */
static int route_call(const char *op)
{
    char *av[3]; int st = 0; pid_t p; long t = ms();
    av[0] = "naaroute"; av[1] = (char *)op; av[2] = 0;
    p = spawn(NAA_ROUTE, 0, 0, 0, av, environ);
    if (p <= 0) { LOG("route %s: cannot start %s", op, NAA_ROUTE); return -1; }
    while (waitpid(p, &st, 0) < 0) ;
    LOG("route %s -> %d (%ld ms)", op, WIFEXITED(st) ? WEXITSTATUS(st) : 128, ms() - t);
    return WIFEXITED(st) ? WEXITSTATUS(st) : -1;
}
static void route_release(void) { if (routed) { route_call("restore"); routed = 0; } }

/* ring consumer: attached for the daemon's whole life, so libcicaa's producer never drops the session's first IDR */
static void *video_thread(void *arg)
{
    ring_hdr *r; unsigned char *rbuf; int fd; void *m;
    uint32_t cfg_gen = 0, gen = 0; int have_hdr = 0, waiting_idr = 1, shown = 0;
    unsigned focus_seq = ~0u; long last_idr_req = 0, last_kick = 0, last_stat = 0, t_first = 0;
    unsigned long frames = 0, dropped = 0, bytes = 0;
    (void)arg;
#ifdef NAA_EMU
    if (vid_init()) return 0;
#else
    (void)gen; (void)last_kick; (void)t_first;  /* car build: no video backend yet (frames are dropped) */
#endif
    fd = shm_open(RING_NAME, O_RDWR | O_CREAT, 0666);
    if (fd < 0) { LOG("ring shm_open failed"); return 0; }
    if (ftruncate(fd, (off_t)RING_BYTES)) { close(fd); LOG("ring ftruncate failed"); return 0; }
    m = mmap(0, RING_BYTES, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); close(fd);
    if (m == MAP_FAILED) { LOG("ring mmap failed"); return 0; }
    r = m; rbuf = (unsigned char *)(r + 1);
    if (r->magic != RING_MAGIC) { memset(r, 0, sizeof *r); r->size = RING_DATA; r->magic = RING_MAGIC; }
    r->reader_pid = (uint32_t)getpid(); r->rpos = r->wpos; r->want_idr = 1;
#ifdef NAA_EMU
    gen = HR(HP_GEN);
#endif
    LOG("video: ring attached (reader for the whole session)");
    while (!g_stop) {
        uint32_t rp, wp; ring_rec h; long now = ms(); int foc = S->focus;
        if (S->focus_seq != focus_seq) {                    /* focus changed: picture on (from the next IDR) or off */
            focus_seq = S->focus_seq;
            if (foc) { waiting_idr = 1; r->want_idr = 1; last_idr_req = now; LOG("video: focus -> on, IDR requested");
                if (!routed && route_call("set") == 0) routed = 1; }  /* while the phone makes the IDR: off the first picture's path */
            else { if (shown) LOG("video: focus -> off"); shown = 0;
#ifdef NAA_EMU
                ovl_off();
#endif
                route_release();                            /* the HMI gets its own capture state back */
            }
        }
#ifdef NAA_EMU
        if (HR(HP_GEN) != gen) { gen = HR(HP_GEN); cfg_gen = 0; have_hdr = 0; waiting_idr = 1; last_idr_req = now - 3000; }
        if (ql && shown && now - last_kick > 250) { last_kick = now; QO(QO_KICK) = 1; }
#endif
        if (r->cfg_len && r->cfg_gen != cfg_gen && r->cfg_len <= RING_CFGMAX) {
            uint8_t cfg[RING_CFGMAX]; uint32_t n = r->cfg_len; cfg_gen = r->cfg_gen; memcpy(cfg, r->cfg, n);
#ifdef NAA_EMU
            { size_t k = avcc_to_annexb(cfg, n); if (k && !pipe_send(obuf, k)) { have_hdr = 1; waiting_idr = 1; LOG("video: SPS/PPS (%ux%u)", (unsigned)r->width, (unsigned)r->height); } }
#endif
        }
        if (now - last_stat > 10000) {
            last_stat = now;
            LOG("STAT frames=%lu dropped=%lu bytes=%lu ring_in=%u ring_drop=%u focus=%d shown=%d", frames, dropped, bytes,
                (unsigned)r->frames_in, (unsigned)r->frames_drop, foc, shown);
        }
        rp = r->rpos; wp = r->wpos;
        if (rp == wp) {
            if (foc && (waiting_idr || !have_hdr) && now - last_idr_req > 3000) { r->want_idr = 1; last_idr_req = now; }
            nap_ms(4); continue;
        }
        if (r->size - rp < sizeof h) { r->rpos = 0; continue; }
        memcpy(&h, rbuf + rp, sizeof h);
        if (h.kind == REC_WRAP) { r->rpos = 0; continue; }
        if (h.kind != REC_FRAME || h.len > r->size / 2) { LOG("video: ring corrupt, resync"); r->rpos = r->wpos; waiting_idr = 1; continue; }
        if (!foc || !have_hdr || (waiting_idr && !h.idr)) dropped++;     /* hidden: no decoder work at all */
        else {
#ifdef NAA_EMU
            size_t k = len4_to_annexb(rbuf + rp + sizeof h, h.len);
            if (k && !pipe_send(obuf, k)) {
                if (waiting_idr) {
                    if (!t_first) { t_first = now; LOG("video: FIRST picture sent (IDR %u B)", (unsigned)h.len); }
                    if (!routed && route_call("set") == 0) routed = 1;           /* capture -> DSP, crop, deinterlace */
                    if (ql && !shown && routed) { ovl_place(); QO(QO_KICK) = 1; QO(QO_CTRL) = QO(QO_CTRL) | 1; LOG("video: DSP output on (ctrl 0x%x)", (unsigned)QO(QO_CTRL)); }
                    else if (!routed) LOG("video: route refused -> no picture (AA keeps running)");
                    shown = routed;
                }
                waiting_idr = 0; frames++; bytes += h.len; g_frames = (unsigned)frames;
            } else { waiting_idr = 1; dropped++; }
#endif
        }
        __asm__ __volatile__("" ::: "memory");
        r->rpos = (rp + (uint32_t)((sizeof h + h.len + 3) & ~3u)) % r->size;
    }
#ifdef NAA_EMU
    ovl_off();
#endif
    route_release();
    if (r->reader_pid == (uint32_t)getpid()) r->reader_pid = 0;
    return 0;
}

/* ---------------- input ---------------- */
static void input_drain(void)
{
    while (S->ridx != S->widx) {
        CicEv e = S->ev[S->ridx % CICAPPS_NEV]; S->ridx++;
        if (e.code == 13 || e.code == 14) {
            int v = e.code == 13 ? (int)e.steps : -(int)e.steps;
            AA.input(CICAA_IN_REL, 65536, v); LOG("KEY rotary %+d", v);
        } else if (e.code < 16 && C.keymap[e.code]) {
            AA.input(CICAA_IN_KEY, C.keymap[e.code], e.down ? 1 : 0); LOG("KEY %u -> android %u %s", e.code, C.keymap[e.code], e.down ? "down" : "up");
        }
    }
}

/* ---------------- modes covering the CIC's left column: the video displayable alone ---------------- */
static int lm_up;
static void lm_show(int cid)
{
    if (!lm_up) lm_up = lmgrComponentConnect() == 0;
    if (lm_up) { int c = cid; lmgrShowDisplayables(&c, 1, 0); }
}

/* the status line of the app's page (the shim shows "Status: <text>") */
static void status_set(const char *t)
{
    if (!strncmp(S->status, t, sizeof S->status)) return;
    snprintf((char *)S->status, sizeof S->status, "%s", t); S->status_seq++;
}
static void status_update(void)
{
    status_set(g_sess == SESS_VIDEO ? "connected" : g_sess == SESS_RUNNING || g_sess == SESS_STARTING ? "connecting"
               : g_sess == SESS_NOLIB ? "AA library missing" : "waiting for phone");
}
/* `naad --restore`: what a dead daemon leaves behind besides the route (naaroute restore) and the layermanager set (the
   supervisor): libcicaa's ring still names it as its reader, and (emulator) the DSP output may still be on */
static int restore(void)
{
    int fd = shm_open(RING_NAME, O_RDWR, 0), r = 0; ring_hdr *rh;
    if (fd >= 0) {
        rh = mmap(0, sizeof *rh, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); close(fd);
        if (rh != MAP_FAILED && rh->magic == RING_MAGIC && rh->reader_pid && kill((pid_t)rh->reader_pid, 0) != 0) { rh->reader_pid = 0; r |= 1; }
    }
#ifdef NAA_EMU
    {   void *m = mmap_device_memory(0, 0x1000, PROT_READ | PROT_WRITE | PROT_NOCACHE, 0, QL_PHYS);
        if (m != MAP_FAILED && *(volatile uint32_t *)m == 0x514c4159u) { *(volatile uint32_t *)((volatile unsigned char *)m + QO_CTRL) &= ~1u; r |= 2; }
    }
#endif
    printf("NAAD restore: ring reader %s, DSP output %s\n", r & 1 ? "cleared" : "not ours", r & 2 ? "off" : "untouched");
    return 0;
}

/* `naad --settings` / `naad --set KEY=VALUE` (the supervisor, while naad does not run: app.conf settings=naad): publish the page's
   settings from naa.conf into the slot, or store one choice (VALUE = a value name or its index on the page) atomically and publish.
   Nothing else: no session, no route module, no video, no derived files; the stored value takes effect at the next Open. */
static int settings_mode(int set, const char *kv)
{
    const char *e = getenv("CICAPP_SLOT"); int f, slot = e ? atoi(e) : -1, r = 0; unsigned i, v;
    if (slot < 0 || slot >= CICAPPS_MAX || (f = shm_open(CICAPPS_SHM, O_RDWR, 0)) < 0) { printf("NAAD-FAIL settings: no slot (run by the supervisor)\n"); return 2; }
    P = mmap(0, sizeof(CicAppsShm), PROT_READ | PROT_WRITE, MAP_SHARED, f, 0); close(f);
    if (P == MAP_FAILED || !CICAPPS_VALID(P)) { printf("NAAD-FAIL settings: shm layout\n"); return 2; }
    S = &P->app[slot];
    if (set) {
        char k[32]; const char *val = kv ? strchr(kv, '=') : 0; int n = val ? (int)(val - kv) : 0;
        if (!val || n <= 0 || n >= (int)sizeof k) { LOG("SETTINGS --set %s: expected KEY=VALUE", kv ? kv : ""); return 2; }
        memcpy(k, kv, n); k[n] = 0; val++;
        for (i = 0; i < NSET && !lc_eq(k, SET[i].key); i++) ;
        if (i == NSET) { LOG("SETTINGS --set: unknown key '%s'", k); return 2; }
        for (v = 0; v < SET[i].n && !lc_eq(val, SET[i].val[v]); v++) ;
        if (v == SET[i].n && *val >= '0' && *val <= '9') v = (unsigned)atoi(val);
        if (v >= SET[i].n) { LOG("SETTINGS --set %s: '%s' is not a value of it", k, val); return 2; }
        r = conf_set(SET[i].key, SET[i].val[v]);
        if (S->set.version == APPSET_VERSION) S->set.err = (unsigned)r;
        if (r) LOG("SET %s = %s: naa.conf not written (%s) -> unchanged", SET[i].key, SET[i].val[v], strerror(r));
        else LOG("SET %s = %s: naa.conf written (naad not running: from the next Open)", SET[i].key, SET[i].val[v]);
    }
    g_quiet = 1; conf_read(&F); g_quiet = 0; C = F;
    if (S->set.version == APPSET_VERSION && S->set.n == NSET) settings_publish(0);
    else settings_declare();
    return r ? 1 : 0;
}

int main(int argc, char **argv)
{
    int f, loaded, fresh = 1, slot; long t_restart = 0, t_re = 0, backoff = 3000; unsigned last_sess = ~0u, was = 0; pthread_t vt; pthread_attr_t at;
    const char *e = getenv("CICAPP_SLOT");
    t0 = ms();
    setvbuf(stdout, 0, _IOLBF, 0);
    if (argc > 1 && !strcmp(argv[1], "--restore")) return restore();
    if (argc > 1 && !strcmp(argv[1], "--settings")) return settings_mode(0, 0);
    if (argc > 1 && !strcmp(argv[1], "--set")) return settings_mode(1, argc > 2 ? argv[2] : 0);
    for (f = 3; f < 256; f++) close(f);
    setprio(0, NAA_PRIO);                       /* threads created below inherit it */
    signal(SIGTERM, on_sig); signal(SIGINT, on_sig); signal(SIGHUP, SIG_IGN); signal(SIGPIPE, SIG_IGN);
    slot = e ? atoi(e) : -1;
    if (slot < 0 || slot >= CICAPPS_MAX) { printf("NAAD-FAIL no CICAPP_SLOT: naad is started by the platform supervisor (Open on its page)\n"); return 2; }
    f = shm_open(CICAPPS_SHM, O_RDWR, 0);
    if (f < 0) { printf("NAAD-FAIL shm %s\n", CICAPPS_SHM); return 2; }
    P = mmap(0, sizeof(CicAppsShm), PROT_READ | PROT_WRITE, MAP_SHARED, f, 0); close(f);
    if (P == MAP_FAILED || !CICAPPS_VALID(P)) { printf("NAAD-FAIL shm layout (not platform version %d)\n", CICAPPS_VERSION); return 2; }
    S = &P->app[slot];
    S->ridx = S->widx; S->app_want = WANT_BACK; g_sess = SESS_IDLE; g_frames = 0; S->screen_owned = 0;
    conf_load();
    settings_declare();
    LOG("UP pid=%d prio=%d slot=%d mode=%s", getpid(), getprio(0), slot, SCR_NAME[C.screen]);
    loaded = aa_load() == 0;
    if (!loaded) g_sess = SESS_NOLIB;
    status_update();
    pthread_attr_init(&at); pthread_attr_setstacksize(&at, 64 * 1024);
    if (pthread_create(&vt, &at, video_thread, 0) != 0) { LOG("video thread failed"); return 1; }
    while (!g_stop) {
        long now = ms(); unsigned foc = S->focus, busy = 0;
        S->app_beat++;
        if (loaded) busy = AA.busy();
        settings_poll(busy);                                    /* choices from the page (shim) -> naa.conf + what applies now */
        if (loaded) {
            if (!busy && (foc || C.autoconnect) && now >= t_restart) {   /* (re)start a session while the user is on the AA page
                                                                            (autoconnect=on: also in the background after the first Open) */
                if (!fresh && (conf_changed() || g_dirty)) conf_load();  /* naa.conf edited: takes effect at this session */
                fresh = 0; g_sess_logging = C.logging;
                AA.start(); g_sess = SESS_STARTING; t_restart = now + backoff; LOG("session start");
                busy = AA.busy();                               /* (re-read: the state below must not see the pre-start value) */
            }
            if (busy && g_sess == SESS_STARTING && g_frames) g_sess = SESS_VIDEO;
            if (!busy && (g_sess == SESS_STARTING || g_sess == SESS_VIDEO)) {
                g_sess = SESS_ENDED; LOG("session ended: %s", AA.result ? AA.result() : "");
                backoff = g_frames ? 3000 : (backoff < 30000 ? backoff * 2 : 30000);    /* a phone that never answers is not hammered */
            }
            if (g_sess != last_sess) { last_sess = g_sess; LOG("session state %u (%s)", g_sess, AA.status()); status_update(); }
            if (foc) input_drain(); else S->ridx = S->widx;      /* without the focus the keys are the HMI's, never ours */
            if (AA.proj && g_sess == SESS_VIDEO && !AA.proj() && !(S->app_want & WANT_LEAVE)) { S->app_want |= WANT_LEAVE; LOG("phone went native -> leave at the next key"); }
        }
        if (foc && !was) {
            LOG("focus gained");
            if (loaded && AA.proj && AA.project && !AA.proj()) AA.project();
            S->app_want &= ~(unsigned)WANT_LEAVE;
            if (hides_hmi()) { lm_show(VIDEO_CID); S->screen_owned = 1; t_re = now; }
        } else if (!foc && was) {
            LOG("focus lost");
            if (S->screen_owned) { lm_show(HMI_CID); S->screen_owned = 0; }
        }
        if (foc && hides_hmi() && now - t_re >= 500) { lm_show(VIDEO_CID); S->screen_owned = 1; t_re = now; }
        if (S->screen_owned && !hides_hmi()) { lm_show(HMI_CID); S->screen_owned = 0; }        /* screen mode changed by a re-read */
        was = foc;
        nap_ms(foc ? 5 : 20);
    }
    if (S->screen_owned) { lm_show(HMI_CID); S->screen_owned = 0; }
    LOG("EXIT clean");
    pthread_join(vt, 0);
    return 0;
}
