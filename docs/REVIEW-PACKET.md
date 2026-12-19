# Review packet — 2026-12-15 car-free investigation

**What this is.** Every finding from today's static work, with the file it lives in
and the command that reproduces it. Written to be handed to a reviewing agent that
has no memory of the session: each claim is checkable by opening **one** file or
running **one** command, and nothing here depends on trusting the summary.

**Scope.** All static analysis of binaries we already hold, plus one hardware
session earlier in the day. **No new car access happened during this work.** The
unit's safety rules (`CLAUDE.md`, `AGENTS.md`) were in force throughout: no flash
writes, no reboots, no state changes.

**Status vocabulary used throughout:**

| label | means |
|---|---|
| **PROVEN-HW** | observed on the car with a logged test |
| **PROVEN-STATIC** | an exported symbol, a disassembled instruction, or a shipped config — deterministic and reproducible from files in `private/dumps/` |
| **INFERRED** | follows from what was seen, but not directly observed |
| **UNTESTED** | nobody has run it; do not build on it as fact |

---

## 1. How to review this

Three checks cover almost everything:

```sh
# 1. a symbol/export claim: does the name really exist in that library?
./probes/elf_exports.py private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/libgf.so.1 --grep vcap

# 2. a prototype claim: do our declarations match the real argument counts?
./probes/decl-check.py

# 3. a disassembly claim: reproduce the instruction range quoted below
cd /Users/isaacrivas10/Personal/bmw && docker run --rm --platform linux/386 \
  --entrypoint /bin/sh -v "$PWD/third_party/downloads/qnx632-sdk:/sdk:ro" \
  -v "$PWD/private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib:/libs:ro" \
  bmw-cic-sh4-sdk:qnx632 -c '
sh /usr/local/bin/setup-sdk.sh >/tmp/s >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
cp /libs/libgf.so.1 /tmp/gf.so
dd if=/tmp/gf.so of=/tmp/x.bin bs=1 skip=<OFFSET> count=<LEN> 2>/dev/null
sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4 --adjust-vma=<VADDR> /tmp/x.bin'
```

For these libraries `vaddr == file offset == 0` in the first `PT_LOAD`, so a symbol
address is also the `dd skip=`. The container has no `/usr/bin/sed`/`head` — filter
on the host side.

---

## 2. Claim ledger

| # | claim | status | recorded in | verify by | if wrong, what breaks |
|---|---|---|---|---|---|
| 1 | The native video plane has a full public client API (`gf_vcap_*`: attach, enable, set_input_source, set_input_dimensions/viewport, set_output_dimensions, set_brightness/contrast/saturation/hue, bind_to_layer, set_sync_values, update) | PROVEN-STATIC | `NATIVE-API-RECOVERY.md` §2.2 | `elf_exports.py libgf.so.1 --grep vcap` | the whole "no HmiMain" video thesis |
| 2 | `libgf` setters are dirty-flag only; hardware changes are deferred to `gf_vcap_update` | PROVEN-STATIC | same | disassemble `0x16c40` (2-arg setter, `or #0x100` on `+8`) | staging/commit design |
| 3 | **DSP642 is source value `2`** (driver accepts only 1 and 2; everything else = "off"; SDK's TUNER/SVIDEO/COMPOSITE enum is not in use) | **INFERRED (~75%)** | `VCAP-STRUCT-VALIDATION.md` § driver-side mapping | disassemble `devg-carmine.so` `0xa61c`/`0xa626` | one integer; the hardware probe fixes it either way |
| 4 | Out-of-range source values are safe (value is only compared, never an offset/index) | PROVEN-STATIC | same | `0xa62a` shared off-arm; no `shld`/`add` on the value | safety of the planned source scan |
| 5 | The 7180 analog decoder is not involved in DSP video; `dev-videoctrl` only feeds analog into VCAP input 0 | PROVEN-STATIC | same | no I2C/`0x40`/PAL/NTSC in the vcap code | retires one hardware question |
| 6 | Layer alpha is **exactly what BMW does**: HmiMain itself calls `lmgrSetOpacity`/`lmgrShowDisplayables` | PROVEN-STATIC | `HMIMAIN-VIDEO-PATH.md` | carve HmiMain, enumerate PLT imports | our layer route (upgrade: vendor-endorsed) |
| 7 | The layermanager client lib is a `gf_layer_*` client ending in `devctl(fd, 0x800c0509, 12)` (+`0x800c0502`, `0x800c0505`) | PROVEN-STATIC | `HMIMAIN-VIDEO-PATH.md` | disassemble the client lib's `lmgrSetOpacity` | a future bypass path; also confirms the devctl numbers |
| 8 | **HmiMain does not use `gf_vcap` at all**; its source select is a Pxy/IBA service request whose libraries are absent from `fs0p2` | PROVEN-STATIC | `HMIMAIN-VIDEO-PATH.md` | complete PLT enumeration (396 imports) | we are **first users** of the vcap path |
| 9 | Zero binaries on the unit import `gf_vcap_*` (453 ELFs scanned) | PROVEN-STATIC | `SYMBOL-USAGE-AUDIT.md` | string scan; `symbol-usage.json` | same |
| 10 | `disp_vcap_channel_props_t` (88 B) is **not** the layout inside `gf_vcap_t` (104 B, own flat layout); keep the handle opaque | PROVEN-STATIC | `VCAP-STRUCT-VALIDATION.md` | disassemble `gf_vcap_update` → `iod_vcap_update(devio, h, &vcap[8], !sync)`; stub copies 88 B from `vcap+8` | would have caused silent corruption if aliased |
| 11 | `gf_vcap_update`'s wire format: `msg[8]=h, msg[12]=!sync`, payload copied to `msg+16`, message 104 B, reply 24 B | PROVEN-STATIC | `VCAP-STRUCT-VALIDATION.md` §5.2 | disassemble `0x16de0` → `0xe720` | framing is safe to code against |
| 11b | payload = **88 bytes transmitted** from `vcap+8` (object bytes 8–95), fully populated by a ~152–160 B `__movstr_i4_even` block copy | **PROVEN-STATIC** (resolved against the review) | `VCAP-STRUCT-VALIDATION.md` §6.1 | resolve GOT slot `0x19158` → `__movstr_i4_even`; `e73e`–`e742` stub arithmetic; `16e7e: add #16,r4` | host-side byte assertion asserts the first 88 bytes |
| 12 | Our 24 live `gf_`/`lmgr` declarations all match the real argument counts (0 mismatches, both directions) | PROVEN-STATIC | `GF-API-PROTOTYPES.md` § live declarations, `prototypes-recovered.json` | `./probes/decl-check.py` | silent stack corruption on the car |
| 13 | `gf_surface_get_info` returns its **out-pointer**, not a status; both our call sites branch on it as a status (`qnx_backend.c:152`, `:301`) → one dead branch, one unreachable failure path | PROVEN-STATIC | `GF-API-PROTOTYPES.md` § call-site defects | disassemble `0x12d40` (`12d46: mov r5,r0`) | a real logic defect; harmless so far |
| 14 | `gf_layer_update_multi` has no clamp to 16 — `count == 17` overwrites the return address | PROVEN-STATIC | `GF-API-PROTOTYPES.md` § blacklist verification | `10120: cmp/hs r8,r3`; no `#16` anywhere; frame is 128 B | would smash the stack; use `gf_layer_update` per layer |
| 15 | `gf_vcap_bind_to_layer` loads `*arg2` before its NULL test → **unbind-by-NULL is unreachable** | PROVEN-STATIC | same | `16d46: mov.l @r5,r2` before `16d48: tst r5,r5` | the restore path must be disable→update→detach |
| 16 | `gf_layer_choose_format` / `gf_layer_set_blending` are **caller obligations**, not bugs (zero-terminated table; `blob+12` is a `gf_surface_t *`) | PROVEN-STATIC | same | `10420` stride-8 walk; `fef4` `*(ptr+108)` gated by a NULL test | we'd otherwise blacklist usable functions |
| 17 | `libaudiomatrixservice.so` is a **process-local matrix model**, not the routing layer (no `open`/`devctl`/`snd_*` imports) | PROVEN-STATIC | `NATIVE-API-RECOVERY.md` §2.4 + § audio | `elf_exports.py --needed`; disassemble `AudioMatrix_Init` `0x6414` | an earlier claim of mine; retracted |
| 18 | MME is the media-*player* service client, not a connection layer (`mme_connect` = `open()`) | PROVEN-STATIC | `NATIVE-API-RECOVERY.md` §8 | disassemble `0x33e0` | same |
| 19 | Simplest standalone audio transport is ALSA on five named streams (`FABSDS`, `FABNavi`, `FABSys1`, `FABSys2`, `FABDMB`); the audibility gate is still unknown | PROVEN-STATIC + UNTESTED | `NATIVE-API-RECOVERY.md` §8 | io-audio's own command line (unit `pidin`) | future USB-audio work only |
| 20 | Unit carries zlib 1.2.3, SQLite 3.6.3, expat + libxml2, full libpng/libjpeg (inside `img_codec_*`), ALSA, GLES CM, `libusbdi`; **exactly one library is worth writing ourselves (SHA-256)** | PROVEN-STATIC | `LIBRARY-INVENTORY.md` | `elf_exports.py` per library | scope of "what we compile" |
| 21 | **EGL 1.0 is implemented inside `libgf.so.1`** (40 `egl*` exports); no `libEGL` exists on the unit | PROVEN-STATIC | `NATIVE-API-RECOVERY.md` §2.6 | `elf_exports.py libgf.so.1 --grep '^egl'` | GLES availability |
| 22 | GLES/EGL is used in production by the **navigation app** (`CicHighEceUsaSecond`: 15 EGL + 67 `gl[A-Z]*`); `HmiMain` imports neither | PROVEN-STATIC | `SYMBOL-USAGE-AUDIT.md` | `symbol-usage.json` | whether GLES is proven exercised |
| 23 | `snd_mixer_*` **is** used (`mpegts-transmitter`, 3 imports) — an earlier "nothing imports it" claim was wrong | PROVEN-STATIC | `SYMBOL-USAGE-AUDIT.md` | same | reopens the audio-gate question |
| 24 | No QNX runtime is reachable locally (no IDEmu in the SDK; no x86 target tree; QEMU SH4 not viable) → host-side fakes are the dev loop | PROVEN-STATIC | `EMULATION-AND-DEV-LOOP.md` | `find third_party/downloads/qnx632-sdk -iname '*idemu*'`; `ls target/qnx6` | the whole test strategy |
| 25 | AA's own protocol core is transport-independent (2-function `aa_transport_t`), so the AA stack is developable off-car | PROVEN-STATIC | `EMULATION-AND-DEV-LOOP.md` §3 | `third_party/bmw-cic-androidauto/src/libcicaa/aa_core.h:13-20` | emulation plan |
| 26 | AA ships **BT Audio mode as the default** (media not announced; phone uses A2DP) and documents why: normal keys/volume/source handling | PROVEN-STATIC | `NATIVE-API-RECOVERY.md` § audio part 3 | `aa_audio.h:95-108` | audio off the critical path |
| 27 | A session needs ≥1 announced audio sink or some phones drop it ("No audio playback service") | INFERRED (other implementation's field note) | same | `aa_audio.h:97-100` | minimum viable audio config |
| 28 | `HmiMain` is carveable from `fs0p2.img` at `0x02989000`, extent `0x12b23a0`, DT_NEEDED 10/10 match | PROVEN-STATIC | `HMIMAIN-VIDEO-PATH.md` | `dd` + `elf_exports.py --needed` | availability of the reference binary |
| 29 | **The blueprint's HmiMain addresses do not resolve on this build** (`0x08ce48e0` is 0x54 before the real entry `0x08ce4934`; real `CStartVideo` vtable is `0x09228288`) | PROVEN-STATIC | `AA-INTEGRATION-BLUEPRINT.md` §3 warning banner | disassemble the carve at those addresses | the plugin path needs a new IBA profile; do not call those addresses |

---

## 3. Corrections issued today

Things previously asserted in this repo that are now known wrong. Each is fixed in
place rather than left to mislead — the reviewer should confirm the fix and the
reasoning, not just the conclusion.

| was claimed | corrected to | where |
|---|---|---|
| "`libhmibidi.so` is part of the HMI framework surface" | it is **FriBidi** (Unicode bidi text); `libcam.so.2` is **SCSI CAM**, not camera | `NATIVE-API-RECOVERY.md` §3 |
| "`libaudiomatrixservice.so` is the native audio connection layer" | process-local matrix model, no device I/O | `NATIVE-API-RECOVERY.md` §2.4 |
| "`gf_vcap_set_input_viewport` takes 3 arguments" | **5** (4th value off the stack) | `NATIVE-API-RECOVERY.md` §2.2 |
| "`gf_layer_set_blending` dereferences bytes as a pointer (hazard)" | `blob+12` is a `gf_surface_t *`; documented caller obligation | `GF-API-PROTOTYPES.md` |
| "nothing imports `snd_mixer_*`" | `mpegts-transmitter` does | `SYMBOL-USAGE-AUDIT.md` |
| "`img_codec_png/jpg.so` is the unit's image path" | nobody imports them; HmiMain defines its own | `SYMBOL-USAGE-AUDIT.md` |
| "`libmme`/`libmmedia` is the connection layer" | media-player service client; playback goes to `/dev/io-media/graphs/trackplayer` | `NATIVE-API-RECOVERY.md` §8 |
| blueprint addresses are usable for `iba_a()` | they do not resolve on this build | `AA-INTEGRATION-BLUEPRINT.md` §3 |

---

## 4. Open questions — hardware only

Six, each with the probe that closes it. Nothing else is blocked on the car.

| # | question | probe | needs |
|---|---|---|---|
| 1 | Which source value shows DSP video — is it `2`, and is the polarity right? | set `1`, update, look; set `2`, update, look; restore | unit powered |
| 2 | Does `gf_vcap_enable` + `update` alone start pixels flowing, or is `bind_to_layer` also required? | same session, add the bind | same |
| 3 | Does `lmgrSetOpacity` on the video layer reproduce the plugin's `SetAlpha`? | read layer state, set opacity, observe | same |
| 4 | Is `:7331` a broadcast tap or exclusive? | `probes/trace-contention.py` | same, 30 s |
| 5 | Which audio stream is audible without connection `0x31`, and is there a mixer element? | `snd_pcm_open_name` per stream; `snd_mixer` element dump | deferred (BT mode) |
| 6 | Does USB AOA enumerate on `io-usb` at all? | existing `aa_usb_qnx.c` client driver | deferred |

**Car-free probes still worth running** (no car needed): the host fake of
`iod_vcap_update` asserting the 88-byte payload; SHA-256; the supervisor state
machine against the fake layer/vcap backends.

---

## 5. Documents written today

| file | what it is | read it if you need |
|---|---|---|
| `NATIVE-API-RECOVERY.md` | the native service-client map: video, layers, audio, GLES, DSP, plus everything refuted | *which API replaces which HmiMain address* |
| `GF-API-PROTOTYPES.md` | 40 recovered `gf_vcap`/`gf_layer` prototypes, the verified blacklist, 24 live declarations, call-site defects | *how to call the video/layer API correctly* |
| `VCAP-STRUCT-VALIDATION.md` | why the props struct is not the object; source-value mapping; driver analysis | *video input select, and the opaque-handle rule* |
| `HMIMAIN-VIDEO-PATH.md` | HmiMain carved and reconstructed: 396 imports, 38,255 call sites; what it does vs. what we do | *same-mechanism-or-not evidence* |
| `SYMBOL-USAGE-AUDIT.md` + `symbol-usage.json` | who imports what across 453 ELFs | *proven-in-production vs. available-but-unused* |
| `LIBRARY-INVENTORY.md` | what the unit already provides; what is worth compiling; header gaps | *"do we vendor this?"* |
| `EMULATION-AND-DEV-LOOP.md` | why no QNX runtime, and the three host harnesses that replace it | *how to test without the car* |
| `probes/elf_exports.py` | ELF export/needed/strings dumper that survives stripped section headers | *any binary question* |
| `probes/decl-check.py` | compares our declarations against `prototypes-recovered.json` | *are we calling with the right signature* |
| `probes/car-probe.py` | read-only unit inventory through the safety guard | *next car session, first 60 s* |
| `probes/trace-contention.py` | two-reader test on `:7331` | *supervisor input design* |
| `prototypes-recovered.json` | machine-readable recovered prototypes | *harness assertions* |

---

## 6. What is NOT claimed

- No new hardware behaviour was established today. Everything above is static.
- `gf_vcap` has **never been executed anywhere** — not by BMW, not by us. The
  struct mismatch suggests it may be legacy code that was never exercised. Treat
  it as promising, not working.
- The audio path for USB audio is **not solved**; it is deferred by a design
  decision (BT Audio mode), not by a finding.
- Nothing was written to the car, flashed, or rebooted at any point.
