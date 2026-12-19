# IPC-PROTOCOL — `CHBIpcProtocol` / `CGIpcProtocol`, and the channel a client would actually use

Campaign target **T13** (`docs/DECOMPILATION-CAMPAIGN.md`). Offline static analysis of
`analysis/cicroot/CicHighEceUsaRoot.elf` (sha256 `a3eb30d3…c7d4a`) plus the import censuses already
published for `HmiMain`. Nothing ran on the unit. Labels: **PROVEN** = instruction/byte quoted with its
address; **INFERRED** = reasoning on quoted evidence; **UNKNOWN** = not in the artefacts.
Evidence files: `analysis/ipcproto/` (`gen.sh` regenerates all of them). Scratch: `$TMPDIR/opencode/ipcproto/`.

## 0. Bottom line

| question | answer | label |
|---|---|---|
| What is `CGIpcProtocol`? | **not a class.** It is the source file name `CGIpcProtocol.cpp` (`0x84a50b0`) of the same family as `CGIpcDecoder.cpp` (`0x849c8d0`); no vtable, no typeinfo, no name-table entry anywhere | **PROVEN** (absence) |
| What is `CHBIpcProtocol`? | a class owning a **byte-oriented framed link over a POSIX device**: `/dev/ipc/ioc/ch` + channel number, fd at `this+4`, one rx and one tx pthread | **PROVEN** |
| Which channel does it use? | **4** — `IPCD::init` passes `r5 = 4`; `IPCD::init` itself opens **3** | **PROVEN** |
| What does it carry? | IOC/MOST telegrams: fblocks, instance/func ids, msg-tx status, extended-fblock add/remove (§4) | **PROVEN** (strings) / **INFERRED** (framing of a specific telegram) |
| Is it the ESA↔HmiMain component channel? | **no.** Its `init` has exactly one caller (`IPCD::init`), it has no coid, no shm, no funcId path | **PROVEN** |
| Is the real peer channel message passing? | **yes** — QNX `MsgSend` to per-slot chids, payload in the MoCCA shm. The **join is not by name**: the shm fd is deliberately made inheritable (`F_SETFD`, flags `& ~FD_CLOEXEC`) and the ctor has one call site | **PROVEN** (instructions) / **INFERRED** (that a spawned child is the consumer) |

## 1. The class, located

The registry-name table T12 found by name is a static descriptor at `0x8396988`:
`{0xffff, code 0x806fefc, slot 0x84f0a24, "platform_mostsubsystem_nal_CHBIpcProtocol", "init",
slot 0x84f0a14, "transmitTelegram", slot 0x84f0a04, "startThread", slot 0x84f09f4, "receiveThread",
slot 0x84f09e4, "transmitThread", slot 0x84f09d4, "CHBIpcProtocol", code 0x806ff9c}`. All six slots read
**0** in the carve — they are runtime-filled globals, so the table is registration scaffolding, not a vtable.
`0x806fefc` is the 16-byte registry-node ctor (it fills `+0/+4/+8=0/+9=1/+10=0` and calls two functions for
the `u16` at `+12`) — the same node shape as T12's registry entries. **PROVEN**

Source files: `CGIpcProtocol.cpp` `0x84a50b0`, `CGIpcDecoder.cpp` `0x849c8d0`; project ids
`platform_mostsubsystem_nal_CHBIpcProtocol` `0x84a5120` and `…_CHBIpcDecoder` `0x849ce00`. Siblings in the
same cluster: `IPCD` (`0x849c5e4` "`IPCD::init() - open %s`"), `CHBIpcDecoder` (`0x849ce00`),
`CGIpcDecoder` (`0x849c8d0`). **PROVEN**

## 2. `init` — the device, the fd, the two threads

Entry **`0x839603c`**. Signature from register use: `init(this, channel, listener, rxPrio, txPrio)`.

| step | instruction | label |
|---|---|---|
| path base | `0x82306d0` is a 3-instruction function returning `/dev/ipc/ioc/ch` (`0x845113c`) | **PROVEN** |
| path | `0x8396076` load getter; `0x839607e` `r6 = "/dev/ipc/ioc/ch"`; `0x8396080`–`0x8396088` `sprintf(buf, "%s%u", r6, r11)`; `r11` = arg2 | **PROVEN** |
| open | `0x839608a` calls `0x8395870(buf, 0x2002)`; result stored at `this+4` (`0x8396096` `mov.l r0,@(4,r10)`) after `cmp/eq #-1` | **PROVEN** |
| listener required | `0x839606e` `tst r8,r8`; `0x8396070` `mov.l r8,@(60,r10)`; `bt` → log `CHBIpcProtocol::init - no listener defined` `0x84a4eb8` | **PROVEN** |
| open failure | log `CHBIpcProtocol::init - Cannot open IPC message channel` `0x84a4e80` (`0x83960ce`) | **PROVEN** |
| arg3 | `0x8396074` `mov.l r9,@(24,r10)` | **PROVEN** |
| rx thread | `0x83960a8`–`0x83960ae` `startThread(this, 0x8396144, prio)`; handle → `this+16` (`0x83960b0`) | **PROVEN** |
| tx thread | `0x83960bc`–`0x83960c6` `startThread(this, 0x83965a0, prio)`; handle → `this+20` (`0x83960ca`) | **PROVEN** |
| `startThread` | entry `0x8395f64`: `pthread_attr_init`, `setinheritsched(0)`, `setschedpolicy(2)`, `setschedparam(prio)`, `pthread_create`; failure → `…startThread - unable to create thread` `0x84a4dec` | **PROVEN** |
| teardown | `~CHBIpcProtocol()` `0x839638c`: logs `Stop Rx Thread`, `pthread_abort(this+16)`, `Stop Tx Thread` | **PROVEN** |

**Object layout as far as provable:** `+0` `u8` tx sequence counter, `+4` device fd, `+16` rx thread,
`+20` tx thread, `+24` a `u32` whose low byte is the expected frame counter (`0x83965cc`
`mov.l @(24,r10),r1` → `add #-2` → `extu.b`), `+60` listener pointer.
**PROVEN**. Nothing in this class is a coid, a chid, an `rcvid` or a shared-memory offset.

## 3. The frame on the wire

`receiveThread` (entry **`0x8396144`**): `mov.l @(4,r0),r4` = fd (`0x8396182`), read into a stack buffer,
then:

| check | instruction | failure log |
|---|---|---|
| `buf[0]` is the sequence byte | `0x83961cc` `mov.b @r8,r1`; `extu.b`; `add #1`, compared with the stored expectation at `0x83961d4` | `receiveThread - error (wrong frame cnt (rcv: %u, exp: %u)` `0x84a4f20` (`0x83961dc`) |
| `buf[1] == 0xFA`, `buf[2] == 0xDE` | `0x839622e` `cmp/eq #-6,r0`; `0x8396236` `cmp/eq #-34,r0` (`-6`=`0xFA`, `-34`=`0xDE`) | `…(0xFADE expected but not received)` `0x84a4fa8` (`0x8396290`) |
| retry budget | `0x839625e` `cmp/eq #50,r0` | `…(all retries failed)` `0x84a4f6c` (`0x8396280`) |
| delivery | listener = `*(this+60)`; `mov.l @r4,r1` → `mov.l @r1,r0` → `jsr @r0` with `r5=1`, `r6=byte` (`0x839633a`–`0x8396340`) or `r5=2,r6=0` on error (`0x83962ec`–`0x83962f8`) | `…store error failed` `0x84a4ff4`; `…store incompleted telegram failed` `0x84a5028` |
| read error | `__get_errno_ptr` + `strerror`, logged once per failure | `…(reading data: %s)` `0x84a4ee4` (`0x83961a2`) |

`transmitTelegram` (entry **`0x8395ea4`**): with `r4=this`, `r5=buf`, `r6=len`, `r7=second byte` — after a
`tst` guard on the buffer (`0x8395ec4`), the byte counter kept at **`this+0`** is read, incremented and stored
back (`0x8395ec8`–`0x8395ece`), written to `buf[0]` (`0x8395ed0`), `buf[1] = arg4` (`0x8395ed6`), then the frame
is handed to the shared device-write helper with `r4 = *(this+4)` (the fd), `r5 = buf`, `r6 = len`
(`0x8395ed8`–`0x8395ede`). The error path tests two `errno` values in sequence (12, then 4 —
`0x8395eee`/`0x8395ef2`); the first retries and logs
`CHBIpcDecoder::write - EINTR in writing to IPC, retrieing write operation` `0x84a4d58`; any other error logs
`transmitTelegram - error in writting to IPC driver (%s)` after `strerror` (`0x8395f0e`–`0x8395f18`). **PROVEN**

`transmitThread` (**`0x83965a0`**) sends nothing until a gate passes: `0x83965d4` calls `0x8395c78(fd, 0)`;
only on `r0 > 0` does it call `transmitTelegram` (`0x839660e`–`0x8396616`); otherwise it logs
`CHBIpcProtocol::transmitThread - error in waiting for external clients (THREAD TERMINATED)` `0x84a50c4`
and exits. `0x8395c78` decodes 32-byte records out of a buffer (`0x8395ca2`–`0x8395cb8`: `>>5`, `*4` index).
**PROVEN**; what those records are is **UNKNOWN**.

## 4. What it actually carries — and why that rules it out

The layer above it is unmistakably the IO-processor/MOST side of the house, all in this binary:

| string | meaning | label |
|---|---|---|
| `IPCD::MsgTxStatus: Address %04X, FBlock %02X, Inst %02X, Func %03X, OPT: %01X` `0x849cc00` | MOST addressing (FBlock/Inst/Func) | **PROVEN** |
| `CHBIpcDecoder::writeAddExtFBlock - addEntry: 0x%02X%02X, 0x%04X` / `…writeRemoveExtFBlock` `0x849cd4c`/`0x849cc8c` | extended-fblock registration **to the IO processor** | **PROVEN** |
| `IPCD::assembleMostEvent - out of order frame (received: %u, expected: %u)` `0x849c8e4` | frame assembly with ordering — the same discipline as §3 | **PROVEN** |
| `IPCD::writeGetVersionInfo()`/`writeInternalMOSTError()` + `IO- and MainCPU-software are not compatible!` `0x8477b10` | a **main CPU ↔ IO CPU** software handshake | **PROVEN** |
| `IPCD::init() - open %s`, `Cannot open IPC control channel` `0x849c5e4`/`0x849c630` | channel **3** = control | **PROVEN** |
| `CHBIpcProtocol::init - Cannot open IPC message channel` `0x84a4e80` | channel **4** = message stream | **PROVEN** |
| another client opens the literal `/dev/ipc/ioc/ch2` (`0x8477a08`, loaded at `0x82e9930`) | channels are a per-channel resource, not a bus | **PROVEN** |

Two consequences:

1. **`CHBIpcProtocol` is a red herring for component requests.** `init` is reached from exactly one place —
   `IPCD::init` at `0x838068e` (`pv.py`: one pool slot, `0x8380728`, one load). There is no path from the
   component registry, the MoCCA dispatcher, or any `funcId` to this class, and no path from it to a coid.
   **PROVEN**
2. **It corrects the reading of `docs/INPUT-OWNERSHIP.md`.** The `ch4` traffic measured there
   (rx 42,102 at ~90/s) is this framed stream, not a generic input queue: `IPCD::init` hands channel **4**
   to `CHBIpcProtocol` and `0x83965a0` opens with a client-count gate. Input events from the IO CPU would be
   *telegrams inside* this stream. **INFERRED** (the 90/s rate matches a periodic heartbeat/status stream
   far better than key events).

A third process therefore cannot use this channel to reach a component: writing frames to `/dev/ipc/ioc/ch4`
talks to the **IOC firmware**, in the `IPCD` grammar, behind a live sequence/magic check, competing with the
running ESA. It can inject telegrams; it cannot express `buildVideoConnection(source,sink)`. **INFERRED**
(from §2–§4; no framebuffer or funcId field exists in the frame).

## 5. The channel that does exist: MoCCA V2, and how a peer really joins it

From `docs/MOCCA-TRANSFER.md` (re-quoted, not re-derived): one shm object
`/HarmanBecker.MoCCAV2.<pid>.<n>`, `28*slots + pagesize`, header `{size, count, size, pagesPerSlot,
ownIndex, chid, …}`, 28-byte slot records `{pid, chA, chB, chC, chD, chE, chF}`; the doorbell is a 12-byte
`{u32 7, u32 slot, u32 funcId}` `MsgSend` to the target record's `+12` channel, reply 0 B (`0` ok, `1`
error), `funcId` indexing a runtime deserializer table; results come back on `+8` as `{u32 11, u32 value}`
or in the slot's data region. **PROVEN** (there).

**What T13 adds — the join is not a name:**

| fact | instruction | label |
|---|---|---|
| after a successful `shm_open`, `shm_unlink(name)` | `0x808cc54` | **PROVEN** |
| `fcntl(fd, F_GETFD)` then `fcntl(fd, F_SETFD, flags & ~1)` — **`FD_CLOEXEC` is cleared** | `0x808cc6e` (`r5=1`), `0x808cc78` (`mov #-2,r1`), `0x808cc7e` (`r5=2`), `0x808cc82` (`and r1,r6`) | **PROVEN** |
| the transfer-area ctor `0x807b1d8` has **one** call site (`0x805c7ce`, the app-start path) | `pv.py` | **PROVEN** |
| there is **no attach-by-fd / open-existing object** entry point | only three `mmap` sites exist in the whole binary (`0x807b000`, `0x807b13e`, `0x807b280`+`0x807b3bc`) and all three are in the transfer-area object's own methods (ctor + slot accessors) | **PROVEN** |
| so the only way a second process gets the object is **inheriting the fd across `spawn`/exec** | the cleared `FD_CLOEXEC` is only meaningful for exactly that | **INFERRED** |
| *how* the child learns the inherited **fd number** | not found: no `dup2`, no `F_DUPFD`, no env (`setenv` is not even imported); argv is the only candidate left | **UNKNOWN** |

**Verdict.** MoCCA's data plane is shm whose descriptor is *handed over by inheritance*, and its control plane
is a coid whose target (`pid`, `chid`) is read out of that same shm. There is no service name, no resmgr
endpoint and no `name_open` in the path. **PROVEN** (mechanism) / **INFERRED** (that children of the spawning
parent are the intended peers). This closes T7 §2.4 and kills the "open the shm by name" step of
`MOCCA-CLIENT-PROTOCOL.md` §6 — which the campaign already flagged.

## 6. And HmiMain? — it is not a MoCCA peer

`HmiMain.elf` imports (JMPREL, 396 stubs, exhaustive): of the QNX IPC surface **only `MsgSend_r`** (`0x081f1770`),
`name_open` (`0x081f1c40`), `devctl`, `open`, `read`, `write`, `close`, `mmap`. **No** `ChannelCreate`,
`ConnectAttach`, `MsgReceive*`, `MsgReply`, `shm_open`, `MsgSend`. No `/HarmanBecker.MoCCAV2`, no
`CHBProcessContextBlock`, `CHBReceiverThread`, `CHBSenderThread`, `CHBIpcProtocol`, `IpcProtocol`,
`/dev/ipc` — all nine substrings occur **0** times (`strings -a | grep -c`). **PROVEN** (absence)

The one QNX message client it does own is `GMTP::CGMTPQNXChannelClient`:

| fact | address | label |
|---|---|---|
| `connect` calls `name_open(this+12, 0)`, coid → `this+20` | `0x8d0c08a`, `0x8d0c0b0`, `0x8d0c0b8` | **PROVEN** |
| ctor stores the name at `+12`, timeout (`×0xf4240` ns) at `+32/+36` | ctor `0x8d0be10`, stores `0x8d0be38`/`0x8d0be3a`, `0x8d0be44` | **PROVEN** |
| its only constructor call is inside `CSvcPlatformHB` (100-try loop) | `0x8d08244` (`xref.py`: 1 ref) | **PROVEN** |
| the name is **configuration data**, not a literal: it comes from a `BasicString` accessor on a config object | `0x8d083b8` reads `*(r4+12)` after a state tag test | **PROVEN** |
| ESA registers no `name_attach`/`name_open` at all; its only published interface is **one** `resmgr_attach` whose path is `connectOpen`'s runtime argument | imports; `0x813b9d6`, helper `0x813b8a4`, `iofunc_func_init` `0x813b964` | **PROVEN** |

⇒ **HmiMain cannot join the MoCCA area** (no shm handle, no `ChannelCreate`, no `ConnectAttach`) and **cannot
be a client of CHBIpcProtocol** (no `/dev/ipc`, no framed writer). The channel it *does* use for anything
cross-process is either (a) that config-named GMTP service, which must be served by a process with a name
registration — **not ESA** — or (b) `open()` on ESA's resmgr node. Which of the two carries video-sink
`connect`/`start`, and which process sits at the far end of the GMTP name, is **UNKNOWN** in our artefacts.
The honest statement is: *the ESA ↔ HmiMain component link is not present as a direct QNX message path in
either carve; it is brokered.*

## 7. What a native client must do — or why it cannot

1. **Speak `CHBIpcProtocol`?** No. It is the IOC link: wrong peer (firmware), wrong grammar (`IPCD`/MOST),
   live sequence+`0xFADE` gate, and the device is already owned by ESA's rx/tx threads. Even a perfect
   imitation addresses the IO CPU, not a component. (§2–§4)
2. **Speak MoCCA directly?** Only with the shm **fd**. It has no name (unlinked), no path, no attach call —
   the only join is inheritance across the spawn that ESA performs. A foreign process cannot obtain it, and
   cannot even legitimately create one: the deserializer table is per-process runtime state, so an
   id-indexed handler set cannot be reproduced from the dump. **Verdict: cannot.** (§5)
3. **Speak the resmgr node?** Possible in principle (`open()` + `devctl`/`MsgSend` on the fd — both are in our
   own toolbox), but the path is a manifest mountpoint that exists only on the unit, and whether that node
   *dispatches component requests* rather than merely publishing a directory entry is **UNKNOWN** here
   (the attach uses the stock `iofunc_func_init` table; no component dispatch was found behind it).
4. **What is left, and it is the practical answer:** run **inside HmiMain**. There the transport is a virtual
   dispatch (`CLocalCommAdapter`, slot 6 of `*(adapter+84)`) that the stock plugins already use and that we
   cannot see from outside; a plugin rides it without knowing its far end. That is the same conclusion as
   `FRAMEWORK-LIB-ROLES.md` (no linkable client) and `HMIMAIN-CLIENT-IDIOM.md` §3, reached here from a
   different direction: the pieces are not missing because we looked badly — the provider only talks to
   processes it started, and the HMI only talks through its adapter.

## 8. The one car-side observation that would settle the rest

Read-only, no writes, no display:

| # | observation | what it settles |
|---|---|---|
| D1 | `pidin -f` — parent of `HmiMain` (ppid 14?) and of any other MoCCA app; plus `pidin -a <pid>` for each child's argv | whether ESA is the spawner (fd inheritance available at all) **and** which argv token carries the inherited fd number / slot |
| D2 | `p_mem dump 14 <transfer-area object> 0x100` + the slot records (the object whose slot-count global is `0x84aaf60`; T12 §7 addresses) | slot owners' pids ≠ 14 prove peers exist; record `+12` gives a live chid to `ConnectAttach` against |
| D3 | `pidin -P 14 fd` (or `ls -l /proc/14/fd`) | whether the shm fd (and which number) is still held by ESA — the concrete inheritance target |
| D4 | the GMTP name string: read the config object's `BasicString` in pid of HmiMain, then `ls -l` that name | whether the far end is a filesystem node or a registered name, and whose |

D1 alone re-labels §5's INFERRED row; D2 + T12's `funcId` read turns `MOCCA-CLIENT-PROTOCOL` §1 into a
tested recipe instead of a proposal.

## 9. Evidence index

`analysis/ipcproto/README.md` maps every file to the claim it supports; `sh analysis/ipcproto/gen.sh`
regenerates them from the carve. Bodies quoted above: `t13_class_table.txt`, `t13_protocol_init.txt`,
`t13_ipcd_init.txt`, `t13_ipcd_call.txt`, `t13_devname_getter.txt`, `t13_receive_thread.txt`,
`t13_receive_magic.txt`, `t13_transmit_telegram.txt`, `t13_transmit_thread.txt`, `t13_destructor.txt`,
`t13_shmcloexec.txt`, `t13_refs.txt`. HmiMain addresses are from `analysis/hmimain/` (`pltmap.txt`,
`syms.txt`) and the T2 document; no HmiMain file was re-carved for T13.
