# M0 report: QEMU r2d / sh7785 vs QNX 6.3.2 SH libstartup

Scratch dir: `$TMPDIR/opencode/m0-qemu/` (QEMU clone at `qemu/` = tag v11.1.4; `tools/arsyms.py` ELF/ar symbol dumper; `libstartup-syms.txt` full symbol dump).
Labels: **proven** = read from source/binary in this session; **inferred** = follows from proven facts; **untested** = from memory/belief, not verified.
No car access, nothing in private/dumps/ touched. Project docs not used as evidence.

## Method
- Read QEMU source: `target/sh4/{cpu.c,cpu.h,translate.c,helper.c}`, `hw/sh4/{r2d.c,sh7750.c}`, `hw/timer`/`hw/char`/`hw/intc` referenced from there.
- Parsed `libstartup.a` (ar + ELF32-LE symtabs, incl. absolute-constant values) with a Python script, and read `usr/include/sh/*.h`, `sys/startup.h`, `shle/boot/sys/*.boot`.
- Only runtime test: `qemu-system-sh4 -M r2d -cpu sh7785 -S` starts (killed). That proves the combo is accepted, nothing more.

## Part 1: QEMU

### 1a. sh7785 vs sh7751r (proven)
| | sh7751r (`target/sh4/cpu.c:213-228`) | sh7785 (`cpu.c:230-244`) |
|---|---|---|
| env->id | SH_CPU_SH7751R | SH_CPU_SH7785 (`cpu.h:34`) |
| features | SH_FEATURE_BCR3_AND_BCR4 | SH_FEATURE_SH4A (`cpu.h:128`) |
| PVR | 0x04050005 | 0x10300700 |
| PRR | 0x00000113 | 0x00000200 |
| CVR | 0x00110000 | 0x71440211 |
Note: QNX hdr `sh/cpu.h:393-405` knows SH4 PVRs up to 7780 (0x10200600/a00); SH4_PVR_SH4A = family 0x10 -> 7785 PVR (0x10..) is classed SH4A by family byte (inferred). PVR family check is the only SH4A discriminator seen in headers.
Consequences of id=SH7785 in `sh7750_init` (`sh7750.c:~797-840`): the board-ID `if` blocks key on SH7750/7750S/7750R/7751/7751R ids; **sh7785 matches none**, so it gets NO DMAC vectors, NO TMU3/TMU4 (0x1e100000, vectors 0xb00/0xb80), NO PCI intc sources, NO IRLM vectors. Base set (HUDI, GPIOI, TMU0-2, RTC, SCI, SCIF, WDT, REF, IRL, and IPRA-D) is registered unconditionally (`sh7750.c:486-513`). The r2d board still instantiates `sh_pci` (`r2d.c:~248`) regardless. (proven)

### 1b. SH-4A instructions (`translate.c`)
| insn | status | cite |
|---|---|---|
| movli.l / movco.l | implemented, gated CHECK_SH4A (illegal on 7751r) | 1556-1570, 1521-1548 |
| movua.l @Rm / @Rm+ | implemented, gated | 1492-1503 |
| synco | implemented (full barrier), gated | 1590-1593 |
| prefi, icbi | accepted, **no-op**, gated | 1584-1589 |
| fpchg | implemented, gated | 484-488 |
| ldc Rm,SGR | implemented, gated; stc SGR,Rn **not** gated (works on 7751r too) | 1442-1443 |
| ldc/stc DBR | implemented, ungated, privileged | 1444 |
| **fsrra** | **BUG/unusable (proven by reading)**: handler at 1716-1720 emits helper then `break;` (not `return`), falling to `do_illegal` at 1775 -> raises illegal-instruction after computing. Not SH4A-gated either. Needs a one-line fix if procnto/libs use it | 1716 |
| **fsca** | **not implemented** (0xf0fd only matches ftrv with bits9:8=01, `ftrv` check at 1757-1763) -> illegal | 1757 |
| ocbi (helper), ocbp/ocbwb/pref | ocbi helper; others no-ops | 1571-1583 |
| ldtlb, sleep | implemented | 455, 491 |
movli/movco: single-threaded path sets `lock_addr` to 0 at movli, -1 at exception (helper.c:152). Adequate for single vCPU. SH-4A **FPU/other** SH-4A additions (e.g. mov.* with 16-bit disp, bsr/bsrf variants, "movli" only) – not audited exhaustively (untested).

### 1c. MMU / PMB / caches
- SH-4 MMU implemented (proven): ITLB 4 / UTLB 64 entries, `ldtlb`, PTEH/PTEL/TTB/TEA/MMUCR (`sh7750.c:231-240,370-380`), P1/P2/P4 untranslated and 29-bit physical masking (`helper.c:404-427`), MMU-off path masks to 29 bits (`helper.c:429-433`), ASID/SV logic (`helper.c:340`).
- Memory-mapped ITLB/UTLB address+data arrays at P4 0xF2xxxxxx / 0xF3 / 0xF6 / 0xF7 : implemented via `sh7750_mmct_*` region at 0xF0000000 size 0x08000000 (`sh7750.c:~601-720,750-752`); **only 32-bit accesses** — any other size calls `abort()` (invalid_read/invalid_write, ~l.620/665).
- Memory-mapped I-cache/O-cache arrays (0xF0/0xF4): accepted, reads return 0, writes ignored (`MM_ICACHE_*`, `MM_OCACHE_*`, ~l.640-660). CCR is a stored register only (`sh7750.c:247,404`; `cpu_sh4_is_cached` has the CCR check `#if 0`'d, helper.c:757-768). So QNX's `cache_ish/cache_dsh` callouts (CCR writes + array writes) will not fault. (proven)
- **PMB / PASCR (SH-4A 32-bit extended mode): NOT implemented** (case-insensitive grep for pmb in target/sh4 and hw/sh4 = no hits). QNX header `sh/sh4acpu.h` defines PMB at 0xf6100000/0xf7100000, PASCR 0xff000070. PMB writes would hit the mmct region (type 6/7 -> UTLB arrays; **0xf6100000 would be misinterpreted as UTLB address array**), PASCR access -> `abort()` (unknown register). QEMU address space is 29-bit only (`helper.c:405-433`). (proven/inferred)
- Biggest crash class: `sh7750_mem_{read,write}{b,w,l}` default cases call `abort()` on any unmapped on-chip register (`sh7750.c:172,208,259,276,328,409`). Any guest poke at a register not in the 7750 map kills QEMU. (proven)

### 1d. r2d machine (proven, `hw/sh4/r2d.c`, `sh7750.c`)
Default cpu sh7751r (`r2d.c:~368`). Always instantiates the sh7750 SoC model regardless of -cpu.
| thing | addr |
|---|---|
| Flash (CFI02, 16 MiB) | 0x00000000 |
| R2D FPGA regs | 0x04000000 (IRLMSK 0x00, POWOFF 0x30, VERREG 0x32, OUTPORT 0x36) |
| SM501 | regs 0x10000000, 0x13e00000 (VRAM 8 MiB); framebuffer/res capability not audited (untested) |
| CF IDE | 0x14001000 / 0x1400080c |
| **SDRAM** | **0x0c000000, 64 MiB** (`SDRAM_BASE`/`SDRAM_SIZE` fixed; no `-m` effect) |
| PCI (SH7751 PCIC model + rtl8139 NIC in slot 2) | P4 0xFE200000, A7 0x1e200000 |
| INTC ICR | 0xFFD00000; IPRA-D 0xFFD00004-10 (A7 0x1fd00000); **INTPRI00 0xFE080000**, INTMSK00 0xFE080040 |
| TMU0-2 | base 0xFFD80000 (A7 0x1fd80000); TMU3/4 at 0x1e100000 (7750R/7751/7751R only) |
| SCI | 0xFFE00000; SCIF 0xFFE80000 (A7 aliases too) |
| CCN (PTEH/MMUCR/CCR/PVR..) | 0xFF000000 area (A7 0x1f000000) |
| BSC | 0xFF800000 |
| RTC | **no RTC device instantiated** (vectors only); BSC regs mostly "ignore" |
Serial: SCI = `serial_hd(0)`, SCIF = `serial_hd(1)`, SM501 UART = serial 2. `-cpu sh7785` changes **no** peripheral address (the SoC model is fixed). Real SH7785 silicon differs (inferred/untested from memory: TMU0 at 0xFFD80000 but with different INTEVTs/INTC2, SCIF0 at 0xFFEA0000, PCIe...). So sh7785 under r2d = SH-4A CPU core + SH-7751R peripherals.

### 1e. Boot (proven, `r2d.c:326-363`)
- `-kernel` is loaded as a **raw binary** (`load_image_targphys`, not ELF) at physical 0x0c800000 (SDRAM+0x800000), max 16 MiB; entry = 0xac800000 (P2). Because it's `load_image` it does not parse ELF headers: an ELF would be loaded raw (so strip to binary or put the QNX startup first at that address).
- Initial state: CPU reset state (SR MD|RB|BL|IMASK=0xf, `cpu.c:142-149`); PC = vector above; QEMU pre-writes BCR1 `1<<3` and BCR2 to emulate "firmware" SDRAM setup (`r2d.c:337-341`). `-initrd` is placed at 0x0ca00000 with a Linux-style boot_params struct at 0x0c010000 (loader_type=1, initrd_start/size, cmdline) – meaningless to QNX but harmless.
- No `-bios`; flash is `-pflash` (CFI02 at 0x0, reset vector 0xA0000000 would hit **physical 0**: i.e. flash is the real reset path when no -kernel is given). So alternative to -kernel: put the startup image in a pflash file (untested).
- Only Linux zImage-style protocol exists; QNX startup must set up itself (no register args; `boot_regs` etc.).

### 1f. Exceptions/interrupts (proven)
- General exceptions -> VBR+0x100, TLB miss -> VBR+0x400, interrupts -> VBR+0x600 (`helper.c:~164-190`); reset/manual reset/TLB multi hit -> 0xA0000000. INTEVT / EXPEVT / TRA registers readable at 0xFF000024/28/20 (`sh7750.c:~236-246`).
- INTC: `hw/intc/sh_intc.c` + tables `sh7750.c:486-513`: TMU0 INTEVT **0x400**, TMU1 0x420, TMU2 0x440/0x460, RTC 0x480/4a0/4c0, SCI 0x4e0-0x540, SCIF 0x700-0x760 (TXI 0x760), WDT 0x560, TMU3/4 0xb00/0xb80. Priority via IPRA (TMU0 nibble0..): IPRA 0xFFD00004 {TMU0,TMU1,TMU2,RTC}. IRL levels delivered through the r2d FPGA (IRLMSK etc.).
- TMU model (`hw/timer/sh_timer.c`) runs at periph_freq = 60 MHz (`sh7750.c:722`), TPSC prescale /4../1024, TCR underflow irq. A QNX timer callout using TCNT0/TCOR0/TCR0/TSTR at 0xFFD8000x and TUNI0=0x400 maps exactly (see Part 2).

## Part 2: libstartup.a (shle, little-endian; 135 members; dump in libstartup-syms.txt)
Proven facts:
- **Entry**: `cstart.o` defines `_start` (`_start_srinit`, `_start_fpscr`, `_start_stack`, `_start_br`, `_start_main`), calls `__set_fpscr` then `_main` (`_main.o`), which calls `ws_init`, `cpu_startup`, **`main` (user-supplied)**, `init_syspage_memory`, `write_syspage_memory`, `startnext` (`_main.o` UND list). Reads `boot_regs`/`boot_args`.
- **Library provides**: `init_cpuinfo`, `init_cacheattr`, `init_mmu` (tiny/empty, 830 B), `init_hwinfo`, `init_pminfo`, `init_qtime` (uses `timer_load_sh/timer_value_sh/timer_reload_sh`), `init_system_private`, `init_smp`, `alloc_qtime`, `add_interrupt(_array)`, `add_cache`, `add_callout(_array)`, `hwi_*`, `as_*` (address space), `rtc_time_*` (ds1386/ds15x1/ds1743/m48t5x/mc146818/rtc72423/**sh4**/none), serial: `init_scif/put_scif`, `init_sci/put_sci`, 8250/2681/zscc, `sh_cpuspeed`, `kprintf`, `load_ifs`/`restore_ifs`, uncompress (lzo/ucl/zlib), `print_sh_boxinfo`, jtag.
- **NOT in the library (board must write, per QNX BSP convention)**: `init_raminfo`, `init_intrinfo`, `init_asinfo`/ram layout, `main()`, board `init_*`. (No `init_raminfo.o`/`init_intrinfo.o` member exists.)
- **Callout blobs** (position-patched asm, `start_/end_` markers): `callout_timer_sh` (timer_load_sh, timer_value_sh, timer_reload_sh), `callout_interrupt_{onchip,ext,gpio,nmi}` (id/eoi/mask/unmask), `callout_debug_{sci,scif}` (display_char, poll_key, break_detect, `patch_debug_scif`), `callout_cache_sh` (cache_ish, cache_dsh, +inval/sync), `callout_cache_dummy`, `callout_reboot` (reboot_sh), `callout_{io,memory}_map_indirect`.
- **Hard-coded SH-4 register map in the blobs** (absolute symbols read from cstart.o / callout_timer_sh.o): TMU TSTR/TCOR0/TCNT0/TCR0 = 0xFFD80004/08/0C/10; INTC ICR 0xFFD00000, IPRA 0xFFD00004; **INTPRI00 0xFE080000, INTMSK00 0xFE080040, INTMSKCLR00 0xFE080060** (SH7751R INTC extension); CCN CCR 0xFF00001C, INTEVT 0xFF000028; BSC MCR/PCTRA/PDTRA/GPIOIC 0xFF800014/2C/30/48; CPG STBCR/STBCR2/WTCSR/WTCNT 0xFFC00004/10/0C/08; SCI 0xFFE00000; SCIF 0xFFE80000 (`SH7760_SCIF_BASE1` 0xFE610000 also); EXC codes TUNI0 0x400, SCITXI 0x520, SCIFTXI 0x760, TUNI4 0xb80, PCI DMA 0xa20-0xa80, PCIERR 0xae0, IRL0 0x200.
- **Variants targeted**: SH7750/7750S/7751(R)/7760 only (PVR table `sh/cpu.h:395-405` has 7750, 7750S, 7751, 7751R, 7760, plus 7770/7780 SH4A PVRs; `sh/sh4acpu.h` adds SH4A PMB/PASCR). **No SH7785-specific code anywhere** in libstartup: no INTC2 (INTPRI00 at 0xFE080000 is the SH7751R-style extension; SH7785 has a different INTC2 map), no SH7785 peripheral bases. The PMB headers show the QNX *kernel/startup headers* know SH4A extended mode, but the callout blobs and `init_*` here don't program it (no PMB/PASCR symbol in libstartup).
- Therefore the libstartup callouts match QEMU's **sh7750.c SoC model essentially 1:1** (TMU base, INTC/IPR/INTPRI00 addresses, IRL, SCIF base, TUNI0 0x400). That match is by SH7751R, not by sh7785.

## Fit matrix (QEMU r2d + {sh7751r | sh7785}) for QNX startup/procnto
| need | QEMU provides | libstartup piece | verdict |
|---|---|---|---|
| RAM | 64 MiB @0x0c000000 (area3), fixed | board `init_raminfo` (must write) | OK, small (64 MiB, no -m); proven |
| Timer (tick) | TMU0 @0xFFD80000, TUNI0 0x400, 60 MHz | `callout_timer_sh` + `init_qtime` (`timer_load/value/reload_sh`) | **match** (7751r or 7785 CPU; peripherals identical either way); proven by address equality |
| Interrupt ctlr | sh_intc: IPRA-D, ICR, INTPRI00/INTMSK00 (only for 7751/7751R/7750R-type ids -> actually INTPRI00 table registered unconditionally, TMU3/4 sources only for those ids) | `callout_interrupt_onchip` (+`_ext` IRL, `_nmi`, `_gpio`) | match for TMU0/SCIF/SCI; **TMU3/4 + PCI/DMA sources missing under sh7785**; IRL via r2d FPGA, not raw IRL pins |
| Serial console | SCIF @0xFFE80000 (serial_hd(1)), SCI @0xFFE00000 (serial_hd(0)) | `callout_debug_scif`/`_sci`, `init_scif`/`put_scif` | match; note 2 serial ports -> use `-serial` ordering carefully; proven |
| MMU | SH-4 MMU full (ITLB/UTLB/LDTLB/mmaped arrays) | `init_mmu` (empty), kernel does TLB | OK for SH-4 mode; **PMB/32-bit mode absent** -> only matters if the car's kernel/startup uses SH-4A PMB (untested) |
| Cache ops | CCR stored, array writes ignored, ocbi/ocbp/ocbwb/pref no-op | `callout_cache_sh`/`_dummy`, `init_cacheattr` | OK; proven |
| SH-4A insns | gated on sh7785; fsrra broken, fsca missing; prefi/icbi/synco ok | n/a | **need to scan procnto in dumps for fsrra/fsca** (untested); movli/movco OK |
| RTC | none | `rtc_time_none` / `hw_rtc_sh4` | use `rtc_time_none`; sh4 RTC regs are not modelled and `abort()` on access |
| Unmodelled regs | `abort()` on unknown | n/a | **biggest operational risk** |
| Reset/boot | raw bin @0x0c800000, entry P2 | `cstart.o` `_start` | OK if startup is linked at 0x8c800000/0xac800000 and flattened to binary (note `binary.boot` default_image 0x88048000, `paddr_bias` -0x80000000: change to 0x8c800000) |

## Biggest risks (ranked)
1. **Peripheral model is SH7750/7751, not SH7785.** libstartup and QEMU agree on SH7751R, but the car's actual CPU/startup (SH7785-style?) probably uses INTC2/other addresses. Parity applies only if the custom startup is built against libstartup (which then makes the QNX side SH7751R-shaped anyway). sh7785 as `-cpu` only buys SH-4A opcodes. Option: run `-cpu sh7751r` first (full peripheral/vector parity) and switch to sh7785 only if SH-4A opcodes are found (untested).
2. `abort()` on any unmodelled on-chip register or non-32-bit access to the 0xF0-0xF7 array region; PASCR (0xFF000070), PMB (0xF6100000), WDT/CPG regs, STBCR etc. need check (CPG/BSC partly "ignore").
3. PMB / 32-bit extended addressing absent (QNX headers show the OS supports it).
4. fsrra bug (illegal after compute), fsca absent; prefi/icbi no-ops (fine).
5. 64 MiB RAM fixed; `-kernel` is raw (not ELF); SDRAM is at 0x0c000000 (area 3) not the car's layout.
6. sh7785 loses TMU3/4, DMAC, PCI intc vectors (id-gated). If the HMI needs those, patch `sh7750.c` ids.
7. No RTC; SM501 not same as car's graphics HW (the HMI display/Harman board is out of scope here).
Cheap QEMU patches likely needed: add SH_CPU_SH7785 to the id lists at `sh7750.c:~829-841`; make unknown CCN/BSC/CPG regs `ignore_access` instead of `abort`; fix `fsrra`; (optional) implement `fsca`, PMB/PASCR stubs.
