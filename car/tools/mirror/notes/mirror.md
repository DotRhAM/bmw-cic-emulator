# Shadow mode: the emulator mirrors what the real CIC reads (2026-12-19)

The emulator gets the real car's data, either live from the car or recorded. The emulated HmiMain then reacts to what the real
CIC reads. **Nothing goes toward the car.** The live session needs the user present: `car/tools/mirror/notes/live-runbook.md`, which also
holds the review of the car-side binary.

Labels: **proven** = run or file named here; **inferred**; **untested**. Nothing in this work touched the car.

## 1. Architecture

```
 CAR (QNX, read-only tap, RAM /tmp)                MAC                                                 EMULATOR (QEMU guest)
 /dev/ipc/ioc/ch4 ─┐                                                                                   ┌─> fake-ch4 -I (raw)  ─> /dev/ipc/ioc/ch4
 /dev/ipc/ioc/ch2 ─┼─ p_mirror ── stdout ── ssh -n -T ──> mirror.py Bridge ── cic-hostpipe ─> mirror-rx ┤
 127.0.0.1:7331  ──┘   (O_RDONLY, recv only)    (receive only)  │  │ record → *.mirror                 └─> fake-mtp -i (mst/mss/rot/hex) ─> HmiMain
                                     or :7331 from the Mac ─────┘  │ Model: latest status wins             (stores state, answers Get/Notification)
                                     or replay of recorded files ──┘ Report: which fakes real data replaced
```

| piece | file | role |
|---|---|---|
| car tap | `car/tools/mirror/p_mirror.c` → `build/p_mirror` (SH4, 12,163 B) | `open(O_RDONLY\|O_NONBLOCK)` on ch4 and ch2. Each `read()` becomes one line `PMIR R <ch> <sec.usec> <n> <hex>`. Optionally receives `:7331` on loopback (`PMIR T`). 5 s keep-alive, `-s` cap. Static audit: `car/tools/mirror/audit_p_mirror.py` |
| bridge | `emulator/cic/features/mirror_bridge.py` | sources: `CarPipe` (ssh stdout, stdin /dev/null), `TraceTcp` (`RxSocket`: no send method), `Replay` (session / :7331 log / p_ch4 dump, original timing, time windows). `Model` keeps the latest status per (FBlock, Inst, FktID) and translates controller events. `Feeder` is the host end of the pipe and only writes toward the emulator. `Recorder` writes the session file. `report()` writes the report |
| guest end | `emulator/guest/tools/mirror-rx/mirror-rx.c` (cic-hostpipe at 0x06400000, QEMU patch 0024) | line `M cmd` is appended to fake-mtp's `-i` file. Line `C hex` is appended to fake-ch4's `-I` file as `raw hex`. One `write()` per line. It never transmits |
| fake-mtp (additive) | `emulator/guest/fakes/mtp/fake-mtp.c` | inject commands `mst FB INST FKT OP HEX` (store if Status, then queue to HmiMain), `mss FB INST FKT HEX` (store only), and `mdump`. HmiMain's Get or Notification.Set of a stored function that has no `stat` rule is answered from the store. A stored value also replaces a matching `stat` rule payload. FBlock E5 is never stored. `mrq FB INST FKT REQ` / `mrp FB INST FKT OP REQ HEX [MS]`: a request of the real menu and the car's reply, both without the 2-byte sender handle; HmiMain's own op 6 request with the same payload gets that reply with its own handle |
| fake-ch4 (additive) | `emulator/guest/fakes/ch4/fake-ch4.c` | inject command `raw HEX`: one car read() becomes one delivery group, unchanged. Also `rawstat` |
| image | `cic image build` (`emulator/image/mkimg-unit.sh`) → `var/images/specs/unit-f13-us.json` → `var/images/cic.ifs` | the stock unit image, which carries `usr/bin/mirror-rx`, `usr/bin/p_mirror` and `usr/bin/p_ch4` |
| runner | `emulator/runner/cic-play.py --mirror car\|SRC,..`, `--test mirror` (`car/tools/mirror/mirrortest.py`) | adds the pipe chardev and types `CH4OPTS="-I /dev/shmem/ch4inj"; mirror-rx &` before `cic.sh`. After `nm_bootstrap` it calls `Session.live()`, and again after an emulated IOC reset |

**Timing model.** Before the emulated HMI is up, car statuses are only *stored* (`mss`). fake-mtp reads them from its inject file
before HmiMain starts, so the first notification registrations can already be answered with car values. At `live()` the latest value
of every function is forwarded once, then everything streams. For a replay, the "state before attach" is the first value of each
function in the recording. The replay clock starts at `live()`.

**What is forwarded (and why).**
- Car→HMI Status (op C) of every FBlock except E5: `mst` (store + forward), payloads of up to 2000 B (2026-12-22; before: 240 B; the
  largest seen is 1264 B, the station list 40:01 0xC02).
- Car→HMI results (op D, and op 9 errors) answer *the real HMI's* requests and are never forwarded as they are. The bridge pairs them
  with the request (op 6) by the sender handle and stores the latest reply per FBlock, instance, function and request payload. HmiMain's
  own request with the same payload is answered from there, after the time the car took (song title 24:0E 0x4A4, call list names ED:01 0xC53, ...). HmiMain's
  request waits for the car's reply when the real menu asked the same less than 3 s before and has no reply yet, so a track change does
  not get the previous title. HmiMain repeats some requests until a status changes (54:00 0xC11, answered by
  the car after 2 s): answered at once, that was 300 requests a second and a stuck HMI (proven, replay). A request without a recorded reply gets the `-R` rules or nothing, as before. Op F errors: not forwarded, counted.
- In shadow mode the emulated NetworkMaster registry (02.00 0xA01) also lists the car's devices (`CAR_FBLOCKS`): HmiMain sends no
  request and no notification registration to a device that is not in it (proven: no 24:0E request without, title requests with it).
- `prime:FILE` in the source list (`--shadow prime:FILE,car`) fills the store from an earlier session: the last status of every function
  and the last reply to every request. For what the car sends only once, e.g. the Bluetooth device name (24:0E 0x432). It is old data until
  the car sends the function again. Proven with a replay, untested live.
- E5:01 0xC10 knob position: converted to `rot ±n` from the change in position. fake-mtp keeps its own position base from the
  *emulated* HMI's C30 config, as the car's controller does (`docs/research/emulator/m5-notes/input.md`). The first detent after an unknown base counts
  from 0x7FFF if within 4 (inferred). E5:01 0xC20 press/pad/keys: forwarded as recorded (`hex`). E5:01 0xC30/0xC31 acks and E5:0F
  0xC06/0xC05 keep-alive: dropped, because fake-mtp answers the emulated HMI's own requests.
- HMI→X lines (what the real HMI sent): recorded and counted only (`real_hmi_requests` in the report).
- ch4: every read is forwarded raw to fake-ch4. `--mirror-knob ch4` also derives controller events from ch4 when `:7331` is
  unavailable (same E5:01 bytes, `FINDINGS.md` §0.5).
- ch2: recorded and decoded only (§5).

## 2. Read-only toward the car (proofs)

| claim | proof | label |
|---|---|---|
| the car binary only reads | `audit_p_mirror.py`: imports ⊂ allow-list (no write/devctl/ioctl/mmap/send…); `open@plt` referenced only in `ro_open`, both call sites pass flags 0x80 / 0; only `/dev/ipc/ioc/ch%d` string; source has no write/devctl/send | proven (AUDIT PASS) |
| the Mac never writes toward the car | `tests/test_mirror.py` (9 tests OK): a local :7331 stand-in receives **0 bytes** while `socket.send*` are trapped; `RxSocket` has no send surface; the car command runs with stdin=/dev/null (the stand-in reads EOF at once); ssh argv has `-n -T BatchMode`; the remote command is a fixed template built from integers and passed through `car/tools/connect.py` guard plus a halt-trigger check; AST audit: no send/write/communicate call and no stdin other than DEVNULL in `RxSocket`/`TraceTcp`/`CarPipe` | proven (offline) |
| the emulated HMI's requests go nowhere | fake-mtp answers from its store or rules; `Feeder` never reads; `mirror-rx` never touches the pipe's TX registers | proven (code) |
| the tap runs on QNX SH4 and opens read-only | `--test mirror`: p_mirror in the guest against fake-ch4 (§6) | proven in the emulator; **untested on the car** |

## 3. Which fake values real data replaces

The report (`mirror.py report`, the end of `cic-play --mirror`, and `--test mirror`) compares every fake value with the session.
The fake values are the startup queue (`firmware/local/f13-us/carfs/hmi/mtp-queue.txt`), the `stat` rules (`emulator/guest/fakes/mtp/rules/cic-most.txt`), nm_bootstrap,
and the controller model. Each value is marked **REPLACED**, **confirmed** or **no car value in this session**.

With the recorded test session (`--test mirror`: 60 s of `cic7331-idle.log` + 4 detents of `cic7331-km.log`; proven, run MR2, §6),
of the 101 fake values: **2 REPLACED**, **13 confirmed**, **1 differs but is not forwarded**, **81 have no car value in this session**,
4 are controller rows.
- **REPLACED**: 05.00 0xC01 (`B407A0A0A0` → `FA03A0A0A0`) and E0.00 0x515, the car clock
  (`.. 05 12 23 15 0F 0F 0C 07 EA` → `.. 05 12 24 06 ..`: 18:35 → 18:36 on 15.12.2026; field reading **inferred**).
- **Confirmed** (car value == fake): 05.00 0x220/0x221/0x22E/0x621/0xCA0, 40.01 0xC04/0xC08, 44.01 0xCD2, 52.00 0xD10,
  C0.03 0xC22/0xC27, E0.00 0x512, EB.01 0xC10. Expected, because the startup queue was built from these captures (`mkmtpqueue.py`).
- **Differs, not forwarded**: 40.01 0xC02 (station list, 1,240 B > the 600 B forward limit; 5 such statuses skipped).
- **HmiMain asked the store and got car values** (proven, fake-mtp log): 9× Get 05.00 0xCA0 and 1× Notification 05.00 0x221
  answered from the mirror store.
- **Not replaceable by any recording we hold**: the *probed* values IgnitionKey 05.00 0x224, PowerState D1.02 0x430, EVA D9.01 0x200,
  Monitor 6F.01 0x400, UserMonitorControl D1.02 0x432, brightness 6F.01 0x4F0, NetworkMaster 02.00 0xA00. None of them appears in
  `private/captures/`. The car sends a status when it changes, or answers a Get from the real HMI, which mostly happens at boot. So a live
  mirror also only gets them if they change, or are re-sent, while the tap is attached (**inferred**). The tool does not ask the car
  for them: a Get to a car ECU would be a car action.
- **Controller config and alive** (E5:01 0xC30, E5:0F 0xC06): deliberately not replaced. The fake answers the emulated HMI's own
  handshake. Knob/press/pad/keys are driven by the car's events (E5.01 0xC10: 4 car events in MR2).
- **Time / units**: E0.00 0x515/0x512 are stored and delivered (7× 0x515 reached HmiMain in MR2), but the clock still shows `--:--`
  (screenshot `cic-MR2-mrot.png`). This matches `hmi-fidelity.md` §2: HmiMain asks C9.00 ServiceInquiry first, and nothing in our
  data answers it (§5).
- **Car functions with no fake at all**: listed in the report under `car_functions_without_a_fake`. There are none in the MR2 window.
  A live session would add any FBlock the captures never showed (**untested**).

## 4. Session files

`var/legacy-runs/emu/run/mirror-sessions/*.mirror`, text, one record per line, `t` = host seconds since start:
`<t> M <:7331 line verbatim>` · `<t> C<ch> <car sec.usec> <hex of one read()>` · `<t> I <info>`. They replay with original timing
(`cic-play.py --mirror FILE`, `mirror.py replay FILE`). They hold car data (MOST payloads can carry names such as the paired
phone): keep them local, like `private/captures/`.

## 5. ch2 and the E0.00 / C9.00 "CAN gateway"

- ch2 frames are recorded and decoded as `id:u8 sub:u8 payload[7]` (9 bytes; layout **inferred**, `docs/research/CH5-CH2-PROTOCOL-ANALYSIS.md` §4).
  Every recorded frame is `12 00 00 31 00 7c 00 00 02`, except one with `0a 55` in bytes 6–7.
- **No CAN mapping is made, because no evidence supports one.** No ch2 frame contains an identified CAN id. The `:7331` captures carry
  no C9.00 traffic at all. The two CAN ids HmiMain inquires about (0x367, 0x336 for E0.00 0x700/0x204, `hmi-fidelity.md`) appear
  in no capture.
- What the bridge does instead: for every change in a ch2 frame, the report lists the E0.00 statuses within ±300 ms
  (`ch2.changes`). A live session with deliberate stimuli (e.g. changing the clock or the units in the car's own menu, user
  present) is the cheapest way to find a real correlation. Until then the mirror forwards E0.00 statuses as the car sent them
  and makes nothing up.

## 6. Results (artefacts in `$TMPDIR/opencode/mirror/`, `acc/`)

| run | result | label |
|---|---|---|
| `python3 car/tools/mirror/audit_p_mirror.py` (binary sha256 `91ec1326…3ddf0`, rebuilt twice to the same hash) | AUDIT PASS, 9/9 | proven |
| `python3 -m unittest tests.test_mirror` | 9 tests OK | proven |
| `python3 emulator/cic/features/mirror_bridge.py selftest` | 7/7 | proven |
| `cic-play.py --test mirror --tag MR2` (cic-mirror.ifs) | **8/8**: mirror-rx up, pipe connected; menu drawn; **recorded knob events move the menu by the recorded net +4 detents** (row 0 → 4, CD/Multimedia → Contacts, `cic-MR2-mrot.png`); fake-mtp store holds 15 car functions, 389 forwarded, 9 store answers; **HmiMain received the recorded statuses** (E0.00 0x515 ×7, 05.00 0x220 ×130 in fake-mtp's out log); **all 177 recorded ch4 reads reached the emulated `/dev/ipc/ioc/ch4`** (guest p_ch4: messages=177, resyncs=0); **the car tap p_mirror ran in the guest**: `open ch=4 rc=0 flags=O_RDONLY\|O_NONBLOCK`, 177 records, ch2 absent in the emulator (`errno=2`), `end reason=deadline`; HmiMain alive | proven (emulator) |
| `mirror.py car --car-cmd <stand-in>` (p_mirror records synthesised from `tests/ch4` + `knob-rot.log`) | records parsed (176 ch4, 1 ch2, 56 trace lines); the session file re-reports identically (`mirror.py report`) | proven (offline) |
| the trace server starts lines with CR (`\r[E5:01=>HMI ...]\n`, `private/captures/knob-rot.log`) | the bridge strips CR before recording (it broke session replay before the fix) | proven |
| `cic-play.py --test accept --ifs archive/emu/ifs/out/cic-mirror.ifs --tag MA1` (**no `--mirror`**; new fake-mtp/fake-ch4 + the cic-play edits) | **8/8** (rotate one row, Radio opens, BACK 0 px outside the title band, Doom over the HMI and back, HmiMain alive) | proven |
| `m5-run.py --ifs archive/emu/ifs/out/m4v-mirrorm5.ifs --guest 'ksh /etc/m4v.sh' --settle 8 --back-cmd 'key 2'` (m4v image rebuilt with the new fakes, `emulator/image/mkimg-m4v.sh mirrorm5 archive/emu/m4v/coding-nphb`) | **4/4** | proven |

**Untested:** anything on the car; the windowed `cic-play.py --mirror` manual path (it uses the same `Session` and boot hooks as
`--test mirror`, plus one `live()` call after `nm_bootstrap`); `--mirror-trace mac`; behaviour of the live `:7331` with a second
reader; the IOC-reset re-snapshot path under `--mirror`. In MR2 the ch2 frames and the E0.00 statuses come from different
recordings, so the ch2 correlation list only exercises the mechanism.

**2026-12-22:** the emulated HMI froze in a live session when fingers rested on the favourite buttons (15:0C 0xC02). Cause (proven, replay
of the 445..520 s window of that session, unit with the car's coding): the favourite button bar dims the whole screen with two translucent
solid fills per frame (alpha pass, then colour pass, 1280x480); the display driver did both in software: 0.6 s per frame, longer than the
time between the messages that ask for the next frame. HmiMain drew without a pause and nothing of lower priority ran. Now the host does
these fills (`devg-qsm501.c host_blend`, QEMU patch 0037).

| replay of that window | before | after |
|---|---|---|
| screen after the first touch (12 s) | stuck to the end | follows the touches, idle at the end |
| QEMU CPU at 73..97 s, after the last message | 102 % | 22..33 % |
| time per frame with the bar shown | about 0.6 s | about 0.06 s |
| dimmed picture | | identical outside the hint text, which differed |

## 7. Files

New: `car/tools/mirror/{p_mirror.c, mirror-rx.c, mirror.py, mirrortest.py, audit_p_mirror.py, mk-mirror-spec.py, build.sh}`, `car/tools/mirror/build/*`,
`var/images/specs/cic-mirror.json`, `archive/emu/ifs/out/cic-mirror.ifs`, `archive/emu/ifs/m4v-mirrorm5.json`, `archive/emu/ifs/out/m4v-mirrorm5.ifs`, `tests/test_mirror.py`,
`car/tools/mirror/notes/{mirror.md, live-runbook.md}`.
Shared, additive: `emulator/guest/fakes/mtp/fake-mtp.c` (mirror store block + `mst/mss/mdump` + `mirror_in`; `rules_in` now runs under the
store mutex; inject line buffer 512 → 2048), `emulator/guest/fakes/ch4/fake-ch4.c` (`raw`/`rawstat` inject commands; inject line buffer 256 → 8192),
`emulator/runner/cic-play.py` (`--mirror*` options, `--test mirror`, `_mirror()/mirror_session()/_mirror_manual()`, one guarded line in
`boot_cic`, one in `ioc_reset`, one in `_run_manual`; docstring). Both fakes rebuilt in `emulator/guest/fakes/*/build/`. `cic.ifs` was **not** rebuilt.
