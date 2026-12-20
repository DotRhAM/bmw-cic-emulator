# `cic run`: the whole CIC in a window (2026-12-18, units 2026-12-19, CLI 2026-12-19)

The runner is the `cic` command (package `emulator/cic`, design `emulator/CLI-DESIGN.md`, install: `python3 -m venv .venv && .venv/bin/pip
install -e .`). Older notes name the scripts it replaced: `cic-play.py` = `cic run`, `cic-ctl.py` = `cic ctl`, `cic-play.py --test X` =
`cic test X`, `m5-run.py` = `cic test input`, `wd-test.py` = `cic test watchdog`, `suite.py` = `cic test`.

`cic run` boots **the emulated car unit `car`** (profile `f13-us`, image `var/images/cic.ifs`, built by `cic image build unit`; details
`emu/unit-notes/unit.md`): the car's flash file systems (EFS_RO read-only at boot, HBpersistence, equalizing, logistics) from byte copies
of the dumps, a persistent qnx6 HDD with the car's mounts, and the car's network (netinit.sh, inetd: ftp + telnet; ssh once the
installer is on the unit). State (flash, HDD, settings) lives in `var/units/car/` and survives quitting. It opens ONE QEMU window (type
into it), prints the unit's forwarded ports (ftp/ssh/telnet/7331/console, unique per unit), the console (`nc localhost <port>`) and the
control socket, and runs the NetworkMaster bootstrap once the menu is drawn (~1-2 min cold; ~1 s from a boot snapshot).

| command / option | what |
|---|---|
| `cic run [NAME]` | another unit (own disks, own ports); `--profile P` for a new one, `--fresh` wipes it to the factory state |
| `--headless` | no window at all; drive it with `cic ctl` |
| `--app naa\|aa\|mirror` | boot with that feature (own image: `cic-naa.ifs`, `cic-aa.ifs`, `cic-mirror.ifs`); `--naa-conf FILE`, `--mirror car\|SRC,..` |
| `--snapshot auto\|off\|refresh` | boot snapshots (`emu/play-notes/snapshots.md`): auto = start from the HMI-ready snapshot of this exact configuration when one is valid, else cold boot and save one |
| `--watchdog car\|off` | HMI watchdog model (`emu/m4-notes/watchdog-model.md`): a hung or dead HmiMain resets the emulated unit as on the car |
| `cic unit list\|create\|info\|reset\|delete` | units |
| `cic image build [all\|unit\|naa\|aa\|mirror\|plain]`, `cic qemu build`, `cic snapshot list\|prune\|clear` | images, QEMU, snapshots |
| `cic test [NAMES] [--jobs N] [--phone]` | the acceptance tests (below) |

Developer tuning (network delay, watchdog timing, key timing, ports of the phone relay and the mirror) lives in `emulator/cic.toml`; any
value can be set for one run as `CIC_<SECTION>_<KEY>`, e.g. `CIC_BOOT_NETDELAY=20`.

**Control socket** (on by default, windowed and headless, `var/ctl/<unit>-<pid>.sock`): `cic ctl [--unit NAME] CMD` with `key NAME..`
(`--hold S`), `rot N`, `shot [NAME]` (png path), `wait-quiet`, `sh CMD` (guest shell, output back), `logs console|mtp|naa`, `wait-line
PATTERN`, `inj LINE`, `status` (json), `reset` (IOC reset), `quit`. Tests drive the emulator only through this socket and the unit API.

**Car tools against the emulator:** `CIC_TARGET=emu` (unit car) or `CIC_TARGET=emu:NAME` makes `car/tools/connect.py` (guard active),
`car/installer/stage.py` and `car/installer/rehearse.py` use the unit's forwarded ports and EMULATOR-ONLY credentials (from the
unit's `target.env`). Unset = the car, unchanged.

**Guard report:** every session ends with a `[guard]` line and `units/<name>/guard/guard-*.json`: changed flash units per car
partition, EFS_RO `mount -uw` windows with duration and verdict, coding-store writes, FORBIDDEN total (`emu/unit-notes/unit.md` 7).

Images without the unit bring-up (`--app aa|naa|mirror`) run without network and persistent disks (they say so at start).

One key event, both paths (as on the car): host key -> `/dev/ser2` frame -> `fake-ch4 -S -M /dev/shmem/inj` -> (a) CH4 message (raw
IOC path) and (b) a fake-mtp inject line (`rot +-1`, `press`/`release`, `pad DIR`, `key N`) that fake-mtp (`-i /dev/shmem/inj`, polls every
50 ms) turns into MOST telegrams for HmiMain.

## Tests (`cic test`)
`boot`, `boot-installer`, `boot-naa` first (a cold boot from scratch each, saving the snapshot every other test of that configuration
starts from), then in parallel: `installer`, `guard`, `naa-conf`, `naa-ui`, `nav`, `settings`, `mirror`, `watchdog`, `displayoff`, `accept`,
`naa-route`, `input`. With `--phone`: `naa`, `aa`, `aa-cpu` (the phone through `adb forward tcp:5277 tcp:5277`). Results and logs:
`var/runs/suite/<time>/`. `cic test watchdog --mode suspend|idle` runs the other watchdog scenarios.
- Every run with snapshots on prints `[snapshot] restore|create|cold: why`, a health line at HMI-ready and, at the end, heartbeats
  answered / watchdog failures / IOC resets since HMI-ready.
- A unit restores only while it is pristine (new or `--fresh`, never booted); your unit `car` after its first session cold boots (it says why).
