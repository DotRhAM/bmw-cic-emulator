> Adopted 2026-12-20: this proposal became gate G2b in CLAUDE.md section 1a (with changes; CLAUDE.md is the binding text). Kept as the
> reasoning behind it.

# Proposed CLAUDE.md wording: gate G2b (boot-started HDD supervisor)

**Status: proposal for the user to accept, edit or reject. CLAUDE.md is not edited by this work.**
Evidence: `car/installer/README.md` (emulator rehearsal; nothing here ran on the car).

## Why a new gate is needed

G2 (CLAUDE.md §1a) allows one new plugin directory and says "the first install is a no-op plugin". H6 forbids creating
boot-persistence, with the plugin directory as the only exception. The installer's shim does one thing a no-op plugin does not:
**about 20 s after HmiMain loads it, on the HMI's own dispatcher thread, it spawns `/bin/ksh` once, and that shell starts the
HDD supervisor (`cicsup`), which starts `entropy-pool` and `sshd`, and later the apps the user Opens.** That is boot-started code
living on the HDD. The shim is the app platform's one shim (`car/platform`): it serves every app, so it is installed once and never
changes when apps are added or removed; apps are HDD files installed over ssh with no flash write. H6's exception
("a plugin directory installed under gate G2") arguably covers the plugin, not what the plugin starts. G2b makes the second step
explicit, with its own conditions, instead of interpreting H6 past its wording.

## Text to insert after G2 in §1a

> ### G2b — the G2 plugin may start the HDD supervisor at boot
>
> - **Prerequisites:** G2 met and used once for the no-op plugin (it survived a full boot, was uninstalled and reinstalled cleanly).
>   P4: the installer rehearsal in the emulator passed on the installer version being used (`car/installer/runs/*.json`: full run x2,
>   fault runs `powercut`, `corrupt`, `nosshd`, `suploop`, `killswitch`, `crashshim`). P5: the power-on → serial-login and
>   power-on → plugin-load times have been measured on this unit (G2 already asks for them).
> - **Scope:** the platform shim (`Plugins/APP/CicApps.so` + `CicApps.xml` + `CicApps.manifest`, frozen after review,
>   `car/platform/audit_shim.py` PASS) may, once per HmiMain process, spawn `/bin/ksh` with the fixed launcher string in
>   `car/platform/shim.cpp`. Everything it leads to lives under `/mnt/hbuser/cicapps` (supervisor, apps in `apps/<name>`) and
>   `/mnt/hbuser/openssh` (HDD, PERSISTENT class) and is replaced over ssh/FTP **without any further flash write**. Adding,
>   updating or removing an app (`stage.py install-app` / `uninstall-app`, `app.sh` on the unit) is PERSISTENT, not a G2 action.
> - **Conditions (all must hold in the shim that is installed):**
>   1. nothing in `create()` but the framework constructor, handler registrations and a copy of the object's own vtable
>      whose `start()` slot calls the framework's `start()` and then makes one `PluginApp::post()` (no file, no thread, no
>      spawn in either; a post made before `start()` is dropped by the framework, proven by disassembly and in the emulator);
>   2. the spawn happens only from the posted closure, i.e. on the HMI thread after HmiMain is up and dispatching, at least
>      `BOOT_DELAY_MS` (20 000) after the framework started the app;
>   3. a single attempt per HmiMain process (no retry loop in HmiMain); the child is `/bin/ksh` from the boot IFS (RAM), with
>      fds 0–2 closed, `SPAWN_NOZOMBIE`, its own session and an explicit priority below the HMI's; the boot hook posts nothing
>      further (the shim makes exactly one `post()` in its life);
>   4. nothing on the HMI thread touches the HDD; "Open" only increments a shared-memory counter; every handler is bounded by
>      the fixed slot and settings counts and only reads/writes the RAM shared memory and calls the plugin framework; the shim
>      interprets no app-specific value;
>   5. kill switch: `/mnt/hbuser/cicapps/DISABLE` makes the launcher and the supervisor do nothing (checked at start and every
>      second while running); it can be created over ssh, telnet or FTP;
>   6. the supervisor never writes outside `/mnt/hbuser/cicapps`, `/mnt/hbuser/openssh` (pid/log) and `/dev/shmem`, never touches
>      `/dev/fs0*`, `/mnt/HBpersistence`, `/mnt/EFS_RO`, starter/inetd configuration or a system process; it starts an app only
>      when the user Opens it, at a priority <= 10 (HmiMain: 11), and after an app's non-clean death runs that app's own restore
>      hooks and gives the screen back to the HMI; each app has its own kill switch `apps/<name>/DISABLE`;
>   7. sshd runs only with a fresh one-use entropy pool (a file written by the Mac, handed to `entropy-pool` exactly once and
>      unlinked by it); no pool left = no sshd, telnet/FTP unchanged.
> - **Rollback, in order of preference:** (a) `touch /mnt/hbuser/cicapps/DISABLE` (no flash write; the shim stays loaded but idle);
>   (b) `uninstall.sh` (G2 procedure: removes only `Plugins/APP`); (c) if the HMI does not come up: serial login (P2), then the G2
>   removal by hand: `mount -uw /mnt/EFS_RO; rm` the three files; `rm -r` the directory; `sync; mount -ur /mnt/EFS_RO`.
> - **Still halt-and-ask:** any change to the shim binary (a new G2 install), any boot hook other than this one, any supervisor
>   feature that writes outside the paths in condition 6, any app that writes outside its own directory without its own review.
> - **After:** the `CIC-CHANGES.md` entry `install.sh` prints.

And in H6, extend the exception: "— the only exceptions are a plugin directory installed under gate G2 (§1a) **and the single
HDD-supervisor start that plugin performs under gate G2b**". Apps the supervisor starts on Open are not boot persistence
(nothing runs at boot but the supervisor and sshd).

## What the user decides (not settled by the emulator)

- `REMOTE_HMI` on the car (LEDGER B39): `nicht_aktiv` means no plugin loads; the installer refuses in that case.
- The HMI watchdog / reset behaviour for a shim that crashes in `create()` is modelled, not measured; P2 (serial console) is the
  recovery path and must be proven first. The emulator's loop timing (README section 6) is the emulator's, not the car's.
- The installer's P1 check reads three 1 MiB windows of the running HmiMain's text through `/proc/<pid>/as` (read-only, the
  `out/p_mem` method used on the car for CicHighEceUsaRoot). It has not run against HmiMain on the car.
- On the car the en0 address comes up ~24 s after HMIReady; the supervisor waits for it, so sshd comes up after telnet would.
