/* shim.cpp -- HANDOFF SHIM: the only code that runs inside HmiMain (emu/app-notes/native-app-architecture.md, architecture A).
 * It owns no pixels, no sockets, no protocol.  It does three things on the HMI thread:
 *   1. "Open" (button action 181): start the app's supervisor if it is not running (spawn, fds 0-2 only, no zombie) and open
 *      the plugin's terminalUI page 210 (triggerEvent 202).  The HMI's own focus on that page IS the ownership token.
 *   2. page 210 keys (action 211): rotary / push / pad / BACK arrive here instead of driving the HMI; each is one ring entry in
 *      the shared memory.  BACK (unless the app claims it) and any key while the app is dead leave the page (triggerEvent 206).
 *   3. page 210 focus events: focus word in the shared memory (the app shows / hides its displayable on it).
 * create() only constructs the framework PluginApp and registers the handlers: no file, no thread, no spawn at boot.
 * ABI: the framework classes of the car's libAppFramework.A.so / libCoreFramework.A.so (symbols checked against
 * private/dumps/hdd-20261217/root/lib/dll/, see the notes); delegate = {object, stub}; 20-byte pluginAppInfo (HmiMain 0x8e597ec). */
#include <fcntl.h>
#include <unistd.h>
#include <signal.h>
#include <spawn.h>
#include <time.h>
#include <sys/mman.h>
#include "appshm.h"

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
private:
    unsigned int reserved[128];
};
}
typedef bmw::Map<unsigned, bmw::Variant> KeyMap;
typedef bmw::Delegate<bool, const bmw::Parcel&, void, void, void> Handler;
typedef bmw::Delegate<bool, const KeyMap&, void, void, void> KeyHandler;

/* ids = AppShim.xml */
enum { ACT_OPEN = 181, MODEL_STATUS = 182, PAGE_MAIN = 10, PAGE_APP = 210, ACT_KEYS = 211, EV_OPEN = 202, EV_MAIN = 206 };
#ifndef APP_SUP
#define APP_SUP "/usr/bin/appd"          /* car: a path on the HDD (/mnt/hbuser/apps/...), replaceable without a flash write */
#endif
#ifndef APP_BIN
#define APP_BIN "/usr/bin/napp"
#endif
#define SHIM_LOG "/dev/shmem/appshim.log"

static AppShm* g_shm = 0;
static int g_log = -1;
static unsigned g_seq = 0;
/* experiment knob (emulator): /dev/shmem/appshim.mode holds one digit; 1 = answer BACK with "true" instead of leaving */
static int back_mode() { int f = open("/dev/shmem/appshim.mode", O_RDONLY); char c = '0'; if (f < 0) return 0; if (read(f, &c, 1) != 1) c = '0'; close(f); return c - '0'; }

static unsigned put_s(char* b, unsigned n, const char* s) { while (*s && n < 250) b[n++] = *s++; return n; }
static unsigned put_u(char* b, unsigned n, unsigned v) { char t[12]; int i = 0; do { t[i++] = '0' + v % 10; v /= 10; } while (v); while (i && n < 250) b[n++] = t[--i]; return n; }
static void slog(const char* s, unsigned v = 0, const char* s2 = 0, unsigned v2 = 0) {
    if (g_log < 0) g_log = open(SHIM_LOG, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (g_log < 0) return;
    char b[256]; unsigned n = put_s(b, 0, "SHIM "); n = put_s(b, n, s); n = put_s(b, n, " "); n = put_u(b, n, v);
    if (s2) { n = put_s(b, n, " "); n = put_s(b, n, s2); n = put_s(b, n, " "); n = put_u(b, n, v2); }
    b[n++] = '\n'; write(g_log, b, n);
}
static AppShm* shm() {
    if (g_shm) return g_shm;
    int f = shm_open(APPSHM_NAME, O_RDWR | O_CREAT, 0666);
    if (f < 0) return 0;
    ftruncate(f, sizeof(AppShm));
    void* p = mmap(0, sizeof(AppShm), PROT_READ | PROT_WRITE, MAP_SHARED, f, 0);
    close(f);
    if (p == MAP_FAILED) return 0;
    g_shm = static_cast<AppShm*>(p);
    if (g_shm->magic != APPSHM_MAGIC) { g_shm->magic = APPSHM_MAGIC; g_shm->version = 1; }
    return g_shm;
}
static int app_alive(AppShm* s) { return s && s->app_state == 1 && s->app_pid && kill((pid_t)s->app_pid, 0) == 0; }
static int sup_alive(AppShm* s) { return s && s->sup_pid && kill((pid_t)s->sup_pid, 0) == 0; }
static void set_focus(AppShm* s, unsigned f) { if (s && s->focus != f) { s->focus = f; s->focus_seq++; slog("focus", f); } }

static void start_app(AppShm* s) {
    if (!s || sup_alive(s)) return;
    int map[3] = {0, 1, 2};                         /* nothing of HmiMain's (MOST channel, layermanager, files) leaks into the app */
    struct inheritance inh; inh.flags = SPAWN_NOZOMBIE | SPAWN_SETSID;
    char* argv[3] = {const_cast<char*>(APP_SUP), const_cast<char*>(APP_BIN), 0};
    s->app_state = 0; s->app_pid = 0; s->app_want = 0; s->ridx = s->widx;
    pid_t p = spawn(APP_SUP, 3, map, &inh, argv, environ);
    s->sup_pid = p > 0 ? (unsigned)p : 0; s->n_spawns++;
    slog("spawn supervisor pid", p > 0 ? (unsigned)p : 0);
}
static void leave(bmw::PluginApp* app, AppShm* s, const char* why) {
    slog(why); app->triggerEvent(EV_MAIN);          /* the page's own focus event (field 4 = 0) then takes screen + iDrive from the app */
}
static bool onOpen(void* obj, const bmw::Parcel&) {
    bmw::PluginApp* app = static_cast<bmw::PluginApp*>(obj); AppShm* s = shm();
    if (!s) { app->updateModel(MODEL_STATUS, "no shared memory"); return true; }
    s->n_opens++; slog("open, app alive", app_alive(s));
    start_app(s);
    app->triggerEvent(EV_OPEN);                     /* HMI opens page 210; its focus event (field 4 = 1) hands screen + iDrive to the app */
    return true;
}
/* terminalUI event map (as the car's static TerminalUIApp / A4A code receives it): field 11 = key | detents << 16, field 12 = down */
static unsigned decode(const KeyMap& map, unsigned* v, int log_it) {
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
        if (log_it) slog("  field", i, t == 16 ? "u32" : t == 19 ? "bool" : "type?", t == 16 || t == 19 ? v[i] : t);
    }
    return valid;
}
static bool onKeys(void* obj, const KeyMap& map) {
    bmw::PluginApp* app = static_cast<bmw::PluginApp*>(obj); AppShm* s = shm();
    unsigned v[16]; unsigned valid = decode(map, v, 0);
    if (!s || !(valid & (1u << 11))) return false;
    unsigned key = v[11] & 0xffff, steps = v[11] >> 16, down = (valid & (1u << 12)) ? v[12] : 1;
    s->n_keys++; slog("key", key, "down", down);
    /* leave only on a release edge (rotary events are releases): the release of a press must not reach the page we return to */
    if (!app_alive(s) && !sup_alive(s)) { if (!down) leave(app, s, "key with no app -> leave page"); return false; }
    if (s->app_want & 2) { if (!down) leave(app, s, "app asked to leave"); return false; }
    if (key == 2 && !(s->app_want & 1)) {           /* BACK: on the release edge, so no half of the press reaches the page we return to */
        int mode = back_mode();
        if (mode == 1) { slog("BACK -> return true (mode 1)", down); return true; }
        if (!down) leave(app, s, "BACK -> leave page");
        return false;
    }
    AppEv* e = &s->ev[s->widx % APPSHM_NEV];
    e->code = key; e->steps = steps ? steps : 1; e->down = down; e->seq = ++g_seq;
    s->widx++;
    return false;
}
/* page 210 focus event: field 4 (bool) = 1 focus gained, 0 focus lost (emulator run X2; BACK, MENU, hard keys, popups all end here) */
static bool onFocus(void*, const KeyMap& map) {
    AppShm* s = shm(); unsigned v[16]; unsigned valid = decode(map, v, 0);
    if (!s || !(valid & (1u << 4))) { slog("page-210 focus event without field 4"); return false; }
    if (!v[4] && s->focus) s->n_leaves++;
    set_focus(s, v[4] ? 1 : 0);
    return false;
}

extern "C" void* shim_create(bmw::IDispatcher& d, const char* name, const bmw::Bundle& dep, const bmw::Bundle& par) {
    if (!name || !*name) return 0;
    bmw::PluginApp* app = new bmw::PluginApp(d, bmw::BasicString<char>(name), dep, par);
    if (!app) return 0;
    Handler open_h = {app, &onOpen}; app->addHandler(ACT_OPEN, open_h);
    KeyHandler keys = {app, &onKeys}, focus = {app, &onFocus};
    app->addHandlerWithMap(ACT_KEYS, keys);
    app->addHandlerWithMap(PAGE_APP, 1, focus);
    return app;
}
extern "C" void shim_destroy(void* app) {
    if (!app) return;
    if (g_shm) set_focus(g_shm, 0);
    typedef void (*DeletingDestructor)(void*);
    DeletingDestructor* vt = *reinterpret_cast<DeletingDestructor**>(app);
    vt[1](app);
}
extern "C" {
struct PluginAppInfo { unsigned int opaque[3]; void* (*create)(bmw::IDispatcher&, const char*, const bmw::Bundle&, const bmw::Bundle&); void (*destroy)(void*); };
typedef char info_must_be_20_bytes[sizeof(PluginAppInfo) == 20 ? 1 : -1];
PluginAppInfo pluginAppInfo = {{0, 0, 0}, &shim_create, &shim_destroy};
}
