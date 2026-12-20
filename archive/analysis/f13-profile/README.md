# analysis/f13-profile/ — does the AA plugin's client code fit this HmiMain build?

Material **derived from the unit's firmware**. Local only, same handling class as `private/dumps/`.
Supports `docs/F13-PROFILE.md` (campaign target **T11**). No VIN, no key material, no credentials.

**Headline:** the F13 `fs0p2` HmiMain carve **is the very binary** `kXlatF30` in
`third_party/bmw-cic-androidauto/src/plugin/iba_profiles.h` was generated from — the 16 KiB-rounded
carve hashes to `1fcecdc9…`, the SHA256 that profile's comment names. Regenerating the profile
reproduces `kXlatF30`/`kSigFixF30` row for row. No new profile entry is needed, and
`iba_profiles.h` was **not** edited.

Input (read-only): `private/dumps/flash-20261215/fs0p2.img` @ `0x02989000`, exact ELF extent
**19,604,384 B** → `analysis/hmimain/HmiMain.elf`, sha256 `6ce5033b…2ec92f`.

## Files

| file | what it is | regenerate with |
|---|---|---|
| `profile.h` | the generated `IbaXlat`/`IbaSigFix` tables (raw tool output, byte-identical to `profile.out`) | `python3 ../../third_party/bmw-cic-androidauto/tools/hmi_profile.py ../../analysis/hmimain/HmiMain.elf --name "F13 (fs0p2 carve 6ce5033b)" > profile.out 2> profile.err && cp profile.out profile.h` |
| `profile.err` | the tool's stderr — **empty** (no missing / ambiguous / by-order / by-symbol warnings) | same command |
| `fingerprints.txt` | all 47 fingerprints: table (anchor/marshal), raw hit count in the image, chosen address, delta, whether the 32 bytes are verbatim or only literal-pool words differ; plus the delta histogram and per-band deltas | `python3 fingerprints.py profile.out > fingerprints.txt` |
| `check.py` | every PROVEN claim in `docs/F13-PROFILE.md`, as assertions; exits non-zero on failure | `python3 check.py` |
| `check.out` | recorded run of `check.py` — `ALL CHECKS PASSED` | `python3 check.py > check.out` |
| `fingerprints.py` | the table generator used above | — |

All three scripts read only the carve and the plugin's `src/plugin/` headers; `check.py` imports
`hmi_profile.py` for its ELF reader and fingerprint primitives so the masks are identical to the
tool's.

## Why `profile.h` has two rows the shipped table lacks

`hmi_profile.py` treats every `0x08xxxxxx`/`0x09xxxxxx` constant in `AAPlugin.cpp` as an address.
`AAPlugin.cpp:1512` has a bounds check `fn >= 0x08040000UL && fn < 0x09200000UL`; the tool emits
rows for both constants (`0x08040000→0x080400a0` "code, shift of neighbours", `0x09200000→
0x092007dc` "data"). They are **plugin constants, not HmiMain addresses** and are dead rows —
`iba_xlat()` is only consulted inside `iba_a()`, and that check uses the raw literals. Drop them
if this file is ever pasted into a profile.

## Scratch (not persisted)

`$TMPDIR/opencode/f13profile/` — the working run (`profile.out/.err`, `verify.py`, `crosscheck.py`,
`pttcheck.py`, logs). Everything that matters is reproduced by the scripts above.
