# car/platform -- one shim, one supervisor, any number of apps

The app platform of the CIC: the only code of ours inside HmiMain (the shim), one supervisor on the HDD, and apps that are plain
processes on the HDD. Native Android Auto (`car/apps/aa`) is the first app, Doom (`car/apps/doom`) another; `car/apps/example` is the minimal one.

```
HmiMain (car binary)
 └─ Plugins/APP/CicApps.so  (G2: installed ONCE by car/installer; never changes when apps come and go)
     create(): ctor + handlers + vtable copy (start() posts the boot hook once)       RAM shm /cicapps (cicapps.h)
     boot hook (20 s after start): spawn /bin/ksh launcher ──► boot.sh ──► cicsup ◄──────────────┐
     pages: entry "Apps" -> app page / app list, terminalUI 210 (screen + keys to the app)        │
                                                                                                    │
/mnt/hbuser/cicapps  (HDD, PERSISTENT)                                                              │
  boot.sh  bin/cicsup  bin/cicprobe  bin/app.sh  etc/cicsup.conf  log/  entropy/                    │
  apps/<name>/app.conf + the app's files  ── declared in a slot, started on Open, watched ─────────┘
```

## Files

| File | What |
|---|---|
| `shim.cpp`, `CicApps.xml`, `CicApps.manifest` | the plugin (`Plugins/APP`, 3 files). Builds: `CicApps.so` (car), `CicApps-emu.so` (+ RAM log `/dev/shmem/cicapps-shim.log`, emulator only), `CicAppsCrash*.so` (fault injection, emulator only) |
| `cicsup.c`, `cicsup.conf`, `boot.sh` | the supervisor, its config, the launcher's script (kill switch `DISABLE`, then `exec cicsup`) |
| `cicapps.h`, `appset.h` | the shared-memory layout (platform header + 4 app slots; per-slot settings block) |
| `cicprobe.c` | read-only helper (`apps` prints the shared memory; `ms`, `size`, `free`, `ro`, `stamp`, `asfnv`, `remote_hmi` for the installer) |
| `app.sh` | `install NAME SRCDIR` / `uninstall NAME` / `list` on the unit (HDD only) |
| `apppkg.py` | an app's files per target from `car/apps/NAME/files.txt` (image / unit / car), tar stream for `stage.py install-app` |
| `audit_shim.py` | static audit of the car build of the shim (imports, call graph, strings, loops, XML ids; bound to the built file by its sha256); run by `build.sh`, `stage.py build` and `cic test audits` |
| `audit_helpers.py` | no car binary imports an SH-4 helper with a non-standard calling convention (libgcc is linked before libc); run by the car builds and `cic test audits` |
| `build.sh` | SDK container build of all of the above |

## The shim (inside HmiMain)

Same constraints as the proven installer shim: no work in `create()` beyond registrations (the boot hook is posted from `start()`),
every handler O(slots + settings) and non-blocking, no file I/O, no allocation after `create()`, RAM-only shared memory, one spawn per
HmiMain process. It interprets no app-specific value: it shows the title the supervisor declared and the status text and settings
the app published, and hands Open, focus and keys back through counters, focus words and the slot's key ring.

How several apps are presented (evidence, emulator):

- One plugin XML may carry several `pluginApp` entries, each its own CD/Multimedia row (proven, experiment exp1), but entries can
  not be hidden or emptied at runtime (text `""` shows `?`; proven, exp2), and a runtime `updateModel` of the entry's model does not
  change the CD/Multimedia row (proven: the row kept the XML text after the update). The car's own plugins title entries from
  `textIdModel`s (fixed text ids, `PIM.xml`), not runtime strings.
- Therefore ONE entry with the fixed text **"Apps"**. Its page (state 10): with one app installed, that app's page directly
  ("Open Android Auto", Status, settings, hint), so native AA is CD/Multimedia -> Apps -> Open Android Auto; with two or more, a list
  (the Open button shows the first app's title, buttons 41-43 the next ones) leading to state 30, the chosen app's page.
- The Open button is the page's first component, where the HMI puts the focus: the shim never sets a property on it (it is never
  hidden or greyed); its text is its model ("Open <title>" or a list title).
- Leaving the app's screen: MENU (or any hard key: the page loses focus), the app's `WANT_LEAVE`, or a key while the app is not
  running. A BACK held >= 1 s is meant to leave when the app takes BACK (`WANT_BACK`), but in the emulator the page receives BACK's
  down and up ~160 ms apart whatever the hold time (proven, `SHIM BACK held ms 160` for holds of 1.5 s and 3 s), so that path never
  triggers there; on the car: untested.
- Every id in `CicApps.xml` is unique across states, components, actions, models and events: a component whose id equalled a state
  id was never drawn (proven, emulator), `audit_shim.py` checks it.

## The supervisor

`cicsup /mnt/hbuser/cicapps`, started once per boot by the shim's boot hook (`/bin/ksh` launcher, priority 9, fds closed). Kill switch
`/mnt/hbuser/cicapps/DISABLE` (checked every second). Services: entropy-pool + sshd (`ssh=off` disables both), `svc=` daemons. Apps:

- every `apps/NAME/app.conf` is declared in the lowest free slot (rescan every 2 s: install, update and uninstall need no restart);
- an Open counted by the shim starts the app (`exec=` in the app directory, `CICAPP_SLOT/NAME/DIR/SHM` environment, `priority` <= 10,
  output to `log/NAME.log`, or `console=` in cicsup.conf);
- heartbeat watch (`hang_ms`, SIGKILL on a hang); after a death other than `exit(0)`: each `on_death=` hook (10 s cap) in the app
  directory, then the HMI's displayable is shown again if the app had taken the screen (`screen_owned`);
- per-app kill switch `apps/NAME/DISABLE` (stopped, its hooks run, not started again);
- settings before the first Open (`settings=PROGRAM`): at the declaration, while the app is not running, `PROGRAM --settings` publishes
  the settings block (declarations and current values from the app's own file) and exits; a choice made on the page while the app is
  not running is stored by `PROGRAM --set KEY=INDEX` (the app validates, writes its file atomically, republishes; the supervisor then
  acknowledges it). Both run in the app directory with a 10 s cap, start nothing else, and the value is used at the next Open. The shim
  keeps setting rows enabled while the supervisor runs.

### app.conf

```
title=Android Auto          shown on the HMI (<= 23 characters)
exec=naad                   program, relative to the app directory (or absolute)
args=...                    optional
priority=10                 <= 10 (HmiMain runs at 11)
hang_ms=3000                heartbeat timeout; 0 = not watched
settings=naad               optional: settings program; `naad --settings` / `naad --set KEY=VALUE` (below)
on_death=naaroute restore   restore hook, repeatable, run after a non-clean death
keep=naa.conf               file kept across an update by app.sh (repeatable)
```

### files.txt

`DEST MODE IMAGE UNIT CAR`: one line per file of `apps/NAME`, with the source per target: `IMAGE` = the emulator (`cic run --enable-apps`),
`UNIT` = an emulated car unit (stage.py with `CIC_TARGET=emu`), `CAR` = the car. `@empty` = an empty file, `@AA_CERT/F` = the AA head
unit certificate/key copied by path (emulator images only, CLAUDE.md §6 item 3; `apppkg.py` refuses it for any other target), `-` = not
installed for that target, `@DOOM_WAD` = the user's own Doom WAD (optional: left out when missing).

## Installing apps (no flash)

The base installer (`car/installer`) puts the platform on the unit once (the single G2 window). After that, apps are HDD files:

```
python3 car/installer/stage.py install-app aa        # tar over ssh into /mnt/hbuser/cicapps-stage/apps, then app.sh install
python3 car/installer/stage.py uninstall-app aa      # app.sh uninstall over ssh
```

Class PERSISTENT (CLAUDE.md §2): only `/mnt/hbuser/cicapps/apps/NAME` and the stage directory. No mount, no `EFS_RO`, no
`HBpersistence`, no boot flag, no reboot. Every remote command passes `car/tools/connect.py`'s guard. An update stops the running app
through its own kill switch first (the supervisor runs its restore hooks) and keeps its `keep=` files.

## Writing an app

`car/apps/example/example.c` is the whole contract in ~100 lines: find the slot (`CICAPP_SLOT`, `CICAPPS_SHM`), beat at least once a
second, publish a status text, declare settings (`appset.h`) and take the user's choices, own the screen and keys while `focus == 1`,
exit 0 on SIGTERM; `--settings` / `--set` for the settings protocol. Restore whatever the app changes outside its own directory in an `on_death=` hook.

## Tests (emulator)

`cic test boot-apps` (boot hook once, supervisor, every app declared, settings published before any Open, sshd), `aa-route`, `aa-conf`,
`aa-ui` (native AA as the platform's app), `apps` (all apps: settings before Open, uninstall/install, list, page, Open, setting, kill,
uninstall), `doom`, `installer` (base install -> ssh -> `install-app aa` -> Open -> settings -> kill -> `uninstall-app` -> base
uninstall; guard reports per session), `aa --phone`.
