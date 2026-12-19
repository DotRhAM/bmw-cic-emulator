# Boot snapshots (2026-12-19, REORG-PLAN item 1b)

EMULATOR ONLY. Labels: **proven** = seen in a run named here; **inferred**; **untested**.

## What it is

A cold boot of the CIC to a usable HMI takes 50-100 s (unit image: ~47 s to the HMI launch, ~63 s to HMI-ready; installer
rehearsal and settings boot more than once). A **boot snapshot** is the whole emulated CIC at the HMI-ready point (menu drawn,
NetworkMaster bootstrap done, i.e. the end of the first `nm_bootstrap`); a run started from it loads it in ~0.2 s and continues
exactly where the cold boot that made it was.

    var/snapshots/<kind>-<key20>/     (gitignored; pruned: 16 entries / 24 GiB allocated, least recently used first)
      vm.mig        QEMU migration stream (CPU, RAM, every device), ~100 MB
      f-nv-efs, f-nv-sys, f-hdd       the unit's NV windows (plain copy) and HDD (APFS clone, shares blocks) at that moment
      console.bin   console history up to HMI-ready (tests and the guard report read it)
      facts.json    host-side facts: launched, boot_s, launch/ready times, timeline, subclass facts (wd-test: boot-0 milestones)
      meta.json     the full key inputs

Code: `emulator/runner/snapshot.py` (the module: key, save, restore, prune; no CLI, so the Typer CLI of the reorg can call it as is);
`emulator/runner/cic-play.py` (`snap_plan`, `Cic._snap_restore`, `Cic._at_ready`), `emulator/runner/m5-run.py`, `emulator/runner/wd-test.py`,
`emulator/runner/unit.py` (`pristine`, `snap_inputs`, `snap_files`), QEMU patch 0035 (`emulator/qemu/patches/README.md`).

## Why a QEMU patch

Upstream QEMU cannot save this machine at all: the SH-4 CPU is `unmigratable` and the sh7750/sh7785 INTC, TMU, SCIF, the r2d
FPGA and the PCIC have no migration state (proven: source read, `target/sh4/cpu.c` `vmstate_sh_cpu`). Patch 0035 adds it for
every device with guest-visible state, including our extensions (SM501 host compositor / 2D banks / overlay registers, the NIC's
MII/PHY, cic-hostpipe). Chosen: **migration to a file** (`migrate file:` / `-incoming defer` + `migrate-incoming`), not `savevm`:
savevm needs every disk on qcow2; the HDD is a raw sparse image and the NV windows are `memory-backend-file share=on`. Those are
left out of the stream (`x-ignore-shared`) and copied next to it: the NV files with a plain read/write copy (QEMU has them
mmap'ed, a clone might miss dirty pages; inferred, so not risked), the HDD with `cp -c` (QEMU flushes the block layer on `stop`).

## Save and restore

- **Save** (a cold boot whose snapshot action is `create`, at its first HMI-ready): QMP `stop` -> `migrate` to file -> copy the
  disk files -> `cont`. The guest clock (QEMU_CLOCK_VIRTUAL) stands still while stopped, so the cold run goes on as if nothing
  happened (0.7-0.8 s pause, proven). Not saved if the boot was not clean (not launched, a CIC-IOC-RESET before HMI-ready).
- **Restore**: the snapshot's disk files are cloned over the unit's files before QEMU starts; QEMU starts with the same arguments
  + `-incoming defer`; the runner loads the stream, puts the console history in front of the new console output, replays the
  `CIC-STATE` lines into the settings state file (what the cold run wrote from them), connects the key serial, waits until every
  client chardev (AA relay, video sink, mirror feeder) is connected, then `cont`. `boot_cic` returns the saved result; the
  following `wait_menu` and `nm_bootstrap` are skipped once (they ran before the snapshot). Later reboots (`ioc_reset`, cic-ctl
  `reset`, watchdog resets) are real boots.
- **Host pipes**: the restored cic-hostpipe keeps its FIFO, `connected` and generation; the runner's fresh host end reconnecting
  is not a "new peer" for the guest (patch 0035 `mig_reopen`). The mirror feeder does not replay its backlog to the restored
  guest (`skip_backlog_once`: the guest already has it).
- **Health check at HMI-ready, on every path** (cold, cold+save, restored, the same commands so the paths stay identical from
  HMI-ready on): console answers and the guest timer runs (`/bin/sleep 1` through `gsh`, measured), every client chardev is
  connected. At the end of the run: heartbeats answered, watchdog failures and IOC resets since HMI-ready
  (`[snapshot] after HMI-ready ...`).

## Key (never a stale snapshot)

sha256 over: QEMU binary, IFS image, the QEMU arguments with run-specific parts normalised (unit dir, host ports, overlay path),
the boot script, `--netdelay`, the settings state lines typed into the guest, `--aa/--aa-auto`, the HMI watchdog options, the
mirror sources (content), the naa.conf lines staged before boot, `--reg-extra`, the runner sources (cic-play, doom-play,
keybridge, snapshot, ifsentry, unit, naaconf, mirror: any edit = new key), and for a unit: profile.json, the flash dump images
(content), the profile's factory HDD (inode/size/mtime), factory_done. m5-run has its own key (its image, guest command, waits).
Not in the key (no guest-visible effect): window or headless (cic-keys has no state), host port numbers, the run's tag/out dir.

## Units

A snapshot can stand in for a boot only when the unit's disks before that boot are what the snapshot was made from. Every
session writes the unit's disks, so that is true only for a **pristine** unit: just created or `--fresh` (NV from the dumps, HDD
cloned from the profile's factory image, never booted). `unit.json` keeps `pristine`; the first boot clears it. So: tests
(ephemeral units), `--fresh` units and the rehearsal's first session restore; the user's unit `car` after its first session, the
rehearsal's second session, and the settings test's restart (same unit, second boot) cold-boot (they print why).

## Switch

`cic-play.py --snapshot auto|off|refresh` (also m5-run.py, wd-test.py): `auto` (default) = restore when valid, else cold boot and
save; `off` = always cold, no health check; `refresh` = cold boot and save again. wd-test `crash`/`late` default to `off` (the
boot loop is their subject).

## Test structure (user decision 2026-12-19)

ONE definitive boot test per configuration cold-boots from scratch: `cic-play.py --test boot` (checks: launched, menu drawn,
snapshot saved, health at HMI-ready, input-ready = rotate +1 moves one row, HMI watchdog armed = a heartbeat answered after
HMI-ready with no failure/reset, HmiMain alive). Every other test starts from the snapshot. Only reboots that are a test's
subject boot for real. `emulator/runner/suite.py` runs the non-phone suite that way (phase 1: boot tests for the unit image, the
rehearsal's `--netdelay 20` and the naa image; phase 2: the rest, up to 4 QEMUs). mirror, m5-run and wd-test (own images) make
their snapshot on their first run ever.

## Results (2026-12-19, this Mac; all proven by the runs named, logs `var/suite/20261219T150417/`, `$TMPDIR/opencode/snap/runs/`)

Steady-state suite (`suite.py --tag QC`, 4 jobs; mirror/m5/wd had made their snapshots in an earlier run):

| test | wall | checks | boots |
|---|---|---|---|
| boot (unit image) | 89 s | 7/7 | cold, saves (HMI-ready 63 s after QEMU start) |
| boot --netdelay 20 (rehearsal config) | 89 s | 7/7 | cold, saves |
| boot --naa | 84 s | 7/7 | cold, saves (HMI-ready 49 s) |
| accept | 46 s | 8/8 | restore |
| nav | 157 s | 16/16 | restore (4 rounds x 25 s Navigation watch dominate) |
| displayoff | 77 s | 9/9 | restore |
| settings (unit image) | 144 s | 4/6 | restore + cold restart (same unit, second boot = its subject). Known pre-existing failure, unchanged: the Brightness bar is no longer at x 470-650 on the unit image (bar end 481 -> 481) |
| naaroute | 46 s | 11/11 | restore |
| naaconf | 197 s | 12/12 | restore (its own snapshot: naa.conf staged before boot is part of its key) |
| naaui | 246 s | 10/10 | restore |
| mirror | 97 s | 8/8 | restore (fake-mtp mirror store forwarded=389 answered=10 dropped=0, same as its cold run) |
| m5-run | 31 s | 3/3 | restore (cold: 126 s) |
| wd-test kill (cic.ifs) | 58 s | 1 reset, menu back 48 s after the reset | restore, then the real reset reboot (cold run: 106 s, menu back 47 s) |
| installer rehearsal full | 434 s | 23/23 | 1st session restore, 2nd session cold (subject), cic-ctl resets real |
| **suite** | **527 s (8.8 min)** | all as above | phase 1 92 s, phase 2 434 s (= the rehearsal, the critical path) |

Sum of the test wall clocks (sequential equivalent): ~1790 s (~30 min) with snapshots; each restored start saves the 48-63 s
(m5: 95 s) cold boot to HMI-ready plus its fixed waits. The previous suite took ~40 min (user's figure, sequential, not re-measured).

- Restore: state load 0.19-0.24 s; save: 0.7-0.8 s pause of the cold run; stream ~100 MB, a snapshot ~150-400 MB allocated
  (the HDD clone shares blocks with the factory image).
- Settings on the pre-rework image (`--ifs $TMPDIR/opencode/doff/cic-nounit.ifs`): 6/6 with the first boot restored and the restart
  cold (SSU1, 129 s, saves the restart's snapshot), 6/6 with both boots restored (SSU2, 80 s): same values (561 -> 585, 585 after
  the restart).
- Health on every restored run of the suite: console + guest timer ok (`sleep 1` = 1.9-2.2 s host, same as cold 2.0 s), host pipes
  connected; after HMI-ready: heartbeats answered 1-8 (run length), watchdog failures 0, IOC resets 0 (wd-kill: 1, its subject).
- A restored machine reboots correctly: wd-test kill after a restore resets and brings the menu back (48 s, cold 47 s); the
  rehearsal's cic-ctl resets after a restored first session pass.
- Guard: restored runs see the cold boot's `UNIT-TRIP EFSRO-BASE` (console history) and report 0 FORBIDDEN as before.

Untested: `--test naa` / `aa` / `aacpu` (phone disconnected): their AA relay / video sink chardevs reconnect the same way as the
mirror feeder (proven) and cic-hostpipe keeps its restored state (patch 0035), but no phone session was run from a snapshot.
Not changed (would weaken or alter checks): the fixed waits inside nav (25 s per round of frame polling), naaconf/naaui
(`enter w20`, `w12` after Open), displayoff (the Telephone page spinner never settles).
Any edit of a runner source (even a docstring) changes the key: the next run of each configuration cold-boots once and saves again.
