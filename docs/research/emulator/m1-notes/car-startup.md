# Car startup program analysis (static, read-only)

Scope: what the car's real `startup-*` program and IPL configure, so our own QEMU startup can reproduce what `procnto-instr` relies on.
Evidence labels: **proven** = reproduced from a file/disassembly in this session; **inferred** = follows from evidence; **untested** = believed, not verified. Nothing here was run on the car. Scratch: `$TMPDIR/opencode/m1-startup/` (disassemblies `startup.dis`, `ipl.dis`, `pn.dis`, `dsci.dis`; extracted IFS in `x2/`).

Method: `dumpifs-linux` (x86-64, in Docker) decompressed/extracted `fs0p2.img`; GNU `sh4-linux-gnu-objdump -m sh4a` for disassembly. Addresses are P1 virtual (0x88xxxxxx = phys 0x08xxxxxx) unless noted.

## 1. Structure of fs0p0 and fs0p2

### fs0p2.img (75 MiB partition) = the root IFS that actually boots (proven for content, inferred for "is what booted")

Startup header at file offset 0x0 (proven, parsed from bytes):

| Field | Value | Note |
|---|---|---|
| signature / version | 0x00ff7eeb / 1 | |
| flags1 | 0x09 | bit0 VIRTUAL, bits 2-4 = 0x08 = **LZO** (not UCL/ZLIB). Little-endian. |
| flags2 | 0 | |
| header_size | 0x100 | |
| machine | 0x2a (EM_SH) | |
| startup_vaddr | 0x880138e0 | entry in startup (see 2.1) |
| paddr_bias | 0x80000000 | (dumpifs prints a sign-extended garbage value; raw bytes are 0x80000000) |
| image_paddr / ram_paddr | 0x08010000 / 0x08010000 | **phys 0x08xxxxxx, not 0x0C000000** |
| ram_size | 0x00a77f60 | startup+uncompressed IFS footprint (~10.9 MB) |
| startup_size | 0x0000d108 | never compressed: header(0x100)+startup(0xd008) |
| stored_size | 0x004a3904 | compressed image on flash ~4.86 MB |
| imagefs_paddr | 0 (set by IPL at run time) | |
| imagefs_size | 0x00a6ae58 | uncompressed IFS 10,923,608 bytes |
| preboot_size / zero0 | 0 / 0 | |

IFS body: LZO-compressed from file offset 0xd108 (64 KiB chunks). Decompressed ok -> 10,923,608 bytes; 207 directory entries. Image header mountpoint `/`, flags 0x4, script ino 3, boot ino 0xE0000002 (= `proc/boot/procnto-instr`).

Key entries (offsets within decompressed IFS from dumpifs): `proc/boot/procnto-instr` @0xf000 (413,696 B), `proc/boot/.script` @0x822cc (0xb64 = 2,916 B), `proc/boot/libc.so.2` @0x86000, `proc/boot/devc-sersci` @0xed000, `usr/bin/pci-sh7785`, `usr/bin/dev-sysregs`, `usr/bin/dev-ipc`, `usr/bin/dev-mlb`, `sbin/devf-generic`, `sbin/io-display`, `lib/dll/devg-carmine.so`, `usr/HBproject/CicHighEceUsaRoot`, etc. The startup program is the unnamed `startup.*` entry (file offset 0x100, 0xd008 bytes).

Comparison against the live unit's `proc_boot/boot/` (proven by md5/cmp):
- `.script`: byte-identical. `devc-sersci`, `libc.so.2`, `server.cfg`: md5-identical to IFS copies.
- `procnto-instr`: same size; 3,740 bytes differ starting at file offset 389,133 (in the RW data segment, 0x00 vs 0xFF patterns) = runtime-modified `.data` of the running kernel image. Text segment identical. **Conclusion (inferred): fs0p2 is what the unit booted.**
- `pci-l6_B001.cfg` is not a boot-IFS file from dumpifs' list (comes from the HBPersistence/`proc/boot` area at run time; not checked further).

### fs0p0.img (1.75 MiB) = IPL ("BIOS loader"), NOT a startup/IFS (proven)

- No startup header and no IFS in fs0p0. The six `eb7e ff00` byte matches at 0x3570-0x57a4 are literal-pool constants (0xff7eeb) inside IPL code that checks for the signature.
- Layout: 0x0000-~0xe300 = Harman/QNX IPL code (+ CLI: `boot`, `fpga`, `bios`, `scan`, `go`, `zmodem`, `memtest`, `memperf`, `pci`, `hwconf`, `rsupdate`, `qinfo`, `bconf` ...); 0x40000-0xf0000 and 0x100000-0x1b0000 = two copies of FPGA datasets (tags `.HGN/.HDG/.FDL/.FDR`); rest 0xFF/0x00.
- IPL build strings: `PL_qnx_ipl-l6_B001_08253A`, QNX label `RL_qnx_os_630SP2_PSP10_08235A`, built 2008-06-18, gcc 3.4.4, CPU=sh. Contains zlib inflate 1.1.4 and LZO decompression ("BIOS: LZO uncompression to 0x%x").
- IPL searches flash for IFS (`scan`), validates signature 0x00ff7eeb and Harman `.HDG` tag, prints `RAM: %d MB (probed, DBCONF=%x)` (probes DDR size from DBSC2 `0xFE800020`).

## 2. The startup program

### 2.1 Identity and layout (proven)

Strings at startup VA 0x8801a0b8..: `PLABEL=PL_qnx_startup-sh7785_08253A`, `DATE=2008/06/18_08-27-27_UTC`, `QNX_LABEL=RL_qnx_os_630SP2_PSP10_08204A`, gcc 3.4.4. Name string `startup-sh7785` at 0x8801c038. File = fs0p2 offset 0x100; startup.bin VA = 0x88010100 + offset.

Startup command line, embedded at 0x8801c030 (size 0x2c, argc 4, envc 0): **`startup-sh7785 -v -n84M -Nl6target`**. getopt string at 0x88019fd4: `AD:F:f:I:i:K:M:N:P:R:S:vr:j:m:n:`. No further bootargs entry follows it (zero bytes at 0x8801c05c..) so procnto appears to get **no args and no env from mkifs** (inferred).

Entry `startup_vaddr` 0x880138e0 (proven by disassembly): saves regs in bank1, sets `SR=0x400000f0` (MD=1, IMASK=0xF, BL=0, RB=0), calls 0x88019390 (r4=0xc0000, BSS/stack init), sets `sp=0x8801cc40` and jumps to `main` @0x88012760.

Start-of-image code at 0x88010108: callout blobs. First blob (0x8801010c) does `CCR(0xFF00001C) |= 0x800` executed from P2 (0xA0000000|addr) = instruction-cache invalidate callout.

### 2.2 main flow (proven order, from 0x88012020 and 0x8801226x)

1. Parse options; print `Startup: [DATE=.. USER=.. HOST=..]`.
2. 0x880126a0: **chip check** – reads PVR (0xFF000030) and PRR (0xFF000044), matches a 20-byte-stride table at 0x8801a2a4. If entry flag set: prints "Device has limitations (#48)", requires `0xFFCC0004 & 0xE0 == 0xE0` else spins ("Workaround not enabled by IPL"), writes `0xA5000000` to `0xFFCC0004` (SH7785 watchdog) and prints "Watchdog disabled". (This is SH7785 erratum #48; IPL has the matching `rsupdate` command.)
3. 0x88011de0 **init_raminfo**, 0x88011f00 flash info (details 2.3).
4. If `startup_header.flags1 & 1` (VIRTUAL; true for this image) call **0x88011ac0: `PASCR(0xFF000070) = 0x80000000`** (SE=1, 32-bit address-extended mode). Else this call is skipped.
5. 0x880119a0 init_intrinfo/INTC, 0x88011b20 init_qtime (TMU), 0x88014760, 0x88011840 (init_cpuinfo), 0x88011980 (add section), then 0x88014780, 0x88014080 (callout/cache sections), `Timer not running` self test at 0x88014460 (spins on TCNT1).
6. Loads procnto (bootable exec, "Found procnto Elf header"), builds syspage, jumps ("Starting next program at v%l").

### 2.3 RAM (what is proven, what is not)

| Item | Value | Label |
|---|---|---|
| RAM source | IPL-supplied startup-info records, type 0x8004 (type 0 = RAM, type 1 = flash); lookup at 0x88016bc0. Fallback if no record: `add_ram([0x8801c000]=0x08000000, [0x8801cd70])` when `-r`-style size var is set. | proven (code) |
| Default RAM base constant | **0x08000000** (data word at 0x8801c000) | proven |
| Image / kernel physical placement | image_paddr 0x08010000; procnto PT_LOAD paddr **0x08020000** (text, vaddr 0x88020000), 0x0807e000 (data, vaddr 0x8807e000) | proven (ELF phdrs) |
| Total RAM size | **unknown** from static artifacts. IPL probes it at boot (DBSC2 `DBCONF`). Lower bound: `-n84M` carves an 84 MB "nvram" region and startup errors if NVRAM > available RAM, so RAM > 84 MiB. | proven bound / size untested |
| 29-bit handling | `add_ram` (0x88011ce0) splits/rejects RAM beyond 29-bit space: message "bogus amount of RAM in 29-bit mode addr space!"; constants 0x1fffffff / 0x10000000 / 0x50000000 | proven (strings+pool) |
| NVRAM | `-n84M`: "NVRAM: %d MB @0x%x" carved from RAM top as type "nvram" (matches `/dev/nvram` dir on unit) | inferred |
| asinfo names | `memory`, `imagefs`, `startup`, `bootram`, `sysram`, `reserved` (strings) | proven |

Recommended car query (READ-ONLY, run by parent): `pidin syspage=asinfo` and `pidin info`.

### 2.4 Address mode: 32-bit extended / PMB (proven for IPL and startup; kernel inferred)

- IPL (fs0p0 file offset 0x9c0-0xa00, VA 0x80000000+off): reads PASCR; if SE not set, programs **PMB[0]**: addr array 0xF6100000 = 0x80000100 (VPN 0x80000000, V), data array 0xF7100000 = 0x198 (PPN 0, 512 MB, V, **cached**); **PMB[1]**: 0xF6100100 = 0xA0000100, 0xF7100100 = 0x190 (VPN 0xA0000000 -> PPN 0, 512 MB, **uncached**); then writes PASCR with SE. Net effect: P1/P2 map to phys 0x00000000-0x1FFFFFFF exactly as in 29-bit mode.
- Startup re-writes `PASCR = 0x80000000` (VIRTUAL image). Startup contains **no** PMB-array literals (0xF6100000/0xF7100000 absent) and no MMUCR (0xFF000010) literal.
- procnto-instr: literal scan finds no PASCR (0xFF000070) and no PMB-array addresses (kernel does not touch them; literals built by shifts not excluded). It does touch MMUCR (0xFF000010), CCR (0xFF00001C), PVR (0xFF000030), TMU (0xFFD80000..18).
- ELF flag of procnto is `0x9` = **plain `sh4`** (not sh4a); PT_LOADs are in P1 (0x88020000), i.e. physical = vaddr - 0x80000000 (29-bit semantics preserved by the PMB entries).
- procnto CPU gate (0x8803dbe4-0x8803dcc0, proven): accepts PVR&0xFFFFFF00 in {0x04050100, 0x04020500, 0x04020400, 0x04020600, 0x04050000, 0x04100000, 0x04110000, 0x10200400, 0x10200600, 0x10200a00} **or any PVR with family byte 0x10** (SH-4A); otherwise prints "Unsupported CPU Version (PVR=0x%x)". SH7785 PVR table in the IPL: 0x1030xx00 with PRR 0x2xx (family 0x10 -> accepted). QEMU's sh7785 must return a PVR with top byte 0x10 (untested).

### 2.5 CPU info / syspage flags (init_cpuinfo @0x88011840, proven)

- `cpuinfo.cpu = PVR & 0xFF00`-style value stored at +0 (reads 0xFF000030, masks 0xFF00).
- `cpuinfo.flags` (+8) = **0x80000000 (CPU_FLAG_FPU)**; `|= 0x40000000 (CPU_FLAG_MMU)` iff startup_header.flags1 bit0 (VIRTUAL; set here) => **0xC0000000**. (SDK `sys/syspage.h:296-297`.) No SH-4A/32-bit/movli flag exists in the SDK's flag set; none is written.
- `cpuinfo.speed` = [0x8801cef8] (cpu Hz from IPL record, default **594,000,000** = 0x2367b880) / 1e6 -> MHz (via 0x431bde83 reciprocal); stored @+4.
- Cache: if `CCR(0xFF00001C) & 1` (OCE) set, adds cacheattr via 0x88011800 (CCR write from P2) / 0x88014460. Cache attr tables at 0x88019d68..0x88019e00 (3 entries, control callouts at 0x8801026c, 0x88010e18, 0x880111e8 and neighbours); sizes/line counts not decoded. Callouts manipulate CCR only (ICI/OCI/OCE/ICE style) - untested as to exact bit patterns.
- `sh_syspage_entry.flags` / PERMANENT_MAP and `hwinfo`: no hwinfo devices identified (strings only for the generic hwinfo section printer); not exhaustively verified.

### 2.6 Timer / qtime (init_qtime @0x88011b20, proven registers, inferred roles)

SH7750-style TMU at **0xFFD80000** (same base as QEMU). Writes: TSTR(0xFFD80004) clear bit1, TCR1(0xFFD8001C)=0, TCOR1(0xFFD80014)=0xFFFFFFFF, TSTR bit1 set (**TMU1 free-running down-counter**, read via TCNT1 0xFFD80018 as the clock-cycles source; callouts at 0x88011ae0/0x88011b00); TCR0(0xFFD80010)=0x20 (UNIE, TPSC=0 -> Pclk/4) with TSTR bit0 cleared (**TMU0 = system tick**, started later by the kernel's clock callout). Tick rate = Pclk/4. Pclk = 49.5 MHz (from devc-sersci `-c49500000/16` and CPU 594 MHz / 12). If no IPL record: derives from FRQCR (0xFFC80000) mode field. qtime stores scale -15 and a word 0x200c at qtime+52 (meaning not decoded).

### 2.7 Interrupt controller (init_intrinfo @0x880119a0, proven writes, inferred names)

Two blocks are initialised (names from SH7785 HW manual, from memory: inferred):
- **INTC2 at 0xFFD40000**: zero 0xFFD40000/04/08/0C (priority regs), 0xFFD40014/18/1C, 0xFFD40010 (cleared then = 0x1A1A00), 0xFFD4003C = 0xFFFFFFFF, mask regs 0xFFD40080 = 0xFFFFFFFF, 0xFFD40084 = 0xFFFE0000.
- **Legacy INTC at 0xFFD00000** (ICR0): ICR0 |= 0x400000; 0xFFD00010 = 0x61111111; 0xFFD0001C = 0xAAAA0000; 0xFFD00044 = 0xFF000000; 0xFFD00048 = 0xFF000000; 0xFFD00068 = 0x80000000.
- **Harman FPGA** interrupt mask 0xFD000018 = 0xFFFFFFFF (also in IPL at 0x3670/0x3f5c).
- Bits cleared (bit 2) in a 0xFC80802C/3C/4C/5C/7C/8C... register block (SH7785 GPIO/INT2-style; role not identified).
- Interrupt mask/unmask/config callouts at ~0x88010e18-0x88011100 and 0x880111e8-0x880112c0 use INTC2 0xFFD40080/84, 0xFFD00068, 0xFFD00044/48, FPGA 0xFD000018, 0xFFD00024; they read `INTEVT` at 0xFF000028.
So the car uses **SH7785 INTC2 (0xFFD40000)** plus FPGA-cascaded sources, not the pure SH7750 INTC.

### 2.8 Debug / console serial callout (proven strings, inferred selection)

- Startup debug device table (0x88019f6c / 0x88019fac): type `scif`, defaults `0xFFE00000.115200.1843200.16` (and a second entry string `0xFFEB0000.115200.1843200.16`; two table entries exist). Format `addr.baud.clock.divisor`.
- The IPL builds `DBG_IF=scif.<addr>.<baud>.<clk>.16` with addr **0xFFEB0000 (SCIF1)** (IPL VA 0x13c8, UART code 0x5010-0x50d8 on 0xFFEB0010/14) and the startup looks up the string `DBG_IF=` (0x8801c004) in the IPL string records. So the effective startup console is likely **SCIF1 @ 0xFFEB0000** (inferred; baud/clock are runtime values, not static).
- Startup debug callouts: display_char 0x880116e0, poll 0x880101a8, break 0x880101fc, parse 0x88010234, init 0x88011560 (proven pointers).

### 2.9 Arguments passed to procnto

No `-v/-F/-P` etc. found: the mkifs bootargs area after the startup entry is empty (inferred). procnto is launched from the image header boot_ino 0xE0000002.

## 3. Strings indicating CPU-variant handling and build info

| String / datum | Where | Meaning |
|---|---|---|
| `startup-sh7785` / `PL_qnx_startup-sh7785_08253A` | startup 0x8801c038 / 0x8801a0b8 | SH7785-specific startup |
| `Unsupported CPU Version (PVR=0x%x)` | procnto 0x8807c940 (file 0x5d940) | PVR gate, see 2.4 |
| `QNX Version %s Release %s` | procnto | |
| `uname` on unit: `QNX front 6.3.2 2009/10/30-15:33:18EDT HB_SH7785 shle` | dump info/system.txt | kernel build 6.3.2 (startup/IPL are 6.3.0SP2 PSP10 era, 2008) |
| `SH7785 (>=5th cut, clk mode 16/20, 2xDDR/4xDDR)`, `SH7780 ... clk mode 1/12` | IPL 0xb22c.. tables | CPU cut/clock-mode table (FRQCR 0x122524f8 / 0x133735fa); SH7785 PVR 0x1030xx00, PRR 0x2xx |
| `SH7785 limitation #48 ... rsupdate` | IPL 0xd0fc, startup 0x8801a330 | read-shifter erratum workaround + WDT |
| `bogus amount of RAM ... in 29-bit mode` | startup 0x88019e84 | 29-bit vs 32-bit mode awareness |
| `procnto` strings for `PMB`, `32bit`, `SH4A`, `7785` | **none found** | kernel has no SH7785-specific strings |
| devc-sersci: `sh7760scif#`, `sh7780scif#`, `scif#` | devc-sersci | port tables: SH7780 0xFFE00000/0xFFE10000; SH7785 0xFFEA0000..0xFFEF0000 (6 ports, table at file 0xdae8) |

procnto-instr is an instrumented kernel (`-instr`, "INSTR: dropped %d events!").

## 4. `proc_boot/.script` (binary mkifs script; identical to IFS copy; decoded per `sys/image.h`)

Common env for exec entries: `PATH=/proc/boot:/bin:/sbin:/usr/sbin:/usr/bin:/usr/Hmi/bin:/mnt/EFS_RO/{bin,sbin,usr/bin,opt/bin,usr/sbin}`, `LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib:/usr/Hmi/otf:/mnt/EFS_RO/{Hmi/lib,lib/dll,usr/lib}`, `SYSNAME=nto`, `TERM=vt100`, `MALLOC_MMAP_NOZERO=1`; the last four entries add `HOME=/home/root`.

| # | Command | Sched | Args | Class |
|---|---|---|---|---|
| 1 | `/proc/boot/devc-sersci` (flags BACKGROUND+SCHED_SET) | RR prio 13 | `-e -F -H -t0,48 -r60 -b57600 -c49500000/16 scif1` then `-e -F -H -t0,48 -r60 -b57600 -c49500000/16 scif0` (two ports, one instance) | plain QNX driver but SH7785 port addresses; **57600 baud, Pclk 49.5 MHz, no explicit irq** |
| 2 | reopen `/dev/ser1` (wait up to 50 x 100 ms) | | | QNX |
| 3-6 | display_msg banner: `Welcome QNX6.3 - Harman/Becker BMW L6`, `STARTING OptMain BOOT SCRIPT` | | | cosmetic |
| 7 | `/usr/bin/slogger -s128` | RR 12 | | plain QNX |
| 8 | `/usr/bin/srv-starter-QNX -c /etc/starter.cfg -vvv -g -u` | RR 30 | | **Harman/BMW** (starts all other services incl. pci-sh7785, dev-sysregs, devf-generic, CicHighEceUsaRoot per `starter.cfg`) |
| 9 | `/bin/login` (flags SESSION) | | | plain QNX |
| 10 | `/usr/bin/pidin` | | | plain QNX |
| 11 | `/usr/bin/pidin syspage` | | | plain QNX (its console output on `/dev/ser1` is not in the dump) |
| 12 | `/bin/sloginfo` | | | plain QNX |

devc-sersci vs SCIF address: for `scifN` the driver reads a chip-ID register (`0xFF000044`, `(val>>8)&0xF`): value 1 or 9 -> SH7780-style table (FFE10000/FFE00000), **otherwise the SH7785 table (0xFFEA0000 + N*0x10000)**. With the IPL using FFEB0000, **`scif1` = 0xFFEB0000 and `scif0` = 0xFFEA0000 (inferred, not run on car)**. So the answer to "does it address the SH7785 address?": yes (inferred), and not 0xFFE80000.

The Harman-hardware services (srv-starter-QNX children: pci-sh7785 + `pci-l6_B001.cfg` setirq lines, dev-sysregs, dev-spi/ssi-hbfpga, devb-eide-hbfpga, deva-ctrl-hb_fpga.so, dev-ipc/mlb/videoctrl/videowatchdog, devg-carmine.so) are launched by starter.cfg, not by the boot script.

## 5. What our QEMU startup must replicate (checklist)

1. **RAM at phys 0x08000000..**: procnto is linked at P1 0x88020000 / paddr 0x08020000 (non-relocatable) and P1 maps fixed to phys-0x80000000. RAM must exist at 0x08020000-0x0807e000+0x5f98 (kernel image ~0x6000 past data) plus heap. Image header used 0x08010000 base. Size: choose >= 128 MiB for our experiments; car size is unknown (> 84 MiB). Do not pass `-n84M` unless RAM >> 84 MiB.
2. **Address mode**: stay in effective 29-bit/P1-P2 semantics. Real unit sets PASCR.SE=1 with PMB[0/1] identity 512 MB (IPL) so behaviour == 29-bit. Our startup can skip PASCR/PMB entirely if QEMU lacks them (untested) - procnto does not touch them.
3. **cpuinfo flags**: set `CPU_FLAG_FPU|CPU_FLAG_MMU` = 0xC0000000 (build the image with the same VIRTUAL flags1=0x09-style flag, or set directly); cpu speed ~594 MHz; PVR must be SH-4A family (top byte 0x10).
4. **Timer**: TMU0 at 0xFFD80000 as tick (TCR0=0x20, Pclk/4), TMU1 free-running (TCOR1=0xFFFFFFFF, TCNT1 0xFFD80018) as clock-cycles source; consistent timer_rate = Pclk/4 with Pclk matching QEMU's TMU base clock (car 49.5 MHz).
5. **INTC**: provide `intrinfo` with mask/unmask/config callouts; reading INTEVT 0xFF000028. Car uses INTC2 (0xFFD40000) + legacy ICR (0xFFD00000) + FPGA cascade at 0xFD000018; our callouts must target QEMU's actual INTC (SH7750 IPR at 0xFFD00004.., ICR 0xFFD00000).
6. **Console**: debug callouts on a QEMU SCIF (r2d: 0xFFE80000). For userland `devc-sersci scif0/scif1` the car expects 0xFFEA0000/0xFFEB0000 (57600 baud, Pclk 49.5 MHz): either alias a SCIF there in QEMU or substitute args/skip devc-sersci.
7. **Cache**: callouts write CCR (0xFF00001C) only; QEMU's SH4 CCR is accepted; keep cache attr consistent with sizes (car: not decoded; use SH7785 32 KiB I/32 KiB D as SH-4A default - untested).
8. **syspage sections to create**: `system_private`, `qtime`, `callout`, `cpuinfo`, `cacheattr`, `meminfo`, `asinfo` (memory, imagefs, startup, bootram, sysram), `hwinfo`(empty), `typed_strings`, `strings`, `intrinfo`, `pminfo`, `mdriver`, `boxinfo` (names from startup strings).
9. **procnto args**: none (inferred); boot ino from image header; use `PATH/LD_LIBRARY_PATH` env as in script when starting userland.
10. **Boot script**: reuse `.script` semantics (devc-sersci, slogger, srv-starter-QNX, login...). For emulation, drop/replace srv-starter-QNX children (all Harman FPGA/PCI/Carmine services) with stubs.
11. Optional parity: emulate WDT write 0xFFCC0004 and FRQCR 0xFFC80000/PVR/PRR reads (PRR top bits matter for devc-sersci port selection).

## 6. Mismatches with QEMU `r2d` (`-cpu sh7785`)

| Area | Car | QEMU r2d | Impact |
|---|---|---|---|
| RAM base | phys **0x08000000** (kernel paddr 0x08020000) | 0x0C000000, 64 MiB | **Blocking**: procnto-instr cannot be relocated; need RAM (or alias) at 0x08000000. |
| RAM size | > 84 MiB, unknown | 64 MiB fixed (`SDRAM_SIZE`) | Need larger machine memory. |
| Console SCIF | SCIF1 0xFFEB0000 (IPL/startup), devc-sersci scif1/scif0 = FFEB/FFEA0000 (inferred) | SCIF 0xFFE80000 | Startup callouts can use 0xFFE80000; userland devc-sersci addresses differ. |
| Interrupt controller | SH7785 INTC2 @0xFFD40000 + ICR @0xFFD00000 + FPGA @0xFD000018 | SH7750 INTC @0xFFD00000 only | Our own intr callouts required; INTC2 absent. |
| Timer | TMU @0xFFD80000, Pclk 49.5 MHz | TMU @0xFFD80000 (SH7750 model) | Compatible; confirm clock rates. |
| PASCR/PMB | IPL programs PMB, startup writes PASCR | not modelled (untested) | Skip in our startup. |
| CPU variant | SH7785 (SH-4A), PVR 0x1030xx00, procnto built `sh4` | `-cpu sh7785` available | Family gate passes if PVR top byte 0x10 (untested). |
| Watchdog | 0xFFCC0000/4 | SH7750 WDT 0xFFC00008 | Skip WDT workaround. |
| CPG/PCI/FPGA/DBSC | FRQCR 0xFFC80000, FPGA 0xFD000000, DBSC2 0xFE800000, PCI | none (r2d has SM501/PCI R2D) | Not needed by procnto itself; needed by Harman services only. |
| Image load | IPL decompresses LZO IFS to 0x08010000 and jumps to startup_vaddr | `-kernel` raw binary at 0x0c800000, entry 0xac800000 | We write our own boot glue and place startup/IFS at the new RAM base. |

## 7. Open items (untested)

- Exact RAM size/layout the IPL passes (0x8004 records): run read-only on car `pidin syspage=asinfo`, `pidin syspage=qtime`, `pidin syspage=cpuinfo`, `pidin syspage=intrinfo`, `pidin syspage=callout`, `pidin info`.
- Whether `scif0/scif1` really resolve to FFEA0000/FFEB0000 (needs PRR value: `in32(0xFF000044)` read via a read-only probe, or `pidin -p devc-sersci mem`).
- Interrupt number mapping (`intrinfo`) and qtime `intr`/word 0x200c: decode after the `pidin syspage` output is captured.
