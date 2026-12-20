# Responsiveness of the emulated CIC: where the wall time goes (2026-12-18)

Labels: **proven** = observed in a run named here (artefacts in `$TMPDIR/opencode/resp/`, scratch), **inferred**, **untested**.
Emulator only; the car was not touched. Car evidence = `private/captures/cic7331-*.log` (MOST telegram timestamps of the running car).
QEMU patch: `emu/patches/0028-tmu-lost-underflow-replay-and-submillisecond-main-loop-wait.patch`.

## 1. Method (no screendump polling)
Scratch image `t1/t2/t3.ifs` = `var/images/specs/m4v-m5.json` with instrumented copies of fake-mtp, fake-otf and the display driver whose
log lines carry `ClockCycles()` in ms (TMU1 count; QEMU derives it from the virtual clock; it matched host time to 0.1 % over
9 s intervals, proven), plus two probes: `gclk` (tick clock `CLOCK_MONOTONIC` against ClockCycles every 250 ms) and `gidle`
(priority-1 spinner: guest busy share per 50 ms). Runner `resp-run.py`: boot, bootstrap, input stages 9 s apart, one screendump
per stage, then the logs are read back over the console. `tl.py` merges them into one timeline, `stages.py` summarises.
ClockCycles note: on this kernel the 32-bit count and `cycles_per_sec` sit in the HIGH words of the 64-bit values
(`qtime.cycles_per_sec` reads 0x00bcd3d8_00000000, as on the car's `pidin syspage`); shift both by 32.
The m5 `t_rot/t_press/t_back` figures include ~0.6 s of console typing of the inject command, up to 50 ms inject poll, the
`click` command's own 150 ms press->release hold and a 0.25 s screendump poll grid; they are not key-to-frame latencies.

## 2. Guest clock rate: the tick clock ran slow (proven) -> patch 0028
| run | QEMU | tick ms / ClockCycles ms, 150 s session | per 5 s window |
|---|---|---|---|
| r2 | installed binary before 0028 | 0.762 | 0.80 idle (constant), 0.60 during HmiMain start, 0.71-0.78 while the HMI works |
| r3 | with 0028 | 0.998 | 0.99-1.00 everywhere |

ClockPeriod is 999 999 ns in the guest (1 ms tick, TMU0 Pck/4, as the car's qtime rate 80808080 fs implies): the configuration was
faithful, the delivery was not. Cause: the macOS host has no `ppoll()`, QEMU's main loop then waits with `g_poll()` in whole
milliseconds rounded up; a 1 ms periodic timer is serviced late, the lateness accumulates until two expiries arrive back to back
and the second finds UNF still pending = a lost tick (inferred from the code and the constant 0.80; the fix confirms it). Under
load more ticks are lost (BQL held, vCPU slower than one tick in reaching the handler). QNX counts ticks, so every HMI timer,
animation and timeout was stretched by 1.25x idle and up to ~2x during a transition (the HMI's own "N ms processing time" lines
about doubled once the clock was right: r2 184-210 ms, r3 393-404 ms for the same event, i.e. the old clock ran at ~0.5 there).
Fix: (a) `sh_timer.c` replays underflows that arrived while UNF was pending, (b) `qemu_poll_ns()` waits the sub-millisecond rest
with `pselect()`. Which of the two contributes how much was not separated (untested). Not a timer hack on the guest side: the
car's tick is 1 ms of real time, ours now is too. qidle's `sleep` does not delay wake-ups measurably (rot: telegram -> frame 85-90 ms
with the vCPU halted before the event, proven r2/r3).

## 3. Per-step timelines (ms after the inject line is read by fake-mtp; proven, runs r2 = before, r3/r4 = with 0028)
Rotate one detent: telegram to HmiMain +0..2, selection frame committed (`layer_update_end`) **+85..111** (r2 85/87, r3 90/111,
r4 88/97/51); the guest is busy ~90 ms and idle afterwards. Car: `E5:01 0xC10` -> `CF:01 0x200` (new focus item reported) 2 ms
(captures, every rotation); the car's frame time is not in any capture.

Open Radio from the main menu, warm (r4, second open):
| step | t (ms) | note |
|---|---|---|
| inject read, press telegram `E5.01 C20 01` out | 0 / +2 | |
| pressed-row frame committed | +59 | |
| release telegram `C20 00` out | +215 | the `click` command holds 150 guest-ms; on the car this is the finger |
| HmiMain `[RAD_MAIN] ...`, `graphicalContextChanged (571, 978)` | +266..282 | release -> logic ~50 ms; car: release -> `CF:01 0x200` median 12 ms (n=36, min 4, p90 114) |
| first transition frame | +362 | |
| frames | +428, +486, +552, +803, +1070 | two frames cost ~250 ms each (HMI: "247 ms / 266 ms processing time ... CHmiTimerEvent") |
| last frame; HMI: `endingFullscreenAnimation 818 ms, 8 fps` | +1132 | guest 100 % busy from +283 to +1149, idle after |

No MOST request leaves HmiMain during a Radio open here and none is waited for (the only traffic is the periodic 16 s
"notification retry" for FBlocks nobody answers); so fake reply latency is **not** a cause for this path (proven for rot / Radio /
BACK / Telefon). The transition is a time-based animation of ~0.8 s: over 40 logged transitions the HMI reports 765-980 ms at
anything between 7 and 24 fps (and 1.5-2 s only when it gets < 5 fps). Inferred: the car shows the same ~0.8 s transition, at a
higher frame rate.

Key -> last frame of the transition (ms, from `stages.py`):
| transition | before (r2) | with 0028 (r3) | with 0028 (r4, Radio) |
|---|---|---|---|
| open, first time (lazy subsystem start, cold JIT) | 2574 | 2283 | 2130 (stalled once, see below) |
| BACK | 1595 / 1750 | 1065 / 1043 | 1061 |
| open, warm | 1699 | 1115 | 1147 |
Of the ~1.1 s now: ~0.2 s is the scripted press hold, ~0.05 s release -> logic, ~0.82 s the HMI's own animation. So the latency is
at the HMI's nominal value; what still differs from the car is smoothness: 8-13 real frames per second during a transition
(guest CPU-bound: 100 % busy), where the old numbers ("24 fps") were frames per dilated guest second.
r4 only: three HMI stalls with the guest idle ("825 / 646 / 448 ms processing time ... CHmiTimerEvent", release telegram not
fetched for 1 s). r4 ran the `gidle` spinner; r2/r3 (no spinner, same inputs) show none, so they are treated as an artefact of
the probe (inferred, not explained).

## 4. Menu drawn -> first key accepted (proven)
HmiMain's side (r2 timeline): CentralRegistry `02.00 0xA01` in -> proxies active, notification registrations and the `E5.01 0xC30`
config out within 95 ms, acknowledged +130 ms; `0xA00 = 2` -> `ConfigStatus=2` +5 ms; Monitor `6F.01 0x400` / `D1.02 0x432`
status -> `enableScreen`, second C30 config, acknowledged +20 ms. Total ~0.2 s of HmiMain work. Everything else was the host
runner: cic-play slept 2 + 20 + 2 + 2 + 25 s between and after the four telegrams and typed them at 30 ms per character (~11 s),
after a 3 s screendump poll and a 4 s sleep: **~65-70 s from the menu being visible to the first usable key**.
(The M5 note "C30 is sent ~14 s after activation" no longer holds: +95 ms in r2/r4.)
Change (`emulator/runner/cic-play.py` `nm_prepare` / `nm_bootstrap` / `wait_menu`): the same four telegrams in the same order are stored in
the guest while the menu loads and released by one short console line; fake-mtp's `wait 300` inject command spaces them. Proven
with the scratch runner (`--fastboot`, r4): bootstrap complete 0.9 s after the line, first rotate 5.7 s later accepted (frame +88 ms).
Car comparison: no capture covers a boot; in the running car a notification registration is answered with a status after a
median of 44 ms and a request after 16 ms (n=311 / 77).
Not done (untested): sending the bootstrap before the menu is drawn (e.g. on HmiMain's "registration complete" telegram), which
would remove the menu detection poll as well.

## 5. Input path
host key -> SCIF0 -> fake-ch4 (4 ms serial poll) -> inject file -> fake-mtp. fake-mtp reopened the inject file every 50 ms
(0-50 ms per key, 25 ms mean); now the file stays open and is read every 10 ms (`thr_inj`, `INJ_POLL_MS`). Car: telegram ->
HmiMain reaction 1-2 ms.

## 6. Numbers
m5 (`m5-run.py --settle 25 --back-cmd 'key 2'`, headless, includes the harness overheads of section 1):
| | before 0028 (qemu-perf.md) | with 0028 |
|---|---|---|
| t_menu | 12.2-15.3 s | 9.1 s |
| t_rot | 1.03 s | 1.04 s |
| t_press | 2.9-3.2 s | 2.22 s |
| t_back | 2.8 s | 1.9 s |
Acceptance: see section 7.

## 7. Acceptance (installed `emu/qemu-build` binary; it has contained 0028 since 22:10, built together with 0025)
All proven, one run each unless noted, artefacts `$TMPDIR/opencode/resp/acc/` (`acc.sh`, `acc.log`):
- `emu/qemu-build/tests/sh4-tlb/run.sh`: PASS (= expected.txt).
- m5 (`--ifs ../ifs/out/m4v-m5.ifs --guest 'ksh /etc/m4v.sh' --settle 25 --back-cmd 'key 2'`): 4/4; menu / rot / press / back frames
  byte-identical (cmp) to the pre-0027 baseline frames in `$TMPDIR/opencode/perf/m5a/`.
- m4v-best menu md5 `a83f4fcc9e302da9486103a12b2cbb47` at 30 / 45 / 60 s.
- `cic-play.py --test accept`: 8/8, with the new bootstrap (first rotate ~4 s after the menu is detected instead of ~60 s).
- M1 `m1-loop.py 2`: 2/2 clean. M2 `m2-console.py` + `m2-compare.py`: RESULT PASS.
- `cic-play.py --aa --test aa`: NOT run. `adb forward --list` shows tcp:5277, but the user's own `cic-play --aa` session was running
  against the same phone the whole time; a second head-unit client would have disturbed it.
- After the fake-mtp change (section 5; `emulator/guest/fakes/mtp/build/fake-mtp` rebuilt, `emu/ifs/out/cic.ifs` and `m4v-m5.ifs` rebuilt from the
  unchanged `cic.json` / `m4v-m5.json`): m5 4/4 again, four frames byte-identical, t_menu 12.2 / t_rot 1.03 / t_press 2.25 /
  t_back 1.86 s; `cic-play --test accept` 8/8 again. `cic-aa.ifs` and `m4v-best.ifs` were NOT rebuilt (still the 50 ms poll).
- Scratch run r5 (0028 + 10 ms poll, bootstrap in one line, first rotate 2.5 s after it): rotate -> frame 28-65 ms; Radio open first
  1198 ms, warm 1078 ms; BACK 1028-1055 ms; `rot 3` three frames; tick/ClockCycles 0.998; no stall (no `gidle` in this run).
- Not re-run: memtest, m3c, doom-run (0028 touches only the timer and the main-loop wait).

## 8. Next candidates (untested)
- Frame rate during transitions (8-13 fps, guest CPU-bound): per-frame guest work, then TCG cost per guest instruction (TLB-miss
  exceptions, `cpu_io_recompile` for MMIO-heavy driver code). Needs a host profile of the vCPU thread inside a transition.
- The cocoa window: the display update composes layers under the BQL every refresh; with 0028 a long BQL hold no longer loses
  guest time, but its effect on frame rate was not measured here (all runs headless; `hw/display/sm501.c` belongs to the AA work).
- Answer the remaining notification registrations (10.01, CF.01, D1.02, 05.00, C9.00) so the 16 s retry cycle stops.
- Bootstrap from inside the guest (no console typing at all).
