# AA through the plugin's real display flow + iDrive input, inside cic-play (B2) (2026-12-18)

Emulator only; the car was not touched. Phone reached only through `adb forward tcp:5277 tcp:5277` + `emu/aa/hprelay.py`
(adb used: `devices`, `forward --list`). HU cert/key by path only. Screenshots of the AA picture show the user's own phone
content: kept local in `emu/run/`, not described here. Labels: **proven** (run named), **inferred**, **untested**.

## 0. Result

| Stage | Status |
|---|---|
| `cicaalive` preflight passes (tap installed as `/mnt/hbdebug/aap/cicaalive`, spawned by AAPlugin as `cicaalive live <log>`) | **proven** (A2, A3, A5-A10) |
| Native flow: CHECK_OK -> audio C4 -> connect video 8->1 -> SetSource 8 + StartVideo -> cicaalive -> geometry -> layer 26 -> release C4 -> **"Player started."**, "video layer visible" | **proven** (A2, A3, A5-A10, 8 runs; see §3) |
| HmiMain alive, video still flowing to the host window (~30 fps) | **proven** (every run) |
| AA entry: **CD/Multimedia -> pad Left -> source list "CD/DVD, Music collection, AUX front, Android Auto, Tone"** | **proven** (A6 `cic-A6-nav-l1.png`, A7, A8) |
| AA page opens on "Player started." (HmiMain TerminalUI page 210, title "Auto", black video area) when started from the AA page's Connect | **proven** (A7-A10, `cic-A7-aa-*.png`) |
| iDrive through the cic-play key path reaches the phone: rotate -> `CICAA_IN_REL -1/+1`, press -> DPAD_CENTER, pad right -> DPAD_RIGHT, BACK -> KEYCODE_BACK | **proven** (A7-A10: plugin `KEY 14/13/8/12/2`, libcicaa `V49 input kind=2 code=65536 val=-1/1`, `kind=1 code=23/22/4`) |
| AA picture reacts: rotate ccw/cw moves the focus ring on the rail, press on the focused launcher opens the app grid, rotate inside the grid moves the focus | **proven** (A9, A10: rail 1980/1981 px each way, press 169121/170817 px, grid rotate 5282 px (A10)) |
| Pad right and BACK change the AA picture | **not seen** (A7-A10: delivered to the phone, picture unchanged, also with BACK held 1 s). See §5 |

## 1. What AAPlugin's display flow needs from the CIC (AAPlugin.cpp, read)

- `preflight`: only `access(/mnt/hbdebug/aap/cicaalive)`. `live_spawn`: `spawnl(P_NOWAIT, cicaalive, "cicaalive", "live", logfile)` at
  "show layer26"; `waitpid(WNOHANG)` each tick: the child must keep running (exit 0 = stop, else "player ended with an error").
  Stop = `/dev/shmem/aap.stop` + waitpid. No IPC with the plugin beyond that; data = shm ring `/cicaa_live` (aa-video.md §1).
- Everything else is HmiMain proxies (native calls on the HMI thread). Factory -> `getServiceProxy(fb, inst)` (disassembly, F30
  build via the plugin's xlat table): `0x08b9d5b8` -> **03.00** ConnectionMaster, `0x08ce13cc` -> **D7.01** VideoConnectionMaster,
  `0x08ce3694` -> **D8.01** VideoSink, `0x08b65120` -> **24.26** AuxIn (proven). (docs/PXY-VIDEO-SERVICE.md calls 0xD7/0xD8 "class
  ids": they are the FBlock ids passed to getServiceProxy.)
- D8.01 property objects (CPxyVideoSink ctor, offset -> fkt, proven): 6c8 131, 748 132, 7c8 135, 848..9c8 301..304, a48 C01
  StartVideo, ae0 C02 StopVideo, b78 C03 / bfc C04 (source/destination rectangles), c80 **C05 CurrentVideoSource**, d04.. C06...
  D7.01: 0x060 = connect method (seen on the wire: op 6 `handle16 08 01`), 0x062 = connection table (vcm+0x7f8; entry[sink] read as
  a 32-bit source).
- Blocking points in the emulator (proven A1): with no server for these FBlocks the proxies stay inactive, `iba_idle_sink()` never
  sees a valid CurrentVideoSource -> "Timeout preparing the video". The proxies are only activated if the FBlock is in the
  NetworkMaster CentralRegistry (nm_bootstrap), then HmiMain sends Notification.Set for D8 301..304/C03/C04/C05/132/135, D7 062.

## 2. What was built

| File | What |
|---|---|
| `emulator/guest/fakes/mtp/fake-mtp.c` | new `-R FILE` answer rules (`stat`, `echo`, `res` incl. `*`, `cm`); no behaviour change without `-R` |
| `emu/aa/aa-most.txt` (new) | the rules: idle statuses for D8.01/D7.01, ResultAck echo for D7/D8 methods, Set -> Status echo, `cm 03 00` = audio ConnectionMaster model (0x053/0x054 + connection list 0xC03 in the layout of `private/captures/cic7331-*.log` 03:00) |
| `emu/aa/cicaalive-tap.c` | `cicaalive live [log]` mode: pipe 0x06200000, exits on `/dev/shmem/aap.stop` or parent change, clears reader_pid |
| `emulator/guest/boot/cic.sh`, CIC_AA=1 part (was `cic-aa.sh`) | AA staging (hbdebug in RAM, libcicaa-pipe, cert/key copy, tap as `cicaalive`, io-usb); `/dev/fs0p0` guard and qidle line kept; `AA_NOAUTO` honoured |
| `emulator/image/mkimg-aa.sh` (new) | `emu/ifs/out/cic-aa.ifs` = cic-play image + SYNTHETIC coding us-best + `REMOTE_HMI=-` + Plugins/AAP + AA staging files |
| `emulator/image/mk-cic-spec.py` | optional base spec argument (default unchanged) |
| `emulator/runner/cic-play.py` | `--aa` (cic-aa image, `emu/qemu-build-aa`, hprelay + vidsink host ends, `-R /etc/aa-most.txt`, AA FBlocks in the nm_bootstrap registry, no autoconnect unless `--aa-auto`), `--test aa` (automated), `--nav`, `--reg-extra`, QEMU-slot guard for the test |
| `emulator/runner/doom-play.py` | `Emu` passes `a.qextra` to QEMU (additive) |

No QEMU change (patch 0024's device is instantiated twice by cic-play). No plugin change (AAPlugin.so, manifest, xml unmodified).

## 3. Runs (`cd emu/run && python3 cic-play.py --test aa --aa-noplay --tag T`)

| Run | Setup | Result |
|---|---|---|
| A1 | registry + 4 FBlocks, no rules | flow stops at "read current video source" -> timeout (discovery: FBlocks/fkts above) |
| A2, A3 | + rules (methods echoed) | **"Player started."**, video flowing; keys: none reach the plugin. OTF: `Container from application 6 can not be opened from 15` (`CHmiIntegrator.cpp:1616` assertion): autoconnect started the display while the main menu (app 15) was active, so the AA page (remote app 6) could not open |
| A4 | + 24 capture FBlocks in the registry, `cm` model | flow did NOT pass (CurrentVideoSource never valid); not investigated further: the wide registry is not used |
| A5, A6 | narrow registry + `cm` | "Player started." again (2 more runs). A6: Left from the Music collection view shows the source list with **Android Auto** |
| A7 | real entry (no autoconnect): Enter, Left, rot 2, Enter (AA page), Enter (Connect) | **7/8**: Player started, AA page 210 open, KEY 13/8/2 forwarded, rotate 36523 px, press 238652 px (app grid), BACK no change |
| A8 | same as A7, tolerant diff (pixels with a channel change > 40; decoder noise gave A7's "rotate 36523 px", A7's rotate is NOT counted) | flow + page + keys pass; rotate +1 = 0 px: focus starts on the launcher at the bottom of the rail, clockwise has nothing further |
| A9, A10 | test reworked: ccw, cw, press, pad right, BACK (+ A10: rotate in the grid, BACK held 1 s) | all PASS except pad right; BACK info: 0 px |
| A11 | final test version (pad right / BACK reported as INFO) | no AA session: `hprelay` "phone connect failed: Connection refused" (adb forward present, phone listed): the phone's head unit server was not listening. Phone-side, not an emulator result; needs the user (§4) |

## 4. Using it

Phone (needs the user if the session does not start, A11): unlocked, Android Auto settings -> menu -> **Start head unit server**
(stop + start if it is already running), then on the Mac `adb forward tcp:5277 tcp:5277`.

`cd emu/aa && ./build.sh && ./mkimg-cic-aa.sh` (once; stage files from `NOBOOT=1 ./run.sh stage aa`), phone: head unit server
running + `adb forward tcp:5277 tcp:5277`, then `cd emu/run && ./cic-play.py --aa`. In the QEMU window: Enter (CD/Multimedia),
Left, rotate (Q/E or ,/.) to "Android Auto", Enter, Enter on "Connect". The AA picture appears inside the CIC window, in the
AA page's video area (SM501 host overlay, `aa-inwindow.md`; there is no second window). Q/E rotate, Enter press, arrows = DPAD, 2 = BACK,
1 = MENU leaves AA (session keeps running; Connect brings it back). `--aa-auto` = autoconnect (picture at once, but keys stay
with the HMI, §3 A2).

## 5. Open

- Pad and BACK: DPAD_RIGHT (22) and KEYCODE_BACK (4) are declared by libcicaa (input channel keycodes) and reach the phone in the
  same KeyEvent encoding as DPAD_CENTER (23, which works), but the open app grid did not change (A9, A10; BACK also held 1 s).
  Not determined whether the phone ignores them in that state or in the rotary UI generally (phone side, untested); on the
  emulator side the path is the same as on the car (plugin keymap -> cicaa_input).
- In-window video (B1): HmiMain now really shows layer 26 (alpha 255, "video layer visible") and the page has a black video area;
  the overlay/0025 work of aa-video.md §4 can key on that.
- To merge for a plain `emu/qemu-build`: patch 0024 (`hw/sh4/cic-hostpipe.c` + its meson line, already in the shared
  `emu/qemu-src`): rebuild `emu/qemu-build`, then drop the `qemu-build-aa` default in `cic-play.py --aa`. `fake-mtp` (`-R`) is
  shared and already rebuilt in `emulator/guest/fakes/mtp/build`; `emu/ifs/out/cic.ifs` is unchanged until it is rebuilt.

> **2026-12-18 update:** `emu/qemu-build-aa` was removed; patch 0024 (and 0027) are in the single `emu/qemu-build`, which all AA runners now use.
