# analysis/cicroot/ — `CicHighEceUsaRoot` carve and its analysis tools (local only)

Material **derived from the unit's firmware**. Do not commit (same class as `private/dumps/`, `CLAUDE.md` §7).
No VIN, no credentials, no key material. Basis of `docs/CICROOT-MOCCA.md`.

| File | What | How to regenerate |
|---|---|---|
| `CicHighEceUsaRoot.elf` | 4,946,792 B exact carve, sha256 `a3eb30d3d5b8c6e646fb9c0629e0aae15cf89a488fe864e5be8245d1360c7d4a` | `python3 analysis/cicroot/carve.py` (rewrites this file in place; reads only `private/dumps/flash-20261215/fs0p2.img`) |
| `carve.py` | boot-IFS LZO decompress + ELF extent check + sha256 | as above; needs `third_party/PCM-Forge/PCM4/tools/lzo1x.py` (path is hard-coded in the script) |
| `elf.py` | section-header-less SH-4 ELF reader: PT_LOAD map, `.dynsym`, PLT slot→import name | import as a module (`python3 -c "import elf as E; print(E.dyn)"`) |
| `d.py` | `d.py <addr> [len]` — annotated disassembly (pool literals resolved to import / string / code). Runs `sh-unknown-nto-qnx6.3.0-objdump` inside the running `sh4qnx` container (`docker exec`), so that container must exist with `/sdk` mounted | `python3 analysis/cicroot/d.py 0x81bf710 0x110` |
| `pv.py` | `pv.py <value>…` — finds every literal-pool slot holding a value and the instructions that load it (call-site finder) | `python3 analysis/cicroot/pv.py 0x8047b18` |
| `x.py` | string-address → pointer-word → pool-load xref chain | `python3 analysis/cicroot/x.py "buildVideoConnection"` |
| `taste_vs.txt`, `taste_cm.txt` | annotated disassembly of the two taste builders (video sink `0x81b7b10`, connection master `0x81bfb30`) | `python3 analysis/cicroot/d.py 0x81b7b10 0x300 > taste_vs.txt`; `… 0x81bfb30 0x320 > taste_cm.txt` |
| `keyfuncs.txt` | the function bodies quoted in `docs/CICROOT-MOCCA.md` (resmgr helper, `connectOpen`, dispatch pump, id assignment, build/remove adapters) | the `d.py` ranges listed in the header of each section of that file |

`d.py`/`pv.py`/`x.py` read `CicHighEceUsaRoot.elf` from their own directory. Container note: the SDK
objdump binary is 32-bit (`/sdk/host/linux/x86/usr/bin/sh-unknown-nto-qnx6.3.0-objdump`, mount
`/Users/isaacrivas10/Personal/bmw/third_party/downloads/qnx632-sdk` → `/sdk`).
