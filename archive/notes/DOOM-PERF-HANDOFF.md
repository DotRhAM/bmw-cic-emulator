# HANDOFF — Doom performance on the CIC (2026-12-16)

**Read this first if you are picking this up.** It exists because the user offered a
second assistant to help. Everything below is measured, with the numbers that produced
each conclusion. Nothing here requires re-deriving from scratch.

---

## 1. Where the project stands

- We can build and run our own native binaries on the CIC (QNX 6.3.2, SH4, F13).
- SSH works (`root@169.254.199.99`, publickey, `config/cic.env`). `sshd` is started
  manually per session; there is no boot persistence and we do not want any.
- The display path is proven: an **exclusive overlay** displayable (cid **301**),
  1280×480, BGRA8888 (format `0x1420`), stride 5120. It hides the HMI while active and
  returns on clean exit. A guard (`p_guard`) restores the HMI after a hard kill
  (PROVEN: `kill -9` → restored in <200 ms).
- Video path on the **video plane** (cid **28**) is separately proven: camera rendered
  on our plane with `--reassert 500` while the HMI contested it.
- **Doom now runs**: `out/doomgeneric_cic` (490,623 B) boots Doom II, loads the WAD,
  renders, and decodes input from `/dev/ipc/ioc/ch4`. Imports are clean (79 undefined
  symbols: 22 `gf_*`/`lmgr*` + 57 libc; no SDL, no fork/exec/mount/devctl).
- **Doom is unusably slow: 0.9 fps.** That is the open problem and the subject of this
  document.

### Already ruled out (do not redo)
- The pixel scaler is not the bottleneck: `scale_avg = 12 ms`.
- The CPU→uncached-staging copy is not the bottleneck: `blit = 24 ms` for 2.4 MB
  (~100 MB/s).
- The VFB query is not the bottleneck: `collect = 25 ms`.

## 2. THE MEASURED RESULT (this is the important part)

All timings from `p_bench` on the unit (`out/gfx/p_bench_main.c`), 2026-12-16:

| operation | cost |
|---|---|
| `lmgrUpdateVfb(cid)` — full 1280×480 frame | **~1,120 ms** |
| `lmgrUpdateVfb(cid)` — **no content change at all** | **~1,110 ms** |
| `lmgrUpdateVfb(cid)` after writing **directly into the real VFB vaddr** | **~1,120 ms** |
| `lmgrShowDisplayables({cid})` | **5–17 ms** |
| `update_rect`, 200×100 region (`present_rect`) | **55–69 ms** |
| direct write of 2.4 MB into the real VFB `vaddr` | 509 ms |
| 10 back-to-back `update` calls | 11,213 ms (strictly per-call) |

### Conclusions (PROVEN on hardware)
1. **`lmgrUpdateVfb` has a fixed ~1.1 s cost per call** that is independent of content,
   of buffer location, and of whether anything changed. It is not bandwidth-bound and
   not a timeout.
2. Writing directly into the real framebuffer (`vaddr` from `gf_surface_attach_by_sid`)
   **does not help** — the update call still costs 1.1 s.
3. `update_rect` **does** scale with area: a 200×100 region costs ~55 ms
   (≈1.8 µs/pixel plus ~30 ms overhead).
4. Therefore: **a CPU-rendered full-screen app through a displayable is capped at
   ~0.9 fps.** Doom cannot be made smooth on this path by optimising our code.
5. Corollary worth keeping: this is a strong explanation for **why AA video goes
   through the DSP → video plane** rather than being CPU-rendered. The plane is
   composited in hardware; a displayable is not.

**Labelling:** table = PROVEN-HW. The corollary in (5) = INFERRED.

## 3. The decision that is now open

To get a fast full-screen canvas we need a presentation primitive that is not
`update`-per-frame. The candidates, in order of preference:

**A. Obtain a real GF layer and blit into it (preferred).**
Layers are composited by hardware. We already know the layer map (`p_layers`):
8 layers, `main_layer=2`, order `0,6,1,3,4,5,7,2`. But `gf_layer_attach()` returns
**rc=2 for every valid index while the HMI runs** (ledger A24a, deterministic over
three runs, rc=7 at index 8). Two untried variants:
  - `gf_layer_attach(&layer, disp, idx, /*flags=*/1)`
  - `gf_display_attach(&disp, dev, /*index=*/N)` for N ≠ 0 before attaching layers
If either yields a layer handle, the fast path is `gf_draw_begin` → `gf_draw_blit2`
from a cached buffer → `gf_draw_end`/`gf_draw_flush`, which is hardware work.

**B. Dirty-rectangle updates only (partial mitigation, not a fix).**
`update_rect` is area-scaled (~1.8 µs/px). A 320×200 doomscreen-sized rectangle costs
roughly 115–150 ms ⇒ ~7–9 fps. Viable for menus/paused frames, not for in-game motion.
Would need `cf_lmgr_present_rect` with a dirty box and a Doom framebuffer of the
matching size — i.e. Doom drawn small (top-left of the 1280×480 surface) rather than
scaled full-screen. Ugly but interactive.

**C. Accept 0.9 fps for Doom and move to the DSP/AA path.**
The DSP plane is the only fast full-screen video path we know of. If the user's goal is
Android Auto, Doom is a stepping stone, not the destination — and this result says the
stepping stone has a hard ceiling.

## 4. Exact next steps

1. **Extend `p_layers` (offline build first)** to try `flags=1` and a non-zero
   `gf_display_attach` index. Files: `out/gfx/p_layers_main.c`, `out/build-gfx.sh`
   (`build_gf p_layers`). Keep it read-only apart from attach/detach of our own objects.
2. **Run it on the unit** (needs the car, ~10 s, writes nothing, does not take the
   display). Command pattern (see §5 for the environment):
   `./p_layers` — capture `PLYR` lines.
3. **If a layer handle appears**: extend `p_bench` with a hardware-blit phase
   (`gf_draw_begin` → `gf_draw_blit2` → `gf_draw_end`) and measure. Expect single-digit
   ms. Only then re-point Doom's `DG_DrawFrame` at it.
4. **If no layer handle**: report that the displayable path is the ceiling and take
   decision C (DSP writer, ledger B23/B24) or B (dirty-rect, playable but small).

## 5. Operating rules you must follow (non-negotiable)

- **Never** write `/dev/fs0*`; no `dd`, no `flashit`. That bricks the unit.
- **Never** `mount -uw /mnt/EFS_RO`, never write `/mnt/HBpersistence`, never kill
  `CicHighEceUsaRoot`. No boot persistence artifacts.
- **Never** use `slay -h HmiMain` and never set `NO_HMI_WATCHDOG` (HMI liveness
  watchdog, ~30 s to reboot).
- Every display-touching run goes under `p_guard --cid 301 --pid <pid> --timeout N`.
- Binaries and records live in `/mnt/hbuser/tmp`; records must be on the **same
  filesystem as the CWD** (otherwise `errno=18 EXDEV`).
- Every SSH command needs
  `export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib` — `/etc/profile` is not sourced.
- Shell tooling on the unit is limited: `chmod` is `/mnt/EFS_RO/opt/bin/chmod`, `sleep` is
  `/mnt/EFS_RO/bin/sleep`, `grep` is `/mnt/EFS_RO/opt/bin/grep`; `head`, `tail`, `df`, `rm`,
  `uname`, `id`, `pidof` are **absent**.
- Input probes are **human-supervised only**: say exactly what to press and how far apart
  in chat, ask for an explicit go-ahead, never bury instructions in shell comments (the
  transport only shows output when a command finishes).
- Label every claim **PROVEN / INFERRED / UNTESTED** in anything you write.

## 6. Files that matter

| path | what it is |
|---|---|
| `out/gfx/p_bench_main.c` | the benchmark that produced §2. Add phases here. |
| `out/gfx/qnx_backend.c` | backend; has `cf_qnx_gfx_vfb_direct()` (real VFB address helper) |
| `out/gfx/lmgr.c` | `cf_lmgr_present` / `present_rect`; `CF_PRESENT_STATS=1` splits phases |
| `out/gfx/p_layers_main.c` | layer inventory probe — the file to extend for step 1 |
| `out/doom/dg_qnx.c` | Doom `DG_*` layer: `DG_DrawFrame` is where presentation happens |
| `out/build-gfx.sh`, `out/build-doom.sh` | docker toolchain (`bmw-cic-sh4-sdk:qnx632`) |
| `bench/doom-run.ksh`, `bench/a26-*.ksh` | guarded run scripts, reusable pattern |
| `docs/DOOM-PORT.md` | the port itself: DG mapping, input mapping, risks |
| `private/FINDINGS.md` §0.4.4–§0.4.11 | hardware-proven display/input record |
| `docs/LEDGER.md` | every open item, one line each |

## 7. What "done" looks like

- A measured hardware-blit frame time on the unit (single-digit ms expected), **or**
  a documented verdict that no fast full-screen CPU path exists and the DSP plane is
  the only route.
- `DOOM_STATS` reporting ≥15 fps with input latency below one frame, **or** a written
  decision to stop at decision C.
- The HMI restored after every run, and no new row in the ledger left ambiguous.

---

## CORRECTION 2026-12-17 — §2's conclusion is not supported by the bench that produced it

**What was wrong (PROVEN by reading the code):** every "update" row in §2 called
`lmgr.ops->update` = `update_()` in `out/gfx/qnx_backend.c`, which does a **full
1280×480 `gf_draw_blit2` + `gf_draw_flush` from host staging before** `lmgrUpdateVfb`.
`lmgrUpdateVfb` was never timed alone. The "direct VFB write, then update" row also
re-blitted staging over the direct write.

**What the logged numbers actually say (INFERRED, strong):** the `rect200x100` row
calls the **same** `lmgrUpdateVfb(301)` (`update_rect_` only shrinks the *blit*) and
took **55 ms**. So `lmgrUpdateVfb` costs ≤ ~55 ms, and the 1.1 s tracks blit area:
614,400 px × ~1.8 µs ≈ 1.1 s. Conclusions 1, 2 and 4 of §2 are withdrawn pending
the v2 run; conclusion 5 (AA via DSP) is unaffected but no longer *follows* from §2.

**New candidate fast path (UNTESTED):** a 320×200 surface in Carmine VRAM
(`gf_surface_create`), CPU-written per frame (256 KB, not 2.4 MB), upscaled by the
GPU with `gf_draw_blitscaled` (both prototypes recovered — `GF-API-PROTOTYPES.md`
addendum 2026-12-17), then `lmgrUpdateVfb`. No layer handle needed.

**The test:** `out/p_bench` v2 (rebuilt 2026-12-17, phases A–I, each isolating one
cost). Run it from the Mac so the transcript lands in `private/captures/bench/`:

```
bench/cic-capture.sh pbench --push out/p_bench --push out/p_guard --run bench/pbench-run.ksh
```

Read first: `A_upd_only` (the number §2 never had), `B_blit2_full` (expected ~1.1 s
if the theory holds), `G_scaled_vram`, `I_summary fps=`. §4's step 1 (`p_layers`
flags=1) is demoted to a fallback.

## RESULTS 2026-12-17 — p_bench v2/v3/v4 on the unit (PROVEN-HW)

Transcripts: `private/captures/bench/20261217T061446Z-pbench-v2.log`, `…061926Z-pbench-v3.log`,
`…062132Z-pbench-v4.log`; the 12-16 outputs are in `private/captures/bench/20261217T061315Z-prior-runs-20261216/`.

| operation | cost | engine |
|---|---|---|
| `lmgrUpdateVfb(301)` alone | **13–17 ms** | — |
| `blit2` 1280×480 from **our uncached `gf_surface_attach` staging** | ~550 ms | software (CPU over PCI) |
| old `update_()` = that blit **for each of the 2 VFBs** + update | ~1.1 s | ← the original "fixed 1.1 s" |
| CPU 32-bit writes into any VRAM (VFB or own surface) | ~4.8 MB/s | PCI PIO |
| `gf_draw_rect` 1280×480 fill on the VFB | **2 ms** | **hardware** |
| `blit2` 320×200 VRAM surface → VFB | ≤1 ms | **hardware** |
| `gf_draw_blitscaled`, any source/flags | 500–750 ms | software — not usable |
| `gf_surface_create(flags=8)` | host memory: sid −1, paddr 0, user vaddr | — |
| `blit2` 1280×480 **flags=8 surface → VFB** | **58–75 ms (~38 MB/s)** | DMA (INFERRED from speed) |
| CPU pattern write into the flags=8 surface, full frame | ~30 ms | — |
| **full pipeline** write + blit2 + update, 30 frames | **avg 100 ms → 9.64 fps**, readback **0/270 mismatches** | — |
| 480 × `blit2`(1280×1) rows from the flags=8 surface | 73 ms (~150 µs/call) | per-call cost rules out a row-replication scaler |
| `gf_surface_create(flags=0x40)` | rc 2 | not available without zone setup (INFERRED) |

**Conclusions.** (1) `lmgrUpdateVfb` was never the problem. (2) The present path's cost
was our own staging: uncached memory wrapped with `gf_surface_attach` forces the software
copy, and the backend paid it once per VFB. (3) A `gf_surface_create(flags=8)` source
moves a full frame in ~64 ms with correct pixels (no cache-coherency failure at 270 sampled
points). (4) The GPU will not scale for us, so the CPU keeps doing the 4×/2.4× upscale.
**Expected Doom (INFERRED):** engine render + ~12–30 ms upscale + ~64 ms blit + ~8 ms update
≈ 7–9 fps full-screen, versus 0.9 today. Decision C is no longer forced by this result.

## Doom on the fast path — 2026-12-17 (PROVEN-HW unless marked)

* `doom-v2` (`private/captures/bench/20261217T063416Z-doom-v2.log`): **15.3 fps** average over 180 s
  (engine 10.5 ms, upscale 8.6 ms, present 44 ms; 640×480 centred). Input decoded (pad 34,
  knob 114, rotation 258); 14 events dropped → queue raised 32 → 128; `doom-v3`: drop 0, 14.1 fps.
* Colour: the user saw a red cast. Snapshots (`…064123Z-doom-snap/`) proved canvas == VFB
  byte-exact; `p_bench` v5 proved the compositor wants `0xRRGGBBAA` (FINDINGS correction
  2026-12-17). The scaler now writes `(px << 8) | 0xFF`; the original port's R/B "swizzle" was
  wrong from the start and was hidden by the old software blit's conversion.
* **Confirmed on the panel (`doom-v4`, user observation):** calibration bars written as
  `0xRRGGBBAA` showed RED | GREEN | BLUE, and Doom's colours are correct. Colour issue closed.
* **Hard keys reach the HMI while Doom runs** (`doom-v4`: 23 hard-key events, which Doom ignores). The
  user pressed **NAV** and the HMI took the screen back (USER-OBSERVED); Doom kept rendering
  underneath until its time cap (log: `exit: time cap`). INFERRED mechanism: the navigation app's
  displayables (3D map, Carmine memzones 3–7) are shown over cid 301. All controller input is
  shared — knob/pad also drive the hidden HMI. Mitigation planned: periodic re-`show(301)`
  (as `p_plane --reassert 500`, A25) and logging hard-key codes with timestamps.

## CLOSED 2026-12-17 — doom-v5 result and stop decision (PROVEN-HW)

* `doom-v5` (`private/captures/bench/20261217T072639Z-doom-v5.log`) ran a present thread with two canvases. Result: **13.7 fps**. Engine time went from 11 to 27.4 ms, present from 44 to 60.7 ms, CPU 61%. Overlap does not help on the single SH-4 core.
* Re-assert: 107 calls, 0 failures. 23 hard-key events were logged. Exit by long BACK press: `rc=0`, overlay released.
* **Stopped by user decision:** colours and input work, and 0.9 → ~15 fps (×16). The 20–30 fps target is above the ~21 fps transfer + update ceiling at 640×480. The full measured reference is now `DISPLAY-PERFORMANCE.md`; this file remains the investigation history.
