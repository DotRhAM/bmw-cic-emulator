# M3b notes: the car's real layermanager on the 1-layer SM501 display (2026-12-18)

Labels: proven (real run this session / file), inferred, untested. No car access; car files came from `private/dumps/flash-20261215/fs0p2.img` (decompressed IFS in scratch) and `private/dumps/hdd-20261217/usr/lib/`.

## Result (proven)
`python3 emu/run/m3b-run.py --runs 3 --shell-check`: 3/3 PASS (`emu/run/m3b-runs.txt`): car `layermanager -c /etc/layermanager.cfg` running (`/dev/layermanager` appears, slog has no errors), client `m3bc` (car's `libproject_qnxapp_collect_srvlayermanager_client.so` + our out/gfx lmgr.c/qnx_backend.c) does lmgrComponentConnect, lmgrRegisterDisplayable(301,1280,480), lmgrGetVfb, gf blit canvas->VFB, lmgrUpdateVfb, lmgrShowDisplayables; QMP screendump matches 44/44 pixels. M3a regression `m3-run.py --runs 3`: 3/3 PASS (`m3-runs.txt`). `uname` shell check OK.
Layermanager starts and works with -v 3 under the rebuilt QEMU; an earlier build aborted (`cpu_pointer_wrap_notreached`) when layermanager ran with `-v 3+` (guest-triggerable QEMU abort, no longer reproduces after patches 0012-0017; reproduction was run-to-run deterministic before).

## Files
- IFS spec `emu/ifs/m3b.json` (m3 + `layermanager`, `libimg.so.1`, `libecpp-ne.so.4`, car `libproject_..._client.so`, `etc/layermanager.cfg`, `etc/m3b.sh`, `usr/bin/m3bc`, `m3bd`). Car binaries staged in `firmware/local/f13-us/carfs/ifs/` (local only). Car cfg copy: `firmware/local/f13-us/carfs/layermanager.cfg.car`.
- `emu/m3b/etc/layermanager.cfg` (single layer), `emu/m3b/etc/m3b.sh [lm|draw|diag]`, `emu/m3b/m3bc.c` (client), `m3bd.c` (blit diagnostic), `build.sh`, `run1.sh` (quick probe, `LMARGS`).
- Runner `emu/run/m3b-run.py` (copy of m3-run.py: boots m3b.ifs, types `ksh /etc/m3b.sh draw`, waits `M3BC-DRAWN`).
- Driver changes (`emulator/guest/drivers/devg-qsm501.c`): see below.

## Server facts (proven from strings + disassembly of layermanager.elf, `analysis/lmgr-server/srv.ann`)
- Started on the car as `/usr/bin/layermanager -c /etc/layermanager.cfg` (starter.cfg, prio 11). Needs libsocket, libgf, libimg, libecpp-ne, libc. Options (strings 0x32590): `-v <verbose>`, `-s <slog level>`, `-c <cfg>`, `-k <kernel trace>`. Verbose >=3 prints the init trace.
- cfg keys: graphicChip, splashScreen, disableBackground, supportedDisplays, supportedLayers, layersOrder, zone, informWinSim, setClockEnable, disableSnapshots, enableCache. layersOrder syntax `-<display>,<gf layer idx>,...` repeated per display (car: 8 indices; ours `-0,0`).
- graphicChip ids (fn 0x8057c5c...): CARMINE=1, CARMINE24=2, CARMINE16=3, FPGA=4, FPGA16=5, EMP=6, WINSIM=7, OMAP=8, INTEL=9. Per-chip layer roles: isVideoLayer: chips 1-3 gf index 6; 4-6 index n-2; 7: 4; 8: 0; 9: 3. isHardwareLayer: only chips 4,5 (index n-1). Kept CARMINE: with 1 layer index 0 is neither video nor hardware, which works.
- The LAST layer in layersOrder is made the "background layer" (flag +24) and is excluded from getFirstAttachableLayer, unless `disableBackground=1` (inferred from 0x8051be8). With one layer this left "No attachable layer" until `disableBackground=1` (proven: error gone). A black-background surface is also created when it is 0 (needs fmt idx 1).
- `splashScreen=<file>` is loaded through libimg; our cfg omits the key (then no splash; `splashScreen=0` is treated as a file name "0" and tries to create a layer surface). Not tested with a splash png.
- Differences in cfg for emulator only: layersOrder, disableBackground=1, no splashScreen. `zone=1`, `disableSnapshots=1`, `supportedDisplays=0` as car.

## What the server needs from the driver (each proven by the run logs)
1. `set_memory_zone(1)` (gf_dev_select_zone): ok as existing no-op.
2. `layer_query` per layer/format as M3a; display attach reports 1 layer, format 0x1420. layermanager asks CLayer::getLayerInfo(format) by iterating gf_layer_query idx and matching the gf format (0x1420 works).
3. **`alloc_layer_surface` ABI (630SP2) differs from the SDK header** (recovered from carmine fn 0x14620 = memfuncs slot 28): `(adapter, int *cnt, int *layers, int nlayers, int fmt, int s1, int w, int h, unsigned sflags)`; fmt is a DISP_LAYER_FORMAT value (0 pal8, 1 argb1555, 2 rgb565, 3 rgb888, 4 argb8888), carmine rejects s1>0 and layer>7. Our first guess used the SDK order and silently failed (`gf_surface_create_layer` error 2). Fixed; supports multi-layer arrays (only layer 0 accepted).
4. `layer_set_order` called with n=0 (accepted). `layer_update_begin/disable/src/dst/enable/set_surface/blend(0,255,0)/chroma/update_end` all arrive as no-ops/our single plane; the enable path takes the VFB the client last updated (proven by panel pixels).
5. VRAM budget: the server allocates 2 VFBs per displayable (1280x480x4 = 2.4 MB each). Surfaces start at 0x1000 now (was 1 MB); with 3 buffers + canvas the 8 MB SM501 VRAM is full. VRAM is the QEMU r2d value, fixed (patch area). Larger would be needed for a second full-screen displayable.
- Not exercised: snapshot (disableSnapshots=1), set_alpha_map, hw cursor, vcap, chroma/blend semantics (accepted but ignored), gf_surface_attach of client memory, multiple displayables, `lmgrSetOpacity`, viewports, ASN.

## Gap found: blit from host-memory surfaces (proven)
`m3bd` diagnostic: gf_draw_rect on a VFB works; blit2 from a VRAM surface works; **blit2 from a `gf_surface_create(flags=8)` host surface returns rc 0 but writes nothing**. Here the canvas lands in VRAM (alloc succeeds) so M3b passes; when VRAM allocation fails libgf falls back to a host surface (flags 0x10000 "driver not owner"; libgf marks non-owner src surfaces that way in gf_draw_blit2 at 0x9288/0x9514) and the software blit (libffb through our get_corefuncs_sw) does not copy it. On the car Carmine's own blit handles it (DMA, inferred). The HMI uses host surfaces (images), so this must be fixed for M4: override the corefuncs blit slot in devg-qsm501 with a CPU copy for non-owner sources (slot layout of 630SP2 tables not known; a tracing wrapper over the 30/24 slots would find which hook libgf calls). untested.

## Recommendation on N virtual layers
Not needed for a first HMI bring-up if the car cfg is used with a reduced order: layermanager works with 1 layer, one displayable at a time. The HMI/nav flow expects 8 layers (video layer idx 6, main idx 2, nav layers via CARMINE); with one layer all displayables share it, so only the top one shows. Software-compositing N virtual layers in devg-qsm501 (layer_set_surface per layer into private VRAM, compose into the panel on update_end with src/dst viewport and blend/chroma) would satisfy the server unchanged (it only needs layer_query, alloc_layer_surface with a layer index, set_surface/enable/viewport/blend); VRAM (8 MB) is the constraint, so either the QEMU VRAM must grow or per-layer surfaces use host memory with the gap above fixed. Recommended next step: fix host-surface blit, then implement the compositor with 2-3 layers.

## Correction 2026-12-18 (M3c): the "host-surface blit gap" and the layer count (see compositor.md)
- The M3b diagnostic's flags=8 canvas was in VRAM (driver alloc succeeded), so it did not exercise a host surface; the gap is real but only for the libgf **fallback** surface (driver alloc_surface fails -> libgf hands libffb a client-heap surface struct with size=0, flags=0x10000, no CPU-linear bits). Root cause and fix in `compositor.md`. `gf_surface_attach`'ed client memory (flags 0x10006) always worked.
- "Recommended next step: compositor with 2-3 layers" is done: 8 layers, car cfg works (`compositor.md`).
