# Can SDL render into our layermanager VFB?

Static analysis only. No car, no network. Target: `third_party/BMWDoom_0.2/libSDL_g.so.1`
(2,428,802 B, ELF32 SH-4, `e_type=3`, section headers **present**, `.symtab` **present**,
DWARF **v2** present: `.debug_info` 1,261,189 B / `.debug_line` 103,359 B / 64 CUs).

Labels: **PROVEN** = the instruction, symbol, reloc or string was read out of the file.
**INFERRED** = reasoning beyond what was read.

Scratch / tooling (reproducible): `$TMPDIR/opencode/sdlprobe/` — `syms.py`, `calls.py`,
`resolve.py`, `ann.py`, `doom.py`, `sdl.dis`, `doom.dis`, `sdl.dwarf.txt`.
Disassembly by the QNX 6.3.2 SDK's own `sh-unknown-nto-qnx6.3.0-objdump`
(objdump 2.12.1qnx-nto) run in the existing `bmw-cic-sh4-sdk:qnx632` container.

---

## 0. Verdict

**Cooperative is NOT possible with SDL's video driver, as shipped — but the reason is
narrower and more useful than "SDL owns the screen".**

`qnxgf_videoinit` never creates a surface and never calls `lmgr*`. It:
`gf_dev_attach` → `gf_display_attach` → `gf_layer_attach(layer index **2**, flags 1)` →
set viewports → **`gf_surface_attach_by_sid(&surf[0], dev, 2)`** → `gf_layer_update` →
`gf_layer_enable`.

So the driver is *already* "attach a surface you did not create and draw into it" — the
same shape as our path. The one thing that breaks us is that the SID is a **compile-time
constant**: `mov #2,r6` (front) and `mov #3,r6` (back) at every one of the five call
sites. There is no env var, no config file, no exported setter and no `SDL_Window` field
that reaches it. It also attaches layer 2 and enables it, i.e. it takes the layer itself,
not a displayable. That is why the third-party package needs `slay -h HmiMain`: not
because SDL demanded exclusivity, but because SDL drives a layer that layermanager is
compositing, and the two cannot both own it.

Which makes the honest verdict three-part:

| claim | verdict |
|---|---|
| SDL's **video driver** renders into a surface we supply (our VFB SID) | **No** — not by configuration. Only by patching/interposing (N caveats, §6 option C). |
| SDL's **video driver** can be used at all without the `slay` contract | **No** — it attaches + enables layer 2 unconditionally in `SDL_Init(SDL_INIT_VIDEO)`; even `bmw_doom`, which calls nothing but `SDL_Init`/`SDL_PollEvent`, still pays for it. |
| **GLES** can render into our VFB inside the cooperative path | **Yes in principle, without SDL** — EGL is inside libgf, and the EGL native *window* is a `gf_3d_target_t` built over a `gf_layer_t` + `gf_surface_t[]`. We already hold the surface. §6 option B. |
| **SDL the library** (surfaces, blitters, events, timers) | **Always available** — independent of the video driver. §6 option A. |

The decisive symbol+site, in one line:

```
qnxgf_videoinit+0x4da   0xa7eaa: bsrf  ->  gf_surface_attach_by_sid
                        args: out=&priv->surfaces[0], dev=*(priv->dev), sid=r6=2   (mov #2,r6 @0xa7ea6)
```

---

## 1. What this library actually is (and is not)

It is **not a thin video driver shim**. `libSDL_g.so.1` is SDL2 (it has
`SDL_CreateWindow`, `SDL_CreateRenderer`, `SDL_RenderPresent`, `SDL_compat.c`, …)
**statically linked with the GF client library, EGL and GF3D**:

- 1,493 FUNC symbols; 2,556 symbols across `.symtab`+`.dynsym`; `.text` = 760,608 B.
- It *defines* `gf_dev_attach`, `gf_surface_create_layer`, `gf_display_query`,
  `gf_layer_*`, `gf_vcap_*`, `gf_3d_*`, `iod_*` — the whole GF client.
- It *defines* 32 `egl*` functions (`eglGetDisplay` … `eglCreatePbufferFromClientBuffer`).
- `DT_NEEDED` = `libGLES_CM.so.1`, `libhiddi.so.1`, `libsocket.so.2`, `libc.so.2`.
  **No `libgf.so.1`** — the GF client is baked in. (PROVEN, `probes/elf_exports.py --needed`)

Consequence for us: a process that loads this library has *its own* GF client instance,
separate from the unit's `/usr/lib/libgf.so.1`. Both can talk to `/dev/io-display`, but the
layer is a single-owner resource either way.

### Recovered source structure (PROVEN — strings + DWARF CU names)

Build: GCC 3.3.5 (qnx-nto), tree `C:/QNX632/ide4-workspace/SDL` (64 CUs). The video backend:

```
src/video/SDL_video.c               src/video/SDL_surface.c  SDL_RLEaccel.c  SDL_blit*.c
src/video/qnxgf/SDL_qnxgf.c         <- SDL_VideoInit path, windows, GL context
src/video/qnxgf/SDL_gf_render.c     <- gf_createrenderer (2D renderer)
src/video/qnxgf/SDL_gf_input.c      <- hiddi input
src/video/qnxgf/SDL_gf_opengles.c   <- GLES proc-address table
src/video/qnxgf/SDL_gf_pixelfmt.c   <- qnxgf_sdl_to_gf_pixelformat / _gf_to_sdl_
src/video/qnxgf/SDL_qnxgf.h         src/video/qnxgf/SDL_gf_render.h
src/video/SDL_renderer_sw.c         src/video/SDL_renderer_gles.c
```

Driver entry points (all PROVEN symbol addresses):

| symbol | addr | size |
|---|---|---|
| `qnxgf_bootstrap` (OBJECT, the `SDL_VideoDevice` ctor) | `0xd2188` | 16 |
| `qnxgf_available` | `0xa7580` | 88 |
| `qnxgf_create` | `0xa763c` | 916 |
| `qnxgf_videoinit` | `0xa79d0` | 2236 |
| `qnxgf_videoquit` | `0xa828c` | 456 |
| `qnxgf_getdisplaymodes` / `setdisplaymode` | `0xa8454` / `0xa88c0` | 1132 / 1720 |
| `qnxgf_createwindow` / `destroywindow` | `0xa9086` / `0xa9482` | 774 / 210 |
| `qnxgf_gl_loadlibrary` / `gl_createcontext` / `gl_makecurrent` / `gl_swapwindow` | `0xa95b0` / `0xa9944` / `0xaa940` / `0xaaa4e` | … / 4092 / … / 94 |
| `gf_createrenderer` (2D renderer, `SDL_gf_render.c`) | `0xa1948` | — |
| `gf_surface_attach_by_sid` (GF client impl.) | `0xc6900` | 340 |

`qnxgf_available` is a probe: `gf_dev_attach(&dev, 0, &info)`; success ⇒ detach, return 1.
**The only compiled-in video driver is qnxgf** (no `dummy` driver symbols or strings in the
build). So any `SDL_Init(SDL_INIT_VIDEO)` in this process attaches `/dev/io-display`.
(PROVEN)

---

## 2. `SDL_VideoInit` → `qnxgf_videoinit`, instruction by instruction

`SDL_VideoInit @0xb3dc4` selects the bootstrap and calls `qnxgf_create` → `qnxgf_videoinit`.
The install-site is PROVEN: reloc slot `0xd2afc` (`.rela.data`) holds `qnxgf_videoinit`
and `0xd2b00` holds `qnxgf_videoquit` — the driver's `VideoInit`/`VideoQuit` function
pointers, installed by `qnxgf_create`.
Full call list inside `qnxgf_videoinit` (0xa79d0–0xa828c), in order, target verified from
PLT stub or symbol (PROVEN):

```
0xa7bf4  gf_display_query                 ; no display -> "GF: Display query failed" (0xcc9f0)
0xa7c5a  qnxgf_gf_to_sdl_pixelformat
0xa7d0a  gf_display_attach(&priv->display, <dev>, display_index, 0)
0xa7d8e  gf_layer_attach(&priv->layer, <display>, 2, 1)        ; mov #2,r6 ; mov #1,r7
0xa7e5c  gf_layer_set_src_viewport(...)
0xa7e90  gf_layer_set_dst_viewport(...)
0xa7eaa  gf_surface_attach_by_sid(&priv->surfaces[0], dev, 2) ; mov #2,r6
0xa7f6a  gf_layer_update(...)
0xa7f86  gf_surface_free(...)                                  ; error path
0xa7fa8  gf_layer_disable(...)                                 ; error path
0xa802c  gf_layer_enable(...)
0xa8048  strlcpy / 0xa8094 strlen / 0xa80a2 strncmp            ; mode-name filtering
0xa81a6  SDL_AddVideoDisplay(...)
0xa81bc  getenv(...)                                           ; "SDL_VIDEO_GF_REFRESH_RATE" (0xccac4)
0xa81e0  sscanf(...)
0xa8200  qnxgf_getdisplaymodes(...)
0xa821c  gf_addrenderdriver(...)
0xa8224  gf_addinputdevices(...)
```

Answers to the question as posed:

- **A `gf_dev`? Yes** — `gf_dev_attach` is called once, from `qnxgf_create` at `0xa76d4`
  (and from `qnxgf_available` at `0xa759c` as a probe). The device node string is
  `/dev/io-display` / `/dev/io-display/%s` (0xcdf58 / 0xcdf68) inside the GF client. (PROVEN)
- **Its own display?** No — `gf_display_attach`. It attaches display 0; nothing is created.
- **A displayable registered with layermanager?** No. **Zero** `lmgr*` symbols, zero
  `layermanager`/`lmgr` strings, in `.dynsym`, `.symtab`, `.rodata` and DWARF. (PROVEN —
  the strong form: there is no PLT stub through which `lmgr*` could be called.)
- **A surface it owns?** No. It never calls `gf_surface_create*` from SDL code; the only
  `gf_surface_create_layer` / `gf_surface_create` call sites in the whole library are
  **inside `gf_3d_target_create`** (`0xbeb1a`, `0xbeb98`, `0xbebbc`), i.e. GF3D's own
  allocator, not the SDL video path. (PROVEN)

So the model is: *attach the display, attach a hardware layer, attach the layer's
pre-existing surfaces by SID, draw, `gf_layer_update`, `gf_layer_enable`.*

---

## 3. The pivot: where `gf_surface_attach_by_sid` is called, and with what SID

GF client implementation (`0xc6900`) resolves the call to `iod_surface_get_by_sid`
(`.rela.text` at slot `0xc6a3c`): it asks the **io-display server** for a surface that
already exists by its SID, then fills a client-side `_gf_surface` (0x90 B) from
`gf_surface_get_info`. It is a *lookup of an existing server-side surface*, not creation.
(PROVEN)

All five call sites in the library (PROVEN, exact args read):

| # | site | caller | out pointer | SID argument |
|---|---|---|---|---|
| 1 | `0xa7eaa` | `qnxgf_videoinit` | `priv+0x158` (surfaces[0]) | `mov #2,r6` — **2** |
| 2 | `0xa8e92` | `qnxgf_setdisplaymode` | `priv+0x158` | `mov #2,r6` — **2** |
| 3 | `0xa9b52` | `qnxgf_gl_createcontext` | `priv+0x158` | `mov #2,r6` — **2** (front) |
| 4 | `0xa9bb4` | `qnxgf_gl_createcontext` | `priv+0x15c` | `mov #3,r6` — **3** (back, only if `*(priv+32) > 1`) |
| 5 | `0xa1d18` | `gf_createrenderer` | `arr + 4*index + 8` | `index==0 ? 2 : 3` |

Site 5 is the clearest read of the intent (PROVEN):

```
0xa1cc4  mov #0,r1 ; mov.l r1,@(28,r14)        ; index = 0
0xa1cd2  cmp/hs r1,r2 ; bf ...                 ; index < count ?
0xa1cdc  tst r1,r1 ; bf 0xa1ce8
0xa1ce0  mov #2,r1 ; mov.l r1,@(48,r14)        ; index == 0 -> sid = 2
0xa1ce8  mov #3,r1 ; mov.l r1,@(48,r14)        ; otherwise  -> sid = 3
0xa1cfc  bsrf -> printf("creating surface at index: %d with id:%d\n")  ; 0xcb168
0xa1d18  bsrf -> gf_surface_attach_by_sid(&surfaces[index], *(priv->dev), sid)
0xa1dda  bsrf -> gf_surface_get_info(...)
```

And the error string confirms the semantics and the stakes — it is referenced from four of
the five sites (the renderer prints its own debug line instead). PROVEN, string at
`0xcca60`, referenced at `0xa7f0e`, `0xa8eb8`, `0xa9b78`, `0xa9bda`:

```
"GF: Can't attach to main layer surface (sid %d) at init (%d)\n"
```

**Who supplies the SID?** The io-display server, from the surfaces the graphics driver
pre-creates per layer (QNX `graphics.conf` per-layer `surfaces=N`). SDL assumes they are
called 2 and 3 on this configuration, and hard-codes that. **Our VFB SID is not 2 or 3**:
`lmgrGetVfb(cid, out[3])` returns the SID in `out[0]` and the project's own emulator run
observed `{66, -1, 10}` (`third_party/cic-plugin-framework/docs/gfx-lvgl.md:70`). So SDL's
constant cannot land on our displayable. (SID-2/3 assumption = PROVEN; "our SID ≠ 2/3"
= INFERRED from SID 66 in the emulator, worth one read-only check on the car.)

---

## 4. Injection-point audit — all negative

Searched all three ways: strings in `.rodata`, `getenv` call sites with their GOT-relative
string literal resolved, and every exported setter. PROVEN unless marked.

| candidate | result |
|---|---|
| env var for SID / display / layer | **none**. The complete `SDL_*` env vocabulary in the build: `SDL_VIDEODRIVER`, `SDL_VIDEO_RENDERER`, `SDL_VIDEO_RENDERER_SWDRIVER`, `SDL_VIDEO_GF_REFRESH_RATE` (0xccac4, the *only* GF-specific one — parsed with `sscanf` at 0xa81e0 for the refresh rate), `SDL_OPENGL_LIBRARY`, `SDL_OPENGLES_LIBRARY`, `SDL_VIDEO_WINDOW_POS`, `SDL_VIDEO_CENTERED`, `SDL_VIDEO_ALLOW_SCREENSAVER`, `SDL_BLIT_CPU_FEATURES`, plus the audio set. |
| config file read by the driver | **none**. No `open()`/`open64()` in the library at all; the single `fopen` is SDL's BMP/RWops path, not the driver. (PROVEN: call census, 4,701 resolved sites) |
| exported setter taking surface/SID/display | **none**. No function in the library takes a SID except `gf_surface_attach_by_sid` itself; nothing in the `qnxgf_*` family accepts a pre-made surface. |
| render into caller-provided buffer (video path) | **no** — the surface handle always comes from the SID lookup. |
| `SDL_Window`'s `driverdata` influencing the SID | **no**. `qnxgf_createwindow @0xa9086` allocates a 0x498 B block and stores `eglGetDisplay(*qnxgf)`/`eglInitialize` only; there is no surface in it at creation time. |

---

## 5. GLES

**EGL is libgf's own.** On the unit, `libgf.so.1` exports 39 `egl*` symbols
(prior audit, `SYMBOL-USAGE-AUDIT.md:54`); this library carries the same implementation
statically (32 `egl*` exports, `egl_register_apis @0xc7500`). It is *not* EGL-on-a-window-
system: **the EGL display is the GF device**. `qnxgf_createwindow` does
`eglGetDisplay(*qnxgf)` (`0xa92c6`, first field of the driver data is the `gf_dev_t`)
then `eglInitialize`. (PROVEN)

Context/surface sequence in `qnxgf_gl_createcontext` (`0xa9944`, 4092 B) — PROVEN order:

```
0xa9a90  gf_layer_attach(&priv->layer, <display>, 2, 1)
0xa9b10  gf_layer_set_src_viewport
0xa9b3c  gf_layer_set_dst_viewport
0xa9b52  gf_surface_attach_by_sid(&priv->surfaces[0], dev, 2)
0xa9bb4  gf_surface_attach_by_sid(&priv->surfaces[1], dev, 3)     ; if *(priv+32) > 1
0xa9c36  gf_layer_update
0xa9ce8  gf_layer_enable
0xa9d2a  qnxgf_sdl_to_gf_pixelformat
0xaa010  eglChooseConfig
0xaa55e  eglCreateContext
0xaa5da  gf_3d_target_create(&info{w,h,format}, layer, &surfaces[0], count)
0xaa68c  eglCreateWindowSurface(display, config, window, attribs)
0xaa70a  eglMakeCurrent(display, surf, surf, ctx)
0xaaa4e  (swap) glFinish + eglSwapBuffers(display, surf)
```

*(the `glFinish`/`eglSwapBuffers` pair is `qnxgf_gl_swapwindow @0xaaa4e`)*

**Which surface type? A window surface — never pixmap, never pbuffer.**
`eglCreatePixmapSurface` (`0xc2c80`) and `eglCreatePbufferSurface` (`0xc2dc0`) exist in the
library and have **zero** call sites anywhere. (PROVEN)

**What is the native "window" object?** A `gf_3d_target_t`. Proof — teardown calls
`gf_3d_target_free` on the very field that was passed as the native window (PROVEN):

```
0xaa6a0  mov.l @(12,r14),r1    ; r1 = window->driverdata
0xaa6a2  mov.l @(4,r1),r1      ; r1 = driverdata+4  <-- the native window given to EGL
0xaa6a6  bsrf -> gf_3d_target_free
```

and `eglCreateWindowSurface`'s 3rd argument is that same `driverdata+4` (`0xaa680:
mov.l @(4,r1),r1` just before the call). `gf_3d_target_create` therefore binds a
**layer + an array of `gf_surface_t`** into a render target, and EGL binds that.

This is the whole ballgame: **the GL drawable is a gf surface, and the gf surface came from
`gf_surface_attach_by_sid`.** Give it a different surface and GL renders there.

Caveat (INFERRED, must be checked): `gf_3d_target_create` internally calls
`gf_surface_create_layer` (`0xbeb1a`, `0xbeb98`) and `gf_surface_create` (`0xbebbc`), so it
can allocate its own buffers; we would have to verify by test that a target built over a
*VFB-backed* surface really scans out through our displayable rather than through a private
buffer.

GLES entry points themselves come from `libGLES_CM.so.1` (`dlopen` in
`qnxgf_gl_loadlibrary @0xa95b0`, error string "GF: Failed to locate OpenGL ES library"
0xccbd4 at `0xa961a`). (PROVEN)

---

## 6. Concrete options for us, ranked by risk

### A. SDL as a library only — no video driver, no display ownership. **Lowest risk.**
- Do **not** call `SDL_Init(SDL_INIT_VIDEO)`. Use `SDL_CreateRGBSurfaceFrom` over the
  pixels we already have from our mapped VFB, plus the blit engines
  (`SDL_UpperBlit`/`SDL_LowerBlit`/`SDL_SoftStretch`/`SDL_ConvertSurface`), `SDL_FillRect`,
  and SDL timers/threads if useful (`SDL_BlitSurface` is a macro for `SDL_UpperBlit` here —
  it is not a separate symbol).
- **PROVEN**: `SDL_CreateRGBSurfaceFrom @0xb0774` calls `SDL_CreateRGBSurface(0,0,0,…)`
  (so no pixel allocation), then ORs `surface->flags |= 1` (`SDL_PREALLOC`) at
  `0xb07be`–`0xb07c2` and stores the caller's pixel pointer into `surface->pixels` (offset
  20) at `0xb07c6`–`0xb07c8`; pitch into offset 16 at `0xb07d8`. It frees nothing of ours.
  Also present: `SDL_FillRect @0x9e3da`, `SDL_LockSurface @0xb1694`,
  `SDL_UpperBlit`/`SDL_LowerBlit`/`SDL_SoftStretch`, `SDL_CreateRGBSurface @0xb02b4`,
  and `src/video/SDL_renderer_sw.c`.
- Keeps our exact present path (`gf_context_set_surface` + `gf_draw_blit2` +
  `lmgrUpdateVfb`). No `slay`, no watchdog flag, no layer attach.
- Cost: no GPU. 2D blits are CPU work (SH4). No GLES via SDL.
- Note: `SDL_CreateRenderer` needs a window → needs video → not usable in this mode. Use
  surfaces + our own blits.

### B. GLES in the cooperative path, using libgf's EGL directly — **medium risk, highest payoff.**
Mirror `qnxgf_gl_createcontext` but *without* the layer grab, on the surface we already own:
```
(our existing) lmgr* + gf_surface_attach_by_sid(&vfb, dev, our_sid)
gf_3d_target_create(&info{w,h,gf_format}, our_layer_or_0, &vfb, 1)
eglGetDisplay(gf_dev); eglInitialize; eglChooseConfig; eglCreateContext
eglCreateWindowSurface(display, config, target, 0); eglMakeCurrent
… draw …
eglSwapBuffers  (or glFinish + lmgrUpdateVfb if we keep presenting ourselves)
```
- Every one of those calls is PROVEN to exist and to be used together in the SDL path on
  this silicon — we are only changing *which* surface the target is built over.
- Open questions (INFERRED): does `gf_3d_target_create` accept a non-layer surface without
  allocating its own? Does `eglSwapBuffers` imply a layer update (i.e. would we still need
  `lmgrUpdateVfb`)? Does EGL require the layer to be attached/enabled at all?
- This is the only route that gives us GLES *and* keeps `HmiMain` alive.

### C. Interpose SDL's GF calls so its video driver uses our SID — **high risk, needs N caveats.**
- PROVEN that it is at least *possible* in principle: SDL's internal GF calls go through
  the PLT (`0xa7e8e` loads a PR-relative literal → stub `0xe1d8` = `gf_surface_attach_by_sid`
  JMP_SLOT), and the symbols are default-visibility exports. So `LD_PRELOAD` interposition
  of `gf_surface_attach_by_sid`, `gf_layer_attach`, `gf_layer_enable`, `gf_layer_update`,
  `gf_surface_free` is the mechanism to rewrite SID 2/3 → our SID and no-op the layer ops.
- Caveats: (1) the loader must actually preempt a library's call to its own export — QNX
  `ldqnx.so.2` `LD_PRELOAD` behaviour is INFERRED, untested; (2) we would have to interpose
  *every* layer-touching call or SDL still enables layer 2; (3) two GF clients in one
  process (SDL's bundled + the unit's); (4) we are now maintaining a shim against a closed
  third-party binary; (5) any missed call = display corruption or the watchdog.
- Reasonable only if B fails and we decide GLES is worth it.

### D. Copy the Doom contract (`slay -h HmiMain` + watchdog flag). **Rejected.**
- It is exactly the failure class our design exists to avoid: if our app crashes while
  `HmiMain` is suspended, the car reboots.
- Worth recording that the contract is a *consequence*, not a preference: `bmw_doom`
  imports only four SDL functions (`SDL_Init`, `SDL_PollEvent`, `SDL_PushEvent`,
  `SDL_FreeSurface` — PROVEN from its undefined `dynsym`) and does all drawing through its
  own statically-linked GF client (`gf_dev_attach`/`gf_layer_attach`/
  `gf_surface_attach_by_sid`/`gf_surface_create`/`gf_surface_get_info` at `0x807c*`–`0x807f*`,
  its own `iod_*` client). It still needs `slay` — because `SDL_Init(VIDEO)` attaches and
  enables layer 2 on its own. (PROVEN for the calls; the causal link slay↔layer-grab is
  INFERRED and is precisely what test T2 measures.)

### E. Fork/patch the driver's two constants and rebuild. **Not available.**
We have the binaries and the QNX 6.3.2 SDK, but not the SDL source tree that produced
`C:/QNX632/ide4-workspace/SDL`. No source ⇒ no patch ⇒ this is option C or nothing.

---

## 7. What has to be tested on the car

All READ-ONLY or EPHEMERAL (`/tmp`), no `slay`, no `/HBpersistence` writes, no
`NO_HMI_WATCHDOG` flag. **If a test needs the watchdog flag, the test is wrong — stop.**

| # | test | what it proves | abort criteria |
|---|---|---|---|
| **T1** | READ-ONLY: register our displayable as usual, log `lmgrGetVfb` `out[3]`; then `gf_surface_sidlist` / `gf_layer_query` on the display to enumerate existing SIDs and their geometry. | Whether SID 2/3 are the display server's main-layer surfaces and whether our VFB SID is anything else (expected 66-ish). Kills or confirms option C's premise for free. | — |
| **T2** | EPHEMERAL: a `/tmp` binary that calls only `SDL_Init(SDL_INIT_VIDEO)` and `SDL_Quit()`, **no `slay`**, no drawing. Watch the HMI for 60 s (flicker? layer off? reboot? watchdog?). | That `SDL_Init(VIDEO)` alone grabs layer 2, and whether that is visible/benign while `HmiMain` is alive. This is the honest measurement of SDL's footprint and the thing that justifies or kills options C/D. | any HMI visual loss, any reboot, any slog chatter from the watchdog |
| **T3** | EPHEMERAL: option A — `SDL_CreateRGBSurfaceFrom(our VFB pixels)` + `SDL_FillRect`/`SDL_BlitSurface` + our existing `lmgrUpdateVfb`. No `SDL_Init(VIDEO)`. | That SDL-the-library composes into our VFB with zero display coupling. | anything but clean present |
| **T4** | EPHEMERAL: option B — attach our VFB by SID, then `gf_3d_target_create` + `eglGetDisplay/ChooseConfig/CreateContext/CreateWindowSurface/MakeCurrent`, `glClear` to a colour, then our normal present. No `slay`, no layer attach of our own. | The whole point: GLES into our surface, `HmiMain` alive. Also measure: does it need `gf_layer_update`? does `eglSwapBuffers` suffice? CPU/latency on SH4. | HMI loss, watchdog, or a GL "success" that never appears on glass (⇒ the target is private, not scanned out) |
| **T5** | Only if T4 fails: option C behind an `LD_PRELOAD` shim, same abort criteria, plus a kill-switch that restores the real symbols and lets the app exit. | Whether preemption works on `ldqnx` and whether SDL video becomes cooperative. | any HMI loss |

Decision rule: **T3 works ⇒ we have a safe SDL path today (option A). T4 works ⇒ GLES
inside the cooperative path and SDL's video driver becomes unnecessary, not forbidden.**

---

## 8. Evidence index (addresses are file/link vaddrs in `libSDL_g.so.1`)

| what | where |
|---|---|
| `SDL_VideoInit` | `0xb3dc4` (984 B) |
| driver bootstrap object / create / videoinit | `0xd2188` / `0xa763c` / `0xa79d0` |
| `gf_dev_attach` call sites | `0xa759c` (`qnxgf_available`), `0xa76d4` (`qnxgf_create`) |
| `gf_display_attach` | `0xa7d0a` (`qnxgf_videoinit`) |
| `gf_layer_attach` (idx 2, flags 1) | `0xa7d8e`, `0xa8df2`, `0xa9a90` |
| **`gf_surface_attach_by_sid`** | `0xc6900` impl → `iod_surface_get_by_sid` (reloc `0xc6a3c`) |
| ├ videoinit, sid 2 | **`0xa7eaa`** |
| ├ setdisplaymode, sid 2 | `0xa8e92` |
| ├ gl_createcontext, sid 2 / sid 3 | `0xa9b52` / `0xa9bb4` |
| └ gf_createrenderer, index→2/3 | `0xa1d18` (`mov #2` `0xa1ce0`, `mov #3` `0xa1ce8`) |
| `gf_layer_enable` | `0xa802c`, `0xa8f12`, `0xa9ce8` |
| `gf_3d_target_create` → EGL window | `0xaa5da` → `0xaa68c`; freed at `0xaa6a6` from `driverdata+4` |
| `eglGetDisplay(*gf_dev)` | `0xa92c6` (`qnxgf_createwindow`) |
| `eglCreatePixmapSurface` / `eglCreatePbufferSurface` — **0 call sites** | `0xc2c80` / `0xc2dc0` |
| `SDL_CreateRGBSurfaceFrom` (prealloc path) | `0xb0774`, `flags |= 1` at `0xb07c0` |
| strings | `0xcca60` "Can't attach to main layer surface (sid %d) at init" · `0xcb168` "creating surface at index: %d with id:%d" · `0xcc98c` "Failed to initialize graphics driver" · `0xcc9f0` "Display query failed" · `0xccbd4` "Failed to locate OpenGL ES library" · `0xccac4` `SDL_VIDEO_GF_REFRESH_RATE` · `0xcdf58` `/dev/io-display` |
| source CUs | `…/SDL/src/video/qnxgf/SDL_qnxgf.c`, `SDL_gf_render.c`, `SDL_gf_input.c`, `SDL_gf_opengles.c`, `SDL_gf_pixelfmt.c` |
| negative results | 0 `lmgr*` symbols/strings; 0 `open()` in library; no `dummy` video driver; no SID/display env var |
