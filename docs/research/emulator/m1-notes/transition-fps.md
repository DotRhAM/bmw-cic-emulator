# Frame rate of HMI transitions in the emulator (2026-12-18/19)

Labels: **proven** = observed in a run named here (artefacts in `$TMPDIR/opencode/tfps/`, scratch), **inferred**, **untested**.
Emulator only; the car was not touched. Patches: `emu/patches/0029` (sm501 host 2D), `0030` (sh4 TLB flush), `0031` (accel/tcg JIT
mode); guest driver `emulator/guest/drivers/devg-qsm501.c`. Continues `responsiveness.md` section 8 and `emu/m3-notes/host-compositor.md`.

## 1. Method
Image = `var/images/specs/m4v-m5.json` with the instrumented fake-mtp / fake-otf / driver of `responsiveness.md` (log lines carry
`ClockCycles()` ms). Runner `tfps-run.py` (= `resp-run.py` + pcprof snapshots before/after each stage + macOS `sample` of the QEMU
process started 0.25 s after the key): boot, one-line bootstrap, stages `click` (open Radio) / `key 2` (BACK) 5-6 s apart, no
screendump polling. Frame rate = the HMI's own OTF line `[CPeer::endingFullscreenAnimation] N ms, X fps` (`stages.py`).
Guest profile = `emu/tools/pcprof` (instructions per function, window = one stage). Host profile = `sample`, thread "ALL CPUs/TCG"
(`leaf.py` exclusive, `incl.py` inclusive). Two other agents' QEMUs and the user's ran on the same Mac in most runs: fps values
below carry that noise; guest instruction counts do not.

## 2. Profile before (proven, runs b1 / p1 / d1; QEMU = installed binary with 0028)
One warm Radio open = 5.75e8 guest instructions, BACK = 6.2e8, guest 100 % busy:

| rank | where | share of guest instructions |
|---|---|---|
| 1 | libffb `ffb_process_pixel` + `ffb_ctx_blit` (per-pixel software blend, ~400 instructions per pixel) | 74 % + 7 % |
| 2 | driver `swz_rect` (texture word rotation around that software blit) | 3.8 % |
| 3 | kernel (procnto + its TLB-miss handler at VBR+0x400) | ~4.5 % |
| 4 | libc 2.9 %, HmiMain itself 2.0 %, libffb `ffb_draw_solid_rect_32` 1.9 %, libgf 0.5 % | |

Which calls (dev build of the driver that tabulates every call reaching libffb, run d1): during a transition HmiMain FADES, i.e.
it uses the blend modes with the constant M1 multiplied in, which the host 2D of 0023 rejected and the driver therefore left to libffb:
- ctx blit, flags 0x6008, **mode 0x50102** (M1 = source pixel alpha x constant), planemask 0x00ffffff, texture -> layer, mostly
  150x480: ~54 calls and 1.1 M pixels per transition = nearly all of rank 1 and 2. (Its alpha pass, mode 0x50602, already ran on the host.)
- ctx fill, flags 0x4008 (no planemask), **mode 0xc0102** (M1 = alpha map x constant = fading text): ~50 small fills per animation
  frame, ~0.2 M pixels per transition. Never went through the driver's `map_fill` (that requires origin nibble 8): one plain libffb call.
- core solid fill (`ffb_draw_solid_rect_32`), 400x480 once per frame: cheap per pixel, but 23 % of what is left once the two above are gone.
Timeline of one transition (b1): 6 frames at 35-40 ms, one frame of 360-400 ms (the HMI logs "397 ms processing time ...
CHmiTimerEvent"), 5 frames at ~55 ms: 12-15 fps.
Driver trace log: every frame wrote ~10 lines to `/dev/shmem/qsm501.log`, each an open/write/close (~1 ms of guest time per line
in the timeline), and the file grew ~400 bytes per frame without bound.

Host side, vCPU thread, same window (run n2, i.e. after the first fix, when the guest no longer saturates; 1 s window, 22 % halted):
`sm501_q2_blend` 10.7 % (the offloaded pixels), softmmu fill `superh_cpu_tlb_fill` 11.3 % (`get_physical_address` 7.6 %), LDTLB
`cpu_load_tlb` 7.2 % (`tlb_flush_page_by_mmuidx` over all 16 mmu indexes 4.6-8.6 %), `helper_lookup_tb_ptr` 12.8 %, MMIO store/load
slow path 14.9 % / 7.9 % (including the blend), `cpu_io_recompile` 6.2 %, `cpu_restore_state` 2.3 % (`g_tree_find_node` 3.8-6.6 %),
`pthread_jit_write_protect_np` 3-8 % (called on every `cpu_tb_exec`), JIT code 10.6 %, `tb_gen_code` 0.4 %. BQL waits: 0.1 %.
The guest takes **221 000 TLB-miss exceptions per transition** (pcprof: executions of the handler at VBR+0x400; 64-entry UTLB, HmiMain's
working set), which is what the TLB / restore / lookup rows are. (In run p1 the vCPU thread showed 30 % in a mutex under
`tb_gen_code`: that is the pcprof plugin's own lock while a snapshot is written, not QEMU.)

## 3. Changes
1. **Host 2D: the fade modes** (0029 `hw/display/sm501.c`, 2D functions only; + driver for b and c):
   a. BLEND accepts M1 origin 0x50000: `m1 = ((M1 * Sa + 255) >> 8) & 255` (libffb.so.2 0xd420), then the existing 0x0102 arithmetic.
      Needs no driver change: the driver already offered the call and passed M1.
   b. FILLMAP accepts mode 0xc0102: `m = ((M1 * map + 255) >> 8) & 255` (libffb 0xd480), colour lanes as 0x80102, alpha lane =
      libffb's own (`min(255, (m*m + (255-m)*m + 255) >> 8)`, as in BLEND). Driver: a new branch for ctx slot 2 with mode 0xc0102,
      blend without planemask, non-texture 32 bpp VRAM destination.
   c. FILL (op 4): solid 32-bit rectangle. Driver: core slot 4 -> `host_fill` (CPU-writeable VRAM surface without the byte-swap
      flag, rectangle inside the surface; libffb's draw hook `ctx[3][0]` is still called).
   d. BLEND skips the store when m1 = 0 and the alpha lane is kept (result = destination, exact).
2. **Driver trace log** (`devg-qsm501.c`): the layer setters log a value only when it changes (a flip between a layer's two
   buffers is not a change), `layer_update_end` only after such a change, `layer_update_begin` / `query_surface` / unchanged
   `layer_update_end` only for their first 64 calls per process. Still one open/write/close per line: a cached descriptor does not
   work (proven, run n3: io-display closes its descriptors after probing the driver tables; its later lines were lost).
3. **TLB-entry flush only where the entry can live** (0030 `target/sh4/helper.c`): a private (SH=0) entry is flushed from the softmmu
   slot of its ASID (and untagged slots) instead of all 8 slots x 2 indexes; shared entries and MMUCR.SV keep the full flush.
4. **JIT write/execute mode tracked per thread** (0031 `accel/tcg`): `cpu_tb_exec` no longer calls `pthread_jit_write_protect_np(1)`
   when the thread has not switched to write since (macOS/Apple-silicon hosts; a no-op elsewhere).
Not done: guest TLB misses themselves (inherent to the 64-entry UTLB; the car takes them too), `cpu_io_recompile` for the driver's
~10 MMIO writes per 2D call (a command ring would remove them; ~25 k MMIO per transition against 221 k TLB misses), a faster
`sm501_q2_blend` loop (now the largest single host item, 6-12 % of a transition second).

## 4. Bit-exactness of the new host operations (proven)
Dev build of the driver with a verify mode (`$TMPDIR/opencode/tfps/src/devg-qsm501.c`): every call the host accepts is executed
twice, host first, then the destination rectangle is restored and libffb / the old software path runs; the two results are compared
word by word. Runs v5 / v6 (Radio open/BACK, second menu entry open/BACK): **10 240 calls, 31.0 M pixels, 0 differing pixels**,
of which mode 0x5 (0x50102 / 0x50602) 396 calls, 0xc0102 221-372 calls, solid fills 35, the old 0x10102 / 0x10602 / 0x80102 paths
the rest (so 0023's operations are re-verified against libffb as well, including the m1 = 0 shortcut).
End frames of every stage are byte-identical to the baseline run (md5 `56388c63...` menu / `d517fede...` Radio) in all runs.

## 5. Numbers (proven)
Guest instructions per transition (pcprof, run p4 = fade modes + log change; fills still in the guest):
open 5.75e8 -> 1.12e8, BACK 6.2e8 -> 9.9e7.

HMI-reported animation, warm transitions (the first open of a session is cold: lazy start + cold JIT, 7-23 fps in every build):
| run | QEMU / driver | Radio open | BACK |
|---|---|---|---|
| r5 (responsiveness.md) | 0028 | 845 ms 10 fps, 813 ms 13 fps | 841 ms 14 fps, 816 ms 15 fps |
| b1 | 0028 | 801 ms 12 fps, 785 ms 15 fps | 815 ms 12 fps, 837 ms 14 fps, 772 ms 15 fps |
| n2 | + fade modes (1a, 1b) | 790 ms 27 fps, 812 ms 28 fps | 808 ms 22 fps, 783 ms 28 fps, 771 ms 28 fps |
| n5 | all of section 3 | 781 ms 30 fps, 781 ms 30 fps | 777 ms 30 fps, 783 ms 30 fps, 779 ms 30 fps |
| n6 | installed `emu/qemu-build` binary (0029-0031) + rebuilt driver | 823 ms 29 fps (first, cold), 774 ms 31 fps, 770 ms 31 fps | 777 ms 30 fps, 776 ms 30 fps, 773 ms 31 fps |
The "N ms processing time" stall lines of the transition are gone (b1: one 365-400 ms frame per transition). 30 fps is where the
HMI's own animation timer stops (frame spacing 28-33 ms in the driver timeline; inferred: a ~33 ms timer), so the transition now
runs at the HMI's rate: in n5 the vCPU thread is halted 41-48 % of the second that contains the transition (n2: 21-34 %, b1: ~0 %).
Run-to-run noise with other QEMUs on the machine: n4 (same as n3/n5 for the guest) measured 22-28 fps.

## 6. Acceptance
All proven, one run each unless noted. Stage 1 = scratch QEMU (`$TMPDIR/opencode/resp/qb`, same source) + scratch images with the new
driver (`acc1.sh` / `acc1.log`); stage 2 = installed: `emu/m3/build.sh`, `emulator/image/mkimg-m4v.sh best coding-nphb`, `mkifs.py` of
`m4v-m5.json` / `cic.json` / `m3.json` / `m3b.json` / `m3c.json`, `cd emu/qemu-build && ninja qemu-system-sh4` (binary of 00:24)
(`acc2.sh` / `acc2.log`; artefacts `$TMPDIR/opencode/tfps/acc/`).
| check | stage 1 | stage 2 (installed) |
|---|---|---|
| `emu/qemu-build/tests/sh4-tlb/run.sh` | PASS | PASS |
| m5 (`--settle 25 --back-cmd 'key 2'`) | 4/4; menu / rot / press / back frames byte-identical (cmp) to `$TMPDIR/opencode/perf/m5a/` | 4/4, same four frames identical |
| m4v-best menu md5 at 30 / 45 / 60 s | `a83f4fcc9e302da9486103a12b2cbb47` x3 | `a83f4fcc...` x3 |
| `cic-play.py --test accept` | 8/8 | 8/8 |
| `cic-play.py --test nav` | 16/16 | 16/16 |
| M1 `m1-loop.py 2` | 2/2 clean | 2/2 clean |
| M2 `m2-console.py` + `m2-compare.py` | not run | RESULT PASS |
| m3c `--mode blit` / `--mode layers` / `--mode lm --cfg car` | not run | 14/14 PASS / 14 points PASS / 9 points PASS |
Not run: `cic-play.py --aa --test aa`, doom-run / doom-play, memtest, m3-run, m3b-run.
NOT rebuilt (they still carry the previous driver; it works with the new QEMU and already gets the 0x50102 offload, but not the
0xc0102 / solid-fill offload and not the smaller trace log): `cic-aa.ifs`, `doom.ifs`, `cic-app.ifs`, `cic-wd.ifs`, `cic-wdplug.ifs`
and the `cod-*` images. The installed binary of 23:39 (built by the AA work from the shared source) already contained 1a and 1b of section 3 (inferred from the edit and build times).
m5's own `t_press` / `t_back` (2.26 / 1.91 s) do not move: they are dominated by the harness (section 1 of `responsiveness.md`).

## 7. Side findings
- The Telefon screen ("Bitte warten..." with a spinner) animates forever and keeps the guest busy; with a slow (verify) driver the
  console starves and a runner that reads logs over the console hangs (runs v1 / v3). Not a hang of the emulator.
- A host 2D bank claimed with `Q2_ALLOC` and never executed stays busy (64 banks): a client that dies between claim and GO leaks
  one. Seen only with the dev verify build (which leaked on purpose by mistake); untested in normal use.
