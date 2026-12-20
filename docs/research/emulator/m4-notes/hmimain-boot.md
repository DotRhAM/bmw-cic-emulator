# M4: booting the car's HmiMain under QEMU - failure/cause/fix log (2026-12-18)

Labels: proven = seen in a run this session (logs in `emu/run/m4-*`); inferred; untested. Car-derived data stays in `firmware/local/f13-us/carfs/hmi/` (local).
No car access was used. Status at this checkpoint: HmiMain runs, stays up, registers with layermanager and MTP, but is idle (blank screen).

## Files
- `emu/ifs/mk-m4-spec.py` -> `m4.json` -> `out/m4.ifs` (46.7 MB, mkifs.py packed the 19.6 MB HmiMain + 22 MB ro data fine: proven).
- `emu/m4/etc/m4.sh` (guest script), `emu/run/m4-run.py` (runner: `--otf --eep --mtpargs=-A --post ... --shots`), `emulator/runner/otftxt.py` (decode OTF log).
- Fakes: `emulator/guest/fakes/otf/fake-otf.c` (/dev/BMWOTFagent), `emulator/guest/fakes/eeprom/fake-eeprom.c` (/dev/eeprom), `emulator/guest/fakes/mtp` (+ new `-A` option).
- Debug tools (in guest): `emu/m4/{thrstat,memdump,walklist}.c`, host `emu/m4/symbolize.py`. Coding generator `emu/m4/mkcoding.py` (synthetic, NOT car data).
- QEMU patch 0019 (README entry added).

## Chronological log
1. QEMU abort `cpu_pointer_wrap_notreached` as soon as HmiMain ran (proven). Cause: SH4 `.pointer_wrap` aborts on a page-crossing MO_UNALN access (`movua.l`). Fix: patch 0019 -> `cpu_pointer_wrap_uint32`. (Same abort was seen earlier with layermanager -v 3.)
2. HmiMain then boots: banner, `gf_dev_select_zone`, `MTP:Channel connect succeeded`, layermanager `cid 256 registered`, heartbeats answered; 54+ s stable (proven). Screen black, rw dir empty, HmiMain data only 4.5 MB (car 41 MB), no OTF/socket fds.
3. Blind spot: stack scan (`thrstat`) showed main thread in `genericMain` run loop, all workers idle (proven). Needed visibility.
4. Fake OTF agent: `/dev/BMWOTFagent` accepting open + devctl 0x80040300 and logging every write. Result (proven): HmiMain emits its full trace (text of OTF_trace) with no scope configuration - this is the main debugging channel now (`--otf`). Read blocks forever; no commands sent.
5. OTF showed: `OPT_*` dump, `Missing file: <rw>/ResDB.vehicle-unbekannt-76617`, `*** unknown product line ***`, `*** unsupported CIC product line ***`, `hasCodingFilesChanged ... 0xffffffff`.
6. `/dev/shmem` has no directories (`mkdir: Function not implemented`) -> need a real fs for `-rw`. Fix: SDK `devf-ram -s0,12m` + `flashctl -p /dev/fs0p0 -e -f -n /hbp -m` gives a writable RAM flash fs at /hbp (proven; 32 MB took ~25 s to format, 12 MB ok). `RHMI-Cache` assertion ("Could not create RHMI Cache folder") fixed by pre-creating `/hbp/rw/RHMI-Cache`.
7. Coding: `fake-eeprom` (resmgr on /dev/eeprom, logs opens) showed HmiMain reads `Coding/Cod_Master/{HMI,ExBox,Audio_System,Telefon_Telematik_Online,System_Adjustment,APIX_CID}` (exact sizes 120,120,120,80,100,100; `APIX_CID` does not exist on the car, car has `APIX`; ENOENT is tolerated), never `CAF_ID`. It also hammers open of the bare prefix `/dev/eeprom` ~100 times (ENOENT, `ioflag 0x8880`; purpose untested). Reads are whole-file, once.
8. `memdump` of the live HmiMain (variant server object via `IHmiVariantServer::pVariantServer` @0x0922ec44; hash map of VarMapEntry, hash = rotr(key,4) % 3974, node {next,?,key@+8,entry@+12}): runtime entry layout `{blockname*, featname*, off<<16|.., .., mask@+16, value@+17, id@+20, vaname*, data*@+28, len u16@+32}`; offset u16@+10. Product line ids 0x781-0x787 (value (n<<8)|7) and BAUREIHE ids (F13 = id 0x755, value 0xDF, mask 0xFF) live in block **System_Adjustment** at offsets 9 and 7 (proven by memdump). `mkcoding.py` sets those two fields (invented values for everything else = 0). Effect (proven): `unknown product line` and `Missing file ...unbekannt` gone; checkVehicleDB passes silently; the proc unit "IC" (id 4) disappears.
   Note: the 0xFFFFFFFF in `hasCodingFilesChanged` is the stored checksum (registry missing), not evidence of unread files.

## Current state / blockers
- HmiMain idle: `AppProcUnit blocked for ~10 s on queue` forever, `*** HmiServices error: SVC_DeviceIsInactive` each 10 s (device = a MOST FBlock proxy with no data), screen black, `/hbp/rw` still empty (the ResDB.vehicle copy is only made in `finalizeInitialization`, which never runs). `MT_HEARTBEAT` flows both ways.
- `[DMMI] Error while reading: regKey=4` + `CDevManMachineInterface.cpp:2261 (1U < uNumLanguages) assertion` (language registry/ coding missing; HMI default language used, non-fatal so far); `[DMMI] ...SVC_FatalError Fkt ACDC` (seen only before the coding fix).
- Other non-fatal: `COSSocket.cpp:176 INVALID_SOCKET` (no TCP stack: A4A/remote servers), `No Plugins directory available` (I dropped Plugins from the ro data), `CDevKombiMiscFkts::restoreSettingsFromKey failed`.
- `[SvcMN] Failed to create proxy (fblock.inst)` after coding fix: 02.00 00.00 05.00 C9.00 D1.02 10.01 15.0B 52.00 03.00 E0.00 71.00 6F.01 D9.01. Before the fix (product line unknown, proc unit IC active) the list was: 00.00 02.00 03.00 05.00 10.01 15.02 15.0B 20.00 24.0C 24.0D 24.0E 24.20 24.40 32.00 40.01 42.01 43.02 44.00 44.01 50.00 52.00 54.00 6F.01 71.00 C9.00 CF.01 D1.02 D3.01 D9.01 DE.00 DF.01 E0.00 ED.01.
  These come from `CSvcMultiNode::getServiceProxy` (0x08d22880) -> `CSvcFactory` (0x08d191a4 lookup + 0x08d19348 create). The global factory list (head @0x0922b474, node {creatorobj*, 0, (inst<<8)|fb, next}) has 164 nodes and DOES contain e.g. 02.00, 05.00, 03.00, C9.00; so the lookup finds a node but creation (creator vtable slot 2, `dynamic_cast` to CPxyBase) or the unclaimed-flag test (node+4 must be 0) fails. Not yet explained. I was dumping creator object 0x092e9d38 (vptr 0x0922adbc, slot2 = 0x08d0ecf0) when this checkpoint was requested.
- Hypothesis (inferred): the HMI init waits for initial MOST status (power mode / ignition key) via proxies; the proxies cannot be created, so the "initialization timer" never starts. Needs the creator code at 0x08d0ecf0 read, or the MOST side to announce FBlocks differently. Registry announcements from fake-mtp (`-A`: all FBlocks, key=(fb<<8|inst) or index) made no visible difference (proven twice).

## Next steps
1. Disassemble 0x08d0ecf0 (creator::create) to see why it returns null for 02.00; check flag at node+4 and CSvcFactory::m_CreatedProxies.
2. If creation depends on MOST registry state (key table), emit a REGISTRY_CHANGED with real FBlock/inst/key semantics after the sub9 telegram.
3. Display: layermanager only registered cid 256; nothing drawn yet. Single-layer driver + host-surface blit gap (m3 notes) still open.

## Update after parent data-source hints (same day)
- Insight (inferred from disassembly of 0x08d22880): the trace `[SvcMN] Failed to create proxy` sits on a code path that is also reached after a SUCCESSFUL create (fall-through after the `jsr`), so these lines are probably NOT failures. Evidence for working proxies: after replay, FBlock 05.00 telegrams are dispatched to proc unit 2 ("invalid function 05.00.621/C01/C02/C09" = proxy exists, function unknown to it).
- fake-mtp `-A` registry (all FBlocks): no effect (proven x2). Replaced by `firmware/tools/mkmtpqueue.py` -> `firmware/local/f13-us/carfs/hmi/mtp-queue.txt`: registry of 33 FBlock/inst pairs (the 13 logged ones + every sender in `private/captures/cic7331-*.log`, keys = running index; key semantics unknown) followed by 105 status telegrams (first per src:fkt:op from the car capture, devid 0x0100 assumed). Run: `m4-run.py --otf --eep --mtpargs='-q /etc/mtp-queue.txt'`. Result (proven, run tag 19): HmiMain parses them; four functions of 05.00 (0x621, C01, C02, C09) are rejected as unknown; the rest are silent. Still `SVC_DeviceIsInactive` every ~10 s and `AppProcUnit blocked on queue`; no init timer, screen black, /hbp/rw empty.
- Capture caveat: telegrams are pushed at once, not with capture timing; no boot handshake, and notification replies (answers to HmiMain's own requests) are not modelled. HmiMain sent no MOST requests besides CA.00 0x247 status.
- Not done: coding derived from real data (the EEPROM mirror fs0p1 holds EQ presets, not coding; reg_hu.efs.ffs not parsed). Coding stays synthetic (only BAUREIHE=F13 and PRODUKTLINIE=l6_w set, from HmiMain's own tables).
- Guardrails after QEMU patch 0019 and fake-mtp change: m1-loop 2 PASS, m4mtp-run -n 1 PASS, m3b-run 1 PASS, m3-run 1 PASS.
- Next: find which FBlock/inst raises SVC_DeviceIsInactive (disassemble the error site, or dump the SvcMN device table via memdump/walklist), and what event starts the "initialization timer" (strings `onPowerModeChanged: Started initialization timer`, `onStatusIgnitionKey`): inject the PowerMode / IgnitionKey status telegrams (FBlock/Fkt ids from CPxySystemFunctionPowerMode and CPxyVehicle::CIgnitionKey factories).

## RESULT: HmiMain draws (2026-12-18, proven, `emu/run/m4-screen.png`, run tag 29)
Screendump shows the real BMW main menu ("Hauptmenue", Radio / Fahrzeuginfo / Einstellungen, iDrive controller graphic). Rendering is visibly wrong (yellow outlines, black left third, dark boxes = missing blits / single layer; that is the display driver work, other agent, not touched). sloginfo: `lmgrShowDisplayables ... enable cid 256` ~10 s after launch.

### What unblocked it (three MOST statuses, all type-2 telegrams, OpType 0xC, devid 0x0100)
Found by scanning the live heap for property-object vtables (`memscan`) and reading the FktID at object+0x1c:
| property | FBlock.Inst | FktID | payload (proven by HmiMain's reaction) |
|---|---|---|---|
| CPxyVehicle::CIgnitionKey | 05.00 | 0x224 | needs >= 9..16 bytes (2 bytes: `SvcMsgTooShort` "read failed at byte 2"); 16 bytes accepted; byte0=2 is a guess (value meaning untested) |
| CPxySystemFunctionPowerMode::CPowerState | D1.02 | 0x430 | byte0 = eStatusPowerMode (0 -> "USER OFF" and nothing starts; 3 accepted -> restore apps, runs); other bytes 0 |
| CPxyEarlyVideoControl::CEarlyVideoApplicationStatus | D9.01 | 0x200 | 4 bytes, byte0: 0 = EVA running (HMI updates held), **2 = EVAS_Stopped (resume)**, 1/3 = no visible effect. Other fkts: 0x201 LastFunction, 0x202 CameraStatus |
Without the EVA "stopped" status the HMI holds painting forever (`eva_EARLY_VIDEO_ENABLED` flag is coding-driven; "[LUM] blocked by EVA"). `SVC_DeviceIsInactive` still appears every 10 s (some other device); harmless so far.
Earlier hypotheses corrected: "Failed to create proxy" lines are benign (see above); registry content (-A) and the 33-pair registry did not matter for this; the stall was purely missing ignition/power/EVA status.
Capture check: private/captures/cic7331-*.log contain none of 05.00/0x224, D1.02/0x430, D9.01/0x200 (they only carry 0x220/0x221/0x621/0xC01.. for 05.00), so those payloads are probed, not real car values.

### Reproduce
`python3 firmware/tools/mkmtpqueue.py firmware/local/f13-us/carfs/hmi/mtp-queue.txt` (replay of capture + the 3 extras above) ; `cd emu/ifs && python3 -I mk-m4-spec.py > m4.json && python3 -I mkifs.py m4.json out/m4.ifs` ; `python3 emu/run/m4-run.py --secs 70 --shots 30,60 --otf --eep --mtpargs='-q /etc/mtp-queue.txt'`. Helper `emu/m4/try.sh TAG fb inst fkt hex ...` re-probes extras. Upstream MTP log (HmiMain -> fake): registrations REG_PROXY 02.00; REG_STUB 10.01, CF.01, E7.06, D1.26, CA.00; `00 04 01 09`; then only CA.00 fkt 0x247 status (payload from the capture) every 10 s. HmiMain sends no notification requests or other MOST telegrams in 70 s.

### Display observations for the driver agent (not acted on)
HmiMain uses one displayable (cid 256) on our single layer. Visible glitches suggest unsupported blits from host surfaces (m3b gap) and/or missing layers (car uses video layer idx 6 / main idx 2). Heap of HmiMain ~ plenty of RAM free; no GF errors were logged to the console. Driver trace of HmiMain's GF calls: `/dev/shmem/qsm501.log` (dump with `--post`).

## Correction 2026-12-18 — BAUREIHE byte
BAUREIHE=F13 is byte `0x0d` (record word3 `0x0dff` = value 0x0d, mask 0xff), not `0xdf`. A/B test proven
in `coding-experiments.md`: 0x0d opens `ResDB.vehicle-f13`; 0xdf opens no vehicle DB (`ResDB fatal`)
while the menu looks unchanged. Menu-gate statements here that predate the ctz fix and this correction
are superseded by `coding-experiments.md` (Kontakte = ADRESSBOOK; ConnectedDrive = CONNECTED_DRIVE +
ONLINE_BROWSER_LIVE; CD/Multimedia always present as the selected top row).
