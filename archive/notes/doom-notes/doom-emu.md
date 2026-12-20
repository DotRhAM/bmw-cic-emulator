# Doom in the QEMU emulator (2026-12-18)

Goal: run `out/doomgeneric_cic` (car-proven SH-4 binary, unmodified) + the real WAD inside the emulator, unattended, then with injected iDrive input.
Labels: **proven** = observed in a run log/screenshot here; **inferred**; **untested**. Emulator only; nothing touched the car.

## Answers
- HmiMain is **not** needed (proven): io-display + the car's layermanager with the car's 8-layer cfg + Doom (it registers its own displayable) is enough. Boot to Doom launch ~10 s wall.
- Frame rate (proven, `DOOM stats` in the console logs): `fps=35.0` (Doom's own 35 Hz cap, guest clock), cpu 20-22 %, engine 26 ms, scale 1.5 ms, present ~8 ms avg. The emulated SH-4 is not the bottleneck; the car number (UNKNOWN) is still the car's.
- Colour problem and fix (proven): Doom writes layer pixels as RGBA words (`0xRRGGBBAA`, PROVEN-HW on the car, `dg_scale.c`). The emulator's SM501 driver reads layer surfaces as ARGB words, so the first screenshots were blue/red-swapped. Fix without touching shared files: a **copy** of the driver, `emu/doom/devg-qsm501-doom.c`, with option `rgbaword=1` (layer ARGB8888 surfaces are read as RGBA words; the zero-copy scan-out shortcut is skipped). Same issue as `emu/m4-notes/menu-composition.md` finding 3 (HMI textures), solved there per image; here a driver option because Doom is the only producer. `emulator/guest/drivers/devg-qsm501.c` is untouched.

## Files
- `emu/ifs/mk-doom-spec.py` -> `emu/ifs/doom.json` -> `emu/ifs/out/doom.ifs` (18 MB): m4seed spec minus HmiMain/MTP/coding/flash tools, plus fake-ch4, `etc/doom.sh`, `usr/bin/doomgeneric_cic`, `usr/share/doom/doom2.wad`.
- `emu/doom/` : `doomgeneric_cic` and `doom2.wad` (copied out of `out/` and `private/dumps/hdd-20261217/hbuser/tmp/`; local only, never commit). The image uses the single driver `emulator/guest/drivers/build/devg-qsm501.so` and `emulator/guest/drivers/qsm501.conf` (2026-12-18: the forked driver and `rgbaword=1` were removed; the single driver converts Doom's RGBA canvas per surface type, `m3-notes/host-compositor.md`).
- `emu/m4/etc/doom.sh`: guest script (slogger, io-display, layermanager, fake-ch4 in inject mode, Doom from `/dev/shmem/doom`). It never starts devf-ram and never touches `/dev/fs0p0`; the `/dev/fs0p0` guard line is kept anyway.
- `emulator/guest/fakes/ch4/fake-ch4.c`: new `-I FILE` inject mode (see below). Replay mode unchanged.
- `emulator/runner/doom-run.py`: one-command runner.

## Build and run
```
(cd emulator/guest/fakes/ch4 && ./build.sh)            # only if fake-ch4.c changed
(cd emu/doom && ./build.sh)                 # only if the driver copy changed
(cd emu/ifs && python3 -I mk-doom-spec.py > doom.json && python3 -I mkifs.py doom.json out/doom.ifs)
cd emu/run
python3 doom-run.py                         # A: title + demo screenshots (doom-<tag>-t20/t40/t60/t80.png), ~100 s
python3 doom-run.py --test b                # B: inject click/pad, screenshot diffs, BACK hold quits, ~100 s
python3 doom-run.py --test c --doomargs '-warp 1 -skill 2 -nomonsters'   # C: in game: knob rotation turns view, pad moves, BACK quits
python3 doom-run.py --steps 'wait 25;shot a;inj rot 2;wait 4;shot b'     # free-form; verbs: wait shot inj sh expect
```
Exit code 0 = checks passed. `--replay /etc/ch4.replay` makes the guest replay the knob recording instead of inject mode. Console log: `doom-<tag>-console.log`.

## fake-ch4 inject mode (`-I FILE`)
A thread polls FILE for appended lines (the runner types `echo "cmd" >> /dev/shmem/ch4.in` on the console). Each becomes CH4 messages in the wire format of `docs/CH4-WIRE-FORMAT.md` (prologue `[seq][01] L`, `01 02`, src `E5 01`, FktId BE, `0C 00 07 06 00`, 7-byte payload, `FA DE`), one message per `read()`.
`rot N` (0xC10, one message per detent, absolute position from 0x8000), `press|release|click [ms]` (0xC20 pay[5]=1E), `pad up|right|down|left`, `padr DIR`, `pad0` (0xC20 pay[5]=1D), `keydown|keyup|key|hold NAME [ms]` (0xC20 pay[6] hard key: MENU BACK OPTION RADIO CD NAV TEL), `wait MS`.
Evidence the decoder accepted them: `DOOM input ch4_msgs=.. ch4_bad=0 ch4_resync=0 ev_pad=.. ev_rot=.. ev_hard=..` at exit.

## Results
All proven (runs on 2026-12-18, logs/screenshots in `emu/run/doom-<tag>-*`):

**A, unattended** (`python3 doom-run.py`, tags A1, A2; also `t1`): `doom-A1-t20.png` / `doom-A2-t20.png` are byte-identical (cmp): the Doom II title, colour-correct (red lava, gold logo, yellow id box; red-pixel count 23156, 169 colours). t40/t60/t80 show attract-mode gameplay (`doom-A2-t60.png`: MAP01, "YOU GOT THE SHOTGUN", HUD, red digits). Both runs `ok: true`.
**B, menu input** (`--test b`, tags B1, B2, both `ok: true`): `click` opens the menu over the demo (diff title>menu ~304 000 px), `pad down` moves the skull cursor from "Hurt me plenty" to "Ultra-Violence" (`doom-B1-menu.png` vs `doom-B1-menu_dn.png`), `pad up` returns it (`doom-B2-menu_up.png`). `inj hold BACK 1500` -> Doom log `DOOM exit: BACK long press (frames=701 rc=0)` (B1), `frames=737` (B2). `DOOM input ch4_msgs=7 ch4_bad=0 ch4_resync=0 ev_pad=4 ev_knob=2 ev_hard=1`. (The skull diff is inflated by the demo running behind the menu; the screenshots are the evidence.)
**C, in-game input** (`--test c --doomargs '-warp 1 -skill 2 -nomonsters'`, tags C1, C2, both `ok: true`): idle baseline diff 18 px; after `rot 4` diff 221 504 px (view turned), after `pad up` 243 182 px (player walked); `DOOM exit: BACK long press (frames=547)`; `ev_rot=3 ev_pad=2 ev_hard=1 ch4_bad=0 ch4_resync=0`. Screens `doom-C1-g0/g1/g2/g3.png`.
**M2 regression** for the fake-ch4 change: `emu/ifs/out/m2.ifs` rebuilt, `m2-console.py` rerun: 564 `PCH4` lines identical to the committed `m2-console.log`, 177 messages, 0 resyncs (inject code only runs with `-I`).

Untested: input through the real car ch4 driver with this binary; Doom behaviour on the car's real frame times; the physical BACK hard key wire code is the port's assumption (pay[6]==0x02), unchanged here.

## Caveats
- ENTER/FIRE are one button (`dg_ch4.c`): a click that starts a game blocks Doom in level load for > 600 ms, the release is then read late and the port's long-press rule fires ESC (`ev_esc=1`), opening the menu in game. Seen in a first B draft (menu stayed open, no view change). That is the port's documented 600 ms rule meeting a slow frame, not an emulator fault; the in-game test (C) therefore starts the level with `-warp`.
- Knob rotation maps to LEFT/RIGHT arrows; in the Doom menus those do nothing, so the visible menu proof is the pad (cursor moves) and the click (menu opens), rotation is proven in game. The first 0xC10 only sets the reference position (rot 4 -> ev_rot=3).
- The demo lump prints "Demo is from a different game version" and falls back to the next attract item; the "demo" screenshots show title, credits and a different demo (MAP01 gameplay).
- Timing numbers are guest-clock; QEMU wall speed was not measured.

## Interactive play (2026-12-18, `emulator/runner/doom-play.py`, `keybridge.py`, `cic-play.py`; see also `emu/play-notes/cic-play.md`)
Labels: proven = seen in a run here.
**Play command:** `cd emu/run && ./doom-play.py` (needs python3.14 for the headless Tk fallback only; script re-execs itself). Opens the QEMU cocoa window; type into THAT window (single window; click it once if unfocused). `--headless` = no QEMU window (a small Tk "Doom keys" window is then the capture; script debugging only). `--doomargs "-warp 1 -skill 2 -nomonsters"` skips menus.
**Key map:** arrows pad (diagonals ok); Space/Ctrl FIRE (knob push, auto re-press every 450 guest-ms to dodge the 600 ms long-press ESC); Enter knob click; Esc knob long press (held 700 guest-ms) opens the Doom menu in game; Q/E or ,/. knob rotate -1/+1 (repeat ~11/s); 1 MENU 2 BACK 3 OPTION 4 RADIO 5 CD 6 NAV 7 TEL; Backspace/Delete = BACK held long enough to quit (BACK hold must be 1 s of GUEST time, i.e. ~2.6 s wall at the speed below); F12 quits the emulator. On the title screen, Enter opens the menu AND picks New Game (skill menu appears directly).
**Path (proven):** QEMU-window key -> `cic-keys` QEMU device (patch 0022) -> `D/U <qcode>` lines on a unix socket -> `keybridge.QemuKeySource` -> `Keys` (iDrive semantics, autorepeat folded) -> 2-byte frames (`0x80|down<<6|ev`, `~b0&0x7F`) on a unix socket = QEMU SCIF0 -> guest `/dev/ser2` -> `fake-ch4 -S` -> same CH4 messages as `-I`. Guest console (SCIF1, stdio) is used only at boot.
**Findings:**
- (proven) The car's `devc-sersci` options give SCIF0 an RX trigger of 48 bytes; with 2-byte frames the data only arrives on the model's DR timeout and in practice stalled 5-20 s. The Doom spec now starts scif0 with `-t0,1` (`mk-doom-spec.py`; car image untouched).
- (proven) A blocking `read()` on `/dev/ser2` in fake-ch4 also lagged one frame behind; fake-ch4 now opens it `O_NONBLOCK` and polls every 4 ms. Result: frame seen by fake-ch4 within ~0.1 s of the host send (S8 timeline).
- (proven) B41 burst test: 200 frames (400 bytes) back to back, no gap: guest counter `rx=202 bad=0` (0 lost, incl. 2 stat frames). Not tested above 400 bytes.
- (proven) **Guest runs at about 0.4x wall clock** here (frame log: 14-17 guest-s per 36-42 host-s, ratio 0.38-0.43 with other QEMUs/agents loading the host; 0.13-0.17 while a screendump poll loop ran). Doom itself reports fps=35 in guest time. So everything with a guest-clock threshold (BACK hold 1 s, knob long press 600 ms) is scaled by `Keys.hs()` using a live ratio from the `DOOM f=` lines. Biggest speedup candidates (untested): keep the host quiet (other QEMUs were at 100 % CPU), `-accel tcg,thread=single` is already single; JIT-heavy SH4 MMU paths dominate; a native-code compositor (other agent) will help the 8 ms/frame present.
- Input-to-screen latency: transport to fake-ch4 ~0.1 s wall (proven); end-to-end could not be measured with screendump polling (the polling itself slows the guest to 0.13x: 2-5 s numbers are meaningless). Estimate (inferred): + 1-3 Doom frames at 28 ms guest = 0.1-0.2 s wall at 0.4x.
- Process: an old `doom-play` QEMU (pid 89273) of mine was stale and was killed; no other QEMU was touched.
**Acceptance (proven):** `./doom-play.py --test play` (serial path, headless) ok=true in runs P3 (menu opens title>menu 61060 px, cursor move 2830 px, game starts 255914 px, rotate turns 250k px, move 248k px, BACK quit); `--test winkeys` (cocoa window, QMP `send-key` into the window's input path -> cic-keys -> bridge) back_quit true, all diffs pass (W2). Earlier runs P1/P2 failed only because holds were not scaled for guest speed and the SCIF stalls above.
**Files:** emulator/runner/doom-play.py, emulator/runner/keybridge.py (reusable: `Keys` semantics + sink interface, `SerialSink` CH4 backend, `QemuKeySource`, Tk `KeyWindow`, keymaps; an HMI/MOST backend only needs another sink), emulator/guest/fakes/ch4/fake-ch4.c (`-S dev`, `-M file`), emu/m4/etc/doom.sh (`-S /dev/ser2`, `$CH4OPTS`), emu/ifs/mk-doom-spec.py, emu/qemu-src/hw/sh4/cic-keys.c + meson.build + emu/patches/0022 (+README line). The QEMU binary in emu/qemu-build was rebuilt (shared; contains whatever other patches the tree had).
