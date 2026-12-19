# Intermittent SIGSEGV of layermanager (lm car-cfg mode) - root cause and fix

Labels: proven / inferred / untested. No car access; private/dumps/ untouched.

## Symptom
`m3c-run.py --mode lm --cfg car`: `Process N (layermanager) terminated SIGSEGV code=2 fltno=6 ip=88048e9a mapaddr=00000000. ref=88048e9c`, clients then get rc=3. Seen once in 7 parent runs.

## Evidence
- proven: car procnto-instr at 0x88048e00-0x88048e9c (`emu/tools/kdis.sh`) is the kernel-exit path: it restores r0-r15, `ldc.l ssr/spc`, `mov.l @r11,r11`, then `rte` at 0x88048e9a with `nop` delay slot at 0x88048e9c. So `ip` = the rte, `ref` = its delay slot: the fault is an instruction fetch of the delay slot, not a message copy. QNX fltno 6 = FLTBOUNDS, code 2 = access error (the SH4 instruction address error: privileged address fetched in user mode).
- proven: QEMU `sh4_cpu_mmu_index(ifetch)` returns the privileged index for an RTE delay slot (upstream design), but `superh_cpu_tlb_fill()` -> `get_physical_address()` tests `env->sr` MD, which the translated `rte` has already set to 0 (SSR). A fill for the slot (softmmu TLB idx 0 miss, e.g. after any `tlb_flush`) therefore returns MMU_IADDR_ERROR for the P1 address. When the page is already in the TLB / the TB is cached, nothing is filled and the bug is invisible, hence ~1/7-1/50 runs.
- proven reproduction: temporary instrumentation (`tlb_flush` every 200th hard-interrupt check, env var; fix gated by env var; both removed afterwards): with the fix disabled 4/4 lm runs failed with the same signature (`SIGSEGV code=2 fltno=6 ip=<rte> ref=<rte+2>`, here the rte at 0x88009436 in the exception return path hit in io-display, layermanager (pid 28679, same pid as the original report) and ksh) and each qemu log has `Unauthorized access`; with the fix enabled 4/4 passed, 0 `Unauthorized access`.

## Fix
`emu/patches/0021-sh4-rte-delay-slot-fetch-privileged-tlb-fill.patch`: in `superh_cpu_tlb_fill()` run `get_physical_address()` with SR.MD set temporarily when mmu_idx == 0 (privileged index). No check weakened: user accesses (idx 1) are untouched.

## Rates
- before: 0/56 failed in plain lm stress here (16 + 40 runs, -j4/-j8; `emu/run/lm-stress.py`), parent saw 1/7. Natural rate is low and load/timing dependent.
- before, with forced TLB flushes: 4/4 failed. After the fix with the same forced flushes: 0/4.
- after: lm car cfg 32/32 (-j4) plus the flush-forced runs; see regression list in the report.
