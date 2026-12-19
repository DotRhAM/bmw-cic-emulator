# PXY-VIDEO-SERVICE — who serves `CPxyVideoSink`, and what a native client needs

Date 2026-12-17. Static analysis only. Nothing ran on the car. Labels: **PROVEN** = byte/instruction read
and quoted; **INFERRED** = reasoned from that; **UNKNOWN** = not in any artefact we read.

Scratch: `$TMPDIR/opencode/pxysvc/` (`mem.py`, `rootmem.py`, `rela.py`, `extract.py`, `libCoreFramework.A.so`,
`CicHighEceUsaRoot.elf`, `dev-videoctrl`, `videoctrl-L6.cfg`) plus `$TMPDIR/opencode/hmivideo/*`.

Inputs: `private/dumps/flash-20261215/fs0p2.img` (incl. its LZO boot IFS), `private/dumps/CICDUMP-20261215-1321/info/pidin.txt`,
**`private/dumps/lib-20261215/lib/dll/`** — this last one matters (see §5 correction).

---

## 1. Bottom line

| question | answer | label |
|---|---|---|
| Is the service connection established inside `HmiMain`? | **No.** HmiMain never does IPC on the video path | PROVEN |
| What is the client transport? | **TCP sockets via `bmw::Socket` / `bmw::ServerSocket` in `libCoreFramework.A.so`**, payload = `bmw::Parcel` | PROVEN (library) / INFERRED (used by video) |
| Does that library exist in the dump? | **Yes** — `private/dumps/lib-20261215/lib/dll/libCoreFramework.A.so` (122,880 B), `libAppFramework.A.so` (69,632 B) | PROVEN |
| Where is the provider side? | `usr/HBproject/CicHighEceUsaRoot` in the boot IFS, 4,952,064 B — runs as **PID 14** | PROVEN |
| Service names | `VideoSinkDevImpl.<provider>`, `VideoConnectionMasterDevImpl.<provider>`, `AuxiliaryInputIBAFront.<provider>` (dotted registry strings) | PROVEN (strings) / INFERRED (that these are the wire names) |
| Exact message layout of SetSource / BuildVideoConnection / StartVideo | **not recovered** — see §4 | UNKNOWN |

## 2. Client side — what `HmiMain` actually contains

Image `fs0p2.img@0x02989000`, extent 19,604,384 B, ELF32 LE SH-4, base `0x08040000`.

### 2.1 Complete IPC census (PROVEN)

`DT_JMPREL` = 396 `R_SH_JMP_SLOT` entries. Resolved call sites for every IPC-capable import:

| import | call sites | where |
|---|---|---|
| `name_open` | 2 — `0x8d0c0b0`, `0x8d0c102` | `CGMTPQNXChannelClient` (platform service) |
| `name_close` | 2 — `0x8d0bfa0`, `0x8d0bfd8` | same class |
| `MsgSend_r` | 2 — `0x8d0c21c`, `0x8d0c34e` | same class |
| `MsgSendv_r` | imported, 0 call sites | — |
| `ConnectAttach`, `MsgSend`, `MsgReceive`, `ChannelCreate`, `Pulse*`, `resmgr_*` | **not imported at all** | — |
| `devctl` | 1 — `0x821ef96` | `/proc/<name>/as` + `DCMD_PROC_MAPINFO` (272 B) |

The one `name_open` name is **not a literal**: `0x8d0c0ac  mov.l @(12,r10),r4 ; 0x8d0c0b0  name_open(r4,0)`
— the name is member `this+12`, set by its caller (`CSvcPlatformHB`). **PROVEN**

Consequence: the video proxy path issues **no syscall at all**; the proxy→service glue is in a library.

### 2.2 The three proxy classes (PROVEN anchors)

`CPxyVideoSink` / `CPxyVideoConnectionMaster` / `CPxyAuxiliaryInput` export their **vtable, typeinfo,
`CLASSINFO`, `FACTORY` and per-variant `m_FactoryInstID_*` symbols** (sizes: CLASSINFO **4 B**, FACTORY **8 B**,
`m_FactoryInstID_*` **20 B**). Those symbols are the only way the framework can find the classes at run time —
`libCoreFramework` imports `dlopen`/`dlsym`. **INFERRED** (mechanism) / PROVEN (sizes, exports, imports).

| class | constructor (real entry) | class id passed to base ctor | class id literal | vptr slot → vtable |
|---|---|---|---|---|
| `CPxyVideoSink` | `0x08ce31c4` | **`0x00D8`** | `0x8ce32e4` (`mov.w …,r5` @ `0x8ce31d6`) | `0x9268ccc` → `_ZTV13CPxyVideoSink` |
| `CPxyVideoConnectionMaster` | `0x08ce1208` | **`0x00D7`** | `0x8ce1298` (`mov.w` @ `0x8ce121a`) | `0x9267d90` → `_ZTV25CPxyVideoConnectionMaster` |
| `CPxyAuxiliaryInput` | **not localised** (see below) | — | — | `_ZTV18CPxyAuxiliaryInput` = `0x09208810` |

Base Pxy ctor = **`0x08d0c5e0`** (`this`, `classId`, `0`); the sink ctor ends with
`call 0x08d16fb4` with delay slot `mov #41,r5` (**INFERRED**: property-count/class registration). **PROVEN**
(entry, callee, immediate)

Sink property sub-objects are constructed contiguously at `sink+0x6c8 … +0x1010` (19 objects);
`CPxyVideoSink::CCurrentVideoSource` ctor = **`0x08ce2e8c`** at `sink+0xc80`. **PROVEN**

`CPxyAuxiliaryInput`: the blueprint's `0x08b64d18` is **mid-function** (bytes there are
`mov.l 0x8b64e10,r1 ; bsrf r1 ; mov #5,r5`), so it is not a ctor; its ctor was not localised in this pass.

### 2.3 What the property setter does (PROVEN, local-only)

`CCurrentVideoSource::onEvent` `0x08ce4db4` dispatches on a byte at `prop+8` (12 / 15), calls the shared Pxy
core (`0x8d1b120`, `0x8d1f5d8`, `0x8d1b978`, `0x8d1a704`, `0x8d1b858`), and copies words at `prop+0x80`.
No IPC, no devctl, no `lmgr*`/`gf_*`. Pure record mutation. **PROVEN**

---

## 3. The transport library that *is* in the dump

`private/dumps/lib-20261215/lib/dll/libCoreFramework.A.so` — 122,880 B, ELF32 LE SH-4, `NEEDED: libc.so.2 libm.so.2
libsocket.so.2 libecpp-ne.so.4`. **PROVEN**

| fact | evidence |
|---|---|
| it is a **socket** RPC library, not QNX messaging | imports: `socket bind listen accept connect send recv select inet_addr htonl/htons`, plus `open/read/write`, `dlopen/dlsym`; **no** `MsgSend`/`MsgReceive`/`name_open`/`ConnectAttach` |
| endpoint is host+port | exports `bmw::Socket::connect(const char*, short)` (`0x1a4f8`), `bmw::ServerSocket(uint16)` / `(uint16,uint32)` (`0x1a2ff`,`0x1a2f4`), `bmw::SocketSupervisor` |
| payload is a typed serializer | `bmw::Parcel` — `writeUInt16/32`, `writeData`, `writeBool`, `writeWString`, `readUInt32`, `size`, ctors `(void)`, `(int)`, `(const uchar*,uint)`, `(bool)`, `(uint16)` |
| there is a request loop | `bmw::Dispatcher(uint,uint)` (`0x167a8`), `pushLooper/popLooper`, `scheduleHandler`, `getNextTimeout` |
| the *handler key is a pair of u32* | `libAppFramework.A.so` exports `bmw::PluginApp::addHandler(uint,uint,Delegate<bool(const Parcel&)>)` and `invokeDataUpdate(uint,const Parcel&)` |

**INFERRED**: the framework addresses requests as `(uint32 componentId, uint32 eventId)` + `Parcel` body over
one TCP connection; `libCoreFramework` contains **no** `Proxy`/`Pxy`/`Component`/`Registry` symbol, so the
mapping "`CPxyVideoSink` class id `0xD8` → component name" is *not* in the libraries HmiMain links.

## 4. Provider side — who owns the service

### 4.1 Owning process (PROVEN)

`usr/HBproject/CicHighEceUsaRoot` from the boot IFS: offset **5,025,528**, size **4,952,064 B**, ELF32 SH-4,
entry `0x08048000`. It is a real message-passing/resource-manager host: imports `ChannelCreate`,
`MsgReceive`, `MsgSend`, `MsgSendPulse`, `MsgReply`, `resmgr_attach`, `dispatch_create/handler`, `devctl(v)`,
`iofunc_*`. Running instance: `pidin` → **PID 14** `/CicHighEceUsaRoot`. **PROVEN**

### 4.2 Service-name strings — static binding table (PROVEN)

A static array of `{ void* obj; const char* "Component.Provider" }` pairs spans `0x804cfe0 … 0x804d0bc`
(reached from `0x804d004`, `0x804d0a4`, `0x804de48`). The video-relevant entries, verbatim:

| entry | string | table slot |
|---|---|---|
| provider group | `VideoManagementDevCtrl.SGVideoManagement` | `0x804d08c` |
| " | `VideoManagementDevCtrl.SGVideoManagementAdmin` | `0x804d094` |
| " | `VideoManagementDevCtrl.SGPersistencyClient` | `0x804d09c` |
| **connection master** | `VideoConnectionMasterDevImpl.HBMOSTDevice` | `0x804d0a4` |
| **video sink** | `VideoSinkDevImpl.SPVideoSinkDTCCtrl` | `0x804d0ac` |
| " | `VideoSinkDevImpl.HBMOSTDevice` | `0x804d0b4` |
| " | `VideoSinkDevImpl.SGVideoManagementClient` | `0x804d0bc` |
| **aux input** | `AuxiliaryInputIBAFront.HBMOSTDevice` / `.SGPersistencyClient` | `0x804de48` / `0x804de50` |
| also present | `VideoSwitchDevImpl.HBMOSTDevice`, `EarlyVideoControlDevImpl.HBMOSTDevice` | in `strings` |

Framework log strings in the same binary confirm the model: `CHBComponentRegistry::getComponentIndices:
Interface "%s" not found!` (`0x83adbe8`), `Proxy requested for unknown component '%s'` (`0x83ae024`),
`Component %s did not install its interface %s `, `%s -> %s: request%s ,#%X` (`0x83addf8`). **PROVEN**

### 4.3 Address scheme (PROVEN)

In the same binary: `sprintf(buf,"%s/%s.%s", …)` at `0x807490a`, then the produced string is opened with
`open(path, 0x109, 0666)` (`0x807491a`, `open` stub `0x80467bc`). The namespace string
**`/srv/servicebroker`** lives at `0x83af640` and is referenced from data `0x84aaf74`. **PROVEN**
INFERRED: registered endpoint = `/srv/<Component>.<Provider>`, e.g.
`/srv/VideoSinkDevImpl.SPVideoSinkDTCCtrl`.

### 4.4 Message shape — **not recovered**

| what is known | label |
|---|---|
| `MsgReceive(chid, buf, size, 0)` at `0x80781ec`; `MsgSend(coid, msg, size, reply, replySize)` at `0x8078248` — synchronous request/reply with caller-supplied reply size | PROVEN |
| a second loop receives a fixed **28-byte** header and dispatches on a word at `msg+8` against a 28-byte-stride table (`0x8074dc4`) — but that loop is the `[timerServer]` wait-list, *not* the video dispatch | PROVEN (code) / inference limited |
| field order, event ids and parcel layout for `SetSource` / `BuildVideoConnection` / `StartVideo` | **UNKNOWN — not recovered** |

The marshalling for these three ops is **not in `HmiMain`** (no Parcel calls in the proxy region, §2.3) and
**not in `libCoreFramework`** (no `Pxy`/`Proxy`/`Component` symbols). Where the proxy records become a
`Parcel` was not located. What would settle it: (a) disassemble the `CicHighEceUsaRoot` registry-init routine
that walks `0x804cfe0` (it assigns the interface ids) and the handler table behind
`CHBComponentRegistry::getComponentIndices`; (b) find the writer of `CPxyVideoSink::CLASSINFO`
(`_ZN13CPxyVideoSink9CLASSINFOE`, 4 B) — that code is what binds class id `0xD8` to a component name.

---

## 5. Correction to an existing doc

`docs/HMIMAIN-VIDEO-PATH.md` §3(b) says the framework libraries "exist in `fs0p2` (0 files)". That is true for
`fs0p2.img` only. `private/dumps/lib-20261215/lib/dll/` **does** contain `libCoreFramework.A.so`,
`libAppFramework.A.so` and `libhmibidi.so`. The transport is therefore *analysable offline*; the earlier
"outside the dump" conclusion should be read as "outside `fs0p2`". **PROVEN**

`libecpp-ne.so.4` (also in the IFS, 114,688 B) is **not** the framework — it is QNX's no-exception C++ runtime
(all `__cxa_*`/`_Unwind_SjLj_*`/iostreams, zero IPC imports). Do not spend time on it. **PROVEN**

## 6. Process map (from `private/dumps/CICDUMP-20261215-1321/info/pidin.txt`)

| PID | process | relevance |
|---|---|---|
| 14 | `/CicHighEceUsaRoot` | **hosts the video provider components** (§4) |
| 17 | `/sbin/io-display` | graphics driver (`devctl` class 5) that composes CID 28 |
| 18 | `/bin/layermanager` | CID/opacity/show-list server |
| 19 | `/bin/dev-videoctrl` | **vcap client** — `gf_vcap_set_input_source`, `gf_vcap_update`, `gf_vcap_enable`; config `/etc/videoctrl-L6.cfg` (VCAP input 0 = 7180 VIP, **input 1 = DSP642**) |
| 28 | `/bin/dev-dspipc` | DM642 loader/streamer |
| 12328 | `/sbin/srv-dvdplayer` | DVD player service (links `libmmedia/aoi/dspipc`) |
| 45102 | `/usr/Hmi/bin/HmiMain` | the AA plugin's host; **pure client** |

---

## 7. What a native client would need

| option | needs | status |
|---|---|---|
| **A. Speak the Pxy service directly** | endpoint host/port, `(componentId, eventId)` values, `Parcel` field order for the three ops | **blocked** — §4.4; all three facts are still missing |
| **B. Reuse `libCoreFramework.A.so` + the proxy class machinery** | link `libCoreFramework`/`libAppFramework`, export your own `CLASSINFO`/`FACTORY`, register via `bmw::PluginApp::addHandler`; still needs the registry's component ids | plausible (`libAppFramework` is the plugin API) but **UNTESTED** |
| **C. Bypass Pxy: drive vcap** | `/dev/videoctrl` + `gf_vcap_set_input_source(1)` + `gf_vcap_update` | the sibling-API route of `HMIMAIN-VIDEO-PATH.md §4`; PROVEN that `dev-videoctrl` is a vcap client, **UNTESTED** on car |
| **D. Bypass Pxy: drive the layer** | `lmgrShowDisplayables({28})`, per-CID alpha | already covered by `LMGR-SERVER-FINDINGS.md`; independent of §A–C |

Any client must reproduce the framework's **registration** as well as its requests: the provider resolves a
request by component/interface name (§4.2) and refuses unknown ones.

---

## 8. Evidence index

| artefact | content |
|---|---|
| `pxysvc/libCoreFramework.A.so` | 122,880 B, socket/Parcel/Dispatcher library — imports & exports quoted in §3 |
| `pxysvc/CicHighEceUsaRoot.elf` | 4,952,064 B, IFS off 5,025,528 — table `0x804cfe0…0x804d0bc`, `%s/%s.%s` @ `0x807490a`, `/srv/servicebroker` @ `0x83af640` |
| `pxysvc/dev-videoctrl`, `videoctrl-L6.cfg` | vcap client + hardware map (VCAP input 1 = DSP642) |
| `pxysvc/libecpp-ne.so.4` | QNX C++ runtime — checked, excluded |
| `hmivideo/HmiMain.elf` | client side: ctors, class ids `0xD7/0xD8`, IPC census |
| scanners | `mem.py rootmem.py rela.py extract.py plt_root.py dr.py` (+ `hmivideo/dis2.py`)|
