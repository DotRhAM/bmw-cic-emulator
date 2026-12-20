# CICROOT-TRANSPORT — the video-sink service in `CicHighEceUsaRoot`: endpoint, ids, payload

Date 2026-12-17. Offline static analysis only; nothing ran on the car. Labels: **PROVEN** = the
byte/instruction/import was read and is quoted; **INFERRED** = reasoning on top of that; **UNKNOWN** = not in
any artefact we read. (Requested as `ECEROOOT-TRANSPORT.md`; same document.)

Read with: `docs/PXY-VIDEO-SERVICE.md`, `docs/HMIMAIN-VIDEO-PATH.md`, `docs/DSP-WRITER-PLAN.md`.
Scratch: `$TMPDIR/opencode/ece/` (`carve.py`, `elf.py`, `calls.py`, `callers.py`, `xref2.py`, `dis.py`,
`diself.py`, `scanelfs.py`, `ifs.decompressed.img`, `CicHighEceUsaRoot.elf`, `root_ptload0.bin`).

---

## 0. Bottom line

| question | answer | label |
|---|---|---|
| Is the video service a TCP server? | **No.** `CicHighEceUsaRoot` imports no `bind`/`listen`/`accept` | **PROVEN** |
| Does it speak `bmw::Parcel`? | **No.** Zero `Parcel`/`bmw::` strings; it does not link `libCoreFramework`/`libAppFramework` | **PROVEN** |
| What is it, then? | A **MoCCA / HH-framework** component host: QNX resource manager + messaging + shared memory | **PROVEN** (imports, strings) |
| Endpoint host:port for video | **Not recoverable.** No literal path, port or address exists for it | **UNKNOWN** |
| Are the numeric ids for SetSource / BuildVideoConnection / StartVideo in the dump? | **No.** Methods are declared **by name**; ids are assigned at runtime | **PROVEN** (no id immediates near the names) |
| Parcel field order for those 3 ops | **Not recoverable, and not applicable** — the provider has no Parcel | **UNKNOWN** / **PROVEN** (absence) |
| Semantic equivalent found? | Yes: `startVideoGrabbing`, `requestStartVideoSource`, `buildVideoConnection(source,sink)` | **PROVEN** (method-name strings) |

The earlier model ("TCP + `bmw::Parcel`, handler pairs keyed on `(u32,u32)`") describes the **plugin** framework inside `HmiMain`, **not** the video provider. Two middleware stacks are on this unit.

---

## 1. Carve (TASK 1)

| property | value | label |
|---|---|---|
| source image | `private/dumps/flash-20261215/fs0p2.img`, 78,643,200 B | **PROVEN** |
| boot IFS | QNX IFS at image offset **0**, machine 42 (SH-4), stored 4,864,260, startup script @ 53,512 | **PROVEN** |
| decompressed IFS | **10,923,608 B** (LZO block stream) | **PROVEN** |
| ELF offset **in the decompressed IFS** | **5,025,528** = `0x4CAEF8` | **PROVEN** |
| exact ELF extent | **4,946,792 B** = `0x4B7B68` | **PROVEN** |
| the "4,952,064 B" in older notes | distance to the next file = `1209 × 4096`, i.e. extent **+ 5,272 zero bytes of padding** — not the extent | **PROVEN** |
| sha256 (4,946,792 B, exact) | `a3eb30d3d5b8c6e646fb9c0629e0aae15cf89a488fe864e5be8245d1360c7d4a` | **PROVEN** |
| `e_entry` / `e_type` / machine | `0x08048000` / 2 (EXEC) / 42 | **PROVEN** |
| PT_LOAD | `0x08040000` +4,613,188 and `0x084A7444` +333,604 | **PROVEN** |
| DT_NEEDED | `libm.so.2, libsocket.so.2, libasound.so.2, libgf.so.1, libimg.so.1, libecpp-ne.so.4, libc.so.2` — **no CoreFramework, no AppFramework** | **PROVEN** |
| symbol table | 474 UND, **1** defined (`sysconf`) — the binary is stripped of exports | **PROVEN** |
| cross-check vs `pxysvc/CicHighEceUsaRoot.elf` | the first 4,946,792 bytes are byte-identical; that file just carries the padding | **PROVEN** |

Consequence: every claim in `PXY-VIDEO-SERVICE.md` §3 treating this process as a `bmw::Parcel` peer is unsupported.
The framework it carries is **MoCCA** (`framework_core_oswrapper_*`, `CHBComponentRegistry`, `CHBMOSTDeviceProxy`, `CHBLogDevInfo`, `MOSTServiceBroker`).

---

## 2. The endpoint (TASK 2) — **not recoverable, and it is not a TCP socket**

### 2.1 Negative proof for TCP (counts are real `mov.l` loads of the PLT stub, from the full 2.27 M-line disassembly)

| import | call sites in `CicHighEceUsaRoot` | label |
|---|---|---|
| `bind`, `listen`, `accept` | **not imported at all** (0 of 474 UND) | **PROVEN** |
| `socket` | 3 — `0x82608d4`, `0x8260976`, `0x82ee100` | **PROVEN** |
| `connect` | 1 — `0x825ea64` | **PROVEN** |
| `send` / `recv` / `select` / `setsockopt` | 1 each — `0x8260ae0` / `0x8260cc4` / `0x825ede8`,`0x825fbc8` / `0x8260a2c` | **PROVEN** |

So the process can only ever be a socket **client**. The one `connect` sits in `CClientSocket::open()` at
**`0x825ec04`**, which `strtok_r`s its argument on `":"` and `strtol`s the tail into `this+48` — the
emitted log strings are `CClientSocket::Connect to %s:%d` and `CClientSocket::Connect failed to: %s:%d (%s)`.
The `host:port` string is a **caller-supplied parameter**, and no host literal exists in the binary: **the
address is runtime configuration**. `UNKNOWN`.

### 2.2 What the process actually publishes (PROVEN call sites, UNKNOWN path)

| primitive | call site | notes |
|---|---|---|
| `resmgr_attach` | **exactly one**: `0x813b9d6` | inside a generic `createResourceManager()` entered at `0x813b8a4`; `iofunc_func_init` at `0x813b964`; `dispatch_context_alloc` at `0x813b9f4`; `dispatch_create` `0x813b912`, `dispatch_block`/`dispatch_handler` `0x813ba8c`/`0x813ba9a` |
| `ChannelCreate` | `0x80751a6`, `0x807b304`, `0x818a680`, `0x82b99dc` (6 loads / 4 functions) | request channels |
| `MsgReceive` / `MsgSend` | `0x80781ec` / `0x8078248` (wrappers), `0x8074dc4` (`[timerServer]`) | `MsgReceive(chid,buf,len,0)` + EINTR retry; `MsgSend(coid,msg,len,reply,replylen)` |
| `MsgReply` | 12 sites | request/reply resource-manager shape |
| `shm_open` | **one**: `0x808cc22` | `CHBProcessContextBlock` (`0x83afa88`) shares per-process blocks via `/dev/shmem` (`0x83aefa0`) |

In `resmgr_attach(dpp, attr, path, file_type, flags, io_funcs, handle)` the code at `0x813b9d6` takes the
path from the config struct (`mov.l @(8,r14),r5` / `mov.l @r14,r6`), i.e. **the path is not a literal in
this function**. Its owner is the `CPOSIXDevice` layer (`CPOSIXDevice.cpp` @ `0x83f0220`; caller
`0x813b01e`). Separately, `sprintf(buf,"%s/%s.%s")` @ `0x807490a` → `open(path,0x109,0666)` @ `0x807491a`
builds a per-PID shmem file (`PID%d` @ `0x83af038`, `/dev/shmem` @ `0x83aefa0`), not the attach path.

The only `/srv`-shaped literal anywhere in the image is **`/srv/servicebroker` @ `0x83af640`**, plus the
command-line options `--dsiservicebroker=` and `--dsitrace=` (strings `0x83af6b4`, `0x83af6a8`).
Whether the root *attaches* that name or *opens* it is **UNKNOWN** — the string has no literal-pool
reference (it is used through a runtime-built pointer), so it cannot be tied to a call site statically.

**Verdict:** no TCP port, no `/srv/<Component>.<Provider>` path string, and no host address can be named
from this dump. What a client would have to *ask the running system* for is in §5.

### 2.3 The one component table that *is* recoverable (PROVEN)

`CicHighEceUsaRoot` initialises a static `{ void* obj; const char* "Component.Interface" }` array; the
video entries (stride 8, `obj` in `.bss` around `0x84b35xx`, name as quoted):

| entry | pair address | name string |
|---|---|---|
| connection master | `0x804d0a0` | `VideoConnectionMasterDevImpl.HBMOSTDevice` @ `0x83a8908` |
| **video sink** | `0x804d0a8` | `VideoSinkDevImpl.SPVideoSinkDTCCtrl` @ `0x83a8934` |
| " | `0x804d0b0` | `VideoSinkDevImpl.HBMOSTDevice` @ `0x83a8958` |
| " | `0x804d0b8` | `VideoSinkDevImpl.SGVideoManagementClient` @ `0x83a8978` |
| aux input | `0x804de18` | `AuxiliaryInputHDDFront.HBMOSTDevice` |
| management | `0x804d08c`–`0x804d09c` | `VideoManagementDevCtrl.{SGVideoManagement,SGVideoManagementAdmin,SGPersistencyClient}` |

The registration loop that consumes this table lives at `0x804c8xx–0x804cfxx`; it calls the registry
with **(object, name-string, index, index, 0,0,0,0)** — *names only, no numeric ids* (§3).

---

## 3. The dispatch table and the three operations (TASK 3)

### 3.1 How a method is addressed — by **name**, ids assigned at runtime

Every component declares its callable surface as a **"taste"** tree of `(component, method, description,
parameter…)` built by plain calls that pass **string literals**. Example, video sink, function at
**`0x81b7b10`** (calls at `0x81b7bbe`…`0x81b7d9e`):

| declared method | string |
|---|---|
| `processEventLogdev`, `processEventCSGVideoManagementNotificationEvent`, `makeVideoDisplayable`, `initMostProperties` | `0x84280a8` family; log: `makeVideoDisplayable successful - cid = %d, width = %d, height = %d` @ `0x8425264` |
| `setProperty`, `getProperty`, `requestInfo`, `setBrightness`, `setContrast`, `videoViewport`, `enableVideoDTC` | parameters named `brightness`, `contrast`, `videoviewport` |
| **`startVideoGrabbing` / `stopVideoGrabbing`** | `0x84282f0` / `0x84283fc` |
| **`requestStartVideoSource` / `requestStopVideoSource`** | registered in the same block (`0x81b7c72`, `0x81b7c84`) |

Connection master, function at **`0x81bfb30`**:

| declared method | string | parameters |
|---|---|---|
| **`buildVideoConnection`** | `0x842af78` | `source`, `sink` — `0x842b114`: *"BuildVideoConnection(source, sink) as in MOST"* |
| `removeVideoConnection` | `0x842af90` | `source`, `sink` |
| `processRequest`, `finishRequest`, `abortRequest`, `processSingleAck`, `routeVideoConnection`, `addToConnectionTable`, `sendListVideoConnection`, `setListVideoConnection` | `0x842af34`…`0x842aff0` | — |
| component type | `project_mostdev_collect_videoconnectionmaster_CPVideoConnectionMasterDevImpl` @ `0x842add4` | — |

**No numeric id is passed anywhere in these registration functions.** The only operands are (a) BSS
node pointers (`0x84bdd10`, `0x84bde30`, …), (b) the name strings, (c) description strings, (d) a small
constant `1` that marks a parameter entry. There is therefore **no `funcId` table for these three
operations in the binary**. **PROVEN** (every registration call in both taste functions read).

Ids are **assigned at run time**. Evidence: the framework's own strings
`Register observer to FctID 0x%x of DynamicFctID 0x%x` and `array window (funcId = 0x%x) was created …
tag: 0x%x, windowSize: %hu`; FuncIDs are 12-bit on this bus (`Adds a MOST filter … functionID 0x0 -
0xFFF`). **PROVEN** (strings) / **INFERRED** (that the video methods get dynamic ids).

### 3.2 The registry walk named in the brief

`CHBComponentRegistry::getComponentIndices: Interface "%s" not found!` @ `0x83adbfe` and
`Proxy requested for unknown component '%s'` @ `0x83ae024` **do** exist, but the first string has **no**
literal-pool reference at all and the second is referenced only from `0x80662f8`, inside the debug/logging
block (`framework_debugcomm_component_HBServices`, string `0x83addc0`). That block is the **debug**
interface (`HBDebug_sitrace_filters_add_byName`, `Adds a Service Interface trace filter.`), *not* the
request path. So `getComponentIndices` is real but is not usable as a static map: **it resolves names →
indices in RAM**.

Dispatch shape, as far as it is provable: a request arrives on a logical device (`CHBLogDevInfo`) carrying
a `FuncID`; the component's `processEventLogdev`/`procEv` switches on that `FuncID`
(`CGGenLogDevCtrl::procEv(): Unexp E FuncID 0x%04X`, `handleMostEvent_AbortAck(function id 0x%X)`).
The switch bodies are not associated with the id values statically. **PROVEN** (shape) / **UNKNOWN** (values).
---

## 4. Parcel field order (TASK 4)

| claim | label |
|---|---|
| `bmw::Parcel` / `StringEncoder` are **not present** in `CicHighEceUsaRoot` (0 occurrences of `Parcel`, `bmw::`) | **PROVEN** |
| they *are* present in `HmiMain` (141 `Parcel` strings) and in `libCoreFramework.A.so` (`Parcel::writeUInt16/32`, `writeData`, `writeBool`, `writeWString`, `readUInt32`, `size`; `StringEncoder::writeString/writeEncodedString/…`) | **PROVEN** |
| therefore the field order of SetSource/BuildVideoConnection/StartVideo **is not a Parcel layout at all** for this provider | **INFERRED** from the above |
| parameter *semantics* that are provable: `buildVideoConnection` takes two parameters named `source` and `sink`, both declared as parameter entries of the same kind (`mov #1,r7`), described as strings in the taste text | **PROVEN** (names/description) / **INFERRED** (that they are strings) |
| the on-the-wire framing for those parameters — **UNKNOWN**. It is the MoCCA `CHBLogDevInfo` + "array window" (`tag`, `windowSize`) scheme, whose header/field order is not recoverable from the code we can reach | **UNKNOWN** |

The Parcel/`Dispatcher` `(uint32,uint32)` handler key from `libAppFramework.A.so` (`bmw::PluginApp::addHandler(uint,uint,Delegate<bool(const Parcel&)>)`) belongs to the **plugin** stack: a plausible way to talk to **`HmiMain`**, not to the video sink. **PROVEN** (export) / **INFERRED** (scope).

Side result that corrects `PXY-VIDEO-SERVICE.md` §2: **`HmiMain` itself is the socket server**, not a client of
one. Its own socket class occupies `0x8d6d2a6…0x8d6d802` with `socket`, `setsockopt` (11), `bind` (`0x8d6d486`),
`listen` (`0x8d69814`, backlog `mov #5,r5`), `accept` (`0x8d6d62c`), `connect` (`0x8d6d708`), `select`, `recv`,
`send`. The **port is an argument**, not a literal. **PROVEN** (sites) / **UNKNOWN** (port).

---

## 5. What a minimal client would have to send

| step | what it needs | status |
|---|---|---|
| 1. Reach the provider | the runtime registry-assigned **device path** (attached at `0x813b9d6`) and/or the **servicebroker** endpoint | **UNKNOWN** |
| 2. Talk the framework | a MoCCA peer: `CHBLogDevInfo` request with `FuncID` + typed parameters, resource-manager `MsgSend`/reply, shmem context block | the transport exists only as stripped code; no client library is in this dump |
| 3. Address the sink | instance index for `VideoSinkDevImpl.SPVideoSinkDTCCtrl` / `VideoConnectionMasterDevImpl.HBMOSTDevice` | **UNKNOWN** (runtime) |
| 4. Issue the ops | `requestStartVideoSource` (or `setProperty CurrentVideoSource`), `VideoSink.startVideoGrabbing`, `VideoConnectionMaster.buildVideoConnection(source,sink)` | names **PROVEN**, ids **UNKNOWN** |
| 5. Authorise | the registry refuses unknown components (`Proxy requested for unknown component '%s'`) | **PROVEN** (string) |

**Conclusion: a from-scratch byte-exact client cannot be written from this dump** — nothing here supports
inventing a port, a path, a FuncID or a field order. Two routes do *not* need any of it and both are already
evidenced: (a) the display plane (`lmgrShowDisplayables({28})`, per-CID alpha — `HMIMAIN-VIDEO-PATH.md` §3(a));
(b) the vcap input (`gf_vcap_set_input_source(1)` = DSP642 — `PXY-VIDEO-SERVICE.md` §7 option C).

---

## 6. What is still missing, and the cheapest way to settle each

| missing fact | what would settle it | cost |
|---|---|---|
| registry ids for the three ops | **runtime trace**: start `CicHighEceUsaRoot` with `--dsitrace=<file>` / `MOCCA_DSITRACE`, or call `HBDebug_sitrace_filters_add_byName(component, interface)`; the framework logs `%s -> %s: request%s ,#%X` — i.e. **name → numeric id, per request** | one on-car run of the existing binary, no rebuild |
| the device path | same trace, or `ls /srv` / `ls /dev` on the unit (`resmgr_attach` names are visible there) | one shell command |
| the request framing | a `--dsitrace` capture of one `buildVideoConnection` produces the exact byte run to replay | same run |
| whether the sink is even reachable cross-process | `pidin` + `ls /srv`; if the sink has no `/srv` node it is **in-process only** and route (a)/(b) is the only option | one shell command |

**Single most useful next step:** capture a `--dsitrace`/`MOCCA_DSITRACE` trace of one AA video start on the car.
It is a config flag on the vendor binary, prints the numeric ids at the moment of use, and converts every
`UNKNOWN` in §3–§4 into a `PROVEN` row — with no code of ours on the unit.

---

## 7. Evidence index (scratch)

| artefact | content |
|---|---|
| `ece/CicHighEceUsaRoot.elf` | 4,946,792 B carve, sha256 `a3eb30d3…c7d4a`; `ece/ifs.decompressed.img` 10,923,608 B, ELF @ `0x4CAEF8` |
| `ece/carve.py`, `elf.py`, `calls.py`, `callers.py`, `xref2.py` | carve + section-header-less ELF reader (dynsym/PLT/LIT), import call census, caller finder, two-level string xref |
| `ece/dis.py`, `diself.py`, `scanelfs.py` | annotated SH-4 disassembly via container `sh4qnx`; ELF/NEEDED/LISTEN sweep of `fs0p2`; full disassembly `/work/l0.dis` (2,274,732 lines, `--adjust-vma=0x8040000`) |
