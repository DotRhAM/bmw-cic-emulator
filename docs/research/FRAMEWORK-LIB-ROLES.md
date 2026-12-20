# FRAMEWORK-LIB-ROLES — which shipped library carries the plugin machinery, and is it a linkable client?

Campaign target **T3** (`docs/DECOMPILATION-CAMPAIGN.md`). Offline; `private/dumps/` read-only; nothing ran on the unit. Labels: **PROVEN** = byte/instruction/symbol quoted with an address; **INFERRED** = reasoning on top; **UNKNOWN** = not in the artefact. Artifacts + regeneration commands: `analysis/libs/README.md`. Scratch: `$TMPDIR/opencode/libs/`.

Subjects: `private/dumps/lib-20261215/lib/dll/`, except `libecpp-ne.so.4`, which is under `lib/`. All are **ET_DYN** (`e_type`=3) with section headers stripped (`e_shnum`=0); everything below is walked out of `PT_DYNAMIC`. Being `ET_DYN` is what makes them linkable where `HmiMain` (`ET_EXEC`) is not. **PROVEN**

## 0. Bottom line

| question | answer | label |
|---|---|---|
| Which lib exports the plugin/component API? | **`libAppFramework.A.so`** — the whole `bmw::PluginApp` + `PluginAppHandler` + `Message`/`Variant`/`Delegate` surface | **PROVEN** |
| Does it export a **transport**? | **no** — `bmw::IPluginAppConnector` ships abstract; all 37 of its method slots are `__cxa_pure_virtual` | **PROVEN** |
| Any other shipped lib implements it? | **no** — 0 hits for `CommAdapter`, `SvcFunctionProxy`, `ManagedPluginApp`, `CLocalPluginAppConnector`, `ComponentRegistry`, `MoCCA`, `HmiComm` across all **61** `*.so*` in `private/dumps/lib-20261215/`; only `libAppFramework` matches, and only with its own mangled name + the literal `pluginAppConnector` | **PROVEN** (negative) |
| Does `HmiMain` link them? | **yes** — 53 imports from `libAppFramework`, 72 from `libCoreFramework`, 5 `fribidi_*` from `libhmibidi`, 0 left over | **PROVEN** |
| Does `CicHighEceUsaRoot` link them? | **no** — its 7 `DT_NEEDED` contain neither framework lib | **PROVEN** |
| **Native-client decision** | linkable: client API, Parcel codec, TCP sockets, event loop. **Not** linkable: the wire half — a native client still implements `IPluginAppConnector`, i.e. MoCCA, itself. The reimplementation is **mandatory**, but two thirds of the boilerplate need not be written | **PROVEN** (exports) / **INFERRED** (effort) |

## 1. Inventory

`sha256[0:16]`; `dynsym` = named `DT_SYMTAB` entries (incl. UND).

| file (under `private/dumps/lib-20261215/`) | size | sha256[0:16] | SONAME | DT_NEEDED | dynsym | role |
|---|---|---|---|---|---|---|
| `dll/libAppFramework.A.so` | 69,632 | `e5972004c268ddb8` | **(none)** | CoreFramework, libc, libm, libecpp-ne.so.4 | 425 | **the plugin API** |
| `dll/libCoreFramework.A.so` | 122,880 | `77e7914e1d468264` | **(none)** | libc, libm, libsocket, libecpp-ne.so.4 | 735 | bmw base runtime + wire primitives |
| `dll/libbmwqkcp.so.1` | 8,192 | `0d5e1fd55cf4c6da` | `libbmwqkcp.so.1` | libc | 30 | file-copy helper |
| `dll/libhmibidi.so` | 77,824 | `c023a3cbec1f763e` | **(none)** | libecpp-ne.so.4, libc | 67 | **FriBidi**, not framework |
| `dll/libhiddi.so.1` | 40,960 | `89b9f62770d4f7a9` | `libhiddi.so.1` | libc | 114 | QNX HID client |
| `dll/libfont.so.1` | 53,248 | `5fe98cb7ef52e5ac` | `libfont.so.1` | libc | 128 | QNX font client |
| `dll/libcpp.so.4` | 466,944 | `8e248e9dcf37f661` | `libcpp.so.4` | libc | 1,228 | QNX 6.3.0SP1 C++ runtime |
| `lib/libecpp-ne.so.4` | 114,688 | `f5ddd63cd6819b0b` | `libecpp-ne.so.4` | libc | 537 | QNX 6.3.0SP1 embedded C++ |
| `lib/libdspipc.so` (in use) | 24,576 | `950af5021c9659e6` | `libdspipc.so` | libc | 80 | DSP IPC; no `bmw::` |

Sizes/hashes/SONAME/NEEDED/dynsym: PROVEN (`probes/elf_exports.py`); the role column is PROVEN by §2.
The rest of `private/dumps/lib-20261215/lib/` — `libasound.so.2`, `libbacktrace.so.1`, `libcam.so.2`, `libcpp.so.3`,
`libecpp-ne.so.3`, `libm.so.2`, `libsocket.so.2`, `libusbdi.so.2` — carries no framework symbol either (they
are inside the 61-file scan of §0). **PROVEN** (negative)

## 2. What each one actually is

- **`libAppFramework.A.so` — the plugin API, exported whole. PROVEN.** `PluginApp::PluginApp(IDispatcher&, BasicString, Bundle const&, Bundle const&)` @`0x9bac`, `setProperty(u32,u32,Parcel const&)` @`0xaf4e`, `addHandler` @`0xb3b0`, `addHandlerWithMap` @`0xb3ec`, `invokeCommand` @`0xb124`, `updateModel(u32,{b,h,c,t,s,j,i,c*,w*,wstring})` @`0xace4…0xad7c`, `post(Message)` @`0xb084`, `handleMessage` @`0xa980`; `_ZTVN3bmw9PluginAppE` @`0x1059c`, `_ZTVN3bmw16PluginAppHandlerE` @`0x10828`, `_ZTVN3bmw19IPluginAppConnectorE` @`0x1063c`; `Message` ctors `0xdc0c…0xdf0c`, `MessageList` `0xe6b8…0xeab6`, `Parcel` copy/assign `0xe3f4`/`0xe3bc`. PLT = 222 imports at `0x7a16 + i*0x1c` (index 221 ends at `0x925e`, abutting the lowest exported symbol at `0x9260`).
- **`libCoreFramework.A.so` — bmw base runtime, broader than "Parcel/StringEncoder". PROVEN.** Correct but understated: `Parcel` (`writeUInt16` @`0x12eec`, `writeData` @`0x13694`, `readUInt16` @`0x12e80`, `readData` @`0x13628`, `getRawData` @`0x13718`, plus `writeString`/`readUInt32`/`size`/`dataAvail`); `StringEncoder` (12 entries @`0x1438c–0x14df4`); `BufferStream`, `DataTableBase`, `Date/Time/DateTime/Image/TextID/ImageID`, `BasicString/Map/Vector`, `Lock/Semaphore/Thread`, `DynamicLibrary::load` @`0x1a6f8` / `findSymbol` @`0x1a77c`, **and the event loop + sockets**: `Dispatcher::Dispatcher(uint,uint)` @`0x167a8`, `IDispatcher`, `Looper`, `Socket::connect` @`0x1a4e8`, `Socket::send`/`receive`, `ServerSocket::bind` @`0x1a2e4` / `accept` @`0x1a3d4`, `SocketSupervisor`. It has **no** `PluginApp`, **no** `Message`, **no** connector implementation — PROVEN (absent from dynsym).
- **`libbmwqkcp.so.1` — a file-copy helper. PROVEN.** Only `qkcp_init` @`0x860`, `qkcp_filename`, `qkcp_filedata`, `parse_cmdline`, `optEncrypt`, `optSkipLarge`, `suffixes`, `ext_from/to`; zero `bmw::`.
- **`libhmibidi.so` — FriBidi, the Unicode bidi algorithm. PROVEN.** All 61 FUNC exports are `fribidi_*` (`fribidi_log2vis` @`0x36b8`, `fribidi_get_par_embedding_levels`, `fribidi_shape_arabic`, …) plus `_fribidi__*__internal__`; zero `bmw::` — corrects two older docs (§7).
- **`libhiddi.so.1` / `libfont.so.1` — QNX device clients. PROVEN.** `hidd_connect` @`0x7e60`, `hiddi_eventloop`, `MsgSend_r`/`MsgSendv_r` UND (the HID input client — T5's subject, not this one); `libfont.so.1` exports `PfExtentComponentsCx` @`0x3d40` and the Photon font API.
- **`libcpp.so.4` / `libecpp-ne.so.4` — QNX 6.3.0SP1 C++ runtimes. PROVEN, not analysed further.** Both carry `QNX_info` (`NAME=…`, `VERSION=6.3.0SP1`), `_PJP_CPP_Copyright`, `__cxxabiv1`/`libstdc++` symbols.

## 3. Who links what

**`HmiMain` links both framework libs and is the only process in the dump that does. PROVEN.** `DT_NEEDED` = `libBMWOTFapi.so.2, libproject_qnxapp_collect_srvlayermanager_client.so, libCoreFramework.A.so, libAppFramework.A.so, libhmibidi.so, libsocket.so.2, libm.so.2, libgf.so.1, libecpp-ne.so.4, libc.so.2` (`HMIMAIN-VIDEO-PATH.md` §1.2), cross-checked against the full 397-entry PLT map (`analysis/hmimain/pltmap.txt`): `libAppFramework` resolves **53** imports, all `bmw::`; `libCoreFramework` **72**, all `bmw::`; `libhmibidi` **5** (`fribidi_log2vis`, `…_pre/postcutting`, `fribidi_remove_bidi_marks`); 267 come from libc/libm/libsocket/libgf/libBMWOTFapi/lmgr client/OTF. All **125** `bmw::` imports split exactly 53 + 72, **none unresolved. PROVEN.** `HmiMain` also imports the `PluginApp` **constructor** itself (`_ZN3bmw9PluginAppC2E…`, PLT stub `0x81f297c`) — the host builds the app object for each static plugin. **PROVEN**

**`CicHighEceUsaRoot` does not link them. PROVEN.** `DT_NEEDED` = `libm, libsocket, libasound, libgf, libimg, libecpp-ne.so.4, libc`; no AppFramework, no CoreFramework, no hmibidi — consistent with its zero `Parcel`/`bmw::` strings (campaign §"known corrections").

## 4. Where the client machinery really lives — the injection point

`bmw::PluginApp` owns no transport. `setProperty` @`0xaf4e`: **PROVEN**

```
af52: add  #64,r4          ; this+64
af54: mov.l @(4,r4),r4     ; r4 = *(this+68)  <-- the IPluginAppConnector*
af56: mov.l @r4,r1         ; r1 = *connector   (vtable)
af58: add  #0x74,r1        ; slot at vtable+0x74
af5a: mov.l @r1,r0
af5c: jsr  @r0             ; connector->setProperty(component, property, parcel)
```

The pointer is written **once, in the constructor** @`0x9f74` (addresses are literal-load sites; the `bsrf` follows each immediately): **PROVEN**

```
9f96: -> bmw::IPluginApp::IPluginApp()                          ; sub-object at +0
9fa0: -> bmw::PluginAppHandler::PluginAppHandler(IDispatcher&)  ; sub-object at +4
9fb8: -> bmw::BasicString::BasicString(BasicString const&)      ; +56 (name)
9fc0: -> bmw::BasicString::BasicString()                        ; +60
9fd2: -> bmw::BasicString::BasicString()                        ; +64
9fde: -> bmw::BasicString::BasicString(const char*)   r5 = 0xf29c = "pluginAppConnector"
9fe6: -> bmw::Bundle::operator[](BasicString const&)            ; 4th ctor arg
9fec: -> bmw::Variant::as<bmw::IPluginAppConnector*>()
9ff2: mov.l r0,@(4,r8)                                          ; *(this+68) = that pointer
```

`0xf29c` = `pluginAppConnector`, the only such literal in the library; the ctor computes exactly that address GOT-relatively (`0x10858 − 0x15bc`, site `0x9fdc`). All ten targets resolve against the 222-entry JMPREL table (`IPluginApp` ctor, `PluginAppHandler` ctor, `BasicString` ×4, `Bundle::operator[]`, `Variant::as<IPluginAppConnector*>`, `~BasicString`).

**Consequence, PROVEN:** the connector is *supplied by the host through a `Bundle`*. With the key absent the ctor stores null and the first `setProperty` faults at `af56` — no default connector, no compile-time transport. `HmiMain` instantiates `_ZTVN3bmw7Variant15ObjectContainerIPNS_19IPluginAppConnectorEEE` @`0x9236bb4`, the template that wraps the pointer for that Bundle.

**The interface a client must implement, PROVEN.** `bmw::IPluginAppConnector` is **39 vtable words** after `[offset-to-top, typeinfo]` (2 dtors + 37 methods), identical in both copies: AppFramework's abstract one @`0x1063c` — 40 relocations span `0x10640–0x106dc`: typeinfo, `D1`, `D0`, then **37 consecutive `__cxa_pure_virtual`**, zero concrete — next vtable at `0x106e0`; and `HmiMain`'s concrete `_ZTV24CLocalPluginAppConnector` @`0x9236c84` measures the same 39 words, all pointing into `HmiMain` text. Slot numbering below is `byte offset ÷ 4` from the vtable start (`+0x08` = first dtor).

| vtable + | slot | PluginApp entry that calls it |
|---|---|---|
| `+0x18 … +0x3c` | 6–15 | `updateModel` × 10 scalars/strings (bool, u8, char, u16, i16, u32, i32, `char*`, `wchar_t*`, `BasicString<char>`) |
| `+0x40 … +0x5c` | 16–23 | `updateModel` × 8 (`BasicString<wchar_t>`, TextID, ImageID, Image, Date, Time, DateTime, DataTableBase) |
| `+0x68 / +0x6c / +0x70` | 26–28 | `triggerEvent(u32)` / `(u32,Parcel)` / `…WithMap` |
| **`+0x74`** | **29** | **`setProperty(u32,u32,const Parcel&)`** |
| `+0x78` | 30 | `setPropertyWithMap(u32,u32,Map)` |

Slots `+0x60`/`+0x64` (24–25) are not reached by either dispatch shape — UNKNOWN which methods (`invokeCommand`, `requestDataValue` presumably use another idiom). **UNKNOWN**

Reproduce: `analysis/libs/scan_connector_slots.py` → `libAppFramework.A.so.connector_slots.txt`.

## 5. Minimum call sequence *if* we linked it

PROVEN for the exports, INFERRED for the order (each step is a real exported entry point; nothing shipped exercises the sequence outside `HmiMain`):

1. link `libAppFramework.A.so` + `libCoreFramework.A.so` + `libecpp-ne.so.4` + libc/libm/libsocket. Neither framework lib has a **SONAME** ⇒ link by path or `dlopen` by filename — PROVEN (SONAME absent), INFERRED that the loader accepts it (untested on the unit).
2. `bmw::Dispatcher d(4,4)` @`0x167a8` (HmiMain passes `4,4` at `0x8e576e6`, T2 §2.1). PROVEN
3. write a class deriving from `bmw::IPluginAppConnector` implementing the 37 methods ← **the MoCCA protocol; nothing shipped does it.**
4. build a `bmw::Bundle` whose `"pluginAppConnector"` entry holds that object as a `Variant` (`Variant::ObjectContainer<IPluginAppConnector*>`, as HmiMain does). INFERRED
5. `PluginApp app(d, BasicString(name), bundleA, bundleWithConnector)` @`0x9bac`, `app.start()` @`0xa71c`, then `app.setProperty(comp, prop, parcel)` → your slot `+0x74`. PROVEN (exports) / INFERRED.

**Step 3 is the blocker, and it is not a wrapper — it is the provider's wire protocol** (`CICROOT-MOCCA.md` §3–§6). What linking buys is everything *around* it, all exported (PROVEN): `Parcel` (`writeUInt16`/`readUInt16`/`writeData`/`readData`/`getRawData`), `StringEncoder`'s 12 codecs, `Message` (`Message(u32,Parcel const&)`, `setMap`, `getData`, `setDoneCallback`), `Dispatcher`/`Looper`/`Semaphore` timers, `Socket::connect`/`ServerSocket`, `DynamicLibrary::load`/`findSymbol`. Caveat: `Parcel`'s byte order and header layout sit inside `writeUInt16`/`readUInt16` and were **not** decoded here — linking inherits them, which argues *for* linking. PROVEN (entries exist) / UNKNOWN (byte layout).

## 6. Verdict

1. The component/plugin machinery is in **`libAppFramework.A.so`** (API) and **`libCoreFramework.A.so`** (runtime + wire primitives); `libbmwqkcp`, `libhmibidi`, `libhiddi`, `libfont`, `libcpp`, `libecpp-ne`, `libdspipc` carry none of it. **PROVEN**
2. **There is no linkable client.** The transport is an interface (`IPluginAppConnector`, 37 methods, all pure-virtual) whose only implementations here are `CLocalPluginAppConnector` (compiled *into* `HmiMain`) and `CMOSTHmiCommAdapter` (MOST). Neither is a library. **PROVEN**
3. Therefore the **MoCCA reimplementation is unavoidable**; T2's conclusion stands. What changes is scope: `Parcel`, `StringEncoder`, `Message`, `Dispatcher`, `Socket`, `DynamicLibrary` need not be rewritten. **INFERRED** (from PROVEN exports)
4. For `B29`: linking the frameworks makes our process speak the **HMI's** object model, not the provider's. Any connector we write must still translate `setProperty(0x00D8, prop, parcel)` into MoCCA frames (`CICROOT-MOCCA.md` §5). **INFERRED**

## 7. Corrections to older documents (their text is not edited here)

| doc | correction |
|---|---|
| `HMIMAIN-VIDEO-PATH.md` §3(b), `HMIMAIN-CLIENT-IDIOM.md` §1 ("`bmw::Message`, `Variant`, `DataTableBase`, `CSvcFunctionProxy` — all imported from libCoreFramework / libAppFramework / libhmibidi") | `libhmibidi.so` is **FriBidi** and exports no `bmw::` symbol. HmiMain's 125 `bmw::` imports resolve **53 AppFramework + 72 CoreFramework**, 0 from hmibidi; only 5 `fribidi_*` come from it. |
| `HMIMAIN-CLIENT-IDIOM.md` §3 ("`PluginApp::setProperty` … linkable from any process that links `libAppFramework`") | True but incomplete: usable only **with a `Bundle` carrying `"pluginAppConnector"`**; without a connector object `setProperty` dereferences null at `0xaf56`. |
| `PXY-VIDEO-SERVICE.md` §3 ("client transport is TCP via `bmw::Socket`/`ServerSocket` in `libCoreFramework`") | The *primitives* do exist there (`Socket::connect` @`0x1a4e8`, `ServerSocket::bind/accept`); right about the library, still unproven as the component path. |
