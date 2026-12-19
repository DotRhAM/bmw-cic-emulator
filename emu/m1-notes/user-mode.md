# M1 user mode: cpupage SIGSEGV and the first user processes

Labels: proven = reproduced in a run this session; inferred; untested. Scratch: `$TMPDIR/opencode/m1-user/`.

## Symptom
`Process N (devc-sersci|ksh) terminated SIGSEGV code=1 fltno=11 ip=70354e46 mapaddr=00053e46 ref=7bff0000`.

## What libc+0x53e46 does (proven, disassembly of firmware/local/f13-us/carfs/ifs/libc.so.2)
Libc init code: `r1 = *GOT[x]` (the `_cpupage_ptr` variable), `r1 = *r1`, then at 0x53e46 `mov.l @r1,r1` = first read through the cpupage pointer
(0x7bff0000 = user mapping of the cpupage). So the very first cpupage access of every process.

## Why it faulted (proven)
procnto does NOT put the cpupage in the per-process page tables: it **wires** it in the UTLB. Kernel function at 0x8803dd9x (car procnto text):
`MMUCR = 1; MMUCR = 0xfc01 (URC=63); PTEH = (syspage_phys & 0x3000) | 0x7bff4000; PTEL = phys | 0x15a (V, 4K, PR=2, C, SH); ldtlb;`
`MMUCR = 0xf801 (URC=62); same for the cpupage at 0x7bff0000 (+colour); ldtlb; MMUCR = 0xf80201 (URB=62, URC=0)`.
i.e. UTLB entries 62 and 63 are wired (URB=62), shared (SH=1, any ASID). Syspage 0x7bff6000 and cpupage 0x7bff0000 are served only from those two entries.
Post-mortem `info tlb` (monitor): entry 63 = syspage (vpn 0x7bff6000), entry 62 = an ordinary user page (asid 2) -> the cpupage entry had been overwritten.
Cause: QEMU `increment_urc()` (target/sh4/helper.c) wrapped URC with `urc > urb`, so URC could take the value URB (=62), and the next ordinary
refill `ldtlb` replaced wired entry 62. Real hardware resets URC before it reaches URB (entries URB..63 are never replaced by LDTLB).
So: not a startup/syspage problem (cpuinfo flags 0xc0000001 vs 0xc0000000 irrelevant here), a QEMU MMU bug.

## Fix 1 (proven): patch 0008, `increment_urc()`: `urc >= urb` -> 0
Result: no SIGSEGV; devc-sersci and ksh run.

## Second bug found immediately after (proven): SCIF TXI storm
After fix 1 devc-sersci ran but `/dev/ser1` never came up: 1.1 M INTEVT 0x7e0 (SCIF1 TXI) in 14 s. The model asserted TXI = SCSCR.TIE, but the car's ISR
(devc-sersci 0x08042840) acknowledges by clearing SCFSR.TDFE, which never deasserted the line. Fix 2 (same patch, SH7785 SCIF only): TXI = TIE & TDFE,
TDFE re-armed 20 us after an SCFTDR write via a timer (was: on next SCFSR read). Illegal-instruction exceptions seen on the way are devc-sersci's privileged
`stc/ldc sr` (it does InterruptDisable-style SR access); procnto emulates them (334 in a session), harmless (inferred from "boots fine").

## Result (proven): emu/run/m1-console.log
Prompt `# ` on SCIF1; `uname -a` -> `QNX l6target 6.3.2 2009/10/30-15:33:18EDT HB_SH7785 shle`; `pidin info` -> `CPU:SH Release:6.3.2 FreeMem:125Mb/128Mb ... Processor1: ... SH7785 (SH4A) 594MHz FPU`;
`pidin -F "%a %b %N %J"` lists pid/tid/name/state of procnto (7 threads), devc-sersci, ksh, pidin. Driver: `emu/run/m1-console.py` (types 50 ms/char).

## Remaining issues
1. Bulk (unpaced) input piped into `-serial stdio` loses characters (a burst "uname -a\r/usr/bin/pidin info\r" produced only part of the 2nd line). Cause not investigated (inferred: RX FIFO/RDF handling in sh_serial vs devc-sersci, or QEMU stdio can_receive; the model's FIFO is 16 and RDF/DR ack paths are simplistic). Pace input (see m1-console.py).
2. `pidin -F "%a %b %N %J"` format letters seem not honoured the way assumed (output shows the default columns); not a platform issue.
3. Idle thread busy-spins (host CPU 100%) - unchanged from kernel-boot.md.
4. Cache colour: wired cpupage vaddr is `0x7bff0000 | (phys & 0x3000)`; ours (phys 0x0800b000) would imply 0x7bff3000 yet libc's 0x7bff0000 works, so the kernel's colour source is not what it looks like (untested why; car cpupage is at 0x8800c000, ours 0x8800b000).
