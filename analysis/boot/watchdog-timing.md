# HMI / MTP watchdog — period, trigger, absent-vs-hung

**PROVEN** = byte/instruction quoted from the carve. **INFERRED** = conclusion from quoted bytes, not independently confirmed. **UNKNOWN** = said so, with the reason. Watcher = `analysis/cicroot/CicHighEceUsaRoot.elf`; petter = `analysis/hmimain/HmiMain.elf`. Scratch `$TMPDIR/opencode/boot/`. No car, no network, nothing read from `private/dumps/`.

**Answers.** (1) No attributable *pet period* exists in either binary — **UNKNOWN** (§4). The only timer on this path is the state machine's own, built with `0xea60` = 60 000 (**PROVEN** §1.3; unit "ms" and role "grace window" **INFERRED**); HmiMain's internal alive probe uses `0x2af8` = 11 000 (**PROVEN** §3.2). (2) Trigger = a **counter/property event on the MTP device**, never a process-status check (**PROVEN** §2). (3) Absent vs alive-but-not-petting is **not distinguished** (**PROVEN by absence**, §5).

## 1. Watcher side (CicHighEceUsaRoot = MoCCA root; hosts `HBDaemonInterface` + MOST)

**1.1** `CPMtpWrapper` is constructed per MTP device and the `NO_HMI_WATCHDOG` path is a **ctor argument** (per-device flag, not a global switch):
```
08237730: 38 d7 mov.l 0x8237814,r7 ! 0x8452d50 "/mnt/HBpersistence/NO_HMI_WATCHDOG"
08237736: 39 d5 mov.l 0x823781c,r5 ! 0x8452d74 "MtpHmi"
08237738: 0b 41 jsr   @r1          ! 0x82f00ec = ctor(this=r12+0xea8, r5=name, r6=1, r7=flag)
0823773a: 01 e6 mov   #1,r6
```
The ctor stores `name -> this+132`, `1 -> this+136`, `flagPath -> this+140` (`082f01bc: 22 11 mov.l r2,@(8,r1)`, `082f01c4: 24 11 mov.l r2,@(16,r1)`, `r1 = this+124`). **PROVEN.**

**1.2** `CPMtpWrapper::handleWDError` = **0x82f0720**, bytes `86 2f 96 2f a6 2f b6 2f c6 2f d6 2f e6 2f 22 4f 54 d1 …` (full text: `analysis/boot/mtp-watchdog-flag-check.dis`). It reads `this+132` (name) and `this+140` (flag), calls `flag_exists` (0x82f06f0 = `stat`), then prints `… watchdog error, ignoring (%s exists)!` or `… performing reset!`. It never consults a pid. **PROVEN.**

**1.3** `CMtpStateFSM` ctor 0x838df70 builds its single timer descriptor with **0xea60**:
```
0838df96: 54 74 add   #84,r4          ; r4 = fsm+84 (timer descriptor)
0838dfa0: 93 65 mov   r9,r5           ; r5 = fsm+36 (event owner)
0838dfa2: 0f d1 mov.l 0x838dfe0,r1 ! 0x82752c4
0838dfa4: 0f d6 mov.l 0x838dfe4,r6 ! 0xea60
0838dfa6: 0b 41 jsr   @r1             ; 0x82752c4(this, owner, 60000, 1)
0838dfa8: 01 e7 mov   #1,r7
```
Pool word `0x838dfe4` raw = `60 ea 00 00`. Callee 0x82752c4 passes the label word `0x8460160` (whose adjacent string at `0x8460164` reads `"CHBFSMIntEvent"`) to its base ctor, then `082752dc: 94 18 mov.l r9,@(16,r8)` / `082752de: a5 18 mov.l r10,@(20,r8)` — the period field is **60000**. Its expiry path is `"%sTimer %s has expired"` + `"WDTimer"` + `onTimerWDTimer( )` (0x838d940). **PROVEN** value/site; ms unit and grace-window reading **INFERRED** (`0xea60` is the house timeout at 13 other sites, e.g. `0823e1fc: 45 d7 mov.l 0x823e314,r7 ! 0xea60`).

## 2. Trigger condition — **PROVEN**: a counter event, not process death

Only two entries can drive the FSM; both gate on **event type == 2**, **non-zero value**, and a **validity word at ev+12**:
```
082f04fc  CPMtpWrapper::onNoWatchdogFailuresUpdate(this, r5=valPtr, r6=evPtr)
082f051a: 02 88 cmp/eq #2,r0       ; *evPtr == 2        (082f0518: 82 60 mov.l @r8,r0)
082f0520: 78 27 tst   r7,r7        ; *valPtr != 0       (082f051e: 92 67 mov.l @r9,r7)
082f0534: 18 21 tst   r1,r1        ; *(ev+12) != 0
082f053e: 0b d1 mov.l 0x82f056c,r1 ! 0x838dc08
082f0540: 0b 41 jsr   @r1          ; -> CMtpStateFSM::wdError()
```
`0x82f0580` (`onNoClientDisconnectsUpdate`) is identical in shape and calls `0x838d9f0` = `CMtpStateFSM::clientDisconnected( )` (trace literal 0x838da0e). **PROVEN.**

`CMtpStateFSM::wdError()` (0x838dc08) transfers **on the event count**:
```
0838dc38: 85 50 mov.l @(20,r8),r0   ; state id   (0838dc3a: 04 88 cmp/eq #4 = ClientConnected)
0838dc3e: 05 88 cmp/eq #5           ; SingleWatchdogError
state 4 -> "Transition ClientConnected_2 --> SingleWatchdogError_4 (substates of MtpState_0)"
           0838dc60: 8d 54 mov.l @(52,r8),r4  ; fsm+52 = wrapper+56, vptr 0x8479c7c
           0838dc64: 15 51 mov.l @(20,r1),r1  ; slot 5 -> 0x82f090c   (0838dc66: jsr @r1)
           0838dc76: 1e 18 mov.l r1,@(56,r8)  ; state = 5
state 5 -> 0838dc7c: 1d d1 mov.l 0x838dcf4,r1 ! 0x838d8a4  ; transition(0,5,6) = MTPError
else    -> "%sNot processed in state %s"
```
`0x82f090c` thunks to 0x82f0918, which posts a pulse (`082f091e: 07 96 mov.w 0x82f0930,r6 ! 0xdac`, `082f0922: 04 d1 mov.l 0x82f0934,r1 ! 0x8157c98`, `jmp @r1`, r4=1, r5=2, r7=0) — **PROVEN** that it notifies; the meaning of pulse code `0xdac` is **INFERRED**. So **one failure = SingleWatchdogError, a second while in it = MTPError**: no counter threshold, no `waitpid`, no status query in 0x82f0720, 0x82f090c/0x82f0918, 0x838dc08 or the two callbacks. **PROVEN.**

## 3. Petter side (HmiMain)

**3.1** `IHmiCommAdapter::onWatchdogTimer` 0x8f3a504 (`__OTFHmiGen_HmiCommAdapter_onWatchdogTimer`) and `CHmiProcUnit::onInternalAliveTimer` 0x8d5ca54 (`__OTFHmiBase_CHmiProcUnit_alive`) share one generated prologue — `this+40 != 0 && this+36 == 0 && this+32 != -1`, dispatch via `this+24`, then `this+32 = -1` (`08f3a52c..08f3a55e`); handler shape `(uint,uint,ushort)`. Neither holds a period literal; both *consume* a timer armed elsewhere, so the petting period is **UNKNOWN** (§4).

**3.2** The HMI's *internal* alive surveillance does have attributable constants (HMI event pump, unnamed internal function in `main`, 0x8204700–0x8204900):
```
08204740: e7 52 mov.l @(24,r2),r1     ; proc unit's last-alive timestamp
08204746: 16 d1 mov.w 0x8204840,r1 ! 0x2af8   ; 11000  (pool raw: f8 2a)
08204748: 31 2f cmp/hi r1,r2
0820474a: 0b 8f bf.s  0x82047a6        ; silent longer -> build+send a CHmiAliveEvent
```
The trace is `"proc unit %d: last alive %dms ago; sent alive event with seq nr %d"` (0x8fdf504 — note `…%dms ago`). Same function: `082047ac: 12 d1 mov.w 0x8204842,r1 ! 0x1388` (5 000, raw `88 13`) and `082047f4: 24 d1 mov.w 0x8204844,r1 ! 0x96` (150, raw `96 00`). **PROVEN** values; "11 s = probe-after-silence, it sends a probe, not an error" is **INFERRED**.

**3.3** The heartbeat period is a **command-line option**, unset by default: global `0x917cb28` in-file = `ff ff ff ff` (**-1**); handler `08207cb6: 06 d1 mov.l 0x8208008,r0 ! atoi` → `08207cbc: 0c d1 mov.l 0x820800c,r1` / `mov.l r0,@r1`, with the no-value path `08207cc2: 02 e6 mov #0,r2` / `mov.l r2,@r1`. At -1 the trace is skipped (`0820992a: 2a 89 bt.s` on `cmp/eq #-1`); otherwise the value goes to `platform+0x614` and `"HeartBeat surveillance enabled (%dms, 0==default)"` (0x8fe0a7c) is printed. **PROVEN.** `starter.cfg` runs HmiMain as `-c=MTP,mtp00-out,mtp00-in -mp=11 -p1=11 -h -z=2 -p5=9` — one bare short switch, `-h`, the only option in that parser with an optional value whose absent path is `0`; that `-h` **is** the heartbeat switch is **INFERRED**.

## 4. UNKNOWN — reasons and what settles each

* **Pet cadence / `NoWatchdogFailures` period.** The counter is a **device property**, and that property name exists in neither binary (only the wrapper's own label). CicHighEceUsaRoot creates only 4 POSIX timers — `timer_create` at `082b9a54`/`082b9a86`, `timer_settime` at `082b9c96` — all in `MSS-NAL` (`"MSS-NAL::init - 'timer_create' …"`); MTP/MOST timers are event-based `CHBTimer` with periods in per-object data. **Settles it:** `sloginfo` — the wrapper prints `"CPMtpWrapper: MTP '%s' onNoWatchdogFailuresUpdate=%d!"` (0x8479d84) per increment; deltas between lines give the cadence.
* **Is `0xea60` the watchdog grace or the WaitForMTP timeout?** The FSM has one timer and its expiry acts only in state 5, but the arm site (`CHBFSMBase::startTimer`-style) is unresolvable — no section headers, no FSM-base symbols. **Settles it:** the log pair `"Transition … --> SingleWatchdogError_4"` followed by `"CMtpStateFSM: Timer WDTimer has expired"` (0x84a1ccc).
* **Heartbeat default (`0 == default`).** The `0` is interpreted outside this code (a scan of all 56 in-file occurrences of offset `0x614` found no reader of `platform+0x614`). **Settles it:** the value substituted into `"HeartBeat surveillance enabled (%dms, 0==default)"`.

## 5. Absent vs alive-but-not-petting — **not distinguished** (**PROVEN by absence**)

* `handleWDError` (0x82f0720) and the transition (0x838dc08) touch only state id, device name, flag path, a vtable slot: no `pid`, no `waitpid`, no `procmgr_event_notify`, no `SignalWaitinfo`. Both `waitpid` and `procmgr_event_notify` *are* imported by CicHighEceUsaRoot (framework process admin `CHBProcessAdminQNX.cpp`) — that code is simply **not on this path**.
* Recovery is **component-level**: `082f078c: 48 d4 mov.l 0x82f08b0,r4 ! "OnOffDevCtrl"`, `082f07a0: 46 d5 mov.l 0x82f08bc,r5 ! "MtpHmi"`, `082f07ca: 3f d4 mov.l 0x82f08c8,r4 ! "HmiMain"`, then a restart request — never a signal to a PID. Hung and absent look identical, and the restart works whether or not the process still exists.
* Decisive asymmetry for boot: the FSM acts only in state **4 ClientConnected** (or 5). If the HMI never connects, the FSM stays in 2 `WaitForMTP`/3 `FullyOperable`, `wdError()` logs `"%sNot processed in state %s"`, and **the flag is irrelevant — no reset is even requested**; `NO_HMI_WATCHDOG` only suppresses a reset the MTP layer already decided to do (**PROVEN**; state table 0x84a1e60 → `MtpState_0, Unloaded_1, WaitForMTP_0, FullyOperable_0, ClientConnected_2, SingleWatchdogError_4, MTPError_8`).

## 6. How to regenerate

```sh
docker start sh4qnx && cd /Users/isaacrivas10/Personal/bmw
python3 analysis/cicroot/d.py 0x82f04fc 0xa0     # onNoWatchdogFailuresUpdate (trigger guard)
python3 analysis/cicroot/d.py 0x82f0580 0x60     # onNoClientDisconnectsUpdate
python3 analysis/cicroot/d.py 0x838dc08 0x1a0    # CMtpStateFSM::wdError (escalation)
python3 analysis/cicroot/d.py 0x838df70 0x120    # FSM ctor -> 0xea60
python3 analysis/cicroot/d.py 0x8237730 0x40     # wrapper registration (flag-path arg)
python3 analysis/cicroot/d.py 0x82f090c 0x40     # notify thunk -> pulse 0xdac
python3 analysis/hmimain/dis.py 0x8204700 0x8204880   # alive probe 0x2af8 / 0x1388 / 0x96
python3 analysis/hmimain/dis.py 0x8f3a504 0x8f3a540   # IHmiCommAdapter::onWatchdogTimer
python3 analysis/hmimain/dis.py 0x8d5ca54 0x8d5cae0   # CHmiProcUnit::onInternalAliveTimer
cd analysis/hmimain && python3 elf.py dump 0x917cb00 12   # 0x917cb28 = ffffffff
cd analysis/hmimain && python3 -c "import elf;o=elf.v2o(0x8204840);print(elf.data[o:o+4].hex(' '))"
```

Never run two `d.py`/`dis.py` calls in parallel: both stage through one fixed path (`/tmp/cr_slice.bin` → `sh4qnx:/work/cr_slice.bin`; `sh4qnx:/work/range.bin`), so a concurrent pair silently disassembles the other call's range. That bit me once here (0x82f0720 returned the bytes of 0x838df70) and was caught by re-reading the raw bytes through `elf.d`.
