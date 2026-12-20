# SH7785 model vs. the SH7785 Hardware Manual (audit, 2026-12-18)

Manual: `third_party/rej09b0261_7785hm.pdf` (REJ09B0261-0100, Rev. 1.00 Jan. 10 2008). **All page numbers are PDF
pages** (printed page = PDF page - 32; e.g. the INTC source table is PDF 300-303 = printed 268-271; patch 0011 and
`qemu-sh7785.md` cite "PDF p. 365" for it, which is wrong - that page is in the INTC exception-flow text; the
content they quote is right, and is on PDF p. 301). Model state audited: `emu/qemu-src` after patches 0001-0011;
fixes are patches 0012-0017. Labels: **PROVEN (manual page)** = read in the manual text; **PROVEN (car)** =
`private/captures/syspage-20261217/syspage.txt`, `private/dumps/runtime-20261217/pidin-irqs.txt`; **INFERRED** = deduced.
Verdicts: MATCH / WRONG (fixed in the patch named) / NOT-IN-MANUAL / MODEL-OMITS (hardware the model lacks and
QNX or our drivers could plausibly touch) / MANUAL-INCONSISTENT.

## 1. Interrupt vectors (INTEVT) - INTC table, PDF 299-303

| Item | Model | Manual (PDF p.) | Verdict |
|---|---|---|---|
| WDT ITI | 0x560 | H'560 (300) | MATCH |
| TMU0 TUNI0 / TMU1 / TMU2 TUNI2 / TICPI2 | 0x580 / 5A0 / 5C0 / 5E0 | same (300) | MATCH; PROVEN (car): qtime intr 0x200C = 0x2000+12 -> (0x580-0x400)/0x20 = 12, `pidin irqs` procnto 0x200c |
| TMU3 / TMU4 / TMU5 | 0xE00 / E20 / E40 | same (302) | MATCH |
| H-UDI | 0x600 | H'600 (300) | MATCH |
| DMAC0 DMINT0-5, DMAE0 | 0x620..0x6C0 step 20, 0x6E0 | same (300-301) | MATCH |
| DMAC1 DMINT6-11, DMAE1 | 0x880..0x920 step 20, 0x940 | same (301) | MATCH |
| SCIF0 ERI/RXI/BRI/TXI | 0x700/720/740/760 | H'700/720/740/760 (301) | MATCH (patch 0011 verified) |
| SCIF1 ERI/RXI/BRI/TXI | 0x780/7A0/7C0/7E0 | H'780/7A0/7C0/7E0 (301) | MATCH; PROVEN (car): devc-sersci attaches 0x201c-0x201f = 0x780-0x7E0 (order irrelevant to it) |
| SCIF2-5 (one vector each, 4 sources) | 0x980/9A0/9C0/9E0 | same (301) | MATCH |
| HSPI | 0x960 | H'960 (301) | MATCH |
| PCISERR, PCIINTA-D | 0xA00, A20, A40, A60, A80 | same (301); car: pci-sh7785 0x2035 = 0xAA0 | MATCH |
| PCIC(5) | 5 vectors 0xAA0, AC0, AE0, **B00, B20** | 3 vectors: AA0 PCIERR, AC0 PCIPWD3-1, AE0 PCIPWD0 (301) | WRONG -> 0013 (removed the two extra; B00/B20 are IRL[7:4] vectors) |
| SIOF | **0xC00** | **H'CE0** (302); 0xC00 is IRL[7:4]=HLLL (299) | WRONG -> 0013 |
| MMCIF 4 / DU / GDTA 3 | 0xD00-D60 / D80 / DA0-DE0 | same (302) | MATCH |
| SSI0 / SSI1 / HAC0 / HAC1 | 0xE80 / EA0 / EC0 / EE0 | same (302) | MATCH |
| FLCTL 4 / GPIO 4 | 0xF00-F60 / F80-FE0 | same (302) | MATCH |
| IRL[3:0] LLLL..HHHL | 0x200..0x3C0 step 20 (15 levels) | same (299-300) | MATCH |
| IRL[7:4] LLLL..HHHL | 0xB00..0xCC0 step 20 | same (299-300) | MATCH |
| IRQ0-7 (pin mode) | 0x240 280 2C0 300 340 380 3C0, IRQ7 0x200 | same (300) | MATCH |
| NMI | not modelled | H'1C0 (299) | MODEL-OMITS (no NMI source; the car's NMI callout reads ICR0 bit 31, see 2) |

## 2. INTC registers (PDF 305-306, reset 307-308)

All registers are 32-bit, P4 H'FFD0xxxx/H'FFD4xxxx, area-7 alias H'1FD0xxxx/H'1FD4xxxx (305-306). The model
maps the whole 0xFFD00000-0xFFD4FFFF window plus the area-7 alias; the set/clear registers are `sh_intc` regions
with P4 and area-7 aliases.

| Item | Model | Manual (PDF p.) | Verdict |
|---|---|---|---|
| ICR0 / ICR1 / INTPRI / INTREQ / NMIFCR addr | FFD00000 / 1C / 10 / 24 / C0 | same (305) | MATCH |
| INTMSK0 / INTMSK1 / INTMSK2 | FFD00044 / 48 / FFD40080 | same (305) | MATCH |
| INTMSKCLR0 / 1 / 2 | FFD00064 / 68 / FFD40084 | same (305) | MATCH |
| USERIMASK | FFD30000 (INTC_USERIMASK 0x30000 off FFD00000) | H'FFD30000 (305) | MATCH |
| INT2PRI0-9 | FFD40000..24 step 4 | same (305) | MATCH |
| INT2A0 / INT2A1 | FFD40030 / 34 | same (305-306) | MATCH |
| INT2MSKR / INT2MSKCR | FFD40038 / 3C | same (306) | MATCH |
| INT2B0-7 | FFD40040..5C | same (306) | MATCH (model: read 0, status not modelled -> MODEL-OMITS, low) |
| INT2GPIC | FFD40090 | H'FFD40090 (306) | MATCH |
| INTMSK0 bits | bit31..24 = IRQ0..7, set = masked | IM00..IM07 = bits 31..24, 1 = masked (316-317) | MATCH |
| INTMSK1 bits | bit31 = IRL[3:0] group, bit30 = IRL[7:4] | IM10, IM11 (318) | MATCH |
| INTMSK2 bits | bit31..17 = IRL[3:0] LLLL..HHHL, bit15..1 = IRL[7:4]; bits 16, 0 none | IM015..IM001 / IM115..IM101, bit 16 and 0 reserved (319-321) | MATCH |
| INTMSKCLR2 bit layout | same as INTMSK2 | IC0xx/IC1xx, same positions (325-327) | MATCH |
| Mask polarity | set bit = masked; CLR reg write 1 unmasks | 1 = masked; write 1 to CLR clears (316, 342, 344) | MATCH (patch 0005 verified) |
| INT2MSKR bit -> source | 28 GDTA, 27 DU, **26 SSI0, 25 SSI1**, 24 GPIO, 23 FLCTL, 22 MMCIF, 21 HSPI, 20 SIOF, 19 PCIC5, 18-15 PCIINTD..A, 14 PCISERR, 13 HAC1, 12 HAC0, 11 DMAC1, 10 DMAC0, 9 HUDI, 8 WDT, 7-2 SCIF5..0, 1 TMU3-5, 0 TMU0-2 | 26 = SSI ch1, 25 = SSI ch0, rest identical (342-343); same table for INT2MSKCR (344-345), INT2A0 (334-336), INT2A1 (339-341) | SSI0/SSI1 WRONG -> 0012; rest MATCH. TMU0 INT2MSKR bit 0 PROVEN (car) via `qemu-sh7785.md` test only (no car read) |
| INT2PRI field layout | 4 fields per register, in 8-bit lanes (31-24, 23-16, ...) | 5-bit fields at 28-24/20-16/12-8/4-0 (333) | MATCH (lane position); upper 3 bits of each lane were storable -> 0015 (wmask) |
| INT2PRI source assignment | PRI0 TMU0,1,2,TICPI2; PRI1 TMU3,4,5; PRI2 SCIF0-3; PRI3 SCIF4,5,WDT; PRI4 HUDI,DMAC0,DMAC1; PRI5 HAC0,HAC1,PCISERR,PCIINTA; PRI6 PCIINTB,C,D,PCIC5; PRI7 SIOF,HSPI,MMCIF; PRI8 FLCTL,GPIO,SSI0,SSI1; PRI9 DU,GDTA | identical (333, table 10.5) | MATCH. Group masking: INT2MSKR bit and INT2PRI field both cover the whole group (SCIFn = 4 vectors, DMAC0/1, GPIO...), consistent with "SCIF channel n" granularity in tables 10.5/10.9 |
| INT2PRI enable threshold | any non-zero field enables | "H'00 and H'01 mask the interrupt request" (332-333, 304) | WRONG -> 0015 (mask_level = 1). Car priorities are >= 2 (TMU0 prio 2, SCIF 8: `sh7785-callouts.md`), so no effect on our runs |
| INTPRI | 4-bit fields IP0..IP7 from bit 31, enable if non-zero | IP0 = bits 31-28 .. IP7 = 3-0, H'0 masks (314) | MATCH |
| Reset: INTMSK0 | all masked (0xFF000000) | bit table: IM00-07 initial 1 (316); table 10.4 says H'0000 0000 (307) | MANUAL-INCONSISTENT; model follows the bit table |
| Reset: INTMSK1 | 0xC0000000 | bits 31-24 read 1 (318): H'FF00 0000 (307) | WRONG (reserved-as-1 bits) -> 0015 |
| Reset: INTMSK2 | all 30 IRL bits masked | bit table: all 0 = unmasked (319); table 10.4: H'FF000000 (307) | MANUAL-INCONSISTENT; model keeps "masked" (safe, guest unmasks via INTMSKCLR2) |
| Reset: INT2MSKR | masked, bits 31-29 read 0 | H'FFFF FFFF; 31-29 "always read as 1" (342, 308) | bits 31-29 WRONG -> 0015 |
| Reset: INT2PRI0-9, INTPRI, INTREQ, INT2A1, INT2GPIC, USERIMASK | 0 | H'0 (307-308) | MATCH |
| INTMSKCLR0-2 / INT2MSKCR read | returned the current mask | "undefined" (326) / "Always 0" (344) | WRONG -> 0015 (reads 0) |
| ICR0 | all 32 bits stored | writable: MAI(30), NMIB(25), NMIE(24), IRLM0(23), IRLM1(22), LVLMODE(21) (309-311) | WRONG -> 0015. NMIL (bit 31, pin level) reads 0, manual says pin level (undefined init): NOT fixed (car NMI callout reads it; INFERRED harmless without an NMI pin) |
| ICR1 | all bits stored | IRQ0S..IRQ7S bits 31-16 only (312) | WRONG -> 0015 |
| USERIMASK | plain storage | write needs H'A5 in bits 31-24, UIMASK bits 7-4, rest read 0 (330-331) | WRONG -> 0015 |
| NMIFCR | plain storage | NMIFL bit 16 clears by writing 0, NMIL bit 31 (328) | WRONG -> 0015 (only NMIFL, never set by the model) |
| INTREQ | reads 0 | IR0-7 bits 31-24 request flags (315) | MODEL-OMITS (no IRQ pins wired; the car's id callout reads INTREQ but IRQ-mode is not used) |
| INT2A0 | request status in INT2MSKR layout | bit layout = INT2MSKR layout, 31-29 read 0 (334-336) | MATCH (the SSI swap 0012 also fixes INT2A0) |
| INT2A1 (masked view) | reads 0 | = INT2A0 AND NOT mask (339-341) | MODEL-OMITS (QNX id callout path unknown; low) |
| Priority arbitration | not modelled: first pending source wins, only SR.IMASK=15 blocks | level compare against SR.IMASK, ties by priority table (359-361) | MODEL-OMITS (open, see section 7) |
| Register access size | any 1-4 bytes | 32-bit only (305) | NOT-IN-MANUAL for sub-word accesses (undefined on silicon) |

## 3. TMU (PDF 834-841)

| Item | Model | Manual (PDF p.) | Verdict |
|---|---|---|---|
| TMU0-2 base | 0xFFD80000 (a7 1FD80000) | H'FFD8 0000 (834) | MATCH |
| TMU3-5 base | 0xFFDC0000 | H'FFDC 0000 (834) | MATCH |
| TSTR0/1 | base+4, 8-bit, STR0-2 | H'FFD80004 / H'FFDC0004, bits 2-0 (834, 836-837) | MATCH |
| TOCR at base+0 | present (R/W bit 0) | **no such register**; list starts at TSTR (834) | WRONG -> 0014 (flag dropped; offset 0 now logs as bad offset) |
| Channel layout | TCOR/TCNT/TCR at +08/0C/10, +14/18/1C, +20/24/28, TCPR2 +2C | same for both blocks (834) | MATCH |
| Register sizes | TCOR/TCNT 32, TCR 16 | same (834) | MATCH |
| Reset TCOR/TCNT | **TCOR 0xdeadbeef (init bug), TCNT 0** | H'FFFF FFFF both (835) | WRONG -> 0014 (`sh_timer_init` passed offsets >>2, all writes hit TCOR) |
| Reset TCR / counter clock | TCR 0, but ptimer clock never set until the first TCR write | H'0000 = Pck/4 (835, 841) | WRONG (same bug) -> 0014 |
| Clock sources | TPSC 0-4 = Pck/4,16,64,256,1024; 7 = ext (ch0-2 only) | same, 5/6 prohibited (841) | MATCH. Pck 49.5 MHz PROVEN (car): qtime rate 80808080 fs = 12.375 MHz = 49.5 MHz / 4 |
| TCR bits | UNF 8, UNIE 5, CKEG 4-3, TPSC 2-0, ICPF 9 / ICPE 7-6 (ch2) | same (839-840) | MATCH |
| Input capture | allowed on TMU0-2 ch2 and **TMU3-5 ch5** | ch2 only (831, 839) | WRONG -> 0014 (TMU012_FEAT_NOCAPT) |
| TICPI2 interrupt / TCPR2 capture | irq1 not wired, no capture event | TICPI2 H'5E0 on capture (300, 840) | MODEL-OMITS (no TCLK pin in r2d) |
| CKEG on TMU3-5 | logs "Reserved CKEG" when non-zero | CKEG1:0 exist in TCR3-5 but only apply to ext clock/capture (839-840) | MATCH-ish: cosmetic log only, left |

## 4. SCIF (PDF 1066-1101; pins/regs 1072-1074, reset 1075-1077)

| Item | Model | Manual (PDF p.) | Verdict |
|---|---|---|---|
| SCIF0 / SCIF1 base | 0xFFEA0000 / 0xFFEB0000 (+a7 alias) | same (1072) | MATCH. SCIF2-5 (FFEC-FFEF0000) not instantiated: MODEL-OMITS (car's devc-sersci attaches only SCIF0/1 per `pidin irqs`) |
| SCSMR/SCBRR/SCSCR/SCFTDR/SCFSR/SCFRDR/SCFCR offsets | 00/04/08/0C/10/14/18 | same (1072) | MATCH |
| SCTFDR / SCRFDR / SCSPTR / SCLSR / SCRER | 1C / 20 / 24 / 28 / (2C: logged, reads 0) | same (1072) | MATCH (patch 0006); SCRER not implemented: MODEL-OMITS (read 0 is right when there are no errors) |
| Register window | 0x30 | 0x30 | MATCH |
| FIFO depth | RX 16 | **64** stages TX/RX (1066, 1078-1079, 1096-1097) | WRONG -> 0016 |
| SCFCR.RTRG1:0 | 1 / 4 / 8 / 14 | 1 / 16 / 32 / 48 (1062) | WRONG -> 0016 |
| SCFCR.TTRG1:0 | not used | 32/16/2/0 empty slots (1063); model drains instantly, TDFE set 20 us after a write | MATCH in effect (count 0 <= any trigger) |
| SCFCR bits | RFCL clears RX FIFO; others stored | TFCL bit 2, RFCL bit 1, LOOP 0, MCE 3 (1063) | MATCH (no loopback/modem: MODEL-OMITS) |
| SCTFDR | always 0 | 0..64 (1064) | MATCH in effect |
| SCRFDR | rx_cnt | R6-R0 = 0..64 (1065) | MATCH (now up to 64) |
| SCFSR reset | TEND=1, TDFE=1 (0x60) | H'0060 (1075, 1055) | MATCH |
| SCFSR TDFE/TEND semantics | TXI = SCSCR.TIE & TDFE; flags set 20 us after SCFTDR write; cleared only by writing 0 (the "must read 1 first" rule is not enforced) | TDFE set when TX count <= trigger; clear = write 0 after reading 1 (1057) | MATCH (patches 0008/0009; a clear without a prior read of 1 is accepted: INFERRED harmless) |
| SCFSR RDF/DR semantics | RDF auto-clears when FRDR is read below the trigger; DR never set | RDF only cleared by write 0 after reading 1; DR set after 15 etu idle below trigger (1059-1060) | DR WRONG -> 0016 (idle timeout set RDF); RDF auto-clear on read left (INFERRED deviation, harmless for polling guests) |
| SCFSR ER / FER / PER / BRK | ER, FER, PER not modelled; BRK flag set by chardev break | ER bit 7, FER 3, PER 2, BRK 4 (1055-1058) | MODEL-OMITS (no framing/parity errors on a chardev) |
| SCSMR mask | 0x7B (bit 7 C/A dropped) | bit 7 C/A R/W, bit 2 reserved (1048) | WRONG -> 0016 (0xFB) |
| SCSCR mask | 0xFA (bit 0 CKE0 dropped) | bit 0 CKE0 R/W, bit 2 reserved (1051-1054) | WRONG -> 0016 (0xFB) |
| SCSCR reset | **0x20 (TE set "so early printk works")** | H'0000 (1075) | WRONG -> 0017 (SH7785 resets to 0; SH7750 SCIF keeps its hack). See run results |
| SCBRR reset / SCSMR reset / SCFCR reset | FF / 0 / 0 | H'FF / H'0000 / H'0000 (1075) | MATCH |
| SCSPTR mask | 0xF3 (SCKIO/SCKDT bits 3-2 dropped) | bits 7-0 R/W on ch0, 3-0 on ch1-5 (1066-1068) | WRONG -> 0016 (0xFF on ch0, 0x0F elsewhere) |
| SCSPTR reset | 0 | H'0000, bits 6,4,2,0 undefined (1075) | MATCH |
| SCLSR | reads 0, writes ignored | ORER bit 0, set on RX overrun (1101) | MODEL-OMITS (FIFO full drops input via can_receive; no ORER) |
| RX idle timeout | 15 etu at a fixed 9600 baud | 15 etu at the configured SCBRR/SCSMR rate (1060) | INFERRED deviation: timing only, not fixed (no Pck in the device) |
| Interrupt sources | ERI, RXI, BRI, TXI | 4 sources per channel, no TEI (1066) | MATCH |
| Pck | 49.5 MHz | PROVEN (car): devc-sersci `-c49500000/16` per `car-startup.md`; qtime rate | MATCH |

## 5. Other values the SH7785 model returns

| Item | Model | Manual (PDF p.) | Verdict |
|---|---|---|---|
| PVR | 0x10300700 | H'1030 07xx (1688) | MATCH; PROVEN (car): syspage cpuinfo cpu:10300700 |
| PRR | 0x00000200 | H'0000 02xx (1688) | MATCH |
| FRQCR0 | 0xFFC80000, read back what was written | FRQCR0 at H'FFC80000, 32-bit; code H'CF reads 0 and FRQE auto-clears after the sequence (771-773) | WRONG -> 0017 (reads 0). FRQCR1 (FFC80004), FRQMR1 (FFC80014), MSTPCR, WDT (FFCC0000): unmodelled, logged: MODEL-OMITS (car startup touches WDT at 0xFFCC0004; harmless) |
| CPUOPM / INTMU | not modelled | CPUOPM.INTMU changes SR.IMASK on accept (298) | MODEL-OMITS (not used by the car's kernel as far as observed: INFERRED) |

## 6. Car evidence cross-check

- TMU0 = INTEVT 0x580, Pck/4 = 12.375 MHz: **agree** (qtime intr 0x200C, rate 80808080 fs, pidin irqs).
- SCIF0/1 vectors attached 0x2018-0x201B / 0x201C-0x201F = 0x700-0x760 / 0x780-0x7E0: agree with the manual block bases.
- `cpu_intr_base:0x600` for INTC2, `vector_base 0x2000, 96 vectors` = (0xFE0-0x400)/0x20+1: agree with the INTEVT range 0x400-0xFE0 of table 10.1.
- Disagreements found: none between car and manual; the model disagreed with the manual in the places marked WRONG (none of which the car's boot path hits, which is why m1/m2/m3 never noticed).

## 7. Left open

1. Priority arbitration (INT2PRI level vs SR.IMASK, equal-priority order) and CPUOPM.INTMU: not modelled (pre-existing, `qemu-sh7785.md`).
2. INT2A1 (masked source view), INT2B0-7, INTREQ, ICR0.NMIL, NMI: not modelled.
3. SCIF: RDF auto-clear on FRDR read, ER/FER/PER, ORER, baud-rate-derived idle timeout, loopback, SCIF2-5.
4. TMU: TICPI2 capture interrupt, TCLK edge handling.
5. The manual is inconsistent about INTMSK0/INTMSK2 reset values (bit table vs table 10.4); the model keeps the bit-table/"all masked" behaviour.

## 8. Regression (after 0012-0017)

m1-loop 10 -j 1: 10/10 clean (run after 0016, repeated after 0017); m2-console + m2-compare against a host build of
`out/gfx/p_ch4_main.c --replay firmware/profiles/f13-us/recordings/ch4/hex-knob-20261216.out`: PASS (279 vs 279 lines identical); `m3-run.py --runs 2
--shell-check`: PASS (44 points, 0 bad, shell true). No manual-correct fix broke a run. No guest_errors/unimp line new
in the m1 qemu.log beyond the existing on-chip register logs.
