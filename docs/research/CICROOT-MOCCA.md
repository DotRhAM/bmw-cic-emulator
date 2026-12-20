# CICROOT-MOCCA — the component host: endpoint, dispatch, registry, video handlers

Date 2026-12-17. Offline static analysis; nothing ran on the car. Extends `CICROOT-TRANSPORT.md`
(carve, imports, taste tables) and answers the campaign questions T1 asks. Labels: **PROVEN** = the
instruction/byte is quoted with an address; **INFERRED** = reasoning on top of quoted evidence;
**UNKNOWN** = not in the artefact. Artifacts: `analysis/cicroot/` (`README.md` there has the
regeneration command per file). Scratch: `$TMPDIR/opencode/cicroot/`.

---

## 0. Bottom line

| question | answer | label |
|---|---|---|
| Carve reproduces the campaign hash? | **yes** — 4,946,792 B at IFS `0x4CAEF8`, sha256 `a3eb30d3…c7d4a` | **PROVEN** |
| Is there a `/srv/<Comp>.<Iface>` or `/dev/…` path for the video components? | **no such literal anywhere.** The one resmgr path is a **function argument**, defined by the component's *manifest mountpoint* | **PROVEN** (absence) |
| Can a client enumerate / query bindings by name? | **yes in principle** (by-name lookup + a debug interface that takes strings), but the query message layout is a MoCCA event in a shared transfer area, serialized by generated code | **PROVEN** / **UNKNOWN** |
| Are function ids derivable by name? | the name→id table is built at run time; id = dense registration index (`count-1`) | **PROVEN** mechanism |
| `buildVideoConnection` / `removeVideoConnection` argument layouts? | **yes**: `(u8 source, u8 sink, u64 sessionHandle)`; taste documents `source`,`sink` as MOST esource/esink | **PROVEN** |
| `startVideoGrabbing` / `stopVideoGrabbing`? | **yes**: one parameter, `ESink` = `0x01 HU`, `0x02 RSE_left`, `0x03 RSE_right` | **PROVEN** |
| Byte-level client recipe? | **no** — two needed facts are runtime-only (endpoint path, deserializer table). See §6 | — |

---

## 1. Carve check (read-only re-derivation)

| fact | value | label |
|---|---|---|
| boot IFS | offset 0 of `fs0p2.img`, machine 42 (SH-4), LZO block stream, decompresses to **10,923,608 B** | **PROVEN** |
| ELF | at **5,025,528 = 0x4CAEF8**, `e_entry 0x08048000`, extent **4,946,792 B = 0x4B7B68** | **PROVEN** |
| sha256 of the exact extent | `a3eb30d3d5b8c6e646fb9c0629e0aae15cf89a488fe864e5be8245d1360c7d4a` — **matches the campaign** | **PROVEN** |
| padding after extent | next IFS object starts at 4,952,064 = extent + 5,272 zero bytes (not part of the file) | **PROVEN** |
| PT_LOADs | `0x8040000 + 4,613,188` (code+rodata) and `0x84A7444 + 333,604` (.data) | **PROVEN** |

---

## 2. The resmgr path — it is a runtime parameter, not a literal (TASK 1)

Chain, all **PROVEN** by the instructions at the stated addresses:

1. `resmgr_attach` has **exactly one call site in the binary**: **`0x813b9d6`** (`mov.l 0x813ba68,r0 ; jsr @r0`), inside a helper entered at **`0x813b8a4`**.
2. Setup at the call: `r4 = *(obj+20)` = the `dispatch_t` from `dispatch_create` (**`0x813b912`**, stored `0x813b91a`); `r5 = local+8` (`iofunc_attr_t`, zeroed `0x813b8d6`); **`r6 = local+0` = the helper's 2nd argument** (`mov.l r5,@r14` `0x813b8c4`, reloaded `mov.l @r14,r6` `0x813b9ea`); `r7 = 0` = file_type; stack = flags `0x0300` (pool `0x813ba48`), io-funcs (`local+12`), handle (`local+16`).
3. That helper is called from **exactly one site, `0x813b01e`**, inside **`CPOSIXDevice::connectOpen`** (entry **`0x813ad2c`**), where `r9 = r5` (`mov r5,r9` `0x813ad58`) — so the path is `connectOpen`'s **own 2nd parameter** — and `r5 = r9` at `0x813b014`.
4. `connectOpen` logs it: `CPosixDevice::connectOpen():Path to open %s` (**`0x83f0260`**, loaded `0x813ada8`); `…Resmgr_AddDirectoryEntry failed` is at **`0x83f0400`**.
5. `connectOpen` has **no direct caller** — no literal-pool slot anywhere holds `0x813ad2c` (**PROVEN**, exhaustive scan). It is reachable only through the object's method table **`0x83f0204`** (first entry `0x0813ad2c`, then `0x0813a510`, `0x0813aa8c`, `0x0813a8b0`, `0x0813a6bc`, `0x0813a230`, `0x08139278`, then `CPOSIXDevice.cpp`). **INFERRED:** the framework supplies the path when it instantiates the device.
6. The path is the component's **manifest mountpoint**: `CHBComponentInfo::getMountPoint` (debug name `0x83ae3b4`, used `0x806a46a`) logs `No mountpoint %s defined in manifest of component %s` (**`0x83ae334`**, used `0x806a4b4`).

No path can be named offline:

| claim | label |
|---|---|
| the decompressed boot IFS contains `manifest` **once**, inside that error string only; no `*.manifest` file name exists in the IFS | **PROVEN** |
| no `/srv/<Component>.<Interface>` literal exists (the only `/srv` literal is **`/srv/servicebroker` `0x83af640`**) | **PROVEN** |
| the other device-ish literals are trace/persistency only (`/dev/mv2trace/register` `0x83ada54`, `/dev/shmem` `0x83aefa0`, `/mnt/HBpersistence/normal` `0x83eea6c`) — none is a component endpoint | **PROVEN** |

**Verdict:** at most one attach, with a run-time path; the name a client would `open()` is **not
recoverable from the dump** but is printed verbatim by `connectOpen` (item 4). Whether *any* device is
instantiated in this build is **UNKNOWN** (that one attach sits in a function with no static caller).

---

## 3. The dispatch loop and how a method NAME becomes an id (TASK 2)

### 3.1 Two transports exist; only one carries component requests

| primitive | call sites | label |
|---|---|---|
| `MsgReceive` (`0x8047568`) | **two only**: `0x8074dc4` and the wrapper `0x80781ec` | **PROVEN** |
| `MsgSend` (`0x8047cf4`) | **one only**: inside the wrapper `0x8078248` | **PROVEN** |
| the wrapper pair `0x80781ec`/`0x8078248` | **referenced by nobody** — no pool slot or data word in either PT_LOAD holds either address: dead code | **PROVEN** |
| `dispatch_create` / `dispatch_context_alloc` / `dispatch_block` / `dispatch_handler` | `0x813b912` / `0x813b9f4` / `0x813ba8c` / `0x813ba9a` | **PROVEN** |
| `resmgr` pump (entry `0x813ba74`) | `ctp=dispatch_block(dpp); if(!ctp) return 0; rc=dispatch_handler(dpp,ctp); this->ctp=ctp; return rc>=0;` | **PROVEN** |
| io handlers in the funcs table | two pointers written at `0x813b95e`/`0x813b960` into the struct at `obj+K+40`/`+44`: `0x813b264` (32-byte OCB allocator, `CPOSIXInterface.cpp`) and `0x813b250` (tail-jump `0x8074198`) | **PROVEN** (writes) |

So the `MsgReceive`/`MsgSend` wrappers in `CICROOT-TRANSPORT.md` §2.2 are **dead in this build**, and
the pump is a normal single-threaded QNX loop — no static evidence puts a device behind it (§2).

### 3.2 The live component path: doorbell + shared "transfer area"

| fact | evidence | label |
|---|---|---|
| receiver thread | `CHBReceiverThread.cpp` `0x83ae638`; `run` registered at `0x83ae768` (used at `0x806c26c`) | **PROVEN** |
| the message is only a doorbell: the receiver replies immediately | `MsgReply(rcvid,0,0,0)` at `0x806c0d8`; on error `MsgReply(rcvid,1,0,0)` at `0x806c124` | **PROVEN** |
| the payload is a per-process "transfer area", not the message body | `CHBReceiverThread: cannot find transfer area for process %d or deserialization function` `0x83ae650` (used `0x806c114`) | **PROVEN** |
| deserialization is by numeric id through a function table | `Could not find deserialization function for id %i` `0x83ae604` (used `0x806c0a6`); the table is at **`0x84aaad4`**, indexed `id<<2` (`shll2` `0x806c0c6`, load `0x806c0ca`), function pointer called at `0x806c0f2` | **PROVEN** |
| sender side | `CHBSenderThread.cpp` `0x83ae544`, `sendEvent` `0x83ae5dc`; `CHBSenderThread: transfer denied` `0x83ae558` | **PROVEN** |

**INFERRED:** the `(componentId, functionId)` pair is a field *inside* the deserialized event, not a
QNX header field. The QNX `msg_t` therefore carries only a channel/transfer-area selector.

### 3.3 Name → id: dense sequence numbers, assigned at registration

Every method's "taste" node is 16 bytes, built by one of four routines (**PROVEN** stores):

| routine | semantics |
|---|---|
| **`0x806fefc(node, parent, name)`** / **`0x806ff4c(node, parent, name, u8)`** | `node+0 = parent`, `node+4 = name`, `node+8/+9/+10` = flags (`0x806ff0a`–`0x806ff2c`; the 4-arg form stores the byte at `node+8`, `0x806ff5a`) |
| **`0x8072ac0(node, owner, name, description)`** | same stores (`0x8072ace`–`0x8072ae8`); for implementations `owner` is a **code pointer** (e.g. `0x81b6ccc` for `startvideograbbing`) — role **INFERRED** (predicate/dispatcher) |
| **`0x807203c(node, parentNode, paramName, 1)`** | adds a parameter under a method node |
| `0x806ffcc(dst,node,len)` | builds `"<parent>_<name>"` (`strcpy`/`strcat`, separator `"_"` `0x83aea28`) |

The **id** is assigned at the end of every builder by **`0x808c6cc(registry,node)`**: insert the node
(`0x8066fa4`), then `r1 = registry->count; r1 += -1; return (u16)r1` — `0x808c6e4`–`0x808c6ec`
(**PROVEN**); the result is stored into `node+12`.

So ids are **dense insertion indices in declaration order**, not hashes and not compile-time
constants — consistent with `CICROOT-TRANSPORT.md` §3.1 and with the 12-bit `FuncID`
(`functionID 0x0 - 0xFFF`). **INFERRED:** `node+12` is what the dispatcher compares, i.e. the FuncID.
The video tables are in `analysis/cicroot/taste_vs.txt` / `taste_cm.txt`; the *names* are the only
stable identifier in the dump.

---

## 4. The registry: can a client enumerate or query bindings by name? (TASK 3)

The registry is an in-RAM table of **32-byte entries** (`shld #5` at `0x8061e2e`, `0x806274e`):

| offset | field | label |
|---|---|---|
| +0 | `char*` `"Component.Interface"` (dotted; compared by the part after the last `.`: `strrchr(c,'.')+1` at `0x806275e`, `strcmp` at `0x8062770`) | **PROVEN** |
| +4 | reference/owner pointer | **INFERRED** |
| +8 | `u16` index (matched against a request field: `mov.w @r9,r1` `0x8062752`) | **PROVEN** (field), **INFERRED** (meaning) |
| +12 | `u32` component id (matched against a request field: `mov.l @(12,r8),r1` `0x8062746`; returned by the by-name lookup `0x8061e8e`) | **PROVEN** |

| facility | evidence | label |
|---|---|---|
| by-name lookup returns the `u32` at `+12` | `0x8061e4c`–`0x8061e90` | **PROVEN** |
| `CHBComponentRegistry::getComponentIndices` exists and reports misses | string `0x83adbe8` `… Interface "%s" not found!`, used at `0x80654e0` | **PROVEN** |
| a **debug service interface** exposes name-based lookup: `framework_debugcomm_component_HBServices` (`0x83ade24`) with methods `trace` (`0x83ade50`), `HBDebug_sitrace_filters_add_byName(componentName, interfaceName, callID)` (`0x83ade58`, params `0x83adea4`/`0x83adeb4`/`0x83adec4`), `…_add_byId(threadID, componentID, …)` (`0x83adecc`, params `0x83adef0`/`0x83adefc`), `…_remove_byName`, `…_remove_byId`, `…_remove_all` | **PROVEN** |
| enumeration exists as a debug dump: `Component Name: \|     Reference \| ComonentID` (`0x83adfe0`) + `" %s    %x    %x \n"` (`0x83ae010`), both used at `0x8065bf6`/`0x8065c50` in `CHBProxyMux.cpp` | **PROVEN** |
| the **message shape** of such a query | it is a `CHBServiceRequestEvent` deserialized from the transfer area (§3.2), i.e. generated serializer output | **UNKNOWN** |

**Answer to the `getComponentIndices` question:** the host *can* resolve a fully-qualified
`"Component.Interface"` name to ids, and it exposes that ability through a debug interface whose
parameters are **strings** (`componentName`, `interfaceName`). But that interface's `callID` argument
is a *trace* selector, not a returned FuncID (**INFERRED** from the parameter names and the
"Adds a Service Interface trace filter." description `0x83ade7c`), and the request encoding for it is
not recoverable here.

---

## 5. The video handlers (TASK 4)

### 5.1 What the taste declares (this is the wire contract)

**Connection master** (`0x81bfb30`): method node **`0x84bde7c`**

| method | string | description | params |
|---|---|---|---|
| `buildVideoConnection` | `0x842af78` | `BuildVideoConnection(source, sink) as in MOST` **`0x842b0d4`** | `source` `0x842b104`, `sink` `0x842b10c` (nodes `0x84bde6c`, `0x84bde5c`) |
| `removeVideoConnection` | `0x842af90` | `removeVideoConnection(source, sink) as in MOST` **`0x842b114`** | `source`, `sink` (nodes `0x84bde30`, …) |

**Video sink** (`0x81b7b10`):

| method | description string (verbatim) | label |
|---|---|---|
| `startVideoGrabbing` | `Start Video Grabbing. param = ESink [HU=0x01; RSE_left=0x02; RSE_right=0x03]` **`0x84283ac`** (bound at `0x81b7d1e`) | **PROVEN** |
| `stopVideoGrabbing` | `Stop Video Grabbing. param = ESink [HU=0x01; RSE_left=0x02; RSE_right=0x03]` **`0x8428430`** (bound at `0x81b7d32`) | **PROVEN** |
| `enableVideoDTC` | `Enable/Disable Video DTC writing for the HU Video Sink. 0 = disable; 1-enable` **`0x8428324`** | **PROVEN** |
| `setBrightness` / `setContrast` | `Set brightness(sink (1 = CiC), contrast = 0...100)` **`0x84284ac`**, params `brightness` **`0x84284e0`**, `contrast` **`0x8428550`** | **PROVEN** |
| `requestStartVideoSource` `0x8428234`, `requestStopVideoSource` `0x842824c`, `makeVideoDisplayable` `0x84281bc`, `handleMostEvent_*` | declared in the same block; **no** parameter nodes for the two `request*` | **PROVEN** |

### 5.2 The bodies, and their real argument types

**`buildVideoConnection` implementation — `0x81bf710`** (**PROVEN** instructions):

| instruction | meaning |
|---|---|
| `0x81bf728 mov.b r5,@r14` / `0x81bf72e mov.b r6,@r9` | arg2 = **byte** `source`, arg3 = **byte** `sink` |
| `0x81bf730 add r14,r1` (r1=64), `mov.l @(12,r1),r10` / `@(16,r1),r11` | args 5/6 = **64-bit `sessionHandle`** from the stack (callers pass `-1,-1` for "none": `0x81bf83a`–`0x81bf84e`) |
| `0x81bf73a`–`0x81bf760` | reads the two parameter values (`0x8070150`), converts them to names (`0x81bc9b4` source, `0x81bcb3c` sink), formats `CPVideoConnectionMasterDevImpl: buildVideoConnection(src = %s, snk = %s, sessionHandle = 0x%llX)` **`0x842aba4`** |
| `0x81bf764 memset(local+8,0,36)`; `0x81bf774 local+16 = 1`; `local+8/+12 = session`; `local+24 = source`; `local+25 = sink`; `local+26 = seq` | the queued op record — **opcode 1 = build**; `seq` is a global `u8` that wraps at 13 (`0x81bcdd4`) |
| `0x81bf798 jsr 0x81bf574(this+0xac, &record)`; `0x81bf7a4 jsr 0x81c3198(this+0x14c)` | push onto a list, kick the FSM — **no DSP/MOST call in this body** |

**`removeVideoConnection` — `0x81bf590`**: the same shape (`mov.b r5,@r14` `0x81bf5a8`, `mov.b r6,@r9`
`0x81bf5ae`, `memset` `0x81bf5ee`, session `0x81bf5f8`, source/sink `0x81bf5fc`–`0x81bf606`) with **no
`mov #1` for the opcode** — i.e. **opcode 0 = remove** (**PROVEN** by absence). Log
`…removeVideoConnection(src = %s, …)` **`0x842aae4`**.

**`startVideoGrabbing`** (body `0x81b4b20`–`0x81b4b70`): converts the two parameter bytes to names
(`0x81bc9b4` `0x81b4b3e`, `0x81bcb3c` `0x81b4b46`), formats
`CPVideoSinkDevImpl(%d)::startVideoGrabbing(source = %s, sink = %s)` (**`0x842690c`**, `0x81b4b54`),
then forwards to a sub-object method (`r4 = *(this+36)`, `r5,r6 = parameter block`, `r7 = 1`,
`0x81b4b5e`–`0x81b4b66`). **`stopVideoGrabbing`** is the same (`0x84268c8`, slot `0x81b4adc`).

**`requestStartVideoSource` — `0x81b59e0`**: arg2 is a **pointer to a byte** (`mov.b @r8,r2`
`0x81b59fa`), compared with `this+0x159` (`0x81b59fc`); if different it formats
`…requestStartVideoSource: start VideoResultAckDelay timer` **`0x84273bc`** (`0x81b5a20`) and starts a
timer id **70**: `0x808b570(this+0x1a0, 70, 1)` (`0x81b5a26`–`0x81b5a32`). No MOST send here.

**Sink enumeration** (`0x81bcb3c` id→name; matches the taste text exactly): `0x00 eSNK_None` (`tst r0,r0` `0x81bcb54`), `0x01 eSNK_HU` (`0x81bcb5a`), `0x02 eSNK_RSE_left` (`0x81bcb46`), `0x03 eSNK_RSE_right` (`0x81bcb64`), `0xFF eSNK_ALL` (`0x81bcb68`), anything else `"undefined"` (`0x84291e0`) — all **PROVEN**.

**Source enumeration** (`0x81bc9b4`): names `eSRC_None/SVC/TVC/NVC/MMC/MMS/TV/HU/AUX1/AUX2/AUX3/
AUX4/YC_AUX4/Pin1..Pin9/RGB_YUV_AUX1/RSE/ALL`; pairs confirmed `0=None` `0x81bc9e8`, `1=SVC`
`0x81bc9ee`, `2=TVC` `0x81bc9da`, `6=MMS` `0x81bc9cc`, `13=AUX2` `0x81bc9be`, `0xFF=ALL` `0x81bca98`
(**PROVEN**); the rest sit in a bisection tree in the same function and were not resolved pairwise —
**UNKNOWN**, and not needed for the three ops.

---

## 6. What a minimal client must send (TASK 5)

Not a byte recipe: two required facts are **runtime-only**, and the ids (registration order) are
deterministic but written down nowhere in the dump.

| step | what is needed | status |
|---|---|---|
| 1 | the endpoint the process attached — its **manifest mountpoint** (§2) | **UNKNOWN**; printed at run time by `CPosixDevice::connectOpen():Path to open %s` |
| 2 | the transport: a QNX **channel + per-process transfer area**, a `CHBIPCEvent` serialized into it, `MsgSend` of a doorbell, `MsgReply` status | shape **PROVEN**; layout **UNKNOWN** (generated serializers; `CHBByteStream.cpp` `0x83aee44`) |
| 3 | the `componentId`/`interfaceId` pair for `VideoSinkDevImpl.SPVideoSinkDTCCtrl` etc. — the registry entry is `{name,u16,u32}` (§4) | **UNKNOWN** at run time; the *name* is **PROVEN** |
| 4 | the method id: dense registration index (§3.3) | **UNKNOWN** (depends on registration order and on which optional blocks are enabled) |
| 5 | the arguments | **PROVEN**: `build/removeVideoConnection(u8 source, u8 sink, u64 session=0/-1)`, `start/stopVideoGrabbing(ESink)`, `requestStartVideoSource(ptr-to-u8 source)` |

**What would settle it** (cheapest first):

1. **on-car `ls -l /dev /srv`** (plus `pidin -f`) while AA is up — names the mountpoint(s) actually attached by PID 14. One command, no build.
2. **`--dsitrace=<file>` / `MOCCA_DSITRACE`** (literals `0x83af6a8`, `0x83af6f0`; also `--dsiservicebroker=` `0x83af6b4`) on a captured video start — the framework logs `%s -> %s: request%s ,#%X` per request, i.e. name → id at the moment of use.
3. if 1–2 are unavailable: the two routes that need none of it — display plane (`lmgrShowDisplayables({28})`, CID 28, `LMGR-SERVER-FINDINGS.md`) and vcap (`gf_vcap_set_input_source(1)` = DSP642, `PXY-VIDEO-SERVICE.md` §7C). The sink owns the displayable itself: `CPVideoSinkDevImpl::makeVideoDisplayable: lmgrRegisterDisplayable failed!` **`0x84251fc`**, `lmgrResizeDisplayable` **`0x8425cac`**.

**Single most useful next step:** (1) and (2) in the same session. Together they cancel every UNKNOWN
in §2/§3.3/§4/§6 without writing any code for the unit.

## 7. Corrections / additions to `CICROOT-TRANSPORT.md`

| prior statement | correction | label |
|---|---|---|
| §2.2 "`MsgReceive`/`MsgSend` wrappers at `0x80781ec`/`0x8078248`" | correct as *code*, but both are **unreferenced** — dead in this build; the live receive path is `CHBReceiverThread` + transfer area | **PROVEN** |
| §3.1 "registration calls pass (object, name, description, params)" | there are **two different builders**: declaration (`0x806fefc`) and implementation (`0x8072ac0`, whose 2nd argument is a code pointer); parameters are added by a third (`0x807203c`) | **PROVEN** |
| §3.1 "ids are assigned at run time" | now pinned: `id = (u16)(registry->count - 1)` at `0x808c6ea`–`0x808c6ec` | **PROVEN** |
| §2.2 "the path is not a literal; its owner is the `CPOSIXDevice` layer" | confirmed and extended: the path is `CPOSIXDevice::connectOpen`'s 2nd argument, ultimately the manifest mountpoint, and the attach is the **only** one in the binary | **PROVEN** |
| §5 "a client cannot be written from this dump" | still true, but now for a precise reason: not "no endpoint", but "endpoint + deserializer table are runtime state of a shared-memory protocol" | **INFERRED** |

## 8. Evidence index

`analysis/cicroot/CicHighEceUsaRoot.elf` (sha256 `a3eb30d3…c7d4a`) + `carve.py` (re-carve), `elf.py`
(ELF reader), `d.py` (annotated disassembler), `pv.py` (pool-value call-site finder), `x.py` (string
xref), `taste_vs.txt`/`taste_cm.txt` (both taste builders), `keyfuncs.txt` (every body quoted above:
`createResourceManager`, `connectOpen`, the pump, the id assignment, the build/remove adapters).
