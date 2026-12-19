# MOCCA-ENCODER — inverting the provider's decode path into a client's byte order

Date 2026-12-17. Campaign target **T10** (`DECOMPILATION-CAMPAIGN.md`). Offline static analysis; nothing ran
on the unit. Uses (does not re-derive) `CICROOT-MOCCA.md` §5 (op argument layouts), `MOCCA-CLIENT-PROTOCOL.md`
(transfer area, doorbell, stream) and `MOCCA-FUNCID.md` (registration order). Labels: **PROVEN** = instruction
quoted with its address; **INFERRED** = reasoning on quoted evidence; **UNKNOWN** = not in the artefact.
Artifacts: `analysis/mocca-encoder/` (`README.md` maps every file to the claim it supports); scratch
`$TMPDIR/opencode/mocca-encoder/`.

## 0. Bottom line

| question | answer | label |
|---|---|---|
| Are the serialization primitives recoverable? | **Yes — and they are bidirectional.** One primitive (`stream->vtable[5](ptr,n)`) reads on the decode side and writes on the encode side; the same class function does both. | **PROVEN** |
| Is there an encoder in this binary? | **Yes, for every class it can decode.** `sendEvent` builds a writer and calls the *same* class function the receiver calls, only with a writer instead of a reader. | **PROVEN** |
| What are the 16 header bytes? | One **opaque 16-byte block** transferred in a single `vtable[5](obj+40,16)`; the framework never reads them field-wise. Word 1 (`*(evt+44)`) is the only discriminator (compared with `0x101`/`0x102`/`0x104`), word 2 (`*(evt+48)`) a single value word. Words 0 and 3: no reader found. | **PROVEN** / **UNKNOWN** |
| What follows the header? | The event class's own fields, **one primitive call per field, in call order**. A derived class reads its fields in ascending object offset. | **PROVEN** |
| Argument field order for the three video ops? | **Not a byte order at all: the arguments are tag-addressed** (`0xC0000000+i`) inside a 16-byte-element container. | **PROVEN** (in memory) / **UNKNOWN** (on the wire) |
| `buildVideoConnection` recipe? | header + 2 declared integer fields (`source`, `sink`); the `u64` is **not** a parameter. Wire width of the two integers not pinned (1 vs 4 B). | **PROVEN** (order) / **UNKNOWN** (width) |
| `startVideoGrabbing` / `requestStartVideoSource` recipe? | header + **no declared fields** — the taste registers no parameter nodes for either op. | **PROVEN** |
| `byte*` pointer on the wire? | **No.** The pointer is host-local: the dispatcher stores the decoded word on its own stack and passes `&slot`. | **PROVEN** |
| `u64 sessionHandle` on the wire? | **No.** Declared nowhere in the taste; the single producer hard-codes `-1,-1`. | **PROVEN** |

## 1. Carve

`analysis/cicroot/CicHighEceUsaRoot.elf`, 4,946,792 B, sha256 `a3eb30d3d5b8c6e646fb9c0629e0aae15cf89a488fe864e5be8245d1360c7d4a` — matches the campaign; `analysis/mocca-encoder/gen.sh` regenerates every file below from it. **PROVEN**

## 2. The serialization primitives (TASK 1)

### 2.1 There is exactly one I/O primitive

`0x8064040` is the function the campaign called "the 16-byte header reader". Its whole body is:

| addr | instruction | meaning |
|---|---|---|
| `0x8064058` | `mov.l @r8,r1` | `r1 = stream->vtable` (arg2 = the stream) |
| `0x806405e` | `mov #16,r6` | length = 16 |
| `0x8064060` | `mov.l @(20,r1),r0` | **vtable slot 5** |
| `0x8064062`/`0x8064064` | `jsr @r0` / `add #40,r5` | call `slot5(obj+40, 16)` |
| `0x8064066` | `mov r8,r0` | returns the stream |

Slot 5 is `read` on one class and `write` on the other — both **PROVEN** from the two vtables:

| class | vtable | slot 5 | slot 3 |
|---|---|---|---|
| `CHBByteStream` (decode) | `0x83b0ecc` | `0x808a9c8` = `read(dst,n)` | `0x808abb4` = **empty function** |
| `CHBByteStreamWriter` (encode) | `0x83ae4d0` | `0x808ac88` = `write(src,n)` (`memcpy` into the ring, `0x808acb0`) | `0x808ac0c` |

**So "decoder" is the wrong word**: `0x8064040` moves 16 bytes *between an object and a stream*, in whichever
direction the stream points. Everything below applies unchanged to encoding.
### 2.2 The two request classes transfer the 16-byte header and nothing else

| class | class fn | evidence |
|---|---|---|
| `CHBServiceRequestEvent` (classId `0x8f`) | `0x8061bd0` → `jmp 0x8064040` | `e02` — assert `isType(obj,0x84b70dc)` then tail-jump |
| `CHBMOSTDeviceRequestEvent` (classId `0x0c`) | `0x805111c` → `0x80514c8` → `0x8064040` | `e03a`/`e03b` — `mov r5,r8` … `jsr 0x8064040` … `mov r8,r0` |

Both are *whole-class* functions: they transfer the base header and return. **PROVEN** for both.

### 2.3 The field primitives, and their widths

A class with real fields adds one call per field, each a 6-instruction thunk
`f(obj,&field)` = `obj->vtable[5](&field, N)`:

| thunk | N | width | evidence |
|---|---|---|---|
| `0x805244a` | 4 | 32-bit word | `mov #4,r6` `0x805244c`; `e08a` |
| `0x80528ea` | 2 | 16-bit word | `mov #2,r6` `0x80528ec`; `e08b` |
| `0x8064040` | 16 | base header block | §2.1 |
| `0x8073b78` | `*(&fld+12)` | count + that many bytes (`r5 = *(*(fld+8)+8)`) | `0x8073b8c`–`0x8073b9c`; `e08d` |
| `0x806e558` | `*(*(fld)+8)` | length-prefixed payload, then `slot5(*(&fld)+17, len)` | `0x806e56c`–`0x806e57e`; `e08c` |

### 2.4 Field order on the wire = call order in the class function

`0x8105dfc` (`CGMTPRequestEvent`'s continuation, called from `0x81063c2` right after the 16-byte header) issues,
in order, transfers at object byte offsets **4, 8, 12, 14, 16, 20, 44, 46, 48, 52, 76, 78, …** — monotonically
ascending, widths matching the thunk chosen (`e09`). **PROVEN** here; **INFERRED** as the general rule (a generated
serializer is emitted in declaration order). So **the payload is `[16-byte header][field0][field1]…` with no
count, no padding and no terminator** — the decoder asks for exactly the fields its class declares.

### 2.5 The "tagged 16-byte variants" are an in-memory argument container, not a wire record

| fact | evidence | label |
|---|---|---|
| `0x80536f4(container,i)` returns `*(container+8) + (i<<4)` | `mov.l @(8,r9),r0` `0x805370e`; `shld r1,r8` `0x8053712`; `add r8,r0` `0x8053714` | **PROVEN** |
| its bound is the constant `0x3d4` | `mov.w 0x8053722,r6` (=0x3d4) `0x8053702`, passed to `0x807bb8c` | **PROVEN** |
| a variant is 4 words; comparison is word0, then word1 (`-1` = "absent"), then the tail via `0x8067928` | `0x8062d9c`–`0x8062dd0` | **PROVEN** (`e05`) |
| arguments are addressed by **tag** `0xC0000000+i`, `i` bounded to `0..8` | `0x8053bd0`: `sub 0xC0000000`, `cmp/hi #8`, 9-entry halfword jump table at `0x8053c04` | **PROVEN** (`e10`) |
| one vtable slot per tag, each `(object field offset, tag)`: slot5→(+92,`…01`), slot6→(+108,`…02`), slot7→(+172,`…03`), slot8→(+236,`…04`), slot10→(+276,`…06`), slot11→(+296,`…07`) | `0x805402c`, `0x8054000`, `0x8053fd0`, `0x8053fa0`, `0x8053f40`, `0x8053f10` | **PROVEN** (`e11`) |

So the provider has **two** argument mechanisms: a positional one (declared taste parameters → field primitives)
and a tag-addressed one (a container at `object+16`). Only the first has a byte order I can name.
## 3. One decode end-to-end (TASK 2)

Receiver, all **PROVEN** (`e14`, and `MOCCA-TRANSFER.md` §3):

| step | instruction | bytes consumed |
|---|---|---|
| `MsgReceive(chid,msg,12)` | `0x806c054` | 12 (doorbell: `{7, slot, classId}`) |
| `base = map[msg[1]]` | `0x806c08a` | 0 |
| `fn = fns[msg[2]]`, guard `msg[2] < count` | `0x806c0c2`–`0x806c0c6` | 0 |
| `MsgReply(rcvid,0,0,0)` — before the handler | `0x806c0de` | 0 |
| `CHBByteStream(stream, base, ta+20)` | `0x806c0e2` | 0 |
| `fn(&stream, base, ta+20)` | `0x806c0f0`–`0x806c0f2` | everything below |
| `vtable[3]` on the return value | `0x806c102`–`0x806c106` | 0 — and it is the **empty** `0x808abb4` (§2.1) |

Then the class function, for a **generic request** (`0x8061bd0`→`0x8064040`):

| order | read | size | object destination |
|---|---|---|---|
| 1 | `slot5(dst,16)` | 16 | `obj+40` … `obj+55` — word1 → `obj+44`, word2 → `obj+48` |

For a **class with fields** (`0x8105dfc`): header block first, then one `slot5` per field, in the offsets listed
in §2.4.
### 3.1 `startVideoGrabbing(ESink)` — what is actually on the wire

* `ESink` values are **PROVEN**: `0x01` HU, `0x02` RSE_left, `0x03` RSE_right (`0x81bcb54`–`0x81bcb64`; taste text `0x84283ac`).
* The taste registers **three** parameter nodes for this class and they are `brightness`, `contrast`,
  `yoffsetoffset` (`0x81b7d5a`, `0x81b7d8c`, `0x81b7db2`). There is **no** parameter node for
  `startVideoGrabbing`, `stopVideoGrabbing`, `requestStartVideoSource` or `requestStopVideoSource` —
  **PROVEN** by the complete `0x807203c` call list in `taste_vs.txt` (3 sites).
* The body still reads a byte: `0x81b4b20`–`0x81b4b70` converts *two* parameter bytes (source and sink) to
  names and forwards to `*(this+36)` with `r7 = 1`.

**Consequence:** the ESink byte does **not** come from a declared field — it comes from the tag-addressed
container (§2.5): one byte of payload, position decided by the tag, not by an offset. **INFERRED** from the absence of a declared field plus the body's two-byte read.

### 3.2 `requestStartVideoSource(byte* source)`

Body `0x81b59e0`: `mov.b @r8,r2` (`0x81b59fa`) dereferences arg2, then compares it with `this+0x159`
(`0x81b59fc`); if different it starts timer id 70 (`0x808b570(this+0x1a0,70,1)`, `0x81b5a26`). No declared
parameter node. A *value* byte, not a pointer — see §4.

### 3.3 `buildVideoConnection(source:u8, sink:u8, sessionHandle:u64)`

Adapter `0x81bf7f8` (the implementation node's code pointer, `MOCCA-FUNCID.md` §4):
`0x8072b14(methodNode 0x84bde7c, paramNode 0x84bde6c "source", &local+4)` at `0x81bf810`–`0x81bf81a`,
the same for `0x84bde5c "sink"` into `local+8` at `0x81bf81e`–`0x81bf822`, then the log format
`…buildVideoConnection(source = %i, sink = %i` (`0x842ac08`, `0x81bf82a`), then
`0x81bf842 jsr 0x81bf710` with `r5 = extu.b(source)`, `r6 = extu.b(sink)` and a **pushed literal `-1,-1`**
(`0x81bf83a`–`0x81bf848`) as the `u64`. Body `0x81bf710`: `mov.b r5,@r14` `0x81bf728`,
`mov.b r6,@r9` `0x81bf72e`, then the 64-bit pair from the stack `0x81bf732`/`0x81bf736`.

The taste declares exactly two parameters for it — `source` and `sink` — and the same two for
`removeVideoConnection` (`taste_cm.txt`, 4 `0x807203c` sites) — **PROVEN**.

## 4. The pointer and the u64 (TASK 4 — the inversion itself is §2.3–2.4 and §5)

| case | resolution | label |
|---|---|---|
| `byte*` in `requestStartVideoSource` | The dispatcher **synthesises** the pointer: it copies the event's value word `*(evt+48)` into its own stack slot (`0x82633ac`, `0x82633d2`: `mov.l r1,@(56/60,r14)`) and passes that slot's address (`0x82633b4`/`0x82633da`: `add #56/60,r5`) — never a wire pointer. A pointer written by a foreign client would be meaningless and is never read from the payload. | **PROVEN** |
| u64 `sessionHandle` | Not declared (only `source`,`sink`), and its only producer hard-codes `-1,-1` = `NO_SESSION`. So the framework supplies it; a client neither can nor must send it. | **PROVEN** |
**A foreign client therefore writes values, never pointers.** That is what makes the ops callable at all.

## 5. Verdict per op, and exactly what is missing

| op | verdict | label |
|---|---|---|
| `startVideoGrabbing` | header + **one value byte** (ESink `01/02/03`), carried in the tag-addressed container, not in a named field. | **PROVEN** (no declared field) / **INFERRED** (one byte) |
| `requestStartVideoSource` | header + **one value byte** (the source enum byte `0x81b59e0` compares). | same |
| `buildVideoConnection` | header + `source` then `sink`, both integers, then **nothing** (`sessionHandle` absent). | **PROVEN** (order, absence) / **UNKNOWN** (integer width) |

Three gaps, each with its own settling observation:

1. **The class that carries the video ops' arguments is not in this binary.** The 78 static classes
   (`e16_class_table.tsv`, `0x83a7cec`…`0x83a8088`) contain no video class; the interface names that do exist are
   `VideoSinkDevImpl.{SPVideoSinkDTCCtrl,HBMOSTDevice,SGVideoManagementClient}` (`0x83a8934`/`0x83a8958`/`0x83a8978`),
   and the most likely carrier is the generic `CHBMOSTDeviceRequestEvent` (classId `0x0c`, header-only fn, §2.2).
   **INFERRED**: the per-interface request class is generated plugin code.
2. **Header words 0 and 3 have no reader.** Only `+44` (function code, compared with `0x101`/`0x102`/`0x104`
   at `0x8263300`/`0x826337e`/`0x82633b6`) and `+48` (a value word, `-2` sentinel at `0x82633e6`) are interpreted.
   Their meaning is **UNKNOWN**.
3. **The integer width of `source`/`sink`** is decided by the parameter node's declared type, which the trace
   reader `0x80722c4`/`0x8072244` only checks (`cmp/eq #1` at `0x80722d8`, `cmp/eq #2` at `0x8072266`) but does
   not expose as a size. **UNKNOWN** — 1 vs 4 bytes.

## 6. Corrections to earlier documents (found while inverting)

| prior statement | correction | label |
|---|---|---|
| `MOCCA-FUNCID.md` §5: "that `node+12` is literally the doorbell word is INFERRED" | **Wrong.** The doorbell's third word is the event **classId**, taken from the matched `{name,fn,classId}` entry: `0x806bc7a mov.l @(8,r2),r1` (entry+8) → `0x806bc7c` store into `msg[2]`. Method ids (`node+12`) never reach this message. | **PROVEN** |
| `MOCCA-CLIENT-PROTOCOL.md` §2.4 / §4: "there is no encoder for these ops; `sendEvent` needs a runtime table" | Half right. The encode side **is** the same class function; `sendEvent` builds a writer at `0x806bcc4` and calls `entry->fn(writer,obj)` at `0x806bcd2`. What is missing is not an encoder but the per-interface class. | **PROVEN** |
| `MOCCA-CLIENT-PROTOCOL.md` §2.4: "115-entry `{name,fn,classId}` table" | The contiguous table at `0x83a7cec` holds **78** entries (classIds `0x00`–`0x90`, sparse). 115 is not reproducible there. | **PROVEN** |
| `MOCCA-CLIENT-PROTOCOL.md` §2.4: "`0x80536f4` is the tagged 16-byte variant accessor" | It is the **array element accessor** (`*(container+8)+(i<<4)`, bound `0x3d4`); the tag lives in the element's word 0. | **PROVEN** |
| `MOCCA-CLIENT-PROTOCOL.md` §2.4: "the stub then calls the component via its vtable" | Confirmed, and clarified: the entry point is `0x8263460` — its assert names `CHBMOSTDeviceStub.cpp` (`0x8263480`) and tests `isType(obj,0x84b6d5c)` then `isType(obj,0x84b70dc)` (`0x8263494`–`0x82634d0`) — which tail-jumps to `0x82632e8`. | **PROVEN** |
| `MOCCA-TRANSFER.md` §4: "`jsr @r8` with `r4` = the event object" | `r4` = the **stream** (`0x806c0f4 mov r9,r4`, `r9 = r14+20`); and the post-handler `vtable[3]` call is a **no-op** (§2.1). | **PROVEN** |

## 7. Single most useful next step

One passive observation settles all three gaps at once: map the transfer area `PROT_READ` and capture the slot
page plus the doorbell of **one** real `startVideoGrabbing` (the stock HMI issues it on every video switch —
campaign observation C4). Verbatim, that yields the classId in `msg[2]` (gap 1), the 16 header bytes (gap 2)
and the argument bytes (gap 3). Nothing has to be written to the unit.

## 8. Evidence index

`analysis/mocca-encoder/`: `gen.sh` (regenerates all), `dis.py` (race-free `d.py`), `strings.py`, `table.py`,
`e01`–`e16` mapped in that directory's `README.md`: header transfer, both request classes, container + tag
layer, send path, writer, field widths, field order, MOST stub, build adapter + body, receiver.
