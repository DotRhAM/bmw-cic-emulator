# M5: controller input into HmiMain (status 2026-12-18: INJECTION WORKS, HmiMain does NOT yet react)

## Result
Acceptance `python3 emulator/runner/m5-run.py`: menu drawn PASS; rotate FAIL (0 px diff); press FAIL (0 px diff; earlier "pass" counted heartbeat OTF lines, criterion removed). 1/3.
m1-loop 2 passes. m4-run not re-run after the queue change (queue gained 2 NetworkMaster telegrams; untested).

## Delivered (proven, runs m5-run tags 1-3, s*)
- fake-mtp `-i FILE`: polls FILE (appended lines) and queues E5:01 telegrams. Commands: `rot N`, `press|release|click`, `pad up|right|down|left`, `pad0`, `key K`, `hex AA..`, `wait MS`, `at MS CMD`. Log lines `MTP info inject:`.
- emulator/runner/m5-run.py (acceptance only; IFS `emu/ifs/out/m4v-m5.ifs`, rebuilt 2026-12-19 with `firmware/profiles/f13-us/coding.args`, 3/3). Its `--interactive` socket and emu/run/m5-input.py were retired 2026-12-19: drive a running emulator with `emulator/runner/cic-ctl.py` (key/hold/rot/shot/sh/inj, `replay FILE` for captures) against `cic-play.py`.
- Guest has no pipes/grep/tail: use `while read` loops.

## Telegram layouts (from the car: private/captures/cic7331-*.log; all type-2, OpType 0xC, devid 0100 assumed)
- E5:01 0xC10 knob: `01 1D cnt posHi posLo 1E 00`, position absolute (0x8000 = zero, +/- per detent) - car value
- E5:01 0xC20 knob press: `01 1D cnt s 00 1E 01` (s=1 down, 0 up); pad `01 1D cnt s MASK 1D 01` (MASK 01 up 02 right 04 down 08 left) - car values
- E5:01 0xC30 (`01 1D cnt 00`), E5:0F 0xC06 (`01 0A cnt 01`) - car values, meaning untested
- `back` has no established encoding (m5-input maps it to pad left: PROBED, untested).

## Findings on the HmiMain side (proven by memscan/memdump of the live process, labels inferred where noted)
- Consumer is CMainMenuCCSController, fed by proxy CPxyCentralControlSystem (E5.01, also E5.02) and CPxyCCSVirtualFBlock (E5.0F). Property FktIDs (object+0x1c): E5.01 RotaryEncoder 0xC10, PushButton 0xC20, RotaryEncoderConfig 0xC30, DisplayConfig 0xC31; E5.0F State 0xC06, Subscriber 0xC05. Factory list nodes confirm E5.01/02/0F.
- Injected 0xC10 after startup IS parsed: property valid flag (+0x64) goes 0 -> 1 and decoded fields appear (proven). The same telegrams replayed in the startup queue are not (proxy created lazily at first message, after queue delivery).
- But the controller never acts: every 2 s `[CCS] Cannot set configuration: (pu, active, alive)=(1, 0, 1)`. Gate (disassembly 0x08253204): proxy E5.01 state word at proxy+88 must be 2; it stays 0 (proven by dump). State becomes 2 via CSvcBase::onActivationTimer (0x08d174ac) after setActive(1). setActive is called for E5 proxies by CSvcProxyManager::processCentralRegistry (0x08d29014; inferred) when (fb,inst) is found in the NetworkMaster 01.00 registry: 0xA00 Configuration, 0xA01 CentralRegistry (4-byte entries {devid16, fb, inst}); both property objects exist and A01 has listener onCentralRegistryStatus (0x08d29444) registered (proven).
- Tried: MTP REGISTRY_CHANGED resend after startup (no effect); NM 0xA00=01 and 0xA01 (all pairs) injected after startup, and put in the startup queue before the E5 statuses (mkmtpqueue.py): E5.01 proxy+88 still 0. Not determined whether onCentralRegistryStatus runs (its trace is not emitted) or what Configuration value/devid/key semantic is wrong.

## Next steps (untested)
1. Dump the CSvcProxyManager registry map (vptr 0x0922b924+8, registry at +92) after sending 0xA01 to see whether entries land; check 0xA00 value semantics (CPxyNetworkMaster::EConfigurationControl) and the onConfigurationStatus (0x08d29184) preconditions (processCentralRegistry only acts when config state is 1/2).
2. Or set proxy+88 path directly by calling nothing: do NOT patch HmiMain; prefer finding the real trigger.
3. Once active: HmiMain will send RotaryEncoderConfig (0xC30) and expects a CccsState; then `rot`/`click` should reach onCCSRotaryEncoder.

## Update 2 (same day): proxy activation SOLVED; frame reaction still not seen
Corrections to the section above (append per CLAUDE section 8): the "NetworkMaster 01.00" assumption was WRONG. The NM proxy object has fb=02 inst=00 (proven: id bytes at proxy+56..59 = 00 01 02 00; processCentralRegistry reads fb at +58, inst at +59). The "Configuration" payload is the MOST status 0=NotOK 1=NewExt 2=OK (value 2 reaches the processing branch of onConfigurationStatus 0x08d29184; inferred from disassembly, confirmed by effect).
- PROVEN activation recipe (m5-run.py nm_bootstrap): inject to FBlock 02.00 (a) fkt 0xA01 CentralRegistry status, entries {devid16 BE, fb, inst}; (b) fkt 0xA00 status payload `02`. Result: trace `[CSvcBase.setActive] FBlock E5.01 / E5.0F / 10.01 / CF.01 / D1.02 / 05.00 / C9.00 (0,1)`, `[PxyMgr] ConfigStatus=2`, E5.01 proxy+88 == 2. Not in the startup queue (kept out so the M4 boot is unchanged; m4-run with the rebuilt image still draws the menu, 73 KB screenshot).
- After activation HmiMain sends (proven in the fake-mtp log) notification registrations `fkt 0x0001 op0 payload 01 01 00 <fkt16>` for E5.01 C10/C20/C30 and E5.0F C06, and `Set E5.01 0xC30 payload 1D 01 cnt 00 00 00 7F FF 1E` (same as the car capture HMI=>E5:01 0xC30). fake-mtp (with -i) answers C30/C31 with `01 1D cnt 00` exactly as the car does (captures): trace `[CCS] Acknowledged: (h, dconf)=(0x1, 0)` (proven). The C30 Set is sent only after the first E5 message arrives and ~14 s after activation.
- The first controller event reaches the key layer: `Ignoring event while screen is disabled: (curApp, keyCode)=(15, 13)` followed by `CHmiMainMenuL6::controllerEvent: enableScreen(true)` (wake-up semantics, inferred). After that no further rot/click leaves any trace and the frame never changes (diff 0 px on every pair, also with 60 s waits). Not explained: tried priming rot, waits of 4-60 s, echoing the fkt 0x0001 notification registrations as status (no effect: 'notification retry' lines persist for E5.01 C20 and E5.0F C06), periodic C06 not tried.
- Open candidates: (1) the notification-retry lines mean HmiMain still lacks a reply to the notification registration in the correct form (maybe op 0xC with a different payload, or op 0xE/0xF); (2) E5.0F C06 `01 0A cnt 01` must repeat every 2 s (car sends it every ~2 s, 284 lines) to keep "alive"; (3) the display may not repaint (driver side, other agent) - check HmiMain traces for 'screen update' after events; (4) rot position baseline.

## Update 3: notification status replies; repaint check
- fake-mtp (-i) now answers Notification.Set (fkt 0x0001 op0, `01 01 00 <fkt16>`) for E5 with a Status of that function (C10 pos 0x8000, C20 released, C30 `01 1D cnt 00`, E5:0F C06 `01 0A cnt 01`) and repeats C06 every 2 s. Proven: the `notification retry` lines for E5.01 C20 and E5.0F C06 are gone (retries for 10.01, CF.01, D1.02, 05.00, C9.00 remain; those are other FBlocks, not answered).
- Repaint: driver trace (qsm501.log) shows HmiMain keeps flipping surfaces (layer_update_begin / layer_set_surface alternating two surface addresses / layer_update_end, "compose: showing layer 0 directly") during the whole run, so it is not idle; but the menu is logically not responding: OTF shows each controller event produces only `Ignoring event while screen is disabled: (curApp, keyCode)=(15, 13)` (keyCode 13 = press), and the following `CHmiMainMenuL6::controllerEvent: enableScreen(true)` / `[HMISCtrl] enableScreen(1,0,0,1)` (wake). With 60-70 s gaps between events (run t5): click -> enableScreen(true); later rot -> HMI banner + coding dump reprinted (`HMI Build ...`, `CODING FILE ...`) then `Ignoring event while screen is disabled` again; click -> enableScreen(true) again. So the HMI screen is disabled again between events, i.e. something turns the screen off (hypothesis, untested: synthetic IgnitionKey byte0=2 / PowerState values in the queue make HmiMain treat the car as ignition off/standby; try other IgnitionKey 05.00/0x224 values and watch for the screen staying enabled). Screenshot diffs are 0 px in all pairs, consistent with the menu never leaving the disabled/wake cycle. No compositor issue evidenced (no frame change was requested by HmiMain).
- m1-loop 2 passes; m4-run with the rebuilt image still draws the menu (73 KB shot).

## Update 4: ACCEPTANCE 3/3 on the 8-layer image (run tag v1, 2026-12-18)
`cd emu/m4v && ./mkimg.sh m5 coding-nphb` (-> emu/ifs/out/m4v-m5.ifs, includes current fake-mtp) then
`cd emu/run && python3 m5-run.py --ifs ../ifs/out/m4v-m5.ifs --guest 'ksh /etc/m4v.sh' --settle 8`
-> PASS menu drawn / PASS rotate (highlight CD/Multimedia -> Telefon, diff 269385 px incl. the left picture change) / PASS press (diff 30587 px, row pressed state, bbox 525,172..1220,216) = 3/3. Screens: emu/run/m5-menu.png, m5-rot.png, m5-press.png.
Findings:
- (1) HmiMain does NOT restart: same pid and identical 13-thread list before/after the rot event, no crash in slog (proven). The repeated `HMI Build`/`CODING FILE` text is HmiMain re-printing its coding check, not a relaunch.
- (2) The screen enable state comes from the Monitor FBlock: CPxyMonitor proxy = 6F.01 (id word 016fffff), MonitorStatusFront fkt 0x400, MonitorControl 0x410; CPxySystemFunctionPowerMode::CUserMonitorControl = D1.02 fkt 0x432 (all from live property objects, proven). Injecting 6F.01 0x400 status `01` and D1.02 0x432 status `01` (payload PROBED, no capture holds them) gives `[HMISCtrl] status(screen, monitorL, monitorR)=(0,1,0)` -> `enableScreen(1,0,0,0)` -> `m_bScreenEnabled=1` (proven); afterwards events are processed (before it: `Ignoring event while screen is disabled`). 6F.01 must be in the CentralRegistry list (added to nm_bootstrap).
- Sequence that works (m5-run.py nm_bootstrap): NetworkMaster 02.00 0xA01 registry (incl. 6F.01) -> 02.00 0xA00 = 02 -> 6F.01 0x400 = 01 and D1.02 0x432 = 01 -> wait ~25 s (HmiMain sends notification registrations + 0xC30 config; fake-mtp answers with statuses/ack) -> rot / click.
- Rot +1 moved the selection by TWO rows in this run (CD -> Telefon); cause untested (possibly C10 position baseline or 0x8000 status + rot counted separately).
- Gaps vs the request: (3) full replay of capture 05.00/D1.xx statuses and answering the remaining notification registrations (10.01, CF.01, D1.02, 05.00, C9.00) from capture values was NOT done (not needed for 3/3); no capture holds IgnitionKey 0x224 or PowerState 0x430. `back` encoding still unknown. m5-input replay untested.
- m4-run / m1-loop: unchanged by this step (fake-mtp not modified after the last checks; m1-loop 2 and m4-run with m5 image passed earlier).

## Correction 2026-12-18 (review, `emu/review-2026-12-18.md`)
- `back` is known: hard key in `0xC20`, `pay[6]=0x02` (decoded in `out/doom/dg_ch4.c`, seen on the car). `m5-input.py back` = `key 2`; returns from Radio to the pre-press frame (parent run, 4/4).
- `rot 1` moved two rows because fake-mtp kept position 0x8000; the car restarts from HmiMain's C30 start position 0x7FFF. Fixed in fake-mtp.
- The old "press PASS" was the first frame of the Telefon transition (Bitte warten… spinner, then the console starves). Radio press opens the Radio submenu.
