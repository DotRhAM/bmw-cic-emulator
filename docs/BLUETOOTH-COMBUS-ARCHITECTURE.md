# Bluetooth / Combox Architecture — 2012 F13 CIC (QNX 6.3.2, SH4, Harman "BMW L6")

Static analysis only. Nothing here was executed on a vehicle. Scratch work in
`$TMPDIR/opencode/`. Dump roots referenced:

| symbol | path |
|---|---|
| **IMG2** | `private/dumps/flash-20261215/fs0p2.img` |
| **IMG3** | `private/dumps/flash-20261215/fs0p3.img` |
| **LIB** | `private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/` |
| **SECOND** | `$TMPDIR/opencode/carve/Second.elf` (= `CicHighEceUsaSecond`, IMG2 @ `0x56d000`) |
| **HMI** | `$TMPDIR/opencode/carve/HmiMain.elf` (IMG2 @ `0x2989000`) |
| **CFG** | `private/dumps/CICDUMP-20261215-1321/files/etc/etc/starter.cfg` |

---

## VERDICT

**On this car, Bluetooth is NOT in the CIC. It is in an external module (Combox / MULF2), reached over MOST as a "Telephone" logical device.** The CIC is a *client* of that device — it renders the UI, and it talks HFP/AVRCP **as FBlock traffic**, not as HCI.

**The direct-BT chip path does exist in the build, but it is dead code in this build/vehicle.** `libpal_bt.so` (a CSR BlueCore HCI-over-UART host shim) has **no importer anywhere in the dump** — not as `DT_NEEDED`, not as a `dlopen` string. Nothing opens its UART.

| claim | label |
|---|---|
| No process on the unit implements BT (no `bluetoothd`, `io-bluetooth`, `hciattach`, no HCI tty owner) | **PROVEN** — pidin + starter.cfg + whole-dump string scan |
| `libpal_bt.so` is imported by nobody | **PROVEN** — 2 total occurrences of the string in the entire dump, both inside the lib itself |
| `libpal_bt.so` is a CSR BlueCore HCI-over-**UART** host-interface shim | **PROVEN** — imports + `PROJ_PSKEY_*` / `BC01b..BC04` / `UART_DEV` strings |
| The CIC sees "Telephone" as a **MOST logical device** and drives HFP through a MOST plugin | **PROVEN** — `CMHandsfreePlugin`, `FBlockIdTelephone`, `LogDev for Telephone connected` in SECOND |
| The BT radio + HFP/AVRCP peer is the **Combox/MULF2** | **INFERRED** — from the above plus Combox-as-MOST-device strings (see §3); the Combox itself is not in the dump |
| The direct-BT variant is what a **no-Combox** car would use | **INFERRED** — the shim's shape (CSR PSKEY programming + serial) matches an on-board BT module; nothing here proves it ever ran |
| Numeric FBlockID/InstID for `Telephone`, and the HCI baud rate | **UNKNOWN** — see §3 |

---

## 1. Who imports `libpal_bt.so`, and is there a BT daemon?

### 1.1 Nobody imports it (PROVEN)

Full binary-safe scan of every file under `private/dumps/` (937 files, 237 of them ELF)
for the literals `libpal_bt` and `StarRec_PAL_BT_`:

```
   1 libpal_bt   13 StarRec_PAL_BT   elf=True   LIB/libpal_bt.so
   2 libpal_bt   13 StarRec_PAL_BT   elf=False  IMG2
```

Both hits in IMG2 are accounted for and **neither is a consumer**:

1. `0x4c2a1c` — an IFS directory-table entry, `usr/lib/libpal_bt.so`, i.e. the
   filesystem's own file list.
2. `0x417883d` — a `.dynstr` inside **libpal_bt.so itself**. The library is
   embedded verbatim at IMG2 `0x4178000`, length `0x7000`, and
   `0x417883d - 0x4178000 = 0x83d` is its own `DT_SONAME`, which the linker
   placed last in `.dynstr`, after the `DT_NEEDED` entries:

   ```
   libpal_core.so libm.so.2 libsocket.so.2 libasound.so.2 libc.so.2 [libpal_bt.so]
   ```

   Verified: `IMG2[0x4178000:0x417F000] == LIB/libpal_bt.so` byte-for-byte
   (`md5 8e65b2e3fe95eb4e0ebba51a15d60672`, 28672 bytes).

Also checked and negative: `HMI` and `SECOND` (0 hits each), and the shared
libraries in `private/dumps/lib-20261215/` (0 hits).

`libpal_bt.so`'s own `DT_SONAME` / `DT_NEEDED`:

```
SONAME: libpal_bt.so
NEEDED: libpal_core.so  libm.so.2  libsocket.so.2  libasound.so.2  libc.so.2
```

So it depends on **nothing BT-related** and nothing depends on it. There is no
`dlopen("libpal_bt.so")` consumer either — a `dlopen` would require the string
to appear in some other binary's `.rodata`, and it does not appear anywhere
except the two locations above.

**This is the single line that decides the verdict:** the only two occurrences
of `libpal_bt` in the whole dump are the IFS file list and the library's own
SONAME. If the direct-BT path were live on this car, some binary would have to
reference the SONAME a third time.

### 1.2 No BT daemon, no HCI tool, no BT device owner (PROVEN)

Roll-call of `starter.cfg` — the complete set of launched processes — contains
**no** Bluetooth anything. It launches `io-usb`, `io-net`, `io-audio`,
`dev-mlb`, `srv-siriustuner`, `io-display`, `mme`, `HmiMain`,
`CicHighEceUsaRoot`, `gracenote_srvr`, `ndr`, `layermanager`, etc. Grepping the
full `<Name>` list for `bt|blue|hci|tel|phone|modem` yields nothing.

Per-token string scan for BT daemon/tool names across every extracted tree:

| token | result |
|---|---|
| `hciattach` | **0 hits** |
| `bluetoothd` | **0 hits** |
| `io-bluetooth` / `io-bt` | **0 hits** |
| `btsnoop` | **0 hits** |
| `hfp` | **0 hits** |
| `a2dp` | 1 file: **IMG2 only** (inside SECOND, not a daemon name) |
| `avrcp` / `AVRCP` | `sbin/mme` (false positive) ; real hits only in **SECOND**, as media-device capability (`GetAVRCPCapabilities`) — see §3.4 |
| `obex` | `opt/bin/tar` (**false positive** — tar's `obex` string), IMG3. No OBEX service. |
| `spp` | false positives only (`sbin/pppd`, PNG bitmaps, `opt/bin/pci`, `netstat`) |
| `pab` / phonebook | `libthirdparty_icu_3_5_bmw.so` (`phonebook` = ICU/XML contact fields), `icu/icudt35l.dat`, `ResDB.speechtxt` — **data/UI, not a PAB protocol stack** |

Cross-check against `pidin.txt`: no BT/tel process runs. The only radio-ish
processes are `dev-mlb`, `io-audio`, `srv-siriustuner`, `dev-dab*` — consistent
with §3 (BT arrives over MLP/MOST, and audio arrives via `io-audio`).

The UART the shim wants is **present but unowned**:

```
CFG:131   <Name>/dev/serfpga1</Name>     <!-- Interface/liveness entry only -->
CFG:136   <Name>/dev/serfpga2</Name>
CFG:286   <Name>/dev/serfpga4</Name>
```

`grep serfpga1 CFG` returns **exactly one line** — the liveness entry. It is
never passed as an argument to any launched process. The port is created by
`/usr/bin/devc-ser8250hb` (running as pid 25 in `pidin.txt`), which instantiates
the FPGA UARTs at `0x003A0000`/`0x003C0000` — `-b118154` for two ports, `-b57600
-u 4` for another. The driver is the only thing that touches those nodes. A BT
daemon would have to appear as `… -d /dev/serfpga1` and does not.
*(Mapping `serfpgaN` → which unit number is not stated in the config; UNKNOWN,
though `serfpga1` implies unit 1. The shim re-programs the bit rate anyway via
`SerialPortSetBitRate`, so the driver's value is only a starting point.)*

**Note on a decoy:** `private/dumps/live-ftp-20261215/mnt/EFS_RO/opt/bin/pci` contains
the string `Combox` — but the context is the PCI vendor-ID table:

```
Digital Audio Labs Inc\0Combox Ltd\0Globetek Inc.
```

`Combox Ltd` is a real PCI vendor. **This is not the BMW Combox** and must not
be cited as Combox evidence.

---

## 2. The HCI transport: UART, CSR BlueCore, `/dev/serfpga1`

### 2.1 The four exported entry points that matter

The library exports 42 symbols; 13 are `StarRec_PAL_BT_*`:

`ChipInit` `ChipDeInit` `DeInit` `SetConfig` `SetHCITransportParam`
`getHCITranType` `getRadioType` `GetStartupCommandList` `GetShutdownCommandList`
`Query_Diag` `Set_Diag_init` `get_next_action` `GetVersionInfo`

and a **second, complete serial-port API is bundled alongside them**, not
imported from a transport layer:

```
StarRec_PAL_SerialPortOpenByName   StarRec_PAL_SerialPortSetBitRate
StarRec_PAL_SerialPortWrite        StarRec_PAL_SerialPortReadTO
StarRec_PAL_SerialPortFlush        StarRec_PAL_SerialPortClose
```

That set — open by *name*, set *bit rate*, timeout read — is a **UART** API.
There are **no** USB or SDIO transport imports at all: the 28 PLT relocations
resolve to serial + libc only. Confirmed by parsing `DT_JMPREL` (28 ×
12-byte `Elf32_Rela`) and mapping each PLT stub to its GOT symbol:

```
stub 0x1158 -> StarRec_PAL_msleep         stub 0x12fc -> StarRec_PAL_strncmp
stub 0x1174 -> StarRec_PAL_strcmp         stub 0x1318 -> SerialPortWrite
stub 0x1190 -> StarRec_PAL_fopen          stub 0x1334 -> memset
stub 0x11ac -> open                       stub 0x1350 -> StarRec_PAL_BT_getHCITranType
stub 0x11c8 -> memcpy                     stub 0x136c -> memcmp
stub 0x11e4 -> StarRec_PAL_strlen         stub 0x1388 -> SerialPortReadTO
stub 0x1200 -> StarRec_PAL_BT_getRadioType   stub 0x13a4 -> memcpy (2nd slot)
stub 0x121c -> __get_errno_ptr            stub 0x13c0 -> SerialPortFlush
stub 0x1238 -> StarRec_PAL_sprintf        stub 0x13dc -> free
stub 0x1254 -> malloc                     stub 0x13f8 -> SerialPortClose
stub 0x1270 -> SerialPortSetBitRate       stub 0x1414 -> fread
stub 0x128c -> StarRec_PAL_fclose         stub 0x1430 -> getRadioType  [local]
stub 0x12a8 -> write                      stub 0x144c -> StarRec_PAL_strchr
stub 0x12c4 -> SerialPortOpenByName
stub 0x12e0 -> close
```

(All 28 slots listed. Every one is a serial-port call, plain libc, or an
intra-library `StarRec_PAL_BT_*` — none is USB, SDIO, or socket.)

**Transport answer: UART only.** No `usbdi`/`io-usb` symbol is imported. (The
unit *does* ship `devu-ehci.so`, `devu-ohci.so`, `libusbdi.so.2`,
`devc-serusb_prolific` and `usbPowerMonitor`, so a USB HCI path was
mechanically possible — but this shim does not use it.)

### 2.2 The device path and the speed

The two option getters are **compile-time constants**, i.e. the shim ships
hard-wired defaults that a consumer was expected to override:

```asm
1468:  mov #1,r0 ; … ; rts      ; getPortNumOption()  -> 1
1478:  mov #0,r0 ; … ; rts      ; getSpeedOption()    -> 0
```

Config-key strings adjacent in `.rodata` name the knob explicitly:

```
file off 0x4930  "Bluetooth"
file off 0x493C  "BT_ADDR_FILE"          <- BT address (NAP/BD_ADDR) persistence file
file off 0x4950  "USER_PATCH%02d"        <- patch slots
file off 0x4960  "UART_DEV"              <- THE TRANSPORT KNOB
file off 0x496C  "/dev/serfpga1"         <- its default value
file off 0x4A14  "UART_RESET_ACTIVE"     <- reset GPIO/polarity, a second key
```

So: **`UART_DEV=/dev/serfpga1`**, bit rate programmed through
`StarRec_PAL_SerialPortSetBitRate` with the `getSpeedOption()` index (default
index `0`). The concrete baud rate is **UNKNOWN** — it lives in the speed table
that `getSpeedOption()` indexes into, and no consumer exists to select a
non-default index.

This is the *same* FPGA-backed serial port the rest of the unit uses
(`/dev/serfpga1/2/4`), i.e. **the BT chip, if fitted, hangs off the FPGA UART
mux**, not off a dedicated BT bus.

### 2.3 Which side configures what (PROVEN by call graph + data flow)

`StarRec_PAL_BT_SetConfig(param1, param2)` at `0x26e0` does nothing but stash
its two arguments into the library's own globals:

```asm
26e0: … tst r4,r4 ; tst r5,r5        ; both must be non-NULL
2702: mov.l r4,@(r0,r12)             ; [globals+0xC8] = param1
2708: mov.l r5,@(r0,r12)             ; [globals+0xD0] = param2
```

`[globals+0xC8]` is then used as a **function pointer** by every read path:

```asm
2854: (globals+0xC8) -> r1 ; jsr @r2   ; <- injected callback, not a library symbol
```

Callers pass a 256-byte stack buffer and two 4-byte out-slots:

```
callback( r4=stack_buf(0x100), r5=0x100, r6=globals+key_slot, r7=globals+key_slot )
```

and the results are compared with `StarRec_PAL_strcmp` / `StarRec_PAL_strncmp`
against library-internal slots. So the split is:

| side | responsibility |
|---|---|
| **caller (absent)** | owns the config store; installs the read callback via `SetConfig`; supplies the radio type and transport selection; then runs the HCI state machine (`ChipInit` → `GetStartupCommandList` → … → `ChipDeInit`) |
| **library** | supplies the BT-chip command sequences, PSKEY programming, address persistence, and *performs* the UART I/O |

**Nothing installs the callback in this build.** `SetConfig` is exported but
never called — its only possible callers are outside the dump, because the
library has no importer.

### 2.4 The chip family

The command-config strings identify the silicon unambiguously:

```
BC01b   BC02 a   BC02 b   BC02 ROM   BC03 MM   BC03 ROM   BC03 FLASH
BC04 External   BC04 ROM
PROJ_PSKEY_PCM_CONFIG32            PROJ_PSKEY_ANA_FREQ
PROJ_PSKEY_PCM_ALWAYS_ENABLE       PROJ_PSKEY_PCM_FORMAT
PROJ_PSKEY_AMUX_AIO1               PROJ_PSKEY_ENHANCED_POWER_TABLE
PROJ_PSKEY_LC_MAX_TX_POWER         PROJ_PSKEY_LC_DEFAULT_TX_POWER
PROJ_PSKEY_MAX_TX_POWER_NO_RSSI    PROJ_PSKEY_LMP_FEATURES
PROJ_PSKEY_PCM_LOW_JITTER_CONFIG   PROJ_PSKEY_HOSTIO_MAP_SCO_PCM
```

`BC01/BC02/BC03/BC04` are **CSR BlueCore** generations, and `PROJ_PSKEY_*` are
CSR's host-interface PSKEY names (PCM routing, crystal frequency, TX power,
LMP features). `PROJ_PSKEY_HOSTIO_MAP_SCO_PCM` matters: it routes **SCO audio
over PCM**, i.e. the direct-BT variant would carry handsfree audio as PCM into
the audio subsystem (`libasound`, hence that `DT_NEEDED`) rather than through
MOST. This is a full CSR host-interface bring-up shim: exactly what you embed
when a BT module sits on a board's UART.

**Transport enumeration:** the dispatcher result is 6, 7 or 15 (default 6),
from the local `getRadioType()` at `0x2838`; `SetHCITransportParam` accepts the
parameter **only if** that value is `6` or `15`, otherwise it forces the stored
parameter to `0`:

```asm
28b0: … call getRadioType (stub 0x1430)
28c6: cmp/eq #6,r0  ; bt -> accept
28ca: cmp/eq #15,r0 ; bt -> accept
28ce: mov #0,r1     ; else r1 = 0
28d0: mov.l r0,@(r0,r12) / 28d8: mov.l r1,@(r0,r12)  ; [globals+0xCC] = param|0
```

Mapping `6`/`7`/`15` onto the `BC0x` names is **UNKNOWN** from strings alone
(the lookup table is not text-recoverable); what is proven is that the
transport parameter is *gated on radio type*, i.e. the caller tells the shim
which transport to use and the shim validates it against a hardware-identity
enumeration.

---

## 3. What carries BT over MOST — and what `libtnservice.so` is

### 3.1 The MOST address model (from `CIC-VEHICLE-NETWORK-REVIEW.md` §B.5)

The FBlock/FktID catalogue is **compiled into the binaries**, not data-driven
(no `most.cfg`, no table file on disk). The framework's own format strings in
SECOND define the wire layout:

| field | width | layout |
|---|---|---|
| `FBlockKey` | 16 bit | `FBlockID:8 ‖ InstID:8` |
| `FBlockID` | 8 bit | function-block number |
| `InstID` | 8 bit | instance (coding-selected) |
| `FktID` | 12 bit | `Function 0x%.3X` |
| `RoutingAddress` | 32 bit | from the Connection-ID table |

with `%2d - FBlock 0x%.4X Function 0x%.3X`,
`[%03d]:FBlockID: 0x%02X, InstID: 0x%02X`, and
`[dia] SendMostTelegram:: deviceID:0x%04X, FBlockID:0x%02X, InstID:0x%02X, FuncID:0x%04X`.

`Telephone` is one of the compiled-in **named** FBlocks (the review's catalogue
list ends `… Satellite Radio, TVTuner, Telephone`). The name survives as a
string; the **numeric FBlockID is UNKNOWN** — no text-recoverable table.

### 3.2 The phone/BT FBlock in SECOND (PROVEN)

`CicHighEceUsaSecond` contains a compiled-in **HFP handsfree plugin** that
operates on a MOST **logical device**, not on a local BT stack:

```
CMHandsfreePlugin(0x%02X): processEvent called, identify the Telephone LogDev
CMHandsfreePlugin(0x%02X): event received REASON_CONNECTED, LogDev for Telephone connected
CMHandsfreePlugin(0x%02X): event received REASON_DISCONNECTED, LogDev for Telephone disconnected
CMHandsfreePlugin(0x%02X): External Telephone is connected
CMHandsfreePlugin(0x%02X): External Telephone is disconnected
TDA: Not catched MOST ERROR on FBlockIdTelephone Funktion %d
```

Three things follow, in order of strength:

1. **PROVEN** — there is a named MOST constant **`FBlockIdTelephone`** in this
   build, and telephone events are dispatched as **`Funktion`** numbers on it
   (`TDA: … MOST ERROR on FBlockIdTelephone Funktion %d`).
2. **PROVEN** — the telephone is a **`LogDev`** (logical device) that
   *connects* and *disconnects* over MOST, and the plugin is told the device
   **`0x%02X`** — i.e. the phone is a **peer on the ring whose device ID is
   assigned at runtime**, not a peripheral soldered to the CIC.
3. **PROVEN** — it is called the **"External Telephone"**, which is the CIC's
   own word for "not me".

Plus the telephony-adjacent MOST surface: `TDA: TeleXVoiceServiceTrigger`,
`CSPDiagnosticServiceController::requestReadTelephoneNumberSdars`,
`requestReadTelephoneNo1/2/3/4`, `requestWriteTelephoneNo1`,
`requestReadDefaultAccessRecord` — the multi-number telephone-notebook model of
a MOST telephone FBlock.

### 3.3 The Combox as a MOST device (INFERRED, strongly supported)

SECOND contains a **MULF2/Combox plugin** that treats the Combox as a peer
device exposing an `AuxiliaryInput` FBlock instance:

```
CMMulf2AuxPlugin: AuxiliaryInput InstId 0x%02X of Combox ready
CMMulf2AuxPlugin: AuxiliaryInput InstId 0x%02X of Combox ready but iPod/USB unplugged
CMMulf2AuxPlugin: AuxiliaryInput InstId 0x%02X of Combox not ready
CMMulf2AuxPlugin: AuxiliaryInput InstId 0x%02X of combox is connected - notify FctIds
CMMulf2AuxPlugin: combox is used
```

HMI likewise carries `CSpeechDevComboxSnapIn`, `CSpeechDevComboxBase`,
`CDUMMController::onDUMMComboxFBlockActivated`,
`CDUMMController::onComboxStatusUDQ`.

So **the Combox is a MOST device with numbered FBlock instances** whose state
the CIC subscribes to — including a `ComboxStatus` notification. That is the
module the BT radio lives in. **INFERRED**: nothing in the dump contains the
Combox firmware, so the assignment of HFP/AVRCP to the Combox specifically (as
opposed to a separate phone module) rests on the Combox being the *only*
telephony-adjacent MOST device present.

This also explains the whole design cleanly: the CIC never needs an HCI stack,
because the Combox terminates the BT link and republishes the phone as
`FBlockIdTelephone` + `AuxiliaryInput`. `libpal_bt.so` is the fallback for cars
whose coding has no Combox (`MCGW_Disable`-style coding switches exist for other
options; a "Combox present" coding switch is the expected analogue — **UNKNOWN**
whether it lives in `/mnt/EFS_RO/eeprom` coding or in `ResDB.vehicle-*`).

### 3.4 AVRCP is a *remote device capability*, not a local stack

The only AVRCP strings in the build are media-device **capability queries**
handled by MME's device-config layer:

```
GlobalDeviceConfig << request GetAVRCPCapabilities(%llu)
GlobalDeviceConfig >> response GetAVRCPCapabilities: id='%s' | name='%s' | brow…
MmeDevCtrl_deviceConfig_requestGetAVRCPCapabilities
Requests the capabilities of an AVRCP device
… getAVRCPCapabilities(msid=%llu) failed
iPod   AVRCP   (XML media descriptor keys)
```

No `AVCTP`, no `L2CAP`, no `SDP`, no `OBEX`, no `A2DP` codec negotiation
anywhere. The CIC *browses* the player that the phone/Combox exposes; it does
not implement the profile. (Consistent with 3.1–3.3.)

### 3.5 `libtnservice.so` is **not** telephony (PROVEN)

One line: **`libtnservice.so` is the "TNS" *text-to-phonetics* service — a
phonetisation/pronunciation database feeder for speech recognition, not the
telephone service.** It is not BT-related.

Evidence — the exports and strings are a phonetic-text pipeline, and `tn` =
**TNS** (*T*e*N*… *S*ervice), not telephone:

```
SONAME: libtnservice.so
NEEDED: libpal_core.so libparsercreator.so libtools.so libscp_core.so
        libdsr.so libm.so.2 libsocket.so.2 libasound.so.2 libc.so.2
130 exported symbols
```

```
TNS_LoadPhonetics   TNS_PhonetizeFile   TNS_PhonetizeFileWait
sTNS_CBLoadPhonetics  sTNS_CBPhonetizeFile  sTNS_CBPhonetizeFileWait
sTNS_RegisterGCFCallbacks   sTNS_SetPhoneticsPara   sTNS_GetPhoneticsPara
sTNS_CheckClassificator(): No value in "phonetics_para" for TENO_CLASSIFIER_ID …
teno_GetNextPhonetic
INSERT OR REPLACE INTO phonetics_para(key, value) VALUES (?1,?2);
%s(): Phonetic overrun in category=%s, id=%d, ortho="%s"
```

It writes phonetised forms of UI/prompt strings into a SQLite table
(`phonetics_para`) for the speech recogniser (`libsse.so`, and `libdsr.so` — the
DSR `DsrF_*` enroll/recognise API — both in its `DT_NEEDED`). Its
`Telephone`-looking hits are absent — the only `BT_STRING` symbol is a generic
string macro, and `TNS` + `phonetics_para` + `teno_` are decisive. **Do not
reopen "tn = telephone".**

Note for the next pass: `libtnservice.so` shares the `StarRec_*`/`GCFStruct_*`
framework ABI with the audio and HMI services, which is what makes it *look*
like a telephone service at a glance — that is the trap.

---

## 4. The Bluetooth / telephony proxy surface in `HmiMain`

### 4.1 Method: `m_FactoryInstID_<NAME>` is a *provider* declaration

`HmiMain` carries one static per proxy of the form
`_ZN<len>CPxy<Class><n>m_FactoryInstID_<NAME>E`. Cross-checking against the
already-established HUD/HUD_Terminal pair in `CIC-VEHICLE-NETWORK-REVIEW.md`
§F.7 (`CPxyHUDInterface::m_FactoryInstID_CIC`, `CPxyHUD_Terminal::m_FactoryInstID_Kombi`,
confirmed by `CControlHUD2KOMBI`) fixes the meaning: **the name is the MOST
device that *provides* the FBlock the proxy consumes.** So the four proxies in
scope resolve as:

| Proxy | Provider instance | Meaning | Conf |
|---|---|---|---|
| `CPxyBluetooth` | **`CHAMP2`** | Bluetooth FBlock served by the head unit itself | PROVEN (symbol) |
| `CPxyTelephone` | **`ALL`** | Telephone FBlock listened to on *any* instance — provider-agnostic | PROVEN (symbol) |
| `CPxyAudioMaster` | **`CHAMP2`** | AudioMaster FBlock served by the head unit | PROVEN (symbol) |
| `CPxyAudioAmplifier` | **`AMP_TOP`** | amplifier is a **separate MOST device**, not the CIC | PROVEN (symbol) |
| `CPxyTelematikTCU` | **`COMBOXMAIN`** | telematics FBlock served by the Combox | PROVEN (symbol) |
| `CPxyDataComIP` | **`COMBOXMAIN`** | IP bearer (`bpc/acm` NAD stack) supplied by Combox | PROVEN (symbol) |
| `CPxyNavigationInfo` | **`COMBOXMAIN`** | online navi info via Combox | PROVEN (symbol) |
| `CPxyGeneralPhoneBook` | **`COMBOXMAIN_01`** | phonebook store served by Combox, instance 01 | PROVEN (symbol) |
| `CPxyMassStorageControl` | **`COMBOXMAIN`** | Combox USB mass storage | PROVEN (symbol) |
| `CPxyDUMM` | **`COMBOXMAIN_02`** | diagnostic view of the Combox, instance 02 | PROVEN (symbol) |
| `CPxyISpeech` | `COMBOXMAIN_06`, `TEL_MULF_HIGH` | speech dialling, per telephony variant | PROVEN (symbol) |
| `CPxySWUpdate` | `Combox` | SW update over the Combox bearer | PROVEN (symbol) |

The sibling list `m_FactoryInstID_{CHAMP2, CHAMP2_01..06, CHAMP2_CIC_MID, TEL_BPI,
TEL_MULF_HIGH, COMBOXMAIN, COMBOXMAIN_01/02/06, CICE, CIC_MID, RSE_HIGH_10/11,
SDARS, VME, TVME, ZGWE, AMP_TOP, CDCE, MMC, Kombi, CCC_GWE}` is therefore a
**catalogue of MOST device names**, i.e. the set of hardware variants the one
binary is built to run against. `CHAMP2` = head unit, `AMP_TOP` = amplifier,
`COMBOXMAIN` = Combox, `TEL_MULF_HIGH`/`TEL_BPI` = older phone modules,
`TEL_MULF_HIGH` also appears on `CPxyDiagnosis`. **INFERRED** (high confidence,
from the HUD analogy): each is a device name in the MOST addressing scheme, not
an internal enum.

### 4.2 What the CIC asks the phone/Combox to do — the vocabulary

Recovered from the RTTI/vtable symbol names of the *notification and property
classes nested inside each proxy*. In this codebase each nested class is one
FBlock function or property, so the nested-class list **is** the API surface.
All PROVEN as strings present in `HmiMain.elf`.

**`CPxyBluetooth`** — pairing and device management (HFP/AVRCP *session* control):

```
CBTInquiry              CBTDFunctionalityViewer    CDeviceList
CDeviceListExtended     CBD_Address                CUserFriendlyName
CAddTrustedDevice       CRemoveTrustedDevice       CManualConnectRequired
CConnectDevice          CDisconnectDevice          CDisConnect
CConnect                CDTConnectAs               CBTDConnectAs
CBTDDisconnectAs        CBTDCustomerSelection      CPairableMode
CDiscoverableMode       CSSPConfirmation           CSSPStatus
CSSPDefineMethod        CPasskeyRequired           CSetPasskey
CBluetoothEnable        CBluetoothServiceActivationSwitch
CBluetoothServiceActivationState
CBluetoothAvailable     CBTServiceUnavailable      CBluetoothEnableStd
CPxyBluetoothFactory
```
Notable: the CIC drives **SSP** (numeric-comparison / passkey pairing) and
`CBTDConnectAs` — it initiates the HFP/A2DP connection *as* the requesting side,
rather than only accepting. `CManualConnectRequired` and `CBTServiceUnavailable`
are the two "something is wrong with the BT subsystem" states the HMI renders.

**`CPxyTelephone`** — HFP/telephony call control and network state:

```
CCallState  CCallInfo   CLineState   CSignalQuality   CRegisterState
CLockState  CFSPOnOff   CStartUpState
CDialNumberStd   CDialNumberName   CSendDTMFStd
CAcceptCallStd   CHangupCallStd   CPutIncomingCallOnHold
CAcceptHeldIncomingCall   CRejectHeldIncomingCall   CAutomaticRejectIncomingCallsList
CCallDuration   CCCJoin   CCCConferenceCall
CMute   CMicrophoneMute   CMicrophoneMuteStatus
CNetworkOperators   CNetworkOperatorSelectionStd
CSMSAvailability CSMSAttrib CLoadSMS CSMSDelete CSMSShowListExt
CSMSShowListExtWindow CSMSShowDetails CNewSMSIndication
CNewVoiceMail   CRemNoOfPinEntries   CSerialNumber
CPersonalCallsAllowed  CEmergencyCallOnly  CEmergencyCallStatus
CPhoneConnectionStatus CReportedPhoneInfo  CTelephoneType
CMicrophoneMuteStatus  CSimcardReaderInfo  CCurrentNumber
CHomeNetwork  CSinkInfo  CPhoneEnableStd  CAppUnavailability
CAcceptCallStd  CAccessProfiles(TCU)  CTelephoneUpDownLinkOffset
```
`CSinkInfo`, `CTelephoneType`, `CTelephoneUpDownLinkOffset` and
`CMicrophoneMuteStatus` are the audio-adjacent members: the proxy carries a
notion of *which sink the call is on* and a mic-mute state, plus a link offset
matching `fMICROPHONE_SENSITIVITY` in coding.

**`CPxyTeleX` / `CPxyTelematikTCU`** — BMW telematics services (NGTP / BMW
Assist), which exist *only* when the provider is a Combox or TCU:

```
CTeleServicesInitialisationStatus  CTeleServicesStatusMessage
CTeleServicesInfoText  CTeleServicesInfoText_Rueko
CTeleServicesCallTrigger  CTeleServicesCallStatus
CTeleserviceDealerServiceCallStatus / HotlineServiceCallStatus /
  MobileServiceCallStatus / AutomaticServiceCallStatus
CAvailableTeleServices  CAvailableTeleServicesCalls  CAvailableTelematicServices
CTeleXVoiceServiceTrigger / Terminate / TriggerEnhanced / CallStatus
CTelematicsFunctionTrigger  CTelematicsFunctionContinue
CTelematicMsgShowList / Answer / Delete / Attributes / NewIndication / NewNaviDest
CTelematicInfoMessage{ShowList,ShowDetails,Attribute,AnswerDelete,Storage,
                      NewMessageIndication,FetchStatus,ShowListNGTP,AttributeNGTP,
                      ShowDetailsNGTP}
CTelematicConfiguration  CTelematicsIDE  CTMCAccessProfiles
CTrafficInfoServiceStatus  CEmergencyCallStatus  CAliveCounter
CExecuteDiagScript  CExecuteInternalDiagScript
```
`CTeleXVoiceService*` is **voice-service-triggered telematics** — the CIC can
ask the telematics device to place a service call, i.e. the Combox's modem is
under the HMI's control through this proxy.

**Other proxies that reach into the same subsystem**: `CPxyISpeech`
(`CSpeechDevCombox{,Bluetooth,USB,SnapIn}`, TTS/SDS), `CPxyPIM`,
`CPxyMultiMediaPlayer`, `CPxyMassStorageControl`, `CPxySWUpdate`,
`CPxyDataCommunication`/`CPxyDataComIP`, `CPxyDiagnosis` (`TEL_BPI`,
`TEL_MULF_HIGH`), and — audio side — `CPxyAudioMaster` (`CAudioDiskInfo`,
`CMediaEvent`, `CDeckStatus`, `CDefaultVolume`, `CMute`) and
`CPxyAudioAmplifier` (`CIlluminationMode` — the amp controls the button
backlight).

### 4.3 The server side lives in the *other* binary

`Second.elf` contains `C*DevImpl` **server** classes for
`CPAudioMasterDevImpl`, `CPConnectionMasterDevImpl`, `CContactBookDevImpl`,
`CPAuxiliaryInputDevImpl`, `CPMassStorageControlDevImpl`,
`CPMultiMediaPlayerDevImpl`, `CPOnlineDispatcherDevImpl`,
`CPDummAdapterDevImpl`, `CPDataComIPDevImpl`, plus the `*PiaClientDevImpl`
family. It contains **no** `CTelephone*DevImpl` and **no** `CBluetooth*DevImpl`.

⇒ **PROVEN (by absence + presence symmetry):** the CIC is a *client* of the
`Telephone` and `Bluetooth` FBlocks and a *server* of `AudioMaster`,
`ConnectionMaster`, `ContactBook`, `DUMM`, `AuxIn`, `MassStorageControl` and the
players. The phone conversation itself is hosted by an external device.

### 4.4 Known tension — unresolved

`CPxyBluetooth` binds **only** to `CHAMP2` (head unit), yet the audio-source
enum (see §6) contains no head-unit Bluetooth source and the head unit has no BT
radio (§6.1). Two readings:

- **(a)** the `Bluetooth` *management* FBlock (inquiry, pairing, device list) is
  hosted by the head unit as a coordinator, while the HFP/A2DP *sessions and
  audio* are terminated in the Combox; the `CHAMP2` binding is the correct one.
- **(b)** `CHAMP2` is a legacy default that only survives in non-Combox builds.

**UNKNOWN.** Discriminating probe: read the `InstID` byte on the `Bluetooth`
FBlock activations in a `MOIPSPY` trace (§5.5) and see whether the ECI/instance
is the head unit's own address or the Combox's.

---

## 5. How the unit decides a Combox is fitted

Three independent mechanisms exist. Only one of them is authoritative at runtime.

### 5.1 Coding — the static answer: `fPHONE_TYPE` = `vCOMBOX`

`/mnt/EFS_RO/opt/bin/codingtool` (163,692 B, links `libsocket.so.2` +
`libecpp-ne.so.4` + `libc.so.2`) carries 1,153 coding-parameter names. In the
string table they appear as `f<PARAM>` followed immediately by its `v<VALUE>`
enumerators, a pattern independently confirmed on `fMICROPHONE`:

```
98292  fMICROPHONE
98304  vNO_MICROPHONE
98320  vONE_MICROPHONE_IN_FZD
98344  vONE_MICROPHONE_ON_STEERING_COLUMN
98380  vONE_MICROPHONE_UNDER_CAR_ROOF
98412  vTWO_MICROPHONE_IN_FZD      … (clean enum)
```

The same table gives, at offsets 97984–98112:

```
97984  gTELEFON_TELEMATIK_ONLINE     <- coding block group
98012  fPHONE_TYPE
98024  vNO_PHONE
98036  vTCU_ECE_SA633               (SA633 = ECE telematics)
98052  vTCU_US_SA639                (SA639 = US BMW Assist)
98068  vMULF_SA644                  (SA644 = phone/USB module)
98112  vCOMBOX                      <- the multimedia BT gateway
```

and the block's own path literal, also from `codingtool`:

```
/dev/eeprom/Coding/Cod_Master/Telefon_Telematik_Online
```

So **`fPHONE_TYPE` is a five-valued telephone-hardware enum and `vCOMBOX` is one
of its values.** PROVEN that `fPHONE_TYPE` and `vCOMBOX` exist in the same
compiled parameter namespace as the block path. **INFERRED** (high confidence)
that `vCOMBOX` is a legal value of `fPHONE_TYPE` — the pool layout shows it
directly after the four other phone-variant values, but the pool is shared and
adjacency is not proof of membership. `vINBOX_CHAMP2` and `vBECKER_INBOX` sit
between `vMULF_SA644` and `vCOMBOX` and most likely belong to a *different*
parameter; do not assume they are phone types.

Related flags in the same namespace, all PROVEN as strings: `fA2DP_PROFILE`,
`fHFP_AUDIO_PROFILE`, `fSECONDARY_HFP`, `fCDMM_BLUETOOTH_AUDIO`,
`fCDMM_BT_DATABASE`, `fBT_PHONE_INSTANCE_ID`, `fNAD_PHONE_INSTANCE_ID`,
`fPHONEBOOK_CACHING`, `fPHONE_SMS`, `fPHONE_MPC`, `fPHONE_CONFERENCE_CALL`,
`fMIC_OVER_MOST`, `vMULF2_HIGH`, `vTCU_MULF`.

The decisive point: **`fA2DP_PROFILE` is a coding switch.** A2DP availability is
not discovered dynamically — it is *coded in*. A car coded `fPHONE_TYPE=vNO_PHONE`
will never present A2DP, whatever hardware is bolted on.

`HmiMain` corroborates the coding read path: `__OTFHmiProc_hasCodingFilesChanged`
and the literal tree `/dev/eeprom/Coding/Cod_Master/{APIX, Audio_System, CAF_ID,
ExBox, HMI, System_Adjustment, Telefon_Telematik_Online}`.

### 5.2 MOST device registration — the authoritative runtime answer

`Second.elf` carries the LogDev event pump and reacts to **device connect**
events keyed by FBlockKey:

```
[%s::processEvent(CHBLogDevInfoEvent):%d] - logical device connected to fblock 0x%x
[%s::processEvent(CHBLogDevInfoEvent):%d] - logical device disconnected from fblock 0x%x
[%s::processLogDevEvent:%d] FBlockKey 0x%X CONNECTED
[%s::processLogDevEvent:%d] FBlockKey 0x%X DISCONNECTED
0x0300 CHBLogDevInfoData::REASON_CONNECTED     (and 0x2420, 0x240C, 0x240D, 0xCE02)
[swup]: ComBox onDeviceConnected: REASON_CONNECTED. FBlock: %X
[CXfcdLogDevListener::processEvent] REASON_CONNECTED / REASON_DISCONNECTED
```

and `HmiMain` reacts to the Combox's *diagnostic* FBlock instance becoming
active:

```
CDUMMController::onDUMMComboxFBlockActivated(CSvcBase*)
CDUMMController::onDUMMCicFBlockActivated(CSvcBase*)
CDUMMController::onComboxStatusMMQE(CSvcFunctionProxy*)
CDUMMController::onComboxStatusUDQE(CSvcFunctionProxy*)
CDUMMController::onCicStatusMMQE / onCicStatusUDQE
```

⇒ **PROVEN:** presence is learned dynamically as a **MOST logical-device connect
event for the Combox's FBlock**, and the two `FBlockActivated` handlers are the
HMI's "the Combox's DUMM instance just appeared / went away" hooks. The two
sub-status channels MM and UD appear in both the CIC and the Combox variant,
i.e. the CIC compares its own status against the Combox's. **UNKNOWN:** what MM
and UD abbreviate (the natural reading is two internal Combox sub-devices —
media and data — but nothing in the strings proves it).

Because `CPxyTelematikTCU`, `CPxyDataComIP`, `CPxyNavigationInfo`,
`CPxyGeneralPhoneBook`, `CPxyMassStorageControl`, `CPxyDUMM` and `CPxySWUpdate`
all bind to `COMBOXMAIN*`, a fitted Combox is also detectable as *"the
`COMBOXMAIN` instances are attachable"*. **INFERRED.**

### 5.3 Coding + MOST together explain the three-way variant space

`fPHONE_TYPE ∈ {vNO_PHONE, vMULF_SA644, vMULF2_HIGH, vTCU_ECE_SA633,
vTCU_US_SA639, vCOMBOX}` maps 1:1 onto the provider names the proxies are
compiled for (`COMBOXMAIN`, `TEL_MULF_HIGH`, `TEL_BPI`). The CIC ships as **one
binary that detects which of these is on the ring.** That is why every
telephony proxy carries several `m_FactoryInstID_*` statics and why the
`Telephone` proxy binds to instance `ALL`.

### 5.4 The persisted connection table (a fallback artefact)

`HBpersistence/HBpersistence/early/` contains, on the dumped unit:

```
generalPersistencyData_ConnectionMasterDevImpl        176 B
profilePersistencyData_ConnectionMasterDevImpl_1..5   395–548 B
generalPersistencyData_OnOffRequestor, generalPersistencyData_Time,
profilePersistencyData_AudioManagementDevCtrl_0..5,
profilePersistencyData_AuxInDevImpl_0..5,
profilePersistencyData_VideoManagementDevCtrl_0..5, …
```

Each begins with a `ConnectionMasterDevImpl` / `AudioManagementDevCtrl` name
header followed by packed records. `…ConnectionMasterDevImpl_1` at `0xa0` reads
`08 00 00 00 | 6d 03 04 00 | 01 00 00 00`, which is consistent with
`(count=8, then (connID, srcID, snkID, flags) tuples)`. **UNKNOWN** — the struct
is not decoded, so this cannot yet be read as "a Combox connection is
configured". Notably `HBpersistence/phonebooks/` is **empty (0 entries)** and
`HBpersistence/early/` holds 190 non-zero of 200 files: this unit has **no
paired phone and no cached phonebook**. That is *consistent with* no Combox
being present or with the phone simply never having been paired — it does not
discriminate.

### 5.5 How a standalone program could answer it **without** `HmiMain`

Ranked by risk. Nothing below has been tested on a car.

1. **`MOIPSPY` — zero code, highest information.** `Second.elf` contains
   `MOIPSPY`, `MOIPSPYLOGNAME`, `MOIPSpy`, `CISMOIPSpy.cpp`,
   `navigation_systemservice_mostoverip_CISMOIPSpy`, and a
   `zf_most_trace_position` writer: a MOST-over-IP sniffer compiled into the
   app, switched on by environment. Start the app with `MOIPSPY` set and a log
   name in `MOIPSPYLOGNAME`, then grep the log for the `COMBOXMAIN` FBlock
   activations and for `REASON_CONNECTED`/`REASON_DISCONNECTED`. **INFERRED**
   that the env var both enables and names the sink; the exact accepted values
   are **UNKNOWN**.
2. **Coding read.** Read the `Telefon_Telematik_Online` block and decode
   `fPHONE_TYPE`. Path is `/dev/eeprom/Coding/Cod_Master/...`, which is reached
   through `vdev-eeprom → /dev/tunnelipc → /dev/ipc/ioc/ch6` and carries
   `client_security=7`. **A read is not a write, but this is the EEPROM service
   that also writes coding — treat any mistake here as a coding loss.**
3. **Passive MOST observation** on `en6` (`160.48/16`, MTU 1008) — the cleanest
   conceptually, but `libsocket.so.2` is **missing from the dump**, so a new
   client cannot be *compiled* without the QNX 6.3.2 SDP. `MOIPSPY` (option 1)
   is the workaround.
4. **The `-c=MTP` channel.** `starter.cfg` starts `HmiMain` as
   `-c=MTP,mtp00-out,mtp00-in`, and both binaries carry `CGMTPQNXChannel{Client}`
   plus `CGMTPMOSTDispatchDatabase.cpp` — i.e. the HMI and the main app exchange
   MOST-dispatch messages over the named QNX channels `mtp00-in`/`mtp00-out`.
   A third process could in principle attach to the same pair, but that is
   exactly the collision case in §7.6.

**Smallest probe overall:** `MOIPSPY` + `MOIPSPYLOGNAME` on the main app and one
`grep COMBOX`. It requires no new binary, no write to any device, and its output
is the same signal the app itself uses.

---

## 6. What the audio path implies

### 6.1 There is no Bluetooth radio in this unit — PROVEN

`libpal_bt.so` (42 exports: `StarRec_PAL_BT_ChipInit`, `…_SetHCITransportParam`,
`…_getHCITranType`, `…_GetStartupCommandList`, `StarRec_PAL_SerialPortOpenByName`,
`…_SerialPortWrite`, `…_getRadioType`) is a **chip/serial PAL with no host
stack** — no L2CAP, no AVDTP, no RFCOMM, no SBC/aptX codec. `NEEDED`:
`libpal_core.so`, `libm.so.2`, `libsocket.so.2`, `libasound.so.2`, `libc.so.2`.

Scanning **all 67 `.so*`/`.elf` binaries in the dump** for `StarRec_PAL_BT`
returns exactly one hit: `libpal_bt.so` itself. **Nothing imports it.** It is
present in the image and dead.

Correspondingly, neither `Second.elf` nor `HmiMain.elf` contains `AVDTP`,
`L2CAP`, `RFCOMM`, or a real `hci` transport layer.

⇒ The "no-Combox cars use `libpal_bt`'s direct HCI transport" hypothesis from
earlier findings is **REFUTED for this image**. There is no code path in any
shipped binary that could decode an A2DP stream.

(`TDA: no HFP phone found!` / `TDA: phone %d selected for HFP` in `Second.elf`
are the *telephone-data application* enumerating phones it can reach over the
transport — not proof of a local radio.)

### 6.2 The CIC's complete PCM inventory has no telephony or BT device — PROVEN

From `deva-ctrl-hb_fpga.so`'s device arguments in `starter.cfg`:

```
-d hb_fpga fpga_pci_device_id=0x7534, playback_devices=5, capture_devices=1,
  play_name=FABNavi, play_name=FABSDS, play_name=FABSys1,
  play_name=FABSys2, play_name=FABDMB,
  cap_name=FACBMIC
```

**Five playback devices and one capture device, and that is all of them.**
There is no `FABBT`, no `FABCOBOX`, no `FABTEL`, no MOST-audio PCM sink. The CIC
can *emit* navigation prompts, SDS/TTS, two system channels and DMB TV audio; it
can *capture* only the microphone. `Second.elf`'s only `/dev/snd` literal is
`/dev/snd/FACBMIC`, and `SAIP_1_AmxRecognition.DeviceIDs = FACBMIC` confirms the
mic is the speech-recogniser's input.

⇒ **A2DP audio never enters the CIC. There is no wire, no driver and no codec
for it.** Telephony and Bluetooth audio reach the amplifier over MOST directly.

### 6.3 The audio model is source→sink signalling only

`Second.elf` declares:

```
eSRC_COMBOX_BLUETOOTH_AUDIO     eSRC_COMBOX_TEL_HANDSFREE
eSRC_COMBOX_TEL_RINGING         eSRC_COMBOX_TELEMATICS
eSRC_COMBOX_TELEMATICS_RINGING
eSRC_TEL_BLUETOOTH  eSRC_TEL_HANDSFREE  eSRC_TEL_HANDSFREE_2
eSRC_TEL_RINGING  eSRC_TEL_RINGING_2  eSRC_TEL_AUX
eSRC_MULF_PLAYER  eSRC_MULF_USB_1  eSRC_MULF_USB_2
eSRC_A4A_1_* … eSRC_A4A_2_*  (Apple accessory)   eSRC_USB   eSRC_MIC
eSRC_MPEG_DECODER_HU  eSRC_ES_HDD_1..6  eSRC_TUNER_*  eSRC_SDARS  eSRC_TV*
```
and separately **only local** sinks:
```
eSNK_HU  eSNK_HDD  eSNK_MIC  eSNK_MPEG_DECODER_HU  eSNK_MPEG_DECODER_RSE
eSNK_RSE_left  eSNK_RSE_right  eSNK_RSE1  eSNK_RSE1_MID  eSNK_RSE2
eSNK_RSE2_MID  eSNK_SDS  eSNK_SDS_BASIS  eSNK_ALL  eSNK_None  eSNK_INVALID
```
There is **no** `eSNK_MOST`, `eSNK_COMBOX` or `eSNK_AMP`. Sources that live on
other devices are named and routed; sinks are all inside the head unit or the
rear-seat units.

The control API is the `AM`/`CM` pair, whose traffic is entirely request/response
about *which source is audible on which sink*:

```
CMPluginHandler: processRequest - send event to AM => requestRequestAudioFocus(Src= %s, Sink= %s)
CMPluginHandler: processRequest - send event to AM => requestReleaseAudioFocus(Src= %s, Sink= %s)
requestSetAudibleAudioSource / requestStartAudioSource / requestStopAudioSource
requestPauseAudioSource / requestMakeAudioSourceAudible
[iSpeech InstID 0x%02X] registerSourceMapping: eSRC_SDS  (and eSRC_TTS)
CM: completeTransaction(eSRC = %s, eSNK = %s      printSinkInfo - sink %s
```

and the amplifier/ring state machine corroborates that the amp is on MOST:

```
AUDIOSTATE_MOST_AM_REG   AUDIOSTATE_MOST_AM_NOTREG   AUDIOSTATE_MOST_NOAM
AUDIOSTATE_NOMOST_AM     AUDIOSTATE_NOMOST_NOAM
AudioAmplifier.HBMOSTDevice   AudioMasterDevImpl.HBMOSTDevice
AudioMasterPiaClientDevImpl.HBMOSTDevice   AudioAmplifierThread
AM: handleMostEvent_SET AMAudioRerouting - rerouting %d / %d / %d (pos %d)
AM: dumpVolumeOffsets - TA %d, Navi %d, Tel %d, SRS %d, PDC %d, Gong %d
```

`AUDIOSTATE_MOST_AM_*` is simultaneously a **MOST presence detector and an
amplifier detector** — the CIC explicitly models "MOST up/down × amplifier
registered/not". `CPxyAudioAmplifier::m_FactoryInstID_AMP_TOP` (§4.1) puts the
amp on a different device.

`Tel` appears in `dumpVolumeOffsets`, so the CIC owns telephone **volume**, not
telephone **audio**.

### 6.4 Consequence for the AA design

**"BT Audio mode" is free of CIC audio involvement, but not free of CIC control.**

- *Samples*: the phone's A2DP stream terminates in the Combox; the Combox
  registers `eSRC_COMBOX_BLUETOOTH_AUDIO` and feeds the MOST audio channel; the
  amplifier (`AMP_TOP`) plays it. The CIC is not in that path — PROVEN by §6.1
  and §6.2.
- *Control*: the CIC still owns `AudioMaster` and `ConnectionMaster`
  (`CHAMP2`), so somebody has to ask it to make the Combox source audible and to
  grant audio focus. Whether that somebody must be the CIC's own HMI, or can be
  an external process, is §7.4.
- On a car coded `vNO_PHONE` / with no `COMBOXMAIN` on the ring there is **no
  A2DP terminator at all** and no `eSRC_COMBOX_*` source, so AA audio over A2DP
  is physically impossible there, independent of software. USB
  (`eSRC_A4A_*` for Apple, `eSRC_USB` + `fCDMM_USB_COMPOSER_MTP` +
  `fCDMM_USB_AUDIO_*` for the rest) is the only remaining route, and that one
  *does* pass through the CIC's `FABSys*` playback devices.

---

## 7. What becomes possible, and what collides

### 7.1 The MTP / MOST dispatch bus is a real, named, attachable interface

`HmiMain`'s `starter.cfg` argument `-c=MTP,mtp00-out,mtp00-in`, the
`CGMTPQNXChannelClient` exports, and `CGMTPMOSTDispatchDatabase.cpp` /
`CGMTPManager.cpp` in `Second.elf` together describe an **app-to-app MOST
dispatch bus over a named QNX channel pair**. `__OTFServices_CSvcPlatformHB_dumpMTPTel`
and `CSvcPlatformHB::CSvcMTPHandler` show the transport is a
first-class, message-oriented, typed protocol (not a raw byte pipe), with
`GMTPTypes::MST_HEARTBEAT_REQ`, `HB_MTP_MAX_MSG_LEN`, and a
`CGMTPMOSTDispatchDatabase` that maps message types onto FBlock/FktID sends.
**PROVEN** as artefacts; **INFERRED** that a third process can open the opposite
`mtp00` name pair, because nothing in the strings shows authentication or a
single-client lock.

### 7.2 FBlock dispatch itself

`[dia] SendMostTelegram:: deviceID:0x%04X, FBlockID: 0x%02X, InstID: 0x%02X,
FuncID: 0x%04X` and `CMConnectionIdTable: MOST Event: FBlockID= 0x%04X (=%s),
MostReason= %d (=%s) RoutingAddress=0x%08X` give the full addressing tuple:
**deviceID(16) / FBlockID(8) / InstID(8) / FuncID(16)** plus a 32-bit routing
address, with filtering on `(FBlockKey, FktID)` (`MOST filter fBlockKey 0x0 -
0xFFFF, 0xFFFF means all FBlockKeys`). Anything with access to that dispatch
layer can address any FBlock on the ring.

### 7.3 Concrete capabilities, with reachability evidence

| Capability | Evidence it is reachable from a standalone process | Confidence |
|---|---|---|
| **Read track metadata / A2DP state** (title, artist, position, deck status) | `CPxyBluetooth`-adjacent API in `HmiMain`: `CDeckStatus`, `CMediaEvent`, `CAudioDiskInfo`, `CAuxPlayerStatus`, `CMediaPosition`, `CTrackPosition`, `CHeaderInfo`, and `__OTFHmiApp_Multimedia_Bluetooth_{onTrackInformation,updateTitleDetails,onMediaPosition}`. On the server side `CPMultiMediaPlayerDevImpl`, `CPAudioMasterDevImpl` expose the same data via `CSvcFunctionProxy`. | PROVEN that the data exists and is served; INFERRED that it is on MTP. |
| **Control an A2DP source** (play/pause/skip/select source) | `AM: requestStartAudioSource / requestStopAudioSource / requestPauseAudioSource / requestSetAudibleAudioSource(Src, Sink)`; AVRCP explicitly in the tree (`Requests the capabilities of an AVRCP device`, `AVRCP playlist content update user message received`, `[RAND] AVRCP 1.4`). | PROVEN the control verbs exist; INFERRED reachability. |
| **Inject/replace the phonebook** | `CPxyGeneralPhoneBook::m_FactoryInstID_COMBOXMAIN_01`, `CContactBookDevImpl` in `Second.elf`, `libsqlite3.so.1` + `CREATE TABLE bluetooth`, `INSERT INTO bluetooth (BT_address)`, `FROM bluetooth`, `phonemerge_selectbluetooth`, and `HBpersistence/phonebooks/`. | PROVEN: the CIC stores a phonebook in SQLite and serves a `ContactBook` FBlock. |
| **Use the car microphone** | `cap_name=FACBMIC` in `drv-ctrl-hb_fpga`, `/dev/snd/FACBMIC` opened with `snd_pcm_open_name`/`snd_pcm_read` in `Second.elf`, `SAIP_1_AmxRecognition.DeviceIDs = FACBMIC`, plus `eSRC_MIC`/`eSNK_MIC` and `fMIC_OVER_MOST`. | PROVEN: one capture device, already used by SDS. |
| **Take over the display for a call screen** | `HmiMain` is the HMI; `third_party/cic-plugin-framework` (CFW) already builds native HMI pages with LVGL via `layermanager`, and its `include/cicfw/gfx.h` owns "exclusive per process, overlay ownership/recovery" on the virtual framebuffer. | PROVEN for CFW (host + emulated QNX + SH4 build), vehicle-pending. |
| **Place a telematics / service call** | `CTeleXVoiceServiceTrigger`, `CTeleServicesCallTrigger`, `CTeleserviceDealerServiceCallStatus`, `CPxyTelematikTCU::m_FactoryInstID_COMBOXMAIN`. | PROVEN the API exists; UNKNOWN whether a second client may invoke it (see §7.5). |
| **Reuse the Combox's modem / data bearer** | `bpc: acm: CurrentConnectionStatus: NADID: %i, IP: %s, …`, `NADType`, `UsedSIMType`, `isEcallActive`, `isPersonalCallActive`, `isTelexActive`, `CPxyDataComIP::m_FactoryInstID_COMBOXMAIN`, `CPDataComIPDevImpl`. | PROVEN the CIC manages NAD selection; the ACM layer arbitrates per-app fairly (`ConnectionAvailability[%d]: appId: %d`) — **so there is already an app-ID-based arbitration scheme**, which is a good sign for a third party. |

### 7.4 Who already owns what — the collision analysis

**Owner map (PROVEN by `m_FactoryInstID_*` + `*DevImpl` presence):**

| FBlock | Provider | CIC role |
|---|---|---|
| `AudioMaster` | `CHAMP2` = head unit | **owner** (`CPAudioMasterDevImpl`) |
| `ConnectionMaster` | head unit | **owner** (`CPConnectionMasterDevImpl`) |
| `ContactBook` | head unit | **owner** (`CContactBookDevImpl`) |
| `DUMM` | CIC (`…_02` = Combox) | **owner** of its own instance |
| `AuxIn`, `MassStorageControl`, players | head unit | **owner** |
| `AudioAmplifier` | **`AMP_TOP`** | client only |
| `Telephone` | **`ALL`** — external | client only |
| `Bluetooth` | `CHAMP2` (see §4.4 tension) | ambiguous |
| `TelematikTCU`, `DataComIP`, `NavigationInfo`, `GeneralPhoneBook`, `SWUpdate` | **`COMBOXMAIN*`** | client only |

So **no CIC process owns `Telephone`, `Bluetooth`(?), the Combox gateways, or
the amplifier.** A second client of those FBlocks is structurally normal — MOST
is a multi-client bus and the telephony proxies already bind to instance `ALL`
precisely because several devices may serve or observe it.

### 7.5 The collision mechanisms that *do* exist

1. **Device-ID registry conflict.** `Second.elf`:
   `[dia] onRegistryConflictUpdate - registry conflict found for: first
   DeviceID=0x%04X, second DiveceID=0x%04X` and
   `[dia] onRegistryConflictUpdate - No diag address found for DeviceID=0x%04X`.
   ⇒ the MOST layer **validates device IDs and logs a conflict** rather than
   silently accepting a duplicate. Registering an address already in use is
   detected. **PROVEN** that the check and message exist.
2. **Resource/ownership arbitration.** `Second.elf`:
   `-->onRessourceUsers (ResCon_Set): FBlock=%d, Inst=%d, Prio=%d` /
   `ResCon_Clear` / `-->onRessourceUsers: unknown resControl: %d`. ⇒ each
   FBlock instance has an explicit **owner-with-priority** model. A second
   client is a competing *resource user* with a priority, and the framework
   arbitrates. **PROVEN** the model; **UNKNOWN** the priority values and whether
   a low-priority external process can pre-empt or be pre-empted.
3. **Audio focus is exclusive and serially arbitrated.** `CMPluginHandler`
   validates every request (`processRequest - invalid source or sink !`,
   `- request FAILURE !`, `canConnIDBeBuiltUp(0x%02X) - sink %s NOT ready !`,
   `- following ID active for requested slave source - remove ID 0x%02X`,
   `getIdxFromSnk( %s ) !`) and the `ConnectionMaster` holds a connection table
   keyed by `connID 0x%02X`. ⇒ asking for the Combox source in "BT Audio mode"
   competes with the native phone/entertainment connection. **PROVEN.**
4. **Only one process may drive the MTP channel pair** in normal operation, so
   attaching as a third party risks stealing or corrupting HMI↔app messages.
   **INFERRED** — the strongest reason to prefer `MOIPSPY` (read-only) or an
   HMI plugin over a second MTP client.
5. **Display ownership is already modelled.** CFW's `include/cicfw/gfx.h` is
   described as "exclusive per process, overlay ownership/recovery" on the
   virtual framebuffer — a second overlay owner is a known, handled conflict.

**Biggest risk overall:** the `AudioMaster`/`ConnectionMaster` pair is owned by
the same process that owns **SDS and the amplifier FSM** (`AUDIOSTATE_MOST_AM_*`).
A bad audio-focus request, a wrong `(Src, Sink)` pair, or a stolen `connID` does
not just fail our feature — it can leave the car's telephone/entertainment path
muted or stuck (`removeEntertainmentMute`, `requestReleaseAudioFocus`, and the
"following ID" slave-source removal all mutate global state). This is a
**software-induced loss of the phone and of entertainment audio**, recoverable
by restarting the app, and it is the one thing that must be exercised on a bench
before a car.

### 7.6 What is undetermined

- **UNKNOWN** whether `CPxyBluetooth`'s `CHAMP2` binding means the head unit
  really serves the Bluetooth FBlock (§4.4). This decides whether BT *pairing*
  survives without a Combox.
- **UNKNOWN** the runtime accepted values of `MOIPSPY` / `MOIPSPYLOGNAME`.
- **UNKNOWN** raw values of the `CHBLogDevInfoData` FBlockKeys (`0x2420`,
  `0x240C`, `0x240D`, `0xCE02`, `0x0300`) — the numbers are named nowhere in the
  strings; only the `%X` printers survive.
- **UNKNOWN** the `ConnectionMasterDevImpl` persistency struct layout, so
  `HBpersistence/early/profilePersistencyData_ConnectionMasterDevImpl_*` cannot
  yet be read as "a Combox connection is configured".
- **UNKNOWN** whether `fPHONE_TYPE` accepts `vCOMBOX` directly or whether the
  value is delivered through the `gTELEFON_TELEMATIK_ONLINE` group container.
- **UNTESTED, everything on-car.** Every claim above is static. The
  `MOIPSPY` probe is the cheapest way to convert §5.2 and §7.2 from
  string-evidence into measured fact, and it writes nothing.

### Correction 2026-12-18 — `libsocket.so.2` is in the dumps (§5, item 3)
- **Wrong:** "`libsocket.so.2` is **missing from the dump**".
- **Correct (PROVEN-STATIC):** it is in the boot IFS (`analysis/boot/ifs-directory-listing.txt` line 241,
  `lib/libsocket.so.2`, plus the `lib/libsocket.so` symlink) and in the HDD export
  (`private/dumps/hdd-20261217/root/lib/libsocket.so.2`, 139,264 B).
