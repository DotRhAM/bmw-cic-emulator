# CICROOT-LIVE — what the live `/proc/14/as` dumps of `CicHighEceUsaRoot` prove

Date 2026-12-17. Campaign target **T12**. Offline analysis of two read-only dumps taken on the unit with
`p_mem dump 14 <addr> <len> <file>` while `CicHighEceUsaRoot` (pid 14) was running; nothing ran on the car
during analysis. Labels: **PROVEN** = byte/instruction read and quoted; **INFERRED** = reasoning on quoted
bytes; **UNKNOWN** = not in any artefact. Uses (does not re-derive) `docs/MOCCA-FUNCID.md`,
`docs/MOCCA-TRANSFER.md`, `docs/CICROOT-MOCCA.md`. Artifacts: `analysis/cicroot-live/` (`README.md` +
`gen.sh` regenerate every file).

## 0. Bottom line

| question | answer | label |
|---|---|---|
| dump offset → VA linear? | **yes**, `VA = dump_base + file_offset`; 681,028 B byte-identical to the carve | **PROVEN** |
| running image == carve we analysed? | **yes** for `0x08400000`–`0x084A6444`, 0 differing bytes | **PROVEN** |
| what is `*(0x84AB06C)` → `0x084F92FC`? | the singleton **registry vector object** `{size=1983, capacity=3200, data=0x0850601C, +12=1}` — *not* heap/slab metadata | **INFERRED** (strong; §2) |
| registry entries 32 B? | **no** — nodes are **16 B** (`+0` key, `+4` name, `+8` 4-byte flag word, `+12` u16 id); the vector holds 4-byte **pointers** | **PROVEN** |
| are the three `funcId`s known? | **yes**, read out of the live `.bss` — `startVideoGrabbing` **1030**, `requestStartVideoSource` **1034**, `buildVideoConnection` **1009** (§3a) | **PROVEN** |
| names recovered? | **yes**, 12,661 live strings incl. every video method and event class name (§4) | **PROVEN** |
| is MoCCA live on this run? | **not decidable from `/dev/shmem`** — the creator `shm_unlink`s its own name after a successful `shm_open`, so an empty shm is the expected *success* state; the creation counter reads seed+1 (§5) | **PROVEN** (mechanism) / **UNKNOWN** (created?) |
| transport instead? | no candidate is evidenced; five tests listed (§6) | **UNKNOWN** |

## 1. Dump geometry and the address arithmetic

| # | base | length | covers | content | label |
|---|---|---|---|---|---|
| A | `0x08400000` | 684,032 B (167 pages) | `0x08400000`–`0x084A7000` | tail of PT_LOAD 0: strings/taste texts | **PROVEN** |
| B | `0x08000000` | 249,856 B (61 pages) | `0x08000000`–`0x0803D000` | **all zero** (0 non-zero bytes) | **PROVEN** |
| C | `0x084BD900` | 1,536 B | `0x084BD900`–`0x084BDF00` | 57 declaration nodes; **pure `.bss`** (carve = 0 in all 1,536 B, so every byte is a start-up write) | **PROVEN** |
| D | `0x084AA800` | 2,304 B | `0x084AA800`–`0x084AB100` | shm/MoCCA statics, the slot-name counter, and the registry slot `0x84AB06C` | **PROVEN** |

C and D were taken after this report's first version (§3a, §5). They sit in the region §1 flagged as missing. Like
A, they are raw bytes in the carve's own order — the carve is **little-endian** (`e_ident[5] = 1`), so a 32-bit
field is *not* byte-swapped anywhere. Because C lies in `.bss` (carve all-zero), its 963 non-zero bytes are a
complete log of what start-up wrote, not a comparison of two comparable images.


**Formula:** `VA = dump_base + i` for byte `i` of the file (the probe writes raw bytes, no header).

| file offset | VA | dump bytes | carve at that VA | result |
|---|---|---|---|---|
| `0x0` | `0x08400000` | `CSPDiagnosticErrorMemoryControllerResponseEvent` | same | **MATCH** |
| `0x281F4` | `0x084281F4` | `startVideoGrabbing` | same | **MATCH** |
| `0x2AF78` | `0x0842AF78` | `buildVideoConnection` | same | **MATCH** |
| `0x5E044` | `0x0845E044` | `HBMOSTDevice` | same | **MATCH** |

Full diff, dump A vs `CicHighEceUsaRoot.elf` at the same VA: **0 differing bytes over 681,028 B**
(`0x08400000`–`0x084A6444`; `analysis/cicroot-live/map-report.txt`). All **PROVEN** consequences: every
static address in the carve is valid in the live process (no relocation, no rebuild); the VA column of a
dump is a symbol table for the running process; PT_LOAD 0 ends at `0x084A6444`, so the dump's last 3,004 B
(`0x084A6444`–`0x084A6FFF`) have **no** carve counterpart (`memsz == filesz`) — live-only bytes that look
like a runtime-built control-character/terminfo table (content **PROVEN**, provenance **UNKNOWN**).

**Where it stopped.** `0x084A7000` is the first page of the hole between the two PT_LOADs
(`0x084A6444`–`0x084A7444`), so "stopped at an unmapped page" is exactly the hole. PT_LOAD 1
(`0x084A7444`–`0x084F8B68`) — the entire `.data`/`.bss` region holding `0x084AB06C`, the node array
`0x084BD…` and the second singleton — was **not reached**. **PROVEN** (arithmetic + hash-identical carve).
C and D (§3a, §5) now cover the node group and the registry slot; the rest of PT_LOAD 1 is still undumped.

**Dump B carries nothing:** it lies entirely below the first PT_LOAD base `0x08040000` and is 249,856 zero
bytes. Since dump A *stopped* at an unmapped page instead of zero-filling, these zeros mean a
mapped-but-zero region (loader reservation), not a silent failure. Start code dumps at `0x08040000`.

## 2. What `0x084F92FC` actually is — the registry object, not allocator metadata

| fact | instruction (`analysis/cicroot-live/d_*.txt`) |
|---|---|
| singleton slot `0x84AB06C` | `0x808c670 mov.l 0x808c6a0,r9` → `0x84ab06c`; `0x808c674 mov.l @r9,r1` |
| created on first use, 20 B | `0x808c682 mov #20,r4`; `0x808c67e` → `_Znwj`; `0x808c690 mov.l r8,@r9` |
| ctor seeds capacity **100** | `0x808c646 mov #100,r5` → `0x8068618` zeroes `+0/+4/+8` → `0x80685a0`: `0x80685a6 mov r5,r9`, `0x80685dc mov.l r9,@(4,r8)` (stores 100 as capacity) |
| ctor tail `+12 = 0`, `+16 = 1` | `0x808c656 mov.l r1,@(12,r8)`; `0x808c65a mov.l r1,@(16,r8)` |
| push_back → insert at `size` | `0x808c6e4 jsr 0x8066fa4`: `r5 = *(this)` (`0x8066fac`), `r6 = 1`, tail-call `0x8066eb8` |
| element scale **4 B** | `0x8066f02 shll2 r4` (allocation = capacity × 4) |
| `+0` size, `+4` capacity, `+8` data | `0x8066ee6 mov.l @(4,r8),r1` + `0x8066eea cmp/ge r9,r1`; `0x8066f18 mov.l r11,@(8,r8)` |
| growth rule | `0x807bbcc`: `cap = *(this+4)`; if `cap <= 3` → 4; **double** until `cap >= need` |
| bounds check is `THBVector` | `0x807bac4` logs `THBVector.hpp` `0x83AFB34` / `Index our of range` |
| id is u16 at `node+12` | `0x806ff2c mov.w r1,@r9` (0), `0x806ff36 mov.w r0,@r9` (id), `r9 = node+12` (`0x806ff20`) |

Live words `{0x000007BF, 0x00000C80, 0x0850601C, 0x00000001, …}`: `+0 = 1983` count, `+4 = 3200 (0xC80)`
capacity, `+8 = 0x0850601C` heap array. The capacity ladder from the ctor seed is
`100, 200, 400, 800, 1600, 3200, 6400 …`; **3200 is exactly the first ladder value ≥ 1983**, and
`1983 < 3200` satisfies `0x8066eea`. The object is 1,940 B above the file-image end `0x084F8B68` (first
heap/BSS growth area); the array is 12,800 B further up = 3200 × 4. **INFERRED** (strong).

**Verdict:** the first three words are a `THBVector<node*>` header whose numbers sit on that vector's own
growth ladder and whose count matches the static declaration population — **this is the registry, not a
malloc chunk header or slab descriptor** (a chunk header has neither a 1983 count nor a 3200 value that is
a doubling of 100). Bit-level confirmation still wants §7's 64-byte re-read: the object itself was never
dumped. `+12` reads 1 where the ctor wrote 0, so `+12`/`+16` roles are **UNKNOWN** (they do not affect
`+0/+4/+8`).

**Correction to the earlier description.** Entries are **not** 32-byte `{name,u16,u32}` records. The
declaration node is **16 B**, and the vector stores *pointers* to it:

| node offset | content | proof |
|---|---|---|
| `+0` | `const char*` project key (`project_mostdev_collect_…`) | `0x806ff28 mov.l r5,@r4` |
| `+4` | `const char*` method/class name | `0x806ff24 mov.l r6,@(4,r4)` |
| `+9`, `+10` | flag bytes (`+8` not written here) | `0x806ff16 mov.b r1,@r2`, `0x806ff1e mov.b r3,@r1` |
| `+12` | `u16` id | `0x806ff2c` / `0x806ff36` |

Consecutive nodes differ by exactly `0x10` (`0x84BDA64`, `0x84BDA54`, `0x84BDA44` …), and 1983 × 4 =
7,932 B is the array the growth code allocates. **PROVEN**.

## 3. What the count 1983 means for the funcId problem

`id = node+12` (`= size-1` at insert time). Live count **1983**; T9 counted **1,984** static declaration
call sites plus one sentinel node `0x84B7C2C` that returns 0 **without inserting** (`0x808c6d6`–`0x808c6dc`)
⇒ 1,984 − 1 = 1,983. **PROVEN** (numbers) / **INFERRED** (equality). If it holds, the registry is
**fully populated at start-up**, so a build assigns the *same* ids in every process — ids belong to the
build's init order, not to who connects. That weakens T9's "per-process variability" caveat; the numbers
were still unread when this was written — §3a reads them, and they bear the prediction out.

The three nodes are static objects whose addresses are pool literals, so their ids are readable straight
out of `.bss` — no vector decode needed:

| op | node | pool proving it | name string (live, in dump A) |
|---|---|---|---|
| `startVideoGrabbing` | `0x84BDA64` | `0x81B7F20` | `0x084281F4` |
| `requestStartVideoSource` | `0x84BDA24` | `0x81B7F40` | `0x08428234` |
| `buildVideoConnection` | `0x84BDD20` | `0x81BFEA0` | `0x0842AF78` |

All three sit in `0x084BD9C4`–`0x084BDE18` — **one 1.5 KB page group** (§7). **PROVEN**.

## 3a. The answer: the three absolute funcIds, decoded from live `.bss`

`p_mem dump 14 0x84bd900 0x600` was run against pid 14 (dump C, §1). This is that page group, decoded.

**The record is 16 B, stride `0x10`, fields are 32-bit little-endian words** (the carve is `EI_DATA = 1`; there is
no byte swapping in the dumps):

| off | size | content | proof |
|---|---|---|---|
| `+0` | u32 | `const char*` project key (`project_mostdev_collect_…`) | `0x806ff28 mov.l r5,@r4` |
| `+4` | u32 | `const char*` method/class name | `0x806ff24 mov.l r6,@(4,r4)` |
| `+8` | u8 | flag 0 — zeroed by the ctor, live value is `0x22` or `0x62` (so rewritten afterwards; role **UNKNOWN**) | `0x806ff0a mov.b r3,@r1` with `r1 = r4+8` |
| `+9` | u8 | `1` | `0x806ff16` |
| `+10` | u8 | `0` | `0x806ff1e` |
| `+11` | u8 | never written (reads 0) | — |
| `+12` | u16 | **id** = `(u16)(registry count − 1)` at insert time | `0x808c6e8 mov.l @r8,r1` / `add #-1` / `0x808c6ec extu.w` / `0x806ff36 mov.w r0,@r9` |
| `+14` | u16 | never written (reads 0) | — |

(a) **How the id is read.** `node+12`, low 16 bits, native LE, masked by `extu.w` — no name hashing, no table.
The id is written at start-up, not baked into the image: the whole of C is `.bss`, 0 in the carve and 963
non-zero bytes live. **PROVEN**

(b) **The three ids** (dump C):

| op | node VA | **id** | hex | flags byte `+8` |
|---|---|---|---|---|
| `startVideoGrabbing` | `0x84BDA64` | **1030** | `0x406` | `0x62` |
| `requestStartVideoSource` | `0x84BDA24` | **1034** | `0x40A` | `0x22` |
| `buildVideoConnection` | `0x84BDD20` | **1009** | `0x3F1` | `0x62` |

The three addresses **are** the nodes: each is loaded into `r4` and handed to the declaration builder
`0x806fefc` with `r5` = project key and `r6` = the method name — `0x81b7c24`–`0x81b7c2e` (`startVideoGrabbing`,
key `…videosink_CPVideoSinkDevImpl`), `0x81b7c6c`–`0x81b7c76` (`requestStartVideoSource`), `0x81bfbc0`–`0x81bfbca`
(`buildVideoConnection`, key `…videoconnectionmaster_CPVideoConnectionMasterDevImpl`). **PROVEN**

(c) **Consistency checks that would fail on a mis-parse.** 57 records decode in the group, all with distinct ids
spanning 990–1046; ids decrease by exactly 1 as the address rises by `0x10` (the collectors insert
lowest-address-first, so ids run opposite to `.data` order). `1034 − 1030 = 4`, the exact gap between T9's
relative declaration ordinals for those two ops (17 − 13, `docs/MOCCA-FUNCID.md` §0). All ids are ≤ 1982, i.e.
inside the 1,983-entry vector of §3. **PROVEN** (arithmetic) / **INFERRED** (= the ordinals of `MOCCA-FUNCID.md`)

(d) **Why the contradictory parse happened** — for the record, since the addresses were never in doubt. The base
was right; the **field widths** were wrong. The record was read as `{u32 key, u8, u16, u16}` — all little-endian,
but 8/16-bit where the fields are 32-bit. So `name = 0x000000F4` is byte 0 of the name word `0x084281F4`,
`flags = 0x4281` is its bytes 1–2 (`u16` LE), and `id = 25096` (`0x6208`) is the splice of that word's byte 3
(`0x08`) with byte 0 of the next field (`0x62`). The tell is the same id `25096` appearing on two different nodes
(and `8712` on the third) — values that can only come from a boundary in the wrong place. **PROVEN** (bytes) /
**INFERRED** (that this is the arithmetic the parent used)


`analysis/cicroot-live/nodes_decode.py` re-derives the whole table from `nodes.bin` and asserts the three rows.

## 4. Names recovered from live memory

12,661 strings in `0x08400000`–`0x084A6444` (`analysis/cicroot-live/strings.tsv`: `va`, text), all
byte-identical to the carve. All **PROVEN** live-resident; the *role* column is **INFERRED** from the name:

| VA | string | role |
|---|---|---|
| `0x08428608/65C/6DC` | `SPVideoSinkDTCCtrl` | the sink's **DTC-control interface** |
| `0x084286F0/740/788` | `CSPVideoSinkDTCCtrl{Notification,Response,Request}Event` | wire event classes for that interface |
| `0x08466A7C/AC8/6B0C` | `CSGVideoManagement{Notification,Response,Request}Event` | `VideoManagementDevCtrl.SGVideoManagement` |
| `0x08466750/7A4/7F0` | `CSGVideoManagementClient{Notification,Response,Request}Event` | `…SGVideoManagementClient` |
| `0x0845E044` | `HBMOSTDevice` | interface half of `VideoSinkDevImpl.HBMOSTDevice` |
| `0x0847BEEC/BF0C` | `VideoConnectionMasterDevImpl`, `VideoSinkDevImpl` | wrapper tables (`…Left`/`…Right` too) |
| `0x084281F4/208/234/24C` | `startVideoGrabbing`, `stopVideoGrabbing`, `requestStartVideoSource`, `…StopVideoSource` | method names |
| `0x0845E054/E150` | `CHBMOSTDeviceStub.cpp`, `CHBMOSTControlStub.cpp` | T7 dispatcher stack |
| `0x084A5194/A50B0`, `0x0849C8D0` | `CHBIpcProtocol`, `CGIpcProtocol`, `CGIpcDecoder` | an **unexamined** IPC layer (§6) |
| `0x08417DF3/E43/EA4` | `…Dumping MoCCA Main Application's root/secondary process…` | heartbeat log texts — **not** transport |

Dotted names themselves (`VideoSinkDevImpl.HBMOSTDevice` `0x083A8958`, …) are below `0x08400000`, so the
dump gives their *operands* (method, event class) but not the registry ids. **PROVEN** (absence).

## 5. The MoCCA hypothesis, tested

| # | observation | label |
|---|---|---|
| 1 | `/dev/shmem` holds **no** `/HarmanBecker.MoCCAV2.*` object (reported from the unit) | reported |
| 2 | the name is built at run time, never a literal: `sprintf` `0x808cc1e` with format `0x83B13D4`, suffix from a `__sync_fetch_and_add` counter | **PROVEN** (T7) |
| 3 | only `shm_open` is `0x808cc22`; only caller of the transfer-area ctor is `0x805c7ce`, the app-start path logging `application %s started` `0x83AC990` and `MoCCAv2 version is %s` `0x83AC9B8` | **PROVEN** (T7) |
| 4 | the creator keeps a **resident RO mapping** (`0x807b3bc`–`0x807b3ca`) ⇒ the object lives as long as the process | **PROVEN** |
| 5 | dump A holds **no** `/HarmanBecker` or slot-name string: every MoCCA string is at `0x083A…`–`0x083B…` | **PROVEN** (absence) |
| 6 | the 3 `MoCCA` strings the dump does hold (`0x08417DF3`…) are heartbeat log texts — the framework *calls* this process a "MoCCA Main Application root process", which is not evidence that the transport is up | **PROVEN** |
| 7 | the binary imports `shm_unlink`, so "created then removed" is possible | **PROVEN** (dynsym) |

**Conclusion — rewritten after dump D (`0x084AA800`, §1).** The earlier verdict, "MoCCA is dormant on this run",
does not survive the counter, and is **withdrawn**. Three facts:

| # | observation | label |
|---|---|---|
| 8 | the slot-name counter `0x84AAFb4` is seeded **1** in `.data` and reads **2** live. Its only read site is `0x808cc10` (`mov.l …r4` → that address) paired with `mov #1,r5`; the call is made at the loop head `0x808cc0c`, and only `EEXIST` (`cmp/eq #17,r0` `0x808cc42`) re-enters that loop | **PROVEN** (site, seed, live value) / **INFERRED** (that the helper `0x807467c` adds the 1 — T7's `__sync_fetch_and_add` — and so that the count is **one attempt** with no collision retry) |
| 9 | on a **successful** `shm_open` the ctor `shm_unlink`s the name at `0x808cc54` and then runs `fcntl`/`ftruncate`, keeping the fd. An empty `/dev/shmem` is therefore the designed state of a **live** area, not evidence of a dormant one | **PROVEN** |
| 10 | `*(0x84AB06C)` = `0x084F92FC` live ⇒ the registry singleton was built, so the declaration pass ran at start-up (which is why §3a's ids exist) | **PROVEN** |

So: the creation path **ran once** (8), and it removes its own name on success (9) — the `/dev/shmem` listing
settles nothing. **Created-then-unlinked** and **failed once** are still **UNKNOWN**: both leave the counter at 2
and the fd is not in dump D. `docs/MOCCA-TRANSFER.md` §6 may therefore already be usable on this unit; it must be
tested, not assumed dead.

What would settle it, in order: `pidin -f` (is a MoCCA secondary/peer process up — a live peer is positive proof),
then `ls -la /dev/shmem` in full (another process's `HarmanBecker.MoCCAV2.<pid>.<n>` name is also positive), then
the fd itself. The fd is not reachable by address yet: the ctor takes `this` on the stack
(`0x805c7ce` → `r4 = r14+72`), so the surviving copy is a field of that app-start object — finding it is a carve of
`0x805c…`, not another dump. **INFERRED**

Incidental, from the same dump: `0x84AAF74` is initialized to `0x083AF640` = `/srv/servicebroker`, with a
self-linked (empty) list head at `0x84AAF68` and `5000`/`10` next to it — the servicebroker client of §6 has
initialized static state in this image. Whether it ever runs is **UNKNOWN**.

## 6. If the transport is not MoCCA — candidates and what confirms each

Standing evidence, all **PROVEN** unless noted: `resmgr_attach` has **one** site (`0x813b9d6`, path from
config, not a literal); the binary imports **no** `name_open`/`name_attach`/`name_locate` (474 imports), so it
cannot *look up* a name; `aperture`, `10cf`, `202b`, `.ass` occur **0 times** in the image, so
`aperture-10cf,202b,0:*` and `CicHighEceUsaSecond.ass` are **not** this provider's objects; every
`ConnectAttach` site (`0x807b48e`, `0x805c840`, `0x806c1e0`) is inside the MoCCA slot machinery.

| candidate | why it fits | what would confirm it |
|---|---|---|
| **resmgr device node** (attached at `0x813b9d6`) | the one interface this process *publishes*; a client can `open()` it without the server looking anything up | `ls /srv`, `ls /dev` for the node's path, then `open()` + `devctl` from a probe |
| **`/srv/servicebroker`** (`0x83AF640`, option `--dsiservicebroker=` `0x83AF6B4`) | the framework's directory service; a root process would ask it for the sink | `ls /srv` shows `servicebroker`; `ps -A -o args` shows the option; its protocol still needs a client we do not hold |
| **`CHBIpcProtocol`/`CGIpcProtocol`/`CGIpcDecoder`** | an in-tree IPC layer nobody has carved; could be the real request framing | carve those classes (string xrefs are in the image), look for their carrier (socket, msgq, channel) |
| **plain `MsgSend` to a coid** | primitives imported (`MsgSend` wrapper `0x8078248`) | a foreign client needs a coid; with no `name_open` here it must come from a pid/chid learned elsewhere — which collapses into one of the above |
| **no wire at all — in-process C++ dispatch** | the registry owns every video method and is fully populated at start-up; the stock caller of `buildVideoConnection` is in-process | a probe that observes the sink working with nothing injected (e.g. the display-plane path of `docs/HMIMAIN-VIDEO-PATH.md` §3(a)), or proof no external process ever sends it |

No candidate is chosen: none has evidence beyond "the class/string exists in the image".

## 7. What is missing, and the dumps that settle it

Every gap here is a *dump range*, not an unknown in the binary — the image is identical, so one
`p_mem dump 14` per page group closes it.

| missing fact | command (read-only, on the unit) | cost |
|---|---|---|
| the three absolute **funcIds** | **done** — `p_mem dump 14 0x84bd900 0x600` (§3a): **1030 / 1034 / 1009** | — |
| …if `node+12` reads 0 (teardown ran) | **not needed** — all 57 nodes read non-zero; keep `p_mem dump 14 0x850601c 0x1f00` only as a cross-check of the vector's 1,983 pointers | 7.9 KB |
| registry header + `+12`/`+16` roles | `p_mem dump 14 0x84f92f0 0x40 /tmp/reg.bin` | 64 B |
| **is MoCCA live?** | **counter answered** (`p_mem dump 14 0x84aa800 0x900`, §5): `0x84AAFb4` = **2**, `*(0x84AB06C)` = `0x084F92FC`. This is **one attempt**, *not* proof of creation — the create path unlinks its name on success, and a single failed `shm_open` leaves the same count | — |
| did that attempt succeed | `pidin -f`, `ls -la /dev/shmem` (full); the fd is not addressable until `0x805c…` (the app-start object holding the transfer area) is carved | 1 command |

**Single most useful next step:** `pidin -f` plus a full `ls -la /dev/shmem` — the funcId question is closed
(§3a), and the only open MoCCA question is whether the one creation attempt in §5 succeeded, which neither the
counter nor the shm listing can answer on its own.

## 8. Evidence index

`analysis/cicroot-live/`: `map_dumps.py` → `map-report.txt` (mapping + full diff), `registry_decode.py`
(field roles + capacity ladder), `strings.py` → `strings.tsv` (12,661 live strings + VAs),
`d_registry_getter.txt`, `d_registry_ctor.txt`, `d_vector_push_wrapper.txt`, `d_vector_insert.txt`,
`d_vector_growth.txt`, `d_vector_bounds.txt`, `d_vector_reserve.txt`, `d_decl_builder.txt` (bodies),
`gen.sh`, `README.md`, `ece-data-4m.bin` / `ece-code-0m.bin` / `nodes.bin` / `mocca.bin` (the dumps, local
only), `nodes_decode.py` → the §3a node table and the three ids. Cross-document: `docs/CICROOT-MOCCA.md`
(registry mechanism), `docs/MOCCA-FUNCID.md` (ordinals), `docs/MOCCA-TRANSFER.md` (shm name + ctor caller),
`docs/CICROOT-TRANSPORT.md` (resmgr/servicebroker).
