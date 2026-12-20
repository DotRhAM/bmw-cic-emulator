# QEMU SH-4 translation overhead: softmmu TLB (patch 0027, 2026-12-18)

Labels: **proven** = observed in a run named here (artefacts in `$TMPDIR/opencode/perf/`, scratch), **inferred**, **untested**.
Emulator only; the car was not touched. Patch: `emu/patches/0027-sh4-softmmu-tlb-itlb-thrash-asid-slots.patch`
(`target/sh4/{cpu.c,cpu.h,helper.c,translate.c}`, `hw/sh4/sh7750.c`). Test: `emu/qemu-build/tests/sh4-tlb/`.

## 1. Measurement before the change (proven)
Workload: `m5-run.py --ifs ../ifs/out/m4v-m5.ifs --guest 'ksh /etc/m4v.sh' --settle 25 --back-cmd 'key 2'`. Counters: temporary
per-second instrumentation in `target/sh4/helper.c` / `hw/sh4/sh7750.c` (removed again; the instrumented copies are in
`$TMPDIR/opencode/perf/instrumented/`). Host profile: macOS `sample <pid> 5` started at INJ-PRESS / INJ-BACK, exclusive and
inclusive time of the "ALL CPUs/TCG" thread (`$TMPDIR/opencode/perf/{leaf,incl}.py`).

Per second, Radio-open window (press, 6 s) / BACK window:

| counter | press | back |
|---|---|---|
| PTEH.ASID changes (each was a full softmmu flush + jump-cache flush) | 198 | 163 |
| softmmu fills (`superh_cpu_tlb_fill`) | 695 550 | 729 711 |
| ... of which instruction fetch | 652 525 | 701 123 |
| softmmu page flushes (`tlb_flush_page`) | 660 613 | 706 898 |
| guest TLB-miss exceptions (= LDTLB) | 23 973 | 16 113 |

Host profile of the vCPU thread, press window: `superh_cpu_tlb_fill` 55 % inclusive, of which `tlb_flush_page_by_mmuidx_async_0`
44 %; `get_physical_address` (linear 64-entry UTLB search) 9 %; BQL wait in MMIO reads 19 % (the runner's PNG screendumps hold the
BQL); guest code (JIT) 6 %; vCPU halted (guest idle) 6.5 %.

Ranking of the costs:
1. **ITLB replacement thrash** (by far): every ITLB fill (4 entries) evicted an entry and `copy_utlb_entry_itlb()` flushed the
   evicted page from the softmmu TLB, although the translation was still in the UTLB. Any process running code in > 4 pages
   refilled and flushed a softmmu page on almost every TB lookup. Made worse by a **prot ping-pong**: an ITLB hit installed a
   code page execute-only, the next PC-relative literal load replaced the entry read-only (same page, `tlb_set_page` overwrites),
   the next TB lookup refilled it execute-only.
2. Guest TLB misses (64-entry UTLB, guest-inherent): ~20-70 k/s exceptions + LDTLB + a page flush each.
3. BQL contention from the runner's screendumps (harness, not the emulator).
4. ASID switch full flush: 100-1000 switches/s (the parent's suspect). Real, but small next to 1: a few hundred flushes/s
   against ~700 k page flushes/s.

## 2. Changes (patch 0027)
- `copy_utlb_entry_itlb`: an evicted ITLB entry's pages are flushed only if no identical UTLB entry exists (silicon: ITLB miss,
  UTLB hit, same translation, no exception).
- Fills grant the union of what silicon allows without an exception: an ITLB-hit fetch also gets the UTLB entry's R/W if the UTLB
  maps the address to the same physical page; a UTLB data hit also gets X if the ITLB has no entry for it or one with the same
  translation (lookups are side-effect free: no URC / ITLB LRU change).
- `cpu_sh4_flush_tlb_entry()`: every TLB-entry change flushes the entry's whole range (64K/1M entries cover many 4K softmmu pages;
  the old code flushed only the first). Associative UTLB address-array writes now also flush on D 1->0 (cached PAGE_WRITE) and on
  any change of a valid ITLB match. MMUCR writes that change AT or SV flush everything (they changed nothing before).
- **ASID-tagged softmmu**: 8 slots, each a pair of mmu indexes (2s privileged, 2s+1 user); the slot is in the TB flags (bits
  24:22) and fixes the TB's memidx. A PTEH.ASID write switches slot (LRU; only a slot handed to a new ASID is flushed). TCG runs
  any MMIO store as the last instruction of its TB (`cpu_io_recompile`), and `cpu_exit` makes the next TB, chained or not, be
  looked up with the new flags, so the new ASID applies from the next instruction (SH7785 HM, PTEH, IRMCR.R2=0 rule). Proven with a
  TCG plugin over an m5 run: 46 221 PTEH stores (46 218 at procnto 0x8803cf40), 0 memory accesses after a PTEH store in the same TB,
  and that store runs as a 1-instruction TB. A fill through a non-current slot restarts the instruction (never observed: 0).
  0027 also changes the RTE delay-slot rule of 0021 from "mmu_idx 0" to "even mmu_idx".

## 3. Correctness (proven)
`emu/qemu-build/tests/sh4-tlb/` (bare metal, MD=1, MMU on, SV=0; `build.sh` = Docker binutils, `run.sh` compares with
`expected.txt`): ASID isolation and switching back, write through one ASID, associative invalidate of a non-current ASID's entry,
LDTLB replacement while another ASID is current, D-bit clear -> initial page write (0x080), 64K page invalidated by an address-array
write (upper 4K), SH-bit page across ASIDs and its invalidation, per-ASID instruction fetch, 6 code pages through the 4-entry ITLB +
invalidation (ITLB miss, TEA), 12 ASIDs through 8 slots twice (0 mismatches), MMUCR.TI. New binary = `expected.txt`. The pre-0027
binary (`pre-0027.txt`) differs in exactly two places, both pre-existing bugs: T5 (a write after D was cleared succeeded, no 0x080)
and T6 (the upper 4K of an invalidated 64K page stayed mapped).

## 4. Numbers (proven; other QEMUs of the user / AA agent were running at the same time, so +-0.5 s noise)
| measure | before | after |
|---|---|---|
| m5 t_menu (menu drawn after launch) | 21.4 / 21.4 s | 12.2 / 15.3 s (scratch builds 12.2 / 12.2) |
| m5 t_rot | 1.02 / 1.05 s | 1.03 / 1.04 s |
| m5 t_press (Radio open) | 5.74 / 5.0 s | 2.88 / 3.15 s |
| m5 t_back | 5.35 / 3.06 s | 2.80 / 2.81 s |
| softmmu fills/s, press window | 695 550 | 159 801 |
| softmmu page flushes/s, press window | 660 613 | 68 503 (= guest LDTLB replacements) |
| ASID-switch softmmu flushes/s | 198-769 | 0 (8 slots were never exhausted) |
| vCPU thread halted (guest idle), press / back window | 6.5 % / 14 % | 44 % / 60 % |
| host CPU of QEMU, HMI idle at the menu (m5 --interactive, 30 s, `ps` cputime) | 6.8 % | 6.0 % |

The ITLB fix alone (scratch build m5b) gave t_menu 12.2, t_press 3.54, t_back 2.85; adding ASID slots (m5c) measured
12.2 / 4.01 / 2.90: **the ASID slots' effect is within the noise of these runs** (inferred: they remove a few % of busy time).
Remaining vCPU time in the press window after the change: guest code 15 %, BQL wait (screendumps) 13 %, TB lookup
(`helper_lookup_tb_ptr`) 6 %, `superh_cpu_tlb_fill` 4 %, MMIO; the vCPU is halted 44-60 % of these windows, i.e. the rest of
t_press / t_back is mostly the guest waiting (HMI timers, fake MTP replies; inferred), not translation.

## 4a. Acceptance on the installed `emu/qemu-build` binary (proven, `$TMPDIR/opencode/perf/acc/`)
- sh4-tlb test = expected; M1 `m1-loop.py 2`: 2/2 clean; M2 `m2-console.py` + `m2-compare.py` (host `p_ch4` built from
  `out/gfx/p_ch4_main.c`): RESULT PASS x2; m4v menu md5 `a83f4fcc...` at 30/45/60 s; m5 4/4 x2, menu/rot/press/back frames
  byte-identical to the pre-change run; memtest 200 MiB PASS; m3c blit 14/14 x2, layers 14 pts x2, lm car PASS; doom-run A ok.
- cic-play `--test accept`: **7/8 x2, and 7/8 with the pre-0027 binary too**: "BACK returns to the menu frame" differs by 819 px
  (x 1098-1176, y 15-38: the title "...nt details" is drawn elided "...nt d..." after BACK). All eight cic-play frames are
  byte-identical between the pre-0027 and the 0027 binary, so this comes from the current `emu/ifs/out/cic.ifs` (rebuilt 21:07 with
  the US English coding), not from 0027 (inferred from the identical frames; the accept check needs updating for that image).

## 5. Not done / next candidates (untested)
- Guest TLB misses (~60 k/s in the windows): inherent to the 64-entry UTLB; each costs an exception, `cpu_restore_state`
  (`g_tree_find_node` ~2.5 %) and a page flush.
- MMIO in the middle of a TB is re-executed as a 1-insn TB (`cpu_io_recompile`), generic QEMU cost for MMIO-heavy guest code.
- `-accel tcg,tb-size=`: not needed, no TB flushes (`info jit`: TB flush count 0, 141 MB of 1 GiB code buffer used).
