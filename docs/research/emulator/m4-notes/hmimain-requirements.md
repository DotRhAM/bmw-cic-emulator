# M4 prep: what the car's HmiMain needs to run in the emulator (static analysis, 2026-12-18)

Labels: **proven** = read from a dump file / real output in this session; **inferred** = follows from proven facts;
**untested** = believed. Nothing here touched the car or ran the emulator. Scratch work: `$TMPDIR/opencode/m4/`
(IFS2 slice, Root/Second carves, strings). No VIN, passwords or key material are reproduced; coding/eeprom file
*names and sizes* only.

Evidence key: `runtime/` = `private/dumps/runtime-20261217/`, `sys/` = `private/captures/syspage-20261217/`, `starter.cfg` = `private/dumps/hdd-20261217/root/etc/starter.cfg`
(identical role to `analysis/boot/starter.cfg`), `IFSlist` = `analysis/boot/ifs-directory-listing.txt`, `hm.strings` = `strings -a analysis/hmimain/HmiMain.elf`.

## 1. How HmiMain is launched on the car

| item | value | label / evidence |
|---|---|---|
| binary | `/usr/Hmi/bin/HmiMain`, ELF32 EXEC, 19,604,384 B, PT_LOAD code 0x08040000 +18,061,604 B, data +1,542,780 B (filesz = memsz, no .bss), interp `/usr/lib/ldqnx.so.2`. Lives in the **second ImageFS** (fs0p2 @ 0x4c0000, listed at 0x2989000), not the boot IFS | proven (`IFSlist:389`, ELF phdrs, `hm.strings:1`) |
| mounted at runtime by | `memifs2 -q -L -C 8 -3 -o 0x00740000 /` (starter proc #34, provides itf 33 `/etc/IFS2Ready`); memifs2 holds ~70 MB data = the IFS2 copy in RAM | proven (`starter.cfg`, `sys/pidin-mem.txt`: memifs2 data 71680K) |
| starter entry | proc #17: `/usr/Hmi/bin/HmiMain -c=MTP,mtp00-out,mtp00-in -mp=11 -p1=11 -h -z=2 -p5=9`, prio 11, `BACKGROUND`, `OnTerminate=IGNORE_ALL`, `FinalAction=IGNORE`, 0 restarts, **package HMI (#14)**. Requires itf **16** `/proc/mount/dev/BMWOTFagent`, **33** `/etc/IFS2Ready`, **40** `/mnt/EFS_RO`, **39** `/mnt/HBpersistence` | proven (`starter.cfg`) |
| who triggers it | package HMI is `STOP` on disk; `CicHighEceUsaRoot` (pid 14) requests it at its `HMIApps` stage: slog `STRT_MP: PApplicationWrapper::HMIApps` -> `Package [14] POST_STARTING 'HMI'` -> `Process[17] RUN` at boot+8.3 s, same second as `Process[15] RUN BMWOTFagent` | proven (`runtime/sloginfo.txt` ~l.755-761). Parent process pid is not in any dump (**inferred**: srv-starter-QNX pid 4 forks it) |
| args as shown by pidin | `-c -mp -p1 -h -z -p5` (the `=value` parts are missing in `pidin arg`) | proven (`runtime/pidin-arg.txt:46`). **Inferred** reason: HmiMain tokenises argv in place (strtok on `=`), which NUL-terminates each arg at `=`; every other process shows its `=` args intact |
| full option set | `HmiMain [-p=prio] [-s=speechdelay] [-c=Connection] [-r=HmiRole] [-ro=ro path] [-rw=rw path] [-sp=stats path] [-mp=prio] [-z=zone] [-cp=path] [-h=0/1] [-os=OTF queue]` (+ `-p1..-p6i`, `-iba*`, `-ftpb` seen as tokens); defaults visible in strings: ro `/usr/Hmi/data/ro`, rw `/usr/Hmi/data/rw`, vehicle path `/mnt/hbdata/hmi/res`, coding `/dev/eeprom/Coding/Cod_Master` | proven strings (`hm.strings:133324,132914-132918,133312-133343`); meaning of `-z`,`-p1`,`-p5`,`-h`: untested (`-h` -> "HeartBeat surveillance enabled", `OPT_HEARTBEAT`) |
| env | `PATH=/proc/boot:/bin:/sbin:/usr/sbin:/usr/bin:/usr/Hmi/bin:/mnt/EFS_RO/bin:...`, `LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib:/usr/Hmi/otf:/mnt/EFS_RO/Hmi/lib:/mnt/EFS_RO/lib/dll:/mnt/EFS_RO/usr/lib`, `SYSNAME=nto`, `TERM=vt100`, `MALLOC_MMAP_NOZERO=1`. No RPATH anywhere: `/usr/Hmi/otf` on LD_LIBRARY_PATH is mandatory (LEDGER B31 note: first car attempt died with `libBMWOTFapi.so.2` not found) | proven (`runtime/pidin-env.txt:46`, `proc-boot-.script`) |
| stdio | fd 0/1/2 = `/dev/ser1` (devc-sersci), plus `/dev/slog` write | proven (`runtime/fds/28716.txt`) |
| banner on start | `CIC_L6_1107_Release B1107-501-1123S Build 46 - Rev:76617 ...` | proven (`hm.strings:171963`, LEDGER B31) |
| time to first display | start 21:44:56/57 -> `lmgrShowDisplayables ... enable cid 256` 21:45:09 (~12 s at 594 MHz) | proven (`sloginfo.txt:769-771, 908-911`) |

### Dependency order (starter.cfg gates, with live slog times)
Only what HmiMain's gate needs, in dependency order (itf = starter interface number):

1. boot IFS: procnto-instr, `devc-sersci`, `slogger -s128`, `srv-starter-QNX -c /etc/starter.cfg -vvv -g -u` (proven `proc-boot-.script`).
2. `devf-generic` -> itf 39 `/mnt/HBpersistence` (rw flash fs); `/mnt/EFS_RO` (itf 40) is there from boot (symlink in IFS).
3. `memifs2` (needs 39,40,41) -> itf 33 `/etc/IFS2Ready`: this is what makes `/usr/Hmi/bin/HmiMain` and the HMI libs appear.
4. `multicored` (needs 33) -> itf 15 `/hbsystem`; `BMWOTFagent /usr/Hmi/otf/socket.cfg` (needs 15, 33) -> itf 16 `/dev/BMWOTFagent`.
5. `HmiMain` (needs 16, 33, 40, 39).
Not in the gate but running before it on the car and used by it: `io-display` (itf 2) -> `layermanager -c /etc/layermanager.cfg` (itf 14, needs 2) -> `io-net` (itf 34), and `CicHighEceUsaRoot` (pid 14) which spawns `CicHighEceUsaSecond` (pid 29; inferred from Root strings `spawning child process %s`/`SecondHeartbeatThread`, Second is not in starter.cfg). Root+Second were already running ("MtpHmi::Channel available" at boot+4.7 s, `runtime/sloginfo.txt`), HmiMain starts 3.6 s later.

## 2. What HmiMain touches at startup

### 2a. Libraries (DT_NEEDED, full transitive closure) — proven (own ELF parser, `$TMPDIR/opencode/needed.py`; matches `pidin mem` in `sys/pidin-mem-hmimain.txt`)
HmiMain NEEDED (10): libBMWOTFapi.so.2, libproject_qnxapp_collect_srvlayermanager_client.so, libCoreFramework.A.so, libAppFramework.A.so, libhmibidi.so, libsocket.so.2, libm.so.2, libgf.so.1, libecpp-ne.so.4, libc.so.2.

| lib | needs | where in our dumps | in emu IFS now? |
|---|---|---|---|
| libc.so.2 | - | boot IFS (`/proc/boot/libc.so.2`) | yes |
| libm.so.2 | libc | boot IFS `lib/libm.so.2` 132,543 B (also `private/dumps/hdd-20261217/root/lib/`) | no |
| libsocket.so.2 | libc | boot IFS `lib/libsocket.so.2` 139,264 B | no |
| libecpp-ne.so.4 | libc | boot IFS `lib/libecpp-ne.so.4` 114,688 B (`firmware/local/f13-us/carfs/ifs/`) | yes |
| libgf.so.1, libffb.so.2 | libc | boot IFS `usr/lib/` (`firmware/local/f13-us/carfs/ifs/`) | yes |
| libBMWOTFapi.so.2 | libecpp-ne, libc | IFS2 `usr/Hmi/otf/libBMWOTFapi.so.2` 28,672 B; `private/dumps/hdd-20261217/usr/Hmi/otf/` | no |
| libproject_qnxapp_collect_srvlayermanager_client.so | libgf, libc | IFS2 `usr/lib/` 24,576 B; `private/dumps/hdd-20261217/usr/lib/` | no |
| libCoreFramework.A.so | libc, libm, libsocket, libecpp-ne | IFS2 `lib/dll/` 122,880 B; `private/dumps/hdd-20261217/root/lib/dll/` | no |
| libAppFramework.A.so | libCoreFramework, libc, libm, libecpp-ne | IFS2 `lib/dll/` 69,632 B | no |
| libhmibidi.so | libecpp-ne, libc | IFS2 `lib/dll/` 77,824 B | no |

Runtime-loaded: `devg-carmine.so` (loaded **into HmiMain** by libgf from the io-display driver name; on the car it is mapped at 0x782d6000, 168K, next to libffb; `sys/pidin-mem-hmimain.txt`) -> in the emulator it is our `devg-qsm501.so` (must be on LD_LIBRARY_PATH, `/lib/dll` or `/proc/boot`) (proven for the car; inferred for ours, m3gf proved the same in-process load path for a small client). libCoreFramework imports `dlopen/dlsym`; the plugin directory is `<ro>/Plugins/*` (`PIM/libPIM.so` exists in `private/dumps/hdd-20261217/EFS_RO/Hmi/data/ro/Plugins/`; strings "No Plugins directory available" suggest absence is tolerated - inferred). libPIM.so was **not** mapped in the live process, so nothing in Plugins is needed at startup (proven by the live map).

### 2b. Files and directories (live fds: `runtime/fds/28716.txt`; sizes from `private/dumps/hdd-20261217`)
- ro data `/usr/Hmi/data/ro` -> symlink `/mnt/EFS_RO/Hmi/data/ro` (boot IFS link). 22,336,580 B total in `EFS_RO/Hmi/data/ro`: `ResDB.bitmap` 15,773,619; `ResDB.text` 2,658,383; `ResDB.text.ccm`/`.ccm-l6` ~1.2 MB each; `ResDB.speechtxt` 609,285; `ResDB.model/.menu/.speechmenu/.picodes/.colors`; `Frutiger.ttf`; `registry.ffs`; `HmiGen_*.xml` (referenced as `%s/HmiGen_*.xml`); `stations_*.txt`; `license.txt`; `Plugins/`. Live fds 3,4,5,11,12,14,16,17,18,25,26 are EFS_RO files read to near-EOF (fd 5 offset 15,723,904 ~ ResDB.bitmap). proven (fds) / inferred (which fd is which file, by size).
- rw data `/usr/Hmi/data/rw` -> symlink `/mnt/HBpersistence/Hmi/data/rw`. Car content (`private/dumps/hdd-20261217/hbpersistence-hmi-rw/rw`): `ResDB.vehicle-f13-76617` (1,927,481 B; fd 19 on the live process is exactly this size), `reg_hu.efs.ffs{,.0,.1}`, `statistics_{1,2}.dat`, `RHMI-Cache/`. **It is written by HmiMain**, so the emulator needs a writable store (`/dev/shmem`; `-rw=` option) - proven need (files are rw on the car), the IFS is read-only.
- vehicle DB source `/mnt/hbdata/hmi/res/ResDB.vehicle-argb8888-<variant>` (36 variants, 45 MB total; **f13 = 1,927,481 B**, byte-identical size to the rw copy). Strings `ResDB.vehicle`, `%s/%s-%s-%d`, `Missing file: %s`, `Wrong vehicle file version!`, `HmiMain_CVehicleDataFileCopyRunnable_checkVehicleDB` -> HmiMain copies/validates the variant file into rw as `ResDB.vehicle-f13-<rev>`. Variant is chosen from coding (see below); there is no `unbekannt` file, so a wrong variant means a missing-file error (inferred).
- coding/eeprom (opened on demand, not held open): `/dev/eeprom/Coding/Cod_Master` (dir with APIX 100 B, Audio_System 120, CAF_ID 8, ExBox 120, HMI 120, System_Adjustment 100, Telefon_Telematik_Online 80, resv_Cod_Master; `sys/dev-ls.txt`) and `/dev/eeprom/Phone`. Served by `vdev-eeprom` -> `vdev-tunnelipc` -> ch6. `-cp=path` is the coding-path option (`OPT_CODPATH`). Contents/format not analysed here (coding data; do not copy into docs).
- other string paths: `/mnt/hbnavi/JA/NaviContents/VR/ra/stations.udp` (navi; optional), `/iba/swe1/`, `/iba/iba_swe1.bigfile` (IBA; optional), `/dev/random,/dev/urandom` (OpenSSL in HmiMain), `/hmimain_bin.cfg` (not on the car's ro dir; optional).

### 2c. Resource-manager paths / servers (live: `runtime/fds/28716.txt`, `pidin-threads.txt`)
| what | evidence | detail |
|---|---|---|
| `/dev/slog` (pid 3) | fd 8 `-w` | proven |
| `/dev/io-display/10cf,202b,0` (pid 17) | fds 7 and 10 | libgf `gf_dev_attach`; HmiMain has **no** "10cf" string, so it asks by index and works with any vid/did (inferred). Mapped `/dev/mem` regions: 12K@0x38100000, 127M@0x38103000, 6144K@0x40003000, 4K, 20K, 127M@0x40609000... = the Carmine register/VRAM windows mapped by the in-process driver (proven map list; meaning inferred) |
| `/dev/layermanager` (pid 18) | fd 9 `rw` | imports `lmgrHMIConnect/Register/Unregister/ShowDisplayables/LockDisplay/UnlockDisplay/GetVfb/UpdateVfb/SetOpacity/SetSource+DestinationViewport/ComponentConnect`. Slog: `HmiMain: ... cid 256 (w=1280/h=480) registered successfully` then `enable cid 256 on display 0` (proven) |
| `/dev/BMWOTFagent` (pid 12327) | fd 6 `rw`; thread 2 REPLY-blocked on pid 12327 | `OTF_agentCommOpen` (disassembled in libBMWOTFapi.so.2 @0x309c): `open(path, O_RDWR)`; on -1 returns -2; else `devctl(fd, 0x80040300, process-name, strlen+1)`, 0 => ok. proven (code). Caller tolerance of -2: untested |
| TCP via io-net (pid 26) | fds 13,20,22 LISTEN `*:5001`, `127.0.0.1:4004`, `*:7331`; threads 20,25,30 REPLY-blocked on pid 26 | the A4A servers (`COSSocket::openServer` callers: `CA4AProxy::StartProxy`, `CA4ARemoteCaptureServer::run`; `docs/HMIMAIN-CLIENT-IDIOM.md` §2). Needs a TCP/IP stack but only loopback in practice (inferred) |
| **mtp00-out / mtp00-in** (pid 29 = `CicHighEceUsaSecond`) | fds `1s`,`2s` = side-channel connections to pid 29 (name_open); thread 8 SEND-blocked on pid 29; `/dev/name/local/{mtp00,mtp03}-{in,out}` exist | `CGMTPQNXChannelClient::connect` @0x8d0c07c: two `name_open(name,0)`; on -1 it `OTF_trace`s `strerror(errno)` and returns 0, caller is `CSvcPlatformHB::onRegistryChangedTimer` (a timer handler) -> a failure is retried/tolerated at this call site (inferred). Server side: `CicHighEceUsaSecond` contains `CGMTPQNXChannel.cpp` / `"MTP channel for port %d created"` and imports `name_attach`; Root has no `name_attach` (proven strings). **This is HmiMain's only data path to the rest of the car**: all component/FBlock traffic (`CMOSTHmiCommAdapter`), key input (MtpTaste), navi (MtpJNav) is MTP; HmiMain holds no `/dev/ipc/*`, `/dev/mlb*`, `/dev/dspipc`, `/dev/mme*` fd (proven by the fds list) |
| connections to procnto | `0s -> 1` | name service |
`pidin channels` is empty in our dump (`invalid shorthand`), so the channel list above is from `fds`/`threads`.

## 3. Classification of each dependency
| dependency | class | minimal handling for HmiMain |
|---|---|---|
| procnto/libc/slogger/devc-sersci | (a) | already in M1-M3 |
| io-display + libgf + libffb | (a) car binaries, (b) hardware driver | done in M3a (our devg-qsm501, 1 layer). Gaps for HmiMain (untested): in-process `attach_external` is a stub; HmiMain uses `gf_surface_attach_by_sid`, `gf_surface_attach`, `gf_surface_reattach`, `gf_draw_blit2/blitscaled/poly_fill`, `gf_context_set_alpha` (imports) and lmgrGetVfb/UpdateVfb: cross-process surface sharing was never exercised in M3 |
| layermanager (car binary) | (a)+(b) | being tried by another agent (1 layer vs the car's 8, `graphicChip=CARMINE`). B31: the first client registered; HmiMain needs `lmgrRegisterDisplayable` rc 0 |
| libBMWOTFapi + `/dev/BMWOTFagent` | (c) probably / (b) cheap fake | run without; if it matters, a ~30-line resmgr that accepts `open` and devctl `0x80040300` (and blocks reads) satisfies `OTF_agentCommOpen`. The car's BMWOTFagent itself needs multicored + `127.0.0.1:1000` (socket.cfg) + MCD driver: not worth running |
| io-net + npm-tcpip-v4.so | (a) | car `io-net -v -ptcpip-v4 forward` (IFS2 `sbin/io-net` 0x54e000, `lib/dll/npm-tcpip-v4.so`), loopback only, `ifconfig lo0 127.0.0.1`. Probably (c) for a first run: A4A thread start failure is logged as "Error A4AProcUnit thread not started" (string exists; fatality unknown) |
| `CicHighEceUsaSecond` (mtp00/mtp03 server) | (b) **must be faked, cannot run** | 34 MB binary, 24 NEEDED libs incl. libdspipc, usbdi, mme, qdb, sqlite, GLES; talks to /dev/ipc/ioc/ch*, mlb, sysregs, eeprom, dspipc; 31 MB code + 294 MB data on the car. Minimal fake: `name_attach` `mtp00-in` and `mtp00-out` (and later `mtp03-*`), MsgReceive loop answering. The MTP framing (`GMTPTypes::MST_HEARTBEAT_REQ`, `HB_MTP_MAX_MSG_LEN`, `CGMTPMOSTDispatchDatabase`, `docs/BLUETOOTH-COMBUS-ARCHITECTURE.md` §7.1) is **unknown on the wire**; a null server (accept names, reply EOK/empty) is the first experiment, to see what HmiMain sends and how it fails. HmiMain keeps running without data on the connect-failure path (inferred), but the UI will have no vehicle state, no input and no MOST |
| `CicHighEceUsaRoot` | (b) not needed by HmiMain directly | Root->Second->HmiMain is the only chain; HmiMain has no connection to pid 14. Root also owns the splash/`cid 28` displayable (layermanager sees it); skip |
| vdev-eeprom coding files | (b) static files | read-only regular files at `/dev/eeprom/Coding/Cod_Master/*` (IFS entries under `/dev` are served by the image fs if no resmgr owns the prefix: untested) with the F13 coding so the variant resolves to `f13`; or `-cp=` to a dir of our own. Source of contents: the car's coding mirror on `fs0p1`/`/mnt/equalizing` (read only) - format untested |
| starter / `/dev/starter/*` | (c) | HmiMain's starter gating is bypassed by launching by hand from the boot script; no devctl on starter seen in HmiMain imports |
| multicored `/hbsystem`, memifs2, devf-generic, pci, sysregs, ipc, mlb, dspipc, hddmgr, mme, qdb, etc. | (c) | no HmiMain fd and no import path to them; only reached through Second |
| `/mnt/HBpersistence`, `/mnt/hbdata/hmi/res` | (a) as RAM files | place `ResDB.vehicle-argb8888-f13` (1.9 MB) at `/mnt/hbdata/hmi/res/` in the IFS; rw dir on `/dev/shmem` |

## 4. Memory
Numbers from `sys/pidin-mem.txt`, `sys/pidin-mem-hmimain.txt`, `sys/showmem.txt` (proven):
- Car RAM 428 MB (`showmem -S`: total used 566 MB incl. shared, private 427 MB). Banks per the task: 44 MB @0x08000000, 128 MB @0x40000000, 256 MB @0x50000000.
- HmiMain: **code 17,408K (XIP from the IFS image, no extra RAM when the IFS is uncompressed), data 40,960K** (30 threads, stacks 4-132K each; data = heap: it reads ResDB.* ~20 MB into malloc), plus lib code/data: libc 400K/12K, libCoreFramework 108K/16K, libAppFramework 64K/4K, hmibidi 68K/8K, libsocket 128K/28K, libm 128K/4K, libgf 96K/8K, ecpp 104K/24K, devg-carmine 168K/8K, libffb 72K/4K, OTFapi 24K/4K, lmgr client 20K/4K. The `/dev/mem` maps (127 MB x2, 6 MB x2) are device apertures, not RAM.
- Others on the car: layermanager 208K/2,600K, io-display 40K/176K, io-net 72K/1,576K, BMWOTFagent 24K/76K, slogger 12K/232K; **Second 31,744K code / 301,056K data** (the whale), Root 4,508K/3,640K, memifs2 71,680K (IFS2 copy), io-fs 69,632K (tmpfs cache).
- Minimal emulator set: procnto+boot IFS content ~2.4 MB now; **IFS additions**: HmiMain 19.6 MB + libs 0.65 MB + ro data 22.3 MB (could drop `Plugins`, `stations_*`, one of `ResDB.text.ccm*`, `license.txt`: ~19 MB if only essentials) + vehicle f13 1.9 MB = **~45 MB IFS (~42 MB lean)**, held in RAM. Runtime: HmiMain data ~41 MB, layermanager ~3 MB, io-display/io-net/fakes/slogger ~3 MB, kernel+page tables ~4-6 MB. **Estimate 95-105 MB of 128 MB**: should fit **only** if HmiMain's data stays ~40 MB (inferred; untested; also if the IFS copies of ResDB are mmap'd it is cheaper, if read twice it is already counted). No room for Second or any DSP/MME stack.
- 29-bit consequence (inferred): our SH7785 model has no PMB/32-bit mode, so physical memory is limited to the 0x00000000-0x1fffffff window; RAM is one 128 MB bank at 0x08000000-0x0fffffff, the next 128 MB is SM501 (0x10000000 VRAM, 0x13e00000 regs). The car's banks at 0x40000000/0x50000000 cannot be reproduced. If the margin is insufficient: (1) trim the IFS first; (2) move the SM501 window and extend RAM contiguously, or add a second bank at 0x14000000+ (needs a QEMU patch, and a second `add_ram` in our startup; r2d CF/IDE sits at 0x14000000 region: not checked). Both untested. The VA mapping of HmiMain (code at 0x08040000, libs 0x7820xxxx) is virtual and unaffected.

## 5. Proposed minimal boot set for the first attempt
Add to a copy of `ifs/m3b.json` (1-layer layermanager config as used by the other agent), in order, from the boot script / a `ksh /etc/m4.sh`:
1. `procnto-instr`, `devc-sersci ...` (as m3), `slogger -s128`, wait `/dev/slog`.
2. `io-display -c /etc/system/config/display.conf -dvid=0x126f,did=0x0501` (our driver; `waitfor /dev/io-display`).
3. `layermanager -c /etc/layermanager.cfg` (copy of the car cfg in `firmware/local/f13-us/carfs/layermanager.cfg.car`; `waitfor /dev/layermanager`).
4. (optional) `io-net -v -ptcpip-v4 forward` + `ifconfig lo0 127.0.0.1` (needs `npm-tcpip-v4.so`, `ifconfig` from IFS2).
5. **new** `fake-mtp`: `name_attach` `mtp00-in`, `mtp00-out` (and `mtp03-in/out`), logging every message (hexdump) and replying EOK.
6. (optional) fake `/dev/BMWOTFagent` as above.
7. `mkdir /dev/shmem/hmi-rw; cp` seed files; `HmiMain` launch (env: car PATH/LD_LIBRARY_PATH incl. `/usr/Hmi/otf`, `MALLOC_MMAP_NOZERO=1`; cwd any):
   `/usr/Hmi/bin/HmiMain -c=MTP,mtp00-out,mtp00-in -ro=/usr/Hmi/data/ro -rw=/dev/shmem/hmi-rw -mp=11 -p1=11 -z=2 -p5=9`
   (drop `-h` the heartbeat for now; `-ro/-rw` are the same flags used in LEDGER B31). Run stdout on `/dev/ser1`.
IFS content to add: HmiMain, the 7 libs of §2a, `usr/Hmi/data/ro` files (as `/mnt/EFS_RO/Hmi/data/ro`; `/usr/Hmi/data/ro` link already exists in the car's boot IFS), `/mnt/hbdata/hmi/res/ResDB.vehicle-argb8888-f13`, `/dev/eeprom/Coding/Cod_Master/*` (read-only copy, local only, never committed), `usr/Hmi/otf/libBMWOTFapi.so.2` plus `usr/lib/ldqnx.so.2` link (present).

### Expected first failures (ranked guess; none observed)
1. Loader/IFS: mkifs.py has never packed a 19.6 MB executable or ~45 MB of data; `ld` resolves `libBMWOTFapi.so.2` only via `/usr/Hmi/otf` on LD_LIBRARY_PATH.
2. Resource load: missing file (`Missing file: ...ResDB.vehicle-argb8888-<variant>` / signature file) if the variant cannot be derived from the (fake) coding, or `-rw` not writable.
3. Display: `lmgrHMIConnect/lmgrRegisterDisplayable` rc 3 (as B31) if the layermanager under our 1-layer driver does not accept the HMI's cid 256 (1280x480) request; or `gf_dev_attach`/`gf_surface_attach_by_sid` fails in our driver (`attach_external` stub; no cross-process surface sharing tested).
4. If it gets past those: it sits at `name_open("mtp00-*")` retries, then (with a null fake) an unknown-MTP-message path (`***** Unknown MTP Message *****`, `MTP:Channel connect succeeded` are the strings) or the assert `false && "No CommAdapter provided."` in `CMOSTHmiCommAdapter`. A blank/idle UI is the realistic "success" for M4a; a populated UI needs the MTP protocol (reverse the `CGMTP*`/`CSvcPlatformHB::CSvcMTPHandler` code, or capture it on the car as a read-only task for the user to run).

## Open points / untested list
- Whether the HMI tolerates absent OTF agent, absent io-net, and a silent mtp00 server (all inferred only).
- Heap really resident vs virtual (pidin `data` = mapped size).
- `/dev/eeprom/...` as IFS files under `/dev`.
- Interpretation of `-z`, `-p1`, `-p5`, `-h` (priority/zone/heartbeat) and `-c` alternatives (only `MTP,out,in` seen).
- Corrections to docs (append, per CLAUDE §8): `docs/BLUETOOTH-COMBUS-ARCHITECTURE.md` §5 item 3 says `libsocket.so.2` is missing from the dump; it is in the boot IFS (`IFSlist:241`) and in `private/dumps/hdd-20261217/root/lib/`.
