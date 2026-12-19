# DSP-WRITER-PLAN — feeding our own H.264 clip to the DM642 without `dspload`

**Date:** 2026-12-17   **Status:** reference   **Scope:** the complete
`/dev/dspipc/dm642.0/` writer contract (calls, message grammar, packet layout,
shared-memory layout) as recovered from BMW's `writer_dm642.so` and the AA
helper that reimplements it, plus the offline writer skeleton, its build, and the
B24 clip plan. Out of scope: showing the plane (that is `p_plane`), audio
routing, and anything that patches or reboots the DSP.

**TL;DR**
- The stock DSP image is booted at system start and already decodes H.264; only a
  **≤720 px** ceiling needs `dspload`, so a narrow stream needs no reset.
- The wire format is one **0x8400-byte `"MPEG"` packet** in shared memory, handed
  over as two descriptor regions, one packet in flight, acked by a callback.
- The ES on the wire is **AVCC (4-byte lengths), not Annex-B**; the header packet
  carries a captured 92-byte blob plus a real `avcC`.
- `out/dsp/p_dsp` (skeleton) **builds** (37,830 B, SH4, `DT_NEEDED` =
  `libc.so.2` + `libdspipc.so`) and reproduces the reference packets byte for
  byte against a host mock. **No car run yet.**
- Biggest unknown: the DSP's clock only starts on audio-pipe-full, so a
  video-only run can decode nothing while the codec is fine (§4.5).

**Read this if** you are writing, fixing or judging the DSP video path.
**Skip it if** you only need "is the plane real" — that is `FINDINGS.md` §0.4.4.

**Labels** follow `CONVENTIONS.md`: **PROVEN-HW** (observed on a car),
**PROVEN-STATIC** (reproducible from a file or instruction we hold), **INFERRED**,
**UNTESTED**. Where this document says "PROVEN" without a suffix, it means the
call/text is quoted from source we hold (**PROVEN-STATIC**) — the car-side half
of it is still UNTESTED on our unit.

This is the car-side half of LEDGER **A14**, fed by **B23** (writer) and **B24**
(clip).

---

## 0. The one-paragraph version

`dspipc_create("/dev/dspipc/dm642.0/")` → `dspipc_alloc(0x840c)` → command
channels `0x15` (DSP→host) and `0x14` (host→DSP) → stream channel `0x20` →
`SetDbgLvl`/`GetBinInfo` → mute + `Start` + `SetPlaySpeed(100)` + `Resume` →
one header packet (`prop(121,3)`, `prop(121,0x20)`, `prop(121,0x21,'AVC1')`,
`prop(121,0x24,0x1f)`, `prop(30,0,2)`, 92-byte blob, `avcC`) → one packet per
frame (`prop(121,3)`, `prop(14,pts)`, AVCC bytes, ring-wrap filler) → `Stop`,
`drain`, close, free, destroy. `dspipc_reboot` and `dspload` are never involved.

Primary source: `third_party/bmw-cic-androidauto/src/cicaalive/cicaalive.c`, the
helper of the third-party AAPlugin project, whose video path is PROVEN-HW in
that project (its README lists AA video on screen as working, and its comments
cite car findings: `cicaalive.c:109-133`, `:329-341`). Prototypes are from the
decompile of the unit's `/lib/libdspipc.so` (`cicaalive.c:28-43`). **That
project ran on a CIC; ours has not** — so every "runs on the unit" statement
below stays UNTESTED here until §10 is run.

The only binary this plan produces is `out/dsp/p_dsp`. It does not call
`dspload`, does not issue a DSP reboot, and never touches `/dev/fs0*`,
`/mnt/HBpersistence` or boot state.

---

## 1. Why this can work at all without `dspload`

* The stock DSP image (`/mnt/EFS_RO/DSP/DM642/dvd_dm642.bin`) already contains
  and selects the H.264 decoder; `dspload`'s three patches only move a
  **720 → 800 px** ceiling and remove a late-frame drop (`DSP-PATCH-ANALYSIS.md`
  §1, §5-§7).
* The DSP is loaded **at system start** from that same stock image:
  `starter.cfg:839` — `/bin/dev-dspipc -d dm642,copymode=hostdma,dmachan=5,
  loader=…/BootloaderDM642_rel.bin,filename=…/dvd_dm642.bin,verbose=0`, process
  23, prio 11, `StartParam BACKGROUND`. So "stock firmware running, no AA
  session" is the state the unit sits in by default (PROVEN, `starter.cfg`,
  `pidin.txt`: two `dev-dspipc` instances, pids 13 and 28).
* Therefore the required stream is **≤ 720 px wide** (and ≤ 45 macroblocks
  wide; see §9). `dspload` stays unused, and the DSP is never reset.

---

## 2. The exact call sequence, line by line

Open (`cicaalive.c:228-243`, called from `live_once` at `live.inc:214`):

```c
rc = dspipc_create("/dev/dspipc/dm642.0/", &d.h);                     /* :231 */
rc = dspipc_alloc(d.h, 0x840c, &d.mem);                               /* :232 */
d.have_mem = 1; memset(d.mem.ptr, 0xff, 0x840c);                      /* :233 */
rc = dspipc_opencommandchannel_prio(d.h, 0x15, on_cmd, &d, &d.dbg, 10);   /* :234 */
rc = dspipc_opencommandchannel_prio(d.h, 0x14, on_cmd, &d, &d.cmd, 10);   /* :235 */
/* :236-238 — stream 0x20 retried 20x / 250 ms */
rc = dspipc_openstreamchannel_prio(d.h, 0x20, on_strm, on_buf, &d, &d.strm, 10);
send_cmd("SetDbgLvl", 0x82, lvl, 4);                                   /* :240 */
send_cmd("GetBinInfo", 0x80, 0, 0);                                   /* :241 */
```

What each does (PROVEN by the calls and by the library's disassembly, §3):

| Call | Argument values | Effect |
|---|---|---|
| `dspipc_create` | path `"/dev/dspipc/dm642.0/"`, `void **h` | opens the resource manager, returns a session handle. **PROVEN** the path is the client endpoint (`cicaalive.c:231`, and `starter.cfg:106` registers the same name) |
| `dspipc_alloc` | `0x840c` bytes, `dsp_mem *` out | allocates a **DMA-visible** shared buffer; `dsp_mem` is `{int fd; unsigned char *ptr; int id;}` (`cicaalive.c:33`). `id` is what the stream descriptor names later (§3.4). Buffer filled with `0xff` by the caller, i.e. the content is *not* initialised by the library |
| `dspipc_opencommandchannel_prio` | chan `0x15`, cb, user, prio `10` | DSP → host message channel (DSP text, progress, AVP events). Non-fatal if it fails: nothing downstream blocks on `0x15` |
| `dspipc_opencommandchannel_prio` | chan `0x14`, cb, user, prio `10` | host → DSP command channel. cicaalive treats failure as fatal (`:235`) |
| `dspipc_openstreamchannel_prio` | chan `0x20`, `on_strm`, `on_buf`, prio `10` | media channel + buffer-return callback. **Retried 20× at 250 ms** because *"previous session may still hold stream 0x20"* (`:236-238`) — see §5 |
| `dspipc_closechannel` | each of `strm`, `cmd`, `dbg` | closes the sub-device (`:263-265`) |
| `dspipc_free` | `(h, &mem)` | frees the shared buffer (`:266`) |
| `dspipc_destroy` | `&h` | tears the session down (`:267`) |
| `dspipc_sendmessage` | `(cmd, len, block)` | one command block (§3.1) |
| `dspipc_senddata` | `(strm, &desc)` | one media packet (§3.3) |
| `dspipc_drain` | `strm` | blocks until the DSP has consumed everything sent (`:262`) |

Start (`cicaalive.c:244-259`) — the decoder must be armed before any media:

```c
cmd_u32("MuteRampUp", 0xa2, 0x40000);   /* :247 */
cmd_u32("MuteRampDown", 0xa3, 10);      /* :248 */
cmd_u32("MuteTrigger", 0xa4, 0);        /* :249 */
send_cmd("Start", 0xe1, 0, 0);          /* :250 */
… wait up to 2 s for the AVP_EVENT_STARTED message (`:251-255`, type 4, §3.5)
cmd_u32("SetPlaySpeed", 0xed, 100);     /* :256 */
send_cmd("Resume", 0xe8, 0, 0);         /* :257 */
```

A 2 s timeout on `STARTED` is **not** fatal in the reference — it logs
`START wait started=0` and carries on (`:255`).

Stop (`cicaalive.c:260-270`): `Stop` (`0xe2`) → 300 ms → `dspipc_drain(strm)`
→ close `strm`, `cmd`, `dbg` → `dspipc_free` → `dspipc_destroy`.

Then the media: one header packet, then one packet per frame (§4, §6).

**Not called anywhere, and must stay that way:** `dspipc_reboot` (exported by
`libdspipc.so`, `devctl(fd, 0x8004050c, &x, 4)` — PROVEN from the library's
disassembly, and it is the `DSPIPC_REBOOT` code `dspload` pairs with the image
symlink swap).

---

## 3. The message grammar

**Ownership:** this section is the detailed owner of the writer protocol.
`AA-INTEGRATION-BLUEPRINT.md` §4.1 carries a summary table of the same packet —
keep this document authoritative if the two ever disagree.

The client library is the only thing that speaks to `dev-dspipc`; but the
framing is now known from its own code, which matters because it bounds what we
can send. All of §3.1-§3.4 is **PROVEN-STATIC** by disassembling
`private/dumps/lib-20261215/lib/libdspipc.so` (read-only) against the exported symbol
table; the equivalent C is in `cicaalive.c` and is PROVEN-HW through that
project's working AA path.

### 3.1 Command channel — `dspipc_sendmessage(ch, size, block)`

`size` is bounded by the library: **`size > 0x100` is rejected** (the check at
`dspipc_sendmessage_ext`, `cmp/hi #0x100` → return 34; PROVEN). The library then
wraps the block in a **0x128-byte** io message and does
`devctl(chan->fd, 0x81280505, iomsg, 0x128)` (PROVEN: the literal `0x81280505`
at `0x248e` and `senddata`'s sibling `0x82100507` decode as
`direction=1 | length<<16 | code`):

```
iomsg + 0x00   = 1            (constant in the library)
iomsg + 0x10   = size         (block length)
iomsg + 0x14   = null flag    (0 when handle and msg are non-NULL)
iomsg + 0x18   = 0            (the wrapper passes 0 here)
iomsg + 0x1c   = null flag    (same value as +0x14)
iomsg + 0x28   = the caller's command block, memcpy'd (0x100 max)
```

Inside the block, `cicaalive`'s `send_cmd` (`cicaalive.c:212-225`) defines the
layout — this is what the DSP firmware parses:

| Offset | Size | Value | Meaning |
|---|---|---|---|
| 0x00 | 2 | `00 00` | zero |
| 0x02 | 2 | `ff ff` | frame marker (PROVEN constant, `:217`; purpose **not recoverable from the source**) |
| 0x04 | 1 | `ad` | second marker byte (`:217`), same caveat |
| 0x06 | 2 | opcode, LE (`id`) | command id, §3.2 |
| 0x08 | 1 | `02` | version/type byte (`:218`) — **not recoverable from the source** |
| 0x0a | 2 | `len`, LE | payload length, 4-byte aligned (`:218`) |
| 0x0c | len (aligned) | payload | |
| 0x0c+al | 4 | checksum | **sum of all 32-bit words** over header+payload, words are native-endian (`:220-221`) |

`send_cmd` passes `size = (len + 3) & ~3 + 0x10` — a 128-byte block for a 4-byte
payload (`:222`).

### 3.2 The opcodes the writer uses (all from `cicaalive.c`, `:240-258`)

| id | Name | Payload |
|---|---|---|
| `0x80` | GetBinInfo | none |
| `0x82` | SetDbgLvl | `u32` level (10 to start; `0`/`1` quieter) |
| `0xa2` | MuteRampUp | `u32 0x40000` |
| `0xa3` | MuteRampDown | `u32 10` |
| `0xa4` | MuteTrigger | `u32 0` |
| `0xe1` | Start | none |
| `0xed` | SetPlaySpeed | `u32 100` |
| `0xe8` | Resume | none |
| `0xe2` | Stop | none |

No other opcode is recoverable from the source. **This is a closed set**: we do
not know what any id outside it does, and we must not guess.

### 3.3 Stream channel — the packet and the descriptor

`dspipc_senddata(ch, &desc)` takes a **descriptor**, not a buffer:

```c
struct { uint32_t n, flags;
         struct { uint32_t size, off; int id; } r[8]; } desc;   /* cicaalive.c:285 */
desc.n = 2; desc.flags = 1;
desc.r[0].size = 0x8000; desc.r[0].off = 0;      desc.r[0].id = d.mem.id;  /* :294 */
desc.r[1].size = 0x400;  desc.r[1].off = 0x8000; desc.r[1].id = d.mem.id;  /* :295 */
```

So the DSP is handed the shared buffer **as two regions**: the 32 KiB packet and
the 1 KiB header/entry block. The library validates each region
(`off + size` must fit the buffer) and sends
`devctl(chan->fd, 0x82100507, iomsg, 0x210)` — 0x210 bytes of expanded region
list (PROVEN, literal at `0x28e2`). One call = one packet in flight.

`flags = 1` is a constant in the reference; what other values do is **not
recoverable from the source**.

### 3.4 The "MPEG" packet — sender side (PROVEN, `cicaalive.c:275-327`)

The buffer is `0x8400` bytes. Sender privileges, receiver layout:

| Offset | Size | Written by | Content |
|---|---|---|---|
| `0x0000` | 4 | host | `"MPEG"` (PROVEN — this magic also appears exactly once in BMW's own `writer_dm642.so` at file offset `0x8ba4`, so it is BMW's format, not a capture artefact) |
| `0x0004` | 4 | host | `dlen`, the number of payload bytes used (`:288`) |
| `0x0008` | `dlen` | host | elementary-stream bytes, capped at `DATA_MAX = 0x7ff8` (`:46`, `:319-322`) |
| `0x7ff8`-`0x7fff` | up to 8 | — | remainder of the 32 KiB region, never used (`0xff` fill) |
| `0x8000` | 0x24 | host | header block, zeroed, except the three fields below (`:280`) |
| `0x800c` | 4 | host | `ENT_MAX = 123` — the entry capacity (`:289`) |
| `0x8010` | 4 | host | entry count `n` (`:290`) |
| `0x8014` | 4 | host | `mra`, incremented per packet — the DSP echoes it back (`:291`) |
| `0x8024` | 8·n | host | `n` entries: `{u32 value, u32 tag}` (`:312`) |
| `0x83fc` | 4 | — | last entry ends here; `0x8024 + 123*8 = 0x83FC` |

Entry tags (`cicaalive.c:315`): `tag = 0x80000000 | (type << 24) | (sub & 0xffffff)`
for a *property*; for a *data* entry the two words are `{offset, length}`
instead (`:323`), i.e. `value = offset into the data area`, `tag = byte count`.
The two kinds share one array — the DSP tells them apart by the top bit of the
second word.

### 3.5 Callbacks: what the DSP sends back

Command channel (`cicaalive.c:81-105`, `live.inc:176-196`; layout PROVEN-HW from
that project's car logs, quoted in the source):

| Where | Meaning |
|---|---|
| `m[6]` | message id; `0xe7` = AVP event |
| `m[0x0c]` | type: `1` progress/clock (carries the shown PTS in 45 kHz ticks at `+20`), `3` AVP_EVENT_ERROR, `4` AVP_EVENT_STARTED, `5` AVP_EVENT_STOPPED |
| `m[0x10]` | error code (for type 3) |

Text messages ("StartRefClk", "AVPipeReady", "Audio Pipe ES buffer is Full")
arrive on the same channel as printable text. The reference treats **every**
`type == 3` as session-ending (`cicaalive.c:96-100`).

Stream channel message callback (`on_strm`, `:106`) is only counted — the
reference never acts on it. The **buffer-return** callback (`on_buf`, `:107-108`)
is the entire flow control: set a flag, wake the writer.

Callback threads: *"DSP callbacks run on libdspipc's own threads (small stack)…
copy <=256 bytes to a queue + state flags only. No stdio here"*
(`cicaalive.c:72-79`, PROVEN-HW: they hit a small-stack problem). `p_dsp`
follows the same rule.

### 3.6 Flow control

One packet in flight, 10 s timeout (`cicaalive.c:296-303`). The library's
`dspipc_drain` is `devctl(fd, 0x8008050a, &x, 8)` (PROVEN, literal at `0x2646`)
— wait for the DSP to finish consuming. `dspipc_providebuffer` (exports
`devctl 0x82100508`, 0x210) exists but the reference **never** calls it; the
alloc+senddata path is the one that is proven.

---

## 4. Video setup: the two packets that make the DSP decode

### 4.1 Stream header (`cicaalive.c:366-385`)

```
prop(121, 0x03, 0)             /* per-stream "open/begin" marker */
prop(121, 0x20, 0x80000002)    /* "video ES" selector */
prop(121, 0x21, 'AVC1')        /* fourcc 0x41564331 */
prop(121, 0x24, 0x1f)          /* 31 — meaning not recoverable from the source */
prop(30,   0x00, 2)            /* stream id 2 = video */
data(<92-byte template>)       /* PROVEN bytes, §4.2 */
prop(121, 0x03, 0)             /* again */
data(<avcC>)                   /* the avcC record */
```

Tag arithmetic (PROVEN): `prop(121,0x21,…)` is tag `0xF9000021`,
`prop(30,0,…)` is `0x9E000000` — `p_dsp` reproduces both exactly (verified
against a mock, §8).

### 4.2 The 92-byte template (`cicaalive.c:370-372`)

23 little-endian words, taken verbatim from a `writer_dm642` capture:

```
0805f258 00000000 00010000 00000000 00000000 00000000 00000000 01e00320
00480000 00480000 00000000 00000001 00000000 00000000 00000000 00000000
00000000 00000000 00000000 00180000 0000ffff 00000020 0805e1a8
```

Only three fields are ours: bytes `0x1c/0x1d` = width (LE), `0x1e/0x1f` = height,
`0x54` = avcC length. Words 0 and 22 look like **host pointers** from the
capture and are sent unchanged (`0815f258` ≈ a HmiMain address range; INFERRED
that the DSP ignores them). Word 7 is `0x01e00320` = 800×480 already — flagged
in `DSP-PATCH-ANALYSIS.md` §8 as unresolved; our writer overwrites w/h anyway.

### 4.3 Per-frame packet (`live.inc:279-285`)

```
prop(121, 3, 0)        /* frame boundary marker, every frame */
prop(14, 0, pts_us)    /* video PTS in microseconds; DSP divides by 1000 then *45 */
prop(9, 0, 0x8fa5)     /* once, on the first frame only; meaning unknown */
data(<NAL units, 4-byte big-endian length prefixed>)
```

First frame is special: it also carries `prop(9,0,0x8fa5)` and `prop(14,0,0)`
(`live.inc:282`). The ES on the wire is **AVCC (length-prefixed), not Annex-B** —
this is the single most important format fact, and it is why `p_dsp` converts
(§8).

`live.inc:336-339` records two PTS experiments that change DSP behaviour and are
worth keeping as knobs: `nopts` (no `prop(14)` at all → frames shown as they
decode) and `pts-1` (`prop(14)=0xffffffff` → the DSP takes its
`Show Vid no pts` path, lowest latency). Both were **car-tested by that
project** and both are in `p_dsp` as flags (`--nopts`, `--pts-1`).

### 4.4 The 1 MiB ES-ring wrap (PROVEN-HW, `cicaalive.c:329-364`)

The DSP stores the video ES in a 1 MiB ring; a NAL that straddles the wrap is
decoded wrongly (freeze/flicker/artefacts, `AVP_EVENT_ERROR` every 1-2 min with
a static map). The fix that made the errors go to zero on long drives: count the
bytes stored (`avcC` + NAL data), and when a frame ends within the last **60 KB**
before a 1 MiB boundary, append an H.264 **filler NAL (type 12)** that runs
**4 KB past** the boundary. `p_dsp` reproduces this bit-for-bit (§8 verified the
guard fires at 0x100000 and lands on 0x101000).

That counter is empirical — *"found empirically, not from DSP documentation"*,
so the ring size and the two constants are **INFERRED-HW for AA's 800×480
stream** and must be re-validated at our size.

### 4.5 Audio: what actually starts the DSP clock

*"The DSP starts its A/V clock only when the video ES pipe is full (no audio
stream) — ~30 s with tiny AA P-frames"* (`cicaalive.c:109-112`), and
`live.inc:387-391`: a video-only SEI prefill **never** starts it — the DSP sits
in `waitForAudioData`; what starts it is `"Audio Pipe ES buffer is Full"` →
`AVPipeReady` → `StartRefClk`. Hence the silent AAC-LC track:

```
prop(121,4,0) prop(121,0x20,0x80000004) prop(121,0x21,'M4AC')
prop(121,0x22,2) prop(121,0x23,48000) prop(30,0,1) data(<5-byte ASC>)
{ prop(121,4,0) … prop(15,0,pts) data(<silent AU>) }   per 21333 µs
```

with the ASC `11 90 56 e5 00` and a 546-byte silent AU kept in
`cicaalive/aac_sil.h` (`live.inc:74-87`, `:163-185`; asc at `:76`).

**Consequence for B23:** a video-only run may decode nothing for ~30 s (or
forever, in `waitForAudioData`) — that is a *clock* problem, not a codec
problem. Two ways out, in order of preference: (1) send enough video quickly
enough to fill the ES pipe (our clips are 7-15x larger than AA P-frames); (2)
send the silent AAC track. `p_dsp --audio` sends a header + filler AUs but does
**not** carry the proven 546-byte table (deliberately — an unproven silent AU
would be a new unknown); if the clock does not start, copy `aac_sil.h` in.

---

## 5. Shared memory: what the `0x840c` bytes are for

`dspipc_alloc(h, 0x840c, &mem)` (`cicaalive.c:232`), then the whole block is
`0xff`-filled by the caller (`:233`).

What the source *does* show (PROVEN):

* `0x0000`-`0x83ff` is **the packet**: magic, `dlen`, payload, header block,
  entry array (§3.4). Everything the writer writes lives here.
* The stream descriptor splits it as **`0x8000` @ off 0 + `0x400` @ off 0x8000**
  (`:294-295`), i.e. the DSP is told about exactly `0x8400` bytes in two regions.
* The last entry slot ends at `0x83fc`; with an 8-byte entry and 123 entries, the
  array cannot overflow into `0x8400`.

What it does **not** show — **not recoverable from the source**:

* Why `0x840c` and not `0x8400`: the **12 trailing bytes** (`0x8400`-`0x840b`) are
  never read or written by `cicaalive`, and no constant in the client library
  refers to them. `0x840c` also appears exactly once as a literal in BMW's
  `writer_dm642.so` (file offset `0x6180`), so it is BMW's number, but what the
  DSP or the library puts in those 12 bytes is not in our material.
* Whether the DSP **writes** into this buffer (e.g. a completion record) and
  whether we must read it. The buffer-return path is a separate callback, so
  the reference never looks at the memory again. **UNTESTED.**
* Whether `dspipc_alloc` itself reserves a header before `ptr` (the library has
  `dspipc_alloc_uncached`, `hbCacheFlush`/`hbCacheInval`, and `mem_offset64`).
  INFERRED: no — the descriptor's `off` values are relative to `ptr`.

What would settle it: dump the 12 bytes before and after a session on the unit
(`p_dsp` can print them; a `0x840c`-sized read of the buffer after `Stop`), and
compare with the same read in BMW's own DVD playback. Nothing depends on the
answer for a first picture, which is why `p_dsp` keeps `0x840c` and ignores them.

---

## 6. Can we use the same `/dev/dspipc/dm642.0/` channel the HMI's AA plugin uses, with stock firmware and no AA session?

**Yes, with one ordering risk** — and the risk is about *who owns the sub-device
at that moment*, not about the firmware.

Evidence:

1. **There is no "AA mode" in the DSP.** The decoder is chosen by fourcc at run
   time from the stock image (`DSP-PATCH-ANALYSIS.md` §5-§7); `dspload` only
   raises a ceiling. So a channel opened against stock firmware is the same
   channel the plugin uses. **PROVEN.**
2. **The client library, the resource manager and the media path are all stock
   and present at boot**: `/lib/libdspipc.so` (SONAME `libdspipc.so`), `/bin/dev-dspipc`
   running twice (dm642 = pid for `-d dm642`, dra300), `starter.cfg:839` boots
   the DSP image at system start. **PROVEN.**
3. **BMW's own writer is a client of the same library**: `writer_dm642.so` and
   `mmipc_writer.so` list `libdspipc.so` as `DT_NEEDED` and import exactly the
   same ten calls plus `dspipc_reboot` (**PROVEN**, readelf on the dumps). So
   "feed the DSP from a normal process" is the supported shape, not a trick.
4. **Channel identifiers are per-sub-device and exclusive**: the reference
   retries stream `0x20` 20× with the comment *"previous session may still hold
   stream 0x20"* (`:236-238`), and the RM's sub-devices are named
   `command_<hex>i` (`starter.cfg:71`, `/dev/dspipc/dra300.0/command_00000011i`).
   So a channel id is claimed by one client until it closes. **PROVEN** (that
   exclusivity is why the retry loop exists) / **INFERRED** (that the refusal is
   what we will see if someone else holds it).
5. `opencommandchannel`/`openstreamchannel_prio` exist with and without priority
   and `dspipcCloseSubDevice`-style symbols appear in `dspipc-dm642.so`. The
   reference always uses priority `10` — same as everything else on the unit;
   **not recoverable from the source** what the units are.

Risks, in order:

* **R1 — a media source is playing.** `io-media` (via `writer_dm642.so`) owns
  the dm642 sub-devices whenever DVD/video/TV playback is active. Our open would
  then fail (retry loop) or, worse, succeed for `0x14/0x15` while `0x20` is
  taken. Mitigation: `--run` bound, every rc logged, and the probe only while the
  HMI is on a non-media page (radio/NAV/menu). **UNTESTED.**
* **R2 — the DSP is mid-initialisation** right after boot. The reference's
  `GetBinInfo` exists precisely to check that; the answer is a text message on
  `0x15` whose format we have not decoded. **UNTESTED.**
* **R3 — `dspload`'s RAM-only patch vs. our stream.** If the DSP is currently
  running a *patched* image (i.e. someone ran `dspload` earlier in the session,
  which is RAM-only and does not survive a reboot), the decoder state is not the
  stock one. Our ≤720 stream does not depend on the patches either way; the log
  will not tell the two apart except by `GetBinInfo`. **INFERRED, harmless.**
* **R4 — the AA plugin itself.** If the plugin is loaded and an AA session is
  active, its `cicaalive` holds `0x20`. Then our open fails, which is the safe
  outcome. No case where two writers interleave: the ack-based flow control
  assumes exclusive use of the buffer we allocated.

**Not** a risk, on the evidence: damaging the DSP, the HMI, or the boot state.
Nothing here writes the DSP image; `dspipc_reboot` is not called; the plane is
shown by a separate probe.

---

## 7. Evidence table

| Claim | Status | Where |
|---|---|---|
| open sequence, channel ids `0x15/0x14/0x20`, alloc `0x840c` | PROVEN-STATIC (source) + PROVEN-HW (that project's cars) — **UNTESTED here** | `cicaalive.c:228-243` |
| command block layout + word checksum | PROVEN-STATIC (source + library disassembly) | `cicaalive.c:212-225`; `libdspipc` `0x2420`-`0x24a4` |
| command block max 256 B, wrapped in a 0x128 devctl `0x81280505` | PROVEN-STATIC (library disassembly) | `dspipc_sendmessage_ext` |
| stream descriptor `{n=2,flags=1,{0x8000,0,id},{0x400,0x8000,id}}`, devctl `0x82100507` len 0x210 | PROVEN-STATIC | `cicaalive.c:285-297`; `dspipc_senddata` |
| `"MPEG"` packet magic is BMW's own | PROVEN-STATIC (byte in `writer_dm642.so` at `0x8ba4`) | §3.4 |
| 0x800c/0x8010/0x8014 fields, 123 entries at 0x8024 | PROVEN-STATIC (sender side) | `cicaalive.c:288-291` |
| **receiver** semantics of every entry/marker byte | **not recoverable from the source** | §3.4 |
| video header props + 92-byte blob + avcC | PROVEN-STATIC (capture-derived) + PROVEN-HW (that project's cars) | `cicaalive.c:366-385` |
| ES is AVCC (4-byte lengths), not Annex-B | PROVEN-STATIC | `cicaalive.c:316-327`, `live.inc:279-285` |
| 1 MiB ring + 60 KB guard + 4 KB filler NAL | PROVEN-HW (that project, empirically found) | `cicaalive.c:329-364` |
| DSP clock starts on audio-pipe-full, not on video | PROVEN-HW (that project) | `cicaalive.c:109-112`, `live.inc:387-391` |
| ≤720 px decodes on stock firmware | **INFERRED** from `DSP-PATCH-ANALYSIS.md`, **UNTESTED** — this is A14 | `DSP-PATCH-ANALYSIS.md` §7 |
| `dspipc_reboot` = `devctl 0x8004050c` | PROVEN-STATIC (disassembly) | `libdspipc` `0x26a0` |
| two `dev-dspipc` instances, DM642 image booted at start | PROVEN-STATIC (shipped config) | `starter.cfg:839`, `pidin.txt` |
| channel exclusivity / retry | PROVEN-STATIC (source comment) / INFERRED (mechanism) | `cicaalive.c:236-238` |
| the 12 bytes at 0x8400 | **not recoverable from the source** | §5 |
| `p_dsp` packet bytes match the reference | PROVEN-STATIC (host mock, §8) | `out/dsp/p_dsp_main.c` |

---

## 8. What we built

* `out/dsp/p_dsp_main.c` — skeleton writer: open → alloc → three channels →
  `SetDbgLvl`/`GetBinInfo` → mute/start/resume → header → frames → stop/close,
  every rc logged, `--run`/`--frames` bounds, SIGINT/SIGTERM/SIGHUP stop,
  SIGSEGV/SIGBUS/  fault line, no `dspload`, no reboot, no flash, no
  layermanager. Reads **Annex-B**, converts to AVCC, builds the `avcC` from the
  in-band SPS/PPS, and reproduces the ring-wrap guard.
* `out/build-dsp.sh` — docker `bmw-cic-sh4-sdk:qnx632`, link-only stub
  `libdspipc.so` (SONAME `libdspipc.so`) with **exactly** the 10 symbols from
  `libdspipc_symbols.json`; asserts PT_INTERP `/usr/lib/ldqnx.so.2`, `EM_SH`,
  `DT_NEEDED` = {`libc.so.2`, `libdspipc.so`}, every undefined symbol is libc or
  `dspipc_*`, no `dspipc_reboot`, and no `dspload`/`/dev/fs0`/`HBpersistence`
  string in the binary. **RESULT: OK**, 37,830 B, 43 undefined symbols.
* `out/dsp/make-clip.sh` — B24 (§9), verified: 640×360 and 720×480 clips,
  Constrained Baseline level 3.0, SPS/PPS/SEI/IDR in order.

Verified offline, without a unit:

* the stub exports the 10 JSON symbols and nothing else (readelf on the stub);
* the real `/lib/libdspipc.so` from the dumps **does** export all 10 (cross-check
  mode `DSP_REAL=…`) — and **cannot be linked against**: it is stripped and has
  no section headers (only `QNX_info` + `.shstrtab`), so this `ld` reports every
  `dspipc_*` as undefined. Hence the stub, permanently.
* `p_dsp` linked against a host mock of the ten calls reproduces the reference
  packets byte for byte: `"MPEG"`, `dlen`, `entmax=123`, `mra`, and the entry
  tags `0xF9000003/0xF9000020/0xF9000021/0xF9000024/0x9E000000/{off,len}`; one
  packet per frame (120 frames → 121 packets incl. header); the AVCC conversion
  of the 720×480 clip is byte-accounted: 129 NAL units, 679,665 bytes of NAL data,
  **511 bytes of Annex-B start codes removed and 516 bytes of 4-byte length
  prefixes added = 680,181 bytes of ES from a 680,176-byte file**; the ring guard
  fires exactly once at `vpos` 1,000,000 → PAD → 0x101000.

---

## 9. B24 — the clip plan

Constraints and their evidence are in `out/dsp/make-clip.sh`'s header. Short
version:

| Constraint | Value | Status |
|---|---|---|
| width | ≤ 720 px **and** ≤ 45 MBs | PROVEN (two patched constants: `mvk 0x2d0` at `0x094518`, `pic_width_in_mbs` 46 → 51) |
| macroblocks total | ≤ 1620 (unpatched limit `0x81952814`) | PROVEN; 720×480 = 45×30 = 1350 |
| height | not constrained by the source | — |
| profile | baseline is safe; the DSP contains `IS_H264_MP_Dec_C64x` (a *main*-profile decoder), so main/high may work | INFERRED — **nothing in the source restricts profile** |
| level | ≤ 3.0 (720×480@30 is exactly level 3.0: MaxFS 1620, MaxMBPS 40500) | INFERRED |
| B-frames | none (the writer hands decode order + one PTS per frame) | INFERRED |
| AUD | none (one slice NAL = one frame boundary, `live.inc:279-285`) | INFERRED |
| container | Annex-B `.264`; `p_dsp` converts to AVCC | PROVEN |

```
ffmpeg -y -f lavfi -i "testsrc2=size=640x360:rate=30:duration=10" \
  -pix_fmt yuv420p -c:v libx264 -profile:v baseline -level 3.0 \
  -x264-params "cabac=0:ref=1:bframes=0:keyint=30:min-keyint=30:scenecut=0:aud=0:annexb=1:repeat-headers=1:slices=1" \
  -an -f h264 clip_640x360.264
```

(`out/dsp/make-clip.sh` runs this for 640×360 **and** 720×480 and checks the
result.) For real content, scale first:
`-vf "scale=720:480:force_original_aspect_ratio=decrease,pad=720:480:(ow-iw)/2:(oh-ih)/2"`
and drop `-f lavfi -i`.

Order of experiments, and what each settles:

1. **640×360, ~6 s.** If a picture appears: H.264 on stock firmware is real
   (A14's core claim) and the ceiling question is irrelevant to it.
2. **720×480, ~6 s.** If this also works, the 720 px ceiling is the real
   boundary and 800 px needs `dspload` (as `DSP-PATCH-ANALYSIS.md` predicts).
3. Only then, profile: re-encode the same sequence `-profile:v high` (still
   `bframes=0`). If high is refused while baseline works, the decoder's
   main-profile claim is confirmed at the bitstream level. If both work, the
   restriction was a guess and later clips can use higher compression.
4. Level: raise to 4.0 only after 3 — a refused level shows up as
   `AVP_EVENT_ERROR` on `0x15`, not as a wrong picture.

---

## 10. First car probe

Assumes the guard routine already in use (`p_plane`, `p_ch4` were run this way).

```
# 1. what is running, and is the DSP ours
ps -ef | grep -e dev-dspipc -e io-media -e HmiMain     # expect 2 dev-dspipc, no cicaalive
# 2. put the HMI on a non-media page (radio / NAV / menu), USB stick plugged
/mnt/hbuser/tmp/p_dsp --run 15 -o /mnt/hbuser/tmp/p_dsp.log /mnt/hbuser/tmp/clip_640x360.264
# 3. show the plane (separate process, as proven)
/mnt/hbuser/tmp/p_plane --show 28 --hold 30 --reassert 500
```

Read the log for, in this order:

| Line | Means |
|---|---|
| `dspipc_create … rc=0`, `dspipc_alloc … rc=0` | the RM accepted a session (R1/R2 clear) |
| `opencommandchannel_prio(0x14) rc=0`, `openstreamchannel_prio(0x20) try=0 rc=0` | nobody else holds the channels (§6) |
| `SPS: … 640x360` | our parser agreed with the encoder |
| `HEADER avcC=41 bytes` + `PKT mra=1` | the DSP took the stream header |
| `PKT mra=N … returned` for every N | the flow control is working (a `buffer return TIMEOUT` means the DSP stopped consuming) |
| `DSP clock started: …` | the ES pipe filled or audio started the clock (§4.5) |
| `DSP AVP_EVENT_ERROR code=…` | the decode was refused — the payload of the *first* such message is what we need |

Abort criteria: any `TIMEOUT`, more than three `AVP_EVENT_ERROR`, or no
`PKT mra` progress for 5 s → stop (`SIGINT` is handled), `Stop` + `drain` run,
the HMI is untouched. Then `p_plane --show 256` (or whatever the last known-good
source was) if the plane was already shown.

Nothing in this sequence writes the DSP image, calls `dspipc_reboot`, or touches
`/dev/fs0*`, `/mnt/HBpersistence` or boot state.
