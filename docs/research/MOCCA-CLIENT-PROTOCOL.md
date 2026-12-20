# MOCCA-CLIENT-PROTOCOL — slot claiming, the envelope, the reply, the serializers

Date 2026-12-17. Offline static analysis; nothing ran on the car. Answers campaign target **T8**
(`DECOMPILATION-CAMPAIGN.md`), continuing `docs/MOCCA-TRANSFER.md` (T7) — its facts are used, not
re-derived. Labels: **PROVEN** = instruction quoted with its address; **INFERRED** = reasoning on quoted
evidence; **UNKNOWN** = not in the artefact. Artifacts: `analysis/mocca-client/` (`README.md` there
regenerates every file); scratch `$TMPDIR/opencode/mocca-client/`.
Carve re-verified for this target: 4,946,792 B, sha256 `a3eb30d3…c7d4a` — **PROVEN**.

## 0. Bottom line

| question | answer | label |
|---|---|---|
| Does the host validate a peer slot? | **No.** No pid check, no channel check, no handshake, no "live" bit anywhere on the receive path. The only guard is `slotIndex < slotCount`. | **PROVEN** |
| What must a newcomer write to claim a slot? | Its bytes into page *i*, plus its own 28-byte record at index *i* **only if** it wants the host to call it back. The host never reads the record. | **PROVEN** |
| Is the argument blob in the doorbell message? | **No.** The doorbell is 12 B; the payload lives in slot *i*'s page and its **length is not in the shm at all** — it arrives in a separate 8-byte "grant" message. | **PROVEN** |
| Is there a generic wrapper in the shm? | No length prefix. The payload is a serialized *event object*: a 16-byte base header, then 16-byte tagged parameter variants. | **PROVEN** (shape) / **UNKNOWN** (order) |
| What does the caller get back? | Exactly two `MsgReply`s: doorbell `0`, and grant `0` (more expected) or `1` (done). No result payload. | **PROVEN** |
| Does the host contain an *encoder* for these three ops? | **Not identified** — the generic writer exists and is used, but no serializer for `CHBMOSTDeviceRequestEvent` has a static anchor. | **INFERRED** (§4) |
| Can a native client do the three ops today? | **Transport: yes, provably. Content: no** — funcId and payload field order are still missing. | — |

## 1. TASK 1 — slot claiming

### 1.1 The object is shared — proof is in the fd

| fact | evidence | label |
|---|---|---|
| creation is skipped if the object already has an fd | `0x808cc06` `cmp/eq #-1,r0` / `0x808cc0a` `bf 0x808cc50` | **PROVEN** |
| the fd is made **inheritable across exec** | `0x808cc6e`–`0x808cc82`: `fcntl(fd,F_GETFD=1)` → `fcntl(fd,F_SETFD=2, flags & ~1)` — bit 0 = `FD_CLOEXEC`, cleared by `0x808cc78` `mov #-2,r1` + `0x808cc82` `and r1,r6` | **PROVEN** |
| size fixed after creation | `0x808cc8a` `ftruncate(fd, size)` | **PROVEN** |
| the name embeds the **creating** pid | `0x808cc18` `sprintf("/HarmanBecker.MoCCAV2.%d.%d", getpid(), counter)` | **PROVEN** (T7) |

One process creates and `ftruncate`s it, then hands the *fd* down; children rebuild the transfer-area
object over the inherited fd. **INFERRED:** one object, N slots, one per MoCCA instance — the only
reading under which the per-slot RW/RO map means anything. **UNKNOWN:** whether this build ever runs
with N>1 (needs `ls -l /dev/shmem` on the car).

### 1.2 Where a slot lives in the file

| quantity | value | proof |
|---|---|---|
| header/record span `HDR` | `page_round(28*slotCount + pagesize)`; header `+0` and `+8`; **0 when slotCount==1** | `0x807b22e`–`0x807b238` (rounding), `0x807b2ac`/`0x807b2b6` (stores), `0x807b24a`/`0x807b24e` (zeroing) |
| per-slot span `STRIDE` | `pagesPerSlot * pagesize`, default 1 page; header `+12` (**0 when slotCount==1**) | `0x807b23a`/`0x807b248`/`0x807b2bc`; default `0x807b21c`–`0x807b220` |
| file length | `HDR + slotCount*STRIDE` | `0x807b250`–`0x807b26e`, stored as the `mmap`/`ftruncate` length |
| slot *i* page offset | `HDR + i*STRIDE` | `0x807b0fc` maps `(offset=r5, len=r6)` and advances both per iteration (`0x807b15a` `add r10,r11`) |
| slot *i* record | `RObase + 28*(i+1)` | `0x807af4a`–`0x807af50` |

### 1.3 The record, and who writes it

28 bytes, all fields set to `-1` for **every** record (`0x807b2d8`–`0x807b2e4`). Then **only
`record[ownSlotIndex]` is filled**, with no check that it was free:

| off | field | proof |
|---|---|---|
| `+0` | owner pid — `getpid()`, stored unconditionally | `0x807b37e` `jsr 0x8076bf8` / `0x807b384` `mov.l r0,@r8` |
| `+4` | inbox channel, 8-byte `{cmd,value}` | `0x807b332`→`0x807b344` |
| `+8` | second channel, created for *every* record in the ctor's first loop | `0x807b304`→`0x807b30c` |
| `+12` | component doorbell (12-byte messages) | `0x807b346`→`0x807b352` |
| `+16` | refill / grant channel (8-byte messages) | `0x807b354`→`0x807b360` |
| `+20`,`+24` | two more channels | `0x807b368`→`0x807b376`, `0x807b378`→`0x807b37c` |

There is **no liveness bit and no atomic claim.** A slot is "live" exactly when someone wrote a non-`-1`
pid at `record[i]+0` — a condition the framework itself never tests.

### 1.4 Decisive: the receive path never looks at a record

| step | instruction | reads a record? |
|---|---|---|
| `memset(msg,0,12)`; `MsgReceive(receiver+16, msg, 12)` | `0x806c04a`/`0x806c054`–`0x806c05a` | no |
| type `7` reaches the table (`6` = quit) | `0x806c064`–`0x806c086` | no |
| `payloadBase = 0x807b662(transferArea, msg[1])` | `0x806c08a` | **no** — the *map array* |
| `0x807b662(ta,i) = ta->map[i].base`, `i < ta+16 = slotCount` | `0x807b67c`–`0x807b688` | no |
| id guard `msg[2] < desc->count`; `fn = desc->fns[msg[2]]` | `0x806c094`–`0x806c0ca` | no |
| `MsgReply(rcvid,0,0,0)` — **before** the handler | `0x806c0de` | no |
| stream over `payloadBase`; handler `jsr @fn` | `0x806c0e2`–`0x806c0f2` | no |

Records are read on the **send** side only: `sendEvent` does `slot_lookup(ta, peerIdx)` (`0x806baa8`)
then `ConnectAttach(0, rec->pid, rec->+12, 0x40000000, 1)` (`0x806bae6`) and `…rec->+16`
(`0x806bb1e`). `0x807b4fc(ta, peerIdx)` sends `{1, peerIdx}` to **your own** inbox
(`rec2 = slot_lookup(ta, header->ownSlotIndex)`, `0x807b526`–`0x807b532`) — local bookkeeping, not a
remote claim. **A record is a published self-description, written by its owner and read by its peers.**

### 1.5 What a newcomer must write (**PROVEN** mechanically; the mmap note is **INFERRED**)

1. Read `slotCount` = header `+4`; recompute `HDR`/`STRIDE` yourself — header `+8`/`+12` are **0** while
   `slotCount==1` (`0x807b24a`–`0x807b24e`).
2. Pick `i < slotCount`, preferably `record[i]+0 == -1`. With `slotCount==1` only `i = 0` exists — it
   still works (the creator maps it RW, the receiver reads it) but collides with its own traffic.
3. `mmap` the file `PROT_READ|PROT_WRITE, MAP_SHARED` yourself: the `0x300`/`0x100` split (`0x807b136`)
   is applied by *its* mapping calls only, not to a foreign `mmap`.
4. Write the payload at `HDR + i*STRIDE` (≤ `STRIDE`); write `record[i]` = your pid + channels for
   call-backs; optionally `MsgSend({1,i}, 8)` to `record[host].+4` (`0x807b4fc`) — **INFERRED** useful.## 2. TASK 2 — the event envelope

### 2.1 The doorbell (12 B, **PROVEN**)

| off | field | proof |
|---|---|---|
| `+0` | `type`: `7` = request (only value reaching the table), `6` = terminate | `0x806c064`–`0x806c086` |
| `+4` | `slot` = **the sender's** index; the receiver reads the payload from *that* page | `0x806c08e` → `0x807b662` |
| `+8` | `funcId`, table index | `0x806c0c2`–`0x806c0ca` |

The sender builds exactly this: `msg[0]=7` (`0x806bc68`), `msg[1]=*(this+48)`, `msg[2]=*(classinfo+8)`
(`0x806bc76`/`0x806bc7c`), `nbytes=12` through the retrying wrapper (`0x806bc8e`–`0x806bc9c`).

### 2.2 Nothing follows it on the wire — the length is a separate message

| message | size / channel | fields | proof |
|---|---|---|---|
| grant | 8 B, to `record[host].+16` | `{u32 type, u32 n}`; `type 8` = more may follow, `9` = final chunk; `n` = bytes valid in the page | read `0x808aa7a`–`0x808aa90` (`cmp/eq #9` clears "expect more", `#8` tolerated, else error bit); mirrored by the writer `0x808acee`–`0x808ad04` (`local[0]=8`, `local[4]=cursor offset`) |
| pulse | — | **discarded**: `MsgReceive` returning 0 loops | `0x808aa70`–`0x808aa72`, `0x808ab48`–`0x808ab4a` |

### 2.3 The stream object, and why the first read blocks

`CHBByteStream` (ctor `0x808a92c`, vtable `0x83b0ecc`):

| off | field | proof |
|---|---|---|
| `+0` | vtable; slot 5 = `read(dst,n)` at `0x808a9c8` | `0x808a942`/`0x808a96c`; vtable `[5]=0x0808a9c8` |
| `+4` / `+8` | base / cursor | `0x808a944` / `0x808a94e` |
| `+12` | bytes available — **initialised to 0** | `0x808a94a` |
| `+16` | flags — initialised to `8` = "expect more" | `0x808a950`; bit tests `0x808ab24`–`0x808ab28` |
| `+20` | `rcvid` of the pending grant, `-1` | `0x808a954` |
| `+24` | grant channel (= `record[own].+16`) | `0x808a956`/`0x808a958` |

`read()` copies `min(avail,n)`; on exhaustion it sets `avail=0`, resets the cursor to `+4` (**the page is a
ring**), `MsgReply(pendingRcvid, 0, …)` (`0x808aa2a`–`0x808aa32`), then `MsgReceive(chid,buf,8)`,
discarding pulses, taking `buf[1]` as the new `avail` (`0x808aa64`–`0x808aa7c`). Since `avail` starts at
0, **the handler's first read always blocks until a grant arrives** — the client must send the grant, not
merely the doorbell; the bytes are then consumed in the order the decoder asks for them.

### 2.4 What those bytes are (input to §4)

| fact | evidence | label |
|---|---|---|
| the payload is a serialized **event object**, not raw args | each event class has a `{char* name; u32 fn; u32 classId}` decoder entry in a sorted 115-entry table; `CHBMOSTDeviceRequestEvent` at `0x83a7d64` → `fn 0x805111c`, `classId 0x0c` | **PROVEN** |
| the class fn reads a **16-byte base header** into `obj+40` | `0x805111c` → `0x80514c8` → `0x8064040`: `r5=obj+40`, `r6=16`, `r0=vtable[5]`, `jsr @r0` | **PROVEN** (`0x8064058`–`0x8064064`) |
| header word 1 (`obj+44`) is the **function id** and drives a switch | `0x8263300`–`0x82633b8` compares `*(evt+44)` with `0x0101`, `0x0102`, `0x0104` (constants `0x8263432`/`34`/`36`) | **PROVEN** (cmp) / **INFERRED** (meaning) |
| arguments are **16-byte tagged variants**, not packed scalars | `0x80536f4`: element = `*(obj+8) + (idx<<4)`, bound `0x3d4`; count at `obj+0` (`0x8053ab4` `mov.l @r4,r8`) | **PROVEN** |
| the stub then calls the component via its vtable | `0x8263354` `r1=@(20,r1)`; `jsr @r1` with `r5=&variant` (`0x8263358`) | **PROVEN** |
| variant tags, the other 12 header bytes, per-op field order | not decoded here | **UNKNOWN** |

## 3. TASK 3 — the reply

| claim | evidence | label |
|---|---|---|
| the doorbell is replied **before** the handler runs: 0 = accepted, 1 = error | `0x806c0de` `MsgReply(rcvid,0,0,0)`; `0x806c124` `MsgReply(rcvid,1,0,0)`; handler `jsr @r8` at `0x806c0f2` | **PROVEN** |
| each grant gets **exactly one** reply: `0` from `read()` when more is wanted, `1` from `release()` | `0x808aa2a`; `0x808aaf4`–`0x808ab06`; pending rcvid cleared both times; `and #-9` at `0x808ab06` means `release()` only waits for another message if **no** grant was pending (`0x808ab2c`) | **PROVEN** |
| `1` on the *grant* = done; `0` = "chunk consumed, send the next" | writer treats `1` as accepted and clears its pending flag (`0x808ad08`–`0x808ad16`); labels `"transfer denied"` / `"unknown response to transfer request"` `0x83ae558`/`0x83ae57c` | **INFERRED** |
| **no result payload comes back on this path** | after the handler the receiver only calls the release hook and the stream destructor (`0x806c0f6`–`0x806c10a`); nothing writes a response event | **PROVEN** (absence) |

**How not to block forever:** every message on the doorbell or grant channel is replied exactly once and
synchronously. Send the doorbell with a timeout; on `1`, stop. Send the grant and expect `0` or `1`; never
wait for a second reply to the same message, and never expect one on `record[].+8` — its reader
(`0x807b6ac`, 8-byte `{11,value}`) belongs to the *sender's* own connection bookkeeping.

## 4. TASK 4 — the serializers

| claim | evidence | label |
|---|---|---|
| a **decoder** for every event class exists here | 36 static sites call the header reader `0x8064040`; the 115-entry table maps names → decoders; the `HBMOSTDevice` stub `0x82632e8` decodes and dispatches | **PROVEN** |
| a **writer** stream exists here | `vt 0x83ae4d0`, ctor `0x808abc4`, `write()` = vtable[5] = `0x808ac88` (copies into the ring, then `MsgSend({8,cursor},8)`, `0x808acee`–`0x808ad04`) | **PROVEN** |
| its only user is the sender thread | `0x808abc4` has exactly one call site: `0x806bcc4` in `CHBSenderThread::sendEvent` | **PROVEN** |
| `sendEvent` picks the serializer **by class name at run time** | `strcmp` binary search over 12-byte entries (`0x806bb66`–`0x806bb8a`); miss → `"Could not find Serialization info for %s"` `0x83ae518`; the base comes from an object field (`0x806bb7c`), no static table holds it | **PROVEN** |
| the static 115-entry table holds **decoders**, not encoders | every checked entry `fn` (`0x805111c`, `0x80514c8`, `0x805fe6c`, `0x8061bd0`) reads *from* a stream into the object | **PROVEN** (4 checked) / **INFERRED** (rest) |
| a serializer for `CHBMOSTDeviceRequestEvent` | not found; `"CHBMOSTDeviceProxy.cpp"` `0x83afba0` has **zero** references in either `PT_LOAD` | **UNKNOWN** / **INFERRED absent** |

**Verdict:** the provider has a full **decode** side for `HBMOSTDevice` requests (it is the callee) plus a
generic **encode** side for its own sends. What it does not demonstrably hold is the client-side proxy
for `CHBMOSTDeviceRequestEvent`; its file name is in `.rodata` but unreferenced, so the encoder for these
three ops is **not recoverable from this artefact** — and not *proven* absent either, since `sendEvent`
takes serializers from a run-time table the component loader could fill (§5.3 settles it).

## 5. TASK 5 — the verdict

### 5.1 What is provable today (transport)
```
 1. root only (shm is 0700, 0x808cc26)
 2. find the host: pidin -> the pid in "/HarmanBecker.MoCCAV2.<pid>.<n>", n = 0..16 (0x808cc02)
 3. shm_open(name, O_RDWR); mmap(0, len, PROT_READ|PROT_WRITE, MAP_SHARED, fd, 0),
    len = HDR + slotCount*STRIDE   (recompute: header +8/+12 are 0 while slotCount==1)
 4. slot i: 0 <= i < header+4; prefer record[i].pid == -1; with slotCount==1 use i = 0
 5. write the serialized event at file offset HDR + i*STRIDE       <-- BYTES UNKNOWN (§5.2)
 6. publish record[i] = { my pid, my inbox chid, my reply chid, ... }   (call-backs only)
 7. doorbell: MsgSend({u32 7, u32 i, u32 funcId}, 12) -> record[host].+12   <-- funcId UNKNOWN
 8. grant:    MsgSend({u32 8, u32 n}, 8) -> record[host].+16; expect reply 0 or 1
 9. read nothing else; no result payload exists on this path
```

### 5.2 What is missing, precisely

| missing | why it cannot be produced offline | how it is settled |
|---|---|---|
| `funcId` for the three ops | dense registration index (`registry->count-1`, `0x808c6e4`) assigned at run time over everything the host registers; the table is a run-time `{count,fns}` (`0x806bf7c`) | `--dsitrace=` / `MOCCA_DSITRACE` (literals `0x83af6a8`, `0x83af6f0`) log `name -> id` at use |
| the payload field order | the inverse of the decoder that *is* here (`0x82632e8` + per-funcId helpers + the variant accessor `0x80536f4`), but it is a parameter-object graph, not a flat struct | decode `0x82632e8`'s branches and the variant tag table, **or** observe one real request |
| whether a slot may be taken | depends on the object ever being built with `slotCount > 1` | `ls -l /dev/shmem` + `pidin` with several MoCCA apps running |

### 5.3 Routes, cheapest first

1. **Observe a real request** — map the object `PROT_READ`-only and copy the slot pages plus
   `record[*].+12` traffic. Every request that already flows (e.g. HmiMain → video sink) is dumped
   verbatim, which yields `funcId`, the header and the variants — both unknowns at once.
2. **`--dsitrace` on a captured video start** — `name -> id` for the three ops, one line each.
3. **`pidin` / `ls -l /dev/shmem`** — settles `slotCount` and whether a foreign slot exists.

**Single most useful next step:** route 1 in the same session as route 3.

## 6. Corrections to earlier documents

| prior statement | correction | label |
|---|---|---|
| `MOCCA-TRANSFER.md` §2.4 "can a foreign process be given a slot" | not a question of permission: nothing on the receive path checks the caller (§1.4) | **PROVEN** |
| §6 step 8 "first word is the event's own 8-byte header" | the payload starts with the event's **16-byte** base header, read into `obj+40` | **PROVEN** |
| §4 "the payload itself is not a message" | correct, and stronger: the **length is in an ancillary message**, so the shm holds no self-describing envelope | **PROVEN** |
| §5 "results arrive in the shared region or as `{11,value}`" | for `type=7` neither happens; the result is not transported (§3) | **PROVEN** |

## 7. Evidence index

`analysis/mocca-client/` — `gen.sh` regenerates every dump; `README.md` maps file → range → claim: the
`c8_*.txt` bodies quoted above plus `c8_event_class_table.txt` (the 115-entry `{name,fn,classId}` table).
