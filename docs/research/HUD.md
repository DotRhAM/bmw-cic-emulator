# HUD — how the CIC talks to the Head-Up Display (2026-12-21)

> **Summary, rules and how-to: [../hud.md](../hud.md)** (2026-12-22). This file is the research record, in the order things were found.
> Settled since the first parts were written: the car has a HUD and it draws (Q1); the area ids of §10.3 are not this car's; subtype and
> the area number are explained in ../hud.md "Commands" (§10.1 left them open); our own program can draw (§14 item 5, §20).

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

---

# Part 3 — A4A/TUI text, cluster list trigger, own-text options, emulator (appended 2026-12-21)

Static analysis of `firmware/local/f13-us/HmiMain.elf` plus the emulator unit `hud3` (one run, stopped; logs
kept). Labels: **proven** = file + address/offset or quoted command/log line; **inferred**; **untested**;
**observed by the owner**. No car action. `private/dumps/` read-only (no forbidden pidin/cert/env files
read). Scratch (not committed): `$TMPDIR/opencode/hud/s3/` (`NOTES.md`, `sub_a4a.md`, `sub_tui.md`,
`sub_opts.md`, `emu.md`, `d.py`, `mtp_*.txt`, `otf_txt*.txt`). Addresses below are HmiMain VAs (base
`0x08040000`, as in Part 2). Privacy: no captured personal strings are quoted.

## 15. Corrections (append-only; original text above is kept)

| # | earlier statement | correction | basis |
|---|---|---|---|
| 15.1 | §14 step 3: "The emulator already runs HmiMain including the HmiIC application (its `CDevKombiMiscFkts::restoreSettingsFromKey` line is in `m4-notes/hmimain-boot.md`)" | In the emulator run of Part 3, the CA.00 stub registered at boot is the **Rueko** one created by `CHmiAppProcUnit` (`H:0x082052f0`, log `creating and registering KombiMiscFkts fblock (Rueko)`), and only function `0x247` exists on CA.00. `0xC01/0xC02/0xC03` are rejected as invalid functions and never emitted. The `CDevKombiMiscFkts` that registers those three (via base `CStbKombiMiscFkts` ctor `H:0x089ee748`, calls at `H:0x089ee7de..0x089ee80c`) is created only by `CHmiICProcUnit` slot4 (`H:0x082c3cdc`, call to `H:0x082f6d70` at `H:0x082c3d70`); no `CHmiICProcUnit`/HmiIC startup trace appeared in this run. So the restore line in the boot note is not evidence that the HmiIC list was registered. | **proven** logs/static call sites (`emu.md` §2–§3); cause of HmiICProcUnit inactivity **inferred/open** |
| 15.2 | Q17 (§13) | Q17 is answered **negative** for the public plugin/framework API: no API reaches `CICA4AController` (event) or `CICTUIController` (AuxiliaryInput) from a plugin. See §19–§20. | **proven static** (`sub_opts.md`) |

## 16. Answer in short

1. **The A4A text ("A4A _Text") is not a separate message from the A4AApp plugin binary.** The stock
   `Plugins/A4AApp` is `{staticLibrary}` with an empty page XML; the A4A/RemoteHMI implementation is linked
   into HmiMain (`CRemotingServiceSession`, `CHmiCommunicator`, `CA4ADataProxyDispatch`, `CRHMIEntertainmentInfo`).
   The text is the remote-app model text1, set by the phone/remote app over the A4A/RHMI RPCs
   (`rhmi_setData`/`rhmi_triggerEvent`) and carried into HmiMain through the HmiGen
   `CMultimediaInfoEvent` → `CRHMIEntertainmentInfo::setCurrentA4AAudioText1` (`H:0x08f451e4`) →
   `CHmiEntertainmentEvent` subtype 2 (`+0x18=2`, text `THmiString` at `+0x1c`) →
   `CICA4AController::onHmiEntertainmentEvent` (`H:0x082f58f4`) → controller text `+0x50` → label
   `0x668b`. (§17, **proven** addresses; exact description/model IDs **inferred/untested**)
2. **The TUI path is a different input.** `CICTUIController` (`H:0x082f5e20`) listens to external
   `AuxiliaryInput` FBlock **0x24** instances **0x0C/0x0D** (`CPxyAuxiliaryInput`, `CHAMP2_0C/0D`):
   `CTrackInformation` FktID **0x434** (`+0x1174`) gates, then it requests
   `CSelectCurrentAudioListInfo` FktID **0x4a4** (`+0x1848`, callback sub-object `+0x18d4`) operation
   **12**; the result callback takes item 0's `THmiString` at `+4` from
   `TSvcList<CAuxAudioMediaData>` and sets label `0x6690`. The same AuxiliaryInput proxies are used by
   the statically linked TerminalUI code (`CA4ADispatcher`/`CA4ATerminalUIDispatcher`/
   `CTerminalUIAuxiliaryInputHelperMOST`). (§18, **proven** addresses; provider outside HmiMain **inferred**)
3. **Trigger for showing those lists:** the HmiIC app has a 45-entry controller array at app`+0x758`
   (indices 41–44 are the last four); `CICAudioModeController::onHighSyncConnectionTableExt`
   (`H:0x082cb570`) reads the active audio-source ID and calls `setCurrentMode` (`H:0x082cacc4`):
   sources **64–67 → mode 42 = CICA4A (arg 1, ListIdentifier 1)**, **60–63/68/69 → mode 43 = CICA4A
   (arg 2, ListIdentifier 3)**, **70–73 → mode 44 = CICTUI**. `setCurrentMode` sets app`+0x6f4`; the
   debounce timer callback `onDebounceTimer` (`H:0x082cba98`) notifies app `onModeChanged`
   (`H:0x082c76f4`), which hides the old controller and shows the new one via vtable slot 12
   (`H:0x082f57e4`/`H:0x082f625c`). MFL MODE/Telephone/rotary events only open state/phone/restore the
   last radio or CDMM mode; they do not directly select A4A/TUI. (§19, **proven** static)
4. **What it looks like:** one visible text label becomes one KIListContent text row
   (`A=02/B=01/C=01`); KIListInfo e1 = ListIdentifier (1 or 3 for CICA4A; default/0 reset for CICTUI);
   e3 = 4 when rows exist; buttons created by the controllers have no serialiser branch and are
   ignored in the cluster list; no icon/symbol field is set by this path. (§19.4, **proven** no button
   branch; exact component text/ResDB definitions **untested**)
5. **Own text:** **no public plugin/framework interface exists** to post into either controller. The
   only no-new-MOST route reusing HmiMain's own 0xCA serialiser is a future **HmiMain-resident helper
   posting `CHmiEntertainmentEvent` subtype 2** (or calling `setCurrentA4AAudioText1`), which is a new
   binary/new G2 install and must be prototyped in the emulator first; it is **not** done here. Without
   a new flash write, only the HMI Apps page status text is available. (§20, **proven** API negative;
   design **inferred/untested**)
6. **Emulator:** only CA.00 `0x247` is live; list functions `0xC01/0xC02/0xC03` are invalid in this
   run (`HmiICProcUnit`/`CDevKombiMiscFkts` not created); MFL 15.02 `0xC30/0xC31` are invalid
   functions; 24.0C/0D are absent from the default registry/rules and only `0x120` is requested after
   manual activation; the A4A/TUI text path cannot be exercised from stock fake-mtp. (§21, **proven**
   logs)

## 17. CICA4AController route: source → CHmiEntertainmentEvent → label

### 17.1 Source side (A4A/RemoteHMI in HmiMain)

**Proven** unless marked:
- Stock `Plugins/A4AApp` (`private/dumps/hdd-20261217/EFS_RO/Hmi/data/ro/Plugins/A4AApp/A4AApp.manifest`,
  `A4AApp.xml`) is `{staticLibrary}`, `autoStart`, connector `MOST` id 124, and its XML page is an empty
  `A4A` app (no models/events/actions). The classes on this path are dynsyms in HmiMain
  (`CRemotingServiceSession`, `CHmiCommunicator`, `CA4ADataProxyDispatch`, `CRHMIEntertainmentInfo`), not
  a separately loaded A4A plugin .so.
- Generated `bmwremoting` RPC stubs on the phone/remote side: `rhmi_setData` `H:0x08dc7af4`,
  `rhmi_setProperty` `H:0x08dc7980`, `rhmi_triggerEvent` `H:0x08dc8350` (defs `H:0x08dc49d0/4970/4c70`).
- `CRemotingServiceSession` (vtable `H:0x09230120`): `rhmi_setData` `H:0x08dae354`,
  `rhmi_triggerEvent` `H:0x08db035c`; wrappers `H:0x08dbb900/0x08dbb94c` call `IHmiCommunicator` slots
  2/3 (`updateDataModel` `H:0x082af610` / `updateListModel` `H:0x082afef4`), `H:0x08dbb9a0` slot 4
  `setComponentProperty` `H:0x082b0924`, `H:0x08dbb9f0` slot 5 `handleApplicationEvent`
  `H:0x082b0a70`. `IHmiCommunicator::m_pInstance` is `H:0x09249008`, getter `H:0x08f376c0`.
- `handleApplicationEvent` sends `CHmiGenMessageEvent::TriggerEventRequest` type 9
  (ctor `H:0x08f3ea5c`, send helper `H:0x08f3e8c8`, pool `H:0x092f26f0`, event group `H:0x092f26ec`)
  to `CHmiGenMessenger::onIncomingMessage` (`H:0x08f3d830`, jump table `H:0x08f3d89c`; type 9 at
  `H:0x08f3db18` re-enters slot 5 on the HmiGen thread); the direct branch `H:0x082b0ad0` looks up an
  event by registry ID and calls its vptr+`0x18` (slot 6).
- HmiGen description tag `TAG_MULTIMEDIAINFOEVENT` `H:0x09245958` → `"multimediaInfoEvent"`
  `H:0x09166178`; class registration name `"CMultimediaInfoEvent"` at `H:0x08f174e2`; `CMultimediaInfoEvent`
  vtable `H:0x09245ea4` (factory `H:0x09245f00`, create `H:0x08f16340`; CLASSINFO/FACTORY
  `H:0x092f1cb0/0x092f1cb4`). **Inferred/untested:** the HmiGen description data file (not in the ELF)
  binds `multimediaInfoEvent` to the two `CRemoteAppDataModel` IDs (`textModel1`/`textModel2`).
- `CMultimediaInfoEvent::perform` `H:0x08f2f5ec`: fields `+0x18` modelId1, `+0x1c` modelId2, `+0x20`
  text1Set, `+0x24` text2Set; resolves `0x082ac7d8(context, modelId1)` → dynamic_cast
  `CRemoteAppDataModel` (RTTI `_ZTI19CRemoteAppDataModel` at `H:0x08f2f72a`), copies model text into a
  `THmiString`, logs `[CMultimediaInfoEvent] setCurrentA4AAudioText1(%s)` (`H:0x091699bc`), and calls
  `m_pInstance` interface slot 3 at `H:0x08f2f6cc..0x08f2f6da` (thunk `H:0x08f451d4` →
  `setCurrentA4AAudioText1` `H:0x08f451e4`); destructor `H:0x08f2f2e4` clears it with `STR_EMPTY` at
  `H:0x08f2f30c`. These are the **only** calls to text1 (direct xref to `H:0x08f451e4` = 0; both
  indirect through `m_pInstance`). Text2 uses interface slot 4 (thunk `H:0x08f454d4` → `H:0x08f454e4`)
  and does **not** create a `CHmiEntertainmentEvent` (proven disassembly). `setCurrentA4AAudioAppName`
  `H:0x08f44fe4` creates subtype 1; `setCurrentA4AAudioSource` `H:0x08f4514c` and `statusbarText`
  `H:0x08f45354` do not publish `CHmiEntertainmentEvent`.
- `CRHMIEntertainmentInfo` (`vtable H:0x0924942c`, primary vptr `H:0x09249434`; interface sub-object
  vptr `H:0x092494d0`, abstract interface vtable `H:0x0924952c`; `m_pInstance` `H:0x091e4420`, GOT slot
  `H:0x0926a5a0`; ctor `H:0x08f44280`, lazy getter `H:0x08f446c4`). Primary slot 13 at
  `H:0x09249468` = `H:0x08f451e4`; interface slot 3 at `H:0x092494dc` = thunk `H:0x08f451d4`.
  `CRHMIEntertainmentInfoMarshal::onIncomingEvent` `H:0x08f46ddc` does **not** call text1 (it calls
  app/blocking-source methods).

### 17.2 Event and consumer

- `CHmiEntertainmentEvent`: CLASSINFO `H:0x092eaa28`, FACTORY `H:0x092eaa2c`, EVENTGROUP (u16)
  `H:0x092eaa34`, pool `H:0x092eaa38`; vtable `H:0x0922db64`, typeinfo `H:0x0922dbc8`; ctors
  `H:0x08d61580/0x08d6161c`; layout: `+0x18` u32 subtype, `+0x1c` `THmiString<u16>` text, `+0x20`
  extra u32 (set from `this+0x80` for subtype 1 only; 0 for subtype 2).
- `setCurrentA4AAudioText1` `H:0x08f451e4`: copies text to `this+0x3c`; allocates event from the pool
  via helper `H:0x08f4511c` → `H:0x08d61820(pool, 0)`; sets `event+0x18 = 2`; copies text to
  `event+0x1c`; logs `[RHMIEntertainmentInfo] Sending text1 event. text: %s` (`H:0x0916c570`); sends
  through current proc unit `H:0x08d5c930()` (OSThread `H:0x08d6e8f4` → dynamic_cast `CHmiProcUnit`)
  vptr+`0x24` (slot 9, `H:0x08d5c78c`); updates `this+124` flags and calls `H:0x082f8338`.
- `CICA4AController::onHmiEntertainmentEvent` `H:0x082f58f4` (registered for EVENTGROUP in slot4
  `H:0x082f565c` via `H:0x082f5b68`): dynamic_cast to `CHmiEntertainmentEvent`; requires
  `*(event+0x18)==2` (`H:0x082f5934`); reads text `event+0x1c` via `H:0x08d6b030`, logs
  `ICA4A got A4A _Text %s` (`H:0x08ffec4c`); copies to controller `+0x50` (or `CHmiStringConstants::EMPTY`);
  sets label `*(this+0x44)` text via label vtable+`0xe0` → text interface slot+12 with
  `(this+0x50, 1)`. Slot12 `H:0x082f57e4` (when shown) repeats the set-text from `+0x50` and binds the
  two buttons; forward/back `H:0x082f5a38/0x082f5ad0` send `CHmiSkipEvent` (`H:0x0825e304`, pool
  `H:0x0929247c`; `+0x18`=1/2) — next/prev, not text.

## 18. CICTUIController route: AuxiliaryInput FBlock 0x24 instances 0x0C/0x0D

- `CICTUIController` ctor `H:0x082f5e20`, vtable `H:0x0918472c`; base `CICAudioBaseController` ctor
  `H:0x082c965c(this, 0x668d, 0x668e)` (fields `+0x2c` container id, `+0x34` base-label id, `+0x30`
  container, `+0x38` base label). Slot4 `H:0x082f5f3c`:
  - label `0x895d550(this, 0x6690)` → `+0x50`; variant 0x28e1 check: nonzero = low-cluster branch
    (no buttons); zero = buttons `0x668f` (`+0x54`) and `0x6691` (`+0x58`) with forward/back actions.
  - `CPxyConnectionMaster` = `H:0x08b9d5b8(0)` (FBlock 0x03 inst 0) → `+0x4c`.
  - `CPxyAuxiliaryInput` instance **0x0C** = `H:0x08b65120(12)` (`H:0x08d0dcd4(FBlock 0x24=36, inst)`)
    → `+0x44`; instance **0x0D** = `H:0x08b65120(13)` → `+0x48`. On each proxy:
    callback `onSelectCurrentAudioListInfoResultAck` `H:0x082f62a0` at proxy `+0x18d4`;
    callback `onTrackInformationStatus` `H:0x082f6414` at proxy `+0x1174`.
- **Property map (proven):** `CPxyAuxiliaryInput` size 0x3114, ctor `H:0x08b64364`; offsets:
  - `+0x1174` = `CTrackInformation` (vtable `H:0x09208440`), **FktID 0x434** (registration
    `H:0x08b649e6`); status property.
  - `+0x1848` = `CSelectCurrentAudioListInfo` (vtable `H:0x092080cc`), **FktID 0x4a4**
    (`H:0x08b64a02`); its secondary sub-object at `+0x8c` = proxy `+0x18d4` is where the result
    callback attaches.
- `onTrackInformationStatus` `H:0x082f6414`: reads u32 at response `+0x80` from each proxy's
  `CTrackInformation` via `H:0x08b666b8` (non-zero = trigger only, not displayed); if proxy 0x0C
  non-zero and `H:0x0899e8fc(CPxyConnectionMaster, 0)` == **70** (or proxy 0x0D and == **72**) calls
  `queryTitleDetails` `H:0x082f60dc`.
- `queryTitleDetails` `H:0x082f60dc`: builds a `TSvcBitfield<4>` value (bit 2/1), logs
  `"Sending TUI query for Inst1"` / `"Sending TUI query for Inst2"` (`H:0x08ffed68/0x08ffed84`), calls
  `H:0x08d1ebcc(proxy+0x1848, 12)` to get a sequence number (stored at controller `+0x5c`), then
  `H:0x08b6818c(..., seq, 0, 0, 1, &bitfield)`. Operation code **12** = query title details.
- `onSelectCurrentAudioListInfoResultAck` `H:0x082f62a0`: filters `(arg>>8)==12`; reads item 0 of the
  `TSvcList<CAuxAudioMediaData>` result (`H:0x082cd670(list,0)`), takes its **`THmiString` at item+4**
  (item stride **0x60** bytes; empty string/list → label `EMPTY`), optionally does a substring/fill
  step (`H:0x082f6678`, `H:0x0829b0c8(...,5,1)`, `H:0x081fe600`; intent undecoded) and sets label
  `0x6690` via label vtable+`0xe0` → text interface slot+12. Twin
  `CICBluetoothController::onSelectCurrentAudioListInfoResultAck` `H:0x082cd350` has the same shape
  with op code 9 (Bluetooth), evidence that item+4 is the title text.
- **Provenance:** TerminalUIApp is the stock static-library plugin (`TerminalUIApp.terminalui`, ICE id
  140, `TerminalUIApp.xml`; classes `CTerminalUIApp`/`CA4ATerminalUIDispatcher`/
  `CTerminalUIAuxiliaryInputHelperMOST` are in HmiMain). `CA4ADispatcher::init` `H:0x08d83b98`
  (variant 0x313 gate) creates `CA4ATerminalUIDispatcher` (`H:0x08d8c884`) and
  `CTerminalUIAuxiliaryInputHelperMOST` (`H:0x08d98f2c`) on configured AuxiliaryInput instance IDs and
  binds A4A/TUI properties on the same `CPxyAuxiliaryInput` proxies. The CICTUI gate and
  CICTUI/TUI helper both read the same external A4A/TUI device data through FBlock 0x24. **Inferred:**
  the provider of the AuxiliaryInput data is outside HmiMain (`CicHighEceUsaRoot` AuxIn service
  tables; HmiMain's own REG_STUBs are only 10.01/CF.01/E7.06/D1.26/CA.00 — proven from existing logs).

## 19. Trigger, mode selection, and what reaches 0xCA

### 19.1 Controller array and show/hide

- `CHmiInstrumentClusterApp` vtable `H:0x09181e6c`: 45-controller array at app`+0x758`, index 0..44;
  current mode app`+0x6f4`, previous app`+0x80c`; embedded `CICAudioModeController` at app`+0x6bc`
  (ctor `H:0x082c9c64`, init `H:0x082c9d54`). Entries 41–44 (**proven** ctor around `H:0x082c60a4..6110`):
  - 41: generic object `H:0x082ea900` (ids `0x3fe/0x65b9/0x6610/0x6611`)
  - 42: `CICA4AController` ctor `H:0x082f5518(this, 1)`
  - 43: `CICA4AController` ctor `H:0x082f5518(this, 2)`
  - 44: `CICTUIController` ctor `H:0x082f5e20`
- `onModeChanged` `H:0x082c76f4`: if `m_cur != m_prev`, calls old controller vtable slot 12
  (vptr+0x30) with 0 and new controller slot 12 with 1 (`H:0x082f57e4` CICA4A / `H:0x082f625c`
  CICTUI), updates `m_prev`, calls `H:0x082c682c` and `H:0x082c7204(this,0)` (openCurrentState).
  **Proven**; only the selected controller's window is visible to the serialiser.

### 19.2 Source selection (proven)

- `CICAudioModeController::onHighSyncConnectionTableExt` `H:0x082cb570` (handler attached in init to
  `CPxyConnectionMaster` HighSyncConnectionTable) reads active source via `H:0x0899e818`, switches on
  source ID at table `H:0x082cb5ac` (base `H:0x082cb5a4`, 74 entries):
  - source `64..67` → helper `H:0x082cae54` → mode **42** → CICA4A arg1, ListIdentifier **1**
  - source `60..63, 68, 69` → helper `H:0x082caf8c` → mode **43** → CICA4A arg2, ListIdentifier **3**
  - source `70..73` → `setCurrentMode(controller, 44)` at `H:0x082cb682` → **CICTUI**; CICTUI further
    gates on source == 70 for instance 0x0C and == 72 for instance 0x0D.
  - Other sources map to radio/CD/other controller modes (19–41 etc.); `56..59` logs unknown source.
  Exact enum names for 60..73 are not in symbols/strings (**proven numeric IDs, names untested**).
- `setCurrentMode` `H:0x082cacc4` stores mode at controller`+0x38` = app`+0x6f4`, starts/resets the
  debounce timer (`H:0x082cc5ac/0x082cc5dc`); `onDebounceTimer` `H:0x082cba98` notifies the listener
  list app`+0x6e8` whose only listener is `CHmiInstrumentClusterApp::onModeChanged` `H:0x082c76f4`.
- MFL `CHmiICControllerEvent` ids `9/10/11/19/24` (`onICControllerEvent` `H:0x082c6a6c`, mask
  `0x01080e00`; source `CICControlElementsMFLController` `H:0x082d31d4/3280/3324/3408`) act on
  `openCurrentState`, phone (`onTelephoneButtonPressed`), or restore last radio/CDMM mode (`id 24`;
  restore handlers `H:0x082ca0c4/0x082ca1a0` send `CHmiControllerEvent` id 52). They do **not**
  directly select the A4A/TUI controllers.

### 19.3 List identifier

- `0x89ea5bc`/`0x89f1ed0` write container`+0x50` = 3 (CICA4A arg2) or 1 (CICA4A arg1); CPeerICContainer
  update `H:0x089ea4bc` copies `+0x50/+0x54/+0x58` into `CStbKombiMiscFkts` KIListInfo fields via
  `H:0x089eeaec/0x089eeca0/0x089eece4` (e1/e4/e5; e1 = ListIdentifier, e3 set to 4 for text rows in
  the window serialiser at `H:0x089eec5c`). `CPeerICWindow::updateKombiMiscFkts` starts around
  `H:0x089ed4ac` (HUD.md §11 gives the property order 0xC02, 0xC03, 0xC01).

### 19.4 Rows/visuals (proven serializer behaviour; untested on-car look for this exact path)

- The serialiser switches on visible peer child type IDs: `0x3ef/0x7e0` → `CPeerICLabel`, stores up
  to three label slots by row index (0..2); `0x3ee`/`0xfc7`/`0xbed`/`0x138f` → other slots;
  **no CPeerICButton branch exists** (button components are ignored by list serialisation).
- Each visible label becomes a text row: Pos 1-based, row fields `A=02`, `B=01`, `C=01`, Text =
  label `THmiString`, `D=0` (matches §11.3 text rows). CICA4A label `0x668b` shows the A4A text1
  string; CICTUI label `0x6690` shows TUI item0+4 title string. No icon/symbol rows are produced by
  this path; component IDs `0x6688..0x6691` text/model definitions are in HMI resources (not in
  HmiMain; **untested**). Buttons still drive forward/back `CHmiSkipEvent` via button delegates.

## 20. Options for our own text (ranked by touch)

**Verified API facts (proven static, `sub_opts.md` §1–§2):**
- Our `car/platform/shim.cpp` calls only exported `libAppFramework`/`libCoreFramework` APIs
  (`PluginApp` ctor, `addHandler`, `addHandlerWithMap`, `updateModel`, `setProperty`, `triggerEvent`,
  `post(Runnable*,ms)`, `pluginAppInfo`) and makes **no direct HmiMain address calls**.
- `bmw::PluginApp` has no handle to `CHmiProcUnit`/`THmiEventPool`/`CHmiEntertainmentEvent`,
  `CRHMIEntertainmentInfo`/`setCurrentA4AAudioText1`, `CPxyAuxiliaryInput`, HmiIC component directory,
  or any mutable HmiIC model. `triggerEvent` goes through `CLocalPluginAppConnector` (slots 26/27
  `H:0x08e5eb58/0x08e5ebb4`) → `IHmiCommunicator` slot 5 `H:0x082b0a70` for the plugin's own
  application context; `post` only schedules the plugin's own `PluginAppHandler`; `updateModel`/
  `setProperty` affect the plugin's own XML models/components (`MODEL-NAMESPACE.md` §2.1/§7);
  `IPluginAppConnector` is a plugin-app RPC seam, not an event/FBlock transport
  (`PLUGINAPP-CONNECTOR.md` §4).
- Stock static A4A/TUI code (`A4AApp`, `TerminalUIApp`) is compiled into HmiMain and reaches internals
  directly; it is not a loadable plugin interface for our app.
- `KombiInterface` service dependency in the manifest would only expose typed `CPxyKombiInterface`/
  HUD proxies (different FBlocks, new MOST traffic), not the HmiIC 0xCA list; our APP manifest in
  EFS_RO is fixed anyway under G2.

| Rank | Option | What it achieves | Needs | No new MOST? | Emulator/car status |
|---|---|---|---|---|---|
| **1** | **A1: future HmiMain-resident helper posts `CHmiEntertainmentEvent` subtype 2** (e.g. via `H:0x08f4511c` alloc + `+0x18=2` + `THmiString +0x1c`, or `setCurrentA4AAudioText1` on `m_pInstance` `H:0x091e4420`, then `H:0x08d5c930` proc unit vtable slot 9 `H:0x08d5c78c`) | CICA4A label text updates; HmiMain's `CPeerICWindow::updateKombiMiscFkts` sends 0xCA 0xC01/0xC02/0xC03 as today | new HmiMain-resident binary (fixed-address calls to this HmiMain build), text channel from app (`/cicapps` status or new contract), must run on HMI dispatcher thread; **new G2 install/review** in future (cannot replace existing `Plugins/APP/CicApps.so` under G2); controller must be selected by active source 60–69 | **Yes (no MOST from our code)** | emulator prototype required (not done); car untested; **not done now** |
| 2 | **A0: no code change** — app status/title in `/cicapps` shown on HMI Apps page | HMI page status only, **not** cluster text | none | yes | available today |
| 3 | **B: feed CICTUI via AuxiliaryInput 0x24.0C/0D** | TUI label via `onTrackInformationStatus`/select-list result | external provider/MOST responses or poking HmiMain proxy/controller internals by address; source must be 70/72; controller selected (source 70–73); new binary/G2 anyway | **No/unknown** (provider outside HmiMain; new requests) | untested; higher risk |
| 4 | **C: plugin manifest service `KombiInterface`/raw typed proxies** | not HmiIC 0xCA list; different FBlock/new MOST writes | new plugin dir/manifest + G2 | No | unproven; wrong serializer |
| 5 | **D: raw 0x82/0xCA MOST** | duplicates HmiMain serialiser | impossible from separate process (no MOST/MoCCA seat, LEDGER B28/IPC-PROTOCOL §7); inside HmiMain new shim + raw MOST | No | rejected |

**Key caveats for A1 (untested):** `H:0x08d5c930` must resolve to a valid `CHmiProcUnit` from the
plugin handler/dispatcher thread (failure trips `ASSERT_EXIT` `H:0x08d76490` = HmiMain dies);
`CHmiEntertainmentEvent` group is broadcast to other handlers; event pooling/lifetime must match
`setCurrentA4AAudioText1`; and the selected controller must be mode 42/43 (active source 64–67 or
60–63/68/69) or nothing reaches the window serialiser. If zero new flash write is a hard constraint,
only A0 is available.

## 21. Emulator observation (`hud3`, one unit, stopped)

Run: `cic run hud3 --headless --fresh` (background), waited ready; `cic ctl --unit hud3 quit`; `cic unit
list` shows `hud3 off`; guard report `FORBIDDEN total 0` (no flash/EFS/coding write). Logs kept under
`var/runs/run/20261221T201431/` and `var/units/hud3/`; guest copies in `$TMPDIR/opencode/hud/s3/`
(`mtp_*.txt`, `otf_*.txt`, `otf_txt*.txt`). **No repo/shim binary changes.**

**Proven log facts:**
- Startup OTF: `w107 [HMI] creating and registering KombiMiscFkts fblock (Rueko)`, `w108
  CDevKombiMiscFkts::restoreSettingsFromKey failed - default value used!`, `w109 ... (Rueko) done`,
  `w141 CA.00 activity state (0,1)`, `w162 Registered STUB CA.00.`, `w185 [TUI] terminal UI service
  started`. No `CHmiICProcUnit`/`CHmiInstrumentClusterApp` startup trace.
- fake-mtp: queue 111 telegrams; rules `/etc/cic-most.txt: 4 rules` (only 6F.01/D1.02); startup
  registry has 15.02, `24.0e`/`24.0b` but **no 24.0C/24.0D**; `REG_STUB FB=CA INST=00` at
  `mtp_full.txt:94`. HmiMain sends CA.00 `0x247` every ~10 s (`00 01 F0 7A`, dev=03C8); **no
  0xC01/0xC02/0xC03 anywhere** (`grep` count 0).
- Injecting CA.00 Notification.Set for 0xC02/0xC03/0xC01 → Error `0x03`; OTF
  `FBlock CA.00 Fkt 001 Notification.set SetFunction for invalid function C02/C03/C01`; Get C02/C01 →
  `invalid function CA.00.C02/C01`; Get 0x247 answers the 4-byte status. So in this emulator run only
  0x247 is registered on CA.00.
- MFL 15.02 (inst 02): 0xC30/0xC31 → `invalid function 15.02.C30/C31`; 0x513 delivered, no visible
  IC/CA reaction; 0x400 delivered and triggers phone logs (`MMPhoneCtrl::onMFL: Action = 0x60`), no
  CA list telegram. After manually adding 15.02 + 24.0C/24.0D to `02.00` CentralRegistry and setting
  config 2, proxies activate (`Registered PROXY 24.0C/24.0D`, `15.02`); HmiMain then requests
  notification on 24.0C/24.0D **only fkt 0x120**, and on 15.02 fkts `0x512,0x516,0x511,0x400,0x513`
  (no C30/C31). Injecting 24.0C/0D 0x120 status `10 01 01` produced no HmiIC/list reaction.
- Re-injecting power/ignition/EVA statuses after proxy activation changed nothing (no list
  registration, no 0xCA C01/C02/C03).
- **A4A/RHMI path cannot be exercised in this emulator as-is:** no A4A/RHMI provider, no A4A service
  logs, no fake-mtp rule/inject produces `CHmiEntertainmentEvent` subtype 2. **CICTUI path** is only
  partially reachable by manually adding 24.0C/0D; stock fake-mtp has no AuxiliaryInput property
  statuses/rules, and HmiMain did not register the TUI properties (`0x434`, `0x4a4`) in this state.

**What fake-mtp would need to show the IC list:**
1. HmiMain-side first: get `CHmiICProcUnit`/`CDevKombiMiscFkts` active so CA.00 registers
   `0xC01/0xC02/0xC03` (only 0x247 now; fake-mtp alone cannot make them valid). Why it is inactive is
   **open** (not a cosmetic fake-mtp rule).
2. CentralRegistry entries for target FBlocks: `15.02`, `24.0C`, `24.0D` (manual expansion worked);
   stock rules/queue lack them.
3. MFL 15.02: HmiMain must register `0xC30/0xC31` (currently rejected); fake-mtp needs rules/status
   feed for `0x512/0x516/0x511/0x400/0x513` notifications.
4. AuxIn 24.0C/0D: fake-mtp would need provider/property statuses for `CTrackInformation` (0x434),
   `CSelectCurrentAudioListInfo` (0x4a4) and the HighSyncConnectionTable source selection (source
   IDs 60–73) — stock only answers 0x120. **Untested** exact minimal set.
5. A4A/RHMI: fake-mtp would need an A4A/RHMI entertainment provider (RHMI setData/triggerEvent path
   or direct entertainment model events) to produce `CHmiEntertainmentEvent` subtype 2. **Untested.**
   A subscriber rule for CA.00 is not sufficient while functions are absent.

## 22. Open questions (additions to §6/§13)

| # | question | how to settle |
|---|---|---|
| Q18 | Why is `CHmiICProcUnit`/`CDevKombiMiscFkts` not created in the emulator (making 0xC01–0xC03 absent)? What starts it (role/coding/vehicle activation)? | emulator: inspect HmiMainProcess init/role/coding path; static: find construction/start condition of `CHmiICProcUnit`; then register CA.00 list functions in emulator |
| Q19 | Exactly which HmiGen description rule/model IDs bind `multimediaInfoEvent` to `CMultimediaInfoEvent` for A4A text1/text2, and which RHMI calls trigger it? | inspect HmiGen description data files (RF/ResDB/HmiGen resources) and A4A/RHMI logs; emulator/AA provider experiment |
| Q20 | Source enum names for audio source IDs 60–73 (the A4A/TUI source groups) and whether source transitions into 60–69/70–73 happen on a real car with A4A apps | read platform/provider headers/strings; on-car passive recording (owner, READ-ONLY) |
| Q21 | Meaning of `CTrackInformation` response u32 at `+0x80`; exact effect of `0x082f6678`/`0x0829b0c8(...,5,1)`/`0x081fe600` in CICTUI result handling; full layout of `CAuxAudioMediaData` (0x60 bytes) | static deeper decode; logs/provider data |
| Q22 | Do CICA4A/CICTUI windows actually show only one label row (base label `+0x38` vs derived label `+0x44`/`+0x50`) and what are fixed component definitions 0x6688–0x6691? | ResDB/component config decode or emulator with HmiIC active |
| Q23 | Does a helper on the plugin handler/dispatcher thread get a valid `CHmiProcUnit` from `H:0x08d5c930`; do broadcast handlers of `CHmiEntertainmentEvent` have side effects? | emulator prototype only (future, no shim change now) |
| Q24 | Minimal fake-mtp provider for AuxIn 24.0C/0D (which properties/statuses and source-change event) to reproduce CICTUI list rows | emulator prototype after HmiIC active |

## 23. Updated plan — own text in the cluster/HUD list (emulator prototype first; car decision owner)

Replaces/extends §14 step 4 (no car action in this task):

1. **Emulator prototype, phase 0 (HmiMain state):** find why `CHmiICProcUnit`/`CDevKombiMiscFkts` is
   not active in the emulator; get CA.00's real list functions (`0xC01/0xC02/0xC03`) registered and
   visible in fake-mtp logs. This is a prerequisite for any list test; HUD.md §14's HmiIC assumption is
   corrected in §15.1.
2. **Emulator prototype, phase 1 (exercise existing paths without touching the shim binary):**
   - A4A route: use a test-only emulator method (or a future test plugin/shim variant in a throwaway
     image) to call the exact `setCurrentA4AAudioText1`/`CHmiEntertainmentEvent` sequence, with active
     audio source set to 64–67 or 60–63/68–69 so mode 42/43 is selected. Check OTF
     `ICA4A got A4A _Text %s`, `IC mode = 42/43`, and CA.00 `0xC02/0xC03/0xC01` payloads; verify
     thread/proc-unit resolution and broadcasting side effects.
   - TUI route: extend fake-mtp with AuxIn 24.0C/0D registry/rules for 0x434/0x4a4 and source 70–73;
     verify CICTUI query/result rows. This needs new MOST/provider responses, so it is a comparison
     path, not the preferred one.
3. **Choose app→shim text channel** (future): reuse `/cicapps` status/title (truncated: status 32 /
   title 24 bytes; status also visible on the HMI Apps page) or add a dedicated shared field (requires
   future shim/supervisor/app rebuild). No new MOST traffic from our code; HmiMain's serialiser sends
   0xCA.
4. **Owner decision and review before any car work:** a new HmiMain-resident helper/plugin binary is
   a **new G2 install/review** (existing `Plugins/APP/CicApps.so` cannot be replaced under G2; fixed
   addresses tied to this HmiMain build; crash = inferred boot-loop failure mode; P4 rehearsal +
   `audit_shim.py`/`audit_helpers.py` required; G2b conditions would need review). Nothing is
   authorised or changed now.
5. **If no new flash write is allowed:** only the HMI Apps page status text (rank 2) is available;
   say so plainly to the owner.

## 24. Plan status

- Part 3 documentation: appended here (uncommitted until owner approves).
- Static follow-up for Q17: answered negative for public plugin API; A1/B/C/D ranked (§20).
- Emulator observation done (unit `hud3`, stopped; §21). The only car-facing items remain
  recommendations for the owner (READ-ONLY passive recordings of source changes/A4A events, P-A..P-E
  of §14), none run here.

## Car recording 2026-12-22: the HUD settings page (PROVEN-HW, listen-only on `:7331`; answers part of Q2 and P-D)

The owner changed each setting on the car's own page, Settings > Head-up display; every Set was answered with a Status within about 50 ms.

- **Content checkboxes** (page "Display"): HmiMain → `82:00` 0xC01 `HUDSelection`, op 0 (Set), 2 bytes; answer op C, same 2 bytes. All four on = `16 19`. Bits (order confirmed by the owner):

| Checkbox | Bit | Value with only it off |
|---|---|---|
| Driver assistance | byte 0, 0x04 | `12 19` |
| Navigation | byte 1, 0x10 | `16 09` |
| Check Control messages | byte 1, 0x08 | `16 11` |
| Turn signal | byte 1, 0x01 | `16 18` |

  The remaining set bits (byte 0: 0x12) did not change; meaning unknown.
- **Two sliders:** HmiMain → `E1:00` 0x410 `ControlHUD2`, op 0, 2 bytes; answer on 0x411 `StatusHUD2`, op C, `02 02` + the same 2 bytes. Steps of 0x0C. Seen: byte 1 A3, AF, BB; byte 0 00, 8B, 97, A3, AF (00 to 8B is one step). Byte 0 = brightness, byte 1 = height (the owner changed height first, then brightness).
- `82:00` 0xC02 `AdjustHUD` still answers error 0x41 while the HUD is in use, so it is not needed for these settings.
- **Emulator:** with the car's coding the pages appear, but HmiMain sends nothing on a press while it has no status for 0xC01 / 0x411. The stand-in has to announce both services, give a status, and answer each Set.

## Car read 2026-12-22: the navigation app's HUD areas (PROVEN-HW, read-only; answers Q1 in part, Q16 in part)

`car/tools/hudread.c`, run once from `/tmp` against `CicHighEceUsaSecond` (reads `/proc/PID/as` only; 7 s; removed afterwards). Raw output local: `private/captures/car-20261222/hudread-1.txt`. No route was active and this market has no map. Field names follow the offsets published in github.com/Pedro98XX/bmw-cic-carplay-hud; the values are this car's.

- **The renderer is connected and its areas exist without a map or route.** All its error counters are 0.
- Kind **2** (two frames, separate unit area). Terminal: FBlock 0x82, instance 0x00, device address **0x0011**. Whether the address or the ids stay the same after a restart: untested.

| Area | Frame 1 | Frame 2 |
|---|---|---|
| Frame | 1 | 11 |
| Street | 2 | none |
| Distance | 3 | 12 |
| Unit | 4 | 13 |
| Arrow, two buffers | 5, 6 | 14, 15 |

- Timing setting (+3680) = 1: guidance starts in frame 2 (inferred; only 2 means "stay in frame 1").
- Arrow drawing size 126 x 126, middle value 31, 31.
- **Correction to §10.3:** the ids in its table are not this car's (there Unit = 6, icons = 4/7, TopFrame2 = 0x0C). Read the ids at run time, never hard-code them.
- **Not shown by this:** that the HUD draws anything when commanded. Nothing was sent.

## Car test 2026-12-22, 16:27-16:37: BMW guidance on the HUD, and a test text from a separate program (restarted the CIC)

Owner present; a restart was accepted beforehand. Raw files local in `private/captures/car-20261222/` (`hudread-route1/2.txt`, `hello-7331.log`, `after-restart.txt`, `crash/`).

- **The HUD draws navigation on this car (PROVEN-HW, owner's observation):** with a BMW route set, an arrow appeared. The HUD is split into a cluster part (speed) and a part for the CIC's content.
- **During guidance (PROVEN-HW):** area ids unchanged, no renderer errors; renderer words +2804, +2852 and +2856 go 0 -> 1 and back to 0 after the route ends (usable as "BMW is guiding"). `:7331` shows none of the drawing traffic.
- **Separate sender, `car/tools/hudhello.c` (PROVEN-HW: the CIC restarted):** one client on `mtp00-in`, op 6, subtype 1, device 0x0011: text to area 2, show 2, show 1. HmiMain's trace then shows a gap of about 4 s, a last burst, and the end; the unit was back in about a minute with all main processes running. It never got to disconnect on purpose.
- **What the reset log shows (PROVEN-HW):** HmiMain's `tHMI_Poll` thread and `hudhello` were both SEND-blocked on pid 29 (`CicHighEceUsaSecond`): the gateway had stopped serving its channel. No 82:00 reply to our commands is in the trace.
- **The "HUD reply kills HmiMain" theory is not supported:** in the emulator HmiMain survived ops D, C, 9 and F on 0x210 and 0x204, with device 0x0011 and 0x0100, and none was seen before this restart. Which step stalled the gateway (the `name_open` connect or a telegram) is **unknown**; `/tmp/hudhello.log` was lost in the restart.
- `HmiMain.core` of 16:36 is not proof of an HmiMain crash: a core of the same size exists from the reset of 2026-12-17.
- **Conclusion:** do not send from a second client on `mtp00-in`. The route left is HmiMain's own connection (the platform shim, gate G2).

## Car test 2026-12-22, 16:52-16:54: second sender, no restart (corrects the conclusion of the 16:27-16:37 entry)

`car/tools/hudhello.c` version 2, owner present, engine off, no route. Files local: `hello2-log.txt`, `hello2-7331.log`, `hudread-4/5.txt`.

- **The gateway accepts drawing commands from a separate process without a restart (PROVEN-HW, one run):** text "HELLO" to area 2, show 2, show 1, 60 s later empty text and hide 1. Each was answered with its full length (rc 0). Navigation app, HmiMain and Root kept their process numbers, `:7331` traffic never paused, renderer error counters stayed 0.
- **What changed from version 1:** no `name_open` (so no `_IO_CONNECT` message reaches the gateway; the channel number comes from HmiMain's own connection via `ConnectServerInfo`), 5 s instead of 0.15 s between commands, a 3 s limit per send. The connect message is the likely cause of the first restart (**inferred**; the pacing changed too).
- **After a restart** the device address (0x0011) and the ids of areas 1 and 2 were the same as before.
- **No reply to our commands reached HmiMain's trace.**
- The sender must not exit while the unit runs: the gateway closes its channel on a client's disconnect (static; untested on the car). It is idle until the unit sleeps.
- **What the HUD showed (PROVEN-HW, owner):** "HELLO" was visible, at the very top of the CIC part: the street area.
- **Correction:** the earlier "do not send from a second client on `mtp00-in`" holds for clients that connect with `name_open`, not for this method.

## Reusable sender `car/tools/hudsend.c` + `car/tools/hudscene.py` (2026-12-22)

- Replaces `hudhello.c`. Stays connected and plays uploaded scripts; sends only 0x204/0x20E/0x210/0x21B/0x21D/0x220 to areas 1-6; empties and hides everything after a script. Emulator: 76 commands byte-exact, 9 malformed scripts sent nothing, a script left from before the start is not played.
- **A client that leaves the channel resets the unit.** The emulator reset (`reason=2 (MtpHmi)`) when a connected sender was apparently killed (time and reason fit the model; the pulse line itself was not kept). The model comes from the car's code (watchdog-model.md): client disconnect -> `clientDisconnected` -> `requestReset(2)`, with a core of HmiMain. That also accounts for the `HmiMain.core` files of the car's resets. **Never kill or restart a running sender on the car.** An app that used this route would reset the CIC if it crashed, so one small supervised process has to own the connection.

## Car test 2026-12-22, 17:07-17:09: eight icons with `hudsend` (PROVEN-HW)

Owner present, no route. Files local: `icons-log.txt`, `icons-7331.log`, `hudread-6/7.txt`. All 82 commands (76 of the script as it was then, 6 of the clean-up; `hudscene.py` now skips unchanged texts and makes 68) were accepted at 0.12 s pacing, 17:07:38 to 17:08:55. No restart: the process numbers stayed the same, the trace had no gap, renderer errors 0. `hudsend` stays connected and idle until the unit sleeps; further scripts need only an upload to `/tmp/hudcmd`.

**Owner's observation: "worked perfectly".** Our own icons, at chosen positions, and texts are drawn on this HUD from a separate process. Not recorded in detail: exact place and size of the canvas on the glass, colour, legibility while driving.

## Car test 2026-12-22, 17:14: animated gauge ("TURBO BOOST", made-up value) with `hudsend`

`hudscene.py boost`, 200 commands, 19 pictures, each drawn into the hidden arrow area and then switched in (HUD.md §10.4). Log local: `boost-log.txt`. A picture took 0.9 to 1.7 s at 0.12 s per command, growing with the number of polygons: the pace is ours, the HUD's own limit is not known. Not run in the emulator first (its ssh was too slow); the script was checked on the Mac against the sender's rules. Appearance: pending the owner's observation.

## Addendum to the 16:27-16:37 test: the owner's observation (2026-12-22)

The owner, sitting in the car, saw and heard no restart at 16:36-16:38: the music did not stop, as it does in the restarts the owner knows (e.g. after `slay`), which take over a minute. The owner was watching the HUD, not the iDrive screen. The recordings say the opposite: `:7331` running time 1:13:36 before and 0:03:34 four minutes later (0:15 and 0:30 in the later HUD tests, same unit), system log starting again from the drivers, all services started, `/tmp` empty, new process numbers, `PidinRESET.log` and `HmiMain.core` written at 16:36 with `hudhello` in the process list. **Not reconciled.** Earlier remarks here about the phone's music are inferences from the player position, not evidence for either side.

## Restart test 3, 2026-12-22 18:22 (settles the 16:36 question)

`hudtest new-exit` (attach with `ConnectAttach`, send nothing, detach after 20 s): connected at running time 449.3 s, detached at 469.4 s; `:7331` went silent about 1 s later, a short burst followed, then the unit was gone; the owner saw the reboot. After it: `sshd` off, `/tmp` empty, HmiMain and Second with new process numbers, `HmiMain.core` and `PidinRESET.log` dated 18:23. In that report `tHMI_Poll` is SEND-blocked on pid 29, as at 16:36. Files: `private/captures/car-20261222/restart/`.

- **A client leaving `mtp00-in` restarts the CIC (PROVEN-HW, one run; also the code and the emulator model).** Nothing has to be sent.
- **16:36 was a restart (PROVEN-HW):** same traces, and `sshd`, started by hand before it, was off afterwards. This replaces "Not reconciled" in the addendum above. The owner accepts it.
- Sleep with two senders connected, then a new start at about 18:15: normal (owner, one time).
- `hudwatch.py` missed this restart (it hung on the dead connection); fixed afterwards.

## Full-colour pictures (2026-12-24, static analysis of Second, plus the dumps of 2026-12-22; nothing sent)

Asked by the owner: the colour numbers of 0x21B hold no blue, but other menus of the display do.

- **This car's terminal is the full-colour one, and the junction-view path is on.** `onKombi_DisplaySelectionUpdate` stores the display kind at renderer+2976; any value but 3 leads to
  `FCHUD de-selected` (`S:0x089cc7e0-0x089cc88e`). In all eight complete `hudread` dumps it is **3**, and "junction views coded" (+2964) is **1**. Proven.
- **Pixel format: 32-bit RGBA.** The help text of BMW's own test function says so: `1:raw transmission, 2:transmit as 32bit RLE compressed RGBA` (`S:0x09ad9ef8`). The test function
  (`requestShowJVTest`) sends a raw bitmap file from disk. Proven that the sender does this; that the display shows it is untested.
- **Compression** (`S:0x089dde3c`): a run is `0x80 | count` and one point, literals are `count` (up to 127) and that many points. A point is written as input byte 3, 0, 1, 2 (alpha first, if the
  input is RGBA); one flag inverts byte 3. Proven for the byte order; which of the bytes is red and which blue is untested.
- **Sending** (`S:0x089cf164`): 0xC05 with 0, 0, kind (1 when the mode is 1, else 2), two bytes for segment number and count, 1, data; 60000 bytes per segment. Which of the two bytes is which: read once more
  before use.
- **Areas:** the third frame and two picture areas have ids on this car: renderer+3056 on holds 17, 18, 20, 21, 19. Which is which is inferred from section 10.3 (17 = frame 3, 20 and 21 = the pictures).
- **Open:** the size of the picture (0xC03 asks the display; renderer+3226/+3228 are 0, so BMW never asked on this car), how fast a picture gets through, and whether the display takes it outside a junction view.

### Car test 2026-12-24, about 02:40-02:50: pictures are accepted by the gateway but not drawn (owner present)

Senders `var/pic/hudpic.c` and `hudpic2.c` (local, `hudsend` with 0xC05), each a further connection beside `hudlink` and `hudsend`; no restart of the CIC.

| Sent | Seen by the owner |
|---|---|
| packed bands, 32000 points, to area 20 in frame 17 | nothing |
| the same to area 5 in frame 1, with a title | the title only |
| area 5 emptied, 0xC04, then exactly 126 x 126 points, with a title | text only |
| frame 17: text in area 18, a red polygon in area 20, then the picture there | no shape, no picture |

- The gateway took every command. That says nothing about the display: its answers (result or error) were not found; the function objects and error counters in Second did not change.
- The red polygon in frame 17 did not show either, so that frame or its picture area may not be on display at all.
- **Corrections to the section above:** kind 1 is packed, 2 raw (`S:0x089cf1ba`, `S:0x089cefec`); the first of the two segment bytes is the current one, the second the count (`S:0x089cf2d8`); the size is asked with
  0xC04, not 0xC03 (accessor +15588 is the object with id 0xC04); the pictures are areas 20 (renderer+3064) and 21 (+3068). The packer pads to 8 bytes and does not swap bytes.
- **Open:** the display's answer to 0xC04 and 0xC05. Without it more tries are guesses.

### Car recording 2026-12-24, about 02:52: the phone list opened from the wheel (receive only, `:7331`; owner's photo)

- **The CIC sends no drawing and no colour (PROVEN-HW for this trace).** Wheel phone button `15:02 0x400` 01, 00; 5 ms after the release HmiMain sends CA:00 0xC02 (20 rows, all with the same codes `02 00 01`),
  0xC03 (20 rows, cursor 1) and 0xC01 (kind `08 01`, n = 3, no title, end `03 01 02`). Three openings, the same each time. 8 s after opening HmiMain sends the empty list by itself and the menu closes.
- **On the HUD:** blue-green scrollbar with a white handle, blue-green phone icon, signal bars (3 of 5 lit), the selected row between two orange lines that fade out, texts white. So whoever draws
  the list has these colours of its own (inferred: the cluster). None of them is in the 16 numbers of 0x21B.
- **Inferred:** the handle follows cursor and row count of 0xC03; the 3 lit bars are n = 3 of 0xC01.
- **Untested:** whether a second program can send these three messages through the gateway, as `hudlink` does for block 0x82. The earlier note that this list needs code inside HmiMain is therefore open again.
- Recording local in `private/captures/car-20261224/` (holds contact names).
- **The wheel while the list is open (PROVEN-HW, same recording; answers Q11 for 0xC30):** `15:02 0xC30`, one byte: `7E` one row down, `7D` two, `80` one row up, `81` two, `82` three. About 2 ms later
  HmiMain sends only a new 0xC03 with the new cursor. With no list open the first step opens a 3-row list (kind `03 00`). The menu closed 8 s after the last step.
- So the cursor is kept by HmiMain; nothing from the display was seen in between. The press (0xC31) is not in the recording yet.
- **For an app:** the wheel's messages can be read by another program (`:7331`, ch4), but HmiMain acts on them too. Keeping them from HmiMain while an app wants them would need a change like the
  voice button's in the shim (`car/platform/shim.cpp`): a new G2 install and the owner's decision.
- **Pressing the wheel on the 3-row music list (PROVEN-HW, same recording, 5 presses; answers Q11 for 0xC31):** `15:02 0xC31` 01 = pressed, 00 = released (each with a `0xC30 7F` = no step). About 2 ms after the
  **release** HmiMain sends to the player `24:0E 0x439` value 1: op 3 (increment) with the cursor on row 1, op 4 (decrement) with it on row 3. The player reports the new track, HmiMain asks for its texts
  (0x4A4) and sends the list again (CA:00 0xC02, 0xC03, 0xC01). Decrement 4 s into a track only restarted it; a second one went to the previous track.
- **The list has a colour of its own.** HmiMain's strings name the fields of 0xC01 `ListIdentifier`, `ListFormat`, `ListColor` (values `LC1_Default` … `LC1_Signalinvalid`) and of 0xC02 `ListContentType`,
  `TextFormat1`, `ListTextFormat2`, `ListSymbol` (proven: `H:0x090af980-0x090afc84`). Owner's photos: phone list blue-green, music list yellow with a disc icon. In the recordings the last byte of 0xC01 is 02 for
  the phone list and calls (kinds 08, 09) and 03 for music, radio and AUX (03, 01, 06): so that byte is probably `ListColor`, 2 blue-green, 3 yellow, and the kind picks the icon (inferred).
- **The previous/next symbols** are codes, not text: rows 1 and 3 of the music list are empty, type 03, with the last byte 01 and 02 (`ListSymbol`, inferred). In the photo the last row shows "previous" (code 02).
- Never seen or tried: other colours, other kinds.

### Car test 2026-12-24, about 03:03: our own list in BMW's menu (owner present) -- works

- A program beside HmiMain (`var/list/hudlist.c`, local; attached like `hudlink`) sent the three messages of block CA itself: header `len 02 00 | address | CA 00 | function | 0C 01`, payloads as in 11.3. The builder
  reproduces all 105 list messages of the recording byte for byte.
- List A (TEST 1-3, kind 08, colour 02) went to the display's address 0x0011, list B (GROUP 1-3, kind 03, colour 03) to the group address 0x03C8 that HmiMain uses for 0x247. **The owner saw one list (PROVEN-HW).**
  Then eight lists in A's form (colours 0 to 7) went to 0x0011: **nothing was drawn.** So the visible one was not A but B, sent to the group address (confirmed below).
  Six empty CA:00 messages per run came back to HmiMain, one per message of one of the lists; which one is not known.
- **Group address, third run: drawn (PROVEN-HW, owner).** GROUP again, then eight lists that differed only in the last byte of 0xC01 (0 to 7): all in the same colour. **So that byte does not choose the
  colour**, against the inference above. Left: the kind (phone 08 blue-green, music 03 yellow) or the bytes that differ with it.
- No restart; HmiMain's own menu still opened from the wheel afterwards (trace, 1:25:33). **Correction:** the list does not need code inside HmiMain.
- **The kind (second byte of 0xC01) chooses icon and colour together (PROVEN-HW, owner).** Lists to the group address, kinds 1 to 11, all else as in the music list: the phone kinds are blue-green, 10 has a voice
  icon and is grey, the others have different icons in the same colour as the music list (yellow). KIND 8 with the music list's other bytes was blue-green too, so those bytes do not matter for the colour.
  The owner did not say number by number which kinds count as phone (8 and 9 by BMW's own use), nor which icon each has. Kinds above 11: not tried.

### Car test 2026-12-24, about 03:17: outline colour, shape types, 0x21C (owner's photos, display white; PROVEN-HW unless said)

Sender `var/draw/huddraw.c` (local). Pages of squares, corners at 8/38/68/98 and 20 wide.

| Page | Seen |
|---|---|
| type 3, fill 9 (invisible), outline width 6, outline colours 0-15 | nothing: **type 3 is the fill only** |
| type 1, the same | **open lines through the points, not closed**, in the outline colour and 6 thick. Colours as the fill table (0, 1, 4, 7, 12-15 white; 2, 5, 6, 11 orange; 3, 8 red; 9, 10 not visible), but 13 is white |
| type 2, fill colours 0-15, outline 4, width 1 | the same thin white lines sixteen times: type 2 is a line too, the fill colour does not count |
| 0x21C values 0-7, white squares | all the same; meaning unknown |
| big blocks 13, 4, 2 | 13 is a pale grey-green, not the blue-green of the phone list |

- **0x218 is the outline colour**, sent as op 0 (Set): `u8 colour`. **0x219 is the line width.** Both accepted and visible in the type 1 page.
- **No blue-green, blue or bright green** in fill or outline. The phone list's colour is not reachable with shapes, as far as tried.
- **The canvas ends before 118** in both directions: lines at x or y = 118 are not visible (width 6), and blocks to 118 and 120 are cut at about 115 (estimated from the photos).
- **Idea:** BMW sends up to 100 points in one polygon command. A thick line would draw a whole arc with one command instead of one per shape (inferred, not tried).

### Car test 2026-12-24, about 03:24: simulated rpm with thick lines, three speeds (owner present)

`var/rpm/rpm.py` and `hudrpm.c` (local): the rev band as lines of width 9 (type 1), the gear as one line, rising rpm painted onto the picture on show, all points between 4 and 111. The same run at 120, 60 and 24 ms
between commands: **823 lines, every command accepted, no restart (PROVEN-HW)**; the pages took the calculated time. Calculated time for one step: 0.64, 0.23 and 0.09 s on average, 1.44, 0.72 and 0.34 s at a gear change.
How it looked: the owner's report is open.
**Owner's report on that run: very smooth, very responsive and fast; the drawing itself poor (the thick lines).** Then the Car app's own band (`car/apps/car/revband.c`, now within 113 points and in 48 steps) was sent at
24 ms between commands, twice: as the app draws it, and with falling rpm wiped off with colour 9 instead of a new picture.
**Owner's report (photos, video, PROVEN-HW):** the app's band at 24 ms "went great"; nothing cut off; band and number together. Seen in the photos: white specks at the bend after the change to orange (rounding of the
slanted part), a notch at the end of the band when wiping with colour 9 ("some trouble keeping up"), the gear touching a mark. **So:** no wiping; slope at 45 degrees (a test now checks that a longer band covers a
shorter one completely); gear clear of the marks; the hud app starts at 24 ms. Shapes painted onto the picture on show: no flicker reported.
