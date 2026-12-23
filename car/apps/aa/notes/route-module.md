# Native AA route module `naaroute` (2026-12-19)

Static analysis of the car's dumps + emulator runs. **The car was not touched.** Labels: **proven** (a dump file / disassembly named
here, or an emulator run named here), **inferred**, **untested**. Addresses are virtual addresses of the car binaries:
`dev-videoctrl` = `archive/analysis/inputown/dev-videoctrl.elf` (carve of `usr/bin/dev-videoctrl` from fs0p2, 49,152 B, sha256
`9a881b93…7431`, QNX_info `PL_qnx_dev-videoctrl_09494A`, built 2009/12/03; vaddr = file offset + 0x8040000 for the text);
Root = `archive/analysis/cicroot/CicHighEceUsaRoot.elf`; HmiMain = `firmware/local/f13-us/HmiMain.elf`. Scratch disassembly (annotated):
`$TMPDIR/opencode/route/vc.ann`; Root via `archive/analysis/cicroot/d.py`.

## 0. Verdict

- The car selects and configures the DSP picture path **not in HmiMain** but in **dev-videoctrl** (`/dev/videoctrl`), driven by Root's
  `CVideoControlInterface` with 12 plain devctls (section 1, proven). HmiMain only asks Root over MOST (D7.01 BuildVideoConnection,
  D8.01 SetSource/StartVideo/rectangles) which video connection it wants.
- `naaroute` (new, `car/apps/aa/naaroute.c`, 11 KB) is a **separate small binary** that speaks exactly Root's devctls to the same device:
  DSP642 source on the capture (VP1 input 1), PAL input size, capture crop for the screen layout, **deinterlace WEAVE**, capture on,
  DEVCTL_UPDATE. Before it changes anything it verifies the running dev-videoctrl is the analysed build (3 code windows hashed through
  `/proc/<pid>/as` O_RDONLY, P1 method) and records the prior state in RAM; `restore` puts back every field that is still ours and
  leaves anything the HMI changed since. No HmiMain internals, no MOST, no fixed address in HmiMain.
- Emulator (correction 2026-12-22: the fake is removed, the car's own dev-videoctrl runs, section 5; this bullet is the record of
  2026-12-19): a fake dev-videoctrl with the car's devctl interface drives the SM501 host overlay's capture registers; naad's old
  emulator-only WEAVE bit is gone. `cic test naa-route` **11/11** (RT1), `--test naa` with route checks (section 6).
- Quality (section 3, emulator model): WEAVE is the only lossless mode for a progressive phone picture at 1:1; a new **Native**
  layout (720x480 crop shown 718x480, both capture factors exactly 0x800 = no scaling) is lossless in luma through the modelled chain;
  the default Normal layout (x4/3 upscale) stays the default for picture size.

## 1. Car evidence: how the car routes the DSP picture

### 1.1 dev-videoctrl, the device (proven, disassembly of the carve)

`resmgr_attach` name `/dev/videoctrl` (string 0x80489c8); `io_devctl` = 0x8042560: `iofunc_devctl_default` first, then a compare tree on
`msg->i.dcmd` (+4); data = `{s32 vp; ...}`, `nbytes` (+8) must match exactly (helpers 0x80422a0 / 0x8042300 / 0x80423a0 / 0x8042480 /
0x80424c0 / 0x8042500 check nbytes, `vp < numberVPs`, source `< numberInputs`, value ranges), else EINVAL (0x8042642, r11 = 22).
Per-VP state: 60 B at **0x804a0e4 + 60·vp** = 15 × s32 `{standard, mode, source, brightness, saturation, hue, contrast, vx, vy, vw, vh,
iw, ih, capture, dirty}`, initial `{8,0,0,0,0,0,0, 0,0,720,576, 720,576, 0,0}` for both VPs (data dump).

| dcmd (class 5) | size | handler | effect | Root's name (log strings 0x83e2cb0..0x83e41e0) |
|---|---|---|---|---|
| 0x80080500 | 8 | 0x80426b0 | +0 standard, dirty 0x001 | VIDEOSTANDARD |
| **0x80080501** | 8 | 0x8042780 | +8 source, dirty 0x002 | DEVCTL_VP_SET_SOURCE (`activateVideoProcessorInput`) |
| 0x80080502 | 8 | 0x8042800 | +16 saturation −128..127, 0x008 | COLOR |
| 0x80080503 | 8 | 0x8042c60 | +24 contrast, 0x020 | CONTRAST |
| 0x80080504 | 8 | 0x80425da | +12 brightness, 0x004 | BRIGHTNESS |
| 0x80080505 | 8 | 0x8042660 | +20 hue, 0x010 (VP0 I2C only) | TINT |
| 0xc0080506 | 8 | 0x804284a | read chip status | DEVCTL_VP_GET_STATUS |
| **0x80040507** | 4 | 0x8042960 | **UPDATE**: apply all dirty fields of every VP (thread prio = `updatePrio`), dirty = 0 | DEVCTL_UPDATE (`doUpdate`) |
| 0xc0040508 | 4 | 0x804262e | no-op | — |
| **0x80140509** | 20 | 0x8042720 | `{vp,x,y,w,h}` +28..+40 capture input viewport, 0x040 | VIDEOVIEWPORT |
| **0x800c050a** | 12 | 0x80427c0 | `{vp,w,h}` +44/+48 input dimension, 0x080 | VIDEOINPUTDIMENSION |
| **0x8008050b** | 8 | 0x8042920 | +52 capture on/off (0..0x80), 0x100 | CAPTURE_ONOFF (`setCapActivity`) |
| **0x8008050c** | 8 | 0x80426f0 | +4 deinterlace mode 0..2, 0x200 | DEINTERLACING |

There is **no read-back devctl** for any of these fields (only chip status): the prior state can only be read from the state array.

UPDATE for the VCAP VP (type 5, 0x8042f60..0x80430b8), fixed order: brightness 0x8043b40 → contrast 0x8043b20 → saturation 0x8043b80
→ source (`gf_vcap_set_input_source` 0x8043b60) → standard (`gf_vcap_set_sync_values`) → viewport (`gf_vcap_set_input_viewport`
0x8043bc0, x2 = x+w−1, y2 = y+h−1) → input dimension (`gf_vcap_set_input_dimensions` 0x8043ba0) → capture (`gf_vcap_enable` 0x8043050
/ `gf_vcap_disable` 0x8043c20) → deinterlace (`gf_vcap_set_flags`: mode 0 → 2 BOB 0x8043c40, 1 → 1 WEAVE, 2 → 4 ODD ONLY 0x804308c) →
`gf_vcap_update` 0x804309c. Output dimensions are set only at start-up (`gf_vcap_set_output_dimensions` 0x8046108). Each change is
logged (`VP%d: mode changed to WEAVE`, `source changed to %d`, `vcap enabled`, ...). Because UPDATE applies in this fixed order, the
order in which a client sends the SET devctls before one UPDATE has no effect.

### 1.2 Root, the client (proven unless marked)

- Open: `CVideoControlInterface::openVideoControl` 0x80f9f8e → wrapper 0x8076140 → `open(path, 0x2002)` at 0x8076190 (flags from table
  0x83af3c4[3] = **O_RDWR | O_CLOEXEC**); path from its config (`/dev/videoctrl` string 0x845b268, inferred to be the configured value).
- devctl wrapper 0x80764e4: `devctl(fd, dcmd, data, n, &info)`, retried on EINTR (`cmp/eq #4`).
- Call sites: SET_SOURCE 0x80fa274 (`activateVideoProcessorInput`, string 0x83e2d80), deinterlace 0x80fc0d0 (`setFeatureAtVP
  eVS_DEINTERLACING`, `convertEDeInterlacingToMode` 0x80fa3f4: DI_BOB 0 / DI_WEAVE 1 / DI_ODD_ONLY 2), viewport 0x80fbf90, input
  dimension 0x80fc052 (both in `setFeatureAtVP`), capture 0x80fe19a / 0x80fe324 (`setCapActivity`, `setCapDisableTimer`: capture off is
  delayed by a timer), UPDATE 0x80fa190 (`doUpdate`, data word 0).
- Around these, Root keeps what dev-videoctrl does not: the active path table (`mActiveVideoPathTable`), the exclusion table
  (`checkVideoPathExclusion`), video watchdogs (`/dev/videowatchdog`, `enableVWD`), per-connection persisted B/C/S/T (only features 0-5
  are persisted; deinterlacing has no default and no persisted value, `aa-video-fidelity.md` 8.1), and the layer viewports
  (`gf_layer_set_src/dst_viewport`, `requestSetVideoViewport`).
- The order Root sends the SETs for one new connection was not traced (inferred: source, features, capture, update); irrelevant
  for the result (1.1).

### 1.3 HmiMain (proven: symbols / earlier docs)

HmiMain's video users (`CHmiVideoService` 0x89c54c0..0x89c6068, DVD/VCD/TV/AuxIn/camera controllers) only call the proxies
`CPxyVideoConnectionMaster` (D7.01: BuildVideoConnection / RemoveVideoConnection) and `CPxyVideoSink` (D8.01: SetSource C05,
StartVideo C01, rectangles C03/C04, picture properties incl. `CDeinterlacing`); the proxies do no syscall themselves (PXY-VIDEO-SERVICE
§2). HmiMain shows the video displayable (cid 28, Carmine layer 6) through layermanager.

### 1.4 What only MOST / HmiMain / Root own, and the least invasive choice

| Step of the car's DVD route | Owner | Route module |
|---|---|---|
| D7.01 BuildVideoConnection 8 → 1, D8.01 SetSource / StartVideo | HmiMain → MOST → Root | **not done**: needs HmiMain's MOST seat; replaced by its effect below |
| Root path table, exclusion check, VWDs, D8 status | Root | **not done** (Root does not learn of the AA route). Mitigation: compare-and-restore, HMI-takeover rule (section 4) |
| capture source DSP642, PAL input size, input viewport (crop), capture on, deinterlace, UPDATE | Root → `/dev/videoctrl` | **done, same devctls, same device, same open flags** |
| layer 6 destination viewport (panel rectangle) | Root (`gf_layer_set_dst_viewport`) | naad, through the layermanager, with the calls Root uses (native-aa-design.md section 5; 2026-12-22) |
| video layer visible (cid 28) | HmiMain / layermanager | naad (under the HMI's or alone; native-aa-design.md section 5) |
| B/C/S | Root (persisted per connection) | kept by default; `bcs=neutral` sets 0/0/0 and restores |
| DSP decoder output | srv-dvdplayer / dspipc | the car video backend (design doc section 5), not this module |

Rejected: calling HmiMain's proxies from the shim (fixed addresses or the factory) — code inside HmiMain, untestable without MOST, and
against the "HMI only as trigger and handoff" decision; speaking Root's service protocol (not recovered, PXY-VIDEO-SERVICE §4.4).

## 2. The module (`car/apps/aa/naaroute.c`)

`naaroute check | set | restore | status`. A separate short-lived binary, not part of naad or the supervisor, because: (1) the smallest audit surface
(30 imports, every write path enumerable, `audit_route.py`; the read-only part, `car/platform/capstate.h`, is shared with naad and the platform supervisor); (2) the platform supervisor can run `restore` (an `on_death=` hook) after naad died, without naad's code; (3) a
crash of the module cannot take naad (or HmiMain) with it, and its record survives in `/dev/shmem/naaroute.state`. Cost: one spawn
(130–150 ms guest time per `set`, emulator NR1), taken off the first picture's path (naad runs `set` at focus gain while the phone
produces the requested IDR).

1. **Find + check**: `/proc` → each `/proc/<pid>/as` opened O_RDONLY → `DCMD_PROC_MAPDEBUG_BASE` (process path) → `dev-videoctrl` →
   FNV-1a 64 of 0x8042560+0x400 (`45869ea928c887bd`), 0x8042f60+0x294 (`51bf5c4199a99655`), 0x8043b20+0x250 (`acee85ae57ad160d`).
   Any mismatch or no process: `ROUTE-REFUSED`, exit 3, nothing changed. The windows contain the literal 0x804a0e4, so the state layout
   used next is the layout of the checked code. The emulator runs the car's own dev-videoctrl, so this one signature covers both.
2. **In use?** Capture on with another source than the DSP (the rear-view camera): `set` refuses, exit 5, nothing changed. Checked again
   right before the first devctl. **Record**: VP1 state read via `/proc/<pid>/as` (must have dirty = 0, i.e. no HMI update in progress) → `naaroute.state` (RAM)
   written **before** the first devctl.
3. **Apply** (`/dev/videoctrl` O_RDWR|O_CLOEXEC): SET_SOURCE 1, [B/C/S 0], INPUT_DIM 720x576, VIEWPORT crop, DEINT mode, CAPTURE 1, UPDATE 0.
4. **Read back**; any difference → immediate restore, exit 4.
5. **Restore**: per group (source, input size, crop, mode, capture, B/C/S): put back the prior value if the current value is still ours.
   If the source is no longer ours, the HMI has built its own connection on the capture (e.g. the rear-view camera): then everything
   except the deinterlace mode is the HMI's and stays; the mode is put back (Root never sets one by itself). Waits up to 1 s for a
   `set` still running. No record = nothing to do.
6. Callers: naad (`set` at focus gain / first IDR, `restore` on focus loss and exit; refused = no picture, AA keeps running), the platform
   supervisor (`on_death=naaroute restore` after any non-clean death of naad, then `naad --restore` puts the video displayable back in place; cicaalive stops the DSP itself when naad is gone).
7. Config (runtime, `/mnt/hbuser/cicapps/apps/aa/route.conf`), **generated by naad from naa.conf** (at its start and after an edit of naa.conf)
   (native-aa-design.md 3a): `route=full|di|off` (di = deinterlace only, for a DSP connection the HMI built itself),
   `deinterlace=weave|bob|odd`, `bcs=keep|neutral`, `viewport=x,y,w,h` (the screen mode's crop: normal 720x360, full 720x270,
   native 720x480, or naa.conf `route_viewport`). Without route.conf: full, WEAVE, keep, 0,0,720,360. Standalone use (car test plan
   below) may still write route.conf by hand; naad overwrites it at its next session.

## 3. Quality and performance

### 3.1 Chain limits (from `aa-video-fidelity.md`, proven/inferred there)

800x480 is the only AA size the (RAM-patched) DSP decodes; the DSP raster is PAL 720x576, ≤ 25 pictures/s; columns ≥ 720 are not shown;
the capture upscales with 11-bit factors `h = (sw−2)·2048/dw`, `v = sh·2048/dh` (0x800 nudged to 0x7ff/0x801 when only one axis is
1:1), horizontal 2-tap linear, vertical line repeat (kernels inferred); L1 BT.601 matrix, B/C/S neutral = identity.

### 3.2 Measured through the car-chain model (`car/apps/aa/routequal.py`, luma only, recorded testsrc2 stream, no phone content)

Reference: each panel pixel sampled in the progressive source at the capture's own horizontal steps and the exact vertical position
with every source line; so the numbers measure only the vertical handling. "twitter" = mean |field 0 − field 1| of BOB (25 Hz line
flicker; 0 for the static modes; testsrc2 is smooth, UI text would be worse).

| layout (crop → panel) | factors h/v | WEAVE dB | BOB dB | BOB twitter | source lines used W/B |
|---|---|---|---|---|---|
| Normal 720x360 → 960x480 (default) | 1531/1536 | 32.86 | 34.54 | 0.50 | 360 / 180 |
| Full 720x270 → 1280x480 | 1148/1152 | 31.22 | 32.87 | 0.42 | 270 / 135 |
| 720x480 → 720x480 (naive 1:1) | 2042/2047 | 27.92 | 30.32 | 0.48 | 480 / 240 |
| **Native 720x480 → 718x480** | **2048/2048** | **99 (identical)** | 38.29 | 0.52 | 480 / 240 |

Findings (emulator model; the hardware kernels are inferred):
- **Native with both factors exactly 0x800 is lossless** for luma; a 720-wide destination is not 1:1 on this chip (the driver's
  `srcw−2` margin gives 2042, the vertical then gets nudged to 2047): the panel rectangle must be 718 wide. Hence Native =
  crop 720x480, panel 718x480 at x 377, phone UI 718x480 (`full_video.txt` "82 0 140 topleft").
- With upscaling, the model's WEAVE scores below BOB: QEMU 0032 scales each field in field coordinates, which repeats line *pairs*
  (0,1,0,1,2,3,…). Whether the Carmine does that or scales the woven frame (0,0,1,2,2,…) is **unknown** (no filter register is written,
  `aa-video-fidelity.md` 8.3); BOB in turn shows half the lines and flickers at 25 Hz. **Choice: WEAVE** in every layout: it is the
  only mode without temporal flicker for a static UI, lossless at 1:1, and its upscaling penalty is a model assumption to settle with
  the on-car photo (section 7, stage 3).
- Choice of layout: **Normal stays the default** (size of the CIC window as before); **Native** = sharpest (no scaling at all), 718 px
  wide instead of 960; Full = largest. `screen` in naa.conf, no rebuild.

### 3.3 Stream settings (libcicaa, runtime files in `/mnt/hbuser/cicapps/apps/aa`, no source change)

- Resolution 800x480 (the only decodable one), frame rate 30 fps requested (field 2 = 2; the PAL port shows ≤ 25: 60 fps would only
  cost bandwidth and DSP skips), margins/dpi from `video.txt` / `full_video.txt` (naad writes the latter for Full and Native), UI top-left
  (`topleft`: the DSP drops columns ≥ 720). AA lets the phone choose the bitrate (libcicaa sends none); measured ~23 kB/s on a mostly
  static UI (`aa-video.md`, aa-video2). Profile: phones send Baseline/CAVLC (proven for the recorded stream), within the DSP decoder.
- Latency, emulator (NR1, host clock, Open → ...): session 1.37 s, first frame received 4.19 s, decoded 4.36 s, picture in the window
  5.06 s; reopen 0.69 s. Route `set` 133–151 ms, `restore` 0.2–0.9 s guest (restore runs at naad's prio 10 under the HMI's menu redraw;
  the picture is already hidden then). The car adds DSP queue + up to one PAL frame (not modelled beyond `CIC_VLEAD_MS`).
- CPU, emulator (NR1, 30 s streaming): naad 0.33 s, HmiMain 0.16 s (idle level). naaroute runs only at focus changes.

What the emulator cannot tell: the capture's real scaling kernels and WEAVE behaviour, the L1 input offsets, DSP field timing and
picture-to-field alignment (WEAVE combs if the DSP changes the picture between the two fields of a frame: inferred not to happen,
frames are shown on frame boundaries), real decode latency, and whether Root reacts to a capture state it did not set.

## 4. Safety

- Writes: devctls to `/dev/videoctrl` only (RAM state of dev-videoctrl; a reboot of the unit restores its defaults) + its own record in
  `/dev/shmem`. Reads: `/proc` (O_RDONLY + `DCMD_PROC_MAPDEBUG_BASE`, the call `pidin` uses; not the fd query that hung, `pidin fds`),
  `/mnt/hbuser/cicapps/apps/aa/route.conf`. Never `/dev/fs0*`, `/dev/eeprom`, `/dev/nvram`, `/dev/sysregs` (H1/H7); imports no
  kill/spawn/mmap/MsgSend/ThreadCtl (H4/H5); no persistent write (class EPHEMERAL on the car). Does nothing without an argument.
- Unknown firmware → refuses (proven: the car signature refused the former fake dev-videoctrl, RT1).
- It never fights the HMI: no re-assert loop; `set` refuses while the HMI uses the capture; restore leaves HMI-changed fields and waits
  (up to 0.2 s) for an HMI update under way. Residual: Root does not know about the AA route; if
  Root acts on VP1 while AA is shown (camera, `setCapDisableTimer`), the AA picture goes away (the HMI wins; safe direction); naad notices and stops (native-aa-design.md 5.1).
- `audit_route.py` (built binary `naaroute` + source): imports allow-list, open() only in `ro_open` (0) /
  `vc_open` (0x2002) / `rec_save` (0x301), devctl only in `vc_devctl` / `proc_name`, every class-5 command in the binary ∈ the set used,
  proc devctl = 0x40100803 only, write only in `rec_save`, unlink only in `do_restore`, no flash/persistence/kill strings, device paths
  only `/dev/videoctrl` and the state file: **AUDIT PASS** (proven).

## 5. Emulator support

Since 2026-12-22 the emulator runs the same `naaroute` binary as the car, against the car's own `dev-videoctrl` and its `videoctrl-L6.cfg`.

- `emulator/guest/drivers/devg-qsm501.c` provides what dev-videoctrl needs from the display driver: the I2C master (a stand-in for the
  ADV7180 video decoder, never locked) and the video capture, which it turns into the SM501 host overlay's capture registers (QO_SRC /
  QO_SSIZE = crop, QO_CTRL bits 3..1 = the gf_vcap flags; capture off or another source -> QO_SSIZE = 0, no picture) and, from the
  layermanager's calls, the video layer's place (QO_DST / DSIZE / DEPTH).
- `emulator/guest/fakes/dspipc` sets QO_CTRL bit 0 (the DSP's output). No app writes overlay registers.
- `emulator/guest/fakes/root`: `fake-root` registers displayable 28 as Root does; `vctl` is the test tool playing Root (`vctl show`
  places and shows displayable 28 as for the camera, `vctl ovl` reads the overlay state).
- QEMU's overlay model is unchanged (0025/0026/0032 already model the capture flags/crop).

## 6. Tests

| Run | What | Result |
|---|---|---|
| RT1 | `cic test naa-route` (no phone) | **11/11**: status readable; check ok; car build refuses the emulator's dev-videoctrl, nothing changed; set (src 1, cap 1, WEAVE, 0,0,720,360, PAL); restore = identical; restore without record = no-op; HMI camera takeover during AA → restore leaves the HMI connection, mode back to BOB; afterwards identical; a field another client changed is left; `route=di` only the mode, restored; HmiMain alive |
| NR1 | `cic test naa` (phone) | 16/17: the 13 original checks pass except the reworked kill check, all route checks pass (set on Open, restored on MENU = identical to before Open, set again on reopen; after `kill -9 naad` NAASUP `route restore -> 0` and the state identical). The kill check failed on its page comparison (the AA page differs from the pre-Open page by design: 465585 px); replaced by the overlay state from the emulator (`vctl ovl`: QO_CTRL bit 0 and QO_STAT shown bit clear), independent of the phone picture |
| RT2 | `--test naaroute` again (final binaries) | **11/11** |
| **NR2** | `--test naa` (phone), final: route `set` at focus gain, kill check on the emulator's overlay state | **16/16** = the 13 original checks + route set on Open, restored on MENU (identical to before Open), set again on reopen; the kill check now also requires NAASUP `route restore -> 0`, the capture state identical to before Open and `OVL ctrl=0x0 stat=0x1` (DSP output off, overlay not shown). Open -> picture in window 4.70 s (NR1 5.06 s: `set` is off the picture path now), first frame decoded 4.06 s, reopen 0.69 s; `set` 161/208 ms, `restore` 182 ms guest; CPU 30 s: naad 0.73 s, HmiMain 0.23 s (2 other QEMUs on the host) |
| NR3, NR4 | `--test naa --naa-mode native` (phone; NR4 with the rail box at the native position) | 15/16 each: Native layout works end to end (picture match 0.90/0.93 against the car model at 0,0,720,480 -> 377,0,718,480; route `vp=0,0,720,480`, restored on MENU and after kill; Open -> picture 4.73 s). The one FAIL is the rotate check's layout assumption: rotary events reached the phone (`KEY rotary -1/+1` delivered) but in the 718x480 UI ccw changed 0 px (NR4: cw 1282 px), i.e. the focus was already at the end of the rail; not a route result |

Correction 2026-12-22: the runs above used the former fake dev-videoctrl and two builds of `naaroute`; RT1's check that the car build
refuses the emulator's dev-videoctrl does not apply to the current emulator, which runs the car's.

## 7. Car test plan (for the user; nothing was run). Classes per CLAUDE.md §2

Prerequisites: user present, engine running or charger on; `naaroute` built from this source and audited (`audit_route.py` PASS);
copy it to `/tmp` (EPHEMERAL). No step writes flash, slays, mounts or reboots: no halt trigger is involved.

| Stage | Commands | Class | Expected | Abort | Recovery |
|---|---|---|---|---|---|
| 0 identity | `/tmp/naaroute check`; `/tmp/naaroute status`; `sloginfo \| grep -E 'VP[01]:'` | READ-ONLY (`/proc/*/as` O_RDONLY + MAPDEBUG devctl, as pidin) | `firmware ok: car dev-videoctrl PL_qnx_dev-videoctrl_09494A`; a VP1 state line (dirty 0) | `ROUTE-REFUSED` (other build: stop, report the hashes) or any hang | none needed (nothing changed); a hang: Ctrl-C, report |
| 1 deinterlace only, stock DVD route | play a DVD (Root builds DSP → VP1); `mkdir -p /mnt/hbuser/cicapps/apps/aa; echo route=di > /mnt/hbuser/cicapps/apps/aa/route.conf` (PERSISTENT, HDD, not read at boot); `/tmp/naaroute set`; watch; `/tmp/naaroute restore` | EPHEMERAL (dev-videoctrl RAM state) | slog `VP1: mode changed to WEAVE` then `... BOB`; DVD picture without 25 Hz line flicker under WEAVE | wrong/garbled picture | `naaroute restore`; else switch source / stop the DVD (Root rebuilds its connection); a reboot restores the defaults (H8: user decision) |
| 2 full route, AA page not open | `rm /mnt/hbuser/cicapps/apps/aa/route.conf`; `/tmp/naaroute set`; `status`; `restore`; `status` | EPHEMERAL | state set then identical to stage 0's; nothing visible changes (the HMI layer covers layer 6) | state not identical after restore | run `restore` again; the next HMI video connection resets the fields anyway |
| 2b camera wins | stationary, `set`, engage reverse (camera appears = Root's connection), `restore`, disengage | EPHEMERAL | camera picture appears normally; restore reports "HMI connection on the capture -> left as is" | camera picture missing | disengage/engage reverse; `restore` |
| 2c camera and naad | AA open with a picture, stationary: engage reverse, disengage; again within 3 s of Open; again right after MENU; `/tmp/naaroute status` before, during and 30 s after | EPHEMERAL | camera picture whole and in its usual place each time; during: `src` not 1, `cap=1`; afterwards `cap=0` and the AA picture back after about 1 s | camera picture missing, cut or covered | MENU; disengage/engage reverse; `naad` off with the app's DISABLE file |
| 3 picture | with the video backend (design section 5, separate review; `dsp_patch = on`): AA via naad; photo of a test pattern in Normal and Native | EPHEMERAL | settles the WEAVE-with-upscaling question (3.2) and the L1 offsets | — | MENU (naad restores), `naaroute restore` |

## 8. Open items

- Stage 0–2 on the car; the WEAVE upscaling behaviour of the Carmine (photo); whether Root/VWD react to a capture state Root did not
  set (stage 2 slog).
- The layer-6 destination rectangle on the car is the HMI's (section 1.4): Normal/Native need the HMI's video area to match; to be
  read from the car (status + photo) before Native is used there.
- Root's own D8 status (CurrentVideoSource) does not show the AA route; an HMI user of D8 during AA (e.g. the DVD app) sees "none".
