# analysis/inputown/ — `dev-ipc` carve and the devctl/semantics evidence

Material **derived from the unit's firmware**. Local only — same handling class as `private/dumps/`
(see `analysis/README.md` and `CLAUDE.md` §7). No VIN, no key material, no credentials.
Supports `docs/INPUT-OWNERSHIP.md`.

Input is read-only: `private/dumps/flash-20261215/fs0p2.img`. The binary is carved out of the **compressed
boot IFS at the start of that image** (LZO block chain from the QNX6 startup header, then the IFS
directory offsets) — the same method as `analysis/lmgr-server/` and `docs/HMIMAIN-VIDEO-PATH.md` §1.
`fs0p2` is the **fallback** image; the live `/usr` may differ (HMIMAIN-VIDEO-PATH §1.5).

## Recorded hashes (verify before trusting anything here)

| file | IFS entry | offset (decompressed IFS) | size | sha256 |
|---|---|---|---|---|
| `dev-ipc.elf` | `usr/bin/dev-ipc` | `0x3aeef8` | 69,632 | `9a56fa8dfbd94df7e5f9e0b9db7d6b6fcb7e34ebbea6f050b3da7970fc32be7e` |
| `dev-videoctrl.elf` | `usr/bin/dev-videoctrl` | `0x3bfef8` | 49,152 | `9a881b937637cd6eb039cfa5827f20a4dea1926dd153e30939c48f329aed7431` |
| *(not persisted)* `dev-videowatchdog.elf` | `usr/bin/dev-videowatchdog` | `0x3e7ef8` | 40,960 | `b3f19cd20b630a657ccbc126316ba3262884731813fb22b45528c950c4a60f20` |
| *(not persisted)* `vdev-tunnelipc.elf` | `usr/bin/vdev-tunnelipc` | `0x442ef8` | 32,768 | `70a4e1706e67559959a0a2665d40ee5730fdc914da5a1d346e58ee727302ab9a` |

ELF facts (checked by the carve): ELF32 LE, `e_machine=42` (SH-4), `e_type=2`, `e_shnum=0`,
`dev-ipc` entry `0x08041860`, base `0x08040000`. `dev-ipc` still carries a `QNX_info` section
(`NAME=dev-ipc`, `DATE=2006/11/03`, `PLABEL=PL_qnx_dev-ipc_06445A`).

## Files

| file | what it is | regenerate with |
|---|---|---|
| `carve.py` | carves all four entries, checks the ELF header and phdr span, prints sha256 | `python3 carve.py "$TMPDIR/opencode/inputown"` |
| `dev-ipc.elf` | the carve (69,632 B) | `python3 carve.py .` then keep this file |
| `dev-videoctrl.elf` | the carve (49,152 B), the vcap server — **not** an input path | same |
| `elf.py` | section-header-less ELF reader: `syms`, `plt`, `dump` (imports are the only symbols) | `python3 elf.py syms dev-ipc.elf` |
| `dis.py` | annotated SH-4 disassembly of an address range; resolves PLT stubs to import names and literals to strings | `python3 dis.py dev-ipc.elf 0x08049680 0x08049940` |
| `chain.py` | writes `ipc-chain.txt`: the 17 instruction windows the document cites | `python3 chain.py dev-ipc.elf > ipc-chain.txt` |
| `ipc-chain.txt` | annotated disassembly, window by window | as above |

## Tooling prerequisite

`dis.py` shells out to the QNX SH-4 objdump inside the `sh4qnx` container (image
`bmw-cic-sh4-sdk:qnx632`). It copies the ELF itself, so only the container must exist:

    docker start sh4qnx

The QNX objdump **refuses these ELFs** ("File format not recognized": QNX 6.3 `e_flags`), so `dis.py`
slices a range and runs `objdump -D -b binary -m sh4 --adjust-vma=<range start>` — never the whole
binary at once. `ipc-test` (the vendor client, for devctl corroboration) *is* accepted by the
objdump directly:

    docker cp private/dumps/live-ftp-20261215/mnt/EFS_RO/opt/bin/ipc-test sh4qnx:/work/ipctest.elf
    docker exec sh4qnx sh -c 'sh-unknown-nto-qnx6.3.0-objdump -D /work/ipctest.elf'

## Audit recipe for every claim in `docs/INPUT-OWNERSHIP.md`

1. `python3 carve.py <outdir>` → `ALL CHECKS PASSED`; compare the sha256 lines above.
2. Structures/addresses: `python3 dis.py dev-ipc.elf <start> <end>`, e.g. the devctl chain
   `0x08049680–0x08049940`, the read handler `0x08049100–0x080492a0`.
3. Strings and their VAs: `strings -a -t x dev-ipc.elf | grep …`, then VA = file offset + `0x08040000`.
4. Import resolution: `python3 elf.py plt dev-ipc.elf` (84 JMPREL entries; stub VAs are the
   `sym_value` column, 12 bytes apart).
5. Vendor corroboration: `ipc-test` above, plus `private/dumps/live-ftp-20261215/mnt/EFS_RO/opt/bin/iocecho.ipc`
   (a plain-text script documenting `setPriority`, `startup`, `shutdown`).
6. Config: `private/dumps/CICDUMP-20261215-1321/info/starter.cfg` (dev-ipc arguments, interface numbers).

## Scratch (not persisted)

`$TMPDIR/opencode/inputown/` holds the working carves, `ipc.dis` (whole-file annotated dump,
~30k lines), `vctrl.dis`, and `ipctest.dis`.
