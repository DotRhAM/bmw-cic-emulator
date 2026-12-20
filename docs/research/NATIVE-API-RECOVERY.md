# Native API recovery — what the CIC exposes without HmiMain

**Date:** 2026-12-15
**Method:** static analysis of the unit's own binaries, already on disk in `private/dumps/`.
No car access, no flash, no execution on the unit.
**Provenance rule:** every claim below is either **PROVEN-STATIC** (an exported
symbol, a disassembled instruction, a shipped config file — all reproducible
from the files in this repo) or **UNTESTED** (runtime behaviour nobody has run
yet). Nothing here is presented as hardware-verified.

Reproduce any lookup with:

```
./probes/elf_exports.py <elf>                    # exported symbols
./probes/elf_exports.py <elf> --grep vcap        # filtered
./probes/elf_exports.py <elf> --strings --grep PATTERN
```

`probes/elf_exports.py` walks `PT_DYNAMIC` directly because most of the unit's
libraries are shipped **without section headers** (`e_shoff == 0`), so
`objdump -d` / `nm -D` fail on them. The `.dynsym` itself is intact.

---

## 1. Why this matters

The Android Auto plugin's "private surface" (~40 hard-coded `HmiMain` addresses,
78 `iba_*` call sites, fingerprinted per HMI build) exists to reach four things:
video routing, layer alpha, audio connection, and the plugin load trigger.

Three of those four have a **public client API that any process may call**
(`libgf.so.1` + the layermanager client library). `libgf.so.1` is a library our
own probes already link and run against this hardware.

So the native architecture is not speculative: the service layer is already
there, documented by its own export table.

---

## 2. The recovered surface

### 2.1 Display plane control — `libgf.so.1` (336 exports)

`libgf.so.1` is at `usr_lib/lib/libgf.so.1` (103,677 B) and is on the default
`LD_LIBRARY_PATH`. **PROVEN-STATIC:** these symbols are exported and our own
`t_gfx` / `t_knob2` already link and run this library.

```
gf_display_set_layer_order / gf_display_get_layer_order   ← compositor order
gf_layer_attach / gf_layer_detach
gf_layer_enable / gf_layer_disable
gf_layer_set_surfaces / gf_layer_set_outputs
gf_layer_set_src_viewport / gf_layer_set_dst_viewport     ← position + scale
gf_layer_set_blending / gf_layer_set_chroma               ← keying
gf_layer_set_brightness / _contrast / _saturation / _hue  ← video quality
gf_layer_set_filter / gf_layer_query / gf_layer_query_state
gf_layer_update / gf_layer_update_multi
gf_cursor_set / gf_cursor_set_pos / gf_cursor_enable / gf_cursor_disable
```

`gf_layer_query_state` is a **read-only** state query — the safest possible
first contact with the layer API on hardware.

### 2.2 Video input selection — `gf_vcap_*` (the decisive find)

`libgf.so.1` exports a complete video-capture client API:

```
gf_vcap_attach / gf_vcap_detach
gf_vcap_enable / gf_vcap_disable
gf_vcap_set_input_source          ← which input feeds the plane
gf_vcap_set_input_dimensions / gf_vcap_set_input_viewport
gf_vcap_set_output_dimensions
gf_vcap_set_brightness / _contrast / _saturation / _hue
gf_vcap_bind_to_layer             ← bind capture to a display layer
gf_vcap_set_flags / gf_vcap_set_sync_values
gf_vcap_update / iod_vcap_update
```

The driver side is present too — `devg-carmine.so` (175,788 B) exports
`devg_get_vcapfuncs` and implements `carmine_vcap_init/_fini/_set_props/
_set_adjustments/_set_enabled/_bind_layer/_wait_vsync`. **PROVEN-STATIC:** the
capabilities interface exists and is implemented by the graphics driver on this
unit.

**Call shape recovered by disassembly** of `gf_vcap_set_input_source`
(`0x00016c40`, 0x20 bytes — `sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4`):

```
16c46  mov.l r5,@(16,r4)      ; vcap->field_16 = source        (arg1 = source)
16c48  mov.l @(8,r4),r1       ; flags = vcap->field_8
16c4c  or    #0x100,r1        ; flags |= update-video-source
16c4e  mov.l r1,@(8,r4)
16c56  rts
```

So it is a **2-argument setter that only marks a dirty flag**. No devctl, no
hardware touch — the hardware change is deferred to `gf_vcap_update()`. That is
the ideal shape for us: we can stage an input change and commit it deliberately.

Sibling setters follow the same pattern (`set_input_dimensions` → `flags |= 2`)
**but are not all the same arity** — `gf_vcap_set_input_viewport` takes **5**
arguments, not 3: it stores `r5/r6/r7` to `+28/+32/+36` and a **stack-passed 5th
argument** (`mov.l @(8,r14)`) to `+40`. An earlier note here recorded 3 and was
wrong; full per-function counts are in `GF-API-PROTOTYPES.md`.

### 2.2a Hand-declaration hazards — **verified against the bodies**
Originally four assertions; a second pass re-derived each from instructions and
reclassifies two. Full evidence in `GF-API-PROTOTYPES.md`
(§ "Blacklist verification — bodies, not summaries"). All PROVEN.

| function | verdict | the deciding instruction | why it matters to us |
|---|---|---|---|
| `gf_layer_update_multi` | **stand-down: real defect** | `10120: cmp/hs r8,r3` bounds the loop on `count`; the function contains **no `#16`** anywhere, and `add #-128,r15` puts saved `pr` at exactly the slot the second array reaches at `i=16`. So `count == 17` is already a return-address overwrite, and `A[16..31]` silently aliases `B[0..15]` first. | Usable, but only with `count <= 16` and a valid `layers[0]` (it is dereferenced even at `count == 0`). Our wrapper asserts both. Simpler: use `gf_layer_update` per layer. |
| `gf_vcap_bind_to_layer` | **stand-down: real defect, worse than stated** | `16d46: mov.l @r5,r2` executes **before** `16d48: tst r5,r5`, and `r2` is reassigned at `16d4c` — a hoisted ternary load whose result is dead on the NULL path. | **Unbind-by-NULL is unreachable, not merely unsafe.** There is no non-crashing unbind. Consequence for the supervisor: the restore sequence is `gf_vcap_disable` → `gf_vcap_update` → `gf_vcap_detach`, never unbind. |
| `gf_layer_choose_format` | **downgrade: caller obligation** | `10420: add #8,r8 / 10422: mov.l @r8,r5 / 10424: tst / 10426: bt` — stride 8, zero first word terminates, no counter. | Our table must end in a zero `kind`. If it doesn't, that is our bug, not the library's. |
| `gf_layer_set_blending` | **downgrade: caller obligation** | `fef4: mov.l @(44,r1),r1` reads `*(ptr+108)`, gated by `feee: tst r1,r1 / fef0: bt`. Byte-identical to `fcd2/fcd4` in `gf_layer_set_surfaces`. | `blob+12` is a **`gf_surface_t*`**, and `+108` is its 32-bit handle — data handed to the driver, never called. Not a function table. `blob+12` must be a real surface or exactly 0. |

Net: **two stand**, two become usage contracts. The layermanager client library
itself calls `gf_layer_update_multi` **6 times, always `count=2, flags=0`** — i.e.
production already respects the limit, which is evidence the limit is real and
intentional rather than an oversight we can ignore.

Out-parameters that must be declared as pointers: `gf_layer_query` (`out`),
`gf_layer_query_state` (**96 bytes**, with holes at 4–15 and 64–79),
`gf_layer_choose_format` (`max` u32s), `gf_display_get_layer_order`.

**`gf_vcap_t` must stay OPAQUE — proven negative result.** The SDK's
`disp_vcap_channel_props_t` (88 bytes, 16-bit brightness/contrast/saturation/hue
at +44/+46/+48/+50/+52) is **not** what libgf uses. The object is 104 bytes with
its own flat layout (32-bit levels at +68/+72/+76/+92, sync at +52…+64, flags at
+80, layer ids at +84/+88, and `+8` is a *dirty bitmask*, never a size). No base
offset reconciles the two: three independent contradictions (non-constant base,
4-byte vs 2-byte field width, `+8` as a bitmask). Decisive evidence:
`gf_vcap_update` calls `iod_vcap_update(devio, h, (u32 *)&vcap[8], !sync)`, and
that stub ships `msg[8]=h, msg[12]=!sync, msg[16..103] = 88 bytes copied from
vcap+8` — an 88-byte **private payload**, same size as props, different order
(only `video_source` lines up). Full arithmetic in `VCAP-STRUCT-VALIDATION.md`.

Practical rules: never allocate, size or copy a `gf_vcap_t`; use it only as an
opaque handle. Use `disp_vcap_channel_props_t` only where a documented `devg`
vcapfuncs call actually takes it.

**`source` value for DSP642: `2`** (INFERRED, ~75%). The driver's
`carmine_vcap_set_props` accepts exactly `1` and `2` and treats everything else
(`0`, `3`, `4`, …) as the shared "off" arm; the two arms are mirror bit-set and
bit-clear on the same register bit (`or` at `a690`/`a692` vs `not`+`and` at
`a638`/`a63c`). The cfg labels VCAP input 0 as the 7180 and input 1 as DSP642, so
driver `1`→analog, `2`→DSP642. The SDK's `TUNER/SVIDEO/COMPOSITE = 1/2/4` enum is
provably not in use (`4` is treated as off). Out-of-range values are **safe** —
the source is only compared, never used as an offset or index. **Probe settles
the polarity in one pass: try `1`, then `2`.**

### 2.3 Layer manager — `libproject_qnxapp_collect_srvlayermanager_client.so` (75 exports)

Recovered by walking `PT_DYNAMIC` (this file ships with **no section headers
at all**). Our probes already call three of these successfully on hardware:
`lmgrComponentConnect`, `lmgrRegisterDisplayable`, `lmgrShowDisplayables`.

```
lmgrSetOpacity                 ← layer alpha WITHOUT HmiMain's vt[14]
lmgrSetSourceViewport / lmgrSetDestinationViewport
lmgrSetChroma
lmgrLockDisplay / lmgrUnlockDisplay
lmgrRegisterDisplayable / lmgrUnregisterDisplayable / lmgrResizeDisplayable
lmgrShowDisplayables / lmgrHMIConnect / lmgrHMIDisconnect
lmgrGetVfb / lmgrGetDimension / lmgrUpdateVfb / lmgrUpdateVfbRect
lmgrScreenshot                 ← screen capture (verification without a camera)
lmgrDebugUpdateVFB
lmgrComponentConnect / lmgrComponentDisconnect
```

Internal helpers `openCtrl` / `sendReceiveCtrl` / `closeCtrl` plus an imported
`devctl` show it is a `devctl()` client of `/dev/layermanager` (world-writable
node, confirmed in `info/dev.txt`).

`lmgrSetOpacity` is the function the AA plugin reimplements through HmiMain
address `0x08af0210`. The client-library version means **layer alpha needs no
HmiMain at all**. **UNTESTED:** that `lmgrSetOpacity` on the video layer behaves
as `SetAlpha` did — inferred from name, signature family and the plugin's intent.

### 2.4 Audio routing — `libaudiomatrixservice.so` — **REFUTED as the routing layer** (77 exports)

```
AudioMatrix_Init / AudioMatrix_DeInit / AudioMatrix_GetError
AudioMatrix_AddInputChannel / AudioMatrix_RemoveInputChannel
AudioMatrix_AddOutputChannel / AudioMatrix_RemoveOutputChannel
AudioMatrix_SetMatrixNode / AudioMatrix_RunMatrix / AudioMatrix_StopMatrix
AmxSvcComp_SetMatrixNodeByName / _AddInputChannel / _AddOutputChannel
AmxSvcComp_AddExOutputChannel / _RemoveExOutputChannel
```

Internal strings suggest a matrix with named modes: `sss/sw/audiomatrix/audiomatrix.c`,
`nsAmx_SetModeSwitchCb()`, `sAmx_MarkModeChannels()`, `sAmx_GetMatrixMode()`.

**CORRECTED 2026-12-15 — this is NOT the routing layer.** Disassembly (§ "Audio
matrix reachability" below) shows `AudioMatrix_Init` is pure local allocation
(`calloc(1,60)` + mutex + semaphores + `MsgQueue_Init` + `MemMgr_Init`), the
library imports **no** `open`/`read`/`write`/`devctl`/`snd_*`, and "channels" are
named strings plus format metadata (`SAIP_1_AmxDataInput`). It is a
**process-local model** whose `AmxSvcComp_*` wrappers call *into* the plain API
when the framework drives it — the dependency runs downward, not upward.

Consequence: a standalone caller can `AudioMatrix_Init` and get a working matrix
object that routes nothing. The real device-level audio path is elsewhere
(`libpal_audio` with `FACBMIC`/`FABSDS` over ALSA, and — untested candidate —
`libmme.so.1`'s `MmAcquireChannel`/`mme_connect`). The early hypothesis that this
library was the native equivalent of `CPxyConnectionMaster` 0xC4/0x31 is
**withdrawn**.

### 2.5 DSP — `libdspipc.so` + `dspipc-dm642.so`

Already exercised by Android Auto's own out-of-process helper (`cicaalive`), and
both libraries ship on the unit. Nothing new here; listed only so the map is
complete.

### 2.6 GL / GLES — resolve in our favour, with a caveat

`libGLES_CM.so.1` exists (130,739 B) and **EGL 1.0 is implemented inside
`libgf.so.1`** — 40 exported `egl*` entry points including the full surface and
context set:

```
eglGetDisplay / eglInitialize / eglBindAPI / eglChooseConfig / eglGetConfigs
eglCreateContext / eglDestroyContext / eglMakeCurrent / eglReleaseThread
eglCreateWindowSurface / eglCreatePixmapSurface / eglCreatePbufferSurface
eglSwapBuffers / eglSwapInterval / eglQuerySurface / eglSurfaceAttrib
eglWaitGL / eglWaitClient / eglWaitNative / egl_register_apis
```

`libGLES_CM.so.1` also exposes the internal bridge (`egl_gl_create_context`,
`egl_gl_make_current`, `egl_gl_set_draw_surface`, `egl_gl_read_image`, …).

**Caveat:** the SDK ships **no EGL or GLES headers** (only `graphics/3d.h`,
which is QNX's own 3D interface, not GLES). Using GLES means writing our own
minimal EGL 1.0 declarations against the standard API. **UNTESTED** on hardware.

---

## 3. Corrections to earlier documents

Two names misled earlier analysis; both are now settled by export tables:

| name | assumed | actually |
|---|---|---|
| `libcam.so.2` | camera library | **SCSI CAM** (Common Access Method) — `cam_init`, `cam_configure`, `scsi_create_device`, `_scsi_malloc`. Nothing to do with the rear camera. |
| `libhmibidi.so` | "HMI bidirectional", part of the HMI framework surface | **FriBidi** — 67 exports, all `fribidi_*` (Unicode bidi text shaping). It is a *text* library. `CIC-DUMP-FORENSIC-REVIEW.md` §3.2 groups it with the Harman framework; that grouping is wrong, though the `NEEDED` edge from HmiMain is real. |

Consequence: there is **no camera client library** on the unit. The rear camera
is a video source (`CPxyCameraRearView`, `CPxyCameraRearViewAnalog` in HmiMain;
FBAS/YC inputs on the 7180 per `videoctrl-L6.cfg`), i.e. **the same `gf_vcap`
primitive as AA video**. One mechanism, several sources — which is the strongest
argument for the supervisor design.

---

## 4. What is still unproven

1. **The `gf_vcap` source index for DSP642.** Strong candidate `1` (cfg input
   numbering), unproven.
2. **That the `gf_vcap` path works at runtime on this unit.** The API and driver
   exist, but **no shipped binary calls `gf_vcap_*`** — string scan across every
   file in `private/dumps/` finds the symbol only inside `libgf.so.1` itself. BMW drives
   video some other way (HmiMain's `CPxyVideoSink` proxies). This is an
   available-but-unexercised code path: clean, but with no on-unit precedent.
3. **That `lmgrSetOpacity` on the video layer reproduces the plugin's alpha
   behaviour.**
4. ~~That `AudioMatrix_*` is reachable without joining the service framework.~~
   **RESOLVED (2026-12-15):** it is reachable, and it is the wrong layer — a
   process-local matrix model with no device I/O. Audio routing is still an open
   question; see §2.4 and the reachability section at the end of this file.
5. **Whether the trace port `:7331` accepts two simultaneous readers** — decides
   whether the supervisor is the sole input reader or workers connect directly.
6. **Profiles/signatures for all `gf_vcap_*` and `gf_layer_*` functions.** Only
   `gf_vcap_set_input_source` has been disassembled. The rest follow the same
   arg0 = object convention, but that is inference, not proof.
7. **Whether `libmme`/`libmmedia` provides the native audio (and video)
   connection abstraction.** `MmAcquireChannel`, `mme_connect`,
   `mme_audio_get_status` suggest it does; unexamined.

---

## 5. Next probes, ordered by cost

### Car-free (can run now)

- **P1 — full signature recovery.** Disassemble every `gf_vcap_*` and
  `gf_layer_*` in `libgf.so.1` and derive prototypes from the register use.
  Removes the guesswork before anything touches hardware. Pure disassembly.
- **P2 — `AudioMatrix` dependency graph.** Determine whether `AudioMatrix_Init`
  needs the `CDispatcher` framework or initialises standalone (disassembly +
  imported-symbol set).
- **P3 — `dev-videoctrl` acquisition.** The binary is **not** in the dumps.
  Small pull over FTP, read-only, gives the 7180/I2C side and settles whether
  `dev-videoctrl` is purely analog-decoder configuration (as its `.cfg` implies)
  rather than a competitor to `gf_vcap`.

### Hardware (needs the unit powered)

- **P4 — layer state, read-only.** `gf_layer_attach` + `gf_layer_query_state`
  for each layer index; dump the layer table without changing anything. Proves
  we can enumerate layers and see which one is the video plane.
- **P5 — vcap source scan.** `gf_vcap_attach` → for each source index call
  `gf_vcap_set_input_source` + `gf_vcap_update`, observe the display, restore.
  **This is the single test that closes the video question.** Cheap, reversible,
  no flash, and can be run with the DSP idle — the expected result is a black or
  noise plane rather than a picture, which still proves the routing.
- **P6 — the real gate.** Local H.264 → DSP → the plane from P5. If a clip we
  fed appears on screen while HmiMain is untouched, the native video path is
  proven end to end.
- **P7 — trace port contention.** Two concurrent `nc` connections; do both see
  events?

---

## 6. What this changes

The plan's risk profile moved from "does a native video path exist?" to "which
integer selects the DSP input?". The fragile HmiMain surface is no longer needed
for *any* of its four purposes:

| purpose | old route | native route | status |
|---|---|---|---|
| video input select | `CPxyVideoSink::SetSource` `0x08ce48e0` | `gf_vcap_set_input_source` | symbol + call shape proven, runtime untested |
| video start/stop | `CPxyVideoSink::StartVideo` `0x08ce40e4` | `gf_vcap_enable` / `gf_vcap_update` | proven-static |
| video plane / alpha | `SetAlpha` `0x08af0210` | `lmgrSetOpacity`, `gf_layer_*` | proven-static |
| layer order | HmiMain layer scan | `gf_display_set_layer_order` | proven-static |
| audio routing | `CPxyConnectionMaster` 0xC4/0x31 | **TBD** — not `AudioMatrix_*` (refuted, see §2.4); candidate `libmme` `MmAcquireChannel`/`mme_connect` | refuted one candidate, other untested |
| load trigger | plugin manifest | process launch (supervisor) | design |
| decode | (already native) | `/dev/dspipc` + out-of-process helper | already proven by AA's own design |

HmiMain is then genuinely only a trigger — and never the thing we depend on.

---

## Audio matrix reachability

*Appended 2026-12-15. Supersedes the open question in §2.4 and §4 item 4. Static only;
no car, no execution.*

**Verdict: standalone-reachable — and that is the problem.** A process that links
`libaudiomatrixservice.so` and calls the plain `AudioMatrix_*` API needs **no part of**
BMW's service framework. `CDispatcher_*` / `CDChannel_*` live in a *layer above* that
API and are only reached through an internal, non-exported message handler. But the
library never touches an audio device, so a standalone matrix **routes nothing**. The
0xC4 / 0x31 proxy connections are not this library.

### 7.1 What `AudioMatrix_Init` actually does (PROVEN)

`AudioMatrix_Init` = `0x00006414`, 0x1a0 bytes, disassembled in full. Its complete call
list, in order:

```
validate args (5 non-null checks, incl. *ppAmx == NULL)  → return 1 (bad param)
internStarRec_PAL_calloc(1, 60)      → *ppAmx  (60-byte control block)  → ret 6 on fail
StarRec_PAL_MutexInit (block+0)
StarRec_PAL_SemaInit  (block+44) / (block+48) / (block+52)
MsgQueue_Init         (block+20, arg_depth)
StarRec_PAL_ThreadInit(block+4)
MemMgr_Init                                   → handle at block+16
arg1                                  → block+40
```

Nothing else. **No `CDispatcher_*`, no `CDChannel_Init`, no `ConfigMgr_*`, no `open()`,
no device, no socket, no name lookup, no registry.** It cannot block on a service
because it never talks to one; the only lock is its own mutex. Error returns recovered
from the code: `1` invalid parameter, `2` internal, `6` no memory (and `3` = "not
found" from the channel lookup path).

Recovered shape (order of the last three scalars is INFERRED from the config key
names `Amx_MemPoolSize` / `Amx_MemIncSize` / `Amx_MsgQueueDepth`):

```c
int AudioMatrix_Init(AudioMatrix **ppAmx, unsigned32 something,  /* → block+40 */
                     unsigned32 memPoolSize, unsigned32 memIncSize,
                     unsigned32 msgQueueDepth, unsigned32 threadPrio);
```

`AudioMatrix_RunMatrix` (`0x6ee4`) is what creates the worker thread
(`StarRec_PAL_ThreadCreate(state+4, fn@0x2b34, amx)` then spins on `amx+8` in 10 ms
steps until it reads 1). `AudioMatrix_StopMatrix` (`0x6f6c`) posts a `MsgQueue_SendMsg`
on `amx+20` and then `StarRec_PAL_ThreadWait`. That thread (`0x2b34`) only pumps the
message queue and calls `sAmx_*` mode/callback logic — no I/O.

**Load-time is clean (PROVEN).** `DT_INIT` is `0x1448`; it walks a constructor list
whose head (`GOT 0x135ac → 0x133e4`) contains `0xFFFFFFFF`, i.e. the list is **empty**.
`DT_INIT_ARRAY` is absent. So `dlopen`'ing or linking the library executes no
constructor and publishes nothing.

### 7.2 The framework boundary is a layer *above* the plain API (PROVEN)

61 PLT imports were recovered exactly (resolve each stub's GOT literal against
`DT_JMPREL`; stub base `0x14cc`, stride `0x1c`, and the GOT offset of stub *k* equals
`rela[k].offset - DT_PLTGOT`, which verified for all 61). The whole import set is
`StarRec_PAL_*`, `MemMgr_*`, `MsgQueue_*`, `GCFStruct_*`, `ConfigMgr_*`, `CDispatcher_*`,
`CDChannel_*`, `CDC_ThrowMsg`, `SSSMonitor_Write`, `memset`, `__udivsi3_i4`. There is
**no** `open/read/write/devctl/snd_*` import of any kind.

Location of every framework reference, versus the plain API:

| region | contents | framework imports |
|---|---|---|
| `0x6414`–`0x891c` | the 12 plain `AudioMatrix_*` functions + `sAmx_*` helpers | **none** |
| `0x891c`–`0xae3c` | one monolithic internal message handler (5.6 KB, starts `0x98ae`; the exported `channelDescription` descriptor points into it at `0x98d0`) | all of them |
| `0xae3c`–`0xb300` | the exported `AmxSvcComp_*` adapters | `CDispatcher_SendError2Router` only |

- First `CDispatcher_*` call site in the file is `0x8976`; `CDispatcher_AddCallMsgListener`
  at `0xab54`+, `AddCtrlMsgListener` at `0xad2c`, **`CDispatcher_PublishSvcComp` at
  `0xad96`** — all inside the handler above. `ConfigMgr_GetValueStringElem` (`0x9ae6`,
  `0xa652`) and `GetValueIntegerElemDef` (`0xa9dc`, `0xaa1c`, `0xaac0`) likewise.
- **The dependency runs the other way round.** `AmxSvcComp_AddInputChannel` (`0xaea8`)
  does `mov.l @r4,r4` to fetch `pAudioMatrix` out of the service-component context and
  then calls the *plain* `AudioMatrix_AddInputChannel` (same for every `AmxSvcComp_*`).
  The `AmxSvcComp_*` functions are clients of the plain API, not a wrapper that the
  plain API needs.
- The exported data objects `channelDescription` (`0x13534`) and `channelParam`
  (`0x13578`) are the CDChannel descriptor: `{"AudioMatrixService", "AMX", &0x1359c}`,
  `{"AmxIdle", ...}`, with relocations to `CDChannel_Init` / `CDChannel_DeInit`. That
  descriptor is how the SCP host agent finds and drives this library remotely — and it
  points at the handler that publishes, so **publishing only happens when the framework
  delivers a message**, never at load.

So: framework = optional remote-control shim; plain API = the engine. Confirmed from
instructions, not from the import list alone.

### 7.3 What a "channel" and a "matrix node" are (PROVEN)

They are **named strings in a routing graph**, not device names, not MOST/amp ids, and
not io-audio PCM names.

- `AudioMatrix_AddInputChannel(pAmx, pName, ppOut)` (`0x65b4`): rejects a NULL or empty
  name, takes the mutex, looks the name up (`3` = not found), `calloc(1,124)`, installs
  a 14-slot internal function-pointer table at `+0..+52` (slots resolved to `0x3a4c,
  0x3c28, 0x3cb4, 0x3d2c, 0x3de4, 0x3e2c, 0x3e98, 0x3f04, 0x3f90, 0x44f4, 0x4674,
  0x47f0, 0x496c`, …), `strcpy`s the name
  into a fresh buffer at `+60`, then links the node onto `amx+24` (`new->+56 = old head`).
- `AudioMatrix_SetMatrixNode(pAmx, pInputName, pOutputName, eAmxSetOption)` (`0x7d28`):
  mutex, then an internal `0x3154`. Strings prove both endpoints must already be
  registered ("specified input channel to set is not registered", "…(external) output
  channel…").
- The vtable's own error strings name the payload a node carries: *static header*
  (`sAmxInputChannel_CbStatHdrSetSampleRate`, `sAmxOutputChannel_CbStatHdrGetSampleRate`,
  `…GetNumChannels`, `…GetMuxType`) and *dynamic header* (`…CbDynHdrSetValue`,
  `sAmx_DynHeaderCheckValueDef`: "value type does not correspond to value identifier").
  A node is a **name + audio-format metadata + mode membership**, i.e. a routing and
  format-negotiation entry.

Channel/mode names are exactly the ones the SCP config defines — from
`/etc/sss/en_US/default.cfg` lines 189–194 (identical file in every locale):

```
AudioMatrixService_AmxMultiMode.AmxRecog      = AmxRecognition, AmxPrompting_1
AudioMatrixService_AmxMode.AmxRecognition     = SAIP_1_AmxDataInput,  Recognizer_AmxOutput
AudioMatrixService_AmxMode.AmxPrompting_1     = Prompter_AmxInput_1,  SAOP_1_AmxOutput
AudioMatrixService_AmxMode.AmxPrompting_2     = Prompter_AmxInput_2,  SAOP_2_AmxOutput
```

`AudioMatrixService` is also listed in `HostAgent.RegfSvcList_*` (line 110–115) — a
registered SCP service, not a device driver.

**Device names are somebody else's business.** `FACBMIC` / `FABSDS` appear in the same
cfg as *PAL* device identifiers (`SAIP_1_AmxRecognition.DeviceID_FACBMIC = PAL,4,SAMPLE,
128,11025,256,0,2`, `SAOP_1_AmxPrompting_1.InputChannel_1 = PAL,FABSDS,1,30720,0,0`) and
are opened by `libpal_audio.so` through ALSA (`snd_pcm_open_name`, `StarRec_PAL_AudioIn_
Open_Device` / `AudioOut_Open_Device`). The matrix never sees them: a `strings` scan of
`libaudiomatrixservice.so` finds **no** `FACB`, `FABS`, `DSP`, `tuner`, `AUX`, `/dev`,
`pcm` or `snd` string at all.

### 7.4 The library does no audio I/O whatsoever (PROVEN)

Given the import set in §7.2 there is no mechanism by which this library can move or
gate samples: no device open, no read/write, no devctl, no shared-memory attach shown,
no `snd_*`. `DT_NEEDED` lists `libasound.so.2` but **zero** symbols are imported from it
— a stale linker edge, not a dependency. The data plane is the clients' (SAIP/SAOP/
Prompter read and write PAL devices themselves) and the matrix supplies the topology,
the negotiated format, and mode-switch notifications.

### 7.5 Consequence for the Android Auto work (INFERRED)

The proxy connections the plugin drives (`CPxyConnectionMaster` `0x08b9d308` /
`0x08b9d460`, ids `0xC4` and `0x31`) are an HMI/proxy-layer concept. `libaudiomatrix
service.so` only ever names speech channels and modes; it has no code path that could
enable a vehicle audio path, and the DSP/music route (`0xC4`) appears nowhere in it.
The plugin's own note — "it only carries signal while connection 0x31 is active, and
when 0x31 comes up BMW's speech service opens the capture device too, first opener
wins" (`src/libcicaa/aa_mic.h`) — describes pal/io-audio arbitration, not matrix
routing. So **replacing `CPxyConnectionMaster` with `AudioMatrix_*` will not reproduce
0xC4/0x31.** The native equivalents to chase are (a) whatever actually gates the
amplifier/io-audio path for 0x31, and (b) `libpal_audio` device handles, which AA
already uses directly. Marking the §6 row "audio routing → `AudioMatrix_*`" as
**wrong target** is the honest reading; the mechanism behind `0xC4/0x31` is still
undetermined.

### 7.6 Safest first hardware probe (read-only in effect)

`AudioMatrix_GetError` (`0x7fd8`) is a pure lookup: it bounds-checks the code against 7
and jumps through a table to return a static string. It has no side effects.

```
dlopen("libaudiomatrixservice.so", RTLD_NOW)
dlsym AudioMatrix_Init / GetError / DeInit
AudioMatrix_Init(&amx, 0x1000, 0x1000, 0x400, 8, 10)   /* local 60-byte block, 1 mutex,
                                                          3 semas, 1 msgqueue, private heap */
AudioMatrix_GetError(0)  → expects "No error occured."
AudioMatrix_DeInit(&amx)
```

This proves the library loads, links and initialises with no framework present, and —
because every allocation is process-local and the constructor list is empty — it is
incapable of disturbing the running service. It does **not** prove anything about audio.
For the audio question there is no read-only call at all: the plain API has no query
(`AudioMatrix_GetNodes` exists only as an SCP/GCF message inside the handler at
`0x98ae`). Anything that would show real routing is a *write*, and §7.7 says why not to
bother.

### 7.7 Risk

Low, and that is the tell. `Init` calloc's its own control block; nothing is shared,
nothing is named in the filesystem or published to the router; a second process simply
gets a second empty matrix. It cannot "fight" the owner because it never reaches the
owner's objects. The realistic risks are different:

1. **Name collision inside one process only** — harmless if standalone.
2. **Pal/io-audio starvation** if you did this to grab `FACBMIC`: the plugin already
   documents first-opener-wins contention against BMW's speech service. That risk lives
   in `libpal_audio`, not here.
3. **A false positive.** Because it always "succeeds", a standalone matrix will look like
   working code: channels register, `SetMatrixNode` returns 0, nothing is audible. Any
   experiment based on it should be treated as void until it is tied to a device path.

### 7.8 What I could not establish

- **How the svc-comp handler is entered in practice.** The publish path (`0xad96`) is
  inside a function with no exported symbol and no constructor; the only visible entry is
  the exported `channelDescription`/`channelParam` descriptor consumed by
  `CDChannel_Init`. That the SCP host agent drives it from there is INFERRED, not proven.
- **The exact `AudioMatrix_Init` parameter order** for the last three scalars (inferred
  from cfg key names).
- **Whether the matrix participates in sample flow at all** vs. being format negotiation
  plus mode notification. Absence of any I/O import strongly suggests the latter, but I
  did not trace every one of the 13+ vtable slots through `sAmx_*`.
- **The individual signatures of the `sAmx_*` internals.** Only public entry points and
  the framework boundary were recovered.
- **What `0xC4`/`0x31` actually are.** Nothing in this library, `libpal_audio`, or the
  cfg ties those integers to anything; the HmiMain side is still a black box.

*Reproduce:* `./probes/elf_exports.py <lib> [--needed|--strings --grep PAT]`, then
`objdump -D -b binary -m sh4 --adjust-vma=<vaddr>` per the recipe at the top of this
document. The PLT-to-symbol map used above is derived from `DT_JMPREL`
(stub base `0x14cc`, stride `0x1c`) and is recomputable in ~20 lines of Python.

---

## Media engine (mme/mmedia) as the connection layer

*Appended 2026-12-15. Static only; no car, no execution on the unit. This closes §4 item 7
and the "TBD" audio-routing row in §6. Every claim is labelled **PROVEN-STATIC** (an
instruction, import, string or shipped config in `private/dumps/`) or **INFERRED**.*

**Verdict: NO — neither library is the connection layer, and neither can carry a caller's
PCM to the amplifier.** `libmme.so.1` is the client of BMW's **media player service**
(`/usr/sbin/mme`, a resource manager at `/dev/mme`). `libmmedia.so.1` is an **in-process
media filter-graph framework** whose "channels" are graph pads resolved through plugin
DLLs in `/lib/dll/mmedia`. Both were disassembled in full (§8.2–§8.4). The audio device
layer they ultimately feed is ALSA — `libasound.so.2` → `/dev/snd/pcmC0D*p` → `io-audio`
→ `deva-ctrl-hb_fpga.so` — and the audibility switch the Android Auto plugin is chasing
is **not** in that stack either (§8.7, §8.8).

### 8.1 What each library actually is (PROVEN)

`DT_NEEDED` and the complete `DT_JMPREL` import list, recovered by parsing `PT_DYNAMIC`
and resolving every PLT slot:

| | `libmme.so.1` (45,056 B) | `libmmedia.so.1` (45,056 B) | `libpal_audio.so` (20,480 B) |
|---|---|---|---|
| `DT_NEEDED` | **`libc.so.2` only** | **`libc.so.2` only** | `libasound.so.2`, `libpal_core.so`, `libm.so.2`, `libsocket.so.2`, `libc.so.2` |
| imports | `open` `close` `fcntl` `MsgSend` `MsgSendv` `MsgSendsv` `MsgSendvs` `_devctl` `devctlv` `TimerTimeout` + `malloc`/`calloc`/`realloc`/`free`/`mem*`/`str*` | `pthread_*` `mmap64` `munmap_flags` `atomic_add/sub` `clock_gettime` `bsearch`/`qsort` `printf` and **`AoGetInterface` `AoFindStreams` `AoFindFormats` `AoFindMime` `AoFindName` `AoAddDirectory` `AoIterateHoldGet` `AoRelease` `AoLog`** | **`snd_pcm_*` only** — `snd_pcm_open`, `snd_pcm_open_name`, `snd_pcm_plugin_params/setup/prepare/write/read/status/flush/drain`, `snd_pcm_capture_go` |
| device I/O | via **resource-manager messages on one fd** | **none of any kind** | ALSA PCM |
| VERSION string | `NAME=libmme.so / DESCRIPTION=MME Client library / VERSION=20.10.23.1 / DATE=2010/09/16` | `NAME=libmmedia.so` | — |
| what it is | **client of the MME media-player service** | **mmedia filter-graph engine** (Harman media framework) | the PAL audio device layer |

Three consequences, each PROVEN by the import set:

1. **Neither library depends on another BMW service library.** No `libsac`, no
   `libscp_core`, no `libqdb`, no `libaudiomatrixservice` in either `NEEDED` list.
   `libmmedia`'s `Ao*` symbols are unresolved in its own table — they come from
   `libaoi.so.1` (53 exports, `AoGetInterface` at `0x18a0`), i.e. the *caller* must link
   it. That is a plugin-framework convention, not a service dependency.
2. **`libmmedia` can reach no device at all.** It has no `open`, no `read`/`write`, no
   `devctl`, no `MsgSend`, no `snd_*`. It is a graph/pad/format-negotiation engine plus a
   DL loader for filters. Its only path-like string is `/lib/dll/mmedia`, which is also
   the value of `MM_INIT_MME` in `starter.cfg` → `MM_INIT=/lib/dll/mmedia`.
3. **`libmme` is a pure resource-manager client** — `open`/`close`/`fcntl` for the
   connection, `MsgSend*`/`devctl*` for the API. This is the same shape as the
   layermanager client (§2.3), not the same shape as `libaudiomatrixservice`.

**Negative result worth recording:** a `strings` scan of **every file in `private/dumps/`** finds
`snd_pcm_open` in `libpal_audio.so` and nowhere else, and `snd_mixer` in **no** captured
binary at all. `libaudiomatrixservice.so` has a stale `NEEDED libasound.so.2` edge with
zero symbols imported from it (§7.4). So in the captured userland, exactly one library
touches audio hardware, and it does so through `snd_pcm_*` only.

### 8.2 `mme_connect` — what the connection is (PROVEN)

`mme_connect` = `0x000033e0`, 112 bytes. Full recovered body:

```
33ec  mova  0x3440,r0 / 33ee mov.l 0x3440,r12 ! 0x73b4 / 33f0 add r0,r12   ; r12 = GOT (0xa7f4)
33f8  mov   #1,r4 ; 33fa mov #48,r5                                        ; calloc(1,48)
33fe  bsrf  r1  -> 0x2588 [calloc]
3408  mov   r9,r0 ; 340a or #2,r0                                          ; flags | O_RDWR(2)
340c  mov   r10,r4 ; 340e mov r0,r5                                        ; (path, flags|2)
3412  bsrf  r1  -> 0x2660 [open]
3416  mov.l r0,@r8                                                        ; handle->fd_0 = fd
3418  cmp/eq #-1,r0 ; 341a bt 0x3422
3422  mov r8,r4 ; 3426 bsrf r1 -> 0x2690 [free]  ; on failure: free(handle), return NULL
```

```c
/* PROVEN by the instructions above */
void *mme_connect(const char *path, int flags);   /* open(path, flags | O_RDWR), handle or NULL */
```

The **path comes from the caller** — `libmme` contains no device path string of its own.
The shipped MME client utility supplies it: `mmecli` (193 KB, `usr_sbin/sbin/mmecli`)
contains both `/dev/mme/default` and `/dev/qdb/mme`. The server contains `/dev/mme`.
**So the connection target is the resource-manager node `/dev/mme/default`** (INFERRED
from `mmecli` being the reference client; the node name itself is PROVEN as a string).

Handle layout recovered from all users of the handle (PROVEN):

| offset | size | meaning | proven by |
|---|---|---|---|
| +0 | 4 | **fd** of the open connection | `mme_disconnect` `mov.l @r8,r4` → `close` |
| +4 | 4 | timer/clock selector, set to **5** | `mme_set_api_timeout` `mov #5,r1; mov.l r1,@(4,r4)` |
| +24/+28 | 8 | API timeout, 64-bit, `seconds * 0x0F4240` (1,000,000) | `dmulu.l` + `sts macl/mach` + `mov.l r1,@(24,r4)` / `r2,@(28,r4)` |
| +32/+36 | 8 | flag pair set to 1 / 0 | same function |
| +44 | 4 | auxiliary buffer freed on disconnect | `mov.l @(44,r8),r4` → `free` |

Other primitives on the same fd (PROVEN):

- `mme_disconnect` (`0x3460`): `close(*h)`; `free(h+44)`; `free(h)`.
- `mme_set_connect_flags` (`0x9520`, 48 B): `fcntl(h->fd, 4, flags)` — i.e. a
  `F_SETFL`-class fcntl on the connection fd (setting e.g. `O_NONBLOCK`).
- `setup_timer` (`0x2740`, internal, called by nearly every API): if `h+24|h+28` is
  zero it returns immediately; otherwise `TimerTimeout(0, 0x50, &h+4, &h+24, NULL)`.
- **`mme_set_api_timeout` (`0x26a0`) is called by nothing inside the library.** `calloc`
  zeroes the handle, so the default state is *no timeout*: a stalled or wedged MME server
  makes `MsgSend` block a client forever. (PROVEN: no call site to `0x26a0` in the text.)

### 8.3 The message frame, and what an MME "channel" is (PROVEN)

Every API call is a single `MsgSend` of a request struct, sometimes with the reply
overlaid on the same buffer. Two decoded examples:

```
; mme_play(0x4ac0, 132 B)  -> 24-byte frame
[0]  = 0x0113   (uint16 magic)
[2]  = 24       (frame length in bytes)
[4]  = 19       (uint16 protocol version)
[6]  = 1        (uint16 opcode)
[16] = arg2     (uint64 media-store file id, split across +16/+20)
[20] = arg3
MsgSend(fd, frame, 24, NULL, 0)          ; 4b06

; mme_zone_create(0x39c0, 212 B) -> 112-byte frame
[0]=0x0113  [2]=112  [4]=19  [6]=65      ; opcode 65
memcpy(frame+8, name, 100); frame[107]=0 ; name, max 99 chars
MsgSend(fd, frame, 112, frame, 16)       ; reply overlaid; out[0]=reply+8, out[1]=reply+12

; mme_play_attach_output(0x3740, 140 B)  -> 24-byte frame
[0]=0x0113  [2]=24  [4]=19  [6]=61       ; opcode 61, +8 = zoneid, +16/+20 = 64-bit outputid

; mme_audio_get_status(0x62a0, 156 B)    -> 64-byte frame + iovec
[0]=0x0113  [2]=64  [4]=19  [6]=70       ; opcode 70
```

The server prints the opcode enum it dispatches, so the numbers map to names directly:
`usr/sbin/mme` contains `RCV(ccid %llu) -> MME_IOMSG_TYPE_PLAY/CREATEZONE/
ATTACHOUTPUT/…/AUDIOSTATUS/DEVICE_GET_CONFIG`. The header field at +6 is that enum.
(PROVEN: layout and magic `0x0113`/`19` from instructions; opcode↔name mapping INFERRED
from matching argument shapes to the server's own log strings — `61` carries
`zoneid=%d outputid=%llu`, `65` carries `name=%s`, `70` is `AUDIOSTATUS`.)

**What a "channel" is in MME — it is a database row id, nothing else.** Recovered object
model from the server's SQL and log strings:

`connection (OCB) → control context (ccid) → zone (zoneid) → output device (outputdeviceid)`

```
SELECT ccid, name, zoneid FROM controlcontexts ORDER BY ccid;
SELECT outputdeviceid, devicepath, type FROM outputdevices WHERE outputdeviceid=%llu;
INSERT INTO zoneoutputs(zoneid, outputdeviceid) SELECT ?1, outputdeviceid ...
Could not attach output %llu to zone %llu. Check that the outputdevice exists, and that
  it isn't already in the zone.
No outputdevices are configured for zone %lld
```

So `mme_play_attach_output(h, zoneid, outputid)` binds a DB-registered **output device**
(row = `devicepath` + `type`) into a **zone** which a **control context** (one per client
connection) currently uses. The ids are 32/64-bit integers assigned by MME's own qdb
database at `/dev/qdb/mme` — **not** a MOST/amp path, **not** a PCM device name, and not
anything the client may choose. There is no exported API to *create* an outputdevice
only `outputdevices_getattr/saveattr` internally, no `mme_output_create`. (PROVEN from the
SQL string set; the absence of a create API is PROVEN from the export table.)

`mme_audio_get_status` is `MME_IOMSG_TYPE_AUDIOSTATUS` — player status (the shipped
`mmecli` labels it `audio_get_status`, alongside `samplerate`/`bitrate`/`num_channels`
from the `nowplaying` table). It is a **read** of what the player is doing, not a routing
knob.

**Playback is delegated to io-media, one hop further out (PROVEN):**

```
/dev/io-media/graphs/trackplayer
/dev/io-media/graphs/
/dev/io-media/controls/%s
iom_set_volume / iom_get_volume            (imports of usr/sbin/mme)
```

`usr/sbin/mme` imports **no `snd_*`/`ado_*`/`iom_*` symbol at all** (`DT_NEEDED`: libm,
libxml2, libc; 217 undefined symbols, none audio). It drives the `io-media-margi` process
over `/dev/io-media`, and *that* process owns the audio output. MME is a media **session
controller**, three layers above the DAC.

### 8.4 `libmmedia` — `MmAcquireChannel` is a filter pad (PROVEN)

- `MmCreateGraph(name)` = `0x3920`, 232 B: `calloc(1,112)`, `strdup(name)` → `+4`,
  `pthread_mutex_init(+72)`, `pthread_cond_init(+80)`, `[0]=1`, `[28]=16`, `[60]=-1`.
  **No `open()`, no path, no device.** A graph is a local object.
- `MmAcquireChannel` = `0x3de0`: reads `ctx+8` (1 or 2), takes the plugin handle at
  `filter+20`, then `AoGetInterface(handle, name, 101, 0)` and calls `vtable[1]`.
  The two names it passes are in `.rodata` at `0x8b94` and `0x8ba0`:
  **`"MediaInput"`** and **`"MediaOutput"`**. `MmAcquireInputChannel` (`0x73a0`) /
  `MmAcquireOutputChannel` (`0x72e0`) are the public wrappers. Error returns `0xfb4`,
  `0xfb5`, `0xfb2`.
- `libmmfilter.so.1` (the filter DLL shape, 86 exports) imports only `AoGetInterface` and
  `AoLog` and exports `MmcPassiveAcquireInputChannel` / `MmcPassiveAcquireOutputChannel`
  / `MmcPassiveSetInputFormat` / `MmcPassiveIterateOutputFormats`.

So an `Mm*` "channel" is a **named pad on a filter inside a process-local graph**, whose
implementation is a DLL loaded from `/lib/dll/mmedia`. Same conclusion as
`AudioMatrix_*`: a *model*, not a route. In an audio graph the sink pad is the one the
caller writes into; on a real system a media *service* owns the graph and its output
device. `libmmedia` is that service's engine, not its device edge.

### 8.5 The service side is present and running (PROVEN)

`info/pidin.txt`:

```
110623  in/srv-mmelauncher   10r RECEIVE 1
147504  usr/sbin/mme         10r RECEIVE 4      (+17 more threads, 4-5 RECEIVEs each)
245813  n/vdev-medialaunch   10r RECEIVE 1
245815  usr/bin/mme-update   10r SIGWAITINFO
   34   bin/io-media-margi   10r RECEIVE 1
   12   sbin/io-audio        10r SIGWAITINFO / INTR x16 / RECEIVE x16
```

- The server binary **is in the dump**: `private/dumps/.../usr_sbin/sbin/mme`, 1,261,569 B,
  `DESCRIPTION=MME Becker build`. The reference client `mmecli` is there too.
- `/dev/mme` exists as a **directory**, `dr-xr-xr-x root` (`info/dev.txt` line 45), with
  the client node `/dev/mme/default` inside (string in `mmecli`). The node's own mode is
  **not** in the dump — `dev.txt` lists only `/dev` top level, so *"can a non-root process
  open `/dev/mme/default`"* is **undetermined**.
- The server is a genuine resource manager and tracks connections per-OCB:
  `Connection to MME opened (ocb %p)`, `Concurrent MME handle usage pid %d, tid %d!`,
  `-- open devices`: `/dev/mme`, `/dev/qdb/mme`, `/etc/mme.conf`.

So yes, the service side exists, is running, and its binary is available for further
study — but it is a **media player**, and nothing in its API surface resembles
"acquire connection 0xC4/0x31". Its own vocabulary is tracks, playlists, zones, media
stores, copy queue, DVD, metadata.

### 8.6 Consequence for 0xC4 / 0x31

The MME API has **no connection-acquire call** and **no PCM input call**: you cannot hand
it your own sample stream, only a media-store file id (`MME_IOMSG_TYPE_PLAY: "fid=%llu"`,
`MME_IOMSG_TYPE_PLAY_FILE: "msid=%llu, filename=%s"`). To use MME for audibility you would
have to make BMW's player play one of *its* library entries through an *existing* zone and
output device, i.e. take over the head unit's PLAYER source and mutate persistent state in
`/dev/qdb/mme`. That is the opposite of the "no HmiMain dependency" goal, and it still
would not be *our* stream.

Meanwhile `libmmedia`'s graph engine has no device edge, so a standalone graph renders into
nothing — exactly the `AudioMatrix_*` false-positive failure mode described in §7.7.

**0xC4 / 0x31 remain undetermined, but the search space shrank:** they are not
`AudioMatrix_*` (§7), not `Mm*`/`mme_*` (§8), not `libpal_audio` (§8.7), and not one of the
captured PCM device names by themselves.

### 8.7 Alternative path — ALSA is the transport, but not the switch (PROVEN + INFERRED)

`io-audio`'s own command line, from `info/starter.cfg` process 9, is the definitive map of
the unit's audio endpoints:

```
/sbin/io-audio -d hb_fpga fpga_pci_device_id=0x7534, playback_devices=5, capture_devices=1,
  dindex=0, play_fpga_offset=0x0180000, play_dma_channel=0, play_interrupt_vector=7, play_name=FABNavi,
  dindex=1, play_fpga_offset=0x0160000, play_dma_channel=3, play_interrupt_vector=7, play_name=FABSDS,
  dindex=2, play_fpga_offset=0x02a0000, play_dma_channel=6, play_interrupt_vector=7, play_name=FABSys1,
  dindex=3, play_fpga_offset=0x02c0000, play_dma_channel=7, play_interrupt_vector=7, play_name=FABSys2,
  dindex=4, play_fpga_offset=0x0280000, play_dma_channel=9, play_interrupt_vector=7, play_name=FABDMB,
  dindex=0, cap_fpga_offset=0x0e0000, cap_dma_channel=1, cap_interrupt_vector=6, cap_name=FACBMIC
```

| ALSA PCM (card 0) | FPGA offset | DMA ch | name | what it is (from `/etc/sss/*/default.cfg`) |
|---|---|---|---|---|
| playback dev 0 | 0x0180000 | 0 | `FABNavi` | navi prompt out — `SAOP_2_AmxPrompting_2` `InputChannel_1 = PAL,FABNavi,1,30720,0,0` |
| playback dev 1 | 0x0160000 | 3 | `FABSDS` | **speech-dialog prompt out** — `SAOP_1_AmxPrompting_1` = `PAL,FABSDS,1,30720,0,0` |
| playback dev 2 | 0x02a0000 | 6 | `FABSys1` | system sound stream 1 |
| playback dev 3 | 0x02c0000 | 7 | `FABSys2` | system sound stream 2 |
| playback dev 4 | 0x0280000 | 9 | `FABDMB` | fourth stream (DMB) |
| capture dev 0 | 0x0e0000 | 1 | `FACBMIC` | **car microphone**, 4 voices; `SAIP_1_AmxRecognition.Inp_1 = PAL,FACBMIC,2` (voice 2 = 0-based 1) |

`libasound.so.2` (95,805 B, in `private/dumps/lib-20261215/lib/`) opens exactly this namespace:
`/dev/snd/pcmC%iD%ip`, `/dev/snd/pcmC%iD%ic`, `/dev/snd/pcmPreferredp`, `/dev/snd/controlC%i`,
`/dev/snd/mixerC%iD%i`, and exports the full `snd_pcm_*`, `snd_ctl_*`, `snd_mixer_*` set
(210 exports). `deva-ctrl-hb_fpga.so` (46,694 B) creates those PCMs plus a mixer:
`ado_mixer_create`, `ado_mixer_element_io`, `ado_mixer_element_pcm1`,
`ado_mixer_element_route_add`, `ado_mixer_playback_group_create` /
`_capture_group_create`, names `fpga PCM 0` / `fpga-0` / `Playback` / `PCM Out` /
`Capture` / `PCM In`. It is a single-DMA-per-stream driver: `HBFPGA: playback acquire
failure shared DMA in use`, `HBFPGA: playback dma_await timeout`, `Playback devices
already set`.

**So the realistic standalone route to *some* audible audio is ALSA, not MME:**

```
snd_pcm_open_name(&pcm, "FABSDS" /* or card0/dev1 */, SND_PCM_OPEN_PLAYBACK)
snd_pcm_plugin_params / setup / prepare / write / drain
```

That is precisely what `libpal_audio.so` does — and `libpal_audio` is **the only library in
the dump that imports `snd_pcm_*` at all** (PROVEN, §8.1). The AA plugin already uses this
path for its voice channel.

**But ALSA does not make it audible on its own.** The car-measured behaviour recorded in
`third_party/bmw-cic-androidauto/docs/HALLAZGOS.md §7` is: `FABSDS` playback is audible **only
while proxy connection `0x31` is active**, and `FACBMIC` "delivers only zeros without an
active voice connection". Two independent facts pin the gate outside ALSA:

- `libpal_audio.so` imports **only** `snd_pcm_*` — no `snd_mixer_*`, no `snd_ctl_*`, no
  `devctl`. The PAL layer that BMW's speech service itself uses cannot change a mixer
  route, so the 0x31 gain is not a PAL/ALSA write. (PROVEN)
- **No captured binary imports `snd_mixer_*` at all**, and `snd_pcm_open` appears only in
  `libpal_audio.so`. Nothing we have could be the thing that flips the switch. (PROVEN,
  with the caveat that `HmiMain` and the `scp` host agent are **not** in the dump — see
  §3 of `CIC-DUMP-FORENSIC-REVIEW.md` — so this cannot exclude an uncaptured binary.)

INFERRED: the audibility gate is a **DSP/amplifier-domain** action (the DM642 sits on the
amp side and the FPGA only mixes the host's named streams), which is consistent with
`0x31` "displacing" `0xC4` — muting music when the voice dialog takes the amp — and with
`0xC4` needing to be re-requested after `0x31` is released. That is a source-arbitration
semantic, not a PCM-open semantic.

### 8.8 Risk — would a second user fight the running service?

For **MME** (PROVEN from strings/SQL, INFERRED where noted):

- Multiple clients are **expected**: per-connection OCBs, one control context per client
  (`controlcontexts`), `mme_getclientcount`, `mme_getccid`, per-client event
  registrations and notification intervals. There is no "exclusive acquire" on the MME
  API. So a second MME client would not be rejected; it would simply be another player.
- The real contention is **state, not locks**: zones are shared (`zoneoutputs`), an output
  device cannot be attached twice to the same zone (`isn't already in the zone`), media
  stores take named write locks (`media store already held by %s`, `BEGIN EXCLUSIVE`), and
  a `trksession` in use is refused (`Tried to set a trksession(%llu) that is already in
  use`). In other words: **clean rejection for conflicting objects, no fight** — but the
  object you would be touching is the car's now-playing state.
- **Liveness risk, real and unmitigated by default:** the per-handle `TimerTimeout` is only
  armed if the caller calls `mme_set_api_timeout` (§8.2). Nothing in the library does. A
  wedged or slow MME therefore hangs your `MsgSend` forever unless you set it yourself.
- **Zero risk of disturbing audio by merely connecting** (INFERRED, high confidence: the
  only writes in `mme_connect`/`mme_disconnect` are `open`/`close`/`fcntl`).

For the **ALSA** route the contention is sharper and documented: one DMA channel per
stream, so `HBFPGA: playback acquire failure shared DMA in use` / `Playback devices
already set` — second opener of the *same* PCM dev can fail, and the repo's own car notes
record first-opener-wins against BMW's speech service on `FACBMIC`.

For **`libmmedia` / `libaudiomatrixservice`** the risk is the same as §7.7: everything is
process-local, so nothing can be disturbed — and nothing can be achieved.

### 8.9 What is still undetermined, and the smallest probe that settles it

1. **Whether `/dev/mme/default` is openable by a non-root process.** `dev.txt` shows
   `/dev/mme` as a `dr-xr-xr-x` directory; the inner node's mode was never captured.
   **Smallest probe:** `open("/dev/mme/default", O_RDWR)` at the unit's shell (one
   syscall, no message traffic, no side effects). Add `ls -l /dev/mme` to the dump script.
2. **Whether the MME client link even works against this server build**
   (VERSION 20.10.23.1 vs. the deployed `/usr/sbin/mme`). **Smallest probe:** `mmecli`
   already on the unit — run `/usr/sbin/mmecli` and quit; it exercises `mme_connect`,
   `mme_getclientcount`, `mme_get_event` and prints MME's own error strings, i.e. a
   read-mostly client that BMW ships. No code to write, nothing acquired.
3. **Which ALSA device is audible with no proxy connection active.** Unknown for
   `FABSys1`, `FABSys2`, `FABDMB` (never tested); `FABSDS`/`FABNavi` are gated by 0x31;
   `FACBMIC` gives zeros. **Smallest probe:** for each of playback devs 0..4, open, write
   50 ms of a 1 kHz tone at the cfg's native format (22050 mono), drain, close — one
   device per trial, restore by doing nothing. If any dev is audible without 0x31, the
   audibility problem is solved without HmiMain.
4. **Whether the 0x31/0xC4 gate is a mixer control at all.** **Smallest probe (read-only):**
   `snd_mixer_open` + `snd_mixer_elements` + `snd_mixer_element_read` on card 0 and print
   the element/route names. If the FPGA IO element exposes a switchable route list, the
   gate is an ALSA write and a standalone reproduces it; if the list is only
   playback/capture groups, the gate is DSP-side and only reachable by whatever `scp` /
   `CSpeechActivationFilter` calls.
5. **What `0xC4`/`0x31` actually send.** Still the black box (`HmiMain` absent from every
   dump). The cheapest path is no longer library archaeology: it is to log the arguments
   and the downstream service at `0x08b9d308`/`0x08b9d460` (already fingerprinted) or read
   the `scp` host-agent traffic, not to keep looking for a public client API.

**Summary of the answer to the question as asked:** MME is *not* the unit's audio/video
connection layer; it is its media-player service. A standalone process can absolutely use
it (pure `libc` + resource-manager client, no HMI dependency) but it cannot use it to make
an arbitrary PCM stream audible — only to make BMW's player play library entries. The
unit's real audio layer is ALSA over `io-audio`/`deva-ctrl-hb_fpga`, with five named
playback streams; that is the right transport, and the switch that makes a stream audible
is still undetermined and sits outside both stacks.

*Reproduce:* `./probes/elf_exports.py <lib> --needed` is unreliable on these two files
(it mis-resolves `DT_STRTAB` for `libmme`), so the tables above come from a 30-line
`PT_DYNAMIC` walk that resolves `DT_JMPREL` slots to symbol names; PLT stubs are at
`0x2518` (stride 12) for `libmme` with `r12 = GOT 0xa7f4`, and `r12 = GOT 0xa268` for
`libmmedia`, so the GOT displacement in each `mov.l @(d,r12),rN` (`d*4`) names the import
directly. Disassembly: `objdump -D -b binary -m sh4 --adjust-vma=<vaddr>` on
`dd skip=<vaddr>` — for `libmme` the text runs `0x24b0`–`0x9220`, for `libmmedia`
`0x1a5c`–`0x88a0`, and `vaddr == file offset` in both because the first `PT_LOAD` starts
at 0.

---

## Audio, part 3 — the mode that makes the whole question moot

Found in AA's own source after the MME verdict, and it outranks both audio probes.
`third_party/bmw-cic-androidauto/src/libcicaa/aa_audio.h:95-108` (PROVEN, source in tree):

```c
/* v17 BT1: media (ch4) is NOT announced by default, so the phone plays music
 * over its Bluetooth A2DP link to the car. ... usb_media.on restores the ch4
 * announcement. */
g_usb_media = access(AAP_AAUDIO_ON, 0) == 0;
```

and the declaration site (`aa_core.c:368-370`) logs the active mode as:

```
V17 BT1 media over USB ch4 -> DSP (default v54)
V17 BT1 media NOT announced (BT Audio mode): phone uses Bluetooth A2DP
```

So the shipped implementation has **two modes**, and the file's own comment states the
reason BT is the default:

> "That is the only mode in which the steering-wheel/panel keys, the volume range and the
> CIC's source handling work as usual."

### What that means for the standalone architecture

Media audio does not need the unit's audio stack at all when the phone sends it over
A2DP to the car — which is the user's point, now confirmed by the implementation rather
than assumed. USB audio was a **choice**, not a requirement, and it was the choice that
brought the fragile path with it (`0xC4`/`0x31`, DSP `M4AC`, `cicaa_audio` rings).

### The one hard constraint that remains

`aa_audio.h:97-100` (PROVEN): *"Speech (ch5), system (ch6) and the mic (ch7) stay:
Samsung ends the session with 'No audio playback service' if no audio sink is
announced."*

So we cannot announce **zero** audio channels — at least one sink must exist or some
phones drop the session. The minimum viable configuration is:

| channel | v1 (BT Audio mode) | consequence |
|---|---|---|
| ch4 media | announce nothing | music via A2DP, car's own audio, normal keys/volume |
| ch5 speech | announce, **discard** | keeps the session alive; nav prompts silent |
| ch6 system | announce, **discard** | keeps the session alive; UI sounds silent |
| ch7 mic | announce, **discard** | no voice assistant on v1 |

That is a legitimate AA configuration negotiated in `SERVICE_DISCOVERY_RESPONSE`, not a
hack — and it means **audio routing is not on the critical path for a first milestone**.
`0x31` becomes a requirement only if we want prompts or the assistant, and by then the
ALSA path (five named streams: `FABSDS`, `FABNavi`, `FABSys1`, `FABSys2`, `FABDMB`) is
where the work goes.

Honest caveat: this is proven from the **source we hold**, not from a session run on
hardware. The phone-side behaviour ("Samsung ends the session") is the other
implementation's field note, not our own observation.

### Defect found in our own tooling

`probes/elf_exports.py --needed` mis-resolves `DT_STRTAB` for `libmme.so.1` and
`libmmedia.so.1` (the DT_NEEDED names come out as control characters). The symbol tables
in §8 were recovered with a separate `PT_DYNAMIC` walk instead. The script's
`vaddr_map()` picks the first `PT_LOAD` whose range covers the address rather than the
one whose `p_filesz` actually maps it. Fix before trusting `--needed` on any new library.

### Why this is correct but not universal — the Combox dependency

User-supplied domain context (2026-12-15), and it holds the design together:

On **this** car, speech and microphone already work for phone calls, and the audio goes
out over the **Bluetooth** link, not USB. That is because the car ships a **Combox** —
the module that owns multimedia Bluetooth (HFP for calls, A2DP for streaming, plus USB
audio). The CIC is then a display/UI and audio *consumer*, not the Bluetooth gateway.

On a car **without** a Combox, there is no A2DP streaming path into the amplifier, so a
phone in AA mode has nowhere to put its media except **USB → our app → DSP**. USB audio
is therefore not a feature we dropped — it is a **portability requirement for other
vehicle configurations**, of no benefit on this one.

Consequences for the architecture:

1. **Audio capability must be decided at runtime, not at build time.** The clean shape is:
   detect whether a multimedia Bluetooth gateway exists; if yes → BT Audio mode, announce
   no media channel, discard speech/system; if no → announce ch4 and take on the DSP path
   (`0xC4`/`0x31`, `cicaa_audio` rings).
2. **Do not hard-code either mode.** The existing implementation reads a flag file
   (`aaaudio.on`) at every service discovery, which means a human decides per install.
   For us the decision should be *derived* from the vehicle, with the flag only as an
   override.
3. **Detection is an open question.** Candidates, none examined: the MOST device list
   (`/dev/mlb`, `devn-mlb.so`), the vehicle coding (option code for Combox), or a
   trace-stream event at connection time. `CIC-VEHICLE-NETWORK-REVIEW.md` lists the
   telephony proxies HmiMain exposes (`CPxyTelematikTCU`, `CPxyTelephone`, `CPxyTeleX`,
   `CPxyTiTelematics`) but says nothing about Combox presence, so this is a genuine gap
   in our documentation — not a solved problem.

Net effect on priority: unchanged. Audio stays out of milestone one, and the code should
be written so the "no Combox" path can be added later without restructuring.
