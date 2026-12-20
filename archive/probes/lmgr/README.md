# probes/lmgr — offline analysis scripts for the layermanager server

Read-only with respect to `private/dumps/`: each script opens images for reading and writes only to the
output path you give it, or to the current directory. Outputs go to `analysis/lmgr-server/` (see
`analysis/README.md`). Some scripts were written ad hoc during the 2026-12-17 analysis and may
still assume the current directory contains their inputs.

- `ifs_list.py IMAGE` — list QNX IFS entries (needs `third_party/PCM-Forge/PCM4/tools/lzo1x.py`)
- `extract_lm.py IMAGE OUT.elf` — extract `usr/bin/layermanager`
- `dis2.sh`, `srvplt.py`, `srvann.py`, `ann.py`, `rel.py` — disassemble and annotate
