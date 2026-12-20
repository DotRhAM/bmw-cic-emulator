> Archived 2026-12-20: the work log of the installer's emulator rehearsals up to phase 5c (run tags, retired tools and old names such as
> `AppShim.so`, `faults.py`, `emu-unit.sh` are as they were then). The current on-car reference is `car/installer/README.md`.

# car/installer — one-time installer of the app platform (shim plugin, HDD supervisor, sshd at boot); apps over ssh

EMULATOR WORK ONLY. Nothing here ran on the car; the user runs the installer on the car themselves, under CLAUDE.md G2 (and the
proposed G2b, `PROPOSED-GATE.md`). Labels: **proven** = seen in an emulator run named here or read from a file/disassembly named
here; **inferred**; **untested**. "Emulator" = the car's unmodified HmiMain, libAppFramework, io-net/npm-tcpip-v4, inetd/ftpd/
telnetd/login, ksh and EFS_RO tools in QEMU (patch 0033), with fake MOST/OTF/EEPROM, SYNTHETIC coding (REMOTE_HMI aktiv), the SDK's
devf-ram and devn-smc9000.so.

RESULTS: section 6 (from `var/runs/installer/*.json`): full rehearsal 24/24 x3 (R3-R5); every fault 2 passing runs (powercut, corrupt, nosshd, suploop, killswitch, crashshim, crashhook).

## 1. What the user gets

After **one** install of the platform (`car/platform`: one G2 flash write of 3 small files), every boot:

```
HmiMain loads Plugins/APP/CicApps.so  (create(): ctor + handlers + a vtable copy whose start() posts once; nothing else)
   framework start() -> post(closure, 20 s)
   20 s later, on the HMI thread:  spawn /bin/ksh -c <launcher>        (IFS binary, fds closed, prio 9, no zombie, once)
      launcher: waits for /mnt/hbuser/cicapps/boot.sh (<=120 s), exec ksh boot.sh
         boot.sh: DISABLE?  -> nothing.   else exec cicsup /mnt/hbuser/cicapps
            cicsup: entropy-pool <next one-use pool>  ->  EGD ready  ->  wait for 169.254.199.99  ->  sshd -t  ->  sshd -D -e
                    apps/<name>/app.conf -> declared in the shared memory; "Open" on the HMI -> the app (restore hooks on death);
                    svc=... daemons;  backoff 2..300 s;  heartbeat; capped logs
```

Apps and the supervisor are files on the HDD: `stage.py install-app NAME` / `uninstall-app NAME` over ssh (`app.sh` on the unit) —
no more flash writes, no mount. The shim is the only frozen piece; it serves every app (`car/platform/README.md`).

## 2. Files

| path | what |
|---|---|
| `../platform/` | the platform the installer puts on the unit: shim (`CicApps.so`/`.xml`/`.manifest`), `cicsup`, `cicprobe`, `boot.sh`, `cicsup.conf`, `app.sh` (`car/platform/README.md`) |
| `payload/install.sh`, `uninstall.sh`, `verify.sh`, `lib.sh` | the unit side (ksh, absolute car paths, `--dry-run`, §2 classification in each header) |
| `stage.py` | Mac side: builds the stage, uploads it the car-verified FTP way (`car/tools/SSH-HANDOFF.md`), `refill` for entropy pools, `install-app` / `uninstall-app NAME` over ssh (HDD only, every remote command through `car/tools/connect.py`'s guard) |
| `build.sh` | runs `car/platform/build.sh` (SDK container; checks every shim import against the car's exported symbols) |
| `rehearse.py` | end-to-end rehearsal on an emulated car unit, through the emulator's public interfaces only (`cic run --headless --unit`, `cic ctl`, the unit's forwarded ports, `CIC_TARGET=emu:<unit>`); results in `runs/` |
| `PROPOSED-GATE.md` | proposed CLAUDE.md gate G2b |

## 3. Using it on the car (the user)

1. Mac: `./build.sh` (once), then
   `python3 stage.py upload --pubkey ~/.ssh/<key>.pub --pools 200` — add `--sshd-bundle DIR` (the rehearsal uses `var/sshd-bundle`, built by `sh car/installer/build-sshd.sh`; override with `CIC_SSHD_BUNDLE`) and `--gen-host-key DIR` only if
   the unit has no `/mnt/hbuser/openssh` yet (yours has: the installer keeps existing binaries, config, host key and
   authorized_keys). Credentials are read from `car/tools/cic.env` at run time, never printed. Uploads go to
   `/mnt/hbuser/cicapps-stage` (HDD, ~3.5 MB with a fresh sshd bundle) and include `p1/HmiMain.text` (three FNV-1a hashes of
   1 MiB windows of the analysed HmiMain's text segment) for the identity check.
2. Telnet to the unit, then `ksh /mnt/hbuser/cicapps-stage/install.sh --dry-run`, read it, then without `--dry-run`.
   It asks you to type `G2` (P1–P3 logged, you present) and `POWER` (stable power). It prints the `CIC-CHANGES.md` entry.
3. Reboot (yours to do, H8). ~20 s after the HMI is up the supervisor starts; sshd comes up once en0 has its address.
   `ksh /mnt/hbuser/cicapps-stage/verify.sh` shows the state.
4. Apps (after the reboot, sshd up): `python3 stage.py install-app aa` (build it first: `sh car/apps/aa/build.sh`); then
   CD/Multimedia -> Apps -> Open Android Auto. `python3 stage.py uninstall-app aa` removes it. PERSISTENT (HDD) only.
   Kill switch any time: `touch /mnt/hbuser/cicapps/DISABLE` (everything), `touch /mnt/hbuser/cicapps/apps/NAME/DISABLE` (one app).
5. Entropy: each boot consumes exactly one pool file (`/mnt/hbuser/cicapps/entropy/pool.*`; 64 KiB each by default; the unit has no
   RNG). The log says `POOL-LOW` below 5; `python3 stage.py refill --pools 200` tops up over FTP. No pool = no sshd, telnet unchanged.
6. Undo: `ksh /mnt/hbuser/cicapps-stage/uninstall.sh` (kill switch, then the G2 removal of `APP` only, then the HDD tree with every app;
   `/mnt/hbuser/openssh` is kept unless `--remove-sshd`). It runs while HmiMain has the `.so` mapped: unlinking it works, opening
   it for writing does not ("Resource busy", emulator) — which is why neither script ever rewrites a plugin file in place.
7. If the HMI does not come up after an install (shim crash), see 6.2 `crashshim` / `crashhook` for what the emulator showed and
   the serial-console undo (`mount -uw /mnt/EFS_RO`, `rm` the 3 files, `rm -r` the dir, `sync`, `mount -ur /mnt/EFS_RO`).

## 4. Design decisions (and why)

- **Trigger = a delayed `post()` made right after the framework starts the app** (proven in the emulator, section 6).
  `PluginApp::post(Runnable*, unsigned)` tail-calls `PluginAppHandler::post` (deadline = `Sys::now()` + delay x 1 000 000, i.e. ms)
  and `PluginAppHandler::enqueue`, which **drops every message while the handler is not started**: its ctor sets state 2, only
  `PluginAppHandler::start()` (from the virtual `PluginApp::start()`, vtable slot 2) sets 0 (proven, disassembly
  `archive/analysis/libs/libAppFramework.A.so.dis` 0xb0fc, 0xedc0, 0xee4c, 0xeb8a, 0xf050, 0xa71c). A post from `create()` therefore never
  ran (proven, emulator: `AppShimDbg.so` showed create() ran and the closure did not). The shim copies its own object's vtable
  (26 slots of `_ZTVN3bmw9PluginAppE` + the 2 header words), points the `start` slot at a wrapper that calls the framework's
  `start()` first and then posts once; only this instance uses the copy. The framework calls `start()` at boot without any user
  action (proven, emulator: marker from the wrapper, boot hook ran at uptime 51-66 s). `MethodClosure0::run` (0xdbc4) calls
  `{pfn, delta}` with `this = obj + delta`, bit 0 of pfn = virtual, and deletes itself: a plain function with `this` in r4 is a
  valid target (proven). The closure runs on the dispatcher thread, so the HMI is up and dispatching (inferred "HMI-ready" proxy;
  the car's `HMIReady` comes ~8.6 s after HmiMain starts, `docs/research/BOOT-CHAIN.md` section 2b).
- **Nothing on the HMI thread can wait for the HDD.** The spawn target is `/bin/ksh` (boot IFS, RAM); `spawn()` returns once
  procnto has created the process; the launcher's wait loop runs in the child. Open only bumps a counter (the prototype spawned
  `appd` from a path in the HMI thread; on the car that path would be the HDD).
- **Single attempt.** A crashing/missing supervisor costs nothing but its own absence; nothing re-spawns it until the next boot.
- **Entropy: a stock of one-use pools, not a per-boot "carry-forward".** `entropy-pool` serves 255 B per TCP connection, so
  drawing a next-boot pool from the current one is slow and could only ever shrink; the unit has no entropy source of its own.
  A pool file written by the Mac is handed to the helper exactly once (the helper unlinks it at start; car-proven behaviour,
  `docs/research/SSH-ON-CIC.md` 2.1). 200 x 64 KiB = 200 boots; `stage.py refill`. Alternative for later: `jitter-egd` (unproven on the unit).
- **Retry, never a tight loop.** A missing sshd binary or a failing `sshd -t` is retried with the backoff (2, 4, ... 300 s),
  so putting the binary back over FTP brings sshd up without a reboot (proven, fault `nosshd`). A service that was never started
  keeps counting failures (the "healthy for 60 s" reset needs a start).
- **No log file is held open across a reset.** In the emulator's flash file system, lines appended to a file that a process kept
  open were lost at the next reset (proven: `boot.log` kept by the exec'd supervisor as stdout lost every earlier boot's line);
  `boot.sh` now opens-appends-closes per line and execs `cicsup` with stdout/stderr on `/dev/null`; `cicsup` itself already
  opened/closed `cicsup.log` per line. The service and app logs (`sshd.log`, `svc.log`, `<app>.log`) are held by the child and can lose
  their tail on a power cut (accepted; inferred to apply to the car's HDD as well, untested).
- **sshd under the supervisor** in the foreground (`-D -e`), with the car-verified config unchanged (ListenAddress 169.254.199.99,
  port 22, publickey only, no UsePAM). The supervisor waits until that address exists (on the car en0 is configured ~24 s after
  HMIReady, `docs/research/BOOT-CHAIN.md` §5; the emulator reproduces "late" with `NETDELAY`).
- **The installer never replaces** an existing `/mnt/hbuser/openssh` file, `cicsup.conf`, host key or `authorized_keys`; never
  modifies an existing EFS_RO file; is idempotent (second run: no flash write).
- **P1 check on the unit = the running image, read-only.** `/usr/Hmi/bin/HmiMain` is NOT readable at runtime (proven twice:
  car `private/dumps/CICDUMP-20261215-1321/_LOG.txt`, `cp -R /usr/Hmi` copied only `data/` and `otf/`; emulator, `/usr/Hmi/bin` vanishes
  once HmiMain runs). So `cicprobe asfnv PID VADDR LEN` hashes three 1 MiB windows (start, middle, end) of the running HmiMain's
  text segment (PT_LOAD 0x08040000, 0x1139924 B) through `/proc/PID/as` opened O_RDONLY, the `out/p_mem` method already used on
  the car for CicHighEceUsaRoot (`docs/research/CICROOT-LIVE.md`); `stage.py` computes the same hashes from `firmware/local/f13-us/HmiMain.elf`.
  Proven equal in the emulator (car HmiMain binary). On the car: untested; the user's logged P1 stays the gate prerequisite.
- **REMOTE_HMI** read the plugin-loop.md way: car `cp` of `/dev/eeprom/Coding/Cod_Master/HMI` to `/tmp`, decoded by `cicprobe`
  from the copy. The file name `HMI` is the emulator's (fake-eeprom serves the coding dir); on the car the names in
  `Cod_Master/` are unverified — if `HMI` is absent the installer aborts in preflight (nothing changed).

## 5. The emulated unit

The installer runs against the **default emulator unit** (`cic run`, unit `car`, profile `f13-us`), not a separate
installer image: same IFS (`var/images/cic.ifs`), same flash model, same HDD, same ports. Full description, labels and
evidence: `docs/research/emulator/unit-notes/unit.md`. In short (proven in the emulator unless marked):

| piece | how |
|---|---|
| flash | byte copies of the car's `fs0p3` (`/mnt/EFS_RO`, 32 MiB) and `fs0p1/p5/p6` (`/mnt/equalizing`, `/mnt/HBpersistence`, `/mnt/logistics`) from `private/dumps/flash-20261215`, in two host-backed NV windows (QEMU patches 0033/0034) under the SDK's `devf-ram -i9/-i10` (arrays 9/10: never `/dev/fs0*`). FFS3 mounts them by their stored names. EFS_RO is `mount -ur` at boot; `mount -uw`/`-ur` work; a write while ro is refused |
| HDD | a sparse 80 GB image on QEMU mmio-IDE (patch 0034), the car's MBR layout (type 77, `hd0t77`..`hd0t77.5`), qnx6 via the car's `io-blk`/`fs-qnx6` and the SDK `devb-eide`; mounted as `/mnt/hbnavi`(ro) `hbcddb`(ro) `hbdata`(ro) `hbuser` `hbmedia` `hbdebug` per the car's `/etc/hddmgr.conf`; partitions are 1-4 GiB, not the car's sizes; seeded from `private/dumps/hdd-20261217` (skips listed in the profile) |
| network | SMC91C111 + the car's io-net/npm-tcpip, `netinit.sh -i en0 -d -a 169.254.199.99` as the car's starter runs it, then devc-pty + inetd (ftp/telnet as the car's `inetd.conf`); QEMU user net: the Mac reaches the unit on per-unit forwarded ports printed at start and written to `<unit>/target.env` (`CIC_TARGET=emu[:unit]` makes `stage.py`, `car/tools/connect.py` and this rehearsal use them) |
| accounts | emulator-only `/etc/passwd`+`/etc/shadow` (`emulator/emu.env`) — never the car's |
| reboot / power | `cic ctl reset` = QMP `system_reset` (IOC reset, state kept); `cic ctl quit` = power off; the watchdog model (fake-mtp -W) resets on a dead HmiMain |
| guards | per session, `<unit>/guard/guard-*.json`: every changed 256 KiB unit of each emulated flash partition, every EFS_RO rw window with its duration and verdict, coding-store writes, FORBIDDEN total |

## 6. Results (2026-12-19, `var/runs/installer/<tag>.json`, `<tag>-*.txt|png`)

All runs: fresh provisioned unit, Mac-side transport exactly as on the car (stage.py over active FTP, install over telnet,
uninstall over ssh), emulator-only credentials. **Timing caveat:** every run had at least one other QEMU on the host (a leaked
`qemu-system-sh4` of another agent, pid 83174, held a slot all day; I never touch QEMUs I did not start) and most ran 2-3 of mine
in parallel. The numbers below are emulator numbers under load (TCG, host-typed bring-up), not timing-grade and not the car's.

### 6.1 End-to-end (`rehearse.py full`)

Since the platform merge (2026-12-19, phase 5b) the rehearsal has three sessions with one guard report each: base install (one G2
window), apps over ssh (`install-app aa`, Open from the HMI, settings, kill -9 -> restore hooks, `uninstall-app`; **no** EFS_RO
window), base uninstall (one G2 window). Runs before that used the earlier `AppShim.so` in `Plugins/NAP` and `appd`/`napp`.

| run | result | note |
|---|---|---|
| R1 (platform, `cic test installer`, 2026-12-19) | **34/34** | three sessions: base install (G2 window 232 ms, ALLOWED), `install-app naa` over ssh -> declared -> Open from the HMI (naad running, 4 settings) -> settings press changed one naa.conf line -> kill -9 naad -> `naaroute restore` + `naad --restore` 2/2, capture state as before -> `uninstall-app` (guard: 0 FORBIDDEN, **no** EFS_RO window) -> base uninstall over ssh (undo window ALLOWED), Plugins tree = baseline, `/mnt/hbuser/cicapps` gone, telnet |
| R13 (default unit, 2026-12-19) | **23/23** | the installer on the **default emulator unit** (`cic run --headless rehearse-R13 --fresh`; car flash images, qnx6 HDD, car netinit/inetd), driven only through cic / cic ctl / the forwarded ports / `CIC_TARGET=emu:<unit>`: fresh unit, EFS_RO ro at boot, car mounts, telnet, stage over FTP, dry-run (90 lines), install (G2 window 204 ms), idempotent, IOC reset, sshd, ssh, verify, guard report (1 window ALLOWED, 0 FORBIDDEN), QUIT + second session of the same unit, sshd again, ssh `uname -a` + `pidin`, uninstall over ssh, reset, Plugins = baseline, no daemons, telnet, guard report (undo ALLOWED). The Open/napp check of R3-R5 is not ported |
| R10-R12 | 6/10 (stopped by me), 19/23, 21/23 | R10: two installer bugs (6.3 items 8, 9); R11: harness (telnet option negotiation in the wait, ssh retry), guest tripwire too slow for the 240 ms window; R12: cic did not hand the console to the guard (fixed) |
| R3, R4, R5 (retired separate unit) | **24/24 each** | R5 = final code. R3 had the earlier `cicsup` (sshd-test retry, see 6.3) |
| R1, R2 | 21/24, 23/24 | harness faults, fixed, not installer faults: (1) keys after a QMP reset were ignored because the runner did not rewrite the NetworkMaster bootstrap file (`/dev/shmem` is lost on reset) -> "Open" check; (2) telnet tried 0 s after `inetd &` -> one login check |

The 24 checks (proven, emulator): provision; baseline menu; EFS_RO read-only at boot; inetd late; telnet login from the Mac;
stage upload (MKD/STOR/SITE CHMOD/LIST); `--dry-run` passes preflight, 92 DRY-RUN lines, changes nothing; install (P1 on the
running HmiMain via `/proc/PID/as`, REMOTE_HMI = 1, HDD part ~8 s, **G2 window 169-174 ms** between `mount -uw` and `mount -ur`,
backup of the whole Plugins tree verified with `cmp` first); `verify --static`; second install = no flash write; reboot; **HMI
menu with the shim loaded pixel-identical to never-installed (0 px)**; supervisor started by the boot hook after the menu, once;
ssh with the pinned host key; `verify` (runtime); Open -> supervisor starts appd+napp, app has the screen (bars 0.990); MENU back;
uninstall over ssh (kill switch, supervisor exits, G2 removal of exactly the 3 files + dir — unlinking the mapped `.so` works;
HDD tree removed); reboot; menu pixel-identical to never-installed; Plugins tree = never-installed (16 entries, names+modes); no
cicsup/sshd/entropy-pool; telnet still works.

Boot timing with the plugin installed (R3 / R4 / R5; HmiMain launch and menu = host s after the reset; the rest = guest uptime s):

| HmiMain launched | menu drawn | boot hook -> boot.sh | cicsup START | EGD ready | sshd started |
|---|---|---|---|---|---|
| 44.1 / 42.3 / 42.2 | 64.1 / 54.2 / 52.6 | 67.9 / 62.9 / 62.8 | 68.0 / 63.0 / 62.9 | 69.0 / 64.0 / 63.9 | 90.9 / 88.3 / 88.1 |

Plugin start (framework `start()`) ~= boot hook - 20 s ~= 43 s uptime (inferred from the 20 s delay; the debug build showed
start() runs at boot with no user action). sshd waits for 169.254.199.99, which the emulator configures NETDELAY = 45 s after
the HMI launch (car: en0 ~24 s after HMIReady, `docs/research/BOOT-CHAIN.md` section 5).

### 6.2 Fault injection (historical: `faults.py`, retired 2026-12-19)

`faults.py` drove the retired separate installer unit (`unit.py`, `emu-unit.sh`) through its internals (serial typing, QEMU
SIGKILL, reset counting). It was not ported to the default unit; the files are parked outside the tree
(`$TMPDIR/opencode/superseded-installer-unit/`). The results below were obtained on that retired unit.

| fault | runs | result | what was shown (proven, emulator) |
|---|---|---|---|
| `powercut` | F-powercut2, F-powercut3 | **10/10 each** | QEMU SIGKILL inside the G2 window (after the 2nd "G2: new file"): next boot HMI menu drawn; EFS_RO back read-only (mount state is not persistent); `NAP/` held only `AppShim.manifest` (the file being written was lost), the HMI skipped the incomplete plugin, no supervisor; recovery = `uninstall.sh` (removes whatever subset of our 3 files exists) + `install.sh` + reboot -> sshd. (F-powercut1 8/10: install refused a backup name that repeated across boots — the emulator's clock restarts at the same time; fixed: unique stamp) |
| `corrupt` | F-corrupt1, F-corrupt2 | **10/10 each** | `AppShim.so` on flash replaced by text: `verify.sh` reports it; reboot: HMI menu drawn (dlopen fails, plugin skipped), no supervisor; uninstall + install from telnet; reboot -> sshd |
| `nosshd` | F-nosshd2, F-nosshd3 | **9/9 each** | sshd binary moved away: HMI up, supervisor logs `missing`, retries at 2, 4, 8, 16, 32, 64 s; telnet works; binary put back over the shell, no reboot: next retry starts sshd; ssh works. (F-nosshd1: the earlier `cicsup` gave up after one failed `sshd -t` for the whole boot; changed, 6.3) |
| `suploop` | F-suploop3, F-suploop4 | **8/8 each** | `svc=` daemon exiting at once: restarted at 2, 4, 8, 16, 32, 64, 128 s; sshd unaffected. Supervisor binary replaced by a script that SEGVs itself: HMI menu drawn, exactly one launch logged this boot, nothing respawns it. (F-suploop1/2 7/8: lost `boot.log` lines (6.3) and a wrong expected count in the test; both fixed) |
| `killswitch` | F-killswitch1, F-killswitch2 | **8/8 each** | `touch DISABLE` over ssh: supervisor stops sshd + entropy helper and exits (ssh session ends, telnet stays); reboot: launcher logs `DISABLE present`, starts nothing; `rm DISABLE` over telnet, reboot -> sshd |
| `crashshim` (NULL write in `create()`) | F-crashshim2, F-crashshim3 | **8/8 each** | HmiMain SIGSEGV 0.7-1.9 s after its launch line, **no watchdog reset in 350 s, no boot loop** (it dies before its first MTP telegram, so the model's watchdog is not armed: the result of `docs/research/emulator/m4-notes/watchdog-model.md`, reproduced), black screen with the unit up; serial-console G2 undo removes the dir; reboot -> menu |
| `crashhook` (NULL write in the boot hook, i.e. after MTP registration) | F-crashhook1, F-crashhook2 | **8/8 each** | **boot loop**: HMI menu drawn, HmiMain SIGSEGV 21-23 s after launch (the 20 s hook delay), watchdog model resets at once, every 63-65 s (3 resets in 200 s, both runs); G2 undo typed on the serial console during the next loop's bring-up ran when the boot script returned (52 s after the reset, before the crash): plugin dir removed; one more reset (HmiMain had already mapped the .so), then the loop stops and the menu stays |

Loop timing, emulator (crashhook, host s): reset -> serial shell **6.7-6.9 s**; reset -> HmiMain launched **~35 s** (host-typed
bring-up); launch -> crash **21-23 s**; period **63-65 s**. On the car the window is power-on -> serial login vs power-on -> boot
hook (~plugin load + 20 s): to be measured on the car (G2 asks for it); the emulator only shows the recovery works when the
shell is reachable before the crash. Note the 20 s hook delay is what gives this window; a crash in `create()` gives none but
also does not loop (inferred for the car from the watchdog code reading, `watchdog-model.md`).

### 6.3 Changes the rehearsal forced (all in the shipped files)

1. Boot hook: a `post()` from `create()` is dropped by the framework -> post after the framework's `start()` (section 4).
2. P1: `/usr/Hmi/bin/HmiMain` is not readable at runtime (car evidence too) -> hash the running image via `/proc/PID/as`;
   the stage no longer carries the 19.6 MB binary.
3. `/tmp` did not exist in the emulator image (the car has `tmp -> /dev/shmem`): emulator fix in `emu-unit.sh`.
4. Backup/log names: unique even when the unit's clock repeats.
5. `cicsup`: failed sshd test retried with backoff; never-started services keep counting failures.
6. `boot.sh`: no log file held open (lost lines across a reset).
7. Emulator: QEMU patch 0033 (NIC, NV window, three IRL interrupt faults), root password for ftpd/login, `inetd` readiness.
8. (R10, default unit) `/tmp` is `/dev/shmem` on the car: `mkdir /tmp/cicinst-cod` fails there (ENOSYS); the coding copy is now a
   flat file `/tmp/cicinst-cod-HMI.<pid>`. The retired unit had a real `/tmp` directory and hid this (inferred to affect the car).
9. (R10) `[ "$hfree" -gt 4194304 ]`: ksh integers are 32-bit on the unit; a 4 GB free count (10 digits) overflowed and the
   preflight aborted "less than 4 MiB free". Now digit count first. The car's hbuser is larger than 2 GiB (inferred), so this
   would have aborted on the car too.

### 6.4 Not shown here (untested / for the car)

- Everything on the car: P1 via `/proc/PID/as` on the car's HmiMain, the REMOTE_HMI file name `Cod_Master/HMI`, the HDD (qnx6)
  semantics, real timings, the car's reaction to a crashing plugin (only the watchdog *model* was exercised).
- Flash wear / torn writes below the file level: the NV window is RAM-backed; a power cut loses whole unfinished files, not
  half-written flash words.
- Apps on the car: native AA on the car's own USB/video stack (the emulated unit runs it without a phone; `cic test aa --phone`
  is the emulator's phone test).
