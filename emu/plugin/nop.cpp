/* nop.cpp -- no-op HMI plugin for the emulator plugin dev loop (and the future gate-G2 rehearsal).
 * Loaded by HmiMain's CAppManager/ManagedPluginApp: dlopen(<file>) -> dlsym("pluginAppInfo") -> create().
 * It builds the framework PluginApp (required: the loader wants an instance), registers nothing, and appends
 * one line per call to /dev/shmem/nop-plugin.log (RAM).  NOP_CRASH=1 builds the crash-on-load variant.
 * ABI: 20-byte pluginAppInfo {3 opaque words, create, destroy}; checked by the loader at +12/+16
 * (HmiMain 0x8e597ec..0x8e597fa).  No static constructors (globals are POD). */
namespace bmw {
class IDispatcher;
class Bundle;
template <class T> class BasicString {
public:
    explicit BasicString(const T*);
    ~BasicString();
private:
    T* data;
};
class PluginApp {
public:
    PluginApp(IDispatcher&, BasicString<char>, const Bundle& dependencies, const Bundle& parameters);
private:
    unsigned int reserved[128];   /* oversized storage; real size unknown (>= 268 B per CFW notes) */
};
}

extern "C" {
int open(const char*, int, ...);
int write(int, const void*, unsigned int);
int close(int);
}
#define O_WRONLY 0x0001
#define O_APPEND 0x0008
#define O_CREAT  0x0100

static void nlog(const char* s) {
    int f = open("/dev/shmem/nop-plugin.log", O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (f < 0) return;
    unsigned n = 0; while (s[n]) ++n;
    write(f, s, n); write(f, "\n", 1); close(f);
}

extern "C" void* nop_create(bmw::IDispatcher& dispatcher, const char* name,
                            const bmw::Bundle& dependencies, const bmw::Bundle& parameters) {
    nlog("NOP: create enter");
#ifdef NOP_CRASH
    nlog("NOP: crash variant, writing to NULL");
    *(volatile int*)0 = 0x4e4f50;
#endif
    if (!name || !*name) return 0;
    bmw::PluginApp* app = new bmw::PluginApp(dispatcher, bmw::BasicString<char>(name), dependencies, parameters);
    nlog(app ? "NOP: PluginApp constructed" : "NOP: PluginApp alloc failed");
    return app;
}

extern "C" void nop_destroy(void* app) {
    nlog("NOP: destroy");
    if (!app) return;
    typedef void (*DeletingDestructor)(void*);
    DeletingDestructor* vt = *reinterpret_cast<DeletingDestructor**>(app);
    vt[1](app);   /* framework deleting destructor (as AAPlugin/CFW do) */
}

extern "C" {
struct PluginAppInfo {
    unsigned int opaque[3];
    void* (*create)(bmw::IDispatcher&, const char*, const bmw::Bundle&, const bmw::Bundle&);
    void (*destroy)(void*);
};
typedef char info_must_be_20_bytes[sizeof(PluginAppInfo) == 20 ? 1 : -1];
PluginAppInfo pluginAppInfo = {{0, 0, 0}, &nop_create, &nop_destroy};
}
