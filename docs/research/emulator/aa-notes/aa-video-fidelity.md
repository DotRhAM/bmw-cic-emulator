# AA video fidelity: the car's chain after the H.264 decoder, and the emulator model of it (2026-12-18)

Static analysis of the car's own artefacts in `private/dumps/` (copied out read-only to `$TMPDIR/opencode/vfid/`); the car was not touched.
Source rule: **the dumps are authoritative**. No AA file exists in the dumps (the car never ran AA): `third_party/bmw-cic-androidauto`
(PolyForm NC) is only "the code that would run if installed"; its statements about car behaviour are marked **repo claim
(untrusted)**. `third_party/bmw-cic-mmi` (GPL) was not used. Labels: **proven** (bytes/instructions quoted or a logged run),
**inferred**, **unknown**.

## 1. Car artefacts used

| Artefact (dumps) | Tool | What it gave |
|---|---|---|
| `EFS_RO/DSP/DM642/dvd_dm642.bin` (sha256 `f8a1d45b…`, identical in `live-ftp-20261215` and `hdd-20261217`) | boot-table parse (69 sections), word-reversed strings, capstone 5 `TMS320C64X` | decoder banners, limit constants, video-port/avSync strings |
| `lib/dll/devg-carmine.so` (same in both dumps) | dynsym parse + SDK `ntosh-objdump -b binary -m sh4` | `carmine_update_l1_matrix` 0x13420, `carmine_vcap_set_props` 0xa400, `carmine_vcap_bind_layer` 0xab60, layer adjust setters 0x13f60.. |
| `/usr/bin/dev-videoctrl` + `/etc/videoctrl-L6.cfg` (carved, `docs/PXY-VIDEO-SERVICE.md`) | SH4 disassembly, data segment | VCAP input 1 = DSP642; default capture 720x576; deinterlace mode -> `gf_vcap_set_flags` |
| `CicHighEceUsaRoot` (carved) | strings | `CVideoManager` owns viewport (`requestSetVideoViewport`), deinterlacing (`DI_BOB/DI_WEAVE/DI_ODD_ONLY`), B/C/colour/tint tables; uses `gf_layer_set_src/dst_viewport` |
| `etc/system/config/carmine-l6-7534-1280x480.conf`, `hbdebug/core/CarmineRegisterDump.log` | read | panel 1280x480 @ 60 Hz (htp 1366, vtr 494; register dump matches), `mainlayer=2` |
| `lib/dll/mmedia/writer_dm642.so` | strings | car's own DSP writer: AVPLAYER commands only, no video-layer control |

## 2. Evidence table: each post-decode property

| Property | Car value | Source | Confidence |
|---|---|---|---|
| Decoder | `IS_H264_MP_Dec_C64x rev 1.9.4.41.2.4`, Main+Baseline (`ITT_DEC_STR_H264_MP/BP`), CABAC and CAVLC paths (`ERROR_CABAC_*`, `ERROR_CAVLC_*`) | DSP strings | proven (strings); High profile unsupported: inferred ("MP" decoder) |
| Decoder conformance / deblocking | not determinable statically; error concealment exists (`Applied Concealment`) | DSP strings | **unknown**: the model assumes bit-exact (ffmpeg) for valid streams |
| Max decode width | 720 stock: `mvk 0x2d0,a4` (vddSetupDecoder) + `mvk 0x2e,a5` (SPS `pic_width_in_mbs` < 46); AA patch -> 800 / 51 | capstone on stock bytes at file 0x094518 / 0x1ddcfc | constants proven; their role: inferred (repo claim + context) |
| Max macroblocks | 1620 (`mvk 0x654,b4` at file 0x1ddd24) = 720x576; 800x480 = 1500 fits, 1280x720 = 3600 does not | capstone | constant proven, role inferred |
| Frame pool / output raster width | 720 (`mvk 0x2d0,b12` at file 0x0945e0, not patched) | capstone | constant proven; "columns >= 720 not shown": inferred (+ repo claim) |
| Output port | DM642 video port 2 in display mode (`/VP2DISPLAY`, TI `vportdis.c` with `numLinesFld1` = per-field lines), field interrupt driven (`ISR_GetFields`, `avSyncFieldInterrupt`, sync measured in fields) | DSP strings | proven (strings) -> interlaced BT.656-style output: inferred |
| Video standard / raster | PAL 720x576: dev-videoctrl's default capture input dims, viewport and output dims = 720x576 (data 0x804a100) | dev-videoctrl data | proven default; that the DSP session keeps it: inferred |
| Pixel format DSP -> Carmine | YCbCr 4:2:2 (BT.656 port); 4:2:0 -> 4:2:2 by chroma line repetition | — | inferred (method unknown) |
| Picture placement in the raster | top-left, 1:1 (`display (%dx%d), active (%dx%d), stream (%dx%d)`, a DSP scaler exists for MPEG-2) | DSP strings; AAPlugin geometry src (0,0,720,360) tuned on cars | inferred (+ repo claim) |
| Frame pacing | PTS-scheduled against the DSP clock (45 kHz), shown on field/frame boundaries; late frames skipped (`skip frame at output`), `Repeat %d frames` | DSP strings | proven (strings); 25 distinct pictures/s max on PAL: inferred |
| Who scales | Carmine video capture unit: scale register `(v << 16) | h` at capture+4, `h = (srcw-2)*0x800/dstw`, `v = srch*0x800/dsth` (11-bit, truncated; 0x800 nudged to 0x7ff/0x801 when only one axis scales) | `carmine_vcap_set_props` 0xa4c0-0xa6d0 | proven |
| Scaler kernel | horizontal 2-tap linear (the `srcw-2` margin keeps sample i+1 inside), vertical line repeat (no margin line) | same | **inferred** |
| Deinterlace | per (source, sink) config in `CVideoManager` (`DI_BOB / DI_WEAVE / DI_ODD_ONLY`); videoctrl maps mode 1 -> flags 1 "WEAVE", 2 -> flags 2 "BOB", 0 -> flags 4 "ODD ONLY"; WEAVE = capture start line halved (field coordinates) + L1M bit 28 | Root strings; dev-videoctrl 0x804306c-0x804309a; vcap_set_props 0xa6e6-0xa768 | mechanism proven; **value used for the DSP source unknown** (Root config table not decoded); model default WEAVE |
| Video layer | gf layer 6 is the only layer a vcap binds to (`carmine_vcap_bind_layer`: layer == 6) and the only one taking brightness/contrast/saturation/hue (setters: `7 - layer == 1`) = Carmine L1 | devg-carmine 0xab60, 0x13f60 | proven |
| Colour conversion | L1 YCbCr -> RGB matrix (per 256): R = 299 Y + 408 Cr; G = 299 Y - 100 Cb - 209 Cr; B = 299 Y + 516 Cb (BT.601 limited-range gains), offset field = 2 x brightness (0 neutral), contrast x saturation product capped at 0x7e90, hue via sin/cos | `carmine_update_l1_matrix` 0x13420 (literals 0x12b, 0x198, -100, 0xff2f, 0x204) | coefficients proven; Y-16 / C-128 input offsets **inferred** (the gains only fit limited range) |
| B/C/S/H in use | from Root's ProfileBrightness/Contrast/Color/Tint tables | Root strings | **unknown** (model: neutral) |
| Chroma 4:2:2 -> 4:4:4 in L1 | pair repeat | — | inferred |
| Layer order / blending | video layer under the HMI layer (`mainlayer=2`), HMI per-pixel alpha opens the video area | carmine conf; `emu/m3-notes/layermanager.md`; aa-inwindow.md | proven (emulator) / inferred (car alpha values) |
| Panel | 1280x480, 60 Hz | conf + register dump | proven |

## 3. Stock limits that bound our AA design (stream choice)

- **No AA resolution decodes on the stock DSP image**: the smallest AA video resolution is 800x480 and the stock decoder stops
  at 720 wide. A RAM-only image change (the AA installer's 3 words; nothing persistent) is required for any AA picture; with it:
  width <= 800 and <= 1620 MBs, i.e. **800x480 is the only AA resolution the car can decode** (1280x720 = 3600 MBs).
- Visible width is 720 (frame pool stride, unpatched): keep the AA UI inside x < 720 (`margin_w` >= 80).
- Profile: H.264 Main/Baseline decoder; do not let the phone choose High (inferred). AA phones send Baseline/CAVLC here
  (emulator logs: `stream 800x480 profile 66 level 3.1 CAVLC`, proven for the recorded test stream).
- **Frame rate**: the PAL port shows at most 25 distinct pictures/s (inferred); request 30 fps (AA minimum); 60 fps is wasted.
- Scaling: Carmine capture upscales with 11-bit factors; downscaling by the capture unit takes a different driver path (not modelled).
- Latency: car = arrival + vlead (ours, 50 ms) + DSP queue + up to one PAL frame; the repo claims ~190-350 ms on cars (untrusted).

## 4. Repo's patched DSP image vs stock (byte diff, proven)

The repo ships no image: `dspload patch` builds it on the car from the stock file. Built the same way in scratch
(`$TMPDIR/opencode/vfid/dvd_dm642.patched.bin`): **6 bytes differ, in 3 words**, nothing else:

| file | stock -> patched (capstone) |
|---|---|
| 0x094518 (0x9451a) | `mvk 0x2d0,a4` -> `mvk 0x320,a4` (720 -> 800) |
| 0x1ddcfc (0x1ddcfe-ff) | `mvk 0x2e,a5` -> `mvk 0x33,a5` (46 -> 51 MBs) |
| 0x09ba68 (0x9ba69-6b) | `stw a0,*+a3[0]` -> `NOP` (repo: late-frame skip counter) |

## 5. What the emulator does now

`vidsink.py` -> overlay file v2 (decoded **YCbCr 4:2:0**, no host scaling/colour) -> QEMU **0026** renders once per new frame:
720-px raster (black beyond the picture) -> line-repeated chroma -> capture viewport (tap: the plugin's C03 rect) -> weave
(QO_CTRL bit 1 = one field) -> devg-carmine step factors, horizontal linear / vertical line repeat, 4:2:2 chroma -> L1 BT.601
matrix -> panel rect at gf-6 depth. Pacing (vidsink): due = decode + vlead (`CIC_VLEAD_MS`, 50); at each 40 ms PAL frame
boundary the newest due picture is shown, older ones counted as skipped. `CIC_DSP=stock` refuses > 720 wide (no picture, as the
stock car would); default `patched`. Python reference `emu/aa/carvideo.py` (used by `cic-play.py`'s picture match).
Visible changes vs before: <= 25 fps, vertical line-repeat stair-steps on diagonals/text edges, 0.3 % horizontal stretch
(h factor 1531 instead of 1536: source columns ~718-719 not reached), 4:2:2 chroma, Carmine's matrix (vs swscale's).

Results: section 7.

## 6. Full DM642 emulation (evaluation only)

Needs: a C64x+ VLIW CPU model (no QEMU target; TI's simulators are proprietary; capstone only disassembles) with delay slots,
predication, SPLOOP-free C64x pipeline semantics, ~600 MHz of 8-issue work -> an interpreter runs the decoder 10-50x too slow,
so a JIT; DSP/BIOS-level peripherals: EDMA (QDMA used by the decoder: `start_Video_QDMA`), IDMA, timers, VP2 display FIFOs
and field interrupts, McASP (audio), the PCI host interface + mailbox that `dev-dspipc`/`dspipc-dm642.so` drive, the boot
loader (`BootloaderDM642_rel.bin`); plus a QEMU PCI device on the SH4 side. Estimate: months.
What it would change visibly vs this model: the decoder's true output (non-conformance, concealment on errors), the DSP's
real avSync decisions (skip/repeat, clock drift growth, startup backlog, the 1 MiB ring wrap errors the repo reports), its
real 4:2:0->4:2:2 and raster placement, and load-dependent drops. It would NOT settle the Carmine side (capture kernel,
deinterlace mode, L1 offsets), which is a different chip. Cheaper next steps with more value: decode Root's video
configuration tables (deinterlace for the DSP source, B/C/S/H defaults), and one on-car photo of a known test pattern.

## 7. Results

| Check | Result |
|---|---|
| QEMU 0026 renderer (C, compiled from sm501.c into a harness) vs `carvideo.py` on a decoded test-stream frame | **0 of 460800 pixels differ** (proven, `$TMPDIR/opencode/vfid/harness.c`) |
| vidsink offline (recorded `aa-video-aa-vfeed1.h264`, testsrc2, fed at 30 fps) | `stream 800x480 profile 66 level 3.1 CAVLC, 1500 MBs: DSP (patched...) decodes it`; in 30.0 fps, decoded 30.0, **shown 24.8/s**, 51 skipped in 10 s (proven) |
| Old vs new picture (same frame, Normal geometry) | `emu/run/aa-fidelity-side-vtest.png` (left: old ffmpeg RGB + bilinear, right: car model), `...-zoom.png` (3x: line-repeat stair-steps, no vertical smoothing) |
| m4v-best menu md5 (rebuilt QEMU) | `a83f4fcc9e302da9486103a12b2cbb47` at 30/45/60 s (proven) |
| m5 (`--settle 25 --back-cmd 'key 2'`) | 4/4 (proven) |
| `cic-play.py --aa --test aa` | **not run to a result**: run F1 found no phone (`hprelay-cic-F1.log`: "phone connect failed: Connection refused"; afterwards `adb devices` lists no device). Needs the user: reconnect the phone by USB, Android Auto settings -> menu -> Start head unit server (stop + start if running), `adb forward tcp:5277 tcp:5277`; then `cd emu/run && ./cic-play.py --aa --test aa --tag F2` (x2) and `python3 -I ../aa/carvideo.py side $TMPDIR/cic-aa-overlay-15299.bin side.ppm --shot cic-F2-aa.ppm` for the in-window side-by-side (keep it local: it shows the phone) |

Remaining inferred/unknown (in order of visible impact): deinterlace mode the car uses for the DSP source (WEAVE assumed;
ODD ONLY would halve vertical detail: `QO_CTRL` bit 1 models it), capture scaler kernels, the L1 input offsets, B/C/S/H
defaults, DSP raster placement and 4:2:0->4:2:2 method, decoder conformance, exact DSP pacing (modelled: PAL frame grid + vlead).

## 8. Second pass (2026-12-19): deinterlace, L1 adjustments, capture registers, from the car's binaries

Static only; nothing ran on the car. Inputs (copied out read-only): `analysis/cicroot/CicHighEceUsaRoot.elf` (carve of fs0p2, see its
README), dev-videoctrl (carve, `$TMPDIR/opencode/vfid/dev-videoctrl`, vaddr = file offset + 0x8040000, data LOAD 0x8049fac),
`private/dumps/lib-20261215/lib/dll/devg-carmine.so`, `private/dumps/hdd-20261217/usr/lib/libgf.so.1` (= the CICDUMP copy), `/etc/videoctrl-L6.cfg`
(hdd and CICDUMP identical), `analysis/hmimain/HmiMain.elf` (strings only). Register names from the Linux `carminefb_regs.h` (GPL,
public kernel header: documentation of the chip, not of the car) are marked **(kernel name)**. Disassembly: SDK objdump in `sh4qnx`.

### 8.1 Deinterlace mode for the DSP source -> **BOB unless a client sets one** (corrects the section 2 row)

| Step | Evidence | Label |
|---|---|---|
| Correction: dev-videoctrl maps mode **0 -> flags 2 "BOB", 1 -> flags 1 "WEAVE", 2 -> flags 4 "ODD ONLY"** (section 2 said 0 -> ODD ONLY, 2 -> BOB) | 0x804306c `mov.l @(4,r9)` mode; ==1 -> braf to 0x8044460 (`r5=1`, string 0x80483b4 "mode changed to WEAVE"); 0 -> `bra 0x8043c40` with `mov #2,r5` (string 0x8048374 "...BOB"); 2 -> 0x804308c `mov #4,r5` (string 0x804807c "...ODD ONLY"); all three call the `gf_vcap_set_flags` PLT stub 0x80411ac | proven |
| Same order as Root's enum `DI_BOB, DI_WEAVE, DI_ODD_ONLY` (name tables 0x80f2f14 etc., index 0 = "NO STRING") and `CVideoControlInterface::convertEDeInterlacingToMode` 0x80fa3f4 (1 -> 1, 2 -> 2, 0 -> 0) | Root | proven |
| dev-videoctrl's per-VP state (60 B, data 0x804a0e4 + 60 x VP): `{+0 8, +4 mode 0, +8 source 0, +12 brightness 0, +16 saturation 0, +20 hue 0, +24 contrast 0, +28..+40 viewport 0,0,720,576, +44/+48 input 720x576, +52 0, +56 dirty 0}` for both VPs | data dump | proven |
| Flags are only sent when dirty bit 9 is set by a devctl (0x8043062); the three `gf_vcap_set_flags` call sites are all in that handler | vc.dis | proven |
| devg-carmine with flags 0 or 2 takes the BOB path: neither flag 1 (WEAVE: CTRL bit 20, layer state bit 28, start line halved) nor flag 4 (buffer-mode bit 31) | `carmine_vcap_set_props` 0xa6e6-0xa736 | proven |
| Root persists only features 0-5 (enum from the name switch 0x80ed8a4: 0 BRIGHTNESS, 1 CONTRAST, 2 COLOR, 3 TINT, 4 VIDEOSTANDARD, 5 VIDEOVIEWPORT, 6 INPUTDIMENSION, 7 SIGNALDETECTION, 8 WATCHDOG, 9 CONCURRENT_USE, 10 DEINTERLACING, 11 CAPTURE_ONOFF): `CVMDevCtrlPersistency::getDefaultFeatureValue` 0x80f6e64 jump table covers 0-5 only, `CVideoConnection::getValue` 0x80fe700 reads persistency for 0-3 only; deinterlacing (10) has no default and no persisted value; it reaches dev-videoctrl only through `requestSetDeInterlacing` (clients: `SGVMTest`, `CSGVideoManagement`; HMI side has a `CPxyVideoSink::CDeinterlacing` property) | Root | proven (tables) / that nothing else sets it: inferred |
| Whether HmiMain (DVD player, the AA plugin's host) ever sets `CDeinterlacing` for the DSP connection | its vtable `0x09227fe0` has a single data reference (0x080a2924); setter call sites not found statically. The AA repo never touches deinterlacing (grep; untrusted anyway) | **unknown** -> on-car check 8.6 (1) |

So: if no client sets it, the car shows the DSP picture in **BOB**: one field per 20 ms, upscaled on its own (half the vertical
detail of each displayed picture, horizontal edges move by one raster line at 25 Hz). For our own native AA path we are the client
and can choose WEAVE (dev-videoctrl mode 1). BOB field placement (whether the second field is shown one raster line lower, as
modelled, or with another offset) is **inferred**; in BOB/ODD the driver does not halve the capture start line (only WEAVE does), so
for a viewport with sy > 0 the hardware's line coordinate meaning matters (**unknown**; AA uses sy = 0).

### 8.2 L1 brightness / contrast / saturation / hue (and the input offsets)

| Step | Evidence | Label |
|---|---|---|
| Root: unset brightness/contrast/color/tint per (source, sink) default to **0** (range -128..127); user values come from per-profile tables `ProfileBrightness/Contrast/Color/TintTable_1_0` (DataMapper) | `getDefaultFeatureValue` 0x80f6ed6 (`mov #0,r1; mov.b r1,...`) for features 0-3; strings 0x3a1838.. | proven |
| HMI has user gauges for video brightness (and contrast/colour/tint on TV): `CMultimediaVideoPlayerController::onGaOperationBrightness`, `CMultimediaVCDPlayerController`, `CMultimediaTVController` (contrast, color, tint), `CTerminalUIApp` | HmiMain strings | proven (exist); that a DVD-brightness change is stored for the DSP->display pair and so also applies to AA on the same pair: inferred |
| Setting VIDEOSTANDARD implicitly re-sends INPUTDIMENSION (6) and TINT (3) | `setFeature` 0x80fc2e0-0x80fc3b2 (`mov #6`, `mov #3`, string "requested --> Setting feature %s implicitly") | proven |
| dev-videoctrl range-checks each value to -128..127 (0x80422a0 with `mov #-128,r6; mov #127,r7`) and stores it unscaled: +12 brightness (0x80425f8), +20 hue (0x804267e), +16 saturation (0x804281c), +24 contrast (0x8042c7c); for the VCAP VP it calls `gf_vcap_set_contrast(+24)` 0x8043b20, `_brightness(+12)` 0x8043b40, `_saturation(+16)` 0x8043b80 with the raw value | vc.dis | proven |
| **Hue is never sent to the capture/L1**: dev-videoctrl imports no `gf_vcap_set_hue` (hue goes only to the ADV7180 by I2C, 0x8042d60) | import list | proven |
| libgf stores the raw value (`gf_vcap_set_brightness` 0x16cc0 -> vcap+0x44, contrast +0x48, saturation +0x4c, flags +0x50, hue +0x5c; dirty bits 0x10/0x20/0x40/0x80/0x800); no scaling | libgf.so.1 | proven |
| devg-carmine `carmine_vcap_set_adjustments` 0xa8e0 copies {brightness, contrast, saturation, hue} into the vcap's adjust block and calls `carmine_update_l1_matrix` (bsrf -> 0x13420) | devg | proven |
| L1 matrix 0x13420, writes display unit +0x1e0..+0x1f4 (disp0 = MMIO +0x100000, disp1 +0x140000): with b, c, s, h = brightness, contrast, saturation, hue: Yg = 299 (c+128) >> 7; k = min((c+128)(s+128), 0x7e90); sin/cos = (int) (sinf(h deg) x 65536) (0x133a0: x*2*pi/360, float 65536, `ftrc`); each chroma coefficient = ((coef x sin-or-cos) >> 16) x k >> 14 with coef 408 / -100 / -209 / 516 rotated by the hue; each register = coef0 & 0x7ff | (coef1 & 0x7ff) << 16; the 2nd register of each row (+0x1e4, +0x1ec, +0x1f4) also carries **(b & 0xff) << 17** (a 9-bit signed offset = 2b at bit 16) | l1matrix.dis | proven (arithmetic) |
| Neutral (b = c = s = h = 0, the default) gives exactly Y 299, R-Cr 408, G-Cb -100, G-Cr -209, B-Cb 516, B-Cr 0, R-Cb 0, offset 0 (sinf(90 deg) = 1.0f -> 65536) = what 0026 models | computed from the above | proven |
| Y - 16 / C - 128 input offsets: **no driver code programs them**, the only offset field is the brightness one (0 at default). The limited-range gains (255/219) only make sense with a fixed hardware -16/-128, so the model keeps them | absence in devg (all L1 writes are in 0x13420) | **inferred** (hardware); on-car check 8.6 (3) |
| Output rounding / clamping of the matrix | not in software | unknown (model: +128 >> 8, clamp) |

### 8.3 Capture scaler and registers (Carmine video capture unit, MMIO +0x200000 / +0x280000 for vcap 0 / 1)

From `carmine_vcap_set_props` 0xa400 (full listing `$TMPDIR/opencode/vfid/vcapprops.dis`), proven writes:
`+0x00` control: bit 20 = WEAVE, bit 30 = input source 2 (source 1 clears it); `+0x04` scale `(v << 16) | h` (5.11 fixed point,
0x800 = 1:1, as in section 2); `+0x10` buffer mode: bit 0 = 1, bit 12 = odd capture start column (4:2:2 chroma phase), bit 31 = ODD ONLY,
bits 16-23 kept; `+0x1c/+0x1e/+0x20/+0x22` 16-bit window x1, y1 (halved in WEAVE), x2, y2 (dev-videoctrl: x2 = x + w - 1,
y2 = y + h - 1, 0x8043bc0); `+0x48/+0x4c` = `((w & ~1) << 15) | h` of the input / output size, **only when either factor < 0x800**
(upscaling), and then display-unit `+0x120` bit 25 is set (= `L1_EXT_MODE` (kernel name); bits 24-25 cleared otherwise; meaning:
inferred "L1 scaler on"); `+0x80/+0x84/+0x88` sync values; MMIO `+0x181ff8` bit (12 + vcap) set for source 1 or 2.
Horizontal sizes go to the hardware in 2-pixel units (4:2:2 pairs, proven). No register write selects a filter kernel: no
interpolation/tap/coefficient register is touched, and bit 24 of `L1_EXT_MODE` is never set (only cleared). The kernels therefore
remain **inferred** (horizontal 2-tap linear from the `sw - 2` margin, vertical line repeat); only a datasheet or an on-car
readback/photo settles them (8.6 (2)/(3)). Downscaling (a factor > 0x7ff on both axes) takes another path (the window is rescaled
in software, 0xa4fe-0xa60c; the `+0x48` pair and bit 25 are not written): not modelled, AA never downscales.

### 8.4 4:2:0 -> 4:2:2 and raster placement

Nothing new statically: both happen inside the DM642 image (VP2 display driver, C64x code); dev-videoctrl's default capture input is
720x576 with viewport 0,0,720,576 (proven, 8.1 table), so the capture crop is exactly what the client sets as input viewport
(AAPlugin: 0,0,720,360 in Normal mode). The chroma line-repetition and top-left placement rows of section 2 stay **inferred**.

### 8.5 Other pixel changers on the L1 path

| Item | Evidence | Label |
|---|---|---|
| Gamma / dithering | devg-carmine has no gamma/dither code or strings; panel conf only sets timings, `dcm1=0x0c40`, `dcm3=0x010`; the car's `CarmineRegisterDump.log` holds no layer/L1 registers | software: proven none; hardware/panel (18- vs 24-bit LVDS): unknown |
| Chroma key / alpha / blending of layer 6 | neither Root nor dev-videoctrl imports any `gf_layer_set_chromakey/blending/alpha*`, `gf_vcap_bind_to_layer` or layer B/C/S/H setter; binding and blending belong to the layer manager (modelled, section 2 "Layer order") | proven (imports) |
| L1 hue | never set (8.2) -> 0 | proven |

### 8.6 On-car checks (READ-ONLY, for the user; not run)

1. **Deinterlace actually used**: play a DVD (and, separately, an AA session through the stock plugin), then
   `sloginfo | grep -E 'VP[01]: (mode changed|vcap|brightness|contrast|saturation|input viewport)'` (READ-ONLY). A line
   "VP1: mode changed to WEAVE/BOB/ODD ONLY" names the mode; no such line = never set = BOB (8.1). (slog verbosity may hide it:
   then no conclusion.)
2. **L1 and capture registers**: a small READ-ONLY probe (to be written and reviewed before use; `mmap_device_memory` with
   `PROT_READ | PROT_NOCACHE` of the Carmine BAR from `pci -v` (READ-ONLY), printing display +0x120, +0x1e0..+0x1f4 and vcap 1
   +0x00..+0x4c, +0x80..+0x88). Expected at neutral: +0x1e0 = 0x0000012b, +0x1e4 = 0x00000198, +0x1e8 = 0x079c012b,
   +0x1ec = 0x0000072f, +0x1f0 = 0x0204012b, +0x1f4 = 0x00000000; anything else = a stored user value. No such probe exists in
   `probes/` today.
3. **Offsets and kernels**: one photo of the panel showing a known test pattern through the DSP path (e.g. our tap's
   black/white/ramp frame): black level (Y 16 -> 0?) and the edge profile of a one-pixel vertical/horizontal line.

### 8.7 Model changes (QEMU 0032, `emu/aa/carvideo.py`)

- `QO_CTRL` bits 3..1 = the gf_vcap flags (WEAVE 1, BOB 2, ODD ONLY 4; WEAVE wins, then ODD ONLY, else BOB). **Default (0) = BOB**,
  the car's state with no client: one field per 20 ms of guest time, at its own raster lines, upscaled with the same factors; the
  overlay rows are redrawn when the field changes. `cicaalive-tap` writes 1 (enable only), so it now gets BOB; a native AA path that
  requests WEAVE from videoctrl should write bit 1 too. `carvideo.Car(f, geo, mode=BOB, parity=0)`.
- Unchanged (evidence confirms them): neutral L1 matrix incl. hue 0, scale factors, chroma pair handling.
- Proven: the real `qo_mode()`/`qo_car_render()` cut out of sm501.c into a harness (`$TMPDIR/opencode/vfid2/harness2.c`) vs
  `carvideo.py` on the decoded test-stream frame: **0 of 460800 pixels differ** for WEAVE, BOB field 0, BOB field 1, ODD ONLY and
  flags 1|4; `ninja qemu-system-sh4` without warnings.
- Acceptance on the rebuilt `emu/qemu-build/qemu-system-sh4` (0032), proven: m5 (`--settle 25 --back-cmd 'key 2'`) **4/4**
  (t_menu 9.1 s); m4v-best menu md5 `a83f4fcc9e302da9486103a12b2cbb47` at 30/45/60 s (`$TMPDIR/opencode/vfid2/acc/`).
  `cic-play.py --aa` not run (phone/port 5277 left alone).
