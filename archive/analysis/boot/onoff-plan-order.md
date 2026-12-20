# onoff-plan-order — is telnet reachable on a no-HMI / bad-HMI boot?

Static, offline analysis of `analysis/cicroot/CicHighEceUsaRoot.elf` (SH-4 ELF32 EXEC, base
`0x08040000`, no section headers) + `analysis/boot/starter.cfg`; scratch `$TMPDIR/opencode/boot/`.
**PROVEN** = byte/instruction read and quoted; **INFERRED** = follows from proven bytes but not
itself read; **UNKNOWN** = not recoverable from this image statically.

## 0. Short answer

**No — a stuck HMIReady does not stop IONET/NIC/NETINIT.** They are requested by
`CPEthernetWrapper::triggerStartIONet`, whose registration block is 0xA64 bytes of code *before*
`CPHMIWrapper::triggerHmiReady` (0x823b678 vs 0x823c0dc; 13 table entries apart), and the HMI-ready
request is **not a blocking wait** (no imported sem/sleep/devctl anywhere on that path — it is a
timer-driven FSM trigger). Both points **PROVEN** (§3, §4).

**DEBUG (devc-pty + inetd) is the open half.** DEBUG is a normal package component with its own
starter client bound to package id 44 (**PROVEN**, §6), but its place in the on-off plan graph is
**UNKNOWN**: the plan is a run-time DAG of heap `COnOffCtrlPlanWorkStep` objects (§5), and the only
handle on the DEBUG component is a descriptor accessed via `add r12,#imm`, so no pointer xref exists
to follow (§8).

## 1. Package ids (PROVEN)

`starter.cfg` `<PackageTable>`: 14 HMI (process 17 `/usr/Hmi/bin/HmiMain`), 39 IONET (35
`/sbin/io-net`), 46 NIC (45 `/bin/mount`), 47 NETINIT (63 `/EFS_RO/netinit.sh`), 48 NETINIT_EN1,
44 **DEBUG** (65 `/sbin/devc-pty`, 66 `/usr/bin/inetd`, 43/59/67 `/bin/if-test`, 55 `nice`,
58 `proc_scriptlauncher`). The executor also owns 11 MULTICORE, 12 OTF, 19 DM642, 22 GPS, 27 PIPE,
31 SECOND_PHASE, 33 RECOVERY, 34 NDR, 38 ADJMANAGER, 41 APNL6SENSOR, 42 REMOUNT_PERSISTENCY; every one
is `RequestState=STOP` in the shipped config, so all are requested by this app. Telnet chain =
**IONET(io-net) → NIC(mount) → NETINIT(netinit.sh) → DEBUG(devc-pty+inetd)**.

## 2. The action table at `0x8453198` (PROVEN)

`.rodata`, record = 8-byte-aligned NUL-terminated action name, then `u32` code pointer, then
`u32 0x00000000`. No fixed stride (0x28/0x30 by name length); parse by name.

```
08453628  43 50 45 74 68 65 72 6e ...            CPEthernetWrapper::triggerStartIONet
08453650  18 e4 2e 08  00 00 00 00                -> 0x082ee418
084538e0  43 50 48 4d 49 57 72 61 70 70 65 72 3a 3a 74 72 69 67 67 65 72 48 6d 69
084538f8  52 65 61 64 79 00 00 00 34 33 2f 08       CPHMIWrapper::triggerHmiReady -> 0x082f3334
```

Table order (excerpt, `0x8453198`→): System-BeginShutdown, Persistency-Shutdown/Store,
ContactBook-shutdown, HDDShutdown-Shutdown/Sleep, System-Shutdown/IPCReady, Persistency-EarlyPersistency,
Requestor-PersistencyAvailable, Display/CAN/MOST/Monitor-FullyOperable, Requestor-MOSTAvailable,
Audio-EarlyAudio, PDC-Load/FullyOperable, Video, DAB/SDARS-BasicOperation, System-IFS2Loaded,
GuardedLoad, **loadPackage**, RunTimeVariant-FullyOperable, **Ethernet-triggerStartIONet (0x8453628)**,
System-IFS2Ready, NavInfo-Load, Diagnosis-BasicOperation, Mtp/Audio/AmFmTuner/PreEntertainment/
DAB/SDARS/TunerFollowing, PlatformHMI, HMI-RegistrationComplete, Application-HMIAppsOperable,
**HMI-triggerHmiReady (0x84538e0)**, Ethernet-FullyOperable, Requestor-IFS3Available, HDD, ….

## 3. Decoded startup chain — emission order (PROVEN sites)

Generator in `0x823a000–0x823c100` (line asserts quote `"CSGOnOffExecutorCicHighCfg.cpp"`,
`0x8452e40`). Each block loads one name from §2 and calls workstep factory `0x82a561c`
(`_Znwj(112)` at `0x82a5642` → ctor `0x82b487c` → append `0x82a5588`), **INFERRED** to be
`COnOffCtrlPlan::addPlanWorkStep()` (`0x84681c0`, "plan workstep = 0 !" `0x84681e4`) — no symbol.
Sites ascending (`site: action`):

```
0x823b014 CAN-CANRequested       0x823b238 Video-FullyOperable
0x823b020 MOST-FullyOperable     0x823b240 DAB-BasicOperation     0x823b430 SDARS-BasicOperation
0x823b028 Requestor-MOSTAvail    0x823b448 System-IFS2Loaded     0x823b454 GuardedLoad
0x823b030 Monitor-FullyOperable  0x823b45c loadPackage           0x823b65c RunTimeVariant
0x823b210 Audio-EarlyAudio       0x823b678 Ethernet-triggerStartIONet
0x823b228/30 PDC-Load/Operable   0x823b680 System-IFS2Ready      0x823b688 loadPackage
0x823b890 NavInfo-Load           0x823b8a4 Mtp-FullyOperable     0x823b8ac Audio-FullyOperable
0x823ba90 PreEntertainment       0x823bab0/abc DAB/SDARS-Oper   0x823bcb4 PlatformHMI-Operable
0x823bcd8+0x823bec0 loadPackage   0x823bed0 HMI-triggerRegistrationComplete
0x823bed8 Application-HMIAppsOperable   0x823c0c0 Mtp-FullyOperable
0x823c0dc HMI-triggerHmiReady  <-- HMI-ready request    0x823c0e4 Ethernet-FullyOperable
0x823c0f4 HDD-FullyOperable      0x823c2c4/4a8/4dc Navi/JNav/Speech
0x823c6d0/6d8 Browser/ContactBook-Oper   0x823c8e8 Mtp-Oper   0x823c900 Metrics   0x823c908 loadPackage
```
**INFERRED** that emission order = config step order; it is *not* proven that the runtime plan edges
follow it. The duplicate block `0x823a04a…0x823a9d0` (BeginShutdown/Shutdown/Store/Sleep) is the
shutdown + error path, not the startup pass.

## 4. `triggerHmiReady` does not block (PROVEN)

* Tail thunks: `0x82f3334` = `mov.w 0x82f3348,r1 (0xb0)` / `add r1,r4` / `jmp @r1` → `0x838bd98`;
  `triggerStartIONet` identical shape: `0x82ee418`, `add #84,r4`, `jmp 0x8388520`.
* `0x838bd98` body: logs `"%sTrigger %s was called"` with `"requestHmiReady( )"` (`0x84a1374`),
  reads FSM state `mov.l @(20,r8),r0`, compares `#8` (=WaitHmiReady_30) / `#9`, logs a
  `"%sTransition %s --> %s (substates of %s)"` line, sets `mov.l r1,@(56,r8)`, notifies listeners
  via `vtable+16`. **Every pool literal in `0x838bd98–0x838bf00` and `0x8388520–0x8388590` was
  checked against `.dynsym`: zero imported calls** — no `sem_*`, `sleep`, `devctl`, `MsgSend`; the
  wait is a timer event. ⇒ "CPHMIWrapper blocks on the SyncMarker timeout" is wrong as a mechanism.
* HMI FSMs are explicit: `CHMIStateFSM` states `HMIState_0` 0x84a10d4, `HmiReady_2` 0x84a10ec,
  `WaitHmiReady_30` 0x84a1188, `WaitHmiReady_Shutdown_31` 0x84a1198, `HmiReady_Shutdown_38`
  0x84a11b4, events `requestHmiReady( )` 0x84a1374, `onTimerSyncMarkerHmiReady( )` 0x84a132c;
  `CHMISyncMarkerFSM` states `HMISyncMarker_0` 0x84a0d04, `WaitHmiReady_601` 0x84a0d50; timeout event
  `onSyncMarkerHmiReadyTimeout` 0x847b1c0, registered on `CPHMIWrapper` at `0x82f487e` beside
  `onShutdownTimeout`/`notifyOnSyncMarker`/`loadPowerStateDevice`; text 0x847ae08 "CPHMIWrapper:
  Timeout in waiting for SyncMarker HMIReady!".

## 5. The plan is a graph with a global timeout (PROVEN, `0x8467xxx`/`0x8468xxx`/`0x8469xxx`)

`COnOffCtrlPlan::{addPlanWorkStep,checkPredecessors,callSuccessors}()`, `detachBranches()`,
`removeComponentsFromBranch()`, `checkChildSteps - Successor comp: <%s> is essential!`,
`OnOffComponent <%s> is ESSENTIAL!` / `is NONE ESSENTIAL!`, `STATE_EXECUTOR_ERROR`,
`STATE_EXECUTOR_EMERGENCY_ERROR`, plus `08467d50 COnOffCtrlPlan::process() - Start plan (%s -> %s)
processing. Timeout: %d ms` and `08468020 Processing time (%d ms) exceeded! - Plan (%s -> %s)`.
So the plan has a bounded time in ms with a timeout path (`processPlanProcessingTimeout()`), and a
failed component detaches its branch instead of halting the plan; only an *essential* component
escalates to `STATE_EXECUTOR_ERROR`. Whether HMI/DEBUG are essential is data, not in this table.

## 6. DEBUG wiring (PROVEN)

`0x82432cc` is the DEBUG package-component factory; its pool `0x82432b8` holds `0x8454458` = "DEBUG":

```
8243242: 1d d5  mov.l 0x82432b8,r5 ! "DEBUG"      8243258: 2c e5  mov #44,r5   ; package id
824327c: 2c e6  mov #44,r6 ; id               8243276: 14 d1  mov.l 0x82432c8,r1 ! 0x829f89c
```
`0x829f89c` is `CGSystemStarterWrapper`'s ctor (logs "CGSystemStarterWrapper::CGSystemStarterWrapper()"
at `0x829f8d6`), so the app holds a live starter client for package 44 — same scheme as the other 11
factories (`MULTICORE 0x8242b94, DM642 0x8242c3c, GPS 0x8242ce4, OTF 0x8242d8c, PIPE 0x8242e34,
SECOND_PHASE 0x8242edc, RECOVERY 0x8242f84, NDR 0x824302c, ADJMANAGER 0x82430d4,
APNL6SENSOR 0x824317c, REMOUNT_PERSISTENCY 0x8243224, DEBUG 0x82432cc`; stride 0xA8). States
`Unloaded/BasicOperation/FullyOperable/Shutdown` (0x8454734/40/50/60) — a normal package step.

## 7. Bottom line

| claim | label |
|---|---|
| IONET/NIC/NETINIT requested by one action (`triggerStartIONet`) at 0x823b678, before HMIReady at 0x823c0dc | **PROVEN** |
| That trio is owned by `CPEthernetWrapper` ("IONET"/"NIC"/"NETINIT"/"NETINIT_EN1", states Unloaded/IONetStarted/FullyOperable, 0x84792e4–0x8479320) and requested by its own FSM, not by any HMI state | **PROVEN** / **INFERRED** |
| `triggerHmiReady` does not block its caller | **PROVEN** (§4) |
| A failing HMI step detaches its branch instead of stopping the plan, unless flagged essential | **PROVEN** as engine behaviour (§5) |
| DEBUG (devc-pty + inetd) start sits on a branch that does **not** depend on HMIReady | **UNKNOWN** |
| telnet works on a no-HMI boot | **UNKNOWN** — the remaining failure mode is the plan graph, not a blocked thread |

## 8. What is missing, and why (UNKNOWN)

DEBUG's start is not one of the named blocks in §3. Its only handles are factory `0x82432cc` and the
descriptor at `0x8243c38–0x8243c8c` (`{vtable 0x82ab1f0, …}` whose preceding label is
"PSDARSWrapper" (0x8454724 — unexpected, likely a neighbouring record), then "Unloaded",
"BasicOperation", "FullyOperable", "Shutdown", 0x8253edc, 0x82432cc), and
`pv.py 0x8243c8c / 0x8243c78 / 0x8243c38` return **no references** — those bytes are reached by
base+offset, e.g. `0x8239670: mov.w 0x823977a,r1 (0x1e14) / mov r12,r4 / add r1,r4 / jsr @r8`, so the
worksteps sit at `r12 + 0x18f4 … 0x29b8` and are `_Znwj(112)` heap objects (`0x82a5642`) — the plan
edges never exist as a static table.

To close it, any one of: (1) the `r12` base value(s) at `0x8239670`-style sites → the executor object
layout, mapping every `r12+imm` workstep including DEBUG's; (2) a live trace of
`addPlanWorkStep`/`checkPredecessors` or of `COnOffCtrlPlan::process()` (it dumps the plan via
`getPlanDumper`); (3) one boot with `HmiMain` killed, checking `pidin` for `devc-pty` / `inetd`.
