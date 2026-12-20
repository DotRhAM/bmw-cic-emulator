# Native apps on the CIC: architecture, input exclusivity, handoff prototype (2026-12-19)

Static analysis of the car's dumps + emulator experiments. **The car was not touched.** Labels: **proven** = read from a dump
file / disassembly named here, or seen in an emulator run named here; **inferred**; **untested**. "Emulator" always means the
car's unmodified `HmiMain`, `layermanager` and client library running in QEMU with fake MOST/coding; nothing here is a car
result. Third-party repos (`third_party/bmw-cic-androidauto`, `third_party/cic-plugin-framework`) are quoted only as *repo code (untrusted)*.

## 0. Verdict

**"HMI and other apps can't run at the same time"** — wrong as stated, right in its consequence.

- Processes and pixels coexist (proven-HW: Doom on the car, `docs/DOOM-PORT.md`, `docs/DISPLAY-PERFORMANCE.md`; proven
  emulator: `cic-play --test accept`, and every run below).
- What does not exist is **input exclusivity from outside HmiMain**. One iDrive event reaches the raw IOC channel *and*
  HmiMain (over MOST); HmiMain keeps acting on it whatever is on the screen (proven-HW, user: NAV pulled the map over Doom).
  No layer below the HMI can stop that (§2). The only thing that makes HmiMain stop reacting is **HmiMain's own focus**
  sitting on a page that swallows the keys: the factory `terminalUI` page type (§1.2).
- So the plugin route is the only route to a safe handoff **under today's rules** — but the plugin does not have to be the
  app. A 7 KB **handoff shim** in HmiMain plus the real app as a separate native process gives exclusive input, a clean
  return on BACK / MENU / any hard key, and recovery from an app crash or hang with HmiMain untouched. **Proven in the
  emulator** (§4, run H2, 16/16; one run). Suspending or killing HmiMain is not part of any design here.

## 1. What HmiMain offers an external app

### 1.1 Plugin loader (proven, `emu/plugin-notes/plugin-loop.md`)
Directory scan of `/usr/Hmi/data/ro/Plugins`, `.manifest` → `dlopen` → `pluginAppInfo.create()`. Gate for any plugin not
named `PIM`: coding `REMOTE_HMI != nicht_aktiv`. No signature. The car's value of `REMOTE_HMI` is unknown (LEDGER B39).
All three stock manifests in the dump carry `<autoStart>true</autoStart>` (proven,
`private/dumps/hdd-20261217/EFS_RO/Hmi/data/ro/Plugins/{PIM,A4AApp,TerminalUIApp}`).

New observation (emulator, runs X1/X2): a plugin directory named `APPSHIM` was **never searched** (OTF log: only
`Searching in subDir … /PIM`); the same files in a directory named `APS` load. Together with plugin-loop.md §1.1
(`A4AApp`, `TerminalUIApp` not searched; `PIM`, `NOP`, `AAP` searched): only 3-character names have been seen to load.
Cause not determined. The scanner (`HmiMain` 0x8e57fbe–0x8e57fba) stores the pointer `readdir()` returns in a vector and
`stat`s the names in a second loop (0x8e58034), so the names it sees depend on how the filesystem's `readdir` reuses its
buffer (inferred from the disassembly; untested on the car's flash filesystem). **For G2: use a 3-character directory name.**

### 1.2 The `terminalUI` page = the factory "external source owns screen and iDrive" mechanism
- It is a stock page type, not a community invention: the car's own `TerminalUIApp.xml` declares
  `<terminalUI action="15" id="3" …><properties><property id="26" value="2,0,8"/>` (proven, dump path above). It is the
  iPod-Out / "TUI-capable device" page (`No TUI capable device found.` label in the same file).
- HmiMain strings (proven, `strings firmware/local/f13-us/carfs/hmi/HmiMain`): `CTerminalUIService` with `[TUI] Registering new TUIUser`,
  `requesting video channel`, `displacing current user`, `requesting audio source for 0x0C`, `showing video layer for current
  service user`, `set video viewport requested`, `HMI_A4A_STATE changed to TUI / RUI`. That is a complete arbitration service
  (one user at a time for screen, video channel, audio channel, with displacement) — built for an external device.
- Key path on that page (proven, disassembly `CTerminalUIState` `__OTFHmiGen_TerminalUI_handleKeyCode` 0x8f43934): every key
  is packed into a map {11: key code, 12: down, 13: …} and handed to the page's action handler; there is no per-key branch in
  it. Emulator (runs X2–X4, H1, H2), codes: 13/14 rotary cw/ccw (release-only events), 8 push, 9/10/11/12 pad N/S/W/E, 2 BACK,
  each with down and up. **While the page has the focus HmiMain does nothing else with these keys**, BACK included (X3: BACK press answered
  `false`, nothing happens until the shim acts on the release; X4: two full BACK presses answered `true`: page unchanged).
- Focus (proven, X2–X4): the handler registered with `addHandlerWithMap(pageId, 1, …)` gets a map with **field 4 (bool):
  1 = the page got the focus, 0 = it lost it**. MENU (hard key) and leaving by event both produce 0.
- HmiMain opens such a page only from its own application: started from the main menu the AA page could not open
  (`Container from application 6 can not be opened from 15`, `CHmiIntegrator.cpp`, proven `emu/aa-notes/aa-route.md` A2).
  The user has to enter through the plugin's menu entry (here: CD/Multimedia → source list → entry). That is the HMI's focus
  model doing arbitration, and it is why the handoff is clean.

### 1.3 Remote HMI proper (BMWRemoting / Etch) — exists in HmiMain, not usable today
Proven (strings): HmiMain contains an Etch server (`etch_tcpconx_*`, `etch_deftcplistener_on_event`) with the BMWRemoting
services `sas` (certificate, login, permission), `rhmi` (create, initialize, setResource, setData, setProperty,
triggerEvent, add/removeActionEventHandler, onActionEvent, onHmiEvent), `cds`, and `av` (requestConnection,
connectionGranted / Denied / Deactivated, multimediaButtonEvent, playerStateChanged). Listeners: `CA4AProxy::StartProxy`,
`A4AProxy::CreateNewSocket`, `CA4ARemoteCaptureServer::run` (`docs/HMIMAIN-CLIENT-IDIOM.md` §2). This is what the coding
names `REMOTE_HMI`, `A4A`, `A4A_REMOTE_APPS` belong to: an app outside the head unit uploads its UI description and gets
action events, and asks for the audio source through `av`. The plugin XML is the same description format, which is why a
local plugin can declare a `terminalUI` state.
Why not now: (a) `__OTFA4A_AuthVerification_spcCreateX509store`, `AuthPermManager_Certificate`, `sas_certificate/login` →
an X.509 chain and a signed challenge are required (inferred from the names; we hold no app certificate + key); (b) port and
start condition of the listener are not determined (`StartProxy` has no direct caller, the port is a parameter; it may only
start when an A4A device attaches); (c) RHMI is widgets, not pixels — a full-screen app would still need a `terminalUI`
state plus a pixel path. Worth a later look because it needs **no code in HmiMain and no flash write** (the description
goes to `rw/RHMI-Cache`). Untested.

### 1.4 Second HmiMain — closed (LEDGER B31, proven-HW negative).

## 2. Below the HMI: nothing can take the input away from HmiMain

| Layer | Finding | Label |
|---|---|---|
| IOC `dev-ipc` (`/dev/ipc/ioc/ch4`) | 7 devctls, all per-client or whole-driver; every reader gets its own copy; no exclusive mode | proven (`docs/INPUT-OWNERSHIP.md`) |
| MOST (E5.01 CentralControlSystem → HmiMain) | HmiMain registers notifications for 0xC10 / 0xC20 itself and sets 0xC30 (proven emulator, `emu/m5-notes/input.md`). Removing them needs MOST telegrams sent as the HMI; on the car the MOST gateway is CicHighEceUsaRoot's channel, joined by inherited fd only | inferred: no seat for a third process (LEDGER B28) |
| layermanager | `lmgrLockDisplay` is a global batch lock, not ownership, and dangerous if held. `lmgrShowDisplayables(list)` **replaces** the visible set; nobody owns the screen, last caller wins | proven static (`docs/LMGR-SERVER-FINDINGS.md`), proven emulator (`emu/m3-notes/compositor.md`) |
| layermanager, new here | registering cid 301 does not hide the HMI (X2: page visible with the app registered and not shown). HmiMain **re-shows its own displayables while it opens a page**: one show at focus time lost the screen (X3), a re-show every 500 ms holds it (X4, H1, H2) | proven emulator |
| process control | suspend / kill HmiMain → watchdog → reset (`docs/BOOT-CHAIN.md` §4; CLAUDE.md G1). Not used | — |
| watchdogs | HMI liveness: the HMI thread must keep running (11 s probe / 60 s FSM, BOOT-CHAIN §4a) → shim handlers must never block. Video watchdog (§4b) watches the Carmine counters, not displayables | proven static / inferred |

Audio and video sources: the audio ConnectionMaster (03.00), VideoConnectionMaster (D7.01) and VideoSink (D8.01) are reached
through HmiMain's proxies only (`emu/aa-notes/aa-route.md` §1, proven). A separate process has no MOST seat, so **source
arbitration is HMI-side too**: either the stock TUI service (§1.2: it requests video and audio channels for its user) or
proxy calls made inside HmiMain. An app with no audio and its own pixels (launcher, tools, games) needs neither.

## 3. Candidate architectures

| | A. shim plugin + native process | B. no plugin | C. Remote HMI (Etch) |
|---|---|---|---|
| Code in HmiMain | ~7 KB shim: focus + key forwarding + spawn | none | none |
| Input exclusive | **yes** (HMI focus on a `terminalUI` page) | **no** — HMI acts on every key (proven-HW) | yes for RHMI widgets; pixels need a TUI state |
| Screen | app's own layermanager displayable, re-shown while it holds the focus | same, but fights the HMI blind | RHMI widgets only |
| Return path | BACK / MENU / hard key → focus event → app hides | app-level convention only (Doom: BACK held 1 s) | HMI-native |
| App crash / hang | supervisor restores the screen; shim leaves the page at the next key; HMI unaffected | needs `p_guard`; HMI state may have changed under the overlay | session drops |
| Flash writes | one G2 install (3 small files), then never again: apps live on the HDD | none | none |
| Boot-loop risk | shim `create()` = framework ctor + 3 registrations (no I/O, no thread, no spawn) | none | none |
| Blockers | car's `REMOTE_HMI` value; G2 prerequisites P1–P3; H6 wording for `autoStart` (LEDGER B30 b) | — | certificate + key, listener unknown |
| Verdict | **recommended** | diagnostics only (short, capped, user watching) | research item |

Safety notes for A (CLAUDE.md):
- H2/G2: one new directory `Plugins/<3 chars>/` with `.manifest`, `.xml`, `.so` (here 499 B, 911 B, 6972 B). Nothing else on
  flash, ever: the shim spawns `APP_SUP APP_BIN` from fixed paths that on the car would be on `/mnt/hbuser` (PERSISTENT class,
  replaceable by FTP). A missing or broken app binary cannot affect boot (spawn happens only on "Open").
- H6: the shim is the only boot-time code. It should be frozen after review and installed after the no-op plugin has done
  the G2 dance; the apps then iterate without touching flash.
- HMI thread: handlers write a few words of shared memory. The one heavier call is `spawn()` on "Open" when the app is not
  running (inferred: milliseconds). The child gets fds 0–2 only (`spawn` fd map) and `SPAWN_NOZOMBIE`, so nothing of HmiMain
  (MOST channel, layermanager connection) leaks into the app and HmiMain never waits for it.
- App death while it owns the screen: the layermanager keeps a dead client's displayable shown (proven-HW, `private/FINDINGS.md`),
  so a **supervisor process** (`appd`, 4.9 KB) waits for the app and runs the proven restore (connect, show 256, unregister
  301). It also kills an app whose heartbeat stops for 3 s. If the supervisor itself is lost the shim still leaves the page
  at the next key, but the picture stays until something shows 256 (residual risk; a reassert-free restore inside the shim
  is possible — the repo's AA plugin calls `lmgrShowDisplayables` from HmiMain — untested here).
- Race at focus loss: the app may re-show once (≤ 500 ms window) after HmiMain has shown its own list, then shows 256. If
  HmiMain's list had more than 256 in it (map, video) those would stay hidden until HmiMain shows again. Not seen in the
  emulator (no map data there). Untested on the car.

Performance: the app talks to the layermanager directly, exactly as Doom does (car numbers in `docs/DISPLAY-PERFORMANCE.md`
apply unchanged). Input costs one shared-memory ring write on the HMI thread and a 5 ms poll in the app (a pulse would
remove the poll). No app work runs on HmiMain's threads.

Fidelity: page, focus and key behaviour come from the car's HmiMain binary. Synthetic in the emulator: coding
(`REMOTE_HMI` aktiv), MOST (fake-mtp key injection), no watchdog, no other ECUs. Spawned children inherit HmiMain's
priority (emulator: `napp` at 11r) — on the car the supervisor should lower it.

## 4. Prototype (architecture A) — emulator

| File | What |
|---|---|
| `emu/app/shim.cpp`, `AppShim.manifest`, `AppShim.xml` | the shim plugin (`Plugins/APS/`): entry "Native App" under CD/Multimedia sources, page 10 with "Open", `terminalUI` page 210 |
| `emu/app/appshm.h` | shared memory `/appshim`: focus word, key ring, heartbeat, pids |
| `emu/app/napp.c` | native test app: own process, cid 301 via `out/gfx/{lmgr,qnx_backend,pixels}.c`; colour bars + a box moved by knob / pad, push toggles its colour |
| `emu/app/appd.c` | supervisor: spawn, wait, heartbeat, restore |
| `emu/app/build.sh`, `mkimg.sh` | SDK container build; image `emu/ifs/out/cic-app.ifs` (cic-play image + synthetic coding us-best + `REMOTE_HMI` aktiv). Guest script: unchanged `/etc/cic.sh` |
| `emulator/runner/app-play.py` | runner (reuses `cic-play.py` without modifying it): `--test handoff`, `--steps '…'`, or play in the window |

Shim imports were checked against the car's libraries (`private/dumps/hdd-20261217/root/lib/dll/libAppFramework.A.so`,
`libCoreFramework.A.so`): all 10 `bmw::` symbols present (proven).

Flow: "Open" → shim spawns `appd napp` if not running, `triggerEvent(202)` → HmiMain opens page 210 → focus event field 4 = 1
→ shim sets `focus = 1` → app draws, shows cid 301, re-shows every 500 ms → keys arrive in the ring → BACK release: shim
`triggerEvent(206)` → page 10; or MENU: HmiMain leaves by itself → focus event 0 → app shows 256 and idles (process stays).

Exploration runs (`emu/run/app-X{1..4}.out`, screenshots `cic-X*-*.png`): X1 directory not searched (§1.1); X2 first handoff,
focus event decoded; X3 single show loses the screen to HmiMain's page-open show, BACK-on-release works; X4 with re-show:
bars 0.99, rotate +2 = box +80 px with a 12 800 px frame diff (exactly two 80×80 boxes), BACK ×4 swallowed in the test mode.

### Acceptance: `cd emu/run && ./app-play.py --test handoff --tag H2` (~7 min, headless, waits for a QEMU slot)
**H2: 16/16 PASS** (one passing run; `emu/run/app-H2.out`, `app-H2-console.txt`, `app-H2-shim.txt`, `cic-H2-*.png`). H1 was
13/16: one false FAIL (the runner missed a log line printed after a shell prompt) and two real ones — after a crash the shim
left its page on a key *press*, the release then reached page 10 and HmiMain went back to page 210. Fixed (leave on release
edges only), then H2.

| # | Check | H2 evidence |
|---|---|---|
| 1 | HMI menu drawn, shim loaded | row 0 |
| 2 | Open: the native app has the screen | bars 1.000 of sampled pixels, box (600,200), `NAPP-SHOW rc=0` |
| 3 | rotate +2 → app gets 2 detents | box 600 → 680, 2 `NAPP-EV` |
| 4 | pad down, pad left, push | box (680,200) → (640,240), colour toggled |
| 5 | picture intact after the inputs | bars 1.000 |
| 6 | BACK → HMI page **pixel-identical** to before Open | diff 0 px; nothing leaked into the HMI |
| 7 | Open again: same process, state kept | box (640,240) orange, one `NAPP-UP` |
| 8 | MENU (hard key) → CIC main menu | diff vs boot menu 0 px, selection still row 0, app hid itself |
| 9 | at the menu: rotate moves the menu, **app receives nothing** | row 0 → 1, app events +0 |
| 10 | back into the app from the menu | CD/Multimedia reopened the Native App page; Open |
| 11 | `kill -9` while shown → HMI back on screen | `APPD app DIED status=0x9 -> HMI restored: show(256) rc=0 unregister(301) rc=0` |
| 12 | first key after the crash → shim leaves its page | diff vs the page before Open 0 px |
| 13 | Open after the crash → new process | second `NAPP-UP`, bars 1.000 |
| 14 | app stopped (SIGSTOP) while shown → killed by heartbeat, HMI back | `APPD app HUNG (no heartbeat for 3000 ms) -> SIGKILL`, then restore |
| 15 | key after the hang → HMI page back | diff 0 px |
| 16 | HmiMain alive at the end | `pidin` |

Checks 6, 8 and 9 are the input-exclusivity result: with the app in front, five iDrive events moved nothing in the HMI
(page and menu selection unchanged to the pixel); with the HMI in front, the app saw none.

Known gaps of the prototype:
- **History quirk (proven X3):** leaving by event *pushes* page 10; BACK on page 10 then returns to page 210 (the app shows
  again). No "pop" primitive was found; answering BACK with `true` does not make HmiMain handle it (X4). MENU is the clean
  exit. Same construction in the repo's AA plugin (`EVENT_MAIN`), untested there.
- App-initiated leave (app sets `app_want` bit 1) is honoured only at the next key: the shim has no timer. The car's
  `bmw::PluginApp::post(Runnable*, unsigned)` exists (proven symbol) and would give one; ABI of `Runnable` not recovered.
- Stock TUI service (video / audio channel for the page's user) not exercised; audio arbitration not prototyped.
- `shim.cpp` still carries the X4 experiment knob (`/dev/shmem/appshim.mode`) and a RAM log (`/dev/shmem/appshim.log`); both go
  before any car build.
- The 500 ms re-show is a workaround for "last show wins"; cost on the car 5–17 ms per call (`DISPLAY-PERFORMANCE.md`).

## 5. Recommended path for Android Auto

1. **Split the repo's design at the process boundary.** Repo code (untrusted, read): `AAPlugin.cpp` `dlopen`s `libcicaa`
   (USB, TLS, AA channels) **into HmiMain** and runs poll threads there; only the DSP feeder `cicaalive` is a process.
   Target: AA protocol stack + DSP feeder + audio in one native process under the supervisor; in HmiMain only the shim.
2. **Shim v1 (generic):** what is prototyped here — focus, keys (rotary, push, pad, BACK → the app; MENU and hard keys →
   HMI), spawn. Enough for AA with phone audio over Bluetooth (the repo's default "BT Audio" mode needs no CIC audio route).
3. **Video is the open part.** AA video has to go through the DSP decoder to the video layer, and the route (video source 8
   → sink 1, StartVideo, layer 26, menu layer alpha) is made with HmiMain's proxies; the repo does it with fixed-address
   calls per HmiMain build. Two options, in order: (a) find out whether the stock TUI service does this for the user of a
   `terminalUI` page (strings in §1.2 say it requests the video channel and shows the video layer; trigger not known) —
   static work on `CTerminalUIService` / `TerminalUIApp_init` (`setProperty(19, 3, true)`, `docs/HMIMAIN-CLIENT-IDIOM.md` §4),
   then an emulator run with the D7/D8 rules of `emu/aa/aa-most.txt`; (b) else keep the route calls as a small, separately
   reviewed "route" part of the shim, signature-checked as the repo does. Showing the video cid from outside works
   (`lmgrShowDisplayables` cid 28 rc 0, proven-HW `private/FINDINGS.md`), the MOST side does not.
4. **Car prerequisites before any of this is installed** (all READ-ONLY, user present; nothing here was run):
   - coding read (plugin-loop.md §4): `mkdir /tmp/cod; cp /dev/eeprom/Coding/Cod_Master/* /tmp/cod/` then FTP GET; offline
     `REMOTE_HMI = (HMI[19] & 0x38) >> 3`. 0 → no plugin loads, architecture A needs a coding change (outside G2).
   - `ls -lR /mnt/EFS_RO/Hmi/data/ro/Plugins` and `sloginfo` after a boot (which directories the car's scanner logs).
   - `netstat -an` (if present) and `pidin -p HmiMain` with a phone / without: is the A4A Etch listener up, on which port (§1.3).
   - G2 prerequisites P1–P3 and the LEDGER B30 decisions (autoStart wording, `/mnt/hbuser` paths) stay with the user.
5. Order on the car once allowed: no-op plugin (G2 rehearsal) → shim with `napp` on the HDD (this prototype's test, by hand)
   → AA process.

## 6. For the parent (docs/ not edited)
- LEDGER B28 ("input handoff … CLOSED — negative within current rules") can gain: emulator-proven design that satisfies it
  through G2 (this file); B30 gains the 3-character directory observation.
- `emu/plugin-notes/plugin-loop.md` §1.1 "observed, not explained": see §1.1 here.
- `emu/ifs/` gained generated specs `m4v-cicapp.json`, `cic-app.json` and `out/cic-app.ifs` (same pattern as the AA image).
- Not touched: `cic-play.py`, `devg-qsm501.c`, sm501 code, `vidsink.py`, `cicaalive-tap.c`, QEMU (no rebuild), port 5277.
