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
      facts.json    host-side facts: launched, boot_s, launch/ready times, timeline, subclass facts (the watchdog test: boot-0 milestones)
      meta.json     the full key inputs

Code: `emulator/cic/snapshot.py` (key, save, restore, prune) and `emulator/cic/guest.py` (`snap_plan`, `Guest._restore`,
`Guest._at_ready`); `cic snapshot list|prune|clear` manages the store. Every restored or cold run with snapshots on prints a health
line at HMI-ready (console + guest timer, host pipes connected) and, at the end, heartbeats answered / watchdog failures / IOC resets
since HMI-ready (`[snapshot] after HMI-ready ...`).

## Key (never a stale snapshot)

sha256 over: QEMU binary, IFS image, the QEMU arguments with run-specific parts normalised (unit dir, host ports, overlay path),
the network delay, the settings state lines typed into the guest, the app (aa/naa/mirror), the watchdog option and timing, the mirror
sources (content), the naa.conf lines staged before boot, the tool's own sources (`emulator/cic/{guest,qemu,keys,snapshot,unit,config}.py`,
`features/*.py` and the mirror bridge: any edit = new key), and for a unit: profile.json, the flash dump images (content), the
profile's factory HDD (inode/size/mtime), factory_done. Not in the key (no guest-visible effect): window or headless (cic-keys has no
state), host port numbers, the run's output directory.

## Units

A snapshot can stand in for a boot only when the unit's disks before that boot are what the snapshot was made from. Every
session writes the unit's disks, so that is true only for a **pristine** unit: just created or `--fresh` (NV from the dumps, HDD
cloned from the profile's factory image, never booted). `unit.json` keeps `pristine`; the first boot clears it. So: tests
(ephemeral units), `--fresh` units and the rehearsal's first session restore; the user's unit `car` after its first session, the
rehearsal's second session, and the settings test's restart (same unit, second boot) cold-boot (they print why).

## Switch

`cic run --snapshot auto|off|refresh`: `auto` (default) = restore when valid, else cold boot and save; `off` = always cold, no
health check; `refresh` = cold boot and save again (the boot tests use it).

## Test structure (user decision 2026-12-19)

ONE definitive boot test per configuration cold-boots from scratch: `cic test boot` (checks: launched, menu drawn,
snapshot saved, health at HMI-ready, input-ready = rotate +1 moves one row, HMI watchdog armed = a heartbeat answered after
HMI-ready with no failure/reset, HmiMain alive). Every other test starts from the snapshot. Only reboots that are a test's
subject boot for real. `cic test` runs the non-phone suite that way (boot tests `boot`, `boot-installer` (network delay 20, the
installer and guard configuration) and `boot-naa` first; then the rest, up to 4 QEMUs). `mirror` (own image) makes its snapshot on
its first run ever.

## Results (2026-12-19, this Mac; all proven by the runs named, logs `var/suite/20261219T150417/`, `$TMPDIR/opencode/snap/runs/`)

Steady-state suite (the old `suite.py --tag QC`, 4 jobs; mirror/m5/wd had made their snapshots in an earlier run):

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
| installer rehearsal full | 434 s | 23/23 | 1st session restore, 2nd session cold (subject), cic ctl resets real |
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
  rehearsal's cic ctl resets after a restored first session pass.
- Guard: restored runs see the cold boot's `UNIT-TRIP EFSRO-BASE` (console history) and report 0 FORBIDDEN as before.

Untested: `--test naa` / `aa` / `aacpu` (phone disconnected): their AA relay / video sink chardevs reconnect the same way as the
mirror feeder (proven) and cic-hostpipe keeps its restored state (patch 0035), but no phone session was run from a snapshot.
Not changed (would weaken or alter checks): the fixed waits inside nav (25 s per round of frame polling), naaconf/naaui
(`enter w20`, `w12` after Open), displayoff (the Telephone page spinner never settles).
Any edit of a runner source (even a docstring) changes the key: the next run of each configuration cold-boots once and saves again.
