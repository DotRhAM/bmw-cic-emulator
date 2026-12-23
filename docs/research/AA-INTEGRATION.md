# AA-INTEGRATION — sound, voice button, microphone and calls for native Android Auto

2026-12-23, written without the car and without the owner (nobody could be asked; every decision is recorded here).
Labels: **proven** (file and line, address, or a log of a real run), **inferred**, **untested**. "Emulator" means the car's own HmiMain
(`firmware/profiles/f13-us/data/HmiMain.elf`, B1107-501-1123S Build 46 Rev 76617) run by `cic run`; it has no phone, no amplifier,
no video chip and fakes in place of CicHighEceUsaRoot. Nothing in this document was run on the car.

Scratch material of this work (not in git): `var/aa-int/` (the runner's logs `run1.log` … `run5.log`, the shim attempt in
`shim-attempt/`, the scripts and disassembly in `analysis/`). Lines quoted below as "console" or "shim log" were read from the
running emulator with `cic ctl` and are copied here; the units are gone. Upstream = `third_party/bmw-cic-androidauto` at `dea2e07`.

## 0. Result in one table

| # | Wish | State | Flash write | Main risk |
|---|---|---|---|---|
| 1 | Speech and media through the cable | **not built**: needs code on HmiMain's own thread (section 2). Offered instead, untested: `voice_bt` (the phone keeps its speech on Bluetooth) | none for what is built; one new shim for the real thing | the phone may end the session or stay silent with `voice_bt` |
| 2 | Wheel voice button starts the phone's assistant | **not built** (same reason). Offered instead: `assist_hold` (hold the controller); and a test of the car's own long press (section 6, test 1) | none | none known |
| 3 | Voice input | found out: Android Auto asks the **car** for the microphone and native AA refuses it today (section 3). Using the car's microphone needs the same shim work. Offered instead, untested: `phone_mic` | none | as 1 |
| 4 | Calls: AA stays in front | **built, untested with a phone**: `calls` | none | AA comes back once when the user leaves AA by hand within 4 s of a call change |
| 5 | Extras | `assist_hold`; a host test for the call parser | none | — |

Every new setting is off by default and has its own row on the app's page. The shim is unchanged: `car/platform/build.sh` gives the
same `CicApps.so` as `main` (sha256 `f9dfc01d5838…`, **proven**).

## 1. What upstream does, and what of it this car's build has

Upstream runs inside HmiMain. Its sound and voice code has three parts (**proven**, upstream source):

| Part | Where | How |
|---|---|---|
| Speech out (AA channel 5: navigation, assistant, messages) | `src/libcicaa/aa_mic.h` `voice_thread` | PCM 16 kHz mono to io-audio playback device 0 (`FABNavi`), only while the plugin reports audio connection `0x58` granted |
| Car microphone (AA channel 7) | `aa_mic.h` `mic_thread`, `microphone_dispatch` | io-audio capture device 0 (`FACBMIC`, 4 voices, one is the microphone), held open while AA is shown; needs audio connection `0x2E`, else it delivers zeros (`docs/HALLAZGOS.md` §7 there) |
| Media (channel 4) | `src/aadsp/aadsp.c` + `AAPlugin.cpp:1196-1412` | PCM to a decoder of the audio DSP through `libdspipc`, plus connection `0x80` after renaming an input **inside CicHighEceUsaSecond's memory**, or `0x9A` shared with the CIC's own HDD player |
| The connections | `AAPlugin.cpp:1034-1185`, `:1218-1224` | `BuildConnection(cm+0x6c8, handle, id)` / `RemoveConnection(cm+0x760, …)` of HmiMain's `CPxyConnectionMaster`, by raw address, **queued to HmiMain's ProcUnit thread** (`:918-1020`) |
| Wheel voice button | `AAPlugin.cpp:2193-2292` | the handler slot of `CPxyControlElementsMFL::CPTTButton1`'s vtable is replaced; while AA is shown the press is decoded without telling the car's listeners, and key 84 goes to the phone |

Checked against this car's HmiMain (**proven**, static; `var/aa-int/analysis/chk.py`, `ptt.py`, `sig.py`):

- The build is upstream's profile "B1107-501-1123S (F30 Rev 76617)" (`docs/research/F13-PROFILE.md`). Factory `0x08b9d5b8`, build
  `0x08b9d710`, remove `0x08b9d868`: the 32 bytes at each equal upstream's signatures.
- The factory is `getServiceProxy(FBlock 0x03, instance 0)` plus a cast; it creates nothing (`analysis/fac.dis`). Build writes
  `handle16 id16` with OpType 6 (`analysis/bld.dis`). The car's own HMI sends exactly that: `[HMI=>03:00] 0x053 0x6 - 01 0F 00 BB`,
  answered `[03:00=>HMI] 0x053 0xD` and a table status `0xC03` (`private/captures/cic7331-seq.log`, car recording).
- The voice button: vtable `_ZTVN22CPxyControlElementsMFL11CPTTButton1E` at `0x0920d990`, handler (slot 8) `0x08ba10c8`; upstream's
  generic pattern matches it (valid `0x08d1b120`, decode `0x08ba1658`, notify `0x08b5340c`; value at `this+124`; `analysis/ptt.dis`).
  The vtable is in the writable data segment. The same pattern also matches `CTelephoneButton` (`0x08ba0d64`): that one must never
  be taken.
- The wheel sends `15:02 0x513` with `01` / `00` (car recording); whether that is the voice or the telephone button is still open
  (`LEDGER.md` A18).

Upstream's open issues, read 2026-12-23, against this car (HmiMain 1123S, DSP image 2363004):

| Issue | What | For us |
|---|---|---|
| #144 | **the same HmiMain build and DSP image** (F10, Korea): in BT mode navigation speech lowers the music but is not heard; with "AA Audio" (everything mixed into the audio DSP) both play | the `0x58` + `FABNavi` route is **not** proven on this build; the one route reported working needs the audio DSP writer and the `0x80`/`0x9A` connection |
| #44, #31, #127 | the same symptom on E9x/E60 builds; #44 without BMW voice control or microphone | same conclusion; this car has BMW's voice control (the owner: its button "always wins"), so it is closer to the upstream author's car, where it works. **untested** |
| #125 | freezes after a disconnect, plugin inside HmiMain | naad is its own process; upstream's io-usb restart is left out of our build (`car/apps/aa/build.sh`) |
| #150, #167 | video chip no longer answers Start | already handled: `LEDGER.md` 2026-12-23 02:12 |

## 2. Can a separate process ask for an audio connection? No — and neither can the shim as it is

- The connection master is an HMI proxy (MOST FBlock 03.00 over HmiMain's MTP channel). A second client of that channel, or a home-made
  MoCCA message to CicHighEceUsaSecond, would have to imitate HmiMain towards a process whose death shuts the car down
  (CLAUDE.md H4). Not tried, not proposed.
- io-audio alone does not help: `FABNavi`, `FABSDS` and `FACBMIC` are silent / zeros without the connection
  (`NATIVE-API-RECOVERY.md` §8.9; upstream `HALLAZGOS.md` §7).
- **Attempt, emulator, 2026-12-23 (proven):** a "HMI services" addition to the shim (`var/aa-int/shim-attempt/`): a second RAM object,
  the three connection-master functions and the voice button handler, each called only after a hash of its code matched. Its first
  call of the factory, from the shim's tick, **killed HmiMain**: the emulated unit reset every 57 s (`run1.log`: three
  `CIC-IOC-RESET reason=2 (MtpHmi)`); in a second run with the watchdog off `pidin -p HmiMain` listed no process and the services'
  memory read `beat=1 checked=0`: the first tick, never finished.
- **Cause (proven, disassembly + emulator):** `getServiceProxy` (`0x08d0dcd4`) takes a per-thread object from `0x08d2bf30` and
  dereferences it without a check (`analysis/gsp.dis`). `shim_create` and the framework's `start()` run on thread 4; the boot hook,
  the tick and every page handler run on other threads, different ones each time (shim log of a third run, `pthread_self()`:
  `create 4`, `start 4`, `boot_hook 13`, `tick 12`, `onMainFocus 12`, later `onMainFocus 11`, `onFocus210 11`). So nothing the shim runs
  after `create()` / `start()` is on the thread HmiMain's services belong to. (The shim's README calls its handlers' thread "the
  HMI thread"; for the framework's dispatcher that is right, for HmiMain's ProcUnit it is not.)
- This is why upstream captures the ProcUnit in `create()` (`CurrentPU`, `0x08d5c930` here), finds its executor by scanning the
  object for a vtable, and queues every call through `0x08d5fdac` with a hand-made runnable.

**What the one shim change would have to contain** (not built; a new G2 install and a change of G2b conditions 1 and 4):

1. In `start()` or `create()`, on thread 4: `CurrentPU()` and the executor lookup. This is code of HmiMain called **at every boot
   before telnet is up**, the window CLAUDE.md P2 names as not rescuable. Called on a wrong thread `CurrentPU` runs into an assert.
2. A job queued to that executor on demand: factory, build, remove, reading the connection table (`cm+0x890`).
3. The voice button handler slot (a word of HmiMain's data) and the handler.
4. A second RAM object for the apps' wishes, so the platform's layout stays; nothing of 2 and 3 before an app asks.

Decision: **not tonight.** The first version crashed HmiMain in the emulator; a correct one puts reverse-engineered calls into the
boot window; and on this exact build the speech route it would serve is reported silent (#144). The order that makes sense:
first the car tests of section 6 (they cost nothing), then, if the owner wants the real thing, the shim change developed in the
emulator with the audio ConnectionMaster model switched on (`cm 03 00` in `emulator/guest/fakes/mtp/rules/cic-most.txt`; it is in
no default rule file today) and a recorded `15:02 0x513` to drive the voice button.

## 3. Voice input: whose microphone?

- **proven (code):** libcicaa offers the phone a microphone (AA channel 7, `aa_audio.h` `audio_discovery`), so the phone asks the
  head unit, not itself. naad never calls `cicaa_mic_hold`, so the open is answered "refused" (`aa_mic.h` `microphone_dispatch`:
  `MIC open refused: no AA picture, capture not running`).
- **inferred:** that is why the assistant hears nothing in the car today. No car log with that line exists on the Mac (Logging was off).
- Making the car's microphone work needs connection `0x2E` (section 2). Open besides: this car's coding has `MIC_OVER_MOST`
  among the features that differ from our synthetic set (`LEDGER.md` 2026-12-22; value not looked up here), so whether the
  microphone reaches `FACBMIC` at all on this car is **untested**. Offered instead: `phone_mic = on` leaves the microphone out
  of the offer. What a phone does then (its own microphone, the car's hands-free, or nothing) is **untested** and depends on the phone.

## 4. Calls

- **proven (architecture, `BLUETOOTH-COMBUS-ARCHITECTURE.md` §5–6):** the call is the Combox's (Bluetooth hands-free); its sound never
  passes the CIC's PCM devices. naad has nothing to do with it and changes nothing of it.
- **inferred:** the HMI opens its call page or popup, the app's page loses the focus, the picture goes. Upstream saw on a B1107
  build that after hanging up the AA page was in front again without a focus event (`AAPlugin.cpp:327`).
- **Built:** `calls = on`. libcicaa offers the phone-status service (channel 8, `car/apps/aa/phone-status.patch`); the phone reports
  its calls; only the state is read (number and name are neither kept nor logged: `tests/test_aa_phone_status.py`). naad
  (`call_return`): a focus lost within 4 s of a change of the call state was lost to the call; 1.5 s later AA asks to come back
  through the platform's existing `open_req` (the path the rear-view camera uses, car-proven for the camera), twice at most per
  change. A focus lost at any other time (MENU, a hard key) is respected. The camera still wins (the supervisor refuses).
- The call can always be answered and ended: the wheel's telephone button and the HMI are untouched, MENU and TEL leave AA, and
  Android Auto shows its own call screen.
- **untested:** whether a phone sends the status at all; the message layout is from the open descriptions of the protocol
  (state 1 in a call, 2 on hold, 3 ended, 4 ringing); whether HmiMain accepts the page change during its call popup.

## 5. What was built

| File | Change |
|---|---|
| `car/apps/aa/naad.c` | keys `calls`, `voice_bt`, `phone_mic`, `assist_hold` (naa.conf and the page); `call_return`; the held controller |
| `car/apps/aa/phone-status.patch` | libcicaa: phone-status service, `cicaa_call()` |
| `car/apps/aa/audio-offer.patch` | libcicaa: `speech.off` / `mic.off` in the app directory leave channel 5 / 7 out of the offer |
| `car/apps/aa/build.sh`, `naa.conf` | the two patches; the keys documented |
| `tests/test_aa_phone_status.py` | the call parser compiled for the host, 8 messages; no phone-status message reaches a log |

`voice_bt = on`: no speech output is offered, the system-sound output stays (a phone ends the session when no output at all is
offered: upstream, `aa_audio.h` v17). Media is not offered either (as before), and music arrives over Bluetooth on this car
(`LEDGER.md` 2026-12-22, proven). **inferred:** speech then takes the same way. **untested.**

`assist_hold = on`: the controller's push is sent as a click at its release; held 0.7 s it is key 84 (what upstream sends for
the voice button, car-tested there) and the release is dropped.

Tested (real results):

- `sh car/apps/aa/build.sh`, `sh car/platform/build.sh`: ok, audits PASS. `cic test audits`: 83/83. `git diff --check`: clean.
- `python -m unittest tests.test_aa_phone_status`: 2 tests OK.
- Emulator, car's coding, an image with the current shim (fifth run; console and screenshots): the page shows the four new rows before the first Open;
  `calls` and `voice_bt` changed from the page are stored through `naad --set`; after Open `phonestatus.on` / `speech.off` exist as
  set; push released after 0.2 s: `KEY 8 -> android 23 click`; released after 2 s: `KEY 8 held -> the phone's assistant`, no click.
- Not tested anywhere: everything that needs a phone (the call state, the offer without speech or microphone, key 84 on this phone).

Found on the way: `var/images/mycar-apps.ifs` and `cic-apps.ifs` are older than the 16-slot shim (with the first, the fourth run:
`cicprobe apps` read `focus=2` for the app on screen and naad got no key); `cic test aa-conf` / `aa-ui` still expect the removed Screen setting; `cic ctl key --hold`
does not hold a key in the emulator, `cic ctl inj press` … `inj release` does.

## 6. In the car

One switch at a time, phone on the cable, Bluetooth paired as today, Logging on (the app's page) for every test; afterwards
`logs/naad.log` and `logs/cicaa.log` in `/mnt/hbuser/cicapps/apps/aa/`. Install: `cic car install aa` (hard disk only).
Every switch is on the page CD/Multimedia → Apps → Android Auto and takes effect at the next phone connection unless noted.

| # | Do | Should happen | If not | Read |
|---|---|---|---|---|
| 1 | Nothing installed or switched. AA on screen. Hold the wheel's voice button for 3 to 4 s (a short press is BMW's) | the phone's assistant starts through the car's hands-free, if this car's Combox has that function (**untested**, not looked up for this software) | nothing lost; go on | — |
| 2 | "Hold knob: assistant" On (at once). Push the controller short, then hold it 1 s | short: a click as before, at the release; held: the assistant opens on the phone's picture (it will not hear you yet, see 5) | Off again | naad.log: `KEY 8 held` |
| 3 | "Stay on in calls" On, reconnect the phone. Have somebody call; answer with the wheel; hang up | cicaa.log shows `AA phone status: call state 4`, then `1`, then `0`; when the CIC's call page covers AA, AA is back about 2 s later; the call works as always | no `call state` line: the phone does not report, switch Off. AA does not come back: note what the screen showed. The session ends at connect: switch Off | cicaa.log `phone status`, naad.log `call:` |
| 4 | "Voice via Bluetooth" On, reconnect. The car's source: the phone's Bluetooth audio. Start a route, or have a message read out | the voice comes out of the speakers like the music | silent, or the phone ends the session ("no audio playback"): switch Off, reconnect | cicaa.log: no `AA channel 5 opened` |
| 5 | "Mic of the phone" On, reconnect. Start the assistant (2) and speak | it hears you through the phone's own or the car's hands-free microphone | it hears nothing or the session ends: switch Off | cicaa.log: no `MIC open` |

None of these touches the car's audio connections, telephone or voice control: the riskiest outcome is an Android Auto
session that does not start until the switch is off again. If Android Auto misbehaves in any way: Status app → Android Auto Off.

## 7. Open, for the owner to decide

- The shim change of section 2 (speech, microphone, voice button the real way): wanted? It is a flash write and a rule change.
- Media through the cable: upstream's way writes into CicHighEceUsaSecond's memory or shares the HDD player's decoder. Not proposed.
- Reading HmiMain's trace port `:7331` in the car would show calls, the voice button and the audio connections without any hook,
  but it has one reader, and what HmiMain does when that reader stalls is unknown. Not proposed before that is known.
