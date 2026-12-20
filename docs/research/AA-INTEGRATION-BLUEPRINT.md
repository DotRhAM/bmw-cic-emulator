# Integration Blueprint — Third-party apps inside a BMW CIC head unit (Harman "BMW L6", QNX 6.3.2, SH7785)

> Derived from a working, car-tested native Android Auto plugin.
> Evidence base: `third_party/bmw-cic-androidauto/` (PolyForm Noncommercial 1.0.0 — read the licence before
> reusing code), the extracted `HmiMain`, and the two verified architecture reviews.
>
> **Paths below are relative to `/Users/isaacrivas10/Personal/bmw`.**
> `AA` = `third_party/bmw-cic-androidauto`.
>
> **Not in this document, by policy:** this car's VIN, the head unit's root credentials, and the
> contents of `AA/certs/*.CRT` / `AA/certs/*.KEY` (an Android Auto head-unit certificate + private
> key; those two paths are forbidden material — they are referenced only as a *path*, never read).

**Hardware/OS under test:** 2012 F13 650i, CIC HIGH, Harman/Becker "BMW L6", QNX Neutrino 6.3.2,
Renesas SuperH SH7785 (SH-4, little-endian, `shle`), firmware `M12162A`, HMI build `9283417A`
(the plugin's base profile). `HmiMain` = 19,611,648 B inside the second boot image at
`memifs2 -o 0x00740000 /` (`FINDINGS.md:90`; extraction recipe `AA/tools/hmi_profile.py:323-336`).

---

## 0. Executive summary

Two entirely different surfaces make this thing work, and a blueprint must keep them apart:

| Surface | What it is | Stability |
|---|---|---|
| **Published/framework surface** — `<plugin>` manifest, `AAPlugin.xml` UI description, `bmw::PluginApp` methods exported by `libAppFramework.A.so`, layer-manager client API, `libgf`, io-audio, io-usb/libusbdi, `libdspipc` symbol set, `/dev/shmem` rings | Ordinary dynamic linking + XML. Any SH4 binary can use it. | **Stable** across HMI builds |
| **Private/fixed-address surface** — ~40 hard-coded `HmiMain` addresses (`0x08…`/`0x09…`), object field offsets, vtable slot numbers, connection IDs, layer CIDs | Intra-binary ABI, fingerprinted at run time, translated per build by a profile table | **Fragile** — breaks on any new HmiMain build unless a profile is added |

The Android Auto plugin is ~2,800 lines of "framework surface" (UI, iDrive, install, build) and
~1,000 lines of "private surface" (video route, layering, audio connection, executor marshalling).
Only the first half transfers to a different app without reverse engineering.

---

## 1. Load mechanism

### 1.1 The contract: manifest + XML + `.so`, in `Plugins/<DIR>/`

Three files, exactly as the stock plugins ship them (`AA/src/plugin/AAPlugin.manifest:1-18`):

```xml
AA/src/plugin/AAPlugin.manifest:2-18
<plugin>
    <name>AAPlugin</name>
    <type>App</type>
    <file>/usr/Hmi/data/ro/Plugins/AAP/AAPlugin.so</file>
    <config>
        <autoStart>true</autoStart>
        <dependencies>
            <pluginAppConnector>
                <type>MOST</type>
                <id>0</id>
            </pluginAppConnector>
        </dependencies>
        <parameters>
            <DescFile>/usr/Hmi/data/ro/Plugins/AAP/AAPlugin.xml</DescFile>
        </parameters>
    </config>
</plugin>
```

What each field actually does, checked against the stock manifests in the dump
(`private/dumps/live-ftp-20261215/mnt/EFS_RO/Hmi/data/ro/Plugins/`, read-only) and against `HmiMain`:

* `<name>` — the plugin's identity string; it is what `HmiMain` passes to the export as
  `const char* name` (`AA/src/plugin/AAPlugin.cpp:1545-1548`). It is **not** required to equal the
  directory name.
* `<type>App</type>` — stock plugins all use `App`. Semantic role of the plugin in the HMI.
* `<file>` — path of the `.so`. Stock manifests use one of two tokens instead of a literal path:
  `<file>{staticLibrary}</file>` (A4AApp, PIM, TerminalUIApp) or `{pluginDir}/X.xml` for the XML.
  `HmiMain`'s scanner owns those substitutions: its dynamic symbol table exposes
  `ManagedPluginApp::STATIC_LIBRARY_WILDCARD` (`_ZN16ManagedPluginApp23STATIC_LIBRARY_WILDCARDE`
  @ `0x92f0b4c`), `ManagedPluginApp::PLUGIN_DIR_WILDCARD` (@ `0x92f0b48`) and
  `ManagedPluginApp::PATH_DELIMITER` (@ `0x92f0b50`); the strings `"/Plugins/"` @ `0x9131e3c`,
  `"%s/%s.so"` @ `0x9151884` and `".manifest"` @ `0x9151dcc` are in the same binary.
  **The AA plugin breaks the convention and hard-codes absolute paths** (`AAPlugin.manifest:5,15`),
  which is exactly why the installer only has to copy `.so`/`.xml`/`.manifest` and never rewrites
  them (`AA/installer/copie_scr.plain.sh:192-201` handles the alternate-HmiMain case by reusing the
  same absolute paths).
* `<autoStart>true</autoStart>` — the plugin is created during HmiMain startup, not on first visit.
  Corroborated by design comments that deliberately *defer* risky work out of `create` precisely
  because create runs on every boot: `AA/src/plugin/AAPlugin.cpp:1435-1437` ("installed at the first
  Connect, not at create, so a mistake cannot cause a boot loop") and `:1572-1573`.
* `<pluginAppConnector>` — a **declared dependency on a vehicle-bus connector**: stock plugins ask for
  `MOST` id `124` (A4AApp), `MOST` id `5` (PIM), `ICE` id `140` (TerminalUIApp). The AA plugin declares
  `MOST` id `0` and **never uses it** — see §9.
* `<DescFile>` — the UI description XML (below). Without it `HmiMain` errors with
  `"Error: Manifest XML data is corrupt" / "does not contain a <plugin> tag" /
  "Plugin has no valid PluginAppConnector"` (strings in `HmiMain`).

### 1.2 The `Plugins/<DIR>` naming convention — and the "4 bytes" claim

**Claim as written in the project's own doc:**

```
AA/docs/ARQUITECTURA.md:18-19
* Lo carga HmiMain al arrancar desde `Plugins/AAP` (nombre de carpeta de 3 letras:
  el escáner de plugins del CIC solo guarda 4 bytes del nombre del directorio).
```

**Verification result: unconfirmed, and contradicted by the stock plugins.** Three facts:

1. It cannot be verified from the repo's source: the scanner is inside `HmiMain`, and no scanner code
   ships here. The plugin never reads a directory name — it only receives `name` from the framework
   (`AAPlugin.cpp:1545-1548`).
2. The stock plugin directories in the captured `/mnt/EFS_RO` are `PIM` (3 chars), `A4AApp` (6) and
   `TerminalUIApp` (13). A hard 4-byte (3-char + NUL) truncation cannot be what drives discovery, or
   two of the three factory plugins could not load. (`TerminalUIApp` uses a `.terminalui` file instead
   of a `.manifest`, so it may come through a different scanner — but `A4AApp` is a plain `.manifest`
   plugin with a 6-char directory.)
3. What *is* verifiable is that the scanner is the class `ManagedPluginApp`
   (`_ZTV16ManagedPluginApp` @ `0x9236bcc`) with the wildcard/delimiter statics above, i.e. it globs
   `/Plugins/*` and substitutes the directory into `{pluginDir}`.

**Practical conclusion for a new app:** use a short (3-letter) directory name anyway — it costs
nothing and satisfies the claim either way — but do **not** design anything around a 4-byte limit.
The authority for identity is `<name>` in the manifest, not the directory. If this matters, it is
cheap to settle on the car: add a plugin dir with a long name, boot, and watch `ps -f` / the
`otf` trace for `ManagedPluginApp` activity.

### 1.3 The exported ABI: a 20-byte descriptor with two function pointers

The `.so` exports one object and no C++ symbols:

```cpp
AA/src/plugin/AAPlugin.cpp:1591-1599
extern "C" {
struct CicPluginAppInfo {
    unsigned int opaque[3];
    void* (*create)(bmw::IDispatcher&, const char*, const bmw::Bundle&, const bmw::Bundle&);
    void (*destroy)(void*);
};
typedef char descriptor_must_be_20_bytes[sizeof(CicPluginAppInfo) == 20 ? 1 : -1];
CicPluginAppInfo pluginAppInfo = {{0, 0, 0}, &aap_create, &aap_destroy};
}
```

`create` builds the framework object by calling the *native* constructor of `bmw::PluginApp`
(declared by hand, `AAPlugin.cpp:54-66`, and satisfied at link time by the stub, at run time by
`libAppFramework.A.so`):

```cpp
AA/src/plugin/AAPlugin.cpp:1545-1575  (abridged)
bmw::PluginApp* app = new bmw::PluginApp(dispatcher, bmw::BasicString<char>(name), dependencies, parameters);
...
add(app, ACTION_CONNECT, &onConnect);            // 6 raActions
KeyHandler keys = {app, &onKeys}, focus = {app, &onFocus}, page = {app, &onPageFocus};
app->addHandlerWithMap(AA_KEYS, keys);
app->addHandlerWithMap(AA_SCREEN, 1, focus);
app->addHandlerWithMap(PAGE_MAIN, 1, page);
app->addHandlerWithMap(PAGE_MAIN_FIRST, 1, page);
location_init(app);      // OPTIONAL features, resolved with dlsym
u16_init();
g_hmi_tid = pthread_self();
...
iba_capture_pu();        // cache the HMI ProcUnit for later marshalling
```

`destroy` restores every hook it installed and then calls the *native deleting destructor* through
the object's vtable — `vtable[1]` — rather than `delete`, so the framework's own allocator runs
(`AAPlugin.cpp:1577-1589`).

### 1.4 Discovery timeline

1. Boot: `procnto-instr` → `memifs2 -o 0x00740000 /` → `srv-starter-QNX -c /etc/starter.cfg` →
   `HmiMain` (`-c=MTP,mtp00-out,mtp00-in -mp=11 …`, `CIC-DUMP-FORENSIC-REVIEW.md:420`).
2. `HmiMain` scans `/Plugins/*` (glob = `ManagedPluginApp::PLUGIN_DIR_WILDCARD`), reads each
   `*.manifest`, validates it (the three error strings above), then for `<autoStart>true</autoStart>`
   loads `<file>`, resolves `pluginAppInfo`, and calls `create`.
3. `create` registers actions/models/handlers and returns; **no `updateModel` may be called yet** —
   the adapter is not started, so the XML `text=` is what shows first
   (`AAPlugin.cpp:1573`).
4. User navigates Multimedia → the app page (`hmiState id="10"`, `AAPlugin.xml:28`), which fires
   `addHandlerWithMap(PAGE_MAIN, 1, …)` → the plugin refreshes its labels/status (`:1264-1269`,
   `:1560-1561`).

### 1.5 Alternate HmiMain from disk

A second `HmiMain` can be run out of `/mnt/hbuser` (`-ro=/mnt/hbuser/f30/ro`), and it reads manifests
only from *its own* `ro/Plugins`. The installer therefore also drops `.xml`/`.manifest` into
`/mnt/hbuser/*/ro/Plugins/AAP` when such a folder exists (`AA/installer/copie_scr.plain.sh:192-201`);
the `.so` still comes from flash via the absolute `<file>` path. See `AA/docs/HALLAZGOS.md:69-74`.

---

## 2. Plugin API surface

### 2.1 What is linked vs. what is `dlsym`'d

**Linked** (via `AA/tools/link_providers.json:1-75`, stubs generated at build time):

| Symbol | Provider | Used for |
|---|---|---|
| `bmw::PluginApp::PluginApp(IDispatcher&, BasicString<char>, const Bundle&, const Bundle&)` | `libAppFramework.A.so` | object construction (`:1548`) |
| `bmw::PluginApp::addHandler(unsigned, const Delegate<bool,const Parcel&,void,void,void>&)` | `libAppFramework.A.so` | `raAction` handlers (`:233-235`) |
| `bmw::PluginApp::addHandlerWithMap(unsigned, [unsigned,] const Delegate<bool,const Map<unsigned,Variant>&,…>&)` | `libAppFramework.A.so` | key + focus + page handlers (`:1557-1561`) |
| `bmw::PluginApp::updateModel(unsigned, const char*)` / `(unsigned, const BasicString<ushort>&)` / `(unsigned,int)` | `libAppFramework.A.so` | text models (`:203-220`, `:1250-1262`) |
| `bmw::PluginApp::triggerEvent(unsigned)` | `libAppFramework.A.so` | page jumps (`:1037`, `:1040`) |
| `bmw::BasicString<char>::BasicString/…D1`, `BasicString<ushort>::c_str/length` | `libCoreFramework.A.so` | name + wide text (`:38-47`) |
| `bmw::Map<unsigned,bmw::Variant>::getAssocAt`, `bmw::Variant::type()` | `libCoreFramework.A.so` | key extraction (`:34-37`, `:293-311`) |
| `operator new` (`_Znwj`) | `libecpp-ne.so.4` | `new PluginApp` |

**Resolved at run time with `dlsym`** — i.e. treated as *optional*, so the plugin still loads on a
firmware that lacks them:

| Symbol | Where | Why dynamic |
|---|---|---|
| `PluginApp::addDataUpdateHandler`, `PluginApp::activateDataUpdate` | `AAPlugin.cpp:1393-1394` | vehicle/language data feed is optional |
| `Parcel::readWString(BasicString<ushort>&)`, `BasicString<ushort>::C1Ev/D1Ev/c_str`, `Parcel::readUInt32` | `:1395-1399` | same |
| `BasicString<ushort>::C1EPKt` (ctor from `ushort*`), `D1Ev` | `:196-202` | used for UTF-16 `updateModel` |
| `libcicaa.so` entry points (`cicaa_start/busy/status/result/input/projection/project/mic_hold/speech_want`) | `:1225-1236` | the AA engine is a separate `.so` on disk, `dlopen`ed on Connect |

The hand-written declarations exist because **there are no C++ runtime headers for this target**:
the plugin re-declares ~20 libc functions itself and rebuilds `errno`
(`AAPlugin.cpp:71-108`). Global static constructors are also not run for plugins on this platform —
`iba_state.h:3-5` records `-init cic_loaded only`, hence all state is `.bss`/zero-initialised by hand.

### 2.2 `Delegate{object, stub}` — the whole callback ABI is two words

```cpp
AA/src/plugin/AAPlugin.cpp:48-53
/* Verified layout: operator() == stub(object, parcel). object != 0. */
template <class R, class A1, class A2, class A3, class A4> class Delegate {
public:
    void* object;
    R (*stub)(void*, A1);
};
AA/src/plugin/AAPlugin.cpp:109-111
typedef char pointer_must_be_32_bits[sizeof(void*) == 4 ? 1 : -1];
typedef bmw::Delegate<bool, const bmw::Parcel&, void, void, void> Handler;
typedef char delegate_must_be_two_words[sizeof(Handler) == 8 ? 1 : -1];
AA/src/plugin/AAPlugin.cpp:233-235
static void add(bmw::PluginApp* app, unsigned id, bool (*stub)(void*, const bmw::Parcel&)) {
    Handler h; h.object = app; h.stub = stub; app->addHandler(id, h);
}
```

A handler returns `bool` = *handled*. Every handler here returns `true` except the key/focus
handlers, which return `false` (`:328-329`, `:1264-1269`) — i.e. they observe and let the HMI keep
its own default behaviour. That is a deliberate, reusable pattern.

### 2.3 Page creation: `terminalUI` id 210

The UI is **declarative XML**, not code (`AA/src/plugin/AAPlugin.xml:1-49`):

```xml
AA/src/plugin/AAPlugin.xml:3-14,27-47
<pluginApp applicationType="Multimedia" applicationWeight="0" text="Android Auto">
  <actions>
    <raAction id="181" /> <raAction id="185" /> <raAction id="187" />
    <raAction id="189" /> <raAction id="204" /> <raAction id="191" />
    <hmiAction id="203" target="210" />      <!-- jump to our full-screen page -->
  </actions>
  <models>
    <raDataModel id="182"/> <raDataModel id="186"/> <raDataModel id="240"/>…<raDataModel id="245"/>
    <raDataRequestModel id="230" modelType="vehicle.location" />
    <raDataRequestModel id="231" modelType="mmi.language" />
  </models>
  <hmiStates>
    <hmiState id="10" text="Android Auto"> …6 buttons + 1 label… </hmiState>
    <terminalUI id="210" action="211" text="Auto">
      <properties><property id="26" value="2,0,8" /></properties>
      <components />
    </terminalUI>
  </hmiStates>
  <events>
    <actionEvent id="202" action="203" />    <!-- plugin -> "show page 210" -->
    <actionEvent id="206" action="3" />      <!-- plugin -> "back to page 10" -->
  </events>
</pluginApp>
```

Three mechanisms, and how the code uses each:

* **`hmiState` page 10** = the menu page with buttons/labels. Button presses arrive as `raAction`
  ids, wired in `create` (`AAPlugin.cpp:1551-1556`), and the ids live in one enum that must stay in
  sync with the XML (`:113-125`: `ACTION_CONNECT=181`, `ACTION_ZOOM=185`, `ACTION_DISCONNECT=187`,
  `ACTION_AUDIO=189`, `ACTION_LOGS=204`, `ACTION_AUTO=191`, `PAGE_MAIN=10`).
* **`terminalUI` page 210 with `action="211"`** = a *full-screen, component-less* page that exists
  only to own the input device. Keys arrive on `addHandlerWithMap(AA_KEYS=211, …)`
  (`:1558`) and focus changes on `addHandlerWithMap(AA_SCREEN=210, 1, …)` (`:1559`).
  `<property id="26" value="2,0,8"/>` is an opaque terminalUI property (unchanged from the working
  build); it is the only unexplained value in the XML.
* **`actionEvent`** = the plugin *pushing* a navigation: `triggerEvent(202)` opens page 210
  (`:1037`), `triggerEvent(206)` returns to page 10 (`:1040`).

Model ids: `182` status (kept, no label), `186` the "Screen: …" line, `240..245` the six button
labels (`:120-121`, `:1254`, `:1261`).

### 2.4 Text: `updateModel` and the UTF-16 trick

`updateModel(unsigned, const char*)` widens each byte as **Latin-1**, so non-Latin text becomes `?`.
The plugin therefore widens UTF-8 itself and sends through
`updateModel(unsigned, const BasicString<unsigned short>&)`, obtaining the `BasicString<ushort>`
ctor/dtor with `dlsym` and treating the object as a single pointer in a 16-byte scratch
(`AAPlugin.cpp:178-220`; note `unsigned ws[4]` at `:210` — deliberately over-sized). If the symbols
are missing it falls back to the `char*` call (`:216-219`). All UI strings are run through `tr()`
(`aap_i18n.h`, `:179-184`), and the language is taken from the `mmi.language` RHMI model
(`:1362-1388`) — this path needs **no** HmiMain addresses, so it works on every profile.

### 2.5 Threading rule (this is the one that hangs the HMI)

All native HMI/framework services are per-thread. Every native step is queued to the **HMI ProcUnit
of the thread that ran `create`**, through the framework's factory executor — the same mechanism
`IBA` uses:

```cpp
AA/src/plugin/AAPlugin.cpp:853-896  (abridged)
static void* g_iba_pu = 0;  static int g_iba_marshal_ok = 0;
static const unsigned long kExecVptr = 0x0922d2b8UL, kExecLoop = 0x08d5fce4UL;
typedef void* (*IbaCurrentPU)();
void* pu = ((IbaCurrentPU)iba_a(0x08d5c528UL))();          // current ProcUnit
unsigned long* ex = *(unsigned long**)iba_off(pu, 0x3c8);
if ((unsigned long)ex != iba_a(kExecVptr) || ex[5] != iba_a(kExecLoop)) return;   // layout check
...
int id = ((Add)iba_a(0x08d5f9a4UL))(iba_off(g_iba_pu, 0x3c8), (void*)g_iba_epoch,
                                    (void*)&iba_cb, 0, (void*)g_iba_run);
```

The runnable is a hand-built object: 16 words of payload + a 12-word vtable filled with a no-op
(`:886-889`, `:862`). The callback re-verifies thread identity and ProcUnit identity before doing
anything (`:874-882`); failure aborts the whole flow with "CIC thread not verified". UI updates from
worker threads are serialised by `UiGuard`, which locks only when not on the HMI thread
(`:172-177`).

`PluginApp::post()` from the AA session thread **hung the HMI** and is not used
(`AA/docs/HALLAZGOS.md:107-108`). This is the single most important non-obvious rule in the whole
blueprint.

### 2.6 Call sequence (end to end, with lines)

```
boot
 └─ HmiMain: read Plugins/AAP/AAPlugin.manifest            (manifest:1-18)
    └─ dlopen AAPlugin.so; resolve pluginAppInfo          (AAPlugin.cpp:1591-1598)
       └─ aap_create(dispatcher, name, deps, params)       (:1545)
          ├─ new bmw::PluginApp(...)                        (:1548)
          ├─ addHandler ×6                                  (:1551-1556)
          ├─ addHandlerWithMap(211 / 210,1 / 10,1 / 11,1)    (:1557-1561)
          ├─ location_init(): dlsym data-update API; register models 230/231 (:1389-1413)
          ├─ u16_init(): dlsym BasicString<ushort>           (:196-202)
          └─ iba_capture_pu(): cache HMI ProcUnit            (:866-873, :1568)

user: Multimedia → page 10 → "Connect"
 └─ onConnect                                            (:1203)
    ├─ status_line(): updateModel 240..245, 186           (:1250-1262)
    ├─ location_activate(230), keys_install(), ptt_install (:1208-1209)
    ├─ dlopen /mnt/hbdebug/aap/libcicaa.so; dlsym 9 fns   (:1223-1236)
    ├─ cicaa_start() → worker thread                      (:1239)
    └─ spawn(aa_poll_thread)                              (:1242)

aa_poll_thread (1 Hz)                                    (:1175-1200)
 ├─ status_show(): updateModel 186                       (:1166-1174)
 ├─ dsp_patch_ensure(): dspload linked/on                (:1131-1146)
 └─ live_video_ready() reads /cicaa_live[7] (cfg_len>0)  (:1153-1165)
    └─ auto_request(1) → auto_worker → iba_queue() → HMI thread → iba_do()
                                                          (:1096-1114, :1070-1094, :776-846)
       step order enforced by IbaState::next():
         AUDIO → (FILE, DVD mode skipped) → CONNECT → START → SHOW → [RELEASE] → PLAYING
                                                          (iba_state.h:44-72)
       on success: triggerEvent(202) → page 210            (:1037)

page 210 focused; iDrive key → onKeys → key_sample()      (:293-329)
                                                 └─ cicaa_input(CICAA_IN_KEY|REL, …)
```

---

## 3. Internal HmiMain addresses

> **⚠ CORRECTED 2026-12-15 — NONE of the addresses in this section resolve on our unit.**
> `HmiMain` was carved from `fs0p2.img` (offset `0x02989000`, extent `0x12b23a0` =
> 19,604,384 B; DT_NEEDED matches this document 10/10 in the same order, so it is
> the same lineage of binary). Against that carve:
> - `0x08ce48e0` ("`SetSource`") lands **0x54 bytes before** the real function
>   entry at `0x08ce4934`;
> - `0x09227ab4` ("`CStartVideo` vtable") is not a vtable — the real one is at
>   `0x09228288`;
> - several others land in data or on epilogues.
>
> **This is not a small offset error you can adjust for — it means this unit's
> HmiMain is a different build from `9283417A`, and the plugin's `kIbaProfiles`
> fingerprint table would have to contain a profile for *our* build or every one
> of these calls crashes.** Since we are not taking the plugin path this is a
> footnote, but it is strong evidence for *why* that path is fragile: the whole
> mechanism depends on a per-build address table.
>
> Verified detail, structural evidence and the working method (full JMPREL/PLT
> reconstruction over 396 imports, 38,255 resolved call sites) are in
> `HMIMAIN-VIDEO-PATH.md`. Treat the table below as **historical reference for
> the reference build only**, never as addresses to call.

All addresses below are written for the **base build `9283417A`**; every call goes through
`iba_a()` which applies the active profile's translation (`AAPlugin.cpp:340-344`). Groups follow the
five purpose buckets requested.

### 3.1 Video source/sink (the DVD player's native path: source 8 → sink 1)

| Address | Role | Called at |
|---|---|---|
| `0x08ce0fc4` | factory `CPxyVideoConnectionMaster` (id 1) | `:445` |
| `0x08ce328c` | factory `CPxyVideoSink` (id 1) | `:446` |
| `0x08b64d18` | factory `CPxyAuxiliaryInput` (id 38) | `:444` |
| `0x08d1ae64` | universal "object still valid" predicate | `:487,495,506,624` |
| `0x08ce4890` | `GetSource(sink+0xc80, int*)` | `:488,626,647` |
| `0x08ce48e0` | `SetSource(sink+0xc80, int, uchar)` | `:644,841` |
| `0x08ce111c` | `BuildVideoConnection(vcm+0x6c8, handle, src, sink)` | `:836` |
| `0x08ce135c` | `RemoveVideoConnection(vcm+0x760, handle, src, sink)` | `:837` |
| `0x08ce160c` | connection table query `(vcm+0x7f8, 1, int*)` | `:497,626` |
| `0x08ce40e4` | `StartVideo(sink+0xa48, handle)` | `:842` |
| `0x08ce42c0` | `StopVideo(sink+0xae0, handle)` | `:843` |
| `0x09227ab4` | vtable `CPxyVideoSink::CStartVideo` (layout check) | `:449`, `iba_firmware.h:49` |
| `0x092276c0` | vtable `CPxyVideoConnectionMaster::CBuildVideoConnection` | `:449` |
| `0x0922767c` | vtable `…::CRemoveVideoConnection` | `:450` |
| `0x09207650` | vtable `CPxyAuxiliaryInput::CSelectVideoFile` | `:451`, `iba_firmware.h:48` |
| `0x0920cbbc` | vtable `CPxyConnectionMaster::CBuildHighSyncConnection` | `:448` |

Object layout is *checked, not assumed*: every factory result's vtable slot at `+0x6c8`/`+0x760`/`+0x7f8`
is compared against the expected vtable address (`:448-452`), and the adapter refuses with
"Unexpected service layout" otherwise. Same for the sink (`+0xa48`) and aux input (`+0x1de4`).

### 3.2 Layer manager / compositor

| Address | Role | Called at |
|---|---|---|
| `0x08ae34e4` | factory that yields the layer toolkit / `Draw()` object | `:796` |
| `0x08aec82c` | `vt[20]` = layer-manager getter (`kIbaLayerManagerGetter`) | `:799`, `iba_firmware.h:50` |
| `0x08af0210` | `vt[14]` = `SetAlpha(manager, layerIndex, uchar)` | `:718,739,771,810,824` |
| `0x08af0278` | `vt[15]` = `GetAlpha(manager, layerIndex, uchar*)` | `:718,721,803,805` |
| `0x08add9d4` | `LayerToolkit::Enable(int)` — "show layer 26, as the factory USB player does" | `:389,811,821` |
| `0x091fda28` | static flag: "video layer already owned by another client" | `:791` |
| `libproject_qnxapp_collect_srvlayermanager_client.so` → `lmgrShowDisplayables` | re-assert which CIDs are composed (`{28}` / `{256}`) | `:692-698,726,731,742` |

Layer model used: **CID 28 = video**, **CID 256 = the HMI menu**; the plugin raises layer **26** (the
logical layer whose alpha it controls) and drops CID 256's alpha to 0 so the HMI composes only video
(`AAPlugin.cpp:684-744`). The menu layer is found by *scanning* the manager's 28-entry table for
`cid == 256` and calling the object's `vt[17]` (its CID getter) — `:699-712`. Two-level fallback: if
the alpha path fails, `lmgrShowDisplayables({28})` is re-asserted every 500 ms (`:727-732`).

### 3.3 Audio connection (`CPxyConnectionMaster`)

| Address | Role | Called at |
|---|---|---|
| `0x08b9d1b0` | factory connection master (id 0) | `:443` |
| `0x08b9d308` | `BuildConnection(cm+0x6c8, handle, connectionId)` | `:834` (`0xC4`), `:927` (`0x31`), `:933` (`0xC4` again) |
| `0x08b9d460` | `RemoveConnection(cm+0x760, handle, connectionId)` | `:835`, `:930` |

Connection ids: **`0xC4`** = "audio IBA" (DM642 audio out to the speakers), **`0x31`** = the BMW voice
control connection (car mic + prompt output); `0x31` displaces `0xC4`, and `0xC4` does **not** come
back by itself — the plugin re-requests it (`:929-936`, `AA/docs/HALLAZGOS.md:96-106`).

### 3.4 Input / iDrive

| Address | Role | Called at |
|---|---|---|
| `0x08d6ebbc` | "role" function → connection handle base `(role&0xffff)<<4 | 0xf000`, + counter nibble | `:478-482` |
| `0x08201c58` | `CDelegateTarget` constructor (4-word vptr + 16-byte list) | `:442` |
| `0x08d6ed6c` | `CDelegateTarget` destructor | `:1583` |
| `0x082c2148` | `AddListener(proxy+off, target, cb, 0)` | `:429-433,454-474` |
| `0x082c2268` | `AddPropertyListener(…)` (same shape) | `:429-433,460-466` |
| `0x08ba0bb0` / `0x08ba0b60` | `CPxyControlElementsMFL::CSearchSwitch1` handler / getter (steering wheel) | `:1448-1451,1530-1535` |
| `0x08b935dc` / `0x08b9358c` | `CPxyCECenterStack::CPushButtonSkip` handler / getter (panel) | `:1448-1451` |
| `CPTTButton1` handler | resolved from the vtable *symbol* + slot 8 at run time, and its callees derived from `bsrf` offsets | `:1488-1522` |

The key-proxy hooks are **data-only patches**: one aligned word in `HmiMain`'s writable data
(`vtable[8]`, i.e. symbol + 32 bytes), guarded by `*slot == orig` and a 3-word getter signature
(`kKeyGetterSig = {0x2f962f86, 0x2fe62fc6, 0xc70e4f22}`, `:1441`, `:1534`). No code is patched and
the original handler is always called first (`:1466`). Restoration happens in `aap_destroy`
(`:1540-1543`).

The PTT hook goes further and **derives its callee addresses from the handler's own code**
(`call_target(fn, bsrf_off, lit_off)` = `fn + bsrf + 4 + *(u32*)(fn + lit_off)`, `:1491-1493`),
validated with FNV-1a over the function's first `0x9c` bytes and over each callee's first 16 bytes
(`:1512-1519`). This is the only address-independent technique in the repo and the one most worth
copying: it survives a rebuild of the same function shape.

The **iDrive key contract** is empirical but stable (`:256-290`):

```
field11 low16  = key id,  field11 high16 = detents (rotary)
field12 != 0   = "down"
CIC keys: 8 push, 9 north, 10 south, 11 west, 12 east, 13/14 rotary, 2 back
```

`Variant` types seen: `16` (rotary, value at container+4) and `19` (key, value at `container[1]`);
`const getAssocAt` returns a node and the `Variant` lives at node+12 (`:296-309`). Mapping to Android
keycodes is 2→4 (BACK), 8→23 (DPAD_CENTER), 9..12→19..22, rotary→`REL 65536` (`:262-263`, `:287-289`).

### 3.5 Geometry

| Address | Role | Called at |
|---|---|---|
| `0x08938a00` | geometry-definitions factory `()` | `:606` |
| `0x08938b60` | `GetNativeGeometry(defs, which /*1|2*/, 0, 0, short[4])` — the PAL fallback | `:608` |
| `0x08ce4408` | `SetInputRect(sink+0xb78, sx,sy,sw,sh)` | `:611,616,642` |
| `0x08ce464c` | `SetOutputRect(sink+0xbfc, dx,dy,dw,dh)` | `:612,617,642` |

Rectangles are read back directly from the sink at `+0xb78 + 124` and `+0xbfc + 124`
(`:508-513`, `:753-756`) to snapshot and restore them. The DVD service *resets* the rectangles to its
own PAL window several times right after `StartVideo`, so the plugin re-applies geometry on every
tick while the layer is up, and only fades the layer in after 4 stable ticks (max 12)
(`:745-774`).

### 3.6 Executor / marshalling

`0x08d5c528` (current ProcUnit), `0x08d5f9a4` (executor `Add(pu+0x3c8, epoch, cb, 0, runnable)`),
`0x0922d2b8` + `0x08d5fce4` (executor vtable + loop function used as layout checks) — §2.5.

### 3.7 The fingerprint mechanism: `kIbaProfiles`, `kXlat`, `kSigFix`, 47 fingerprints

**Data model** (`AA/src/plugin/iba_profiles.h:14-20`):

```c
struct IbaXlat    { unsigned long from, to; };              /* one address, one build */
struct IbaSigFix  { unsigned long from; unsigned char bytes[32]; };  /* replacement expectation */
struct IbaProfile { const char* name; const IbaXlat* xlat; unsigned nxlat;
                    const IbaSigFix* fix; unsigned nfix; };
```

**Selection** (`AAPlugin.cpp:352-365`): iterate `kIbaProfiles` in order; the *first* profile whose
anchors **and** marshal fingerprints all match wins:

```cpp
for (unsigned p = 0; p < IBA_N(kIbaProfiles); ++p) {
    ...
    for (i) bad = !iba_sig_ok(pr, kIbaAnchors[i].address, kIbaAnchors[i].bytes);
    for (i) bad = !iba_sig_ok(pr, kIbaMarshalSigs[i].address, kIbaMarshalSigs[i].bytes);
    if (!bad) { g_iba_profile = pr; put_file(AAP_HMI_PROFILE, pr->name); return pr; }
}
put_file(AAP_HMI_PROFILE, "UNKNOWN");   /* installer then copies the flash to the stick */
return 0;
```

`iba_sig_ok` translates the address through the profile, then compares **32 raw bytes**, unless the
profile carries a `SigFix` for that address — in which case *those* bytes are the expectation instead
(`:345-350`). `SigFix` exists because SH-4 literal pools contain absolute addresses: the same
function compiled at a different link address differs in a few words. See `kSigFixE60`
(`iba_profiles.h:84-87`) — only the two affected fingerprints get replacement bytes, everything else
is byte-identical.

**The 47 fingerprints** = 43 code anchors (`iba_firmware.h:4-46`, one per line) + 4
executor/marshalling anchors (`iba_marshal.h:4-7`). Each is a 32-byte prologue of a specific function; most are functions the
plugin calls, some are reached indirectly through a vtable and a few are pure corroboration. The
union of all addresses the plugin touches is 58 (`kXlatE60`, `iba_profiles.h:24-83`) plus the six
key-hook addresses resolved from vtable symbols.

**Known builds** (`iba_profiles.h:295-301`):

| Profile | `kXlat` entries | `SigFix` | Notes |
|---|---|---|---|
| `9283417A (E9x)` — **base, xlat empty** | — | — | addresses in source are these |
| `B1107-501-1121A (E60 LCI)` Rev 58135 | 58 | 2 | data shift −0x116c |
| `B1107-501-1123S (F30)` Rev 76617 | 58 | 2 | data shift +0x7dc; runs from `/mnt/hbuser` |
| `B1103-500-1048A (E9x LCI, C16A)` Rev 50823 | 58 | 3 | **not a shift**: code moved in blocks −0x6d64…−0x295d8; one function (`0x08d6ebbc`) has different code, so its bytes live in `SigFix` |
| `B1107-501-1123B (F10)` | 58 | 2 | |

**On mismatch** (`AAPlugin.cpp:417-439`): the plugin *does not touch anything*.
`iba_signatures()` reports the first differing anchor (`SIGNATURE_MISMATCH=0x…`), `iba_check()`
displays "Different HmiMain: not compatible", and `hmi_profile.txt` gets `UNKNOWN`
(which the installer reads back and copies the raw flash to the stick so a profile can be generated,
`AA/installer/copie_scr.plain.sh:143-152`). **Crucially, this failure is graceful**: the AA protocol
half (USB/TLS/session) still runs, the UI page still works, only the video route and the key proxies
are disabled. `keys_install()` degrades per-hook (`:1523-1538`).

`iba_a()` returns the address *unchanged* while no profile is selected (`:340-344`) — which is
correct for the base build and a foot-gun everywhere else.

**Adding a build** is a tool-assisted procedure, not a manual one: `hmi_profile.py --extract` pulls
`HmiMain` out of a flash image (searching `0x00740000` first, then every `imagefs` header,
`hmi_profile.py:323-336`), then the tool masks literal-pool words, searches all 47 fingerprints,
resolves duplicates by neighbour shift (`by_shift`) and then by ordering (`by_order`), computes the
data shift from relocated literal words, and verifies every vtable by its **C++ type name** read out
of `typeinfo` (`vtable_class`, `:288-294`; `:239-301`). Anything ambiguous must be `--pin`ed by hand
and the profile is refused if incomplete (`:456-457`).

---

## 4. Native transports it drives

### 4.1 `libdspipc` → TI DM642 video decoder (own writer process)

`cicaalive` is a **separate process**, not a thread: the DM642 must be fed from outside HmiMain,
so nothing is ever decoded inside the HMI (`AAPlugin.cpp:653-661`, `:662-683`).

Opening (`AA/src/cicaalive/cicaalive.c:228-243`):

```c
rc = dspipc_create("/dev/dspipc/dm642.0/", &d.h);
rc = dspipc_alloc(d.h, 0x840c, &d.mem);          /* 0x840c bytes of shared memory */
memset(d.mem.ptr, 0xff, 0x840c);
rc = dspipc_opencommandchannel_prio(d.h, 0x15, on_cmd, &d, &d.dbg, 10);   /* DSP -> host messages */
rc = dspipc_opencommandchannel_prio(d.h, 0x14, on_cmd, &d, &d.cmd, 10);   /* host -> DSP commands  */
rc = dspipc_openstreamchannel_prio(d.h, 0x20, on_strm, on_buf, &d, &d.strm, 10);  /* media + buffer back */
send_cmd("SetDbgLvl", 0x82, lvl, 4);
send_cmd("GetBinInfo", 0x80, 0, 0);
```

The symbol set used is exactly the 10 functions in `AA/tools/libdspipc_symbols.json:1-12`
(`create/destroy/alloc/free/open{command,stream}channel_prio/senddata/sendmessage/drain/closechannel`).

**DM642 packet format** (all from `cicaalive.c`, matching BMW's own `writer_dm642.so`, `:7-10`):

| Field | Value | Ref |
|---|---|---|
| packet | **0x8400 bytes**, magic `"MPEG"` at +0, payload capped at `DATA_MAX 0x7ff8` | `:45-47, 275-282` |
| data length | `u32` at `+4` | `:288` |
| entry capacity | `ENT_MAX = 123` written at `+0x800c` | `:46, 289` |
| entry count | `u32` at `+0x8010` | `:290` |
| record counter (`mra`) | `u32` at `+0x8014`, incremented per packet | `:291` |
| entries | 8-byte `{value, tag}` pairs from `+0x8024`, `tag = 0x80000000 | type<<24 | sub` | `:308-315` |
| descriptor passed to `senddata` | `{n=2, flags=1, r[0]={0x8000, off 0, memid}, r[1]={0x400, off 0x8000, memid}}` | `:285-297` |
| flow control | **one packet in flight**: wait for the buffer-return callback, 10 s timeout | `:296-307` |
| commands | 128-byte block, `ff ff ad`, id at +6, len at +10, checksum = sum of 32-bit words | `:212-225` |
| command ids | `0x82` SetDbgLvl, `0x80` GetBinInfo, `0xa2/a3/a4` MuteRamp{Up,Down,Trigger}, `0xe1` Start, `0xed` SetPlaySpeed(100), `0xe8` Resume, `0xe2` Stop | `:240-258` |
| video stream header | `prop(121,3,0)`, `prop(121,0x20,0x80000002)`, `prop(121,0x21,'AVC1')`, `prop(121,0x24,0x1f)`, `prop(30,0,2)`, then a **92-byte template blob** and the `avcC` | `:366-385` |
| video frame | `prop(14,0,pts_us)` (PTS), then NAL data with 4-byte length prefixes | `live.inc:281-285` |
| audio format | `prop(121,4,0)`, `prop(121,0x20,0x80000004)`, `prop(121,0x21,'M4AC')`, `prop(121,0x22,2)`, `prop(121,0x23,48000)`, `prop(30,0,1)`, 5-byte ASC; frames `prop(15,0,pts)` | `live.inc:78-79, 165-167` |
| clock trick | DSP starts its A/V clock only on `"Audio Pipe ES buffer is Full"` → silent AAC prefill | `cicaalive.c:109-112`, `live.inc:290` |
| 1 MiB ring fix | filler NAL (type 12) whenever a frame ends within 96 KB of the DSP's 1 MiB ES ring wrap | `cicaalive.c:329-364` |

DSP image patching is a **RAM-only** redirect, never a flash write: `pathmgr_symlink(patched →
/mnt/EFS_RO/DSP/DM642/dvd_dm642.bin)` then `devctl(/dev/dspipc/dm642.0/ctrl, 0x8004050c)`
(`AA/src/dspload/dspload.c:44-46, 56-65, 161-169`). Three `mvk`/`stw` word patches, each verified
against the original bytes (`:49-53`, `:114-143`).

> **CORRECTED 2026-12-16 — the patches do NOT enable H.264.** This document previously implied
> the DSP image had to be patched to *accept* AVC1. That was wrong: the stock image already contains
> the H.264 decoder (`IS_H264_MP_Dec_C64x`, `BufAPI(H264)`, `vddSelectDecoder`) and selects it by
> fourcc at run time. The three patches are a **720→800 px resolution ceiling** (two words) and a
> **late-frame-drop removal** (one word). Consequence: **`dspload` and the DSP reset are not
> required** for a stream ≤720 px wide. The site-by-site evidence is in `DSP-PATCH-ANALYSIS.md`;
> treat the paragraph above as describing what the plugin does, not what is necessary.

### 4.2 Audio

* AA audio arrives as AAC access units over USB and goes to the DSP as `M4AC` (above).
* **Audio routing** is an HMI-level request, not a device: connection `0xC4` for the DM642 audio
  (and `0x31` for the voice path) — §3.3.
* **Car microphone**: io-audio capture device **0**, name `FACBMIC`, 4 voices, voice index 1
  (0-based; "voice 2" in BMW's config) — `AA/src/libcicaa/aa_mic.h:44-46`, opened via
  `snd_pcm_open(card 0, dev 0, capture)` with 16 kHz mono S16LE (`aa_mic.h:65-84`, `:117-118`).
* **AA voice output**: io-audio playback device **1**, `FABSDS` (BMW prompt output), 16 kHz mono,
  1024-byte fragments, 0.35 s prebuffer (`aa_mic.h:47-49, 68-79`).
* Both only carry signal while connection `0x31` is active, and BMW's own speech service grabs the
  device if it gets there first — hence `cicaa_mic_hold(1)` while the picture is up
  (`AAPlugin.cpp:898-909`, `:974-991`).

### 4.3 Shared-memory rings (the HmiMain ↔ helper boundary)

| Ring | Owner | Layout | Ref |
|---|---|---|---|
| `/cicaa_live` | libcicaa (in HmiMain) → cicaalive | `ring_hdr` = `magic 'LIV1', size, wpos, rpos, reader_pid, want_idr, cfg_gen, cfg_len, frames_in, frames_drop, w, h, cfg[512]` + **2 MiB** data; record = `{kind,len,idr,pad,pts_us}` + bytes | `AA/src/libcicaa/aa_ring.h:8-25` |
| `/cicaa_audio` | libcicaa → cicaalive | `magic 'AUD1', chsize, wpos[3], active[3], gen[3], reader_pid, codec0` + **3 × 256 KiB** rings (0 = media ch4 48 kHz stereo, 1 = speech ch5, 2 = system ch6, all S16LE) | `AA/src/libcicaa/aa_aring.h:5-25` |
| `/dev/shmem/aap.stop` | plugin → cicaalive | existence = stop | `AA/src/common/aap_paths.h:26` |
| `/dev/shmem/aap.seed` | entropy chaining (no `/dev/random` on this unit) | opaque seed file | `aap_paths.h:27`, `AA/src/libcicaa/cic_entropy.h` |

The plugin itself only *reads* the live ring header, via `shm_open("/cicaa_live")` + `mmap(4096)`
and checks `magic == 0x4c495631` and `cfg_len > 0` (`AAPlugin.cpp:1153-1165`) — a clean way to ask
"does the helper have a decodable stream yet?".

### 4.4 USB AOA via `io-usb`

`AA/src/libcicaa/aa_usb_qnx.c` is a **complete AOA host implementation** using the QNX USB DDK
client API (`libusbdi.so.2`, linked with `-lusbdi`, `build.py:140`). There is no `/dev` node: it
attaches as a *client driver* to `io-usb`.

```
usbd_connect(cp{ident=WILDCARD, funcs={ins,rem}})                    (:248-263)
  ├─ find_inst(0): non-Apple, class 06/ff/00/ef, iface 0            (:106-109)
  ├─ aoa_switch(): GET_PROTOCOL(51) → SEND_STRING(52)×6 → START(53)  (:115-141)
  │     strings: "Android","Android Auto","Android Auto","2.0.1",
  │              "https://www.android.com/auto/","HU-CIC0000001"      (:117-118)
  └─ open_accessory(): attach 18d1:2d00|2d01, open first bulk IN/OUT  (:143-164)
       t_send/t_recv with one IN URB kept outstanding across timeouts   (:201-246)
```

Two quirks worth carrying to any USB app: `usbd_io()` is **asynchronous** here (OUT returns
`rc=0` with status 0 = "in progress"), so completion is signalled via callback + condvar
(`:166-199`); and a phone already in accessory mode needs a fresh `AOA START` plus ~8 s before it
will talk again (`:270-280`).

Note: `io-usb` is a *resource manager* (`devu-ehci.so`/`devu-ohci.so` are in `/lib/dll`), so the
"node" is the `usbd_*` connection, not a path. The CIC's own USB mass-storage autorun path is
unrelated (that is the `copie_scr.sh` mechanism, §6).

### 4.5 `/dev`, IPC and file inventory

| Node / path | Used by | Purpose | Ref |
|---|---|---|---|
| `/dev/dspipc/dm642.0/` | cicaalive | dspipc client endpoint | `cicaalive.c:231` |
| `/dev/dspipc/dm642.0/ctrl` | dspload | `devctl(…, 0x8004050c)` DSP reboot | `dspload.c:45-46` |
| `/dev/shmem/aap.stop`, `aap.seed` | plugin, cicaalive | control + entropy | `aap_paths.h:26-27` |
| `/dev/snd` (card 0 dev 0 capture / dev 1 playback) | libcicaa | `FACBMIC` / `FABSDS` | `aa_mic.h:65-68` |
| `/mnt/EFS_RO/DSP/DM642/dvd_dm642.bin` | dspload | source DSP image (2,363,004 B) | `dspload.c:44,47` |
| `/mnt/hbdebug/aap/*` | all | binaries, cert, settings, logs | `aap_paths.h:8-24` |
| `/mnt/EFS_RO/Hmi/data/ro/Plugins/AAP/*` | HmiMain | plugin | manifest |
| `shm /cicaa_live`, `/cicaa_audio` | libcicaa + cicaalive | media rings | §4.3 |

**Not touched anywhere in this repo:** `/dev/ipc/ioc/*` (the IOC gateway), `/dev/mlb/*` (MOST),
`/dev/eeprom/*`, `/dev/fs*`, `en6`, HSFZ/6801, `qconn`. See §7/§9.

---

## 5. Build and link model

`AA/tools/build.py` produces **five** artifacts (`:221-240`):

| Artifact | Source | Compiler | Notes |
|---|---|---|---|
| `libcicaa.so` | mbed TLS 3.6.7 `library/*.c` (minus `net_sockets.c`, `timing.c`) + `AA/src/libcicaa/{aa_core,aa_usb_qnx,cicaa,aa_video,aa_video_native}.c` | `ntosh-gcc-3.3.5` | `-m4 -ml -std=c99 -D_QNX_SOURCE -fPIC -Os -DMBEDTLS_CONFIG_FILE=<cicaa_config.h>`, linked `-lusbdi -lasound -lc`, `-Wl,-z,defs` (`:120-142`) |
| `cicaalive` | `AA/src/cicaalive/cicaalive.c` (+`live.inc`) | same | linked against a **stub** `libdspipc.so` (`:145-157`) |
| `dspload` | `AA/src/dspload/dspload.c` | same | no stub, plain libc (`:160-167`) |
| `aapsplash` | `AA/src/aapsplash/aapsplash.c` | same | stubs for `libgf.so.1` and `libproject_qnxapp_collect_srvlayermanager_client.so` (`:170-187`) |
| `AAPlugin.so` | `AA/src/plugin/AAPlugin.cpp` | `ntosh-g++-3.3.5` | `-fno-exceptions -fno-rtti -fcheck-new -Os -fPIC`; linked against stubs + **real** `libc.so.2` + `libgcc.a` (`:201-218`) |

### 5.1 `stub_lib()` — link-only shared objects

```python
AA/tools/build.py:78-85
def stub_lib(t, out, soname, names):
    """Link-only shared object exporting `names` (real library is on the car)."""
    asm.write_text('.text\n.align 2\n' + ''.join(
        f'.global {n}\n.type {n},@function\n{n}:\n .long 0\n' for n in sorted(names)))
    t.run('ntosh-as', ['-little', '-o', out/(soname+'.o'), asm])
    t.run('ntosh-ld', ['-EL','-shared','-soname',soname,'-o',out/soname, out/(soname+'.o')])
```

Each exported symbol is a 4-byte placeholder (`nop`-and-fall-through, effectively) — the stubs are
**never installed and never executed**. They exist purely so the linker can resolve names and so the
resulting `.so` carries the right `DT_NEEDED` entries. Because the stub declares
`-soname libAppFramework.A.so`, the plugin's `DT_NEEDED` is exactly the filename the car's loader
will find on `LD_LIBRARY_PATH` (`/lib/dll`, `FINDINGS.md:92`). The real libs have **no SONAME**
(`CIC-DUMP-FORENSIC-REVIEW.md:96`), so filename == soname is the only thing that works.

**Why stubs instead of the real libraries** (`AA/README.md:150-152`): the car's `.so`s are not
redistributable *and not needed* — plus, structurally, this build is done on **Windows with
Momentics 6.3 SH** (`build.py:42-46`) where the target libs may not even be present. The three
symbol lists are pinned to SHA-256 of the exact car libraries (`link_providers.json:5,20,39,47`), so
a different library is a build-visible fact, not a silent mismatch.

Two symbols groups are special-cased: `libc.so.2` is linked **real** (from
`$QNX_TARGET/shle/lib/libc.so.2`, `build.py:211-215`) because it is the ABI the plugin's own libc
declarations target, and `libecpp-ne.so.4` is stubbed for `operator new` only
(`link_providers.json:36-43`) — note the unit also has `libecpp-ne.so.3`; `.4` is what HmiMain-linked
code wants (`CIC-DUMP-FORENSIC-REVIEW.md:262`).

### 5.2 mbedTLS wiring

* Version pinned to 3.6.7, a git submodule (`AA/README.md:99-122`), config replaced wholesale by
  `AA/src/libcicaa/cicaa_config.h` via `-DMBEDTLS_CONFIG_FILE` (`build.py:126`).
* One local patch is applied **to a copy** in `out/build/patched/`, never to the submodule:
  `patches/mbedtls-3.6.7-x509-utc-offset.patch` (UTCTime with timezone in head-unit certs), applied
  by a minimal in-house unified-diff applier that refuses on a wrong context
  (`build.py:88-117`).
* Entropy: the unit has **no `/dev/random`**, so `cicaa_entropy()` falls back to timer-jitter
  chaining seeded from `/dev/shmem/aap.seed` (`AA/src/libcicaa/cicaa.c:58-73`,
  `cic_entropy.h`).
* The TLS identity is the head-unit certificate loaded from `/mnt/hbdebug/aap/hu.crt` +
  `hu.key` (`cicaa.c:107-116`). **The repo's `certs/` directory ships such a pair — it is material
  this blueprint does not touch.** Note `build.py:255-262` copies `certs/*.crt|key` to
  `AAHU.CRT`/`AAHU.KEY` on the stick if present, and `:280-281` warns that the resulting zip
  contains a private key. Anything you build for a different purpose should not depend on that
  identity at all.

### 5.3 Toolchain facts a new project must inherit

* `ntosh-gcc/g++/as/ld/strip 3.3.5 (qnx-nto)`, `-m4 -ml`, target `shle`, **`libc.so.2`** (QNX 6.3.2,
  *not* `.so.3`) — `AA/README.md:124-133`, `FINDINGS.md:129-133`.
* No C++ headers for the target: the framework classes are **hand-declared** with the exact
  `bmw`-namespace mangling (`AAPlugin.cpp:29-67`) and validated by `static_assert`-style typedefs
  (`:109-111`, `:1597`).
* No RPATH anywhere: resolution is `LD_LIBRARY_PATH` only (`FINDINGS.md:92`).
* The toolchain itself is the real gate — QNX Momentics 6.3 SH SDP, under your own licence
  (`AA/README.md:124-131`). Every source file in this repo is ordinary C/C++ and compiles anywhere;
  only the *output* needs the SDP.

---

## 6. Deploy / install

### 6.1 The mechanism: encoded `copie_scr.sh` on a FAT32 stick, run as root at boot

* The unit runs `/fs/usb0/copie_scr.sh` as root **when the stick is inserted after it has fully
  started** (`AA/installer/copie_scr.plain.sh:1-5`; `FINDINGS.md:164` — the glovebox port triggers,
  the armrest port does not). `hbautorun.sh`/`run.sh`/`autorun.sh` do not fire.
* The script is BMW-EncDecSH **XOR-encoded**; `AA/tools/encdec_sh.py:9-26` is a byte-compatible
  reimplementation (seed `0x001BE3AC`, discard first PRNG output, symmetric — encode == decode, no
  authentication).
* `build.py:252-254` reads `installer/copie_scr.plain.sh`, substitutes `@VERSION@`, normalises CRLF,
  and writes the encoded `out/usb/copie_scr.sh`.

### 6.2 What is copied where

| Destination | Files | Mode | Notes |
|---|---|---|---|
| `/mnt/hbdebug/aap/` (HDD, writable) | `libcicaa.so`, `cicaalive`, `dspload`, `hu.crt`, `hu.key`, `dvd_dm642_aa.bin` | 644 / 755 / 600 / 600 / 644 | `copie_scr.plain.sh:70-82`, `:140` |
| `/mnt/EFS_RO/Hmi/data/ro/Plugins/AAP/` (flash) | `AAPlugin.so`, `.xml`, `.manifest` | **555** | `:154-191` |
| `/mnt/hbuser/*/ro/Plugins/AAP/` (alt HmiMain, if present) | `AAPlugin.xml`, `.manifest` | 644 | `:192-201` |
| stick → `AALOGS/`, `AALEGACY/`, `AADUMP/`, `AAINSTALL.TXT` | logs, removed legacy plugin, unknown DSP image, report | — | `:43-52`, `:112-133`, `:161-165` |

Installation is **idempotent and diff-based**: every file goes through `inst()` which byte-compares,
copies to `*.new`, verifies, `chmod`s, `mv -f`, and re-verifies (`:59-68`), using a helper
`dspload verify` (`dspload.c:93-109`, `:158`). Only if something differs is `CHANGED=1`.

The DSP image is **generated on the car** from its own flash copy — `dspload patch` refuses if the
words do not match the expected three (`dspload.c:120-133`); on refusal the installer dumps
`/mnt/EFS_RO/DSP/DM642/dvd_dm642.bin` to the stick so support can be added (`:134-141`). No BMW
firmware is redistributed.

### 6.3 Privileges: the only place the flash is remounted

```sh
AA/installer/copie_scr.plain.sh:167
mount -uw /mnt/EFS_RO || mount -u -w /dev/fs0p3 /mnt/EFS_RO || { echo REMOUNT_RW_FAIL_NO_CHANGE; flush; exit 85; }
...
AA/installer/copie_scr.plain.sh:186
flush; mount -ur /mnt/EFS_RO || mount -u -r /dev/fs0p3 /mnt/EFS_RO; flush
```

That is the whole privilege story: **root** (the script runs as root) + a temporary `rw` remount of
`fs0p3`. Nothing else on the unit is remounted, and the HDD folder is always writable. Note the
installer also refuses to leave the flash rw if any copy fails (`:183-187`).

### 6.4 Restart / uninstall

* Restart **only if something changed** (`:204-213`), via `dspload sysreboot` (`sync; sleep 3;
  sync; sysmgr_reboot()`, `dspload.c:175-178`). This is why a repeated install cannot loop.
* Uninstall = `AA/installer/uninstall_scr.plain.sh`, gated on the stick containing an `AAPUNINST`
  folder (`:15,20`): saves logs, `mount -uw /mnt/EFS_RO`, `rm -rf` the plugin dir, `mount -ur`,
  removes `/mnt/hbdebug/aap` entirely, and reboots only if something was removed (`:42-75`).
* A wrong or unreadable profile is not fatal and does not require uninstall: the plugin degrades to
  "HmiMain distinto: no compatible" and still shows its page.

### 6.5 There is a second, quieter install path already on the unit

`/etc/starter.cfg` runs `if-test -f /mnt/HBpersistence/START_QCONN /bin/qconn` (`FINDINGS.md:102`):
dropping an empty `START_QCONN` file into `/mnt/HBpersistence` and rebooting starts QNX `qconn` as
root (remote spawn/debug). That is the least invasive way to iterate on a binary *before* packaging
a USB installer, and it needs no flash write at all. The AA repo does not use it — it ships the
USB route — but for your own project it is the better inner loop.

---

## 7. Vehicle data: what it does and does not touch

### 7.1 It **reads** exactly two RHMI data models, and only on activation

```xml
AA/src/plugin/AAPlugin.xml:24-25
<raDataRequestModel id="230" modelType="vehicle.location" />
<raDataRequestModel id="231" modelType="mmi.language" />
```

```cpp
AA/src/plugin/AAPlugin.cpp:1389-1419  (abridged)
add = dlsym(self, "_ZN3bmw9PluginApp20addDataUpdateHandlerEjRKNS_8DelegateIbRKNS_6ParcelEvvvEE");
g_vd.activate = dlsym(self, "_ZN3bmw9PluginApp18activateDataUpdateEjb");
g_vd.read     = dlsym(self, "_ZNK3bmw6Parcel11readWStringERNS_11BasicStringItEE");
if (add && activate && read && ctor && dtor && c_str) { Handler h{app,&onLocation}; add(app, 230, h); }
...
location_activate(): g_vd.activate(app, DATA_LOCATION, true);   /* only on Connect */
```

* `vehicle.location` arrives as a **wide string `"lat,lon"`** in CIC units (2^32 = 360°), ~1 Hz,
  dead-reckoned (works underground), `"0,0"` right after boot means "ignore"
  (`AAPlugin.cpp:1313-1361`). It is forwarded to the phone as `CICAA_IN_LOCATION` (`:1359`).
* `mmi.language` arrives as `UInt32` (with a wide-string fallback) and only relabels the page
  (`:1362-1388`).
* `AA/docs/HALLAZGOS.md:10-18` lists the sibling models available from the same provider list —
  `vehicle.speed`, `vehicle.acceleration`, `vehicle.mileage_in_km`, `vehicle.tankrange`,
  `mmi.units` — i.e. **this is a general, documented, read-only vehicle-data API**, and the AA
  plugin only uses two of them.
* Everything in this path is `Parcel`-based, **read-only by construction**: there is no
  `setDataValue`/write counterpart anywhere in the repo.

### 7.2 It does **not** touch the vehicle network

Explicitly, from code:

| Layer | Status |
|---|---|
| **MOST / MLB** (`/dev/mlb/*`, `en6`, MoIP) | **never referenced.** No `devctl`, no socket to `en6`, no MOIP client anywhere in `AA/src`. `grep` for `most`/`mlb`/`moip` returns only doc text. |
| **IOC gateway** (`/dev/ipc/ioc/ch1..7`) | **never referenced.** No `ipc-test`, no `/dev/ipc` open in any source file. |
| **FBlock / FktID messaging** (`CPxy*` proxies, `Message::setMap`) | **never called.** Only `Map<unsigned,Variant>` *reading* (for iDrive keys) and `Delegate` wiring. |
| **`IPluginAppConnector`** | declared in the manifest (`MOST` id 0) and **never obtained or used** — no `pluginAppConnector` string in `AA/src` except the manifest |
| **CAN** | nothing; the CIC has no CAN controller at all (`CIC-VEHICLE-NETWORK-REVIEW.md:1268-1282`) |
| **Coding / EEPROM** (`/dev/eeprom/*`, `codingtool`) | never referenced |
| **HUD / cluster writes** | never referenced |
| Cluster buses, `en0/en1`, diagnostics (6801/HSFZ) | never referenced |

The only *car-adjacent* things it does are **HMI-local device/service requests**: audio connection
`0xC4`/`0x31` (§3.3), io-audio `FACBMIC`/`FABSDS` (§4.2), the video route source 8 → sink 1
(§3.1), and the layer manager (§3.2). Those are *within the head unit*, not on MOST/CAN. The
distinction matters: audio connection ids and layer CIDs are HMI-internal identifiers, not
FBlock ids.

### 7.3 It **writes** only to its own files

`/mnt/hbdebug/aap/` settings and logs, `/dev/shmem/aap.*`, `/tmp/*`, the RAM pathmgr link. The
plugin writes `hmi_profile.txt`, the mode files (`zoom.on`, `aaaudio.on`, …) and — with logging on —
`plugin.log`/`cicaa.log`/`cicaalive.log`. Docs state plainly that nothing is written anywhere unless
logging is switched on (`AA/src/plugin/AAPlugin.cpp:22-23`, `AA/README.md:50-53`).

### 7.4 Doc/code discrepancies worth knowing

* `AA/README.md:19` and `AA/docs/HALLAZGOS.md:84-88` say the microphone/voice path is **not
  implemented**. The current source **does** implement it: `AA/src/libcicaa/aa_mic.h` is included,
  `cicaa_mic_hold`/`cicaa_speech_want` are `dlsym`ed and polled (`AAPlugin.cpp:898-937`,
  `:974-991`), and connection `0x31` is requested. Treat `HALLAZGOS.md` §7 as *provenance of the
  technique* (first tested on C16A as a separate module), not as the current feature matrix.
* `AA/README.md:20` says full screen is impossible; the code now has a `MODE_FULL` 8:3 mode at
  720×270 scaled to 1280×480 (`AAPlugin.cpp:517-530`, `aap_paths.h:45-53`) — the limit moved to
  "widest the DSP outputs is 720 of 800".

---

## 8. Reusable vs. Android-Auto-specific

Legend: **V** = copy essentially verbatim · **A** = adapt (small, mechanical) · **—** = AA-only,
do not copy.

| File / mechanism | Verdict | Why / what to keep |
|---|---|---|
| `src/plugin/AAPlugin.manifest` | **A** | Structure is universal; change `<name>`, `<file>`, `<DescFile>`. Decide deliberately what `<pluginAppConnector>` id to claim. |
| `src/plugin/AAPlugin.xml` | **A** | The whole UI-as-XML pattern is reusable: `hmiState` + buttons + `raDataModel` labels + `terminalUI` + `events`. Replace the action/model id block together with the enum in C++. |
| `AAPlugin.cpp:29-111` (hand-written `bmw` declarations + libc + `Delegate`) | **V** | This *is* the ABI. Copy, extend with whatever extra `PluginApp` methods you need. |
| `:113-125` id enum, `:233-235` `add()`, `:203-220` `ui()`/UTF-16 | **V** | save for the ids themselves |
| `:1545-1599` `aap_create`/`aap_destroy`/`pluginAppInfo` | **A** | Skeleton to fill in; keep the `vtable[1]` deleting-destructor teardown. |
| `:172-177` `UiGuard`, `:221-225` `spawn` | **V** | thread-safe `updateModel` |
| `:293-329` key map extraction (`Map`/`Variant` types 16/19, fields 11/12) | **V** | the iDrive contract |
| `:256-290` keymap + rotary→REL | **A** | change the keycode mapping only |
| `:1421-1543` key/PTT proxy hooks | **A** | pattern is gold (data-only vtable patch, signature-checked, call-original-first, restore on destroy); the specific symbols/addresses are AA's purpose, not the mechanism |
| `:1488-1522` `call_target` + FNV-1a self-derivation | **V** | the only build-independent way to reach helper functions |
| `:1313-1419` `raDataRequestModel` read path | **V** | generic vehicle data reader; swap model ids |
| `:331-620`, `:684-851`, `iba_state.h`, `iba_firmware.h`, `iba_marshal.h`, `iba_profiles.h` | **A** | **the native video/layer route** — reusable *if your app owns the screen*; you must re-pin all addresses, and `iba_state.h:44-72`'s op ordering is specific to the DVD graph (AUDIO→CONNECT→START→SHOW). |
| `:853-896`, `:939-963` executor marshalling | **V** | mandatory for any native HmiMain call |
| `:993-1127` `auto_player.h` + auto runtime | **A** | generic "start/stop with ACK, timeout, single-owner" state machine; reuse it, retarget the backend. |
| `tools/build.py` (`stub_lib`, toolchain wiring, USB staging) | **V** | change the artifact list |
| `tools/link_providers.json`, `libdspipc_symbols.json` | **V/A** | regenerate symbol lists from the car libs you actually call |
| `tools/hmi_profile.py` | **V** | the build-profile generator, independent of AA |
| `tools/encdec_sh.py` | **V** | the USB installer encoder |
| `src/common/aap_paths.h` | **A** | good shape (one place for paths/modes); replace the AA geometry/constants |
| `installer/copie_scr.plain.sh`, `uninstall_scr.plain.sh` | **A** | diff-based `inst()`, verify, `mount -uw`/`-ur`, reboot-only-if-changed, `AALOGS` — all generic. Replace payload list. |
| `src/dspload/dspload.c` (`verify`, `sysreboot`) | **V** | the `patch`/`on` half is DM642/AA-specific; keep the general helper behaviour |
| `src/aapsplash/aapsplash.c` | **V/A** | **the best "own UI without a plugin" sample**: `lmgrComponentConnect`→`RegisterDisplayable`→`GetVfb`→`libgf` draw→`UpdateVfb`→`ShowDisplayables`, incl. the double-buffer bug workaround (`:211-238`). Generic. |
| `src/libcicaa/*` (AA protocol, TLS, AOA, rings) | **—** except `aa_usb_qnx.c` | The AA protocol/TLS/cert is AA-only. `aa_usb_qnx.c` is a generic **AOA/raw-USB host** and reusable for any USB device. |
| `src/cicaalive/*` | **—** | DM642 `'MPEG'`/`AVC1`/`M4AC` writer. Only reusable for "put video on the CIC screen via the DVD DSP". |
| `certs/*.CRT`, `certs/*.KEY` | **—** | forbidden material, and specific to AA's TLS identity |

---

## 9. Gap analysis for your goal

Your two goals are (a) *my app integrates into the CIC UI*, (b) *my app talks to the rest of the car
(cluster, HUD, vehicle signals)*.

### 9.1 Goal (a) — UI integration: **demonstrated, twice, in two different ways**

| Demonstrated? | Mechanism | Evidence |
|---|---|---|
| **Yes — as an HMI plugin** | Manifest + XML declare pages (`hmiState`, `terminalUI`), buttons (`raAction`), labels (`raDataModel`), and the plugin updates them and jumps between pages | §1, §2.1–2.4 |
| **Yes — as a standalone app owning a layer** | Register your own displayable with `layermanager`, draw with `libgf` into its VFBs, flip buffers, hand the screen back to CID 256 on exit | `AA/src/aapsplash/aapsplash.c:1-19, 196-256` |
| **Yes — taking over the video plane** | Source 8 → sink 1 + layer 26 + menu CID 256 alpha 0; iDrive via `terminalUI` 210 | §3.1–3.5 |

**Nothing extra is needed for (a)** beyond your own UI description and a decision about how much of
the private surface you want (the plugin route needs no addresses *at all* if you only use
XML pages + `updateModel` + `raAction`: IDs `181-191`, models `182/186/240-245`, and the XML event
mechanism are pure framework). This is the single most valuable and least fragile part of the repo.

### 9.2 Goal (b) — communicating with the car: **not demonstrated at all**

| Car-facing capability | Does the AA plugin do it? | Evidence |
|---|---|---|
| Read vehicle signals (speed, range, gear, PDC…) as *data models* | **partially** — 2 of ~6 known models, read-only | `AAPlugin.xml:24-25`, §7.1 |
| Consume MOST FBlock/FktID messages as a peer | **no** | no `most`/`fblock`/`mlb` symbol in `AA/src` at all |
| Emit to cluster (`KombiMiscFkts`, `KIList`) or HUD (`HUDInterface`) | **no** | never referenced |
| Participate in the `IPluginAppConnector` its manifest declares | **no** — declared `MOST` id 0, never obtained | `AAPlugin.manifest:9-13`; no other reference in `AA/src` |
| Talk to the IOC gateway (`/dev/ipc/ioc/ch*`) | **no** | never referenced |
| Write anything vehicle-side (coding, EEPROM, seat heating, lights) | **no** | never referenced |
| Just *observe* MOST traffic | **no** — but the unit ships `MOIPSPY` for exactly that | `CIC-VEHICLE-NETWORK-REVIEW.md:1290-1298` |

So: **the AA plugin demonstrates a plugin that lives entirely inside the HMI, not a plugin that is a
vehicle-network peer.** For (b) you must build a layer that this repo does not contain. The specific
additional work, in order of cost:

**Gap B1 — become an FBlock client (the "proper" route).**
`HmiMain` links `_ZTVN3bmw19IPluginAppConnectorE` (@`0x9236d28`) and implements
`CLocalPluginAppConnector` (`_ZTV24CLocalPluginAppConnector` @`0x9236c84`,
`src/localpluginappconnector/CLocalPluginAppConnector.cpp` — path string in `HmiMain`). The manifest
already *asks* for one. Work required: (1) recover the `IPluginAppConnector` vtable/method set and
`bmw::Message`/`Map<uint,Variant>`/`Bundle` marshalling (Ghidra on `HmiMain` +
`libAppFramework.A.so`, using the ~20k-entry dynamic symbol table as the map — 20,133 dynsyms per
`CIC-DUMP-FORENSIC-REVIEW.md:41`, 20,089 non-empty names when parsed); (2) learn how a
`Variant` carries a `CSvcFunctionProxy` payload; (3) obtain the numeric **FBlockKey/FktID** for the
peers you want — only *names* survive as strings (`CPxyKombiInterface`, `CPxyHUDInterface`,
`CPxyVehicle`, `CPxyCANDevices*`), and `CIC-VEHICLE-NETWORK-REVIEW.md:1305-1312` names the artefact
that would give you them (runtime dump of `…mostoverip_server_dumpAll`, or disassembly of the
`FACTORY`/`CLASSINFO` tables). Requires the QNX 6.3 SH SDP + a Ghidra SH4 session.

**Gap B2 — piggyback on the existing proxies (cheapest route, and the repo proves the technique).**
The key hooks show you can take over *one vtable word* in `HmiMain`'s writable data after checking
`*slot == orig` and a code signature (`AAPlugin.cpp:1523-1543`). The same trick applies to
`CPxyKombiInterface` / `CPxyHUDInterface` / `CPxyVehicle` handlers: patch `vt[8]`, read the incoming
message with the object's own `decode()`/getter, and optionally forward. Work: (1) identify the proxy
class vtables by `_ZTV` symbol (they *are* exported — §3.4 uses the same approach), (2) find the
handler slot and the field offsets per class (per-build), (3) add these address pairs to
`iba_profiles.h` as new `--pin`ed entries — note `hmi_profile.py` only knows the 47 existing
fingerprints, so a new class needs its own signatures, (4) accept that this is read-only in practice:
you can *see* cluster state and HUD requests, but *emitting* means calling the HMI's server-side
controllers (`CStKombiDisplayController`, `CStHUDController`) whose entry points are not exported as
functions with stable signatures.

**Gap B3 — go around the HMI (observation, then injection).**
Two shipped, zero-binary-modification routes exist and neither is used by AA:
`ipc-test` on `/dev/ipc/ioc/ch2` (raw IOC byte streams — the channel that carries CAN diagnostics,
tuner, thermal, and EEPROM via ch6; `CIC-VEHICLE-NETWORK-REVIEW.md:1290-1296`) and the `MOIPSPY`
env switch that dumps MOST traffic from inside the app (`:1298-1302`). Work: (1) capture and
document the IOC framing (only the app's log format string hints at it:
`[csmc] Data from IOC: MsgId: 0x%02x, MsgSeq: 0x%02x, ErrCode: 0x%02x, Len: 0x%04x`); (2) for MOST,
either the MoIP TCP port (unknown — needs `netstat`+`pidin` attribution on the unit) or the
`libCoreFramework` `ServerSocket` protocol (also unknown port). This path is *observation-first* and
injection-last; the risk profile is completely different from B1/B2.

**Gap B4 — write to cluster/HUD (the hard one).**
The HMI is simultaneously a *client* of `CPxyKombiInterface`/`CPxyHUDInterface` and the *server* of
cluster/HUD content (`CStKombiDisplayController`, `CStHUDController`,
`CIC-VEHICLE-NETWORK-REVIEW.md:1143-1165`, `:1268-1276`). Sending therefore means driving the HMI's
own controllers — via an `hmiAction`/event your plugin declares (cheap to try, no addresses), or via
B1/B2. The HUD is doubly indirect: `HUD_Terminal`'s factory instance is the **Kombi**, not the CIC
(`:1276-1282`), so HUD content is a two-hop message. Also note MOST **timing master** ownership is
still an open question (`:1305-1312` #4) — injecting at the wrong moment is a real risk to the ring.

**Gap B5 — the boring prerequisite both B1 and B2 need.**
The QNX 6.3.2 SH4 SDP (`ntosh-*-3.3.5` + `libc.so.2`) and a Ghidra SH4 loader. Without the SDP you
cannot produce a single line of code that runs on this unit; without Ghidra you cannot pin the
addresses you need. `FINDINGS.md:129-133` has the sourcing recipe.

---

## 10. Fragility assessment

### 10.1 What breaks when BMW ships a different `HmiMain`

| Breakage | Effect | Detected? |
|---|---|---|
| Any of the 47 fingerprints differs | `iba_profile_select()` returns 0 → **no native call is ever made**; page still works, "Different HmiMain: not compatible" | **Yes, by design** (`AAPlugin.cpp:352-365, 417-439`) |
| Address moved but fingerprint bytes identical (pure shift, same build family) | Works **only** if a profile exists; otherwise calls land in the wrong function | No — it will simply call a wrong address |
| Object field offset changed (`0x6c8/0x760/0x7f8/0xc80/0xa48/0xae0/0xb78/0xbfc/0x3c8`, `+124` in rects, `+0x1de4`) | Immediate "Unexpected service layout" abort at the vtable checks (`:448-452`) — or silent garbage if a check is missing | **Partly**: the vtable checks catch the 5 biggest ones; rect offsets and `+124` are unchecked |
| vtable slot renumbered (`vt[14]/[15]/[17]/[20]`) | alpha control, layer search, manager getter break; "Video layer busy" or a black screen | No |
| `terminalUI` 210 / action 211 ids change | inputs never arrive or page cannot be opened | No |
| XML `raAction`/`raDataModel` ids change | buttons dead / labels blank | No |
| iDrive key contract changes (fields 11/12, `Variant` types 16/19) | keys stop or send garbage | No (`key_sample` silently returns 0s) |
| DM642 image bytes change | `dspload patch` refuses, installer dumps the image and exits 83 | **Yes** (`dspload.c:131`) |
| DSP behaviour changes (`EPIPE`/ring wrap/clock start strings) | freezes, no clock, "waitForAudioData" | No |
| Audio connection ids `0xC4`/`0x31` or layer CIDs 26/28/256 change | music mutes forever / no picture / menu never hidden | No |
| `libAppFramework`/`libCoreFramework` symbol set changes | **link** fails at build; at run time, plugins fail to load | Yes at build |

Two structural notes:

* The failure mode is *deliberately safe*: no profile ⇒ no address is called. The dangerous corner
  is a build that is "close enough" to match a profile's fingerprints but differs in an unchecked
  offset — the fingerprint set covers code entry points, **not** object layouts or vtable indices.
* Every added profile is a new attack surface. The C16A profile needed 3 hand-pinned addresses and
  custom `SigFix` bytes (`iba_profiles.h:156-225`) precisely because "another CIC software version"
  is not a shift: code moved in blocks and one function's code changed.

### 10.2 Stable surface (safe to build on)

* `<plugin>` manifest contract + `Plugins/<DIR>` discovery + the 20-byte `pluginAppInfo` descriptor.
* XML UI description: `pluginApp` / `actions` / `models` / `hmiStates` (`hmiState`, `terminalUI`) /
  `events`. Ids are per-plugin; only the *shape* is BMW's.
* `bmw::PluginApp` **exported** methods (`addHandler`, `addHandlerWithMap`, `updateModel`,
  `triggerEvent`, `addDataUpdateHandler`, `activateDataUpdate`) and `bmw::Map<uint,Variant>` /
  `Delegate{object,stub}` layouts — these are dynamic symbols in `libAppFramework.A.so` /
  `libCoreFramework.A.so` (`link_providers.json:6-34`, `CIC-DUMP-FORENSIC-REVIEW.md:96-99`).
* `raDataRequestModel` names (`vehicle.location`, `vehicle.speed`, `mmi.language`, …) — a *string*
  API, no addresses.
* Layer-manager **client API** (`lmgrComponentConnect/RegisterDisplayable/GetVfb/UpdateVfb/
  ShowDisplayables/UnregisterDisplayable`) + `libgf` drawing — used by `aapsplash` with zero
  addresses (`aapsplash.c:61-67`).
* io-audio (`libasound`, `FACBMIC`/`FABSDS`), io-usb (`libusbdi`, AOA), `libdspipc` symbol set.
* `/dev/shmem` rings, the USB-encoded installer mechanism, the `qconn`/`START_QCONN` hook.
* Build model: `ntosh-*-3.3.5`, `-m4 -ml`, `libc.so.2`, link-only stubs with exact sonames.

### 10.3 Unstable surface (assume it breaks)

Everything addressed by number rather than name: the ~40 `0x08…/0x09…` functions, the vtable
slot indices, the three `0x092…` vtable constants, the object offsets, the connection ids, the layer
CIDs, the DM642 word patches, and the 32-byte-then-dword `terminalUI`/`raAction` catalog ids if BMW
renumbers the HMI description language. Budget for a profile regeneration (`hmi_profile.py`) — and,
for anything not in the 47 fingerprints, a manual `--pin` session — every time a new HMI software
level appears.

---

## Appendix A — Minimum viable skeleton for "my own app in the CIC UI"

1. **Copy:** `AAPlugin.cpp:29-111` (ABI declarations), `:113-125` (adapt ids), `:127-235` (helpers,
   `ui()`, `add()`), `:1545-1599` (create/destroy/descriptor), `:172-177` (`UiGuard`).
2. **Write:** your `X.xml` — one `hmiState` with buttons/labels + one `terminalUI` if you need
   iDrive; one `actionEvent` per page jump; one `raDataRequestModel` per signal you want.
3. **Build:** `build.py` with `build_plugin()` only (`:201-218`), your own `link_providers.json`
   subset, and `stub_lib()` unchanged (`:78-85`).
4. **Install:** `copie_scr.plain.sh` with the `inst()`/`mount -uw`/`sysreboot` logic unchanged and
   your own payload list.
5. **Iterate:** `START_QCONN` + `qconn` (no flash write) — then package.
6. **Only if you need the screen superseded or the video plane:** add §3's route, and accept the
   profile burden.

## Appendix B — Where to verify what (open items)

| Question | How to settle it |
|---|---|
| Does the plugin scanner really truncate directory names? | Add a long-named plugin dir, boot, watch `ManagedPluginApp` activity; or disassemble around `0x9131e3c` ("/Plugins/") and `ManagedPluginApp` statics `0x92f0b48` |
| Numeric FBlockKey/FktID for `KombiInterface`, `HUDInterface`, `Vehicle`, `CANDevices*` | runtime: `HBDebug_systemservice_mostoverip_server_dumpAll` / `dumpProxyDevices`; static: `FACTORY`/`CLASSINFO` tables in HmiMain |
| MoIP TCP port; `en6` owner | `netstat -a -n` + `pidin -F "%a %N %J"` on the unit |
| `IPluginAppConnector` method set | Ghidra on `_ZTVN3bmw19IPluginAppConnectorE` @`0x9236d28` and `CLocalPluginAppConnector` @`0x9236c84` |
| What `terminalUI property 26 value "2,0,8"` means | compare against the stock `TerminalUIApp.terminalui` in `/mnt/EFS_RO/.../Plugins/TerminalUIApp` |
| IOC byte-stream framing | capture from `ipc-test` on `/dev/ipc/ioc/ch2` |
