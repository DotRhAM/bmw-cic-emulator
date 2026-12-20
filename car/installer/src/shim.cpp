/* shim.cpp -- INSTALLER build of the handoff shim (from emu/app/shim.cpp, emu/app-notes/native-app-architecture.md, architecture A).
 * The only code that runs inside HmiMain.  Differences to the prototype, all toward "nothing here can block or kill the HMI":
 *   - create() = the prototype's (framework ctor + 3 handler registrations) + a per-instance vtable copy whose start() slot calls
 *     the framework's start() and then makes ONE PluginApp::post() of a delayed closure (a post before start() is dropped by the
 *     framework).  No file, no thread, no spawn in create() or start().
 *   - BOOT HOOK: the delayed closure runs later ON THE HMI'S OWN DISPATCHER THREAD (so the HMI is up and dispatching), once per
 *     HmiMain process.  It spawns /bin/ksh (boot IFS = RAM, never the HDD) with a fixed inline launcher; the launcher, in its own
 *     process, waits for the HDD and runs /mnt/hbuser/cicapps/boot.sh (kill switch, then the supervisor).  Child: fds 0-2 closed,
 *     no zombie, own session, explicit priority below the HMI's.  The HMI thread never waits for the HDD.
 *   - "Open" no longer spawns anything (the prototype spawned appd from a fixed path in the HMI thread): it bumps n_opens in the
 *     shared memory, the supervisor starts the app.  No supervisor -> the page opens, the first key release leaves it.
 *   - removed: the /dev/shmem/appshim.mode experiment knob and the RAM log (prototype cleanup items).
 * ABI: framework classes of the car's libAppFramework.A.so / libCoreFramework.A.so; the boot hook uses the exported
 * bmw::newRunnable<bmw::PluginApp>(PluginApp&, void (PluginApp::*)()) and PluginApp::post(Runnable*, unsigned) (symbols in
 * analysis/libs/libAppFramework.A.so.syms.txt); the member-function pointer is built from a plain function (GCC ABI:
 * {pfn, delta}, pfn even = non-virtual, this in r4). */
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <signal.h>
#include <spawn.h>
#include <sched.h>
#include <sys/mman.h>
#include "appshm.h"

namespace bmw {
class IDispatcher; class Bundle; class Parcel; class Runnable; class PluginApp;
class Variant { public: unsigned int type() const; };
template <class K, class V> class Map { public: void* getAssocAt(const K&, unsigned int&) const; };
template <class T> class BasicString { public: explicit BasicString(const T*); ~BasicString(); private: T* data; };
template <class R, class A1, class A2, class A3, class A4> class Delegate { public: void* object; R (*stub)(void*, A1); };
template <class T> Runnable* newRunnable(T&, void (T::*)());
class PluginApp {
public:
    PluginApp(IDispatcher&, BasicString<char>, const Bundle&, const Bundle&);
    void addHandler(unsigned, const Delegate<bool, const Parcel&, void, void, void>&);
    void addHandlerWithMap(unsigned, const Delegate<bool, const Map<unsigned, Variant>&, void, void, void>&);
    void addHandlerWithMap(unsigned, unsigned, const Delegate<bool, const Map<unsigned, Variant>&, void, void, void>&);
    void updateModel(unsigned, const char*);
    void triggerEvent(unsigned);
    void post(Runnable*, unsigned);
private:
    unsigned int reserved[128];
};
}
typedef bmw::Map<unsigned, bmw::Variant> KeyMap;
typedef bmw::Delegate<bool, const bmw::Parcel&, void, void, void> Handler;
typedef bmw::Delegate<bool, const KeyMap&, void, void, void> KeyHandler;
typedef void (bmw::PluginApp::*Pmf)();

/* ids = AppShim.xml */
enum { ACT_OPEN = 181, MODEL_STATUS = 182, PAGE_MAIN = 10, PAGE_APP = 210, ACT_KEYS = 211, EV_OPEN = 202, EV_MAIN = 206 };
#ifndef BOOT_DELAY_MS
#define BOOT_DELAY_MS 20000              /* after create(); the closure runs on the HMI thread at or after this */
#endif
#ifndef BOOT_PRIO
#define BOOT_PRIO 9                      /* HmiMain runs at 11 */
#endif
/* the launcher: runs in its own ksh process; waits up to 120 s for the HDD file, then hands over to boot.sh (kill switch there) */
static const char LAUNCH[] =
    "B=/mnt/hbuser/cicapps;i=0;"
    "while [ ! -f $B/boot.sh ] && [ $i -lt 120 ];do /mnt/EFS_RO/bin/sleep 1;i=$((i+1));done;"
    "[ -f $B/boot.sh ] && exec /bin/ksh $B/boot.sh";

static AppShm* g_shm = 0;
static unsigned g_seq = 0, g_keys_since_open = 0;
static int g_boot_done = 0;

static AppShm* shm() {                  /* /dev/shmem is procnto (RAM): no disk on this path */
    if (g_shm) return g_shm;
    int f = shm_open(APPSHM_NAME, O_RDWR | O_CREAT, 0666);
    if (f < 0) return 0;
    ftruncate(f, sizeof(AppShm));
    void* p = mmap(0, sizeof(AppShm), PROT_READ | PROT_WRITE, MAP_SHARED, f, 0);
    close(f);
    if (p == MAP_FAILED) return 0;
    g_shm = static_cast<AppShm*>(p);
    if (g_shm->magic != APPSHM_MAGIC) { g_shm->magic = APPSHM_MAGIC; g_shm->version = 2; }
    return g_shm;
}
static int pid_alive(unsigned pid) { return pid && kill((pid_t)pid, 0) == 0; }
static int app_alive(AppShm* s) { return s && s->app_state == 1 && pid_alive(s->app_pid); }
static int sup_alive(AppShm* s) { return s && pid_alive(s->sup_pid); }
static void set_focus(AppShm* s, unsigned f) { if (s && s->focus != f) { s->focus = f; s->focus_seq++; } }

/* ---- boot hook: one spawn of /bin/ksh, from the HMI's dispatcher thread, once per HmiMain process ---- */
static void boot_hook(bmw::PluginApp*) {
    if (g_boot_done) return;
    g_boot_done = 1;
#ifdef SHIM_CRASH_HOOK
    *(volatile int*)0 = 1;                          /* FAULT INJECTION build only (AppShimCrashHook.so): never installed on a car */
#endif
    AppShm* s = shm();
    static char sh[] = "/bin/ksh", dc[] = "-c";
    static char path[] = "PATH=/bin:/usr/bin:/sbin:/usr/sbin:/mnt/EFS_RO/bin:/mnt/EFS_RO/opt/bin";
    static char ldp[] = "LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib";
    char* argv[4] = {sh, dc, const_cast<char*>(LAUNCH), 0};
    char* envp[3] = {path, ldp, 0};
    int map[3] = {SPAWN_FDCLOSED, SPAWN_FDCLOSED, SPAWN_FDCLOSED};   /* nothing of HmiMain's leaks into the child */
    struct inheritance inh;
    memset(&inh, 0, sizeof inh);
    inh.flags = SPAWN_NOZOMBIE | SPAWN_SETSID | SPAWN_EXPLICIT_SCHED;
    inh.policy = SCHED_RR; inh.param.sched_priority = BOOT_PRIO;
    pid_t p = spawn("/bin/ksh", 3, map, &inh, argv, envp);
    if (s) { s->boot_pid = p > 0 ? (unsigned)p : 0; s->n_boot = 1; }
}
static Pmf pmf_of(void (*fn)(bmw::PluginApp*)) {
    struct { void (*f)(bmw::PluginApp*); long delta; } raw = {fn, 0};
    typedef char pmf_is_two_words[sizeof(Pmf) == sizeof(raw) ? 1 : -1];
    Pmf m; memcpy(&m, &raw, sizeof m); return m;
}

/* ---- deferring the post until the framework has started the app ----
 * PluginApp::post() goes to PluginAppHandler::enqueue(), which drops every message while the handler is not started: the
 * handler's ctor sets state 2 and only PluginAppHandler::start() (called from the virtual PluginApp::start()) sets 0
 * (analysis/libs/libAppFramework.A.so.dis 0xeb8a, 0xee4c, 0xf050, 0xa71c; emulator: a post from create() never ran).
 * So the post is made right after the framework's start() returns, through a copy of THIS object's vtable whose start slot
 * calls the original start first.  Primary vtable of bmw::PluginApp (_ZTVN3bmw9PluginAppE 0x1059c): offset-to-top, typeinfo,
 * then 26 slots from 0x105a4 (0 D1, 1 D0, 2 start, 3 stop, ... 25 invokeCDSUpdate).  Only our own instance is affected. */
enum { VT_SLOTS = 26, VT_START = 2 };
typedef int (*StartFn)(bmw::PluginApp*);
static void* g_vt[2 + VT_SLOTS];
static StartFn g_start = 0;
static int g_posted = 0;
static int start_then_post(bmw::PluginApp* app) {
    int r = g_start(app);
#ifdef SHIM_DEBUG
    { AppShm* s = shm(); if (s) s->n_leaves = 0x5100 + (unsigned)r; }   /* DEBUG: start() seen, with its result */
#endif
#ifndef NO_BOOT_HOOK
    if (!g_posted) {
        g_posted = 1;
        bmw::Runnable* rn = bmw::newRunnable<bmw::PluginApp>(*app, pmf_of(&boot_hook));
        if (rn) app->post(rn, BOOT_DELAY_MS);
    }
#endif
    return r;
}
static void hook_start(bmw::PluginApp* app) {
    void** vp = *reinterpret_cast<void***>(app);
    memcpy(g_vt, vp - 2, sizeof g_vt);
    StartFn mine = &start_then_post;                     /* function <-> data pointer: same 32-bit word on SH-4 */
    memcpy(&g_start, &vp[VT_START], sizeof g_start);
    memcpy(&g_vt[2 + VT_START], &mine, sizeof mine);
    *reinterpret_cast<void***>(app) = g_vt + 2;
}

static void leave(bmw::PluginApp* app) { app->triggerEvent(EV_MAIN); }   /* the page's focus event (0) then takes screen + iDrive back */
static bool onOpen(void* obj, const bmw::Parcel&) {
    bmw::PluginApp* app = static_cast<bmw::PluginApp*>(obj); AppShm* s = shm();
    if (!s) { app->updateModel(MODEL_STATUS, "no shared memory"); return true; }
    g_keys_since_open = 0;
    if (!app_alive(s)) { s->app_state = 0; s->ridx = s->widx; }
    s->n_opens++;                                    /* the supervisor starts the app (if it runs) */
    if (!sup_alive(s)) app->updateModel(MODEL_STATUS, "supervisor not running");
    app->triggerEvent(EV_OPEN);                     /* HMI opens page 210; its focus event (field 4 = 1) hands screen + iDrive to the app */
    return true;
}
/* terminalUI event map: field 11 = key | detents << 16, field 12 = down */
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
static bool onKeys(void* obj, const KeyMap& map) {
    bmw::PluginApp* app = static_cast<bmw::PluginApp*>(obj); AppShm* s = shm();
    unsigned v[16]; unsigned valid = decode(map, v);
    if (!s || !(valid & (1u << 11))) return false;
    unsigned key = v[11] & 0xffff, steps = v[11] >> 16, down = (valid & (1u << 12)) ? v[12] : 1;
    s->n_keys++; g_keys_since_open++;
    /* leave only on a release edge: the release of a press must not reach the page we return to */
    if (!app_alive(s)) {
        int starting = sup_alive(s) && s->app_state == 0 && g_keys_since_open < 16;
        if (!starting && !down) leave(app);
        return false;
    }
    if (s->app_want & 2) { if (!down) leave(app); return false; }
    if (key == 2 && !(s->app_want & 1)) { if (!down) leave(app); return false; }
    AppEv* e = &s->ev[s->widx % APPSHM_NEV];
    e->code = key; e->steps = steps ? steps : 1; e->down = down; e->seq = ++g_seq;
    s->widx++;
    return false;
}
static bool onFocus(void*, const KeyMap& map) {
    AppShm* s = shm(); unsigned v[16]; unsigned valid = decode(map, v);
    if (!s || !(valid & (1u << 4))) return false;
    if (!v[4] && s->focus) s->n_leaves++;
    set_focus(s, v[4] ? 1 : 0);
    return false;
}

extern "C" void* shim_create(bmw::IDispatcher& d, const char* name, const bmw::Bundle& dep, const bmw::Bundle& par) {
#ifdef SHIM_CRASH
    *(volatile int*)0 = 1;                          /* FAULT INJECTION build only (AppShimCrash.so): never installed on a car */
#endif
    if (!name || !*name) return 0;
    bmw::PluginApp* app = new bmw::PluginApp(d, bmw::BasicString<char>(name), dep, par);
    if (!app) return 0;
    Handler open_h = {app, &onOpen}; app->addHandler(ACT_OPEN, open_h);
    KeyHandler keys = {app, &onKeys}, focus = {app, &onFocus};
    app->addHandlerWithMap(ACT_KEYS, keys);
    app->addHandlerWithMap(PAGE_APP, 1, focus);
#ifdef SHIM_DEBUG
    { AppShm* s = shm(); if (s) s->n_boot = 7; }    /* DEBUG build only (AppShimDbg.so): marks create() in the shm, never shipped */
#endif
    hook_start(app);                                 /* the boot hook is posted when the framework starts the app */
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
