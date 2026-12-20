# libgf.so.1 — `gf_vcap_*` / `gf_layer_*` recovered prototypes

Recovered by static disassembly of
`private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/libgf.so.1` (read-only).
Target: QNX 6.3.2 / Renesas SH7785 (SH-4, **little-endian**).
Toolchain: `bmw-cic-sh4-sdk:qnx632` (`sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4`).
Symbols from `probes/elf_exports.py` (PT_DYNAMIC walk; the file has no section headers).

Date of analysis: 2026-12-15. Nothing was executed on hardware. **All of this is static
evidence — none of it has been validated on the car.** This is an API map for
hand-written declarations in our own SH-4 process, nothing more.

**Contents** (this file has two subjects: `libgf.so.1`, then the layermanager client)

| section | line | covers |
|---|---|---|
| §0 | 31 | method, ABI rules, confidence legend |
| §1 | 60 | `gf_vcap_*` family (104-byte object) |
| §2 | 97 | `gf_layer_*` family (144-byte object) |
| §3 | 135 | display layer order |
| §4 | 147 | object layouts (field offsets PROVEN, names INFERRED) |
| §5 | 250 | hazards for hand-written declarations |
| §6 | 309 | proven vs inferred |
| Blacklist | 336 | bodies of the four blacklisted calls |
| Live declarations | 717 | our 24 live declarations, 0 mismatches |
| Call-site defects | 847 | two type defects in code that already ran |
| `lmgrSetOpacity` | 898 | **the layermanager client's opacity call (recovered 2026-12-16)** |

---

## 0. Method, ABI notes, and confidence legend

* The first `PT_LOAD` has `vaddr == file offset == 0`, so **symbol address == file offset**.
* SH-4 ABI: args 1–4 in `r4 r5 r6 r7`, args 5+ on the stack starting at `0(SP)`
  (`r14+8` after the standard `mov.l r14,@-r15` + `sts.l pr,@-r15` prologue).
  That `r14+8` load is the **only** way to prove a 5th argument exists, and it is used below.
* Return value in `r0`. A function whose epilogue never writes `r0` returns *garbage*, so it
  is declared `void`; treat its return as undefined.
* All calls are `bsrf r1` through the PLT, or `mova`+`add`+`jsr` (GOT-relative). I resolved
  **every** call site to a real name by parsing `DT_JMPREL`/`DT_RELA` and matching the GOT
  slot (`_GLOBAL_OFFSET_TABLE_ = 0x19128`) — so callee names below are read from the
  dynamic relocation table, not guessed. (Scratch scripts were kept out of the repo.)
* `_gf_dev_set_error(handle, code)` is the universal error reporter; the wrappers call it
  and then still return the driver's code in most cases.

| Tag | Meaning |
|---|---|
| **PROVEN** | the instruction proving it is printed in the evidence column |
| **INFERRED** | extrapolated from a sibling function / from the callee's own body; explicitly marked |

`Destructive` = calling it with a wrong signature can corrupt memory or fault
(it writes through a pointer, or chases a pointer it was handed).

Length columns: `code` = bytes from entry to the final `rts`+`nop`;
`ext` = bytes to the next exported symbol (includes the trailing literal pool, and is
**misleading** for `gf_layer_update_multi` — see §4).

---

## 1. `gf_vcap_*` family

`gf_vcap_t` is **104 bytes** — PROVEN by `calloc(1,104)`:
`16a8e: mov #1,r4 / 16a90: mov #104,r5 / bsrf → calloc`.

| symbol | addr | code/ext | inferred prototype | evidence | conf | destr |
|---|---|---|---|---|---|---|
| `gf_vcap_attach` | 0x16a60 | 132/160 | `int gf_vcap_attach(gf_vcap_t **out, void *dev, unsigned h)` | `mov.l r8,@r0` (obj[0]=arg2) · `mov.l r10,@(4,r0)` (obj[4]=arg3) · `mov.l r0,@r11` (**\*arg1 = obj**) · `mov #1,r4 / mov #104,r5`→`calloc` · `pthread_mutex_lock(dev+0x344)` · `obj[100] = *(dev+0x30c)`; `*(dev+0x30c) = obj` (push on list) | HIGH (3 args) / MEDIUM (arg2,arg3 types) | **Y** |
| `_gf_vcap_detach` | 0x16b00 | 32/64 | `void _gf_vcap_detach(gf_vcap_t *vcap)` | thin wrapper: `r4` forwarded untouched to a single call that resolves to **`free`** (`bsrf → GOT[532] = free`); returns `free`'s value | HIGH | Y |
| `gf_vcap_detach` | 0x16b40 | 160/192 | `void gf_vcap_detach(gf_vcap_t *vcap)` | `mov.l @r8,r9` (dev = vcap[0]) · `lock(dev+0x344)` · `*(dev+0x30c)==vcap` → unlink head, else walk `*(p+100)==vcap` and splice · `call(vcap)` → `_gf_vcap_detach` (= `free`) · `unlock(dev+0x344)`; epilogue sets no `r0` | HIGH | **Y** |
| `gf_vcap_enable` | 0x16c00 | 26/32 | `void gf_vcap_enable(gf_vcap_t *vcap)` | `mov #1,r1 / mov.l r1,@(12,r4)` · `mov.l @(8,r4),r0 / or #1,r0 / mov.l r0,@(8,r4)` | HIGH | N |
| `gf_vcap_disable` | 0x16c20 | 26/32 | `void gf_vcap_disable(gf_vcap_t *vcap)` | `mov #0,r1 / @(12,r4)=r1` · dirty `or #1` | HIGH | N |
| `gf_vcap_set_input_source` | 0x16c40 | 26/32 | `void gf_vcap_set_input_source(gf_vcap_t *vcap, unsigned source)` | `mov.l r5,@(16,r4)` · `ortho or #0x100` on `[8]` | HIGH | N |
| `gf_vcap_set_input_dimensions` | 0x16c60 | 26/32 | `void gf_vcap_set_input_dimensions(gf_vcap_t *vcap, unsigned w, unsigned h)` | `mov.l r5,@(20,r4)` · `mov.l r6,@(24,r4)` · `or #2` | HIGH | N |
| `gf_vcap_set_input_viewport` | 0x16c80 | 32/32 | **`void gf_vcap_set_input_viewport(gf_vcap_t *vcap, int x, int y, int w, int h)`** — **5 args** | `@(28,r4)=r5` · `@(32,r4)=r6` · `@(36,r4)=r7` · **`16c86: mov.l @(8,r14),r1` → `16c8e: mov.l r1,@(40,r4)`** (4th value comes off the stack) · `or #4` | HIGH | N |
| `gf_vcap_set_output_dimensions` | 0x16ca0 | 26/32 | `void gf_vcap_set_output_dimensions(gf_vcap_t *vcap, unsigned w, unsigned h)` | `@(44,r4)=r5` · `@(48,r4)=r6` · `or #8` | HIGH | N |
| `gf_vcap_set_brightness` | 0x16cc0 | 28/32 | `void gf_vcap_set_brightness(gf_vcap_t *vcap, int v)` | `r1=r4+64 / mov.l r5,@(4,r1)` → `[68]` · `or #0x10` | HIGH | N |
| `gf_vcap_set_contrast` | 0x16ce0 | 28/32 | `void gf_vcap_set_contrast(gf_vcap_t *vcap, int v)` | `@(72,r4)` · `or #0x20` | HIGH | N |
| `gf_vcap_set_saturation` | 0x16d00 | 28/32 | `void gf_vcap_set_saturation(gf_vcap_t *vcap, int v)` | `@(76,r4)` · `or #0x40` | HIGH | N |
| `gf_vcap_set_hue` | 0x16d20 | 30/32 | `void gf_vcap_set_hue(gf_vcap_t *vcap, int v)` | `r1=r4+64 / mov.l r5,@(28,r1)` → `[92]` (note: **not** 80) · `or #0x800` | HIGH | N |
| `gf_vcap_bind_to_layer` | 0x16d40 | 56/64 | `void gf_vcap_bind_to_layer(gf_vcap_t *vcap, void *layer)` | **`16d46: mov.l @r5,r2` (loads before the NULL test at 16d48)** · `r2=*(r2+48) → vcap[84]` · `r2=*(r5+4) → vcap[88]` · NULL → `[84]=[88]=-1` · `or #0x200` | HIGH (2 args) | **Y** |
| `gf_vcap_set_flags` | 0x16d80 | 28/32 | `void gf_vcap_set_flags(gf_vcap_t *vcap, unsigned flags)` | `r1=r4+64 / mov.l r5,@(16,r1)` → `[80]` · `or #-128,r0` = **`[8] \|= 0xFFFFFF80`** (bits 7–31) | HIGH | N |
| `gf_vcap_set_sync_values` | 0x16da0 | 38/64 | **`void gf_vcap_set_sync_values(gf_vcap_t *vcap, int a, int b, int c, int d)`** — **5 args** | `@(52,r4)=r5` · `@(56,r4)=r6` · `@(60,r4)=r7` · **`16da6: mov.l @(8,r14),r2 / 16db2: mov.l r2,@(0,r1)`** with `r1=vcap+64` → `[64]` · `or #0x400` | HIGH | N |
| `gf_vcap_update` | 0x16de0 | 98/136 | `int gf_vcap_update(gf_vcap_t *vcap, int sync)` | `mov.l @(8,r8),r1 / tst / bt → return 0` (nothing dirty) · `r4=*(dev+0x32c)` `r5=vcap[4]` `r6=r8+8` (**&vcap[8]**) `r7=!(sync&1)` → **`bsrf → iod_vcap_update`** · error → `_gf_dev_set_error(dev, rc)` · `@(8,r8)=0` (clear dirty) | HIGH | **Y** |

### What `gf_vcap_update` actually does with `&vcap[8]`

`iod_vcap_update(drv, h, &vcap->dirty, !sync)` (`0xe720`, 86 B) was disassembled to confirm
the pointer use: it stores `h` at frame+8, the flag at frame+12, then
`__movstr_i4_even(frame+16, arg3, 10)` — i.e. **it copies exactly 10 bytes from
`&vcap->dirty`** into a 0x60c-byte stack frame and ships it with
`iod_msg(drv, frame, 104, 0, 0, 24)`. The 104 is a second, independent confirmation of
`sizeof(gf_vcap_t) == 104`. Because the copy is 10 bytes from `vcap+8`, passing anything but
a real `gf_vcap_t*` reads 10 bytes past a live field and ships it to the driver process.

---

## 2. `gf_layer_*` family

`gf_layer_t` is **144 bytes** — PROVEN by `f986: mov.w 0xfab6,r5 ! 0x90 / mov #1,r4 / bsrf → calloc`.

| symbol | addr | code/ext | inferred prototype | evidence | conf | destr |
|---|---|---|---|---|---|---|
| `gf_layer_attach` | 0xf960 | 342/384 | `int gf_layer_attach(gf_layer_t **out, void *disp, unsigned index, unsigned flags)` | `calloc(1,0x90)` · `cmp/hs` `index` vs `disp[4]` → **rc 7** (out of range) · `iod_layer_attach(*(*disp+0x32c), disp[48], index, flags)` · `lock(*(disp)+0x344)` · `obj[140]=*(disp+52)` (list next) · `*(disp+52)=obj` (push) · `mov.l r8,@r1` where `r1=*(r14)` = **\*arg1 = obj** · failure → `free(obj)`; returns 0/1/7 | HIGH | **Y** |
| `_gf_layer_detach` | 0xfae0 | 32/64 | `void _gf_layer_detach(gf_layer_t *layer)` | `r4` forwarded to one call → **`free`** (GOT[532]); returns `free`'s value | HIGH | Y |
| `gf_layer_detach` | 0xfb20 | 162/192 | `void gf_layer_detach(gf_layer_t *layer)` | `r9=*layer` `r10=*r9` · `r0=*(layer+136) & 1` → skip the driver call if set · `iod_layer_detach(*(r10+0x32c), r9[48], layer[4])` · `lock(r10+0x344)` · unlink from `r9[52]` via `*(p+140)` · `_gf_layer_detach(layer)` (=free) · `unlock` | HIGH | **Y** |
| `gf_layer_query` | 0xfbe0 | 82/96 | `int gf_layer_query(gf_layer_t *layer, unsigned sel, void *out)` | `add #-4,r15 / mov.l r3,@r15` → **5-arg call** `iod_layer_query(*(*layer+0x32c), (*layer)[48], layer[4], sel, out)`; `iod_layer_query` (`0xece0`) reads its 5th arg `@(...)` and writes 4 bytes through it (`mov.b r0,@r8`) → **arg3 is the out-buffer** | HIGH | **Y** |
| `gf_layer_enable` | 0xfc40 | 26/32 | `void gf_layer_enable(gf_layer_t *layer)` | `@(16,r4)=1` · `@(12,r4) \|= 1` | HIGH | N |
| `gf_layer_disable` | 0xfc60 | 26/32 | `void gf_layer_disable(gf_layer_t *layer)` | `@(16,r4)=0` · `@(12,r4) \|= 1` | HIGH | N |
| `gf_layer_set_surfaces` | 0xfc80 | 126/160 | `void gf_layer_set_surfaces(gf_layer_t *layer, void **surfaces, unsigned count)` | `mov.l @r10,r1` (**surfaces[0]**, before any count check) · `_gf_get_disp_format(*(surfaces[0]+88), 0, &local)` must return 0 else silent abort · `count==0→1`, `count>4→4` · loop `layer[24+4i] = *(surfaces[i]+108)` · `layer[40]=count`, `layer[20]=local`, `\|=4` | HIGH | **Y** |
| `gf_layer_set_src_viewport` | 0xfd20 | 52/64 | **`void gf_layer_set_src_viewport(gf_layer_t *layer, int x0, int y0, int x1, int y1)`** — 5 args | **`fd26: mov.l @(8,r14),r2`** = 5th arg · `cmp/gt r7,r5` + swap (normalises x0<x1, y0<y1) · `@(44,48,52,56)` · `\|=8` | HIGH | N |
| `gf_layer_set_dst_viewport` | 0xfd60 | 56/64 | `void gf_layer_set_dst_viewport(gf_layer_t *layer, int x0, int y0, int x1, int y1)` | same `mov.l @(8,r14)` 5th-arg proof · `@(60)` + `r1=layer+64` → `[64][68][72]` · `\|=0x10` | HIGH | N |
| `gf_layer_set_chroma` | 0xfda0 | 196/224 | `void gf_layer_set_chroma(gf_layer_t *layer, const unsigned char *p)` | 12 × `mov.b @r1+` / `extu.b` / `shll8`… building 4 LE dwords from **p[0..3], p[4..7], p[8..11], p[12..15]** → `layer[92,96,100,104]` · `\|=0x40` | HIGH (2 args) | **Y** (reads 16 B from arg2) |
| `gf_layer_set_blending` | 0xfe80 | 148/160 | `void gf_layer_set_blending(gf_layer_t *layer, const unsigned char *p)` | dword `p[0..3]` → `[76]` · **`p[16]` → `[80]`, `p[17]` → `[84]`** (byte loads, so the buffer is ≥18 B) · dword `p[12..15]` → if ≠0 then `r1+=64; [88]=*(r1+44)` (pointer +108) else `[88]=-1` · `\|=0x20` | HIGH (2 args) | **Y** (reads 18 B + **chases a pointer from p[12..15]**) |
| `gf_layer_set_filter` | 0xff20 | 68/96 | `void gf_layer_set_filter(gf_layer_t *layer, unsigned filter)` | `[124]=1` · `if (filter==1) [128]=1` · `else if (1≤filter≤3) [128]=0` · `\|=0x400` | HIGH | N |
| `gf_layer_set_brightness` | 0xff80 | 28/32 | `void gf_layer_set_brightness(gf_layer_t *layer, int v)` | `r1=layer+64 / mov.l r5,@(44,r1)` → `[108]` · `or #-128` → **`[12] \|= 0xFFFFFF80`** | HIGH | N |
| `gf_layer_set_contrast` | 0xffa0 | 30/32 | `void gf_layer_set_contrast(gf_layer_t *layer, int v)` | `@(112)` · `\|=0x100` | HIGH | N |
| `gf_layer_set_saturation` | 0xffc0 | 30/32 | `void gf_layer_set_saturation(gf_layer_t *layer, int v)` | `@(116)` · `\|=0x200` | HIGH | N |
| `gf_layer_set_hue` | 0xffe0 | 30/32 | `void gf_layer_set_hue(gf_layer_t *layer, int v)` | `@(120)` · `\|=0x1000` | HIGH | N |
| `gf_layer_set_outputs` | 0x10000 | 30/32 | `void gf_layer_set_outputs(gf_layer_t *layer, unsigned outputs)` | `r1=layer+124 / mov.l r5,@(8,r1)` → `[132]` · `\|=0x800` | HIGH | N |
| `gf_layer_update` | 0x10020 | 114/128 | `int gf_layer_update(gf_layer_t *layer, unsigned flags)` | `mov.l @(12,r8),r1 / tst / bt → return 0` · `*(r14) = layer+12` · **6-arg call** `iod_layer_update(*(*layer+0x32c), (*layer)[48], &layer[4], &(&layer[12]), 1, flags)` (`add #-8,r15`, `*(r15)=1`, `*(r15+4)=r3`) · `layer[12]=0` | HIGH | **Y** |
| `gf_layer_update_multi` | 0x100a0 | 222/**800** | `int gf_layer_update_multi(gf_layer_t **layers, unsigned count, unsigned flags)` | `r1=*r10` (layers[0], deref'd **before** the count check) · loop 1..count-1 comparing `(*(layers[i]))[48]` vs `(*(*layers))[48]` → mismatch ⇒ **rc 7** · builds `A[]` (=`layers[i][4]`) at `sp+0` and `B[]` (=`&layers[i][12]`) at `sp+64` inside a **128-byte** frame · 6-arg `iod_layer_update(…, &A[0], &B[0], count, flags)` · then clears all `layers[i][12]` | HIGH | **Y — see §5.1** |
| `gf_layer_choose_format` | 0x103c0 | 188/224 | `int gf_layer_choose_format(gf_layer_t *layer, unsigned *out, unsigned max, const unsigned *pairs)` | `frame[108]=arg1, [112]=arg2, [116]=arg3, r13=arg4` · `while (n < max && gf_layer_query(layer, i, &frame))` · per candidate walks `pairs` in 8-byte steps (`r5=*r8; r6=*(r8+4)`) until `*r8==0`, matching via the local helper at `0x101a0` · `out[n++] = frame[0]` · `return n` | HIGH for `out`/`max`; MEDIUM for `pairs` semantics | **Y** |
| `gf_layer_query_state` | 0x104a0 | 762/768 | `int gf_layer_query_state(gf_layer_t *layer, unsigned char *out)` | 4-arg `iod_layer_query_state(*(*layer+0x32c), (*layer)[48], layer[4], &frame)` · then overrides `frame` from `layer[12]` dirty bits (1→`+4`, 8→`+32..44`, 0x10→`+48..60`, 0x40→`+80..92`, 0x20→`+64..76`) · serialises 96 bytes: `[0..3]`, `[16..47]` (8 dwords), `[48..63]`, `[80..95]`, **bytes 4..15 and 64..79 are left untouched** · returns 0 or rc | HIGH | **Y** (writes 96 B into `out`) |

### `gf_layer_choose_format`'s helper (not exported)

`0x101a0` (506 B) is a static helper inside `gf_layer_update_multi`'s next-symbol extent — that
is why the export table's 800-byte delta is misleading. It is
`int helper(const u32 *info, unsigned kind, unsigned arg3)`; it re-reads a little-endian
dword from `info[0..3]` and compares it against `0x1310`, `0x0808`, `0x1018`, `0x1420`,
`0x1710` for `kind` 1 and 2..5, returning 1/0/−1.

---

## 3. Layer order (display family)

`gf_display_t*` is dereferenced as `dev = *disp`, then `devio = *(dev+0x32c)`,
and the display's own fields are `disp[4]`, `disp[48]`, `disp[52]`.

| symbol | addr | code/ext | inferred prototype | evidence | conf | destr |
|---|---|---|---|---|---|---|
| `gf_display_set_layer_order` | 0x8420 | 96/128 | `int gf_display_set_layer_order(gf_display_t *disp, const void *order, unsigned flags)` | `r9=*r4` `r1=*(r9+0x32c)` · `r5=*(r4+48)` `r2=*(r4+4)` · `mov r5,r7` → 4th arg = `order` · `add #-8,r15` + `*(r15)=!(flags&1)` + `*(r15+4)=!((flags>>1)&1)` → **6-arg** `iod_display_set_layer_order(drvio, disp[48], disp[4], order, !b0, !b1)` | HIGH | **Y** (driver walks `order`) |
| `gf_display_get_layer_order` | 0x84a0 | 80/96 | `int gf_display_get_layer_order(gf_display_t *disp, unsigned max, void *order)` | `r7=arg3` (kept live into the call) · `r6=*(r4+4)`; `cmp/hi r5,r6 / bf` → `r6=min(max, disp[4])` · `iod_display_get_layer_order(drvio, disp[48], r6, order)` | HIGH | **Y** (`order` written by driver) |

---

## 4. Object layouts (INFERRED from the offsets above)

Offsets are **PROVEN as field offsets**; the *names/meanings* are INFERRED.

### `gf_vcap_t` — 104 (0x68) bytes, allocated by `gf_vcap_attach`

```
+0    void      *dev          written by attach (arg2); dev+0x30c = vcap list head
+4    unsigned   h            written by attach (arg3); handed to iod_vcap_update
+8    unsigned   dirty        DIRTY MASK. Address passed to the driver. update() clears to 0
+12   int        enabled      enable/disable
+16   unsigned   input_source          dirty bit 0x100
+20   unsigned   in_w                  dirty bit 0x2
+24   unsigned   in_h                  dirty bit 0x2
+28   int        src_x                 dirty bit 0x4
+32   int        src_y
+36   int        src_w
+40   int        src_h                 <-- only set by the 5th argument
+44   unsigned   out_w                 dirty bit 0x8
+48   unsigned   out_h
+52   int        sync_a                dirty bit 0x400
+56   int        sync_b
+60   int        sync_c
+64   int        sync_d                <-- only set by the 5th argument
+68   int        brightness            dirty bit 0x10
+72   int        contrast              dirty bit 0x20
+76   int        saturation            dirty bit 0x40
+80   unsigned   extra_flags           dirty |= 0xFFFFFF80
+84   unsigned   bind_display_id       = (*(gf_layer_t*)arg)[48]   dirty bit 0x200
+88   unsigned   bind_layer_index     = ((gf_layer_t*)arg)[4]      dirty bit 0x200
+92   int        hue                   dirty bit 0x800
+96   (never touched by any exported gf_vcap_* function; driver-owned)
+100  void      *next                list link; head = dev+0x30c
```
The dirty word at **+8** is the vcap analogue of the layer's +12. Note that
`gf_vcap_set_input_viewport` deliberately deviates from the "3 values" pattern: it takes a
**4th** value for `+40`, and `gf_vcap_set_sync_values` takes a 4th for `+64`.

### `gf_layer_t` — 144 (0x90) bytes, allocated by `gf_layer_attach`

```
+0    void      *disp         written by attach (arg2)
+4    unsigned   index        written by attach (arg3); passed to every iod_layer_* call
+8    (untouched by these APIs)
+12   unsigned   dirty        DIRTY MASK. Update clears to 0. attach() seeds it with 25 (1|8|16)
+16   int        enabled
+20   unsigned   format       set by set_surfaces from _gf_get_disp_format
+24   unsigned   surfaces[0]  = surface[108]
+28   unsigned   surfaces[1]
+32   unsigned   surfaces[2]
+36   unsigned   surfaces[3]
+40   unsigned   surface_count clamped to 1..4 by set_surfaces
+44/48/52/56  int src_x, src_y, src_x1, src_y1        dirty bit 0x8
+60/64/68/72  int dst_x, dst_y, dst_x1, dst_y1        dirty bit 0x10
+76   u32        blend_mode   }                        dirty bit 0x20
+80   u8         blend_b1     }  (from blob bytes 16,17)
+84   u8         blend_b2     }
+88   u32        blend_surf   = *(ptr+108), or -1
+92   u32        chroma[0] }                           dirty bit 0x40
+96   u32        chroma[1] }
+100  u32        chroma[2] }
+104  u32        chroma[3] }
+108  int        brightness                            dirty bit 0xFFFFFF80
+112  int        contrast                              dirty bit 0x100
+116  int        saturation                            dirty bit 0x200
+120  int        hue                                   dirty bit 0x1000
+124  unsigned   filter_enable                         dirty bit 0x400
+128  unsigned   filter_mode
+132  unsigned   outputs                               dirty bit 0x800
+136  unsigned   attach_flags  bit0 also suppresses the iod_layer_detach() call
+140  void      *next          list link; head = disp+0x52
```

### The `disp`/`dev` handle chain (MEDIUM confidence)

The two attach functions take **different levels of the same chain**, which is the one place
where I cannot fully name the public type:

* `gf_vcap_attach` arg2 is a **device-level** object `X`; it has the vcap list at `X+0x30c`,
  the driver/IPC instance at `X+0x32c`, and a `pthread_mutex_t` at `X+0x344`
  (`pthread_mutex_lock(X+0x344)` PROVEN).
* `gf_layer_attach` / `gf_display_*` take a **display-level** object `Y` whose **`Y[0] == X`**
  (PROVEN by `r9=*r4` then `*(r9+0x32c)`), with `Y[4]`, `Y[12]/Y[14]` (u16 w/h),
  `Y[48]` (id), `Y[52]` (layer list head).

Both are opaque to us; pass back exactly the pointers the corresponding `*_attach` gave you
and the chain is preserved. Do not construct either by hand.

### The driver state frame (124 bytes, `gf_layer_query_state` / `gf_layer_update`)

```
+0    u32 format/code (filled by the driver query)
+4    int enabled
+8..28  (driver)
+32/36/40/44   src viewport        +48/52/56/60   dst viewport
+64/68/72/76   blending {mode, b1, b2, surf}
+80/84/88/92   chroma[0..3]
```
Only the fields whose dirty bit is set in `layer[12]` are overwritten from the layer before
the frame is shipped, so `query_state` returns "driver state + pending local edits".

---

## 5. Hazards for hand-written declarations

### 5.1 `gf_layer_update_multi` — stack smash, highest risk

Frame is `add #-128,r15` with `A[]` at `sp+0..63` and `B[]` at `sp+64..127` for **16 entries
max**. `count` is only checked against `layers[0][4]`-style consistency, **never clamped to
16**. `count > 16` writes over the saved `r14/r12/r11/r10/r9/r8/pr` slots and then `rts`
through a corrupted `pr`. Keep `count ≤ 16` in any test harness, and pass `count == 0` only
with a valid non-NULL `layers` (it dereferences `layers[0]` before checking `count`).

### 5.2 Out-parameters that get written (declare them as pointers, never as ints)

| function | what is written |
|---|---|
| `gf_vcap_attach(…, gf_vcap_t **out, …)` | `*out = obj` — a 4-byte store |
| `gf_layer_attach(…, gf_layer_t **out, …)` | `*out = obj` |
| `gf_layer_query(layer, sel, void *out)` | **≥ 21 words; pass ≥ 128 B** (was "4 bytes": wrong, see Correction 2026-12-18) |
| `gf_layer_query_state(layer, unsigned char *out)` | **96 bytes**, holes at 4..15 and 64..79 |
| `gf_layer_choose_format(layer, unsigned *out, max, pairs)` | up to `max` u32s |
| `gf_display_get_layer_order(disp, max, void *order)` | driver-written, up to `min(max, disp[4])` entries |

If any of these is declared with an `int` where the callee expects a pointer, libgf will
write to that small integer value — on this unit that means a store near address 0 in our
own process.

### 5.3 Pointer chases / unbounded reads (crash or over-read if the arg is not what we think)

1. **`gf_layer_update_multi`, arg4 (`pairs`) in `gf_layer_choose_format`** — the loop walks
   8-byte entries until the first word is zero. There is **no count**: a list without a
   terminating 0 walks until it faults.
2. **`gf_vcap_bind_to_layer`** — `mov.l @r5,r2` happens **before** `tst r5,r5`, so a NULL
   layer faults anyway. The NULL branch (writing −1/−1) is only reachable if the load
   somehow doesn't fault. Do not rely on "NULL means unbind".
3. **`gf_layer_set_blending`** — dword at `p[12..15]` is treated as a *pointer* and
   dereferenced at `+108` if non-zero. A blob that happens to hold a small integer there
   produces a near-NULL read.
4. **`gf_layer_set_surfaces`** — reads `surfaces[0]` unconditionally (even when `count == 0`,
   which is then promoted to 1) and then dereferences `+88` and `+108` of each entry;
   entries are assumed to be real `gf_surface_t`.
5. **`gf_layer_set_chroma` / `set_blending`** — read 16 / 18 bytes from a `const unsigned
   char*`. Passing an int-encoded struct by value instead of a pointer over-reads the stack.
6. **`gf_vcap_update`** — hands `&vcap->dirty` to the IPC layer, which `__movstr`s **10
   bytes** from it; `vfcap` must be a real 104-byte allocation.

### 5.4 Two setter families that *look* uniform but are not

* 5-argument setters: `gf_vcap_set_input_viewport`, `gf_vcap_set_sync_values`,
  `gf_layer_set_src_viewport`, `gf_layer_set_dst_viewport`. The 5th argument is on the
  stack — a float or double in these positions would be passed in `fr4` instead, which is
  why the disassembly shows plain int loads (`mov.l`, not `fldi`/`fmov`). **All 5th values
  are integers here (PROVEN by the `mov.l` stack reads).**
* `gf_vcap_set_flags` and `gf_layer_set_brightness` both OR `0xFFFFFF80`, not `0x80`
  (`or #-128,r0`). Either the original constant really was `~0x7F`, or GCC 3.3 emitted the
  sign-extended immediate for `|= 0x80`. **PROVEN instruction, INFERRED meaning** — if we
  re-implement these setters we should set bit 7 only, and note that the stock library
  dirties bits 7–31.

---

## 6. PROVEN vs INFERRED

**PROVEN (instruction seen in this disassembly):** every address, code length, argument
count (including the four 5-arg setters and the 6-arg `iod_*` calls), every field offset in
§4, every dirty bit value, every callee name in the tables (from `DT_RELA`/`DT_JMPREL`),
`sizeof(gf_vcap_t)==104`, `sizeof(gf_layer_t)==144`, `iod_vcap_update`'s 10-byte copy, and
`iod_layer_update`'s `24 + count*128` message allocation.

**INFERRED:** the *names* of all fields; the identity of the `disp` vs `dev` objects (§4);
the meaning of the `gf_layer_set_blending` / `set_chroma` blobs; the meaning of the
`gf_layer_query` 2nd argument (`sel`, passed straight through to `iod_layer_query`); the
`pairs` structure in `gf_layer_choose_format`; the error codes (0/1/7) being
`GF_ERR_*`-like rather than a documented enum.

**NOT resolved / open:**
* `iod_layer_query`'s full body (768-byte extent) — I only read its first 320 bytes; its
  arg5 out-buffer use is proven, but the exact reply size is not.
* `gf_vcap_attach` arg2's true C type (device vs display handle — §4).
* Whether the "flags" word at `gf_vcap_t+8` / `gf_layer_t+12` is *cleared-to-zero* or
  *written by the driver* on success: `update` unconditionally stores 0 after the call, so
  an error code path that also sets dirty bits would be dropped. Static analysis can't say
  whether that's intended.
* Byte layouts are **not** validated on hardware. Treat every prototype here as
  "disassembly-accurate, hardware-unverified".

---

## Blacklist verification — bodies, not summaries

Date: 2026-12-15. Second pass over the same file
(`private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/libgf.so.1`, read-only). The four
hazards blacklisted in §5 were re-derived from the instruction stream alone. Every
claim below was treated as unverified until the deciding instructions were found.
Nothing was executed on hardware.

**Callee names in this section are not guesses.** PLT stubs in this library are
12-byte triples `mov.l @(disp,pc),r0` / `mov.l @(r0,r12),r0` / `jmp @r0`; each
literal holds the GOT displacement. GOT slot → symbol was resolved from
`DT_JMPREL`/`DT_RELA`, and the GOT base was derived independently by majority vote
over (reloc slot − stub displacement) pairs: **`0x19128` for `libgf.so.1`** (131 of
132 stubs resolve onto a real reloc slot; the one exception is a literal read as a
data word). The same technique on the client library yields base `0x525c`.

**Caller survey (this is the headline).** All 237 ELF objects under `private/dumps/`
(the dump tree is a full filesystem: `bin`, `sbin`, `usr_bin`, `usr_lib`,
`usr_Hmi`, `EFS_RO`, …) were scanned twice — once through the dynamic symbol
table, once as a raw byte-substring search, so files with no `DT_HASH` (23 of the
237) cannot be missed:

| symbol | defined in | imported by |
|---|---|---|
| `gf_layer_update_multi` | `libgf.so.1` | **`libproject_qnxapp_collect_srvlayermanager_client.so`** (only) |
| `gf_layer_choose_format` | `libgf.so.1` | **none** |
| `gf_layer_set_blending` | `libgf.so.1` | **none** |
| `gf_vcap_bind_to_layer` | `libgf.so.1` | **none** |

**PROVEN.** `grep -rl` over `private/dumps/` also returns `flash-20261215/fs0p2.img`, but
that is the raw filesystem image containing `libgf.so.1` itself, not a third party.

The layermanager client is the only real consumer of this API on the unit, and it
is worth knowing what it imports: `gf_dev_attach/detach`, `gf_display_attach/detach`,
`gf_layer_attach/detach/enable/disable`, `gf_layer_set_src_viewport`,
`gf_layer_set_dst_viewport`, `gf_layer_update_multi`. That is the production
contract surface — **no** surface/chroma/blend/format-selection setters are used by
any shipped binary.

**PROVEN — how the client calls `gf_layer_update_multi`.** It has 6 call sites
(stub `0x1030`), and every one of them passes **`count == 2`, `flags == 0`**:

* four direct sites (`0x235c`, `0x23e6`, `0x2584`, `0x25fc`) with the count as a
  literal: `2358: mov r11,r4 / 235a: mov #2,r5 / 235c: bsrf r1` (delay slot
  `235e: mov #0,r6`). The array argument is the client's own struct field:
  `2340/2344: add #52,r11` then `mov.l @(52,r8)`/`mov.l @(56,r8)` for the two
  layers, i.e. `layers = &obj[52]` holding exactly two `gf_layer_t*`.
* two sites (`0x1c44`, `0x1c7a`) call a small wrapper at `0x140c`, whose arg3
  (= count) is set to `2` by both callers, and which does
  `for (i=0;i<count;i++) gf_layer_enable(layers[i]); gf_layer_update_multi(layers, count, 0)`.
  The wrapper also NULL-tests the *array* pointer (`1412: tst r5,r5 / 1428: bt.s`
  early exit) but never bounds `count`.

So the shipped contract in practice is "2 layers on one display, updated together",
and `count` is a compile-time constant at every call site. This does **not** make
the overflow impossible — it means nothing on the unit triggers it.

---

### 1. `gf_layer_update_multi` — verdict: **CONFIRMED** (nuance: `pr` dies first)

**(a) PURPOSE — PROVEN.** Batched layer update. It builds two parallel arrays in
its own frame and hands them to the driver in one IPC call:

* `iod_layer_update(drvio, disp[48], indices[], &dirty[i], count, flags)`
  (callee PROVEN: `10138: bsrf r1` → `0x41b8` = the `iod_layer_update` PLT stub).
* `indices[i]` = `layers[i][4]` (the layer index) — `shll2`-scaled 4-byte stride.
* entry `&dirty[i]` = `layers[i] + 12` (address of each layer's dirty word).
* all layers must share one display: `(*(layers[i]))[48]` is compared against
  `(*(layers[0]))[48]` for `i = 1..count-1`; mismatch →
  `_gf_dev_set_error(dev, 7)` (callee PROVEN, stub `0x3e34`) and return 7.
* on return: `rc` is re-reported through `_gf_dev_set_error(dev, rc)` and **every**
  `layers[i][12]` is cleared to 0.

That is a "submit N layers atomically" function. It is not a formatting, drawing or
query path — it exists purely so the driver sees one consistent snapshot of several
layers instead of N separate `gf_layer_update` messages.

**(b) THE CLAIM — CONFIRMED, all four parts, with one correction of detail.**

*Frame size and layout, arithmetically (PROVEN):* prologue pushes 7 words
(`r8 r9 r10 r11 r12 r14 pr`) = 28 bytes, then `100b4: add #-128,r15` /
`100b6: mov r15,r14`. Epilogue: `10166: add #64,r14` + `10168: add #64,r14`
(= +128), `1016a: mov r14,r15`, `1016c: lds.l @r15+,pr`, then
`@r15+` pops r14, r12, r11, r10, r9, r8 in that order. Since `pr` was pushed
*last* in the prologue, `lds.l` at **`r14+128`** proves the tail:

```
r14+152  saved r8        r14+124  B[15] = layers[15]+12
r14+148  saved r9        ...
r14+144  saved r10       r14+64   B[0]  = layers[0]+12   <-- A[16] aliases here
r14+140  saved r11       r14+60   A[15] = layers[15][4]
r14+136  saved r12       ...
r14+132  saved r14       r14+0    A[0]  = layers[0][4]
r14+128  saved pr        <-- B[16] is stored exactly here
```

*Entry size / stride (PROVEN):* `10110: mov r3,r0 / 10112: shll2 r0` (i*4) /
`10114: mov.l @(r0,r10),r2` (r2 = layers[i]) / `10116: mov.l @(4,r2),r1` /
`10118: mov.l r1,@(r0,r14)` → **A[i] = layers[i][4], 4-byte stride, at r14+4i**.
Then `1011a: add #12,r2` / `1011c: mov.l r2,@(r0,r5)` with `r5 = r14+64`
(`1010c: mov r14,r5 / 1010e: add #64,r5`) → **B[i] = layers[i]+12 at r14+64+4i**.
16 entries fill each array exactly; 16 is never compared to anything.

*Loop bound — it is `count`, not 16 (PROVEN):* `100ba: mov r5,r8` (count), and both
loop guards are register compares — `10108: cmp/hs r8,r3 / 1010a: bt` and
`10120: cmp/hs r8,r3 / 10122: bf 0x10110`. `cmp/hs` sets GT when `i >= count`, so
the loop runs `i < count`. **The function contains no `#16` immediate at all**; the
only immediates are 0, 1, 7, 64, 128, 0x32c (the `drvio` load offset). No clamp.
→ *If there were a clamp this would be a refutation; there is none.*

*Overflow consequence (PROVEN, and sharper than the earlier note):* at **i=16**,
`1011c: mov.l r2,@(r0,r5)` stores into `r14+64+64` = `r14+128` = **saved `pr`**.
So `count == 17` is already a return-address overwrite: the epilogue reloads `pr`
with `layers[16]+12` and `1017a: rts` jumps there. The saved `r8..r14` slots are
only reached at `i >= 32` in B (or `i >= 31` in A). In between, `A[16..31]` silently
**aliases `B[0..15]`** (the same 64 bytes), so the array handed to the driver is
corrupted *before* any saved register is touched.

*`layers[0]` deref before any count check (PROVEN, and stronger than claimed):*
`100bc: mov.l @r10,r1` (layers[0]) → `100be: mov.l @r1,r7` (`layers[0]->disp`) →
`100c0: mov.l @r7,r11` (`disp->dev`), all executed unconditionally, before
`100c4: mov #1,r3 / 100c6: cmp/hs / bt` skips the consistency loop. The IPC call
then re-reads the chain: `10128: mov.l @(r0,r11),r4` (`dev+0x32c`) and
`1012a: mov.l @(48,r7),r5` (`disp[48]`). So it is not "only when count==0" — a
full `layers[0] -> disp -> dev` chain is required for *every* count, including 0.

**(c) WHY IT MATTERS TO US.** This is the one hazard with a live consumer, so it is
the one whose contract we would be re-implementing. The biting call is
`gf_layer_update_multi(layers, n, flags)` with `n > 16` — most realistically
`n` derived from a display object's layer count (`disp[4]`, an unsigned, §4) rather
than a constant, which is exactly how it would be written if we generalised past
the client's hard-wired 2. `count == 0` is legal but still needs a real `layers[0]`,
so a "flush with nothing" call needs a genuine layer, not a placeholder.

**(d) CORRECT USAGE.** Contract for a usable declaration:

```
int gf_layer_update_multi(gf_layer_t **layers, unsigned count, unsigned flags);
/* count <= 16 (hard limit, enforced by nothing);
   layers[0] must be a real attached layer even when count == 0;
   every layers[i] must share the same disp id (otherwise rc 7);
   returns 0 on success, 7 on display mismatch, else the driver's code.
   flags is passed straight through; the one shipping caller always uses 0. */
```

A `count <= 16` assertion in our wrapper is cheap and turns a stack smash into an
error return.

---

### 2. `gf_layer_choose_format` — verdict: **CONFIRMED** (caller obligation, not a bug)

**(a) PURPOSE — PROVEN body, INFERRED naming.** It **enumerates the formats the
layer can accept and filters them through a caller-supplied preference table**:

* frame `103d6: add #-120,r15`; args parked at `r14+108` (layer), `r14+112` (out),
  `r14+116` (max), pairs kept in `r13`.
* outer loop: `10448: mov #116,r0 / 1044a: mov.l @(r0,r14),r1` (max),
  `1044c: cmp/hs r1,r9` (n >= max) → exit; `10450: mov.l @(108,r14),r4`
  (layer), `10454: mov r11,r5` (candidate index i), `10456: mov r14,r6` (&frame),
  `10458: bsrf` → **`gf_layer_query`** (PROVEN, stub `0x4368` — this is why the
  120-byte frame works: 108 bytes of it are the query's out-buffer).
* `1045e: tst r0,r0 / 10460: bt 0x10400` → **iteration continues while the query
  returns 0**, i.e. it walks candidate indices 0,1,2,… until the driver runs out.
* accepted candidate: `1043c: mov.l @r14,r1` (frame[0] = the returned format code)
  and `10442: mov.l r1,@(r0,r2)` with `r2 = n*4`, `r0 = frame+112` (out) →
  `out[n++] = frame[0]`. Return value `10462: mov r9,r0` = **n**, the number written.

The filter is the static helper at `0x101a0` (PROVEN call target `0x101a0` from
`1042c: bsrf`, and it is internal, not a PLT stub). It takes
`(frame, pair.kind, pair.flag)` and, for the format dword in `frame[0..3]`,
compares against `0x1310`, `0x0808`, `0x1018`, `0x1420`, `0x1710`
(`10206/10210/10216/10220/10226`), returning 1 = accept, 0 = reject, −1 = bad
`kind`. `kind` must be 1..5 (`101b0..101be`). So: `pairs` is a table of 8-byte
`{unsigned kind; int flag;}` entries, `kind` selects a format family and `flag`
is a strictness/fallback flag (compared against 0 and against −1 at
`1022c`/`10234`). Names INFERRED; the constants and the control flow are PROVEN.

Not consistent with: a "pick the best format" call that ignores the driver (it
always asks `gf_layer_query` first), and not consistent with a purely local
computation (every accept/reject is gatekept by the query's return code).

**(b) THE CLAIM — CONFIRMED.** The walk is
`10420: add #8,r8` / `10422: mov.l @r8,r5` (pair.kind) / `10424: tst r5,r5` /
`10426: bt 0x10434` (zero → stop) / `10428: mov.l @(4,r8),r6` (pair.flag) /
`1042c: bsrf` (helper) / `10430: tst r0,r0 / 10432: bf 0x10420`. Stride 8, entry
size 8, terminator = zero first word, **no counter** — the only compare in that
loop is the helper's result. Nothing bounds how far it advances except a zero
`kind` or the first match. **There is no `max` guard on the pairs walk**: `max`
(§ above) bounds `n`, the number of *outputs*, not the number of entries read.

Nuance worth keeping: the walk is bounded in practice by two things — a zero word
*or* a matching entry — and the entry that terminates on a match is the one the
caller supplied. So "unbounded" is exactly "the caller must supply a terminator".

**(c) WHY IT MATTERS TO US.** Nothing on the unit calls it (survey above), so it
cannot bite us unless we deliberately build format selection. If we do, the only
actionable obligation is that our table ends in a zero `kind`. The residual risk is
ours, not the library's: a table built at runtime from a counter that "forgets" the
terminator walks off the end of our own allocation.

**(d) CORRECT USAGE.**

```
int gf_layer_choose_format(gf_layer_t *layer, unsigned *out,
                           unsigned max, const unsigned *pairs);
/* out must hold `max` u32s (at most `max` are written);
   pairs = N x {unsigned kind(1..5); int flag;} followed by ONE zero kind word;
   returns the number of formats written (0 possible). */
```

---

### 3. `gf_layer_set_blending` — verdict: **CONFIRMED**, and the "pointer" is a `gf_surface_t*`

**(a) PURPOSE — PROVEN body / INFERRED field names.** It copies a fixed-layout
**blend descriptor** into the layer's blending fields and marks dirty `0x20`
(`ff04: mov.l @(12,r4),r0 / ff06: or #32,r0 / ff08: mov.l r0,@(12,r4)`):

| blob offsets read | instruction | layer field | dirty group |
|---|---|---|---|
| `+0..3` (LE dword) | `fe8c..feae` build, `feb0: mov.l r1,@(12,r3)` (r3 = layer+64) | **+76** blend mode | 0x20 |
| `+16` (byte) | `feb6: mov.b @r1,r1` … `feba: mov.l r1,@(16,r3)` | **+80** | 0x20 |
| `+17` (byte) | `fec0: mov.b @r1,r1` … `fec4: mov.l r1,@(20,r3)` | **+84** | 0x20 |
| `+12..15` (ptr) | see below | **+88** blend surface | 0x20 |
| `+4..11` | **never read** | — | — |

**(b) THE CLAIM — CONFIRMED, exactly.** The dword at `+12` is loaded byte-wise
into a little-endian dword (`fec6..feec`) and then:

```
feee: tst  r1,r1          ; NULL/0 check on the POINTER
fef0: bt   0xfefc         ; 0 -> layer+88 = -1
fef2: add  #64,r1         ; 64
fef4: mov.l @(44,r1),r1   ; +44  => *(ptr + 108)
fef6: mov.l r1,@(24,r3)   ; layer+88
```

`64 + 44 = 108` — the pointer is dereferenced at **+108**, PROVEN.

**What the pointed-to struct is (this is the part that changes the verdict's
weight).** The two instructions at `fef2`/`fef4` are *byte-for-byte the same pair*
as in `gf_layer_set_surfaces` at `fcd2`/`fcd4`, where the operand is
`surfaces[i]` — i.e. a `gf_surface_t*` whose `+108` is copied into
`layer+24+4i`. The same function also reads `*(surfaces[0]+88)`
(`fc9e`/`fca0: add #64,r1 / mov.l @(24,r1),r4`) and passes it as the *format code*
to `_gf_get_disp_format`. So a surface object in this library is
`{ … +88: format code, … +108: u32 handle/id }`, and `+108` is a **32-bit handle**,
not a function pointer: it is loaded into `r1`, stored, and later shipped to the
driver inside the blending group of the state frame (§4: frame `+64..76` =
`{mode, b1, b2, surf}`). Nothing in the function calls it, tests it as a callable,
or looks up a table through it.

So: a config/blend-function-table hypothesis is **not supported** — it is the same
surface handle the surface-array path uses, reached through a surface pointer the
caller supplies. The hazard is real but it is a **struct contract**, not an
accidental pointer chase, and `0` there is a safe, intended "no blend surface".

**(c) WHY IT MATTERS TO US.** No unit binary imports it. If we call it, the biting
call is passing a blob produced by our own struct where the 4th dword happens to be
a non-zero integer (a mode enum, a colour, a length): that integer becomes a pointer
and `*(ptr+108)` reads at `value+108` — a near-NULL read for small values, a wild
read for large ones. Note the failure asymmetry: a *zero* there is fine and produces
`layer+88 = -1`, so a mis-packed blob only crashes when that field is non-zero.

**(d) CORRECT USAGE.**

```
void gf_layer_set_blending(gf_layer_t *layer, const unsigned char *blob);
/* blob is a fixed 18-byte descriptor: blob+12 is a gf_surface_t* or 0.
   Reading: 18 bytes minimum (bytes 16,17 are read as bytes; 4..11 are skipped). */
```

---

### 4. `gf_vcap_bind_to_layer` — verdict: **CONFIRMED**, and unbind is unreachable

**(a) PURPOSE — PROVEN body / INFERRED names.** It records the vcap's composition
target so the driver knows which display/layer to composite the video into:

* `16d5e: mov.l @(48,r2),r2` where `r2 = *layer` = `layer->disp` →
  **`vcap+84` = `(*layer)[48]`, the display id**;
* `16d62: mov.l @(4,r5),r2` → **`vcap+88` = `layer[4]`, the layer index**;
* dirty `0x200` (`16d68: mov.w 0x16d78,r2 ! 0x200 / 16d6a: or / 16d6c`).

Two dwords of "where to composite", flagged for the next `gf_vcap_update`. It is a
registration call, not an operation; it touches no vul, no clock, no keying.

**(b) THE CLAIM — CONFIRMED, exactly as stated.**

```
16d46: mov.l @r5,r2     ; r2 = *layer  -- executes FIRST
16d48: tst   r5,r5      ; THEN the NULL test
16d4a: bf    0x16d5a    ; non-NULL -> use r2
16d4c: mov r4,r2 / add #64,r2 / mov #-1,r1
16d52: mov.l r1,@(20,r2)   ; vcap+84 = -1
16d54: mov.l r1,@(24,r2)   ; vcap+88 = -1
```

`r5 == NULL` faults at `@r5` before the test. Extra evidence that this is a genuine
defect and not an intended probe: on the NULL path `r2` is **dead** — it is
reassigned at `16d4c` and never read before that — so the load is only meaningful on
the non-NULL path and was hoisted above the test by the compiler. The two-instruction
`tst`/`bf` pair is testing the pointer, not the loaded value.

Consequence (PROVEN instructions, one INFERRED step of hardware reasoning): the
`-1/-1` **unbind** branch is reachable only when `r5 == 0`, which faults on virtual
address 0 first. There is therefore **no way to unbind a vcap from a layer through
this call without crashing** — the documented "NULL means unbind" reading in §5.3.2
was right to warn, but the stronger statement is that the unbind path is dead code
on a protected-memory OS.

**(c) WHY IT MATTERS TO US.** No unit binary imports it, so it cannot bite us
unless we bind vcaps ourselves. The bite would be a single call
`gf_vcap_bind_to_layer(vcap, NULL)` written to *unbind* — a natural thing to write
after reading the `-1/-1` branch, and an instant fault.

**(d) CORRECT USAGE.**

```
void gf_vcap_bind_to_layer(gf_vcap_t *vcap, gf_layer_t *layer);  /* layer != NULL, always */
```

`layer` must be a real attached layer (its `->disp` is dereferenced too, `@(48,r2)`),
and `vcap` a real 104-byte `gf_vcap_t`. To "unbind", call it with another layer —
there is no NULL form.

---

### 5. Corrections to earlier sections of this document

Stated loudly because §1–§6 were marked HIGH confidence:

1. **§2, `gf_layer_choose_format` pseudocode is inverted.** It reads
   `while (n < max && gf_layer_query(layer, i, &frame))`. PROVEN actual:
   `1045e: tst r0,r0 / 10460: bt 0x10400` — the loop continues when the query
   returns **0**. Correct: `while (n < max && gf_layer_query(layer, i, &frame) == 0)`.
   (This does not change any hazard; it changes what the function means.)
2. **§5.1, "`count` is only checked against `layers[0][4]`-style consistency" —
   wrong field.** The consistency compare is
   `100d2: mov.l @(48,r1),r2` vs `100d4: mov.l @(48,r7),r1`: it compares
   `(*(layers[i]))[48]` — the **display id** reached through each layer's `->disp` —
   against `(*(layers[0]))[48]`. `layers[i][4]` (the layer index) is never compared;
   it is what gets *written into* `A[]`.
3. **§5.1, "`count > 16` writes over the saved `r14/r12/r11/r10/r9/r8/pr` slots" —
   right but imprecise about the order, and the order is what matters.** At `i=16`
   the B store lands on the saved **`pr`** (`r14+128`) first; the saved `r8..r14`
   slots need `i>=32`. And `A[16..31]` silently aliases `B[0..15]`, corrupting the
   driver-bound array before any saved slot is touched. Corrected statement:
   *`count == 17` is already a return-address overwrite (code execution), not merely
   corruption.*
4. **§5.3 item 3 (`gf_layer_set_blending`) is mis-aimed.** "A blob that happens to
   hold a small integer there produces a near-NULL read" is only true when the value
   is non-zero: `feee: tst r1,r1 / fef0: bt` skips the dereference for 0. And the
   object is not an opaque "config" — it is the same `gf_surface_t` whose `+108` the
   surface-array path copies. Corrected statement: *blob+12 must be a real
   `gf_surface_t*` or exactly 0; 0 is a supported "no blend surface".*
5. **§5.3 item 1 files the `pairs` hazard under `gf_layer_update_multi`.** The
   unbounded 8-byte walk is in `gf_layer_choose_format` (arg4). The text says so, but
   the heading is misleading; the pair table never reaches `update_multi`.
6. §2's `gf_layer_set_blending` row (`p[12..15]` → `[88] = *(r1+44)` after
   `r1 += 64`) is **correct** and is confirmed at instruction level.

### 6. Verdict summary

| # | function | claim | unit consumers | one-line consequence |
|---|---|---|---|---|
| 1 | `gf_layer_update_multi` | **CONFIRMED** (no clamp; `pr` hit at `count==17`) | 1 (`layermanager_client`), always `count==2` | assert `count <= 16` in our wrapper; `layers[0]` required even for `count==0` |
| 2 | `gf_layer_choose_format` | **CONFIRMED** (8-byte walk to a zero word, no counter) | none | terminator is our obligation, not the library's |
| 3 | `gf_layer_set_blending` | **CONFIRMED** (`+12` chased at `+108`), target is `gf_surface_t*` | none | `blob+12` = surface or 0; mis-packed blob reads `value+108` |
| 4 | `gf_vcap_bind_to_layer` | **CONFIRMED** (load before NULL test) | none | never pass NULL; unbind-by-NULL is impossible, not just unsafe |

For the blacklist: **#1 stays blacklisted** (real stack smash, callable, in the
production path). **#4 stays blacklisted** (real NULL deref; no non-crashing way to
unbind). **#2 and #3 are downgraded from "hazard" to "documented caller obligation"** —
both are caller-controlled struct contracts with no shipped consumer, and both have
a safe, explicitly supported zero case. Nothing here was validated on hardware.

---

## Live declarations verified against the binaries

Date: 2026-12-15. Second, **independent** pass over the same two libraries
(read-only static analysis; nothing executed on hardware):

* `private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/libgf.so.1` — all `gf_*`
* `private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/libproject_qnxapp_collect_srvlayermanager_client.so` — all `lmgr*`

**Why this pass exists.** Every one of the 24 functions below is *already called* by
`out/gfx/` code that has run on the unit, with prototypes typed by hand because the SDK
ships no `gf.h` and no layermanager header. Working is not the same as correctly declared:
a callee that reads a register we never set reads whatever was left in it, and the call
still "works". This pass re-derives each argument count from the instruction stream and
compares it with `out/gfx/qnx_backend.c`.

**Method (and why the offsets below are trustworthy).**

* Both libraries have `vaddr == file offset` in the first `PT_LOAD`; the whole of each
  file was disassembled with `sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4
  --adjust-vma=0` (host-side, one pass per file) so every function could be read *with
  its literal pool visible* — which matters, because a pool word disassembles as
  plausible-looking code (`mov.l @(48,r14),r7`, `mov #-1,r1`, …) and is the main way a
  first-pass read invents a phantom argument. Every "read" cited below was checked to be
  *outside* the pool.
* **Argument 5 lives at `r14 + frame + 4*pushes`**, where `pushes` counts the
  `mov.l rN,@-r15` / `sts.l pr,@-r15` prologue words and `frame` is the
  `add #-N,r15` (or `mov.w …r3 / sub r3,r15`) allocation. `r14` is set to `r15`
  *after* both. This is the one arithmetic detail that a naive
  `mov.l @(8,r14)`-style rule gets wrong on these functions: `gf_dev_attach` has an
  0x458-byte frame, so its argument-5 slot is at `r14+0x478`, and `gf_draw_blit2`'s is
  at `r14+96`. A slot **above** that base is a caller-supplied argument; a slot below it
  is a local, even when the compiler re-uses an argument slot as scratch (it does: see
  `gf_draw_rect` / `gf_draw_blit2` notes).
* Callee names were resolved from `DT_JMPREL`/`DT_RELA`: PLT stubs match
  `mov.l @(disp,PC),r0` + `mov.l @(R0,r12),rN` + `jmp @rN`, GOT base **0x19128**
  (libgf) and **0x525c** (client), and a `bsrf`/`braf` target is `instr+4+literal`.
  The client's 40-entry import table resolves cleanly this way and is the independent
  cross-check used for `gf_dev_attach`, `gf_display_attach`, `gf_dev_detach` and
  `gf_layer_attach` (see "caller-side corroboration" below).

**Confidence.** HIGH everywhere: in each case the count follows from a *prologue store*
of an incoming register, or from an unambiguous read of a stack slot above the
argument-5 base, or from a first-write-before-first-read sequence that proves a register
is **not** an argument. No case needed the MEDIUM/LOW fallbacks.

| function | true | ours | verdict | recovered prototype | decisive instruction(s) | conf |
|---|---|---|---|---|---|---|
| `gf_dev_attach` | 3 | 3 | **MATCH** | `int gf_dev_attach(void **out, unsigned max_devs, CfGfDeviceInfo *info)` | `d780: mov.l r4,@(20,r0)` with `d77c: mov.w …r0 ! 0x43c`, `d782: mov r5,r13`, `d784: mov.l r6,@(24,r0)` — three incoming registers consumed. r7 is never read: its first write is at `d91e: mov r0,r7`, and the `mov.l @(48,r14),r7` at 0xd870 is a literal-pool word. No access at/above `r14+0x478` (frame 0x458 + 8 pushes), so no argument 5. | HIGH |
| `gf_dev_detach` | 1 | 1 | **MATCH** | `void gf_dev_detach(void *dev)` | `dbf6: mov r4,r9` (the only incoming read). r5/r6 are never read; the `mov.b @r7,r1` at 0xdd88 is inside the literal pool (0xdd64–0xddbe). Frame 0, 7 pushes ⇒ an argument 5 would sit at `r14+0x1c`; nothing touches it. | HIGH |
| `gf_display_attach` | 4 | 4 | **MATCH** | `int gf_display_attach(void **out, void *dev, unsigned index, CfGfDisplayInfo *info)` | `81ba: mov.l r4,@(4,r14)`, `81bc: mov r5,r10`, `81be: mov.l r6,@r14`, `81c0: mov r7,r13` — all four stored/forwarded in the prologue, and r7 is later used as the 44-byte info blob (`8220: mov #44,r6`). Nothing at/above `r14+0x28`. | HIGH |
| `gf_display_detach` | 1 | 1 | **MATCH** | `void gf_display_detach(void *disp)` | `8372: mov r4,r8`, then `8374: mov.l @r8,r9` (disp→dev). r5–r7 never referenced outside the pool. | HIGH |
| `gf_surface_attach_by_sid` | 3 | 3 | **MATCH** | `int gf_surface_attach_by_sid(void **out, void *dev, unsigned sid)` | `12bda: mov r4,r13`, `12bdc: mov r5,r9`, `12bde: mov r6,r11`; then `calloc(1,0x90)`, `12c9c: mov.l r11,@(44,r1)` (r1=obj+64 ⇒ sid at obj+108) and `12c9e: mov.l r8,@r13` (`*arg1 = obj`). r7's first write is at `12c06: mov r14,r7`. Nothing at/above `r14+0x28`. | HIGH |
| `gf_surface_get_info` | 2 | 2 | **MATCH** | `CfGfSurfaceInfo *gf_surface_get_info(void *surf, CfGfSurfaceInfo *out)` | `12d46: mov r5,r0` (arg2 = the out pointer, and **it stays the return value**) then `12d48: mov r4,r3 / add #64,r3`. 2 pushes, frame 0 ⇒ argument 5 would be `r14+8`, never read. The body then writes 44 bytes into arg2. | HIGH |
| `gf_surface_free` | 1 | 1 | **MATCH** | `void gf_surface_free(void *surf)` | `13032: mov r4,r8`; r5's only "read" (`mov.l r5,@(24,r2)` at 0x130a8) is a literal-pool word. | HIGH |
| `gf_surface_attach` | 9 | 9 | **MATCH** | `int gf_surface_attach(void **out, void *dev, int w, int h, int stride, unsigned format, const void *hdr, unsigned char *data, unsigned flags)` | frame 0x14 + 8 pushes ⇒ arg5 base `r14+52`. `129cc: mov.l @(52,r14),r1` = arg5; `12922: mov.l @(56,r14),r11` = arg6 (the format: fed to `_gf_get_disp_format(arg6,&frame,0)` at `1292c→0x4254` and stored at surf+88); `129a6: mov.l @(60,r14),r4` = arg7; `129c6: mov #64,r0 / 129c8: mov.l @(r0,r14),r1` = arg8 (→ surf+12); `12978: mov #68,r0 / 1297a: mov.l @(r0,r14),r0` = arg9 (bit 0 tested). Nothing at `r14+72`. Frame slots 12/16 hold arg1/arg4; slots 0/4/8 are locals that are *outputs* of the two internal calls (`12924: mov r14,r5` hands `&frame[0]` to the first, and `12962/12966: mov r14,r6 / add #4,r6 / add #8,r7` hand `&frame[4]`/`&frame[8]` to the second), which is why they look like "reads of untouched memory". | HIGH |
| `gf_context_create` | 1 | 1 | **MATCH** | `int gf_context_create(void **out)` | `6712: mov r4,r9`; r5 is overwritten at `6714: mov.w …r5 ! 0x12c` (calloc size), so it is not an argument. Frame 0, 5 pushes ⇒ argument 5 at `r14+0x14`, untouched. | HIGH |
| `gf_context_free` | 1 | 1 | **MATCH** | `void gf_context_free(void *ctx)` | `6872: mov r4,r8`; r5 first write `687e: mov #8,r5`. | HIGH |
| `gf_context_set_surface` | 2 | 2 | **MATCH** | `int gf_context_set_surface(void *ctx, void *surf)` | `7996: mov r4,r9`, `7998: mov r5,r10` (surf+64 → +28 checked, then stored at ctx+0xfc). r6's only "read" (`mov.l r2,@(48,r6)`) is at 0x7afc, a literal-pool word; r7 first write at `7a4a: mov.l @(r0,r9),r7`. | HIGH |
| `gf_draw_begin` | 1 | 1 | **MATCH** | `int gf_draw_begin(void *ctx)` | `8bba: mov r4,r11`; r5 first write `8c82: mov r8,r5`. Frame 4, 8 pushes ⇒ argument 5 at `r14+0x24`, untouched. | HIGH |
| `gf_draw_end` | 1 | 1 | **MATCH** | `void gf_draw_end(void *ctx)` | `8cf0: mov r4,r7`; r5–r7 otherwise untouched (r7 is written here first). 3 pushes, frame 0 ⇒ argument 5 at `r14+0x0c`, never read. | HIGH |
| `gf_draw_flush` | 1 | 1 | **MATCH** | `int gf_draw_flush(void *ctx)` | `99b2: mov r4,r9`; the `r5/r6/r7` hits at `99e6: mov.l @(28,r1),r5`, `99e8`, `99ea` are **loads into** those registers (callback argument setup), not reads of incoming ones. | HIGH |
| `gf_draw_blit2` | 9 | 9 | **MATCH** | `int gf_draw_blit2(void *ctx, void *src, void *dst, int x, int y, int w, int h, int dx, int dy)` | frame 0x40 + 8 pushes ⇒ arg5 base `r14+96`. `9230: mov #96,r0 / mov.l @(r0,r14),r1` = arg5 (read before any store); `91c2: mov #64,r0 / 91c4: add r14,r0 / 91c6: mov.l @(36,r0),r10` = arg6; `91c8: mov.l @(40,r0),r11` = arg7; `92da: mov #108,r0 / mov.l @(r0,r14),r3` = arg8; `9452: mov.l @(r0,r14),r1` with r0=112 = arg9. Nothing at `r14+116`, so no 10th. (The stores back into slots 108/112 at `92de`/`94ce` are the compiler re-using dead argument slots as scratch — the reads precede them.) | HIGH |
| `gf_context_set_fgcolor` | 2 | 2 | **MATCH** | `unsigned gf_context_set_fgcolor(void *ctx, unsigned color)` | `6c06: mov.w …r0 ! 0xfc / 6c08: mov.l @(r0,r4),r7` (old colour), `6c0a: cmp/eq r5,r7`, `6c0e: mov.l r5,@(r0,r4)` (store). 2 pushes, frame 0 ⇒ argument 5 at `r14+8`, never read. | HIGH |
| `gf_draw_rect` | 5 | 5 | **MATCH** | `int gf_draw_rect(void *ctx, int x0, int y0, int x1, int y1)` | frame 0x10 + 8 pushes ⇒ arg5 base `r14+48`. `8dae: mov.l @(48,r14),r2` — read **before** the clamp store at `8ea2: mov.l r1,@(48,r14)`, which is the compiler using the dead argument slot as scratch (this is the trap the note above warns about; the read at 0x8dae is what proves the argument). arg4 saved at `8d60: mov.l r7,@(4,r14)`. Nothing at `r14+52`. | HIGH |
| `lmgrComponentConnect` | 0 | 0 | **MATCH** | `int lmgrComponentConnect(void)` | The export is a pure tail-call shell: `1a08: mov.l …r1 ! 0xfffffbf8` + `1a10: braf r1` → `0x160c`, forwarding r4–r7 untouched. The implementation at 0x160c overwrites all four before reading any: `1612: mov #0,r5`, `1616: mov #12,r6`, `1630: mov r14,r4` (and r7 is never touched). No stack-argument reads (frame 0x0c, 8 pushes ⇒ base `r14+0x2c`). 0 real arguments. | HIGH |
| `lmgrComponentDisconnect` | 0 | 0 | **MATCH** | `int lmgrComponentDisconnect(void)` | Tail-call shell `1a24: braf r1` → `0x18bc`; there `18dc: mov.l @(r0,r12),r4` overwrites r4 before any read, r5's first appearance is a write (`195e: mov #0,r5`), r6/r7 appear nowhere. | HIGH |
| `lmgrRegisterDisplayable` | 4 | 4 | **MATCH** | `int lmgrRegisterDisplayable(int id, int a, int b, int c)` | All four captured in the prologue: `1a5a: mov r4,r8`, `1a62: mov r5,r11`, `1a68: mov r6,r13`, `1a5e: mov r7,r10`; then packed into a 20-byte message at `1a9c: mov.l r8,@r14` / `1a9e` / `1aa0` / `1aa2` and shipped with `devctl(fd, 0xc0140500, &msg, 20)`. Frame 0x14 + 8 pushes ⇒ an argument 5 would be at `r14+52`, untouched. | HIGH |
| `lmgrUnregisterDisplayable` | 1 | 1 | **MATCH** | `int lmgrUnregisterDisplayable(int id)` | `1e06: mov.l r4,@r14` (only incoming input; the rest of the message is computed). 4-byte payload (`1e3e: mov #4,r7`, cmd 0x80040501). | HIGH |
| `lmgrGetVfb` | 2 | 2 | **MATCH** | `int lmgrGetVfb(int cid, int out[3])` | `1f32: mov r4,r8`, `1f36: mov r5,r9`; arg2 is written as exactly three dwords: `1fc6: mov.l r1,@(4,r9)`, `1fcc: mov.l r0,@r9`, `1fd2: mov.l r1,@(8,r9)` from a 16-byte reply (`1fac: mov #16,r7`, cmd 0xc0100503). Returns 0, or 0xffff if reply[0] == -1. | HIGH |
| `lmgrUpdateVfb` | 1 | 1 | **MATCH** | `int lmgrUpdateVfb(int cid)` | `203a: mov.l r4,@r14` and nothing else incoming; 4-byte payload (`2080: mov #4,r7`, cmd 0x80040504). | HIGH |
| `lmgrShowDisplayables` | 3 | 3 | **MATCH** | `int lmgrShowDisplayables(int *ids, int count, int filter)` | `1b3e: mov.l r4,@r14` (the id array — walked 4 bytes at a time, `1ba4: mov.l @r8,r4`), `1b40: mov.l r5,@(4,r14)` (count — used as the malloc size via `1b68: shll2 r4` then `1b60`-path), `1b22: mov r6,r9` (filter — compared against each entry's query result at `1ba6: cmp/eq r0,r9`). r7 appears once, as a write: `1d10: mov r10,r7`. Frame 0x14 + 8 pushes ⇒ an argument 4 would be at `r14+52`, untouched. | HIGH |

**Result: 24 of 24 argument counts MATCH. There is no mismatch in either direction.**
The dangerous direction (callee reads an argument we never set) does not occur anywhere in
this set, and neither does the harmless direction (we pass extras the callee ignores).

### Caller-side corroboration (independent of the frame arithmetic)

The layermanager client is the only shipped consumer of this API. Its import table
resolves to 40 symbols; four of our declarations can therefore be checked from the
**caller's** side as well, and all four agree with the table above:

* `gf_dev_attach` at `0x1740`: `1738: mov r0,r4 / 173c: add #4,r4 / 173e: mov #0,r5 /
  173a: mov r0,r6 / 1742: add #8,r6` → `gf_dev_attach(&obj[1], NULL, &obj[2])`, **3 args**.
* `gf_display_attach` at `0x177e`: `1776: mov r10,r4 / 177a: add #44,r4` (out),
  `1778: mov.l @(4,r9),r5` (dev), `177c: mov r13,r6` (index), `1780: mov #0,r7` (info),
  **4 args**.
* `gf_dev_detach` at `0x1952` and `gf_display_detach` at `0x1946`: a single `r4` load
  (`mov.l @(4,r8),r4` / `mov.l @(16,r13),r4`), **1 arg** each.
* `gf_layer_attach` at `0x179c`: `r4 = &obj[13]`, `r5 = *(disp+44)`, `r6 = 0`,
  `r7 = 3` — the 4-arg form documented in §2.

### Corrections we must make, ordered by danger

**No argument-count correction is required.** The list below is the residual delta
between "matches the binary" and "is actually correct", most consequential first.

1. **`gf_surface_get_info` return value is the out-pointer, not a status.**
   `12d46: mov r5,r0` is the only write to `r0` in the whole function
   (`12f52` epilogue reloads `r12`/`r14`/`pr` only), so it always returns its own
   second argument — never NULL, never 0. Our declared return type is right; the two
   **call sites** are not: `qnx_backend.c:152` `if (gf_surface_get_info(h, &info))` is
   unconditionally true (dead "get_info failed" branch), and `qnx_backend.c:301`
   `if (!gf_surface_get_info(handle, &info))` is unconditionally false (dead failure
   branch). Both currently "work", but the validation path we think exists does not.
   Fix: ignore the return value, or test the output struct instead.
2. **`gf_dev_attach`'s 2nd argument is a device-slot count, not a name.**
   `d788: mov #63,r1 / d78a: cmp/hi r1,r13 / d78c: bt 0xd816` bounds it to ≤ 63, and
   the value is then counted down in the probe loop (`d7c2: mov r13,r8` …
   `d7e0: add #-1,r8`). Our `(const char *)0` passes the same bit pattern as `0u`, so
   behaviour is unchanged — but the type is a lie. Fix: `unsigned max_devs`.
3. **`gf_context_set_fgcolor` returns the previous colour**, not `void`:
   `6c28: mov r7,r0` with `r7` loaded from ctx+0xfc at `6c08`, and `6c0a: cmp/eq r5,r7`
   guarding the store. Harmless as declared; the value is free if we ever want it.
4. **`gf_surface_attach` arg7 is a pointer to a 4-byte header, not an opaque blob.**
   `129a6: mov.l @(60,r14),r4` hands it to the allocator at `0x122c0`, which NULL-tests it
   and then reads `arg[0..3]` byte-wise as an LE dword: `122e0: mov.b @r1+,r2` …
   `12302: or r2,r8`, then `calloc(1, (n<<2) + 0x90)`. Our NULL is the supported
   "no extra words" case; a non-NULL pointer must point at 4 readable bytes.
   Same function: arg5 is stored at surf+24 (`129ce: mov.l r1,@(24,r9)`), while surf+104
   is `dev+0x190` computed from a *local* (`12a02`–`12a06`), not from an argument — do
   not read that as a 10th parameter.
5. **The two `lmgr*` component calls are tail-call shells.** `lmgrComponentConnect` /
   `lmgrComponentDisconnect` contain no logic at all (`1a10`/`1a24: braf r1` to 0x160c /
   0x18bc). Declaring them `int (void)` is correct *and* safe, but anyone tempted to add
   parameters should know they would be silently forwarded and ignored by the callee —
   the real implementations read no register arguments.

---

## Call-site defects found while verifying (static, PROVEN)

The 24 live declarations **all match** (0 mismatches, 0 in either dangerous
direction — see the verification section above). Two *type* observations did
turn up, and one of them is a real logic defect in code that has already run on
the car.

### 1. `gf_surface_get_info` returns its out-pointer, and we branch on it as a status

The body is decisive (`0x12d40`):

```
12d46: mov r5,r0      ; r0 = second argument (the info pointer)
12d4e: mov.b r1,@r0   ; ...and the info is written through it
```

It behaves like `memcpy`: the return value is the destination, not a success
flag. Our declaration of the *return type* is right, but both call sites
(`out/gfx/qnx_backend.c`) treat it as a status:

| line | code | real behaviour |
|---|---|---|
| `:152` | `if (gf_surface_get_info(h, &info)) fprintf(...)` | always true — the `get_info failed` branch is **dead** |
| `:301` | `if (!gf_surface_get_info(handle, &info)) { free; return -1; }` | always false — the failure path is **never taken** |

Consequence: none observed, because the struct is filled either way. But a
surface-info failure would be silently ignored, and the diagnostic at `:152`
would print whatever was left in the buffer. This is exactly the class of defect
that "works" on the car and is invisible in a log. Fix when code changes resume;
not urgent, and not a reason to touch anything now.

### 2. `gf_dev_attach`'s second argument — unresolved, but moot for us

A verification pass read `d788: cmp/hi #63` as evidence that the second argument
is a device-slot count rather than the device *name*. That conflicts with QNX's
documented `gf_dev_attach(gf_dev_t **dev, const char *name, gf_dev_info_t *info)`
and with nothing we can check, because **we pass `(const char *)0`** at
`qnx_backend.c:362` — NULL means "default device" under either reading. Argument
count (3) is confirmed. Treat the type as **undetermined**; we are unaffected
while we keep passing NULL.

### 3. The one stack-argument case we could have got wrong, and didn't

`gf_surface_attach` at 9 arguments was the suspicious one (QNX's documented
shape is shorter). Verified exact: args 5-9 arrive at `r14+52`, `+56`, `+60`,
`+64`, `+68`. `gf_draw_blit2` likewise 9/9 (arg 5 at `r14+96`, then 100/104/108/112,
nothing at 116), and `gf_draw_rect` 5/5 with arg 5 read at `8dae` before the clamp
store at `8ea2`.

---

## `lmgrSetOpacity` — recovered prototype (layermanager client)

Date: 2026-12-16. Static only; nothing was executed on the unit.
Library: `private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/libproject_qnxapp_collect_srvlayermanager_client.so`
(read-only). Toolchain: container image `bmw-cic-sh4-sdk:qnx632`,
`sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4 --adjust-vma=0x2214`.

**Why this pass exists.** This call sits in the hand-back path of the plane probe.
A wrong argument count on SH-4 does not fail loudly — it silently reads whatever
was left in a register and ships it to the driver. It had never been disassembled
before this date; every prototype of it in our tree was a guess.

```
int lmgrSetOpacity(int cid, int opacity, int reserved);
/* 3 arguments. cid = displayable id (NOT a gf_layer index).
   opacity is clamped by the callee to 0..255.
   reserved is shipped verbatim; its meaning is UNKNOWN -- pass 0.
   Returns 0 = OK, 3 = send/receive error, 4 = layermanager not connected,
   5 = "cid is special, ignored" (nothing was sent). */
```

### Method

* `./probes/elf_exports.py <lib> --grep lmgr` gives `lmgrSetOpacity` at **`0x2214`**;
  the next exported symbol is `lmgrSetDestinationViewport` at `0x22bc`, so the
  function extent is **`0xa8` = 168 bytes**.
* The first `PT_LOAD` has `vaddr == file offset`, so the file offset equals the
  address. Disassembly with the literal pool visible (a pool word decodes as
  plausible-looking code — that is the classic way to invent a phantom argument).
* `DT_PLTGOT` in `PT_DYNAMIC` is **`0x525c`**, which is exactly the `r12` the
  prologue computes (`mova` + `mov.l 0x229c,r12 ! 0x2fc0` at `2228`), so every
  `bsrf` target resolves: `stub → mov.l <disp>,r0 → GOT[0x525c + disp] → DT_RELA
  symbol`. Resolved for this function: `pthread_getspecific`, `hb_slogf_info`,
  `sendReceiveCtrl` (plus one internal helper at `0x157c`).

### The body, in full

```
2214: mov.l r8,@-r15            ; 7 pushes: r8 r9 r10 r11 r12 r14 pr  = 28 B
2216: mova 0x229c,r0 / 2228: mov.l 0x229c,r12 ! 0x2fc0 / 222e: add r0,r12   ; r12 = GOT
221a: mov r5,r8                 ; arg2 -> r8
221e: mov r4,r9                 ; arg1 -> r9
2222: mov r6,r11                ; arg3 -> r11
2232: add #-12,r15 / 2234: mov r15,r14                                      ; frame 12 B
2236: bsrf -> pthread_getspecific(GOT[0xc4])      ; per-thread connection object
223e: bsrf -> 0x157c(arg1)                        ; "is this cid special?" helper
2242: tst r0,r0 / 2244: bt.s 0x2256               ; 0 -> proceed, else:
224e: bsrf -> hb_slogf_info(fmt@0x3c08, arg1)     ; "lmgrSetOpacity/...: cid %d is special, ignored"
2252: bra 0x2286 / 2254: mov #5,r0                ; return 5
2256: mov.w 0x229a,r1 ! 0xff / 2258: cmp/hi r1,r8 / 225c: mov r1,r8   ; opacity = min(opacity,255)
225e: tst r10,r10 / 2260: mov.l r9,@r14 / 2262: mov.l r8,@(4,r14) / 2266: mov.l r11,@(8,r14)
2264: bt.s 0x2270 / 2270: bra 0x2286 / 2272: mov #4,r0               ; no connection -> 4
2268: mov.l @r10,r0 / 226a: cmp/eq #-1,r0 / 226c: bf.s 0x2274 / 226e: mov r0,r4
2276: mov.l 0x22b8,r5 ! 0x800c0509        ; command: 12-byte payload, class 5, subcommand 9
2278: mov r14,r6 / 227c: mov #12,r7
227a: bsrf -> sendReceiveCtrl(fd, 0x800c0509, {cid,opacity,reserved}, 12)
227e: tst r0,r0 / 2280: bt.s 0x2286 / 2282: mov #3,r0 / 2284: mov #0,r0
2296: rts
```

**Argument count = 3, PROVEN.** `r4`, `r5` and `r6` are each captured in the
prologue (`221e`, `221a`, `2222`). `r7` is **written before it is read**
(`227c: mov #12,r7` in the call's delay slot), so it is not an argument. With 7
pushes and a 12-byte frame, `r14` sits 40 bytes below the entry stack pointer, so
a 5th argument would be read at `r14+0x28`; **nothing at or above `r14+0x28` is
read** — the only frame accesses are the three stores at `2260`/`2262`/`2266`.
There is no 4th and no 5th argument.

**`sendReceiveCtrl` returns a boolean** (`0` = no reply/timeout, `1` = reply), which
is why the wrapper maps `r0 == 0` to its own error code `3` and `r0 != 0` to `0`.
`rc == 0` therefore means success, consistent with `lmgrUnregisterDisplayable(301)`
returning 0 when it works on the unit.

### Argument 1 is a displayable cid, not a layer index

Three independent proofs:

1. The library's own log string at `0x3c08` is
   `lmgrSetOpacity/PLayermanagerClientQnx.c: cid %d is special, ignored`, and it
   is called with `arg1`.
2. The 12-byte payload is `{arg1, min(arg2,255), arg3}` — the same
   `{cid, a, b}` layout as the other class-5 messages (`lmgrResizeDisplayable`
   sends `{cid,w,h}` with `0x800c0502`).
3. `arg1` goes through the same "special cid" helper that
   `lmgrUnregisterDisplayable` / `lmgrResizeDisplayable` / `lmgrGetVfb` use, and
   the special set there is `{0x200, 0x201, 0x210, 0x211}`.

**Safety property, PROVEN:** the special ids are the HMI's own displayables, and
`lmgrSetOpacity` **refuses them with rc 5 before any devctl happens**. The call
cannot dim the HMI's own overlay through this path even if we asked it to.

### Caller-side corroboration: the shipped HMI uses all three arguments

`HmiMain` (carved from `private/dumps/flash-20261215/fs0p2.img` at `0x02989000`, extent
`0x12b23a0`) calls `lmgrSetOpacity` at three sites. At the layer stepper:

```
08aed7a8: r1 = r14+116 / 8aed7ae: mov.b @(r0,r8),r5   ; alpha = per-displayable byte array[i]
08aed7b0: mov.l @r9,r4                                ; r4 = displayable handle[i]
08aed7b2: extu.b r5,r5
08aed7b4: mov.l 0x8aed868,r1 / 8aed7b6: bsrf r1 => lmgrSetOpacity
08aed7b8: mov.l @(16,r11),r6                          ; arg3 = a 32-bit field of the manager object
```

So a shipped binary really does pass three arguments, and the third one is a
scalar **out of the HMI's own object**, not padding. **The same field is handed to
`lmgrShowDisplayables` as its third argument** (`8aed71e/8aed722`), where the
client compares it against a 0/1 helper result (`1ba2..1ba6`), i.e. that argument
is a small boolean flag in the shipped usage. `arg3` is therefore a small,
flag-like scalar — **definitely not a pointer** (it is shipped across a `devctl`
boundary into another address space, where a pointer would be meaningless).

### The one thing this pass could NOT establish

**`reserved`'s meaning for `lmgrSetOpacity`.** No header, no second variant of the
library, no server binary in any dump (the resource manager is not in
`fs0p2.img`; a byte search for the command constant `0x800c0509` finds exactly one
hit, inside this client library), and no caller whose intent is legible. What is
proven is the message shape and that the value is small and scalar. **0 is passed
by our code, everywhere, and that is an INFERRED choice, not a recovered fact.**
Tracked as `F5` in `LEDGER.md`.

### Declarations and tooling

* `prototypes-recovered.json` now carries `lmgrSetOpacity` with `args: 3`, so
  `probes/decl-check.py` checks every declaration of it in `out/gfx/`.
  Same pass added `gf_vcap_bind_to_layer` (2), `gf_layer_enable` (1) and
  `gf_layer_disable` (1), all already proven in §1/§2 above.
* Re-run the check with `python3 probes/decl-check.py` — it must report
  `mismatches: 0`.

---

## Addendum 2026-12-17 — `gf_surface_create`, `gf_draw_blitscaled`, `gf_draw_finish`

Recovered for the fast-canvas work (`LEDGER` B27). Source: the unit's
`private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/libgf.so.1` (section headers stripped;
addresses from `readelf -D -s`; text file offset == vaddr), disassembled with
`sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4 -EL`. Caller side: `HmiMain`
call sites from the existing PLT map (`$TMPDIR/opencode/hmivideo/plt_callsite_counts.txt`).

| function | addr | args | prototype | evidence | conf. |
|---|---|---|---|---|---|
| `gf_surface_create` | 0x12440 | **7** | `int gf_surface_create(void **out, void *dev, int w, int h, unsigned format, const void *palette, unsigned flags)` | frame 28 + 8 pushes ⇒ arg5 at `r14+60`: `12462 mov.l @(60,r14),r13` (format → same lookup helper as `gf_surface_attach`), `12534 @(64)` = palette, `@(68)` = flags (bits 0x1/0x2/0x4/0x8/0x10/0x20/0x40 each tested); nothing at `@72`. `*out` written at `125dc`. | HIGH |
| `gf_draw_blitscaled` | 0x96c0 | **11** | `int gf_draw_blitscaled(void *ctx, void *src, void *dst, int sx1, int sy1, int sx2, int sy2, int dx1, int dy1, int dx2, int dy2)` | frame 24 + 8 pushes ⇒ arg5 at `r14+56`; reads `@56..@80` (7 stack args). Returns **7** if `sx1>sx2`, `sy1>sy2`, `dx1>dx2` or `dy1>dy2` ⇒ **inclusive corners**. `src`/`dst` NULL ⇒ the context's surface (`ctx+0x114`). Clips dst against the context clip rect, then dispatches to the driver's scaled-blit hook with all 11 values. Error 11 path when not inside `gf_draw_begin`. | HIGH |
| `gf_draw_finish` | 0x9a40 | **1** | `int gf_draw_finish(void *ctx)` | only `r4` read; no stack reads; no-op unless inside `gf_draw_begin` (`ctx+0xf4` sign test), then calls the driver wait hook. | HIGH |

**Caller-side corroboration (PROVEN, instructions read):**
* `HmiMain` 0x8aef542: `gf_draw_blitscaled(ctx, surf, NULL, 0, 0, sw, sh, x, y, x+w-1, y+h-1)` — 28 bytes of stack args (7), `dst = NULL`, `x+w-1` arithmetic confirms inclusive corners.
* `HmiMain` makes 6 `gf_surface_create` calls (0x8aeebf8 … 0x8aef6c8), all with 12 bytes of stack args (format, palette, flags), **palette always 0**, **flags ∈ {0, 2, 8, 64}**, formats include 8, 0x1510 and runtime values.

**Flag names — INFERRED** (QNX GF public naming, matched by bit position only):
0x1 alpha-map, 0x2 CPU-fast-access, 0x4 CPU-linear-accessible, 0x8 phys-contig,
0x10 shareable, 0x20 2D-accessible, 0x40 3D-accessible. Not verified on the unit.

**Driver side (PROVEN strings, semantics INFERRED):** `devg-carmine.so` contains
`carmine_ctx_scaled_blit`, `carmine_dmac_memcpy`, `carmine_dmac_transfer` and
`ffb_core_blit2` / `ffb_ctx_scaled_blit` (`ffb` = the generic software path). The
Carmine is a PCI GPU with 128 MB of its own VRAM
(`carmine-l6-7534-1280x480.conf`: `vsize=0x8000000`, 11 memzones, zone 1 = 34 MB
layermanager). The working theory for the 1.1 s present cost is that a `blit2` from a
**host-memory** source falls to the software path; `p_bench` v2 phases B/G/H test it.

Declarations: added to `prototypes-recovered.json`; `probes/decl-check.py` → `mismatches: 0`.

## Addendum 2026-12-17 (b) — six more layermanager client prototypes, from the client and server code

Recovered from `liblmgr` client code, cross-checked against the **layermanager server's** log strings
(extracted from the boot IFS in `fs0p2.img`, see `analysis/README.md`) and against HmiMain and navigation call sites.
Full evidence: `LMGR-SERVER-FINDINGS.md` §1. Machine-readable: `prototypes-recovered.json`. All **PROVEN** (static).

| Prototype | devctl | Payload |
|---|---|---|
| `int lmgrLockDisplay(int display)` | 0x80040507 | {display} 4 B |
| `int lmgrUnlockDisplay(int display)` | 0x80040508 | {display} 4 B |
| `int lmgrSetSourceViewport(int cid, int x, int y, int w, int h)` | 0x8014050b | 20 B |
| `int lmgrSetDestinationViewport(int cid, int x, int y, int w, int h, int display)` | 0x8018050a | 24 B |
| `int lmgrResizeDisplayable(int cid, int w, int h)` | 0x800c0502 | 12 B |
| `int lmgrGetDimension(int cid, int *wh)` | 0xc00c050c | in/out; rc 6 if `wh` is NULL |

- Return codes: 0 ok, 3 send/receive failed, 4 not connected (the connection is per thread), 5 special cid, 6 NULL out-pointer (`lmgrGetDimension`).
- The client waits up to 300 s for a reply.
- **Correction to the `lmgrSetOpacity` section above:** the "special cid" refusal (rc 5 for 0x200/0x201/0x210/0x211) applies **only when `LMGR_ASN=1`** is set in the environment.
- **The third argument of `lmgrSetOpacity` and of `lmgrShowDisplayables` is the display number** (server log strings, PROVEN). Passing 0 is correct; this closes LEDGER F5.
- Behaviour (INFERRED from the server code, not run): Lock is one global batch-commit flag. While it is set, every client's `UpdateVfb` waits without a reply until unlock. Viewports crop/pan; they do not scale. Summary in `DISPLAY-PERFORMANCE.md` §4.

### Correction 2026-12-18 — `gf_layer_query` output size (row `gf_layer_query`, table "out-buffer sizes")
- **Wrong:** "`iod_layer_query` … writes 4 bytes through it". The `mov.b r0,@r8` read was one store, not the whole output.
- **Correct (PROVEN under emulation, car `libgf.so.1` + car `io-display`, `emu/m3-notes/sm501.md`):**
  the call fills at least 21 words: `[0]` gf format, `[1]` caps, `[7..10]` src max, `[11]` dst max height,
  `[12]` dst max width, `[13..18]` = 1. The driver-side `disp_layer_query_t` is 120 bytes. A 4-byte buffer
  overwrote the caller's stack in `emu/m3/m3gf.c`. **Pass ≥ 128 bytes.**
- Impact: none on the car. No code of ours calls `gf_layer_query` (`grep` over `out/`, `probes/`, `tests/`).
- Also PROVEN in the same work: `gf_layer_set_surfaces` reaches the driver as `layer_set_surface(…, count, surfaces**)`.
  The 5th argument is an array of surface pointers. The driver's `disp_surface_t` in this ABI is 88 bytes with a
  64-bit paddr at +16. The SDK's 6.3.0 header layout (52 bytes, 32-bit paddr) does not apply to the car's GF generation.
