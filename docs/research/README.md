# Research notes

Findings about the CIC firmware, the HMI, the car's buses and how the emulator models them. They are the record of how the project
learned what it knows; the user guides in `docs/` are distilled from them.

Rules for this folder:
- The notes keep their original text. When a claim turns out wrong, a correction is appended (CLAUDE.md section 8); nothing is silently rewritten.
- Treat every claim as a hypothesis until it is re-checked against a dump or a logged test. Evidence labels (proven, inferred, untested) say how far a claim was taken.
- Paths inside the notes are the paths of the time they were written. Where they differ today:

| path in the notes | today |
|---|---|
| `docs/X.md` | `docs/research/X.md` (the Doom notes are in `archive/notes/`) |
| `emu/<name>-notes/` | `docs/research/emulator/<name>-notes/` (`play-notes`, `doom-notes`: `archive/notes/`) |
| `emu/patches/`, `emu/fakes/`, `emu/startup/` | `emulator/qemu/patches/`, `emulator/guest/fakes/`, `emulator/guest/startup/` |
| `emu/*` (milestone prototypes, runners, specs) | `archive/emu/` |
| `analysis/`, `probes/`, `bench/` | `archive/analysis/`, `archive/probes/`, `archive/bench/` |
| `dumps/`, `captures/` | `private/dumps/`, `private/captures/` |

Start with `INDEX.md`; `BOOT-CHAIN.md`, `CICROOT-LIVE.md` and `LEDGER.md` are the notes the safety rules in `CLAUDE.md` cite.
