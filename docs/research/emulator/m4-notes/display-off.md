# "Switch off control display" — what it does on the car, why the emulator stayed black, the fix (2026-12-19)

Labels: **proven** = from the car's binaries (carves `analysis/hmimain/HmiMain.elf`, `analysis/cicroot/CicHighEceUsaRoot.elf`) or
a logged emulator run named here; **inferred**; **untested**. Emulator and analysis only; nothing touched the car.
Scratch artefacts: `$TMPDIR/opencode/doff/` (driver `drv.py`, runs `r1` before / `r2` after the fix, tests `t1`..`t4`).

## 1. Symptom
Telephone, pad right twice, Options panel row 1 "Switch off control display", press: the whole frame goes black (0 non-black px)
and nothing brings it back (rotate, press, MENU tried; `emu/run/cic-DOFF-mtplog.txt`).

## 2. What HmiMain does (proven, addresses in HmiMain.elf, GOT base r12 = 0x09260d94)

**Switch off.** `CMainMenuL6Controller::onBtnActionDisplayOff` 0x08228984 calls `HMISCtrl::enableScreen(this, 0, 0, 0, 1)`
(0x08967408; trace `[HMISCtrl] enableScreen(%d, %d, %d, %d)`). enableScreen with bEnable = 0:
1. if `[0x08d5c930()+0x150]` is not 2 or 3: "Show black window" — window `[this+0xc4]` placed over the whole screen
   (0x08ae7a28 set rect 0,0,X_RES,Y_RES; 0x08ae7944 show; 0x08ae5d6c). **The blanking is the HMI's own black window**, no
   layermanager/io-display/driver call and no backlight device access from HmiMain.
2. 5th argument 1: `0x08968f88(this, 0, 0)` = `UserMonitorControl_L.set(0)`: reads the current monitor state (0x08969270) and a
   second property of the same proxy (`[this+0x1d0]+0x6c8`, must be 3..5) and, if the state differs, Sets
   `CPxySystemFunctionPowerMode::CUserMonitorControl` = **D1.02 fkt 0x432, op 0 (Set), payload 1 byte `00`** (property object
   `[this+0x1d0]+0x7c8`, 0x08c78f38). The FBlock/fkt ids are those found from the live proxy objects in emu/m5-notes/input.md.
3. `r = 0x08968f08(this)` = "screen on" = (monitor L state == 1 || monitor R state == 1), read through 0x08969270, which returns
   "not valid" while the property has no confirmed value (0x08d1b26c on the property). If r != 0: the black window is moved to
   (2000, 2000), i.e. off screen. Then `m_bScreenEnabled` (`[this+0xbc+16]`) := r and listeners are told (trace `m_bScreenEnabled=%d`).
   Front monitor state = UserMonitorControl (0x432) alone, unless `[..+0x150] == 4`, where Monitor 6F.01 MonitorStatusFront
   0x400 values 13/14 also make it "unknown" (not this configuration: only `_L` traces appear).

**Status handler.** 0x089690ec (trace `[HMISCtrl] status(screen, monitorL, monitorR)=(%d, %d, %d)`): on a Status of those
properties, screen-on is recomputed; if it differs from m_bScreenEnabled it calls `enableScreen(on, 0, 0, 0)` (no Set). This is
the path that turns the screen on at boot (cic-play's bootstrap injects 6F.01 0x400 = 01 and D1.02 0x432 = 01).

**Wake.** `CHmiMainMenuL6::controllerEvent` 0x0821de14: if `0x0896769c()` (m_bScreenEnabled) is 0, the key code goes through the
table at 0x0821d86c (byte jump table, 49 entries): codes 1, 4-7, 15, 33 and 8-12, 48, 49 wake, all others (2, 3, 13, 14, 16-32,
34-47) are dropped with `Ignoring event while screen is disabled: (curApp, keyCode)=(%d, %d)` (0x0821e194). A wake key calls
`enableScreen(1, 0, 0, 1)` (0x0821e0fe / 0x0821e12e, trace `CHmiMainMenuL6::controllerEvent: enableScreen(true)`), i.e.
`UserMonitorControl_L.set(1)` — and the event is consumed. Rotate is key code 14 (proven in the emulator: `Ignoring ... (3, 14)`
after a rotate), so **rotating does not wake the display; press, pad and hard keys do** (proven for this HmiMain in the
emulator; the user's "any controller input" on the car is consistent except for rotate, untested on the car).

## 3. Who answers on the car (CicHighEceUsaRoot, proven from strings/code, behaviour inferred)
D1.02 SystemFunctionPowerMode is served by Root's `CPPowerStateDevImpl` (`PowerStateDevImpl.HBMOSTDevice`, trace
`CPPowerStateDevImpl: UserMonitorControl = %d`, ref 0x818dcd6). Root's `CPMonitorDevCtrl` is a client of the same property: its
SystemFunction Status handler (0x81ebd92) checks fkt 0x432 and calls `userSwitchOn` (0x82d8354, value 1) / `userSwitchOff`
(0x82d8480, value 0) of a DisplayState FSM (`ConnectedOn_5` <-> `ConnectedOnUserOff_16`), which drives the monitor (backlight)
through a vtable call, and stores "on"/"off" persistently (`CPMonitorDevCtrlCIC: Got persistent user monitor control '%s'!`,
0x81eb234: at start-up "off" leads to userSwitchOff). So on the car: HMI Set 0x432 -> Root keeps the property and answers with
the Status (MOST property semantics; **inferred** — no capture holds D1.02 or 6F traffic, the :7331 trace shows none) -> HMI's
status handler sees the change; Root also switches the CID backlight off/on (inferred).

## 4. Why the emulator never woke (proven, runs r1/r2)
Nothing serves D1.02 in the emulator. The Set 0x432 = 00 went unanswered, the property stayed unconfirmed, 0x08969270 returned
"not valid", so `m_bScreenEnabled` became 0 with the black window up (OTF r1: `Show black window`, `UserMonitorControl_L.set(0)`,
`m_bScreenEnabled=0`). On the wake key `enableScreen(1,0,0,1)` ran (`controllerEvent: enableScreen(true)` in r1) but, the state
still being "not valid", `set(1)` was skipped and the screen-on test failed: black for good. The emulated display hardware is not
involved (no SM501/QEMU change needed).

## 5. Fix (emulator only)
- `emulator/guest/fakes/mtp/fake-mtp.c`: new rule kind `sset FB INST FKTIN FKTOUT PAYLOAD..` = `set` whose value lives for the session only
  (no `CIC-STATE` line, left out of the `-S` file).
- `emulator/guest/fakes/mtp/rules/cic-most.txt`: `stat D1 02 432 01` + `sset D1 02 432 432 P0` — the stand-in for Root's CPPowerStateDevImpl:
  a Set of UserMonitorControl is answered with its Status, Gets/notifications report the current value.
- Not modelled: Root's persistence of the setting across restarts (emulator boots with the display on; cic-play's bootstrap
  reports 01), and the backlight / Monitor 6F.01 status change (the HMI's black window already makes the frame black; the front
  screen state does not read 6F.01 in this configuration).
- Image: `fake-mtp` rebuilt (`emulator/guest/fakes/mtp/build.sh`), default image rebuilt with `sh emulator/image/mkimg-unit.sh` (f13-us ->
  `emu/ifs/out/cic.ifs`; that script now produces the default image, it includes `mk-cic-spec.py`).

After the fix (r2, OTF): `set(0)` -> Status 00 -> `status(...)=(0, 0, 0)`; rotate -> `Ignoring event ... (3, 14)`; press ->
`enableScreen(true)` -> `set(1)` -> Status 01 -> `status(...)=(0, 1, 0)` -> `enableScreen(1,0,0,0)` -> `m_bScreenEnabled=1`,
Telephone page back.

## 6. Test
`cic-play.py --test displayoff` (headless, one boot): TEL, Options row 1, press -> 0 non-black px; rotate -> still black; press ->
Telephone page back (diff = the spinner only); off again; MENU -> main menu; rotate moves one row; mtp.log holds Sets 00/01/00/01
on D1.02 0x432, each answered. Results: 9/9 twice (hmi-fidelity.md section 6); `--test accept` 8/8 and `--test settings` 6/6
afterwards. The test uses fixed waits around the Telephone page (its 'Please wait' spinner never stops, so settle() would hit its cap).

## 7. Car capture that would settle the inferred parts (READ-ONLY, for the user to run later, user present)
On the car, with the :7331 trace / mirror tap running as in car/tools/mirror/notes/live-runbook.md: Telephone > Options > Switch off
control display, wait 5 s, rotate, wait, press. Look for D1.02 0x432 Set/Status pairs (proves Root's answer and its timing) and any
6F.01 0x400/0x410 traffic (backlight path); also whether rotate wakes it on the car. Separately (READ-ONLY, `sloginfo` after the
same sequence) for Root's `CPMonitorDevCtrl: userSwitchOff/On` lines if Root logs to slog. Whether "off" survives an ignition cycle
(Root persistence) can be seen by switching off, ignition off/on with the user present (H8: user's action, not an agent's).
