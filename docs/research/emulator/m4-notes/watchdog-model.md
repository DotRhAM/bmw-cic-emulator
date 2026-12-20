# HMI watchdog and reset chain: car evidence and the emulator model (2026-12-18)

Static analysis of the car binaries (read-only) + emulator runs. No car access. Labels (CLAUDE.md §8): **proven** = read from
disassembly / strings / a dump file / a logged emulator run named here; **inferred**; **untested**.
Binaries: Root = `analysis/cicroot/CicHighEceUsaRoot.elf` (tools `d.py`, `pv.py`); Second = `$TMPDIR/opencode/m4/second.elf`
(carve of `CicHighEceUsaSecond` from fs0p2; non-PIC, VA = file offset + 0x08040000; `sdis.sh`, `sann2.py`, `$TMPDIR/opencode/wd/pv2.py`);
HmiMain = `analysis/hmimain/HmiMain.elf`. Car log: `private/dumps/runtime-20261217/sloginfo.txt`.

## 1. The car's chain, step by step

| # | step | evidence | label |
|---|---|---|---|
| 1 | **Observer = the MTP server in Second** (`CGMTPManager`), not Root and not HmiMain. One `CHBTimer` per MTP port, re-armed on every expiry (`0x80ac300(this+0x254, *(this+0x26c), 1)` at 0x825c686). | timer handler 0x825c5f4 (thunk 0x825c5e4, `this -= 0x168`) | proven |
| 2 | **Period = 30000** (`0x7530`): ctor 0x825dec0 stores config vtable slot 6 into `this+0x26c` (0x825e08c); config object = `new` 4 bytes, ctor 0x83da710 / 0x83da634, vtables 0x994fd48 / 0x994fd20, slot 6 = 0x83da7c8 / 0x83da6ec `mov.w #0x7530`. Base class default 0xfa0 (4000). Unit ms. | 0x825e080..0x825e08c, 0x83da7cc | value proven, ms inferred |
| 3 | **Armed by the client's first message**: `mgr+0x264 = 1` + `MTPMgr::processEvent(): Received first message.` (0x8260d72). Before that the tick does nothing. | 0x8260d50..0x8260d7a | proven |
| 4 | **Liveness signal = MT_HEARTBEAT on the MTP channel.** Tick with no request outstanding (`mgr+0x268 == 0`): `Watchdog restart (or first start!).`, `EventSerializer::sendHeartbeatRequestMessage` (0x8264a90: builds `00 04 05 00`), outstanding = 1. HmiMain answers `00 04 05 01` (HmiMain 0x08d099e4). The response handler clears outstanding (`MTPMgr::processEvent(): Received HeartBeat response message.` 0x8260b66, `mgr+0x268 = 0` at 0x8260b7e). | 0x825c660..0x825c67a, 0x8260b64 | proven |
| 5 | **Miss = a tick with the request still outstanding**: `NoWatchdogFailures = n+1` (vtable slot 4 of `mgr+0x108`, value `*(mgr+0x150)+1`), `MTPMgr::processEvent(CHBTimerEvent): Watchdog failure %d.`; no new request is sent and the flag stays set, so **every further 30 s tick is another failure**. No threshold, no reset of the count in this path. | 0x825c626..0x825c65a | proven (property name = Root's handler name: inferred) |
| 6 | **Death is a second, faster signal**: the channel (`ChannelCreate(0xA)` = DISCONNECT\|UNBLOCK) gets a DISCONNECT pulse when HmiMain's connections go away; `ChannelDisconnected` handler: if armed, `NoClientDisconnects = n+1` (slot 5 of `mgr+0x108`), disarm, clear outstanding; logs `Operation state %d, Number client disconnects %d.` | 0x8260cc4..0x8260d32, strings 0x98c83cc/0x98c840c, `MTPQNXCh::receiveMsg(): Got pulse DISCONNECT.` | proven |
| 7 | **Root receives both counters** in `CPMtpWrapper` (`MtpHmi`, flag path ctor arg `/mnt/HBpersistence/NO_HMI_WATCHDOG`, 0x8237730): `onNoWatchdogFailuresUpdate` 0x82f04fc → `CMtpStateFSM::wdError` 0x838dc08; `onNoClientDisconnectsUpdate` 0x82f0580 → `clientDisconnected` 0x838d9f0; both only for `*ev == 2 && value != 0 && valid`. | `analysis/boot/watchdog-timing.md` §2 | proven |
| 8 | **FSM** (state table 0x84a1e60): 2 WaitForMTP →(rdyMTP, car log `MtpHmi::Channel available` t=4.718 s)→ 3 FullyOperable →(regComplete, `MtpHmi::Registration complete` t=10.760 s)→ 4 ClientConnected. `wdError`: 4→5 SingleWatchdogError, 5→6 MTPError. `clientDisconnected`: 4→6 **and** 5→6 (0x838da22..0x838da44). Other states: `Not processed in state %s`. | 0x838dc08, 0x838d9f0, sloginfo lines 412-413, 819 | proven |
| 9 | **Entry actions** (`0x838d770`, braf table 0x838d7cc): 1/3 notify `Unloaded`/`FullyOperable`; **5 starts the 60000 WDTimer** (`0x808b570(fsm+84, …)`, period from ctor `0xea60`); **6 calls `CPMtpWrapper::handleWDError`** (`@(52,fsm)` iface slot 4 = 0x82f0714 → 0x82f0720). Exit from 5 stops the timer (0x808b4c0). **WDTimer expiry in 5 → back to 4** (0x838d978: `transition(0,5,4)`): a single miss is forgiven if no second one comes within 60 s. | 0x838d6b0..0x838d84a, 0x838d940..0x838d984 | proven (ms inferred) |
| 10 | **handleWDError**: `stat(NO_HMI_WATCHDOG)` → `… watchdog error, ignoring (%s exists)!`; else `… watchdog error, performing reset!` (slog + printf), `OnOffDevCtrl` proxy, for `MtpHmi` request id 9 with argument **2** (0x82f07bc..0x82f07c8, `0x8184e2c`), core of `HmiMain` to `/mnt/hbdebug/core` (0x82e6928), carmine register dumps if enabled. | `analysis/boot/mtp-watchdog-flag-check.dis` | proven |
| 11 | **The reset is the IOC's**: `CGOnOffDevCtrl::requestReset` (0x82e96ec) logs `CGOnOffDevCtrl: requestReset = %d`, for 6/7 only sleeps + `sync()`, stores the reason byte (`+0x198`) and sends it over IPC to the IOC (0x82e95b4, `Writing IPC to IOC failed`). So "component restart of MtpHmi" is not a process restart: HmiMain is `IGNORE_ALL` and nothing restarts it; the whole unit is reset by the IOC with reason 2. Mapping of request id 9 → `requestReset`: | 0x82e96ec, 0x82e95b4 | proven (log/IPC); id 9 = requestReset and "IOC resets the SH4" **inferred** |
| 12 | `HMI_DIED` (0x8413650) is entry 0 of a 0xA4-stride DTC/fault-name table (`ASN_NAVI_DIED`, `CHILD_DIED`, `THREAD_WATCHDOG`, `DSP_WATCHDOG`, …); no direct code reference found on this path. That an `HMI_DIED` fault is stored before the reset: | — | inferred, untested |

### Timings derived from the chain (inferred: 30000/60000 taken as ms, propagation Second→Root assumed sub-second)

- **Suspended / hung HmiMain** (`slay -h` = SIGSTOP): the first tick after the hang sends a request (the previous one was answered),
  the next tick (+30 s) is failure 1 (4→5, WDTimer 60 s), the one after (+30 s, inside the 60 s) is failure 2 (5→6) → reset.
  **Hang → reset request = 60 … 90 s** (uniform over the tick phase). The third-party "~30 s" (`docs/CIC-THIRD-PARTY-ARTIFACTS.md`,
  untested on this unit) does not fit this binary; `docs/PLAN-VISION.md` "30–60 s" does not either.
- **Dead HmiMain** (crash, `slay` terminate) after Registration complete: DISCONNECT → `clientDisconnected` → 4→6 → reset **at once**
  (sub-second + process teardown). Hung and dead are therefore **not** equivalent overall: the heartbeat counter cannot tell them
  apart (watchdog-timing.md §5 stays true for that path), but death has its own immediate path.
- **HmiMain dead or hung before `Registration complete`** (FSM in 3): both triggers log `Not processed in state FullyOperable_0`; this
  watchdog never resets. Before its first MTP message Second is not even armed.
- `NO_HMI_WATCHDOG` present: same chain up to `ignoring (…exists)!`; FSM stays in 6, later triggers `Not processed`.
- Open (unknown): the car's sloginfo shows `PMtpHmiWrapper::FullyOperable` again at t=53.463 s after an on/off re-plan
  (lines 1639-1662). If that is the FSM re-entering state 3 (rdyMTP is only accepted in 2, so it would need another path), the
  watchdog would be disarmed until a new regComplete; nothing in the code read here does that, so the model keeps state 4.
  One `sloginfo` with `CMtpStateFSM` trace lines (or `onNoWatchdogFailuresUpdate=%d`) settles it.

## 2. The emulator model

Observation point = the car's: the MTP server. In the emulator that is `fake-mtp` (it stands in for Second's `mtp00-in/out`), so
the model lives there, behind `-W` (off unless given; without it fake-mtp behaves exactly as before).

| piece | where | what it does |
|---|---|---|
| Second's MTPMgr watchdog | `emulator/guest/fakes/mtp/fake-mtp.c` section `-W` (`thr_wd`, `wd_on_in`, `wd_on_pulse`) | 30000 ms tick (`-W`), armed on HmiMain's first telegram, queues `00 04 05 00` when nothing is outstanding, counts a failure per tick while one is; a heartbeat response clears it; a DISCONNECT pulse on `mtp00-in/out` while armed = `NoClientDisconnects` |
| Root's CMtpStateFSM + CPMtpWrapper | same section (`fsm_trigger`, `fsm_go`, `wrapper_handle_wd_error`) | states 2→3 at attach (`rdyMTP`), 3→4 on HmiMain's `00 04 01 09` (`regComplete`, stand-in **inferred**), 4→5→6 on failures, 4/5→6 on disconnect, 60000 ms WDTimer (`-X`) back 5→4; 6 → `stat(-N flag)` → `ignoring` or `performing reset!` + `CGOnOffDevCtrl: requestReset = 2` |
| the IOC | `emulator/runner/cic-play.py` (`wd_args`, `_ioc_reset_req`, `ioc_reset`) | console line `CIC-IOC-RESET` → QMP `system_reset` (QEMU re-copies the IFS and restarts at the startup entry: a cold boot of the same image) → the normal bring-up again (`cic.sh`, menu, NetworkMaster bootstrap) |

Every step is logged with the car's string where one exists: mtp log (`MTP wd …`), console (`CIC-WD …`) and slog.
`NO_HMI_WATCHDOG`: `-N` path, cic-play passes `/dev/shmem/NO_HMI_WATCHDOG` (absent by default, as on this car; `--no-hmi-watchdog`
creates it each boot, like the persistent file). cic-play options: `--hmi-wd car|off` (default car), `--no-hmi-watchdog`,
`--wd-tick`, `--wd-grace`. cic-play only adds `-W` when the image's fake-mtp knows it (usage text probe; no `$(...)`: no pipe
manager that early), so older images run unchanged.

Not modelled: the HmiMain core dump, carmine register dumps, an `HMI_DIED` DTC, the IOC's own reset latency, MtpJNav/MtpTaste.
Deviations: fake-mtp still sends its 2 s idle heartbeat filler (long-poll stand-in); a response to a filler also clears
"outstanding" (only matters while HmiMain answers, i.e. never during a hang). The emulator's HmiMain runs without the car's `-h`
(cic.sh); what `-h` changes is unknown (watchdog-timing.md §3.3).

Emulator fix needed for fidelity: `fake-otf` held HmiMain's OTF read forever and ignored the unblock pulse, so a terminated
HmiMain never finished dying (one thread REPLY-blocked on fake-otf, proven by pidin in the emulator) and its MTP connections never
closed. A real resource manager answers the unblock; `fake-otf` now replies EINTR (`io_unblock_`), and HmiMain exits at once.

## 3. Emulator results (2026-12-19, current driver/QEMU build; images `cic-wd.ifs` = cic.json + car `/bin/slay`, `cic-wdplug.ifs` = + crash NopPlugin + SYNTHETIC coding us-best + REMOTE_HMI=-; runner `emulator/runner/wd-test.py`, JSON `emu/run/wd-<tag>.json`; times = host seconds, guest clock ≈ host clock)

| test | runs | result | label |
|---|---|---|---|
| idle 10 min + an interaction every ~60 s (rot ±1 / Enter+BACK) | I1, I2 | 0 resets; 21 watchdog requests, 21 responses, 0 failures each | proven (emulator) |
| `slay -h HmiMain` (SIGSTOP) | S2, S3 (+S1 earlier image) | reset **63.3 / 63.2 s** after the command (S1: 61.0); failure 1 at +33 s, failure 2 → `performing reset!` at +63 s; menu back **46.7 / 46.8 s** after the reset | proven (emulator); 60-90 s window inferred for the car |
| `slay HmiMain` (terminate) | K2, K3 | DISCONNECT → `clientDisconnected` → reset **1.6 s** after the command (typing included); menu back 46.9 / 51.6 s | proven (emulator) |
| crash in plugin `create()` (G2 rehearsal image) | C1, C2 | **no reset, no boot loop**: HmiMain dies 3.3 s after launch (`plugin create` at 35.3 / 36.5 s after power-on, console shell at 0.1 s, HMI launch 32.0 / 33.1 s); it had connected the MTP names but sent **no telegram**, so Second is unarmed (DISCONNECT logged, no counter) and Root's FSM is still FullyOperable. Black screen, unit otherwise up | proven (emulator); car outcome inferred from the code (§1 rows 3, 6, 8) |
| crash **after** Registration complete, every boot (stand-in: `slay -s SEGV HmiMain` 20 s after launch) | L1, L2 | boot loop: 3 resets each, loop period **65.9 / 63.2 s** and **61.9 / 65.8 s** (= emulator power-on→HMI launch ≈ 32 s + 20 s + teardown/typing) | proven (emulator) |
| regressions | | m5 (`m4v-m5-wd.ifs`, `--settle 25 --back-cmd 'key 2'`) **4/4**; m4v menu md5 **a83f4fcc…**; `cic-play --test accept` on `cic-wd.ifs` with the model on **8/8 ×2**, no watchdog failure | proven |

G2 consequences: (1) with this binary's logic a plugin that faults in `create()` does **not** boot-loop the car through the MTP
watchdog (it dies before HmiMain's first MTP message); whether another path (on/off plan / HMIReady timeout, executor
SyncMarker) resets such a boot is **unknown** (not in any code read here). (2) A plugin that crashes after registration resets the
unit at once, and if that happens on every boot it loops; the car's period would be its power-on→crash time (car: Registration
complete at 10.8 s, HMIReady 17 s, so ≈ 15-30 s + IOC reset time: inferred). (3) Emulator power-on→console shell 0.1 s and →plugin
create ≈ 35 s are **emulator numbers** (host-typed bring-up, TCG); the car's power-on→serial login and →plugin load still have
to be measured on the car (CLAUDE.md G2).
