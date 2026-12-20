# analysis/mocca-funcid/ — funcId derivation (T9), local only

Material **derived from the unit's firmware**. Do not commit (same class as `private/dumps/`, `CLAUDE.md` §7).
No VIN, no credentials. Basis of `docs/MOCCA-FUNCID.md`.

Target: `CicHighEceUsaRoot`, extent 4,946,792 B at IFS `0x4CAEF8`, sha256
`a3eb30d3d5b8c6e646fb9c0629e0aae15cf89a488fe864e5be8245d1360c7d4a`. Re-carve first if
`analysis/cicroot/CicHighEceUsaRoot.elf` is absent: `python3 analysis/cicroot/carve.py` (reads only
`private/dumps/flash-20261215/fs0p2.img`; needs `third_party/PCM-Forge/.../lzo1x.py`).

| File | What it is | How to regenerate |
|---|---|---|
| `registry.txt` | annotated disasm of every routine in the id path: declaration builders `0x806fefc`/`0x806ff4c`, singleton accessor `0x808c66c`, insert+id `0x808c6cc`, vector push `0x8066fa4`→`0x8066eb8`, de-register `0x806ff9c`→`0x808c6ac`→`0x8072998`(find `0x8072864` + erase `0x8068894`), implementation builder `0x8072ac0`→`0x80729f8`, parameter builder `0x807203c`, sender id source `0x806bc60` | `sh analysis/mocca-funcid/gen.sh` (runs `d.py` inside the `sh4qnx` docker container — it must exist with `/sdk` mounted) |
| `taste_sink.txt` | `CPVideoSinkDevImpl` collector, entry `0x81b7b18`, `+0x39a` bytes (the table the campaign called `0x81b7b10`) | same (`gen.sh`) |
| `taste_master.txt` | `CPVideoConnectionMasterDevImpl` collector, entry `0x81bfa80`, `+0x3a0` bytes (the campaign's `0x81bfb30`) | same (`gen.sh`) |
| `tables.tsv` | both declaration lists in execution order: ordinal, call site, node, name, builder kind. Machine-decoded from the instruction stream, independent of `objdump` | `python3 analysis/mocca-funcid/tables.py > analysis/mocca-funcid/tables.tsv` |
| `tables.py` | the decoder behind `tables.tsv` | — |
| `gen.sh` | regenerates every file above except itself | — |

Notes
- `d.py` needs the SDK objdump (`/opt/QNXsdk/.../sh-unknown-nto-qnx6.3.0-objdump`) **inside** the
  `sh4qnx` container; it slices the ELF, `docker cp`s the slice and disassembles with
  `--adjust-vma`. Nothing touches the car; the carve is read-only.
- `tables.tsv` shows which declarations carry an id (`DECL(id)`) and which do not
  (`impl(no id)`, `param(no id)`, `zero-init`), plus the mode-0 `DE-REGISTER` sites.
