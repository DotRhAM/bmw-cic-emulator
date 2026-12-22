# HUD — how the CIC talks to the Head-Up Display (2026-12-21)

Static analysis of the car's own binaries plus the existing `:7331` car captures. No car action, no emulator run.
Labels (CLAUDE.md §8): **proven** = file/offset/command output named here; **inferred**; **untested**.
Nothing here is proven *on-car behaviour* except the lines taken from `private/captures/` (logged 2026-12-15).

Scratch (not committed): `$TMPDIR/opencode/hud/` (`fbtab.py`/`fbtab.txt`, `sx.py`, `*.str`, `sub1/FKTIDS.md`).
Binaries: HmiMain = `firmware/local/f13-us/HmiMain.elf` (sha256 `6ce5033b…`, the `fs0p2` carve, VA = offset + 0x08040000);
Second = `CicHighEceUsaSecond` carve (34,553,856 B, non-PIC, same carve as `emulator/m4-notes/mtp-protocol.md`);
Root = `archive/analysis/cicroot/CicHighEceUsaRoot.elf`.

---

## 0. Answer in short

1. **Transport: MOST control messages only.** No video link from the CIC to the HUD or the cluster exists in the unit's
   configuration (second LVDS channel and APIX are not started: `CIC-VEHICLE-NETWORK-REVIEW.md` §D.3, re-read, unchanged). **proven (static)**
2. **The CIC does not send a finished picture. It drives a remote widget/drawing terminal.** The navigation app
   (`CicHighEceUsaSecond`, module `project_mostdev_collect_hudcontrol_*`) creates named widgets on FBlock **0x82
   `HUD_Terminal`** (`TopFrame`, `GuideIcon`, `Distance`, `Unit`, `ComingStreet`, `Bargraph`, `JunctionView`, `LaneGuidance`…),
   then sets text, adds polygons/circles (turn arrows as vector outlines), sets bargraph values, switches visibility, and
   for junction views sends an RLE-compressed bitmap in segments. The terminal composes and renders. **proven (static: strings + code); on-car untested**
3. **Who hosts FBlock 0x82: the instrument cluster (KOMBI)** — HmiMain's only instance constant for it is
   `m_FactoryInstID_Kombi`. **inferred** (name only; the value is set at run time). KOMBI → HUD projector link: outside knowledge, not in any dump.
4. **HmiMain's part is settings only** (on/off, brightness, height, rotation, which content groups are shown), through
   FBlock **0xE1 `HUDInterface`** (0x400/0x401/0x410/0x411/0x415) and **0x82** (0xC01 `HUDSelection`, 0xC02 `AdjustHUD`). **proven (static)**
5. **On this car** (captures of 2026-12-15): HmiMain asks 82.00 for a notification on 0xC02 every 16 s and gets
   **error 0x41** each time; no E1 traffic at all; no HUD line in `sloginfo`. So 82.00 is addressable but `AdjustHUD` is
   not served. Whether a HUD is fitted/coded on this car is **not established** (§6 Q1). **proven (capture)** for the traffic.
   *(CORRECTED 2026-12-21: the car has a HUD — observed by the owner; see §9.2 and §12 for what error 0x41 then means.)*
6. Speed, speed-limit sign, CC messages, turn signals, ACC/driver-assistance content: the CIC has only *selection
   switches* for them (`onBtnActionInfoSelect…`). No code in the CIC produces that content for the HUD → it originates in
   the KOMBI/other ECUs. **inferred** (absence of a producer in HmiMain/Second strings).

---

## 1. Data path

```
 CicHighEceUsaSecond (pid 29)                                   HmiMain
 ┌──────────────────────────────────────────┐                   ┌──────────────────────────────────────┐
 │ nav guidance (RG_*, maneuver list, JV)   │                   │ CStHUDController (Settings > HUD)    │
 │ HUDControlThread / HUDControlImpl        │                   │ CStHUDActivationBookmark             │
 │  CPRgsHUDRenderer  (arrows, dist, street)│                   │ CPxyHUDInterface  FBlock 0xE1        │
 │  CPLrHUDRenderer   (lane guidance paths) │                   │ CPxyHUD_Terminal  FBlock 0x82        │
 │  CPHUDJVRenderer   (junction view bitmap)│                   └───────────────┬──────────────────────┘
 │  CPHUDIZRenderer   (map "IZ" for Kombi)  │                    MTP telegrams  │ mtp00-in/out (QNX msg)
 │ CPortationMasterBackwardCompatibility    │◄───────────────────────────────────┘  (visible on :7331)
 │  (HUD brightness/height per PIA profile) │
 │ logical device mHUDTerminal → FBlock 0x82│   not on :7331 (app-internal → MOST)
 └───────────────┬──────────────────────────┘
                 │ MOST control messages (FBlock.Inst.FktID.OpType + payload; long ones segmented)
                 │ devn-mlb / FPGA MLB block / INIC → MOST ring
                 ▼
        KOMBI (instrument cluster)  ── hosts 0x82 HUD_Terminal (inferred), 0xE0 KombiInterface/KIList (proven id)
          renders widgets + its own content (speed, SLI, CC, ACC …)
                 │  (physical link KOMBI → HUD: not in our dumps; outside knowledge says video link)
                 ▼
               HUD projector
```

---

## 2. FBlock identifiers (new, proven static)

Method: every `CPxy*` proxy in HmiMain has a small lookup function `mov #id,r4 ; call 0x08d0dcd4 ; dynamic_cast<CPxyX>`.
`xref.py 0x08d0dcd4` gives 80 call sites = the 80 proxies; `fbtab.py` reads the id and the typeinfo at each.
Cross-checks: 0x6F Monitor and 0xD1 PowerMode match the earlier live result (`m5-notes/input.md`); 0x05/0x52/0xE0/0xE5
match the senders in `private/captures/cic7331-*.log`; Second compares the same numbers (0x82 at 0x089c9c14 → "HUDTerminal
EVENT", `#16` → "MMI", 0xDA → "MapControl", 0x089c9cc6..0x089c9dc0).

| FBlock | proxy class (HmiMain) | | FBlock | proxy class |
|---|---|---|---|---|
| 0x00/01/02/03 | Network, NetBlock, NetworkMaster, ConnectionMaster | | 0xCD | NavigationInfo |
| 0x05 | Vehicle | | 0xCE | ISpeech, ISpeechTTS |
| 0x06 / 0x07 | Diagnosis / VideoSwitch | | 0xCF | HMIControl |
| 0x10 | ManMachineInterface | | 0xD1 | SystemFunction{PowerMode,PIA,SWT,FollowingMaster,…} |
| 0x15 | ControlElements* / CECenterStack / CEFondCommander | | 0xD3 / 0xD4 | MassStorageControl / SWUpdate |
| 0x20 / 0x22 | AudioMaster / AudioAmplifier | | 0xD7 / 0xD8 / 0xD9 | VideoConnectionMaster / VideoSink / EarlyVideoControl |
| 0x24 | AuxiliaryInput(+Analog), PersonalRadio | | 0xDA | MapControl |
| 0x31 / 0x32 | AudioDiskPlayerChanger / MultiMediaPlayer | | 0xDB / 0xDC / 0xDD | TiTelematics / DataComIP / DUMM |
| 0x40 / 0x42 / 0x43 / 0x44 | AmFmTuner / TVTuner / DABTuner / SatRadio | | 0xDE / 0xDF | TelematicAssistECall, TelematikTCU / TeleX |
| 0x50 / 0x51 / 0x52 / 0x54 | Telephone / GeneralPhoneBook / Navigation / Bluetooth | | **0xE0** | **KombiInterface, KIListBasic** |
| 0x6F / 0x71 | Monitor / Climate | | **0xE1** | **HUDInterface** |
| **0x82** | **HUD_Terminal** | | 0xE2 | Camera{NightVision,RearView,SideView,TopView} |
| 0xAB / 0xBE | TollCollect / Browser | | 0xE4 / 0xE5 | SoundApplications / CentralControlSystem, CCSVirtualFBlock |
| 0xC0 | CANDevices{ParkingFunctions,DriverAssistance,Hybrid,RR4,SeatBackWidth} | | 0xE7 / 0xEB / 0xED / 0xEE | RemoteApplication / DebugApplication / PIM / DataCommunication |
| 0xC1 / 0xC9 | MPEG_TS_Decoder / Services | | 0xF6 | DiagJob, DiagJob2 |

Full list with call-site addresses: `$TMPDIR/opencode/hud/fbtab.txt` (regenerate: `python3 xref.py 0x08d0dcd4 > x_dcd4.txt; python3 fbtab.py`).
This table also closes `CIC-VEHICLE-NETWORK-REVIEW.md` §H.3 item 5 ("numeric FBlock IDs") for the HMI side.

---

## 3. HmiMain side (settings)

### 3.1 Function IDs (proven static)

Constructors 0x08bd3588 (HUDInterface) and 0x08ce7be0 (HUD_Terminal) build one function object per member; the init
functions 0x08bd3630 / 0x08ce7c54 register each member with its FktID (`call 0x08d1b108(member, proxy, fktid)`).

| FBlock | FktID | function class | member | registered when |
|---|---|---|---|---|
| 0xE1 | 0x400 | `CControlHUD` | +0x6c8 | `0x08d16fdc(this,7) || (…,5) || (…,11)` |
| 0xE1 | 0x401 | `CStatusHUD` | +0x738 | same |
| 0xE1 | 0x410 | `CControlHUD2` | +0x7cc | `0x08d16fdc(this,23) || (…,24)` |
| 0xE1 | 0x411 | `CStatusHUD2` | +0x83c | same |
| 0xE1 | 0x415 | `CControlHUD2KOMBI` | +0x8c4 | same |
| 0x82 | 0xC01 | `CHUDSelection` | +0x6c8 | always |
| 0x82 | 0xC02 | `CAdjustHUD` | +0x748 | always |

The argument of `0x08d16fdc` (5/7/11 vs 23/24) selects two generations of the interface; what it tests (vehicle line or
device variant) is **untested**. Instance IDs: `m_FactoryInstID_CIC` (0x092e8f1c) for 0xE1 and `m_FactoryInstID_Kombi`
(0x092e9678) for 0x82 are zero in the file and set at run time (**value untested**; the car addresses 82.**00**, proven by capture).

### 3.2 What the HMI does with them (proven: symbol names; semantics inferred)

`CStHUDController` is a *screen state* (prefix `CSt` = state, as `CStMDriveController`), not a MOST stub. The earlier
reading "a stub the HMI registers" in `CIC-VEHICLE-NETWORK-REVIEW.md` §F.2 is **wrong**; the stubs HmiMain registers
are only 10.01, CF.01, E7.06, D1.26, CA.00 (proven, `var/runs/m5-run/m5-consoleV3C.log`, `REG_STUB` lines).

- inputs: `onStatusHUD`, `onStatusHUD2`, `onAdjustHUD`, `onHUDSelection`, `onStatusClamp`
- controls: `onBtnActionActivationHeadup`, `onGaOperationBrightnessHud`, `onGaOperationHeightHud`,
  `onGaOperationRotationBrightnessHeightHud`
- content selection: `onBtnActionInfoSelect{Navigation, CCMessages, SpeedLimitInfo, TurnSignalInfo, DriverAssistence,
  IBrakeDistanceInfo, MView}`; M-Drive pages have their own HUD view switches (`CStMDrive2Controller::onBtnActionHUD*`).

Payload layouts of 0x400–0x415 and 0xC01/0xC02 are **not decoded** (no capture holds a status; §7 step E2 gets them cheaply).
Second's side gives the fields of the status: `updateStatusHUD, offset brightness: %u, height adjustment: %u, selection
status: %u` (`CPortationMasterBackwardCompatibility`, which stores HUD settings per PIA profile: `writeHUDData, piaId:
0x%hx, data: 0x%hx`).

### 3.3 Car capture (proven, `private/captures/cic7331-{active,idle,km,run,seq}.log`)

```
[HMI=>82:00 1:02:47.685] 0x001 0x0 - (0005) 01 00 00 0C 02      Notification.Set, FktID 0xC02 (AdjustHUD)
[82:00=>HMI 1:02:47.695] 0xC02 0xF - (0001) 41                  Error, code 0x41
```
36 such pairs, one every 16.0 s, in all five captures; answer delay 10–13 ms. No message to or from E1.xx, no 0xC01.
Error 0x41 = "function not available" in the MOST standard (**outside knowledge**). Who answers (the cluster over the
ring, or Second's device layer locally) is **untested**. `runtime-20261217/sloginfo.txt` has no HUD line (proven, grep).

---

## 4. Navigation app side (content) — `CicHighEceUsaSecond`

### 4.1 Components (proven: strings at file offsets 0x1a95000–0x1aa0000, code 0x089c0000–0x08a00000)

| class / file | role |
|---|---|
| `HUDControlImpl`, `HUDControlThread` (Root declares the task and `MapRenderTask_HUDControlImpl`, `MapRenderTask_Kombi_HUD_IZ`) | owner; "HUDControl Rev 3.4.2" |
| `CPRgsHUDRenderer` | route-guidance symbol: creates the widget tree, sends text and vector icons, switches "TopFrames" |
| `CPHUDRGSDrawer` | `drawCircle(instance,x,y,radius,startAngle,endAngle,lineWidth)`, `setLineWidth` — roundabout/arc drawing |
| `CPLrHUDRenderer` + `CLaneGuidanceFSM` | lane guidance as vector paths (`MOVE_TO/LINE_TO/QUADRATIC_CURVE_TO/CUBIC_CURVE_TO`, stroke/fill paints) |
| `CPHUDJVRenderer`, `CPHUDJVConfig`, `CPHudMapJVImpl` (`jv_HUD`) | junction view: a BMP rendered by the map engine, converted (`bmpconvert`), RLE-compressed, sent in segments |
| `CPHUDIZRenderer`, `CPHudMapIZImpl` (`Kombi_HUD_IZ`, `izview_kombi`) | "IZ" map view for the cluster display, redraw on `Kombi_DisplaySelection` resolution change (`CKombiResolutionChangeFSM`) |
| `CPRLEDeCompressor` | RLE codec for the bitmaps |

Roles by coding: `Rueko mit HUD`, `L6 Kombi HUD`, `HUDL7_rgs/_jv/_iz`, `IZ: role L6 / L6 Rueko / L7`.
Coding gates read: `HEADUP_DISPLAY` ("coding: HEADUP_DISPLAY available / not available"), `GUIDING_KOMBI_HUD`,
`COMINGSTREET_KOMBI_HUD`, `JUNCTION_VIEW_HUD`, `NAVI_ROAD_PREVIEW`, `EINHEITEN_WEGSTRECKE`.

### 4.2 Widget tree created at connect (`createHUDInstancesForNavi`, proven strings)

`TopFrame` { `ComingStreet`, `Distance`, `Unit`, `Bargraph`, `1./2.GuidingIcon`, `1./2.DecreasingArrow`, `1./2.LaneGuidance` } ·
`TopFrame2` { `Distance2`, `Unit2`, `1./2.GuidingIcon2` } · `TopFrame3` { `Distance3`, `Unit3`, `Bargraph3`, `1./2.JunctionView` } · `Potentiometer`.
Logic visible in the strings: TF1 = advance notice ("Vorhinweis") with coming street; TF2 = close-range layout; TF3 = junction view;
`sending to MOST: dist=%s unit=%s`; units `KilometerMeter / GB_MilesYards / US_MilesFeet`; `FCHUD de-selected` (full-colour HUD
selected or not, from `HUDSelection`).

### 4.3 FBlock 0x82 function IDs used by Second (subagent result, `$TMPDIR/opencode/hud/sub1/FKTIDS.md`)

Recovered from the per-FktID dispatcher 0x089c85c4 (27 ids) and the error counters printed by
`"%dst re-init: mCreateInstanceErrorCount=…"` (0x089c9700).

| method | FktID | payload (parameters in order) | label |
|---|---|---|---|
| CreateInstance | 0x200 | widget type (1, 8 seen), 0, name string; result = instance id *(CORRECTED 2026-12-21, §9.4/§10: the instance id is chosen by the CIC and sent as the leading u16; the result is ignored)* | id proven, layout inferred |
| SetVisibility | 0x204 | visible flag | id proven |
| SwitchVisibility | 0x20E | one id | id proven |
| TextareaSetText | 0x210 | text string | id proven |
| ImageAddPolygon | 0x21D | id, 2 flags, point list (≤ 100 points) | id proven |
| PotentiometerSetValue | 0x227 | value, constant 2 | id proven |
| FrameAddItem | 0x22B | item id, flag (1/0/15), id | id proven |
| ImageAddCircle | 0x21E | instance, type, cx, cy, radius, 0, 0 | inferred |
| fill colour | 0x21B | colour | inferred |
| ImageRemoveAllItems | 0x220 | – | inferred |
| setBargraphAttributes | 0x229 (0x226 sibling) | 7 params | inferred |
| HUDSelection | 0xC01 | status → `->HUDSelection=%d` (0x089c887a); agrees with HmiMain | proven |
| ImageGetSize | 0xC03 | result w/h ("for JV resolution") | id proven |
| (redraw after resolution change / bitmap) | 0xC04 | unknown | untested |
| ImageAddBitmap (JV segment) | 0xC05 | 0, 0, 1|2 (RLE/raw, inferred), u8, u8, 1, data blob | inferred |
| dispatched, unnamed | 0x201 0x203 0x205 0x211 0x215 0x218 0x219 0x21C 0x21F 0x247 0x300 0xC00 | | untested |

Field widths, colour model, coordinate space and the terminal's resolution are **not decoded**. The terminal reports its own
size (`ImageGetSize returned %d/%d (w/h) for JV resolution`), so the bitmap size is negotiated, not fixed in the CIC.

### 4.4 Cluster (not HUD) content from the CIC, for contrast (proven strings, ids from §2)

FBlock 0xE0: `KombiInterface` (CIC consumes `ShowTimeDate`, `RangeTankStatus`, `BordcomputerAverage/Status2`,
`UnitSpeedSpeedometer`, `KombiExternalDisplay`; captures show 0x504, 0x512, 0x515 from E0.00), `KIListBasic` (text lists pushed
to the cluster — *CORRECTED 2026-12-21, §9.3: on the CIC the lists go out on FBlock 0xCA `KombiMiscFkts`; `KIListBasic` is the entry-head-unit variant*), and Second's `CalculatedNaviKI` / `OperationBordcomputer` (arrival time/distance). FktIDs of the last two: not extracted.

---

## 5. What originates where

| HUD content | origin | basis |
|---|---|---|
| turn arrow, roundabout arc, distance + unit, bargraph, coming street, lane guidance, junction view | **CIC** (Second, nav) as widget commands on 0x82 | proven static (§4) |
| HUD on/off, brightness, height, rotation, content-group selection | **CIC HMI** settings → 0xE1 / 0x82; values kept per profile by Second (PIA) | proven static (§3) |
| speed, speed-limit sign, CC messages, turn-signal, ACC/driver assistance, brake-distance info, M view | **not the CIC** — only selection switches exist in the CIC; KOMBI/other ECUs | inferred |
| final composition and the picture sent to the projector | terminal host (KOMBI, inferred) | inferred |
| phone/media lists | no HUD code path found in HmiMain/Second (cluster lists go through `KIListBasic`, 0xE0) | inferred (absence) — **CORRECTED 2026-12-21, see §9.1 and §11: the widgets exist (observed by the owner) and the path is FBlock 0xCA, not 0xE0** |

---

## 6. Open questions

| # | question | how to settle |
|---|---|---|
| Q1 | Is a HUD fitted and coded on this car (`HEADUP_DISPLAY`, `HUD_ACTIVATION`, `GUIDING_KOMBI_HUD`, `JUNCTION_VIEW_HUD`)? | user knows the hardware; coding: C1 below (same as LEDGER B39) |
| Q2 | Who answers 82.00 with error 0x41, and does 0xC01 `HUDSelection` deliver a status at boot? | C2 (trace from boot) |
| Q3 | Payloads of 0xE1 0x400–0x415 and 0x82 0xC01/0xC02 | E2 in the emulator, then C3 on the car |
| Q4 | Does Second actually send 0x82 widget traffic on this car during guidance? | C4 (`sloginfo`); a MOST-level tap (Q5) for the bytes |
| Q5 | A read-only tap for Second ↔ MOST traffic. `:7331` shows only HmiMain's telegrams (proven for our five captures: every line has `HMI` on one side). `MOIPSPY` needs an environment variable at process start = restart of the app = **not read-only, halt-and-ask**. The `mostoverip` TCP server port is still unknown. | static: find the MoIP listen port and whether the spy can be attached without restart |
| Q6 | Field widths / coordinate space / colours of the 0x82 widget protocol; the unnamed FktIDs | more static work on the setters (slot → type), or Q5 |
| Q7 | Instance id of 0xE1 (`m_FactoryInstID_CIC`) and what `0x08d16fdc(…,5/7/11/23/24)` tests | emulator memory read after boot (E1) |
| Q8 | KOMBI → HUD physical link and resolution | not answerable from CIC dumps |

---

## 7. What the emulator models today, and the plan

**Today (proven, `docs/emulator.md`, `car/tools/mirror/notes/mirror.md`):** the emulator runs HmiMain only; `fake-mtp` plays
Second and every other ECU (startup queue, `stat`/`set` rules, inject commands `mst/mss/hex`, log of every telegram).
Second and Root do not run, so the nav → HUD renderer path (§4) **does not exist in the emulator**. The startup registry
already lists 82.00 (taken from the capture) and replays its `0xC02` error 0x41; nothing models E1. Shadow mode
(`p_mirror` → `mirror_bridge.py`) forwards car→HMI statuses from `:7331`/ch4 and records ch2; it would carry 82/E1
statuses unchanged if the car sent any, and it never sends toward the car.

### Emulator first (no car)

- **E1** Name the FBlocks: put the §2 table and the §3.1/§4.3 FktIDs into the decoder used by `cic shadow report` /
  `mirror_bridge.py` so captures print `HUD_Terminal.AdjustHUD` instead of `82.00 0xC02`.
- **E2** Settings page: code `HEADUP_DISPLAY`/`HUD_*` active in the synthetic coding, add 82.00 and E1.<inst> to the
  registry, add `stat` rules for 82.00 0xC01/0xC02 and E1 0x401/0x411 (payloads probed, labelled as such), open
  Settings and operate brightness/height/selection. The fake-mtp log then holds HmiMain's exact `Set` payloads for
  0x400/0x410/0x415/0xC02 and which status makes the menu entry appear. Expected: the HUD entry appears only with the
  right coding + an active proxy (inferred from the Monitor/PowerMode precedent in `m5-notes/input.md`).
- **E3** (only after a car trace of 0x82 widget traffic exists, Q5) a host-side "HUD terminal" viewer that replays
  CreateInstance/SetText/AddPolygon/AddBitmap into a window. Running Second itself in the emulator is a separate, large milestone.

### Car, read-only, user present (commands are recommendations; none was run)

| # | action | class | command / method | expected |
|---|---|---|---|---|
| C1 | read the coding blocks | READ-ONLY | FTP GET of `/dev/eeprom/Coding/Cod_Master/*` to the Mac (LEDGER B39), decode offline with `firmware/tools/cafd` | values of `HEADUP_DISPLAY`, `HUD_*`, `GUIDING_KOMBI_HUD`, `JUNCTION_VIEW_HUD` |
| C2 | passive trace from as early as possible after a normal start by the user | READ-ONLY | `cic run --shadow car` (p_mirror, receive only), or the existing `:7331` reader | 82.00 0xC01 status or error; any E1.xx traffic |
| C3 | same trace while **the user** opens Settings > Head-up display on the iDrive and changes brightness, height, selection | READ-ONLY (we only listen; the user operates the car's own menu) | as C2 | `HMI=>E1`/`HMI=>82` Set payloads and the status answers |
| C4 | system log during active route guidance (user starts a route) | READ-ONLY | `sloginfo > /tmp/slog-hud.txt` then FTP GET; grep `HUD`, `FCHUD`, `HUDTerminal`, `Kombi_DisplaySelection` | whether `REASON_CONNECTED (HUD)` / widget activity appears |
| C5 | process/thread check | READ-ONLY | `pidin -p CicHighEceUsaSecond threads` (not `pidin fds`: see memory note / INCIDENT-2026-12-17) | `HUDControlThread` present |

Not proposed: `MOIPSPY` (needs an app restart), any `Set`/`Get` toward 82/E1 from our side (a car action), anything on `/dev/mlb/*`.

---

## 8. Corrections to earlier documents (append-only record)

- `CIC-VEHICLE-NETWORK-REVIEW.md` §F.2: `CStHUDController` is an HMI screen state, not a registered MOST stub (§3.2).
- Same document §H.3 item 5 ("numeric FBlock IDs only recoverable at run time"): recovered statically for all 80 HmiMain proxies (§2).
- `MODEL-NAMESPACE.md` §7 / `AA-INTEGRATION-BLUEPRINT.md` B4 ("HUD text/graphics cannot be written"): through the HMI name
  APIs that still holds; the mechanism that does write HUD graphics is Second's 0x82 widget protocol (§4).
- `PLAN-VISION.md` "CIC renders the image and sends it over HSD/LVDS/APIX to the KOMBI": not supported by the dumps. The CIC
  sends MOST widget commands and (for junction views) RLE bitmap segments; there is no configured CIC video output to the cluster.

---

# Part 2 — message formats, the list path, error 0x41, plan (appended 2026-12-21)

Static analysis of the same three binaries plus the existing `:7331` captures. No car action, no emulator run.
Labels: **proven** (file + address, or capture file:line) · **inferred** · **untested** · **observed by the owner** (seen in the car, not yet captured).
Addresses: `H:` = HmiMain VA (`firmware/local/f13-us/HmiMain.elf`), `S:` = `CicHighEceUsaSecond` VA (`$TMPDIR/opencode/m4/second.elf`).
Scratch (not committed): `$TMPDIR/opencode/hud/s2/` (`t.py` disassembler wrapper, `fc.py` parameter types per function, `tr2.py` call tracer, `gref.py` GOT references).
Privacy: captured list rows contain the owner's radio stations and the odometer; none are quoted here, only the fixed UI texts.

## 9. Corrections (append-only; the original sentences above are kept and marked)

| # | earlier statement | correction | basis |
|---|---|---|---|
| 9.1 | §5 "phone/media lists: no HUD code path found" | In the car, the steering-wheel controls show the current song in the HUD with up/down to change it, and an incoming-call widget also appears. Those widgets exist. The sender is HmiMain's instrument-cluster application on FBlock **0xCA** (§11). Whether the cluster draws that same list into the HUD is decided in the cluster, not in the CIC. | **observed by the owner, not yet captured**; path proven static + capture (§11) |
| 9.2 | §0 item 5, §6 Q1 "whether a HUD is fitted is not established" | The car has a HUD. Coding values (`HEADUP_DISPLAY`, `GUIDING_KOMBI_HUD`, `JUNCTION_VIEW_HUD`) are still unread. | **observed by the owner** |
| 9.3 | §4.4 / §1 diagram "`KIListBasic` (0xE0) pushes text lists to the cluster" | On the CIC the lists are three properties of a function block the HMI itself hosts: **0xCA `KombiMiscFkts`** (0xC01/0xC02/0xC03). `CPxyKIListBasic` (0xE0, functions 0xC04/0xC05) has only the instance constant `m_FactoryInstID_EntryHU_CHAMP2` and is used by `CPeerICLowWindow`, the entry-head-unit variant. | proven: `H:0x089ee750` (constructor, FBlock 0xCA and the four function ids), `H:0x08be9386/0x08be9394` (0xC04/0xC05); "CHAMP2 only" inferred from the symbol name |
| 9.4 | §4.3 "CreateInstance … result = instance id"; sub-agent note "session handle = widget instance/session id" | The leading u16 of every 0x82 method call is the widget instance id, chosen by the CIC. The result handler of CreateInstance is an empty function, so nothing is learned from the answer. | proven: `S:0x09ad630c` → `S:0x089c8934` (empty); same value passed to later calls (§10.3) |
| 9.5 | §4.3 rows "FrameAddItem: item id, flag, id", "SwitchVisibility: one id", "ImageAddPolygon: id, 2 flags, point list" | Field meanings and widths in §10.2. | proven widths, inferred meanings |
| 9.6 | §4.3 "ImageGetSize 0xC03, result w/h" | The handler that prints `ImageGetSize returned %d/%d` hangs on the dispatcher entry for 0xC03 (`S:0x089cf404`), but the function object with id 0xC03 has six input-like members and the object with id 0xC04 has no input and two u16 after the error pair. Which of the two returns width/height is **open**. | proven members (`fc.py`), conflict unresolved |
| 9.7 | `LEDGER.md` A18 (tentative: `15:02` 0x512 = volume-up, 0x400 = volume-down, 0x513 = voice) | Static names of the `ControlElementsMFL` functions: 0x400 TelephoneButton, 0x401 AudioVolumeButton, 0x511 SearchSwitch1, 0x512 PTTButton1, 0x513 SpecialFunctionButton, 0x516 SpecialFunctionButton2, 0xC30 RotarySteps, 0xC31 RotaryPress. A18 was already marked unresolved; the ledger itself is not edited here. | proven: `H:0x08ba09b4–0x08ba0b3c` (member ↔ id), member ↔ class by the vtable literal after each member constructor (`H:0x08ba076c…0x08ba0948`) |

---

## 10. FBlock 0x82 `HUD_Terminal` — message formats (sender: `CicHighEceUsaSecond`)

### 10.1 Envelope

- Every drawing function is a MOST **method**: the CIC sends `StartResultAck` (OpType 6) and gets `ResultAck` (0xD) or `ErrorAck`. **proven** for the op kinds used in the parameter lookup (`S:0x08f5ad64`, kind 6 for the request list, 13 for the result list; e.g. `S:0x089edde4` uses 6); the on-wire OpType values are the MOST standard ones (**inferred**; the same pattern is visible for another block in `private/captures/cic7331-seq.log:` `[HMI=>03:00] 0x053 0x6 - 01 05 00 BB` → `[03:00=>HMI] 0x053 0xD - 01 05`).
- Payload = `handle (u16)` + the function's parameters in declaration order. **proven**: each function object has a u16 member first (`+0x1ac`, constructor `S:0x080ade44`), `open(handle)` = `S:0x08f5e1d0`, and the setter index order equals the member order for 0x21D, 0x21E, 0x227, 0x229, 0x22B, 0xC05 (cross-check of `fc.py` against `sub1/seq1.txt`).
- **The handle is the widget instance id** (§9.4). Text, visibility, polygon … all pass the instance they act on as the handle (`S:0x089e6ffc` setText(instance, text): `open(instance)`).
- Byte order big-endian, strings as `encoding byte + characters + terminator`: **inferred** (MOST convention; polygon points are written high byte first, proven below; captured strings on 0xCA are `00` + UTF-16BE + `00 00`, §11.3). The string setter sets attribute 0 before the text (`S:0x089ede54`), consistent with encoding id 0.
- Target address: FBlock 0x82, instance 0x00 (**inferred** from HmiMain's `82:00` in the captures; Second's own telegrams are not in any capture).
- Parameter classes (**proven** by the range check in each constructor): `S:0x080adb3c` u8 · `S:0x080ade44` u16 · `S:0x080adcc0` s16 · `S:0x080adfa0` 32-bit · `S:0x080ad9b8` s8 (default −128) · `S:0x080afcbc` bool · `S:0x08f4678c` string · `S:0x080acd94` stream. Every function object ends with `u8 + stream(10)`: the error code and error info of the ErrorAck (**inferred**).

### 10.2 Functions (FktID proven from the constant each constructor stores at `+24`; "in" = request parameters after the handle)

| FktID | name | in (after `handle u16`) | notes | label |
|---|---|---|---|---|
| 0x200 | CreateInstance | `u8 type`, `u8` (0; 2 for the Bargraph), `string name` → result `u16` (ignored) | types used: **1** text area, **4** image, **7** bargraph, **8** frame | ids/widths/values proven (`S:0x089ebf44`, `S:0x089c8e6c–0x089c9600`); type names inferred from the widget names |
| 0x201 | ? | `string` → result `u16` | never sent by the nav renderer | untested |
| 0x203 | ? (reset / destroy) | none | sent once with handle 0 before the first CreateInstance (`S:0x089c8e42–0x089c8e62`, accessor `S:0x089f4816`) | id + use proven, name inferred |
| 0x204 | SetVisibility | `bool visible` | `setVisibility(%u, %s)` | proven (`S:0x089e70fe`) |
| 0x205 | ? (GetVisibility) | none → result `bool` | not used | untested |
| 0x20E | SwitchVisibility | `u16 to` | handle = instance to hide, parameter = instance to show: `switch %u -> %u` | proven (`S:0x089e6e30–0x089e6eec`) |
| 0x210 | TextareaSetText | `string text` → result `u8` | `MOST (set text): instance=%u, text=%s` | proven (`S:0x089e6ffc`) |
| 0x211 | ? | `u8 ×5` | not used | untested |
| 0x215 | ? | `s16, s16, s16, u16` | not used | untested |
| 0x218 | ? | not decoded (special send path at `S:0x089e673a`) | | untested |
| 0x219 / 0x21C | ? (one of them is probably the line width: `setLineWidth` exists) | `u8` | senders `S:0x089e67ee`, `S:0x089e6c22` | untested |
| 0x21B | fill colour | `u8 colour` | ` fill-color %u on instance %u` — a colour **index**, no RGB anywhere | id proven, meaning inferred |
| 0x21D | ImageAddPolygon | `u16 item`, `u8 kind`, `u8 nPoints`, `stream points` | item = per-image counter kept by the drawer (`*(u16*)(this+8)`, +1 after each send); kind = 2 (two callers) or 3 (`drawPolygon(w instance)`); points: **4 bytes each = x u16 BE, y u16 BE** | proven (`S:0x089e62f4–0x089e63b4`; point packing `S:0x089db586–0x089db5f0`) |
| 0x21E | ImageAddCircle | `u16 item`, `u8 type`, `s16 cx`, `s16 cy`, `u16 radius`, `32-bit`, `32-bit` | fixed "destination" circles: type 2, centre (63,22) r 12 and (67,19) r 8, last two 0; for arcs the last two are start/end angle (`drawCircularArc(… startAngle, endAngle, lineWidth)`) | widths + constants proven (`sub1/seq1.txt` `089e650c…`), angle meaning inferred |
| 0x21F | ? | `u16, u16` | not used | untested |
| 0x220 | ImageRemoveAllItems | none | `clearImageItemsContent(%u)` | proven use, name inferred |
| 0x226 | ? | `u8, bool` | | untested |
| 0x227 | PotentiometerSetValue | `32-bit value`, `s8` (constant 2) | value + exponent pair (inferred) | widths proven (`S:0x089e728e`) |
| 0x229 | setBargraphAttributes | `u8` (1), then 3 × (`32-bit`, `s8`) | | widths proven, meaning untested |
| 0x22B | FrameAddItem | `u16 child`, `u8 flag`, `u16 cell` | handle = frame. Cells used in TopFrame: 2 Unit, 3 ComingStreet, 4 icon, 5 Distance, 6 Bargraph; flag 1 or 0, 15 for the Bargraph | values proven (`S:0x089ccb92–0x089cce32`), meaning of child/cell inferred |
| 0x247, 0x300, 0xC00 | ? | 0xC00 has three strings | registered, handlers are stubs | untested |
| 0xC01 | HUDSelection | property; status read as u16 → ` ->HUDSelection=%d` | selects the "full colour HUD" path (`FCHUD de-selected`) | proven (`S:0x089c887a`) |
| 0xC03 / 0xC04 | ImageGetSize / redraw after resolution change | 0xC03: `u8,u8,u8,u8,u16,u8`; 0xC04: no input, two `u16` after the error pair | see §9.6 | open |
| 0xC05 | ImageAddBitmap (junction view segment) | `u16` (0), `u16` (0), `u8` (1 or 2), `u8`, `u8`, `u8` (1), `stream data` | `RLE JV data: StreamSize %d B mCurrentJVSegmentToSend %d of %d`; the two middle u8 are segment number / count (inferred); 1 or 2 = raw or RLE (inferred) | widths proven (`S:0x089f3e84`), meaning inferred |

Not decoded: the stream framing on the wire (length prefix or rest-of-message), the colour table, the bargraph value scale, the RLE scheme (`CPRLEDeCompressor`), pixel format of the junction-view bitmap (`bmpconvert`).

### 10.3 Widget life cycle (proven from `createHUDInstancesForNavi`, `S:0x089c8c7c–0x089c9700`; name ↔ stack slot mapping inferred from construction order and confirmed by the three frames landing on type 8)

1. `0x203` handle 0 (reset).
2. `CreateInstance` for each widget, fixed ids:

| id | type | name | | id | type | name |
|---|---|---|---|---|---|---|
| 1 | 8 frame | TopFrame | | 0x0C | 8 | TopFrame2 |
| 2 | 1 text | ComingStreet | | 0x0D / 0x0E | 1 | Distance2 / Unit2 |
| 3 | 1 | Distance | | 0x0F / 0x10 | 4 | 1./2.GuidingIcon2 |
| 6 | 1 | Unit | | 0x11 | 8 | TopFrame3 |
| 4 / 7 | 4 image | 1./2.GuidingIcon (other branch: GuideIcon / GuideIcon2) | | 0x12 / 0x13 | 1 | Distance3 / Unit3 |
| 8 / 9 | 4 | 1./2.DecreasingArrow | | 0x14 | 7 | Bargraph3 |
| 0x0A / 0x0B | 4 | 1./2.LaneGuidance | | 0x15 / 0x16 | 4 | 1./2.JunctionView |
| 5 | 7 bargraph (second byte 2) | Bargraph | | | | |

3. `FrameAddItem` puts each child into a cell of its frame (`added comingStreet / Distance / Bargraph / Unit / Icon1 / Icon2`).
4. There is **no remove/destroy per widget** in the renderer: widgets are created once per connection and from then on only filled, cleared and shown/hidden. After errors the whole set is rebuilt (`%dst re-init: mCreateInstanceErrorCount=…`). **proven** (no sender for a destroy other than step 1), behaviour on the car untested.

Every image exists twice ("1." and "2."): the renderer draws into the hidden one and then sends one `SwitchVisibility(shown → hidden)`, i.e. double buffering (`mVisibleGuidingInstance`, `mVisibleArrowInstance`). **proven** strings + sender; **inferred** purpose.

### 10.4 How the navigation screen is updated (order proven from senders and log strings; timing untested)

- **New manoeuvre icon:** `ImageRemoveAllItems(hidden icon)` → colour/width setters → one `ImageAddPolygon` per outline (arrow body, side streets; ≤ 100 points per polygon, warning `more than 100 coordinates in addPolygon`) and `ImageAddCircle` for roundabouts/arcs → `SwitchVisibility(shown, hidden)`. Coordinates are image-local pixels: x = origin.x + dx, y = origin.y − dy, origin kept in the drawer (`this+0x22c/+0x230`); one hard-coded fix moves point (41,50) to (41,51) (`S:0x089db586`).
- **Distance:** `TextareaSetText(Distance, "<number>")` and `TextareaSetText(Unit, "<unit>")` (`sending to MOST: dist=%s unit=%s`); the bar: `PotentiometerSetValue(Bargraph, value, 2)` after `setBargraphAttributes`.
- **Street name:** `TextareaSetText(ComingStreet, name)`, suppressed when `COMINGSTREET_KOMBI_HUD` is not coded.
- **Layout switch:** TopFrame (advance notice with street) ↔ TopFrame2 (close range) ↔ TopFrame3 (junction view) by `SetVisibility`/`SwitchVisibility` on the frames (`switchVisibilityTopFrame2`, `JV shown, switching to TF1/TF2`).
- **Lane guidance:** vector paths (`MOVE_TO / LINE_TO / QUADRATIC_CURVE_TO / CUBIC_CURVE_TO`) are flattened by `CPLrHUDRenderer` into polygons for the LaneGuidance images (`drawing LR with %d points to instance %d`). How curves are flattened: not decoded.
- **Junction view:** the map engine renders a BMP (`jv_HUD`), it is converted and RLE-compressed, the size is asked from the terminal, and the data goes out in numbered segments with 0xC05; the next segment is sent on the ResultAck of the previous one (`sent JV packet %d of %d and sending %d`). Only when `HUDSelection` says the full-colour HUD is selected and `JUNCTION_VIEW_HUD` is coded.
- **Guidance off:** frames hidden with `SetVisibility(false)`.

---

## 11. Media and phone lists → cluster/HUD: FBlock 0xCA `KombiMiscFkts`

### 11.1 Who sends

**HmiMain**, not Second. HmiMain contains a second, small user interface for the instrument cluster: `CHmiInstrumentClusterApp` ("HmiIC") with controllers and list models for every source — `CICRadioFmTableModel`, `CICCDAudioTableModel`, `CICESPlaylistTableModel`, `CICMULFPlaylistTableModel`, `CICPersonalRadioTableModel`, `CICSatRadioTableModel`, `CICDAB…`, `CICStdAudioListController`, `CICAudioModeController`; phone: `CICIncomingCallController`, `CICOutgoingCallController`, `CICActiveCallController`, `CICEndCallController`, `CICReDialListTableModel`, `CICLastDialListTableModel`, `CICPhoneStateController`; also `CICSVSDialogController` (speech), `CICA4AController` and `CICTUIController` (`ICA4A got A4A _Text %s`). **proven** (HmiMain strings `0xfbac88–0xfbfa0c`, symbols `__OTFHmiIC_*`).

Its widgets are "peers" (`CPeerICWindow`, `CPeerICTitleLabel`, `CPeerICList`, `CPeerICLabel`, `CPeerICButton`, `CPeerICSignalQualityGauge`). `CPeerICWindow::updateKombiMiscFkts` (`H:0x089ed700–0x089edb70`) serialises the visible window into three properties of the stub `CStbKombiMiscFkts` and notifies them in this order: content, position, info (`H:0x089eda26`, `0x089eda32`, `0x089eda3e`). The stub is **FBlock 0xCA** (`H:0x089ee762`), registered by HmiMain as CA.00 (`REG_STUB`, §3.2):

| FktID | property | member | basis |
|---|---|---|---|
| 0x247 | KmIndicator | +0x35c | `H:0x089ee7e2` |
| 0xC01 | KIListInfo | +0x398 | `H:0x089ee7ee` |
| 0xC02 | KIListContent | +0x3f8 | `H:0x089ee7fa` |
| 0xC03 | KIListPosition | +0x444 | `H:0x089ee806` |

So the CIC does **not** draw this list: it publishes a text model (title, rows, cursor), and whoever subscribed draws it. The subscriber is the cluster (**inferred**: no Notification.Set toward CA.00 is in the captures; their time stamps start at 0:57, so the registrations made at start-up are not in them). That the same list is what appears in the HUD is **observed by the owner, not yet captured**; nothing in the CIC distinguishes cluster display and HUD for it.

### 11.2 In the existing captures (proven)

`private/captures/cic7331-seq.log:1208–1512`: twelve updates, each = three Status telegrams within ~5 ms, e.g. lines 1293–1295:

```
[HMI=>CA:00 1:13:34.542] 0xC02 0xC - (0137) 00 00 00 | 00 01 06 02 01 01 00 <"AUX active"> 00 00 00 | 00 02 06 02 01 01 00 <"Operation not active"> … | FF FF 06 FF FF FF 00 00 00 FF
[HMI=>CA:00 1:13:34.545] 0xC03 0xC - (0007) 06 00 03 00 00 00 00
[HMI=>CA:00 1:13:34.546] 0xC01 0xC - (0020) 06 06 00 00 00 00 <"AUX"> 00 00 00 00 00 04 01 03
```

Each update follows a `[15:02=>HMI] 0x513` press/release pair (lines 1218/1222, 1244/1266, 1297/1298 …) = `SpecialFunctionButton` (§9.7) and an audio source change FM ↔ AUX (`03:00 0x053`, `40:01`/`24:0b 0x120`). An FM update carries the station list (lines 1239–1241, 1400–1402: 30 rows, position 28 or 29 of 43/44). `0x247` goes out with a constant 4-byte value in all five captures (57 times).

### 11.3 Formats

Field types are **proven** from each property's text-dump routine (one typed converter per field: `H:0x08d1f1fc` u8, `H:0x08d1f34c` u16, `H:0x08d1f56c` string, local ones = one-byte enums) and agree byte for byte with the captures. Field **names** are not in the binary; the meanings below are **inferred** from captured values and from the code that fills them.

**String** = `00` + UTF-16BE characters + `00 00` (proven, capture).

**0xC03 KIListPosition** (7 bytes; dump `H:0x089f00f8–0x089f014c`)

| field | type | meaning |
|---|---|---|
| ListID | u8 | update counter, same value in all three telegrams of one update; a global byte incremented when the content changed (`H:0x089ed9d4–0x089eda18`) |
| a | u16 | number of rows (3 for the three-line AUX text, 43/44 for the FM list) |
| b | u16 | 0 for text windows; equal to c in list windows |
| c | u16 | focused row, 1-based, 0 = none (`H:0x089ed95e–0x089ed96a`: index of the focused child + 1) |

**0xC01 KIListInfo** (dump `H:0x089eef54–0x089ef0f2`)

| field | type | captured values |
|---|---|---|
| ListID | u8 | as above |
| e1 | enum u8 | 01 with FM, 06 with AUX, 00 when the window is closed → list/source kind |
| e2 | enum u8 | 00 |
| n | u16 | 0000 |
| title | string | "FM", "AUX", or empty |
| text2 | string | empty in all captures |
| e3 | enum u8 | 02 empty window, 03 list with rows, 04 text lines (the generic path sets 4 when rows exist, `H:0x089ed984`) |
| e4, e5 | enum u8 | 01, 03 in every open window; 00 00 when closed |

**0xC02 KIListContent** = 3 header bytes (`00 00 00` in every capture, not decoded) + rows + end row. Row (dump `H:0x089ef618–0x089ef6c4`; 24 bytes per row in memory):

| field | type | meaning |
|---|---|---|
| Pos | u16 | row number, 1-based (`H:0x089ed8fe`: index + 1) |
| ListID | u8 | as above |
| A | enum u8 | 01 = list entry (stations), 02 = text line |
| B, C | enum u8 | 00 01 for stations, 01 01 for text lines |
| Text | string | |
| D | enum u8 | 00 |

End row: `FF FF | ListID | FF FF FF | empty string | FF`. A closed window is the end row alone (13 bytes, e.g. line 1510).
The FM updates carry 30 rows although the position says 43/44 rows: whether that is a window around the cursor or a cut after 30 is **open** (cursor was 28/29, inside both).

**0x247 KmIndicator**: u32 (kilometres, inferred from `CDevKombiMiscFkts::backup km=%d`).

### 11.4 From a steering-wheel press to a list update (static chain **proven**; never captured for the scroll wheel)

1. The wheel buttons are FBlock **0x15 `ControlElementsMFL`**, instance 02 on this car (`[15:02=>HMI]`, capture). Functions in §9.7. 0xC30/0xC31 are only registered when a variant test passes (`H:0x08ba0af8–0x08ba0b1c`, four calls of `0x08d16fdc`, arguments not read).
2. `CICControlElementsMFLController` turns statuses into IC key events (`H:0x08905bc4(key, pressed, count, 0)`), only while a state value is 3…5 (`H:0x08979cb0`, meaning not decoded):
   - **RotarySteps 0xC30** (`H:0x082d3324`): one byte, 0xFF ignored; `> 127` → key 11 with `value − 127` steps; `< 127` → key 10 with `127 − value` steps; ignored during 499 ms after a block timer (`H:0x082d337c`).
   - **RotaryPress 0xC31** (`H:0x082d3408`): 0 → key 9 released, 1 → key 9 pressed.
   - **TelephoneButton 0x400** (`H:0x082d31d4`) → key 19; **SpecialFunctionButton 0x513** (`H:0x082d3280`) → key 24.
   - Log texts of the consumers: `KEY_MFL_LEFT/RIGHT pressed`, `KEY_MFL_PRESS pressed`, `KEY_MFL_MODE pressed`, `KEY_MFL_TELEPHONE pressed` → 10/11 = up/down, 9 = press, 24 = MODE, 19 = phone (**inferred** pairing).
3. The active IC controller moves the cursor in its table model or switches source; the window is marked dirty (`CPeerICWindow::m_bNeedsUpdate`).
4. `updateKombiMiscFkts` sends 0xC02 + 0xC03 + 0xC01 with a new ListID (§11.1). For a pure cursor move the expected minimum is a new 0xC03 (**untested**: all captured updates are source changes).
5. A press selects the row; the IC controller then calls the normal audio/phone proxies (tune, play track, dial, `CICEndCallController_hangup`) (**inferred** from the class names).

Phone: the incoming-call window is the same mechanism with `CICIncomingCallController` (**inferred**; no call is in any capture).

---

## 12. Why 82.00 answers HmiMain's 0xC02 with error 0x41

Facts (**proven**, `private/captures/cic7331-*.log`, e.g. `cic7331-active.log:59–60`):

- The request is a notification registration (`0x001` Set, `01 00 00 0C 02`) for 0xC02 `AdjustHUD`. The answer arrives 10–13 ms later **on 0xC02 itself** as Error with one byte `41`.
- Blocks that refuse a registration answer differently: `[52:00=>HMI] 0x001 0xF - 20 10 0C 2B`, `[BE:01=>HMI] 0x001 0xF - 20 10 0D 49` (error on function 0x001, code 0x20 + the function id).
- The 16 s rhythm is not specific to the HUD: the unanswered registrations to 52.00 (five functions) and BE.01 repeat on the same 16.0 s grid in the same files. It is HmiMain's general retry.
- HmiMain never asks for 0xC01 `HUDSelection` and nothing addresses 0xE1 in these captures.

Reading (**inferred**):

- 82.00 accepted the registration and delivered the first value of the property as "error 0x41". In the MOST standard 0x41 is "not available": the function exists but cannot be served **now** (outside knowledge, not from a dump). A missing HUD would not look like this: there would be no 82.00 to answer, or an error on 0x001 as with 52.00/BE.01.
- So the capture is consistent with a fitted HUD whose adjust function (height/rotation setup) is idle. It says nothing about the widget functions 0x2xx, which belong to Second and are invisible on `:7331`.
- The first sentence of §0 item 5 ("82.00 is addressable but `AdjustHUD` is not served") stands; the doubt about the hardware is withdrawn (§9.2).

**Untested:** which car state makes 0xC02 available (HUD switched on, engine running, the Settings > Head-up display page open); whether the cluster or a local layer in Second produces the answer; why HmiMain keeps 0xC02 registered permanently but 0xC01 not (the consumers are `CStHUDController::onAdjustHUD` and `CStHUDActivationBookmark::onHUDSelection`).

---

## 13. Open questions (additions to §6)

| # | question | how to settle |
|---|---|---|
| Q9 | Does the cluster subscribe to CA.00, and is the HUD list the same model as the cluster list? | recording from a start of the unit (P-A below) + the owner comparing HUD and cluster |
| Q10 | A cursor move: only 0xC03, or all three? The 30-row limit of 0xC02 with longer lists. | recording P-B |
| Q11 | Bytes of `15:02` 0xC30/0xC31 on this car, and whether 0xC30/0xC31 are registered at all for this variant | recording P-B; static: arguments of `0x08d16fdc` at `H:0x08ba0af8` |
| Q12 | Incoming call: which window (title, rows, e1/e3 values), and what the accept/reject keys send | recording P-C |
| Q13 | Meaning of KIListInfo e1…e5, KIListContent A/B/C/D and the 3 header bytes | recordings + the enum converters `H:0x089f01ec…0x089f0528` |
| Q14 | State in which `AdjustHUD` 0xC02 stops answering 0x41; payloads of 0xC01/0xC02/0xE1 | recording P-D (= C3 of §7) |
| Q15 | 0x82 widget traffic bytes: stream framing, colour indices, bargraph scale, RLE, 0xC03 vs 0xC04 | needs a read-only view of Second's telegrams (Q5); static work on `CPRLEDeCompressor` and the 0x229 caller in the meantime |
| Q16 | Terminal coordinate space and size (the fixed circles at (63,22) and (67,19) suggest icon images around 128 × 48 or smaller) | `ImageGetSize` answer in a trace; static: constants in `CPHUDRGSDrawer` |
| Q17 | Do `CICA4AController` / `CICTUIController` give a supported way to put own text into the cluster list (BMW Apps path)? | static follow-up in HmiMain |

---

## 14. Plan

1. **This documentation** (done here; uncommitted until the owner approves).

2. **Passive recording at the car, owner present.** READ-ONLY: only listening with the project's existing tools (`cic run --shadow car`, receive only, or the `:7331` reader); the owner operates the car's own controls. Nothing was run for this document. State before the first command, as CLAUDE.md §1a/§2 require: class READ-ONLY, expected result, abort condition (any line sent toward the car, or the unit misbehaving → stop listening, do nothing else).
   - **P-A start:** begin the recording as early as possible after a normal start by the owner → registrations toward CA.00, first 0xC01/0xC02/0xC03, `82:00` 0xC01/0xC02, any E1.
   - **P-B media:** per source (FM, a USB/Bluetooth playlist): thumb wheel one step up, one step down, several steps, press to select, MODE. Owner notes for each step what the HUD and the cluster show (a phone video of both is enough) → 0xC30/0xC31 bytes, which of the three properties change, row window behaviour.
   - **P-C phone:** incoming call (accept once, reject once), outgoing call from the redial list with the wheel, call end → the call window model and key events.
   - **P-D HUD settings:** Settings > Head-up display: on/off, brightness, height, rotation, each content checkbox → 0xC01/0xC02/0xE1 payloads and when 0x41 disappears.
   - **P-E route guidance:** a short guided drive (or guidance started while parked) with at least one turn, one roundabout and, if possible, a junction view. `:7331` shows only HmiMain's side (expected: little or nothing on 0x82 beyond 0xC01/0xC02). For the widget messages themselves record what is read-only today: `sloginfo` before/after (C4 of §7: whether `MOST (set text)…`, `REASON_CONNECTED (HUD)` lines exist is **untested**) and a video of the HUD as ground truth. A tap for Second's telegrams stays open (Q5); `MOIPSPY` is not proposed (needs an application restart = halt-and-ask).

3. **Simulated HUD/cluster window in the emulator**, checked against the recording. Two independent parts:
   - **List window** (media/phone): a host-side viewer that subscribes to CA.00 in `fake-mtp` and draws title, rows and cursor from 0xC01/0xC02/0xC03 (§11.3). The emulator already runs HmiMain including the HmiIC application (its `CDevKombiMiscFkts::restoreSettingsFromKey` line is in `m4-notes/hmimain-boot.md`), so this needs no Second. Keys are injected as `15.02` statuses 0xC30/0xC31/0x513/0x400. Check: replaying P-B/P-C inputs must reproduce the recorded telegrams.
   - **Navigation widgets**: a terminal model implementing §10 (instances, frames with cells, text, polygons, circles, visibility switch, bitmap segments). Second does not run in the emulator, so the first input is a hand-written script of the §10.3/§10.4 sequence, later a decoded trace if Q5 is solved. Until then this part is checked only against the video, and is labelled as such.

4. **Prototypes that fill the existing media/caller windows**, emulator only: feed the HmiIC table models through `fake-mtp` (track list, station list, call state) and, separately, look at Q17 for an app-side text path. No new message type is introduced; the HMI's own serialiser produces the telegrams.

5. **Open decision (owner): the rule under which the project's own code may ever send a message toward the cluster.** Nothing in steps 1–4 sends anything to the car. Before that changes, the owner defines the rule (which FBlock/functions, in which car state, with which rollback), and it is written into CLAUDE.md like the other gates. Risks to weigh:
   - **Fault codes:** unexpected or malformed telegrams can be logged by the cluster or the head unit as communication faults; clearing them is a diagnostic action of its own.
   - **Cluster/HUD state:** widgets or lists left in an inconsistent state (stale instance ids, a list id the HMI does not know) may stay on screen until the next sleep cycle; the cluster's handling of bad input is unknown and the cluster is not a unit we can restore.
   - **Conflict with the navigation program:** Second owns the 0x82 instances 1…0x16 and re-creates them after errors; HmiMain owns CA.00 and re-sends all three properties on every change. A second writer races both, and can trigger Second's re-init path or be overwritten at any time.
   - **Reach:** the only tested path to the ring from our side is through the HMI process; sending from inside it also touches the G2b conditions (nothing on the HMI thread but bounded shared-memory work).
   The lowest-risk form, to be judged then, is to let the car's own serialiser speak (step 4's approach on the car), not to emit raw 0x82 or 0xCA telegrams.
