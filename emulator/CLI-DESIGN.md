# `cic` command-line tool: design (phase 4)

This is the target for `emulator/runner/cic-play.py`, `cic-ctl.py`, `m5-run.py`, `wd-test.py` and `suite.py`. It replaces all five; no wrappers or old entry points stay behind.

## Packaging
- Python package `emulator/cic/` (import name `cic`), declared in a repo-root `pyproject.toml` (project `cic-emulator`, Python ≥ 3.12, console script `cic = cic.cli:app`).
- Runtime dependencies: `typer`, `rich`. Everything else is stdlib. Versions are pinned (`>=x,<y`).
- Installed in the project venv: `python3 -m venv .venv && .venv/bin/pip install -e .`.
- `emulator/paths.py` stays the single source of locations. The package imports it, or it moves to `cic/paths.py` with `paths.sh` kept beside it for shell scripts.
- Car-side and guest-side Python (installer payload helpers, stage.py, guard) stays stdlib-only and never imports typer.

## Modules (one responsibility each)
| module | responsibility |
|---|---|
| `cli.py` | Typer app: argument parsing and help text only, no logic |
| `config.py` | developer tuning from `emulator/cic.toml` (ports, timeouts, watchdog tick/grace, key timing), with defaults when the file is absent |
| `qemu.py` | starting and stopping QEMU, QMP, chardevs, screenshots (from qemuhost.py) |
| `guest.py` | serial console: typing, `sh` command round trips, console history, the boot sequence (`CIC_*` exports, `cic.sh`), nm_bootstrap |
| `unit.py` | units: create, list, reset, delete, info; profile binding; disks; target.env; generates `emu.env` (emulator-only credentials) when missing |
| `snapshot.py` | as today |
| `keys.py` | key names and timing (from keybridge.py) |
| `control.py` | control socket server (inside `cic run`) and client (`cic ctl`) |
| `screen.py` | screenshot helpers: ppm reading, diffs, `sel_row`, settle/quiet waits, slider finding |
| `features/` | `watchdog.py`, `aa.py` (phone relay + video sink), `naa.py` (naa.conf staging, logs), `mirror.py` (bridge hookup) |
| `guard.py` | the guard report (from unit/guard.py) |
| `tests/` | acceptance tests, one module each; see below |
| `suite.py` | runs tests: boot tests first, then the rest in parallel |

## Commands
```
cic run [UNIT]                     start a unit (default unit "car"), window + keyboard
    --profile NAME                 profile for a new unit (default f13-us)
    --headless                     no window
    --app naa|aa|mirror            boot with that feature (one at a time, as today)
    --naa-conf FILE                naa.conf lines to apply (with --app naa)
    --mirror SRC                   recorded source(s) or "car" (with --app mirror)
    --fresh                        wipe the unit first
    --snapshot auto|off|refresh    default auto
    --watchdog car|off             HMI watchdog model (default car)

cic ctl [--unit NAME] COMMAND      control a running unit
    key NAME [--hold S] | rot N | shot [NAME] | sh CMD | logs [console|mtp|naa]
    wait-quiet | status | quit

cic unit list | create NAME [--profile P] | info NAME | reset NAME | delete NAME
cic image build [all|unit|naa|aa|mirror|plain]
cic qemu build
cic snapshot list | prune | clear
cic test [NAMES...] [--jobs N] [--phone] [--keep]    default: all non-phone tests
```
- `--help` for each command fits on one screen.
- Every option has a one-line help.
- Names are consistent: kebab-case, no abbreviations except `naa`/`aa`.

## What disappears from the user surface
- **Move to `cic.toml` or test-module constants:** `--tag` and `--out` (runs go to `var/runs/<test>/<timestamp>`), console and other ports (allocated automatically, printed at start), `--menu-wait`, `--key-wait`, `--wd-tick`, `--wd-grace`, `--min-px`, `--min-rail`, `--nav-rounds`, `--nav-wait`, `--aa-ports`, `--aa-phone-port`, `--aa-wait`, `--aa-settle`, `--aa-start`, `--aa-auto`, `--reg-extra`, `--netdelay`, `--mirror-port`, `--mirror-out`, `--mirror-knob`, `--mirror-speed`, `--mirror-seconds`, `--mirror-trace`, `--naa-entry`, `--ifs`, `--qemu`, `--console-port`, `--window`.
- **Become values of other options:** `--no-hmi-watchdog` and `--hmi-wd` become `--watchdog car|off`. `--naa`/`--aa` become `--app`. `--naa-mode` becomes a line in `--naa-conf`.
- `--ephemeral` is internal: tests always use ephemeral units.

## Tests (`cic test`)
Every test drives the emulator through the same public interfaces a user has: the `control` client and the `unit` API. Tests do not reach into QEMU or console internals.

| name | from | phone |
|---|---|---|
| `boot` (per image flavour) | `--test boot` | no |
| `accept` | `--test accept` | no |
| `nav` | `--test nav` | no |
| `settings` | `--test settings` (slider found by scanning, not fixed pixels) | no |
| `displayoff` | `--test displayoff` | no |
| `input` | m5-run.py acceptance | no |
| `watchdog` | wd-test.py kill (suspend/crash/late are `cic test watchdog --mode …`) | no |
| `mirror` | `--test mirror` | no |
| `naa-route`, `naa-conf`, `naa-ui` | `--test naaroute/naaconf/naaui` | no |
| `naa`, `aa`, `aa-cpu` | `--test naa/aa/aacpu` | yes |
| `installer` | `emu/installer/rehearse.py full` (stays in emu/installer until phase 5; `cic test installer` calls it) | no |
| `guard` | `emu/unit/negtest.py` | no |

## Code style for the rewrite
- Comments say briefly what the code does and why. Remove run tags, dates, "proven in run X" notes and evidence chains; they belong in the archived notes.
- Each module has a docstring saying what it is for.
- Type hints on public functions.
- No dead code, no compatibility shims, no flags nothing uses.
