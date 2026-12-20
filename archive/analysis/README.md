# analysis/ — derived binaries and disassembly (local only)

Material **extracted from or derived from the unit's firmware** and kept so that the findings in
`docs/` can be re-checked. **Do not commit this folder.** It holds third-party (BMW/Harman/QNX)
code, the same class as `private/dumps/` (CLAUDE.md §7). It contains no VIN, passwords or key material.

## lmgr-server/ (2026-12-17) — basis of `docs/LMGR-SERVER-FINDINGS.md`

| File | What | How to regenerate |
|---|---|---|
| `layermanager.elf` | layermanager server, 237,568 B, IFS entry `usr/bin/layermanager` at offset 0x44aef8 of the decompressed boot IFS in `fs0p2.img` | `python3 probes/lmgr/extract_lm.py private/dumps/flash-20261215/fs0p2.img analysis/lmgr-server/layermanager.elf` (byte-exact, re-verified 2026-12-17) |
| `srv.dis` | raw SH-4 disassembly of the server | `probes/lmgr/dis2.sh` (SDK objdump in the build container) |
| `srv.ann` | disassembly annotated with PLT names and string literals | `probes/lmgr/srvann.py` (uses `srvplt.json` from `srvplt.py`) |
| `srv.dyn`, `srv.rel`, `srvplt.json`, `rel.txt` | dynamic section, relocations, PLT-to-name map | `srvplt.py`, `rel.py` |
| `carmine/devg-carmine.so`, `carm.dis`, `prog.txt` | Carmine display driver and its disassembly; `prog.txt` = layer-programming path, which shows the driver does no scaling arithmetic | copied from the root IFS the same way |

`probes/lmgr/ifs_list.py IMAGE` lists every IFS entry; set `OUT_TSV=file` for a table.
