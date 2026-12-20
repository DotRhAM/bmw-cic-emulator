/* shim.cpp -- NAA SHIM: the only Android Auto code that runs inside HmiMain (car/apps/naa/notes/native-aa-design.md).
 * Derived from the proven handoff shim emu/app/shim.cpp (emu/app-notes/native-app-architecture.md, run H2 16/16).
 * It owns no pixels, no sockets, no protocol, no thread.  On the HMI thread it does:
 *   1. "Android Auto" (button action 181): start the supervisor + AA daemon if not running (spawn, fds 0-2 only, no zombie,
 *      new session) and open the plugin's terminalUI page 210 (triggerEvent 202).  HmiMain's own focus on that page IS the
 *      ownership token for screen and iDrive.
 *   2. page 210 keys (action 211): rotary / push / pad / BACK -> one ring entry each in shared memory (naad forwards them to the
 *      phone).  BACK goes to the phone when the daemon claims it (app_want bit 0); BACK held >= NAA_BACK_LEAVE_MS leaves the page;
 *      any key while the daemon is dead leaves the page; leaving happens on a release edge only.
 *   3. page 210 focus events (field 4): focus word in shared memory (naad shows / hides the AA picture on it).
 *   4. page 10 settings (design 3a.1, appset.h): renders whatever settings naad declared in shared memory as the page's own
 *      buttons ("Label: Value"; hidden / disabled through the RHMI visible / enabled properties) at every page event, and turns a
 *      press into the next value in shared memory.  naad stores it in naa.conf; this code touches no file.
 * create() only constructs the framework PluginApp and registers its handlers: no file, no thread, no spawn at boot.
 * No experiment knobs.  The RAM log (/dev/shmem/naashim.log) exists only in emulator builds (-DNAA_RAMLOG); car builds are
 * built without it (build.sh NAA_CAR=1).
 * ABI: framework classes of the car's libAppFramework.A.so / libCoreFramework.A.so (the 10 imports of emu/app/shim.cpp + setProperty,
 * Parcel(bool) C1, Parcel D2; all checked against private/dumps/hdd-20261217/root/lib/dll/); delegate = {object, stub}; 20-byte pluginAppInfo (HmiMain 0x8e597ec). */
#include <fcntl.h>
#include <unistd.h>
#include <signal.h>
#include <spawn.h>
#include <time.h>
#include <sys/mman.h>
#include "naashm.h"

namespace bmw {
class IDispatcher; class Bundle; class Parcel;
class Variant { public: unsigned int type() const; };
template <class K, class V> class Map { public: void* getAssocAt(const K&, unsigned int&) const; };
template <class T> class BasicString { public: explicit BasicString(const T*); ~BasicString(); private: T* data; };
template <class R, class A1, class A2, class A3, class A4> class Delegate { public: void* object; R (*stub)(void*, A1); };
class PluginApp {
public:
    PluginApp(IDispatcher&, BasicString<char>, const Bundle&, const Bundle&);
    void addHandler(unsigned, const Delegate<bool, const Parcel&, void, void, void>&);
    void addHandlerWithMap(unsigned, const Delegate<bool, const Map<unsigned, Variant>&, void, void, void>&);
    void addHandlerWithMap(unsigned, unsigned, const Delegate<bool, const Map<unsigned, Variant>&, void, void, void>&);
    void updateModel(unsigned, const char*);
    void triggerEvent(unsigned);
    void setProperty(unsigned, unsigned, const Parcel&);
private:
    unsigned int reserved[128];
};
}
/* bmw::Parcel(bool) and its destructor, called by symbol (libCoreFramework exports C1Eb and only the D2 destructor; no class
   layout is assumed here: the object lives in a buffer larger than any Parcel) */
extern void parcel_ctor_bool(void*, bool) __asm__("_ZN3bmw6ParcelC1Eb");
extern void parcel_dtor(void*) __asm__("_ZN3bmw6ParcelD2Ev");
typedef bmw::Map<unsigned, bmw::Variant> KeyMap;
typedef bmw::Delegate<bool, const bmw::Parcel&, void, void, void> Handler;
typedef bmw::Delegate<bool, const KeyMap&, void, void, void> KeyHandler;

/* ids = NaaShim.xml */
enum { ACT_OPEN = 181, MODEL_STATUS = 182, PAGE_MAIN = 10, PAGE_AA = 210, ACT_KEYS = 211, EV_OPEN = 202, EV_MAIN = 206 };
/* settings page (appset.h): APPSET_MAX slots = button CMP_SLOT0+i, action ACT_SLOT0+i, text model MODEL_SLOT0+i; hint label */
enum { CMP_SLOT0 = 21, ACT_SLOT0 = 221, MODEL_SLOT0 = 231, MODEL_HINT = 239 };
/* RHMI component properties (setProperty(component, id, Parcel(bool))): 1 enabled, 3 visible -- emulator-proven, see design 3a */
enum { PROP_ENABLED = 1, PROP_VISIBLE = 3 };
#ifndef NAA_SUP
#define NAA_SUP "/usr/bin/naasup"        /* car: /mnt/hbuser/naa/naasup (HDD, replaceable by FTP without a flash write) */
#endif
#ifndef NAA_BIN
#define NAA_BIN "/usr/bin/naad"
#endif
#define NAA_BACK_LEAVE_MS 1000

static NaaShm* g_shm = 0;
static unsigned g_seq = 0;
static long g_back_t = -1;              /* time of the BACK press (ms), -1 = none */

#ifdef NAA_RAMLOG
static int g_log = -1;
static unsigned put_s(char* b, unsigned n, const char* s) { while (*s && n < 250) b[n++] = *s++; return n; }
static unsigned put_u(char* b, unsigned n, unsigned v) { char t[12]; int i = 0; do { t[i++] = '0' + v % 10; v /= 10; } while (v); while (i && n < 250) b[n++] = t[--i]; return n; }
static void slog(const char* s, unsigned v = 0, const char* s2 = 0, unsigned v2 = 0) {
    if (g_log < 0) g_log = open("/dev/shmem/naashim.log", O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (g_log < 0) return;
    char b[256]; unsigned n = put_s(b, 0, "NAASHIM "); n = put_s(b, n, s); n = put_s(b, n, " "); n = put_u(b, n, v);
    if (s2) { n = put_s(b, n, " "); n = put_s(b, n, s2); n = put_s(b, n, " "); n = put_u(b, n, v2); }
    b[n++] = '\n'; write(g_log, b, n);
}
#else
static inline void slog(const char*, unsigned = 0, const char* = 0, unsigned = 0) {}
#endif

static long now_ms() { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000L + t.tv_nsec / 1000000L; }
static NaaShm* shm() {
    if (g_shm) return g_shm;
    int f = shm_open(NAASHM_NAME, O_RDWR | O_CREAT, 0666);
    if (f < 0) return 0;
    ftruncate(f, sizeof(NaaShm));
    void* p = mmap(0, sizeof(NaaShm), PROT_READ | PROT_WRITE, MAP_SHARED, f, 0);
    close(f);
    if (p == MAP_FAILED) return 0;
    g_shm = static_cast<NaaShm*>(p);
    if (g_shm->magic != NAASHM_MAGIC) { g_shm->magic = NAASHM_MAGIC; g_shm->version = NAASHM_VERSION; }
    return g_shm;
}
static int app_alive(NaaShm* s) { return s && s->app_state == 1 && s->app_pid && kill((pid_t)s->app_pid, 0) == 0; }
static int sup_alive(NaaShm* s) { return s && s->sup_pid && kill((pid_t)s->sup_pid, 0) == 0; }
static void set_focus(NaaShm* s, unsigned f) { if (s && s->focus != f) { s->focus = f; s->focus_seq++; slog("focus", f); } }

static void start_daemon(NaaShm* s) {
    if (!s || sup_alive(s)) return;
    int map[3] = {0, 1, 2};                         /* nothing of HmiMain's (MOST channel, layermanager, files) leaks into the daemon */
    struct inheritance inh; inh.flags = SPAWN_NOZOMBIE | SPAWN_SETSID;
    char* argv[3] = {const_cast<char*>(NAA_SUP), const_cast<char*>(NAA_BIN), 0};
    s->app_state = 0; s->app_pid = 0; s->app_want = 0; s->ridx = s->widx;
    pid_t p = spawn(NAA_SUP, 3, map, &inh, argv, environ);
    s->sup_pid = p > 0 ? (unsigned)p : 0; s->n_spawns++;
    slog("spawn supervisor pid", p > 0 ? (unsigned)p : 0);
}
static void leave(bmw::PluginApp* app, const char* why) {
    slog(why); g_back_t = -1; app->triggerEvent(EV_MAIN);   /* the page's own focus event (field 4 = 0) then takes screen + iDrive back */
}
static const char* sess_text(NaaShm* s) {     /* the label's model replaces its XML text: the "Status: " prefix is here */
    if (!app_alive(s)) return sup_alive(s) ? "Status: starting" : "Status: not running";
    switch (s->sess) {
    case NAA_SESS_VIDEO: return "Status: connected";
    case NAA_SESS_RUNNING: case NAA_SESS_STARTING: return "Status: connecting";
    case NAA_SESS_NOLIB: return "Status: AA library missing";
    default: return "Status: waiting for phone";
    }
}
/* ---- settings page (appset.h): whatever the app declared, rendered with the page's own buttons.  O(APPSET_MAX), no I/O. ---- */
static signed char g_vis[APPSET_MAX], g_en[APPSET_MAX];   /* last property sent per slot (0/1), -1 = never sent */
static void prop(bmw::PluginApp* app, unsigned cmp, unsigned id, bool v) {
    unsigned int buf[64];                                  /* a Parcel is far smaller; constructed and destroyed here */
    parcel_ctor_bool(buf, v); app->setProperty(cmp, id, *reinterpret_cast<const bmw::Parcel*>(buf)); parcel_dtor(buf);
}
static void slot_props(bmw::PluginApp* app, unsigned i, int vis, int en) {
    if (g_vis[i] != vis) { g_vis[i] = (signed char)vis; prop(app, CMP_SLOT0 + i, PROP_VISIBLE, vis); }
    if (g_en[i] != en) { g_en[i] = (signed char)en; prop(app, CMP_SLOT0 + i, PROP_ENABLED, en); }
}
static AppSettings* settings(NaaShm* s) {
    if (!s || s->version != NAASHM_VERSION || s->set.version != APPSET_VERSION) return 0;
    return &s->set;
}
static unsigned cat(char* b, unsigned n, unsigned cap, const char* src, unsigned max) {   /* bounded append, keeps the NUL */
    for (unsigned k = 0; k < max && src[k] && n + 1 < cap; ++k) b[n++] = src[k];
    b[n] = 0; return n;
}
/* "Label: Value" + a note: the choice waits for the next phone session, or the app is not running */
static void slot_text(bmw::PluginApp* app, unsigned i, const AppSet* e, unsigned v, bool pending, bool alive) {
    char b[APPSET_LABEL + APPSET_VTXT + 40]; unsigned n = 0;
    n = cat(b, n, sizeof b, e->label, APPSET_LABEL); n = cat(b, n, sizeof b, ": ", 2);
    n = cat(b, n, sizeof b, v < APPSET_NVAL ? e->vtext[v] : "?", APPSET_VTXT);
    if (alive && pending) n = cat(b, n, sizeof b, " *", 2);   /* the hint label explains the star */
    app->updateModel(MODEL_SLOT0 + i, b); slog(b, i);
}
static void render(bmw::PluginApp* app, NaaShm* s, const char* why) {
    AppSettings* st = settings(s); unsigned n = st ? st->n : 0; bool alive = app_alive(s) != 0, star = false;
    if (n > APPSET_MAX) n = APPSET_MAX;
    for (unsigned i = 0; i < APPSET_MAX; ++i) {
        if (i >= n) { slot_props(app, i, 0, 0); continue; }
        const AppSet* e = &st->s[i]; unsigned nv = e->nval;
        bool waiting = e->want_seq != e->ack_seq;           /* the app has not taken the last choice yet */
        unsigned v = waiting ? e->want : e->cur;
        bool pending = waiting ? !(v < 32 && (e->now_mask >> v & 1)) : e->live != e->cur;
        if (!nv || nv > APPSET_NVAL) { slot_props(app, i, 0, 0); continue; }
        slot_text(app, i, e, v, pending, alive); star = star || pending;
        slot_props(app, i, 1, alive);                     /* greyed while the app is not running */
    }
    /* page width ~30 characters */
    const char* hint = !n ? "Settings appear after Open" : !alive ? "Not running: Open starts it"
                     : st->err ? "Could not save the change" : star ? "* from the next connection" : "";
    app->updateModel(MODEL_HINT, hint); slog(hint, n);
    slog(why, n, "alive", alive);
}
template <unsigned I> static bool onSlot(void* obj, const bmw::Parcel&) {
    bmw::PluginApp* app = static_cast<bmw::PluginApp*>(obj); NaaShm* s = shm(); AppSettings* st = settings(s);
    if (st && I < st->n && I < APPSET_MAX && app_alive(s)) {
        AppSet* e = &st->s[I]; unsigned nv = e->nval;
        if (nv && nv <= APPSET_NVAL) {
            unsigned base = e->want_seq != e->ack_seq ? e->want : e->cur;
            unsigned v = base + 1 < nv ? base + 1 : 0;
            e->want = v; __asm__ __volatile__("" ::: "memory"); e->want_seq = e->want_seq + 1;
            slog("setting", I, "->", v);
        }
    }
    render(app, s, "render after press");
    return true;
}
/* page 10 focus event: field 4 = 1 when the page is shown -> fresh status + settings from the app's current state */
static bool onMainFocus(void* obj, const KeyMap& map);
static bool onOpen(void* obj, const bmw::Parcel&) {
    bmw::PluginApp* app = static_cast<bmw::PluginApp*>(obj); NaaShm* s = shm();
    if (!s) { app->updateModel(MODEL_STATUS, "no shared memory"); return true; }
    s->n_opens++; slog("open, daemon alive", app_alive(s));
    start_daemon(s);
    app->updateModel(MODEL_STATUS, sess_text(s));
    app->triggerEvent(EV_OPEN);                     /* HMI opens page 210; its focus event (field 4 = 1) hands screen + iDrive to AA */
    return true;
}
/* terminalUI event map (as the car's static TerminalUIApp / A4A code receives it): field 11 = key | detents << 16, field 12 = down */
static unsigned decode(const KeyMap& map, unsigned* v) {
    unsigned valid = 0;
    if (reinterpret_cast<const unsigned*>(&map)[1] == 0) return 0;
    for (unsigned i = 0; i < 16; ++i) {
        unsigned hash = 0; v[i] = 0;
        const unsigned char* node = static_cast<const unsigned char*>(map.getAssocAt(i, hash));
        if (!node) continue;
        const bmw::Variant* val = reinterpret_cast<const bmw::Variant*>(node + 12);
        const unsigned* c = *reinterpret_cast<const unsigned* const*>(val);
        if (!c) continue;
        unsigned t = val->type();
        if (t == 16) { v[i] = c[1]; valid |= 1u << i; }
        else if (t == 19) { v[i] = reinterpret_cast<const unsigned char*>(c)[4]; valid |= 1u << i; }
    }
    return valid;
}
static void put_ev(NaaShm* s, unsigned key, unsigned steps, unsigned down) {
    NaaEv* e = &s->ev[s->widx % NAASHM_NEV];
    e->code = key; e->steps = steps ? steps : 1; e->down = down; e->seq = ++g_seq;
    s->widx++;
}
static bool onKeys(void* obj, const KeyMap& map) {
    bmw::PluginApp* app = static_cast<bmw::PluginApp*>(obj); NaaShm* s = shm();
    unsigned v[16]; unsigned valid = decode(map, v);
    if (!s || !(valid & (1u << 11))) return false;
    unsigned key = v[11] & 0xffff, steps = v[11] >> 16, down = (valid & (1u << 12)) ? v[12] : 1;
    s->n_keys++; slog("key", key, "down", down);
    /* leave only on a release edge (rotary events are releases): the release of a press must not reach the page we return to */
    if (!app_alive(s) && !sup_alive(s)) { if (!down) leave(app, "key with no daemon -> leave page"); return false; }
    if (s->app_want & 2) { if (!down) leave(app, "daemon asked to leave"); return false; }
    if (key == 2) {
        if (down) { if (g_back_t < 0) g_back_t = now_ms(); return false; }
        long held = g_back_t < 0 ? 0 : now_ms() - g_back_t; g_back_t = -1;
        if (!(s->app_want & 1) || held >= NAA_BACK_LEAVE_MS) { leave(app, "BACK -> leave page"); return false; }
        put_ev(s, 2, 1, 1); put_ev(s, 2, 1, 0);      /* short BACK: one press + release for the phone */
        return false;
    }
    put_ev(s, key, steps, down);
    return false;
}
/* page 210 focus event: field 4 (bool) = 1 focus gained, 0 focus lost (emulator run X2; BACK, MENU, hard keys, popups all end here) */
static bool onFocus(void*, const KeyMap& map) {
    NaaShm* s = shm(); unsigned v[16]; unsigned valid = decode(map, v);
    if (!s || !(valid & (1u << 4))) { slog("page-210 focus event without field 4"); return false; }
    if (!v[4] && s->focus) s->n_leaves++;
    if (!v[4]) g_back_t = -1;
    set_focus(s, v[4] ? 1 : 0);
    return false;
}

static bool onMainFocus(void* obj, const KeyMap& map) {
    bmw::PluginApp* app = static_cast<bmw::PluginApp*>(obj); NaaShm* s = shm(); unsigned v[16]; unsigned valid = decode(map, v);
    if ((valid & (1u << 4)) && !v[4]) return false;           /* focus lost: nothing to draw */
    if (s) app->updateModel(MODEL_STATUS, sess_text(s));
    render(app, s, "render page");
    return false;
}

extern "C" void* naa_create(bmw::IDispatcher& d, const char* name, const bmw::Bundle& dep, const bmw::Bundle& par) {
    if (!name || !*name) return 0;
    bmw::PluginApp* app = new bmw::PluginApp(d, bmw::BasicString<char>(name), dep, par);
    if (!app) return 0;
    Handler open_h = {app, &onOpen}; app->addHandler(ACT_OPEN, open_h);
    KeyHandler keys = {app, &onKeys}, focus = {app, &onFocus};
    app->addHandlerWithMap(ACT_KEYS, keys);
    app->addHandlerWithMap(PAGE_AA, 1, focus);
    KeyHandler main_h = {app, &onMainFocus}; app->addHandlerWithMap(PAGE_MAIN, 1, main_h);
    static bool (* const slot_stub[APPSET_MAX])(void*, const bmw::Parcel&) =
        { &onSlot<0>, &onSlot<1>, &onSlot<2>, &onSlot<3>, &onSlot<4>, &onSlot<5>, &onSlot<6>, &onSlot<7> };
    typedef char slots_must_match[APPSET_MAX == 8 ? 1 : -1];
    for (unsigned i = 0; i < APPSET_MAX; ++i) { g_vis[i] = g_en[i] = -1; Handler h = {app, slot_stub[i]}; app->addHandler(ACT_SLOT0 + i, h); }
    return app;
}
extern "C" void naa_destroy(void* app) {
    if (!app) return;
    if (g_shm) set_focus(g_shm, 0);
    typedef void (*DeletingDestructor)(void*);
    DeletingDestructor* vt = *reinterpret_cast<DeletingDestructor**>(app);
    vt[1](app);
}
extern "C" {
struct PluginAppInfo { unsigned int opaque[3]; void* (*create)(bmw::IDispatcher&, const char*, const bmw::Bundle&, const bmw::Bundle&); void (*destroy)(void*); };
typedef char info_must_be_20_bytes[sizeof(PluginAppInfo) == 20 ? 1 : -1];
PluginAppInfo pluginAppInfo = {{0, 0, 0}, &naa_create, &naa_destroy};
}
