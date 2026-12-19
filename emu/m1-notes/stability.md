# M1 stability: nondeterministic guest resets and the early-banner hang

Labels: proven = reproduced/observed this session (logs in `$TMPDIR/opencode/stab/`); inferred; untested. Fix: `emu/patches/0009-sh4-ocbp-tlb-and-sh7785-scif-tx-race.patch`. Loop driver: `emu/run/m1-loop.py` (N runs, `-j` parallel, per-run table; `--boot-only`, `-d` QEMU debug flags, `--dfilter`).
No car access was made; private/dumps/ untouched.

## Symptom A: reset during `pidin` (`word read to SH7750_PTEH_A7 ... PTEL_A7`, then banner again)
Pre-fix rate (proven, `-d int` runs): 6 resets / 32 runs (2/6, 2/8, 2/12, 0/6 with heavy logging).

### Root cause (proven by instruction trace, `-d in_asm,exec` + a temporary register dump in the A7 read path)
1. The 16-bit reads at area-7 offset 0x1f000000/0x1f000004 are not wild pointers: they are `mov.w @r1,r0` at P1 0x88009162 and `mov.w @(4,r1),r0` at 0x8800916a, with **r1 = 0xff000000** (PTEH). Both are in procnto's general-exception entry (VBR 0x88009000, +0x100 path). The sh7750 model has no 16-bit PTEH, so it logs and returns 0.
2. That code (traced disassembly, proven) is the emulation path for privileged instructions executed in user mode (devc-sersci's `stc/ldc sr`): it saves SPC/SSR in a global area, then `stc spc,r1; ocbp @r1; add #4,r1; ocbp @r1; pref ...`, reloads r1 = user pc and does `mov.w @r1,r0` to fetch the faulting opcode and compare it.
3. `ocbp @spc` is there to pull the user instruction page into the UTLB (inferred purpose; on SH-4 ocbp translates the operand and can take a data TLB miss, the kernel retries it after the refill). QEMU translated `ocbp`/`ocbwb`/`pref` as pure no-ops (`translate.c` "do nothing in case of a cache miss"), so no miss, no refill. The page can be absent from the UTLB although the ITLB still holds it (random UTLB replacement), which is why this is rare (~15%).
4. The `mov.w @r1,r0` then took the TLB miss itself. The miss handler (VBR+0x400 = 0x88009400, proven) uses banked r0, r1, r2, r6 as scratch, leaving r1 = 0xff000000. `rte` re-executes `mov.w @r1,r0` with that r1 -> PTEH/PTEL reads (0), bogus opcode compare, the handler continues with garbage and a write TLB miss with SR.BL=1 (`exception 0x060 with SR.BL=1 ... -> reset`).
   Real silicon never reaches step 4 because the ocbp had already loaded the entry (inferred).

### Fix (proven by the stress results below)
`ocbp`/`ocbwb` now call `helper_ocbp()` = `probe_read(env, addr, 1, mmu_idx, GETPC())`: full MMU translation with exception, no data access (no MMIO side effects, no cache state). `pref`, `ocbi` (existing helper) unchanged. Operand treated as a *read* access: inferred from the SH-4 instruction description (ocbp/ocbwb: data TLB miss, read protection violation); the exact exception list for ocbwb/ocbi on SH-4A was not re-checked against the manual (untested).
Post-fix trace (proven, 20 runs with `-d int`): 5 data TLB misses at pc 0x88009138 (the first `ocbp @r1`), 0 at 0x88009162, 0 resets.

## Symptom B: output stops mid-banner ("Starting next progr", nothing more)
Guest-side, not a host pipe/console artefact (proven): the guest is stuck in the startup's polled SCIF putc loop.
Mechanism (proven by instrumenting the old code): sh_serial (SH7785 mode) sets TDFE/TEND from a 20 us QEMU_CLOCK_VIRTUAL timer started by the SCFTDR write. The putc loop is `poll TDFE; write SCFTDR; write SCFSR (clear TDFE)`. If the vCPU thread is descheduled for >20 us (host load) between the SCFTDR write and the clear, the timer sets TDFE first and the clear then erases it; nothing ever sets it again -> infinite poll. On silicon a byte (10 bits at 115200 baud) needs ~87 us to shift out, so the clear always wins. The same race stalls ISR-driven TX (devc-sersci clears TDFE in its ISR).
Evidence (proven): temporary log "guest clears TX flag that the drain timer set after the last SCFSR read" printed exactly at the stall point in every hung run (`Starting nSTABDBG`, `Starting next programSTABDBG`, `...at v8804STABDBG`); boot-only, 10 parallel QEMUs: 12/30 hung before the fix, 0/30 after. At light load the rate is ~1/20 (fix1 run 11, ocbp fix only).
Side effect seen in a non-hung old run (proven): the same race dropped output ("CIC-E" ... "CIC-EMU: /dev/ser1 up" lost the middle) because devc-sersci's TX ISR clear was lost.
Fix: `tx_unseen` flag; a TDFE/TEND clear arriving while the timer has set them since the guest's last SCFSR read is treated as ordered before the drain (flags kept, once; any SCFSR read or SCFTDR write resets it). One extra TXI can result in ISR mode (ISR finds nothing to send), no storm (the second clear is honoured).

## Results with the fixed binary (all proven)
| test | runs | resets | hangs | clean |
|---|---|---|---|---|
| m1-loop.py -j1 (idle host except parent's sftp), full console scenario | 10 | 0 | 0 | 10/10 |
| m1-loop.py -j6 (6 QEMUs in parallel), full scenario | 24 | 0 | 0 | 24/24 |
| --boot-only -j10 | 30 | 0 | 0 | 30/30 |
| ocbp-only fix, -j5 with `-d int` (before the serial fix) | 20 | 0 | 1 (banner) | 19/20 |

Sequential 10-run table (`m1-loop.py 10 -j 1`; columns: startup banners printed (1 = no reset), banner completed, ksh up, `uname -a`, `pidin info` (FreeMem + Processor1), `pidin` (procnto+devc-sersci listed)):
runs 1-10: banners=1, banner_done=1, ksh=True, uname=OK, pidin_info=OK, pidin=OK, resets=0, PTEH_A7 messages=0 for every run.
Pre-fix baseline for comparison: resets 6/32 (parallel runs, int logging); banner hang 12/30 (boot-only, 10 parallel).

## Remaining issues / not done
- ocbi: still only restores movcal data, no translation check (untested whether anything relies on it). pref/prefi/icbi stay no-ops (SH-4 pref never raises on a TLB miss: inferred).
- TARGET_PAGE_BITS is 12 while the SH UTLB has 1 KiB pages (`tlb_set_page` maps a whole 4K page from one 1K entry). Not hit by QNX (4K/64K pages), not changed (inferred).
- `increment_urc()` counts every UTLB lookup; the manual's exact URC increment rule was not re-verified (untested), current behaviour is stable.
- Hosts under heavy load slow the guest but no longer break it. The scenario script's fixed 12 s per command can be too short only for 8+ parallel QEMUs (those runs looked like failures in the table but were just late; `--boot-only` -j10 was fine).
- The temporary instrumentation (sh7750.c register dump, sh_serial STABDBG) was reverted; the tree equals patches 0001-0009.
