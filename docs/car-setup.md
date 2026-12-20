# Setting up a car

**You run this, with the car in front of you. Agents and scripts do not.** `CLAUDE.md` is binding for every tool in this repository; the
sections below are a summary, not a replacement. If a step conflicts with it, stop.

Nothing in `car/` has run on a real car yet. Everything below is **proven in the emulator** (the rehearsal) and **untested on a car** unless
a logged on-car test says otherwise (`docs/research/LEDGER.md`).

## What the installer changes

One time, three small files in one new directory, `/mnt/EFS_RO/Hmi/data/ro/Plugins/APP/` (the shim: `CicApps.so`, `.xml`, `.manifest`), written
inside one short `mount -uw` window. Everything else lives on the HDD under `/mnt/hbuser`: the supervisor `cicsup`, its launcher `boot.sh`,
sshd and its entropy pools, the apps. After that, apps are installed and removed over ssh with no flash write and no mount.

At every boot the HMI loads the shim; the shim posts one delayed callback; 20 s later the callback starts the supervisor from the HDD, which
brings up sshd (once the unit's network is up) and the installed apps. A kill switch on the HDD (`touch /mnt/hbuser/cicapps/DISABLE`) stops
the supervisor; `apps/NAME/DISABLE` stops one app.

## The gates (from CLAUDE.md)

| rule | meaning here |
|---|---|
| H1 | never write any `/dev/fs0*`. The installer does not. |
| H2 / G2 | `mount -uw /mnt/EFS_RO` only for the install window: create **one new directory** under `Plugins/` and files in it; never modify, replace or delete an existing EFS_RO file. |
| H3, H6 | nothing in `/mnt/HBpersistence`; no `START_*` flags, `starter.cfg` edits or other boot persistence. The plugin directory is the one exception, under G2. |
| H8 | you reboot, not the tools. |
| P1-P3 | before G2 may be used, each is logged in `docs/research/LEDGER.md` as proven on hardware: P1 the running HmiMain is the analysed image (the installer's `cicprobe asfnv` checks three 1 MiB windows read-only), P2 a serial console works on this unit, P3 one HMI failure was observed and the unit recovered. |

Per use of G2: you present, an explicit go-ahead for that action, a written test plan, stable power (engine running or a charger), and a
`CIC-CHANGES.md` entry afterwards (the installer prints it). The installer asks you to type `G2` and `POWER`.

A plugin is loaded on every boot. If the shim crashed HmiMain, the inferred path is a reset loop. Recovery is the serial console (P2):
`mount -uw /mnt/EFS_RO`, remove the `APP` directory, `sync`, `mount -ur /mnt/EFS_RO`. The time window inside such a loop is untested, which is
why P2 comes first. The emulator showed a crashing shim without a boot loop in its model (`car/installer/README.md` section 6.2); that is
a model result.

## Connecting: the guard

All remote commands of the tools go through `car/tools/connect.py`, which classifies each command by its destination and refuses what
CLAUDE.md prohibits (`/dev/fs0*` writes, `mount -uw`, writes under EFS_RO/HBpersistence/equalizing/logistics, `slay` of system processes,
`reboot`, ...). It is read-only unless `--allow-write` is given, and `--gate G1` lifts exactly `slay -h/-u HmiMain`.

```sh
cp car/tools/cic.env.example car/tools/cic.env     # fill in; gitignored, never print it
.venv/bin/python car/tools/connect.py info          # link check, no login
.venv/bin/python car/tools/connect.py run "/bin/ls /mnt/hbuser"
.venv/bin/python car/tools/connect.py --dry-run run "cp /x /dev/fs0p3"   # prints REFUSED, sends nothing
```

The unit is at 169.254.199.99 over the OBD-to-ENET cable. `CIC_TARGET` selects the target of every car tool: unset or `car` is the car;
`emu` or `emu:NAME` is a running emulated unit through its 127.0.0.1 forwards, with the emulator-only login. The same scripts therefore
run unchanged against both.

## Rehearse on the emulator first

```sh
.venv/bin/cic image build unit           # once
.venv/bin/python car/installer/rehearse.py full --tag R1
```

Three sessions of one fresh unit, each with its own guard report: base install (the one G2 window), apps over ssh (`install-app naa`, Open
from the HMI, change a setting, kill the app and watch the restore hook, `uninstall-app`; no flash window at all), base uninstall. Results
are in `var/runs/installer/`. `cic test installer` runs the same thing as part of the suite; `cic test guard` checks that the guard and the
tripwire catch every H1-H8 action in the emulator.

## On the car

Prerequisites: P1-P3 logged, coding `REMOTE_HMI` active (HmiMain loads non-PIM plugins only then; you code it yourself), a client ssh key,
stable power, a built platform.

```sh
sh car/installer/build.sh                           # SDK container: CicApps.so, cicsup, cicprobe
python3 car/installer/stage.py upload --pubkey ~/.ssh/<key>.pub --pools 200      # FTP to /mnt/hbuser/cicapps-stage (HDD)
```

`upload` adds `--sshd-bundle DIR` (build one with `sh car/installer/build-sshd.sh`) and `--gen-host-key DIR` only if the unit has no
`/mnt/hbuser/openssh` yet. Nothing runs on the unit yet. Then, in a telnet or serial shell:

```
ksh /mnt/hbuser/cicapps-stage/install.sh --dry-run     # read it
ksh /mnt/hbuser/cicapps-stage/install.sh               # asks for G2 and POWER; prints the CIC-CHANGES.md entry
```

Add that entry to `CIC-CHANGES.md` (the format is in CLAUDE.md section 9). Reboot yourself; about 20 s after the HMI is up the supervisor
starts and sshd follows once the network is up. `ksh /mnt/hbuser/cicapps-stage/verify.sh` shows the state. Then apps:
[native-apps.md](native-apps.md).

Each boot consumes one entropy pool (the unit has no random source). `stage.py refill --pools 200` tops up; the log says `POOL-LOW` below 5.

## Uninstall

`ksh /mnt/hbuser/cicapps-stage/uninstall.sh` runs the kill switch, removes the `APP` plugin directory in one G2 window, and removes the HDD
tree (`/mnt/hbuser/openssh` stays unless `--remove-sshd`). Apps alone: `stage.py uninstall-app NAME`, no flash.

Details, design decisions and the emulator results: `car/installer/README.md`, `car/platform/README.md`, `car/tools/README-connect.md`.
