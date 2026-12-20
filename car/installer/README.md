# car/installer: the one-time installer of the app platform

Installs the platform of `car/platform` on a head unit: the shim plugin (one G2 flash write of three small files), the supervisor on the
HDD, and sshd. Apps come afterwards over ssh, with no flash write (`docs/native-apps.md`). **You run it on the car yourself**, under
`CLAUDE.md` gates G2 and G2b; `docs/car-setup.md` is the walk-through and lists where the installer does not yet do everything G2 asks.

Status: proven in the emulator (`cic test installer`); **untested on a car**.

## What it changes on the unit

| class (CLAUDE.md 2) | what |
|---|---|
| PERSISTENT+ (G2) | one new directory `/mnt/EFS_RO/Hmi/data/ro/Plugins/APP/` with `CicApps.manifest`, `CicApps.xml`, `CicApps.so`, written in one `sync; mount -uw; mkdir; cp x3; sync; mount -ur` window. No existing EFS_RO file is touched; the installer refuses if `APP` exists and differs |
| PERSISTENT (HDD) | `/mnt/hbuser/cicapps` (supervisor, `boot.sh`, `app.sh`, config, logs, entropy pools, `apps/`), missing files of `/mnt/hbuser/openssh`, `/mnt/hbuser/cicapps-backup` (a copy of the whole `Plugins/` tree), the logs in `/mnt/hbuser/cicapps-stage` |
| boot effect (G2b) | HmiMain loads the shim at every boot; about 20 s later the shim starts `ksh boot.sh`, which starts the supervisor (`cicsup`), which starts sshd and, when you open them, the apps |
| never | `/dev/fs0*`, `/mnt/HBpersistence`, `/mnt/equalizing`, `starter.cfg`, `inetd.conf`, `START_*` flags, `NO_HMI_WATCHDOG`, signals to system processes, reboot |

Kill switches: `touch /mnt/hbuser/cicapps/DISABLE` (the launcher and the supervisor do nothing), `apps/NAME/DISABLE` (one app).

## Files

| file | what |
|---|---|
| `stage.py` | on the Mac: `build` (the stage directory; refuses if `audit_helpers.py` or `audit_shim.py` fails), `upload` (FTP to `/mnt/hbuser/cicapps-stage`, sizes verified), `refill` (entropy pools), `install-app` / `uninstall-app` (over ssh, through the guard) |
| `payload/install.sh` | on the unit: preflight (P1 identity check of the running HmiMain, read-only; `REMOTE_HMI`; free space), the HDD part, the backup of `Plugins/` to the HDD, the G2 window, verify, the `CIC-CHANGES.md` entry to paste |
| `payload/uninstall.sh` | kill switch, the G2 removal of `Plugins/APP` (one window), the HDD tree (`--keep-hdd`, `--remove-sshd`) |
| `payload/verify.sh` | the installed state (`--static` without the runtime checks) |
| `payload/lib.sh` | shared helpers: fixed paths, `act` (every change goes through it, so `--dry-run` prints exactly what would run), the G2 window |
| `build.sh`, `build-sshd.sh`, `sshd_config` | the platform build (SDK container) and the sshd bundle |
| `rehearse.py` | the emulator rehearsal (`cic test installer`) |

## Use

```sh
sh car/installer/build.sh                                                   # CicApps.so, cicsup, cicprobe (+ audits)
python3 car/installer/stage.py upload --pubkey ~/.ssh/<key>.pub --pools 200 # FTP to the unit's HDD; nothing runs yet
```

Then, in a telnet or serial shell on the unit (stable power):

```
ksh /mnt/hbuser/cicapps-stage/install.sh --dry-run      # prints every action; changes nothing
ksh /mnt/hbuser/cicapps-stage/install.sh                # asks you to type G2 and POWER
ksh /mnt/hbuser/cicapps-stage/verify.sh                 # after your reboot
ksh /mnt/hbuser/cicapps-stage/uninstall.sh              # the way back
```

Options of `install.sh`: `--dry-run`, `--no-g2` (HDD part only), `--no-sshd`, `--replace-authorized-keys`. `-y` pre-answers the two
confirmations; it exists for the emulator rehearsal only, and `car/tools/connect.py` refuses to send `install.sh`/`uninstall.sh` other than
with `--dry-run`.

## The G2 window

`lib.sh` opens the window with `mount -uw /mnt/EFS_RO` and closes it with `sync; mount -ur`, also when a step inside fails. A trap set
when the window opens (EXIT, HUP, INT, TERM, PIPE) covers a dropped telnet/ssh session, Ctrl-C and any exit inside it: it removes what this
run created (no half-written plugin directory is left for the next boot), syncs, remounts read-only and writes the outcome to the install
log (`G2 TRAP: ...`). The rehearsal drops the telnet session while the window is held open and checks that EFS_RO is read-only afterwards,
the directory is gone and the guard report shows nothing FORBIDDEN (proven in the emulator).

## Rehearsal

`cic test installer` (`rehearse.py full`): one fresh emulated unit, three sessions with a guard report each: base install over FTP and
telnet (including the dropped-session check above), reboot, ssh; apps over ssh with no flash window; uninstall. The fault cases of the
shim are `cic test watchdog --mode crash` (`CicAppsCrash.so`, a crash in `create()`: HmiMain dead, no reset in the model, the console
shell answers) and `--mode late` (`CicAppsCrashHook.so`, a crash in the boot hook: a boot loop, measured per boot). The earlier rehearsal history is in
`docs/research/INSTALLER-WORKLOG.md`.
