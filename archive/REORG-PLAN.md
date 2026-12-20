> Archived 2026-12-20: the reorganisation is done (phases 1 to 7); this is the plan as approved, kept for the record.

# Reorganisation plan (draft for review)

Status: **proposal, nothing moved yet.** Starts after the running work finishes. This file is archived when the reorganisation is done.

## Goals (from the user, 2026-12-19)
1. The project is a product, not a playground: version control, clear structure, clean user docs.
2. Folders are organised by component.
3. `cic-play` becomes a small, friendly runner. Features live in modules, not in one growing script.
4. Everything the emulator consumes sits in one place, so users can bring their own files.
5. Build notes are archived, not deleted. User docs are short and understandable.
6. Prototypes, probes, dumps and test residue are separated from the product. Residue goes to a gitignored folder.
7. Native plugins get their own folder, on a single shared platform: ONE shim (one plugin directory in flash, installed once) and ONE supervisor serve ALL apps. Each app is a program plus a manifest on the HDD; adding or updating an app is an ssh copy, with no flash write.

## Target layout

```
bmw/                          git repository
├── README.md                 what this is, quick start, links into docs/
├── CLAUDE.md                 safety rules (path edits proposed to the user, never made silently)
├── docs/                     USER + DEVELOPER documentation (short, current); docs/research/ holds the research notes
│   ├── getting-started.md     install deps, build, first run
│   ├── emulator.md            running, controls, control socket, units, profiles
│   ├── car-setup.md           base installer (shim + supervisor + ssh), the safety gates
│   ├── native-apps.md         native AA and how apps plug into the supervisor
│   ├── firmware.md            bring your own firmware: how to dump it, where to put it
│   └── development.md         layout, building, tests, how to add a fake or an app
├── emulator/                 everything that runs on the Mac side
│   ├── qemu/                  patches/ + build script (sources and build output are fetched/generated, gitignored)
│   ├── guest/                 code that runs inside the emulated CIC
│   │   ├── drivers/            devg-qsm501, qidle
│   │   ├── fakes/              mtp, ch4, otf, eeprom, videoctrl (+ their rule files)
│   │   └── boot/               guest boot scripts (one parameterised script, not a copy per feature)
│   ├── runner/                the cic-play Python package: cli, unit, display/keys, control socket, aa host, mirror bridge
│   └── tests/                 acceptance tests that drive the runner ONLY through its public interfaces
├── car/                      everything that is installed on or talks to a car
│   ├── installer/             base installer: stage, install, uninstall, verify
│   ├── platform/              the ONE shim plugin + the ONE supervisor (+ sshd packaging)
│   ├── apps/
│   │   └── naa/               native Android Auto: daemon, route module, naa.conf
│   └── tools/                 mirror tap, connect.py guard, ssh deploy
├── firmware/                 THE place for everything the emulator consumes
│   ├── profiles/<name>/       profile.json, coding input, environment recordings (f13-us ships)
│   ├── import/                scripts that turn a user's firmware dump into a profile's inputs
│   └── local/                 user-supplied firmware and extracted files (gitignored)
├── sdk/                      SH-4 QNX SDK container definition and build helpers
├── third_party/              external sources we build from (mbedTLS, AA repo...), gitignored or pinned
├── archive/                  kept, not shipped: probes, prototypes, build-process notes, old runners
├── private/                  gitignored: dumps, captures, anything from this specific car
└── var/                      gitignored: built images, unit state, test runs, logs, screenshots
```

## Where today's folders go
| today | goes to |
|---|---|
| `emu/patches`, `emu/qemu-src`, `emu/qemu-build` | `emulator/qemu/` (src + build gitignored under `var/`) |
| `emu/m3` (qsm501, qidle), `emu/fakes` | `emulator/guest/drivers`, `emulator/guest/fakes` |
| `emu/m4/etc/*.sh`, `emu/unit/guest` | `emulator/guest/boot/` (merged) |
| `emu/run/cic-play.py`, `cic-ctl.py`, `keybridge.py`, `emu/unit/*.py`, `emu/aa/hprelay.py`, `emu/mirror/mirror.py` | `emulator/runner/` (split into modules) |
| tests inside cic-play, `emu/naa/naatest.py`, `emu/mirror/mirrortest.py`, `tests/` | `emulator/tests/` |
| `emu/ifs` (spec builders, mkifs), `emu/m4v/coding`, `emu/unit/profiles` | `firmware/` (profiles + import) and `emulator/` (image builder) |
| `emu/ifs/out`, `emu/run` outputs, unit state | `var/` |
| `emu/installer` | `car/installer`; shim + cicsup → `car/platform` |
| `emu/naa` | `car/apps/naa` (merged onto `car/platform`) |
| `emu/mirror/p_mirror.c`, `probes/connect.py`, `bench/ssh-deploy.sh` | `car/tools` |
| `dumps/`, `captures/`, `clips/` | `private/` |
| `config/cic.env` | `car/tools` config (default credentials; still never printed) |
| `tools/` (clones), `_dl/` | `third_party/` (gitignored), SDK pieces → `sdk/` |
| `docs/`, `emu/*-notes`, `emu/review-*.md` (research findings) | `docs/research/` (user decision 2026-12-19; facts later distilled into the new `docs/`) |
| build-process / milestone notes | `archive/notes/` |
| FINDINGS.md | stays in `private/` (archived there later) |
| `analysis/`, `probes/`, `bench/`, `out/`, `cic-usb/`, `emu/m2`, `emu/m3b`, `emu/m3c`, `emu/doom`, `emu/app`, `emu/plugin`, `emu/aa` (repo plugin path), `emu/startup`, root json/txt leftovers | `archive/` |

## Code changes that come with it
1. **cic-play becomes the `cic` Typer CLI** (user decision 2026-12-19): a Python package with `pyproject.toml`, console script `cic`, installed into the project `.venv` (`pip install -e .`), dependencies pinned (Typer, Rich). Subcommands: `cic run`, `cic ctl …` (replaces cic-ctl.py), `cic unit list|create|reset|delete`, `cic firmware import`, `cic test …`, `cic car stage|install|ssh` (guarded). Car-side and guest-side Python (stage.py, installer helpers, guard) stays stdlib-only.
   Split into a package with one entry point. The modules cover units, display and keys, the control socket, AA, mirror and watchdog. Options are grouped, with sensible defaults. Every test goes through the public interface (control socket and CLI). Side runners (m5-run, app-play, doom-play, wd-test) are folded in or archived.
   - **Flags are rewritten, not carried over.** The flag set is designed from what a user does: start a unit, choose a profile, enable features, connect a phone, control it from outside. Test-only, debug and internal tuning flags (wd tick/grace, key waits, ports, thresholds…) move to a config file or a `--debug`/developer section, or are deleted when nothing needs them. Flag names are consistent, every flag has a one-line help, and `--help` fits on one screen.
   - **Comments are rewritten.** Code comments explain what the code does and why, briefly. Run tags, dates, agent histories, evidence chains and "proven in run X" notes are removed from the code: they belong in the archived notes, not the source. The module docstrings say what each module is for.
1b. **Boot snapshots** (user decision 2026-12-19): `cic` can save the emulator state once the HMI is up (per profile + image build, stored under `var/`, invalidated automatically when the image, QEMU build or profile changes) and start a unit or a test from it in seconds. Tests use snapshots by default; tests that measure boot behaviour (watchdog, boot timings, installer reboots) still cold-boot. Persistent units: a snapshot is only valid together with the disk state it was taken with, so user units cold-boot unless the snapshot and disks are a matching pair.
2. **One shim and one supervisor:** AppShim/cicsup merged with NaaShim/naasup. Apps register with the supervisor from the HDD.
3. **One guest boot script,** parameterised by profile and features, instead of cic.sh, cic-naa.sh, cic-aa.sh and so on.
4. **All paths come from one config module:** no file reaches into another component's folder with `../../`.
5. **Firmware handling:** emulator inputs resolve through the profile. A missing file is a clear error that says what to put where.

## How it is done safely
- **Git first:** `git init` with a strict `.gitignore` (private/, var/, third_party/, firmware/local/, *.env). A baseline listing is shown to you before any commit. Commits are made only with your approval.
- **Phase by phase:** each phase ends with the full acceptance suite green:
  - accept, nav, settings, displayoff;
  - naa (phone), naaroute, naaconf, mirror;
  - watchdog kill, installer rehearsal.
- **Moves keep history:** `git mv` after the first commit.
- **CLAUDE.md:** path edits (dumps/ → private/dumps/ etc.) are proposed to you as a diff and applied only with your approval.
- **Dumps:** they are moved, never modified, and checksums are verified before and after.

## Phases
1. git init + .gitignore + baseline commit (with your approval). Residue → `var/`.
2. `private/`, `archive/`, `third_party/` moves (data only, no code changes). Fix references. Tests.
3. `emulator/` + `firmware/`: move code, add a central paths module, one boot script. Tests.
4. `cic-play` package refactor + tests on public interfaces. Fold side runners. Tests.
5. `car/`: installer + one shim/supervisor + naa as the first app. Installer rehearsal + naa tests.
6. Research docs move to `docs/research/`; build-process notes and prototypes to `archive/`. New `docs/` + README written from them.
7. Firmware and dumps (user decisions 2026-12-20):
   - USB dump path back in the product: `archive/cic-usb/` → `car/usb/` (readable sources, encoder, README; cleaned up, one source per script). `cic usb prepare <stick>` builds/encodes `copie_scr.sh` + payload onto the stick and verifies it; `cic usb import <stick>` reads the dump back into a profile under `firmware/local/<name>`. Releases ship a ready-made stick zip (deterministic, identical to `cic usb prepare` output).
   - `cic firmware import` for the ssh path; both paths end in a profile that `cic run --profile <name>` boots.
   - The user's car dumps may be committed (user: nothing private). First: a personal-data scan of the dumps (HDD especially: phonebooks, call lists, Bluetooth link keys, nav history/addresses, last position), listed by path/type only, never contents; the user decides include / delete / reset to factory per item. Storage: Git LFS or a checksummed separate download (2.4 GB), not plain git. Needs a narrow CLAUDE.md §7 amendment approved by the user; captures and FINDINGS.md stay private unless the user says otherwise.
   - List what the emulator needs to boot; the committed dump becomes the out-of-box default profile.
   - `docs/firmware.md`: three ways in (ssh dump, USB stick, default profile).
   - **Done (code and docs):** `car/usb/`, `cic usb prepare|import|zip`, `cic firmware import|list`, `needs.txt` + `carfs.map` in the profile, `cic image build --profile`; tests `usb`, `firmware-import`, `import-boot`. **Still open:** the user's include/delete/reset decisions from the personal-data scan, committing any dump data (storage, CLAUDE.md §7), the default profile out of the box, `mtp-queue.txt` and coding for other cars.

## Open questions for later
- Which dump files the emulator actually needs to boot. This decides what can leave `private/` (phase 7).
- Licence of our own code, and how third-party pieces (PolyForm NC libcicaa, QEMU GPL patches) are kept separate.
