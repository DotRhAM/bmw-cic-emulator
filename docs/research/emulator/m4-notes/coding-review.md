# Coding review: what HmiMain's coding should be, and what is wrong with the synthetic one (2026-12-18)

Labels: **proven** = read from a file / disassembly / command output this session; **inferred**; **untested**.
Analysis only. No car access, no emulator run, no edit to emulator code, images, docs/ or private/dumps/. No VIN, key,
certificate, signature or FSC content is reproduced here (files are named by path only).
Scratch tools (not persisted, re-creatable from the text below): `$TMPDIR/opencode/coding/{tbl,feat,derive,idx,scan}.py`.

## 0. Headline findings

1. **`mkcoding_v.py` writes multi-bit and non-bit-0 values unshifted (proven bug).** HmiMain right-justifies the
   masked byte before comparing; the generator writes `val & mask`. Every feature whose mask does not include bit 0 is
   written as **0**. That is 422 of 630 features, and **348 of the 401 two-valued features** that `--active` claims to
   enable. `coding-all` contains only bytes `0x00/0x01/0x06/0xdf` (proven by reading the files). So "all two-valued
   features on" was really "the 53 features that sit on bit 0 on", and `--set SL11_BMW_ONLINE=-` (mask 0x04) wrote 0.
   **Every negative result so far (no Entertainment, "SL11 alone does nothing") is untested, not disproven.**
2. **The real Cod_Master bytes are in no dump (proven by search, §2).** The EEPROM lives behind the IOC
   (`vdev-eeprom` -> `/dev/tunnelipc/e2p_ctrl`); its optional image file `/mnt/logistics/e2pimg` does not exist on
   this car. `fs0p1` is EQ presets, `fs0p5` has no coding files, `fs0p6` is SVK only.
3. **The car is a US-market unit, not ECE (inferred, strong).** `NAVI_VARIANTE=ece` is very probably wrong; best
   evidence is `us`, with `COUNTRY=us`, `RADIO_COUNTRY=us`, SDARS active, `english_us`. See §3.
4. **Entertainment gate not located statically.** The candidates (CDMM_*, ENT_HUDRIVE_INSTALLED, CDMM_ES, USB/AUX)
   have never actually been set because of finding 1. Fix the generator first, then bisect (§4).
5. **FSC/SWT:** HmiMain reads no FSC file. It gets an SWT activation list over a service proxy and uses it for
   exactly two things (BMW Apps/A4A and Arabic), plus navigation map activation dialogs. It is not a main-menu gate
   (inferred). See §7.

## 1. Review of the table extraction (Q1)

### 1.1 Record layout (proven, disassembly)

The table is `.data`, used in place at runtime. The loader `0x08906e6c` takes base **`0x091bca48`** (GOT-relative
literal at `0x0890702c`) and walks 36-byte records:

| off | size | field |
|---|---|---|
| +0 | u32 | block-name pointer, 0 in the file, filled at runtime (record 0 holds the `.fdl` name) |
| +4 | u32 | feature-name pointer |
| +8 | u16 | block id (0x3000..0x3005, 0x3400, 0x3401) |
| +10 | u16 | first byte offset |
| +12 | u16 | last byte offset |
| +14 | u16 | extra index, 0 in all 1987 records |
| +16 | u8 | mask |
| +17 | u8 | value |
| +20 | u32 | id (1..0x7ce, with 6 gaps) |
| +24 | u32 | value-alias pointer (`va_<FEATURE>[_<alias>]`) |
| +28 | u32 | data pointer (0 in file) |
| +32 | u16 | length (0 in file) |

Record 0 = `va_FIRST_ENTRY` at `0x091bca48`, last = `va_LAST_ENTRY` at `0x091ce190`; 1985 real records between.
`mkcoding_v.py` reads the same records 4 bytes later (`START=0x91bca70` = base+36+4) with a 9-word view, which is
equivalent: its `w[1]&0xffff` = block id, `w[1]>>16` = first offset, `w[2]` = last offset, `w[3]` = value<<8|mask,
`w[4]` = id. **The decode of names, block ids, offsets, masks, values and ids is correct (proven).** This matches the
runtime layout already recorded in hmimain-boot.md item 8.

The table was generated from `0_F01_001_cafd_000000f9_006_008_004.fdl` (string at record 0, proven).
The block ids are the CAFD data identifiers (inferred), i.e. the same sections a coding tool shows as
3000 HMI .. 3005 APIX_CID.

### 1.2 How a feature is evaluated (proven, disassembly)

- Loader `0x08906e6c`: groups consecutive records with equal (block id, first, last, +14, mask) into one feature.
- Evaluator `0x08907380..0x08907458`: skips the feature if `last offset >= file length`; reads **one byte** at
  `buf[first offset + field14]`; calls `0x08907e14(byte, mask)`; compares the result with record+17 (value).
- `0x08907e14`: `while ((mask & 1) == 0) { byte >>= 1; mask >>= 1; } return byte & mask;`

So the coded byte must contain **`value << ctz(mask)`**. Values in the table are right-justified field values.

Spot checks against this rule:

| feature | block, offset, mask | table values | byte to write for the stated value |
|---|---|---|---|
| BAUREIHE=F13 | System_Adjustment 7, 0xff | 0xdf | 0xdf (unchanged, matches memdump note) |
| PRODUKTLINIE=l6_w | System_Adjustment 9, 0x07 | 1 | 0x01 |
| NAVI_VARIANTE | HMI 5, 0x3f | ece 1, us 2 | 0x01 / 0x02 |
| PHONE_TYPE=combox | Telefon_Telematik_Online 0, 0xff | 6 | 0x06 |
| COUNTRY=us | System_Adjustment 6, 0xfe | 11 | **0x16** (generator would write 0x0a = value 5 = japan) |
| CDMM_USB | HMI 4, 0x10 | 1 | **0x10** (generator writes 0x00) |
| CDMM_ES | HMI 7, 0x80 | 1 | **0x80** (generator writes 0x00) |
| CDMM_CHANGER=mmc | HMI 8, 0x1e | 4 | **0x08** (generator writes 0x04 = value 2 = mp3_cdc) |
| SL11_BMW_ONLINE | HMI 15, 0x04 | 1 | **0x04** (generator writes 0x00) |
| RADIO_SDARS | Audio_System 5, 0x03 | 1 | 0x01 |

The four features exercised so far (BAUREIHE, PRODUKTLINIE, NAVI_VARIANTE, PHONE_TYPE) have shift 0, which is why
they worked.

### 1.3 Block id to file mapping

Table order of block ids is 0x3000, 0x3001, 0x3002, 0x3003, 0x3004, 0x3005, 0x3400, 0x3401 (proven). The per-block
code in `0x08908a20..0x0890cf00` references the name pointers in the same order: HMI, ExBox, Audio_System,
Telefon_Telematik_Online, System_Adjustment, then APIX_CID, CAF_ID, SIGNATURE (proven: literal-pool order).
System_Adjustment is proven by the memdump (BAUREIHE), HMI and Telefon_Telematik_Online by behaviour (Navigation and
Telefon appeared). ExBox, Audio_System and APIX_CID rest on the order: **inferred**.
Highest offsets used: HMI 83 (of 120), ExBox 35, Audio_System 42, TTO 48, System_Adjustment 11, APIX 39 (proven).

### 1.4 Review issues in the generators

| # | issue | status | consequence |
|---|---|---|---|
| G1 | `setv` writes `val & mask`, must be `(val << ctz(mask)) & mask` | proven | §0 item 1. All bisect conclusions involving non-bit-0 features are void |
| G2 | `--active` therefore sets 53 features, not 401 | proven (files) | "everything on adds BMW Dienste" means "53 bit-0 features on" |
| G3 | Multi-byte features: generator uses the LAST offset (`w[2]`); HmiMain reads the FIRST (+10). 18 records differ (MODELL 8..11, AUDIO_SIGNAL_ROUTING 24..39, DIM_CURVE_*, TEMP_THRESHOLD*, and the CAF_ID / SIGNATURE entries) | proven | harmless today (never set), wrong if someone sets them |
| G4 | Block 0x3005 is written to both `APIX` and `APIX_CID`. HmiMain opens `APIX_CID`; the car has only `APIX`, so on the car that open fails and no APIX feature is evaluated (inferred from the open log in hmimain-boot.md item 7 plus `private/captures/syspage-20261217/dev-ls.txt`) | inferred | the emulator serves a 100-byte zero `APIX_CID` that the car does not have. To match the car, do not serve `APIX_CID` (effect untested) |
| G5 | `--set F=suffix` picks by alias text; aliases such as `-` vs `nicht_aktiv`, `enabled/disabled`, `old/new` are not uniform, and `--active` skips every two-valued feature whose off-alias is not literally `nicht_aktiv` | proven | silent omissions |
| G6 | Docstrings say "NOT car data" but the output directory `firmware/local/f13-us/carfs/hmi/coding` sits beside car-derived data | observation | easy to mistake for real coding later; keep the name `synthetic` in the path or a marker file |

Suggested fix for G1/G3 (for the owner of the generator, not applied here):

```python
def ctz(m):
    n = 0
    while m and not m & 1: m >>= 1; n += 1
    return n
def setv(blk, off, mask, val):           # off = FIRST byte offset (w[1] >> 16)
    files[blk][off] = (files[blk][off] & ~mask & 255) | ((val << ctz(mask)) & mask)
```

## 2. Real coding in the dumps (Q2): not present

| source | what it is | coding? |
|---|---|---|
| `private/dumps/flash-20261215/fs0p1.img` | QNX flash fs (`QSSL_F3S`), dir `equalizing`, files `<series>_{Stereo,Hifi,TopHifi,IndSound,...}.bin` for E6x..F3x/RR | **no**: EQ presets, claim verified (proven) |
| `fs0p5.img` | `QSSL_F3S` (header at 0x34002c), mounted `/mnt/HBpersistence`. File list from the file-level copy `private/dumps/CICDUMP-20261215-1321/files/HBpersistence/`: persistency (`early/`, `normal/`), `Hmi/data/rw`, TempHistory, `*.swt`, `CVALUE*.CVA`, `mw.spp` | **no** Cod_Master, no `e2pimg` (proven: name scan of the raw image = 0 hits, and the file list). CLAUDE.md §4 "FSC certs, coding" is wrong about coding: suggest an appended correction |
| `fs0p6.img` | `QSSL_F3S`, dir `logistics`: `SVK0x`, `fingerprint`, `programming_counter`, `*.bst` SWE entries, including one named `000000F8.bst` | **no** coding bytes. Hint only: the car's CAFD is probably `000000F8` while HmiMain's table was built from `cafd_000000f9` (inferred from names) |
| `fs0p4.img` | not blank (93% non-0xff from 0x40000) | not coding (no master/backup structure). Side note: "reserved / blank" in CLAUDE.md §4 does not hold (proven) |
| `fs0p0`, `fs0p7` | boot, BIOSCTRL | no master/backup structure found |
| `private/dumps/hdd-20261217/hbpersistence-hmi-rw/rw` | `ResDB.vehicle-f13-76617`, `reg_hu.efs.ffs{,.0,.1}`, `statistics_{1,2}.dat` | no coding. Confirms BAUREIHE=F13 (file name chosen by HmiMain on the car: proven) |
| `hbdebug/core/HmiMain.core` (also `runtime-20261217/post-reboot/core/`) | 286 KB mini core: stacks plus a few data pages (0x0917c000, 0x092f4000.., 0x094a7000, 0x094b5000) | the feature table page range 0x091bc000..0x091ce000 is **not** in the core (proven from program headers), so coded states cannot be read from it |
| runtime captures, `private/captures/` | process list, slog, MOST traces | no coding bytes; equipment evidence only (§3) |
| `EFS_RO/opt/bin/codingtool` | on-car CLI: `codingtool get|list|set <group> <function> [<value>]` | no output of it was ever captured (searched) |

Search method (proven): the EEPROM `Coding/.raw` is 3072 bytes = CPS 7 + Signature 132 + Cod_Master 1397 + Cod_Backup
1536 (`dev-ls.txt`), so a raw EEPROM copy would show the same >=200 bytes at distance 1397 or 1536. Scanned all
flash partitions except p2/p3 by XOR at those distances, plus hbdebug, hbpersistence, hbuser, runtime and captures:
no hit that is not a periodic table or unrelated data.

How `/dev/eeprom` is backed (proven from strings of `vdev-eeprom` in the boot IFS, build Apr 17 2012):
default channel `/dev/tunnelipc/e2p_ctrl`, mount `/dev/eeprom`, options `vi:e:crs:lt:`, messages
`saveImagePath`, `loadImage2CachePath`, default `/mnt/logistics/e2pimg`, `m_WithoutCache`, `Invalidate Cache`,
`Unable to initialize eeprom cache`. starter.cfg starts it with **no arguments** (proven), and `/mnt/logistics` holds
no `e2pimg` (proven: listing in `private/dumps/live-ftp-20261215/mnt/logistics` and name scan of `fs0p6.img`). So there is no
mirror file on this car; the service keeps a RAM cache of the EEPROM (inferred from the strings).

**Offline route that needs no car read (untested, user's tooling):** the six blocks are what a coding tool stores as
the NCD/FDL of the head unit. If the user has an E-Sys coding backup of the HU (NCD for the CAFD named in `CAF_ID`),
or the car's FA plus PSdZData, the blocks 3000..3005 map 1:1 to the six files (inferred from the block ids; byte
order = file order, sizes 120/120/120/80/100/100, pad with 0x00 to the file size if the NCD section is shorter:
untested). A factory-computed NCD equals the car only if the HU was never recoded.

## 3. Best-evidence coding for this car (Q3)

### 3.1 Evidence

| fact | source | label |
|---|---|---|
| Unit software variant is `CicHighEceUsa` (one image for ECE and US) | starter.cfg `VariantName`, process names | proven; says nothing about market |
| Speech links created at boot point to `en_US`: `/etc/default.cfg -> /etc/sss/en_US/default.cfg`, `/etc/bmw_l6.{ard,brd} -> /mnt/hbdata/speech/sss/en_US/grammar/...` | `private/dumps/hdd-20261217/symlinks.txt` | proven |
| `COLLATION: ... <locale=en,country=US ...>`, `COUNTRY: <US>` | `private/dumps/runtime-20261217/sloginfo.txt` | proven |
| Navigation packages mounted are North America: `pkgdb/SDS_NA_3_13_1`, `pkgdb/MISC_NA_1_1_3` | `private/dumps/CICDUMP-20261215-1321/info/mount.txt` | proven |
| Sirius: `srv-siriustuner` running, `/dev/siriustuner` AVAIL, `PSDARSWrapper::FullyOperable`, starter stage `SDARS` RUN; persistency `generalPersistencyData_SatRadioDevImpl` (7 KB) and six `profilePersistencyData_SatRadioDevImpl_n`; `/dev/eeprom/SDARS` and `/dev/eeprom/Phone/SDARS` exist | slog, pids.txt, HBpersistence file list, dev-ls.txt | proven that the software path is live. `srv-siriustuner` is started unconditionally (`VariantCode -1`), so the process alone is weak; the per-profile persistency is the stronger sign |
| MOST peers that **answered** in the :7331 traces: 03:00, 05:00, 15:02, 24:0B, 24:0E, 40:01, 44:01, 50:01, 50:02, 50:03, 51:01, 52:00, 54:00, 82:00, BE:01, C0:03, CE:02, CF:01, DA:02, E0:00, E5:01, E5:0F, EB:01, ED:01. Asked by the HMI with no reply in the capture: 24:20, 24:23, 32:01, CA:00, DC:01 | `private/captures/cic7331-*.log` | proven |
| 0x50 Telephone (3 instances), 0x51 phone book, 0x40 AM/FM tuner, 0x44 satellite radio, 0x24 aux input, 0x52 navigation | standard MOST FBlock catalogue from memory | **untested** naming; only the ids are proven |
| HU has a DVD drive: `DVD-ROM DV-05FT2` identified, `srv-dvdplayer` running | slog, pids.txt | proven hardware |
| Music collection / media stack: `gracenote_srvr`, `mme`, `qdb`, `io-media-margi`, `hbcddb` (937 MB), `generalPersistencyData_MultiMediaPlayerDevImpl` | pids.txt, hdd dump | proven software; coding inferred |
| AUX: `profilePersistencyData_AuxInDevImpl_0..5`, FBlock 0x24 instances answering | file list, traces | proven presence of the function |
| Online/Apps used: `Hmi/data/rw/RHMI-Cache/` holds four cached remote-HMI apps; persistency for BrowserPresCtrl, UssoPresCtrl, ProvisioningManagerImpl, TeleXDevImpl, TiTelematicsDevImpl, DataComIP | HBpersistence file list | proven files; meaning inferred |
| Wide display: Second registers a 1280x480 displayable; `/etc/system/config/display.conf -> display_wide.conf` | slog, symlinks.txt | proven |
| `stations_en_US.txt` is an empty exception list; all `stations_*` and all speech/TTS languages are installed regardless of market | EFS_RO, hbdata | proven; installed languages are not evidence of coding |
| Combox: docs/BLUETOOTH-COMBUS-ARCHITECTURE.md shows `fPHONE_TYPE`/`vCOMBOX` exist and that HmiMain has `COMBOXMAIN` proxy instances. That is build evidence, not car evidence. Car evidence is only "a telephone device with 3 Telephone instances and a phone book is on the ring" | doc §3.3/§5, traces | combox on THIS car: **inferred**, not proven |

### 3.2 Proposed coding table

Byte = value to OR into the file at that offset (already shifted). None of this is car data.

| feature | value | block, offset, mask -> byte | evidence | confidence |
|---|---|---|---|---|
| BAUREIHE | F13 (0xdf) | System_Adjustment 7, 0xff -> 0xdf | `ResDB.vehicle-f13-*` in the car's rw | high (proven effect) |
| PRODUKTLINIE | l6_w (1) | System_Adjustment 9, 0x07 -> 0x01 | emulator: product-line error gone | high |
| COUNTRY | us (11) | System_Adjustment 6, 0xfe -> 0x16 | collation US, en_US, NA nav, SDARS | medium-high (kanada = 4 -> 0x08 is the alternative) |
| NAVI_VARIANTE | us (2) | HMI 5, 0x3f -> 0x02 | NA nav packages mounted | medium-high. Replaces the `ece` assumption |
| LANGUAGE_1 | english_us (3) | HMI 10, 0xff -> 0x03 | en_US speech and collation | medium |
| LANGUAGE_2, LANGUAGE_3 | spanisch_us (16), franzoesisch_can (15) | HMI 11 -> 0x10, HMI 12 -> 0x0f | typical US language set; needed because HmiMain asserts on fewer than 2 languages (hmimain-boot.md) | low |
| RADIO_COUNTRY | us (1) | Audio_System 1, 0x0f -> 0x01 | market | medium-high |
| RADIO_SDARS | aktiv (1) | Audio_System 5, 0x03 -> 0x01 | Sirius evidence above | medium-high |
| SDARS_IN_EXBOX | inbox (1) | Audio_System 3, 0x40 -> 0x40 | tuner is driven by the CIC itself (`srv-siriustuner -c /dev/serfpga4`) | medium |
| PHONE_TYPE | combox (6) | Telefon_Telematik_Online 0, 0xff -> 0x06 | telephone FBlocks on the ring; model-year typical | medium |
| DISPLAY_VARIANTE | breites_display (2) | ExBox 25, 0xff -> 0x02 | 1280x480 | medium-high |
| CDMM_DVD_SINGLE | aktiv | HMI 8, 0x01 -> 0x01 | DVD drive in HU | medium |
| ENT_HUDRIVE_INSTALLED | aktiv | HMI 62, 0x20 -> 0x20 | same | medium |
| CDMM_ES | aktiv | HMI 7, 0x80 -> 0x80 | Gracenote + music DB | medium |
| CDMM_AUX_HU | aktiv | HMI 7, 0x02 -> 0x02 | AuxIn persistency | medium |
| CDMM_USB, USB_AVAILABLE | aktiv | HMI 4, 0x10 -> 0x10; ExBox 24, 0x04 -> 0x04 | media stack; combox USB | low-medium |
| CDMM_USB_AUDIO_SINGLE, CDMM_BLUETOOTH_AUDIO | aktiv | TTO 1, 0x20 -> 0x20; TTO 1, 0x40 -> 0x40 | combox-typical | low |
| ENT_ONLINE, CONNECTED_DRIVE, SL11_BMW_ONLINE, ONLINE_SERVICES, A4A | aktiv | HMI 56, 0x01; HMI 56, 0x40; HMI 15, 0x04; TTO 30, 0x08; HMI 19, 0x80 | RHMI cache and online persistency | low-medium |
| ASSIST (+ASSIST_* set) | aktiv | TTO 20, 0x10 ... | TeleX / TiTelematics persistency | low |
| AUDIO_SYSTEM_CIC | unknown | Audio_System 0, 0x07 | no evidence (stereo/hifi/top_hifi cannot be told from dumps) | none |
| RADIO_IBOC, RADIO_WEATHERBAND, RSE, TVM_VARIANTEN, CDMM_CHANGER | leave 0 | | no evidence; no TV/DAB/changer peers answered | low |

Language default: with zero coding the HMI falls back to German because no LANGUAGE_n is coded (inferred; boot note
records the `1U < uNumLanguages` assertion). The active language on the car is a user setting in the HMI registry
(`reg_hu.efs.ffs*`) on top of the coded list; coding only supplies the list (inferred, untested).

## 4. Why no Entertainment entry (Q4)

Proven:
- HmiMain derives 490 boolean "derived flags" (ids 10000..10489) from the coded features in one function
  (`0x0890cf80..0x0891a000`: `isVariant(id)` = `0x0891cfd0`, `setFlag(n, bool)` = `0x0890cf5c`), and has ~300 runtime
  predicates 20001..20300 (`0x08915310`, jump table). `derive.py` lists each derived flag with the feature ids tested
  before it (linear scan; it does not follow register copies or negations, so treat combinations as "inputs", not as
  exact boolean formulas).
- Media-related derived flags and their inputs:
  10091 <- CDMM_DVD_SINGLE, CDMM_CHANGER=mmc, RSE mid/high; 10093 <- CDMM_CHANGER mmc/audio_cdc/mp3_cdc;
  10094 <- CDMM_DVD_SINGLE; 10095 <- CDMM_CHANGER any, RSE; 10096 <- CDMM_ES, CDMM_PERSONALRADIO=nicht_aktiv;
  10099 <- CDMM_BLUETOOTH_AUDIO; 10100/10101 <- CDMM_USB_AUDIO_SINGLE/DOUBLE; 10088 <- both USB audio off;
  10120 <- CDMM_VIDEO; 10121 <- RSE, USB audio, BT audio; 10124 <- CDMM_PERSONALRADIO; 10125/10126 <- CDMM_USB_HMI;
  10132 <- ENT_HUDRIVE_INSTALLED; 10108 <- TVM_VARIANTEN=kein_tvm; 10081..10083 <- SDARS.
- The Multimedia main controller code (around `0x082fb9c0..0x08303fb8`) reads 10091..10096, 10099..10101, 10108,
  10121, 10124, 10126: these build the source list inside CD/Multimedia.
- Phone and navigation: 10032 <- PHONE_TYPE=no_phone (+PHONE_RSE), 10037 <- combox, 10133 <- NAVI ece|us,
  10134 <- any navi. These match the observed Telefon/Navigation behaviour.
- In the `coding-all` run the only media feature really set was CDMM_DVD_SINGLE (bit 0) plus CDMM_PERSONALRADIO,
  CDMM_TV_BML and a few others on bit 0. CDMM_ES, CDMM_USB, CDMM_AUX_HU, ENT_HUDRIVE_INSTALLED, CDMM_CHANGER, USB/BT
  audio were all written as 0.

Not found: the code that decides whether the main-menu entry itself is listed. `ResDB.menu` does not reference the
flag numbers (checked: no 16-bit values in 10000..10489 above background). The main-menu key handling code
(`0x0821e000..0x0822a000`) tests navi, phone, legal-disclaimer, RSE and display flags but no CDMM flag.

So: **cause unknown; the experiment that would tell has not been run yet.** Minimal evidence-backed setting to try
first (all shifted correctly): CDMM_DVD_SINGLE + ENT_HUDRIVE_INSTALLED (the car has the drive). If the entry is still
missing add CDMM_ES, then CDMM_AUX_HU, then USB audio. If none of the coding-only sets produces it, the gate is a
runtime predicate (2xxxx) that waits for a MOST peer (audio/connection master or player status), and the next step
is to list the `0x08915310` call sites reached while the main menu is built.
"Kontakte" is also absent from every run so far; ADRESSBOOK (TTO 2, 0x40 -> 0x40) and MACRO_PIM (TTO 18, 0x04)
are the obvious candidates and were also never really set.

## 5. Risks in the current synthetic approach (Q5)

1. Negative results recorded as findings while the features were never set (menu-composition.md item 6: "ENT_ONLINE/
   SL11_BMW_ONLINE alone did not add BMW Dienste", "No Entertainment/Multimedia entry yet"). They should be re-labelled
   untested until rerun with the shift fix.
2. Market baked in as ECE/German. Screens, golden images, text ids and menu order captured now are German/ECE; the
   car is en_US with NA navigation, US radio and SDARS. Tests that assert on "Fahrzeuginfo"/"Einstellungen" or on the
   entry count will all move.
3. `combox` is an assumption about this car, not a reading.
4. `APIX_CID` is served although the car returns ENOENT for it.
5. The table comes from `cafd_000000f9`; the car's CAFD appears to be `000000F8`. HmiMain interprets whatever bytes it
   gets with its own table, so real bytes stay authoritative, but a coding derived from a CAFD description of another
   id may place features differently (untested).
6. "All features on" is not a neutral superset: several derived flags are computed from `nicht_aktiv`/exclusive
   values (10088, 10096, 10108), so turning everything on can hide entries as well as show them.
7. Synthetic files live in `firmware/local/f13-us/carfs/hmi/coding`, a path that reads as car data.

## 6. What a car read would add (Q6)

Why the evidence above is not sufficient: it fixes the market and a handful of big switches at medium confidence,
but 630 features decide menus, option lists, units, speed locks and popups. Only the bytes give those. The six files
are 640 bytes in total.

Commands for later, **user present**. Classification per CLAUDE.md §2:

```
# READ-ONLY on /dev/eeprom (open O_RDONLY, whole-file read); EPHEMERAL write to /tmp (RAM)
mkdir /tmp/cod
for f in HMI ExBox Audio_System Telefon_Telematik_Online System_Adjustment APIX CAF_ID; do
  cp /dev/eeprom/Coding/Cod_Master/$f /tmp/cod/$f
done
ls -l /tmp/cod
```
then FTP GET of `/tmp/cod/*` (READ-ONLY) into a local, uncommitted directory. No halt trigger of CLAUDE.md §5 is
present in these commands.

Why a plain read is acceptable:
- It is the operation HmiMain performs at every boot on these same files (proven in the emulator: six opens, whole
  file, once), and another binary in the boot IFS carries the same five path strings (owner not identified).
- `vdev-eeprom` distinguishes read, write and devctl requests (`Read request name=...`, `Write request ...`,
  `devctl request ...`, proven strings). A read cannot reach the write path unless the file is opened for writing.
- The files report mode `rw-rw-rw-`, so the danger is entirely a wrong redirection. Rules: the EEPROM path only ever
  appears as a **source**; no `>` or `>>` whose target is under `/dev/eeprom`; no `codingtool` at all (it has `set`,
  its `get` path is unverified); no devctl; no editor.

Do **not** copy `Coding/CPS`, `Coding/Signature`, `Coding/.raw`, `/dev/eeprom/.raw`, `CSM_Data`, `Phone`, `SDARS`,
`ProdLogistic` or `DevBlock`: they are not needed and contain identifiers and signature material (CLAUDE.md §7).
`Cod_Backup/*` is optional for a consistency check; same command with the other directory.
Install in the emulator: the seven files as-is under the directory `fake-eeprom` serves, minus `APIX_CID`.

Alternative with no shell access to the EEPROM service at all: the user's own coding-tool backup of the head unit
(§2, last paragraph).

## 7. FSC / SWT and the HMI (added at the coordinator's request; the user's idea is labelled by them as inference)

### (a) Who consumes FSC

- **HmiMain reads no FSC file (proven).** Its strings contain no `.swt`, `fcert`, `rcert`, `scert`, `HBpersistence`,
  `CVALUE` or `mw.spp` path (0 hits in the full string dump). "Certificate" strings in HmiMain belong to the A4A
  (BMW Apps) phone-app authentication and an embedded X.509 parser, not to FSC.
- **Root and Second own the FSC store (proven strings).** Both reference `/mnt/persistency/{00170001,00190001,
  001A0001,001B0001,006F0001}.swt` and `/mnt/HBpersistence/normal/generalPersistencyData_DiagnosticSWTController`;
  Second also references `/mnt/persistency/{fcert,rcert,scert}.swt` and carries the diagnostic routines
  (`StoreFSC`, `CheckFSC`, `DisableFSC`, `GetFSC`, `SWTRoutines*`) and `NavDBU: FSC VALID/INVALID`,
  `Navi Map has to be activated over FSC`. `/mnt/persistency` is a link to `/mnt/HBpersistence` (proven, mnt.txt).
- On this car the store is `fs0p5`: files `00170001.swt`, `00190001.swt`, `001A0001.swt`, `001B0001.swt`,
  `006F0001.swt`, `009C0001.swt`, `fcert.swt`, `rcert.swt`, `scert.swt`, `activate_swt.sh`, and
  `normal/generalPersistencyData_DiagnosticSWTController` (names and sizes only; the six per-application files are
  0 bytes in the file-level copy, the three cert files and the persistency file are not empty).
- **HmiMain learns the result over the service layer (proven code).** Classes `CPxySystemFunctionSWTActivationList`
  (factory instance `CIC`), `CPxySystemFunctionSWT` (ActivationCode, ActivationCodeInput), `CHMISWTManager`,
  `CNaviSWTController`. `CHMISWTManager::onSWTActivationList` at `0x089e1b24` walks the received list (count at
  proxy data +0x73c, entries at +0x6c8) and looks at two application numbers only:
  entry app **2** -> if runtime predicate 20289 holds, `A4AEnabled = (status == 1)`;
  entry app **3** -> if derived flag 10348 (coding `SWT_ARABIC`) holds, `ArabicEnabled = (status == 1)`.
  It then traces `SWTMan init A4AEnabed: %s ArabicEnabled: %s`. The FBlock/function id of the activation list was
  not recovered statically (the proxy objects are built at runtime): **untested**; read it the same way as in
  hmimain-boot.md (heap scan for the property vtable `0x0921f7a4`/`0x0921f800`, FktID at object+0x1c).

### (b) What it gates

| function | mechanism | menu entry or later? | label |
|---|---|---|---|
| BMW Apps (A4A) | `A4AEnabled` from the activation list, and coding `A4A` / predicate 20289 | function level inside the HMI SWT manager; whether a menu line depends on it is untested | proven code, inferred effect |
| Arabic language | `ArabicEnabled`, coding `SWT_ARABIC` | language list | proven code |
| Navigation map | `CNaviSWTController`: `onActivationCodeNeeded`, `onNavStateOfOperation`, `onDatabaseStatus`, popups "activation code requested / incorrect", "function not available", "map disc requested"; `CNaviMainController::onSWTButtonAccessControl` | popups and button access after entering navigation; the Navigation entry already appears in the emulator from coding alone | proven symbols, proven observation |
| Voice control, video, others | enforced inside Second (FSC check routines); HmiMain has no further SWT consumer | not an HMI concern | inferred from the absence of other consumers |

Conclusion: missing FSC does not explain a missing main-menu entry (inferred: the only HMI-side consumers are the
three above, and Telefon/Navigation/BMW Dienste already appear without any FSC). It will matter later for BMW Apps
and for navigation without "activation code" popups.

### (c) How the emulator can provide it

- Placing the car's FSC files in the emulator image does **nothing by itself**: HmiMain never opens them, and the
  process that does (Second) is not run in the emulator. Not recommended; it would also put certificate material into
  an image for no effect.
- Faithful route: have `fake-mtp` answer the SWT activation-list function with a status list. Steps:
  (1) find the FBlock.instance/function id of `CPxySystemFunctionSWTActivationList` by heap scan in the running
  emulator; (2) get the wire layout from the property's parser (entry = application number + status, parsed through
  `0x08c7e240` / `0x08c7e294`); (3) queue a status telegram with app 2 = 1 and, if wanted, app 3 = 1, then check the
  OTF line `SWTMan init A4AEnabed`. Payload values would be probed, not car values (untested), exactly like B40.
- Real values would come from a read-only :7331 capture of that function at boot (user present), not from the files.
- If Second is ever emulated, the paths it needs are the ones listed in (a), in a writable store at
  `/mnt/HBpersistence` with `/mnt/persistency` linking to it; the parent decides about staging them (local only).

## 8. Recommended next steps

1. Fix G1 (shift) and G3 (first offset) in `mkcoding_v.py`; regenerate; re-run base, nphb and all. Re-label the old
   negative results as untested in menu-composition.md.
2. Build the §3.2 "US F13" set as a named profile and compare with the ECE set (language, menu, entries).
3. Entertainment/Kontakte bisect in the order of §4.
4. Stop serving `APIX_CID`; check that nothing changes.
5. Ask the user whether an HU coding backup (NCD) exists; otherwise schedule the §6 read.
6. Parent: append corrections for LEDGER B39 (mirror file path checked and absent; shift bug) and CLAUDE.md §4
   (`fs0p5` holds FSC and persistency, not coding; `fs0p4` is not blank).
7. SWT: heap-scan the activation-list proxy id, then add the status telegram to the fake-mtp queue.

## Correction 2026-12-18 — BAUREIHE byte
BAUREIHE=F13 is byte `0x0d` (record word3 `0x0dff` = value 0x0d, mask 0xff), not `0xdf`. A/B test proven
in `coding-experiments.md`: 0x0d opens `ResDB.vehicle-f13`; 0xdf opens no vehicle DB (`ResDB fatal`)
while the menu looks unchanged. Menu-gate statements here that predate the ctz fix and this correction
are superseded by `coding-experiments.md` (Kontakte = ADRESSBOOK; ConnectedDrive = CONNECTED_DRIVE +
ONLINE_BROWSER_LIVE; CD/Multimedia always present as the selected top row).
