# The emulator

`cic` is the one command. `cic --help` lists the groups; each has its own `--help`.

## Running a unit

A **unit** is an emulated car: a profile (which firmware, coding, flash and disk layout) plus its state in `var/units/<name>/`.

```sh
cic run [UNIT]                    # default unit: car; created from --profile (default f13-us) when new
cic run lab --headless --fresh    # no window; --fresh wipes the unit to its factory state first
cic run --app naa                 # boot with the app platform and native Android Auto (an installed car as the base)
cic run --app mirror --mirror car # shadow mode, see below
```

| option | meaning |
|---|---|
| `--profile NAME` | profile of a new unit |
| `--headless` | no window; control with `cic ctl` |
| `--app naa\|mirror` | boot a feature image; `--naa-conf FILE` applies naa.conf lines (with `--app naa`), `--mirror SRC` picks recorded sources or `car` |
| `--fresh` | wipe the unit first |
| `--snapshot auto\|off\|refresh` | use, ignore, or re-create the boot snapshot |
| `--watchdog car\|off` | the HMI watchdog model (below) |

Developer tuning (boot delays, key timing, ports, watchdog periods) is in `emulator/cic.toml`; any value can be set for one run as
`CIC_<SECTION>_<KEY>`, for example `CIC_BOOT_NETDELAY=20`.

## Units

```sh
cic unit list                  # name, profile, ports, running or not
cic unit create NAME [--profile P]
cic unit info NAME             # profile, state directory, forwarded ports, last guard report
cic unit reset NAME            # back to the factory state
cic unit delete NAME
```

A unit keeps: the emulated flash (EFS_RO, equalizing, HBpersistence, logistics: copies of the dump's partitions), an 80 GB sparse HDD with the
car's six partitions, and the settings the HMI hands to devices outside the head unit. Tests use throwaway units in `var/eph/`.

Every session writes a **guard report**: the flash copies are compared with their start-of-session state, and a guest tripwire watches
`mount -uw` windows of EFS_RO and writes to the coding store. A change to equalizing, HBpersistence or logistics, or to an existing EFS_RO file,
is reported as FORBIDDEN; a new plugin directory inside a `mount -uw` window is ALLOWED. This is how installer rehearsals are judged.

## Controlling a running unit

`cic ctl [--unit NAME] ...` talks to the unit's control socket (`var/ctl/`):

`key NAMES [--hold S]` (enter MENU BACK OPTION RADIO CD NAV TEL up right down left) · `rot N` · `shot [NAME]` · `sh COMMAND` (guest shell) ·
`logs [console|mtp|naa|apps] [-n N]` · `wait-line PATTERN` · `wait-quiet` · `inj LINE` (a fake-mtp line, for example `rot 1` or `click`) ·
`reset` (IOC reset; disks keep their state) · `status` · `quit`.

## Snapshots

A snapshot is the whole emulated machine (CPU, RAM, devices) plus the unit's disk files at the moment the HMI is ready. `cic test` and a pristine unit (new, or
`--fresh`) restore it instead of cold-booting; a unit that has booted before always cold-boots, because a snapshot cannot stand in for
its own disks. The key is a hash of everything that changes what the guest sees (QEMU binary, image,
QEMU arguments, profile and flash dumps, the factory HDD, the tool's own sources), so a stale snapshot is never used. `cic snapshot list|prune|clear` manage the store in `var/snapshots/`.

## The HMI watchdog

On the car, `CicHighEceUsa*` expects a heartbeat from HmiMain and resets the unit when it stops. `fake-mtp -W` plays that chain (`--watchdog car`,
the default): a hung HmiMain (`slay -h` in the guest) resets the unit 60-90 s later, a dead one at once; the reset is `CIC-IOC-RESET` on the
console and a QMP `system_reset`, then the normal bring-up runs again. On the real unit this chain is inferred from the firmware; no
on-car watchdog test has been logged (untested).

## What is real, what is faked

Real (from your dump, unmodified): the root image's kernel and libraries, HmiMain and the HMI's data, the layer manager, the car's
ksh/inetd/ftpd/telnetd/io-net, and the EFS_RO tools.

Replaced, because the hardware or the other control units are absent:

| faked | by | notes |
|---|---|---|
| CPU/board | patched QEMU `r2d` machine with `-cpu sh7785` | SH7785 interrupt controller, timers, serial; a second RAM bank; migration for snapshots |
| display | QEMU SM501 model plus the guest driver `devg-qsm501` | host layer compositor, video overlay, car video chain model (deinterlace, capture) |
| iDrive controller (ch4) | `fake-ch4` | keys arrive on a serial channel from the window or `cic ctl`; a recording can be replayed |
| MOST/MTP side (other control units) | `fake-mtp` | startup queue, rule files for devices outside the unit (settings values), heartbeat watchdog, an inject file |
| OTF trace agent | `fake-otf` | accepts and logs trace writes |
| coding store | `fake-eeprom` | serves `/dev/eeprom/Coding/...` from files generated from the profile's coding; writes are dropped and logged |
| video route | `fake-videoctrl` | the `dev-videoctrl` devctl interface (source, deinterlace, crop, capture) |
| flash | two QEMU NV windows under `devf-ram` | byte copies of the dump's flash partitions; the emulator never has `/dev/fs0*` (the guest script aborts if it exists) |
| HDD | IDE disk image | the six qnx6 partitions, formatted on a unit's first boot |
| NIC | SMC91C111 with host forwards | ftp, ssh, telnet and the 7331 trace port on 127.0.0.1 |
| coding | synthetic best-evidence US coding | not read from the car; REMOTE_HMI active so that plugins load |

## Features

- **Native Android Auto** (`--app naa`): the platform plus the `naa` app; the phone's head-unit server is reached through `adb forward tcp:5277 tcp:5277`
  and a relay on the Mac, the video through a host pipe and an SM501 overlay. See [native-apps.md](native-apps.md).
- **Shadow mode** (`cic mirror`, `--app mirror`): real or recorded CIC bus data fed into the emulator, read-only toward the car:
  `cic mirror replay SRC`, `cic mirror report SESSION`, `cic mirror selftest`; the live tap `cic mirror car` runs a read-only probe on a
  car over ssh and is for a session with you present. Notes: `car/tools/mirror/notes/`.

## Tests

`cic test [NAMES] [--jobs N] [--phone] [--keep] [--mode kill|suspend|idle]`. The boot tests run first and save the snapshots; the other
tests start from them. At most `[qemu] max_machines` QEMU processes run machine-wide. Results are in `var/runs/suite/<time>/`.
See [development.md](development.md) for what each test covers.
