# DECOMPILATION CAMPAIGN — remove the unknowns, in dependency order

**Why this exists.** Every roadblock in this project has been an unknown object, not a missing
idea: the layermanager, the video plane, the DSP writer, the component host, the input path. Each
was solved only by carving the right binary. This document is the standing plan for doing that
deliberately instead of one binary at a time under pressure.

**Rules for every agent on this campaign**
- Offline only. READ-ONLY on `private/dumps/`. No car, no network to the unit, no commits.
- Scratch in `$TMPDIR/opencode/<target>/`. Persistent artifacts (carve, disasm, symbol dumps) go
  to `analysis/<target>/` with a `README.md` saying how to regenerate each file.
- Every claim labelled **PROVEN** (byte/instruction shown) / **INFERRED** / **UNKNOWN**. Never
  invent an address, opcode, port, id or field order. "Not recoverable from the dump, would need
  X" is a valid and valuable answer.
- One document per target, in `docs/`. Do not edit another target's document.

## Targets, in dependency order

| # | target | question it must answer | artifact | status |
|---|---|---|---|---|
| **T1** | `CicHighEceUsaRoot` (carved, fs0p2 `0x4CAEF8`, 4,946,792 B) | The provider host: component registry, MoCCA dispatch, and the **video components' handler bodies** (`buildVideoConnection(source,sink)`, `requestStartVideoSource`, `setSource`). What a client must send, and what the server sends back. | `docs/CICROOT-MOCCA.md`, `analysis/cicroot/` | **done** — op layouts recovered; endpoint is a manifest mountpoint (not in dumps); ids are registration-order indices |
| **T2** | `HmiMain` (carved) — **client idiom** | How a *stock, statically-linked plugin* (A4A / PIM / TerminalUI) reaches a component: the name→id lookup, the send/receive calls, the object lifecycle. This is the recipe a native client copies. | `docs/HMIMAIN-CLIENT-IDIOM.md`, `analysis/hmimain/` | **done** — client machinery mapped; nothing reusable outside HmiMain; transport is virtual dispatch |
| **T7** | MoCCA **transfer area** — `CHBReceiverThread`, the `shm_open` at `0x808cc22`, the id-indexed deserializer table at `0x84aaad4`, the 32-byte registry entries, and the `connectOpen` endpoint | Can a foreign process attach, what shm name and message shape it must use, and what a function call looks like on the wire | `docs/MOCCA-TRANSFER.md`, `analysis/mocca/` | **done** — shm name/layout/dispatch recovered; transport-feasible, protocol details missing (serializers + runtime ids) |
| **T10** | **Encoder by inversion** — invert the provider's decode path for `buildVideoConnection` / `startVideoGrabbing` / `requestStartVideoSource`: the 16-byte header reader (`0x8064040`), the 115-entry table, the tagged 16-byte variants (`0x80536f4`), the stub switch on `*(evt+44)` | The exact payload field order a client must write | `docs/MOCCA-ENCODER.md`, `analysis/mocca-encoder/` | **dispatching now** |
| **T9** | **funcId derivation** — the sink/master taste tables (`0x81b7b10`, `0x81bfb30`) and the registration order that yields `id = count-1`; map `buildVideoConnection` / `startVideoGrabbing` / `requestStartVideoSource` to their numeric ids | The numeric ids, or proof they are assigned per-process and cannot be fixed | `docs/MOCCA-FUNCID.md`, `analysis/mocca-funcid/` | **done** — ordinals proven (sink+12/+16, master+15); absolute ids need one runtime read |
| **T8** | MoCCA **client protocol** — slot claiming (incl. the all-`-1` record), the event envelope, reply handling, and the per-op serializers for `buildVideoConnection` / `startVideoGrabbing` / `requestStartVideoSource` | The exact bytes a foreign process must write, or proof they cannot be produced from what we hold | `docs/MOCCA-CLIENT-PROTOCOL.md`, `analysis/mocca-client/` | **done** — transport recipe provable; missing funcId + payload field order |
| **T3** | Framework libraries (`libAppFramework.A.so`, `libbmwqkcp.so.1`, `libhmibidi`, `libhiddi`, small `libCoreFramework.A.so`) | Which of these carries the component/registry machinery, and what its exported surface is. Decides whether a client links a library or reimplements the protocol. | `docs/FRAMEWORK-LIB-ROLES.md`, `analysis/libs/` | **done** — `libAppFramework` carries the API, `IPluginAppConnector` is abstract-only in every shipped lib ⇒ no linkable client, MoCCA reimplementation stands |
| **T4** | Video plane + layer manager (done) | CID 28 semantics, layer ownership, `show`/`update` costs | `docs/LMGR-SERVER-FINDINGS.md`, `analysis/lmgr-server/` | **done** |
| **T5** | Input path (`/dev/ipc/ioc` ↔ HMI ↔ plugin focus) | Whether a process can *consume* rather than copy input, or whether HMI focus is the only lever | `docs/INPUT-OWNERSHIP.md` | **done** — `dev-ipc` carved and its 7-code devctl surface enumerated (all per-client or whole-driver; no cross-client gate); HmiMain holds no `/dev/ipc` handle at all |
| **T6** | DSP writer (`cicaalive` ↔ DM642) | Message grammar, stream protocol, audio-clock behaviour | `docs/DSP-WRITER-PLAN.md` | **done** (decode proven on car) |
| **T11** | **F13 HmiMain profile** — does the AA plugin's address-translated client code fit our build? Run `hmi_profile.py` on the carve, resolve the six IBA calls, and settle whether `fs0p2` is a fallback variant | Whether a profile for this build exists, the six call addresses, and whether address-based patching is sane here | `docs/F13-PROFILE.md`, `analysis/f13-profile/` | **done** — the carve **is** the binary `kXlatF30` was generated from (padded sha256 `1fcecdc9…`); 47/47 fingerprints, six calls all +0x408, `fs0p2` is the same code moved; plugin would run, no new profile needed |
| **T12** | **live memory of pid 14** — `/proc/14/as` dumps taken with `p_mem`, diffed against the carve; decode of the registry pointer `*(0x84ab06c)`; live component/event names; whether MoCCA is actually in use | Is the carve the *running* image, what the registry object really is, are the funcIds/names recoverable, and is the MoCCA transfer area live | `docs/CICROOT-LIVE.md`, `analysis/cicroot-live/` | **done** — image byte-identical to the carve over `0x08400000`–`0x084A6444`; `0x084F92FC` **is** the registry vector `{size 1983, cap 3200, data 0x0850601C}` (entries are 16 B, not 32); names recovered; **MoCCA dormant** (no `/dev/shmem` object); the three funcIds sit one page *outside* the dumps |
| **T13** | **`CHBIpcProtocol` / `CGIpcProtocol`** — the class the live registry named, its vtables/ctors/threads/frame, and the *actual* cross-process channel between the provider and a client | What the two names are, whether that channel is QNX message passing / resmgr / POSIX device / shm-with-fd-passing, and whether a third process can speak it | `docs/IPC-PROTOCOL.md`, `analysis/ipcproto/` | **done** — `CGIpcProtocol` is only a **filename**; `CHBIpcProtocol` is a **framed link over `/dev/ipc/ioc/ch4`** (channel 3 = `IPCD` control), i.e. the **main-CPU ↔ IO-CPU** link, not a component channel (`init` has one caller, no coid, no `funcId`). The peer channel is MoCCA shm + `MsgSend` doorbells, and its join is **fd inheritance** (`F_SETFD` clears `FD_CLOEXEC`, `0x808cc6e`–`0x808cc82`; ctor has one call site) — so no name, no path, no third party. `HmiMain` has none of it (0 hits for `MoCCAV2`/`CHB*`/`IpcProtocol`/`/dev/ipc`), so the ESA↔HmiMain link is **brokered**, not direct; a native client's only legal seat is **inside HmiMain** |
| **T14** | **boot chain** — the boot IFS `.script`, `srv-starter-QNX -c /etc/starter.cfg`, the 50-package table, the app's on-off executor, the three watchdogs, and the `/mnt/HBpersistence` flags | What starts in what order from power-on; which flag any code actually reads; what each watchdog does, on what trigger, and whether a bad HMI boot can loop; whether telnet survives a no-HMI boot | `docs/BOOT-CHAIN.md`, `analysis/boot/` | **done** — `srv-starter-QNX` **is** in `fs0p2` (`0x4ac000`, 180,224 B; the earlier "0 hits" was `grep` on a compressed IFS) and is carved; boot IFS → `.script` → starter → 13 `RUN` packages → the app's executor requests the other 37, incl. HMI, IONET/NIC/NETINIT and DEBUG/inetd; the **live boot logs** (`runtime-20261217/sloginfo.txt`, `…/post-reboot/`) give the proven order (`HMIReady` t≈17.0 s, `DEBUG`/`inetd` t≈40.9 s) and `analysis/boot/` now holds the **video watchdog** pair (`dev-videowatchdog.elf` + `videowatchdog-L6.cfg`, `timeoutWT=100`) that the doc previously omitted; `NO_HMI_WATCHDOG` has **one** reader (`CicHighEceUsaRoot 0x82f06f0`/`0x82f0744`, present ⇒ ignore, absent ⇒ component reset + coredump, restart refused by `IGNORE_ALL`); `START_L6ROOT` and `DEVHMI` have **no reader** in any artefact we hold, and `START_L6ROOT` is *present* on this car while the unit boots from the IFS (so removal, not setting, is the risky direction); telnet's graph has no HMI edge and `triggerHmiReady` is provably non-blocking (`0x838bd98`, zero imported calls), yet `DEBUG`/`inetd` sit ~24 s downstream of `HMIReady` in both live boots; the plan detaches failed branches unless a component is *essential*, and where `DEBUG` sits in that graph remains **UNKNOWN** (the watchdog's pet cadence too — it is a device property, with `0xea60`=60 000 and 11 000 as the only attributable periods) |

## Outstanding car observations (read-only, cheap)

| # | observation | what it settles |
|---|---|---|
| C1 | `ls -l /dev/shmem` + `pidin -f` | whether `/HarmanBecker.MoCCAV2.<pid>.<n>` exists and is shared (can a foreign process hold a slot) |
| C2 | `devctl(fd_ch4, 0x40040505, &n, 4, NULL)` | client count on `ch4`: `1` = HMI never reads it; `>=2` = peer exists |
| C3 | list candidate dirs for `*.manifest` | the component mountpoint that `connectOpen` opens |
| C5 | `pread` `/proc/14/as` at the registry vector `*(0x84ab06c)` and index the two component nodes | the absolute funcIds (read-only memory read, no writes, no display) |
| C6 | `p_mem dump 14 0x84bd900 0x600` + `p_mem dump 14 0x84aa800 0x900` (T12 §7) | the three funcIds straight out of `node+12`, the MoCCA name counter `0x84aafb4` (**1** = transfer area never created), and `*(0x84ab06c)` re-read |
| C4 | passive MoCCA observer (mmap `PROT_READ`) | the envelope in the flesh; funcId + payload field order if a video op occurs |

## What "done" means for the campaign

- Every target above has a document whose every claim is labelled, and no "we think" left in the
  critical path to Android Auto video.
- The specific question that unlocks `B29` (route decoded video to the plane) is answered either
  as **"a client sends these bytes at this endpoint"** or as **"not possible from outside HmiMain,
  here is the proof"**. Both are acceptable outcomes; silence is not.
- Extracted binaries are reproducible from `private/dumps/` by the commands in their `analysis/*/README.md`.

## Known corrections to older docs (found while carving — do not re-derive)

- `docs/HMIMAIN-VIDEO-PATH.md` §3(b): framework libraries **are** present in `private/dumps/lib-20261215/lib/dll/`.
- `docs/PXY-VIDEO-SERVICE.md` §3: the `bmw::Parcel` model does **not** apply to the provider
  (`CicHighEceUsaRoot` has no Parcel/`bmw::` strings and does not link the framework libs).
- The provider does **not** TCP-listen; **HmiMain is the TCP server** (bind/listen/accept present,
  port passed in). Earlier client/server reading was inverted.
- `docs/HMIMAIN-VIDEO-PATH.md` §1.5: the conclusion "either this `fs0p2` copy is a different
  fallback variant, or the address table has an offset error" is **wrong** — settled in
  `docs/F13-PROFILE.md` §5. Those are the base-build (E9x 9283417A) addresses read raw; the carve's
  code sits at +0x408/+0xbc/+0xa0/+0x3fc and every §1.5 address lands on a real prologue when
  translated. The carve **is** the binary `kXlatF30` was generated from (padded sha256 `1fcecdc9…`).
- The registry entries described for T7/T9 as **32-byte `{name, u16, u32}`** records are **16 bytes**
  (`+0` project key, `+4` name, `+9/+10` flags, `+12` u16 id) and the vector holds 4-byte *pointers* to
  them; `*(0x84ab06c)` = `0x84f92fc` is that vector `{size 1983, cap 3200, data 0x850601c}`. Settled by
  live read + disassembly in `docs/CICROOT-LIVE.md` §2.
- The running image is byte-identical to the carve over `0x08400000`–`0x084A6444` (0 of 681,028 bytes
  differ), so static addresses are valid live and no dump needs re-deriving — `docs/CICROOT-LIVE.md` §1.
- `docs/CIC-DUMP-FORENSIC-REVIEW.md` §5 and `private/FINDINGS.md` ("Three executables are not obtainable
  live") are **wrong about `srv-starter-QNX`**: it **is** in `fs0p2` at `0x4ac000`, 180,224 B, and is
  carved in `analysis/boot/`. Cause of the error: `grep -a` over the raw image, which is an **LZO
  compressed** IFS + `ImageFS` — both the names and the bodies are invisible until `dump_hbcifs`
  decompresses. Any other "0 hits in `fs0p2`" conclusion in older docs is suspect for the same reason;
  re-check it against `analysis/boot/ifs-directory-listing.txt`.
- **An earlier revision of `docs/BOOT-CHAIN.md` was wrong twice, both fixed in the T14 rewrite.** (a) It
  named a single watchdog; there are **three** — HMI-liveness, **video/Carmine** (`dev-videowatchdog`,
  `timeoutWT=100`, which a display experiment can trip) and a per-process startup/thread watchdog. (b) It
  put `START_L6ROOT`'s risk at "≈0"; the flag is **present** on this car (0 B) and its *absence* is what
  BMW's own script calls "will not start the main application", so **removing** it is the risky
  direction, not setting it. The *observed* boot order is no longer inferred from cfg alone: two live
  `sloginfo` captures in `private/dumps/runtime-20261217/` fix it (`HMIReady` t≈17.0 s, DEBUG/`inetd` t≈40.9 s).
