# analysis/hmimain/ — HmiMain carve and the T2 client-idiom evidence

Material **derived from the unit's firmware**. Local only — same handling class as `private/dumps/`
(see `analysis/README.md` and `CLAUDE.md` §7). No VIN, no key material, no credentials.

Supports `docs/HMIMAIN-CLIENT-IDIOM.md`. Input is read-only:
`private/dumps/flash-20261215/fs0p2.img` @ `0x02989000`, exact ELF extent **19,604,384 B**
(sha256 `6ce5033b0c34034a962c3e3638802c526aab0db997c09b9afff67dd7712ec92f`).

## Tooling prerequisite

Annotated disassembly shells out to the QNX SH-4 objdump in a container:

    docker start sh4qnx                     # sh4qnx is a CONTAINER name, not an image
    # if the container was removed:
    #   docker run -d --name sh4qnx bmw-cic-sh4-sdk:qnx632 sleep infinity
    docker cp HmiMain.elf sh4qnx:/work/hm.elf   # once; dis.py slices from this copy

Do **not** write `docker run --rm sh4qnx …` — that tries to pull an image called `sh4qnx` and fails
with "pull access denied"; every call site uses `docker exec sh4qnx …`.

`dis.py` slices the requested address range out of `/work/hm.elf` and runs
`sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4 --adjust-vma=…` on the slice only —
never on the whole 19 MB (the image is OTF-instrumented and interleaves data with code).

## Files

| file | what it is | regenerate with |
|---|---|---|
| `HmiMain.elf` | the carve, 19,604,384 B, ELF32 LE SH-4, `e_shnum=0` | `python3 carve.py HmiMain.elf` (also verifies entry, DT_NEEDED, zero tail, sha256) |
| `syms.txt` | all 20,132 dynsym entries with type | `python3 elf.py syms > syms.txt` |
| `exports.txt` | defined symbols only (FUNC/OBJ + size) | `python3 elf.py exports > exports.txt` |
| `pltmap.txt` | 396 import stubs: index, stub VA, GOT slot, symbol | `python3 elf.py plt > pltmap.txt` |
| `tables.txt` | key vtables by slot (adapters, connectors, host, `CSvc*`, `CPxy*` properties) | `python3 vtable.py <addr>` per entry in the file's `###` headers |
| `chain.txt` | annotated disassembly of the 12 instruction windows this document relies on | `python3 dis.py <start> <end>` per the `----` headers |

## Scripts

| script | purpose |
|---|---|
| `carve.py` | carve + 9 hard checks (ELF header, entry `0x081f3a40`, `DT_NEEDED` 10/10, zero tail, rounded sha256) |
| `elf.py` | section-header-less ELF reader: `syms`, `exports`, `plt`, `needed`, `dump <addr> <n>` |
| `reloc.py` | resolves `DT_RELA` (19,558 entries: 19,549 type-163, 9 of them imports; 9 type-162). **GOT slots and vtable pointers are 0 in the file** — read them through `reloc.val()`, not `mem32` |
| `dis.py` | annotated SH-4 disassembly of an address range; resolves `bsrf`/`jsr` targets, GOT slots (imports *and* `__OTF…` scope names), and .rodata string literals |
| `xref.py` | every call site of one or more target addresses (`bsrf`, `jsr @rN`, `bsr`, `bra`) |
| `dataref.py` | every data word equal to an address, named by the enclosing exported symbol (vtable/table membership) |
| `vtable.py` | dump a vtable slot by slot (`slot 0` = vtable+8) |
| `funcstart.py` | recover a function entry from the `mova/mov.l r12/add r0,r12` GOT prologue — needed because no symbol covers the internal functions. It walks back over the register-save run (`mov.l`/`fmov` @-r15, `sts.l pr`); the exported symbol it prints is only the *nearest preceding* symbol and is frequently the wrong name (e.g. `bmw::RunnableD2Ev` for `CLocalCommAdapter` code) — take the name from `dis.py`'s `=> slot __OTF…` line instead |
| `xref.py` note | targets must be real entries; confirm each with `funcstart.py` first |

## Audit recipe for every claim in the document

1. `python3 carve.py` → `ALL CHECKS PASSED`.
2. For an address `A`: `python3 funcstart.py A` gives the entry, `python3 dis.py <entry> <entry+0x100>`
   shows the prologue and the first calls, and `python3 dataref.py A` says whether `A` is a vtable slot
   (and of which class).
3. For a count ("791 call sites", "233 call sites"): `python3 xref.py <entry>`; the import counts come
   from the same scanner in `xref.py` applied to a PLT stub from `pltmap.txt`.
4. For a string: `strings -a -t x HmiMain.elf | grep …`, then VA = file offset + `0x08040000`
   (PT_LOAD[0] has `p_offset = 0`).

## Scratch (not persisted)

`$TMPDIR/opencode/hmimain-client/` holds the working carve used during this pass; `analysis/hmimain/`
is the reproducible copy above.
