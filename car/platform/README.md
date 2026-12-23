# car/platform -- one shim, one supervisor, any number of apps

The app platform of the CIC: the only code of ours inside HmiMain (the shim), one supervisor on the HDD, and apps that are plain
processes on the HDD. The status app (`car/apps/status`) is the first one and, at the first car install, the only one: it shows the
platform's state and holds its switches. Native Android Auto (`car/apps/aa`) and Doom (`car/apps/doom`) are added later over ssh;
`car/apps/example` is the minimal one.

```
HmiMain (car binary)
 └─ Plugins/APP/CicApps.so  (G2: installed ONCE by car/installer; never changes when apps come and go)
     create(): ctor + handlers + vtable copy (start() posts the boot hook once)       RAM shm /cicapps (cicapps.h)
     boot hook (20 s after start): spawn /bin/ksh launcher ──► boot.sh ──► cicsup ◄──────────────┐
     pages: entry "Apps" -> app page / app list, terminalUI 210 (screen + keys to the app)        │
                                                                                                    │
/mnt/hbuser/cicapps  (HDD, PERSISTENT)                                                              │
  boot.sh  bin/cicsup  bin/cicprobe  bin/app.sh  etc/cicsup.conf  etc/version  log/  entropy/       │
  apps/<name>/app.conf + the app's files  ── declared in a slot, started on Open, watched ─────────┘
```

## Files

| File | What |
|---|---|
| `shim.cpp`, `CicApps.xml`, `CicApps.manifest` | the plugin (`Plugins/APP`, 3 files). Builds: `CicApps.so` (car), `CicApps-emu.so` (+ RAM log `/dev/shmem/cicapps-shim.log`, emulator only), `CicAppsCrash*.so` (fault injection, emulator only) |
| `cicsup.c`, `cicsup.conf`, `boot.sh` | the supervisor, its config, the launcher's script (kill switch `DISABLE`, then `exec cicsup`) |
| `VERSION` | the platform and installer versions: the one source (below) |
| `capstate.h` | who uses the video capture (rear-view camera check, read only); used by the supervisor and Android Auto |
| `cicapps.h`, `appset.h` | the shared-memory layout (platform header + 4 app slots; per-slot settings block) |
| `cicprobe.c` | read-only helper (`apps` prints the shared memory; `ms`, `size`, `free`, `ro`, `stamp`, `asfnv`, `remote_hmi` for the installer) |
| `app.sh` | `install NAME SRCDIR` / `uninstall NAME` / `list` on the unit (HDD only) |
| `apppkg.py` | an app's files per target from `car/apps/NAME/files.txt` (image / unit / car), tar stream for `stage.py install-app` |
| `audit_shim.py` | static audit of the car build of the shim (imports, call graph, strings, loops, XML ids; bound to the built file by its sha256); run by `build.sh`, `stage.py build` and `cic test audits` |
| `audit_helpers.py` | no car binary imports an SH-4 helper with a non-standard calling convention (libgcc is linked before libc); run by the car builds and `cic test audits` |
| `build.sh` | SDK container build of all of the above |

## The shim (inside HmiMain)

Same constraints as the proven installer shim: no work in `create()` beyond registrations (the boot hook is posted from `start()`),
every handler O(slots + settings) and non-blocking, no file I/O, no allocation after `create()` but the posted closures, RAM-only shared
memory, one spawn per HmiMain process. From the boot hook on, one closure a second compares one word per slot (`can_open_itself`, below). It interprets no app-specific value: it shows the title the supervisor declared and the status text and settings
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
- an Open counted by the shim starts the app, `start=boot` starts it without one (`exec=` in the app directory, `CICAPP_SLOT/NAME/DIR/SHM` environment, `priority` <= 10,
  output to `log/NAME.log`, or `console=` in cicsup.conf);
- heartbeat watch (`hang_ms`, SIGKILL on a hang); after a death other than `exit(0)`: each `on_death=` hook (10 s cap) in the app
  directory with the app's environment, then the HMI's displayable is shown again if the app had taken the screen (`screen_owned`; a hook
  that settles the screen itself clears it: `naad --restore`, which must not cover the rear-view camera);
- per-app kill switch `apps/NAME/DISABLE` (stopped, its hooks run, not started again; checked at every scan, so within ~2 s);
- settings before the first Open (`settings=PROGRAM`): at the declaration, while the app is not running, `PROGRAM --settings` publishes
  the settings block (declarations and current values from the app's own file) and exits; a choice made on the page while the app is
  not running is stored by `PROGRAM --set KEY=INDEX` (the app validates, writes its file atomically, republishes; the supervisor then
  acknowledges it). Both run in the app directory with a 10 s cap, start nothing else, and the value is used at the next Open. The shim
  keeps setting rows enabled while the supervisor runs.
- `refresh=apps` (opt-in, the status app): `PROGRAM --settings` runs again, while the app is not running, after every scan that changed the
  app list or an app's `DISABLE` file, so rows that describe the other apps stay current;
- a state file for readers, `/dev/shmem/cicsup.state` (RAM; rewritten when it changes, checked every second): `pid`, `start_ms`
  (`CLOCK_MONOTONIC` at its start: the uptime), `ssh`, `sshd` (`running pid N`, or why not: `ssh=off`, no entropy pool left, waiting for
  entropy, waiting for the network, `sshd -t` failed, restarting), `pools` (one-use pool files left). The status app and `verify.sh` read it.

The master kill switch `DISABLE` (code: `cicsup.c`, `boot.sh`): checked every second while the supervisor runs; when it appears the
supervisor stops every app (restore hooks run) and sshd/entropy-pool and exits. `boot.sh` starts nothing at any later boot while it exists.
Removing it does not restart anything: the shim's boot hook runs once per HmiMain process, so the platform comes back at the next boot.
telnet and FTP (inetd) are not affected. The status app can set it but not clear it (it is stopped with everything else, and the shim
greys the setting rows without a supervisor): clear it over telnet or FTP (`rm /mnt/hbuser/cicapps/DISABLE`).

### app.conf

An app inherits every property below and names only those it changes, one `name=value` per line. The table in `cicsup.c` (`PROPS`) is
the one place for names, defaults and allowed values. An unknown name is logged and ignored; a bad value is logged and the default used.

| name | default | values | meaning |
|---|---|---|---|
| `title` | the app's name | text, up to 23 characters | shown on the HMI |
| `exec` | none (the app cannot start) | path | the program, relative to the app directory or absolute |
| `args` | none | text | its arguments |
| `priority` | 10 | 1..10 | HmiMain runs at 11 |
| `hang_ms` | 3000 | 0..3600000 | heartbeat timeout; 0 = not watched |
| `start` | `open` | `open`, `boot` | `open`: started when the user opens it. `boot`: started in the background after the supervisor's first scan |
| `can_open_itself` | `no` | `no`, `yes` | `yes`: the running app may ask to come on screen without a button press |
| `settings` | none | path | the program of the settings protocol: `--settings`, `--set KEY=INDEX` |
| `refresh` | `no` | `no`, `apps` | `apps`: run `--settings` again after app-list changes (the status app) |
| `on_death` | none | command, up to 4 lines | restore hook, run after a death other than `exit(0)` |
| `keep` | none | file name, repeatable | kept across an update (read by `app.sh`) |

**`start=boot`**: the app has no screen and gets no keys until it is opened. Off always wins; switched On (or installed) while the unit runs,
it starts at once. After a death or a hang its hooks run and it starts again after 2, 4 and 8 s; the 4th failure gives it up until the
next boot. An Open still starts it, and the count starts again. A clean `exit(0)` is not restarted.

**`can_open_itself=yes`**: the running app counts up `open_req` in its slot. The supervisor refuses (and logs why) when the property is
`no`, when an app is already on screen, when the HMI uses the video capture (rear-view camera, `capstate.h`) or when the capture state
cannot be read; it withdraws a permission the shim has not used yet when the camera comes on. Otherwise the shim,
which looks once a second, puts the app on screen in the state of a user's Open (`n_opens`, `active`, page 210, focus). The app sees the focus arrive, or nothing. The shim opens the
page with an RHMI `focusEvent`, the event the car's own `TerminalUIApp.xml` declares for its page. Emulator: it opened the app from the
main menu, Radio, Navigation, Telephone, CD, the option menu and another app's page. HmiMain refuses an `actionEvent` (the Open button's
event) that comes from the main menu, BACK out of the app included; after the first self-open the shim uses the focusEvents for every page.
HmiMain itself refuses the event while its parking view is open (read from its code, not tested). On a car: untested.

### files.txt

`DEST MODE IMAGE UNIT CAR`: one line per file of `apps/NAME`, with the source per target: `IMAGE` = the emulator (`cic run --enable-apps`),
`UNIT` = an emulated car unit (stage.py with `CIC_TARGET=emu`), `CAR` = the car. `@empty` = an empty file, `@AA_CERT/F` = the AA head
unit certificate/key copied by path (CLAUDE.md §6 item 3), `-` = not
installed for that target, `@DOOM_WAD` = the user's own Doom WAD (unit, car: installed without it when missing;
image: the app is left out).

No app makes `cic image build --enable-apps` or `cic run --enable-apps` fail: one whose build fails or whose inputs are missing is left
out with a warning (`apppkg.py`); only the platform and the status app are required.

## The status app

`car/apps/status` (title "Status"). The first car install is the platform with this app only (`car/installer`); every other app comes
later over ssh. Its page (CD/Multimedia -> Apps; with the status app alone that is its page directly), before any Open, from its
settings program (`status --settings` / `status --set`, run by the supervisor; `refresh=apps`):

| row | values | effect |
|---|---|---|
| one per other app, its title | On / Off | that app's kill switch `apps/NAME/DISABLE` (within ~2 s: a running app is stopped, its restore hooks run) |
| Uninstall app | - / each other app's name | chooses an app; nothing happens yet (kept in `apps/status/status.state`) |
| Remove chosen app? | No / Yes, remove | Yes: `ksh bin/app.sh uninstall NAME` in its own process (the app's kill switch, wait, `rm` of `apps/NAME`) |
| Kill switch (all) | Off / ON: stops all | `DISABLE`: everything stops within ~1 s, this app too (see the kill switch above for clearing it) |

The two uninstall rows exist only while another app is installed; their labels are fixed because the shim redraws its page only on page
events (a row that appeared after a choice would show late). The status app never offers itself; it is removed only over ssh
(`stage.py uninstall-app status`). The platform itself is never removed from the HMI: that is a flash write (G2).

Open shows its own screen (layermanager displayable 301 with Doom's display code, `car/apps/doom/lmgr.c`, `qnx_backend.c`; 8x8 font at
2x): the versions (this build and the installed record `etc/version`: platform, installer, installer id, shim sha256, plugin file size),
the supervisor (pid, uptime, one-use pools left), sshd (running, or why not), the kill switch, every app with its slot, state and switch,
the last supervisor log lines, and the commands that remove the platform (`stage.py backup`, then `uninstall.sh` over ssh). BACK or MENU
leaves; the screen is given back (displayable 256) when the page loses the focus. While it runs, its status line is
`up <h>h<mm>, ssh <on|off|no pool|...>, <n> apps`. If displayable 301 is held by another app (Doom paused), the screen is not drawn and the
next key leaves.

What it writes (its own review, CLAUDE.md G2b "an app that writes outside its own directory"), all under `/mnt/hbuser/cicapps`:
`apps/status/status.state`, `apps/NAME/DISABLE` of another app (create/remove), `DISABLE` (create/remove), and `apps/NAME` removed by
`app.sh` (HDD only). Names are checked (`[a-z0-9_-]`, 1-15, an existing `apps/NAME/app.conf`, never the status app). It reads the shared
memory, `/dev/shmem/cicsup.state`, `etc/version`, `etc/cicsup.conf`, `log/cicsup.log` and stats the plugin file. Nothing on flash, no
mount, no signal.

Evidence: emulator (`cic test status`); **untested on a car**, including its screen (displayable 301 itself is car-proven by Doom,
`docs/research/DISPLAY-PERFORMANCE.md`).

## Versions

`car/platform/VERSION` (`platform=`, `installer=`) is the one source: `car/apps/status/build.sh` compiles it into the status app,
`stage.py` writes it into the stage's `VERSION` with `installer_id` (sha256, 12 hex, of the stage's program files: scripts, plugin,
binaries, `cicapps/`, `apps/`; not keys, pools, the P1 reference or sshd), `shim_sha256`, `installed_by` and `apps`, and `install.sh`
installs that as `/mnt/hbuser/cicapps/etc/version`. The emulator's `--enable-apps` payload writes the same keys with `installed_by=emulator`.
The rehearsal prints the installer id of what it rehearsed; the same build staged for the car prints the same id (P4).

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

`car/apps/example/example.c` is the whole contract in ~200 lines: find the slot (`CICAPP_SLOT`, `CICAPPS_SHM`), beat at least once a
second, publish a status text, declare settings (`appset.h`) and take the user's choices, own the screen and keys while `focus == 1` (the example draws its own screen: title, greeting, key count, last key; the status app's and Doom's display path),
exit 0 on SIGTERM; on SIGUSR1 it asks to come on screen (`open_req`, only with `can_open_itself=yes`); `--settings` / `--set` for the settings protocol. Restore whatever the app changes outside its own directory in an `on_death=` hook.

## Tests (emulator)

`cic test boot-apps` (boot hook once, supervisor, every app declared, settings published before any Open, sshd), `status` (the status app:
its page, per-app off/on before and after Open, its screen, uninstall of an app from the page, the master kill switch and the next boot), `aa-route`, `aa-conf`,
`aa-ui` (native AA as the platform's app), `apps` (all apps: settings before Open, uninstall/install, list, page, Open, setting, kill,
uninstall), `apps-start` (`start=boot`, `can_open_itself`), `doom`, `installer` (backup to the Mac -> fault runs without a matching backup -> base install with the status app -> ssh ->
`install-app aa` -> Open -> settings -> kill -> `uninstall-app` -> base uninstall; guard reports per session), `aa --phone`.
