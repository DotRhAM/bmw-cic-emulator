# AA video out of the emulator: cicaalive stand-in (step A) and the plan into the CIC window (step B) (2026-12-18)

Emulator only; the car was not touched. The phone was reached only through `adb forward tcp:5277 tcp:5277` + hprelay (adb used:
`devices`, `forward --list`, `forward tcp:5277 tcp:5277`). HU cert/key by path only. Labels: **proven** (run/file named), **inferred**, **untested**.

## 1. Ring protocol (from source, third_party/bmw-cic-androidauto)

- Producer: libcicaa `aa_video.c` turns each AA video message (8-byte BE pts + Annex-B) into `AV_CONFIG` (avcC: `01 p c l ff e1 <sps16> 01 <pps16>`)
  and `AV_FRAME` (length4 NAL units, SPS/PPS stripped); `aa_video_native.c` thread writes them to shm `/cicaa_live` (`aa_ring.h`):
  header `magic 'LIV1', size 2 MiB, wpos, rpos, reader_pid, want_idr, cfg_gen, cfg_len, frames_in, frames_drop, width, height, cfg[512]`,
  then records `{kind=2, len, idr, pad, u64 pts_us}` + data, 4-aligned, `0xffff` = wrap marker. **Producer writes nothing while `reader_pid == 0`**
  (that is why pipe2 counted frames but `bytes=0`). `want_idr=1` from the reader makes libcicaa force a fresh IDR (NATIVE->PROJECTED).
- Consumer: upstream `cicaalive live` (spawned by AAPlugin's native flow, `src/cicaalive/live.inc` `live_once`) attaches (`reader_pid`, `rpos=wpos`,
  `want_idr=1`), sends the avcC on each `cfg_gen` change, skips until an IDR, re-asks for an IDR every 3 s while waiting, advances `rpos`.
- How HmiMain is told: AAPlugin's poll thread sees `cfg_len>0` -> "AA video -> start display" -> NativeBackend `preflight` needs
  `/mnt/hbdebug/aap/cicaalive` (missing: "cicaalive not installed.", proven in every run) -> IBA ops (DVD/AV sink of HmiMain at fixed
  addresses, route, `live_spawn`, geometry, video layer 26 alpha, lmgrShowDisplayables({28}) in non-Normal modes) -> "Player started." ->
  TerminalUI page + iDrive key routing to AA. None of that runs today.

## 2. Step A: what was built

| File | What |
|---|---|
| `emu/aa/cicaalive-tap.c` (new) | guest consumer, same ring protocol as `live_once` (no DSP, no audio): avcC -> Annex-B SPS/PPS, length4 -> start codes, written to a cic-hostpipe at `0x06200000`; resends SPS/PPS + waits for IDR when the host reconnects (GEN); `VTAP STAT` every 5 s on the console |
| `emu/aa/vtapfeed.c` (new) | no-phone test producer: upstream `aa_video.o` + `aa_video_native.o` (unchanged objects) fed with `stage/vtest.h264` (ffmpeg testsrc2 800x480) |
| `emu/aa/vidsink.py` (new) | host end: appends to `emu/run/aa-video-NAME.h264`, pipes to one ffplay window ("CIC emulator - Android Auto", `-f h264 -framerate 60`, low delay), logs host fps per 5 s (pictures counted by first_mb_in_slice=0) |
| `emu/aa/build.sh` | + `build/cicaalive-tap`, `build/vtapfeed` |
| `emu/aa/run.sh` | `VIDEO=1` (with `PIPE=1`): third cic-hostpipe (`addr=0x06200000`, chardev -> vidsink port 15279), stages the tap, `AA_VTAP=1`; `PLAY=0` record only; `VFEED=1` plumbing test (AA_NOAUTO); after the run: last frame `aa-video-NAME-last.png` + ffprobe frame count |
| `emu/m4/etc/aa.sh` | `AA_VTAP` starts `/usr/bin/cicaalive-tap 06200000` before HmiMain; `AA_VFEED` runs vtapfeed 30 s after HmiMain. /dev/fs0p0 guard unchanged |

No QEMU change: the existing 0024 device is instantiated a third time.

Run: `cd emu/aa && PIPE=1 VIDEO=1 SECS=300 ./run.sh NAME aa --set REMOTE_HMI=-` (phone: head unit server running, `adb forward tcp:5277 tcp:5277`).

## 3. Results

| Run | Source | Result |
|---|---|---|
| `aa-vfeed1` | vtapfeed (no phone) | **proven**: 1801 frames guest ring -> host, 0 ring drops, 0 tx failures, ffprobe decodes 1801 frames 800x480, last frame correct (`aa-video-aa-vfeed1-last.png`). Host 23.7 fps for a feed paced at 30 fps by the guest clock (guest STAT 150 frames / 5 s): guest time runs ~0.8x host here (inferred) |
| `aa-video1` | phone | **proven**: video from the phone shown live in ffplay; 358 frames, **30.1 fps host-measured**, 0 drops; `aa-video-aa-video1-t15.png`. Session ended after 15 s because the phone left USB (`adb devices` empty right after, forward gone); later sessions stage 0 (refused) |
| `aa-video2` | phone | **proven**: one 320 s session, live in ffplay the whole time; 9438 frames, **29.8 fps mean** host-measured (5 s windows: median 29.7, max 30.6), 6 IDRs, 0 ring drops, 0 tx failures, 7.3 MB (~23 kB/s); ffprobe decodes all 9438 at 800x480; `aa-video-aa-video2-{mid,f9000,last}.png` (clock on the phone UI advances = live) |

Both phone runs: HmiMain alive at the end (`pidin -p HmiMain`), menu md5 `2d05904a16be7e76ecee4a3afa7de684` at every shot = aa-probe baseline
(the tap does not touch the display). The picture: AA launcher/dashboard (map card, media card, app rail) in the top-left 720x360 of the
800x480 stream (= AAP margins 80/120), black right/bottom margins, as the plugin requests (proven, screenshots).

**Input** (proven): AA renders and keeps streaming ~30 fps with no touch/rotary/key input at all; no input is needed to get a
picture. To drive it, input is needed (untested in the emulator): libcicaa's `cicaa_input` is called only by AAPlugin's key hooks, which
are routed to AA after "Player started." (native flow, §1) -> blocked on the same `cicaalive` preflight as the display.

Phone link fragility (proven twice in this session): the USB/adb link to the phone dropped (device gone, forward removed) mid-run; each time
the forward had to be re-added. Not caused by the emulator side (inferred: hprelay saw a refused connect, i.e. no host listener).

## 4. Step B: into the CIC window (design; patch 0023 not finished: host-compositor.md §4 "Numbers" still "FILLED BELOW")

Facts: on the car the DM642 decodes and the Carmine shows it on gf layer 6 (layermanager `isVideoLayer` for CARMINE, m3-notes/layermanager.md),
HmiMain's logical layer 26 / displayable cid 28; HMI menu cid 256 above it. Our driver offers layer 6 only ARGB8888/RGB565 and nothing feeds it.
The host compositor (0023) has no scaling; AA geometry is crop (0,0,720,360) -> dst (256,0,960,480) (Normal mode).

**B1 -- emulator bypass, independent of HmiMain (do first):**
1. Host decode: vidsink spawns `ffmpeg -f h264 -i - -vf crop=720:360:0:0,scale=960:480 -pix_fmt bgra -f rawvideo -` (scaling on the host,
   so the compositor needs none). 960x480x4 = 1.8 MB/frame, ~55 MB/s at 30 fps.
2. Frames back to the guest's VRAM without a guest memcpy: new patch **0025 `cic-hostpipe` RX-DMA** (my device, `hw/sh4/cic-hostpipe.c`,
   build in `emu/qemu-build-aa`): register `DMA_ADDR`/`DMA_LEN` -> QEMU copies `DMA_LEN` FIFO bytes to guest physical memory with
   `address_space_write` (marks SM501 VRAM dirty -> host compositor recomposes only those rows). Fallback without 0025: the tap reads the
   64 KiB RX window and memcpys into VRAM (rx 520 MB/s proven; guest memcpy cost untested).
3. A VRAM region for the picture: `0x10000000 + 32 MiB - 2*1.8 MiB` (two buffers, flip) -- must be reserved from the driver's allocator
   (devg-qsm501.c owner: compositor agent) or allocated through gf by the tap as a normal surface (preferred: no driver change).
4. Showing it: a layermanager displayable owned by the tap (like Doom's canvas path) shown with HmiMain's `lmgrShowDisplayables({256, ours})`
   -- risky (a second client replaces the visible set, compositor.md) -- or simpler and fully HmiMain-independent: **patch 0026 in sm501.c
   (after 0023 lands, coordinate with the compositor agent): a 9th "overlay" layer block** (`QL_OVL` registers, same fields as a layer,
   composed above layer 7 or below the menu layer, not rewritten by the driver's `layer_update_end`). The tap programs it (addr, stride,
   960x480 at dst 256,0, ARGB8888, opaque). Toggle: tap enables on first decoded frame, disables when the ring goes idle > 2 s.
   Result: AA picture inside the CIC window (cic-play), CIC menu/arcs on the left visible, i.e. what the car shows in Normal mode.

**B2 -- faithful route (B29), after B1:** stage the tap also as `/mnt/hbdebug/aap/cicaalive` (accept `live <log>`, honour `/dev/shmem/aap.stop`,
exit when the parent dies) so the plugin's preflight passes and the native flow runs. Unknown (untested): the IBA ops call HmiMain's DVD/AV
sink at fixed addresses (`iba_idle_sink`, `iba_route_ours`, `iba_snapshot_rect`) which on the car talk to the DVD/DSP service; in the
emulator they may wait forever or fail ("Error; resources released."). Determine with plugin.log + the IBA op trace; if they block, an
emulator stub of the missing service is the next step. If they pass, the driver should map gf layer 6 (video) to the overlay of B1 so
HmiMain's layer 26 alpha/visibility controls the picture, and "Player started." also unlocks the TerminalUI page and iDrive key routing.

**Input (next):** with B2 the plugin routes iDrive keys (keymap: rotary -> `CICAA_IN_REL`, keys -> Android keycodes) into libcicaa;
emulator iDrive keys already reach HmiMain through cic-keys/keybridge. Without B2: an emulator-only input path (second byte stream on the
video pipe's RX side -> a small libcicaa-pipe hook calling `cicaa_input`), only if B2 stalls.

> **2026-12-18 update:** `emu/qemu-build-aa` was removed; patch 0024 (and 0027) are in the single `emu/qemu-build`, which all AA runners now use.

> **2026-12-18 update (B1 done, `aa-inwindow.md`):** the ffplay window is gone. `vidsink.py` now decodes into the SM501 host
> overlay (patch 0025) and the tap places/enables it at the video layer's depth with the plugin's geometry, so the picture is
> inside the CIC window. The B1 plan in section 4 was changed on the way: no RX-DMA into guest VRAM (the decoded frames stay in a
> host file that QEMU maps) and no driver/VRAM reservation; the overlay is composed below the HMI layer (gf 6 depth), not above it.
