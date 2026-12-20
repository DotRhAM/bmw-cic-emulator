# AA inside the CIC window (B1) + robustness of the AA video path (2026-12-18)

Emulator only; the car was not touched. Phone reached only through `adb forward tcp:5277 tcp:5277` + `emu/aa/hprelay.py`
(adb used: `devices`, `forward --list`). HU cert/key by path only. Screenshots with the phone's picture stay local in `emu/run/`
(`cic-W*-aa*.png`) and are not described here. Labels: **proven** (run named), **inferred**, **untested**.

## 0. What the user sees now

`cd emu/run && ./cic-play.py --aa`: ONE window. CD/Multimedia (Enter), Left, rotate to "Android Auto", Enter, Enter on Connect:
about 5 s later the AA picture appears inside the CIC window, in the AA page's video area (x 256..1215, full height, Normal mode),
with the CIC's left arc/knob column and the HMI status elements drawn above it as on the car. Q/E rotate, Enter press etc. go to
the phone from the same window. MENU (key 1) shows the normal CIC main menu over the running session; Connect brings AA back.
No ffplay window any more (the "q closes the viewer" failure is gone with it).

## 1. Design (what was built)

| Piece | What |
|---|---|
| `emu/patches/0025-sm501-host-video-overlay.patch` (`hw/display/sm501.c`) | **host video overlay** in the 0023 QL window: a picture that is not in guest memory but in a host file (`-global sysbus-sm501.host-overlay=PATH`), composed as one more layer at a guest-chosen depth with bilinear scaling src-rect -> dst-rect. Registers `QO_CTRL/SRC/SSIZE/DST/DSIZE/DEPTH/STAT/SEQ/KICK` at 0x40..0x60 (doc in the file header). Shows only frames newer than the enable (never a stale picture), hides itself 3 s after the last guest kick (owner died). Live registers, not touched by the driver's QL_COMMIT. Only rows of a new frame are recomposed |
| `emu/aa/vidsink.py` (rewritten) | socket reader thread (never waits for the decoder) -> queue -> one low-latency `ffmpeg` (h264 -> 800x480 BGRA) -> overlay file (2 buffers, header seq/cur). Decoder behind (> 2 MiB) or dead: drop, restart, close the connection once so QEMU reconnects and the tap resends SPS/PPS + asks for an IDR. `--record FILE` (tests) keeps the H.264 |
| `emu/aa/cicaalive-tap.c` | maps the QL window (0x13ef0000), places the overlay with the plugin's own geometry (same screen-mode files + geom.txt as AAPlugin `geom_load`, re-read every second), depth = Carmine gf layer 6 (video layer, below the HMI layer 2), enables it at the first IDR, kicks it every 250 ms, disables it on exit (aap.stop / parent gone / SIGTERM/INT/HUP). Appends an access unit delimiter to every picture (decoder emits it at once) |
| `emu/aa/hprelay.py` | SIGUSR1 = drop the current phone session (USB-unplug stand-in for the test); epoch time on "session start" |
| `emulator/runner/cic-play.py` | `--aa`: overlay file in $TMPDIR, `-global sysbus-sm501.host-overlay`, chardev `reconnect-ms=100` (was 1000), both MOST rule files (aa-most + cic-most + state); host-port busy check (refuses to cross-connect with another cic-play); `--test aa` uses its own ports 15298/15299 and waits while another relay has a phone session; ffplay / `--aa-noplay` removed |
| `emu/aa/build.sh` | tap built with `-I/aa/src/common` (aap_paths.h) |

Why the overlay sits at the video layer's depth and not on top: the HMI layer (gf 2, per-pixel alpha) is transparent in the AA
page's video area and opaque elsewhere, exactly as on the car with the Carmine video layer below it. So the HMI alone decides
visibility: the AA page shows the picture, the main menu (MENU) covers it, the HMI header/status elements stay on top (proven W1-W4,
`cic-W*-aa.png`, `cic-W*-aa-menu.png`). No change to HmiMain, AAPlugin, layermanager or the driver.

## 2. Robustness findings (user report)

| Symptom | Cause | Now |
|---|---|---|
| "q/Esc in the AA window closed it, HMI stayed bugged as if AA still running" | ffplay quits on q/Esc; vidsink started a new ffplay but fed it mid-stream without SPS/PPS (`vidsink-cic-C1.log.ffplay`: "non-existing PPS 0 referenced", proven) so it never showed a picture, while the AA session really kept running and the AA page kept the iDrive (inferred from `hprelay-cic-C1.log`: one session, 348 s) | no viewer window; decoder restart re-feeds cached SPS/PPS and forces a new IDR (proven: decoder killed mid-session, picture back, W1-W4) |
| "CIC window bugs when AA loads" | cic-hostpipe TX is `qemu_chr_fe_write_all` (synchronous, BQL held): the old vidsink wrote into ffplay's stdin inline, so a slow ffplay start/stall back-pressured the socket and froze the whole emulator (inferred from the code path; not measured) | reader thread never blocks on the decoder; > 2 MiB backlog is dropped |
| second window slow to appear | ffplay only started at the first bytes, then created its window | gone (picture in the QEMU window) |
| end of session | proven clean: phone drop -> libcicaa session end -> plugin stop flow ("restore sink ... disconnect video ... Stopped.", "cicaalive exit status") -> tap exits and switches the overlay off -> MENU shows a menu frame identical (0 px in the menu area) to the one before AA, rotate moves exactly one row (W3, W4) |

## 3. Latency, Connect press -> picture (s, host clock)

| | phone session start | first frame at host | decoded | in the window |
|---|---|---|---|---|
| before (ffplay; logs C1, PV) | n/a | session start + 4.85 (2 sessions) | - | + ffplay window start (not measured) |
| W1 (overlay, reconnect 1000 ms) | - | 5.56 | 5.61 | 6.89 (coarse poll) |
| W2 (reconnect 100 ms, AUD) | 0.50 | 4.74 | 4.75 | 5.65 |
| W3 | 0.52 | 4.76 | 4.80 | 5.30 |
| W4 | 0.44 | 4.64 | 4.65 | 5.59 |

"in the window" is a screendump poll (~0.3-0.5 s resolution) that also needs the HMI's AA page to have opened (it does so at
"Player started."). Host decode is ~10-50 ms (ffmpeg 8.1, `-flags low_delay -probesize 32 -analyzeduration 0 -threads 1`, AUD
after every picture: median 75 ms -> about one frame less, bench with a recorded stream, proven); `-fflags nobuffer` makes ffmpeg 8.1
produce NO output on a pipe (proven) and is not used. The remaining ~4.2 s from session start to the first frame are guest-side
(inferred from `aa-cic-W1-cicaa.txt`): TLS + service discovery ~2 s on the emulated CPU, then the plugin's display flow (MOST
round-trips through fake-mtp, 250 ms ticks) until it spawns cicaalive (~1.5 s), then the phone restarts its video for the requested
IDR (~0.6 s; the ring drops everything while no reader is attached, so the first IDR is lost by design of libcicaa).

## 4. Runs (`cd emu/run && ./cic-play.py --aa --test aa --tag T`)

| Run | Result |
|---|---|
| W1 | 13/14: everything in the window works; failed only a "left column unchanged" check that was wrong (the AA page legitimately redraws the left column; check removed) |
| W2 | 12/13: failed "MENU frame" only because the HMI alternates "Main menu" / clock in the header by itself (check now compares the menu area below the header, left of the status panel) |
| W3 | 12/13: menu area 0 px different, but an extra "AA picture match < 0.3" condition gave 0.31 on grey menu areas (removed: pixel diff 0 already proves the picture is hidden) |
| **W4** | **13/13** with the final test: picture in the window (match 0.98), rotate (rail 3730 px each way), press (273280 px), decoder kill + recovery (match 0.94), MENU over the running session 0 px, disconnect -> "Stopped." + cicaalive reaped, MENU after 0 px, rotate +1 = one row |
| W5 (`--aa-start auto`, Autoconnect button) | **no phone answer**: every ~6 s the plugin's autoconnect started a session, the relay connected, the phone accepted and sent 0 bytes, libcicaa gave up after 5 s (`hprelay-cic-W5.log`, 37 sessions). Killed |
| W6 (Connect) | same: phone accepts, sends nothing (`hprelay-cic-W6.log`). The phone's head unit server needs the user (§5) |

Regression with the rebuilt QEMU (patch 0025): m4v-best menu md5 `a83f4fcc9e302da9486103a12b2cbb47` at 30/45/60 s (`m4-shotovl1-*.png`),
m5 4/4 (`m5-run.py --ifs ../ifs/out/m4v-m5.ifs --guest 'ksh /etc/m4v.sh' --settle 25 --back-cmd 'key 2' --tag ovl1`), proven.

## 5. Open

- **Phone side (needs the user):** after W4 the head unit server accepts connections but never answers (W5, W6). Stop + Start head
  unit server in the AA developer menu, then `adb forward tcp:5277 tcp:5277`. Whether W4's abrupt drop (hprelay SIGUSR1, a TCP close
  mid-session like an unplug) caused it is untested (W1-W3 also ended that way and the next run worked).
- **User symptom 1 (Autoconnect "triggered AA, no window, died, back to the HMI")**: W5 reproduces exactly this pattern with a phone
  that does not answer: autoconnect retries every ~6 s, each session dies after 5 s (inferred to be the user's case too; the user's own
  logs of that attempt were overwritten). With an answering phone, Autoconnect from the AA page is untested; autoconnect from boot
  (`--aa-auto`) starts the display while the main menu is up and HmiMain refuses the AA page (aa-route.md A2): with the overlay the
  picture then simply stays under the menu until the AA page is opened (inferred from the depth design, untested).
  `--test aa` now stops at once with PHONE-NOT-ANSWERING and the recovery steps.
- Latency floor is guest-side (TLS + plugin flow + IDR restart, §3); a resident ring reader would save at most ~0.3 s (the page opens
  at "Player started." anyway) and was not done.
- Pad right / BACK inside AA still do not change the picture (as aa-route.md §5: delivered to the phone).
- "E sometimes rotates twice" (user): key path (cic-keys / keybridge), not touched here.
- Overlay geometry follows the plugin's screen-mode files; modes other than Normal untested in the window.

> **2026-12-18 update (fidelity, `aa-video-fidelity.md`):** the overlay now carries the decoded YCbCr 4:2:0 picture (file v2) and QEMU patch
> 0026 applies the car's post-decode chain (DM642 720-px PAL raster, Carmine capture scaler factors, L1 BT.601 matrix) instead of
> ffmpeg RGB + bilinear; vidsink paces pictures to the PAL frame clock (<= 25/s). `ovl_match` uses `emu/aa/carvideo.py`.
