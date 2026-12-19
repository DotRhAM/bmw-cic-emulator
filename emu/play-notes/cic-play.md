# cic-play: the whole CIC in a window (2026-12-18, units 2026-12-19)

`cd emu/run && ./cic-play.py` boots **the emulated car unit `car`** (profile `f13-us`, image `var/images/cic.ifs`, built by
`sh emulator/image/mkimg-unit.sh`; details `emu/unit-notes/unit.md`): the car's flash file systems (EFS_RO read-only at boot,
HBpersistence, equalizing, logistics) from byte copies of the dumps, a persistent qnx6 HDD with the car's mounts, and the car's
network (netinit.sh, inetd: ftp + telnet; ssh once the installer is on the unit). Its state (flash, HDD, settings) lives in
`var/units/car/` and survives quitting. It opens ONE QEMU window (type into it), prints the unit's forwarded ports
(ftp/ssh/telnet/7331/console, unique per unit, up to 4 QEMUs on the Mac), the console (`nc localhost <port>`) and the control socket,
runs the m5 `nm_bootstrap` once the menu is drawn (~1-2 min cold; ~1 s from a boot snapshot, below), then F1 / D starts Doom over
the running HMI; Backspace quits Doom.

| option | what |
|---|---|
| `--unit NAME` | another unit (own disks, own ports); `--fresh` wipes it to the factory state; `--ephemeral` = throwaway (every `--test` default) |
| `--headless` | no window at all; drive it with the control socket |
| `--netdelay S` | network comes up S s after the HMI launch (default 45; the car: ~24 s after HMIReady) |
| `--snapshot auto\|off\|refresh` | boot snapshots (`emu/play-notes/snapshots.md`): auto = start from the HMI-ready snapshot of this exact configuration when one is valid, else cold boot and save one; off = always cold; refresh = cold boot and save again |

**Control socket** (on by default, windowed and headless): `python3 emulator/runner/cic-ctl.py [--unit NAME] CMD` with `key NAME..`
(keybridge names), `hold NAME SECS`, `rot N`, `shot NAME` (png path), `wait-quiet`, `sh CMD` (guest shell, output back),
`mtplog [N]`, `inj LINE`, `status` (json), `reset` (IOC reset), `quit`, `replay FILE` (client side). Replaces `m5-run.py
--interactive` and `m5-input.py` (removed).

**Car tools against the emulator:** `CIC_TARGET=emu` (unit car) or `CIC_TARGET=emu:NAME` makes `probes/connect.py` (guard active),
`emu/installer/stage.py` and `emu/installer/rehearse.py` use the unit's forwarded ports and EMULATOR-ONLY credentials (from the
unit's `target.env`). Unset = the car, unchanged.

**Guard report:** every session ends with a `[guard]` line and `units/<name>/guard/guard-*.json`: changed flash units per car
partition, EFS_RO `mount -uw` windows with duration and verdict, coding-store writes, FORBIDDEN total (`emu/unit-notes/unit.md` 7).

Images without the unit bring-up (`--aa` cic-aa.ifs, `--naa` cic-naa.ifs, `--mirror` cic-mirror.ifs) still run the old way: no
network, no persistent disks (they say so at start).

One key event, both paths (as on the car): host key -> `/dev/ser2` frame -> `fake-ch4 -S -M /dev/shmem/inj` -> (a) CH4 message for Doom (raw IOC path) and (b) a fake-mtp inject line (`rot +-1`, `press`/`release`, `pad DIR`, `key N`, on the down edge for pad/key) that fake-mtp (`-i /dev/shmem/inj`, polls every 50 ms) turns into MOST telegrams for HmiMain.

Doom pixel format: the single driver (`emu/m3`, patch 0023) converts Doom's RGBA canvas per surface type, so HMI and Doom colours are both right in this image (LEDGER B44 closed 2026-12-18). Doom starts with `DOOM_REASSERT_MS=500`.

Acceptance: `./cic-play.py --test accept` (see result section below).

## Boot snapshots and the test suite (2026-12-19, `emu/play-notes/snapshots.md`)
- `./cic-play.py --test boot` is THE boot test: a cold boot from scratch (checks launch, menu, health at HMI-ready, rotate, HMI
  watchdog heartbeat answered, HmiMain alive) that saves the snapshot every other test of that configuration starts from
  (`var/snapshots/`, restore ~0.2 s instead of ~50-100 s). `--test boot --naa` for the native-AA image, `--test boot --netdelay 20`
  for the installer rehearsal's configuration.
- A unit restores only while it is pristine (new or `--fresh`, never booted); the user's unit `car` after its first session cold
  boots (it says why). Reboots that are a test's subject (watchdog reset, settings restart, rehearsal resets) are real boots.
- Every run with snapshots on prints `[snapshot] restore|create|cold: why`, a health line at HMI-ready (console + guest timer,
  host pipes connected) and, at the end, heartbeats answered / watchdog failures / IOC resets since HMI-ready.
- `python3 emulator/runner/suite.py` runs the whole non-phone suite that way (boot tests first, then up to 4 tests at a time).

## HMI fidelity (2026-12-18, emu/m4-notes/hmi-fidelity.md)
- Renderer breaking after Navigation / a few screens (yellow bars, stuck frames): the driver's VRAM bump allocator never reused freed
  surfaces; now a free-list allocator (emulator/guest/drivers/devg-qsm501.c). `./cic-play.py --test nav` checks it.
- Settings > Control display > Brightness now sticks (fake-mtp answers the CID monitor, emulator/guest/fakes/mtp/rules/cic-most.txt) and survives a
  restart: saved in the unit (`var/units/<name>/mtp-state.txt`; `--fresh` = defaults). `./cic-play.py --test settings` checks it.
  Time/Date, Language/Units, Tone and Lighting still show no vehicle data (see the notes for why).

## Native Android Auto settings (2026-12-19, emu/naa-notes/native-aa-design.md section 3a)
- `./cic-play.py --naa --naa-conf FILE` puts FILE on the unit as `/mnt/hbuser/naa/naa.conf` before boot (image default
  `/etc/naa/naa.conf` + FILE's active lines, which win; only the key = value lines are typed over the console). Copy
  `emu/naa/naa.conf` (every key documented) and edit it. `--naa-mode MODE` (normal, centred, left, right, stretched, full, native) is
  a shorthand for one more line `screen = MODE`. Neither given: the unit keeps its own naa.conf, or gets the default.
- naad reads naa.conf at the first Open and before every new phone session; invalid values are logged (`NAAD ... CONF line N: ...`
  on the console) and replaced by the default.
- Logs: with `logging = on`, `/mnt/hbuser/naa/logs/{cicaa,naad}.log` are copied to `<out>/naa-logs-<tag>/` (`--out`, default `var/runs/<test>/`) when the run ends
  (F12 / Ctrl-C / `cic-ctl.py quit`); live: `python3 emulator/runner/cic-ctl.py sh cat /mnt/hbuser/naa/logs/cicaa.log`.
- Tests: `--test naaconf` (no phone: staging, screen mode in the overlay placement, logging on/off, invalid values, keymap, a changed
  file taking effect at the next start), `--test naaroute` (no phone), `--test naa` (phone; runs with `logging = on`).
