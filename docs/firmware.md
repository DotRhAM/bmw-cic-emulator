# Firmware: what the emulator needs

The emulator runs your unit's own firmware. This repository ships none of it: no flash image, no HMI binary, no library of the car. You
bring a dump of your own head unit and the build reads from it.

**Status:** a dump is turned into emulator inputs by hand today. A `cic firmware import` command that does this and checks what is missing is
**planned** (it does not exist yet). This page describes where things are expected now.

## Profiles

A profile is one directory, `firmware/profiles/<name>/`, describing one car:

```
profile.json     the pieces below
coding.args      the coding input the unit's coding store is generated from
recordings/      environment recordings the emulator replays (iDrive controller frames)
```

`profile.json` has: `name`, `image` (the boot image the profile uses), `firmware` (where the HMI userland comes from), `coding` (the coding
arguments and settings), `flash` (the directory of the flash partition images, their size unit and the two QEMU NV windows they map to) and
`hdd` (disk model, sector count, the six partitions, seed). `f13-us` is the profile that ships (a BMW F13 CIC with US coding). The coding
in it is **synthetic**, assembled from best evidence, not read from a car; REMOTE_HMI is set active so that plugins load.

`cic run --profile NAME` and `cic unit create --profile NAME` use a profile. A new car variant is a new directory with its own
`profile.json` and `coding.args`; the tools in `firmware/tools/` (`mkcoding_v.py`, `mkcod.py`, `mkmtpqueue.py`, `cafd/`) generate coding
blocks and the startup queue from your HMI binary.

## Where the inputs go

Gitignored, never committed:

| path | content | used for |
|---|---|---|
| `private/dumps/flash-<date>/fs0p1.img`, `fs0p2.img`, `fs0p3.img`, `fs0p5.img`, `fs0p6.img` | byte copies of the car's flash partitions (equalizing, root image, EFS_RO, HBpersistence, logistics) | the emulated flash windows, the root IFS the guest boots |
| `private/dumps/hdd-<date>/root`, `usr`, `EFS_RO` | file trees from the unit (`/`, `/usr`, `/mnt/EFS_RO`) | the HMI, libraries and tools in the boot image |
| `private/dumps/lib-<date>/lib` | the car's `/lib` | Android Auto images only (USB and audio libraries) |
| `firmware/local/<profile>/carfs/` | files extracted from the root image: `ifs/` (procnto, libc, ksh ...), `hmi/` (HmiMain, mtp-queue), `sdk/`, `layermanager.cfg.car` | the boot image's base specs (`emulator/image/base/*.json` refer to it as `${CARFS}`) |
| `firmware/local/<profile>/installer-carfs/` | the car's tools used by the installer rehearsal (EFS_RO tools, root files) | `mkimg-unit.sh` (also `--apps`) |
| `firmware/local/<profile>/aa-carfs/` | the car's `io-usb`, `libusbdi`, `libasound`, `devu-ohci` | created by `python3 firmware/tools/extract_aa_carfs.py [PROFILE]` (read-only from the dumps) |
| `firmware/local/<profile>/HmiMain.elf` | the running HMI binary carved from the root image | the installer's P1 identity hashes (`car/installer/stage.py`) |

The dump directory names with dates are the ones `profile.json` names (`flash.dir`, `firmware.*`); change the profile, not the code, if
yours differ. The partition map and how the dumps were made are in `docs/research/CIC-DUMP-FORENSIC-REVIEW.md` and
`docs/research/BOOT-CHAIN.md`. Reading a dump never writes to it, and no tool in this repository writes to `private/dumps`.

## Not from the car

- The QNX 6.3.2 SDK (`third_party/downloads/qnx632-sdk`): compiler and a few SDK-only devices (`devf-ram`, the IDE and SMC91C111 drivers, ksh
  helpers). It is a separate licence from your car's firmware.
- The Android Auto library `third_party/bmw-cic-androidauto` (cloned by you, under its own licence) for native AA.

## Getting the dump

Dumping a car's flash needs a service-level session on the unit and is covered by `CLAUDE.md`'s safety rules (read-only copies: `cp` from the
device to a file, then FTP). The procedure used for the reference car is in `docs/research/CIC-CONNECT-RUNBOOK.md`; it is a read-only
procedure and still needs you present.
