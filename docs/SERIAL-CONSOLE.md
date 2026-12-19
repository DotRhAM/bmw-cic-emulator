# P2 — Serial console on the CIC High (SH7785) — findings

Date: 2026-12-18. Analysis only; nothing was run on the car.
Scratch artefacts (all in this folder): `ipl.bin` (first 64 KiB copy of fs0p0.img), `ipl.dis` (SH-4A disassembly, VMA 0x80000000), `ipl-strings.txt`, `hm.txt` (text of the SH7785 hardware manual in `third_party/rej09b0261_7785hm.pdf`).

Labels: PROVEN = read from a file/output (path given). INFERRED = follows from evidence. UNTESTED = believed, not verified on this unit. Forum claims are UNTESTED unless the firmware corroborates them.

---

## TL;DR

- CPU: **Renesas SH7785** (PROVEN). Console = **SCIF1 @ 0xFFEB0000, 57600 8N1, no flow control**, used by IPL, startup/kernel and userland `/dev/ser1` (PROVEN for IPL/startup, strongly INFERRED for /dev/ser1).
- Signal level: **3.3 V CMOS/TTL** at the CPU (PROVEN for the SH7785 I/O rail). Use a **3.3 V USB-UART**, never an RS-232 (±12 V) port. Whether the board puts a level shifter between the CPU and the access point is UNKNOWN (community says 3.3 V on the connector: UNTESTED).
- Location: **not on the Quadlock or any external connector** as far as anything shows. Community (one post, Exx CIC) places TX/RX on the **internal JTAG/debug card-edge connector** of the mainboard: TX = 5th trace from the left on the SH7785 side, RX = mirror trace on the other side, GND anywhere. => **head unit out of the car and lid off** (INFERRED/UNTESTED).
- Important firmware finding (PROVEN by disassembly, corroborated by forum): the IPL **samples RX1 at power-on; if RX is LOW it waits up to ~10 s for it to go high and then drops into an IPL CLI** (which itself times out after ~10 s and boots normally if nothing is typed). A lead that holds RX low (unpowered/backfeeding adapter, wrong pin, RS-232 idle level) changes boot behaviour.

---

## 1. Which SH-4 part, which SCIF, which pins

| Claim | Evidence | Label |
|---|---|---|
| CPU is SH7785 (SH-4A), 594 MHz | `uname`: `HB_SH7785 shle` (docs/EMULATION-AND-DEV-LOOP.md:11); syspage cpuinfo name `SH7785 (SH4A)`, 594 MHz (emu/m1-notes/sh7785-callouts.md, private/captures/syspage-20261217/syspage.txt); startup label `PL_qnx_startup-sh7785_08253A`; fs0p7 `PL_BiosGroup_sh7785_…` | PROVEN |
| IPL console is SCIF1 @ 0xFFEB0000 | IPL UART routines use literals 0xFFEB0010 (SCFSR), 0xFFEB0014 (SCFRDR), 0xFFEB000C (SCFTDR), 0xFFEB0024 (SCSPTR), 0xFFEB0000/08 (SCSMR/SCSCR): `ipl.dis` 0x80004f10–0x800050d8 | PROVEN |
| Startup/kernel debug console = SCIF1, 57600, Pclk 49.5 MHz, /16 | live syspage typed string `DBG_IF=scif.ffeb0000.57600.49500000.16` (emu/m1-notes/sh7785-callouts.md:88,126); IPL format string `DBG_IF=scif.%x.%d.%d.16` at fs0p0 0xae24 | PROVEN |
| IPL itself runs at 57600 | IPL builds the DBG_IF string from its own UART config (same struct read by its init routine 0x80004f10, baud @+20, clock @+8) | INFERRED (strong) |
| Boot script: one `devc-sersci` instance, args `… scif1` then `… scif0`, `-b57600 -c49500000/16 -e -F -H -t0,48 -r60` | analysis/boot/proc-boot-.script bytes 0x00–0x90; header `02 0d 11 05` = policy RR, prio 13, argc 17, envc 5 (single process) | PROVEN |
| `/dev/ser1` and `/dev/ser2` both owned by devc-sersci (pid 2) | private/captures/syspage-20261217/pidin-fds.txt:18-25 | PROVEN |
| `/dev/ser1` = scif1 (first port on the command line) | devc-ser* drivers number ports in argument order from 1 | INFERRED (standard QNX behaviour; not checked in the binary) |
| `scif1` → 0xFFEB0000 | devc-sersci port table at file 0xdae8: FFEA0000, FFEB0000, FFEC0000… (SH7785), alt. SH7780 table FFE00000/FFE10000 selected by PRR 0xFF000044 (emu/carfs/ifs/devc-sersci; emu/m1-notes/car-startup.md:154) | INFERRED (strong; PRR value on car not read) |
| Console streams: script does `reopen /dev/ser1` (record type 2) before the banner; procnto, slogger and most processes have fd 0-2 on /dev/ser1; `bin/login` exists live in REPLY state (waiting on the serial driver) | .script @0x1d4; pidin-fds.txt; private/captures/syspage-20261217/pidin-mem.txt:714 | PROVEN |
| Flow control off → only TX, RX, GND needed | `-F` in devc-sersci args | INFERRED (meaning of -F from QNX devc-ser docs) |
| SCIF1 pins are dedicated: pin-function table "245 SCIF1_TXD O", "246 SCIF1_RXD I", not multiplexed with MODE pins (MODE pins sit on SCIF0/3/4 pins) | hm.txt lines 4530-4546, 190163-190218 (SH7785 HW manual REJ09B0261) | PROVEN |
| SCIF0 (`/dev/ser2`) TXD is multiplexed with MODE8/FWE, SCK with MODE7-ish functions | hm.txt 190218, 5735 | PROVEN — relevance: don't drive SCIF0 pins at reset |
| BGA ball IDs | not extracted; irrelevant — 436-pin flip-chip BGA, 0.8 mm pitch (hm.txt:2526): balls are not probeable; you must find a trace/pad/connector | — |

## 2. Where SCIF1 is exposed

- **Firmware/repo:** nothing in the repo, docs, or `tools/` clones (PCM-Forge, MMI3G-Toolkit, bmw-cic-androidauto, cic-plugin-framework, BMWDoom, cicinput, miDrive) mentions a CIC UART pinout (grep for uart/serial/ttl/jtag/57600; only unrelated hits). PROVEN (negative search).
- **External connectors:** no evidence that SCIF1 is on the 40-pin Quadlock, the USB/AUX, or the OBD side. The pinouts.ru CIC Quadlock page lists no UART (https://pinouts.ru/Car-Stereo-Audi-BMW/BMW_2007-2016_CIC_Head_Un.shtml). INFERRED: not externally exposed.
- **Community (UNTESTED):** cartechnology.co.uk thread "[req] CIC JTAG pin diagram and some hints" (https://cartechnology.co.uk/showthread.php?tid=27717, 2017; page itself returned 403, quoted from search-engine extract): *"On the jtag/debug connector, there is a RS232 port with 3.3V signaling … the 5th trace from left to right is the TX line. RX line is on the corresponding trace (mirror position) on the other side of the board. GND anywhere … Putting RX line to GND while applying power to the CiC gets you in IPL prompt … tried on an Exx series CiC."* A spoolstreet thread "IPL / Serial / Telnet and SSH" (https://spoolstreet.com/threads/ipl-serial-telnet-and-ssh.9172/) reportedly shows a serial pinout image and IPL `bconf`/`hwconf` output, and another spoolstreet post mentions "serial & jtag via the edge connector on the CIC" (https://www.spoolstreet.com/threads/qnx-development-for-cic.1821/page-7). All three returned 403 to the fetch tool; content not verified.
  - Corroboration: the "RX to GND at power-on → IPL prompt" claim is **exactly** what the IPL code does (§5), and the IPL's CLI has `bconf`/`hwconf` commands (fs0p0 strings 0xade0, 0xbbf8). So these posts are describing this IPL. The physical trace position is still UNTESTED for an F-series CIC High.
- So the access point is most likely an **unpopulated card-edge (gold-finger) debug/JTAG connector on the mainboard**, i.e. internal. INFERRED.

## 3. Signal voltage

- SH7785 I/O (VDDQ) = 3.3 V: hm.txt:1620 "3.3 V (I/O)", :2542. PROVEN for the CPU pins.
- Community says the debug connector carries the UART "with 3.3V signaling". UNTESTED; consistent with a direct CPU connection.
- No evidence of an RS-232 transceiver on that path. UNKNOWN — measure before connecting (idle TX should sit at ~3.3 V; RS-232 idle would be negative).
- → Adapter: **3.3 V logic USB-UART** (FTDI FT232R/FT232H 3.3 V, CP2102, CH340 set to 3.3 V). **Not** 5 V TTL (SH7785 inputs are not documented 5 V tolerant — risk), **not** a PC RS-232 port.

## 4. Does it require removing the unit / opening the case?

Yes, on current evidence: unit out of the dash, top/bottom cover off to reach the mainboard edge connector (INFERRED from the community description; no external route found). CIC removal is a normal trim job (trim, 4 Torx screws, unplug Quadlock + fakras + MOST + LVDS). Bench power then needs the Quadlock (12 V KL30, KL31, and a wake/KL15 or MOST ring/terminator) — the unit can also be reconnected in-car with the lid off and wires led out. Bench wake requirements are UNKNOWN here.

## 5. Risk notes

1. **IPL RX-low check (PROVEN, ipl.dis):**
   - 0x80004f10 reads SCIF1 SCSPTR (0xFFEB0024) bit 0 = RxD pin level. If RxD is **low**: polls until it goes high, timeout 10000 (ms, via /1000 scaling 0x10624dd3 → ~10 s, INFERRED unit).
     - released within ~10 s → returns 1 → caller (0x80003c86/…3e1a) takes the CLI path: drains input, prints `Entering CLI, type '?' or 'help' for help`, prompt `=> ` with a 10000 timeout (0x80003e54–0x80003e60).
       - no key within the timeout → `*** WARNING: CLI timed out, try to start IFS image !!!` → normal boot.
       - any key typed → stays in CLI (INFERRED: timeout appears to apply only to the first line) → **unit will not boot until `boot` is typed or power is cycled**.
     - still low after ~10 s → `*** WARNING: RX LOW timed out, try to start IFS image !!!` → normal boot (just ~10 s late).
   - Consequence: an adapter that is **unpowered but wired** (its TX pin clamps CIC-RX low through its protection diodes), a broken/floating line with noise, or RS-232 levels can either delay boot or park it in the IPL CLI. Not a brick (power cycle recovers; nothing is written), but in-car this means a dark head unit and confused vehicle network.
   - Mitigation: plug USB (adapter powered, TX idles high) **before** powering the CIC; or connect only CIC-TX→adapter-RX + GND (listen-only) for the first boot; or put a 1 kΩ series resistor in the adapter-TX→CIC-RX line.
2. **IPL CLI contents (PROVEN, help strings in fs0p0 0xa9a8–0xdc8c):** boot, fpga, bios, scan, go, zmodem/rz, download (sendnto, to RAM), version, memtest/mt, memperf, pci, hwconf, rsupdate, qinfo, bconf, md, diag_p1j, echo, help. **No flash erase/program command exists.** Still: do not run `go`, `memtest`, `memperf -w/-W/-R` (memperf's default targets include "D-RAM and Flash"; `-W` "must be terminated by reset"), `fpga`, `zmodem`, `download`. Safe: `help`, `version`, `qinfo`, `bconf`, `hwconf`, `scan`, then `boot`. Treat any IPL CLI use as needing user go-ahead (CLAUDE §2: classify; most are EPHEMERAL, `memperf`/`go` are unknown-risk).
3. **Backfeeding:** a powered adapter connected to an unpowered CIC injects current through RX into the 3.3 V rail via protection diodes. Low risk at FTDI drive levels, but avoid leaving it like that; 1 kΩ series resistor fixes both this and (1).
4. **Wrong voltage:** 5 V TTL or RS-232 (±12 V) on an SH7785 pin can damage it. INFERRED from the 3.3 V I/O spec; no abs-max for 5 V tolerance found.
5. **BREAK on the console while running:** the startup installs debug callouts incl. `break_detect` (emu/m1-notes/sh7785-callouts.md §1.4). syspage shows `kdebug info:8abb3708 callback:00000000` (private/captures/syspage-20261217/syspage.txt:7) — null callback suggests no kernel debugger is active, so a BREAK most likely does nothing. INFERRED/UNTESTED; avoid sending BREAK anyway.
6. **Mis-identifying the trace:** shorting a JTAG/H-UDI line (TRST/TMS/TCK, or the NMI/reset lines on the same edge connector) to GND can halt or reset the CPU. Identify TX by measurement (below) before attaching RX.
7. **Login session:** typing at the login prompt is EPHEMERAL. Everything done from the shell then follows CLAUDE.md like telnet (same root account; the console is not a way around the rules). Console output is shared with procnto/slogger/starter stdout (`-vvv`), so expect noise.

## 6. Shopping list and procedure

Shopping/attachment list:
- 3.3 V USB-UART adapter (FTDI FT232RL/FT232H with a 3.3 V jumper, or CP2102). Must be 3.3 V logic.
- Pogo pins or a fine-pitch test clip / thin wire (30 AWG kynar) + small solder iron, or a card-edge socket matching the debug finger pitch (pitch UNKNOWN — measure).
- 1 kΩ resistor for the adapter-TX → CIC-RX line.
- Multimeter (ideally a cheap logic analyser, e.g. 8-ch 24 MHz, to find TX at boot).
- Kapton tape, Torx bits/trim tools for CIC removal.
- Terminal: `screen /dev/tty.usbserial-XXXX 57600` or `picocom -b 57600 --flow n /dev/tty.usbserial-XXXX` (8N1).

Procedure (owner, with the unit out or lid off):
1. Remove the CIC; take the cover off the side giving access to the mainboard edge/debug connector (the unpopulated gold-finger strip). Photograph the board first.
2. With the CIC **powered and booting**, probe the edge-connector traces with the logic analyser/multimeter: TX is the trace that idles at ~3.3 V and toggles during the first seconds after power-on (IPL banner `IPL: … / QNX 6.3.0`, `BMW L6 B001`, then later `Welcome QNX6.3 - Harman/Becker BMW L6`). Community hint: 5th trace from the left on the SH7785 side. Logic-analyser decode at 57600 8N1 confirms it.
3. RX = the mirror-position trace on the other side (community). Verify it idles high (~3.3 V) and is **not** connected to GND.
4. Power the CIC off. Attach: CIC-TX → adapter-RX; GND → adapter GND. **Leave RX unconnected for the first boot (listen-only).**
5. Plug the adapter into the Mac (so it is powered), open the terminal at 57600 8N1, no flow control. Power the CIC on.
6. Expected output, in order (PROVEN strings, exact formatting UNTESTED):
   - IPL: `IPL: … / QNX 6.3.0 BMW L6 B001 [...]`, `RAM: %d MB (probed, DBCONF=…)`, IFS lines (`** @…: IFS [vers.…`, `APPLICATION`, `starting image @…`), possibly `*** Watchdog enabled!`.
   - Startup/kernel (startup runs with `-v`): startup verbose text.
   - Boot script: `-------------------------------------` / `Welcome QNX6.3 - Harman/Becker BMW L6` / `STARTING OptMain BOOT SCRIPT` / `-------------------------------------`, then starter `-vvv` messages, `pidin` output, then `login:` (QNX 6.3 login prompt).
7. Once TX is confirmed, power off, add adapter-TX → 1 kΩ → CIC-RX, adapter already powered, power on. Press Enter after boot → `login:`. Credentials: same root account as telnet (see FINDINGS.md; not reproduced here).
8. Never power the CIC with the adapter unpowered but wired to RX (see §5.1).

## 7. Unknowns and cheapest resolution

| Unknown | Cheapest way to resolve |
|---|---|
| Exact location/pitch of the debug edge connector on the F-series CIC High board, and which finger is TX/RX | Open the unit, photograph, probe with logic analyser during boot (TX), continuity from candidate RX finger toward the SH7785 area/series resistors. Alternatively obtain the spoolstreet/cartechnology images by a logged-in browser (403 to tools). |
| Level shifting/series parts between CPU and the connector (3.3 V assumed) | Multimeter on TX idle level (expect ~3.3 V; negative ⇒ RS-232 transceiver present) |
| `/dev/ser1` really = scif1 (0xFFEB0000) | Read-only on car (telnet, READ-ONLY class): `pidin -p devc-sersci mem` / `pidin syspage` won't show it directly; simplest: with a lead attached, `echo hello > /dev/ser1` from telnet (EPHEMERAL) and see it on the lead; or read PRR via a reviewed read-only probe. Practically resolved the moment the login prompt appears. |
| IPL CLI timeout semantics (10000 = 10 s? per keystroke?) | Disassemble 0x80001618 (readline) — static, free; or observe on bench |
| Whether the IPL prints its banner before the RX-low check (i.e. whether a listen-only lead sees output from t=0) | Static: trace 0x80003c24 order (init at 0x80004f10 happens before the banner, INFERRED) — free |
| Bench power/wake requirements for a CIC out of the car | Wiring diagram for the Quadlock (KL30/KL31/KL15-wake), or do the work in-car with wires led out |
| Whether a hardware watchdog resets the unit if parked in the IPL CLI | IPL prints `*** Watchdog enabled!` (0xd1b4) and its getc loop calls a config callback (likely kick): static analysis of 0x80005028/@(32,cfg) — free |
| BREAK → kernel debugger | Avoid; static check of procnto kdebug presence if needed |

---

## 8. Addendum (parent's follow-up questions)

### 8.1 Firmware proof the CPU is SH7785 (all PROVEN unless marked)
- IPL fs0p0: chip-identification strings `SH7785 (>= 5th cut, clk mode 16, 4xDDR)` etc. at 0xb22c–0xb500, and `rsupdate - … workaround for SH7785 limitation #48` at 0xd0fc (ipl-strings.txt).
- IPL UART code hard-codes SCIF1 = H'FFEB0000 (SCSMR/SCSCR/SCFTDR/SCFSR/SCFRDR/SCSPTR at +0/+8/+0xC/+0x10/+0x14/+0x24): ipl.dis 0x80004f10–0x800050d8. These offsets match the SH7785 SCIF FIFO-data register layout and the manual's SCIF1 base (parent-supplied 7785.txt 47491-47633).
- Startup `startup-sh7785`, `PLABEL=PL_qnx_startup-sh7785_08253A`; live syspage cpuinfo `SH7785 (SH4A)` 594 MHz, `DBG_IF=scif.ffeb0000.57600.49500000.16` (emu/m1-notes/car-startup.md, sh7785-callouts.md); `uname` `HB_SH7785`; devc-sersci contains the SH7785 table FFEA0000…FFEF0000.
- Pck check: manual Table 15.3/15.4 (7785.txt ~34455-34500): in clock modes 0, 2, 16, 18 the ratio Ick:Pck = 12 (×36/×3 or ×18/×3/2). 594 MHz / 12 = **49.5 MHz exactly = devc-sersci `-c49500000/16`**. With mode 16 (the IPL names "clk mode 16") this means a 33 MHz input clock (×18 = 594, ×3/2 = 49.5). Arithmetic PROVEN; "mode 16 / 33 MHz EXTAL" INFERRED.
- Baud check: BRR = 49.5e6/(32×57600) − 1 = 25.85 → 26 → actual 57,292 bd, error −0.53 % (fine for any adapter). Arithmetic.

### 8.2 Manual electrical characteristics for SCIF pins (PROVEN, 7785.txt)
- Absolute max (Table 32.1, line ~72258): Vin (3.3 V type) = −0.3 to VDDQ+0.3 V; "The LSI may be permanently damaged if the maximum ratings are exceeded." → **not 5 V tolerant; ~3.6–3.9 V is the ceiling.** No 5 V-tolerance statement exists for these pins (grep "tolerant": no hits relating to I/O).
- DC (line ~72334): "Other input pins" VIH 2.0 V min … VDDQ+0.3 max, VIL max VDDQ×0.2 (≈0.66 V). A 3.3 V adapter's TX satisfies this; a 5 V TTL adapter violates abs-max; RS-232 (±3…±15 V) violates both rails.
- After reset SCIF1 pins are port H GPIO until the IPL selects the SCIF function (parent-supplied 7785.txt 2157-2161, 63509-63511). Consequence: the IPL's RxD-level read goes through SCSPTR after it configures the port (INFERRED); a pull state on PH6 before that is board-defined.

### 8.3 Where SCIF1 leaves the CPU / anything changing the voltage
- Repo and tools/ clones: nothing (PROVEN negative grep).
- Community (UNTESTED, single source, Exx CIC): internal "jtag/debug" card-edge connector, "RS232 port with 3.3V signaling" (i.e. UART protocol at 3.3 V logic, not RS-232 levels), TX = 5th trace from left on the SH7785 side, RX = mirror trace on the reverse side, GND anywhere. Corroborated indirectly: its "RX to GND at power-on → IPL prompt" matches the disassembled IPL logic exactly.
- No source shows an RS-232 transceiver (MAX3232-class) or level shifter on that path; the phrase "3.3V signaling" argues against one. On-board series resistors are likely but UNKNOWN. → Verify by measuring idle TX on the candidate finger: ~3.3 V ⇒ direct TTL; negative idle ⇒ transceiver present (then use an RS-232 adapter instead).
- No evidence of SCIF1 on any external connector (Quadlock/USB/AUX/OBD). INFERRED: internal only.
