# Host compositor + host 2D for the SM501 driver (2026-12-18)

Labels: **proven** = observed in a run named here (artefacts in `$TMPDIR/opencode/hc/`, scratch), **inferred**, **untested**. Emulator only.
Supersedes, per CLAUDE.md §8, the "software compositor" parts of `emu/m3-notes/compositor.md` §2 (compose_panel/compose_into, scan-out
buffers at the top of VRAM, zero-copy single-layer path, "composition only at layer_update_end") and the Doom fork note in
`emu/doom-notes/doom-emu.md` (rgbaword): both are gone from the code.

## 1. Profile first (proven)
Tool: `emu/tools/pcprof/` -- TCG plugin `pcprof.c` (`build.sh`) counts executed instructions per translation block keyed by GUEST PHYSICAL
address (every QNX executable is at vaddr 0x08048000, so vaddr keys would mix processes); code outside RAM bank 1 is keyed by vaddr and
keeps its first bytes. `pcmap.py SPEC IFS A.txt B.txt` maps the window B-A to IFS file + ELF symbol (dynsym; RAM copies of libraries
found by byte content; `--alt=path=host-file` for an older build). `m5-run.py --prof PREFIX` loads the plugin and snapshots at
menu / rot / prepress / press / preback / back; `--qemu-args` passes extra QEMU arguments.

Baseline (old driver, guest compositor), window = Radio submenu open (prepress -> press), 1.11e9 guest instructions:

| rank | where | share |
|---|---|---|
| 1 | libffb `ffb_process_pixel` (per-pixel blend pipeline, called once per pixel) | 49.8 % |
| 2 | driver guest compositor (`blend_px` 11.5, `compose_into` 3.4, `ld_px` 2.8) | 17.8 % |
| 3 | kernel (procnto; mostly the idle loop, see §5) | 10.3 % |
| 4 | driver texture swizzle `swz_rect` + `alpha_pass` | 6.9 % |
| 5 | libffb `ffb_ctx_blit` + misc | ~6 % |
| 6 | HmiMain itself | 0.9 % |

So compositing was NOT the biggest cost; libffb's software blending was. Call statistics (dev build of the driver that logs ctx state
per call, `$TMPDIR/opencode/hc/dev/`): three HmiMain operations make all of it: (a) translucent blit colour pass, ctx flags 0x6008,
mode 0x10102, planemask 0x00ffffff, texture -> layer (1.43 M px per run); (b) its alpha pass, mode 0x10602, planemask 0xff000000
(1.43 M px, computed by the driver's `alpha_pass`); (c) text = fill through an alpha map, mode 0x80102 (1.35 M px, `map_fill`: two
libffb per-pixel calls with swizzles). Also found: the driver set its CTX_MARK bit in ctx word 4, which is inside libffb's "effects"
mask 0xffff27ff, so every texture blit went through the per-pixel path even when it was a plain copy.

## 2. What was built
QEMU patch `emu/patches/0023-sm501-host-layer-compositor-and-2d.patch` (`hw/display/sm501.c`; register map in the source comment at
`SM501_QLAYERS`): an MMIO window at SM501 offset 0xF0000 that only our driver touches; the stock panel path is unchanged while
`QL_CTRL.EN` = 0.
- Layer compositor: 8 layers, z-order, commit; the display update composes into the console surface, only rows whose layer memory is
  dirty (DIRTY_MEMORY_VGA) or everything after a commit. Same pixel arithmetic as the old guest compositor. Layers are scanned live
  (drawing into a shown surface appears at the next refresh, like a hardware plane). With `-display none` composition happens only when
  something asks for a frame (screendump), so it costs nothing in headless runs.
- 2D banks (64, claimed atomically by an MMIO read, so several client processes/threads can use the engine): COPY (+ RGBA/ARGB word
  rotation), BLEND and FILLMAP (bit-exact re-implementations of the two libffb `ffb_process_pixel` paths of (a) and (c), from the
  disassembly: lane = min(255, (S*m + D*(255-m) + 255) >> 8), libffb's alpha lane, planemask = kept bits), ALPHA (= the driver's
  alpha_pass). Unsupported modes are rejected and the driver falls back to libffb.

Driver `emulator/guest/drivers/devg-qsm501.c` (single driver; the guest compositor, scan-out buffers and zero-copy path are deleted):
- layer state -> QL registers at `layer_update_end`; requires patch 0023 (init fails without the QL id).
- client side (core/ctx funcs run in HmiMain/Doom, which never ran our init): register window mapped lazily; VRAM surfaces identified by
  physical address; `core` slot 10 plain copies, ctx slot 3 two-pass translucent blits and ctx slot 2 alpha-map fills go to the host
  when both surfaces are in VRAM and the ctx has only blend/planemask bits and rop copy; anything else keeps the old software path.
- **Pixel layout per surface (LEDGER B44)**: texture surfaces (sflags 0x02000000) hold the Carmine word 0xRRGGBBAA, layer surfaces
  libffb's 0xAARRGGBB; a driver-allocated non-texture, non-layer 32 bpp surface (Doom's canvases, `gf_surface_create` flags 8 ->
  sflags 0; HmiMain allocates none: all its 86 32 bpp surfaces are textures or layers, proven from the alloc log) is treated as Carmine
  layout when it is copied into a layer, so Doom's RGBA words are converted by the host copy. Copies between other kinds stay verbatim
  (m3cb/m3cc expectations). `emu/doom/devg-qsm501-doom.c` (rgbaword=1) is no longer needed.

## 3. Acceptance (all proven)
- Menu md5 `a83f4fcc9e302da9486103a12b2cbb47` (m4v-run, shots 30/45/60 all identical) after every stage: compositor only (hc1),
  + host copy (hc2), + host blend (hc3), + host text fill (hc4).
- m5 4/4, and the menu / rot / press (Radio submenu) / back frames of the final build are byte-identical to the baseline run's (cmp).
- m3c `--mode blit` 14/14 and `--mode layers` 14 points: PASS x2 (compositor build), PASS x1 again after the host copy; `--mode lm --cfg car` PASS.
- Doom on the single driver (scratch image = doom.json with `../m3/build/devg-qsm501.so` and `qsm501.conf` without rgbaword): title
  frame md5 `3e70809d...` = byte-identical to `emu/run/doom-A1-t20.png` (forked driver); doom-run A `ok: true`; gameplay colour-correct.

- m3-run PASS; m3b-run PASS x2 after one test-client change: `emu/m3b/m3bc.c` wrote its bar pattern as 0xAARRGGBB words into a
  `gf_surface_create` canvas, the same surface kind and path as Doom, whose canvas words are 0xRRGGBBAA on the car (PROVEN-HW). Under
  the single B44 rule the pattern showed rotated colours (30/44 points wrong, white/white/magenta/magenta/... instead of 8 bars), so
  m3bc now writes the car layout (pattern rotated left by 8); the pixel check is unchanged. With the old driver the unmodified m3bc
  passed only because the old driver copied canvases verbatim (inferred: on the car the old m3bc pattern would show rotated colours).

## 4. Numbers (proven, same Mac, one QEMU at a time)
| measure | old driver (guest compositor) | new (host compositor + 2D) |
|---|---|---|
| guest graphics instructions, Radio submenu window (libffb + driver) | ~3.0e9 (1.57e9 + 1.24e9) | ~3e8 (2.86e8 + 1e7) |
| m5 menu drawn after launch (t_menu, 2 runs) | 30.6 / 27.5 s | 18.3 / 18.3 s |
| m5 rotate -> stable frame (t_rot) | 7.35 / 6.29 s | 1.06 / 1.05 s |
| m5 press -> Radio submenu stable (t_press; includes the HMI's own "please wait" stage, inferred) | 6.59 / 6.29 s | 4.99 / 5.0 s |
| m5 BACK -> stable (t_back) | 4.97 / 4.66 s | 4.67 / 4.95 s |
| cic-play accept | 8/8 | 8/8 (x2) |
| cic-play accept: Doom launched over the HMI at (wall s after boot) | 194 s | 141 / 145 s |
| Doom inside the CIC, guest s / wall s (DOOM f=100 -> f=200, console timeline) | ~0.44 (launch -> f=100: 7.4 s) | 0.78 / 0.78 (launch -> f=100: 4.2 s) |
| standalone Doom, `doom-run --steps 'wait 60'` last line | f=900 t=25.7 s | f=1600 t=45.3 s |

cic-play's own `speed_ratio` prints 0.4 in every run: it is a placeholder default (the function needs >= 3 "DOOM f=" lines and the
accept test quits Doom after ~2), not a measurement; the Doom rows above are computed from `doom-*-timeline.txt` instead.

## 5. B33 (idle loop keeps a host core at 100 %) -- fixed in the emulator images
Cause (proven, profile + disassembly): the car's procnto idle loop (0x8806e640 -> 0x8806e6a0) calls a hard-wired empty function at
0x8805a780 every iteration (no callout, no `sleep`), plus an optional InterruptHookIdle hook (trampoline 0x8805a440 -> hook+8). In a quiet
35 s window 96 % of guest instructions are this loop (9.4 M iterations). QEMU's SH4 `sleep` halts the vCPU until an interrupt; the guest
never executed it.

Fix: `emulator/guest/drivers/qidle.c` (built by `emu/m3/build.sh`, in the images as `usr/bin/qidle` via `emulator/image/mk-m4v-spec.py` (m4v, m5, cic, aa)
and `emu/ifs/mk-doom-spec.py`): takes I/O privilege, installs `InterruptHookIdle()` with a handler that executes `sleep`, then blocks.
One line `/usr/bin/qidle &` right after slogger in `emu/m4/etc/{m4v,aa,cic,doom}.sh` and after the exports in `cic-doom.sh`; the
/dev/fs0p0 guard lines are unchanged. A second instance exits ("QIDLE already running", name_attach "qidle"), so cic-doom.sh under
cic.sh does not stack a second hook. The car's kernel is unmodified; the car never runs qidle.

Results (proven; before = same image with the scripts without the qidle line):
| measure | before | after |
|---|---|---|
| host CPU of QEMU, CIC idle at the HMI main menu (30 s window, `ps` cputime / wall, menu on screen) | 99.0 % | 15.3 % |
| host CPU, cic.sh without MTP bootstrap (blank screen, HMI waiting) | 98.4 % | 8.3 % |
| menu md5 (m4v-run 30/45/60 s) | a83f4fcc... | a83f4fcc... x3 |
| m5 | 4/4 | 4/4, menu/rot/press/back frames byte-identical to the pre-B33 run |
| cic-play --test accept | 8/8 | 8/8 |
| Doom inside the CIC, guest s / wall s from DOOM f=300 over a 70 s attract-mode run (2 runs each) | 0.54 / 0.66 | 0.68 / 0.66 |
| standalone Doom input latency, key -> screen change (doom-play --test latency, median of 8, screendump polling) | 1.33 s | 1.43 s |
| standalone Doom speed (doom-play latency test `speed_frame_log` ratio) | 0.36 | 0.41 |
Per-interval Doom ratios start at 0.77-0.79 in every run and fall to 0.6-0.7 (once 0.36-0.46, without qidle) as the attract demo goes
on; the latency samples overlap (before 0.91-4.58 s, after 0.91-2.06 s): no regression measurable at this noise level (inferred).
Not measured: SCIF console typing latency beyond the scripted runs (all console-driven tests passed unchanged).
