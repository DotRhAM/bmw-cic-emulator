# QEMU SH7785 on-chip peripheral personality (INTC/INTC2, TMU0-5, SCIF0/1)

Labels: **proven** = reproduced by a run in this session; **inferred** = follows from evidence; **untested** = believed, not run.
Code: `emu/qemu-src/hw/sh4/sh7785.c` (new), `hw/intc/sh_intc.c`, `hw/char/sh_serial.c`; patches 0005-0007 in `emu/patches/` (README there has line numbers).
Scratch: `$TMPDIR/opencode/m1-sh7785/` (Linux `setup-sh7785.c` and `sh-sci.c` fetched read-only from torvalds/linux master; line numbers below are for that fetch).

## What `-cpu sh7785` now does on `-M r2d` (proven by the runs below)
`sh7750_init()` still creates the shared SH-4 control block (CCR/MMU/INTEVT/PVR/PRR at 0xFF000000, TLB arrays) and then, for SH7785, calls `sh7785_init()` **instead of** creating the SH7750 INTC/SCI/SCIF/TMU. SH7750R/SH7751R are untouched (old id remapping removed).

| Block | Address (P4; A7 alias at 0x1Fxxxxxx) | Modelled |
|---|---|---|
| INTC legacy | 0xFFD00000.. | ICR0 (+0), ICR1 (+0x1C), INTREQ (+0x24, reads 0), NMIFCR (+0xC0), USERIMASK 0xFFD30000: plain storage. INTPRI 0xFFD00010 (8 x 4-bit), INTMSK0/INTMSKCLR0 0xFFD00044/64, INTMSK1/INTMSKCLR1 0xFFD00048/68: `sh_intc` |
| INTC2 | 0xFFD40000.. | INT2PRI0-9 0xFFD40000-24 (4 x 8-bit fields), INT2MSKR/INT2MSKCR 0xFFD40038/3C, INTMSK2/INTMSKCLR2 0xFFD40080/84: `sh_intc`. INT2A0 0xFFD40030 = signalled sources in INT2MSKR layout (**inferred layout**), INT2A1 0xFFD40034 and INT2B0-7 0xFFD40040-5C read 0, INT2GPIC 0xFFD40090 storage |
| TMU0-2 | 0xFFD80000 | TOCR(+0), TSTR(+4), ch0 +8/+C/+10, ch1 +14/+18/+1C, ch2 +20/+24/+28/+2C; Pclk 49.5 MHz, TPSC /4../1024 (tick clock 12.375 MHz at TPSC=0). INTEVT 0x580/0x5A0/0x5C0; input capture 0x5E0 is wired but capture is not implemented |
| TMU3-5 | 0xFFDC0000 | same layout; INTEVT 0xE00/0xE20/0xE40 |
| SCIF0 / SCIF1 | 0xFFEA0000 / 0xFFEB0000 | `sh_serial` with `SH_SERIAL_FEAT_SCIF \| SPLIT_FDR`; `serial_hd(0)` = SCIF0, `serial_hd(1)` = SCIF1; window 0x30 |
| everything else in 0xFC000000-0xFFFFFFFF | | log `sh7785: unimplemented on-chip read32/write32 @0x...` (`-d unimp`), read 0, ignore writes. CPG FRQCR 0xFFC80000 reads back what was written |

### Sources and where they come from (Linux `arch/sh/kernel/cpu/sh4a/setup-sh7785.c`)
- SCIF0 0xFFEA0000 IRQ evt 0x700 (l.26-27), SCIF1 0xFFEB0000 evt 0x780 (l.47-48); SCIF2-5 0xFFEC/ED/EE/EF0000, single evt 0x980/0x9A0/0x9C0/0x9E0 (l.68, 89, 110, 131); regtype `SCIx_SH4_SCIF_FIFODATA_REGTYPE` (l.22, 43..).
- TMU0-2 base 0xFFD80000 evt 0x580/0x5A0/0x5C0 (l.150-153); TMU3-5 base 0xFFDC0000 evt 0xE00/0xE20/0xE40 (l.171-174).
- `vectors[]` l.391-430 (WDT 0x560, TMU0 0x580 ... TMU2_TICPI 0x5E0, HUDI 0x600, DMAC0 0x620-0x6E0, SCIF0 0x700-0x760, SCIF1 0x780-0x7E0, DMAC1 0x880-0x940, HSPI 0x960, SCIF2-5, PCI 0xA00-0xB20, SIOF 0xC00, MMCIF 0xD00-0xD60, DU 0xD80, GDTA 0xDA0-0xDE0, TMU3-5, SSI 0xE80/0xEA0, HAC 0xEC0/0xEE0, FLCTL 0xF00-0xF60, GPIO 0xF80-0xFE0), `groups[]` l.432-435, `mask_registers[]` l.437-456, `prio_registers[]` l.458-475, IRQ vectors l.482-490, IRL vectors l.512-532, `plat_irq_setup()` l.547-563 (INTMSK0 = 0xFF000000, INTMSK1 = 0xC0000000, INTMSK2 = 0xFFFEFFFE, ICR0 bit 22/23 = IRQ/IRL pin mode, bit 21 = SH-4 mode).
- Linux `sh-sci.c` l.628-646 (`SCIx_SH4_SCIF_FIFODATA_REGTYPE`): SCSMR 0x00, SCBRR 0x04, SCSCR 0x08, SCxTDR 0x0C, SCxSR 0x10, SCxRDR 0x14, SCFCR 0x18, SCFDR/SCTFDR 0x1C, SCRFDR 0x20, SCSPTR 0x24, SCLSR 0x28 (verified; the SH7750 `SCIx_SH4_SCIF_REGTYPE`, l.515-526, has SCFDR 0x1C, SCSPTR 0x20, SCLSR 0x24).
- Car cross-checks (`emu/m1-notes/car-startup.md` 2.7, proven from the startup image): the car's startup programs exactly these registers: INT2PRI4 = 0x1A1A00, INT2MSKCR = 0xFFFFFFFF, INTMSK2 = 0xFFFFFFFF then INTMSKCLR2 = 0xFFFE0000, INTPRI = 0x61111111, ICR1 = 0xAAAA0000, INTMSK0 = INTMSK1 = 0xFF000000, INTMSKCLR1 = 0x80000000, ICR0 |= 0x400000. All are accepted by the model (INTMSK1 keeps only its two defined bits). Note the priority field value 0x1A: the model treats any non-zero field as "enabled" (level not modelled).

### Interrupt-enable semantics implemented (matches Linux `drivers/sh/intc` model)
A source is delivered when **every** register that names it enables it: each mask register bit = 0 (set bit masks; write the SET register (INTMSKx / INT2MSKR) to mask, the CLR register (INTMSKCLRx / INT2MSKCR) to unmask) and each priority field != 0. Mask registers reset to all-masked (defined bits only: INTMSK0 0xFF000000, INTMSK1 0xC0000000, INTMSK2 0xFFFEFFFE, INT2MSKR 0x1FFFFFFF - these equal what Linux writes at boot; **inferred** to equal silicon reset values). Priority registers reset to 0. A TMU0 interrupt therefore needs INT2PRI0[31:24] != 0 **and** INT2MSKR bit 0 (TMU012) = 0 (the car unmasks INT2MSKR via INT2MSKCR = 0xFFFFFFFF at startup).

Vector/ID decisions: `sh_intc` gives one source per vector and chains group members, so Linux's multi-vector sources (SCIF0/1, DMAC0/1, PCIC5, MMCIF, GDTA, FLCTL, GPIO) are groups of per-vector sources. **SCIF0/1 vector order is ERI, BRI, RXI, TXI = +0x00/+0x20/+0x40/+0x60 (SCIF0 0x700/0x720/0x740/0x760, SCIF1 0x780/0x7A0/0x7C0/0x7E0) - inferred** (SH7780-family manual order; Linux lists the four vectors without names, and the SH7750 SCIF order is ERI, RXI, BRI, TXI). Not verified on the car. Read-only car check that would settle it: `pidin irqs` (or `pidin -p devc-sersci irqs`) while devc-sersci runs: it shows the vector numbers it attached, which are (INTEVT - 0x400) >> 5 + 0x2000 relative values; which of the four it attaches for RX vs TX identifies the order. (Not run; car untouched.)

IRL: r2d FPGA IRL3-0 drive the 15 IRL0_xxxx sources (vector 0x200 + 0x20*n, same encoding as the SH7750 IRL levels) through `sh7785_irl()`; they are enabled by INTMSK1 bit 31 **and** the INTMSK2 bit of that level (Linux order: IRL0_LLLL = bit 31 ... IRL0_HHHL = bit 17). IRL7-4 sources and IRQ0-7 pin sources are registered (so their mask/priority registers work) but nothing drives them. **Untested** with a live IRL.

## Differences SH7785 vs the SH7750 model that remain (item 4)
- **Priority level is not modelled** (inherited from `sh_intc`: the first pending source is delivered unless SR.IMASK = 15; INT2PRI fields are 5-bit-ish values such as 0x1A on the car, treated as enable only).
- Not modelled, log + read 0: CPG clock-stop registers (the car's devc-sersci maps CLKSTP00/CLKSTPCLR00, inferred from its error strings), WDT (0xFFCC0000), DMAC0/1 (0xFC808000/0xFCC08000; vectors registered), DDR/BSC (0xFE800000, CSnBCR 0xFF802000), PCIC (0xFE040000), GPIO/ports, SCIF2-5, HSPI, SIOF, SSI, HAC, MMCIF, FLCTL, GDTA, DU, SPI.
- SH7785 has no on-chip SCI and no RTC (Linux table has neither - inferred); the SH7750 SCI @0xFFE00000 and SCIF @0xFFE80000 are gone for sh7785 (they now hit the unimp catch-all).
- Still the SH7750 implementations under sh7785: 0xFFC00000 4 KiB (SH7750 FRQCR/WDT/RTC window, harmless, wrong for SH7785), BSC alias at 0xFF800000 (SH7785 CMNCR/CSnBCR live there; the SH7750 model treats offset 0 as BCR1 - inferred), SH7750 port/GPIO handlers. `SH_FEATURE_BCR3_AND_BCR4` is not set for SH7785, so BCR3/BCR4 accesses print the old non-fatal "not supported" line.
- TMU: TOCR is exposed on TMU3-5 too (inferred harmless); input capture (TMU2 TICPI, TCPR2) not implemented; TMU3-5 channel 2 still has the capture register.
- SCIF: TX drains instantly (SCTFDR = 0, TDFE comes back on the next SCFSR read, as before); TXI is level = SCSCR.TIE; ERI/BRI never fire; SCRER (0x2C) not modelled; SCIF2-5 absent.
- **Consequence for `emulator/guest/startup`**: under `-cpu sh7785` the SH7750 IPR callouts (IPRA..IPRD, INTEVT 0x400..) no longer match. Needed for the next step: TMU0 = INTEVT 0x580 (qtime intr 0x200C, proven from the car's syspage), unmask = INT2PRI field != 0 (+ INT2MSKCR once), console SCIF1 0xFFEB0000, devc-sersci scif0/scif1 = 0xFFEA0000/0xFFEB0000.
- Pre-existing, not changed: sh_intc mask/priority state is not reset on a QEMU system reset.

## Verification (all proven, this host, macOS arm64)
Build (dev tree): `cd emu/qemu-build && ninja` -> `qemu-system-sh4`; the fresh-tree check: shallow clone of v11.1.4, `git apply emu/patches/000[1-7]-*.patch` (all applied, tree identical to `emu/qemu-src`), configure as in `BUILD-NOTES.md`, `ninja qemu-system-sh4`: 1546/1546 steps, 40 s, **0 warnings**; the fresh binary produced the same test output as the dev binary.
Smoke (`-S`, alive after 2 s): `-M r2d -cpu sh7750r`, `-cpu sh7751r`, `-cpu sh7785`.

Test program: `emu/qemu-build/tests/sh7785/sh7785-test.S` (GNU as, SH-4A little endian, linked at 0xA8800000). Build: `emu/qemu-build/tests/sh7785/build.sh` (Docker `debian:bookworm` `--platform linux/amd64`, `binutils-sh4-linux-gnu`) -> `sh7785-test.bin`, `sh7750-regress.bin` (same source, `--defsym SH7750=1`). Run: `tests/sh7785/run.sh [outdir]`:

    qemu-system-sh4 -M r2d -cpu sh7785 -nographic -monitor none \
      -serial file:scif0.log -chardev socket,id=s1,host=127.0.0.1,port=45785,server=on,wait=on -serial chardev:s1 \
      -d unimp,guest_errors -D qemu.log \
      -device loader,file=sh7785-test.bin,addr=0x08800000,force-raw=on -device loader,addr=0xA8800000,cpu-num=0
    (a python client on port 45785 records SCIF1 and sends one byte 'Q' after it sees "RXI1 ready")

Output (trimmed to the lines that matter, untouched otherwise):

    == scif0.log          (-serial #0 = SCIF0, test (b))
    B: hello from SCIF0
    == scif1.log          (-serial #1 = SCIF1, tests (a) (c) (d) (e))
    A: hello from SCIF1
    E: FRQCR readback=12345678
    C: TMU0 via INTC2
    c0 (INT2MSKR masked, pri=0)   cnt=00000000 INTEVT=00000000
    c1 (unmasked, INT2PRI0=0)     cnt=00000000 INTEVT=00000000
    c2 (INT2PRI0 TMU0=0xA)        cnt=00000002 INTEVT=00000580
    c2 (INT2PRI0 TMU0=0xA)        cnt=00000003 INTEVT=00000580
    c2 (INT2PRI0 TMU0=0xA)        cnt=00000004 INTEVT=00000580
    c2 (INT2PRI0 TMU0=0xA)        cnt=00000005 INTEVT=00000580
    c3 (INT2MSKR bit0 set, pri=A) cnt=00000000 INTEVT=00000580
    D: RXI1 ready
    d RXI1 INTEVT=000007C0 char=00000051
    DONE
    == qemu.log
    sh7785: unimplemented on-chip read32 @0xffcc0004
    sh7785: unimplemented on-chip write32 @0xffcc0004 = 0x0
    sh7785: unimplemented on-chip read32 @0xfe800000

What this proves: (a)/(b) TX polling TDFE/TEND on SCIF1/SCIF0 reaches `-serial` #1/#0; (c) TMU0 underflow interrupts arrive with INTEVT 0x580 only after INT2MSKR is unmasked **and** INT2PRI0 is non-zero, and stay quiet when either is not (c0 masked at reset, c1 priority 0, c3 masked again via INT2MSKR bit 0 with the timer running; the c3 INTEVT value is the stale handler variable); handler reads INTEVT 0xFF000028, clears TCR0.UNF, `rte`; (d) SCIF1 RXI (INTEVT 0x7C0 under the inferred order, so it only proves self-consistency of the model and the INT2PRI2/SCIF1 group wiring, not the order on silicon): byte 'Q' (0x51) fed through the chardev raised RXI, handler read SCFRDR and cleared RDF/DR; (e) FRQCR shadow and the unimp log (`-d unimp`) work. The exact-count lines vary run to run (c2 starts at 2 or 3) because the first report races the timer.

Regression, SH7750 family (same source, SCIF at 0xFFE80000, IPRA = 0xA000): `tests/sh7785/run-sh7750.sh sh7750r` and `... sh7751r`:

    A: hello from SCIF1
    sh7750-family TMU0 via IPRA cnt=00000001 INTEVT=00000400  ... cnt=00000005/6 INTEVT=00000400
    DONE        (qemu.log empty)

Not run / untested: a QNX boot (our `emulator/guest/startup` + IFS) on the new model (it needs the callout retarget above; the earlier QNX-on-SH7750-INTC boot under `-cpu sh7785` is expected to no longer work); IRL levels (either SoC); SCIF TXI/ERI/BRI interrupts; SCIF0 RXI; priority-level arbitration; the `sh7750_irl` change on a live FPGA IRL.

## SCIF vector order vs the car (checked 2026-12-18)

- **PROVEN (car `pidin irqs`, `private/dumps/runtime-20261217/pidin-irqs.txt`):** the car's devc-sersci
  attaches SCIF1 = 0x201c,0x201d,0x201f,0x201e and SCIF0 = 0x2018,0x2019,0x201b,0x201a
  (INTEVT 0x780..0x7E0 / 0x700..0x760), **all with the same handler 0x8042840**, one area per port.
- **PROVEN (disassembly of `carfs/ifs/devc-sersci`, text at va 0x8040000; raw
  `sh4-linux-gnu-objdump -b binary -m sh4a`):**
  - The driver keeps one base interrupt per port: `0x8043a88` holds 0x2018, `0x8043b4c` holds 0x201c.
  - It expands the base at `0x80422c2`–`0x80422e6` into slots at port+0x334..0x340 as
    [b, b+1, b+2, b+3]. When the port-type field (port+0x350) is non-zero it swaps the last two,
    giving [b, b+1, b+3, b+2]. That is the car's order.
  - The attach loop at `0x8042c64` uses the same handler for every slot. The handler at
    `0x8042840` never indexes the slots and works from the status register.
  - **So this driver does not care which source fires on which vector.** The car's data cannot
    say which of 0x7A0/0x7C0 is RXI1.
- **Consequence:** the order in patch 0007 (ERI,BRI,RXI,TXI, "SH7780-family manual order") has no
  effect on the car's devc-sersci, and does not explain B32 (dropped burst input).
- **Settled 2026-12-18 (PROVEN from the manual):** `third_party/rej09b0261_7785hm.pdf` (SH7785
  Hardware Manual, INTC tables, PDF pp. 301 and 365) lists
  - SCIF0: ERI0 H'700, RXI0 H'720, BRI0 H'740, TXI0 H'760 (INT2B2[0..3])
  - SCIF1: ERI1 H'780, RXI1 H'7A0, BRI1 H'7C0, TXI1 H'7E0 (INT2B3[4..7])
  This is the classic order. **Patch 0007 swapped RXI and BRI in both channels.** Fixed in patch 0011
  (2026-12-18). Regression after the fix: m1-loop 10/10, M2 compare PASS, M3 pixel check 2/2. No effect on the car's devc-sersci
  (shared handler, above).
