# Display & graphics performance on the CIC — measured reference (2026-12-17)

**Scope.** What it costs to put our own pixels on the CIC screen through the layermanager
(`lmgr*`) and Carmine `libgf` (`gf_*`) APIs. It covers what the hardware accelerates, what falls
back to software, the resulting ceilings, and what this means for future apps (Android Auto,
tools, overlays). Doom was the stress test that produced these numbers; Doom work is **closed**
at this point (see §6).

**Evidence labels** follow CLAUDE.md §8: **PROVEN-HW** = measured on this unit with a logged run
in `private/captures/bench/`; **PROVEN** = read from code or binaries; **INFERRED** = follows from
measurements but not directly observed; **UNTESTED**.

**Bottom line.**
- Full-screen CPU-rendered graphics are **slow on this unit by design, not by our bug**: about
  **10 fps** at 1280×480 and about **14–15 fps** at 640×480. Doom proves it.
- Small or partial updates (UI panels, text, status overlays) are cheap: the fixed cost per
  frame is a ~15 ms server update.
- Video must not go through this path. It belongs on the DSP plane (H.264 decode), which does
  not use the graphics engine at all.

---

## 1. Platform facts that drive the numbers

| Fact | Status |
|---|---|
| CPU: Renesas SH7785 (SH-4A), **single core**, QNX 6.3.2 | PROVEN |
| GPU: Fujitsu **Carmine** on PCI, 128 MB VRAM, 11 memzones (`carmine-l6-7534-1280x480.conf`); the navigation 3D map uses zones 3–7 | PROVEN |
| Display 1280×480; compositor = `layermanager` server (in the boot image at the start of `fs0p2.img`, see `LMGR-SERVER-FINDINGS.md`) | PROVEN |
| Our displayable: cid **301**, 1280×480, exclusive overlay; cid **256** = HMI. Shown with `lmgrShowDisplayables(cid, …, display=0)` | PROVEN-HW |
| The VFB the server hands us is **double-buffered**: the sid alternates on every `lmgrUpdateVfb` | PROVEN-HW (`pbench-v4`: sid 238/239 alternate) |
| VFB pixel word = **`0xRRGGBBAA`** (alpha in the low byte). DMA copies bytes unchanged; the old software blit silently converted `0xAARRGGBB` | PROVEN-HW (`pfmt` readback; user saw correct bars) |
| CPU access to VRAM goes over PCI as programmed I/O | PROVEN-HW (rate in §2) |

## 2. Measured cost of every operation (PROVEN-HW)

Sources: `private/captures/bench/20261217T061446Z-pbench-v2.log`, `…061926Z-pbench-v3.log`,
`…062132Z-pbench-v4.log`, `…065041Z-pfmt.log`.

| Operation | Cost | Runs on | Usable? |
|---|---|---|---|
| `lmgrUpdateVfb(301)` alone | **13–17 ms** (1–20 ms, avg 8.4, inside the pipeline) | server | yes — the fixed floor per frame |
| `lmgrShowDisplayables` (show / re-assert) | 5–17 ms | server | yes, sparingly |
| First commit after open (fills both VFBs + first show) | **~1.8 s, once** | — | one-time startup cost |
| `gf_draw_rect` fill, full 1280×480 on the VFB | **2 ms** | **GPU** | yes |
| `gf_draw_blit2` 320×200 **VRAM surface → VFB**, 1:1 | **≤1 ms** | **GPU** | yes |
| `gf_draw_blit2` 1280×480 **`gf_surface_create(flags=8)` canvas → VFB** | **58–75 ms (~38 MB/s)** | DMA (INFERRED from rate) | **yes — our present path** |
| CPU writes a full frame into the flags=8 canvas (host RAM) | ~29–30 ms (~80 MB/s) | CPU | yes |
| CPU 32-bit writes **directly into VRAM** (VFB or own VRAM surface) | **~4.8 MB/s** (full frame ~500 ms; 320×200 ~47 ms) | CPU over PCI | **no** for full frames |
| `blit2` 1280×480 from **uncached host memory wrapped by `gf_surface_attach`** | ~550 ms | software | **no** (this was the original "1.1 s") |
| `gf_draw_blitscaled`, any source (VRAM, flags 0/2/8/0x20, host) | **500–750 ms** | **software fallback** | **no** — the GPU does not scale for us |
| 480 × `blit2`(1280×1 rows) | 73 ms (~150 µs per call) | — | per-call overhead rules out scaling by row replication |
| `gf_surface_create(flags=0x40)` | rc 2 | — | not available (INFERRED: needs zone setup) |

**Full CPU-rendered frame, end to end** (write + blit + update, 30 frames, readback 0/270
mismatches; avg write 31 + blit 63.8 + update 8.4 ms): **~100 ms → 9.64 fps** at 1280×480 (`pbench-v4` `I_pipeline`).

## 3. How the cost is composed — and the ceilings

The present path is (PROVEN, `out/gfx/lmgr.c` + `qnx_backend.c`):

```
CPU renders into canvas (host RAM, gf_surface_create flags=8)
  → gf_draw_blit2 of the CHANGED rectangle → current VFB   (~38 MB/s)
  → lmgrUpdateVfb(301)                                      (13–17 ms)
  → server flips; next commit targets the other VFB
```

The first commit into each VFB must copy the whole canvas; after that, only the changed
rectangle is sent.

Per-frame time ≈ **produce** + **bytes ÷ 38 MB/s** + **~15 ms update**. On a single core
these add up; a separate present thread does **not** overlap them (measured, §6).

Upper bounds derived from §2 (INFERRED arithmetic, transfer + update only, rendering excluded):

| Updated region | Bytes | Transfer | + update | Ceiling |
|---|---|---|---|---|
| 1280×480 (full screen) | 2.46 MB | ~64 ms | ~79 ms | **~12 fps** (9.6 measured with rendering) |
| 640×480 (Doom 4:3) | 1.23 MB | ~32 ms | ~47 ms | **~21 fps** (14–15 measured with rendering) |
| 320×200 | 256 KB | ~7 ms | ~22 ms | ~45 fps |
| 400×100 (a UI panel) | 160 KB | ~4 ms | ~19 ms | ~50 fps |
| tiny (text line, cursor) | — | ~0 | ~15 ms | **~60 fps** (update floor) |

**Rule of thumb:** each full 1280×480 frame costs ~80 ms of transfer and update plus whatever
the CPU needs to draw it. Anything that redraws the whole screen continuously tops out at
~10 fps. Anything that redraws small regions behaves like a normal UI.

## 4. What does not help (all measured or proven; do not redo)

- **GPU scaling (`gf_draw_blitscaled`)** — software fallback, 500–750 ms (PROVEN-HW). The CPU
  has to upscale (Doom: 2× in ~10 ms).
- **Writing straight into VRAM** — 4.8 MB/s over PCI (PROVEN-HW). Always render in host memory
  and DMA.
- **Uncached host buffers via `gf_surface_attach`** — forces the software blit (~550 ms per frame)
  (PROVEN-HW).
- **A present thread** (render and present overlapped, two canvases) — 13.7 fps vs 14.1–15.3
  serial. Present time rose from ~44 to ~61 ms and engine time from ~11 to ~27 ms; CPU 61%
  (PROVEN-HW, `…072639Z-doom-v5.log`). INFERRED: the blit does not run asynchronously enough
  to overlap on one core, and the two threads contend.
- **`lmgrLockDisplay`** — a global batch-commit lock with no owner check; it would freeze our own
  updates and the HMI (INFERRED from the server's code, `LMGR-SERVER-FINDINGS.md`; not run).
- **Source/destination viewports** — crop/pan, no scaling (INFERRED from the server and driver
  code; not run).

**Not tried (the only remaining lever for full-screen speed):** CPU-write a 320×200 frame into a
**VRAM** surface (47 ms at 4.8 MB/s, already too slow) or DMA it into one, then let the GPU
scale. Since `blitscaled` itself is software, this is expected to fail (INFERRED). Doom is
closed, so it was not pursued.

## 5. What this means for future work

| Use case | Path | Expectation |
|---|---|---|
| **Android Auto / any video** | **DSP plane** (cid 28, H.264 to `/dev/dspipc`, LEDGER B23/A14) | Not limited by anything in this doc; decode is in the DSP (INFERRED, not yet run — B23 open) |
| Status overlays, menus, text, diagnostics | cid 301 canvas, commit only changed rectangles | Smooth (20–60 fps for small regions) |
| Full-screen static or slowly changing pages | cid 301 canvas, full commit when content changes | Fine: ~100 ms per full repaint |
| Full-screen animation or games | cid 301 canvas | **≤10 fps full screen, ≤15 fps at 640×480. Not a goal for this project** |

Implementation guidance (PROVEN in our code):
1. Allocate the canvas with `gf_surface_create(w, h, 0x1420, 0, flags=8)`; never attach your own
   memory.
2. Write pixels as `0xRRGGBBAA`. Give every canvas an opaque border/background, because a VFB's
   first commit copies the whole canvas.
3. Make every `lmgr*` call from **one thread**. The client keeps its connection per thread;
   another thread gets rc 4.
4. Commit only dirty rectangles via `cf_lmgr_commit(x,y,w,h)`; `lmgr.c` handles the
   double-buffer full-fill rule.
5. Budget ~1.8 s for the first frame.
6. Always run under `p_guard --cid 301` and restore with `show(256)`, unregister, disconnect.

## 6. The Doom stress test — record

| Run | Present path | fps | engine / scale / present (avg) | Log |
|---|---|---|---|---|
| 2026-12-16 (original) | uncached staging + software blit ×2 VFBs | **0.9** | — / 12 / 1151 ms | `…061315Z-prior-runs-20261216/` |
| doom-v2 | flags=8 canvas + DMA blit2, 640×480 centred | **15.3** | 10.5 / 8.6 / 44.2 | `…063416Z-doom-v2.log` |
| doom-v3 | + input queue 128 (drops 14 → 0) | 14.1 | 11.6 / 11.1 / 44.4 | `…064614Z-doom-v3.log` |
| doom-v4 | + colour fix `(px<<8)\|0xFF` (user-confirmed) | 14.1 | 11.1 / 11.5 / 44.6 | `…065308Z-doom-v4.log` |
| doom-v5 | + present thread, 2 canvases, re-assert 500 ms, BACK long-press exit | 13.7 | 27.4 / 10.2 / 60.7 (cpu 61%) | `…072639Z-doom-v5.log` |

**Outcome.** Native code renders and runs on the CIC with correct colours and working
controller input: a 16× improvement over the starting point. The original goal of 20–30 fps
is **not reachable** on this path: the ~21 fps ceiling at 640×480 (§3) is set by DMA bandwidth
plus the update floor, before any rendering. User decision 2026-12-17: stop here; games are not
a project goal.

**Doom's final state** (`out/doomgeneric_cic`, v5):
- 640×480 centred (`DOOM_SCALE=aspect`, or `fill`).
- Knob, pad and hard keys decoded from `/dev/ipc/ioc/ch4`.
- Screen re-asserted every 500 ms (`DOOM_REASSERT_MS`, 0 = off). Run parked only: this also
  covers HMI screens such as the reversing camera.
- Clean exit on a ≥1 s BACK press; v5 exited with `rc=0`.

## 7. Known issues and open items

| Item | Status |
|---|---|
| **The HMI still acts on all controller input** while our overlay is shown (reading `ch4` is a copy). NAV pulls the map over cid 301; the re-assert takes it back within ≤500 ms | PROVEN-HW (user-observed); input ownership is LEDGER **B28, open** |
| **`p_guard` direct fallback returns rc=3** after the app has already restored the HMI (`pfmt`, `doom-v5`). Harmless when the app exits cleanly. INFERRED risk: if an app died *without* restoring, this fallback might not rescue the screen | **UNTESTED** — verify the guard's crash path before relying on it |
| `ch4_resync` counts are high (hundreds to thousands per run) with `ch4_bad=0` and `drop=0` | INFERRED benign (frame-boundary scanning); input was not lost |
| DSP plane video (the AA path) has not been run with our own stream | LEDGER B23/A14, open |
| The layermanager server binary was wrongly recorded as absent from the dumps | corrected 2026-12-17 (LEDGER correction, `SCREENSHOT-FEASIBILITY.md`) |

## 8. Related documents

- `DOOM-PERF-HANDOFF.md`: the investigation history, including the withdrawn "fixed 1.1 s"
  claim and its correction.
- `DOOM-V5-REPORT.md`: present-thread design and the test plan.
- `LMGR-SERVER-FINDINGS.md`: lock/viewport/show prototypes and server behaviour.
- `GF-API-PROTOTYPES.md` (addendum 2026-12-17): `gf_surface_create`, `gf_draw_blitscaled`,
  `gf_draw_finish`.
- `LEDGER.md` B27 (closed by this doc), B28 (input, open), B23 (DSP video, open).
