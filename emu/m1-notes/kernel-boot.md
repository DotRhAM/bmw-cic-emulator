# M1: why procnto-instr shut down after the first timer tick, and the fix

Labels: **proven** = reproduced in this session (QEMU run / disassembly / memory dump); **inferred**; **untested**.
Scratch: `$TMPDIR/opencode/m1-kernel/` (text.dis = full disassembly of the car's procnto text @0x88020000, run.sh, mon.py, gdbw.py).

## Result
With two changes to `emulator/guest/startup/main.c` (intrinfo), the car's pristine `procnto-instr` boots to the end of the boot script
and keeps ticking (proven: `emu/run/scif.log`):

    Starting next program at v88045ae0
    CIC-EMU: procnto is up, running the boot scriptCIC-EMU: end of script

`-d int` over 10 s: 7103 TMU0 interrupts (INTEVT 0x400) with logging overhead (~700/s), 15 fpu_disable (0x800, handled), no
"-> reset" line. Before: 1 interrupt, then reset. Idle IPRA reads 0xa000 (TMU0 unmasked) after the run.

## Method
1. `-d exec,cpu,nochain,int` trace (q.log, ~170 MB) of the failing run; looked at the TBs between the `exception 0x400 [interrupt]` line and the reset.
2. Whole-text disassembly (`objdump -D -b binary -m sh4a --adjust-vma=0x88020000`) to name functions.
3. QEMU gdbstub (`-S -gdb tcp::12345`, `Z2` write watchpoint, tiny RSP client `gdbw.py`) on VBR+0x600 to find who writes the interrupt vector.
4. Runtime memory dump (monitor `x/384wx 0x8ffe7ae0`) of the kernel-generated interrupt entry, disassembled.
5. Compared with the car's startup `intrinfo[]` (data @0x88019d68 of startup-sh7785, read from private/dumps/fs0p2.img offset 0x100+0x9c68).

## Call chain (proven, addresses = car procnto-instr)
Correction to the earlier hypothesis: the stack words 0x88053190/0x8805b8a2/0x88049a4e/0x8807153a were not "interrupt entry -> shutdown"
(0x8807153a is a stale return address inside ker_interrupt_attach). Actual path:

    TMU0 interrupt, INTEVT 0x400  ->  QEMU jumps to VBR+0x600 = 0x88009600
    0x88009600: default stub "mov.l @(4,pc),r0; jmp @r0" -> 0x88049a3c   <- the GENERAL-EXCEPTION fatal path, not an interrupt entry
    0x88049a3c: r4 = (*(u32*)0xFF000024 /*EXPEVT*/ << 16) | 0x01000000 ; jsr 0x8805b880
    0x8805b880: (r4 & 0x02000000 ? load 0x880807f8 : 0) ; jsr 0x88053120   (fatal-hook wrapper)
    0x88053120: if (*(*0x88080798 + 20) == 0 /*no kdebug hook*/ ) { if (r0 & 0x11000000) shutdown(r0, ctx) }   [0x88053180..0x8805318c]
    0x88058dc0: shutdown -> kprintf("\nShutdown[%d,%d] S/C/F=...") ; kprintf's FP-arg save with SR.FD=1/BL=1 -> 0x800 with BL=1 -> QEMU reset
So "S/C/F" is simply the kernel's fatal-exception report: the CPU took an exception vector whose handler was the default
"unhandled" stub. The `Shutdown` text never reaches the serial port because kprintf itself faults first (secondary, still present; only matters on a real fatal).

## Root cause 1: cpu_intr_base = 0 (proven)
procnto builds the interrupt vectors from the syspage intrinfo. Per entry (`0x8805b520`, reached from the init that is
walked from 0x8805a700..) with `cascade_vector == _NTO_INTR_SPARE` it calls `0x8805a460(r4 = intrinfo.cpu_intr_base, r5 = entry code)`,
which writes the 4-word "mov.l @(1,pc),r0; jmp @r0; nop; <addr>" stub at **VBR + cpu_intr_base**.
Our startup had `cpu_intr_base = 0`, so the kernel's generated interrupt-entry stub (to 0x8ffe7ae0) was written over the reset vector at VBR+0,
and VBR+0x600 kept the init-time default stub (0x88049a3c, set by 0x8805a700 for VBR+0x100/0x400/0x600).
Watchpoint evidence: only the two default-stub writes (pc 0x8805a47a/0x8805a486) ever touched 0x88009600 before the reset; VBR+0 held `0x8ffe7ae0`.
The car's startup uses **0x600** for all three entries (data @0x88019d68: `cpu_intr_base = 0x600`). Fix: `0x600` in both our entries.
(The earlier note "Removing entry [0] does not change the outcome" is consistent: the cause was in the fields, not the count.)

## Root cause 2: eoi.genflags = 0 -> TMU0 never re-enabled (proven)
After fix 1 the boot completes but only ONE tick fires (IPRA=0, TCR0.UNF stuck at 1). The kernel-generated entry (dumped from RAM) is, per intrinfo entry:
`<id callout copy>; if r9==-1 skip; r10 = table + (r9<<4); jsr 0x880490b0 (ISR dispatcher 0x8805ace0); tst r14,r14; bf end; <eoi callout copy>; end:`.
`interrupt_eoi_onchip` begins `tst r14,r14; bf end` ("skip if r14 != 0" — r14 = "source must stay masked"). The dispatcher returns with r14 restored, so r14 is the
interrupted code's frame pointer (non-zero, trace: r14=0x8ffeafb4) and the eoi (which re-enables the IPR nibble) was **always skipped**.
The kernel's entry builder (`0x8805b240(flags, ...)`) emits, for genflag **0x1000**, the two instructions `mov #14,r0; mov.w @(r0,r10),r14` (r14 = halfword at handler-table-entry+14, 0 when the source may be re-enabled).
The car sets `eoi.genflags = 0x1000` on its on-chip and IRL entries (startup data @0x88019d68+0x1c). Fix: `{ 0x1000, 0, &interrupt_eoi_* }`.
Other genflag bits seen in 0x8805b240 (inferred, unused here): 0x2000, 0x8000, 0x4000 emit register loads before the callout (syspage ptr / etc.).
This corrects sh-callouts.md section 3 ("genflags = 0 (inferred)") and open item #2.

## Where the earlier questions land
- A: function containing 0x88053180 = fatal-exception hook wrapper at 0x88053120 (see chain). fault/flag bytes = EXPEVT-derived values built by 0x88049a3c; "0x11000000" = "fatal" flags; shutdown happens because no kdebug hook (`*(*0x88080798+20)`) is installed (inferred: pointer is NULL in our system, also on the car unless kdebug is present).
- B: differences vs the car in intrinfo (proven from data): cpu_intr_base 0x600 (ours 0), eoi genflags 0x1000 (ours 0). The car has a 3rd entry (vector_base 0x1000, 1 vector: FPGA/INTC2 cascade) and onchip num_vectors=0x60 vs our 61; neither matters for TMU0/SCIF.
  The qtime CPS high-word quirk, cpuinfo flags (0x80000000, ours lacks MMU 0x40000000 unless flags1 VIRTUAL) did NOT matter for this failure (kernel booted without changing them; untested whether the MMU flag changes later behaviour).

## Remaining issues / next blockers
1. kprintf from `shutdown`/panic uses FP varargs save in an exception context with SR.FD=1,BL=1 -> double fault. Real kernel messages on a fatal (e.g. "Shutdown[...]") will not appear; to debug future faults, either avoid FPU-disable in kernel mode (QEMU: SR.FD handling?) or inspect with `-d int,cpu`. Untested whether this also happens on the car (likely the same).
2. Idle thread busy-spins (~120k Ring0 calls/s, host CPU 100%): kernel idle goes via `0x8806e640 -> 0x8805a440 -> *(callout idle)`, slot defaults to a no-op `rts` (0x8805a780) because libstartup.a has no idle callout. Benign; a callout executing `sleep` would let QEMU halt between ticks. Not done (library provides none; would need a hand-written callout_rtn).
3. The scripted display_msg lines run, but nothing else yet (no devc-sersci, no pidin). Next step = a real boot script (devc-sersci needs a SCIF at 0xFFEA0000/0xFFEB0000 or a patched `scif` entry; see car-startup.md section 6).
4. Not yet exercised: mask/unmask callouts via InterruptAttach by userland drivers, SCIF RX/TX interrupts (vectors 24..27), eoi for PCI vectors.
