# HMI fidelity while USING the emulator: Navigation / renderer, Settings that do not stick, menus (2026-12-18)

Labels: **proven** = seen in a run named here (scratch artefacts `$TMPDIR/opencode/hf/`, acceptance artefacts `$TMPDIR/opencode/hf/acc/`),
**inferred**, **untested**. Emulator only; nothing here touched the car.

## 1. "Opening Navigation lags and kills the renderer (yellow lines)"

**Root cause (proven): the driver's VRAM allocator never reused freed space.** `emulator/guest/drivers/devg-qsm501.c` had a bump allocator
("surfaces freed are recycled only at the end"). HmiMain allocates and frees surfaces on every screen change (each image surface
is an alloc pair, the second freed at once; per-screen caches stay). Driver log of one session (`qsm501.log`, scratch `qsm1/qsm2.log`):
after the menu plus one Navigation visit 157 allocs / 77 frees, 17.4 MB live but 9.3 MB of freed space lost, bump pointer at
25.7 of 32 MiB. Navigation's start screen alone allocates ~1.4 MB (a cache of 128x88 spinner frames plus 256x480 pairs).
Cycling NAV/RADIO/CD/TEL/BACK eight times exhausted VRAM; libgf then falls back to client-heap surfaces that neither the host 2D
(patch 0023, VRAM only) nor the texture byte-order handling cover, and the screen showed saturated yellow bars, a blue
"Please wait" frame stuck mid-transition, and the guest at 99 % CPU with the console starved (`cic-S1-cyc1.png`, proven).
That is the user's symptom: Navigation is the screen that eats the most, so it is where it shows first.

**Fix (proven):** first-fit free-list allocator with coalescing (`va_alloc`/`va_free`, mutex; `mem_avail` counts the free list;
log lines carry `top=`). Same scenario, 24 screen transitions: no `out of vram`, peak top 23.9 MB, the top stays constant over
further cycles (cache bounded: 6 more allocs in 8 transitions), menu clean afterwards (`cic-S2-cyc1.png`).

The Navigation screen itself (no map data, as decided) draws cleanly: "Starting navigation system..." with the spinner, in the
green Navigation colour world (`7cd09c` etc. are ResDB.colors entries; the main menu is gold, Navigation green: not a tint bug).
It stays at that screen: no navigation FBlock (50.xx/51.01/52.00/54.00) is served (proxies fail; untested what the car shows
without map media). The black square behind the header icon is the same on every submenu (Radio, Settings): HMI chrome.

## 2. "Saved a value in Settings and it did not stick"

Settings pages (US coding image, proven by screenshots `cic-S2-set0/set1/td0/lu0/toneli.png`):
| page | state in the emulator | why |
|---|---|---|
| Control display > Brightness | slider snapped back after confirming (proven, `br23.png`) | **fixed**, below |
| Time/Date | time `--:--`, formats `-`, date greyed; no edit offered, nothing sent | no time source. HmiMain treats E0.00 as a CAN-gateway FBlock (`Sent ServiceInquiry (fb, fn, canId)=(0xE0, 0x700, 0x367)` / `(0xE0, 0x204, 0x336)` via C9.00 0x201); registering E0.00 and injecting the captured 0x515/0x512 statuses did not fill the page (proven) |
| Language/Units | all `-` | vehicle-side units (inferred same CAN path); OTF also shows `CODING FILE ERROR ... EINHEITEN_WEGSTRECKE, coded Value 0` (synthetic coding) |
| Tone | sliders move but nothing is sent, value snaps back | `CODING FILE ERROR ... AUDIO_SYSTEM_CIC, coded Value 0`; AudioAmplifier 22.02 proxy fails; registering 22.02 created the proxy but still no request (proven) |
| Lighting | empty page | vehicle (CAN) functions, none present |

**Brightness root cause (proven):** HmiMain sends MonitorControl `6F.01 0x410 Set '00 00 VV 80 0F 03'` (VV = signed offset,
0x0C per detent) and draws the slider from OffsetBrightnessFront `6F.01 0x4F0` (1 byte), the function it registers a notification
for. Nothing answered, so the HMI kept its old value. An injected Status `6F.01 0x4F0 24` moved the slider by +3 detents.
**Fix:** fake-mtp rule kind `set FB INST FKTIN FKTOUT PAYLOAD..` (token `Pn` = request byte n): a Set of FKTIN is answered with
Status FKTOUT and the value becomes the `stat` value of FKTOUT (later notifications/Gets report it). `emulator/guest/fakes/mtp/rules/cic-most.txt`:
`stat 6F 01 4F0 00` + `set 6F 01 410 4F0 P2`. The car's monitor answering the Set with 0x4F0 is **inferred** (no 6F traffic in
`private/captures/`).

**Persistence:** within a session the value is held by fake-mtp (the stand-in for the monitor ECU, which owns it on the car).
Across restarts: fake-mtp `-S` prints `CIC-STATE stat 6F 01 4F0 VV` on the console after every change; cic-play keeps those lines in
`emu/run/cic-state/mtp-state.txt` and types them into `/dev/shmem/mtp-state.txt` before `cic.sh`, passed as a second `-R`
(`--fresh` ignores it, `--state FILE` elsewhere; tests use their own file). The HMI's own rw store (`/hbp`, devf-ram) is still
RAM-only: nothing observed so far needs it to persist (untested for HMI-internal settings such as last source).

## 3. Menus with the US English coding (cic.ifs from m4v-cicbase.json, synthetic-usplay)
Main menu (proven, `cic-S2-cyc1.png`): CD/Multimedia, Radio, Telephone, Navigation, Contacts, ConnectedDrive, Vehicle Info,
Settings -- 8 entries, English. Submenus seen: Radio = FM, AM, Satellite radio, Presets, Tone; Settings = Control display,
Time/Date, Language/Units, Tone, Lighting (a real car adds vehicle pages from its ECUs, e.g. door locks, lights, HUD: inferred,
they come over CAN). Empty/inert compared with a car: Navigation (no nav FBlocks), Time/Date, Language/Units, Tone, Lighting
(table above). Not fixed here (not cheap): a time/units source needs the C9.00 ServiceInquiry / E0.00 CAN-gateway model; Tone
needs AUDIO_SYSTEM_CIC coded and an amplifier responder. Other coding errors in the OTF log with value 0 (synthetic coding):
TYPE_OF_FUEL, SPRECHERWAHL1-3, GUIDING_KOMBI_HUD, MODELL, FEATURE_DISPLAY, NAVI_INFO_INSTANCE_ID, ZYLINDERZAHL, ExBox video features.
Car capture that would settle values (READ-ONLY, user present): the coding block files under `/dev/eeprom/Coding/Cod_Master/`
(LEDGER B39), and a MOST trace while changing brightness / units / time format (`private/captures/` method, :7331).

## 4. Tests
`cic-play.py --test nav` (open Navigation from the menu 4x, every frame free of saturated yellow/blue, menu frame after BACK
identical each round, no `out of vram`, HmiMain alive) and `cic-play.py --test settings` (brightness +3, re-open, host state,
restart, value shown). Results: section 5.

## 5. Results (proven; artefacts `$TMPDIR/opencode/hf/acc/`, runner `$TMPDIR/opencode/hf/runall.sh`, cic.ifs rebuilt 2026-12-18 21:0x)
| run | result |
|---|---|
| `cic-play.py --test nav` x2 | 16/16, 16/16: 4 rounds menu -> Navigation -> BACK, 0 garbage-colour pixels in any frame (polled every ~1-2 s for 25 s per round), menu frame after BACK byte-identical in rounds 1-3 to round 0, no `out of vram` (VRAM top 18.0 MB of 32 MiB, 193 allocs / 95 frees), HmiMain alive. (A first attempt scored 11/16 only because `sel_row` was calibrated for the German layout, x>=520; now x>=200, checked on both layouts.) |
| `cic-play.py --test settings` x2 (two boots each) | 6/6, 6/6: slider centre x=561 -> +3 detents x=585 after confirming, 585 after re-opening, host state `stat 6F 01 4F0 24`, 585 after the restart |
| m4v-run on m4v-best.ifs (new driver) | shots 30/45/60 md5 `a83f4fcc9e302da9486103a12b2cbb47` x3 |
| m5-run on m4v-m5.ifs (`--back-cmd 'key 2'`) | 4/4 (back frame diff 0) |
| `cic-play.py --test accept` | 7/8 before the check change, on the new AND on the pre-change image (`cic.ifs` from 20:17, old driver): BACK differs from the pre-press frame by 819 px, all in the right status panel title ('Entertainment details' -> 'Entertainment d...'), i.e. HMI text layout with the US coding image, not the renderer. The check now ignores that title band (x>=840, y<56) and prints both numbers. |
| after the guard change (cic-play adds the -R/-S options only if the image has /etc/cic-most.txt) | accept 8/8, 8/8 (BACK: 0 px outside the title band, 819 px in all); settings 6/6, 6/6 |

**Status-panel title (coordinator question, proven/inferred):** the 819 px are the title text itself: the frame after BACK contains
the ellipsis glyphs ("Entertainment d..."), which only HmiMain's text layout produces (the driver blits glyphs it is given; it cannot
shorten a string). The Radio submenu already shows "Entertainment d..." (its split-screen button narrows the panel title,
`cic-S2-radio.png`), and the main menu keeps that string after BACK; after Navigation via the hard key and BACK the full title stayed
(0 px, S1 run). The same 819 px on the pre-change image (old driver, no patch 0027). So it is HMI layout state, not a driver
redraw/clip issue (inferred that the car does the same; untested on the car). Not changed in the emulator.

## 6. "Switch off control display" left the screen black for good (2026-12-19; full trace in `display-off.md`)
**Root cause (proven):** HmiMain blanks the CID with its own black window and Sets `D1.02 0x432` UserMonitorControl (= 00 off,
01 on); it only changes its screen state when the Status of that property comes back. On the car D1.02 is CicHighEceUsaRoot's
CPPowerStateDevImpl (proven from Root's strings/code; its Status answer inferred), which the emulator does not run, so the Set
went unanswered, the wake path (`enableScreen(1,0,0,1)` on a press/pad/hard key) skipped its Set and the black window stayed.
**Fix:** fake-mtp rule kind `sset` (a `set` kept for the session only) and `stat D1 02 432 01` + `sset D1 02 432 432 P0` in
`emulator/guest/fakes/mtp/rules/cic-most.txt`. Rotate does not wake the display: HmiMain's wake-key table (0x0821d86c) drops key code 14 (proven in
the emulator; untested on the car). Not modelled: Root's persistence of the setting and the backlight / 6F.01 path (display-off.md
section 5). Test `cic-play.py --test displayoff`.

Results (proven; artefacts `$TMPDIR/opencode/doff/t1..t5`; image without the unit bring-up built from `mk-cic-spec.py` into
`$TMPDIR/opencode/doff/cic-nounit.ifs`, because the ephemeral unit's factory boot of the reworked cic-play did not finish in 40 min
on 2026-12-19 11:06-11:46: `mkqnx6fs` ran, then every HDD mount failed with "Corrupted file system detected" — other agent's work in
progress, reported to the coordinator):
| run | result |
|---|---|
| `--test displayoff` (t1, default image 10:53 before the unit rework of cic-play; t3, nounit image) | 9/9, 9/9 |
| `--test accept` (t2, default image 10:53; t5, nounit image) | 8/8, 8/8 |
| `--test settings` (t4, nounit image, two boots) | 6/6; the host state file holds only `stat 6F 01 4F0 24` (no D1.02 line: session only) |
