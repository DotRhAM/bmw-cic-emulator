# F13 profile — would the Android Auto plugin's client code run on this build?

Campaign target **T11**. Offline, read-only on `private/dumps/`. Labels: **PROVEN** = byte/instruction
read in the carve; **INFERRED** = reasoning past that; **UNKNOWN** = not recoverable offline.

**Question.** `AAPlugin.cpp` calls six HmiMain functions by raw address, translated per build by
`iba_profiles.h`. F13 is not among the shipped profiles. Does a profile generated for our carve
let the client code run here?

**Inputs.** `analysis/hmimain/HmiMain.elf` (19,604,384 B, sha256 `6ce5033b…2ec92f`, carve of
`fs0p2.img` @ `0x02989000`, re-verified) · `tools/hmi_profile.py` · `src/plugin/iba_profiles.h`,
`iba_firmware.h`, `iba_marshal.h`, `AAPlugin.cpp` · `docs/HMIMAIN-VIDEO-PATH.md` §1.5/§3.

**Artifacts.** `analysis/f13-profile/` — `profile.h` (generated tables), `fingerprints.txt` (all 47
rows), `check.py` + `check.out` (`ALL CHECKS PASSED`), `README.md` (regeneration).

## 1. Answer

> **The AA plugin, generated for this build, would plausibly run here** — because the profile the
> plugin's own selector would pick for this binary is *already* the one shipped for it: all 47
> fingerprints pass, the six IBA calls land on real prologues, and the plugin's independent
> byte-hash checks (which use no shift table) also pass.

## 2. The carve is the binary `kXlatF30` was generated from — PROVEN

| test | result |
|---|---|
| sha256 of the 19,604,384 B extent | `6ce5033b…2ec92f` |
| sha256 of the same bytes zero-padded to the 16 KiB-rounded allocation size `0x12b4000` | **`1fcecdc9c62cfaffe6b9d22ee72fe5d9c44a38e7f238fb1c08a080d740b9a976`** |
| SHA256 named in the `kXlatF30` comment in `iba_profiles.h` | **`1fcecdc9…`** — same |
| build string in the carve | `CIC_L6_1107_Release B1107-501-1123S Build 46 - Rev:76617  2012/04/05 11:26:19` |
| build string in the F30 profile comment | `CIC_L6_1107 B1107-501-1123S Build 46 - Rev:76617` |
| regenerated `kXlat_X` vs shipped `kXlatF30` | 58/58 common rows identical; 2 extra rows are `AAPlugin.cpp:1512` bounds constants |
| regenerated `kSigFix_X` vs shipped `kSigFixF30` | byte-identical (2 entries) |

So `docs/HMIMAIN-VIDEO-PATH.md` §1.1's `1fcecdc9` and `analysis/hmimain/README.md`'s `6ce5033b` are
the **same file hashed at two lengths** — not two builds. **PROVEN**

Consequence: for *this* binary the shipped F30 table is correct **by construction**, and my
independent regeneration agreeing with it is a consistency check rather than a coincidence.

## 3. The 47 fingerprints against the carve — PROVEN, none fail

`hmi_profile.py` masks the literal-pool words inside each 32-byte fingerprint and searches the text
segment. Result: **47/47 found, hit counts recorded, no missing, no by-order fallback, empty
stderr** (`profile.err` is 0 bytes).

| property | count |
|---|---|
| fingerprints (43 `kIbaAnchors` + 4 `kIbaMarshalSigs`) | 47 |
| matched | **47** |
| not matched | **0** |
| unique byte string in the image (1 hit) | 21 |
| non-unique string, resolved by the region's constant shift (2–1754 hits) | 26 |
| resolved only by "position between neighbours" (weak rule) | **0** |
| differ from the signature anywhere except literal words | **0** |
| need a `SigFix` row (literal words moved) | **2** — `0x08201c58`, `0x0820cbe0` |

Honest nuance: these fingerprints are short (32 B, mostly register-save prologues) and several
recur hundreds of times (`0x082c2268`: 1754 hits). "Match" means *the address predicted by the
region's constant shift matches*, not that a fingerprint is unique. The prediction is trustworthy
here because §2 proves the table was built from these exact bytes.

**Address shift by region** (all 47, `fingerprints.txt` has the per-row table):

| base-build range | rows | shift |
|---|---|---|
| `0x08201c58`, `0x0820cbe0` | 2 | **+0xa0** |
| `0x082bcc2c` … `0x082c2268` | 4 | **+0xbc** |
| `0x08938a00`, `0x08938b60` | 2 | **+0x3fc** |
| `0x08add9d4` … `0x08d6ed6c` (code) | 39 | **+0x408** |
| `0x091fda28` and the 6 vtables (data) | 7 | **+0x7dc** |

Four constant-shift code regions and one data shift — the signature of the same code moved, not of
different code.

## 4. The six IBA calls, translated for this build — PROVEN

Each of the six is itself a fingerprint address in `iba_firmware.h`, so its target is proven by the
32 bytes at the translated address matching the signature **verbatim** (no literal drift), and by
the first half-word being a register-save prologue (`86 2f` = `mov.l r8,@-r15` etc.).

| IBA call | base addr | **this build** | delta | fingerprint evidence |
|---|---|---|---|---|
| video connect | `0x08ce111c` | **`0x08ce1524`** | +0x408 | anchor `0x08ce111c` (5 hits, shift-resolved), 32/32 verbatim |
| video disconnect | `0x08ce135c` | **`0x08ce1764`** | +0x408 | anchor `0x08ce135c` (5 hits), 32/32 verbatim |
| start video | `0x08ce40e4` | **`0x08ce44ec`** | +0x408 | anchor `0x08ce40e4` (24 hits), 32/32 verbatim |
| stop video | `0x08ce42c0` | **`0x08ce46c8`** | +0x408 | anchor `0x08ce42c0` (24 hits), 32/32 verbatim |
| audio | `0x08b9d308` | **`0x08b9d710`** | +0x408 | anchor `0x08b9d308` (58 hits), 32/32 verbatim |
| audio | `0x08b9d460` | **`0x08b9d868`** | +0x408 | anchor `0x08b9d460` (58 hits), 32/32 verbatim |
| busy flag (data) | `0x091fda28` | **`0x091fe204`** | +0x7dc | **no fingerprint** — data shift only, untyped static. **INFERRED** |

No call is "no anchor" or "untranslatable". All six are already rows in the shipped `kXlatF30`, with
exactly these values. The busy flag is the only one resting on the data shift alone; that shift is
itself proven by six vtables whose C++ typeinfo names come out right at +0x7dc
(`N13CPxyVideoSink11CStartVideoE`, `N25CPxyVideoConnectionMaster21CBuildVideoConnectionE`, …).
The word at `0x091fe204` is `0` in the file image (**PROVEN**); its meaning is **UNKNOWN** offline.

Object offsets `vcm+0x6c8`, `sink+0xa48` are struct offsets, not addresses: unchanged because the
binary is unchanged. **INFERRED** (identical binary ⇒ identical layout).

## 5. Is `fs0p2` a fallback variant? — **No. Settled: same code, moved.**

`docs/HMIMAIN-VIDEO-PATH.md` §1.5 observed that the blueprint's addresses land mid-function here
and raised two hypotheses: (a) `fs0p2` is a fallback/different variant, (b) a transcription offset
error. **Both are wrong.** The addresses in that section are the **base-build (E9x 9283417A)
addresses, read raw** in an F30 binary. Re-reading them translated reproduces §1.5 exactly:

| §1.5 address | raw here (what §1.5 saw) | translated by +0x408 | verdict |
|---|---|---|---|
| `0x08ce48e0` "mid-function, `d113`/`0103`" | `0xd113` (`mov.l @(pc),r1`) + `0x0103` (`bsrf r1`) — PROVEN | `0x08ce4ce8` = `86 2f 96 2f a6 2f …` real prologue, 32/32 matches its anchor | address simply untranslated |
| `0x08d1ae64` "the `rts` of the preceding function" | `0b 00` = `rts` — PROVEN | `0x08d1b26c` = `e6 2f 22 4f …` real prologue | same |
| `0x08af0210` "mid-function" | mid-function — PROVEN | `0x08af0618` = prologue | same |
| `0x08aec82c` "decodes to garbage" | mid-instruction — PROVEN | `0x08aecc34` = prologue | same |
| `0x09227ab4` "real vtable is `0x09228288`" | — | `0x09228290` = `_ZTV…CStartVideoE + 8`, type name verified | §1.5's "real vtable" IS the translated one |

Verdict: **same code shape, shifted.** Address-based patching is sane on this car *for this binary*;
what was insane was calling untranslated base-build addresses, which is what §1.5 documented.

## 6. Corroboration that does not use any shift table — PROVEN

These are the plugin's own runtime guards; none of them consults `kXlatF30`'s code rows, and all
pass on our carve:

| plugin check | value | on our carve |
|---|---|---|
| `_ZTVN22CPxyControlElementsMFL11CPTTButton1E` slot 8 (`unsigned long* +8` = `+0x20`) | handler `0x08ba10c8` | present |
| `fnv1a(fn, 0x9c) == 0xe48a3b07` | `0xe48a3b07` | **match** |
| `fnv1a(valid,16)==0xe29bb935`, `fnv1a(notify,16)==0x0d76613c`, `fnv1a(dec,16)==0xd73400f9` | `valid 0x08d1b120`, `dec 0x08ba1658`, `notify 0x08b5340c`, both `call_target` relations hold | **all match** |
| 2 KeyHooks: `_ZTV…CPushButtonSkipE` / `_ZTV…CSearchSwitch1E` slot 8 vs `kKeyGetterSig` | handlers `0x08b939e4`, `0x08ba0fb8`; getters `0x08b93994`, `0x08ba0f68` | **both match** |

A different-but-similar build would not reproduce five hand-written byte hashes and two getter
signatures. This is the strongest independent statement that the plugin's assumptions hold on this
exact binary.

## 7. What could still stop it (so the answer is "plausibly", not "certainly")

| risk | label |
|---|---|
| the car's **running** HmiMain may not be this `fs0p2` copy (`kXlatF30`'s comment says the F30 build runs "from /mnt/hbuser"); the carve is the flash-resident copy | **UNKNOWN** — needs one read-only car read to settle; the plugin's selector fails closed if it differs, so the cost of being wrong is "nothing happens", not a crash |
| DSP image `dvd_dm642.bin` and USB/AOA side are outside this target | **UNKNOWN** here — this document only answers the HmiMain-address question |
| the two extra rows in `profile.h` (`0x08040000`, `0x09200000`) are `AAPlugin.cpp:1512` bounds constants, not HmiMain addresses — drop them if pasting | **PROVEN** (dead rows: `iba_xlat()` is only read inside `iba_a()`) |
| `iba_profiles.h` was **not** edited; the stock plugin already covers this build | **PROVEN** |
