# M0 - SH-4/SH-4A instruction census (static, read-only)

Scratch dir: `$TMPDIR/opencode/m0-insn/` (= /var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/m0-insn/)
Evidence labels: **proven** = reproduced from tool output here; **inferred** = follows from evidence; **untested** = believed, not verified.

## Method (proven)
- Only read-only access to private/dumps/ and analysis/. Executable PT_LOAD segment of each ELF was sliced on the Mac (`prep.py`) into `slices/<name>.bin` (+ `.meta` VA, `.ranges` = merged dynsym FUNC ranges).
- Disassembler: GNU objdump 2.40 (Debian `binutils-sh4-linux-gnu`) in the pre-existing `sh4n` container (debian:bookworm, x86_64), `-D -b binary -m sh4a -EL --adjust-vma=<VA>`. I copied slices into the container's /tmp/m0 only (no repo writes, no mounts of the repo, no car access).
- The project's QNX objdump (2.12.1qnx-nto) is too old for SH-4A (movli/movco/movua/synco/fsrra/fsca render as `.word`); not used for counts. Verified 2.40 decodes movli.l, movco.l, synco, icbi, fsca, fipr, fschg with a hand-built test vector.
- Scripts: `an.pl` (histogram + flagged), `pair.pl` (LL/SC pairing), `sig.pl` (syscall-stub signature), `ctx.pl`, `symlook.py` (dynsym name lookup). Histograms: `histograms/<name>.txt` (all mnemonics: full, in-dynsym-FUNC), `histograms/<name>.flags.txt` (flagged insns, ldc/stc by control register, trapa immediates with examples), `histograms/<name>.tsv`.
- Linear sweep of a 16-bit fixed-width ISA: no desync, but literal pools / tables / strings / OTF data are decoded as bogus instructions. Three filters are reported: **full** (whole exec segment), **sym** (inside a dynsym FUNC range with size; none exist for procnto-instr), **clean** (+-3 neighbouring insns contain no `.word`/`fmac`, which is a crude "looks like code" test). A **noise floor** (slots x encodings / 65536) is given: counts near it are indistinguishable from random data.

Binaries (exec-segment slots): procnto-instr 190,587; libc.so.2 (the proc_boot one) 201,418; HmiMain.elf 8,989,730 (only 859,782 slots lie in dynsym FUNC ranges; the rest is unsymbolised and interleaved with data); libgf 48k; libCoreFramework 54k; libAppFramework 31k; libBMWOTFapi.so.2 11k; srvlayermanager_client 8k; libhmibidi 24k; libecpp-ne.so.4 51k; libsocket 64k; libm 60k; devg-carmine 84k.

## Table: SH-4A-specific / privileged instructions  (cells = full / sym / clean; nf = noise floor)
See `table_sh4a.md` (full table, all 13 binaries). Condensed conclusions follow.

## Findings

### SH-4A instructions that are genuinely used (code-shaped evidence)
1. **movua.l (unaligned load) + movca.l + pref + ocbp/ocbwb**: procnto-instr 0x88076a36-0x88076a60 (movua.l @r5 / @r5+,r0 x5 in a row with `pref`, i.e. a memcpy-style loop) and libc.so.2 0x4de36-0x4de60 (identical shape, in a dynsym function: sym&clean=10 movua.l, 3 movca.l, 2 pref). **inferred** real; this is the only strictly SH-4A-only instruction found with strong code-shaped evidence. (SH-4 has no movua.l; it appears in no other userland lib with clean evidence; libCoreFramework has 2 full/0 clean = noise.)
2. **Cache/MMU ops (SH-4 and SH-4A common)**: kernel has clean `ocbp` x4, `ocbwb` x5 (e.g. 0x88042920, 0x88059a70), `ldtlb` x5 clean (e.g. 0x8803dde8, preceded by PTEH/PTEL register stores - real TLB refill code), `rte` x7 clean (exception return, 0x88048c9a), plus bank/SPC/SSR/SGR loads and stores around the exception entry/exit at 0x88048b..0x8804926a. **inferred** real.
3. **ldc/stc on SR/VBR/SSR/SPC/SGR/DBR/Rn_BANK**: kernel exception path (above). In **libc.so.2** `InterruptDisable` (0x363e0: `stc sr,r0; or #240,r0; ldc r0,sr`) and `InterruptEnable` (0x3640x) are in the userland libc and execute `ldc r0,sr` - **proven present** (name via dynsym). Whether the QNX process runs with SR.MD=1 or traps to emulation for those is **untested**; QEMU's SH target treats `ldc rN,sr` as privileged, so user-mode semantics must be checked.
4. **trapa**: see below.

### Things that look used but are noise (proven by pairing / context)
- **movli.l / movco.l (LL/SC)**: totals are at or below the noise floor in every binary, and `pair.pl` found **zero** movli..movco..bf retry loops anywhere (HmiMain's 37 same-register pairs have no `bf`; kernel's lone movli is inside data, movco inside a string "bootimage"). **inferred: QNX 6.3.2 for this target does not use LL/SC.** It appears to implement atomics with `trapa #255` followed by a retry branch (libc 0x1c12a: `trapa #255; bf <back>`, 8 clean sites) and/or InterruptDisable. (The trapa #255 semantics are **untested**; likely a kernel-assisted cmpxchg.)
- **synco, prefi, icbi, ocbi, fsrra, fsca, fipr, ftrv, fpchg, frchg, fschg, sleep**: in HmiMain and every library they sit at or above the noise floor only because the executables contain huge data regions; the in-symbol examples that I inspected are data (e.g. HmiMain `fipr fv12,fv12` repeated at 0x0831552a..). Kernel `sleep` (0x8807d308) and `prefi` (0x880349fa) are inside jump/data tables. fschg count is 0 everywhere. **inferred: no genuine use**, but `libm`'s `fsqrt` x51 (all in sym ranges) and `fcnvds/fcnvsd` (libm 7/24, devg-carmine) are real double-precision FP (SH-4, not 4A). Residual doubt remains for libhmibidi `fsrra` (10 full/6 clean, noise floor 6, 0 in sym) and libgf/devg-carmine `icbi` (102/5 clean, devg-carmine is a GPU driver; 84 `ocbp` clean 41 - may be genuine cache maintenance loops; **untested**).
- `.word` (unknown mnemonic): top values are 0x0000, 0xffff, 0xfffd, small constants = data. I found no evidence of undefined or non-SH-4A opcodes in code (**inferred**).

### trapa (QNX kernel-call ABI) (inferred from libc stub signature)
- libc.so.2 contains syscall stubs of the form `mov.l r14,@-r15; mov r15,r14; trapa #N; bra ...; rts` (see 0x34280..). `sig.pl` counts **143 stubs**; immediates observed: 0,1,2,7,8,10-17,19-32,35-37,39-43,46,47,49-52,55-60,65-68,70-75,78-97,100 (mostly each twice, likely a cancellable variant pair). So **N is the kernel-call number, range 0..~100**, consumed in procnto via the SH TRA register / exception 0x160.
- Also `trapa #253/#254/#255` in libc (#255 x8 clean, retry pattern above; #253, #254 x1 each).
- procnto-instr itself has **62** same-signature stubs with the same immediates (the proc manager is linked against libc); other trapa hits in the kernel at high immediates (#96, #108, #156, #160, #192) are not in stub form and are probably noise.
- **None of HmiMain or the other 11 userland libs contain a single stub-signature trapa** - they all go through libc. HmiMain's ~2,456 "trapa" hits are even-valued, uniformly distributed 0..254 = data (proven by distribution; 0 of them has the stub signature).

### Per-binary one-liners
- procnto-instr: SH-4 + movua.l/movca.l/pref block, ldtlb, ocb*, full exception-bank ldc/stc. No fipr/fsrra/fsca/ftrv/synco/icbi/fpchg.
- libc.so.2: same block (movua.l memcpy), InterruptDisable/Enable (ldc sr), 143 trapa stubs, no real LL/SC.
- HmiMain + userland libs: only SH-4 integer/FPU ops with real evidence; everything SH-4A-ish is data-noise.
- libm: fsqrt, fcnvds/fcnvsd (double precision, FPSCR.PR/SZ use - fschg/fpchg count 0, so double handled via PR=1 conversions or SZ left constant; **untested**).

## Risks for QEMU `sh7785` (all **untested** - no emulation was run)
1. `movua.l` must be implemented by QEMU's SH-4A decode (kernel memcpy, libc memcpy). Needs a 5-line test binary.
2. `ldc rN,sr` from userland (InterruptDisable/Enable) requires SR.MD=1 for processes, otherwise QEMU raises an illegal-instruction exception.
3. `trapa #255` retry-loop atomics and the exact kernel-call dispatch (TRA register, VBR+0x100/0x160 vector) depend on the real procnto, which is fine if procnto is run, but any hand-written shim must match.
4. TLB: `ldtlb` + PTEH/PTEL/PTEA/MMUCR and SH-4A extended MMU registers used by procnto-instr (real SH7785 specifics: 32-bit address extended mode? not checked) - emulation fidelity of the MMU is the largest unknown.
5. Cache ops (ocbp/ocbwb/ocbi/pref/icbi/prefi) are architectural no-ops in QEMU - harmless unless the code relies on DMA coherency (GPU/DSP, not emulated).
6. FP: libm/devg use double conversions; QEMU SH FPU is generally OK.
7. The census is of *instructions*, not of peripheral/SoC registers (SCIF, PCIe, INTC, TMU, `/dev/sysregs`); those are the real emulation obstacles.

## Caveats
- HmiMain has no section headers and is OTF-instrumented; only 9.6% of its slots lie in symbol ranges, and even those include literal pools. Counts for rare opcodes there are not reliable. Recursive-descent from entry (0x081f3a40) was **not** done; would give a sharper answer.
- dynsym FUNC ranges only cover exported functions; internal static libc functions (e.g. most kernel-like routines) are unsymbolised, so "sym=0" does not mean "not code".
- "clean" is a heuristic, not proof.
- libc.so.2 analysed is the proc_boot copy (421,888 B, 0x63588 text); the userland libc in private/dumps/lib-20261215 was not separately analysed.
