# Doom v5 — present thread, re-assert, hard keys, BACK quit, scaler unroll (2026-12-17, OFFLINE)

Nothing in this work touched the car. All results below are host / cross-build results.

## Files changed
- out/doom/dg_scale.c      — rows_k2/rows_k4 written as explicit stores (ST2/ST4 macros), with
                             n==2 and n==3 row-span specialisations; generic n kept for other ratios. DG_CONV unchanged.
- out/doom/dg_ch4.[ch]     — hard-key decode (pay[4]==pay[5]==0, pay[6]!=0; state pay[3]); 16-entry edge
                             ring {code, down, t}; dg_ch4_hardkey_pop / dg_ch4_hardkey_name / dg_ch4_quit_requested;
                             BACK held >= DG_CH4_QUIT_MS (1000) sets a sticky quit (checked against the clock while
                             still held, and again on release). Stats ev_hard, hk_dropped. Hard keys still count in ev_key.
- out/doom/dg_present.[ch] — NEW. Two-canvas pipeline: FREE→RENDER→READY→BUSY→FREE, one present thread,
                             mutex+condvar, timed waits (100 ms poll), re-assert scheduling, failure/grace teardown.
- out/doom/dg_qnx.c        — rewritten around dg_present: every gf_*/lmgr* call is inside pt_setup / pt_present /
                             pt_reassert / pt_teardown (present thread). Render thread only scales into canvas memory.
                             Hard-key log lines, BACK quit, new stats.
- out/doom/t_host_check.c  — +39 checks (hard keys, BACK quit with fake clock, real-thread pipeline tests).
- out/gfx/lmgr.[ch]        — up to CF_LMGR_MAX_CANVAS=2 canvases: cf_lmgr_add_canvas, cf_lmgr_canvas_at,
                             cf_lmgr_commit_from(l, idx, rect); cf_lmgr_canvas/commit are the canvas-0 forms (probes
                             still use them). ops->canvas/ops->blit take the canvas index. cf_lmgr_reassert(l):
                             show(301) if already shown; counts reasserts / reassert_fails / last rc.
- out/gfx/qnx_backend.[ch] — canvas[] array; blit_ takes the source canvas; finish frees all canvases.
- out/build-doom.sh        — 3-line edit: doom/dg_present.c added to the compile list (+1 in WANT). Not in my owned list,
                             but not forbidden either; required for the link. Parent: please review.
- bench/doom-run.ksh       — DOOM_REASSERT_MS=500 explicit; dead DOOM_RB / doom-rb.txt handling removed (dg_qnx never
                             read DOOM_RB); comment updated. Halt-trigger scan (same regex as cic-capture.sh): clean.

## Tests
- Host unit tests: **93 checks, 0 failed** (was 54). Command changed — dg_present.c must be linked:
  `cc -O2 -Wall -fsigned-char -I out/doom -I $TMPDIR/opencode/doomgeneric/doomgeneric -o $TMPDIR/opencode/doomv5/t_host_check out/doom/t_host_check.c out/doom/dg_scale.c out/doom/dg_ch4.c out/doom/dg_present.c -lpthread`
  Ran 6x, stable. Also clean with -W (apart from none). ThreadSanitizer build: only reports the intended
  sig_atomic_t stop flag and test-side counters read after a sleep; no race on pipeline state. PROVEN (host).
- Pipeline test (fake ops, render ~10 ms, present ~20 ms): wall ≈ 710 ms vs serial sum ≈ 1065 ms, i.e. present-bound,
  as designed. Frames in order, no canvas written while presented (content check), all ops on ONE non-main thread,
  teardown exactly once on: normal stop, 3 present failures, failed setup, stop-flag watchdog (then abandon),
  stop called on the present thread itself. Re-assert never closer than the interval; 0 = off. PROVEN (host only).
- Host engine run: "HOST frame 0 matches the reference upscale", 0% black at frame 60/100; PPM at
  $TMPDIR/opencode/doomv5/frame90.png. PROVEN.
- Cross build: RESULT: OK, doomgeneric_cic 502 848 B (sha256 c3203684…1981). build-gfx.sh RESULT: OK.
  decl-check mismatches: 0. SH4 gcc 3.3.5 -Wall -W -fsyntax-only on all 6 touched C files: no output. PROVEN.
- Imports: gf/lmgr unchanged (23). New libc imports: pthread_{attr_init,attr_destroy,attr_setstacksize,
  attr_setinheritsched,attr_setschedpolicy,attr_setschedparam,create,join,self,equal,getschedparam,sigmask,
  mutex_init,mutex_destroy,mutex_lock,mutex_unlock,cond_init,cond_wait,cond_timedwait,cond_broadcast},
  sigemptyset, sigaddset, times, sysconf, _exit. None on the forbidden list. All 81 non-gf/lmgr imports verified
  present in the UNIT's libc.so.2 (private/dumps/CICDUMP-20261215-1321/files/proc_boot/boot/libc.so.2, dynsym via DT_HASH,
  read-only). PROVEN.
- Scaler: SH4 asm for rows_k2 n==2 is now one loop: load, shll8, or #255, 4 stores, 2 adds, dt/bf (11 insns per
  source pixel, no inner loops). The old version had two nested inner loops per pixel. PROVEN (asm). On-car speedup
  (~3 ms back) INFERRED.

## Design notes
- Thread ownership: present thread does gfx_init, lmgr_open, add_canvas, prefill (both canvases opaque black — they
  must agree outside Doom's rect because a never-filled VFB gets the WHOLE canvas of whichever commit comes first),
  calibration bars (canvas 0), commits, re-assert, snap VFB readback, cf_lmgr_close (show 256 + unregister), gfx_finish.
- Exit paths, all ending in pt_teardown on the present thread before the process exits:
  frame cap / time cap / BACK long press / signal (flag) / Doom I_Error→exit / present failure → dg_quit → dg_finish
  → dg_present_stop (stop_req + join; teardown is the thread's last act). atexit → same.
  Present failure x3 → present thread tears down itself → acquire returns -1 → render quits.
  Stuck render thread: SIGALRM (DOOM_MAX_MS+30 s) / SIGTERM set s_stop only; the present thread notices, waits
  DG_GRACE_MS=5 s, tears down, then _exit(2) (pt_abandon). Old in-handler exit() removed.
  exit() reached on the present thread (not expected): stop sees self, runs teardown there, no self-join.
- Signals: blocked in the present thread (INT TERM ALRM HUP QUIT PIPE USR1 USR2) so handlers run on the render
  thread; handlers only set s_stop.
- Present thread stack 256 KiB explicit (QNX 6.3 default thread stacks are small — INFERRED from memory of QNX docs).
- DOOM_PRESENT_PRIO 0..2 (default 0): optional present-thread priority bump.
- Snap: src written by the render thread before hand-off; canvas+VFB by the present thread right after that
  frame's commit, from the canvas it was presented from.

## Proposed car command (parent, user present)
    bench/cic-capture.sh doom-v5 --push out/doomgeneric_cic --run bench/doom-run.ksh --pull /mnt/hbuser/tmp/doom.out
Class: EPHEMERAL/PERSISTENT (binary + logs in /mnt/hbuser/tmp), same as previous Doom runs. p_guard must already
be on the unit (doom-run.ksh chmods it).
Suggested user actions during the run: play ~30 s; press NAV once (HMI map should be covered again within
~500 ms); tap each hard key once; short BACK (nothing happens); finally hold BACK ~1.5 s → Doom exits, HMI returns.

## What to watch in doom.out
- Two lines `canvas 0 …` and `canvas 1 … flags=…` (second flags=8 surface, +2.4 MB of GF memory). If canvas 1 fails:
  `DOOM canvas failed` + `present thread start failed` and the overlay is released — harmless, but v5 cannot run.
- `DOOM stats … fps= cpu= engine_avg scale_avg wait_avg waits present_avg present_fail reassert reassert_fail`.
- `DOOM hardkey NAV down t=…` lines; `DOOM reassert show(301) rc=…` (first 5 failures only).
- `DOOM exit: BACK long press` followed by `DOOM overlay released (cf_lmgr_close rc=0)` (order: released line comes
  first, printed by the present thread during the join).
- Any rc=4 from lmgr would mean a call left the present thread (should be impossible by construction).

## How the stats show whether the overlap helps (the main unknown)
The SH4 is single-core: the thread only helps for the time the present thread is BLOCKED (DMA in flight waited by
interrupt, lmgrUpdateVfb waiting on the server/vsync), not when it burns CPU.
- Async/blocking (good): present_avg stays ≈ 44 ms, engine+scale stays ≈ 20 ms, wait_avg ≈ present_avg − (engine+scale)
  ≈ 20 ms, fps ≈ 1000/present_avg ≈ 22, cpu well below 100%.
- Busy-wait (no gain): engine_avg/scale_avg inflate (time-sliced against the present thread), fps stays ≈ 14–15
  ≈ 1000/(engine+scale+present_v4), cpu ≈ 100%. present_avg may also grow.
- Server-bound: cpu (our process only) low but fps ≈ 15 and present_avg grows → layermanager/driver is the
  limit; DOOM_PRESENT_PRIO=1 is the next experiment (QNX round-robin timeslice 4 ms can delay the present
  thread's wake-ups when same priority as the render thread — INFERRED).

## Risks not eliminable offline
1. DMA/blit asynchrony on the unit — UNTESTED; see above.
2. Cache coherency with two canvases: CPU writes, hand-off via mutex, then the driver DMAs. Same order as the
   proven single-canvas case, but now the writing thread differs from the blitting thread. On SH4 a cache flush
   by the driver is by virtual address in the same address space, so it should not matter — INFERRED. DOOM_SNAP
   would reveal it (canvas vs vfb raw mismatch / stripes of stale pixels).
3. gf_* thread affinity: all GF calls are on the present thread; gf_dev_attach also moved there. Whether libgf
   cares which thread attached — UNTESTED, but now consistent (single thread for everything).
4. Re-asserting show(301) every 500 ms makes the overlay more aggressive than before. If the car shows a
   safety-relevant HMI screen (e.g. rear-view camera, warnings) via displayable switching, Doom would cover it
   within 500 ms. Run only parked; DOOM_REASSERT_MS=0 disables it. UNTESTED.
5. Present thread blocked forever inside an lmgr call: nothing in-process can recover; p_guard + doom-run.ksh
   SIGTERM/SIGKILL remain the backstop (same as before).
6. Watchdog path (_exit from the present thread after 5 s grace) only tested on host with fake ops.
7. Stats are read without the lock in the 100-frame line (racy but harmless counters).
