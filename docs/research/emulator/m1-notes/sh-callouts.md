# QNX 6.3.2 SH libstartup.a -- callout / startup analysis for QEMU r2d

Method: `ar x libstartup.a` (GNU long-name archive; extracted in a Docker debian scratch dir, not in `third_party/downloads/`),
`sh4-linux-gnu-objdump -dr -m sh4`. Static analysis only; nothing run. Labels: **proven** = read from object
code/data; **inferred** = follows from code; **untested** = not executed anywhere.

## 0. Callout object layout (proven)
`struct callout_rtn { unsigned *rw_size; void (*patcher)(); unsigned rtn_size; uint8_t code[]; }`
header words at +0/+4/+8, code at +12 (e.g. `callout_interrupt_onchip.o`: id header 0x0, code 0xc, rtn_size@8 = 0x1e8 = 0x1f4-0xc).
- Interrupt, timer, reboot callouts: rw_size = NULL, patcher = NULL, **no relocations at all** -> no `patch_data` needed (proven; `objdump -r` empty).
- Debug SCIF callouts: patcher = `patch_debug_scif` (callout_debug_scif.o 0x0, reloc at 0x1c/0x68/0x9c). It scans the copied code for the
  word `0x01010101` and overwrites it with `patch_data[0]`. `add_callout(offset,rtn)` (callouts.o 0x300) supplies
  `patch_data = &dbg_device[0]` for offsets 20..35 (`debug[0]`) and `&dbg_device[1]` for 36..51 -> the SCIF base address
  from `dbg_device[ch].base` is baked into display_char/poll_key/break_detect (proven).
- **id and eoi are inlined into the kernel's interrupt path, not called**: they end with `bra end_interrupt_id_onchip` / `bra end_interrupt_eoi_onchip`
  (label = first byte past the copied code), never `rts` (proven by code; "inlined" = inferred). mask/unmask/timer/reboot callouts end in `rts` with r0 = 0.
- `struct callout_entry` slot offsets used: reboot 0, timer_load 8, timer_reload 0xc, timer_value 0x10, debug[0] 20 (display_char 20, poll_key 24, break_detect 28), debug[1] 36 (proven: init_qtime `timer_callouts` table = {8,0x10,0xc}; add_callout).

## 1. Interrupt numbering (callout_interrupt_onchip.o)
`interrupt_id_onchip` (code 0x0c): r9 = INTEVT (0xFF000028).
- INTEVT < 0x400 -> returns r9 = -1 (not mine) (0x16/0x18/0x54/0x56).
- 0x400 <= INTEVT <= 0x760: **vector = (INTEVT - 0x400) >> 5** (`sub r2,r9; shlr2; shlr2` then final `shlr r9` in delay slot at 0x52). TMU0 (0x400) = 0, SCIF ERI/RXI/BRI/TXI (0x700/720/740/760) = 24/25/26/27.
- 0x760 < INTEVT <= 0xb80: same formula, table lookup uses INTPRI00 instead (0x58-0x9e); PCI 0xa20..0xae0 (vec 49..55) handled separately via INTMSK00.
- INTEVT > 0xb80 -> -1.
- `public sh/intr.h` agrees: `SH_INTR_CLASS_ONCHIP = 0x2000`, TUNI0 = +0, SCIFERI = +24 ... +27, TUNI3 = +56, TUNI4 = +60, `ONCHIP_TOTAL = 61`; PCI "SH7751 only" +48..+55.
- **Startup entry (proven vs intr.h, formula proven in code):** `vector_base = 0x2000, num_vectors = 61`.
  init_qtime stores `qtime->intr = 0x2000` (0x2000 + vec 0 = TUNI0) (init_qtime 0x164-0x166: `mov.w #0x2000; mov.l r1,@(52,r13)`).
- **Second entry (external IRL), callout_interrupt_ext.o:** id: INTEVT in [0x200,0x3c0] -> vector `(INTEVT-0x200)>>5` (0..14 = IRL0..IRLE), else -1.
  `vector_base = 0 (SH_INTR_CLASS_EXTERNAL), num_vectors = 15`. It also sets SR.IMASK = 0xF0 - ((INTEVT-0x200)>>1) (IRL level). mask returns 22 (EINVAL), unmask returns 0, eoi = no-op (tst r14; falls through) -> IRL is not maskable via callouts.
  Not needed for TMU0/SCIF; harmless to include. NMI (`callout_interrupt_nmi.o`, INTEVT 0x1c0) not analysed (TODO).
- Entries are tried in order; each id returns -1 if INTEVT is outside its range (inferred; matches the -1 returns).

## 2. mask / unmask / table (proven)
Both take **r5 = vector relative to vector_base** (not INTEVT) (cmp/hi r0=0x37 on r5, `shll r5` index; mask @0x4ec, unmask @0x378). Returns r0 = 0.
- PCI vectors 49..55 (0x31..0x37): INTMSK00 (0xFE080040) |= bit (mask) / INTMSKCLR00 (0xFE080060) = bit (unmask). Bits: PCIERR 0x80, PCIPWDWN 0x40, PCIPWON 0x20, PCIDMA0 0x10, DMA1 0x08, DMA2 0x04, DMA3 0x02.
- Else a **hard-coded 64-entry x 2-byte table `masktab` {ipr_byte_offset, nibble_shift}** indexed by vector, embedded inside each callout (no patch_data):
  vec 0-3 TMU0/1/2/TICPI2 -> IPRA (0xFFD00004) shifts 12/8/4/4; vec 4-6 RTC ATI/PRI/CUI -> IPRA shift 0; vec 7-10 SCI ERI/RXI/TXI/TEI -> IPRB (+4) shift 4;
  vec 11 WDT ITI -> IPRB shift 12; vec 12,13 REF RCMI/ROVI -> IPRB shift 8; vec 16 UDI -> IPRC (+8) shift 0; vec 17 GPIO -> IPRC shift 12;
  vec 18-22 DMTE0-3/DMAE -> IPRC shift 8; **vec 24-27 SCIF ERI/RXI/BRI/TXI -> IPRC (0xFFD0000C) shift 4**; vec 14/15/23/28-47/57-59 = 0xFF,0xFF (invalid);
  vec 48 -> INTPRI00 shift 0; vec 49-55 -> (PCI, shift 4 unused); vec 56 (TUNI3) -> INTPRI00 shift 8; vec 60 (TUNI4) -> INTPRI00 shift 12.
  For vec <= 27 (compare `0x36 >= 2*vec`): 16-bit IPR at 0xFFD00004 + offset; otherwise 32-bit INTPRI00 at 0xFE080000.
- mask: nibble cleared (priority 0). unmask: nibble |= **10** (`ONCHIP_INT_PRIORITY = 0xa`, symbol in object). So all sources run at fixed priority 10; IPRs must be 0 at reset (true on SH7751R/QEMU).
- Registers used: IPRA/IPRB/IPRC, INTPRI00, INTMSK00, INTMSKCLR00. **INTPRI00/INTMSK00 are modelled by QEMU** (`emu/qemu-src/hw/sh4/sh7750.c` 526-575, TMU3/4 + PCI); IPRD (0xFFD00010) is not touched by these callouts.
- Assumptions: SH7750-style IPRA-C layout (QEMU `prio_registers` matches: TMU0..RTC / WDT,REF,SCI1 / GPIO,DMAC,SCIF,HUDI). SH7751-family PCI vectors. Nothing SH7785-only (the object is the SH7751-family callout, "SH7751 only" comments in intr.h).

## 3. eoi (proven code, inferred semantics)
`interrupt_eoi_onchip` (0x200): input r9 = vector (from id), **r14 = flag: `tst r14,r14; bf -> skip to end`** (if r14 != 0 it does nothing). Otherwise re-enables the source exactly like unmask (IPR nibble |= 10<<shift, or INTMSKCLR00 for PCI) and branches to its end. Meaning of r14 is not derivable from this object (inferred: kernel sets it when the ISR left the source masked; untested).
The id callout is the complement: it clears the source's IPR nibble (priority 0) and loads **SR.IMASK = old priority nibble << 4** (`shld`, `and #0xf0`, `ldc r0,sr`) so same/lower priority is blocked while the ISR runs (id 0x1c-0x4e; PCI path: SR.IMASK = 0xa0, INTMSK00 set).
**genflags**: code reads no syspage/intrinfo/level/cpu-number input, only INTEVT and r9/r14 -> `genflags = 0` (inferred; `INTR_GENFLAG_LOAD_*` not needed). add_interrupt overwrites `.size` from `rtn->rtn_size` (add_interrupt 0xc4-0xe0). Whether the kernel needs `LOAD_LEVEL` to supply r14: **untested/TODO** (if EOI misbehaves try 0x2000).
`startup_intrinfo` is 52 bytes (add_interrupt_array: size/52, falls back to 48 for old size; id.rtn @+24, eoi.rtn @+32, patch_data @+48) = identical to the 6.5 header layout.

## 4. Timer (callout_timer_sh.o, init_qtime.o, hw_cpuspeed.o)
- Tick timer = **TMU0** (TCOR0 0xFFD80008, TCNT0 0xFFD8000C, TCR0 0xFFD80010, TSTR 0xFFD80004). timer_load_sh: r5 = qtime*, `TCOR0=TCNT0=*(r5+0x30)` (qtime->timer_load), `TSTR |= 1`. timer_reload_sh: clears TCR0.UNF (0x100) if set, returns 0. timer_value_sh: `TCOR0 - TCNT0`.
- **TMU1 is the free-running cycle counter**: timer_start/timer_diff (function pointers set by init_qtime) read TCNT1 (0xFFD80018); TCOR1=TCNT1=0xFFFFFFFF, TCR1=0, TSTR=2 during init, then TSTR &= ~1 and TCR0 = 0x20 (UNIE, TPSC=0 => Pck/4).
- init_qtime(): no args. 1) `if (cpu_freq == 0) cpu_freq = 200,000,000` (0x0BEBC200). 2) reads **FRQCR (0xFFC00000, 16-bit) & 7** and sets `timer_freq_local = f / {8,12,16,24,32,24}[FRQCR&7]` (cases 0,1,2,3,4,>4; i.e. Pck = Iclk/{2,3,4,6,8,6}, then /4 for TPSC=0). 3) qtime: [0x04] = that freq (see note), `timer_rate = 1e15 / freq`, `timer_scale = -15` (rodata 0x18 = 0x038D7EA4C68000), `intr = 0x2000`, then `add_callout_array`.
- **QEMU**: `sh7750_mem_readw(FRQCR) == 0` -> case 0 -> `timer_freq = cpu_freq/8`. QEMU's TMU clock = 60 MHz/4 = 15 MHz => **set `cpu_freq = 120000000`** before init_qtime (else default 200 MHz -> 25 MHz, ~1.67x too fast). It does NOT read the `timer_freq`/`cycles_freq` globals (only cpu_freq). `-f` third field therefore has no effect here (proven: no reference to `timer_freq` symbol in init_qtime.o).
- Oddity: init_qtime stores the frequency at byte offset 4 and 0 at offset 0 of qtime (`mov.l r2,@(4,r13)`, `mov.l r1,@r13`) i.e. `cycles_per_sec = freq<<32` as written (low word 0). Possibly a library quirk/bug; kernel behaviour with it is untested (note for later).
- **sh_cpuspeed (hw_cpuspeed.o)** measures with timer_start/timer_diff (TMU1) + `timer_ns2tick` busy loops, but is only called from init_cpuinfo when `cpu_freq == 0` (init_cpuinfo 0xe8-0x102), and init_qtime already forces cpu_freq != 0 -> **never runs** if init_qtime precedes init_cpuinfo (inferred). No RTC dependence.

## 5. Debug serial (hw_serscif.o, common_options.o, callout_debug_scif.o)
- `struct debug_device` = 32 bytes: `{ const char *name; const char *defaults[2]; void (*init)(unsigned ch,const char *options,const char *defaults); void (*put)(int); const struct callout_rtn *callouts[3]; }` (select_one stride 32; set_debug reads defaults[ch] @+4+4ch, init @+12, put @+16, callouts @+20.. -> add_callout(20+16*ch+4*i)) (proven). Note arg order: **init(ch, options, defaults)**; init_scif parses `defaults` first then `options` over it.
- `select_debug(dev, size_in_bytes)`: channel 0 uses `-D` string, channel 1 `-K`; with no option string it takes the first entry whose `defaults[ch]` != NULL; `-D scif.<opts>` is matched by `memcmp(name)` followed by ' ', '\t', NUL or '.' . set_debug(0) also does `set_print_char(put)` (kprintf output).
- init_scif string (parse_line): `<paddr>^<shift>.<baud>.<clock_hz>.<div>` -> `dbg_device[ch].base = strtopaddr`, `.shift = strtoul(after ^)`, p1=baud, p2=clock, p3=div; BRR = (clock + baud*div)/(2*baud*div) (rounded; i.e. clock/(32*baud) for div 16) - 1, auto-prescale loop writes SCSMR; SCSCR=0 -> SCSMR -> SCBRR -> SCFCR=6 -> delay (clock/10000 iterations) -> SCFCR=0x30, SCSCR=0x30. **p2/p3 are uninitialised if omitted -> always give all four fields.** Default base if no string: 0xFFE80000.
- QEMU-suitable default: **`"0xffe80000^0.115200.60000000.16"`** (60 MHz periph clock; baud ignored by QEMU).
- put_scif: ALWAYS uses `dbg_device[0].base` (channel 0 only): waits SCFSR&0x20, writes SCFTDR(+0xC), clears SCFSR, waits SCFSR&0x40. QEMU `sh_serial.c` sets TDE/TEND on FSR read when SCR.TE (bit5) is set -> works (proven by reading both).
- debug callouts use SCFSR(+0x10) TDFE bit 5, SCFTDR(+0xC), SCFDR(+0x1C) low 5 bits / SCFRDR(+0x14), BRK bit 4. They raise SR.IMASK while running.

## 6. cpu_startup / init_mmu / init_cacheattr / init_cpuinfo (proven)
- `cpu_startup`: empty (`rts`). `init_cacheattr`: empty (`rts`) in 6.3.2.
- `init_mmu` (0x0-0x2c): reads PVR (0xFF000030); **only if (PVR>>24) == 0x10 (SH-4A)** writes PMB address/data arrays (0xF6100000/0xF7100000 and +0x100) and PASCR (0xFF000070 = 0x80000000). Otherwise no-op. QEMU r2d (SH7751R) PVR = 0x04050005 (cpu.c:225) -> no-op. QEMU sh7785 (PVR 0x10300700) would take the SH-4A path and write PMB arrays (QEMU PMB model unknown -- untested).
- `init_cpuinfo`: PVR (0xFF000030, mask ~0xFF) -> cpuinfo[0]; name string "SH4"; flags 0x80000000 (| 0x40000000 if a syspage cpu-flags bit is set); cache geometry by PVR: 0x10200400/0x10200600 -> 0x400/0x400, 0x04050000 (SH7751R) -> 0x200/0x400, (PVR>>24)==0x10 -> 0x400/0x400, else 0x100/0x200 -- **never aborts on an unknown PVR**. Registers add_cache for I/D (cache_ish/cache_dsh from callout_cache_sh.o, via system_icache_idx/dcache_idx = 0xFF initially). speed = cpu_freq*0x431bde83>>50 (MHz) or sh_cpuspeed() if cpu_freq==0.
- PRR/CVR are not read by any of these.

## 7. Library facts the board `main()` depends on
- `_main` (not `main`) is entered from `_start` (cstart.o): SR=0x400000F0 (MD, IMASK=15, BL=0), FPSCR=0xC0000, stack in cstart .data (boot_args @ +0 begins with signature `ddpvbskr`, patched by mkifs, `struct bootargs_entry {size_lo,size_hi,argc,envc,shdr_addr,args[]}`; `_main` reads `shdr = *(u32*)(boot_args+4)`). Order: cpu_startup, ws_init, init_syspage_memory(ws_alloc(0x600),0x600), avoid_ram(imagefs) if shdr->imagefs_paddr, `main(argc,argv,envv)`, mdriver_hook, write_syspage_memory, smp_hook_rtn, **startnext()** (so `main` must `return`, not call startnext). startnext -> cpu_startnext: `jmp @r4` with gbr=VBR (kernel entry).
- Unresolved by the archive and required from the board: `main`, **`init_asinfo(unsigned mem)`** (called by add_ram() the first time; `mem` = as_default() = `as_add(0,0xffffffff,0,"memory",0xffff)`), `init_raminfo`, `init_intrinfo` (board names; not referenced by the lib), plus libc/libgcc (memset, strlen, __udivsi3_i4 ...) and `hwi_tag2off/hwi_off2tag/hwi_find_item` (libc `hw/sysinfo.h`).
- `add_ram(paddr start, paddr size)`: **two 32-bit args in r4,r5** (proven: `add r9,r5` after `mov r8,r4`; `as_add_containing(start,start+size-1,7,"ram","memory")`). `paddr_t` is 32-bit in this ABI; no 64-bit register pair.
- `init_system_private` (init_system_private.o): own `getopt(…,"AF:M:r:j:")`, loads imagefs bootstraps (strings "imagefs","startup","bootram","reserved","ram"), reserves memory (`-r`), `alloc_syspage_memory`, `find_top_ram`. Needs add_ram() first. Option letters A F M r j are consumed there.
- `init_hwinfo` in the library is a stub: reserves a 40-byte hwinfo section and kprintf's "Replace init_hwinfo() with a board specific version" (proven). Skeleton calls `hwi_default()` instead (untested).
- `handle_common_option` jump table (letters): **D** (dbg string ch0), **K** (ch1), **N** (hostname, typed string _CS_HOSTNAME=2), **v** (debug_flag++), **f** `cpu[,cycles[,timer]]` (get_freq: suffix k/M/G; values <1000 treated as MHz), **P** (max_cpus), **R** (reserved size), **I**, **i** (ifs2/rifs flags). `cpu_handle_common_option` returns 0 (no SH-specific options).
- print_syspage needs `print_sh_boxinfo` (defined in cpu_debug.o; present).
- Archive resolves everything else internally (mdriver_check/hook are non-null `hook_dummy` pointers set in `_main.o` .data).

## Blockers / open items
1. `init_asinfo` body is board-defined; a minimal empty body is enough for add_ram (since as_default already creates "memory"), but other consumers (hwinfo, kernel) may expect "io"/"sysram" nodes -- untested.
2. r14 semantics for eoi/GENFLAG_LOAD_LEVEL unknown until the kernel runs.
3. qtime cycles_per_sec word placement looks odd (see 4) -- watch ClockCycles()/timekeeping.
4. COMMON_OPTIONS_STRING for 6.3.2 not available; skeleton uses the letters found in the switch table.
5. mkifs/bootfile: the `-f`/`-D` options can instead be passed in the build file (`[... ] PATH=startup-... -D scif -f 120M`); cpu_freq must end up 120 MHz for QEMU.
6. Nothing here has been executed; everything is static analysis (untested on QEMU).
