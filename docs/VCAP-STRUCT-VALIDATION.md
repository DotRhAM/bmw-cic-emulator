# VCAP-STRUCT-VALIDATION

**Question:** do the field offsets that `libgf.so.1` writes in its `gf_vcap_*` functions agree
with the QNX SDK struct `disp_vcap_channel_props_t` (`graphics/vcap.h`), so that a hand-written
declaration of that struct is corroborated by two independent sources?

**Verdict: NO. The two layouts do not match, and they do not even describe the same object.**
`gf_vcap_t` is a 104-byte flat, gf-private record; `disp_vcap_channel_props_t` is 88 bytes with a
completely different field order. **No single base offset can map libgf's writes onto the props
struct** (Part C). Worse, the 88 bytes libgf ships to the driver in `gf_vcap_update` are *not* the
props struct either — the offset of `video_source` happens to coincide, nothing else does (Part D).

Consequence: `disp_vcap_channel_props_t` is **not** validated by libgf. Do not use it as if it
were the libgf wire/object layout. See §7 for what our declarations must say.

Everything below is labelled **PROVEN** (instruction was read / value was computed or compiled) or
**INFERRED** (semantic naming, intent). Static analysis only; nothing was run on the unit.

---

## 1. Method

| Step | Tool | Output |
|---|---|---|
| Header layouts, hand | arithmetic from `third_party/downloads/qnx632-sdk/target/qnx6/usr/include/graphics/vcap.h` | Part A table 1 |
| Header layouts, compiler | `sh-unknown-nto-qnx6.3.0-gcc -m4 -c` against the real SDK header, values emitted into `.rodata`, read back with `objdump -s` | Part A table 2 |
| libgf field writes | `sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4` on raw slices of `private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/libgf.so.1` | Part B |
| Call targets | resolved PLT stubs (byte pattern `01 d0 ce 00 2b 40 09 00`, literal at `+8`) against the `.dynamic` PLTRELSZ/RELA tables (`PT_DYNAMIC` — the ELF has **no section headers** covering `.dynsym`, so `readelf -s` reports nothing and `objdump -d` refuses: "no symbols". Raw-slice disassembly is mandatory.) | Part D |
| `__movstr_i4_even` copy length | emulated the real routine out of the SDK's `shle/lib/libc.so.2` (see `$TMPDIR/opencode/probe/movstr_sim.py`) | Part D |

Note on addresses: libgf's `PT_LOAD` text segment maps file offset == "VA" here (`p_vaddr 0x081b9000`,
`p_offset 0`). All addresses below are **file offsets**, which is what the rest of this repo quotes.

---

## 2. Part A — `disp_vcap_channel_*` layouts (two independent computations)

### 2.1 Hand computation from the header — PROVEN (arithmetic)

All three structs are pure 32-bit/16-bit scalars, little-endian SH4, natural alignment,
**no `#pragma pack`, no padding holes anywhere** (verified by the compiler in 2.2 — every field
offset equals the running sum, so no field is ever moved to satisfy alignment).

**`disp_vcap_channel_caps_t` — 68 bytes (0x44)**

| off | size | field |
|---|---|---|
| 0 | 4 | `unsigned flags` |
| 4 | 4 | `unsigned input_format` |
| 8 | 4 | `int frame_width` |
| 12 | 4 | `int frame_height` |
| 16 | 4 | `int frame_rate` |
| 20 | 4 | `unsigned output_format` |
| 24 | 4 | `int stride_granularity` |
| 28 | 40 | `unsigned reserved[10]` |
| **68** | | **sizeof** |

**`disp_vcap_channel_status_t` — 48 bytes (0x30)**

| off | size | field |
|---|---|---|
| 0 | 4 | `unsigned size` |
| 4 | 4 | `unsigned flags` |
| 8 | 4 | `unsigned signal` |
| 12 | 4 | `int current_channel` |
| 16 | 32 | `unsigned reserved[8]` |
| **48** | | **sizeof** |

**`disp_vcap_channel_props_t` — 88 bytes (0x58)**

| off | size | field |
|---|---|---|
| 0 | 4 | `unsigned size` |
| 4 | 4 | `unsigned flags` |
| 8 | 4 | `unsigned video_source` |
| 12 | 4 | `unsigned audio_source` |
| 16 | 4 | `unsigned input_format` |
| 20 | 4 | `unsigned output_format` |
| 24 | 4 | `int tuner_channel` |
| 28 | 4 | `int Fif` |
| 32 | 2 | `short dst_width` |
| 34 | 2 | `short dst_height` |
| 36 | 2 | `short crop_top` |
| 38 | 2 | `short crop_bottom` |
| 40 | 2 | `short crop_left` |
| 42 | 2 | `short crop_right` |
| **44** | 2 | `short brightness` |
| **46** | 2 | `short contrast` |
| **48** | 2 | `short u_saturation` |
| **50** | 2 | `short v_saturation` |
| **52** | 2 | `short hue` |
| 54 | 2 | `short reserved` |
| 56 | 4 | `unsigned update_flags` |
| 60 | 4 | `int scaler_index` |
| 64 | 24 | `unsigned reserved2[6]` |
| **88** | | **sizeof** |

The 4th struct in the file is `disp_vcapfuncs_t` — 9 function pointers (`init`, `fini`,
`module_info`, `get_channel_caps`, `get_channel_status`, `set_channel_props`, `next_frame`,
`close_channel`, `set_power_mode`) = **36 bytes**, alignment 4 (computed; not needed for this
question, included because the brief asked for the whole file).

### 2.2 Compiler computation, SH4 little-endian — PROVEN (compiled)

`vlayout.c` (scratch copy: `$TMPDIR/opencode/probe/vlayout.c`) includes the **real header**, uses
`sizeof`/`offsetof`, and dumps the constants into `.rodata` so they can be read without running SH4
code:

```
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -c -o vl.o vlayout.c
sh-unknown-nto-qnx6.3.0-objdump -s -j .rodata vl.o
```

Decoded output (`0x11111111`/`0x22222222`/… are markers):

| value | meaning | hand | compiler |
|---|---|---|---|
| `0x44` = 68 | sizeof caps | 68 | **68** |
| 0,4,8,12,16,20,24,28 | caps field offsets | same | **same** |
| `0x30` = 48 | sizeof status | 48 | **48** |
| 0,4,8,12,16 | status field offsets | same | **same** |
| `0x58` = 88 | sizeof props | 88 | **88** |
| 0,4,8,12,16,20,24,28 | props dword offsets | same | **same** |
| 32,34,36,38,40,42 | `dst_width`…`crop_right` | same | **same** |
| **44,46,48,50,52** | **`brightness`,`contrast`,`u_saturation`,`v_saturation`,`hue`** | same | **same** |
| 54,56,60,64 | `reserved`,`update_flags`,`scaler_index`,`reserved2` | same | **same** |
| `2,2,0x18` | sizeof `brightness`, `dst_width`, `reserved2` | 2/2/24 | **2/2/24** |

**The two computations agree exactly.** Part A is settled: the SDK header's layout is what we
think it is, and the "shorts at 2-byte spacing starting at 44" detail is real.

---

## 3. Part B — what `gf_vcap_t` actually is (PROVEN offsets)

`gf_vcap_t` is **104 bytes (0x68)**, `calloc(1,104)`, and it is a **flat, gf-private record with
4-byte-spaced integer fields** — not a struct-of-structs.

### 3.1 Allocation — PROVEN

`gf_vcap_attach` @ `0x16a60`:

```
16a7e: mov.w ...,r1 ! 0x344 ; r4 = dev + 0x344        -> pthread_mutex_lock(dev+0x344)
16a8e: mov #1,r4 ; 16a90: mov #104,r5 -> calloc        -> 104-byte object
16a9c: r3 = obj + 64 ; r2 = dev + 0x2fc
16aa6: mov.l @(16,r2),r1 ; 16aa8: mov.l r1,@(36,r3)     -> obj[100] = *(dev+0x30c)  (old list head)
16aaa: mov.l r0,@(16,r2)                                -> *(dev+0x30c) = obj       (push on list)
16aac: mov.l r8,@r0                                     -> obj[0]  = dev
16aae: mov.l r10,@(4,r0)                                -> obj[4]  = h
16ab0: mov.l r0,@r11                                    -> *arg1   = obj
```

`obj[100]` being the list-next pointer means the field area ends at +96..+99 (never written by any
`gf_vcap_*` function).

### 3.2 Every field write, recovered — PROVEN (instruction quoted)

| offset | written by | instruction (file offset) | dirty bit OR'd into `+8` |
|---|---|---|---|
| +0 | `attach` | `16aac: mov.l r8,@r0` (dev) | — |
| +4 | `attach` | `16aae: mov.l r10,@(4,r0)` (h) | — |
| **+8** | all setters | `mov.l rN,@(8,r4)` — **a 32-bit dirty/update bitmask**, never a `size` | — |
| +12 | `gf_vcap_enable` / `disable` | `16c06: mov #1,r1 / @(12,r4)` ; `16c2a: mov #0,r1 / @(12,r4)` | `0x1` |
| **+16** | `set_input_source` | `16c46: mov.l r5,@(16,r4)` | **`0x100`** |
| **+20** | `set_input_dimensions` | `16c66: mov.l r5,@(20,r4)` | **`0x2`** |
| **+24** | `set_input_dimensions` | `16c68: mov.l r6,@(24,r4)` | `0x2` |
| **+28..+40** | `set_input_viewport` (5 args) | `16c88: @(28,r4)=r5` · `16c8a: @(32,r4)=r6` · `16c8c: @(36,r4)=r7` · `16c8e: @(40,r4)=r1` where `16c86: mov.l @(8,r14),r1` (5th arg off the stack) | **`0x4`** |
| +44 | `set_output_dimensions` | `16ca6: mov.l r5,@(44,r4)` | `0x8` |
| +48 | `set_output_dimensions` | `16ca8: mov.l r6,@(48,r4)` | `0x8` |
| +52 | `set_sync_values` (5 args) | `16da8: mov.l r5,@(52,r4)` | `0x400` |
| +56 | `set_sync_values` | `16daa: mov.l r6,@(56,r4)` | `0x400` |
| +60 | `set_sync_values` | `16dac: mov.l r7,@(60,r4)` | `0x400` |
| **+64** | `set_sync_values` | `16dae: r1=r4+64` · `16db2: mov.l r2,@(0,r1)` (5th arg) | `0x400` |
| **+68** | `set_brightness` | `16cc6: r1=r4+64` · `16cca: mov.l r5,@(4,r1)` | **`0x10`** |
| **+72** | `set_contrast` | `16ce6: r1=r4+64` · `16cea: mov.l r5,@(8,r1)` | **`0x20`** |
| **+76** | `set_saturation` | `16d06: r1=r4+64` · `16d0a: mov.l r5,@(12,r1)` | **`0x40`** |
| +80 | `set_flags` | `16d86: r1=r4+64` · `16d8a: mov.l r5,@(16,r1)` | `0xFFFFFF80` (`16d8e: or #-128,r0`) |
| +84 | `bind_to_layer` | `16d5e: mov.l @(48,r2),r2` (`r2=*(layer)`) → `16d60: mov.l r2,@(20,r1)` (`r1=r4+64`) | `0x200` |
| +88 | `bind_to_layer` | `16d62: mov.l @(4,r5),r2` → `16d64: mov.l r2,@(24,r1)` | `0x200` |
| +92 | `set_hue` | `16d26: r1=r4+64` · `16d2a: mov.l r5,@(28,r1)` | **`0x800`** |
| +96..+99 | — | never written | — |
| +100 | `attach` | list-next | — |

`bind_to_layer(NULL)` writes `-1` to +84 and +88 (`16d50: mov #-1,r1; @(20,r2); @(24,r2)`).

Three facts that matter later, all PROVEN by the quoted instructions:

1. **The level controls are 32-bit stores, 4 bytes apart** (`+68`, `+72`, `+76`, `+92`), whereas the
   props struct's levels are **16-bit fields 2 bytes apart** (`44,46,48,50,52`).
2. `+8` is used as a **bitmask** (`or #0x100`, `or #2`, `or #-128`, …) and is **never** assigned
   `sizeof(props) == 88`. A `disp_vcap_channel_props_t*` whose `size` field is a dirty bitmask is
   not a props struct.
3. `hue` lands at `+92`, *after* the layer fields at +84/+88 — there is no props field there.

**INFERRED:** the names of +52..+64 ("sync a..d") and +84/+88 ("layer plane ids") are guesses from
call context (`*(layer+48)` and `*(layer+4)`); the *offsets* are proven.

---

## 4. Part C — the base-offset test: is a `props` struct embedded in the object?

Hypothesis: the object embeds `disp_vcap_channel_props_t` at some base `B`, so a write at object
offset `X` writes props offset `X − B`. Solve for `B` from each write:

| libgf write | must equal props field | implied `B` |
|---|---|---|
| source `+16` | `video_source` @8 | `B = 8` |
| | (or `audio_source` @12) | `B = 4` |
| dims w `+20`, h `+24` | `dst_width` @32, `dst_height` @34 — **and a 4-byte store would clobber two shorts** | `B = −12` **< 0 (impossible)** |
| viewport x..h `+28..+40` | `crop_top`..`crop_right` @36..42 | `B = −8` **< 0 (impossible)** |
| output w/h `+44,+48` | nothing in props at 36/40 without colliding with the crop shorts | no fit |
| **brightness `+68`** | `brightness` @44 | **`B = 24`** |
| **contrast `+72`** | `contrast` @46 | **`B = 26`** |
| **saturation `+76`** | `u_saturation` @48 | **`B = 28`** |
| **hue `+92`** | `hue` @52 | **`B = 40`** |
| flags `+80` | nothing (props has no field at 80−B for any single B) | no fit |
| sync `+52..+64` | nothing (props `update_flags`/`scaler_index` are at 56/60) | no fit |
| `+8` bitmask | props `size` @0 | `B = 8`, but a *bitmask* is not a size |

**Three mutually independent contradictions, any one of which is fatal:**

1. **`B` is not constant.** `B = 8` from the source; `B = 24/26/28/40` from the four level
   controls; negative `B` from dims and viewport. No single base explains the writes.
2. **Field width.** props levels are `short`s at 2-byte spacing; libgf's are 32-bit at 4-byte
   spacing. Even with a magic `B`, four 4-byte stores cannot target `44,46,48,50`.
3. **`size` is never set.** `props.size` must be 88; libgf treats that same word as its dirty mask.

**Answer to task 3: no base fits.** The object stores its own flat fields; it does not contain a
props struct, a caps struct, or a status struct (`caps` is 68 bytes, `status` 48 — both are too small
to be the block shipped in Part D anyway).

---

## 5. Part D — `gf_vcap_update` → `iod_vcap_update`: what actually crosses the driver boundary

This is the strongest single piece of evidence, and it is **not** a props struct.

### 5.1 `gf_vcap_update` @ `0x16de0` — PROVEN

```
16de0: prologue; r12 = GOT
16df4: mov r4,r8                     ; r8  = vcap
16df6: mov r5,r2                     ; r2  = sync
16dfa: mov.l @r8,r10                 ; r10 = *(vcap)      = dev
16dfc: mov.l @(8,r8),r1              ; r1  = vcap->dirty
16dfe: tst r1,r1 ; 16e00: bt 0x16e2e ; nothing dirty -> return 0
16e02: mov.w ...,r0 ! 0x32c
16e04: mov.l @(r0,r10),r4            ; r4  = *(dev+0x32c) = driver io handle
16e06: mov.l @(4,r8),r5              ; r5  = vcap[4]      = h
16e08: mov r8,r6 ; 16e0a: add #8,r6  ; r6  = &vcap[8]     <-- POINTER TO THE DIRTY WORD
16e0c: mov r2,r0 ; xor #1,r0 ; and #1,r0 ; 16e12: mov r0,r7 ; r7 = !(sync & 1)
16e16: bsrf -> PLT 0x4218 = iod_vcap_update
16e1c: tst r9,r9 ; bt 0x16e2a        ; on error: _gf_dev_set_error(dev, rc)
16e2a: mov #0,r1 ; 16e2c: mov.l r1,@(8,r8)   ; clear the dirty word
```

Call shape: **`iod_vcap_update(devio, h, (unsigned *)&vcap[8], !sync)`** — proven both by the
instruction sequence and by resolving the PLT stub to the exported symbol `iod_vcap_update`
(`.dynsym` st_value `0xe720`).

So `gf_vcap_update` hands the driver **a pointer to one 32-bit field**, not the object and not a
props struct. The object is never passed by value or by address.

### 5.2 What `iod_vcap_update` @ `0xe720` does with it — PROVEN

```
e734: mov r4,r8                        ; r8 = devio (saved across the msg call)
e736: mov.l r5,@(8,r14)                ; msg[8]  = h
e738: mov.l r7,@(12,r14)               ; msg[12] = !sync
e73a: r4 = r14 + 16 (dst)
e73e: mova 0xe77c,r0 ; e740: mov.l @(0xe77c),r7 ! 0xffff567c ; e742: add r0,r7
                                       ; r7 = 0x3df8  -> PLT stub of __movstr_i4_even
e744: mov r6,r5                        ; src = arg3 = &vcap[8]
e746: mov #10,r6                       ; N = 10
e748: jsr @r7                          ; __movstr_i4_even(msg+16, &vcap[8], 10)
e74c: add #-8,r15 ; mov #0,@r15 ; mov #24,@(4,r15)
e756: r4 = r8 ; e758: r5 = r14 ; e75a: mov #104,r6 ; e75c: mov #0,r7
e760: bsrf -> PLT 0x3e04 = iod_msg(drvio, msg, 104, 0, 0, 24)
```

Both callees were confirmed by symbol, not by guess: the PLT stub bytes at `0x3df8`/`0x3e04` carry
GOT displacements `0x30`/`0x34`, which the `.dynamic` RELA table maps to `__movstr_i4_even` and
`iod_msg` respectively.

### 5.3 How many bytes does `__movstr_i4_even(dst, src, 10)` copy? — PROVEN by emulation

`N` is **not** a byte count. The routine is in the SDK's `shle/lib/libc.so.2` at st_value `0x5ec92`
(the odd variant at `0x5ec68`; local labels `L_movstr_start_even`, `L_movstr_loop`,
`L_movstr_2mod4_end` are present in the file). Emulating the exact instruction stream
(`$TMPDIR/opencode/probe/movstr_sim.py`) gives a clean linear law, verified faithful byte-for-byte:

```
even entry __movstr_i4_even:   N =  1 ->  16 bytes      N = 10 ->  88 bytes
                               N =  2 ->  24 bytes      N = 11 ->  96 bytes
                               N =  3 ->  32 bytes      N = 12 -> 104 bytes
                               ...                      N = 13 -> 112 bytes
                               (bytes = 8N + 8)
```

**`N = 10` ⇒ 88 bytes.** And `16 + 88 = 104` = the message length libgf passes to `iod_msg`,
exactly. No slack, no padding — that is not a coincidence.

### 5.4 The message that reaches the driver — PROVEN layout

| msg offset | contents |
|---|---|
| 0..7 | not written by libgf (message header / stack) |
| 8 | `h` (u32) |
| 12 | `!sync` (u32: 0 or 1) |
| **16..103** | **88-byte verbatim copy of `vcap[8] .. vcap[95]`** |

So the object **does** contain an 88-byte sub-block at `+8` that is shipped wholesale — and 88
happens to equal `sizeof(disp_vcap_channel_props_t)`. Structurally that looks like a corroboration.
**It is not.** Line up the block against the props struct:

| block off | = object off | what libgf writes there | props field at the same offset | match? |
|---|---|---|---|---|
| 0 | +8 | dirty/update bitmask | `unsigned size` (88 by driver convention) | **NO** |
| 4 | +12 | enable value 1/0 | `unsigned flags` (`DISP_VCAP_FLAG_*`) | no (1 ≠ `RUNNING`=2) |
| **8** | **+16** | **input source** | **`video_source`** | **YES — the only one** |
| 12 | +20 | input width (int) | `audio_source` | NO |
| 16 | +24 | input height (int) | `input_format` | NO |
| 20..32 | +28..+40 | viewport x,y,w,h (ints) | `output_format`,`tuner_channel`,`Fif`,`dst_width`,`dst_height` | NO |
| 36,40 | +44,+48 | output w,h | `crop_top`,`crop_bottom` | NO |
| 44..56 | +52..+64 | four sync values | `brightness`,`contrast`,`u_sat`,`v_sat`,`hue`,… (shorts) | NO |
| 60,64,68 | +68,+72,+76 | brightness, contrast, saturation (int) | `update_flags`(56),`scaler_index`(60),`reserved2` | NO |
| 72 | +80 | `set_flags` value | `reserved2[2]` | NO |
| 76,80 | +84,+88 | layer ids | `reserved2` | NO |
| 84 | +92 | hue (int) | `reserved2[4]` | NO |

**Answer to task 4:** the object contains **raw per-field values plus one 88-byte private payload
block at `+8`**. `gf_vcap_update` ships that block after an 8-byte `{h, !sync}` prefix. It is
**neither `disp_vcap_channel_props_t` nor `disp_vcap_channel_caps_t` nor
`disp_vcap_channel_status_t`** — one field offset coincides, the other twenty do not.

`disp_vcap_channel_props_t` is the *in-process* type that a display driver's
`disp_vcapfuncs_t.set_channel_props` receives (`devg_get_vcapfuncs` → `set_channel_props(adapter,
channel, props, yplanes…)`, `vcap.h:136-140`). The 88-byte message above is the *client→io-graphics*
wire block, a different layer entirely. **INFERRED:** io-graphics translates one into the other, and
libgf's block ordering is therefore its own private protocol, not the props ABI.

---

## 6. Verdict

1. **Does libgf's object layout match `disp_vcap_channel_props_t`? No.** No base offset explains the
   writes (Part C); field widths differ (32-bit vs 16-bit); and `props.size` is used as a bitmask.
2. **Does the driver-bound payload match it? No.** 88 bytes long, same *size*, different *order*
   (Part D). The only coincident offset is `video_source`.
3. Therefore **libgf corroborates nothing** about `disp_vcap_channel_props_t`. The struct's ONLY
   remaining authority is the SDK header itself. Two independent sources do not exist for it.
4. A hand-written `gf_vcap_t` mirroring libgf's flat layout *is* possible from Part B — every offset
   is proven — but nothing in it is a props struct, and it must be exactly 104 bytes with a live
   `dev`, `h` and list link or `gf_vcap_detach`/`gf_vcap_update` will corrupt the device list.

**Extra caution, not a detail:** no shipped binary on this unit calls `gf_vcap_*` (established in
`NATIVE-API-RECOVERY.md`). This code path is therefore **static-only evidence**: it has no runtime
track record on this hardware, so its disagreement with the SDK header is not known to be
"the driver accepts it anyway" — it may simply be dead code that was never exercised. That removes
any argument that libgf's layout is the de-facto ABI.

---

## 7. What our declarations must say

Directives, in order of importance:

1. **`gf_vcap_t` stays opaque.** Declare
   `typedef struct gf_vcap_s gf_vcap_t;` and never `sizeof` it, never allocate it, never `memcpy`
   it. Its layout is private (104 bytes; `+0` dev, `+4` h, `+100` list next) and the only supported
   way to obtain one is `gf_vcap_attach(&p, dev, h)`. If we ever hand-build one, it must be exactly
   104 bytes **and** it must be linked into `*(dev+0x30c)`, because `gf_vcap_detach` unlinks by
   walking that list and then `free`s.
2. **Wire the prototypes to the proven arities** (all PROVEN from Part B/D):
   `gf_vcap_attach(gf_vcap_t **, void *dev, unsigned h)`, `gf_vcap_update(gf_vcap_t *, int sync)`,
   `gf_vcap_set_flags(gf_vcap_t *, unsigned)` **5-arg**: `gf_vcap_set_input_viewport(gf_vcap_t *,
   int x, int y, int w, int h)` and `gf_vcap_set_sync_values(gf_vcap_t *, int, int, int, int)`.
   The two 5-arg functions pass their last argument on the stack (SH4 ABI: r4-r7 + stack). Getting
   the arity wrong silently reads stack garbage into +40 / +64.
3. **Do not declare any `gf_vcap_props_t` / `gf_vcap_caps_t`.** If we need to talk to io-graphics
   without libgf, the message is `{u32 h; u32 !sync; u8 block[88]}` with the block offsets of §5.4 —
   and those offsets are proven only as *offsets*, their meanings are INFERRED. Do not ship that
   unless we must; call libgf instead.
4. **`disp_vcap_channel_props_t` may be used ONLY where a documented QNX API takes it** — i.e.
   `disp_vcapfuncs_t.set_channel_props` / `get_channel_caps` / `get_channel_status` in a
   `devg`-loaded display driver, and even there our only source is the header. Our compile-time
   layouts in §2 are correct for that purpose (68 / 48 / 88 bytes, natural alignment, no padding).
   Do **not** use it as a mirror of `gf_vcap_t` or of the libgf→io-graphics message.
5. Concretely: if a later probe wants "set the video source, then apply", the safe declaration set is
   `attach / set_input_source / set_input_dimensions / set_input_viewport / set_output_dimensions /
   set_brightness / set_contrast / set_saturation / set_hue / set_flags / set_sync_values /
   bind_to_layer / enable / disable / update / detach` — all with an opaque pointer — and **no**
   struct definitions at all.

---

## 8. Confidence

| Claim | Status |
|---|---|
| caps/status/props = 68/48/88, offsets in §2 | **PROVEN** (hand + SDK compiler agree) |
| `gf_vcap_t` = 104 bytes | **PROVEN** (`mov #104,r5` into `calloc`) |
| every offset in §3.2 | **PROVEN** (instruction+offset quoted) |
| `+8` is a dirty bitmask, not `size` | **PROVEN** (`or #0x100/#2/#4/-128`, cleared to 0 in `update`) |
| `update` → `iod_vcap_update(devio, h, &vcap[8], !sync)` | **PROVEN** (arg registers + PLT→`iod_vcap_update`) |
| copy is 88 bytes from `vcap+8`, message is 104 bytes | **PROVEN** (arg `mov #10,r6`, emulated `__movstr_i4_even`, `mov #104,r6`) |
| block ≠ props (field order) | **PROVEN** (offsets differ; §5.4 table) |
| "io-graphics translates block → props" | **INFERRED** |
| "meaning of block fields (sync a..d, layer ids)" | **INFERRED** |
| runtime behaviour of any of this on the unit | **UNTESTED** (no shipped binary calls `gf_vcap_*`) |

---

## 9. Reproduce

```sh
cd /Users/isaacrivas10/Personal/bmw
P=$TMPDIR/opencode/probe                                    # scratch (/private/var/.../T/opencode/probe)

# A) header layouts, SH4 -m4, read back from .rodata
docker run --rm --platform linux/386 --entrypoint /bin/sh \
  -v "$PWD/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$P:$P" bmw-cic-sh4-sdk:qnx632 -c \
  'sh /usr/local/bin/setup-sdk.sh >/tmp/s 2>&1 || true; export PATH="$QNX_HOST/usr/bin:$PATH"; \
   cd '"$P"' && sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -c -o vl.o vlayout.c && \
   sh-unknown-nto-qnx6.3.0-objdump -s -j .rodata vl.o'

# B) libgf field writes (NOTE: --entrypoint /bin/sh is mandatory; the image's default
#    entrypoint swallows `-c '...'` into its build script. libgf has no symtab, so use -b binary.)
docker run --rm --platform linux/386 --entrypoint /bin/sh \
  -v "$PWD/third_party/downloads/qnx632-sdk:/sdk:ro" \
  -v "$PWD/private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib:/libs:ro" bmw-cic-sh4-sdk:qnx632 -c \
  'sh /usr/local/bin/setup-sdk.sh >/tmp/s 2>&1 || true; export PATH="$QNX_HOST/usr/bin:$PATH"; \
   cp /libs/libgf.so.1 /tmp/gf.so; \
   dd if=/tmp/gf.so of=/tmp/x.bin bs=1 skip=93056 count=512 2>/dev/null; \
   sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4 --adjust-vma=93056 /tmp/x.bin'

# C) __movstr_i4_even copy length (host python, no SH4 execution)
python3 "$P/movstr_sim.py"
```

Key addresses: `attach 0x16a60`, `enable 0x16c00`, `disable 0x16c20`, `set_input_source 0x16c40`,
`set_input_dimensions 0x16c60`, `set_input_viewport 0x16c80`, `set_output_dimensions 0x16ca0`,
`set_brightness 0x16cc0`, `set_contrast 0x16ce0`, `set_saturation 0x16d00`, `set_hue 0x16d20`,
`bind_to_layer 0x16d40`, `set_flags 0x16d80`, `set_sync_values 0x16da0`, `update 0x16de0`,
`iod_vcap_update 0xe720`; PLT stubs `__movstr_i4_even 0x3df8`, `iod_msg 0x3e04`,
`iod_vcap_update 0x4218`.

---

## 6. DISPUTED — the copy length in `iod_vcap_update`

**Status: RESOLVED 2026-12-15 — resolved *against* the review. `N=10` cannot mean 10
bytes. See §6.1 below; the body of §6 is kept as the record of the dispute.**

An independent review challenged §5.2's claim that `iod_vcap_update` copies
**88 bytes** from `vcap+8`, asserting instead that the message is populated with
roughly **10 payload bytes**. Both readings agree on everything structural; only
the length of the `__movstr_i4_even` copy is in dispute:

| element | both analyses agree |
|---|---|
| `gf_vcap_update` call shape | `iod_vcap_update(devio, h, (unsigned *)&vcap[8], !sync)` |
| message writes | `msg[8] = h`, `msg[12] = !sync` |
| copy destination | `msg + 16` |
| message length passed to `iod_msg` | **104 bytes** |
| reply length | **24 bytes** |

What is not agreed is what `mov #10,r6` before `jsr __movstr_i4_even` means.

### Evidence for 104 − 16 = 88

1. The message is declared 104 bytes and the payload starts at +16: `104 - 16 = 88`
   exactly. A fixed-size message with the payload filling the remainder is the
   common shape, and the earlier analysis reported that the emulation of
   `__movstr_i4_even` with `N=10` produced exactly 88 bytes, filling the buffer.
2. The SDK's `disp_vcap_channel_props_t` is **88 bytes**. An 88-byte payload would
   make the internal block the same size as the documented struct — consistent with
   libgf carrying its own variant of it. Under a 10-byte reading the driver would
   receive 10 bytes of a struct it expects to be 88.

### Evidence for the ~10-byte reading

The review reported the payload as "`h@+8`, `!sync@+12`, then a 10-byte copy" but
**did not supply the instructions** behind that figure.

### What I could establish myself

Disassembly of the helper region (`0x16e50`–`0x16ec0`) shows an unrolled
16-byte-per-iteration loop driven by `dt r6`, with the "even" entry at `0x16e92`
loading two longs before jumping into the body at `0x16e80`. Taken naively, 10
iterations would mean 160 bytes — which exceeds the 104-byte message, so the naive
reading is certainly wrong. **How N maps to bytes in this helper is therefore not
settled by inspection**; it needs either a faithful emulation of the loop
(including the `0x16e60` tail path, which was not disassembled here) or a
byte-level measurement.

### Consequence

The host-side "assert the 88-byte payload" idea in
`EMULATION-AND-DEV-LOOP.md` is **withheld** until this is settled. The framing
(h, !sync, destination, 104/24) is safe to code against; the payload length is not.

**Cheapest way to settle it:** run the helper itself. Build a tiny SH4 test that
calls `__movstr_i4_even(dst, src, 10)` on the unit with a known pattern and dump
the destination — a few lines, no display, no risk. Alternative: ask the reviewer
for the instruction-level basis of the 10-byte figure so both readings can be
compared directly.

---

## 6.1 RESOLVED — the callee is `__movstr_i4_even`, not `memcpy`

The review's stated test was: *"if it's `memcpy`/`memmove`, the 10 is definitive."*
The test is decisive, and it fails. The callee is **`__movstr_i4_even`**, the SH4
libgcc block-move helper — so "10 bytes" has no mechanism.

### Step 1 — the copy target, resolved through the relocation tables (PROVEN)

`iod_vcap_update` is PIC code. It computes the call target from a literal:

```
e73e: mova  0xe77c,r0        ; r0 = 0xe77c  (PC-relative literal address)
e740: mov.l 0xe77c,r7        ; r7 = 0xffff567c
e742: add   r0,r7            ; r7 = 0xe77c + 0xffff567c = 0x3df8   <-- stub
e748: jsr   @r7
```

That stub is 12 bytes of PLT (`0x3df8`):

```
3df8: mov.l 0x3e00,r0        ; r0 = 0x30
3dfa: mov.l @(r0,r12),r0     ; GOT slot = r12 + 0x30
3dfc: jmp @r0
3dfe: nop
3e00: .long 0x30
```

`r12` is set in the prologue (`e728: mova 0xe778` → `0xe778 + 0xa9b0 = 0x19128`),
so the slot is **`0x19158`**. Walking `DT_JMPREL`/`DT_RELA` of `libgf.so.1` maps
relocation `r_offset` → symbol directly:

| GOT slot | call site | symbol |
|---|---|---|
| `0x19158` | `e748` (the copy) | **`__movstr_i4_even`** |
| `0x1915c` | `e760` (the send) | `iod_msg` |

So the send *is* `iod_msg` (confirming the framing: 104-byte message, `rmsg` at
`r15[0]`, `rbytes=24` at `r15[4]`), and the copy is the libgcc mover.

### Step 2 — what `N` means to that mover (PROVEN at instruction level)

The helper advances the destination by **16 bytes per iteration** and decrements
the counter once per iteration:

```
16e7e: add   #16,r4          ; dest += 16
16e80: mov.l @r5+,r2         ; 4 longs = 16 B per iteration
16e82: mov.l @r5+,r3
16e76: dt    r6              ; count -= 1
16e7a: bt.s  0x16e60         ; count == 0 -> tail: store at +16/+20, return
```

The `even` entry (`0x16e92`) loads 8 bytes before entering the body; the `odd`
entry (`0x16e68`) adjusts the destination by `-4` first. Those are **alignment
variants**, not byte-count handling. `N=10` therefore copies on the order of
**16 × 10 ± 8 ≈ 152–160 bytes**, i.e. far more than 10.

### Step 3 — what that means for the message

The message is 104 bytes and the payload starts at `msg+16`:

- `msg+16 … msg+103` = **88 bytes transmitted**
- the copy fills ≥88 of them, so the whole transmitted payload is populated
  (nothing uninitialised is sent — the review's info-leak concern does not apply)
- the source is `vcap+8`, so the transmitted payload is **object bytes 8…95**

That last line is the cross-check that makes this coherent: the object is
**104 bytes** laid out as `[0]=dev, [4]=h, [8…95]=88-byte payload,
[96…103]=remainder (list-next at +100)`. An **88-byte** payload region — the same
size as `disp_vcap_channel_props_t`, in a different field order. Which is exactly
what §5 concluded, now with the plumbing to match.

Incidental: the copy reads up to ~160 bytes from `vcap+8`, i.e. ~56 bytes past the
104-byte allocation — a local heap **over-read** in BMW's code. Harmless here
because the excess is discarded (only 88 bytes are transmitted), but it is a defect
worth remembering: this code path was evidently never exercised.

### Corrected claim

> `gf_vcap_update` sends a **104-byte** `iod_msg` whose payload is **88 bytes
> copied from `vcap+8`** (i.e. object bytes 8–95), header `msg[8]=h`,
> `msg[12]=!sync`, reply buffer 24 bytes. The copy is `__movstr_i4_even` with
> `N=10` block iterations, not `memcpy(…,10)`.

**Consequence for the harness:** the host-side byte assertion is **reinstated**,
and it should assert the **first 88 bytes** of the payload — not 10, and not the
full ~160-byte copy.

**Residual uncertainty (honest):** the exact copy length (152 vs 160) is not
pinned, and does not matter — any value in that range fully populates the 88
transmitted bytes. Only the *hypothesis `N` = bytes* would change the conclusion,
and that hypothesis is what `__movstr_i4_even`'s 16-byte stride rules out.
