# car/installer: the one-time installer of the app platform

Installs the platform of `car/platform` on a head unit: the shim plugin (one G2 flash write of three small files), the supervisor on the
HDD, sshd and the status app (the only app of the first install, `car/platform/README.md` "The status app"). Every other app comes
afterwards over ssh, with no flash write (`docs/native-apps.md`). **You run it on the car yourself**, under
`CLAUDE.md` gates G2 and G2b; `docs/car-setup.md` is the walk-through and lists where the installer does not yet do everything G2 asks.

Status: proven in the emulator (`cic test installer`); **untested on a car**.

## What it changes on the unit

| class (CLAUDE.md 2) | what |
|---|---|
| PERSISTENT+ (G2) | one new directory `/mnt/EFS_RO/Hmi/data/ro/Plugins/APP/` with `CicApps.manifest`, `CicApps.xml`, `CicApps.so`, written in one `sync; mount -uw; mkdir; cp x3; sync; mount -ur` window. No existing EFS_RO file is touched; the installer refuses if `APP` exists and differs |
| PERSISTENT (HDD) | `/mnt/hbuser/cicapps` (supervisor, `boot.sh`, `app.sh`, config, `etc/version`, logs, entropy pools, `apps/status`), missing files of `/mnt/hbuser/openssh`, the logs in `/mnt/hbuser/cicapps-stage` |
| READ-ONLY (unit) | the whole `Plugins/` tree, fetched to the Mac over FTP by `stage.py` and hashed on the unit (`cicprobe fnv`) before each window |
| boot effect (G2b) | HmiMain loads the shim at every boot; about 20 s later the shim starts `ksh boot.sh`, which starts the supervisor (`cicsup`), which starts sshd and, when you open them, the apps |
| never | `/dev/fs0*`, `/mnt/HBpersistence`, `/mnt/equalizing`, `starter.cfg`, `inetd.conf`, `START_*` flags, `NO_HMI_WATCHDOG`, signals to system processes, reboot |

Kill switches: `touch /mnt/hbuser/cicapps/DISABLE` (the launcher and the supervisor do nothing), `apps/NAME/DISABLE` (one app). The
status app sets both from the HMI; `DISABLE` is cleared only over telnet/FTP and takes effect at the next boot (`car/platform/README.md`).

## The backup of `Plugins/` to the Mac (G2 "Before")

`stage.py upload` starts with `stage.py backup`: every file of `/mnt/EFS_RO/Hmi/data/ro/Plugins` is fetched over FTP (`LIST` per
directory, `RETR` per file; a link or an unreadable size refuses), read back from the Mac's disk and compared with the unit's listing
(count and size). The copy goes to `private/backups/plugins-<time>/` (emulator: `var/runs/installer/backups/`) with `SHA256SUMS` and the
receipt `plugins-backup.txt` (FNV-1a 64, size and path per file). If any of that fails, nothing is uploaded. The receipt is staged as
`/mnt/hbuser/cicapps-stage/plugins-backup.txt`.

`install.sh` and `uninstall.sh` check it (`lib.sh backup_check`, read-only) in the preflight and again right before `mount -uw`: every
file of the receipt exists on the unit with the same size and FNV-1a 64 (`cicprobe fnv`), and the live tree holds no other file. If not,
they refuse and change nothing. A backup is therefore of the tree as it is just before the window: after an install the tree also holds
`APP`, so run `stage.py backup` again before `uninstall.sh`. The earlier copy of the tree to the unit's HDD (`cicapps-backup`) is gone: it
was on the same unit, and the Mac copy checked against the live tree is strictly more.

## The first install: the platform with the status app only

`stage.py --apps status` (the default) stages `car/apps/status` with the platform; `install.sh` installs it into `apps/status` (a new
app: its files, `app.conf` last; an installed one that differs: `app.sh install`). `--apps ''` stages no app. After the first install has
survived a full boot on the car, add other apps with `stage.py install-app NAME` (ssh, no flash write).

`stage.py` also writes the stage's `VERSION` (`car/platform/VERSION` + `installer_id` + `shim_sha256` + `apps`), installed as
`/mnt/hbuser/cicapps/etc/version`; the status app and `verify.sh` show it. The rehearsal prints the installer id it rehearsed: P4 holds for
the car only if the car's stage prints the same id.

## Files

| file | what |
|---|---|
| `stage.py` | on the Mac: `build` (the stage directory; refuses if `audit_helpers.py` or `audit_shim.py` fails), `backup` (the `Plugins/` tree to the Mac, verified, receipt to the stage), `upload` (backup, then FTP to `/mnt/hbuser/cicapps-stage`, sizes verified), `refill` (entropy pools), `install-app` / `uninstall-app` (over ssh, through the guard) |
| `payload/install.sh` | on the unit: preflight (P1 identity check of the running HmiMain, read-only; `REMOTE_HMI`; free space; the Mac's backup matches the live `Plugins/` tree), the HDD part (platform, `etc/version`, the staged apps), the backup check again, the G2 window, verify, the `CIC-CHANGES.md` entry to paste |
| `payload/uninstall.sh` | the backup check, kill switch, the G2 removal of `Plugins/APP` (one window), the HDD tree (`--keep-hdd`, `--remove-sshd`) |
| `payload/verify.sh` | the installed state (`--static` without the runtime checks) |
| `payload/lib.sh` | shared helpers: fixed paths, `act` (every change goes through it, so `--dry-run` prints exactly what would run), the G2 window |
| `build.sh`, `build-sshd.sh`, `sshd_config` | the platform build (SDK container) and the sshd bundle |
| `rescue.py` | on the Mac: removes the plugin over telnet when the HMI dies or keeps restarting because of it; `--check` only measures (`cic test rescue-crash rescue-freeze`) |
| `rehearse.py` | the emulator rehearsal (`cic test installer`) |

## Use

```sh
sh car/installer/build.sh                                                   # CicApps.so, cicsup, cicprobe (+ audits)
sh car/apps/status/build.sh                                                 # the status app
python3 car/installer/stage.py upload --pubkey ~/.ssh/<key>.pub --pools 200 # Plugins/ to the Mac (verified), then FTP to the HDD; nothing runs yet
```

Then, in a telnet shell on the unit (stable power):

```
ksh /mnt/hbuser/cicapps-stage/install.sh --dry-run      # prints every action; changes nothing
ksh /mnt/hbuser/cicapps-stage/install.sh                # asks you to type G2 and POWER
ksh /mnt/hbuser/cicapps-stage/verify.sh                 # after your reboot
ksh /mnt/hbuser/cicapps-stage/uninstall.sh              # the way back (first, on the Mac: stage.py backup)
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

`cic test installer` (`rehearse.py full`): one fresh emulated unit, three sessions with a guard report each: the backup to the Mac and
the base install over FTP and telnet (the platform + the status app; fault runs: no receipt and a receipt that does not match the live
tree, both refused before any change; the dropped-session check above), reboot, the status app declared, ssh; apps over ssh with no flash
window (the status app's rows follow the app list); uninstall (fault run: refused with the pre-install backup; then `stage.py backup`). The fault cases of the
shim are `cic test watchdog --mode crash` (`CicAppsCrash.so`, a crash in `create()`: HmiMain dead, no reset in the model, the console
shell answers) and `--mode late` (`CicAppsCrashHook.so`, a crash in the boot hook: a boot loop, measured per boot). The earlier rehearsal history is in
`docs/research/INSTALLER-WORKLOG.md`.
