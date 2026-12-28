# CIC (BMW L6) — Vehicle-Network / Inter-ECU Layer

> **Provenance:** §0 is the analyst's answer to a follow-up question, written against the subagent report below. The remainder is the **verbatim** output of a read-only analysis subagent (`ses_d84799766ffe7Ov7ZMGYkpfyKT`), dispatched 2026-12-15.
> **Scope:** read-only over `/Users/isaacrivas10/Personal/bmw/private/dumps/`. Nothing in `private/dumps/` was written, moved, chmod'ed or executed.
> **Companion:** see `CIC-DUMP-FORENSIC-REVIEW.md` for inventory, ELF/SONAME tables, dependency graphs, build provenance and the boot chain.

---

## 0. Clarification — "connected via enet, same as OBD2?" (analyst note, not subagent output)

**Short answer: no.** Three different networks are being conflated. Only one of them is the CIC's link to the car.

| what | what it actually is | reaches the CIC? |
|---|---|---|
| **`en6`** | **Not Ethernet.** It is `devn-mlb.so` — the MOST/MLB driver — registering into `io-net` as a pseudo-NIC. MTU 1008, synthetic MAC `00:00:00:00:01:00`, flag `SIMPLEX`, owns a `/16` route. IP is just the transport for MOST FBlock traffic (the `mostoverip` / MoIP service). | **Yes — this *is* the vehicle link** |
| **`en0`** | **Real Ethernet** (Micrel KSZ8841), MAC `00:1c:d7:2a:55:fb`. Link-local **`169.254.199.99`**, bridged onto the same segment the OBD→ENET cable lands on. **This is the address that actually worked** — no manual IP, no route needed. | **Yes — this is the connection used** (telnet 23, ftp 21) |
| **`en1`** | Real Ethernet, **`160.48.199.99/25`** — BMW's fixed service-net address; a workshop laptop set to `160.48.199.x` joins it. A *different physical network* from `en0`. | Yes, if you join that subnet |
| **OBD2 socket + ENET cable** | **This is what was actually used to produce this dump.** The physical connector is the OBD2 socket, but an ENET cable carries **100BASE-TX Ethernet**: DoIP/UDS to the CIC at `160.48.199.99`. Not CAN. | **Yes — confirmed empirically:** ftp/telnet worked, `en1` reachable, dump extracted |
| **OBD2 socket + CAN interface** (K+DCAN, K-line clone) | CAN, ISO 15765-4 → D-CAN/K-CAN → ZGW gateway → individual ECUs. | **No.** The CIC has no CAN interface at all |

**The distinction that matters is connector vs protocol — not "OBD2 or not".** The OBD2 socket carries both. An ENET cable puts Ethernet on it and lands you directly in the CIC's DoIP stack, which is exactly what the string evidence predicted (`CPxyDataComIP`, `SendDiagnosisDataToEthernet`, `SPDiagnosisTPRouter::TCPMESSAGE`, `[dia-tp] New TP Ethernet connection opended`). A CAN interface on the same socket reaches the ECUs through the gateway and **cannot** reach the CIC's internals. Pulling this dump over ENET is independent confirmation that `DataComIP` is the live path, and that `en1` / `160.48.199.99` is a real, reachable service interface.

So "the CIC is connected via Ethernet" is *half* true in a way that is easy to misread:

- The **MOST vehicle bus appears as an IP interface** (`en6`). That is a software convenience inside the head unit, not a car-wide network.
- The **actual Ethernet ports** (`en0`/`en1`) are the head unit's *service* network. This is the closest analogue to "connecting from my machine" — and it is how this very dump was taken. The unit sits at `160.48.199.99/255.255.255.128`; a workshop laptop is configured to `160.48.199.x` and talks telnet/ftp to it. That is a diagnostic *management* channel into the CIC, not the vehicle bus.
- **OBD2 terminates at the gateway, not at the CIC.** The CIC never sees a CAN frame. It sees IOC byte streams (`writeByteStreamToIpc`) and re-publishes them as MOST FBlocks.

**The intuitive part that *is* right:** the CIC genuinely does speak diagnostics **over IP**. `CPxyDataComIP`, `DataCommunication`, `SendDiagnosisDataToEthernet`, `SPDiagnosisTPRouter::TCPMESSAGE`, `[dia-tp] New TP Ethernet connection opended`, and `mTesterMap.insert 0x%X TCP/CAN`. `DataComIP` is almost certainly **DoIP (ISO 13400)** carrying **UDS (ISO 14229)**. Architecturally that *is* the modern equivalent of what OBD2 is to the engine — but it is UDS/DoIP on `160.48.199.x`, not OBD2 PIDs on pins 6/14.

**Practical upshot:** OBD2 cannot reach the CIC's internals. The `160.48.199.x` Ethernet can, and that is the route to use.

---

# CIC (BMW L6) — Vehicle-Network / Inter-ECU Layer

**Scope:** read-only analysis of `/Users/isaacrivas10/Personal/bmw/private/dumps/`. Nothing in `private/dumps/` was written, moved, chmod'ed or executed. All scratch work in `/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/cic2/` and `.../carve/`. ELF symbol extraction reuses the prior pass's `DT_HASH`/`DT_SYMTAB` walk (no `readelf`, no binutils).

**This section does not repeat** the inventory, ELF/SONAME tables, dependency graphs, `QNX_info` provenance, boot chain or `LD_LIBRARY_PATH` — see `CIC-DUMP-FORENSIC-REVIEW.md`.

**Notation used throughout:**
- **ABSENT** = not in any artefact. **PRESENT** = file exists in dump. **PRESENT+RUNNING** / **PRESENT, NOT RUNNING** = presence, cross-checked against `info/pidin.txt` (live process table) *and* `info/dev.txt` (live `ls -l /dev`).

---

## A. Transport-driver inventory

### A.1 Method

```bash
python3 - <<'EOF'   # per-<Process> XML extraction, verbatim
import re
d=open('private/dumps/CICDUMP-20261215-1321/info/starter.cfg',encoding='utf-8',errors='replace').read()
pt=re.search(r'<ProcessTable>(.*?)</ProcessTable>',d,re.S).group(1)
for b in re.findall(r'<Process>(.*?)</Process>',pt,re.S):
    print(re.search(r'<Name>(.*?)</Name>',b).group(1),
          re.search(r'<Args>(.*?)</Args>',b).group(1),
          re.findall(r'<ProvidesInterface>(\d+)</ProvidesInterface>',b),
          re.findall(r'<RequiresInterface>(\d+)</RequiresInterface>',b))
EOF
```

### A.2 The bus / vehicle / transport drivers — full `<Process>` entries

Only these six processes carry FPGA-bus-identifying arguments (`-V 0x10EE -D 0x7534` = Xilinx FPGA, or an explicit `offs=`). Quoted verbatim except `<ResArgs/>`, `<Partition>System</Partition>`, `<VariantCode>-1</VariantCode>`, `<VariantMask>-1</VariantMask>`, `<RequiresEnvironment/>` which are identical on all of them and elided for width.

```xml
<Process>                                  <!-- #1  MOST / MLB -->
  <Number>1</Number>
  <Name>/usr/bin/dev-mlb</Name>
  <Args>-V 0x10EE -D 0x7534 -A 0x80000 -I 8</Args>
  <Prio>10</Prio>
  <StartParam>BACKGROUND</StartParam>
  <OnTerminate>IGNORE_ALL</OnTerminate>
  <Shutdown>IGNORE</Shutdown>
  <KeepInterface>false</KeepInterface>
  <MaxProcessRestarts>20</MaxProcessRestarts>
  <FinalAction>IGNORE</FinalAction>
  <ProvidesInterface>1</ProvidesInterface>
  <ProvidesInterface>3</ProvidesInterface>
  <RequiresInterface>11</RequiresInterface>
</Process>
```
```xml
<Process>                                  <!-- #5  FPGA IPC -> IOC -->
  <Number>5</Number>
  <Name>/usr/bin/dev-ipc</Name>
  <Args>-V 0x10EE -D 0x7534 -A 0xB0000 -I 0x0A -c 7 -n ipc/ioc -i 1</Args>
  <Prio>10</Prio>
  <StartParam>BACKGROUND</StartParam>
  <MaxProcessRestarts>0</MaxProcessRestarts>
  <ProvidesInterface>4</ProvidesInterface>
  <ProvidesInterface>6</ProvidesInterface>
  <ProvidesInterface>5</ProvidesInterface>
  <RequiresInterface>11</RequiresInterface>
</Process>
```
```xml
<Process>                                  <!-- #6  IPC tunnel mux -->
  <Number>6</Number>
  <Name>/usr/bin/vdev-tunnelipc</Name>
  <Args>-c tuner_str=1:dab_ctrl=2:e2p_ctrl=3:tuner_ctrl=4:thermal_ctrl=5:auxiliary_ctrl=6:client_security=7</Args>
  <Prio>12</Prio>
  <StartParam>BACKGROUND</StartParam>
  <ProvidesInterface>7</ProvidesInterface>
  <RequiresInterface>6</RequiresInterface>
</Process>
```
```xml
<Process>                                  <!-- #7  EEPROM via tunnel -->
  <Number>7</Number>
  <Name>/usr/bin/vdev-eeprom</Name>
  <Args></Args>
  <Prio>10</Prio>
  <StartParam>BACKGROUND</StartParam>
  <ProvidesInterface>8</ProvidesInterface>
  <RequiresInterface>7</RequiresInterface>
</Process>
```
```xml
<Process>                                  <!-- #4  FPGA sysregs -->
  <Number>4</Number>
  <Name>/usr/bin/dev-sysregs</Name>
  <Args>-D0 -r -c /etc/sysregs-l6-7534.cfg</Args>
  <Prio>10</Prio>
  <StartParam>DETACHED_DAEMON</StartParam>
  <MaxProcessRestarts>20</MaxProcessRestarts>
  <ProvidesInterface>11</ProvidesInterface>
  <RequiresInterface>0</RequiresInterface>
</Process>
```
```xml
<Process>                                  <!-- #57 APIX / SSI -->
  <Number>57</Number>
  <Name>/usr/bin/dev-ssi-hbfpga</Name>
  <Args>apix vid=0x10EE,offs=0x20000,baud=1000000</Args>
  <ResArgs>apix vid=0x10EE,offs=0x20000,baud=1000000</ResArgs>
  <Prio>10</Prio>
  <StartParam>BACKGROUND</StartParam>
  <ProvidesInterface>59</ProvidesInterface>
  <RequiresInterface>0</RequiresInterface>
  <RequiresInterface>11</RequiresInterface>
</Process>
```
```xml
<Process>                                  <!-- #33 SPI x2 -->
  <Number>33</Number>
  <Name>/usr/bin/dev-spi-hbfpga</Name>
  <Args>-c offs=0x4c0000,intr=8,slave,fmt=5 -c offs=0x4e0000,intr=8,slave,fmt=5</Args>
  <Prio>10</Prio>
  <StartParam>BACKGROUND</StartParam>
  <ProvidesInterface>31</ProvidesInterface>
  <ProvidesInterface>32</ProvidesInterface>
  <RequiresInterface>11</RequiresInterface>
</Process>
```
```xml
<Process>                                  <!-- #53 UART -> SDARS tuner -->
  <Number>53</Number>
  <Name>/usr/bin/devc-ser8250hb</Name>
  <Args>-V0x10EE -D0x7534 -B0 -u 4 -b57600 -c66000000/1 -F -E -t2 -T14 0x003A0000^2,11</Args>
  <Prio>10</Prio>
  <StartParam>BACKGROUND</StartParam>
  <ProvidesInterface>55</ProvidesInterface>
  <RequiresInterface>11</RequiresInterface>
</Process>
```
```xml
<Process>                                  <!-- #27 UART x2 (unused) -->
  <Number>27</Number>
  <Name>/usr/bin/devc-ser8250hb</Name>
  <Args>-V0x10EE -D0x7534 -B0 -b118154 -c66000000/1 -F -E -t2 -T14 0x003A0000^2,11 -b118154 -c66000000/1 -F -E -t2 -T14 0x003C0000^2,11</Args>
  <Prio>10</Prio>
  <StartParam>BACKGROUND_SILENCE</StartParam>
  <ProvidesInterface>24</ProvidesInterface>
  <ProvidesInterface>25</ProvidesInterface>
  <RequiresInterface>11</RequiresInterface>
</Process>
```
```xml
<Process>                                  <!-- #30 NVRAM -->
  <Number>30</Number>
  <Name>/usr/bin/dev-nvram</Name>
  <Args>-V 0x10EE -D 0x7534 -B 0 -A 0x54 -m 0x01 name=navi,size=84992 name=core,size=1020</Args>
  <Prio>10</Prio>
  <StartParam>BACKGROUND</StartParam>
  <ProvidesInterface>30</ProvidesInterface>
  <RequiresInterface>11</RequiresInterface>
  <RequiresInterface>33</RequiresInterface>
</Process>
```

Non-transport drivers, for completeness (args shown only):

| # | Process | Args | Provides → Requires |
|---|---|---|---|
| 0 | `/usr/bin/pci-sh7785` | `-c /proc/boot/pci-l6_B001.cfg -w 50` | 0 → — |
| 2 | `/sbin/io-display` | `-dvid=0x10cf,did=0x202b` | 2 → 0 |
| 8 | `/usr/bin/dev-videoctrl` | `-v -c /etc/videoctrl-L6.cfg` | 9 → 2 |
| 9 | `/sbin/io-audio` | `-d hb_fpga fpga_pci_device_id=0x7534,playback_devices=5,capture_devices=1,dindex=0,play_fpga_offset=0x0180000,play_dma_channel=0,play_interrupt_vector=7,play_name=FABNavi,dindex=1,play_fpga_offset=0x0160000,play_dma_channel=3,play_interrupt_vector=7,play_name=FABSDS,dindex=2,play_fpga_offset=0x02a0000,play_dma_channel=6,play_interrupt_vector=7,play_name=FABSys1,dindex=3,play_fpga_offset=0x02c0000,play_dma_channel=7,play_interrupt_vector=7,play_name=FABSys2,dindex=4,play_fpga_offset=0x0280000,play_dma_channel=9,play_interrupt_vector=7,play_name=FABDMB,dindex=0,cap_fpga_offset=0x0e0000,cap_dma_channel=1,cap_interrupt_vector=6,cap_name=FACBMIC` | 10 → 11 |
| 10 | `/bin/dev-dspipc` | `-rrr -d dra300,vid=0x10EE,did=0x7534,base=0x00040000,int=13,copymode=hostdma,dmachan=4,debugreg,filename=/mnt/EFS_RO/DSP/DRA300/SHUP_L6_DRI350.bin,loader=/mnt/EFS_RO/DSP/DRA300/BootloaderDRA300_rel.bin,verbose=0` | 12 → 40,11 |
| 23 | `/bin/dev-dspipc` | `-d dm642,copymode=hostdma,dmachan=5,loader=/mnt/EFS_RO/DSP/DM642/BootloaderDM642_rel.bin,filename=/mnt/EFS_RO/DSP/DM642/dvd_dm642.bin,verbose=0` | 19 → 40,0 |
| 18 | `/usr/bin/devb-eide-hbfpga` | `eide did=0x7534,vid=0x10EE,master=spindle=10000,atapi,noslave,bs=int=12,base=0x60000,dmabase=0x70000,… eide …slave=smart,ata,bs=int=12,base=0x800000,dmabase=0x810000,dmachannel=1,dmamode=fpga,resets=16 blk thread=20:6:10,…` | 17 → 11 |
| 42 | `/mnt/EFS_RO/usr/bin/dev-adjmanager` | `-f8000000 -s40000 -d0x20` | 57 → 11,40 |

### A.3 What is NOT there

`find` over all three artefacts plus the 172-ELF carve of `fs0p2.img`:

| searched for | result |
|---|---|
| `dev-can*`, `io-can`, `can-bus`, `dev-can7755`, `j1939`, `devc-sermi`, LIN/FlexRay/Byteflight drivers | **0 hits anywhere** |
| any interface named `/dev/can*`, `can0`, `kcan` | **0 hits in `starter.cfg`'s 64-entry `InterfaceTable`** |
| `dev-mlb`, `dev-ipc`, `dev-sysregs`, `vdev-tunnelipc`, `vdev-eeprom` **binaries** | **ABSENT from every artefact** (only `/lib/dll/devn-mlb.so` survives) |
| `dev-spi-hbfpga`, `dev-ssi-hbfpga`, `devc-ser8250hb`, `dev-nvram` binaries | PRESENT (`files/usr_bin/bin/`, or `fs0p2` `usr/bin/dev-nvram` 32,768 B) |

```bash
$ for f in dev-mlb dev-ipc dev-sysregs dev-nvram dev-spi-hbfpga dev-ssi-hbfpga; do
    printf '%-18s %s\n' $f "$(find dumps -name $f -type f | tr '\n' ' ')"; done
dev-mlb            (none)
dev-ipc            (none)
dev-sysregs        (none)
dev-nvram          (none)                        # but present at fs0p2 0x528000
dev-spi-hbfpga     .../files/usr_bin/bin/dev-spi-hbfpga
dev-ssi-hbfpga     .../files/usr_bin/bin/dev-ssi-hbfpga
```

**Consequence:** `dev-mlb`'s and `dev-ipc`'s own `getopt` tables are unavailable. Their argument semantics below are inferred from the *numeric pattern they share* with the drivers whose binaries **are** present — that inference is flagged wherever it matters.

### A.4 Presence / liveness matrix (the "started vs not started" distinction)

`info/pidin.txt` (live) vs `starter.cfg` `<Package>` `RequestState`:

| driver | file | in `pidin.txt`? | package state in on-disk cfg |
|---|---|---|---|
| `pci-sh7785` | ABSENT | **running** pid 5 | `PCI` RUN |
| `dev-mlb` | ABSENT | **running** pid 11, 2 RECEIVE threads | `MOSTSubsystem` RUN |
| `dev-sysregs` | ABSENT | **running** pid 8 | `FPGA` RUN |
| `dev-ipc` | ABSENT | **running** pid 9 | `IPCIOC` RUN |
| `vdev-tunnelipc` | ABSENT | **running** pid 15 | `EEPROM` **STOP** ← contradicts live |
| `vdev-eeprom` | ABSENT | **running** pid 16 | `EEPROM` **STOP** ← contradicts live |
| `dev-nvram` | PRESENT | **running** pid 23 | `PREPARE_NAVI` RUN |
| `devc-ser8250hb` #53 (`/dev/serfpga4`) | PRESENT | **running** pid 25 | `SDARS` STOP ← contradicts live |
| `devc-ser8250hb` #27 (`/dev/serfpga1,2`) | PRESENT | **not running** | `SERIAL_FPGA` STOP |
| `dev-spi-hbfpga` | PRESENT | **not running** | `SPI` STOP |
| `dev-ssi-hbfpga` (APIX) | PRESENT | **not running** | `APIX` STOP |
| `dev-adjmanager` | PRESENT (`EFS_RO`) | **not running** | `ADJMANAGER` STOP |
| `io-net` | PRESENT | running pid 26 | `IONET` STOP ← contradicts live |

Two independent live sources agree that **SPI, APIX and the second UART driver were not instantiated** at capture time: they are absent from `pidin.txt`, and `/dev/spi1`, `/dev/spi2`, `/dev/apix0`, `/dev/serfpga1`, `/dev/serfpga2` are absent from `info/dev.txt` (which does list `/dev/serfpga4`, `/dev/mlb/`, `/dev/ipc/`, `/dev/tunnelipc/`, `/dev/nvram/`, `/dev/sysregs/`).

**`RequestState` in the on-disk `starter.cfg` is therefore NOT a reliable liveness signal** — `srv-starter` mutates package state at runtime and the persisted XML doesn't reflect it. Use `pidin.txt`.

Also notable in `pidin.txt`: **two app binaries run simultaneously** — pid 14 `/CicHighEceUsaRoot` and pid 29 `icHighEceUsaSecond`. The dump only contains `…Second` (the prior report's gap #4), so the binary actually doing the vehicle-network work at capture time is the one **not** in the dump.

---

## B. MOST

### B.1 Is `dev-mlb` present, started, and with what arguments?

- **Present?** File ABSENT; process definition present; **PRESENT+RUNNING** live (pid 11, `12r RECEIVE`, two more `RECEIVE` threads).
- **Args:** `-V 0x10EE -D 0x7534 -A 0x80000 -I 8`
  - `-V 0x10EE -D 0x7534` = PCI vendor/device = the **Xilinx FPGA**, identical to `dev-ipc`, `dev-nvram`, `dev-spi-hbfpga`, `dev-ssi-hbfpga`, `io-audio`, `dev-dspipc`, `devb-eide-hbfpga`. Every bus device on this unit is an **FPGA sub-block behind PCI**, not a discrete chip on a serial port.
  - `-A 0x80000` = register-window offset (contrast `dev-ipc -A 0xB0000`, `dev-ssi-hbfpga offs=0x20000`, `dev-spi-hbfpga offs=0x4c0000/0x4e0000`).
  - `-I 8` = IRQ 8. The matching FPGA register is in `/etc/sysregs-l6-7534.cfg`:
    ```
    <remark> Register 0x0000001C </remark>
    <device> IrqMlbToHost   ,  0x0000001C, RMW,   0x01,   0x00,     0x00,   YES,   NO,      4,      YES,      NULL </device>
    <device> I2cInicSh4Temp ,  0x0000001C, ...
    ```
    i.e. **"IRQ MLB to host"** sits in the same register as the **INIC** I²C/temperature monitor. The MLB block raises a host interrupt.
  - **There is NO `-n <node id>`, NO `-t` (timing master), NO ring-speed switch, NO `-c <config>` in the args.** Nothing else in the dump supplies a MOST node id or timing-master setting for it.
- **Provides:** interface **1** `/proc/mount/dev/mlb/mod3` and interface **3** `/proc/mount/dev/mlb/mod2`. `info/dev.txt` confirms the live nodes: `dr-xr-xr-x 2 root 0 0 ... mlb`.
- **Requires:** interface 11 `/proc/mount/dev/sysregs` (it needs `dev-sysregs` up first — consistent with `IrqMlbToHost`).

### B.2 Timing master or follower?

**Evidence that it is a follower, not the ring master:**

- `dev-mlb` has no timing-master argument at all.
- The *application* holds the position of a **client** of someone else's network master. From `CicHighEceUsaSecond`:
  ```
  CSGNetworkMasterDiagnosticsClientBase
  CSGNetworkMasterDiagnosticsClientRequestEvent
  SGNetworkMasterDiagnostics
  MOSTSubSystem.SGNetworkMasterDiagnostics
  DiagnosticMostController.SGNetworkMasterDiagnosticsClient
  CSPDiagnosticMostControllerImpl::CSPDiagnosticMostControllerImpl - Register networkmaster diagnostics impl
  ```
  `…DiagnosticsClient` is a **client** of the NetworkMaster FBlock, and the HMI side likewise only *proxies* it (`_ZN17CPxyNetworkMaster7FACTORYE`, `_ZN13CSvcMultiNode21onConfigurationStatusEN17CPxyNetworkMaster21EConfigurationControlE`, `__OTFServices_CSvcNetworkMasterShadow_setNewRegistry` — "shadow", i.e. mirroring a registry it does not own).
- The app also implements the *diagnostic* side of the master: `handleRingBreakDiagnosis`, `Ringbreak Diagnosis done`, `Could not read File but done Ringbreak Diagnosis`, `/mnt/logistics/ringbreakdiag`.

**Conclusion:** the app is a **network-master *client*** and a ring-break *diagnostician*; nothing in this dump shows it claiming timing-master. **This is a "follower" reading, but it is an absence-of-evidence + client-role argument, not a positive statement of who is master.** (Outside knowledge says the head unit is normally the MOST timing master in BMW F-series; the dump does not support that for this variant — see §I.)

### B.3 `lib/dll/devn-mlb.so` — the exported-symbol and string evidence

Not in `objdump -T` (no `.dynsym` section header). Carved from `fs0p2.img` at `0x3e99000`, 73,728 B:

```bash
$ python3 syms.py carve/x/056_0x3e99000.elf
  type=DYN SONAME=devn-mlb.so shnum=3
  NEEDED=['libc.so.2']
  dynsym entries=165 named=156 (+131 buckets)
```

Selected defined exports (all `STT_FUNC`, global):

```
threadSendEvent  threadWaitForEvents  threadSleepUs  threadInit
drvVariantCreate  drvVariantInit  drvVariantStart  drvVariantParseOptions
drvVariantDestroy  drvVariantCleanup  drvVariantTransmitPacket  drvVariantFreePacket
drvReceiveInit  drvTransmitInit  drvAdvertise
nic_parse_options  nic_strtomac  nic_get_syspage_mac  nic_drvr_opts  nic_slogf
io_net_dll_entry
_QNX_info_devn_mlb
```

`io_net_dll_entry` + `drvVariant*` + `nic_*` = **this is an io-net NIC driver DLL**, structurally identical to `devn-micrel8841.so` and `devn-asix.so`. Its `QNX_info`:

```
NAME=devn-mlb.so  DATE=2008/08/07_13-56-05_UTC  HOST=OEKAP66P  USER=TLink
PLABEL=PL_qnx_devn-mlb_08324A  QNX_VERSION=632  QNX_LABEL=RL_qnx_os_632_PSP3_08154A
GCC_VERSION=3.4.4  CPU=sh
```

Its complete readable rodata (extracted with a ±9 kB printable-run scan around the `NAME=` string):

```
MLB network driver (MAMAC)
MLB network driver (MEP)
MLB network driver (MDP)
devn-mlb: Options:
devn-mlb:   Verbose level: %u
devn-mlb:   MAMAC enabled: %s
devn-mlb:   MEP enabled:   %s
devn-mlb:   MDP enabled:   %s
/dev/mlb/mod2
/dev/mlb/mod3
devn-mlb: Can't open MLB rx module '%s'
devn-mlb: Can't open MLB tx module '%s'
devn-mlb: MAMAC control frame rcvd (0x%02X%02X, %d)
devn-mlb: MAMAC broadcast rcvd (type: 0x%02X, addr: 0x%04X)
devn-mlb: Change MAC address to %02X-%02X-%02X-%02X-%02X-%02X
devn-mlb: Give MAMAC frame to io-net (len: %u, from: %04X)
devn-mlb: Wrong MDP/MAMAC data length (read: %u, expected: %u)
devn-mlb: Give MDP packet to io-net (len: %u, from: %04X)
devn-mlb: MEP broadcast rcvd
devn-mlb: Give MEP PCTP packet to io-net (%d bytes)
devn-mlb: Can't make MEP PCTP io-net packet
devn-mlb: Unknown async packet received (0x%02X)
devn-mlb: Frame not sent (link down) / Link up (MAMAC) / Link down (MAMAC)
devn-mlb: Rx thread started / Tx thread started
```

**The split-driver architecture, proven by strings:**

```
Xilinx FPGA "MLB" block (PCI 10EE:7534, window 0x80000, IRQ 8)
   ├── /usr/bin/dev-mlb  ──►  /dev/mlb/mod2  (RX module)
   │                     ──►  /dev/mlb/mod3  (TX module)
   └── lib/dll/devn-mlb.so (io-net DLL)
          opens /dev/mlb/mod2 for Rx, /dev/mlb/mod3 for Tx
          registers THREE io-net device types: MAMAC, MEP, MDP
```

`getsubopt` tokens present in the file: `mamac`, `mep`, `mdp`, `verbose`, `broadcast`, `filter` (verified by byte-offset search: `mamac`@0xe6ec, `mep`@0xe6f4, `mdp`@0xe6f8, `verbose`@0xfe5c, `filter`@0xecdd, `broadcast`@0xef12).

**Critically: nothing in `starter.cfg` loads `devn-mlb.so`.** The only `-T io-net` mounts are:

```
[45] /bin/mount -T io-net -o verbose=3 devn-micrel8841.so      → provides 47 (/dev/io-net/en0), 48 (en1)
[48] /bin/mount -T io-net -o bind=en1,no_slog=1,host=front.l6.bmw npm-qnet-l4_lite.so
[50] /bin/mount -Ttcpip lsm-ipfilter-v4.so
```

So either `dev-mlb` loads it internally, or `en6` (below) is produced by another path. See §B.5.

### B.4 Is the MOST ring visible as an IP interface? — **Yes: `en6`**

`info/ifconfig.txt`:

```
en0:  ... mtu 1500 ... address: 00:1c:d7:2a:55:fb   inet 0.0.0.0 / 169.254.199.99
en1:  ... mtu 1500 ... address: 00:1c:d7:2a:55:fc   inet 160.48.199.99/25
en6:  flags=843<UP,BROADCAST,RUNNING,SIMPLEX> mtu 1008
      address: 00:00:00:00:01:00
      inet 160.48.199.227 netmask 0xffffff80 broadcast 160.48.255.255
```

`info/route.txt`:

```
Destination   Gateway   Flags  Refs Use  Mtu  Interface
160.48        link#4    UC      0   0     -   en6
160.48.199/25 link#3    UC      1   0     -   en1
```

`en6` is **not** Ethernet: MTU 1008, synthetic MAC `00:00:00:00:01:00`, `SIMPLEX`, and it owns a `/16` direct route over the whole `160.48.0.0` space. It is also the **only interface in `ifconfig` that is not declared as an interface in `starter.cfg`** (34=`ip0`, 47=`en0`, 48=`en1` only).

That is the signature of a non-Ethernet link driver registering into io-net — which is exactly what `devn-mlb.so` does, including `nic_strtomac` / `devn-mlb: Change MAC address to …`.

> **Attribution caveat:** I can prove `en6` exists, is non-Ethernet, carries the `160.48/16` vehicle network, and is undeclared; and I can prove `devn-mlb.so` is the only undocumented io-net device driver in the tree. I **cannot** prove `devn-mlb.so` *created* `en6` from these files (no `nicinfo` output in the dump, and `dev-mlb`'s binary is absent). Treat "en6 = the MLB/MOST link" as a two-step inference.

### B.5 MOST configuration data / FBlock-FktID tables

**No MOST config file exists.** `grep -rIil 'moip|mostoverip|fblock|mostnet'` over all text artefacts returns only an accidental `gpUmOIpH` inside a PPP certificate XML. There is no `most.cfg`, no FBlock table file, no `.txt`/`.xml`/`.db` catalogue on disk. **The FBlock/FktID catalogue is compiled into the binaries**, not data-driven.

**What a FBlock/FktID actually looks like in this build** — defined by the framework's own format strings in `CicHighEceUsaSecond`:

```
Adds a MOST filter fBlockKey 0x0 - 0xFFFF, 0xFFFF means all FBlockKeys
    functionID 0x0 - 0xFFF, 0xFFF means all FuncIDs
%2d - FBlock 0x%.4X Function 0x%.3X
[%03d]:FBlockID: 0x%02X, InstID: 0x%02X
[dia] SendMostTelegram:: deviceID:0x%04X, FBlockID:0x%02X, InstID:0x%02X, FuncID:0x%04X
CMConnectionIdTable: MOST Event: FBlockID= 0x%04X (=%s), MostReason= %d (=%s) RoutingAddress=0x%08X
[dia] onRegistryConflictUpdate - FBlock=0x%02X, Instance=0x%02X
```

which decodes to:

| field | width | layout |
|---|---|---|
| **FBlockKey** | 16 bit, `0x0000–0xFFFF` | **`FBlockID:8 ‖ InstID:8`** (hence `FBlock=0x%02X, Instance=0x%02X`) |
| **FBlockID** | 8 bit | function-block number |
| **InstID** | 8 bit | instance |
| **FktID / FuncID** | **12 bit**, `0x000–0xFFF` | `Function 0x%.3X` — 3 hex digits |
| **RoutingAddress** | 32 bit | `0x%08X`, from the Connection-ID table |
| `deviceID` | 16 bit | ring/logical device handle |

So: **a MOST message in this build is addressed by a 16-bit FBlockKey plus a 12-bit FktID**, with a separate 32-bit routing address, and filtering is done on `(FBlockKey, FktID)`.

Named FBlocks that appear as *string literals* (i.e. compiled catalogue entries, names only — **no numeric IDs are recoverable as text**):

```
NetBlock            ManMachineInterface     HMIControl          KombiMiscFkts
HUDInterface        HUD_Terminal             KIListBasic         KombiInterface
Vehicle             CANDevicesHybrid         CANDevicesRR4       CANDevicesParkingFunctions
CANDevicesDriverAssistance   CANDevicesSeatBackWidth        Climate
CentralControlSystem  ControlElementsMFL   ControlElementsEC   NetworkMaster
Diagnosis           DiagJob  DiagJob2  DUMM  DataComIP  DataCommunication
Navigation  NavigationInfo  AmFmTuner  DABTuner  SatRadio  TVTuner  Telephone
```

### B.6 "MOST over IP" — resolving the leaked build path

The prior pass flagged `!14!R:\platform\common\navigation\src\sysctrl\mostoverip\server\private\ImplVersion.cpp!navigation_systemservice_mostoverip 02.100!24.02.2009!41!`. The thread resolves to a **real, compiled-in TCP server** in `CicHighEceUsaSecond`:

```
MostOverIPService service: listening on TCP Port %5u
CHBMostOverIPServerSocket::Connect() OK on TCP port %5u
R:\platform\common\navigation\src\sysctrl\mostoverip\common\CHBMostOverIPServerSocket.cpp:%d:m_socketServer.initServer() failed in Component MoipServer
MoipServer.HBDaemonInterface    MoipServer.HBMoipShutdown    MoipServer.HBMOSTDevice
MoipProxyDevice port=%d 0x%04x      MoipProxyLogDev port=%d 0x%04x TID=%d
%d Client speaks MOIP Protocol V%d.%d. Server Protocol version %d.%d is %s
Received LOGDEVINFO HBMostOverIPProtocol::DevNewInstance FBlk 0x%x,0x%x %s
Received LOGDEVINFO HBMostOverIPProtocol::DevRemoveInstance FBlk 0x%x,0x%x %s
HBMostOverIPProtocol::MOSTMessage length error
HBMostOverIPProtocol::AllocateRequest noChannels %d error
HBMostOverIPProtocol::NetworkStatus length error
CHBMOSTOverIPProxyDevice::processMOSTMessage() 0x%04X 0x%04X 0x%04X
CHBMOSTOverIPProxyDevice::sendMOSTMessageToClients() 0x%04X 0x%04X 0x%04X 0x%04X
CHBMOSTOverIPProxyLogDev::processMOSTMessage()
CMostOverIPMOSTDispatchDataBase
HBDebug_systemservice_mostoverip_server_dumpAll
HBDebug_systemservice_mostoverip_server_dumpInternalDeviceRegistry
HBDebug_systemservice_mostoverip_server_dumpLocalLogDevRegistry
HBDebug_systemservice_mostoverip_server_dumpProxyDevices
HBDebug_systemservice_mostoverip_server_dumpProxyLogDevs
```

…and — the part that matters most for the user — a **built-in spy**:

```python
>>> open('carve/x/013_0x56d000.elf','rb').read()[0x1cc85c4-160:0x1cc85d0+160]
b'...processMOSTMessage\x00\x00sendMOSTMessageToClients\x00\x00\x00\x00MOIPSPY\x00%d\x00\x00MOIPSPYLOGNAME\x00\x00unknown***\x00\x00Configuration_Packets  \x00MOSTMessage_Packets    \x00NetworkStatus_Packets  \x00DeviceID_Packets       \x00SynchChannel_Packets   \x00ProtocolVers...'
```

```
CISMOIPSpy.cpp
navigation_systemservice_mostoverip_CISMOIPSpy
MOIPSPY
MOIPSPYLOGNAME
```

`MOIPSPY` (numeric level, format `%d`) and `MOIPSPYLOGNAME` (a log destination) are **environment-variable switches for a MOST message sniffer that already ships in the binary**. See §H.

**Port:** listening sockets in `info/netstat.txt`:

```
tcp *.2011  *.23  *.21  *.7331  127.0.0.1.4004  *.5001  *.10200  *.1000  *.851  *.6801  *.9402
udp *.851  *.68
```

Attributable from the dump:
- `21` → `ftpd` (`inetd.conf`), `23` → `telnetd` (`inetd.conf`)
- `1000` → **BMWOTF agent ↔ app**, proven by `/usr/Hmi/otf/socket.cfg`:
  ```
  SOCKET;/usr/Hmi/otf/libBMWOTFdrvSocket.so.1;127.0.0.1,1000
  MCD;/usr/Hmi/otf/libBMWOTFdrvMCD.so.1;/hbsystem/multicore/custom/0
  ```
- `9402` → **NDR navigation debug socket**, proven by `CFG_NAVCORE_NDR_WIN32_SOCKET` = `"localhost:9402"`

Not attributable: `2011`, `5001`, `6801`, `7331`, `10200`, `851`, `4004`. The MoIP port is one of these (or is bound but not yet listening). **Additional artefact needed:** `pidin -F "%a %J %N"` / `netstat -a -n -f inet` with `-P` per-process socket attribution, or `ls -l /proc/<pid>/` on the unit.

---

## C. CAN — the highest-value unknown

### C.1 Answer in one line

**There is no CAN driver, no CAN stack, and no CAN device node on this unit. Zero.** CAN reaches the CIC as **byte streams over the FPGA↔IOC IPC link**, and is re-published to the rest of the car as **MOST FBlocks**. The CIC is a *CAN gateway endpoint*, not a CAN node.

### C.2 The absence, exhaustively

```bash
$ awk '$3=="ELF"{print $4}' carve/ifs_table.txt | grep -iE 'can|most|mlb|ipc|spi|ssi|uart|sci|lin|bus'
lib/dll/devn-mlb.so
lib/libusbdi.so.2
lib/dll/dspipc-dm642.so
lib/libdspipc.so
lib/dll/mmedia/mmipc_writer.so
lib/dll/mmedia/mmipc_encoder.so
--END--
```

(The `usbdi`/`dspipc`/`mmipc` hits are USB, DSP and media-IPC namesakes — not CAN.)

- Root IFS `/bin /sbin /lib /lib/dll /usr/bin /usr/sbin`: **no `dev-can*`, `io-can`, `can-bus`, `j1939`, `dev-can7755`, `devc-sermi`, `devc-ser8250` (non-`hb`), LIN or FlexRay driver.**
- Live `/usr/bin` (`files/usr_bin/bin/`), `/usr/sbin`, `/mnt/EFS_RO/{bin,opt/bin,usr/bin}`: **same result.**
- `starter.cfg` `InterfaceTable` (64 entries): **no CAN-like path.** The only IPC-ish paths are `/dev/ipc/ioc/ch{2,5,6}`, `/dev/tunnelipc`, `/dev/sysregs`, `/dev/spi{1,2}`, `/dev/apix0`.
- `info/dev.txt`: **no `/dev/can*`.**

### C.3 The priority target: **`lib/dll/libbmwqkcp.so.1` is NOT a CAN library**

Carved from `fs0p2.img` `0x49db000` (8,192 B). Full dynamic symbol dump:

```bash
$ python3 syms.py carve/x/171_0x49db000.elf
  type=DYN  SONAME=libbmwqkcp.so.1  shnum=0  NEEDED=['libc.so.2']
  dynsym entries=51  named=30  (+37 buckets)

  DEFINED (40 of which 11 are real):
   [22] parse_cmdline      val=0xb60   sz=140  FUNC
   [23] qkcp_filename      val=0x9e0   sz=260  FUNC
   [24] _DYNAMIC          [25] optx  [28] _init  [30] ext_from  sz=105
   [31] qkcp_init          val=0x860   sz=372  FUNC
   [34] optSkipLarge      [36] _btext  [38] __bss_start  [40] num_exts
   [41] _fini             [42] _edata [43] xlfile_fd  [44] _GLOBAL_OFFSET_TABLE_
   [45] _end              [46] ext_to    sz=105
   [47] optEncrypt        [49] qkcp_filedata  sz=68  [50] suffixes  sz=210

  UNDEFINED (11):
   strcpy fscanf memcpy strrchr strncmp strcasecmp sscanf fopen fclose strlen
```

**Imports: 11 libc/stdio functions. No `socket`, no `open`, no `devctl`, no `MsgSend`, no bus of any kind.**

Its entire string table:

```
_DYNAMIC _GLOBAL_OFFSET_TABLE_ _fini optx optEncrypt optSkipLarge qkcp_init strlen strncmp
sscanf qkcp_filename strcpy strrchr suffixes strcasecmp qkcp_filedata parse_cmdline memcpy
fopen xlfile_fd fclose num_exts fscanf ext_from ext_to libc.so.2 _btext _edata __bss_start _end
libbmwqkcp.so.1
%511[^,]
cfg=
encrypt=
true
skiplarge=
2004/12/03 12:01:59;info1;info2;info3
%31[^;]%n
%s %s
```

And `/etc/qkcp_export.cfg` + `/etc/qkcp_import.cfg` (50 B each) settle it completely:

```
# /etc/qkcp_export.cfg          # /etc/qkcp_import.cfg
.AAC .BR1                       .BR1 .AAC
.CDA .BR2                       .BR2 .CDA
.M4A .BR3                       .BR3 .M4A
.MP3 .BR4                       .BR4 .MP3
.wma .BR5                       .BR5 .wma
```

**Verdict: `libbmwqkcp.so.1` is a media file-extension / container transcoder** (`qkcp` = audio codec-pack mapping; `.BR1`–`.BR5` are Harman/Becker audio container extensions, `qkcp` binary + `/dev/shmem/qkcp_status` + `qkcp_filedata`/`suffixes`/`ext_from`/`ext_to`/`optEncrypt`/`optSkipLarge` all fit). It has **nothing to do with K-CAN**. The "BMW QNX K-CAN Protocol" reading of the name is **refuted by the strings and by its own config files.**

### C.4 `libsss_config`, `libpal_core`, `libdspipc`

- **`libsss_config.so`** (8,192 B, `usr/lib`): "sss" here is the **speech** subsystem (`/etc/sss/<locale>/default.cfg`, 18 locales, 33,888 B each; `libsse.so`, `libsaipservice.so`, `startl6sss.sh`). No bus references.
- **`libpal_core.so`** (57,344 B, 317 exports): "PAL" = platform abstraction layer. No CAN.
- **`libdspipc.so`** (24,576 B, 89 exports) / **`dspipc-dm642.so`** (69,632 B, 171 exports): DSP host-DMA IPC, `base=0x00040000 int=13`. The `dspipc` custom device `command_00000011i` is interface 12.

### C.5 What actually *is* the CAN path — with quotes

`CicHighEceUsaSecond` contains a compiled **CAN↔MOST gateway and UDS transport router**. All strings below are verbatim:

**The transport router** (`project_mostdev_collect_diagnosis_tp_CPDiagnosisTPRouter`):

```
SPDiagnosisTPRouter::CANMESSAGE
SPDiagnosisTPRouter::TCPMESSAGE
SPDiagnosisTPRouter::INITMESSAGE oder Default
targetaddress not in TesterMap
mTesterMap.insert 0x%X TCP/CAN
!mTesterMap.insert 0x%X TCP/CAN
mTesterMap.insert 0x%X Routing %x
!mTesterMap.insert 0x%X Routing %x
Send Status Inst %x Routing %x
SourceAddr 0x%X | TargetAddr: 0x%X | %d
[dia-tp] New TP Ethernet connection opended
```
with these member functions:
```
sendMostMessageToTarget   SendMostBroadcast   sendMostMessageStatus
SendDiagnosisData         SendDiagnosisDataToEthernet
SendDiagnosisDataToCan    writeByteStreamToIpc
CheckTcpControlWord       requestControlTPCGW     SyncCGWStatus
requestGetActualConfig    requestReadIPConfiguration
onDefaultBusActiveUpdate  initTesterAddresses  UpdateLogDevMap  UpdateTesterMap
```

**The gateway gate itself** (this is the pair of strings that answers "is CAN live?"):

```
Can is not active. Not sending CAN-Message to MOST
Can is not active. Not sending Message to CAN
Broadcast from MOST not routed to CAN
[dia-ok] MOST->CAN Msg from %x Dropped Message with non matching Instance ID %x
Dropped Response from CAN special Case to send Commands to IOC
ERROR: couldn't write leninfo into CAN data stream - No sending of CanData
```
neighbours in `.rodata`, showing the router's shape:
```
Central Registry was changed
%d new entries in the central registry
Fblockkey found 0x%X / Fblockkey not found %d / Not Diagnosis fblock
MostDev already in the map.
```

**The MCGW (MOST-CAN GateWay) control block:**

```
/dev/eeprom/SH4/SH4Params/MCGW_Disable            ← a *coding/EEPROM* switch for the gateway
requestControlMCGW      responseControlMCGW       ControlMCGW status 0x%X
onControlMCGWSTATUS     onControlMCGWERROR         No ControlMCGW status
RoutineControlDisableMCGW     StopRoutineEnableMCGW
StartRoutineDisableMCGW       requestControlTPCGW        SyncCGWStatus
Msg to %x dropped GW Disabled
```

**The plugged-network diagnostics layer** (`DiagnosticGatewayController`, `project_presctrl_collect_diagnostics_domainctrl_Gateway`):

```
ReadDataStatusVersionGatewayTabelle        ← German "Gateway-Tabelle"
ReadDataByIdentifierStatusVersionGatewayTabelle
ReadDataSTATUS_GATEWAY_WAKEUP_SOURCE
SPDiagnosticGatewayController::WakeOn / WakeOff / WakeCritical
```

**And the K-CAN fault texts** (the only literal "K-CAN" in 34 MB):

```
K-CAN Leitungsfehler            (K-CAN line fault)
K-CAN Control Module Bus OFF
```
plus
```
COMPONENT:IOCGATEWAY
COMPONENT:IOCAPPLICATION
COMPONENT:IOCBLU
```

So CAN fault semantics exist in the *diagnostic catalogue*, but **the frames themselves are written to the IOC** (`writeByteStreamToIpc`), and the bytes are gated by `onDefaultBusActiveUpdate` / `MCGW_Disable`.

### C.6 The IOC link — which `/dev` node carries CAN bytes

`dev-ipc -V 0x10EE -D 0x7534 -A 0xB0000 -I 0x0A -c 7 -n ipc/ioc -i 1` creates 7 channels named `ipc/ioc/ch1..ch7`. Declared as startup interfaces: **ch2 (#4), ch5 (#5), ch6 (#6)**.

Who holds what:

| channel | interface | consumer (declared in `starter.cfg`) |
|---|---|---|
| `/dev/ipc/ioc/ch2` | 4 | **`/usr/HBproject/CicHighEceUsaRoot`** |
| `/dev/ipc/ioc/ch5` | 5 | `/usr/bin/ndr` |
| `/dev/ipc/ioc/ch6` | 6 | `/usr/bin/vdev-tunnelipc` |
| `/dev/ipc/ioc/ch7` | *undeclared* | **hard-coded in the app**: `"/dev/ipc/ioc/ch7"` |

`vdev-tunnelipc` then re-exports named tunnels, and the app uses them:
```
-c tuner_str=1:dab_ctrl=2:e2p_ctrl=3:tuner_ctrl=4:thermal_ctrl=5:auxiliary_ctrl=6:client_security=7

/dev/tunnelipc/tuner_str        /dev/tunnelipc/tuner_ctrl       /dev/tunnelipc/thermal_ctrl
//dev//tunnelipc//client_security
```
`vdev-eeprom` sits on top of `/dev/tunnelipc` → `/dev/eeprom`.

**Harman's own IPC exerciser proves the channel is raw-openable** — `/mnt/EFS_RO/opt/bin/iocecho.ipc`:

```
# - opens a client to the given channel
#   open( id, device, flags )
#     device - device name (e.g. '/dev/ipc/ch2')
#   read( id, timeout, count ) / write( id, interval, count, data0, data1, ... )
verbose(1)
open(0, /dev/ipc/ioc/ch2, RDWR)
write(0, 0, 1,  12, 00, 00, 00, 00, 00, 00, 00, 00)
read(0, 0, 1)
… ×10
```

**This is the single most important artefact for the user's goal:** `ipc-test` + an `.ipc` script opens `/dev/ipc/ioc/ch2` read/write with **no BMW binary modification and no rebuild.**

`ipc-test` (`/mnt/EFS_RO/opt/bin/ipc-test`, 22,488 B, SH4 EXEC, `NEEDED=libc.so.2` only) is a scriptable IPC harness. Its command vocabulary, verbatim:

```
Script file '%s'
open      Open channel ('%s', %u)        /dev/%s/ch%u
read  write  readWithThread  writeWithThread
wait  waitForThreads  setPriority  verbose  startup  shutdown  printStatistics
   w - write a message
/dev/%s/onoff
```

There is a companion `dspecho.ipc` for the DSP: `open(0, /dev/ipc/dsp/ch5, RDWR)`.

### C.7 The CAN *data model* on the HMI side — `CPxyCANDevices*`

`HmiMain` — and **not** the app — contains a family of proxies whose names are literally "CAN Devices", each stamped with the CIC as its factory instance:

```
CPxyCANDevicesHybrid            m_FactoryInstID_CIC
CPxyCANDevicesRR4               m_FactoryInstID_ZGW        ← Zentral-Gateway
CPxyCANDevicesSeatBackWidth     m_FactoryInstID_CIC
CPxyCANDevicesDriverAssistance  m_FactoryInstID_CIC
CPxyCANDevicesParkingFunctions  m_FactoryInstID_CHAMP2_03
```

with sub-signals such as:

```
CPxyCANDevicesHybrid::CECOButton  CBatteryMaxRange  CBatteryTemperature  CPowerRelativHybrid
CPxyCANDevicesHybrid::COperatingModeHybrid  CBatteryChargingState  CDisplayHybridBenefit
CPxyCANDevicesHybrid::CAnticipatedModeHybrid  CChargeOfBatteryHybrid  CVehicleDynamicHistory
CPxyCANDevicesHybrid::CPowerRelativRecuperation  CBatteryChargeRemoteConfig/Status/RemainingTime
CPxyCANDevicesParkingFunctions::CPDCDistanceRear  CPDCDistanceFront  CPDCStatusFunction
CPxyCANDevicesRR4::CCoverCCUFront  CSpiritOfEcstasy  CFlapMonitorFront  CSpiritOfEcstasyMode
```

Note the `m_FactoryInstID_ZGW` — the **central gateway** is the *factory instance* for the RR4 CAN-device block; the CIC is the factory instance for the rest. That is the dump's own statement that CAN-originated signals are **proxied FBlocks, not raw frames**, and that the gateway's identity is embedded in the instance numbering.

### C.8 **C. verdict**

| question | answer | evidence class |
|---|---|---|
| Is there a CAN driver/stack on this unit? | **No. Zero.** | proven: `find`, IFS table, `starter.cfg`, `dev.txt` |
| Is `libbmwqkcp.so.1` a CAN library? | **No — a media transcoder.** | proven: exports + strings + `/etc/qkcp_*.cfg` |
| How does CAN data reach the CIC? | **As byte streams over `/dev/ipc/ioc/ch2` to the IOC gateway MCU**, gated by `IsCanActive`/`MCGW_Disable`. | strong: `writeByteStreamToIpc`, interface #4 ownership, `iocecho.ipc` |
| Does the CIC re-publish CAN as MOST? | **Yes** — `DiagnosticMostController`, `SendMostTelegram`, `CPxyCANDevices*` FBlocks. | proven: string catalogue |

**This refutes the "bridged by a MOST-CAN gateway on the MOST side" half of the belief and replaces it:** the bridge is *inside the CIC app*, between the **FPGA IPC link (IOC)** and the **MOST FBlock layer**. The MOST-CAN gateway (`MCGW`) exists as a *concept and a coding switch* (`/dev/eeprom/SH4/SH4Params/MCGW_Disable`) and as a *diagnostic control object* (`requestControlMCGW`), but its CAN side is the IOC, not a CAN controller on this board.

---

## D. The IO-Controller / FPGA bridge

### D.1 The register map, from `/etc/sysregs-l6-7534.cfg` (151,142 B, 909 `<device>` rows, 16 distinct addresses)

Header verbatim:
```
<remark> Configuration for BMW L6 FPGA CIC D A11 10504A</remark>
<remark> vendorid, deviceid, version_reg, version_code, version_mask </remark>
<fpgaid> 0x10EE,   0x7534,   0x00000024,  0x00010D00, 0xFFFFFF00 </fpgaid>
<remark> baseOffset, intr,  ack,  rtry, prio </remark>
<bcmu>   0x00000800, 0x0E,  YES,   NO,  63 </bcmu>
<remark> UseRSRC, InitiatorOffset </remark>
<rsrcdb>   YES,  0x00001800 </rsrcdb>
```

```python
# distinct register addresses -> device-name families
0x000000  179 devices  BtReset DabAntenPwSw DacAdcRst DbmReset DbmReset2 DvdDecRst DvdDrvRst
                       GpsReset HddDrvRst InicRst …            (= reset/GPIO block)
0x000008  142 devices  AtapiSwitch B3SampleCfg CSampleCfg CdInbandInfo DbmBootMode1/2
                       DbmModSwitch DbmVidStrEn DrvEject EncDataValid GpsRom InicBootMode
                       SDARSFlash VicsMode …                     (= boot-mode / strap block)
0x000018   24 devices  IntLvlMask
0x00001C   36 devices  IrqMlbToHost  I2cInicSh4Temp            (= interrupt + INIC I²C)
0x000024   96 devices  FpgaVerCode/Day/Month/Year
0x000040  104 devices  DbmReset DigTunRst HwAlMute HwAlSpeed IbocReset PwrSyncEn/Mode
0x000044  137 devices  AsrcCdEn CdDvdMux HuAmpSel MicMostEn Mux2NaviLp MuxMic MuxNav
                       MuxSds RefChSel TdmIfEn …                 (= audio/signal routing matrix)
0x00004C   24 devices  HwAlMuRmpDwn
0x000050   24 devices  HwAlMuRmpUp
0x000054   16 devices  SelfRefStat bootStat0..bootStat6         (= NVRAM/status; cf. dev-nvram -A 0x54)
0x001000   48 devices  VersionRd VersionSel                     (= flash image bank select)
0x4A0000   30 devices  DisplEna1 LVDSClkPol1 LVDSPWD1 PixClkPol1 ScreenSel1 VShiftEna1
0x4A0004    5 devices  VShift1
0x4A0008   30 devices  DisplEna2 LVDSClkPol2 LVDSPWD2 PixClkPol2 ScreenSel2 VShiftEna2
0x4A000C    5 devices  VShift2
0x4A0010    9 devices  DemuxBypass SignalMapping
```

### D.2 `/dev` nodes actually exposed by each FPGA sub-block

| FPGA window | driver | `/dev` node(s) | live in `dev.txt`? |
|---|---|---|---|
| `0x000054` | `dev-nvram` (`-A 0x54 -m 0x01 name=navi,size=84992 name=core,size=1020`) | `/dev/nvram/{navi,core}`, `/dev/nvram/.ctl` | **yes** (`dr-xr-xr-x … nvram`) |
| `0x020000` | `dev-ssi-hbfpga` (`apix … baud=1000000`) | `/dev/apix0` | **no** — driver not running |
| `0x03A0000` / `0x03C0000` | `devc-ser8250hb` #27 | `/dev/serfpga1`, `/dev/serfpga2` | **no** — driver not running |
| `0x03A0000` (`-u 4`) | `devc-ser8250hb` #53 | `/dev/serfpga4` 57600 8N1 | **yes** |
| `0x04C0000`, `0x04E0000` | `dev-spi-hbfpga` (`slave,fmt=5,intr=8`) | `/dev/spi1`, `/dev/spi2` | **no** — driver not running |
| `0x080000` | `dev-mlb` (IRQ 8) | `/dev/mlb/mod2` (rx), `/dev/mlb/mod3` (tx) | **yes** (`dr-xr-xr-x … mlb`) |
| `0x0B0000` | `dev-ipc` (IRQ 0x0A) | `/dev/ipc/ioc/ch1..ch7` | **yes** (`dr-xr-xr-x … ipc`) |
| — (via ch6) | `vdev-tunnelipc` | `/dev/tunnelipc/{tuner_str, tuner_ctrl, thermal_ctrl, e2p_ctrl, dab_ctrl, auxiliary_ctrl, client_security}` | **yes** (`dr-xr-xr-x … tunnelipc`) |
| — (via tunnelipc) | `vdev-eeprom` | `/dev/eeprom/...` | **yes** (`dr-xr-xr-x … eeprom`) |
| `0x00040000` | `dev-dspipc` (dra300) | `/dev/dspipc/dra300.0` | yes |
| `0x0160000 0x0180000 0x0280000 0x02A0000 0x02C0000 0x0E0000` | `io-audio -d hb_fpga` | `/dev/snd/{FABNavi,FABSDS,FABSys1,FABSys2,FABDMB,FACBMIC}` | yes (`/dev/snd`) |
| `0x0060000/0x0070000`, `0x0800000/0x0810000` | `devb-eide-hbfpga` | `/dev/hd0`, `/dev/cd0`, `/dev/cam0` | yes |
| `0x00–0x57`, `0x4A0000–0x4A0010` | `dev-sysregs` | `/dev/sysregs/<909 device names>` | yes (`/dev/sysregs`) |
| `0x8000000 / 0x40000` | `dev-adjmanager -f8000000 -s40000 -d0x20` | `/dev/adjmanager` | **no** — driver not running |

`pci-l6_B001.cfg` (the SH7785 PCI controller config) maps the FPGA's PCI functions to SH4 IRQs — it is the reason one physical FPGA appears as several distinct PCI "devices" at different windows:

```
pciltm 0x20
setirq -s 0 -f 0 -i 4
setirq -s 1 -f 0 -i 9
setirq -s 2 -f 0 -i 4    setirq -s 2 -f 1 -i 4    setirq -s 2 -f 2 -i 4
setirq -s 3 -f 0 -i 0 …  -f 3 -i 0
setirq -s 4 -f 0 -i 0 …  -f 3 -i 0
setirq -s 5 -f 0 -i 2
setirq -s 6 -f 0 -i 0
```

### D.3 Could the cluster or HUD hang off one of these? — analysis

| candidate | verdict | basis |
|---|---|---|
| **LVDS display channels 1 & 2** (`0x4A0000`, `0x4A0008`) | **Two panel outputs exist in the FPGA**, but **only one is configured** | `io-display` is started `-dvid=0x10cf,did=0x202b` and every display profile configures a single `disp0:`; no `disp1:` anywhere. A second LVDS channel is wired in the FPGA and unused by this variant. So this is **not** the KOMBI/HUD path. |
| **APIX** (`dev-ssi-hbfpga`, `offs=0x20000`, "APIX", coding param `Cod_Master/APIX` = `gAPIX_CID`) | A serial **display/link** interface toward the **CID**, not the cluster; **driver not running** | `dev-ssi-hbfpga` absent from `pidin.txt`; `/dev/apix0` absent from `dev.txt`; the coding name says **CID** |
| **SPI1/SPI2** (`0x4c0000`,`0x4e0000`, `slave,fmt=5`) | Generic FPGA-slave SPI to on-board peripherals; **driver not running**, no consumer in `starter.cfg` | `dev-spi-hbfpga` absent from `pidin.txt`; interfaces 31/32 have no requiring process |
| **`serfpga1..4`** | `serfpga4` is the **SDARS satellite tuner** (`srv-siriustuner -c /dev/serfpga4 -l 1 …`, running pid 27). `serfpga1/2` unused. | arg text + `pidin` |
| **MLB/MOST (`0x80000`)** | **This is where cluster and HUD *data* goes.** Not a point-to-point wire. | §B, §F |
| **IPC (IOC, `0xB0000`)** | **This is where CAN and the vehicle bus go**, via the IOC gateway MCU. | §C |

**Conclusion for D:** the FPGA exposes *buses*, not *peers*. Nothing in the dump gives the KOMBI or HUD a dedicated physical link to the CIC. The two display-ish channels (LVDS×2, APIX) are the CIC's **own** panel outputs.

---

## E. The interface graph

Built by resolving the 64-entry `<InterfaceTable>` against the 69 `<Process>` `ProvidesInterface`/`RequiresInterface` sets:

```python
# reproduce
inames={n:name}; R={n:[providers]}; cons=[nm for n in RequiresInterface]
```

| # | interface | provider | consumers |
|---|---|---|---|
| 0 | `/proc/mount/dev/pci` | `pci-sh7785` | `io-display`, `dev-sysregs`, `dev-dspipc`, `io-usb`, `mount`×2, `ndr`, `dev-ssi-hbfpga` |
| **1** | **`/proc/mount/dev/mlb/mod3`** | **`dev-mlb`** | **⚠ none** |
| 2 | `/proc/mount/dev/io-display` | `io-display` | `layermanager`, `dev-videoctrl` |
| **3** | **`/proc/mount/dev/mlb/mod2`** | **`dev-mlb`** | **⚠ none** |
| **4** | **`/proc/mount/dev/ipc/ioc/ch2`** | **`dev-ipc`** | **`/usr/HBproject/CicHighEceUsaRoot`** |
| 5 | `/proc/mount/dev/ipc/ioc/ch5` | `dev-ipc` | `ndr` |
| **6** | **`/proc/mount/dev/ipc/ioc/ch6`** | **`dev-ipc`** | **`vdev-tunnelipc`** |
| **7** | `/proc/mount/dev/tunnelipc` | `vdev-tunnelipc` | **`vdev-eeprom`** |
| 8 | `/proc/mount/dev/eeprom` | `vdev-eeprom` | *(none declared — app opens paths directly)* |
| 9 | `/proc/mount/dev/videoctrl` | `dev-videoctrl` | `dev-videowatchdog` |
| 10 | `/proc/mount/dev/snd` | `io-audio` | `startl6sss.sh` |
| **11** | `/proc/mount/dev/sysregs` | `dev-sysregs` | `dev-mlb`, `dev-ipc`, `io-audio`, `dev-dspipc`, **`CicHighEceUsaRoot`**, `devb-eide-hbfpga`, `devc-ser8250hb`×2, `vdev-flexgps`, `dev-nvram`, `dev-spi-hbfpga`, `dev-adjmanager`, `ndr`, `dev-ssi-hbfpga` |
| 12 | `/dev/dspipc/dra300.0/command_00000011i` | `dev-dspipc` | `io-media-margi` |
| 13 | `/proc/mount/dev/mv2trace` | `dev-mv2trace` | `CicHighEceUsaRoot` |
| 14 | `/proc/mount/dev/layermanager` | `layermanager` | *(none)* |
| 15 | `/hbsystem` | `multicored` | `BMWOTFagent`, `vdev-flexgps`, `startl6sss.sh`, `vdev-logvolmgr`, `nice` |
| 16 | `/proc/mount/dev/BMWOTFagent` | `BMWOTFagent` | **`HmiMain`** |
| 17 | `/proc/mount/dev/cam0` | `devb-eide-hbfpga` | `srv_drivehandler` |
| 18 | `/proc/mount/dev/dvdplayer` | `srv-dvdplayer` | `srv-mmelauncher` |
| 19 | `/dev/dspipc/dm642.0` | `dev-dspipc` | `srv-dvdplayer` |
| 20 | `/proc/mount/dev/io-media` | `io-media-margi` | `srv-mmelauncher` |
| 21 | `/fs/tmpfs` | `io-fs` | `srv-mmelauncher`, `gracenote_srvr` |
| 22 | `/dev/qdb/mme` | `srv-mmelauncher` | *(none)* |
| 23 | `/proc/mount/dev/mme` | `srv-mmelauncher` | `mme-update` |
| 24 | `/dev/serfpga1` | `devc-ser8250hb` | *(none)* |
| 25 | `/dev/serfpga2` | `devc-ser8250hb` | *(none)* |
| 26 | `/proc/mount/dev/flexgps_update` | `vdev-flexgps` | *(none)* |
| 27–28 | `/mnt/hbdata`, `/mnt/hbdebug` | `srv-hddmgr` | `check_hdd_bst.sh`, `mount`, `ln` / `dumper` |
| 29 | `/proc/mount/dev/pipe` | `pipe` | `nice` |
| **30** | `/proc/mount/dev/nvram` | `dev-nvram` | *(none declared)* |
| **31, 32** | **`/dev/spi1`, `/dev/spi2`** | **`dev-spi-hbfpga`** | **⚠ none** |
| 33 | `/etc/IFS2Ready` | `memifs2` | 39 processes (boot barrier) |
| 34 | `/proc/mount/dev/io-net/ip0` | `io-net` | `mount`×2, `ipf`, `ipnat`, `devc-pty` |
| 35 | `/proc/mount/dev/io-usb/io-usb` | `io-usb` | `vdev-medialaunch` |
| 36 | `/proc/mount/dev/medialauncher` | `vdev-medialaunch` | `mme-update`, `proc_scriptlauncher` |
| 37 | `/proc/mount/dev/mcd` | `mcd` | `srv-mmelauncher` |
| 38 | `/proc/mount/dev/videowatchdog` | `dev-videowatchdog` | *(none)* |
| 39/40/41 | `/mnt/HBpersistence`, `/mnt/EFS_RO`, `/mnt/logistics` | `devf-generic` | many / `CicHighEceUsaRoot`+`HmiMain` / `memifs2` |
| 42–46 | `/mnt/hb{user,cddb,navi,media}`, `/proc/mount/dev/gracenote` | `srv-hddmgr` / `gracenote_srvr` | mme stack, `vdev-logvolmgr` |
| 47, 48 | `/proc/mount/dev/io-net/en0`, `…/en1` | `mount` (devn-micrel8841.so) | `netinit.sh` |
| 52, 53 | `/proc/mount/dev/hddmgr`, `/srv/hbdrv0` | `srv-hddmgr`, `srv_drivehandler` | `srv-mmelauncher` |
| **55** | `/dev/serfpga4` | `devc-ser8250hb` #53 | **`srv-siriustuner`** |
| **56** | `/dev/siriustuner` | `srv-siriustuner` | *(none)* |
| **57** | `/proc/mount/dev/adjmanager` | `dev-adjmanager` | *(none)* |
| 58 | `/mnt/lvm/comif` | `vdev-logvolmgr` | *(none)* |
| **59** | **`/dev/apix0`** | **`dev-ssi-hbfpga`** | **⚠ none** |
| 60–63 | `/mnt/IBASWE1`, `…/ptyp0`, `…/netinit.en0`, `…/DotMmeDotDeleteDone` | `mount`, `devc-pty`, `netinit.sh`, `dotMmeDelete.sh` | `ln`, `inetd`, — |

**Findings from the graph — this is more informative than the process list:**

1. **Every vehicle-network-adjacent interface that *matters* is consumed by exactly one of the two app binaries.** `CicHighEceUsaRoot` holds **#4 (`/dev/ipc/ioc/ch2`)** and **#11 (`/dev/sysregs`)** plus EFS_RO; `HmiMain` holds only **#16 (`BMWOTFagent`)** + mounts/persistence. **There is no interface number that carries "cluster", "HUD", "KOMBI", "vehicle", "speed" or "gong".**
2. **The three bus nodes that could carry vehicle data — #1 and #3 (`/dev/mlb/mod2`,`mod3`), #30 (`/dev/nvram`), #31/#32 (`/dev/spi`), #59 (`/dev/apix0`), #57 (`/dev/adjmanager`) — have *zero declared consumers*.** `declared` is the operative word: `starter.cfg` interface numbers are **start-order gating only**, not access control, so the app may still `open()` them (and provably does for `ch7`, `/dev/eeprom/*`, `/dev/nvram/navi`, `/dev/sysregs/*`, `/dev/inic/flasher`). But nothing in the dependency graph *orders* it behind them.
3. **The single richest vehicle-data interface is `#4` = `/dev/ipc/ioc/ch2`**, held by the app. That is the IOC gateway link.
4. **#0 (`/dev/pci`) has 8 consumers**, i.e. everything talks to the FPGA directly; **#11 (`/dev/sysregs`) has 14**, i.e. the FPGA register file is the shared control plane.
5. There is **no orphan requirement** (nothing `Requires` an interface nobody provides), and only `/bin/checkpersistency.sh` is a true leaf.

---

## F. Strings evidence in the binaries

Sources: `carve/x/013_0x56d000.elf` (`CicHighEceUsaSecond`, 34,553,856 B, 238,562 strings) and `carve/x/033_0x2989000.elf` (`HmiMain`, 19,611,648 B, 115,952 strings); framework libs at `carve/x/{167,168,169}_*.elf`.

```bash
strings -a -n 5 013_0x56d000.elf > app.strings   # 238562 lines
strings -a -n 5 033_0x2989000.elf > hmi.strings # 115952 lines
```

### F.1 Hit counts (raw, before interpretation)

| token | app | hmi | what it really is |
|---|---|---|---|
| `CPxyVehicle` | **0** | **599** | RTTI/mangled names of HMI's vehicle proxy; **not in the app at all** |
| `CStbVehicle` | 0 | 0 | does not exist |
| `KOMBI` | 45 | 45 | mostly German nav-manoeuvre enum names (`SACT_*_KOMBI`) — see F.4 |
| `Kombi` | 125 | 251 | real cluster interface (F.3) |
| `InstrumentCluster` | 0 | 32 | HMI `CHmiInstrumentClusterApp` (F.5) |
| `Cluster` | 17 | 37 | **⚠ app: all 17 are `CGdbCluster` = navigation map tiles. False friend.** |
| `HUD` | 138 | 153 | real HUD FBlock family (F.2) |
| `HeadUp`/`Headup` | 0 | 1/1 | only `onBtnActionActivationHeadup` (mangled) |
| `FBlock` | 269 | 80 | the FBlock/FktID layer |
| `FktID` | 60 | 11 | ditto |
| `mlb` | **0** (all hits are `WmlButton`/`HtmlBase` noise) | **0** | **the apps never name MLB** |
| `CAN` (word) | 12 real | 0 | F.6 |
| `K-CAN` | 2 | 0 | `K-CAN Leitungsfehler`, `K-CAN Control Module Bus OFF` |
| `qkcp` | 12 | 0 | `/dev/shmem/qkcp_status`, `qkcp_init` … (media transcoder, §C.3) |
| `gateway` | 30 | 6 | `DiagnosticGatewayController` family + `fGATEWAYTABLE` variants |
| `MCGW` | 15 | 0 | `requestControlMCGW` … F.6 |
| `mostoverip` | 14 | 0 | real TCP service, §B.6 |
| `MOST` | 813 | 118 | the whole MOST stack |

### F.2 `HUD` — the HUD hangs off the KOMBI (grouped)

`HmiMain` mangled/RTTI evidence, verbatim:

```
CPxyHUDInterface          m_FactoryInstID_CIC        FACTORY  CLASSINFO
   CControlHUD   CStatusHUD   CControlHUD2   CStatusHUD2   CControlHUD2KOMBI   ← literal "HUD 2 [via] KOMBI"
CPxyHUD_Terminal          m_FactoryInstID_Kombi      FACTORY  CLASSINFO
   CAdjustHUD    CHUDSelection
CStHUDController          (a stub the *HMI registers* → it serves these to the car)
   onAdjustHUD  onStatusHUD  onStatusHUD2  onStatusClamp  onHUDSelection
   onGaOperationHeightHud  onGaOperationBrightnessHud
   onGaOperationRotationBrightnessHeightHud
   onVisibleCntDisplayBrightness
   onBtnActionActivationHeadup
   onBtnActionInfoSelectNavigation / CCMessages / SpeedLimitInfo / TurnSignalInfo
   onBtnActionInfoSelectDriverAssistence / IBrakeDistanceInfo / MView
CStHUDActivationBookmark   onClampStatus  onHUDSelection
CSIDI_Settings_HUD         CSpeechDialog_SETTINGS_HUD
COMINGSTREET_KOMBI_HUD
CStMDriveController::onLstActionMDriveHUD   CStMDrive2Controller::onBtnActionHUD / onCtHUDVisible
```

Read plainly: there are **two distinct HUD FBlocks** — `HUDInterface` whose *factory instance is the CIC*, and `HUD_Terminal` whose *factory instance is the Kombi* — plus a function explicitly named **`CControlHUD2KOMBI`**. The CIC therefore *does* talk HUD, and it does so **both directly (HUDInterface) and via the cluster (HUD_Terminal / HUD2KOMBI)**.

### F.3 `Kombi` — the cluster data contract (grouped)

**App → cluster** (in `CicHighEceUsaSecond`):

```
CHBLogFuncKombiInterfaceOperationBordcomputer      ← on-board-computer FBlock
   OperationBC1_Keine_Aenderung / OperationBC2 / OperationLimit / OperationMemo / OperationStopWatch
CHBLogFuncKombiInterfaceCalculatedNaviKI
   Dist_Berechnung_der_Distanz_durch_Navi / AmPm_not_used
mLogDevKombi     …   mLogDevKombiLow               ← TWO logical devices: cluster HIGH and LOW
[%s::doKombiConnected:%d]
[%s::onRG_DistanceToNextDestinationUpdate:%d] !mLogDevKombi.getOperationBordcomputer().send()
[%s::onRG_TimeToNextDestinationUpdate:%d] !mLogDevKombi.getCalculatedNaviKI().send()
CXfcdKombiInterfaceClient::xfcdUpdate_ShowTimeDate  year %04d month %02d day %02d …
CXfcdLogDevListener: m_LogdevKombiIF.setNotification failed / m_LogdevKombiIFLow…
CKombiResolutionChangeFSM   %sInitializing KombiResolutionChangeFSM
CGMapLayerManagerImpl::requestCommitKombiUpdate: CALL requestComitUpdate
CPCab2KombiAdapter, Dist. %d   /   CPAgKombiEFI::doGetCruisingRange - request sent
CKombi_TMCInterface{Proxy,Stub,RequestEvent,ResponseEvent}
[CPortationMasterStatusManager::taskPrerequisitesDrivingOrStanding] … vehicleFBlockConnected: %hu
```

**Cluster → HMI** (`CPxyKombiInterface` = HMI *consumes* these):

```
CPxyKombiInterface::CShowTimeDate
CPxyKombiInterface::CRangeTankStatus
CPxyKombiInterface::CBordcomputerAverage
CPxyKombiInterface::CBordcomputerStatus2
CPxyKombiInterface::CUnitSpeedSpeedometer          ← the cluster's speedometer value
CPxyKombiInterface::CKombiExternalDisplay
CPxyKIListBasic   m_FactoryInstID_EntryHU_CHAMP2    ← CIC pushes a text list into the cluster
CPxyKIListBasic::CKIListInfo / CKIListContent / CKIListPosition / CKmIndicator
CStKombiMiscFkts  CStKombiMiscFktsRueko             ← HMI registers these FBlocks
   [HMI] creating and registering KombiMiscFkts fblock (Rueko)
CPeerICWindow::updateKombiMiscFkts    CPeerICLowWindow::updateKIListBasic
CHmiICProcUnit::onKmIndicatorTimerEjjt
```

`KOMBI` in ALL CAPS, in the **app**, is almost entirely **navigation manoeuvre-name enums destined for the cluster display**, e.g.:

```
SACT_ABBIEGEN_KOMBI  SACT_KREISELNORMAL_KOMBI  SACT_BABAUFFAHREN_KOMBI  SACT_AUTOZUG_KOMBI
SACT_3GABELUNG_KOMBI  SACT_FAEHRE_KOMBI  SACT_ZIELERREICHT_KOMBI_{KREISEL,KREUZUNG,PLATZ,QUERSTR,NIX}
SACT_TIMEDOMAIN_KOMBI  TS R_F2_60_1A_80_KOMBI_IDENT
REACHED MAX_ITEMS FOR KOMBI --> truncating roads
DRIVE_COMBI FAHREN_KOMBI
```

…and the HUD-relevant coding gates:
```
coding value fGUIDING_KOMBI_HUD invalid
coding value fGUIDING_KOMBI_HUD not known/set %d
coding value NCoding::gHMI::fCOMINGSTREET_KOMBI_HUD invalid
COMINGSTREET_KOMBI_HUD active / inactive
suppressed coming street due to coding fCOMINGSTREET_KOMBI_HUD inactive
coding value fKOMBI_CIC failed
TDA_CW: coding value fKOMBI_CIC failed
NEW KOMBI SOFTWARE active
::theCodingValue=0x%X - vKOMBI_LOW: %s
```

Note `coding value fKOMBI_CIC failed` and `TDA_CW:` — **the cluster-side behaviour of this head unit is selected by coding**, which is exactly why §G matters.

### F.4 `CPxyVehicle` — 271 distinct signals, HMI-only

The 599 hits are RTTI strings of the form `N11CPxyVehicle<len>C<Name>E` → nested type `CPxyVehicle::C<Name>`. 271 unique signal names. Family histogram:

```
Speed      18   CarSpeed, CarSpeed2, CValueSpeedIndicator, UnitSpeedSpeedometer…
Brake      14   BrakePressure, ContactBrakepedalDME…
Window     12   WindowRegulatorDRD / DRDE / PSD / PSDE…
Door       10   BackDoor, VehicleDoorSwitchState, DoorSwitch…
Light       8   DSCLight, ConfigShiftLights, Inclination…
Seat        6   BeltLockSeatOccupancyPS/PSE…
Steering    6   SteeringAngleDriver, SteeringWheelAngle…
Belt        6   BeltContacts…
Mileage     4   Mileage, MileageKM…
Ignition    4   IgnitionKey, IgnitionKeyControl
Temp        4   EngineTemperature…
GearBox     3   GearBox…
Battery     3   Battery…
Crash       3   Crash          ← crash detection
VehicleDyn  4   VehicleDynamicEngine/Config/Scaling
Units       6   CurrentUnitsConfig/Status/Ext
Wiper       3   OperationWiperSwitch
Sunroof     3   Sunroof
Cruise      3   ClosedLoopSpeedControlCruiseControl
Dimmer      1   Dimmer
Velocity    2   YawVelocityVehicle, AngularVelocity
Plus: LongitudinalAccelerationMassCenter, LateralAccelerationMassCenter,
      VehicleDynamicHistory, EmergencyCallAutoTrigger, PDCAcousticMessage,
      RemoteControlSignals, SecondsCounterSysFct, DayNight_ChangeOver,
      PositionFoldingtopCabrioStatus, RequestParkConsumer, CZVStatus (central locking)
```

Longest names in the set are pure coding-variant keys, e.g.
`CPxyVehicle::CRSE_TVKHIAvailability_CIC_MID_PL4` and
`CPxyVehicle::CConfigRainDeviceSensitivity`.

**Grouped meaning:** `CPxyVehicle` is the HMI's read-only view of body/engine/chassis state, and it lives **exclusively in `HmiMain`**. The app does *not* have it; the app has `CXfcdVehicleClient` and `CPVehicleMileageConsumer` instead:

```
CXfcdVehicleClient::processEvent … FBlockKey = 0x%04X
CPVehicleMileageConsumer::processEvent, log dev event, REASON: 0x%X! FBlockKey: 0x%X, Function: 0x%X
CPVCMSecondCounterConsumer::processEvent … FBlockKey = 0x%04X
```

### F.5 `Cluster` — a false friend worth stating explicitly

```
app:  CGdbCluster::berechne_kachel_bereich / kachel_header_zu_id / setze_such_tabellen_eintrag
      CGdb::getClusterIdFromTileID      Cluster %u,%u,%u, size%u*%u: tile table entry %d is invalid
      R:\platform\common\isdb\gdb\main\private\CGdbCluster.cpp
```
`Cluster` in the app means **navigation map tile clustering**, nothing to do with the instrument cluster.

The *real* cluster HMI app is `CHmiInstrumentClusterApp` in `HmiMain`, with a full OTF plugin interface — i.e. **the CIC can render an "instrument cluster" HMI page**, which is a *display* app, not the cluster's own instrument panel:

```
CHmiInstrumentClusterApp   HmiIC_CHmiInstrumentClusterApp_*
   run  showMenu(%u)  openCurrentState  backupsettings  restoresettings
   onICControllerEvent  onCallStateStatus  onPowerModeChanged  onTelephoneButtonPressed
   onISpeechTalkingHeadStatus  onSVSHideTimer  onDisplayOffTimer  onModeChanged
InstrumentCluster   NULL != m_pAppInstrumentCluster
```

### F.6 CAN / gateway / MCGW — see §C.5 and §C.7 for full quotes

The eleven decisive strings again, grouped:

- **Routing:** `mTesterMap.insert 0x%X TCP/CAN`, `… Routing %x`, `targetaddress not in TesterMap`, `SourceAddr 0x%X | TargetAddr: 0x%X | %d`
- **Gating:** `Can is not active. Not sending CAN-Message to MOST`, `Can is not active. Not sending Message to CAN`, `Broadcast from MOST not routed to CAN`, `Msg to %x dropped GW Disabled`
- **Path:** `SendDiagnosisDataToCan`, `writeByteStreamToIpc`, `SendDiagnosisDataToEthernet`, `Dropped Response from CAN special Case to send Commands to IOC`
- **Identity:** `K-CAN Leitungsfehler`, `K-CAN Control Module Bus OFF`, `COMPONENT:IOCGATEWAY`

### F.7 The 80 FBlock proxies in `HmiMain` — the complete vehicle-data surface

Reconstructed from `_ZN<len>CPxy<Name>7FACTORYE` (each `CPxy*` is a *consumer* of one FBlock):

```
CPxyAmFmTuner  CPxyAudioAmplifier  CPxyAudioDiskPlayerChanger  CPxyAudioMaster  CPxyAuxiliaryInput
CPxyAuxiliaryInputAnalog  CPxyBluetooth  CPxyBrowser  CPxyCameraNightVisionL6
CPxyCameraNightVisionRueko  CPxyCameraRearView  CPxyCameraSideView  CPxyCameraTopView
CPxyCANDevicesDriverAssistance  CPxyCANDevicesHybrid  CPxyCANDevicesParkingFunctions
CPxyCANDevicesRR4  CPxyCANDevicesSeatBackWidth
CPxyCCSVirtualFBlock  CPxyCECenterStack  CPxyCEFondCommander  CPxyCentralControlSystem
CPxyClimate  CPxyConnectionMaster  CPxyControlElementsCL  CPxyControlElementsEC
CPxyControlElementsMFL  CPxyControlElementsRSE
CPxyDABTuner  CPxyDataComIP  CPxyDataCommunication  CPxyDebugApplication  CPxyDiagJob  CPxyDiagJob2
CPxyDiagnosis  CPxyDUMM  CPxyEarlyVideoControl  CPxyGeneralPhoneBook  CPxyHMIControl
CPxyHUD_Terminal  CPxyHUDInterface  CPxyISpeech  CPxyISpeechTTS  CPxyKIListBasic
CPxyKombiInterface  CPxyManMachineInterface  CPxyMapControl  CPxyMassStorageControl
CPxyMonitor  CPxyMPEG_TS_Decoder  CPxyMultiMediaPlayer  CPxyNavigation  CPxyNavigationInfo
CPxyNetBlock  CPxyNetwork  CPxyNetworkMaster  CPxyPersonalRadio  CPxyPIM  CPxyRemoteApplication
CPxySatRadio  CPxySatRadio4  CPxyServices  CPxySoundApplications  CPxySWUpdate
CPxySystemFunctionFollowingMaster  CPxySystemFunctionPIA  CPxySystemFunctionPowerMode
CPxySystemFunctionSWT  CPxySystemFunctionSWTActivationList  CPxyTelematicAssistECall
CPxyTelematikTCU  CPxyTelephone  CPxyTeleX  CPxyTiTelematics  CPxyTollCollect  CPxyTVTuner
CPxyVehicle  CPxyVideoConnectionMaster  CPxyVideoSink  CPxyVideoSwitch
```

Vehicle-relevant subset: `CPxyVehicle`, the five `CPxyCANDevices*`, `CPxyKombiInterface`, `CPxyKIListBasic`, `CPxyHUDInterface`, `CPxyHUD_Terminal`, `CPxyClimate`, `CPxyCentralControlSystem`, `CPxyControlElementsMFL/@EC/@RSE` (steering-wheel / door / rear-seat controls), `CPxyNetworkMaster`, `CPxyNetBlock`, `CPxyManMachineInterface`, `CPxyDiagnosis`, `CPxyDiagJob*`, `CPxyDUMM`.

### F.8 The HMI's server-side surface (47 registered stub controllers)

From `_ZN<len>CSt<Name>7FACTORYE`:

```
CStAirLamination{CoDriver,}Controller  CStAlbvPopupController  CStBackdoorAngleController
CStClimateController  CStClimateDirectHeatingBookmark  CStClimateFondClimateController
CStClimateMSAController  CStDSCController  CStDateTimeController  CStDisplayController
CStDoorLockingController  CStECOConfigBookmark  CStExternalAppController
CStFDSConfigurateController  CStFDSEcoController  CStFDSSportController  CStFormatController
CStHUDActivationBookmark  CStHUDController  CStIBrakePopupController
CStKombiDisplayController  CStLightController  CStLimitController  CStLoadingController
CStMDrive2Controller  CStMDriveController  CStMKeySettingsController  CStMainController
CStPIAController  CStPiaPopupController  CStPopupAirLaminationController
CStPopupFDSController  CStPopupFDSEcoController  CStPopupFDSSportController
CStPopupSeatHeatingController  CStRearSeatController  CStSWUpdateBookmark
CStSeatHeatingController  CStSeatHeatingFondController  CStSnowChainsController
CStSnowChainsPopupController  CStSoftwareUpdateController  CStSoundController
CStSpiritOfEcstasyController  CStSportBookmark  CStUnitsController
```

`CStKombiDisplayController` and `CStHUDController` are the two that matter: **the HMI is the *server* for cluster-display content and HUD control**, and *simultaneously* the *client* of `CPxyKombiInterface`/`CPxyHUDInterface`. That asymmetry is the whole story of §H.

### F.9 `libCoreFramework.A.so` — the HMI's message bus is **socket-based**

Exported symbols in `carve/x/168_0x4938000.elf`:

```
bmw::ServerSocket::bind(unsigned short)          bmw::ServerSocket::bind(unsigned short, unsigned)
bmw::ServerSocket::accept()  close()  C1/C2/D1/D2
bmw::SocketSupervisor::add(SocketGroup&, ServerSocket&)   add(SocketGroup&, Socket&)
bmw::SocketSupervisor::acceptingServerSockets()  erroneousServerSockets()
bmw::SocketSupervisor::readableSockets()  writeableSockets()  erroneousSockets()
bmw::SocketSupervisor::supervise()  init()  clear()  remove(…)
```

So the `CPxy*`/`CSt*` FBlock layer in `HmiMain` runs over **TCP sockets**, not QNX channels. `libAppFramework.A.so` and `libhmibidi.so` carry the `bmw::Variant`/`bmw::Map<uint,Variant>`/`bmw::Message::setMap` data plumbing and no bus names at all.

---

## G. Vehicle configuration / coding layer

### G.1 The eeprom tree the app reads and writes (verbatim `/dev/eeprom/...` literals from the app)

```
/dev/eeprom/Coding/Cod_Master/{APIX, Audio_System, CAF_ID, ExBox, HMI, System_Adjustment, Telefon_Telematik_Online}
/dev/eeprom/Coding/Cod_Backup/          /dev/eeprom/Coding/CPS          /dev/eeprom/Coding/Signature
/dev/eeprom/SH4/SH4Params/{MCGW_Disable, NAND_Usage, ResetReason, SDARS_Transport, StorageCorrupted}
/dev/eeprom/IOC/IocParams/TunPersSwitch
/dev/eeprom/DevBlock/{SerialNo, DevBlock_Resv01, DevBlock_Resv02}
/dev/eeprom/Logistic_L4/{AIF/AIF_0, BAF/{HW_Number,HW_Reference,resv_BAF},
                         DAF/{Coding_Idx,DataReference,DataStandNo,Variante_Idx}, PAF/{Diag_Idx,HWStar}}
/dev/eeprom/Logistic_L6/HWE_5
/dev/eeprom/ProdLogistic/{HW_Coding, PartNo, ProdDate, SerialNo, Variante}
/dev/eeprom/Phone/{No_1..No_4, resv_Phone}
/dev/eeprom/Temperature/{Amp,DVD,Fot,Gyro,HDD,SH4}Threshold_{1,2,3}, Blower_MaxRegulated, Temp_RateSilent
/dev/eeprom/TempHistory/StatFan/{FanOff,FanSwitchOn,FanTimeAll,pers5..pers100}
/dev/eeprom/TunerBlock/{hdID, UserTun/{country_code, world_area}}
/dev/eeprom/TempHistory/…    /dev//eeprom//Phone//No_1   /dev//eeprom//ProdLogistic//PartNo
```

### G.2 The write path, and why it is the same path as CAN

```
vdev-eeprom (no args)  ──requires──►  /dev/tunnelipc  ──requires──►  /dev/ipc/ioc/ch6
```
`vdev-eeprom` has **no `-c` config and no `-V/-D` PCI args** — it is a pure front-end on the tunnel. And `vdev-tunnelipc`'s channel map puts **`client_security=7`** and **`e2p_ctrl=3`** on that same IOC link. Both app strings confirm the app reaches EEPROM through them:

```
//dev//tunnelipc//client_security
/dev/tunnelipc/{tuner_str, tuner_ctrl, thermal_ctrl}
```

**Important consequence:** EEPROM (i.e. *coding*, i.e. *cluster/HUD behaviour*) is on the **same IOC gateway MCU link** as CAN. A single-hop failure or a single-party controlling the IOC affects both.

### G.3 `codingtool` — the parameter namespace, measured

`/mnt/EFS_RO/opt/bin/codingtool`, 163,692 B, SH4 EXEC. `NEEDED`: `libsocket.so.2`, `libecpp-ne.so.4`, `libc.so.2` — **it links sockets and C++**, i.e. it is a network/IPC client to a coding service, not a direct EEPROM writer.

> **Correction (2026-12-26, proven).** The "network client, not a direct EEPROM writer" inference is wrong. `codingtool` is a **direct EEPROM writer**. Its dynamic symbol table imports `open`/`read`/`write`/`devctl`/`ConnectAttach`/`MsgSend`/`MsgSendv` and **no** `socket`/`connect`/`sendto`/`recvfrom`; it opens and writes `/dev/eeprom/Coding/Cod_Master/*` and `/dev/eeprom/Coding/Signature` through the `vdev-eeprom` resource manager (strings: `Codingvalue %s::%s::%s written value:%d`, `ERROR: Could not write HB-Coding Data`, `Writing of Coding Values not allowed`). `libsocket.so.2` is a transitive/unused dependency, not evidence of a coding-over-socket path. Coding is EEPROM behind the IOC, in no flash partition. Full analysis and the write-path design: `docs/research/CODING-WRITE-PATH.md`.
>
> **Correction (2026-12-27, proven).** Nor does it write: `set` is switched off in this build ("Writing of Coding Values not allowed", always). It is a reader. `CODING-WRITE-PATH.md` §2.1.

It carries **1,177 distinct coding-parameter names**, of the form `f<UPPER>` (feature flag) and `v<VALUE>` (enumerated value). The ones that decide cluster/HUD/network behaviour, verbatim:

```
HUD:    fHUD_ACTIVATION  fHUD_POSITION  fHUD_ROTATION  fHUD_M  fHUD_DISTANCE_INFO
        fHUD_TURNSIGNAL  fJUNCTION_VIEW_HUD  fGUIDING_KOMBI_HUD  fCOMINGSTREET_KOMBI_HUD
        vL6_KOMBI_HUD  vRUEKO_MIT_HUD  fENT_HUDRIVE_INSTALLED
KOMBI:  fKOMBI_CIC  fKOMBIGUIDING_SCHALTBAR  fBASIS_KOMBI_MMI_LIST  fKOMBI_AR_PRES
        fDEBOUNCE_KOMBI_BASIS  vKOMBI_LOW  vKOMBI_MID  vKOMBI_HIGH  vKOMBI_L6  vKOMBI_L6_NEW
MOST:   vMOST  vMOST_HIGH  fVCARD_OVER_MOST  fMIC_OVER_MOST  fEXTERNER_MOST
        fEXTERNE_MOST_DIAG  vVM_L4_MOST_FKAT
CAN:    vFRANZOESISCH_CAN
GW:     fGATEWAYTABLE
APIX:   gAPIX_CID                     (+ /dev/eeprom/Coding/Cod_Master/APIX)
MISC:   fTERMINAL_UI_PORT   fFAHRGESTELL_NR   fSERVICE_MENUE   fENTWICKLER_MENUE
        fENTWICKLER_MENUE_ASIEN   fEFF_DYN_SPORT_CID   vINSTANCEID__0X00 / __0X01
```

`fTERMINAL_UI_PORT` and `vINSTANCEID__0X00`/`0X01` are the two most operationally interesting: a **coding-selected Terminal-UI port**, and explicit per-component **instance-ID coding** — which is what decides which `InstID` in a FBlockKey a given component answers on (see §B.5).

### G.4 `/opt/bin/config` — the sanctioned feature-flag switch (a ksh script, not a binary)

```
#!/bin/ksh
STATE="" SERVICE="" FLAGDIR=/mnt/HBpersistence
usage: $0 <service> <on|off>
bmwee       NOSTART_BMWEE     neg  start/don't start BMW-EE (default: on)
hmiwatchdog NO_HMI_WATCHDOG   neg  enable/disable BMW-EE watchdog (default: on)
qconn       START_QCONN       pos  start/don't start qconn (default: off)
taco        START_TACO        pos  start/don't start taco (default: off)
csa         START_CSA         pos  start/don't start ChannelSocketAdapter (default: off)
mallocstats MALLOC_STATS      pos  use/don't use libmalloc_stats.so (only valid in measure variants; default: off)
arenacache  NO_ARENA_CACHE    neg  enable/disable RAM arena caching (…)
dealer      DEALER            pos  enable USB navdb update at dealer (default off)
devhmi      DEVHMI            pos  enable development HMI in /mnt/hbdata/Hmi (only valid in measure variants; default: off)
devalpine   DEVALPINE         pos  enable development Alpine binaries in /mnt/hbdata/Alpine (…)
loggps      LOG_GPS           pos  log/don't log GPS low-level signal data (…)
```

Each flag is a file in `/mnt/HBpersistence` tested by `starter.cfg`'s `if-test` processes — e.g. `[67] /bin/if-test -f /mnt/HBpersistence/START_QCONN /bin/qconn`, `[43] /bin/if-test -f /mnt/HBpersistence/START_CSA /mnt/EFS_RO/usr/bin/ChannelSocketAdapter 3`.

**`devhmi on` is documented in the dump as "enable development HMI in /mnt/hbdata/Hmi"** — an officially-provided development HMI hook, gated by a flag file in writable flash.

---

## H. Verdict

### H.1 Which physical transports actually carry cluster and HUD data

| peer | transport | proof |
|---|---|---|
| **KOMBI (instrument cluster)** | **MOST — FBlock/FktID logical devices**, not a wire. Two logical devices (`mLogDevKombi`, `mLogDevKombiLow`). No dedicated `/dev` node, no UART, no SPI, no APIX, no LVDS. | `CHBLogFuncKombiInterface{OperationBordcomputer,CalculatedNaviKI}`, `mLogDevKombi{,Low}`, `CXfcdKombiInterfaceClient`, `CPxyKombiInterface`, `CStKombiMiscFkts`, `CPxyKIListBasic` |
| **HUD** | **MOST, and *through the KOMBI*.** Two FBlocks: `HUDInterface` (factory instance = **CIC**) and `HUD_Terminal` (factory instance = **Kombi**). One function is literally `CControlHUD2KOMBI`. | `CPxyHUDInterface::m_FactoryInstID_CIC`, `CPxyHUD_Terminal::m_FactoryInstID_Kombi`, `CControlHUD2KOMBI`, `CStHUDController` |
| **CAN-sourced vehicle data** (speed, dimmer, doors, PDC, hybrid, crash…) | **MOST FBlocks re-published by the CIC**, whose upstream is **byte streams over the FPGA IOC link** to the gateway MCU. **No CAN controller exists on this board.** | §C |
| the CIC's *own* display | Fujitsu **Carmine** (`10cf:202b`) → FPGA **LVDS** (`DisplEna/PixClkPol/ScreenSel/VShift` @ `0x4A0000`, `0x4A0008`) → one panel. Second LVDS channel + APIX are present in hardware, **not started / not configured**. | `io-display -dvid=0x10cf,did=0x202b`, `carmine-l6-7534-*.conf` (single `disp0:`), `dev-ssi-hbfpga` absent from `pidin.txt` |

**The physical bearing surface is two buses and nothing else:**
```
FPGA MLB block  (PCI 10EE:7534 @0x80000, IRQ 8)  →  /dev/mlb/mod2,mod3  →  devn-mlb.so  →  io-net  →  en6 (mtu 1008)
FPGA IPC block  (PCI 10EE:7534 @0xB0000, IRQ 10) →  /dev/ipc/ioc/ch1..7 →  IOC gateway MCU → CAN / tuner / EEPROM / thermal / security
```

### H.2 Could the user's own code observe or inject this traffic without modifying BMW binaries?

**Yes — and in one case using a tool BMW/Harman already shipped on the unit.**

| path | what it gives | how, concretely | risk of modifying BMW code |
|---|---|---|---|
| **1. `/dev/ipc/ioc/ch2` via `ipc-test`** ★ | **raw read/write of the IOC link — the exact channel that carries CAN diagnostic byte streams, tuner, thermal, and (via ch6) EEPROM** | `/mnt/EFS_RO/opt/bin/ipc-test iocecho.ipc` — or your own `.ipc` script: `open(0, /dev/ipc/ioc/ch2, RDWR)` / `read(0,0,N)` / `write(0,0,1, …)`. `iocecho.ipc` already ships doing exactly this. `ipc-test` links **only `libc.so.2`** and its command set is `open/close/read/write/readWithThread/writeWithThread/wait/setPriority/verbose/startup/shutdown/printStatistics`. | **none** — no BMW binary touched; `/mnt/EFS_RO` is read-only, `/mnt/hbuser` and `/mnt/HBpersistence` are `drwxrwxr-x` |
| **2. `MOIPSPY` / `MOIPSPYLOGNAME`** ★★ | **a MOST message sniffer already compiled into `CicHighEceUsaSecond`** — `CISMOIPSpy` with `Configuration_Packets / MOSTMessage_Packets / NetworkStatus_Packets / DeviceID_Packets / SynchChannel_Packets / ProtocolVersion` counters | set the two env vars for the app process. `starter.cfg` has a first-class `<EnvironmentTable>` + per-process `<RequiresEnvironment>` mechanism (currently 6 entries, all `MALLOC_*`/`MM_*`), so this is a **config-only** change to `/etc/starter.cfg` (RAM-backed, lost on reboot) or a launch-time `export` over telnet/FTP. | config only; **binary untouched**. Persisting it means rebuilding `fs0p2` (see the prior report's §5.3) |
| **3. `mostoverip` TCP server** | the app already runs `MostOverIPService … listening on TCP Port %5u`, speaks `MOIP Protocol V%d.%d`, and exposes `DevNewInstance FBlk 0x%x,0x%x %s` registry events plus `dumpAll / dumpProxyDevices / dumpLocalLogDevRegistry` debug hooks | connect a TCP client to the port and speak MOIP V1.x. **Port not pinned down** (see H.3). | **none** |
| **4. `en6` as an IP interface** | MOST traffic already appears as IP on `160.48.199.227/25` with a `/16` route | any socket client; the app itself does this (`libsocket.so.2` is in the app's `NEEDED`, `/dev/io-net/en0`,`en1` literals, `[dia-tp] New TP Ethernet connection opended`) | **none** — but `libsocket.so.2` is **missing from the dump**, so you cannot *compile* a new client without the QNX 6.3.2 SDP |
| **5. `/dev/mlb/mod2|mod3` directly** | **would** give the raw MOST RX/TX rings | **possible** (the nodes exist, live, and have zero declared consumers), but **nothing in the dump documents the ioctl/message format** — `dev-mlb`'s binary is absent and `devn-mlb.so` only shows the *client* side (`open`, `readv`, `writev`, `devctl`) | you'd be reverse-engineering an undocumented ABI |
| **6. `libCoreFramework` `ServerSocket`** | the HMI's FBlock layer is **TCP**, not QNX IPC | `bmw::ServerSocket::bind()/accept()`, `bmw::SocketSupervisor` | port unknown; protocol = `bmw::Message` + `bmw::Map<uint,Variant>` (documented only by its mangled exports) |
| **7. `/opt/bin/config devhmi on`** | enables a **development HMI from `/mnt/hbdata/Hmi`** | `config devhmi on` writes the flag file into `/mnt/HBpersistence` | sanctioned switch, no binary change |

**What is NOT available:**

- **No way to read or inject CAN frames at the CAN level.** There is no CAN controller, no `io-can`, no socketCAN-equivalent, no CAN `/dev` node. Whatever you inject at `/dev/ipc/ioc/ch2` is *IOC byte-stream protocol*, and its framing is **undocumented in the dump** (`[csmc] Data from IOC: MsgId: 0x%02x, MsgSeq: 0x%02x, ErrCode: 0x%02x, Len: 0x%04x` is the only decoder hint).
- **No way to inject into the KOMBI/HUD FBlock layer from a third process** unless you speak either MOIP (port unknown) or `libCoreFramework`'s socket protocol (port unknown), or get `starter.cfg` to place you as a peer.
- **The app's internal service bus is not exposed.** `CicHighEceUsaSecond` uses a *different, older* framework from the HMI: `SP*` service interfaces (`SPDiagnosticMostController`, `SPDiagnosisTPRouter`, `SPDiagnosticCidController`, `SPDiagnosticPanelController`, `SPControlElements`) with `CSP*Impl`/`CSP*ClientBase` and `SG*` service groups — the "Hydra / Scalable Platform" layer (`R:\platform\devctrl\interface\hydra\src\private\CGWorkerThread.cpp`). None of these is exported as a QNX resource-manager node.

### H.3 What is impossible from this dump, and what artefact would settle it

| # | open question | why the dump can't answer | artefact needed |
|---|---|---|---|
| 1 | **The MoIP TCP port** | numeric constant, not a string; `netstat.txt` lists 11 listeners but has no per-socket process attribution | `pidin -F "%a %N %J"` or `netstat -a -n` + `/proc/<pid>/` on the unit |
| 2 | **`en6`'s owner** | no `nicinfo` capture; `dev-mlb` binary absent | `nicinfo` output, or `ls /proc/io-net` |
| 3 | **`dev-mlb`'s ioctl/message ABI** | binary **ABSENT** from every artefact | `/usr/bin/dev-mlb` (and `/usr/bin/dev-ipc`, `/usr/bin/dev-sysregs`) as byte-exact copies |
| 4 | **Who is MOST timing master** | only absence-of-evidence + the app's client role | `dev-mlb` binary, or a MOST protocol trace |
| 5 | **Numeric FBlock IDs / InstIDs** for `HUDInterface`, `KombiInterface`, `Vehicle`, `CANDevices*` | compiled catalogue; only *names* survive as strings | disassembly of the `FACTORY`/`CLASSINFO` data tables — or simply the runtime output of `HBDebug_systemservice_mostoverip_server_dumpAll` / `…_dumpInternalDeviceRegistry`, which prints the resolved registry |
| 6 | **The `/usr` and `/lib` the unit actually booted** | prior report gap #1/#2 — `/lib` never copied, live `/usr/bin` partial | `tar` of `/lib`, `/lib/dll`, `/usr/lib`, `/usr/bin` |
| 7 | **`CicHighEceUsaRoot`** — the binary that pid 14 was actually running | only `…Second` is in `fs0p2`; a *second* copy (`…Second`, pid 29) was also running | byte-exact copy of `/usr/HBproject/CicHighEceUsaRoot` |
| 8 | **`srv-starter-QNX`'s live package state** | on-disk `RequestState` provably disagrees with `pidin` for ≥5 packages | `cat /dev/starter/...` or the starter's persisted state file |
| 9 | **IOC byte-stream framing** | no `.h`, no spec, only log format strings | IOC firmware image or its protocol header |
| 10 | **`fGATEWAYTABLE` / `va_GATEWAYTABLE_{l6_mue,f25,l7}` contents** | these are HMI *variants*, not files in the dump | the variant set from `/mnt/EFS_RO` or the coding DB |

### H.4 One-line answer to the user's question

> The CIC is not wired to the cluster or the HUD. It is wired to **one FPGA that presents two buses**: an **MLB/MOST block** that io-net exposes as the IP interface `en6`, and an **IPC block** to an **IOC gateway MCU** that owns CAN, the tuner, thermal, security and the EEPROM/coding store. The cluster and HUD are **MOST peers** reached purely as **FBlockKey(16-bit)+FktID(12-bit)** messages — the CIC pushes cluster content (`KombiMiscFkts`, `KIList`, `CalculatedNaviKI`, `OperationBordcomputer`) and HUD control (`HUDInterface`), and receives cluster state back (`CPxyKombiInterface::CUnitSpeedSpeedometer`, `CRangeTankStatus`); the HUD is doubly indirect, with `HUD_Terminal`'s factory instance being the **Kombi**, not the CIC. **CAN never touches this board**: no CAN driver exists, `libbmwqkcp.so.1` is a media transcoder not a CAN library, and CAN arrives as byte streams over `/dev/ipc/ioc/ch2` which the app then re-publishes as `CPxyCANDevices*`/`CPxyVehicle` FBlocks. To observe or inject, the two zero-modification routes are **`ipc-test` on `/dev/ipc/ioc/ch2`** (a shipped Harman tool) and the **`MOIPSPY` env switch** that dumps MOST traffic from inside the app.

---

## I. Outside knowledge, not verified here

Everything below is domain background I leaned on; **none of it is a dump finding** and each is stated only to keep the report readable:

1. That "MOST25/MOST50/MOST150" and "INIC" are BMW's MOST physical layer / transceiver, and that `MAMAC`/`MEP`/`MDP`/`PCTP` are MOST-family layer names. **The dump only gives me the names and 16-bit addressing**, plus `MicMostEn`, `IrqMlbToHost`, `InicRst/InicBootMode/InicStartI2C/InicIrqSwitch` in the FPGA register file, and `/dev/inic/flasher`.
2. That the KOMBI is the instrument cluster and the HUD is the head-up display, and that in BMW F-series the cluster is normally the MOST timing master while the head unit follows. **The dump shows the app as a NetworkMaster *client* and shows a `CControlHUD2KOMBI` function — it does not name the master.**
3. That "K-CAN", "MCGW", "ZGW", "CHAMP2", "RR4" are BMW bus/gateway/module designations. The dump gives me `K-CAN Leitungsfehler`, `MCGW_Disable`, `requestControlMCGW`, `m_FactoryInstID_ZGW`, `m_FactoryInstID_CHAMP2`, `CPxyCANDevicesRR4` — the *names*, not the topology.
4. That `.BR1`–`.BR5` are Harman/Becker audio container extensions and `qkcp` is a transcoder. **I inferred this from `/etc/qkcp_{export,import}.cfg` + the 11-function symbol set, which is strong, but I have not seen a codec spec.**
5. That `0x10cf:0x202b` is a Fujitsu "Carmine" graphics controller. The dump gives me the PCI IDs, `drivername=carmine`, and `carmine-l6-7534-*.conf` — the *Fujitsu* attribution is outside knowledge.
6. That APIX is an automotive display serial link and that `gAPIX_CID` refers to the central information display. The dump gives me the string `apix`, `baud=1000000`, `offs=0x20000`, the coding key `gAPIX_CID`, and `/dev/eeprom/Coding/Cod_Master/APIX`.
7. That QNX's `io-net`/`devn-*` split-driver pattern is a NIC-driver-DLL + resource-manager pair. The dump *does* prove it for this instance (`io_net_dll_entry`, `drvVariant*`, `nic_*`, `open("/dev/mlb/mod2")`) — so this is only background for the *pattern's name*.
8. That `86,400`-ish EEPROM block sizes and `84992` B (`navi`) / `1020` B (`core`) NVRAM partitions are typical BMW head-unit NVRAM layout. The dump gives the exact `name=,size=` arguments; the "typical" claim is outside knowledge.
9. That the second LVDS channel in the FPGA might be for an optional second/rear display. **The dump proves two LVDS channels exist in the register file and proves `io-display` configures only `disp0:` — it says nothing about what the second channel is for.**
10. That `fTERMINAL_UI_PORT` and `DEVHMI` correspond to BMW's "Terminal mode" and a developer HMI. The dump gives the coding key, the `config devhmi` help text ("enable development HMI in /mnt/hbdata/Hmi"), and `libBMWOTFdrvSocket` — the "Terminal mode" framing is outside knowledge.

---

## J. Commands used (non-obvious ones only)

```bash
# 1. per-process XML + interface table + package table from starter.cfg
python3 - <<'EOF'
import re; d=open('.../info/starter.cfg',encoding='utf-8',errors='replace').read()
pt=re.search(r'<ProcessTable>(.*?)</ProcessTable>',d,re.S).group(1)
for b in re.findall(r'<Process>(.*?)</Process>',pt,re.S): print(b)
EOF

# 2. live liveness (NOT the on-disk RequestState)
awk 'NR>1 && $1 ~ /^[0-9]+$/ {print $1"\t"$3}' .../info/pidin.txt | sort -n | awk -F'\t' '!seen[$1]++'

# 3. FPGA register map from the sysregs config
python3 -c "
import re;d=open('.../etc/sysregs-l6-7534.cfg',encoding='latin1').read()
a={}
for m in re.finditer(r'<device>\s*([A-Za-z0-9_.]+)\s*,\s*(0x[0-9A-Fa-f]+)',d): a.setdefault(int(m.group(2),16),[]).append(m.group(1))
[print(hex(k),len(v),sorted(set(v))[:10]) for k,v in sorted(a.items())]"

# 4. dynamic symbols without .dynsym (the only method that works on these files)
python3 syms.py carve/x/056_0x3e99000.elf          # devn-mlb.so
python3 syms.py carve/x/171_0x49db000.elf          # libbmwqkcp.so.1
#   core of syms.py: walk PT_DYNAMIC -> DT_STRTAB/DT_SYMTAB/DT_HASH,
#   read (nchain) from DT_HASH to get the entry count, then per entry:
#   struct.unpack_from('<IIIBBH', d, symtab + k*16)

# 5. delimited-string scan of a driver's rodata (finds getsubopt tokens + log texts)
python3 -c "
import re;d=open('carve/x/056_0x3e99000.elf','rb').read();i=d.find(b'MLB network driver')
[print(m.group().decode()) for m in re.finditer(rb'[\x20-\x7e]{6,}',d[i-2500:i+2500])]"

# 6. the strings corpora everything in section F is grepped from
strings -a -n 5 carve/x/013_0x56d000.elf > app.strings    # CicHighEceUsaSecond
strings -a -n 5 carve/x/033_0x2989000.elf > hmi.strings  # HmiMain

# 7. enumerate the FBlock proxy/stub surface from RTTI-adjacent mangled names
grep -oE '_ZN[0-9]+CPxy[A-Za-z0-9_]+7FACTORYE' hmi.strings | sed -E 's/_ZN[0-9]+//;s/7FACTORYE//' | sort -u
grep -oE '_ZN[0-9]+CSt[A-Za-z0-9_]+7FACTORYE'  hmi.strings | sed -E 's/_ZN[0-9]+//;s/7FACTORYE//' | sort -u

# 8. prove absence of any CAN stack
awk '$3=="ELF"{print $4}' carve/ifs_table.txt | grep -iE 'can|most|mlb|ipc|spi|ssi|uart|lin|bus'
grep -cE '<device>' .../etc/sysregs-l6-7534.cfg          # 909 register rows, none CAN

# 9. the two zero-modification injection tools
cat  .../mnt/EFS_RO/opt/bin/iocecho.ipc     # open(0,/dev/ipc/ioc/ch2,RDWR) + write/read loop
strings -a .../mnt/EFS_RO/opt/bin/ipc-test | grep -E 'open|write|read|Script file'
```

**Nothing under `private/dumps/` was created, modified, moved, chmod'ed or deleted. No binary was executed or emulated. Nothing was installed.**
