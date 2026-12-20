# HMIMAIN-CLIENT-IDIOM — how code inside `HmiMain` reaches a component provider

Campaign target **T2** (`docs/DECOMPILATION-CAMPAIGN.md`). Offline static analysis only. Nothing ran
on the unit. Labels: **PROVEN** = the byte/instruction/symbol was read and is quoted with an address;
**INFERRED** = reasoning on top of that; **UNKNOWN** = not in the artifact.

Companion documents: `HMIMAIN-VIDEO-PATH.md` (carve, PLT, video semantics), `CICROOT-TRANSPORT.md`
(provider side), `PXY-VIDEO-SERVICE.md` (proxy classes). Artifacts and regeneration commands:
`analysis/hmimain/README.md` (`HmiMain.elf`, `syms.txt`, `pltmap.txt`, `tables.txt`, `chain.txt`).
Scratch: `$TMPDIR/opencode/hmimain-client/`.

---

## 0. Carve check (PROVEN)

| property | value |
|---|---|
| image / offset / extent | `private/dumps/flash-20261215/fs0p2.img` @ `0x02989000`, `0x12b23a0` = **19,604,384 B** |
| sha256 (exact extent) | **`6ce5033b0c34034a962c3e3638802c526aab0db997c09b9afff67dd7712ec92f`** |
| sha256 (19,611,648 B, 16-KiB-rounded) | `1fcecdc9…d740b9a976` — identical to `HMIMAIN-VIDEO-PATH.md` §1.1 |
| header | ELF32 LE, `e_type`=2 EXEC, `e_machine`=42, `e_entry`=`0x081f3a40`, `e_shnum`=0 |
| tail after extent | 7,264 B, byte-count of non-zero = **0** |
| DT_NEEDED | the 10 entries of §1.2, same order (10/10) |
| PLT / GOT / JMPREL | 396 stubs at `0x81f0ee8+i*0x1c`, `DT_PLTGOT`=`0x9260d94`, `DT_JMPREL`=`0x81efbd4` |
| relocations | `DT_RELA`=`0x81b670c`, 19,549 type-163 entries (19,540 to defined symbols, 9 to imports) + 9 type-162 |

Re-carve and re-verify: `python3 analysis/hmimain/carve.py` → `ALL CHECKS PASSED`.
Note for other agents: a vtable/function-pointer word is **not always in the file**. GOT slots are
filled by the loader from `DT_RELA`; read them through `analysis/hmimain/reloc.py`, not `mem32`.

---

## 1. The generic machinery

Three layers, and only the middle one is the "callable from a name/id" step.

| layer | classes (PROVEN by exported vtable/typeinfo symbols) | anchors |
|---|---|---|
| host + plugin binding | `ManagedPluginApp`, `bmw::IPluginAppConnector`, `bmw::CLocalPluginAppConnector` | `_ZTV16ManagedPluginApp`@`0x9236bcc`, `_ZTVN3bmw19IPluginAppConnectorE`@`0x9236d28`, `_ZTV24CLocalPluginAppConnector`@`0x9236c84` |
| **transport seam** | `IHmiCommAdapter`, `CommAdapterBase`, `CLocalCommAdapter`, `CMOSTHmiCommAdapter` | `_ZTV15IHmiCommAdapter`@`0x9249194`, `_ZTV15CommAdapterBase`@`0x9236eac`, `_ZTV17CLocalCommAdapter`@`0x9236df4`, `_ZTV19CMOSTHmiCommAdapter`@`0x9180cf8` |
| proxy/service objects | `CSvcBase`, `CSvcFunctionProxy`, `CSvcRecordProxy`, `CSvcTriggerProxy`, `CSvcSimpleProxy`, `CSvcArrayProxy`, `CSvcMethodProxy`, `CSvcProxyManager`, `CSvcFactory`, `CSvcInventory` | `_ZTV17CSvcFunctionProxy`@`0x922b4c0`, `_ZTV16CSvcTriggerProxy`@`0x9206028`, `_ZTV16CSvcProxyManager`@`0x922b924`; `m_CreatedProxies`@`0x92e9ebc`, `mSvcInventoryPtr`@`0x922b55c` |

### 1.1 The send/reply chain, step by step

All addresses are function **entries** verified by the GOT-prologue heuristic
(`analysis/hmimain/funcstart.py`) and by annotated disassembly in `chain.txt`.

| # | step | address | instruction evidence |
|---|---|---|---|
| 1 | a generated per-property method calls the shared sender | **`CSvcFunctionProxy::sendMsg` @ `0x8d1b858`** | OTF scope slot `__OTFHmiServices_CSvcFunctionProxy_sendMsg` loaded at `0x8d1b87a`; **791 direct call sites** (e.g. `0x8ce4d64` in the `CPxyVideoSink` block, `0x8b7d1c6` in the `CPxyAuxiliaryInput` block) — PROVEN |
| 2 | `sendMsg` gates on the bound peer's state, then calls its vtable slot 4 | `0x8d1b8b0`–`0x8d1b8c2` | `mov.l @(20,r8),r1` (=peer) → `add #64,r1` → `mov.l @(24,r1),r0` → `cmp/eq #2,r0` (must be "connected") → `mov.l @r4,r1` → `mov.l @(24,r1),r0` → `jsr @r0` with `r5`=request; if the state gate fails it takes the queue path `0x8d1ef68` (`0x8d1b8d6`) — PROVEN |
| 3 | `CLocalCommAdapter` slot 4 receives it | `0x8e5eee4` (`_ZTV17CLocalCommAdapter`+0x18) | `add #80,r4` then `bsrf` → `0x8e5f900` — PROVEN |
| 4 | slot 4 serialises the request into a stream and wraps it | `0x8e5f900` → `0x8e5f97c` | `CSvcStream` ctor (`0x8d2b3f0` at `0x8e5f924`), fill call `0x8f3c668` (`0x8e5f930`), then `bmw::Parcel::Parcel(const uchar*,uint)` (`0x8e5fa72`), **`bmw::Message::Message(uint, const Parcel&)`** (`0x8e5fa80`), `Message::setMap` (`0x8e5fa88`) — PROVEN |
| 5 | sibling adapter entry: request built from an id + blob | `CLocalCommAdapter` slot 9 = **`0x8e5efec`** | `bmw::Parcel::Parcel()` (`0x8e5f090`), **`Parcel::writeUInt16` (`0x8e5f098`, the request id)**, `Parcel::writeData` (`0x8e5f0b2`), `bmw::Message::Message(0x40000000, Parcel&)` (`0x8e5f0c0`; literal `0x40000000` @`0x8e5f1e0`), `Map<uint,Variant>(10)` (`0x8e5f0ca`), `setMap` (`0x8e5f0da`) — PROVEN |
| 6 | arm the completion callback | `0x8e5f0fc` | **`bmw::Message::setDoneCallback(Runnable*)`** — the only call site of that import in the whole binary — PROVEN |
| 7 | hand the message to the dispatcher | `0x8e5f100`–`0x8e5f10a` | `r1=adapter+80`, `r4=*(r1+4)` (=`*(adapter+84)`) → `mov.l @r4,r1` → `mov.l @(32,r1),r1` → `jsr @r1` (slot 6) with `r5=&Message` — PROVEN |
| 8 | reply wait | `CSvcFunctionProxy::notificationRetry` @`0x8d1bb84`, `onNotificationTimeout` @`0x8d1bbf0` | `mov.w 0x8d1bbbc,r1` = **`0x3e80` = 16,000** stored into `this+108` (`0x8d1bba4`–`0x8d1bba6`) — a 16 s retry/reply window — PROVEN |
| 9 | reply arrives as an event | `CSvcNotificationEventHandler::onNotificationEvent(CHmiEvent*)` @`0x8d246f8` | `__dynamic_cast(CHmiEvent* → CSvcNotificationEvent*)` at `0x8d24718`, then `0x8d24a18`; `_ZTV21CSvcNotificationEvent`=`0x922b6f4` — PROVEN |
| 10 | delivered to the property object, then to plugin code | per-property vtable slot 2/6 | e.g. `CPxyAuxiliaryInput::CA4AState` vtable `0x9207c04`: slot 2 = `0x8b70e1c`, slot 6 = `0x8b6aa20`; client side `CTerminalUIAuxiliaryInputHelperMOST::onA4AState(CSvcFunctionProxy*)` @`0x8d99cfc` — PROVEN (addresses) / INFERRED (that slot 2 is the notification entry) |

### 1.2 The "name → callable" step — answered honestly

- Client side contains **no** name→index registry: `getComponentIndices`, `CHBComponentRegistry`,
  `VideoSinkDevImpl`, `HBMOSTDevice`, `SPVideoSinkDTCCtrl` all have **0 occurrences** in the 19.6 MB
  carve. The registry is provider-side only (`CICROOT-TRANSPORT.md` §2.3, §3.2). **PROVEN** (negative)
- The client addresses a component by **numeric class id + instance**, not by name: the base `CPxyBase`
  ctor at `0x8d0c5e0` stores `_ZTV8CPxyBase` and builds the sub-objects; `CPxyVideoSink` passes class
  id `0x00D8` and `CPxyVideoConnectionMaster` `0x00D7` to that ctor (`PXY-VIDEO-SERVICE.md` §2.2,
  re-checked against `chain.txt`). Proxy instances are tracked in `CSvcFactory::m_CreatedProxies`
  (`0x92e9ebc`) and `CSvcInventory::mSvcInventoryPtr` (`0x922b55c`). **PROVEN** (fields/vtables) /
  **INFERRED** (that the class id indexes the provider's assignment table)
- Per-property request ids are **runtime-assigned** and travel as the **first `uint16` of the Parcel**
  (`0x8e5f098`) followed by the payload blob (`0x8e5f0b2`). **PROVEN** (order) /
  **INFERRED** (that the u16 is the FuncID — consistent with `CICROOT-TRANSPORT.md` §3.1 "ids assigned
  at run time")

---

## 2. The plumbing underneath — what the TCP server is for

`CICROOT-TRANSPORT.md` §4 correctly reports `bind`/`listen`/`accept` in `HmiMain`. They belong to one
class, and it is **not** the component bus:

| fact | address | label |
|---|---|---|
| socket class | `_ZTV9COSSocket` @`0x922eabc`; all 10 method slots in `0x8d6d1dc…0x8d6d7d0`; OTF names `__OTFHmiBase_COSSocket_send/_receive` (`0x92ee128`/`0x92ee110`) | PROVEN |
| server open | `COSSocket::openServer` @`0x8d6d268` (`socket()` `0x8d6d3ba`, `setsockopt(SO_*, 0x200)` `0x8d6d2a6`) | PROVEN |
| address build | `0x8d6d414`: `memset 16`, `family=2`, `inet_addr(host)`, `htons(port r9)`; **port is a parameter** | PROVEN |
| who listens | `CA4AProxy::StartProxy` @`0x8d9250c` (OTF slot at `0x8d92528`), `A4AProxy::CreateNewSocket` @`0x8d93e80`, `CA4ARemoteCaptureServer::run` @`0x8d9e158` (all three call `openServer` + `listen` `0x8d69814`) | PROVEN |

**Therefore:** the listening socket in `HmiMain` is the **A4A device-side proxy/capture server** (the
phone / remote-capture link), not a control endpoint that plugins talk to, and not the component bus.
Plugins are `{staticLibrary}` bundles inside the same image (`0x9152260`) — they reach the host through
C++ virtual calls and `bmw::Variant`, never through a socket. **PROVEN** (names, call sites) /
**INFERRED** (that no other listener exists: `COSSocket::openServer` `0x8d6d268` has exactly six caller
functions in the carve — `0x8d9250c` (A4A `StartProxy`, two call sites), `0x8d93e80` (A4A
`CreateNewSocket`), `0x8d9e158` (A4A `RemoteCaptureServer::run`), plus three unnamed internal helpers
`0x8d613e8`, `0x8d697b4`, `0x8d85280`; none is a plugin-facing control endpoint)

### 2.1 Resolving the `PXY-VIDEO-SERVICE.md` §3 contradiction

Both statements are true and they describe different layers:

- `PXY-VIDEO-SERVICE.md` §2.1/§2.3 is right that the **Pxy property objects do no IPC** — `CA4AState`
  slot 2/6 bodies and the shared core at `0x8d1a000–0x8d1f300` only move records. **PROVEN**
- But the transport lives one layer up and is a **virtual dispatch**, which a PLT/import census cannot
  see: `0x8d1b8b0` does `jsr @r0` on slot 4 of `*(proxy+20)`, and `0x8e5f10a` does `jsr @r1` on slot 6
  of `*(adapter+84)`. Two `IHmiCommAdapter` implementations exist: `CLocalCommAdapter` (in-process,
  `0x8e5eee4`/`0x8e5efec`) and `CMOSTHmiCommAdapter` (MOST stack, slot 9 = `0x82a386c`). **PROVEN**
- The third QNX path is separate and small: `CGMTPQNXChannelClient::connect` @`0x8d0c08a`
  (`name_open` twice, `0x8d0c0b0`/`0x8d0c102`, then `MsgSend_r`) and its only caller block is
  `CSvcPlatformHB` — the **HB platform service**, not video/aux. **PROVEN**
- `PXY-VIDEO-SERVICE.md` §3 "client transport is TCP via `bmw::Socket`/`ServerSocket` in
  `libCoreFramework`" is **not evidenced in `HmiMain`**: `bmw::Socket`/`ServerSocket` are not imported
  at all (0 of 396 JMPREL entries), and no `bmw::Dispatcher` method that would open a socket is called.
  Only `bmw::Dispatcher::Dispatcher(uint,uint)` is imported, once (`0x8e576e6`, args `4,4`) inside the
  plugin-host ctor `0x8e57660`, which also builds the `Plugins` directory strings (`0x9151d24`,
  `0x9151d2c`) and publishes itself through the global at `0x926c71c`. **PROVEN** (imports/sites) /
  **UNKNOWN** (whether that library opens the socket internally — that is T3's question)

---

## 3. Is the machinery reusable from outside?

Blunt table. "Exported" here means *a dynsym entry exists* — `HmiMain` is an `ET_EXEC`, so there is no
linkable surface at all; exported only means **address-stable**.

| piece | address / symbol | reusable how? |
|---|---|---|
| `bmw::PluginApp::setProperty(u32,u32,Parcel&)` | imported from `libAppFramework.A.so` (`_ZN3bmw9PluginApp11setPropertyEjjRKNS_6ParcelE`, PLT stub `0x81f2e84`), **233 call sites**, all inside the static plugin block `0x8e2e1ae…0x8e80d1e` | **Linkable** from any process that links `libAppFramework` and is a `PluginApp` — the only sanctioned external idiom. Needs a host `IDispatcher`; addresses HMI components, not provider components directly. **INFERRED** |
| `bmw::PluginApp::addHandler(id, Delegate)` / `addHandlerWithMap` | PLT `0x81f2c38` (id) / `0x81f15cc` (id+map) / `0x81f3a00` (a,b+map); 28 + 18 + 8 call sites | same as above: this is how the reply is bound (delegate thunks `…execI14CTerminalUIAppXadL_ZNS8_14onTUIModeEventE…` @`0x8e32998`) — **PROVEN** (symbols/sites) |
| `bmw::PluginApp::invokeCommand` / `post(Message)` / `handleEvent` / `requestDataValue` | imported, **0 call sites** | not used by any stock plugin: do not model the vendor on it — **PROVEN** (negative) |
| `CSvcFunctionProxy::sendMsg` | `0x8d1b858`, 791 callers | **only callable from code inside `HmiMain`**, and only with a properly bound proxy object (`proxy+20` must be an adapter). Not reachable from a plugin without a proxy instance. **INFERRED** (from the field use) |
| `CLocalCommAdapter` slots 4/9/10/11 | `0x8e5eee4`, `0x8e5efec`, `0x8e5f2d0`(returns 1), `0x8e5f548`(returns 2) | **plugin-loaded-into-HmiMain only**; object is built by the host, requires the dispatcher at `adapter+84` — **INFERRED** |
| `CSvcNotificationEventHandler::onNotificationEvent` | `0x8d246f8` (exported FUNC) | internal; would need the `CHmiEvent` queue — **INFERRED** |
| `CLocalCommAdapter::ackCommand(u16,u16,u16)` | `0x8e5ee34` (exported FUNC) | internal acknowledgement helper; useless without the adapter — **INFERRED** |
| `CPxy*` CLASSINFO / FACTORY / vtables | e.g. `_ZTV13CPxyVideoSink`@`0x92284c0` | address-stable only; no library to link them from `HmiMain` — **PROVEN** (export) |
| a byte-level client for the provider | — | **must be reimplemented**; the framing is the provider's MoCCA `CHBLogDevInfo`+array-window scheme (`CICROOT-TRANSPORT.md` §3.2, §4), not reproducible from this carve — **UNKNOWN** |

**One-line answer:** nothing in `HmiMain` is reusable from a non-plugin process. A plugin loaded into
`HmiMain` could use the `CLocalCommAdapter` path, but the intended surface there is
`bmw::PluginApp::setProperty/addHandler`; from a separate process the only honest options remain the
display plane and the vcap route already recorded in `HMIMAIN-VIDEO-PATH.md` §4.

---

## 4. Worked example — the static TerminalUI plugin (inside the A4A unit)

The OTF scope at the head of the function names it: `__OTFA4A_TerminalUIApp_init` (slot at
`0x8e2dc14`), function entry **`0x8e2dbf4`**.

1. **bootstrap** — `bmw::PluginApp::PluginApp(IDispatcher&, BasicString, Bundle, Bundle)` at
   `0x8e2d6ce` (one of only two such sites in the image; the other is `0x8e6076e`, the second plugin).
   **PROVEN**
2. **bind replies** — `addHandlerWithMap(this, r5=15, delegate&)` at `0x8e2d9a0`; the (a,b) form
   `addHandlerWithMap(this, 3, 7, delegate&)` at `0x8e2d9b8`; delegate factories at `0x8e31fd4` /
   `0x8e32014` whose `exec` specialisations are exported (`…execI14CTerminalUIApp…onTUIModeEvent…`
   @`0x8e32998`). **PROVEN**
3. **issue a request** — `Parcel::Parcel(bool)` with `r5=1`, then
   `PluginApp::setProperty(this, 19, 3, &parcel)` at **`0x8e2e1ae`** — i.e. *component 19, property 3 =
   true*. **PROVEN** (instructions/args), **INFERRED** (which UI property: the ids are runtime).
4. **underneath** — the same call enters the proxy/adapter path of §1: this is the point where a native
   reimplementation would have to substitute an equivalent of steps 1–9.
5. **reply** — `CTerminalUIAuxiliaryInputHelperMOST::onA4AState(CSvcFunctionProxy*)` @`0x8d99cfc`,
   `onAuxDeviceInfo` @`0x8d99934`, `onA4ATUIButtonStateAck(u16, bitfield)` @`0x8d99db0` — the
   notification lands as a plain C++ method on the plugin class, with the `CSvcFunctionProxy*` giving
   access to the payload. **PROVEN** (symbols) / **INFERRED** (that they are `CSvcNotificationEvent`
   targets — no delegate symbol for this class survives)

Note the naming: the class is `CTerminalUIAuxiliaryInputHelperMOST` and it is delivered through the
**MOST** adapter family, i.e. the aux-input component is a MOST FBlock proxy — the "local vs MOST"
split of §2.1 is real, not cosmetic. **PROVEN** (class name)

---

## 5. Corrections to existing documents (do not edit theirs)

| doc / section | correction |
|---|---|
| `CICROOT-TRANSPORT.md` §4 last paragraph ("side result") and `DECOMPILATION-CAMPAIGN.md` "known corrections" bullet 3 | The bind/listen/accept sites are `COSSocket` (`_ZTV9COSSocket`@`0x922eabc`) and every listener is an A4A server (`CA4AProxy::StartProxy` `0x8d9250c`, `CA4ARemoteCaptureServer::run` `0x8d9e158`). "HmiMain is the TCP server" stays true but must read **"the A4A proxy server"**, not "the component bus". Port-is-a-parameter stands. |
| `PXY-VIDEO-SERVICE.md` §3 ("client transport is TCP via `bmw::Socket`/`ServerSocket`") | Not supported on the `HmiMain` side: no such imports (0/396) and no such call sites. The evidenced seam is `IHmiCommAdapter` (`CLocalCommAdapter` in-process, `CMOSTHmiCommAdapter` for MOST). Whether `libCoreFramework`'s `Dispatcher` opens a socket internally remains **UNKNOWN** (T3). |
| `PXY-VIDEO-SERVICE.md` §2.1 ("the video proxy path issues no syscall at all") | Confirmed, and refined: it issues one **virtual** call per request (`0x8d1b8b0` slot 4, `0x8e5f10a` slot 6), which is why an import census misses it. |

**Single most useful next step:** run `CicHighEceUsaRoot` with `--dsitrace` for one A4A/TerminalUI
property write and confirm that the u16 at the head of the Parcel (`0x8e5f098`) is the FuncID the
provider echoes in its `%s -> %s: request%s ,#%X` log. That turns §1.2's INFERRED row into PROVEN and
gives a native client the one value it still lacks.
