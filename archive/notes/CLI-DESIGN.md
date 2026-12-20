# `cic` command-line tool: design (phase 4)

This is the design of the `cic` tool that replaced `cic-play.py`, `cic-ctl.py`, `m5-run.py`, `wd-test.py` and `suite.py`; no wrappers or old entry points remain. Section "As built" at the end lists where the implementation differs from the first design.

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
| `features/` | `watchdog.py`, `aa.py` (phone relay + video sink), `naa.py` (naa.conf staging, logs), `mirror.py` (bridge hookup), `mirror_bridge.py` (the bridge itself; `cic mirror` runs it standalone) |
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
| `naa` | `--test naa` | yes |
| `apps` | (new: the platform with two apps, car/platform) | no |
| `installer` | `car/installer/rehearse.py full` (stays in car/installer until phase 5; `cic test installer` calls it) | no |
| `guard` | `emu/unit/negtest.py` | no |

## Code style for the rewrite
- Comments say briefly what the code does and why. Remove run tags, dates, "proven in run X" notes and evidence chains; they belong in the archived notes.
- Each module has a docstring saying what it is for.
- Type hints on public functions.
- No dead code, no compatibility shims, no flags nothing uses.

## As built (phase 4)
- `session.py` holds `cic run` (building the run, booting, serving the control socket); `suite.py` is `cic test`; `tests/harness.py` is the shared test harness (`Test`, `Emu` = one `cic run` process driven through the control client). `paths.py` stays at `emulator/paths.py` (declared as a top-level module in `pyproject.toml`), `paths.sh` beside it.
- Hidden `cic run` options for tests and developers: `--ephemeral` (throwaway unit), `--out DIR` (run directory, default `var/runs/run/<time>`), `--image FILE`. Developer tuning is `emulator/cic.toml`; any value can be overridden for one run as `CIC_<SECTION>_<KEY>` (the installer and guard tests use `CIC_BOOT_NETDELAY=20`; the mirror test uses `CIC_MIRROR_AUTOSTART=0` so it starts feeding with `ctl mirror live` after its guest tools run).
- Control socket: `var/ctl/<unit>-<pid>.sock`. Besides the commands of `cic ctl` it serves what the client library needs: `console-size`, `console-from OFFSET`, `sh-nowait`, `mirror live|dump|stats|status`, `aa disconnect`; `status` reports boot timings, the snapshot, resets and the AA file paths.
- Screenshots are `<out>/shot-<name>.png/.ppm`; the guest has no `tail`, so `ctl logs mtp|naa` cuts the last lines on the Mac.
- Units of tests are named `<test>-<n>-<pid>`; the settings test uses a persistent unit (created `--fresh`, restarted once, deleted) because its subject is the restart.
- Tests: `boot`, `boot-installer` (network delay 20: the configuration of `installer` and `guard`) and `boot-naa` are the three definitive boot tests. `input` (formerly m5-run) now runs on the default unit image through `ctl inj`, so the `plain` image is no longer used by any test. `watchdog` has `kill` (default), `suspend` and `idle`; the old `crash` and `late` modes (G2 plugin boot loop on `cic-wdplug.ifs`) are not ported. `guard` calls `emulator/runner/negtest.py`, which stays there with `otftxt.py` and `evidence/`.
- `--no-hmi-watchdog`, `--aa-auto`, `--reg-extra` were dropped (nothing used them); `--mirror` and `--naa-conf` need `--app mirror|naa`.
- A snapshot key hashes the package's guest-facing sources and `emulator/cic/features/mirror_bridge.py`: any edit gives a new key, so the next run of each configuration cold boots once.
