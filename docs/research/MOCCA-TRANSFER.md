# MOCCA-TRANSFER — the shared-memory transfer area and how a foreign process could enter it

Date 2026-12-17. Offline static analysis; nothing ran on the car. Answers campaign target **T7**
(`DECOMPILATION-CAMPAIGN.md`) and unblocks the last unknown in `B29`. Extends
`docs/CICROOT-MOCCA.md` §3.2 (which named the mechanism but had no name, no layout, no wire).
Labels: **PROVEN** = instruction quoted with its address; **INFERRED** = reasoning on quoted evidence; **UNKNOWN** = not in the artefact. Artifacts: `analysis/mocca/` (`README.md` there regenerates every file). Scratch: `$TMPDIR/opencode/mocca/`.

## 0. Bottom line

| question | answer | label |
|---|---|---|
| Re-carve reproduces the campaign hash? | **yes** — 4,946,792 B, sha256 `a3eb30d3…c7d4a`, `e_entry 0x8048000` | **PROVEN** |
| shm object **name**? | `sprintf(buf,"/HarmanBecker.MoCCAV2.%d.%d", getpid(), counter++)` — built at run time, never a literal object name | **PROVEN** |
| shm **size / layout**? | page-rounded `28*slots + pagesize`; 28-byte header + N×28-byte slot records | **PROVEN** |
| Who creates vs opens? | whoever starts the application: `shm_open` with `O_CREAT`, then unmaps its RW view and keeps an RO one | **PROVEN** |
| How would another process find it? | only by name: scan `/dev/shmem` for `/HarmanBecker.MoCCAV2.<rootpid>.<0..16>` (mode `0700`, so root) | **INFERRED** |
| Deserializer entry format? | `u32 count; void** fns;` → `fns[id]`, id from the doorbell's 3rd word | **PROVEN** |
| Is the table at `0x84aaad4`? | **no** — that address is a wide global, and the only reference in the receiver is on an error path. **Correction to `CICROOT-MOCCA.md` §3.2** | **PROVEN** |
| Is the table in the dump at all? | **no** — runtime-only; zero `{count,pointer}` descriptors exist in `.data` | **PROVEN** (exhaustive scan) |
| Can a foreign process invoke a handler? | **yes at transport level**, if it uses an *unused* slot in the server's shm. Blocked only by the event byte layout and the function id | **INFERRED** |
| Is a pulse the reply trigger? | **no** — replies are synchronous `MsgReply`; this protocol *discards* pulses | **PROVEN** |

## 1. Carve check (read-only re-derivation)

| fact | value | label |
|---|---|---|
| boot IFS | `private/dumps/flash-20261215/fs0p2.img`, hdr at offset 0, machine 42, LZO block stream → 10,923,608 B | **PROVEN** |
| ELF object | `0x4CAEF8`, `e_entry 0x8048000`; PT_LOAD `0x8040000+4,613,188`, `0x84A7444+333,604`; extent 4,946,792 B; sha256 `a3eb30d3d5b8c6e646fb9c0629e0aae15cf89a488fe864e5be8245d1360c7d4a` | **PROVEN** |
| MoCCAv2 version in this build | `MoCCAv2 version is %s` `0x83ac9b8`, value `D2_5_R10_1042` `0x805c686` | **PROVEN** |

## 2. TASK 1 — the transfer area

### 2.1 The name (PROVEN)

`shm_open` has **exactly one call site in the whole binary**: `0x808cc22` (`pool 0x808ccfc`).

| addr | instruction | meaning |
|---|---|---|
| `0x808cbfe`/`0x808cc04` | `getpid()` → `r10 = r0` | creator's pid |
| `0x808cc0c`–`0x808cc16` | `0x807467c(r4=0x84aafb4, r5=1)` → `r7` | `__sync_fetch_and_add` on a global counter (body `0x8074688`–`0x8074692`: `*r4 += r5`, returns the **old** value) |
| `0x808cc18`–`0x808cc26` | `sprintf(r14, 0x83b13d4, r6=pid, r7=counter)` then `shm_open(r14, 0x0502, 0x01C0)` | format `"/HarmanBecker.MoCCAV2.%d.%d"` `0x83b13d4`; flags `0x0502` = `O_RDWR|O_CREAT|O_NOCTTY` **INFERRED**; mode `0700` **PROVEN** |
| `0x808cc2c`–`0x808cc38` | on failure, log and retry with a fresh counter, at most 17 tries (`0x808cc02 mov #17,r8`) | name collision avoidance |

So the object is **never** opened by a literal: `<pid>` is the creating process, `<n>` a per-process 0-based attempt counter, and no by-name lookup call exists anywhere in the path.

### 2.2 Size and layout (PROVEN, every field anchored)

Constructor `0x807b1d8`, five arguments `(this, arg2, arg3, arg4, arg5)`; arg2 → `+16` and to
`this+4`, arg3 → `+4`, arg4 → `+12`, arg5 → `+24` (**PROVEN** stores, below; the labels
*ownSlotIndex / slotCount / pagesPerSlot* are **INFERRED** from where those fields are consumed).
Size: `sysconf(11)` = page size `0x807b20e`; `28*arg3` `0x807b222`–`0x807b22c`; rounded up
`0x807b22e`–`0x807b238`; arg3 and arg4 default to 1 at `0x807b214`–`0x807b220`.

| offset | content | proof |
|---|---|---|
| `+0` | `u32` total size (page-rounded) | `0x807b2ac` (`mov.l r2,@r12`, r2 = local+8) |
| `+4` | `u32` slot count | `0x807b2a8` (`mov.l r13,@(4,r12)`, r13 = 3rd arg) |
| `+8` | `u32` size again (0 when count==1) | `0x807b2b6`; zeroed `0x807b24a` |
| `+12` | `u32` `pagesPerSlot * pagesize` (0 when count==1) | `0x807b2bc`; zeroed `0x807b24e` |
| `+16` | `u32` **own slot index** | `0x807b2b2` (r7 = local+4 = 2nd arg) |
| `+20` | `u32` a channel id (`ChannelCreate(2)`) | `0x807b2c0`/`0x807b2c6`; used as the "error channel" `0x805c83e`–`0x805c850` |
| `+24` | `u32` 5th ctor arg (role **UNKNOWN**) | `0x807b2c2` (`mov.l r1,@(24,r12)`, r1 = `@(60,r14)` = 5th stack arg) |
| `+28(i+1)` | slot record *i*, 28 bytes | lookup `0x807af28`: `base + 28*idx + 28` (`0x807af4a`–`0x807af50`) |

**Slot record** (28 B), initialised to `-1` field-by-field at `0x807b2d8`–`0x807b2e4`:

| off | content | proof |
|---|---|---|
| `+0` | `u32` owner **pid** | `0x807b37e` `getpid` (`0x8076bf8`) → store `0x807b384` |
| `+4` | `u32` channel A — owner's inbox, 8-byte `{cmd,value}` | created `0x807b332`→`0x807b344`; used `0x805c038`–`0x805c058` (`ConnectAttach(0, entry[0], entry[1], 0x40000000, 1)`) |
| `+8` | `u32` channel B — **reply**, 8-byte type 11 | created for **every** record, loop `0x807b304`→`0x807b30c`; received on `0x807b6ca`–`0x807b6d8` |
| `+12` | `u32` channel C — **component doorbell**, 12-byte messages | created `0x807b346`→`0x807b352`; `ChannelDestroy` on quit `0x806c080`; received at `0x806c054`–`0x806c05a` |
| `+16` | `u32` channel D — **event refill**, 8-byte messages | created `0x807b354`→`0x807b360`; becomes the event's `+24` at `0x806c0ec` → `0x808a958` |
| `+20`,`+24` | `u32` channels E, F | created `0x807b368`→`0x807b376`, `0x807b378`→`0x807b37c`; readers not identified |

`ChannelCreate` always takes `r4 = 2` (`_NTO_CHF_PRIVATE`); its call sites are `0x807b2c0`
(header `+20`) and `0x807b304`, `0x807b332`, `0x807b346`, `0x807b354`, `0x807b368`, `0x807b378`.

### 2.3 Create vs open, and the protection scheme (PROVEN)

| step | instruction | label |
|---|---|---|
| create/open | `0x807b272` `jsr 0x808cbb4(this)` — the function containing the `shm_open` | **PROVEN** |
| first mapping is RW, and **temporary** | `0x807b280`–`0x807b286` `mmap(fd,0,len,@(20,r14),prot 0x300)`; `munmap` at `0x807b3ce` once header and records are written | **PROVEN** |
| the resident view is **read-only** | `0x807b3bc`–`0x807b3ca` `mmap(fd,0,len,@(20,r11),prot 0x100)` → stored at `this+8` | **PROVEN** |
| per-slot protection | `0x807b130`–`0x807b13c`: `prot = 0x300` if `slot == own index (this+4)`, else `0x100` | **PROVEN** |
| `mmap` argument order | `0x807af5c`–`0x807af72`: `addr=0, len=r6, prot=r7, flags=1 (MAP_SHARED), fd=[sp], off=[sp+4]` | **PROVEN** |
| who runs the constructor | **exactly one** call site, `0x805c7ce`, in the application-start path that logs `application %s started (watchdog is %s)` `0x805c66e` and `MoCCAv2 version is %s` `0x805c684` | **PROVEN** |
| that caller is the process which starts applications | same binary: `execRootProcess` `0x83ad094`, `spawning child process %s` `0x83ad804`, `spawning child process failed` `0x83ad820`, `unexpected termination of process "%s"` `0x83acccf8` | **INFERRED** |

**Consequence.** The framework's mappings enforce owner-write / peer-read (`0x807b130`), but a *foreign root process* calling `shm_open` + `mmap(PROT_READ|PROT_WRITE)` itself is not bound by that check: `0x807af5c` takes its protection from **its** caller, and the object is `0700` (root only). **INFERRED**

### 2.4 Topology — the one thing the dump does not settle

`+4` (count) and `+16` (own index) both exist, and the per-slot RW/RO split only has meaning if
several processes share **one** object: **INFERRED** one shm, N slots, one slot per application,
created by the process that starts them. The `<n>` counter and the 17 retries argue the other way.
**UNKNOWN** — the same question as "can a foreign process be given a slot"; settled by
`ls -l /dev/shmem` with several MoCCA applications running (one name = shared, several = per-process).

## 3. TASK 2 — the deserializer table (and a correction)

Receiver object (ctor `0x806bf5c`): `+8` = process context / transfer-area owner `0x806bf84`,
`+12` = running flag `0x806bf7e`, `+16` = channel destroyed on quit `0x806bf86`, `+24` = **the
deserializer descriptor** `0x806bf7c` (3rd ctor arg), `+28` = 0 `0x806bf8a`.

Dispatch, all **PROVEN**, in the receive loop (entry `0x806c01c`):

| step | instruction |
|---|---|
| descriptor | `0x806c0be` `mov.l @(24,r10),r1` |
| count guard | `0x806c094` `mov.l @r1,r1`; `0x806c096` `cmp/hs r1,r6` — out of range logs `Could not find deserialization function for id %i` `0x83ae604` (`0x806c0a6`) |
| base | `0x806c0c4` `mov.l @(4,r1),r1` |
| index | `0x806c0c2` `r0 = msg[2]`; `0x806c0c6` `shll2 r0`; `0x806c0ca` `mov.l @(r0,r1),r8` |
| call | `0x806c0f2` `jsr @r8` with `r4` = the event object |
| release | `0x806c0f6`–`0x806c108`: handler `r0` saved, and if non-null its vtable slot 3 (`*(*(r0)+12)`) is called |

An **entry is a 4-byte code pointer**, selected by `fns[id]`, where `id` is the third word of the
doorbell; the descriptor is `{u32 count; void** fns;}`. **PROVEN**

**Correction to `CICROOT-MOCCA.md` §3.2** — `0x84aaad4` is *not* the table:

| claim | evidence | label |
|---|---|---|
| it is a wide global, not a table | `pv.py 0x84aaad4` returns ~300 distinct loading sites across the text — a base pointer for offset access | **PROVEN** |
| its only reference **inside the receiver** is on the error path | `0x806c0a0` loads it into `r1`, `0x806c0aa` stores it into the log/assert local, `0x806c0b6` passes `0x84aaad4+17` as the `id %i` argument | **PROVEN** |
| no static `{count,pointer}` table exists | mechanical scan of all 333,604 B of `.data`: **0** pairs where `ptr` addresses `count` consecutive code pointers | **PROVEN** |
| the table is runtime-only | it arrives as the receiver ctor's 3rd argument (`0x806bf7c`) via `0x805c3f0`, i.e. from the process-context object | **PROVEN** path / **UNKNOWN** contents |

**INFERRED:** contents are filled by the registry as each method registers, so `id` = registration index (`CICROOT-MOCCA.md` §3.3) and the table is per-process. Contents and the function-id numbering are **not recoverable from the dump**; `--dsitrace` (literal `0x83af6a8`) logs name → id at use.

## 4. TASK 3 — the client's minimum job

The wire, all **PROVEN**:

| direction | size | fields | proof |
|---|---|---|---|
| doorbell → slot `+12` | **12 B** | `{u32 type, u32 slotIndex, u32 funcId}` | `0x806c044`–`0x806c04e` `memset(msg,0,12)`; `0x806c054`–`0x806c05a` `MsgReceive(this+16,msg,12)`; type `0x806c064`; `msg[1]` → slot lookup `0x806c08e`; `msg[2]` → table index `0x806c0c2` |
| doorbell reply | 0 B | `0` accepted, `1` error | `0x806c0de` `MsgReply(rcvid,0,0,0)`; `0x806c124` `MsgReply(rcvid,1,0,0)` |
| type `6` | — | terminate: reply `1`, `ChannelDestroy(this+16)`, thread exits | `0x806c066`–`0x806c080` |
| type `7` | — | component request (only value that reaches the table) | `0x806c086` |
| refill → slot `+16` | **8 B** | `{u32 ?, u32 nBytes}`; reader adds `nBytes` to its position | `0x808ab3c` `MsgReceive(+24,buf,8)`; `0x808ab56`/`0x808ab5e` `pos += buf[1]` |
| reply → slot `+8` | **8 B** | `{u32 11, u32 value}` | `0x807b6ac`: `MsgReceive(entry+8,8)`, `cmp/eq #11` `0x807b6da`, return `buf[1]` `0x807b6de` |
| owner inbox → slot `+4` | **8 B** | `{u32 cmd, u32 value}`, `cmd ∈ {1,2,3}` | `0x807b4fc` `{1,arg}`, `0x807b460` `{2,arg}`, `0x807b5bc` `{3,0}`; all `ConnectAttach` + `0x807822c` |

The payload itself is **not** a message: it lives in the slot's data region and the handler reads it
through a bounded stream. `0x808a92c` builds that object as
`{vtable 0x83b0ecc, base, base, pos=0, len/flags=8, rcvid=-1, chid}` (`0x808a942`–`0x808a958`); base
comes from `0x807b662(transferArea, msg[1])` (`0x806c088`), `chid` is `receiver+20` = slot `+16`, and
reads are bounds-checked against `+12`/`+16` in `0x808a9c8` (vtable slot 5). **PROVEN** for the
object; **INFERRED** that the slot region carries the serialized request.

**What is missing from the dump, precisely:** (1) the byte layout of `CHBServiceRequestEvent` /
`CHBMOSTDeviceRequestEvent`, produced by generated serializers (`CHBIPCEvent.cpp` `0x83ae7f0`,
`CHBEvent.cpp` `0x83ae888`); (2) the function id — registration-order dependent, runtime-only (§3);
(3) whether a foreign process may occupy an unused slot — hinges on §2.4.

## 5. TASK 4 — the transport trigger (there is no pulse)

| claim | evidence | label |
|---|---|---|
| the reply is a synchronous `MsgReply`, not a pulse | `0x806c0de` replies to the doorbell **before** running the handler (`jsr @r8` at `0x806c0f2`); `0x808ab04` replies `1` to the refill message's `rcvid` | **PROVEN** |
| the refill reader **discards** pulses | `0x808ab3c`–`0x808ab4a`: `jsr MsgReceive`, `tst r0,r0`, `bt.s 0x808ab3c` — `MsgReceive` returns 0 for a pulse and the loop continues on 0 | **PROVEN** |
| the pulse machinery here is another protocol | `MsgSendPulse` sites belong to `MSS-NAL::serviceNeeded` (`0x82b9e00`, string `0x82b9e64`), `HBTimer` (`0x83af1d4`) and the error-handler thread | **PROVEN** |
| connection naming is numeric, never textual | `ConnectAttach(nd=0, pid, chid, 0x40000000, 1)` — index `0x40000000` = side channel; no `name_open`/`name_attach` anywhere in the path (`0x807b48e`–`0x807b494`, `0x805c840`–`0x805c84e`, `0x806c1e0`) | **PROVEN** |

So the client learns "accepted" from the doorbell reply, and results arrive either in the shared
region or as an 8-byte `{11,value}` message on the slot's `+8` channel. A client that wants to
*receive* must therefore own (or be named in) a slot record.

## 6. What a minimal native client must do

1. **Run as root.** The object is created `0700` (`0x808cc26`, mode `0x01C0`); no other uid can open it.
2. **Find the host's pid** (`pidin`) — the name embeds the creator's pid (`0x808cc18`–`0x808cc1e`).
3. **Open by name**: scan `/dev/shmem` for `/HarmanBecker.MoCCAV2.<pid>.<n>`, `n = 0..16`
   (`0x808cc02` retries 17 times). Never guess — the name is built with `getpid()`.
4. **`shm_open` + `mmap(PROT_READ|PROT_WRITE, MAP_SHARED)`** the whole object: the framework's
   0700/RO rules apply only to mappings it makes itself (`0x807af5c`, `0x807b130`).
5. **Read the header**: size `+0`, slot count `+4`, **the host's own slot index** `+16`, the host's
   error channel `+20` (`0x807b2ac`–`0x807b2c6`).
6. **Pick an unused slot** `i` with `slotCount > 1` and `record[i]+0 == -1` (records start all `-1`,
   `0x807b2d8`–`0x807b2e4`). Fix `i` once, keep it.
7. **Fill `record[i]`** with your pid at `+0` and your `ChannelCreate(_NTO_CHF_PRIVATE)` channels at
   `+4` (inbox) and `+8` (reply), so the host can reach you (`0x805c038`, `0x807b6ac`).
8. **Write the serialized event** into slot `i`'s data region (record `+28(i+1)`; first word is the
   event's own 8-byte header, `len/flags` start at 8 — `0x808a950`). Layout **UNKNOWN** (§4).
9. **Send the 12-byte doorbell** `{7, i, funcId}` with `MsgSend` to the **host's** slot channel
   `+12`. `funcId` **UNKNOWN** — from `--dsitrace`, or by the hub's registration order.
10. **Expect `0`** from the doorbell and nothing else there (`0x806c0de`); a wrong slot or id yields
    `1` plus the log line at `0x83ae650` ("cannot find transfer area for process %d or deserialization
    function", emitted at `0x806c114`).
11. **Read the result** from the shared region and/or `MsgReceive` an 8-byte `{11,value}` on your own
    reply channel (slot `+8` semantics, `0x807b6ac`). Do not wait for a pulse: none is sent.
12. **On teardown** send `{3,0}`-style traffic to the host's `+4` inbox (`0x807b5bc`) — never type 6,
    which destroys the host's channel and ends its receiver thread (`0x806c066`–`0x806c080`).
13. **Do not** try to re-derive the byte layout or the function id offline: both are runtime state.

**Feasibility.** Steps 1–7 are mechanical and provable from the dump; 8 and 9 are the two facts
still missing. There is no *designed* foreign entry point — the protocol assumes the client was
started by the host. But the enforcement of that assumption lives only in the framework's own mapping
calls, so an unused slot plus a root-opened object is enough to reach the deserializer: a way in,
not a supported interface.

## 7. Evidence index

`analysis/mocca/` — `gen.sh` regenerates every dump; `README.md` maps file → address range → claim.
Bodies quoted above: `t7_shm_open.txt` (name/flags), `t7_transfer_ctor.txt` (size, header, records,
channels, mappings), `t7_receiver.txt` (doorbell, dispatch, reply order), `t7_receiver_ctor.txt`
(`+24` = table), `t7_event_ctor.txt` + `t7_event_refill.txt` (the stream), `t7_reply_wait.txt`,
`t7_cmd_send_1/2/3.txt`, `t7_app_start.txt` (the only caller), `t7_pulse_mssnal.txt`.

Nothing else in `private/dumps/` holds this protocol: `HmiMain.elf` has neither `/HarmanBecker.MoCCAV2` nor `CHBReceiverThread` and imports no `ChannelCreate`/`ConnectAttach`/`MsgReceive` (only `MsgSend`), so the **client half is in no artifact we hold**. **PROVEN** (exhaustive grep)
