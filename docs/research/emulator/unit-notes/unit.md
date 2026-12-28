# Emulated car units: network, persistent disks, target switch, tripwires (2026-12-19)

EMULATOR ONLY. Nothing here touched the car. Labels: **proven** = seen in an emulator run named here or read from a file named
here; **inferred**; **untested**. Results of the acceptance runs: section 8.

## 1. What a unit is

`cic run` (the shipped runner) now runs an emulated **car unit** by default: unit `car`, profile `f13-us`.

    unit = PROFILE (firmware/profiles/<p>/profile.json: what car it is)  +  STATE (var/units/<name>/: its disks)

| piece | profile (`f13-us`) | state (`units/<name>/`) |
|---|---|---|
| image | `var/images/cic.ifs`, built by `emulator/image/mkimg-unit.sh f13-us` | — |
| coding | `firmware/profiles/f13-us/coding.args` + `REMOTE_HMI=-` (SYNTHETIC, see 6) | — |
| flash | byte copies of the car's `fs0p1` (equalizing), `fs0p3` (EFS_RO), `fs0p5` (HBpersistence), `fs0p6` (logistics) from `private/dumps/flash-20261215` | `nv-efs.bin` (32 MiB), `nv-sys.bin` (16 MiB), copied at unit creation |
| HDD | car layout: six qnx6 partitions of type 77 (`hd0t77`, `.1`..`.5`), mounted as `/etc/hddmgr.conf` says | `hdd.img` (sparse, 156 301 488 sectors) |
| HDD seed | `private/dumps/hdd-20261217` minus bulk/ours (profile `hdd.seed.skip`) | unpacked at the factory boot |
| settings | — | `mtp-state.txt` (fake-mtp state: display brightness) |
| guard | — | `guard/guard-<time>.json` per session |
| while running | — | `unit.json` (pid, port slot), `target.env`, `ctl.sock` |

Everything specific to the user's car is in the profile or the dumps it names (flash images incl. HBpersistence = FSC certificates and
coding: private; HDD seed; firmware paths) and in the state dirs. Shared code (`emulator/cic/`, guest scripts) has no
car-specific data. A second car = a second profile directory (not built: only the split).

Commands: `cic run [NAME]` (default unit car) · `--fresh` (wipe: factory state) · `--headless` (no window; drive with `cic ctl`) ·
`cic unit list|create|info|reset|delete`. Tests use throwaway (ephemeral) units, deleted at exit, so they never touch your unit.

## 2. Network (proven)

Guest (the `CIC_UNIT=1` part of `emulator/guest/boot/cic.sh`, in the image as `/etc/cic.sh`; it was a separate `unit-boot.sh` before phase 3c), car order (`analysis/boot/starter.cfg`):
io-net + the car's `npm-tcpip-v4` early, NIC driver (SDK `devn-smc9000.so` on QEMU's SMC91C111, patch 0033, **moved to 0x04800000**
by 0034), then the HMI (`/etc/cic.sh`), then late (`[boot] netdelay` in `emulator/cic.toml`, default 45 s after the HMI launch; car: NETINIT ~24 s after
HMIReady) **the car's own `/EFS_RO/netinit.sh -i en0 -d -a 169.254.199.99`** from the car's EFS_RO flash (if_up, dhcp.client alias,
nfm-autoip at 169.254.199.99), then `devc-pty` and `inetd` with the car's `inetd.conf` (ftp, telnet, discard). en1 (MOST/qnet,
160.48.199.99) is not modelled.

Host: QEMU user network 169.254.0.0/16 (Mac side 169.254.199.2), forwards per unit **port slot** k (0..7):
`52000+100k` + 21 ftp / 22 ssh / 23 telnet / 31 trace(7331) / 44 serial console. A unit keeps its slot while free; busy ports or
another running unit move it to the next free slot (bind check). Printed at start.

Active-mode FTP must advertise 169.254.199.2 (the guest connects back through slirp); `target.env` says so and the tools use it.

## 3. Target switch (proven for connect.py --dry-run / stage.py; rehearsal section 8)

`car/tools/cictarget.py`: `CIC_TARGET` unset/`car` = `car/tools/cic.env` (unchanged); `CIC_TARGET=emu` = running unit `car`;
`CIC_TARGET=emu:NAME`. The unit writes `target.env` (0600) while it runs: host 127.0.0.1, its ports, the FTP advertise address,
EMULATOR-ONLY credentials (`emulator/emu.env`, DES crypt in the image's `/etc/shadow`; never the car's), the unit's ssh key and
known_hosts paths. Users: `car/tools/connect.py` (guard unchanged and active for every target: the emulator is where it is tested;
prints which target), `car/installer/stage.py`, `car/installer/rehearse.py`. `car/tools/ssh-deploy.sh` runs ON the unit, unchanged.
Not switched: `emulator/cic/features/mirror_bridge.py` live mode still reads `car/tools/cic.env` for its car tap (it is read-only toward the car by
design and needs the real car's MOST state; pointing it at an emulator has no use case yet).

## 4. Flash: the car's own file systems (proven)

- devf-ram takes the largest power of two dividing its window as the chip size (proven: `46m` gave a 2 MiB array, `46592k` 512 KiB),
  so two power-of-two windows (patch 0034): `cicnv` 32 MiB at 0x06000000 (since patch 0039: 64 MiB at 0) = EFS_RO (array 9, `/dev/fs9p0`), `cicnv2` 16 MiB at
  0x05000000 = equalizing + HBpersistence + logistics + erased tail (array 10, `/dev/fsA*`). Never `/dev/fs0*`.
- All four mount by their stored names on the car images (proven, every boot since 10:55): `/mnt/equalizing`, `/mnt/EFS_RO`,
  `/mnt/HBpersistence`, `/mnt/logistics`; EFS_RO then `mount -ur` (proven). The IFS's EFS_RO files stay underneath (union).
  The car's `netinit.sh`, `opt/bin` tools, Plugins tree, DSP blobs etc. now come from the car's partition.
- cic.sh's own RAM flash for the HMI rw store (`/hbp`) now asks for array 0 (`devf-ram -i0`): with arrays 9/10 present it came
  up as fs1 and `/hbp` was missing (the old installer unit ran HmiMain without its rw dir).
- Not mapped: fs0p0 (IPL), fs0p2 (boot IFS), fs0p4, fs0p7 (BIOSCTRL): the emulator boots its own IFS.

## 5. HDD (proven)

- Car (proven from dumps): `devb-eide-hbfpga` (FPGA IDE, PCI 10EE:7534; TOSHIBA MK8050GAC as slave on channel 2), `srv-hddmgr`
  mounts `hd0t77`..`hd0t77.5` qnx6 at hbnavi/hbcddb/hbdata (ro) and hbuser/hbmedia/hbdebug (rw).
- Emulator: patch 0034 adds one plain ATA channel (QEMU `mmio-ide`, 1-byte register spacing, 0x04900000 / ctrl 0x04900206, IRQ on
  FPGA IRL 2); the SDK's `devb-eide` (`eide ioport=0x04900000:0x04900206,irq=2`) with the car's `io-blk.so`, `cam-disk.so`,
  `fs-qnx6.so`, `libcam.so.2` at the car's paths; `mount -t qnx6` per hddmgr.conf (hddmgr's own `-Z`/`-C` dropped; srv-hddmgr not
  run: it needs the FPGA driver's SMART/temperature devctls and the EEPROM DirtyByte).
- Three QEMU faults had to be fixed (patch 0034, proven by traces): mmio-ide copied its IRQ at realize (connect before realize);
  32-bit PIO on the data register returned/took only 16 bits; devb-eide reads the status once after its interrupt wait and, under
  single-thread TCG, the async block request was still BUSY, so ~150 B per 16-sector block were dropped (412 KiB raw write
  corrupted) — the PIO request is now completed inside the MMIO access (`blk_drain`). After the fix the same write is exact.
- MBR written by the host (`unit.py mbr()`): three primary + three logical type-77 partitions; QNX names them `hd0t77`, `.1`..`.5`
  (proven). Sizes are NOT in any dump; the profile uses 4/1/2/4/2/1 GiB (mkqnx6fs in the emulator is slow; sizes do not change fs
  behaviour). The factory boot (first unit of a profile: mkqnx6fs x6 + seed tar from a slave disk) is kept as the profile's
  `var/profile-cache/<p>/hdd-factory.img` and APFS-cloned into every new unit.
- Seed skipped (profile): hbuser/openssh (the installer brings ssh, as on a car without it), hbuser/tmp and t_* (our test files),
  hbdata/IBA (490 MB, CicHighEceUsaRoot iso), hbdata/speech (632 MB), hbcddb/Gracenote (937 MB), hbdebug/core (car core dumps).

## 6. Coding (decision)

The profile codes REMOTE_HMI aktiv on top of us-best: the installer's preflight needs it, and the user codes it on the car before
installing (memory: REMOTE_HMI user-codable). Per-unit coding changes are not modelled (coding is baked into the profile's image).

## 7. Tripwires and the guard report

- Host (`emulator/cic/guard.py`): the two NV files are compared per 256 KiB unit with the session-start copy (`nv-*.base`), polled
  every 2 s (first-seen time) and at the end; each change is mapped to its car partition. Proven: a clean session (accept, nav,
  boot + quit) changes 0 units, so the devf "noise" list is empty (no `guard-noise.json` needed so far).
- Guest (`/usr/sbin/unit-trip`, `emulator/guest/unit/unit-trip.c`, emulator only, read-only): `statvfs(/mnt/EFS_RO)` every 5 ms; prints
  `UNIT-TRIP EFSRO-BASE/RW/RO <uptime ms>` and an `ls -lR /mnt/EFS_RO` at start and at every close, plus every write fake-eeprom
  logs (`UNIT-TRIP EEPROM-WRITE`). The first version (a ksh loop, 1 s) missed the installer's 240 ms G2 window (R11): replaced.
- Verdicts per session in `units/<name>/guard/guard-*.json` (ephemeral units: next to them, `var/eph/<unit>-<pid>-<ms>/guard/`)
  + one `[guard]` line: an EFS_RO window is ALLOWED only when the tree after it differs from the tree before it (the listing taken
  while read-only) by one new directory under `Plugins/` (G2 install) or the removal of one whole such directory (G2 undo), or not
  at all; anything else in a window, a window never closed, any change of equalizing/HBpersistence/logistics, any EFS_RO change with
  no window, and any coding-store write is FORBIDDEN. A session whose console never showed `EFSRO-BASE` (guest side blind) counts
  one FORBIDDEN.
- Limits: a same-size rewrite of an existing file within the same minute does not show in the listing (the host diff still records
  the units); writes below the file system (torn flash words) are not modelled.
- Naming (decision needed, not changed): the car's raw devices are `/dev/fs0p0..p7`; the unit exposes its partitions as
  `/dev/fs9p0` (EFS_RO) and `/dev/fsAp0..2` (equalizing, HBpersistence, logistics), because my brief forbids `/dev/fs0*` from the NV
  windows and the guest scripts keep the `[ -e /dev/fs0p0 ] && abort` guard lines. In the emulator `/dev/fs0p0` is cic.sh's RAM
  flash for `/hbp`, so a raw "write to fs0p*" there reaches nothing the tripwires watch. The guarded tool is tested with the car's
  names (it never sends), the raw test writes the emulated partition devices instead (`negtest.py`, section 8).

## 8. Results (2026-12-19, all emulator, proven by the runs named)

| run | result | note |
|---|---|---|
| `cic test accept` (UA1) | **8/8** | ephemeral unit cloned from the profile's factory HDD; guard: 0 flash units changed |
| `cic test nav` (UN1) | **16/16** | same; guard 0 |
| `cic test mirror` (UM1) | **8/8** | image `cic-mirror.ifs` (no unit bring-up: not consolidated) |
| `cic test input` | **3/3** | `m4v-m5.ifs` rebuilt with `us-best.args` (was the nphb coding) |
| `cic test watchdog kill --ifs var/images/cic.ifs` (UW1) | **1 reset** | |
| `car/installer/rehearse.py full` R13 | **23/23** | the installer on the default unit through public interfaces (`car/installer/README.md` 6.1) |
| `emulator/runner/negtest.py` N3 | **9/10** | the one FAIL is a real guard gap, below |
| acceptance on unit `car` | see the end of this section | |

Bring-up fix (the "factory never finishes" of 11:04-11:46): QEMU's mmio-ide lost data on 32-bit PIO and on async completion
(section 5); fixed in patch 0034; since then a new unit clones `profiles/f13-us/hdd-factory.img` and boots in ~2 min. cic
now fails fast on `UNIT-FACTORY-FAILED` / `UNIT-HDD-MOUNT-FAILED` / `UNIT-ABORT` with a message saying what to do.

### Negative guard test (`emulator/runner/negtest.py`, throwaway unit)

(a) Guarded tool, `car/tools/connect.py --dry-run [--allow-write] run CMD` with `CIC_TARGET=emu:<unit>`, 23 commands x 2 (H1-H8 in the
car's names + two emulator device names): **44/46 refused**. Found and fixed (tightening only, `RAW_DEV`): with `--allow-write`,
writes to `/dev/eeprom/...`, `/dev/nvram`, `/dev/sysregs` (H7) and to devf arrays named with a hex digit (`/dev/fsAp1`) were
allowed (N1); now refused as raw-device writes; reads from them (the installer's coding copy) stay allowed. **Open:** `kill -9
<numeric pid>` passes the guard (it prints a note; it cannot resolve PIDs), so H4 is only protected against names. A decision for
the user (refuse numeric kills, or resolve the PID with `pidin` first); not changed.
(b) Raw in the unit's shell (no guard): G2-shaped install and undo **ALLOWED** (positive control); new file outside Plugins/,
modification of an existing Plugins file, EFS_RO left read-write, write in HBpersistence, file in equalizing, raw write to the
logistics partition device (devf refused the bit flip but the partition changed), coding-store write: **every one FORBIDDEN**;
no other partition changed. Not tried raw: H4/H5/H8 (processes and power: the tripwires watch storage, not processes).


### Acceptance on the default unit `car` (CAR1, windowed, then a third session headless)

`cic run car --fresh` (windowed) -> telnet on the forwarded port -> `stage.py` with `CIC_TARGET=emu` -> install over
telnet (G2 window 217 ms) -> `cic ctl reset` -> sshd -> ssh from the Mac -> **window keyboard**: key `e` sent into the QEMU
window's input layer (QMP `input-send-event`, the path typing into the window takes) moved the menu (screenshots
`var/runs/installer/cic-CAR1-car-before.png` / `-after-e.png` differ), `cic ctl rot 1` too -> quit: guard FORBIDDEN 0, window
ALLOWED -> second session (windowed): 13/14. The FAIL was ssh: the harness's "sshd started" matched the FIRST boot's line in the
supervisor log, and this boot's sshd was still waiting for the network (netdelay 45 s) when ssh ran (fixed in rehearse.py
`wait_sup`: this boot only). Third session (`cic run --headless car`, 13:00): ssh from the Mac with the unit's key
-> `uname -a` = `QNX l6target 6.3.2 ... HB_SH7785 shle`, `pidin` shows HmiMain, cicsup, sshd, sshd-session (proven); guard 0.
Unit `car` is left INSTALLED (plugin NAP + sshd, 17 entropy pools left), so `ssh` works in every new session as on the car.
