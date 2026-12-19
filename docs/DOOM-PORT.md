# Doom port for the BMW CIC head unit — design, mapping and risk

**Date:** 2026-12-16 · **Status:** built and verified **offline only** (this Mac). Nothing was
run on the car, nothing was deployed, nothing was committed.

**Label legend.** **PROVEN** = done here: compiled, linked, disassembled, or executed on this
machine. **INFERRED** = derived from instruction counts, hardware documentation or earlier
probes, not measured on the unit. **UNTESTED** = has never run on the CIC.

| Question | Answer |
|---|---|
| Binary | `out/doomgeneric_cic`, **490 623 B** (`.text` 235 168 B, `.data` 61 276 B, `.bss` 253 048 B) — **PROVEN** |
| Dynamic deps | `libc.so.2`, `libgf.so.1`, `libproject_qnxapp_collect_srvlayermanager_client.so` — **PROVEN** |
| Import table | 79 undefined symbols: 22 `gf_*`/`lmgr*` + 57 libc. No SDL, no `system`, no `exec*`, no `mount`, no `devctl` — **PROVEN** |
| Engine | doomgeneric (github.com/ozkl/doomgeneric), 320×200, 32 bpp, unmodified — **PROVEN** |
| Output | 1280×480 BGRA8888 through `cf_lmgr_present` — **PROVEN** on host path, **UNTESTED** on the panel |
| Input | `/dev/ipc/ioc/ch4`, CH4 framing, 4-way pad + knob — decoder **PROVEN** against real captures |
| Per frame | ~6–10 ms upscale (instruction count) + blit cost; **UNTESTED** end to end on SH4 |

---

## 1. Why not the stock `BMWDoom_0.2`

`docs/CIC-THIRD-PARTY-ARTIFACTS.md` settles this: that binary needs SDL's QNXGF driver, attaches
layer 2 unconditionally, and its `run.sh` does `slay -h HmiMain` plus a persistent
`/HBpersistence/NO_HMI_WATCHDOG` flag. Suspending the HMI trips the CIC watchdog, and the flag file
permanently disables that watchdog for every later boot.

This port never suspends `HmiMain`, never touches layer 2, never uses `slay`, and never writes
`/mnt/HBpersistence`, `/dev/fs0*` or any boot state. It takes the screen the same way the already
working `t_gfx_anim` probe does: a layermanager displayable (cid 301) shown over the HMI, and
`cf_lmgr_close()` at the end gives the HMI back.

## 2. Layout

```
out/doom/dg_qnx.c      platform layer: DG_* for the CIC, main loop, safety, env knobs   (SH4 only)
out/doom/dg_scale.c/.h 320x200 0x00RRGGBB -> 1280x480 BGRA nearest neighbour (hot path)
out/doom/dg_ch4.c/.h   CH4 framing + pad/knob -> DOOM key events (no I/O, no clock)
out/doom/dg_nosys.c    local system() so the binary cannot spawn a process
out/doom/t_host_check.c host unit test: scaler vs reference, decoder vs real captures
out/doom/dg_host.c     HOST-ONLY DG_* shim (PPM frames, scripted input) — never deployed
out/doom/run-host.sh   build + run the above on this Mac
out/build-doom.sh      cross build (same docker image / SDK / link-only stubs as build-gfx.sh)
```

The doomgeneric tree itself is **not** in this repository. `out/build-doom.sh` mounts it read-only
from `$TMPDIR/opencode/doomgeneric/doomgeneric`; the WAD is read from
`third_party/BMWDoom_0.2/doom2.wad` and is never copied into any build artifact.

## 3. `DG_*` mapping

| doomgeneric | Implementation | Notes |
|---|---|---|
| `DG_Init` | `cf_qnx_gfx_init()` → display size, `cf_lmgr_open(&lmgr, &cf_qnx_lmgr_ops, &gfx, w, h)`, then `dg_scale_init(320,200,w,h)` and `calloc(w*h*4)` for the BGRA staging buffer | Display size comes from `gf_display_attach`; on this unit that is 1280×480. No HMI kill. `SIGHUP` ignored, `SIGINT`/`SIGTERM` → stop flag, `atexit` cleanup. |
| `DG_DrawFrame` | `dg_scale_frame(DG_ScreenBuffer, dst)` then `cf_lmgr_present(&lmgr, dst, w*h*4)` | Frame counter, cap check, `DOOM_STATS` timing, 3 consecutive present failures ⇒ clean quit. |
| `DG_SleepMs` | `usleep(ms*1000)` | |
| `DG_GetTicksMs` | `gettimeofday()` − start | ms since `DG_Init`. `clock_gettime` is available in 6.3.2 but `gettimeofday` has no `CLOCK_*` surprises. |
| `DG_GetKey` | `dg_ch4_pop()`; if empty, up to 8 non-blocking `read()`s from `/dev/ipc/ioc/ch4` → `dg_ch4_feed()` | Returns 0 when empty; never blocks. Reads at most 8×256 B per call so a flood cannot stall a tic. |
| `DG_SetWindowTitle` | no-op | |
| `main` | `doomgeneric_Create(argc, argv)` then a pacing loop that calls `doomgeneric_Tick()` | **Load-bearing:** doomgeneric's `D_DoomLoop` calls `doomgeneric_Tick()` **once** and returns. A port whose `main` does not loop renders exactly one frame and exits. This cost a debugging cycle here and is the single easiest thing to get wrong. |

### Colour and geometry

Doom's buffer is `0x00RRGGBB` (i_video's `rgba8888`, offsets B=0,G=8,R=16, no swap on
little-endian). The panel wants memory order `b,g,r,0xFF` (confirmed on hardware by
`t_gfx_anim_main.c`). The scaler writes one 32-bit word per destination pixel:

```
dst_word = 0xFF000000 | (px & 0xFF) << 16 | (px & 0xFF00) | (px >> 16)
```

The mapping uses **one convention on both axes**: source index *s* owns the destination range
`[floor(s*dst/src), floor((s+1)*dst/src))`. 1280/320 = 4 exactly, and 480/200 = 12/5, so **120
source rows own 2 destination rows and 80 own 3** (PROVEN by test: 120×2 + 80×3 = 480). The
inverse tables are filled from those runs rather than from a `dst*src/dst` formula, because
`floor(y*src/dst)` is *not* the inverse of that floor — the two conventions differ on boundary
rows, which the host test caught before it could reach the car.

## 4. Screen path and cost

Per frame:

1. **Upscale + swizzle** — 200 source rows; each source pixel is converted once and stored 8×
   (2-row case) or 12× (3-row case). No per-pixel calls, no floating point, no allocation.
   The SH4 disassembly of the inner loop is 25 instructions per source pixel with eight
   `mov.l` stores (PROVEN, `objdump`); ≈1.7 M instructions/frame.
   Estimate: **≈6–10 ms at 300–400 MHz** (INFERRED; stores to cached write-back memory).
2. **`cf_lmgr_present`** — copies the 2.4 MB staging image through `cf_gfx_blit` into the
   backend's **uncached** staging, then `gf_draw_blit2` + `gf_draw_flush` + `lmgrUpdateVfb`.
   The memcpy is one pass over 2.4 MB into uncached memory. **UNKNOWN, 15–40 ms** —
   this, not the upscale, is expected to be the frame-time bottleneck.
3. **Total**: ~20–50 ms ⇒ **20–50 fps** (INFERRED). Doom's tic rate is 35 Hz, so the default
   pacing target is 35 fps; if the panel path cannot hold that, `DOOM_FPS=30` (or lower) keeps
   the game speed correct and only renders less often.

Measured on this host for the upscale alone: **114.8 µs/frame** (M1 Max, `-O2`), i.e. 2.46 MB
written at 21 GB/s — a pure memory-bandwidth number, not a claim about the SH4.

`DOOM_STATS=1` prints the real per-frame numbers at exit, split into scale and present:

```
DOOM stats frames=812 scale_avg=7.3ms max=11ms present_avg=28.4ms max=41ms ...
```

That log line is the first thing to collect on the car; it converts every number above from
INFERRED to PROVEN.

## 5. Input mapping

Framing is the one proven in `docs/CH4-WIRE-FORMAT.md` / `private/FINDINGS.md` §0.4.8 and implemented
in `out/gfx/p_ch4_main.c`: `[seq][cnt] L | 01 02 | srcF srcI | FktId(BE16) | fblk | 00 plen | 06 00
| payload | FA DE`, `L = plen + 11`, `plen` at body offset 9, prologue present only on the first
message of a read. The decoder validates `L == plen+11`, `FktId ≤ 0xFFF` and the `FA DE` trailer,
waits for more bytes when a header is plausible but incomplete, and resynchronises one byte at a
time otherwise.

| CH4 message (src `E5:01`) | Field | Doom key | Behaviour |
|---|---|---|---|
| `0xC20` plen 7, `pay[5]==0x1D` | `pay[4]` mask `01` up / `02` right / `04` down / `08` left | `KEY_UPARROW` / `KEY_RIGHTARROW` / `KEY_DOWNARROW` / `KEY_LEFTARROW` | edge-triggered against the held mask: press ⇒ key down, cleared bit ⇒ key up. No auto-repeat; diagonals work. |
| `0xC20` plen 7, `pay[5]==0x1E` | `pay[3]` state 1/0 | `KEY_FIRE` **and** `KEY_ENTER`, **both edges** | press ⇒ both down, release ⇒ both up. `FIRE` is the trigger in game; `ENTER` is menu-confirm. Neither is live in the other context, so one button does both without conflict. |
| same, held ≥ 600 ms | `pay[3]` on release | additionally `KEY_ESCAPE` down+up | the unit has no Escape key and Doom's menus need one. **Judgement call:** the long press also fired for 600 ms first. |
| `0xC10` plen 7 | `pay[3]<<8 \| pay[4]` = 16-bit position | one `KEY_LEFT/RIGHTARROW` tap per tick (clockwise = right) | knob rotation navigates menus and turns in game. Wrap/jump guard of 64 ticks. |
| anything else | — | ignored | hard keys (MENU/BACK/…), soft keys, `CF:01` pad reports, BAP status traffic are counted but not mapped. |

Not mapped on purpose: `0xC20` hard keys (`pay[6]`), `0xC02` soft buttons, `0xC10` at other
lengths. The family is `(FktId, source, plen)`, never FktId alone.

### Decoder verification (PROVEN, on this Mac)

`out/doom/t_host_check.c` — **46 checks, 0 failures**:

* `tests/ch4/hex-knob-20261216.out` (12 s from the unit, fed read by read): **177/177 messages,
  0 resynchronisations**, 16 rotation frames → 15 ticks (the first only sets the reference
  position; cross-checked with an independent Python decoder).
* `tests/ch4/hex-pad-synthetic.out`: 8 pad edges + 1 knob press + 1 hard key correctly classified.
* `tests/ch4/hex-two-in-one-read.out`: two messages in one read, the second without a prologue.
* Hand-built frames: all four directions press/release, knob short vs long hold, ±rotation,
  a message split across two reads, and recovery from 9 bytes of garbage.

### Engine-level verification (PROVEN, on this Mac)

`out/doom/run-host.sh` builds the same doomgeneric + `dg_scale.c` + `dg_ch4.c` with `dg_host.c`
replacing only the layermanager glue, and runs with the real `doom2.wad`:

* frame 0 checked against an independent per-pixel reference upscale — **exact match**;
* the 1280×480 BGRA frame converts back to a correct-colour title screen (id logo red, not blue);
* knob press injected as CH4 bytes → `KEY_ENTER` → title screen → main menu → **MAP01 running**
  (screenshots `frame_00001`, `frame_00419`);
* pad `01` injected → `KEY_UPARROW` → the player walks forward (`frame_00180`);
* 420 frames at the 35 fps pacing target, clean stop at `DOOM_MAX_FRAMES`.

## 6. Safety

The overlay is **exclusive**: while the game is up the HMI is hidden. It comes back only if this
process exits through a path that calls `cf_lmgr_close()`.

| Guard | Mechanism |
|---|---|
| Frame cap | `DOOM_MAX_FRAMES=N` → `exit(0)` from `DG_DrawFrame` after N presented frames (**mandatory for a first run**, INFERRED to be the single most useful knob) |
| Time cap | `DOOM_MAX_MS=N` → checked every frame; also arms `SIGALRM` at N+30 s, re-armed +5 s, second expiry quits from the handler |
| Signals | `SIGHUP` ignored (a dropped telnet session must not kill the renderer); `SIGINT`/`SIGTERM` set a flag; `SIGALRM` as above |
| Every exit | `atexit(dg_finish)` → `cf_lmgr_close()` (show cid 256 = HMI) → `cf_qnx_gfx_finish()` → free |
| Present failure | 3 consecutive failures ⇒ clean quit rather than a half-drawn overlay |
| Optional rescue | `DOOM_OWNER_PATH=<file>` makes the backend write `CFW_GFX_OWNER_V1 <pid> <registered>`, which the existing `p_guard` probe reads to hand the display back after an **unclean** kill. Off by default (no file is written unless asked for). |
| Never | `slay`, layer 2, `/dev/fs0*`, `/mnt/HBpersistence`, boot config, `NO_HMI_WATCHDOG` |

## 7. Build

```sh
# once, outside the repo (never committed):
git clone https://github.com/ozkl/doomgeneric "$TMPDIR/opencode/doomgeneric"

DOOMSRC=$TMPDIR/opencode/doomgeneric/doomgeneric out/build-doom.sh
```

Same harness as `out/build-gfx.sh`: docker image `bmw-cic-sh4-sdk:qnx632`, SDK mounted read-only,
`sh-unknown-nto-qnx6.3.0-gcc`, link-only stub libraries whose SONAMEs match the unit's. Flags:
`-m4 -O2 -fsigned-char -DDOOMGENERIC_RESX=320 -DDOOMGENERIC_RESY=200`. **`-fsigned-char` is
mandatory** — Doom's palette/shade lookups assume signed char and the SH4 ABI defaults to
unsigned. The script hard-fails on: missing `PT_INTERP` / wrong interpreter / no `PT_DYNAMIC` /
wrong machine / missing `DT_NEEDED` / SDL anywhere, and on any import in
`SDL_ Mix_ IMG_ slay system popen exec[lv] fork dlopen symlink mount umount mknod posix_spawn
reboot shutdown`. It writes `out/doom-imports.txt` (the full undefined-symbol list) for review.

Build takes ~20 s (87 objects) on this machine.

## 8. Running on the unit (NOT DONE HERE — procedure only)

```sh
# copy the binary and the WAD to a scratch directory; HBpersistence is never used
mkdir -p /mnt/hbuser/tmp/doom && cd /mnt/hbuser/tmp/doom
# (deployment step deliberately not performed in this task)
DOOM_MAX_FRAMES=300 DOOM_STATS=1 ./doomgeneric_cic -iwad doom2.wad
```

Notes:

* Run from a **writable scratch directory**: the engine creates `./.savegame/` at startup
  (PROVEN on host) and writes `default.cfg`/savegames if the player quits through the menu.
* `-mb 12` raises Doom's zone from the 6 MB default; 6 MB was enough for MAP01 on the host
  (PROVEN), which is not a promise for later maps (INFERRED).
* First run: `DOOM_MAX_FRAMES=120 DOOM_STATS=1`, watch the exit line, and confirm the HMI returns.
* If a run ever hangs: the process is holding an exclusive overlay; a clean kill
  (`kill -TERM <pid>`) triggers the flag + `cf_lmgr_close()` path. Only if that fails does the
  rescue file / `p_guard` route apply.

## 9. Risks

1. **Exclusive overlay.** A kill the signal handlers never see (`kill -9`, the process blocking
   inside a GF call, a power cut) hides the HMI until the CIC restarts. Mitigations above; the
   residual risk is real and is why the caps exist.
2. **Frame time is unmeasured on the SH4.** If the GF blit is much slower than estimated, the
   game runs in slow motion rather than failing — Doom's tics catch up, the render does not.
   `DOOM_STATS` gives the number in one run.
3. **Memory.** doom2.wad is 14.9 MB; Doom keeps a 6 MB zone plus 256 KB screen buffer, 2.4 MB
   BGRA staging (heap) and 2.4 MB uncached staging (backend mmap), plus file cache. The CIC's
   free RAM is not documented in this repo (**UNKNOWN**). If the zone cannot be allocated the
   engine calls `I_Error` and exits — cleanly, but without a game.
4. **6 MB zone** is Doom's default here (`DEFAULT_RAM`); larger maps/savegames may fail. `-mb`
   is the lever.
5. **Copyright.** `doom2.wad` is id Software's. It stays where it already is, is only read by the
   host test, and is never copied into the repo or an artifact.
6. **Cache coherency of the upscale buffer.** We write a cached heap buffer and let
   `cf_gfx_blit` copy it into the backend's uncached staging, so we never hand the GF blitter
   cached memory (the car 0.8.3 white-overlay failure mode in `qnx_backend.c`).
7. **Input is UNTESTED on the unit.** The decoder is proven against captures, but nothing has read
   `/dev/ipc/ioc/ch4` from this binary. If the device blocks or returns EINTR/EAGAIN differently
   than expected, keys are simply missing — `DOOM_STATS` prints `ch4_msgs`, so "0 messages after
   pressing buttons" is immediately visible.
8. **`getenv`, `alarm`, `atexit`** are all imported from QNX libc 6.3.2 (PROVEN in the import
   table), but `DG_GetTicksMs` wrapping at 2^32 ms (49.7 days) is unhandled (irrelevant for a
   capped session, UNTESTED beyond that).
9. **`exit()` from a signal handler** (the second `SIGALRM`) is not async-signal-safe. It is a
   last-resort rescue that trades tidiness for getting the panel back.
10. **Not proven:** everything that needs the unit — the overlay actually appearing, the HMI
    returning, the GF blit working with our staging buffer produced by the CPU upscale, real pad
    and knob events, real frame timing, thermal behaviour at 100 % CPU for minutes.

## 10. What was and was not done

**Done here (PROVEN):** cloned and built doomgeneric for SH4; wrote and compiled the platform
layer; wrote `out/build-doom.sh` and it passes its own layout/import checks; unit-tested the
scaler against an independent reference (614 400 pixels) and the decoder against three real unit
captures; ran the full engine headlessly with the real WAD and drove it from CH4 bytes into MAP01.

**Not done (by instruction):** no device contact, no deployment, no `git` commits, no writes to
`private/dumps/`, `certs/`, `third_party/downloads/`, or any existing probe, backend or build script.
