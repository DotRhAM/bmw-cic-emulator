# Emulation and the dev loop — what we can test without the car

**Date:** 2026-12-15, updated 2026-12-17   **Status:** live
**Scope:** how we run and test code without the unit: the QEMU emulator of the
CIC's own QNX (§1a) and the host-side fake harnesses (§2–§4). Hardware-only
questions are listed in §7.

**TL;DR**
- **The car's own QNX 6.3.2 kernel and binaries boot under QEMU** (PROVEN-STATIC,
  2026-12-17): procnto-instr from `fs0p2`, the car's `libc`, `devc-sersci`, `ksh`,
  `pidin`. `uname -a` gives `QNX l6target 6.3.2 2009/10/30-15:33:18EDT HB_SH7785 shle`.
  10/10 clean boots. See §1a.
- It shows graphics: the car's `io-display` and `libgf` draw to a 1280×480 window through our
  SM501 driver (M3a). There is no USB, DSP, MOST or HDD yet, and RAM is 128 MB against the
  car's 428 MB.
- The host harnesses (§2–§4) remain the fast loop for protocol and UI logic.
- Anything that needs hardware answering back still needs the car (§7).

**Read this if** you want to run or test code without the car.  **Skip it if** you
are working on a live-car probe.

---

## 1. Can we run QNX locally? Yes, under QEMU — see §1a

> **Correction 2026-12-17:** this section originally answered "No". The QEMU row
> below said full-system SH4 + QNX was "not feasible". That is wrong: we boot the
> car's own kernel on a patched QEMU with our own startup program (§1a). The x86
> row is **not re-verified**: the x86 target may sit inside the Momentics installer
> rather than as a plain tree (LEDGER B36).

| candidate | verdict | evidence |
|---|---|---|
| QNX x86 emulator (IDEmu, the Momantics IDE target CFW used) | **not available** | `third_party/downloads/qnx632-sdk` contains no emulator artefacts (`find -iname '*idemu*' -o -iname '*qemu*' -o -iname '*emul*'` → nothing) |
| x86 QNX target libraries (prerequisite for IDEmu) | **absent** | `third_party/downloads/qnx632-sdk/target/qnx6/` contains only `shle` (SH little-endian) and `usr`. There is no `x86` target tree, so we cannot even cross-build a QNX-x86 binary to feed an emulator |
| QEMU full-system SH4 + QNX | **works (corrected 2026-12-17)** | The board is not modelled, but QNX needs very little of it: CPU, MMU, interrupt controller, timer and serial port. We added an SH7785 personality to QEMU's `r2d` machine, wrote our own startup program, and built the boot image with our own builder. §1a |
| QEMU user-mode SH4 | **no value** | it emulates *Linux* syscalls for SH4; QNX 6.3.2 has a different syscall ABI, so our binaries would not run |

Note the CFW README is careful about this and we should be too: it repeatedly
says "emulated QNX OK, car pending". Their emulator was the IDE's, obtained with
Momantics — we only have the extracted SDK, so that path is closed to us.

**Consequence (corrected 2026-12-17):** we *can* validate QNX kernel/OS semantics
locally, against the car's own kernel and libc. We cannot validate Harman hardware
behaviour (§7).

---

## 1a. The QEMU emulator (`emu/`), status 2026-12-17

Everything lives in `emu/`: local only, never committed, because it contains
binaries copied out of the car. `emu/README.md` is the map.

### What runs (PROVEN-STATIC: reproduced on the Mac, logs in `emu/run/`)

| layer | what we use | evidence |
|---|---|---|
| CPU/board | QEMU 11.1.4 `qemu-system-sh4 -M r2d -cpu sh7785` with patches 0001–0009 (`emu/patches/README.md`): SH7785 interrupt controller at `0xFFD40000`, timer unit 0 interrupt code `0x580`, serial ports 0 and 1 at `0xFFEA0000`/`0xFFEB0000`, peripheral clock 49.5 MHz, RAM 128 MB at `0x08000000` | `emu/m1-notes/qemu-sh7785.md` |
| startup | our own `startup-qemu-r2d` (`emu/startup/`), linked against the SDK's `libstartup.a`. Its 19 callouts are byte-copies of the car's | `verify_callouts_sh7785.py`: all IDENTICAL |
| syspage | matches the live car's `pidin syspage` for qtime (`CPS 00bcd3d8`, rate `80808080/-15`, interrupt `8204`), CPU (`SH7785`, 594 MHz) and the interrupt table (`cpu_intr_base 0x600`, EOI genflags `0x1000`) | `private/captures/syspage-20261217/syspage.txt` |
| boot image | `emu/ifs/mkifs.py`, our own builder written from the public `sys/image.h`. It rebuilds the car's `fs0p2` boot image byte-identically, apart from padding and checksum (`emu/ifs/test_roundtrip.sh`) | `emu/ifs/README.md` |
| kernel | the car's `procnto-instr`, unmodified, from `fs0p2` | — |
| userland | the car's `libc.so.2`, `devc-sersci` (run with the car's exact arguments), `ksh`, `echo`, `uname`, `pidin` | `emu/ifs/m1.json` |

Console: serial port 1, the same port and settings as the car's debug port. `pidin`
shows procnto, `devc-sersci`, `ksh`.

Stability: 10 sequential boots, each running `uname -a`, `pidin info` and `pidin`,
with 0 resets and 0 hangs (`emu/run/m1-loop.py 10 -j 1`, rerun by the parent session).

### Rebuild and run (R9)

```sh
cd emu
(cd qemu-build && ninja)                              # patched QEMU
startup/build.sh                                      # startup program, SDK container; verifies the callouts
(cd ifs && python3 -I mkifs.py m1.json out/m1.ifs -v) # boot image
(cd run && python3 m1-console.py)                     # boot, type commands slowly, log to m1-console.log
(cd run && python3 m1-loop.py 10 -j 1)                # stability table
```

### QEMU bugs we found and fixed (PROVEN-STATIC; each one is a patch)

| patch | bug | symptom |
|---|---|---|
| 0008 | the UTLB replacement counter could reach the wired boundary, overwriting procnto's wired cpupage entry (UTLB 62) | every user process crashed at `0x7bff0000` |
| 0008 | the SH7785 serial port's transmit interrupt followed the enable bit, not "enable and transmit FIFO empty" | about 1.1 million interrupts in 14 s |
| 0009 | `ocbp`/`ocbwb` were no-ops; procnto relies on `ocbp` taking the TLB miss before it reads a faulting user instruction | random guest reset while `pidin` ran |
| 0009 | race between the serial port's transmit-empty timer and the guest clearing the flag | startup hung printing its banner (12 of 30 boots with 10 running at once) |
| 0011–0017 | SH7785 manual audit: SCIF RXI/BRI order, SSI bits, SIOF/PCIC5 vectors, TMU reset values, INTC levels and read-back, SCIF FIFO 64 / RTRG / regs (`emu/m1-notes/sh7785-manual-audit.md`) | none visible: car values agree with the manual |
| 0018, 0020 | second 128 MB RAM bank; SM501 VRAM 8 → 32 MB | capacity |
| 0019 | `movua.l` across a page aborted QEMU | HmiMain killed QEMU |
| 0021 | the RTE delay-slot fetch was evaluated with user-mode SR.MD although it runs privileged, giving an instruction address error when the kernel page was not in QEMU's TLB | rare `SIGSEGV code=2 fltno=6` in any process (seen in layermanager). Reproduced 4/4 with forced TLB flushes; fixed 4/4 + 32/32 + parent 12/12 |

Full traces: `emu/m1-notes/user-mode.md`, `emu/m1-notes/stability.md`. One failure
was not a QEMU bug: the kernel shut down after its first timer tick (`Shutdown
S/C/F=0/0/96`) until our startup set `cpu_intr_base 0x600` and EOI genflags
`0x1000`. Those are the car's values (`emu/m1-notes/kernel-boot.md`).

### M2: our own binaries and a fake `ch4` (PROVEN-STATIC, 2026-12-17)

- Programs built with the SDK container (`emu/m2/build.sh`) run on the emulator
  (`hello`, `emu/run/m2-console.log`).
- `emu/fakes/ch4/fake-ch4.c` is our resource manager. It serves
  `/dev/ipc/ioc/ch4` and `/dev/ipc/onoff` and replays a `p_ch4 --hexall`
  recording.
  - One recorded read is returned as one `read()`.
  - Blocking reads, non-blocking reads and `select` work.
  - It answers the devctls listed in `docs/INPUT-OWNERSHIP.md`.
- **Acceptance:** the project's unmodified `out/p_ch4`, reading the fake live for
  20 s on the emulator, decoded 177 messages with 0 resyncs. 22 were input events,
  16 of them knob rotations.
  - Its 279 decoded lines are identical to `p_ch4 --replay
    tests/ch4/hex-knob-20261216.out` built natively on the Mac. The parent session
    reran this with its own host build.
  - Run it with `cd emu/run && python3 m2-console.py && python3 m2-compare.py
    m2-console.log <host-replay.txt>`.
- **What this proves:** the emulator delivers the recorded bytes with the recorded
  read boundaries, and our parser behaves the same on SH4 as on x86. It does
  **not** re-check the framing against the car; the car checks are A2 and D12.
- Fake versus real driver, item by item: `emu/m2-notes/ch4-fake.md`.

### M3a: display through the car's own graphics stack (PROVEN-STATIC, 2026-12-18)

- QEMU's `r2d` SM501 (VRAM 8 MB at `0x10000000`) is shown in a window. Cocoa, VNC and headless
  QMP `screendump` all work; the build flags are in `emu/qemu-build/BUILD-NOTES.md`.
- The **car's own** `io-display`, `libgf.so.1` and `libffb.so.2` run unmodified, with
  `emu/m3/devg-qsm501.c`, a display driver **we wrote** for the SM501.
  - **The SDK's `devg-smi5xx.so` cannot be used.** It is the older 6.3.0SP1 Photon-era driver ABI.
    The car's io-display rejects it ("graphics driver does not support required functionality"):
    it requires `miscfuncs` slot +60 (`attach_external`), which smi5xx lacks.
  - Our driver follows the car's driver tables, which we recovered from `devg-carmine.so`.
- A `libgf` client of ours (`emu/m3/m3gf.c`) drew 1280×480 ARGB8888 at 60 Hz. The automatic
  44-point pixel check on the screendump passed 5/5 for the subagent and 5/5 for the parent session.
  Run it with `cd emu/run && python3 m3-run.py --runs 5 --shell-check`.
- QEMU fix: patch 0010. A frame buffer the guest placed beyond VRAM crashed QEMU.
- Notes, driver slot maps and the libgf call trace: `emu/m3-notes/sm501.md`.
- **Limits:** our driver exposes **1 layer**. The car's `layermanager.cfg` (`graphicChip=CARMINE`)
  orders 8 layers with blending and chroma key, so running the car's layermanager (M3b) is at risk
  (B38). The SM501 model has no IRQ or vsync, no overlay planes and only part of the 2D engine.

### M3b: the car's layermanager, 256 MB RAM, fake MTP server (PROVEN-STATIC, 2026-12-18)

- **The car's own `layermanager`** (from the `fs0p2` boot image) runs on our one-layer SM501 driver.
  - Our client registers displayable 301 through the car's client library
    (`libproject_qnxapp_collect_srvlayermanager_client.so`) and our `out/gfx` lmgr code. It draws
    into its VFB and calls `lmgrUpdateVfb` and `lmgrShowDisplayables`.
  - The 44-point pixel check on the screendump passed 3/3 for the subagent and 3/3 for the parent
    session on the 256 MB build. Run it with `cd emu/run && python3 m3b-run.py --runs 3`.
  - What it needed from us: `layersOrder=-0,0` and `disableBackground=1` (the last layer in the order
    is treated as the background); the 630SP2 `alloc_layer_surface` argument order recovered from
    `devg-carmine.so`; and room in VRAM for two VFBs plus a canvas.
  - Details: `emu/m3-notes/layermanager.md`.
- **RAM is 256 MB in two banks:** `0x08000000` and `0x14000000`, 128 MB each (patch 0018 replaces
  r2d's unused CF/IDE).
  - `pidin info`: `FreeMem:253Mb/256Mb`.
  - `emu/run/mem-run.py 200`: 200 MB written and read back, no errors, 100 chunks in bank 2.
  - The image entry point now depends on the startup program's size, so runners read it from the
    image (`emu/run/ifsentry.py`).
- **`emu/fakes/mtp/fake-mtp.c`** serves `mtp00-in` and `mtp00-out` per `emu/m4-notes/mtp-protocol.md`.
  It passes 3/3 for the subagent and 1/1 for the parent, **against our own test client only**: same
  spec, so a shared misreading would not show. Its behaviour with the real HmiMain is UNTESTED.
  Run it with `python3 emu/run/m4mtp-run.py -n 3`.

### M4: the car's HmiMain boots and draws its main menu (PROVEN-STATIC, 2026-12-18)

- The car's own `HmiMain` (`CIC_L6_1107_Release B1107-501-1123S Build 46 Rev 76617`, from the second
  ImageFS in `fs0p2`) runs for 60+ s in a 46.7 MB boot image (`emu/ifs/mk-m4-spec.py`). It runs with
  the car's io-display, libgf and layermanager plus our fakes: MTP, a trace agent and `/dev/eeprom`.
  - It registers displayable 256 with the layermanager, connects to `fake-mtp`, and exchanges
    heartbeats. The parent session reproduced this:
    `cd emu/run && python3 m4-run.py --otf --eep --mtpargs='-q /etc/mtp-queue.txt' --secs 60`.
  - **The fake MTP protocol holds against the real program.** HmiMain registers function blocks
    `0x10`, `0xCF`, `0xCA`, answers every heartbeat, and parses replayed car MOST telegrams
    converted from `private/captures/cic7331-*.log`.
  - `emu/fakes/otf/fake-otf.c` serves `/dev/BMWOTFagent`, which gives HmiMain's full internal trace.
    That trace is the main debugging channel; `emu/run/otftxt.py` decodes it.
  - QEMU fix: patch 0019. A `movua.l` crossing a page aborted QEMU.
- **Coding is synthetic** (B39): only BAUREIHE=F13 and PRODUKTLINIE=l6_w are set, from HmiMain's own
  feature table, and the rest is zero. `fs0p1` holds EQ presets, not coding; the parent session
  checked this. Real coding is served live by the car's `/dev/eeprom`.
- **The main menu renders**: `Hauptmenü` with Radio, Fahrzeuginfo and Einstellungen, plus the
  controller graphic (`emu/run/m4-screen.png`). The frame is stable from 30 s to 60 s, and the
  parent session's rerun produced a byte-identical frame. Run it with
  `cd emu/run && python3 m4-run.py --secs 70 --shots 30,60 --otf --eep --mtpargs='-q /etc/mtp-queue.txt'`.
  - The slog shows `lmgrShowDisplayables … enable cid 256 on display 0` about 10 s after launch.
  - It took three MOST status telegrams from `fake-mtp`, each with its FktID read from HmiMain's live
    heap:
    - IgnitionKey `05.00/0x224` (16 bytes)
    - PowerState `D1.02/0x430` (byte0=3)
    - EarlyVideoApplicationStatus `D9.01/0x200` (byte0=2, "stopped"). Without it, painting stays
      held forever.
  - **These payloads were probed against HmiMain's reaction, not recorded on the car.** None of the
    three appear in `private/captures/cic7331-*.log`.
- **Rendering is wrong where layers meet.** Yellow outlines, a black left third and flat blue appear
  where the car blends or colour-keys layers; geometry and text are right. The cause (INFERRED) is our
  one-layer driver ignoring alpha and chroma key (B38).
- German, three entries and `--:--` for the clock are consistent with zero coding and no time source
  (INFERRED, B39).
- `SVC_DeviceIsInactive` still logs every ~10 s; the source is not identified and nothing visible
  depends on it.
- **Update 2026-12-18 (`emu/m4-notes/menu-composition.md`):**
  - **The left picture needs the car's own 8-layer display setup (PROVEN):** the car's
    `layermanager.cfg` plus `qsm501.conf layers=8`. With the 1-layer setup the left third is black.
  - **Main-menu entries come from coding, not MOST or plugins (PROVEN):** we extracted HmiMain's
    coding-feature table (630 features).
    - Our zero coding gives Radio, Fahrzeuginfo and Einstellungen.
    - `NAVI_VARIANTE=ece` plus `PHONE_TYPE=combox` adds Telefon and Navigation. Those two values are
      assumptions, not this car's coding (B39).
  - **Driver: HmiMain uses per-pixel source-alpha layer blending (`mode=0x10102`).** Honouring it gives
    the real dark theme.
  - **Open:** the yellow artefacts were removed only by reading the colour bytes in a different order,
    with no root cause yet. The tint is nondeterministic (orange vs teal). The translucent selection
    overlay renders black. All three are being worked on.
  - **Correction 2026-12-18:** our coding generator (`emu/m4v/mkcoding_v.py`) wrote `value & mask`,
    but HmiMain compares `(byte & mask) >> ctz(mask)` (`0x08907e14`, PROVEN by the Fable review).
    Every feature whose field does not start at bit 0 was written wrong, so "enable all" set about
    53 features, not 401. The results above for NAVI_VARIANTE and PHONE_TYPE stand (they start at
    bit 0); any "feature X has no effect" conclusion is VOID until rerun. Fixed and checked:
    shift-0 output is byte-identical, and `--active` now yields 38 distinct byte values (it was 3).
  - **FSC (INFERRED, review §7):** HmiMain opens no FSC file. Root/Second own the store, and HmiMain
    receives an SWT activation list over MOST (`CPxySystemFunctionSWTActivationList`) that gates
    BMW Apps, Arabic and map-activation popups. Not a main-menu gate. Staging the car's FSC files
    would have no effect; the faithful route is a fake-mtp status telegram.
- **Update 2026-12-18 (later): the main menu renders correctly and deterministically (PROVEN-STATIC).**
  - `emu/run/m4v-screen.png` shows the left artwork, the chrome knob, white labels, and the orange
    selection frame on **CD/Multimedia**. That is the selected row the earlier frames showed as black.
  - Seven runs gave byte-identical frames (md5 `a83f4fcc…`): six by the agent, and one by the parent
    session from a fresh build. Run it with: `cd emu/m4v && ./mkimg.sh best coding-nphb && cd ../run &&
    python3 m4v-run.py --ifs ../ifs/out/m4v-best.ifs --script 'ksh /etc/m4v.sh' --secs 60 --shots 45
    --otf --eep --mtpargs='-q /etc/mtp-queue.txt'`.
  - Root causes, fixed in the single driver `emu/m3/devg-qsm501.c` (`emu/m4-notes/menu-composition.md`):
    1. Two pixel layouts in one layer. HmiMain CPU-fills its image surfaces (`sflags 0x02000000`) in
       A,B,G,R order, while libgf/libffb draw ARGB words. The blit path now converts textures
       per blit. This replaces the earlier `argbword` reinterpretation, which is removed.
    2. libffb's alpha lane and planemask are wrong in blend mode. HmiMain draws translucent objects in
       two passes (planemask `ff000000`, then `00ffffff`), and text with an alpha map. The driver now
       computes the alpha pass itself.
  - The orange/teal nondeterminism no longer reproduces; it is INFERRED to have been the mixed
    layouts read red/blue-swapped.
  - Still not handled (not seen in the main menu): scaled blits with the two-pass planemask,
    polylines and polygons with alpha, and blend modes whose factors differ per lane.
- Log: `emu/m4-notes/hmimain-boot.md`.

### M5: iDrive input drives the real HMI (PROVEN-STATIC, 2026-12-18)

- Rotate moves the highlight (CD/Multimedia → Telefon); the left picture, the knob icon and the
  accent colour switch to the phone context. Press puts the row in its pressed state. Acceptance
  is 3/3 for the agent and was reproduced by the parent with identical pixel counts. Run it with:
  `cd emu/m4v && ./mkimg.sh m5 coding-nphb && cd ../run && nohup python3 m5-run.py --ifs
  ../ifs/out/m4v-m5.ifs --guest 'ksh /etc/m4v.sh' --settle 8`. Screens: `emu/run/m5-{menu,rot,press}.png`.
- Input reaches HmiMain over MTP, as on the car (it has no `/dev/ipc` fds), as MOST E5.01 telegrams
  with real payloads from the car captures:
  - rotary `0xC10`: `01 1D cnt posHi posLo 1E 00`, absolute position, 0x8000 = 0
  - push `0xC20`: `01 1D cnt s 00 1E 01`
  - pad `0xC20` with a direction mask
- What it takes to accept input (proven from live proxy objects and the trace; `emu/m5-notes/input.md`):
  1. NetworkMaster **02.00**: CentralRegistry `0xA01` (entries `{devid16, fb, inst}`), then
     Configuration `0xA00` = `02` (OK). This activates the E5.01 CentralControlSystem proxy and others.
  2. Answer HmiMain's notification registrations with the function's current status (MOST semantics).
     Its C30 config handshake matches the car capture byte for byte.
  3. Screen enable comes from the Monitor function block: `6F.01 0x400` MonitorStatusFront and
     `D1.02 0x432` UserMonitorControl, both `01` (**probed value**). Without them, every event only
     wakes the screen and is swallowed.
- Gaps: `rot 1` moves two rows (position baseline untested).
- **Correction 2026-12-18:** the `back` encoding was already known. It is a hard key in `0xC20`
  (`pay[4]=pay[5]=0`, `pay[3]` = state, `pay[6]` = code; MENU 01, BACK 02, OPTION 04, RADIO 08, CD 10,
  NAV 20, TEL 40), decoded in `out/doom/dg_ch4.c` and seen on the car (`private/captures/bench/20261217T072639Z-doom-v5/doom.out`:
  `BACK down/up`). `emu/run/m5-input.py` maps `back` to code 02; its effect in the emulator is not yet verified by the parent.
  Capture replay is untested. Notification registrations for 10.01, CF.01, D1.02, 05.00 and C9.00
  are unanswered.

**Review 2026-12-18 (Fable, `emu/review-2026-12-18.md`); corrections to the M5 text above:**
- **Rotation is fixed.** HmiMain's `0xC30` config carries start position `0x7FFF`, and the car's
  controller restarts counting from it (PROVEN in `cic7331-run.log`/`km.log`). fake-mtp kept `0x8000`,
  so one detent moved two rows. With fake-mtp fixed, one detent moves exactly one row.
- **Correction: "press puts the row in its pressed state" was wrong.** The old press check passed on
  the first frame of the Telefon transition. After that, HmiMain draws a "Bitte warten…" spinner
  forever and the guest console stops answering (B43). Pressing **Radio** opens its submenu (FM, AM,
  Gespeicherte Sender, Klang).
- **Back works.** It is hard key code `0x02` (see the correction above). In the current test it returns
  to a frame pixel-identical to the one before the press.
- **The test checks more now.** `m5-run.py` requires the highlight to move by exactly one row and has
  an optional Back step. The parent session's run gave 4/4: menu; row 0 → 1; Radio submenu opens;
  Back returns with 0 px diff. Run it with: `cd emu/run && python3 m5-run.py --ifs ../ifs/out/m4v-m5.ifs
  --guest 'ksh /etc/m4v.sh' --settle 25 --back-cmd 'key 2'`.
- **The plugin loader runs** (B42).
- **Correction to the US coding round below:** every `cod-*` screenshot before the `rvus` run used a stale
  driver snapshot from before the alpha fixes, hence the dark top row. With the current driver
  (`./run.sh rvus`), CD/Multimedia has a white label. The entry-gate conclusions are not re-proven
  under the new driver (inferred to hold).
- **Safety:** the guest scripts `m4.sh`, `m4v.sh` and `m4seed.sh` erase `/dev/fs0p0`, which in the
  emulator is the RAM flash created by devf-ram. They now abort if that device already exists when
  they start. On the car, `/dev/fs0p0` is the boot loader.

**Android Auto, first probe (2026-12-18, `emu/aa-notes/aa-probe.md`).**
- The unmodified AAPlugin 1.1.2, built with our SDK (gcc 3.3.5, the same compiler as upstream),
  loads into the car's HmiMain with the full stack running. It logs `Found plugin: AAPlugin` and
  `OK: AAPlugin (0)`.
- `hmi_profile.txt` = `B1107-501-1123S (F30 Rev 76617)`. The D26 fingerprint match is now also
  proven at run time.
- Autoconnect starts libcicaa on top of the car's io-usb, which has no host controller: it logs
  `usbd_connect rc=0`, then "Waiting for phone on USB...", then "No phone".
- The menu md5 is identical to the no-plugin baseline. HmiMain is alive at 120 s.
- The negative control (REMOTE_HMI nicht_aktiv) gives `Plugin is not allowed`.
- 2/2 runs; the parent session checked the logs.
- The repo's head-unit cert/key are staged by path in `emu/aa/stage/` (never commit; CLAUDE.md §6.3).
- No DSP binaries are in the image.
- Open:
  - **Phone transport:** a QEMU host-pipe to the phone's head-unit server on TCP 5277.
  - **Video:** a `/cicaa_live` ring tap.
  - **The AA page:** the Multimedia list stays at "Please wait…", because no fake answers it yet.

**Android Auto session with the user's phone (2026-12-18, run `aa-pipe2`, `emu/aa-notes/aa-transport.md`). PROVEN.**
- Path: QEMU patch 0024 `cic-hostpipe` → `emu/aa/hprelay.py` → `adb forward tcp:5277` → the phone's
  AA head-unit server. libcicaa gets an added pipe transport; the USB code is unchanged.
- Stages reached (libcicaa log), the full sequence a car sees:
  - VERSION 1.7 match;
  - TLS 1.2 ECDHE-RSA-AES128-GCM with the repo head-unit cert;
  - AUTH_COMPLETE;
  - service discovery (720×360 UI, video/input/sensor/speech/system audio);
  - channels 1, 2, 3, 5, 6, 7 open;
  - video focus PROJECTED, then H.264 SPS/PPS and an IDR frame.
- The phone showed "Welcome to Android Auto" and then "Android Auto connected to vehicle" (user
  observation).
- About 6 840 video frames in 185 s of guest time; 6.8 MB from the phone, 298 KB to it, over 260 s wall.
- HmiMain stayed alive and the menu md5 is unchanged (`2d05904a…`).
- Video is not displayed yet: no `cicaalive`/DSP consumer is in the image. Audio stays on Bluetooth
  (BT-audio mode). 1 run.
- adb forwards were lost twice when the adb server restarted; re-run `adb forward tcp:5277 tcp:5277`.

**AA video chain, remaining items (2026-12-19, `emu/aa-notes/aa-video-fidelity.md` §8).**
- **Deinterlace (PROVEN):** dev-videoctrl maps mode 0 → BOB, 1 → WEAVE, 2 → ODD ONLY. Every input
  defaults to BOB. Root only relays a client's `requestSetDeInterlacing`, so our AA process can
  choose WEAVE.
  - **Correction:** the earlier model assumed WEAVE. Patch 0032 makes BOB the default in the overlay
    (`QO_CTRL` bits 3..1 carry the mode).
- **Brightness/contrast/saturation/hue (PROVEN):** neutral by default (Root 0x80f6ed6). Hue never
  reaches the layer. At the default, the full devg-carmine matrix routine gives the model's
  coefficients.
- No gamma or dither, and no chroma key or alpha on layer 6 (proven).
- Still inferred: the scaler kernels (no filter register exists), the −16/−128 offsets (hardware),
  and the in-DSP 4:2:0 → 4:2:2 conversion and placement.
- C vs Python: 0 / 460 800 px in every mode and field. m5 4/4, menu md5 unchanged.

**Native app handoff: shim plugin + native process (2026-12-19, `emu/app-notes/native-app-architecture.md`). PROVEN in the emulator; untested on the car.**
- Processes and pixels coexist with HmiMain (Doom on the car). Input exclusivity is the missing
  piece, and nothing below HmiMain provides it:
  - IOC ch4 gives every reader a copy;
  - HmiMain registers MOST E5.01 for itself;
  - the layermanager's last show wins;
  - suspending HmiMain triggers the watchdog reset.
- The factory `terminalUI` page type (`TerminalUIApp.xml`) gets every key, Back included, while it has
  focus (disassembly 0x8f43934 + emulator).
- Architecture A: a ~7 KB shim plugin handles focus, key forwarding and spawn, and does no work at
  create(). The native app owns its layermanager displayable and re-shows it every 500 ms. A
  supervisor restores the HMI when the app dies or hangs (3 s heartbeat).
- Plugin directory names: only 3-character names have been seen to load.
- `emu/run/app-play.py --test handoff`: 16/16 (agent H2, parent rerun).
- Not covered: audio/video source arbitration, and leaving without a key.

**AA video: the car's stock post-decode chain is modelled (2026-12-19, `emu/aa-notes/aa-video-fidelity.md`). Evidence is from the dumps only.**
- **Stock DSP decoder (PROVEN, disassembly of the EFS_RO DSP image):** H.264 Main+Baseline,
  CABAC/CAVLC, width ≤ 720, at most 1 620 macroblocks. So **no AA resolution decodes on the stock
  DSP**: AA's smallest is 800×480.
- The AA installer's RAM-only patch changes 6 bytes in 3 words: width limit 720 → 800, SPS width
  46 → 51 MB, and one frame-skip-counter store turned into a NOP. With it, 800×480 is the only AA
  size the car can decode; 1280×720 is 3 600 MB.
- **Output and scaling:**
  - Output is a 720×576 PAL raster on DSP video port 2. Interlaced 4:2:2 is inferred.
  - At most 25 pictures/s; late frames are skipped (proven from strings).
  - The Carmine capture unit scales with 11-bit factors: horizontal (srcw−2)·2048/dstw, vertical
    srch·2048/dsth (proven).
  - Columns ≥ 720 are not shown, so the AA UI must stay inside 720.
- **Video layer:** gf layer 6 = Carmine L1, with a BT.601 limited-range matrix (coefficients proven;
  offsets inferred).
- **Deinterlace mode for the DSP source:** unknown; the model assumes WEAVE. Decoder bit-exactness
  is untested.
- Emulator:
  - `emu/aa/vidsink.py` outputs raw YCbCr 4:2:0, paces it to the 40 ms PAL grid, and models the
    decode limit (`CIC_DSP=patched|stock`).
  - Patch 0026 renders the car chain in the SM501 overlay. A C-vs-Python reference check matches on
    all 460 800 pixels.
  - m4v-best md5 and m5 4/4 still pass.
- Phone-side acceptance: the parent ran `cic-play.py --aa --test aa` with the car-chain overlay
  (2026-12-19): 13/13, 817 frames.
- Full DM642 emulation was evaluated and not built: months of work, and it would settle nothing on
  the Carmine side.

**Android Auto inside the CIC window (2026-12-18, `emu/aa-notes/aa-inwindow.md`). PROVEN by the agent in 1 full run (W4, 13/13); parent check pending.**
- Patch 0025 adds a host video overlay to the SM501: QEMU maps a file of host-decoded frames
  (`-global sysbus-sm501.host-overlay=FILE`) and composites it at the video layer's depth with
  bilinear scaling. It hides itself when the guest stops checking in.
- `emu/aa/vidsink.py` decodes with ffmpeg into that file. It never blocks QEMU: past 2 MiB of backlog
  it drops data, restarts the decoder and reconnects for fresh headers.
- The tap places the overlay using the plugin's own geometry (Normal mode x 256–1215).
- ffplay and its second window are gone; keys stay in one window.
- W4 results:
  - the window matches the decoded frame (0.98);
  - rotate changes the rail by about 3 730 px each way;
  - press changes about 273k px;
  - after the decoder was killed, the picture came back;
  - MENU during the session leaves the menu identical (0 px);
  - a phone disconnect ends cleanly ("Stopped.", overlay off).
- Connect → picture in the window: 5.3–5.6 s. About 2 s of that is TLS on the emulated CPU, 1.5 s
  the plugin flow, 0.6 s the keyframe (inferred).
- Root cause of the earlier "HMI bugged": the QEMU pipe write blocked the whole emulator when ffplay
  stalled, and a restarted ffplay got no SPS/PPS.
- Tests use their own ports (15298/15299) and refuse to run while the user's session holds the phone.
- **User test 2026-12-18 (live, keyboard in the cic-play window):** AA works in the window, and Back
  and the pad in all four directions control the phone's UI. The agents' earlier "pad-right / Back
  no effect" was a test-state artefact. The user rates the video quality lower than desired.
- Open:
  - other screen modes are untested;
  - the phone's head unit server sometimes stops answering until it is restarted on the phone.

**Transition frame rate (2026-12-19, `emu/m1-notes/transition-fps.md`). PROVEN.**
- Before: 81% of a transition's 5.8e8 guest instructions were libffb per-pixel blending. HmiMain's
  fade modes, blit 0x50102 and faded-text fill 0xc0102, were rejected by host 2D, so one frame took
  360–400 ms.
- Fixes:
  - patch 0029: sm501 host 2D accepts the fade blend, the faded-text fill and solid fill;
  - the driver offloads those fills, and its trace log records only state changes;
  - patch 0030: a TLB entry is flushed only from its own ASID slot;
  - patch 0031: no redundant `pthread_jit_write_protect_np` calls.
- A verify build ran every host-accepted call through libffb too: 10 240 calls, 31 M px, 0 differing
  pixels.
- Warm Radio open and Back now run at 30–31 fps (was 10–15), measured from HmiMain's own OTF lines.
  Guest instructions per transition: 5.8e8 → 1.1e8. The cold first open varies (7–29 fps).
- Acceptance: m5 4/4 with byte-identical frames, menu md5 `a83f4fcc…`, cic-play accept 8/8 and nav
  16/16, M1, M2, m3c, sh4-tlb.
- Images not yet rebuilt with the new driver: cic-aa, cic-app, cic-wd*, doom, cod-*.

**Responsiveness (2026-12-18, `emu/m1-notes/responsiveness.md`). PROVEN unless marked.**
- **The guest clock ran slow:** 0.80× wall at idle, 0.5–0.75× under load. The 1 ms ClockPeriod
  matched the car; delivery was the problem. macOS has no `ppoll`, so QEMU's main loop rounded waits
  up to whole milliseconds and lost TMU0 underflows (mechanism inferred).
- Patch 0028 (`hw/timer/sh_timer.c` replays lost underflows; `util/qemu-timer.c` waits in
  sub-millisecond steps) brings the clock ratio from 0.762 to 0.998.
- **Menu → first usable key was 65–70 s.** HmiMain needs about 0.2 s; the rest was cic-play's own
  sleeps and console typing. The bootstrap is now staged while the menu loads; about 4 s (inferred).
- fake-mtp's inject thread now polls the open file every 10 ms; before, it reopened the file every
  50 ms.
- Not causes: fake reply latency (no MOST request leaves HmiMain on rotate, Radio or Back) and qidle.
- m5 after the fix (parent run):
  - t_menu 12.2 s, t_rot 1.02 s, t_press 2.19 s, t_back 1.88 s, 4/4;
  - these times include about 0.85 s of harness typing and screendumps.
- Key → last frame for Radio open and Back is about 1.05–1.15 s, of which about 0.8 s is the HMI's
  own time-based transition animation, so the car takes about as long (inferred).
- Still different from the car: smoothness, at 8–15 fps during transitions with the guest CPU-bound;
  logic takes about 50 ms against the car's 2–12 ms (from the captures).

**HMI fidelity while using cic-play (2026-12-18, `emu/m4-notes/hmi-fidelity.md`). PROVEN.**
- **Renderer death ("yellow lines" after Navigation):** the driver's VRAM allocator never reused
  freed space, so after about 8 screen changes the 32 MiB was full and the HMI fell back to memory
  our 2D path does not handle. A free-list allocator in `emu/m3/devg-qsm501.c` keeps usage at about
  18–24 MB over 24 screen changes.
- **Navigation without maps** draws "Starting navigation system..." and stays there, because no
  peer answers the nav function blocks.
- **Brightness setting:** HmiMain sends MonitorControl `6F.01 0x410` Set and draws the slider from
  status `0x4F0`. fake-mtp has a new `set` rule type, with rules in `emu/m4/etc/cic-most.txt`.
  cic-play keeps the values across restarts in `emu/run/cic-state/mtp-state.txt` (`--fresh` resets).
  The `0x4F0` reply is inferred and needs a car trace.
- **Still inert, for data reasons:**
  - Time/Date and Language/Units: they come from the vehicle network through a gateway we do not
    emulate.
  - Tone: `AUDIO_SYSTEM_CIC=0` in the synthetic coding.
  - Lighting: the page is empty.
- New tests: `cic-play.py --test nav` (16/16 ×2) and `--test settings` (6/6 ×2).
- `--test accept` is 8/8. The right-panel title band is excluded from it, because HmiMain itself
  truncates "Entertainment d..." in English.

**Speed: SH-4 TLB fix in QEMU (patch 0027, 2026-12-18, `emu/m1-notes/qemu-perf.md`). PROVEN.**
- Host profile while Radio opens, before the fix: 55% of the vCPU thread in `tlb_fill`, only 6% in
  guest code.
- Cause: every refill of the 4-entry ITLB flushed the evicted page from QEMU's softmmu TLB, although
  the UTLB still held it. On top of that, code pages ping-ponged between execute-only and read-only.
- Fixed:
  - the evicted page is flushed only if no UTLB entry for it is left;
  - each softmmu fill gets the full permissions the chip would allow;
  - 8 ASID slots tag the softmmu, so an ASID switch no longer flushes everything (measured effect:
    within noise);
  - flush correctness for 64K/1M pages, the D bit and MMUCR.
- New bare-metal test `emu/qemu-build/tests/sh4-tlb/`. The old binary differs from it in exactly two
  pre-existing bugs.
- Results:
  - softmmu fills: 696k/s → 160k/s;
  - menu drawn: 21.4 s → 12.2–15.3 s;
  - press → Radio: 5.0–5.7 s → 2.9–3.2 s;
  - Back: 3.1–5.4 s → 2.8 s;
  - rotate: unchanged at 1.0 s.
- After the fix the vCPU is halted 44–60% of the press/Back windows. The rest is the guest waiting
  (HMI timers or fake replies; inferred).
- Acceptance: sh4-tlb, M1, M2, menu md5 `a83f4fcc…`, m5 4/4 ×2 with byte-identical frames, memtest,
  m3c, cic-play `--aa --test aa` 7/7 (parent).
- `cic-play --test accept` is 7/8 with or without 0027, with identical frames. With the US-English
  image, the frame after Back shows the title "…nt d…" instead of "…nt details" (open).
- `emu/qemu-build-aa` is removed; there is one QEMU build.

**Android Auto inside cic-play through the plugin's real flow (2026-12-18, `emu/aa-notes/aa-route.md`). PROVEN (agent runs A2–A10).**
- Our tap is installed as `/mnt/hbdebug/aap/cicaalive`. The plugin's own flow runs to "Player
  started." and "video layer visible" (HmiMain layer 26).
- The plugin's HmiMain proxies on MOST FBlocks 03.00, D7.01, D8.01 and 24.26 are now answered by
  `fake-mtp -R emu/aa/aa-most.txt`, built from the captures. The plugin is unmodified.
- Entry, as on the car: CD/Multimedia → pad Left → source list → **Android Auto** → Connect. HmiMain
  opens its "Auto" page.
- iDrive → phone works through the cic-play key path:
  - rotate moves AA's focus ring;
  - press opens the app grid.
- Pad-right and Back reach the phone, but the picture does not change (open).
- Video is still in the separate ffplay window. In-window video (B1) is next; HmiMain already shows
  layer 26.
- Use it: `cd emu/aa && ./build.sh && ./mkimg-cic-aa.sh`, then `cd emu/run && ./cic-play.py --aa`.
  The phone needs its head unit server running and `adb forward tcp:5277 tcp:5277`.
- `--aa` uses the main `emu/qemu-build`, which includes patch 0024.
- The parent session reran `cic-play.py --aa --test aa` on the main build (with patch 0027) and the
  phone: 7/7. Focus ring moved 1 976 / 1 981 px each way, press 165 199 px, 1 622 frames.

**Android Auto video shown on the Mac (2026-12-18, `emu/aa-notes/aa-video.md`). PROVEN.**
- `emu/aa/cicaalive-tap.c` stands in for cicaalive. It reads libcicaa's `/cicaa_live` ring (the
  upstream `live.inc` protocol) and sends H.264 through a second `cic-hostpipe` (0x06200000).
  `emu/aa/vidsink.py` shows it in ffplay.
- Run it with: `cd emu/aa && PIPE=1 VIDEO=1 SECS=300 ./run.sh NAME aa --set REMOTE_HMI=-`.
- Run `aa-video2`: the phone's live AA dashboard; 9 438 frames in 320 s, 29.8 fps mean, 0 drops;
  HmiMain alive and the menu md5 unchanged. The parent session viewed the frame.
- The picture is not yet in the CIC window. AA input is not wired yet: the plugin's display flow
  stops at "cicaalive not installed".

**Interactive use: the CIC in a window (2026-12-18, `emu/play-notes/cic-play.md`, `emu/doom-notes/doom-emu.md`).**
- `cd emu/run && ./cic-play.py` runs the full CIC (the M5 stack) in one QEMU window that takes the
  keyboard (QEMU patch 0022, `hw/sh4/cic-keys.c`). The console is on `telnet localhost 4444`. F1 or
  D starts Doom over the running HMI; Backspace quits it. `./doom-play.py` runs Doom alone.
  `--headless` is only for tests.
- Key path: QEMU window → SCIF0 → guest `/dev/ser2` → `fake-ch4 -S`. That one path feeds both the raw
  ch4 channel (Doom) and fake-mtp inject (HmiMain over MOST).
  - The car's SCIF receive trigger (48 bytes) stalled the input, so these images start scif0 with
    `-t0,1` (PROVEN).
  - Burst of 200 frames: none lost.
- Keys: arrows = pad, Enter = knob click, Esc = long press, Space/Ctrl = fire, Q/E = rotate,
  1–7 = MENU BACK OPTION RADIO CD NAV TEL, F12 = quit the emulator.
- Agent acceptance `./cic-play.py --test accept`: 8/8 in 2 runs. The checks: the menu; one-row
  rotate; Radio opens; Back returns with 0 px diff; Doom over the HMI; Back hold quits Doom; the HMI
  frame returns with 0 px diff; HmiMain alive. The parent session reran it: 8/8, speed ratio 0.4. A
  human at the keyboard is not tested yet.
- **The guest runs at about 0.4× wall clock** (proven from Doom's frame log under host load), so a
  physical hold must be about 2.6× longer. See B43.
- **Correction 2026-12-18:** the `speed_ratio 0.4` printed by `cic-play.py --test accept` (including
  the parent's rerun above) is a placeholder default, not a measurement: the test quits Doom before
  three frame-log lines exist. The 0.4× figure stands only from Doom frame logs (about 0.44× in the
  CIC before the host compositor).
- **Host compositor + 2D (patch 0023, `emu/m3-notes/host-compositor.md` §4; agent measurements, one
  QEMU at a time):**
  - guest graphics instructions for opening the Radio submenu: about 3.0e9 → 3e8;
  - menu drawn after launch: 28–31 s → 18 s;
  - rotate settled: 6.3–7.4 s → 1.05 s;
  - press → Radio: 6.3–6.6 s → 5.0 s;
  - Back: unchanged, about 4.7–5.0 s;
  - Doom in the CIC: 0.44× → 0.78× wall;
  - cic-play accept: 8/8 ×2.
- Open: in `cic.ifs`, Doom's red and blue are swapped until the single per-surface driver lands
  (B44; one line in `emu/ifs/mk-cic-spec.py`).

**Plugin dev loop works (2026-12-18, `emu/plugin-notes/plugin-loop.md`, LEDGER B42).**
- The car's HmiMain loads our no-op plugin from `Plugins/NOP/{NopPlugin.manifest,.xml,.so}` and
  logs `Found plugin: NopPlugin` and `OK: NopPlugin (0)`. The plugin's own create code runs.
- The menu md5 is the same with and without the plugin. The parent session reproduced this.
- The gate is the coding value REMOTE_HMI; with `nicht_aktiv` HmiMain logs `Plugin is not allowed`.
- Edit loop: `nop.cpp` → `cd emu/plugin && ./build.sh` → `./run.sh X nop --set REMOTE_HMI=-`,
  about 2.2 min wall per pass.
- A plugin that crashes during create takes HmiMain down before the first frame. On the car that is
  a likely boot loop (inferred).

**Doom runs in the emulator (2026-12-18, `emu/doom-notes/doom-emu.md`).**
- `out/doomgeneric_cic`, the binary that ran on the car, runs unmodified. Only io-display, the car's
  layermanager (8-layer cfg) and Doom's own displayable are needed; HmiMain is not (PROVEN).
- Doom reports 35 fps by the guest clock (its cap), with about 26 ms per engine frame. Wall-clock
  speed is not measured.
- Input goes through the new `-I` inject mode of `fake-ch4`: knob, press, pad and hard keys in the CH4
  wire format. Replay mode is unchanged; the M2 test was rerun and its output is identical.
- Parent rerun of `cd emu/run && python3 doom-run.py --test b`: the menu opens, the pad moves the
  cursor, and holding Back quits cleanly. All three passed.
- Build: `cd emu/ifs && python3 -I mk-doom-spec.py > doom.json && python3 -I mkifs.py doom.json out/doom.ifs`.
- Open: Doom writes RGBA words but our driver reads ARGB. The Doom image uses a forked driver
  (`emu/doom/devg-qsm501-doom.c`, `rgbaword=1`). That fork should be folded into the single driver,
  keyed on the surface format rather than a global option (B44).

**US coding round (2026-12-18, `emu/m4-notes/coding-experiments.md`). Coding is still synthetic.**
- **Correction: BAUREIHE=F13 is byte `0x0d`, not `0xdf` (PROVEN, A/B test).** With `0x0d`, HmiMain
  opens `ResDB.vehicle-f13`. With `0xdf` it opens no vehicle database and logs `ResDB fatal`, but the
  menu looks the same, which is why the error went unnoticed. Both generators are fixed. Results above
  that used `0xdf` were rerun with `0x0d`, and the conclusions held.
- **The language is English** when LANGUAGE_2/3 are `spanisch`/`franzoesisch`. The earlier German
  came from `spanisch_us`/`franzoesisch_can`, which this text database rejects, so it fell back to
  German.
- **Gates for the menu entries (PROVEN, on/off screenshots `emu/run/cod-proof-*.png`):**
  - Contacts needs `ADRESSBOOK`. Adding `MACRO_PIM` changes the entry to Office.
  - ConnectedDrive needs both `CONNECTED_DRIVE` and `ONLINE_BROWSER_LIVE`. This came from a
    minimisation over all 401 features (67 runs).
  - CD/Multimedia is always present: it is the selected top row, and even zero coding shows it.
  - Removing the phone or audio function blocks from the MOST queue does not change the menu.
- **PHONE_TYPE:** `combox` and `tcu_us_sa639` produce the same menu. Phone behaviour is untested.
- Best US menu (`emu/run/cod-us-menu.png`): CD/Multimedia, Radio, Telephone, Navigation, Contacts,
  ConnectedDrive, Vehicle Info, Settings. The parent session reran it from a fresh build
  (`cd emu/m4v/coding && ./run.sh verify`): same menu, `opened vehicle DB …vehicle-f13`, zero
  `ResDB fatal` lines.

### Gaps (each has a LEDGER ID)

- B41 (was a duplicate B32): input pasted all at once into the console loses characters; type it slowly.
- B33: the idle thread keeps one host core at 100%.
- B34: `ocbi` has no address-translation check.
- B35 (done 2026-12-18): RAM is now 256 MB (patch 0018). The car's 428 MB layout needs PMB mode,
  which is not modelled.
- B37: `fake-ch4` replays at a fixed interval. No raw capture carries per-read
  timestamps, so recorded timing needs a car recording with them. Live input
  injection from the host is not built, and channels other than `ch4`/`onoff`
  are not served.
- B38: one hardware layer. The layermanager runs on it (M3b), but the HMI's eight-layer layout and
  host-memory surface blits need driver work (see M3b notes: a blit from a `flags=8` host surface
  returns 0 and writes nothing).
- No USB, DSP (DM642), MOST or HDD model yet. These are the
  "fake the hardware" work of the next milestones.

---

## 2. Harness A — client-API fake (highest value)

The idea: the same C source builds twice.

```
              +---------------------+          +----------------------+
our code  ->  | cf_* / gf_* / lmgr_*|  --->    | real libgf.so.1      |  on the unit
              |  (our own wrapper)  |          | real layermanager    |
              +---------------------+          +----------------------+
                        |
                        +--------------->    fake_*.c on macOS/Linux
                                             (records calls, asserts sequences,
                                              renders into a 1280x480 buffer)
```

Why this is cheap here specifically:

- We **already** wrap both client APIs in `out/gfx/qnx_backend.c` and
  `out/gfx/lmgr.c` behind a small ops table (`CfLmgrOps`, `CfQnxGfx`). A fake is
  a second implementation of an interface we already have.
- CFW did exactly this and it works: `tests/host/test_gfx_lmgr.c`,
  `test_gfx_pixels.c`, `test_gfx_qnx.c`, and `tools/run_host_tests.py` compile
  the *same* sources with native gcc, `-std=c89 -Werror`, and run them. Their
  layermanager client logic (`src/gfx/lmgr.c`) is host-tested and SH4-shipped
  from one source.
- A fake catches the failure mode we actually fear: **a hand-written
  declaration with the wrong argument count or a wrong struct layout**. On the
  unit that is a crash; on the host it is a compiler error or an assertion.

**What it proves:** call order, lifetimes, restore-on-exit, argument shapes,
struct layouts, buffer arithmetic, the whole supervisor state machine.
**What it cannot prove:** that Carmine's `gf_vcap` behaves as advertised.

## 3. Harness B — protocol transport fake (already 90% built for us)

`third_party/bmw-cic-androidauto/src/libcicaa/aa_core.h` defines the entire AA
protocol core as **transport-independent**:

```c
typedef struct aa_transport {
    void *ctx;
    int (*send)(void *ctx, const unsigned char *b, int n);
    int (*recv)(void *ctx, unsigned char *b, int n, int timeout_ms);
} aa_transport_t;
```

Two function pointers. That means `aa_session()` — version exchange, TLS
handshake, `AUTH_COMPLETE`, encrypted service discovery — runs against **any**
byte source: a recorded capture, a synthetic stream, a TCP socket, or a real
phone attached to a Linux box.

`aa_usb_qnx.c` is the QNX implementation of that interface. A host `aa_usb.c`
reading from a file or socket is a few dozen lines and lets us develop the
entire AA stack off-car.

**What it proves:** framing, handshake, TLS, channel multiplexing, auth, error
paths — the parts that are pure protocol.
**What it cannot prove:** USB enumeration/AOA switching, which is `io-usb`
specific and only provable on the unit.

## 4. Harness C — pixel preview at native resolution

1280×480 BGRA8888, `stride = width*4` — entirely reproducible on the host. Our
renderer writes into a byte buffer; on the unit that buffer is the layermanager
VFB, on the host it is a file we convert to PNG. Layout, fonts, hit-testing,
tearing behaviour of our own `present_rect` logic, all iterable without the car.

CFW ships `test_gfx_pixels.c` and an exported SDK for precisely this.

---

## 5. The car-free probe we had not thought of: declaration cross-validation

We do not have `gf.h`, so every `gf_vcap_*` / `gf_layer_*` prototype is our own
writing. But we can **cross-check our declarations against the unit's own
binary**, offline, and this is stronger than a header would be:

1. The subagent recovering prototypes derives argument counts from the actual
   register use (e.g. `gf_vcap_set_input_source` writes `r5` to `+16` → 2 args).
2. We then compare against the **shipped QNX header for the same concept**:
   `third_party/downloads/qnx632-sdk/target/qnx6/usr/include/graphics/vcap.h` defines
   `disp_vcap_channel_props_t` with `video_source`, `dst_width/height`,
   `crop_*`, `brightness`… If our inferred field offsets line up with that
   struct, the declaration matches what BMW built against.
3. A third check lives in Harness A: if our fake and our caller disagree on a
   prototype, the compiler says so; if our fake and our *declaration* disagree
   about a field offset, an assertion says so.

So the missing headers cost us a validation step, not a blocker — which is the
user's point, and the mechanism above is how to make it rigorous rather than
hopeful.

---

## 6. Concrete dev loop this enables

```
edit C source (one copy)
   |
   +---> host gcc + fake libs -----> tests, pixel PNG, supervisor scenarios   [seconds, no car]
   |
   +---> SH4 cross-build ----------> upload to /tmp, run, watch               [car session]
                                        |
                                        +--> only for: timing, real decode,
                                             Carmine vcap/layer semantics,
                                             audio matrix effect, USB AOA
```

Rule of thumb for what earns a car session: **anything that depends on hardware
answering back.** Everything else stays on the host.

---

## 7. What remains genuinely blocked on hardware

1. `gf_vcap_set_input_source` runtime effect, and which index is DSP642.
2. `lmgrSetOpacity` on the video layer vs. the plugin's `SetAlpha`.
3. `AudioMatrix_*` runtime reachability.
4. USB AOA enumeration / `io-usb` behaviour.
5. DM642 decode (feeding + picture).
6. Trace port contention (two readers on `:7331`).

Six items. Everything else — supervisor logic, state machine, restore paths,
UI rendering, AA protocol, error handling — is testable today, on the host, with
no battery.
