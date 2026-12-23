# Native Android Auto for the CIC: design + emulator prototype (2026-12-19)

Static analysis of the car's dumps + emulator runs. **The car was not touched.** Labels: **proven** (a dump file / disassembly
named here, or an emulator run named here), **inferred**, **untested**. "Emulator" = the car's unmodified `HmiMain`,
`layermanager` and client libraries in QEMU with fake MOST / coding; nothing here is a car result. Third-party repos are reference
code (untrusted for car behaviour): `third_party/bmw-cic-androidauto` (PolyForm Noncommercial 1.0.0), `third_party/bmw-cic-mmi` (GPL-3.0 parts;
not used).

AA never existed on the CIC from the factory. This is the foundation for it on the car's stock paths: one native process does all
of AA; HmiMain only hosts a small, frozen handoff shim that turns HmiMain's own focus into "AA owns screen + iDrive".

## 0. Verdict

- **Architecture A (shim + native process) carries AA** in the emulator: picture in the CIC window, iDrive to the phone, MENU / BACK
  handoff, daemon crash restored, HmiMain untouched (section 9, runs NA*).
- **The stock `CTerminalUIService` does not provide the AA video route** (section 4, proven static): it is a public-API-driven
  arbiter for a *MOST HighSync* video stream of an external device (A4A / Combox), not for the internal DM642 (DVD) source. On the
  car a separate, minimal **route module** (section 4.3) is needed. Since 2026-12-22 the emulator needs it too (section 5).
- Prerequisites given by the user: coding `REMOTE_HMI` = aktiv (or restricted) is set by the user with their coding app (user action,
  outside G2) — a prerequisite, not a risk. G2 prerequisites P1–P3 stay as in CLAUDE.md.

## 1. Process model

Since 2026-12-19 (phase 5b) native AA is the first app of the platform (`car/platform/README.md`): the shim and the supervisor are
the platform's, shared by every app; naa contributes only its processes, files and manifest.

```
  HmiMain (car binary)                          cicsup (platform supervisor)     naad (native AA daemon, prio 10)
  └─ Plugins/APP/CicApps.so  (boot hook spawns ─►  started once per boot;       ├─ libcicaa.so (dlopen): transport, TLS, AA channels
     the supervisor; Open = a counter)               on Open: spawn naad,         ├─ child cicaalive: /cicaa_live ring -> video DSP  
     focus word, key ring  ◄──── /cicapps shm (slot of naa) ───────────────────► ├─ input: slot key ring -> cicaa_input
                                                     heartbeat; on death:         └─ screen mode, projection state
                                                     on_death hooks + HMI screen
```

| Piece | Where it runs | Does |
|---|---|---|
| `CicApps.so` (`car/platform/shim.cpp`) | inside HmiMain, HMI thread | the platform's one entry "Apps": with naa the only app, its page ("Open Android Auto", status, settings); Open -> `n_opens++` in naa's slot + terminalUI page 210; focus field 4 -> slot; keys -> the slot's ring; leave on BACK held >= 1 s / app dead / `WANT_LEAVE` |
| `cicsup` (`car/platform/cicsup.c`) | own process | declares naa from `apps/naa/app.conf`, starts `naad` on Open, kills it if the heartbeat stops `hang_ms` (3 s), after a non-clean death runs `naaroute restore` and `naad --restore` (`on_death=`) and shows the HMI's displayable again |
| `naad` (`car/apps/aa/naad.c`) | own process, prio 10 (< HmiMain 11) | session (libcicaa), DSP image, cicaalive, place of the picture, input, Full-screen displayable, projection, settings (`appset.h`), status text |
| `libcicaa.so` | in naad | USB transport, AOA, TLS 1.2 (mbedTLS), service discovery, video / input / sensor channels, ring producer (built here with `AAP_DIR=/mnt/hbuser/cicapps/apps/aa`, `car/apps/aa/build.sh`) |

Files on the unit: `/mnt/hbuser/cicapps/apps/aa/` = `app.conf`, `naa.conf`, `naad`, `cicaalive`, `dspload`, `naaroute`, `libcicaa.so`, `hu.crt`,
`hu.key`, the files naad generates from naa.conf, `logs/` while logging is on. Install: `cic car install aa`.

Sections 2-9 below are the design record of the stand-alone prototype (`NaaShim` + `naasup` in `Plugins/NAA`, `/mnt/hbuser/naa`);
the behaviour they prove carried over to the platform, the names and paths are the ones above.

Why this split: the repo's `AAPlugin` `dlopen`s libcicaa **into HmiMain** and runs its threads (USB, TLS, video ring, poll) there,
plus fixed-address calls into HmiMain for the route. Here HmiMain runs ~170 lines of event glue; every heavy or failure-prone part
(USB, TLS, parsing phone data, DSP feeding) is in a process the supervisor can kill without HmiMain noticing.

## 2. Shim (what lives in HmiMain)

From the proven app shim (`docs/research/emulator/app-notes/native-app-architecture.md`, H2 16/16). Kept: 3-character directory (`Plugins/NAA`; longer
names were never scanned, X1), focus = field 4 of the page-210 focus event, leave on a release edge only, MENU = clean exit.
Changes for AA:
- **BACK goes to the phone** (naad claims it with `app_want` bit 0): a short BACK becomes press+release to the phone (`KEYCODE_BACK`);
  **BACK held ≥ 1 s leaves** to the HMI. MENU and the other hard keys leave as before (HmiMain handles them; the page loses focus).
- **Projection:** when the phone goes native (AA "exit"), naad sets `app_want` bit 1 and the shim leaves at the next key; the next
  Open asks the phone to project again (`cicaa_project`).
- **No experiment knob; the RAM log only in emulator builds** (`-DNAA_RAMLOG`). `NaaShim-car.so` is built without it and with the
  car paths `/mnt/hbuser/naa/{naasup,naad}` (built for review only, installed nowhere).
- Imports: the same 10 `bmw::` symbols as the app shim (checked against the car's `libAppFramework.A.so` / `libCoreFramework.A.so`)
  + libc (`spawn`, `shm_open`, `mmap`, `kill`, `clock_gettime`, ...).
- Boot-time work: `create()` = PluginApp ctor + 3 handler registrations. No file, no shm, no thread, no spawn until the user presses
  Open. The shm is created lazily on the first event.

## 3. Daemon (naad)

- **Session:** starts when the AA page has the focus and libcicaa is idle; a session that ends is restarted while the page has the
  focus, with back-off (3 s after a session with video, doubling to 30 s for a phone that never answers).
- **Video** (since 2026-12-22 the same in the emulator and in the car, section 5): upstream's `cicaalive`, unmodified, runs as a child of
  naad while the page has the focus. It reads libcicaa's LIVE1 ring and feeds the DM642 through the car's `libdspipc.so`. On focus
  loss naad stops it (the DSP is free for the HMI), at the next focus it starts again and asks for a fresh IDR.
  After a decode error reported by the DSP `cicaalive` asks for a new IDR (upstream 99f1f86, built by `build.sh` next to the pinned
  libcicaa).
- **Input** (AAPlugin's default keymap, changeable with `keymap` in naa.conf, section 3a): rotary cw/ccw -> `CICAA_IN_REL` ±steps; push -> `DPAD_CENTER` 23; pad N/S/W/E -> 19/20/21/22;
  BACK -> 4. Keys are drained only while the page has the focus (without it they are the HMI's), and not while the camera has the capture (5.1).
- **Audio:** none on the CIC. libcicaa's default mode is "BT audio" (phone audio over the phone's own Bluetooth link to the car).
  The CIC audio route (03.00 ConnectionMaster, DSP AAC) is a later step and needs the route module (4.3). `audio = usb` in naa.conf
  is accepted, logged as not available, and falls back to Bluetooth (section 3a).
- **Screen modes:** `screen` in naa.conf (section 3a; `normal` default). Normal: picture at x 256..1215 under the HMI layer, whose
  terminalUI page area is transparent (CIC left column stays); Native: 720x480 1:1 at x 377 (CIC left column stays). Every mode that
  covers the left column (centred, left, right, stretched, full) shows the video displayable (cid 28) alone, the others show it under the
  HMI's; re-shown every 500 ms for the first 3 s of the picture only (section 5.1); on focus loss / death cid 256 is shown again. Full and Native: naad writes `full_video.txt` (phone UI area).
- **Priority:** `setprio(0, 10)`: below HmiMain's 11, so the HMI thread always wins (spawned children otherwise inherit 11r).

## 4. The video route

### 4.1 Static result: the stock TUI service (proven from the car's HmiMain, `firmware/local/f13-us/carfs/hmi/HmiMain`; scratch disassembly
`$TMPDIR/opencode/naa/{svc,state,tuiapp}.dis.c`)

- `CTerminalUIState` (the generic terminalUI page, vtable `0x9246530`) **is** an `ITerminalUIServiceUser` (secondary vtable at
  offset −0xa8, slots 71–91). Its `setProperty` (`0x8f40928`, jump table `0x8f40980`) is driven by
  `bmw::PluginApp::setProperty(component, property, Parcel)` / `setPropertyWithMap` on the page's component id:
  11 VIDEOVIEWPORT, 12 SCREENVIEWPORT, 13 FULLSCREEN, 14 AUDIOMODE, 15 VIDEOMODE, 44–47 picture settings, 48 STATUSBAR,
  49 VIDEOMODEVISIBLE, 50 SET_TUIMODE (instance id), 51 GET_VALUES, 52 SET_TUIUSER (proven: case strings `[TUI] TERMINALUI_*`).
- The stock `TerminalUIApp` uses exactly this public API on its page 3: `setPropertyWithMap(3, 50 / 52 / 11 / 12 / 44–47)`,
  `setProperty(3, 15 / 49 / 14 / 13 / 48 / 51)` (call sites `0x8e2e3f6`…`0x8e3180a`, proven). So a plugin *can* drive the TUI
  service without fixed addresses.
- But what the service builds is not ours: `requestVideoChannel` (`0x89dd2d0`) asks the video service (vtable slot 2) for a
  connection with the **sender handle at service+64**, which comes from the **HighSync connection table** (`onHighSyncConnectionTableExt`
  `0x89deb24`) of an external A4A device (instance ids 0x0C / 0x0D, `CTerminalUIAuxiliaryInputHelperMOST` = AuxIn FBlock), followed
  by "video grabbing" (capture of that MOST stream) and only then "showing video layer". The DM642 (source 8 = DVD) is not in it.
  **Inferred:** VIDEOMODE on our page with no A4A device ends in "video channel … not available". Untested in the emulator (no
  HighSync model).
- Emulator evidence (proven, app runs X2/X3/H2 OTF logs): opening a plugin terminalUI page produces only `[TUI] Sending Focus
  event.` — no `Registering new TUIUser`, no `requesting video channel`. The page alone triggers no route.

### 4.2 What the car needs for a DSP picture (from the repo's working flow, `aa-route.md`; repo claim + emulator replay)

1. audio ConnectionMaster 03.00 / VideoConnectionMaster D7.01: connect video **source 8 -> sink 1**;
2. VideoSink D8.01: SetSource 8 (C05), StartVideo (C01), source/destination rectangles (C03/C04);
3. layer 26 (video, cid 28) visible; HMI layer alpha in the video area;
4. deinterlace request (4.4);
5. then the DSP feed (section 5).
Steps 1–2 are MOST methods sent through HmiMain's proxies; a separate process has no MOST seat (Root's channel, inherited fd only,
LEDGER B28). Step 3 works from outside (`lmgrShowDisplayables` cid 28, proven-HW).

### 4.3 Route module -> built: `route-module.md` (2026-12-19)

**Superseded design below, replaced in place:** the route module is not in the shim and calls no HmiMain proxy. It is the separate
binary `naaroute`, run by naad / naasup, that sends Root's own devctls to `/dev/videoctrl` (DSP642 source on the capture, PAL input,
crop, WEAVE, capture on, update), checks the dev-videoctrl build first and restores the HMI's state. Steps 1-2 of 4.2 (MOST
connection bookkeeping in Root) are deliberately not done; see `route-module.md` section 1.4 for what that leaves open.

Original design (kept for the record, not built):

A separately reviewed, separately versioned part of the shim (still the one `Plugins/NAA` install), compiled in but **inert until the
daemon asks** (shm word `route_req`), executed on the HMI thread inside the shim's existing handlers (no thread of its own):
- It calls HmiMain's own proxies for steps 1–2 and 4 the way the repo does — fixed addresses per HmiMain build — **guarded by a
  signature check** of the HmiMain image (compare bytes at the call targets; any mismatch = route disabled, AA runs without picture,
  never a call into unknown code). The HmiMain build on this car must first be proven equal to the analysed image (prerequisite P1).
- Reviewed alternative to fixed addresses, to evaluate before writing it: the proxies are reached through the factory
  (`getServiceProxy(fb, inst)` with the FBlock ids 03.00 / D7.01 / D8.01, `aa-route.md` §1) — if the factory is reachable from a
  plugin by exported symbols, the module needs no fixed address at all (untested).
- Release on focus loss of the session (MENU keeps the session; release only when the session ends), so the HMI's own DVD / video
  users get the sink back.
- Why not in the prototype: in the emulator nothing consumes the MOST route (the overlay is composed regardless; `aa-most.txt` only
  answers the plugin's polls). The module can only be validated on the car (read-only checks first, section 7).

### 4.4 Deinterlace (proven from dumps, `aa-video-fidelity.md` §8)

dev-videoctrl maps mode 0 -> BOB (default for every input), 1 -> WEAVE, 2 -> ODD ONLY; Root has no default and only relays a
client's `requestSetDeInterlacing`. So the AA route is the client that chooses: **request WEAVE** (full vertical detail for a
progressive AA picture). Car: one more call of the route module (the request goes through HmiMain's video proxy like steps 1–2).
Emulator: the route module sets mode 1 through the car's own dev-videoctrl; the display driver programs `QO_CTRL` bits 3..1 (QEMU 0032); the
test's reference model renders WEAVE too. B/C/S/H stay neutral; a user's
DVD picture settings would apply to AA on the same DSP connection (inferred).

## 5. Video backend (built 2026-12-22; emulator-tested, **untested on the car**)

One path for both targets; the earlier emulator-only backend (naad writing to the host decoder and placing the overlay itself) hid what
the car needs and is gone.

| Step | Who | Evidence |
|---|---|---|
| DSP image: the stock one refuses pictures wider than 720, AA sends 800x480. Upstream's `dspload` makes the patched copy from the car's own file, links it over the original (RAM) and restarts the DSP; naad keeps the copy in `/dev/shmem`, so a CIC restart removes copy and link together | naad, only with `dsp_patch = on` (default **off**: DSP untouched, no picture, the page says so) | the user's `dvd_dm642.bin` has the expected size and words (proven, dump); that the DSP restart is harmless on this car: untested |
| capture: DSP source, crop, WEAVE | `naaroute` (route-module.md) | |
| feed | `cicaalive live` (upstream, child of naad) through the car's `libdspipc.so` | runs unmodified against the emulated DSP |
| place and size | naad: `lmgrResizeDisplayable(28, w, h)` + `lmgrSetDestinationViewport(28, x, y, w, h, 0)`, the calls Root's `setScreenViewPort` makes | proven: Root's code and strings (0x81b3300), the car's sloginfo (Root registers cid 28, 1280x480); `layermanager.elf` 0x80535f4 binds the capture to gf layer 6 and sets its output size |
| visible set | naad: `lmgrShowDisplayables({256, 28})` (topmost first) or `{28}` alone, every 500 ms for the first 3 s | the other order is refused by the car's layermanager ("No attachable layer"; proven in the emulator) |

After use the displayable goes back to 0,0 1280x480 (as registered) and cid 256 is shown alone, unless the camera is up (5.1).

`dspload` (99f1f86) changes four words of this car's DSP image: the two width limits, the skip counter after a late frame, and the
level at which "Video Decode Error=" is reported (so that cicaalive sees it with logging off).

### 5.1 The rear-view camera always wins (2026-12-22)

The camera is VP1 of dev-videoctrl with another source than the DSP and the capture on, shown through the same displayable 28. A re-show
from outside takes the screen back from it (proven on the car, LEDGER A25). So:

- naad reads VP1's state (`car/platform/capstate.h`, shared with naaroute and the platform supervisor: the process check, then 60 bytes of `/proc/<pid>/as`, O_RDONLY) right
  before **every** layermanager call that shows, resizes or moves something. It makes the call only if the capture is unused or
  still exactly as naaroute set it. State unreadable, or an update under way: no call.
- The re-show every 500 ms ends 3 s after the picture is switched on. Emulator, 8 openings (first Open, reopen, after a screen change, after
  a kill): HmiMain showed its set one or two times, all before naad's first call and within 2 s of the Open; none after it. Later the
  HMI wins; if it shows its own set then, the picture is back at the next Open.
- The video thread reads the state every 100 ms while the picture is on. Capture taken: cicaalive stopped, `naaroute restore` (leaves
  the HMI's connection alone), `screen_owned` 0, no layermanager call, no keys to the phone. Capture free again for 1 s and the page
  still focused: the picture comes back the normal way. Page not focused: only the place of displayable 28 is put back.
- `naaroute set` refuses (exit 5) while the HMI uses the capture; naad then waits as above.
- After a crash: `naaroute restore`, then `naad --restore`, which shows the HMI and moves displayable 28 back itself, after the same
  check, and clears `screen_owned`; the supervisor's own show of the HMI is only left for the case that this hook could not run.

Not covered:
- the camera arriving between the check and the end of the call. Normally very short, but the layermanager can be busy: in the emulator the
  give-back took 0.8 s right after MENU;
- in the first 3 s: a camera view that HmiMain shows before Root has switched the capture;
- a view that does not use this capture at all, such as PDC graphics (after the first 3 s the HMI wins there too);
- the supervisor's own show, if `naad --restore` cannot start;
- naad ending while the camera is up: displayable 28 keeps AA's place until Root places it or AA is used again.

Inferred, to be checked in the car: Root places displayable 28 itself for every camera view; Root switches the capture off some time
after the camera (until then AA stays off).

In the emulator the car's own `dev-videoctrl` runs, with its I2C and video capture provided by `emulator/guest/drivers/devg-qsm501.c`.
Stand-ins: `emulator/guest/fakes/dspipc` (the DSP and its driver) and `fakes/root` (Root's registration of cid 28). The phone is the
emulated USB phone (QEMU 0036) on the car's `io-usb`. **What the emulator cannot show:** the real DSP's speed, its load time, how much
audio starts its clock (assumed), a DVD playing when AA opens (the DSP restart ends it), MOST/Root reacting to the capture change.
A DSP restart is a DSP-only reset (repo claim; untested on this car): first time only with the user present.

## 6. Lifecycle and supervision

| Event | What happens | Evidence |
|---|---|---|
| boot | shim registers handlers; nothing else | proven (emulator; NA runs: first NAAD line only after Open) |
| Open | supervisor + daemon spawned (once); page 210 focus -> session starts, picture at the first IDR | NA runs |
| MENU / hard key / popup | focus 0: picture off, frames dropped, keys ignored by naad; session keeps running | NA runs |
| reopen | focus 1: IDR requested, picture back in 0.7 s | NA2–NA4 |
| BACK short / held | to the phone / leave page | short: NA runs; held: untested (same `leave` path as the app shim's BACK, H2) |
| rear-view camera | capture taken: picture off, no layermanager call, back 1 s after the camera (section 5.1) | `cic test aa-conf` (camera played by `vctl`); untested on the car |
| daemon crash or hang | supervisor: `naaroute restore`, `naad --restore` (cid 256 if naad owned the screen, not over a camera); cicaalive ends by itself; next key: shim leaves the page | NA runs (kill -9, earlier video backend) |
| supervisor lost | shim leaves at the next key; car: video layer stays until the HMI shows its set (residual) | inferred |
| HmiMain | never signalled, never waited for; shim handlers write a few shm words (spawn only on Open) | proven static / NA runs |

## 3a. Configuration (`/mnt/hbuser/cicapps/apps/aa/naa.conf`, 2026-12-19)

One settings file replaces the repo AAPlugin's loose option files; the user-facing keys are also changeable on the HMI's Android
Auto page (section 3a.1), which stores them in the same file.
`car/apps/aa/naa.conf` is the documented default (every key, values, default, effect); the emulator image carries it as
`/etc/naa/naa.conf`. **naad is the only reader**: it reads naa.conf when it starts (= the first Open after a boot) and again right
before a new phone session (`AA.start()`) when the file's size or mtime changed, and generates from it the files the other parts read — nothing else is a second
source of truth (the former `mode` file is retired; naaroute no longer reads it).

| Key | Values (default first) | Effect / generated file |
|---|---|---|
| `screen` | `normal` \| centred \| left \| right \| stretched \| full \| native | overlay/DSP placement, capture crop, cid-28-alone for modes covering the left column; `full_video.txt` for full ("mw mh dpi topleft") and native ("82 0 140 topleft"), removed otherwise |
| `full_margins` | `80 210 116` (margin_w 80..600, margin_h 0..320, dpi 60..400) | full only: phone UI (800-mw)x(480-mh) top-left -> 1280x480 |
| `logging` | `off` \| on | `logs.on` (libcicaa `logs/cicaa.log`) + naad's own `logs/naad.log`; off removes `logs.on` |
| `autoconnect` | `off` \| on | on: after the first Open, sessions are (re)started also while the page is not shown; nothing starts at boot by design |
| `audio` | `bt` \| usb | `aaaudio.on` is always removed: **usb is not available in native AA yet** (no CIC audio route) -> logged, Bluetooth |
| `driver` | `left` \| right | `driver.txt` "right" / removed |
| `gps` | `phone` \| car | `gps.txt` "off" always: naad forwards no CIC position yet, so LOCATION is not announced (car -> logged, phone GPS) |
| `keymap` | `2:4 8:23 9:19 10:20 11:21 12:22` | CIC key -> Android keycode on top of the defaults (13/14 rotary fixed); a bad pair is skipped |
| `video_lead_ms` | `50` (50..1000) | presentation lead `cicaalive` uses; written to `vlead_ms.txt` when not 50 |
| `dsp_patch` | `off` (`off`, `on`) | the DSP image patch of section 5; also on the page ("Video chip patch") |
| `route` | `full` \| di \| off | `route.conf` route= (naaroute) |
| `deinterlace` | `weave` \| bob \| odd | `route.conf` deinterlace= |
| `bcs` | `keep` \| neutral | `route.conf` bcs= |
| `route_viewport` | `auto` \| x,y,w,h (inside 720x576) | `route.conf` viewport= (auto = the screen mode's crop) |

Rules: `key = value`, `#` comments, keys/values case-insensitive, **the last line of a key wins**; a missing file, unknown key or
invalid value never stops AA: naad logs `CONF line N: ...` (console; `logs/naad.log` when logging is on) and uses the default, then
one summary line `CONF screen=... logging=... ...`. naad always removes `video.txt` (the plugin-era override libcicaa would prefer to
the built-in margins) and `aaaudio.on`. Not covered: `mic_voice.txt` (libcicaa's own auto-detection state) and the plugin's `geom.txt`
(never read by libcicaa; naad's geometry comes from `screen`).

When a hand edit takes effect: at the next phone session (replug, phone ends AA) or the next boot; `screen`/route changes made while the
page is shown apply at the next Open. Changes made on the HMI page: section 3a.1. Editing on the car: `/mnt/hbuser/cicapps/apps/aa/naa.conf` is on the HDD (CLAUDE.md §3: PERSISTENT, not
read at boot — only naad reads it, after an Open).

Emulator: `cic run --enable-apps --aa-conf FILE` puts naa.conf = the default + FILE's active lines (they win) into the payload disk
for this boot. Not given: the unit keeps its own naa.conf (persistent `/mnt/hbuser`; the default on its first `--enable-apps` boot).
Helper: `emulator/cic/features/aa.py`.

Logs: emulator — when an `--enable-apps` run ends, cic copies `/mnt/hbuser/cicapps/apps/aa/logs/*` to `<run dir>/aa-logs/` (over the serial
console); while it runs, `cic ctl logs aa`. Car (READ-ONLY, user present):
`ssh <car> cat /mnt/hbuser/cicapps/apps/aa/logs/cicaa.log` (and `naad.log`), or FTP GET of the same paths; switch logging off afterwards (the
files only grow).

Test: `cic test aa-conf` (no phone; section 9.3); the page: `--test naaui` (section 3a.1).

### 3a.1 Settings on the HMI page (2026-12-19)

The AA page (hmiState 10, the one with "Open") shows the settings as the HMI's own buttons, one per setting, text
`Label: Value`; pressing one with the iDrive selects the next value (cycles). HmiMain draws them; the shim only fills text models
and two component properties. Screenshots (emulator, no phone): `var/legacy-runs/emu/run/cic-UI2-naaui-*.png`.

| Setting (naa.conf key) | Values on the page | Takes effect (no phone session running: always at once) |
|---|---|---|
| Screen (`screen`) | Normal, Centred, Left, Right, Stretched, Full, Native | during a session: among Normal/Centred/Left/Right/Stretched at the next Open (placement + route.conf only); to/from Full or Native at the next phone connection (the phone's video area is negotiated at session start: `full_video.txt`) |
| Logging (`logging`) | Off, On | naad.log at once; libcicaa's cicaa.log (`logs.on`, read at its session start) at the next connection |
| Autoconnect (`autoconnect`) | Off, On | at once |
| Driver side (`driver`) | Left, Right | at the next connection (`driver.txt`, read at session start) |
| Video chip patch (`dsp_patch`) | Off, On | at the next Open (section 5); once the DSP runs the patched image it stays until the CIC restarts |

A value that waits for the next connection is shown with ` *` and the hint line says `* from the next connection` (page width is
~30 characters). **Not on the page (decision):** `audio` and `gps` have one working value each (usb / car are not available in native
AA yet): a control that cannot change anything would look like a broken feature, so they are hidden; naa.conf still documents and accepts them. The technical keys (`full_margins`, `keymap`,
`video_lead_ms`, `route`, `deinterlace`, `bcs`, `route_viewport`) stay file-only.

**Ownership.** naad alone owns naa.conf. The shim (inside HmiMain) never opens, writes or stats a file: it reads the shared-memory
settings block and writes one choice word pair; every handler is O(APPSET_MAX = 8) with fixed buffers, no wait, no allocation
(the 256-byte stack buffer for a `bmw::Parcel` is the only object built). naad, on a choice: rewrites **only the value of the last
active line of that key** (the line it reads; comments, order, spacing and every other byte unchanged; key absent -> `key = value`
appended), as `naa.conf.tmp` + fsync + `rename` in the same directory (atomic on the car's qnx6 `/mnt/hbuser`). The emulator's RAM
stand-in (`/dev/shmem`) has no `rename` (ENOSYS, proven run UI1): there naad rewrites in place and logs it. Then it applies the
change (no session: the full `conf_load`, which regenerates the libcicaa flag files and route.conf and logs `CONF screen=...`;
session running: what the session does not depend on, the rest when it ends) and logs `SET key = value: naa.conf written (now|next
phone session)`. A write error leaves the file and the value unchanged, the page shows the old value and `Could not save the change`.

**States of the page.**
- Before the first Open after a boot: naad never ran, nothing is declared -> the 8 slots are hidden, hint `Settings appear after Open`
  (no spawn on page view: native AA still starts nothing before the user's Open).
- naad running: values from naad (read from naa.conf at its start, so also right after a boot), refreshed at every page event
  (page shown, a press). A press shows the chosen value at once (the shim predicts "now" vs "next connection" from naad's
  `now_mask`); naad's own result appears at the next page event.
- naad dead (crash, kill): the last declared values stay, the buttons are disabled (greyed) and the hint says
  `Not running: Open starts it`. Open restarts it; the new naad re-reads naa.conf and the page is live again. A choice an earlier
  naad never took is dropped (the page could not offer it).

**Shared memory (generic, `car/apps/aa/appset.h`; `NaaShm.set`, NaaShm version 2).** Fixed size (8 settings x 8 values), versioned
(`APPSET_VERSION` 1), one writer per word, no locks. The app declares each setting: `key`, `label`, `type` (CHOICE / BOOL),
`nval`, `vtext[]`; then `n`, then `version` (the shim reads nothing before `version` is set). The app keeps `cur` (value in the
file), `live` (value in effect; `cur != live` = waits for the next session), `now_mask` (bit v: choosing v now takes effect at
once), `ack_seq`, `err`. The shim writes `want` then `want_seq++`. The shim interprets no key: any app that fills this block gets a
settings page the same way — the intended interface of the merged platform shim + supervisor (archive/REORG-PLAN.md). Page XML: slot i =
button `21+i`, raAction `221+i`, text raDataModel `231+i`; hint label 29 / model 239.

**HMI widgets (emulator-proven, run UI1/UI2; car untested).** The plugin framework's `PluginApp::setProperty(component, id,
Parcel(bool))` with id **3 = visible** hides/shows a button and id **1 = enabled** disables it (the RHMI property ids; called through
`_ZN3bmw6ParcelC1Eb` / `_ZN3bmw6ParcelD2Ev` / `_ZN3bmw9PluginApp11setPropertyEjjRKNS_6ParcelE`, all exported by the car's
`libAppFramework.A.so` / `libCoreFramework.A.so`, checked). A model bound to a label replaces the label's XML text (so the status
text carries its own `Status: ` prefix). The HMI vocabulary also has `checkbox`, `radiobutton`, `list`, `raBoolModel`, `raListModel`
(strings in HmiMain): not used — cycling buttons are the AAPlugin pattern and needed no new framework calls beyond the two properties.

Test `cic test aa-ui` (no phone): see section 9.4.

Watchdog interaction: HmiMain's HMI thread must not block (11 s probe, BOOT-CHAIN §4a); the shim never blocks. naad is not watched by
the HMI watchdog; its death cannot reset the unit (emulator: `--hmi-wd car` default on, no reset in the NA runs).

## 7. Car install footprint and classification (CLAUDE.md §2/§3) — nothing here has been done

| Item | Path | Class | Notes |
|---|---|---|---|
| the platform (shim `Plugins/APP/CicApps.*`, supervisor) | `car/installer` (one G2 install for every app) | PERSISTENT+ G2 once / PERSISTENT | not naa's: `car/platform/README.md`, `car/installer/PROPOSED-GATE.md` |
| `app.conf`, `naad`, `cicaalive`, `dspload`, `naaroute`, `naa.conf` (+ the files naad generates from it, `logs/` while logging is on) | `/mnt/hbuser/cicapps/apps/aa/` | PERSISTENT (HDD, not read at boot) | `cic car install aa` / `cic car uninstall aa`; only started on Open |
| `libcicaa.so` | `/mnt/hbuser/cicapps/apps/aa/` (its compiled `AAP_DIR`, `include/aap_paths.h` override) | PERSISTENT | `hu.crt`/`hu.key` are installed with it, copied by path, mode 600 (user decision 2026-12-22: as in the emulator) |
| patched DSP image | RAM file `/dev/shmem/dvd_dm642_aa.bin` + RAM path link, then a DSP restart | EPHEMERAL (lost on reboot); first DSP restart: user present | `dspload`, from the car's own image, only with `dsp_patch = on` |
| coding `REMOTE_HMI` | coding | user's own coding action | user-provided prerequisite |

Read-only car checks before any install (user present; recommended, not run): `ls -lR /mnt/EFS_RO/Hmi/data/ro/Plugins`; `sloginfo`
after a boot (which plugin dirs the scanner logs); `pidin -p HmiMain` / `ls /proc/<pid>/as` compare for P1; `ls -l /mnt/hbuser`
(free space); `cksum /mnt/EFS_RO/DSP/DM642/dvd_dm642.bin` vs `private/dumps/` (DSP image identity).

## 8. Safety analysis (CLAUDE.md)

- **H1/H7:** no component opens `/dev/fs0*`, `/dev/eeprom`, `/dev/nvram`, `/dev/sysregs`. `cicaalive` and `dspload` use `dm642.0`
  (dspipc), not flash.
- **H2/G2/H6:** one plugin directory is the only flash write and the only boot-time code. **Boot-loop risk minimal by construction:**
  `create()` does no I/O, no thread, no spawn; a missing/broken daemon cannot affect boot (spawn only on Open). Residual: a crash in
  the shim's own handlers — only possible after the user opens it (not at boot) except a crash in `create()` itself (3 framework calls,
  same as the proven app shim). Recovery per G2 (serial login, remove the directory).
- **H4/H5/G1:** nothing touches CicHighEceUsaRoot, procnto or HmiMain's process state.
- **H8:** the DSP reboot of `dspload on` is a DSP reset, not a unit reboot (repo claim) — halt-and-ask until observed.
- **Route module (4.3)** is the only code that calls into HmiMain internals; signature-gated, inert until requested, reviewed
  separately. It is the main car risk and the reason it is not in the first car install (shim + daemon without picture first).

## 9. Prototype results (emulator)

Correction 2026-12-22: the results below were measured with the earlier emulator-only video backend (naad to the host decoder over a
host pipe, fake dev-videoctrl, `aa_pipe_qnx.c` transport, 4 settings). That backend is removed; section 5 is the current path, and these
runs say nothing about it.

Files: `car/apps/aa/{shim.cpp,NaaShim.manifest,NaaShim.xml,naashm.h,naad.c,naasup.c,build.sh,mkimg.sh,emulator/cic/tests/naa.py}`,
`emulator/guest/boot/cic.sh` (the CIC_NAA=1 part: RAM staging; `/dev/fs0p0` guard and qidle kept), image `archive/emu/ifs/out/cic-naa.ifs`
(SYNTHETIC coding us-best + `REMOTE_HMI=-`). Use (now): `cic run --enable-apps [--aa-conf FILE]`; entry: CD/Multimedia (Enter), Left, rotate to "Apps",
Enter, the "Android Auto" row, Enter on "Open Android Auto". Test: `cic test aa --phone`. (The repo-plugin baseline `aa-cpu` and the `--app aa` route were
retired in phase 5b.)

### 9.1 Acceptance (`cic test naa`, 13 checks; phone through `adb forward` + hprelay; logs `var/legacy-runs/emu/run/naa-NA*.out`,
`naa-NA*-{console,keys,cpu,pidin,shim,cicaa}.txt`, screenshots `cic-NA*-naa-*.png` stay local: they show the phone)

| Run | Mode | Result | Notes |
|---|---|---|---|
| NA0 | normal | stopped at check 2 | adb forward had gone (relay: connection refused); forward re-added. Not an NAA result |
| NA1 | normal | 11/13 | everything worked; 2 test bugs fixed: reopen check grepped a wrong console prefix; the after-kill page compare did not exclude the shim's own status label. Also found and fixed a naad bug: the session state used the pre-start `busy` value (session marked ended at once; video unaffected, restart logic would not have triggered) |
| **NA2** | normal | **13/13** | |
| **NA3** | normal | **13/13** | |
| **NA4** | Full screen 8:3 (`--naa-mode full`) | **13/13** | cid-28-only display path, geometry 720x270 -> 1280x480 |
| regression `cic test accept` (NAACC) | — | **8/8** | shared `cic run` edits do not change the stock path |

Checks: menu drawn; Open -> daemon (own process) + session + phone picture in the window (match 0.89–0.97 against the car-chain
reference with WEAVE); rotate ccw/cw changes AA's rail (3.5–8.4k px); press opens (≈290k px); pad right / pad down / short BACK
delivered to libcicaa as DPAD 22 / 20 / BACK 4 down+up (picture change 0–105 px: as with the plugin path, the phone ignores DPAD in
that state); short BACK stays in AA; MENU -> CIC main menu identical to before AA (0 px), rotate at the menu moves one row and naad
gets 0 keys; reopen -> picture back in 0.69–0.70 s (same daemon, same session); `kill -9 naad` -> supervisor `DIED status=0x9 ->
HMI restored`, overlay off; first key -> shim leaves the page, page identical to before Open (0 px outside the status label);
MENU + rotate work; HmiMain same process, 0 watchdog resets.

### 9.2 Numbers

| | native (NA2 / NA4 / NA3) | plugin path (`aa-inwindow.md` W2–W4) |
|---|---|---|
| Open/Connect -> phone session start | 1.43 / 1.30 / 1.27 s | 0.44–0.52 s |
| -> first frame decoded on the host | **3.80 / 3.94 / 5.09 s** | 4.65–4.80 s |
| -> picture seen in the window (screendump poll) | 6.87 / 4.98 / 6.03 s | 5.30–5.65 s |
| reopen after MENU -> picture | 0.69–0.70 s | not measured (plugin keeps feeding) |
| guest CPU of naad, 30 s streaming | 1.21 / 0.31 / 0.44 s (4.0 / 1.0 / 1.5 %) | not measured |
| guest CPU of HmiMain in the same 30 s | 0.21 / 0.17 / 0.14 s | — |

Caveats: the NA runs had 1–3 other QEMUs on the host (other agents); the "picture in window" column is a 0.3–0.5 s screendump poll
that suffers most from host load, so "first frame decoded" is the comparable figure. Session start is later than in the plugin path
because naad starts the session on the focus event after spawn; first frame is earlier because the ring reader is attached from the
start (no lost first IDR) and there is no MOST display flow before the reader. naad's CPU follows the phone's frame rate (NA2 ≈30 fps
the whole window, NA4/NA3 mostly static screens). **The plugin-path CPU baseline (`--test aacpu`, which needs a machine with no
other QEMU) was not run**: the host never became quiet during this session. HmiMain's own CPU during native streaming is idle-level
(0.14–0.21 s / 30 s), i.e. none of the AA work runs in HmiMain.


### 9.4 Settings page (`cic test naa-ui`, 10 checks, no phone; 2026-12-19, run UI3: 10/10)

Proven in the emulator (car HmiMain, RAM `/mnt/hbuser`): before the first Open the slots are hidden and the hint says so; after Open
naad declares 4 settings and the page shows naa.conf's values; Screen Normal -> Centred and Logging Off -> On with rotate + press on
the page; naad logs `SET ...: naa.conf written (now)` and the full `CONF screen=centred ... logging=on` reload; naa.conf differs from
the image default in exactly those two lines (84/84 lines, comments intact); `logs.on` and `logs/naad.log` appear, no `naa.conf.tmp`
left; re-entering the page shows naad's published values; `kill -9` of naad -> the 4 buttons greyed (disabled) with the "Not
running" hint; Open -> the new naad reads screen=centred logging=on from the file and the page is live again; HmiMain alive, no
watchdog reset. Screenshots `var/legacy-runs/emu/run/cic-UI3-naaui-{0-before-open,1-declared,2-changed,3-reentered,4-notrunning,5-restarted}.png`.
Runs UI1 (rename ENOSYS on `/dev/shmem` -> in-place fallback added) and UI2 (test cursor) are the fixes on the way.
With this build: `--test naaconf` 12/12 (NCUI), `--test naaroute` 11/11 (NRUI), `--test naa` 16/16 with the phone (NAUI2). The naa
check "first key after the kill" now compares the page outside the rows under "Open" (status + settings + hint are the shim's own
and, after an Open, show the declared settings greyed); run NAUI failed only that check under the old comparison (all 16 742 px
differing were inside those rows).

Not tested: survival across a reboot — `cic-naa.ifs` has no unit bring-up, its `/mnt/hbuser` is the RAM stand-in and is empty after a
reset (on the car it is the HDD, inferred persistent). A change while a phone session runs (the "next connection" star and the
deferred part) — the code path exists, no run covers it (the phone test does not press settings). The car's HMI with these
properties — untested.

## 10. Reuse vs new, licences

| Part | Source | Licence | How used |
|---|---|---|---|
| libcicaa (transport, TLS, AA protocol) | `third_party/bmw-cic-androidauto/src/libcicaa` + mbedTLS 3.6.7 | PolyForm NC 1.0.0 (+ Apache-2.0 mbedTLS) | built from commit dea2e07 with two changes (session thread at priority 10 at most; the USB recovery that kills io-usb left out), loaded with `dlopen` by naad |
| `aa_ring.h`, `aap_paths.h` | upstream headers | PolyForm NC | included by naad/naasup (ring layout, paths, geometry, input constants) |
| keymap, geometries, 720/800 limits | upstream facts, re-verified against dumps where possible | — | values |
| shim, naad, naasup, naatest | new (`car/apps/aa`) | ours | — |
| car DSP writer | upstream `cicaalive` and `dspload` from commit 99f1f86, one change: cicaalive counts the pictures it took (`frames_done`), which libcicaa's flow control reads | PolyForm NC | built, emulator-tested |
| `third_party/bmw-cic-mmi` | not used | GPL-3.0 parts | — |

Licence implication: as long as libcicaa / the headers are used, the AA stack is **noncommercial use only** (PolyForm NC; personal use
on one's own car is a permitted purpose) and any copy given to someone else must carry the licence terms and the `Required Notice:`
line of `NOTICE.md`. A licence-clean stack would need our own transport/TLS/AA layer (mbedTLS is Apache-2.0 and reusable on its own)
and our own ring definition; the process boundary (dlopen) keeps that replacement local to naad.

## 11. Open items

- Route module: built (`route-module.md`); car stages 0-3 there.
- Car video backend (section 5) and the DSP patch activation on this car (both untested on the car).
- CIC audio route (AA audio over the DSP / 03.00); microphone (`aa_mic.h`) — not started.
- `/mnt/hbdebug` classification or libcicaa `AAP_DIR` rebuild (section 7).
- Shim timer (`PluginApp::post(Runnable*, unsigned)`) for immediate leave on "phone went native" instead of at the next key.
- Remote HMI (Etch / BMWRemoting, gated by the same `REMOTE_HMI` coding, now user-settable): would still need an app certificate +
  key for `sas` login and the listener's port / start condition; RHMI is widgets, not pixels — not a substitute for the terminalUI
  page + video. Not pursued.
