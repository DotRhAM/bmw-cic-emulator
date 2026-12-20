# analysis/cicroot-live/ — live memory of `CicHighEceUsaRoot` (pid 14) and its decode

Material **derived from the unit's firmware and its running process memory**. Do not commit (same class
as `private/dumps/`, `CLAUDE.md` §7). No VIN, no credentials, no key material. Basis of `docs/CICROOT-LIVE.md`
(campaign target T12).

## How the dumps were taken (read-only, on the unit)

```
p_mem dump 14 0x08400000 0x000A7000 /tmp/ece-data-4m.bin    # 684,032 B requested; read stopped early
p_mem dump 14 0x08000000 0x0003D000 /tmp/ece-code-0m.bin    # 249,856 B
```

`p_mem <dump|peek> <pid> <addr> <len> <file>` reads another process's address space through
`/proc/<pid>/as`. Nothing was written to the car; no channel, device or flash object was touched.
Dump A's base/length are as given by the probe call: **`VA = base + file offset`** (verified four ways in
`map-report.txt`).

## Files

| File | What it is | How to regenerate |
|---|---|---|
| `ece-data-4m.bin` | live bytes `0x08400000`..`0x084A7000` (167 pages; stops on the first unmapped page) | the `p_mem dump` line above (needs the car) |
| `ece-code-0m.bin` | live bytes `0x08000000`..`0x0803D000` — **all zeros**, below the first PT_LOAD; carries no program bytes | same, second line |
| `map_dumps.py`, `map-report.txt` | proves `VA = base + offset` (4 string anchors) and diffs dump A against the carve: **681,028 B, 0 differing bytes** | `python3 map_dumps.py > map-report.txt` |
| `registry_decode.py` | decodes `*(0x84AB06C)` → `0x084F92FC`: field roles, the ctor's seed capacity 100, and the doubling ladder that ends at the observed 3200 | `python3 registry_decode.py` |
| `strings.py`, `strings.tsv` | 12,661 strings from dump A with their VAs (`va<TAB>text`) | `python3 strings.py` |
| `d_registry_getter.txt` | `0x808c66c` — the singleton getter: `if(!*0x84ab06c) *0x84ab06c = new(20)` + ctor | `gen.sh` |
| `d_registry_ctor.txt` | `0x808c630`/`0x808c644` — ctor: `r5 = 100`, then `+12 = 0`, `+16 = 1` | `gen.sh` |
| `d_vector_push_wrapper.txt` | `0x8066fa4` — `push_back(this, value)` = insert at `*(this)`, `n = 1` | `gen.sh` |
| `d_vector_insert.txt` | `0x8066eb8` — insert: fields `+0/+4/+8`, element scale `shll2` (4 B), realloc path | `gen.sh` |
| `d_vector_reserve.txt` | `0x8068618`/`0x80685a0` — base ctor zeroes `+0/+4/+8`, then `reserve(100)`: `0x80685a6 mov r5,r9`, `0x80685dc mov.l r9,@(4,r8)` → **capacity 100 is allocated at construction** | `gen.sh` |
| `d_vector_growth.txt` | `0x807bbcc` — growth: `cap<=3 -> 4`, then double until `cap >= need` | `gen.sh` |
| `d_vector_bounds.txt` | `0x807bac4` — the `THBVector.hpp` bounds/parameter check (identifies the container) | `gen.sh` |
| `d_decl_builder.txt` | `0x806fefc` — the declaration builder: `+0` key, `+4` name, `+9/+10` flags, `u16 id @ +12` | `gen.sh` |
| `gen.sh` | regenerates every `d_*.txt` (needs the `sh4qnx` container) and the two local reports | `./gen.sh` |

Base carve and its tools live in `analysis/cicroot/` (`CicHighEceUsaRoot.elf`, `elf.py`, `d.py`, `pv.py`).
`d.py` shells out to `docker exec sh4qnx` with `/sdk` mounted, so that container must be running.

## What this directory does *not* contain

The dumps stop at `0x084A7000`, one page before the second PT_LOAD. Every registry structure — the vector
object `0x084F92FC`, the pointer array `0x0850601C`, the declaration nodes `0x084BDA64` /
`0x084BDA24` / `0x084BDD20` — is *outside* them. The three absolute funcIds and the MoCCA liveness
counter `0x084AAFb4` still need the reads listed in `docs/CICROOT-LIVE.md` §7.
