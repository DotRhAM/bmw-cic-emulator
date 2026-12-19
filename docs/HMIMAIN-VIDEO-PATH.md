# HmiMain — carve, build identity, and the real video/layer control path

Static analysis only. Target image: `private/dumps/flash-20261215/fs0p2.img` (78,643,200 B, read-only).
Scratch: `$TMPDIR/opencode/hmivideo/` (`HmiMain.elf`, `CicHighEceUsaSecond.elf`, `lmgr_client.elf`,
scanners `calls.py`, `gotcalls.py`, `dis2.py`, `whocalls.py`, `count2.py`).

Labels: **PROVEN** = the instruction/byte was read. **INFERRED** = reasoning beyond what was read.

---

## 1. Carve result

### 1.1 HmiMain

| property | value |
|---|---|
| image offset | **`0x02989000`** (43,552,768) |
| exact ELF extent | **`0x12b23a0`** = **19,604,384 B** |
| file size in `CIC-DUMP-FORENSIC-REVIEW.md` §3.2 | 19,611,648 B = **`0x12b4000`** = extent rounded *up* to 16 KiB |
| tail after extent | 7,264 B, **all zero** (verified byte-count = 0) |
| `e_type` / `e_machine` / class | 2 (EXEC) / 42 (SH-4) / ELF32 LE |
| `e_entry` | `0x081f3a40` (immediately past the PLT, which ends at `0x081f3a38`) |
| program headers | 5 (`PT_PHDR`, `PT_INTERP` = `/usr/lib/ldqnx.so.2`, 2×`PT_LOAD`, `PT_DYNAMIC`) |
| base `p_vaddr` | `0x08040000`, `PT_LOAD[0]` = `0x08040000+18,061,604`, `PT_LOAD[1]` = `0x0917a924+1,542,780` |
| section headers | **none** (`e_shoff = 0`, `e_shnum = 0`) — everything below comes from `PT_DYNAMIC` |
| dynsym | **20,132 named symbols**, `.hash` `nchain` = 20,133 (incl. the null entry) — matches the review's "20,133" |
| sha256 (carve of 19,611,648 B) | `1fcecdc9c62cfaffe6b9d22ee72fe5d9c44a38e7f238fb1c08a080d740b9a976` |

A previous session's carve `$TMPDIR/opencode/carve/x/033_0x2989000.elf` is **19,604,384 B** — i.e. the
exact extent, not the 16 KiB-rounded size. The two files are the same bytes for the first 19,604,384
(`cmp` fails only because the smaller file ends). So the 19,611,648 figure in the docs is the
**filesystem allocation size** (16 KiB block rounding), not an ELF extent — *not* evidence of a
different build. **PROVEN**

### 1.2 DT_NEEDED cross-check (`probes/elf_exports.py --needed`)

Read straight out of `PT_DYNAMIC` on the section-header-less carve. Output, verbatim:

```
SONAME: (none)
NEEDED: libBMWOTFapi.so.2
NEEDED: libproject_qnxapp_collect_srvlayermanager_client.so
NEEDED: libCoreFramework.A.so
NEEDED: libAppFramework.A.so
NEEDED: libhmibidi.so
NEEDED: libsocket.so.2
NEEDED: libm.so.2
NEEDED: libgf.so.1
NEEDED: libecpp-ne.so.4
NEEDED: libc.so.2
```

**Exact match, same order, 10/10.** No difference to report ⇒ the forensic review's copy and this
carve are the same *dependency build* (they are in fact the same file). **PROVEN**

### 1.3 CicHighEceUsaSecond (bonus carve)

| property | value |
|---|---|
| image offset | **`0x0056d000`** |
| exact extent | `0x20f22fc` = 34,546,428 B → 16 KiB-rounded = **34,553,856 B** (the review's figure) |
| entry / phnum / NEEDED | `0x080599e0`, 5 phdrs, **25** DT_NEEDED (starts `libm.so.2, libsocket.so.2, libasound.so.2, libgf.so.1, libimg.so.1, libGLES_CM.so.1, libhiddi.so.1…`) |
| sha256 (34,553,856 B carve) | `ee4d84888179c67359146cbc4f0bdc38369b1d980c280d471bbe4c07dbf06160` |

### 1.4 Build fingerprint

- **No `QNX_info` section** (section headers stripped entirely, so the `NAME=/DATE=/VERSION=` block,
  where present, is not reachable; the review already notes it was stripped from `HmiMain`). **PROVEN**
- **No `.comment`**, hence no GCC stamp. `.GCC.command.line` absent (review §4.2, consistent with our
  scan: zero hits). **PROVEN**
- **No firewall build id**: string scan of all 180,907 strings finds **no** `9283417A`, no `M12162A`,
  no `VERSION=`, no `sccs`/`@(#)`/`%Z%`. **PROVEN**
- What *is* present is source-file evidence: `misc/CGMTPQNXChannelClient.cpp`,
  `CGMTPQNXChannelClient::sendMsg(): …`, OTF instrumentation symbols
  (`OTF_trace`, `OTF_CppScopeEntry`, `_ZN15OTF_CppScopeUse…`), and BMW-namespace C++
  (`__OTFHmiMain_*`, `CPxyVideoSink`, `CIba*`). The binary is an **OTF-instrumented build**. **PROVEN**
- Linkage evidence that it is the same product generation as 9283417A: identical 10-entry NEEDED list,
  20,132 dynsyms, and the presence of every `CPxy*`/`CIba*` vtable the blueprint references. **PROVEN**

### 1.5 FINDING — the blueprint's `HmiMain` addresses do **not** land on functions in this carve

This matters more than the build id, because the plugin calls raw addresses.

| blueprint address | what is actually there |
|---|---|
| `0x08ce48e0` "SetSource(sink+0xc80,int,uchar)" | **mid-function**, 0x54 bytes before the real entry at `0x08ce4934`; the bytes at `0x08ce48e0` are `d113` (`mov.l @(0x4c,pc),r1`, literal `0xff52839a`) + `0103` (`bsrf r1`) — a bsrf hitting a negative displacement, i.e. not a callable entry |
| `0x08af0210` "vt[14] SetAlpha" | **mid-function** (`mov r4,r8`, inside the function that starts at `0x08af01f4`; its epilogue returns at `0x08af0220`) |
| `0x08aec82c` "layer-manager getter" | **middle of an instruction pair**, decodes to garbage (`0xff52839a`-style) |
| `0x08ae34e4` "layer toolkit factory" | **inside a data/literal region or mid-function**, not a prologue |
| `0x09227ab4` "vtable `CPxyVideoSink::CStartVideo`" | that address is *data*, but the class's real vtable is **`0x09228288`** (`_ZTVN13CPxyVideoSink11CStartVideoE` is an exported symbol) |
| `0x08d1ae64` "object-still-valid predicate" | it is the `rts` of the *preceding* function (`0x000b` in the low half-word) — an epilogue, not an entry |

Conclusion: **calling these addresses in this binary would land in the middle of unrelated code.**
Either (a) this `fs0p2` copy is not the build the address list was derived from (note the review's own
warning that `fs0p2` is the *fallback* variant, not the live `/usr`), or (b) the address table was
transcribed with an offset error. Either way, **the addresses in `AA-INTEGRATION-BLUEPRINT.md` §3.1/§3.2
must be re-derived for this carve before use**; the `iba_sig_ok` 32-byte fingerprint check would be
the right guard, but we cannot run it without `AA/src/plugin/iba_profiles.h`. **INFERRED** (the lack of
a matching entry point is PROVEN; the *reason* is inferred).

Everything below is therefore done **structurally**, not by trusting those addresses.

---

## 2. Method (so the numbers can be audited)

`HmiMain` is section-header-less and OTF-instrumented, so `objdump -d` on the ELF is useless and naive
"scan for `jsr`" is polluted by data. Three independent, reproducible mechanisms were used:

1. **Complete PLT reconstruction.** `DT_JMPREL` has **396** `R_SH_JMP_SLOT` entries
   (`DT_PLTRELSZ=4752`, RELA, `DT_PLTGOT=0x09260d94`). The single PLT lives at
   **`0x81f0ee8 + i*0x1c`** (contiguous, 396 entries, one per import; verified by matching each stub's
   GOT literal to the JMPREL slot). This gives **address ⇒ imported symbol** for the whole binary.
2. **Call-idiom scanners** over both `PT_LOAD` ranges, resolving the SH4 PIC call shapes that this
   binary actually uses:
   - `mov.l L,rN ; bsrf rN` with `target = addr+4+mem[L]` (the dominant form — the linker encoded
     PLT distances as displacements, so *stub addresses never appear literally*),
   - `mov.l L,rN ; jsr @rN` with `target = mem[L]`,
   - `mova L,r0 ; mov.l L,r12 ; add r0,r12` → GOT base, then `mov.l @(r0,r12),rN / mov.l @(disp,r12),rN`.
   Together these resolved **38,255 import call sites across 352 distinct imports** of the 396 in the
   PLT (the other 44 are imported-but-never-called).
3. **Targeted `objdump`** (`sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4 --adjust-vma=…`) on
   byte ranges only — never the whole 19 MB — with literal/string/call annotation (`dis2.py`).

Sanity anchors: `memcpy` 92 sites, `_ZdlPv` 98, `strlen` 71, `open` 4, `close` 5 — plausible for a
19 MB C++ HMI. The one `devctl` site resolves to the `devctl` stub; the two `MsgSend_r` sites resolve to
the `MsgSend_r` stub.

---

## 3. Answers

### Q1 — Does HmiMain call the `lmgr*` client functions, or bypass them with `devctl()`?

**It calls the `lmgr*` client functions. It does not use `devctl()` for anything display-related — in
fact `HmiMain` contains exactly ONE `devctl()` call in 19.6 MB, and it is a `/proc` query.**

All 13 imported `lmgr*` symbols are called (complete census):

| import | call sites |
|---|---|
| `lmgrComponentConnect` | 1 → `0x8aec540` |
| `lmgrRegisterDisplayable` | 1 → `0x8aec5a8` |
| `lmgrUnregisterDisplayable` | 3 → `0x8aec286`, `0x8aec366`, `0x8aed800` |
| `lmgrGetVfb` | 1 → `0x8aec9ee` |
| `lmgrUpdateVfb` | 1 → `0x8aecb9e` |
| `lmgrLockDisplay` / `lmgrUnlockDisplay` | 1 → `0x8aece86` / `0x8aece90` |
| `lmgrHMIConnect` | 1 → `0x8aed4b8` |
| `lmgrHMIDisconnect` | 2 → `0x8aed51a`, `0x8aed55a` |
| `lmgrSetSourceViewport` | 1 → `0x8aed37e` |
| `lmgrSetDestinationViewport` | 1 → `0x8aed448` |
| `lmgrShowDisplayables` | 1 → `0x8aed722` |
| `lmgrSetOpacity` | 3 → `0x8aed1cc`, `0x8aed474`, `0x8aed7b6` |

All 13 sit inside **one contiguous module, `0x8aec2xx – 0x8aed8xx`** — the HMI's display/layer
abstraction (it also owns every `gf_draw_*`/`gf_context_*`/`gf_display_attach` call: see the
region census in §2/§3). No exported symbol covers this range, so its class names are stripped/local.

The single `devctl` call — the whole story, **PROVEN**:

```
0821ef6c:  bsrf r1  => CALL sprintf      ; r4 = static buf @0x09275138, r5 = fmt @0x08fe3ed4
                                          ; fmt = "/proc/%s/as"
0821ef76:  bsrf r1  => CALL open         ; open("/proc/<name>/as", O_RDONLY)
0821ef82:  cmp/eq #-1,r0 ; bt 0x821efa0   ; fd == -1 -> error path
0821ef8c:  mov r2,r4                      ; r4 = fd
0821ef8e:  mov.l 0x821f074,r5  ! 0x41100801     ; <-- devctl command
0821ef90:  mov.l 0x821f078,r6  ! 0x00015364 + r12 ; r6 = static data @0x092760f8
0821ef92:  mov.w 0x821f00c,r7  ! 0x110            ; r7 = 272
0821ef96:  bsrf r1  => CALL devctl
```

`0x41100801 = 0x40000000(_IOTF) | (0x110<<16) | (8<<8) | 1` → **class 8 = `DCMD_PROC`, subcmd 1 =
`DCMD_PROC_MAPINFO`, 272-byte payload** — the standard QNX "enumerate this process's address-space
mapping" call on `/proc/<pid>/as`, run once at init. It has nothing to do with video, display, audio,
or the layer manager. **PROVEN** (value and call shape) / **INFERRED** (it is a self/diagnostic scan;
the `%s` name is filled from a runtime process name).

Paths/descriptors opened before any `devctl`: only `open("/proc/%s/as", O_RDONLY)`. The other 3 `open`
sites in the binary (`0x8d6c9f8`, `0x8d75c00`, `0x8d767e6`) are generic file/log helpers in the
`0x8d6b–0x8d76` utility block (they take their path from a struct field, not a literal) — none is a
display or `/dev/ipc` node. **PROVEN** (no literal device path at those sites)

Concrete negative evidence for the video code: the whole **`CPxyVideoSink` / `CPxyVideoConnectionMaster`
implementation region `0x8ce0000 – 0x8ce7000` calls NO import** except `operator new/delete`,
`__dynamic_cast` and `_Znaj/_ZdaPv` — i.e. it is pure local model/property code. No `devctl`, no
`lmgr*`, no `gf_*`, no `MsgSend*`.

### Q2 — Does HmiMain import or call `gf_vcap_*`?

**No. Not imported, not called, not present as a string — proven at the linker level, not just by strings:**

- The PLT/JMPREL table is **completely enumerated** (all 396 entries, `DT_PLTRELSZ=4752`, RELA size 12).
  **Zero** entries contain `vcap`. There is therefore **no PLT stub** through which `gf_vcap_*` could be
  called — a PLT-level negative, which is stronger than a string scan. **PROVEN**
- `strings` over the whole 19.6 MB: **0 hits** for `gf_vcap`. **PROVEN**
- The 31 `libgf` imports HmiMain actually uses are all `gf_dev_*`, `gf_display_attach`,
  `gf_surface_*`, `gf_context_*`, `gf_draw_*` (full list in `$TMPDIR/opencode/hmivideo/bsrf_sites.txt`).
- Note `libgf.so.1` itself is **not in `fs0p2`** (0 files with `SONAME=libgf.so.1`; HmiMain's NEEDED entry
  is unresolved in this dump), so the `gf_*` import targets came from the live `/lib` at run time.

### Q3 — What actually selects the video source and composites the video layer?

Two **separate** mechanisms, and neither is a `devctl` from `HmiMain`:

**(a) Layer visibility / position / alpha / composition = `lmgr*` client → graphics driver `devctl`. PROVEN**

`HmiMain`'s layer stepper (`0x8aed…`) is textbook:

```
08aed6fe:  mov #27,r1 ; cmp/gt r1,r11 ; bt 0x8aed708      ; i < 28  -> the manager's 28-entry table
08aed7a8:  r1 = r14+116                                    ; alpha bytes array (one byte per displayable)
08aed7ae:  mov.b @(r0,r8),r5                               ; alpha = alpha_array[i]
08aed7b0:  mov.l @r9,r4                                    ; r4 = displayable handle[i]
08aed7b6:  bsrf r1  => CALL lmgrSetOpacity                 ; lmgrSetOpacity(handle, alpha, word3)
...
08aed71a:  add #4,r4 ; mov r2,r5 ; mov.l @(r0,r10),r6
08aed722:  bsrf r1  => CALL lmgrShowDisplayables          ; lmgrShowDisplayables(list, count, arr)
```

and the registration path (`0x8aec4xx–0x8aec5a8`) does `gf_dev_select_zone` → `gf_display_attach` →
`lmgrComponentConnect` → picks a CID (`mov.w 0x8aec5e0,r1 ! 0x100` / `0x101`) → `lmgrRegisterDisplayable(cid, u16, u16, 2)`.
So HmiMain registers *its own* displayables by **CID** (256/257 in that branch; the video CID 28 lives in
the manager's table) and then only ever sets per-CID opacity and the show-list. **PROVEN**

The concrete syscall is in the client library, which **is** in the dump:
`libproject_qnxapp_collect_srvlayermanager_client.so` @ image `0x040f0000`, extent **17,184 B**
(`lmgr_client.elf` in scratch). Its imports prove what it is:

```
NEEDED: libgf.so.1, libc.so.2
UND: gf_dev_attach, gf_dev_detach, gf_display_attach/detach,
     gf_layer_attach/detach, gf_layer_enable/disable,
     gf_layer_set_dst_viewport, gf_layer_set_src_viewport, gf_layer_update_multi,
     devctl, close, getenv, getpid, ClockTime, TimerTimeout
```

It is a **libgf `gf_layer_*` client**, and it ships its per-layer control as `devctl` on the graphics
device. `lmgrSetOpacity` at `0x2214` (clamps the alpha first):

```
2214:  prologue; r12 = GOT
2256:  mov.w 0x229a,r1 ! 0xff ; cmp/hi r1,r8 ; bf ; mov r1,r8     ; alpha = min(alpha, 0xFF)
2260:  mov.l r9,@r14 ; mov.l r8,@(4,r14) ; mov.l r11,@(8,r14)     ; payload = {handle, alpha, word3}
2268:  mov.l @r10,r0 ; cmp/eq #-1,r0 ; mov r0,r4                   ; fd = *(ctrl handle)
2276:  mov.l 0x22b8,r5 ! 0x800c0509                                ; <-- devctl command
2278:  mov r14,r6 ; mov #12,r7                                     ; data, 12 bytes
227a:  bsrf r1  => devctl(fd, 0x800c0509, {handle,alpha,word3}, 12)
```

Three such commands exist in the library (each once), all 12-byte, class 5:

| value | site | used by |
|---|---|---|
| `0x800c0509` | `0x22b8` | `lmgrSetOpacity` (literal pool of that function) |
| `0x800c0502` | `0x1f28` | code block ending just before `lmgrGetVfb` (`0x1f2c`) |
| `0x800c0505` | `0x1da8` | code block ending just before `lmgrUnregisterDisplayable` (`0x1df0`) |

Decoding with QNX's `_DCMD_*` scheme (`size<<16 | class<<8 | subcmd`, bit 31 = direction):
`0x800c0509` = to-driver, **class 5, subcommand 9, 12-byte payload** — the graphics-driver's
"layer-manager control" class. Exact constant names are not in the SDK headers we hold, so the *class
name* is **INFERRED**; the *value, size and call shape* are **PROVEN**.

**(b) Video source / sink selection = the Pxy/IBA object model — no syscall inside `HmiMain`. PROVEN (negative)**

`CPxyVideoSink`, `CPxyVideoConnectionMaster` and their per-property command classes
(`CCurrentVideoSource`, `CStartVideo`, `CStopVideo`, `CVideoFormat`, …) are C++ **proxy objects** whose
vtables live in HmiMain (`_ZTV13CPxyVideoSink` @ `0x092284c0`, `_ZTV25CPxyVideoConnectionMaster` @
`0x09227ef0`, `_ZTVN13CPxyVideoSink19CCurrentVideoSourceE` @ `0x09228178`). Their methods only
manipulate local property records (`this+0x4c/0x50/0x80/0x70/0x74`, dirty/type bytes at `+8`) and call
the shared Pxy core at `0x8d1a000–0x8d1f300`, which itself calls **no IPC at all** (census of that
region: only `OTF_trace`, `memcpy/memset/memmove`, `new/delete`, `__dynamic_cast`).

The only QNX-IPC machinery *inside* HmiMain is `CGMTPQNXChannelClient` (source string
`misc/CGMTPQNXChannelClient.cpp`), which is `name_open(name,0)` twice (coids stored at `this+20/24`) plus
`MsgSend_r(coid, msg, 4, reply, 4)` with a `TimerTimeout` — but its **only** caller is the
`CSvcPlatformHB` area (`0x8d08272`, `0x8d084fa`, `0x8d08602`), i.e. the platform/BIOS service, **not**
the video or layer path.

Where the video request really goes: `HmiMain` marshals it into the BMW framework
(`bmw::Message`, `bmw::Variant`, `bmw::DataTableBase`, `CSvcFunctionProxy` — all imported from
`libCoreFramework.A.so` / `libAppFramework.A.so` / `libhmibidi.so`), and **none of those three
libraries exist in `fs0p2`** (0 files with those SONAMEs; only references). So the final transport for
a `SetSource`/`BuildVideoConnection` request is **outside this dump** and cannot be named from static
evidence here. Labelled **INFERRED**: it is a service request to the process that owns the video
hardware (the "Pxy"/IBA peer), not a local `devctl`, not `lmgr`, not `gf`.

### Q4 — Audio connection ids `0xC4` / `0x31` (brief)

Same object model as video: `CPxyConnectionMaster` (+ the `CPxy…` audio proxies) build a request whose
payload includes the **connection id**. Exhaustive scans show:
- no `devctl`, no `lmgr*`, no `gf_*`, no `MsgSend*` call anywhere in the connection-master region;
- neither `0xC4` nor `0x31` appears as an instruction immediate in the connection/audio regions
  (`mov #-60` / `mov #49` count = 0 there) — they are arguments/literals from the caller, i.e. opaque
  request ids, not device commands.

So `0xC4`/`0x31` become *action* only in the peer process (the audio/IBA service, `libCoreFramework`
transport, absent from the dump). Consistent with `AA-INTEGRATION-BLUEPRINT.md` §3.3 (`0xC4` = audio IBA,
`0x31` = voice control, `0x31` displaces `0xC4`): a connection-table operation, not a driver call.
**INFERRED** (negative evidence is PROVEN).

---

## 4. The distinction that matters: is our `gf_vcap_set_input_source` the same mechanism as HmiMain's?

**Neither "same" nor "different-and-ours-only" in the naive sense — it splits into two answers, and
each half matters:**

1. **Layer/compositing side — SAME mechanism, same library, same driver.**
   HmiMain's layer alpha/visibility is `lmgrSetOpacity`/`lmgrShowDisplayables` → the *vendor's own*
   `libproject_qnxapp_collect_srvlayermanager_client.so` → **`gf_layer_attach/enable/disable/
   set_*_viewport/update_multi` in libgf** → `devctl(fd, 0x800c05xx, …, 12)` to the io-display driver.
   That library is literally a libgf layer client. **Consequence: a third-party process calling libgf
   layer functions is exactly what the vendor does**, so the blueprint's layer route
   (`lmgrShowDisplayables({28})`, per-CID alpha) is backed by HmiMain's own behaviour, at the
   instruction level. This is the strong positive result.
2. **Video-input side — DIFFERENT subsystem.** HmiMain **never uses `gf_vcap_*`** (no import, no PLT
   stub, no string), and never sends a display-related `devctl`. Its video-source selection is a
   *service request* through the Pxy/IBA object model into framework libraries that are not in the dump.
   `gf_vcap_set_input_source` is the **vcap (capture/input) subsystem** of the same libgf — a *sibling*
   of the layer subsystem, not the path HmiMain uses.

**Therefore: our `gf_vcap_set_input_source` + `gf_vcap_update` → `iod_vcap_update`/`iod_msg` route is NOT
"what HmiMain does, reached differently". It is an unused-but-exported sibling API of the same driver
client. We are the first users of the vcap input-select path on this unit and must prove it on
hardware.** What we *do* inherit as evidence from HmiMain is that libgf is the sanctioned client for the
display plane in this unit, and that per-layer alpha/composition control through libgf is normal — but
that is evidence for the **layer** half of our plugin, **not** for the vcap half.

Practical implication: both halves ultimately reach the same display driver ("iod"), but through
different command families (layer control class 5 `devctl` vs the vcap message built by `iod_msg`), so
a successful layer takeover does **not** imply the vcap call will be honoured. Each must be validated
separately; a failed vcap call must not be read as "the layer route is broken".

---

## 5. Evidence index (scratch)

| artifact | content |
|---|---|
| `hmivideo/HmiMain.elf` (19,611,648 B) | carve, 16 KiB-rounded |
| `hmivideo/lmgr_client.elf` (17,184 B) | real `libproject_qnxapp_collect_srvlayermanager_client.so` from `fs0p2@0x040f0000` |
| `hmivideo/scan.txt` | all 172 validated SH4 ELFs in `fs0p2` (offset, entry, extent, soname, NEEDED) |
| `hmivideo/bsrf_sites.txt` | 38,255 import call sites, `bsrf` idiom, symbol → addresses |
| `hmivideo/got_callsites.txt` | GOT-relative call sites (`mov.l @(r0,r12),rN ; jsr`) |
| `hmivideo/stubxrefs.txt` | literal-of-stub call sites (jsr idiom) |
| `hmivideo/dis2.py`, `whocalls.py`, `calls.py` | the scanners described in §2 |
