# `bmw::IPluginAppConnector` — vtable reconstruction, semantics, and usability verdict

**Scope.** Is the `IPluginAppConnector` declared (but never obtained) in the AA plugin's manifest a
usable route for a third-party app to send/receive MOST **FBlock** messages — and therefore reach
the instrument cluster (Kombi) and HUD?

**Answer up front: no.** It is not an FBlock transport. It is a 37-method *plugin-app RPC*
interface whose only implementation in the image wraps an injected `IHmiCommAdapter`; over MOST that
adapter is a client of the single **`CPxyRemoteApplication`** function block. You cannot choose an
`FBlockID`, `InstID` (beyond the manifest `<id>`) or `FktID` through it.

---

## 1. Symbol inventory

All symbols containing `Connector`-family substrings, in HmiMain
(`private/dumps/flash-20261215/fs0p2.img` @ `0x2989000`, 19,611,648 B, base `0x8040000`, dynsym via
`PT_DYNAMIC` → `DT_HASH` @ `0x80400e8`, `DT_SYMTAB` @ `0x8063bf0`, `DT_STRTAB` @ `0x80b2640`,
`nchain` = 20,133).

### 1.1 `PluginAppConnector` — 8 symbols, complete set

| dynsym # | vaddr | size | mangled | demangled |
|---|---|---|---|---|
| 1068 | `0x9236d28` | 164 | `_ZTVN3bmw19IPluginAppConnectorE` | vtable for `bmw::IPluginAppConnector` |
| 4400 | `0x9236dcc` | 8 | `_ZTIN3bmw19IPluginAppConnectorE` | typeinfo for `bmw::IPluginAppConnector` |
| 11342 | `0x915243c` | 28 | `_ZTSN3bmw19IPluginAppConnectorE` | typeinfo name for `bmw::IPluginAppConnector` |
| 6315 | `0x8e5be14` | 40 | `_ZN3bmw19IPluginAppConnectorD2Ev` | `bmw::IPluginAppConnector::~IPluginAppConnector()` (base) |
| 18746 | `0x8e5cab8` | 40 | `_ZN3bmw19IPluginAppConnectorD1Ev` | `~IPluginAppConnector()` (complete object) |
| 10663 | `0x8e5ca88` | 48 | `_ZN3bmw19IPluginAppConnectorD0Ev` | `~IPluginAppConnector()` (deleting) |
| 16880 | `0x9236bb4` | 24 | `_ZTVN3bmw7Variant15ObjectContainerIPNS_19IPluginAppConnectorEEE` | vtable for `bmw::Variant::ObjectContainer<bmw::IPluginAppConnector*>` |
| 18282 | `0x9236c84` | 164 | `_ZTV24CLocalPluginAppConnector` | vtable for `CLocalPluginAppConnector` |

**The concrete implementation class is `CLocalPluginAppConnector`** — and it is the *only* one.
There is no `CMOSTPluginAppConnector` anywhere in the image.

### 1.2 `PluginConnector` — **0 symbols**

### 1.3 Other `Connector` symbols (43) — all unrelated multimedia classes

`IVTableConnector` (`0x9181550`), `CIbaVirtualTableConnector` (`0x918148c`), `CMultimedia*Connector`,
`CAudioDiscChangerConnector`, `CPrc*Connector`, `CInternetConnectorController`, plus the various
`*ConnectorParameter` vtables. None of these touch `IPluginAppConnector`.

### 1.4 Framework-side exports

`libAppFramework.A.so` (69,632 B, 378 exports) carries its own COMDAT copy of the interface plus the
**exported accessor** a plugin would need:

| vaddr | mangled | demangled |
|---|---|---|
| `0x1063c` | `_ZTVN3bmw19IPluginAppConnectorE` | vtable (all words `0` in file — `.rel`-patched at load) |
| `0x107e4` | `_ZTIN3bmw19IPluginAppConnectorE` | typeinfo |
| `0xf3a8` | `_ZTSN3bmw19IPluginAppConnectorE` | typeinfo name |
| `0x9968` / `0x998c` / `0x99b0` | `_ZN3bmw19IPluginAppConnectorD{2,1,0}Ev` | destructors |
| **`0xc654`** | `_ZN3bmw7Variant2asIPNS_19IPluginAppConnectorEEET_RKS0_` | **`Variant::as<IPluginAppConnector*>(Variant const&)`** |
| **`0xbaa0`** | `_ZNK3bmw7Variant2asIPNS_19IPluginAppConnectorEEET_v` | **`Variant::as<IPluginAppConnector*>() const`** |

`libCoreFramework.A.so` (122,880 B, 663 exports) contains **zero** Connector symbols — it supplies
the container plumbing only (`Bundle::operator[](BasicString<char> const&) const` @ `0x10070`,
`Bundle` = `Map<BasicString<char>, Variant>`, `Variant`, `Parcel`, `Map<...,Variant>::getAssocAt`).

---

## 2. Vtable reconstruction at `0x9236d28`

Evidence: dynsym size **164 B = 41 words**; file offset `0x11f5d28`; word 1 points at
`&_ZTIN3bmw19IPluginAppConnectorE` (`0x9236dcc`), confirming this is the primary vtable for that
type. Slot numbering below is C++ convention (word index − 2).

| word | slot | entry | resolved to | meaning |
|---|---|---|---|---|
| 0 | — | `0x00000000` | — | offset-to-top |
| 1 | — | `0x09236dcc` | `_ZTIN3bmw19IPluginAppConnectorE` | typeinfo pointer |
| 2 | **0** | `0x08e5cab8` | `IPluginAppConnector::~IPluginAppConnector()` D1 | complete-object destructor |
| 3 | **1** | `0x08e5ca88` | `IPluginAppConnector::~IPluginAppConnector()` D0 | deleting destructor |
| 4–40 | **2–38** | `0x081f2554` ×37 | `__cxa_pure_virtual` | **37 pure virtual methods** |

**Method count: 39 virtual slots total = 2 destructors + 37 pure virtuals.** The interface is
header-only in HmiMain (never instantiated there), so every non-destructor slot is a pure-virtual
stub; the real bodies live in `CLocalPluginAppConnector`'s vtable at `0x9236c84`
(file offset `0x11f5c84`), which is byte-identical in size and placed immediately below the
interface vtable.

### 2.1 `CLocalPluginAppConnector` vtable (`0x9236c84`) and per-slot purpose

Recovered by decoding each entry, resolving the PIC GOT base
(`mova` → `mov.l @(pc),r12` → `add r0,r12`, validated: slot 0 loads GOT slot `0x9272950` =
`0x9236c84`, i.e. its own vtable) and following `bsr`/`bsrf`/`jsr`.

| slot | entry | len | behaviour |
|---|---|---|---|
| 0 | `0x8e5be3c` | 62 | D1. Sets `this->vptr = vtable+8`; if `mCommAdapter != 0` calls **adapter vtable slot 1** (its destructor); then chains to base D2 `0x8e5be14`. |
| 1 | `0x8e5be88` | 68 | D0. Same, then `operator delete` (`0x81f1bec`). |
| 2 | `0x8e5bedc` | 22 | pure forwarder → `mCommAdapter` vtable **+0x30 (slot 10)** |
| 3 | `0x8e5bef2` | 22 | pure forwarder → `mCommAdapter` vtable **+0x34 (slot 11)** |
| 4 | `0x8e5bf08` | 22 | pure forwarder → `mCommAdapter` vtable **+0x38 (slot 12)** |
| 5 | `0x8e5bf1e` | 22 | pure forwarder → `mCommAdapter` vtable **+0x3c (slot 13)** |
| 6–22 | `0x8e5bf34` … `0x8e5c634` | 92 ea. | **17 structurally identical marshalling stubs.** Each: common helper `0x8283324` → a *per-slot thunk* (`0x8e5caf0 + k·0x28`, one per slot, each loading a different GOT target and returning 1) → common helper `0x8e5e6fc` → common helper `0x8288050`. One per scalar/compound argument type — the `updateModel` overload family. |
| 23 | `0x8e5c6a4` | 106 | same shape, larger payload: `0x8283364` → `0x8e5d0c8` → `0x8e5e7b0` → `0x8282e40` |
| 24 | `0x8e5c724` | 126 | as slot 23 with thunk `0x8e5d13c` |
| 25 | `0x8e5c7b8` | 134 | as slot 23 with thunk `0x8e5d19c` |
| 26 | `0x8e5c854` | 30 | → `0x8e5eb58` |
| 27 | `0x8e5c87c` | 30 | → `0x8e5ebb4` |
| 28 | `0x8e5c8a4` | 46 | → `0x8d76490` |
| 29 | `0x8e5c8e4` | 30 | → `0x8e5e864` |
| 30 | `0x8e5c90c` | 30 | → `0x8e5ea34` |
| 31 | `0x8e5c934` | 78 | builds `bmw::Parcel` (`Parcel::Parcel(bool)` @ `0x81f2308`), → `0x8e5e864`, destroys `Vector<unsigned char>` (`0x8e324b0`) — **outbound marshalling** |
| 32 | `0x8e5c994` | 78 | identical to slot 31 |
| 33 | `0x8e5c9f4` | 30 | → `0x8e5ecc8` |
| 34 | `0x8e5ca1c` | 30 | → `0x8e5ed84` |
| 35 | `0x8e5ca44` | 24 | calls **adapter vtable +0x18 (slot 4)** with `this+0x50` — **registers a listener/callback object embedded at offset 0x50** |
| 36 | `0x8e5ca5c` | 14 | empty (epilogue only) |
| 37 | `0x8e5ca6a` | 14 | empty |
| 38 | `0x8e5ca78` | 14 | empty |

**Object layout** (from slots 0 and 35): `+0x00` vptr, `+0x04` `mCommAdapter` (`IHmiCommAdapter*`),
`+0x08…+0x4f` state, `+0x50` an embedded listener sub-object (also present at `+0x50` in
`CLocalCommAdapter::ackCommand(unsigned short,unsigned short,unsigned short)` @ `0x8e5ee34`,
whose own listener sits at `+0x50+0x40`).

The three trailing empty slots plus slots 36–38 being no-ops confirm this is a **notify/RPC**
interface, not a data-plane one.

---

## 3. Manifest handling: what `pluginAppConnector` accepts, and what `id 0` means

### 3.1 The loader's vocabulary (HmiMain `.rodata` @ `0x9151e08` … `0x9152260`)

`ManagedPluginApp.cpp` element/key strings, in address order:

```
0x9151e60 plugin        0x9151e68 <plugin> tag        0x9151f30 DescFile
0x9152110 config        0x9152118 dependencies        0x915212c asyncCallbacks
0x9152140 parameters    0x915214c parameter           0x9152158 {pluginDir}
0x915216c services      0x91520f4 src/ManagedPluginApp.cpp
0x9151fe4 pluginAppConnector   0x9151fb4 Error: Plugin has no valid PluginAppConnector
0x9152028 pluginAppInfo        0x9152038 Error: Plugin does not contain a pluginAppInfo entry point
0x9152260 {staticLibrary}      0x9152248 autoStart
0x9152178 MobileOffice / 0x9152188 "MobileOffice OK" / 0x915219c "Error: MobileOffice"
0x91521b4 Navigation   / 0x91521c0 "Navi OK"        / 0x91521cc "Error: Navi"
0x91521dc KombiInterface / 0x91521ec "KombiInterface OK" / 0x9152200 "Error: KombiInterface"
0x9152218 Error: Service <x> is unknown or not available
```

**A whole-block xref anomaly, stated plainly.** Every string in `0x9151e00–0x91524ff` —
including `pluginAppInfo`, `DescFile`, `mCommAdapter != NULL` (`0x91523e0`) and
`src/localpluginappconnector/CLocalPluginAppConnector.cpp` (`0x91523f8`) — has **zero** static
cross-references in the carved HmiMain: 0 inline 32-bit literals anywhere in the 19.6 MB image, and
0 relocated GOT slots pointing into the block (HmiMain's `DT_RELA` = 19,549 × `R_SH_GLOB_DAT` +
9 others; none target it). By contrast the image does contain 2,576 inline words pointing elsewhere
into `.rodata`, so the scan is sound. In `libAppFramework.A.so` the `pluginAppConnector` string
(`0xf29c`) is likewise relocation-unreferenced. **Conclusion: the consuming code is not present in
either dumped binary.** `sbin/mme` in `CICDUMP-…` is *not* it — that is the media manager's
image-processing plugin loader (`imgprc_load_dynamic`, "Plugin has no name."), with zero
`pluginAppConnector` / `pluginAppInfo` strings.

### 3.2 What the values actually are — from the *live filesystem*

The real manifests survive on the unit. They are far better evidence than the missing parser:

`private/dumps/live-ftp-20261215/mnt/EFS_RO/Hmi/data/ro/Plugins/`

| plugin | manifest | `pluginAppConnector` | other |
|---|---|---|---|
| `A4AApp` (BMW's own Android Auto) | `A4AApp/A4AApp.manifest` | `<type>MOST</type><id>124</id>` | — |
| `PIM` (Mobile Office) | `PIM/PIM.manifest` | `<type>MOST</type><id>5</id>` + `<asyncCallbacks>no</asyncCallbacks>` | `<services><service><name>MobileOffice</name><id>1</id></service></services>` |
| `TerminalUIApp` | `TerminalUIApp/TerminalUIApp.terminalui` | `<type>ICE</type><id>140</id>` + `<asyncCallbacks>true</asyncCallbacks>` | — |
| AA plugin (this project) | `src/plugin/AAPlugin.manifest` | `<type>MOST</type><id>0</id>` | none |

Accepted `type` values observed in the field: **`MOST`** and **`ICE`** (the in-vehicle internal IPC),
selected by `asyncCallbacks` too. Note there is **no standalone `MOST` string literal anywhere in
HmiMain** (`\x00MOST\x00` → 0 hits; `libAppFramework`/`libCoreFramework` → 0), so `type` cannot be
compared against a literal in these binaries — consistent with the parser being elsewhere.

**`id` is a per-transport instance id (InstID), not an FBlockID, not a plugin index, not "none".**
Evidence:
- Values in the field are `5`, `124`, `140`, and `0` — non-contiguous, pre-assigned, and unrelated
  to plugin load order (only 3 plugins exist). A plugin index would be 0,1,2.
- It cannot be an FBlockID: FBlockIDs are resolved at runtime from the name-based central registry
  (established fact), and no FBlock name appears in any manifest.
- `CPxyRemoteApplication` — the MOST proxy the connector's adapter talks to — carries exactly this
  kind of constant: `m_FactoryInstID_CHAMP2_01` … `_CHAMP2_06` and `m_FactoryInstID_FF`
  (`0x92f2110`…`0x92f2174`, 20-byte runtime-initialised address objects).
- So `id` = which **`RemoteApplication` function-block instance** on that bus the plugin binds to.
  `id 0` is the lowest/unassigned instance; BMW itself never ships `0` — every official plugin uses a
  real assignment (5 / 124 / 140).

*A caution:* because the parser body is absent, "InstID vs. logical device address" cannot be
separated further; both are 8-bit and both live in the same space the proxy constants occupy.

---

## 4. Direction and shape

The connector is **not** a telegram pipe. It is the plugin-side half of the *plugin-app protocol*,
delegating all transport work to an `IHmiCommAdapter`:

```
plugin  ── IPluginAppConnector (37 pure virtuals, impl CLocalPluginAppConnector)
              │  slots 2–5  ── direct forwarders ──┐
              │  slots 6–25 ── marshal + dispatch ─┤
              │  slot  35    ── register listener  │
              ▼                                    ▼
        mCommAdapter  ==  IHmiCommAdapter*  (object offset +0x04)
              ├── CLocalCommAdapter        (in-process, 26 slots, vtable 0x9236df4)
              └── CMOSTHmiCommAdapter      (over the MOST ring, 12 slots, vtable 0x9180cf8)
                        │
                        ▼  SVC proxy layer (CSvcFunctionProxy / CSvcStream)
                  CPxyRemoteApplication   ← ONE fixed MOST function block,
                        with sub-channels:          InstID = manifest <id>
                          CApplicationInfo      CApplicationEvent
                          CComponentProperty    CDataUpdate
                          CDataUpdateActivated  CRADataContent
                          CRAListContent        CHmiEvent
                          CHmiData              CCallAction
```

`CMOSTHmiCommAdapter`'s callbacks map 1:1 onto those sub-channels, which pins the shape:

| `CMOSTHmiCommAdapter` | `CPxyRemoteApplication` channel |
|---|---|
| `onApplicationInfoStatus(CSvcFunctionProxy*)` `0x82a2f58` | `CApplicationInfo` (`vtable 0x9248edc`) |
| `onApplicationEventStatus(...)` `0x82a35a0` | `CApplicationEvent` (`0x9248d88`) |
| `onComponentPropertyStatus(...)` `0x82a3480` | `CComponentProperty` (`0x9248dcc`) |
| `onDataUpdateActivated(...)` `0x82a36d4` | `CDataUpdateActivated` (`0x9248cbc`) |
| `onDataContentStatus(...)` `0x82a337c` | `CRADataContent` (`0x9248e10`) |
| `onListContentStatus(...)` `0x82a3274` | `CRAListContent` (`0x9248e54`) |
| `onHmiDataResult(unsigned short, CPxyRemoteApplication::EPosData, CSvcStream&)` `0x82a30a0` | `CHmiData` (`0x9248c78`) |
| `onHmiDataError(unsigned short, unsigned char, CSvcStream)` `0x82a3188` | `CHmiData` |
| `onCallActionResult(unsigned short, unsigned short)` `0x82a38f4` | `CCallAction` (`0x9248d44`) |
| `onCallActionError(unsigned short, unsigned char, CSvcStream)` `0x82a3934` | `CCallAction` |

So, answering the four sub-questions:

| | capability | verdict |
|---|---|---|
| (a) | send an arbitrary MOST telegram (chosen FBlockID/FktID) | **No.** No slot takes an FBlock or Fkt identifier; the bus FBlock is fixed to `RemoteApplication` and its FktIDs are fixed by the proxy. |
| (b) | register as a FBlock provider | **No.** Slot 35 registers a *listener sub-object at `this+0x50`* on the adapter (adapter slot 4), not a function block in the MOST registry. |
| (c) | receive inbound telegrams | **Only** the `RemoteApplication` sub-function results, demultiplexed by the adapter — never raw telegrams. |
| (d) | report presence only | **No** — that would be 1–2 methods; slots 6–25 marshal real data and slots 31/32 build `bmw::Parcel`s. It genuinely carries plugin-app content, just not FBlock content. |

---

## 5. Usability: could a third-party plugin obtain it from inside `create()`?

**Mechanically: yes — and with no hardcoded address.** The value is Bundle-delivered, and both
primitives a plugin needs are *exported symbols*, resolved by `dlsym`/link like the plugin already
does for `addDataUpdateHandler`:

```cpp
// libCoreFramework.A.so, exported @0x10070
Variant bmw::Bundle::operator[](bmw::BasicString<char> const&) const;
// libAppFramework.A.so, exported @0xc654 / @0xbaa0
IPluginAppConnector* bmw::Variant::as<bmw::IPluginAppConnector*>(Variant const&);
```

The plugin's own entry point signature is already correct — `aap_create(IDispatcher&, const char*,
const Bundle& dependencies, const Bundle& parameters)` — and the loader demonstrably wraps connector
pointers in a `Variant` for exactly this purpose: `Variant::ObjectContainer<bmw::IPluginAppConnector*>`
vtable `0x9236bb4` + typeinfo exist in HmiMain, alongside
`...<CPxyKombiInterface*>`, `...<CPxyNavigation*>`, `...<CPxyGeneralPhoneBook*>`.

So the *retrieval* is cheap. **The capability behind it is not what the goal needs.**

### Verdict

> **No** — `IPluginAppConnector` cannot carry FBlock traffic and is therefore not a route to the
> Kombi or HUD. It is obtainable (`dependencies["pluginAppConnector"].as<IPluginAppConnector*>()`,
> both calls exported) but it only exposes the fixed 37-method plugin-app RPC over the
> `RemoteApplication` function block, and the dumped image contains no
> `CMOSTPluginAppConnector`/`PluginConnector` variant of any other shape.

---

## 6. The route that *does* exist (bonus, and more useful than the connector)

The manifest's `<services>` section is the real FBlock access path, and it is already exercised by
BMW's own `PIM` plugin:

```xml
<services><service><name>MobileOffice</name><id>1</id></service></services>
```

The loader's vocabulary contains exactly three service names with per-service success/error strings —
`MobileOffice`, `Navigation`, **`KombiInterface`** (`0x91521dc`, with `"KombiInterface OK"` at
`0x91521ec` and `"Error: KombiInterface"` at `0x9152200`) — and HmiMain ships the matching proxies:

- `CPxyKombiInterface` (`m_FactoryInstID_CHAMP2` `0x92e8fa4`, `m_FactoryInstID_CIC_01` `0x92e8fb8`)
- `CPxyHUD_Terminal` (`m_FactoryInstID_Kombi` `0x92e9678`) — the HUD, addressed as a Kombi instance
- `CPxyNavigation`, `CPxyGeneralPhoneBook` (the other two serviceable proxies)

and the `Variant::ObjectContainer<CPxyKombiInterface*>` wrapper (`0x9236b54`) that puts one into the
`dependencies` Bundle. **Requesting `<service><name>KombiInterface</name>…` and casting the Bundle
entry to `CPxyKombiInterface*`/`CPxyHUD_Terminal*` is the supported way to reach the cluster and
HUD** — as typed FBlock proxies, still not as raw FBlock telegrams, but with the correct function
set for Kombi/HUD rather than `RemoteApplication`'s.

---

## Appendix — reproduction notes

* Carve: `fs0p2.img` offset `0x2989000`, length `19,611,648`; `e_type`=2, `e_machine`=42 (SH-4),
  5 phdrs; `LOAD2` = off `0x0`/vaddr `0x8040000`/size `0x1139924` (R+X), `LOAD3` =
  off `0x1139924`/vaddr `0x917a924`/size `0x178a7c` (RW), `DYNAMIC` = off `0x113b824`.
* No `.dynsym` section header — symbols parsed from `PT_DYNAMIC` (`DT_HASH`, `DT_SYMTAB`,
  `DT_STRTAB`, `DT_SYMENT`=16, `nchain`=20,133, 19,654 defined).
* Code is PIC-in-executable: sealed GOT built from `DT_RELA` @ `0x81b670c` (19,558 entries,
  `R_SH_GLOB_DAT`=163 resolved through `DT_STRTAB` symbols) + `DT_JMPREL` @ `0x81efbd4` (396
  `R_SH_JMP_SLOT`). `DT_PLTGOT` = `0x9260d94`; per-TU GOT bases come from the `mova`/`add r0,rN`
  prologue idiom. Validated by recovering `CLocalPluginAppConnector`'s own vptr store
  (GOT slot `0x9272950` → `0x9236c84`).
* Capstone 5.0.7's SH-4 decoder stalls on some encodings (`0xffcb` at `0x8e5bf3e`); a purpose-built
  2-byte-granular decoder (mova / `mov.l @(disp,pc)` / `mov.l @(R0,Rm)` / add / bsr / bsrf / jsr)
  was used instead. `BSRF Rn` = `PC+4+Rn` (byte displacement) — the check that resolved slot 0's tail
  call to `IPluginAppConnector::~IPluginAppConnector()` @ `0x8e5be14`.
* Scratch: `/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/cic3/`
  (`elfparse.py`, `fast.py` + `out/HmiMain.bin` for HmiMain; `so.py` for the two `.so` files).
  Read-only on `private/dumps/`; nothing executed on-target; no certificates or credentials touched.

## Correction 2026-12-18 — loader xrefs and the "allowed" gate (emulator, `emu/plugin-notes/plugin-loop.md`)
- §3.1's "whole-block xref anomaly" is explained: the loader (HmiMain `0x8e57660–0x8e59964`) reaches these
  strings through GOT-relative literals (GOT base `0x9260d94`), so absolute-address xref searches find nothing (PROVEN, disassembly).
- Discovery is a directory scan of `/usr/Hmi/data/ro/Plugins/*/` for `*.manifest` (name, allowed check, type, services,
  DescFile, file, pluginAppConnector); `file` is dlopened, `pluginAppInfo` resolved, create/destroy at +12/+16 (PROVEN).
- "Allowed": `PIM` → variant feature (MACRO_PIM); any other name → `!isValue(0x144)`, coding `REMOTE_HMI = nicht_aktiv`
  (HMI byte 19, mask 0x38). No signature/FSC check on this path (PROVEN, disassembly + emulator negative control).
- Proven in the emulator (car's unmodified HmiMain): our no-op `NopPlugin` is found, allowed with REMOTE_HMI=aktiv,
  dlopened and created; rejected with `Error: Plugin is not allowed` under nicht_aktiv. A plugin crashing in create
  kills HmiMain before the first frame (black screen); there is no guard.
